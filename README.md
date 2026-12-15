# Boot Manager

Boot Manager is a small desktop app for Windows. It lets Ani pick which
operating system the PC starts next, then restarts into it.

It works on a PC that starts with UEFI, the newer start method. It uses the
built-in Windows boot settings tool, `bcdedit`, to read and change only the next
start.

The app was made in a Linux cloud with no access to the ROG PC. Real boot
changes have not been tested yet. See **What was tested** below.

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

The Windows `.exe` was not built in the cloud. Linux cannot run PyInstaller to
make a Windows `.exe`. Two ways to get it:

### Option A: Let GitHub build it (easiest after the code is on GitHub)

1. Push this project to GitHub. See **Put the code on GitHub** below.
2. Open the repository on GitHub and click **Actions**.
3. Open **Build Windows app**. It runs on a Windows machine, runs the tests, and
   builds the app.
4. Download the artifact **BootManager-Windows** and unzip it. The unzipped file
   is `BootManager.exe`.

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
- 47 automated tests: passed.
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
- No automated test runs `bcdedit`, `shutdown`, or PyInstaller for real.

### Not tested: Ani must try these on ROG

These need a real Windows PC and cannot be checked in the cloud:

- Building `BootManager.exe` and opening it. The window has not been viewed.
- Reading the real ROG boot list and showing Windows 11 and Linux in the right
  groups.
- Refusing to run without administrator rights, and refusing on a PC that does
  not use UEFI. (A UEFI ROG cannot test the non-UEFI case.)
- Actually setting the next start and restarting into Windows or Linux.
- Actually restoring a backup on the real PC, including UEFI entries.
- Add my own on the real PC.
- Windows SmartScreen / "Run anyway" behaviour for the unsigned `.exe`.
- GitHub Actions making the `.exe` correctly.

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

The app expects English `bcdedit` text. If the ROG copy of Windows is in another
language, the app stops safely and says it cannot read the start list.

## Put the code on GitHub

A local Git repository is in this folder, with a clear commit for the app. It
has not been pushed. GitHub is not connected yet. No GitHub account, token, or
password is needed to keep using the files.

The following steps do not need any code knowledge.

### Easiest: GitHub Desktop

1. Make a free account at <https://github.com>.
2. On the PC that has this folder, install GitHub Desktop from
   <https://desktop.github.com> and sign in.
3. In GitHub Desktop, choose **File > Add local repository** and pick this
   folder.
4. Click **Publish repository**. Use the name `boot-manager`. Keep **Private**
   ticked if you want only you to see it. Click **Publish repository**.
5. On the GitHub website, open the `boot-manager` repository and click
   **Actions**. Open **Build Windows app**. When it finishes, download the
   artifact **BootManager-Windows**.

### Or with two Git commands

First make an empty repository named `boot-manager` on GitHub. Do not add a
README or other files on the website. Then, in this folder:

```sh
git remote add origin https://github.com/YOUR-NAME/boot-manager.git
git push -u origin HEAD:main
```

Replace `YOUR-NAME` with the GitHub user name. If Git asks for a password, use a
GitHub personal access token or sign in with GitHub Desktop.

The local branch has a longer name made by the cloud tool. The command above
copies the commit to a branch called `main` on GitHub, so the project looks
normal there.

## Project files

- `main.py`: starts the app.
- `boot_manager/bcd.py`: reads and groups the boot list. It has no Windows calls.
- `boot_manager/actions.py`: checks, backups, next-start commands, restore, and
  custom names.
- `boot_manager/app.py`: the window and plain-English text.
- `tests/`: automated tests and sample boot lists.
- `BootManager.spec`: PyInstaller build recipe.
- `build_windows.bat`: one-step Windows build script.
- `requirements-build.txt`: the only build package, PyInstaller.
- `.github/workflows/windows-build.yml`: runs tests and builds the `.exe` on
  GitHub's Windows runner.
