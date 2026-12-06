"""Platform-neutral parsing of hotkey strings such as ``"Ctrl+Alt+Esc"``.

The Windows backend keeps its own parser (``win32.parse_hotkey``); macOS and X11 use this one and
translate the result to their key codes.
"""

from __future__ import annotations

from dataclasses import dataclass

MODIFIERS = ("ctrl", "alt", "shift", "win")
NAMED_KEYS = frozenset(
    {f"f{i}" for i in range(1, 25)}
    | {"pause", "escape", "space", "end", "home", "insert", "delete"}
)
_ALIASES = {"esc": "escape", "control": "ctrl", "option": "alt", "cmd": "win", "super": "win"}


@dataclass(frozen=True)
class Hotkey:
    modifiers: frozenset[str]
    key: str  # lower case: a named key above, or one ASCII letter/digit


def parse(text: str) -> Hotkey:
    parts = [_ALIASES.get(p.strip().lower(), p.strip().lower()) for p in text.split("+")]
    parts = [p for p in parts if p]
    if not parts:
        raise ValueError("Empty hotkey")
    mods = set()
    for part in parts[:-1]:
        if part not in MODIFIERS:
            raise ValueError(f"Unknown modifier {part!r} in hotkey {text!r}")
        mods.add(part)
    key = parts[-1]
    if key not in NAMED_KEYS and not (len(key) == 1 and key.isascii() and key.isalnum()):
        raise ValueError(f"Unsupported key {key!r} in hotkey {text!r}")
    return Hotkey(frozenset(mods), key)


# ------------------------------------------------------------------------------- macOS
# Carbon virtual key codes (HIToolbox/Events.h, kVK_*), ANSI layout positions.
_LETTERS = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05, "z": 0x06, "x": 0x07,
    "c": 0x08, "v": 0x09, "b": 0x0B, "q": 0x0C, "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10,
    "t": 0x11, "o": 0x1F, "u": 0x20, "i": 0x22, "p": 0x23, "l": 0x25, "j": 0x26, "k": 0x28,
    "n": 0x2D, "m": 0x2E,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17, "9": 0x19, "7": 0x1A,
    "8": 0x1C, "0": 0x1D,
}  # fmt: skip
_FKEYS = (0x7A, 0x78, 0x63, 0x76, 0x60, 0x61, 0x62, 0x64, 0x65, 0x6D, 0x67, 0x6F,
          0x69, 0x6B, 0x71, 0x6A, 0x40, 0x4F, 0x50, 0x5A)  # fmt: skip
MAC_KEY_CODES: dict[str, int] = {
    **_LETTERS,
    **{f"f{i}": code for i, code in enumerate(_FKEYS, start=1)},
    "escape": 0x35,
    "space": 0x31,
    "end": 0x77,
    "home": 0x73,
    "insert": 0x72,  # the Help key on Apple keyboards
    "delete": 0x75,  # forward delete
}
# Carbon modifier bits (cmdKey, shiftKey, optionKey, controlKey).
CARBON_MODIFIERS = {"win": 0x0100, "shift": 0x0200, "alt": 0x0800, "ctrl": 0x1000}


def mac_hotkey_codes(text: str) -> tuple[int, int]:
    """``"Ctrl+Alt+Esc"`` -> (Carbon modifiers, key code). Raises ValueError if unsupported."""
    parsed = parse(text)
    if parsed.key not in MAC_KEY_CODES:
        raise ValueError(f"The {parsed.key.title()} key does not exist on Mac keyboards")
    mods = 0
    for name in parsed.modifiers:
        mods |= CARBON_MODIFIERS[name]
    return mods, MAC_KEY_CODES[parsed.key]
