"""Capture the 068Q1b–f development evidence as a reproducible 068Q3 baseline.

Only the five existing Q1 entry points are called, each into its own new
``out/<batch>`` directory. ``INPUTS`` pins the archived ``summary.json`` input
digests, so a fresh run cannot silently substitute another input, annotation
set, range or split. Timing, token counts and manual checks live in the cost
record; ``conditions`` holds only deterministically comparable facts.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import platform
import re
import sys
import time
from pathlib import Path

from tools.review_quality_068_matrix_source import _verify_inputs

KEYS = 'bcdef'

# Digests of outputs/review/068q1[b-f]/run-1/summary.json -> "inputs".
INPUTS = {
    'b': '33c09f2767396a51b3f9271bb0376d642e8b4aaf34ef2732920094845be93ef4',
    'c': '53ecc60ab3ef3c3fc21625dc67e482b72096c1488486f6ac38b2d27ac1559c0b',
    'd': '64c9d864ae26f567d0334e16e445889e72307cb54a060c7c815f2ff61b91edf4',
    'e': 'f51903e701e25f1cfa3d29cf0ba37d9a5023603ee6d4d14a72525d7340e90354',
    'f': '23d6480a6c27fec23eef13c37486d7171e6faa0a1dfb53e1c62f052d0835496a',
}

MODULES = {
    'b': 'tools.review_quality_068',
    'c': 'tools.review_quality_068_mcu',
    'd': 'tools.review_quality_068_power',
    'e': 'tools.review_quality_068_spacing',
    'f': 'tools.review_quality_068_protection',
}

COST_FIELDS = ('tokens', 'manualChecks')
# Conditions must stay free of paths, clock readings and cost figures.
FORBIDDEN_CONDITION_KEYS = {
    'cost', 'costs', 'date', 'host', 'hostname', 'manual', 'manualchecks',
    'now', 'path', 'paths', 'seconds', 'time', 'timestamp', 'tokens',
}
ABSOLUTE_PATH = re.compile(r'(?:[A-Za-z]:[\\/]|\\\\[^\\\s]+[\\/]|/(?:home|users|tmp|var|etc)/)')


def conditions() -> dict:
    """Deterministic facts that must hold for two runs to be comparable."""
    from boardwise.core import reviewmath

    data = {
        'schema': '068Q3.conditions/1',
        'python': list(sys.version_info[:3]),
        'implementation': platform.python_implementation(),
        'os': platform.system(),
        'osRelease': platform.release(),
        'machine': platform.machine(),
        'backend': reviewmath.backend_mode(),
        'split': 'dev',
        'batches': list(KEYS),
        'inputs': dict(INPUTS),
        'isolation': 'one batch entry point per new directory, single process',
    }
    _guard_conditions(data)
    return data


def _guard_conditions(data, prefix: str = '') -> None:
    if isinstance(data, dict):
        for key, value in data.items():
            name = f'{prefix}{key}'.lower()
            if name.rsplit('.', 1)[-1] in FORBIDDEN_CONDITION_KEYS:
                raise ValueError(f'condition {prefix}{key!r} records a path, clock or cost')
            _guard_conditions(value, f'{prefix}{key}.')
    elif isinstance(data, (list, tuple)):
        for item in data:
            _guard_conditions(item, prefix)
    elif isinstance(data, str) and ABSOLUTE_PATH.search(data):
        raise ValueError(f'condition {prefix.rstrip(".")!r} records an absolute path: {data!r}')
    elif isinstance(data, float):
        raise ValueError(f'condition {prefix.rstrip(".")!r} is a float, likely a clock reading')


def validate_costs(costs) -> dict:
    """Check an optional hand-recorded cost map. Missing is never turned into 0."""
    if costs is None:
        return {}
    if not isinstance(costs, dict):
        raise ValueError('costs must be a mapping of batch letter to record, or None')
    checked = {}
    for key, entry in costs.items():
        if key not in INPUTS:
            raise ValueError(f'unknown batch {key!r}; costs are limited to {KEYS}')
        if not isinstance(entry, dict):
            raise ValueError(f'{key}: cost record must be a mapping')
        extra = sorted(set(entry) - {'source', *COST_FIELDS})
        if extra:
            raise ValueError(f'{key}: unsupported cost fields {extra}')
        source = entry.get('source')
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f'{key}: cost record needs a non-empty source')
        values = {}
        for field in COST_FIELDS:
            value = entry.get(field)
            if value is None:
                continue
            if type(value) is not int or value < 0:
                raise ValueError(f'{key}.{field} must be a non-negative integer, got {value!r}')
            values[field] = value
        if not values:
            raise ValueError(f'{key}: cost record needs at least one non-negative integer of {COST_FIELDS}')
        checked[key] = {'tokens': values.get('tokens'), 'manualChecks': values.get('manualChecks'),
                        'source': source}
    return checked


def _runner(key: str):
    target = MODULES[key]
    if isinstance(target, str):
        target = importlib.import_module(target)
    return target.run


def capture(out: Path, costs: dict | None = None) -> tuple[dict, dict, dict]:
    """Run the five Q1 development batches under ``out`` and return (sources, conditions, cost)."""
    out = Path(out)
    recorded = validate_costs(costs)
    if not out.is_dir():
        raise ValueError(f'{out}: capture directory must already exist')
    for key in KEYS:
        if (out / key).exists():
            raise ValueError(f'{out / key}: batch directory already exists; use a new empty directory')

    sources, cost = {}, {}
    for key in KEYS:
        directory = out / key
        started = time.perf_counter()
        summary = _runner(key)(directory)
        seconds = time.perf_counter() - started
        written = json.loads((directory / 'summary.json').read_bytes())
        if written != summary:
            raise ValueError(f'{key}: summary.json differs from the returned summary')
        if written.get('schema') != f'068Q1{key}/1' or written.get('split') != 'dev':
            raise ValueError(f'{key}: unexpected schema or split in the captured summary')
        if written.get('inputs') != INPUTS[key]:
            raise ValueError(f'{key}: input digests differ from the pinned inventory')
        if verify(directory, key) != written:
            raise ValueError(f'{key}: on-disk summary changed during capture')
        sources[key] = written
        cost[key] = _cost_record(directory, key, seconds, recorded.get(key))
    return sources, conditions(), cost


def _cost_record(directory: Path, key: str, seconds: float, entry: dict | None) -> dict:
    run = json.loads((directory / 'run.json').read_bytes())
    record = {
        'seconds': seconds,
        'runner': run['runner'],
        'summarySha256': hashlib.sha256((directory / 'summary.json').read_bytes()).hexdigest(),
        'tokens': None,
        'manualChecks': None,
        'source': None,
        'missing': {},
    }
    for field in COST_FIELDS:
        value = None if entry is None else entry.get(field)
        if value is None:
            record['missing'][field] = 'not supplied in costs; left missing, never inferred as 0'
        else:
            record[field] = value
    if entry is None:
        record['missing']['source'] = 'no hand-recorded cost source was supplied'
    else:
        record['source'] = entry['source']
    if run.get('missingReason'):
        record['runnerMissingReason'] = run['missingReason']
    return record


def verify(directory: Path, key: str) -> dict:
    """Validate one captured batch directory and return its on-disk summary."""
    if key not in INPUTS:
        raise ValueError(f'unknown batch {key!r}; expected one of {KEYS}')
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f'{directory}: batch directory does not exist')
    try:
        _verify_inputs(directory, key, INPUTS[key])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f'{directory}: {error}') from error
    summary = json.loads((directory / 'summary.json').read_bytes())
    if summary.get('schema') != f'068Q1{key}/1':
        raise ValueError(f'{key}: unexpected summary schema {summary.get("schema")!r}')
    if summary.get('split') != 'dev':
        raise ValueError(f'{key}: summary split is {summary.get("split")!r}, not dev')
    if summary.get('inputs') != INPUTS[key]:
        raise ValueError(f'{key}: summary inputs do not match the pinned inventory')
    for row in summary['rows']:
        names = row['evidence']
        if isinstance(names, str):
            names = [names]
        if row.get('eligible', True) and not names:
            raise ValueError(f"{key}:{row['case']} is eligible but lists no evidence")
        for name in names:
            if Path(name).name != name or not (directory / name).is_file():
                raise ValueError(f'{key}: missing or invalid evidence {name}')
    run = json.loads((directory / 'run.json').read_bytes())
    if not isinstance(run.get('runner'), str) or not run['runner']:
        raise ValueError(f'{key}: run.json has no runner record')
    return summary
