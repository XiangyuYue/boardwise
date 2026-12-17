"""068Q2a return-path cases: eight native samples, five of them derived.

Q1b left ``pour`` and ``missing`` both ``NOT_PROVEN``: the net-path graph
walks pads, straight tracks and vias, and the pour is excluded by contract.
Q2a asks whether pour copper participates in the *return path* judgement, so
it needs samples whose copper is really in the archive and whose differences
are stated, one record at a time.

What these tests pin:

1. **The three Q1b originals are byte-identical** to the native archives that
   produced the Q1b readings (SHA-256 constants below), written by the
   original generator rather than by a copy of its writer.
2. **Each derived case is one stated variable** from the native ``pour``
   archive: the raw ``.epru`` line diff is exactly one record removed
   (``region_only``), one record changed (``short`` / ``split`` /
   ``other_layer``), or two same-net records added (``extra_island``).
3. **The copper is measured on the file, not trusted from a report**: an
   independent raw-record reader re-derives both pad centres and every
   ``POURED`` polygon in board coordinates (the stored 1:10 factor applied
   here, not imported), then checks two-end coverage, the J1-only short, the
   split's two disjoint islands, and the isolated same-net island.
4. **The production parser agrees**: ``parse_epro2`` reports the expected
   number of pour shapes, their kinds, layers and ring coordinates, so a
   sample that parses to nothing (or to the wrong layer) cannot pass.
5. **Determinism**: two calls into two directories give identical bytes for
   all eight cases, with the fixed member timestamp and member set.

Nothing here imports the main agent's analysis modules; the only boardwise
imports are the original generator and the public parser.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068_pcb import write_pcb_cases
from tools.review_quality_068_return_cases import CASE_NAMES, write_return_cases

#: The Q1b native archives these three cases must reproduce byte for byte.
Q1B_SHA256 = {
    "trace": "2D39A7F9FD4ACBF2596C879C6B0B4A2934DDF58B90C2AFE09977BFEEBF9A5E06",
    "pour": "9F472DFCE931FA9914BDF3750EF1BA38818F76C7700C093C642E7F409CF456F6",
    "missing": "303D19A974F76840CEA1621677814D95782BE3A941DE9BA04C549E00602D9D2D",
}

FIXED_MEMBER_DATE = (2020, 1, 1, 0, 0, 0)
NET = "GND"
TEN = 10.0


# ---------------------------------------------------------------------------
# an independent reader of the archive's raw records
# ---------------------------------------------------------------------------
def _records(path: Path) -> list[dict]:
    """Decode ``{envelope}||{body}|`` lines without any boardwise parser."""
    with zipfile.ZipFile(path) as archive:
        members = [
            info
            for info in archive.infolist()
            if info.filename.lower().endswith(".epru")
        ]
        assert len(members) == 1, [info.filename for info in members]
        text = archive.read(members[0]).decode("utf-8-sig")

    rows: list[dict] = []
    document: tuple[str, str] | None = None
    for line in text.split("\n"):
        if not line:
            continue
        core = line[:-1] if line.endswith("|") else line
        head_text, separator, body_text = core.partition("||")
        assert separator, f"not an .epru record: {line!r}"
        envelope = json.loads(head_text)
        body = json.loads(body_text) if body_text.strip() else None
        if envelope.get("type") == "DOCHEAD":
            document = (str(body.get("docType")), str(body.get("uuid")))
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
    """Every record as one canonical string, for exact add/remove diffs."""
    return Counter(
        json.dumps(
            [row["document"], row["type"], row["id"], row["body"]],
            sort_keys=True,
            ensure_ascii=False,
        )
        for row in _records(path)
    )


def _row_identity(row_text: str) -> tuple:
    document, record_type, record_id, _body = json.loads(row_text)
    return document, record_type, record_id


def _body_of(row_text: str) -> dict | None:
    return json.loads(row_text)[3]


def _board_pads(path: Path) -> dict[str, dict]:
    """Designator -> pad centre / net / size, re-derived from raw records."""
    rows = _records(path)
    templates: dict[str, dict] = {}
    for row in rows:
        document = row["document"] or ("", "")
        if document[0] == "FOOTPRINT" and row["type"] == "PAD":
            templates[document[1]] = {"id": row["id"], "body": row["body"]}

    components: dict[str, dict] = {}
    designators: dict[str, str] = {}
    footprints: dict[str, str] = {}
    nets: dict[tuple[str, str], str] = {}
    for row in rows:
        document = row["document"] or ("", "")
        if document[0] != "PCB":
            continue
        body = row["body"] or {}
        if row["type"] == "COMPONENT":
            components[row["id"]] = body
        elif row["type"] == "ATTR":
            parent = str(body.get("parentId"))
            if body.get("key") == "Designator":
                designators[parent] = str(body.get("value"))
            elif body.get("key") == "Footprint":
                footprints[parent] = str(body.get("value"))
        elif row["type"] == "PAD_NET":
            nets[(str(body.get("componentId")), str(body.get("padId")))] = str(
                body.get("padNet")
            )

    pads: dict[str, dict] = {}
    for component_id, component in components.items():
        template = templates[footprints[component_id]]
        local_x = float(template["body"].get("centerX") or 0.0)
        local_y = float(template["body"].get("centerY") or 0.0)
        assert float(component.get("rotation", 0.0) or 0.0) == 0.0
        default_pad = template["body"]["defaultPad"]
        pads[designators[component_id]] = {
            "center": (
                float(component["x"]) + local_x,
                float(component["y"]) + local_y,
            ),
            "net": nets[(component_id, str(template["id"]))],
            "width": float(default_pad["width"]),
            "height": float(default_pad["height"]),
        }
    return pads


def _path_points(path: list) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    pending: list[float] = []
    for item in path:
        if isinstance(item, str):
            continue
        pending.append(float(item))
        if len(pending) == 2:
            points.append((pending[0], pending[1]))
            pending = []
    return points


def _pour_regions(path: Path) -> list[dict]:
    """The ``POUR`` regions: layer, net, and board-coordinate corners."""
    regions: list[dict] = []
    for row in _records(path):
        if row["type"] != "POUR":
            continue
        body = row["body"] or {}
        raw = body.get("path") or []
        items = raw[0] if raw and isinstance(raw[0], list) else raw
        assert items and items[0] == "R", items
        x, y, w, h = (float(value) for value in items[1:5])
        regions.append(
            {
                "net": body.get("netName"),
                "layer": int(body["layerId"]),
                "corners": [(x, y), (x + w, y), (x + w, y - h), (x, y - h)],
            }
        )
    return regions


def _poured_results(path: Path) -> list[dict]:
    """Every filled ``POURED`` island in board coordinates, with its parent."""
    islands: list[dict] = []
    for row in _records(path):
        if row["type"] != "POURED":
            continue
        parent = json.loads(row["id"])[1]
        for fill in (row["body"] or {}).get("pourFill") or []:
            if fill.get("fill") is not True:
                continue
            points = _path_points(fill.get("path") or [])
            islands.append(
                {
                    "id": row["id"],
                    "parent": str(parent),
                    "points": [(x * TEN, y * TEN) for x, y in points],
                }
            )
    return islands


def _strictly_inside(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    """Ray casting; boundary points count as not-inside."""
    x, y = point
    inside = False
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if (x1, y1) == (x2, y2):
            continue
        if (y1 > y) != (y2 > y):
            crossing = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if crossing > x:
                inside = not inside
    return inside


def _edge_distance(point: tuple[float, float], polygon: list[tuple[float, float]]) -> float:
    x, y = point
    best = float("inf")
    for index in range(len(polygon)):
        ax, ay = polygon[index]
        bx, by = polygon[(index + 1) % len(polygon)]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        if length_sq == 0.0:
            distance = ((x - ax) ** 2 + (y - ay) ** 2) ** 0.5
        else:
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length_sq))
            distance = ((x - (ax + t * dx)) ** 2 + (y - (ay + t * dy)) ** 2) ** 0.5
        best = min(best, distance)
    return best


def _bbox(polygon: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [x for x, _y in polygon]
    ys = [y for _x, y in polygon]
    return min(xs), min(ys), max(xs), max(ys)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


# ---------------------------------------------------------------------------
# 1. the writer's contract
# ---------------------------------------------------------------------------
def test_writer_returns_the_eight_cases_in_the_fixed_order(tmp_path: Path) -> None:
    directory = tmp_path / "out" / "inputs" / "pcb"
    assert not directory.exists()

    paths = write_return_cases(directory)

    assert tuple(paths) == CASE_NAMES
    assert CASE_NAMES == (
        "trace",
        "pour",
        "missing",
        "region_only",
        "short",
        "split",
        "other_layer",
        "extra_island",
    )
    for name in CASE_NAMES:
        target = paths[name]
        assert target.is_file(), (name, target)
        assert target.parent == directory
        assert target.suffix == ".epro2"


# ---------------------------------------------------------------------------
# 2. the first three are the Q1b originals, byte for byte
# ---------------------------------------------------------------------------
def test_first_three_match_the_q1b_native_archives(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    original = write_pcb_cases(tmp_path / "original")

    for name in ("trace", "pour", "missing"):
        assert _sha256(paths[name]) == Q1B_SHA256[name], name
        assert paths[name].read_bytes() == original[name].read_bytes(), name


# ---------------------------------------------------------------------------
# 3. one stated variable per derived case (raw line diff against pour)
# ---------------------------------------------------------------------------
def _diff(pour: Path, derived: Path) -> tuple[Counter, Counter]:
    base = _canonical_rows(pour)
    other = _canonical_rows(derived)
    return base - other, other - base


def test_region_only_removes_exactly_the_poured_record(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    removed, added = _diff(paths["pour"], paths["region_only"])

    assert added == Counter()
    assert sum(removed.values()) == 1
    (row,) = removed
    _document, record_type, _record_id, _body = json.loads(row)
    assert record_type == "POURED"


def test_short_changes_only_the_result_coverage(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    removed, added = _diff(paths["pour"], paths["short"])

    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _row_identity(old) == _row_identity(new)
    assert _row_identity(old)[1] == "POURED"

    old_fill = _body_of(old)["pourFill"]
    new_fill = _body_of(new)["pourFill"]
    assert len(old_fill) == 1 and len(new_fill) == 1
    old_points = _path_points(old_fill[0]["path"])
    new_points = _path_points(new_fill[0]["path"])
    assert max(x for x, _y in old_points) == 35.0
    assert max(x for x, _y in new_points) == 5.0


def test_split_changes_only_the_result_and_writes_two_islands(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    removed, added = _diff(paths["pour"], paths["split"])

    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _row_identity(old) == _row_identity(new)
    assert _row_identity(old)[1] == "POURED"

    fill = _body_of(new)["pourFill"]
    assert len(fill) == 2
    assert all(entry["fill"] is True for entry in fill)
    left = [(x * TEN, y * TEN) for x, y in _path_points(fill[0]["path"])]
    right = [(x * TEN, y * TEN) for x, y in _path_points(fill[1]["path"])]
    left_box, right_box = _bbox(left), _bbox(right)
    assert left_box[2] < right_box[0], (left_box, right_box)
    assert right_box[0] - left_box[2] >= 100.0


def test_other_layer_moves_only_the_region_declaration(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    removed, added = _diff(paths["pour"], paths["other_layer"])

    assert sum(removed.values()) == 1 and sum(added.values()) == 1
    (old,) = removed
    (new,) = added
    assert _row_identity(old) == _row_identity(new)
    assert _row_identity(old)[1] == "POUR"
    assert _body_of(old)["layerId"] == 1
    assert _body_of(new)["layerId"] == 2
    # The poured result itself is untouched: only its parent's layer moved.
    assert _body_of(old)["path"] == _body_of(new)["path"]


def test_extra_island_adds_one_same_net_pour_and_result(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    removed, added = _diff(paths["pour"], paths["extra_island"])

    assert removed == Counter()
    assert sum(added.values()) == 2
    added_rows = sorted(json.loads(row) for row in added)
    assert sorted(row[1] for row in added_rows) == ["POUR", "POURED"]

    pour_body = next(row[3] for row in added_rows if row[1] == "POUR")
    assert pour_body["netName"] == NET
    assert pour_body["layerId"] == 1
    poured_body = next(row[3] for row in added_rows if row[1] == "POURED")
    points = [(x * TEN, y * TEN) for x, y in _path_points(poured_body["pourFill"][0]["path"])]
    assert _bbox(points) == (450.0, -50.0, 550.0, 50.0)


# ---------------------------------------------------------------------------
# 4. two-end coverage and separation, measured on the native polygons
# ---------------------------------------------------------------------------
def test_two_end_coverage_and_separation(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    pads = _board_pads(paths["pour"])
    assert set(pads) == {"J1", "J2"}
    for designator in ("J1", "J2"):
        assert pads[designator]["net"] == NET
        assert (pads[designator]["width"], pads[designator]["height"]) == (60.0, 60.0)
    j1, j2 = pads["J1"]["center"], pads["J2"]["center"]
    assert j1 == (0.0, 0.0) and j2 == (300.0, 0.0)

    # pour: one result covering both centres, and both inside the region too.
    pour = _poured_results(paths["pour"])
    assert len(pour) == 1
    polygon = pour[0]["points"]
    for centre in (j1, j2):
        assert _strictly_inside(centre, polygon), centre
        assert _edge_distance(centre, polygon) > 1.0, centre
    (region,) = _pour_regions(paths["pour"])
    assert region["net"] == NET and region["layer"] == 1
    for centre in (j1, j2):
        assert _strictly_inside(centre, region["corners"])

    # short: J1 only; J2 is outside and the copper stops well before its land.
    (short,) = _poured_results(paths["short"])
    assert _strictly_inside(j1, short["points"])
    assert not _strictly_inside(j2, short["points"])
    assert _bbox(short["points"])[2] == 50.0

    # split: two disjoint islands, each holding exactly one end.
    split = _poured_results(paths["split"])
    assert len(split) == 2
    covers = [
        tuple(_strictly_inside(centre, island["points"]) for centre in (j1, j2))
        for island in split
    ]
    assert sorted(covers) == [(False, True), (True, False)], covers
    left, right = sorted(split, key=lambda island: _bbox(island["points"])[0])
    assert _bbox(left["points"])[2] < _bbox(right["points"])[0]
    assert _edge_distance(j1, left["points"]) > 1.0
    assert _edge_distance(j2, right["points"]) > 1.0

    # extra_island: the original copper still covers both pads, the added
    # same-net island covers neither and is 100 mil clear of the first.
    extra = _poured_results(paths["extra_island"])
    assert len(extra) == 2
    original_island = next(island for island in extra if island["parent"] == "pour-region-1")
    island = next(island for island in extra if island["parent"] == "pour-region-2")
    for centre in (j1, j2):
        assert _strictly_inside(centre, original_island["points"])
        assert not _strictly_inside(centre, island["points"])
    assert _bbox(original_island["points"])[2] < _bbox(island["points"])[0]
    assert _bbox(island["points"])[0] - _bbox(original_island["points"])[2] >= 100.0
    regions = {region["net"] for region in _pour_regions(paths["extra_island"])}
    assert regions == {NET}


def test_every_case_keeps_the_same_board_path_and_two_targets(tmp_path: Path) -> None:
    paths = write_return_cases(tmp_path / "pcb")
    reference = _board_pads(paths["pour"])
    for name in CASE_NAMES:
        assert _board_pads(paths[name]) == reference, name
        with zipfile.ZipFile(paths[name]) as archive:
            assert [info.filename for info in archive.infolist()] == [
                "project2.json",
                "board.epru",
            ], name
        tracks = [
            row for row in _records(paths[name])
            if row["type"] == "LINE" and (row["body"] or {}).get("netName") == NET
        ]
        # Only the Q1b ``trace`` control carries the straight bridge; every
        # other case must answer through copper records, not a hidden track.
        assert len(tracks) == (1 if name == "trace" else 0), name


# ---------------------------------------------------------------------------
# 5. the production parser reads the same counts, layers and rings
# ---------------------------------------------------------------------------
def _shape_points(shape) -> list[tuple[float, float]]:
    return [(float(point.x), float(point.y)) for point in shape.points]


def test_parse_epro2_reports_the_expected_shapes_layers_and_rings(
    tmp_path: Path,
) -> None:
    paths = write_return_cases(tmp_path / "pcb")

    def kinds(board) -> Counter:
        return Counter(shape.kind for shape in board.pours)

    trace = parse_epro2(str(paths["trace"]))
    assert kinds(trace) == Counter({"pour": 1, "poured": 1})
    assert {shape.layer_id for shape in trace.pours} == {1}
    region = next(shape for shape in trace.pours if shape.kind == "pour")
    assert _shape_points(region) == [
        (-60.0, 60.0),
        (360.0, 60.0),
        (360.0, -60.0),
        (-60.0, -60.0),
    ]
    assert region.net == NET

    pour = parse_epro2(str(paths["pour"]))
    assert kinds(pour) == Counter({"pour": 1, "poured": 1})
    poured = next(shape for shape in pour.pours if shape.kind == "poured")
    assert poured.poured_from == "pour-region-1"
    assert poured.net == NET and poured.layer_id == 1
    assert _shape_points(poured) == [
        (-50.0, -50.0),
        (350.0, -50.0),
        (350.0, 50.0),
        (-50.0, 50.0),
        (-50.0, -50.0),
    ]

    region_only = parse_epro2(str(paths["region_only"]))
    assert kinds(region_only) == Counter({"pour": 1})
    assert region_only.pours[0].net == NET
    assert region_only.pours[0].layer_id == 1

    short = parse_epro2(str(paths["short"]))
    assert kinds(short) == Counter({"pour": 1, "poured": 1})
    short_poured = next(shape for shape in short.pours if shape.kind == "poured")
    assert _shape_points(short_poured) == [
        (-50.0, -50.0),
        (50.0, -50.0),
        (50.0, 50.0),
        (-50.0, 50.0),
        (-50.0, -50.0),
    ]

    split = parse_epro2(str(paths["split"]))
    assert kinds(split) == Counter({"pour": 1, "poured": 2})
    islands = [shape for shape in split.pours if shape.kind == "poured"]
    # One POURED record, two islands: both share the record's id by design.
    assert {shape.id for shape in islands} == {'["POURED","pour-region-1"]'}
    assert {shape.poured_from for shape in islands} == {"pour-region-1"}
    boxes = sorted(_bbox(_shape_points(shape)) for shape in islands)
    assert boxes == [(-50.0, -50.0, 50.0, 50.0), (250.0, -50.0, 350.0, 50.0)]

    other_layer = parse_epro2(str(paths["other_layer"]))
    assert kinds(other_layer) == Counter({"pour": 1, "poured": 1})
    assert {shape.layer_id for shape in other_layer.pours} == {2}

    extra_island = parse_epro2(str(paths["extra_island"]))
    assert kinds(extra_island) == Counter({"pour": 2, "poured": 2})
    assert {shape.net for shape in extra_island.pours} == {NET}
    added = [
        shape
        for shape in extra_island.pours
        if shape.kind == "poured" and shape.poured_from == "pour-region-2"
    ]
    assert len(added) == 1
    assert _bbox(_shape_points(added[0])) == (450.0, -50.0, 550.0, 50.0)


# ---------------------------------------------------------------------------
# 6. reproducibility
# ---------------------------------------------------------------------------
def test_all_eight_are_byte_identical_in_two_directories(tmp_path: Path) -> None:
    first = write_return_cases(tmp_path / "a" / "pcb")
    second = write_return_cases(tmp_path / "b" / "deeper" / "pcb")

    for name in CASE_NAMES:
        assert first[name].read_bytes() == second[name].read_bytes(), name
        assert _sha256(first[name]) == _sha256(second[name]), name
        with zipfile.ZipFile(first[name]) as archive:
            for info in archive.infolist():
                assert info.date_time == FIXED_MEMBER_DATE, (name, info.filename)
