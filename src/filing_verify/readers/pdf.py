"""PDF reader using pypdf with 1-indexed page numbers."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from filing_verify.core.models import Document, Page
from filing_verify.readers import InputError


def read_pdf(path: str | Path) -> Document:
    file_path = Path(path)
    try:
        reader = PdfReader(str(file_path))
    except Exception as exc:
        raise InputError(f"Unreadable PDF: {file_path}: {exc}") from exc
    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            raise InputError(f"Encrypted PDF cannot be read: {file_path}") from exc
    pages: list[Page] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            raise InputError(f"Failed to extract PDF page {index}: {exc}") from exc
        pages.append(Page.from_text(number=index, text=text))
    if not pages:
        pages.append(Page.from_text(number=1, text=""))
    return Document(path=str(file_path), format="pdf", pages=pages)
