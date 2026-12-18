# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Boot Manager.

Build on Windows with: py -3 -m PyInstaller --noconfirm --clean BootManager.spec
The app checks for administrator rights itself. Do not force elevation with
uac_admin, because Ani must see the app's own plain explanation if she runs it
without administrator rights.
"""

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("boot_manager/assets/logo.png", "boot_manager/assets"),
        ("boot_manager/assets/logos", "boot_manager/assets/logos"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="BootManager",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=False,
)
