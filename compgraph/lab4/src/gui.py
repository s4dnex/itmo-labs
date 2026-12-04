import os
import tkinter as tk
from tkinter import filedialog

from PIL import Image
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from lighting import (Vector, LightSource, Camera, render,
                      spectral_luminance, spectral_image, rgb_luminance, rgb_image)
from spectrum import (WAVELENGTHS, DATA_DIR, BLACK_BODY_PATH, GREEN_SURFACE_PATH, load_spectrum, save_spectra,
                      spectrum_to_rgb, spectral_image_to_rgb, reflectance_to_rgb,
                      light_solutions, reflectance_solutions, average_solutions,
                      luminance_y, energy_luminance, max_abs, rms, to_monitor)

IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "img")
TABLE_ROWS = 14  # строк в одном столбце таблицы спектрограммы
MARK_LENGTH = 15  # длина меток границы половин на изображениях сравнения, пикс
COMPARISON_NAME = "spectra_comparison"  # имя файлов с результатами сравнения спектрограмм
# спектрограммы, построенные по цвету: ключ -> название в родительном падеже для сообщений
SPECTRUM_NAMES = {"light1": "источника 1", "light2": "источника 2", "surface": "сферы"}

IMAGE_TITLES = {"image_1": "image_1: Spectrum -> RGB",
                "image_2": "image_2: RGB -> RGB",
                "image_A": "image_A: RGB -> Spectrum -> RGB",
                "split_1_A": "image_1 <-> image_A",
                "split_2_A": "image_2 <-> image_A"}

# пара спектрограмм для сравнения: (заголовок, обозначение, исходная, построенная по цвету)
SpectrumPair = tuple[str, str, list[float], list[float]]
# изображение в мониторных единицах: строки пикселей, пиксель - (R, G, B)
MonitorImage = list[list[tuple[int, int, int]]]


def check_range(warnings: list[str], name: str, value: float, low: float, high: float) -> None:
    if value < low or value > high:
        warnings.append(f"{name} = {value:g} вне рекомендуемого диапазона [{low:g}; {high:g}]")


def format_point(point: Vector) -> str:
    return f"({point.x:8.1f}, {point.y:8.1f}, {point.z:8.1f})"


def format_rgb(rgb: list[float]) -> str:
    return f"({rgb[0]:9.4f}, {rgb[1]:9.4f}, {rgb[2]:9.4f})"


def to_pil(image: MonitorImage) -> Image.Image:
    """Список пикселей в изображение."""
    result = Image.new("RGB", (len(image[0]), len(image)))
    result.putdata([pixel for row in image for pixel in row])
    return result


def split_image(left_image: MonitorImage, right_image: MonitorImage) -> MonitorImage:
    """
    Изображение для сравнения. Граница половин отмечена белыми метками сверху и снизу.
    """
    middle = len(left_image[0]) // 2
    result = [left_row[:middle] + right_row[middle:] for left_row, right_row in zip(left_image, right_image)]
    for row in range(MARK_LENGTH):
        result[row][middle] = (255, 255, 255)
        result[-1 - row][middle] = (255, 255, 255)
    return result


def comparison_info(name_a: str,
                    name_b: str,
                    image_a: MonitorImage,
                    image_b: MonitorImage,
                    rgb_a: list[list[list[float]]],
                    rgb_b: list[list[list[float]]]) -> str:
    """Максимальная разность двух изображений в мониторных и в абсолютных единицах."""
    monitor_diff = 0  # макс. разность в мониторных единицах по всем пикселям и каналам
    for row_a, row_b in zip(image_a, image_b):
        for pixel_a, pixel_b in zip(row_a, row_b):
            for value_a, value_b in zip(pixel_a, pixel_b):
                monitor_diff = max(monitor_diff, abs(value_a - value_b))

    rgb_diff = 0.0  # макс. разность в абсолютных единицах
    rgb_max = 1e-12  # макс. значение обоих изображений
    for row_a, row_b in zip(rgb_a, rgb_b):
        for pixel_a, pixel_b in zip(row_a, row_b):
            for value_a, value_b in zip(pixel_a, pixel_b):
                rgb_diff = max(rgb_diff, abs(value_a - value_b))
                rgb_max = max(rgb_max, abs(value_a), abs(value_b))

    return (f"  {name_a} и {name_b}: макс. разность {monitor_diff} из 255 мониторных единиц, "
            f"в абс. единицах {rgb_diff:.4f} ({rgb_diff / rgb_max * 100:.2f}% от максимума)\n")


def point_info(name: str,
               point: Vector,
               viewer: Vector,
               center: Vector,
               lights: list[LightSource],
               reflectance: list[float],
               lights_rgb: list[list[float]],
               reflectance_rgb: list[float],
               restored_lights: list[LightSource],
               restored_reflectance: list[float]) -> str:
    """
    Яркость в одной заданной точке сферы по исходной спектральной сцене, по RGB сцене
    и по спектральной сцене, построенной из RGB сцены.
    """
    normal = (point - center).normalize()
    # точка видна наблюдателю, если нормаль "смотрит" в его сторону
    if (viewer - point).dot(normal) <= 0:
        return f"{name} {format_point(point)}: точка не видна наблюдателю\n"
    # источники, построенные по цвету, расположены там же, где исходные, - геометрия общая
    luminance = spectral_luminance(point, normal, lights, reflectance)
    restored_luminance = spectral_luminance(point, normal, restored_lights, restored_reflectance)
    rgb_1 = spectrum_to_rgb(luminance)
    rgb_2 = rgb_luminance(point, normal, lights, lights_rgb, reflectance_rgb)
    rgb_a = spectrum_to_rgb(restored_luminance)
    return (f"{name} {format_point(point)}:\n"
            f"    image_1: Le = {energy_luminance(luminance):10.4f}, "
            f"Y = {luminance_y(rgb_1):9.4f}, RGB = {format_rgb(rgb_1)}\n"
            f"    image_2: {'':17}Y = {luminance_y(rgb_2):9.4f}, RGB = {format_rgb(rgb_2)}\n"
            f"    image_A: Le = {energy_luminance(restored_luminance):10.4f}, "
            f"Y = {luminance_y(rgb_a):9.4f}, RGB = {format_rgb(rgb_a)}\n")


def restoration_info(name: str,
                     rgb: list[float],
                     restored_rgb: list[float],
                     found: int,
                     filtered: int,
                     original_values: list[float],
                     restored_values: list[float]) -> str:
    """Сведения о спектрограмме, построенной по цвету."""
    deviation = [restored_values[index] - original_values[index] for index in range(len(WAVELENGTHS))]
    return (f"  {name}: частных решений найдено {found}, отброшено K = {filtered}, использовано {found - filtered}\n"
            f"      RGB = {format_rgb(rgb)}, RGB построенной спектрограммы = {format_rgb(restored_rgb)}\n"
            f"      отклонение от исходной спектрограммы: макс. {max_abs(deviation):.4f}, "
            f"СКО {rms(deviation):.4f}\n")


def comparison_columns(pairs: list[SpectrumPair]) -> dict[str, list[float]]:
    """Столбцы таблицы сравнения."""
    columns: dict[str, list[float]] = {}
    for _, symbol, original, restored in pairs:
        columns[symbol] = original
        columns[f"{symbol}'"] = restored
        columns[f"Δ{symbol}"] = [restored[index] - original[index] for index in range(len(WAVELENGTHS))]
    return columns


def draw_comparison(figure: Figure, pairs: list[SpectrumPair]) -> None:
    """Графики исходных спектрограмм и спектрограмм, построенных по цвету."""
    for index, (title, symbol, original, restored) in enumerate(pairs):
        axes = figure.add_subplot(1, len(pairs), index + 1)
        axes.plot(WAVELENGTHS, original, "o-", markersize=3, lw=1.5, label=f"{symbol}(λ) исходная")
        axes.plot(WAVELENGTHS, restored, "s--", markersize=3, lw=1.2, label=f"{symbol}'(λ) по цвету")
        axes.set_xlim(WAVELENGTHS[0], WAVELENGTHS[-1])
        axes.set_ylim(0, max(max(original), max(restored), 1e-12) * 1.25)
        axes.set_xlabel("λ, нм", fontsize=8)
        axes.set_title(title, fontsize=9)
        axes.tick_params(labelsize=7)
        axes.legend(fontsize=7, loc="upper right")
        axes.grid(alpha=0.3)
    figure.tight_layout()


def comparison_table(pairs: list[SpectrumPair]) -> str:
    """Таблица сравнения спектрограмм текстом: значения по длинам волн, затем max|Δ| и СКО для разностей."""
    columns = comparison_columns(pairs)
    text = f"{'λ, нм':>9}" + "".join(f"{name:>10}" for name in columns) + "\n"
    for index, wavelength in enumerate(WAVELENGTHS):
        text += f"{wavelength:>9}" + "".join(f"{values[index]:10.4f}" for values in columns.values()) + "\n"
    for title, statistic in (("макс |Δ|", max_abs), ("СКО Δ", rms)):
        text += f"{title:>9}"
        for name, values in columns.items():
            text += f"{statistic(values):10.4f}" if name.startswith("Δ") else " " * 10
        text += "\n"
    return text


class SpectrumEditor:
    """
    Окно для задания спектрограммы в табличном виде.
    """

    def __init__(self, master: tk.Misc, title: str, column_name: str, values: list[float],
                 max_value: float | None, on_apply):
        self.column_name = column_name  # обозначение величины: kd или C
        self.max_value = max_value  # наибольшее допустимое значение (1 для kd)
        self.on_apply = on_apply
        self.loaded_name = ""  # имя последнего загруженного файла
        self.loaded_values: list[float] = []  # значения из этого файла

        self.window = tk.Toplevel(master)
        self.window.title(title)

        # таблица: длина волны - значение
        table = tk.Frame(self.window)
        table.pack(padx=8, pady=8)
        self.entries: list[tk.Entry] = []
        for index, wavelength in enumerate(WAVELENGTHS):
            column = index // TABLE_ROWS * 2
            row = index % TABLE_ROWS
            tk.Label(table, text=f"{wavelength} нм").grid(row=row, column=column, padx=(8, 2))
            entry = tk.Entry(table, width=10)
            entry.grid(row=row, column=column + 1, pady=1)
            self.entries.append(entry)

        buttons = tk.Frame(self.window)
        buttons.pack(fill=tk.X, padx=8)
        tk.Button(buttons, text="Загрузить из файла...", command=self.load).pack(side=tk.LEFT, padx=2)
        tk.Button(buttons, text="Сохранить в файл...", command=self.save).pack(side=tk.LEFT, padx=2)
        tk.Button(buttons, text="Закрыть", command=self.window.destroy).pack(side=tk.RIGHT, padx=2)
        tk.Button(buttons, text="Применить", command=self.apply).pack(side=tk.RIGHT, padx=2)

        self.status = tk.Label(self.window, anchor="w")
        self.status.pack(fill=tk.X, padx=8, pady=(4, 8))

        self.fill(values)

    def fill(self, values: list[float]) -> None:
        for entry, value in zip(self.entries, values):
            entry.delete(0, tk.END)
            entry.insert(0, f"{value:.6g}")

    def read_values(self) -> list[float] | None:
        """Значения таблицы или None, если таблица заполнена неверно."""
        values = []
        for wavelength, entry in zip(WAVELENGTHS, self.entries):
            try:
                value = float(entry.get().replace(",", "."))
            except ValueError:
                self.status.config(text=f"Ошибка: значение для λ = {wavelength} нм должно быть числом", fg="red")
                return None
            if value < 0 or (self.max_value is not None and value > self.max_value):
                self.status.config(text=f"Ошибка: значение для λ = {wavelength} нм должно быть от 0"
                                        + ("" if self.max_value is None else f" до {self.max_value:g}"), fg="red")
                return None
            values.append(value)
        return values

    def load(self) -> None:
        path = filedialog.askopenfilename(parent=self.window, initialdir=os.path.abspath(DATA_DIR),
                                          filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            values = load_spectrum(path)
        except (OSError, ValueError, IndexError) as error:
            self.status.config(text=f"Ошибка чтения файла: {error}", fg="red")
            return
        self.fill(values)
        self.loaded_name = os.path.splitext(os.path.basename(path))[0]
        self.loaded_values = values
        self.status.config(text=f"Загружено: {path}", fg="black")

    def save(self) -> None:
        values = self.read_values()
        if values is None:
            return
        path = filedialog.asksaveasfilename(parent=self.window, initialdir=os.path.abspath(DATA_DIR),
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            save_spectra(path, {self.column_name: values})
            self.status.config(text=f"Сохранено: {path}", fg="black")

    def apply(self) -> None:
        values = self.read_values()
        if values is None:
            return
        # если значения не меняли после загрузки из файла, спектрограмма называется по имени файла
        name = self.loaded_name if values == self.loaded_values else "задан вручную"
        self.on_apply(values, name)
        self.status.config(text=f"Спектрограмма {self.column_name}(λ) применена", fg="black")


def show_comparison(master: tk.Misc, pairs: list[SpectrumPair]) -> None:
    """
    Окно сравнения спектрограмм исходной спектральной сцены со спектрограммами,
    построенными по RGB сцене: графики и таблица значений.
    """
    window = tk.Toplevel(master)
    window.title("Сравнение спектрограмм")

    figure = Figure(figsize=(12, 3.2))
    draw_comparison(figure, pairs)
    canvas = FigureCanvasTkAgg(figure, master=window)
    canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
    canvas.draw()

    table = tk.Text(window, height=20, width=110, font=("Consolas", 9))
    table.insert(tk.END, comparison_table(pairs))
    table.config(state=tk.DISABLED)
    table.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)


class App:
    def __init__(self) -> None:
        self.black_body = load_spectrum(BLACK_BODY_PATH)
        self.entries: dict[str, tk.Entry] = {}
        # спектрограммы: ключ -> (имя, значения)
        self.spectra: dict[str, tuple[str, list[float]]] = {
            "surface": ("kd_green_500_570", load_spectrum(GREEN_SURFACE_PATH)),
            "light1": ("black_body_6500", self.black_body),
            "light2": ("black_body_6500", self.black_body)}
        # результаты последнего расчета для сохранения
        self.last_images: dict[str, MonitorImage] = {}
        self.last_pairs: list[SpectrumPair] = []
        self.last_info = ""
        # частные решения, найденные по RGB сцене: ключ -> список решений
        self.solutions: dict[str, list[list[float]]] = {}
        self.found_labels: dict[str, tk.Label] = {}  # надписи с числом найденных решений

        self.root = tk.Tk()
        self.root.title("ЛР 4. Моделирование цветных изображений")

        self.left_frame = tk.Frame(self.root)
        self.left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=8, pady=8)
        right_frame = tk.Frame(self.root)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.add_section("Экран")
        self.add_entry("width", "Ширина W, мм", "3000")
        self.add_entry("height", "Высота H, мм", "3000")
        self.add_entry("width_resolution", "Разрешение по ширине, пикс", "500")

        self.add_section("Сфера")
        self.add_entry("center_x", "Центр X, мм", "0")
        self.add_entry("center_y", "Центр Y, мм", "0")
        self.add_entry("center_z", "Центр Z, мм", "800")
        self.add_entry("radius", "Радиус R, мм", "800")
        self.add_spectrum_button("surface", "Спектр отражения kd(λ)")
        self.add_filtered_entry("surface", "1099")  # 80% от 1374 решений для зеленой сферы ЛР 3

        for number, defaults in ((1, ("-4000", "4000", "8000", "2000")), (2, ("4000", "-4000", "7000", "3000"))):
            self.add_section(f"Источник {number}")
            self.add_entry(f"light{number}_x", "X, мм", defaults[0])
            self.add_entry(f"light{number}_y", "Y, мм", defaults[1])
            self.add_entry(f"light{number}_z", "Z, мм", defaults[2])
            self.add_entry(f"light{number}_intensity", "I0, Вт/ср", defaults[3])
            self.add_entry(f"light{number}_dir_x", "Направление, x", "0")
            self.add_entry(f"light{number}_dir_y", "Направление, y", "0")
            self.add_entry(f"light{number}_dir_z", "Направление, z", "-1")
            self.add_spectrum_button(f"light{number}", "Спектр излучения C(λ)")
            self.add_filtered_entry(f"light{number}", "1526")  # 80% от 1908 решений для черного тела 6500 K

        self.add_section("Наблюдатель")
        self.add_entry("viewer_x", "x0, мм", "0")
        self.add_entry("viewer_y", "y0, мм", "0")
        self.add_entry("viewer_z", "z0, мм", "6000")
        self.add_entry("yaw", "Поворот по горизонтали, °", "0")
        self.add_entry("pitch", "Наклон по вертикали, °", "-90")
        self.add_entry("screen_distance", "Расстояние до экрана, мм", "6000")

        tk.Button(self.left_frame, text="Рассчитать", command=self.calculate).pack(fill=tk.X, pady=(8, 2))
        tk.Button(self.left_frame, text="Сравнение спектрограмм",
                  command=lambda: show_comparison(self.root, self.last_pairs)).pack(fill=tk.X, pady=2)
        tk.Button(self.left_frame, text="Сохранить изображения", command=self.save_images).pack(fill=tk.X, pady=2)

        # область для вывода изображений: image_1, image_2 (ЛР 3), image_A, их сравнение и спектрограммы
        self.figure = Figure(figsize=(10, 6.5))
        grid = self.figure.add_gridspec(2, 3, left=0.01, right=0.99, top=0.95, bottom=0.08,
                                        wspace=0.15, hspace=0.15)
        self.image_axes = {"image_1": self.figure.add_subplot(grid[0, 0]),
                           "image_2": self.figure.add_subplot(grid[0, 1]),
                           "image_A": self.figure.add_subplot(grid[0, 2]),
                           "split_1_A": self.figure.add_subplot(grid[1, 0]),
                           "split_2_A": self.figure.add_subplot(grid[1, 1])}
        self.spectra_axes = self.figure.add_subplot(grid[1, 2])
        self.canvas = FigureCanvasTkAgg(self.figure, master=right_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # область для вывода численных результатов
        self.info_text = tk.Text(right_frame, height=21, width=110, font=("Consolas", 9))
        self.info_text.pack(fill=tk.X)

    def add_section(self, title: str) -> None:
        tk.Label(self.left_frame, text=title, font=("Arial", 10, "bold")).pack(anchor="w", pady=(6, 0))

    def add_entry(self, key: str, text: str, default: str) -> None:
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text=text, width=26, anchor="w").pack(side=tk.LEFT)
        entry = tk.Entry(row, width=10)
        entry.insert(0, default)
        entry.pack(side=tk.LEFT)
        self.entries[key] = entry

    def add_spectrum_button(self, key: str, text: str) -> None:
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text=text, width=26, anchor="w").pack(side=tk.LEFT)
        tk.Button(row, text="Таблица", command=lambda: self.edit_spectrum(key, text)).pack(side=tk.LEFT)

    def add_filtered_entry(self, key: str, default: str) -> None:
        """Поле ввода числа отбрасываемых решений K и справа от него число найденных частных решений."""
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text="Отбрасываемые решения K", width=26, anchor="w").pack(side=tk.LEFT)
        entry = tk.Entry(row, width=10)
        entry.insert(0, default)
        entry.pack(side=tk.LEFT)
        self.entries[f"{key}_filtered"] = entry
        label = tk.Label(row, text="из -", anchor="w")
        label.pack(side=tk.LEFT, padx=(4, 0))
        self.found_labels[key] = label

    def find_solutions(self) -> None:
        """
        Частные решения по RGB сцене, полученной из текущей спектральной сцены,
        число найденных решений выводится справа от поля ввода K.
        """
        for number in (1, 2):
            intensity = self.get_float(f"light{number}_intensity")
            light_rgb = spectrum_to_rgb([intensity * value for value in self.spectra[f"light{number}"][1]])
            self.solutions[f"light{number}"] = light_solutions(light_rgb)
        reflectance_rgb = reflectance_to_rgb(self.spectra["surface"][1], self.black_body)
        self.solutions["surface"] = reflectance_solutions(reflectance_rgb, self.black_body)

        for key, label in self.found_labels.items():
            label.config(text=f"из {len(self.solutions[key])}")

    def edit_spectrum(self, key: str, text: str) -> None:
        """Окно для задания спектрограммы сферы или источника в табличном виде."""

        def apply(values: list[float], name: str) -> None:
            self.spectra[key] = (name, values)
            try:
                self.find_solutions()  # спектрограмма изменилась - изменилось и число частных решений
            except ValueError:
                pass  # I0 введено неверно, решения будут найдены при расчете

        values = self.spectra[key][1]
        if key == "surface":
            SpectrumEditor(self.root, f"Сфера: {text}", "kd", values, 1.0, apply)
        else:
            SpectrumEditor(self.root, f"Источник {key[-1]}: {text}", "C", values, None, apply)

    def get_float(self, key: str) -> float:
        return float(self.entries[key].get().replace(",", "."))

    def get_vector(self, key: str) -> Vector:
        return Vector(self.get_float(f"{key}_x"), self.get_float(f"{key}_y"), self.get_float(f"{key}_z"))

    def show_info(self, text: str, color: str = "black") -> None:
        self.info_text.delete("1.0", tk.END)
        self.info_text.insert(tk.END, text)
        self.info_text.config(fg=color)

    def calculate(self) -> None:
        try:
            width = self.get_float("width")
            height = self.get_float("height")
            width_resolution = int(self.get_float("width_resolution"))
            center = self.get_vector("center")
            radius = self.get_float("radius")
            viewer = self.get_vector("viewer")
            yaw = self.get_float("yaw")
            pitch = self.get_float("pitch")
            screen_distance = self.get_float("screen_distance")
            # число отбрасываемых решений K для источников и сферы
            filtered = {key: int(self.entries[f"{key}_filtered"].get()) for key in SPECTRUM_NAMES}
            light_positions = [self.get_vector(f"light{number}") for number in (1, 2)]
            light_intensities = [self.get_float(f"light{number}_intensity") for number in (1, 2)]
            light_directions = [self.get_vector(f"light{number}_dir") for number in (1, 2)]
        except ValueError:
            self.show_info("Ошибка: все параметры должны быть числами, K - целыми числами", "red")
            return

        # проверки параметров
        if width <= 0 or height <= 0 or radius <= 0 or screen_distance <= 0 or width_resolution <= 0:
            self.show_info("Ошибка: ширина, высота, разрешение, радиус и расстояние до экрана "
                           "должны быть положительными", "red")
            return
        pixel_size = width / width_resolution
        height_resolution = round(height / pixel_size)  # пиксели квадратные
        if not (200 <= width_resolution <= 800 and 200 <= height_resolution <= 800):
            self.show_info(f"Ошибка: разрешение {width_resolution} x {height_resolution} должно быть "
                           f"в диапазоне 200..800 пикселей (разрешение по высоте = H / размер пикселя)", "red")
            return
        if (viewer - center).length() <= radius:
            self.show_info("Ошибка: наблюдатель находится внутри сферы", "red")
            return
        if any(intensity <= 0 for intensity in light_intensities):
            self.show_info("Ошибка: сила излучения I0 должна быть положительной", "red")
            return
        if any(direction.length() == 0 for direction in light_directions):
            self.show_info("Ошибка: вектор направления источника не может быть нулевым", "red")
            return

        warnings: list[str] = []
        check_range(warnings, "W", width, 100, 10000)
        check_range(warnings, "H", height, 100, 10000)
        check_range(warnings, "xC", center.x, -10000, 10000)
        check_range(warnings, "yC", center.y, -10000, 10000)
        check_range(warnings, "zC", center.z, 0, 10000)
        for number in (1, 2):
            position = light_positions[number - 1]
            check_range(warnings, f"xL{number}", position.x, -10000, 10000)
            check_range(warnings, f"yL{number}", position.y, -10000, 10000)
            check_range(warnings, f"zL{number}", position.z, -10000, 10000)
            check_range(warnings, f"I0 источника {number}", light_intensities[number - 1], 0.01, 10000)

        self.show_info("Идет расчет...")
        self.root.update_idletasks()  # чтобы надпись появилась до начала долгого расчета

        # частные решения по RGB сцене, их число нужно для проверки K
        self.find_solutions()
        for key, name in SPECTRUM_NAMES.items():
            found = len(self.solutions[key])
            if found == 0:
                self.show_info(f"Ошибка: для {name} нет неотрицательных частных решений", "red")
                return
            if not 0 <= filtered[key] < found:
                self.show_info(f"Ошибка: число отбрасываемых решений K для {name} должно быть "
                               f"от 0 до {found - 1} (найдено {found} решений)", "red")
                return

        # исходная спектральная сцена
        reflectance = self.spectra["surface"][1]
        lights = [LightSource(position.x, position.y, position.z, intensity, self.spectra[f"light{number}"][1],
                              direction)
                  for number, position, intensity, direction
                  in zip((1, 2), light_positions, light_intensities, light_directions)]

        # RGB сцена, полученная из спектральной
        lights_rgb = [spectrum_to_rgb(light.spectral_intensity()) for light in lights]
        reflectance_rgb = reflectance_to_rgb(reflectance, self.black_body)

        # а) RGB сцена -> спектральное представление: среднее частных решений без K отброшенных
        restored_intensities = [average_solutions(self.solutions[f"light{number}"], filtered[f"light{number}"])
                                for number in (1, 2)]
        restored_reflectance = average_solutions(self.solutions["surface"], filtered["surface"])
        if max(restored_reflectance) > 1:
            warnings.append(f"Построенный по цвету kd(λ) сферы превышает 1 "
                            f"(макс. {max(restored_reflectance):.4f}): условие kd(λ) <= 1 не выполнено, "
                            f"можно увеличить K для сферы")
        # по цвету строится спектральная сила излучения, спектрограмма источника
        restored_lights = [LightSource(light.position.x, light.position.y, light.position.z, light.intensity,
                                       [value / light.intensity for value in restored], light.direction)
                           for light, restored in zip(lights, restored_intensities)]
        pairs: list[SpectrumPair] = [("Источник 1: C(λ)", "C1", lights[0].spectrum, restored_lights[0].spectrum),
                                     ("Источник 2: C(λ)", "C2", lights[1].spectrum, restored_lights[1].spectrum),
                                     ("Сфера: kd(λ)", "kd", reflectance, restored_reflectance)]

        # трассировка лучей
        camera = Camera(viewer, yaw, pitch, screen_distance)
        sphere_points, height_real = render(width, height, width_resolution, camera, center, radius)
        on_border = (any(point is not None for point in sphere_points[0])
                     or any(point is not None for point in sphere_points[-1])
                     or any(row[0] is not None or row[-1] is not None for row in sphere_points))
        if on_border:
            warnings.append("Сфера не помещается в область видимости целиком")

        # спектральная сцена -> спектральное изображение -> RGB (абс. ед.) -> RGB (мониторные ед.)
        spectral_image_1 = spectral_image(sphere_points, center, lights, reflectance)
        rgb_image_1 = spectral_image_to_rgb(spectral_image_1)
        image_1 = to_monitor(rgb_image_1)
        del spectral_image_1  # освобождение памяти перед формированием второго спектрального изображения

        # RGB сцена, полученная из спектральной -> RGB (абс. ед.) -> RGB (мониторные ед.)
        rgb_image_2 = rgb_image(sphere_points, center, lights, lights_rgb, reflectance_rgb)
        image_2 = to_monitor(rgb_image_2)

        # спектральное представление RGB сцены -> спектральное изображение (в памяти, абс. ед.)
        #    -> RGB (абс. ед.) -> RGB (мониторные ед.)
        spectral_image_a = spectral_image(sphere_points, center, restored_lights, restored_reflectance)
        rgb_image_a = spectral_image_to_rgb(spectral_image_a)
        image_a = to_monitor(rgb_image_a)

        text = (f"Разрешение: {width_resolution} x {height_resolution}, размер пикселя {pixel_size:.2f} мм; "
                f"спектральное изображение image_A в памяти: {height_resolution} x {width_resolution} пикселей "
                f"по {len(WAVELENGTHS)} значений L(λ)\n")
        text += (f"Спектрограммы: kd(λ) сферы - {self.spectra['surface'][0]}; "
                 f"C(λ) источника 1 - {self.spectra['light1'][0]}; C(λ) источника 2 - {self.spectra['light2'][0]}\n")

        # сравнение спектрограмм, построенных по цвету, с исходными
        text += ("\nПостроение спектра по цвету (отброшено K частных решений с наибольшими значениями; "
                 "опорный источник для kd - черное тело 6500 K):\n")
        for number in (1, 2):
            key = f"light{number}"
            text += restoration_info(f"Источник {number}", lights_rgb[number - 1],
                                     spectrum_to_rgb(restored_intensities[number - 1]),
                                     len(self.solutions[key]), filtered[key],
                                     lights[number - 1].spectrum, restored_lights[number - 1].spectrum)
        text += restoration_info("Сфера kd", reflectance_rgb, reflectance_to_rgb(restored_reflectance, self.black_body),
                                 len(self.solutions["surface"]), filtered["surface"],
                                 reflectance, restored_reflectance)

        # поиск пикселей сферы с максимальной и минимальной яркостью Y (абс. ед.)
        text += "\nimage_A (координаты в мм, яркость в Вт/(м²·ср)):\n"
        brightest = darkest = None  # (строка, столбец)
        max_y = min_y = 0.0
        for row in range(len(sphere_points)):
            for col in range(len(sphere_points[row])):
                if sphere_points[row][col] is None:
                    continue  # в пиксель не попадает сфера
                y = luminance_y(rgb_image_a[row][col])
                if brightest is None or y > max_y:
                    brightest, max_y = (row, col), y
                if darkest is None or y < min_y:
                    darkest, min_y = (row, col), y
        if brightest is None:
            text += "  Сфера не попадает на экран\n"
        else:
            for title, (row, col) in (("Макс.", brightest), ("Мин. ", darkest)):
                text += (f"  {title} яркость в точке {format_point(sphere_points[row][col])}: "
                         f"Le = {energy_luminance(spectral_image_a[row][col]):.4f}, "
                         f"Y = {luminance_y(rgb_image_a[row][col]):.4f}, "
                         f"RGB = {format_rgb(rgb_image_a[row][col])}\n")

        # сравнение изображений
        text += "Сравнение изображений:\n"
        text += comparison_info("image_A", "image_1", image_a, image_1, rgb_image_a, rgb_image_1)
        text += comparison_info("image_A", "image_2", image_a, image_2, rgb_image_a, rgb_image_2)
        text += comparison_info("image_1", "image_2", image_1, image_2, rgb_image_1, rgb_image_2)

        # яркость в трех точках сферы
        text += "\nЯркость в трех точках сферы (координаты в мм, яркость в Вт/(м²·ср)):\n"
        points = (("Точка 1", center + Vector(0.0, 0.0, 1.0) * radius),
                  ("Точка 2", center + Vector(1.0, 0.0, 1.0).normalize() * radius),
                  ("Точка 3", center + Vector(-1.0, -1.0, 1.0).normalize() * radius))
        for name, point in points:
            text += point_info(name, point, viewer, center, lights, reflectance, lights_rgb, reflectance_rgb,
                               restored_lights, restored_reflectance)

        if len(warnings) > 0:
            text += "\nПредупреждения:\n"
            for warning in warnings:
                text += "  - " + warning + "\n"

        self.show_info(text, "red" if len(warnings) > 0 else "black")
        self.last_info = text
        self.last_pairs = pairs
        self.last_images = {"image_1": image_1, "image_2": image_2, "image_A": image_a,
                            "split_1_A": split_image(image_1, image_a),
                            "split_2_A": split_image(image_2, image_a)}

        # вывод изображений
        extent = (-width / 2, width / 2, -height_real / 2, height_real / 2)
        for name, axes in self.image_axes.items():
            axes.clear()
            axes.imshow(to_pil(self.last_images[name]), extent=extent)
            axes.set_title(IMAGE_TITLES[name], fontsize=9)
            axes.set_axis_off()

        # исходные спектрограммы и построенные по цвету
        # обе нормированы на максимум исходной
        axes = self.spectra_axes
        axes.clear()
        for _, symbol, original, restored in pairs:
            scale = max(max(original), 1e-12)
            line = axes.plot(WAVELENGTHS, [value / scale for value in original], "-", lw=1.5,
                             label=f"{symbol}(λ)")[0]
            axes.plot(WAVELENGTHS, [value / scale for value in restored], "--", lw=1, color=line.get_color(),
                      label=f"{symbol}'(λ)")
        axes.set_xlim(WAVELENGTHS[0], WAVELENGTHS[-1])
        axes.set_ylim(bottom=0)
        axes.set_xlabel("λ, нм", fontsize=8)
        axes.tick_params(labelsize=7)
        axes.set_title("Спектрограммы / макс. исходной", fontsize=9)
        axes.legend(fontsize=6, loc="upper left")
        axes.grid(alpha=0.3)
        self.canvas.draw()

    def save_images(self) -> None:
        if not self.last_images:
            return
        os.makedirs(IMG_DIR, exist_ok=True)
        directory = filedialog.askdirectory(initialdir=os.path.abspath(IMG_DIR),
                                            title="Папка для сохранения изображений")
        if not directory:
            return
        for name, image in self.last_images.items():
            to_pil(image).save(os.path.join(directory, f"{name}.png"))
        # результаты сравнения спектрограмм: таблица и графики
        save_spectra(os.path.join(directory, f"{COMPARISON_NAME}.csv"), comparison_columns(self.last_pairs))
        figure = Figure(figsize=(12, 3.2))
        draw_comparison(figure, self.last_pairs)
        figure.savefig(os.path.join(directory, f"{COMPARISON_NAME}.png"), dpi=150)
        with open(os.path.join(directory, "results.txt"), "w", encoding="utf-8") as file:
            file.write(self.last_info)

    def run(self) -> None:
        self.calculate()
        self.root.mainloop()
