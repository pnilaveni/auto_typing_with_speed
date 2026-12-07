"""Child process for the integration tests: registers global hotkeys inside a real Qt event
loop (as the app does) and reports each hotkey press on stdout.

    python tests/hotkey_probe.py SECONDS COMBO [COMBO ...]

Prints ``READY <json of failed registrations>``, then ``HOTKEY <combo>`` for every press, and
exits after SECONDS. Sends no keystrokes itself.
"""

from __future__ import annotations

import json
import sys


def main() -> int:
    seconds = float(sys.argv[1])
    combos = sys.argv[2:]

    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication, QLabel

    from autotype_express import platform

    app = QApplication(sys.argv[:1])
    label = QLabel("AutoType Express hotkey probe")
    label.show()

    class Bridge(QObject):
        pressed = Signal(str)

    bridge = Bridge()
    bridge.pressed.connect(lambda combo: print(f"HOTKEY {combo}", flush=True))

    def callback(combo: str):  # type: ignore[no-untyped-def]
        return lambda: bridge.pressed.emit(combo)

    service = platform.create_hotkeys({combo: callback(combo) for combo in combos})
    if service is None:
        print("READY " + json.dumps(dict.fromkeys(combos, "not available")), flush=True)
        return 0
    service.start()
    print("READY " + json.dumps(service.failed), flush=True)
    QTimer.singleShot(int(seconds * 1000), app.quit)
    app.exec()
    service.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
