"""The Boot Manager window. Plain words, large buttons, no jargon."""

from __future__ import annotations

import ctypes
import math
import os
import queue
import threading
from typing import Callable

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError as exc:  # pragma: no cover - Windows Python includes Tkinter
    raise SystemExit("Boot Manager needs Tkinter, which comes with Python on Windows.") from exc

from .actions import ActionError, BackupInfo, BootService
from .bcd import BootChoice, BootEntry, EntryFamily
from .logos import logo_asset_path
from .settings import (
    STYLE_CLASSIC,
    STYLE_GLASS,
    STYLE_IDS_BY_LABEL,
    STYLE_LABELS,
    SettingsStore,
)
from .updater import (
    UpdateError,
    UpdateInfo,
    check_for_update,
    cleanup_old_version,
    install_update,
)

APP_TITLE = "Boot Manager"

BG = "#f2f5f8"
CARD = "#ffffff"
TEXT = "#17212b"
MUTED = "#4b5866"
BORDER = "#c9d3de"
PRIMARY = "#0b5cad"
PRIMARY_DARK = "#084985"
SELECT_BG = "#dbeafe"
HOVER = "#eaf2fb"
ERROR = "#a4262c"
SUCCESS = "#1d6b3a"

# Glass Pill style colours. Flat, minimal, and drawn with Tkinter only.
GLASS_BLACK = "#000000"
GLASS_TEXT = "#f5f5f5"
GLASS_MUTED = "#9a9a9a"
GLASS_SURFACE = "#0d0d0d"
GLASS_LINE = "#262626"
GLASS_ACCENT = "#f5f5f5"
GLASS_ACCENT_ACTIVE = "#ffffff"
GLASS_ERROR = "#ff8a8a"
GLASS_OK = "#7ee0a5"

# Brand colours for the operating system pills. Real logo PNGs are bundled;
# a simple drawn mark is the fallback if an image is missing.
OS_BRAND_COLORS = {
    "windows": "#0078D4",
    "ubuntu": "#E95420",
    "fedora": "#51A2DA",
    "debian": "#A80030",
    "arch": "#1793D1",
    "mint": "#87CF3E",
    "manjaro": "#35BF5C",
    "kali": "#557C94",
    "macos": "#9AA5B1",
    "unknown": "#3B4757",
}
OS_BRAND_INK = {
    "windows": "#ffffff",
    "ubuntu": "#ffffff",
    "fedora": "#0b1117",
    "debian": "#ffffff",
    "arch": "#ffffff",
    "mint": "#101a0a",
    "manjaro": "#08170d",
    "kali": "#ffffff",
    "macos": "#12161a",
    "unknown": "#ffffff",
}
PILL_CARD_WIDTH = 132
PILL_CARD_HEIGHT = 112
PILL_CARD_INSET = 2
PILL_CARD_RADIUS = 14
PILL_MARK_CENTER_Y = 42
PILL_MARK_SCALE = 2.35

_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def format_backup_time(value) -> str:
    return f"{value.day} {_MONTHS[value.month - 1]} {value.year} at {value.strftime('%H:%M')}"


def _choice_label(choice: BootChoice) -> str:
    if choice.custom:
        return (
            f"{choice.name} - your name for {choice.original_name} "
            f"({choice.family.label})"
        )
    if choice.family is EntryFamily.WINDOWS:
        return choice.name
    return f"{choice.name} ({choice.family.label})"


def _target_label(entry: BootEntry) -> str:
    return f"{entry.name} - {entry.family.label}"


def _round_rect_points(
    x1: float, y1: float, x2: float, y2: float, radius: float, steps: int = 20
) -> list[tuple[float, float]]:
    radius = max(0.0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    corners = (
        (x1 + radius, y1 + radius, 180, 270),
        (x2 - radius, y1 + radius, 270, 360),
        (x2 - radius, y2 - radius, 0, 90),
        (x1 + radius, y2 - radius, 90, 180),
    )
    points: list[tuple[float, float]] = []
    for cx, cy, start_angle, end_angle in corners:
        for step in range(steps + 1):
            angle = math.radians(start_angle + (end_angle - start_angle) * step / steps)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def _draw_round_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    *,
    fill: str = "",
    outline: str = "",
    width: int = 1,
    tags: tuple[str, ...] = (),
) -> None:
    canvas.create_polygon(
        _round_rect_points(x1, y1, x2, y2, radius),
        fill=fill,
        outline=outline,
        width=width,
        tags=tags,
    )


def center_dialog(window: tk.Toplevel, parent: tk.Misc, width: int, height: int | None = None) -> None:
    window.update_idletasks()
    parent.update_idletasks()
    actual_width = width
    actual_height = height or window.winfo_reqheight()
    x = parent.winfo_rootx() + max((parent.winfo_width() - actual_width) // 2, 0)
    y = parent.winfo_rooty() + max((parent.winfo_height() - actual_height) // 3, 0)
    window.geometry(f"{actual_width}x{actual_height}+{x}+{y}")


def enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _os_brand_key(choice: BootChoice) -> str:
    text = f"{choice.name} {choice.original_name}".lower()
    if choice.family is EntryFamily.WINDOWS or "windows" in text:
        return "windows"
    if "ubuntu" in text:
        return "ubuntu"
    if "fedora" in text:
        return "fedora"
    if "debian" in text:
        return "debian"
    if "mint" in text:
        return "mint"
    if "manjaro" in text:
        return "manjaro"
    if "kali" in text:
        return "kali"
    if "arch" in text:
        return "arch"
    if any(token in text for token in ("macos", "mac os", "os x", "osx", "apple")):
        return "macos"
    return "unknown"


def _wrap_pill_label(text: str, limit: int = 12) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        while len(word) > limit:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= limit or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > 3:
        lines = lines[:3]
        lines[-1] = lines[-1][: limit - 1].rstrip() + "\u2026"
    return lines


def _mix_color(color: str, other: str, amount: float) -> str:
    first = color.lstrip("#")
    second = other.lstrip("#")
    channels = []
    for index in (0, 2, 4):
        start = int(first[index:index + 2], 16)
        end = int(second[index:index + 2], 16)
        channels.append(round(start + (end - start) * amount))
    return "#{:02x}{:02x}{:02x}".format(*channels)


def _pill_mark_color(brand: str, ink: str) -> str:
    if ink.lower() == "#ffffff":
        return _mix_color(brand, "#000000", 0.16)
    return _mix_color(brand, "#ffffff", 0.16)


class _ScaledCanvas:
    """Draw a logo larger around its centre without a second shape set."""

    def __init__(
        self,
        canvas: tk.Canvas,
        cx: float,
        cy: float,
        scale: float,
        tags: tuple[str, ...] = (),
    ) -> None:
        self.canvas = canvas
        self.cx = cx
        self.cy = cy
        self.scale = scale
        self.tags = tags

    def _map(self, x: float, y: float) -> tuple[float, float]:
        return (
            self.cx + (x - self.cx) * self.scale,
            self.cy + (y - self.cy) * self.scale,
        )

    def _coords(self, coords) -> list[float]:
        if len(coords) == 1 and isinstance(coords[0], (list, tuple)):
            coords = coords[0]
        if coords and isinstance(coords[0], (list, tuple)):
            coords = [value for pair in coords for value in pair]
        mapped: list[float] = []
        for index in range(0, len(coords), 2):
            x, y = self._map(coords[index], coords[index + 1])
            mapped.extend((x, y))
        return mapped

    def _options(self, options: dict) -> dict:
        result = dict(options)
        if result.get("width") is not None:
            result["width"] = max(1, round(result["width"] * self.scale))
        font = result.get("font")
        if isinstance(font, tuple) and len(font) >= 2:
            result["font"] = (
                font[0], max(8, round(font[1] * self.scale)), *font[2:]
            )
        tags = result.get("tags")
        if isinstance(tags, str):
            tags = (tags,)
        result["tags"] = tuple(self.tags) + tuple(tags or ())
        return result

    def create_polygon(self, *args, **kwargs):
        return self.canvas.create_polygon(
            self._coords(args), **self._options(kwargs)
        )

    def create_line(self, *args, **kwargs):
        return self.canvas.create_line(
            *self._coords(args), **self._options(kwargs)
        )

    def create_oval(self, *args, **kwargs):
        return self.canvas.create_oval(
            *self._coords(args), **self._options(kwargs)
        )

    def create_arc(self, *args, **kwargs):
        return self.canvas.create_arc(
            *self._coords(args), **self._options(kwargs)
        )

    def create_text(self, x: float, y: float, **kwargs):
        mapped_x, mapped_y = self._map(x, y)
        return self.canvas.create_text(
            mapped_x, mapped_y, **self._options(kwargs)
        )


def _draw_os_logo(
    canvas: tk.Canvas,
    brand: str,
    cx: float,
    cy: float,
    ink: str,
    background: str,
    *,
    scale: float = 1.0,
    tags: tuple[str, ...] = (),
) -> None:
    if scale != 1.0 or tags:
        canvas = _ScaledCanvas(canvas, cx, cy, scale, tags)  # type: ignore[assignment]
    white = ink
    if brand == "windows":
        for x1, x2, y1, y2 in (
            (-15, -2, -15, -2),
            (2, 15, -15, -2),
            (-15, -2, 2, 15),
            (2, 15, 2, 15),
        ):
            _draw_round_rect(canvas, cx + x1, cy + y1, cx + x2, cy + y2, 2, fill=white)
        return
    if brand == "ubuntu":
        radius = 15.5
        for start in (108, 228, 348):
            canvas.create_arc(
                cx - radius, cy - radius, cx + radius, cy + radius,
                start=start, extent=84, style="arc", outline=white, width=4,
            )
        for angle in (90, 210, 330):
            rad = math.radians(angle)
            hx = cx + radius * math.cos(rad)
            hy = cy - radius * math.sin(rad)
            head = 3.6
            canvas.create_oval(
                hx - head, hy - head, hx + head, hy + head,
                fill=white, outline=white,
            )
        return
    if brand == "fedora":
        canvas.create_line(
            cx - 3, cy - 17, cx - 3, cy + 12,
            fill=white, width=5, capstyle=tk.ROUND,
        )
        canvas.create_line(
            cx - 3, cy - 14, cx + 8, cy - 14,
            fill=white, width=5, capstyle=tk.ROUND,
        )
        canvas.create_line(
            cx - 13, cy - 4, cx + 9, cy - 4,
            fill=white, width=5, capstyle=tk.ROUND,
        )
        points: list[float] = []
        for index in range(41):
            t = 2 * math.pi * index / 40
            denom = 1 + math.sin(t) ** 2
            points.extend((
                cx + 5 + 12 * math.cos(t) / denom,
                cy + 14 + 7 * math.sin(t) * math.cos(t) / denom,
            ))
        canvas.create_line(
            *points, fill=white, width=4, smooth=True, capstyle=tk.ROUND,
        )
        return
    if brand == "debian":
        points = []
        for index in range(36):
            t = index / 35
            angle = -math.pi * 0.2 + t * math.pi * 3.1
            radius = 3 + 15 * (t ** 0.95)
            points.extend((
                cx + radius * math.cos(angle),
                cy + radius * math.sin(angle),
            ))
        canvas.create_line(
            *points, fill=white, width=4, smooth=True,
            capstyle=tk.ROUND, joinstyle=tk.ROUND,
        )
        return
    if brand == "arch":
        canvas.create_polygon(
            cx, cy - 18,
            cx + 17, cy + 17,
            cx + 8, cy + 17,
            cx + 1, cy + 5,
            cx - 8, cy + 17,
            cx - 17, cy + 17,
            fill=white, outline=white,
        )
        return
    if brand == "mint":
        radius = 18
        canvas.create_oval(
            cx - radius, cy - radius, cx + radius, cy + radius,
            outline=white, width=3,
        )
        canvas.create_text(
            cx, cy, text="lm", font=("Segoe UI", 16, "bold"), fill=white,
        )
        return
    if brand == "manjaro":
        canvas.create_line(
            cx - 15, cy + 17, cx - 14, cy - 17, cx, cy + 3,
            cx + 14, cy - 17, cx + 15, cy + 17,
            fill=white, width=5, capstyle=tk.ROUND, joinstyle=tk.ROUND,
        )
        return
    if brand == "kali":
        body = [
            (cx - 13, cy + 13), (cx - 6, cy + 13), (cx + 3, cy + 9),
            (cx + 9, cy + 1), (cx + 7, cy - 7), (cx, cy - 11), (cx - 6, cy - 7),
        ]
        canvas.create_line(
            *body, fill=white, width=4, smooth=True, capstyle=tk.ROUND,
        )
        canvas.create_polygon(
            cx - 12, cy - 10, cx - 4, cy - 13, cx - 8, cy - 3,
            fill=white, outline=white,
        )
        canvas.create_polygon(
            cx - 11, cy - 11, cx - 14, cy - 15, cx - 7, cy - 13,
            fill=white, outline=white,
        )
        canvas.create_polygon(
            cx + 3, cy + 4, cx + 14, cy + 1, cx + 7, cy + 9,
            fill=white, outline=white,
        )
        canvas.create_polygon(
            cx - 4, cy + 8, cx - 13, cy + 4, cx - 6, cy + 12,
            fill=white, outline=white,
        )
        return
    if brand == "macos":
        body = [
            (cx, cy - 6), (cx - 8, cy - 10), (cx - 15, cy - 5),
            (cx - 16, cy + 5), (cx - 11, cy + 14), (cx - 4, cy + 17),
            (cx, cy + 15), (cx + 4, cy + 17), (cx + 11, cy + 14),
            (cx + 16, cy + 5), (cx + 15, cy - 5), (cx + 8, cy - 10),
        ]
        canvas.create_polygon(
            body, smooth=True, splinesteps=14, fill=white, outline=white,
        )
        canvas.create_line(
            cx + 1, cy - 8, cx + 4, cy - 16,
            fill=white, width=3, capstyle=tk.ROUND,
        )
        canvas.create_polygon(
            cx + 4, cy - 13, cx + 9, cy - 19, cx + 15, cy - 16, cx + 10, cy - 10,
            smooth=True, splinesteps=10, fill=white, outline=white,
        )
        return
    teeth = 8
    outer = 17.0
    inner = 12.5
    points = []
    for index in range(teeth * 4):
        angle = 2 * math.pi * index / (teeth * 4)
        radius = outer if index % 4 in (0, 1) else inner
        points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    canvas.create_polygon(points, fill=white, outline=white)
    canvas.create_oval(
        cx - 5, cy - 5, cx + 5, cy + 5, fill=background, outline=background,
    )


class OsPillCard(tk.Canvas):
    WIDTH = PILL_CARD_WIDTH
    HEIGHT = PILL_CARD_HEIGHT

    def __init__(
        self,
        parent: tk.Misc,
        choice: BootChoice,
        brand_key: str,
        *,
        command: Callable[[str], None],
        bg: str,
    ) -> None:
        super().__init__(
            parent,
            width=self.WIDTH,
            height=self.HEIGHT,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=True,
        )
        self.choice = choice
        self.brand_key = brand_key
        self.command = command
        self.selected = False
        self.busy = False
        self.hover = False
        self._focused = False
        self._logo_bg: tk.PhotoImage | None = None
        self._logo_mark: tk.PhotoImage | None = None
        self._logo_loaded = False
        self._load_logo_images()
        self.bind("<Button-1>", self._activate)
        self.bind("<Return>", self._activate)
        self.bind("<space>", self._activate)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<FocusIn>", self._focus_in)
        self.bind("<FocusOut>", self._focus_out)
        self.draw()

    def _load_logo_images(self) -> None:
        if self._logo_loaded:
            return
        self._logo_loaded = True
        if self.brand_key == "unknown":
            return
        try:
            self._logo_bg = tk.PhotoImage(
                file=str(logo_asset_path(self.brand_key, "bg"))
            )
            self._logo_mark = tk.PhotoImage(
                file=str(logo_asset_path(self.brand_key, "mark"))
            )
        except Exception:
            self._logo_bg = None
            self._logo_mark = None

    def set_state(self, selected: bool, busy: bool) -> None:
        if self.selected == selected and self.busy == busy:
            return
        self.selected = selected
        self.busy = busy
        self.configure(cursor="" if busy else "hand2")
        self.draw()

    def _activate(self, _event: object = None) -> None:
        if self.busy:
            return
        self.focus_set()
        self.command(self.choice.key)

    def _enter(self, _event: object = None) -> None:
        if not self.busy:
            self.hover = True
            self.draw()

    def _leave(self, _event: object = None) -> None:
        if self.hover:
            self.hover = False
            self.draw()

    def _focus_in(self, _event: object = None) -> None:
        self._focused = True
        self.draw()

    def _focus_out(self, _event: object = None) -> None:
        self._focused = False
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        width = self.WIDTH
        height = self.HEIGHT
        brand = OS_BRAND_COLORS.get(self.brand_key, OS_BRAND_COLORS["unknown"])
        ink = OS_BRAND_INK.get(self.brand_key, "#ffffff")
        inset = PILL_CARD_INSET
        radius = PILL_CARD_RADIUS
        x1 = inset
        y1 = inset
        x2 = width - inset
        y2 = height - inset
        if self.selected:
            border = "#ffffff"
            border_width = 2
        elif self.hover or self._focused:
            border = "#ffffff"
            border_width = 1
        else:
            border = ""
            border_width = 0
        _draw_round_rect(
            self, x1, y1, x2, y2, radius,
            fill=brand, outline=border, width=border_width,
        )
        cx = width / 2
        if self._logo_bg is not None:
            self.create_image(
                cx, PILL_MARK_CENTER_Y, image=self._logo_bg, tags=("bg-logo",)
            )
        else:
            mark_color = _pill_mark_color(brand, ink)
            _draw_os_logo(
                self,
                self.brand_key,
                cx,
                PILL_MARK_CENTER_Y,
                mark_color,
                brand,
                scale=PILL_MARK_SCALE,
                tags=("bg-mark",),
            )
        lines = _wrap_pill_label(self.choice.name, limit=16)
        line_height = 15
        last_y = y2 - 20
        first_y = last_y - (len(lines) - 1) * line_height
        text_items = []
        for index, line in enumerate(lines):
            text_items.append(
                self.create_text(
                    cx, first_y + index * line_height, text=line,
                    font=("Segoe UI", 10), fill=ink,
                    justify="center", anchor="center",
                )
            )
        if self._logo_mark is not None and text_items:
            boxes = [self.bbox(item) for item in text_items]
            boxes = [box for box in boxes if box]
            if boxes:
                left = min(box[0] for box in boxes)
                top = min(box[1] for box in boxes)
                bottom = max(box[3] for box in boxes)
                mark_width = self._logo_mark.width()
                if left - mark_width - 4 >= 8:
                    self.create_image(
                        left - mark_width / 2 - 4,
                        (top + bottom) / 2,
                        image=self._logo_mark,
                        tags=("name-mark",),
                    )


class BootManagerApp:
    def __init__(
        self,
        root: tk.Tk,
        service: BootService | None = None,
        settings: SettingsStore | None = None,
    ) -> None:
        self.root = root
        self.service = service or BootService()
        self.settings = settings or SettingsStore()
        self.style = self.settings.load_style()
        self.style_var = tk.StringVar(
            master=root,
            value=STYLE_LABELS.get(self.style, STYLE_LABELS[STYLE_CLASSIC]),
        )
        self.busy = False
        self.choices: list[BootChoice] = []
        self.choice_rows: list[tk.Radiobutton] = []
        self._pill_cards: list[OsPillCard] = []
        self._pill_groups: list[tuple[tk.Frame, list[OsPillCard]]] = []
        self._choices_window_id: int | None = None
        self.selected_key = tk.StringVar(master=root, value="")
        self.choices_frame: tk.Frame | None = None
        self.choices_canvas: tk.Canvas | None = None
        self.restore_holder: tk.Frame | None = None
        self.status_label: tk.Label | None = None
        self.primary_btn: ttk.Button | None = None
        self.add_btn: ttk.Button | None = None
        self.restore_btn: ttk.Button | None = None
        self.style_combo: ttk.Combobox | None = None
        self.update_btn: ttk.Button | None = None
        self._glass_scrollbar: ttk.Scrollbar | None = None
        self._update_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._update_checking = False
        self._update_installing = False
        self._update_polling = False
        self._update_check_silent = True
        self._update_info: UpdateInfo | None = None
        self._text = TEXT
        self._muted = MUTED
        self._panel_bg = BG
        self._row_bg = CARD
        self._row_select_bg = SELECT_BG
        self._row_hover_bg = HOVER
        self._card_bg = CARD
        self._wrap = 820

        self.root.title(APP_TITLE)
        self.root.geometry("920x780")
        self.root.minsize(760, 660)
        self.root.configure(bg=BG)
        self._configure_styles()
        self._start()
        try:
            cleanup_old_version()
        except Exception:
            pass
        self.root.after(400, self._startup_update_check)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Primary.TButton",
            font=("Segoe UI", 14, "bold"),
            padding=(18, 14),
            background=PRIMARY,
            foreground="#ffffff",
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#9aa8b8"), ("active", PRIMARY_DARK)],
            foreground=[("disabled", "#f4f6f8")],
        )
        style.configure(
            "Secondary.TButton",
            font=("Segoe UI", 12, "bold"),
            padding=(14, 11),
            background="#ffffff",
            foreground=TEXT,
            borderwidth=1,
        )
        style.map(
            "Secondary.TButton",
            background=[("disabled", "#edf1f5"), ("active", HOVER)],
            foreground=[("disabled", "#7b8794")],
        )
        style.configure(
            "Small.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=(12, 7),
            background="#ffffff",
            foreground=TEXT,
            borderwidth=1,
        )
        style.map(
            "Small.TButton",
            background=[("disabled", "#edf1f5"), ("active", HOVER)],
            foreground=[("disabled", "#7b8794")],
        )
        style.configure(
            "Style.TCombobox",
            font=("Segoe UI", 10),
            fieldbackground="#ffffff",
            background="#ffffff",
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(6, 3),
        )
        style.map(
            "Style.TCombobox",
            fieldbackground=[("readonly", "#ffffff"), ("disabled", "#edf1f5")],
            foreground=[("readonly", TEXT), ("disabled", "#7b8794")],
            background=[("readonly", "#ffffff"), ("active", HOVER), ("disabled", "#edf1f5")],
            selectbackground=[("readonly", "#ffffff")],
            selectforeground=[("readonly", TEXT)],
            arrowcolor=[("active", PRIMARY), ("disabled", "#9aa8b8")],
        )
        style.configure(
            "GlassPrimary.TButton",
            font=("Segoe UI", 12, "bold"),
            padding=(20, 12),
            background=GLASS_ACCENT,
            foreground="#000000",
            borderwidth=0,
            bordercolor=GLASS_ACCENT,
            lightcolor=GLASS_ACCENT,
            darkcolor=GLASS_ACCENT,
            focuscolor=GLASS_ACCENT,
            relief="flat",
        )
        style.map(
            "GlassPrimary.TButton",
            background=[
                ("disabled", "#1f1f1f"),
                ("pressed", "#d4d4d4"),
                ("active", GLASS_ACCENT_ACTIVE),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "GlassSecondary.TButton",
            font=("Segoe UI", 11),
            padding=(14, 10),
            background=GLASS_BLACK,
            foreground="#e5e5e5",
            borderwidth=1,
            bordercolor=GLASS_LINE,
            lightcolor=GLASS_LINE,
            darkcolor=GLASS_LINE,
            focuscolor=GLASS_BLACK,
            relief="flat",
        )
        style.map(
            "GlassSecondary.TButton",
            background=[
                ("disabled", GLASS_BLACK),
                ("pressed", "#1f1f1f"),
                ("active", "#151515"),
            ],
            foreground=[("disabled", "#555555")],
        )
        style.configure(
            "GlassSmall.TButton",
            font=("Segoe UI", 10),
            padding=(10, 6),
            background="#101010",
            foreground=GLASS_TEXT,
            borderwidth=1,
            bordercolor="#333333",
            lightcolor="#333333",
            darkcolor="#333333",
            focuscolor="#101010",
            relief="flat",
        )
        style.map(
            "GlassSmall.TButton",
            background=[
                ("disabled", GLASS_BLACK),
                ("pressed", "#242424"),
                ("active", "#1c1c1c"),
            ],
            foreground=[("disabled", "#555555")],
        )
        style.configure(
            "GlassStyle.TCombobox",
            font=("Segoe UI", 10),
            fieldbackground=GLASS_BLACK,
            background=GLASS_BLACK,
            foreground=GLASS_TEXT,
            arrowcolor="#bdbdbd",
            bordercolor=GLASS_LINE,
            lightcolor=GLASS_LINE,
            darkcolor=GLASS_LINE,
            padding=(6, 3),
        )
        style.map(
            "GlassStyle.TCombobox",
            fieldbackground=[("readonly", GLASS_BLACK), ("disabled", "#080808")],
            foreground=[("readonly", GLASS_TEXT), ("disabled", "#555555")],
            background=[
                ("readonly", GLASS_BLACK),
                ("active", "#151515"),
                ("disabled", "#080808"),
            ],
            selectbackground=[("readonly", GLASS_BLACK)],
            selectforeground=[("readonly", GLASS_TEXT)],
            arrowcolor=[("active", "#ffffff"), ("disabled", "#555555")],
        )
        style.configure(
            "Glass.Vertical.TScrollbar",
            troughcolor=GLASS_BLACK,
            background="#333333",
            bordercolor=GLASS_BLACK,
            darkcolor="#333333",
            lightcolor="#333333",
            arrowcolor="#777777",
            gripcount=0,
            arrowsize=12,
        )
        style.map(
            "Glass.Vertical.TScrollbar",
            background=[("active", "#4a4a4a"), ("pressed", "#5a5a5a")],
            arrowcolor=[("active", "#bdbdbd")],
        )

    def _clear_root(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()
        self.choices_frame = None
        self.choices_canvas = None
        self.restore_holder = None
        self.status_label = None
        self.primary_btn = None
        self.add_btn = None
        self.restore_btn = None
        self.style_combo = None
        self.update_btn = None
        self._glass_scrollbar = None
        self.choice_rows = []
        self._pill_cards = []
        self._pill_groups = []
        self._choices_window_id = None
        self.choices = []

    def _start(self) -> None:
        self.busy = False
        self.root.configure(cursor="")
        self._clear_root()
        self.root.configure(bg=BG)
        self._text = TEXT
        self._muted = MUTED
        self._panel_bg = BG
        self._row_bg = CARD
        self._row_select_bg = SELECT_BG
        self._row_hover_bg = HOVER
        self._card_bg = CARD
        self._wrap = 820

        readiness = self.service.readiness()
        if not readiness.ready:
            self._show_message_screen(readiness.title, readiness.message, retry=False)
            return

        try:
            choices = self.service.list_choices()
        except ActionError as exc:
            self._show_message_screen(
                "Boot Manager could not read the start list", str(exc), retry=True
            )
            return
        self._build_main(choices)

    def _show_message_screen(self, title: str, message: str, retry: bool) -> None:
        glass = self.style == STYLE_GLASS
        bg = GLASS_BLACK if glass else BG
        card_bg = GLASS_SURFACE if glass else CARD
        border = GLASS_LINE if glass else BORDER
        text = GLASS_TEXT if glass else TEXT
        muted = GLASS_MUTED if glass else MUTED
        combo_style = "GlassStyle.TCombobox" if glass else "Style.TCombobox"
        primary_style = "GlassPrimary.TButton" if glass else "Primary.TButton"
        secondary_style = "GlassSecondary.TButton" if glass else "Secondary.TButton"
        self.root.configure(bg=bg)
        outer = tk.Frame(self.root, bg=bg, padx=32, pady=28)
        outer.pack(fill="both", expand=True)
        header = tk.Frame(outer, bg=bg)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Boot Manager",
            font=("Segoe UI", 26, "bold"),
            bg=bg,
            fg=text,
        ).pack(side="left")
        self._build_style_picker(
            header, bg=bg, muted=muted, combo_style=combo_style
        ).pack(side="right", pady=(8, 0))
        card = tk.Frame(
            outer,
            bg=card_bg,
            highlightbackground=border,
            highlightthickness=1,
            padx=28,
            pady=24,
        )
        card.pack(fill="x", pady=(18, 0))
        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 18, "bold"),
            bg=card_bg,
            fg=text,
            wraplength=760,
            justify="left",
        ).pack(anchor="w")
        tk.Label(
            card,
            text=message,
            font=("Segoe UI", 12),
            bg=card_bg,
            fg=text,
            wraplength=760,
            justify="left",
        ).pack(anchor="w", pady=(10, 0))

        buttons = tk.Frame(outer, bg=bg)
        buttons.pack(fill="x", pady=(20, 0))
        if retry:
            ttk.Button(
                buttons,
                text="Try again",
                style=primary_style,
                command=self._start,
            ).pack(side="left")
            ttk.Button(
                buttons,
                text="Close",
                style=secondary_style,
                command=self.root.destroy,
            ).pack(side="left", padx=(10, 0))
        else:
            ttk.Button(
                buttons,
                text="Close",
                style=primary_style,
                command=self.root.destroy,
            ).pack(fill="x")

    def _build_main(self, choices: list[BootChoice]) -> None:
        if self.style == STYLE_GLASS:
            self._build_main_glass(choices)
            return
        self._clear_root()
        self.busy = False
        self._text = TEXT
        self._muted = MUTED
        self._panel_bg = BG
        self._row_bg = CARD
        self._row_select_bg = SELECT_BG
        self._row_hover_bg = HOVER
        self._card_bg = CARD
        self._wrap = 820
        outer = tk.Frame(self.root, bg=BG, padx=28, pady=20)
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        tk.Label(
            header, text="Boot Manager", font=("Segoe UI", 26, "bold"), bg=BG, fg=TEXT
        ).pack(side="left")
        self._build_style_picker(header, bg=BG, muted=MUTED).pack(
            side="right", pady=(8, 0)
        )
        self.update_btn = ttk.Button(
            header,
            text="Check for updates",
            style="Small.TButton",
            command=self._manual_check_updates,
        )
        self.update_btn.pack(side="right", padx=(0, 10), pady=(8, 0))
        tk.Label(
            outer,
            text="Choose what to start the PC next.",
            font=("Segoe UI", 14, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(anchor="w", pady=(4, 0))
        tk.Label(
            outer,
            text=(
                "Boot Manager changes only the next start. After that, the PC "
                "goes back to its usual start."
            ),
            font=("Segoe UI", 11),
            bg=BG,
            fg=MUTED,
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(3, 12))

        list_header = tk.Frame(outer, bg=BG)
        list_header.pack(fill="x")
        tk.Label(
            list_header,
            text="Start choices",
            font=("Segoe UI", 15, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(side="left")
        self.add_btn = ttk.Button(
            list_header,
            text="Add my own",
            style="Small.TButton",
            command=self._open_add_dialog,
        )
        self.add_btn.pack(side="right")

        list_card = tk.Frame(
            outer, bg=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        list_card.pack(fill="both", expand=True, pady=(6, 8))
        canvas = tk.Canvas(list_card, bg=CARD, highlightthickness=0, height=300)
        scrollbar = ttk.Scrollbar(list_card, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
        scrollbar.pack(side="right", fill="y", padx=(0, 4), pady=6)

        self.choices_frame = tk.Frame(canvas, bg=CARD)
        window_id = canvas.create_window((0, 0), window=self.choices_frame, anchor="nw")
        self.choices_frame.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(window_id, width=event.width),
        )
        self.choices_canvas = canvas

        tk.Label(
            outer,
            text=(
                "Linux and other systems show up here when the PC has them. "
                "macOS only starts on Apple computers. A normal PC cannot start macOS."
            ),
            font=("Segoe UI", 10),
            bg=BG,
            fg=MUTED,
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        self.primary_btn = ttk.Button(
            outer,
            text="Use this and restart",
            style="Primary.TButton",
            command=self._use_selected,
            state="disabled",
        )
        self.primary_btn.pack(fill="x")

        self.restore_holder = tk.Frame(outer, bg=BG)
        self.restore_holder.pack(fill="x", pady=(8, 0))

        self.status_label = tk.Label(
            outer,
            text="Pick one start choice from the list.",
            font=("Segoe UI", 11),
            bg=BG,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=self._wrap,
        )
        self.status_label.pack(fill="x", pady=(10, 0))

        self._refresh_choices(choices)

    def _build_style_picker(
        self,
        parent: tk.Misc,
        *,
        bg: str,
        muted: str,
        combo_style: str = "Style.TCombobox",
    ) -> tk.Frame:
        holder = tk.Frame(parent, bg=bg)
        tk.Label(
            holder,
            text="Style",
            font=("Segoe UI", 10),
            bg=bg,
            fg=muted,
        ).pack(side="left", padx=(0, 6))
        combo = ttk.Combobox(
            holder,
            textvariable=self.style_var,
            values=[STYLE_LABELS[STYLE_CLASSIC], STYLE_LABELS[STYLE_GLASS]],
            state="readonly",
            width=15,
            style=combo_style,
            font=("Segoe UI", 10),
        )
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self._on_style_changed)
        self.style_combo = combo
        return holder

    def _on_style_changed(self, _event: object = None) -> None:
        if self.busy:
            self.style_var.set(STYLE_LABELS.get(self.style, STYLE_LABELS[STYLE_CLASSIC]))
            return
        chosen_label = self.style_var.get()
        new_style = STYLE_IDS_BY_LABEL.get(chosen_label, STYLE_CLASSIC)
        self.style_var.set(STYLE_LABELS[new_style])
        if new_style == self.style:
            return
        self.style = new_style
        save_failed = False
        try:
            self.settings.save_style(self.style)
        except OSError:
            save_failed = True
        previous_key = self.selected_key.get()
        self._start()
        if previous_key:
            for choice in self.choices:
                if choice.key == previous_key:
                    self.selected_key.set(previous_key)
                    self._on_select()
                    break
        if save_failed:
            self._set_status(
                "Boot Manager could not save the style. It will use it until you close the app.",
                error=True,
            )

    def _startup_update_check(self) -> None:
        self._check_for_updates(silent=True)

    def _manual_check_updates(self) -> None:
        if self.busy or self._update_checking or self._update_installing:
            return
        self._check_for_updates(silent=False)

    def _check_for_updates(self, *, silent: bool) -> None:
        if self._update_checking or self._update_installing:
            return
        self._update_checking = True
        self._update_check_silent = silent
        self._update_buttons()
        if not silent:
            self._set_status("Checking for updates...")
        threading.Thread(target=self._update_check_worker, daemon=True).start()
        self._schedule_update_poll()

    def _update_check_worker(self) -> None:
        try:
            info = check_for_update()
        except Exception:
            info = None
        self._update_queue.put(("check", info))

    def _schedule_update_poll(self) -> None:
        if not self._update_polling:
            self._update_polling = True
            self.root.after(100, self._poll_update_queue)

    def _poll_update_queue(self) -> None:
        self._update_polling = False
        while True:
            try:
                kind, payload = self._update_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "check":
                self._finish_update_check(payload)
            elif kind == "install":
                self._finish_update_install(payload)
        if self._update_checking or self._update_installing:
            self._schedule_update_poll()

    def _finish_update_check(self, info: UpdateInfo | None) -> None:
        self._update_checking = False
        self._update_buttons()
        if info is None:
            if not self._update_check_silent:
                self._set_status("No update found.")
            return
        if self.busy:
            return
        answer = messagebox.askyesno(
            "Boot Manager update",
            f"New version {info.version} is ready. Update now?",
            parent=self.root,
        )
        if not answer:
            return
        self._start_update_install(info)

    def _start_update_install(self, info: UpdateInfo) -> None:
        self._update_info = info
        self._update_installing = True
        self._set_busy(True)
        self._set_status(f"Downloading Boot Manager {info.version}...")
        threading.Thread(
            target=self._update_install_worker, args=(info,), daemon=True
        ).start()
        self._schedule_update_poll()

    def _update_install_worker(self, info: UpdateInfo) -> None:
        try:
            install_update(info)
            error = None
        except UpdateError as exc:
            error = str(exc)
        except Exception:
            error = "The update could not be installed. Boot Manager was not changed."
        self._update_queue.put(("install", error))

    def _finish_update_install(self, error: object) -> None:
        self._update_installing = False
        self._set_busy(False)
        if error:
            self._set_status(str(error), error=True)
            return
        version = self._update_info.version if self._update_info else ""
        self._set_status(
            f"Boot Manager {version} is ready. Close and start Boot Manager again to use it.",
            ok=True,
        )

    def _build_main_glass(self, choices: list[BootChoice]) -> None:
        self._clear_root()
        self.busy = False
        self._text = GLASS_TEXT
        self._muted = GLASS_MUTED
        self._panel_bg = GLASS_BLACK
        self._row_bg = GLASS_BLACK
        self._row_select_bg = GLASS_BLACK
        self._row_hover_bg = GLASS_BLACK
        self._card_bg = GLASS_BLACK
        self._wrap = 760
        self.root.configure(bg=GLASS_BLACK)

        outer = tk.Frame(self.root, bg=GLASS_BLACK, padx=52, pady=36)
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=GLASS_BLACK)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Boot Manager",
            font=("Segoe UI", 24, "bold"),
            bg=GLASS_BLACK,
            fg=GLASS_TEXT,
        ).pack(side="left")
        self._build_style_picker(
            header,
            bg=GLASS_BLACK,
            muted=GLASS_MUTED,
            combo_style="GlassStyle.TCombobox",
        ).pack(side="right")
        self.update_btn = ttk.Button(
            header,
            text="Check for updates",
            style="GlassSmall.TButton",
            command=self._manual_check_updates,
        )
        self.update_btn.pack(side="right", padx=(0, 10))

        tk.Label(
            outer,
            text="Choose what to start the PC next.",
            font=("Segoe UI", 14),
            bg=GLASS_BLACK,
            fg=GLASS_TEXT,
        ).pack(anchor="w", pady=(10, 0))
        tk.Label(
            outer,
            text="Only the next start changes.",
            font=("Segoe UI", 10),
            bg=GLASS_BLACK,
            fg=GLASS_MUTED,
        ).pack(anchor="w", pady=(4, 0))

        list_header = tk.Frame(outer, bg=GLASS_BLACK)
        list_header.pack(fill="x", pady=(42, 0))
        tk.Label(
            list_header,
            text="Start choices",
            font=("Segoe UI", 11),
            bg=GLASS_BLACK,
            fg=GLASS_MUTED,
        ).pack(side="left")
        self.add_btn = ttk.Button(
            list_header,
            text="Add my own",
            style="GlassSmall.TButton",
            command=self._open_add_dialog,
        )
        self.add_btn.pack(side="right")

        list_shell = tk.Frame(outer, bg=GLASS_BLACK)
        list_shell.pack(fill="both", expand=True, pady=(18, 0))
        canvas_list = tk.Canvas(
            list_shell, bg=GLASS_BLACK, highlightthickness=0, bd=0, height=300
        )
        scrollbar = ttk.Scrollbar(
            list_shell,
            orient="vertical",
            command=canvas_list.yview,
            style="Glass.Vertical.TScrollbar",
        )
        self._glass_scrollbar = scrollbar
        canvas_list.configure(yscrollcommand=scrollbar.set)
        canvas_list.pack(side="left", fill="both", expand=True)

        self.choices_frame = tk.Frame(canvas_list, bg=GLASS_BLACK)
        window_id = canvas_list.create_window(
            (0, 0), window=self.choices_frame, anchor="nw"
        )
        self._choices_window_id = window_id
        self.choices_frame.bind("<Configure>", self._on_glass_choices_configure)
        canvas_list.bind("<Configure>", self._on_glass_list_configure)
        self.choices_canvas = canvas_list

        tk.Label(
            outer,
            text=(
                "Linux systems appear when the PC lists them. "
                "macOS needs Apple hardware."
            ),
            font=("Segoe UI", 10),
            bg=GLASS_BLACK,
            fg=GLASS_MUTED,
            wraplength=self._wrap,
            justify="left",
        ).pack(anchor="w", pady=(12, 0))

        self.primary_btn = ttk.Button(
            outer,
            text="Use this and restart",
            style="GlassPrimary.TButton",
            command=self._use_selected,
            state="disabled",
        )
        self.primary_btn.pack(anchor="w", pady=(18, 0))

        self.restore_holder = tk.Frame(outer, bg=GLASS_BLACK)
        self.restore_holder.pack(anchor="w", fill="x", pady=(10, 0))

        self.status_label = tk.Label(
            outer,
            text="Pick one start choice from the list.",
            font=("Segoe UI", 10),
            bg=GLASS_BLACK,
            fg=GLASS_MUTED,
            anchor="w",
            justify="left",
            wraplength=self._wrap,
        )
        self.status_label.pack(fill="x", pady=(10, 0))

        self._refresh_choices(choices)
        self.root.update_idletasks()
        self._sync_glass_scrollbar()

    def _on_glass_choices_configure(self, _event: object = None) -> None:
        canvas = self.choices_canvas
        if canvas is not None and canvas.winfo_exists():
            canvas.configure(scrollregion=canvas.bbox("all"))
        self._sync_glass_scrollbar()

    def _on_glass_list_configure(self, event: tk.Event) -> None:
        if self.choices_canvas is not None and self._choices_window_id is not None:
            self.choices_canvas.itemconfigure(self._choices_window_id, width=event.width)
        self._reflow_pill_groups()
        self._sync_glass_scrollbar()

    def _sync_glass_scrollbar(self) -> None:
        scrollbar = self._glass_scrollbar
        canvas = self.choices_canvas
        frame = self.choices_frame
        if scrollbar is None or canvas is None or frame is None:
            return
        if not (
            scrollbar.winfo_exists()
            and canvas.winfo_exists()
            and frame.winfo_exists()
        ):
            return
        needs_bar = frame.winfo_reqheight() > canvas.winfo_height() + 1
        is_packed = bool(scrollbar.winfo_manager())
        if needs_bar and not is_packed:
            scrollbar.pack(side="right", fill="y", padx=(10, 0))
        elif not needs_bar and is_packed:
            scrollbar.pack_forget()
            canvas.yview_moveto(0)

    def _add_pill_group(
        self, title: str, items: list[BootChoice], empty_text: str
    ) -> None:
        assert self.choices_frame is not None
        tk.Label(
            self.choices_frame,
            text=title,
            font=("Segoe UI", 11),
            bg=self._card_bg,
            fg=self._muted,
        ).pack(anchor="w", pady=(0, 8))
        if not items:
            tk.Label(
                self.choices_frame,
                text=empty_text,
                font=("Segoe UI", 10),
                bg=self._card_bg,
                fg=self._muted,
            ).pack(anchor="w", pady=(0, 20))
            return
        row_frame = tk.Frame(self.choices_frame, bg=self._card_bg)
        row_frame.pack(anchor="w", pady=(0, 6))
        cards: list[OsPillCard] = []
        for choice in items:
            card = OsPillCard(
                row_frame,
                choice,
                _os_brand_key(choice),
                command=self._select_pill,
                bg=self._card_bg,
            )
            cards.append(card)
            self._pill_cards.append(card)
        self._pill_groups.append((row_frame, cards))

    def _reflow_pill_groups(self) -> None:
        if not self._pill_groups:
            return
        width = 800
        canvas = self.choices_canvas
        if canvas is not None and canvas.winfo_exists():
            actual = canvas.winfo_width()
            if actual > 80:
                width = actual
        gap = 18
        columns = max(
            1,
            min(4, (width + gap) // (OsPillCard.WIDTH + gap)),
        )
        for row_frame, cards in self._pill_groups:
            if not row_frame.winfo_exists():
                continue
            for card in cards:
                if card.winfo_exists():
                    card.grid_forget()
            for index, card in enumerate(cards):
                if not card.winfo_exists():
                    continue
                card.grid(
                    row=index // columns,
                    column=index % columns,
                    padx=(0, gap),
                    pady=(0, 14),
                    sticky="nw",
                )

    def _add_group(self, title: str, items: list[BootChoice], empty_text: str) -> None:
        assert self.choices_frame is not None
        tk.Label(
            self.choices_frame,
            text=title,
            font=("Segoe UI", 14, "bold"),
            bg=self._card_bg,
            fg=self._text,
        ).pack(anchor="w", padx=10, pady=(12, 4))
        if not items:
            tk.Label(
                self.choices_frame,
                text=empty_text,
                font=("Segoe UI", 11),
                bg=self._card_bg,
                fg=self._muted,
            ).pack(anchor="w", padx=14, pady=(0, 8))
            return
        for choice in items:
            row = tk.Radiobutton(
                self.choices_frame,
                text=_choice_label(choice),
                variable=self.selected_key,
                value=choice.key,
                command=self._on_select,
                indicatoron=False,
                bg=self._row_bg,
                fg=self._text,
                selectcolor=self._row_select_bg,
                activebackground=self._row_hover_bg,
                activeforeground=self._text,
                font=("Segoe UI", 12, "bold"),
                anchor="w",
                justify="left",
                padx=12,
                pady=9,
                bd=1,
                relief="flat",
                highlightthickness=0,
                cursor="hand2",
                takefocus=True,
            )
            row.pack(fill="x", padx=6, pady=2)
            self.choice_rows.append(row)

    def _refresh_choices(self, choices: list[BootChoice] | None = None) -> bool:
        if choices is None:
            try:
                choices = self.service.list_choices()
            except ActionError as exc:
                self._set_status(str(exc), error=True)
                return False
        self.choices = list(choices)
        self.selected_key.set("")
        if self.choices_frame is None:
            return False
        for child in self.choices_frame.winfo_children():
            child.destroy()
        self.choice_rows = []
        self._pill_cards = []
        self._pill_groups = []

        windows = [c for c in self.choices if c.family is EntryFamily.WINDOWS]
        others = [c for c in self.choices if c.family is not EntryFamily.WINDOWS]
        if self.style == STYLE_GLASS and self._glass_scrollbar is not None:
            self._add_pill_group(
                "Windows on this PC", windows, "No Windows systems were found."
            )
            self._add_pill_group(
                "Linux and other systems",
                others,
                "No Linux or other systems were found.",
            )
            self._reflow_pill_groups()
        else:
            self._add_group(
                "Windows on this PC", windows, "No Windows systems were found."
            )
            self._add_group(
                "Linux and other systems",
                others,
                "No Linux or other systems were found.",
            )
        if self.choices_canvas is not None:
            self.choices_canvas.yview_moveto(0)
        self._refresh_restore()
        self._update_buttons()
        if self.style == STYLE_GLASS:
            self._sync_glass_scrollbar()
        return True

    def _refresh_restore(self) -> None:
        if self.restore_holder is None:
            return
        for child in self.restore_holder.winfo_children():
            child.destroy()
        self.restore_btn = None
        try:
            backup = self.service.latest_boot_backup()
        except Exception:
            backup = None
        if backup is None:
            tk.Label(
                self.restore_holder,
                text=(
                    "No saved boot settings yet. Boot Manager saves a copy "
                    "before it changes anything."
                ),
                font=("Segoe UI", 10),
                bg=self._panel_bg,
                fg=self._muted,
                anchor="w",
                justify="left",
                wraplength=self._wrap,
            ).pack(fill="x")
        else:
            self.restore_btn = ttk.Button(
                self.restore_holder,
                text=(
                    "Restore saved boot settings "
                    f"(saved {format_backup_time(backup.created_at)})"
                ),
                style=(
                    "GlassSecondary.TButton"
                    if self.style == STYLE_GLASS
                    else "Secondary.TButton"
                ),
                command=self._restore,
            )
            if self.style == STYLE_GLASS:
                self.restore_btn.pack(anchor="w")
            else:
                self.restore_btn.pack(fill="x")
            tk.Label(
                self.restore_holder,
                text=(
                    "This puts back the settings from that backup. Boot Manager "
                    "saves your current settings first. It does not restart the PC."
                ),
                font=("Segoe UI", 10),
                bg=self._panel_bg,
                fg=self._muted,
                anchor="w",
                justify="left",
                wraplength=self._wrap,
            ).pack(fill="x", pady=(4, 0))
        self._update_buttons()

    def _set_status(self, text: str, *, error: bool = False, ok: bool = False) -> None:
        if self.status_label is None:
            return
        glass = self.style == STYLE_GLASS
        if error:
            color = GLASS_ERROR if glass else ERROR
        elif ok:
            color = GLASS_OK if glass else SUCCESS
        else:
            color = self._muted
        self.status_label.configure(text=text, fg=color)

    def _update_buttons(self) -> None:
        if self.primary_btn is not None:
            state = "normal" if (self._selected_choice() and not self.busy) else "disabled"
            self.primary_btn.configure(state=state)
        if self.add_btn is not None:
            state = "normal" if (self.choices and not self.busy) else "disabled"
            self.add_btn.configure(state=state)
        if self.restore_btn is not None:
            self.restore_btn.configure(state="disabled" if self.busy else "normal")
        if self.style_combo is not None:
            self.style_combo.configure(state="disabled" if self.busy else "readonly")
        if self.update_btn is not None:
            state = (
                "disabled"
                if (self.busy or self._update_checking or self._update_installing)
                else "normal"
            )
            self.update_btn.configure(state=state)
        for row in self.choice_rows:
            row.configure(state="disabled" if self.busy else "normal")
        for card in self._pill_cards:
            if card.winfo_exists():
                card.set_state(
                    selected=card.choice.key == self.selected_key.get(),
                    busy=self.busy,
                )

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.root.configure(cursor="watch" if busy else "")
        self._update_buttons()

    def _selected_choice(self) -> BootChoice | None:
        key = self.selected_key.get()
        for choice in self.choices:
            if choice.key == key:
                return choice
        return None

    def _select_pill(self, key: str) -> None:
        if self.busy:
            return
        self.selected_key.set(key)
        self._on_select()

    def _on_select(self) -> None:
        if self.busy:
            return
        choice = self._selected_choice()
        if choice is None:
            self._set_status("Pick one start choice from the list.")
            self._update_buttons()
            return
        self._set_status(
            f'Selected "{choice.name}". Press "Use this and restart" to continue.'
        )
        self._update_buttons()

    def _use_selected(self) -> None:
        choice = self._selected_choice()
        if choice is None or self.busy:
            return

        dialog = RestartDialog(self.root, choice.name)
        self.root.wait_window(dialog)
        if not dialog.result:
            return

        self._set_busy(True)
        self._set_status(
            f"Saving your boot settings, then setting the next start to {choice.name}..."
        )
        self.root.update_idletasks()
        try:
            self.service.set_next_boot(choice.target_source, choice.target_id)
        except ActionError as exc:
            self._set_busy(False)
            self._refresh_choices()
            self._set_status(str(exc), error=True)
            return

        self._set_status(
            f'Next start is set to "{choice.name}". Restarting the PC now...', ok=True
        )
        self.root.update_idletasks()
        try:
            self.service.restart_pc()
        except ActionError as exc:
            self._set_busy(False)
            self._refresh_choices()
            self._set_status(str(exc), error=True)
            return
        self.root.after(600, self.root.destroy)

    def _restore(self) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self._set_status(
            "Saving your current boot settings, then restoring the saved ones..."
        )
        self.root.update_idletasks()
        try:
            backup = self.service.restore_latest()
        except ActionError as exc:
            self._set_busy(False)
            self._refresh_choices()
            self._set_status(str(exc), error=True)
            return
        self._set_busy(False)
        if self._refresh_choices():
            self._set_status(
                "Your saved boot settings from "
                f"{format_backup_time(backup.created_at)} are back. "
                "Restart the PC to use them.",
                ok=True,
            )

    def _open_add_dialog(self) -> None:
        if self.busy:
            return
        try:
            targets = self.service.list_targets()
        except ActionError as exc:
            self._set_status(str(exc), error=True)
            return
        if not targets:
            self._set_status(
                "Boot Manager found no start choices to name. Nothing was added.",
                error=True,
            )
            return
        dialog = AddChoiceDialog(self.root, self.service, targets)
        self.root.wait_window(dialog)
        if dialog.created is not None:
            if self._refresh_choices():
                self._set_status(
                    f'Added "{dialog.created.name}". It now appears in the start choices.',
                    ok=True,
                )


class RestartDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, choice_name: str) -> None:
        super().__init__(parent)
        self.result = False
        self.title("Restart now?")
        self.configure(bg=CARD)
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        body = tk.Frame(self, bg=CARD, padx=28, pady=24)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text="Restart now?",
            font=("Segoe UI", 20, "bold"),
            bg=CARD,
            fg=TEXT,
        ).pack(anchor="w")
        message = (
            f'Restart the PC now and start "{choice_name}" next?\n\n'
            "Boot Manager will save your boot settings first.\n"
            "This changes only the next start. After that, the PC goes back "
            "to its usual start."
        )
        tk.Label(
            body,
            text=message,
            font=("Segoe UI", 12),
            bg=CARD,
            fg=TEXT,
            justify="left",
            wraplength=520,
        ).pack(anchor="w", pady=(12, 0))

        buttons = tk.Frame(body, bg=CARD)
        buttons.pack(fill="x", pady=(22, 0))
        cancel_btn = ttk.Button(
            buttons, text="Cancel", style="Secondary.TButton", command=self._cancel
        )
        cancel_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        restart_btn = ttk.Button(
            buttons, text="Restart now", style="Primary.TButton", command=self._confirm
        )
        restart_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))

        self.bind("<Escape>", lambda _event: self._cancel())
        center_dialog(self, parent, 600)
        self.grab_set()
        cancel_btn.focus_set()

    def _confirm(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()


class AddChoiceDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        service: BootService,
        targets: list[BootEntry],
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.targets = list(targets)
        self.created: BootChoice | None = None
        self._busy = False
        self.title("Add my own start choice")
        self.configure(bg=CARD)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.minsize(680, 560)

        body = tk.Frame(self, bg=CARD, padx=28, pady=22)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text="Add my own start choice",
            font=("Segoe UI", 20, "bold"),
            bg=CARD,
            fg=TEXT,
        ).pack(anchor="w")
        tk.Label(
            body,
            text=(
                "Give one of the real start choices below a name you know. "
                "This adds a name in Boot Manager only. It does not add a new "
                "system or change a boot entry."
            ),
            font=("Segoe UI", 11),
            bg=CARD,
            fg=MUTED,
            justify="left",
            wraplength=680,
        ).pack(anchor="w", pady=(8, 14))

        tk.Label(
            body,
            text="Your name for it",
            font=("Segoe UI", 11, "bold"),
            bg=CARD,
            fg=TEXT,
        ).pack(anchor="w")
        self.name_var = tk.StringVar(master=self)
        self.name_entry = tk.Entry(
            body,
            textvariable=self.name_var,
            font=("Segoe UI", 14),
            bg="#ffffff",
            fg=TEXT,
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=PRIMARY,
        )
        self.name_entry.pack(fill="x", ipady=8, pady=(4, 14))

        tk.Label(
            body,
            text="Pick the real start choice",
            font=("Segoe UI", 11, "bold"),
            bg=CARD,
            fg=TEXT,
        ).pack(anchor="w")
        list_frame = tk.Frame(body, bg=CARD)
        list_frame.pack(fill="both", expand=True, pady=(4, 0))
        self.listbox = tk.Listbox(
            list_frame,
            font=("Segoe UI", 12),
            bg="#ffffff",
            fg=TEXT,
            selectbackground=PRIMARY,
            selectforeground="#ffffff",
            activestyle="none",
            exportselection=False,
            height=min(8, max(1, len(self.targets))),
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=PRIMARY,
        )
        scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.listbox.yview
        )
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        if len(self.targets) > 8:
            scrollbar.pack(side="right", fill="y")
        for target in self.targets:
            self.listbox.insert("end", _target_label(target))
        if self.targets:
            self.listbox.selection_set(0)
            self.listbox.activate(0)

        self.error_label = tk.Label(
            body,
            text="",
            font=("Segoe UI", 11),
            bg=CARD,
            fg=ERROR,
            justify="left",
            wraplength=680,
        )
        self.error_label.pack(anchor="w", pady=(8, 0))

        buttons = tk.Frame(body, bg=CARD)
        buttons.pack(fill="x", pady=(10, 0))
        self.cancel_btn = ttk.Button(
            buttons, text="Cancel", style="Secondary.TButton", command=self._cancel
        )
        self.cancel_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.save_btn = ttk.Button(
            buttons,
            text="Save my choice",
            style="Primary.TButton",
            command=self._save,
        )
        self.save_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))

        self.bind("<Escape>", lambda _event: self._cancel())
        center_dialog(self, parent, 760, 650)
        self.grab_set()
        self.name_entry.focus_set()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.name_entry.configure(state=state)
        self.listbox.configure(state=state)
        self.cancel_btn.configure(state=state)
        self.save_btn.configure(state=state)
        self.save_btn.configure(text="Saving a backup first..." if busy else "Save my choice")
        self.configure(cursor="watch" if busy else "")

    def _save(self) -> None:
        if self._busy:
            return
        selection = self.listbox.curselection()
        if not selection:
            self.error_label.configure(text="Pick one of the start choices in the list.")
            return
        target = self.targets[selection[0]]
        self.error_label.configure(text="")
        self._set_busy(True)
        self.update_idletasks()
        try:
            self.created = self.service.add_custom_choice(
                self.name_var.get(), target.source, target.id
            )
        except ActionError as exc:
            self._set_busy(False)
            self.error_label.configure(text=str(exc))
            return
        self.destroy()

    def _cancel(self) -> None:
        if self._busy:
            return
        self.destroy()


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    BootManagerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
