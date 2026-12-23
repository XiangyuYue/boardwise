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




def _flag_room_val(pl, req, pins, boxes, state):
    import inspect
    params = inspect.signature(pl._flag_room_term).parameters
    if len(params) >= 4:
        return pl._flag_room_term(req, pins, boxes, state).value
    return pl._flag_room_term(req, pins, boxes).value


def _flag_rung_fixture(intruder_origin, flag_seats=None, switch=True):
    import copy
    from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
    from boardwise.engines import placement as pl
    prof_p = SymbolProfile(
        symbol_ref='SYN-SEAT-P', body=(-2.0, -2.0, 2.0, 2.0),
        pins=[SymbolPin(number='1', name='p', tip=(0.0, 0.0), direction='down')],
    )
    prof_x = SymbolProfile(
        symbol_ref='SYN-SEAT-X', body=(-5.0, -5.0, 5.0, 5.0),
        pins=[SymbolPin(number='1', name='x', tip=(0.0, 25.0), direction='down')],
    )
    pose = SymbolPose(0, False)
    parts = tuple(
        pl.PlacementPart(pid, prof_p, (pose,)) for pid in ('P1', 'P2', 'P3')
    ) + (pl.PlacementPart('PX', prof_x, (pose,)),)
    if flag_seats is None:
        box = (-15.0, 0.0, 15.0, 40.0)
        flag_seats = tuple(
            pl.FlagReservation(part_id=pid, token='1', net_id='RAIL_N', box=box)
            for pid in ('P1', 'P2', 'P3')
        )
    request = pl.PlacementInput(
        parts=parts,
        nets=(
            pl.PlacementNet('RAIL_N', (('P1', '1'), ('P2', '1'), ('P3', '1')), cls='gnd'),
            pl.PlacementNet('OTHER_N', (('PX', '1'),), cls='signal'),
        ),
        flag_seats=tuple(flag_seats),
    )
    origins = {'P1': (0.0, 0.0), 'P2': (100.0, 0.0), 'P3': (200.0, 0.0), 'PX': tuple(intruder_origin)}
    poses = {pid: pose for pid in origins}
    state = pl._State(origins=origins, poses=poses)
    pins = pl._pins_of(request, state)
    boxes = pl._boxes_of(request, state)
    req_prot = copy.copy(request)
    object.__setattr__(req_prot, 'protect_all_flag_rungs', bool(switch))
    return pl, request, req_prot, state, pins, boxes


def test_t_c_all_flag_rungs_are_protected_not_only_head():
    # Three rungs on one rail net ('P1'/'P2'/'P3' at x=0/100/200); PX's body is put
    # inside rung 2 or rung 3 only. All-rung protection must price it > 0 while the
    # legacy head-only term prices 0.0, and clear space must price exactly 0.0.
    pl, req_def, req_prot, state, pins, boxes = _flag_rung_fixture((100.0, 20.0))
    term_r2 = _flag_room_val(pl, req_prot, pins, boxes, state)
    legacy_r2 = pl._flag_room_term(req_def, pins, boxes).value
    assert legacy_r2 == 0.0, ('sanity: rung 2 is not the head rung', legacy_r2)
    assert term_r2 > 0.0, ('rung 2 body intrusion unpriced', term_r2)
    _p, _rd, rp3, st3, pn3, bx3 = _flag_rung_fixture((200.0, 20.0))
    term_r3 = _flag_room_val(pl, rp3, pn3, bx3, st3)
    legacy_r3 = pl._flag_room_term(_rd, pn3, bx3).value
    assert legacy_r3 == 0.0, ('sanity: rung 3 is not the head rung', legacy_r3)
    assert term_r3 > 0.0, ('rung 3 body intrusion unpriced', term_r3)
    _p2, _rdo, rpo, sto, pno, bxo = _flag_rung_fixture((320.0, 200.0))
    term_clear = _flag_room_val(pl, rpo, pno, bxo, sto)
    assert term_clear == 0.0, ('clear corridor must cost 0', term_clear)


def test_t_c_negative_control_flag_protection_monotonic_and_non_vacuous(monkeypatch):
    pl, _rd1, rp1, st1, pn1, bx1 = _flag_rung_fixture((100.0, -8.0))
    shallow = _flag_room_val(pl, rp1, pn1, bx1, st1)
    _p, _rd2, rp2, st2, pn2, bx2 = _flag_rung_fixture((100.0, 20.0))
    deep = _flag_room_val(pl, rp2, pn2, bx2, st2)
    assert 0.0 < shallow < deep, ('protection non-vacuous / monotone', shallow, deep)
    # Foreign text row intruding into non-head rung 2 while PX part_box stays outside:
    _p, _rd3, rp3, st3, pn3, bx3 = _flag_rung_fixture((100.0, -50.0))
    assert bx3['PX'][3] <= 0.0, ('PX part_box must stay outside corridor', bx3['PX'])
    monkeypatch.setattr(
        pl, 'text_rows',
        lambda _req, pid, origin, pose=None: [
            ('value', 'v', (origin[0] - 8.0, origin[1] + 50.0, origin[0] + 8.0, origin[1] + 60.0))
        ] if pid == 'PX' else [],
    )
    if hasattr(pl, '_FLAG_REL_TEXT_CACHE'):
        pl._FLAG_REL_TEXT_CACHE.clear()
    text_val = _flag_room_val(pl, rp3, pn3, bx3, st3)
    assert text_val > 0.0, ('foreign text row in rung corridor unpriced', text_val)
    # No reservations -> zero cost under both switch settings:
    _p, rd_n, rp_n, st_n, pn_n, bx_n = _flag_rung_fixture((100.0, 20.0), flag_seats=(), switch=True)
    assert _flag_room_val(pl, rp_n, pn_n, bx_n, st_n) == 0.0
    assert _flag_room_val(pl, rd_n, pn_n, bx_n, st_n) == 0.0
    # Default (switch off) keeps historical head-only pricing:
    _p, rd_def, _rp_def, st_d, pn_d, bx_d = _flag_rung_fixture((0.0, 20.0), switch=False)
    assert pl._flag_room_term(rd_def, pn_d, bx_d).value > 0.0
    _p, rd_def2, _rp_def2, st_d2, pn_d2, bx_d2 = _flag_rung_fixture((100.0, 20.0), switch=False)
    assert pl._flag_room_term(rd_def2, pn_d2, bx_d2).value == 0.0

def _declared_seat_fixture(monkeypatch, cramped=False):
    import inspect
    from boardwise.core.presentationspec import PresentationSpec
    from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile, SymbolText
    from boardwise.engines import readability as rd

    def mk_text(kind, x, y):
        kw = {'kind': kind, 'x': float(x), 'y': float(y)}
        params = inspect.signature(SymbolText).parameters
        if 'rotation' in params:
            kw['rotation'] = 0
        if 'mirror' in params:
            kw['mirror'] = False
        return SymbolText(**kw)

    prof = SymbolProfile(
        symbol_ref='SYN-DECL-TXT', body=(-5.0, -4.0, 5.0, 4.0),
        pins=[
            SymbolPin(number='1', name='a', tip=(-10.0, 0.0), direction='left', length=5.0),
            SymbolPin(number='2', name='b', tip=(10.0, 0.0), direction='right', length=5.0),
        ],
        texts=(mk_text('reference', -8.0, 12.0), mk_text('value', -8.0, -22.0)),
    )
    far_prof = prof
    # Pick two origins whose part boxes are disjoint while declared rows overlap.
    a_ori = (200.0, 200.0)
    pose = SymbolPose(0, False)
    tmp_presentation = PresentationSpec.from_dict({'grammarRef': 'flyback'})
    values = {'A1': 'VAL-A', 'B2': 'VAL-B', 'C3': 'VAL-C'}
    base_ctx = SimpleNamespace(
        presentation=tmp_presentation,
        circuit=SimpleNamespace(part=lambda pid: SimpleNamespace(value=values[pid])),
        profile=lambda _pid: prof,
        automatic_pad_rows=frozenset(),
    )
    chosen_b = None
    for dx in range(12, 90, 5):
        for dy in range(-40, 45, 5):
            b_ori = (a_ori[0] + dx, a_ori[1] + dy)
            if dc._overlaps(dc._part_box(prof, pose, a_ori), dc._part_box(prof, pose, b_ori)):
                continue
            ra = dc._declared_rows(base_ctx, 'A1', prof, pose, a_ori)
            rb = dc._declared_rows(base_ctx, 'B2', prof, pose, b_ori)
            if any(dc._overlaps(x[2], y[2]) for x in ra for y in rb):
                chosen_b = b_ori
                break
        if chosen_b is not None:
            break
    assert chosen_b is not None, 'fixture premise: overlapping declared rows exist'
    origins = {'A1': a_ori, 'B2': chosen_b, 'C3': (600.0, 600.0)}
    poses = {pid: pose for pid in origins}
    placed = _placement(origins)
    placed.poses.update(poses)
    ctx = SimpleNamespace(
        presentation=tmp_presentation,
        circuit=SimpleNamespace(part=lambda pid: SimpleNamespace(value=values[pid])),
        profile=lambda _pid: prof,
        automatic_pad_rows=frozenset(),
    )
    monkeypatch.setattr(dc, '_panel_text_map', lambda _c, _p: ({}, None))
    monkeypatch.setattr(dc, '_input_chain_s20_parts', lambda _c: frozenset())
    monkeypatch.setattr(dc, '_paired_text_groups', lambda _c, _p: {})
    monkeypatch.setattr(dc, '_series_arm_text_groups', lambda _c, _p: {})
    walls = []
    occupied = []
    for pid in sorted(origins):
        occupied.append(dc._part_box(prof, poses[pid], origins[pid]))
        walls.extend(dc._text_walls(prof, poses[pid], origins[pid]))
    if cramped:
        bx = dc._part_box(prof, pose, a_ori)
        walls.extend([
            (bx[0] - 500.0, bx[1] - 500.0, bx[0], bx[3] + 500.0),
            (bx[2], bx[1] - 500.0, bx[2] + 500.0, bx[3] + 500.0),
            (bx[0], bx[1] - 500.0, bx[2], bx[1]),
            (bx[0], bx[3], bx[2], bx[3] + 500.0),
        ])
        # Guarantee declared rows themselves hit a wall so conflict path is forced.
        walls.append((a_ori[0] - 30.0, a_ori[1] + 10.0, a_ori[0] + 40.0, a_ori[1] + 30.0))
    declared_all = {}
    for pid in sorted(origins):
        declared_all[pid] = dc._declared_rows(ctx, pid, prof, pose, origins[pid])
    return dc, rd, ctx, placed, occupied, walls, declared_all


def test_t_d_conflicting_declared_rows_reseat_without_overlap(monkeypatch):
    dc, rd, ctx, placed, occupied, walls, declared_all = _declared_seat_fixture(monkeypatch)
    # Premise: before seating, declared rows really overlap each other.
    da = [b for _, _, b in declared_all['A1']]
    db = [b for _, _, b in declared_all['B2']]
    assert any(dc._overlaps(x, y) for x in da for y in db)
    out, failure = dc._part_texts(ctx, placed, list(occupied), list(walls))
    assert failure is None, getattr(failure, 'detail', failure)
    # No overlap between any pair of emitted text boxes:
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            assert not dc._overlaps(out[i].bbox, out[j].bbox), (
                'text boxes still overlap after _part_texts', out[i].text, out[j].text,
                out[i].bbox, out[j].bbox)
    # No text lands on another part's drawn body wall:
    bodies = [dc._body_box(dc._part_box.__globals__['SymbolProfile'] and ctx.profile(p), placed.poses[p], placed.origins[p]) for p in placed.origins]
    bodies = [b for b in bodies if b is not None]
    # Every text's non-overlap with neighbour bodies (own body exempt per contract):
    for t in out:
        for pid in placed.origins:
            if pid == t.part_id:
                continue
            body = dc._body_box(ctx.profile(pid), placed.poses[pid], placed.origins[pid])
            if body is not None:
                assert not dc._overlaps(t.bbox, body), ('foreign body overlap', t.text, pid)
    # Non-conflicting far part keeps its exact declared anchors (minimal intervention):
    far_out = sorted([t.bbox for t in out if t.part_id == 'C3'])
    far_decl = sorted([b for _, _, b in declared_all['C3']])
    assert far_out == far_decl, ('non-conflicting part moved unnecessarily', far_out, far_decl)


def test_t_d_negative_control_no_hidden_text_and_honest_refusal(monkeypatch):
    dc, rd, ctx, placed, occupied, walls, declared_all = _declared_seat_fixture(monkeypatch)
    out, failure = dc._part_texts(ctx, placed, list(occupied), list(walls))
    assert failure is None
    got = sorted((t.part_id, t.kind, t.text) for t in out)
    want = sorted((pid, k, txt) for pid, rows in declared_all.items() for k, txt, _ in rows)
    assert got == want, ('text content/count changed', got, want)
    assert len(got) == 6
    # Overlap ruler itself still catches artificial overlap (no ruler tampering):
    assert dc._overlaps((0.0, 0.0, 10.0, 10.0), (5.0, 5.0, 15.0, 15.0)) is True
    assert rd._overlap((0.0, 0.0, 10.0, 10.0), (5.0, 5.0, 15.0, 15.0)) is True
    # Cramped fixture: every side/rung blocked -> honest refusal, never overlap or empty fail:
    dc2, _rd2, ctx2, placed2, occ2, walls2, _da2 = _declared_seat_fixture(monkeypatch, cramped=True)
    out2, failure2 = dc2._part_texts(ctx2, placed2, list(occ2), list(walls2))
    assert failure2 is not None, 'cramped all-sides-blocked fixture must refuse, got overlapping text'

