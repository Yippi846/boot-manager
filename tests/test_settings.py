"""Tests for the window style setting."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boot_manager.settings import (
    DEFAULT_STYLE,
    STYLE_CLASSIC,
    STYLE_GLASS,
    STYLE_LABELS,
    SettingsStore,
    default_settings_path,
    load_style,
    normalize_style,
    save_style,
    style_label,
)


class StyleSettingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "settings.json"
        self.store = SettingsStore(self.path)

    def test_missing_settings_file_means_windows_classic(self) -> None:
        self.assertFalse(self.path.exists())
        self.assertEqual(DEFAULT_STYLE, STYLE_CLASSIC)
        self.assertEqual(self.store.load_style(), STYLE_CLASSIC)
        self.assertEqual(STYLE_LABELS[STYLE_CLASSIC], "Windows Classic")
        self.assertEqual(style_label(STYLE_CLASSIC), "Windows Classic")

    def test_style_can_be_saved_and_loaded(self) -> None:
        self.store.save_style(STYLE_GLASS)
        self.assertEqual(self.store.load_style(), STYLE_GLASS)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["style"], "glass")

        self.store.save_style(STYLE_CLASSIC)
        self.assertEqual(self.store.load_style(), STYLE_CLASSIC)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["style"], "classic")

    def test_both_styles_have_names(self) -> None:
        self.assertEqual(STYLE_LABELS[STYLE_CLASSIC], "Windows Classic")
        self.assertEqual(STYLE_LABELS[STYLE_GLASS], "Glass Pill")
        self.assertEqual(style_label(STYLE_GLASS), "Glass Pill")

    def test_unknown_value_falls_back_to_windows_classic(self) -> None:
        self.assertEqual(normalize_style("neon"), STYLE_CLASSIC)
        self.assertEqual(normalize_style("Windows Classic"), STYLE_CLASSIC)
        for bad in ("neon", "", "CLASSIC", 3, None, ["glass"], {"style": "glass"}):
            with self.subTest(bad=bad):
                self.path.write_text(json.dumps({"style": bad}), encoding="utf-8")
                self.assertEqual(self.store.load_style(), STYLE_CLASSIC)

    def test_bad_settings_file_falls_back_to_windows_classic(self) -> None:
        for text in ("{not json", "[]", '"glass"', "null", ""):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                self.assertEqual(load_style(self.path), STYLE_CLASSIC)

    def test_unknown_style_is_not_saved(self) -> None:
        with self.assertRaises(ValueError):
            save_style("neon", self.path)
        self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            self.store.save_style("Windows Classic")
        self.assertFalse(self.path.exists())

    def test_saving_keeps_other_settings(self) -> None:
        self.path.write_text(json.dumps({"last_choice": "Ubuntu"}), encoding="utf-8")
        self.store.save_style(STYLE_GLASS)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"last_choice": "Ubuntu", "style": "glass"})

    def test_default_settings_path_is_user_settings_not_programdata(self) -> None:
        appdata = self.root / "AppData" / "Roaming"
        with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}, clear=False):
            path = default_settings_path()
            self.assertEqual(path, appdata / "BootManager" / "settings.json")
            self.assertNotIn("ProgramData", str(path))
            self.assertNotIn("Backups", str(path))
            self.assertEqual(SettingsStore().path, path)


if __name__ == "__main__":
    unittest.main()
