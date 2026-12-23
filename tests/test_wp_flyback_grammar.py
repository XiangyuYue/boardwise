# Synthetic, self-contained regression tests for two flyback grammar-page blockers.
import dataclasses
from types import SimpleNamespace

from boardwise.engines import drawcompiler as dc


def _rel_ctx(monkeypatch, origins, relations):
    part_nets = {pid: {'1': 'NET_S'} for pid in origins}
    circuit = SimpleNamespace(
        nets=[SimpleNamespace(id='NET_S', members=tuple(f'{p}.1' for p in origins))],
        net=lambda _net_id: None,
    )
    ctx = SimpleNamespace(
        circuit=circuit,
        binding=SimpleNamespace(constraints=tuple(relations)),
        budget=SimpleNamespace(grid=5.0, near_limit=120.0),
        progress=(0.0, -1.0),
        net_members={'NET_S': len(origins)},
        lateral=lambda: (1.0, 0.0),
        locked=lambda _pid: None,
        profile=lambda _pid: SimpleNamespace(pins=()),
    )
    monkeypatch.setattr(dc, '_part_box', lambda _p, _pose, o: (o[0]-2.0, o[1]-2.0, o[0]+2.0, o[1]+2.0))
    monkeypatch.setattr(dc, '_part_nets', lambda _cs, pid: part_nets.get(pid, {}))
    monkeypatch.setattr(dc, '_circuit_net_class', lambda _cs, _n: 'signal')
    monkeypatch.setattr(dc, '_pair_bands', lambda _ctx: False)
    monkeypatch.setattr(dc, '_branch_parts', lambda _binding: frozenset())
    monkeypatch.setattr(dc, '_pin_point', lambda _ctx, pid, _t, _poses, ori: ori.get(pid))
    monkeypatch.setattr(dc, '_pin_direction', lambda _ctx, _pid, _t, _poses: (1.0, 0.0))
    monkeypatch.setattr(dc, '_pin_escape', lambda _prof, _t, _pose: (1.0, 0.0))
    return ctx


def _placement(origins):
    poses = {pid: dc.SymbolPose(0, False) for pid in origins}
    kw = {}
    for f in dataclasses.fields(dc._Placement):
        if f.name == 'origins':
            kw[f.name] = dict(origins)
        elif f.name == 'poses':
            kw[f.name] = poses
        elif f.name == 'residue':
            kw[f.name] = (0.0, 0.0)
        elif f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING:
            continue
        else:
            kw[f.name] = None
    return dc._Placement(**kw)


def test_t_a_aligned_order_origins_repaired_and_one_ruler(monkeypatch):
    item = SimpleNamespace(kind='left-of', subject='X1', object='Y2', reason='synthetic')
    origins = {'X1': (100.0, 120.0), 'Y2': (100.0, 200.0)}
    ctx = _rel_ctx(monkeypatch, origins, [item])
    placed = _placement(origins)
    before = dc._relation_failures(ctx, placed)
    assert before, 'sanity: same-x origins do not keep left-of'
    ruler_pts = dc._points_for_relation(
        ctx.circuit, item,
        origin_of=lambda pid: origins.get(pid),
        pin_of=lambda pid, tok: dc._pin_point(ctx, pid, tok, placed.poses, origins),
        net_members=ctx.net_members,
    )
    assert tuple(origins.values()) == ruler_pts
    repair = getattr(dc, '_repair_relation_origins', None)
    assert repair is not None, '_repair_relation_origins is missing (alignment gap unrepaired)'
    fixed = repair(ctx, origins, placed.poses)
    assert dc._relation_failures(ctx, _placement(fixed)) == []
    assert (fixed['X1'][0] - origins['X1'][0]) % 5.0 == 0.0
    assert (fixed['X1'][1] - origins['X1'][1]) % 5.0 == 0.0


def test_t_a_negative_control_wrong_side_still_refused(monkeypatch):
    item = SimpleNamespace(kind='left-of', subject='X1', object='Y2', reason='synthetic')
    origins = {'X1': (200.0, 100.0), 'Y2': (100.0, 100.0)}
    ctx = _rel_ctx(monkeypatch, origins, [item])
    fails = dc._relation_failures(ctx, _placement(origins))
    assert fails, 'left-of must fail when subject is 100 units to the right'
    assert 'left-of(X1, Y2)' in fails[0].detail


def _flag_env(monkeypatch, escape=(0.0, 1.0)):
    monkeypatch.setattr(dc, '_native_text_placement', lambda _ctx: False)
    monkeypatch.setattr(dc, 'local_label_nets', lambda _p: set())
    monkeypatch.setattr(dc, '_flag_ghosts', lambda _router: set())
    monkeypatch.setattr(dc, '_foreign_pin_lead_walls', lambda *a, **k: ())
    monkeypatch.setattr(dc, '_foreign_part_bodies', lambda *a, **k: ())
    monkeypatch.setattr(dc, '_flag_wire_ruler', lambda *a, **k: (lambda _a, _r: True))
    monkeypatch.setattr(dc, '_vertex_clear', lambda _r, _p: True)
    monkeypatch.setattr(dc, '_lead_crossing', lambda _r, _lead: None)
    monkeypatch.setattr(dc, '_lead_too_close', lambda *a, **k: None)
    monkeypatch.setattr(dc, '_axis_lateral_needed', lambda *a, **k: False)
    monkeypatch.setattr(dc, '_service_channels', lambda _ctx: False)
    monkeypatch.setattr(dc, '_lead_body_too_close', lambda *a, **k: None)
    monkeypatch.setattr(dc, '_pin_direction', lambda *a, **k: escape)
    monkeypatch.setattr(dc, '_flag_lead_boxes', lambda _r, b: tuple(b or ()))
    monkeypatch.setattr(dc, 'flag_glyph_kind', lambda _p: 'gnd')
    monkeypatch.setattr(dc, '_flag_rotation', lambda _dir, _fam: 0.0)
    def _box(_p, _rot, anchor, _n, margin=5.0):
        m = margin or 0.0
        return (anchor[0] - 2.0 - m, anchor[1] - 2.0 - m, anchor[0] + 2.0 + m, anchor[1] + 2.0 + m)
    monkeypatch.setattr(dc, '_flag_box', _box)
    router = SimpleNamespace(
        edges=(), own_edges=(), flag_walls=(), boxes=[], grid=5.0,
        reserve_strict=False, reserved={}, reserved_exempt=None,
    )
    ctx = SimpleNamespace(budget=SimpleNamespace(page_box=None, grid=5.0, flag_lead_limit=60.0), presentation=SimpleNamespace())
    placed = SimpleNamespace(poses={}, origins={}, return_shunt='')
    return ctx, placed, SimpleNamespace(), router


def test_t_b_lead_exits_box_containing_start(monkeypatch):
    ctx, placed, profile, router = _flag_env(monkeypatch, escape=(0.0, 1.0))
    point = (100.0, 100.0)
    start_box = (90.0, 90.0, 112.0, 100.5)
    # Down/left/right walls do not contain point; only the start box blocks escape up.
    other_walls = [(60.0, 60.0, 140.0, 95.0), (50.0, 60.0, 95.0, 140.0), (105.0, 60.0, 140.0, 140.0)]
    anchor, lead, _hang, _cross = dc._flag_pin_lead(
        ctx, placed, 'NET_A', profile, 'X1.2', point, router, set(), [], [start_box] + other_walls,
    )
    assert lead is not None, 'flag lead must leave a pad that sits inside a start box'
    assert lead[0] == point
    assert dc._lead_starts_along_escape(point, lead, (0.0, 1.0))


def test_t_b_negative_control_walled_pad_still_refused(monkeypatch):
    ctx, placed, profile, router = _flag_env(monkeypatch, escape=(0.0, 1.0))
    point = (100.0, 100.0)
    walls = [
        (60.0, 60.0, 98.0, 140.0),
        (102.0, 60.0, 140.0, 140.0),
        (60.0, 102.0, 140.0, 140.0),
        (60.0, 60.0, 140.0, 98.0),
    ]
    _anchor, lead, _hang, _cross = dc._flag_pin_lead(
        ctx, placed, 'NET_A', profile, 'X1.2', point, router, set(), [], walls,
    )
    assert lead is None, 'a pad walled in by four hard boxes must not draw a lead through them'