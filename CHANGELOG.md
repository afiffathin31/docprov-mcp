# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-06

### Added
- Deterministic PDF, Markdown, and plain text document loader with SHA-256 hashing and printed-page detection.
- BM25-inspired `search_document()` with exact character offset snippets.
- `verify_citation()` and `audit_citations()` with `verified`, `page_mismatch`, `partial_match`, and `not_found` verdicts plus strict numeric verification (`missing_numbers`).
- `MCPServer` stdio server (`docprov-mcp`) exposing 5 tools and `grounded_qa_workflow` prompt.
- `docprov` CLI (`inspect`, `extract`, `search`, `verify`, `audit`, `serve`) with exit-code quality gates.
- Companion Agent Skill in `skills/docprov-verification/SKILL.md`.
- Full `pytest` suite and GitHub Actions CI matrix for Python 3.10–3.12.
