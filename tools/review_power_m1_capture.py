"""Freeze inputs and capture offline power reports without consulting labels."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

from boardwise.engines.powerreview import power_review
from boardwise.engines.review_eval import load_board_model


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/boardwise"
FILES = [SOURCE / "cli.py", *(SOURCE / "engines" / f"{name}.py" for name in
         ("powerroles", "powerreview", "protection", "review", "reviewfront", "checkup"))]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    return {str(f.relative_to(ROOT)): digest(f) for f in FILES}


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def capture(out, dataset="holdout"):
    inputs = ROOT / "evidence/power_m1" / dataset / "cases"
    out.mkdir(parents=True, exist_ok=False)
    frozen = freeze()
    save(out / "source.json", frozen)
    cases = []
    cli = Path(sys.executable).with_name("boardwise.exe" if sys.platform == "win32" else "boardwise")
    for path in sorted(inputs.glob("case_*.enet")):
        target = out / path.stem
        target.mkdir()
        start = time.perf_counter()
        cmd = [str(cli), "review", str(path.relative_to(ROOT)), "--json", str(target / "review.json"),
               "--md", str(target / "review.md")]
        with (target / "console.txt").open("wb") as log:
            status = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=90)
        elapsed = time.perf_counter() - start
        report = json.loads((target / "review.json").read_text(encoding="utf-8"))
        section = power_review(load_board_model(path))
        if section and section["summary"]["fuses"]:
            assert report["power_paths"] == section, path.stem
        save(target / "power.json", section)
        cases.append({"case": path.stem, "sha256": digest(path), "exit": status.returncode,
                      "cli_ms": round(elapsed * 1000, 1), "section": "power_paths" in report,
                      "power_sha256": digest(target / "power.json")})
    assert len(cases) == 12 if dataset == "holdout" else len(cases) >= 6
    save(out / "cases.json", cases)
    archived = []
    fixtures = ROOT / "tests/fixtures"
    for i, path in enumerate([*sorted(fixtures.glob("*.epro2")), fixtures / "board24v.enet"], 1):
        model = load_board_model(path)
        boards = getattr(model, "boards", [model])
        start = time.perf_counter()
        result = power_review(model)
        elapsed = time.perf_counter() - start
        archived.append({"sample": i, "sha256": digest(path), "boards": len(boards),
                         "components": sum(len(b.components) for b in boards),
                         "ms": round(elapsed * 1000, 2), "summary": result.get("summary"),
                         "boards_with_evidence": len(result.get("boards", []))})
    save(out / "archives.json", archived)
    assert freeze() == frozen, "production sources changed during capture"
    print(len(cases), "blind inputs", len(archived), "unlabelled archives",
          sum(x["boards"] for x in archived), "boards, source hashes stable")


if __name__ == "__main__":
    capture(ROOT / "evidence/power_m1" / sys.argv[1], *sys.argv[2:])
