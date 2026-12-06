"""UI tests (run headless with QT_QPA_PLATFORM=offscreen). No real keystrokes are sent."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

import pytest
from PySide6.QtWidgets import QInputDialog, QMessageBox

from autotype_express import settings
from autotype_express.engine import Outcome, State
from autotype_express.ui import main_window as mw
from autotype_express.ui.main_window import MainWindow, wpm_for_delay
from tests.conftest import FakeBackend, FakeFocus


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Capture message boxes instead of blocking on them."""
    shown: list[tuple[str, str]] = []

    def capture(kind: str):  # type: ignore[no-untyped-def]
        def _show(_parent, title, text, *args, **kwargs):  # type: ignore[no-untyped-def]
            shown.append((kind, f"{title}: {text}"))
            return QMessageBox.StandardButton.Yes

        return _show

    for kind in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(capture(kind)))
    return shown


@pytest.fixture
def window(qtbot, dialogs, backend: FakeBackend, focus: FakeFocus):  # type: ignore[no-untyped-def]
    s = settings.Settings(start_delay_s=0.0, char_delay_ms=1, resume_delay_s=0.0)
    w = MainWindow(s, backend_factory=lambda: backend, focus_factory=lambda: focus, persist=False)
    qtbot.addWidget(w)
    w.show()
    yield w
    if w.session is not None:
        w.session.stop()
        w.session.join(2)


def wait_idle(qtbot, w: MainWindow, timeout: int = 5000) -> None:  # type: ignore[no-untyped-def]
    qtbot.waitUntil(lambda: w.session is None, timeout=timeout)


def test_initial_state(window: MainWindow) -> None:
    assert window.windowTitle() == "AutoType Express"
    assert not window.start_button.isEnabled()  # no text yet
    assert not window.pause_button.isEnabled()
    assert not window.stop_button.isEnabled()
    assert window.status_pill.text() == "Ready"


def test_counts_update(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("Hello wörld 👋\nsecond line")
    qtbot.waitUntil(lambda: "5 words" in window.counter_label.text())
    assert window.counter_label.text() == "25 characters · 5 words · 2 lines"
    assert window.start_button.isEnabled()


def test_full_run_types_text(qtbot, window: MainWindow, backend: FakeBackend) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("Héllo,\n\tworld! 👋")
    window.start_typing()
    assert window.session is not None
    assert window.editor.isReadOnly()
    assert not window.settings_panel.isEnabled()
    wait_idle(qtbot, window)
    assert backend.text == "Héllo,\n\tworld! 👋"
    assert window.status_pill.text() == "Completed"
    assert window.progress.value() == window.progress.maximum()
    assert not window.editor.isReadOnly()
    assert window.settings_panel.isEnabled()


def test_repeated_runs(qtbot, window: MainWindow, backend: FakeBackend) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("ab")
    for _ in range(3):
        window.start_typing()
        wait_idle(qtbot, window)
    assert backend.text == "ababab"


def test_repeat_count_from_ui(qtbot, window: MainWindow, backend: FakeBackend) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("xy")
    window.repeat_spin.setValue(3)
    window.newline_check.setChecked(True)
    window.start_typing()
    wait_idle(qtbot, window)
    assert backend.text == "xy\nxy\nxy"
    assert "repeat 3 of 3" in window.progress_label.text()


def test_start_is_ignored_while_running(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("abc")
    window.start_delay_spin.setValue(30)
    window.start_typing()
    first = window.session
    window.start_typing()
    assert window.session is first
    window.stop_typing()
    wait_idle(qtbot, window)
    assert window.status_pill.text() == "Stopped"


def test_pause_resume_and_stop_buttons(qtbot, window: MainWindow, backend: FakeBackend) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("x" * 300)
    window.delay_spin.setValue(20)
    window.start_typing()
    qtbot.waitUntil(lambda: window.session is not None and window.session.state is State.TYPING)
    window.pause_button.click()
    qtbot.waitUntil(lambda: window.status_pill.text() == "Paused")
    assert window.pause_button.text() == "Resume"
    count = len(backend.actions)
    qtbot.wait(200)
    assert len(backend.actions) == count
    window.pause_button.click()
    qtbot.waitUntil(lambda: window.status_pill.text() == "Typing")
    assert window.pause_button.text() == "Pause"
    window.stop_button.click()
    wait_idle(qtbot, window)
    assert window.status_pill.text() == "Stopped"
    assert 0 < len(backend.actions) < 300


def test_global_hotkey_signals(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("x" * 300)
    window.delay_spin.setValue(20)
    window.start_typing()
    qtbot.waitUntil(lambda: window.session is not None and window.session.state is State.TYPING)
    window.hotkey_bridge.pause_pressed.emit()
    qtbot.waitUntil(lambda: window.status_pill.text() == "Paused")
    window.hotkey_bridge.stop_pressed.emit()
    wait_idle(qtbot, window)
    assert window.status_pill.text() == "Stopped"


def test_reset_stops_and_clears(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("abc")
    window.start_delay_spin.setValue(30)
    window.start_typing()
    window.reset()
    wait_idle(qtbot, window)
    window.reset()
    assert window.progress.value() == 0
    assert window.status_pill.text() == "Ready"


def test_focus_loss_shows_paused_reason(qtbot, window: MainWindow, focus: FakeFocus) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("x" * 300)
    window.delay_spin.setValue(20)
    window.start_typing()
    qtbot.waitUntil(lambda: window.status_pill.text() == "Typing")
    focus.handle = 7
    qtbot.waitUntil(lambda: window.status_pill.text() == "Paused")
    assert "destination window changed" in window.status_detail.text()
    window.stop_typing()
    wait_idle(qtbot, window)


def test_invalid_input_shows_message(window: MainWindow, dialogs: list) -> None:  # type: ignore[type-arg]
    window.editor.setPlainText("   ")
    window.start_typing()
    assert window.session is None
    assert dialogs and dialogs[-1][0] == "warning"
    assert "Enter some text" in dialogs[-1][1]


def test_backend_failure_is_reported(qtbot, dialogs, focus: FakeFocus) -> None:  # type: ignore[no-untyped-def]
    def broken():  # type: ignore[no-untyped-def]
        raise RuntimeError("Sending keystrokes is only supported on Windows.")

    w = MainWindow(settings.Settings(start_delay_s=0), backend_factory=broken, persist=False)
    qtbot.addWidget(w)
    w.editor.setPlainText("abc")
    w.start_typing()
    assert w.session is None
    assert w.status_pill.text() == "Error"
    assert dialogs[-1][0] == "critical"


def test_failed_session_is_reported(qtbot, dialogs, focus: FakeFocus) -> None:  # type: ignore[no-untyped-def]
    backend = FakeBackend(fail_after=1, error=RuntimeError("target vanished"))
    w = MainWindow(
        settings.Settings(start_delay_s=0, char_delay_ms=1),
        backend_factory=lambda: backend,
        focus_factory=lambda: focus,
        persist=False,
    )
    qtbot.addWidget(w)
    w.editor.setPlainText("abc")
    w.start_typing()
    wait_idle(qtbot, w)
    assert w.status_pill.text() == "Error"
    assert any("target vanished" in text for _, text in dialogs)
    assert w.start_button.isEnabled()


def test_delay_slider_and_hint(window: MainWindow) -> None:
    window.delay_spin.setValue(100)
    assert window.delay_slider.value() == 100
    assert f"{wpm_for_delay(100)} words/min" in window.speed_hint.text()
    window.delay_spin.setValue(2000)  # beyond slider range: spin box keeps the value
    assert window.settings.char_delay_ms == 2000
    assert window.delay_slider.value() == window.delay_slider.maximum()  # slider pinned at max
    assert window.delay_spin.value() == 2000  # pinning the slider must not change the value
    window.delay_slider.setValue(40)
    assert window.delay_spin.value() == 40


def test_fast_delay_warning(window: MainWindow) -> None:
    window.delay_spin.setValue(mw.FAST_DELAY_WARNING_MS)
    assert mw.FAST_DELAY_WARNING not in window.speed_hint.text()
    window.delay_spin.setValue(mw.FAST_DELAY_WARNING_MS - 1)
    assert mw.FAST_DELAY_WARNING in window.speed_hint.text()


def test_editing_text_after_a_run_clears_old_progress(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("abc")
    window.start_typing()
    wait_idle(qtbot, window)
    assert window.progress.value() == window.progress.maximum()
    assert window.progress_label.text()
    window.editor.setPlainText("something else")
    assert window.status_pill.text() == "Ready"
    assert window.progress.value() == 0
    assert window.progress_label.text() == ""


def test_wpm_for_delay() -> None:
    assert wpm_for_delay(100) == 120
    assert wpm_for_delay(1) == 12000


def test_builtin_preset_selection(window: MainWindow) -> None:
    index = window.preset_combo.findText("Fast")
    window.preset_combo.setCurrentIndex(index)
    window._on_preset_selected(index)
    assert window.delay_spin.value() == settings.BUILTIN_PRESETS["Fast"].char_delay_ms
    assert window.preset_combo.currentText() == "Fast"
    window.delay_spin.setValue(77)
    assert window.preset_combo.currentText() == mw.CUSTOM_PRESET


def test_save_and_delete_user_preset(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    window.delay_spin.setValue(123)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("My preset", True)))
    window.save_preset()
    assert "My preset" in window.settings.presets
    assert window.preset_combo.currentText() == "My preset"
    assert window.delete_preset_button.isEnabled()
    window.delete_preset()
    assert "My preset" not in window.settings.presets


def test_preset_name_validation(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, dialogs: list
) -> None:  # type: ignore[type-arg]
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Fast", True)))
    window.save_preset()
    assert "Fast" not in window.settings.presets
    assert "built-in" in dialogs[-1][1]


def test_theme_cycles(window: MainWindow) -> None:
    seen = []
    for _ in range(3):
        window.cycle_theme()
        seen.append(window.settings.theme)
    assert sorted(seen) == sorted(settings.THEMES)


def test_theme_requests_native_color_scheme() -> None:
    """The title bar follows the app theme: apply() asks the platform for the same scheme."""
    from PySide6.QtCore import Qt

    from autotype_express.ui import theme

    calls: list[object] = []

    class Hints:
        def setColorScheme(self, scheme: object) -> None:
            calls.append(scheme)

        def unsetColorScheme(self) -> None:
            calls.append(None)

    class App:
        def styleHints(self) -> Hints:
            return Hints()

        def setStyle(self, *_: object) -> None: ...
        def setPalette(self, *_: object) -> None: ...
        def setStyleSheet(self, *_: object) -> None: ...

    for name in ("dark", "light", "system"):
        theme.apply(App(), name)  # type: ignore[arg-type]
    assert calls == [Qt.ColorScheme.Dark, Qt.ColorScheme.Light, None]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ("héllo 👋".encode(), "héllo 👋"),
        ("﻿bom".encode(), "bom"),
        ("utf16 ✓".encode("utf-16"), "utf16 ✓"),
        ("café".encode("cp1252"), "café"),
    ],
)
def test_load_file_encodings(
    window: MainWindow, tmp_path: Path, data: bytes, expected: str
) -> None:
    path = tmp_path / "in.txt"
    path.write_bytes(data)
    assert window.load_file(path)
    assert window.editor.toPlainText() == expected


def test_load_missing_file(window: MainWindow, tmp_path: Path, dialogs: list) -> None:  # type: ignore[type-arg]
    assert not window.load_file(tmp_path / "missing.txt")
    assert dialogs[-1][0] == "warning"


def test_settings_persist_on_close(qtbot, dialogs, isolated_config: Path) -> None:  # type: ignore[no-untyped-def]
    w = MainWindow(settings.Settings(), persist=True)
    qtbot.addWidget(w)
    w.delay_spin.setValue(42)
    w.remember_check.setChecked(True)
    w.editor.setPlainText("remember me")
    w.close()
    loaded = settings.load()
    assert loaded.char_delay_ms == 42
    assert loaded.text == "remember me"
    w2 = MainWindow(loaded, persist=False)
    qtbot.addWidget(w2)
    assert w2.editor.toPlainText() == "remember me"
    assert w2.delay_spin.value() == 42


def test_close_during_session_stops_it(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("abc")
    window.start_delay_spin.setValue(30)
    window.start_typing()
    session = window.session
    assert session is not None
    window.close()
    assert session.finished.wait(2)


def test_restore_defaults_keeps_presets(window: MainWindow) -> None:
    window.settings.presets["Keep"] = settings.Preset(5, 1.0, 1, 0)
    window.delay_spin.setValue(999)
    window.restore_defaults()
    assert window.delay_spin.value() == settings.Settings().char_delay_ms
    assert "Keep" in window.settings.presets


def test_outcome_enum_labels_cover_all() -> None:
    assert {o.value for o in Outcome} == {"completed", "cancelled", "failed"}


def test_dummy_text_button_inserts_complete_sample(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from autotype_express.text import DUMMY_TEXT_SECTIONS, dummy_text

    assert window.dummy_button.text() == "Dummy text"
    assert window.dummy_button.isEnabled()
    window.editor.setPlainText("my own text")
    window.dummy_button.click()
    inserted = window.editor.toPlainText()
    assert inserted == dummy_text()  # all five sections, exactly as stored
    assert tuple(inserted.split("\n")[0::3]) == DUMMY_TEXT_SECTIONS
    qtbot.waitUntil(
        lambda: window.counter_label.text() == "4,409 characters · 703 words · 15 lines"
    )
    assert window.start_button.isEnabled()
    window.dummy_button.click()  # clicking again replaces, never appends
    assert window.editor.toPlainText() == dummy_text()
    window.editor.undo()
    window.editor.undo()  # replacing the user's text can be undone
    assert window.editor.toPlainText() == "my own text"
    qtbot.waitUntil(lambda: window.counter_label.text() == "11 characters · 3 words · 1 line")


def test_dummy_text_disabled_while_typing(qtbot, window: MainWindow, backend: FakeBackend) -> None:  # type: ignore[no-untyped-def]
    window.editor.setPlainText("x" * 400)
    window.start_typing()
    assert window.session is not None
    assert not window.dummy_button.isEnabled()
    window.insert_dummy_text()  # ignored while a session runs
    assert window.editor.toPlainText() == "x" * 400
    window.stop_typing()
    wait_idle(qtbot, window)
    assert window.dummy_button.isEnabled()


def test_pause_icon_after_theme_change(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    """Regression: stop while paused left iconName="play"; a theme change drew a play icon."""
    window.editor.setPlainText("x" * 300)
    window.delay_spin.setValue(20)
    window.start_typing()
    qtbot.waitUntil(lambda: window.session is not None and window.session.state is State.TYPING)
    window.pause_button.click()
    qtbot.waitUntil(lambda: window.status_pill.text() == "Paused")
    assert window.pause_button.property("iconName") == "play"
    window.stop_button.click()
    wait_idle(qtbot, window)
    window.cycle_theme()
    assert window.pause_button.text() == "Pause"
    assert window.pause_button.property("iconName") == "pause"


class _FakeHotkeys:
    """Hotkey service where some combinations are already taken by 'another application'."""

    taken: ClassVar[frozenset[str]] = frozenset()
    registered: ClassVar[list[dict[str, object]]] = []

    def __init__(self, bindings):  # type: ignore[no-untyped-def]
        self.bindings = bindings
        self.failed: dict[str, str] = {}
        self.stopped = False

    def start(self) -> None:
        _FakeHotkeys.registered.append(self.bindings)
        self.failed = {c: "already in use by another application" for c in self.bindings
                       if c in self.taken}  # fmt: skip

    def stop(self) -> None:
        self.stopped = True


def test_taken_stop_hotkey_falls_back_and_label_tells_the_truth(  # type: ignore[no-untyped-def]
    window: MainWindow, monkeypatch
) -> None:
    from autotype_express.ui import main_window

    monkeypatch.setattr(_FakeHotkeys, "taken", frozenset({settings.STOP_HOTKEYS[0]}))
    monkeypatch.setattr(_FakeHotkeys, "registered", [])
    monkeypatch.setattr(main_window, "create_hotkeys", _FakeHotkeys)
    window.register_hotkeys()
    label = window.hotkey_label.text()
    assert window._active_hotkeys == {  # type: ignore[attr-defined]
        "stop": settings.STOP_HOTKEYS[1],
        "pause": window.settings.pause_hotkey,
    }
    assert main_window.display_hotkey(settings.STOP_HOTKEYS[1]) in label
    assert main_window.display_hotkey(settings.STOP_HOTKEYS[0]) not in label
    # Only the final service stays registered, with one combination per action.
    assert len(_FakeHotkeys.registered[-1]) == 2
    assert window.settings.stop_hotkey == settings.STOP_HOTKEYS[0]  # the choice is kept


def test_no_free_stop_hotkey_is_shown_as_not_available(  # type: ignore[no-untyped-def]
    window: MainWindow, monkeypatch
) -> None:
    from autotype_express.ui import main_window

    monkeypatch.setattr(_FakeHotkeys, "taken", frozenset(settings.STOP_HOTKEYS))
    monkeypatch.setattr(_FakeHotkeys, "registered", [])
    monkeypatch.setattr(main_window, "create_hotkeys", _FakeHotkeys)
    window.register_hotkeys()
    assert "Emergency stop: not available" in window.hotkey_label.text()
    assert window._active_hotkeys["pause"] == window.settings.pause_hotkey  # type: ignore[attr-defined]


def test_footer_shows_version_and_publisher(window: MainWindow) -> None:
    from autotype_express import _meta

    text = window.footer_label.text()
    assert _meta.__version__ in text and _meta.PUBLISHER in text and _meta.PUBLISHER_URL in text
    assert window.footer_label.openExternalLinks()


def test_about_dialog_branding_and_links(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from autotype_express import _meta
    from autotype_express.ui.about import AboutDialog

    dialog = AboutDialog(window)
    qtbot.addWidget(dialog)
    assert _meta.__version__ in dialog.version_label.text()
    links = dialog.links_label.text()
    assert _meta.PUBLISHER_URL in links and _meta.REPO_URL in links
    assert dialog.links_label.openExternalLinks()
    legal = dialog.legal_label.text()
    assert "2026 ClientsDemos" in legal
    assert "AutoType Express contributors" in legal  # earlier authors keep their copyright
    assert _meta.LICENSE_URL in legal and "GPL-3.0" in legal
    assert dialog.legal_label.openExternalLinks()
