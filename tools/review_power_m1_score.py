"""Compare sealed offline predictions with pin- and fault-level labels."""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "evidence/power_m1"
IMPACT = {"retained": "bypass", "lost": "series", "absent": "absent", "unknown": "unknown"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(run, dataset="holdout"):
    out, labels = ROOT / run, ROOT / dataset
    inputs = read(out / "cases.json")
    assert {f.stem for f in (labels / "expected").glob("case_*.json")} == {r["case"] for r in inputs}
    counts, rows = Counter(), []
    for record in inputs:
        case = record["case"]
        file = out / case / "power.json"
        assert sha(file) == record["power_sha256"]
        assert sha(labels / "cases" / (case + ".enet")) == record["sha256"]
        expected = read(labels / "expected" / (case + ".json"))
        section = read(file)
        board = (section.get("boards") or [{}])[0]
        paths = board.get("paths", [])
        actual = {
            "source": {e["pin"] for e in board.get("sources", []) if e["certain"]},
            "load": {e["pin"] for e in board.get("loads", []) if e["certain"]},
            "fuse": {x["ref"] for x in board.get("links", []) if x["kind"] == "fuse"},
        }
        delta = []
        for role in ("source", "load", "fuse"):
            want = ({pin for pin, kind in expected["pin_roles"].items() if kind == role}
                    if role != "fuse" else set(expected["protection_parts"]))
            counts[role + "_correct"] += len(want & actual[role])
            counts[role + "_missed"] += len(want - actual[role])
            counts[role + "_extra"] += len(actual[role] - want)
            for key in sorted(want ^ actual[role]):
                delta.append([role, key, "missed" if key in want else "extra"])
        observations = []
        for fuse, table in expected["f_open"].items():
            for load, wanted in table.items():
                readings = set()
                for p in paths:
                    if p["load"] != load or fuse not in p["faults"]:
                        continue
                    # The first frozen schema includes only the raw impact for
                    # sibling loads. It has no explicit multi-source refusal.
                    raw = IMPACT[p["faults"][fuse]["impact"]]
                    readings.add(p.get("fuse_opens", {}).get(fuse, p["protections"].get(fuse, raw)))
                if load in board.get("unresolved_opens", {}).get(fuse, {}):
                    readings.add(board["unresolved_opens"][fuse][load])
                got = "/".join(sorted(readings)) or "missing"
                observations.append([fuse, load, wanted, got])
                counts["open_total"] += 1
                counts[wanted + "_total"] += 1
                counts["open_correct"] += wanted == got
                counts[wanted + "_correct"] += wanted == got
                counts["open_missing"] += got == "missing"
                counts["bypass_false_positive"] += got == "bypass" and wanted != got
                counts["bypass_missed"] += wanted == "bypass" and wanted != got
                if got != wanted:
                    delta.append([fuse, load, wanted, got])
        for item in expected.get("non_protection_opens", []):
            ref = item["part"]
            for load, wanted in item["outcomes"].items():
                answers = {p["faults"][ref]["impact"] for p in paths if p["load"] == load and ref in p["faults"]}
                got = "/".join(sorted(answers)) or "missing"
                counts["other_total"] += 1
                counts["other_correct"] += got == wanted
                if got != wanted:
                    delta.append([ref, load, wanted, got])
        counts["cases"] += 1
        counts["all_correct"] += not delta
        counts["questions"] += len(board.get("questions", []))
        counts["bypass_alerts"] += section.get("summary", {}).get("bypasses", 0)
        rows.append({"case": case, "differences": delta, "observations": observations,
                     "questions": [q["key"] for q in board.get("questions", [])],
                     "unresolved": board.get("unresolved", [])})
    result = {"dataset": dataset, "run": run, "counts": dict(counts), "cases": rows}
    (out / "score.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(counts), ensure_ascii=False))
    for row in rows:
        if row["differences"]:
            print(row["case"], row["differences"])


if __name__ == "__main__":
    compare(*sys.argv[1:])
