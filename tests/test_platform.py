"""Platform selection and key tables. Runs on every OS; sends no keystrokes."""

from __future__ import annotations

import sys

import pytest

from autotype_express import platform
from autotype_express.platform import hotkeys
from autotype_express.platform.x11 import keysym_for_char


@pytest.mark.parametrize(
    ("plat", "env", "expected"),
    [
        ("win32", {}, platform.WINDOWS),
        ("darwin", {"DISPLAY": ":0"}, platform.MACOS),
        ("linux", {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, platform.X11),
        ("linux", {"DISPLAY": ":99"}, platform.X11),  # Xvfb, no session manager
        (
            "linux",
            {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"},
            platform.WAYLAND,
        ),
        # Wayland session with XWayland: DISPLAY is set too, but native apps cannot be reached
        (
            "linux",
            {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"},
            platform.WAYLAND,
        ),
        ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, platform.WAYLAND),
        (
            "linux",
            {"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": "w", "DISPLAY": ":0"},
            platform.X11,
        ),
        ("linux", {}, platform.UNKNOWN),
        ("freebsd14", {"DISPLAY": ":0"}, platform.X11),
    ],
)
def test_session_type(plat: str, env: dict[str, str], expected: str) -> None:
    assert platform.session_type(env, plat) == expected


def test_wayland_is_refused_with_an_explanation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform, "session_type", lambda *a, **k: platform.WAYLAND)
    with pytest.raises(platform.InputUnavailableError, match="Wayland"):
        platform.default_backend()
    assert platform.create_hotkeys({}) is None
    assert isinstance(platform.default_focus_tracker(), platform.NullFocusTracker)


def test_unknown_session_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform, "session_type", lambda *a, **k: platform.UNKNOWN)
    with pytest.raises(platform.InputUnavailableError, match="DISPLAY"):
        platform.default_backend()


@pytest.mark.parametrize(
    ("text", "mods", "key"),
    [
        ("Ctrl+Alt+Esc", {"ctrl", "alt"}, "escape"),
        ("ctrl + shift + f12", {"ctrl", "shift"}, "f12"),
        ("Pause", set(), "pause"),
        ("Cmd+Option+K", {"win", "alt"}, "k"),
    ],
)
def test_parse_hotkey(text: str, mods: set[str], key: str) -> None:
    parsed = hotkeys.parse(text)
    assert parsed.modifiers == frozenset(mods)
    assert parsed.key == key


@pytest.mark.parametrize("text", ["", "Ctrl+", "Hyper+A", "Ctrl+PageUp", "Ctrl+é"])
def test_parse_hotkey_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError):
        hotkeys.parse(text)


def test_mac_hotkey_codes() -> None:
    # controlKey | optionKey, kVK_Escape
    assert hotkeys.mac_hotkey_codes("Ctrl+Alt+Esc") == (0x1000 | 0x0800, 0x35)
    assert hotkeys.mac_hotkey_codes("Ctrl+Shift+F12") == (0x1000 | 0x0200, 0x6F)
    assert hotkeys.mac_hotkey_codes("F9") == (0, 0x65)
    with pytest.raises(ValueError, match="Mac keyboards"):
        hotkeys.mac_hotkey_codes("Pause")


def test_every_default_hotkey_parses() -> None:
    from autotype_express import settings

    for text in settings.STOP_HOTKEYS + settings.PAUSE_HOTKEYS:
        hotkeys.parse(text)


@pytest.mark.parametrize(
    ("ch", "keysym"),
    [
        ("a", 0x61),
        ("~", 0x7E),
        ("é", 0xE9),  # Latin-1 keysyms equal the code point
        ("€", 0x010020AC),
        ("Ж", 0x01000416),
        ("😀", 0x0101F600),  # astral characters use the Unicode keysym range too
    ],
)
def test_keysym_for_char(ch: str, keysym: int) -> None:
    assert keysym_for_char(ch) == keysym


def test_modifier_names_match_platform() -> None:
    names = platform.modifier_names()
    if sys.platform == "darwin":
        assert names == ("Control", "Option", "Command")
    elif sys.platform == "win32":
        assert names == ("Ctrl", "Alt", "Win")
    else:
        assert names == ("Ctrl", "Alt", "Super")


def test_display_hotkey_uses_mac_names(monkeypatch: pytest.MonkeyPatch) -> None:
    from autotype_express.ui import main_window as mw

    monkeypatch.setattr(mw, "IS_MACOS", True)
    assert mw.display_hotkey("Ctrl+Alt+Esc") == "Control+Option+Esc"
    monkeypatch.setattr(mw, "IS_MACOS", False)
    assert mw.display_hotkey("Ctrl+Alt+Esc") == "Ctrl+Alt+Esc"
