"""Run the five frozen development suites. Use --compare PATH_TO_PREVIOUS_RUN to replay."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from tools.review_quality_068_cases import write_json
from tools.review_quality_068_q3_capture import INPUTS, capture, verify
from tools.review_quality_068_q3_diff import compare
from tools.review_quality_068_q3_score import LABELS, ROOT, SCOPE, groups, labels, observations
from tools.review_quality_068_q3_view import render


SCHEMA = '068Q3/1'
RESERVE = '9d82944bd517230cf05347f24320460645504639636316914b8c4c0a985375b4'


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('Duplicate JSON key')
    return data


def _read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_object)


def _harness():
    # Pin the measurement code separately from the production version under test.
    here = Path(__file__).resolve().parent
    scripts = ['', '_cases', '_pcb', '_matrix', '_matrix_source', '_q3', '_q3_capture', '_q3_score', '_q3_diff']
    scripts += ['_' + family + suffix for family in ('mcu', 'power', 'spacing', 'protection')
                for suffix in ('', '_cases')]
    return {x.name: hashlib.sha256(x.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for x in (here / f'review_quality_068{stem}.py' for stem in scripts)}


def _inventory(path):
    files = {}
    for item in path.rglob('*'):
        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
            raise ValueError('Unexpected linked evidence')
        if item.is_file() and item != path / 'manifest.json':
            files[item.relative_to(path).as_posix()] = _sha(item)
    return files


def load_run(path):
    manifest = _read(path / 'manifest.json')
    if manifest.get('schema') != SCHEMA or manifest['files'] != _inventory(path):
        raise ValueError('Run archive is incomplete or modified')
    data = _read(path / 'summary.json')
    if (data['schema'] != SCHEMA or data['split'] != 'dev' or data['scope'] != SCOPE
            or data['labels'] != LABELS or data['inputs'] != INPUTS or data['reserve'] != RESERVE
            or _read(path / 'dev.json') != labels()):
        raise ValueError('Not a frozen Q3 dev run')
    sources = {key: verify(path / key, key) for key in INPUTS}
    if (observations(sources, path) != data['rows'] or groups(data['rows']) != data['groups']
            or _versions(sources) != data['versions'] or _read(path / 'run.json')['cost'] != data['cost']):
        raise ValueError('Stored score or provenance does not match its sources')
    return data


def _versions(sources):
    return {k: v.get('provenance', {'tool': v.get('tool')}) for k, v in sources.items()}


def run(out, previous=None, costs=None):
    out = Path(out).resolve()
    if out.is_relative_to(ROOT.resolve()):
        raise ValueError('The sample registry is read only')
    book = labels()
    # Only the public index is needed. Never glob or read holdout payloads here.
    if _sha(ROOT / 'reserve.json') != RESERVE:
        raise ValueError('Reserve index changed')
    baseline = None
    if previous is not None:
        previous = Path(previous).resolve()
        if out.is_relative_to(previous) or previous.is_relative_to(ROOT.resolve()):
            raise ValueError('Cannot write into a baseline or compare with the sample registry')
        baseline = load_run(previous)
    out.mkdir(parents=True, exist_ok=False)
    sources, conditions, cost = capture(out, costs)
    rows = observations(sources, out)
    data = dict(schema=SCHEMA, split='dev', labels=LABELS, revision=book['revision'], reserve=RESERVE,
                scope=SCOPE, inputs=INPUTS, harness=_harness(), conditions=conditions,
                versions=_versions(sources), groups=groups(rows), rows=rows, cost=cost)
    write_json(out / 'dev.json', book)
    write_json(out / 'summary.json', data)
    write_json(out / 'run.json', dict(command=sys.orig_argv, conditions=conditions, cost=cost,
                                     baselineManifest=_sha(previous / 'manifest.json') if baseline else None))
    delta = compare(baseline, data) if baseline else None
    if delta:
        write_json(out / 'diff.json', delta)
    relative = Path(os.path.relpath(previous, out)).as_posix() if previous else None
    (out / 'report.html').write_bytes(render(data, delta, relative).encode('utf-8'))
    write_json(out / 'manifest.json', dict(schema=SCHEMA, files=_inventory(out)))
    return data, delta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='Unused directory for the new run')
    parser.add_argument('--compare', type=Path, help='Prior 068Q3 development run directory')
    parser.add_argument('--costs', type=Path, help='Optional per-batch JSON measurements with sources')
    args = parser.parse_args(argv)
    try:
        if args.costs and args.costs.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Costs must be separate from samples')
        data, delta = run(args.out, args.compare, _read(args.costs) if args.costs else None)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(args.out / 'report.html', 'dev', len(data['rows']), 'rows', delta['counts'] if delta else 'baseline')
    # 1 = a regression or a structured change still needs inspection. 2 = invalid/incomparable.
    return int(bool(delta and (delta['counts']['regression'] or delta['counts']['review'])))


if __name__ == '__main__':
    raise SystemExit(main())
