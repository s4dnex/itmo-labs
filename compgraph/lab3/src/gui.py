import math
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog

import numpy as np
from PIL import Image
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from lighting import (Vector, LightSource, Camera, light_factors, look_at_angles, render,
                      spectral_luminance, rgb_luminance)
from spectrum import (WAVELENGTHS, STEP, DATA_DIR, BLACK_BODY_PATH, LUMINANCE_WEIGHTS,
                      load_spectrum, save_spectrum, spectrum_to_rgb, reflectance_to_rgb, to_monitor, to_gray)

IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "img")
AUTO_CALCULATE_DELAY_MS = 700  # пауза после ввода, после которой запускается пересчет
TABLE_ROWS = 14  # строк в одном столбце таблицы спектрограммы
MANUAL_NAME = "задан вручную"
BLACK_BODY_NAME = "black_body_6500"  # спектр источников по умолчанию
IDEAL_DIFFUSER_NAME = "kd = 1"

IMAGE_TITLES = {"image_1": "Рис. 1: Spectrum -> RGB",
                "image_2": "Рис. 2: RGB scene -> RGB",
                "image_1_gray": "Рис. 1: серые тона",
                "image_2_gray": "Рис. 2: серые тона",
                "diff": "Разница"}


def check_range(warnings: list[str], name: str, value: float, low: float, high: float) -> None:
    if value < low or value > high:
        warnings.append(f"{name} = {value:g} вне рекомендуемого диапазона [{low:g}; {high:g}]")


def format_point(point: Vector) -> str:
    return f"({point.x:8.1f}, {point.y:8.1f}, {point.z:8.1f})"


def format_rgb(rgb: np.ndarray) -> str:
    return f"({rgb[0]:9.4f}, {rgb[1]:9.4f}, {rgb[2]:9.4f})"


def point_info(name: str,
               point: Vector,
               viewer: Vector,
               center: Vector,
               lights: list[LightSource],
               reflectance: np.ndarray,
               lights_rgb: np.ndarray,
               reflectance_rgb: np.ndarray) -> str:
    """Яркость в одной заданной точке сферы по спектральной и по RGB сцене."""
    normal = (point - center).normalize()
    # точка видна наблюдателю, если нормаль "смотрит" в его сторону
    if (viewer - point).dot(normal) <= 0:
        return f"{name} {format_point(point)}: точка не видна наблюдателю\n"
    factors = np.array(light_factors(point, normal, lights))
    luminance = spectral_luminance(factors, lights, reflectance)
    rgb_1 = spectrum_to_rgb(luminance)
    rgb_2 = rgb_luminance(factors, lights_rgb, reflectance_rgb)
    return (f"{name} {format_point(point)}: Le = {luminance.sum() * STEP:.4f} Вт/(м²·ср), "
            f"Y = {rgb_1 @ LUMINANCE_WEIGHTS:.4f}\n"
            f"    RGB спектр. сцены = {format_rgb(rgb_1)}\n"
            f"    RGB RGB сцены     = {format_rgb(rgb_2)}\n")


def parse_number(text: str) -> float:
    return float(text.strip().replace(",", "."))


def parse_clipboard(text: str) -> np.ndarray:
    """
    Значения спектрограммы из скопированной таблицы (например, из Excel):
    либо строки "λ; значение" (строки с другими длинами волн пропускаются),
    либо столбец из len(WAVELENGTHS) значений подряд. Строки, которые не являются числами, пропускаются.
    """
    pairs: dict[float, float] = {}
    column: list[float] = []
    for line in text.splitlines():
        separator = "\t" if "\t" in line else ";" if ";" in line else None
        try:
            numbers = [parse_number(part) for part in line.split(separator) if part.strip()]
        except ValueError:
            continue  # заголовок
        if len(numbers) >= 2:
            pairs[numbers[0]] = numbers[1]
        elif len(numbers) == 1:
            column.append(numbers[0])

    if pairs:
        missing = [wavelength for wavelength in WAVELENGTHS if wavelength not in pairs]
        if missing:
            raise ValueError(f"нет значения для λ = {missing[0]} нм")
        return np.array([pairs[wavelength] for wavelength in WAVELENGTHS])
    if len(column) != len(WAVELENGTHS):
        raise ValueError(f"нужно {len(WAVELENGTHS)} значений (380..780 нм с шагом 10 нм), "
                         f"а в буфере {len(column)}")
    return np.array(column)


class SpectrumEditor:
    """
    Окно для задания спектрограммы в табличном виде: значение для каждой длины волны 380..780 нм с шагом 10 нм.
    on_apply(values, name) вызывается при нажатии "Применить".
    """

    def __init__(self,
                 master: tk.Misc,
                 title: str,
                 column_name: str,
                 values: np.ndarray,
                 name: str,
                 max_value: float | None,
                 file_dir: str,
                 templates: dict[str, np.ndarray],
                 on_apply: Callable[[np.ndarray, str], None]):
        self.column_name = column_name  # обозначение величины
        self.name = name  # имя спектрограммы
        self.max_value = max_value
        self.file_dir = file_dir
        self.on_apply = on_apply
        self.filling = False  # значения меняются программно, а не вручную

        self.window = tk.Toplevel(master)
        self.window.title(title)
        self.window.resizable(False, False)

        body = tk.Frame(self.window)
        body.pack(padx=8, pady=8)

        # таблица: длина волны - значение
        table = tk.Frame(body)
        table.pack(side=tk.LEFT, anchor="n")
        self.vars: list[tk.StringVar] = []
        for index, wavelength in enumerate(WAVELENGTHS):
            column = index // TABLE_ROWS * 2
            row = index % TABLE_ROWS + 1
            if row == 1:
                tk.Label(table, text="λ, нм", font=("Arial", 9, "bold")).grid(row=0, column=column, padx=(8, 2))
                tk.Label(table, text=f"{column_name}(λ)", font=("Arial", 9, "bold")).grid(row=0, column=column + 1)
            tk.Label(table, text=str(wavelength), anchor="e", width=4).grid(row=row, column=column, padx=(8, 2))
            var = tk.StringVar()
            var.trace_add("write", lambda *args: self.on_change())
            tk.Entry(table, textvariable=var, width=10).grid(row=row, column=column + 1, pady=1)
            self.vars.append(var)

        # предпросмотр спектрограммы
        self.figure = Figure(figsize=(4, 3))
        self.axes = self.figure.add_subplot()
        self.canvas = FigureCanvasTkAgg(self.figure, master=body)
        self.canvas.get_tk_widget().pack(side=tk.LEFT, padx=(12, 0), anchor="n")

        tools = tk.Frame(self.window)
        tools.pack(fill=tk.X, padx=8)
        tk.Label(tools, text="Заполнить:").pack(side=tk.LEFT)
        for template_name, template in templates.items():
            tk.Button(tools, text=template_name,
                      command=lambda n=template_name, t=template: self.fill(t, n)).pack(side=tk.LEFT, padx=2)
        self.fill_var = tk.StringVar(value="1")
        tk.Entry(tools, textvariable=self.fill_var, width=6).pack(side=tk.LEFT, padx=(8, 2))
        tk.Button(tools, text="все значения", command=self.fill_constant).pack(side=tk.LEFT)
        tk.Button(tools, text="Вставить из буфера", command=self.paste).pack(side=tk.LEFT, padx=(8, 2))

        files = tk.Frame(self.window)
        files.pack(fill=tk.X, padx=8, pady=(4, 0))
        tk.Button(files, text="Загрузить из файла...", command=self.load).pack(side=tk.LEFT, padx=2)
        tk.Button(files, text="Сохранить в файл...", command=self.save).pack(side=tk.LEFT, padx=2)
        tk.Button(files, text="Закрыть", command=self.window.destroy).pack(side=tk.RIGHT, padx=2)
        tk.Button(files, text="Применить", command=self.apply).pack(side=tk.RIGHT, padx=2)

        self.status = tk.Label(self.window, anchor="w", justify=tk.LEFT)
        self.status.pack(fill=tk.X, padx=8, pady=(4, 8))

        self.fill(values, name)

    def exists(self) -> bool:
        return bool(self.window.winfo_exists())

    def lift(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def show_status(self, text: str, color: str = "black") -> None:
        self.status.config(text=text, fg=color)

    def fill(self, values: np.ndarray, name: str) -> None:
        self.filling = True
        for var, value in zip(self.vars, values):
            var.set(f"{value:.6g}")
        self.filling = False
        self.name = name
        self.update_view()

    def fill_constant(self) -> None:
        try:
            value = parse_number(self.fill_var.get())
        except ValueError:
            self.show_status("Ошибка: значение для заполнения должно быть числом", "red")
            return
        self.fill(np.full(len(WAVELENGTHS), value), MANUAL_NAME)

    def paste(self) -> None:
        try:
            values = parse_clipboard(self.window.clipboard_get())
        except tk.TclError:
            self.show_status("Буфер обмена пуст", "red")
            return
        except ValueError as error:
            self.show_status(f"Ошибка вставки: {error}", "red")
            return
        self.fill(values, MANUAL_NAME)

    def load(self) -> None:
        path = filedialog.askopenfilename(parent=self.window, initialdir=os.path.abspath(self.file_dir),
                                          title="Спектрограмма", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            values = load_spectrum(path)
        except (OSError, ValueError, IndexError) as error:
            self.show_status(f"Ошибка чтения файла: {error}", "red")
            return
        self.fill(values, os.path.splitext(os.path.basename(path))[0])

    def save(self) -> None:
        values = self.read_values()
        if values is None:
            return
        path = filedialog.asksaveasfilename(parent=self.window, initialdir=os.path.abspath(self.file_dir),
                                            title="Сохранить спектрограмму", defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        save_spectrum(path, values, self.column_name)
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.show_status(f"Сохранено: {path}")

    def read_values(self) -> np.ndarray | None:
        """Значения таблицы или None (с сообщением об ошибке), если таблица заполнена неверно."""
        values = []
        for wavelength, var in zip(WAVELENGTHS, self.vars):
            try:
                value = parse_number(var.get())
            except ValueError:
                self.show_status(f"Ошибка: значение для λ = {wavelength} нм должно быть числом", "red")
                return None
            if value < 0 or (self.max_value is not None and value > self.max_value):
                upper = "" if self.max_value is None else f" и не больше {self.max_value:g}"
                self.show_status(f"Ошибка: значение для λ = {wavelength} нм должно быть "
                                 f"не меньше 0{upper}", "red")
                return None
            values.append(value)
        return np.array(values)

    def on_change(self) -> None:
        """Значение в таблице изменено вручную."""
        if self.filling:
            return
        self.name = MANUAL_NAME
        self.update_view()

    def update_view(self) -> None:
        values = self.read_values()
        if values is not None:
            if self.name == MANUAL_NAME:
                self.show_status(f"Спектрограмма {self.column_name}(λ) задана вручную")
            else:
                self.show_status(f"Спектрограмма {self.column_name}(λ): {self.name}")
        self.draw()

    def draw(self) -> None:
        values = []
        for var in self.vars:
            try:
                values.append(parse_number(var.get()))
            except ValueError:
                values.append(np.nan)  # неверные значения не рисуются
        self.axes.clear()
        self.axes.plot(WAVELENGTHS, values, "o-", markersize=3)
        self.axes.set_xlim(WAVELENGTHS[0], WAVELENGTHS[-1])
        if self.max_value is not None:
            self.axes.set_ylim(0, self.max_value * 1.05)
        else:
            self.axes.set_ylim(bottom=0)
        self.axes.set_xlabel("λ, нм", fontsize=8)
        self.axes.set_title(f"{self.column_name}(λ)", fontsize=9)
        self.axes.tick_params(labelsize=7)
        self.axes.grid(alpha=0.3)
        self.figure.tight_layout()
        self.canvas.draw_idle()

    def apply(self) -> None:
        values = self.read_values()
        if values is None:
            return
        self.on_apply(values, self.name)
        self.show_status(f"Спектрограмма {self.column_name}(λ) применена")


class App:
    def __init__(self) -> None:
        self.last_images: dict[str, np.ndarray] = {}  # последние изображения для сохранения
        self.entries: dict[str, tk.Entry] = {}
        self.entry_vars: list[tk.StringVar] = []  # ссылки на переменные полей
        self.defaults: dict[str, str] = {}  # значения по умолчанию
        self.spectra: dict[str, tuple[str, np.ndarray]] = {}  # спектрограммы: ключ -> (имя, значения)
        self.spectrum_defaults: dict[str, tuple[str, np.ndarray]] = {}
        self.editors: dict[str, SpectrumEditor] = {}  # открытые окна редактирования спектрограмм
        self.pending_calculation: str | None = None  # отложенный пересчет
        self.updating_fields = False  # поля, которым пересчет не нужен

        self.black_body = load_spectrum(BLACK_BODY_PATH)

        self.root = tk.Tk()
        self.root.title("ЛР 3. Моделирование цветных изображений")

        self.left_frame = tk.Frame(self.root)
        self.left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=8, pady=8)

        self.right_frame = tk.Frame(self.root)
        self.right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.add_section("Экран")
        self.add_entry("width", "Ширина W, мм", "3000")
        self.add_entry("height", "Высота H, мм", "3000")
        self.add_entry("width_resolution", "Разрешение по ширине, пикс", "500")
        self.height_resolution_label = tk.Label(self.left_frame, text="Разрешение по высоте, пикс = ?",
                                                anchor="w")
        self.height_resolution_label.pack(anchor="w")

        self.add_section("Сфера")
        self.add_entry("center_x", "Центр X, мм", "0")
        self.add_entry("center_y", "Центр Y, мм", "0")
        self.add_entry("center_z", "Центр Z, мм", "800")
        self.add_entry("radius", "Радиус R, мм", "800")
        self.add_spectrum_row("surface", "Спектр отражения kd(λ)", IDEAL_DIFFUSER_NAME,
                              np.ones(len(WAVELENGTHS)))

        self.add_section("Источник 1")
        self.add_entry("light1_x", "X, мм", "-4000")
        self.add_entry("light1_y", "Y, мм", "4000")
        self.add_entry("light1_z", "Z, мм", "8000")
        self.add_entry("light1_intensity", "I0, Вт/ср", "2000")
        self.add_spectrum_row("light1", "Спектр излучения C(λ)", BLACK_BODY_NAME, self.black_body)
        self.add_vector_entry("light1_dir", "Направление (x, y, z)", ("0", "0", "-1"))
        self.light1_enabled = tk.BooleanVar(value=True)
        tk.Checkbutton(self.left_frame, text="включен", variable=self.light1_enabled,
                       command=self.calculate).pack(anchor="w")

        self.add_section("Источник 2")
        self.add_entry("light2_x", "X, мм", "4000")
        self.add_entry("light2_y", "Y, мм", "-4000")
        self.add_entry("light2_z", "Z, мм", "7000")
        self.add_entry("light2_intensity", "I0, Вт/ср", "3000")
        self.add_spectrum_row("light2", "Спектр излучения C(λ)", BLACK_BODY_NAME, self.black_body)
        self.add_vector_entry("light2_dir", "Направление (x, y, z)", ("0", "0", "-1"))
        self.light2_enabled = tk.BooleanVar(value=True)
        tk.Checkbutton(self.left_frame, text="включен", variable=self.light2_enabled,
                       command=self.calculate).pack(anchor="w")

        self.add_section("Наблюдатель")
        self.add_entry("viewer_x", "x0, мм", "0")
        self.add_entry("viewer_y", "y0, мм", "0")
        self.add_entry("viewer_z", "z0, мм", "6000")
        self.add_entry("yaw", "Поворот по горизонтали, °", "0")
        self.add_entry("pitch", "Наклон по вертикали, °", "-90")
        self.add_entry("screen_distance", "Расстояние до экрана, мм", "6000")
        self.look_at_sphere = tk.BooleanVar(value=True)
        tk.Checkbutton(self.left_frame, text="смотреть на центр сферы", variable=self.look_at_sphere,
                       command=self.on_look_at_toggle).pack(anchor="w")
        self.update_angle_entries_state()

        buttons_frame = tk.Frame(self.left_frame)
        buttons_frame.pack(fill=tk.X, pady=(6, 2))
        tk.Button(buttons_frame, text="Рассчитать",
                  command=self.calculate).pack(side=tk.LEFT, padx=2)
        tk.Button(buttons_frame, text="Сбросить",
                  command=self.reset).pack(side=tk.LEFT, padx=2)
        files_frame = tk.Frame(self.left_frame)
        files_frame.pack(fill=tk.X)
        tk.Button(files_frame, text="Сохранить изображения",
                  command=self.save_images).pack(side=tk.LEFT, padx=2)
        tk.Button(files_frame, text="Открыть изображения",
                  command=self.open_images).pack(side=tk.LEFT, padx=2)

        # область для вывода изображений: цветные, их разность, в тонах серого и спектрограммы
        self.figure = Figure(figsize=(10, 6.5))
        grid = self.figure.add_gridspec(2, 3, left=0.01, right=0.99, top=0.95, bottom=0.08,
                                        wspace=0.05, hspace=0.15)
        self.image_axes = {"image_1": self.figure.add_subplot(grid[0, 0]),
                           "image_2": self.figure.add_subplot(grid[0, 1]),
                           "diff": self.figure.add_subplot(grid[0, 2]),
                           "image_1_gray": self.figure.add_subplot(grid[1, 0]),
                           "image_2_gray": self.figure.add_subplot(grid[1, 1])}
        self.spectra_axes = self.figure.add_subplot(grid[1, 2])
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.right_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # область для вывода численных результатов
        self.info_text = tk.Text(self.right_frame, height=21, width=110, font=("Consolas", 9))
        self.info_text.pack(fill=tk.X)

    def add_section(self, title: str) -> None:
        label = tk.Label(self.left_frame, text=title, font=("Arial", 10, "bold"))
        label.pack(anchor="w", pady=(6, 0))

    def add_entry(self, key: str, text: str, default: str) -> None:
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text=text, width=26, anchor="w").pack(side=tk.LEFT)
        self.make_entry(row, key, default, 10).pack(side=tk.LEFT)

    def make_entry(self, parent: tk.Frame, key: str, default: str, width: int) -> tk.Entry:
        var = tk.StringVar(value=default)
        var.trace_add("write", lambda *args: self.schedule_calculate())
        entry = tk.Entry(parent, width=width, textvariable=var)
        entry.bind("<Return>", lambda event: self.calculate())
        self.entry_vars.append(var)
        self.entries[key] = entry
        self.defaults[key] = default
        return entry

    def add_vector_entry(self, key: str, text: str, defaults: tuple[str, str, str]) -> None:
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text=text, width=26, anchor="w").pack(side=tk.LEFT)
        for axis, default in zip("xyz", defaults):
            self.make_entry(row, f"{key}_{axis}", default, 5).pack(side=tk.LEFT, padx=(0, 2))

    def add_spectrum_row(self, key: str, text: str, default_name: str, default_values: np.ndarray) -> None:
        row = tk.Frame(self.left_frame)
        row.pack(fill=tk.X)
        tk.Label(row, text=text, width=26, anchor="w").pack(side=tk.LEFT)
        tk.Button(row, text="Таблица", command=lambda: self.edit_spectrum(key, text)).pack(side=tk.LEFT, padx=2)
        self.spectrum_defaults[key] = (default_name, default_values)
        self.set_spectrum(key, default_values, default_name)

    def set_spectrum(self, key: str, values: np.ndarray, name: str) -> None:
        self.spectra[key] = (name, values)

    def edit_spectrum(self, key: str, text: str) -> None:
        """Окно для задания спектрограммы в табличном виде."""
        editor = self.editors.get(key)
        if editor is not None and editor.exists():
            editor.lift()
            return

        def apply(values: np.ndarray, name: str) -> None:
            self.set_spectrum(key, values, name)
            self.calculate()

        name, values = self.spectra[key]
        if key == "surface":
            editor = SpectrumEditor(self.root, f"Сфера: {text}", "kd", values, name, max_value=1.0,
                                    file_dir=DATA_DIR, templates={}, on_apply=apply)
        else:
            editor = SpectrumEditor(self.root, f"Источник {key[-1]}: {text}", "C", values, name, max_value=None,
                                    file_dir=DATA_DIR, templates={BLACK_BODY_NAME: self.black_body},
                                    on_apply=apply)
        self.editors[key] = editor

    def get_vector(self, key: str) -> Vector:
        return Vector(self.get_float(f"{key}_x"), self.get_float(f"{key}_y"), self.get_float(f"{key}_z"))

    def schedule_calculate(self) -> None:
        if self.updating_fields:
            return
        if self.pending_calculation is not None:
            self.root.after_cancel(self.pending_calculation)
        self.pending_calculation = self.root.after(AUTO_CALCULATE_DELAY_MS, self.calculate)

    def set_entry(self, key: str, value: str) -> None:
        entry = self.entries[key]
        state = entry.cget("state")
        self.updating_fields = True
        entry.config(state=tk.NORMAL)
        entry.delete(0, tk.END)
        entry.insert(0, value)
        entry.config(state=state)
        self.updating_fields = False

    def update_angle_entries_state(self) -> None:
        # в режиме слежения за сферой углы вычисляются автоматически и вручную не меняются
        state = tk.DISABLED if self.look_at_sphere.get() else tk.NORMAL
        self.entries["yaw"].config(state=state)
        self.entries["pitch"].config(state=state)

    def on_look_at_toggle(self) -> None:
        self.update_angle_entries_state()
        self.calculate()

    def reset(self) -> None:
        self.light1_enabled.set(True)
        self.light2_enabled.set(True)
        self.look_at_sphere.set(True)
        self.update_angle_entries_state()
        for key in self.entries:
            self.set_entry(key, self.defaults[key])
        for key, (name, values) in self.spectrum_defaults.items():
            self.set_spectrum(key, values, name)
            editor = self.editors.get(key)
            if editor is not None and editor.exists():
                editor.fill(values, name)
        self.calculate()

    def get_float(self, key: str) -> float:
        return float(self.entries[key].get().replace(",", "."))

    def show_info(self, text: str, color: str = "black") -> None:
        self.info_text.config(state=tk.NORMAL)
        self.info_text.delete("1.0", tk.END)
        self.info_text.insert(tk.END, text)
        self.info_text.config(state=tk.DISABLED, fg=color)

    def calculate(self) -> None:
        if self.pending_calculation is not None:
            self.root.after_cancel(self.pending_calculation)
            self.pending_calculation = None

        try:
            width = self.get_float("width")
            height = self.get_float("height")
            width_resolution = int(self.get_float("width_resolution"))
            center = Vector(self.get_float("center_x"), self.get_float("center_y"), self.get_float("center_z"))
            radius = self.get_float("radius")
            viewer = self.get_vector("viewer")
            yaw = self.get_float("yaw")
            pitch = self.get_float("pitch")
            screen_distance = self.get_float("screen_distance")

            light_params = [(self.get_vector(f"light{number}"),
                             self.get_float(f"light{number}_intensity"),
                             self.get_vector(f"light{number}_dir")) for number in (1, 2)]
        except ValueError:
            self.show_info("Ошибка: все параметры должны быть числами", "red")
            return

        reflectance = self.spectra["surface"][1]
        light_spectra = [self.spectra[f"light{number}"][1] for number in (1, 2)]

        if any(direction.length() == 0 for _, _, direction in light_params):
            self.show_info("Ошибка: вектор направления источника не может быть нулевым", "red")
            return
        light1, light2 = [LightSource(position.x, position.y, position.z, intensity, spectrum, direction)
                          for (position, intensity, direction), spectrum in zip(light_params, light_spectra)]

        # включенные источники с их номерами
        numbered_lights = [(number, light) for number, light, enabled in
                           ((1, light1, self.light1_enabled.get()), (2, light2, self.light2_enabled.get()))
                           if enabled]
        lights = [light for _, light in numbered_lights]

        # проверки параметров
        if width <= 0 or height <= 0 or radius <= 0 or screen_distance <= 0:
            self.show_info("Ошибка: ширина, высота, радиус и расстояние до экрана "
                           "должны быть положительными", "red")
            return
        if (viewer - center).length() <= radius:
            self.show_info("Ошибка: наблюдатель находится внутри сферы", "red")
            return

        if self.look_at_sphere.get():
            yaw, pitch = look_at_angles(viewer, center)
            self.set_entry("yaw", f"{yaw:.1f}")
            self.set_entry("pitch", f"{pitch:.1f}")
        camera = Camera(viewer, yaw, pitch, screen_distance)
        if width_resolution <= 0:
            self.show_info("Ошибка: разрешение должно быть положительным", "red")
            return
        pixel_size = width / width_resolution
        height_resolution = int(round(height / pixel_size))
        self.height_resolution_label.config(
            text=f"Разрешение по высоте, пикс = {height_resolution}\n(1 пиксель = {pixel_size:.2f} мм)")
        if (width_resolution < 200 or width_resolution > 800
                or height_resolution < 200 or height_resolution > 800):
            self.show_info(f"Ошибка: разрешение {width_resolution} x {height_resolution} "
                           f"должно быть в диапазоне 200..800 пикселей\n"
                           f"(Разрешение по высоте вычисляется из ширины, высоты и разрешения "
                           f"по ширине, чтобы пиксели были квадратными)",
                           "red")
            return

        warnings: list[str] = []
        check_range(warnings, "W", width, 100, 10000)
        check_range(warnings, "H", height, 100, 10000)
        check_range(warnings, "xC", center.x, -10000, 10000)
        check_range(warnings, "yC", center.y, -10000, 10000)
        check_range(warnings, "zC", center.z, 0, 10000)
        check_range(warnings, "Наклон камеры по вертикали", pitch, -90, 90)
        for number, light in enumerate([light1, light2], start=1):
            check_range(warnings, f"xL{number}", light.position.x, -10000, 10000)
            check_range(warnings, f"yL{number}", light.position.y, -10000, 10000)
            check_range(warnings, f"zL{number}", light.position.z, -10000, 10000)
            check_range(warnings, f"I0 источника {number}", light.intensity, 0.01, 10000)
        if len(lights) == 0:
            warnings.append("Все источники выключены")

        # расчет геометрии для каждого пикселя
        self.show_info("Идет расчет...")
        self.root.update_idletasks()  # чтобы надпись появилась до начала долгого расчета
        factors, sphere_points, height_real = render(width, height, width_resolution, camera,
                                                     center, radius, lights)
        sphere_mask = np.array([[point is not None for point in row] for row in sphere_points])
        if sphere_mask.any() and (sphere_mask[0].any() or sphere_mask[-1].any()
                                  or sphere_mask[:, 0].any() or sphere_mask[:, -1].any()):
            warnings.append("Сфера не помещается в область видимости целиком")

        # а) спектральная сцена -> спектральное изображение -> RGB (абс. ед.) -> RGB (мониторные ед.)
        spectral_image = spectral_luminance(factors, lights, reflectance)
        rgb_image_1 = spectrum_to_rgb(spectral_image)
        image_1 = to_monitor(rgb_image_1)

        # б) RGB сцена, полученная из спектральной -> RGB (абс. ед.) -> RGB (мониторные ед.)
        lights_rgb = np.array([spectrum_to_rgb(light.spectral_intensity()) for light in lights]).reshape(-1, 3)
        reflectance_rgb = reflectance_to_rgb(reflectance, self.black_body)
        rgb_image_2 = rgb_luminance(factors, lights_rgb, reflectance_rgb)
        image_2 = to_monitor(rgb_image_2)

        # г) тона серого
        image_1_gray = to_gray(image_1)
        image_2_gray = to_gray(image_2)

        # в) сравнение изображений
        diff = np.abs(image_1.astype(np.int16) - image_2.astype(np.int16)).max(axis=2).astype(np.uint8)
        rgb_diff = np.abs(rgb_image_1 - rgb_image_2)
        rgb_max = max(np.abs(rgb_image_1).max(), 1e-12)

        # яркость Y (абс. ед.) для поиска максимума и минимума среди пикселей сферы
        luminance_y = rgb_image_1 @ LUMINANCE_WEIGHTS
        text = (f"Разрешение: {width_resolution} x {height_resolution}, "
                f"размер пикселя {pixel_size:.2f} мм; "
                f"спектральное изображение в памяти: {spectral_image.shape}, "
                f"{spectral_image.nbytes / 2 ** 20:.1f} МБ\n")
        text += (f"Спектрограммы: kd(λ) сферы - {self.spectra['surface'][0]}; "
                 + "; ".join(f"C(λ) источника {number} - {self.spectra[f'light{number}'][0]}"
                             for number in (1, 2)) + "\n")
        forward = camera.forward
        text += (f"Камера: поворот {yaw:.1f}°, наклон {pitch:.1f}°, "
                 f"направление взгляда ({forward.x:.3f}, {forward.y:.3f}, {forward.z:.3f})\n")
        if sphere_mask.any():
            sphere_y = np.where(sphere_mask, luminance_y, np.nan)
            max_row, max_col = np.unravel_index(np.nanargmax(sphere_y), sphere_y.shape)
            min_row, min_col = np.unravel_index(np.nanargmin(sphere_y), sphere_y.shape)
            text += (f"Максимальная яркость Y = {luminance_y[max_row, max_col]:.4f}, "
                     f"RGB = {format_rgb(rgb_image_1[max_row, max_col])} "
                     f"в точке {format_point(sphere_points[max_row][max_col])}\n")
            text += (f"Минимальная яркость  Y = {luminance_y[min_row, min_col]:.4f}, "
                     f"RGB = {format_rgb(rgb_image_1[min_row, min_col])} "
                     f"в точке {format_point(sphere_points[min_row][min_col])}\n")
        else:
            text += "Сфера не попадает на экран\n"
        text += (f"RGB источников (абс. ед.): "
                 + ", ".join(format_rgb(rgb) for rgb in lights_rgb)
                 + f";\nRGB коэффициент отражения сферы (источник - черное тело 6500 K): {format_rgb(reflectance_rgb)}\n")
        text += (f"Сравнение image_1 и image_2: макс. разность {diff.max()} из 255 мониторных единиц, "
                 f"в абс. единицах {rgb_diff.max():.4f} ({rgb_diff.max() / rgb_max * 100:.2f}% от максимума)\n")

        # яркость в трех точках сферы
        text += "\nЯркость в трех точках сферы (координаты в мм, яркость в Вт/(м²·ср)):\n"
        point1 = center + Vector(0.0, 0.0, 1.0) * radius
        point2 = center + Vector(1.0, 0.0, 1.0).normalize() * radius
        point3 = center + Vector(-1.0, -1.0, 1.0).normalize() * radius
        text += point_info("Точка 1", point1, viewer, center, lights, reflectance, lights_rgb, reflectance_rgb)
        text += point_info("Точка 2", point2, viewer, center, lights, reflectance, lights_rgb, reflectance_rgb)
        text += point_info("Точка 3", point3, viewer, center, lights, reflectance, lights_rgb, reflectance_rgb)

        if len(warnings) > 0:
            text += "\nПредупреждения:\n"
            for warning in warnings:
                text += "  - " + warning + "\n"

        self.show_info(text, "red" if len(warnings) > 0 else "black")
        self.last_images = {"image_1": image_1, "image_2": image_2,
                            "image_1_gray": image_1_gray, "image_2_gray": image_2_gray, "diff": diff}

        # вывод изображений
        extent = (-width / 2, width / 2, -height_real / 2, height_real / 2)
        for name, axes in self.image_axes.items():
            axes.clear()
            image = self.last_images[name]
            if name == "diff":
                axes.imshow(image, cmap="magma", vmin=0, vmax=max(int(image.max()), 1), extent=extent)
                axes.set_title(f"{IMAGE_TITLES[name]}, макс = {image.max()}", fontsize=9)
            else:
                axes.imshow(image, cmap="gray", vmin=0, vmax=255, extent=extent)
                axes.set_title(IMAGE_TITLES[name], fontsize=9)
            axes.set_axis_off()
        self.draw_world_axes(self.image_axes["image_1"], camera)
        self.draw_spectra(numbered_lights, reflectance)
        self.canvas.draw()

    def draw_spectra(self, numbered_lights: list[tuple[int, LightSource]], reflectance: np.ndarray) -> None:
        axes = self.spectra_axes
        axes.clear()
        for number, light in numbered_lights:
            # цвет линии - цвет источника на мониторе (затемненный, чтобы белый был виден на белом фоне)
            color = to_monitor(spectrum_to_rgb(light.spectrum)) / 255 * 0.7
            axes.plot(WAVELENGTHS, light.spectrum / max(light.spectrum.max(), 1e-12), color=color,
                      linestyle="-" if number == 1 else "-.", lw=1.5, label=f"C(λ) ист. {number}")
        axes.plot(WAVELENGTHS, reflectance, "k--", label=f"kd(λ) сферы")
        axes.set_xlim(WAVELENGTHS[0], WAVELENGTHS[-1])
        axes.set_ylim(0, 1.05)
        axes.set_xlabel("λ, нм", fontsize=8)
        axes.tick_params(labelsize=7)
        axes.set_title("Спектрограммы", fontsize=9)
        axes.legend(fontsize=7, loc="upper left")
        axes.grid(alpha=0.3)

    @staticmethod
    def draw_world_axes(axes: Axes, camera: Camera) -> None:
        origin = (0.08, 0.08)  # в долях области графика
        arrow_length = 0.08
        world_axes = [("X", Vector(1.0, 0.0, 0.0), "red"),
                      ("Y", Vector(0.0, 1.0, 0.0), "lime"),
                      ("Z", Vector(0.0, 0.0, 1.0), "deepskyblue")]
        for name, axis, color in world_axes:
            du = axis.dot(camera.right)
            dv = axis.dot(camera.up)
            if math.hypot(du, dv) < 0.05:
                # ось почти параллельна взгляду: точка - ось направлена на нас, крестик - от нас
                marker = "o" if axis.dot(camera.forward) < 0 else "x"
                axes.plot(*origin, marker=marker, color=color, markersize=6,
                          transform=axes.transAxes)
                axes.annotate(name, xy=origin, xycoords="axes fraction", color=color,
                              xytext=(6, 6), textcoords="offset points")
                continue
            end = (origin[0] + du * arrow_length, origin[1] + dv * arrow_length)
            axes.annotate("", xy=end, xytext=origin, xycoords="axes fraction",
                          arrowprops=dict(arrowstyle="->", color=color, lw=1.5))
            axes.annotate(name, xy=end, xycoords="axes fraction", color=color,
                          ha="center", va="center",
                          xytext=(du * 8, dv * 8), textcoords="offset points")

    def save_images(self) -> None:
        if not self.last_images:
            return
        os.makedirs(IMG_DIR, exist_ok=True)
        directory = filedialog.askdirectory(initialdir=os.path.abspath(IMG_DIR),
                                            title="Папка для сохранения изображений")
        if not directory:
            return
        for name, image in self.last_images.items():
            Image.fromarray(image).save(os.path.join(directory, f"{name}.png"))

    def open_images(self) -> None:
        """Визуализация записанных изображений."""
        paths = filedialog.askopenfilenames(initialdir=os.path.abspath(IMG_DIR),
                                            title="Изображения для просмотра",
                                            filetypes=[("PNG", "*.png")])
        if not paths:
            return
        window = tk.Toplevel(self.root)
        window.title("Записанные изображения")
        columns = min(len(paths), 3)
        rows = math.ceil(len(paths) / columns)
        figure = Figure(figsize=(4 * columns, 4 * rows))
        for index, path in enumerate(paths):
            axes = figure.add_subplot(rows, columns, index + 1)
            image = Image.open(path)
            if image.mode == "L":
                axes.imshow(image, cmap="gray", vmin=0, vmax=255)
            else:
                axes.imshow(image)
            axes.set_title(os.path.basename(path), fontsize=9)
            axes.set_axis_off()
        figure.tight_layout()
        canvas = FigureCanvasTkAgg(figure, master=window)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        canvas.draw()

    def run(self) -> None:
        self.calculate()
        self.root.mainloop()
