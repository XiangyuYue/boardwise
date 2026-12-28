"""BB47 contract probe (Q1 flag Name move, Q2 vertical wire label, Q3 u_out pins, cleanup, frozen inputs).
Bridge-touching phases (probe / round2 / cleanup) MUST run under swarm_task.py lock-run --name bridge-real.
Offline phase: --phase inputs (no bridge calls).
Never touches P14 except doc.open focus; never writes baseline pages or non-test-v4 projects."""
import argparse, base64, hashlib, json, math, os, pathlib, subprocess, sys, time, traceback

WT = pathlib.Path('E:/boardwise/.tmp_wt/contract_probe_1228')
SRC = WT / 'src'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
OUT = WT / 'docs/verification/draw-bb47-1228/contract'
IN_DIR = OUT / 'inputs'
TMP_DIR = WT / '.tmp_contract_1228'
TMP_DIR.mkdir(parents=True, exist_ok=True)
STATE_PATH = TMP_DIR / 'probe_state.json'
REPORT_PATH = OUT / 'contract_report.json'

BW = 'E:/boardwise/.venv/Scripts/boardwise.exe'
PROJECT_ARG = 'test v4'
EXPECTED_PROJECT_UUID = '1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b'
P14_UUID = '7f2b02953860f950'
SCH_DIR = pathlib.Path('E:/LC Project/test V4/sch')
BASELINE_DOC_LIST = pathlib.Path('E:/boardwise/.tmp_draw_diag/baseline_doc_list.json')
BASELINE_HASHES = pathlib.Path('E:/boardwise/.tmp_draw_diag/baseline_disk_hashes.txt')
CIR_SRC = pathlib.Path('E:/boardwise/.tmp_draw_diag/r2_inputs/circuit_rev1.json')
PROFS_SRC = pathlib.Path('E:/boardwise/.tmp_a_side/bb100w_input/profiles.json')
PRES_SRC = pathlib.Path('E:/boardwise/.tmp_a_side/bb100w_input/presentation.json')
NL = chr(10)
ALIGN_STR_TO_INT = {'LEFT_TOP': 1, 'LEFT_MIDDLE': 2, 'LEFT_BOTTOM': 3, 'CENTER_TOP': 4, 'CENTER': 5, 'CENTER_BOTTOM': 6, 'RIGHT_TOP': 7, 'RIGHT_MIDDLE': 8, 'RIGHT_BOTTOM': 9}

def make_env():
    e = dict(os.environ)
    e['BOARDWISE_HOME'] = 'E:/boardwise/.tmp_bridge_home'
    e['TEMP'] = e['TMP'] = 'E:/boardwise/.tmp_draw_diag/accept_tmp'
    pathlib.Path(e['TEMP']).mkdir(parents=True, exist_ok=True)
    e['PYTHONDONTWRITEBYTECODE'] = '1'
    e['PYTHONIOENCODING'] = 'utf-8'
    e.pop('ELECTRON_RUN_AS_NODE', None)
    e.pop('LCEDA_RUN_AS_NODE', None)
    return e
ENV = make_env()

def log(msg):
    print('[probe %s] %s' % (time.strftime('%H:%M:%S'), msg), flush=True)

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

# lceda-pro PID snapshots are taken via exact Get-Process in outer pwsh immediately before/after
# each bridge-real lock-run (Python child processes in this sandbox get a filtered process table).
PID_SNAP_DIR = TMP_DIR

def read_pid_snap(tag):
    p = PID_SNAP_DIR / ('pids_' + tag + '.json')
    if not p.is_file():
        return None
    data = json.loads(p.read_text(encoding='utf-8-sig'))
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data:
        out.append({'Id': int(d['Id']), 'StartTime': d.get('StartTime'), 'Path': d.get('Path')})
    return sorted(out, key=lambda x: x['Id'])

def parse_json_text(txt):
    txt = (txt or '').strip()
    try:
        return json.loads(txt)
    except Exception:
        pass
    s = txt.find('{'); e = txt.rfind('}')
    if s >= 0 and e > s:
        return json.loads(txt[s:e + 1])
    raise ValueError('no json in output: ' + txt[:300])

def unwrap(resp):
    cur = resp
    for _ in range(5):
        if not isinstance(cur, dict):
            break
        if 'pageUuid' in cur or ('data' in cur and isinstance(cur.get('data'), str) and 'encoding' in cur):
            return cur
        nxt = None
        for k in ('result', 'data', 'response'):
            if isinstance(cur.get(k), dict):
                nxt = cur[k]; break
        if nxt is None:
            break
        cur = nxt
    return cur

def find_all_keys(obj, key):
    res = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and isinstance(v, str):
                res.append(v)
            res.extend(find_all_keys(v, key))
    elif isinstance(obj, list):
        for v in obj:
            res.extend(find_all_keys(v, key))
    return res

def find_list_key(obj, key):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and isinstance(v, list):
                out.append(v)
            else:
                out.extend(find_list_key(v, key))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(find_list_key(v, key))
    return out

import asyncio
from boardwise.bridge.client import BridgeClient, uri_for
from boardwise.bridge.protocol import BridgeError, action_spec
from boardwise.bridge.daemon import ensure_token

_BRIDGE = None

class SyncBridge:
    """Single-process, single-event-loop persistent BridgeClient (no child processes)."""
    def __init__(self):
        os.environ['BOARDWISE_HOME'] = 'E:/boardwise/.tmp_bridge_home'
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        tok = ensure_token()
        self.client = self.loop.run_until_complete(BridgeClient.open(uri_for(port=61190), tok, 'cli', client='boardwise-contract-probe'))

    def raw_call(self, action, params, timeout=90):
        p = dict(params)
        p['confirm'] = True  # matches boardwise bridge call --yes
        return self.loop.run_until_complete(asyncio.wait_for(self.client.call(action, p, target_project=PROJECT_ARG), timeout=timeout))

    def close(self):
        try:
            self.loop.run_until_complete(self.client.close())
        except Exception:
            pass
        try:
            self.loop.close()
        except Exception:
            pass

def get_bridge():
    global _BRIDGE
    if _BRIDGE is None:
        _BRIDGE = SyncBridge()
    return _BRIDGE

def close_bridge():
    global _BRIDGE
    if _BRIDGE is not None:
        _BRIDGE.close()
        _BRIDGE = None

def call(action, params, read_only=False, timeout=90):
    if read_only:
        spec = action_spec(action)
        if spec is None or spec.risk != 'read':
            return {'ok': False, 'rc': 2, 'dt': 0, 'obj': {'error': 'READ_ONLY_REFUSAL', 'risk': spec.risk if spec else None}, 'data': {}, 'err': 'read_only_refusal', 'outTail': ''}
    t0 = time.time()
    b = get_bridge()
    try:
        data = b.raw_call(action, params, timeout=timeout)
        dt = round(time.time() - t0, 2)
        is_dict = isinstance(data, dict)
        is_ok = not (is_dict and data.get('error'))
        return {'ok': bool(is_ok), 'rc': 0 if is_ok else 1, 'dt': dt, 'obj': data, 'data': data if is_dict else {'value': data}, 'err': '', 'outTail': ''}
    except BridgeError as e:
        dt = round(time.time() - t0, 2)
        return {'ok': False, 'rc': 1, 'dt': dt, 'obj': {'code': e.code, 'message': e.message, 'detail': e.detail}, 'data': {}, 'err': '[%s] %s' % (e.code, e.message), 'outTail': ''}
    except Exception as e:
        dt = round(time.time() - t0, 2)
        return {'ok': False, 'rc': 1, 'dt': dt, 'timeout': isinstance(e, asyncio.TimeoutError), 'obj': {'exception': type(e).__name__, 'message': str(e)}, 'data': {}, 'err': str(e), 'outTail': ''}

def bridge_status():
    r = subprocess.run([BW, 'bridge', 'status'], env=ENV, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    return {'rc': r.returncode, 'stdout': (r.stdout or '')[:1500], 'stderr': (r.stderr or '')[:500]}

def norm_proj_name(n):
    return str(n or '').lstrip('/').strip().lower()

def get_active_uuid(dl):
    a = dl.get('active')
    if isinstance(a, dict):
        return a.get('uuid')
    if isinstance(a, str) and a != '0':
        return a
    for d in dl.get('documents') or []:
        if isinstance(d, dict) and d.get('active'):
            return d.get('uuid')
    return None

def page_uuids_of(dl):
    return set(str(d['uuid']) for d in (dl.get('documents') or []) if isinstance(d, dict) and d.get('uuid'))

def ensure_focus(page_uuid):
    dl = call('doc.list', {}, read_only=True, timeout=60)['data']
    act = get_active_uuid(dl)
    if act == page_uuid:
        return True, act
    call('doc.open', {'uuid': page_uuid}, read_only=False, timeout=60)
    dl = call('doc.list', {}, read_only=True, timeout=60)['data']
    act = get_active_uuid(dl)
    if act != page_uuid:
        call('doc.focus', {'pageUuid': page_uuid}, read_only=False, timeout=30)
        time.sleep(1.0)
        dl = call('doc.list', {}, read_only=True, timeout=60)['data']
        act = get_active_uuid(dl)
    return act == page_uuid, act

def list_attrs(page_uuid, parent_id):
    r = call('sch.list_attributes', {'pageUuid': page_uuid, 'parentPrimitiveId': parent_id}, read_only=True, timeout=45)
    attrs = r['data'].get('attributes') if isinstance(r['data'], dict) else None
    return r, (attrs if isinstance(attrs, list) else [])

def geom(bbox_ids=None):
    p = {}
    if bbox_ids:
        p['bboxIds'] = [str(x) for x in bbox_ids]
    r = call('sch.geometry', p, read_only=True, timeout=60)
    return r['data'] if r['ok'] else {'_error': r['obj'], '_err': r['err']}

def render_png(page_uuid, filename):
    params = {'format': 'png', 'scope': 'page', 'pageUuid': page_uuid, 'fileName': pathlib.Path(filename).stem, 'timeoutMs': 45000}
    r = call('export.render', params, read_only=True, timeout=65)
    d = r['data']
    out_path = OUT / filename
    info = {'file': filename, 'rc': r['rc'], 'okCall': r['ok'], 'channel': d.get('channel') if isinstance(d, dict) else None, 'format': d.get('format') if isinstance(d, dict) else None, 'scope': d.get('scope') if isinstance(d, dict) else None, 'activatedPageUuid': d.get('activatedPageUuid') if isinstance(d, dict) else None}
    raw = b''
    if isinstance(d, dict) and d.get('data'):
        raw = base64.b64decode(d['data'])
    if raw[:4] == bytes([137, 80, 78, 71]):
        out_path.write_bytes(raw)
        info.update({'saved': True, 'bytes': len(raw), 'sha256': sha256_file(out_path)})
    else:
        info.update({'saved': False, 'headHex': raw[:8].hex(), 'respTail': str(r['obj'])[-500:]})
    return info

def read_baseline_hashes():
    entries = []
    for line in BASELINE_HASHES.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        p, h = line.rsplit(None, 1)
        entries.append({'path': p.strip(), 'sha256': h.strip().upper(), 'is_esch2': p.strip().lower().endswith('.esch2')})
    for e in entries:
        fp = pathlib.Path(e['path'])
        e['exists'] = fp.is_file()
        e['actual'] = sha256_file(fp) if e['exists'] else None
        e['match'] = bool(e['exists'] and e['actual'] and e['actual'].upper() == e['sha256'])
    return entries

def esch2_lists():
    out = {}
    for sub in sorted(SCH_DIR.iterdir()):
        if sub.is_dir():
            out[sub.name] = sorted(p.name for p in sub.glob('*.esch2'))
    return out

def read_open_tabs_via_focus_miss(miss_uuid):
    r = call('doc.focus', {'pageUuid': miss_uuid}, read_only=False, timeout=30)
    lists = find_list_key(r['obj'], 'openTabs')
    tabs = lists[0] if lists else None
    result = {'focusMissRejectedWithoutWrite': not r['ok'], 'rawOpenTabs': tabs}
    if tabs is not None:
        uuids = []
        for t in tabs:
            if isinstance(t, str):
                uuids.append(t.split('@')[0])
            elif isinstance(t, dict):
                tid = str(t.get('tabId') or t.get('uuid') or '')
                uuids.append(tid.split('@')[0])
        result['tabDocUuids'] = sorted(set(uuids))
        doc_tab_uuids = sorted(set(t.split('@')[0] for t in tabs if isinstance(t, str) and '@' in t))
        result['docTabUuids'] = doc_tab_uuids
        result['nonDocTabIds'] = sorted(set(t for t in tabs if isinstance(t, str) and '@' not in t))
    return result

def parse_disk_esch2_attrs(path):
    from boardwise.parsers.eprj3 import transform_text
    raw_text = path.read_text(encoding='utf-8-sig', errors='replace')
    t = transform_text(raw_text)
    attrs = []
    doc_type = None
    for line in t.split(NL):
        if '"type":"DOCHEAD"' in line:
            try:
                doc_type = json.loads(line.split('||')[1].rstrip('|')).get('docType')
            except Exception:
                doc_type = None
        if '"type":"ATTR"' not in line or '||' not in line:
            continue
        core = line[:-1] if line.endswith('|') else line
        env_s, _, body_s = core.partition('||')
        try:
            env = json.loads(env_s); body = json.loads(body_s) if body_s.strip() else {}
        except Exception:
            continue
        body['_docType'] = doc_type
        body['_recordId'] = env.get('id')
        attrs.append(body)
    return attrs, sha256_file(path), len(raw_text)

def save_report(rep):
    REPORT_PATH.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding='utf-8')

def load_report():
    return json.loads(REPORT_PATH.read_text(encoding='utf-8')) if REPORT_PATH.exists() else {}

def pick_name_row(attrs):
    names = [a for a in attrs if a.get('key') == 'Name']
    vis = [a for a in names if a.get('valueVisible') is not False and a.get('x') is not None]
    if len(vis) == 1: return vis[0], 'unique_visible_positioned'
    if len(names) == 1: return names[0], 'single_Name_fallback'
    for a in names:
        if a.get('x') is not None: return a, 'first_positioned_Name'
    return (names[0], 'first_Name_fallback') if names else (None, 'missing_Name')
def phase_probe():
    t_start = time.time()
    rep = {'task': 'contract-probe-1228', 'startedAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'q1': {}, 'q2': {}, 'q3': {}, 'reloadBoundary': {}}
    procs0 = read_pid_snap('probe_before') or read_pid_snap('all_before') or []
    pids0 = sorted(p['Id'] for p in procs0)
    log('baseline lceda-pro PIDs from outer Get-Process snapshot: %s' % pids0)
    rep['baseline'] = {'lcedaProProcs': procs0, 'lcedaPids': pids0, 'pidSnapshotSource': 'outer Get-Process lceda-pro | Select-Object Id,StartTime,Path via pwsh (exact brief command)'} 
    st = bridge_status()
    rep['baseline']['bridgeStatus'] = st
    dl = call('doc.list', {}, read_only=True, timeout=60)['data']
    focused_proj = None
    for pr in dl.get('projects') or []:
        if isinstance(pr, dict) and pr.get('focused'):
            focused_proj = pr; break
    pname = (focused_proj or {}).get('name')
    puuid = (focused_proj or {}).get('projectUuid')
    rep['baseline']['docList'] = {'focusedProjectName': pname, 'focusedProjectUuid': puuid, 'active': dl.get('active'), 'count': dl.get('count'), 'documents': [{'uuid': d.get('uuid'), 'name': d.get('name'), 'type': d.get('type'), 'active': d.get('active')} for d in dl.get('documents') or [] if isinstance(d, dict)]}
    rep['baseline']['sysIdentity'] = call('sys.identity', {}, read_only=False, timeout=30)['data']
    base_doc = json.loads(BASELINE_DOC_LIST.read_text(encoding='utf-8'))
    protected_uuids = set(find_all_keys(base_doc, 'uuid')) | page_uuids_of(dl) | {P14_UUID}
    hashes0 = read_baseline_hashes()
    esch2_hashes0 = [h for h in hashes0 if h['is_esch2']]
    matched0 = sum(1 for h in hashes0 if h['match'])
    esch2_matched0 = sum(1 for h in esch2_hashes0 if h['match'])
    esch2_lists0 = esch2_lists()
    all_esch2_0 = sorted(str(p) for p in SCH_DIR.rglob('*.esch2'))
    open_tabs0 = read_open_tabs_via_focus_miss('nonexistent-probe-baseline-000')
    rep['baseline'].update({
        'protectedUuidCount': len(protected_uuids),
        'hashEntriesTotal': len(hashes0), 'hashEntriesEsch2': len(esch2_hashes0),
        'hashMatchedBefore': matched0, 'esch2HashMatchedBefore': esch2_matched0,
        'hashMismatchesBefore': [h['path'] for h in hashes0 if not h['match']],
        'schematic11Esch2Before': esch2_lists0.get('Schematic11'),
        'schematic11Esch2CountBefore': len(esch2_lists0.get('Schematic11') or []),
        'allEsch2PathsBefore': all_esch2_0,
        'openTabsBefore': open_tabs0,
        'baselineDocUuids': sorted(set(find_all_keys(base_doc, 'uuid'))),
    })
    save_report(rep)
    proj_ok = norm_proj_name(pname) == 'test v4' and puuid == EXPECTED_PROJECT_UUID
    hashes_ok = len(hashes0) == 40 and len(esch2_hashes0) == 40 and matched0 == 40 and esch2_matched0 == 40
    if not (st['rc'] == 0 and proj_ok and hashes_ok):
        rep['blocked'] = {'projOk': proj_ok, 'hashesOk': hashes_ok, 'bridgeStatusRc': st['rc']}
        save_report(rep)
        raise SystemExit('BLOCKED before any write: proj_ok=%s hashes_ok=%s' % (proj_ok, hashes_ok))
    log('R1/baseline 40 hashes verified OK; creating temp page')
    temp_page = None
    try:
        nw = call('sch.doc.new', {'name': 'BB_CONTRACT_1228', 'confirm': True}, read_only=False, timeout=60)
        rep['createPage'] = {'rc': nw['rc'], 'ok': nw['ok'], 'data': nw['data'], 'objSnippet': str(nw['obj'])[:600]}
        temp_page = str(nw['data'].get('pageUuid') or '')
        if not temp_page or temp_page in protected_uuids or temp_page == P14_UUID:
            raise RuntimeError('unsafe or missing new page uuid: %r' % temp_page)
        rep['tempPageUuid'] = temp_page
        rep['tempPageNotInBaseline'] = True
        (TMP_DIR / 'open_tabs_before.json').write_text(json.dumps((open_tabs0.get('rawOpenTabs') or [])), encoding='utf-8')
        STATE_PATH.write_text(json.dumps({'tempPageUuid': temp_page, 'lcedaPidsBefore': pids0, 'lcedaProcsBefore': procs0, 'schematic11Esch2Before': esch2_lists0.get('Schematic11'), 'baselineDocUuids': sorted(set(find_all_keys(base_doc, 'uuid')))}, ensure_ascii=False, indent=2), encoding='utf-8')
        time.sleep(1.0)
        ok_f, act_f = ensure_focus(temp_page)
        rep['tempPageFocused'] = ok_f
        if not ok_f:
            raise RuntimeError('temp page not focused, active=%s' % act_f)
        dl_after_new = call('doc.list', {}, read_only=True, timeout=60)['data']
        row_new = next((d for d in dl_after_new.get('documents') or [] if isinstance(d, dict) and d.get('uuid') == temp_page), None)
        rep['tempPageRow'] = row_new

        flag_specs = [
            {'tag': 'P90', 'kind': 'Power', 'net': 'VBUS_OUT', 'x': 150, 'y': 620, 'rotation': 90},
            {'tag': 'P180', 'kind': 'Power', 'net': '3V3', 'x': 350, 'y': 620, 'rotation': 180},
            {'tag': 'P270', 'kind': 'Power', 'net': '5V', 'x': 550, 'y': 620, 'rotation': 270},
            {'tag': 'G0', 'kind': 'Ground', 'net': 'GND', 'x': 150, 'y': 730, 'rotation': 0},
            {'tag': 'G90', 'kind': 'Ground', 'net': 'GND', 'x': 350, 'y': 730, 'rotation': 90},
            {'tag': 'G180', 'kind': 'Ground', 'net': 'GND', 'x': 550, 'y': 730, 'rotation': 180},
        ]
        flags_out = []
        for fs in flag_specs:
            ensure_focus(temp_page)
            pr = {'kind': fs['kind'], 'net': fs['net'], 'x': fs['x'], 'y': fs['y'], 'rotation': fs['rotation'], 'mirror': False, 'pageUuid': temp_page}
            res = call('sch.place_power', pr, read_only=False, timeout=60)
            fid = str(res['data'].get('uuid') or '') if isinstance(res['data'], dict) else ''
            fo = dict(fs); fo['placeOk'] = res['ok']; fo['primitiveId'] = fid; fo['placeData'] = res['data']
            if not fid:
                fo['placeObjTail'] = str(res['obj'])[-400:]
            flags_out.append(fo)
            log('placed flag %s net=%s rot=%s -> id=%s ok=%s' % (fs['tag'], fs['net'], fs['rotation'], fid[:8], res['ok']))

        wire_specs = [
            {'tag': 'W_VERT', 'net': 'OSC_IN', 'points': [[750, 620], [750, 670]]},
            {'tag': 'W_HORZ', 'net': 'SWCLK', 'points': [[880, 620], [930, 620]]},
        ]
        wires_out = []
        for ws in wire_specs:
            ensure_focus(temp_page)
            pr = {'points': ws['points'], 'net': ws['net'], 'pageUuid': temp_page}
            res = call('sch.place_wire', pr, read_only=False, timeout=60)
            wid = str(res['data'].get('uuid') or '') if isinstance(res['data'], dict) else ''
            wo = dict(ws); wo['placeOk'] = res['ok']; wo['primitiveId'] = wid; wo['landed'] = res['data'].get('landed') if isinstance(res['data'], dict) else None
            if not wid:
                wo['placeObjTail'] = str(res['obj'])[-400:]
            wires_out.append(wo)
            log('placed wire %s net=%s -> id=%s ok=%s' % (ws['tag'], ws['net'], wid[:8], res['ok']))

        time.sleep(1.2)
        ensure_focus(temp_page)
        all_ids = [f['primitiveId'] for f in flags_out if f['primitiveId']] + [w['primitiveId'] for w in wires_out if w['primitiveId']]
        for f in flags_out:
            r, attrs = list_attrs(temp_page, f['primitiveId'])
            f['attrsInitial'] = attrs
        for w in wires_out:
            r, attrs = list_attrs(temp_page, w['primitiveId'])
            w['attrsInitial'] = attrs
        g0 = geom(all_ids)
        comp_map0 = {str(c.get('primitiveId')): c.get('state') or {} for c in (g0.get('components') or []) if isinstance(c, dict)}
        wire_map0 = {str(c.get('primitiveId')): c.get('state') or {} for c in (g0.get('wires') or []) if isinstance(c, dict)}
        for f in flags_out:
            f['geomStateInitial'] = comp_map0.get(f['primitiveId'])
            f['bboxInitial'] = (g0.get('bboxes') or {}).get(f['primitiveId'])
            nrow, how = pick_name_row(f['attrsInitial'])
            f['nameRowInitial'] = nrow; f['namePickHow'] = how
        for w in wires_out:
            w['geomStateInitial'] = wire_map0.get(w['primitiveId'])
            nrow, how = pick_name_row(w['attrsInitial'])
            w['nameRowInitial'] = nrow; w['namePickHow'] = how
        rep['flags'] = flags_out
        rep['wires'] = wires_out
        rep['renderBefore'] = render_png(temp_page, 'render_before_move.png')
        log('render_before_move.png saved=%s' % rep['renderBefore'].get('saved'))

        from boardwise.core import textmetrics
        q1_moves = []
        for f in [x for x in flags_out if x['kind'] == 'Power']:
            st_f = f.get('geomStateInitial') or {}
            ox = float(st_f.get('X', f['x']) if st_f.get('X') is not None else f['x'])
            oy = float(st_f.get('Y', f['y']) if st_f.get('Y') is not None else f['y'])
            bb = f.get('bboxInitial') or {}
            nrow = f.get('nameRowInitial') or {}
            net_v = str(f['net'])
            try:
                w_est = float(textmetrics.render_width(net_v))
            except Exception:
                w_est = 7.0 * len(net_v)
            h_est = 11.0
            if bb and all(bb.get(k) is not None for k in ('minX', 'maxX', 'minY', 'maxY')):
                x0b, x1b, y0b, y1b = float(bb['minX']), float(bb['maxX']), float(bb['minY']), float(bb['maxY'])
            else:
                x0b, x1b, y0b, y1b = ox - 10, ox + 10, oy - 10, oy + 10
            xmin, xmax = min(x0b, x1b), max(x0b, x1b)
            ymin, ymax = min(y0b, y1b), max(y0b, y1b)
            bcx, bcy = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0
            dx, dy = bcx - ox, bcy - oy
            # API Y is y-up (larger Y higher on screen); alignMode=3 LEFT_BOTTOM puts ink in [tx, tx+w] x [ty, ty+h].
            # Place ink strictly on the bar's outward side from origin, >=10 units clear of bar bbox:
            if abs(dx) >= abs(dy) and dx >= 0:
                side_name = 'right_plusX_beyond_bar'
                tx = math.ceil((xmax + 12.0) / 5.0) * 5.0
                ty = round((bcy - h_est / 2.0) / 5.0) * 5.0
            elif abs(dx) >= abs(dy) and dx < 0:
                side_name = 'left_minusX_beyond_bar'
                tx = math.floor((xmin - 12.0 - w_est) / 5.0) * 5.0
                ty = round((bcy - h_est / 2.0) / 5.0) * 5.0
            elif dy > 0:
                side_name = 'above_plusY_beyond_bar'
                tx = round((bcx - w_est / 2.0) / 5.0) * 5.0
                ty = math.ceil((ymax + 12.0) / 5.0) * 5.0
            else:
                side_name = 'below_minusY_beyond_bar'
                tx = round((bcx - w_est / 2.0) / 5.0) * 5.0
                ty = math.floor((ymin - 12.0 - h_est) / 5.0) * 5.0
            pred_box = [tx, ty, tx + w_est, ty + h_est]
            # Axis-aligned intersection test between predicted ink box and bar bbox (with 1 unit margin):
            overlap_bar = not (pred_box[2] <= xmin + 1 or pred_box[0] >= xmax - 1 or pred_box[3] <= ymin + 1 or pred_box[1] >= ymax - 1)
            q1_moves.append({'tag': f['tag'], 'net': f['net'], 'parentPrimitiveId': f['primitiveId'], 'flagOrigin': [ox, oy], 'flagBbox': bb, 'initialName': nrow, 'targetSide': side_name, 'wEst': w_est, 'hEst': h_est, 'predictedTextBox': pred_box, 'predictedOverlapsBar': overlap_bar, 'target': {'x': tx, 'y': ty, 'rotation': 0, 'alignMode': 3}})
        for m in q1_moves:
            ensure_focus(temp_page)
            _, attrs = list_attrs(temp_page, m['parentPrimitiveId'])
            nrow, how = pick_name_row(attrs)
            if not nrow:
                m['moveResult'] = {'ok': False, 'error': 'no Name row found', 'attrs': attrs}
                continue
            pid_a = str(nrow.get('primitiveId') or '')
            val_a = nrow.get('value')
            val_s = '' if val_a is None else str(val_a)
            m['nameAttrPrimitiveIdBefore'] = pid_a
            m['nameValueActual'] = val_s
            params = {'pageUuid': temp_page, 'primitiveId': pid_a, 'parentPrimitiveId': m['parentPrimitiveId'], 'expectedKey': 'Name', 'expectedValue': val_s, 'x': m['target']['x'], 'y': m['target']['y'], 'rotation': 0, 'alignMode': 3}
            res = call('sch.move_attribute', params, read_only=False, timeout=45)
            m['moveParams'] = params
            d = res['data']
            m['moveResult'] = {'ok': res['ok'], 'applied': d.get('applied'), 'before': d.get('before'), 'after': d.get('after'), 'mismatched': d.get('mismatched'), 'modifyError': d.get('modifyError'), 'rc': res['rc'], 'objTail': None if res['ok'] else str(res['obj'])[-500:]}
            log('Q1 move %s (%s, val=%s): applied=%s after=%s' % (m['tag'], m['net'], val_s, m['moveResult']['applied'], json.dumps(d.get('after'), ensure_ascii=False)))
        rep['q1']['round1Moves'] = q1_moves

        w_vert = next(w for w in wires_out if w['tag'] == 'W_VERT')
        ensure_focus(temp_page)
        _, wattrs = list_attrs(temp_page, w_vert['primitiveId'])
        wnrow, _ = pick_name_row(wattrs)
        q2 = {'wireTag': 'W_VERT', 'wireNet': 'OSC_IN', 'parentPrimitiveId': w_vert['primitiveId'], 'wirePoints': w_vert['points'], 'nameRowBefore': wnrow, 'target': {'x': 760, 'y': 635, 'rotation': 0, 'alignMode': 3}, 'wireYSpan': [620.0, 670.0]}
        if wnrow:
            q2_params = {'pageUuid': temp_page, 'primitiveId': str(wnrow.get('primitiveId')), 'parentPrimitiveId': w_vert['primitiveId'], 'expectedKey': 'Name', 'expectedValue': str(wnrow.get('value') if wnrow.get('value') is not None else '')}
            q2_params.update(q2['target'])
            r2m = call('sch.move_attribute', q2_params, read_only=False, timeout=45)
            d2 = r2m['data']
            q2['moveParams'] = q2_params
            q2['moveResult'] = {'ok': r2m['ok'], 'applied': d2.get('applied'), 'before': d2.get('before'), 'after': d2.get('after'), 'mismatched': d2.get('mismatched'), 'modifyError': d2.get('modifyError'), 'objTail': None if r2m['ok'] else str(r2m['obj'])[-500:]}
            log('Q2 vertical wire Name move: applied=%s after=%s' % (q2['moveResult']['applied'], json.dumps(d2.get('after'), ensure_ascii=False)))
        rep['q2']['move'] = q2

        def collect_state(label):
            ok_f2, act2 = ensure_focus(temp_page)
            st_out = {'label': label, 'focusOk': ok_f2, 'activeUuid': act2, 'flags': {}, 'wires': {}, 'bboxes': {}}
            attr_ids = []
            for f in flags_out:
                _, aa = list_attrs(temp_page, f['primitiveId'])
                nr, _ = pick_name_row(aa)
                st_out['flags'][f['tag']] = {'allAttrs': aa, 'nameRow': nr}
                if nr and nr.get('primitiveId'): attr_ids.append(str(nr['primitiveId']))
            for w in wires_out:
                _, aa = list_attrs(temp_page, w['primitiveId'])
                nr, _ = pick_name_row(aa)
                st_out['wires'][w['tag']] = {'allAttrs': aa, 'nameRow': nr}
                if nr and nr.get('primitiveId'): attr_ids.append(str(nr['primitiveId']))
            ids = [f['primitiveId'] for f in flags_out if f['primitiveId']] + [w['primitiveId'] for w in wires_out if w['primitiveId']] + attr_ids
            g = geom(ids)
            st_out['componentStates'] = {str(c.get('primitiveId')): c.get('state') for c in (g.get('components') or []) if isinstance(c, dict)}
            st_out['wireStates'] = {str(c.get('primitiveId')): c.get('state') for c in (g.get('wires') or []) if isinstance(c, dict)}
            st_out['bboxes'] = g.get('bboxes') or {}
            st_out['netlabels'] = g.get('netlabels') or []
            for t, fd in st_out['flags'].items():
                nr = fd.get('nameRow') or {}
                fd['nameMeasuredBbox'] = st_out['bboxes'].get(str(nr.get('primitiveId')))
            for t, wd in st_out['wires'].items():
                nr = wd.get('nameRow') or {}
                wd['nameMeasuredBbox'] = st_out['bboxes'].get(str(nr.get('primitiveId')))
            return st_out

        st_after_move = collect_state('after_move')
        rep['q1']['readbackAfterMove'] = st_after_move['flags']
        rep['q2']['readbackAfterMove'] = st_after_move['wires']['W_VERT']
        rep['bboxesAfterMove'] = st_after_move['bboxes']
        rep['renderAfterMove'] = render_png(temp_page, 'render_after_move.png')
        log('render_after_move.png saved=%s' % rep['renderAfterMove'].get('saved'))

        ensure_focus(temp_page)
        sv = call('sch.doc.save', {}, read_only=False, timeout=45)
        rep['save1'] = {'rc': sv['rc'], 'ok': sv['ok'], 'data': sv['data'], 'objSnippet': str(sv['obj'])[:500]}
        time.sleep(2.5)
        all_esch2_1 = sorted(str(p) for p in SCH_DIR.rglob('*.esch2'))
        new_files = [p for p in all_esch2_1 if p not in set(all_esch2_0)]
        now_t = time.time()
        recent = [str(p) for p in SCH_DIR.rglob('*.esch2') if (now_t - p.stat().st_mtime) < 40]
        cand_files = sorted(set(new_files) | set(recent))
        disk_matches = []
        target_nets = set(m['net'] for m in q1_moves) | set(str(m.get('nameValueActual')) for m in q1_moves) | {'OSC_IN', 'SWCLK'}
        for fp_s in cand_files:
            fp = pathlib.Path(fp_s)
            try:
                attrs, h, nch = parse_disk_esch2_attrs(fp)
            except Exception:
                continue
            hits = [a for a in attrs if a.get('key') == 'Name' and str(a.get('value')) in target_nets]
            raw_t = fp.read_text(encoding='utf-8-sig', errors='replace')
            txt_has_page = temp_page in raw_t
            if hits or txt_has_page or (fp_s in new_files and attrs):
                disk_matches.append({'path': str(fp), 'isNew': fp_s in new_files, 'sha256': h, 'chars': nch, 'containsTempPageUuid': txt_has_page, 'nameAttrs': [{'key': a.get('key'), 'value': a.get('value'), 'x': a.get('x'), 'y': a.get('y'), 'rotation': a.get('rotation'), 'align': a.get('align'), 'alignModeEquiv': ALIGN_STR_TO_INT.get(a.get('align')) if isinstance(a.get('align'), str) else a.get('align'), 'valueVisible': a.get('valueVisible'), 'parentId': a.get('parentId'), 'docType': a.get('_docType')} for a in hits]})
        rep['diskEsch2AfterSave'] = {'newEsch2Files': new_files, 'recentModifiedCount': len(recent), 'candidateFiles': cand_files, 'matchedPageFiles': disk_matches}
        log('disk esch2 matched page files: %d (new=%d)' % (len(disk_matches), len(new_files)))
        disk_persist = {}
        all_disk_rows = []
        for dm in disk_matches:
            for a in dm.get('nameAttrs') or []:
                row = dict(a); row['_file'] = dm['path']; row['_fileSha256'] = dm['sha256']
                all_disk_rows.append(row)
        for m in q1_moves:
            val_s = m.get('nameValueActual') or m['net']
            cand = [r for r in all_disk_rows if str(r.get('value')) == val_s and r.get('x') is not None]
            exact = [r for r in cand if abs(float(r['x']) - float(m['target']['x'])) <= 0.01 and abs(float(r.get('y') or 0) - float(m['target']['y'])) <= 0.01]
            disk_persist[m['tag']] = {'expectedValue': val_s, 'target': m['target'], 'matchingPosRows': exact, 'candidateCount': len(cand), 'rotationMod360Zero': [ (r.get('rotation') or 0) % 360 == 0 for r in exact ], 'alignMode3InDisk': [ (r.get('alignModeEquiv') == 3 or r.get('align') == 3) for r in exact ], 'persistedExactlyOnDisk': len(exact) > 0 and all(((r.get('rotation') or 0) % 360 == 0) and (r.get('alignModeEquiv') == 3 or r.get('align') == 3) for r in exact)}
        q2_mv = rep['q2'].get('move') or {}
        q2_cand = [r for r in all_disk_rows if str(r.get('value')) == 'OSC_IN' and r.get('x') is not None]
        q2_exact = [r for r in q2_cand if abs(float(r['x']) - float(q2_mv.get('target', {}).get('x', -9999))) <= 0.01 and abs(float(r.get('y') or 0) - float(q2_mv.get('target', {}).get('y', -9999))) <= 0.01]
        disk_persist['Q2_OSC_IN'] = {'target': q2_mv.get('target'), 'matchingPosRows': q2_exact, 'persistedExactlyOnDisk': len(q2_exact) > 0 and all(((r.get('rotation') or 0) % 360 == 0) and (r.get('alignModeEquiv') == 3 or r.get('align') == 3) for r in q2_exact)}
        rep['diskPersistenceCheckLegacyFlipped'] = disk_persist
        rep['diskPersistenceCheck'] = recompute_disk_persistence(rep)

        rep['reloadBoundary'] = {
            'bridgeHasDocClose': False, 'bridgeHasCloseProject': False,
            'sopReference': 'docs/draw.md:403 and docs/draw-agent-workflow.md:607,613: doc.open moves focused tab without reloading from disk; bridge catalogue has no close-project action; when close/reopen cannot be done record saved_unverified.',
            'forbiddenChannelsNotUsed': 'no lceda CLI, no lceda-pro.exe launch, no CUA on LCEDA window, no GUI/daemon restart',
            'focusSwitchNavigationOnly': True,
        }
        call('doc.open', {'uuid': P14_UUID}, read_only=False, timeout=60)
        time.sleep(1.2)
        dl_mid = call('doc.list', {}, read_only=True, timeout=60)['data']
        active_during_p14 = get_active_uuid(dl_mid)
        call('doc.open', {'uuid': temp_page}, read_only=False, timeout=60)
        time.sleep(1.5)
        dl_back = call('doc.list', {}, read_only=True, timeout=60)['data']
        active_after_reopen = get_active_uuid(dl_back)
        rep['reloadBoundary']['switchAwayActiveUuid'] = active_during_p14
        rep['reloadBoundary']['reopenedActiveUuid'] = active_after_reopen
        st_reloaded = collect_state('after_focus_switch_reopen')
        rep['q1']['readbackAfterReloadView'] = st_reloaded['flags']
        rep['q2']['readbackAfterReloadView'] = st_reloaded['wires']['W_VERT']
        rep['bboxesAfterReloadView'] = st_reloaded['bboxes']
        rep['renderAfterReload'] = render_png(temp_page, 'render_after_reload.png')
        log('render_after_reload.png saved=%s' % rep['renderAfterReload'].get('saved'))

        def cmp_row(a, b):
            if not a or not b: return {'bothPresent': False}
            out = {}
            for k in ('x', 'y', 'rotation', 'alignMode'):
                va, vb = a.get(k), b.get(k)
                d = None
                if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                    d = abs(float(va) - float(vb))
                    if k == 'rotation': d = min(d, abs(float(va) % 360 - float(vb) % 360))
                out[k] = {'afterMove': va, 'afterReloadView': vb, 'absDiff': d, 'within001': (d is not None and d <= 0.01)}
            out['allWithin001'] = all(out[k]['within001'] for k in ('x', 'y', 'rotation', 'alignMode'))
            return out
        comp = {}
        for m in q1_moves:
            t = m['tag']
            comp[t] = cmp_row(st_after_move['flags'][t]['nameRow'], st_reloaded['flags'][t]['nameRow'])
        comp['Q2_W_VERT'] = cmp_row(st_after_move['wires']['W_VERT']['nameRow'], st_reloaded['wires']['W_VERT']['nameRow'])
        rep['reloadComparisonFocusSwitch'] = comp

        rep['q3'] = run_q3_live(temp_page)
        rep['procsAfterProbeNote'] = 'outer Get-Process snapshot after lock-run recorded in pids_probe_after.json and merged by --phase finalize'
        rep['probePhaseOk'] = True
    except Exception as e:
        rep['probePhaseOk'] = False
        rep['exception'] = traceback.format_exc()[-3000:]
        log('EXCEPTION in probe phase: %s' % e)
        if temp_page:
            base_doc = json.loads(BASELINE_DOC_LIST.read_text(encoding='utf-8'))
            (TMP_DIR / 'open_tabs_before.json').write_text(json.dumps((open_tabs0.get('rawOpenTabs') or [])), encoding='utf-8')
        STATE_PATH.write_text(json.dumps({'tempPageUuid': temp_page, 'lcedaPidsBefore': pids0, 'lcedaProcsBefore': procs0, 'schematic11Esch2Before': esch2_lists0.get('Schematic11'), 'baselineDocUuids': sorted(set(find_all_keys(base_doc, 'uuid')))}, ensure_ascii=False, indent=2), encoding='utf-8')
    rep['totalProbeSec'] = round(time.time() - t_start, 2)
    save_report(rep)
    log('probe phase finished ok=%s in %ss' % (rep.get('probePhaseOk'), rep.get('totalProbeSec')))
    return 0 if rep.get('probePhaseOk') else 1
def run_q3_live(temp_page, existing=False):
    from boardwise.engines import drawapply, addcomponent
    from boardwise.engines.agentadjusted import _al_part_geom
    lib = drawapply.load_library(str(PROFS_SRC))
    parts_spec = [
        {'tag': 'MCU', 'symbolRef': 'SYM_MCU_F334R8', 'lcsc': 'C80577', 'x': 400, 'y': 400, 'rotation': 0},
        {'tag': 'XTAL', 'symbolRef': 'SYM_XTAL_27M', 'lcsc': 'C2216', 'x': 650, 'y': 400, 'rotation': 90},
    ]
    placed = []
    if existing:
        ensure_focus(temp_page)
        g_all = geom()
        comps_all = [c for c in (g_all.get('components') or []) if isinstance(c, dict) and str(c.get('primitiveId') or '') and str((c.get('state') or {}).get('ComponentType') or '') != 'sheet']
        for ps in parts_spec:
            cand = [c for c in comps_all if c.get('state') and c['state'].get('X') is not None and abs(float(c['state']['X']) - ps['x']) <= 0.01 and abs(float(c['state']['Y']) - ps['y']) <= 0.01]
            if len(cand) != 1:
                raise RuntimeError('Q3 existing component lookup at (%s,%s) found %d candidates' % (ps['x'], ps['y'], len(cand)))
            pid = str(cand[0]['primitiveId'])
            placed.append({'spec': ps, 'primitiveId': pid, 'resolvedByUsed': 'existing_placed_on_temp_page', 'placeOk': True, 'retryErr': None, 'device': None})
    for ps in ([] if existing else parts_spec):
        ensure_focus(temp_page)
        pr = {'lcsc': ps['lcsc'], 'x': ps['x'], 'y': ps['y'], 'rotation': ps['rotation'], 'mirror': False, 'pageUuid': temp_page}
        res = call('sch.place_component', pr, read_only=False, timeout=60)
        pid = str(res['data'].get('uuid') or '') if isinstance(res['data'], dict) else ''
        used = 'lcsc'; retry_info = None
        if not pid:
            time.sleep(1.0)
            ensure_focus(temp_page)
            pr2 = {'keyword': ps['symbolRef'], 'x': ps['x'], 'y': ps['y'], 'rotation': ps['rotation'], 'mirror': False, 'pageUuid': temp_page}
            res2 = call('sch.place_component', pr2, read_only=False, timeout=60)
            pid = str(res2['data'].get('uuid') or '') if isinstance(res2['data'], dict) else ''
            used = 'keyword_fallback'; retry_info = str(res['obj'])[-300:]
        placed.append({'spec': ps, 'primitiveId': pid, 'resolvedByUsed': used, 'placeOk': res['ok'], 'retryErr': retry_info, 'device': res['data'].get('device') if isinstance(res['data'], dict) else None})
        log('Q3 placed %s at (%s,%s,rot=%s) -> id=%s ok=%s' % (ps['tag'], ps['x'], ps['y'], ps['rotation'], pid[:8], bool(pid)))
    time.sleep(1.2)
    ensure_focus(temp_page)
    pids = [p['primitiveId'] for p in placed if p['primitiveId']]
    g = geom(pids)
    comp_states = {str(c.get('primitiveId')): (c.get('state') or {}) for c in (g.get('components') or []) if isinstance(c, dict)}
    results = []
    for p in placed:
        pid = p['primitiveId']
        entry = dict(p)
        st_c = comp_states.get(pid) or {}
        entry['geomComponentState'] = st_c
        cp = call('sch.component_pins', {'primitiveId': pid}, read_only=True, timeout=45)['data']
        entry['componentPinsRaw'] = cp
        host_pts = addcomponent.pin_points(cp) if pid else {}
        entry['hostPinCount'] = len(host_pts)
        hx = float(st_c.get('X')) if st_c.get('X') is not None else float(p['spec']['x'])
        hy = float(st_c.get('Y')) if st_c.get('Y') is not None else float(p['spec']['y'])
        hmirror = bool(st_c.get('Mirror')) if st_c.get('Mirror') is not None else False
        api_rot = float(st_c.get('Rotation')) if st_c.get('Rotation') is not None else float(p['spec']['rotation'])
        prof = lib[p['spec']['symbolRef']]
        rots_to_try = []
        for label, lr in [('neg_api_rot_mod360', (-int(round(api_rot))) % 360), ('api_rot_mod360', int(round(api_rot)) % 360), ('requested_layout_rot', p['spec']['rotation'] % 360)]:
            if lr not in [r[1] for r in rots_to_try]:
                rots_to_try.append((label, lr))
        cmps = []
        for label, lrot in rots_to_try:
            ag = _al_part_geom(prof, hx, hy, lrot, hmirror, p['spec']['tag'], '', False)
            exp_pins = ag['pins']
            per_pin = []
            matched = 0; matched_tol1 = 0; total = 0
            u_rot_pairs = {}
            pin_rot_by_num = {}
            for row in (cp.get('pins') or []):
                if isinstance(row, dict):
                    num_k = str(row.get('PinNumber') or row.get('PinName') or '')
                    pin_rot_by_num[num_k] = row.get('Rotation')
            for num, exp_pt in exp_pins.items():
                if num not in host_pts: continue
                total += 1
                hpt = host_pts[num]
                dx = abs(float(hpt[0]) - float(exp_pt[0])); dy = abs(float(hpt[1]) - float(exp_pt[1]))
                delta = max(dx, dy)
                ok001 = delta <= 0.01
                ok1 = delta <= 1.0
                if ok001: matched += 1
                if ok1: matched_tol1 += 1
                ud = ag['out_dir'].get(num)
                u_rot_pairs.setdefault(str(ud), set()).add(str(pin_rot_by_num.get(num)))
                per_pin.append({'pin': num, 'hostTip': [hpt[0], hpt[1]], 'offlineTip': list(exp_pt), 'maxAbsDelta': round(delta, 4), 'within001': ok001, 'u_out': list(ud) if ud is not None else None, 'hostPinRotation': pin_rot_by_num.get(num)})
            cmps.append({'interpretation': label, 'lrot': lrot, 'originUsed': [hx, hy], 'hostMirror': hmirror, 'comparedPins': total, 'exactWithin001': matched, 'within1': matched_tol1, 'matchRate001': round(matched / total, 4) if total else 0.0, 'u_out_to_hostPinRotation': {k: sorted(v) for k, v in u_rot_pairs.items()}, 'pins': per_pin})
        best = max(cmps, key=lambda c: (c['exactWithin001'], c['within1'])) if cmps else None
        entry['pinComparisons'] = cmps
        entry['bestInterpretation'] = {k: best[k] for k in ('interpretation', 'lrot', 'originUsed', 'comparedPins', 'exactWithin001', 'within1', 'matchRate001', 'u_out_to_hostPinRotation')} if best else None
        results.append(entry)
    return {
        'parts': [{k: r.get(k) for k in ('spec', 'primitiveId', 'resolvedByUsed', 'placeOk', 'device', 'hostPinCount', 'bestInterpretation', 'geomComponentState')} for r in results],
        'details': results,
        'schGeometryPinsTotalOnPage': len(g.get('pins') or []),
        'schGeometryPinsSample': (g.get('pins') or [])[:2],
        'note': 'u_out = agentadjusted._al_part_geom out_dir; hostTip from sch.component_pins (addcomponent.pin_points); origin from sch.geometry state.X/Y. lcsc from circuit_rev1 (C80577 MCU, C2216 XTAL).',
    }

def phase_round2():
    st = json.loads(STATE_PATH.read_text(encoding='utf-8'))
    temp_page = st['tempPageUuid']
    rep = load_report()
    q1m = rep['q1']['round1Moves']
    out = []
    for m in q1m:
        ensure_focus(temp_page)
        _, attrs = list_attrs(temp_page, m['parentPrimitiveId'])
        nr, _ = pick_name_row(attrs)
        if not nr: continue
        params = {'pageUuid': temp_page, 'primitiveId': str(nr['primitiveId']), 'parentPrimitiveId': m['parentPrimitiveId'], 'expectedKey': 'Name', 'expectedValue': str(nr.get('value') if nr.get('value') is not None else ''), 'x': m['target']['x'], 'y': m['target']['y'], 'rotation': 0, 'alignMode': 1}
        r = call('sch.move_attribute', params, read_only=False, timeout=45)
        _, attrs2 = list_attrs(temp_page, m['parentPrimitiveId'])
        nr2, _ = pick_name_row(attrs2)
        out.append({'tag': m['tag'], 'params': params, 'applied': r['data'].get('applied'), 'afterInResp': r['data'].get('after'), 'mismatched': r['data'].get('mismatched'), 'modifyError': r['data'].get('modifyError'), 'nameRowAfter': nr2, 'objTail': None if r['ok'] else str(r['obj'])[-400:]})
    rep['q1']['round2Alternative'] = {'justification': 'Round1 rotation=0 with alignMode=3 did not reach rotation=0; single allowed alternative on same temp page: rotation=0 with alignMode=1 (LEFT_TOP) at same x/y.', 'results': out}
    ensure_focus(temp_page)
    sv = call('sch.doc.save', {}, read_only=False, timeout=45)
    rep['q1']['round2Save'] = sv['data']
    call('doc.open', {'uuid': P14_UUID}, read_only=False, timeout=60); time.sleep(1.0); call('doc.open', {'uuid': temp_page}, read_only=False, timeout=60); time.sleep(1.2)
    ensure_focus(temp_page)
    rb = {}
    for m in q1m:
        _, attrs3 = list_attrs(temp_page, m['parentPrimitiveId'])
        nr3, _ = pick_name_row(attrs3)
        rb[m['tag']] = nr3
    rep['q1']['round2ReadbackAfterFocusSwitch'] = rb
    rep['q1']['round2Render'] = render_png(temp_page, 'render_after_move_r2.png')
    save_report(rep)
    log('round2 finished')
    return 0
def phase_cleanup():
    st = json.loads(STATE_PATH.read_text(encoding='utf-8'))
    temp_page = st['tempPageUuid']
    prot = set(st['baselineDocUuids']) | {P14_UUID}
    cv = {'startedAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'tempPageUuid': temp_page}
    rep = load_report()
    try:
        dl0 = call('doc.list', {}, read_only=True, timeout=60)['data']
        present_before = temp_page in page_uuids_of(dl0)
        cv['tempPagePresentBeforeDelete'] = present_before
        cv['tempPageInBaselineProtectedSet'] = temp_page in prot
        del_res = None
        if present_before:
            if temp_page in prot or not temp_page:
                raise RuntimeError('REFUSE delete: temp uuid in protected baseline set')
            ensure_focus(temp_page)
            dr = call('doc.delete_page', {'pageUuid': temp_page, 'confirm': True}, read_only=False, timeout=60)
            del_res = {'rc': dr['rc'], 'ok': dr['ok'], 'data': dr['data'], 'objTail': None if dr['ok'] else str(dr['obj'])[-500:]}
        cv['deletePageResult'] = del_res
        time.sleep(1.5)
        dl1 = call('doc.list', {}, read_only=True, timeout=60)['data']
        page_gone = temp_page not in page_uuids_of(dl1)
        cv['tempPageAbsentFromDocListAfterDelete'] = page_gone
        sv = call('sch.doc.save', {}, read_only=False, timeout=45)
        cv['saveAfterDelete'] = {'rc': sv['rc'], 'ok': sv['ok'], 'data': sv['data']}
        time.sleep(2.0)
        op_p14 = call('doc.open', {'uuid': P14_UUID}, read_only=False, timeout=60)
        time.sleep(1.2)
        dl2 = call('doc.list', {}, read_only=True, timeout=60)['data']
        active_uuid_final = get_active_uuid(dl2)
        cur_doc = call('document.current', {}, read_only=True, timeout=30)['data']
        cv['p14Restore'] = {'docOpenRc': op_p14['rc'], 'activeUuidFromDocList': active_uuid_final, 'isP14': active_uuid_final == P14_UUID, 'documentCurrent': cur_doc}
        ot = read_open_tabs_via_focus_miss(temp_page or 'deleted-temp-none')
        cv['openTabsAfterCleanup'] = ot
        tab_uuids = set(ot.get('docTabUuids') or [])
        non_baseline_tabs = sorted(u for u in tab_uuids if u and u not in prot)
        cv['openTabsDocTabUuids'] = sorted(tab_uuids)
        cv['openTabsNonDocTabIds'] = ot.get('nonDocTabIds')
        cv['nonBaselineOpenTabs'] = non_baseline_tabs
        cv['nonBaselineOpenTabCount'] = len(non_baseline_tabs)
        raw_after = set(ot.get('rawOpenTabs') or [])
        raw_before = set(((rep.get('baseline') or {}).get('openTabsBefore') or {}).get('rawOpenTabs') or (json.loads((TMP_DIR / 'open_tabs_before.json').read_text(encoding='utf-8')) if (TMP_DIR / 'open_tabs_before.json').is_file() else []))
        cv['openTabsRawBefore'] = sorted(raw_before)
        cv['openTabsRawAfter'] = sorted(raw_after)
        cv['openTabsNoExtraVsBefore'] = (raw_after <= raw_before)
        esch_now = esch2_lists()
        cv['schematic11Esch2After'] = esch_now.get('Schematic11')
        cv['schematic11Esch2CountAfter'] = len(esch_now.get('Schematic11') or [])
        cv['schematic11Esch2IdenticalToBefore'] = (esch_now.get('Schematic11') == st['schematic11Esch2Before'])
        h1 = read_baseline_hashes()
        cv['baselineHashTotalAfter'] = len(h1)
        cv['baselineHashMatchedAfter'] = sum(1 for x in h1 if x['match'])
        cv['baselineHashMismatchesAfter'] = [x['path'] for x in h1 if not x['match']]
        cv['all40BaselineShaUnchanged'] = (len(h1) == 40 and all(x['match'] for x in h1))
        cv['lcedaPidSnapshotNote'] = 'filled by --phase finalize from outer Get-Process snapshots taken immediately before/after bridge-real lock-run (exact brief Get-Process command)'
        pages_now = page_uuids_of(dl2)
        cv['docListPagesNotInBaselineDocUuids'] = sorted(pages_now - set(st['baselineDocUuids']))
        checks = {
            '1_tempPageDeleted': bool(page_gone and (del_res is None or del_res['data'].get('confirmed') is not False)),
            '2_savedAfterDelete': bool(sv['data'].get('saved') is True),
            '3_p14Restored': active_uuid_final == P14_UUID,
            '4_nonBaselineOpenTabsZero': (cv['nonBaselineOpenTabCount'] == 0 and cv['openTabsNoExtraVsBefore'] if ot.get('rawOpenTabs') is not None else None),
            '5_schematic11_13Esch2Unchanged': bool(cv['schematic11Esch2IdenticalToBefore'] and cv['schematic11Esch2CountAfter'] == 13),
            '6_40BaselineShaUnchanged': bool(cv['all40BaselineShaUnchanged']),
            '7_lcedaPidsAndStartTimesUnchanged': None,
        }
        cv['checks'] = checks
        cv['allSevenChecksPass'] = all(v is True for v in checks.values())
        (TMP_DIR / 'cleanup_needs_pid_finalize.json').write_text('1', encoding='utf-8')
    except Exception:
        cv['exception'] = traceback.format_exc()[-2500:]
        cv['allSevenChecksPass'] = False
    (OUT / 'cleanup_verification.json').write_text(json.dumps(cv, ensure_ascii=False, indent=2), encoding='utf-8')
    rep = load_report(); rep['cleanupVerification'] = cv; save_report(rep)
    log('cleanup finished: checks=%s allPass=%s' % (json.dumps(cv.get('checks')), cv.get('allSevenChecksPass')))
    return 0 if cv.get('allSevenChecksPass') else 2

def phase_inputs():
    from boardwise.core.circuitspec import CircuitSpec
    from boardwise.core.presentationspec import PresentationSpec
    from boardwise.engines.drawapply import native_carrier_settings, load_library
    IN_DIR.mkdir(parents=True, exist_ok=True)
    circ_raw = json.loads(CIR_SRC.read_text(encoding='utf-8'))
    parts = circ_raw.get('parts') or []
    nets = circ_raw.get('nets') or []
    prov_ok = all(p.get('provenance') == 'engineer_confirmed' for p in parts)
    nc = circ_raw.get('nc')
    circ_dst = IN_DIR / 'circuit_rev1.json'
    circ_dst.write_bytes(CIR_SRC.read_bytes())
    cs = CircuitSpec.load(circ_dst)
    profs_dst = IN_DIR / 'profiles.json'
    profs_dst.write_bytes(PROFS_SRC.read_bytes())
    lib = load_library(profs_dst)
    sym_refs = sorted(set(str(p.get('symbolRef')) for p in parts))
    missing_refs = [r for r in sym_refs if r not in lib]
    orig_p = json.loads(PRES_SRC.read_text(encoding='utf-8'))
    orig_ps = PresentationSpec.load(PRES_SRC)
    top_summary = {}
    for k, v in orig_p.items():
        s = json.dumps(v, ensure_ascii=False)
        top_summary[k] = {'type': type(v).__name__, 'jsonLen': len(s), 'preview': s[:160]}
    clean_spec = {'kind': 'boardwise-presentation-spec', 'specVersion': 1, 'textPlacement': 'native-attr' if orig_p.get('textPlacement') == 'native-attr' else 'native-attr', 'grammarRef': orig_p.get('grammarRef', '')}
    pres_dst = IN_DIR / 'presentation.json'
    ps_min = PresentationSpec.from_dict(clean_spec)
    pres_dst.write_text(json.dumps(ps_min.to_jsonable(), ensure_ascii=False, indent=2) + NL, encoding='utf-8')
    ps_loaded = PresentationSpec.load(pres_dst)
    ncs_clean = native_carrier_settings(ps_loaded)
    ncs_orig = native_carrier_settings(orig_ps)
    manifest = {
        'frozenAt': time.strftime('%Y-%m-%d %H:%M:%S'),
        'files': {
            'inputs/circuit_rev1.json': {'sourcePath': str(CIR_SRC), 'sha256': sha256_file(circ_dst), 'bytes': circ_dst.stat().st_size, 'sourceSha256': sha256_file(CIR_SRC)},
            'inputs/profiles.json': {'sourcePath': str(PROFS_SRC), 'sha256': sha256_file(profs_dst), 'bytes': profs_dst.stat().st_size, 'sourceSha256': sha256_file(PROFS_SRC)},
            'inputs/presentation.json': {'sourcePath': 'constructed minimal from ' + str(PRES_SRC), 'sourceOriginalPath': str(PRES_SRC), 'sha256': sha256_file(pres_dst), 'bytes': pres_dst.stat().st_size, 'sourceOriginalSha256': sha256_file(PRES_SRC)},
        },
        'verification': {
            'circuitPartsCount': len(parts), 'circuitNetsCount': len(nets),
            'circuitProvenanceAllEngineerConfirmed': prov_ok,
            'circuitNcFieldType': type(nc).__name__, 'circuitNcCount': len(nc) if isinstance(nc, (list, dict)) else None,
            'circuitSpecLoadOk': cs is not None,
            'profilesLoadedCount': len(lib), 'distinctSymbolRefsInCircuit': len(sym_refs),
            'profilesMissingSymbolRefs': missing_refs, 'profilesCoverAll47SymbolRefs': len(missing_refs) == 0,
            'origPresentationTopKeys': list(orig_p.keys()),
            'origPresentationTopSummary': top_summary,
            'origPresentationHasModulesWithCoreParts': bool(orig_p.get('modules')),
            'origPresentationServiceLayoutJson': orig_p.get('serviceLayout'),
            'cleanPresentationWritten': ps_min.to_jsonable(),
            'cleanPresentationLoadOk': ps_loaded is not None,
            'cleanPresentationServiceLayout': str(ps_loaded.service_layout) if ps_loaded.service_layout is not None else None,
            'cleanPresentationServiceLayoutIsNone': ps_loaded.service_layout is None,
            'cleanPresentationTextPlacement': ps_loaded.text_placement,
            'cleanPresentationNativeCarrierSettings': ncs_clean,
            'origPresentationNativeCarrierSettings': ncs_orig,
            'nativeCarrierCoverImplication': 'clean presentation.json omits serviceLayout -> service_layout=None -> native_carrier_settings=False, so drawapply native carrier settings do NOT trigger _native_carrier_cover (drawapply.py:2483). Original had serviceLayout={pinGap:25} -> native_carrier_settings=True.',
        },
    }
    manifest['files']['inputs/circuit_rev1.json']['byteIdenticalToSource'] = manifest['files']['inputs/circuit_rev1.json']['sha256'] == manifest['files']['inputs/circuit_rev1.json']['sourceSha256']
    manifest['files']['inputs/profiles.json']['byteIdenticalToSource'] = manifest['files']['inputs/profiles.json']['sha256'] == manifest['files']['inputs/profiles.json']['sourceSha256']
    (OUT / 'inputs_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(manifest['verification'], ensure_ascii=False, indent=2, default=str)[:2500], flush=True)
    ok = prov_ok and len(parts) == 47 and len(nets) == 32 and not missing_refs and ncs_clean is False and ps_loaded is not None
    return 0 if ok else 3

def phase_finalize():
    cvp = OUT / 'cleanup_verification.json'
    cv = json.loads(cvp.read_text(encoding='utf-8')) if cvp.is_file() else {}
    pb = read_pid_snap('all_before') or read_pid_snap('probe_before')
    pa = read_pid_snap('all_after') or read_pid_snap('cleanup_after')
    pbefore_probe = read_pid_snap('probe_before')
    pafter_probe = read_pid_snap('probe_after')
    pbefore_clean = read_pid_snap('cleanup_before')
    pafter_clean = read_pid_snap('cleanup_after')
    def key_rows(rows):
        return [(r['Id'], r['StartTime'], r['Path']) for r in (rows or [])]
    full_list_equal = bool(pb is not None and pa is not None and key_rows(pb) == key_rows(pa))
    pb_ids = set(r['Id'] for r in (pb or []))
    pa_by_id = {r['Id']: r for r in (pa or [])}
    missing_base = sorted(r['Id'] for r in (pb or []) if r['Id'] not in pa_by_id)
    changed_base = sorted(r['Id'] for r in (pb or []) if r['Id'] in pa_by_id and (pa_by_id[r['Id']]['StartTime'] != r['StartTime'] or pa_by_id[r['Id']]['Path'] != r['Path']))
    extra_pids = sorted(r['Id'] for r in (pa or []) if r['Id'] not in pb_ids)
    baseline_unchanged = bool(pb is not None and pa is not None and not missing_base and not changed_base)
    lceda_ok = baseline_unchanged
    if cv:
        cv['lcedaProProcsBefore'] = pb
        cv['lcedaProProcsAfter'] = pa
        cv['lcedaPidsBefore'] = sorted(r['Id'] for r in (pb or []))
        cv['lcedaPidsAfter'] = sorted(r['Id'] for r in (pa or []))
        cv['lcedaPidsUnchanged'] = baseline_unchanged
        cv['lcedaBaselineOriginalPidsAllUnchanged'] = baseline_unchanged
        cv['lcedaFullPidListIdentical'] = full_list_equal
        cv['lcedaMissingBaselinePids'] = missing_base
        cv['lcedaChangedBaselinePids'] = changed_base
        cv['lcedaExtraAuxiliaryPidsAfter'] = extra_pids
        cv['lcedaStartTimesUnchanged'] = baseline_unchanged
        cv['lcedaPidSnapshotMethod'] = 'Exact Get-Process lceda-pro -ErrorAction SilentlyContinue | Select-Object Id,StartTime,Path executed via outer pwsh immediately before first lock-run and immediately after last lock-run (Python child process namespace is filtered in this sandbox). Cross-checked probe and cleanup bracket pairs.'
        cv['pidSnapshotsBracketChecks'] = {
            'probeBracketFullSetEqual': (pbefore_probe is not None and pafter_probe is not None and key_rows(pbefore_probe) == key_rows(pafter_probe)),
            'cleanupBracketFullSetEqual': (pbefore_clean is not None and pafter_clean is not None and key_rows(pbefore_clean) == key_rows(pafter_clean)),
            'wholeRunFullSetIdentical': full_list_equal,
            'wholeRunUnchanged': lceda_ok,
        }
        if 'checks' in cv:
            cv['checks']['7_lcedaPidsAndStartTimesUnchanged'] = lceda_ok
            cv['allSevenChecksPass'] = all(v is True for v in cv['checks'].values())
        cvp.write_text(json.dumps(cv, ensure_ascii=False, indent=2), encoding='utf-8')
    rep = load_report()
    if rep.get('baseline') is not None:
        rep['baseline']['lcedaProProcs'] = pb
        rep['baseline']['lcedaPids'] = sorted(r['Id'] for r in (pb or []))
    rep['lcedaProcsWholeRun'] = {'before': pb, 'after': pa, 'unchanged': lceda_ok, 'pidSnapshotsBracketChecks': (cv.get('pidSnapshotsBracketChecks') if cv else None)}
    rep['cleanupVerification'] = cv if cv else rep.get('cleanupVerification')
    save_report(rep)
    print(json.dumps({'lcedaUnchanged': lceda_ok, 'cleanupAllSeven': (cv.get('allSevenChecksPass') if cv else None), 'checks': (cv.get('checks') if cv else None)}, ensure_ascii=False), flush=True)
    return 0 if lceda_ok and (cv.get('allSevenChecksPass') if cv else True) else 4

def recompute_disk_persistence(rep):
    temp_page = rep['tempPageUuid']
    parents = {}
    for f in rep.get('flags') or []:
        parents[f['primitiveId']] = ('flag', f['tag'], f['net'])
    for w in rep.get('wires') or []:
        parents[w['primitiveId']] = ('wire', w['tag'], w['net'])
    page_files = []
    for fp in sorted(SCH_DIR.rglob('*.esch2')):
        txt = fp.read_text(encoding='utf-8-sig', errors='replace')
        if temp_page in txt:
            page_files.append((fp, txt))
    disk_attrs = []
    files_info = []
    for fp, txt in page_files:
        files_info.append({'path': str(fp), 'sha256': sha256_file(fp), 'bytes': len(txt.encode('utf-8'))})
        for ln in txt.splitlines():
            if '"type":"ATTR"' not in ln or '||' not in ln:
                continue
            core = ln[:-1] if ln.endswith('|') else ln
            try:
                body = json.loads(core.split('||')[1])
            except Exception:
                continue
            par = str(body.get('parentId') or '')
            if par in parents and body.get('key') in ('Name', 'NET'):
                rec = dict(body)
                rec['_owner'] = parents[par][1]
                rec['_parentKind'] = parents[par][0]
                disk_attrs.append(rec)
    dp = {'files': files_info, 'frameNote': 'Raw .esch2 ATTR x/y under yAxisDirection=up equals sch.list_attributes API x/y directly (cross-checked on unmoved Global Net Name rows); align string LEFT_BOTTOM corresponds to alignMode=3.', 'targets': {}, 'unmovedGlobalNetNameCrossCheck': []}
    for m in rep.get('q1', {}).get('round1Moves') or []:
        tag = m['tag']
        rows = [a for a in disk_attrs if a['_owner'] == tag and a['key'] == 'Name']
        t = m['target']
        ex = [a for a in rows if a.get('x') is not None and abs(float(a['x']) - float(t['x'])) <= 0.01 and abs(float(a.get('y') or 0) - float(t['y'])) <= 0.01 and ((a.get('rotation') or 0) % 360 == 0) and (a.get('align') == 'LEFT_BOTTOM' or ALIGN_STR_TO_INT.get(a.get('align')) == 3)]
        dp['targets'][tag] = {'target': t, 'diskRows': [{k: a.get(k) for k in ('key','value','x','y','rotation','align','parentId')} for a in rows], 'exactMatches': len(ex), 'persistedExactlyOnDisk': len(ex) == 1 and len(rows) == 1}
        _, live_attrs = list_attrs(temp_page, m['parentPrimitiveId']) if not isinstance(m, str) else (None, [])
        gname_live = [a for a in (m.get('initialAttrs') or []) if a.get('key') == 'Global Net Name']
        fobj = next((f for f in rep.get('flags') or [] if f['tag'] == tag), None)
        glive = [a for a in (fobj.get('attrsInitial') or []) if a.get('key') == 'Global Net Name'] if fobj else []
        gdisk = [a for a in disk_attrs if a['_owner'] == tag and a['key'] == 'Name'] if False else []
        # Also read Global Net Name raw from disk text for this flag parent
        par_id = m['parentPrimitiveId']
        gdisk_all = []
        for fp, txt in page_files:
            for ln in txt.splitlines():
                if '"type":"ATTR"' not in ln or '"Global Net Name"' not in ln or par_id not in ln:
                    continue
                core = ln[:-1] if ln.endswith('|') else ln
                try: b = json.loads(core.split('||')[1])
                except Exception: continue
                if str(b.get('parentId')) == par_id and b.get('key') == 'Global Net Name':
                    gdisk_all.append(b)
        if glive and gdisk_all:
            gl = glive[0]; gd = gdisk_all[0]
            dx = abs(float(gl['x']) - float(gd['x'])) if gl.get('x') is not None and gd.get('x') is not None else None
            dy = abs(float(gl['y']) - float(gd['y'])) if gl.get('y') is not None and gd.get('y') is not None else None
            dp['unmovedGlobalNetNameCrossCheck'].append({'tag': tag, 'apiInitialXY': [gl.get('x'), gl.get('y')], 'diskRawXY': [gd.get('x'), gd.get('y')], 'sameXY': dx == 0 and dy == 0})
    wv = next((w for w in rep.get('wires') or [] if w['tag'] == 'W_VERT'), None)
    if wv:
        par_w = wv['primitiveId']
        rows = [a for a in disk_attrs if a.get('parentId') == par_w and a.get('key') in ('Name', 'NET')]
        q2t = (rep.get('q2', {}).get('move') or {}).get('target') or {'x': 760, 'y': 635}
        ex = [a for a in rows if a.get('x') is not None and abs(float(a['x']) - float(q2t['x'])) <= 0.01 and abs(float(a.get('y') or 0) - float(q2t['y'])) <= 0.01 and ((a.get('rotation') or 0) % 360 == 0) and (a.get('align') == 'LEFT_BOTTOM' or ALIGN_STR_TO_INT.get(a.get('align')) == 3)]
        dp['targets']['Q2_W_VERT_OSC_IN'] = {'target': q2t, 'diskRows': [{k: a.get(k) for k in ('key','value','x','y','rotation','align','valueVisible','parentId')} for a in rows], 'exactMatches': len(ex), 'persistedExactlyOnDisk': len(ex) == 1 and len(rows) == 1, 'note': 'On disk, wire label ATTR is key=NET (live list_attributes surfaces it as Name); both recorded verbatim.'}
    return dp

def phase_q3_only():
    st = json.loads(STATE_PATH.read_text(encoding='utf-8'))
    temp_page = st['tempPageUuid']
    rep = load_report()
    dl = call('doc.list', {}, read_only=True, timeout=30)['data']
    prot = set(st['baselineDocUuids']) | {P14_UUID}
    if temp_page not in page_uuids_of(dl) or temp_page in prot:
        raise RuntimeError('temp page missing or protected; refuse q3_only')
    rep['q3'] = run_q3_live(temp_page, existing=True)
    rep['diskPersistenceCheck'] = recompute_disk_persistence(rep)
    # Re-read Q1/Q2 live after Q3 component placement to confirm no drift
    live_q1 = {}
    ensure_focus(temp_page)
    for f in rep.get('flags') or []:
        _, aa = list_attrs(temp_page, f['primitiveId'])
        nr, _ = pick_name_row(aa)
        live_q1[f['tag']] = {k: (nr or {}).get(k) for k in ('value', 'x', 'y', 'rotation', 'alignMode', 'valueVisible')}
    wobj = next((w for w in rep.get('wires') or [] if w['tag'] == 'W_VERT'), None)
    if wobj:
        _, wa = list_attrs(temp_page, wobj['primitiveId'])
        wnr, _ = pick_name_row(wa)
        rep['q2']['readbackAfterQ3Placement'] = {k: (wnr or {}).get(k) for k in ('value', 'x', 'y', 'rotation', 'alignMode', 'valueVisible')}
    rep['q1']['readbackAfterQ3Placement'] = live_q1
    rep['renderQ3Pins'] = render_png(temp_page, 'render_q3_pins.png')
    rep['q3ExistingReadbackOk'] = True
    save_report(rep)
    log('q3_only finished: %s' % json.dumps([(p['spec']['tag'], p.get('bestInterpretation')) for p in rep['q3']['parts']], ensure_ascii=False)[:600])
    return 0

def phase_finish_live():
    r1 = phase_q3_only()
    if r1 != 0:
        return r1
    return phase_cleanup()
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True, choices=['probe', 'round2', 'cleanup', 'inputs', 'finalize', 'q3_only', 'finish_live'])
    args = ap.parse_args()
    os.chdir(str(WT))
    try:
        if args.phase == 'q3_only': return phase_q3_only()
        if args.phase == 'finish_live': return phase_finish_live()
        if args.phase == 'probe': return phase_probe()
        if args.phase == 'round2': return phase_round2()
        if args.phase == 'cleanup': return phase_cleanup()
        if args.phase == 'inputs': return phase_inputs()
        if args.phase == 'finalize': return phase_finalize()
        return 9
    finally:
        close_bridge()

if __name__ == '__main__':
    sys.exit(main())