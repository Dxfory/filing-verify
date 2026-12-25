from pathlib import Path

from filing_verify.core.locate import locate_quote
from filing_verify.core.models import Claim, Document, Page
from filing_verify.core.numbers import parse_numbers, recompute_yoy
from filing_verify.core.verdict import check_claim
from filing_verify.readers.html import read_html


def _doc(text: str) -> Document:
    return Document(path="memory", format="md", pages=[Page.from_text(1, text)])


def test_html_table_extraction_preserves_pipe_separators_and_matches_quotes(tmp_path: Path):
    path = tmp_path / "geo.html"
    path.write_text(
        """<!DOCTYPE html>
<html><body>
<table>
  <tr><th>Region</th><th>2026</th><th>2025</th><th>Change</th></tr>
  <tr><td>Greater China</td><td>$ 82,378</td><td>$ 64,377</td><td>28 %</td></tr>
</table>
</body></html>
""",
        encoding="utf-8",
    )
    doc = read_html(path)
    text = doc.pages[0].text
    assert "Greater China | $ 82,378 | $ 64,377 | 28 %" in " ".join(text.split())
    located = locate_quote(doc, "Greater China | $ 82,378 | $ 64,377 | 28 %")
    assert located.status == "found"
    result = check_claim(
        doc,
        Claim(
            id="html-gc",
            claim="Greater China net sales were 82,378.",
            quote="Greater China | $ 82,378 | $ 64,377 | 28 %",
        ),
    )
    assert result.status == "VERIFIED"


def test_unicode_minus_and_parenthesized_scaled_negatives_parse_as_negative():
    cases = {
        "−5%": (-5.0, True, False, None),
        "−10 bps": (-10.0, False, True, None),
        "−5": (-5.0, False, False, None),
        "(5 million)": (-5.0, False, False, "million"),
        "($5 million)": (-5.0, False, False, "million"),
        "(10 bps)": (-10.0, False, True, None),
        "(10 %)": (-10.0, True, False, None),
    }
    for raw, (value, is_percent, is_bps, unit) in cases.items():
        parsed = parse_numbers(raw)
        assert parsed, f"failed to parse {raw!r}"
        item = parsed[0]
        assert item.value == value, raw
        assert item.is_percent is is_percent, raw
        assert item.is_bps is is_bps, raw
        assert item.unit == unit, raw
        if unit == "million":
            assert item.base_value == -5_000_000


def test_five_million_does_not_match_five_billion():
    doc = _doc("Segment revenue was 5 billion in the period.\n")
    result = check_claim(
        doc,
        Claim(
            id="scale-mismatch",
            claim="Segment revenue was 5 million.",
            quote="Segment revenue was 5 billion in the period.",
            expected_numbers=["5 million"],
        ),
    )
    assert result.status == "MISMATCH"


def test_mixed_unit_yoy_five_million_vs_4000000_is_25_percent():
    check = recompute_yoy(current="5 million", prior="4000000", reported="25%")
    assert check.matched is True
    assert check.rounded_value == 25
    assert "25%" in check.formula


def test_yoy_check_fabricated_operands_not_in_source_are_mismatch():
    doc = _doc("| Greater China | 82,378 | 64,377 | 28% |\n")
    result = check_claim(
        doc,
        Claim(
            id="fabricated-yoy",
            claim="Greater China net sales increased 28%.",
            quote="Greater China | 82,378 | 64,377 | 28%",
            yoy_check={"current": 128, "prior": 100, "reported": "28%"},
        ),
    )
    assert result.status == "MISMATCH"
    assert "yoy_operand_not_in_source" in result.flags


def test_neutral_dash_row_claim_is_verified_while_broad_growth_stays_mismatch():
    filing = """
| Category | 2026 | 2025 | Change |
| Tablets | 26,694 | 26,694 | — % |
| Wearables | 37,005 | 37,005 | — % |
"""
    doc = _doc(filing)
    neutral = check_claim(
        doc,
        Claim(
            id="neutral-tablets",
            claim="Tablets net sales were 26,694.",
            quote="| Tablets | 26,694 | 26,694 | — % |",
        ),
    )
    english = check_claim(
        doc,
        Claim(
            id="en-broad",
            claim="All product categories grew",
            quote="| Tablets | 26,694 | 26,694 | — % |",
        ),
    )
    chinese = check_claim(
        doc,
        Claim(
            id="cn-broad",
            claim="各产品线全面增长",
            quote="| Tablets | 26,694 | 26,694 | — % |",
        ),
    )
    assert neutral.status == "VERIFIED"
    assert english.status == "MISMATCH"
    assert chinese.status == "MISMATCH"


def test_fiscal_year_in_claim_prose_does_not_mismatch_row_quote():
    doc = _doc("| Greater China | 82,378 | 64,377 | 28% |\n")
    result = check_claim(
        doc,
        Claim(
            id="year-prose",
            claim="In fiscal 2026 Greater China net sales were 82,378.",
            quote="Greater China | 82,378 | 64,377 | 28%",
        ),
    )
    assert result.status == "VERIFIED"


def test_require_positive_lines_missing_line_is_unverified_and_ai_does_not_match_email():
    missing_doc = _doc("| Devices | 10 | 9 | 11% |\n| Email | 4 | 4 | — % |\n")
    missing = check_claim(
        missing_doc,
        Claim(
            id="missing-line",
            claim="Devices sales were 10.",
            quote="| Devices | 10 | 9 | 11% |",
            require_positive_lines=["Cloud"],
        ),
    )
    assert missing.status == "UNVERIFIED"
    assert "required_line_not_found" in missing.flags

    ai_doc = _doc("| Email | 4 | 4 | — % |\n| Devices | 10 | 9 | 11% |\n")
    ai_claim = check_claim(
        ai_doc,
        Claim(
            id="ai-line",
            claim="Devices sales were 10.",
            quote="| Devices | 10 | 9 | 11% |",
            require_positive_lines=["AI"],
        ),
    )
    assert ai_claim.status == "UNVERIFIED"
    assert "required_line_not_found" in ai_claim.flags
    assert ai_claim.status != "VERIFIED"
