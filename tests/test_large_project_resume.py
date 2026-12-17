"""B10A — offline schematic `checkup --resume RUN_ID` (no PCB) + the B04 rename.

What is pinned here, one test per claim:

* a B04 `checkup` partial now freezes a **verifiable identity** (content SHA-256
  of the input, engine fingerprints, library / intent / interconnect rows and the
  explicit board scope) and every completed unit names its BOARD uuid;
* a run interrupted on board B resumes from board A's partial, walks **only** B,
  and the merged report equals the uninterrupted one (findings, modules, PCB
  absence, completion, verdict, exit) apart from `source.resume`;
* a changed input, or a changed `--board` scope, is refused with exit 2 — the
  old partial is not rewritten and no report appears;
* a second interrupt leaves a partial carrying both the reused and the newly
  completed units, so it can be resumed again;
* PCB units / a PCB-bearing input are refused by name (B10B owns PCB);
* online `--resume` is refused before any daemon contact;
* the B04 helper is no longer spelled like 541's strict two-argument
  `_checkup_input_identity`, and a real `checkup --strict` rerun refuses on the
  same baseline (the collision made that path raise `TypeError`).
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import io
import json
import zipfile
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.model import BoardModel, BoardRef  # noqa: F401 — fixtures
from boardwise.engines import pcbreview
from boardwise.engines import review as review_engine
from boardwise.engines.review import run_review  # noqa: F401 — public seam
from boardwise.rules.base import Finding

SHELF = Path(__file__).resolve().parents[1] / "blocklib" / "parts.json"
BOARD_A = "board-1"
BOARD_B = "board-2"
BOARD_C = "board-3"


# --------------------------------------------------------------------------
# synthetic archives — no PCB unless asked for
# --------------------------------------------------------------------------


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return head + "|||"
    return head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"


def _document(doc_type: str, uuid: str, meta: dict) -> list[str]:
    return [
        _record({"type": "DOCHEAD"}, {"docType": doc_type, "uuid": uuid}),
        _record({"type": "META", "id": f"meta-{uuid}"}, meta),
    ]


def _pcb(uuid: str, title: str, board: str) -> list[str]:
    return [
        *_document("PCB", uuid, {"title": title, "board": board, "docType": 3}),
        _record(
            {"type": "CANVAS", "id": f"canvas-{uuid}"},
            {"originX": 0, "originY": 1000.0, "yAxisDirection": "up"},
        ),
    ]


def _stream(
    *, pcb: bool = False, titles: tuple[str, ...] = ("Board A", "Board B"),
    implicit_first: bool = False,
) -> str:
    records: list[str] = []
    for index, title in enumerate(titles, start=1):
        board_uuid = "" if implicit_first and index == 1 else f"board-{index}"
        page_uuid = f"page-{index}"
        sch_uuid = f"sch-{index}"
        records.extend(
            _document("SCH_PAGE", page_uuid, {"schematic": sch_uuid, "title": f"Page {index}"})
        )
        records.extend(_document("SCH", sch_uuid, {"board": board_uuid}))
        records.extend(_document("BOARD", board_uuid, {"title": title, "zIndex": index}))
        if pcb:
            records.extend(_pcb(f"pcb-{index}", f"PCB{index}", board_uuid))
    return "\n".join(records) + "\n"


def _archive(target: Path, stream: str) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
        archive.writestr("proj.epru", stream)
    target.write_bytes(buffer.getvalue())
    return target


def _run(path: Path, out: Path, *extra: str) -> tuple[int, dict | None, dict | None]:
    code = cli.main(
        ["checkup", "--file", str(path), "--out", str(out), "--library", str(SHELF), *extra]
    )
    report_path = out / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    progress_path = out / "progress.json"
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8"))
        if progress_path.is_file()
        else None
    )
    return code, report, progress


def _partials(out: Path) -> list[Path]:
    return sorted(out.glob("report.partial-*.json"))


def _partial(out: Path, run_id: str) -> dict:
    return json.loads(
        (out / f"report.partial-{run_id}.json").read_text(encoding="utf-8")
    )


def _interrupt_on(title: str):
    class _Rule:
        id = "test-b10a-quiet"
        title = "B10A quiet probe"
        level = "WARN"
        source = "test"

        def check(self, model):
            if model.board.title == title:
                raise KeyboardInterrupt(f"synthetic interrupt on {title}")
            return [
                Finding(
                    rule_id=self.id,
                    severity="WARN",
                    message=f"{model.board.title} visited",
                    level="WARN",
                )
            ]

    return _Rule()


class _Quiet:
    """One benign finding per board — the uninterrupted comparison run."""

    id = "test-b10a-quiet"
    title = "B10A quiet probe"
    level = "WARN"
    source = "test"

    def check(self, model):
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message=f"{model.board.title} visited",
                level="WARN",
            )
        ]


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))


def _rules(monkeypatch, rule) -> None:
    def selected_rules(intent, strict_resistors=False):
        assert strict_resistors is False
        return [rule]

    monkeypatch.setattr(review_engine, "_rules_for", selected_rules)


def _pcb_rules(monkeypatch, rule) -> None:
    monkeypatch.setattr(pcbreview, "BUILTIN_PCB_RULES", [rule])


class _PcbQuiet:
    """One benign PCB finding per document — the comparison run."""

    id = "test-b10b-pcb-quiet"
    title = "B10B quiet PCB probe"
    level = "WARN"
    source = "test"

    def check(self, ctx):
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message=f"{ctx.board_title} pcb visited",
                level="WARN",
            )
        ]


def _pcb_interrupt_on(title: str):
    class _Rule:
        # Same id/message as `_PcbQuiet`: the resumed PCB1 rows must be the very
        # rows the comparison run would have written, otherwise the fixture
        # would compare two different rule sets rather than the resume logic.
        id = "test-b10b-pcb-quiet"
        title = "B10B quiet PCB probe"
        level = "WARN"
        source = "test"

        def check(self, ctx):
            if ctx.board_title == title:
                raise KeyboardInterrupt(f"synthetic interrupt on {title}")
            return [
                Finding(
                    rule_id=self.id,
                    severity="WARN",
                    message=f"{ctx.board_title} pcb visited",
                    level="WARN",
                )
            ]

    return _Rule()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# 1 — the B04/541 naming collision + a real strict rerun
# --------------------------------------------------------------------------


def test_checkup_identity_helpers_are_distinct_and_strict_rerun_refuses(
    tmp_path, monkeypatch, capsys
):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"

    strict = inspect.signature(cli._checkup_input_identity)
    assert len(strict.parameters) == 2, (
        "541's strict helper takes (path, out_dir); a second def with one argument "
        "would silently shadow it"
    )
    progress = inspect.signature(cli._checkup_progress_input_identity)
    assert len(progress.parameters) == 1, "B04's progress helper takes the file path"

    row = cli._checkup_input_identity(project, out)
    assert row is not None and len(row["sha256"]) == 64 and row["bytes"] > 0, (
        "the strict row is a content hash, not path+mtime"
    )
    mtime_row = cli._checkup_progress_input_identity(str(project))
    assert mtime_row["identityBasis"] == "path+size+mtime"
    assert "sha256" not in mtime_row

    _rules(monkeypatch, _Quiet())
    first, _, _ = _run(project, out, "--strict")
    assert first == 3, "two empty boards are incomplete, not a clean board"
    assert (out / "run.json").is_file()
    capsys.readouterr()

    second, report, _ = _run(project, out, "--strict")
    err = capsys.readouterr().err
    assert second == 2, "the same strict baseline is refused, not recomputed"
    assert "reject-use-existing" in err
    assert report is not None, "the refusal leaves the previous report alone"


# --------------------------------------------------------------------------
# 2 — A done, B interrupted, resume walks only B and equals the full run
# --------------------------------------------------------------------------


def test_resume_skips_completed_board_and_matches_uninterrupted(
    tmp_path, monkeypatch, capsys
):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"

    _rules(monkeypatch, _Quiet())
    full_code, full_report, _ = _run(project, full_out)
    assert full_code == 3 and full_report is not None

    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out)
    assert code == cli.CHECKUP_INTERRUPT_EXIT == 130
    assert progress is not None and progress["status"] == "aborted"
    run_id = progress["runId"]
    partial_path = _partials(out)[0]
    before = _sha(partial_path)
    partial = _partial(out, run_id)

    assert [unit["title"] for unit in partial["units"]] == ["Board A"]
    assert partial["units"][0]["boardUuid"] == BOARD_A
    assert partial["units"][0]["resumed"] is False
    assert [row["board"] for row in partial["findings"]] == ["Board A"]
    identity = partial["identity"]
    assert identity["schema"] == "boardwise.checkup-resume-identity/1"
    assert identity["identityBasis"] == "sha256"
    assert identity["input"]["sha256"] == _sha(project)
    assert len(identity["input"]["sha256"]) == 64
    assert identity["engine"]["ruleset"] and identity["engine"]["rulebody"]
    assert identity["library"]["sha256"]
    assert identity["intent"] is None and identity["interconnect"] is None
    assert identity["scope"] is None, "no --board, no scope identity"
    capsys.readouterr()

    _rules(monkeypatch, _Quiet())
    code, report, progress = _run(project, out, "--resume", run_id)
    assert code == full_code == 3, "resume produced the uninterrupted verdict/exit"
    assert report is not None
    assert _sha(partial_path) == before, "the old partial is evidence, never rewritten"

    assert report["findings"] == full_report["findings"], "same rows, same order"
    assert len({json.dumps(row, sort_keys=True) for row in report["findings"]}) == len(
        report["findings"]
    ), "no duplicated finding"
    assert report["modules"] == full_report["modules"]
    assert report["completion"] == full_report["completion"]
    assert report["summary"]["exitCode"] == full_report["summary"]["exitCode"]
    assert ("pcb_review" in report) == ("pcb_review" in full_report) is False
    assert {row["board"] for row in report["findings"]} == {"Board A", "Board B"}, (
        "no board is dropped"
    )
    reserve = dict(report["source"])
    reserve.pop("resume")
    assert reserve == full_report["source"]
    assert report["source"]["resume"]["fromRunId"] == run_id
    assert [unit["title"] for unit in report["source"]["resume"]["resumedUnits"]] == [
        "Board A"
    ]
    assert report["source"]["resume"]["boardsRunThisRun"] == ["Board B"]
    assert progress is not None and progress["runId"] != run_id, "resume gets a new runId"
    assert [unit["title"] for unit in progress["units"]] == ["Board A", "Board B"]
    assert progress["units"][0]["resumed"] is True
    assert progress["units"][1]["resumed"] is False


def test_resume_with_an_implicit_board_uuid_matches_uninterrupted(
    tmp_path, monkeypatch,
):
    """An empty BOARD uuid must not turn into a different title fallback on resume."""
    project = _archive(tmp_path / "two.epro2", _stream(implicit_first=True))
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"

    _rules(monkeypatch, _Quiet())
    full_code, full_report, _ = _run(project, full_out)
    assert full_code == 3

    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out)
    assert code == cli.CHECKUP_INTERRUPT_EXIT == 130
    run_id = progress["runId"]
    partial = _partial(out, run_id)
    assert partial["units"][0]["boardUuid"] == ""
    assert partial["units"][0]["title"] == "Board A"

    _rules(monkeypatch, _Quiet())
    code, report, _progress = _run(project, out, "--resume", run_id)
    assert code == full_code == 3, "implicit BOARD must resume, not fail the prefix check"
    assert report is not None
    assert report["findings"] == full_report["findings"]
    assert report["modules"] == full_report["modules"]
    assert report["completion"] == full_report["completion"]
    reserve = dict(report["source"])
    resumed = reserve.pop("resume")
    assert reserve == full_report["source"]
    assert resumed["resumedUnits"][0]["boardUuid"] == ""
    assert resumed["boardsRunThisRun"] == ["Board B"]


# --------------------------------------------------------------------------
# 3 — identity / scope changes are refused, old evidence untouched
# --------------------------------------------------------------------------


def test_resume_cannot_reuse_pre_product_rows(tmp_path, monkeypatch, capsys):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out)
    assert code == 130
    run_id = progress["runId"]
    path = _partials(out)[0]
    partial = _partial(out, run_id)
    assert partial["identity"]["engine"].pop("productScope") == "boardwise.productScope/1"
    path.write_text(json.dumps(partial), encoding="utf-8")
    before = _sha(path)
    capsys.readouterr()
    _rules(monkeypatch, _Quiet())
    code, report, _ = _run(project, out, "--resume", run_id)
    assert code == 2 and report is None and _sha(path) == before
    assert "identity.engine" in capsys.readouterr().err


def test_resume_refuses_changed_input_identity(tmp_path, monkeypatch, capsys):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out)
    assert code == 130
    run_id = progress["runId"]
    partial_path = _partials(out)[0]
    before = _sha(partial_path)
    capsys.readouterr()

    _archive(project, _stream() + _record({"type": "META", "id": "extra"}, {"x": 1}) + "\n")
    _rules(monkeypatch, _Quiet())
    code, report, _ = _run(project, out, "--resume", run_id)
    err = capsys.readouterr().err
    assert code == 2
    assert "resume-identity-mismatch" in err
    assert "identity.input" in err
    assert report is None, "a refused resume writes no report"
    assert _sha(partial_path) == before
    assert not (out / "run.json").exists()


def test_resume_refuses_changed_board_scope(tmp_path, monkeypatch, capsys):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out, "--board", BOARD_A, "--board", BOARD_B)
    assert code == 130
    run_id = progress["runId"]
    assert _partial(out, run_id)["identity"]["scope"] == {
        "kind": "explicit",
        "requested": [BOARD_A, BOARD_B],
    }
    capsys.readouterr()

    _rules(monkeypatch, _Quiet())
    code, report, _ = _run(project, out, "--resume", run_id)
    err = capsys.readouterr().err
    assert code == 2
    assert "resume-scope-mismatch" in err
    assert report is None


# --------------------------------------------------------------------------
# 4 — a second interrupt carries reused + newly completed units
# --------------------------------------------------------------------------


def test_second_interrupt_is_resumable(tmp_path, monkeypatch, capsys):
    project = _archive(
        tmp_path / "three.epro2", _stream(titles=("Board A", "Board B", "Board C"))
    )
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"
    _rules(monkeypatch, _Quiet())
    full_code, full_report, _ = _run(project, full_out)

    _rules(monkeypatch, _interrupt_on("Board B"))
    assert _run(project, out)[0] == 130
    first = _partials(out)[0]
    first_sha = _sha(first)
    first_id = json.loads(first.read_text(encoding="utf-8"))["runId"]
    capsys.readouterr()

    # Resume with an interrupt now on C: B completes, C stops the run.
    _rules(monkeypatch, _interrupt_on("Board C"))
    assert _run(project, out, "--resume", first_id)[0] == 130
    second_path = [p for p in _partials(out) if p != first][0]
    second = json.loads(second_path.read_text(encoding="utf-8"))
    assert second["runId"] != first_id
    assert second["resume"]["fromRunId"] == first_id
    assert [(u["title"], u["resumed"]) for u in second["units"]] == [
        ("Board A", True),
        ("Board B", False),
    ], "the new partial keeps the reused unit and adds the one this run finished"
    assert [row["board"] for row in second["findings"]] == ["Board A", "Board B"]
    assert _sha(first) == first_sha, "the first partial is untouched"

    _rules(monkeypatch, _Quiet())
    code, report, progress = _run(project, out, "--resume", second["runId"])
    assert code == full_code
    assert report["findings"] == full_report["findings"]
    assert report["modules"] == full_report["modules"]
    assert report["source"]["resume"]["fromRunId"] == second["runId"]
    assert [u["title"] for u in report["source"]["resume"]["resumedUnits"]] == [
        "Board A",
        "Board B",
    ]
    assert progress["units"][0]["resumed"] is True
    assert progress["units"][1]["resumed"] is True


# --------------------------------------------------------------------------
# 5 — PCB units: checkpoint required, resume equals the uninterrupted run
# --------------------------------------------------------------------------


def test_resume_refuses_pcb_unit_without_checkpoint(
    tmp_path, monkeypatch, capsys
):
    """B10B: an old partial's PCB unit has no checkpoint — refuse by name.

    The unit names a board and a count, but not the entry/rows/rule-errors that
    would prove what it reviewed. Guessing it means re-running PCB rules or
    welding rows onto an unproven index, so the refusal is explicit and the old
    partial stays byte-identical.
    """
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    _rules(monkeypatch, _interrupt_on("Board B"))
    code, _, progress = _run(project, out)
    assert code == 130
    run_id = progress["runId"]
    real_partial = _partials(out)[0]
    before = _sha(real_partial)
    capsys.readouterr()

    partial = _partial(out, run_id)
    partial["units"].append(
        {
            "kind": "pcb-board",
            "title": "PCB1",
            "status": "completed",
            "findingCount": 0,
            "boardUuid": "pcb-unproven",
            "resumed": False,
        }
    )
    synthetic_id = "f" * 32
    (out / f"report.partial-{synthetic_id}.json").write_text(
        json.dumps(partial, ensure_ascii=False), encoding="utf-8"
    )
    _rules(monkeypatch, _Quiet())
    code, report, _ = _run(project, out, "--resume", synthetic_id)
    err = capsys.readouterr().err
    assert code == 2
    assert "resume-pcb-checkpoint-missing" in err
    assert report is None
    assert _sha(real_partial) == before


def test_pcb_resume_matches_uninterrupted_and_regenerates_canvas(
    tmp_path, monkeypatch, capsys
):
    """PCB1 done, PCB2 interrupts: resume skips PCB1's rules and equals the full run."""
    project = _archive(tmp_path / "two_pcb.epro2", _stream(pcb=True))
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    full_code, full_report, _ = _run(project, full_out)
    assert full_code == 3 and full_report is not None
    assert "resume" not in full_report["source"], "a default run gains no resume key"
    assert full_report["pcb_review"]["boards"], "the fixture really has PCB documents"

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _pcb_interrupt_on("PCB2"))
    code, _, progress = _run(project, out)
    assert code == cli.CHECKUP_INTERRUPT_EXIT == 130
    run_id = progress["runId"]
    partial_path = _partials(out)[0]
    before = _sha(partial_path)
    partial = _partial(out, run_id)
    assert [unit["title"] for unit in partial["units"]] == [
        "Board A",
        "Board B",
        "PCB1",
    ]
    pcb_unit = partial["units"][2]
    checkpoint = pcb_unit["checkpoint"]
    assert checkpoint["schema"] == cli.CHECKUP_PCB_CHECKPOINT_SCHEMA
    assert checkpoint["boardUuid"] == BOARD_A
    assert checkpoint["title"] == "PCB1"
    assert len(checkpoint["entry"]["findings"]) == len(checkpoint["findingRows"])
    assert len(checkpoint["findingRows"]) == pcb_unit["findingCount"] >= 1
    assert checkpoint["findingRows"][0]["board"] == "PCB1"
    assert checkpoint["ruleErrors"] == []
    capsys.readouterr()

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    code, report, progress2 = _run(project, out, "--resume", run_id)
    assert code == full_code
    assert report is not None
    assert _sha(partial_path) == before, "the old partial is evidence, never rewritten"

    assert report["findings"] == full_report["findings"], "same rows, same order"
    assert report["pcb_review"]["boards"] == full_report["pcb_review"]["boards"], (
        "every boards[] entry — findings indexes included — is the uninterrupted one"
    )
    assert report["modules"] == full_report["modules"]
    assert report["completion"] == full_report["completion"]
    assert report["summary"]["exitCode"] == full_report["summary"]["exitCode"]
    indexes = [
        index
        for entry in report["pcb_review"]["boards"]
        for index in entry["findings"]
    ]
    assert sorted(indexes) == indexes and len(set(indexes)) == len(indexes)
    assert [
        report["findings"][index]["board"] for index in indexes
    ] == [
        entry["title"]
        for entry in report["pcb_review"]["boards"]
        for _ in entry["findings"]
    ], "each index still lands on its own unit's row"
    reserve = dict(report["source"])
    reserve.pop("resume")
    assert reserve == full_report["source"]
    assert report["source"]["resume"]["fromRunId"] == run_id
    assert report["source"]["resume"]["resumedPcbUnits"] == ["PCB1"]
    assert report["source"]["resume"]["boardsRunThisRun"] == ["PCB2"]

    # The canvas is drawn from the geometry this run re-read, not from a
    # previous image: the resumed run's SVG set equals the full run's and is
    # non-empty.
    full_canvas = sorted(path.name for path in full_out.glob("canvas-*.svg"))
    resumed_canvas = sorted(path.name for path in out.glob("canvas-*.svg"))
    assert full_canvas, "the full run really drew the boards"
    assert resumed_canvas == full_canvas

    assert [unit["title"] for unit in progress2["units"]] == [
        "Board A",
        "Board B",
        "PCB1",
        "PCB2",
    ]
    assert [unit["resumed"] for unit in progress2["units"]] == [
        True,
        True,
        True,
        False,
    ]


def test_pcb_second_interrupt_is_resumable(tmp_path, monkeypatch, capsys):
    """A resume that is itself interrupted keeps PCB1 resumed + PCB2 checkpointed."""
    project = _archive(
        tmp_path / "three_pcb.epro2",
        _stream(pcb=True, titles=("Board A", "Board B", "Board C")),
    )
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"
    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    full_code, full_report, _ = _run(project, full_out)

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _pcb_interrupt_on("PCB2"))
    assert _run(project, out)[0] == 130
    first = _partials(out)[0]
    first_sha = _sha(first)
    first_id = json.loads(first.read_text(encoding="utf-8"))["runId"]
    capsys.readouterr()

    _pcb_rules(monkeypatch, _pcb_interrupt_on("PCB3"))
    assert _run(project, out, "--resume", first_id)[0] == 130
    second_path = [path for path in _partials(out) if path != first][0]
    second = json.loads(second_path.read_text(encoding="utf-8"))
    assert second["runId"] != first_id
    assert second["resume"]["fromRunId"] == first_id
    assert [(unit["title"], unit["resumed"]) for unit in second["units"]] == [
        ("Board A", True),
        ("Board B", True),
        ("Board C", True),
        ("PCB1", True),
        ("PCB2", False),
    ]
    assert second["units"][3]["checkpoint"]["schema"] == (
        cli.CHECKUP_PCB_CHECKPOINT_SCHEMA
    )
    assert second["units"][4]["checkpoint"]["findingRows"]
    assert [row["board"] for row in second["findings"]] == [
        "Board A",
        "Board B",
        "Board C",
        "PCB1",
        "PCB2",
    ]
    assert _sha(first) == first_sha, "the first partial is untouched"

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    code, report, progress = _run(project, out, "--resume", second["runId"])
    assert code == full_code
    assert report["findings"] == full_report["findings"]
    assert report["pcb_review"]["boards"] == full_report["pcb_review"]["boards"]
    assert report["source"]["resume"]["fromRunId"] == second["runId"]
    assert report["source"]["resume"]["resumedPcbUnits"] == ["PCB1", "PCB2"]
    assert [unit["resumed"] for unit in progress["units"]] == [
        True,
        True,
        True,
        True,
        True,
        False,
    ]
    assert progress["units"][-1]["title"] == "PCB3"


def test_run_pcb_review_resume_skips_rules_and_reads_geometry(tmp_path, monkeypatch):
    """Engine-level: reused units read geometry, never the model, cross-view or rules."""
    project = _archive(tmp_path / "two_pcb.epro2", _stream(pcb=True))
    calls = {"rules": 0}

    class _Counting:
        id = "test-b10b-count"
        title = "B10B count"
        level = "WARN"
        source = "test"

        def check(self, ctx):
            calls["rules"] += 1
            return [
                Finding(
                    rule_id=self.id,
                    severity="WARN",
                    message=f"{ctx.board_title} counted",
                    level="WARN",
                )
            ]

    findings, section = pcbreview.run_pcb_review(project, rules=[_Counting()])
    assert len(section["boards"]) == 2
    checkpoints = {}
    for entry in section["boards"]:
        key = pcbreview.pcb_resume_key(entry["boardUuid"], entry["title"])
        rows = [
            cli._finding_payload(findings[index])
            for index in entry["findings"]
        ]
        checkpoints[key] = {
            "schema": pcbreview.PCB_RESUME_CHECKPOINT_SCHEMA,
            "boardUuid": entry["boardUuid"],
            "title": entry["title"],
            "entry": json.loads(json.dumps(entry)),
            "findingRows": rows,
            "ruleErrors": [],
        }
    assert calls["rules"] == 2

    class _Forbidden:
        id = "test-b10b-forbidden"
        title = "must not run"
        level = "WARN"
        source = "test"

        def check(self, ctx):
            raise AssertionError("a reused PCB unit ran its rules again")

    geometry: list = []
    findings2, section2 = pcbreview.run_pcb_review(
        project,
        rules=[_Forbidden()],
        boards_out=geometry,
        resume_entries=checkpoints,
    )
    assert calls["rules"] == 2, "the reused units' rules ran again"
    assert findings2 == [], "a resumed unit contributes no new finding objects"
    assert len(geometry) == 2, "the geometry was re-read for the canvas"
    assert section2["boards"] == section["boards"], "the entries are reused verbatim"


def test_resume_reindexes_pcb_rows_instead_of_trusting_checkpoint_offsets(
    tmp_path, monkeypatch, capsys
):
    """The checkpoint's offsets are from the old array — the CLI must re-derive.

    A tampered/aged checkpoint that names an impossible offset still resolves to
    the correct rows because the merge rebuilds every index from the unit's own
    ``findingRows``; keeping the stored offsets instead would publish indexes
    that point outside ``findings[]``.
    """
    project = _archive(tmp_path / "two_pcb.epro2", _stream(pcb=True))
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"
    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    full_code, full_report, _ = _run(project, full_out)

    _pcb_rules(monkeypatch, _pcb_interrupt_on("PCB2"))
    assert _run(project, out)[0] == 130
    first = _partials(out)[0]
    first_id = json.loads(first.read_text(encoding="utf-8"))["runId"]
    tampered = json.loads(first.read_text(encoding="utf-8"))
    pcb_unit = [u for u in tampered["units"] if u["kind"] == "pcb-board"][0]
    assert pcb_unit["checkpoint"]["entry"]["findings"] == [0]
    pcb_unit["checkpoint"]["entry"]["findings"] = [99]
    synthetic_id = "e" * 32
    (out / f"report.partial-{synthetic_id}.json").write_text(
        json.dumps(tampered, ensure_ascii=False), encoding="utf-8"
    )
    capsys.readouterr()

    _pcb_rules(monkeypatch, _PcbQuiet())
    code, report, _ = _run(project, out, "--resume", synthetic_id)
    assert code == full_code
    assert report["findings"] == full_report["findings"]
    for entry in report["pcb_review"]["boards"]:
        for index in entry["findings"]:
            assert 0 <= index < len(report["findings"])
            assert report["findings"][index]["board"] == entry["title"]


def test_pcb_resume_under_explicit_board_scope(tmp_path, monkeypatch, capsys):
    """Scope + PCB together: same explicit range, same resumed PCB, same report."""
    project = _archive(tmp_path / "two_pcb.epro2", _stream(pcb=True))
    out = tmp_path / "resumed"
    full_out = tmp_path / "full"
    scope = ("--board", BOARD_A, "--board", BOARD_B)

    _rules(monkeypatch, _Quiet())
    _pcb_rules(monkeypatch, _PcbQuiet())
    full_code, full_report, _ = _run(project, full_out, *scope)
    assert full_code == 3 and full_report is not None
    assert full_report["scope"]["requested"] == [BOARD_A, BOARD_B]

    _pcb_rules(monkeypatch, _pcb_interrupt_on("PCB2"))
    code, _, progress = _run(project, out, *scope)
    assert code == 130
    run_id = progress["runId"]
    partial_path = _partials(out)[0]
    before = _sha(partial_path)
    partial = _partial(out, run_id)
    assert partial["identity"]["scope"] == {
        "kind": "explicit",
        "requested": [BOARD_A, BOARD_B],
    }, "the partial froze the requested range in argv order"
    assert [unit["title"] for unit in partial["units"]] == [
        "Board A",
        "Board B",
        "PCB1",
    ]
    capsys.readouterr()

    _pcb_rules(monkeypatch, _PcbQuiet())
    code, report, progress2 = _run(project, out, "--resume", run_id, *scope)
    err = capsys.readouterr().err
    assert "resume-scope-mismatch" not in err
    assert code == full_code
    assert _sha(partial_path) == before
    assert report["findings"] == full_report["findings"]
    assert report["pcb_review"]["boards"] == full_report["pcb_review"]["boards"]
    assert report["scope"] == full_report["scope"]
    assert report["source"]["resume"]["resumedPcbUnits"] == ["PCB1"]
    assert report["source"]["resume"]["boardsRunThisRun"] == ["PCB2"]
    full_canvas = sorted(path.name for path in full_out.glob("canvas-*.svg"))
    resumed_canvas = sorted(path.name for path in out.glob("canvas-*.svg"))
    assert resumed_canvas == full_canvas and full_canvas
    assert [unit["resumed"] for unit in progress2["units"]] == [True, True, True, False]


# --------------------------------------------------------------------------
# 6 — online resume is refused before any daemon contact
# --------------------------------------------------------------------------


def test_resume_refuses_online_without_contacting_daemon(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        cli, "_load_model_online", lambda *a, **k: pytest.fail("daemon was contacted")
    )
    out = tmp_path / "out"
    code = cli.main(
        [
            "checkup",
            "--project",
            "any",
            "--out",
            str(out),
            "--resume",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    err = capsys.readouterr().err
    assert code == 2
    assert "resume-online-unsupported" in err
    assert not out.exists(), "a refused online resume creates no --out"


# --------------------------------------------------------------------------
# 7 — D1: a KiCad input is the same-stem pro/sch/pcb trio, not the entry alone
# --------------------------------------------------------------------------


def _kicad_project(
    root: Path,
    *,
    sch: bytes | None = b"(kicad_sch (version 20231120))",
    pcb: bytes | None = b"(kicad_pcb (version 20240108))",
) -> Path:
    """A minimal same-stem KiCad trio — no valid parse is needed for identities."""
    root.mkdir(parents=True, exist_ok=True)
    pro = root / "board.kicad_pro"
    pro.write_bytes(b'{"net_settings": {"classes": []}}')
    if sch is not None:
        pro.with_suffix(".kicad_sch").write_bytes(sch)
    if pcb is not None:
        pro.with_suffix(".kicad_pcb").write_bytes(pcb)
    return pro


def _flip_byte(path: Path) -> None:
    """Change one byte without changing the length (a real edit, not a re-export)."""
    data = path.read_bytes()
    path.write_bytes(bytes([data[0] ^ 0xFF]) + data[1:])


def _row_for(rows: list[dict], path: Path) -> dict:
    wanted = str(path.resolve()).replace("\\", "/")
    return [row for row in rows if row["path"] == wanted][0]


def _identity_args(project: Path) -> argparse.Namespace:
    return argparse.Namespace(
        file=str(project),
        library=str(SHELF),
        intent=None,
        interconnect=None,
        new_evidence=None,
        board=None,
    )


def test_kicad_input_identity_covers_every_sibling_byte(tmp_path):
    out = tmp_path / "out"
    pro = _kicad_project(tmp_path)
    sch, pcb = pro.with_suffix(".kicad_sch"), pro.with_suffix(".kicad_pcb")
    siblings = (pro, sch, pcb)

    row = cli._checkup_input_identity(pro, out)
    assert row is not None
    assert set(row) == {"path", "bytes", "sha256"}, "the manifest row stays closed"
    assert row["path"] == str(pro.resolve()).replace("\\", "/"), "path is the entry"
    assert row["bytes"] == sum(path.stat().st_size for path in siblings)
    assert row["sha256"] != hashlib.sha256(pro.read_bytes()).hexdigest(), (
        "hashing the .kicad_pro alone was D1: load_kicad reads the siblings"
    )

    # The same trio folds to one identity no matter which sibling names the input.
    for entry in siblings:
        assert cli._checkup_input_identity(entry, out)["sha256"] == row["sha256"]

    # Same-length edits: bytes stay put, the digest must move for each file.
    for path in siblings:
        before = cli._checkup_input_identity(pro, out)
        _flip_byte(path)
        after = cli._checkup_input_identity(pro, out)
        assert after["bytes"] == before["bytes"], path.name
        assert after["sha256"] != before["sha256"], path.name


def test_kicad_input_identity_changes_when_a_sibling_appears_or_is_absent(tmp_path):
    out = tmp_path / "out"
    without_sch = _kicad_project(tmp_path / "without_sch", sch=None)
    before = cli._checkup_input_identity(without_sch, out)
    assert before is not None

    # Appearing sibling: a new line in the fold, and its bytes in the total.
    without_sch.with_suffix(".kicad_sch").write_bytes(b"(kicad_sch)")
    after = cli._checkup_input_identity(without_sch, out)
    assert after["sha256"] != before["sha256"]
    assert after["bytes"] > before["bytes"]

    # Disappeared sibling: a pro+sch project is not the trio. Built without ever
    # deleting from the other directory, so the two identities are comparable.
    without_pcb = _kicad_project(tmp_path / "without_pcb", pcb=None)
    trio = _kicad_project(tmp_path / "trio")
    without_pcb_row = cli._checkup_input_identity(without_pcb, out)
    trio_row = cli._checkup_input_identity(trio, out)
    assert without_pcb_row["sha256"] != trio_row["sha256"]
    assert without_pcb_row["bytes"] < trio_row["bytes"]


def test_kicad_resume_and_strict_identity_move_together_on_sch_edit(tmp_path):
    out = tmp_path / "out"
    pro = _kicad_project(tmp_path)
    args = _identity_args(pro)

    resume_before = cli._checkup_resume_identity(args, out)
    strict_before = cli._checkup_strict_baseline(args, out)
    assert resume_before["input"] == _row_for(strict_before["inputs"], pro)
    assert strict_before["projectSha256"] == resume_before["input"]["sha256"]

    _flip_byte(pro.with_suffix(".kicad_sch"))

    resume_after = cli._checkup_resume_identity(args, out)
    strict_after = cli._checkup_strict_baseline(args, out)
    assert set(resume_after["input"]) == {"path", "bytes", "sha256"}
    assert resume_after["input"]["sha256"] != resume_before["input"]["sha256"]
    assert strict_after["projectSha256"] != strict_before["projectSha256"]
    assert (
        _row_for(strict_after["inputs"], pro)["sha256"]
        != _row_for(strict_before["inputs"], pro)["sha256"]
    ), "the prospective strict baseline must see the same change as resume"


def test_non_kicad_file_identity_is_still_the_plain_digest(tmp_path):
    data = b"not a kicad project, just bytes"
    project = tmp_path / "two.epro2"
    project.write_bytes(data)
    row = cli._checkup_input_identity(project, tmp_path / "out")
    assert row["bytes"] == len(data)
    assert row["sha256"] == hashlib.sha256(data).hexdigest()
