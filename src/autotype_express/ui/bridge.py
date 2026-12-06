"""Thread-safe adapters: worker/hotkey threads -> Qt signals -> GUI thread.

The bridges live in the GUI thread. Emitting a signal from another thread with the default
AutoConnection queues the call, so slots always run on the GUI thread and widgets are never
touched from a background thread.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from autotype_express.engine import EngineListener, Outcome, PauseReason, State


class EngineBridge(QObject, EngineListener):
    state_changed = Signal(object, object)  # State, PauseReason | None
    countdown = Signal(float)
    target = Signal(str)
    progress = Signal(int, int, int, int)
    finished = Signal(object, str, int)  # Outcome, message, typed

    def on_state(self, state: State, reason: PauseReason | None) -> None:
        self.state_changed.emit(state, reason)

    def on_countdown(self, seconds_left: float) -> None:
        self.countdown.emit(seconds_left)

    def on_target(self, title: str) -> None:
        self.target.emit(title)

    def on_progress(self, done: int, total: int, repeat: int, repeats: int) -> None:
        self.progress.emit(done, total, repeat, repeats)

    def on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
        self.finished.emit(outcome, message, typed)


class HotkeyBridge(QObject):
    stop_pressed = Signal()
    pause_pressed = Signal()
