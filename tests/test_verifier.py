"""Tests for search, citation verification, numeric guardrails, and auditing."""

from __future__ import annotations

from pathlib import Path

import pytest

from docprov_mcp.loader import load_document
from docprov_mcp.verifier import (
    audit_citations,
    extract_pages,
    format_report_markdown,
    search_document,
    verify_citation,
)


def test_extract_pages_range_and_bounds(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)
    pages = extract_pages(index, start_page=2, end_page=3)
    assert [p.pdf_page for p in pages] == [2, 3]

    with pytest.raises(ValueError, match="out of bounds"):
        extract_pages(index, start_page=0)
    with pytest.raises(ValueError, match="out of bounds"):
        extract_pages(index, start_page=2, end_page=9)


def test_search_document_ranking_and_offsets(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)
    matches = search_document(index, "Operating margin 18.4%", top_k=2)

    assert len(matches) >= 1
    top = matches[0]
    assert top.pdf_page == 2
    assert "operating" in top.matched_terms
    assert "margin" in top.matched_terms
    assert index.pages[top.pdf_page - 1].text[top.char_start : top.char_end] == top.snippet


def test_verify_citation_exact_and_paraphrased(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    exact = verify_citation(
        index,
        claim="Operating margin improved to 18.4% driven by disciplined cost control.",
        cited_page=2,
    )
    assert exact.status == "verified"
    assert exact.confidence == 1.0
    assert exact.matched_page == 2
    assert exact.missing_numbers == []

    paraphrased = verify_citation(
        index,
        claim="Total revenue in FY2025 grew 14.8% year-over-year reaching USD 120M.",
        cited_page=2,
    )
    assert paraphrased.status == "verified"
    assert paraphrased.confidence >= 0.65
    assert paraphrased.matched_page == 2
    assert paraphrased.missing_numbers == []


def test_verify_citation_detects_page_mismatch(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    mismatch = verify_citation(
        index,
        claim="Capital expenditure reached USD 42M for regional data center upgrades.",
        cited_page=1,
    )
    assert mismatch.status == "page_mismatch"
    assert mismatch.cited_page == 1
    assert mismatch.matched_page == 3
    assert mismatch.printed_page == "3"
    assert mismatch.confidence >= 0.65


def test_verify_citation_catches_numeric_hallucination(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    hallucinated_num = verify_citation(
        index,
        claim="Operating margin improved to 24.9% driven by disciplined cost control.",
        cited_page=2,
    )
    assert hallucinated_num.status == "partial_match"
    assert hallucinated_num.confidence < 0.65
    assert "24.9%" in hallucinated_num.missing_numbers


def test_verify_citation_not_found(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    missing = verify_citation(
        index,
        claim="Quantum teleportation widgets shipped to orbital warehouses.",
        cited_page=1,
    )
    assert missing.status == "not_found"
    assert missing.matched_page is None
    assert missing.evidence_snippet is None


def test_verify_citation_thousands_comma_equivalence(sample_pdf_path: Path) -> None:
    index = load_document(sample_pdf_path)

    res = verify_citation(
        index,
        claim="Management targets 1250 enterprise customers by end of 2026.",
        cited_page=3,
    )
    assert res.status == "verified"
    assert res.missing_numbers == []


def test_audit_citations_and_markdown_report(sample_markdown_path: Path) -> None:
    index = load_document(sample_markdown_path)
    report = audit_citations(
        index,
        citations=[
            {
                "claim": (
                    "The retrieval pipeline combines Qdrant vector search "
                    "with BM25 lexical scoring."
                ),
                "cited_page": 1,
            },
            {
                "claim": (
                    "Deterministic citation verification reduced numeric "
                    "errors by 92% across 500 queries."
                ),
                "cited_page": 1,
            },
            {
                "claim": "Unrelated orbital rocket launch schedule.",
                "cited_page": 2,
            },
        ],
    )

    assert report.total_claims == 3
    assert report.verified_count == 1
    assert report.page_mismatch_count == 1
    assert report.not_found_count == 1
    assert report.pass_rate == pytest.approx(0.3333, abs=1e-4)

    md = format_report_markdown(report)
    assert "# Citation Provenance Audit Report" in md
    assert "`verified`" in md
    assert "`page_mismatch`" in md
    assert "`not_found`" in md
