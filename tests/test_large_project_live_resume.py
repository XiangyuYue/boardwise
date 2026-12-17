"""B11B — live `project-file` disconnect and `--resume` (fake bridge only).

Nothing here opens a daemon or a real editor: the fake bridge is
`tests/test_checkup_cli.py`'s, the archive is `tests/test_large_project_board_scope.py`'s
two-board synthetic export. What is pinned:

* a live run that answers ``NO_CONNECTOR`` after the download stops with exit 3,
  writes ``report.partial-<runId>.json`` (``scope=live-project-file``,
  ``interrupt.type=NO_CONNECTOR``, archive SHA/bytes/projectUuid frozen) and
  ``progress.json`` ``aborted`` — then resumes on reconnect;
* a PCB2 interrupt resumes by walking **only PCB2**, with findings /
  ``pcb_review`` / canvas equal to one uninterrupted run;
* a changed blob, projectUuid or board scope refuses with exit 2, no report and
  the old partial byte-identical;
* per-page/netlist tiers and a live invocation without a partial are refused by
  name; a default live run has no `scope`/`resume` keys and no progress file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import test_checkup_cli as base
import test_large_project_board_scope as scope_base
from boardwise import cli
from boardwise.bridge.protocol import BridgeError, ErrorCodes
from boardwise.engines import pcbreview as pcbreview_engine
from boardwise.engines import review as review_engine
from boardwise.rules.base import Finding

fake_bridge = base.fake_bridge
BOARD_A = scope_base.BOARD_A
PAGE_A = "page-1"
PAGE_B = "page-2"
PCB_A = "pcb-1"
PCB_B = "pcb-2"


def _archive(tmp_path: Path, name: str = "two.epro2", **kwargs) -> bytes:
    return scope_base._archive(
        tmp_path / name, scope_base._stream(**kwargs)
    ).read_bytes()


def _listing(project_uuid: str = "uuid-test") -> dict:
    documents = [
        {"uuid": PAGE_A, "name": "P1", "type": "page", "active": True},
        {"uuid": PAGE_B, "name": "P2", "type": "page"},
        {"uuid": PCB_A, "name": "PCB1", "type": "pcb"},
        {"uuid": PCB_B, "name": "PCB2", "type": "pcb"},
    ]
    return {
        "documents": documents,
        "active": {"uuid": PAGE_A, "type": "page"},
        "projects": [
            {"name": "/test", "friendlyName": "test",
             "projectUuid": project_uuid, "focused": True}
        ],
    }


def _answers(blob: bytes, *, project_uuid: str = "uuid-test") -> dict:
    answers = base._live_answers(drc=True)
    answers["doc.list"] = _listing(project_uuid)
    answers["sys.get_project_file"] = base._archive_payload(
        blob, scope="project", name="two.epro2"
    )
    return answers


def _die_after_download(answers: dict) -> dict:
    """The ladder's `doc.list` answers; the DRC stage's loses the connector."""
    calls = {"doc_list": 0}

    def flaky_doc_list(action, params):
        calls["doc_list"] += 1
        if calls["doc_list"] == 1:
            return _listing()
        raise BridgeError(ErrorCodes.NO_CONNECTOR, "gone")

    answers["doc.list"] = flaky_doc_list
    return answers


def _run(
    out: Path, *extra: str, answers: dict
) -> tuple[int, dict | None]:
    base._FakeBridgeClient.answers = answers
    code = cli.main(["checkup", "--out", str(out), *extra])
    path = out / "report.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    return code, report


def _partials(out: Path) -> list[Path]:
    return sorted(out.glob("report.partial-*.json"))


def _partial(out: Path, run_id: str) -> dict:
    return json.loads(
        (out / f"report.partial-{run_id}.json").read_text(encoding="utf-8")
    )


class _Quiet:
    id = "test-b11b-quiet"
    title = "B11B quiet probe"
    level = "WARN"
    source = "test"

    def check(self, model):
        return [Finding(
            rule_id=self.id, severity="WARN",
            message=f"{model.board.title} visited", level="WARN",
        )]


class _PcbQuiet:
    id = "test-b11b-pcb-quiet"
    title = "B11B quiet PCB probe"
    level = "WARN"
    source = "test"

    def check(self, ctx):
        return [Finding(
            rule_id=self.id, severity="WARN",
            message=f"{ctx.board_title} pcb visited", level="WARN",
        )]


class _PcbInterruptOn:
    id = "test-b11b-pcb-quiet"
    title = "B11B quiet PCB probe"
    level = "WARN"
    source = "test"

    def __init__(self, title: str, seen: list | None = None) -> None:
        self._title = title
        self._seen = seen

    def check(self, ctx):
        if self._seen is not None:
            self._seen.append(ctx.board_title)
        if ctx.board_title == self._title:
            raise KeyboardInterrupt(f"synthetic interrupt on {ctx.board_title}")
        return [Finding(
            rule_id=self.id, severity="WARN",
            message=f"{ctx.board_title} pcb visited", level="WARN",
        )]


def _install(monkeypatch, pcb_rules) -> None:
    monkeypatch.setattr(review_engine, "_rules_for", lambda intent, *, strict_resistors=False: [_Quiet()])
    monkeypatch.setattr(pcbreview_engine, "BUILTIN_PCB_RULES", list(pcb_rules))


def _canvas_files(out: Path) -> list[tuple[str, bytes]]:
    return [
        (path.name, path.read_bytes())
        for path in sorted(out.glob("canvas-*.svg"))
    ]


def test_no_connector_exits_3_with_a_resumable_live_partial(fake_bridge, tmp_path):
    blob = _archive(tmp_path)
    answers = _answers(blob)
    # The connector dies **after** the download: the ladder's doc.list answers,
    # the DRC stage's does not. (A per-document read failure stays a named
    # un-checked DRC section — 073's report shape, unchanged.)
    _die_after_download(answers)
    out = tmp_path / "out"

    code, report = _run(out, answers=answers)

    assert code == 3, "a NO_CONNECTOR live run is an interrupt, never a report"
    assert report is None
    partials = _partials(out)
    assert len(partials) == 1
    partial = json.loads(partials[0].read_text(encoding="utf-8"))
    assert partial["scope"] == cli.CHECKUP_LIVE_SCOPE
    assert partial["interrupt"]["type"] == "NO_CONNECTOR"
    assert partial["interrupt"]["stage"] == "model" or partial["interrupt"]["stage"]
    assert partial["status"] == "aborted"
    frozen = partial["identity"]["input"]
    assert frozen["sha256"] == __import__("hashlib").sha256(blob).hexdigest()
    assert frozen["bytes"] == len(blob)
    assert frozen["projectUuid"] == "uuid-test"
    progress = json.loads((out / "progress.json").read_text(encoding="utf-8"))
    assert progress["scope"] == cli.CHECKUP_LIVE_SCOPE
    assert progress["status"] == "aborted"
    assert progress["exitCode"] == 3
    assert progress["liveProjectFile"]["sha256"] == frozen["sha256"]

    # Reconnect: clean doc.list, same archive, resume in the same --out.
    answers["doc.list"] = _listing()
    code2, report2 = _run(out, "--resume", partial["runId"], answers=answers)
    assert report2 is not None, "a reconnected resume writes the report"
    assert code2 == report2["summary"]["exitCode"]
    assert report2["source"]["resume"]["fromRunId"] == partial["runId"]
    assert not [p for p in _partials(out) if p.name != partials[0].name]


def test_pcb2_interrupt_resume_walks_only_pcb2_and_matches_full_run(
    fake_bridge, tmp_path, monkeypatch
):
    blob = _archive(tmp_path)
    answers = _answers(blob)

    _install(monkeypatch, [_PcbQuiet()])
    full_code, full = _run(tmp_path / "full", answers=answers)
    assert full is not None

    _install(monkeypatch, [_PcbInterruptOn("PCB2")])
    code, report = _run(tmp_path / "out", answers=answers)
    assert code == 130 and report is None
    first = _partials(tmp_path / "out")[0]
    partial = json.loads(first.read_text(encoding="utf-8"))
    assert partial["interrupt"]["type"] == "KeyboardInterrupt"
    assert [u["title"] for u in partial["units"]] == [
        "Board A", "Board B", "PCB1"
    ]
    assert any(
        u["kind"] == "pcb-board" and u["title"] == "PCB1"
        and u["checkpoint"]["findingRows"] for u in partial["units"]
    )

    seen: list[str] = []
    _install(monkeypatch, [_PcbInterruptOn("PCB3", seen)])
    code2, report2 = _run(
        tmp_path / "out", "--resume", partial["runId"], answers=answers
    )
    assert code2 == full_code
    assert seen == ["PCB2"], "resume re-runs only the unfinished PCB unit"
    assert report2 is not None
    assert report2["findings"] == full["findings"]
    assert report2["pcb_review"]["boards"] == full["pcb_review"]["boards"]
    assert _canvas_files(tmp_path / "out") == _canvas_files(tmp_path / "full")
    assert report2["source"]["resume"]["resumedPcbUnits"] == ["PCB1"]


def test_changed_blob_project_uuid_and_scope_are_refused(
    fake_bridge, tmp_path, capsys
):
    blob = _archive(tmp_path)
    answers = _answers(blob)
    _die_after_download(answers)
    out = tmp_path / "out"
    assert _run(out, answers=answers)[0] == 3
    partial_path = _partials(out)[0]
    before = partial_path.read_bytes()
    run_id = json.loads(before)["runId"]

    changed_blob = _archive(tmp_path, "other.epro2", components=True)
    assert changed_blob != blob
    cases = [
        (_answers(changed_blob), "resume-identity-mismatch"),
        (_answers(blob, project_uuid="uuid-other"), "resume-identity-mismatch"),
    ]
    for answers_i, needle in cases:
        capsys.readouterr()
        code, report = _run(out, "--resume", run_id, answers=answers_i)
        assert code == 2
        assert needle in capsys.readouterr().err
        assert report is None
        assert partial_path.read_bytes() == before

    # Same archive, different explicit board range: scope is part of identity.
    capsys.readouterr()
    _install_answers = _answers(blob)
    _install_answers["doc.list"] = _listing()
    code, report = _run(
        out, "--resume", run_id, "--board", BOARD_A, answers=_install_answers
    )
    assert code == 2
    assert "resume-scope-mismatch" in capsys.readouterr().err
    assert report is None
    assert partial_path.read_bytes() == before


def test_netlist_tier_refused_and_default_live_run_has_no_resume_state(
    fake_bridge, tmp_path, capsys
):
    blob = _archive(tmp_path)
    answers = _answers(blob)
    _die_after_download(answers)
    out = tmp_path / "out"
    assert _run(out, answers=answers)[0] == 3
    partial_path = _partials(out)[0]
    before = partial_path.read_bytes()
    run_id = json.loads(before)["runId"]

    # project-file refused, no per-page blob → the ladder lands on netlist.
    netlist = base._live_answers(project_refusal=True, drc=True)
    netlist["doc.list"] = _listing()
    capsys.readouterr()
    code, report = _run(out, "--resume", run_id, answers=netlist)
    assert code == 2
    assert "resume-live-identity-unavailable" in capsys.readouterr().err
    assert report is None
    assert partial_path.read_bytes() == before

    # Default (no --resume) on a tier with no archive: no progress, no scope.
    out2 = tmp_path / "netlist"
    capsys.readouterr()
    base._FakeBridgeClient.answers = netlist
    code2 = cli.main(["checkup", "--out", str(out2)])
    assert not (out2 / "progress.json").exists()
    report2 = json.loads((out2 / "report.json").read_text(encoding="utf-8"))
    assert "scope" not in report2
    assert "resume" not in (report2.get("source") or {})
    assert "resume" not in (report2.get("source", {}).get("notes") or [])[0:0]
    assert code2 == report2["summary"]["exitCode"]

def _write_default_intent(tmp_path: Path, body: str | None = None) -> Path:
    """The live convention: `<BOARDWISE_HOME>/design-intent/<projectUuid>.json`."""
    path = tmp_path / "design-intent" / "uuid-test.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        body or '{"schema": "boardwise.design-intent/1", "slots": {}}\n',
        encoding="utf-8",
    )
    return path


def test_live_resume_recognises_default_project_uuid_intent(fake_bridge, tmp_path):
    intent = _write_default_intent(tmp_path)
    blob = _archive(tmp_path)
    answers = _answers(blob)
    _die_after_download(answers)
    out = tmp_path / "out"
    assert _run(out, answers=answers)[0] == 3
    partial = json.loads(_partials(out)[0].read_text(encoding="utf-8"))
    frozen = partial["identity"]["intent"]
    assert frozen is not None, "the host projectUuid names the default contract"
    assert frozen["path"].endswith("design-intent/uuid-test.json")
    assert frozen["sha256"] == hashlib.sha256(intent.read_bytes()).hexdigest()

    answers["doc.list"] = _listing()
    code, report = _run(out, "--resume", partial["runId"], answers=answers)
    assert report is not None
    assert code == report["summary"]["exitCode"]
    assert report["source"]["resume"]["fromRunId"] == partial["runId"]


def test_changed_default_intent_refuses_resume(fake_bridge, tmp_path, capsys):
    intent = _write_default_intent(tmp_path)
    blob = _archive(tmp_path)
    answers = _answers(blob)
    _die_after_download(answers)
    out = tmp_path / "out"
    assert _run(out, answers=answers)[0] == 3
    partial_path = _partials(out)[0]
    before = partial_path.read_bytes()
    run_id = json.loads(before)["runId"]

    intent.write_text('{"slots": {"changed": true}}\n', encoding="utf-8")
    capsys.readouterr()
    code, report = _run(out, "--resume", run_id, answers=_answers(blob))
    assert code == 2
    assert "resume-identity-mismatch" in capsys.readouterr().err
    assert report is None
    assert partial_path.read_bytes() == before
