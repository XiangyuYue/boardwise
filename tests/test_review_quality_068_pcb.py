"""068Q1a PCB controls: three ``.epro2`` samples, one variable apart.

The batch asks the public command one question — is there a path the
``pcb net-path`` graph can walk between **J1.1** and **J2.1** of net ``GND`` —
and the three archives answer it three ways:

* ``trace`` — a straight ``LINE`` bridge plus pour copper → ``CONNECTED`` (0);
* ``pour`` — the bridge removed, the pour kept → ``NOT_PROVEN`` (2);
* ``missing`` — the pour removed too → ``NOT_PROVEN`` (2).

What these tests pin, and what they refuse to let pass:

1. **The real command**, not the core helper: every verdict comes from
   ``boardwise.cli.main(["pcb", "net-path", ...])`` on a written archive.
2. **A negative answer is scoped, never 「open circuit」**: exit 2,
   ``NOT_PROVEN``, empty path, no ``errors`` and no ``unknown``. The pour case
   must also disclose the exclusion (``pour_excluded`` in ``ignored`` and pour
   named in ``scope``); the missing case must not invent one.
3. **The input is not empty**: the report itself must show two pads (and two
   pour shapes in the pour cases, or none in ``missing``), so a sample that
   parsed to nothing cannot produce a false green.
4. **Independent native geometry**: a reader in this file parses the raw
   ``.epru`` records itself and re-measures the ``POURED`` polygon (stored 1:10)
   against both pad centres, and checks the single ``LINE`` runs pad-to-pad.
   That is the evidence that 「有有效铺铜覆盖两焊盘」 is a property of the file,
   not of the command's own report.
5. **One stated variable per step**: multiset difference between the archives
   is exactly one ``LINE`` (trace → pour) and exactly one ``POUR`` + one
   ``POURED`` (pour → missing).
6. **Reproducibility**: two calls into two directories produce identical bytes
   (and identical SHA-256), and every ZIP member carries the fixed timestamp.

The controls are unsigned development samples; nothing here reads a real
project, the network, or the editor.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from boardwise import cli
from tools.review_quality_068_pcb import write_pcb_cases

CASE_NAMES = ("trace", "pour", "missing")
FIXED_MEMBER_DATE = (2020, 1, 1, 0, 0, 0)
NET = "GND"


# ---------------------------------------------------------------------------
# running the public command
# ---------------------------------------------------------------------------
def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def _payload(argv: list[str]) -> tuple[int, dict]:
    code, out, err = _run(argv)
    assert out, f"the command answered on stderr only: {err}"
    return code, json.loads(out)


def _ask(path: Path) -> tuple[int, dict]:
    return _payload(
        ["pcb", "net-path", str(path), "--from", "J1.1", "--to", "J2.1"]
    )


# ---------------------------------------------------------------------------
# an independent reader of the archive's raw records
# ---------------------------------------------------------------------------
def _raw_rows(path: Path) -> list[dict]:
    """Decode ``{envelope}||{body}|`` lines without any boardwise parser.

    Each row carries the document it belongs to (the enclosing ``DOCHEAD``'s
    ``docType``/``uuid``) so ``PAD`` templates are not confused with board
    records. This is deliberately a second, small reader: the assertions about
    copper coverage below must not be able to inherit the command's own
    notion of what was read.
    """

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


def _board_pads(path: Path) -> dict[str, dict]:
    """Designator -> pad centre / net / shape, re-derived from raw records.

    The control places every footprint at rotation 0, so the board centre is
    ``COMPONENT.(x, y) + PAD.(centerX, centerY)``; the pad's net comes from the
    ``PAD_NET`` record naming that pad id.
    """

    rows = _raw_rows(path)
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
        angle = float(component.get("rotation", component.get("angle", 0.0)) or 0.0)
        assert angle == 0.0, "this control is written with unrotated placements only"
        default_pad = template["body"]["defaultPad"]
        pads[designators[component_id]] = {
            "center": (float(component["x"]) + local_x, float(component["y"]) + local_y),
            "net": nets[(component_id, str(template["id"]))],
            "shape": default_pad["padType"],
            "width": float(default_pad["width"]),
            "height": float(default_pad["height"]),
        }
    return pads


def _net_tracks(path: Path) -> list[dict]:
    """Every ``LINE`` record on ``GND``, as the raw body."""
    return [
        row["body"]
        for row in _raw_rows(path)
        if row["type"] == "LINE" and (row["body"] or {}).get("netName") == NET
    ]


def _path_points(path: list) -> list[tuple[float, float]]:
    """Flatten ``[x, y, "L", ...]`` into points (commands are skipped)."""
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


def _poured_results(path: Path) -> tuple[list[list[tuple[float, float]]], set[str]]:
    """The filled ``POURED`` polygons in board coordinates, and their parents.

    The stored coordinates are 1:10 (the parser's ``POURED_SCALE``); this
    reader applies the same documented factor itself instead of importing it.
    """

    polygons: list[list[tuple[float, float]]] = []
    parents: set[str] = set()
    for row in _raw_rows(path):
        if row["type"] != "POURED":
            continue
        parent = json.loads(row["id"])[1]
        parents.add(str(parent))
        for fill in (row["body"] or {}).get("pourFill") or []:
            if fill.get("fill") is not True:
                continue
            points = _path_points(fill.get("path") or [])
            polygons.append([(x * 10.0, y * 10.0) for x, y in points])
    return polygons, parents


def _pour_regions(path: Path) -> list[list[tuple[float, float]]]:
    """The ``POUR`` regions in board coordinates (``["R", x, y, w, h, ...]``)."""
    regions: list[list[tuple[float, float]]] = []
    for row in _raw_rows(path):
        if row["type"] != "POUR":
            continue
        raw = (row["body"] or {}).get("path") or []
        path_items = raw[0] if raw and isinstance(raw[0], list) else raw
        assert path_items and path_items[0] == "R", path_items
        x, y, w, h = (float(value) for value in path_items[1:5])
        # The format's own rectangle convention: height runs along -y.
        regions.append([(x, y), (x + w, y), (x + w, y - h), (x, y - h)])
    return regions


def _strictly_inside(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    """Ray casting, with boundary/duplicate points treated as not-inside.

    Independent of ``boardwise.core.measure.point_in_polygon`` on purpose: the
    coverage claim in this file must not be the same reading the command used.
    """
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
    """Shortest distance from ``point`` to the polygon's edges, in mils."""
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


# ---------------------------------------------------------------------------
# 1. the writer's contract
# ---------------------------------------------------------------------------
def test_writer_creates_three_archives_under_a_directory_that_did_not_exist(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "out" / "inputs" / "pcb"
    assert not directory.exists()

    paths = write_pcb_cases(directory)

    assert set(paths) == {"trace", "pour", "missing"}
    for name in CASE_NAMES:
        target = paths[name]
        assert target.is_file(), (name, target)
        assert target.parent == directory
        assert target.suffix == ".epro2"


# ---------------------------------------------------------------------------
# 2. the three verdicts, through the real CLI
# ---------------------------------------------------------------------------
def test_trace_is_connected_by_the_one_straight_bridge(tmp_path: Path) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    code, report = _ask(paths["trace"])

    assert code == 0
    assert report["verdict"] == "CONNECTED"
    assert report["schema"] == "boardwise.pcbNetPath/1"
    assert report["errors"] == [] and report["unknown"] == []
    assert report["source"]["container"] == ".epro2"
    assert report["source"]["boardCount"] == 1
    assert report["source"]["title"] == "PCB1"
    # The walked path: pad → the bridge → pad, not a net-name claim.
    kinds = [row["kind"] for row in report["path"]]
    assert kinds == ["pad", "track", "pad"]
    assert (report["path"][0]["ref"], report["path"][0]["pad"]) == ("J1", "1")
    assert (report["path"][-1]["ref"], report["path"][-1]["pad"]) == ("J2", "1")
    bridge = report["path"][1]
    assert bridge["id"] == "track-bridge-1"
    assert bridge["start"] == [0.0, 0.0] and bridge["end"] == [300.0, 0.0]
    assert bridge["width"] == 20.0
    assert report["hopCount"] == 2 and report["viaCount"] == 0
    # Not an empty-input green: the board really carries two pads and its pour.
    elements = report["coverage"]["elements"]
    assert elements["pads"] == 2
    assert elements["tracks"] == 1
    assert elements["pours"] == 2


def test_pour_only_is_not_proven_and_the_pour_is_disclosed_not_used(
    tmp_path: Path,
) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    code, report = _ask(paths["pour"])

    assert code == 2
    assert report["verdict"] == "NOT_PROVEN"
    assert report["path"] == []
    # A scoped negative answer, not an input problem and not 「open circuit」.
    assert report["errors"] == []
    assert report["unknown"] == []
    assert "不是电气开路" in report["scope"]["note"]
    assert "pour" in json.dumps(report["scope"]).lower()

    codes = {row["code"] for row in report["ignored"]}
    assert "pour_excluded" in codes
    excluded = next(row for row in report["ignored"] if row["code"] == "pour_excluded")
    assert excluded["count"] == 2
    assert sorted(excluded["kinds"]) == ["pour", "poured"]
    assert excluded["net"] == NET

    elements = report["coverage"]["elements"]
    assert elements["pads"] == 2
    assert elements["tracks"] == 0
    assert elements["pours"] == 2


def test_missing_copper_is_not_proven_and_no_pour_exclusion_is_invented(
    tmp_path: Path,
) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    code, report = _ask(paths["missing"])

    assert code == 2
    assert report["verdict"] == "NOT_PROVEN"
    assert report["path"] == []
    assert report["errors"] == []
    assert report["unknown"] == []
    assert "pour_excluded" not in {row["code"] for row in report["ignored"]}
    elements = report["coverage"]["elements"]
    assert elements["pads"] == 2
    assert elements["tracks"] == 0
    assert elements["pours"] == 0


# ---------------------------------------------------------------------------
# 3. one stated variable per step, measured on the raw records
# ---------------------------------------------------------------------------
def _raw_multiset(path: Path) -> Counter:
    return Counter(
        json.dumps(
            [row["document"], row["type"], row["id"], row["body"]],
            sort_keys=True,
            ensure_ascii=False,
        )
        for row in _raw_rows(path)
    )


def test_each_step_removes_exactly_the_stated_records(tmp_path: Path) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")
    trace = _raw_multiset(paths["trace"])
    pour = _raw_multiset(paths["pour"])
    missing = _raw_multiset(paths["missing"])

    # trace -> pour: the straight bridge, and nothing else.
    only_in_trace = trace - pour
    assert sum(only_in_trace.values()) == 1
    (line_row,) = only_in_trace
    assert json.loads(line_row)[1] == "LINE"

    # pour -> missing: the region and its result, and nothing else.
    only_in_pour = pour - missing
    assert sum(only_in_pour.values()) == 2
    removed_types = sorted(json.loads(row)[1] for row in only_in_pour)
    assert removed_types == ["POUR", "POURED"]

    # Nothing was added in either step.
    assert pour - trace == Counter()
    assert missing - pour == Counter()


# ---------------------------------------------------------------------------
# 4. independent native geometry: the pour really covers both pads
# ---------------------------------------------------------------------------
def test_poured_copper_covers_both_pad_centres_and_missing_has_none(
    tmp_path: Path,
) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    for name in ("trace", "pour"):
        path = paths[name]
        pads = _board_pads(path)
        assert set(pads) == {"J1", "J2"}
        for designator in ("J1", "J2"):
            pad = pads[designator]
            assert pad["net"] == NET
            assert pad["shape"] == "RECT"
            assert (pad["width"], pad["height"]) == (60.0, 60.0)

        polygons, parents = _poured_results(path)
        assert parents == {"pour-region-1"}
        assert len(polygons) == 1
        polygon = polygons[0]
        assert len(polygon) >= 4
        for designator in ("J1", "J2"):
            centre = pads[designator]["center"]
            assert _strictly_inside(centre, polygon), (name, designator, centre)
            # Deeper than a hairline: the pad centre is well inside the copper.
            assert _edge_distance(centre, polygon) > 1.0, (name, designator)

        regions = _pour_regions(path)
        assert len(regions) == 1
        for designator in ("J1", "J2"):
            assert _strictly_inside(pads[designator]["center"], regions[0])

    missing = paths["missing"]
    assert _poured_results(missing) == ([], set())
    assert _pour_regions(missing) == []
    assert _net_tracks(missing) == []


def test_the_bridge_is_the_only_track_and_it_runs_pad_to_pad(tmp_path: Path) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    tracks = _net_tracks(paths["trace"])
    assert len(tracks) == 1
    bridge = tracks[0]
    assert (float(bridge["startX"]), float(bridge["startY"])) == (0.0, 0.0)
    assert (float(bridge["endX"]), float(bridge["endY"])) == (300.0, 0.0)
    assert float(bridge["width"]) == 20.0
    assert int(bridge["layerId"]) == 1

    assert _net_tracks(paths["pour"]) == []


# ---------------------------------------------------------------------------
# 5. reproducibility: same bytes, fixed member dates, different directories
# ---------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_same_case_is_byte_identical_in_two_directories(tmp_path: Path) -> None:
    first = write_pcb_cases(tmp_path / "a" / "pcb")
    second = write_pcb_cases(tmp_path / "b" / "deeper" / "pcb")

    for name in CASE_NAMES:
        assert first[name].read_bytes() == second[name].read_bytes(), name
        assert _sha256(first[name]) == _sha256(second[name]), name


def test_every_zip_member_carries_the_fixed_timestamp(tmp_path: Path) -> None:
    paths = write_pcb_cases(tmp_path / "pcb")

    for name in CASE_NAMES:
        with zipfile.ZipFile(paths[name]) as archive:
            infos = archive.infolist()
            assert infos, name
            for info in infos:
                assert info.date_time == FIXED_MEMBER_DATE, (name, info.filename)
