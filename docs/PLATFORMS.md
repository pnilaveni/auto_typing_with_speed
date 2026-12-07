# Platforms: Windows, macOS and Linux

> **Status:** Windows is the tested release platform. The macOS and Linux builds (2.1.0) are
> **previews**: automated real-keystroke tests pass on virtual machines, but physical-device
> testing is still outstanding.

AutoType Express uses one user interface and one typing engine on every platform. Only the
small part that talks to the operating system is different:

| | Windows | macOS | Linux (X11) | Linux (Wayland) |
| --- | --- | --- | --- | --- |
| Keystrokes | `SendInput` with `KEYEVENTF_UNICODE` | Quartz `CGEventPost` with a Unicode string | XTEST (`python-xlib`) | **Not supported** (see below) |
| Global hotkeys | `RegisterHotKey` | Carbon `RegisterEventHotKey` | `XGrabKey` | Not available |
| Focus-change pause | foreground window handle | frontmost window/app (`CGWindowListCopyWindowInfo`) | `_NET_ACTIVE_WINDOW` | Not available |
| Permission needed | none (no admin) | **Accessibility** | none | n/a |
| Package | ZIP (+ one-file EXE) | DMG with `AutoType Express.app` (arm64 and Intel) | AppImage and portable `tar.gz` (x86-64 and ARM64) | n/a |

The code is in `src/autotype_express/platform/` (`win32.py`, `macos.py`, `x11.py`, `hotkeys.py`);
`platform/__init__.py` picks the backend at run time. Every platform keeps the same safety
features: the focus-change pause, the "never type into its own window" guard, waiting while a
modifier key is held, and the emergency-stop hotkey.

AutoType Express never asks for more access than it needs, and it does not try to get around a
desktop's security restrictions. Where a platform does not allow synthetic keystrokes, the app
says so and does not type.

---

## macOS

**Requirements:** macOS 13 Ventura or newer. Download the DMG for your Mac: `macos-arm64` for
Apple silicon (M1 and later), `macos-x86_64` for Intel Macs.

### Install and first launch

1. Open the DMG and drag **AutoType Express** to **Applications**.
2. Open it from Applications.
   * **Notarized release** (the release notes say so): it opens normally after a one-time
     "downloaded from the internet" confirmation.
   * **Not notarized** (signed ad hoc, which is the default when no Apple Developer ID is
     configured): macOS says it cannot check the app for malicious software. Open
     **System Settings > Privacy & Security**, scroll to *Security*, click **Open Anyway** next
     to the AutoType Express message, then confirm. Only do this for a file you downloaded from
     this repository's Releases page and whose SHA-256 checksum you verified.

### Accessibility permission (required for typing)

macOS only delivers synthetic keystrokes from apps you have allowed to control your computer.
The first time you press **Start**, AutoType Express asks macOS to show the permission prompt.

1. Open **System Settings > Privacy & Security > Accessibility**.
2. Turn on **AutoType Express** (use **+** to add it from Applications if it is not listed).
3. Press **Start** again. No restart is needed.

Until permission is granted the app shows *Action needed* and refuses to start, instead of
"typing" keystrokes that macOS would silently discard.

* **After updating the app** (especially an ad-hoc-signed build), macOS may treat it as a new
  app: the switch looks on but typing is refused. Select AutoType Express in the list, remove it
  with **–**, and add it again.
* **Running from source** (`python -m autotype_express`): the permission belongs to the app that
  started Python - Terminal, iTerm or your IDE - so grant it to that app.
* Global hotkeys (`RegisterEventHotKey`) do **not** need any permission, and the app never
  monitors your keyboard. `Pause` does not exist on Mac keyboards, so the alternative hotkeys
  that use it are skipped; the defaults are `Control+Option+Esc` (stop) and `Control+Option+F11`
  (pause/resume). On many Mac keyboards the F keys need `fn`.

### Secure Input

When a password field is focused, or a terminal has *Secure Keyboard Entry* turned on, macOS
enables *Secure Input* and blocks synthetic keystrokes to every app. AutoType Express checks
for this before every keystroke; if it is on, typing stops with an explanation instead of
sending keystrokes that would be lost. Close the password prompt or turn off Secure Keyboard
Entry, then start again. This protection is intentional and is not bypassed.

### Good to know

* **Switching windows while typing:** the app checks the front window before every keystroke
  and pauses when it changes. macOS delivers keystrokes asynchronously, so with the system input
  stream a keystroke still in flight could reach the newly active app (up to three were seen on
  a virtual Intel Mac). Since 2.1.0 every keystroke is posted to the destination app's process
  (`CGEventPostToPid`), so another app cannot receive any of them. The CI test switches to a
  separate app six times while typing and requires zero keystrokes there. Within one app,
  macOS routes keys to that app's active window, so switching between two windows of the
  **same** app can still let an in-flight keystroke land in the other window; pause first.
  Physical Macs and real third-party apps have not been tested with this delivery method yet.
* **Speed:** while typing, the app asks macOS for precise timers (a user-initiated activity
  and a user-interactive typing thread) so App Nap does not slow it down. On the virtual Macs
  used for automated testing, macOS still slept about twice as long as requested, so at very
  short delays (under about 50 ms) typing can be slower than the delay shown.

### Signing and notarization (maintainers)

The release workflow signs and notarizes the app only when these are configured in the
repository (Settings > Secrets and variables > Actions, `release` environment):

| Name | Kind | Value |
| --- | --- | --- |
| `MACOS_SIGNING_IDENTITY` | variable | `Developer ID Application: <Name> (<TEAMID>)` |
| `MACOS_CERTIFICATE_P12` | secret | the Developer ID Application certificate + key, `.p12`, base64-encoded |
| `MACOS_CERTIFICATE_PASSWORD` | secret | password of the `.p12` |
| `APPLE_ID`, `APPLE_TEAM_ID` | secrets | Apple account and team used for notarization |
| `APPLE_APP_PASSWORD` | secret | an app-specific password for that Apple account |

With these set, PyInstaller signs every binary and the bundle with the hardened runtime and
a secure timestamp, using `packaging/macos/entitlements.plist`. Its single entitlement,
`allow-unsigned-executable-memory`, is needed by Python's `ctypes` callbacks; nothing else is
requested. The DMG is then signed, submitted with `notarytool`, stapled and checked with
`spctl`. A Developer ID requires a paid Apple Developer Program membership.

Without them the app is signed **ad hoc** by PyInstaller. That keeps the bundle intact (CI runs
`codesign --verify --deep --strict`), but it is **not** trusted by Gatekeeper and users must use
*Open Anyway*. Unsigned or ad-hoc-signed software is never described as warning-free.

---

## Linux

**Requirements:** an **X11 session** and one of:

| Package | Processor | Minimum system |
| --- | --- | --- |
| `linux-x86_64` | x86-64 (Intel/AMD) | glibc 2.35: Ubuntu 22.04+, Debian 12+, Fedora 36+ and similar |
| `linux-arm64` | 64-bit ARM, e.g. **Raspberry Pi 5** | glibc 2.39: Ubuntu 24.04+, Debian 13+, **Raspberry Pi OS 13 (Trixie)** 64-bit |

The ARM64 package does **not** run on Raspberry Pi OS 12 (Bookworm, glibc 2.36): the Qt for
Python libraries for ARM64 Linux are built for glibc 2.39 and newer. On Bookworm, run from
source instead (see the README) or upgrade to Trixie. 32-bit Raspberry Pi OS is not supported.

x86-64 builds are made on Ubuntu 22.04, ARM64 builds on Ubuntu 24.04. CI tests the packages on
a newer Ubuntu inside a full XFCE desktop session, and runs the real-keystroke tests on a bare
X server and in XFCE (x86-64 and ARM64).

**Raspberry Pi:** the ARM64 package is built and tested on GitHub's ARM64 (Neoverse) Linux
machines, not on a physical Raspberry Pi. Recent Raspberry Pi OS desktops start a Wayland
session (labwc) by default, where typing is not available (see below). If your image offers it,
switch to X11 with `sudo raspi-config` > *Advanced Options* > *Wayland* > *X11*, then reboot.

### AppImage (single file)

```sh
chmod +x AutoTypeExpress-<version>-linux-x86_64.AppImage
./AutoTypeExpress-<version>-linux-x86_64.AppImage
```

(Use the `linux-arm64` file on ARM64.)

The AppImage uses FUSE to mount itself. If FUSE is unavailable (some containers and minimal
systems), run it with `--appimage-extract-and-run`, or use the portable archive.

### Portable archive

```sh
tar -xzf AutoTypeExpress-<version>-linux-x86_64.tar.gz
./AutoTypeExpress/AutoTypeExpress
./AutoTypeExpress/install.sh   # optional: adds a menu entry and icon for the current user
```

`install.sh` writes only to `~/.local/share` and needs no root. To remove the entry, delete
`~/.local/share/applications/autotype-express.desktop` and
`~/.local/share/icons/hicolor/256x256/apps/autotype-express.png`.

Qt needs a few common system libraries that every desktop already has. On a minimal system:
`sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1 libfontconfig1`.

### X11

Typing uses the standard XTEST extension, which every X server provides. Characters that are
not on your keyboard layout (other scripts, emoji) are typed by briefly assigning them to a
spare key code, then restoring the keyboard map. Global hotkeys use `XGrabKey`; if another
program already uses the same combination, the app says so and you can change it in Settings.
Typing works in apps running natively under X11 and in XWayland apps, but only in an X11
session.

### Wayland: why typing is not available

Wayland compositors (GNOME, KDE Plasma, Sway, …) do not let an ordinary application send
keystrokes to other applications, read which window is focused, or register global hotkeys.
This is a deliberate security design, not a bug. When AutoType Express starts in a Wayland
session it shows *Action needed*, explains this, and does not type. This applies even when
`DISPLAY` is set for XWayland: XWayland only reaches X11 apps, not native Wayland windows, so
text would go to the wrong place or nowhere.

**What you can do today:** on the login screen, choose an X11 session (on Ubuntu, click the
gear icon and pick **Ubuntu on Xorg**) and use AutoType Express there.

AutoType Express does **not** use tools that get around Wayland by writing to `/dev/uinput`
(such as `ydotool`). They need root or membership of the `input` group, act as a
system-wide virtual keyboard, and bypass the compositor's protections.

**The approved route, for a future version:** the
[xdg-desktop-portal RemoteDesktop interface](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html)
lets an app ask the compositor for permission to send input. The user approves it in a system
dialog, and the compositor can remember that choice (`persist_mode`). Input then goes through
`NotifyKeyboardKeysym`, or through [libei](https://gitlab.freedesktop.org/libinput/libei) via
`ConnectToEIS`. It is supported by GNOME 46+ and KDE Plasma 6.1+. It is not implemented yet
because:

* it does not tell the app which window has focus, so the "pause when you switch windows"
  safety feature cannot work the same way;
* global hotkeys would need the separate GlobalShortcuts portal, which not every desktop has;
* each compositor version has to be tested.

Contributions are welcome; such a backend must keep the user's explicit approval in the loop.

---

## Windows

See the [README](../README.md) and [Antivirus and code signing](ANTIVIRUS-AND-SIGNING.md).
Windows needs no special permission, but it does not let a normal app type into a window that
runs as administrator (UIPI). See [Troubleshooting](TROUBLESHOOTING.md).
