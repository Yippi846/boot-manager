"""Safe Windows actions: checks, backups, next start, restore, and local names.

Only one-time next-start values are written. This module never deletes an entry
and never changes the default or the normal boot order. Every write goes through
a full backup first.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import socket
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol, Sequence

from . import __version__
from .bcd import (
    BootChoice,
    BootDataError,
    BootEntry,
    BootList,
    EntrySource,
    build_boot_list,
    choice_key,
    is_valid_entry_id,
    make_choices,
    read_bootsequence,
)

PURPOSE_BOOT_CHANGE = "before-boot-change"
PURPOSE_RESTORE = "before-restore"
PURPOSE_ADD_CHOICE = "before-add-choice"

BACKUP_FOLDER_NAME = "boot-settings.bcd"
BACKUP_INFO_NAME = "info.json"


class ActionError(Exception):
    """An error with a message that is safe and clear to show to Ani."""


@dataclass(frozen=True)
class Readiness:
    ready: bool
    title: str = ""
    message: str = ""


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CommandRunner(Protocol):
    def run(self, args: Sequence[str]) -> CommandResult:
        ...


class WindowsPlatform:
    """Real Windows checks. Tests use a small fake instead."""

    def is_admin(self) -> bool:
        try:
            if os.name == "nt":
                return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            pass
        return False

    def firmware_kind(self) -> str:
        """Return "uefi", "bios", or "unknown"."""
        if os.name != "nt":
            return "unknown"
        try:
            value = ctypes.c_uint(0)
            ok = ctypes.windll.kernel32.GetFirmwareType(ctypes.byref(value))
            if not ok:
                return "unknown"
            if value.value == 2:
                return "uefi"
            if value.value == 1:
                return "bios"
        except Exception:
            pass
        return "unknown"


def get_readiness(platform: object) -> Readiness:
    """Check administrator rights first, then the start method."""
    try:
        is_admin = bool(platform.is_admin())  # type: ignore[attr-defined]
    except Exception:
        is_admin = False

    if not is_admin:
        return Readiness(
            ready=False,
            title="Boot Manager needs administrator rights",
            message=(
                "Close Boot Manager. Right-click the Boot Manager icon, then "
                'choose "Run as administrator". Nothing was changed.'
            ),
        )

    try:
        firmware = str(platform.firmware_kind())  # type: ignore[attr-defined]
    except Exception:
        firmware = "unknown"

    if firmware == "uefi":
        return Readiness(ready=True)

    if firmware == "bios":
        return Readiness(
            ready=False,
            title="This PC uses the older start method",
            message=(
                "Boot Manager works only on PCs that start with UEFI, the newer "
                "start method. This PC starts in the older way. Nothing was "
                "changed. Close Boot Manager."
            ),
        )

    return Readiness(
        ready=False,
        title="Boot Manager could not check how this PC starts",
        message="Nothing was changed. Close Boot Manager and try again.",
    )


def _decode(data: bytes | str) -> str:
    if isinstance(data, str):
        return data
    for encoding in ("oem", "utf-8", "mbcs", "cp1252"):
        try:
            return data.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", errors="replace")


class SubprocessRunner:
    """Run a Windows tool directly, with a fixed argument list and no shell."""

    def run(self, args: Sequence[str]) -> CommandResult:
        kwargs: dict[str, object] = {}
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if creation_flags:
            kwargs["creationflags"] = creation_flags
        try:
            completed = subprocess.run(
                list(args),
                shell=False,
                check=False,
                capture_output=True,
                timeout=30,
                **kwargs,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ActionError(
                "Boot Manager could not start a Windows tool. Nothing was changed."
            ) from exc
        return CommandResult(
            returncode=completed.returncode,
            stdout=_decode(completed.stdout),
            stderr=_decode(completed.stderr),
        )


def _windows_tool(name: str) -> str:
    root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    return str(Path(root) / "System32" / name)


@dataclass(frozen=True)
class BackupInfo:
    folder: Path
    created_at: datetime
    purpose: str

    @property
    def bcd_path(self) -> Path:
        return self.folder / BACKUP_FOLDER_NAME


@dataclass(frozen=True)
class CustomChoice:
    name: str
    target_source: EntrySource
    target_id: str


def build_next_start_command(
    bcdedit_path: str,
    source: EntrySource | str,
    target_id: str,
) -> list[str]:
    """Build the only two write commands the app may use. Both are one-time."""
    if not is_valid_entry_id(target_id):
        raise ValueError("An unexpected entry ID was supplied.")
    resolved = source if isinstance(source, EntrySource) else EntrySource(source)
    if resolved is EntrySource.WINDOWS:
        return [bcdedit_path, "/bootsequence", target_id]
    if resolved is EntrySource.FIRMWARE:
        return [bcdedit_path, "/set", "{fwbootmgr}", "bootsequence", target_id]
    raise ValueError("An unknown start source was supplied.")


def validate_custom_name(name: str) -> str:
    if not isinstance(name, str):
        raise ActionError("Type a name for your start choice. Nothing was added.")
    cleaned = name.strip()
    if not cleaned:
        raise ActionError("Type a name for your start choice. Nothing was added.")
    if len(cleaned) > 40:
        raise ActionError("Keep the name to 40 letters or fewer. Nothing was added.")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise ActionError("Use plain text for the name. Nothing was added.")
    return cleaned


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BootService:
    def __init__(
        self,
        runner: CommandRunner | None = None,
        platform: object | None = None,
        *,
        backups_root: Path | str | None = None,
        custom_file: Path | str | None = None,
        bcdedit_path: str | None = None,
        shutdown_path: str | None = None,
        clock: Callable[[], datetime] | None = None,
        pc_name: str | None = None,
    ) -> None:
        self.runner: CommandRunner = runner or SubprocessRunner()
        self.platform = platform or WindowsPlatform()

        if backups_root is None:
            program_data = Path(os.environ.get("ProgramData", r"C:\ProgramData"))
            backups_root = program_data / "BootManager" / "Backups"
        self.backups_root = Path(backups_root)

        if custom_file is None:
            custom_file = self.backups_root.parent / "custom_choices.json"
        self.custom_file = Path(custom_file)

        self.bcdedit = bcdedit_path or _windows_tool("bcdedit.exe")
        self.shutdown = shutdown_path or _windows_tool("shutdown.exe")
        self.clock = clock or datetime.now
        if pc_name is not None:
            self.pc_name = pc_name
        else:
            try:
                self.pc_name = socket.gethostname()
            except OSError:
                self.pc_name = "This PC"

    # ------------------------------------------------------------------
    # Checks and reading
    # ------------------------------------------------------------------
    def readiness(self) -> Readiness:
        return get_readiness(self.platform)

    def _require_ready(self) -> None:
        readiness = self.readiness()
        if not readiness.ready:
            raise ActionError(readiness.message)

    def _run_checked(self, args: Sequence[str], message: str) -> str:
        result = self.runner.run(list(args))
        if result.returncode != 0:
            raise ActionError(message)
        return result.stdout

    def _read_boot_list_raw(self) -> BootList:
        message = "Boot Manager could not read the start list. Nothing was changed."
        os_text = self._run_checked(
            [self.bcdedit, "/enum", "osloader", "/v"], message
        )
        firmware_text = self._run_checked(
            [self.bcdedit, "/enum", "firmware", "/v"], message
        )
        try:
            return build_boot_list(os_text, firmware_text)
        except BootDataError as exc:
            raise ActionError(
                "Boot Manager could not read the start list on this PC. "
                "Nothing was changed."
            ) from exc

    def read_boot_list(self) -> BootList:
        self._require_ready()
        return self._read_boot_list_raw()

    def list_targets(self) -> list[BootEntry]:
        """The real start entries, without local names."""
        return list(self.read_boot_list().all())

    def list_choices(self) -> list[BootChoice]:
        """The rows to show, with local names for entries that have them."""
        boot_list = self.read_boot_list()
        labels = {
            choice_key(choice.target_source, choice.target_id): choice.name
            for choice in self._load_custom_choices()
        }
        return make_choices(boot_list.all(), labels)

    # ------------------------------------------------------------------
    # Local custom names (never sent to bcdedit)
    # ------------------------------------------------------------------
    def _load_custom_choices(self) -> list[CustomChoice]:
        try:
            if not self.custom_file.is_file():
                return []
            data = json.loads(self.custom_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, dict) or not isinstance(data.get("choices"), list):
            return []
        choices: list[CustomChoice] = []
        for item in data["choices"]:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            source = item.get("target_source")
            target_id = item.get("target_id")
            if not isinstance(name, str) or not isinstance(source, str):
                continue
            if not isinstance(target_id, str) or not is_valid_entry_id(target_id):
                continue
            try:
                resolved_source = EntrySource(source)
            except ValueError:
                continue
            try:
                clean_name = validate_custom_name(name)
            except ActionError:
                continue
            choices.append(CustomChoice(clean_name, resolved_source, target_id))
        return choices

    def _save_custom_choices(self, choices: Sequence[CustomChoice]) -> None:
        payload = {
            "choices": [
                {
                    "name": choice.name,
                    "target_source": choice.target_source.value,
                    "target_id": choice.target_id,
                }
                for choice in choices
            ]
        }
        temp_path = self.custom_file.with_name(self.custom_file.name + ".tmp")
        try:
            self.custom_file.parent.mkdir(parents=True, exist_ok=True)
            temp_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            os.replace(temp_path, self.custom_file)
        except OSError as exc:
            raise ActionError(
                "Boot Manager could not save your name. Your boot settings were not changed."
            ) from exc

    def _find_target(
        self,
        boot_list: BootList,
        source: EntrySource,
        target_id: str,
    ) -> BootEntry | None:
        wanted = target_id.lower()
        for entry in boot_list.all():
            if entry.source is source and entry.id.lower() == wanted:
                return entry
        return None

    @staticmethod
    def _coerce_source(value: EntrySource | str) -> EntrySource:
        try:
            return value if isinstance(value, EntrySource) else EntrySource(value)
        except ValueError as exc:
            raise ActionError(
                "That start choice has an unexpected format. Nothing was changed."
            ) from exc

    def add_custom_choice(
        self,
        name: str,
        target_source: EntrySource | str,
        target_id: str,
    ) -> BootChoice:
        """Give an existing start entry a local name.

        This does not create, copy, or change a boot entry. It still saves a full
        backup first, because every change made through the app uses that gate.
        """
        self._require_ready()
        clean_name = validate_custom_name(name)
        source = self._coerce_source(target_source)
        if not is_valid_entry_id(target_id):
            raise ActionError(
                "That start choice has an unexpected format. Nothing was added."
            )
        boot_list = self._read_boot_list_raw()
        target = self._find_target(boot_list, source, target_id)
        if target is None:
            raise ActionError(
                "That start choice is no longer in the list. Nothing was added."
            )

        self._create_backup(PURPOSE_ADD_CHOICE)

        choices = [
            choice
            for choice in self._load_custom_choices()
            if not (
                choice.target_source is source
                and choice.target_id.lower() == target.id.lower()
            )
        ]
        choices.append(CustomChoice(clean_name, source, target.id))
        self._save_custom_choices(choices)
        return BootChoice(
            target_id=target.id,
            target_source=target.source,
            name=clean_name,
            original_name=target.name,
            family=target.family,
            custom=True,
        )

    # ------------------------------------------------------------------
    # Backups
    # ------------------------------------------------------------------
    def _new_backup_folder(self, created: datetime) -> Path:
        try:
            self.backups_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ActionError(
                "Boot Manager could not make the backup folder. Nothing was changed."
            ) from exc

        base = created.strftime("%Y%m%d-%H%M%S")
        for index in range(1000):
            name = base if index == 0 else f"{base}-{index:02d}"
            folder = self.backups_root / name
            try:
                folder.mkdir(exist_ok=False)
                return folder
            except FileExistsError:
                continue
            except OSError as exc:
                raise ActionError(
                    "Boot Manager could not make the backup folder. Nothing was changed."
                ) from exc
        raise ActionError(
            "Boot Manager could not make a new backup folder. Nothing was changed."
        )

    def _create_backup(self, purpose: str) -> BackupInfo:
        save_error = "Boot Manager could not save your boot settings. Nothing was changed."
        created = self.clock()
        folder = self._new_backup_folder(created)
        bcd_path = folder / BACKUP_FOLDER_NAME

        try:
            export = self.runner.run(
                [self.bcdedit, "/export", str(bcd_path)]
            )
        except ActionError as exc:
            raise ActionError(save_error) from exc
        if export.returncode != 0:
            raise ActionError(save_error)
        try:
            if not bcd_path.is_file() or bcd_path.stat().st_size == 0:
                raise ActionError(save_error)
        except OSError as exc:
            raise ActionError(save_error) from exc

        try:
            all_text = self._run_checked(
                [self.bcdedit, "/enum", "all", "/v"], save_error
            )
            firmware_text = self._run_checked(
                [self.bcdedit, "/enum", "firmware", "/v"], save_error
            )
        except ActionError as exc:
            raise ActionError(save_error) from exc

        try:
            (folder / "all-entries.txt").write_text(all_text, encoding="utf-8")
            (folder / "firmware-entries.txt").write_text(
                firmware_text, encoding="utf-8"
            )
        except OSError as exc:
            raise ActionError(save_error) from exc

        try:
            verify = self.runner.run(
                [self.bcdedit, "/store", str(bcd_path), "/enum", "all", "/v"]
            )
        except ActionError as exc:
            raise ActionError(
                "Boot Manager could not check the new backup. Nothing was changed."
            ) from exc
        if verify.returncode != 0 or not verify.stdout.strip():
            raise ActionError(
                "Boot Manager could not check the new backup. Nothing was changed."
            )

        try:
            checksum = _hash_file(bcd_path)
        except OSError as exc:
            raise ActionError(save_error) from exc

        info = {
            "completed": True,
            "purpose": purpose,
            "created_at": created.isoformat(),
            "pc_name": self.pc_name,
            "app_version": __version__,
            "bcd_sha256": checksum,
        }
        try:
            (folder / BACKUP_INFO_NAME).write_text(
                json.dumps(info, indent=2) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            raise ActionError(save_error) from exc

        return BackupInfo(folder=folder, created_at=created, purpose=purpose)

    def _load_backup(self, folder: Path) -> BackupInfo | None:
        info_path = folder / BACKUP_INFO_NAME
        bcd_path = folder / BACKUP_FOLDER_NAME
        try:
            if not info_path.is_file() or not bcd_path.is_file():
                return None
            if bcd_path.stat().st_size == 0:
                return None
            data = json.loads(info_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("completed") is not True:
                return None
            purpose = data.get("purpose")
            created_raw = data.get("created_at")
            checksum = data.get("bcd_sha256")
            if not all(isinstance(value, str) for value in (purpose, created_raw, checksum)):
                return None
            created = datetime.fromisoformat(created_raw)
            if _hash_file(bcd_path) != checksum:
                return None
        except (OSError, ValueError, TypeError):
            return None
        return BackupInfo(folder=folder, created_at=created, purpose=purpose)

    def list_backups(self) -> list[BackupInfo]:
        try:
            if not self.backups_root.is_dir():
                return []
            folders = sorted(self.backups_root.iterdir(), key=lambda item: item.name)
        except OSError:
            return []
        backups: list[BackupInfo] = []
        for folder in folders:
            if folder.is_dir():
                info = self._load_backup(folder)
                if info is not None:
                    backups.append(info)
        return backups

    def latest_boot_backup(self) -> BackupInfo | None:
        """The newest complete backup made before a boot setting change."""
        candidates = [
            backup
            for backup in self.list_backups()
            if backup.purpose == PURPOSE_BOOT_CHANGE
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda backup: (backup.created_at, backup.folder.name))

    def _verify_backup_store(self, backup: BackupInfo) -> None:
        message = "The saved boot settings could not be checked. Nothing was changed."
        try:
            result = self.runner.run(
                [
                    self.bcdedit,
                    "/store",
                    str(backup.bcd_path),
                    "/enum",
                    "all",
                    "/v",
                ]
            )
        except ActionError as exc:
            raise ActionError(message) from exc
        if result.returncode != 0 or not result.stdout.strip():
            raise ActionError(message)

    # ------------------------------------------------------------------
    # One-time next start, restart, and restore
    # ------------------------------------------------------------------
    def _verify_next_start(self, source: EntrySource, target_id: str) -> None:
        manager = "{fwbootmgr}" if source is EntrySource.FIRMWARE else "{bootmgr}"
        error = (
            "Boot Manager could not confirm that the next start was set. "
            "It saved your boot settings first. Use Restore saved boot settings, "
            "then try again."
        )
        try:
            result = self.runner.run([self.bcdedit, "/enum", manager, "/v"])
        except ActionError as exc:
            raise ActionError(error) from exc
        if result.returncode != 0:
            raise ActionError(error)
        try:
            sequence = read_bootsequence(result.stdout, manager)
        except BootDataError as exc:
            raise ActionError(error) from exc
        if not sequence or sequence[0].lower() != target_id.lower():
            raise ActionError(error)

    def set_next_boot(
        self,
        target_source: EntrySource | str,
        target_id: str,
    ) -> BackupInfo:
        """Back up, set one-time next start, verify it, and return the backup."""
        self._require_ready()
        source = self._coerce_source(target_source)
        if not is_valid_entry_id(target_id):
            raise ActionError(
                "That start choice has an unexpected format. Nothing was changed."
            )

        boot_list = self._read_boot_list_raw()
        target = self._find_target(boot_list, source, target_id)
        if target is None:
            raise ActionError(
                "That start choice is no longer in the list. Nothing was changed."
            )

        backup = self._create_backup(PURPOSE_BOOT_CHANGE)

        command = build_next_start_command(self.bcdedit, source, target.id)
        try:
            result = self.runner.run(command)
        except ActionError as exc:
            raise ActionError(
                "Boot Manager could not set the next start. Your boot settings "
                "were saved first. Use Restore saved boot settings, then try again."
            ) from exc
        if result.returncode != 0:
            raise ActionError(
                "Boot Manager could not set the next start. Your boot settings "
                "were saved first. Use Restore saved boot settings, then try again."
            )

        self._verify_next_start(source, target.id)
        return backup

    def restart_pc(self) -> None:
        """Ask Windows to restart normally. Open apps are not forced closed."""
        self._require_ready()
        try:
            result = self.runner.run([self.shutdown, "/r", "/t", "0"])
        except ActionError as exc:
            raise ActionError(
                "The next start is set, but Windows did not restart. Save your "
                "work, then restart the PC yourself."
            ) from exc
        if result.returncode != 0:
            raise ActionError(
                "The next start is set, but Windows did not restart. Save your "
                "work, then restart the PC yourself."
            )

    def restore_latest(self) -> BackupInfo:
        """Save current settings, then import the newest pre-change backup."""
        self._require_ready()
        backup = self.latest_boot_backup()
        if backup is None:
            raise ActionError(
                "There are no saved boot settings to restore. Nothing was changed."
            )

        self._verify_backup_store(backup)
        self._create_backup(PURPOSE_RESTORE)

        try:
            result = self.runner.run(
                [self.bcdedit, "/import", str(backup.bcd_path)]
            )
        except ActionError as exc:
            raise ActionError(
                "Boot Manager could not restore the saved settings. Your current "
                "settings were saved first. Nothing was changed."
            ) from exc
        if result.returncode != 0:
            raise ActionError(
                "Boot Manager could not restore the saved settings. Your current "
                "settings were saved first. Nothing was changed."
            )
        return backup
