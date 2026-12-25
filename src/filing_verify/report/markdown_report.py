"""Clean Markdown verification report."""

from __future__ import annotations

from filing_verify.core.locate import LocateResult
from filing_verify.core.models import Report


def render_markdown(report: Report) -> str:
    lines = [
        "# filing-verify report",
        "",
        f"Document: `{report.document}`",
        "",
        report.notice,
        "",
        "## Summary",
        "",
    ]
    summary = report.summary()
    lines.append(
        f"- VERIFIED: {summary['VERIFIED']}; MISMATCH: {summary['MISMATCH']}; UNVERIFIED: {summary['UNVERIFIED']}"
    )
    lines.extend(["", "## Claims", ""])
    for result in report.results:
        lines.append(f"### {result.id}: {result.status}")
        lines.append("")
        lines.append(f"- Claim: {result.claim}")
        if result.quote:
            lines.append(f"- Quote: {result.quote}")
        if result.flags:
            lines.append(f"- Flags: {', '.join(result.flags)}")
        for location in result.locations:
            lines.append(
                f"- Location: page {location.page}, paragraph {location.paragraph}, "
                f"line {location.line}, chars {location.char_start}-{location.char_end}"
            )
            lines.append(f"- Excerpt: {location.excerpt}")
        if result.fuzzy_hint is not None:
            hint = result.fuzzy_hint
            lines.append(
                f"- Fuzzy hint (not verified): page {hint.page}, chars {hint.char_start}-{hint.char_end}, "
                f"score {result.fuzzy_score}"
            )
            lines.append(f"- Hint excerpt: {hint.excerpt}")
        for check in result.number_checks:
            status = "MATCH" if check.matched else "FAIL"
            lines.append(f"- Number check ({check.kind}, {status}): {check.formula}")
            if check.detail:
                lines.append(f"  - {check.detail}")
        for note in result.notes:
            lines.append(f"- Note: {note}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_locate_markdown(result: LocateResult, quote: str) -> str:
    lines = [
        "# filing-verify locate",
        "",
        f"Quote: {quote}",
        f"Status: {result.status}",
        "",
    ]
    if result.flags:
        lines.append(f"Flags: {', '.join(result.flags)}")
        lines.append("")
    if result.explanation:
        lines.append(result.explanation)
        lines.append("")
    for match in result.matches:
        lines.append(
            f"- page {match.page}, paragraph {match.paragraph}, line {match.line}, "
            f"chars {match.char_start}-{match.char_end}"
        )
        lines.append(f"  excerpt: {match.excerpt}")
    if result.fuzzy_hint is not None:
        hint = result.fuzzy_hint
        lines.append(
            f"- fuzzy hint (never VERIFIED): page {hint.page}, chars {hint.char_start}-{hint.char_end}, "
            f"score {result.fuzzy_score}"
        )
        lines.append(f"  excerpt: {hint.excerpt}")
    return "\n".join(lines).rstrip() + "\n"
