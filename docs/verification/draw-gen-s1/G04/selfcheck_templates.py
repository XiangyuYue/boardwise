#!/usr/bin/env python3
"""G04 模板与通用绘制 SOP 可重跑自检脚本（只读仓库文件；带 --out 时写自检结果 JSON）。

检查项：
1. 3 个 JSON 模板可被 json.loads 解析且必填字段齐全、示例 parts/ref/nets 只用通用占位符；
2. 2 个 MD 模板关键合同段落齐全；
3. workflow.md 中每条具体 boardwise 命令行/反引号命令与附录表参数均可在现场 --help 回执（cli_help_receipts.json）中找到对应选项；
4. 禁读黑名单路径只以行内代码出现、无 Markdown 死链、无 easyedatool 命令或 TOML 格式示范；
5. 手册引用的生产 schema 字段（CircuitSpec to_jsonable 键、SERIES_BRANCH_KEYS、PresentationSpec 关键字段）与源码一致。
"""
import argparse, json, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
WT = HERE.parents[3]
TPL = WT / 'docs/draw-agent-templates'
SOP = WT / 'docs/draw-agent-workflow.md'

def walk_strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from walk_strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk_strings(v)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    results = {'schema': 'boardwise.g04TemplateSelfCheck/1', 'checks': [], 'ok': True}
    def record(name, ok, detail):
        results['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
        if not ok: results['ok'] = False

    # 1. JSON templates
    json_files = ['design-intent.template.json', 'symbol-pin-evidence.template.json', 'drawing-submission.template.json']
    parsed = {}
    for fn in json_files:
        p = TPL / fn
        try:
            obj = json.loads(p.read_text(encoding='utf-8'))
            parsed[fn] = obj
            record(f'json-parse:{fn}', True, f'keys={len(obj)}, lines={len(p.read_text(encoding="utf-8").splitlines())}')
        except Exception as e:
            record(f'json-parse:{fn}', False, str(e))

    di = parsed.get('design-intent.template.json', {})
    di_req = ['source','identity','requirements','assumptions','needs_user_decision','parts','symbolProfiles','nets','explicit_nc','unmentioned_pins','knownSliceOutsidePins','power','ground','signalLabelAllowlist','forbiddenLabelNets','isolationDomains','topology','pairedBranches','styleAndPage','reviewBaseline']
    missing_di = [k for k in di_req if k not in di]
    record('design-intent-required-keys', not missing_di, {'missing': missing_di})
    di_part_refs = [p.get('ref','') for p in di.get('parts',[])]
    record('design-intent-placeholder-purity', all(r.startswith('<') for r in di_part_refs) and list(di.get('nets',{}).keys()) == ['<NET_NAME>'], {'partRefs': di_part_refs, 'netKeys': list(di.get('nets',{}).keys())})
    topo = di.get('topology', {})
    record('design-intent-topology-three-sentences', all(k in topo['islandDecisions'][0] for k in ['functionalReason','spatialSignalRelation','expectedVisualResult']), list(topo.get('islandDecisions',[{}])[0].keys()))
    top_m = topo['mainPaths'][0]
    record('design-intent-attachments-three-keys', set(top_m['attachments'][0].keys()) == {'part','pin','side'}, list(top_m['attachments'][0].keys()))

    spe = parsed.get('symbol-pin-evidence.template.json', {})
    spe_p = spe.get('parts', [{}])[0]
    record('symbol-evidence-categories', all(k in spe_p.get('categoryChecks', {}) for k in ['diodeOrLedKA','mosGdsAndBodyDiode','optoInputVsOutputSide','transformerWindingsAndDots','opampSupplyOffsetCompPins','connectorPinOrder']), list(spe_p.get('categoryChecks', {}).keys()))

    ds = parsed.get('drawing-submission.template.json', {})
    record('submission-no-self-accepted', 'accepted' not in ds.get('statusEnumAllowedForExecutor', []), ds.get('statusEnumAllowedForExecutor'))
    nc = ds.get('fourLayerVerification', {}).get('layerC_persistenceAndProtel2Reload', {}).get('negativeControls', [])
    record('submission-two-negative-controls', len(nc) >= 2, len(nc))

    # 2. MD templates
    dp = (TPL / 'drawing-plan.template.md').read_text(encoding='utf-8')
    vs = (TPL / 'visual-selfcheck.template.md').read_text(encoding='utf-8')
    dp_tokens = ['功能理由','空间/信号关系','预期图形结果','S-22','5 网格','attachments','契约实测','落图顺序','三句话','双真相','两岛']
    vs_tokens = ['原生','Global Net Name','export.render','skipped','expectedNetlistChecked','P44','S-22','逐岛','修复优先级','accepted','两']
    record('drawing-plan-tokens', all(t in dp for t in dp_tokens), [t for t in dp_tokens if t not in dp])
    record('visual-selfcheck-tokens', all(t in vs for t in vs_tokens), [t for t in vs_tokens if t not in vs])

    # 3. CLI flags check against cli_help_receipts.json
    receipts = json.loads((HERE / 'cli_help_receipts.json').read_text(encoding='utf-8'))
    help_flags = {}
    for r in receipts['results']:
        argv = r['argv']
        if argv[0] == 'boardwise' and argv[-1] == '--help' and r.get('exitCode') == 0:
            cmd = ' '.join(argv[:-1])
            help_flags[cmd] = set(re.findall(r'--[a-zA-Z][a-zA-Z0-9-]*', r['stdout']))
    record('help-receipts-count', len(help_flags) >= 30, len(help_flags))

    sop_text = SOP.read_text(encoding='utf-8')
    # collect candidate command strings: code block lines starting with boardwise + inline code spans starting with boardwise
    cand = []
    for ln_no, line in enumerate(sop_text.splitlines(), 1):
        s = line.strip()
        if s.startswith('boardwise '):
            cand.append((ln_no, s))
        for m in re.finditer(r'`(boardwise [^`]+)`', line):
            cand.append((ln_no, m.group(1)))
    # longest matching known help command prefix
    known_cmds = sorted(help_flags.keys(), key=len, reverse=True)
    bad_flags = []
    checked_cmds = 0
    for ln_no, cmdstr in cand:
        if '<子命令>' in cmdstr or cmdstr.startswith('boardwise ...'):
            continue
        matched = None
        for k in known_cmds:
            if cmdstr == k or cmdstr.startswith(k + ' '):
                matched = k
                break
        if not matched:
            # allow generic reference like 'boardwise ...'
            bad_flags.append({'line': ln_no, 'cmd': cmdstr[:120], 'error': 'no matching --help command'})
            continue
        used = set(re.findall(r'--[a-zA-Z][a-zA-Z0-9-]*', cmdstr))
        unknown = sorted(used - help_flags[matched])
        checked_cmds += 1
        if unknown:
            bad_flags.append({'line': ln_no, 'cmd': cmdstr[:120], 'matchedHelp': matched, 'unknownFlags': unknown})
    record('sop-command-lines-flags-verified', not bad_flags, {'checkedCommands': checked_cmds, 'failures': bad_flags})

    # Appendix A table rows check
    app_bad = []
    app_checked = 0
    in_app = False
    for ln_no, line in enumerate(sop_text.splitlines(), 1):
        if line.startswith('## 附录 A'): in_app = True
        elif line.startswith('## 附录 B'): in_app = False
        if not in_app or not line.startswith('| `boardwise '): continue
        cells = [c.strip() for c in line.split('|')]
        m_bt = re.search(r'`([^`]+)`', cells[1])
        cmd_cell = m_bt.group(1) if m_bt else cells[1].strip('`')
        opts_cell = cells[3] if len(cells) > 3 else ''
        flags_used = set(re.findall(r'--[a-zA-Z][a-zA-Z0-9-]*', opts_cell))
        if cmd_cell == 'boardwise lceda':
            allowed = set().union(*[v for k,v in help_flags.items() if k.startswith('boardwise lceda')])
        elif cmd_cell == 'boardwise draw eprj3':
            allowed = set().union(*[v for k,v in help_flags.items() if k.startswith('boardwise draw eprj3 ')])
        else:
            allowed = help_flags.get(cmd_cell)
        app_checked += 1
        if allowed is None or (flags_used - allowed):
            app_bad.append({'line': ln_no, 'cmd': cmd_cell, 'unknownFlags': sorted(flags_used - (allowed or set()))})
    record('sop-appendixA-flags-verified', not app_bad, {'checkedRows': app_checked, 'failures': app_bad})

    # 4. B-side / links / forbidden paths
    b_forbidden = ['easyedatool gen', 'easyedatool pages', 'easyedatool check', 'B_SIDE_PLAYBOOK', '[[parts]]', '[[blocks]]', '[[symbols]]']
    found_b = [t for t in b_forbidden if t in sop_text or t in dp or t in vs]
    record('no-bside-format-or-command-teaching', not found_b, found_b)
    md_links = re.findall(r'\[[^\]]*\]\(([^)]+)\)', sop_text + '\n' + dp + '\n' + vs)
    record('zero-markdown-links-in-g04-long-docs', len(md_links) == 0, md_links)
    bad_blacklist_mentions = []
    for ln_no, line in enumerate(sop_text.splitlines(), 1):
        for m in re.finditer(r'(D:/dsh/pcbclitool-re|\.tmp_ref_calib|docs/verification/ref-calib-1226|docs/verification/draw-gen-s1/G01|docs/verification/draw-gen-s1/G03|evidence/\*\*/reference)', line):
            start = m.start()
            # must be inside backtick span on this line
            before = line[:start]
            if before.count('`') % 2 == 0:
                bad_blacklist_mentions.append({'line': ln_no, 'snippet': line[max(0,start-20):start+40]})
    record('blacklist-paths-only-inline-code', not bad_blacklist_mentions, bad_blacklist_mentions)

    # 5. Production schema consistency
    sys.path.insert(0, str(WT / 'src'))
    from boardwise.core import circuitspec as cs_mod, presentationspec as ps_mod
    cs_keys = set(cs_mod.CircuitSpec().to_jsonable().keys())
    expected_cs = {'kind','specVersion','parts','nets','nc','openInterfaces','operatingConditions','draft'}
    record('circuitspec-top-level-keys-match', cs_keys == expected_cs, sorted(cs_keys))
    sb_keys = tuple(getattr(ps_mod, 'SERIES_BRANCH_KEYS'))
    record('series-branch-five-keys-match', sb_keys == ('id','from','to','parts','middleNet') and all(k in sop_text for k in sb_keys), list(sb_keys))
    ps_src = pathlib.Path(ps_mod.__file__).read_text(encoding='utf-8')
    ps_fields = ['modules','islands','mainPaths','seriesBranches','partTexts','textPlacement','labelPolicy']
    record('presentationspec-cited-fields-exist-in-source', all(f in ps_src for f in ps_fields), [f for f in ps_fields if f not in ps_src])

    # lock-run command forwarding semantics from swarm_task.py
    st_src = (WT / 'tools/swarm_task.py').read_text(encoding='utf-8')
    m = re.search(r'def _cmd_lock_run[\s\S]{0,1600}', st_src) or re.search(r'def cmd_lock_run[\s\S]{0,1600}', st_src)
    results['lockRunSourceSnippet'] = (m.group(0)[:900] if m else 'not found by name; grep lock-run below')
    if m is None:
        idx = st_src.find('"lock-run"')
        results['lockRunSourceSnippet'] = st_src[max(0,idx-100):idx+900] if idx >= 0 else st_src[max(0,st_src.find('lock-run')-100):st_src.find('lock-run')+900]

    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'ok': results['ok'], 'failed': [c for c in results['checks'] if not c['ok']], 'totalChecks': len(results['checks']), 'lockRunSnippet': results['lockRunSourceSnippet'][:500]}, ensure_ascii=False, indent=2))
    return 0 if results['ok'] else 1

if __name__ == '__main__':
    sys.exit(main())
