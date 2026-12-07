"""Cancellable typing engine.

The engine runs a single typing session on a background thread. It never touches the UI:
it reports through an :class:`EngineListener`, whose methods are called *from the worker
thread*. The Qt layer forwards those calls to the GUI thread with queued signals.

Guarantees:

* Only one session can run per process (``SessionActiveError`` otherwise).
* Stop is honoured within ~50 ms, including during the start countdown and long delays.
* Pause freezes the countdown or typing; resume restarts after a short countdown so the user
  can click back into the destination window.
* If the destination window loses focus, typing pauses instead of sending keys elsewhere.
* Any exception ends the session cleanly with ``Outcome.FAILED`` and a readable message.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from autotype_express.platform import (
    FocusTracker,
    InputBlockedError,
    KeyboardBackend,
    timing_activity,
)
from autotype_express.text import ENTER, KeyAction, PreparedText, prepare_text

log = logging.getLogger(__name__)

# Validation limits (also used by the UI to configure its controls).
MAX_TEXT_CHARS = 1_000_000
CHAR_DELAY_MS = (1, 5000)
START_DELAY_S = (0.0, 120.0)
RESUME_DELAY_S = (0.0, 30.0)
REPEAT_COUNT = (1, 10_000)
JITTER_PCT = (0, 100)

_TICK = 0.05  # maximum sleep slice; bounds stop/pause latency
_PROGRESS_INTERVAL = 1 / 30  # throttle progress callbacks to ~30 per second


class State(Enum):
    IDLE = "idle"
    COUNTDOWN = "countdown"
    TYPING = "typing"
    PAUSED = "paused"
    STOPPING = "stopping"


class Outcome(Enum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class PauseReason(Enum):
    USER = "user"
    FOCUS_LOST = "focus_lost"
    OWN_WINDOW = "own_window"


class ConfigError(ValueError):
    """Raised for invalid session settings; ``errors`` lists every problem found."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class SessionActiveError(RuntimeError):
    """Raised when starting a session while another one is running."""


@dataclass(frozen=True, slots=True)
class SessionConfig:
    text: str
    char_delay_ms: int = 50
    start_delay_s: float = 5.0
    repeat_count: int = 1
    jitter_pct: int = 0
    newline_between_repeats: bool = False
    skip_auto_indent: bool = False
    pause_on_focus_loss: bool = True
    resume_delay_s: float = 3.0

    def validate(self) -> list[str]:
        errors: list[str] = []

        def check_range(name: str, value: float, bounds: tuple[float, float], unit: str) -> None:
            lo, hi = bounds
            if isinstance(value, bool) or not isinstance(value, int | float) or value != value:
                errors.append(f"{name} must be a number.")
            elif not lo <= value <= hi:
                errors.append(f"{name} must be between {lo:g} and {hi:g} {unit}.")

        if not isinstance(self.text, str) or not self.text.strip():
            errors.append("Enter some text to type.")
        elif len(self.text) > MAX_TEXT_CHARS:
            errors.append(f"Text is too long (maximum {MAX_TEXT_CHARS:,} characters).")
        check_range("Typing delay", self.char_delay_ms, CHAR_DELAY_MS, "ms")
        check_range("Start delay", self.start_delay_s, START_DELAY_S, "seconds")
        check_range("Resume delay", self.resume_delay_s, RESUME_DELAY_S, "seconds")
        check_range("Repeat count", self.repeat_count, REPEAT_COUNT, "")
        check_range("Speed variation", self.jitter_pct, JITTER_PCT, "%")
        if isinstance(self.repeat_count, float) and not self.repeat_count.is_integer():
            errors.append("Repeat count must be a whole number.")
        return errors


class EngineListener:
    """Receives engine events. All methods are called on the worker thread."""

    def on_state(self, state: State, reason: PauseReason | None) -> None:
        """Session state changed."""

    def on_countdown(self, seconds_left: float) -> None:
        """Countdown tick (start or resume)."""

    def on_target(self, title: str) -> None:
        """The destination window was captured."""

    def on_progress(self, done: int, total: int, repeat: int, repeats: int) -> None:
        """Typing progress (throttled)."""

    def on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
        """Session ended. Called exactly once per session."""


class _CancelledError(Exception):
    pass


class TypingSession:
    """One typing run. Create, then :meth:`start`; control with pause/resume/stop."""

    _active_lock = threading.Lock()  # process-wide: prevents concurrent sessions

    def __init__(
        self,
        config: SessionConfig,
        backend: KeyboardBackend,
        focus: FocusTracker,
        listener: EngineListener | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        errors = config.validate()
        if errors:
            raise ConfigError(errors)
        self.config = config
        self.prepared: PreparedText = prepare_text(
            config.text, skip_auto_indent=config.skip_auto_indent
        )
        if not self.prepared.actions:
            raise ConfigError(["The text contains no characters that can be typed."])
        self._backend = backend
        self._focus = focus
        self._listener = listener or EngineListener()
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()  # noqa: S311  # nosec B311 - timing jitter, not security
        self._cancel = threading.Event()
        self._pause = threading.Event()
        self._state_lock = threading.Lock()
        self._state = State.IDLE
        self._thread: threading.Thread | None = None
        self._holds_lock = False
        self._target: int | None = None
        self._typed = 0
        self._last_progress = 0.0
        self._interruptions = 0  # pauses and modifier waits, for keystroke pacing
        self.finished = threading.Event()

    # ------------------------------------------------------------------ public control
    @property
    def state(self) -> State:
        with self._state_lock:
            return self._state

    @property
    def total_actions(self) -> int:
        extra = self.config.repeat_count - 1 if self.config.newline_between_repeats else 0
        return len(self.prepared.actions) * self.config.repeat_count + extra

    def start(self) -> None:
        if self._thread is not None:
            raise SessionActiveError("This session has already been started.")
        if not TypingSession._active_lock.acquire(blocking=False):
            raise SessionActiveError("Another typing session is already running.")
        self._holds_lock = True
        self._thread = threading.Thread(target=self._run, name="typing-worker", daemon=True)
        self._thread.start()

    def pause(self) -> None:
        if self.state in (State.COUNTDOWN, State.TYPING):
            self._pause.set()

    def resume(self) -> None:
        self._pause.clear()

    def stop(self) -> None:
        self._cancel.set()
        self._pause.clear()
        with self._state_lock:
            if self._state is not State.IDLE:
                self._state = State.STOPPING

    def join(self, timeout: float | None = None) -> bool:
        if self._thread is not None:
            self._thread.join(timeout)
            return not self._thread.is_alive()
        return True

    # ------------------------------------------------------------------ worker internals
    def _set_state(self, state: State, reason: PauseReason | None = None) -> None:
        with self._state_lock:
            if self._state is State.STOPPING and state is not State.IDLE:
                return
            self._state = state
        self._listener.on_state(state, reason)

    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise _CancelledError

    def _wait(self, seconds: float, *, countdown: bool = False) -> None:
        """Sleep for ``seconds`` in small slices; honours stop and (for typing) pause."""
        deadline = self._clock() + seconds
        last_reported: float | None = None
        while (remaining := deadline - self._clock()) > 0:
            self._check_cancel()
            if self._pause.is_set():
                if not countdown:
                    return  # the typing loop handles the pause at its next checkpoint
                # Freeze the countdown while paused, then continue where it left off.
                self._paused_wait(PauseReason.USER, resume_countdown=False)
                self._set_state(State.COUNTDOWN)
                deadline = self._clock() + remaining
                continue
            if countdown:
                shown = round(remaining, 1)
                if shown != last_reported:
                    self._listener.on_countdown(remaining)
                    last_reported = shown
            self._sleep(min(remaining, _TICK))
        if countdown:
            self._listener.on_countdown(0.0)

    def _countdown(self, seconds: float) -> None:
        if seconds <= 0:
            return
        self._set_state(State.COUNTDOWN)
        self._wait(seconds, countdown=True)

    def _paused_wait(self, reason: PauseReason, *, resume_countdown: bool = True) -> None:
        """Block while paused; on resume, run the resume countdown."""
        self._pause.set()
        self._interruptions += 1
        self._set_state(State.PAUSED, reason)
        while self._pause.is_set():
            self._check_cancel()
            self._sleep(_TICK)
        self._check_cancel()
        if resume_countdown:
            self._countdown(self.config.resume_delay_s)

    def _acquire_target(self) -> None:
        """Capture the destination window; pause if it is this application."""
        while True:
            self._check_cancel()
            hwnd = self._focus.foreground()
            if self._focus.is_own_window(hwnd):
                self._paused_wait(PauseReason.OWN_WINDOW)
                continue
            self._target = hwnd
            self._bind_target_process(hwnd)
            self._listener.on_target(self._focus.title(hwnd))
            return

    def _bind_target_process(self, handle: int | None) -> None:
        """Deliver keystrokes only to the destination's process, where the platform can.

        macOS routes posted keystrokes asynchronously: keys still in flight when the user switches
        windows would otherwise reach the newly active app. Backends that can address one process
        (``set_target_process``) and focus trackers that know a window's owner (``owner_pid``)
        opt in; elsewhere this does nothing.
        """
        bind = getattr(self._backend, "set_target_process", None)
        owner = getattr(self._focus, "owner_pid", None)
        if bind is not None and owner is not None:
            bind(owner(handle))

    def _checkpoint(self) -> None:
        """Run before each keystroke: handle stop, pause, focus changes and held modifiers."""
        self._check_cancel()
        if self._pause.is_set():
            self._paused_wait(PauseReason.USER)
            self._acquire_target()
            self._set_state(State.TYPING)
        if self.config.pause_on_focus_loss and self._target is not None:
            current = self._focus.foreground()
            if current != self._target:
                self._paused_wait(PauseReason.FOCUS_LOST)
                self._acquire_target()
                self._set_state(State.TYPING)
        # Never type while Ctrl/Alt/Win are held: keys would trigger shortcuts instead.
        while self._backend.modifiers_held():
            self._interruptions += 1
            self._check_cancel()
            self._sleep(0.02)

    def _report_progress(self, repeat: int, force: bool = False) -> None:
        now = self._clock()
        if force or now - self._last_progress >= _PROGRESS_INTERVAL:
            self._last_progress = now
            self._listener.on_progress(
                self._typed, self.total_actions, repeat, self.config.repeat_count
            )

    def _char_delay(self) -> float:
        base = self.config.char_delay_ms / 1000
        if self.config.jitter_pct:
            spread = base * self.config.jitter_pct / 100
            base = max(0.001, base + self._rng.uniform(-spread, spread))
        return base

    def _send_paced(self, action: KeyAction) -> None:
        """Check, send one keystroke, then wait so that keystrokes are ``char_delay`` apart.

        The time spent on the checks and on sending (the focus check is slow on some systems)
        counts towards the delay instead of being added to it.
        """
        started = self._clock()
        interruptions = self._interruptions
        self._checkpoint()
        if self._interruptions != interruptions:
            started = self._clock()  # a pause or modifier wait is not part of the pacing
        self._backend.send(action)
        self._typed += 1
        self._wait(self._char_delay() - (self._clock() - started))

    def _type_all(self) -> None:
        cfg = self.config
        actions = self.prepared.actions
        for repeat in range(1, cfg.repeat_count + 1):
            for action in actions:
                self._send_paced(action)
                self._report_progress(repeat)
            if cfg.newline_between_repeats and repeat < cfg.repeat_count:
                self._send_paced(ENTER)
            self._report_progress(repeat, force=True)

    def _run(self) -> None:
        outcome, message = Outcome.FAILED, "Unknown error"
        activity = timing_activity()
        try:
            activity.__enter__()
            self._countdown(self.config.start_delay_s)
            self._acquire_target()
            self._set_state(State.TYPING)
            self._type_all()
            outcome = Outcome.COMPLETED
            message = f"Finished typing {self._typed:,} keystrokes."
            if self.prepared.skipped:
                message += f" Skipped {self.prepared.skipped} unsupported control character(s)."
        except _CancelledError:
            outcome, message = Outcome.CANCELLED, f"Stopped after {self._typed:,} keystrokes."
        except InputBlockedError as exc:
            outcome, message = Outcome.FAILED, str(exc)
        except Exception as exc:
            log.exception("Typing session failed")
            outcome, message = Outcome.FAILED, f"Unexpected error: {exc}"
        finally:
            activity.__exit__(None, None, None)
            with self._state_lock:
                self._state = State.IDLE
            if self._holds_lock:
                self._holds_lock = False
                TypingSession._active_lock.release()
            try:
                self._listener.on_state(State.IDLE, None)
                self._listener.on_finished(outcome, message, self._typed)
            except Exception:
                log.exception("Listener failed in on_finished")
            self.finished.set()
