from __future__ import annotations

import math
import random
import time

import pytest

from autotype_express.engine import (
    ConfigError,
    EngineListener,
    Outcome,
    PauseReason,
    SessionActiveError,
    SessionConfig,
    State,
    TypingSession,
)
from autotype_express.platform import InputBlockedError
from tests.conftest import FakeBackend, FakeFocus, Recorder

FAST = {"char_delay_ms": 1, "start_delay_s": 0.0, "resume_delay_s": 0.0}


def make(text: str, backend: FakeBackend, focus: FakeFocus, rec: Recorder, **kw: object):
    cfg = SessionConfig(text=text, **{**FAST, **kw})  # type: ignore[arg-type]
    return TypingSession(cfg, backend, focus, rec)


def run(session: TypingSession, rec: Recorder, timeout: float = 10) -> tuple[Outcome, str, int]:
    session.start()
    assert rec.done.wait(timeout), "session did not finish"
    assert session.join(2)
    assert rec.result is not None
    return rec.result


# ------------------------------------------------------------------------------ validation
@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"text": ""}, "Enter some text"),
        ({"text": "   \n\t "}, "Enter some text"),
        ({"char_delay_ms": 0}, "Typing delay"),
        ({"char_delay_ms": 999_999}, "Typing delay"),
        ({"char_delay_ms": math.nan}, "Typing delay must be a number"),
        ({"start_delay_s": -1}, "Start delay"),
        ({"start_delay_s": True}, "Start delay must be a number"),
        ({"repeat_count": 0}, "Repeat count"),
        ({"repeat_count": 1.5}, "whole number"),
        ({"jitter_pct": 101}, "Speed variation"),
        ({"resume_delay_s": 99}, "Resume delay"),
        ({"text": "x" * 1_000_001}, "too long"),
    ],
)
def test_validation_errors(overrides: dict[str, object], message: str) -> None:
    cfg = SessionConfig(**{"text": "hello", **overrides})  # type: ignore[arg-type]
    errors = cfg.validate()
    assert any(message in e for e in errors), errors


def test_valid_config_has_no_errors() -> None:
    assert SessionConfig(text="hi").validate() == []


def test_session_rejects_invalid_config(backend: FakeBackend, focus: FakeFocus) -> None:
    with pytest.raises(ConfigError) as info:
        TypingSession(SessionConfig(text="", repeat_count=0), backend, focus)
    assert len(info.value.errors) == 2


def test_session_rejects_text_without_typeable_characters(
    backend: FakeBackend, focus: FakeFocus
) -> None:
    with pytest.raises(ConfigError, match="no characters"):
        TypingSession(SessionConfig(text="\x00\x01\x02"), backend, focus)


# ------------------------------------------------------------------------------ typing
def test_types_text_exactly(backend: FakeBackend, focus: FakeFocus, recorder: Recorder) -> None:
    text = "Hi, wörld! 👋\r\n\tdone."
    outcome, message, typed = run(make(text, backend, focus, recorder), recorder)
    assert outcome is Outcome.COMPLETED
    assert backend.text == "Hi, wörld! 👋\n\tdone."
    assert typed == len(backend.actions)
    assert "Finished" in message
    assert recorder.targets == ["Window 1"]


def test_repeats_with_and_without_newline(focus: FakeFocus) -> None:
    for newline, expected in ((False, "ababab"), (True, "ab\nab\nab")):
        backend, rec = FakeBackend(), Recorder()
        session = make("ab", backend, focus, rec, repeat_count=3, newline_between_repeats=newline)
        assert session.total_actions == len(expected)
        run(session, rec)
        assert backend.text == expected
        assert rec.progress[-1][0] == rec.progress[-1][1] == len(expected)
        assert rec.progress[-1][2:] == (3, 3)


def test_progress_reaches_total(backend: FakeBackend, focus: FakeFocus, recorder: Recorder) -> None:
    run(make("x" * 200, backend, focus, recorder), recorder)
    done, total, _, _ = recorder.progress[-1]
    assert done == total == 200
    assert len(recorder.progress) < 200  # throttled


def test_skipped_characters_are_reported(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    _, message, _ = run(make("a\x00b", backend, focus, recorder), recorder)
    assert backend.text == "ab"
    assert "Skipped 1" in message


def test_state_sequence(backend: FakeBackend, focus: FakeFocus, recorder: Recorder) -> None:
    run(make("abc", backend, focus, recorder, start_delay_s=0.2), recorder)
    states = [s for s, _ in recorder.states]
    assert states[0] is State.COUNTDOWN
    assert State.TYPING in states
    assert states[-1] is State.IDLE
    assert recorder.countdowns[-1] == 0.0
    assert max(recorder.countdowns) <= 0.2


# ------------------------------------------------------------------------------ cancellation
def test_stop_during_countdown_is_fast(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("abc", backend, focus, recorder, start_delay_s=60)
    session.start()
    time.sleep(0.1)
    started = time.monotonic()
    session.stop()
    assert recorder.done.wait(1)
    assert time.monotonic() - started < 0.5
    assert recorder.result is not None and recorder.result[0] is Outcome.CANCELLED
    assert backend.actions == []


def test_stop_during_long_char_delay_is_fast(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("abcdef", backend, focus, recorder, char_delay_ms=5000)
    session.start()
    assert recorder.typing.wait(2)
    time.sleep(0.1)
    started = time.monotonic()
    session.stop()
    assert recorder.done.wait(1)
    assert time.monotonic() - started < 0.5
    assert recorder.result is not None
    assert recorder.result[0] is Outcome.CANCELLED
    assert len(backend.actions) == 1


def test_stop_while_paused(backend: FakeBackend, focus: FakeFocus, recorder: Recorder) -> None:
    session = make("abcdef" * 50, backend, focus, recorder, char_delay_ms=20)
    session.start()
    assert recorder.typing.wait(2)
    session.pause()
    assert recorder.paused.wait(2)
    session.stop()
    assert recorder.done.wait(1)
    assert recorder.result is not None and recorder.result[0] is Outcome.CANCELLED


# ------------------------------------------------------------------------------ pause/resume
def test_pause_and_resume(backend: FakeBackend, focus: FakeFocus, recorder: Recorder) -> None:
    text = "0123456789" * 5
    session = make(text, backend, focus, recorder, char_delay_ms=10)
    session.start()
    assert recorder.typing.wait(2)
    time.sleep(0.05)
    session.pause()
    assert recorder.paused.wait(2)
    assert session.state is State.PAUSED
    typed_at_pause = len(backend.actions)
    time.sleep(0.3)
    assert len(backend.actions) == typed_at_pause  # nothing typed while paused
    assert (State.PAUSED, PauseReason.USER) in recorder.states
    session.resume()
    assert recorder.done.wait(5)
    assert recorder.result is not None and recorder.result[0] is Outcome.COMPLETED
    assert backend.text == text


def test_pause_during_countdown_freezes_it(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("abc", backend, focus, recorder, start_delay_s=0.3)
    session.start()
    time.sleep(0.1)
    session.pause()
    assert recorder.paused.wait(1)
    time.sleep(0.5)  # longer than the whole countdown
    assert backend.actions == []
    session.resume()
    assert recorder.done.wait(3)
    assert backend.text == "abc"


def test_resume_countdown_runs_after_pause(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("abcdefghij" * 5, backend, focus, recorder, char_delay_ms=10, resume_delay_s=0.3)
    session.start()
    assert recorder.typing.wait(2)
    session.pause()
    assert recorder.paused.wait(2)
    before = len(recorder.countdowns)
    session.resume()
    assert recorder.done.wait(5)
    assert len(recorder.countdowns) > before


# ------------------------------------------------------------------------------ focus safety
def test_focus_loss_pauses_typing(backend: FakeBackend, recorder: Recorder) -> None:
    focus = FakeFocus(1)
    text = "abcdefghij" * 10
    session = make(text, backend, focus, recorder, char_delay_ms=10)
    session.start()
    assert recorder.typing.wait(2)
    time.sleep(0.05)
    focus.handle = 2  # user clicked another window
    assert recorder.paused.wait(2)
    assert (State.PAUSED, PauseReason.FOCUS_LOST) in recorder.states
    count = len(backend.actions)
    time.sleep(0.2)
    assert len(backend.actions) == count
    session.resume()  # resumes into the newly focused window (2)
    assert recorder.done.wait(5)
    assert backend.text == text
    assert recorder.targets[-1] == "Window 2"


def test_focus_loss_ignored_when_disabled(backend: FakeBackend, recorder: Recorder) -> None:
    focus = FakeFocus(1)
    session = make("abcdefghij" * 3, backend, focus, recorder, pause_on_focus_loss=False)
    session.start()
    assert recorder.typing.wait(2)
    focus.handle = 2
    assert recorder.done.wait(5)
    assert not recorder.paused.is_set()


def test_never_types_into_own_window(backend: FakeBackend, recorder: Recorder) -> None:
    focus = FakeFocus(FakeFocus.OWN)
    session = make("abc", backend, focus, recorder)
    session.start()
    assert recorder.paused.wait(2)
    assert (State.PAUSED, PauseReason.OWN_WINDOW) in recorder.states
    assert backend.actions == []
    focus.handle = 1
    session.resume()
    assert recorder.done.wait(3)
    assert backend.text == "abc"


def test_waits_while_modifier_keys_are_held(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    backend.modifiers = True
    session = make("abc", backend, focus, recorder)
    session.start()
    time.sleep(0.2)
    assert backend.actions == []
    backend.modifiers = False
    assert recorder.done.wait(2)
    assert backend.text == "abc"


# ------------------------------------------------------------------------------ concurrency
def test_only_one_session_at_a_time(backend: FakeBackend, focus: FakeFocus) -> None:
    rec1, rec2 = Recorder(), Recorder()
    first = make("abc", backend, focus, rec1, start_delay_s=30)
    first.start()
    second = make("xyz", FakeBackend(), focus, rec2)
    with pytest.raises(SessionActiveError):
        second.start()
    first.stop()
    assert rec1.done.wait(2)
    third = make("xyz", FakeBackend(), focus, Recorder())
    third.start()
    assert third.finished.wait(2)


def test_session_cannot_be_started_twice(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("abc", backend, focus, recorder)
    run(session, recorder)
    with pytest.raises(SessionActiveError):
        session.start()


# ------------------------------------------------------------------------------ failures
def test_blocked_input_fails_cleanly(focus: FakeFocus, recorder: Recorder) -> None:
    backend = FakeBackend(fail_after=2, error=InputBlockedError("blocked by UIPI"))
    outcome, message, typed = run(make("abcdef", backend, focus, recorder), recorder)
    assert outcome is Outcome.FAILED
    assert message == "blocked by UIPI"
    assert typed == 2
    # the global lock was released
    other = make("x", FakeBackend(), focus, Recorder())
    other.start()
    assert other.finished.wait(2)


def test_unexpected_error_fails_cleanly(focus: FakeFocus, recorder: Recorder) -> None:
    backend = FakeBackend(fail_after=0, error=ValueError("weird"))
    outcome, message, _ = run(make("abc", backend, focus, recorder), recorder)
    assert outcome is Outcome.FAILED
    assert "weird" in message


def test_listener_errors_do_not_leak_the_lock(backend: FakeBackend, focus: FakeFocus) -> None:
    class Broken(EngineListener):
        def on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
            raise RuntimeError("listener bug")

    session = TypingSession(SessionConfig(text="a", **FAST), backend, focus, Broken())  # type: ignore[arg-type]
    session.start()
    assert session.finished.wait(2)
    other = make("x", FakeBackend(), focus, Recorder())
    other.start()
    assert other.finished.wait(2)


# ------------------------------------------------------------------------------ timing
def test_jitter_stays_within_bounds(backend: FakeBackend, focus: FakeFocus) -> None:
    cfg = SessionConfig(text="abc", char_delay_ms=100, jitter_pct=30)
    session = TypingSession(cfg, backend, focus, rng=random.Random(42))  # noqa: S311
    delays = [session._char_delay() for _ in range(2000)]
    assert min(delays) >= 0.07 - 1e-9
    assert max(delays) <= 0.13 + 1e-9
    assert max(delays) - min(delays) > 0.04


def test_speed_is_roughly_respected(
    backend: FakeBackend, focus: FakeFocus, recorder: Recorder
) -> None:
    session = make("x" * 20, backend, focus, recorder, char_delay_ms=20)
    started = time.monotonic()
    run(session, recorder)
    elapsed = time.monotonic() - started
    assert 0.35 <= elapsed < 2.0


def test_time_spent_sending_counts_towards_the_delay(focus: FakeFocus, recorder: Recorder) -> None:
    """Slow focus checks or sends (macOS) must not make typing slower than configured."""
    now = [0.0]
    sleeps: list[float] = []

    class SlowBackend(FakeBackend):
        def send(self, action):  # type: ignore[no-untyped-def]
            now[0] += 0.03  # each keystroke takes 30 ms to send
            super().send(action)

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    backend = SlowBackend()
    cfg = SessionConfig(text="abcd", char_delay_ms=50, start_delay_s=0, resume_delay_s=0)
    session = TypingSession(cfg, backend, focus, recorder, clock=lambda: now[0], sleep=sleep)
    run(session, recorder)
    assert backend.text == "abcd"
    assert now[0] == pytest.approx(4 * 0.05)  # 50 ms per keystroke in total, not 80 ms
    assert all(s == pytest.approx(0.02) for s in sleeps)


# ------------------------------------------------------------------ per-process delivery (macOS)
class ProcessBackend(FakeBackend):
    """A backend that can address one process (as the macOS backend does)."""

    def __init__(self) -> None:
        super().__init__()
        self.bound: list[int | None] = []

    def set_target_process(self, pid: int | None) -> None:
        self.bound.append(pid)


class OwnerFocus(FakeFocus):
    """A focus tracker that knows which process owns each window (window n -> pid n * 100)."""

    def owner_pid(self, handle: int | None) -> int | None:
        return handle * 100 if handle else None


def test_keystrokes_bound_to_destination_process(recorder: Recorder) -> None:
    backend = ProcessBackend()
    run(make("abc", backend, OwnerFocus(1), recorder), recorder)
    assert backend.bound == [100]
    assert backend.text == "abc"


def test_destination_process_rebound_after_focus_change(recorder: Recorder) -> None:
    backend, focus = ProcessBackend(), OwnerFocus(1)
    text = "abcdefghij" * 10
    session = make(text, backend, focus, recorder, char_delay_ms=10)
    session.start()
    assert recorder.typing.wait(2)
    time.sleep(0.05)
    focus.handle = 2
    assert recorder.paused.wait(2)
    session.resume()
    assert recorder.done.wait(5)
    assert backend.bound == [100, 200]
    assert backend.text == text


def test_backends_without_process_targeting_are_unaffected(recorder: Recorder) -> None:
    backend = FakeBackend()  # no set_target_process: Windows and X11
    run(make("abc", backend, OwnerFocus(1), recorder), recorder)
    assert backend.text == "abc"
