"""Self-contained HTML report. All dynamic text is escaped."""

from __future__ import annotations

from html import escape

from filing_verify.core.models import Report


def render_html(report: Report) -> str:
    summary = report.summary()
    rows = []
    for result in report.results:
        locations = "<br>".join(
            escape(
                f"page {loc.page}, paragraph {loc.paragraph}, line {loc.line}, "
                f"chars {loc.char_start}-{loc.char_end}: {loc.excerpt}"
            )
            for loc in result.locations
        ) or "—"
        checks = "<br>".join(
            escape(
                f"{check.kind}: {'MATCH' if check.matched else 'FAIL'} — {check.formula}"
            )
            for check in result.number_checks
        ) or "—"
        notes = "<br>".join(escape(note) for note in result.notes) or "—"
        flags = escape(", ".join(result.flags) if result.flags else "—")
        rows.append(
            "<tr>"
            f"<td>{escape(result.id)}</td>"
            f"<td>{escape(result.status)}</td>"
            f"<td>{escape(result.claim)}</td>"
            f"<td>{escape(result.quote or '')}</td>"
            f"<td>{flags}</td>"
            f"<td>{locations}</td>"
            f"<td>{checks}</td>"
            f"<td>{notes}</td>"
            "</tr>"
        )
    body_rows = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>filing-verify report</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem; color: #111; background: #fff; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ccc; padding: 0.4rem 0.6rem; vertical-align: top; }}
    th {{ background: #f4f4f4; text-align: left; }}
    .notice {{ margin: 1rem 0; }}
  </style>
</head>
<body>
  <h1>filing-verify report</h1>
  <p>Document: {escape(report.document)}</p>
  <p class="notice">{escape(report.notice)}</p>
  <p>VERIFIED: {summary['VERIFIED']}; MISMATCH: {summary['MISMATCH']}; UNVERIFIED: {summary['UNVERIFIED']}</p>
  <table>
    <thead>
      <tr>
        <th>id</th>
        <th>status</th>
        <th>claim</th>
        <th>quote</th>
        <th>flags</th>
        <th>locations</th>
        <th>number checks</th>
        <th>notes</th>
      </tr>
    </thead>
    <tbody>
      {body_rows}
    </tbody>
  </table>
</body>
</html>
"""
