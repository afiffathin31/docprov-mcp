# docprov-mcp

**Deterministic PDF & Markdown Citation Provenance Verification MCP Server, CLI, and Agent Skill.**

[![CI](https://github.com/afiffathin31/docprov-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/afiffathin31/docprov-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

`docprov-mcp` gives AI coding agents, RAG pipelines, and evaluation suites an auditable verification layer that checks whether generated claims, numbers, and page citations actually appear in the source PDF or Markdown file—**without relying on another LLM call**.

---

## Why `docprov-mcp`?

RAG systems and LLM assistants frequently hallucinate **wrong page numbers** or **subtle numeric distortions** (e.g., citing `18.4%` when page 12 reports `14.8%`). `docprov-mcp` solves this with fast, deterministic provenance checks:

- **Exact & Lexical Verification:** Combines normalized verbatim substring checks with sentence/window overlap scoring.
- **Strict Numeric Guardrails:** Extracts numbers, percentages, currencies, and years from every claim and flags `missing_numbers` so numeric hallucinations never pass silently.
- **Page Mismatch Detection:** Distinguishes `verified`, `page_mismatch` (points you to the true `matched_page`), `partial_match`, and `not_found`.
- **PDF & Printed Page Awareness:** Captures 1-based `pdf_page` indices alongside `/PageLabels` or header/footer `printed_page` numbers.
- **CI-Ready CLI + Stdio MCP Server + Companion Agent Skill:** Run locally from any MCP client (Qoder, Claude Desktop, Cursor) or enforce `--strict` quality gates in automated tests.

---

## Architecture

```mermaid
flowchart LR
    Doc["PDF / Markdown / Text"] --> Loader["load_document() + SHA-256 + Page Labels"]
    Loader --> Index["DocumentIndex (PageRecord[])"]
    Index --> Search["search_document() (BM25 + Phrase Boost)"]
    Index --> Verify["verify_citation() (Lexical + Numeric Gate)"]
    Verify --> Audit["audit_citations() -> ProvenanceReport"]
    Search --> MCP["MCPServer (docprov-mcp)"]
    Verify --> MCP
    Audit --> MCP
    Audit --> CLI["CLI Quality Gate (docprov)"]
```

---

## Installation

Using [`uv`](https://docs.astral.sh/uv/) (recommended):

```bash
uv tool install docprov-mcp
# or run from source:
uv sync --extra dev
```

Using `pip`:

```bash
pip install docprov-mcp
```

---

## Quick Start (MCP Server)

Add `docprov-mcp` to your MCP client configuration (works with **Qoder**, **Claude Desktop**, **Cursor**, or any stdio MCP host).

### Using `uvx`

```json
{
  "mcpServers": {
    "docprov": {
      "command": "uvx",
      "args": ["docprov-mcp"]
    }
  }
}
```

### Running from a local clone

```json
{
  "mcpServers": {
    "docprov": {
      "command": "uv",
      "args": ["--directory", "/path/to/docprov-mcp", "run", "docprov-mcp"]
    }
  }
}
```

### Exposed MCP Tools & Prompts

| Type | Name | Purpose |
|---|---|---|
| Tool | `inspect_document` | Inspect file type, SHA-256 fingerprint, total pages, and printed page labels |
| Tool | `extract_pages` | Extract verbatim text for a 1-based inclusive page range |
| Tool | `search_document` | BM25-inspired ranking with page-anchored snippets and character offsets |
| Tool | `verify_citation` | Verify a claim (and optional `cited_page`), catching mismatches and missing numbers |
| Tool | `audit_citations` | Batch-audit a list of citations and compute overall `pass_rate` |
| Prompt | `grounded_qa_workflow` | Structured agent workflow enforcing verification before final answers |

---

## CLI Usage & CI Quality Gates

### Inspect a document
```bash
docprov inspect ./annual_report.pdf --json
```

### Search for evidence
```bash
docprov search ./annual_report.pdf "operating margin" --top-k 3
```

### Extract specific pages
```bash
docprov extract ./annual_report.pdf --pages 12-13
```

### Verify a single claim (exit code `0` if verified, `2` otherwise)
```bash
docprov verify ./annual_report.pdf \
  --claim "Operating margin improved to 18.4% in FY2025." \
  --page 12 \
  --json
```

### Batch audit citations in CI
Given `claims.json`:
```json
[
  {"claim": "Operating margin improved to 18.4% in FY2025.", "cited_page": 12},
  {"claim": "Total capital expenditure reached USD 42M.", "cited_page": 14}
]
```

Run:
```bash
docprov audit ./annual_report.pdf --citations ./claims.json --format markdown --strict
```

---

## Companion Agent Skill

This repository also ships a portable Agent Skill at [`skills/docprov-verification/SKILL.md`](skills/docprov-verification/SKILL.md) that instructs AI coding and research agents to run `inspect_document` -> `search_document` -> `extract_pages` -> `audit_citations` before answering questions from documents.

---

## Development

```bash
git clone https://github.com/afiffathin31/docprov-mcp.git
cd docprov-mcp
uv sync --extra dev
uv run ruff check src tests
uv run pytest -v
uv build
```

---

## Roadmap

- **v0.1.0 (Current):** Deterministic PDF/Markdown/Text loader, SHA-256 provenance, BM25 search, numeric & page-mismatch verification, stdio MCP server, CLI quality gates, Agent Skill.
- **v0.2.0 (Planned):** Table cell coordinate verification, optional OCR/Docling JSON adapter, SARIF/JUnit audit export for CI pipelines, and PyPI Trusted Publishing.

---

## License

MIT License — see [LICENSE](LICENSE).
