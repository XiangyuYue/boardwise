"""Measure one PCB net pair and report same-layer and projected clearances.

Each measurement retains its kernel result. Coordinates additionally require
unique pin identities and unrotated, hole-free rectangular surface pads.
The optional product screen uses a caller-supplied table and four insulation
facts. The existing voltage rule independently evaluates the requested rails.
"""

from __future__ import annotations

import math
from dataclasses import asdict, replace
from decimal import Decimal
from typing import Any

from ..core.designintent import DesignIntent, IntentRail
from ..core.geometry import MIL_TO_MM, BoardGeometry, PadGeometry
from ..core.measure import ClearanceResult, net_clearance, pad_corners
from ..rules.pcb.base import PcbReviewContext
from ..rules.pcb.ipc import VoltageSpacing
from . import pcbreview
from .reviewsafety import _validate_conditions

SCHEMA = "boardwise.pcbNetClearance/1"

#: The four 068Q1e insulation facts, in the order the prompts ask them. A
#: screening run needs all four; missing keys are questions, never defaults.
CONDITION_KEYS = ("workingVoltageV", "pollutionDegree", "insulationType", "altitudeM")

_SOURCE_FIELDS = ("title", "uuid", "path", "container", "boardCount")

_MM_PER_MIL = Decimal(str(MIL_TO_MM))

_LIMITATIONS = (
    "仅报告两网最近同层铜边与平面投影，非空气间隙、非爬电距离，不作整机安规结论。",
    "最近点仅对未旋转、无孔矩形贴片焊盘可定位；其他形状只保留 measurements 读数，不生成坐标。",
    "工况与电压轨均取自调用方输入，不注入开发样本下限，也不假定产品合规。",
)


def _source(source: dict | None, board: BoardGeometry) -> dict:
    """Validate and normalize the five-field source identity.

    ``boardCount`` is the container's document count, not a guess from this
    board: a caller that read one board out of three must say three.
    """
    if source is None:
        return {
            "title": str(getattr(board, "name", "") or ""),
            "uuid": "",
            "path": str(getattr(board, "source", "") or ""),
            "container": "synthetic",
            "boardCount": 1,
        }
    if not isinstance(source, dict):
        raise ValueError("source must be an object")
    if set(source) != set(_SOURCE_FIELDS):
        raise ValueError(
            "source: expected exactly title, uuid, path, container, boardCount"
        )
    # A CLI caller may legitimately pass ``uuid=None`` (068Q1e's field can be
    # empty) and an empty title; they are kept in the shape they arrived in.
    for field in ("title", "uuid", "path"):
        if source[field] is not None and not isinstance(source[field], str):
            raise ValueError(f"source.{field} must be a string or null")
    if not isinstance(source["container"], str):
        raise ValueError("source.container must be a string")
    if not source["container"].strip():
        raise ValueError("source.container must be non-empty")
    count = source["boardCount"]
    if type(count) is not int or count < 1:
        raise ValueError("source.boardCount must be a positive integer")
    return {field: source[field] for field in _SOURCE_FIELDS}


def _conditions(value: object) -> tuple[dict, dict, list[str]]:
    """Validate the 068Q1e conditions document; return facts, rails, missing keys.

    Only the two top-level keys Q1e wrote are accepted. The four insulation
    facts may be partial — a missing one is a question, not an error — but an
    unknown key, a boolean posing as a number or an illegal value is refused.
    """
    if not isinstance(value, dict):
        raise ValueError("conditions must be an object")
    extra = value.keys() - {"conditions", "rails"}
    if extra:
        raise ValueError("conditions: unknown keys: " + ", ".join(sorted(extra)))
    facts = value.get("conditions", {})
    if not isinstance(facts, dict):
        raise ValueError("conditions.conditions must be an object")
    unknown = facts.keys() - set(CONDITION_KEYS)
    if unknown:
        raise ValueError(
            "conditions.conditions: unknown keys: " + ", ".join(sorted(unknown))
        )
    # The shared validator owns the value rules; passing all four as the
    # required set lets a subset through while still refusing an illegal value.
    _validate_conditions(facts, list(CONDITION_KEYS))
    rails = value.get("rails", {})
    if not isinstance(rails, dict):
        raise ValueError("conditions.rails must be an object")
    for net, volts in rails.items():
        if not isinstance(net, str) or not net.strip():
            raise ValueError("conditions.rails: net names must be non-empty strings")
        if isinstance(volts, bool) or not isinstance(volts, (int, float)):
            raise ValueError(f"conditions.rails[{net!r}] must be a number")
        if not math.isfinite(volts):
            raise ValueError(f"conditions.rails[{net!r}] must be a finite number")
    return dict(facts), dict(rails), [key for key in CONDITION_KEYS if key not in facts]


def _table(value: object, net_a: str, net_b: str) -> dict | None:
    """The single-pair safety-gap table, or ``None`` when not requested."""
    if value is None:
        return None
    table = pcbreview.validate_safety_gap_table(value)
    group_a, group_b = table["groupA"], table["groupB"]
    if group_a != [net_a] or group_b != [net_b]:
        raise ValueError(
            "safety-gap: table must name exactly the requested pair in the "
            f"requested order ({net_a}, {net_b})"
        )
    return table


def _pad_for(board: BoardGeometry, net: str, detail: dict) -> PadGeometry | None:
    """The one pad the measurement named, or ``None`` for any doubt at all.

    Identity must be complete (component **and** pin) and unique, and the pad's
    read copper layers must be exactly the layers the measured shape carried.
    A same-named pin found twice, an unknown layer (``None``) or a layer
    disagreement is ambiguity, and ambiguity never earns coordinates.
    """
    if detail.get("kind") != "pad":
        return None
    component = str(detail.get("component") or "")
    pin = str(detail.get("pin") or "")
    layers = detail.get("layers")
    if not component.strip() or not pin.strip() or layers not in ([1], [2]):
        return None
    matches = [pad for pad in board.pads if pad.component == component and pad.pin_number == pin]
    if len(matches) != 1:
        return None
    pad = matches[0]
    return pad if pad.net == net and pad.effective_layer_ids == layers else None


def _rect_bounds(pad: PadGeometry) -> tuple[float, float, float, float] | None:
    """The pad's axis-aligned box, only for the shape this module can witness."""
    if pad.shape.strip().upper() != "RECT" or pad.has_hole:
        return None
    if not all(math.isfinite(v) for v in (pad.x, pad.y, pad.width, pad.height, pad.angle)):
        return None
    if pad.angle % 360.0 != 0:
        return None
    if not (pad.width > 0 and pad.height > 0):
        return None
    corners = pad_corners(pad)
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    return min(xs), min(ys), max(xs), max(ys)


def _nearest_axis(a0: float, a1: float, b0: float, b1: float) -> tuple[float, float]:
    """Use the midpoint when the intervals share a range of closest points."""
    if a1 < b0:
        return a1, b0
    if b1 < a0:
        return a0, b1
    middle = (max(a0, b0) + min(a1, b1)) / 2.0
    return middle, middle


def _rect_points(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[list[float], list[float]] | None:
    """Locate the nearest edges or corners. Withhold points for area overlap."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    if min(ax1, bx1) > max(ax0, bx0) and min(ay1, by1) > max(ay0, by0):
        return None
    px, qx = _nearest_axis(ax0, ax1, bx0, bx1)
    py, qy = _nearest_axis(ay0, ay1, by0, by1)
    return [px, py], [qx, qy]


def _witness(
    board: BoardGeometry, net_a: str, net_b: str, result: ClearanceResult | None
) -> tuple[dict | None, str | None]:
    """The Q1e witness for one reading, or ``(None, reason)``.

    ``mil`` is the kernel's own distance; the points are geometry. They must
    agree to 1e-9 mil — a disagreement means this module cannot locate the
    pair, and it says so instead of emitting a second number.
    """
    if result is None:
        return None, None
    pad_a = _pad_for(board, net_a, result.element_a_detail)
    pad_b = _pad_for(board, net_b, result.element_b_detail)
    if pad_a is None or pad_b is None:
        return None, "cannot verify two unique pads on known surface layers"
    bounds_a = _rect_bounds(pad_a)
    bounds_b = _rect_bounds(pad_b)
    if bounds_a is None or bounds_b is None:
        return None, "nearest pair is not an unrotated hole-free rectangle; no corner witness"
    anchors = _rect_points(bounds_a, bounds_b)
    if anchors is None:
        return None, "nearest pair's rectangles intersect in area; no unique boundary witness"
    point_a, point_b = anchors
    if abs(math.dist(point_a, point_b) - result.distance) > 1e-9:
        return None, "corner witness disagrees with the measured distance"
    pair_a = f"{pad_a.component}.{pad_a.pin_number or pad_a.id}"
    pair_b = f"{pad_b.component}.{pad_b.pin_number or pad_b.id}"
    mil = result.distance
    return {
        "pair": [pair_a, pair_b],
        "points": [point_a, point_b],
        "layers": [list(result.element_a_detail.get("layers") or []),
                   list(result.element_b_detail.get("layers") or [])],
        "shared": list(result.shared_layer_ids),
        "overlap": bool(result.overlapping),
        "mil": mil,
        "mm": float(Decimal(str(mil)) * _MM_PER_MIL),
    }, None


def _ipc(
    board: BoardGeometry,
    net_a: str,
    net_b: str,
    rails: dict,
    source: dict,
) -> dict:
    """VoltageSpacing on a view holding only the requested pair, filtered.

    The board's net index is narrowed so the rule cannot report a third net;
    the intent rails are built the way 068Q1e built them — one ``IntentRail``
    per requested net, its voltage slot empty when the caller did not state it,
    which is what keeps a missing rail an INFO row instead of silence.
    """
    view = replace(board, nets={net_a: board.net(net_a), net_b: board.net(net_b)})
    intent_rails = [
        IntentRail(
            net=net,
            # 068Q2d: a float rail must not reach the rule as ``1e-07V`` — the
            # rule's parser would read that as unreadable and report the rail as
            # missing. ``Decimal`` prints the same number in plain notation.
            slots={
                "voltage": f"{format(Decimal(str(rails[net])), 'f')}V"
            } if net in rails else {},
        )
        for net in (net_a, net_b)
    ]
    ctx = PcbReviewContext(
        board=view,
        board_title=source["title"],
        model=None,
        intent=DesignIntent(rails=intent_rails, signals=[]),
        module_of={},
    )
    findings = [asdict(finding) for finding in VoltageSpacing().check(ctx)]
    severities = {str(row.get("severity")) for row in findings}
    if "WARN" in severities:
        status = "WARN"
    elif "INFO" in severities:
        status = "INFO"
    elif findings:
        status = "unknown"
    elif not any(net in rails for net in (net_a, net_b)):
        status = "unknown"
    else:
        status = "silent"
    return {"status": status, "findings": findings}


def analyze_net_clearance(
    board: BoardGeometry,
    net_a: str,
    net_b: str,
    *,
    conditions: dict | None = None,
    table: dict | None = None,
    source: dict | None = None,
) -> dict:
    """Read one net pair: same-layer gap, plan-view projection, conditions, IPC, screen.

    ``state == "measured"`` means the same-layer nearest points are locatable
    **and** every piece of evidence the caller asked for is present. A pure
    geometry query (no ``conditions``, no ``table``) can be ``measured``; a
    screening ``fail`` can be ``measured`` too. A missing same-layer pair,
    missing conditions or rail voltages, a pending table, an unknown check or
    a shape this module cannot witness all make it ``partial`` — the readings
    that do exist are still reported.
    """
    for net in (net_a, net_b):
        if not isinstance(net, str) or not net.strip():
            raise ValueError("net names must be non-empty strings")
    if net_a == net_b:
        raise ValueError("net_a and net_b must be two different nets")

    src = _source(source, board)
    facts: dict = {}
    rails: dict = {}
    missing_conditions: list[str] = []
    if conditions is not None:
        facts, rails, missing_conditions = _conditions(conditions)
    gap_table = _table(table, net_a, net_b)
    if conditions is None and gap_table is not None:
        # An explicit screening request without the product facts: the table is
        # accepted and reported, but the screen itself is suspended.
        missing_conditions = list(CONDITION_KEYS)

    same_result = net_clearance(board, net_a, net_b, same_layer_only=True)
    projection_result = net_clearance(board, net_a, net_b)

    same, same_reason = _witness(board, net_a, net_b, same_result)
    projection, projection_reason = _witness(board, net_a, net_b, projection_result)

    gaps: list[str] = []
    if conditions is not None:
        gaps.extend(f"{net}.voltage" for net in (net_a, net_b) if net not in rails)
    for net in (net_a, net_b):
        if board.net(net).element_count == 0:
            gaps.append(f"net {net}: no copper")

    screen: dict[str, Any]
    table_minimum = gap_table["minimumMm"] if gap_table is not None else None
    table_source = gap_table["source"] if gap_table is not None else None
    if gap_table is None:
        screen = {
            "status": "not_requested",
            "minimumMm": None,
            "source": None,
            "check": None,
            "gaps": [],
        }
    elif not conditions or missing_conditions:
        screen = {
            "status": "pending",
            "minimumMm": table_minimum,
            "source": table_source,
            "check": None,
            "gaps": list(missing_conditions),
        }
    else:
        measured = pcbreview.screen_safety_gap(
            src["title"] or "", src["uuid"] or "", board, gap_table
        )
        check = measured["checks"][0]
        screen = {
            "status": check["status"],
            "minimumMm": table_minimum,
            "source": table_source,
            "check": check,
            "gaps": list(check["reasons"]),
        }

    partial: list[str] = []
    if same_result is None:
        partial.append("no measurable same-layer pair")
    elif same is None:
        partial.append(same_reason or "same-layer coordinates not locatable")
    if projection is None:
        partial.append(f"projection: {projection_reason or 'no measurable pair'}")
    for field in ("malformed_records", "consistency_unresolved"):
        count = getattr(board.stats, field)
        if count:
            partial.append(f"archive {field}: {count}")
    if conditions is not None and missing_conditions:
        partial.append("missing conditions: " + ", ".join(missing_conditions))
    for net in (net_a, net_b):
        if conditions is not None and net not in rails:
            partial.append(f"missing rail voltage: {net}")
    if screen["status"] in ("pending", "unknown"):
        partial.append(f"safety-gap screen {screen['status']}")

    if conditions is None:
        ipc = {"status": "not_requested", "findings": []}
    else:
        ipc = _ipc(board, net_a, net_b, rails, src)
        # 068Q2d: an INFO row (an unpriced rail, a 0 V rail, a difference above
        # the rule's band) is evidence the caller asked for and did not get, so
        # it is a top-level gap and the answer is partial — never a silent
        # "measured" on top of an INFO.
        if ipc["status"] in ("INFO", "unknown"):
            partial.append(f"ipc {ipc['status']}")

    gaps = list(dict.fromkeys(gaps + partial))

    return {
        "schema": SCHEMA,
        "source": src,
        "nets": [net_a, net_b],
        "state": "measured" if not partial else "partial",
        "same": same,
        "projection": projection,
        "measurements": {
            "same": asdict(same_result) if same_result is not None else None,
            "projection": asdict(projection_result) if projection_result is not None else None,
        },
        "conditions": {"conditions": facts, "rails": rails} if conditions is not None else None,
        "missing_conditions": missing_conditions,
        "ipc": ipc,
        "screen": screen,
        "gaps": gaps,
        "limitations": list(_LIMITATIONS),
    }


__all__ = ["SCHEMA", "CONDITION_KEYS", "analyze_net_clearance"]
