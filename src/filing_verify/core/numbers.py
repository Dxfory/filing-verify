"""Deterministic financial number parsing, units, rounding, dashes, and YoY."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from filing_verify.core.models import NumberCheck, ParsedNumber

UNIT_FACTORS: dict[str, float] = {
    "thousand": 1_000.0,
    "million": 1_000_000.0,
    "billion": 1_000_000_000.0,
    "千": 1_000.0,
    "万": 10_000.0,
    "百万": 1_000_000.0,
    "亿": 100_000_000.0,
}

DASH_TOKENS = {
    "—",
    "–",
    "-",
    "—%",
    "— %",
    "–%",
    "– %",
    "-%",
    "- %",
    "−",
    "− %",
}

_UNIT_PATTERN = r"(?:thousand|million|billion|百万|千|万|亿)"
_CURRENCY = r"[$€£¥]"
_NUMBER_BODY = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"

_TOKEN_RE = re.compile(
    rf"""
    (?P<dash>(?:—|–|−)\s*%?|-\s*%)
    |(?P<paren_pct>\(\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})\s*(?:{_UNIT_PATTERN})?\s*\)\s*%)
    |(?P<paren_inner_pct>\(\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})\s*(?:{_UNIT_PATTERN})?\s*%\s*\))
    |(?P<paren_bps>\(\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})\s*(?:bps|bp)\s*\))
    |(?P<paren>\(\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})\s*(?:{_UNIT_PATTERN})?\s*\))
    |(?P<bps>[+-]?\s*(?:{_NUMBER_BODY})\s*(?:bps|bp)\b)
    |(?P<signed_pct>[+-]\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})\s*%)
    |(?P<signed>[+-]\s*(?:{_CURRENCY}\s*)?(?:{_NUMBER_BODY})(?:\s*{_UNIT_PATTERN})?)
    |(?P<currency>{_CURRENCY}\s*(?:{_NUMBER_BODY})(?:\s*{_UNIT_PATTERN})?)
    |(?P<pct>(?:{_NUMBER_BODY})\s*%)
    |(?P<plain>(?:{_NUMBER_BODY})(?:\s*{_UNIT_PATTERN})?)
    """,
    re.VERBOSE | re.IGNORECASE,
)

_UNIT_RE = re.compile(_UNIT_PATTERN, re.IGNORECASE)
_CURRENCY_RE = re.compile(_CURRENCY)


def is_dash_token(token: str) -> bool:
    compact = re.sub(r"\s+", " ", token.strip())
    collapsed = compact.replace(" ", "")
    if compact in DASH_TOKENS or collapsed in {t.replace(" ", "") for t in DASH_TOKENS}:
        return True
    if re.fullmatch(r"[—–−\-]\s*%?", compact):
        return True
    return False


def convert_unit(value: float, unit: str) -> float:
    key = unit.strip()
    if key.lower() in {"thousand", "million", "billion"}:
        key = key.lower()
    if key not in UNIT_FACTORS:
        raise ValueError(f"Unsupported unit: {unit}")
    return value * UNIT_FACTORS[key]


def round_to_places(value: float, places: int) -> float:
    quant = Decimal("1") if places <= 0 else Decimal("1").scaleb(-places)
    rounded = Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP)
    return float(rounded)


def _decimal_places(number_text: str) -> int:
    if "." not in number_text:
        return 0
    return len(number_text.split(".", 1)[1])


def _parse_numeric_body(raw: str) -> tuple[float, int, str | None, str | None, bool, bool]:
    is_percent = "%" in raw
    is_bps = bool(re.search(r"\bbps?\b", raw, re.I))
    negative = raw.strip().startswith("(") or raw.strip().startswith("-") or raw.strip().startswith("−")
    if raw.strip().startswith("+"):
        negative = False
    currency_match = _CURRENCY_RE.search(raw)
    currency = currency_match.group(0) if currency_match else None
    unit_match = _UNIT_RE.search(raw)
    unit = unit_match.group(0) if unit_match else None
    if unit and unit.lower() in {"thousand", "million", "billion"}:
        unit = unit.lower()
    body_match = re.search(_NUMBER_BODY, raw)
    if not body_match:
        raise ValueError(f"No numeric body in {raw!r}")
    body = body_match.group(0)
    places = _decimal_places(body)
    value = float(body.replace(",", ""))
    if negative:
        value = -abs(value)
    return value, places, unit, currency, is_percent, is_bps


def normalize_minus_signs(text: str) -> str:
    return text.replace("\u2212", "-").replace("−", "-")


def parse_numbers(text: str) -> list[ParsedNumber]:
    text = normalize_minus_signs(text)
    results: list[ParsedNumber] = []
    for match in _TOKEN_RE.finditer(text):
        raw = match.group(0)
        if match.group("dash") or is_dash_token(raw):
            continue
        # A lone hyphen used as a dash cell is skipped above; signed numbers remain.
        try:
            value, places, unit, currency, is_percent, is_bps = _parse_numeric_body(raw)
        except ValueError:
            continue
        base = value
        if unit:
            factor_key = unit if unit in UNIT_FACTORS else unit.lower()
            base = value * UNIT_FACTORS[factor_key]
        results.append(
            ParsedNumber(
                raw=raw,
                value=value,
                base_value=base,
                is_percent=is_percent,
                is_bps=is_bps,
                decimal_places=places,
                unit=unit,
                currency=currency,
                start=match.start(),
                end=match.end(),
            )
        )
    return results


def parse_number_token(token: str) -> ParsedNumber:
    parsed = parse_numbers(token)
    if len(parsed) != 1:
        # Allow a bare token that includes surrounding spaces.
        parsed = parse_numbers(token.strip())
    if not parsed:
        raise ValueError(f"Could not parse number: {token}")
    return parsed[0]


def numbers_equivalent(left: ParsedNumber, right: ParsedNumber) -> bool:
    if left.is_percent != right.is_percent:
        return False
    if left.is_bps != right.is_bps:
        return False
    if (left.value < 0) != (right.value < 0):
        return False
    if left.unit and right.unit and left.unit != right.unit:
        return False
    if left.unit or right.unit:
        return left.base_value == right.base_value
    return left.value == right.value


def operand_base_value(value: float | str) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    parsed = parse_number_token(str(value))
    return parsed.base_value if parsed.unit else parsed.value


def format_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,}"


def recompute_yoy(current: float | str, prior: float | str, reported: str) -> NumberCheck:
    if is_dash_token(str(reported)):
        return NumberCheck(
            kind="yoy",
            matched=False,
            formula=f"reported change is dash token {reported!r}; not parsed as 0",
            detail="Dash / em-dash means not meaningful or unchanged as reported.",
            reported=str(reported),
        )
    current_value = operand_base_value(current)
    prior_value = operand_base_value(prior)
    reported_parsed = parse_number_token(str(reported))
    if prior_value == 0:
        return NumberCheck(
            kind="yoy",
            matched=False,
            formula=f"({format_number(current_value)} - {format_number(prior_value)}) / {format_number(prior_value)} is undefined",
            detail="Prior-year value is zero; YoY is not meaningful.",
            reported=str(reported),
        )
    raw_ratio = (Decimal(str(current_value)) - Decimal(str(prior_value))) / Decimal(str(prior_value))
    if reported_parsed.is_percent:
        raw_display = float(raw_ratio * Decimal(100))
        places = reported_parsed.decimal_places
        rounded = round_to_places(raw_display, places)
        matched = rounded == reported_parsed.value
        formula = (
            f"({_plain(current_value)} - {_plain(prior_value)}) / {_plain(prior_value)} "
            f"= {raw_display:.10f}% rounded to {places} decimal places = {_plain(rounded)}%"
        )
        return NumberCheck(
            kind="yoy",
            matched=matched,
            formula=formula,
            detail="YoY percent recomputed and rounded to the filing's displayed decimal places.",
            rounded_value=rounded,
            reported=str(reported),
        )
    if reported_parsed.is_bps:
        raw_display = float(raw_ratio * Decimal(10_000))
        places = reported_parsed.decimal_places
        rounded = round_to_places(raw_display, places)
        matched = rounded == reported_parsed.value
        formula = (
            f"({_plain(current_value)} - {_plain(prior_value)}) / {_plain(prior_value)} "
            f"= {raw_display:.10f} bps rounded to {places} decimal places = {_plain(rounded)} bps"
        )
        return NumberCheck(
            kind="yoy",
            matched=matched,
            formula=formula,
            detail="YoY basis points recomputed and rounded to the filing's displayed decimal places.",
            rounded_value=rounded,
            reported=str(reported),
        )
    raw_display = current_value - prior_value
    places = reported_parsed.decimal_places
    rounded = round_to_places(raw_display, places)
    matched = rounded == reported_parsed.value
    formula = (
        f"{_plain(current_value)} - {_plain(prior_value)} = {_plain(raw_display)} "
        f"rounded to {places} decimal places = {_plain(rounded)}"
    )
    return NumberCheck(
        kind="yoy",
        matched=matched,
        formula=formula,
        detail="Absolute change recomputed and rounded to the filing's displayed decimal places.",
        rounded_value=rounded,
        reported=str(reported),
    )


def _plain(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(value)


def coerce_yoy_check(payload: dict[str, Any]) -> tuple[float | str, float | str, str]:
    current = payload.get("current", payload.get("current_value"))
    prior = payload.get("prior", payload.get("prior_value"))
    reported = payload.get("reported", payload.get("reported_change", payload.get("change")))
    if current is None or prior is None or reported is None:
        raise ValueError("yoy_check requires current, prior, and reported")
    return current, prior, str(reported)


def find_dash_percent_lines(text: str) -> list[str]:
    hits: list[str] = []
    for line in text.splitlines():
        if re.search(r"(?:—|–|−|-)\s*%", line):
            hits.append(line.strip())
    return hits


def line_name_in_text(text: str, line_name: str) -> bool:
    pattern = re.compile(rf"(?<!\w){re.escape(line_name)}(?!\w)", re.IGNORECASE)
    return bool(pattern.search(text))


def line_has_dash_change(text: str, line_name: str) -> bool:
    name_pattern = re.compile(rf"(?<!\w){re.escape(line_name)}(?!\w)", re.IGNORECASE)
    pattern = re.compile(
        rf"(?<!\w){re.escape(line_name)}(?!\w).*?(?:—|–|−|-)\s*%",
        re.IGNORECASE,
    )
    if pattern.search(text):
        return True
    for line in text.splitlines():
        if name_pattern.search(line) and re.search(r"(?:—|–|−|-)\s*%", line):
            return True
    return False
