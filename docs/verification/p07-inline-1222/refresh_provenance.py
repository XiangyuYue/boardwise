"""Refresh the engine hash block of evidence/548P126/PROVENANCE.md.

Usage::

    python refresh_provenance.py <repo_root> [--check]

``repo_root`` is required: the script never guesses the repository root.

What it does
------------
* reads ``<repo_root>/evidence/548P126/replay/result.json`` and
  ``<repo_root>/evidence/548P126/PROVENANCE.md``;
* hashes the three live engine files
  ``src/boardwise/engines/{drawcompiler,placement,pagecompiler}.py``;
* refuses to continue (exit 2) when result.json's ``engineSha256`` differs
  from those live bytes - rerun ``evidence/548P126/replay/replay.py`` first;
* refuses to continue (exit 3) when any replay case is not ``ok`` or not
  ``geometryEqual`` - a changed geometry is an Integrator decision through the
  ``not-replayable`` route of test_620a, never a hash to overwrite;
* otherwise updates only the ``engineSha256`` object inside the fenced
  ``json`` block of PROVENANCE.md, keeping every other field and the block's
  formatting and newlines byte-for-byte.

``--check`` writes nothing: exit 0 when the block and result.json are already
in sync with the live engine bytes, exit 1 when they are not.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ENGINES = ("drawcompiler", "placement", "pagecompiler")
FENCE = re.compile(r"```json[ \t]*\r?\n(.*?)\r?\n```", re.DOTALL)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _live_engine_hashes(root: Path) -> dict[str, str]:
    out = {}
    for name in ENGINES:
        path = root / "src" / "boardwise" / "engines" / f"{name}.py"
        if not path.is_file():
            raise SystemExit(f"missing engine file: {path}")
        out[name] = _sha256(path)
    return out


def _load_result(root: Path) -> dict:
    path = root / "evidence" / "548P126" / "replay" / "result.json"
    if not path.is_file():
        raise SystemExit(f"missing replay result: {path}; run replay.py first")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return json.load(handle)


def _load_provenance(root: Path) -> tuple[Path, str, re.Match[str], dict]:
    path = root / "evidence" / "548P126" / "PROVENANCE.md"
    if not path.is_file():
        raise SystemExit(f"missing provenance file: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        text = handle.read()
    matches = list(FENCE.finditer(text))
    if not matches:
        raise SystemExit(f"no fenced json block in {path}")
    for match in matches:
        try:
            block = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(block, dict) and "engineSha256" in block:
            return path, text, match, block
    raise SystemExit(f"no fenced json block with engineSha256 in {path}")


def _validate(root: Path, result: dict) -> dict[str, str]:
    live = _live_engine_hashes(root)
    recorded = result.get("engineSha256")
    if recorded != live:
        print(
            f"result.json engineSha256 {recorded!r} differs from live engine "
            f"{live!r}; rerun evidence/548P126/replay/replay.py first",
            file=sys.stderr,
        )
        raise SystemExit(2)
    cases = result.get("cases")
    if not isinstance(cases, dict) or not cases:
        raise SystemExit("result.json has no cases")
    for name, case in cases.items():
        if case.get("ok") is not True or case.get("geometryEqual") is not True:
            print(
                f"replay case {name!r} is not ok/geometryEqual "
                f"(ok={case.get('ok')!r}, geometryEqual={case.get('geometryEqual')!r}); "
                "geometry changed - stop and report to the Integrator instead of "
                "rewriting hashes",
                file=sys.stderr,
            )
            raise SystemExit(3)
    return live


def _replace_engine_hashes(block_text: str, live: dict[str, str]) -> str:
    pattern = re.compile(r'("engineSha256"\s*:\s*\{)([^}]*)(\})', re.DOTALL)
    match = pattern.search(block_text)
    if match is None:
        raise SystemExit("engineSha256 object not found in provenance json block")
    inner = match.group(2)
    for name, digest in live.items():
        inner, count = re.subn(
            rf'("{name}"\s*:\s*")[0-9a-fA-F]{{64}}(")',
            rf"\g<1>{digest}\g<2>",
            inner,
            count=1,
        )
        if count != 1:
            raise SystemExit(f"engineSha256.{name} not found in provenance block")
    return block_text[: match.start()] + match.group(1) + inner + match.group(3) + block_text[match.end():]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_root", help="repository root (never guessed)")
    parser.add_argument(
        "--check", action="store_true",
        help="only report whether PROVENANCE.md is already in sync; write nothing",
    )
    args = parser.parse_args(argv)
    root = Path(args.repo_root).resolve()
    result = _load_result(root)
    live = _validate(root, result)
    path, text, match, block = _load_provenance(root)

    if args.check:
        synced = result.get("engineSha256") == live and block.get("engineSha256") == live
        if synced:
            print("PROVENANCE.md engineSha256 is in sync with the live engine and result.json")
            return 0
        print("PROVENANCE.md engineSha256 is NOT in sync with the live engine")
        return 1

    if block.get("engineSha256") == live:
        print("PROVENANCE.md engineSha256 already in sync; nothing written")
        return 0

    old_block = match.group(1)
    new_block = _replace_engine_hashes(old_block, live)
    updated = json.loads(new_block)
    if updated.get("engineSha256") != live:
        raise SystemExit("internal error: updated block does not carry the live hashes")
    expected = dict(block)
    expected["engineSha256"] = live
    if updated != expected:
        raise SystemExit("internal error: update touched fields besides engineSha256")
    new_text = text[: match.start(1)] + new_block + text[match.end(1):]
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(new_text)
    print("PROVENANCE.md engineSha256 updated to the live engine hashes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
