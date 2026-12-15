"""Freeze a Boardwise build, then evaluate sealed offline designs without tuning."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import statistics
import time

from boardwise.cli import _load_model
from boardwise.engines.powerreview import power_review
from boardwise.engines.review import finding_refs, rules_for, run_review
from boardwise.rules.base import OutcomeRule, target_from_subject
from boardwise.rules.facts import default_library_paths

ROOT = Path(__file__).resolve().parents[1]
SEAL = '270d4430602a3bf45aa5bdedfed107944e3ec1a74e4220b9afa3904cee4c0bba'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,data):
    with path.open('x',encoding='utf8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n')


def freeze():
    files = [*sorted((ROOT/'src/boardwise').rglob('*.py')),ROOT/'tools/review_l4_acceptance.py',
             *(ROOT/f'tasks/l4_m{i}.md' for i in range(4,10)),ROOT/'contracts/module-owners.json',
             *sorted((ROOT/'tests').glob('test_power_m*.py'))]
    return dict(files={p.relative_to(ROOT).as_posix():digest(p) for p in files},
                shelves=[digest(Path(p)) if Path(p).is_file() else None for p in default_library_paths()],
                manifest_sha256=SEAL)


def score(item,report,refs,findings,executed,errors):
    metric,ref,pin=item['metric'],item['ref'],str(item.get('pin') or '')
    expected=item['expected']
    key=f'{ref}.{pin}'
    actual,proof,ran=None,None,False
    if refs.get(ref,0)==1:
        if metric in ('source','load') and report and metric+'s' in report:
            values=[r for r in report[metric+'s'] if r['pin']==key]
            confirmed=[v for v in values if v['certain']]
            if confirmed:
                actual,proof,ran=True,confirmed[0]['basis'],True
            elif not values:
                actual,proof,ran=False,'端点清单无该脚',True
            else:
                proof='仅候选'
        elif metric=='module':
            row=report.get('modules',{}).get('devices',{}).get(ref,{})
            if row.get('confirmed'):
                actual,proof,ran=row['kind'],row['basis'],True
            else:
                proof=row.get('gap')
        elif metric=='missing_current':
            row=report.get('demand_evidence',{}).get(key)
            if row and type(row.get('missing_current')) is bool:
                actual,proof,ran=row['missing_current'],row['basis'],True
        elif metric=='rule' and expected not in errors:
            hit=next((r for r in findings if r['id']==expected and ref in r['refs']
                      and (not pin or pin in r['pins'])),None)
            if hit:
                actual,proof,ran=True,hit['message'],True
            elif (expected,ref,pin) in executed:
                actual,proof,ran=False,'规则逐对象 OK',True
    target = item['label']=='defect' if metric=='rule' else expected
    return dict(**item,executed=ran,actual=actual,proof=proof,
                correct=ran and actual==target,status=('match' if actual==target else 'mismatch') if ran else 'unscored')


def aggregate(rows):
    def ratio(n,d):
        return {'n':n,'d':d,'rate':n/d if d else None}
    def summary(items):
        return dict(total=len(items),executed=sum(x['executed'] for x in items),
                    correct=sum(x['correct'] for x in items),unknown=sum(not x['executed'] for x in items),
                    wrong=sum(x['status']=='mismatch' for x in items))
    defects=[i for i in rows if i['label']=='defect' and i['risk'] in ('P0','P1')]
    exceptions=[i for i in rows if i['label']=='exception' and i['metric']=='rule']
    scored=[i for i in exceptions if i['executed']]
    done=[i for i in rows if i['executed']]
    return dict(**summary(rows),metrics={m:summary([i for i in rows if i['metric']==m])
                for m in sorted({i['metric'] for i in rows})},execution=ratio(len(done),len(rows)),
                agreement=ratio(sum(i['correct'] for i in done),len(done)),
                high_risk_recall=ratio(sum(i['correct'] for i in defects),len(defects)),
                false_positive=ratio(sum(not i['correct'] for i in scored),len(scored)),
                unscored_exceptions=len(exceptions)-len(scored),
                evidence=ratio(sum(bool(i['proof']) and bool(i['basis']) for i in done),len(done)))


def capture(path,case):
    start=time.perf_counter()
    model,_=_load_model(path,view='schematic',product_only=True)
    read=time.perf_counter()
    units=getattr(model,'boards',[model])
    errors=[]
    findings=run_review(model,rules_errored=errors)
    hits=[dict(id=f.rule_id,refs=finding_refs(f),pins=f.target.pin_refs if f.target else [],message=f.message)
          for f in findings if f.severity in ('ERROR','WARN')]
    report=power_review(model,source=path)
    end=time.perf_counter()
    refs=Counter(r for u in units for r in u.components)
    for u in units:
        for r in set(u.duplicate_designators)|set(u.cross_page_designators):
            refs[r]=2
    rows=[]
    for item in case['items']:
        ref=item['ref']
        instances=[u for u in units if ref in u.components]
        evidence,executed={},set()
        if len(instances)==1:
            u=instances[0]
            pin=str(item.get('pin') or '')
            if pin and sum(str(p.number)==pin for p in u.components[ref].pins)!=1:
                rows.append(score(item,{}, {},[],set(),errors))
                continue
            uuid=getattr(getattr(u,'board',None),'uuid','')
            matched=[b for b in report.get('boards',[]) if b['boardUuid']==uuid]
            if len(matched)==1 and (uuid or len(units)==1):
                evidence=matched[0]
            if item['metric']=='rule' and item['expected'] not in errors:
                for rule in rules_for(None):
                    if rule.id!=item['expected'] or not isinstance(rule,OutcomeRule):
                        continue
                    for outcome in rule.outcomes(u):
                        t=target_from_subject(outcome.subject)
                        if t and t.component_ref==ref and outcome.state=='OK':
                            executed.add((rule.id,ref,''))
                            executed.update((rule.id,ref,str(n)) for n in t.pin_refs)
        rows.append(score(item,evidence,refs,hits,executed,errors))
    return dict(id=case['id'],sha256=digest(path),kind=case['kind'],family=case['family'],rows=rows,
                review=report,findings=hits,rule_errors=errors,components=sum(len(u.components) for u in units),
                time_ms=dict(parse=round((read-start)*1000,3),review=round((end-read)*1000,3),
                             total=round((end-start)*1000,3)),unknown_costs=['tokens','engineer_minutes'])


def validate(data,base,previous):
    if data['schema']!='boardwise.blindReview/1' or not data['annotator']:
        raise ValueError('invalid manifest')
    files=[]
    seen=set(previous)
    for case in data['cases']:
        path=(base/case['file']).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file() or digest(path)!=case['sha256']:
            raise ValueError('file identity mismatch')
        if case['sha256'] in seen or any(not case.get(k) for k in ('family','kind','license','revision','url','id','items')):
            raise ValueError('missing metadata or repeated source')
        seen.add(case['sha256'])
        items=case['items']
        if len(set(i['id'] for i in items))!=len(items):
            raise ValueError('duplicate annotation')
        for item in items:
            if (item['metric'] not in ('load','source','module','missing_current','rule') or
                not item['basis'] or item['risk'] not in ('P0','P1','P2','P3') or
                (item['metric'] in ('load','source','missing_current') and
                 (not item.get('pin') or type(item['expected']) is not bool)) or
                (item['metric']=='rule' and item['label'] not in ('defect','exception')) or
                (item['metric']!='rule' and item['label'] in ('defect','exception')) or
                item['label'] not in ('defect','observation','exception','gap')):
                raise ValueError('invalid annotation')
        files.append((path,case))
    return files


def blind(manifest,out):
    if digest(manifest)!=SEAL:
        raise ValueError('unexpected manifest hash')
    data=json.loads(manifest.read_text('utf-8-sig'))
    previous=json.loads((ROOT/'evidence/l4_review/baseline.json').read_text('utf8'))['archive']
    pairs=validate(data,manifest.parent,previous)
    if len({case['kind'] for _,case in pairs})<2:
        raise ValueError('at least two design types required')
    results=[]
    out.mkdir(exist_ok=False)
    for i,(file,case) in enumerate(pairs,1):
        try:
            result=capture(file,case)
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
                 errors=sum('error' in r for r in results),tokens=None,engineer_minutes=None)
    save(out/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


def replay(out):
    root=ROOT/'tests/fixtures'
    results=[]
    for f in [*sorted(root.glob('*.epro2')),root/'board24v.enet']:
        start=time.perf_counter()
        m,_=_load_model(f,view='schematic',product_only=True)
        report=power_review(m,source=f)
        boards=report.get('boards',[])
        pairs=[p for b in boards for p in b.get('pcb',{}).get('paths',[])]
        devices=[d for b in boards for d in b.get('modules',{}).get('devices',{}).values()]
        facts=[d for b in boards for d in b.get('budget',{}).get('evidence',[])]
        results.append(dict(sha256=digest(f),summary=report.get('summary',{}),
            ms=round((time.perf_counter()-start)*1000,3),modules=sum(d['confirmed'] for d in devices),
            supply_witness=sum(any(s['state']!='not_proven' for s in p['supply']) for p in pairs),
            return_witness=sum(any(s['state']!='not_proven' for s in p.get('return_candidates',[])+
                ([p['return']] if 'return' in p else [])) for p in pairs),
            adopted=sum(d['decision']=='adopted' for d in facts),
            demand_gaps=sum(d['missing_current'] for b in boards for d in b.get('demand_evidence',{}).values())))
    save(out/'archive.json',results)
    print('archives',len(results),'distinct',len({r['sha256'] for r in results}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['freeze','blind','replay'])
    p.add_argument('out',type=Path)
    p.add_argument('--manifest',type=Path)
    args=p.parse_args()
    marker=args.out/'version.json'
    if args.action=='freeze':
        args.out.mkdir(parents=True,exist_ok=False)
        save(marker,freeze())
        print(digest(marker))
    else:
        frozen=json.loads(marker.read_text('utf8'))
        if frozen!=freeze():
            raise RuntimeError('version drift before evaluation')
        if args.action=='blind':
            blind(args.manifest,args.out/'blind')
        else:
            replay(args.out)
        if frozen!=freeze():
            raise RuntimeError('version drift during evaluation')
