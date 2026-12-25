from pathlib import Path

import pytest

from filing_verify.readers import InputError, read_document
from filing_verify.readers.html import read_html
from filing_verify.readers.pdf import read_pdf
from filing_verify.readers.text import read_text


def _write_minimal_pdf(path: Path, pages: list[str]) -> None:
    """Write a tiny multi-page PDF with Helvetica text, one string per page."""
    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    add(b"<< /Type /Catalog /Pages 2 0 R >>")
    # Pages object is filled after page objects exist.
    pages_id = add(b"<< /Type /Pages /Kids [] /Count 0 >>")
    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kid_ids: list[int] = []
    for text in pages:
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1", errors="replace")
        content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_id = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode("ascii")
        )
        kid_ids.append(page_id)
    kids = " ".join(f"{kid} 0 R" for kid in kid_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(kid_ids)} >>".encode("ascii")
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(bytes(out))


def test_markdown_reader_uses_page_one_and_paragraph_offsets(tmp_path: Path):
    path = tmp_path / "filing.md"
    path.write_text("Title line\n\nSecond paragraph with 82,378.\n", encoding="utf-8")
    doc = read_text(path)
    assert doc.format == "md"
    assert len(doc.pages) == 1
    assert doc.pages[0].number == 1
    assert doc.pages[0].paragraphs[0].index == 1
    assert doc.pages[0].paragraphs[1].index == 2
    assert "82,378" in doc.pages[0].text


def test_markdown_explicit_page_markers(tmp_path: Path):
    path = tmp_path / "paged.md"
    path.write_text(
        "Page one quote AAA.\n<!-- page -->\nPage two quote BBB.\n",
        encoding="utf-8",
    )
    doc = read_document(path)
    assert [page.number for page in doc.pages] == [1, 2]
    assert "AAA" in doc.pages[0].text
    assert "BBB" in doc.pages[1].text


def test_txt_reader_line_offsets(tmp_path: Path):
    path = tmp_path / "notes.txt"
    path.write_text("first line\nsecond line\n", encoding="utf-8")
    doc = read_text(path)
    assert doc.format == "txt"
    assert doc.pages[0].number == 1
    assert doc.pages[0].lines[0].index == 1
    assert doc.pages[0].lines[1].index == 2
    assert doc.pages[0].lines[1].char_start > doc.pages[0].lines[0].char_start


def test_html_reader_preserves_paragraphs_and_escapes_are_not_required_on_read(tmp_path: Path):
    path = tmp_path / "filing.html"
    path.write_text(
        """<!DOCTYPE html>
<html><body>
<h1>Meridian Harbor</h1>
<p>Greater China net sales were 82,378.</p>
<p>Tablets change is — %.</p>
</body></html>
""",
        encoding="utf-8",
    )
    doc = read_html(path)
    assert doc.pages[0].number == 1
    joined = doc.pages[0].text
    assert "Greater China net sales were 82,378." in joined
    assert "—" in joined or "-" in joined
    assert len(doc.pages[0].paragraphs) >= 2


def test_html_page_markers(tmp_path: Path):
    path = tmp_path / "paged.html"
    path.write_text(
        "<html><body><p>Alpha page</p><!-- pagebreak --><p>Beta page</p></body></html>",
        encoding="utf-8",
    )
    doc = read_html(path)
    assert len(doc.pages) == 2
    assert "Alpha" in doc.pages[0].text
    assert "Beta" in doc.pages[1].text


def test_pdf_reader_one_indexed_pages(tmp_path: Path):
    path = tmp_path / "filing.pdf"
    _write_minimal_pdf(path, ["Greater China 82378", "Wearables dash"])
    doc = read_pdf(path)
    assert [page.number for page in doc.pages] == [1, 2]
    assert "Greater China" in doc.pages[0].text
    assert "Wearables" in doc.pages[1].text


def test_read_document_dispatches_supported_suffixes(tmp_path: Path):
    md = tmp_path / "a.md"
    md.write_text("hello md", encoding="utf-8")
    html = tmp_path / "a.htm"
    html.write_text("<p>hello html</p>", encoding="utf-8")
    pdf = tmp_path / "a.pdf"
    _write_minimal_pdf(pdf, ["hello pdf"])
    txt = tmp_path / "a.txt"
    txt.write_text("hello txt", encoding="utf-8")
    assert read_document(md).format == "md"
    assert read_document(html).format == "html"
    assert read_document(pdf).format == "pdf"
    assert read_document(txt).format == "txt"


def test_missing_unreadable_and_unsupported_files_raise_input_error(tmp_path: Path):
    missing = tmp_path / "nope.md"
    with pytest.raises(InputError):
        read_document(missing)
    unsupported = tmp_path / "notes.docx"
    unsupported.write_text("not a supported filing", encoding="utf-8")
    with pytest.raises(InputError):
        read_document(unsupported)
