"""The bundled five-section dummy text: present, complete and byte-for-byte unchanged."""

from __future__ import annotations

import hashlib
import zlib
from importlib import resources

import pytest

from autotype_express import text

# SHA-256 of the exact text the user supplied (UTF-8, LF line breaks, no trailing newline).
EXPECTED_SHA256 = "cb571927695f85a19ac8989728ef05de58ee6d2257429633f2222889da457b01"

# (heading, words in the quoted passage, start of the passage, end of the passage), in order.
SECTIONS = [
    (
        "The standard Lorem Ipsum passage, used since 1966",
        69,
        '"Lorem ipsum dolor sit amet, consectetur adipiscing elit,',
        'sunt in culpa qui officia deserunt mollit anim id est laborum."',
    ),
    (
        'Section 1.10.32 of "de Finibus Bonorum et Malorum", written by Cicero in 45 BC',
        129,
        '"Sed ut perspiciatis unde omnis iste natus error sit voluptatem',
        'vel illum qui dolorem eum fugiat quo voluptas nulla pariatur?"',
    ),
    (
        "1914 translation by H. Rackham",
        166,
        '"But I must explain to you how all this mistaken idea of denouncing pleasure',
        'or one who avoids a pain that produces no resultant pleasure?"',
    ),
    (
        'Section 1.10.33 of "de Finibus Bonorum et Malorum", written by Cicero in 45 BC',
        120,
        '"At vero eos et accusamus et iusto odio dignissimos ducimus',
        'maiores alias consequatur aut perferendis doloribus asperiores repellat."',
    ),
    (
        "1914 translation by H. Rackham",
        173,
        '"On the other hand, we denounce with righteous indignation and dislike men',
        'or else he endures pains to avoid worse pains."',
    ),
]


def _raw() -> bytes:
    return resources.files("autotype_express").joinpath(text.DUMMY_TEXT_RESOURCE).read_bytes()


def test_resource_is_utf8_with_lf_line_breaks() -> None:
    raw = _raw()
    raw.decode("utf-8")  # raises if not valid UTF-8
    assert b"\r" not in raw, "line endings must be LF (see .gitattributes)"
    assert not raw.startswith(b"\xef\xbb\xbf"), "no byte-order mark"


def test_exact_content_integrity() -> None:
    sample = text.dummy_text()
    assert sample.encode("utf-8") == _raw()  # the app inserts the file unchanged
    assert hashlib.sha256(sample.encode("utf-8")).hexdigest() == EXPECTED_SHA256
    assert zlib.crc32(sample.encode("utf-8")) == text.DUMMY_TEXT_CRC32
    assert len(sample) == text.DUMMY_TEXT_LENGTH == 4409


def test_overall_counts() -> None:
    sample = text.dummy_text()
    assert text.count_words(sample) == 703
    assert sample.count("\n") + 1 == 15
    assert sample.startswith("The standard Lorem Ipsum passage, used since 1966\n\n")
    assert sample.endswith('or else he endures pains to avoid worse pains."')


def test_all_five_sections_in_order_with_layout() -> None:
    lines = text.dummy_text().split("\n")
    assert len(lines) == 3 * len(SECTIONS)
    assert tuple(lines[0::3]) == text.DUMMY_TEXT_SECTIONS == tuple(s[0] for s in SECTIONS)
    for i, (heading, words, start, end) in enumerate(SECTIONS):
        block = lines[3 * i : 3 * i + 3]
        assert block[0] == heading
        assert block[1] == "", f"blank line after heading {i + 1}"
        passage = block[2]
        assert passage.startswith(start), f"section {i + 1} start"
        assert passage.endswith(end), f"section {i + 1} end"
        assert len(passage.split()) == words, f"section {i + 1} is incomplete"
        assert passage.count('"') == 2, f"section {i + 1} quotation marks"


@pytest.mark.parametrize(
    "phrase",
    [
        "Ut enim ad minima veniam, quis nostrum exercitationem ullam corporis suscipit laboriosam,",
        "the master-builder of human happiness.",
        "Et harum quidem rerum facilis est et expedita distinctio.",
        "These cases are perfectly simple and easy to distinguish.",
        "when our power of choice is untrammelled",
    ],
)
def test_middle_of_passages_is_present(phrase: str) -> None:
    assert phrase in text.dummy_text()


def test_dummy_text_is_typeable_exactly() -> None:
    """Every character survives text preparation: only Enter breaks, no skipped characters."""
    prepared = text.prepare_text(text.dummy_text())
    assert prepared.skipped == 0
    enters = sum(1 for a in prepared.actions if a.kind is text.ActionKind.ENTER)
    assert enters == 14
