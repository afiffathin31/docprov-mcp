"""docprov-mcp: Deterministic citation provenance verification for PDF & Markdown."""

from docprov_mcp.loader import load_document
from docprov_mcp.verifier import (
    audit_citations,
    extract_pages,
    format_report_markdown,
    search_document,
    verify_citation,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "load_document",
    "extract_pages",
    "search_document",
    "verify_citation",
    "audit_citations",
    "format_report_markdown",
]
