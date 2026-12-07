"""End-to-end tests that send REAL keystrokes into windows of this process.

They use the platform's real backend: SendInput (Windows), Quartz events (macOS) or XTEST
(Linux X11), the real focus tracker and the real global hotkeys. Global hotkeys are pressed with
synthetic OS-level key events (SendInput, Quartz, XTEST), exactly as a keyboard would.

They need a desktop where the test window can take keyboard focus, so they are excluded from
the default run. Run explicitly with:

    AUTOTYPE_INTEGRATION=1 pytest -m integration

* Linux CI runs them twice: on a bare Xvfb display, and on Xvfb with a full XFCE session (the
  xfwm4 window manager, panel and settings daemon), which is what a desktop user has.
* macOS needs the Accessibility permission for the Python/terminal process; without it the
  tests are skipped (macOS silently drops events from untrusted processes).
* Wayland sessions are skipped: synthetic input is not allowed there.

Set ``AUTOTYPE_REQUIRE_FOCUS=1`` to fail, instead of skip, when the test window cannot take
keyboard focus, and ``AUTOTYPE_REQUIRE_WM=1`` to fail when no window manager is running (X11).

The focus-loss guard keeps keystrokes from reaching any other window: if focus moves away
unexpectedly the session pauses and the test stops it.

The receivers are Tk text widgets. A Qt receiver is deliberately not used: Qt-based apps can
misplace characters typed right after an emoji when input arrives quickly - see
docs/TROUBLESHOOTING.md, "Known limitations".
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from typing import Any

import pytest

from autotype_express import platform, settings, text
from autotype_express.engine import Outcome, PauseReason, SessionConfig, State, TypingSession
from tests.conftest import Recorder

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("AUTOTYPE_INTEGRATION") != "1",
        reason="sends real keystrokes; set AUTOTYPE_INTEGRATION=1 on an interactive desktop",
    ),
]

TITLE = "AutoType Express integration test"
DECOY_TITLE = "AutoType Express integration test - other window"
SAMPLES = [
    'Hello, wörld! ¿Qué tal? 日本語 👋🏽 😀 "quotes" & <tags> 50% off!\nSecond line\tTab end.',
    "Ελληνικά русский עברית é 👨‍👩‍👧 ~`!@#$^*()_+-={}[]|\\:;'<>,.?/",
]
LONG_ASCII = (
    "The quick brown fox jumps over the lazy dog. 0123456789 Pack my box with five dozen "
    "liquor jugs! "
) * 3
REQUIRE_FOCUS = os.environ.get("AUTOTYPE_REQUIRE_FOCUS") == "1"


def _skip_or_fail(reason: str) -> None:
    if REQUIRE_FOCUS:
        pytest.fail(reason)
    pytest.skip(reason)


# --------------------------------------------------------------------------- desktop helpers
def _macos_activate_this_app() -> None:
    """Make this (Python/Tk) process the active application, as clicking its window would.

    Uses the public AppKit API. Nothing about the system's security settings is changed.
    """
    try:
        from AppKit import NSApplication  # type: ignore[import-not-found]
    except ImportError:
        return
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)


def _macos_diagnostics() -> str:
    """Which app and windows are in front (owner names and process ids only)."""
    try:
        import Quartz  # type: ignore[import-not-found]
        from AppKit import NSWorkspace  # type: ignore[import-not-found]
    except ImportError:
        return "Quartz/AppKit not available"
    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    lines = [
        f"our pid {os.getpid()}",
        f"frontmost app {front.localizedName() if front else None} "
        f"(pid {front.processIdentifier() if front else None})",
    ]
    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    windows = list(Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or [])
    normal = [w for w in windows if int(w.get("kCGWindowLayer", 1)) == 0]
    lines.append(f"{len(windows)} on-screen windows, {len(normal)} at layer 0 (front first):")
    for info in normal[:6]:
        lines.append(
            f"window {info.get('kCGWindowNumber')} layer {info.get('kCGWindowLayer')} "
            f"owner {info.get('kCGWindowOwnerName')} pid {info.get('kCGWindowOwnerPID')}"
        )
    return "; ".join(lines)


def _x11_wrapper(toplevel: Any) -> int:
    """The X11 client window of a Tk toplevel (Tk wraps each toplevel in a wrapper window)."""
    from Xlib import display  # type: ignore[import-untyped]

    d = display.Display()
    try:
        return int(d.create_resource_object("window", toplevel.winfo_id()).query_tree().parent.id)
    finally:
        d.close()


def _x11_set_pid(toplevel: Any) -> None:
    from Xlib import Xatom, display  # type: ignore[import-untyped]

    d = display.Display()
    try:
        window = d.create_resource_object("window", _x11_wrapper(toplevel))
        window.change_property(d.intern_atom("_NET_WM_PID"), Xatom.CARDINAL, 32, [os.getpid()])
        d.sync()
    finally:
        d.close()


def _x11_request_activation(toplevel: Any) -> None:
    """Ask the window manager to activate a window (EWMH _NET_ACTIVE_WINDOW, as a pager does)."""
    from Xlib import X, display  # type: ignore[import-untyped]
    from Xlib.protocol import event  # type: ignore[import-untyped]

    d = display.Display()
    try:
        root = d.screen().root
        window = d.create_resource_object("window", _x11_wrapper(toplevel))
        message = event.ClientMessage(
            window=window,
            client_type=d.intern_atom("_NET_ACTIVE_WINDOW"),
            data=(32, [2, X.CurrentTime, 0, 0, 0]),
        )
        root.send_event(message, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
    finally:
        d.close()


def x11_window_manager() -> str | None:
    """Name of the running EWMH window manager, or None (bare X server)."""
    from Xlib import display  # type: ignore[import-untyped]

    d = display.Display()
    try:
        root = d.screen().root
        check = root.get_full_property(d.intern_atom("_NET_SUPPORTING_WM_CHECK"), 0)
        if check is None or not check.value:
            return None
        wm = d.create_resource_object("window", int(check.value[0]))
        name = wm.get_full_property(d.intern_atom("_NET_WM_NAME"), 0)
        value = name.value if name is not None else b"unknown"
        return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
    finally:
        d.close()


def _activate(toplevel: Any, widget: Any) -> None:
    kind = platform.session_type()
    toplevel.deiconify()
    toplevel.lift()
    if kind == platform.MACOS:
        _macos_activate_this_app()
    toplevel.focus_force()
    widget.focus_set()
    if kind == platform.WINDOWS:
        import ctypes

        ctypes.windll.user32.SetForegroundWindow(int(toplevel.wm_frame(), 16))
    elif kind == platform.X11:
        _x11_request_activation(toplevel)
    toplevel.update()


def _wait_for(root: Any, condition: Callable[[], bool], seconds: float, tick: float = 0.01) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        if condition():
            return True
        time.sleep(tick)
    root.update()
    return condition()


def _settle(root: Any, seconds: float = 0.5) -> None:
    """Let queued keystrokes reach the widget."""
    _wait_for(root, lambda: False, seconds)


def _press_hotkey(combo: str) -> None:
    """Press and release a key combination at the OS input level, like a physical keyboard."""
    from autotype_express.platform import hotkeys

    kind = platform.session_type()
    if kind == platform.WINDOWS:
        import ctypes

        from autotype_express.platform.win32 import parse_hotkey

        mods, vk = parse_hotkey(combo)
        mod_keys = [k for bit, k in ((2, 0x11), (1, 0x12), (4, 0x10), (8, 0x5B)) if mods & bit]
        user32 = ctypes.windll.user32
        keyup = 0x0002
        for key in mod_keys:
            user32.keybd_event(key, 0, 0, 0)
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, keyup, 0)
        for key in reversed(mod_keys):
            user32.keybd_event(key, 0, keyup, 0)
    elif kind == platform.MACOS:
        import Quartz  # type: ignore[import-not-found]

        mods, code = hotkeys.mac_hotkey_codes(combo)
        flags = 0
        for bit, flag in (
            (0x1000, Quartz.kCGEventFlagMaskControl),
            (0x0800, Quartz.kCGEventFlagMaskAlternate),
            (0x0200, Quartz.kCGEventFlagMaskShift),
            (0x0100, Quartz.kCGEventFlagMaskCommand),
        ):
            if mods & bit:
                flags |= flag
        # Like a physical keyboard: modifier keys down, the key, then modifiers up, each event
        # carrying the modifier state from the HID system event source.
        source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        mod_keys = [
            (key, flag)
            for bit, key, flag in (
                (0x1000, 0x3B, Quartz.kCGEventFlagMaskControl),
                (0x0800, 0x3A, Quartz.kCGEventFlagMaskAlternate),
                (0x0200, 0x38, Quartz.kCGEventFlagMaskShift),
                (0x0100, 0x37, Quartz.kCGEventFlagMaskCommand),
            )
            if mods & bit
        ]

        def post(keycode: int, down: bool, state: int, kind: int | None = None) -> None:
            event = Quartz.CGEventCreateKeyboardEvent(source, keycode, down)
            if kind is not None:
                Quartz.CGEventSetType(event, kind)
            Quartz.CGEventSetFlags(event, state)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            time.sleep(0.01)

        state = 0
        for key, flag in mod_keys:
            state |= flag
            post(key, True, state, Quartz.kCGEventFlagsChanged)
        if hotkeys.parse(combo).key.startswith("f"):
            flags |= Quartz.kCGEventFlagMaskSecondaryFn  # Mac keyboards set Fn on F1-F24
        post(code, True, flags)
        post(code, False, flags)
        for key, flag in reversed(mod_keys):
            state &= ~flag
            post(key, False, state, Quartz.kCGEventFlagsChanged)
    else:
        from Xlib import XK, X, display  # type: ignore[import-untyped]
        from Xlib.ext import xtest  # type: ignore[import-untyped]

        from autotype_express.platform.x11 import _HOTKEY_KEYSYMS

        parsed = hotkeys.parse(combo)
        mod_syms = {
            "ctrl": XK.XK_Control_L,
            "alt": XK.XK_Alt_L,
            "shift": XK.XK_Shift_L,
            "win": XK.XK_Super_L,
        }
        d = display.Display()
        try:
            mod_codes = [d.keysym_to_keycode(mod_syms[m]) for m in sorted(parsed.modifiers)]
            code = d.keysym_to_keycode(_HOTKEY_KEYSYMS.get(parsed.key) or ord(parsed.key))
            for key in mod_codes:
                xtest.fake_input(d, X.KeyPress, key)
            xtest.fake_input(d, X.KeyPress, code)
            xtest.fake_input(d, X.KeyRelease, code)
            for key in reversed(mod_codes):
                xtest.fake_input(d, X.KeyRelease, key)
            d.sync()
        finally:
            d.close()


# ---------------------------------------------------------------------------------- fixtures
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


class Desktop:
    """Two Tk windows of this process: the destination and an 'other application' window."""

    def __init__(self) -> None:
        import tkinter as tk

        self.root = tk.Tk()
        self.root.title(TITLE)
        self.widget = tk.Text(self.root, width=90, height=12)
        self.widget.pack()
        self.decoy = tk.Toplevel(self.root)
        self.decoy.title(DECOY_TITLE)
        self.decoy.geometry("+420+360")
        self.decoy_widget = tk.Text(self.decoy, width=50, height=6)
        self.decoy_widget.pack()
        if platform.session_type() == platform.WINDOWS:
            # Windows only: keeps the window above the runner's console. On macOS a top-most
            # window moves to a floating layer, which is not where a normal app window lives.
            self.root.attributes("-topmost", True)
        self.tracker = platform.default_focus_tracker()
        self.main_handle: int | None = None
        self.root.update()
        if platform.session_type() == platform.X11:
            # Tk does not set _NET_WM_PID (Qt, which the app uses, does). Without it the focus
            # tracker cannot tell that these windows belong to this process.
            _x11_set_pid(self.root)
            _x11_set_pid(self.decoy)

    def typed(self) -> str:
        return str(self.widget.get("1.0", "end-1c"))

    def decoy_typed(self) -> str:
        return str(self.decoy_widget.get("1.0", "end-1c"))

    def focus_main(self) -> None:
        """Give the destination window keyboard focus and remember its handle."""
        _settle(self.root, 0.3)  # keystrokes still in flight from a previous test
        self.widget.delete("1.0", "end")
        self.decoy_widget.delete("1.0", "end")
        _activate(self.root, self.widget)

        def ours() -> bool:
            handle = self.tracker.foreground()
            if (
                handle
                and self.tracker.is_own_window(handle)
                and (self.main_handle is None or handle == self.main_handle)
            ):
                return True
            # Bare Xvfb has no window manager, so there is no _NET_ACTIVE_WINDOW; Tk's own
            # focus is enough there because no other application runs on that display.
            return (
                platform.session_type() == platform.X11
                and x11_window_manager() is None
                and self.widget.focus_get() is self.widget
            )

        if not _wait_for(self.root, ours, 5):
            # One more attempt: re-show the window and activate again (a desktop can be slow to
            # reorder windows right after another test).
            self.root.withdraw()
            self.root.update()
            _activate(self.root, self.widget)
        if not _wait_for(self.root, ours, 5):
            detail = ""
            if platform.session_type() == platform.MACOS:
                detail = " - " + _macos_diagnostics()
            _skip_or_fail(f"test window could not take keyboard focus on this desktop{detail}")
        handle = self.tracker.foreground()
        if handle and self.tracker.is_own_window(handle):
            self.main_handle = handle

    def focus_decoy(self) -> bool:
        _activate(self.decoy, self.decoy_widget)

        def other() -> bool:
            handle = self.tracker.foreground()
            return bool(handle) and handle != self.main_handle

        return _wait_for(self.root, other, 5)

    def destroy(self) -> None:
        self.root.destroy()


@pytest.fixture(scope="module")
def desktop():  # type: ignore[no-untyped-def]
    """One Tk root for the whole module (re-initialising Tcl repeatedly is unreliable)."""
    d = Desktop()
    yield d
    d.destroy()


class AllowOwnWindow:
    """The receivers are this process's windows, so the 'never type into itself' guard is
    relaxed. Everything else (the real foreground window, focus-change detection) is real."""

    def __init__(self, tracker: Any) -> None:
        self._tracker = tracker

    def foreground(self) -> int | None:
        return self._tracker.foreground()  # type: ignore[no-any-return]

    def is_own_window(self, handle: int | None) -> bool:
        return False

    def title(self, handle: int | None) -> str:
        return self._tracker.title(handle)  # type: ignore[no-any-return]

    def owner_pid(self, handle: int | None) -> int | None:
        owner = getattr(self._tracker, "owner_pid", None)
        return owner(handle) if owner is not None else None


class TimedRecorder(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.typing_started: float | None = None
        self.finished_at: float | None = None

    def on_state(self, state: State, reason: PauseReason | None) -> None:
        if state is State.TYPING and self.typing_started is None:
            self.typing_started = time.monotonic()
        super().on_state(state, reason)

    def on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
        self.finished_at = time.monotonic()
        super().on_finished(outcome, message, typed)


def _run(
    backend: Any,
    desktop: Desktop,
    config: SessionConfig,
    *,
    on_tick: Callable[[TypingSession, TimedRecorder], None] | None = None,
    timeout: float = 120,
    allow_pause: bool = False,
) -> TimedRecorder:
    """Type ``config.text`` into the destination window and wait until the session ends."""
    desktop.focus_main()
    rec = TimedRecorder()
    session = TypingSession(config, backend, AllowOwnWindow(desktop.tracker), rec)
    session.start()
    deadline = time.monotonic() + timeout
    unexpected_pause = False
    try:
        while not rec.done.is_set() and time.monotonic() < deadline:
            if on_tick is not None:
                on_tick(session, rec)
            if rec.paused.is_set() and not allow_pause:
                unexpected_pause = True
                session.stop()
            desktop.root.update()
            time.sleep(0.005)
    finally:
        # Also when an assertion fails above: a running session would block the next test.
        session.stop()
        session.join(5)
    _settle(desktop.root)
    if unexpected_pause:
        _skip_or_fail("focus moved away from the test window during the run")
    assert rec.done.is_set(), "the typing session did not finish in time"
    return rec


def _hotkey_service(bindings: dict[str, Callable[[], None]]):  # type: ignore[no-untyped-def]
    service = platform.create_hotkeys(bindings)
    if service is None:
        pytest.skip("global hotkeys are not available on this desktop")
    service.start()
    return service


def _first_working(service: Any, candidates: tuple[str, ...]) -> str | None:
    for combo in candidates:
        if combo not in service.failed:
            return combo
    return None


# -------------------------------------------------------------------------------------- tests
def test_desktop_environment(record_property) -> None:  # type: ignore[no-untyped-def]
    """Records which desktop the run used (shown in the JUnit report)."""
    kind = platform.session_type()
    record_property("session", kind)
    record_property("platform", sys.platform)
    if kind == platform.X11:
        wm = x11_window_manager()
        record_property("window_manager", wm or "none")
        if os.environ.get("AUTOTYPE_REQUIRE_WM") == "1":
            assert wm, "a window manager was required for this run, but none is running"


@pytest.mark.parametrize("delay_ms", [5, 30])
@pytest.mark.parametrize("sample", SAMPLES, ids=["mixed", "scripts-symbols"])
def test_real_keystrokes_type_text_exactly(backend, desktop, sample: str, delay_ms: int) -> None:  # type: ignore[no-untyped-def]
    """Unicode (accents, CJK, RTL scripts), emoji with modifiers and ZWJ, symbols, Enter, Tab."""
    rec = _run(
        backend,
        desktop,
        SessionConfig(text=sample, char_delay_ms=delay_ms, start_delay_s=0.2, resume_delay_s=0),
    )
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    assert desktop.typed() == sample


def test_complete_dummy_text_typed_exactly(backend, desktop, record_property) -> None:  # type: ignore[no-untyped-def]
    """The full five-section Dummy Text (4,409 characters, 14 line breaks) arrives intact."""
    sample = text.dummy_text()
    assert len(sample) == text.DUMMY_TEXT_LENGTH
    rec = _run(
        backend,
        desktop,
        SessionConfig(text=sample, char_delay_ms=2, start_delay_s=0.2, resume_delay_s=0),
        timeout=300,
    )
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    typed = desktop.typed()
    record_property("dummy_text_chars_typed", len(typed))
    assert typed == sample


def test_repeats_with_enter_between(backend, desktop) -> None:  # type: ignore[no-untyped-def]
    unit = "Repeat ✓ 🙂 ü"
    rec = _run(
        backend,
        desktop,
        SessionConfig(
            text=unit,
            char_delay_ms=10,
            start_delay_s=0.2,
            repeat_count=3,
            newline_between_repeats=True,
            jitter_pct=40,
            resume_delay_s=0,
        ),
    )
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    assert desktop.typed() == "\n".join([unit] * 3)


def test_typing_speed_follows_the_delay(backend, desktop, record_property) -> None:  # type: ignore[no-untyped-def]
    delay_ms = 25
    sample = LONG_ASCII[:80]
    rec = _run(
        backend,
        desktop,
        SessionConfig(text=sample, char_delay_ms=delay_ms, start_delay_s=0.2, resume_delay_s=0),
    )
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    assert desktop.typed() == sample
    assert rec.typing_started is not None and rec.finished_at is not None
    elapsed = rec.finished_at - rec.typing_started
    expected = len(sample) * delay_ms / 1000
    record_property("speed_expected_s", round(expected, 3))
    record_property("speed_measured_s", round(elapsed, 3))
    record_property("chars_per_second", round(len(sample) / elapsed, 1))
    t0 = time.perf_counter()
    for _ in range(20):
        desktop.tracker.foreground()
    record_property("focus_check_ms", round((time.perf_counter() - t0) / 20 * 1000, 2))
    # Where the time goes (diagnostics only): sending one keystroke, and a 25 ms sleep on a
    # worker thread while the GUI thread keeps processing events, as during a session.
    import threading

    from autotype_express.text import ActionKind, KeyAction

    timings: dict[str, float] = {}

    def measure() -> None:
        t = time.perf_counter()
        for _ in range(10):
            time.sleep(0.025)
        timings["sleep_25ms_actual_ms"] = (time.perf_counter() - t) / 10 * 1000
        with platform.timing_activity():  # what a typing session holds
            t = time.perf_counter()
            for _ in range(10):
                time.sleep(0.025)
            timings["sleep_25ms_in_session_ms"] = (time.perf_counter() - t) / 10 * 1000
        t = time.perf_counter()
        for _ in range(10):
            backend.send(KeyAction(ActionKind.CHAR, "x"))
        timings["send_ms"] = (time.perf_counter() - t) / 10 * 1000

    worker = threading.Thread(target=measure)
    worker.start()
    while worker.is_alive():
        desktop.root.update()
        time.sleep(0.005)
    for key, value in timings.items():
        record_property(key, round(value, 2))
    assert elapsed >= expected * 0.95, f"typed too fast: {elapsed:.2f}s for {expected:.2f}s"
    assert elapsed <= expected * 2 + 1.5, f"typed too slowly: {elapsed:.2f}s for {expected:.2f}s"


def test_pause_and_resume_with_global_hotkey(backend, desktop, record_property) -> None:  # type: ignore[no-untyped-def]
    holder: dict[str, TypingSession] = {}

    def toggle() -> None:
        session = holder.get("session")
        if session is None:
            return
        if session.state is State.PAUSED:
            session.resume()
        else:
            session.pause()

    bindings = dict.fromkeys(settings.PAUSE_HOTKEYS, toggle)
    service = _hotkey_service(bindings)
    try:
        combo = _first_working(service, settings.PAUSE_HOTKEYS)
        if combo is None:
            pytest.fail(f"no pause hotkey could be registered: {service.failed}")
        record_property("pause_hotkey", combo)
        record_property("hotkeys_unavailable", repr(service.failed))
        sample = LONG_ASCII[:160]
        steps = {"pressed": 0.0, "paused_len": -1, "resumed": False}

        def tick(session: TypingSession, rec: TimedRecorder) -> None:
            holder["session"] = session
            typed = len(desktop.typed())
            if not steps["pressed"] and typed >= 20:
                _press_hotkey(combo)
                steps["pressed"] = time.monotonic()
            elif steps["pressed"] and not steps["resumed"] and rec.paused.is_set():
                assert (State.PAUSED, PauseReason.USER) in rec.states, rec.states
                _settle(desktop.root, 0.4)
                steps["paused_len"] = len(desktop.typed())
                _settle(desktop.root, 1.0)
                assert len(desktop.typed()) == steps["paused_len"], "typed while paused"
                _press_hotkey(combo)
                steps["resumed"] = True
            elif steps["pressed"] and not rec.paused.is_set():
                assert time.monotonic() - steps["pressed"] < 5, "the pause hotkey had no effect"

        rec = _run(
            backend,
            desktop,
            SessionConfig(text=sample, char_delay_ms=20, start_delay_s=0.2, resume_delay_s=0),
            on_tick=tick,
            allow_pause=True,
        )
    finally:
        service.stop()
    assert steps["resumed"], "the session was never paused by the hotkey"
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    assert 0 < steps["paused_len"] < len(sample)
    record_property("chars_before_pause", steps["paused_len"])
    assert desktop.typed() == sample


def test_emergency_stop_with_global_hotkey(backend, desktop, record_property) -> None:  # type: ignore[no-untyped-def]
    holder: dict[str, TypingSession] = {}

    def stop() -> None:
        session = holder.get("session")
        if session is not None:
            session.stop()

    service = _hotkey_service(dict.fromkeys(settings.STOP_HOTKEYS, stop))
    try:
        combo = _first_working(service, settings.STOP_HOTKEYS)
        if combo is None:
            pytest.fail(f"no stop hotkey could be registered: {service.failed}")
        record_property("stop_hotkey", combo)
        record_property("hotkeys_unavailable", repr(service.failed))
        sample = text.dummy_text()
        pressed: list[float] = []

        def tick(session: TypingSession, rec: TimedRecorder) -> None:
            holder["session"] = session
            if not pressed and len(desktop.typed()) >= 40:
                _press_hotkey(combo)
                pressed.append(time.monotonic())
            if pressed:
                assert time.monotonic() - pressed[0] < 5, "the stop hotkey had no effect"

        rec = _run(
            backend,
            desktop,
            SessionConfig(text=sample, char_delay_ms=10, start_delay_s=0.2, resume_delay_s=0),
            on_tick=tick,
        )
    finally:
        service.stop()
    assert pressed, "the stop hotkey was never pressed"
    assert rec.result is not None and rec.result[0] is Outcome.CANCELLED, rec.result
    assert rec.finished_at is not None
    record_property("stop_latency_s", round(rec.finished_at - pressed[0], 3))
    typed = desktop.typed()
    _settle(desktop.root, 1.0)
    assert desktop.typed() == typed, "keystrokes arrived after the emergency stop"
    record_property("chars_before_stop", len(typed))
    assert 40 <= len(typed) < len(sample)
    assert sample.startswith(typed)


def test_focus_change_pauses_and_nothing_reaches_the_other_window(
    backend, desktop, record_property
) -> None:  # type: ignore[no-untyped-def]
    sample = LONG_ASCII[:150]
    steps: dict[str, Any] = {"switched": False, "resumed": False, "len_at_pause": -1}

    def tick(session: TypingSession, rec: TimedRecorder) -> None:
        if desktop.main_handle is None:
            session.stop()
            return
        if not steps["switched"] and len(desktop.typed()) >= 25:
            steps["switched"] = True
            if not desktop.focus_decoy():
                session.stop()
                steps["switch_failed"] = True
        elif steps["switched"] and not steps["resumed"] and rec.paused.is_set():
            assert (State.PAUSED, PauseReason.FOCUS_LOST) in rec.states, rec.states
            _settle(desktop.root, 1.0)
            steps["len_at_pause"] = len(desktop.typed())
            steps["decoy_while_paused"] = desktop.decoy_typed()
            _activate(desktop.root, desktop.widget)
            if not _wait_for(
                desktop.root, lambda: desktop.tracker.foreground() == desktop.main_handle, 5
            ):
                session.stop()
                steps["switch_failed"] = True
                return
            steps["resumed"] = True
            session.resume()

    rec = _run(
        backend,
        desktop,
        SessionConfig(text=sample, char_delay_ms=30, start_delay_s=0.2, resume_delay_s=0),
        on_tick=tick,
        allow_pause=True,
    )
    if desktop.main_handle is None:
        _skip_or_fail("this desktop does not report which window is active")
    if steps.get("switch_failed"):
        _skip_or_fail("the other test window could not be activated on this desktop")
    record_property("chars_before_focus_change", steps["len_at_pause"])
    assert steps["resumed"], "typing did not pause when the other window became active"
    # The engine checks the focus before every keystroke. A keystroke the OS had already
    # accepted when the window changed can still be delivered to the new window (macOS routes
    # events asynchronously); at most that one may arrive there. Nothing after the switch.
    leaked = steps["decoy_while_paused"]
    record_property("chars_in_other_window", len(leaked))
    assert len(leaked) <= 1, f"keystrokes reached the other window: {leaked!r}"
    assert desktop.decoy_typed() == leaked, "keystrokes reached the other window after the pause"
    assert rec.result is not None and rec.result[0] is Outcome.COMPLETED, rec.result
    typed = desktop.typed()
    if leaked:
        k = steps["len_at_pause"]
        assert sample[k] == leaked and typed == sample[:k] + sample[k + 1 :]
    else:
        assert typed == sample


@pytest.mark.parametrize("combo", settings.PAUSE_HOTKEYS + settings.STOP_HOTKEYS)
def test_global_hotkey_reaches_the_qt_app(backend, combo: str, record_property) -> None:  # type: ignore[no-untyped-def]
    """The default hotkeys, registered inside a real Qt event loop (as in the app, in a separate
    process), fire when the key combination is pressed at the OS input level."""
    import json
    import subprocess  # nosec B404 - runs this test suite's own helper
    from pathlib import Path

    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path("src").resolve()), "."])}
    env.pop("QT_QPA_PLATFORM", None)  # the native window system, not the offscreen plugin
    probe = Path(__file__).with_name("hotkey_probe.py")
    proc = subprocess.Popen(  # nosec B603
        [sys.executable, str(probe), "20", combo],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    import queue
    import threading

    lines: queue.Queue[str] = queue.Queue()
    assert proc.stdout is not None
    stdout = proc.stdout
    threading.Thread(target=lambda: [lines.put(x) for x in stdout], daemon=True).start()

    def wait_for(prefix: str, seconds: float) -> str | None:
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            try:
                line = lines.get(timeout=left)
            except queue.Empty:
                return None
            if line.startswith(prefix):
                return line.strip()
        return None

    try:
        ready = wait_for("READY", 15)
        assert ready, "the probe did not start"
        failed = json.loads(ready.split(" ", 1)[1])
        record_property("registration_failed", repr(failed))
        if combo in failed:
            # The app reports this to the user and offers the other combinations.
            pytest.skip(f"{combo} is not available here: {failed[combo]}")
        time.sleep(1.0)
        _press_hotkey(combo)
        got = wait_for("HOTKEY", 5)
        assert got == f"HOTKEY {combo}", f"hotkey {combo} not received (got {got!r})"
    finally:
        proc.kill()
        proc.wait(5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ABI check")
def test_backend_is_sendinput_on_windows(backend) -> None:  # type: ignore[no-untyped-def]
    from autotype_express.platform.win32 import SendInputKeyboard

    assert isinstance(backend, SendInputKeyboard)


# ------------------------------------------------------------------ another app (separate process)
class DecoyApp:
    """A separate application (tests/decoy_app.py) that the user 'switches to' while typing."""

    def __init__(self) -> None:
        import queue
        import subprocess  # nosec B404 - runs this test suite's own helper
        import threading
        from pathlib import Path

        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path("src").resolve()), "."])}
        self.proc = subprocess.Popen(  # nosec B603
            [sys.executable, str(Path(__file__).with_name("decoy_app.py"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
        )
        self._lines: queue.Queue[str] = queue.Queue()

        def reader() -> None:
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                self._lines.put(line.strip())

        threading.Thread(target=reader, daemon=True).start()
        self.pid = 0

    def expect(self, root: Any, prefix: str, seconds: float = 10) -> str | None:
        """Wait for an output line starting with ``prefix`` while keeping ``root`` responsive."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            while not self._lines.empty():
                line = self._lines.get()
                if line.startswith(prefix):
                    return line[len(prefix) :].strip()
            root.update()
            time.sleep(0.01)
        return None

    def command(self, root: Any, command: str, reply: str) -> str | None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        return self.expect(root, reply)

    def focus(self, root: Any) -> bool:
        if platform.session_type() == platform.WINDOWS:
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(self.pid)  # let the child take focus
        return self.command(root, "focus", "FOCUSED") is not None

    def text(self, root: Any) -> str:
        import json

        value = self.command(root, "text", "TEXT")
        return str(json.loads(value)) if value is not None else ""

    def close(self) -> None:
        try:
            assert self.proc.stdin is not None
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(5)
        except Exception:  # best-effort cleanup
            self.proc.kill()


APP_SWITCHES = 6


def test_switching_to_another_app_sends_it_no_keystrokes(backend, desktop, record_property) -> None:  # type: ignore[no-untyped-def]
    """While typing, the user switches to another application several times. The engine pauses;
    keystrokes already in flight must not reach the other app. On macOS keystrokes are posted to
    the destination process (CGEventPostToPid), so not a single one may arrive there."""
    import json

    decoy = DecoyApp()
    try:
        pid = decoy.expect(desktop.root, "READY")
        if pid is None:
            _skip_or_fail("the other test application did not start")
        decoy.pid = int(pid or 0)
        leaks: list[str] = []
        lost: list[int] = []
        for _ in range(APP_SWITCHES):
            decoy.command(desktop.root, "clear", "CLEARED")
            sample = LONG_ASCII[:120]
            steps: dict[str, Any] = {"switched": False}

            def tick(
                session: TypingSession, rec: TimedRecorder, steps: dict[str, Any] = steps
            ) -> None:
                if desktop.main_handle is None:
                    session.stop()
                    return
                if not steps["switched"] and len(desktop.typed()) >= 20:
                    steps["switched"] = True
                    steps["typed_at_switch"] = len(desktop.typed())
                    ok = decoy.focus(desktop.root) and _wait_for(
                        desktop.root,
                        lambda: desktop.tracker.foreground() not in (None, desktop.main_handle),
                        5,
                    )
                    if not ok:
                        steps["switch_failed"] = True
                        session.stop()
                elif steps["switched"] and "leaked" not in steps and rec.paused.is_set():
                    _settle(desktop.root, 1.0)
                    steps["leaked"] = decoy.text(desktop.root)
                    steps["typed_at_pause"] = len(desktop.typed())
                    session.stop()

            _run(
                backend,
                desktop,
                SessionConfig(text=sample, char_delay_ms=30, start_delay_s=0.2, resume_delay_s=0),
                on_tick=tick,
                allow_pause=True,
            )
            if desktop.main_handle is None:
                _skip_or_fail("this desktop does not report which window is active")
            if steps.get("switch_failed"):
                _skip_or_fail("the other test application could not be activated on this desktop")
            assert "leaked" in steps, "typing did not pause when the other app became active"
            leaks.append(steps["leaked"])
            typed = desktop.typed()
            # Everything typed into the destination is a correct prefix of the text.
            assert sample.startswith(typed), (typed, sample)
            lost.append(max(0, steps["typed_at_switch"] - steps["typed_at_pause"]))
        record_property("app_switches", APP_SWITCHES)
        record_property("chars_in_other_app", sum(len(x) for x in leaks))
        record_property("chars_in_other_app_per_switch", json.dumps(leaks))
        if platform.session_type() == platform.MACOS:
            assert all(x == "" for x in leaks), f"keystrokes reached the other app: {leaks!r}"
        else:
            assert all(len(x) <= 1 for x in leaks), f"keystrokes reached the other app: {leaks!r}"
    finally:
        decoy.close()
