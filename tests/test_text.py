from __future__ import annotations

import pytest

from autotype_express.text import (
    ENTER,
    TAB,
    ActionKind,
    count_words,
    normalize_newlines,
    prepare_text,
    utf16_units,
)


def chars(text: str, **kw: bool) -> str:
    out = []
    for a in prepare_text(text, **kw).actions:
        out.append({ActionKind.ENTER: "⏎", ActionKind.TAB: "⇥"}.get(a.kind, a.char))
    return "".join(out)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("a\r\nb", "a\nb"),
        ("a\rb", "a\nb"),
        ("a b c", "a\nb\nc"),
        ("a\x85b", "a\nb"),
        ("a\n\nb", "a\n\nb"),
    ],
)
def test_normalize_newlines(raw: str, expected: str) -> None:
    assert normalize_newlines(raw) == expected


def test_ascii_punctuation_is_typed_verbatim() -> None:
    text = "Hello, World! ~`@#$%^&*()_+-=[]{}|\\;:'\",.<>/? 0123456789"
    assert chars(text) == text


def test_unicode_is_preserved() -> None:
    text = "café naïve Ελληνικά русский 日本語 한국어 עברית العربية हिन्दी"
    assert chars(text) == text


def test_emoji_and_zwj_sequences_are_preserved() -> None:
    text = "👋🏽 👨\u200d👩\u200d👧 🏳️\u200d🌈"
    assert chars(text) == text


def test_combining_marks_are_preserved() -> None:
    text = "e\u0301 a\u0308"
    assert chars(text) == text


def test_crlf_produces_single_enter() -> None:
    prepared = prepare_text("one\r\ntwo\rthree\n")
    kinds = [a.kind for a in prepared.actions]
    assert kinds.count(ActionKind.ENTER) == 3
    assert prepared.actions[-1] == ENTER


def test_tab_is_a_key_press() -> None:
    assert prepare_text("a\tb").actions[1] == TAB


def test_control_characters_and_bom_are_skipped_and_counted() -> None:
    prepared = prepare_text("﻿a\x00b\x07c\x1bd\x7f")
    assert "".join(a.char for a in prepared.actions) == "abcd"
    assert prepared.skipped == 5


def test_skip_auto_indent() -> None:
    text = "def f():\n    return 1\n\tpass"
    assert chars(text, skip_auto_indent=True) == "def f():⏎return 1⏎pass"
    assert chars(text) == "def f():⏎    return 1⏎⇥pass"


def test_leading_indent_on_first_line_is_kept() -> None:
    assert chars("  x\n  y", skip_auto_indent=True) == "  x⏎y"


def test_utf16_units() -> None:
    assert utf16_units("A") == (0x41,)
    assert utf16_units("é") == (0xE9,)
    assert utf16_units("😀") == (0xD83D, 0xDE00)
    assert utf16_units("\U0010ffff") == (0xDBFF, 0xDFFF)


def test_count_words() -> None:
    assert count_words("") == 0
    assert count_words("  hello   world \n again\tand ") == 4


def test_empty_text() -> None:
    assert len(prepare_text("")) == 0
