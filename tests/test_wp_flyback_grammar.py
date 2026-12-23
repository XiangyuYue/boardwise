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


