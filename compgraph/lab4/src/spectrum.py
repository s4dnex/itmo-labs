import itertools
import os

import numpy as np

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
CMF_PATH = os.path.join(DATA_DIR, "CIE_XYZ_1931_10nm.csv")
# спектр абсолютно черного тела 6500 K: белый источник по умолчанию и приближение источника D65
BLACK_BODY_PATH = os.path.join(DATA_DIR, "black_body_6500.csv")

STEP = 10.0  # шаг по длине волны, нм
WAVELENGTHS = np.arange(380, 781, STEP)  # видимый диапазон с шагом

# обратная матрица XYZ -> RGB (CIE RGB 1931)
XYZ_TO_RGB = np.array([[2.36461, -0.89654, -0.46807],
                       [-0.51517, 1.42641, 0.08876],
                       [0.00520, -0.01441, 1.00920]])

# прямая матрица RGB -> XYZ. Матрица XYZ_TO_RGB обратна матрице
# [[0.49, 0.31, 0.2], [0.17697, 0.8124, 0.01063], [0, 0.01, 0.99]] без множителя 1 / 0.17697,
# поэтому прямая матрица вычисляется обращением XYZ_TO_RGB: так RGB -> XYZ -> RGB возвращает исходный цвет
RGB_TO_XYZ = np.linalg.inv(XYZ_TO_RGB)

# строка Y прямой матрицы RGB -> XYZ: Y = 0.17697 R + 0.81240 G + 0.01063 B
LUMINANCE_WEIGHTS = np.array([0.17697, 0.81240, 0.01063])

# все тройки несовпадающих длин волн (λi, λj, λk) - индексы в WAVELENGTHS
WAVELENGTH_TRIPLES = np.array(list(itertools.combinations(range(len(WAVELENGTHS)), 3)))
# система (3) считается вырожденной, если |det| меньше этой доли от (макс. коэффициент)^3
SINGULAR_EPS = 1e-12


def load_table(path: str) -> np.ndarray:
    """Таблица из CSV: разделитель ';', десятичная запятая, первая строка - заголовок."""
    rows: list[list[float]] = []
    with open(path, encoding="utf-8-sig") as file:
        next(file)
        for line in file:
            line = line.strip()
            if line:
                rows.append([float(value.replace(",", ".")) for value in line.split(";")])
    return np.array(rows)


def select_wavelengths(table: np.ndarray) -> np.ndarray:
    """
    Строки таблицы для длин волн WAVELENGTHS (380..780 нм с шагом 10 нм).
    """
    table_wavelengths = table[:, 0]  # все строки, столбец 0 - длины волн
    rows = []
    for wavelength in WAVELENGTHS:
        matches = np.flatnonzero(np.isclose(table_wavelengths, wavelength))
        if len(matches) == 0:
            raise ValueError(f"в таблице нет значения для λ = {wavelength} нм")
        rows.append(table[matches[0]])
    return np.array(rows)


def load_spectrum(path: str) -> np.ndarray:
    """Спектрограмма из таблицы (второй столбец) на длинах волн WAVELENGTHS."""
    table = select_wavelengths(load_table(path))  # столбцы: [λ, значение]
    return table[:, 1]                            # все строки, столбец 1 - значение


def save_spectrum(path: str, values: np.ndarray, column_name: str) -> None:
    """Спектрограмма в CSV того же формата, что и исходные таблицы."""
    save_spectra(path, {column_name: values})


def save_spectra(path: str, columns: dict[str, np.ndarray]) -> None:
    """Несколько спектрограмм в одной таблице CSV: столбец λ и по столбцу на каждую спектрограмму."""
    with open(path, "w", encoding="utf-8", newline="\r\n") as file:
        file.write(";".join(["lambda, nm", *columns]) + "\n")
        for index, wavelength in enumerate(WAVELENGTHS):
            row = [f"{wavelength:g}", *(f"{values[index]:g}" for values in columns.values())]
            file.write(";".join(row).replace(".", ",") + "\n")


def load_cmf(path: str) -> np.ndarray:
    """Функции цветового соответствия x(λ), y(λ), z(λ) на длинах волн WAVELENGTHS, массив (n, 3)."""
    table = select_wavelengths(load_table(path))  # столбцы: [λ, x, y, z]
    return table[:, 1:4]                          # все строки, столбцы 1, 2, 3 - x, y, z


CMF = load_cmf(CMF_PATH)


def spectrum_to_xyz(spectra: np.ndarray) -> np.ndarray:
    """
    spectra - массив (..., n), последняя ось - длины волн. Возвращает массив (..., 3).
    """
    return (spectra @ CMF) * STEP


def xyz_to_rgb(xyz: np.ndarray) -> np.ndarray:
    return xyz @ XYZ_TO_RGB.T


def rgb_to_xyz(rgb: np.ndarray) -> np.ndarray:
    return rgb @ RGB_TO_XYZ.T


def spectrum_to_rgb(spectra: np.ndarray) -> np.ndarray:
    """Спектр -> XYZ -> RGB."""
    return xyz_to_rgb(spectrum_to_xyz(spectra))


def reflectance_to_rgb(reflectance: np.ndarray, illuminant: np.ndarray) -> np.ndarray:
    """
    RGB коэффициент диффузного отражения:
        спектр источника -> XYZ -> (R, G, B),
        спектр источника * kd -> XYZ -> (R_, G_, B_)

    kd = (R_ / R, G_ / G, B_ / B).
    """
    white = spectrum_to_rgb(illuminant)
    reflected = spectrum_to_rgb(illuminant * reflectance)
    return reflected / white


class RestoredSpectrum:
    """Спектрограмма, построенная по цвету, и сведения о частных решениях, из которых она получена."""

    def __init__(self, values: np.ndarray, found: int, used: int, method: str):
        self.values = values  # значения спектрограммы на длинах волн WAVELENGTHS
        self.found = found  # число найденных допустимых частных решений L
        self.used = used  # число частных решений, оставшихся после фильтрации
        self.method = method  # каким способом получена спектрограмма


def particular_solutions(weights: np.ndarray, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    weights - массив (n, 3): x(λ), y(λ), z(λ) для источников, x(λ)·D65(λ), y(λ)·D65(λ), z(λ)·D65(λ) для поверхностей
    xyz     - координаты цвета, которому должна соответствовать спектрограмма

    Шаги 1-3 алгоритма: для каждой тройки несовпадающих длин волн (λi, λj, λk) решается система (3)
        x = Δλ (x_i φ(λi) + x_j φ(λj) + x_k φ(λk)), аналогично для y и z.
    Частное решение допустимо, если система невырождена и все три значения φ неотрицательны.

    Возвращает тройки индексов длин волн и значения φ допустимых решений, массивы (L, 3).
    """
    # матрицы систем: строки - x, y, z, столбцы - длины волн λi, λj, λk
    matrices = np.transpose(weights[WAVELENGTH_TRIPLES], (0, 2, 1)) * STEP
    determinants = np.linalg.det(matrices)
    solvable = np.abs(determinants) > SINGULAR_EPS * np.abs(matrices).max() ** 3

    triples = WAVELENGTH_TRIPLES[solvable]
    right_side = np.broadcast_to(xyz, (len(triples), 3))[..., np.newaxis]
    solutions = np.linalg.solve(matrices[solvable], right_side)[..., 0]

    admissible = (solutions >= 0).all(axis=1)
    return triples[admissible], solutions[admissible]


def average_solutions(triples: np.ndarray,
                      solutions: np.ndarray,
                      filtered_fraction: float,
                      max_value: float | None) -> tuple[np.ndarray, int] | None:
    """
    Шаг 4 алгоритма: спектрограмма - сумма частных решений, деленная на их число L:
        φ(λi) = 1/L · sum(φ_l(λi)).
    Каждое частное решение точно дает требуемый цвет, поэтому и среднее любого их набора дает его точно.

    Фильтрация краевых пиков: решения сортируются по возрастанию максимального из трех значений φ,
    и последние filtered_fraction · L решений исключаются.
    Если задан max_value (для поверхностей kd(λ) <= 1), то, пока спектрограмма где-то его превышает,
    исключается решение с наибольшим значением на длине волны максимума.

    Возвращает спектрограмму и число использованных решений или None, если условие max_value не выполнить.
    """
    if len(solutions) == 0:
        return None
    order = np.argsort(solutions.max(axis=1))
    kept = max(len(solutions) - int(round(len(solutions) * filtered_fraction)), 1)
    kept_triples = triples[order[:kept]]
    kept_solutions = solutions[order[:kept]]

    # частные решения как спектрограммы: массив (число решений, n), нули вне λi, λj, λk
    spectra = np.zeros((kept, len(WAVELENGTHS)))
    np.put_along_axis(spectra, kept_triples, kept_solutions, axis=1)

    total = spectra.sum(axis=0)
    used = kept
    active = np.ones(kept, dtype=bool)
    while True:
        average = total / used
        peak = int(average.argmax())
        if max_value is None or average[peak] <= max_value:
            return average, used
        # исключается решение, дающее наибольший вклад в превышение
        excluded = int(np.where(active, spectra[:, peak], -1.0).argmax())
        active[excluded] = False
        total -= spectra[excluded]
        used -= 1
        if used == 0:
            return None


def rgb_to_spectrum(rgb: np.ndarray, filtered_fraction: float) -> RestoredSpectrum:
    """
    Спектрограмма источника по его цвету: RGB -> XYZ -> решение систем (3) -> спектрограмма (5).
    RGB - цвет спектральной силы излучения I(λ), результат - I(λ) в тех же единицах.
    """
    triples, solutions = particular_solutions(CMF, rgb_to_xyz(rgb))
    result = average_solutions(triples, solutions, filtered_fraction, None)
    if result is None:
        raise ValueError(f"для цвета {rgb} нет неотрицательной спектрограммы")
    values, used = result
    return RestoredSpectrum(values, len(solutions), used, "прямое решение")


def rgb_to_reflectance(kd_rgb: np.ndarray, illuminant: np.ndarray, filtered_fraction: float) -> RestoredSpectrum:
    """
    Спектральный коэффициент отражения kd(λ) по RGB коэффициенту kd = (R_ / R, G_ / G, B_ / B),
    заданному относительно опорного белого источника illuminant (D65):
        цвет отраженного света R_ G_ B_ = kd · RGB(illuminant) -> XYZ,
        системы (3) решаются с весами x(λ)·D65(λ), y(λ)·D65(λ), z(λ)·D65(λ).
    Дополнительное условие: 0 <= kd(λ) <= 1.

    Если условие kd(λ) <= 1 не удается выполнить исключением решений (светлые цвета: для белого kd = 1
    единственная подходящая спектрограмма - kd(λ) = 1), тот же алгоритм применяется к дополнению
    1 - kd(λ): его цвет - разность цветов белого источника и отраженного света, а условие kd(λ) >= 0
    превращается в 1 - kd(λ) <= 1.
    """
    white_rgb = spectrum_to_rgb(illuminant)
    weights = CMF * illuminant[:, np.newaxis]

    triples, solutions = particular_solutions(weights, rgb_to_xyz(kd_rgb * white_rgb))
    result = average_solutions(triples, solutions, filtered_fraction, 1.0)
    if result is not None:
        values, used = result
        return RestoredSpectrum(values, len(solutions), used, "прямое решение")

    triples, solutions = particular_solutions(weights, rgb_to_xyz((1.0 - kd_rgb) * white_rgb))
    result = average_solutions(triples, solutions, filtered_fraction, 1.0)
    if result is not None:
        values, used = result
        return RestoredSpectrum(1.0 - values, len(solutions), used, "через дополнение 1 - kd(λ)")

    raise ValueError(f"для коэффициента отражения {kd_rgb} нет спектрограммы со значениями от 0 до 1")


def to_monitor(rgb: np.ndarray) -> np.ndarray:
    """
    RGB в абсолютных единицах -> RGB в мониторных единицах (0-255) с нормировкой на максимальное значение.
    Отрицательные значения (цвета вне охвата RGB, I < 0) отсекаются до 0 - отсечение по диапазону [0, 255].
    """
    max_value = rgb.max()
    if max_value <= 0:
        return np.zeros(rgb.shape, dtype=np.uint8)
    return np.clip(np.round(rgb / max_value * 255), 0, 255).astype(np.uint8)


def image_difference(image_a: np.ndarray, image_b: np.ndarray) -> np.ndarray:
    """Попиксельная разность двух изображений (0-255): максимум модуля разности по каналам R, G, B."""
    return np.abs(image_a.astype(np.int16) - image_b.astype(np.int16)).max(axis=2).astype(np.uint8)
