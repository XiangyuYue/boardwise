"""Independent supplementary run. Keep first-round code and metrics intact."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics

from boardwise.cli import _load_model
from boardwise.rules.connectivity import DuplicateDesignators
from review_l4_acceptance import ROOT, aggregate, capture, digest, freeze, save, score, validate


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def marker(version, seal):
    if freeze() != read(version):
        raise RuntimeError('review build changed')
    return {'version_sha256':digest(version),'evaluator_sha256':digest(Path(__file__)),
            'manifest_sha256':seal,'protocol_sha256':digest(ROOT/'tasks/l4_supplement.md')}


def check_designators(file, rows, report):
    """The board-wide uniqueness OK names every designator by quantification."""
    rule=DuplicateDesignators()
    selected=[(i,r) for i,r in enumerate(rows) if r['metric']=='rule' and r['expected']==rule.id and not r.get('pin')]
    if not selected or rule.id in report['rule_errors']:
        return
    model,_=_load_model(file,view='schematic',product_only=True)
    units=getattr(model,'boards',[model])
    if len(units)!=1:
        return
    model=units[0]
    outcomes=rule.outcomes(model)
    ok=(len(outcomes)==1 and outcomes[0].state=='OK' and outcomes[0].subject=='designator uniqueness')
    for index,row in selected:
        ref=row['ref']
        if ref not in model.components:
            continue
        reported=any(f['id']==rule.id and ref in f['refs'] for f in report['findings'])
        hit=any(o.state=='VIOLATION' and o.subject==ref for o in outcomes)
        if hit!=reported or not (ok or hit):
            continue
        rows[index]=dict(row,executed=True,actual=hit,correct=hit==(row['label']=='defect'),
                         status='match' if hit==(row['label']=='defect') else 'mismatch',
                         proof=next(o.message for o in outcomes if ok or o.subject==ref))


def evaluate(manifest,out,seal):
    base=ROOT/'evidence/l4_review'
    previous=read(base/'baseline.json')['archive']
    previous.extend(read(p)['sha256'] for p in (base/'first/blind').glob('case-*.json'))
    if digest(manifest)!=seal:
        raise ValueError('manifest identity mismatch')
    data=read(manifest)
    pairs=validate(data,manifest.parent,previous)
    if len({case['kind'] for _,case in pairs})<2:
        raise ValueError('at least two design types required')
    results=[]
    for i,(file,case) in enumerate(pairs,1):
        try:
            result=capture(file,case)
            check_designators(file,result['rows'],result)
        except Exception as exc:
            result=dict(id=case['id'],sha256=case['sha256'],error=f'{type(exc).__name__}: {exc}',
                        rows=[score(x,{}, {},[],set(),[]) for x in case['items']])
        if digest(file)!=case['sha256']:
            raise RuntimeError('source changed')
        save(out/f'case-{i}.json',result)
        results.append(result)
    rows=[x for r in results for x in r['rows']]
    times=[r['time_ms']['total'] for r in results if 'time_ms' in r]
    summary=dict(aggregate(rows),boards=len(results),families=len({c['family'] for _,c in pairs}),
                 kinds=len({c['kind'] for _,c in pairs}),annotator=data['annotator'],
                 total_ms=sum(times),median_ms=statistics.median(times) if times else None,
                 errors=sum('error' in r for r in results),tokens=None,engineer_minutes=None,
                 labels=dict(Counter(x['label'] for x in rows)))
    save(out/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('sha256')
    args=parser.parse_args()
    version=ROOT/'evidence/l4_review/post/version.json'
    identity=marker(version,args.sha256)
    args.out.mkdir(parents=True,exist_ok=False)
    save(args.out/'version.json',identity)
    evaluate(args.manifest,args.out,args.sha256)
    if identity!=marker(version,args.sha256) or digest(args.manifest)!=args.sha256:
        raise RuntimeError('supplement drift')
