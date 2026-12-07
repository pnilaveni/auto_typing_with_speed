<h1 align="center">
  <img src="src/autotype_express/assets/icon.png" width="72" alt=""><br>
  AutoType Express
</h1>

<p align="center">
  <b>Smart Typing Automation</b> · <i>Less Typing. More Productivity.</i><br>
  Type any text into any application at a speed you control.<br>
  Windows · macOS (preview) · Linux X11 (preview)<br>
  Unicode-aware · pause, resume and emergency stop · light and dark themes · no admin rights
</p>

<p align="center">
  <a href="https://github.com/pnilaveni/auto_typing_with_speed/actions/workflows/ci.yml"><img src="https://github.com/pnilaveni/auto_typing_with_speed/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/pnilaveni/auto_typing_with_speed/releases/latest"><img src="https://img.shields.io/github/v/release/pnilaveni/auto_typing_with_speed?display_name=tag&sort=semver" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue" alt="License: GPL-3.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20X11-0078D6" alt="Platforms: Windows, macOS, Linux (X11)">
</p>

<p align="center">
  <img src="docs/images/main-light.png" width="49%" alt="AutoType Express main window, light theme">
  <img src="docs/images/main-dark.png" width="49%" alt="AutoType Express main window, dark theme">
</p>

AutoType Express sends your text to the active window as real keystrokes, one character at a
time. It is useful for software and UI testing, product demos and screen recordings, filling
fields that block pasting, and remote sessions or virtual machines where the clipboard is not
shared.

## Features

- **Large text editor** with live character, word and line counts; paste, open `.txt` files or
  type directly. A **Dummy text** button fills it with a five-section sample for quick tests:
  the standard Lorem Ipsum passage, sections 1.10.32 and 1.10.33 of Cicero's *de Finibus
  Bonorum et Malorum* and H. Rackham's 1914 translations (4,409 characters; `Ctrl+Z` restores
  your previous text).
- **Speed control**: 1 ms to 5 s between keystrokes (shown as words per minute), optional random
  speed variation for a natural rhythm, start delay and repeat count.
- **Start, Pause, Resume, Stop and Reset**, with a progress bar and clear status messages.
- **Global hotkeys** that work from any window: emergency stop (default `Ctrl+Alt+Esc`) and
  pause/resume (default `Ctrl+Alt+F11`; `Ctrl+Shift+F11` on Linux, where `Ctrl+Alt+F11` switches
  to a text console). `Esc` also stops typing while AutoType Express is focused.
- **Safe by default**
  - pauses automatically if you switch to another window, so text never lands in the wrong place;
  - never types into its own window;
  - waits while you hold `Ctrl`, `Alt`, `Win` or `Command`, so keystrokes cannot turn into
    shortcuts;
  - only one typing session can run at a time.
- **Full Unicode**: accented letters, any script (Chinese, Arabic, Hindi, …), emoji, symbols and
  punctuation are typed independently of your keyboard layout. Line breaks become `Enter` and
  tabs become `Tab`.
- **Presets**: built-in Careful, Natural, Fast and Maximum, plus your own named presets.
- **Remembers your settings** (and, only if you opt in, your text).
- **Light, dark or system theme**, high-DPI aware, resizable layout.
- **Lightweight and private**: no installer, no administrator rights, no network access, no
  telemetry, and no keyboard hooks (the app never reads what you type).

<p align="center">
  <img src="docs/images/typing-light.png" width="49%" alt="Typing in progress">
  <img src="docs/images/paused-dark.png" width="49%" alt="Paused because the destination window changed">
</p>

<p align="center">
  <img src="docs/images/macos.png" width="49%" alt="AutoType Express on macOS">
  <img src="docs/images/linux.png" width="49%" alt="AutoType Express on Linux (X11)">
  <br><sub>macOS (Apple silicon) and Linux X11, captured by CI from the 2.1.0 packages.</sub>
</p>

## Download and install

**Latest version: 2.1.0 for Windows, with macOS and Linux preview builds** ([release notes](https://github.com/pnilaveni/auto_typing_with_speed/releases/tag/v2.1.0))

| Your computer | Download | |
| --- | --- | --- |
| **Windows 10/11** (64-bit) | [**AutoTypeExpress-2.1.0-win64.zip**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-win64.zip) | **Recommended.** Unzip and run `AutoTypeExpress.exe`. |
| | [AutoTypeExpress-2.1.0-win64-portable.exe](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-win64-portable.exe) | Single file, no unzipping. |
| **Mac with Apple silicon** (M1 and later), macOS 13+ | [**AutoTypeExpress-2.1.0-macos-arm64.dmg**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-macos-arm64.dmg) | **Preview.** Drag the app to Applications. |
| **Mac with Intel processor**, macOS 13+ | [**AutoTypeExpress-2.1.0-macos-x86_64.dmg**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-macos-x86_64.dmg) | **Preview.** Drag the app to Applications. |
| **Linux x86-64** (X11 session) | [**AutoTypeExpress-2.1.0-linux-x86_64.AppImage**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-linux-x86_64.AppImage) | **Preview.** `chmod +x`, then run. |
| | [AutoTypeExpress-2.1.0-linux-x86_64.tar.gz](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-linux-x86_64.tar.gz) | Preview. Portable folder with an optional menu entry. |
| **Linux ARM64**, e.g. Raspberry Pi 5 (X11 session, glibc 2.39+) | [**AutoTypeExpress-2.1.0-linux-arm64.AppImage**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-linux-arm64.AppImage) | **Preview.** Ubuntu 24.04+ or Raspberry Pi OS 13 (Trixie)+. |
| | [AutoTypeExpress-2.1.0-linux-arm64.tar.gz](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/AutoTypeExpress-2.1.0-linux-arm64.tar.gz) | Preview. Portable folder. |
| All | [SHA256SUMS.txt](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.1.0/SHA256SUMS.txt) | Checksums to verify the downloads. |

> **macOS and Linux builds are previews.** They pass automated real-keystroke tests on virtual
> machines, but have not yet been tested on physical Macs, Linux PCs or a Raspberry Pi. Please
> read [Testing and known limitations](#testing-and-known-limitations) before relying on them, and
> report problems in [Issues](https://github.com/pnilaveni/auto_typing_with_speed/issues).

All versions are on the [Releases page](https://github.com/pnilaveni/auto_typing_with_speed/releases).
No installer and no administrator rights are needed on any platform.

### Windows

1. Download the ZIP. Optional: verify it (see [Verify your download](#verify-your-download)).
2. Right-click the ZIP, choose **Extract All…**, and run `AutoTypeExpress.exe` from the
   extracted folder. Keep the files in that folder together.

The single-file portable EXE is convenient but starts more slowly and is more likely to be flagged
by antivirus heuristics, because it unpacks itself into a temporary folder every time it starts.

> **The Windows executables are not code-signed.** Unless a release says it is code-signed,
> Windows may show *"Windows protected your PC"* or your antivirus may warn about a new,
> unsigned file. Only run files downloaded from this repository's Releases page, check the
> SHA-256 checksum, and read [Antivirus and code signing](docs/ANTIVIRUS-AND-SIGNING.md).

**Requirements:** 64-bit Windows 10 or Windows 11. About 60 MB of disk space.

### macOS

1. Open the DMG for your Mac and drag **AutoType Express** to **Applications**.
2. Open it. **The app is not notarized by Apple** (unless the release notes say so), so macOS
   blocks the first launch: open **System Settings > Privacy & Security** and click
   **Open Anyway**, then confirm. Do this only for a file from this repository's Releases page
   whose checksum you verified.
3. When asked, allow AutoType Express under
   **System Settings > Privacy & Security > Accessibility**. macOS requires this permission for
   any app that types into other apps. The app shows *Action needed* until it is granted.

Password fields and other apps that turn on macOS *Secure Input* do not accept typed input;
the app tells you when that is the case.

### Linux

```sh
chmod +x AutoTypeExpress-2.1.0-linux-x86_64.AppImage
./AutoTypeExpress-2.1.0-linux-x86_64.AppImage
```

Or extract the `tar.gz` and run `AutoTypeExpress/AutoTypeExpress` (`install.sh` adds a menu
entry for the current user). Use the `linux-arm64` files on 64-bit ARM computers.

> **Linux typing needs an X11 session. Wayland sessions are not supported:** Wayland does not
> let applications send keystrokes to other windows, and AutoType Express does not get around
> that protection. In a Wayland session the app explains this and does not type. Choose an X11
> session at login (for example **Ubuntu on Xorg**).

The ARM64 packages need glibc 2.39 or newer: Ubuntu 24.04+, Debian 13+ or Raspberry Pi OS 13
(Trixie), 64-bit. They do not run on Raspberry Pi OS 12 (Bookworm).

Details, permissions and limitations for every platform:
[docs/PLATFORMS.md](docs/PLATFORMS.md).

### Verify your download

Each release includes `SHA256SUMS.txt` and a GitHub build-provenance attestation.

```powershell
Get-FileHash .\AutoTypeExpress-2.1.0-win64.zip -Algorithm SHA256
```

```sh
shasum -a 256 -c SHA256SUMS.txt --ignore-missing   # macOS
sha256sum -c SHA256SUMS.txt --ignore-missing       # Linux
```

Compare the result with the line for that file in `SHA256SUMS.txt`. With the
[GitHub CLI](https://cli.github.com/) you can also confirm the file was built by this repository's
release workflow:

```powershell
gh attestation verify .\AutoTypeExpress-2.1.0-win64.zip --repo pnilaveni/auto_typing_with_speed
```

## How to use

1. Paste or type your text into the editor (or click the folder icon to open a text file).
2. Choose a preset, or set the **typing delay**, **start delay** and **repeat count**.
3. Click **Start typing** (or press `Ctrl+Enter`).
4. During the countdown, click into the window where the text should go.
5. Watch the progress bar. Use **Pause/Resume**, **Stop**, or the global hotkeys at any time.

After a pause, typing resumes following a short countdown (3 seconds by default) so you can click
back into the destination window.

| Setting | What it does |
| --- | --- |
| Typing delay | Time between keystrokes, 1–5000 ms. The hint shows the approximate words per minute. |
| Start delay | Countdown before typing starts, 0–120 s. |
| Repeat count | Types the text this many times (1–10,000). |
| Speed variation | Randomly varies each delay by up to this percentage. |
| Press Enter between repeats | Adds a line break between repetitions. |
| Skip indentation after new lines | For code editors that auto-indent, to avoid doubled indentation. |
| Pause if the destination window changes | Recommended. Pauses instead of typing into another window. |
| Minimise this window when typing starts | Hands focus back to the previous window when you start. |
| Remember text between sessions | Saves your text unencrypted in the settings file. Off by default. |
| Emergency stop / Pause hotkeys | Choose from a few combinations that rarely conflict with other apps. |

Settings are stored in `settings.json` (logs are in the `logs` folder next to it):
`%APPDATA%\AutoType Express` on Windows, `~/Library/Application Support/AutoType Express` on
macOS and `~/.config/autotype-express` on Linux. Use **ⓘ → Open settings folder** to find them.

## Testing and known limitations

**How 2.1.0 was tested**

| Where | What |
| --- | --- |
| Physical PC: Windows 11 | Hands-on testing of version 2.0.0: typing into Notepad and Excel, hotkeys, focus protection and the Dummy Text. The 2.1.0 build passed its self-test there. |
| Virtual desktops in GitHub Actions: Windows Server 2025, macOS 15 (Apple silicon and Intel), Ubuntu with a bare X server and with a full XFCE desktop (x86-64 and ARM64) | Automated end-to-end tests with real OS keystrokes on every release build: Unicode and emoji, the complete Dummy Text, repeats, typing speed, pause/resume and emergency stop through the global hotkeys, the focus-change pause, and all packages started on each system. |
| Physical Macs, physical Linux PCs, Raspberry Pi | **Not yet tested.** Automated tests on virtual machines are not the same as real hardware, real keyboards and third-party apps. |

**Known limitations**

* **Unsigned builds.** Windows may show a SmartScreen warning. The macOS app is not notarized,
  so macOS blocks the first launch until you choose **Open Anyway**. Verify downloads with
  `SHA256SUMS.txt` and the provenance attestation.
* **Linux Wayland sessions are not supported.** Use an X11 session.
* **macOS timing.** On the virtual Macs used for testing, macOS slept about twice as long as
  requested, so typing with delays under about 50 ms ran slower than set. The text is still
  typed exactly.
* **macOS window switching.** Keystrokes are delivered only to the app you started typing
  into, so switching to another app while typing cannot send that app any keystrokes; typing
  pauses until you resume. (Before this fix, keystrokes already in flight could reach the other
  app: up to three were seen on a virtual Intel Mac.) Automated tests on virtual Macs confirm
  it; real third-party apps on physical Macs are not tested yet. Switching between two windows
  of the **same** app can still let a keystroke that was already sent arrive in the other window
  of that app, so pause first.
* **Secure input fields and elevated windows.** macOS blocks typing while a password field has
  focus (Secure Input). Windows blocks typing into apps running as administrator unless
  AutoType Express runs as administrator too.

Details for each platform: [docs/PLATFORMS.md](docs/PLATFORMS.md).

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for: nothing gets typed, text goes into
an administrator window, characters missing or out of order in some apps, hotkeys not working,
doubled indentation in code editors, and antivirus or SmartScreen warnings.

## Run from source

Requires Python 3.12 or newer on Windows, macOS or Linux.

```powershell
git clone https://github.com/pnilaveni/auto_typing_with_speed.git
cd auto_typing_with_speed
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements/runtime.txt
$env:PYTHONPATH = "src"
python -m autotype_express
```

On macOS and Linux use `python3 -m venv .venv`, `source .venv/bin/activate` and
`export PYTHONPATH=src`. `requirements/runtime.txt` covers all three platforms for Python 3.14.
On other Python versions, use `python -m pip install -e .` instead.

To build the executables yourself, see [docs/BUILDING.md](docs/BUILDING.md).

## Demo video or GIF

Instructions for recording a short demo (for example with ScreenToGif or the Xbox Game Bar) are in
[docs/DEMO.md](docs/DEMO.md).

## Contributing

Bug reports, ideas and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md).
Report security problems privately as described in [SECURITY.md](SECURITY.md).

## Responsible use

AutoType Express types only what you put in the editor, into the window you choose. Do not use it
where automated input is prohibited, for example in online exams, games with anti-cheat rules,
or services whose terms forbid automation.

## License

AutoType Express is published by [ClientsDemos](https://www.clientsdemos.com).

Copyright © 2026 ClientsDemos, for the code and assets ClientsDemos created. Earlier code and
assets remain copyright © 2024–2026 of their authors, the AutoType Express contributors (see the
Git history and the GitHub contributors page).

AutoType Express is free software, licensed under the
[GNU General Public License v3.0](LICENSE). The builds for every platform include Qt for
Python (PySide6), licensed under the LGPL-3.0; see `THIRD-PARTY-NOTICES.txt` in the download.

Changes in each version are listed in the [changelog](CHANGELOG.md).
