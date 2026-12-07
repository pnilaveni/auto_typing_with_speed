# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.1.0] - 2026-12-06

macOS and Linux **preview** builds. Windows behaves as in 2.0.0. The macOS and Linux builds are
tested automatically on virtual machines but not yet on physical devices; see the README's
"Testing and known limitations".

### Added

- Branding: the tagline "Smart Typing Automation", a new About dialog (logo, version,
  publisher, copyright, clickable website, GitHub and GPL-3.0 links) and a small
  "© 2026 ClientsDemos" footer. Publisher, product and copyright details in the Windows
  version resource, the macOS app bundle and the Linux desktop entries.

- macOS support (13 Ventura or newer, Apple silicon and Intel): typing with Quartz keyboard
  events, a guided Accessibility permission check, Secure Input detection, global hotkeys with
  Carbon `RegisterEventHotKey`, and focus tracking. Packaged as a DMG containing
  `AutoType Express.app`; Developer ID signing and notarization in the release workflow when
  configured.
- Linux X11 support: typing through XTEST (any Unicode character, independent of the keyboard
  layout), `XGrabKey` global hotkeys and `_NET_ACTIVE_WINDOW` focus tracking. Packaged as an
  AppImage and a portable `tar.gz` with a desktop entry and a per-user `install.sh`.
- Linux ARM64 packages (AppImage and `tar.gz`) for 64-bit ARM systems such as the Raspberry Pi 5
  with Ubuntu 24.04+ or Raspberry Pi OS 13 (Trixie); they need glibc 2.39 or newer.
- Wayland sessions are detected and refused with an explanation instead of typing nowhere; see
  `docs/PLATFORMS.md` for the reasons and the xdg-desktop-portal route.
- `--gui-smoke-test SECONDS [--screenshot FILE]` command-line option that opens the real window,
  checks it and exits (used by CI on every platform).
- CI runs unit tests on Windows, macOS and Linux and native builds for every package.
  Real-keystroke end-to-end tests (complete Dummy Text, Unicode and emoji, repeats, typing
  speed, pause/resume and emergency stop through the real global hotkeys, and the focus-change
  pause) run on the Windows and macOS runners' desktops, on a bare X server and in a full XFCE
  desktop session (x86-64 and ARM64). The Linux packages are also started inside XFCE.
- Security checks: `pip-audit` on every operating system, CodeQL for the Python code and the
  workflows, in addition to bandit and the Defender scan.

### Fixed

- macOS: keystrokes are posted to the destination app's process (`CGEventPostToPid`) instead
  of the system input stream, so keystrokes still in flight when you switch to another app can
  no longer arrive there. Covered by a new real-keystroke test that switches to a separate app
  six times while typing.

### Changed

- Platform code moved behind a small backend interface (`autotype_express.platform`); the UI and
  typing engine are shared by all platforms.
- Lock files in `requirements/` are universal (one file for every platform).
- Settings on macOS are stored in `~/Library/Application Support/AutoType Express`.
- On Linux the default pause/resume hotkey is `Ctrl+Shift+F11`, and `Ctrl+Alt+F11` is not
  offered: X servers use `Ctrl+Alt+F1`-`F12` to switch to a text console, so it never reaches
  applications (found by the new end-to-end tests).
- The typing delay now includes the time needed to check the destination window and send the
  keystroke, so the configured speed is kept where those checks are slow (macOS).
- macOS: while typing, the app asks the system for precise timers (a user-initiated activity
  and a user-interactive typing thread), so App Nap does not slow typing down, for example when
  the window is minimised.
- If a hotkey is already used by the desktop or another app (for example XFCE uses
  `Ctrl+Alt+Esc` for xkill), the app now switches to the next free combination for that action
  and the status bar shows the hotkeys that are really active, or says that one is not
  available. Previously it showed the chosen combination even when it could not be registered.

## [2.0.0] - 2026-12-06

A complete rebuild of the application as **AutoType Express**.

### Added

- **Dummy text** button that fills the editor with a complete five-section sample (the standard
  Lorem Ipsum passage, Cicero's *de Finibus* 1.10.32 and 1.10.33 and H. Rackham's 1914
  translations), loaded from a bundled UTF-8 resource shared by all platforms. Undo with
  `Ctrl+Z`; disabled while typing.
- Modern Qt (PySide6) interface with light, dark and system themes, high-DPI support and a
  resizable layout.
- Text editor with live character, word and line counts; paste, clear and open text files
  (UTF-8, UTF-16 and Windows-1252).
- Pause/Resume and Reset, a progress bar and clear status messages.
- Global hotkeys for emergency stop (default `Ctrl+Alt+Esc`) and pause/resume
  (default `Ctrl+Alt+F11`), plus `Esc` and `Ctrl+Enter` inside the app.
- Built-in and user-defined presets; settings saved automatically.
- Optional speed variation, Enter between repeats, skip auto-indentation, minimise on start.
- Automatic pause when the destination window changes; the app never types into itself and waits
  while `Ctrl`, `Alt` or `Win` are held down.
- Single-instance protection (starting it again brings the open window to the front) and a log
  file in `%APPDATA%\AutoType Express\logs`.
- A reminder under the typing delay below 50 ms, because some apps (such as Windows 11 Notepad)
  lose characters at high speed; measured limits are in the troubleshooting guide.
- The window title bar follows the selected light or dark theme.
- Windows builds with version information, icon, publisher metadata, SHA-256 checksums and
  GitHub build-provenance attestations, produced by GitHub Actions.
- Automated tests, linting, type checking and security scanning in CI.

### Changed

- Keystrokes are sent with the Win32 `SendInput` API in Unicode mode instead of PyAutoGUI, so
  any character can be typed regardless of keyboard layout.
- The release is a one-folder ZIP by default (no self-extraction at start-up). No UPX
  compression is used.
- Dependencies are pinned with hashes, and rebuilding the same commit in the same environment
  gives byte-identical files.
- The executable is no longer stored in the Git repository; download it from Releases.

### Fixed

- The window no longer freezes during the start delay.
- Widgets are no longer updated from the typing thread (which could crash or hang the app).
- Invalid delay, speed or repeat values no longer crash the app; they are validated with clear
  messages.
- Accented letters, non-Latin scripts and emoji are typed instead of being dropped.
- The extra line break that was typed at the end of every repetition is gone.
- Stop now takes effect within about 50 ms, including during the start delay.
- Starting while a session was running could start a second, overlapping session.
- Unexpected errors are logged and reported instead of silently ending the app.

### Removed

- The PyAutoGUI dependency and the stored `auto_typing_with_speed.exe`.

## [1.0.0] - 2024-08-09

- Initial Tkinter version with typing speed, start delay and loop count.

[Unreleased]: https://github.com/pnilaveni/auto_typing_with_speed/compare/v2.1.0...HEAD
[2.1.0]: https://github.com/pnilaveni/auto_typing_with_speed/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/pnilaveni/auto_typing_with_speed/releases/tag/v2.0.0
[1.0.0]: https://github.com/pnilaveni/auto_typing_with_speed/tree/d0037cfc02cd92dcb6fa65c1a91a196a3e696b87
