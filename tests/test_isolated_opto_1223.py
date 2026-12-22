"""Pin the live V4 isolated optocoupler delivery topology, audit readings and copper separation.

Reads only tracked artifacts under docs/verification/parity-isolated-opto-1223/ and recomputes
copper connectivity and S-22 from render_final.svg independently of post_audit's booleans.
"""
from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree as ET

from boardwise.core.netdomains import domain_of

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "verification" / "parity-isolated-opto-1223"


def _load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _pt(x, y):
    return (round(float(x), 4), round(float(y), 4))


def _on_seg(p, a, b) -> bool:
    px, py = p
    ax, ay = a
    bx, by = b
    if ax == bx == px:
        return min(ay, by) - 1e-4 <= py <= max(ay, by) + 1e-4
    if ay == by == py:
        return min(ax, bx) - 1e-4 <= px <= max(ax, bx) + 1e-4
    return False


def _wire_segments():
    root = ET.parse(DATA / "render_final.svg").getroot()
    segs = []
    for el in root.iter():
        if el.tag.endswith("polyline") and el.attrib.get("c_partid") == "wire":
            raw = [float(t) for t in el.attrib["points"].split()]
            pts = [_pt(raw[i], -raw[i + 1]) for i in range(0, len(raw), 2)]
            for a, b in zip(pts, pts[1:]):
                if a != b:
                    segs.append((a, b))
    return segs


def _components(extra_points):
    segs = _wire_segments()
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for a, b in segs:
        union(a, b)
    pts = list({p for s in segs for p in s} | {_pt(*p) for p in extra_points})
    for a, b in segs:
        on = [p for p in pts if _on_seg(p, a, b)]
        for p in on[1:]:
            union(on[0], p)
    out = {}
    for p in pts:
        out[p] = find(p)
    return out, segs


def _s22_ok(segs, tip, axis) -> bool:
    t = _pt(*tip)
    touching = [s for s in segs if _on_seg(t, s[0], s[1])]
    if not touching:
        return False
    for a, b in touching:
        for end in (a, b):
            if end == t:
                continue
            dx, dy = end[0] - t[0], end[1] - t[1]
            ux = 0.0 if abs(dx) < 1e-6 else (1.0 if dx > 0 else -1.0)
            uy = 0.0 if abs(dy) < 1e-6 else (1.0 if dy > 0 else -1.0)
            cross = axis[0] * uy - axis[1] * ux
            dot = axis[0] * ux + axis[1] * uy
            if abs(cross) > 1e-6 or dot < 1.0 - 1e-6:
                return False
    return True


def test_circuit_spec_is_isolated_and_every_signal_net_has_source_and_return() -> None:
    circ = _load("inputs/circuit.json")
    assert len(circ["parts"]) == 6
    nets = {n["id"]: set(n["members"]) for n in circ["nets"]}
    assert len(nets) == 6
    assert nets["PGND"] == {"J1.1", "U1.2"}
    assert nets["GND"] == {"U1.3", "C1.2", "J2.2"}
    assert nets["PGND"].isdisjoint(nets["GND"])
    assert domain_of("PGND") != domain_of("GND")
    # No dangling single-pin signal net: every signal has at least two terminals
    for net in circ["nets"]:
        if net["class"] == "signal":
            assert len(net["members"]) >= 2, net
    # LED pins 1/2 on input side, transistor pins 3/4 on output side
    assert nets["LED_A"] == {"R1.2", "U1.1"}
    assert nets["IN_SIG"] == {"J1.2", "R1.1"}
    assert "U1.4" in nets["OUT_SIG"] and "R2.2" in nets["OUT_SIG"] and "J2.1" in nets["OUT_SIG"]
    assert "R2.1" in nets["VCC_5V"]


def test_recorded_audits_are_green() -> None:
    audit = _load("post_audit.json")
    assert audit["pageUuid"] and audit["pinCount"] == 14
    assert audit["protel2ExactGroupAllOK"] is True
    assert all(v == 1 for v in audit["protel2DesignatorUniqueness"].values())
    assert audit["modelAuditSummary"]["pinPartitionAllOK"] is True
    assert audit["modelAuditSummary"]["strongGroundSeparationInModel"] is True
    assert audit["svgCopperAnalysis"]["isolationCopperProofOK"] is True
    assert audit["svgCopperAnalysis"]["crossNetCopperShortComponents"] == []
    assert audit["svgCopperAnalysis"]["crossComponentWireContactCount"] == 0
    assert audit["s22LiveSvg"]["allOK"] is True and audit["s22LiveSvg"]["defectCount"] == 0
    assert audit["textBboxOverlapsCount"] == 0
    assert audit["visibleNetlabelsOnWires"] == 0
    assert audit["groundNetDomains"]["PGND"] != audit["groundNetDomains"]["GND"]

    ma = _load("model_pin_audit.json")
    assert len(ma["pinRows"]) == 14
    assert all(r["partitionOK"] is True for r in ma["pinRows"])

    lint = _load("lint_report.json")
    assert lint["exitCode"] == 0
    assert lint["counts"] == {"ERROR": 0, "WARN": 0, "INFO": 0}
    assert lint["skipped"] == []
    review = (DATA / "INDEPENDENT_VISUAL_REVIEW.md").read_text(encoding="utf-8")
    assert review.startswith("VERDICT: PASS")


def test_independent_svg_recompute_proves_isolation_and_s22() -> None:
    audit = _load("post_audit.json")
    s22_rows = {r["specPin"]: r for r in audit["s22LiveSvg"]["rows"]}
    protel_rows = {r["specPin"]: r for r in audit["protel2PinRows"]}
    assert len(s22_rows) == 14 and set(s22_rows) == set(protel_rows)

    tips = {sp: tuple(r["tip"]) for sp, r in s22_rows.items()}
    flag_pts = [tuple(f["xy"]) for f in audit["svgCopperAnalysis"]["flagOriginOnWireChecks"]]
    comp_of_point, segs = _components(list(tips.values()) + flag_pts)

    # S-22 recomputed directly on SVG polylines for all 14 pins
    for sp, r in s22_rows.items():
        assert _s22_ok(segs, r["tip"], tuple(r["axis"])), f"S-22 failed for {sp}"

    # Every pin's root maps to exactly one source net inside its copper component
    roots_to_nets: dict = {}
    for sp, root in comp_of_point.items():
        if sp in tips:
            continue
    for sp, tip in tips.items():
        rt = comp_of_point[_pt(*tip)]
        roots_to_nets.setdefault(rt, set()).add(protel_rows[sp]["srcNet"])
    for r in audit["protel2PinRows"]:
        pass
    # Flag roots map to their own net too
    for f in audit["svgCopperAnalysis"]["flagOriginOnWireChecks"]:
        rt = comp_of_point[_pt(*f["xy"])]
        roots_to_nets.setdefault(rt, set()).add(f["net"])

    assert all(len(nets) == 1 for nets in roots_to_nets.values()), roots_to_nets

    pgnd_roots = {comp_of_point[_pt(*tips[sp])] for sp in tips if protel_rows[sp]["srcNet"] == "PGND"}
    gnd_roots = {comp_of_point[_pt(*tips[sp])] for sp in tips if protel_rows[sp]["srcNet"] == "GND"}
    assert pgnd_roots.isdisjoint(gnd_roots)
    assert len(pgnd_roots) == 2 and len(gnd_roots) == 3

    # U1.2 (LED cathode) and U1.3 (transistor emitter) never share a copper component
    assert comp_of_point[_pt(*tips["U1.2"])] != comp_of_point[_pt(*tips["U1.3"])]

    # Each signal net is a single copper tree touching all its expected pins
    for sn in ("IN_SIG", "LED_A", "OUT_SIG"):
        sp_list = [sp for sp in tips if protel_rows[sp]["srcNet"] == sn]
        assert len(sp_list) >= 2
        roots = {comp_of_point[_pt(*tips[sp])] for sp in sp_list}
        assert len(roots) == 1, sn
