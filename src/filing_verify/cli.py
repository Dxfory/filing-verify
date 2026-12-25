"""Command-line interface: check, locate, and demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from filing_verify.core.locate import locate_quote
from filing_verify.core.models import Claim, Report
from filing_verify.core.verdict import verify_claims
from filing_verify.readers import InputError, read_document
from filing_verify.report.html_report import render_html
from filing_verify.report.json_report import render_json
from filing_verify.report.markdown_report import render_locate_markdown, render_markdown


def _eprint(message: str) -> None:
    print(message, file=sys.stderr)


def find_examples_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "examples",
        here.parent.parent / "examples",
        Path.cwd() / "examples",
    ]
    for candidate in candidates:
        if (candidate / "sample_filing.md").is_file() and (candidate / "sample_claims.json").is_file():
            return candidate
    raise InputError("Bundled examples/sample_filing.md and sample_claims.json were not found")


def _split_md_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for char in stripped:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "|":
            cells.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    cells.append("".join(current).strip())
    return cells


def parse_markdown_claims(text: str) -> list[Claim]:
    rows = [line for line in text.splitlines() if line.strip().startswith("|")]
    if len(rows) < 2:
        raise InputError("Markdown claims table must include a header and at least one row")
    header = [cell.lower() for cell in _split_md_row(rows[0])]
    try:
        id_idx = header.index("id")
        claim_idx = header.index("claim")
        quote_idx = header.index("quote")
    except ValueError as exc:
        raise InputError("Markdown claims table must include columns: id, claim, quote") from exc
    claims: list[Claim] = []
    for row in rows[1:]:
        cells = _split_md_row(row)
        if cells and all(set(cell) <= {"-", ":"} and cell for cell in cells):
            continue
        if max(id_idx, claim_idx, quote_idx) >= len(cells):
            raise InputError(f"Markdown claims row is missing columns: {row}")
        payload: dict[str, Any] = {
            "id": cells[id_idx],
            "claim": cells[claim_idx],
            "quote": cells[quote_idx],
        }
        claims.append(Claim.from_dict(payload))
    if not claims:
        raise InputError("Markdown claims table contains no claims")
    return claims


def load_claims(path: str | Path) -> list[Claim]:
    file_path = Path(path)
    if not file_path.exists():
        raise InputError(f"Claims file not found: {file_path}")
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError(f"Unreadable claims file: {file_path}: {exc}") from exc
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".json":
            payload = json.loads(text)
            if isinstance(payload, dict) and "claims" in payload:
                items = payload["claims"]
            elif isinstance(payload, list):
                items = payload
            else:
                raise InputError("JSON claims must be a list or an object with a 'claims' list")
            if not isinstance(items, list):
                raise InputError("JSON claims must be a list")
            return [Claim.from_dict(item) for item in items]
        if suffix in {".md", ".markdown"}:
            return parse_markdown_claims(text)
    except InputError:
        raise
    except (json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        raise InputError(f"Invalid claims file {file_path}: {exc}") from exc
    raise InputError(f"Unsupported claims file type: {suffix or '<none>'}")


def render_report(report: Report, fmt: str) -> str:
    if fmt == "json":
        return render_json(report)
    if fmt == "md":
        return render_markdown(report)
    if fmt == "html":
        return render_html(report)
    raise InputError(f"Unsupported format: {fmt}")


def _write_or_print(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
        if not text.endswith("\n"):
            sys.stdout.write("\n")


def cmd_check(args: argparse.Namespace) -> int:
    document = read_document(args.doc)
    claims = load_claims(args.claims)
    report = verify_claims(document, claims)
    _write_or_print(render_report(report, args.format), args.out)
    return report.exit_code()


def cmd_locate(args: argparse.Namespace) -> int:
    document = read_document(args.doc)
    result = locate_quote(document, args.quote)
    if args.format == "json":
        payload = {
            "status": result.status,
            "flags": result.flags,
            "explanation": result.explanation,
            "matches": [match.to_dict() for match in result.matches],
            "fuzzy_hint": result.fuzzy_hint.to_dict() if result.fuzzy_hint else None,
            "fuzzy_score": result.fuzzy_score,
        }
        text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    elif args.format == "md":
        text = render_locate_markdown(result, args.quote)
    else:
        raise InputError(f"Unsupported locate format: {args.format}")
    _write_or_print(text, getattr(args, "out", None))
    if result.status == "found":
        return 0
    return 2


def cmd_demo(args: argparse.Namespace) -> int:
    examples = find_examples_dir()
    document = read_document(examples / "sample_filing.md")
    claims = load_claims(examples / "sample_claims.json")
    report = verify_claims(document, claims)
    _write_or_print(render_report(report, args.format), args.out)
    return report.exit_code()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="filing-verify",
        description="Offline citation and numeric checks for local financial filings.",
    )
    sub = parser.add_subparsers(dest="command")

    check = sub.add_parser("check", help="Verify claims against a local filing")
    check.add_argument("--doc", required=True, help="Path to .pdf, .html, .htm, .md, or .txt")
    check.add_argument("--claims", required=True, help="Path to claims JSON or Markdown table")
    check.add_argument("--out", help="Optional output path")
    check.add_argument("--format", choices=["json", "md", "html"], default="json")

    locate = sub.add_parser("locate", help="Locate a quote in a local filing")
    locate.add_argument("--doc", required=True)
    locate.add_argument("--quote", required=True)
    locate.add_argument("--format", choices=["json", "md"], default="json")

    demo = sub.add_parser("demo", help="Run the bundled offline synthetic example")
    demo.add_argument("--format", choices=["md", "json", "html"], default="md")
    demo.add_argument("--out", help="Optional output path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if not args.command:
            parser.print_help(sys.stderr)
            return 3
        if args.command == "check":
            return cmd_check(args)
        if args.command == "locate":
            return cmd_locate(args)
        if args.command == "demo":
            return cmd_demo(args)
        return 3
    except InputError as exc:
        _eprint(str(exc))
        return 3
    except BrokenPipeError:
        return 3
    except SystemExit as exc:
        code = exc.code
        if code in (0, None):
            return 0
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
