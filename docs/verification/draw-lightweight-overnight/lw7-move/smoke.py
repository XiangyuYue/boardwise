import importlib.util
import inspect
import json
import sys
from pathlib import Path

WT = Path(__file__).resolve().parents[4] if __file__.replace('\\', '/').endswith('lw7-move/smoke.py') else Path(r'E:/boardwise/.tmp_wt/lw7_move_netflag')
sys.path.insert(0, str(WT / 'src'))
sys.path.insert(0, str(WT / 'tests'))
import boardwise
assert 'lw7_move_netflag' in boardwise.__file__, boardwise.__file__
from boardwise.core.changeplan import PlanMove, PlanSource, move_block_plan
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import (
    LayoutPart, LayoutPlan, LayoutPowerSymbol, LayoutSegment, LayoutSource, LayoutText,
)
from boardwise.core.presentationspec import PresentationModule, PresentationSpec
from boardwise.engines import agentadjusted as aa, layoutgeometry as lg, moveblock as mb, patchpin
from test_053b_readability import HASH, PAGE, RESISTOR, _resistor_profile

ORIG_PATH = WT / '.tmp_lw7m' / 'moveblock.py.orig'
if not ORIG_PATH.is_file():
    import subprocess
    ORIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    base_raw = subprocess.check_output(['git', '-C', str(WT), 'show', 'c6d8b1fcbf91b8318c2a4640c016680e28b6fddb:src/boardwise/engines/moveblock.py'])
    ORIG_PATH.write_bytes(base_raw)
from importlib.machinery import SourceFileLoader
loader = SourceFileLoader('boardwise.engines._moveblock_orig_smoke', str(ORIG_PATH))
spec = importlib.util.spec_from_loader(loader.name, loader)
orig_mb = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = orig_mb
loader.exec_module(orig_mb)

results = {'boardwiseFile': boardwise.__file__, 'cases': {}}

def on_run(pt, a, b):
    cross = (b[0] - a[0]) * (pt[1] - a[1]) - (b[1] - a[1]) * (pt[0] - a[0])
    if abs(cross) > 1e-6:
        return False
    return min(a[0], b[0]) - 1e-6 <= pt[0] <= max(a[0], b[0]) + 1e-6 and min(a[1], b[1]) - 1e-6 <= pt[1] <= max(a[1], b[1]) + 1e-6

def geometric_uf(geometry, pins_by_part):
    # Independent union-find over drawn runs (seg.runs), pins and netflags.
    segs = patchpin.wire_segments(geometry)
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
    pin_nodes = {}
    for des, table in pins_by_part.items():
        for num, pt in table.items():
            node = ('pin', f'{des}.{num}')
            pin_nodes[f'{des}.{num}'] = (node, pt)
            find(node)
    for i, seg in enumerate(segs):
        find(('wire', i))
        for key, (node, pt) in pin_nodes.items():
            if any(on_run(pt, a, b) for a, b in seg.runs):
                union(node, ('wire', i))
    # wires meeting at a shared vertex or a vertex on another run join
    for i, s1 in enumerate(segs):
        for j, s2 in enumerate(segs):
            if i >= j:
                continue
            joined = any(any(on_run(p, a, b) for a, b in s2.runs) for p in s1.points)
            if joined:
                union(('wire', i), ('wire', j))
    flags = [a for a in mb.attachments(geometry) if a.kind == 'netflag']
    for fi, fl in enumerate(flags):
        fnode = ('flag', fi)
        find(fnode)
        for i, seg in enumerate(segs):
            if any(on_run(fl.at, a, b) for a, b in seg.runs):
                union(fnode, ('wire', i))
        for pt_node, pt in [(n, p) for n, (nd, p) in [(k, v) for k, v in pin_nodes.items()] for n in [nd]]:
            if abs(pt[0] - fl.at[0]) < 1e-6 and abs(pt[1] - fl.at[1]) < 1e-6:
                union(fnode, pt_node)
    for i, fl1 in enumerate(flags):
        for j, fl2 in enumerate(flags):
            if i != j and fl1.net == fl2.net and fl1.net:
                union(('flag', i), ('flag', j))
    groups = {}
    for key, (node, _pt) in pin_nodes.items():
        groups.setdefault(find(node), set()).add(key)
    pin_partition = {}
    pin_net = {}
    for root, members in groups.items():
        root_flags = sorted({fl.net for fi, fl in enumerate(flags) if find(('flag', fi)) == root and fl.net})
        label = root_flags[0] if root_flags else ('LOCAL:' + ','.join(sorted(members)))
        for m in members:
            pin_partition[m] = tuple(sorted(members - {m}))
            pin_net[(m.split('.')[0], m.split('.', 1)[1])] = label
    flag_roots = {fl.net: str(find(('flag', fi))) for fi, fl in enumerate(flags)}
    return pin_partition, pin_net, flag_roots

# ---------------- Shared fixture ----------------
profile = _resistor_profile()
PROFILES = {RESISTOR: profile}
parts_spec = [
    LayoutPart(part_id='R1', symbol_ref=RESISTOR, symbol_hash=HASH, x=200.0, y=400.0, rotation=0.0, reference='R1'),
    LayoutPart(part_id='R2', symbol_ref=RESISTOR, symbol_hash=HASH, x=200.0, y=600.0, rotation=0.0, reference='R2'),
    LayoutPart(part_id='R3', symbol_ref=RESISTOR, symbol_hash=HASH, x=500.0, y=300.0, rotation=0.0, reference='R3'),
    LayoutPart(part_id='R4', symbol_ref=RESISTOR, symbol_hash=HASH, x=450.0, y=700.0, rotation=0.0, reference='R4'),
]
texts_spec = [
    LayoutText(kind='reference', text=p.reference, part_id=p.part_id, x=p.x - 60.0, y=p.y + 10.0, bbox=(p.x - 80.0, p.y + 2.0, p.x - 40.0, p.y + 20.0))
    for p in parts_spec
]
def make_before(seg0_points):
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[LayoutPart(**{k: getattr(p, k) for k in ('part_id', 'symbol_ref', 'symbol_hash', 'x', 'y', 'rotation', 'reference')}) for p in parts_spec],
        segments=[
            LayoutSegment(net='GND2', points=list(seg0_points)),
            LayoutSegment(net='A', points=[(200.0, 450.0), (200.0, 550.0)]),
            LayoutSegment(net='B', points=[(200.0, 650.0), (450.0, 650.0)]),
            LayoutSegment(net='GND2', points=[(500.0, 250.0), (500.0, 200.0), (550.0, 200.0)]),
        ],
        power_symbols=[
            LayoutPowerSymbol(symbol_ref='PWR-GND', symbol_hash=HASH, net='GND2', x=seg0_points[1][0], y=seg0_points[1][1], rotation=0.0),
            LayoutPowerSymbol(symbol_ref='PWR-GND', symbol_hash=HASH, net='GND2', x=550.0, y=200.0, rotation=0.0),
        ],
        texts=[LayoutText(**{k: getattr(t, k) for k in ('kind', 'text', 'part_id', 'x', 'y', 'bbox')}) for t in texts_spec],
    )

circuit = CircuitSpec(
    parts=[
        SpecPart(id='R1', symbol_ref=RESISTOR, value='10k'),
        SpecPart(id='R2', symbol_ref=RESISTOR, value='10k'),
        SpecPart(id='R3', symbol_ref=RESISTOR, value='10k'),
        SpecPart(id='R4', symbol_ref=RESISTOR, value='10k'),
    ],
    nets=[
        SpecNet(id='GND2', cls='signal', members=['R1.2', 'R3.1', 'R3.2']),
        SpecNet(id='A', cls='signal', members=['R1.1', 'R2.2']),
        SpecNet(id='B', cls='signal', members=['R2.1', 'R4.2']),
    ],
)
presentation = PresentationSpec(
    modules=[
        PresentationModule(id='m1', parts=['R1', 'R2'], role='divider'),
        PresentationModule(id='m2', parts=['R3', 'R4'], role='divider'),
    ],
    grammar_ref='voltage-divider',
)
PINS = lg.pin_points(make_before([(200.0, 350.0), (350.0, 350.0), (500.0, 350.0)]), PROFILES)

# ---------------- Case 1: group move on wire with interior GND2 flag ----------------
before_lp = make_before([(200.0, 350.0), (350.0, 350.0), (500.0, 350.0)])
geom = lg.geometry(before_lp)
group_names = ['R1', 'R2']
dx, dy = 20.0, 0.0
group = mb.resolve_group(geom, group_names, PINS)
mb.check_grid(group, dx, dy)

# Before-fix planner must refuse with the exact :2475 non-group netflag refusal
orig_refusal = None
try:
    orig_mb.plan_wires(geom, group, PINS, dx, dy)
except orig_mb.MoveRefused as exc:
    orig_refusal = str(exc)
assert orig_refusal and 'non-group attachment' in orig_refusal and 'netflag GND2' in orig_refusal, orig_refusal

# Old plan_attachments also refused keep at this non-far interior point
flag0_id = lg.flag_id(0)
orig_keep_refusal = None
try:
    orig_mb.plan_attachments(geom, group, PINS, dx, dy, {flag0_id: 'keep'}, page_pins=PINS)
except orig_mb.MoveRefused as exc:
    orig_keep_refusal = str(exc)
assert orig_keep_refusal and 'far endpoint' in orig_keep_refusal, orig_keep_refusal

# 1A. Plain plan_wires (attachment_ops=None — the live cli.py:34473 path)
wires_plain = mb.plan_wires(geom, group, PINS, dx, dy)
w0 = next(w for w in wires_plain if w.primitive_id == lg.segment_id(0))
pa0 = list(w0.points_after)
assert pa0[0] == (220.0, 350.0) and pa0[-1] == (500.0, 350.0), pa0
assert any(mb.patchpin.same_point(p, (350.0, 350.0)) for p in pa0), ('flag anchor missing as explicit vertex', pa0)
for a, b in zip(pa0, pa0[1:]):
    assert abs(a[0] - b[0]) <= 1e-6 or abs(a[1] - b[1]) <= 1e-6, ('non-orthogonal', a, b)

def simulate_after_geometry(wires):
    import copy
    g = copy.deepcopy(geom)
    taken = {w.primitive_id for w in wires}
    g['wires'] = [w for w in g['wires'] if w['primitiveId'] not in taken]
    for i, w in enumerate(wires):
        g['wires'].append({
            'primitiveId': f'new-wire-{i}',
            'state': {'Net': w.net, 'Line': [c for pt in w.points_after for c in pt]},
        })
    for comp in g['components']:
        st = comp['state']
        if st.get('Designator') in group_names:
            st['X'] = st['X'] + dx
            st['Y'] = st['Y'] + dy
    return g

after_geom = simulate_after_geometry(wires_plain)
part_before, net_before, flags_before = geometric_uf(geom, PINS)
PINS_AFTER = {des: ({num: (pt[0] + dx, pt[1] + dy) for num, pt in tbl.items()} if des in group_names else dict(tbl)) for des, tbl in PINS.items()}
part_after, net_after, flags_after = geometric_uf(after_geom, PINS_AFTER)
assert part_before == part_after, (part_before, part_after)
assert flags_before['GND2'] == flags_after['GND2'], (flags_before, flags_after)
assert mb.netlist_differences(net_before, net_after) == [], mb.netlist_differences(net_before, net_after)

islands = mb.plan_islands(net_before, group, PINS)
moves = [PlanMove(designator=p.designator, primitive_id=p.primitive_id, from_at=p.at, from_rotation=p.rotation, to_at=(p.x + dx, p.y + dy)) for p in group]
plan_plain = move_block_plan(
    PlanSource(input_sha256='0' * 64), moves=moves,
    wire_ops=[mb.wire_op_from(w) for w in wires_plain], islands=islands,
    designators=group_names, dx=dx, dy=dy, route='agent-adjusted',
)
post_plain = mb.postcondition_problems(plan_plain, geometry=after_geom, live=net_after, before_geometry=geom)
assert mb.all_satisfied(post_plain), post_plain

# 1B. Explicit attachmentDecisions {flag0: 'keep'} now accepted at interior vertex
ops_keep = mb.plan_attachments(geom, group, PINS, dx, dy, {flag0_id: 'keep'}, page_pins=PINS)
flag0_op = next(o for o in ops_keep if o.primitive_id == flag0_id)
assert flag0_op.action == 'keep' and tuple(flag0_op.from_at) == (350.0, 350.0) and tuple(flag0_op.to_at) == (350.0, 350.0)
assert mb.attachment_preconditions(type('P', (), {'change': type('C', (), {'attachment_ops': ops_keep})()})(), geometry=geom) == []
wires_keep = mb.plan_wires(geom, group, PINS, dx, dy, attachment_ops=ops_keep, page_pins=PINS)
after_geom_keep = simulate_after_geometry(wires_keep)
plan_keep = move_block_plan(
    PlanSource(input_sha256='0' * 64), moves=moves,
    wire_ops=[mb.wire_op_from(w) for w in wires_keep], islands=islands,
    attachment_ops=ops_keep,
    designators=group_names, dx=dx, dy=dy, route='agent-adjusted',
)
post_keep = mb.postcondition_problems(plan_keep, geometry=after_geom_keep, live=net_after, before_geometry=geom)
assert mb.all_satisfied(post_keep), post_keep

# Negative control on after-proof: deleting the GND2 flag from readback must fail postcondition
import copy
broken_geom = copy.deepcopy(after_geom_keep)
broken_geom['components'] = [c for c in broken_geom['components'] if c['primitiveId'] != flag0_id]
post_broken = mb.postcondition_problems(plan_keep, geometry=broken_geom, live=net_after, before_geometry=geom)
assert not mb.all_satisfied(post_broken), 'dropping flag must fail postcondition'

# 1C. Full offline LayoutPlan projection + review_move_after + plan_layout_move after-proof
wire_indices = {w.primitive_id: int(w.primitive_id.split(':')[-1]) for w in wires_plain}
wire_indices_keep = {w.primitive_id: int(w.primitive_id.split(':')[-1]) for w in wires_keep}
pin_tips = {name: dict(PINS[name]) for name in group_names}
after_lp = mb.layout_after_move(
    before_lp, plan_plain, wire_indices=wire_indices, pin_tips=pin_tips,
    label_indices={}, flag_indices={}, profiles=PROFILES, circuit=circuit,
)
review_lp = mb.review_move_after(before_lp, after_lp, circuit, presentation, PROFILES, page_box=PAGE)
assert review_lp.ok, (review_lp.identity_differences, [h.render() for h in review_lp.check.hard_violations])

# Also layout_after_move with explicit keep attachment_ops and flag_indices
plan_keep_lp = plan_keep
after_lp_keep = mb.layout_after_move(
    before_lp, plan_keep_lp, wire_indices=wire_indices_keep, pin_tips=pin_tips,
    label_indices={}, flag_indices={flag0_id: 0}, profiles=PROFILES, circuit=circuit,
)
review_lp_keep = mb.review_move_after(before_lp, after_lp_keep, circuit, presentation, PROFILES, page_box=PAGE)
assert review_lp_keep.ok, (review_lp_keep.identity_differences, [h.render() for h in review_lp_keep.check.hard_violations])

# End-to-end agentadjusted.plan_layout_move (engine behind edit plan --move --layout)
in_dir = WT / '.tmp_lw7m' / 'offline_inputs'
in_dir.mkdir(parents=True, exist_ok=True)
before_lp.dump(in_dir / 'layout.json')
(in_dir / 'circuit.json').write_text(json.dumps(circuit.to_jsonable()), encoding='utf-8')
(in_dir / 'presentation.json').write_text(json.dumps(presentation.to_jsonable()), encoding='utf-8')
(in_dir / 'profiles.json').write_text(json.dumps({'profiles': [profile.to_jsonable()]}), encoding='utf-8')
inputs = aa.load_layout_move_input(layout=in_dir / 'layout.json', circuit=in_dir / 'circuit.json', presentation=in_dir / 'presentation.json', profiles=in_dir / 'profiles.json', page_box=PAGE)
work = aa.propose_layout_move(inputs, group_names, dx, dy, 'LW7 netflag smoke')
plan_file = in_dir / 'plan.json'
mv = aa.plan_layout_move(inputs, work, plan_file)
assert mv.after_proof['review']['ok'] is True, mv.after_proof['review']

# Second delta (-20, +10) and diagonal-style interior flag placement sanity
wires_alt = mb.plan_wires(geom, group, PINS, -20.0, 10.0)
pa_alt = list(next(w for w in wires_alt if w.primitive_id == lg.segment_id(0)).points_after)
assert pa_alt[0] == (180.0, 360.0) and any(mb.patchpin.same_point(p, (350.0, 350.0)) for p in pa_alt), pa_alt

results['cases']['case1'] = {
    'ok': True,
    'origPlanWiresRefusal': orig_refusal,
    'origKeepRefusal': orig_keep_refusal,
    'plainPointsAfter': pa0,
    'altDeltaPointsAfter': pa_alt,
    'ufPinPartitionEqual': part_before == part_after,
    'pinNetBefore': {'.'.join(k): v for k, v in net_before.items()},
    'pinNetAfter': {'.'.join(k): v for k, v in net_after.items()},
    'postconditionPlainAllSatisfied': mb.all_satisfied(post_plain),
    'postconditionKeepAllSatisfied': mb.all_satisfied(post_keep),
    'droppedFlagCaughtByAfterProof': not mb.all_satisfied(post_broken),
    'droppedFlagProblems': post_broken['canvas'],
    'layoutAfterMoveReviewOk': review_lp.ok,
    'layoutAfterMoveKeepReviewOk': review_lp_keep.ok,
    'planLayoutMoveAfterProofOk': mv.after_proof['review']['ok'],
}

# ---------------- Case 2: negative controls ----------------
c2 = {}
# 2a netlabel on a touched wire still refuses
geom_lbl = copy.deepcopy(geom)
geom_lbl['netlabels'] = [{'primitiveId': 'lbl-x', 'state': {'Net': 'GND2', 'X': 350.0, 'Y': 350.0}}]
try:
    mb.plan_wires(geom_lbl, group, PINS, dx, dy)
    raise AssertionError('netlabel must still be refused')
except mb.MoveRefused as exc:
    assert 'non-group attachment' in exc.args[0] if isinstance(exc, Exception) else True
    c2['netlabelRefused'] = str(exc)
assert 'non-group attachment' in c2['netlabelRefused']
# 2b unknown part origin on a touched wire still refuses
geom_u9 = copy.deepcopy(geom)
geom_u9['components'].append({'primitiveId': 'p-u9', 'state': {'Designator': 'U9', 'ComponentType': 'part', 'X': 350.0, 'Y': 350.0}})
try:
    mb.plan_wires(geom_u9, group, PINS, dx, dy)
    raise AssertionError('part origin must still be refused')
except mb.MoveRefused as exc:
    c2['partOriginRefused'] = str(exc)
assert 'non-group attachment' in c2['partOriginRefused']
# 2c flag net mismatch on named wire refuses
geom_mismatch = copy.deepcopy(geom)
geom_mismatch['wires'][0]['state']['Net'] = 'VCC'
try:
    mb.plan_wires(geom_mismatch, group, PINS, dx, dy)
    raise AssertionError('net mismatch flag must refuse')
except mb.MoveRefused as exc:
    c2['netMismatchRefused'] = str(exc)
assert '旗网名与导线网名不一致' in c2['netMismatchRefused']
# 2d declared wirePaths bypassing stationary flag anchor refuses
bypass_path = {'layout:seg:0': [[220.0, 350.0], [220.0, 380.0], [500.0, 380.0], [500.0, 350.0]]}
try:
    mb.plan_wires(geom, group, PINS, dx, dy, attachment_ops=[], page_pins=PINS, wire_paths=bypass_path)
    raise AssertionError('wire_paths without decisions bypassing flag must refuse')
except mb.MoveRefused as exc:
    c2['declaredBypassNoDecisionRefused'] = str(exc)
assert 'no decision for' in c2['declaredBypassNoDecisionRefused'], c2['declaredBypassNoDecisionRefused']
try:
    mb.plan_wires(geom, group, PINS, dx, dy, attachment_ops=ops_keep, page_pins=PINS, wire_paths=bypass_path)
    raise AssertionError('wire_paths with keep decision bypassing flag must refuse')
except mb.MoveRefused as exc:
    c2['declaredBypassWithKeepRefused'] = str(exc)
assert 'stationary netflag anchor' in c2['declaredBypassWithKeepRefused'], c2['declaredBypassWithKeepRefused']
c2['ok'] = True
results['cases']['case2'] = c2

# ---------------- Case 3: .runs cut-edge fix ----------------
seg = patchpin.wire_segments({'wires': [{'primitiveId': 'wf', 'state': {'Line': [0, 0, 10, 0, 20, 10, 30, 10], 'Net': 'N'}}]})[0]
orig_false_pos = orig_mb._point_on_runs((15.0, 5.0), seg.points)
new_phantom = mb._point_on_runs((15.0, 5.0), seg)
new_phantom_runs = mb._point_on_runs((15.0, 5.0), seg.runs)
new_real1 = mb._point_on_runs((5.0, 0.0), seg)
new_real2 = mb._point_on_runs((25.0, 10.0), seg)
assert orig_false_pos is True, 'orig must show phantom diagonal True'
assert new_phantom is False and new_phantom_runs is False, 'phantom must be False after .runs fix'
assert new_real1 is True and new_real2 is True, 'real run midpoints must remain True'
# _same_wire_points keeps exact point-list identity semantics
assert mb._same_wire_points(seg.points, list(seg.points)) is True
assert mb._same_wire_points(seg.points, [(0.0, 0.0), (20.0, 10.0), (10.0, 0.0), (30.0, 10.0)]) is False
results['cases']['case3'] = {
    'ok': True, 'runs': seg.runs, 'origPhantomTrue': orig_false_pos,
    'newPhantomViaSegment': new_phantom, 'newPhantomViaRuns': new_phantom_runs,
    'realMid1': new_real1, 'realMid2': new_real2, 'sameWirePointsKept': True,
}

results['ok'] = True
out_ev = WT / 'docs' / 'verification' / 'draw-lightweight-overnight' / 'lw7-move'
out_ev.mkdir(parents=True, exist_ok=True)
(out_ev / 'smoke_results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
print('SMOKE OK', json.dumps({k: v.get('ok') for k, v in results['cases'].items()}))
print('Case1 plain points_after:', pa0)
print('Case3 phantom before/after:', orig_false_pos, new_phantom)
