"""Document readers for local PDF, HTML, Markdown, and text filings."""

from __future__ import annotations

from pathlib import Path

from filing_verify.core.models import Document


class InputError(Exception):
    """Raised when a filing or claims file cannot be read."""


from filing_verify.readers.html import read_html
from filing_verify.readers.pdf import read_pdf
from filing_verify.readers.text import read_text


def read_document(path: str | Path) -> Document:
    file_path = Path(path)
    if not file_path.exists():
        raise InputError(f"File not found: {file_path}")
    if not file_path.is_file():
        raise InputError(f"Not a file: {file_path}")
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".pdf":
            return read_pdf(file_path)
        if suffix in {".html", ".htm"}:
            return read_html(file_path)
        if suffix in {".md", ".txt"}:
            return read_text(file_path)
    except InputError:
        raise
    except OSError as exc:
        raise InputError(f"Unreadable file: {file_path}: {exc}") from exc
    except Exception as exc:  # reader-specific parse failures become input errors
        raise InputError(f"Failed to read {file_path}: {exc}") from exc
    raise InputError(f"Unsupported file type: {suffix or '<none>'}")
