"""MCP server exposing deterministic document provenance and citation tools."""

from __future__ import annotations

from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - fallback for mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

from docprov_mcp.loader import load_document
from docprov_mcp.verifier import (
    audit_citations as run_audit_citations,
)
from docprov_mcp.verifier import (
    extract_pages as run_extract_pages,
)
from docprov_mcp.verifier import (
    search_document as run_search_document,
)
from docprov_mcp.verifier import (
    verify_citation as run_verify_citation,
)

mcp = MCPServer("docprov-mcp")


@mcp.tool()
def inspect_document(path: str) -> dict[str, Any]:
    """Inspect a PDF, Markdown, or text document's metadata, SHA-256, and page inventory."""
    index = load_document(path)
    return index.to_dict(include_text=False)


@mcp.tool()
def extract_pages(
    path: str,
    start_page: int = 1,
    end_page: int | None = None,
) -> dict[str, Any]:
    """Extract verbatim text and page metadata for a 1-based inclusive page range."""
    index = load_document(path)
    pages = run_extract_pages(index, start_page=start_page, end_page=end_page)
    return {
        "source_path": index.source_path,
        "sha256": index.sha256,
        "total_pages": index.total_pages,
        "pages": [p.to_dict() for p in pages],
    }


@mcp.tool()
def search_document(path: str, query: str, top_k: int = 5) -> dict[str, Any]:
    """Search a document using BM25-inspired ranking and return page-anchored snippets."""
    index = load_document(path)
    matches = run_search_document(index, query=query, top_k=top_k)
    return {
        "source_path": index.source_path,
        "sha256": index.sha256,
        "query": query,
        "total_matches": len(matches),
        "matches": [m.to_dict() for m in matches],
    }


@mcp.tool()
def verify_citation(
    path: str,
    claim: str,
    cited_page: int | None = None,
    min_confidence: float = 0.65,
) -> dict[str, Any]:
    """Verify whether a claim is supported on the cited page or elsewhere in the document."""
    index = load_document(path)
    result = run_verify_citation(
        index,
        claim=claim,
        cited_page=cited_page,
        min_confidence=min_confidence,
    )
    return result.to_dict()


@mcp.tool()
def audit_citations(
    path: str,
    citations: list[dict[str, Any]],
    min_confidence: float = 0.65,
) -> dict[str, Any]:
    """Audit a batch of {'claim': ..., 'cited_page'?: ...} citations against a document."""
    index = load_document(path)
    report = run_audit_citations(index, citations=citations, min_confidence=min_confidence)
    return report.to_dict()


@mcp.prompt()
def grounded_qa_workflow(path: str, question: str) -> str:
    """Guide an AI agent to answer a question strictly from verified document pages."""
    return (
        f"Answer the question using only verifiable evidence from `{path}`.\n\n"
        f"Question: {question}\n\n"
        "Required steps:\n"
        f"1. Call `inspect_document(path={path!r})` to review total pages and SHA-256.\n"
        f"2. Call `search_document(path={path!r}, query=...)` to locate candidate pages.\n"
        f"3. Call `extract_pages(...)` to read the full context around candidate pages.\n"
        "4. Draft your answer with explicit page citations `[p. N]`.\n"
        f"5. Before responding to the user, call `audit_citations(path={path!r}, citations=...)` "
        "and confirm every factual claim and number returns status `verified`."
    )


def main() -> None:
    """Run the docprov-mcp server over stdio transport."""
    mcp.run()


if __name__ == "__main__":
    main()
