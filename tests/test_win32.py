"""Win32 layer tests that do not send keystrokes."""

from __future__ import annotations

import ctypes
import sys

import pytest

from autotype_express.text import ENTER, TAB, ActionKind, KeyAction

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.fixture(scope="module")
def win32():  # type: ignore[no-untyped-def]
    from autotype_express.platform import win32 as module

    return module


def test_input_struct_matches_windows_abi(win32) -> None:  # type: ignore[no-untyped-def]
    expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
    assert ctypes.sizeof(win32.INPUT) == expected


def test_bmp_character_uses_unicode_flag(win32) -> None:  # type: ignore[no-untyped-def]
    records = win32.build_inputs(KeyAction(ActionKind.CHAR, "é"))
    assert len(records) == 2
    down, up = records
    assert down.ki.wScan == 0xE9 and down.ki.wVk == 0
    assert down.ki.dwFlags == win32.KEYEVENTF_UNICODE
    assert up.ki.dwFlags == win32.KEYEVENTF_UNICODE | win32.KEYEVENTF_KEYUP


def test_astral_character_sends_surrogate_pair(win32) -> None:  # type: ignore[no-untyped-def]
    records = win32.build_inputs(KeyAction(ActionKind.CHAR, "😀"))
    assert [r.ki.wScan for r in records] == [0xD83D, 0xD83D, 0xDE00, 0xDE00]


@pytest.mark.parametrize(("action", "vk"), [(ENTER, 0x0D), (TAB, 0x09)])
def test_enter_and_tab_are_virtual_keys(win32, action: KeyAction, vk: int) -> None:  # type: ignore[no-untyped-def]
    down, up = win32.build_inputs(action)
    assert down.ki.wVk == vk and up.ki.wVk == vk
    assert not down.ki.dwFlags & win32.KEYEVENTF_UNICODE
    assert up.ki.dwFlags & win32.KEYEVENTF_KEYUP


@pytest.mark.parametrize(
    ("text", "mods", "vk"),
    [
        ("Ctrl+Alt+Esc", 0x0002 | 0x0001, 0x1B),
        ("ctrl + shift + f12", 0x0002 | 0x0004, 0x7B),
        ("Pause", 0, 0x13),
        ("F9", 0, 0x78),
        ("Win+Q", 0x0008, ord("Q")),
    ],
)
def test_parse_hotkey(win32, text: str, mods: int, vk: int) -> None:  # type: ignore[no-untyped-def]
    assert win32.parse_hotkey(text) == (mods, vk)


@pytest.mark.parametrize("text", ["", "Ctrl+", "Hyper+A", "Ctrl+€", "Ctrl+Alt+Del+"])
def test_parse_hotkey_rejects_bad_input(win32, text: str) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        win32.parse_hotkey(text)


def test_focus_tracker_reports_foreground(win32) -> None:  # type: ignore[no-untyped-def]
    tracker = win32.Win32FocusTracker()
    handle = tracker.foreground()
    assert handle is None or isinstance(handle, int)
    assert tracker.is_own_window(None) is False
    assert isinstance(tracker.title(handle), str)


def test_modifiers_held_returns_bool(win32) -> None:  # type: ignore[no-untyped-def]
    assert isinstance(win32.SendInputKeyboard().modifiers_held(), bool)


def test_global_hotkeys_register_and_release(win32) -> None:  # type: ignore[no-untyped-def]
    # An unusual combination that is very unlikely to be taken on a test machine.
    hotkeys = win32.GlobalHotkeys({"Ctrl+Alt+Shift+F24": lambda: None, "Bogus+Key": lambda: None})
    hotkeys.start()
    try:
        assert "Bogus+Key" in hotkeys.failed
        assert "Ctrl+Alt+Shift+F24" not in hotkeys.failed
    finally:
        hotkeys.stop()
    # After stopping, the same hotkey can be registered again.
    again = win32.GlobalHotkeys({"Ctrl+Alt+Shift+F24": lambda: None})
    again.start()
    try:
        assert again.failed == {}
    finally:
        again.stop()


def test_activate_existing_window_ignores_unrelated_windows(win32) -> None:  # type: ignore[no-untyped-def]
    # No window has this title, and our own windows are always skipped.
    assert (
        win32.activate_existing_window("AutoType Express test: no such window", sys.executable)
        is False
    )
