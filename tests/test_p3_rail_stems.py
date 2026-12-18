"""G3b: real native PINs leave their toes on their own outward axis.

This is a self-contained, synthetic mixed-island page.  Its only geometry is the
SymbolProfile below: one core with two supply pins and three ground pins, one
two-pin decoupler and pin-bearing native flags.  Every pin records its angle and
length.  The expected first-leg direction is recomputed from that source PIN
record and the final part pose; no coordinate, stem length or net flag anchor
from a compiler run is pasted into the expectation.
"""

from __future__ import annotations

from functools import lru_cache
from math import hypot

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.geometry import transform_point
from boardwise.core.layoutplan import LayoutJunction, LayoutSegment
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import drawcompiler as dc, pagecompiler as pc

Point = tuple[float, float]
EPS = 1e-6
TARGET_CLASSES = ("gnd", "power")
TARGET_NETS = ("VDD", "GND")
_DIRECTIONS = {"left": (-1.0, 0.0), "right": (1.0, 0.0),
               "up": (0.0, 1.0), "down": (0.0, -1.0)}


def _profile_book() -> dict[str, SymbolProfile]:
    def pin(number: str, name: str, tip: Point, direction: str) -> SymbolPin:
        return SymbolPin(number=number, name=name, tip=tip, direction=direction,
                         direction_source="pin-record", length=10.0,
                         pin_type="power")

    return {
        "U": SymbolProfile(symbol_ref="U", body=(-30.0, -30.0, 30.0, 30.0), pins=[
            pin("1", "VDD", (-40.0, 20.0), "left"),
            pin("2", "VDD", (-40.0, 0.0), "left"),
            pin("3", "GND", (-40.0, -20.0), "left"),
            pin("4", "GND", (40.0, -20.0), "right"),
            pin("5", "GND", (40.0, 0.0), "right"),
        ]),
        "C": SymbolProfile(symbol_ref="C", body=(-10.0, -5.0, 10.0, 5.0), pins=[
            pin("1", "VDD", (0.0, 15.0), "up"),
            pin("2", "GND", (0.0, -15.0), "down"),
        ]),
        "PWR-GND": SymbolProfile(
            symbol_ref="PWR-GND", title="Ground-GND", body=(-10.0, -19.0, 10.0, -10.0),
            pins=[SymbolPin(number="1", tip=(0.0, 0.0), direction="up",
                            direction_source="pin-record", length=10.0)],
        ),
        "PWR-VDD": SymbolProfile(
            symbol_ref="PWR-VDD", title="Power-VDD", body=(-5.0, 0.0, 5.0, 10.0),
            pins=[SymbolPin(number="1", tip=(0.0, 0.0), direction="down",
                            direction_source="pin-record", length=10.0)],
        ),
    }


def _inputs():
    circuit = CircuitSpec.from_dict({
        "parts": [
            {"id": "U1", "symbolRef": "U", "value": "U", "provenance": "verified_recipe"},
            {"id": "C1", "symbolRef": "C", "value": "1u", "provenance": "verified_recipe"},
        ],
        "nets": [
            {"id": "VDD", "class": "power",
             "members": ["U1.1", "U1.2", "C1.1"], "provenance": "verified_recipe"},
            {"id": "GND", "class": "gnd",
             "members": ["U1.3", "U1.4", "U1.5", "C1.2"],
             "provenance": "verified_recipe"},
        ],
    })
    spec = PresentationSpec.from_dict({
        "grammarRef": "mixed-island", "textPlacement": "native-attr",
        "modules": [
            {"id": "core", "parts": ["U1"], "role": "host island", "core": "U1"},
            {"id": "dc", "parts": ["C1"], "role": "decoupling"},
        ],
        "moduleOrder": ["core", "dc"],
        "flow": [{"from": "core", "to": "dc"}],
    })
    return circuit, spec, _profile_book()


@lru_cache(maxsize=1)  # The four page checks only read the same answer.
def _compiled():
    circuit, spec, book = _inputs()
    page = pc.compile_page(
        circuit, spec, book, pc.PageCompileBudget(page_box=(0.0, 0.0, 1200.0, 800.0)),
    )
    assert page.ok, page.render_failures()
    best = page.best()
    assert best is not None, page.render_failures()
    return circuit, book, page, best.plan


def _close(first: Point, second: Point) -> bool:
    return abs(first[0] - second[0]) <= EPS and abs(first[1] - second[1]) <= EPS


def _unit(dx: float, dy: float) -> tuple[float, float]:
    length = hypot(dx, dy)
    return (dx / length, dy / length) if length > EPS else (0.0, 0.0)


def _strictly_inside(point: Point, first: Point, second: Point) -> bool:
    dx, dy = second[0] - first[0], second[1] - first[1]
    length = hypot(dx, dy)
    if length <= EPS:
        return False
    px, py = point[0] - first[0], point[1] - first[1]
    if abs(dx * py - dy * px) > EPS * max(1.0, length):
        return False
    t = (px * dx + py * dy) / (length * length)
    return EPS < t < 1.0 - EPS


def _on_segment(point: Point, first: Point, second: Point) -> bool:
    return _close(point, first) or _close(point, second) or _strictly_inside(
        point, first, second)


def _pin_for(profile: SymbolProfile, token: str) -> SymbolPin:
    for pin in profile.pins:
        if pin.number == token or pin.name == token:
            return pin
    raise AssertionError(f"source profile {profile.symbol_ref!r} has no pin {token!r}")


def _power_pin_expectations(circuit, plan, book):
    """(member, net, final tip, final outward axis) from PIN source + pose."""
    places = {part.part_id: part for part in plan.parts}
    expectations = []
    for net in circuit.nets:
        if net.cls not in TARGET_CLASSES:
            continue
        for member in net.members:
            part_id, dot, token = member.partition(".")
            assert dot and part_id in places, (member, sorted(places))
            part = places[part_id]
            profile = book[part.symbol_ref]
            pin = _pin_for(profile, token)
            assert pin.direction_source == "pin-record", (member, pin.direction_source)
            assert pin.length is not None and pin.length > 0.0, (member, pin.length)
            assert pin.direction in _DIRECTIONS, (member, pin.direction)
            pose = dict(rotation=part.rotation, mirror=part.mirror,
                        ox=part.x, oy=part.y)
            tip = transform_point(pin.tip[0], pin.tip[1], **pose)
            dx, dy = _DIRECTIONS[pin.direction]
            moved = transform_point(pin.tip[0] + dx, pin.tip[1] + dy, **pose)
            axis = _unit(moved[0] - tip[0], moved[1] - tip[1])
            assert axis != (0.0, 0.0), (member, pin.direction, pose)
            expectations.append((member, net.id, tip, axis))
    return expectations


def _anchor_defects(circuit, plan, book) -> list[str]:
    """Every real power pin and every flag anchor must sit on its own net."""
    segments = plan.segments
    defects = []
    for member, net, tip, _axis in _power_pin_expectations(circuit, plan, book):
        touching = any(
            seg.net == net
            and any(_on_segment(tip, first, second)
                    for first, second in zip(seg.points, seg.points[1:]))
            for seg in segments
        )
        if not touching:
            defects.append(f"disconnected: pin {member} net={net} tip={tip}")
    for flag in plan.power_symbols:
        anchor = (flag.x, flag.y)
        touching = any(
            seg.net == flag.net
            and any(_on_segment(anchor, first, second)
                    for first, second in zip(seg.points, seg.points[1:]))
            for seg in segments
        )
        if not touching:
            defects.append(
                f"disconnected: flag {flag.net} anchor={anchor} symbol={flag.symbol_ref}")
    return defects


def _axis_stem_defects(expectations, segments) -> list[str]:
    """No rail pin may be touched only inside a run or leave on another axis."""
    defects = []
    for member, net, tip, axis in expectations:
        same_net = [seg for seg in segments if seg.net == net]
        touching = any(
            _on_segment(tip, first, second)
            for seg in same_net for first, second in zip(seg.points, seg.points[1:])
        )
        if not touching:
            defects.append(f"disconnected: pin {member} net={net} tip={tip}")
            continue
        legs = []
        for seg in same_net:
            for first, second in zip(seg.points, seg.points[1:]):
                if _strictly_inside(tip, first, second):
                    defects.append(f"axis: {member} net={net} another run crosses its toe")
                if _close(tip, first):
                    legs.append((second[0] - tip[0], second[1] - tip[1]))
                if _close(tip, second):
                    legs.append((first[0] - tip[0], first[1] - tip[1]))
        if not legs:
            defects.append(
                f"axis: {member} net={net} tip={tip} touches only the interior of "
                f"a run; there is no visible first leg along outward {axis}")
            continue
        trouble = []
        for dx, dy in legs:
            ux, uy = _unit(dx, dy)
            cross = axis[0] * uy - axis[1] * ux
            along = axis[0] * ux + axis[1] * uy
            if ux == 0.0 and uy == 0.0:
                trouble.append("zero-length leg")
            elif abs(cross) > 1e-6:
                trouble.append(f"turned at the toe to {(dx, dy)}")
            elif along < -1.0 + 1e-6:
                trouble.append(f"folded back to {(dx, dy)}")
        if trouble:
            defects.append(
                f"axis: {member} net={net} tip={tip} outward={axis}; "
                + "; ".join(trouble))
    return defects


def _collinear_overlap_defects(segments, nets=TARGET_NETS) -> list[str]:
    """Same-net legs sharing positive collinear length are one forbidden run."""
    legs = []
    for seg in segments:
        if seg.net not in nets:
            continue
        for index, (first, second) in enumerate(zip(seg.points, seg.points[1:])):
            dx, dy = second[0] - first[0], second[1] - first[1]
            if hypot(dx, dy) > EPS:
                legs.append((seg.net, first, second, dx, dy, index))
    defects = []
    for index, (net, first, second, dx, dy, _leg) in enumerate(legs):
        length = hypot(dx, dy)
        for other_net, third, fourth, _ex, _ey, _other_leg in legs[index + 1:]:
            if other_net != net:
                continue
            if (abs(dx * (third[1] - first[1]) - dy * (third[0] - first[0]))
                    > EPS * max(1.0, length)
                    or abs(dx * (fourth[1] - first[1]) - dy * (fourth[0] - first[0]))
                    > EPS * max(1.0, length)):
                continue
            t1 = ((third[0] - first[0]) * dx + (third[1] - first[1]) * dy) / (length * length)
            t2 = ((fourth[0] - first[0]) * dx + (fourth[1] - first[1]) * dy) / (length * length)
            overlap = (min(1.0, max(t1, t2)) - max(0.0, min(t1, t2))) * length
            if overlap > EPS:
                defects.append(
                    f"overlap: {net} {first}->{second} shares {overlap:.6g} units "
                    f"with {third}->{fourth}")
    return defects


def _tee_points(segments, nets=TARGET_NETS) -> set[tuple[str, Point]]:
    """Points where a rail leg branches: 3+ directions or an end inside another."""
    points: set[tuple[str, Point]] = set()
    for seg in segments:
        if seg.net in nets:
            for point in seg.points:
                points.add((seg.net, (round(point[0], 6), round(point[1], 6))))
    tees = set()
    for net, point in points:
        directions = set()
        interior_end = False
        for seg in segments:
            if seg.net != net:
                continue
            for first, second in zip(seg.points, seg.points[1:]):
                if _close(point, first):
                    directions.add(_unit(second[0] - first[0], second[1] - first[1]))
                elif _close(point, second):
                    directions.add(_unit(first[0] - second[0], first[1] - second[1]))
                elif _strictly_inside(point, first, second):
                    directions.add(_unit(second[0] - first[0], second[1] - first[1]))
                    directions.add(_unit(first[0] - second[0], first[1] - second[1]))
                    interior_end = True
        directions.discard((0.0, 0.0))
        if interior_end or len(directions) >= 3:
            tees.add((net, point))
    return tees


def _missing_tee_dots(segments, junctions, nets=TARGET_NETS) -> list[str]:
    defects = []
    for net, point in sorted(_tee_points(segments, nets)):
        if not any(junction.net == net and _close((junction.x, junction.y), point)
                   for junction in junctions):
            defects.append(f"missing-dot: {net} tee at {point}")
    return defects


def test_native_attr_mixed_island_candidate_has_real_pinned_rail_anchors():
    circuit, book, page, plan = _compiled()
    assert page.modules and all(module.ok for module in page.modules.values())
    flags = [flag for flag in plan.power_symbols if flag.net in TARGET_NETS]
    assert {flag.net for flag in flags} == set(TARGET_NETS), (
        [(flag.net, flag.symbol_ref) for flag in plan.power_symbols])
    for flag in flags:
        profile = book[flag.symbol_ref]
        assert profile.pins and all(
            pin.direction_source == "pin-record" and pin.length is not None
            and pin.length > 0.0 for pin in profile.pins), flag.symbol_ref
    defects = _anchor_defects(circuit, plan, book)
    assert defects == [], "\n".join(defects)


def test_each_real_rail_pin_starts_on_its_own_outward_axis():
    circuit, book, _page, plan = _compiled()
    expectations = _power_pin_expectations(circuit, plan, book)
    defects = _axis_stem_defects(expectations, plan.segments)
    assert defects == [], "native rail first legs are off their PIN outward axis:\n" + (
        "\n".join(defects))


def test_rail_wires_do_not_overlap_collinearly_for_positive_length():
    _circuit, _book_value, _page, plan = _compiled()
    defects = _collinear_overlap_defects(plan.segments)
    assert defects == [], "rail conductors reuse one collinear interval:\n" + "\n".join(defects)


def test_every_tee_on_a_rail_has_an_explicit_dot():
    _circuit, _book_value, _page, plan = _compiled()
    assert _tee_points(plan.segments)
    defects = _missing_tee_dots(plan.segments, plan.junctions)
    assert defects == [], "\n".join(defects)


def test_mixed_axes_trunk_cannot_double_back_over_a_capacitor_toe():
    # One island: a horizontal host pin and a vertical capacitor pin share a
    # supply. A legal-looking L between stem ends can retrace the capacitor leg.
    from dataclasses import replace

    book = _profile_book()
    u, cap = book['U'].pins, book['C'].pins
    book['U'] = SymbolProfile(symbol_ref='U', body=(-25., -20., 25., 20.), pins=[
        replace(u[0], tip=(-35., 15.)), replace(u[1], tip=(35., 15.), direction='right'),
        replace(u[2], tip=(-35., -15.)),
    ])
    book['C'] = replace(book['C'], pins=[
        replace(cap[0], tip=(-20., 0.), direction='left'),
        replace(cap[1], tip=(20., 0.), direction='right'),
    ])
    book['PWR-AUX'] = replace(book['PWR-VDD'], symbol_ref='PWR-AUX')
    ids = ['U1', 'C1', 'C2']
    circuit = CircuitSpec.from_dict(dict(
        parts=[dict(id=k, symbolRef=k[0], value='') for k in ids],
        nets=[{'id': name, 'class': cls, 'members': members} for name, cls, members in [
            ('VDD', 'power', ['U1.1', 'C1.2']), ('AUX', 'power', ['U1.2', 'C2.2']),
            ('GND', 'gnd', ['C1.1', 'U1.3', 'C2.1']),
        ]],
    ))
    spec = PresentationSpec.from_dict(dict(grammarRef='mixed-island', textPlacement='native-attr',
        modules=[dict(id='converter', parts=ids, core='U1')]))
    result = dc.compile(circuit, spec, book, dc.CompileBudget(page_box=(0, 0, 1170, 825)))
    assert result.ok and result.candidates, result.failures
    nets = {'VDD', 'AUX', 'GND'}
    for plan in result.candidates:
        assert {f.net for f in plan.power_symbols} == nets
        assert not _anchor_defects(circuit, plan, book)
        assert not _axis_stem_defects(_power_pin_expectations(circuit, plan, book), plan.segments)
        assert not _collinear_overlap_defects(plan.segments, nets)
        assert not _missing_tee_dots(plan.segments, plan.junctions, nets)


def test_only_a_connected_rail_prefix_is_shared_before_the_flag():
    lead = [(0., 0.), (0., 10.), (20., 10.)]
    edges = [((0., 10.), (0., 6.)), ((0., -5.), (0., 6.)),
             ((4., 10.), (0., 10.)), ((8., 10.), (15., 10.))]
    assert dc._rail_lead_tail(lead, edges) == [(4., 10.), (20., 10.)]
    assert dc._rail_lead_tail(lead, [((-1., 5.), (1., 5.))]) == lead
    assert dc._rail_lead_tail(lead, edges + [((20., 10.), (4., 10.))]) is None


def test_inverse_geometries_are_rejected_by_the_independent_checks():
    expectations = [("X.1", "GND", (0.0, 0.0), (1.0, 0.0))]
    trunk = [
        LayoutSegment("GND", [(0.0, 0.0), (20.0, 0.0)]),
        LayoutSegment("GND", [(10.0, -10.0), (10.0, 0.0)]),
    ]
    dot = [LayoutJunction("GND", 10.0, 0.0)]

    # Control: a straight outward first leg and a dotted T are clean.
    assert _axis_stem_defects(expectations, trunk) == []
    assert _collinear_overlap_defects(trunk) == []
    assert _missing_tee_dots(trunk, dot) == []

    # Withdraw the outward first leg: still connected, but it turns at the toe.
    withdrawn = [LayoutSegment("GND", [(0.0, 0.0), (0.0, 10.0), (20.0, 10.0)])]
    defects = _axis_stem_defects(expectations, withdrawn)
    assert defects and all(item.startswith("axis:") for item in defects), defects

    # Break the pin contact: the conductor stops short of the real tip.
    broken = [LayoutSegment("GND", [(5.0, 0.0), (20.0, 0.0)])]
    assert any(item.startswith("disconnected:") for item in
               _axis_stem_defects(expectations, broken))

    # Duplicate the first segment: positive collinear overlap is not a T.
    duplicated = [*trunk, LayoutSegment("GND", [(0.0, 0.0), (20.0, 0.0)])]
    defects = _collinear_overlap_defects(duplicated)
    assert defects and all(item.startswith("overlap:") for item in defects), defects

    # Omit the dot at a real T; the same geometry with the dot stays clean.
    defects = _missing_tee_dots(trunk, [])
    assert defects and all(item.startswith("missing-dot:") for item in defects), defects
