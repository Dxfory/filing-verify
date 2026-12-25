"""Exact single-page quote location and deterministic fuzzy hints."""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher

from filing_verify.core.models import Document, Location, Page
from filing_verify.core.normalize import map_span_to_original, normalize_text, normalize_with_offsets

FUZZY_THRESHOLD = 0.72


@dataclass
class LocateResult:
    status: str
    matches: list[Location] = field(default_factory=list)
    fuzzy_hint: Location | None = None
    fuzzy_score: float | None = None
    flags: list[str] = field(default_factory=list)
    explanation: str = ""


def _location_from_span(page: Page, start: int, end: int) -> Location:
    excerpt = page.text[start:end]
    return Location(
        page=page.number,
        paragraph=page.paragraph_at(start),
        line=page.line_at(start),
        char_start=start,
        char_end=end,
        excerpt=excerpt,
    )


def _find_all(haystack: str, needle: str) -> list[int]:
    if not needle:
        return []
    starts: list[int] = []
    pos = 0
    while True:
        found = haystack.find(needle, pos)
        if found < 0:
            break
        starts.append(found)
        pos = found + 1
    return starts


def _exact_matches_on_page(page: Page, quote_norm: str) -> list[Location]:
    page_norm, mapping = normalize_with_offsets(page.text)
    matches: list[Location] = []
    for norm_start in _find_all(page_norm, quote_norm):
        norm_end = norm_start + len(quote_norm)
        start, end = map_span_to_original(mapping, page.text, norm_start, norm_end)
        matches.append(_location_from_span(page, start, end))
    return matches


def _cross_page_match(document: Document, quote_norm: str) -> Location | None:
    if len(document.pages) < 2:
        return None
    pieces: list[str] = []
    owners: list[tuple[int, int, int]] = []  # page index, orig start ignored later
    concat_maps: list[tuple[Page, list[int], int]] = []
    cursor = 0
    normalized_pages: list[str] = []
    for page in document.pages:
        page_norm, mapping = normalize_with_offsets(page.text)
        normalized_pages.append(page_norm)
        concat_maps.append((page, mapping, cursor))
        cursor += len(page_norm)
        if page is not document.pages[-1]:
            cursor += 1  # joining space
    joined = " ".join(normalized_pages)
    starts = _find_all(joined, quote_norm)
    for norm_start in starts:
        norm_end = norm_start + len(quote_norm)
        spanned_pages = []
        for page, mapping, page_offset in concat_maps:
            page_end = page_offset + len(normalize_text(page.text))
            overlap_start = max(norm_start, page_offset)
            overlap_end = min(norm_end, page_end)
            if overlap_start < overlap_end:
                spanned_pages.append(page)
        if len(spanned_pages) >= 2:
            first = spanned_pages[0]
            return Location(
                page=first.number,
                paragraph=first.paragraph_at(0),
                line=first.line_at(0),
                char_start=0,
                char_end=len(first.text),
                excerpt=quote_norm,
            )
    return None


def _window_candidates(page: Page, quote_norm: str) -> list[tuple[float, Location]]:
    page_norm, mapping = normalize_with_offsets(page.text)
    if not page_norm or not quote_norm:
        return []
    qlen = len(quote_norm)
    candidates: list[tuple[float, Location]] = []

    def add_span(norm_start: int, norm_end: int) -> None:
        snippet = page_norm[norm_start:norm_end]
        if not snippet:
            return
        score = SequenceMatcher(None, quote_norm, snippet).ratio()
        start, end = map_span_to_original(mapping, page.text, norm_start, norm_end)
        candidates.append((score, _location_from_span(page, start, end)))

    for para in page.paragraphs:
        para_norm, para_map = normalize_with_offsets(para.text)
        if not para_norm:
            continue
        score = SequenceMatcher(None, quote_norm, para_norm).ratio()
        # Also score the best substring of paragraph near quote length.
        if len(para_norm) > qlen:
            best_local = 0.0
            best_span = (0, min(len(para_norm), qlen))
            step = 1 if len(para_norm) < 4000 else max(1, qlen // 10)
            max_start = len(para_norm) - max(1, qlen - 8)
            for i in range(0, max(1, max_start + 1), step):
                window = para_norm[i : i + qlen]
                local = SequenceMatcher(None, quote_norm, window).ratio()
                if local > best_local:
                    best_local = local
                    best_span = (i, i + len(window))
            if best_local > score:
                abs_start = para.char_start
                # Map paragraph-normalized span back through paragraph text, then page.
                sub_start, sub_end = map_span_to_original(
                    para_map, para.text, best_span[0], best_span[1]
                )
                loc = _location_from_span(page, abs_start + sub_start, abs_start + sub_end)
                candidates.append((best_local, loc))
                continue
        start = para.char_start
        end = para.char_end
        candidates.append((score, _location_from_span(page, start, end)))

    # Sliding windows across the page for quotes that sit inside a paragraph.
    if page_norm:
        step = 1 if len(page_norm) < 5000 else max(1, qlen // 8)
        width = min(len(page_norm), max(qlen, 1))
        for i in range(0, len(page_norm) - width + 1, step):
            add_span(i, i + width)
        if len(page_norm) < qlen:
            add_span(0, len(page_norm))
    return candidates


def _best_fuzzy(document: Document, quote_norm: str) -> tuple[Location | None, float | None]:
    best_score = -1.0
    best_loc: Location | None = None
    for page in document.pages:
        for score, loc in _window_candidates(page, quote_norm):
            if score > best_score + 1e-12:
                best_score = score
                best_loc = loc
            elif abs(score - best_score) <= 1e-12 and best_loc is not None:
                if (loc.page, loc.char_start) < (best_loc.page, best_loc.char_start):
                    best_loc = loc
                    best_score = score
            elif best_loc is None:
                best_score = score
                best_loc = loc
    if best_loc is None:
        return None, None
    return best_loc, best_score


def locate_quote(document: Document, quote: str) -> LocateResult:
    quote_norm = normalize_text(quote or "")
    if not quote_norm:
        return LocateResult(
            status="not_found",
            flags=["missing_quote"],
            explanation="No quote provided.",
        )

    matches: list[Location] = []
    for page in document.pages:
        matches.extend(_exact_matches_on_page(page, quote_norm))

    if len(matches) == 1:
        return LocateResult(
            status="found",
            matches=matches,
            explanation="Exact single-page unique match.",
        )
    if len(matches) > 1:
        return LocateResult(
            status="ambiguous",
            matches=matches,
            flags=["ambiguous_multiple_matches"],
            explanation="Quote appears more than once; citation is ambiguous.",
        )

    cross = _cross_page_match(document, quote_norm)
    if cross is not None:
        return LocateResult(
            status="cross_page",
            matches=[cross],
            flags=["cross_page_quote"],
            explanation="Quote matches only when joined across a page boundary.",
        )

    hint, score = _best_fuzzy(document, quote_norm)
    if hint is not None and score is not None and score >= FUZZY_THRESHOLD:
        return LocateResult(
            status="fuzzy",
            matches=[],
            fuzzy_hint=hint,
            fuzzy_score=score,
            flags=["fuzzy_hint"],
            explanation="No verbatim match; deterministic fuzzy hint only.",
        )
    return LocateResult(
        status="not_found",
        fuzzy_hint=hint,
        fuzzy_score=score,
        flags=["quote_not_found"],
        explanation="Quote not found.",
    )
