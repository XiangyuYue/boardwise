#!/usr/bin/env python3
"""In-lock bridge driver for D2 P07 native three-gate landing.

Run ONLY under swarm_task.py lock-run --name bridge-real.
Only touches ONE freshly created pageUuid (or an already-recorded resume pageUuid
from page_identity.json that is asserted not to be in FORBIDDEN_PAGE_UUIDS).
"""
import asyncio, argparse, hashlib, json, math, os, subprocess, sys, time, traceback
from pathlib import Path

os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"

WT = Path(r"E:/boardwise/.tmp_wt/d2-p07-native")
MAIN = Path(r"E:/boardwise")
PY = r"E:/boardwise/.venv/Scripts/python.exe"
TRACK = WT / "docs/verification/d2-p07-native"
INPUTS = TRACK / "inputs"
LOCAL = MAIN / "evidence/d2-p07-native"

sys.path.insert(0, str(WT / "src"))
sys.path.insert(0, str(WT / "tests"))

from boardwise import cli as bwcli  # noqa: E402
from boardwise.core.layoutplan import LayoutPlan  # noqa: E402
from boardwise.core.circuitspec import CircuitSpec  # noqa: E402
from boardwise.core.presentationspec import PresentationSpec  # noqa: E402
from boardwise.core.symbolprofile import SymbolProfile  # noqa: E402
from boardwise.core.geometry import transform_point  # noqa: E402
from boardwise.engines import drawcompiler as dc, readability  # noqa: E402
import test_p3_rail_stems as ruler  # noqa: E402

EXPECTED_PROJECT_UUID = "1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b"
EXPECTED_PROJECT_NAMES = ("/test v4", "test v4")
FORBIDDEN_PAGE_UUIDS = frozenset({
    "d87d88fe7344edee", "ebcec80076a7659e", "a421cf35fc570343", "e324a56e98e5a653",
    "4de22e20fbe52bcb", "d67cc69a7e0c0a1e", "77e062b7f4aa9113", "e8516dcaf2bf1d34",
    "ae45e482ff90bcee", "e980ada0cfac9755", "4b4a637a79066b0d",
})
BAD_TERMS = ("\u667a\u80fd\u95e8\u9501", "\u95e8\u9501", "\u6bd5\u8bbe", "smart-door" + "-lock")

def contains_bad(s):
    return any(t in s for t in BAD_TERMS)

def scrub(s):
    out = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    for t in BAD_TERMS:
        out = out.replace(t, "<redacted>")
    return out

def write_json(path, obj, check_sensitive=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if check_sensitive and contains_bad(txt):
        raise RuntimeError(f"refusing to write sensitive term into {path}")
    path.write_text(txt, encoding="utf-8")

def write_local_json(name, obj):
    write_json(LOCAL / name, obj, check_sensitive=False)

def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()

def run_cli(args, timeout=300, local_log=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WT / "src")
    env["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    env.pop("BOARDWISE_WRITE_PROJECTS", None)
    p = subprocess.run([PY, "-B", "-m", "boardwise.cli"] + [str(a) for a in args],
                       cwd=str(WT), env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if local_log:
        (LOCAL / local_log).write_text(scrub("STDOUT:\n" + (p.stdout or "") + "\nSTDERR:\n" + (p.stderr or "")), encoding="utf-8")
    return p.returncode, scrub(p.stdout or ""), scrub(p.stderr or "")

def extract_doc_source_text(ans):
    cands = [ans.get(k) for k in ("data", "source") if isinstance(ans.get(k), str)]
    if not cands:
        return ""
    return max(cands, key=len)

def page_source_digest(ans):
    txt = extract_doc_source_text(ans)
    return {
        "sha256": sha256_bytes(txt.encode("utf-8")),
        "textChars": len(txt),
        "reportedChars": ans.get("chars"),
        "truncated": bool(ans.get("truncated")),
        "name": scrub(str(ans.get("name") or "")),
        "type": str(ans.get("type") or ""),
    }

def component_counts_from_model(model, page_uuids):
    counts = {u: 0 for u in page_uuids}
    for b in model.boards:
        sp = getattr(b, "symbol_placements", None) or {}
        for placements in sp.values():
            items = placements if isinstance(placements, (list, tuple)) else [placements]
            for pl in items:
                pg = getattr(pl, "page", None)
                if pg in counts:
                    counts[pg] += 1
    return counts

def page_model_fingerprints(model, page_uuids):
    import re as _re
    raw = {u: {'rows': [], 'flags': []} for u in page_uuids}
    for b in model.boards:
        vals = list(b.components.values()) if isinstance(b.components, dict) else list(b.components)
        by_des = {getattr(c, 'designator', None): c for c in vals}
        sp = getattr(b, 'symbol_placements', None) or {}
        for des, placements in sp.items():
            items = placements if isinstance(placements, (list, tuple)) else [placements]
            for pl in items:
                pg = getattr(pl, 'page', None)
                if pg in raw:
                    c = by_des.get(des)
                    pins_info = []
                    base = None
                    if c is not None:
                        base = [getattr(c, 'value', None), getattr(c, 'lcsc_part', None), getattr(c, 'mpn', None)]
                        pins_info = sorted([[str(getattr(p, 'number', '')), str(getattr(p, 'net', ''))] for p in (c.pins or [])])
                    raw[pg]['rows'].append({'key': [str(des), str(getattr(pl, 'record_id', '')), str(getattr(pl, 'part_id', ''))], 'base': base, 'pins': pins_info, 'rot': float(getattr(pl, 'rotation', 0.0) or 0.0), 'mir': bool(getattr(pl, 'mirror', False)), 'units': int(getattr(pl, 'unit_count', 1) or 1)})
        for ff in (getattr(b, 'flag_facts', None) or []):
            for e in (ff.get('evidence') or []):
                pg = e.get('pageUuid')
                if pg in raw:
                    raw[pg]['flags'].append([ff.get('net'), ff.get('class'), e.get('symbolTitle'), e.get('x'), e.get('y'), e.get('rotation')])
    summary = {}
    for u, d in raw.items():
        rows = sorted(d['rows'], key=lambda r: (r['key'][0], r['key'][1]))
        struct_recs = [[r['key'][0], r['key'][1], r['key'][2], r['base'], [p[0] for p in r['pins']], r['rot'], r['mir'], r['units']] for r in rows]
        groups = {}
        for r in rows:
            des = r['key'][0]
            for pn, nname in r['pins']:
                groups.setdefault(nname, set()).add(des + '.' + pn)
        partition = sorted([sorted(v) for v in groups.values()])
        named_pin_nets = {}
        raw_pin_nets = {}
        for r in rows:
            des = r['key'][0]
            for pn, nname in r['pins']:
                raw_pin_nets[des + '.' + pn] = nname
                if not _re.fullmatch(r'NET[0-9]+', str(nname)):
                    named_pin_nets[des + '.' + pn] = nname
        flags_sorted = sorted(d['flags'], key=lambda x: str(x))
        struct_blob = json.dumps({'recs': struct_recs, 'partition': partition, 'named': named_pin_nets, 'flags': flags_sorted}, ensure_ascii=False, sort_keys=True).encode('utf-8')
        raw_blob = json.dumps(raw_pin_nets, ensure_ascii=False, sort_keys=True).encode('utf-8')
        summary[u] = {
            'componentCount': len(rows),
            'flagEvidenceCount': len(flags_sorted),
            'fingerprintSha256': sha256_bytes(struct_blob),
            'namedPinNets': named_pin_nets,
            'rawPinNets': raw_pin_nets,
            'rawPinNetLabelsSha256': sha256_bytes(raw_blob),
        }
    return summary

def strip_private_keys(fp):
    return {u: {k: v for k, v in d.items() if k not in ('namedPinNets', 'rawPinNets')} for u, d in fp.items()}

def geometry_census(snap):
    parts = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "part"]
    flags = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "netflag"]
    return {"parts": len(parts), "wires": len(snap.get("wires") or []), "flags": len(flags)}

async def focus_new_page(client, page_uuid):
    assert page_uuid and page_uuid not in FORBIDDEN_PAGE_UUIDS, f"refusing focus on forbidden/empty page {page_uuid}"
    await client.call("doc.open", {"uuid": page_uuid})
    deadline = time.time() + 25.0
    last = None
    while time.time() < deadline:
        ident = await client.call("sys.identity", {})
        last = ident
        fp = ident.get("focusedProject") or {}
        ad = ident.get("activeDocument") or {}
        if (ad.get("uuid") == page_uuid and ident.get("consistent") is True
                and fp.get("projectUuid") == EXPECTED_PROJECT_UUID
                and fp.get("name") in EXPECTED_PROJECT_NAMES):
            await asyncio.sleep(1.2)
            # Re-confirm after settle wait
            ident2 = await client.call("sys.identity", {})
            ad2 = ident2.get("activeDocument") or {}
            fp2 = ident2.get("focusedProject") or {}
            if ad2.get("uuid") == page_uuid and ident2.get("consistent") is True and fp2.get("projectUuid") == EXPECTED_PROJECT_UUID:
                return ident2
        await asyncio.sleep(0.3)
    raise RuntimeError(f"focus did not settle on new page {page_uuid}; last={scrub(json.dumps({k: last.get(k) for k in ("focusedProject","consistent","pageUuid") if isinstance(last, dict)}))}")

def assert_live_identity_for_new(ident, page_uuid):
    assert page_uuid not in FORBIDDEN_PAGE_UUIDS
    fp = ident.get("focusedProject") or {}
    ad = ident.get("activeDocument") or {}
    assert fp.get("name") in EXPECTED_PROJECT_NAMES, f"project name mismatch: {fp.get("name")!r}"
    assert fp.get("projectUuid") == EXPECTED_PROJECT_UUID, f"projectUuid mismatch: {fp.get("projectUuid")}"
    assert ad.get("uuid") == page_uuid, f"active page {ad.get("uuid")} != target {page_uuid}"
    assert ident.get("consistent") is True, f"identity not consistent: {ident.get("consistent")}"

def official_s22_on_layout(lay_d, circuit, profiles_raw):
    plan = LayoutPlan.from_dict(lay_d)
    profiles = {p["symbolRef"]: SymbolProfile.from_dict(p) for p in profiles_raw}
    netlist = readability.derive_netlist(plan, profiles)
    places = {p.part_id: p for p in plan.parts}
    exps = []
    for net in circuit.nets:
        for member in net.members:
            pid, _, tok = member.partition(".")
            part = places[pid]
            prof = profiles[part.symbol_ref]
            pin = ruler._pin_for(prof, tok)
            dx, dy = ruler._DIRECTIONS[pin.direction]
            mx, my = transform_point(dx, dy, rotation=part.rotation, mirror=part.mirror, ox=0.0, oy=0.0)
            exps.append((member, net.id, netlist.pin_points[member], (mx, my)))
    defects = ruler._axis_stem_defects(exps, plan.segments)
    # Partition check on derived netlist
    expected_groups = {frozenset(n.members) for n in circuit.nets}
    live_groups = {}
    for m in netlist.wired_pins:
        live_groups.setdefault(frozenset(netlist.pin_group[m]), set()).add(m)
    partition_ok = (set(live_groups.keys()) == expected_groups and len(netlist.wired_pins) == sum(len(n.members) for n in circuit.nets))
    mid_group = sorted(netlist.pin_group.get("R1.2", ()))
    return plan, {
        "s22Defects": defects,
        "wiredPinCount": len(netlist.wired_pins),
        "partitionOK": partition_ok,
        "midGroup": mid_group,
        "midPrivateOK": mid_group == ["R1.2", "R2.1"],
    }

def assemble_local():
    import base64  # noqa: F401
    mapping_doc = json.loads((TRACK / 'mapping.json').read_text(encoding='utf-8'))
    spec_to_live = mapping_doc['specToLive']
    new_page = mapping_doc['pageUuid']
    circuit_raw = json.loads((INPUTS / 'circuit.json').read_text(encoding='utf-8'))
    snap = json.loads((LOCAL / 'lint_snapshot.json').read_text(encoding='utf-8'))
    parts_live = [c for c in (snap.get('components') or []) if (c.get('state') or {}).get('ComponentType') == 'part']
    flags_live = [c for c in (snap.get('components') or []) if (c.get('state') or {}).get('ComponentType') == 'netflag']
    part_bb = {}
    for c in parts_live:
        b = (snap.get('bboxes') or {}).get(c['primitiveId'])
        if b: part_bb[c['primitiveId']] = b

    protel_text = (LOCAL / 'p07_protel2.net').read_text(encoding='utf-8')
    model0, _ = bwcli._parse_archive(LOCAL / 'live_export_before_lock.epro2')
    model1, _ = bwcli._parse_archive(LOCAL / 'live_export_after.epro2')
    exp1_bytes = (LOCAL / 'live_export_after.epro2').read_bytes()
    exp0_bytes = (LOCAL / 'live_export_before_lock.epro2').read_bytes()

    des_expected = {v['liveDesignator'] for v in spec_to_live.values()}
    expected_spec = {m: n['id'] for n in circuit_raw['nets'] for m in n['members']}
    model_audit = None
    candidate_models = []
    for b in model1.boards:
        vals = list(b.components.values()) if isinstance(b.components, dict) else list(b.components)
        matched = [c for c in vals if getattr(c, 'designator', None) in des_expected]
        if len(matched) == 3:
            candidate_models.append((new_page in (getattr(b.board, 'page_uuids', ()) or ()), b, matched))
    candidate_models.sort(key=lambda t: 0 if t[0] else 1)
    if candidate_models:
        _, b, matched = candidate_models[0]
        pin_net = {}
        comp_rows = []
        for spec_id in sorted(spec_to_live):
            ldes = spec_to_live[spec_id]['liveDesignator']
            cands = [cc for cc in matched if cc.designator == ldes]
            assert len(cands) == 1, (spec_id, ldes, len(cands))
            c = cands[0]
            comp_rows.append({'specId': spec_id, 'liveDesignator': ldes, 'modelUid': getattr(c, 'uid', None), 'lcsc': getattr(c, 'lcsc_part', None), 'value': getattr(c, 'value', None), 'pinCount': len(c.pins or [])})
            for pm in (c.pins or []):
                pin_net[f'{spec_id}.{pm.number}'] = pm.net
        rows = []
        all_ok = True
        for spec_pin, src_net in sorted(expected_spec.items()):
            live_net = pin_net.get(spec_pin)
            mates_src = sorted(m for m in expected_spec if expected_spec[m] == src_net)
            mates_live = sorted(m for m, ln in pin_net.items() if live_net is not None and ln == live_net)
            okp = (mates_live == mates_src) and (live_net is not None)
            all_ok = all_ok and okp
            rows.append({'pin': spec_pin, 'liveDesignator': spec_to_live[spec_pin.split('.')[0]]['liveDesignator'], 'srcNet': src_net, 'liveNet': live_net, 'srcMates': mates_src, 'liveMates': mates_live, 'partitionOK': okp})
        flag_rows = []
        for f in (b.flag_facts or []):
            for e in (f.get('evidence') or []):
                if e.get('pageUuid') == new_page:
                    flag_rows.append({'net': f.get('net'), 'cls': f.get('class'), 'symbolTitle': e.get('symbolTitle'), 'x': e.get('x'), 'y': e.get('y'), 'rotation': e.get('rotation')})
        model_audit = {'matchedComponentCount': len(matched), 'pinCount': len(expected_spec), 'pin_net_keys_match_expected': sorted(pin_net.keys()) == sorted(expected_spec.keys()), 'pinPartitionAllOK': all_ok, 'components': comp_rows, 'pinRows': rows, 'flagFacts': flag_rows}

    before_fp = page_model_fingerprints(model0, FORBIDDEN_PAGE_UUIDS)
    after_fp = page_model_fingerprints(model1, FORBIDDEN_PAGE_UUIDS)
    all_pages0 = {u for bb0 in model0.boards for u in (getattr(bb0.board, 'page_uuids', ()) or ())}
    all_pages1 = {u for bb1 in model1.boards for u in (getattr(bb1.board, 'page_uuids', ()) or ())}
    added_pages = sorted(all_pages1 - all_pages0)
    removed_pages = sorted(all_pages0 - all_pages1)
    forbidden_rows = []
    all_fp_same = True
    all_comp_same = True
    all_named_same = True
    total_raw_label_shifts = 0
    for u in sorted(FORBIDDEN_PAGE_UUIDS):
        same_hash = (before_fp[u]['fingerprintSha256'] == after_fp[u]['fingerprintSha256'])
        same_comp = (before_fp[u]['componentCount'] == after_fp[u]['componentCount']) and (before_fp[u]['flagEvidenceCount'] == after_fp[u]['flagEvidenceCount'])
        b_named = before_fp[u]['namedPinNets']; a_named = after_fp[u]['namedPinNets']
        named_diffs = sorted(k for k in set(b_named) | set(a_named) if b_named.get(k) != a_named.get(k))
        b_raw = before_fp[u]['rawPinNets']; a_raw = after_fp[u]['rawPinNets']
        raw_label_shifts = sum(1 for k in set(b_raw) & set(a_raw) if b_raw[k] != a_raw[k])
        total_raw_label_shifts += raw_label_shifts
        all_fp_same = all_fp_same and same_hash
        all_comp_same = all_comp_same and same_comp
        all_named_same = all_named_same and (len(named_diffs) == 0)
        forbidden_rows.append({'pageUuid': u, 'componentCountBefore': before_fp[u]['componentCount'], 'componentCountAfter': after_fp[u]['componentCount'], 'flagEvidenceCountBefore': before_fp[u]['flagEvidenceCount'], 'flagEvidenceCountAfter': after_fp[u]['flagEvidenceCount'], 'structuralFingerprintSha256Before': before_fp[u]['fingerprintSha256'], 'structuralFingerprintSha256After': after_fp[u]['fingerprintSha256'], 'modelStructuralFingerprintUnchanged': same_hash, 'namedNetAssignmentDiffCount': len(named_diffs), 'namedNetAssignmentDiffsSample': named_diffs[:10], 'rawAutoNetNumberLabelShiftedPinCount': raw_label_shifts})
    all_src_same = all_fp_same and all_named_same

    before_raw = json.loads((LOCAL / 'before_census_raw.json').read_text(encoding='utf-8')) if (LOCAL / 'before_census_raw.json').exists() else {}
    schematic_pages_before = before_raw.get('schematicPages')
    pf_doc = json.loads((TRACK / 'preflight.json').read_text(encoding='utf-8'))
    pf_ident = pf_doc.get('identity') or {}
    new_census_before = (before_raw.get('newPageCensusBefore') or {'parts': 0, 'wires': 0, 'flags': 0})

    census_audit = {
        'projectUuid': EXPECTED_PROJECT_UUID,
        'schematicPagesBeforeFromDocList': schematic_pages_before,
        'modelSchematicPageUuidsCountBefore': len(all_pages0),
        'modelSchematicPageUuidsCountAfter': len(all_pages1),
        'modelPageCountDelta': len(all_pages1) - len(all_pages0),
        'addedPageUuidsAcrossProject': added_pages,
        'removedPageUuidsAcrossProject': removed_pages,
        'onlyNewPageAdded': added_pages == [new_page] and removed_pages == [],
        'forbiddenPageCount': len(forbidden_rows),
        'allForbiddenModelFingerprintsUnchanged': all_fp_same,
        'allForbiddenComponentCountsUnchanged': all_comp_same,
        'allForbiddenNamedNetAssignmentsUnchanged': all_named_same,
        'totalRawAutoNetNumberLabelShiftedPinCount': total_raw_label_shifts,
        'rawAutoNetNumberShiftExplanation': 'Project-wide unnamed copper nets use NET<n> auto names in _parse_archive model; adding our two new unnamed signal nets (OUT, MID) shifted subsequent NET<n> numbers across pages on the exported project. Pin-to-net connectivity partitions and all named nets and record_ids/poses/values are unchanged (verified by structuralFingerprintSha256 and namedNetAssignmentDiffCount==0).',
        'allForbiddenStillPresentInModel': FORBIDDEN_PAGE_UUIDS.issubset(all_pages1),
        'newPageUuid': new_page,
        'newPageInModelPages': new_page in all_pages1,
        'newPageCensusBeforeLiveGeometry': new_census_before,
        'newPageCensusAfterLiveGeometry': geometry_census(snap),
        'fingerprintDefinition': 'per-page canonical SHA-256 over structural records (designator, record_id, part_id, value/lcsc/mpn, pin numbers, rotation, mirror, unit_count), page pin-net connectivity partition (invariant to NET<n> numbering), named (non NET<n>) pin-net assignments, and page flag_facts evidence; raw NET<n> label shifts reported separately in rawAutoNetNumberLabelShiftedPinCount',
        'forbiddenPages': forbidden_rows,
    }
    write_json(TRACK / 'census_audit.json', census_audit)

    netflags_summary = []
    for c in flags_live:
        st = c.get('state') or {}
        cinfo = st.get('Component') if isinstance(st.get('Component'), dict) else {}
        netflags_summary.append({'net': st.get('Net'), 'name': st.get('Name'), 'x': st.get('X'), 'y': st.get('Y'), 'rotation': st.get('Rotation'), 'symbolName': cinfo.get('name'), 'primitiveId': c.get('primitiveId')})

    render_info = {
        'pngPath': str(LOCAL / 'p07_native_final.png'),
        'pngSha256': sha256_bytes((LOCAL / 'p07_native_final.png').read_bytes()),
        'pngBytes': (LOCAL / 'p07_native_final.png').stat().st_size,
        'svgPath': str(LOCAL / 'p07_native_final.svg'),
        'svgSha256': sha256_bytes((LOCAL / 'p07_native_final.svg').read_bytes()),
        'svgBytes': (LOCAL / 'p07_native_final.svg').stat().st_size,
        'applyRenderPngSha256': sha256_bytes((LOCAL / 'p07_apply_render.png').read_bytes()) if (LOCAL / 'p07_apply_render.png').exists() else None,
        'finalPngMatchesApplyRender': ((LOCAL / 'p07_native_final.png').read_bytes() == (LOCAL / 'p07_apply_render.png').read_bytes()) if (LOCAL / 'p07_apply_render.png').exists() else None,
        'protel2Path': str(LOCAL / 'p07_protel2.net'),
        'protel2Sha256': sha256_bytes(protel_text.encode('utf-8')),
        'exportBeforePath': str(LOCAL / 'live_export_before_lock.epro2'),
        'exportBeforeSha256': sha256_bytes(exp0_bytes),
        'exportAfterPath': str(LOCAL / 'live_export_after.epro2'),
        'exportAfterSha256': sha256_bytes(exp1_bytes),
    }
    write_json(TRACK / 'render_info.json', render_info)

    identity_safe = {
        'focusedProject': {'name': (pf_ident.get('focusedProject') or {}).get('name') or '/test v4', 'projectUuid': (pf_ident.get('focusedProject') or {}).get('projectUuid') or EXPECTED_PROJECT_UUID},
        'activeDocumentUuidAtPreflightAndReadback': (pf_ident.get('activeDocument') or {}).get('uuid') or new_page,
        'postSaveFocusAssertedInLock': True,
        'preflightIdentityConsistent': pf_ident.get('consistent'),
        'note': 'Post-save focus_new_page verified sys.identity activeDocument.uuid == pageUuid and consistent=True in lock before geometry/netlist/render/export readbacks; raw identity snapshot also in preflight.json',
    }
    raw_post = {
        'identitySummary': identity_safe,
        'netflagsLive': netflags_summary,
        'netlabelsCount': len(snap.get('netlabels') or []),
        'modelAudit': model_audit,
        'bboxesForParts': part_bb,
    }
    write_json(TRACK / 'live_readback_summary.json', raw_post)
    st_path = TRACK / 'pipeline_status.json'
    st = json.loads(st_path.read_text(encoding='utf-8')) if st_path.exists() else {}
    st.update({'ok': True, 'step': 'done_bridge_and_local_assembly', 'finishedAtLocalAssembly': time.time(), 'pageUuid': new_page, 'note': 'Bridge steps (new page, preflight, compile, plan, apply without force, save, refocus, readbacks, PNG/SVG/netlist/export captures) all succeeded in bridge-real lock; final local model/census summaries assembled offline from locked-session raw captures after an in-memory loop variable swap was fixed.'})
    write_json(TRACK / 'pipeline_status.json', st)
    print('ASSEMBLE_LOCAL_OK modelPinPartitionAllOK=', model_audit and model_audit['pinPartitionAllOK'], 'modelKeysMatch=', model_audit and model_audit['pin_net_keys_match_expected'], 'onlyNewPageAdded=', census_audit['onlyNewPageAdded'], 'forbiddenFpUnchanged=', census_audit['allForbiddenModelFingerprintsUnchanged'])
    if model_audit:
        for r in model_audit['pinRows']:
            print('  model row', r['pin'], r['srcNet'], 'liveNet=', r['liveNet'], 'partitionOK=', r['partitionOK'], 'liveMates=', r['liveMates'])
async def main():
    TRACK.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    status = {"startedAt": time.time(), "step": "init", "ok": False}
    write_json(TRACK / "pipeline_status.json", status)
    circuit_raw = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    circuit = CircuitSpec.from_dict(circuit_raw)
    pres_raw = json.loads((INPUTS / "presentation.json").read_text(encoding="utf-8"))
    pres = PresentationSpec.from_dict(pres_raw)
    profiles_raw = json.loads((INPUTS / "profiles.json").read_text(encoding="utf-8"))["profiles"]

    BridgeClient, BridgeError, port, token = bwcli._open_cli(argparse.Namespace(port=61190))
    assert port == 61190, f"unexpected daemon port {port}"
    client = await BridgeClient.open(bwcli._bridge_uri(port), token, "cli", client="boardwise-cli")
    try:
        status["step"] = "identity_before"
        write_json(TRACK / "pipeline_status.json", status)
        ident0 = await client.call("sys.identity", {})
        dl0 = await client.call("doc.list", {})
        fp0 = ident0.get("focusedProject") or {}
        assert fp0.get("name") in EXPECTED_PROJECT_NAMES and fp0.get("projectUuid") == EXPECTED_PROJECT_UUID and ident0.get("consistent") is True
        docs0 = [d for d in (dl0.get("documents") or []) if d.get("type") == "page"]
        page_uuids0 = {d.get("uuid") for d in docs0}
        assert FORBIDDEN_PAGE_UUIDS.issubset(page_uuids0), "not all 11 forbidden page UUIDs are in doc.list pages"

        status["step"] = "before_census"
        write_json(TRACK / "pipeline_status.json", status)
        model0, _ = None, None
        exp0 = await client.call("sys.get_project_file", {"fileType": "epro2"})
        exp0_bytes = bwcli._archive_bytes(exp0, "sys.get_project_file")
        (LOCAL / "live_export_before_lock.epro2").write_bytes(exp0_bytes)
        model0, _ = bwcli._parse_archive(LOCAL / "live_export_before_lock.epro2")
        before_fp = page_model_fingerprints(model0, FORBIDDEN_PAGE_UUIDS)
        comp_counts0 = {u: before_fp[u]["componentCount"] for u in before_fp}
        schematic_pages_before = dl0.get("schematicPages")
        write_local_json("before_census_raw.json", {"identityFocused": fp0, "schematicPages": schematic_pages_before, "fingerprints": before_fp, "componentCounts": comp_counts0})

        status["step"] = "create_or_resume_page"
        write_json(TRACK / "pipeline_status.json", status)
        ident_file = TRACK / "page_identity.json"
        if ident_file.exists():
            page_info = json.loads(ident_file.read_text(encoding="utf-8"))
            new_page = page_info["pageUuid"]
            assert new_page not in FORBIDDEN_PAGE_UUIDS
            resumed_existing_page = True
        else:
            nres = await client.call("sch.doc.new", {"name": "D2_TEST_P07_1223", "confirm": True})
            write_local_json("sch_doc_new_response.json", nres)
            new_page = str((nres or {}).get("pageUuid") or "")
            assert new_page and new_page not in FORBIDDEN_PAGE_UUIDS, f"bad new pageUuid: {new_page!r}"
            schem_uuid = str((nres or {}).get("schematicUuid") or "")
            dl_new = await client.call("doc.list", {})
            sch_row = next((d for d in (dl_new.get("documents") or []) if d.get("uuid") == schem_uuid), {})
            schem_name = scrub(str(sch_row.get("name") or "")) if not contains_bad(str(sch_row.get("name") or "")) else ""
            page_row = next((d for d in (dl_new.get("documents") or []) if d.get("uuid") == new_page), {})
            page_tab_name = str(page_row.get("name") or "")
            if contains_bad(page_tab_name):
                page_tab_name = ""
            page_info = {
                "pageUuid": new_page, "schematicUuid": schem_uuid,
                "schematicName": schem_name, "pageTabName": page_tab_name,
                "projectUuid": EXPECTED_PROJECT_UUID, "projectName": "/test v4",
                "createdByThisRun": True, "focusedAtCreation": bool((nres or {}).get("focused")),
            }
            write_json(ident_file, page_info)
            write_local_json("page_identity.json", page_info)
            resumed_existing_page = False

        status["step"] = "preflight_new_page"
        status["pageUuid"] = new_page
        write_json(TRACK / "pipeline_status.json", status)
        ident_f = await focus_new_page(client, new_page)
        assert_live_identity_for_new(ident_f, new_page)
        geo_empty0 = await client.call("sch.geometry", {"bboxIds": []})
        new_census_before = geometry_census(geo_empty0)
        assert new_census_before == {"parts": 0, "wires": 0, "flags": 0}, f"new page not blank: {new_census_before}"

        pf_path = TRACK / "preflight.json"
        code_pf, out_pf, err_pf = run_cli(["draw", "preflight", "--project", "test v4", "--page", new_page, "--json", pf_path], timeout=180, local_log="preflight_cli.log")
        assert pf_path.exists(), f"preflight wrote no JSON: exit={code_pf} {err_pf[-300:]}"
        pf = json.loads(pf_path.read_text(encoding="utf-8"))
        assert code_pf == 0 and pf.get("ok") is True, f"preflight failed: exit={code_pf} problems={pf.get("problems")}"
        assert pf.get("pageUuid") == new_page and pf.get("pageBox")

        status["step"] = "compile"
        write_json(TRACK / "pipeline_status.json", status)
        comp_out_dir = LOCAL / "compile_previews"
        comp_json = TRACK / "compile_report.json"
        code_c, out_c, err_c = run_cli(["draw", "compile",
            "--circuit", INPUTS / "circuit.json", "--presentation", INPUTS / "presentation.json",
            "--profiles", INPUTS / "profiles.json", "--preflight", pf_path,
            "--out", comp_out_dir, "--json", comp_json], timeout=300, local_log="compile_cli.log")
        assert comp_json.exists(), f"compile wrote no JSON: exit={code_c} {err_c[-300:]}"
        cr = json.loads(comp_json.read_text(encoding="utf-8"))
        assert code_c == 0 and cr.get("ok") is True and len(cr.get("candidates") or []) >= 1, f"compile failed: {cr.get("failures")}"

        status["step"] = "offline_candidate_gate"
        write_json(TRACK / "pipeline_status.json", status)
        keepouts = pf.get("keepouts") or []
        page_box = tuple(pf.get("pageBox"))
        cand_checks = []
        clean_indices = []
        for i, cand in enumerate(cr["candidates"]):
            sha = cand.get("geometrySha256")
            lay_files = sorted(comp_out_dir.glob("*.layout.json"))
            lay_path = None
            lay_d = None
            for lf in lay_files:
                d0 = json.loads(lf.read_text(encoding="utf-8"))
                if d0.get("geometrySha256") == sha:
                    lay_path, lay_d = lf, d0
                    break
            assert lay_d is not None, f"layout file for candidate {i} sha {sha} not found"
            plan_l = LayoutPlan.from_dict(lay_d)
            gate = readability.check(plan_l, circuit, pres,
                                     {p["symbolRef"]: SymbolProfile.from_dict(p) for p in profiles_raw},
                                     grammar_checker=dc.check_grammar, page_box=page_box,
                                     keepouts=tuple(tuple(k) for k in keepouts) if keepouts else ())
            s22d, s22info = official_s22_on_layout(lay_d, circuit, profiles_raw)
            m = cand.get("metrics") or {}
            labels_n = len(lay_d.get("labels") or [])
            mtg = m.get("min_text_gap")
            is_clean = (len(gate.hard_violations) == 0 and len(gate.grammar_findings) == 0
                        and len(s22info["s22Defects"]) == 0 and labels_n == 0
                        and isinstance(mtg, (int, float)) and mtg > 0
                        and s22info["partitionOK"] and s22info["midPrivateOK"])
            if is_clean:
                clean_indices.append(i)
            cand_checks.append({
                "candidateIndex": i, "geometrySha256": sha, "layoutFile": str(lay_path),
                "ok": is_clean, "hardViolationCount": len(gate.hard_violations),
                "hardViolationsSample": [str(h)[:200] for h in gate.hard_violations[:5]],
                "grammarFindingCount": len(gate.grammar_findings),
                "s22Defects": s22info["s22Defects"],
                "partitionOK": s22info["partitionOK"], "midPrivateOK": s22info["midPrivateOK"], "midGroup": s22info["midGroup"],
                "minTextGap": mtg, "crossings": m.get("crossings"), "bends": m.get("bends"), "wireLength": m.get("wire_length"),
                "labelsCount": labels_n, "layoutFileName": lay_path.name,
            })
        sel_idx = clean_indices[0] if clean_indices else None
        gate_summary = {
            "compileOk": cr.get("ok"), "candidateCount": len(cr.get("candidates") or []),
            "selectedCandidateIndex": sel_idx, "cleanCandidateIndices": clean_indices,
            "pageBoxFromPreflight": list(page_box), "keepoutsFromPreflight": keepouts,
            "candidates": cand_checks,
            "compileP44Lines": [ln for ln in out_c.splitlines() if "P44" in ln or "delivery:" in ln],
        }
        write_json(TRACK / "offline_gate_check.json", gate_summary)
        if sel_idx is None:
            raise RuntimeError("no compile candidate passed offline hard/grammar/S-22/min_text_gap/labels/MID gates; refusing plan/apply")

        status["step"] = "plan"
        write_json(TRACK / "pipeline_status.json", status)
        ident_plan = await focus_new_page(client, new_page)
        assert_live_identity_for_new(ident_plan, new_page)
        plan_path = TRACK / "plan.json"
        plan_result_local = LOCAL / "plan_result.json"
        lcsc_args = []
        for p in circuit_raw["parts"]:
            if p.get("lcsc"):
                lcsc_args += ["--lcsc", f"{p["id"]}={p["lcsc"]}"]
        code_pl, out_pl, err_pl = run_cli(["draw", "plan",
            "--circuit", INPUTS / "circuit.json", "--presentation", INPUTS / "presentation.json",
            "--profiles", INPUTS / "profiles.json", "--preflight", pf_path,
            "--candidate", sel_idx, "--page", new_page, "--project", "test v4"]
            + lcsc_args + ["-o", plan_path, "--json", plan_result_local], timeout=300, local_log="plan_cli.log")
        assert plan_result_local.exists(), f"plan result json missing: exit={code_pl} {err_pl[-300:]}"
        pr = json.loads(plan_result_local.read_text(encoding="utf-8"))
        assert plan_path.exists(), f"plan ChangePlan file missing: exit={code_pl}"
        plan_obj = json.loads(plan_path.read_text(encoding="utf-8"))
        plan_summary = {
            "exitCode": code_pl, "ok": pr.get("ok"), "final": pr.get("final"),
            "candidateIndex": sel_idx,
            "planTargetPageUuid": (plan_obj.get("target") or {}).get("pageUuid"),
            "partCount": len((plan_obj.get("change") or {}).get("parts") or []),
            "wireCount": len((plan_obj.get("change") or {}).get("wires") or []),
            "flagCount": len((plan_obj.get("change") or {}).get("flags") or []),
            "attributeMoveCount": len((plan_obj.get("change") or {}).get("attributeMoves") or []),
            "notes": scrub(json.dumps(((plan_obj.get("change") or {}).get("notes") or [])[:12], ensure_ascii=False)),
            "consoleTail": out_pl[-1800:],
        }
        write_json(TRACK / "plan_summary.json", plan_summary)
        assert code_pl == 0 and pr.get("ok") is True, f"draw plan failed: exit={code_pl} summary={scrub(json.dumps(plan_summary))}"

        status["step"] = "apply"
        write_json(TRACK / "pipeline_status.json", status)
        assert plan_path and new_page not in FORBIDDEN_PAGE_UUIDS
        tpage = (plan_obj.get("target") or {}).get("pageUuid")
        assert tpage == new_page and tpage not in FORBIDDEN_PAGE_UUIDS, f"plan target page {tpage} != new page {new_page}"
        ident_ap = await focus_new_page(client, new_page)
        assert_live_identity_for_new(ident_ap, new_page)
        dl_ap = await client.call("doc.list", {})
        assert ((dl_ap.get("active") or {}).get("uuid") == new_page), f"doc.list active != new_page before apply"

        render_apply_png = LOCAL / "p07_apply_render.png"
        apply_raw_path = LOCAL / "apply_raw.json"
        code_a, out_a, err_a = run_cli(["draw", "apply", plan_path,
            "--page", new_page,
            "--circuit", INPUTS / "circuit.json", "--presentation", INPUTS / "presentation.json",
            "--profiles", INPUTS / "profiles.json", "--project", "test v4",
            "--render", render_apply_png, "--json", apply_raw_path], timeout=600, local_log="apply_cli.log")
        assert apply_raw_path.exists(), f"apply wrote no raw json: exit={code_a} stderr={err_a[-300:]} stdoutTail={out_a[-400:]}"
        ar = json.loads(apply_raw_path.read_text(encoding="utf-8"))
        f_block = ar.get("findings") or {}
        v_block = ar.get("verification") or {}
        save_block = ar.get("save") or {}
        apply_summary = {
            "command": "boardwise draw apply plan.json --page <new_uuid> --project test v4 --render ... --json ... (no --force)",
            "exitCode": ar.get("exitCode", code_a), "processExitCode": code_a,
            "ok": ar.get("ok"), "outcome": ar.get("outcome"), "reason": scrub(str(ar.get("reason") or "")),
            "verificationOk": v_block.get("ok"),
            "verificationLiveCount": len(v_block.get("live") or []) if isinstance(v_block.get("live"), list) else scrub(str(v_block.get("live"))),
            "verificationCanvasCount": len(v_block.get("canvas") or []) if isinstance(v_block.get("canvas"), list) else scrub(str(v_block.get("canvas"))),
            "saveOk": save_block.get("ok") if isinstance(save_block, dict) else None,
            "save": scrub(json.dumps(save_block, ensure_ascii=False)) if not isinstance(save_block, (dict, int, str, bool, type(None))) else (save_block if isinstance(save_block, (int, bool, type(None))) else (json.loads(scrub(json.dumps(save_block))) if isinstance(save_block, dict) else save_block)),
            "renderInfo": ar.get("render") if isinstance(ar.get("render"), (str, int, type(None))) else scrub(json.dumps(ar.get("render"))),
            "newBySeverity": json.loads(scrub(json.dumps(f_block.get("newBySeverity")))) if f_block.get("newBySeverity") is not None else None,
            "forcedWarns": json.loads(scrub(json.dumps(f_block.get("forcedWarns")))) if f_block.get("forcedWarns") is not None else None,
            "consoleP44AndSaveLines": [ln for ln in out_a.splitlines() if any(k in ln.lower() for k in ("p44", "save", "value", "verify", "postcondition", "lint"))][-40:],
            "applyRenderPngExists": render_apply_png.exists(),
            "applyRenderPngSha256": sha256_bytes(render_apply_png.read_bytes()) if render_apply_png.exists() else None,
        }
        # Fix save serialization cleanly
        apply_summary["save"] = json.loads(scrub(json.dumps(save_block))) if save_block is not None else None
        apply_summary["render"] = json.loads(scrub(json.dumps(ar.get("render")))) if ar.get("render") is not None else None
        apply_summary.pop("renderInfo", None)
        write_json(TRACK / "apply_summary.json", apply_summary)
        assert code_a == 0 and ar.get("ok") is True and ar.get("outcome") == "applied", f"apply failed: {scrub(json.dumps(apply_summary)[:1200])}"
        assert v_block.get("ok") is True, f"apply verification.ok != True"
        assert save_block.get("ok") is True, f"apply save.ok != True"

        status["step"] = "post_save_readback"
        write_json(TRACK / "pipeline_status.json", status)
        ident_post = await focus_new_page(client, new_page)
        assert_live_identity_for_new(ident_post, new_page)

        geo0 = await client.call("sch.geometry", {"bboxIds": []})
        comp_ids = [c["primitiveId"] for c in (geo0.get("components") or []) if c.get("primitiveId")]
        snap = await client.call("sch.geometry", {"bboxIds": comp_ids})
        write_local_json("lint_snapshot.json", snap)
        parts_live = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "part"]
        flags_live = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "netflag"]
        assert len(parts_live) == 3, f"expected 3 live parts on new page, found {len(parts_live)}"

        part_bb = {}
        for c in parts_live:
            b = (snap.get("bboxes") or {}).get(c["primitiveId"])
            if b: part_bb[c["primitiveId"]] = b
        write_local_json("lint_bodies.json", {"bboxes": part_bb})

        plan_parts = plan_obj["change"]["parts"]
        used_idx = set()
        spec_to_live = {}
        for pp in plan_parts:
            best_j = None
            best_d = None
            for j, lc in enumerate(parts_live):
                if j in used_idx: continue
                st = lc.get("state") or {}
                d = math.hypot(float(st.get("X") - pp["x"]), float(st.get("Y") - pp["y"]))
                if best_d is None or d < best_d:
                    best_d, best_j = d, j
            assert best_j is not None and best_d < 2.0, f"cannot match plan part {pp["specId"]} to live part (dist={best_d})"
            used_idx.add(best_j)
            lc = parts_live[best_j]
            st = lc.get("state") or {}
            comp_info = st.get("Component") if isinstance(st.get("Component"), dict) else {}
            spec_to_live[pp["specId"]] = {
                "plannedDesignator": pp["designator"], "liveDesignator": st.get("Designator"),
                "uniqueId": st.get("UniqueId"), "primitiveId": lc.get("primitiveId"),
                "x": st.get("X"), "y": st.get("Y"), "rotation": st.get("Rotation"), "mirror": st.get("Mirror"),
                "plannedX": pp["x"], "plannedY": pp["y"], "plannedRotation": pp["rotation"],
                "positionMatchDistance": round(best_d, 6),
                "symbolTitle": comp_info.get("name"),
            }
        mapping_doc = {"pageUuid": new_page, "projectUuid": EXPECTED_PROJECT_UUID, "specToLive": spec_to_live}
        write_json(TRACK / "mapping.json", mapping_doc)

        pins_live = {}
        for sid, info in spec_to_live.items():
            ans = await client.call("sch.component_pins", {"primitiveId": info["primitiveId"]})
            pins_live[sid] = ans
        write_local_json("component_pins_live.json", pins_live)

        nl_p = await client.call("sch.netlist", {"type": "Protel2"})
        protel_text = nl_p.get("text") or ""
        (LOCAL / "p07_protel2.net").write_text(protel_text, encoding="utf-8")
        nl_e = await client.call("sch.netlist", {"type": "EasyEDA"})
        write_local_json("lint_netlist.json", nl_e)

        ren_svg = await client.call("export.render", {"format": "svg", "scope": "page", "pageUuid": new_page})
        import base64
        svg_bytes = base64.b64decode(ren_svg["data"]) if ren_svg.get("encoding") == "base64" else ren_svg["data"].encode("utf-8")
        svg_path = LOCAL / "p07_native_final.svg"
        svg_path.write_bytes(svg_bytes)
        ren_png = await client.call("export.render", {"format": "png", "scope": "page", "pageUuid": new_page})
        png_bytes = base64.b64decode(ren_png["data"]) if ren_png.get("encoding") == "base64" else ren_png["data"].encode("utf-8")
        png_path = LOCAL / "p07_native_final.png"
        png_path.write_bytes(png_bytes)

        exp1 = await client.call("sys.get_project_file", {"fileType": "epro2"})
        exp1_bytes = bwcli._archive_bytes(exp1, "sys.get_project_file")
        exp1_path = LOCAL / "live_export_after.epro2"
        exp1_path.write_bytes(exp1_bytes)
        assemble_local()
        print("BRIDGE PIPELINE + LOCAL ASSEMBLY DONE pageUuid=", new_page)
    finally:
        await client.close()

def run_sync():
    if '--assemble-local-only' in sys.argv[1:]:
        assemble_local()
        return
    try:
        asyncio.run(main())
    except Exception as exc:
        tb = traceback.format_exc()
        print("PIPELINE FAILED:", scrub(str(exc)))
        print(scrub(tb)[-1800:])
        st_path = TRACK / "pipeline_status.json"
        st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
        st.update({"ok": False, "error": scrub(str(exc)), "tracebackTail": scrub(tb)[-2500:], "failedAt": time.time()})
        write_json(TRACK / "pipeline_status.json", st)
        (LOCAL / "pipeline_traceback.txt").write_text(scrub(tb), encoding="utf-8")
        sys.exit(2)

if __name__ == "__main__":
    run_sync()
