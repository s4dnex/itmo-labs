import math

import numpy as np


class Vector:
    """Трехмерный вектор с координатами x, y, z."""

    def __init__(self, x: float, y: float, z: float):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, other: "Vector") -> "Vector":
        """Сумма векторов."""
        return Vector(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other: "Vector") -> "Vector":
        """Разность векторов."""
        return Vector(self.x - other.x, self.y - other.y, self.z - other.z)

    def __mul__(self, k: float) -> "Vector":
        """Умножение вектора на число."""
        return Vector(self.x * k, self.y * k, self.z * k)

    def dot(self, other: "Vector") -> float:
        """Скалярное произведение векторов."""
        return self.x * other.x + self.y * other.y + self.z * other.z

    def cross(self, other: "Vector") -> "Vector":
        """Векторное произведение векторов."""
        return Vector(self.y * other.z - self.z * other.y,
                      self.z * other.x - self.x * other.z,
                      self.x * other.y - self.y * other.x)

    def length(self) -> float:
        """Длина вектора."""
        return math.sqrt(self.dot(self))

    def normalize(self) -> "Vector":
        """Единичный вектор того же направления."""
        return self * (1.0 / self.length())


class LightSource:
    def __init__(self, x: float, y: float, z: float, intensity: float, spectrum: np.ndarray,
                 direction: Vector = Vector(0.0, 0.0, -1.0)):
        self.position = Vector(x, y, z)  # позиция источника, мм
        self.intensity = intensity  # сила излучения вдоль оси, Вт/ср
        self.spectrum = spectrum  # спектрограмма излучения C(λ)
        self.direction = direction.normalize()  # единичный вектор направления освещения

    def spectral_intensity(self) -> np.ndarray:
        """Спектральная сила излучения вдоль оси I(λ) = I0 * C(λ), Вт/(ср*нм)."""
        return self.intensity * self.spectrum


class Camera:
    """
    Наблюдатель с экраном. Экран - прямоугольник, перпендикулярный направлению взгляда,
    его центр лежит на оси взгляда на расстоянии screen_distance от наблюдателя.

    yaw   - поворот по горизонтали: угол поворота вокруг оси Z от оси +Y по часовой стрелке (к оси +X), градусы
    pitch - наклон по вертикали: угол от горизонтальной плоскости (-90 - вниз по оси Z, 90 - вверх), градусы
    """

    def __init__(self, position: Vector, yaw: float, pitch: float, screen_distance: float):
        self.position = position
        self.yaw = yaw
        self.pitch = pitch
        self.screen_distance = screen_distance  # мм

        yaw_rad = math.radians(yaw)
        pitch_rad = math.radians(pitch)
        # направление взгляда
        self.forward = Vector(math.cos(pitch_rad) * math.sin(yaw_rad),
                              math.cos(pitch_rad) * math.cos(yaw_rad),
                              math.sin(pitch_rad))
        self.right = Vector(math.cos(yaw_rad), -math.sin(yaw_rad), 0.0)
        self.up = self.right.cross(self.forward)

    def screen_point(self, u: float, v: float) -> Vector:
        return (self.position + self.forward * self.screen_distance
                + self.right * u + self.up * v)


def look_at_angles(viewer: Vector, target: Vector) -> tuple[float, float]:
    """Углы (yaw, pitch) в градусах, при которых наблюдатель смотрит на точку target."""
    direction = target - viewer
    horizontal = math.hypot(direction.x, direction.y)
    yaw = math.degrees(math.atan2(direction.x, direction.y))
    pitch = math.degrees(math.atan2(direction.z, horizontal))
    return yaw, pitch


def light_factors(point: Vector, normal: Vector, lights: list[LightSource]) -> list[float]:
    """
    point  - точка на сфере, мм
    normal - единичная нормаль к сфере в этой точке
    lights - список источников света
    Для каждого источника возвращает геометрический множитель g = cos(theta) * cos(sigma) / (pi * R^2), 1/м^2.

    Спектральная освещенность от источника E(λ) = I(λ) * cos(theta) * cos(sigma) / R^2,
    спектральная яркость ламбертовской сферы L(λ) = 1/pi * sum(E_i(λ) * kd(λ)) = kd(λ) * sum(g_i * I_i(λ)).
    """
    factors: list[float] = []

    for light in lights:
        # s - вектор от источника к точке: s = P - P_L
        light_to_point = point - light.position
        distance = light_to_point.length()  # мм

        # сила излучения в направлении точки: I = I0 * cos(theta)
        cos_theta = light_to_point.dot(light.direction) / distance

        # угол между нормалью и направлением на источник
        to_light = (light.position - point).normalize()
        cos_sigma = to_light.dot(normal)

        if cos_theta <= 0 or cos_sigma <= 0:
            # назад источник не светит, либо точка на обратной стороне сферы относительно источника
            factors.append(0.0)
            continue

        distance_m = distance / 1000.0  # мм в м
        factors.append(cos_theta * cos_sigma / (math.pi * distance_m ** 2))

    return factors


def spectral_luminance(factors: np.ndarray, lights: list[LightSource], reflectance: np.ndarray) -> np.ndarray:
    """
    factors     - геометрические множители источников, массив (число источников, ...)
    reflectance - спектральный коэффициент диффузного отражения сферы kd(λ)
    Возвращает спектральную яркость L(λ), массив (..., число длин волн), Вт/(м^2*ср*нм).
    """
    intensities = np.array([light.spectral_intensity() for light in lights],
                           dtype=np.float32).reshape(len(lights), len(reflectance))
    luminance = np.tensordot(factors, intensities, axes=(0, 0))  # sum(g_i * I_i(λ))
    luminance *= reflectance.astype(np.float32)
    return luminance


def rgb_luminance(factors: np.ndarray, lights_rgb: np.ndarray, reflectance_rgb: np.ndarray) -> np.ndarray:
    """
    Расчет по RGB сцене: та же формула, но вместо спектров - три компоненты R, G, B.
    factors         - геометрические множители источников, массив (число источников, ...)
    lights_rgb      - RGB силы излучения источников, массив (число источников, 3)
    reflectance_rgb - RGB коэффициент диффузного отражения сферы
    Возвращает RGB яркость, массив (..., 3).
    """
    return np.tensordot(factors, lights_rgb.reshape(len(factors), 3), axes=(0, 0)) * reflectance_rgb


def find_intersection(viewer: Vector,
                      direction: Vector,
                      center: Vector,
                      radius: float) -> Vector | None:
    """
    Первая точка пересечения луча P(t) = viewer + t * direction со сферой.
    Возвращает None, если луч не пересекает сферу.
    """
    # Ray(t) = viewer + t * direction
    # direction = viewer - pixel_center

    center_to_viewer = viewer - center

    # подставляем луч в уравнение сферы |P - C|^2 = R^2 -> a*t^2 + b*t + c = 0
    coef_a = direction.dot(direction)
    coef_b = 2.0 * direction.dot(center_to_viewer)
    coef_c = center_to_viewer.dot(center_to_viewer) - radius ** 2
    discriminant = coef_b ** 2 - 4 * coef_a * coef_c
    if discriminant < 0:
        return None

    # ближайший корень - первая точка пересечения со сферой
    t = (-coef_b - math.sqrt(discriminant)) / (2 * coef_a)
    if t <= 0:
        return None  # сфера позади наблюдателя

    return viewer + direction * t


def render(width: float,
           height: float,
           width_resolution: int,
           camera: Camera,
           center: Vector,
           radius: float,
           lights: list[LightSource]) -> tuple[np.ndarray, list[list[Vector | None]], float]:
    """
    Экран перпендикулярен направлению взгляда камеры, его центр лежит на оси взгляда.
    Через центр каждого пикселя из точки наблюдателя проводится луч,
    ищется его первое пересечение со сферой и в этой точке считаются геометрические множители источников.

    Возвращает:
      factors       - геометрические множители источников, массив (число источников, Hres, Wres)
                      (0 там, где сферы нет),
      sphere_points - точка сферы для каждого пикселя (None там, где сферы нет),
      height_real   - реальная высота экрана, кратная размеру пикселя.
    """
    viewer = camera.position
    pixel_size = width / width_resolution
    height_resolution = int(round(height / pixel_size))
    height_real = height_resolution * pixel_size

    no_light = [0.0] * len(lights)
    factors: list[list[list[float]]] = []
    sphere_points: list[list[Vector | None]] = []

    for row in range(height_resolution):
        factors_row: list[list[float]] = []
        points_row: list[Vector | None] = []

        for col in range(width_resolution):
            # центр пикселя в экранных координатах
            pixel_u = -width / 2 + (col + 0.5) * pixel_size
            pixel_v = height_real / 2 - (row + 0.5) * pixel_size
            pixel = camera.screen_point(pixel_u, pixel_v)

            direction = pixel - viewer
            point = find_intersection(viewer, direction, center, radius)

            if point is None:
                factors_row.append(no_light)
                points_row.append(None)
            else:
                normal = (point - center).normalize()
                factors_row.append(light_factors(point, normal, lights))
                points_row.append(point)

        factors.append(factors_row)
        sphere_points.append(points_row)

    factors_array = np.array(factors, dtype=np.float32).reshape(height_resolution, width_resolution, len(lights))
    return np.moveaxis(factors_array, 2, 0), sphere_points, height_real
