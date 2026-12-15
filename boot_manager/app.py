"""The Boot Manager window. Plain words, large buttons, no jargon."""

from __future__ import annotations

import ctypes
import os

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError as exc:  # pragma: no cover - Windows Python includes Tkinter
    raise SystemExit("Boot Manager needs Tkinter, which comes with Python on Windows.") from exc

from .actions import ActionError, BackupInfo, BootService
from .bcd import BootChoice, BootEntry, EntryFamily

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


class BootManagerApp:
    def __init__(self, root: tk.Tk, service: BootService | None = None) -> None:
        self.root = root
        self.service = service or BootService()
        self.busy = False
        self.choices: list[BootChoice] = []
        self.choice_rows: list[tk.Radiobutton] = []
        self.selected_key = tk.StringVar(master=root, value="")
        self.choices_frame: tk.Frame | None = None
        self.choices_canvas: tk.Canvas | None = None
        self.restore_holder: tk.Frame | None = None
        self.status_label: tk.Label | None = None
        self.primary_btn: ttk.Button | None = None
        self.add_btn: ttk.Button | None = None
        self.restore_btn: ttk.Button | None = None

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
        self.choice_rows = []
        self.choices = []

    def _start(self) -> None:
        self.busy = False
        self.root.configure(cursor="")
        self._clear_root()
        self.root.configure(bg=BG)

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
        outer = tk.Frame(self.root, bg=BG, padx=32, pady=28)
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="Boot Manager",
            font=("Segoe UI", 26, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(anchor="w")
        card = tk.Frame(
            outer,
            bg=CARD,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=28,
            pady=24,
        )
        card.pack(fill="x", pady=(18, 0))
        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 18, "bold"),
            bg=CARD,
            fg=TEXT,
            wraplength=760,
            justify="left",
        ).pack(anchor="w")
        tk.Label(
            card,
            text=message,
            font=("Segoe UI", 12),
            bg=CARD,
            fg=TEXT,
            wraplength=760,
            justify="left",
        ).pack(anchor="w", pady=(10, 0))

        buttons = tk.Frame(outer, bg=BG)
        buttons.pack(fill="x", pady=(20, 0))
        if retry:
            ttk.Button(
                buttons,
                text="Try again",
                style="Primary.TButton",
                command=self._start,
            ).pack(side="left")
            ttk.Button(
                buttons,
                text="Close",
                style="Secondary.TButton",
                command=self.root.destroy,
            ).pack(side="left", padx=(10, 0))
        else:
            ttk.Button(
                buttons,
                text="Close",
                style="Primary.TButton",
                command=self.root.destroy,
            ).pack(fill="x")

    def _build_main(self, choices: list[BootChoice]) -> None:
        self._clear_root()
        self.busy = False
        outer = tk.Frame(self.root, bg=BG, padx=28, pady=20)
        outer.pack(fill="both", expand=True)

        tk.Label(
            outer, text="Boot Manager", font=("Segoe UI", 26, "bold"), bg=BG, fg=TEXT
        ).pack(anchor="w")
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
            wraplength=820,
        )
        self.status_label.pack(fill="x", pady=(10, 0))

        self._refresh_choices(choices)

    def _add_group(self, title: str, items: list[BootChoice], empty_text: str) -> None:
        assert self.choices_frame is not None
        tk.Label(
            self.choices_frame,
            text=title,
            font=("Segoe UI", 14, "bold"),
            bg=CARD,
            fg=TEXT,
        ).pack(anchor="w", padx=10, pady=(12, 4))
        if not items:
            tk.Label(
                self.choices_frame,
                text=empty_text,
                font=("Segoe UI", 11),
                bg=CARD,
                fg=MUTED,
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
                bg=CARD,
                fg=TEXT,
                selectcolor=SELECT_BG,
                activebackground=HOVER,
                activeforeground=TEXT,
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

        windows = [c for c in self.choices if c.family is EntryFamily.WINDOWS]
        others = [c for c in self.choices if c.family is not EntryFamily.WINDOWS]
        self._add_group("Windows on this PC", windows, "No Windows systems were found.")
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
                bg=BG,
                fg=MUTED,
                anchor="w",
                justify="left",
                wraplength=820,
            ).pack(fill="x")
        else:
            self.restore_btn = ttk.Button(
                self.restore_holder,
                text=(
                    "Restore saved boot settings "
                    f"(saved {format_backup_time(backup.created_at)})"
                ),
                style="Secondary.TButton",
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
                bg=BG,
                fg=MUTED,
                anchor="w",
                justify="left",
                wraplength=820,
            ).pack(fill="x", pady=(4, 0))
        self._update_buttons()

    def _set_status(self, text: str, *, error: bool = False, ok: bool = False) -> None:
        if self.status_label is None:
            return
        color = ERROR if error else SUCCESS if ok else MUTED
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
        for row in self.choice_rows:
            row.configure(state="disabled" if self.busy else "normal")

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
