# Troubleshooting

## Nothing is typed

- Click **Start typing**, then click into the destination window **before the countdown ends**.
  If AutoType Express itself is still the active window when typing starts, it pauses and says so;
  click into the destination window and press the pause/resume hotkey (default `Ctrl+Alt+F11`, `Ctrl+Shift+F11` on Linux).
- Make sure the destination has a text cursor (click inside the text field).
- The status shows **Paused** if you switched windows during typing. Click back into the
  destination window and press **Resume** or the pause/resume hotkey.

## "Windows blocked the keystrokes" or text does not reach an administrator window

Windows does not allow a normal program to send keystrokes to programs running as administrator
(User Interface Privilege Isolation). Either run the destination program normally, or, only if you
understand the risk, start AutoType Express with **Run as administrator**. Keystrokes are also
blocked on the lock screen, UAC prompts and other secure desktops; this is intentional in Windows.

## Characters are missing, doubled or out of order

- Increase the **typing delay**. Some applications (web pages with heavy scripts, remote desktop
  and VM consoles, terminals, games) cannot keep up with very fast input. 30–100 ms is a safe
  range for most of them. Below 50 ms the app shows a reminder under the delay setting.
- **Windows 11 Notepad** is one of the slowest receivers. It processes typed input asynchronously
  and loses or reorders characters when they arrive quickly, even real key presses. Measured on
  Windows 11 with Notepad's 2026 release, using a mixed sample of accents, several scripts, emoji
  and line breaks:

  | Delay | Windows 11 Notepad | Excel (for comparison) |
  | --- | --- | --- |
  | 2 ms | not tested | one emoji split into an unreadable character |
  | 10–30 ms | text garbled (characters repeated, dropped or reordered) | correct at 10 ms |
  | 50–70 ms | plain text correct; occasionally an emoji or the character after a line break is lost | correct |
  | 100 ms | correct | correct |

  Waiting for Notepad between keystrokes does not help, because the losses happen inside Notepad
  after it has accepted the input. Use **100 ms** (or the *Careful* preset) for Notepad.
- Remote desktop, Citrix and virtual machine consoles may convert characters through the remote
  keyboard layout. Very unusual characters may not arrive correctly there.
- **Known limitation, emoji in Qt-based apps:** applications built with Qt can place an emoji in
  the wrong position when it arrives quickly after other characters (observed with Qt 6.12
  receivers in testing). The keystrokes are sent in the correct order; other applications receive
  them correctly. Typing more slowly does not always help on the first CJK or emoji character in a
  newly started Qt application. If this affects you, type emoji separately or paste them.

## Code editors double the indentation

Many code editors indent new lines automatically. Turn on **Skip indentation after new lines** so
only the editor's own indentation is used. Some editors also auto-close brackets and quotes; turn
that editor feature off while typing code.

## The hotkeys do not work

- The status bar shows a message if another program already uses the chosen hotkey. Pick a
  different combination in **Behaviour → Emergency stop / Pause / resume**.
- Hotkeys do not work while an administrator window is in the foreground (see above).
- `Esc` stops typing only while AutoType Express is the active window; use the global emergency
  stop hotkey from other windows.

## Windows SmartScreen or antivirus warnings

See [Antivirus warnings and code signing](ANTIVIRUS-AND-SIGNING.md).

## "AutoType Express is already running"

Only one copy can run at a time. Starting it again brings the open window to the front; this
message appears only if that window cannot be found (for example when it is still starting). If it
crashed, start it again; a stale lock is cleared automatically.

## The window is off-screen or the settings look wrong

Use **ⓘ → Restore default settings**, or close the app and delete
`%APPDATA%\AutoType Express\settings.json`. A damaged settings file is renamed to
`settings.json.bad` automatically and defaults are used.

## Reporting a problem

Open an [issue](https://github.com/pnilaveni/auto_typing_with_speed/issues/new/choose) and
include your Windows version, the AutoType Express version (status bar), the destination
application, and the relevant part of `%APPDATA%\AutoType Express\logs\autotype-express.log`.
The log never contains the text you type.
