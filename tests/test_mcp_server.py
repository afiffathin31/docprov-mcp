"""End-to-end tests for docprov-mcp MCPServer tools and prompts."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from docprov_mcp.server import mcp


def _decode_tool_result(result: Any) -> dict[str, Any]:
    if getattr(result, "structured_content", None):
        return dict(result.structured_content)
    content = getattr(result, "content", result)
    if isinstance(content, list) and content:
        text = getattr(content[0], "text", None)
        if text is not None:
            return json.loads(text)
    raise AssertionError(f"Unexpected MCP tool result shape: {result!r}")


def test_mcp_server_registers_all_tools_and_prompt() -> None:
    async def _check() -> tuple[set[str], set[str]]:
        tools = await mcp.list_tools()
        prompts = await mcp.list_prompts()
        return {t.name for t in tools}, {p.name for p in prompts}

    tool_names, prompt_names = asyncio.run(_check())
    assert tool_names == {
        "inspect_document",
        "extract_pages",
        "search_document",
        "verify_citation",
        "audit_citations",
    }
    assert "grounded_qa_workflow" in prompt_names


def test_mcp_server_invokes_all_tools_and_prompt(
    sample_pdf_path: Path, sample_markdown_path: Path
) -> None:
    async def _run() -> dict[str, Any]:
        inspected = _decode_tool_result(
            await mcp.call_tool("inspect_document", {"path": str(sample_pdf_path)})
        )
        extracted = _decode_tool_result(
            await mcp.call_tool(
                "extract_pages",
                {"path": str(sample_pdf_path), "start_page": 2, "end_page": 3},
            )
        )
        searched = _decode_tool_result(
            await mcp.call_tool(
                "search_document",
                {"path": str(sample_pdf_path), "query": "operating margin", "top_k": 2},
            )
        )
        verified = _decode_tool_result(
            await mcp.call_tool(
                "verify_citation",
                {
                    "path": str(sample_pdf_path),
                    "claim": (
                        "Operating margin improved to 18.4% driven by disciplined cost control."
                    ),
                    "cited_page": 2,
                },
            )
        )
        audited = _decode_tool_result(
            await mcp.call_tool(
                "audit_citations",
                {
                    "path": str(sample_markdown_path),
                    "citations": [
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
                    ],
                },
            )
        )
        prompt_res = await mcp.get_prompt(
            "grounded_qa_workflow",
            {"path": str(sample_pdf_path), "question": "What was the operating margin?"},
        )
        return {
            "inspected": inspected,
            "extracted": extracted,
            "searched": searched,
            "verified": verified,
            "audited": audited,
            "prompt": prompt_res,
        }

    out = asyncio.run(_run())
    assert out["inspected"]["total_pages"] == 3
    assert [p["pdf_page"] for p in out["extracted"]["pages"]] == [2, 3]
    assert out["searched"]["total_matches"] >= 1
    assert out["searched"]["matches"][0]["pdf_page"] == 2
    assert out["verified"]["status"] == "verified"
    assert out["audited"]["verified_count"] == 1
    assert out["audited"]["page_mismatch_count"] == 1
    assert len(out["prompt"].messages) >= 1
