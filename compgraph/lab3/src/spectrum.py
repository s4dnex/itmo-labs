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

# строка Y прямой матрицы RGB -> XYZ: Y = 0.17697 R + 0.81240 G + 0.01063 B
LUMINANCE_WEIGHTS = np.array([0.17697, 0.81240, 0.01063])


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
    with open(path, "w", encoding="utf-8", newline="\r\n") as file:
        file.write(f"lambda, nm;{column_name}\n")
        for wavelength, value in zip(WAVELENGTHS, values):
            file.write(f"{wavelength};{value:g}".replace(".", ",") + "\n")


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


def to_monitor(rgb: np.ndarray) -> np.ndarray:
    """
    RGB в абсолютных единицах -> RGB в мониторных единицах (0-255) с нормировкой на максимальное значение.
    Отрицательные значения (цвета вне охвата RGB, I < 0) отсекаются до 0 - отсечение по диапазону [0, 255].
    """
    max_value = rgb.max()
    if max_value <= 0:
        return np.zeros(rgb.shape, dtype=np.uint8)
    return np.clip(np.round(rgb / max_value * 255), 0, 255).astype(np.uint8)


def to_gray(image: np.ndarray) -> np.ndarray:
    """
    Цветное изображение (0-255) в тона серого:
    значение пикселя - яркостная составляющая Y, вычисленная по строке Y матрицы RGB -> XYZ.
    """
    return np.clip(np.round(image.astype(np.float64) @ LUMINANCE_WEIGHTS), 0, 255).astype(np.uint8)
