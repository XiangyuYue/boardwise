# -*- coding: utf-8 -*-
import base64, json, sys, types
from pathlib import Path

WT = Path(r"E:/boardwise/.tmp_wt/lw7_apply_speed")
assert str(WT) in sys.path, sys.path[:3]
import boardwise
assert "lw7_apply_speed" in boardwise.__file__, boardwise.__file__
from boardwise import cli
from boardwise.core.changeplan import ChangePlan
from boardwise.core import pageframe
from boardwise.engines import drawapply, partvisibility

SRC_SPEC = Path(r"E:/boardwise/.tmp_a_side/s2_r0/A/DEV-01/stages/r00_spec")
REAL_PLAN = Path(r"E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/retry_long1/plan.json")
REAL_LAYOUT = Path(r"E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/retry_long1/layout.json")
PROPOSAL = WT / "docs/verification/draw-lightweight-overnight/dev01-r2/proposal_r1.json"

LIVE_SHEET = {"Width": "1170", "Height": "825", "Blade Width": "10", "Title Block Position": "3", "Title Block": "1"}

class FakeBridgeError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

def _rec(kind, rid, body):
    return json.dumps({"type": kind, "id": rid, "ticket": 1}) + "||" + json.dumps(body) + "|"

def _live_netlist_for(plan, perturb=False):
    live = {"components": {}}
    stated = drawapply.planned_net_names(plan)
    for index, island in enumerate(sorted({tuple(item.mates) for item in plan.change.islands})):
        name = next((stated[m] for m in sorted(island) if m in stated), f"NET{index + 1}")
        if perturb and index == 0:
            name = "WRONG_NET_INJECTED"
        for member in island:
            des, _s, pin = member.partition(".")
            entry = live["components"].setdefault("c" + str(len(live["components"])), {"props": {"Designator": des}, "pinInfoMap": {}})
            entry["pinInfoMap"][pin] = {"net": name}
    return live

class FakeEditor:
    def __init__(self, plan, page_uuid, mode):
        self.plan = plan
        self.page = page_uuid
        self.mode = mode
        self.calls = []
        self.comps = {}   # des -> dict
        self.wires = []   # {net, points}
        self.flags = []   # {net, x, y, kind}
        self.values = {}  # des -> {Value: str}
        self.vis = {}     # des -> bool|None
        self.raw_value_flag_missing = set()
        self.netlist_reads = 0
        self._seq = 0

    def _id(self, prefix):
        self._seq += 1
        return f"{prefix}{self._seq:04d}"

    def geometry(self):
        comps = [
            {"primitiveId": c["pid"], "state": {
                "PrimitiveId": c["pid"], "Designator": des, "X": c["x"], "Y": c["y"],
                "Rotation": c["rotation"], "Mirror": c["mirror"], "ComponentType": "part",
                "OtherProperty": dict(self.values.get(des) or {}),
                "Symbol": {"name": c.get("symbolName") or "sym", "libraryUuid": c.get("libraryUuid") or "lib"},
            }}
            for des, c in sorted(self.comps.items())
        ]
        comps.extend(
            {"primitiveId": f"fl-{i}", "state": {"ComponentType": "netflag", "Designator": None, "Net": f["net"], "X": f["x"], "Y": f["y"]}}
            for i, f in enumerate(self.flags)
        )
        wires = [
            {"primitiveId": f"w-{i}", "state": {"Line": [v for pt in w["points"] for v in pt], "Net": w["net"]}}
            for i, w in enumerate(self.wires)
        ]
        return {
            "components": comps, "wires": wires, "netlabels": [], "pins": [],
            **{k: [] for k in drawapply.DRAWING_SECTIONS},
            "bboxes": {},
            "meta": {"available": {"components": True, "wires": True, "pins": True, "netlabels": True, "bboxes": True, **{k: True for k in drawapply.DRAWING_SECTIONS}}},
        }

    def doc_source(self):
        lines = [
            _rec("DOCHEAD", "", {"docType": "SCH_PAGE", "uuid": self.page}),
            _rec("COMPONENT", "sheet-1", {"x": 0, "y": 0, "rotation": 0, "parentId": ""}),
        ]
        for i, (k, v) in enumerate(LIVE_SHEET.items()):
            lines.append(_rec("ATTR", f"sheet-a{i}", {"key": k, "value": v, "parentId": "sheet-1"}))
        for des, c in sorted(self.comps.items()):
            pid = c["pid"]
            lines.append(_rec("COMPONENT", pid, {"x": c["x"], "y": c["y"], "parentId": ""}))
            lines.append(_rec("ATTR", f"{pid}-d", {"key": "Designator", "value": des, "parentId": pid, "valueVisible": True}))
            body = {"key": "Name", "value": "={Value}", "parentId": pid}
            if des not in self.raw_value_flag_missing:
                v = self.vis.get(des, True)
                body["valueVisible"] = v
            lines.append(_rec("ATTR", f"{pid}-n", body))
        return "\n".join(lines)

    def attr_rows(self):
        rows = []
        for des, c in sorted(self.comps.items()):
            pid = c["pid"]
            rows.append({"primitiveId": f"{pid}-d", "parentPrimitiveId": pid, "key": "Designator", "value": des,
                         "x": c["x"], "y": c["y"] - 10, "rotation": 0, "alignMode": 1, "keyVisible": True, "valueVisible": True})
            r = {"primitiveId": f"{pid}-n", "parentPrimitiveId": pid, "key": "Name", "value": "={Value}",
                 "x": c["x"], "y": c["y"] + 10, "rotation": 0, "alignMode": 1, "keyVisible": True}
            if des not in self.raw_value_flag_missing:
                r["valueVisible"] = self.vis.get(des, True)
            else:
                pass
            rows.append(r)
        return rows

    async def call(self, action, params=None, **_route):
        params = dict(params or {})
        self.calls.append({"action": action, "params": params})
        if action == "doc.list":
            return {"documents": [{"uuid": self.page, "name": "DEV-01", "type": "sch"}],
                    "projects": [{"projectUuid": "proj-1", "name": "test v4", "focused": True}],
                    "active": {"uuid": self.page, "type": "sch"}, "count": 1}
        if action == "doc.focus":
            return {"activated": True}
        if action == "sys.identity":
            return {"consistent": True, "consistentBasis": "project-uuid", "pageUuid": self.page}
        if action == "sys.get_document_source":
            src = self.doc_source()
            mc = int(params.get("maxChars") or 4_000_000)
            return {"source": "fake", "uuid": self.page, "type": "page", "chars": len(src), "maxChars": mc,
                    "truncated": len(src) > mc, "data": src[:mc]}
        if action == "sys.set_document_source":
            src = str(params.get("source") or "")
            for des in list(self.comps):
                vis = partvisibility.value_row_visible(src, des)
                if vis is not None:
                    self.vis[des] = vis
            return {"uuid": self.page, "written": True}
        if action == "sys.get_project_file":
            return {"data": base64.b64encode(b"fake-epro2-bytes").decode("ascii"), "isZip": True, "fileType": "epro2"}
        if action == "sys.probe":
            return {"checks": {"sch_PrimitiveAttribute": {"status": {"modify": "function"}}}}
        if action == "sch.geometry":
            return self.geometry()
        if action == "sch.netlist":
            self.netlist_reads += 1
            if self.mode == "post_bad" and self.netlist_reads >= 2:
                payload = _live_netlist_for(self.plan, perturb=True)
            else:
                payload = _live_netlist_for(self.plan) if self.wires or self.flags else {"components": {}}
            return {"type": params.get("type"), "text": json.dumps(payload)}
        if action == "sch.component_pins":
            pid = str(params.get("primitiveId") or "")
            hit = next((des for des, c in self.comps.items() if c["pid"] == pid), None)
            pins = []
            if hit is not None:
                c = self.comps[hit]
                shift = 41.0 if self.mode == "pin_bad" else 0.0
                for p in c["pins"]:
                    pins.append({"X": c["x"] + p["dx"] + shift, "Y": c["y"] + p["dy"], "PinNumber": p["number"], "PinName": p["number"], "Rotation": c["rotation"], "PinLength": 10})
            return {"primitiveId": pid, "returned": len(pins), "pins": pins}
        if action == "sch.list_attributes":
            rows = self.attr_rows()
            pp = params.get("parentPrimitiveId")
            if pp:
                rows = [r for r in rows if r["parentPrimitiveId"] == pp]
            return {"pageUuid": self.page, "parentPrimitiveId": pp or None, "count": len(rows), "attributes": rows, "readErrors": []}
        if action == "sch.move_attribute":
            rows = self.attr_rows()
            t = next((r for r in rows if r["primitiveId"] == params.get("primitiveId")), None)
            if t is None:
                raise FakeBridgeError("NOT_FOUND", f"attribute {params.get("primitiveId")} not on page")
            for wire, param_key in (("parentPrimitiveId", "parentPrimitiveId"), ("key", "expectedKey"), ("value", "expectedValue")):
                if (t.get(wire) or "") != (params.get(param_key) or ""):
                    raise FakeBridgeError("CONNECTOR_ERROR", f"identity mismatch on {wire}: got {t.get(wire)!r} expected {params.get(param_key)!r}")
            ppid = t["parentPrimitiveId"]
            des = next(d for d, c in self.comps.items() if c["pid"] == ppid)
            before = dict(t)
            if "valueVisible" in params:
                if "valueVisible" not in t:
                    raise FakeBridgeError("NOT_IMPLEMENTED", "no getState_ValueVisible")
                self.vis[des] = bool(params["valueVisible"])
            after_v = self.vis.get(des, True)
            ok = after_v is params.get("valueVisible")
            return {"primitiveId": t["primitiveId"], "applied": ok, "wrote": True, "before": before,
                    "after": {"valueVisible": after_v}, "mismatched": [] if ok else [{"field": "valueVisible", "expected": params.get("valueVisible"), "actual": after_v}]}
        if action == "sch.place_component":
            des = str(params.get("designator") or "")
            if not des and params.get("deviceUuid") == "GROUND-DEV":
                # ground flag placed by library device: find net from keyword? record as generic flag
                self.flags.append({"net": "GND", "x": float(params["x"]), "y": float(params["y"]), "kind": "Ground"})
                return {"uuid": f"fl-{len(self.flags)}", "device": {"uuid": params.get("deviceUuid")}}
            part = next(p for p in self.plan.change.draw_parts if p.designator == des)
            pid = self._id("c-")
            self.comps[des] = {"pid": pid, "x": float(params["x"]), "y": float(params["y"]),
                               "rotation": float(params.get("rotation") or 0), "mirror": bool(params.get("mirror")),
                               "lcsc": part.lcsc, "pins": [{"number": p.number, "dx": p.dx, "dy": p.dy} for p in part.pins],
                               "libraryUuid": params.get("libraryUuid") or "lib-1", "symbolName": "sym-" + des}
            self.values[des] = {}
            if part.value_key and part.value:
                self.values[des][part.value_key] = part.value if self.mode != "mismatch" else "LIB-PLACEHOLDER-WRONG"
            self.vis[des] = True
            return {"uuid": pid, "resolvedBy": "uuid", "device": {"uuid": params.get("deviceUuid") or "", "libraryUuid": params.get("libraryUuid") or ""}}
        if action == "sch.set_component_attribute":
            pid = str(params.get("primitiveId") or "")
            des = next((d for d, c in self.comps.items() if c["pid"] == pid), None)
            if des is None:
                raise FakeBridgeError("NOT_FOUND", "no component")
            key = str(params.get("key") or "Value")
            val = str(params.get("value") or "")
            self.values.setdefault(des, {})[key] = val
            return {"primitiveId": pid, "attributes": {key: val}, "applied": True, "wrote": True, "otherPropertyAfter": dict(self.values[des]), "mismatched": []}
        if action == "sch.place_wire":
            if self.mode == "wire_timeout" and not any(c["action"] == "sch.place_wire" and c["params"].get("_never") for c in []) and sum(1 for c in self.calls if c["action"] == "sch.place_wire") == 1:
                raise FakeBridgeError("TIMEOUT", "simulated wire timeout (write outcome unknown)")
            self.wires.append({"net": str(params.get("net") or ""), "points": [list(p) for p in params.get("points") or []]})
            return {"uuid": f"w-{len(self.wires)}", "net": params.get("net")}
        if action == "lib.device.search":
            return {"keyword": params.get("keyword"), "returned": 0, "shown": 0, "items": []}
        if action == "sch.place_power":
            self.flags.append({"net": str(params.get("net") or ""), "x": float(params["x"]), "y": float(params["y"]), "kind": str(params.get("kind") or "")})
            return {"uuid": f"fl-{len(self.flags)}"}
        if action == "sch.doc.save":
            return {"saved": True}
        if action == "export.render":
            blob = b"\x89PNG\r\n\x1a\n" + b"fake-png"
            return {"format": "png", "scope": "page", "pageUuid": self.page, "data": base64.b64encode(blob).decode("ascii")}
        raise AssertionError(f"fake editor unhandled action {action} params={list(params)}")

    async def close(self):
        return None

def prepare_plan(mode, plan_path, out_dir, tag):
    plan = ChangePlan.load(str(plan_path))
    if mode == "match_allvis":
        for p in plan.change.draw_parts:
            p.value_visible = True
    # Rebuild baseline against this fake empty page so the census guard checks a real matching baseline.
    empty_editor = FakeEditor(plan, plan.source.page_uuid or "page-fake", mode)
    cen = drawapply.canvas_census(empty_editor.geometry())
    try:
        plan.change.draw_baseline.digest = cen.digest
        plan.change.draw_baseline.page_uuid = plan.source.page_uuid
    except Exception:
        pass
    outp = out_dir / f"plan_{tag}.json"
    plan.dump(str(outp))
    return outp, ChangePlan.load(str(outp))

def run_case(mode, plan_path, tag, out_dir, extra_layout=None):
    plan = ChangePlan.load(str(plan_path))
    page = plan.source.page_uuid or "page-fake"
    plan_path2, plan2 = prepare_plan(mode, plan_path, out_dir, tag)
    editor = FakeEditor(plan2, page, mode)
    if mode == "unflagged_hide":
        hid = [p.designator for p in plan2.change.draw_parts if not p.value_visible]
        target = hid[0] if hid else plan2.change.draw_parts[0].designator
        editor.raw_value_flag_missing.add(target)

    base_findings = sorted(plan2.change.baseline_findings) if plan2.change.draw_baseline.findings_read else []
    class _Model:
        components = {}
        def __init__(self, findings):
            self._f = findings
        def designators(self):
            return ["R777"]

    orig_open = cli._open_cli
    orig_parse = cli._model_from_export
    orig_find = cli._baseline_findings
    state = {"model_reads": 0}
    def _model(blob, notes):
        state["model_reads"] += 1
        if state["model_reads"] == 1:
            return _Model(base_findings)
        return _Model(base_findings + (["rule|NEW|grown"] if mode == "new_finding" else []))

    class _ClientFactory:
        @staticmethod
        async def open(*_a, **_kw):
            return editor

    cli._open_cli = lambda args: (_ClientFactory, FakeBridgeError, 61190, "tok")
    cli._model_from_export = _model
    cli._baseline_findings = lambda model, intent=None: list(model._f)
    report_file = out_dir / f"report_{tag}.json"
    render_file = out_dir / f"render_{tag}.png"
    argv = ["draw", "apply", str(plan_path2), "--page", page,
            "--circuit", str(SRC_SPEC / "circuit.json"),
            "--presentation", str(SRC_SPEC / "presentation.json"),
            "--profiles", str(SRC_SPEC / "profiles.json"),
            "--render", str(render_file), "--json", str(report_file)]
    if extra_layout or REAL_LAYOUT.is_file():
        argv += ["--layout", str(extra_layout or REAL_LAYOUT)]
    try:
        rc = cli.main(argv)
    finally:
        cli._open_cli = orig_open
        cli._model_from_export = orig_parse
        cli._baseline_findings = orig_find
    report = json.loads(report_file.read_text(encoding="utf-8")) if report_file.is_file() else {}
    actions = [c["action"] for c in editor.calls]
    part_places = [c["params"] for c in editor.calls if c["action"] == "sch.place_component" and c["params"].get("designator")]
    flag_power = [c["params"] for c in editor.calls if c["action"] == "sch.place_power"]
    flag_comp = [c["params"] for c in editor.calls if c["action"] == "sch.place_component" and not c["params"].get("designator")]
    counts = {}
    for a in actions:
        counts[a] = counts.get(a, 0) + 1
    steps = report.get("steps") or []
    summary = {
        "mode": mode, "tag": tag, "rc": rc, "ok": report.get("ok"), "outcome": report.get("outcome"),
        "reason": report.get("reason"), "counts": counts,
        "partPlaceCount": len(part_places), "flagPlaceTotal": len(flag_power) + len(flag_comp),
        "wirePlaceCount": counts.get("sch.place_wire", 0),
        "pinsRpc": counts.get("sch.component_pins", 0),
        "setAttrRpc": counts.get("sch.set_component_attribute", 0),
        "moveAttrRpc": counts.get("sch.move_attribute", 0),
        "setDocSrcRpc": counts.get("sys.set_document_source", 0),
        "getDocSrcRpc": counts.get("sys.get_document_source", 0),
        "getProjFileRpc": counts.get("sys.get_project_file", 0),
        "geometryRpc": counts.get("sch.geometry", 0),
        "saveRpc": counts.get("sch.doc.save", 0),
        "renderRpc": counts.get("export.render", 0),
        "guardsChecked": (report.get("guards") or {}).get("checked"),
        "guardsProblems": (report.get("guards") or {}).get("problems"),
        "hiddenReadBack": ((report.get("write") or {}).get("hiddenValues") or {}).get("readBack"),
        "hiddenConfirmed": ((report.get("write") or {}).get("hiddenValues") or {}).get("confirmed"),
        "hiddenActualInSim": {d: editor.vis.get(d) for d in ((report.get("write") or {}).get("hiddenValues") or {}).get("declared") or []},
        "valuesReport": [{"des": v.get("designator"), "applied": v.get("applied"), "readBack": v.get("readBack"), "alreadyMatches": v.get("alreadyMatches"), "skippedWrite": v.get("skippedWrite")} for v in ((report.get("write") or {}).get("values") or [])][:3],
        "valuesAppliedCount": sum(1 for v in ((report.get("write") or {}).get("values") or []) if v.get("applied")),
        "valueReadbackProblems": ((report.get("write") or {}).get("valueReadback") or {}).get("problems"),
        "verificationOk": (report.get("verification") or {}).get("ok"),
        "pinReadbackProblems": ((report.get("write") or {}).get("pinReadback") or {}).get("problems"),
        "allStepsHaveMs": bool(steps) and all(isinstance(s.get("ms"), int) and s.get("ms") >= 0 for s in steps),
        "stageTimingsMs": report.get("stageTimingsMs"),
        "nSteps": len(steps),
        "notesTail": (report.get("notes") or [])[-3:],
    }
    return summary, {"actionCalls": [(c["action"], c["params"]) for c in editor.calls], "reportSteps": [{k: s.get(k) for k in ("action", "purpose", "ok", "ms") if k in s} for s in steps]}

def main():
    out_dir = WT / ".tmp_lw7s"
    label = sys.argv[1]
    gen_plan = out_dir / "gen_plan_r1.json"
    gen_layout = out_dir / "gen_layout_r1.json"
    import os
    os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    rc_plan = cli.main([
        "draw", "plan",
        "--agent-proposal", str(PROPOSAL),
        "--circuit", str(SRC_SPEC / "circuit.json"),
        "--presentation", str(SRC_SPEC / "presentation.json"),
        "--profiles", str(SRC_SPEC / "profiles.json"),
        "--page-box", "0,0,1170,825",
        "--out-layout", str(gen_layout),
        "-o", str(gen_plan),
        "--json", str(out_dir / "gen_plan_summary.json"),
    ])
    summary = {}
    details = {}
    if rc_plan == 0 and gen_plan.is_file():
        summary["gen_plan"] = {"rc_plan": rc_plan, "path": str(gen_plan)}
        for mode in ("match", "match_allvis", "mismatch", "pin_bad", "post_bad", "unflagged_hide", "wire_timeout"):
            use_p = gen_plan
            s, d = run_case(mode, use_p, label + "_" + mode, out_dir)
            summary[mode] = s
            details[mode] = d
        s, d = run_case("match", gen_plan, label + "_match_genplan", out_dir)
        summary["match_genplan"] = s
        details["match_genplan"] = d
    else:
        summary["gen_plan"] = {"rc_plan": rc_plan, "exists": gen_plan.is_file()}
    (out_dir / (label + "_summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / (label + "_calls.json")).write_text(json.dumps({k: v["reportSteps"] for k, v in details.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in summary.items():
        if k == "gen_plan":
            print("gen_plan:", v)
            continue
        print(k, "rc=%s ok=%s out=%s reason=%s pins=%s setAttr=%s moveAttr=%s setDoc=%s getDoc=%s geom=%s wire=%s flag=%s save=%s hiddenRB=%s allMs=%s" % (
            v["rc"], v["ok"], v["outcome"], v["reason"], v["pinsRpc"], v["setAttrRpc"], v["moveAttrRpc"],
            v["setDocSrcRpc"], v["getDocSrcRpc"], v["geometryRpc"], v["wirePlaceCount"], v["flagPlaceTotal"],
            v["saveRpc"], v["hiddenReadBack"], v["allStepsHaveMs"]))
        if v.get("guardsProblems"):
            print("   guardsProblems:", v["guardsProblems"])
        if v["ok"] is not True and v["reason"] not in ("value_visibility_unflagged", "verification_disagrees", "wire_write_unknown", "flag_write_unknown"):
            print("   notesTail:", v.get("notesTail"))

if __name__ == "__main__":
    main()
