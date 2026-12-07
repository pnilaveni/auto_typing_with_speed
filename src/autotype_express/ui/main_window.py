"""Main application window."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from autotype_express import engine, settings
from autotype_express._meta import (
    APP_NAME,
    COPYRIGHT_OWNER,
    PUBLISHER,
    PUBLISHER_URL,
    REPO_URL,
    TAGLINE,
    __version__,
)
from autotype_express.engine import Outcome, PauseReason, State, TypingSession
from autotype_express.platform import (
    IS_MACOS,
    UNKNOWN,
    UNKNOWN_MESSAGE,
    WAYLAND,
    WAYLAND_MESSAGE,
    FocusTracker,
    InputUnavailableError,
    KeyboardBackend,
    create_hotkeys,
    default_backend,
    default_focus_tracker,
    permission_problem,
    session_type,
)
from autotype_express.text import count_words, dummy_text
from autotype_express.ui import icons, theme
from autotype_express.ui.bridge import EngineBridge, HotkeyBridge

log = logging.getLogger(__name__)

MAX_FILE_BYTES = 4 * 1024 * 1024
CUSTOM_PRESET = "Custom"
READY_HINT = "Press Start, then click into the window where the text should go."
# Some editors (notably Windows 11 Notepad) cannot keep up with very fast synthetic typing and
# drop or reorder characters. Measured: garbled at <= 30 ms, occasional losses at 50-70 ms.
FAST_DELAY_WARNING_MS = 50
# Short lines on purpose: the settings column has a fixed width and the label does not wrap.
FAST_DELAY_WARNING = (
    "Very fast: some apps, such as\nWindows 11 Notepad, may drop\ncharacters at this speed."
)


def display_hotkey(text: str) -> str:
    """Show hotkeys with the platform's key names (Control/Option on macOS)."""
    if not IS_MACOS:
        return text
    names = {"ctrl": "Control", "alt": "Option", "win": "Command"}
    return "+".join(names.get(part.strip().lower(), part.strip()) for part in text.split("+"))


def _card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 16)
    layout.setSpacing(10)
    return frame, layout


def _label(text: str, name: str = "") -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    return label


def wpm_for_delay(delay_ms: int) -> int:
    """Approximate words per minute (5 characters per word) for a per-character delay."""
    return round(60_000 / max(delay_ms, 1) / 5)


class MainWindow(QMainWindow):
    def __init__(
        self,
        app_settings: settings.Settings | None = None,
        *,
        backend_factory: Callable[[], KeyboardBackend] = default_backend,
        focus_factory: Callable[[], FocusTracker] = default_focus_tracker,
        persist: bool = True,
    ) -> None:
        super().__init__()
        self.settings = app_settings or settings.Settings()
        self._backend_factory = backend_factory
        self._focus_factory = focus_factory
        self._persist = persist
        self.session: TypingSession | None = None
        self._palette = theme.resolve(self.settings.theme)
        self._loading = False
        self._last_outcome: Outcome | None = None
        self._target_title = ""

        self.bridge = EngineBridge(self)
        self.bridge.state_changed.connect(self._on_state)
        self.bridge.countdown.connect(self._on_countdown)
        self.bridge.target.connect(self._on_target)
        self.bridge.progress.connect(self._on_progress)
        self.bridge.finished.connect(self._on_finished)
        self.hotkey_bridge = HotkeyBridge(self)
        self.hotkey_bridge.stop_pressed.connect(self.stop_typing)
        self.hotkey_bridge.pause_pressed.connect(self.toggle_pause)
        self._hotkeys: object | None = None

        self._save_timer = QTimer(self, singleShot=True, interval=600)
        self._save_timer.timeout.connect(self.save_settings)
        self._count_timer = QTimer(self, singleShot=True, interval=150)
        self._count_timer.timeout.connect(self._update_counts)

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(QSize(780, 560))
        self._build_ui()
        self._load_settings_into_ui()
        self._restore_geometry()
        self._apply_theme()
        self._set_idle_ui()
        self._set_status("Ready", READY_HINT, "")
        self._update_counts()

    # ================================================================== construction
    def _build_ui(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 12)
        outer.setSpacing(12)
        outer.addLayout(self._build_header())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_editor_card())
        splitter.addWidget(self._build_settings_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 360])
        outer.addWidget(splitter, 1)
        outer.addWidget(self._build_control_card())
        self.setCentralWidget(root)

        self.hotkey_label = QLabel()
        self.hotkey_label.setObjectName("hint")
        self.statusBar().addWidget(self.hotkey_label, 1)
        self.footer_label = _label("", "hint")
        self.footer_label.setTextFormat(Qt.TextFormat.RichText)
        self.footer_label.setOpenExternalLinks(True)
        self.footer_label.setToolTip(f"{COPYRIGHT_OWNER} · {PUBLISHER_URL}")
        self.statusBar().addPermanentWidget(self.footer_label)
        self._update_hotkey_label()

        stop_action = QAction("Stop", self, shortcut=QKeySequence(Qt.Key.Key_Escape))
        stop_action.triggered.connect(self.stop_typing)
        self.addAction(stop_action)
        start_action = QAction("Start", self, shortcut=QKeySequence("Ctrl+Return"))
        start_action.triggered.connect(self.start_typing)
        self.addAction(start_action)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icons.app_icon().pixmap(QSize(36, 36)))
        row.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(_label(APP_NAME, "title"))
        titles.addWidget(_label(TAGLINE, "subtitle"))
        row.addLayout(titles)
        row.addStretch(1)

        self.theme_button = QToolButton()
        self.theme_button.setIconSize(QSize(20, 20))
        self.theme_button.clicked.connect(self.cycle_theme)
        row.addWidget(self.theme_button)

        self.menu_button = QToolButton()
        self.menu_button.setIconSize(QSize(20, 20))
        self.menu_button.setToolTip("About and options")
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        menu.addAction("Restore default settings", self.restore_defaults)
        menu.addAction("Open settings folder", self._open_settings_folder)
        menu.addSeparator()
        menu.addAction("Project page && documentation", lambda: self._open_url(REPO_URL))
        menu.addAction(f"About {APP_NAME}", self.show_about)
        self.menu_button.setMenu(menu)
        row.addWidget(self.menu_button)
        return row

    def _build_editor_card(self) -> QFrame:
        card, layout = _card()
        head = QHBoxLayout()
        head.addWidget(_label("Text to type", "sectionTitle"))
        head.addStretch(1)
        self.dummy_button = self._tool_button(
            "lorem", "Fill the editor with Lorem Ipsum dummy text", self.insert_dummy_text
        )
        self.dummy_button.setText("Dummy text")
        self.dummy_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.paste_button = self._tool_button("paste", "Paste from clipboard", self.paste_text)
        self.open_button = self._tool_button("open", "Open a text file", self.open_file)
        self.clear_button = self._tool_button("clear", "Clear text", self.clear_text)
        self._editor_tools = (
            self.dummy_button,
            self.paste_button,
            self.open_button,
            self.clear_button,
        )
        for b in self._editor_tools:
            head.addWidget(b)
        layout.addLayout(head)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(
            "Paste or type the text you want AutoType Express to type for you.\n\n"
            "Unicode, emoji, punctuation, tabs and multiple lines are supported."
        )
        self.editor.setTabChangesFocus(False)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.setAccessibleName("Text to type")
        layout.addWidget(self.editor, 1)

        self.counter_label = _label("", "counter")
        layout.addWidget(self.counter_label)
        return card

    def _tool_button(self, icon_name: str, tip: str, slot: Callable[[], None]) -> QToolButton:
        button = QToolButton()
        button.setProperty("iconName", icon_name)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setIconSize(QSize(18, 18))
        button.clicked.connect(slot)
        return button

    def _build_settings_panel(self) -> QScrollArea:
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 4, 0)
        col.setSpacing(12)

        # ---- presets
        card, layout = _card()
        layout.addWidget(_label("Preset", "sectionTitle"))
        row = QHBoxLayout()
        self.preset_combo = QComboBox()
        self.preset_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.preset_combo.activated.connect(self._on_preset_selected)
        self.preset_combo.setAccessibleName("Preset")
        row.addWidget(self.preset_combo, 1)
        self.save_preset_button = self._tool_button("save", "Save as preset", self.save_preset)
        self.delete_preset_button = self._tool_button(
            "delete", "Delete selected preset", self.delete_preset
        )
        row.addWidget(self.save_preset_button)
        row.addWidget(self.delete_preset_button)
        layout.addLayout(row)
        col.addWidget(card)

        # ---- speed & timing
        card, layout = _card()
        layout.addWidget(_label("Speed and timing", "sectionTitle"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        lo, hi = engine.CHAR_DELAY_MS
        self.delay_slider = QSlider(Qt.Orientation.Horizontal)
        self.delay_slider.setRange(lo, 500)
        self.delay_slider.setAccessibleName("Typing delay slider")
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(lo, hi)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.setAccessibleName("Delay between keystrokes in milliseconds")
        self.delay_slider.valueChanged.connect(self.delay_spin.setValue)
        self.delay_spin.valueChanged.connect(self._on_delay_changed)
        self.speed_hint = _label("", "hint")
        delay_box = QVBoxLayout()
        delay_box.setSpacing(4)
        delay_row = QHBoxLayout()
        delay_row.addWidget(self.delay_slider, 1)
        delay_row.addWidget(self.delay_spin)
        delay_box.addLayout(delay_row)
        delay_box.addWidget(self.speed_hint)
        form.addRow("Typing delay", delay_box)

        self.start_delay_spin = QDoubleSpinBox()
        self.start_delay_spin.setRange(*engine.START_DELAY_S)
        self.start_delay_spin.setDecimals(1)
        self.start_delay_spin.setSingleStep(0.5)
        self.start_delay_spin.setSuffix(" s")
        self.start_delay_spin.setToolTip("Time to click into the destination window after Start")
        form.addRow("Start delay", self.start_delay_spin)

        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(*engine.REPEAT_COUNT)
        self.repeat_spin.setSuffix(" ×")
        form.addRow("Repeat count", self.repeat_spin)

        self.jitter_spin = QSpinBox()
        self.jitter_spin.setRange(*engine.JITTER_PCT)
        self.jitter_spin.setSuffix(" %")
        self.jitter_spin.setToolTip("Randomly vary each delay by up to this percentage")
        form.addRow("Speed variation", self.jitter_spin)
        layout.addLayout(form)
        col.addWidget(card)

        # ---- behaviour
        card, layout = _card()
        layout.addWidget(_label("Behaviour", "sectionTitle"))
        self.newline_check = QCheckBox("Press Enter between repeats")
        self.indent_check = QCheckBox("Skip indentation after new lines")
        self.indent_check.setToolTip(
            "Use with code editors that auto-indent new lines, to avoid doubled indentation"
        )
        self.focus_check = QCheckBox("Pause if the destination window changes")
        self.focus_check.setToolTip(
            "Stops keystrokes from going to the wrong window when focus moves"
        )
        self.minimize_check = QCheckBox("Minimise this window when typing starts")
        self.remember_check = QCheckBox("Remember text between sessions")
        self.remember_check.setToolTip(
            "Stores the text unencrypted in your settings file. Leave off for sensitive text."
        )
        for check in (
            self.newline_check,
            self.indent_check,
            self.focus_check,
            self.minimize_check,
            self.remember_check,
        ):
            layout.addWidget(check)

        hot = QGridLayout()
        hot.setHorizontalSpacing(10)
        self.stop_hotkey_combo = QComboBox()
        self.stop_hotkey_combo.addItems(settings.STOP_HOTKEYS)
        self.pause_hotkey_combo = QComboBox()
        self.pause_hotkey_combo.addItems(settings.PAUSE_HOTKEYS)
        hot.addWidget(_label("Emergency stop"), 0, 0)
        hot.addWidget(self.stop_hotkey_combo, 0, 1)
        hot.addWidget(_label("Pause / resume"), 1, 0)
        hot.addWidget(self.pause_hotkey_combo, 1, 1)
        hot.setColumnStretch(1, 1)
        layout.addLayout(hot)
        col.addWidget(card)
        col.addStretch(1)

        for spin in (self.start_delay_spin, self.repeat_spin, self.jitter_spin):
            spin.valueChanged.connect(self._on_setting_changed)
        for check in (
            self.newline_check,
            self.indent_check,
            self.focus_check,
            self.minimize_check,
            self.remember_check,
        ):
            check.toggled.connect(self._on_setting_changed)
        self.stop_hotkey_combo.currentTextChanged.connect(self._on_hotkeys_changed)
        self.pause_hotkey_combo.currentTextChanged.connect(self._on_hotkeys_changed)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(320)
        self.settings_panel = panel
        return scroll

    def _build_control_card(self) -> QFrame:
        card, layout = _card()
        status_row = QHBoxLayout()
        self.status_pill = _label("Ready", "statusPill")
        self.status_pill.setAccessibleName("Status")
        status_row.addWidget(self.status_pill)
        self.status_detail = _label("", "muted")
        self.status_detail.setWordWrap(True)
        status_row.addWidget(self.status_detail, 1)
        self.progress_label = _label("", "muted")
        status_row.addWidget(self.progress_label)
        layout.addLayout(status_row)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(12)
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.start_button = QPushButton("Start typing")
        self.start_button.setObjectName("primary")
        self.start_button.setProperty("iconName", "play")
        self.start_button.setToolTip("Start typing (Ctrl+Enter)")
        self.start_button.clicked.connect(self.start_typing)
        self.pause_button = QPushButton("Pause")
        self.pause_button.setProperty("iconName", "pause")
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("danger")
        self.stop_button.setProperty("iconName", "stop")
        self.stop_button.setToolTip("Stop typing (Esc, or the emergency stop hotkey)")
        self.stop_button.clicked.connect(self.stop_typing)
        self.reset_button = QPushButton("Reset")
        self.reset_button.setProperty("iconName", "reset")
        self.reset_button.setToolTip("Stop any session and clear progress")
        self.reset_button.clicked.connect(self.reset)
        for b in (self.start_button, self.pause_button, self.stop_button, self.reset_button):
            b.setIconSize(QSize(16, 16))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self.reset_button)
        layout.addLayout(buttons)
        return card

    # ================================================================== theme
    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self._palette = theme.apply(app, self.settings.theme)
        p = self._palette
        for widget in self.findChildren(QAbstractButton):
            name = widget.property("iconName")
            if name:
                color = p.accent_text if widget.objectName() == "primary" else p.text
                if widget.objectName() == "danger":
                    color = p.danger
                widget.setIcon(icons.icon(name, color, p.text_muted))
        theme_icon = {"system": "auto", "light": "sun", "dark": "moon"}[self.settings.theme]
        self.theme_button.setIcon(icons.icon(theme_icon, p.text))
        self.theme_button.setToolTip(f"Theme: {self.settings.theme.title()} (click to change)")
        self.menu_button.setIcon(icons.icon("info", p.text))
        self._restyle(self.status_pill)
        self._update_footer(p.accent)

    def _update_footer(self, link_color: str) -> None:
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        self.footer_label.setText(
            f"v{__version__}{sep}© 2026 <a href='{PUBLISHER_URL}' "
            f"style='color:{link_color}; text-decoration:none;'>{PUBLISHER}</a>&nbsp;"
        )

    def cycle_theme(self) -> None:
        order = settings.THEMES
        self.settings.theme = order[(order.index(self.settings.theme) + 1) % len(order)]
        self._apply_theme()
        self._schedule_save()

    def on_system_theme_changed(self) -> None:
        if self.settings.theme == "system":
            self._apply_theme()

    @staticmethod
    def _restyle(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ================================================================== settings <-> UI
    def _load_settings_into_ui(self) -> None:
        s = self.settings
        self._loading = True
        try:
            self.delay_spin.setValue(s.char_delay_ms)
            self.delay_slider.setValue(min(s.char_delay_ms, self.delay_slider.maximum()))
            self.start_delay_spin.setValue(s.start_delay_s)
            self.repeat_spin.setValue(s.repeat_count)
            self.jitter_spin.setValue(s.jitter_pct)
            self.newline_check.setChecked(s.newline_between_repeats)
            self.indent_check.setChecked(s.skip_auto_indent)
            self.focus_check.setChecked(s.pause_on_focus_loss)
            self.minimize_check.setChecked(s.minimize_on_start)
            self.remember_check.setChecked(s.remember_text)
            self.stop_hotkey_combo.setCurrentText(s.stop_hotkey)
            self.pause_hotkey_combo.setCurrentText(s.pause_hotkey)
            if s.remember_text and s.text and not self.editor.toPlainText():
                self.editor.setPlainText(s.text)
        finally:
            self._loading = False
        self._refresh_presets()
        self._update_speed_hint()

    def _read_ui_into_settings(self) -> None:
        s = self.settings
        s.char_delay_ms = self.delay_spin.value()
        s.start_delay_s = round(self.start_delay_spin.value(), 1)
        s.repeat_count = self.repeat_spin.value()
        s.jitter_pct = self.jitter_spin.value()
        s.newline_between_repeats = self.newline_check.isChecked()
        s.skip_auto_indent = self.indent_check.isChecked()
        s.pause_on_focus_loss = self.focus_check.isChecked()
        s.minimize_on_start = self.minimize_check.isChecked()
        s.remember_text = self.remember_check.isChecked()
        s.stop_hotkey = self.stop_hotkey_combo.currentText()
        s.pause_hotkey = self.pause_hotkey_combo.currentText()
        s.text = self.editor.toPlainText() if s.remember_text else ""

    def _on_setting_changed(self, *_: object) -> None:
        if self._loading:
            return
        self._read_ui_into_settings()
        self._sync_preset_combo()
        self._schedule_save()

    def _on_delay_changed(self, value: int) -> None:
        # The slider covers the useful range only; longer delays pin it to its maximum.
        position = min(value, self.delay_slider.maximum())
        if self.delay_slider.value() != position:
            self.delay_slider.blockSignals(True)
            self.delay_slider.setValue(position)
            self.delay_slider.blockSignals(False)
        self._update_speed_hint()
        self._on_setting_changed()

    def _update_speed_hint(self) -> None:
        delay = self.delay_spin.value()
        cps = 1000 / delay
        text = f"≈ {wpm_for_delay(delay):,} words/min · {cps:,.1f} characters/s"
        if delay < FAST_DELAY_WARNING_MS:
            text += "\n" + FAST_DELAY_WARNING
        self.speed_hint.setText(text)

    def _on_hotkeys_changed(self, *_: object) -> None:
        if self._loading:
            return
        self._on_setting_changed()
        self.register_hotkeys()

    def _schedule_save(self) -> None:
        if self._persist:
            self._save_timer.start()

    def save_settings(self) -> None:
        if not self._persist:
            return
        self._read_ui_into_settings()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64().data()).decode()
        try:
            settings.save(self.settings)
        except OSError as exc:
            log.warning("Could not save settings: %s", exc)
            self.statusBar().showMessage(f"Could not save settings: {exc}", 8000)

    def _restore_geometry(self) -> None:
        if self.settings.window_geometry:
            data = QByteArray.fromBase64(self.settings.window_geometry.encode())
            if self.restoreGeometry(data):
                return
        screen = QGuiApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            width, height = min(1080, area.width() - 80), min(720, area.height() - 80)
            self.resize(width, height)
            self.move(area.center().x() - width // 2, area.center().y() - height // 2)

    def restore_defaults(self) -> None:
        answer = QMessageBox.question(
            self,
            "Restore default settings",
            "Reset speed, timing, behaviour and hotkeys to their defaults?\n"
            "Your text and saved presets are kept.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        defaults = settings.Settings()
        defaults.presets = self.settings.presets
        defaults.theme = self.settings.theme
        self.settings = defaults
        self._load_settings_into_ui()
        self.register_hotkeys()
        self._schedule_save()

    # ================================================================== presets
    def _refresh_presets(self) -> None:
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItem(CUSTOM_PRESET)
        for name in settings.BUILTIN_PRESETS:
            self.preset_combo.addItem(name)
        if self.settings.presets:
            self.preset_combo.insertSeparator(self.preset_combo.count())
            for name in sorted(self.settings.presets, key=str.casefold):
                self.preset_combo.addItem(name)
        self.preset_combo.blockSignals(False)
        self._sync_preset_combo()

    def _all_presets(self) -> dict[str, settings.Preset]:
        return {**settings.BUILTIN_PRESETS, **self.settings.presets}

    def _sync_preset_combo(self) -> None:
        current = self.settings.preset()
        match = next((n for n, p in self._all_presets().items() if p == current), CUSTOM_PRESET)
        self.preset_combo.blockSignals(True)
        self.preset_combo.setCurrentText(match)
        self.preset_combo.blockSignals(False)
        self.delete_preset_button.setEnabled(match in self.settings.presets)

    def _on_preset_selected(self, index: int) -> None:
        preset = self._all_presets().get(self.preset_combo.itemText(index))
        if preset is None:
            return
        self.settings.apply_preset(preset)
        self._load_settings_into_ui()
        self._schedule_save()

    def save_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "Save preset", "Preset name:")
        if not ok:
            return
        name = name.strip()
        error = settings.validate_preset_name(name)
        if error:
            QMessageBox.warning(self, "Save preset", error)
            return
        if name not in self.settings.presets and len(self.settings.presets) >= settings.MAX_PRESETS:
            QMessageBox.warning(
                self, "Save preset", "You have reached the maximum number of presets."
            )
            return
        self._read_ui_into_settings()
        self.settings.presets[name] = self.settings.preset()
        self._refresh_presets()
        self._schedule_save()

    def delete_preset(self) -> None:
        name = self.preset_combo.currentText()
        if name in self.settings.presets:
            del self.settings.presets[name]
            self._refresh_presets()
            self._schedule_save()

    # ================================================================== editor
    def _on_text_changed(self) -> None:
        self._count_timer.start()
        if self.settings.remember_text:
            self._schedule_save()
        if self.session is None and self._last_outcome is not None:
            # The previous run's progress no longer describes the text in the editor.
            self.progress.setValue(0)
            self.progress_label.setText("")
            self._set_status("Ready", READY_HINT, "")
            self._last_outcome = None

    def _update_counts(self) -> None:
        text = self.editor.toPlainText()
        chars = len(text)
        lines = text.count("\n") + 1 if text else 0
        words = count_words(text)
        self.counter_label.setText(
            f"{chars:,} characters · {words:,} words · {lines:,} line{'s' if lines != 1 else ''}"
        )
        if self.session is None:
            self.start_button.setEnabled(bool(text.strip()))

    def paste_text(self) -> None:
        self.editor.setFocus()
        self.editor.paste()

    def insert_dummy_text(self) -> None:
        """Replace the editor text with the complete five-section dummy text (undo with Ctrl+Z)."""
        if self.session is not None:
            return
        self.editor.setFocus()
        self.editor.selectAll()
        self.editor.textCursor().insertText(dummy_text())  # keeps undo history

    def clear_text(self) -> None:
        if self.editor.toPlainText() and self.session is None:
            self.editor.selectAll()
            self.editor.textCursor().removeSelectedText()  # keeps undo history

    def open_file(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Open text file", "", "Text files (*.txt *.md *.csv *.log);;All files (*)"
        )
        if path_str:
            self.load_file(Path(path_str))

    def load_file(self, path: Path) -> bool:
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ValueError(f"File is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")
            data = path.read_bytes()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Open text file", f"Could not open the file:\n{exc}")
            return False
        for encoding in ("utf-8-sig", "utf-16", "cp1252"):
            try:
                text = data.decode(encoding)
                if encoding == "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
                    continue
                break
            except UnicodeDecodeError:
                continue
        else:
            text = data.decode("utf-8", errors="replace")
        self.editor.setPlainText(text)
        return True

    # ================================================================== typing control
    def build_config(self) -> engine.SessionConfig:
        self._read_ui_into_settings()
        return self.settings.session_config(self.editor.toPlainText())

    def start_typing(self) -> None:
        if self.session is not None:
            return  # never run two sessions at once
        config = self.build_config()
        errors = config.validate()
        if errors:
            self._set_status("Check settings", "\n".join(errors), "danger")
            QMessageBox.warning(self, "Cannot start", "\n".join(errors))
            return
        try:
            backend = self._backend_factory()
            focus = self._focus_factory()
            session = TypingSession(config, backend, focus, self.bridge)
            session.start()
        except engine.ConfigError as exc:
            self._set_status("Check settings", str(exc), "danger")
            QMessageBox.warning(self, "Cannot start", "\n".join(exc.errors))
            return
        except InputUnavailableError as exc:
            self._set_status("Action needed", str(exc).splitlines()[0], "warning")
            QMessageBox.warning(self, "Cannot type on this desktop", str(exc))
            return
        except Exception as exc:
            log.exception("Could not start typing")
            self._set_status("Error", str(exc), "danger")
            QMessageBox.critical(self, "Cannot start", str(exc))
            return
        self.session = session
        self._last_outcome = None
        self.progress.setValue(0)
        self.progress_label.setText(f"0 / {session.total_actions:,}")
        self._set_running_ui(paused=False)
        if config.start_delay_s <= 0:
            self._set_status("Starting", "", "accent")
        if self.settings.minimize_on_start:
            self.showMinimized()

    def toggle_pause(self) -> None:
        if self.session is None:
            return
        if self.session.state is State.PAUSED:
            self.session.resume()
        else:
            self.session.pause()

    def stop_typing(self) -> None:
        if self.session is not None:
            self.session.stop()
            self._set_status("Stopping", "", "warning")

    def reset(self) -> None:
        if self.session is not None:
            self.session.stop()
            self.session.join(1.0)
        self.progress.setValue(0)
        self.progress_label.setText("")
        self._set_status("Ready", READY_HINT, "")
        self._last_outcome = None

    # ================================================================== engine signals
    def _on_state(self, state: State, reason: PauseReason | None) -> None:
        if self.session is None:
            return
        if state is State.PAUSED:
            self._set_running_ui(paused=True)
            active = getattr(self, "_active_hotkeys", {"pause": self.settings.pause_hotkey})
            key = display_hotkey(active["pause"]) if active.get("pause") else None
            details = {
                PauseReason.USER: f"Press Resume{f' or {key}' if key else ''} to continue.",
                PauseReason.FOCUS_LOST: "The destination window changed. Click back into it, "
                + (f"then press {key} (or Resume here)." if key else "then press Resume here."),
                PauseReason.OWN_WINDOW: "AutoType Express was the active window. Click into the "
                + (f"destination window, then press {key}." if key else "destination window."),
            }
            self._set_status("Paused", details.get(reason or PauseReason.USER, ""), "warning")
            if reason is not PauseReason.USER:
                QApplication.beep()
        elif state is State.TYPING:
            self._set_running_ui(paused=False)
            self._set_status("Typing", self._target_text(), "accent")
        elif state is State.COUNTDOWN:
            self._set_running_ui(paused=False)

    def _target_text(self) -> str:
        title = self._target_title
        return f"Typing into “{title}”" if title else "Typing into the active window"

    def _on_countdown(self, seconds_left: float) -> None:
        if self.session is None or self.session.state is State.PAUSED:
            return
        if seconds_left > 0:
            self._set_status(
                f"Starting in {seconds_left:.1f} s",
                "Click into the window where the text should be typed.",
                "accent",
            )

    def _on_target(self, title: str) -> None:
        self._target_title = title
        self._set_status("Typing", self._target_text(), "accent")

    def _on_progress(self, done: int, total: int, repeat: int, repeats: int) -> None:
        self.progress.setValue(round(done / total * 1000) if total else 0)
        text = f"{done:,} / {total:,}"
        if repeats > 1:
            text += f" · repeat {repeat} of {repeats}"
        self.progress_label.setText(text)

    def _on_finished(self, outcome: Outcome, message: str, typed: int) -> None:
        self.session = None
        self._last_outcome = outcome
        self._target_title = ""
        tone = {Outcome.COMPLETED: "success", Outcome.CANCELLED: "warning"}.get(outcome, "danger")
        label = {Outcome.COMPLETED: "Completed", Outcome.CANCELLED: "Stopped"}.get(outcome, "Error")
        if outcome is Outcome.COMPLETED:
            self.progress.setValue(self.progress.maximum())
        self._set_status(label, message, tone)
        self._set_idle_ui()
        if self.isMinimized():
            self.showNormal()
        if outcome is Outcome.FAILED:
            QMessageBox.warning(self, "Typing stopped", message)

    # ================================================================== UI state helpers
    def _set_status(self, label: str, detail: str, tone: str) -> None:
        self.status_pill.setText(label)
        self.status_pill.setProperty("tone", tone)
        self._restyle(self.status_pill)
        self.status_detail.setText(detail)

    def _set_running_ui(self, *, paused: bool) -> None:
        self.start_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.pause_button.setText("Resume" if paused else "Pause")
        self.pause_button.setProperty("iconName", "play" if paused else "pause")
        self.pause_button.setIcon(
            icons.icon("play" if paused else "pause", self._palette.text, self._palette.text_muted)
        )
        self.editor.setReadOnly(True)
        self.settings_panel.setEnabled(False)
        for b in self._editor_tools:
            b.setEnabled(False)

    def _set_idle_ui(self) -> None:
        self.start_button.setEnabled(bool(self.editor.toPlainText().strip()))
        self.pause_button.setEnabled(False)
        self.pause_button.setText("Pause")
        # The theme refresh redraws icons from this property, so keep it in step with the icon.
        self.pause_button.setProperty("iconName", "pause")
        self.pause_button.setIcon(icons.icon("pause", self._palette.text, self._palette.text_muted))
        self.stop_button.setEnabled(False)
        self.editor.setReadOnly(False)
        self.settings_panel.setEnabled(True)
        for b in self._editor_tools:
            b.setEnabled(True)

    # ================================================================== hotkeys
    def register_hotkeys(self) -> None:
        """Register the chosen hotkeys. If the desktop or another app already uses one, fall back
        to the next free combination for that action, and show what is actually active."""
        self.unregister_hotkeys()
        self._hotkeys_available = False
        self._active_hotkeys: dict[str, str | None] = {"stop": None, "pause": None}
        actions = {
            "stop": (self.settings.stop_hotkey, settings.STOP_HOTKEYS,
                     self.hotkey_bridge.stop_pressed.emit),
            "pause": (self.settings.pause_hotkey, settings.PAUSE_HOTKEYS,
                      self.hotkey_bridge.pause_pressed.emit),
        }  # fmt: skip
        queues = {
            name: [chosen] + [c for c in choices if c != chosen]
            for name, (chosen, choices, _cb) in actions.items()
        }
        unavailable: dict[str, str] = {}
        try:
            while True:
                current = {name: q[0] for name, q in queues.items() if q}
                if not current:
                    break
                hotkeys = create_hotkeys(
                    {combo: actions[name][2] for name, combo in current.items()}
                )
                if hotkeys is None:
                    break
                hotkeys.start()
                failed = {name: combo for name, combo in current.items() if combo in hotkeys.failed}
                if not failed or all(len(queues[name]) == 1 for name in failed):
                    self._hotkeys = hotkeys
                    for name, combo in current.items():
                        if name not in failed:
                            self._active_hotkeys[name] = combo
                    unavailable.update({c: hotkeys.failed[c] for c in failed.values()})
                    break
                # Try the next combination for each action that failed; register again so
                # that only one hotkey service (and one grab per action) exists at a time.
                hotkeys.stop()
                for name, combo in failed.items():
                    unavailable[combo] = hotkeys.failed[combo]
                    if len(queues[name]) > 1:
                        queues[name].pop(0)
            self._hotkeys_available = any(self._active_hotkeys.values())
            if unavailable:
                problems = "; ".join(f"{display_hotkey(k)}: {v}" for k, v in unavailable.items())
                log.info("Hotkeys unavailable: %s", problems)
                labels = {"stop": "Emergency stop", "pause": "Pause/Resume"}
                using = ", ".join(
                    f"{labels[name]} uses {display_hotkey(combo)}"
                    for name, combo in self._active_hotkeys.items()
                    if combo and combo != actions[name][0]
                )
                self.statusBar().showMessage(
                    f"Hotkey unavailable - {problems}" + (f". {using} instead." if using else ""),
                    15000,
                )
        except Exception:
            log.exception("Could not register global hotkeys")
        self._update_hotkey_label()

    def unregister_hotkeys(self) -> None:
        hotkeys = self._hotkeys
        self._hotkeys = None
        if hotkeys is not None:
            hotkeys.stop()  # type: ignore[attr-defined]

    def _update_hotkey_label(self) -> None:
        if not getattr(self, "_hotkeys_available", True):
            self.hotkey_label.setText(
                "Global hotkeys are not available on this desktop   ·   "
                "Use Stop or Esc in this window"
            )
            return
        active = getattr(
            self,
            "_active_hotkeys",
            {"stop": self.settings.stop_hotkey, "pause": self.settings.pause_hotkey},
        )

        def shown(name: str) -> str:
            combo = active.get(name)
            return display_hotkey(combo) if combo else "not available"

        self.hotkey_label.setText(
            f"Emergency stop: {shown('stop')}   ·   Pause/Resume: {shown('pause')}   ·   "
            "Works from any window"
        )

    def show_platform_notice(self) -> None:
        """Explain up front when typing cannot work yet (Wayland, macOS permission)."""
        kind = session_type()
        if kind == WAYLAND:
            problem: str | None = WAYLAND_MESSAGE
        elif kind == UNKNOWN:
            problem = UNKNOWN_MESSAGE
        else:
            problem = permission_problem()
        if problem:
            self._set_status("Action needed", problem.splitlines()[0], "warning")

    # ================================================================== misc
    def show_about(self) -> None:
        from autotype_express.ui.about import AboutDialog

        AboutDialog(self, settings.settings_path()).exec()

    def _open_url(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def _open_settings_folder(self) -> None:
        folder = settings.config_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.session is not None:
            self.session.stop()
            self.session.join(2.0)
        self.unregister_hotkeys()
        self._save_timer.stop()
        self.save_settings()
        super().closeEvent(event)
