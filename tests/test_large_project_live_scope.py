"""B11A — the live `checkup --board` scope on the project-file tier.

The editor is the fake bridge `tests/test_checkup_cli.py` established; the two
boards are the synthetic archive builder `tests/test_large_project_board_scope.py`
wrote for B02. Nothing here opens a daemon or reads a real project. What is
pinned, in order:

* selection keeps the selected board's model, findings, modules and **only** its
  page/PCB document — `doc.open` / `export.render` are asserted by uuid, so
  "the other page was read" is a failing test rather than a claim;
* the default (no `--board`) call order is unchanged and writes no `scope`;
* per-page / netlist tiers are refused by name (`board-unsupported-tier`) with
  no report; duplicate / unknown / ambiguous / uuid-less identities exit 2 and
  write nothing;
* a PCB document the archive links but `doc.list` does not list is a named
  missing DRC reading, not "the first board in the list".
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import test_checkup_cli as base
import test_large_project_board_scope as scope_base
from boardwise import cli

fake_bridge = base.fake_bridge
BOARD_A = scope_base.BOARD_A
BOARD_B = scope_base.BOARD_B
PAGE_A = "page-1"
PAGE_B = "page-2"
PCB_A = "pcb-1"
PCB_B = "pcb-2"


def _archive(tmp_path: Path, name: str = "two.epro2", **kwargs) -> bytes:
    path = scope_base._archive(tmp_path / name, scope_base._stream(**kwargs))
    return path.read_bytes()


def _listing(*, pages=(PAGE_A, PAGE_B), pcbs=(PCB_A, PCB_B)) -> dict:
    documents = [
        {"uuid": uuid, "name": uuid, "type": "page"} for uuid in pages
    ] + [{"uuid": uuid, "name": uuid, "type": "pcb"} for uuid in pcbs]
    if documents:
        documents[0]["active"] = True
    return {
        "documents": documents,
        "active": {"uuid": documents[0]["uuid"], "type": documents[0]["type"]}
        if documents else {},
        "projects": [
            {"name": "/test", "friendlyName": "test",
             "projectUuid": "uuid-test", "focused": True}
        ],
    }


def _good_answers(blob: bytes, *, listing: dict | None = None) -> dict:
    answers = base._live_answers(drc=True)
    answers["doc.list"] = _listing() if listing is None else listing
    answers["sys.get_project_file"] = base._archive_payload(
        blob, scope="project", name="two.epro2"
    )
    return answers


def _run(tmp_path: Path, *extra: str, answers: dict, name: str = "out"):
    base._FakeBridgeClient.answers = answers
    out = tmp_path / name
    code = cli.main(["checkup", "--out", str(out), *extra])
    report_path = out / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    return code, report, out


def _opened_uuids() -> list[str]:
    return [
        (params or {}).get("uuid")
        for action, params in base._FakeBridgeClient.history_pairs
        if action == "doc.open"
    ]


def test_selecting_a_reads_only_a_pages_and_a_pcb(fake_bridge, tmp_path):
    blob = _archive(tmp_path)
    code, report, _out = _run(
        tmp_path, "--board", BOARD_A, answers=_good_answers(blob), name="scope-a"
    )

    assert code == 3, "an explicit scope without ERROR is incomplete, never 0"
    scope = report["scope"]
    assert scope["kind"] == "explicit"
    assert scope["requested"] == [BOARD_A]
    assert [row["uuid"] for row in scope["covered"]] == [BOARD_A]
    assert scope["covered"][0]["pages"] == [PAGE_A]
    assert [row["uuid"] for row in scope["omitted"]["boards"]] == [BOARD_B]
    assert scope["projectComplete"] is False
    assert report["completion"]["verdict"] == "incomplete"
    assert [row["title"] for row in report["model"]["boards"]] == ["Board A"]
    assert [row["title"] for row in report["pcb_review"]["boards"]] == ["PCB1"]
    assert all("PCB2" not in json.dumps(row) for row in report["findings"])
    assert all("R2" not in json.dumps(row) for row in report["modules"])

    opened = _opened_uuids()
    assert PAGE_A in opened and PCB_A in opened
    assert PAGE_B not in opened and PCB_B not in opened
    rendered = [
        params for action, params in base._FakeBridgeClient.history_pairs
        if action == "export.render"
    ]
    assert len(rendered) == 1, rendered
    # Focus restore is the last open and it goes back to the page that was active.
    assert opened[-1] == PAGE_A


def test_default_live_run_is_whole_project_and_has_no_scope(fake_bridge, tmp_path):
    blob = _archive(tmp_path)
    code, report, _out = _run(tmp_path, answers=_good_answers(blob), name="default")

    assert report is not None
    assert "scope" not in report
    assert len(report["model"]["boards"]) == 2
    assert [row["title"] for row in report["pcb_review"]["boards"]] == ["PCB1", "PCB2"]
    opened = _opened_uuids()
    assert {PAGE_A, PAGE_B, PCB_A, PCB_B} <= set(opened)
    assert code == report["summary"]["exitCode"]


def test_per_page_tier_is_refused_by_name_and_writes_no_report(fake_bridge, tmp_path, capsys):
    # project-file refuses, per-page has no usable archive, so the ladder lands
    # on the netlist tier — a page model with no provable board identity.
    answers = base._live_answers(project_refusal=True, drc=True)
    answers["doc.list"] = _listing()
    base._FakeBridgeClient.answers = answers
    out = tmp_path / "per-page"
    code = cli.main(["checkup", "--board", BOARD_A, "--out", str(out)])
    err = capsys.readouterr().err

    assert code == 2
    assert "board-unsupported-tier" in err
    assert not (out / "report.json").exists()


def test_unknown_duplicate_and_ambiguous_values_exit_2_without_a_report(fake_bridge, tmp_path, capsys):
    blob = _archive(tmp_path)
    answers = _good_answers(blob)
    cases = [
        (["--board", "Board A"], "unknown-board"),
        (["--board", BOARD_A, "--board", BOARD_A], "duplicate-board-flag"),
    ]
    for extra, kind in cases:
        capsys.readouterr()
        out = tmp_path / f"out-{kind}"
        base._FakeBridgeClient.answers = answers
        code = cli.main(["checkup", "--out", str(out), *extra])
        assert code == 2, kind
        assert kind in capsys.readouterr().err
        assert not (out / "report.json").exists(), kind

    ambiguous = _archive(
        tmp_path, "ambiguous.epro2",
        pcbs=((PCB_A, "PCB1", BOARD_A), (PCB_B, "PCB2", BOARD_A)),
    )
    out = tmp_path / "out-ambiguous"
    base._FakeBridgeClient.answers = _good_answers(ambiguous)
    code = cli.main(["checkup", "--board", BOARD_A, "--out", str(out)])
    assert code == 2
    assert "ambiguous-pcb-link" in capsys.readouterr().err
    assert not (out / "report.json").exists()


def test_a_pcb_document_without_an_archive_uuid_is_refused_not_guessed(fake_bridge, tmp_path, capsys):
    blob = _archive(tmp_path, "nouuid.epro2", pcbs=(("", "PCB1", BOARD_A),))
    out = tmp_path / "out-nouuid"
    base._FakeBridgeClient.answers = _good_answers(blob)
    code = cli.main(["checkup", "--board", BOARD_A, "--out", str(out)])

    assert code == 2
    assert "pcb-unit-uuid-missing" in capsys.readouterr().err
    assert not (out / "report.json").exists()


def test_a_pcb_uuid_absent_from_doc_list_is_a_named_missing_reading(fake_bridge, tmp_path):
    blob = _archive(tmp_path)
    listing = _listing(pcbs=(PCB_B,))  # the selected board's pcb-1 is not listed
    code, report, _out = _run(
        tmp_path, "--board", BOARD_A,
        answers=_good_answers(blob, listing=listing), name="missing-pcb",
    )

    assert report is not None
    assert any(
        "所选板的 PCB 文档在 doc.list 里没有出现" in note
        for note in report["source"]["notes"]
    )
    # The archive still lets the PCB *review* run; only the host DRC reading is
    # absent, and `pcbDocuments` counts the selected units that were listed (0).
    assert report["drc"]["pcb"].get("documentsListed") == 0
    assert [row["title"] for row in report["pcb_review"]["boards"]] == ["PCB1"]
    assert PCB_B not in _opened_uuids()
