"""Data models for document provenance indexing and citation verification."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class PageRecord:
    """Extracted text and page metadata for a single page or section."""

    pdf_page: int
    printed_page: str | None
    text: str
    char_count: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize the page record to a plain dictionary."""
        return asdict(self)


@dataclass
class DocumentIndex:
    """In-memory indexed representation of a loaded source document."""

    source_path: str
    sha256: str
    file_type: str
    total_pages: int
    pages: list[PageRecord]

    def to_dict(self, include_text: bool = False) -> dict[str, Any]:
        """Serialize document metadata (and optionally page texts) to a dictionary."""
        pages_data = [
            p.to_dict()
            if include_text
            else {
                "pdf_page": p.pdf_page,
                "printed_page": p.printed_page,
                "char_count": p.char_count,
            }
            for p in self.pages
        ]
        return {
            "source_path": self.source_path,
            "sha256": self.sha256,
            "file_type": self.file_type,
            "total_pages": self.total_pages,
            "pages": pages_data,
        }


@dataclass
class SearchMatch:
    """Ranked search match inside a source document."""

    pdf_page: int
    printed_page: str | None
    score: float
    snippet: str
    matched_terms: list[str]
    char_start: int
    char_end: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize the search match to a plain dictionary."""
        return asdict(self)


@dataclass
class CitationVerification:
    """Verification verdict for a single claim against a source document."""

    claim: str
    cited_page: int | None
    status: str
    confidence: float
    matched_page: int | None
    printed_page: str | None
    evidence_snippet: str | None
    missing_numbers: list[str]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize the verification result to a plain dictionary."""
        return asdict(self)


@dataclass
class ProvenanceReport:
    """Aggregated audit report across a batch of claims and page citations."""

    source_path: str
    sha256: str
    total_claims: int
    verified_count: int
    page_mismatch_count: int
    partial_count: int
    not_found_count: int
    pass_rate: float
    results: list[CitationVerification]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the provenance report to a plain dictionary."""
        return {
            "source_path": self.source_path,
            "sha256": self.sha256,
            "total_claims": self.total_claims,
            "verified_count": self.verified_count,
            "page_mismatch_count": self.page_mismatch_count,
            "partial_count": self.partial_count,
            "not_found_count": self.not_found_count,
            "pass_rate": self.pass_rate,
            "results": [r.to_dict() for r in self.results],
        }
