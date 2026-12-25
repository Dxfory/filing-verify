"""Typed schemas for documents, claims, locations, and reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Status = Literal["VERIFIED", "MISMATCH", "UNVERIFIED"]

REPORT_NOTICE = (
    "Three states reflect citation and numeric matching only — they do not "
    "establish that a conclusion is true and do not constitute financial "
    "assurance or investment advice."
)

CITATION_ONLY_NOTE = "Citation check only; no semantic judgment performed."
NO_SEMANTIC_NOTE = "No semantic judgment performed / 未做含义判断"


@dataclass
class Line:
    index: int
    text: str
    char_start: int
    char_end: int


@dataclass
class Paragraph:
    index: int
    text: str
    char_start: int
    char_end: int
    line: int


@dataclass
class Page:
    number: int
    text: str
    paragraphs: list[Paragraph] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)

    @classmethod
    def from_text(cls, number: int, text: str) -> Page:
        lines: list[Line] = []
        offset = 0
        raw_lines = text.splitlines(keepends=True)
        if not raw_lines and text == "":
            raw_lines = []
        elif not raw_lines:
            raw_lines = [text]
        for idx, raw in enumerate(raw_lines, start=1):
            line_text = raw.rstrip("\r\n")
            start = offset
            end = offset + len(line_text)
            lines.append(Line(index=idx, text=line_text, char_start=start, char_end=end))
            offset += len(raw)
        if text and not text.endswith(("\n", "\r")) and not lines:
            lines.append(Line(index=1, text=text, char_start=0, char_end=len(text)))

        paragraphs: list[Paragraph] = []
        para_index = 0
        buf: list[Line] = []

        def flush() -> None:
            nonlocal para_index, buf
            if not buf:
                return
            para_index += 1
            start = buf[0].char_start
            end = buf[-1].char_end
            paragraphs.append(
                Paragraph(
                    index=para_index,
                    text=text[start:end],
                    char_start=start,
                    char_end=end,
                    line=buf[0].index,
                )
            )
            buf = []

        for line in lines:
            if line.text.strip() == "":
                flush()
            else:
                buf.append(line)
        flush()
        if not paragraphs and text.strip():
            paragraphs.append(
                Paragraph(index=1, text=text, char_start=0, char_end=len(text), line=1)
            )
        return cls(number=number, text=text, paragraphs=paragraphs, lines=lines)

    def paragraph_at(self, char_start: int) -> int | None:
        for para in self.paragraphs:
            if para.char_start <= char_start < para.char_end or (
                char_start == para.char_end and para.char_end == len(self.text)
            ):
                return para.index
        if self.paragraphs and char_start >= self.paragraphs[-1].char_start:
            return self.paragraphs[-1].index
        return self.paragraphs[0].index if self.paragraphs else None

    def line_at(self, char_start: int) -> int | None:
        for line in self.lines:
            if line.char_start <= char_start <= max(line.char_end, line.char_start):
                return line.index
        return self.lines[0].index if self.lines else None


@dataclass
class Document:
    path: str
    format: str
    pages: list[Page]


@dataclass
class Location:
    page: int
    paragraph: int | None
    line: int | None
    char_start: int
    char_end: int
    excerpt: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Claim:
    id: str
    claim: str
    quote: str | None = None
    expected_numbers: list[str] | None = None
    yoy_check: dict[str, Any] | None = None
    require_positive_lines: list[str] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Claim:
        if "id" not in data or "claim" not in data:
            raise ValueError("Each claim must include 'id' and 'claim'")
        expected = data.get("expected_numbers")
        if expected is not None:
            expected = [str(item) for item in expected]
        require_lines = data.get("require_positive_lines")
        if require_lines is not None:
            require_lines = [str(item) for item in require_lines]
        quote = data.get("quote")
        if quote is not None:
            quote = str(quote)
        return cls(
            id=str(data["id"]),
            claim=str(data["claim"]),
            quote=quote,
            expected_numbers=expected,
            yoy_check=data.get("yoy_check"),
            require_positive_lines=require_lines,
        )


@dataclass
class ParsedNumber:
    raw: str
    value: float
    base_value: float
    is_percent: bool
    is_bps: bool
    decimal_places: int
    unit: str | None
    currency: str | None
    start: int
    end: int


@dataclass
class NumberCheck:
    kind: str
    matched: bool
    formula: str
    detail: str
    rounded_value: float | None = None
    reported: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClaimResult:
    id: str
    status: Status
    claim: str
    quote: str | None
    flags: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    locations: list[Location] = field(default_factory=list)
    number_checks: list[NumberCheck] = field(default_factory=list)
    fuzzy_hint: Location | None = None
    fuzzy_score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "id": self.id,
            "status": self.status,
            "claim": self.claim,
            "quote": self.quote,
            "flags": list(self.flags),
            "notes": list(self.notes),
            "locations": [loc.to_dict() for loc in self.locations],
            "number_checks": [check.to_dict() for check in self.number_checks],
            "fuzzy_hint": self.fuzzy_hint.to_dict() if self.fuzzy_hint else None,
            "fuzzy_score": self.fuzzy_score,
        }
        return payload


@dataclass
class Report:
    document: str
    results: list[ClaimResult]
    notice: str = REPORT_NOTICE

    def summary(self) -> dict[str, int]:
        counts = {"VERIFIED": 0, "MISMATCH": 0, "UNVERIFIED": 0}
        for result in self.results:
            counts[result.status] += 1
        return counts

    def exit_code(self) -> int:
        statuses = [result.status for result in self.results]
        if any(status == "MISMATCH" for status in statuses):
            return 1
        if any(status == "UNVERIFIED" for status in statuses):
            return 2
        if statuses and all(status == "VERIFIED" for status in statuses):
            return 0
        return 2

    def to_dict(self) -> dict[str, Any]:
        return {
            "document": self.document,
            "notice": self.notice,
            "results": [result.to_dict() for result in self.results],
            "summary": self.summary(),
        }
