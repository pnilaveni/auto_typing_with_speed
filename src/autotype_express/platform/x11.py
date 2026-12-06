"""Linux/BSD X11 implementation using python-xlib.

* Keystrokes: the XTEST extension (``XTestFakeKeyEvent``). Characters that exist on the current
  keyboard layout use their own key (with Shift when needed). Any other character is typed by
  temporarily assigning its keysym to an unused key code, which is how X11 tools such as
  xdotool type arbitrary Unicode. A few spare key codes are used in rotation so a slow
  application has time to see each keymap change, and they are cleared afterwards.
* Focus: ``_NET_ACTIVE_WINDOW`` (EWMH) with the X input focus as a fallback; the owning process
  comes from ``_NET_WM_PID``.
* Global hotkeys: ``XGrabKey`` on the root window, on a separate X connection and thread. Only the
  configured key combinations are grabbed; other typing is never observed.

Wayland sessions are not handled here (see ``autotype_express.platform``).
"""

from __future__ import annotations

import logging
import os
import select
import threading
import time
from collections.abc import Callable
from typing import Any

from autotype_express.platform import InputUnavailableError, hotkeys
from autotype_express.text import ActionKind, KeyAction

log = logging.getLogger(__name__)

XK_RETURN = 0xFF0D
XK_TAB = 0xFF09
XK_SHIFT_L = 0xFFE1
_MODIFIER_KEYSYMS = (
    0xFFE3, 0xFFE4,  # Control_L/R
    0xFFE9, 0xFFEA,  # Alt_L/R
    0xFFE7, 0xFFE8,  # Meta_L/R
    0xFFEB, 0xFFEC,  # Super_L/R
)  # fmt: skip
SCRATCH_KEYS = 4

_HOTKEY_KEYSYMS = {
    **{f"f{i}": 0xFFBE + i - 1 for i in range(1, 25)},
    "pause": 0xFF13,
    "escape": 0xFF1B,
    "space": 0x0020,
    "end": 0xFF57,
    "home": 0xFF50,
    "insert": 0xFF63,
    "delete": 0xFFFF,
}


def keysym_for_char(ch: str) -> int:
    """X keysym for one character: Latin-1 keysyms equal the code point, the rest use the
    Unicode keysym range (0x01000000 + code point)."""
    code = ord(ch)
    if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF:
        return code
    return 0x01000000 | code


def _open_display() -> Any:
    try:
        from Xlib import display  # type: ignore[import-untyped]
        from Xlib.error import DisplayError  # type: ignore[import-untyped]
    except ImportError as exc:  # pragma: no cover - packaging problem
        raise InputUnavailableError(f"The X11 library is missing: {exc}") from exc
    try:
        return display.Display()
    except DisplayError as exc:
        raise InputUnavailableError(f"Cannot connect to the X server: {exc}") from exc


# ------------------------------------------------------------------------------- keyboard
class XTestKeyboard:
    def __init__(self) -> None:
        self._d = _open_display()
        if not self._d.has_extension("XTEST"):
            raise InputUnavailableError("The X server does not support the XTEST extension.")
        from Xlib import X  # type: ignore[import-untyped]
        from Xlib.ext import xtest  # type: ignore[import-untyped]

        self._X = X
        self._xtest = xtest
        self._lock = threading.Lock()
        self._load_keymap()
        self._shift = self._lookup.get(XK_SHIFT_L, (0, 0))[0]
        self._modifier_codes = [self._lookup[k][0] for k in _MODIFIER_KEYSYMS if k in self._lookup]
        self._scratch = self._find_scratch_codes()
        self._scratch_next = 0
        self._scratch_map: dict[int, int] = {}  # keysym -> scratch keycode

    def _load_keymap(self) -> None:
        d = self._d
        first = d.display.info.min_keycode
        count = d.display.info.max_keycode - first + 1
        self._first, self._count = first, count
        self._mapping = d.get_keyboard_mapping(first, count)
        lookup: dict[int, tuple[int, int]] = {}
        for offset, syms in enumerate(self._mapping):
            for level in (0, 1):  # group 1, without and with Shift
                if level < len(syms) and syms[level] and syms[level] not in lookup:
                    lookup[syms[level]] = (first + offset, level)
        self._lookup = lookup

    def _find_scratch_codes(self) -> list[int]:
        codes = [self._first + offset for offset, syms in enumerate(self._mapping) if not any(syms)]
        return codes[-SCRATCH_KEYS:]

    def _key(self, code: int, down: bool) -> None:
        self._xtest.fake_input(self._d, self._X.KeyPress if down else self._X.KeyRelease, code)

    def _tap(self, code: int, shift: bool) -> None:
        if shift and self._shift:
            self._key(self._shift, True)
        self._key(code, True)
        self._key(code, False)
        if shift and self._shift:
            self._key(self._shift, False)
        self._d.sync()

    def _scratch_code(self, keysym: int) -> int:
        if keysym in self._scratch_map:
            return self._scratch_map[keysym]
        if not self._scratch:
            raise InputUnavailableError(
                "No spare key code is free on this X server, so characters that are not on the "
                "keyboard layout cannot be typed."
            )
        code = self._scratch[self._scratch_next % len(self._scratch)]
        self._scratch_next += 1
        for old, mapped in list(self._scratch_map.items()):
            if mapped == code:
                del self._scratch_map[old]
        self._d.change_keyboard_mapping(code, [(keysym, keysym)])
        self._d.sync()
        time.sleep(0.01)  # let clients process the MappingNotify before the key press
        self._scratch_map[keysym] = code
        return code

    def send(self, action: KeyAction) -> None:
        with self._lock:
            if action.kind is ActionKind.ENTER:
                self._tap(self._lookup[XK_RETURN][0], False)
                return
            if action.kind is ActionKind.TAB:
                self._tap(self._lookup[XK_TAB][0], False)
                return
            for ch in action.char:
                keysym = keysym_for_char(ch)
                found = self._lookup.get(keysym)
                if found is not None:
                    self._tap(found[0], shift=found[1] == 1)
                else:
                    self._tap(self._scratch_code(keysym), False)

    def modifiers_held(self) -> bool:
        keys = self._d.query_keymap()  # 32 bytes, one bit per key code
        return any(keys[code // 8] & (1 << (code % 8)) for code in self._modifier_codes)

    def close(self) -> None:
        with self._lock:
            for code in self._scratch_map.values():
                self._d.change_keyboard_mapping(code, [(0, 0)])
            self._scratch_map.clear()
            self._d.sync()
            self._d.close()

    def __del__(self) -> None:  # pragma: no cover - best effort clean-up
        try:
            if self._scratch_map:
                self.close()
        except Exception:
            log.debug("Could not restore the keyboard mapping", exc_info=True)


# ---------------------------------------------------------------------------------- focus
class X11FocusTracker:
    def __init__(self) -> None:
        self._d = _open_display()
        self._root = self._d.screen().root
        self._pid = os.getpid()
        atom = self._d.intern_atom
        self._active = atom("_NET_ACTIVE_WINDOW")
        self._wm_pid = atom("_NET_WM_PID")
        self._net_name = atom("_NET_WM_NAME")
        self._utf8 = atom("UTF8_STRING")

    def _window(self, handle: int) -> Any:
        return self._d.create_resource_object("window", handle)

    def foreground(self) -> int | None:
        try:
            prop = self._root.get_full_property(self._active, 0)
            if prop is not None and prop.value and prop.value[0]:
                return int(prop.value[0])
            focus = self._d.get_input_focus().focus
            return int(focus.id) if hasattr(focus, "id") and focus.id > 1 else None
        except Exception:
            log.debug("Could not read the active window", exc_info=True)
            return None

    def _toplevel_pid(self, handle: int) -> int | None:
        window = self._window(handle)
        for _ in range(16):  # walk up from a child window to its top-level window
            prop = window.get_full_property(self._wm_pid, 0)
            if prop is not None and prop.value:
                return int(prop.value[0])
            tree = window.query_tree()
            if not tree.parent or tree.parent.id == self._root.id:
                return None
            window = tree.parent
        return None

    def is_own_window(self, handle: int | None) -> bool:
        if not handle:
            return False
        try:
            return self._toplevel_pid(handle) == self._pid
        except Exception:
            return False

    def title(self, handle: int | None) -> str:
        if not handle:
            return ""
        try:
            window = self._window(handle)
            prop = window.get_full_property(self._net_name, self._utf8)
            if prop is not None and prop.value:
                value = prop.value
                return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
            return str(window.get_wm_name() or "")
        except Exception:
            return ""


# -------------------------------------------------------------------------------- hotkeys
class X11Hotkeys:
    """Grabs the configured key combinations on the root window."""

    def __init__(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings = bindings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._d: Any = None
        self.failed: dict[str, str] = {}
        self._grabs: dict[tuple[int, int], Callable[[], None]] = {}

    def start(self) -> None:
        try:
            self._d = _open_display()
        except InputUnavailableError as exc:
            self.failed = dict.fromkeys(self._bindings, str(exc))
            return
        from Xlib import X
        from Xlib.error import CatchError  # type: ignore[import-untyped]

        d = self._d
        root = d.screen().root
        mods = {"ctrl": X.ControlMask, "alt": X.Mod1Mask, "shift": X.ShiftMask, "win": X.Mod4Mask}
        # Also grab with Caps Lock and Num Lock on, which X reports as extra modifiers.
        extras = (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask)
        for text, callback in self._bindings.items():
            try:
                parsed = hotkeys.parse(text)
            except ValueError as exc:
                self.failed[text] = str(exc)
                continue
            keysym = _HOTKEY_KEYSYMS.get(parsed.key) or ord(parsed.key)
            code = d.keysym_to_keycode(keysym)
            if not code:
                self.failed[text] = "this key is not on the keyboard layout"
                continue
            mask = 0
            for name in parsed.modifiers:
                mask |= mods[name]
            catcher = CatchError()
            for extra in extras:
                root.grab_key(
                    code, mask | extra, True, X.GrabModeAsync, X.GrabModeAsync, onerror=catcher
                )
            d.sync()
            if catcher.get_error():
                self.failed[text] = "already in use by another application"
                for extra in extras:
                    root.ungrab_key(code, mask | extra)
                continue
            self._grabs[(code, mask)] = callback
        self._relevant = X.ControlMask | X.Mod1Mask | X.ShiftMask | X.Mod4Mask
        self._key_press = X.KeyPress
        self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        d = self._d
        fd = d.fileno()
        while not self._stop.is_set():
            readable, _, _ = select.select([fd], [], [], 0.2)
            if not readable and not d.pending_events():
                continue
            while d.pending_events():
                event = d.next_event()
                if event.type != self._key_press:
                    continue
                callback = self._grabs.get((event.detail, event.state & self._relevant))
                if callback is not None:
                    try:
                        callback()
                    except Exception:
                        log.exception("Hotkey callback failed")

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(2.0)
            self._thread = None
        if self._d is not None:
            try:
                root = self._d.screen().root
                for code, mask in self._grabs:
                    for extra in (0, 0x02, 0x10, 0x12):  # none, Lock, Mod2 (Num Lock), both
                        root.ungrab_key(code, mask | extra)
                self._d.sync()
                self._d.close()
            except Exception:
                log.debug("Error while releasing hotkeys", exc_info=True)
            self._d = None
