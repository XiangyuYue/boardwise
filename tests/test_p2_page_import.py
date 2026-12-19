"""P2d: original page -> LayoutPlan zero-offset adapter has teeth.

The fixture is a synthetic standalone page (no real board, no editor).  The
mutation tests reseal the tampered layout/sidecar themselves: verify must still
go red from the same-hash source, not merely from a stale bundle digest.
"""
from __future__ import annotations

import copy
import hashlib
import json

import pytest

from boardwise.core.layoutplan import LayoutPlan
from boardwise.engines import layoutgeometry
from boardwise.engines.pageimport import (
    PageImportError,
    UnsupportedPageError,
    _bundle_digest,
    _sha,
    import_page,
    verify_page_import,
)
from boardwise.parsers.schematic import build_schematic_model
from test_038_eprj3 import _record, _symbol


def _attr(ident, parent, key, value, **kw):
    return _record({"type": "ATTR", "id": ident},
                   {"parentId": parent, "key": key, "value": value, **kw})


def _page(tmp_path, *, sheet=True, with_headless=True):
    rows = [_record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"})]
    if sheet:
        rows += [
            _attr("f-w", "frame", "Width", "900"),
            _attr("f-h", "frame", "Height", "600"),
            _attr("f-s", "frame", "Page Size", "Custom"),
        ]
    rows += [
        _record({"type": "COMPONENT", "id": "frame"},
                {"x": 0, "y": 0, "rotation": 0, "isMirror": False}),
        _record({"type": "META", "id": "meta-frame"}, {"docType": "SCH_PAGE"}),
        _record({"type": "COMPONENT", "id": "c-u1"},
                {"partId": "inst-u1", "x": 100, "y": -200, "rotation": 90,
                 "isMirror": False, "zIndex": 10}),
        _attr("a-des", "c-u1", "Designator", "U1", x=110, y=-210,
              valueVisible=True, fontSize=12, align="LEFT_BOTTOM", rotation=0),
        _attr("a-sym", "c-u1", "Symbol", "sym-1"),
        _attr("a-dev", "c-u1", "Device", "dev-1"),
        _attr("a-val", "c-u1", "Value", "10k"),
        _attr("a-mpn", "c-u1", "Manufacturer Part", "MPN1"),
        # Placeholders must resolve in the plan but stay raw in the sidecar.
        _attr("a-name-v", "c-u1", "Name", "={Value}", x=110, y=-200,
              valueVisible=True, fontSize=10, align="LEFT_BOTTOM", rotation=0),
        _attr("a-name-m", "c-u1", "Name", "={Manufacturer Part}", x=110, y=-190,
              valueVisible=True, fontSize=10, align="LEFT_BOTTOM", rotation=0),
        # A null Name uses the existing device_name; an empty one must not guess.
        _attr("a-name-n", "c-u1", "Name", None, x=110, y=-180,
              valueVisible=True, fontSize=10, align="LEFT_BOTTOM", rotation=0),
        _attr("a-name-e", "c-u1", "Name", "   ", x=110, y=-170,
              valueVisible=True, fontSize=10, align="LEFT_BOTTOM", rotation=0),
        _attr("a-name-h", "c-u1", "Name", "HIDDEN", x=110, y=-160,
              valueVisible=False, fontSize=10, align="LEFT_BOTTOM", rotation=0),
    ]
    # Explicit T: the shared vertex (200,-200) has three source edges and a
    # same-net mid-span anchor.  The cross at (220,-200) is interior to two runs.
    rows.append(_record({"type": "WIRE", "id": "w-t"}, {"zIndex": 40}))
    for i, (a, b, c, d) in enumerate(((100.0, -200.0, 200.0, -200.0),
                                (200.0, -200.0, 200.0, -250.0),
                                (200.0, -200.0, 250.0, -200.0))):
        rows.append(_record({"type": "LINE", "id": f"lt-{i}"},
                            {"lineGroup": "w-t", "startX": a, "startY": b,
                             "endX": c, "endY": d}))
    rows.append(_attr("net-sig", "w-t", "NET", "SIG", x=150, y=-200,
                      rotation=0, valueVisible=True, fontSize=10, align="CENTER_BOTTOM"))
    rows.append(_record({"type": "WIRE", "id": "w-x"}, {"zIndex": 41}))
    rows.append(_record({"type": "LINE", "id": "lx-v"},
                        {"lineGroup": "w-x", "startX": 220, "startY": -180,
                         "endX": 220, "endY": -260}))
    if with_headless:
        rows.append(_record({"type": "LINE", "id": "h-line"},
                            {"lineGroup": "no-head", "startX": 500, "startY": -100,
                             "endX": 520, "endY": -100}))
    rows += _symbol("sym-1", "RES-10K", [("1", -20.0, 0.0), ("2", 20.0, 0.0)],
                    ["A", "B"])
    rows.append(_record({"type": "RECT", "id": "sym-body"},
                        {"dotX1": -10, "dotY1": -5, "dotX2": 10, "dotY2": 5}))
    rows += [
        _record({"type": "DOCHEAD"}, {"docType": "DEVICE", "uuid": "dev-1", "editVersion": "2.3.0"}),
        _record({"type": "META", "id": "meta-dev"},
                {"title": "RES-10K", "docType": "DEVICE",
                 "attributes": {"Symbol": "sym-1", "Name": "RES-10K", "Value": "10k",
                                "Manufacturer Part": "MPN1", "Manufacturer": "TestCo",
                                "Supplier Part": "C1"}}),
    ]
    path = tmp_path / "P1.esch2"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _reseal(layout_dict, sidecar):
    """Recompute every hash an attacker could recompute; source still wins."""
    unsigned = copy.deepcopy(layout_dict)
    for key in ("geometrySha256", "provenanceSha256", "verdict"):
        unsigned.pop(key, None)
    plan = LayoutPlan.from_dict(unsigned)
    side = copy.deepcopy(sidecar)
    side["layoutGeometrySha256"] = plan.geometry_sha256()
    side["layoutDocumentSha256"] = _sha(plan.to_jsonable())
    side["bundleSha256"] = _bundle_digest(plan, side)
    return plan, side


def test_import_zero_offset_geometry_sidecar_and_roundtrip(tmp_path):
    path = _page(tmp_path)
    layout, profiles, page_box, sidecar = import_page(path)
    raw_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert sidecar["sourceSha256"] == raw_sha == layout.target.snapshot_sha256
    assert page_box == (0.0, 0.0, 900.0, 600.0)
    assert sidecar["pageBox"] == [0.0, 0.0, 900.0, 600.0]

    part = layout.part("c-u1")
    assert part is not None
    assert (part.reference, part.x, part.y, part.rotation, part.mirror) == ("U1", 100.0, 200.0, 90.0, False)
    assert part.symbol_ref in profiles
    assert part.symbol_hash == profiles[part.symbol_ref].geometry_hash()
    assert sidecar["instances"][0]["recordId"] == "c-u1"
    assert sidecar["instances"][0]["partId"] == "inst-u1"
    assert sidecar["instances"][0]["unitCount"] == profiles[part.symbol_ref].unit_count

    # Every pin is projected through the existing ruler and equals model.pin_wires.
    pin_positions = layoutgeometry.pin_points(layout, profiles)["U1"]
    model = build_schematic_model(path)
    model_pins = {(ref, num): entry for (ref, num), entry in model.pin_wires["pins"].items()
                  if ref == "U1"}
    assert set(pin_positions) == {num for _, num in model_pins}
    for (ref, num), (page, mx, my) in model_pins.items():
        x, y = pin_positions[num]
        assert page == "page-1"
        assert abs(x - mx) < 0.011 and abs(y - my) < 0.011
    assert sidecar["pinValidation"]["count"] == len(pin_positions)
    assert sidecar["pinValidation"]["maxDelta"] <= 0.011

    # Wire endpoints and labels are canvas coordinates (y was negated once).
    edges = {tuple(sorted((tuple(seg.points[i]), tuple(seg.points[i + 1]))))
             for seg in layout.segments for i in range(len(seg.points) - 1)}
    assert (((100.0, 200.0), (200.0, 200.0))) in edges
    assert (((200.0, 200.0), (200.0, 250.0))) in edges
    assert (((220.0, 180.0), (220.0, 260.0))) in edges
    assert not any(point[0] in (500.0, 520.0) and abs(point[1] - 100.0) < 1e-9
                   for edge in edges for point in edge)
    assert sum(seg.net == "SIG" for seg in layout.segments) == 2
    assert any(label.net == "SIG" and (label.x, label.y) == (150.0, 200.0)
               for label in layout.labels)

    # Explicit T only: vertex degree >= 3; the interior right-angle crossing is not T.
    assert [(j.net, j.x, j.y) for j in layout.junctions] == [("SIG", 200.0, 200.0)]
    assert sidecar["junctions"][0]["degree"] == 3
    assert (220.0, 200.0) not in {(j.x, j.y) for j in layout.junctions}

    # ATTR identities/raw values survive; placeholders resolve once for display.
    texts = [(t.kind, t.text) for t in layout.texts]
    assert ("reference", "U1") in texts
    assert ("value", "10k") in texts
    assert ("value", "MPN1") in texts
    assert ("value", "RES-10K") in texts
    assert not any("={" in t.text for t in layout.texts)
    assert not any(t.text in ("HIDDEN", "   ") for t in layout.texts)
    by_record = {row["recordId"]: row for row in sidecar["attrs"]}
    assert by_record["a-name-v"]["rawValue"] == "={Value}"
    assert by_record["a-name-m"]["rawValue"] == "={Manufacturer Part}"
    assert by_record["a-name-v"]["resolvedValue"] == "10k"
    assert by_record["a-name-m"]["resolvedValue"] == "MPN1"
    assert by_record["a-name-n"]["resolvedValue"] == "RES-10K"
    assert by_record["a-name-e"]["resolvedValue"] is None
    assert by_record["a-name-e"]["textBox"] is None
    assert by_record["a-name-h"]["textBox"] is None
    assert by_record["a-name-h"]["valueVisible"] is False
    assert by_record["a-des"]["textBoxBasis"]["ruler"] == "svgpreview._source_text"
    assert by_record["a-des"]["textBox"] == [list(t.bbox) for t in layout.texts if t.text == "U1"][0]
    assert sidecar["labels"][0]["textBoxBasis"]["role"] == "net"
    assert any(attr["key"] == "NET" for attr in sidecar["rawAttrs"])

    # The headless LINE is disclosed, not wired or silently lost.
    headless = [u for u in sidecar["unsupported"] if u["kind"] == "headless-line"]
    assert len(headless) == 1
    assert headless[0]["recordId"] == "h-line"
    assert headless[0]["start"] == [500, -100] and headless[0]["end"] == [520, -100]
    assert headless[0]["canvasStart"] == [500, 100]
    assert headless[0]["editable"] is False
    assert sidecar["unsupported"] and not layout.evidence.checked
    assert layout.evidence.verdict == "not-run"

    # Serialization round-trip and independent reread both pass.
    dumped = json.loads(json.dumps(layout.to_jsonable(), ensure_ascii=False))
    side_dumped = json.loads(json.dumps(sidecar, ensure_ascii=False))
    assert LayoutPlan.from_dict(dumped).to_jsonable() == layout.to_jsonable()
    rebuilt = verify_page_import(path, dumped, side_dumped)
    assert rebuilt.layout.to_jsonable() == layout.to_jsonable()
    assert rebuilt.sidecar == sidecar

    with pytest.raises(UnsupportedPageError) as excinfo:
        import_page(path, strict=True)
    assert any(item["recordId"] == "h-line" for item in excinfo.value.unsupported)


def test_layout_mutations_stay_red_after_resealing(tmp_path):
    path = _page(tmp_path)
    result = import_page(path)
    original = result.layout.to_jsonable()
    side = result.sidecar

    def red(mutator):
        changed = copy.deepcopy(original)
        mutator(changed)
        plan, resealed = _reseal(changed, side)
        with pytest.raises(PageImportError):
            verify_page_import(path, plan, resealed)

    red(lambda d: d["parts"][0].__setitem__("y", -d["parts"][0]["y"]))       # double flip y
    red(lambda d: d["parts"][0].__setitem__("mirror", not d["parts"][0]["mirror"]))
    red(lambda d: d["segments"][0]["points"][0].__setitem__(0,
                                                             d["segments"][0]["points"][0][0] + 1))
    red(lambda d: d.__setitem__("junctions", []))                           # missing T
    red(lambda d: d["texts"].pop(0))                                        # lost text

    changed = copy.deepcopy(original)
    changed["parts"][0].pop("y")                                            # unreadable y
    with pytest.raises(PageImportError):
        verify_page_import(path, changed, side)


def test_sidecar_tamper_and_wrong_source_are_refused(tmp_path):
    path = _page(tmp_path)
    result = import_page(path)
    layout = result.layout.to_jsonable()
    side = result.sidecar

    changed = copy.deepcopy(side)
    changed["sourceSha256"] = "0" * 64
    with pytest.raises(PageImportError):
        verify_page_import(path, layout, changed)

    changed = copy.deepcopy(side)
    changed["bundleSha256"] = "0" * 64
    with pytest.raises(PageImportError):
        verify_page_import(path, layout, changed)

    # A recomputed bundle is still refused because the source is independently reread.
    changed = copy.deepcopy(side)
    changed["pageUuid"] = "some-other-page"
    plan, changed = _reseal(layout, changed)
    with pytest.raises(PageImportError):
        verify_page_import(path, plan, changed)

    other_dir = tmp_path / "other"
    other_dir.mkdir()
    other_path = _page(other_dir, with_headless=False)
    with pytest.raises(PageImportError):
        verify_page_import(other_path, layout, side)


def test_missing_declared_sheet_is_refused_not_defaulted(tmp_path):
    path = _page(tmp_path, sheet=False)
    with pytest.raises(PageImportError) as excinfo:
        import_page(path)
    message = str(excinfo.value)
    assert "sheet" in message or "Width" in message
    assert "A4" not in message or "defaulting to A4 is forbidden" in message


def _extended_page(tmp_path, *, mirror=False, with_remote=False,
                   with_hidden=False, with_placeholder=False, with_headless=True):
    """The old synthetic page plus optional page-only records before SYMBOL."""
    path = _page(tmp_path, with_headless=with_headless)
    rows = path.read_text(encoding="utf-8").splitlines()
    if mirror:
        rows = [row.replace('"isMirror":false', '"isMirror":true')
                if '"partId":"inst-u1"' in row else row for row in rows]
    extra = []
    if with_remote:
        extra += [
            _record({"type": "WIRE", "id": "w-far"}, {"zIndex": 43}),
            _record({"type": "LINE", "id": "remote"},
                    {"lineGroup": "w-far", "startX": 500, "startY": -400,
                     "endX": 600, "endY": -400}),
            _attr("a-remote", "w-far", "NET", "SIG", x=500, y=-400,
                  rotation=0, valueVisible=True, fontSize=11, align="LEFT_BOTTOM"),
        ]
    if with_hidden:
        extra += [
            _record({"type": "WIRE", "id": "w-h"}, {"zIndex": 44}),
            _record({"type": "LINE", "id": "lh"},
                    {"lineGroup": "w-h", "startX": 300, "startY": -300,
                     "endX": 350, "endY": -300}),
            _attr("a-hidden", "w-h", "NET", "HIDDEN_NET", x=300, y=-300,
                  rotation=0, valueVisible=False, fontSize=13, align="CENTER_BOTTOM"),
        ]
    if with_placeholder:
        extra += [
            _record({"type": "WIRE", "id": "w-p"}, {"zIndex": 45}),
            _record({"type": "LINE", "id": "lp"},
                    {"lineGroup": "w-p", "startX": 500, "startY": -300,
                     "endX": 550, "endY": -300}),
            _attr("a-placeholder", "w-p", "NET", "={Value}", x=500, y=-300,
                  rotation=0, valueVisible=True, fontSize=10, align="CENTER_BOTTOM"),
        ]
    at = next(i for i, row in enumerate(rows) if '"docType":"SYMBOL"' in row)
    rows[at:at] = extra
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_clean_page_strict_positive_and_mirrored_pins(tmp_path):
    for mirror in (False, True):
        folder = tmp_path / str(mirror)
        folder.mkdir()
        path = _extended_page(folder, mirror=mirror, with_headless=False)
        result = import_page(path, strict=True)
        assert result.complete and result.sidecar["unsupported"] == []
        assert result.layout.parts[0].mirror is mirror
        pins = layoutgeometry.pin_points(result.layout, result.profiles)["U1"]
        model = build_schematic_model(path)
        expected = {(ref, num): entry for (ref, num), entry in model.pin_wires["pins"].items()
                    if ref == "U1" and entry[0] == "page-1"}
        assert set(pins) == {num for _, num in expected}
        for (_, num), (_, mx, my) in expected.items():
            x, y = pins[num]
            assert abs(x - mx) < 0.011 and abs(y - my) < 0.011
        assert result.sidecar["pinValidation"]["count"] == len(pins)
        assert result.sidecar["pinValidation"]["maxDelta"] <= 0.011


def test_remote_same_net_source_font_hidden_net_and_placeholder(tmp_path):
    path = _extended_page(tmp_path, with_remote=True, with_hidden=True,
                          with_placeholder=True, with_headless=False)
    result = import_page(path)
    side = result.sidecar
    labels = {row["recordId"]: row for row in side["labels"]}

    # The far SIG wire shares the net name but has no edge at the T vertex.
    junction, = side["junctions"]
    assert (junction["net"], junction["x"], junction["y"]) == ("SIG", 200.0, 200.0)
    assert junction["degree"] == 3 and junction["groups"] == ["w-t"]
    assert any(seg.net == "SIG" and (500.0, 400.0) in seg.points
               for seg in result.layout.segments)

    # The NET row's own font/align determines its box; its anchor does not move.
    visible = labels["net-sig"]
    assert visible["textMode"] == "native"
    assert visible["textBoxBasis"]["role"] == "net"
    assert visible["textBoxBasis"]["align"] == "CENTER_BOTTOM"
    assert visible["textBoxBasis"]["fontSize"] == 10
    assert visible["bbox"] == [141.385, 200.0, 158.615, 210.0]
    plan_label = result.layout.labels[visible["layoutIndex"]]
    assert plan_label.text_mode == "native" and plan_label.bbox == tuple(visible["bbox"])
    assert (plan_label.x, plan_label.y) == (150.0, 200.0)

    # valueVisible False keeps the label/electrical name but hides the text.
    hidden = labels["a-hidden"]
    assert hidden["valueVisible"] is False and hidden["textMode"] == "native-hidden"
    assert hidden["textBoxBasis"]["fontSize"] == 13
    hidden_label = result.layout.labels[hidden["layoutIndex"]]
    assert hidden_label.net == hidden_label.text == "HIDDEN_NET"
    assert hidden_label.text_mode == "native-hidden"
    assert hidden_label.bbox == tuple(hidden["bbox"])
    assert any(seg.net == "HIDDEN_NET" for seg in result.layout.segments)

    # A visible non-empty placeholder is disclosed, never emitted as a label.
    placeholder = labels["a-placeholder"]
    assert placeholder["layoutIndex"] is None and placeholder["bbox"] is None
    assert not any(label.net == "={Value}" for label in result.layout.labels)
    assert any(row["kind"] == "net-label-placeholder"
               and row["recordId"] == "a-placeholder"
               and row["valueVisible"] is True
               for row in side["unsupported"])

    # No SYMBOL-document rows are page primitives or raw page attributes.
    raw_ids = {row["recordId"] for row in side["rawAttrs"]}
    assert {"net-sig", "a-hidden", "a-placeholder"} <= raw_ids
    assert not ({"n0", "e1"} & raw_ids)
    assert not any(row.get("primitive") in ("PIN", "RECT")
                   for row in side["unsupported"])


def _insert_page_rows(path, extra):
    rows = path.read_text(encoding="utf-8").splitlines()
    at = next(i for i, row in enumerate(rows) if '"docType":"SYMBOL"' in row)
    rows[at:at] = extra
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_verify_mapping_requires_complete_canonical_json(tmp_path):
    path = _page(tmp_path, with_headless=False)
    result = import_page(path, strict=True)
    doc = result.layout.to_jsonable()
    assert verify_page_import(path, doc, result.sidecar).layout.to_jsonable() == doc

    missing_geometry = copy.deepcopy(doc)
    geometry = missing_geometry.pop("geometrySha256")
    assert len(geometry) == 64
    with pytest.raises(PageImportError, match=r"layout document.*missing.*geometrySha256"):
        verify_page_import(path, missing_geometry, result.sidecar)

    missing_verdict = copy.deepcopy(doc)
    missing_verdict.pop("verdict")
    with pytest.raises(PageImportError, match=r"layout document.*missing.*verdict"):
        verify_page_import(path, missing_verdict, result.sidecar)

    # 100 is the same number to a coercing reader, but not the float the
    # canonical reread document contains: the raw JSON type must match too.
    wrong_type = copy.deepcopy(doc)
    assert isinstance(wrong_type["parts"][0]["x"], float)
    wrong_type["parts"][0]["x"] = 100
    with pytest.raises(PageImportError, match=r"layout document.*(canonical|readable)"):
        verify_page_import(path, wrong_type, result.sidecar)

    non_finite = copy.deepcopy(doc)
    non_finite["parts"][0]["x"] = float("nan")
    with pytest.raises(PageImportError, match=r"layout document.*finite"):
        verify_page_import(path, non_finite, result.sidecar)


def test_allocator_metadata_and_line_records_are_sidecar_only(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    plain_path = _page(plain, with_headless=False)
    baseline = import_page(plain_path, strict=True)

    metadata_dir = tmp_path / "metadata"
    metadata_dir.mkdir()
    metadata_path = _insert_page_rows(
        _page(metadata_dir, with_headless=False),
        [
            _record({"type": "ELE_PLACEHOLDER", "id": "alloc-attr"},
                    {"dataType": "ATTR", "max": 3561}),
            _record({"type": "ELE_PLACEHOLDER", "id": "alloc-attr-2"},
                    {"dataType": "ATTR", "max": 7}),
        ],
    )
    result = import_page(metadata_path, strict=True)
    assert result.complete and result.sidecar["unsupported"] == []
    # Allocator slots are not primitives, pins, labels or electrical edges.
    # Source/target digests (and the derived geometry seal that binds them)
    # follow the different file bytes; every geometry/content field must match.
    ignored = {"source", "target", "geometrySha256"}
    assert ({key: value for key, value in result.layout.to_jsonable().items()
             if key not in ignored}
            == {key: value for key, value in baseline.layout.to_jsonable().items()
                if key not in ignored})
    assert [row["recordId"] for row in result.sidecar["allocatorMetadata"]] == [
        "alloc-attr", "alloc-attr-2",
    ]
    first = result.sidecar["allocatorMetadata"][0]
    assert first["page"] == "page-1"
    assert first["type"] == "ELE_PLACEHOLDER"
    assert first["dataType"] == "ATTR" and first["max"] == 3561
    assert first["body"] == {"dataType": "ATTR", "max": 3561}
    assert not any(row.get("recordId") in {"alloc-attr", "alloc-attr-2"}
                   for row in result.sidecar["unsupported"])

    lines = {row["recordId"]: row for row in result.sidecar["lines"]}
    assert set(lines) == {"lt-0", "lt-1", "lt-2", "lx-v"}
    assert lines["lt-0"]["page"] == "page-1"
    assert lines["lt-0"]["group"] == "w-t"
    assert lines["lt-0"]["start"] == [100.0, -200.0]
    assert lines["lt-0"]["end"] == [200.0, -200.0]
    assert lines["lt-0"]["canvasStart"] == [100.0, 200.0]
    assert lines["lt-0"]["canvasEnd"] == [200.0, 200.0]
    assert lines["lx-v"]["group"] == "w-x"
    assert lines["lx-v"]["end"] == [220.0, -260.0]
    assert lines["lx-v"]["canvasEnd"] == [220.0, 260.0]

    # The headless LINE is still disclosed as unsupported, while its raw row
    # also survives in the complete source line inventory.
    headless_dir = tmp_path / "headless"
    headless_dir.mkdir()
    headless = import_page(_page(headless_dir, with_headless=True))
    by_id = {row["recordId"]: row for row in headless.sidecar["lines"]}
    assert by_id["h-line"]["group"] == "no-head"
    assert by_id["h-line"]["start"] == [500.0, -100.0]
    assert by_id["h-line"]["end"] == [520.0, -100.0]
    assert any(row["kind"] == "headless-line" and row["recordId"] == "h-line"
               for row in headless.sidecar["unsupported"])

    # Only the exact allocator shape is metadata. A visible/payload-bearing
    # placeholder is still an unrepresentable page primitive and disclosed.
    unknown_dir = tmp_path / "unknown"
    unknown_dir.mkdir()
    unknown_path = _insert_page_rows(
        _page(unknown_dir, with_headless=False),
        [_record({"type": "ELE_PLACEHOLDER", "id": "visible-unknown"},
                 {"dataType": "ATTR", "max": 3561, "x": 10, "y": -10,
                  "valueVisible": True, "value": "not allocated metadata"})],
    )
    unknown = import_page(unknown_path)
    assert any(row["kind"] == "page-primitive" and row["recordId"] == "visible-unknown"
               for row in unknown.sidecar["unsupported"])
    assert all(row["recordId"] != "visible-unknown"
               for row in unknown.sidecar["allocatorMetadata"])


def test_empty_net_attr_anchor_validity_and_conflicts(tmp_path):
    ok_dir = tmp_path / "ok"
    ok_dir.mkdir()
    ok_path = _insert_page_rows(
        _extended_page(ok_dir, with_remote=True, with_headless=False),
        [_attr("a-empty-anchored", "w-far", "NET", "", x=510, y=-400,
               rotation=0, valueVisible=True, fontSize=10, align="LEFT_BOTTOM")],
    )
    ok = import_page(ok_path, strict=True)
    entry, = ok.sidecar["emptyNetAttrs"]
    assert entry["recordId"] == "a-empty-anchored"
    assert entry["group"] == "w-far" and entry["value"] == ""
    assert entry["anchor"] == [510.0, 400.0]
    assert entry["sourceAnchor"] == [510, -400]
    assert not any(row["recordId"] == "a-empty-anchored"
                   for row in ok.sidecar["labels"])
    assert not any(row["recordId"] == "a-empty-anchored"
                   for row in ok.sidecar["unsupported"])
    assert all(label.net for label in ok.layout.labels)

    missing_dir = tmp_path / "missing"
    missing_dir.mkdir()
    missing_path = _insert_page_rows(
        _extended_page(missing_dir, with_remote=True, with_headless=False),
        [_attr("a-empty-missing-anchor", "w-far", "NET", "",
               rotation=0, valueVisible=True, fontSize=10, align="LEFT_BOTTOM")],
    )
    missing = import_page(missing_path)
    assert missing.sidecar["emptyNetAttrs"] == []
    bad_anchor = [row for row in missing.sidecar["unsupported"]
                  if row.get("recordId") == "a-empty-missing-anchor"]
    assert len(bad_anchor) == 1 and bad_anchor[0]["kind"] == "net-label-incomplete"
    assert "anchor" in bad_anchor[0]["reason"].lower()
    with pytest.raises(UnsupportedPageError) as excinfo:
        import_page(missing_path, strict=True)
    assert any(row.get("recordId") == "a-empty-missing-anchor"
               for row in excinfo.value.unsupported)

    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    bad_path = _insert_page_rows(
        _extended_page(bad_dir, with_remote=True, with_headless=False),
        [
            _attr("a-empty-orphan", "no-wire-head", "NET", "", x=10, y=-10,
                  rotation=0, valueVisible=True, fontSize=10, align="LEFT_BOTTOM"),
            _attr("a-conflicting-net", "w-far", "NET", "OTHER", x=520, y=-410,
                  rotation=0, valueVisible=True, fontSize=10, align="LEFT_BOTTOM"),
            _attr("a-empty-conflict", "w-far", "NET", "", x=530, y=-410,
                  rotation=0, valueVisible=True, fontSize=10, align="LEFT_BOTTOM"),
        ],
    )
    bad = import_page(bad_path)
    assert bad.sidecar["emptyNetAttrs"] == []
    rows = {row.get("recordId"): row for row in bad.sidecar["unsupported"]}
    assert rows["a-empty-orphan"]["kind"] == "net-label-incomplete"
    assert "WIRE head" in rows["a-empty-orphan"]["reason"]
    assert rows["a-empty-conflict"]["kind"] == "net-label-incomplete"
    assert "nonempty net" in rows["a-empty-conflict"]["reason"]


def test_attr_pairing_mismatch_is_refused(tmp_path, monkeypatch):
    from dataclasses import replace
    from boardwise.engines import pageimport as pageimport_module

    path = _page(tmp_path, with_headless=False)
    source_attrs = pageimport_module.collect_placed_attributes(path)
    assert source_attrs
    mismatched = list(source_attrs)
    mismatched[0] = replace(mismatched[0], key="not-the-source-key")
    monkeypatch.setattr(pageimport_module, "collect_placed_attributes",
                        lambda _path: list(mismatched))
    with pytest.raises(PageImportError, match="placed ATTR pairing"):
        import_page(path)

    monkeypatch.setattr(pageimport_module, "collect_placed_attributes",
                        lambda _path: list(source_attrs[:-1]))
    with pytest.raises(PageImportError, match="placed ATTR pairing"):
        import_page(path)


def test_import_binds_actual_draft_circuit_and_empty_presentation(tmp_path):
    from boardwise.core.circuitspec import CircuitSpec
    from boardwise.core.presentationspec import PresentationSpec

    path = _page(tmp_path)
    result = import_page(path)
    raw_sha = hashlib.sha256(path.read_bytes()).hexdigest()

    # PageImport stays the four-value iteration contract; the specs are extras.
    unpacked = tuple(result)
    assert len(unpacked) == 4
    layout, profiles, page_box, sidecar = unpacked
    assert isinstance(result.circuit, CircuitSpec)
    assert isinstance(result.presentation, PresentationSpec)

    circuit = result.circuit
    presentation = result.presentation
    assert presentation == PresentationSpec()
    assert presentation.to_jsonable() == PresentationSpec().to_jsonable()
    assert PresentationSpec.from_dict(
        json.loads(json.dumps(presentation.to_jsonable()))
    ).to_jsonable() == presentation.to_jsonable()
    assert presentation.sha256() == PresentationSpec().sha256()

    assert [part.id for part in circuit.parts] == ["c-u1"]
    assert circuit.parts[0].symbol_ref == "sym-1" == layout.part("c-u1").symbol_ref
    assert circuit.parts[0].symbol_ref in profiles
    assert {net.id: net.members for net in circuit.nets} == {
        "NET1": ["c-u1.1"], "NET2": ["c-u1.2"],
    }
    assert circuit.nc == [] and circuit.draft is True
    circuit_json = circuit.to_jsonable()
    assert circuit_json["parts"][0]["id"] == "c-u1"
    assert circuit_json["nets"][0]["members"] == ["c-u1.1"]
    loaded_circuit = CircuitSpec.from_dict(json.loads(json.dumps(circuit_json)))
    assert loaded_circuit.to_jsonable() == circuit_json
    assert loaded_circuit.sha256() == circuit.sha256()

    assert layout.source.circuit_sha256 == circuit.sha256()
    assert layout.source.presentation_sha256 == presentation.sha256()
    assert layout.source.circuit_sha256 != raw_sha
    assert layout.source.presentation_sha256 != raw_sha
    assert layout.target.page_uuid == ""
    assert layout.target.snapshot_sha256 == raw_sha
    assert sidecar["sourceSha256"] == raw_sha
    assert sidecar["pageUuid"] == "page-1"
    assert [row["page"] for row in sidecar["instances"]] == ["page-1"]
    binding = sidecar["layoutSourceBinding"]
    assert binding["circuitSha256"] == circuit.sha256()
    assert binding["presentationSha256"] == presentation.sha256()
    assert binding["circuitSha256"] != raw_sha
    assert binding["presentationSha256"] != raw_sha
    assert "CircuitSpec" in binding["meaning"]
    assert "PresentationSpec" in binding["meaning"]
    assert not any("both bind the raw" in note or "no compiled spec" in note
                   for note in layout.notes)

    dumped = json.loads(json.dumps(layout.to_jsonable(), ensure_ascii=False))
    side_dumped = json.loads(json.dumps(sidecar, ensure_ascii=False))
    assert LayoutPlan.from_dict(dumped).to_jsonable() == layout.to_jsonable()
    rebuilt = verify_page_import(path, dumped, side_dumped)
    assert rebuilt.layout.to_jsonable() == layout.to_jsonable()
    assert rebuilt.sidecar == sidecar
    assert rebuilt.circuit.to_jsonable() == circuit.to_jsonable()
    assert rebuilt.presentation.to_jsonable() == presentation.to_jsonable()


def _unit_page(folder, part_id):
    from test_p1_units import _geom, _tag_pins

    folder.mkdir()
    rows = [
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _attr("f-w", "frame", "Width", "900"),
        _attr("f-h", "frame", "Height", "600"),
        _attr("f-s", "frame", "Page Size", "Custom"),
        _record({"type": "COMPONENT", "id": "frame"},
                {"x": 0, "y": 0, "rotation": 0, "isMirror": False}),
        _record({"type": "META", "id": "meta-frame"}, {"docType": "SCH_PAGE"}),
        _record({"type": "COMPONENT", "id": "c-u1"},
                {"partId": part_id, "x": 100, "y": -200, "rotation": 0,
                 "isMirror": False, "zIndex": 10}),
        _attr("a-des", "c-u1", "Designator", "U1"),
        _attr("a-sym", "c-u1", "Symbol", "sym-one"),
        _attr("a-dev", "c-u1", "Device", "dev-one"),
        _attr("a-val", "c-u1", "Value", "1k"),
    ]
    rows += _tag_pins(
        _symbol("sym-one", "ONE", [("1", -20.0, 0.0), ("2", 20.0, 0.0)], ["A", "B"]),
        ["U.1", "U.1"],
    )
    rows.append(_geom("RECT", "sym-body", "U.1",
                      dotX1=-10, dotY1=-5, dotX2=10, dotY2=5))
    rows += [
        _record({"type": "DOCHEAD"},
                {"docType": "DEVICE", "uuid": "dev-one", "editVersion": "2.3.0"}),
        _record({"type": "META", "id": "meta-dev"},
                {"title": "ONE", "docType": "DEVICE",
                 "attributes": {"Symbol": "sym-one", "Name": "ONE", "Value": "1k",
                                "Supplier Part": "C2"}}),
    ]
    path = folder / "P1.esch2"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_wrong_part_id_cannot_impersonate_the_only_named_unit(tmp_path):
    good = import_page(_unit_page(tmp_path / "good", "U.1"))
    assert good.layout.parts[0].symbol_ref == "sym-one#U.1"
    assert good.profiles["sym-one#U.1"].unit == "U.1"

    bad = _unit_page(tmp_path / "bad", "U.99")
    with pytest.raises(PageImportError, match=r"U\.99.*no usable unit profile"):
        import_page(bad)


def test_import_preview_visible_projection_keeps_source_and_electrical_facts(
        tmp_path, monkeypatch):
    from boardwise.engines import pageimport, svgpreview

    path = _extended_page(tmp_path, with_remote=True, with_hidden=True,
                          with_headless=False)
    result = pageimport.import_page(path)
    layout, profiles, page_box, sidecar = (
        result.layout, result.profiles, result.page_box, result.sidecar)
    before_layout = copy.deepcopy(layout)
    before_profiles = copy.deepcopy(profiles)
    before_sidecar = copy.deepcopy(sidecar)
    original_digest = layout.geometry_sha256()
    original_label_ids = tuple(map(id, layout.labels))
    original_segment_ids = tuple(map(id, layout.segments))
    original_notes = list(layout.notes)
    source_hidden = next(label for label in layout.labels
                         if label.text_mode == "native-hidden")
    source_visible = [label for label in layout.labels
                      if label.text_mode != "native-hidden"]

    raw = svgpreview.render_svg(layout, profiles, page_box=page_box, scale=1.5)
    source_hidden_row = next(row for row in sidecar["labels"]
                             if row["recordId"] == "a-hidden")
    assert source_hidden_row["valueVisible"] is False
    assert source_hidden_row["textMode"] == "native-hidden"
    assert source_hidden.net == source_hidden.text == "HIDDEN_NET"
    assert any(segment.net == "HIDDEN_NET" for segment in layout.segments)
    assert raw.count(">SIG<") == 2

    calls = []
    real_render = svgpreview.render_svg

    def capture(plan, book, **options):
        calls.append((plan, book, options))
        return real_render(plan, book, **options)

    monkeypatch.setattr(svgpreview, "render_svg", capture)
    preview = pageimport.render_import_preview(
        layout, profiles, page_box, scale=1.5)
    assert len(calls) == 1
    projected, book, options = calls[0]
    assert book is profiles
    assert options == {"page_box": page_box, "scale": 1.5}

    assert ">HIDDEN_NET<" not in preview
    assert preview.count(">SIG<") == 2
    assert preview.count("<polyline") == raw.count("<polyline") > 0
    assert all(any(label is original for label in projected.labels)
               for original in source_visible)
    assert [label for label in projected.labels
            if label.text_mode != "native-hidden"] == source_visible
    assert projected.segments == before_layout.segments
    assert projected.parts == before_layout.parts
    assert projected.junctions == before_layout.junctions
    assert projected.power_symbols == before_layout.power_symbols
    assert projected.texts == before_layout.texts
    assert any(segment.net == "HIDDEN_NET" for segment in projected.segments)
    assert source_hidden.net == source_hidden.text == "HIDDEN_NET"

    note = projected.notes[0]
    assert note.startswith("visible-only projection: ")
    assert len(original_digest) == 64 and original_digest in note
    assert projected.notes[1:] == before_layout.notes
    assert note in preview

    assert layout == before_layout
    assert layout.to_jsonable() == before_layout.to_jsonable()
    assert layout.geometry_sha256() == original_digest
    assert tuple(map(id, layout.labels)) == original_label_ids
    assert tuple(map(id, layout.segments)) == original_segment_ids
    assert layout.notes == original_notes
    assert any(label is source_hidden for label in layout.labels)
    assert profiles == before_profiles
    assert sidecar == before_sidecar
    assert projected is not layout

    # With no hidden label the helper is a direct, byte-identical render.
    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    plain = pageimport.import_page(_extended_page(
        plain_dir, with_remote=True, with_hidden=False, with_headless=False))
    before_plain = copy.deepcopy(plain.layout)
    direct = svgpreview.render_svg(
        plain.layout, plain.profiles, page_box=plain.page_box, scale=1.5)
    calls.clear()
    assert pageimport.render_import_preview(
        plain.layout, plain.profiles, plain.page_box, scale=1.5) == direct
    assert len(calls) == 1
    assert calls[0][0] is plain.layout and calls[0][1] is plain.profiles
    assert calls[0][2] == {"page_box": plain.page_box, "scale": 1.5}
    assert plain.layout == before_plain and plain.layout.notes == before_plain.notes

    # A profile sequence is accepted without replacing it by a rekeyed book.
    as_sequence = list(plain.profiles.values())
    calls.clear()
    assert pageimport.render_import_preview(
        plain.layout, as_sequence, plain.page_box, scale=1.5) == direct
    assert len(calls) == 1 and calls[0][1] is as_sequence
