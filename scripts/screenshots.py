"""Render README screenshots of the main window (light and dark) without typing anything.

Usage:  python scripts/screenshots.py [output_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication

from autotype_express import settings
from autotype_express.engine import PauseReason, State
from autotype_express.ui.main_window import MainWindow

SAMPLE = (
    "Dear team,\n\n"
    "Thanks for joining today's demo of AutoType Express. ✨\n"
    "It types any Unicode text — café, naïve, 日本語, emoji 👋 — at the speed you choose.\n\n"
    '\tTabs, punctuation ("quotes", 50% off!) and multiple lines are preserved.\n'
)


def capture(out_dir: Path) -> list[Path]:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    written = []
    for theme_name in ("light", "dark"):
        window = MainWindow(settings.Settings(theme=theme_name, jitter_pct=20), persist=False)
        window.editor.setPlainText(SAMPLE)
        window.resize(QSize(1060, 700))
        window.show()
        window._update_counts()
        app.processEvents()
        path = out_dir / f"main-{theme_name}.png"
        window.grab().save(str(path))
        written.append(path)

        # Simulated "typing" state for the second shot (no keystrokes are sent).
        window._count_timer.stop()
        window.session = object()  # type: ignore[assignment]  # pretend a session runs
        window._set_running_ui(paused=False)
        window._set_status("Typing", "Typing into “Untitled - Notepad”", "accent")
        window._on_progress(132, 310, 1, 1)
        app.processEvents()
        path = out_dir / f"typing-{theme_name}.png"
        window.grab().save(str(path))
        written.append(path)
        window._on_state(State.PAUSED, PauseReason.FOCUS_LOST)
        app.processEvents()
        path = out_dir / f"paused-{theme_name}.png"
        window.grab().save(str(path))
        written.append(path)
        window.session = None
        window.close()
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("docs/images")
    target.mkdir(parents=True, exist_ok=True)
    for p in capture(target):
        print(p)
