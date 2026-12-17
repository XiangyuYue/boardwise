"""068A1: one supplied gap limit, anonymous V4 archives, no report or editor."""

from __future__ import annotations

import io
import json
import math
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core import measuremath
from boardwise.core.geometry import BoardGeometry, PadGeometry, PourShape
from boardwise.engines import pcbreview

SOURCE = "企业表 v1 / 第 7 行（示例）"


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_RUST_REVIEW", "off")


def _record(kind, identifier, **body):
    return json.dumps({"type": kind, "id": identifier}) + "||" + json.dumps(body) + "|"


def _header(n=1, kind="PCB"):
    return [
        _record("DOCHEAD", "doc", docType=kind, uuid=f"doc-{n}", editVersion="4.1.60"),
        _record("META", "META", title="synthetic", board=f"board-{n}"),
    ]


def _track(identifier, net, layer, y):
    return _record("LINE", identifier, netName=net, layerId=layer,
                   startX=0, startY=y, endX=200, endY=y, width=10)


def _board(tmp_path, *records, kind="PCB") -> Path:
    target = tmp_path / "sample.epro2"
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
        archive.writestr("sample.epru", "\n".join([*_header(kind=kind), *records]) + "\n")
    return target


def _flat_board(tmp_path, *extra, y=110):
    # Two 10 mil tracks, normally 110 mil centre to centre: 100 mil = 2.54 mm.
    return _board(tmp_path, _track("ta", "A", 1, 0), _track("tb", "B", 1, y), *extra)


def _row(**changes):
    return {
        "schema": "boardwise.safetyGap/1", "source": SOURCE,
        "groupA": ["A"], "groupB": ["B"], "minimumMm": 2, **changes,
    }


def _table(tmp_path, doc=None) -> Path:
    path = tmp_path / "table.json"
    if doc is None:
        doc = _row()
    text = doc if isinstance(doc, str) else json.dumps(doc, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return path


def _run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(["review", *map(str, argv)])
    return code, out.getvalue(), err.getvalue()


def _gap(board, table, *extra):
    return _run(board, "--safety-gap", table, *extra)


def _query(board, expected_code, **changes):
    code, out, err = _gap(board, _table(board.parent, _row(**changes)))
    assert code == expected_code, (err, out)
    return json.loads(out)


def _refused(result):
    code, out, err = result
    assert code == 2 and out == ""
    assert "--safety-gap" in err


def test_boundary_equality_passes_and_the_next_step_fails(tmp_path):
    board = _flat_board(tmp_path)
    [check] = _query(board, 0, minimumMm=2.54)["checks"]
    assert check["status"] == "pass"
    assert (check["distanceMil"], check["distanceMm"]) == (100, 2.54)
    result = _query(board, 1, minimumMm=2.55)
    assert result["checks"][0]["status"] == "fail"
    assert result["summary"] == {"pass": 0, "fail": 1, "unknown": 0}


@pytest.mark.parametrize("limit,code", [
    (math.nextafter(0.0762, 0), 0), (0.0762, 0), (math.nextafter(0.0762, math.inf), 1),
])
def test_three_mil_conversion_has_no_epsilon(tmp_path, limit, code):
    [check] = _query(_flat_board(tmp_path, y=13), code, minimumMm=limit)["checks"]
    assert (check["distanceMil"], check["distanceMm"]) == (3, 0.0762)
    assert check["status"] == ("fail" if code else "pass")


def test_cross_layer_neighbour_does_not_measure_the_gap(tmp_path):
    board = _flat_board(tmp_path, _track("tb_other_layer", "B", 2, 0))
    [check] = _query(board, 0, minimumMm=2.54)["checks"]
    assert check["status"] == "pass" and check["distanceMil"] == 100
    assert check["sharedLayerIds"] == [1] and check["reasons"] == []


def test_document_is_the_closed_safety_gap_contract(tmp_path):
    result = _query(_flat_board(tmp_path), 0)
    assert set(result) == {"schema", "scope", "source", "board", "minimumMm",
                           "checks", "summary", "limitations"}
    assert result["schema"] == "boardwise.safetyGapResult/1"
    assert result["scope"] == "same-layer-copper-gap"
    assert result["source"] == SOURCE and result["minimumMm"] == 2
    assert result["board"] == {"title": "synthetic", "boardUuid": "board-1"}
    assert all(s in " ".join(result["limitations"]) for s in ("非空气间隙", "非爬电", "不作整机"))
    assert result["summary"] == {"pass": 1, "fail": 0, "unknown": 0}
    assert result["checks"] == [{
        "netA": "A", "netB": "B", "status": "pass", "distanceMil": 100, "distanceMm": 2.54,
        "sharedLayerIds": [1], "elementA": "track ta on layer 1",
        "elementB": "track tb on layer 1", "reasons": [],
    }]


def test_checks_run_group_a_outer_group_b_inner_in_order(tmp_path):
    board = _board(tmp_path, _track("a1", "A1", 1, 0), _track("a2", "A2", 1, 1000),
                   _track("b1", "B1", 1, 110), _track("b2", "B2", 1, 900))
    result = _query(board, 0, groupA=["A2", "A1"], groupB=["B2", "B1"])
    assert [(c["netA"], c["netB"], c["distanceMil"]) for c in result["checks"]] == [
        ("A2", "B2", 90), ("A2", "B1", 880), ("A1", "B2", 890), ("A1", "B1", 100),
    ]
    assert result["summary"] == {"pass": 4, "fail": 0, "unknown": 0}


@pytest.mark.parametrize("records", [(), (_track("ta", "A", 1, 0), _track("tb", "B", 2, 0))],
                         ids=["no-copper", "projection-only"])
def test_no_shared_copper_is_unknown_not_a_refusal(tmp_path, records):
    [check] = _query(_board(tmp_path, *records), 3)["checks"]
    assert check["status"] == "unknown" and check["reasons"]
    assert check["distanceMil"] is check["distanceMm"] is None
    assert check["elementA"] is check["elementB"] is None
    assert check["sharedLayerIds"] == []


def test_a_shortfall_survives_an_unknown_and_unknown_alone_exits_three(tmp_path):
    board = _flat_board(tmp_path)
    low = _query(board, 3, groupB=["B", "MISSING"])
    assert low["summary"] == {"pass": 1, "fail": 0, "unknown": 1}
    assert [c["status"] for c in low["checks"]] == ["pass", "unknown"]
    high = _query(board, 1, groupB=["B", "MISSING"], minimumMm=3)
    assert high["summary"] == {"pass": 0, "fail": 1, "unknown": 1}
    assert [c["status"] for c in high["checks"]] == ["fail", "unknown"]


def test_unmeasured_arc_is_unknown_and_a_known_shortfall_still_fails(tmp_path):
    arc = _record("ARC", "arc_a", netName="A", layerId=1, startX=0, startY=-400,
                  endX=100, endY=-400, angle=90, width=10)
    board = _flat_board(tmp_path, arc, _track("tc", "C", 1, 8))
    result = _query(board, 1, groupB=["B", "C"])
    far, overlap = result["checks"]
    assert far["status"] == "unknown" and far["distanceMil"] == 100
    assert "ARC" in " ".join(far["reasons"])
    assert overlap["status"] == "fail" and overlap["distanceMil"] == 0
    assert result["summary"] == {"pass": 0, "fail": 1, "unknown": 1}


@pytest.mark.parametrize("extra,reason", [
    ('{"type":"LINE","id":"tc2"}||{"netName":"B",|', "malformed"),
    (_track("tu", "B", -1, 0), "unknown copper layer"),
])
def test_incomplete_copper_never_proves_a_pass(tmp_path, extra, reason):
    board = _flat_board(tmp_path, extra)
    for limit, code, status in [(2, 3, "unknown"), (3, 1, "fail")]:
        [check] = _query(board, code, minimumMm=limit)["checks"]
        assert check["distanceMm"] == 2.54 and check["status"] == status
        assert reason in " ".join(check["reasons"])


def test_same_component_pads_count_but_a_pour_outline_is_not_copper(tmp_path, monkeypatch):
    pads = [PadGeometry(id=net, component="U1", pin_number=str(i), net=net, x=i * 110,
                        width=10, height=10, shape="RECT", effective_layer_ids=[1])
            for i, net in enumerate("AB", start=1)]
    geometry = BoardGeometry(pads=pads)
    monkeypatch.setattr(pcbreview, "review_units", lambda _: [("board", "1", lambda: geometry, None)])
    board = _board(tmp_path)
    assert _query(board, 0)["checks"][0]["distanceMil"] == 100
    outline = PourShape(id="p", net="A", layer_id=1, kind="pour",
                        points=[(220, 0), (230, 0), (220, 10)])
    geometry = BoardGeometry(pads=pads, pours=[outline])
    [check] = _query(board, 3)["checks"]
    assert check["status"] == "unknown" and check["distanceMil"] == 100
    assert "pour" in " ".join(check["reasons"])


@pytest.mark.parametrize("kind", ["two", "duplicate", "schematic", "broken"])
def test_only_one_offline_pcb_is_accepted(tmp_path, kind):
    if kind == "broken":
        board = tmp_path / "broken.epro2"
        board.write_bytes(b"not a zip archive\n")
    elif kind == "schematic":
        board = _board(tmp_path, kind="SCH")
    else:
        board = _board(tmp_path, _track("ta", "A", 1, 0), *_header(2 if kind == "two" else 1),
                       _track("tb", "B", 1, 110))
    _refused(_gap(board, _table(tmp_path)))


def test_json_path_is_created_and_stdout_stays_empty(tmp_path):
    board, table, target = _flat_board(tmp_path), _table(tmp_path), tmp_path / "gap.json"
    code, out, err = _gap(board, table, "--json", target)
    assert code == 0 and out == "", err
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["schema"] == "boardwise.safetyGapResult/1"
    assert payload["summary"] == {"pass": 1, "fail": 0, "unknown": 0}
    code, out, err = _gap(board, table, "--json", "-")
    assert code == 0 and json.loads(out) == payload, err


@pytest.mark.parametrize("name", [
    "REPORT.json", "progress.json", "run.json", "run-diff.json", "finalize.json", "report.partial-1.json",
])
def test_new_output_cannot_claim_a_reserved_name(tmp_path, name):
    target = tmp_path / name
    _refused(_gap(_flat_board(tmp_path), _table(tmp_path), "--json", target))
    assert not target.exists()


def test_json_path_cannot_overwrite_a_file_or_target_a_directory(tmp_path):
    board, table = _flat_board(tmp_path), _table(tmp_path)
    _refused(_gap(board, table, "--json", tmp_path))
    report, other = tmp_path / "report.json", tmp_path / "other.json"
    for path in (report, other):
        path.write_bytes(b'{"old":true}')
    for path in (board, table, report, other):
        before = path.read_bytes()
        _refused(_gap(board, table, "--json", path))
        assert path.read_bytes() == before


@pytest.mark.parametrize("extra", [
    ["--view", "pcb"], ["--strict-partial"], ["--live"], ["--latest"],
    ["--interconnect", ""], ["--out", "unused"], ["--safety-gap", "second.json"],
])
def test_review_owned_options_are_refused_beside_the_query(tmp_path, extra):
    _refused(_gap(_flat_board(tmp_path), _table(tmp_path), *extra))


def test_markdown_and_finalize_are_refused_and_write_nothing(tmp_path):
    table, md, folder = _table(tmp_path), tmp_path / "report.md", tmp_path / "review-dir"
    _refused(_gap(_flat_board(tmp_path), table, "--md", md))
    _refused(_gap("finalize", table, "--out", folder))
    assert not md.exists() and not folder.exists()


def test_plain_pcb_review_is_unchanged_by_the_new_flag(tmp_path):
    code, out, err = _run(_flat_board(tmp_path), "--view", "pcb")
    assert code == 0, err
    assert out.strip() and "safetyGap" not in out


@pytest.mark.parametrize("document", [
    _row(note="extra"), {k: v for k, v in _row().items() if k != "source"},
    _row(schema="boardwise.safetyGap/2"), _row(source="   "), _row(groupA=[]),
    _row(groupB=[1]), _row(groupA=["A", "A"]), _row(groupB=["A"]), _row(groupB=[" "]),
    _row(minimumMm=True), _row(minimumMm=0), _row(minimumMm=-2), _row(minimumMm="2"),
    '{"schema":"boardwise.safetyGap/1","source":"s","groupA":["A"],"groupB":["B"],"minimumMm":1e999}',
    '{"schema":"boardwise.safetyGap/1","source":"s","source":"t","groupA":["A"],"groupB":["B"],"minimumMm":2}',
], ids=["extra", "missing-source", "schema", "blank-source", "empty-group", "non-string-net",
        "duplicate-net", "overlap", "blank-net", "boolean", "zero", "negative", "string",
        "infinite", "duplicate-key"])
def test_table_shape_is_enforced_as_an_input_refusal(tmp_path, document):
    _refused(_gap(_flat_board(tmp_path), _table(tmp_path, document)))


def test_group_product_over_the_batch_limit_is_refused(tmp_path):
    side = math.isqrt(measuremath.MAX_OUTPUT_QUERIES) + 1
    row = _row(groupA=[f"A{i}" for i in range(side)], groupB=[f"B{i}" for i in range(side)])
    assert len(row["groupA"]) * len(row["groupB"]) > measuremath.MAX_OUTPUT_QUERIES
    _refused(_gap(_flat_board(tmp_path), _table(tmp_path, row)))
