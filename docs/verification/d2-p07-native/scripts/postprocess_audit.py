#!/usr/bin/env python3
"""Offline post-audit after native_pipeline.py releases bridge-real lock."""
import hashlib, json, math, os, re, subprocess, sys, heapq
from pathlib import Path
from types import SimpleNamespace

os.environ['BOARDWISE_NO_AUTO_DAEMON'] = '1'
WT = Path(r'E:/boardwise/.tmp_wt/d2-p07-native')
MAIN = Path(r'E:/boardwise')
PY = r'E:/boardwise/.venv/Scripts/python.exe'
TRACK = WT / 'docs/verification/d2-p07-native'
INPUTS = TRACK / 'inputs'
LOCAL = MAIN / 'evidence/d2-p07-native'

sys.path.insert(0, str(WT / 'src'))
sys.path.insert(0, str(WT / 'tests'))

from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.core.geometry import transform_point
from boardwise import cli as bwcli
import test_p3_rail_stems as ruler

BAD_TERMS = ('\u667a\u80fd\u95e8\u9501', '\u95e8\u9501', '\u6bd5\u8bbe', 'smart-door' + '-lock')

def contains_bad(s):
    return any(t in s for t in BAD_TERMS)

def write_json(path, obj):
    txt = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
    if contains_bad(txt):
        raise RuntimeError('sensitive term found in ' + str(path))
    Path(path).write_text(txt, encoding='utf-8')

def parse_svg_wire_polylines(svg_text):
    polys = []
    for tag in re.findall(r'<polyline\b[^>]*>', svg_text):
        if 'c_partid="wire"' not in tag:
            continue
        m = re.search(r'\bpoints="([^"]+)"', tag)
        if not m:
            continue
        nums = [float(x) for x in m.group(1).replace(',', ' ').split()]
        pts = [(nums[i], -nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if len(pts) >= 2:
            polys.append(pts)
    return polys

def on_seg(p, a, b, eps=1e-4):
    px, py = p; ax, ay = a; bx, by = b
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    L = math.hypot(bx - ax, by - ay)
    if L < eps:
        return math.hypot(px - ax, py - ay) < eps
    if abs(cross) / L > eps:
        return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    return -eps <= dot <= L * L + eps

def poly_len(pts):
    return sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(pts, pts[1:]))

def count_bends(pts):
    bends = 0
    prev_dir = None
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            continue
        d = 'h' if abs(dy) < 1e-6 else 'v'
        if prev_dir is not None and d != prev_dir:
            bends += 1
        prev_dir = d
    return bends

class DSU:
    def __init__(self): self.p = {}
    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def main():
    TRACK.mkdir(parents=True, exist_ok=True)
    mapping = json.loads((TRACK / 'mapping.json').read_text(encoding='utf-8'))
    spec_to_live = mapping['specToLive']
    circuit = json.loads((INPUTS / 'circuit.json').read_text(encoding='utf-8'))
    pf = json.loads((TRACK / 'preflight.json').read_text(encoding='utf-8'))
    gate_check = json.loads((TRACK / 'offline_gate_check.json').read_text(encoding='utf-8'))
    live_rb = json.loads((TRACK / 'live_readback_summary.json').read_text(encoding='utf-8'))
    render_info = json.loads((TRACK / 'render_info.json').read_text(encoding='utf-8'))
    comp_report = json.loads((TRACK / 'compile_report.json').read_text(encoding='utf-8'))
    apply_summary = json.loads((TRACK / 'apply_summary.json').read_text(encoding='utf-8'))
    page_uuid = mapping['pageUuid']

    pa_script = TRACK / 'scripts/protel2_audit.py'
    protel_local = LOCAL / 'p07_protel2.net'
    pa_dir = LOCAL / 'protel2_runs'
    pa_dir.mkdir(parents=True, exist_ok=True)
    runs_spec = [
        ('clean_initial', 'clean', pa_dir / 'clean_initial.json'),
        ('mutate_expect', 'tamper-expect', pa_dir / 'tamper_expect.json'),
        ('mutate_protel', 'tamper-protel', pa_dir / 'tamper_protel.json'),
        ('clean_restore', 'clean', TRACK / 'protel2_audit.json'),
    ]
    nc_rows = []
    for label, mode, out_path in runs_spec:
        argv = [PY, '-B', str(pa_script), '--mode', mode,
                '--protel2', str(protel_local), '--circuit', str(INPUTS / 'circuit.json'),
                '--mapping', str(TRACK / 'mapping.json'), '--out', str(out_path)]
        p = subprocess.run(argv, cwd=str(WT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        res = json.loads(out_path.read_text(encoding='utf-8'))
        failed_net_summaries = [
            {'srcNet': c['srcNet'], 'missingOnPage': c['missingOnPage'], 'extraOnPage': c['extraOnPage'], 'candidates': c['candidateLiveNetNames']}
            for c in res['netChecks'] if not c['ok']
        ]
        nc_rows.append({
            'label': label, 'mode': mode,
            'command': ' '.join(argv[1:]),
            'exitCode': p.returncode, 'ok': res['ok'],
            'summaryLine': p.stdout.strip(),
            'netCountOK': res['netCountOK'], 'netCountExpected': res['netCountExpected'],
            'pinPartitionOKCount': res['pinPartitionAllOK'], 'pinCountExpected': res['pinCountExpected'],
            'failedNets': failed_net_summaries,
            'outputJson': str(out_path),
        })
    nc_expectations_ok = (
        nc_rows[0]['exitCode'] == 0 and nc_rows[0]['ok'] is True and
        nc_rows[1]['exitCode'] != 0 and nc_rows[1]['ok'] is False and
        nc_rows[2]['exitCode'] != 0 and nc_rows[2]['ok'] is False and
        nc_rows[3]['exitCode'] == 0 and nc_rows[3]['ok'] is True
    )
    write_json(TRACK / 'negative_controls.json', {
        'allExpectationsMet': nc_expectations_ok,
        'proofNote': 'Protel2 audit CLI exits 0 iff result ok=True, so exit 1 + ok=false on both tamper modes proves non-vacuous audit; clean restore on unchanged saved files returns ok=true. Real canvas never mutated.',
        'runs': nc_rows,
    })
    protel_clean = json.loads((TRACK / 'protel2_audit.json').read_text(encoding='utf-8'))

    lint_env = dict(os.environ, PYTHONPATH=str(WT / 'src'), BOARDWISE_NO_AUTO_DAEMON='1')
    lint_env.pop('BOARDWISE_WRITE_PROJECTS', None)
    page_uids = sorted({v['uniqueId'] for v in spec_to_live.values()})
    assert len(page_uids) == 3 and all(page_uids)
    full_nl = json.loads((LOCAL / 'lint_netlist.json').read_text(encoding='utf-8'))
    nl_obj = json.loads(full_nl['text'])
    comps_all = nl_obj['components']
    assert all(u in comps_all for u in page_uids)
    nl_filtered = dict(nl_obj)
    nl_filtered['components'] = {u: comps_all[u] for u in page_uids}
    ftext = json.dumps(nl_filtered, ensure_ascii=False, indent=2)
    page_nl_doc = {'type': 'EasyEDA', 'source': full_nl.get('source'), 'size': len(ftext), 'text': ftext}
    page_nl_path = TRACK / 'lint_netlist_page_scoped.json'
    write_json(page_nl_path, page_nl_doc)

    def run_lint_replay(nl_path, out_json, log_name):
        lp = subprocess.run([PY, '-B', '-m', 'boardwise.cli', 'draw', 'lint',
            '--snapshot', str(LOCAL / 'lint_snapshot.json'),
            '--render', str(LOCAL / 'p07_native_final.svg'),
            '--bodies', str(LOCAL / 'lint_bodies.json'),
            '--netlist', str(nl_path),
            '--json', str(out_json)], cwd=str(WT), env=lint_env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
        (LOCAL / log_name).write_text(lp.stdout + '\n' + lp.stderr, encoding='utf-8')
        return lp.returncode, json.loads(Path(out_json).read_text(encoding='utf-8'))

    unscoped_json = TRACK / 'lint_report_unscoped_fullschematic.json'
    lp_full_rc, lj_full = run_lint_replay(LOCAL / 'lint_netlist.json', unscoped_json, 'lint_unscoped_stdout.log')
    lint_json = TRACK / 'lint_report.json'
    lp_pg_rc, lj = run_lint_replay(page_nl_path, lint_json, 'lint_pagescoped_stdout.log')
    lint_summary = {
        'exitCode': lp_pg_rc, 'reportExitCode': lj.get('exitCode'), 'ok': lj.get('ok'), 'counts': lj.get('counts'),
        'skipped': lj.get('skipped'), 'skippedCount': len(lj.get('skipped') or []),
        'findingCount': len(lj.get('findings') or []),
        'netlistStats': lj.get('netlist'),
        'findings': lj.get('findings'),
        'inputMode': 'draw lint offline replay with all 4 production inputs: live sch.geometry snapshot + native export.render SVG + measured part bboxes (3/3) + host EasyEDA netlist scoped to this page Unique IDs (L12 netlist predicates actually ran, 3 comps / 7 pins / 4 nets)',
        'reportPath': str(lint_json),
    }
    lint_unscoped_summary = {
        'exitCode': lp_full_rc, 'reportExitCode': lj_full.get('exitCode'), 'counts': lj_full.get('counts'),
        'skipped': lj_full.get('skipped'), 'netlistStats': lj_full.get('netlist'), 'findings': lj_full.get('findings'),
        'reportPath': str(unscoped_json),
        'scopeNote': 'Unfiltered host sch.netlist EasyEDA exports the whole multi-page schematic Schematic2 (55 components / 172 pins across 9 pages). L12 loops every netlist.parts entry, so it flagged JCAM501 (pins 13 & 21 on GND), a pre-existing connector on ANOTHER existing page of Schematic2 — not on our page (ours are R13, R14, U15). Both runs are reported; page-scoped report above filters components to our page Unique IDs without altering any pin net.',
    }

    svg_text = (LOCAL / 'p07_native_final.svg').read_text(encoding='utf-8')
    polys = parse_svg_wire_polylines(svg_text)
    svg_segs = [SimpleNamespace(net=None, points=pts) for pts in polys]
    prof_list = json.loads((INPUTS / 'profiles.json').read_text(encoding='utf-8'))['profiles']
    pmap = {p['symbolRef']: SymbolProfile.from_dict(p) for p in prof_list}
    circ_parts_sym = {p['id']: p['symbolRef'] for p in circuit['parts']}
    pin_net_src = {m: n['id'] for n in circuit['nets'] for m in n['members']}

    pin_tips = {}
    exps = []
    for net in circuit['nets']:
        for member in net['members']:
            pid, _, pn = member.partition('.')
            info = spec_to_live[pid]
            prof = pmap[circ_parts_sym[pid]]
            pin = ruler._pin_for(prof, pn)
            tx, ty = transform_point(pin.tip[0], pin.tip[1], rotation=info['rotation'], mirror=bool(info['mirror']), ox=info['x'], oy=info['y'])
            dx0, dy0 = ruler._DIRECTIONS[pin.direction]
            ax, ay = transform_point(dx0, dy0, rotation=info['rotation'], mirror=bool(info['mirror']), ox=0.0, oy=0.0)
            pin_tips[member] = (tx, ty)
            exps.append((member, None, (tx, ty), (ax, ay)))

    s22_defects_all = ruler._axis_stem_defects(exps, svg_segs)
    s22_rows = []
    for e in exps:
        d1 = ruler._axis_stem_defects([e], svg_segs)
        s22_rows.append({'specPin': e[0], 'tip': [round(e[2][0], 3), round(e[2][1], 3)], 'axis': [round(e[3][0], 4), round(e[3][1], 4)], 's22OK': len(d1) == 0, 'reasons': d1})
    s22_live = {'allOK': len(s22_defects_all) == 0, 'pinCount': len(exps), 'passCount': sum(1 for r in s22_rows if r['s22OK']), 'defectCount': len(s22_defects_all), 'rows': s22_rows, 'ruler': 'test_p3_rail_stems._axis_stem_defects on native export.render SVG <polyline c_partid=wire> points converted (x, -y_svg) to y-up'}

    dsu = DSU()
    edges = []
    for pi, pts in enumerate(polys):
        for ei, (a, b) in enumerate(zip(pts, pts[1:])):
            eid = 'e' + str(len(edges))
            edges.append((eid, a, b))
            ka = ('pt', round(a[0], 3), round(a[1], 3))
            kb = ('pt', round(b[0], 3), round(b[1], 3))
            dsu.union(ka, eid)
            dsu.union(kb, eid)
            dsu.union(ka, kb)
    verts = list({(round(x, 3), round(y, 3)) for pts in polys for x, y in pts})
    for (vx, vy) in verts:
        for eid, a, b in edges:
            if on_seg((vx, vy), a, b):
                dsu.union(('pt', vx, vy), eid)

    flag_anchors = []
    for fl in live_rb['netflagsLive']:
        fa = (fl['x'], fl['y'])
        touches = any(on_seg(fa, a, b) for _, a, b in edges)
        flag_anchors.append({'net': fl['net'], 'x': fl['x'], 'y': fl['y'], 'rotation': fl['rotation'], 'symbolName': fl.get('symbolName'), 'touchesCopper': touches})
        if touches:
            dsu.union(('flag', fl['net'], fl['x'], fl['y']), ('pt', round(fa[0], 3), round(fa[1], 3)))

    comp_to_pins = {}
    net_to_roots = {}
    for member, tip in pin_tips.items():
        root = dsu.find(('pt', round(tip[0], 3), round(tip[1], 3)))
        comp_to_pins.setdefault(root, set()).add(member)
        net_to_roots.setdefault(pin_net_src[member], set()).add(root)
    cross_net_roots = {str(k): sorted(v) for k, v in comp_to_pins.items() if len({pin_net_src[m] for m in v}) > 1}
    signal_pure_copper = {n['id']: (len(net_to_roots.get(n['id'], ())) == 1) for n in circuit['nets'] if n.get('class') == 'signal'}
    copper_analysis = {
        'wirePolylineCount': len(polys), 'wireEdgeCount': len(edges),
        'crossNetSharedCopperDomainCount': len(cross_net_roots),
        'crossNetSharedCopperDomains': cross_net_roots,
        'signalSingleCopperComponentByNet': signal_pure_copper,
        'copperComponentMembers': sorted([sorted(ms) for ms in comp_to_pins.values()]),
        'flagAnchors': flag_anchors,
        'allFlagAnchorsOnCopper': all(f['touchesCopper'] for f in flag_anchors),
    }

    non_orth = 0
    for pts in polys:
        for a, b in zip(pts, pts[1:]):
            if abs(a[0]-b[0]) > 1e-6 and abs(a[1]-b[1]) > 1e-6:
                non_orth += 1
    cross_sites = set()
    hedges = [(a, b) for _, a, b in edges if abs(a[1]-b[1]) < 1e-6 and abs(a[0]-b[0]) > 1e-6]
    vedges = [(a, b) for _, a, b in edges if abs(a[0]-b[0]) < 1e-6 and abs(a[1]-b[1]) > 1e-6]
    for ha, hb in hedges:
        x1, x2 = sorted((ha[0], hb[0])); y = ha[1]
        for va, vb in vedges:
            y1, y2 = sorted((va[1], vb[1])); x = va[0]
            if x1 + 1e-4 < x < x2 - 1e-4 and y1 + 1e-4 < y < y2 - 1e-4:
                cross_sites.add((round(x, 2), round(y, 2)))
    svg_orth = {'nonOrthogonalEdgeCount': non_orth, 'properInteriorCrossingSiteCount': len(cross_sites)}

    sel_idx = gate_check['selectedCandidateIndex']
    lay_entry = gate_check['candidates'][sel_idx]
    lay_d = json.loads(Path(lay_entry['layoutFile']).read_text(encoding='utf-8'))
    keepouts = pf.get('keepouts') or []
    keepout_hits = []
    for part in lay_d.get('parts') or []:
        prof = pmap[part['symbolRef']]
        b = prof.body
        if b:
            corners = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
            wc = [transform_point(cx, cy, rotation=part['rotation'], mirror=part.get('mirror', False), ox=part['x'], oy=part['y']) for cx, cy in corners]
            xs = [p[0] for p in wc]; ys = [p[1] for p in wc]
            r = [min(xs), min(ys), max(xs), max(ys)]
            for k in keepouts:
                if min(r[2], k[2]) > max(r[0], k[0]) and min(r[3], k[3]) > max(r[1], k[1]):
                    keepout_hits.append({'kind': 'part', 'id': part['partId'], 'rect': r, 'keepout': k})
    for s in lay_d.get('segments') or []:
        pts = s['points']
        for a, b in zip(pts, pts[1:]):
            mxp = (a[0] + b[0]) / 2; myp = (a[1] + b[1]) / 2
            for k in keepouts:
                if k[0] < mxp < k[2] and k[1] < myp < k[3]:
                    keepout_hits.append({'kind': 'wire', 'net': s['net'], 'a': a, 'b': b, 'keepout': k})
    keepout_check = {'keepouts': keepouts, 'intersectionCount': len(keepout_hits), 'intersections': keepout_hits, 'hardGateNote': 'compile readability gate also enforced keepouts from preflight'}

    plan_l = LayoutPlan.from_dict(lay_d)
    official_p44 = {
        'P1': bwcli._draw_p44_p1(plan_l),
        'P2': bwcli._draw_p44_p2(plan_l),
        'P3': bwcli._draw_p44_p3(plan_l),
        'P4': bwcli._draw_p44_p4(plan_l),
    }
    def dist(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])
    def manhattan(a, b): return abs(a[0]-b[0]) + abs(a[1]-b[1])
    u1_tip = pin_tips['U1.3']
    u1_origin = (spec_to_live['U1']['x'], spec_to_live['U1']['y'])
    p1_diag = {
        'U1_3_VOUT_pin_tip': list(u1_tip),
        'R1_1_to_U1_3_pin_tip_euclid': round(dist(pin_tips['R1.1'], u1_tip), 3),
        'R1_origin_to_U1_3_pin_tip_euclid': round(dist((spec_to_live['R1']['x'], spec_to_live['R1']['y']), u1_tip), 3),
        'R2_1_to_U1_3_pin_tip_euclid': round(dist(pin_tips['R2.1'], u1_tip), 3),
        'R2_origin_to_U1_origin_euclid': round(dist((spec_to_live['R2']['x'], spec_to_live['R2']['y']), u1_origin), 3),
        'R1_origin_to_U1_origin_euclid': round(dist((spec_to_live['R1']['x'], spec_to_live['R1']['y']), u1_origin), 3),
        'R1_2_to_R2_1_pin_tip_euclid': round(dist(pin_tips['R1.2'], pin_tips['R2.1']), 3),
        'thresholdNote': 'diagnostic only; retired 30-65 mechanical body-distance threshold is NOT applied (docs/draw.md L359)',
    }
    flags_by_net = {}
    for f in live_rb['netflagsLive']:
        flags_by_net.setdefault(f['net'], []).append(f)
    p2_diag = {}
    for nn, fls in sorted(flags_by_net.items()):
        syms = sorted({str(f.get('symbolName')) for f in fls})
        rots = sorted({str(f.get('rotation')) for f in fls})
        p2_diag[nn] = {'count': len(fls), 'symbolNames': syms, 'rotations': rots, 'uniformSymbolName': len(syms) == 1, 'uniformRotation': len(rots) == 1}

    lay_segs = lay_d.get('segments') or []
    net_paths = {}
    for s in lay_segs:
        net_paths.setdefault(s['net'], []).append(s['points'])
    def path_between(tip_a, tip_b):
        adj = {}
        for pts in polys:
            for a, b in zip(pts, pts[1:]):
                ka = (round(a[0], 3), round(a[1], 3)); kb = (round(b[0], 3), round(b[1], 3))
                w = math.hypot(a[0]-b[0], a[1]-b[1])
                adj.setdefault(ka, []).append((kb, w)); adj.setdefault(kb, []).append((ka, w))
        ka = (round(tip_a[0], 3), round(tip_a[1], 3)); kb = (round(tip_b[0], 3), round(tip_b[1], 3))
        pq = [(0.0, ka)]; seen = {}
        while pq:
            d, u = heapq.heappop(pq)
            if u in seen: continue
            seen[u] = d
            if u == kb: return d
            for v, w in adj.get(u, []):
                if v not in seen: heapq.heappush(pq, (d + w, v))
        return None
    out_drawn = path_between(pin_tips['U1.3'], pin_tips['R1.1'])
    mid_drawn = path_between(pin_tips['R1.2'], pin_tips['R2.1'])
    p3_diag = {
        'layoutSegmentCountsByNet': {k: len(v) for k, v in sorted(net_paths.items())},
        'layoutBendsByNet': {k: sum(count_bends(pts) for pts in v) for k, v in sorted(net_paths.items())},
        'layoutDrawnLengthByNet': {k: round(sum(poly_len(pts) for pts in v), 3) for k, v in sorted(net_paths.items())},
        'OUT_drawn_path_between_pins': round(out_drawn, 3) if out_drawn is not None else None,
        'OUT_manhattan_between_pins': round(manhattan(pin_tips['U1.3'], pin_tips['R1.1']), 3),
        'MID_drawn_path_between_pins': round(mid_drawn, 3) if mid_drawn is not None else None,
        'MID_manhattan_between_pins': round(manhattan(pin_tips['R1.2'], pin_tips['R2.1']), 3),
        'svgNonOrthogonalEdges': non_orth, 'svgCrossingSites': len(cross_sites),
        'crossNetCopperShortCount': len(cross_net_roots),
        's22LiveDefectCount': len(s22_defects_all),
    }
    origins_x = [spec_to_live[s]['x'] for s in ('U1', 'R1', 'R2')]
    origins_y = [spec_to_live[s]['y'] for s in ('U1', 'R1', 'R2')]
    bbs = live_rb.get('bboxesForParts') or {}
    p4_diag = {
        'originSpanX': round(max(origins_x) - min(origins_x), 3),
        'originSpanY': round(max(origins_y) - min(origins_y), 3),
        'originXYList': [[spec_to_live[s]['x'], spec_to_live[s]['y']] for s in ('U1', 'R1', 'R2')],
        'thresholdNote': 'diagnostic only; origin span is not an acceptance threshold (docs/draw.md L368)',
    }
    if bbs:
        vals = list(bbs.values())
        if isinstance(vals[0], dict) and 'minX' in vals[0]:
            p4_diag['bboxUnion'] = [min(b['minX'] for b in vals), min(b['minY'] for b in vals), max(b['maxX'] for b in vals), max(b['maxY'] for b in vals)]
            p4_diag['bboxSpan'] = [round(p4_diag['bboxUnion'][2]-p4_diag['bboxUnion'][0], 3), round(p4_diag['bboxUnion'][3]-p4_diag['bboxUnion'][1], 3)]

    p44_report = {
        'officialCliFunctions': official_p44,
        'officialCompileStdoutP44Lines': gate_check.get('compileP44Lines'),
        'liveFourDiagnostics': {'P1_hostPinDistances': p1_diag, 'P2_flagDomainHomogeneity': p2_diag, 'P3_noDetour': p3_diag, 'P4_islandSpan': p4_diag},
    }
    write_json(TRACK / 'p44_report.json', p44_report)

    census_audit = json.loads((TRACK / 'census_audit.json').read_text(encoding='utf-8'))
    post_audit = {
        'role': 'implementer machine and live-readback facts (NOT independent visual sign-off)',
        'pageUuid': page_uuid,
        'schematicUuid': json.loads((TRACK / 'page_identity.json').read_text(encoding='utf-8'))['schematicUuid'],
        'projectName': '/test v4', 'projectUuid': mapping['projectUuid'],
        'route': comp_report.get('route'), 'mode': comp_report.get('mode'),
        'accounting': 'automatic (upstream explicit PresentationSpec declarations only; zero post-apply canvas primitive adjustments)',
        'upstreamDeclarationsSummary': [
            'modules: hall_out core U1 parts U1,R1,R2',
            'mainPaths: part:U1 -> net:OUT -> part:R1 -> net:MID -> part:R2 (seriesBranches narrow inline abstains on 3-pin host/4 nets and refuses arm userLocks; switched to mainPaths per contract)',
            'userLocks (module scope): U1(100,500,rot0), R1(210,500,rot0), R2(250,460,rot270) — relative seats, HALL pose 0 honored',
            'flagShareGroups: separate local GND flag groups [[U1.2],[R2.2]]',
            'partTexts: R1=above, R2=below with textPlacement=native-attr; sidePreferences power=left,gnd=bottom,output=right,input=left; labelPolicy.highFanout=wire',
        ],
        'gate1Machine': {
            'preflightOk': pf.get('ok'), 'pageBox': pf.get('pageBox'), 'keepouts': pf.get('keepouts'),
            'compileOk': comp_report.get('ok'), 'candidateCount': len(comp_report.get('candidates') or []),
            'selectedCandidateIndex': sel_idx, 'selectedGeometrySha256': gate_check['candidates'][sel_idx]['geometrySha256'],
            'planOk': json.loads((TRACK / 'plan_summary.json').read_text(encoding='utf-8')).get('ok'),
            'applyExitCode': apply_summary.get('exitCode'), 'applyProcessExitCode': apply_summary.get('processExitCode'),
            'applyOk': apply_summary.get('ok'), 'applyOutcome': apply_summary.get('outcome'), 'forceUsed': False,
            'applyVerificationOk': apply_summary.get('verificationOk'), 'saveOk': apply_summary.get('saveOk'),
            'persistenceNote': 'apply save.ok=True; after save doc.open refocus + sys.identity consistent + live Protel2 + sys.get_project_file export parsed with production _parse_archive',
            'lint': lint_summary,
            'lintUnscopedFullSchematicNetlist': lint_unscoped_summary,
            'offlineGateSelectedCandidate': {k: lay_entry[k] for k in ('hardViolationCount', 'grammarFindingCount', 's22Defects', 'minTextGap', 'labelsCount', 'crossings', 'bends')},
        },
        'gate2Connectivity': {
            'protel2Ok': protel_clean['ok'], 'protel2NetCountOK': protel_clean['netCountOK'], 'protel2NetCountExpected': protel_clean['netCountExpected'],
            'protel2PinPartitionOKCount': protel_clean['pinPartitionAllOK'], 'protel2PinCountExpected': protel_clean['pinCountExpected'],
            'protel2UniqueIdDesMatch': protel_clean['uniqueIdDesMatch'], 'protel2MultiNetPins': protel_clean['multiNetPins'],
            'protel2UnwiredExpectedPins': protel_clean['unwiredExpectedPins'], 'protel2NcTotal': protel_clean['ncTotal'],
            'protel2DistinctLiveGroups': protel_clean['distinctLiveGroups'],
            'negativeControlsAllExpectationsMet': nc_expectations_ok,
            'modelPinPartitionAllOK': (live_rb.get('modelAudit') or {}).get('pinPartitionAllOK'),
            'modelMatchedComponentCount': (live_rb.get('modelAudit') or {}).get('matchedComponentCount'),
            'crossNetCopperShortCount': len(cross_net_roots),
            'signalSingleCopperComponentByNet': signal_pure_copper,
        },
        's22LiveSvg': s22_live,
        'svgCopperAnalysis': copper_analysis,
        'svgOrthogonality': svg_orth,
        'titleBlockKeepout': keepout_check,
        'p44LiveDiagnostics': p44_report['liveFourDiagnostics'],
        'censusUnchangedSummary': {k: v for k, v in census_audit.items() if k != 'forbiddenPages'},
        'renderInfo': render_info,
        'gate3Visual': {
            'status': 'PENDING_INDEPENDENT_CRITIC',
            'note': '视觉自审/独立视觉待主代理独立上下文凭据；实现者不给自己签字（boardwise-draw §5B）。最终原生 PNG 与 SVG 已保存供主代理亲看和独立 critic 复算。',
        },
    }
    write_json(TRACK / 'post_audit.json', post_audit)

    print('PROTEL clean ok:', protel_clean['ok'], str(protel_clean['pinPartitionAllOK']) + '/' + str(protel_clean['pinCountExpected']), 'uniqueIdDesMatch:', protel_clean['uniqueIdDesMatch'])
    print('NEG CONTROLS allExpectationsMet:', nc_expectations_ok, [(r['label'], r['exitCode'], r['ok']) for r in nc_rows])
    print('LINT:', lint_summary['counts'], 'skipped:', lint_summary['skipped'], 'exit:', lint_summary['exitCode'])
    print('S22 live SVG:', s22_live['passCount'], '/', s22_live['pinCount'], 'allOK:', s22_live['allOK'], 'defects:', s22_defects_all)
    print('COPPER crossNetShort:', len(cross_net_roots), 'signalPureCopper:', signal_pure_copper, 'nonOrtho:', non_orth, 'crossSites:', len(cross_sites))
    print('MODEL pinPartitionAllOK:', post_audit['gate2Connectivity']['modelPinPartitionAllOK'], 'keepoutHits:', len(keepout_hits))
    print('CENSUS fingerprintsUnchanged:', post_audit['censusUnchangedSummary'].get('allForbiddenModelFingerprintsUnchanged'), 'compUnchanged:', post_audit['censusUnchangedSummary'].get('allForbiddenComponentCountsUnchanged'))
    print('P44 quick:', json.dumps({'P1_R1_1_to_U1_3': p1_diag['R1_1_to_U1_3_pin_tip_euclid'], 'P3_OUT': [p3_diag['OUT_drawn_path_between_pins'], p3_diag['OUT_manhattan_between_pins']], 'P3_MID': [p3_diag['MID_drawn_path_between_pins'], p3_diag['MID_manhattan_between_pins']], 'P4_span': [p4_diag['originSpanX'], p4_diag['originSpanY']]}, ensure_ascii=False))
if __name__ == '__main__':
    main()
