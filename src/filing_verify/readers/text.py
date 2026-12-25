"""Markdown / TXT reader with optional page markers."""

from __future__ import annotations

import re
from pathlib import Path

from filing_verify.core.models import Document, Page

PAGE_SPLIT_RE = re.compile(
    r"(?:\f)|(?:<!--\s*page(?:break)?(?:\s*:\s*\d+)?\s*-->)",
    re.IGNORECASE,
)


def _read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8-sig")


def split_pages(text: str) -> list[str]:
    parts = PAGE_SPLIT_RE.split(text)
    pages = [part.strip("\n") for part in parts]
    if not pages:
        return [""]
    return pages


def read_text(path: str | Path) -> Document:
    file_path = Path(path)
    text = _read_text_file(file_path)
    suffix = file_path.suffix.lower()
    fmt = "md" if suffix == ".md" else "txt"
    raw_pages = split_pages(text)
    pages = [Page.from_text(number=i, text=page_text) for i, page_text in enumerate(raw_pages, start=1)]
    return Document(path=str(file_path), format=fmt, pages=pages)
