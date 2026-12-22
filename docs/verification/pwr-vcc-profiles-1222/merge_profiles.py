"""Explicit additive merge helper for the live-measured PWR-VCC flag profiles.

Usage (Python):
    from merge_profiles import merge_profiles
    merged_doc = merge_profiles(base_doc, pack_doc)  # or omit pack_doc for bundled pack

Pure function on plain dicts: never mutates its inputs, never touches the bridge.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_PACK_PATH = HERE / "pwr_vcc_measured_profiles.json"


def load_pack(path: str | Path | None = None) -> dict:
    p = Path(path) if path is not None else DEFAULT_PACK_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def _entry_list(doc: dict | list) -> list[dict]:
    if isinstance(doc, list):
        return list(doc)
    if isinstance(doc, dict) and isinstance(doc.get("profiles"), list):
        return list(doc["profiles"])
    raise ValueError("profiles document must be {'profiles': [...]} or a profile list")


def merge_profiles(
    base_doc: dict | list,
    pack_doc: dict | list | None = None,
    *,
    overwrite: bool = False,
) -> dict:
    """Return a new ``{"profiles": [...]}`` document with the VCC flag profiles added.

    - Idempotent when an entry with the same ``symbolRef`` is already byte-equivalent.
    - Refuses to overwrite a differing existing ``symbolRef`` unless ``overwrite=True``.
    - Never mutates ``base_doc`` or ``pack_doc``.
    """
    pack = load_pack() if pack_doc is None else pack_doc
    base_entries = copy.deepcopy(_entry_list(base_doc))
    add_entries = copy.deepcopy(_entry_list(pack))
    index = {
        row.get("symbolRef"): i
        for i, row in enumerate(base_entries)
        if isinstance(row, dict) and row.get("symbolRef")
    }
    for entry in add_entries:
        ref = entry.get("symbolRef")
        if not ref:
            raise ValueError("pack entry missing symbolRef")
        if ref in index:
            pos = index[ref]
            if base_entries[pos] == entry:
                continue
            if not overwrite:
                raise ValueError(
                    f"symbolRef {ref!r} already exists in base library with a "
                    "different definition; pass overwrite=True to replace explicitly"
                )
            base_entries[pos] = entry
        else:
            index[ref] = len(base_entries)
            base_entries.append(entry)
    return {"profiles": base_entries}
