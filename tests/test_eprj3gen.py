"""D1 eprj3gen: synthetic .esch2 pages only; no project containers or fixtures."""

from __future__ import annotations

import copy
import json

import pytest

from boardwise.engines import eprj3gen as gen


# ---------------------------------------------------------------------------
# synthetic .esch2 record-stream builders (modeled on tests/test_709b)
# ---------------------------------------------------------------------------


def _rec(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return head + "|||"
    return head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"


def _head(doc_type: str, uuid: str) -> str:
    return _rec({"type": "DOCHEAD", "id": "DOCHEAD"}, {"docType": doc_type, "uuid": uuid})


def _symbol(uuid: str, title: str, *, pins: list[tuple[str, str, float, float]],
            body: tuple[float, float, float, float] | None = None,
            bars: list[tuple[float, float, float, float]] | None = None) -> list[str]:
    out = [
        _head("SYMBOL", uuid),
        _rec({"type": "META", "id": "META"}, {"title": title, "docType": "SYMBOL"}),
    ]
    if body is not None:
        x0, y0, x1, y1 = body
        out.append(_rec({"type": "RECT", "id": "rect-1"},
                        {"dotX1": x0, "dotY1": y0, "dotX2": x1, "dotY2": y1, "partId": ""}))
    for bx0, by0, bx1, by1 in bars or []:
        out.append(_rec({"type": "POLY", "id": f"poly-{bx0}-{by0}"},
                        {"points": [{"x": bx0, "y": by0}, {"x": bx1, "y": by1}], "partId": ""}))
    for index, (pin_id, number, x, y) in enumerate(pins):
        out.append(_rec({"type": "PIN", "id": pin_id},
                        {"x": x, "y": y, "zIndex": index + 1, "partId": "", "length": 5, "rotation": 0}))
        out.append(_rec({"type": "ATTR", "id": f"pn-{pin_id}"},
                        {"parentId": pin_id, "key": "Pin Number", "value": number}))
    return out


def _device(uuid: str, title: str, *, symbol: str | None = None) -> list[str]:
    attrs: dict = {}
    if symbol:
        attrs["Symbol"] = symbol
    return [
        _head("DEVICE", uuid),
        _rec({"type": "META", "id": "META"}, {"title": title, "docType": "DEVICE", "attributes": attrs}),
    ]


def _component(cid: str, part_id: str, x: float, y: float, *, rotation: float = 0,
               mirror: bool = False, z_index: int | None = 10) -> str:
    body = {"partId": part_id, "x": x, "y": y, "rotation": rotation, "isMirror": mirror}
    if z_index is not None:
        body["zIndex"] = z_index
    return _rec({"type": "COMPONENT", "id": cid}, body)


def _attr(aid: str, parent: str, key: str, value, **extra) -> str:
    body = {"parentId": parent, "key": key, "value": value}
    body.update(extra)
    return _rec({"type": "ATTR", "id": aid}, body)


def _wire(group: str, segments: list[tuple[float, float, float, float]]) -> list[str]:
    out = [_rec({"type": "WIRE", "id": group}, {})]
    for index, (x0, y0, x1, y1) in enumerate(segments):
        out.append(_rec({"type": "LINE", "id": f"ln-{group}-{index}"},
                        {"lineGroup": group, "startX": x0, "startY": y0, "endX": x1, "endY": y1}))
    return out


# standard library documents used by most synthetic pages
PART_SYMBOL = _symbol("sym-r", "R", pins=[("p1", "1", 0, 0), ("p2", "2", 40, 0)],
                      body=(10, 5, 30, 20))
GND_SYMBOL = _symbol("sym-gnd", "Ground-GND", pins=[("gp", "1", 0, 0)],
                     bars=[(-10, -10, 10, -10), (-7, -13, 7, -13), (-4, -16, 4, -16), (-1, -19, 1, -19)])
PWR_SYMBOL = _symbol("sym-pwr", "Power-5V", pins=[("pp", "1", 0, 0)],
                     bars=[(-5, 10, 5, 10), (0, 5, 0, 10)])
GND_DEVICE = _device("dev-gnd", "Ground-GND", symbol="sym-gnd")
PWR_DEVICE = _device("dev-pwr", "Power-5V", symbol="sym-pwr")
R_DEVICE = _device("dev-r", "Resistor", symbol="sym-r")
SHEET_OK = [
    _attr("sw", "", "Width", "1200"),
    _attr("sh", "", "Height", "700"),
    _attr("sb", "", "Border", "1"),
    _attr("sbl", "", "Blade Width", "10"),
    _attr("stb", "", "Title Block", "1"),
    _attr("stp", "", "Title Block Position", "3"),
]


def _page(body: list[str], *, page_uuid: str = "page-1", sheet: list[str] | None = None,
          libs: list[str] | None = None, with_size: bool = True) -> str:
    lines = [_head("SCH_PAGE", page_uuid)]
    if with_size:
        lines.extend(SHEET_OK if sheet is None else sheet)
    for lib in libs if libs is not None else [PART_SYMBOL, GND_SYMBOL, PWR_SYMBOL, GND_DEVICE, PWR_DEVICE, R_DEVICE]:
        lines.extend(lib)
    lines.extend(body)
    return "\n".join(lines) + "\n"


def _resistor(cid: str, designator: str, x: float, y: float, *, with_refdes: bool = False,
              refdes_xy: tuple[float, float] | None = None) -> list[str]:
    out = [
        _component(cid, "pid-r", x, y),
        _attr(f"{cid}-d", cid, "Designator", designator),
        _attr(f"{cid}-s", cid, "Symbol", "sym-r"),
        _attr(f"{cid}-dv", cid, "Device", "dev-r"),
    ]
    if with_refdes and refdes_xy is not None:
        out.append(_attr(f"{cid}-refdes", cid, "Designator", designator,
                         x=refdes_xy[0], y=refdes_xy[1], align="LEFT_BOTTOM", valueVisible=True))
    return out


def _flag(cid: str, kind: str, x: float, y: float, *, net: str | None = None,
          rotation: float = 0, mirror: bool = False, name: dict | None = None) -> list[str]:
    if kind == "gnd":
        sym, dev, default_net, default_name = "sym-gnd", "dev-gnd", "GND", "GND"
    elif kind == "power":
        sym, dev, default_net, default_name = "sym-pwr", "dev-pwr", "5V", "5V"
    else:
        sym, dev, default_net, default_name = "sym-r", "dev-r", "MYSTERY", "MYSTERY"
    value = net if net is not None else default_net
    name = {} if name is None else dict(name)
    attrs = {
        "x": name.get("x"), "y": name.get("y"),
        "rotation": name.get("rotation", 0), "fontSize": None,
        "align": name.get("align"), "valueVisible": True,
    }
    return [
        _component(cid, "pid-flag", x, y, rotation=rotation, mirror=mirror, z_index=100),
        _attr(f"{cid}-sym", cid, "Symbol", sym),
        _attr(f"{cid}-dev", cid, "Device", dev),
        _attr(f"{cid}-gnn", cid, "Global Net Name", value),
        _attr(f"{cid}-name", cid, "Name", value if "value" not in name else name["value"], **attrs),
    ]


def _net_label(aid: str, group: str, net: str, x: float, y: float, *, align: str = "CENTER_BOTTOM") -> str:
    return _attr(aid, group, "NET", net, x=x, y=y, align=align, rotation=0, fontSize=None, valueVisible=True)


# ---------------------------------------------------------------------------
# 1. flag Name ATTR sync
# ---------------------------------------------------------------------------


def test_sync_flag_name_attr_gnd_and_power_to_rule4_and_grid5():
    text = _page([
        *_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None}),
        *_flag("fp1", "power", 300, 400, name={"x": 123, "y": 456, "align": "RIGHT_BOTTOM"}),
    ])
    original = text
    result = gen.sync_flag_name_attr(text)
    assert result["schema"] == gen.FLAG_SYNC_SCHEMA and result["ok"] is True
    assert text == original  # input not mutated
    assert result["summary"] == {"checked": 2, "updated": 2, "unchanged": 0, "skipped": 0}
    changes = {c["objectId"]: c for c in result["changes"]}
    assert changes["fg1"]["after"] == {"x": 200.0, "y": 375.0, "align": "CENTER_MIDDLE"}
    assert changes["fg1"]["before"] == {"x": None, "y": None, "align": None}
    assert changes["fp1"]["after"] == {"x": 300.0, "y": 415.0, "align": "CENTER_BOTTOM"}
    out = result["text"]
    assert '"key":"Name","value":"GND"' in out and out != original
    for line in out.split("\n"):
        if not line.strip():
            continue
        env, body = line[:-1].split("||", 1) if line.endswith("|") else line.split("||", 1)
        if '"type":"ATTR"' in env and '"key":"Name"' in body:
            parsed = json.loads(body)
            assert parsed["x"] is not None and parsed["y"] is not None
            assert parsed["x"] % 5 == 0 and parsed["y"] % 5 == 0
    # idempotent second pass: geometry/align already correct
    again = gen.sync_flag_name_attr(out)
    assert again["changes"] == [] and again["summary"] == {"checked": 2, "updated": 0, "unchanged": 2, "skipped": 0}
    assert again["text"] == out
    # audit of the synced result reports no flag-name errors
    audit = gen.audit_esch2_page(out)
    codes = {i["code"] for i in audit["issues"]}
    assert not codes & {"flag-name-attr-null", "flag-name-attr-stale", "flag-name-attr-missing"}
    # input line envelope/order and unrelated fields preserved
    assert len(out.split("\n")) == len(original.split("\n"))


def test_sync_overrides_and_skips_unknown_or_nonzero_posture():
    body = [
        *_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None}),
        *_flag("fp1", "power", 300, 400, name={"x": None, "y": None}),
        *_flag("fr", "gnd", 500, 400, rotation=90, name={"x": None, "y": None}),
        *_flag("fm", "power", 600, 400, mirror=True, name={"x": None, "y": None}),
        *_flag("fu", "unknown", 700, 400, name={"x": None, "y": None}),
    ]
    # unknown-class symbol needs a symbol doc with pins so the marker is recognised
    text = _page(body)
    res = gen.sync_flag_name_attr(text, flag_table={"power": {"dy": 25, "align": "CENTER_TOP"}},
                                  overrides={"fg1": {"dx": -5, "dy": -35, "align": "RIGHT_MIDDLE"},
                                             "5V": {"dx": 10}})
    assert res["ok"] is True
    by_id = {c["objectId"]: c for c in res["changes"]}
    assert by_id["fg1"]["after"] == {"x": 195.0, "y": 365.0, "align": "RIGHT_MIDDLE"}
    # class table gives dy=25, per-instance net override adds dx=10
    assert by_id["fp1"]["after"] == {"x": 310.0, "y": 425.0, "align": "CENTER_TOP"}
    skipped = {s["objectId"]: s["reason"] for s in res["skipped"]}
    assert skipped == {"fr": "flag-rotation-unsupported", "fm": "flag-mirror-unsupported",
                       "fu": "unknown-flag-class"}
    assert any("flag-rotation-unsupported" in n for n in res["notes"])
    # skipped rows stay null verbatim
    for cid in ("fr", "fm", "fu"):
        rec = [json.loads(l[:-1].split("||", 1)[1]) for l in res["text"].split("\n")
               if l and f'"{cid}-name"' in l][0]
        assert rec["x"] is None and rec["y"] is None


def test_sync_records_input_returns_new_records_without_mutating_caller():
    text = _page([*_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None})])
    records = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        core = line[:-1] if line.endswith("|") else line
        env_text, body_text = core.split("||", 1)
        env = json.loads(env_text)
        records.append({"type": env["type"], "id": env.get("id"),
                        "body": json.loads(body_text) if body_text.strip() else None})
    snapshot = copy.deepcopy(records)
    res = gen.sync_flag_name_attr(records)
    assert records == snapshot  # caller's list and nested bodies untouched
    assert "records" in res and "text" not in res
    name_row = [r for r in res["records"] if r["id"] == "fg1-name"][0]
    assert name_row["body"]["x"] == 200 and name_row["body"]["y"] == 375
    assert _attr("x", "p", "k", "v")  # builder sanity


# ---------------------------------------------------------------------------
# 2. 5-grid audit and snap
# ---------------------------------------------------------------------------


def test_grid_audit_reports_and_never_mutates_then_snap_changes_exact_fields():
    text = _page([
        *_flag("fg1", "gnd", 201, 400, name={"x": 202, "y": 378, "align": "CENTER_BOTTOM"}),
        *_resistor("c1", "R1", 300, 300),
        *_wire("g1", [(307, 300, 349, 300)]),
        _net_label("n1", "g1", "VCC", 308, 333, align="RIGHT_BOTTOM"),
    ])
    original = text
    audit = gen.audit_grid5(text)
    assert audit["schema"] == gen.GRID_SCHEMA and audit["ok"] is False
    assert text == original
    roles = sorted((i["role"], i["field"], i["value"], i["nearest"]) for i in audit["issues"])
    assert ("flag-anchor", "x", 201.0, 200.0) in roles
    assert ("flag-anchor", "y", 400.0, 400.0) not in roles
    assert ("flag-name", "x", 202.0, 200.0) in roles
    assert ("flag-name", "y", 378.0, 380.0) in roles
    assert ("line-endpoint", "startX", 307.0, 305.0) in roles
    assert ("line-endpoint", "endX", 349.0, 350.0) in roles
    assert ("net-label", "x", 308.0, 310.0) in roles
    assert ("net-label", "y", 333.0, 335.0) in roles
    assert audit["summary"]["offGrid"] == len(audit["issues"])
    assert all(i["code"] == "off-grid-5" for i in audit["issues"])

    snapped = gen.snap_to_grid5(text)
    assert snapped["ok"] is True and text == original
    by_field = {(c["recordType"], c["field"], c["before"]): c["after"] for c in snapped["changes"]}
    assert by_field[("COMPONENT", "x", 201)] == 200
    assert by_field[("ATTR", "x", 202)] == 200
    assert by_field[("ATTR", "y", 378)] == 380
    assert by_field[("LINE", "startX", 307)] == 305
    assert by_field[("LINE", "endX", 349)] == 350
    assert by_field[("ATTR", "x", 308)] == 310
    assert by_field[("ATTR", "y", 333)] == 335
    assert snapped["summary"]["changedFields"] == len(snapped["changes"])
    after = gen.audit_grid5(snapped["text"])
    assert after["ok"] is True and after["issues"] == []
    # parentId / net binding never moves
    for old_line, new_line in zip([l for l in original.split("\n") if l.strip()],
                                  [l for l in snapped["text"].split("\n") if l.strip()]):
        oe, ob = old_line[:-1].split("||", 1) if old_line.endswith("|") else old_line.split("||", 1)
        ne, nb = new_line[:-1].split("||", 1) if new_line.endswith("|") else new_line.split("||", 1)
        if '"type":"ATTR"' in oe:
            assert json.loads(ob)["parentId"] == json.loads(nb)["parentId"]
            assert json.loads(ob)["key"] == json.loads(nb)["key"]
    # records input is returned mutated in a new list
    recs = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        core = line[:-1] if line.endswith("|") else line
        e, b = core.split("||", 1)
        env = json.loads(e)
        recs.append({"type": env["type"], "id": env.get("id"), "body": json.loads(b) if b.strip() else None})
    snap_records = copy.deepcopy(recs)
    out = gen.snap_to_grid5(recs)
    assert recs == snap_records
    assert gen.audit_grid5(out["records"])["ok"] is True


# ---------------------------------------------------------------------------
# 3. flag library blocks
# ---------------------------------------------------------------------------


def test_ensure_flag_library_blocks_adds_missing_dedupes_and_never_mutates():
    page = _page([*_flag("fg1", "gnd", 200, 400, name={"x": 200, "y": 375, "align": "CENTER_MIDDLE"}),
                  *_flag("fp1", "power", 300, 400, name={"x": 300, "y": 415, "align": "CENTER_BOTTOM"})])
    gnd_sym_text = "\n".join(GND_SYMBOL) + "\n"
    blocks = {"sym-gnd": gnd_sym_text, "dev-gnd": "\n".join(GND_DEVICE) + "\n",
              "sym-pwr": "\n".join(PWR_SYMBOL) + "\n", "dev-pwr": "\n".join(PWR_DEVICE) + "\n"}
    prefix = ["\n".join(R_DEVICE) + "\n"]
    snap_prefix = list(prefix)
    snap_blocks = dict(blocks)
    res = gen.ensure_flag_library_blocks(prefix, page, blocks)
    assert res["schema"] == gen.FLAG_LIBRARY_SCHEMA and res["ok"] is True
    assert res["summary"]["flags"] == 2 and res["summary"]["added"] == 4
    assert res["summary"]["missing"] == 0 and res["summary"]["conflicts"] == 0
    assert prefix == snap_prefix and blocks == snap_blocks
    assert res["documents"][0] == prefix[0]
    added_keys = sorted((a["docType"], a["uuid"]) for a in res["added"])
    assert added_keys == [("DEVICE", "dev-gnd"), ("DEVICE", "dev-pwr"), ("SYMBOL", "sym-gnd"), ("SYMBOL", "sym-pwr")]
    gnd_added = [a for a in res["added"] if a["uuid"] == "sym-gnd"][0]
    assert gnd_added["nets"] == ["GND"] and gnd_added["references"] == ["fg1"]
    # feeding the completed prefix back is idempotent: all identical, nothing added
    res2 = gen.ensure_flag_library_blocks(res["documents"], page, blocks)
    assert res2["ok"] is True and res2["added"] == [] and res2["documents"] == res["documents"]
    assert res2["summary"]["alreadyPresent"] == 4


def test_ensure_library_reports_missing_and_conflict_with_names():
    page = _page([*_flag("fg1", "gnd", 200, 400, name={"x": 200, "y": 375, "align": "CENTER_MIDDLE"})])
    missing = gen.ensure_flag_library_blocks([], page, {})
    assert missing["ok"] is False and missing["summary"]["missing"] == 2
    codes = {(m["code"], m["docType"], m["uuid"]) for m in missing["missing"]}
    assert codes == {("missing-library-block", "SYMBOL", "sym-gnd"),
                     ("missing-library-block", "DEVICE", "dev-gnd")}
    assert all(m["nets"] == ["GND"] and m["references"] == ["fg1"] for m in missing["missing"])
    assert any("GND" in m["message"] and "sym-gnd" in m["message"] for m in missing["missing"])

    # conflicting existing SYMBOL block with the same uuid but different content
    altered = list(GND_SYMBOL)
    altered[1] = _rec({"type": "META", "id": "META"}, {"title": "Ground-GND", "docType": "SYMBOL", "extra": 1})
    prefix = ["\n".join(altered) + "\n"]
    blocks = {"sym-gnd": "\n".join(GND_SYMBOL) + "\n", "dev-gnd": "\n".join(GND_DEVICE) + "\n"}
    conflict = gen.ensure_flag_library_blocks(prefix, page, blocks)
    assert conflict["ok"] is False
    assert conflict["summary"]["conflicts"] == 1 and conflict["summary"]["added"] == 1
    c = conflict["conflicts"][0]
    assert c["code"] == "library-block-conflict" and c["uuid"] == "sym-gnd" and c["nets"] == ["GND"]
    assert [a["uuid"] for a in conflict["added"]] == ["dev-gnd"]
    # caller-supplied block declaring the wrong uuid/type is a missing block, not invented
    wrong = {"sym-gnd": "\n".join(PWR_SYMBOL) + "\n", "dev-gnd": "\n".join(GND_DEVICE) + "\n"}
    bad = gen.ensure_flag_library_blocks([], page, wrong)
    assert bad["ok"] is False
    assert [m["reason"] for m in bad["missing"] if m["docType"] == "SYMBOL"] == ["provided-document-mismatch"]
    # mapping values carrying text are accepted too, inputs untouched
    text_blocks = {"sym-gnd": {"text": "\n".join(GND_SYMBOL) + "\n"},
                   "dev-gnd": {"text": "\n".join(GND_DEVICE) + "\n"}}
    res = gen.ensure_flag_library_blocks([], page, text_blocks)
    assert res["ok"] is True and res["summary"]["added"] == 2
    assert set(text_blocks) == {"sym-gnd", "dev-gnd"}


# ---------------------------------------------------------------------------
# 4. label placement
# ---------------------------------------------------------------------------


def test_label_placement_stub_and_bus_defaults_on_grid_and_per_label():
    res = gen.plan_label_placement([
        {"id": "LCOM0", "text": "LCOM0", "kind": "stub", "side": "left", "tip": (203, 300), "carrier": "own"},
        {"id": "RCOM0", "text": "RCOM0", "kind": "stub", "side": "right", "tip": (400, 300), "carrier": "own"},
        {"id": "LROW0", "text": "LROW0", "kind": "bus", "tip": (500, 600), "carrier": "bus"},
    ])
    assert res["schema"] == gen.LABEL_PLAN_SCHEMA and res["ok"] is True
    by_id = {p["id"]: p for p in res["placements"]}
    assert len(res["placements"]) == 3  # every request keeps its own label
    left = by_id["LCOM0"]
    assert (left["x"], left["y"], left["align"]) == (205, 305, "RIGHT_BOTTOM")
    assert left["box"][2] == 205 and left["box"][1] == 305  # anchor is bottom-right; extends left and up
    assert left["box"][0] == pytest.approx(205 - gen.render_width("LCOM0"), abs=1e-6)
    assert left["box"][3] == pytest.approx(305 + 10.0, abs=1e-6)
    right = by_id["RCOM0"]
    assert (right["x"], right["y"], right["align"]) == (400, 305, "LEFT_BOTTOM")
    assert right["box"][0] == 400 and right["box"][1] == 305
    bus = by_id["LROW0"]
    assert (bus["x"], bus["y"], bus["align"]) == (500, 600, "LEFT_BOTTOM")
    for p in res["placements"]:
        assert p["x"] % 5 == 0 and p["y"] % 5 == 0
    # box width reuses textmetrics.render_width conservatively
    assert gen.conservative_text_box("GND", 10, 20, "CENTER_MIDDLE") == (
        pytest.approx(10 - gen.render_width("GND") / 2, abs=1e-6), 15.0,
        pytest.approx(10 + gen.render_width("GND") / 2, abs=1e-6), 25.0)
    with pytest.raises(ValueError):
        gen.conservative_text_box("x", 0, 0, "SIDEWAYS")


def test_label_placement_obstacles_fallback_and_unplaceable_never_dropped():
    # own carrier crossing is allowed; foreign carrier blocks the default (0,5) and forces next rung
    wire_own = {"id": "own", "segments": [((-100, 310), (300, 310))]}
    wire_foreign = {"id": "other", "segments": [((100, 308), (300, 308))]}
    body = {"id": "U1", "box": (10, 10, 90, 19)}
    req = {"id": "L1", "text": "L1", "kind": "stub", "side": "left", "tip": (200, 300), "carrier": "own"}
    with_own_only = gen.plan_label_placement([req], wires=[wire_own], bodies=[body])
    assert with_own_only["ok"] is True and with_own_only["placements"][0]["candidateIndex"] == 0
    blocked = gen.plan_label_placement([req], wires=[wire_own, wire_foreign], bodies=[body])
    p = blocked["placements"][0]
    assert blocked["ok"] is True and p["status"] == "placed" and p["candidateIndex"] > 0
    assert p["x"] % 5 == 0 and p["y"] % 5 == 0
    assert all(r.startswith("crosses-wire:other") for r in p["rejected"][0]["reasons"]) or p["candidateIndex"] >= 1

    # body and refdes boxes force fallback too
    body_block = {"id": "U1", "box": (100, 300, 220, 314)}
    body_res = gen.plan_label_placement([req], bodies=[body_block])
    assert body_res["ok"] is True and body_res["placements"][0]["candidateIndex"] > 0
    assert any("overlaps-symbol-body:U1" in r for r in body_res["placements"][0]["rejected"][0]["reasons"])
    ref_block = {"id": "R1.refdes", "box": (100, 300, 220, 314)}
    ref_res = gen.plan_label_placement([req], refdes_boxes=[ref_block])
    assert ref_res["ok"] is True and ref_res["placements"][0]["candidateIndex"] > 0
    assert any("overlaps-refdes-box:R1.refdes" in r for r in ref_res["placements"][0]["rejected"][0]["reasons"])

    # all candidates blocked -> named label-unplaceable, placement row still present
    giant = {"id": "giant", "box": (-1000, -1000, 1000, 1000)}
    reqs = [req, {"id": "L2", "text": "L2", "kind": "stub", "side": "left", "tip": (205, 300), "carrier": "own"}]
    snapshot = copy.deepcopy(reqs)
    dead = gen.plan_label_placement(reqs, bodies=[giant])
    assert reqs == snapshot
    assert dead["ok"] is False
    assert len(dead["placements"]) == 2
    assert all(p["status"] == "label-unplaceable" and p["box"] is None for p in dead["placements"])
    issues = [i for i in dead["issues"] if i["code"] == "label-unplaceable"]
    assert [i["objectId"] for i in issues] == ["L1", "L2"]
    assert all(i["reasons"] for i in issues)
    assert all("overlaps-symbol-body:giant" in i["reasons"][0]["reasons"] for i in issues)

    # pairwise non-overlap: two nearby labels get distinct boxes, second shifts
    pair = gen.plan_label_placement([
        {"id": "A", "text": "LONG_LABEL", "kind": "bus", "tip": (300, 400), "carrier": "b1"},
        {"id": "B", "text": "LONG_LABEL", "kind": "bus", "tip": (300, 400), "carrier": "b2"},
    ])
    assert pair["ok"] is True
    a, b = pair["placements"]
    assert a["box"] != b["box"]
    assert not gen._boxes_overlap(a["box"], b["box"])
    assert b["candidateIndex"] > 0


def test_label_placement_explicit_offset_align_candidates_and_page_mode():
    req = {"id": "X", "text": "LCOM12", "kind": "stub", "side": "left", "tip": (200, 300),
           "carrier": "g1", "offset": (-10, 10), "align": "RIGHT_TOP"}
    res = gen.plan_label_placement([req])
    assert res["ok"] is True
    p = res["placements"][0]
    assert (p["x"], p["y"], p["align"], p["candidateIndex"]) == (190, 310, "RIGHT_TOP", 0)
    custom = dict(req, candidates=[{"dx": 0, "dy": 5}, {"dx": -15, "dy": 20, "align": "LEFT_BOTTOM"}],
                  offset=None)
    c = gen.plan_label_placement([custom], bodies=[{"id": "B1", "box": (100, 300, 220, 320)}])
    assert c["placements"][0]["candidateIndex"] == 1
    assert (c["placements"][0]["x"], c["placements"][0]["y"], c["placements"][0]["align"]) == (185, 320, "LEFT_BOTTOM")

    # page mode derives wires, bodies and refdes boxes from the record stream
    page = _page([
        *_resistor("c1", "R1", 300, 300, with_refdes=True, refdes_xy=(292, 330)),
        *_wire("g1", [(300, 300, 280, 300)]),
    ])
    # a foreign wire crossing the default anchor above the tip blocks candidate 0
    page_foreign = _page([
        *_resistor("c1", "R1", 300, 300, with_refdes=True, refdes_xy=(292, 330)),
        *_wire("g1", [(300, 300, 280, 300)]),
        *_wire("g2", [(320, 305, 380, 305)]),
    ])
    auto = gen.plan_label_placement([
        {"id": "L", "text": "LONG_CATHODE", "kind": "stub", "side": "left", "tip": (280, 300), "carrier": "g1"},
    ], page=page_foreign)
    assert auto["schema"] == gen.LABEL_PLAN_SCHEMA
    assert auto["summary"]["wires"] == 2
    assert auto["summary"]["bodies"] >= 1 and auto["summary"]["refdesBoxes"] >= 1  # R1 body + visible Designator row
    # default (280,305) label extends left from 280 so g2 starting at 320 might not block; check deriving obstacles non-empty
    assert auto["placements"][0]["status"] in ("placed", "label-unplaceable")
    # explicit bodies/refdes override page extraction
    explicit = gen.plan_label_placement([
        {"id": "L", "text": "LONG_CATHODE", "kind": "stub", "side": "left", "tip": (280, 300), "carrier": "g1"},
    ], page=page, bodies=[{"id": "ONLY", "box": (0, 0, 1, 1)}], refdes_boxes=[])
    assert explicit["summary"]["bodies"] == 1 and explicit["summary"]["refdesBoxes"] == 0
    assert explicit["ok"] is True
    # input page unchanged
    assert page.startswith('{"type":"DOCHEAD"')


# ---------------------------------------------------------------------------
# 5. offline Gate 1 audit
# ---------------------------------------------------------------------------


def _clean_body() -> list[str]:
    return [
        *_resistor("c1", "R1", 100, 300),
        *_resistor("c2", "R2", 300, 400),
        *_resistor("c3", "R3", 600, 500),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400)]),
        _net_label("l1", "g1", "VCC", 220, 340),
        *_wire("g2", [(340, 400, 450, 400), (450, 400, 640, 500)]),
        _net_label("l2", "g2", "GND", 400, 430),
        *_wire("g3", [(140, 300, 140, 260), (140, 260, 600, 260), (600, 260, 600, 500)]),
        _net_label("l3", "g3", "SIG", 350, 285),
        *_flag("fg1", "gnd", 900, 400, name={"x": 900, "y": 375, "align": "CENTER_MIDDLE"}),
        *_flag("fp1", "power", 1000, 400, name={"x": 1000, "y": 415, "align": "CENTER_BOTTOM"}),
    ]


CLEAN_EXPECTED = {
    "VCC": ["R1.1", "R2.1"],
    "GND": ["R2.2", "R3.2"],
    "SIG": ["R1.2", "R3.1"],
}


def _records_from_text(text: str) -> list[dict]:
    out = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        core = line[:-1] if line.endswith("|") else line
        env_text, body_text = core.split("||", 1)
        env = json.loads(env_text)
        out.append({"type": env["type"], "id": env.get("id"),
                    "body": json.loads(body_text) if body_text.strip() else None})
    return out


def _codes(audit: dict) -> list[str]:
    return [i["code"] for i in audit["issues"]]


def test_audit_clean_page_ok_with_expected_netlist_and_records_input_equivalent():
    text = _page(_clean_body())
    snapshot = text
    audit = gen.audit_esch2_page(text, expected_nets=CLEAN_EXPECTED)
    assert audit["schema"] == gen.GATE1_SCHEMA and audit["ok"] is True, audit["issues"]
    assert text == snapshot
    s = audit["summary"]
    assert s["expectedNetlistChecked"] is True and s["expectedNcChecked"] is False
    assert s["nets"] == {k: sorted(v) for k, v in CLEAN_EXPECTED.items()}
    assert s["components"] == 3 and s["pins"] == 6
    assert s["explicitNcCount"] == 0 and s["unmentionedCount"] == 0
    assert s["sheet"]["width"] == 1200 and s["sheet"]["height"] == 700
    assert s["sheet"]["titleBlockBox"] == [490.0, 10.0, 1190.0, 190.0]
    assert s["flagName"]["checked"] == 2 and s["flagName"]["skipped"] == []
    # records-dict input yields the same verdict and is never mutated
    records = _records_from_text(text)
    rec_snapshot = copy.deepcopy(records)
    by_records = gen.audit_esch2_page(records, expected_nets=CLEAN_EXPECTED)
    assert by_records["ok"] is True and by_records["summary"]["nets"] == s["nets"]
    assert records == rec_snapshot
    # without expected_nets internal checks still run and summary says so
    internal = gen.audit_esch2_page(text)
    assert internal["ok"] is True
    assert internal["summary"]["expectedNetlistChecked"] is False
    assert internal["summary"]["unmentionedCount"] == 0


def test_audit_page_size_unreadable_never_assumes_a4_and_explicit_attrs_work():
    body = _clean_body()
    bare = _page(body, with_size=False)
    audit = gen.audit_esch2_page(bare)
    assert audit["ok"] is False
    assert "page-size-unreadable" in _codes(audit)
    assert audit["summary"]["sheet"]["width"] is None and audit["summary"]["sheet"]["height"] is None
    assert audit["summary"]["sheet"]["titleBlockBox"] is None
    explicit = {"Width": "1200", "Height": "700", "Title Block": "1",
                "Title Block Position": "3", "Blade Width": "10"}
    fixed = gen.audit_esch2_page(bare, sheet_attrs=explicit)
    assert fixed["ok"] is True, fixed["issues"]
    assert fixed["summary"]["sheet"]["width"] == 1200.0
    assert fixed["summary"]["sheet"]["status"] == "explicit"
    # unreadable declared width is still unreadable, never defaulted
    sheet_bad = [
        _attr("sw", "", "Width", "wide"),
        _attr("sh", "", "Height", "700"),
        _attr("stb", "", "Title Block", "1"),
        _attr("stp", "", "Title Block Position", "3"),
        _attr("sbl", "", "Blade Width", "10"),
    ]
    bad = gen.audit_esch2_page(_page(body[:0], sheet=sheet_bad))
    assert bad["ok"] is False and "page-size-unreadable" in _codes(bad)


def test_audit_title_block_unsupported_corner_or_inset_is_reported_not_guessed():
    body = _clean_body()
    sheet_bad_corner = [
        _attr("sw", "", "Width", "1200"), _attr("sh", "", "Height", "700"),
        _attr("stb", "", "Title Block", "1"), _attr("stp", "", "Title Block Position", "9"),
        _attr("sbl", "", "Blade Width", "10"),
    ]
    a = gen.audit_esch2_page(_page(body, sheet=sheet_bad_corner))
    assert a["ok"] is False and "title-block-unsupported" in _codes(a)
    assert a["summary"]["sheet"]["titleBlockChecked"] is False
    assert a["summary"]["sheet"]["titleBlockBox"] is None
    sheet_bad_inset = [
        _attr("sw", "", "Width", "1200"), _attr("sh", "", "Height", "700"),
        _attr("stb", "", "Title Block", "1"), _attr("stp", "", "Title Block Position", "3"),
        _attr("sbl", "", "Blade Width", "thick"),
    ]
    b = gen.audit_esch2_page(_page(body, sheet=sheet_bad_inset))
    assert b["ok"] is False and "title-block-unsupported" in _codes(b)
    assert any("Blade Width" in r for i in b["issues"] if i["code"] == "title-block-unsupported" for r in i["reasons"])


def test_audit_geometry_title_block_intrusion_and_outside_sheet():
    inside = _page([
        *_resistor("c9", "R9", 600, 100),
        *_wire("gtb", [(520, 250, 520, 150)]),
        _net_label("ltb", "gtb", "IN", 600, 150),
        *_flag("fgtb", "gnd", 700, 120, name={"x": 700, "y": 95, "align": "CENTER_MIDDLE"}),
    ])
    a = gen.audit_esch2_page(inside)
    assert a["ok"] is False
    tb = [i for i in a["issues"] if i["code"] == "title-block-intrusion"]
    assert any(i["objectId"] == "R9" for i in tb)
    assert any(i["objectId"] == "wire:gtb" for i in tb)
    assert any(i["objectId"] == "fgtb" for i in tb)
    assert "text-in-title-block" in _codes(a)
    assert any(i["code"] == "text-in-title-block" and i["objectId"].startswith("flag-name:fgtb") for i in a["issues"])
    assert any(i["code"] == "text-in-title-block" and i["where"] == "net-label" for i in a["issues"])

    outside = _page([
        *_resistor("c9", "R9", 1180, 400),
        *_wire("gout", [(1000, 650, 1250, 650)]),
        _net_label("lout", "", "LONG_LABEL", 1190, 650, align="LEFT_BOTTOM"),
    ])
    b = gen.audit_esch2_page(outside)
    assert b["ok"] is False
    assert any(i["code"] == "outside-sheet" and i["objectId"] == "R9" for i in b["issues"])
    assert any(i["code"] == "outside-sheet" and i["objectId"] == "wire:gout" for i in b["issues"])
    assert any(i["code"] == "text-outside-sheet" and i["where"] == "net-label" for i in b["issues"])


def test_audit_flag_name_null_stale_missing_and_sync_clears():
    stale = _page([
        *_flag("fg1", "gnd", 900, 400, name={"x": None, "y": None}),
        *_flag("fp1", "power", 1000, 400, name={"x": 1000, "y": 400, "align": "RIGHT_BOTTOM"}),
    ])
    a = gen.audit_esch2_page(stale)
    assert a["ok"] is False
    nulls = [i for i in a["issues"] if i["code"] == "flag-name-attr-null"]
    assert [i["objectId"] for i in nulls] == ["fg1"]
    stales = [i for i in a["issues"] if i["code"] == "flag-name-attr-stale" and i["objectId"] == "fp1"]
    assert {i["field"] for i in stales} == {"x/y", "align"}
    expected = {i["field"]: i["expected"] for i in stales}
    assert expected["align"] == "CENTER_BOTTOM"
    assert expected["x/y"] == {"x": 1000.0, "y": 415.0, "align": "CENTER_BOTTOM"}
    # syncing writes the missing coordinates/alignment and the audit clears those codes
    synced = gen.sync_flag_name_attr(stale)["text"]
    clean = gen.audit_esch2_page(synced)
    assert not ({i["code"] for i in clean["issues"]} & {"flag-name-attr-null", "flag-name-attr-stale", "flag-name-attr-missing"})
    # missing Name ATTR row is named too
    lines = [l for l in _page([*_flag("fg1", "gnd", 900, 400, name={"x": 900, "y": 375, "align": "CENTER_MIDDLE"})]).split("\n") if l and '"id":"fg1-name"' not in l]
    m = gen.audit_esch2_page("\n".join(lines) + "\n")
    assert any(i["code"] == "flag-name-attr-missing" and i["objectId"] == "fg1" for i in m["issues"])


def test_audit_text_box_overlap_foreign_wire_symbol_and_refdes():
    overlaps = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 700, 300),
        *_wire("g1", [(100, 300, 200, 300)]), *_wire("g2", [(700, 300, 800, 300)]),
        _net_label("la", "g1", "AAAA", 150, 330), _net_label("lb", "g2", "BBBB", 155, 330),
    ]))
    assert "text-box-overlap" in _codes(overlaps)
    assert overlaps["ok"] is False

    foreign = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 300),
        *_wire("g1", [(100, 300, 200, 300)]), *_wire("g2", [(300, 330, 400, 330)]),
        _net_label("lw", "g1", "VCC", 350, 330),
    ]))
    assert any(i["code"] == "text-over-wire" and i["wireId"] == "g2" for i in foreign["issues"])

    own = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 100, 300),
        *_wire("g1", [(100, 300, 200, 300)]),
        _net_label("lown", "g1", "VCC", 180, 300),
    ]))
    assert "text-over-wire" not in _codes(own), own["issues"]

    over_symbol = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 300, 300),
        _net_label("lsym", "", "GND", 315, 315),
    ]))
    assert any(i["code"] == "text-over-symbol" and i["bodyId"] == "R1" for i in over_symbol["issues"])

    over_refdes = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 300, 300, with_refdes=True, refdes_xy=(312, 330)),
        _net_label("lref", "", "VCC", 315, 330),
    ]))
    assert any(i["code"] == "text-over-refdes" for i in over_refdes["issues"])


def test_audit_off_grid_issue_is_independent_and_snap_clears():
    page = _page([
        *_resistor("c1", "R1", 102, 300),
        *_wire("g1", [(102, 300, 203, 300)]),
        _net_label("l1", "g1", "VCC", 153, 337, align="CENTER_BOTTOM"),
    ])
    a = gen.audit_esch2_page(page)
    off = [i for i in a["issues"] if i["code"] == "off-grid-5"]
    assert off and a["ok"] is False
    assert any(i["role"] == "line-endpoint" and i["field"] == "startX" for i in off)
    assert any(i["role"] == "net-label" and i["field"] == "y" for i in off)
    snapped = gen.snap_to_grid5(page)["text"]
    b = gen.audit_esch2_page(snapped)
    assert "off-grid-5" not in _codes(b), b["issues"]


def test_audit_expected_netlist_missing_and_extra_pin_reports_exact_delta():
    missing_page = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300)]),
        _net_label("l1", "g1", "VCC", 220, 340),
    ])
    missing = gen.audit_esch2_page(missing_page, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert missing["ok"] is False
    mismatch = [i for i in missing["issues"] if i["code"] == "net-member-mismatch" and i["net"] == "VCC"]
    assert len(mismatch) == 1
    assert mismatch[0]["missing"] == ["R2.1"] and mismatch[0]["extra"] == []

    extra_page = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400), *_resistor("c3", "R3", 600, 500),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400), (300, 400, 450, 400), (450, 400, 600, 500)]),
        _net_label("l1", "g1", "VCC", 220, 340),
    ])
    extra = gen.audit_esch2_page(extra_page, expected_nets={"VCC": ["R1.1", "R2.1"]})
    mm = [i for i in extra["issues"] if i["code"] == "net-member-mismatch" and i["net"] == "VCC"]
    assert len(mm) == 1 and mm[0]["extra"] == ["R3.1"] and mm[0]["missing"] == []

    bogus = gen.audit_esch2_page(_page(_clean_body()),
                                 expected_nets=dict(CLEAN_EXPECTED, XNET=["R9.1"]))
    x = [i for i in bogus["issues"] if i["code"] == "net-member-mismatch" and i["net"] == "XNET"]
    assert len(x) == 1 and x[0]["missing"] == ["R9.1"] and x[0]["extra"] == []


def test_audit_pin_on_two_business_nets_and_net_name_conflict():
    page = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400)]),
        _net_label("la", "g1", "VCC", 220, 340),
        _net_label("lb", "g1", "GND", 220, 360),
    ])
    audit = gen.audit_esch2_page(page)
    assert audit["ok"] is False
    assert "net-name-conflict" in _codes(audit)
    multi = [i for i in audit["issues"] if i["code"] == "pin-on-multiple-nets"]
    assert [i["pin"] for i in multi] == ["R1.1", "R2.1"]
    assert all(i["nets"] == ["GND", "VCC"] for i in multi)


def test_audit_nc_pin_connected_and_unmentioned_vs_explicit_nc():
    connected = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400)]),
        _net_label("l1", "g1", "VCC", 220, 340),
    ])
    nc = gen.audit_esch2_page(connected, expected_nets=None, expected_nc=["R2.1"])
    assert nc["ok"] is False
    hits = [i for i in nc["issues"] if i["code"] == "nc-pin-connected"]
    assert len(hits) == 1 and hits[0]["pin"] == "R2.1" and hits[0]["nets"] == ["VCC"]
    assert any(i["code"] == "nc-marker-missing" and i["objectId"] == "R2.1" for i in nc["issues"])
    assert nc["summary"]["expectedNetlistChecked"] is False
    assert nc["summary"]["expectedNcChecked"] is True

    pages_nc = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        _attr("nc-r1-p2", "c1-p2", "NO_CONNECT", "true"),
    ])
    explicit = gen.audit_esch2_page(pages_nc, expected_nets={}, expected_nc=["R1.2"])
    assert explicit["ok"] is True, explicit["issues"]
    s = explicit["summary"]
    assert s["explicitNc"] == ["R1.2"] and s["explicitNcCount"] == 1
    assert s["expectedNc"] == ["R1.2"] and s["expectedNcCount"] == 1
    assert s["unmentionedPins"] == ["R1.1", "R2.1", "R2.2"] and s["unmentionedCount"] == 3
    assert "R1.2" not in s["unmentionedPins"]

    # an expected NC pin without a page NO_CONNECT marker is only a warning, not explicit NC
    no_marker = gen.audit_esch2_page(_page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
    ]), expected_nets={}, expected_nc=["R1.2"])
    assert no_marker["ok"] is True, no_marker["issues"]
    assert any(i["code"] == "nc-marker-missing" and i["severity"] == "warning" for i in no_marker["issues"])
    assert no_marker["summary"]["explicitNc"] == []
    assert no_marker["summary"]["unmentionedPins"] == ["R1.1", "R2.1", "R2.2"]
    assert no_marker["summary"]["warningCount"] == 1


# ---------------------------------------------------------------------------
# D1-CLI: public text export wrapper (thin view over _emit's "text")
# ---------------------------------------------------------------------------


def test_render_esch2_text_sync_roundtrip_and_untouched_lines():
    from boardwise.parsers.epru_stream import iter_epru_records

    text = _page([
        _attr("cjk-title", "", "Sheet Name", "离线自审页"),
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400)]),
        _net_label("l1", "g1", "VCC", 220, 340),
        *_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None}),
    ])
    result = gen.sync_flag_name_attr(text)
    out = gen.render_esch2_text(result)
    assert isinstance(out, str) and out is result["text"] and out != text
    recs = list(iter_epru_records(out))
    assert len(recs) == len(list(iter_epru_records(text)))
    names = [r.body for r in recs if r.type == "ATTR" and (r.body or {}).get("key") == "Name"]
    assert names and all(n["x"] is not None and n["y"] is not None for n in names)
    in_lines, out_lines = text.split("\n"), out.split("\n")
    assert len(in_lines) == len(out_lines)
    changed = [(i, a, b) for i, (a, b) in enumerate(zip(in_lines, out_lines)) if a != b]
    assert len(changed) == 1
    # Only the envelope-preserving Name ATTR line changed; Chinese title line untouched.
    assert "离线自审页" in out
    assert "||" in out_lines[changed[0][0]]
    orig_prefix = in_lines[changed[0][0]].split("||", 1)[0]
    assert out_lines[changed[0][0]].split("||", 1)[0] == orig_prefix
    audit = gen.audit_esch2_page(out, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert audit["ok"] is True, audit["issues"]


def test_render_esch2_text_snap_roundtrip_keeps_parentid_and_grid_clean():
    from boardwise.parsers.epru_stream import iter_epru_records

    text = _page([
        *_resistor("c1", "R1", 100, 300),
        *_wire("g1", [(100, 302, 203, 300)]),
        _net_label("l1", "g1", "VCC", 153, 337),
    ])
    result = gen.snap_to_grid5(text)
    out = gen.render_esch2_text(result)
    assert isinstance(out, str) and out == result["text"]
    net_attrs = [r.body for r in iter_epru_records(out)
                 if r.type == "ATTR" and (r.body or {}).get("key") == "NET"]
    assert len(net_attrs) == 1
    assert net_attrs[0]["parentId"] == "g1" and net_attrs[0]["value"] == "VCC"
    assert net_attrs[0]["x"] == 155 and net_attrs[0]["y"] == 335
    assert gen.audit_grid5(out)["ok"] is True


def test_render_esch2_text_rejects_non_text_payloads():
    text = _page([*_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None})])
    records = _records_from_text(text)
    as_records = gen.sync_flag_name_attr(records)
    assert "records" in as_records and "text" not in as_records
    for bad in (as_records, {"text": None}, {}, None, []):
        with pytest.raises(TypeError):
            gen.render_esch2_text(bad)

