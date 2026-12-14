"""Shared builders for synthetic review controls."""
from __future__ import annotations

import json
from pathlib import Path


def _part(ref: str, value: str, nets: list[str], mpn: str = '') -> dict:
    props = {'Designator': ref, 'Value': value}
    if mpn:
        props['Manufacturer Part'] = mpn
    return {'props': props, 'pinInfoMap': {str(i): {'net': n} for i, n in enumerate(nets, 1)}}


def write_json(path: Path, data: object) -> None:
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())
