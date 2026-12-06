"""Command-line interface for docprov-mcp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from docprov_mcp import __version__
from docprov_mcp.loader import load_document
from docprov_mcp.verifier import (
    audit_citations,
    extract_pages,
    format_report_markdown,
    search_document,
    verify_citation,
)


def _parse_page_range(raw: str) -> tuple[int, int]:
    text = raw.strip()
    if "-" in text:
        parts = text.split("-", 1)
        start = int(parts[0].strip())
        end = int(parts[1].strip())
        return start, end
    page = int(text)
    return page, page


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docprov",
        description="Deterministic PDF & Markdown citation provenance verification CLI.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # inspect
    p_inspect = subparsers.add_parser("inspect", help="Inspect document metadata and pages.")
    p_inspect.add_argument("path", help="Path to PDF, Markdown, or text file.")
    p_inspect.add_argument("--json", action="store_true", help="Output JSON.")

    # extract
    p_extract = subparsers.add_parser("extract", help="Extract text for page or page range.")
    p_extract.add_argument("path", help="Path to document.")
    p_extract.add_argument(
        "--pages",
        required=True,
        help="1-based page number or inclusive range (e.g., 3 or 2-5).",
    )
    p_extract.add_argument("--json", action="store_true", help="Output JSON.")

    # search
    p_search = subparsers.add_parser("search", help="Search document for matching pages.")
    p_search.add_argument("path", help="Path to document.")
    p_search.add_argument("query", help="Search query string.")
    p_search.add_argument("--top-k", type=int, default=5, help="Maximum matches to return.")
    p_search.add_argument("--json", action="store_true", help="Output JSON.")

    # verify
    p_verify = subparsers.add_parser("verify", help="Verify a single claim and optional page.")
    p_verify.add_argument("path", help="Path to document.")
    p_verify.add_argument("--claim", required=True, help="Claim text to verify.")
    p_verify.add_argument("--page", type=int, default=None, help="Cited 1-based page number.")
    p_verify.add_argument(
        "--min-confidence",
        type=float,
        default=0.65,
        help="Minimum confidence threshold (default: 0.65).",
    )
    p_verify.add_argument("--json", action="store_true", help="Output JSON.")

    # audit
    p_audit = subparsers.add_parser("audit", help="Audit a JSON file of citations.")
    p_audit.add_argument("path", help="Path to document.")
    p_audit.add_argument(
        "--citations",
        required=True,
        help="Path to JSON file containing a list of {'claim', 'cited_page'} items.",
    )
    p_audit.add_argument(
        "--min-confidence",
        type=float,
        default=0.65,
        help="Minimum confidence threshold (default: 0.65).",
    )
    p_audit.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown).",
    )
    p_audit.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if any citation is not verified.",
    )

    # serve
    subparsers.add_parser("serve", help="Run the docprov-mcp stdio MCP server.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the `docprov` CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        from docprov_mcp.server import main as serve_main

        serve_main()
        return 0

    try:
        if args.command == "inspect":
            index = load_document(args.path)
            if args.json:
                _print_json(index.to_dict(include_text=False))
            else:
                print(f"File: {index.source_path}")
                print(f"Type: {index.file_type} | Pages: {index.total_pages}")
                print(f"SHA-256: {index.sha256}")
                for p in index.pages:
                    printed = f" (printed={p.printed_page})" if p.printed_page else ""
                    print(f"  - Page {p.pdf_page}{printed}: {p.char_count} chars")
            return 0

        if args.command == "extract":
            index = load_document(args.path)
            start_page, end_page = _parse_page_range(args.pages)
            pages = extract_pages(index, start_page=start_page, end_page=end_page)
            if args.json:
                _print_json(
                    {
                        "source_path": index.source_path,
                        "sha256": index.sha256,
                        "pages": [p.to_dict() for p in pages],
                    }
                )
            else:
                for p in pages:
                    printed = f" (printed={p.printed_page})" if p.printed_page else ""
                    print(f"=== Page {p.pdf_page}{printed} ===")
                    print(p.text)
                    print()
            return 0

        if args.command == "search":
            index = load_document(args.path)
            matches = search_document(index, query=args.query, top_k=args.top_k)
            if args.json:
                _print_json(
                    {
                        "source_path": index.source_path,
                        "query": args.query,
                        "matches": [m.to_dict() for m in matches],
                    }
                )
            else:
                if not matches:
                    print("No matches found.")
                for m in matches:
                    printed = f" (printed={m.printed_page})" if m.printed_page else ""
                    print(
                        f"[Page {m.pdf_page}{printed}] score={m.score:.4f} terms={m.matched_terms}"
                    )
                    print(f"  {m.snippet}")
            return 0

        if args.command == "verify":
            index = load_document(args.path)
            res = verify_citation(
                index,
                claim=args.claim,
                cited_page=args.page,
                min_confidence=args.min_confidence,
            )
            if args.json:
                _print_json(res.to_dict())
            else:
                print(f"Status: {res.status} (confidence={res.confidence:.2f})")
                print(f"Reason: {res.reason}")
                if res.matched_page is not None:
                    print(f"Matched Page: {res.matched_page}")
                if res.missing_numbers:
                    print(f"Missing Numbers: {', '.join(res.missing_numbers)}")
                if res.evidence_snippet:
                    print(f"Evidence: {res.evidence_snippet}")
            return 0 if res.status == "verified" else 2

        if args.command == "audit":
            index = load_document(args.path)
            citations_path = Path(args.citations)
            raw_data = json.loads(citations_path.read_text(encoding="utf-8"))
            if isinstance(raw_data, dict) and "citations" in raw_data:
                citations_list = raw_data["citations"]
            elif isinstance(raw_data, list):
                citations_list = raw_data
            else:
                raise ValueError(
                    "Citations JSON must be a list or an object containing a 'citations' list."
                )
            report = audit_citations(
                index,
                citations=citations_list,
                min_confidence=args.min_confidence,
            )
            if args.format == "json":
                _print_json(report.to_dict())
            else:
                print(format_report_markdown(report))
            if args.strict and report.verified_count < report.total_claims:
                return 2
            return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
