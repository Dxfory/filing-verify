"""Single-document claim checking and three-state verdicts."""

from __future__ import annotations

import re

from filing_verify.core.locate import FUZZY_THRESHOLD, locate_quote
from filing_verify.core.models import (
    CITATION_ONLY_NOTE,
    NO_SEMANTIC_NOTE,
    Claim,
    ClaimResult,
    Document,
    NumberCheck,
    Report,
)
from filing_verify.core.normalize import normalize_text
from filing_verify.core.numbers import (
    coerce_yoy_check,
    find_dash_percent_lines,
    is_dash_token,
    line_has_dash_change,
    line_name_in_text,
    numbers_equivalent,
    parse_number_token,
    parse_numbers,
    recompute_yoy,
)

BROAD_GROWTH_MARKERS = (
    "各产品线全面增长",
    "全面增长",
    "all product categories grew",
    "all product lines grew",
    "all categories grew",
    "every product category grew",
    "every product line grew",
    "broad growth across product",
)

GROWTH_WORDS = re.compile(
    r"\b(grew|grow|growth|increased|increase|rose|up)\b|增长|上升",
    re.IGNORECASE,
)


def _document_text(document: Document) -> str:
    return "\n\n".join(page.text for page in document.pages)


def _asserts_broad_growth(claim_text: str) -> bool:
    lowered = claim_text.lower()
    return any(marker.lower() in lowered or marker in claim_text for marker in BROAD_GROWTH_MARKERS)


def _notes_unverified(*extra: str) -> list[str]:
    notes = [CITATION_ONLY_NOTE]
    for item in extra:
        if item and item not in notes:
            notes.append(item)
    return notes


def _is_standalone_year(item) -> bool:
    return (
        not item.is_percent
        and not item.is_bps
        and item.unit is None
        and item.currency is None
        and float(item.value).is_integer()
        and 1900 <= abs(item.value) <= 2099
    )


def _claim_expected_numbers(claim: Claim) -> list[str]:
    if claim.expected_numbers:
        return list(claim.expected_numbers)
    parsed = parse_numbers(claim.claim)
    return [item.raw for item in parsed if not _is_standalone_year(item)]


def _number_in_text(token: str, text: str) -> bool:
    try:
        expected = parse_number_token(token)
    except ValueError:
        return token in text
    for found in parse_numbers(text):
        if numbers_equivalent(expected, found):
            return True
    return False


def _operand_in_source(operand: float | str, text: str) -> bool:
    if isinstance(operand, (int, float)):
        target = float(operand)
        for found in parse_numbers(text):
            if found.is_percent or found.is_bps:
                continue
            if found.unit:
                if found.base_value == target or found.value == target:
                    return True
            elif found.value == target:
                return True
        return False
    return _number_in_text(str(operand), text)


def _missing_required_lines(document: Document, claim: Claim) -> list[str]:
    if not claim.require_positive_lines:
        return []
    full_text = _document_text(document)
    return [name for name in claim.require_positive_lines if not line_name_in_text(full_text, name)]


def _auto_yoy_from_excerpt(excerpt: str, claim: Claim) -> NumberCheck | None:
    numbers = parse_numbers(excerpt)
    percents = [item for item in numbers if item.is_percent]
    absolutes = [item for item in numbers if not item.is_percent and not item.is_bps]
    if len(absolutes) >= 2 and percents:
        reported = percents[-1]
        claim_percents = [item for item in parse_numbers(claim.claim) if item.is_percent]
        if claim_percents:
            reported_token = claim_percents[-1].raw
        else:
            reported_token = reported.raw
        return recompute_yoy(absolutes[0].value, absolutes[1].value, reported_token)
    return None


def _dash_semantics_checks(document: Document, claim: Claim, excerpt: str) -> list[NumberCheck]:
    checks: list[NumberCheck] = []
    full_text = _document_text(document)
    dash_lines = find_dash_percent_lines(full_text)
    excerpt_has_dash = bool(re.search(r"(?:—|–|−|-)\s*%", excerpt)) or any(
        is_dash_token(part) for part in re.split(r"[|\n]", excerpt)
    )

    if claim.require_positive_lines:
        failed = [
            name
            for name in claim.require_positive_lines
            if line_has_dash_change(full_text, name)
        ]
        checks.append(
            NumberCheck(
                kind="dash_lines",
                matched=not failed,
                formula="require_positive_lines vs filing dash cells",
                detail=(
                    "Dash percent cells cannot support positive growth: " + ", ".join(failed)
                    if failed
                    else "All required lines show numeric change cells."
                ),
            )
        )

    if _asserts_broad_growth(claim.claim) and dash_lines:
        checks.append(
            NumberCheck(
                kind="broad_growth_dash",
                matched=False,
                formula="broad growth claim vs category rows with dash percent",
                detail="Claim asserts universal growth, but the filing reports dash percent for: "
                + "; ".join(dash_lines),
            )
        )

    if excerpt_has_dash:
        # A dash cell is not zero and cannot confirm a numeric growth assertion.
        claimed_positive_percent = any(
            item.value > 0 and item.is_percent for item in parse_numbers(claim.claim)
        )
        if (
            _asserts_broad_growth(claim.claim)
            or GROWTH_WORDS.search(claim.claim)
            or claimed_positive_percent
        ):
            checks.append(
                NumberCheck(
                    kind="dash_not_zero",
                    matched=False,
                    formula="dash cell is not 0 and is not a positive growth rate",
                    detail="Filing cell is a dash (not meaningful / unchanged as reported), not a numeric increase.",
                )
            )
    return checks


def _numeric_checks(document: Document, claim: Claim, excerpt: str) -> list[NumberCheck]:
    checks: list[NumberCheck] = []
    search_space = excerpt + "\n" + _document_text(document)

    for token in _claim_expected_numbers(claim):
        present = _number_in_text(token, excerpt) or (
            claim.expected_numbers is not None and _number_in_text(token, excerpt)
        )
        if claim.expected_numbers is None:
            present = _number_in_text(token, excerpt)
        else:
            present = _number_in_text(token, excerpt)
        checks.append(
            NumberCheck(
                kind="expected_number",
                matched=present,
                formula=f"claim/expected number {token} in located quote",
                detail="matched" if present else f"{token} not found in the located quote",
                reported=token,
            )
        )

    if claim.yoy_check:
        current, prior, reported = coerce_yoy_check(claim.yoy_check)
        current_present = _operand_in_source(current, search_space)
        prior_present = _operand_in_source(prior, search_space)
        checks.append(
            NumberCheck(
                kind="yoy_operand_not_in_source",
                matched=current_present and prior_present,
                formula=f"yoy operands current={current} prior={prior} appear in quote or source",
                detail=(
                    "matched"
                    if current_present and prior_present
                    else "yoy_check operands are absent from the located quote and source document"
                ),
            )
        )
        checks.append(recompute_yoy(current, prior, reported))
        if not is_dash_token(reported):
            reported_in_quote = _number_in_text(reported, excerpt) or _number_in_text(
                reported, search_space
            )
            checks.append(
                NumberCheck(
                    kind="yoy_reported_present",
                    matched=reported_in_quote,
                    formula=f"reported YoY {reported} appears in the filing quote",
                    detail="matched" if reported_in_quote else "reported YoY figure missing from quote",
                    reported=reported,
                )
            )
    else:
        auto = _auto_yoy_from_excerpt(excerpt, claim)
        if auto is not None and any(item.is_percent for item in parse_numbers(claim.claim)):
            checks.append(auto)

    checks.extend(_dash_semantics_checks(document, claim, excerpt))
    return checks


def check_claim(document: Document, claim: Claim) -> ClaimResult:
    if not claim.quote or not str(claim.quote).strip():
        return ClaimResult(
            id=claim.id,
            status="UNVERIFIED",
            claim=claim.claim,
            quote=claim.quote,
            flags=["missing_quote"],
            notes=_notes_unverified("Claim has no quote provided."),
        )

    located = locate_quote(document, claim.quote)

    if located.status == "ambiguous":
        return ClaimResult(
            id=claim.id,
            status="UNVERIFIED",
            claim=claim.claim,
            quote=claim.quote,
            flags=list(located.flags),
            notes=_notes_unverified(located.explanation),
            locations=list(located.matches),
        )

    if located.status == "cross_page":
        return ClaimResult(
            id=claim.id,
            status="UNVERIFIED",
            claim=claim.claim,
            quote=claim.quote,
            flags=list(located.flags),
            notes=_notes_unverified(located.explanation, "cross_page_quote"),
            locations=list(located.matches),
        )

    if located.status == "found":
        excerpt = located.matches[0].excerpt
        missing_lines = _missing_required_lines(document, claim)
        if missing_lines:
            return ClaimResult(
                id=claim.id,
                status="UNVERIFIED",
                claim=claim.claim,
                quote=claim.quote,
                flags=["required_line_not_found"],
                notes=_notes_unverified(
                    "Required line name not found in the document: " + ", ".join(missing_lines)
                ),
                locations=list(located.matches),
            )
        checks = _numeric_checks(document, claim, excerpt)
        failed = [check for check in checks if not check.matched]
        if failed:
            flags = ["numeric_or_dash_mismatch"]
            if any(check.kind == "yoy_operand_not_in_source" for check in failed):
                flags.append("yoy_operand_not_in_source")
            return ClaimResult(
                id=claim.id,
                status="MISMATCH",
                claim=claim.claim,
                quote=claim.quote,
                flags=flags,
                notes=[check.detail for check in failed],
                locations=list(located.matches),
                number_checks=checks,
            )
        return ClaimResult(
            id=claim.id,
            status="VERIFIED",
            claim=claim.claim,
            quote=claim.quote,
            flags=[],
            notes=["Exact single-page quote found and checked numbers reconcile."],
            locations=list(located.matches),
            number_checks=checks,
        )

    if located.status == "fuzzy" and located.fuzzy_hint is not None:
        excerpt = located.fuzzy_hint.excerpt
        quote_norm = normalize_text(claim.quote)
        excerpt_norm = normalize_text(excerpt)
        altered = quote_norm != excerpt_norm
        quote_numbers = parse_numbers(claim.quote)
        excerpt_numbers = parse_numbers(excerpt)
        number_mismatch = False
        if quote_numbers and excerpt_numbers:
            q_vals = [(n.value, n.is_percent) for n in quote_numbers]
            e_vals = [(n.value, n.is_percent) for n in excerpt_numbers]
            number_mismatch = q_vals != e_vals
        dropped_negation = (" not " in f" {excerpt_norm} " and " not " not in f" {quote_norm} ") or (
            " no " in f" {excerpt_norm} " and " no " not in f" {quote_norm} "
        )
        if altered or number_mismatch or dropped_negation:
            checks = _numeric_checks(document, claim, excerpt)
            return ClaimResult(
                id=claim.id,
                status="MISMATCH",
                claim=claim.claim,
                quote=claim.quote,
                flags=["altered_quote"],
                notes=[
                    "Quote text was altered from the matched passage.",
                    located.explanation,
                ],
                locations=[],
                number_checks=checks,
                fuzzy_hint=located.fuzzy_hint,
                fuzzy_score=located.fuzzy_score,
            )

    extra = [NO_SEMANTIC_NOTE]
    if located.explanation:
        extra.append(located.explanation)
    return ClaimResult(
        id=claim.id,
        status="UNVERIFIED",
        claim=claim.claim,
        quote=claim.quote,
        flags=list(located.flags) or ["quote_not_found"],
        notes=_notes_unverified(*extra),
        locations=[],
        fuzzy_hint=located.fuzzy_hint,
        fuzzy_score=located.fuzzy_score,
    )


def verify_claims(document: Document, claims: list[Claim]) -> Report:
    results = [check_claim(document, claim) for claim in claims]
    return Report(document=document.path, results=results)
