from filing_verify.core.locate import locate_quote
from filing_verify.core.models import Claim, Document, Page
from filing_verify.core.normalize import normalize_with_offsets
from filing_verify.core.verdict import check_claim


def _doc(*page_texts: str) -> Document:
    pages = [Page.from_text(number=i, text=text) for i, text in enumerate(page_texts, start=1)]
    return Document(path="memory", format="txt", pages=pages)


def test_normalize_collapses_whitespace_newlines_and_maps_offsets():
    original = "Alpha\n\n  Beta\tGamma"
    normalized, mapping = normalize_with_offsets(original)
    assert normalized == "Alpha Beta Gamma"
    start = normalized.index("Beta")
    end = start + len("Beta")
    assert original[mapping[start] : mapping[end - 1] + 1] == "Beta"


def test_normalize_unicode_dashes_and_quotes():
    original = "The firm said \u201crevenue\u2014up\u201d"
    normalized, _ = normalize_with_offsets(original)
    assert '"revenue-up"' in normalized
    assert "\u201c" not in normalized
    assert "\u2014" not in normalized


def test_exact_locate_returns_one_indexed_page_and_offsets():
    doc = _doc("Intro paragraph.\n\nGreater China net sales were 82,378.")
    result = locate_quote(doc, "Greater China net sales were 82,378.")
    assert result.status == "found"
    assert len(result.matches) == 1
    match = result.matches[0]
    assert match.page == 1
    assert match.paragraph == 2
    assert match.char_start >= 0
    assert match.char_end > match.char_start
    assert "82,378" in match.excerpt


def test_whitespace_normalized_locate_matches_across_newlines():
    doc = _doc("Greater China net sales\nwere 82,378 million.")
    result = locate_quote(doc, "Greater China net sales were 82,378 million.")
    assert result.status == "found"
    assert result.matches[0].page == 1


def test_cross_page_quote_is_not_verified():
    doc = _doc("The Company reported Greater China", "net sales of 82,378 million.")
    located = locate_quote(doc, "Greater China net sales of 82,378 million.")
    assert located.status == "cross_page"
    assert "cross_page_quote" in located.flags

    verdict = check_claim(
        doc,
        Claim(
            id="cross",
            claim="Greater China net sales were 82,378.",
            quote="Greater China net sales of 82,378 million.",
        ),
    )
    assert verdict.status == "UNVERIFIED"
    assert "cross_page_quote" in verdict.flags
    assert "Citation check only; no semantic judgment performed." in verdict.notes


def test_duplicate_quote_is_ambiguous_and_unverified():
    doc = _doc("Repeat token here.\n\nRepeat token here.")
    located = locate_quote(doc, "Repeat token here.")
    assert located.status == "ambiguous"
    assert "ambiguous_multiple_matches" in located.flags
    assert len(located.matches) == 2

    verdict = check_claim(
        doc,
        Claim(id="dup", claim="Repeat token here.", quote="Repeat token here."),
    )
    assert verdict.status == "UNVERIFIED"
    assert "ambiguous_multiple_matches" in verdict.flags
    assert len(verdict.locations) == 2


def test_fuzzy_tie_breaking_picks_earliest_position():
    doc = _doc(
        "AAA Services revenue rose 13 percent in FY2026.\n\n"
        "BBB Services revenue rose 13 percent in FY2026."
    )
    quote = "Services revenue rose 13 percent in FY2025"
    located = locate_quote(doc, quote)
    assert located.fuzzy_hint is not None
    assert located.fuzzy_hint.page == 1
    assert "AAA" in doc.pages[0].text[max(0, located.fuzzy_hint.char_start - 4) : located.fuzzy_hint.char_end]
    again = locate_quote(doc, quote)
    assert again.fuzzy_hint.char_start == located.fuzzy_hint.char_start
    assert again.fuzzy_score == located.fuzzy_score


def test_fuzzy_hint_never_promotes_to_verified():
    doc = _doc("Greater China net sales were 82,378 million in fiscal 2026.")
    verdict = check_claim(
        doc,
        Claim(
            id="altered-digit",
            claim="Greater China net sales were 92,378 million.",
            quote="Greater China net sales were 92,378 million in fiscal 2026.",
        ),
    )
    assert verdict.status != "VERIFIED"
    assert verdict.status == "MISMATCH"


def test_dropped_negation_is_mismatch_not_verified():
    doc = _doc("Supply constraints were not material to full-year results.")
    verdict = check_claim(
        doc,
        Claim(
            id="negation",
            claim="Supply constraints were material to full-year results.",
            quote="Supply constraints were material to full-year results.",
        ),
    )
    assert verdict.status == "MISMATCH"
    assert verdict.status != "VERIFIED"


def test_missing_quote_is_unverified_with_semantic_note():
    doc = _doc("Only local operating commentary appears here.")
    verdict = check_claim(
        doc,
        Claim(
            id="missing",
            claim="A Lisbon campus opened.",
            quote="research campus in Lisbon",
        ),
    )
    assert verdict.status == "UNVERIFIED"
    joined = " ".join(verdict.notes)
    assert "Citation check only; no semantic judgment performed." in joined
    assert "未做含义判断" in joined
