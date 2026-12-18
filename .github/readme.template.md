# Boot Manager

## Download

[Download BootManager.exe (Windows build)](https://github.com/Yippi846/boot-manager/actions/runs/50205751798/artifacts/17186605585)

This link downloads `BootManager-Windows.zip` from a successful **Build Windows
app** run. Unzip it to get `BootManager.exe`. GitHub asks you to sign in. This
artifact is kept until 18 March 2027. If it has expired, open the
[Actions page](https://github.com/Yippi846/boot-manager/actions) and download
**BootManager-Windows** from the newest successful run.

[Download BootManager.exe (latest release)](https://github.com/Yippi846/boot-manager/releases/latest/download/BootManager.exe)

Boot Manager can update itself. On startup, and when you press **Check for
updates**, it checks `version.json` in this repository. If a newer version is
ready, it asks before downloading. See **Auto update** below.

| Windows Classic | Glass Pill |
| --- | --- |
| ![Boot Manager in the Windows Classic style with sample boot data](docs/screenshot-classic.png) | ![Boot Manager in the Glass Pill style with sample boot data](docs/screenshot-glass.png) |

Both images are live screenshots of the real Boot Manager window, using sample
boot data. The **Glass Pill** image shows sample entries for Windows 11,
Ubuntu, Fedora Linux, and Debian. **Windows Classic** is the default style. Use
the **Style** menu at the top right of the window to pick **Glass Pill** or
switch back. The app remembers your choice. The images were taken on Linux, so
the text uses the DejaVu Sans font instead of Windows' Segoe UI font.

Boot Manager is a small desktop app for Windows. It lets Ani pick which
operating system the PC starts next, then restarts into it.

It works on a PC that starts with UEFI, the newer start method. It uses the
built-in Windows boot settings tool, `bcdedit`, to read and change only the next
start.

The app was made in a Linux cloud with no access to the ROG PC. GitHub Actions
built the `.exe` on a Windows machine. Real boot changes have not been tested
yet. See **What was tested** below.

## What it shows

- **Windows on this PC**: the Windows systems in the Windows Boot Manager.
- **Linux and other systems**: the other operating systems in the PC's UEFI
  start list. Linux entries are marked "Linux". Other entries are marked
  "other system". Network, setup, diagnostic, and USB/CD/DVD tools are left out.
- **macOS note**: macOS only starts on Apple computers. A normal PC cannot start
  macOS. The app shows this note on its main screen.

Linux systems appear only if the PC's firmware lists them as a start choice.
For example, a normal Windows + Ubuntu dual-boot PC will show Windows 11 under
"Windows on this PC" and Ubuntu (Linux) under "Linux and other systems".

## Window styles

Use the **Style** menu at the top right of the window to pick a style:

- **Windows Classic**: the original Boot Manager window.
- **Glass Pill**: a pure black window with a lot of empty space. Start choices
  sit under their group headings as flat, solid brand-colour cards with small
  rounded corners. Each card shows its system's real logo image large as a
  subtle background mark in a darker or lighter shade of the card colour, with
  a small logo mark beside the system name in plain text on top. Windows,
  Ubuntu, Fedora, Debian, Arch, Linux Mint, Manjaro, Kali, and macOS have their
  own colours and logo images. Any other system gets a neutral dark card with a
  gear mark. If a logo file is missing, the app draws a simple fallback mark.
  The selected card has a thin white outline. Buttons and labels are plain, with
  no decoration.

Both styles have the same controls, text, and safety checks. The look is the
only difference. The Glass Pill style uses flat colour, simple shapes, and a
pure black background.

Boot Manager saves the style in its own settings file:
`%APPDATA%\BootManager\settings.json`. This is not in the ProgramData backups.
If the settings file is missing, or holds an unknown style, Boot Manager uses
**Windows Classic**.

## Logo credits

The Glass Pill style uses real system logo images from Simple Icons (CC0 1.0)
and Wikimedia Commons (public domain for the Windows logo). The logos are
trademarks of their owners and are used only to identify each system. See
[docs/logo-sources.md](docs/logo-sources.md) for each source and licence.

## Safety rules

- **Only the next start changes.** After that start, the PC goes back to its
  usual start choice.
- **Backup first, every time.** Before any boot setting change, the app saves a
  full backup of the Windows boot settings. It reads the backup back to check
  it before it makes the change. If the backup fails, nothing is changed.
- **No deleting and no changing the default.** The app never deletes a boot
  entry. It never changes the permanent default or the normal boot order. It
  does not add or copy boot entries.
- **Clear refusal.** If the app is not run as administrator, it stops and
  explains how to run it as administrator. If the PC does not start with UEFI,
  it stops and says so. In both cases, nothing is changed.
- **Only two write commands.** A Windows next start uses
  `bcdedit /bootsequence`. A UEFI next start uses
  `bcdedit /set {fwbootmgr} bootsequence`. Both are one-time settings.
- **Safe restore.** Before restoring, the app saves the current boot settings
  first. Then it uses `bcdedit /import` without `/clean`. It does not restart
  the PC.
- **Add my own makes a name only.** It saves a friendly name for a real start
  choice in Boot Manager. It does not add a new system or a new boot entry. It
  also saves a full backup first.
- **No forced restart.** The app uses a normal Windows restart. It does not
  force open apps to close.

## Get and run the app

GitHub Actions built `BootManager.exe` on a Windows machine. Two ways to get it:

### Option A: Download the built app (easiest)

1. Use the download link at the top of this page, or open the repository's
   **Actions** page.
2. If you use the Actions page, open the newest successful **Build Windows app**
   run.
3. Download the artifact **BootManager-Windows** and unzip it. The unzipped file
   is `BootManager.exe`.

The workflow runs the tests and builds the app on every push.

### Option B: Build it on the Windows PC

1. Install Python 3.12 from <https://www.python.org/downloads/windows/>.
2. Open this project folder.
3. Double-click `build_windows.bat`, or run it in a terminal. It installs
   PyInstaller, runs the tests, and builds `dist\BootManager.exe`.

The app needs no extra packages at run time. PyInstaller is only a build tool.

### Start it

Right-click `BootManager.exe`, then choose **Run as administrator**.

Windows may show a blue warning because the app is not signed. If so, choose
**More info**, then **Run anyway**. Only do this with the `BootManager.exe` you
built or downloaded from your own repository.

If you start the app without administrator rights, it will show a refusal
screen. That is expected. Close it and start again with **Run as
administrator**.

## Auto update

Boot Manager can update itself. On startup, and when you press **Check for
updates**, it reads `version.json` from the repository on `main`. If the
internet is off or the check fails, Boot Manager stays quiet and keeps working.

If a newer version is ready, Boot Manager asks:

> New version X is ready. Update now?

Choose **Yes** to update, or **No** to wait. Boot Manager downloads the new
`BootManager.exe` to a temp folder. It checks that the file is a real Windows
app and that its SHA-256 matches `version.json`. Then it renames the running
`BootManager.exe` to `BootManager.exe.old` and puts the new file in its place.
The next time you start Boot Manager, it uses the new version and deletes the
`.old` file. If the check or download fails, Boot Manager stays unchanged.

An update never changes boot settings, backups, or ProgramData files. Close and
start Boot Manager again after an update to use the new version.

## How to use it

1. Look at the two groups: **Windows on this PC** and **Linux and other
   systems**. Pick one start choice.
2. Press **Use this and restart**.
3. Check the confirmation. It says: "Restart the PC now and start '<name>'
   next? Boot Manager will save your boot settings first." Press **Restart
   now** to continue, or **Cancel** to stop. Cancel does nothing.
4. Boot Manager saves and checks the backup. Then it sets the one-time next
   start, reads it back, and restarts Windows normally.

The app closes while Windows restarts. If Windows does not restart (for example,
an app is waiting for you to save a file), it says so and asks you to restart
yourself. The next start is already set.

### Add my own name

1. Press **Add my own** beside "Start choices".
2. Type a name you know, such as "Ani's Linux". Keep it to 40 letters or fewer.
3. Pick the real start choice from the list. For example, pick "Ubuntu -
   Linux".
4. Press **Save my choice**. Boot Manager saves a backup first, then saves the
   name. No boot settings change in this step.

The new name appears in the list for that same entry. If you add another name
for the same entry, it replaces the old name. If the entry later leaves the boot
list, its custom name is not shown.

### Restore saved settings

After at least one boot change, a large **Restore saved boot settings** button
appears. It shows the date and time of the newest backup made before a boot
change. One click:

1. Saves the current boot settings in a new safety backup.
2. Checks the older backup.
3. Restores the older backup.
4. Tells you to restart the PC to use the restored settings.

The restore does not restart the PC. If the safety backup fails, the restore
does not run. The button always uses the newest backup made before a boot
change, not the safety copies made before a restore.

### Backups on the PC

Backups are in:

`C:\ProgramData\BootManager\Backups\`

Each backup has its own folder, named by date and time. Old backups are never
overwritten or removed by the app. A full backup folder holds:

- `boot-settings.bcd`: the full exported Windows boot settings store.
- `all-entries.txt`: the full text list of every boot entry.
- `firmware-entries.txt`: the full text list of UEFI start entries.
- `info.json`: the date, PC name, app version, purpose, and a checksum of the
  `.bcd` file.

Incomplete backup folders have no complete `info.json` and are ignored. The app
keeps custom names in `C:\ProgramData\BootManager\custom_choices.json`.

### If something goes wrong

If the PC does not start the expected system, turn it off and on again. The
one-time choice should be used up, so the PC should go back to its usual start.
If it still does not start, use the firmware start menu, or start from a Windows
recovery drive.

If Windows starts but the boot list looks wrong, press **Restore saved boot
settings** and restart. As a last resort, an administrator can run this in a
Command Prompt (Administrator), using the date and time of the backup folder:

```bat
bcdedit /import "C:\ProgramData\BootManager\Backups\YYYYMMDD-HHMMSS\boot-settings.bcd"
```

This replaces the current boot settings with the backup. Boot Manager saves a
fresh backup before its own restore, so use the app's button first when it
works.

## What was tested

### Tested in the Linux cloud

- Python 3.12.3 syntax check of the app and test files: passed.
- 69 automated tests: passed.
  - Reading sample Windows and UEFI boot lists, grouping Windows separately from
    Linux and other systems, filtering non-OS tools, and handling bad text.
  - Reading the manager IDs that `bcdedit /v` prints as GUIDs instead of names.
  - A 32-character GUID is required for every command. Extra text is rejected.
  - Exact next-start commands: `bcdedit /bootsequence` for Windows and
    `bcdedit /set {fwbootmgr} bootsequence` for UEFI. No other write command is
    built.
  - Backup is saved and checked before a next-start change. A failed backup,
    extra list read, check, or read-back blocks the change.
  - Restore checks the old backup, saves the current settings, then imports
    without `/clean`.
  - Add my own saves a backup first, writes only a local name, and never creates
    or changes a boot entry.
  - A corrupt or incomplete backup is ignored. A captured list cannot be used to
    smuggle extra command text.
  - Window style setting: a missing settings file means Windows Classic; both
    styles save and load; unknown or bad values fall back to Windows Classic;
    and the default settings file is per-user, not in ProgramData backups.
  - Auto update: version compare, same version, offline check, bad version
    file, bad hash, not a real exe, safe replace with `.old`, cleanup, and temp
    folder cleanup. No network or real exe is used.
  - Logo assets: all 9 systems have bundled PNG background and small mark files
    with the right size; the PyInstaller bundle path works; unknown logo names
    are rejected.
- The real Tkinter window was opened on Linux with a virtual display and sample
  boot data. `docs/screenshot-classic.png` and `docs/screenshot-glass.png` are
  live screenshots of the **Windows Classic** and **Glass Pill** styles. The
  Glass Pill cards showed flat brand colours, real logo images as large
  background marks and small marks beside the names, plain text, the white
  selected outline, click and keyboard selection, and disabled controls while
  busy. Cards wrapped to a second row and reflowed at a narrower window size.
  The style switch was also used on that display: it saved the choice and kept
  the selected start choice. No real boot setting was touched.
- No automated test runs `bcdedit`, `shutdown`, or PyInstaller for real.

### Tested on GitHub Actions (Windows)

- The **Build Windows app** workflow passed on `windows-latest` with Python
  3.12 (run
  [__RUN_ID__](https://github.com/Yippi846/boot-manager/actions/runs/__RUN_ID__)
  on `main`).
- All 69 tests passed on Windows.
- PyInstaller built `dist/BootManager.exe` with the logo PNGs inside.
- The workflow uploaded the artifact **BootManager-Windows**. It is a ZIP with one
  file inside: `BootManager.exe`. GitHub keeps it until __EXPIRY_LONG__.
- The workflow also published the GitHub Release `v1.2.0` with
  `BootManager.exe` and updated `version.json` with the version, download URL,
  and SHA-256.
- The Windows `.exe` from this run was not opened, and no real boot setting was
  touched.

### Not tested: Ani must try these on ROG

These need a real Windows PC and cannot be checked in the cloud:

- Opening `BootManager.exe` on Windows and viewing the window there. The Linux
  screenshots show the same window code with sample data, using a Linux font.
- Reading the real ROG boot list and showing Windows 11 and Linux in the right
  groups.
- Refusing to run without administrator rights, and refusing on a PC that does
  not use UEFI. (A UEFI ROG cannot test the non-UEFI case.)
- Actually setting the next start and restarting into Windows or Linux.
- Actually restoring a backup on the real PC, including UEFI entries.
- Add my own on the real PC.
- Check the real logo images on the Glass Pill cards on Windows, including the
  small mark beside each name.
- Auto update on the real PC: press **Check for updates**, confirm the prompt,
  let it replace `BootManager.exe`, close and start it again, and check the
  `.old` file is removed. Check that boot settings and backups are unchanged.
- Windows SmartScreen / "Run anyway" behaviour for the unsigned `.exe`.

### Checklist for ROG

- [ ] Download or build `BootManager.exe`. Start it as administrator. The list
      shows the real Windows systems and Linux (if installed).
- [ ] Start it normally, without administrator rights. A refusal screen explains
      what to do. It shows no boot list.
- [ ] Add a custom name for one entry. A backup folder appears under
      `C:\ProgramData\BootManager\Backups\`. The name appears in the list. Boot
      settings do not change.
- [ ] Pick the **current Windows** entry. Press **Use this and restart**, then
      **Restart now**. Check that a backup was made and ROG restarts into
      Windows normally.
- [ ] If Linux is installed and you accept the test: pick Linux, confirm, and
      check that ROG starts Linux once. Restart from Linux. Check that ROG goes
      back to its usual start.
- [ ] After a boot change, press **Restore saved boot settings**. Check that a
      before-restore backup was made, the old settings are restored, and the app
      asks you to restart. Restart and check that ROG behaves as before.
- [ ] Check the README note in the app: "macOS only starts on Apple computers. A
      normal PC cannot start macOS."
- [ ] In Glass Pill, check the real logo images on the Windows and Linux cards
      and the small mark beside each name. Check that the names stay readable.
- [ ] Press **Check for updates**. If a newer version is ready, choose **Yes**.
      Close and start Boot Manager again. Check the new version starts and
      `BootManager.exe.old` is gone. Check boot settings and backups are
      unchanged.

The app expects English `bcdedit` text. If the ROG copy of Windows is in another
language, the app stops safely and says it cannot read the start list.

## The code on GitHub

The project is on GitHub at <https://github.com/Yippi846/boot-manager>. It is
public. The `main` branch holds the finished code. The branch
`freebuff/14eb3465c919dfbbbb41501f` was merged into `main`.

The workflow **Build Windows app** in `.github/workflows/windows-build.yml`
runs on every push. It runs the tests on a Windows machine and builds
`BootManager.exe`. On `main`, it also publishes the GitHub Release for the
current version and updates `version.json` with the version, download URL, and
SHA-256. You can also start it by hand from the **Actions** page with **Run
workflow**.

To change the code and send it to GitHub, either use GitHub Desktop (no code
knowledge needed):

1. Install GitHub Desktop from <https://desktop.github.com> and sign in as
   `Yippi846`.
2. Choose **File > Clone repository** and pick `Yippi846/boot-manager`.
3. Edit the files in the cloned folder.
4. Write a short summary and click **Commit to main**, then **Push origin**.

Or use Git in a terminal:

```sh
git clone https://github.com/Yippi846/boot-manager.git
cd boot-manager
```

Make your change, commit it, and push to `main`. If Git asks for a password,
use a GitHub personal access token or sign in with GitHub Desktop. Each push
to `main` starts a new Windows build.

## Project files

- `main.py`: starts the app.
- `boot_manager/bcd.py`: reads and groups the boot list. It has no Windows calls.
- `boot_manager/actions.py`: checks, backups, next-start commands, restore, and
  custom names.
- `boot_manager/app.py`: the window, both styles, and plain-English text.
- `boot_manager/updater.py`: checks `version.json`, downloads and checks the new
  exe, and replaces the running app safely.
- `boot_manager/settings.py`: saves and loads the window style in the app's own
  settings file.
- `version.json`: the newest version number, download URL, and SHA-256. The
  Windows build workflow updates it on `main`.
- `boot_manager/assets/logo.png`: the small original Boot Manager logo.
- `boot_manager/assets/logos/`: bundled PNG logo images for the Glass Pill
  cards.
- `boot_manager/logos.py`: finds the bundled logo PNGs in a normal run and in
  the built exe.
- `docs/logo-sources.md`: logo sources, licences, and credits.
- `tools/make_logos.js`: build-time tool that makes the logo PNGs from the
  source SVG files.
- `tests/`: automated tests, update tests, logo tests, and sample boot lists.
- `BootManager.spec`: PyInstaller build recipe.
- `build_windows.bat`: one-step Windows build script.
- `requirements-build.txt`: the only build package, PyInstaller.
- `.github/workflows/windows-build.yml`: runs tests and builds the `.exe` on
  GitHub's Windows runner.
