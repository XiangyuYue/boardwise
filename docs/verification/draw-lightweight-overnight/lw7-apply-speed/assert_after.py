import json, sys
from pathlib import Path
sys.path.insert(0, r'E:/boardwise/.tmp_wt/lw7_apply_speed/src')
from boardwise.core.changeplan import ChangePlan
from boardwise.engines.draw import editor_pose

wt = Path(r'E:/boardwise/.tmp_wt/lw7_apply_speed')
tmp = wt / '.tmp_lw7s'
before = json.loads((tmp / 'before_summary.json').read_text(encoding='utf-8'))
after = json.loads((tmp / 'after_summary.json').read_text(encoding='utf-8'))
plan = ChangePlan.load(str(tmp / 'gen_plan_r1.json'))
n_parts = len(plan.change.draw_parts)
n_wires = len(plan.change.draw_wires)
n_flags = len(plan.change.draw_flags)
hidden_expected = sorted(p.designator for p in plan.change.draw_parts if not p.value_visible)
failures = []
checks = []

def check(name, cond, detail=''):
    checks.append({'name': name, 'pass': bool(cond), 'detail': detail})
    if not cond:
        failures.append(name + ': ' + str(detail))

# 1. Successful apply modes: no missing part/wire/flag and all guards active
for mode in ('match', 'match_allvis', 'mismatch', 'match_genplan'):
    v = after[mode]
    tag = v['tag']
    rep = json.loads((tmp / ('report_' + tag + '.json')).read_text(encoding='utf-8'))
    check(mode + '_ok_applied', v['rc'] == 0 and v['ok'] is True and v['outcome'] == 'applied', (v['rc'], v['ok'], v['outcome'], v['reason'], v['notesTail']))
    placed = (rep.get('write') or {}).get('placed') or []
    check(mode + '_parts_exact', len(placed) == n_parts and {p['designator'] for p in placed} == {p.designator for p in plan.change.draw_parts}, len(placed))
    pmap = {p.designator: p for p in plan.change.draw_parts}
    coords_ok = all(abs(p['x'] - pmap[p['designator']].x) < 1e-6 and abs(p['y'] - pmap[p['designator']].y) < 1e-6 and p['answered'] for p in placed)
    check(mode + '_part_coords_exact', coords_ok, placed[:2])
    conns = (rep.get('write') or {}).get('connections') or []
    wconns = [c for c in conns if c.get('kind') == 'wire']
    fconns = [c for c in conns if c.get('kind') == 'power-flag']
    check(mode + '_wires_flags_complete', len(wconns) == n_wires and len(fconns) == n_flags and v['wirePlaceCount'] == n_wires and v['flagPlaceTotal'] == n_flags, (len(wconns), len(fconns)))
    wpts = {tuple(tuple(pt) for pt in c['route']) for c in wconns}
    expected_wpts = {tuple(tuple(float(x) for x in pt) for pt in w.points) for w in plan.change.draw_wires}
    check(mode + '_wire_routes_match', wpts == expected_wpts, (len(wpts), len(expected_wpts)))
    check(mode + '_component_pins_N', v['pinsRpc'] == n_parts, v['pinsRpc'])
    check(mode + '_no_set_document_source', v['setDocSrcRpc'] == 0, v['setDocSrcRpc'])
    check(mode + '_timing_fields', v['allStepsHaveMs'] is True and isinstance(v['stageTimingsMs'], dict) and all(k in v['stageTimingsMs'] and isinstance(v['stageTimingsMs'][k], int) and v['stageTimingsMs'][k] >= 0 for k in ('preconditionsMs','partsMs','attributesMs','pinReadbackMs','wiresMs','flagsMs','verifyMs','saveMs','renderMs')), v['stageTimingsMs'])
    check(mode + '_verify_and_save_and_render', v['verificationOk'] is True and not v['pinReadbackProblems'] and not v['valueReadbackProblems'] and v['saveRpc'] == 1 and v['renderRpc'] == 1, (v['verificationOk'], v['saveRpc'], v['renderRpc']))
    gc = v['guardsChecked'] or {}
    check(mode + '_guards_all_checked', all(gc.get(k) is True for k in ('circuitSha256','presentationSha256','layoutSha256','profiles','pageUuid','census')), gc)

# 2/3. Value already matching skipped; mismatching written
check('match_setAttr_zero', after['match']['setAttrRpc'] == 0 and after['match_allvis']['setAttrRpc'] == 0, (after['match']['setAttrRpc'], after['match_allvis']['setAttrRpc']))
check('match_values_applied_and_marked', after['match']['valuesAppliedCount'] == n_parts, after['match']['valuesAppliedCount'])
rep_match = json.loads((tmp / ('report_' + after['match']['tag'] + '.json')).read_text(encoding='utf-8'))
vals = (rep_match.get('write') or {}).get('values') or []
check('match_values_flags_compat', all(x.get('alreadyMatches') is True and x.get('skippedWrite') is True and x.get('applied') is True and x.get('readBack') == x.get('value') for x in vals), vals[:1])
check('mismatch_setAttr_all_written', after['mismatch']['setAttrRpc'] == n_parts and after['mismatch']['valuesAppliedCount'] == n_parts, (after['mismatch']['setAttrRpc'], after['mismatch']['valuesAppliedCount']))
rep_mis = json.loads((tmp / ('report_' + after['mismatch']['tag'] + '.json')).read_text(encoding='utf-8'))
vals_mis = (rep_mis.get('write') or {}).get('values') or []
check('mismatch_values_marked_not_skipped', all(x.get('alreadyMatches') is False and x.get('skippedWrite') is False and x.get('applied') is True for x in vals_mis), vals_mis[:1])

# 4. Hidden values via sch.move_attribute confirmed on simulated host
check('match_hidden_8_via_move_attribute', sorted(after['match']['hiddenConfirmed'] or []) == hidden_expected and after['match']['hiddenReadBack'] == 'confirmed' and after['match']['moveAttrRpc'] == len(hidden_expected), (after['match']['hiddenConfirmed'], after['match']['moveAttrRpc']))
check('match_hidden_actually_false_on_host', all(x is False for x in (after['match']['hiddenActualInSim'] or {}).values()) and len(after['match']['hiddenActualInSim']) == len(hidden_expected), after['match']['hiddenActualInSim'])
check('allvis_zero_hide_calls', after['match_allvis']['setDocSrcRpc'] == 0 and after['match_allvis']['moveAttrRpc'] == 0 and (after['match_allvis']['hiddenConfirmed'] == []), after['match_allvis']['hiddenConfirmed'])

# 5. Pin mismatch fail-stop before any wire
pb = after['pin_bad']
check('pin_bad_fail_stop', pb['rc'] == 3 and pb['ok'] is False and pb['outcome'] == 'unknown' and pb['reason'] == 'verification_disagrees' and pb['wirePlaceCount'] == 0 and pb['flagPlaceTotal'] == 0 and pb['saveRpc'] == 0 and pb['renderRpc'] == 0, (pb['rc'], pb['reason'], pb['wirePlaceCount'], pb['flagPlaceTotal']))
check('pin_bad_still_reads_pins_once_per_part', pb['pinsRpc'] == n_parts, pb['pinsRpc'])

# 6. Postcondition mismatch never saves or claims success
pst = after['post_bad']
check('post_bad_no_fake_success', pst['rc'] == 3 and pst['ok'] is False and pst['outcome'] == 'unknown' and pst['reason'] == 'verification_disagrees' and pst['saveRpc'] == 0 and pst['renderRpc'] == 0 and pst['verificationOk'] is False, (pst['rc'], pst['reason'], pst['saveRpc'], pst['verificationOk']))

# 7. Extra: unflagged row refuses with ZERO visibility writes and ZERO source overwrites
uh = after['unflagged_hide']
check('unflagged_refuses_zero_partial_writes', uh['rc'] == 3 and uh['ok'] is False and uh['outcome'] == 'unknown' and uh['reason'] == 'value_visibility_unflagged' and uh['wirePlaceCount'] == 0 and uh['saveRpc'] == 0 and uh['setDocSrcRpc'] == 0 and uh['moveAttrRpc'] == 0, (uh['rc'], uh['reason'], uh['moveAttrRpc'], uh['setDocSrcRpc']))

# 8. Extra: wire TIMEOUT stops blind continuation immediately
wto = after['wire_timeout']
check('wire_timeout_stops_immediately_unknown', wto['rc'] == 3 and wto['ok'] is False and wto['outcome'] == 'unknown' and wto['reason'] == 'wire_write_unknown' and wto['wirePlaceCount'] == 1 and wto['flagPlaceTotal'] == 0 and wto['saveRpc'] == 0, (wto['rc'], wto['reason'], wto['wirePlaceCount'], wto['flagPlaceTotal']))

# Compare histograms for match
hist_compare = {}
keys = sorted(set(before['match']['counts']) | set(after['match']['counts']))
for k in keys:
    hist_compare[k] = {'before': before['match']['counts'].get(k, 0), 'after': after['match']['counts'].get(k, 0)}

out = {'ok': not failures, 'failures': failures, 'nChecks': len(checks), 'checks': checks, 'histCompareMatch': hist_compare, 'beforeMatch': {k: before['match'][k] for k in ('pinsRpc','setAttrRpc','setDocSrcRpc','getDocSrcRpc','geometryRpc','moveAttrRpc')}, 'afterMatch': {k: after['match'][k] for k in ('pinsRpc','setAttrRpc','setDocSrcRpc','getDocSrcRpc','geometryRpc','moveAttrRpc')}, 'matchStageTimingsMs': after['match']['stageTimingsMs']}
(tmp / 'assertions_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'ok': out['ok'], 'failures': failures, 'nChecks': len(checks), 'histCompareMatch': hist_compare, 'stageTimingsMs': after['match']['stageTimingsMs']}, ensure_ascii=False, indent=1))