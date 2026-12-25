import json, sys
from pathlib import Path
ROOT = Path('E:/boardwise')
sys.path.insert(0, str(ROOT / 'docs/verification/ref-calib-1226/scripts'))
import ref_measure
MET = ROOT / 'docs/verification/ref-calib-1226/metrics'
LOGS = ROOT / '.tmp_ref_calib/logs'
RUNS = ROOT / '.tmp_ref_calib/runs'
man = json.loads((ROOT / 'docs/verification/ref-calib-1226/baseline/manifest.json').read_text(encoding='utf-8'))
rec = json.loads((MET / 'reference_run_receipts.json').read_text(encoding='utf-8'))
for r in rec['matrix']:
    case, arm = r['case'], r['arm']
    tag = case + '__' + arm
    out_dir = RUNS / case / arm
    pads_log = (LOGS / (tag + '__pads.txt')).read_text(encoding='utf-8')
    full_pads = pads_log.split('--- stdout ---\n', 1)[-1].split('\n--- stderr ---', 1)[0] if r['subcommands']['pads']['rc'] == 0 else None
    sc_path = ROOT / man['cases'][case]['sourceCircuitPath']
    m = ref_measure.measure_run(out_dir, sc_path, pads_stdout=full_pads, run_negative=True,
        check_json_path=LOGS / (tag + '__check.json'), erc_json_path=LOGS / (tag + '__erc.json'), erc_pins_json_path=LOGS / (tag + '__ercpins.json'))
    (MET / (tag + '__measure.json')).write_bytes((json.dumps(m, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    cs = m.get('checkSummary', {})
    es = m.get('ercSummary', {})
    r['measureSummary'] = {
        'pageCount': m['pageCount'], 'partCountSum': sum(p['partCount'] for p in m['pages']),
        'partitionExactGlobal': m['partitionExactGlobal'],
        'exactElectricalNets': str(m['exactElectricalNetCount']) + '/' + str(m['expectedNetCount']),
        'exactCopperOnlyNets': m['exactCopperOnlyNetCount'],
        'shortedNetPairsCount': m['shortedNetPairsCount'],
        'expectedPinCount': m['expectedPinCount'], 'unmentionedPinCount': m['unmentionedPinCount'],
        'unmentionedPinsTiedToMentionedNet': m['unmentionedPinsTiedToMentionedNet'],
        's22PassOverScope': str(m['s22']['pass']) + '/' + str(m['s22']['mentionedWiredPinScope']),
        'allNegativeControlsCaught': all(v.get('caught') for v in m.get('negativeControls', {}).values()),
        'hiddenDesignatorSum': sum(p['hiddenDesignatorCount'] for p in m['pages']),
        'designatorValueSameRowSum': sum(p['designatorValueSameRowCount'] for p in m['pages']),
        'crossNetStrictCrossings': m['geometry']['crossNetStrictCrossings'],
        'wireBodyInteriorIntersections': m['geometry']['wireBodyInteriorIntersections'],
        'textTextEstimatedOverlapCount': m['geometry']['textTextEstimatedOverlapCount'],
        'minBlockRectGap': m['geometry']['minBlockRectGap'],
        'blockRectPairsUnder100': m['geometry']['blockRectPairsUnder100'],
        'titleBlockViolationsSum': sum(m['geometry'].get(k, 0) for k in ('titleBlockKeepoutPinIntrusions', 'titleBlockKeepoutSegmentIntrusions', 'titleBlockKeepoutTextIntrusions')),
        'checkSchVsPcbDiffCount': cs.get('schematicVsPcbPinDiffCount'),
        'checkNetConflictsCount': cs.get('netConflictsCount'),
        'ercWarnings': (es or {}).get('byLevel', {}).get('warning', 0),
        'ercErrors': (es or {}).get('byLevel', {}).get('error', 0),
        'ercFatals': (es or {}).get('byLevel', {}).get('fatal', 0),
    }
    print(tag, json.dumps(r['measureSummary'], ensure_ascii=False))
(MET / 'reference_run_receipts.json').write_bytes((json.dumps(rec, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
