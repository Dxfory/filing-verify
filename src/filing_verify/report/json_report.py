"""Deterministic JSON report output."""

from __future__ import annotations

import json

from filing_verify.core.models import Report


def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
