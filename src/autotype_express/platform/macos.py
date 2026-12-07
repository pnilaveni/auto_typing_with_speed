"""macOS implementation (Quartz event services, Carbon hotkeys).

* Keystrokes: ``CGEventCreateKeyboardEvent`` + ``CGEventKeyboardSetUnicodeString`` posted to the
  HID event tap. One event carries a whole character (emoji included), independent of the
  keyboard layout. Return and Tab are sent as real key codes. macOS only delivers these events
  when the app has the **Accessibility** permission (System Settings > Privacy & Security >
  Accessibility); the app checks for it and asks macOS to show the permission prompt.
* Focus: the front-most on-screen window from ``CGWindowListCopyWindowInfo`` (owner PID and
  window number). Window titles are not read (that would need the Screen Recording permission).
* Global hotkeys: Carbon ``RegisterEventHotKey``. It does not observe typing and needs no
  permission.
* Secure Keyboard Entry (password fields, Terminal's "Secure Keyboard Entry") blocks synthetic
  keystrokes system-wide; that is reported instead of typing into nothing.
"""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.util
import logging
import os
import sys
from collections.abc import Callable, Iterator

from autotype_express.platform import InputBlockedError, InputUnavailableError
from autotype_express.platform.hotkeys import mac_hotkey_codes
from autotype_express.text import ActionKind, KeyAction, utf16_units

if sys.platform != "darwin":  # lets type checkers skip this module elsewhere
    raise ImportError("This module is for macOS only")

log = logging.getLogger(__name__)

KEYCODE_RETURN = 0x24
KEYCODE_TAB = 0x30

ACCESSIBILITY_MESSAGE = (
    "macOS needs your permission before AutoType Express can type into other apps.\n\n"
    "Open System Settings > Privacy & Security > Accessibility, turn on AutoType Express, then "
    "press Start again. (If you just updated the app, turn it off and on again.)"
)
SECURE_INPUT_MESSAGE = (
    "macOS Secure Keyboard Entry is on (a password field is focused, or Terminal's "
    '"Secure Keyboard Entry" is enabled). macOS blocks typed input from other apps while it is '
    "on."
)


# ------------------------------------------------------------------------------ permission
def accessibility_trusted(prompt: bool) -> bool:
    """True if this process may post keyboard events. ``prompt`` asks macOS to show its dialog."""
    from ApplicationServices import (  # type: ignore[import-not-found]
        AXIsProcessTrustedWithOptions,
        kAXTrustedCheckOptionPrompt,
    )

    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: prompt}))


def accessibility_problem(prompt: bool) -> str | None:
    try:
        return None if accessibility_trusted(prompt) else ACCESSIBILITY_MESSAGE
    except Exception:  # pragma: no cover - only if PyObjC is broken
        log.exception("Could not check the Accessibility permission")
        return None


def _carbon() -> ctypes.CDLL:
    path = ctypes.util.find_library("Carbon")
    if not path:
        raise OSError("Carbon framework not found")
    return ctypes.CDLL(path)


def secure_input_enabled() -> bool:
    try:
        carbon = _carbon()
        carbon.IsSecureEventInputEnabled.restype = ctypes.c_bool
        return bool(carbon.IsSecureEventInputEnabled())
    except (OSError, AttributeError):
        return False


@contextlib.contextmanager
def user_initiated_activity(reason: str) -> Iterator[None]:
    """Keep timers precise while typing (``NSProcessInfo`` activity: user-initiated and latency
    critical). This is the documented way to opt out of App Nap for user-requested work."""
    try:
        from Foundation import (  # type: ignore[import-not-found]
            NSActivityLatencyCritical,
            NSActivityUserInitiated,
            NSProcessInfo,
        )
    except ImportError:
        yield
        return
    info = NSProcessInfo.processInfo()
    token = info.beginActivityWithOptions_reason_(
        NSActivityUserInitiated | NSActivityLatencyCritical, reason
    )
    _set_thread_user_interactive()
    try:
        yield
    finally:
        info.endActivity_(token)


_QOS_CLASS_USER_INTERACTIVE = 0x21


def _set_thread_user_interactive() -> None:
    """Give the calling (typing) thread the user-interactive QoS class, for which macOS does not
    coalesce timers; otherwise a 25 ms sleep can take 50 ms or more."""
    try:
        libc = ctypes.CDLL(ctypes.util.find_library("System") or "libSystem.B.dylib")
        set_qos = libc.pthread_set_qos_class_self_np
        set_qos.argtypes = (ctypes.c_uint, ctypes.c_int)
        set_qos.restype = ctypes.c_int
        status = set_qos(_QOS_CLASS_USER_INTERACTIVE, 0)
        if status:
            log.debug("pthread_set_qos_class_self_np failed: %s", status)
    except (OSError, AttributeError):
        log.debug("Could not set the thread QoS class", exc_info=True)


# ------------------------------------------------------------------------------- keyboard
class QuartzKeyboard:
    """Keyboard backend built on Quartz event services."""

    def __init__(self) -> None:
        import Quartz  # type: ignore[import-not-found]

        problem = accessibility_problem(prompt=True)
        if problem:
            raise InputUnavailableError(problem)
        self._q = Quartz
        self._source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        self._mask = (
            Quartz.kCGEventFlagMaskCommand
            | Quartz.kCGEventFlagMaskControl
            | Quartz.kCGEventFlagMaskAlternate
        )
        self._target_pid: int | None = None

    def set_target_process(self, pid: int | None) -> None:
        """Send keystrokes to this process only (``CGEventPostToPid``).

        Posting to the system input stream lets macOS route a keystroke that is still in flight
        to whichever app became active in the meantime. Posting to the destination process keeps
        every keystroke in that app, so switching to another app cannot receive any of them.
        ``None`` (owner unknown) falls back to the system input stream.
        """
        self._target_pid = pid if pid and pid > 0 else None

    def _post(self, keycode: int, down: bool, text: str | None) -> None:
        q = self._q
        event = q.CGEventCreateKeyboardEvent(self._source, keycode, down)
        if event is None:
            raise InputBlockedError("macOS could not create a keyboard event.")
        q.CGEventSetFlags(event, 0)  # never combine with modifiers the user is holding
        if text is not None:
            q.CGEventKeyboardSetUnicodeString(event, len(utf16_units(text)), text)
        if self._target_pid is not None:
            q.CGEventPostToPid(self._target_pid, event)
        else:
            q.CGEventPost(q.kCGHIDEventTap, event)

    def send(self, action: KeyAction) -> None:
        if secure_input_enabled():
            raise InputBlockedError(SECURE_INPUT_MESSAGE)
        if action.kind is ActionKind.ENTER:
            keycode, text = KEYCODE_RETURN, None
        elif action.kind is ActionKind.TAB:
            keycode, text = KEYCODE_TAB, None
        else:
            keycode, text = 0, action.char
        self._post(keycode, True, text)
        self._post(keycode, False, text)

    def modifiers_held(self) -> bool:
        q = self._q
        flags = q.CGEventSourceFlagsState(q.kCGEventSourceStateCombinedSessionState)
        return bool(flags & self._mask)


# ---------------------------------------------------------------------------------- focus
class FrontmostAppTracker:
    """Reports the front-most normal window (layer 0) and the process that owns it."""

    def __init__(self) -> None:
        import Quartz

        self._q = Quartz
        self._pid = os.getpid()
        self._owners: dict[int, tuple[int, str]] = {}

    def foreground(self) -> int | None:
        q = self._q
        options = q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements
        windows = q.CGWindowListCopyWindowInfo(options, q.kCGNullWindowID) or []
        for info in windows:  # front to back
            if int(info.get("kCGWindowLayer", 1)) != 0:
                continue
            number = int(info.get("kCGWindowNumber", 0))
            pid = int(info.get("kCGWindowOwnerPID", 0))
            self._owners[number] = (pid, str(info.get("kCGWindowOwnerName", "")))
            return number or None
        return None

    def is_own_window(self, handle: int | None) -> bool:
        return bool(handle) and self._owners.get(handle or 0, (0, ""))[0] == self._pid

    def owner_pid(self, handle: int | None) -> int | None:
        """Process id of the app that owns the window, if known."""
        return self._owners.get(handle or 0, (0, ""))[0] or None

    def title(self, handle: int | None) -> str:
        return self._owners.get(handle or 0, (0, ""))[1]


# -------------------------------------------------------------------------------- hotkeys
OSStatus = ctypes.c_int32
_HANDLER = ctypes.CFUNCTYPE(OSStatus, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class _EventTypeSpec(ctypes.Structure):
    _fields_ = (("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32))


class _EventHotKeyID(ctypes.Structure):
    _fields_ = (("signature", ctypes.c_uint32), ("id", ctypes.c_uint32))


def _fourcc(code: str) -> int:
    return int.from_bytes(code.encode("ascii"), "big")


_SIGNATURE = _fourcc("ATex")
_K_EVENT_CLASS_KEYBOARD = _fourcc("keyb")
_K_EVENT_HOTKEY_PRESSED = 5
_K_EVENT_PARAM_DIRECT_OBJECT = _fourcc("----")
_TYPE_EVENT_HOTKEY_ID = _fourcc("hkid")


class CarbonHotkeys:
    """System-wide hotkeys via Carbon ``RegisterEventHotKey``.

    Must be started and stopped on the main thread; callbacks run on the main thread from the
    application's event loop (which Qt runs).
    """

    def __init__(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings = bindings
        self._refs: list[ctypes.c_void_p] = []
        self._handler_ref = ctypes.c_void_p()
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._proc = _HANDLER(self._on_event)  # keep a reference for the C callback
        self.failed: dict[str, str] = {}

    def start(self) -> None:
        try:
            carbon = _carbon()
        except OSError as exc:
            self.failed = dict.fromkeys(self._bindings, str(exc))
            return
        self._c = carbon
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.InstallEventHandler.argtypes = (
            ctypes.c_void_p,
            _HANDLER,
            ctypes.c_uint32,
            ctypes.POINTER(_EventTypeSpec),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        )
        carbon.InstallEventHandler.restype = OSStatus
        carbon.RegisterEventHotKey.argtypes = (
            ctypes.c_uint32,
            ctypes.c_uint32,
            _EventHotKeyID,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        )
        carbon.RegisterEventHotKey.restype = OSStatus
        carbon.UnregisterEventHotKey.argtypes = (ctypes.c_void_p,)
        carbon.RemoveEventHandler.argtypes = (ctypes.c_void_p,)
        carbon.GetEventParameter.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        carbon.GetEventParameter.restype = OSStatus

        target = carbon.GetApplicationEventTarget()
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOTKEY_PRESSED)
        status = carbon.InstallEventHandler(
            target, self._proc, 1, ctypes.byref(spec), None, ctypes.byref(self._handler_ref)
        )
        if status != 0:
            self.failed = dict.fromkeys(self._bindings, f"Carbon error {status}")
            return
        for ident, (text, callback) in enumerate(self._bindings.items(), start=1):
            try:
                mods, code = mac_hotkey_codes(text)
            except ValueError as exc:
                self.failed[text] = str(exc)
                continue
            ref = ctypes.c_void_p()
            status = carbon.RegisterEventHotKey(
                code, mods, _EventHotKeyID(_SIGNATURE, ident), target, 0, ctypes.byref(ref)
            )
            if status == 0:
                self._refs.append(ref)
                self._callbacks[ident] = callback
            else:
                self.failed[text] = "already in use by another application"

    def _on_event(self, _call_ref: int, event: int, _user: int) -> int:
        hotkey = _EventHotKeyID()
        status = self._c.GetEventParameter(
            event,
            _K_EVENT_PARAM_DIRECT_OBJECT,
            _TYPE_EVENT_HOTKEY_ID,
            None,
            ctypes.sizeof(hotkey),
            None,
            ctypes.byref(hotkey),
        )
        if status == 0 and hotkey.signature == _SIGNATURE:
            callback = self._callbacks.get(hotkey.id)
            if callback is not None:
                try:
                    callback()
                except Exception:  # never let a callback break the event loop
                    log.exception("Hotkey callback failed")
        return 0

    def stop(self) -> None:
        carbon = getattr(self, "_c", None)
        if carbon is None:
            return
        for ref in self._refs:
            carbon.UnregisterEventHotKey(ref)
        self._refs.clear()
        self._callbacks.clear()
        if self._handler_ref:
            carbon.RemoveEventHandler(self._handler_ref)
            self._handler_ref = ctypes.c_void_p()
