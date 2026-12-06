from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from autotype_express.engine import EngineListener, Outcome, PauseReason, State
from autotype_express.text import KeyAction


class FakeBackend:
    """Records actions instead of sending keystrokes."""

    def __init__(self, fail_after: int | None = None, error: Exception | None = None) -> None:
        self.actions: list[KeyAction] = []
        self.fail_after = fail_after
        self.error = error or RuntimeError("boom")
        self.modifiers = False
        self.lock = threading.Lock()

    def send(self, action: KeyAction) -> None:
        with self.lock:
            if self.fail_after is not None and len(self.actions) >= self.fail_after:
                raise self.error
            self.actions.append(action)

    def modifiers_held(self) -> bool:
        return self.modifiers

    @property
    def text(self) -> str:
        out = []
        for a in self.actions:
            out.append(a.char if a.char else {"enter": "\n", "tab": "\t"}[a.kind.value])
        return "".join(out)


class FakeFocus:
    """Foreground window simulator. 1 = destination window, 99 = this app."""

    OWN = 99

    def __init__(self, handle: int | None = 1) -> None:
        self.handle = handle

    def foreground(self) -> int | None:
        return self.handle

    def is_own_window(self, handle: int | None) -> bool:
        return handle == self.OWN

    def title(self, handle: int | None) -> str:
        return f"Window {handle}" if handle else ""


class Recorder(EngineListener):
    def __init__(self) -> None:
        self.states: list[tuple[State, PauseReason | None]] = []
        self.countdowns: list[float] = []
        self.progress: list[tuple[int, int, int, int]] = []
        self.targets: list[str] = []
        self.result: tuple[Outcome, str, int] | None = None
        self.paused = threading.Event()
        self.typing = threading.Event()
        self.done = threading.Event()

    def on_state(self, state: State, reason: PauseReason | None) -> None:
        self.states.append((state, reason))
        if state is State.PAUSED:
            self.paused.set()
        elif state is State.TYPING:
            self.typing.set()

    def on_countdown(self, seconds_left: float) -> None:
        self.countdowns.append(seconds_left)

    def on_target(self, title: str) -> None:
        self.targets.append(title)

    def on_progress(self, done: int, total: int, repeat: int, repeats: int) -> None:
        self.progress.append((done, total, repeat, repeats))

    def on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
        self.result = (outcome, message, typed)
        self.done.set()


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def focus() -> FakeFocus:
    return FakeFocus()


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture(autouse=True)
def isolated_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Never touch the real user settings during tests."""
    cfg = tmp_path / "config"
    monkeypatch.setenv("AUTOTYPE_EXPRESS_CONFIG_DIR", str(cfg))
    return cfg
