"""Shared fixtures and deterministic PDF builder for docprov-mcp tests."""

from __future__ import annotations

from pathlib import Path

import pytest


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_sample_pdf(path: Path, pages: list[list[str]]) -> Path:
    """Create a valid PDF 1.4 document with deterministic text pages and exact xref offsets."""
    n_pages = len(pages)
    font_obj_id = 3 + 2 * n_pages
    total_objs = font_obj_id

    objects: dict[int, bytes] = {}
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"

    kid_refs = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objects[2] = f"<< /Type /Pages /Kids [{kid_refs}] /Count {n_pages} >>".encode("ascii")

    for i, lines in enumerate(pages):
        page_id = 3 + 2 * i
        content_id = 4 + 2 * i
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")

        stream_cmds = ["BT", "/F1 11 Tf", "50 750 Td", "16 TL"]
        for idx, line in enumerate(lines):
            escaped = _pdf_escape(line)
            if idx == 0:
                stream_cmds.append(f"({escaped}) Tj")
            else:
                stream_cmds.append(f"T* ({escaped}) Tj")
        stream_cmds.append("ET")
        stream_bytes = ("\n".join(stream_cmds) + "\n").encode("latin-1", errors="replace")
        objects[content_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream"
        )

    objects[font_obj_id] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

    buffer = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(buffer)
        buffer.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        buffer.extend(objects[obj_id])
        buffer.extend(b"\nendobj\n")

    xref_offset = len(buffer)
    buffer.extend(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    buffer.extend(b"0000000000 65535 f\r\n")
    for obj_id in range(1, total_objs + 1):
        buffer.extend(f"{offsets[obj_id]:010d} 00000 n\r\n".encode("ascii"))

    buffer.extend(
        (
            f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )

    path.write_bytes(bytes(buffer))
    return path


@pytest.fixture()
def sample_pdf_path(tmp_path: Path) -> Path:
    """Create a 3-page sample annual report PDF fixture."""
    pages = [
        [
            "Acme Corp FY2025 Annual Report",
            "Executive Summary and Corporate Overview",
            "Acme Corp expanded cloud infrastructure operations across Southeast Asia.",
            "Page 1",
        ],
        [
            "Financial Performance Highlights",
            "Total revenue grew 14.8% year-over-year to USD 120M in FY2025.",
            "Operating margin improved to 18.4% driven by disciplined cost control.",
            "Page 2",
        ],
        [
            "Capital Expenditure and Outlook",
            "Capital expenditure reached USD 42M for regional data center upgrades.",
            "Management targets 1,250 enterprise customers by end of 2026.",
            "Page 3",
        ],
    ]
    return build_sample_pdf(tmp_path / "sample_report.pdf", pages)


@pytest.fixture()
def sample_markdown_path(tmp_path: Path) -> Path:
    """Create a multi-page Markdown fixture with explicit page markers."""
    content = (
        "<!-- page: 10 -->\n"
        "# Architecture Overview\n\n"
        "The retrieval pipeline combines Qdrant vector search with BM25 lexical scoring.\n\n"
        "<!-- page: 11 -->\n"
        "# Benchmark Results\n\n"
        "Deterministic citation verification reduced numeric errors by 92% across 500 queries.\n"
    )
    md_path = tmp_path / "architecture.md"
    md_path.write_text(content, encoding="utf-8")
    return md_path
