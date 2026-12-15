"""Read Windows start choices from the text output of bcdedit.

This module has no Windows calls. It only parses text and classifies entries,
so it can be tested with sample boot lists on any computer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Mapping, Sequence

GUID_RE = re.compile(
    r"^\{[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}$"
)

# With /v, bcdedit prints fixed GUIDs instead of these friendly names.
BOOTMGR_ALIAS = "{bootmgr}"
BOOTMGR_GUID_LOWER = "{9dea862c-5cdd-4e70-acc1-f32b344d4795}"
FWBOOTMGR_ALIAS = "{fwbootmgr}"
FWBOOTMGR_GUID_LOWER = "{a5a30fa2-3d06-4e9f-b5f4-a01df9d1fcba}"


def canonical_manager(identifier: str | None) -> str | None:
    """Return the friendly manager name for its alias or its /v GUID."""
    key = (identifier or "").strip().lower()
    if key in (BOOTMGR_ALIAS, BOOTMGR_GUID_LOWER):
        return BOOTMGR_ALIAS
    if key in (FWBOOTMGR_ALIAS, FWBOOTMGR_GUID_LOWER):
        return FWBOOTMGR_ALIAS
    return None


class BootDataError(ValueError):
    """The boot list is missing or is not in the expected format."""


class EntryFamily(str, Enum):
    WINDOWS = "windows"
    LINUX = "linux"
    OTHER = "other"

    @property
    def label(self) -> str:
        if self is EntryFamily.WINDOWS:
            return "Windows"
        if self is EntryFamily.LINUX:
            return "Linux"
        return "other system"


class EntrySource(str, Enum):
    """Where a choice comes from. This also selects the safe next-start command."""

    WINDOWS = "windows"
    FIRMWARE = "firmware"


@dataclass(frozen=True)
class BootEntry:
    id: str
    name: str
    source: EntrySource
    family: EntryFamily
    path: str = ""


@dataclass(frozen=True)
class BootList:
    windows: tuple[BootEntry, ...]
    others: tuple[BootEntry, ...]

    def all(self) -> tuple[BootEntry, ...]:
        return self.windows + self.others


@dataclass(frozen=True)
class BootChoice:
    """A row shown to Ani. A custom choice only changes the name shown here."""

    target_id: str
    target_source: EntrySource
    name: str
    original_name: str
    family: EntryFamily
    custom: bool = False

    @property
    def key(self) -> str:
        return choice_key(self.target_source, self.target_id)


@dataclass(frozen=True)
class RawBlock:
    title: str
    fields: dict[str, tuple[str, ...]]

    def first(self, key: str) -> str | None:
        values = self.fields.get(key)
        return values[0] if values else None


def is_valid_entry_id(value: object) -> bool:
    return isinstance(value, str) and bool(GUID_RE.fullmatch(value))


def choice_key(source: EntrySource | str, target_id: str) -> str:
    source_value = source.value if isinstance(source, EntrySource) else str(source)
    return f"{source_value}:{target_id.lower()}"


def _clean_name(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.split())


def _is_underline(line: str) -> bool:
    return len(line) >= 3 and set(line) == {"-"}


def _parse_body(title: str, body: Sequence[str]) -> RawBlock:
    fields: dict[str, list[str]] = {}
    last_key: str | None = None
    for raw in body:
        if not raw.strip():
            continue
        if raw[:1].isspace():
            if last_key is not None:
                fields[last_key].append(raw.strip())
            continue
        match = re.match(r"^([A-Za-z][A-Za-z0-9 _-]*?)\s{2,}(.*)$", raw.rstrip())
        if match:
            key = match.group(1).strip().lower()
            fields.setdefault(key, []).append(match.group(2).strip())
            last_key = key
        else:
            last_key = None
    return RawBlock(title, {key: tuple(values) for key, values in fields.items()})


def parse_blocks(text: str) -> list[RawBlock]:
    """Split bcdedit output into sections.

    A section starts with a title and a line of dashes. Unknown text is ignored.
    Missing or localized field names produce no fields, which makes the readers
    below stop safely instead of guessing.
    """
    if not isinstance(text, str):
        raise BootDataError("The boot list was not text.")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[RawBlock] = []
    index = 0
    while index < len(lines) - 1:
        title = lines[index].strip()
        underline = lines[index + 1].strip()
        if title and _is_underline(underline):
            body: list[str] = []
            index += 2
            while index < len(lines):
                if (
                    index + 1 < len(lines)
                    and lines[index].strip()
                    and _is_underline(lines[index + 1].strip())
                ):
                    break
                body.append(lines[index])
                index += 1
            blocks.append(_parse_body(title, body))
        else:
            index += 1
    return blocks


def parse_os_loader(text: str) -> list[BootEntry]:
    """Return Windows systems listed under the Windows Boot Manager."""
    blocks = parse_blocks(text)
    if not blocks:
        raise BootDataError("Boot Manager could not read the Windows start list.")

    entries: dict[str, BootEntry] = {}
    found_guid = False
    for block in blocks:
        identifier = block.first("identifier")
        if not is_valid_entry_id(identifier):
            continue
        found_guid = True
        key = identifier.lower()
        if key in entries:
            continue
        name = _clean_name(block.first("description")) or "Windows"
        entries[key] = BootEntry(
            id=identifier,
            name=name,
            source=EntrySource.WINDOWS,
            family=EntryFamily.WINDOWS,
            path=block.first("path") or "",
        )

    if not found_guid:
        raise BootDataError("Boot Manager could not read the Windows start list.")
    return list(entries.values())


_NON_OS_RE = re.compile(
    r"\b(pxe|ipv4|ipv6|network(?:\s+boot)?|http\s+boot|cd[\s/-]?rom|"
    r"cd[\s/-]?dvd|dvd|usb|diagnostics?|memory\s+test|memtest|efi\s+shell|"
    r"uefi\s+shell|firmware\s+setup|setup|lan|wake\s+on\s+lan)\b",
    re.IGNORECASE,
)

_LINUX_RE = re.compile(
    r"\b(linux|ubuntu|kubuntu|xubuntu|lubuntu|debian|fedora|manjaro|mint|"
    r"opensuse|suse|kali|centos|rocky|alma|nixos|gentoo|void|elementary|"
    r"zorin|garuda|endeavouros|endeavour|cachyos|arch|archlinux|grub|"
    r"grubx64|shim|shimx64|systemd|systemd-boot|refind|steamos|mx|"
    r"pop_os|pop!_os)\b",
    re.IGNORECASE,
)


def _is_windows_boot_manager(name: str, path: str) -> bool:
    if name.strip().lower() == "windows boot manager":
        return True
    normalized = path.replace("/", "\\").lower()
    return normalized.endswith("\\efi\\microsoft\\boot\\bootmgfw.efi")


def _is_non_os(name: str, path: str) -> bool:
    return bool(_NON_OS_RE.search(name) or _NON_OS_RE.search(path))


def looks_like_linux(name: str, path: str = "") -> bool:
    return bool(_LINUX_RE.search(name) or _LINUX_RE.search(path))


def parse_firmware(text: str) -> list[BootEntry]:
    """Return other start choices from the UEFI firmware boot order.

    The Windows Boot Manager wrapper is left out. Its Windows systems are shown
    from the OS loader list. Network, setup, and diagnostic entries are left out
    because they are not operating systems.
    """
    blocks = parse_blocks(text)
    firmware_manager = next(
        (
            block
            for block in blocks
            if canonical_manager(block.first("identifier")) == FWBOOTMGR_ALIAS
        ),
        None,
    )
    if firmware_manager is None:
        raise BootDataError("This PC did not show a UEFI start list.")

    apps: dict[str, tuple[str, str, str]] = {}
    for block in blocks:
        identifier = block.first("identifier")
        if not is_valid_entry_id(identifier):
            continue
        name = _clean_name(block.first("description")) or "Unnamed start choice"
        path = block.first("path") or ""
        apps[identifier.lower()] = (identifier, name, path)

    entries: list[BootEntry] = []
    seen: set[str] = set()
    for order_id in firmware_manager.fields.get("displayorder", ()):
        key = order_id.lower()
        if key in seen:
            continue
        seen.add(key)
        app = apps.get(key)
        if app is None:
            continue
        identifier, name, path = app
        if _is_windows_boot_manager(name, path) or _is_non_os(name, path):
            continue
        family = EntryFamily.LINUX if looks_like_linux(name, path) else EntryFamily.OTHER
        entries.append(
            BootEntry(
                id=identifier,
                name=name,
                source=EntrySource.FIRMWARE,
                family=family,
                path=path,
            )
        )
    return entries


def build_boot_list(os_loader_text: str, firmware_text: str) -> BootList:
    windows = tuple(parse_os_loader(os_loader_text))
    others = tuple(parse_firmware(firmware_text))
    return BootList(windows=windows, others=others)


def read_bootsequence(text: str, manager_id: str) -> tuple[str, ...]:
    """Read the one-time boot sequence from a boot manager section.

    This accepts both the friendly manager name and the full GUID printed by
    bcdedit in /v output.
    """
    wanted = canonical_manager(manager_id)
    if wanted is None:
        raise BootDataError("That is not a boot manager ID.")
    for block in parse_blocks(text):
        if canonical_manager(block.first("identifier")) == wanted:
            return block.fields.get("bootsequence", ())
    raise BootDataError("The boot manager was not in the list.")


def make_choices(
    entries: Iterable[BootEntry],
    labels: Mapping[str, str] | None = None,
) -> list[BootChoice]:
    """Make display rows. Labels are local names and never change Windows."""
    labels = labels or {}
    choices: list[BootChoice] = []
    for entry in entries:
        label = _clean_name(labels.get(choice_key(entry.source, entry.id)))
        choices.append(
            BootChoice(
                target_id=entry.id,
                target_source=entry.source,
                name=label or entry.name,
                original_name=entry.name,
                family=entry.family,
                custom=bool(label),
            )
        )
    return choices
