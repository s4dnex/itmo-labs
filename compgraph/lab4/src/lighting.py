import math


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
    def __init__(self, x: float, y: float, z: float, intensity: float, spectrum: list[float],
                 direction: Vector = Vector(0.0, 0.0, -1.0)):
        self.position = Vector(x, y, z)  # позиция источника, мм
        self.intensity = intensity  # сила излучения вдоль оси, Вт/ср
        self.spectrum = spectrum  # спектрограмма излучения C(λ)
        self.direction = direction.normalize()  # единичный вектор направления освещения

    def spectral_intensity(self) -> list[float]:
        """Спектральная сила излучения вдоль оси I(λ) = I0 * C(λ), Вт/(ср*нм)."""
        return [self.intensity * value for value in self.spectrum]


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


def illumination_geometry(point: Vector, normal: Vector, light: LightSource) -> tuple[float, float, float]:
    """
    point  - точка на сфере, мм
    normal - единичная нормаль к сфере в этой точке
    Возвращает:
      cos_theta - косинус угла между осью источника и направлением на точку: I(λ, theta) = I0 * C(λ) * cos(theta),
      cos_sigma - косинус угла между нормалью и направлением на источник,
      distance  - расстояние R от источника до точки, м.
    """
    # s - вектор от источника к точке: s = P - P_L
    light_to_point = point - light.position
    cos_theta = light_to_point.dot(light.direction) / light_to_point.length()
    cos_sigma = (light.position - point).normalize().dot(normal)
    distance = light_to_point.length() / 1000.0  # мм в м
    return cos_theta, cos_sigma, distance


def spectral_luminance(point: Vector, normal: Vector, lights: list[LightSource],
                       reflectance: list[float]) -> list[float]:
    """
    reflectance - спектральный коэффициент диффузного отражения сферы kd(λ)

    Спектральная освещенность от источника E_i(λ) = I0_i * C_i(λ) * cos(theta_i) * cos(sigma_i) / R_i^2,
    спектральная яркость ламбертовской сферы L(λ) = kd(λ) / pi * sum(E_i(λ)), Вт/(м^2*ср*нм).
    """
    luminance = [0.0] * len(reflectance)
    for light in lights:
        cos_theta, cos_sigma, distance = illumination_geometry(point, normal, light)
        if cos_theta <= 0 or cos_sigma <= 0:
            continue  # назад источник не светит, либо точка на обратной стороне сферы относительно источника
        for index in range(len(reflectance)):
            illuminance = light.intensity * light.spectrum[index] * cos_theta * cos_sigma / distance ** 2
            luminance[index] += reflectance[index] / math.pi * illuminance
    return luminance


def rgb_luminance(point: Vector, normal: Vector, lights: list[LightSource],
                  lights_rgb: list[list[float]], reflectance_rgb: list[float]) -> list[float]:
    """
    Расчет по RGB сцене: та же формула, но вместо спектров - три компоненты R, G, B:
        E_i = RGB_i * cos(theta_i) * cos(sigma_i) / R_i^2,  RGB = kd_RGB / pi * sum(E_i).
    lights_rgb      - RGB силы излучения источников (цвет I0 * C(λ))
    reflectance_rgb - RGB коэффициент диффузного отражения сферы
    """
    luminance = [0.0, 0.0, 0.0]
    for light, light_rgb in zip(lights, lights_rgb):
        cos_theta, cos_sigma, distance = illumination_geometry(point, normal, light)
        if cos_theta <= 0 or cos_sigma <= 0:
            continue  # назад источник не светит, либо точка на обратной стороне сферы относительно источника
        for channel in range(3):
            illuminance = light_rgb[channel] * cos_theta * cos_sigma / distance ** 2
            luminance[channel] += reflectance_rgb[channel] / math.pi * illuminance
    return luminance


def spectral_image(sphere_points: list[list[Vector | None]],
                   center: Vector,
                   lights: list[LightSource],
                   reflectance: list[float]) -> list[list[list[float]]]:
    """
    Спектральное изображение (в памяти, в абсолютных единицах): спектральная яркость L(λ) каждого пикселя.
    sphere_points - точка сферы для каждого пикселя (результат render)
    """
    zero_spectrum = [0.0] * len(reflectance)  # один общий список для всех пикселей без сферы
    image: list[list[list[float]]] = []
    for points_row in sphere_points:
        row: list[list[float]] = []
        for point in points_row:
            if point is None:
                row.append(zero_spectrum)  # в пиксель не попадает сфера
            else:
                normal = (point - center).normalize()
                row.append(spectral_luminance(point, normal, lights, reflectance))
        image.append(row)
    return image


def rgb_image(sphere_points: list[list[Vector | None]],
              center: Vector,
              lights: list[LightSource],
              lights_rgb: list[list[float]],
              reflectance_rgb: list[float]) -> list[list[list[float]]]:
    """RGB изображение (в абсолютных единицах), рассчитанное по RGB сцене."""
    image: list[list[list[float]]] = []
    for points_row in sphere_points:
        row: list[list[float]] = []
        for point in points_row:
            if point is None:
                row.append([0.0, 0.0, 0.0])  # в пиксель не попадает сфера
            else:
                normal = (point - center).normalize()
                row.append(rgb_luminance(point, normal, lights, lights_rgb, reflectance_rgb))
        image.append(row)
    return image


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
           radius: float) -> tuple[list[list[Vector | None]], float]:
    """
    Экран перпендикулярен направлению взгляда камеры, его центр лежит на оси взгляда.
    Через центр каждого пикселя из точки наблюдателя проводится луч и ищется его первое пересечение со сферой.

    Возвращает:
      sphere_points - точка сферы для каждого пикселя (None там, где сферы нет),
      height_real   - реальная высота экрана, кратная размеру пикселя.
    """
    viewer = camera.position
    pixel_size = width / width_resolution
    height_resolution = int(round(height / pixel_size))
    height_real = height_resolution * pixel_size

    sphere_points: list[list[Vector | None]] = []
    for row in range(height_resolution):
        points_row: list[Vector | None] = []
        for col in range(width_resolution):
            # центр пикселя в экранных координатах
            pixel_u = -width / 2 + (col + 0.5) * pixel_size
            pixel_v = height_real / 2 - (row + 0.5) * pixel_size
            pixel = camera.screen_point(pixel_u, pixel_v)
            points_row.append(find_intersection(viewer, pixel - viewer, center, radius))
        sphere_points.append(points_row)

    return sphere_points, height_real
