from filing_verify.core.models import Claim, Document, Page
from filing_verify.core.numbers import (
    convert_unit,
    is_dash_token,
    parse_numbers,
    recompute_yoy,
    round_to_places,
)
from filing_verify.core.verdict import check_claim, verify_claims


GREATER_CHINA_FILING = """
Net sales by geography

| Region | 2026 | 2025 | Change |
| Greater China | 82,378 | 64,377 | 28% |
| Rest of Asia Pacific | 32,700 | 53,750 | (39)% |
"""

CATEGORY_FILING = """
Net sales by category for fiscal 2026 and 2025 were as follows (dollars in millions):

| Category | 2026 | 2025 | Change |
| Devices | 201,183 | 200,583 | 0% |
| Computers | 33,708 | 29,984 | 12% |
| Tablets | 26,694 | 26,694 | — % |
| Wearables | 37,005 | 37,005 | — % |
| Services | 96,169 | 85,200 | 13% |

Tablets Change is reported as — %. Wearables Change is reported as — %.
Devices operating margin declined (4)% in the March quarter.
Other expense was (1,250).
"""


def _doc(text: str) -> Document:
    return Document(path="memory", format="md", pages=[Page.from_text(1, text)])


def test_parse_thousands_decimals_currency_signs_percent_and_bps():
    text = "Revenue $82,378 million, margin 48.8%, change +15%, decline -4%, spread 60 bps, fee €12.5."
    parsed = parse_numbers(text)
    values = [item.value for item in parsed]
    assert 82378 in values
    assert 48.8 in values
    assert 15 in values
    assert -4 in values
    assert 60 in values
    assert 12.5 in values
    percents = [item for item in parsed if item.is_percent]
    assert any(item.value == 48.8 and item.decimal_places == 1 for item in percents)
    bps = [item for item in parsed if item.is_bps]
    assert bps and bps[0].value == 60


def test_parentheses_negatives():
    parsed = parse_numbers("Change (4)% and other expense (1,250).")
    by_raw = {item.raw.replace(" ", ""): item for item in parsed}
    assert any(item.value == -4 and item.is_percent for item in parsed)
    assert any(item.value == -1250 for item in parsed)
    assert "(4)%" in "".join(by_raw) or any(item.value == -4 for item in parsed)


def test_unit_conversions_fixed_table_only():
    assert convert_unit(1, "thousand") == 1_000
    assert convert_unit(1, "million") == 1_000_000
    assert convert_unit(1, "billion") == 1_000_000_000
    assert convert_unit(1, "千") == 1_000
    assert convert_unit(1, "万") == 10_000
    assert convert_unit(1, "百万") == 1_000_000
    assert convert_unit(1, "亿") == 100_000_000
    parsed = parse_numbers("Total 1.5 billion and 3万 and 2亿.")
    bases = [item.base_value for item in parsed]
    assert 1_500_000_000 in bases
    assert 30_000 in bases
    assert 200_000_000 in bases


def test_rounding_27_96_percent_to_28():
    raw = (82378 - 64377) / 64377 * 100
    assert round(raw, 2) == 27.96
    assert round_to_places(raw, 0) == 28
    check = recompute_yoy(current=82378, prior=64377, reported="28%")
    assert check.matched is True
    assert "28%" in check.formula
    assert "82,378" in check.formula.replace(",", "") or "82378" in check.formula.replace(",", "")
    assert check.rounded_value == 28


def test_em_dash_is_not_parsed_as_zero():
    for token in ["—", "— %", "–", "- %", "– %"]:
        assert is_dash_token(token) is True
    parsed = parse_numbers("Tablets | 26,694 | 26,694 | — % |")
    assert all(item.value != 0 or item.is_percent is False or "—" not in item.raw for item in parsed)
    assert not any(item.raw.strip() in {"—", "— %", "-", "- %"} for item in parsed)
    assert not any(item.value == 0 and item.is_percent for item in parsed)


def test_greater_china_yoy_28_percent_is_verified_with_formula():
    doc = _doc(GREATER_CHINA_FILING)
    result = check_claim(
        doc,
        Claim(
            id="gc-yoy",
            claim="Greater China net sales increased 28% year over year.",
            quote="Greater China | 82,378 | 64,377 | 28%",
            expected_numbers=["82,378", "64,377", "28%"],
            yoy_check={"current": 82378, "prior": 64377, "reported": "28%"},
        ),
    )
    assert result.status == "VERIFIED"
    formulas = " ".join(check.formula for check in result.number_checks)
    assert "82378" in formulas.replace(",", "")
    assert "64377" in formulas.replace(",", "")
    assert "28%" in formulas


def test_all_product_categories_grew_is_mismatch_when_dash_percent_present():
    doc = _doc(CATEGORY_FILING)
    english = check_claim(
        doc,
        Claim(
            id="en-broad",
            claim="All product categories grew",
            quote="Net sales by category for fiscal 2026 and 2025 were as follows (dollars in millions):",
            require_positive_lines=["Devices", "Computers", "Tablets", "Wearables", "Services"],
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
    assert english.status == "MISMATCH"
    assert chinese.status == "MISMATCH"
    assert english.status != "VERIFIED"
    assert chinese.status != "VERIFIED"


def test_positive_growth_claim_against_dash_line_is_mismatch():
    doc = _doc(CATEGORY_FILING)
    result = check_claim(
        doc,
        Claim(
            id="wearables-grew",
            claim="Wearables grew 5%.",
            quote="| Wearables | 37,005 | 37,005 | — % |",
            expected_numbers=["5%"],
        ),
    )
    assert result.status == "MISMATCH"


def test_verify_claims_report_contains_assurance_notice():
    doc = _doc(GREATER_CHINA_FILING)
    report = verify_claims(
        doc,
        [
            Claim(
                id="gc-yoy",
                claim="Greater China net sales increased 28%.",
                quote="Greater China | 82,378 | 64,377 | 28%",
                yoy_check={"current": 82378, "prior": 64377, "reported": "28%"},
            )
        ],
    )
    assert "do not constitute financial assurance or investment advice" in report.notice.lower() or (
        "do not constitute financial assurance or investment advice" in report.notice
    )
    assert report.results[0].status == "VERIFIED"
