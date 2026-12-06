"""Document loaders for PDF, Markdown, and plain text sources."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pypdf import PdfReader

from docprov_mcp.models import DocumentIndex, PageRecord

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".markdown", ".txt"}

_PAGE_HEADER_FOOTER_RE = re.compile(
    r"^(?:page|halaman|p\.?)\s+([0-9]+|[ivxlcdm]+)$|^[-–|]\s*([0-9]+)\s*[-–|]$|^([0-9]{1,4})$",
    re.IGNORECASE,
)
_MD_PAGE_COMMENT_RE = re.compile(r"<!--\s*page:\s*([^\s>]+)\s*-->", re.IGNORECASE)
_FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)


def _detect_printed_page(text: str) -> str | None:
    """Heuristically extract a printed page label from the first or last lines of a page."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    candidates = [lines[0]]
    if len(lines) > 1:
        candidates.append(lines[-1])
    for candidate in candidates:
        match = _PAGE_HEADER_FOOTER_RE.match(candidate)
        if match:
            for group in match.groups():
                if group:
                    return group.strip()
    return None


def _load_pdf(path: Path, sha256: str) -> DocumentIndex:
    reader = PdfReader(str(path))
    has_explicit_labels = False
    labels: list[str] = []
    try:
        root = reader.trailer.get("/Root", {})
        if hasattr(root, "get_object"):
            root = root.get_object()
        has_explicit_labels = "/PageLabels" in root
        labels = list(reader.page_labels)
    except Exception:
        has_explicit_labels = False
        labels = []

    pages: list[PageRecord] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        text = raw_text.replace("\r\n", "\n").strip()
        printed_page: str | None = None
        if has_explicit_labels and idx - 1 < len(labels):
            printed_page = str(labels[idx - 1]).strip() or None
        if printed_page is None:
            printed_page = _detect_printed_page(text)
        pages.append(
            PageRecord(
                pdf_page=idx,
                printed_page=printed_page,
                text=text,
                char_count=len(text),
            )
        )

    return DocumentIndex(
        source_path=str(path.resolve()),
        sha256=sha256,
        file_type="pdf",
        total_pages=len(pages),
        pages=pages,
    )


def _split_text_pages(raw_text: str) -> list[tuple[str | None, str]]:
    normalized = raw_text.replace("\r\n", "\n")

    if "\f" in normalized:
        chunks = normalized.split("\f")
        result: list[tuple[str | None, str]] = []
        for chunk in chunks:
            cleaned = chunk.strip()
            if not cleaned:
                continue
            marker = _MD_PAGE_COMMENT_RE.search(cleaned)
            printed = marker.group(1).strip() if marker else _detect_printed_page(cleaned)
            body = _MD_PAGE_COMMENT_RE.sub("", cleaned).strip()
            result.append((printed, body))
        return result or [(None, "")]

    markers = list(_MD_PAGE_COMMENT_RE.finditer(normalized))
    if markers:
        pages: list[tuple[str | None, str]] = []
        prefix = normalized[: markers[0].start()].strip()
        if prefix:
            pages.append((_detect_printed_page(prefix), prefix))
        for i, match in enumerate(markers):
            start = match.end()
            end = markers[i + 1].start() if i + 1 < len(markers) else len(normalized)
            section = normalized[start:end].strip()
            pages.append((match.group(1).strip(), section))
        return pages

    body_without_fm = normalized
    fm_match = _FRONTMATTER_RE.match(normalized)
    if fm_match:
        body_without_fm = normalized[fm_match.end() :]

    hr_chunks = re.split(r"\n-{3,}\n", body_without_fm)
    non_empty_hr = [c.strip() for c in hr_chunks if c.strip()]
    if len(non_empty_hr) > 1:
        return [(_detect_printed_page(c), c) for c in non_empty_hr]

    whole = normalized.strip()
    return [(_detect_printed_page(whole), whole)]


def _load_text_document(path: Path, sha256: str, file_type: str) -> DocumentIndex:
    raw_text = path.read_text(encoding="utf-8-sig", errors="replace").lstrip("\ufeff")
    parsed_pages = _split_text_pages(raw_text)
    pages = [
        PageRecord(
            pdf_page=idx,
            printed_page=printed,
            text=text,
            char_count=len(text),
        )
        for idx, (printed, text) in enumerate(parsed_pages, start=1)
    ]
    return DocumentIndex(
        source_path=str(path.resolve()),
        sha256=sha256,
        file_type=file_type,
        total_pages=len(pages),
        pages=pages,
    )


def load_document(path: str | Path) -> DocumentIndex:
    """Load and index a PDF, Markdown, or plain text document by page/section."""
    doc_path = Path(path)
    if not doc_path.exists() or not doc_path.is_file():
        raise FileNotFoundError(f"Document not found: {doc_path}")

    suffix = doc_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Unsupported file extension '{suffix}'. Supported: {supported}")

    sha256 = hashlib.sha256(doc_path.read_bytes()).hexdigest()
    if suffix == ".pdf":
        return _load_pdf(doc_path, sha256)
    file_type = "markdown" if suffix in {".md", ".markdown"} else "text"
    return _load_text_document(doc_path, sha256, file_type)
