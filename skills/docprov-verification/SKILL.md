---
name: docprov-verification
description: Verify PDF and Markdown claims, numbers, and page citations against source documents using docprov-mcp before delivering grounded answers.
---

# Document Provenance Verification Skill

Use this skill whenever an AI agent answers questions from PDF reports, technical specifications, contracts, or multi-page Markdown documents and must guarantee that **every claim, number, and page citation is verified**.

## Workflow

1. **Inspect the source document**
   - Call `inspect_document(path)` to confirm total pages, printed page labels, and document SHA-256 fingerprint.
2. **Locate candidate pages**
   - Call `search_document(path, query, top_k=5)` to rank relevant pages with BM25-inspired term and phrase matching.
3. **Read verbatim evidence**
   - Call `extract_pages(path, start_page, end_page)` to inspect surrounding context before drafting conclusions.
4. **Verify before responding**
   - For single claims, call `verify_citation(path, claim, cited_page)`.
   - For multi-claim answers, call `audit_citations(path, citations=[{"claim": ..., "cited_page": ...}])`.
5. **Resolve failures deterministically**
   - `page_mismatch`: Update your citation to the returned `matched_page` after re-reading that page.
   - `partial_match`: Check `missing_numbers` — never ship unverified percentages, years, currencies, or quantities.
   - `not_found`: Remove the unsupported claim or state explicitly that the source document does not cover it.

## CLI Quality Gate

Run deterministic verification inside CI pipelines or local evaluation scripts:

```bash
docprov verify ./annual_report.pdf --claim "Operating margin reached 18.4% in FY2025" --page 12
docprov audit ./annual_report.pdf --citations ./claims.json --format markdown --strict
```
