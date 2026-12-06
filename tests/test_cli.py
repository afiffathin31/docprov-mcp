"""End-to-end tests for the docprov CLI."""

from __future__ import annotations

import json
from pathlib import Path

from docprov_mcp.cli import main


def test_cli_inspect_extract_and_search(sample_pdf_path: Path, capsys) -> None:
    assert main(["inspect", str(sample_pdf_path), "--json"]) == 0
    inspect_out = json.loads(capsys.readouterr().out)
    assert inspect_out["total_pages"] == 3
    assert len(inspect_out["sha256"]) == 64

    assert main(["extract", str(sample_pdf_path), "--pages", "2-3", "--json"]) == 0
    extract_out = json.loads(capsys.readouterr().out)
    assert [p["pdf_page"] for p in extract_out["pages"]] == [2, 3]

    assert main(["search", str(sample_pdf_path), "Capital expenditure", "--json"]) == 0
    search_out = json.loads(capsys.readouterr().out)
    assert search_out["matches"][0]["pdf_page"] == 3


def test_cli_verify_exit_codes(sample_pdf_path: Path, capsys) -> None:
    code_ok = main(
        [
            "verify",
            str(sample_pdf_path),
            "--claim",
            "Operating margin improved to 18.4% driven by disciplined cost control.",
            "--page",
            "2",
            "--json",
        ]
    )
    assert code_ok == 0
    ok_payload = json.loads(capsys.readouterr().out)
    assert ok_payload["status"] == "verified"

    code_fail = main(
        [
            "verify",
            str(sample_pdf_path),
            "--claim",
            "Operating margin improved to 99.9% driven by disciplined cost control.",
            "--page",
            "2",
            "--json",
        ]
    )
    assert code_fail == 2
    fail_payload = json.loads(capsys.readouterr().out)
    assert fail_payload["status"] == "partial_match"
    assert "99.9%" in fail_payload["missing_numbers"]


def test_cli_audit_markdown_json_and_strict(
    sample_pdf_path: Path, tmp_path: Path, capsys
) -> None:
    citations_file = tmp_path / "claims.json"
    citations_file.write_text(
        json.dumps(
            [
                {
                    "claim": (
                        "Operating margin improved to 18.4% driven by disciplined cost control."
                    ),
                    "cited_page": 2,
                },
                {
                    "claim": (
                        "Capital expenditure reached USD 42M for regional data center upgrades."
                    ),
                    "cited_page": 1,
                },
            ]
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "audit",
                str(sample_pdf_path),
                "--citations",
                str(citations_file),
                "--format",
                "json",
            ]
        )
        == 0
    )
    audit_out = json.loads(capsys.readouterr().out)
    assert audit_out["verified_count"] == 1
    assert audit_out["page_mismatch_count"] == 1

    strict_code = main(
        [
            "audit",
            str(sample_pdf_path),
            "--citations",
            str(citations_file),
            "--format",
            "markdown",
            "--strict",
        ]
    )
    assert strict_code == 2
    md_out = capsys.readouterr().out
    assert "# Citation Provenance Audit Report" in md_out
    assert "`page_mismatch`" in md_out
