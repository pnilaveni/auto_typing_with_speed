"""Application entry point."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from types import TracebackType

from autotype_express import settings
from autotype_express._meta import APP_ID, APP_NAME, PUBLISHER, __version__

log = logging.getLogger("autotype_express")


def _setup_logging() -> Path | None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    try:
        log_dir = settings.config_dir() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "autotype-express.log"
        # Rotate at start-up (keeps one previous log). Avoids logging.handlers, which would
        # pull networking/SSL modules into the packaged executable.
        if log_file.exists() and log_file.stat().st_size > 512 * 1024:
            log_file.replace(log_file.with_suffix(".log.1"))
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
        return log_file
    except OSError:
        return None


def _install_exception_hooks() -> None:
    """Log unexpected errors and show them, instead of letting the app vanish silently."""

    def gui_hook(
        exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        log.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    f"{APP_NAME} - unexpected error",
                    "An unexpected error occurred. The application will keep running, but "
                    "please report this problem.\n\n"
                    + "".join(traceback.format_exception_only(exc_type, exc)).strip(),
                )
        except Exception:  # noqa: S110  # nosec B110 - last-resort handler must never raise
            pass

    def thread_hook(args: threading.ExceptHookArgs) -> None:
        log.critical(
            "Unhandled exception in thread %s",
            args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),  # type: ignore[arg-type]
        )

    sys.excepthook = gui_hook
    threading.excepthook = thread_hook


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{PUBLISHER}.{APP_ID}")
        except (AttributeError, OSError):
            pass


def _activate_running_instance() -> bool:
    """Bring the already-running window forward. Returns False if that was not possible."""
    if sys.platform != "win32":
        return False
    try:
        from autotype_express.platform import win32

        return win32.activate_existing_window(APP_NAME, sys.executable)
    except OSError:
        log.exception("Could not activate the running instance")
        return False


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="AutoTypeExpress", description=APP_NAME)
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument(
        "--self-test", action="store_true", help="run a built-in smoke test and exit (0 = pass)"
    )
    parser.add_argument("--self-test-report", type=Path, help="write the self-test result here")
    parser.add_argument(
        "--gui-smoke-test",
        type=float,
        metavar="SECONDS",
        help="open the real window on the native display for SECONDS, then exit (0 = shown)",
    )
    parser.add_argument("--screenshot", type=Path, help="with --gui-smoke-test: save a PNG here")
    args, _unknown = parser.parse_known_args(argv)
    return args


# ---------------------------------------------------------------------------- self test
class _RecordingBackend:
    def __init__(self) -> None:
        self.actions: list[object] = []

    def send(self, action: object) -> None:
        self.actions.append(action)

    def modifiers_held(self) -> bool:
        return False


def _dummy_text_intact() -> bool:
    """The bundled dummy-text resource is present and byte-for-byte unchanged."""
    import zlib

    from autotype_express import text

    try:
        sample = text.dummy_text()
    except (OSError, UnicodeDecodeError):
        return False
    lines = sample.split("\n")
    return (
        len(sample) == text.DUMMY_TEXT_LENGTH
        and zlib.crc32(sample.encode("utf-8")) == text.DUMMY_TEXT_CRC32
        and tuple(lines[0::3]) == text.DUMMY_TEXT_SECTIONS
    )


def run_self_test() -> dict[str, object]:
    """Exercise the packaged app without sending real keystrokes. Used by CI."""
    from PySide6.QtWidgets import QApplication

    from autotype_express.engine import SessionConfig, TypingSession
    from autotype_express.platform import NullFocusTracker
    from autotype_express.text import ActionKind
    from autotype_express.ui.main_window import MainWindow

    checks: dict[str, object] = {"version": __version__, "python": sys.version.split()[0]}
    app = QApplication.instance() or QApplication([])

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "settings.json"
        s = settings.Settings(char_delay_ms=7, theme="dark")
        settings.save(s, path)
        checks["settings_roundtrip"] = settings.load(path).char_delay_ms == 7

    window = MainWindow(settings.Settings(theme="dark"), persist=False)
    window.show()
    app.processEvents()
    checks["window"] = window.isVisible()
    checks["icon"] = not window.windowIcon().isNull()
    window.close()

    backend = _RecordingBackend()
    config = SessionConfig(text="Héllo, 世界 👋\r\nTab\there", char_delay_ms=1, start_delay_s=0)
    session = TypingSession(config, backend, NullFocusTracker())
    session.start()
    checks["session_finished"] = session.finished.wait(10)
    chars = "".join(getattr(a, "char", "") for a in backend.actions)
    kinds = [getattr(a, "kind", None) for a in backend.actions]
    checks["unicode"] = chars == "Héllo, 世界 👋Tabhere"
    checks["enter_and_tab"] = (
        kinds.count(ActionKind.ENTER) == 1 and kinds.count(ActionKind.TAB) == 1
    )
    checks["dummy_text"] = _dummy_text_intact()

    checks.update(_platform_checks())
    checks["passed"] = all(v for k, v in checks.items() if isinstance(v, bool))
    return checks


def _platform_checks() -> dict[str, object]:
    """Check that this platform's backend modules and libraries are present in the build."""
    from autotype_express.platform import session_type

    checks: dict[str, object] = {"platform": sys.platform, "session": session_type()}
    if sys.platform == "win32":
        import ctypes

        from autotype_express.platform import win32

        checks["input_struct_size"] = ctypes.sizeof(win32.INPUT) == (
            40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        )
    elif sys.platform == "darwin":
        import ApplicationServices  # type: ignore[import-not-found]  # noqa: F401
        import Quartz  # type: ignore[import-not-found]

        from autotype_express.platform import hotkeys, macos

        checks["quartz_events"] = callable(Quartz.CGEventKeyboardSetUnicodeString)
        checks["hotkey_codes"] = hotkeys.mac_hotkey_codes("Ctrl+Alt+Esc") == (0x1800, 0x35)
        checks["carbon"] = bool(macos._carbon())
        with macos.user_initiated_activity("Self-test"):
            from Foundation import NSProcessInfo  # type: ignore[import-not-found]

            checks["timing_activity"] = NSProcessInfo.processInfo() is not None
    else:
        from Xlib.ext import xtest  # type: ignore[import-untyped]

        from autotype_express.platform import x11

        checks["xtest_module"] = callable(xtest.fake_input)
        checks["unicode_keysym"] = x11.keysym_for_char("€") == 0x010020AC
    return checks


def run_gui_smoke_test(seconds: float, screenshot: Path | None) -> dict[str, object]:
    """Show the real window with the native platform plugin (no keystrokes are sent)."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from autotype_express.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv[:1])
    result: dict[str, object] = {"qt_platform": QApplication.platformName()}
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AUTOTYPE_EXPRESS_CONFIG_DIR"] = tmp
        window = MainWindow(settings.Settings(), persist=False)
        window.show()
        window.register_hotkeys()
        window.show_platform_notice()

        def finish() -> None:
            result["visible"] = window.isVisible()
            result["size"] = [window.width(), window.height()]
            result["hotkeys"] = window.hotkey_label.text()
            result["status"] = f"{window.status_pill.text()}: {window.status_detail.text()}"
            if screenshot is not None:
                result["screenshot"] = window.grab().save(str(screenshot))
            window.close()
            app.quit()

        QTimer.singleShot(int(seconds * 1000), finish)
        app.exec()
    result["passed"] = bool(result.get("visible")) and result.get("screenshot", True) is True
    return result


# ------------------------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0

    if args.self_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        started = time.perf_counter()
        try:
            result = run_self_test()
        except Exception as exc:
            result = {"passed": False, "error": repr(exc), "trace": traceback.format_exc()}
        result["seconds"] = round(time.perf_counter() - started, 2)
        report = json.dumps(result, indent=2)
        if args.self_test_report:
            args.self_test_report.write_text(report, encoding="utf-8")
        if sys.stdout:
            print(report)
        return 0 if result.get("passed") else 1

    if args.gui_smoke_test is not None:
        try:
            result = run_gui_smoke_test(args.gui_smoke_test, args.screenshot)
        except Exception as exc:
            result = {"passed": False, "error": repr(exc), "trace": traceback.format_exc()}
        if sys.stdout:
            print(json.dumps(result, indent=2))
        return 0 if result.get("passed") else 1

    log_file = _setup_logging()
    _install_exception_hooks()
    _set_windows_app_id()
    log.info("Starting %s %s (log: %s)", APP_NAME, __version__, log_file)

    from PySide6.QtCore import QLockFile, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QMessageBox

    from autotype_express.ui.main_window import MainWindow

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(PUBLISHER)

    settings.config_dir().mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(settings.config_dir() / "instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        log.info("Another instance is running")
        if _activate_running_instance():
            return 0
        box = QMessageBox(QMessageBox.Icon.Information, APP_NAME, f"{APP_NAME} is already running.")
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.exec()
        return 0

    window = MainWindow(settings.load())
    app.styleHints().colorSchemeChanged.connect(lambda *_: window.on_system_theme_changed())
    window.show()
    window.register_hotkeys()
    window.show_platform_notice()
    code = app.exec()
    lock.unlock()
    log.info("Exiting with code %s", code)
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
