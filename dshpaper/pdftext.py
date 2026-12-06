#!/usr/bin/env python3
"""Pull searchable text out of a PDF using only the standard library.

Why not a real PDF library
--------------------------
`dsh-paper` is stdlib-only by contract (gate_3 rejects third-party imports in
repro scripts), and the audit only needs one thing from a PDF: *can I find this
number in the author's own words?* Full layout reconstruction — tables, reading
order, ligatures — is not required for that.

What this does
--------------
1. Inflate every FlateDecode stream (that is where the text operators live).
2. Re-join fragments that TeX split for kerning: `(Captur)8(es)` -> `(Captures)`.
3. Keep the raw operator soup. It is not pretty, but `20.36` inside a `Tj` array
   is still `20.36`, which is exactly what a provenance check needs.

Known limit
-----------
PDFs that embed subset fonts with a custom encoding (Identity-H / CID) store
glyph indices instead of characters; the text comes out as noise. `looks_textual`
reports that so the caller can say "no machine-checkable full text" instead of
silently scoring zero matches as zero provenance.
"""
from __future__ import annotations

import re
import zlib

STREAM_HEAD = re.compile(rb"stream\r?\n")
#: `)8(` and `)-250(` are TJ kerning offsets, not content
KERN_GAP = re.compile(rb"\)\s*-?\d+(?:\.\d+)?\s*\(")
TEXT_OP = re.compile(rb"\((?:[^()\\]|\\.)*\)")


def inflate_streams(pdf: bytes) -> list[bytes]:
    """Every stream that inflates with zlib. Non-Flate streams are skipped."""
    out: list[bytes] = []
    for match in STREAM_HEAD.finditer(pdf):
        start = match.end()
        end = pdf.find(b"endstream", start)
        if end < 0:
            continue
        try:
            out.append(zlib.decompress(pdf[start:end]))
        except zlib.error:
            continue
    return out


def join_kerning(data: bytes) -> bytes:
    """Collapse `(a)8(b)` into `(ab)` so substrings survive TeX kerning."""
    previous = None
    current = data
    while previous != current:
        previous = current
        current = KERN_GAP.sub(b"", current)
    return current


def extract_text(pdf: bytes) -> str:
    """Inflated, de-kerned stream text. Searchable, not printable."""
    chunks = [join_kerning(s) for s in inflate_streams(pdf)]
    return "\n".join(c.decode("latin-1", "ignore") for c in chunks)


def looks_textual(text: str, min_letters: int = 200) -> bool:
    """Distinguish real characters from CID glyph soup."""
    letters = sum(1 for ch in text if ch.isalpha() and ch.isascii())
    return letters >= min_letters


def literal_text(text: str) -> str:
    """Only the `(...)` string operands — drops path coordinates and matrix noise.

    Content streams are full of numbers that are *geometry*, not results
    (`18.408 8.0869 m`). Anything derived from a number should be checked against
    what the author actually typed into a text run, so this filter matters for
    precision, not just tidiness.
    """
    raw = text.encode("latin-1", "ignore")
    return " ".join(
        m.group(0)[1:-1].decode("latin-1", "ignore") for m in TEXT_OP.finditer(raw)
    )


def has_number(text: str, literal: str) -> bool:
    """Whole-token match, so `0.72` does not get credit for `0.721`."""
    return re.search(rf"(?<![\d.]){re.escape(literal)}(?![\d])", text) is not None


def match_kind(text: str, literal: str) -> str:
    """`exact` | `embedded` | `absent`.

    Tables typeset values flush against each other (`20.3600.7210.281`), so a
    substring hit that fails the whole-token test still means the digits came from
    the source — but it needs a human to confirm which column it belongs to.
    """
    if has_number(text, literal):
        return "exact"
    if literal in text:
        return "embedded"
    return "absent"
