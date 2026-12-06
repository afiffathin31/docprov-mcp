"""Tests for PDF, Markdown, and plain text document loading."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from docprov_mcp.loader import load_document


def test_load_pdf_extracts_pages_and_sha256(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    expected_sha = hashlib.sha256(sample_pdf_path.read_bytes()).hexdigest()
    assert index.sha256 == expected_sha
    assert index.file_type == "pdf"
    assert index.total_pages == 3
    assert [p.pdf_page for p in index.pages] == [1, 2, 3]
    assert [p.printed_page for p in index.pages] == ["1", "2", "3"]
    assert "Operating margin improved to 18.4%" in index.pages[1].text
    assert index.pages[1].char_count == len(index.pages[1].text)


def test_load_markdown_with_page_comments(sample_markdown_path: Path) -> None:
    index = load_document(sample_markdown_path)

    assert index.file_type == "markdown"
    assert index.total_pages == 2
    assert index.pages[0].pdf_page == 1
    assert index.pages[0].printed_page == "10"
    assert "Qdrant vector search" in index.pages[0].text
    assert index.pages[1].pdf_page == 2
    assert index.pages[1].printed_page == "11"
    assert "92%" in index.pages[1].text


def test_load_text_splits_on_form_feed(tmp_path: Path) -> None:
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("Alpha section\fBeta section\fGamma section", encoding="utf-8")

    index = load_document(txt_file)
    assert index.file_type == "text"
    assert index.total_pages == 3
    assert index.pages[0].text == "Alpha section"
    assert index.pages[2].text == "Gamma section"


def test_load_markdown_splits_on_horizontal_rules(tmp_path: Path) -> None:
    md_file = tmp_path / "slides.md"
    md_file.write_text(
        "---\ntitle: Deck\n---\nSlide one overview\n\n---\n\nSlide two metrics",
        encoding="utf-8",
    )

    index = load_document(md_file)
    assert index.total_pages == 2
    assert "Slide one overview" in index.pages[0].text
    assert "Slide two metrics" in index.pages[1].text


def test_load_markdown_handles_utf8_bom(tmp_path: Path) -> None:
    md_file = tmp_path / "bom.md"
    md_file.write_bytes(b"\xef\xbb\xbf<!-- page: 1 -->\nRevenue reached USD 120M.")

    index = load_document(md_file)
    assert index.total_pages == 1
    assert index.pages[0].printed_page == "1"
    assert index.pages[0].text == "Revenue reached USD 120M."


def test_load_missing_or_unsupported_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_document(tmp_path / "missing.pdf")

    bad_file = tmp_path / "data.csv"
    bad_file.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported file extension"):
        load_document(bad_file)
