"""068Q2b span cases: eleven native samples, each one stated field away.

Q2a measured *whether* pour copper joins two ends.  Q2b asks the vertical half
of the same question: a via joins the layers its barrel reaches, so what
happens when **one** via's ``unusedInnerLayers`` changes?  These tests pin the
eleven controls in ``tools/review_quality_068_span_cases.py``:

1. **The writer's contract** — eleven names, fixed order, ``.epro2`` files.
2. **Byte reproducibility** — two directories, identical bytes, fixed member
   date and member set, so a SHA-256 is a usable control.
3. **One stated variable per case** — the raw ``.epru`` line diff against the
   case's own baseline (``reach``, ``skip`` or ``track``) is exactly the
   record(s) that variable touches.
4. **The layer fields themselves** — the four copper layers at physical order
   1 / 15 / 16 / 2 with explicit ``zIndex``, inner copper typed ``SIGNAL``
   (``INNER`` is not a copper type in this repository and ``PLANE`` carries an
   unrelated path disclosure), and the via/pour fields the cases vary.
5. **The production readings, on the shipped parsers** — ``parse_epro2`` reads
   the same layers; ``measure.via_layers`` subtracts exactly the *valid* inner
   id and keeps an invalid one while disclosing it; ``pcb net-path`` flips
   ``CONNECTED`` → ``NOT_PROVEN`` when only V1's reach changes, and escalates
   to ``INDETERMINATE`` when the declaration is one the reading refuses.
6. **Same layer / cross layer / missing evidence** — the fill-aware reading
   (Q2a's ``query_return``, called as a library, not re-implemented here) says
   ``fill_dependent`` only when the two terminals share an island *through the
   inner-layer copper the vias reach*, and ``not_proven`` when they do not.

Nothing here imports the batch's own analysis modules; the only boardwise
imports are the public parser, the measurement readers and the CLI.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.measure import _pad_key, read_stackup, via_layers
from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068_return_query import query_return
from tools.review_quality_068_span_cases import CASE_NAMES, write_span_cases

#: The four-copper stackup every case states explicitly.  ``copper_layers`` is
#: id-sorted; ``Z_ORDER`` is the fabrication order, which is what ``zIndex``
#: states and what makes 15/16 inner while 2 is the bottom face.
COPPER = (1, 2, 15, 16)
COPPER_NO_PHYS = (1, 2, 16)
Z_ORDER = (1, 15, 16, 2)
Z_INDEX = {1: 1000, 15: 1002, 16: 1004, 2: 9000}
LAYER_TYPES = {1: "TOP", 15: "SIGNAL", 16: "SIGNAL", 2: "BOTTOM"}
FIXED_MEMBER_DATE = (2020, 1, 1, 0, 0, 0)
NET = "GND"
POURED_ID = '["POURED","pour-region-1"]'
TEN = 10.0

#: Each case's baseline: the board its one variable is stated against.
BASELINE = {
    "reach": None,
    "skip": "reach",
    "skip_other": "reach",
    "same": "skip",
    "outer": "reach",
    "unknown": "reach",
    "no_phys": "reach",
    "region": "reach",
    "short": "reach",
    "track": "reach",
    "track_skip": "track",
}


@pytest.fixture(scope="module")
def cases(tmp_path_factory) -> dict[str, Path]:
    return write_span_cases(tmp_path_factory.mktemp("span") / "pcb")


# ---------------------------------------------------------------------------
# an independent reader of the archive's raw records
# ---------------------------------------------------------------------------
def _records(path: Path) -> list[dict]:
    """Decode ``{envelope}||{body}|`` lines without any boardwise parser."""
    with zipfile.ZipFile(path) as archive:
        members = [i for i in archive.infolist() if i.filename.endswith(".epru")]
        assert len(members) == 1, [i.filename for i in members]
        text = archive.read(members[0]).decode("utf-8-sig")
    rows: list[dict] = []
    document: str | None = None
    for line in text.split("\n"):
        if not line:
            continue
        head, separator, body_text = line.rpartition("||")
        assert separator, f"not an .epru record: {line!r}"
        assert body_text.endswith("|"), line
        body_json = body_text[:-1]
        envelope = json.loads(head)
        body = json.loads(body_json) if body_json else None
        if envelope.get("type") == "DOCHEAD":
            document = str((body or {}).get("docType"))
        rows.append(
            {
                "document": document,
                "type": envelope.get("type"),
                "id": envelope.get("id"),
                "body": body,
            }
        )
    return rows


def _canonical_rows(path: Path) -> Counter:
    return Counter(
        json.dumps(
            [row["document"], row["type"], row["id"], row["body"]],
            sort_keys=True,
            ensure_ascii=False,
        )
        for row in _records(path)
    )


def _diff(base: Path, derived: Path) -> tuple[Counter, Counter]:
    a, b = _canonical_rows(base), _canonical_rows(derived)
    return a - b, b - a


def _body_of(row_text: str) -> dict:
    return json.loads(row_text)[3]


def _type_of(row_text: str) -> tuple:
    return tuple(json.loads(row_text)[1:3])


def _by_type(path: Path, record_type: str) -> list[dict]:
    return [row for row in _records(path) if row["type"] == record_type]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _points(path: list) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    pending: list[float] = []
    for item in path:
        if isinstance(item, str):
            continue
        pending.append(float(item))
        if len(pending) == 2:
            out.append((pending[0], pending[1]))
            pending = []
    return out


def _bbox(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [x for x, _y in points]
    ys = [y for _x, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def _net_path(source: Path) -> tuple[int, dict]:
    """Run the shipped command; return its exit code and JSON report."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(
            ["pcb", "net-path", str(source), "--from", "J1.1", "--to", "J2.1"]
        )
    assert err.getvalue() == "", err.getvalue()
    return code, json.loads(out.getvalue())


# ---------------------------------------------------------------------------
# 1. the writer's contract
# ---------------------------------------------------------------------------
def test_writer_returns_the_eleven_cases_in_the_fixed_order(tmp_path: Path) -> None:
    directory = tmp_path / "out" / "inputs" / "pcb"
    assert not directory.exists()

    paths = write_span_cases(directory)

    assert tuple(paths) == CASE_NAMES
    assert CASE_NAMES == (
        "reach",
        "skip",
        "skip_other",
        "same",
        "outer",
        "unknown",
        "no_phys",
        "region",
        "short",
        "track",
        "track_skip",
    )
    for name in CASE_NAMES:
        target = paths[name]
        assert target.is_file(), (name, target)
        assert target.parent == directory
        assert target.suffix == ".epro2"


# ---------------------------------------------------------------------------
# 2. byte reproducibility
# ---------------------------------------------------------------------------
def test_all_eleven_are_byte_identical_in_two_directories(tmp_path: Path) -> None:
    first = write_span_cases(tmp_path / "a" / "pcb")
    second = write_span_cases(tmp_path / "b" / "deeper" / "pcb")

    for name in CASE_NAMES:
        assert first[name].read_bytes() == second[name].read_bytes(), name
        assert _sha256(first[name]) == _sha256(second[name]), name
        with zipfile.ZipFile(first[name]) as archive:
            assert [info.filename for info in archive.infolist()] == [
                "project2.json",
                "board.epru",
            ], name
            for info in archive.infolist():
                assert info.date_time == FIXED_MEMBER_DATE, (name, info.filename)
                assert info.compress_type == zipfile.ZIP_STORED, (name, info.filename)


# ---------------------------------------------------------------------------
# 3. the layer table: physical order, copper types, explicit zIndex
# ---------------------------------------------------------------------------
def test_every_case_declares_four_copper_layers_in_physical_order(
    cases: dict[str, Path],
) -> None:
    for name in CASE_NAMES:
        declared = {
            json.loads(row["id"])[1]: (row["body"]["layerName"], row["body"]["layerType"])
            for row in _by_type(cases[name], "LAYER")
        }
        assert declared == {
            1: ("Top Layer", "TOP"),
            15: ("Inner1", "SIGNAL"),
            16: ("Inner2", "SIGNAL"),
            2: ("Bottom Layer", "BOTTOM"),
        }, name

        phys = {
            json.loads(row["id"])[1]: row["body"]["zIndex"]
            for row in _by_type(cases[name], "LAYER_PHYS")
        }
        expected = dict(Z_INDEX)
        if name == "no_phys":
            expected.pop(15)
        assert phys == expected, name
        assert sorted(phys, key=phys.get) == [
            layer_id for layer_id in Z_ORDER if layer_id in phys
        ], name

        board = parse_epro2(str(cases[name]))
        # The parser reads the same copper set and the same physical order,
        # with inner copper typed SIGNAL (``INNER`` is not a copper type).
        copper = tuple(info.layer_id for info in read_stackup(board).copper_layers)
        assert copper == (COPPER if name != "no_phys" else COPPER_NO_PHYS), name
        for layer_id in copper:
            assert board.layer(layer_id).is_copper, (name, layer_id)
        if name != "no_phys":
            assert {board.layer(i).layer_type for i in (15, 16)} == {"SIGNAL"}
        else:
            # The LAYER table still declares 15 as copper; only the stackup row
            # is gone, which is what makes it non-copper to every reader.
            assert board.layer(15).is_copper
            assert 15 not in copper


# ---------------------------------------------------------------------------
# 4. the stated baseline: reach
# ---------------------------------------------------------------------------
def test_reach_is_the_stated_baseline(cases: dict[str, Path]) -> None:
    board = parse_epro2(str(cases["reach"]))

    assert [via.id for via in board.vias] == ["via-v1", "via-v2"]
    assert [(via.x, via.y) for via in board.vias] == [(100.0, 0.0), (200.0, 0.0)]
    for via in board.vias:
        assert (via.net, via.hole_diameter, via.via_diameter) == (NET, 10.0, 24.0)
        assert via.via_type == "THROUGH"
        assert via.unused_inner_layers == []
        assert via_layers(board, via) == list(COPPER)

    top_tracks = [track for track in board.tracks if track.layer_id == 1]
    assert [(t.start.x, t.end.x, t.width, t.net) for t in top_tracks] == [
        (0.0, 100.0, 20.0, NET),
        (200.0, 300.0, 20.0, NET),
    ]

    poured = next(shape for shape in board.pours if shape.kind == "poured")
    assert poured.poured_from == "pour-region-1"
    assert (poured.net, poured.layer_id) == (NET, 15)
    assert {(p.x, p.y) for p in poured.points} == {
        (70.0, -30.0), (230.0, -30.0), (230.0, 30.0), (70.0, 30.0),
    }

    pads = {_pad_key(pad) for pad in board.pads if pad.net == NET}
    assert pads == {"J1.1", "J2.1"}
    assert [(pad.center.x, pad.center.y) for pad in board.pads] == [
        (0.0, 0.0),
        (300.0, 0.0),
    ]


# ---------------------------------------------------------------------------
# 5. one stated variable per case (raw record diff against its baseline)
# ---------------------------------------------------------------------------
def test_skip_changes_only_v1s_unused_layer(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["skip"])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _type_of(old) == _type_of(new) == ("VIA", "via-v1")
    assert "unusedInnerLayers" not in _body_of(old)
    assert _body_of(new)["unusedInnerLayers"] == [15]

    board = parse_epro2(str(cases["skip"]))
    v1 = next(via for via in board.vias if via.id == "via-v1")
    v2 = next(via for via in board.vias if via.id == "via-v2")
    assert v1.unused_inner_layers == [15]
    # Only the declared inner layer leaves the barrel; both faces stay.
    assert via_layers(board, v1) == [1, 2, 16]
    assert via_layers(board, v2) == list(COPPER)


def test_skip_other_names_only_the_other_inner_layer(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["skip_other"])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (new,) = added
    assert _type_of(new) == ("VIA", "via-v1")
    assert _body_of(new)["unusedInnerLayers"] == [16]

    board = parse_epro2(str(cases["skip_other"]))
    v1 = next(via for via in board.vias if via.id == "via-v1")
    # 15 is still reached: only the id the record names is subtracted.
    assert via_layers(board, v1) == [1, 2, 15]


def test_same_moves_only_the_pour_layer(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["skip"], cases["same"])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _type_of(old) == _type_of(new) == ("POUR", "pour-region-1")
    assert _body_of(old)["layerId"] == 15
    assert _body_of(new)["layerId"] == 1
    assert _body_of(old)["path"] == _body_of(new)["path"]
    # The result keeps its own bytes: it inherits its parent's layer.
    assert _by_type(cases["skip"], "POURED") == _by_type(cases["same"], "POURED")

    board = parse_epro2(str(cases["same"]))
    assert {shape.kind for shape in board.pours} == {"pour", "poured"}
    assert {shape.layer_id for shape in board.pours} == {1}
    # The via declaration is still stated: this case isolates the layer move.
    v1 = next(via for via in board.vias if via.id == "via-v1")
    assert via_layers(board, v1) == [1, 2, 16]


@pytest.mark.parametrize(
    ("case", "declared"),
    [("outer", 2), ("unknown", 99)],
)
def test_invalid_declarations_are_stated_and_refused_not_obeyed(
    cases: dict[str, Path], case: str, declared: int
) -> None:
    removed, added = _diff(cases["reach"], cases[case])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (new,) = added
    assert _type_of(new) == ("VIA", "via-v1")
    assert _body_of(new)["unusedInnerLayers"] == [declared]

    board = parse_epro2(str(cases[case]))
    v1 = next(via for via in board.vias if via.id == "via-v1")
    # The record is a declaration, not an instruction to delete copper: an
    # outer id (2) or an id no layer names (99) is kept and disclosed.
    assert via_layers(board, v1) == list(COPPER)

    code, report = _net_path(cases[case])
    assert code == 3 and report["verdict"] == "INDETERMINATE"
    unknown = [row["code"] for row in report["unknown"]]
    assert unknown == ["via_unused_layer_invalid"], unknown
    assert report["unknown"][0]["layer"] == repr(declared)


def test_no_phys_removes_only_the_layer_15_stackup_row(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["no_phys"])
    assert added == Counter()
    assert sum(removed.values()) == 1
    (row,) = removed
    assert _type_of(row) == ("LAYER_PHYS", '["LAYER_PHYS",15]')

    board = parse_epro2(str(cases["no_phys"]))
    assert [
        info.layer_id for info in read_stackup(board).copper_layers
    ] == list(COPPER_NO_PHYS)
    # Layer 15 is still a copper *declaration*, but no longer in the stackup,
    # so the via does not reach it and the pour on it is not placeable copper.
    assert board.layer(15).is_copper
    v1 = next(via for via in board.vias if via.id == "via-v1")
    assert via_layers(board, v1) == [1, 2, 16]
    assert {shape.layer_id for shape in board.pours} == {15}


def test_region_removes_only_the_poured_result(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["region"])
    assert added == Counter()
    assert sum(removed.values()) == 1
    (row,) = removed
    assert _type_of(row) == ("POURED", POURED_ID)

    board = parse_epro2(str(cases["region"]))
    assert Counter(shape.kind for shape in board.pours) == Counter({"pour": 1})


def test_short_only_shortens_the_result(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["short"])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _type_of(old) == _type_of(new) == ("POURED", POURED_ID)
    # Stored local (1:10); the baseline result spans the whole region.
    assert _bbox(_points(_body_of(old)["pourFill"][0]["path"])) == (7.0, -3.0, 23.0, 3.0)
    assert _bbox(
        [(x * TEN, y * TEN) for x, y in _points(_body_of(new)["pourFill"][0]["path"])]
    ) == (150.0, -30.0, 230.0, 30.0)

    board = parse_epro2(str(cases["short"]))
    poured = next(shape for shape in board.pours if shape.kind == "poured")
    assert _bbox([(p.x, p.y) for p in poured.points]) == (150.0, -30.0, 230.0, 30.0)


def test_track_replaces_the_pour_with_one_inner_track(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["reach"], cases["track"])
    assert sum(removed.values()) == 2 and sum(added.values()) == 1
    assert {_type_of(row)[0] for row in removed} == {"POUR", "POURED"}
    (new,) = added
    assert _type_of(new) == ("LINE", "track-v1-v2-inner1")
    body = _body_of(new)
    assert (body["layerId"], body["netName"]) == (15, NET)
    assert (body["startX"], body["endX"], body["width"]) == (100.0, 200.0, 20.0)

    board = parse_epro2(str(cases["track"]))
    assert board.pours == []
    inner = [track for track in board.tracks if track.layer_id == 15]
    assert len(inner) == 1


def test_track_skip_changes_only_the_same_via_field(cases: dict[str, Path]) -> None:
    removed, added = _diff(cases["track"], cases["track_skip"])
    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (new,) = added
    assert _type_of(new) == ("VIA", "via-v1")
    assert _body_of(new)["unusedInnerLayers"] == [15]


def test_every_case_keeps_the_same_board_and_two_terminals(
    cases: dict[str, Path],
) -> None:
    reference = [
        (row["type"], row["id"], row["body"])
        for row in _records(cases["reach"])
        if row["type"] in {"COMPONENT", "PAD_NET", "ATTR", "META"}
    ]
    for name in CASE_NAMES:
        rows = [
            (row["type"], row["id"], row["body"])
            for row in _records(cases[name])
            if row["type"] in {"COMPONENT", "PAD_NET", "ATTR", "META"}
        ]
        assert rows == reference, name
        board = parse_epro2(str(cases[name]))
        assert {(_pad_key(pad), pad.net) for pad in board.pads} == {
            ("J1.1", NET),
            ("J2.1", NET),
        }, name


# ---------------------------------------------------------------------------
# 6. same layer / cross layer / missing evidence
# ---------------------------------------------------------------------------
def _island_with(view: dict, ident: str) -> dict:
    hits = [i for i in view["islands"] if ident in i["element_ids"]]
    assert len(hits) == 1, (ident, hits)
    return hits[0]


def test_cross_layer_join_runs_through_the_inner_copper(cases: dict[str, Path]) -> None:
    board = parse_epro2(str(cases["reach"]))
    q = query_return(board, NET, "J1.1", "J2.1")

    assert (q["state"], q["reason"]) == ("fill_dependent", "joined_only_by_poured_results")
    assert q["without_fill"]["same_island"] is False
    assert q["with_fill"]["same_island"] is True
    # The join exists only with the layer-15 result, and the yes-island
    # carries it: the two top stubs cannot meet on layer 1.
    assert POURED_ID not in {
        item for island in q["without_fill"]["islands"] for item in island["element_ids"]
    }
    assert POURED_ID in _island_with(q["with_fill"], "J1.1")["element_ids"]
    assert 15 in _island_with(q["with_fill"], "J1.1")["layer_ids"]

    # Control on the same board: subtracting the reached layer breaks it.
    skipped = query_return(parse_epro2(str(cases["skip"])), NET, "J1.1", "J2.1")
    assert (skipped["state"], skipped["reason"]) == (
        "not_proven",
        "poured_results_do_not_join",
    )
    assert POURED_ID not in _island_with(skipped["with_fill"], "J1.1")["element_ids"]
    assert POURED_ID in _island_with(skipped["with_fill"], "J2.1")["element_ids"]


def test_same_layer_join_does_not_need_the_barrel(cases: dict[str, Path]) -> None:
    q = query_return(parse_epro2(str(cases["same"])), NET, "J1.1", "J2.1")

    assert (q["state"], q["reason"]) == ("fill_dependent", "joined_only_by_poured_results")
    board = parse_epro2(str(cases["same"]))
    piece = next(shape for shape in board.pours if shape.kind == "poured")
    assert piece.layer_id == 1
    assert POURED_ID in _island_with(q["with_fill"], "J1.1")["element_ids"]

    # The same declaration that breaks the cross-layer case changes nothing
    # here: the copper it would have reached is not on the join's layer.
    assert q["with_fill"]["same_island"] is True
    assert q["without_fill"]["same_island"] is False


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("region", "no_poured_results"),
        ("short", "poured_results_do_not_join"),
        ("no_phys", "poured_results_do_not_join"),
        ("track_skip", "no_poured_results"),
    ],
)
def test_missing_evidence_never_becomes_a_join(
    cases: dict[str, Path], case: str, reason: str
) -> None:
    q = query_return(parse_epro2(str(cases[case])), NET, "J1.1", "J2.1")
    assert (q["state"], q["reason"]) == ("not_proven", reason), case
    assert q["with_fill"]["same_island"] is False, case


def test_inner_track_joins_without_fill_and_one_via_field_breaks_it(
    cases: dict[str, Path],
) -> None:
    board = parse_epro2(str(cases["track"]))
    q = query_return(board, NET, "J1.1", "J2.1")
    assert (q["state"], q["reason"]) == ("independent", "joined_without_poured_results")
    assert (q["with_fill"]["same_island"], q["without_fill"]["same_island"]) == (
        True,
        True,
    )

    # The shipped command sees the same board, and the one-field variant:
    # CONNECTED → NOT_PROVEN with nothing else changed.
    code, report = _net_path(cases["track"])
    assert (code, report["verdict"]) == (0, "CONNECTED")
    assert [step["id"] for step in report["path"]] == [
        "J1.1",
        "track-j1-v1",
        "via-v1",
        "track-v1-v2-inner1",
        "via-v2",
        "track-v2-j2",
        "J2.1",
    ]
    assert report["unknown"] == []

    code, report = _net_path(cases["track_skip"])
    assert (code, report["verdict"]) == (2, "NOT_PROVEN")
    assert report["path"] == []
    assert report["unknown"] == []
    assert report["ignored"][0]["code"] == "non_copper_records_unconsumed"


def test_pour_copper_stays_outside_the_command_by_contract(
    cases: dict[str, Path],
) -> None:
    """`reach`/`skip`'s CLI answer is NOT_PROVEN for the documented reason."""
    for name in ("reach", "skip", "short"):
        code, report = _net_path(cases[name])
        assert (code, report["verdict"]) == (2, "NOT_PROVEN"), name
        # Pour copper is disclosed as excluded, not silently dropped; the
        # cross-layer join above is measured by the fill-aware reading only.
        assert any(row["code"] == "pour_excluded" for row in report["ignored"]), name
        assert report["unknown"] == [], name
    # No pour records at all: nothing to exclude.
    _, report = _net_path(cases["track"])
    assert all(row["code"] != "pour_excluded" for row in report["ignored"])
