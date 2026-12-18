# System logo sources

The Glass Pill style uses real system logo images. They are bundled as PNGs in
`boot_manager/assets/logos/` so the app does not need the internet to show them.
Each system has a large background PNG (`<name>-bg.png`, 84 x 84) and a small
name mark PNG (`<name>-mark.png`, 18 x 18). The PNGs are tinted with the pill
colour shade or the text colour.

The logos are trademarks of their owners. Boot Manager uses them only to
identify each system. The Simple Icons project releases its SVG files under
CC0 1.0 Universal: <https://github.com/simple-icons/simple-icons/blob/develop/LICENSE.md>.
The Simple Icons data file lists the source and licence notes for each icon:
<https://github.com/simple-icons/simple-icons/blob/develop/data/simple-icons.json>.

| System | Source file | Source page | Licence / credit |
| --- | --- | --- | --- |
| Windows | [Windows logo - 2021.svg](https://upload.wikimedia.org/wikipedia/commons/8/87/Windows_logo_-_2021.svg) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Windows_logo_-_2021.svg) | Public domain (simple geometric shapes). Windows is a trademark of Microsoft. |
| Ubuntu | [ubuntu.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/ubuntu.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Ubuntu brand](https://design.ubuntu.com/resources) | Simple Icons CC0 1.0. Ubuntu is a trademark of Canonical. |
| Fedora | [fedora.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/fedora.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Fedora brand](https://docs.fedoraproject.org/en-US/project/brand/) | Simple Icons CC0 1.0. Fedora brand rules apply. Fedora is a trademark of Red Hat. |
| Debian | [debian.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/debian.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Debian logos](https://www.debian.org/logos) | Simple Icons CC0 1.0; Debian logo is CC-BY-SA-3.0. Debian is a trademark of Software in the Public Interest. |
| Arch Linux | [archlinux.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/archlinux.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Arch art](https://www.archlinux.org/art) | Simple Icons CC0 1.0. Arch Linux trademark policy applies. |
| Linux Mint | [linuxmint.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/linuxmint.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Linux Mint brand-logo](https://github.com/linuxmint/brand-logo) | Simple Icons CC0 1.0. Linux Mint is a trademark of Linux Mint. |
| Manjaro | [manjaro.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/manjaro.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Manjaro](https://manjaro.org) | Simple Icons CC0 1.0. Manjaro is a trademark of Manjaro. |
| Kali Linux | [kalilinux.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/kalilinux.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Kali trademark](https://www.kali.org/docs/policy/trademark/) | Simple Icons CC0 1.0. Kali Linux is a trademark of Offensive Security. |
| macOS | [apple.svg](https://github.com/simple-icons/simple-icons/blob/develop/icons/apple.svg) | [Simple Icons](https://github.com/simple-icons/simple-icons) / [Apple](https://www.apple.com) | Simple Icons CC0 1.0. Apple and macOS are trademarks of Apple Inc. |

The PNGs were made from these SVG files with the build-time tool
`tools/make_logos.js` and `@resvg/resvg-js`. No image library is needed at run
time.
