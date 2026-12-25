"""Whitespace, newline, and unicode dash/quote normalization with offset maps."""

from __future__ import annotations

DASH_MAP = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2212": "-",
    "\uFE58": "-",
    "\uFE63": "-",
    "\uFF0D": "-",
}

QUOTE_MAP = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201A": "'",
    "\u201B": "'",
    "\u2032": "'",
    "\u201C": '"',
    "\u201D": '"',
    "\u201E": '"',
    "\u201F": '"',
    "\u00AB": '"',
    "\u00BB": '"',
    "\u2033": '"',
}

WHITESPACE = set(" \t\n\r\f\v\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000")


def _canonical_char(char: str) -> str:
    if char in DASH_MAP:
        return DASH_MAP[char]
    if char in QUOTE_MAP:
        return QUOTE_MAP[char]
    if char in WHITESPACE:
        return " "
    return char


def normalize_with_offsets(text: str) -> tuple[str, list[int]]:
    """Return normalized text and a map from each normalized index to an original index."""
    chars: list[str] = []
    mapping: list[int] = []
    pending_space_origin: int | None = None
    started = False

    for index, char in enumerate(text):
        canon = _canonical_char(char)
        if canon == " ":
            if started:
                if pending_space_origin is None:
                    pending_space_origin = index
            continue
        if pending_space_origin is not None:
            chars.append(" ")
            mapping.append(pending_space_origin)
            pending_space_origin = None
        chars.append(canon)
        mapping.append(index)
        started = True

    return "".join(chars), mapping


def normalize_text(text: str) -> str:
    normalized, _ = normalize_with_offsets(text)
    return normalized


def map_span_to_original(
    mapping: list[int],
    original: str,
    norm_start: int,
    norm_end: int,
) -> tuple[int, int]:
    if not mapping or norm_start >= len(mapping) or norm_end <= 0:
        return 0, 0
    start = mapping[norm_start]
    last = mapping[min(norm_end, len(mapping)) - 1]
    end = last + 1
    while end < len(original) and original[end] in WHITESPACE:
        # Keep the span tight to the matched content; do not swallow trailing space.
        break
    return start, end
