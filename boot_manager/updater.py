"""Safe self-update for the Windows app.

This module only reads a small version file, downloads a checked Windows app,
and replaces the running Boot Manager exe. It never touches boot settings,
backups, or ProgramData files.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__

VERSION_URL = (
    "https://raw.githubusercontent.com/Yippi846/boot-manager/main/version.json"
)
RELEASE_URL_PREFIX = "https://github.com/Yippi846/boot-manager/releases/"
CHECK_TIMEOUT = 4.0
DOWNLOAD_TIMEOUT = 30.0
MAX_VERSION_BYTES = 64 * 1024
MAX_EXE_BYTES = 200 * 1024 * 1024


class UpdateError(Exception):
    """A safe, plain message for a failed update."""


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    url: str
    sha256: str


def parse_version(value: str) -> tuple[int, ...]:
    if not isinstance(value, str):
        raise ValueError("version must be text")
    text = value.strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    parts = text.split(".")
    if not parts or any(not part.isdigit() for part in parts):
        raise ValueError("version must use numbers separated by dots")
    return tuple(int(part) for part in parts)


def is_newer(remote_version: str, current_version: str) -> bool:
    remote = parse_version(remote_version)
    current = parse_version(current_version)
    length = max(len(remote), len(current))
    remote = remote + (0,) * (length - len(remote))
    current = current + (0,) * (length - len(current))
    return remote > current


def _valid_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdefABCDEF" for char in value)
    )


def _valid_download_url(value: object) -> bool:
    return isinstance(value, str) and value.startswith(RELEASE_URL_PREFIX)


def fetch_version_info(
    url: str = VERSION_URL,
    timeout: float = CHECK_TIMEOUT,
    opener=urllib.request.urlopen,
) -> UpdateInfo | None:
    """Read version.json. Return None on any network or format problem."""
    try:
        with opener(url, timeout=timeout) as response:
            raw = response.read(MAX_VERSION_BYTES + 1)
        if len(raw) > MAX_VERSION_BYTES:
            return None
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            return None
        version = data.get("version")
        download_url = data.get("url")
        sha256 = data.get("sha256")
        if not isinstance(version, str):
            return None
        parse_version(version)
        if not _valid_download_url(download_url):
            return None
        if not _valid_sha256(sha256):
            return None
        return UpdateInfo(
            version=version.strip(),
            url=download_url,
            sha256=sha256.lower(),
        )
    except Exception:
        return None


def check_for_update(
    current_version: str = __version__,
    url: str = VERSION_URL,
    timeout: float = CHECK_TIMEOUT,
    opener=urllib.request.urlopen,
) -> UpdateInfo | None:
    """Return update details only when the remote version is newer."""
    info = fetch_version_info(url=url, timeout=timeout, opener=opener)
    if info is None:
        return None
    try:
        if is_newer(info.version, current_version):
            return info
    except ValueError:
        return None
    return None


def is_windows_exe(data: bytes) -> bool:
    """Check the MZ and PE marks of a real Windows exe."""
    if len(data) < 64 or data[:2] != b"MZ":
        return False
    offset = int.from_bytes(data[0x3C:0x40], "little")
    if offset < 0 or offset + 4 > len(data):
        return False
    return data[offset:offset + 4] == b"PE\0\0"


def _is_windows_exe_file(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            header = handle.read(64)
            if len(header) < 64 or header[:2] != b"MZ":
                return False
            offset = int.from_bytes(header[0x3C:0x40], "little")
            if offset < 0:
                return False
            handle.seek(offset)
            return handle.read(4) == b"PE\0\0"
    except OSError:
        return False


def download_update(
    info: UpdateInfo,
    temp_dir: Path | str | None = None,
    timeout: float = DOWNLOAD_TIMEOUT,
    opener=urllib.request.urlopen,
) -> Path:
    """Download the new exe to a temp folder and check its hash and PE marks."""
    if not _valid_download_url(info.url) or not _valid_sha256(info.sha256):
        raise UpdateError("The update information is not valid. Boot Manager was not changed.")
    created_folder = temp_dir is None
    folder = (
        Path(temp_dir)
        if temp_dir is not None
        else Path(tempfile.mkdtemp(prefix="BootManagerUpdate-"))
    )
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "BootManager.exe"
    digest = hashlib.sha256()
    size = 0
    try:
        with opener(info.url, timeout=timeout) as response:
            with target.open("wb") as handle:
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_EXE_BYTES:
                        raise UpdateError(
                            "The update file is too large. Boot Manager was not changed."
                        )
                    digest.update(chunk)
                    handle.write(chunk)
        if size == 0:
            raise UpdateError(
                "The update file was empty. Boot Manager was not changed."
            )
        if digest.hexdigest().lower() != info.sha256.lower():
            raise UpdateError(
                "The update file did not match its checksum. Boot Manager was not changed."
            )
        if not _is_windows_exe_file(target):
            raise UpdateError(
                "The update file is not a Windows app. Boot Manager was not changed."
            )
        return target
    except UpdateError:
        target.unlink(missing_ok=True)
        if created_folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        if created_folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError(
            "The update could not be downloaded. Boot Manager was not changed."
        ) from exc


def _current_exe_path(current_exe: Path | str | None = None) -> Path:
    if current_exe is not None:
        return Path(current_exe)
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    raise UpdateError("Updates only work in the built Boot Manager app.")


def replace_running_app(
    new_exe: Path | str,
    current_exe: Path | str | None = None,
) -> Path:
    """Rename the running exe to .old and put the checked new exe in its place."""
    current = _current_exe_path(current_exe)
    new_path = Path(new_exe)
    if not new_path.is_file():
        raise UpdateError("The update file is missing. Boot Manager was not changed.")
    if not _is_windows_exe_file(new_path):
        raise UpdateError(
            "The update file is not a Windows app. Boot Manager was not changed."
        )
    old = current.with_name(current.name + ".old")
    staged = current.with_name(current.name + ".new")
    try:
        old.unlink(missing_ok=True)
        staged.unlink(missing_ok=True)
    except OSError as exc:
        raise UpdateError(
            "The old update file could not be removed. Boot Manager was not changed."
        ) from exc
    try:
        shutil.copy2(new_path, staged)
    except OSError as exc:
        staged.unlink(missing_ok=True)
        raise UpdateError(
            "The update could not be prepared. Boot Manager was not changed."
        ) from exc
    try:
        os.replace(current, old)
    except OSError as exc:
        staged.unlink(missing_ok=True)
        raise UpdateError(
            "Boot Manager could not be replaced. Close other copies of Boot Manager and try again."
        ) from exc
    try:
        os.replace(staged, current)
    except OSError as exc:
        try:
            os.replace(old, current)
        except OSError:
            pass
        staged.unlink(missing_ok=True)
        raise UpdateError(
            "Boot Manager could not be replaced. The old app was kept."
        ) from exc
    return old


def cleanup_old_version(current_exe: Path | str | None = None) -> bool:
    """Delete the .old file left by a previous update. Ignore errors."""
    try:
        current = _current_exe_path(current_exe)
    except UpdateError:
        return False
    old = current.with_name(current.name + ".old")
    staged = current.with_name(current.name + ".new")
    removed = False
    for path in (old, staged):
        try:
            if path.exists():
                path.unlink()
                if path == old:
                    removed = True
        except OSError:
            pass
    return removed


def install_update(
    info: UpdateInfo,
    current_exe: Path | str | None = None,
    timeout: float = DOWNLOAD_TIMEOUT,
    opener=urllib.request.urlopen,
) -> Path:
    """Download, check, and replace the app. Temp files are always cleaned."""
    folder = Path(tempfile.mkdtemp(prefix="BootManagerUpdate-"))
    try:
        new_exe = download_update(
            info, temp_dir=folder, timeout=timeout, opener=opener
        )
        return replace_running_app(new_exe, current_exe=current_exe)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
