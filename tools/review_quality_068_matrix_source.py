"""Read immutable Q1b–f development archives without importing a live CLI.

These pins cover relative names and bytes of the original inputs, reports,
raw JSON and summaries. Exclude logs, timing records and comparison diffs.
A new evidence revision requires a new independent acceptance baseline.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PureWindowsPath


ARCHIVES = {
    'b': '25e0d3ec4180a00a2c51d361e428f341f4d16ba3b7061e0f88f44858af803d8d',
    'c': 'ef88c94bc70185faee7c5deb265314a5b654df016d2a3a8d1f8ba0c4d64f177d',
    'd': '855eee29b7424f2aa5b4e904840287fcc170919e1247868aa09b163e70de9c53',
    'e': '1293a345a3fdff886600ad4f728690c0a2465b9cdc37996314facbfed4dbe39b',
    'f': '577f6973f70ff6f4c083f7985800a741c5796d637e5fb887c9901f17ba0188ca',
}


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _archive(directory):
    files = {f.relative_to(directory).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
             for f in directory.rglob('*') if f.is_file() and f.suffix not in ('.log', '.diff')
             and f != directory / 'run.json'}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def _verify_inputs(directory, batch, expected):
    manifest = json.loads((directory / 'inputs.json').read_bytes())
    if _digest(manifest) != expected:
        raise ValueError('inputs.json does not match the summary')
    if batch == 'b' and manifest['split'] != 'dev':
        raise ValueError('expected development annotations')
    recorded = manifest['inputDigests'] if batch == 'b' else manifest
    inputs = directory / 'inputs'
    actual = {}
    for path in inputs.rglob('*'):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if batch in 'bc' and path.suffix == '.json' and path.with_suffix('.enet').is_file():
            annotation = json.loads(data)
            if PureWindowsPath(annotation['source']).name != path.with_suffix('.enet').name:
                raise ValueError(f'{path.name} points to the wrong netlist')
            annotation['source'] = PureWindowsPath(annotation['source']).name
            digest = _digest(annotation)
        else:
            digest = hashlib.sha256(data).hexdigest()
        actual[path.relative_to(inputs).as_posix()] = digest
    if not actual or actual != recorded:
        raise ValueError('input inventory or digest mismatch')


def _load_one(directory, batch, seal):
    summary = json.loads((directory / 'summary.json').read_bytes())
    if summary['schema'] != f'068Q1{batch}/1' or summary['split'] != 'dev':
        raise ValueError('unexpected schema or split')
    _verify_inputs(directory, batch, summary['inputs'])
    for row in summary['rows']:
        names = row['evidence']
        if isinstance(names, str):
            names = [names]
        if row.get('eligible', True) and not names:
            raise ValueError(f"{row['case']} missing evidence")
        for name in names:
            if Path(name).name != name or not (directory / name).is_file():
                raise ValueError(f'missing or invalid evidence {name}')
    if _archive(directory) != seal:
        raise ValueError('archive differs from the sealed input, raw records or summary')
    return summary


def load_sources(root: Path) -> dict[str, dict]:
    sources = {}
    for batch, seal in ARCHIVES.items():
        directory = root / f'068q1{batch}' / 'run-1'
        try:
            sources[batch] = _load_one(directory, batch, seal)
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ValueError(f'{directory}: {error}') from error
    return sources
