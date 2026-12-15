"""Read-only DC estimate for a declared source, load and unloaded sense tap.

Keep all three net-path answers. A shortest witness alone cannot establish a
series circuit. Validate its original centreline geometry, reconcile the full
inventory of both nets and check for unintended copper contacts before using
any witness in the estimate. Inputs and outputs use mils except where named.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from .geometry import BoardGeometry, Point, TrackSegment, index_by_net
from .measure import _net_shape_records, _pad_key, _touching
from .netpath import (
    CONNECTED, NetPathResult, _pad_finite, _pad_supported, _source_payload,
    _track_usable, find_net_path,
)
from .pcbreturn import _physical_layers

__all__ = ["RHO_20", "SCHEMA", "analyze_power_loop", "direct_power_loop", "series_power_loop"]
SCHEMA = "boardwise.pcbPowerLoop/1"
RHO_20 = 1.724e-8  # ohm metres
_ROLES = ("supply", "sense", "return")
_NUMERIC = ("sense_current_a", "current_a", "copper_um")
_ASSUMPTIONS = (
    "按声明的电源和负载端点假定板外串联闭合，未验证板外连接或实际电流分配。",
    "供电和回流各沿单层直线走线串联。采样支路声明为 0 A，共用干路只计一次。",
    "按 20 °C 铜电阻率 1.724e-8 Ω·m、均匀铜厚、走线中心长度估算。",
    "未计焊盘扩散、接触电阻、过孔、铺铜、器件、板外路径、温升与制造公差。结果不能证明载流安全。",
)


def _conditions(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("conditions must be a JSON object")
    extra = set(raw).difference(_ROLES, _NUMERIC)
    if extra:
        raise ValueError(f"unknown conditions fields {sorted(map(str, extra))}")
    result = {}
    for role in _ROLES:
        if role not in raw:
            continue
        pair = raw[role]
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(v, str) and v.strip() for v in pair)):
            raise ValueError(f"{role} requires two non-empty endpoint strings")
        result[role] = list(pair)
    for name in _NUMERIC:
        if name not in raw:
            continue
        value = raw[name]
        try:
            valid = (type(value) in (int, float) and math.isfinite(value)
                     and (value >= 0 if name == 'sense_current_a' else value > 0))
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError(f"invalid {name}, expected a finite number in range")
        result[name] = value
    return result


@dataclass(frozen=True)
class _Leg:
    net: str
    terminals: tuple[str, str]
    tracks: tuple[TrackSegment, ...]
    points: tuple[Point, ...]


def _leg(board: BoardGeometry, path: NetPathResult, layers: set[int]) -> _Leg | None:
    """Orient original track records along one proven pad-to-pad walk."""
    rows = path.path
    if (path.verdict != CONNECTED or path.unknown or path.errors or len(rows) < 3
            or path.coverage['graph']['excluded']
            or any(i['code'] != 'non_copper_records_unconsumed' for i in path.ignored)
            or rows[0]['kind'] != 'pad' or rows[-1]['kind'] != 'pad'
            or any(row['kind'] != 'track' for row in rows[1:-1])):
        return None
    net = path.coverage['net']
    ends = (rows[0]['id'], rows[-1]['id'])
    pads = [p for p in board.pads if p.net == net and _pad_key(p) in ends]
    if len(pads) != 2 or {_pad_key(p) for p in pads} != set(ends) or ends[0] == ends[1]:
        return None
    if _pad_key(pads[0]) != ends[0]:
        pads.reverse()
    layer = rows[1]['layers'][0]
    if layer not in layers or any(
        p.effective_layer_ids != [layer] or p.hole_type or p.hole_diameter is not None
        or p.hole_width is not None or p.hole_height is not None
        or p.width <= 0 or p.height <= 0 or not p.component or not p.pin_number
        for p in pads
    ):
        return None
    by_id = {t.id: t for t in board.tracks if t.net == net}
    points = [pads[0].center]
    tracks = []
    for row in rows[1:-1]:
        track = by_id.get(row['id'])
        if (not track or not track.id or track.layer_id != layer or not track.straight
                or not _track_usable(track) or not 0 < track.length < math.inf):
            return None
        if points[-1] == track.start:
            points.append(track.end)
        elif points[-1] == track.end:
            points.append(track.start)
        else:
            return None
        tracks.append(track)
    if points[-1] != pads[1].center or len(set(points)) != len(points):
        return None
    return _Leg(net, ends, tuple(tracks), tuple(points))


def _branch(supply: _Leg, sense: _Leg) -> tuple[TrackSegment, ...]:
    """Leave the common prefix under load. Require an interior fork and no rejoin."""
    if supply.net != sense.net or supply.terminals[0] != sense.terminals[0]:
        return ()
    shared = 0
    for left, right in zip(supply.tracks, sense.tracks):
        if left.id != right.id:
            break
        shared += 1
    if (not 0 < shared < min(len(supply.tracks), len(sense.tracks))
            or set(supply.points).intersection(sense.points[shared + 1:])):
        return ()
    return sense.tracks[shared:]


def _geometry_gap(board: BoardGeometry, supply: _Leg, sense: _Leg | None, back: _Leg,
                  extra: tuple[_Leg, ...] = ()) -> str | None:
    """Match every physical contact on the selected nets to a centreline joint."""
    if supply.net == back.net:
        return 'return'
    if (board.arcs or board.vias or board.pours or board.stats.malformed_records
            or board.stats.conflicting_library_documents or board.stats.unknown_types
            or any(not p.net or not _pad_finite(p) or not _pad_supported(p) for p in board.pads)
            or any(not t.net or not t.straight or not _track_usable(t) for t in board.tracks)):
        return 'unsupported_copper'
    if len({t.id for t in board.tracks}) != len(board.tracks):
        return 'duplicate_track'
    if board.nets != index_by_net(board.pads,board.tracks):
        return 'stale_net_index'
    selected = {supply.net, back.net, *(leg.net for leg in extra)}
    if len(selected) != 2+len(extra):
        return 'repeated_series_net'
    contacts = []
    forward = (supply, sense) if sense else (supply,)
    groups = [(supply.net, forward, 'supply'), (back.net, (back,), 'return')]
    groups.extend((leg.net,(leg,),'supply') for leg in extra)
    for net, legs, role in groups:
        ids = {t.id for leg in legs for t in leg.tracks}
        ends = {key for leg in legs for key in leg.terminals}
        pads = [p for p in board.pads if p.net == net]
        tracks = [t for t in board.tracks if t.net == net]
        if (len(pads) != len(ends) or {_pad_key(p) for p in pads} != ends
                or {t.id for t in tracks} != ids or not ends.isdisjoint(ids)):
            return role
        nodes = {_pad_key(p): {p.center} for p in pads}
        nodes.update({t.id: {t.start, t.end} for t in tracks})
        records = _net_shape_records(board, board.net(net), with_area=False)
        if len(records) != len(nodes) or {i for i, _, _ in records} != nodes.keys():
            return role
        contacts.extend((net, nodes[i], shape) for i, shape, _ in records)
    for (net, a, left), (other, b, right) in combinations(contacts, 2):
        joint = a & b
        if _touching(left, right) != (net == other and bool(joint)):
            return 'unexpected_contact' if net == other else 'cross_net_contact'
        # Even a declared joint cannot justify tracing back over the same copper.
        if net == other and len(a) == len(b) == 2 and joint:
            if len(joint) != 1:
                return 'overlapping_segments'
            p, = joint
            x, = a - joint
            y, = b - joint
            u, v = (x.x - p.x, x.y - p.y), (y.x - p.x, y.y - p.y)
            if u[0] * v[1] == u[1] * v[0] and u[0] * v[0] + u[1] * v[1] > 0:
                return 'overlapping_segments'
    for net in sorted(set(board.net_names()) - selected):
        for _, shape, _ in _net_shape_records(board, board.net(net), with_area=False):
            if any(_touching(shape, own) for _, _, own in contacts):
                return 'cross_net_contact'
    return None


def _summary(*groups: tuple[str, tuple[TrackSegment, ...]]) -> dict[str, Any]:
    segments = [dict(id=t.id, role=role, net=t.net, layers=[t.layer_id],
                     start=[t.start.x, t.start.y], end=[t.end.x, t.end.y],
                     width_mil=t.width, length_mil=t.length)
                for role, tracks in groups for t in tracks]
    width = min(s['width_mil'] for s in segments)
    return dict(width_mil=width, segments=segments,
                narrowest=[s['id'] for s in segments if s['width_mil'] == width],
                length_mil=math.fsum(s['length_mil'] for s in segments))


def _dc(loop: dict | None, conditions: dict) -> dict[str, float | None]:
    dc = dict(resistance_mohm=None, drop_mv=None, loss_mw=None)
    if loop is None or 'copper_um' not in conditions:
        return dc
    try:
        squares = math.fsum(s['length_mil'] / s['width_mil'] for s in loop['segments'])
        resistance = RHO_20 * 1e9 * squares / conditions['copper_um']
        dc['resistance_mohm'] = resistance
        if 'current_a' in conditions:
            current = conditions['current_a']
            dc['drop_mv'] = current * resistance
            dc['loss_mw'] = current * dc['drop_mv']
    except OverflowError as exc:
        raise ValueError('DC estimate outside numeric range') from exc
    if any(not 0 < v < math.inf for v in dc.values() if v is not None):
        raise ValueError('DC estimate outside numeric range')
    return dc


def direct_power_loop(board: BoardGeometry, supply: NetPathResult, back: NetPathResult,
                      copper_um: float | None) -> dict:
    """Require a complete independent two-terminal inventory on each rail."""
    return series_power_loop(board,[supply],back,copper_um)


def series_power_loop(board: BoardGeometry, feeds: list[NetPathResult], back: NetPathResult,
                      copper_um: float | None) -> dict:
    """Reconcile an ordered series chain already proven on the schematic."""
    layers = set(_physical_layers(board))
    legs = [_leg(board,path,layers) for path in feeds]
    b = _leg(board,back,layers)
    gap = 'unproven_series_path'
    if legs and all(legs) and b:
        gap = _geometry_gap(board,legs[0],None,b,tuple(legs[1:]))
    loop = None if gap else _summary(*(('supply',leg.tracks) for leg in legs),('return',b.tracks))
    conditions = _conditions({'copper_um': copper_um} if copper_um is not None else {})
    result = {'loop': loop, 'resistance_mohm': _dc(loop, conditions)['resistance_mohm'],
              'gaps': [gap] if gap else [] if conditions else ['copper_thickness']}
    if len(legs)>1 and loop and conditions:
        result['by_net_mohm'] = {leg.net:_dc(_summary(('leg',leg.tracks)),conditions)['resistance_mohm']
                                 for leg in [*legs,b]}
    return result


def analyze_power_loop(board: BoardGeometry, conditions: dict[str, Any], *,
                       source: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the original queries and, where justified, the isolated DC loop.

    Missing conditions disclose gaps. An invalid declaration raises ValueError.
    A missing current still permits a resistance estimate from known copper.
    """
    declared = _conditions(conditions)
    paths = {}
    legs = {}
    gaps = []
    layers = set(_physical_layers(board))
    if not layers:
        gaps.append('unconfirmed_stackup')
    for role in _ROLES:
        paths[role] = None
        if role in declared:
            result = find_net_path(board, *declared[role], source=source)
            paths[role] = result.as_dict()
            leg = _leg(board, result, layers)
            if leg:
                legs[role] = leg
        if role not in legs:
            gaps.append(role)
    if declared.get('sense_current_a') != 0:
        gaps.append('sense_current_a')
    loop = branch = None
    if not gaps:
        supply, sense, back = (legs[role] for role in _ROLES)
        tail = _branch(supply, sense)
        problem = _geometry_gap(board, supply, sense, back)
        if problem:
            gaps.append(problem)
        if not tail:
            gaps.append('sense')
        if not gaps:
            loop = _summary(('supply', supply.tracks), ('return', back.tracks))
            branch = _summary(('sense', tail))
    gaps.extend(key for key in ('current_a', 'copper_um') if key not in declared)
    return dict(schema=SCHEMA, source=_source_payload(board, source), conditions=declared,
                state='partial' if gaps else 'estimated', gaps=gaps, paths=paths,
                loop=loop, branch=branch, dc=_dc(loop, declared), assumptions=list(_ASSUMPTIONS))
