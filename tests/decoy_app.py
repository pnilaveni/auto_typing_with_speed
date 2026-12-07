"""Child process for the integration tests: a separate application with one text window.

    python tests/decoy_app.py

It stands for "another app" the user switches to while AutoType Express is typing. Prints
``READY <pid>`` when its window is shown, then answers commands read from stdin:

* ``focus``: activate its window, as clicking it would; prints ``FOCUSED``
* ``text``: prints ``TEXT <json of the text typed into its window>``
* ``clear``: clears the text; prints ``CLEARED``
* ``quit``: exits

Sends no keystrokes itself.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading

TITLE = "AutoType Express integration test - other app"


def main() -> int:
    import tkinter as tk

    from autotype_express import platform
    from tests.test_integration_typing import _activate, _x11_set_pid

    root = tk.Tk()
    root.title(TITLE)
    root.geometry("+460+420")
    widget = tk.Text(root, width=50, height=6)
    widget.pack()
    root.update()
    if platform.session_type() == platform.X11:
        _x11_set_pid(root)  # this process's pid, so trackers see a different app

    commands: queue.Queue[str] = queue.Queue()

    def read_stdin() -> None:
        for line in sys.stdin:
            commands.put(line.strip())
        commands.put("quit")

    threading.Thread(target=read_stdin, daemon=True).start()

    def poll() -> None:
        while not commands.empty():
            command = commands.get()
            if command == "focus":
                _activate(root, widget)
                print("FOCUSED", flush=True)
            elif command == "text":
                print("TEXT " + json.dumps(widget.get("1.0", "end-1c")), flush=True)
            elif command == "clear":
                widget.delete("1.0", "end")
                print("CLEARED", flush=True)
            elif command == "quit":
                root.destroy()
                return
        root.after(10, poll)

    print(f"READY {os.getpid()}", flush=True)
    root.after(10, poll)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
