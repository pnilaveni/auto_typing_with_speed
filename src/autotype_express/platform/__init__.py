"""Operating-system integration (keyboard input, focus tracking, global hotkeys).

Each desktop has its own backend module, imported only on that desktop:

* ``win32``  - Windows: ``SendInput``, ``RegisterHotKey``.
* ``macos``  - macOS: Quartz event services, Carbon ``RegisterEventHotKey``. Needs the
  Accessibility permission to send keystrokes.
* ``x11``    - Linux and BSD X11 sessions: the XTEST extension, ``XGrabKey``.

Wayland sessions are detected and refused with an explanation: Wayland deliberately does not
let ordinary applications inject keystrokes into other applications (see docs/PLATFORMS.md).
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Callable, Mapping
from typing import Protocol

from autotype_express.text import KeyAction

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

WINDOWS = "windows"
MACOS = "macos"
X11 = "x11"
WAYLAND = "wayland"
UNKNOWN = "unknown"


class InputBlockedError(RuntimeError):
    """Raised when the OS refuses synthetic input (e.g. the target runs as administrator)."""


class InputUnavailableError(RuntimeError):
    """Raised when keystrokes cannot be sent at all on this desktop (with a user message)."""


class KeyboardBackend(Protocol):
    def send(self, action: KeyAction) -> None:
        """Send one keystroke action to the foreground window."""

    def modifiers_held(self) -> bool:
        """Return True while the user is physically holding Ctrl, Alt, Cmd or Win."""


class FocusTracker(Protocol):
    def foreground(self) -> int | None:
        """Return an opaque handle for the foreground window, or None if unknown."""

    def is_own_window(self, handle: int | None) -> bool:
        """Return True when ``handle`` belongs to this application."""

    def title(self, handle: int | None) -> str:
        """Return a human readable title for ``handle``."""


class HotkeyService(Protocol):
    failed: dict[str, str]

    def start(self) -> None:
        """Register the hotkeys. Problems are recorded in ``failed``, not raised."""

    def stop(self) -> None:
        """Unregister the hotkeys."""


class NullFocusTracker:
    """Focus tracker for platforms where focus cannot be observed: never reports changes."""

    def foreground(self) -> int | None:
        return None

    def is_own_window(self, handle: int | None) -> bool:
        return False

    def title(self, handle: int | None) -> str:
        return ""


def session_type(environ: Mapping[str, str] | None = None, platform: str | None = None) -> str:
    """Identify the desktop: ``windows``, ``macos``, ``x11``, ``wayland`` or ``unknown``."""
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    if plat == "win32":
        return WINDOWS
    if plat == "darwin":
        return MACOS
    kind = env.get("XDG_SESSION_TYPE", "").lower()
    if kind == "wayland" or (env.get("WAYLAND_DISPLAY") and kind != "x11"):
        return WAYLAND
    if kind == "x11" or env.get("DISPLAY"):
        return X11
    return UNKNOWN


WAYLAND_MESSAGE = (
    "This is a Wayland session. Wayland does not allow applications to type into other "
    "applications, and AutoType Express does not work around that protection.\n\n"
    "To use AutoType Express, log out and choose an X11 session at the login screen (for "
    'example "Ubuntu on Xorg"). See the Linux section of the documentation for details.'
)
UNKNOWN_MESSAGE = (
    "No supported desktop session was found (DISPLAY is not set). AutoType Express can type on "
    "Windows, macOS and Linux X11 sessions."
)


def default_backend() -> KeyboardBackend:
    kind = session_type()
    if kind == WINDOWS:
        from autotype_express.platform.win32 import SendInputKeyboard

        return SendInputKeyboard()
    if kind == MACOS:
        from autotype_express.platform.macos import QuartzKeyboard

        return QuartzKeyboard()
    if kind == X11:
        from autotype_express.platform.x11 import XTestKeyboard

        return XTestKeyboard()
    if kind == WAYLAND:
        raise InputUnavailableError(WAYLAND_MESSAGE)
    raise InputUnavailableError(UNKNOWN_MESSAGE)


def default_focus_tracker() -> FocusTracker:
    kind = session_type()
    if kind == WINDOWS:
        from autotype_express.platform.win32 import Win32FocusTracker

        return Win32FocusTracker()
    if kind == MACOS:
        from autotype_express.platform.macos import FrontmostAppTracker

        return FrontmostAppTracker()
    if kind == X11:
        from autotype_express.platform.x11 import X11FocusTracker

        return X11FocusTracker()
    return NullFocusTracker()


def create_hotkeys(bindings: dict[str, Callable[[], None]]) -> HotkeyService | None:
    """Global hotkeys for this desktop, or None where they are not available (Wayland)."""
    kind = session_type()
    if kind == WINDOWS:
        from autotype_express.platform.win32 import GlobalHotkeys

        return GlobalHotkeys(bindings)
    if kind == MACOS:
        from autotype_express.platform.macos import CarbonHotkeys

        return CarbonHotkeys(bindings)
    if kind == X11:
        from autotype_express.platform.x11 import X11Hotkeys

        return X11Hotkeys(bindings)
    return None


def modifier_names() -> tuple[str, str, str]:
    """Display names for Ctrl, Alt and the OS key on this platform."""
    if IS_MACOS:
        return ("Control", "Option", "Command")
    if IS_WINDOWS:
        return ("Ctrl", "Alt", "Win")
    return ("Ctrl", "Alt", "Super")


def timing_activity() -> contextlib.AbstractContextManager[object]:
    """Held while a typing session runs. On macOS it tells the system that precise timing is
    needed (App Nap and timer coalescing would otherwise slow typing down, for example while the
    window is minimised). Does nothing elsewhere."""
    if IS_MACOS:
        try:
            from autotype_express.platform.macos import user_initiated_activity

            return user_initiated_activity("Typing text")  # type: ignore[no-any-return,has-type,unused-ignore]
        except ImportError:
            pass
    return contextlib.nullcontext()


def permission_problem() -> str | None:
    """A user message when typing needs a permission that has not been granted yet."""
    if session_type() == MACOS:
        from autotype_express.platform.macos import accessibility_problem

        return accessibility_problem(prompt=False)
    return None
