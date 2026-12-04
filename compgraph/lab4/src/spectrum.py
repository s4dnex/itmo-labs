import itertools
import math
import os

import numpy as np

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
CMF_PATH = os.path.join(DATA_DIR, "CIE_XYZ_1931_10nm.csv")
BLACK_BODY_PATH = os.path.join(DATA_DIR, "black_body_6500.csv")

STEP = 10.0  # шаг по длине волны Δλ, нм
WAVELENGTHS = list(range(380, 781, 10))  # видимый диапазон 380..780 нм с шагом 10

# обратная матрица XYZ -> RGB
XYZ_TO_RGB = [[2.36461, -0.89654, -0.46807],
              [-0.51517, 1.42641, 0.08876],
              [0.00520, -0.01441, 1.00920]]

# прямая матрица RGB -> XYZ
RGB_TO_XYZ = np.linalg.inv(XYZ_TO_RGB).tolist()

# все тройки несовпадающих длин волн (λi, λj, λk) - индексы в WAVELENGTHS, всего C(41, 3) = 10660
WAVELENGTH_TRIPLES = list(itertools.combinations(range(len(WAVELENGTHS)), 3))

SINGULAR_EPS = 1e-12


def load_table(path: str) -> list[list[float]]:
    """
    Загружает таблицу из CSV. Возвращает строки для длин волн WAVELENGTHS без столбца λ.
    """
    rows: dict[float, list[float]] = {}
    with open(path, encoding="utf-8-sig") as file:
        next(file)  # заголовок
        for line in file:
            if line.strip():
                numbers = [float(value.replace(",", ".")) for value in line.strip().split(";")]
                rows[numbers[0]] = numbers[1:]

    for wavelength in WAVELENGTHS:
        if wavelength not in rows:
            raise ValueError(f"в таблице нет значения для λ = {wavelength} нм")
    return [rows[wavelength] for wavelength in WAVELENGTHS]


def load_spectrum(path: str) -> list[float]:
    """Спектрограмма из таблицы на длинах волн WAVELENGTHS."""
    return [row[0] for row in load_table(path)]


def save_spectra(path: str, columns: dict[str, list[float]]) -> None:
    """Сохранение спектрограммы в таблицу CSV."""
    with open(path, "w", encoding="utf-8") as file:
        file.write(";".join(["lambda, nm", *columns]) + "\n")
        for index, wavelength in enumerate(WAVELENGTHS):
            row = [f"{wavelength}"] + [f"{values[index]:g}" for values in columns.values()]
            file.write(";".join(row).replace(".", ",") + "\n")


# функции цветового соответствия CIE 1931 x(λ), y(λ), z(λ)
CMF_TABLE = load_table(CMF_PATH)  # столбцы: x, y, z
X_BAR = [row[0] for row in CMF_TABLE]
Y_BAR = [row[1] for row in CMF_TABLE]
Z_BAR = [row[2] for row in CMF_TABLE]


def multiply(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Произведение матрицы 3x3 на вектор из трех чисел."""
    return [row[0] * vector[0] + row[1] * vector[1] + row[2] * vector[2] for row in matrix]


def spectrum_to_xyz(spectrum: list[float]) -> list[float]:
    """X = sum(L(λ) * x(λ) * Δλ),
       Y = sum(L(λ) * y(λ) * Δλ),
       Z = sum(L(λ) * z(λ) * Δλ)."""
    x = y = z = 0.0
    for index in range(len(WAVELENGTHS)):
        x += spectrum[index] * X_BAR[index] * STEP
        y += spectrum[index] * Y_BAR[index] * STEP
        z += spectrum[index] * Z_BAR[index] * STEP
    return [x, y, z]


def spectrum_to_rgb(spectrum: list[float]) -> list[float]:
    """Спектр -> XYZ -> RGB."""
    return multiply(XYZ_TO_RGB, spectrum_to_xyz(spectrum))


def rgb_to_xyz(rgb: list[float]) -> list[float]:
    return multiply(RGB_TO_XYZ, rgb)


def reflectance_to_rgb(reflectance: list[float], illuminant: list[float]) -> list[float]:
    """
    RGB коэффициент диффузного отражения:
        спектр источника -> XYZ -> (R, G, B),
        спектр источника * kd -> XYZ -> (R_, G_, B_)

    kd = (R_ / R, G_ / G, B_ / B).
    """
    white = spectrum_to_rgb(illuminant)
    reflected = spectrum_to_rgb([illuminant[index] * reflectance[index] for index in range(len(WAVELENGTHS))])
    return [reflected[0] / white[0], reflected[1] / white[1], reflected[2] / white[2]]


def luminance_y(rgb: list[float]) -> float:
    """Яркость Y - строка Y прямой матрицы RGB -> XYZ: Y = 0.17697 R + 0.81240 G + 0.01063 B."""
    return 0.17697 * rgb[0] + 0.81240 * rgb[1] + 0.01063 * rgb[2]


def energy_luminance(spectrum: list[float]) -> float:
    """Энергетическая яркость Le = sum(L(λ) * Δλ), Вт/(м^2*ср)."""
    return sum(spectrum) * STEP


def max_abs(values: list[float]) -> float:
    """Максимальное отклонение max|Δ|."""
    return max(abs(value) for value in values)


def rms(values: list[float]) -> float:
    """Среднеквадратичное отклонение sqrt(sum(Δ^2) / n)."""
    return math.sqrt(sum(value ** 2 for value in values) / len(values))


class RestoredSpectrum:
    """Спектрограмма, построенная по цвету, и сведения о частных решениях, из которых она получена."""

    def __init__(self, values: list[float], found: int, used: int, method: str):
        self.values = values  # значения спектрограммы на длинах волн WAVELENGTHS
        self.found = found  # число найденных допустимых частных решений L
        self.used = used  # число частных решений, оставшихся после фильтрации
        self.method = method  # каким способом получена спектрограмма


def particular_solutions(weights: list[list[float]], xyz: list[float]) -> list[list[float]]:
    """
    weights - три списка весов: x(λ), y(λ), z(λ) для источников,
              x(λ)·D65(λ), y(λ)·D65(λ), z(λ)·D65(λ) для поверхностей
    xyz     - координаты цвета, которому должна соответствовать спектрограмма

    Шаги 1-3 алгоритма: для каждой тройки несовпадающих длин волн (λi, λj, λk) решается система (3)
        x = Δλ (x_i φ(λi) + x_j φ(λj) + x_k φ(λk)), аналогично для y и z.
    Частное решение допустимо, если система невырождена и все три значения φ неотрицательны.

    Возвращает допустимые частные решения в виде спектрограмм: φ на длинах волн λi, λj, λk, 0 на остальных.
    """
    # наибольший по модулю коэффициент систем - масштаб для проверки вырожденности
    largest = max(abs(weight) for row in weights for weight in row) * STEP

    solutions: list[list[float]] = []
    for triple in WAVELENGTH_TRIPLES:
        # матрица системы: строки - x, y, z, столбцы - длины волн λi, λj, λk
        matrix = [[row[index] * STEP for index in triple] for row in weights]
        if abs(np.linalg.det(matrix)) <= SINGULAR_EPS * largest ** 3:
            continue  # система вырождена
        phi = np.linalg.solve(matrix, xyz).tolist()
        if min(phi) < 0:
            continue  # есть отрицательные значения

        spectrum = [0.0] * len(WAVELENGTHS)
        for index, value in zip(triple, phi):
            spectrum[index] = value
        solutions.append(spectrum)
    return solutions


def average_solutions(solutions: list[list[float]],
                      filtered_fraction: float,
                      max_value: float | None) -> tuple[list[float], int] | None:
    """
    Шаг 4 алгоритма: спектрограмма - сумма частных решений, деленная на их число L:
        φ(λi) = 1/L · sum(φ_l(λi)).

    Каждое частное решение точно дает требуемый цвет, поэтому и среднее любого их набора дает его точно.

    Фильтрация краевых пиков: решения сортируются по возрастанию максимального значения φ,
    и последние filtered_fraction · L решений исключаются.

    Если задан max_value (для поверхностей kd(λ) <= 1), то, пока спектрограмма где-то его превышает,
    исключается решение с наибольшим значением на длине волны максимума.

    Возвращает спектрограмму и число использованных решений или None, если условие max_value не выполнить.
    """
    if len(solutions) == 0:
        return None
    ordered = sorted(solutions, key=max)
    kept = max(len(ordered) - round(len(ordered) * filtered_fraction), 1)
    used = ordered[:kept]

    while len(used) > 0:
        # среднее частных решений на каждой длине волны
        average = [sum(solution[index] for solution in used) / len(used) for index in range(len(WAVELENGTHS))]
        peak = average.index(max(average))  # длина волны, где спектрограмма максимальна
        if max_value is None or average[peak] <= max_value:
            return average, len(used)
        # исключается решение, дающее наибольший вклад в превышение
        used.remove(max(used, key=lambda solution: solution[peak]))
    return None


def rgb_to_spectrum(rgb: list[float], filtered_fraction: float) -> RestoredSpectrum:
    """
    Спектрограмма источника по его цвету: RGB -> XYZ -> решение систем (3) -> спектрограмма (5).
    RGB - цвет спектральной силы излучения I(λ), результат - I(λ) в тех же единицах.
    """
    solutions = particular_solutions([X_BAR, Y_BAR, Z_BAR], rgb_to_xyz(rgb))
    result = average_solutions(solutions, filtered_fraction, None)
    if result is None:
        raise ValueError(f"для цвета {rgb} нет неотрицательной спектрограммы")
    values, used = result
    return RestoredSpectrum(values, len(solutions), used, "без дополнительных условий")


def rgb_to_reflectance(kd_rgb: list[float], illuminant: list[float], filtered_fraction: float) -> RestoredSpectrum:
    """
    Спектральный коэффициент отражения kd(λ) по RGB коэффициенту kd = (R_ / R, G_ / G, B_ / B),
    заданному относительно опорного белого источника illuminant:
        цвет отраженного света R_ G_ B_ = kd · RGB(illuminant) -> XYZ,
        системы решаются с весами x(λ)·D65(λ), y(λ)·D65(λ), z(λ)·D65(λ).

    Дополнительное условие: kd(λ) <= 1. Если условие kd(λ) <= 1 не удается выполнить исключением решений,
    используется спектрограмма без этого условия.
    """
    white_rgb = spectrum_to_rgb(illuminant)
    reflected_rgb = [kd_rgb[0] * white_rgb[0], kd_rgb[1] * white_rgb[1], kd_rgb[2] * white_rgb[2]]
    weights = [[X_BAR[index] * illuminant[index] for index in range(len(WAVELENGTHS))],
               [Y_BAR[index] * illuminant[index] for index in range(len(WAVELENGTHS))],
               [Z_BAR[index] * illuminant[index] for index in range(len(WAVELENGTHS))]]

    solutions = particular_solutions(weights, rgb_to_xyz(reflected_rgb))
    result = average_solutions(solutions, filtered_fraction, 1.0)
    if result is not None:
        values, used = result
        return RestoredSpectrum(values, len(solutions), used, "условие kd(λ) <= 1 выполнено")

    result = average_solutions(solutions, filtered_fraction, None)
    if result is None:
        raise ValueError(f"для коэффициента отражения {kd_rgb} нет неотрицательной спектрограммы")
    values, used = result
    return RestoredSpectrum(values, len(solutions), used, "условие kd(λ) <= 1 не выполнено")


def spectral_image_to_rgb(spectral_image: list[list[list[float]]]) -> list[list[list[float]]]:
    """Спектральное изображение -> RGB изображение (в абсолютных единицах)."""
    rgb_image: list[list[list[float]]] = []
    for row in spectral_image:
        rgb_row: list[list[float]] = []
        for spectrum in row:
            if max(spectrum) == 0:
                rgb_row.append([0.0, 0.0, 0.0])  # нулевой спектр (фон, неосвещенная точка) - черный цвет
            else:
                rgb_row.append(spectrum_to_rgb(spectrum))
        rgb_image.append(rgb_row)
    return rgb_image


def to_monitor(rgb_image: list[list[list[float]]]) -> list[list[tuple[int, int, int]]]:
    """
    RGB изображение в абсолютных единицах -> RGB в мониторных единицах (0-255):
    нормировка на максимальное значение по всем пикселям и всем трем каналам, round(RGB / max * 255).
    Отрицательные значения отсекаются до 0 - отсечение по диапазону [0, 255].
    """
    max_value = max(max(pixel) for row in rgb_image for pixel in row)
    if max_value <= 0:
        max_value = 1.0  # изображение черное, нормировать не на что

    monitor_image: list[list[tuple[int, int, int]]] = []
    for row in rgb_image:
        monitor_row: list[tuple[int, int, int]] = []
        for red, green, blue in row:
            monitor_row.append((min(max(round(red / max_value * 255), 0), 255),
                                min(max(round(green / max_value * 255), 0), 255),
                                min(max(round(blue / max_value * 255), 0), 255)))
        monitor_image.append(monitor_row)
    return monitor_image
