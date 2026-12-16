"""User settings for Boot Manager, kept apart from boot backups.

The window style is saved in the app's own per-user settings file. It is never
written into the ProgramData backup folders. If the settings file is missing,
unreadable, or holds an unknown style, Boot Manager uses Windows Classic.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

STYLE_CLASSIC = "classic"
STYLE_GLASS = "glass"
DEFAULT_STYLE = STYLE_CLASSIC

STYLE_LABELS = {
    STYLE_CLASSIC: "Windows Classic",
    STYLE_GLASS: "Glass Pill",
}
STYLE_IDS_BY_LABEL = {label: style for style, label in STYLE_LABELS.items()}


def default_settings_path() -> Path:
    """Return the path of the app's own settings file for this user."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "BootManager" / "settings.json"
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home) if config_home else Path.home() / ".config"
    return base / "boot-manager" / "settings.json"


def style_label(style: str) -> str:
    return STYLE_LABELS.get(style, STYLE_LABELS[DEFAULT_STYLE])


def normalize_style(value: object) -> str:
    """Return a known style. Unknown values fall back to Windows Classic."""
    if isinstance(value, str) and value in STYLE_LABELS:
        return value
    return DEFAULT_STYLE


def load_style(path: Path | str | None = None) -> str:
    """Read the saved style. A missing or bad file means Windows Classic."""
    settings_path = Path(path) if path is not None else default_settings_path()
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_STYLE
    if not isinstance(data, dict):
        return DEFAULT_STYLE
    return normalize_style(data.get("style"))


def save_style(style: str, path: Path | str | None = None) -> None:
    """Save the style in the settings file. Other saved keys are kept."""
    if not isinstance(style, str) or style not in STYLE_LABELS:
        raise ValueError("Unknown window style.")
    settings_path = Path(path) if path is not None else default_settings_path()
    data: dict[str, object] = {}
    try:
        loaded = json.loads(settings_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded
    except (OSError, ValueError):
        pass
    data["style"] = style
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = settings_path.with_name(settings_path.name + ".tmp")
    temp_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temp_path, settings_path)


class SettingsStore:
    """Small wrapper around one settings file."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else default_settings_path()

    def load_style(self) -> str:
        return load_style(self.path)

    def save_style(self, style: str) -> None:
        save_style(style, self.path)
