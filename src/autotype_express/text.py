"""Text preparation: normalise line endings and convert text into keystroke actions.

This module is pure Python (no Windows or Qt dependencies) so it is fully unit-testable.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from enum import Enum


class ActionKind(Enum):
    CHAR = "char"  # a Unicode code point sent as text
    ENTER = "enter"  # a real Enter key press
    TAB = "tab"  # a real Tab key press


@dataclass(frozen=True, slots=True)
class KeyAction:
    kind: ActionKind
    char: str = ""

    def __str__(self) -> str:  # pragma: no cover - debugging aid
        return self.char if self.kind is ActionKind.CHAR else f"<{self.kind.value}>"


ENTER = KeyAction(ActionKind.ENTER)
TAB = KeyAction(ActionKind.TAB)

# Characters that are kept even though Unicode classes them as "format" (Cf) characters,
# because they change how text renders (emoji sequences, bidirectional text, scripts).
_KEPT_FORMAT_CHARS = frozenset(
    chr(code)
    for code in (
        0x200C,  # zero width non-joiner
        0x200D,  # zero width joiner (emoji sequences)
        0x200E,  # left-to-right mark
        0x200F,  # right-to-left mark
        0x00AD,  # soft hyphen
    )
)


def normalize_newlines(text: str) -> str:
    """Convert CRLF, CR and Unicode line/paragraph separators to LF."""
    return (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace(" ", "\n")
        .replace(" ", "\n")
        .replace("\x85", "\n")
    )


def _is_typeable(ch: str) -> bool:
    """Return False for characters that should never be sent as keystrokes."""
    if ch in _KEPT_FORMAT_CHARS:
        return True
    category = unicodedata.category(ch)
    # Cc = control chars (handled separately for \n and \t), Cs = lone surrogates,
    # Cn = unassigned, Co = private use is allowed (icon fonts), Cf = most format chars.
    if category in ("Cc", "Cs", "Cn"):
        return False
    return not (category == "Cf" and ch == "﻿")  # byte order mark


@dataclass(frozen=True, slots=True)
class PreparedText:
    actions: tuple[KeyAction, ...]
    skipped: int  # characters dropped because they cannot be typed

    def __len__(self) -> int:
        return len(self.actions)


def prepare_text(text: str, *, skip_auto_indent: bool = False) -> PreparedText:
    """Turn raw editor text into a sequence of keystroke actions.

    * Line breaks of any style become a single Enter key press.
    * Tabs become a Tab key press.
    * Unprintable control characters and byte order marks are skipped and counted.
    * ``skip_auto_indent`` drops leading spaces/tabs after each line break, for editors
      (IDEs, code editors) that indent new lines automatically.
    """
    actions: list[KeyAction] = []
    skipped = 0
    at_line_start = False
    for ch in normalize_newlines(text):
        if ch == "\n":
            actions.append(ENTER)
            at_line_start = True
            continue
        if skip_auto_indent and at_line_start and ch in " \t":
            continue
        at_line_start = False
        if ch == "\t":
            actions.append(TAB)
        elif _is_typeable(ch):
            actions.append(KeyAction(ActionKind.CHAR, ch))
        else:
            skipped += 1
    return PreparedText(tuple(actions), skipped)


def utf16_units(ch: str) -> tuple[int, ...]:
    """Return the UTF-16 code units for one code point (two units for astral characters)."""
    code = ord(ch)
    if code <= 0xFFFF:
        return (code,)
    code -= 0x10000
    return (0xD800 + (code >> 10), 0xDC00 + (code & 0x3FF))


def count_words(text: str) -> int:
    return len(text.split())


# The standard Lorem Ipsum passage, complete and unmodified, used by the "Dummy text" button.
LOREM_IPSUM = (
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt "
    "ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation "
    "ullamco laboris nisi ut aliquip ex ea commodo consequat. Duis aute irure dolor in "
    "reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. Excepteur "
    "sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est "
    "laborum."
)
