"""068Q1d power-path controls: nine ``.epro2`` samples, one variable apart.

What these tests pin, and what they refuse to let pass:

1. **The writer's contract** — ``write_cases`` fills the given directory with
   ``<case>.epro2`` plus ``<case>.json`` for all nine :data:`CASES`, works in a
   pre-existing directory, and is byte-idempotent.
2. **The work condition is exact** — every ``.json`` is the frozen mapping, or
   that mapping with exactly one named key dropped, in canonical bytes.
3. **One stated variable per case, measured on the archive** — each variant's
   record multiset differs from ``nominal`` in exactly one ``LINE`` record and
   exactly one field of it, or (for the two condition cases) not at all.
4. **Identity and geometry after parsing** — an independent reader of the raw
   ``.epru`` records re-derives the board uuid, title, layer stack, the shared
   footprint and the pad centres, and asserts the five lines' layer, net,
   endpoints and widths against a table restated in this file.
5. **The real parser consumes it** — ``boardwise pcb net-path`` walks the
   supply feed on ``nominal`` and reports the ``gap`` sample as NOT_PROVEN,
   which also proves the archive is not a test-only dialect.
6. **Reproducibility** — two calls into different directories are byte
   identical (``.epro2`` and ``.json``), with fixed ZIP member order/date.

The controls are unsigned development samples; nothing here reads a real
project, the network or the editor.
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
from tools.review_quality_068_power_cases import CASES, SCENARIO, write_cases

FIXED_MEMBER_DATE = (2020, 1, 1, 0, 0, 0)
MEMBERS = ["project2.json", "board.epru"]

#: Restated here on purpose: the test may not inherit the writer's own tables.
EXPECTED_SCENARIO = {
    "supply": ["J1.1", "J2.1"],
    "sense": ["J1.1", "TP1.1"],
    "return": ["J3.1", "J4.1"],
    "sense_current_a": 0,
    "current_a": 3,
    "copper_um": 35,
}

EXPECTED_PADS = {
    "J1": ((0.0, 0.0), "VBUS"),
    "J2": ((1200.0, 0.0), "VBUS"),
    "TP1": ((400.0, 400.0), "VBUS"),
    "J3": ((1200.0, -500.0), "GND"),
    "J4": ((0.0, -500.0), "GND"),
}

EXPECTED_LINES = {
    "feed-in": {
        "net": "VBUS",
        "start": (0.0, 0.0),
        "end": (400.0, 0.0),
        "width": 80.0,
    },
    "feed-neck": {
        "net": "VBUS",
        "start": (400.0, 0.0),
        "end": (800.0, 0.0),
        "width": 80.0,
    },
    "feed-out": {
        "net": "VBUS",
        "start": (800.0, 0.0),
        "end": (1200.0, 0.0),
        "width": 80.0,
    },
    "sense-tap": {
        "net": "VBUS",
        "start": (400.0, 0.0),
        "end": (400.0, 400.0),
        "width": 8.0,
    },
    "return": {
        "net": "GND",
        "start": (1200.0, -500.0),
        "end": (0.0, -500.0),
        "width": 100.0,
    },
}

#: The single record field each copper case is allowed to change.
CASE_OVERRIDES = {
    "thin_tap": {"sense-tap": {"width": 4.0}},
    "main_neck": {"feed-neck": {"width": 20.0}},
    "moved_neck": {"feed-out": {"width": 20.0}},
    "return_neck": {"return": {"width": 20.0}},
    "gap": {"feed-neck": {"endX": 600.0}},
    "return_gap": {"return": {"endX": 200.0}},
}

DROPPED_KEYS = {"no_current": "current_a", "no_thickness": "copper_um"}


def _write(directory: Path) -> dict[str, Path]:
    write_cases(directory)
    return {name: directory / f"{name}.epro2" for name in CASES}


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# an independent reader of the archive's raw records
# ---------------------------------------------------------------------------
def _raw_rows(path: Path) -> list[dict]:
    """Decode ``{envelope}||{body}|`` lines without any boardwise parser."""
    with zipfile.ZipFile(path) as archive:
        names = [info.filename for info in archive.infolist()]
        assert names == MEMBERS, names
        text = archive.read("board.epru").decode("utf-8-sig")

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


def _row_multiset(path: Path) -> Counter:
    return Counter(
        json.dumps(
            [row["document"], row["type"], row["id"], row["body"]],
            sort_keys=True,
            ensure_ascii=False,
        )
        for row in _raw_rows(path)
    )


def _scenario_of(path: Path) -> dict:
    return json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))


def _board_view(path: Path) -> dict:
    """Re-derive identity and geometry straight from the raw records."""
    rows = _raw_rows(path)

    template: dict[str, dict] = {}
    for row in rows:
        document = row["document"] or ("", "")
        if document[0] == "FOOTPRINT" and row["type"] == "PAD":
            template[document[1]] = row

    heads = {
        row["body"]["docType"]: row["body"]
        for row in rows
        if row["type"] == "DOCHEAD"
    }
    pcb_document = ("PCB", str(heads["PCB"]["uuid"]))

    title = next(
        row["body"]["title"]
        for row in rows
        if row["type"] == "META" and row["document"] == pcb_document
    )
    layers = {
        row["body"]["layerName"]: row["body"]["layerType"]
        for row in rows
        if row["type"] == "LAYER" and row["document"] == pcb_document
    }
    physical_layers = sum(
        1
        for row in rows
        if row["type"] == "LAYER_PHYS" and row["document"] == pcb_document
    )

    components: dict[str, dict] = {}
    designators: dict[str, str] = {}
    footprints: dict[str, str] = {}
    nets: dict[tuple[str, str], str] = {}
    lines: dict[str, dict] = {}
    for row in rows:
        if row["document"] != pcb_document:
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
        elif row["type"] == "LINE":
            lines[str(row["id"])] = body

    pads: dict[str, dict] = {}
    for component_id, component in components.items():
        assert float(component.get("rotation", 0.0) or 0.0) == 0.0
        assert int(component["layerId"]) == 1
        pad = template[footprints[component_id]]
        default_pad = pad["body"]["defaultPad"]
        centre = (
            float(component["x"]) + float(pad["body"].get("centerX") or 0.0),
            float(component["y"]) + float(pad["body"].get("centerY") or 0.0),
        )
        pads[designators[component_id]] = {
            "center": centre,
            "net": nets[(component_id, str(pad["id"]))],
            "shape": default_pad["padType"],
            "width": float(default_pad["width"]),
            "height": float(default_pad["height"]),
            "plated": pad["body"].get("plated"),
        }

    return {
        "pcb_uuid": str(heads["PCB"]["uuid"]),
        "title": title,
        "layers": layers,
        "physical_layers": physical_layers,
        "footprint_uuid": str(heads["FOOTPRINT"]["uuid"]),
        "footprint_title": next(
            row["body"]["title"]
            for row in rows
            if row["type"] == "META"
            and row["document"] == ("FOOTPRINT", str(heads["FOOTPRINT"]["uuid"]))
        ),
        "pads": pads,
        "lines": lines,
    }


def _expected_lines(name: str) -> dict[str, dict]:
    expected = {ident: dict(fields) for ident, fields in EXPECTED_LINES.items()}
    for ident, fields in CASE_OVERRIDES.get(name, {}).items():
        if "width" in fields:
            expected[ident]["width"] = fields["width"]
        if "endX" in fields:
            expected[ident]["end"] = (
                fields["endX"],
                expected[ident]["end"][1],
            )
    return expected


# ---------------------------------------------------------------------------
# 1. the writer's contract
# ---------------------------------------------------------------------------
def test_case_order_pins_the_declared_chain() -> None:
    assert CASES == (
        "nominal",
        "thin_tap",
        "main_neck",
        "moved_neck",
        "return_neck",
        "no_current",
        "no_thickness",
        "gap",
        "return_gap",
    )
    assert SCENARIO == EXPECTED_SCENARIO


def test_writer_fills_an_existing_directory_with_one_pair_per_case(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "inputs"
    directory.mkdir()
    (directory / "sentinel.txt").write_text("keep", encoding="utf-8")

    assert write_cases(directory) is None

    assert sorted(p.name for p in directory.glob("*.epro2")) == sorted(
        f"{name}.epro2" for name in CASES
    )
    assert sorted(p.name for p in directory.glob("*.json")) == sorted(
        f"{name}.json" for name in CASES
    )
    assert (directory / "sentinel.txt").read_text(encoding="utf-8") == "keep"

    before = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.iterdir()
        if path.suffix in {".epro2", ".json"}
    }
    write_cases(directory)
    after = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.iterdir()
        if path.suffix in {".epro2", ".json"}
    }
    assert after == before


# ---------------------------------------------------------------------------
# 2. the work condition, exactly
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", CASES)
def test_scenario_json_is_the_frozen_condition(tmp_path: Path, name: str) -> None:
    path = _write(tmp_path)[name]
    text = path.with_suffix(".json").read_text(encoding="utf-8")
    expected = dict(EXPECTED_SCENARIO)
    if name in DROPPED_KEYS:
        del expected[DROPPED_KEYS[name]]

    assert json.loads(text) == expected, name
    assert text == json.dumps(
        expected, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"


# ---------------------------------------------------------------------------
# 3. one stated variable per case, measured on the archive records
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", CASES[1:])
def test_each_variant_differs_from_nominal_in_exactly_one_place(
    tmp_path: Path, name: str
) -> None:
    paths = _write(tmp_path)
    nominal_rows = _row_multiset(paths["nominal"])
    rows = _row_multiset(paths[name])
    nominal_scenario = _scenario_of(paths["nominal"])
    scenario = _scenario_of(paths[name])

    if name in DROPPED_KEYS:
        # The two condition cases touch the JSON, never the copper.
        assert rows == nominal_rows, name
        dropped = DROPPED_KEYS[name]
        assert set(nominal_scenario) - set(scenario) == {dropped}
        assert {
            key: value for key, value in nominal_scenario.items() if key != dropped
        } == scenario
        return

    assert scenario == nominal_scenario, name
    removed = nominal_rows - rows
    added = rows - nominal_rows
    assert sum(removed.values()) == 1, name
    assert sum(added.values()) == 1, name
    _, old_type, old_id, old_body = json.loads(next(iter(removed)))
    _, new_type, new_id, new_body = json.loads(next(iter(added)))
    assert old_type == new_type == "LINE"
    assert old_id == new_id
    assert set(old_body) == set(new_body)
    changed = [key for key in old_body if old_body[key] != new_body[key]]
    expected = CASE_OVERRIDES[name][old_id]
    assert changed == list(expected), (name, changed)
    assert new_body[changed[0]] == expected[changed[0]]


# ---------------------------------------------------------------------------
# 4. identity and geometry, re-derived from the raw records
# ---------------------------------------------------------------------------
def test_identity_layers_and_footprint_are_shared_by_all_cases(
    tmp_path: Path,
) -> None:
    paths = _write(tmp_path)
    for name in CASES:
        view = _board_view(paths[name])
        assert view["pcb_uuid"] == "pcb-068q1d", name
        assert view["title"] == "PCB1", name
        assert view["layers"] == {
            "Top Layer": "TOP",
            "Bottom Layer": "BOTTOM",
        }, name
        assert view["physical_layers"] == 2, name
        assert view["footprint_uuid"] == "fp-068q1", name
        assert view["footprint_title"] == "FP-068Q1-SMD-1P", name


@pytest.mark.parametrize("name", CASES)
def test_raw_geometry_and_nets_match_the_declared_case(
    tmp_path: Path, name: str
) -> None:
    view = _board_view(_write(tmp_path)[name])

    assert set(view["pads"]) == set(EXPECTED_PADS), name
    for designator, (centre, net) in EXPECTED_PADS.items():
        pad = view["pads"][designator]
        assert pad["center"] == centre, (name, designator)
        assert pad["net"] == net, (name, designator)
        assert pad["shape"] == "RECT", (name, designator)
        assert (pad["width"], pad["height"]) == (60.0, 60.0), (name, designator)
        assert pad["plated"] is True, (name, designator)

    expected = _expected_lines(name)
    assert set(view["lines"]) == set(expected), name
    for ident, fields in expected.items():
        body = view["lines"][ident]
        assert body["netName"] == fields["net"], (name, ident)
        assert int(body["layerId"]) == 1, (name, ident)
        assert (
            float(body["startX"]),
            float(body["startY"]),
        ) == fields["start"], (name, ident)
        assert (
            float(body["endX"]),
            float(body["endY"]),
        ) == fields["end"], (name, ident)
        assert float(body["width"]) == fields["width"], (name, ident)


def test_nominal_lines_stitch_the_pads_into_one_supply_and_one_return(
    tmp_path: Path,
) -> None:
    view = _board_view(_write(tmp_path)["nominal"])
    pads = {designator: pad["center"] for designator, pad in view["pads"].items()}
    lines = view["lines"]

    assert (lines["feed-in"]["startX"], lines["feed-in"]["startY"]) == pads["J1"]
    assert (lines["feed-out"]["endX"], lines["feed-out"]["endY"]) == pads["J2"]
    assert (lines["feed-in"]["endX"], lines["feed-in"]["endY"]) == (
        lines["feed-neck"]["startX"],
        lines["feed-neck"]["startY"],
    )
    assert (lines["feed-neck"]["endX"], lines["feed-neck"]["endY"]) == (
        lines["feed-out"]["startX"],
        lines["feed-out"]["startY"],
    )
    # The sense tap leaves the feed exactly where the measurement seam begins
    # and lands on TP1's centre, so it taps the neck rather than bridging it.
    assert (lines["sense-tap"]["startX"], lines["sense-tap"]["startY"]) == (
        lines["feed-neck"]["startX"],
        lines["feed-neck"]["startY"],
    )
    assert (lines["sense-tap"]["endX"], lines["sense-tap"]["endY"]) == pads["TP1"]
    assert (lines["return"]["startX"], lines["return"]["startY"]) == pads["J3"]
    assert (lines["return"]["endX"], lines["return"]["endY"]) == pads["J4"]


# ---------------------------------------------------------------------------
# 5. the real parser consumes the archive
# ---------------------------------------------------------------------------
def test_the_real_parser_walks_the_feed_and_reports_the_two_gaps(
    tmp_path: Path,
) -> None:
    paths = _write(tmp_path)

    code, out, err = _run(
        ["pcb", "net-path", str(paths["nominal"]), "--from", "J1.1", "--to", "J2.1"]
    )
    assert out, f"the command answered on stderr only: {err}"
    report = json.loads(out)
    assert code == 0
    assert report["verdict"] == "CONNECTED"
    assert report["source"]["container"] == ".epro2"
    assert report["source"]["boardCount"] == 1
    assert report["source"]["title"] == "PCB1"
    kinds = [row["kind"] for row in report["path"]]
    assert kinds[0] == "pad" and kinds[-1] == "pad"
    assert [row["id"] for row in report["path"] if row["kind"] == "track"] == [
        "feed-in",
        "feed-neck",
        "feed-out",
    ]
    elements = report["coverage"]["elements"]
    # Coverage is scoped to the queried net: three VBUS pads, four VBUS lines.
    assert elements["pads"] == 3
    assert elements["tracks"] == 4

    for name, start, goal in (
        ("gap", "J1.1", "J2.1"),
        ("return_gap", "J3.1", "J4.1"),
    ):
        code, out, err = _run(
            [
                "pcb",
                "net-path",
                str(paths[name]),
                "--from",
                start,
                "--to",
                goal,
            ]
        )
        assert out, f"{name}: the command answered on stderr only: {err}"
        report = json.loads(out)
        assert code == 2, name
        assert report["verdict"] == "NOT_PROVEN", name
        assert report["path"] == [], name
        assert report["errors"] == [] and report["unknown"] == [], name


# ---------------------------------------------------------------------------
# 6. reproducibility
# ---------------------------------------------------------------------------
def test_two_directories_are_byte_identical_with_fixed_member_metadata(
    tmp_path: Path,
) -> None:
    first = _write(tmp_path / "a")
    second = _write(tmp_path / "b" / "deeper")

    for name in CASES:
        for suffix in (".epro2", ".json"):
            left = first[name].with_suffix(suffix).read_bytes()
            right = second[name].with_suffix(suffix).read_bytes()
            assert left == right, (name, suffix)
            assert hashlib.sha256(left).hexdigest() == hashlib.sha256(right).hexdigest()

        with zipfile.ZipFile(first[name]) as archive:
            infos = archive.infolist()
            assert [info.filename for info in infos] == MEMBERS, name
            assert all(info.date_time == FIXED_MEMBER_DATE for info in infos), name
            assert all(info.compress_type == zipfile.ZIP_STORED for info in infos), name
