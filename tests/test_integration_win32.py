"""End-to-end test that sends REAL keystrokes with SendInput into a window of this process.

Needs an interactive Windows desktop where the test window can take keyboard focus, so it is
excluded from the default run.  Run explicitly with:

    $env:AUTOTYPE_INTEGRATION = "1"; pytest -m integration

The focus-loss guard keeps keystrokes from reaching any other window: if focus moves away the
session pauses, the test stops it and is skipped.

The receiver is a Tk text widget. A Qt receiver is deliberately not used: Qt-based apps can
misplace characters typed right after an emoji (surrogate pair) when input arrives quickly - see
docs/TROUBLESHOOTING.md, "Known limitations".
"""

from __future__ import annotations

import os
import sys
import time

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(sys.platform != "win32", reason="Windows only"),
    pytest.mark.skipif(
        os.environ.get("AUTOTYPE_INTEGRATION") != "1",
        reason="sends real keystrokes; set AUTOTYPE_INTEGRATION=1 on an interactive desktop",
    ),
]

SAMPLES = [
    'Hello, wörld! ¿Qué tal? 日本語 👋🏽 😀 "quotes" & <tags> 50% off!\nSecond line\tTab end.',
    "Ελληνικά русский עברית e\u0301 👨\u200d👩\u200d👧 ~`!@#$^*()_+-={}[]|\\:;'<>,.?/",
]


@pytest.fixture(scope="module")
def tk_window():  # type: ignore[no-untyped-def]
    """One Tk window for the whole module (re-initialising Tcl repeatedly is unreliable)."""
    import tkinter as tk

    root = tk.Tk()
    root.title("AutoType Express integration test")
    widget = tk.Text(root, width=90, height=8, font=("Segoe UI", 11))
    widget.pack()
    yield root, widget
    root.destroy()


def _type_into_tk(tk_window, text: str, delay_ms: int) -> tuple[str, object]:  # type: ignore[no-untyped-def]
    from autotype_express.engine import SessionConfig, TypingSession
    from autotype_express.platform.win32 import SendInputKeyboard, Win32FocusTracker
    from tests.conftest import Recorder

    class AllowOwnWindow(Win32FocusTracker):
        def is_own_window(self, handle: int | None) -> bool:
            return False

    root, widget = tk_window
    widget.delete("1.0", "end")
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    widget.focus_set()
    tracker = AllowOwnWindow()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        root.update()
        hwnd = tracker.foreground()
        if hwnd and tracker.title(hwnd) == "AutoType Express integration test":
            break
        time.sleep(0.02)
    else:
        pytest.skip("test window could not take keyboard focus on this desktop")

    rec = Recorder()
    session = TypingSession(
        SessionConfig(text=text, char_delay_ms=delay_ms, start_delay_s=0.2, resume_delay_s=0),
        SendInputKeyboard(),
        tracker,
        rec,
    )
    session.start()
    deadline = time.monotonic() + 30
    while not rec.done.is_set() and time.monotonic() < deadline:
        if rec.paused.is_set():
            session.stop()
        root.update()
        time.sleep(0.005)
    session.stop()
    session.join(2)
    for _ in range(30):
        root.update()
        time.sleep(0.01)
    if rec.paused.is_set():
        pytest.skip("focus moved away from the test window during the run")
    return widget.get("1.0", "end-1c"), rec.result


@pytest.mark.parametrize("delay_ms", [5, 30])
@pytest.mark.parametrize("text", SAMPLES, ids=["mixed", "scripts-symbols"])
def test_sendinput_types_text_exactly(tk_window, text: str, delay_ms: int) -> None:  # type: ignore[no-untyped-def]
    from autotype_express.engine import Outcome

    typed, result = _type_into_tk(tk_window, text, delay_ms)
    assert result is not None and result[0] is Outcome.COMPLETED, result  # type: ignore[index]
    assert typed == text
