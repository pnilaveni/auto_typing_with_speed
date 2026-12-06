<h1 align="center">
  <img src="src/autotype_express/assets/icon.png" width="72" alt=""><br>
  AutoType Express
</h1>

<p align="center">
  Type any text into any application at a speed you control.<br>
  Windows · macOS · Linux (X11)<br>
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
  pause/resume (default `Ctrl+Alt+F11`). `Esc` also stops typing while AutoType Express is focused.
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

## Download and install

**Latest version: 2.0.0 for Windows** ([release notes](https://github.com/pnilaveni/auto_typing_with_speed/releases/tag/v2.0.0))

| Download | |
| --- | --- |
| [**AutoTypeExpress-2.0.0-win64.zip**](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.0.0/AutoTypeExpress-2.0.0-win64.zip) | **Recommended.** Unzip and run `AutoTypeExpress.exe`. |
| [AutoTypeExpress-2.0.0-win64-portable.exe](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.0.0/AutoTypeExpress-2.0.0-win64-portable.exe) | Single file, no unzipping. |
| [SHA256SUMS.txt](https://github.com/pnilaveni/auto_typing_with_speed/releases/download/v2.0.0/SHA256SUMS.txt) | Checksums to verify the downloads. |

1. Download the ZIP above. All versions are on the
   [Releases page](https://github.com/pnilaveni/auto_typing_with_speed/releases).
2. Optional: verify the download (see [Verify your download](#verify-your-download)).
3. Right-click the ZIP, choose **Extract All…**, and run `AutoTypeExpress.exe` from the
   extracted folder. Keep the files in that folder together.

The single-file portable EXE is convenient but starts more slowly and is more likely to be flagged
by antivirus heuristics, because it unpacks itself into a temporary folder every time it starts.

> **Version 2.0.0 is not code-signed.** Unless a release says it is code-signed, the
> executables are **not signed**, and Windows may show *"Windows protected your PC"* or your
> antivirus may warn about a new, unsigned file. Only run files downloaded from this repository's
> Releases page, check the SHA-256 checksum, and read
> [Antivirus and code signing](docs/ANTIVIRUS-AND-SIGNING.md) for what to do.

**Requirements:** 64-bit Windows 10 or Windows 11. About 60 MB of disk space.

### macOS and Linux (planned for version 2.1.0)

* **macOS 13 or newer:** download `AutoTypeExpress-<version>-macos-arm64.dmg` (Apple silicon)
  or `-macos-x86_64.dmg` (Intel), drag the app to Applications, and allow it under
  **System Settings > Privacy & Security > Accessibility**. Unless the release notes say the app
  is notarized, macOS blocks the first launch; use **Open Anyway** in Privacy & Security.
* **Linux (x86-64, X11 session):** download the `.AppImage` (`chmod +x`, then run it) or the
  portable `.tar.gz`. **Wayland sessions are not supported:** Wayland does not let apps send
  keystrokes to other windows. Choose an X11 session such as "Ubuntu on Xorg" at login.

These packages are published once they have been tested on real Macs and Linux desktops.
Details, permissions and limitations: [docs/PLATFORMS.md](docs/PLATFORMS.md).

### Verify your download

Each release includes `SHA256SUMS.txt` and a GitHub build-provenance attestation.

```powershell
Get-FileHash .\AutoTypeExpress-2.0.0-win64.zip -Algorithm SHA256
```

Compare the result with the line for that file in `SHA256SUMS.txt`. With the
[GitHub CLI](https://cli.github.com/) you can also confirm the file was built by this repository's
release workflow:

```powershell
gh attestation verify .\AutoTypeExpress-2.0.0-win64.zip --repo pnilaveni/auto_typing_with_speed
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

Settings are stored in `%APPDATA%\AutoType Express\settings.json`; logs are in the `logs` folder
next to it. Use **ⓘ → Open settings folder** to find them.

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

AutoType Express is free software, licensed under the
[GNU General Public License v3.0](LICENSE). The Windows builds include Qt for Python (PySide6),
licensed under the LGPL-3.0; see `THIRD-PARTY-NOTICES.txt` in the download.

Changes in each version are listed in the [changelog](CHANGELOG.md).
