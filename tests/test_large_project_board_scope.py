"""B02B — the offline `checkup --file ... --board UUID` explicit scope.

Contract: ``tasks/large_project_b01_scope_contract.md`` §C1–§C6.
The projects here are **synthesised in the test** (a real ZIP with one `.epru`),
so nothing reads an external real project.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.interconnect import InterconnectContract, ProvenNetEdge
from boardwise.core.model import (
    BoardModel,
    BoardRef,
    Component,
    Net,
    NetInstance,
    Pin,
    ProjectModel,
)
from boardwise.engines.checkup import cross_board_net_section, render_report_markdown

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


def _symbol() -> list[str]:
    records = [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-1"}),
        _record({"type": "META", "id": "meta-sym-1"}, {"title": "R", "docType": "SYMBOL"}),
    ]
    for index, number in enumerate(("1", "2")):
        records.extend([
            _record({"type": "PIN", "id": f"pin-{index}"},
                    {"x": 0.0, "y": float(index) * 10.0, "zIndex": index + 1}),
            _record({"type": "ATTR", "id": f"pn-{index}"},
                    {"parentId": f"pin-{index}", "key": "Pin Number", "value": number}),
        ])
    return records


def _part(component_id: str, designator: str) -> list[str]:
    return [
        _record({"type": "COMPONENT", "id": component_id},
                {"partId": component_id, "x": 100.0, "y": 0.0, "rotation": 0, "zIndex": 5}),
        _record({"type": "ATTR", "id": f"{component_id}-d"},
                {"parentId": component_id, "key": "Designator", "value": designator}),
        _record({"type": "ATTR", "id": f"{component_id}-s"},
                {"parentId": component_id, "key": "Symbol", "value": "sym-1"}),
    ]


def _stream(
    *,
    boards: tuple[str, str] = (BOARD_A, BOARD_B),
    pcbs: tuple[tuple[str, str], ...] | None = None,
    orphan_page: bool = False,
    components: bool = False,
) -> str:
    records = [
        *_document("SCH_PAGE", "page-1", {"schematic": "sch-1", "title": "Page 1"}),
    ]
    if components:
        records.extend(_part("inst-1", "R1"))
    records.extend([
        *_document("SCH_PAGE", "page-2", {"schematic": "sch-2", "title": "Page 2"}),
    ])
    if components:
        records.extend(_part("inst-2", "R2"))
    if orphan_page:
        # A page the container declares but no SCH/BOARD chain owns (two boards,
        # so it is not folded into a single implicit one).
        records.extend(
            _document("SCH_PAGE", "page-3", {"schematic": "sch-3", "title": "Page 3"})
        )
    if components:
        records.extend(_symbol())
    records.extend([
        *_document("SCH", "sch-1", {"board": boards[0]}),
        *_document("SCH", "sch-2", {"board": boards[1]}),
        *_document("BOARD", boards[0], {"title": "Board A", "zIndex": 1}),
        *_document("BOARD", boards[1], {"title": "Board B", "zIndex": 2}),
    ])
    # B02C: only ``None`` means "use the default two documents". An explicit
    # empty tuple is a declared "no PCB documents" snapshot, not a request for
    # the defaults — `pcbs or default` used to make that case silently review
    # two PCBs the test said did not exist.
    default_pcbs = (("pcb-1", "PCB1", boards[0]), ("pcb-2", "PCB2", boards[1]))
    for uuid, title, board in (default_pcbs if pcbs is None else pcbs):
        records.extend(_pcb(uuid, title, board))
    return "\n".join(records) + "\n"


def _archive(target: Path, stream: str) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
        archive.writestr("proj.epru", stream)
    target.write_bytes(buffer.getvalue())
    return target


def _run(tmp_path: Path, path: Path, *extra: str, name: str = "out") -> tuple[int, dict | None, Path, str]:
    out = tmp_path / name
    code = cli.main(
        ["checkup", "--file", str(path), "--out", str(out),
         "--library", str(SHELF), *extra]
    )
    report_path = out / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    return code, report, out, ""


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))


# --------------------------------------------------------------------------
# C6.1 / C6.3 / C6.11 — selection, order, full-selection
# --------------------------------------------------------------------------


def test_one_board_scopes_findings_modules_and_pcb_and_exits_3(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())

    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="one")

    assert code == 3, "explicit scope without ERROR must not exit 0"
    assert report is not None
    scope = report["scope"]
    assert scope["kind"] == "explicit"
    assert scope["requested"] == [BOARD_A]
    assert [row["uuid"] for row in scope["covered"]] == [BOARD_A]
    assert scope["covered"][0]["pages"] == ["page-1"]
    assert scope["covered"][0]["pagesAttributed"] is True
    assert [row["uuid"] for row in scope["omitted"]["boards"]] == [BOARD_B]
    assert scope["omitted"]["boards"][0]["pages"] == ["page-2"]
    assert scope["projectComplete"] is False
    assert report["completion"]["verdict"] == "incomplete"
    assert any("显式板级范围" in why for why in report["completion"]["verdictWhy"])
    # The selected board only — no b2 page, no b2 PCB.
    assert [b["title"] for b in report["model"]["boards"]] == ["Board A"]
    assert [b["title"] for b in (report.get("pcb_review") or {}).get("boards", [])] == ["PCB1"]
    assert all(f.get("board") != "PCB2" for f in report["findings"])


def test_a_board_b_part_and_module_never_reach_the_selected_report(tmp_path):
    """The exclusion is not vacuous: both boards carry a part, only R1 is read.

    This snapshot has no PCB documents, so the PCB rule walk cannot run; the
    schematic-side footprint rule may still flag R1, which is why the exit code is
    not the point here — the point is that R2 never reaches the model, the
    datasheet worklist or a module row.
    """
    project = _archive(tmp_path / "parts.epro2", _stream(components=True, pcbs=()))

    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="parts")

    assert code in (1, 3)
    assert report["model"]["designators"] == ["R1"]
    assert "R2" not in json.dumps(report["model"])
    assert [row.get("designator") for row in report["unreviewed_parts"]] == ["R1"]
    assert "R2" not in json.dumps(report["unreviewed_parts"])
    assert all("R2" not in json.dumps(module) for module in report["modules"])


def test_an_unowned_page_is_disclosed_not_guessed_to_a_board():
    model = ProjectModel(boards=[
        BoardModel(board=BoardRef(uuid=BOARD_A, title="Board A", page_uuids=("page-1",))),
        BoardModel(board=BoardRef(uuid=BOARD_B, title="Board B", page_uuids=("page-2",))),
    ])
    attribution = {
        "page-1": {"title": "Page 1"},
        "page-2": {"title": "Page 2"},
        "page-x": {"title": "Loose"},
    }

    _selected, scope = cli._explicit_board_scope([BOARD_A], model, attribution)

    assert scope["omitted"]["unownedPages"] == [
        {"pageUuid": "page-x", "title": "Loose"}
    ]
    assert "page-x" not in json.dumps(scope["covered"])


def test_the_default_run_has_no_scope_key(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())

    code, report, _out, _ = _run(tmp_path, project, name="default")

    assert report is not None
    assert "scope" not in report
    assert len(report["model"]["boards"]) == 2
    assert code == report["summary"]["exitCode"]


def test_selecting_every_board_is_still_incomplete_and_exit_3(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))

    code, report, _out, _ = _run(
        tmp_path, project, "--board", BOARD_A, "--board", BOARD_B, name="both"
    )

    assert report["scope"]["requested"] == [BOARD_A, BOARD_B]
    assert report["scope"]["omitted"]["boards"] == []
    assert report["scope"]["complete"] is True
    assert report["scope"]["projectComplete"] is False
    assert report["completion"]["verdict"] == "incomplete"
    assert code == 3, "full selection is not the whole project and never exit 0"


# --------------------------------------------------------------------------
# C6.4 / C6.5 / C6.10 — the refusals
# --------------------------------------------------------------------------


def test_blank_unknown_and_duplicate_values_are_refused_by_kind(tmp_path, capsys):
    project = _archive(tmp_path / "two.epro2", _stream())

    cases = [
        (["--board", "   "], "empty-board-flag"),
        (["--board", "Board A"], "unknown-board"),
        (["--board", BOARD_A, "--board", BOARD_A], "duplicate-board-flag"),
    ]
    for extra, kind in cases:
        capsys.readouterr()
        out = tmp_path / f"out-{kind}"
        code = cli.main(
            ["checkup", "--file", str(project), "--out", str(out),
             "--library", str(SHELF), *extra]
        )
        err = capsys.readouterr().err
        assert code == 2, kind
        assert kind in err, f"{kind} must be named on stderr, got: {err}"
        assert not (out / "report.json").exists(), f"{kind} wrote a report"


def test_an_implicit_single_board_project_is_not_addressable(tmp_path):
    implicit = "\n".join(
        [
            *_document("SCH_PAGE", "page-1", {"title": "Page 1"}),
            *_document("SCH_PAGE", "page-2", {"title": "Page 2"}),
        ]
    ) + "\n"
    project = _archive(tmp_path / "implicit.epro2", implicit)

    code, report, out, _ = _run(tmp_path, project, "--board", "any", name="implicit")

    assert code == 2
    assert report is None


def test_online_board_reaches_the_tier_ladder(tmp_path, capsys, monkeypatch):
    """B11A supersedes B02B's pre-flight refusal: the ladder must be asked.

    The tier is what decides whether a board identity is provable, so `--board`
    reaches `_load_model_online`; with no model the run is "cannot be stated"
    (exit 3) and still writes no report. The named tier refusal itself is pinned
    in `test_large_project_live_scope.py`.
    """
    reached: list[bool] = []

    def _no_model(*_args, **_kwargs):
        reached.append(True)
        return None

    monkeypatch.setattr(cli, "_load_model_online", _no_model)
    out = tmp_path / "online"
    code = cli.main(
        ["checkup", "--board", BOARD_A, "--out", str(out)]
    )
    err = capsys.readouterr().err

    assert reached == [True]
    assert code == 3
    assert "board-unsupported-online" not in err
    assert not (out / "report.json").exists()


# --------------------------------------------------------------------------
# C6.7 — PCB units
# --------------------------------------------------------------------------


def test_an_unlinked_pcb_is_disclosed_and_never_reviewed(tmp_path):
    project = _archive(
        tmp_path / "unlinked.epro2",
        _stream(pcbs=(("pcb-1", "PCB1", BOARD_A), ("pcb-2", "PCB2", ""))),
    )

    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="unlinked")

    assert code == 3
    assert report["scope"]["omitted"]["pcbUnlinked"] == [{"title": "PCB2", "boardUuid": ""}]
    assert [b["title"] for b in report["pcb_review"]["boards"]] == ["PCB1"]


def test_two_pcb_documents_linking_one_board_are_refused(tmp_path, capsys):
    project = _archive(
        tmp_path / "ambiguous.epro2",
        _stream(pcbs=(("pcb-1", "PCB1", BOARD_A), ("pcb-2", "PCB2", BOARD_A))),
    )

    out = tmp_path / "ambiguous"
    code = cli.main(
        ["checkup", "--file", str(project), "--out", str(out),
         "--library", str(SHELF), "--board", BOARD_A]
    )
    err = capsys.readouterr().err

    assert code == 2
    assert "ambiguous-pcb-link" in err
    assert not (out / "report.json").exists()


# --------------------------------------------------------------------------
# C6.8 — cross-board declarations only where both ends are in scope
# --------------------------------------------------------------------------


def _model_with_shared_net() -> ProjectModel:
    def board(uuid: str, title: str, designator: str, net: str) -> BoardModel:
        return BoardModel(
            board=BoardRef(uuid=uuid, title=title),
            components={designator: Component(
                uid=f"u-{designator}", designator=designator,
                pins=[Pin(number="1", name="1", net=net)],
            )},
        )

    return ProjectModel(boards=[
        board(BOARD_A, "Board A", "RA", "MOTA"),
        board(BOARD_B, "Board B", "RB", "MOTA"),
    ])


def test_cross_board_declaration_outside_the_scope_is_not_evaluated():
    model = _model_with_shared_net()
    edge = ProvenNetEdge(
        NetInstance(BOARD_A, "MOTA"), NetInstance(BOARD_B, "MOTA")
    )
    contract = InterconnectContract(edges=(edge,))

    section = cross_board_net_section(model, interconnect=contract, board_uuids={BOARD_A})

    assert section["declared"] == 1
    assert section["evaluated"] == 0
    assert section["notEvaluated"] == 1
    assert section["provenCount"] == 0
    assert section["proven"] == []
    assert [b["uuid"] for b in section["boards"]] == [BOARD_A]


# --------------------------------------------------------------------------
# the derived model keeps the project's own data (C5)
# --------------------------------------------------------------------------


def test_a_declared_page_missing_from_attribution_is_missing_and_incomplete():
    model = ProjectModel(boards=[
        BoardModel(board=BoardRef(
            uuid=BOARD_A, title="Board A", page_uuids=("page-1", "lost")
        )),
        BoardModel(board=BoardRef(
            uuid=BOARD_B, title="Board B", page_uuids=("page-2",)
        )),
    ])

    selected, scope = cli._explicit_board_scope(
        [BOARD_A], model, {"page-1": {"title": "Page 1"}, "page-2": {"title": "Page 2"}}
    )

    assert selected[0] is model.boards[0]
    assert scope["covered"][0]["pages"] == ["page-1"]
    assert scope["missing"]["pages"] == [{
        "uuid": BOARD_A,
        "pageUuid": "lost",
        "reason": "page-not-in-attribution",
    }]
    assert scope["complete"] is False
    assert scope["projectComplete"] is False


def test_the_scoped_model_keeps_the_board_object_and_welds_nothing():
    first = BoardModel(
        board=BoardRef(uuid=BOARD_A, title="Board A", page_uuids=("pa",)),
        cross_board_designators={"U1": ["Board A", "Board B"]},
    )
    second = BoardModel(board=BoardRef(uuid=BOARD_B, title="Board B", page_uuids=("pb",)))
    model = ProjectModel(boards=[first, second], source="s.epru", project_raw={"keep": 1})

    scoped = cli._board_scope_model(model, [first])

    assert scoped.boards[0] is first, "identity, not a copy — cross-page data survives"
    assert scoped.boards[0].cross_board_designators == {"U1": ["Board A", "Board B"]}
    assert scoped.cross_board_net_instances() == {}, "no cross-board weld by name"
    assert scoped.source == "s.epru" and scoped.project_raw == {"keep": 1}


# --------------------------------------------------------------------------
# B02C — the explicit scope survives every re-gate (triage / need-datasheet)
# --------------------------------------------------------------------------


def _scope_whys(report: dict) -> list[str]:
    return [
        why
        for why in (report["completion"].get("verdictWhy") or [])
        if "显式板级范围" in why
    ]


def _assert_scope_gate(report: dict, *, expected_complete: bool, expected_exit: int) -> None:
    """B01 §C4 after a recomputation: one reason, never a whole-project pass.

    Read from the rebuilt `completion` rather than from the clause the first run
    happened to write, so a re-gate that dropped the fact fails here.
    """
    scope = report["scope"]
    assert scope["projectComplete"] is False
    assert scope["complete"] is expected_complete
    completion = report["completion"]
    assert completion["verdict"] == "incomplete"
    reasons = _scope_whys(report)
    assert len(reasons) == 1, f"scope reason must appear exactly once, got {reasons}"
    assert completion.get("explicitScopeClause") == reasons[0]
    assert "显式板级范围（所选范围，非整工程）" in report["summary"]["conclusion"]
    assert report["summary"]["exitCode"] == expected_exit


def test_scope_gate_survives_warning_triage_regate(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))

    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="triage")
    assert code == 3
    # B02C's generator fix: `pcbs=()` really means no PCB documents.
    assert "pcb_review" not in report
    assert report["scope"]["complete"] is True
    before = _scope_whys(report)
    assert len(before) == 1

    for _ in range(2):
        cli._apply_warning_triage(report, list(report.get("warning_triage") or []))
        _assert_scope_gate(report, expected_complete=True, expected_exit=3)
        assert _scope_whys(report) == before, "a re-gate must not rewrite the reason"


def test_scope_gate_survives_needs_datasheet_regate_when_scope_is_incomplete(
    tmp_path, monkeypatch
):
    # Drop the page attribution: the selected board's declared page is then
    # missing, so scope.complete=false while the project is still not complete.
    monkeypatch.setattr(cli, "page_attribution_from_archive", lambda _path: {})
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))

    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="needs")
    assert code == 3
    assert report["scope"]["complete"] is False
    assert report["scope"]["missing"]["pages"]
    before = _scope_whys(report)
    assert len(before) == 1

    for _ in range(2):
        cli._apply_needs_datasheet(report, list(report.get("needs_datasheet") or []))
        _assert_scope_gate(report, expected_complete=False, expected_exit=3)
        assert _scope_whys(report) == before


def test_an_error_keeps_exit_1_while_the_scope_gate_stays_incomplete(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))
    code, report, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="error")
    assert code == 3
    # The re-gate's own input is the summary the run wrote; inject the host's
    # error count so the ERROR priority is exercised without a second fixture.
    report["summary"]["errorCount"] = 1
    report["summary"]["errors"] = [{"source": "host", "message": "injected"}]
    report["summary"]["exitCode"] = 1

    cli._apply_warning_triage(report, list(report.get("warning_triage") or []))

    _assert_scope_gate(report, expected_complete=True, expected_exit=1)
    assert any("1 项 ERROR" in why for why in report["completion"]["verdictWhy"])
    assert "1 项 ERROR" in report["summary"]["conclusion"]
    before = _scope_whys(report)
    cli._apply_warning_triage(report, list(report.get("warning_triage") or []))
    assert _scope_whys(report) == before
    assert report["summary"]["exitCode"] == 1


def test_the_default_regate_is_unchanged_and_gains_no_scope_fields(tmp_path):
    project = _archive(tmp_path / "two.epro2", _stream())

    _code, report, _out, _ = _run(tmp_path, project, name="default-regate")
    assert "scope" not in report
    keys = set(report["completion"])
    verdict = report["completion"]["verdict"]
    why = list(report["completion"]["verdictWhy"])
    counts = dict(report["completion"]["scope"])
    conclusion = report["summary"]["conclusion"]
    exit_code = report["summary"]["exitCode"]

    for _ in range(2):
        cli._apply_warning_triage(report, list(report.get("warning_triage") or []))
        assert set(report["completion"]) == keys
        assert "scope" not in report
        assert "explicitScope" not in report["completion"]
        assert "explicitScopeClause" not in report["completion"]
        assert report["completion"]["verdict"] == verdict
        assert report["completion"]["verdictWhy"] == why
        assert report["completion"]["scope"] == counts
        assert report["summary"]["conclusion"] == conclusion
        assert report["summary"]["exitCode"] == exit_code


# --------------------------------------------------------------------------
# B02D — the remaining §C6 negatives: a real orphan page, an ambiguous uuid,
# the file-declared interconnect, the NC ERROR and the Markdown range line
# --------------------------------------------------------------------------

NC_FIXTURE = (
    Path(__file__).resolve().parents[1] / "reviewsets" / "injected" / "nc-pin-grounded.epro2"
)
NC_BOARD = "545d73493d913ad1"


def test_a_real_orphan_page_is_disclosed_and_never_counted_as_a_board(tmp_path):
    """The parser's own empty-uuid ``unattached`` group is not a page owner (§C6).

    ``_stream(orphan_page=True)`` declares ``page-3`` with no ``SCH`` document, so
    the real partition (two boards, one dangling page) puts it in the
    ``unattached`` group. ``owned`` used to be built from *every* board's
    ``page_uuids``, so that group counted as an owner: ``unownedPages`` stayed
    empty and a ``uuid: ""`` board block appeared in ``omitted.boards``.
    """
    project = _archive(tmp_path / "orphan.epro2", _stream(orphan_page=True, pcbs=()))

    code, report, out, _ = _run(tmp_path, project, "--board", BOARD_A, name="orphan")

    assert code == 3
    scope = report["scope"]
    assert scope["omitted"]["unownedPages"] == [{"pageUuid": "page-3", "title": "Page 3"}]
    assert [row["uuid"] for row in scope["omitted"]["boards"]] == [BOARD_B]
    assert all(row["uuid"] for row in scope["omitted"]["boards"]), "no empty-uuid board row"
    assert [row["pages"] for row in scope["covered"]] == [["page-1"]]
    # Not guessed to the selected board, and not reviewed either.
    assert "page-3" not in json.dumps(scope["covered"])
    assert [b["title"] for b in report["model"]["boards"]] == ["Board A"]
    assert "page-3" not in json.dumps(report["model"])
    # ...and the reader is told in the report they actually open.
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "显式板级范围（所选范围，非整工程）" in md
    assert "`scope.complete` 只说明请求单元读取完整" in md
    assert "无归属页 1 个" in md


def test_two_boards_with_one_uuid_are_refused_by_name_before_any_report(
    tmp_path, capsys, monkeypatch
):
    """``ambiguous-board-uuid`` reaches the CLI, not only the helper (§C6).

    The parser keys a board by its uuid, so a duplicate has to come from the model
    the resolver reads — hence the monkeypatch. What is under test is the refusal
    ``checkup`` prints and the report it must not leave behind; the helper's own
    five kinds keep their existing tests untouched.
    """
    project = _archive(tmp_path / "two.epro2", _stream())
    read: list[str] = []

    def _duplicate_uuid_model(path, **_kwargs):
        read.append(str(path))
        return (
            ProjectModel(boards=[
                BoardModel(board=BoardRef(
                    uuid=BOARD_A, title="Board A", page_uuids=("page-1",)
                )),
                BoardModel(board=BoardRef(
                    uuid=BOARD_A, title="Board A (copy)", page_uuids=("page-2",)
                )),
            ]),
            None,
        )

    monkeypatch.setattr(cli, "_load_model", _duplicate_uuid_model)
    out = tmp_path / "ambiguous-uuid"
    code = cli.main(
        ["checkup", "--file", str(project), "--out", str(out),
         "--library", str(SHELF), "--board", BOARD_A]
    )
    err = capsys.readouterr().err

    assert read, "the model reader ran — the refusal is the resolver's, not the parser's"
    assert code == 2
    assert "ambiguous-board-uuid" in err
    assert "2 boards carry uuid" in err
    assert not (out / "report.json").exists()


def _mota_project() -> ProjectModel:
    """Two addressable boards that share one net name (``MOTA``), written directly.

    Built here rather than read from a file so the CLI-level question — what the
    *scope* does to a declaration — is not entangled with a container's writing.
    """

    def board(uuid: str, title: str, designator: str) -> BoardModel:
        return BoardModel(
            board=BoardRef(uuid=uuid, title=title),
            nets={"MOTA": Net(name="MOTA")},
            components={
                designator: Component(
                    uid=f"u-{designator}", designator=designator, footprint="0603",
                    pins=[Pin(number="1", name="1", net="MOTA")],
                )
            },
        )

    return ProjectModel(boards=[
        board(BOARD_A, "Board A", "RA"),
        board(BOARD_B, "Board B", "RB"),
    ])


def _declaration(tmp_path: Path) -> Path:
    """A real declaration file, read by the real ``load_interconnect``."""
    payload = {
        "interconnectVersion": 1,
        "edges": [{
            "from": {"boardUuid": BOARD_A, "net": "MOTA"},
            "to": {"boardUuid": BOARD_B, "net": "MOTA"},
            "declaredBy": "engineer",
            "note": "CN2 线束",
        }],
    }
    target = tmp_path / "interconnect.json"
    target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return target


def test_a_declaration_is_not_evaluated_when_one_end_is_out_of_scope(tmp_path, monkeypatch):
    # No PCB documents: the PCB-side consistency rule is not this test's subject
    # (it has its own C6.7 cases), and a foreign PCB would inject its own ERROR.
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))
    declaration = _declaration(tmp_path)
    monkeypatch.setattr(cli, "_load_model", lambda _path, **_kwargs: (_mota_project(), None))

    code, report, _out, _ = _run(
        tmp_path, project, "--board", BOARD_A, "--interconnect", str(declaration),
        name="decl-one",
    )

    assert code == 3
    section = report["source"]["crossBoardNets"]
    assert (section["declared"], section["evaluated"], section["notEvaluated"]) == (1, 0, 1)
    assert section["provenCount"] == 0
    assert section["proven"] == []
    assert [b["uuid"] for b in section["boards"]] == [BOARD_A]
    # Disclosed by index — never re-read as "not connected".
    assert report["scope"]["omitted"]["crossBoardNets"] == [
        {"index": 0, "reason": "board-not-selected"}
    ]
    # No weld: the reviewed model carries the selected board only.
    assert [b["title"] for b in report["model"]["boards"]] == ["Board A"]
    assert section["count"] == 0 and section["nets"] == []
    note = section["note"]
    assert "所选板范围内没有可判定的跨板网组" in note
    assert "未声明或未求值" in note
    assert "已检查：没有网名被多于一块板使用" not in note


def test_a_declaration_is_evaluated_only_when_both_ends_are_selected(tmp_path, monkeypatch):
    project = _archive(tmp_path / "two.epro2", _stream())
    declaration = _declaration(tmp_path)
    monkeypatch.setattr(cli, "_load_model", lambda _path, **_kwargs: (_mota_project(), None))

    _code, report, _out, _ = _run(
        tmp_path, project, "--board", BOARD_A, "--board", BOARD_B,
        "--interconnect", str(declaration), name="decl-both",
    )

    section = report["source"]["crossBoardNets"]
    assert (section["declared"], section["evaluated"], section["notEvaluated"]) == (1, 1, 0)
    assert section["provenCount"] == 1
    assert section["proven"][0]["merged"] is False
    assert section["proven"][0]["from"]["netName"] == "MOTA"
    assert report["scope"]["omitted"]["crossBoardNets"] == []
    # The same-named group stays E0/unproven even though a declaration names it.
    assert section["count"] == 1
    assert section["nets"][0]["evidenceLevel"] == "E0"
    assert section["nets"][0]["reason"] == "welded-by-name"
    assert section["nets"][0]["merged"] is False


def test_a_same_named_net_is_not_welded_by_the_scope_either(tmp_path, monkeypatch):
    """A name two boards share stays a question: no declaration, no weld (§C5/§C6)."""
    project = _archive(tmp_path / "two.epro2", _stream())
    monkeypatch.setattr(cli, "_load_model", lambda _path, **_kwargs: (_mota_project(), None))

    _code, only_a, _out, _ = _run(tmp_path, project, "--board", BOARD_A, name="net-a")
    # No declaration, and one board in scope: there is no cross-board question to
    # describe, so the channel is **absent** rather than a zeroed placeholder — a
    # weld by name is never even reachable here.
    assert "crossBoardNets" not in only_a["source"]
    assert [b["title"] for b in only_a["model"]["boards"]] == ["Board A"]

    _code, both, _out, _ = _run(
        tmp_path, project, "--board", BOARD_A, "--board", BOARD_B, name="net-both"
    )
    section_both = both["source"]["crossBoardNets"]
    assert section_both["count"] == 1
    row = section_both["nets"][0]
    assert row["name"] == "MOTA"
    assert row["evidenceLevel"] == "E0" and row["merged"] is False
    assert {instance["boardUuid"] for instance in row["instances"]} == {BOARD_A, BOARD_B}
    assert "provenCount" not in section_both


def test_the_nc_error_survives_an_explicit_scope_and_keeps_exit_1(tmp_path):
    """The one real synthetic fixture: scoping must not talk an ERROR down (§C6)."""
    code, report, _out, _ = _run(tmp_path, NC_FIXTURE, "--board", NC_BOARD, name="nc")

    assert code == 1, "an ERROR in the selected board keeps exit 1 under a scope"
    assert report["scope"]["requested"] == [NC_BOARD]
    assert report["scope"]["projectComplete"] is False
    assert report["scope"]["omitted"]["unownedPages"] == []
    nc = [f for f in report["findings"] if f["rule_id"] == "conn-nc-and-must-connect"]
    assert len(nc) == 1 and nc[0]["severity"] == "ERROR"
    assert report["summary"]["exitCode"] == 1
    assert report["completion"]["verdict"] == "incomplete"
    assert any("1 项 ERROR" in why for why in report["completion"]["verdictWhy"])


def test_the_range_line_survives_a_regate_rewrite(tmp_path):
    """A re-gate that rewrites ``report.md`` must still carry the range conclusion."""
    project = _archive(tmp_path / "two.epro2", _stream(pcbs=()))

    code, report, out, _ = _run(tmp_path, project, "--board", BOARD_A, name="md")
    assert code == 3
    before = (out / "report.md").read_text(encoding="utf-8")
    assert "**显式板级范围（所选范围，非整工程）**" in before
    assert "`scope.complete` 只说明请求单元读取完整" in before

    for _ in range(2):
        cli._apply_warning_triage(report, list(report.get("warning_triage") or []))
        (out / "report.md").write_text(render_report_markdown(report), encoding="utf-8")
        after = (out / "report.md").read_text(encoding="utf-8")
        assert "显式板级范围（所选范围，非整工程）" in after
        assert "`scope.complete` 只说明请求单元读取完整" in after
        assert "显式板级范围（所选范围，非整工程）：1 块板已审" in report["summary"]["conclusion"]
        assert report["summary"]["exitCode"] == 3

# --------------------------------------------------------------------------
# C6.9 -- an unproven net stays UNKNOWN inside the scope (never OK, never ERROR)
# --------------------------------------------------------------------------

NRST_NET = "NRST_NET"
UNPROVEN_PAGES = ("pa", "pb")


def _controller_board(
    uuid: str, title: str, designator: str, *, unproven: dict[str, tuple[str, ...]]
) -> BoardModel:
    """A controller whose reset pin sits alone on its own net.

    Four ``P<port><n>`` pins are what the architecture walk already reads as a
    controller, and the reset pin is read off its **name** -- so this board needs
    no shelf entry, and the reading under test is the net-membership refusal, not
    a datasheet lookup.
    """
    pins = [
        Pin(number="1", name="PA0", net="PA0"),
        Pin(number="2", name="PA1", net="PA1"),
        Pin(number="3", name="PA2", net="PA2"),
        Pin(number="4", name="PB0", net="PB0"),
        Pin(number="7", name="PG10-NRST", net=NRST_NET),
    ]
    component = Component(uid=f"u-{designator}", designator=designator, pins=pins)
    return BoardModel(
        board=BoardRef(uuid=uuid, title=title),
        components={designator: component},
        nets={pin.net: Net(pin.net, [(designator, pin.number)]) for pin in pins},
        unproven_nets=dict(unproven),
    )


def _two_controller_boards() -> ProjectModel:
    return ProjectModel(boards=[
        _controller_board(BOARD_A, "Board A", "U1", unproven={NRST_NET: UNPROVEN_PAGES}),
        _controller_board(BOARD_B, "Board B", "U2", unproven={}),
    ])


def test_an_unproven_net_stays_unknown_under_the_scope(tmp_path, monkeypatch):
    """B01 §C6.9: a net this reading welded by name may not be concluded on.

    ``--board`` narrows *which* board is reviewed; it does not make the reading
    able to attribute a page to that board. So the reset-pin row -- which reads
    who else sits on the net -- stays UNKNOWN on the selected board, and the
    other board's controller is never even in the model. Both halves are pinned:
    the row's own state (a ``VIOLATION``/``WARN`` before issue #19) and the
    report row a reader sees (``INFO``, never promoted or dropped). The control
    at the end proves the UNKNOWN comes from the unproven channel rather than
    from "a controller with a reset pin": with the same net *proven* the very
    same board concludes ``VIOLATION``/``WARN``.
    """
    from boardwise.rules.archclosure import NrstClosure

    project = _two_controller_boards()
    monkeypatch.setattr(cli, "_load_model", lambda _path, **_kwargs: (project, None))
    archive = _archive(tmp_path / "two.epro2", _stream(pcbs=()))

    code, report, _out, _ = _run(tmp_path, archive, "--board", BOARD_A, name="unknown")

    # 1) the state itself, through the scoped model the CLI reviews.
    scoped = cli._board_scope_model(project, [project.boards[0]])
    rows = NrstClosure(library=None)._rows(scoped.boards[0])
    assert len(rows) == 1, rows
    outcome, severity = rows[0]
    assert outcome.rule_id == "arch-nrst-closure"
    assert outcome.state == "UNKNOWN", "a welded net may not be concluded on either way"
    assert severity == "INFO", "withheld is neither a WARN nor an ERROR"
    assert NRST_NET in outcome.message and "(pa, pb)" in outcome.message
    assert "cannot be established" in outcome.message
    assert "agreement by name is not a verified connection" in outcome.missing_fact

    # 2) the same board with the same net *proven* concludes -- the cause is the
    #    unproven channel, not the shape of the board.
    proven = _controller_board(BOARD_A, "Board A", "U1", unproven={})
    proven_rows = NrstClosure(library=None)._rows(proven)
    assert len(proven_rows) == 1
    proven_outcome, proven_severity = proven_rows[0]
    assert (proven_outcome.state, proven_severity) == ("VIOLATION", "WARN")

    # 3) what a reader of the report sees: one withheld row, on this board only,
    #    and the other board's part never reaches the selected model.
    assert code == 3
    assert report["scope"]["requested"] == [BOARD_A]
    withheld = [f for f in report["findings"] if f["rule_id"] == "arch-nrst-closure"]
    assert len(withheld) == 1, withheld
    row = withheld[0]
    assert row["board"] == "Board A"
    assert row["severity"] == "INFO", "neither promoted to ERROR nor demoted to silence"
    assert NRST_NET in row["message"] and "cannot be established" in row["message"]
    assert [b["title"] for b in report["model"]["boards"]] == ["Board A"]
    assert "U2" not in json.dumps(report["findings"], ensure_ascii=False), (
        "the out-of-scope board must not contribute a row"
    )
