"""Run the frozen M9 scorers without modifying any earlier result."""
import argparse
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from boardwise.cli import _load_model
from boardwise.engines.powerreview import power_review
from review_l4_acceptance import ROOT, SEAL, blind, digest, freeze, replay, save, validate
from review_l4_supplement import evaluate, read


BASE = ROOT/'evidence/l4_next/baseline.json'
FRESH = 'ffdfdbb4dd48f7dda966f9cdfe44cbe4805699c7dc3368c8887df8c74e3ad56c'
SECOND = 'da7537777656036899a8f5e4c946739e42be2cb0b4fd76d05fdb4f6ae164053d'
EXTRA = ['tasks/l4_next.md','tasks/l4_supplement.md','tools/review_l4_supplement.py',
         'tools/review_l4_next.py','tests/test_review_catalogue_anchor.py','tests/test_017_eval_metrics.py',
         'tests/test_126a_pcb_review_plumbing.py','evidence/l4_next/baseline.json',
         'evidence/l4_review/baseline.json','blocklib/parts.json']


def marker():
    if digest(BASE)!='801044d3739c649152e98ed0e1601e8cc590a79ec2e19903ed0da37015e0a5af':
        raise RuntimeError('baseline drift')
    baseline=read(BASE)
    version=freeze()
    version['files'].update({f:digest(ROOT/f) for f in EXTRA})
    for name in ['tools/review_l4_supplement.py','tools/review_l4_acceptance.py','tasks/l4_supplement.md',
                 'tasks/l4_m9.md','blocklib/parts.json']:
        if version['files'][name]!=next(d for p,d in baseline['files'].items() if p.replace('\\','/')==name):
            raise RuntimeError('changed protocol or library '+name)
    if version['shelves']!=baseline['shelves']:
        raise RuntimeError('different library')
    version.update(seals=dict(first=SEAL,second=SECOND,fresh=FRESH))
    return version


def novel(manifest):
    if digest(manifest)!=FRESH:
        raise ValueError('new sample has changed')
    baseline=read(BASE)
    data=read(manifest)
    pairs=validate(data,manifest.parent,baseline['seen'])
    previous={p.casefold() for p in baseline['repos']}
    repos=set()
    for _,case in pairs:
        url=urlsplit(case['url'])
        parts=url.path.strip('/').split('/')
        if url.scheme!='https' or len(parts)<2:
            raise ValueError('missing public repository')
        repo='/'.join(parts[:2]).casefold()
        if repo in previous:
            raise ValueError('seen repository')
        repos.add(repo)
    if len(repos)<2 or len({c['family'] for _,c in pairs})<2 or len({c['kind'] for _,c in pairs})<2:
        raise ValueError('insufficient independence')
    return [dict(id=c['id'],family=c['family'],kind=c['kind'],url=c['url'],license=c['license'],
                 revision=c['revision'],sha256=c['sha256']) for _,c in pairs]


def detail(out):
    """Capture per-board facts and local witnesses separately from scored rows."""
    rows=[]
    seen=set()
    root=ROOT/'tests/fixtures'
    for path in [*sorted(root.glob('*.epro2')),root/'board24v.enet']:
        sha=digest(path)
        if sha in seen:
            continue
        seen.add(sha)
        if sha not in read(BASE)['seen']:
            raise ValueError('unknown archive')
        model,_=_load_model(path,view='schematic',product_only=True)
        doc=power_review(model,source=path)
        for b in doc.get('boards',[]):
            paths=b.get('pcb',{}).get('paths',[])
            facts=b.get('budget',{}).get('evidence',[])
            witnesses=[]
            for p in paths:
                legs=[*p['supply'],*p.get('return_candidates',[])]
                if 'return' in p:
                    legs.append(p['return'])
                witnesses.append(dict(source=p['source'],load=p['load'],gaps=p['gaps'],
                    resistance_mohm=p['resistance_mohm'],legs=[s for s in legs if s.get('straight_tracks')]))
            rows.append(dict(sha256=sha,board=b['boardUuid'],facts=facts,paths=witnesses,
                             demands=b.get('demand_evidence',{}),
                             demand_gaps=sum(d['missing_current'] for d in b.get('demand_evidence',{}).values())))
    if seen!=set(read(ROOT/'evidence/l4_review/baseline.json')['archive']):
        raise ValueError('archive drift')
    save(out/'detail.json',rows)


def summary(out):
    results=[]
    for name in ['first','second','fresh']:
        folder=out/name
        cases=[read(p) for p in sorted(folder.glob('case-*.json'))]
        rows=[r for c in cases for r in c['rows']]
        absent=[r['id'] for r in rows if r['proof']=='端点清单无该脚']
        results.append(dict(sample=name,score=read(folder/'summary.json'),absent=absent,
            rules_errored=sum(len(c.get('rule_errors',[])) for c in cases),
            unscored=[r['id'] for r in rows if not r['executed']]))
    archives=read(out/'detail.json')
    facts=[f for b in archives for f in b['facts']]
    paths=[p for b in archives for p in b['paths']]
    save(out/'result.json',dict(samples=results,archive=dict(
        decisions=Counter(f['decision'] for f in facts),
        adopted=Counter(f['mpn'] for f in facts if f['decision']=='adopted'),
        demand_gaps=sum(b['demand_gaps'] for b in archives),pairs=len(paths),
        local=sum(bool(p['legs']) for p in paths),estimated=sum(p['resistance_mohm'] is not None for p in paths))))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['freeze','seen','fresh'])
    parser.add_argument('out',type=Path)
    parser.add_argument('--input-root',type=Path,default=Path.cwd())
    args=parser.parse_args()
    root,out=args.input_root.resolve(),args.out.resolve()
    version=out/'version.json'
    if args.action=='freeze':
        out.mkdir(parents=True,exist_ok=False)
        save(version,marker())
        print('version',digest(version))
        return
    frozen=read(version)
    if marker()!=frozen:
        raise RuntimeError('build changed before scoring')
    if args.action=='seen':
        replay(out)
        detail(out)
        blind(root/'.tmp_l4_blind/manifest.json',out/'first')
        (out/'second').mkdir()
        evaluate(root/'.tmp_l4_second/manifest.json',out/'second',SECOND)
    else:
        sealed=read(out/'seen-seal.json')
        if sealed.get('version.json')!=digest(version) or any(digest(out/p)!=d for p,d in sealed.items()):
            raise RuntimeError('seen regression changed')
        manifest=root/'.tmp_l4_next_set/manifest.json'
        sources=novel(manifest)
        (out/'fresh').mkdir()
        save(out/'fresh'/'sources.json',sources)
        evaluate(manifest,out/'fresh',FRESH)
        if sources!=novel(manifest):
            raise RuntimeError('sample drift')
        summary(out)
    if frozen!=marker() or read(version)!=frozen:
        raise RuntimeError('build changed during scoring')
    save(out/(args.action+'-seal.json'),{p.relative_to(out).as_posix():digest(p) for p in sorted(out.rglob('*.json'))})


if __name__=='__main__':
    main()
