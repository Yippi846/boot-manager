"""Tests for the bundled system logo PNGs."""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boot_manager.logos import LOGO_BRANDS, logo_asset_dir, logo_asset_path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != PNG_SIGNATURE:
        raise AssertionError(f"{path} is not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class LogoAssetTests(unittest.TestCase):
    def test_all_logo_pngs_exist_with_expected_size(self) -> None:
        for brand in LOGO_BRANDS:
            with self.subTest(brand=brand):
                bg = logo_asset_path(brand, "bg")
                mark = logo_asset_path(brand, "mark")
                self.assertTrue(bg.is_file(), bg)
                self.assertTrue(mark.is_file(), mark)
                self.assertEqual(png_size(bg), (84, 84))
                self.assertEqual(png_size(mark), (18, 18))

    def test_logo_path_uses_pyinstaller_bundle_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.object(sys, "_MEIPASS", temp, create=True):
                path = logo_asset_path("ubuntu", "bg")
        self.assertEqual(
            path,
            Path(temp) / "boot_manager" / "assets" / "logos" / "ubuntu-bg.png",
        )

    def test_unknown_logo_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            logo_asset_path("unknown", "bg")
        with self.assertRaises(ValueError):
            logo_asset_path("ubuntu", "large")
        self.assertTrue(logo_asset_dir().is_dir())


if __name__ == "__main__":
    unittest.main()
