"""Tests for the safe self-update logic. No network or real exe is used."""

from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from boot_manager.updater import (
    UpdateError,
    UpdateInfo,
    check_for_update,
    cleanup_old_version,
    download_update,
    fetch_version_info,
    install_update,
    is_newer,
    is_windows_exe,
    parse_version,
    replace_running_app,
)

RELEASE_URL = (
    "https://github.com/Yippi846/boot-manager/releases/download/v1.1.0/BootManager.exe"
)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def opener_for(data: bytes):
    def opener(url, timeout=None):
        return FakeResponse(data)

    return opener


def offline_opener(url, timeout=None):
    raise urllib.error.URLError("offline")


def make_exe(tag: bytes = b"new") -> bytes:
    data = bytearray(128)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = (64).to_bytes(4, "little")
    data[64:68] = b"PE\0\0"
    data[68:68 + len(tag)] = tag
    return bytes(data)


def version_json(
    version: str = "1.1.0",
    url: str = RELEASE_URL,
    sha256: str | None = None,
) -> bytes:
    if sha256 is None:
        sha256 = hashlib.sha256(make_exe()).hexdigest()
    return json.dumps(
        {"version": version, "url": url, "sha256": sha256}
    ).encode("utf-8")


class VersionTests(unittest.TestCase):
    def test_version_compare(self) -> None:
        self.assertEqual(parse_version("1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("v1.2"), (1, 2))
        self.assertTrue(is_newer("1.1.0", "1.0.0"))
        self.assertTrue(is_newer("1.0.10", "1.0.2"))
        self.assertTrue(is_newer("2.0", "1.9.9"))
        self.assertFalse(is_newer("1.0.0", "1.0.0"))
        self.assertFalse(is_newer("1.0", "1.0.0"))
        self.assertFalse(is_newer("1.0.0", "1.1.0"))
        for bad in ("", "1..2", "1.x", "abc", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_version(bad)  # type: ignore[arg-type]


class CheckTests(unittest.TestCase):
    def test_same_version_returns_no_update(self) -> None:
        info = check_for_update(
            current_version="1.1.0",
            opener=opener_for(version_json("1.1.0")),
        )
        self.assertIsNone(info)

    def test_newer_version_returns_update(self) -> None:
        info = check_for_update(
            current_version="1.0.0",
            opener=opener_for(version_json("1.1.0")),
        )
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info.version, "1.1.0")
        self.assertEqual(info.url, RELEASE_URL)
        self.assertEqual(len(info.sha256), 64)

    def test_offline_check_is_quiet(self) -> None:
        self.assertIsNone(
            check_for_update(current_version="1.0.0", opener=offline_opener)
        )
        self.assertIsNone(fetch_version_info(opener=offline_opener))

    def test_bad_version_file_is_quiet(self) -> None:
        for data in (
            b"{not json",
            b"[]",
            json.dumps({"version": "1.1.0", "url": "https://evil.example/x.exe", "sha256": "0" * 64}).encode(),
            json.dumps({"version": "1.1.0", "url": RELEASE_URL, "sha256": "bad"}).encode(),
            json.dumps({"version": "1.x", "url": RELEASE_URL, "sha256": "0" * 64}).encode(),
        ):
            with self.subTest(data=data[:40]):
                self.assertIsNone(
                    check_for_update(
                        current_version="1.0.0", opener=opener_for(data)
                    )
                )


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_real_exe_check(self) -> None:
        self.assertTrue(is_windows_exe(make_exe()))
        self.assertFalse(is_windows_exe(b"not an exe"))
        self.assertFalse(is_windows_exe(b"MZ" + b"\0" * 100))

    def test_good_download_is_verified(self) -> None:
        data = make_exe(b"good")
        info = UpdateInfo(
            version="1.1.0",
            url=RELEASE_URL,
            sha256=hashlib.sha256(data).hexdigest(),
        )
        path = download_update(
            info, temp_dir=self.root, opener=opener_for(data)
        )
        self.assertEqual(path.read_bytes(), data)

    def test_bad_hash_is_rejected(self) -> None:
        data = make_exe(b"bad hash")
        info = UpdateInfo(
            version="1.1.0",
            url=RELEASE_URL,
            sha256="0" * 64,
        )
        with self.assertRaises(UpdateError):
            download_update(info, temp_dir=self.root, opener=opener_for(data))
        self.assertFalse((self.root / "BootManager.exe").exists())

    def test_not_real_exe_is_rejected(self) -> None:
        data = b"this is not a Windows exe"
        info = UpdateInfo(
            version="1.1.0",
            url=RELEASE_URL,
            sha256=hashlib.sha256(data).hexdigest(),
        )
        with self.assertRaises(UpdateError):
            download_update(info, temp_dir=self.root, opener=opener_for(data))
        self.assertFalse((self.root / "BootManager.exe").exists())


class ReplaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.current = self.root / "BootManager.exe"
        self.current.write_bytes(make_exe(b"old"))
        self.other = self.root / "boot-settings.bcd"
        self.other.write_bytes(b"keep me")

    def test_replace_renames_old_and_installs_new(self) -> None:
        new_exe = self.root / "downloaded.exe"
        new_exe.write_bytes(make_exe(b"new"))
        old = replace_running_app(new_exe, current_exe=self.current)
        self.assertEqual(self.current.read_bytes(), make_exe(b"new"))
        self.assertEqual(old.read_bytes(), make_exe(b"old"))
        self.assertEqual(self.other.read_bytes(), b"keep me")
        self.assertTrue(cleanup_old_version(self.current))
        self.assertFalse(old.exists())
        self.assertFalse(cleanup_old_version(self.current))

    def test_install_update_cleans_temp_and_replaces(self) -> None:
        data = make_exe(b"installed")
        info = UpdateInfo(
            version="1.1.0",
            url=RELEASE_URL,
            sha256=hashlib.sha256(data).hexdigest(),
        )
        download_dir = self.root / "temp-download"
        with mock.patch(
            "boot_manager.updater.tempfile.mkdtemp",
            return_value=str(download_dir),
        ):
            old = install_update(
                info, current_exe=self.current, opener=opener_for(data)
            )
        self.assertEqual(self.current.read_bytes(), data)
        self.assertEqual(old.read_bytes(), make_exe(b"old"))
        self.assertFalse(download_dir.exists())
        self.assertEqual(self.other.read_bytes(), b"keep me")


if __name__ == "__main__":
    unittest.main()
