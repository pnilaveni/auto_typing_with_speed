"""Windows implementation using documented Win32 APIs only.

* Keystrokes: ``SendInput`` with ``KEYEVENTF_UNICODE`` so any Unicode character can be typed
  regardless of the keyboard layout. Enter and Tab are sent as real virtual keys.
* Focus: ``GetForegroundWindow`` / ``GetWindowThreadProcessId``.
* Global hotkeys: ``RegisterHotKey`` on a dedicated message-loop thread. No low-level keyboard
  hooks are installed, so the application never observes what the user types.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes

from autotype_express.platform import InputBlockedError
from autotype_express.text import ActionKind, KeyAction, utf16_units

if sys.platform != "win32":  # lets type checkers skip this module elsewhere
    raise ImportError("This module is for Windows only")

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0

VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_LWIN = 0x5B
VK_RWIN = 0x5C


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class _INPUTUNION(ctypes.Union):
    _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = (("type", wintypes.DWORD), ("u", _INPUTUNION))


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
)
user32.GetMessageW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
)
user32.PeekMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = (
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.argtypes = ()
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def _key_input(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def build_inputs(action: KeyAction) -> list[INPUT]:
    """Build the INPUT records (key down + key up) for one action."""
    if action.kind is ActionKind.ENTER:
        vk = VK_RETURN
    elif action.kind is ActionKind.TAB:
        vk = VK_TAB
    else:
        records: list[INPUT] = []
        for unit in utf16_units(action.char):
            records.append(_key_input(scan=unit, flags=KEYEVENTF_UNICODE))
            records.append(_key_input(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        return records
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    return [_key_input(vk=vk, scan=scan), _key_input(vk=vk, scan=scan, flags=KEYEVENTF_KEYUP)]


class SendInputKeyboard:
    """Keyboard backend built on ``SendInput``."""

    _MODIFIERS = (VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)

    def send(self, action: KeyAction) -> None:
        records = build_inputs(action)
        array = (INPUT * len(records))(*records)
        sent = user32.SendInput(len(records), array, ctypes.sizeof(INPUT))
        if sent != len(records):
            err = ctypes.get_last_error()
            raise InputBlockedError(
                "Windows blocked the keystrokes"
                + (f" (error {err})" if err else "")
                + ". The destination window may be running as administrator, or a secure "
                "screen (UAC prompt, lock screen) is active."
            )

    def modifiers_held(self) -> bool:
        return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in self._MODIFIERS)


class Win32FocusTracker:
    def __init__(self) -> None:
        self._pid = os.getpid()

    def foreground(self) -> int | None:
        hwnd = user32.GetForegroundWindow()
        return int(hwnd) if hwnd else None

    def is_own_window(self, handle: int | None) -> bool:
        if not handle:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        return pid.value == self._pid

    def title(self, handle: int | None) -> str:
        if not handle:
            return ""
        length = user32.GetWindowTextLengthW(handle)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(handle, buf, length + 1)
        return buf.value


# --------------------------------------------------------------------------- single instance

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL


def _process_image(pid: int) -> str:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def activate_existing_window(title: str, image_path: str) -> bool:
    """Bring forward the visible window titled ``title`` of another running copy of this program.

    Only windows owned by a process started from the same executable name are considered, so
    an unrelated window that happens to have the same title is never touched.
    """
    own_pid = os.getpid()
    wanted = os.path.basename(image_path).lower()
    found: list[int] = []

    def _visit(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length != len(title):
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if buf.value != title:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        if os.path.basename(_process_image(pid.value)).lower() == wanted:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(WNDENUMPROC(_visit), 0)
    if not found:
        return False
    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Allowed because the new instance was just started by the user and owns the foreground.
    user32.SetForegroundWindow(hwnd)
    return True


# --------------------------------------------------------------------------- global hotkeys

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_USER = 0x0400
PM_NOREMOVE = 0x0000

_MODIFIER_NAMES = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_NAMED_KEYS = {
    **{f"f{i}": 0x70 + i - 1 for i in range(1, 25)},
    "pause": 0x13,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "end": 0x23,
    "home": 0x24,
    "insert": 0x2D,
    "delete": 0x2E,
}


def parse_hotkey(text: str) -> tuple[int, int]:
    """Parse ``"Ctrl+Shift+F12"`` into ``(modifiers, virtual_key)``."""
    parts = [p.strip().lower() for p in text.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty hotkey")
    mods = 0
    for part in parts[:-1]:
        if part not in _MODIFIER_NAMES:
            raise ValueError(f"Unknown modifier {part!r} in hotkey {text!r}")
        mods |= _MODIFIER_NAMES[part]
    key = parts[-1]
    if key in _NAMED_KEYS:
        vk = _NAMED_KEYS[key]
    elif len(key) == 1 and key.isascii() and key.isalnum():
        vk = ord(key.upper())
    else:
        raise ValueError(f"Unsupported key {key!r} in hotkey {text!r}")
    return mods, vk


class GlobalHotkeys:
    """Registers system-wide hotkeys and calls back (on a background thread) when pressed."""

    def __init__(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings = bindings
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self.failed: dict[str, str] = {}  # hotkey text -> reason

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)

    def stop(self) -> None:
        if self._thread and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(2.0)
        self._thread = None

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        # Make sure the thread has a message queue before anyone posts to it.
        user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, PM_NOREMOVE)
        callbacks: dict[int, Callable[[], None]] = {}
        for ident, (text, callback) in enumerate(self._bindings.items(), start=1):
            try:
                mods, vk = parse_hotkey(text)
            except ValueError as exc:
                self.failed[text] = str(exc)
                continue
            if user32.RegisterHotKey(None, ident, mods | MOD_NOREPEAT, vk):
                callbacks[ident] = callback
            else:
                self.failed[text] = "already in use by another application"
        self._ready.set()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in callbacks:
                    try:
                        callbacks[msg.wParam]()
                    except Exception:  # never let a callback kill the hotkey thread
                        log.exception("Hotkey callback failed")
        finally:
            for ident in callbacks:
                user32.UnregisterHotKey(None, ident)
