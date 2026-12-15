"""Tests for checks, backups, one-time next start, restore, and local names.

All Windows tools are replaced by a fake. No real boot setting is touched.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from boot_manager.actions import (
    ActionError,
    BootService,
    CommandResult,
    PURPOSE_ADD_CHOICE,
    PURPOSE_BOOT_CHANGE,
    PURPOSE_RESTORE,
    build_next_start_command,
)
from boot_manager.bcd import EntryFamily, EntrySource

FIXTURES = Path(__file__).parent / "fixtures"
OS_TEXT = (FIXTURES / "osloader_en.txt").read_text(encoding="utf-8")
FIRMWARE_TEXT = (FIXTURES / "firmware_en.txt").read_text(encoding="utf-8")

BCDB = "bcdedit.exe"
SHUTDOWN = "shutdown.exe"
WIN11 = "{11111111-1111-1111-1111-111111111111}"
WIN10 = "{22222222-2222-2222-2222-222222222222}"
UBUNTU = "{33333333-3333-3333-3333-333333333333}"
FEDORA = "{55555555-5555-5555-5555-555555555555}"
UNKNOWN = "{99999999-9999-9999-9999-999999999999}"


class FakePlatform:
    def __init__(self, admin: bool = True, firmware: str = "uefi") -> None:
        self.admin = admin
        self.firmware = firmware

    def is_admin(self) -> bool:
        return self.admin

    def firmware_kind(self) -> str:
        return self.firmware


class FakeRunner:
    def __init__(self, os_text: str = OS_TEXT, firmware_text: str = FIRMWARE_TEXT) -> None:
        self.os_text = os_text
        self.firmware_text = firmware_text
        self.calls: list[list[str]] = []
        self.fail_os = False
        self.fail_export = False
        self.fail_enum_all = False
        self.fail_store_verify = False
        self.fail_set = False
        self.hide_next = False
        self.fail_import = False
        self.fail_shutdown = False
        self.fw_next: str | None = None
        self.windows_next: str | None = None

    def _manager_text(self, manager: str, target: str | None) -> str:
        title = "Firmware Boot Manager" if manager == "{fwbootmgr}" else "Windows Boot Manager"
        # /v prints the fixed manager GUID, not the friendly name.
        identifier = (
            "{a5a30fa2-3d06-4e9f-b5f4-a01df9d1fcba}"
            if manager == "{fwbootmgr}"
            else "{9dea862c-5cdd-4e70-acc1-f32b344d4795}"
        )
        text = f"{title}\n{'-' * len(title)}\nidentifier              {identifier}\n"
        if target and not self.hide_next:
            text += f"bootsequence            {target}\n"
        return text

    def run(self, args) -> CommandResult:
        args = list(args)
        self.calls.append(args)
        if args[0] == BCDB:
            rest = args[1:]
            if rest == ["/enum", "osloader", "/v"]:
                if self.fail_os:
                    return CommandResult(1)
                return CommandResult(0, self.os_text)
            if rest == ["/enum", "firmware", "/v"]:
                return CommandResult(0, self.firmware_text)
            if rest == ["/enum", "all", "/v"]:
                if self.fail_enum_all:
                    return CommandResult(1)
                return CommandResult(0, self.os_text + "\n" + self.firmware_text)
            if rest and rest[0] == "/export":
                if self.fail_export:
                    return CommandResult(1)
                Path(rest[1]).write_bytes(b"FAKE-BCD-STORE")
                return CommandResult(0)
            if rest[:1] == ["/store"] and rest[2:] == ["/enum", "all", "/v"]:
                if self.fail_store_verify or not Path(rest[1]).is_file():
                    return CommandResult(1)
                return CommandResult(0, self.os_text)
            if rest[:1] == ["/bootsequence"] and len(rest) == 2:
                if self.fail_set:
                    return CommandResult(1)
                self.windows_next = rest[1]
                return CommandResult(0)
            if rest[:3] == ["/set", "{fwbootmgr}", "bootsequence"] and len(rest) == 4:
                if self.fail_set:
                    return CommandResult(1)
                self.fw_next = rest[3]
                return CommandResult(0)
            if rest == ["/enum", "{fwbootmgr}", "/v"]:
                return CommandResult(0, self._manager_text("{fwbootmgr}", self.fw_next))
            if rest == ["/enum", "{bootmgr}", "/v"]:
                return CommandResult(0, self._manager_text("{bootmgr}", self.windows_next))
            if rest[:1] == ["/import"] and len(rest) == 2:
                if self.fail_import:
                    return CommandResult(1)
                return CommandResult(0)
        if args[0] == SHUTDOWN:
            if self.fail_shutdown:
                return CommandResult(1)
            return CommandResult(0)
        return CommandResult(1, stderr="Unexpected command in test")

    def write_calls(self) -> list[list[str]]:
        result = []
        forbidden = ("/delete", "/default", "/displayorder", "/create", "/copy",
                     "/clean", "/deletevalue", "/addfirst", "/addlast")
        for call in self.calls:
            if call[0] == BCDB and any(token in call for token in forbidden):
                result.append(call)
            if call[0] == BCDB and call[1:2] == ["/set"]:
                # The only /set call allowed is the one-time firmware next start.
                allowed = [BCDB, "/set", "{fwbootmgr}", "bootsequence"]
                if call[:4] != allowed:
                    result.append(call)
        return result


class ServiceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backups = self.root / "Backups"
        self.custom_file = self.root / "custom_choices.json"
        self.runner = FakeRunner()

    def service(self, platform: FakePlatform | None = None) -> BootService:
        return BootService(
            runner=self.runner,
            platform=platform or FakePlatform(),
            backups_root=self.backups,
            custom_file=self.custom_file,
            bcdedit_path=BCDB,
            shutdown_path=SHUTDOWN,
            clock=lambda: datetime(2026, 12, 15, 14, 5, 0),
            pc_name="ROG",
        )

    def assert_no_forbidden_calls(self) -> None:
        self.assertEqual(self.runner.write_calls(), [])

    def index_of(self, predicate) -> int:
        for index, call in enumerate(self.runner.calls):
            if predicate(call):
                return index
        self.fail("Expected command was not run")


class ReadinessTests(ServiceTestCase):
    def test_not_admin_is_refused_before_any_boot_tool_runs(self) -> None:
        service = self.service(FakePlatform(admin=False, firmware="uefi"))
        readiness = service.readiness()
        self.assertFalse(readiness.ready)
        self.assertIn("administrator", readiness.title)
        self.assertIn("Run as administrator", readiness.message)
        self.assertIn("Nothing was changed", readiness.message)
        with self.assertRaises(ActionError):
            service.list_choices()
        with self.assertRaises(ActionError):
            service.set_next_boot(EntrySource.WINDOWS, WIN11)
        self.assertEqual(self.runner.calls, [])

    def test_older_start_method_is_refused_with_a_clear_reason(self) -> None:
        service = self.service(FakePlatform(admin=True, firmware="bios"))
        readiness = service.readiness()
        self.assertFalse(readiness.ready)
        self.assertIn("older start method", readiness.title)
        self.assertIn("UEFI", readiness.message)
        self.assertIn("Nothing was changed", readiness.message)
        with self.assertRaises(ActionError):
            service.set_next_boot(EntrySource.WINDOWS, WIN11)
        self.assertEqual(self.runner.calls, [])

    def test_unknown_firmware_check_is_refused(self) -> None:
        service = self.service(FakePlatform(admin=True, firmware="unknown"))
        readiness = service.readiness()
        self.assertFalse(readiness.ready)
        self.assertIn("could not check", readiness.title)

    def test_admin_on_uefi_is_ready(self) -> None:
        readiness = self.service().readiness()
        self.assertTrue(readiness.ready)


class ListingTests(ServiceTestCase):
    def test_list_has_windows_and_other_groups(self) -> None:
        service = self.service()
        targets = service.list_targets()
        self.assertEqual(
            [(entry.name, entry.family) for entry in targets],
            [
                ("Windows 11", EntryFamily.WINDOWS),
                ("Windows 10", EntryFamily.WINDOWS),
                ("Ubuntu", EntryFamily.LINUX),
                ("Fedora Linux", EntryFamily.LINUX),
                ("UEFI OS", EntryFamily.OTHER),
            ],
        )
        self.assert_no_forbidden_calls()

    def test_unreadable_list_fails_plainly(self) -> None:
        self.runner.fail_os = True
        with self.assertRaises(ActionError) as caught:
            self.service().list_choices()
        self.assertIn("could not read the start list", str(caught.exception))
        self.assertIn("Nothing was changed", str(caught.exception))


class SetNextBootTests(ServiceTestCase):
    def test_windows_next_start_backs_up_and_verifies_first(self) -> None:
        service = self.service()
        backup = service.set_next_boot(EntrySource.WINDOWS, WIN10)

        self.assertEqual(self.runner.windows_next, WIN10)
        export_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/export")
        store_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/store")
        set_index = self.index_of(lambda call: call[:2] == [BCDB, "/bootsequence"])
        verify_index = self.index_of(lambda call: call == [BCDB, "/enum", "{bootmgr}", "/v"])
        self.assertLess(export_index, set_index)
        self.assertLess(store_index, set_index)
        self.assertLess(set_index, verify_index)
        self.assertEqual(self.runner.calls[set_index], [BCDB, "/bootsequence", WIN10])

        self.assertTrue((backup.folder / "boot-settings.bcd").is_file())
        self.assertTrue((backup.folder / "all-entries.txt").is_file())
        self.assertTrue((backup.folder / "firmware-entries.txt").is_file())
        info = json.loads((backup.folder / "info.json").read_text(encoding="utf-8"))
        self.assertTrue(info["completed"])
        self.assertEqual(info["purpose"], PURPOSE_BOOT_CHANGE)
        self.assertEqual(info["pc_name"], "ROG")
        self.assertEqual(len(info["bcd_sha256"]), 64)
        self.assertEqual(service.latest_boot_backup(), backup)
        self.assert_no_forbidden_calls()

    def test_linux_uefi_next_start_uses_one_time_firmware_sequence(self) -> None:
        service = self.service()
        backup = service.set_next_boot(EntrySource.FIRMWARE, UBUNTU)

        self.assertEqual(self.runner.fw_next, UBUNTU)
        set_index = self.index_of(
            lambda call: call == [BCDB, "/set", "{fwbootmgr}", "bootsequence", UBUNTU]
        )
        export_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/export")
        verify_index = self.index_of(
            lambda call: call == [BCDB, "/enum", "{fwbootmgr}", "/v"]
        )
        self.assertLess(export_index, set_index)
        self.assertLess(set_index, verify_index)
        self.assertEqual(service.latest_boot_backup(), backup)
        self.assert_no_forbidden_calls()

    def test_export_failure_blocks_the_change(self) -> None:
        self.runner.fail_export = True
        with self.assertRaises(ActionError) as caught:
            self.service().set_next_boot(EntrySource.FIRMWARE, UBUNTU)
        self.assertIn("could not save your boot settings", str(caught.exception))
        self.assertIn("Nothing was changed", str(caught.exception))
        self.assertIsNone(self.runner.fw_next)
        self.assertIsNone(self.runner.windows_next)
        self.assertFalse(any(call[0] == SHUTDOWN for call in self.runner.calls))
        self.assertIsNone(self.service().latest_boot_backup())

    def test_extra_listing_failure_blocks_the_change(self) -> None:
        self.runner.fail_enum_all = True
        with self.assertRaises(ActionError):
            self.service().set_next_boot(EntrySource.WINDOWS, WIN10)
        self.assertIsNone(self.runner.windows_next)
        self.assertIsNone(self.service().latest_boot_backup())

    def test_failed_backup_check_blocks_the_change(self) -> None:
        self.runner.fail_store_verify = True
        with self.assertRaises(ActionError) as caught:
            self.service().set_next_boot(EntrySource.WINDOWS, WIN10)
        self.assertIn("Nothing was changed", str(caught.exception))
        self.assertIsNone(self.runner.windows_next)
        self.assertIsNone(self.service().latest_boot_backup())

    def test_set_failure_keeps_a_restorable_backup(self) -> None:
        self.runner.fail_set = True
        service = self.service()
        with self.assertRaises(ActionError) as caught:
            service.set_next_boot(EntrySource.WINDOWS, WIN10)
        self.assertIn("saved first", str(caught.exception))
        self.assertIsNotNone(service.latest_boot_backup())
        self.assert_no_forbidden_calls()

    def test_failed_read_back_keeps_a_restorable_backup(self) -> None:
        self.runner.hide_next = True
        service = self.service()
        with self.assertRaises(ActionError) as caught:
            service.set_next_boot(EntrySource.FIRMWARE, UBUNTU)
        self.assertIn("could not confirm", str(caught.exception))
        self.assertIsNotNone(service.latest_boot_backup())
        self.assert_no_forbidden_calls()

    def test_bad_or_missing_choice_is_refused_before_any_backup(self) -> None:
        service = self.service()
        with self.assertRaises(ActionError):
            service.set_next_boot(EntrySource.WINDOWS, UBUNTU + " /delete")
        self.assertEqual(self.runner.calls, [])
        with self.assertRaises(ActionError):
            service.set_next_boot(EntrySource.FIRMWARE, UNKNOWN)
        self.assertFalse(any(call[0] == BCDB and call[1] == "/export" for call in self.runner.calls))

    def test_restart_is_normal_only(self) -> None:
        self.service().restart_pc()
        self.assertEqual(self.runner.calls, [[SHUTDOWN, "/r", "/t", "0"]])
        self.assertNotIn("/f", self.runner.calls[0])

    def test_restart_failure_has_a_plain_message(self) -> None:
        self.runner.fail_shutdown = True
        with self.assertRaises(ActionError) as caught:
            self.service().restart_pc()
        self.assertIn("next start is set", str(caught.exception))
        self.assertIn("restart the PC yourself", str(caught.exception))

    def test_command_builder_uses_only_one_time_forms(self) -> None:
        self.assertEqual(
            build_next_start_command(BCDB, EntrySource.WINDOWS, WIN11),
            [BCDB, "/bootsequence", WIN11],
        )
        self.assertEqual(
            build_next_start_command(BCDB, EntrySource.FIRMWARE, UBUNTU),
            [BCDB, "/set", "{fwbootmgr}", "bootsequence", UBUNTU],
        )
        with self.assertRaises(ValueError):
            build_next_start_command(BCDB, EntrySource.WINDOWS, "{current}")


class RestoreTests(ServiceTestCase):
    def test_restore_saves_current_settings_then_imports_without_clean(self) -> None:
        service = self.service()
        original = service.set_next_boot(EntrySource.FIRMWARE, UBUNTU)
        self.runner.calls.clear()

        restored = service.restore_latest()
        self.assertEqual(restored, original)

        import_index = self.index_of(
            lambda call: call == [BCDB, "/import", str(original.folder / "boot-settings.bcd")]
        )
        verify_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/store")
        export_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/export")
        self.assertLess(verify_index, import_index)
        self.assertLess(export_index, import_index)
        self.assertEqual(self.runner.calls[import_index], [BCDB, "/import", str(original.folder / "boot-settings.bcd")])
        self.assertNotIn("/clean", self.runner.calls[import_index])
        self.assert_no_forbidden_calls()

        purposes = sorted(backup.purpose for backup in service.list_backups())
        self.assertEqual(purposes, [PURPOSE_BOOT_CHANGE, PURPOSE_RESTORE])
        self.assertEqual(service.latest_boot_backup(), original)
        self.assertFalse(any(call[0] == SHUTDOWN for call in self.runner.calls))

    def test_restore_does_nothing_when_safety_backup_fails(self) -> None:
        service = self.service()
        service.set_next_boot(EntrySource.WINDOWS, WIN10)
        self.runner.calls.clear()
        self.runner.fail_export = True
        with self.assertRaises(ActionError) as caught:
            service.restore_latest()
        self.assertIn("Nothing was changed", str(caught.exception))
        self.assertFalse(any(call[0] == BCDB and call[1] == "/import" for call in self.runner.calls))
        self.assert_no_forbidden_calls()

    def test_failed_import_keeps_the_safety_backup(self) -> None:
        service = self.service()
        service.set_next_boot(EntrySource.WINDOWS, WIN10)
        self.runner.calls.clear()
        self.runner.fail_import = True
        with self.assertRaises(ActionError) as caught:
            service.restore_latest()
        self.assertIn("saved first", str(caught.exception))
        self.assertTrue(any(call[0] == BCDB and call[1] == "/import" for call in self.runner.calls))
        purposes = sorted(backup.purpose for backup in service.list_backups())
        self.assertEqual(purposes, [PURPOSE_BOOT_CHANGE, PURPOSE_RESTORE])
        self.assert_no_forbidden_calls()

    def test_restore_without_a_backup_is_refused(self) -> None:
        with self.assertRaises(ActionError) as caught:
            self.service().restore_latest()
        self.assertIn("no saved boot settings", str(caught.exception).lower())
        self.assertEqual(self.runner.calls, [])

    def test_a_corrupt_backup_is_not_used(self) -> None:
        service = self.service()
        backup = service.set_next_boot(EntrySource.WINDOWS, WIN10)
        backup.bcd_path.write_bytes(b"TAMPERED")
        self.assertIsNone(service.latest_boot_backup())
        self.runner.calls.clear()
        with self.assertRaises(ActionError):
            service.restore_latest()
        self.assertEqual(self.runner.calls, [])


class AddCustomChoiceTests(ServiceTestCase):
    def test_add_own_name_backs_up_first_and_never_touches_boot_entries(self) -> None:
        service = self.service()
        created = service.add_custom_choice("Ani's Linux", EntrySource.FIRMWARE, UBUNTU)

        self.assertEqual(created.name, "Ani's Linux")
        self.assertEqual(created.original_name, "Ubuntu")
        self.assertTrue(created.custom)
        self.assertEqual(created.family, EntryFamily.LINUX)
        self.assertEqual(self.runner.fw_next, None)
        self.assertEqual(self.runner.windows_next, None)
        self.assert_no_forbidden_calls()
        self.assertTrue(self.custom_file.is_file())
        export_index = self.index_of(lambda call: call[0] == BCDB and call[1] == "/export")
        self.assertLess(export_index, len(self.runner.calls))

        backups = service.list_backups()
        self.assertEqual([backup.purpose for backup in backups], [PURPOSE_ADD_CHOICE])
        self.assertIsNone(service.latest_boot_backup())

        choices = service.list_choices()
        ubuntu = next(choice for choice in choices if choice.target_id == UBUNTU)
        self.assertEqual(ubuntu.name, "Ani's Linux")
        self.assertTrue(ubuntu.custom)
        self.assertEqual(ubuntu.target_source, EntrySource.FIRMWARE)
        self.assertEqual(sum(1 for choice in choices if choice.target_id == UBUNTU), 1)

    def test_a_name_can_be_replaced_for_the_same_entry(self) -> None:
        service = self.service()
        service.add_custom_choice("First name", EntrySource.FIRMWARE, UBUNTU)
        service.add_custom_choice("Second name", EntrySource.FIRMWARE, UBUNTU)
        choices = service.list_choices()
        ubuntu = next(choice for choice in choices if choice.target_id == UBUNTU)
        self.assertEqual(ubuntu.name, "Second name")
        self.assertEqual(sum(1 for choice in choices if choice.target_id == UBUNTU), 1)
        data = json.loads(self.custom_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data["choices"]), 1)

    def test_backup_failure_means_no_name_is_saved(self) -> None:
        self.runner.fail_export = True
        with self.assertRaises(ActionError):
            self.service().add_custom_choice("Ani's Linux", EntrySource.FIRMWARE, UBUNTU)
        self.assertFalse(self.custom_file.exists())
        self.assert_no_forbidden_calls()

    def test_invalid_names_and_unknown_entries_add_nothing(self) -> None:
        service = self.service()
        for bad_name in ("", "   ", "x" * 41, "bad\nname", "bad\tname"):
            with self.subTest(bad_name=bad_name):
                with self.assertRaises(ActionError):
                    service.add_custom_choice(bad_name, EntrySource.FIRMWARE, UBUNTU)
        self.assertEqual(self.runner.calls, [])

        with self.assertRaises(ActionError):
            service.add_custom_choice("Gone", EntrySource.FIRMWARE, UNKNOWN)
        with self.assertRaises(ActionError):
            service.add_custom_choice("Bad id", EntrySource.FIRMWARE, UBUNTU + " /delete")
        self.assertFalse(any(call[0] == BCDB and call[1] == "/export" for call in self.runner.calls))
        self.assertFalse(any(call[0] == BCDB and call[1] == "/set" for call in self.runner.calls))
        self.assert_no_forbidden_calls()
        self.assertFalse(self.custom_file.exists())

    def test_bad_saved_file_is_ignored_and_names_still_work(self) -> None:
        self.custom_file.write_text("{not json", encoding="utf-8")
        service = self.service()
        self.assertEqual(len(service.list_choices()), 5)
        service.add_custom_choice("Work Windows", EntrySource.WINDOWS, WIN10)
        windows10 = next(choice for choice in service.list_choices() if choice.target_id == WIN10)
        self.assertEqual(windows10.name, "Work Windows")
        self.assertEqual(windows10.family, EntryFamily.WINDOWS)

    def test_name_for_missing_entry_is_not_shown(self) -> None:
        self.custom_file.write_text(
            json.dumps(
                {
                    "choices": [
                        {"name": "Old Linux", "target_source": "firmware", "target_id": UNKNOWN},
                        {"name": "My Windows", "target_source": "windows", "target_id": WIN11},
                    ]
                }
            ),
            encoding="utf-8",
        )
        choices = self.service().list_choices()
        names = [choice.name for choice in choices]
        self.assertNotIn("Old Linux", names)
        self.assertIn("My Windows", names)


if __name__ == "__main__":
    unittest.main()
