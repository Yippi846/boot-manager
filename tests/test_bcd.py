"""Tests for reading and classifying sample bcdedit output."""

from __future__ import annotations

import unittest
from pathlib import Path

from boot_manager.bcd import (
    BOOTMGR_GUID_LOWER,
    FWBOOTMGR_GUID_LOWER,
    BootDataError,
    EntryFamily,
    EntrySource,
    build_boot_list,
    choice_key,
    is_valid_entry_id,
    looks_like_linux,
    make_choices,
    parse_firmware,
    parse_os_loader,
    read_bootsequence,
)

FIXTURES = Path(__file__).parent / "fixtures"
OS_TEXT = (FIXTURES / "osloader_en.txt").read_text(encoding="utf-8")
FIRMWARE_TEXT = (FIXTURES / "firmware_en.txt").read_text(encoding="utf-8")

WIN11 = "{11111111-1111-1111-1111-111111111111}"
WIN10 = "{22222222-2222-2222-2222-222222222222}"
UBUNTU = "{33333333-3333-3333-3333-333333333333}"
WIN_FW = "{44444444-4444-4444-4444-444444444444}"
FEDORA = "{55555555-5555-5555-5555-555555555555}"
PXE = "{66666666-6666-6666-6666-666666666666}"
UEFI_OS = "{77777777-7777-7777-7777-777777777777}"
DIAG = "{88888888-8888-8888-8888-888888888888}"


class EntryIdTests(unittest.TestCase):
    def test_accepts_a_full_guid_in_braces(self) -> None:
        self.assertTrue(is_valid_entry_id(UBUNTU))
        self.assertTrue(is_valid_entry_id(UBUNTU.upper()))

    def test_rejects_names_and_extra_text(self) -> None:
        for bad in ("{current}", "{bootmgr}", "33333333-3333-3333-3333-333333333333",
                    UBUNTU + " /delete", " " + UBUNTU, UBUNTU[:-1], "", None):
            with self.subTest(bad=bad):
                self.assertFalse(is_valid_entry_id(bad))


class OsLoaderTests(unittest.TestCase):
    def test_reads_windows_entries(self) -> None:
        entries = parse_os_loader(OS_TEXT)
        self.assertEqual([entry.name for entry in entries], ["Windows 11", "Windows 10"])
        self.assertEqual(entries[0].id, WIN11)
        self.assertEqual(entries[1].id, WIN10)
        self.assertTrue(all(entry.source is EntrySource.WINDOWS for entry in entries))
        self.assertTrue(all(entry.family is EntryFamily.WINDOWS for entry in entries))

    def test_missing_description_gets_a_plain_fallback(self) -> None:
        text = "Windows Boot Loader\n-------------------\nidentifier              " + WIN11 + "\n"
        entries = parse_os_loader(text)
        self.assertEqual(entries[0].name, "Windows")

    def test_duplicate_entries_are_kept_once(self) -> None:
        entries = parse_os_loader(OS_TEXT + "\n" + OS_TEXT)
        self.assertEqual(len(entries), 2)

    def test_wrong_format_fails_closed(self) -> None:
        for bad in ("", "Not a boot list at all", "Windows Boot Loader\n---\nno fields\n",
                    "識別子                  {11111111-1111-1111-1111-111111111111}\n"):
            with self.subTest(bad=bad[:30]):
                with self.assertRaises(BootDataError):
                    parse_os_loader(bad)

    def test_only_aliases_are_not_enough(self) -> None:
        text = (
            "Windows Boot Manager\n--------------------\n"
            "identifier              {bootmgr}\n"
            "description             Windows Boot Manager\n"
        )
        with self.assertRaises(BootDataError):
            parse_os_loader(text)


class FirmwareTests(unittest.TestCase):
    def test_shows_other_systems_in_boot_order_and_filters_tools(self) -> None:
        entries = parse_firmware(FIRMWARE_TEXT)
        self.assertEqual(
            [(entry.name, entry.family) for entry in entries],
            [
                ("Ubuntu", EntryFamily.LINUX),
                ("Fedora Linux", EntryFamily.LINUX),
                ("UEFI OS", EntryFamily.OTHER),
            ],
        )
        ids = {entry.id for entry in entries}
        self.assertNotIn(WIN_FW, ids)
        self.assertNotIn(PXE, ids)
        self.assertNotIn(DIAG, ids)
        self.assertTrue(all(entry.source is EntrySource.FIRMWARE for entry in entries))

    def test_friendly_manager_names_also_work(self) -> None:
        # bcdedit without /v prints {fwbootmgr} and {bootmgr} instead of GUIDs.
        text = FIRMWARE_TEXT.replace(FWBOOTMGR_GUID_LOWER, "{fwbootmgr}")
        text = text.replace(BOOTMGR_GUID_LOWER, "{bootmgr}")
        entries = parse_firmware(text)
        self.assertEqual([entry.name for entry in entries], ["Ubuntu", "Fedora Linux", "UEFI OS"])

    def test_linux_is_made_clear(self) -> None:
        self.assertTrue(looks_like_linux("Ubuntu", r"\EFI\ubuntu\shimx64.efi"))
        self.assertTrue(looks_like_linux("Linux Boot Manager", r"\EFI\systemd\systemd-bootx64.efi"))
        self.assertTrue(looks_like_linux("Arch Linux"))
        self.assertFalse(looks_like_linux("UEFI OS", r"\EFI\BOOT\BOOTX64.EFI"))
        self.assertFalse(looks_like_linux("Windows 11", r"\Windows\system32\winload.efi"))

    def test_no_uefi_manager_fails_closed(self) -> None:
        for bad in ("", "Windows Boot Manager\n--------------------\nidentifier              {bootmgr}\n"):
            with self.subTest(bad=bad[:30]):
                with self.assertRaises(BootDataError):
                    parse_firmware(bad)

    def test_a_windows_only_pc_has_no_other_choices(self) -> None:
        text = (
            "Firmware Boot Manager\n---------------------\n"
            "identifier              {fwbootmgr}\n"
            "displayorder            {bootmgr}\n"
            "timeout                 2\n\n"
            "Windows Boot Manager\n--------------------\n"
            "identifier              {bootmgr}\n"
            "path                    \\EFI\\Microsoft\\Boot\\bootmgfw.efi\n"
            "description             Windows Boot Manager\n"
        )
        self.assertEqual(parse_firmware(text), [])

    def test_non_os_names_are_left_out(self) -> None:
        for name in ("UEFI: PXE IPv4", "UEFI: USB Drive", "CD/DVD", "Memory Test",
                     "UEFI Shell", "Network Boot", "Diagnostics"):
            with self.subTest(name=name):
                self.assertFalse(parse_firmware(
                    "Firmware Boot Manager\n---------------------\n"
                    "identifier              {fwbootmgr}\n"
                    "displayorder            " + UBUNTU + "\n\n"
                    "Firmware Application\n--------------------\n"
                    "identifier              " + UBUNTU + "\n"
                    "path                    \\EFI\\ubuntu\\shimx64.efi\n"
                    "description             " + name + "\n"
                ))


class CombinedListTests(unittest.TestCase):
    def test_windows_and_other_groups(self) -> None:
        boot_list = build_boot_list(OS_TEXT, FIRMWARE_TEXT)
        self.assertEqual([entry.name for entry in boot_list.windows], ["Windows 11", "Windows 10"])
        self.assertEqual([entry.name for entry in boot_list.others], ["Ubuntu", "Fedora Linux", "UEFI OS"])
        self.assertEqual(len(boot_list.all()), 5)

    def test_custom_labels_only_change_the_display_name(self) -> None:
        boot_list = build_boot_list(OS_TEXT, FIRMWARE_TEXT)
        labels = {choice_key(EntrySource.FIRMWARE, UBUNTU): "Ani's Linux"}
        choices = make_choices(boot_list.all(), labels)
        ubuntu = next(choice for choice in choices if choice.target_id == UBUNTU)
        self.assertEqual(ubuntu.name, "Ani's Linux")
        self.assertEqual(ubuntu.original_name, "Ubuntu")
        self.assertTrue(ubuntu.custom)
        self.assertEqual(ubuntu.target_source, EntrySource.FIRMWARE)
        self.assertEqual(ubuntu.family, EntryFamily.LINUX)
        windows_choice = next(choice for choice in choices if choice.target_id == WIN11)
        self.assertFalse(windows_choice.custom)
        self.assertEqual(windows_choice.name, "Windows 11")


class BootSequenceTests(unittest.TestCase):
    def text(self, manager: str, values: list[str]) -> str:
        lines = [
            "Some Boot Manager",
            "-----------------",
            f"identifier              {manager}",
        ]
        for index, value in enumerate(values):
            prefix = "bootsequence            " if index == 0 else "                        "
            lines.append(prefix + value)
        return "\n".join(lines) + "\n"

    def test_reads_a_single_value(self) -> None:
        text = self.text("{fwbootmgr}", [UBUNTU])
        self.assertEqual(read_bootsequence(text, "{fwbootmgr}"), (UBUNTU,))

    def test_reads_a_continued_value(self) -> None:
        text = self.text("{fwbootmgr}", [UBUNTU, FEDORA])
        self.assertEqual(read_bootsequence(text, "{fwbootmgr}"), (UBUNTU, FEDORA))

    def test_reads_verbose_manager_guids(self) -> None:
        firmware = self.text(FWBOOTMGR_GUID_LOWER, [UBUNTU])
        self.assertEqual(read_bootsequence(firmware, "{fwbootmgr}"), (UBUNTU,))
        windows = self.text(BOOTMGR_GUID_LOWER, [WIN10])
        self.assertEqual(read_bootsequence(windows, "{bootmgr}"), (WIN10,))

    def test_missing_manager_or_value_fails(self) -> None:
        text = self.text("{bootmgr}", [WIN10])
        with self.assertRaises(BootDataError):
            read_bootsequence(text, "{fwbootmgr}")
        with self.assertRaises(BootDataError):
            read_bootsequence("", "{bootmgr}")
        self.assertEqual(read_bootsequence(self.text("{bootmgr}", []), "{bootmgr}"), ())


if __name__ == "__main__":
    unittest.main()
