"""B04 — offline `checkup`'s durable progress and its interrupted partial.

Contract: ``tasks/large_project_b04_progress_partial.md``.

Every project here is **synthesised in the test** (a real ZIP with one ``.epru``
page stream), so no test reads an external real project and no test contacts a
daemon. What is pinned:

* a normal offline run leaves ``progress.json`` finished/completed with the
  review's own exit code (3 included) and ``report.json`` gains **no** key;
* an unusable input leaves ``progress.json`` failed/error and no report;
* a ``KeyboardInterrupt`` during the second board's rule walk returns 130,
  leaves ``progress.json`` aborted, and writes ``report.partial-<runId>.json``
  holding exactly the first board's evidence — never a full report, never the
  unreached board;
* the partial is not what ``review finalize`` signs as a delivery;
* the atomic write refuses to take the run down (a target that cannot be
  replaced leaves the ``.tmp`` sibling and the review still completes);
* a rerun gets its own run id and does not pick up (or duplicate) the previous
  run's units or partial;
* both engines' ``on_board`` observer is a **no-op by default**: the findings and
  the section are identical with and without it.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.model import (
    BoardModel,
    BoardRef,
    Component,
    Pin,
    ProjectModel,
)
from boardwise.engines import pcbreview as pcb_engine
from boardwise.engines import review as review_engine
from boardwise.engines.review import run_review
from boardwise.rules.base import Finding

SHELF = Path(__file__).resolve().parents[1] / "blocklib" / "parts.json"
BOARD_A = "board-a"
BOARD_B = "board-b"


# --------------------------------------------------------------------------
# synthetic archive: two boards, two pages, two PCB documents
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
        _record({"type": "CANVAS", "id": f"canvas-{uuid}"},
                {"originX": 0, "originY": 1000.0, "yAxisDirection": "up"}),
    ]


def _stream() -> str:
    records = [
        *_document("SCH_PAGE", "page-1", {"schematic": "sch-1", "title": "Page 1"}),
        *_document("SCH_PAGE", "page-2", {"schematic": "sch-2", "title": "Page 2"}),
        *_document("SCH", "sch-1", {"board": BOARD_A}),
        *_document("SCH", "sch-2", {"board": BOARD_B}),
        *_document("BOARD", BOARD_A, {"title": "Board A", "zIndex": 1}),
        *_document("BOARD", BOARD_B, {"title": "Board B", "zIndex": 2}),
        *_pcb("pcb-1", "PCB1", BOARD_A),
        *_pcb("pcb-2", "PCB2", BOARD_B),
    ]
    return "\n".join(records) + "\n"


def _archive(target: Path, stream: str) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
        archive.writestr("proj.epru", stream)
    target.write_bytes(buffer.getvalue())
    return target


def _run(path: Path, out: Path, *extra: str) -> tuple[int, dict | None, dict | None, Path]:
    code = cli.main(
        ["checkup", "--file", str(path), "--out", str(out), "--library", str(SHELF),
         *extra]
    )
    report_path = out / "report.json"
    report = (
        json.loads(report_path.read_text(encoding="utf-8"))
        if report_path.is_file()
        else None
    )
    progress_path = out / "progress.json"
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8"))
        if progress_path.is_file()
        else None
    )
    return code, report, progress, out


def _partials(out: Path) -> list[Path]:
    return sorted(out.glob("report.partial-*.json"))


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))


class _InterruptOnBoardB:
    """A rule that answers on Board A and stops the walk on Board B."""

    id = "test-b04-interrupt"
    title = "B04 interrupt probe"
    level = "WARN"
    source = "test"

    def check(self, model):
        if model.board.title == "Board B":
            raise KeyboardInterrupt("synthetic interrupt on Board B")
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message="Board A rule walk reached",
                level="WARN",
            )
        ]


class _Quiet:
    """One benign finding per board — enough to pin order and payload shape."""

    id = "test-b04-quiet"
    title = "B04 quiet probe"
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


# --------------------------------------------------------------------------
# 1 — a normal offline run
# --------------------------------------------------------------------------


def test_normal_run_leaves_finished_progress_and_adds_no_report_key(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"

    code, report, progress, _ = _run(project, out)

    assert code == 3, "two empty boards are incomplete, not a clean board"
    assert report is not None and report["schema"] == cli.CHECKUP_SCHEMA
    assert progress is not None
    assert progress["schema"] == cli.CHECKUP_PROGRESS_SCHEMA
    assert progress["scope"] == "offline-file"
    assert progress["status"] == "finished"
    assert progress["outcome"] == "completed"
    assert progress["exitCode"] == code == report["summary"]["exitCode"]
    assert progress["report"] == str(out / "report.json")
    assert progress["errors"] == []
    assert len(progress["runId"]) == 32
    assert "T" in progress["updatedAt"]
    assert "boardScopeRequested" not in progress, "no --board, no scope identity"
    assert {
        "report.json",
        "report.md",
        "board-report.md",
    } <= set(progress["completedArtifacts"])
    titles = [unit["title"] for unit in progress["units"]]
    assert titles[:2] == ["Board A", "Board B"], "one unit per schematic board"
    assert {"PCB1", "PCB2"} <= set(titles), "one unit per PCB document"
    assert all(unit["status"] == "completed" for unit in progress["units"])
    assert all(isinstance(unit["findingCount"], int) for unit in progress["units"])
    assert _partials(out) == [], "a completed run writes no partial"
    for forbidden in ("progress", "partial", "runId", "outcome"):
        assert forbidden not in report, f"report.json gained a {forbidden!r} key"


# --------------------------------------------------------------------------
# 2 — the input cannot be used
# --------------------------------------------------------------------------


def test_unusable_input_leaves_failed_progress_and_no_report(tmp_path):
    broken = tmp_path / "broken.epro2"
    broken.write_bytes(b"this is not a zip archive")
    out = tmp_path / "out"

    code, report, progress, _ = _run(broken, out)

    assert code == 2
    assert report is None and not (out / "report.json").exists()
    assert progress is not None
    assert progress["status"] == "failed"
    assert progress["outcome"] == "error"
    assert progress["exitCode"] == 2
    assert progress["currentStage"] == "model"
    assert progress["errors"], "the failure names its stage and reason"
    assert progress["errors"][0]["stage"] == "model"
    assert progress["units"] == []
    assert progress["completedArtifacts"] == []
    assert _partials(out) == [], "an input refusal is not an interruption"


# --------------------------------------------------------------------------
# 3 — KeyboardInterrupt while the second board is being walked
# --------------------------------------------------------------------------


def test_interrupt_returns_130_and_partial_holds_only_completed_units(
    tmp_path, monkeypatch
):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    monkeypatch.setattr(
        review_engine, "_rules_for", lambda intent: [_InterruptOnBoardB()]
    )

    code, report, progress, _ = _run(project, out)

    assert code == cli.CHECKUP_INTERRUPT_EXIT == 130
    assert report is None and not (out / "report.json").exists()
    partials = _partials(out)
    assert len(partials) == 1, "exactly one partial, named after this run"
    partial = json.loads(partials[0].read_text(encoding="utf-8"))

    assert progress is not None
    assert progress["status"] == "aborted"
    assert progress["outcome"] == "aborted"
    assert progress["exitCode"] == 130
    assert progress["currentStage"] == "rules"
    assert progress["report"] is None
    assert partials[0].name == f"report.partial-{progress['runId']}.json"
    assert progress["partial"] == str(partials[0])
    assert [unit["title"] for unit in progress["units"]] == ["Board A"]

    assert partial["schema"] == cli.CHECKUP_PARTIAL_SCHEMA
    assert partial["schema"] != cli.CHECKUP_SCHEMA
    assert partial["partial"] is True
    assert partial["runId"] == progress["runId"]
    assert partial["input"]["file"] == str(project)
    assert partial["input"]["present"] is True
    assert partial["interrupt"]["type"] == "KeyboardInterrupt"
    assert partial["interrupt"]["stage"] == "rules"
    assert [unit["title"] for unit in partial["units"]] == ["Board A"]
    assert "Board B" not in json.dumps(partial["units"], ensure_ascii=False)
    assert [finding["board"] for finding in partial["findings"]] == ["Board A"]
    assert partial["completion"]["verdict"] == "incomplete"
    assert partial["completion"]["incomplete"] is True
    assert partial["completion"]["complete"] is False
    assert partial["reportPresent"] is False
    assert partial["previousReport"] is False
    assert "boardScope" not in partial, "a default run states no board range"
    assert cli.CHECKUP_PARTIAL_SCHEMA in partial["note"]


def test_a_partial_is_not_a_delivery_finalize_will_sign(tmp_path, monkeypatch):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    monkeypatch.setattr(
        review_engine, "_rules_for", lambda intent: [_InterruptOnBoardB()]
    )
    assert _run(project, out)[0] == 130

    code = cli.main(["review", "finalize", "--out", str(out)])

    assert code != 0, "a partial cannot be finalized as a complete review"
    assert not (out / "finalize.json").exists()


def test_an_interrupted_explicit_scope_states_the_requested_range(
    tmp_path, monkeypatch
):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    monkeypatch.setattr(
        review_engine, "_rules_for", lambda intent: [_InterruptOnBoardB()]
    )

    code, report, progress, _ = _run(
        project, out, "--board", BOARD_A, "--board", BOARD_B
    )

    assert code == 130
    assert report is None
    assert progress is not None
    assert progress["boardScopeRequested"] == [BOARD_A, BOARD_B]
    assert [unit["title"] for unit in progress["units"]] == ["Board A"]
    partial = json.loads(_partials(out)[0].read_text(encoding="utf-8"))
    assert partial["boardScope"]["kind"] == "explicit"
    assert partial["boardScope"]["requested"] == [BOARD_A, BOARD_B]
    assert [unit["title"] for unit in partial["units"]] == ["Board A"]
    # The scope says what was *asked for*; the units say how far the walk got.
    assert "covered" not in partial["boardScope"]


def test_partial_never_claims_a_previous_runs_report(tmp_path, monkeypatch):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    first_code, first_report, _, _ = _run(project, out)
    assert first_code == 3 and first_report is not None
    assert (out / "report.json").is_file()

    monkeypatch.setattr(
        review_engine, "_rules_for", lambda intent: [_InterruptOnBoardB()]
    )
    code, report, progress, _ = _run(project, out)

    assert code == 130
    assert report is not None, "the earlier run's report is still on disk"
    partial = json.loads(_partials(out)[0].read_text(encoding="utf-8"))
    assert partial["reportPresent"] is False, "this run wrote no report"
    assert partial["previousReport"] is True
    assert progress is not None
    assert progress["report"] is None
    assert progress["completedArtifacts"] == []


def test_the_online_scope_writes_no_progress_at_all(tmp_path):
    """B04 is offline-only: an online run must not show a coverage it lacks."""
    out = tmp_path / "online-out"
    progress = cli._CheckupProgress(out, "", enabled=False)

    progress.stage("model")
    progress.board_done("schematic-board", "Board A", [])
    progress.finish(3, None)

    assert not out.exists() or not any(out.iterdir()), (
        "no progress.json, no temp file, nothing that could read as coverage"
    )


# --------------------------------------------------------------------------
# 4 — atomic write: a target that cannot be replaced is not a dead run
# --------------------------------------------------------------------------


def test_progress_write_failure_does_not_take_the_run_down(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    out.mkdir()
    # A directory where the atomic rename wants to land: `os.replace` cannot
    # succeed, so every progress write fails. The review must still finish.
    (out / "progress.json").mkdir()

    code, report, progress, _ = _run(project, out)

    assert code == 3
    assert report is not None and (out / "report.json").is_file()
    assert progress is None, "the target was never replaced"
    assert (out / "progress.json").is_dir()
    assert (out / "progress.json.tmp").is_file(), (
        "the failed atomic write leaves its sibling; B04 never deletes files"
    )


# --------------------------------------------------------------------------
# 5 — a rerun owns its run id and never absorbs the old partial
# --------------------------------------------------------------------------


def test_rerun_gets_a_new_run_id_and_does_not_reuse_the_old_partial(
    tmp_path, monkeypatch
):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    original = review_engine._rules_for
    monkeypatch.setattr(
        review_engine, "_rules_for", lambda intent: [_InterruptOnBoardB()]
    )
    first_code, _, first_progress, _ = _run(project, out)
    first_partials = _partials(out)
    assert first_code == 130 and len(first_partials) == 1

    monkeypatch.setattr(review_engine, "_rules_for", original)
    second_code, second_report, second_progress, _ = _run(project, out)

    assert second_code == 3
    assert second_report is not None
    assert second_progress is not None
    assert second_progress["runId"] != first_progress["runId"]
    assert second_progress["status"] == "finished"
    assert _partials(out) == first_partials, "the old partial is disclosed, not reused"
    titles = [unit["title"] for unit in second_progress["units"]]
    assert titles.count("Board A") == 1, "units belong to this run only"
    assert {"Board A", "Board B"} <= set(titles)


# --------------------------------------------------------------------------
# 6 — the engines' observer is a no-op by default
# --------------------------------------------------------------------------


def _project_model() -> ProjectModel:
    def board(uuid: str, title: str) -> BoardModel:
        return BoardModel(
            board=BoardRef(uuid=uuid, title=title),
            components={
                "R1": Component(
                    uid=f"u-{uuid}",
                    designator="R1",
                    pins=[Pin(number="1", name="1", net=f"NET-{uuid}")],
                )
            },
        )

    return ProjectModel(
        boards=[board(BOARD_A, "Board A"), board(BOARD_B, "Board B")]
    )


def test_run_review_default_observer_changes_nothing(monkeypatch):
    monkeypatch.setattr(review_engine, "_rules_for", lambda intent: [_Quiet()])
    model = _project_model()

    plain = run_review(model)
    seen: list[tuple[str, list[str]]] = []
    observed = run_review(
        model,
        on_board=lambda title, rows: seen.append(
            (title, [finding.rule_id for finding in rows])
        ),
    )

    assert [f.rule_id for f in observed] == [f.rule_id for f in plain]
    assert [f.board for f in observed] == [f.board for f in plain]
    assert seen == [
        ("Board A", ["test-b04-quiet"]),
        ("Board B", ["test-b04-quiet"]),
    ]


def test_pcb_units_mirror_the_completed_section(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"

    code, report, progress, _ = _run(project, out)

    assert code == 3
    section = report["pcb_review"]
    units = [unit for unit in progress["units"] if unit["kind"] == "pcb-board"]
    assert [unit["title"] for unit in units] == [
        entry["title"] for entry in section["boards"]
    ]
    assert [unit["findingCount"] for unit in units] == [
        len(entry["findings"]) for entry in section["boards"]
    ]
    assert [unit["kind"] for unit in progress["units"][:2]] == [
        "schematic-board",
        "schematic-board",
    ]


class _InterruptOnPcb2:
    """A PCB rule that stops the PCB walk on the second document."""

    id = "test-b04-pcb-interrupt"
    title = "B04 PCB interrupt probe"
    level = "WARN"
    source = "test"

    def check(self, ctx):
        if ctx.board_title == "PCB2":
            raise KeyboardInterrupt("synthetic interrupt on PCB2")
        return []


def test_an_interrupt_during_the_pcb_walk_keeps_the_completed_pcb(tmp_path, monkeypatch):
    project = _archive(tmp_path / "two.epro2", _stream())
    out = tmp_path / "out"
    monkeypatch.setattr(
        pcb_engine, "BUILTIN_PCB_RULES", [_InterruptOnPcb2()]
    )

    code, report, progress, _ = _run(project, out)

    assert code == 130
    assert report is None
    assert progress["currentStage"] == "pcb"
    titles = [unit["title"] for unit in progress["units"]]
    assert titles == ["Board A", "Board B", "PCB1"], (
        "both schematic boards and the first PCB completed; PCB2 never did"
    )
    partial = json.loads(_partials(out)[0].read_text(encoding="utf-8"))
    partial_titles = [unit["title"] for unit in partial["units"]]
    assert partial_titles == ["Board A", "Board B", "PCB1"]
    assert "PCB2" not in partial_titles
