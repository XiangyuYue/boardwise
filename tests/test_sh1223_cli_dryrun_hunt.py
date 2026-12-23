"""sh-cli-dsh-1223: additive `review finalize --dry-run` and `parts hunt --cache-only`.

Both flags are **additive**: the default invocation path stays byte-for-byte
what it was. The dry-run path runs the *same* read / recompute / validator /
artifact checks as the real finalize and returns the same issue rows, but writes
and signs nothing. `--cache-only` consumes cached page text without any outbound
call and without ever calling pdf_text/pypdf, while still running stage three,
stage four and writing the four hunt artifacts (audit = 0 lines).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import test_521_ai_facts as facts_fx
import test_537d_finalize_cli as finalize_fx

from boardwise import cli
from boardwise.engines import hunt


def _tree_digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# A. review finalize --dry-run
# ---------------------------------------------------------------------------


def test_dry_run_ok_is_exit_0_json_and_zero_writes(tmp_path, capsys):
    out, _written = finalize_fx._make_review(tmp_path)
    before = _tree_digest(out)

    code = finalize_fx._run(out, "--dry-run")
    captured = capsys.readouterr()

    assert code == 0
    payload = json.loads(captured.out.strip())
    assert payload["dryRun"] is True
    assert payload["ok"] is True
    assert payload["issues"] == []
    assert payload["stage"] == "validation"
    assert "receiptPreview" in payload
    assert not (out / "finalize.json").exists()
    assert _tree_digest(out) == before, "dry-run must not change a single file byte"


def test_dry_run_issue_is_exit_1_json_and_zero_writes(tmp_path, capsys):
    out, written = finalize_fx._make_review(tmp_path)
    text = (out / "review-summary.md").read_text(encoding="utf-8")
    one_liner = written["conclusion"]["oneLiner"]
    tampered = text.replace(f"**结论：{one_liner}**", "**结论：已通过**")
    assert tampered != text
    (out / "review-summary.md").write_text(tampered, encoding="utf-8")
    before = _tree_digest(out)

    code = finalize_fx._run(out, "--dry-run")
    captured = capsys.readouterr()

    # Same exit code as the formal validation failure (REVIEW_FINALIZE_INVALID).
    assert code == cli.REVIEW_FINALIZE_INVALID == 1
    payload = json.loads(captured.out.strip())
    assert payload["dryRun"] is True
    assert payload["ok"] is False
    assert payload["stage"] == "validation"
    assert "summary-conclusion-mismatch" in {row["code"] for row in payload["issues"]}
    assert not (out / "finalize.json").exists()
    assert _tree_digest(out) == before


def test_dry_run_with_live_is_exit_2_and_zero_writes(tmp_path, capsys):
    out, _written = finalize_fx._make_review(tmp_path)
    before = _tree_digest(out)

    code = finalize_fx._run(out, "--dry-run", "--live")
    captured = capsys.readouterr()

    assert code == 2
    assert "review finalize" in captured.err
    assert _tree_digest(out) == before


def test_real_finalize_without_flag_still_writes_receipt(tmp_path, capsys):
    out, _written = finalize_fx._make_review(tmp_path)

    assert finalize_fx._run(out) == 0
    capsys.readouterr()

    receipt = json.loads((out / "finalize.json").read_text(encoding="utf-8"))
    assert receipt["ok"] is True
    assert (out / "report.md").is_file()
    assert (out / "board-report.md").is_file()


# ---------------------------------------------------------------------------
# B. parts hunt --cache-only
# ---------------------------------------------------------------------------


def _forbid_network(monkeypatch):
    def refuse(*args, **kwargs):  # pragma: no cover - a call here is the failure
        raise AssertionError("cache-only must not touch the network or pypdf")

    monkeypatch.setattr(cli, "_fetch_url", refuse)
    monkeypatch.setattr(cli, "urllib_product_fetcher", refuse, raising=False)
    monkeypatch.setattr(cli, "_pdf_text", refuse)
    return refuse


def test_cache_only_apply_facts_uses_cached_text_without_precheck_or_pypdf(
    tmp_path, monkeypatch, capsys
):
    cache = facts_fx.write_cache(tmp_path / "cache")
    claims_path = facts_fx.answers(
        tmp_path / "claims.json",
        [
            {
                "designator": "U2",
                "facts": facts_fx.GOOD_FACTS,
                "quotes": facts_fx.GOOD_QUOTES,
            }
        ],
    )
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "_load_model", lambda *a, **k: (facts_fx.ucc21520(), None))
    _forbid_network(monkeypatch)
    precheck_calls: list[int] = []

    def precheck() -> str | None:
        precheck_calls.append(1)
        return "pypdf is not installed"

    monkeypatch.setattr(cli, "_pdf_runtime_problem", precheck)

    code = cli.main(
        [
            "parts", "hunt",
            "--file", str(tmp_path / "board.epro2"),
            "--out", str(out),
            "--cache-only",
            "--cache", str(cache),
            "--apply-facts", str(claims_path),
        ]
    )
    capsys.readouterr()

    assert code == 0
    assert precheck_calls == [], "--cache-only must skip the PDF runtime precondition"
    for name in (
        "hunt-report.json",
        "hunt-plan.json",
        "hunt-report.md",
        "hunt-audit.jsonl",
    ):
        assert (out / name).is_file(), f"{name} must still be written"
    assert (out / "hunt-audit.jsonl").read_text(encoding="utf-8") == ""
    report = json.loads((out / "hunt-report.json").read_text(encoding="utf-8"))
    assert report["outbound"] == 0
    assert report["board"]["cacheOnly"] is True
    row = next(part for part in report["parts"] if part["designator"] == "U2")
    assert row["outcome"] == hunt.FACTS_ACCEPTED, row


def test_cache_only_with_only_a_pdf_never_calls_pdf_text(tmp_path, monkeypatch, capsys):
    cache = tmp_path / "cache"
    directory = cache / "C601651"
    directory.mkdir(parents=True)
    (directory / "C601651.pdf").write_bytes(b"%PDF-1.4 stub")
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "_load_model", lambda *a, **k: (facts_fx.ucc21520(), None))
    _forbid_network(monkeypatch)
    monkeypatch.setattr(
        cli,
        "_pdf_runtime_problem",
        lambda: (_ for _ in ()).throw(AssertionError("precondition must be skipped")),
    )

    code = cli.main(
        [
            "parts", "hunt",
            "--file", str(tmp_path / "board.epro2"),
            "--out", str(out),
            "--cache-only",
            "--cache", str(cache),
        ]
    )
    capsys.readouterr()

    assert code == 0
    report = json.loads((out / "hunt-report.json").read_text(encoding="utf-8"))
    assert report["outbound"] == 0
    row = next(part for part in report["parts"] if part["designator"] == "U2")
    # No page dump -> the existing offline deferred outcome, never a PDF parse.
    assert row["outcome"] == hunt.DEFERRED_ONLINE, row
    assert (out / "hunt-audit.jsonl").read_text(encoding="utf-8") == ""


def test_default_hunt_still_runs_the_pdf_precondition(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "_load_model", lambda *a, **k: (facts_fx.ucc21520(), None))
    _forbid_network(monkeypatch)
    precheck_calls: list[int] = []

    def precheck() -> str | None:
        precheck_calls.append(1)
        return "synthetic pypdf missing"

    monkeypatch.setattr(cli, "_pdf_runtime_problem", precheck)

    code = cli.main(
        [
            "parts", "hunt",
            "--file", str(tmp_path / "board.epro2"),
            "--out", str(out),
        ]
    )
    captured = capsys.readouterr()

    assert precheck_calls == [1], "default path must call the precondition exactly once"
    assert code == 2
    assert "synthetic pypdf missing" in captured.err
    assert not (out / "hunt-report.json").exists()


def test_pdf_runtime_problem_appends_real_diagnostics(monkeypatch):
    monkeypatch.setattr(cli, "_pdf_python", lambda: (sys.executable, "test-interpreter"))

    class Proc:
        returncode = 1
        stderr = "ModuleNotFoundError: No module named 'pypdf'"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Proc())

    message = cli._pdf_runtime_problem()

    assert message is not None
    # The original substrings are all preserved.
    assert "里没有 pypdf，提取器跑不起来。" in message
    assert "`<python> -m pip install pypdf`" in message
    assert "BOARDWISE_PDF_PYTHON" in message
    # Appended concrete diagnostics.
    resolved = str(Path(sys.executable).expanduser().resolve())
    assert f"当前 cwd={os.getcwd()}" in message
    assert f"解析出的解释器绝对路径={resolved}" in message
    assert f'& "{resolved}" -m pip install pypdf' in message
    assert f"$env:BOARDWISE_PDF_PYTHON='{resolved}'" in message
