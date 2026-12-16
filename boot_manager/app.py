"""The Boot Manager window. Plain words, large buttons, no jargon."""

from __future__ import annotations

import ctypes
import math
import os
import sys
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError as exc:  # pragma: no cover - Windows Python includes Tkinter
    raise SystemExit("Boot Manager needs Tkinter, which comes with Python on Windows.") from exc

from .actions import ActionError, BackupInfo, BootService
from .bcd import BootChoice, BootEntry, EntryFamily
from .settings import (
    STYLE_CLASSIC,
    STYLE_GLASS,
    STYLE_IDS_BY_LABEL,
    STYLE_LABELS,
    SettingsStore,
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

# Glass Pill style colours. No third-party tools or images are needed at run time.
GLASS_BLACK = "#000000"
GLASS_TEXT = "#f1f5f9"
GLASS_MUTED = "#b3c0d0"
GLASS_PANEL = "#0f141b"
GLASS_PANEL_TOP = "#151c25"
GLASS_PANEL_BOTTOM = "#0a0d12"
GLASS_PANEL_LINE = "#354252"
GLASS_PANEL_INNER = "#1d2631"
GLASS_CARD = "#090d12"
GLASS_CARD_LINE = "#2c3845"
GLASS_ROW = "#121922"
GLASS_SELECT = "#1f3d60"
GLASS_HOVER = "#1a2533"
GLASS_PILL_TOP = "#171e28"
GLASS_PILL_BOTTOM = "#090c11"
GLASS_PILL_LINE = "#3d4c5e"
GLASS_PILL_INNER = "#1c2531"
GLASS_ACCENT = "#2563eb"
GLASS_ACCENT_ACTIVE = "#3b82f6"
GLASS_ERROR = "#ff9b9b"
GLASS_OK = "#7ee0a5"
GLASS_PILL_X1 = 18
GLASS_PILL_X2 = 160
GLASS_PANEL_X1 = 178
GLASS_PANEL_MARGIN = 18
GLASS_PANEL_RADIUS = 36
LOGO_SIZE = 96

# Brand colours for the operating system pills. Logos are drawn with code.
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
PILL_CARD_WIDTH = 122
PILL_CARD_HEIGHT = 132
PILL_CARD_INSET = 4
PILL_CARD_RADIUS = 30
PILL_LOGO_CENTER_Y = 40
PILL_LOGO_RADIUS = 21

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


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _mix_hex(start: str, end: str, amount: float) -> str:
    amount = min(1.0, max(0.0, amount))
    start_rgb = _hex_to_rgb(start)
    end_rgb = _hex_to_rgb(end)
    red, green, blue = (
        round(start_rgb[index] + (end_rgb[index] - start_rgb[index]) * amount)
        for index in range(3)
    )
    return f"#{red:02x}{green:02x}{blue:02x}"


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


def _draw_round_gradient(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    top_color: str,
    bottom_color: str,
    *,
    outline: str = "",
    width: int = 1,
    tags: tuple[str, ...] = (),
) -> None:
    radius = max(0.0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    height = max(1.0, y2 - y1)
    for row in range(int(round(y1)), int(round(y2)) + 1):
        amount = (row - y1) / height
        if row < y1 + radius:
            offset = (y1 + radius) - row
            inset = radius - math.sqrt(max(0.0, radius * radius - offset * offset))
        elif row > y2 - radius:
            offset = row - (y2 - radius)
            inset = radius - math.sqrt(max(0.0, radius * radius - offset * offset))
        else:
            inset = 0.0
        canvas.create_line(
            x1 + inset,
            row + 0.5,
            x2 - inset,
            row + 0.5,
            fill=_mix_hex(top_color, bottom_color, amount),
            width=1,
            tags=tags,
        )
    if outline:
        _draw_round_rect(
            canvas, x1, y1, x2, y2, radius, outline=outline, width=width, tags=tags
        )


def _asset_path(name: str) -> Path:
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        candidate = Path(frozen_root) / "boot_manager" / "assets" / name
        if candidate.is_file():
            return candidate
    return Path(__file__).resolve().parent / "assets" / name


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


def _draw_os_logo(
    canvas: tk.Canvas, brand: str, cx: float, cy: float, badge_fill: str
) -> None:
    white = "#ffffff"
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
        cx - 5, cy - 5, cx + 5, cy + 5, fill=badge_fill, outline=badge_fill,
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
        self.bind("<Button-1>", self._activate)
        self.bind("<Return>", self._activate)
        self.bind("<space>", self._activate)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<FocusIn>", self._focus_in)
        self.bind("<FocusOut>", self._focus_out)
        self.draw()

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
        top = _mix_hex(brand, "#0f141b", 0.28)
        bottom = _mix_hex(brand, "#05070a", 0.70)
        if self.hover and not self.busy:
            top = _mix_hex(top, "#ffffff", 0.07)
            bottom = _mix_hex(bottom, "#ffffff", 0.05)
        inset = PILL_CARD_INSET
        radius = PILL_CARD_RADIUS
        x1 = inset
        y1 = inset
        x2 = width - inset
        y2 = height - inset
        if self.selected:
            _draw_round_rect(
                self, 0.5, 0.5, width - 0.5, height - 0.5, radius + 3,
                fill=_mix_hex(brand, "#ffffff", 0.42), outline="",
            )
        _draw_round_gradient(self, x1, y1, x2, y2, radius, top, bottom)
        if self.selected:
            border = "#ffffff"
            border_width = 2
        elif self.hover or self._focused:
            border = "#ffffff"
            border_width = 2
        else:
            border = _mix_hex(brand, "#ffffff", 0.62)
            border_width = 1
        _draw_round_rect(
            self, x1, y1, x2, y2, radius, outline=border, width=border_width,
        )
        _draw_round_rect(
            self, x1 + 2.5, y1 + 2.5, x2 - 2.5, y2 - 2.5, radius - 3,
            outline=_mix_hex(top, "#ffffff", 0.24), width=1,
        )
        self.create_line(
            x1 + radius - 4, y1 + 2, x2 - radius + 4, y1 + 2,
            fill=_mix_hex(top, "#ffffff", 0.5), width=1,
        )

        cx = width / 2
        logo_cy = PILL_LOGO_CENTER_Y
        logo_r = PILL_LOGO_RADIUS
        badge_fill = _mix_hex(top, "#ffffff", 0.12)
        self.create_oval(
            cx - logo_r, logo_cy - logo_r, cx + logo_r, logo_cy + logo_r,
            fill=badge_fill, outline=_mix_hex(top, "#ffffff", 0.45), width=1,
        )
        _draw_os_logo(self, self.brand_key, cx, logo_cy, badge_fill)

        lines = _wrap_pill_label(_choice_label(self.choice))
        line_height = 14
        last_y = y2 - 22
        first_y = last_y - (len(lines) - 1) * line_height
        for index, line in enumerate(lines):
            self.create_text(
                cx, first_y + index * line_height, text=line,
                font=("Segoe UI", 10, "bold"), fill="#ffffff",
                justify="center", anchor="center",
            )

        if self.selected:
            bx = x2 - 17
            by = y1 + 17
            self.create_oval(
                bx - 8.5, by - 8.5, bx + 8.5, by + 8.5,
                fill="#ffffff", outline=_mix_hex(brand, "#05070a", 0.35), width=1,
            )
            self.create_line(
                bx - 4, by, bx - 1, by + 4, bx + 5, by - 4,
                fill=_mix_hex(brand, "#05070a", 0.55), width=2,
                capstyle=tk.ROUND, joinstyle=tk.ROUND,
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
        self._glass_canvas: tk.Canvas | None = None
        self._glass_content: tk.Frame | None = None
        self._list_card_canvas: tk.Canvas | None = None
        self._logo_image: tk.PhotoImage | None = None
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
            font=("Segoe UI", 14, "bold"),
            padding=(18, 14),
            background=GLASS_ACCENT,
            foreground="#ffffff",
            borderwidth=0,
        )
        style.map(
            "GlassPrimary.TButton",
            background=[("disabled", "#243143"), ("active", GLASS_ACCENT_ACTIVE)],
            foreground=[("disabled", "#78879a")],
        )
        style.configure(
            "GlassSecondary.TButton",
            font=("Segoe UI", 12, "bold"),
            padding=(14, 11),
            background="#18212c",
            foreground="#eaf2fb",
            borderwidth=1,
            bordercolor="#39495b",
            lightcolor="#39495b",
            darkcolor="#39495b",
        )
        style.map(
            "GlassSecondary.TButton",
            background=[("disabled", "#11171f"), ("active", "#243140")],
            foreground=[("disabled", "#697788")],
        )
        style.configure(
            "GlassSmall.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=(12, 7),
            background="#18212c",
            foreground="#eaf2fb",
            borderwidth=1,
            bordercolor="#39495b",
            lightcolor="#39495b",
            darkcolor="#39495b",
        )
        style.map(
            "GlassSmall.TButton",
            background=[("disabled", "#11171f"), ("active", "#243140")],
            foreground=[("disabled", "#697788")],
        )
        style.configure(
            "GlassStyle.TCombobox",
            font=("Segoe UI", 10),
            fieldbackground="#0b1016",
            background="#0b1016",
            foreground=GLASS_TEXT,
            arrowcolor="#c7d3e1",
            bordercolor="#3b495b",
            lightcolor="#3b495b",
            darkcolor="#3b495b",
            padding=(6, 3),
        )
        style.map(
            "GlassStyle.TCombobox",
            fieldbackground=[("readonly", "#0b1016"), ("disabled", "#0d1116")],
            foreground=[("readonly", GLASS_TEXT), ("disabled", "#6b7888")],
            background=[("readonly", "#0b1016"), ("active", GLASS_HOVER), ("disabled", "#0d1116")],
            selectbackground=[("readonly", "#0b1016")],
            selectforeground=[("readonly", GLASS_TEXT)],
            arrowcolor=[("active", "#ffffff"), ("disabled", "#5c6877")],
        )
        style.configure(
            "Glass.Vertical.TScrollbar",
            troughcolor=GLASS_CARD,
            background="#293440",
            bordercolor=GLASS_CARD,
            darkcolor="#293440",
            lightcolor="#293440",
            arrowcolor="#94a6ba",
            gripcount=0,
            arrowsize=12,
        )
        style.map(
            "Glass.Vertical.TScrollbar",
            background=[("active", "#3a4a5c"), ("pressed", "#4a5d72")],
            arrowcolor=[("active", "#dfe9f4")],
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
        self._glass_canvas = None
        self._glass_content = None
        self._list_card_canvas = None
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
        card_bg = GLASS_PANEL if glass else CARD
        border = GLASS_PANEL_LINE if glass else BORDER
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

    def _build_main_glass(self, choices: list[BootChoice]) -> None:
        self._clear_root()
        self.busy = False
        self._text = GLASS_TEXT
        self._muted = GLASS_MUTED
        self._panel_bg = GLASS_PANEL
        self._row_bg = GLASS_ROW
        self._row_select_bg = GLASS_SELECT
        self._row_hover_bg = GLASS_HOVER
        self._card_bg = GLASS_CARD
        self._wrap = 650
        self.root.configure(bg=GLASS_BLACK)

        canvas = tk.Canvas(
            self.root, bg=GLASS_BLACK, highlightthickness=0, bd=0
        )
        canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self._glass_canvas = canvas
        content = tk.Frame(self.root, bg=GLASS_PANEL)
        self._glass_content = content
        canvas.bind("<Configure>", self._on_glass_configure)

        header = tk.Frame(content, bg=GLASS_PANEL)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Boot Manager",
            font=("Segoe UI", 26, "bold"),
            bg=GLASS_PANEL,
            fg=GLASS_TEXT,
        ).pack(side="left")
        self._build_style_picker(
            header,
            bg=GLASS_PANEL,
            muted=GLASS_MUTED,
            combo_style="GlassStyle.TCombobox",
        ).pack(side="right", pady=(8, 0))
        tk.Label(
            content,
            text="Choose what to start the PC next.",
            font=("Segoe UI", 14, "bold"),
            bg=GLASS_PANEL,
            fg=GLASS_TEXT,
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            content,
            text=(
                "Boot Manager changes only the next start. After that, the PC "
                "goes back to its usual start."
            ),
            font=("Segoe UI", 11),
            bg=GLASS_PANEL,
            fg=GLASS_MUTED,
            wraplength=self._wrap,
            justify="left",
        ).pack(anchor="w", pady=(3, 6))

        list_header = tk.Frame(content, bg=GLASS_PANEL)
        list_header.pack(fill="x")
        tk.Label(
            list_header,
            text="Start choices",
            font=("Segoe UI", 15, "bold"),
            bg=GLASS_PANEL,
            fg=GLASS_TEXT,
        ).pack(side="left")
        self.add_btn = ttk.Button(
            list_header,
            text="Add my own",
            style="GlassSmall.TButton",
            command=self._open_add_dialog,
        )
        self.add_btn.pack(side="right")

        list_shell = tk.Frame(content, bg=GLASS_PANEL)
        list_shell.pack(fill="both", expand=True, pady=(4, 5))
        card_canvas = tk.Canvas(
            list_shell, bg=GLASS_CARD, highlightthickness=0, bd=0, height=260
        )
        card_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self._list_card_canvas = card_canvas
        card_canvas.bind("<Configure>", self._draw_glass_list_card)
        holder = tk.Frame(list_shell, bg=GLASS_CARD)
        holder.pack(fill="both", expand=True, padx=11, pady=9)
        canvas_list = tk.Canvas(
            holder, bg=GLASS_CARD, highlightthickness=0, height=236
        )
        scrollbar = ttk.Scrollbar(
            holder,
            orient="vertical",
            command=canvas_list.yview,
            style="Glass.Vertical.TScrollbar",
        )
        canvas_list.configure(yscrollcommand=scrollbar.set)
        canvas_list.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=2)
        scrollbar.pack(side="right", fill="y", padx=(0, 2), pady=2)

        self.choices_frame = tk.Frame(canvas_list, bg=GLASS_CARD)
        window_id = canvas_list.create_window(
            (0, 0), window=self.choices_frame, anchor="nw"
        )
        self._choices_window_id = window_id
        self.choices_frame.bind(
            "<Configure>",
            lambda _event: canvas_list.configure(
                scrollregion=canvas_list.bbox("all")
            ),
        )
        canvas_list.bind("<Configure>", self._on_glass_list_configure)
        self.choices_canvas = canvas_list

        tk.Label(
            content,
            text=(
                "Linux and other systems show up here when the PC has them. "
                "macOS only starts on Apple computers. A normal PC cannot start macOS."
            ),
            font=("Segoe UI", 10),
            bg=GLASS_PANEL,
            fg=GLASS_MUTED,
            wraplength=self._wrap,
            justify="left",
        ).pack(anchor="w", pady=(0, 5))

        self.primary_btn = ttk.Button(
            content,
            text="Use this and restart",
            style="GlassPrimary.TButton",
            command=self._use_selected,
            state="disabled",
        )
        self.primary_btn.pack(fill="x")

        self.restore_holder = tk.Frame(content, bg=GLASS_PANEL)
        self.restore_holder.pack(fill="x", pady=(6, 0))

        self.status_label = tk.Label(
            content,
            text="Pick one start choice from the list.",
            font=("Segoe UI", 11),
            bg=GLASS_PANEL,
            fg=GLASS_MUTED,
            anchor="w",
            justify="left",
            wraplength=self._wrap,
        )
        self.status_label.pack(fill="x", pady=(8, 0))

        self._refresh_choices(choices)
        self.root.update_idletasks()
        if self._glass_canvas is not None:
            self._layout_glass(
                self._glass_canvas.winfo_width(), self._glass_canvas.winfo_height()
            )

    def _on_glass_configure(self, event: tk.Event) -> None:
        if self._glass_canvas is None:
            return
        if event.widget is not self._glass_canvas:
            return
        self._draw_glass_back(event.width, event.height)
        self._layout_glass(event.width, event.height)

    def _layout_glass(self, width: int, height: int) -> None:
        if width < 20 or height < 20:
            return
        content = self._glass_content
        if content is not None:
            left = GLASS_PANEL_X1 + GLASS_PANEL_RADIUS
            top = GLASS_PANEL_MARGIN + 28
            right = GLASS_PANEL_MARGIN + GLASS_PANEL_RADIUS
            bottom = GLASS_PANEL_MARGIN + 28
            content_width = max(260, width - left - right)
            content_height = max(240, height - top - bottom)
            content.place(
                x=left, y=top, width=content_width, height=content_height
            )
            self._update_wrap_lengths(max(280, content_width - 2))
        self._draw_glass_list_card()

    def _update_wrap_lengths(self, wrap: int) -> None:
        self._wrap = wrap
        content = self._glass_content
        if content is None:
            return
        stack = [content]
        while stack:
            widget = stack.pop()
            for child in widget.winfo_children():
                stack.append(child)
                if isinstance(child, tk.Label):
                    try:
                        current = int(float(str(child.cget("wraplength"))))
                    except (ValueError, tk.TclError):
                        continue
                    if current > 0:
                        child.configure(wraplength=wrap)

    def _draw_glass_back(self, width: int, height: int) -> None:
        canvas = self._glass_canvas
        if canvas is None:
            return
        canvas.delete("all")

        pill_x1 = GLASS_PILL_X1
        pill_x2 = GLASS_PILL_X2
        pill_y1 = GLASS_PANEL_MARGIN
        pill_y2 = height - GLASS_PANEL_MARGIN
        pill_radius = (pill_x2 - pill_x1) / 2
        _draw_round_gradient(
            canvas, pill_x1, pill_y1, pill_x2, pill_y2, pill_radius,
            GLASS_PILL_TOP, GLASS_PILL_BOTTOM
        )

        cx = (pill_x1 + pill_x2) / 2
        logo_top = pill_y1 + 30
        logo_cy = logo_top + LOGO_SIZE / 2
        for step in range(24):
            amount = step / 23
            glow_radius = 68 - 20 * amount
            canvas.create_oval(
                cx - glow_radius,
                logo_cy - glow_radius,
                cx + glow_radius,
                logo_cy + glow_radius,
                fill=_mix_hex("#151c25", "#225377", amount),
                outline="",
            )

        _draw_round_rect(
            canvas, pill_x1, pill_y1, pill_x2, pill_y2, pill_radius,
            outline=GLASS_PILL_LINE, width=1
        )
        _draw_round_rect(
            canvas, pill_x1 + 2, pill_y1 + 2, pill_x2 - 2, pill_y2 - 2,
            pill_radius - 2, outline=GLASS_PILL_INNER, width=1
        )
        canvas.create_line(
            cx - 24, pill_y1 + 10, cx + 24, pill_y1 + 10,
            fill="#364659", width=2, capstyle=tk.ROUND
        )

        panel_x1 = GLASS_PANEL_X1
        panel_y1 = GLASS_PANEL_MARGIN
        panel_x2 = width - GLASS_PANEL_MARGIN
        panel_y2 = height - GLASS_PANEL_MARGIN
        radius = GLASS_PANEL_RADIUS
        _draw_round_gradient(
            canvas, panel_x1, panel_y1, panel_x2, panel_y2, radius,
            GLASS_PANEL_TOP, GLASS_PANEL_BOTTOM
        )
        _draw_round_rect(
            canvas, panel_x1, panel_y1, panel_x2, panel_y2, radius,
            outline=GLASS_PANEL_LINE, width=1
        )
        _draw_round_rect(
            canvas, panel_x1 + 2, panel_y1 + 2, panel_x2 - 2, panel_y2 - 2,
            radius - 2, outline=GLASS_PANEL_INNER, width=1
        )
        canvas.create_line(
            panel_x1 + radius, panel_y1 + 1, panel_x2 - radius, panel_y1 + 1,
            fill="#46586e", width=1
        )

        if self._logo_image is None:
            self._load_logo()
        if self._logo_image is not None:
            canvas.create_image(cx, logo_top, image=self._logo_image, anchor="n")
        else:
            self._draw_logo_fallback(canvas, cx, logo_top)
        canvas.create_text(
            cx, logo_top + LOGO_SIZE + 18, text="Boot\nManager",
            font=("Segoe UI", 13, "bold"), fill="#edf3f9", justify="center"
        )
        divider_y = logo_top + LOGO_SIZE + 72
        canvas.create_line(
            cx - 26, divider_y, cx + 26, divider_y, fill="#384759", width=1
        )
        canvas.create_text(
            cx, divider_y + 26, text="Next start\nhelper",
            font=("Segoe UI", 9), fill="#93a5b9", justify="center"
        )
        chip_y = pill_y2 - 98
        _draw_round_rect(
            canvas, cx - 30, chip_y, cx + 30, chip_y + 26, 13,
            fill="#18232f", outline="#3d4e62", width=1
        )
        canvas.create_text(
            cx, chip_y + 13, text="UEFI", font=("Segoe UI", 9, "bold"),
            fill="#cfe0f2"
        )
        dots_y = pill_y2 - 44
        for index, offset in enumerate((-16, 0, 16)):
            dot_fill = "#e6f0fa" if index == 1 else "#52657a"
            canvas.create_oval(
                cx + offset - 3, dots_y - 3, cx + offset + 3, dots_y + 3,
                fill=dot_fill, outline=""
            )

    def _load_logo(self) -> None:
        try:
            image = tk.PhotoImage(master=self.root, file=str(_asset_path("logo.png")))
        except tk.TclError:
            self._logo_image = None
            return
        factor = max(1, max(image.width(), image.height()) // LOGO_SIZE)
        if factor > 1:
            image = image.subsample(factor, factor)
        self._logo_image = image

    def _draw_logo_fallback(self, canvas: tk.Canvas, cx: float, top: float) -> None:
        canvas.create_oval(
            cx - 44, top, cx + 44, top + 88, fill="#15618d", outline="#eaf7ff", width=2
        )
        canvas.create_arc(
            cx - 24, top + 20, cx + 24, top + 68, start=305, extent=290,
            style="arc", outline="#ffffff", width=7
        )
        canvas.create_line(
            cx, top + 12, cx, top + 38, fill="#ffffff", width=7, capstyle="round"
        )

    def _draw_glass_list_card(self, _event: object = None) -> None:
        canvas = self._list_card_canvas
        if canvas is None or not canvas.winfo_exists():
            return
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 8 or height < 8:
            return
        canvas.delete("card")
        _draw_round_rect(
            canvas, 1, 1, width - 2, height - 2, 20, fill=GLASS_CARD,
            outline=GLASS_CARD_LINE, width=1, tags=("card",)
        )
        _draw_round_rect(
            canvas, 2, 2, width - 3, height - 3, 19, outline="#141c25",
            width=1, tags=("card",)
        )

    def _on_glass_list_configure(self, event: tk.Event) -> None:
        if self.choices_canvas is not None and self._choices_window_id is not None:
            self.choices_canvas.itemconfigure(self._choices_window_id, width=event.width)
        self._reflow_pill_groups()

    def _add_pill_group(
        self, title: str, items: list[BootChoice], empty_text: str
    ) -> None:
        assert self.choices_frame is not None
        tk.Label(
            self.choices_frame,
            text=title,
            font=("Segoe UI", 12, "bold"),
            bg=self._card_bg,
            fg=self._text,
        ).pack(anchor="w", padx=10, pady=(3, 1))
        if not items:
            tk.Label(
                self.choices_frame,
                text=empty_text,
                font=("Segoe UI", 11),
                bg=self._card_bg,
                fg=self._muted,
            ).pack(anchor="w", padx=14, pady=(0, 8))
            return
        row_frame = tk.Frame(self.choices_frame, bg=self._card_bg)
        row_frame.pack(fill="x", padx=8)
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
        width = 612
        canvas = self.choices_canvas
        if canvas is not None and canvas.winfo_exists():
            actual = canvas.winfo_width()
            if actual > 80:
                width = actual
        gap = 12
        columns = max(
            1,
            min(4, (width - 16 + gap) // (OsPillCard.WIDTH + gap)),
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
                    pady=(0, 4),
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
        if self.style == STYLE_GLASS and self._list_card_canvas is not None:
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
