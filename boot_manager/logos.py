"""Paths to the bundled system logo PNGs."""

from __future__ import annotations

import sys
from pathlib import Path

LOGO_BRANDS = (
    "windows",
    "ubuntu",
    "fedora",
    "debian",
    "arch",
    "mint",
    "manjaro",
    "kali",
    "macos",
)
LOGO_KINDS = ("bg", "mark")


def logo_asset_dir() -> Path:
    """Return the logo folder, including inside a PyInstaller bundle."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "boot_manager" / "assets" / "logos"
    return Path(__file__).resolve().parent / "assets" / "logos"


def logo_asset_path(brand: str, kind: str) -> Path:
    """Return the PNG path for a known system logo and size kind."""
    if brand not in LOGO_BRANDS:
        raise ValueError("unknown logo brand")
    if kind not in LOGO_KINDS:
        raise ValueError("unknown logo kind")
    return logo_asset_dir() / f"{brand}-{kind}.png"
