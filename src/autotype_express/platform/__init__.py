"""Operating-system integration (keyboard input, focus tracking, global hotkeys)."""

from __future__ import annotations

import sys
from typing import Protocol

from autotype_express.text import KeyAction

IS_WINDOWS = sys.platform == "win32"


class InputBlockedError(RuntimeError):
    """Raised when the OS refuses synthetic input (e.g. the target runs as administrator)."""


class KeyboardBackend(Protocol):
    def send(self, action: KeyAction) -> None:
        """Send one keystroke action to the foreground window."""

    def modifiers_held(self) -> bool:
        """Return True while the user is physically holding Ctrl, Alt or Win."""


class FocusTracker(Protocol):
    def foreground(self) -> int | None:
        """Return an opaque handle for the foreground window, or None if unknown."""

    def is_own_window(self, handle: int | None) -> bool:
        """Return True when ``handle`` belongs to this application."""

    def title(self, handle: int | None) -> str:
        """Return a human readable title for ``handle``."""


class NullFocusTracker:
    """Focus tracker for platforms where focus cannot be observed: never reports changes."""

    def foreground(self) -> int | None:
        return None

    def is_own_window(self, handle: int | None) -> bool:
        return False

    def title(self, handle: int | None) -> str:
        return ""


def default_backend() -> KeyboardBackend:
    if not IS_WINDOWS:
        raise RuntimeError("Sending keystrokes is only supported on Windows.")
    from autotype_express.platform.win32 import SendInputKeyboard

    return SendInputKeyboard()


def default_focus_tracker() -> FocusTracker:
    if not IS_WINDOWS:
        return NullFocusTracker()
    from autotype_express.platform.win32 import Win32FocusTracker

    return Win32FocusTracker()
