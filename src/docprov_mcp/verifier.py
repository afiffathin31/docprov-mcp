"""Deterministic search, citation verification, and batch provenance auditing."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

from docprov_mcp.models import (
    CitationVerification,
    DocumentIndex,
    PageRecord,
    ProvenanceReport,
    SearchMatch,
)

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "were",
    "will",
    "with",
    "yang",
    "dan",
    "di",
    "ke",
    "dari",
    "pada",
    "untuk",
    "dengan",
    "adalah",
    "atau",
    "ini",
    "itu",
}

_NUMBER_RE = re.compile(
    r"(?i)(?<![a-z0-9])(?:(?:usd|idr|eur|gbp|rp|[$€£¥])\s*)?"
    r"\d+(?:[.,]\d+)*(?:\s*(?:%|percent|million|billion|trillion|thousand|[kmbt]\b))?"
)
_THOUSANDS_COMMA_RE = re.compile(r"^([^\d]*\d{1,3}(?:,\d{3})+)(.*)$")
_WORD_RE = re.compile(r"[a-z0-9]+")


def _normalize_text(text: str) -> str:
    nfkc = unicodedata.normalize("NFKC", text)
    lowered = nfkc.lower()
    return re.sub(r"\s+", " ", lowered).strip()


def _tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    norm = _normalize_text(text)
    tokens = _WORD_RE.findall(norm)
    if not remove_stopwords:
        return tokens
    filtered = [t for t in tokens if t not in _STOPWORDS and (len(t) > 1 or t.isdigit())]
    return filtered or tokens


def _canonicalize_number(raw: str) -> tuple[str, str]:
    s = unicodedata.normalize("NFKC", raw).lower().strip()
    s = re.sub(r"\s+", "", s)
    s = s.replace("percent", "%")
    s = s.replace("trillion", "t").replace("billion", "b").replace("million", "m")
    s = s.replace("thousand", "k")
    m = _THOUSANDS_COMMA_RE.match(s)
    alt = s
    if m:
        alt = m.group(1).replace(",", "") + m.group(2)
    return s, alt


def _extract_numbers(text: str) -> list[str]:
    """Extract numeric tokens (numbers, percentages, currencies, years) preserving order."""
    nfkc = unicodedata.normalize("NFKC", text)
    found: list[str] = []
    seen: set[str] = set()
    for match in _NUMBER_RE.finditer(nfkc):
        raw = match.group(0).strip()
        if not raw:
            continue
        canon, _ = _canonicalize_number(raw)
        if canon not in seen:
            seen.add(canon)
            found.append(raw)
    return found


def _find_missing_numbers(claim: str, target_text: str) -> list[str]:
    claim_nums = _extract_numbers(claim)
    if not claim_nums:
        return []
    target_forms: set[str] = set()
    for raw in _extract_numbers(target_text):
        c1, c2 = _canonicalize_number(raw)
        target_forms.add(c1)
        target_forms.add(c2)

    missing: list[str] = []
    for raw in claim_nums:
        c1, c2 = _canonicalize_number(raw)
        if c1 not in target_forms and c2 not in target_forms:
            missing.append(raw)
    return missing


def extract_pages(
    index: DocumentIndex,
    start_page: int = 1,
    end_page: int | None = None,
) -> list[PageRecord]:
    """Return 1-based inclusive slice of PageRecord entries from a DocumentIndex."""
    if index.total_pages == 0:
        raise ValueError("Document contains zero pages")
    if start_page < 1 or start_page > index.total_pages:
        raise ValueError(
            f"start_page ({start_page}) out of bounds (1..{index.total_pages})"
        )
    effective_end = index.total_pages if end_page is None else end_page
    if effective_end < start_page or effective_end > index.total_pages:
        raise ValueError(
            f"end_page ({effective_end}) out of bounds ({start_page}..{index.total_pages})"
        )
    return index.pages[start_page - 1 : effective_end]


def _extract_snippet(
    text: str, terms: list[str], phrase: str | None = None, width: int = 240
) -> tuple[str, int, int]:
    if not text:
        return "", 0, 0

    if phrase:
        escaped_words = [re.escape(w) for w in phrase.strip().split() if w]
        if escaped_words:
            phrase_re = re.compile(r"\s+".join(escaped_words), re.IGNORECASE)
            match = phrase_re.search(text)
            if match:
                start = max(0, match.start() - 50)
                end = min(len(text), max(match.end() + 80, start + width))
                return _trim_snippet_bounds(text, start, end)

    positions: list[tuple[int, str]] = []
    for term in terms:
        for m in re.finditer(rf"\b{re.escape(term)}\w*", text, re.IGNORECASE):
            positions.append((m.start(), term))

    if not positions:
        end = min(len(text), width)
        return _trim_snippet_bounds(text, 0, end)

    positions.sort(key=lambda item: item[0])
    best_pos = positions[0][0]
    best_unique = -1
    for i, (pos, _) in enumerate(positions):
        window_terms: set[str] = set()
        for j in range(i, len(positions)):
            if positions[j][0] - pos > width:
                break
            window_terms.add(positions[j][1])
        if len(window_terms) > best_unique:
            best_unique = len(window_terms)
            best_pos = pos

    start = max(0, best_pos - 40)
    end = min(len(text), start + width)
    return _trim_snippet_bounds(text, start, end)


def _trim_snippet_bounds(text: str, start: int, end: int) -> tuple[str, int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return text[start:end], start, end


def search_document(
    index: DocumentIndex,
    query: str,
    top_k: int = 5,
) -> list[SearchMatch]:
    """Rank document pages against a query using BM25-inspired TF-IDF + phrase matching."""
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    query_terms = list(dict.fromkeys(_tokenize(query)))
    if not query_terms or not index.pages:
        return []

    norm_query = _normalize_text(query)
    page_tokens_list = [_tokenize(page.text) for page in index.pages]
    n_docs = len(index.pages)
    avg_dl = sum(len(toks) for toks in page_tokens_list) / max(n_docs, 1)

    doc_freq: dict[str, int] = {
        term: sum(1 for toks in page_tokens_list if term in toks) for term in query_terms
    }

    matches: list[SearchMatch] = []
    k1 = 1.5
    b = 0.75

    for page, toks in zip(index.pages, page_tokens_list, strict=True):
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        matched: list[str] = []

        for term in query_terms:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            matched.append(term)
            idf = math.log((n_docs + 1.0) / (doc_freq[term] + 0.5)) + 1.0
            denom = freq + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
            score += idf * ((freq * (k1 + 1.0)) / max(denom, 1e-9))

        if not matched:
            continue

        norm_page = _normalize_text(page.text)
        phrase_hit = len(norm_query) >= 4 and norm_query in norm_page
        if phrase_hit:
            score *= 1.35
            score += 1.0

        coverage = len(matched) / len(query_terms)
        score *= 0.6 + 0.4 * coverage

        snippet, char_start, char_end = _extract_snippet(
            page.text, matched, phrase=query if phrase_hit else None
        )
        matches.append(
            SearchMatch(
                pdf_page=page.pdf_page,
                printed_page=page.printed_page,
                score=round(score, 4),
                snippet=snippet,
                matched_terms=matched,
                char_start=char_start,
                char_end=char_end,
            )
        )

    matches.sort(key=lambda m: (-m.score, m.pdf_page))
    return matches[:top_k]


def _split_candidate_windows(text: str) -> list[str]:
    if not text.strip():
        return []
    raw_segments = [
        seg.strip()
        for seg in re.split(r"(?<=[.!?])\s+|\n{1,}", text)
        if seg.strip()
    ]
    if not raw_segments:
        return [text.strip()]
    windows = list(raw_segments)
    for i in range(len(raw_segments) - 1):
        windows.append(f"{raw_segments[i]} {raw_segments[i + 1]}")
    windows.append(text.strip())
    return windows


def _score_claim_on_page(
    claim: str,
    page: PageRecord,
) -> tuple[float, float, list[str], str]:
    """Return (confidence, raw_lexical, missing_numbers, evidence_snippet)."""
    norm_claim = _normalize_text(claim).rstrip(".,;:")
    norm_page = _normalize_text(page.text)

    if norm_claim and norm_claim in norm_page:
        snippet, _, _ = _extract_snippet(page.text, _tokenize(claim), phrase=claim)
        return 1.0, 1.0, [], snippet

    claim_tokens = _tokenize(claim)
    if not claim_tokens:
        return 0.0, 0.0, [], ""

    claim_token_set = list(dict.fromkeys(claim_tokens))
    claim_bigrams = {
        (claim_tokens[i], claim_tokens[i + 1]) for i in range(len(claim_tokens) - 1)
    }

    best_raw_score = 0.0
    best_window = ""
    windows = _split_candidate_windows(page.text)

    for window in windows:
        win_tokens = _tokenize(window)
        if not win_tokens:
            continue
        win_set = set(win_tokens)
        matched_count = sum(1 for tok in claim_token_set if tok in win_set)
        recall = matched_count / len(claim_token_set)

        bigram_bonus = 0.0
        if claim_bigrams and len(win_tokens) > 1:
            win_bigrams = {(win_tokens[i], win_tokens[i + 1]) for i in range(len(win_tokens) - 1)}
            bigram_bonus = 0.1 * (len(claim_bigrams & win_bigrams) / len(claim_bigrams))

        # Slight length penalty when matching only across the entire multi-sentence page
        is_full_page = window == page.text.strip() and len(windows) > 1
        raw_score = min(0.95, recall * 0.9 + bigram_bonus)
        if is_full_page:
            raw_score *= 0.92

        if raw_score > best_raw_score:
            best_raw_score = raw_score
            best_window = window

    if not best_window:
        return 0.0, 0.0, [], ""

    missing_numbers = _find_missing_numbers(claim, best_window)
    confidence = best_raw_score
    if missing_numbers:
        confidence = min(confidence, 0.59)

    matched_terms = [t for t in claim_token_set if t in set(_tokenize(best_window))]
    if len(best_window) <= 280:
        snippet = best_window
    else:
        snippet, _, _ = _extract_snippet(best_window, matched_terms)

    return round(confidence, 4), round(best_raw_score, 4), missing_numbers, snippet


def verify_citation(
    index: DocumentIndex,
    claim: str,
    cited_page: int | None = None,
    min_confidence: float = 0.65,
) -> CitationVerification:
    """Verify whether a claim is grounded on the cited page (or anywhere in the document)."""
    if not claim or not claim.strip():
        raise ValueError("claim must not be empty")
    if not 0.0 < min_confidence <= 1.0:
        raise ValueError("min_confidence must be in (0.0, 1.0]")

    if not index.pages:
        return CitationVerification(
            claim=claim,
            cited_page=cited_page,
            status="not_found",
            confidence=0.0,
            matched_page=None,
            printed_page=None,
            evidence_snippet=None,
            missing_numbers=_extract_numbers(claim),
            reason="Document has no pages to verify against.",
        )

    evals: list[tuple[PageRecord, float, float, list[str], str]] = []
    for page in index.pages:
        conf, raw_lex, missing_nums, snippet = _score_claim_on_page(claim, page)
        evals.append((page, conf, raw_lex, missing_nums, snippet))

    def _is_passing(item: tuple[PageRecord, float, float, list[str], str]) -> bool:
        _, conf, _, missing_nums, _ = item
        return conf >= min_confidence and not missing_nums

    best_any = max(evals, key=lambda x: (x[1], x[2], -x[0].pdf_page))
    passing_pages = [item for item in evals if _is_passing(item)]
    best_passing = (
        max(passing_pages, key=lambda x: (x[1], x[2], -x[0].pdf_page))
        if passing_pages
        else None
    )

    if cited_page is not None:
        in_range = 1 <= cited_page <= index.total_pages
        cited_item = evals[cited_page - 1] if in_range else None

        if cited_item is not None and _is_passing(cited_item):
            page, conf, _, _, snippet = cited_item
            return CitationVerification(
                claim=claim,
                cited_page=cited_page,
                status="verified",
                confidence=conf,
                matched_page=page.pdf_page,
                printed_page=page.printed_page,
                evidence_snippet=snippet,
                missing_numbers=[],
                reason=f"Claim verified on cited page {cited_page} (confidence={conf:.2f}).",
            )

        if best_passing is not None:
            page, conf, _, _, snippet = best_passing
            prefix = (
                f"Cited page {cited_page} is out of range (1..{index.total_pages})"
                if not in_range
                else f"Claim not sufficiently supported on cited page {cited_page}"
            )
            return CitationVerification(
                claim=claim,
                cited_page=cited_page,
                status="page_mismatch",
                confidence=conf,
                matched_page=page.pdf_page,
                printed_page=page.printed_page,
                evidence_snippet=snippet,
                missing_numbers=[],
                reason=f"{prefix}; matching evidence found on page {page.pdf_page}.",
            )

        target = (
            cited_item
            if (cited_item is not None and cited_item[2] >= best_any[2] * 0.8)
            else best_any
        )
        page, conf, raw_lex, missing_nums, snippet = target
        if conf >= 0.35 or (missing_nums and raw_lex >= 0.40):
            if missing_nums:
                missing_str = ", ".join(missing_nums)
                reason = (
                    f"Partial overlap on page {page.pdf_page}, "
                    f"but missing exact numbers: {missing_str}."
                )
            else:
                reason = (
                    f"Partial lexical overlap on page {page.pdf_page} "
                    f"(confidence={conf:.2f} < {min_confidence:.2f})."
                )
            return CitationVerification(
                claim=claim,
                cited_page=cited_page,
                status="partial_match",
                confidence=conf,
                matched_page=page.pdf_page,
                printed_page=page.printed_page,
                evidence_snippet=snippet or None,
                missing_numbers=missing_nums,
                reason=reason,
            )

        return CitationVerification(
            claim=claim,
            cited_page=cited_page,
            status="not_found",
            confidence=conf,
            matched_page=None,
            printed_page=None,
            evidence_snippet=None,
            missing_numbers=_extract_numbers(claim),
            reason="No supporting evidence found in the document.",
        )

    # cited_page is None
    if best_passing is not None:
        page, conf, _, _, snippet = best_passing
        return CitationVerification(
            claim=claim,
            cited_page=None,
            status="verified",
            confidence=conf,
            matched_page=page.pdf_page,
            printed_page=page.printed_page,
            evidence_snippet=snippet,
            missing_numbers=[],
            reason=f"Claim verified on page {page.pdf_page} (confidence={conf:.2f}).",
        )

    page, conf, raw_lex, missing_nums, snippet = best_any
    if conf >= 0.35 or (missing_nums and raw_lex >= 0.40):
        if missing_nums:
            missing_str = ", ".join(missing_nums)
            reason = (
                f"Partial overlap on page {page.pdf_page}, "
                f"but missing exact numbers: {missing_str}."
            )
        else:
            reason = (
                f"Partial lexical overlap on page {page.pdf_page} "
                f"(confidence={conf:.2f} < {min_confidence:.2f})."
            )
        return CitationVerification(
            claim=claim,
            cited_page=None,
            status="partial_match",
            confidence=conf,
            matched_page=page.pdf_page,
            printed_page=page.printed_page,
            evidence_snippet=snippet or None,
            missing_numbers=missing_nums,
            reason=reason,
        )

    return CitationVerification(
        claim=claim,
        cited_page=None,
        status="not_found",
        confidence=conf,
        matched_page=None,
        printed_page=None,
        evidence_snippet=None,
        missing_numbers=_extract_numbers(claim),
        reason="No supporting evidence found in the document.",
    )


def audit_citations(
    index: DocumentIndex,
    citations: list[dict[str, Any]],
    min_confidence: float = 0.65,
) -> ProvenanceReport:
    """Verify a batch of citation dicts ({'claim': str, 'cited_page'?: int}) against a document."""
    results: list[CitationVerification] = []
    for idx, item in enumerate(citations):
        if not isinstance(item, dict) or "claim" not in item:
            raise ValueError(f"Citation entry at index {idx} must be an object with a 'claim' key")
        claim = str(item["claim"])
        raw_page = item.get("cited_page", item.get("page"))
        cited_page = int(raw_page) if raw_page is not None else None
        results.append(
            verify_citation(
                index,
                claim=claim,
                cited_page=cited_page,
                min_confidence=min_confidence,
            )
        )

    verified_count = sum(1 for r in results if r.status == "verified")
    page_mismatch_count = sum(1 for r in results if r.status == "page_mismatch")
    partial_count = sum(1 for r in results if r.status == "partial_match")
    not_found_count = sum(1 for r in results if r.status == "not_found")
    total_claims = len(results)
    pass_rate = round(verified_count / total_claims, 4) if total_claims else 0.0

    return ProvenanceReport(
        source_path=index.source_path,
        sha256=index.sha256,
        total_claims=total_claims,
        verified_count=verified_count,
        page_mismatch_count=page_mismatch_count,
        partial_count=partial_count,
        not_found_count=not_found_count,
        pass_rate=pass_rate,
        results=results,
    )


def format_report_markdown(report: ProvenanceReport) -> str:
    """Render a ProvenanceReport as a clean Markdown summary and verification table."""
    lines = [
        "# Citation Provenance Audit Report",
        "",
        f"- **Source:** `{report.source_path}`",
        f"- **SHA-256:** `{report.sha256}`",
        f"- **Total Claims:** {report.total_claims}",
        f"- **Verified:** {report.verified_count} ({report.pass_rate * 100:.1f}%)",
        f"- **Page Mismatch:** {report.page_mismatch_count}",
        f"- **Partial Match:** {report.partial_count}",
        f"- **Not Found:** {report.not_found_count}",
        "",
        "| # | Status | Cited Page | Matched Page | Confidence | Missing Numbers | Claim |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, res in enumerate(report.results, start=1):
        cited = str(res.cited_page) if res.cited_page is not None else "-"
        matched = str(res.matched_page) if res.matched_page is not None else "-"
        missing = ", ".join(res.missing_numbers) if res.missing_numbers else "-"
        claim_cell = res.claim.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {i} | `{res.status}` | {cited} | {matched} | "
            f"{res.confidence:.2f} | {missing} | {claim_cell} |"
        )
    return "\n".join(lines)
