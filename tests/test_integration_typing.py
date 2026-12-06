"""End-to-end test that sends REAL keystrokes into a window of this process.

Uses the platform's real backend: SendInput (Windows), Quartz events (macOS) or XTEST (Linux
X11). It needs a desktop where the test window can take keyboard focus, so it is excluded from
the default run. Run explicitly with:

    AUTOTYPE_INTEGRATION=1 pytest -m integration

* Linux CI runs it under Xvfb (an X server without a window manager).
* macOS needs the Accessibility permission for the Python/terminal process; without it the
  test is skipped (macOS silently drops events from untrusted processes).
* Wayland sessions are skipped: synthetic input is not allowed there.

The focus-loss guard keeps keystrokes from reaching any other window: if focus moves away the
session pauses, the test stops it and is skipped.

The receiver is a Tk text widget. A Qt receiver is deliberately not used: Qt-based apps can
misplace characters typed right after an emoji when input arrives quickly - see
docs/TROUBLESHOOTING.md, "Known limitations".
"""

from __future__ import annotations

import os
import sys
import time

import pytest

from autotype_express import platform

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("AUTOTYPE_INTEGRATION") != "1",
        reason="sends real keystrokes; set AUTOTYPE_INTEGRATION=1 on an interactive desktop",
    ),
]

TITLE = "AutoType Express integration test"
SAMPLES = [
    'Hello, wörld! ¿Qué tal? 日本語 👋🏽 😀 "quotes" & <tags> 50% off!\nSecond line\tTab end.',
    "Ελληνικά русский עברית é 👨‍👩‍👧 ~`!@#$^*()_+-={}[]|\\:;'<>,.?/",
]


@pytest.fixture(scope="module")
def backend():  # type: ignore[no-untyped-def]
    kind = platform.session_type()
    if kind not in (platform.WINDOWS, platform.MACOS, platform.X11):
        pytest.skip(f"no supported desktop for real keystrokes ({kind})")
    if kind == platform.MACOS:
        from autotype_express.platform import macos

        if not macos.accessibility_trusted(prompt=False):
            pytest.skip("macOS Accessibility permission not granted to this process")
    return platform.default_backend()


@pytest.fixture(scope="module")
def tk_window():  # type: ignore[no-untyped-def]
    """One Tk window for the whole module (re-initialising Tcl repeatedly is unreliable)."""
    import tkinter as tk

    root = tk.Tk()
    root.title(TITLE)
    widget = tk.Text(root, width=90, height=8)
    widget.pack()
    yield root, widget
    root.destroy()


def _focus_is_ours(tracker, widget) -> bool:  # type: ignore[no-untyped-def]
    handle = tracker.foreground()
    if handle and (tracker.is_own_window(handle) or tracker.title(handle) == TITLE):
        return True
    # Xvfb has no window manager, so there is no _NET_ACTIVE_WINDOW; Tk's own focus is enough
    # there because no other application is running on that display.
    return platform.session_type() == platform.X11 and widget.focus_get() is widget


def _type_into_tk(backend, tk_window, text: str, delay_ms: int) -> tuple[str, object]:  # type: ignore[no-untyped-def]
    from autotype_express.engine import SessionConfig, TypingSession
    from tests.conftest import Recorder

    root, widget = tk_window
    widget.delete("1.0", "end")
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    widget.focus_set()
    tracker = platform.default_focus_tracker()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        root.update()
        if _focus_is_ours(tracker, widget):
            break
        time.sleep(0.02)
    else:
        pytest.skip("test window could not take keyboard focus on this desktop")

    class AllowOwnWindow:
        """The receiver is our own window, so the 'never type into itself' guard is relaxed."""

        def foreground(self) -> int | None:
            return tracker.foreground()

        def is_own_window(self, handle: int | None) -> bool:
            return False

        def title(self, handle: int | None) -> str:
            return tracker.title(handle)

    rec = Recorder()
    session = TypingSession(
        SessionConfig(text=text, char_delay_ms=delay_ms, start_delay_s=0.2, resume_delay_s=0),
        backend,
        AllowOwnWindow(),
        rec,
    )
    session.start()
    deadline = time.monotonic() + 60
    while not rec.done.is_set() and time.monotonic() < deadline:
        if rec.paused.is_set():
            session.stop()
        root.update()
        time.sleep(0.005)
    session.stop()
    session.join(2)
    for _ in range(50):
        root.update()
        time.sleep(0.01)
    if rec.paused.is_set():
        pytest.skip("focus moved away from the test window during the run")
    return widget.get("1.0", "end-1c"), rec.result


@pytest.mark.parametrize("delay_ms", [5, 30])
@pytest.mark.parametrize("text", SAMPLES, ids=["mixed", "scripts-symbols"])
def test_real_keystrokes_type_text_exactly(backend, tk_window, text: str, delay_ms: int) -> None:  # type: ignore[no-untyped-def]
    from autotype_express.engine import Outcome

    typed, result = _type_into_tk(backend, tk_window, text, delay_ms)
    assert result is not None and result[0] is Outcome.COMPLETED, result  # type: ignore[index]
    assert typed == text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ABI check")
def test_backend_is_sendinput_on_windows(backend) -> None:  # type: ignore[no-untyped-def]
    from autotype_express.platform.win32 import SendInputKeyboard

    assert isinstance(backend, SendInputKeyboard)
