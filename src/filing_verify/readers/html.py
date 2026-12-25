"""HTML reader using the standard library html.parser."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from filing_verify.core.models import Document, Page
from filing_verify.readers.text import split_pages

BLOCK_TAGS = {
    "p",
    "div",
    "section",
    "article",
    "header",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "tr",
    "table",
    "blockquote",
    "pre",
    "br",
    "hr",
}
SKIP_TAGS = {"script", "style", "noscript"}
PAGE_BREAK_CLASSES = {"page-break", "pagebreak", "page"}


class _FilingHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0
        self._row_cell_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        attr_map = {key.lower(): (value or "") for key, value in attrs}
        classes = set(attr_map.get("class", "").lower().split())
        if tag == "hr" or classes & PAGE_BREAK_CLASSES or attr_map.get("data-page-break"):
            self.parts.append("\n<!-- pagebreak -->\n")
            return
        if tag == "tr":
            self._row_cell_count = 0
            self.parts.append("\n")
            return
        if tag in {"td", "th"}:
            if self._row_cell_count > 0:
                self.parts.append(" | ")
            else:
                self.parts.append(" ")
            self._row_cell_count += 1
            return
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in {"td", "th"}:
            self.parts.append(" ")
            return
        if tag == "tr":
            self.parts.append("\n")
            return
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_comment(self, data: str) -> None:
        lowered = data.strip().lower()
        if lowered in {"page", "pagebreak"} or lowered.startswith("page"):
            self.parts.append("\n<!-- pagebreak -->\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        self.parts.append(data)

    def text(self) -> str:
        return "".join(self.parts)


def read_html(path: str | Path) -> Document:
    file_path = Path(path)
    raw = file_path.read_text(encoding="utf-8")
    parser = _FilingHTMLParser()
    parser.feed(raw)
    parser.close()
    extracted = parser.text()
    raw_pages = split_pages(extracted)
    pages = [
        Page.from_text(number=i, text=page_text.strip() + ("\n" if page_text.strip() else ""))
        for i, page_text in enumerate(raw_pages, start=1)
    ]
    return Document(path=str(file_path), format="html", pages=pages)
