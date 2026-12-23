#!/usr/bin/env python3
"""Read-only L4 pipeline recheck on current code (task r4-l4-recheck).

Reuses unmodified native L4 executors/scorers from tools/review_l4_*.py and
boardwise.cli._cmd_review_eval on current worktree source code.
Scoring runs in a single process (no multiprocessing / thread pools).
Only two sequential, short native-CLI guard probes run as subprocesses
(<4 children, <30s combined) to record the original build-drift refusals.
Never writes to E:/boardwise/evidence, blocklib/parts.json, src, tests or tools.
"""
from __future__ import annotations

import argparse
import contextlib
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SCRIPT_PATH = Path(__file__).resolve()
TRACKED_DIR = SCRIPT_PATH.parents[1]
WT = SCRIPT_PATH.parents[4].resolve()
MAIN_ROOT = Path("E:/boardwise").resolve()
if not (MAIN_ROOT / "evidence/l4_review/baseline.json").is_file():
    MAIN_ROOT = WT

os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
os.environ["BOARDWISE_RUST_REVIEW"] = "off"
os.environ["PYTHONUTF8"] = "1"
TMP_HOME = WT / ".tmp_l4" / "home"
TMP_HOME.mkdir(parents=True, exist_ok=True)
os.environ["BOARDWISE_HOME"] = str(TMP_HOME)

for _p in (str(WT / "tools"), str(WT / "src")):
    while _p in sys.path:
        sys.path.remove(_p)
sys.path[:0] = [str(WT / "src"), str(WT / "tools")]

import boardwise  # noqa: E402
from boardwise.cli import _cmd_review_eval  # noqa: E402
from boardwise.rules.facts import default_library_path, default_library_paths  # noqa: E402
import review_l4_acceptance as acc  # noqa: E402
import review_l4_supplement as sup  # noqa: E402
import review_l4_next as nxt  # noqa: E402

assert Path(boardwise.__file__).resolve().is_relative_to(WT / "src"), boardwise.__file__
for _mod, _name in ((acc, "review_l4_acceptance.py"), (sup, "review_l4_supplement.py"), (nxt, "review_l4_next.py")):
    assert Path(_mod.__file__).resolve() == (WT / "tools" / _name).resolve(), _mod.__file__

L4ACC_MD = MAIN_ROOT / "outputs/review/l4/acceptance.md"
L4NEXT_MD = MAIN_ROOT / "outputs/review/l4_next/acceptance.md"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def canon_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha_obj(obj):
    return hashlib.sha256(canon_bytes(obj)).hexdigest()


def content_sha(path):
    """Line-ending-insensitive sha256 for .py/.md text, raw sha256 otherwise."""
    path = Path(path)
    raw = path.read_bytes()
    if path.suffix.lower() in (".py", ".md"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + chr(10), encoding="utf-8", newline="\n")


def norm_text(text):
    if not isinstance(text, str):
        return text
    text = text.replace(str(WT), "<WT>").replace(WT.as_posix(), "<WT>")
    text = text.replace(str(MAIN_ROOT), "<MAIN>").replace(MAIN_ROOT.as_posix(), "<MAIN>")
    return text


def find_line(md_path, needle):
    for line in Path(md_path).read_text(encoding="utf-8").splitlines():
        if needle in line:
            return line.strip()
    raise RuntimeError(f"line not found in {md_path}: {needle}")


def read_git_head(wt):
    dotgit = wt / ".git"
    gitdir = dotgit
    if dotgit.is_file():
        gitdir = Path(dotgit.read_text(encoding="utf-8").strip().split(":", 1)[1].strip())
    head_text = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
    branch = head_text.split(":", 1)[1].strip() if head_text.startswith("ref:") else ""
    sha = "" if branch else head_text
    common = gitdir
    if (gitdir / "commondir").is_file():
        common = (gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()).resolve()
    if branch and not sha:
        for cand in (gitdir / branch, common / branch):
            if cand.is_file():
                sha = cand.read_text(encoding="utf-8").strip()
                break
    if branch and not sha and (common / "packed-refs").is_file():
        for line in (common / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + branch):
                sha = line.split(" ", 1)[0].strip()
                break
    return {"commit": sha, "branch": branch}


def collect_sealed_map():
    files = {}
    for d in ("evidence/l4_review", "evidence/l4_next", ".tmp_l4_blind", ".tmp_l4_second", ".tmp_l4_next_set"):
        base = MAIN_ROOT / d
        for p in sorted(base.rglob("*")):
            if p.is_file():
                files[p.relative_to(MAIN_ROOT).as_posix()] = acc.digest(p)
    for p in sorted((MAIN_ROOT / "reviewsets").glob("*.json")):
        files[p.relative_to(MAIN_ROOT).as_posix()] = acc.digest(p)
    files["blocklib/parts.json"] = acc.digest(MAIN_ROOT / "blocklib/parts.json")
    return dict(sorted(files.items()))


def ratio_dict(rows):
    done = [r for r in rows if r["executed"]]
    return {"n": sum(1 for r in done if r["correct"]), "d": len(done), "rate": (sum(1 for r in done if r["correct"]) / len(done)) if done else None}


def row_view(r):
    return {
        "id": r["id"], "ref": r["ref"], "pin": str(r.get("pin") or ""),
        "metric": r["metric"], "risk": r["risk"], "label": r["label"],
        "expected": r["expected"], "executed": bool(r["executed"]),
        "actual": r["actual"], "correct": bool(r["correct"]), "status": r["status"],
    }


def compact_metrics_from_rows(rows):
    agg = acc.aggregate(rows)
    p1 = [r for r in rows if r["risk"] == "P1"]
    absent = sorted(r["id"] for r in rows if r.get("proof") == "端点清单无该脚")
    return {
        "executed": agg["executed"], "total": agg["total"], "matches": agg["correct"], "correct": agg["correct"],
        "mismatches": agg["wrong"], "undetermined": agg["unknown"], "unknown": agg["unknown"],
        "execution": agg["execution"], "agreement": agg["agreement"],
        "executionText": f"{agg['executed']}/{agg['total']}", "agreementText": f"{agg['correct']}/{agg['executed']}",
        "executionRatePct": round(agg["execution"]["rate"] * 100, 2) if agg["execution"]["rate"] is not None else None,
        "p1Executed": sum(1 for r in p1 if r["executed"]), "p1Total": len(p1),
        "p1Text": f"{sum(1 for r in p1 if r['executed'])}/{len(p1)}",
        "highRiskRecall": agg["high_risk_recall"], "falsePositive": agg["false_positive"],
        "unscoredExceptions": agg["unscored_exceptions"], "labels": dict(sorted(Counter(r["label"] for r in rows).items())),
        "absentEndpointCount": len(absent), "absentIds": absent,
        "unscoredIds": sorted(r["id"] for r in rows if not r["executed"]),
        "mismatchIds": sorted(r["id"] for r in rows if r["status"] == "mismatch"),
        "ruleErrors": 0,
    }


def case_files(folder):
    return sorted(Path(folder).glob("case-*.json"), key=lambda p: int(p.stem.split("-")[1]))


def load_sealed_ref(key, folder, role, quote, source_label, extra_metrics=None):
    folder = Path(folder)
    s = read_json(folder / "summary.json")
    rows = [r for cf in case_files(folder) for r in read_json(cf)["rows"]]
    m = compact_metrics_from_rows(rows)
    m["ruleErrors"] = sum(len(read_json(cf).get("rule_errors", [])) for cf in case_files(folder))
    out = {
        "key": key, "role": role, "recomputedByCurrentCode": False,
        "sourceLabel": source_label, "sourceDir": folder.relative_to(MAIN_ROOT).as_posix(),
        "boards": s.get("boards"), "families": s.get("families"), "kinds": s.get("kinds"),
        "annotator": s.get("annotator"), "manifestQuote": quote,
        **m,
    }
    if extra_metrics:
        out["extra"] = extra_metrics
    out["_rows"] = sorted((row_view(r) for r in rows), key=lambda x: x["id"])
    return out


def row_deltas(current_rows, ref_rows):
    ref_map = {r["id"]: r for r in ref_rows}
    deltas = []
    for r in sorted(current_rows, key=lambda x: x["id"]):
        old = ref_map.get(r["id"])
        if old is None:
            deltas.append({"id": r["id"], "change": "added-or-missing-in-reference", "current": r})
            continue
        changed = {k: {"sealed": old[k], "current": r[k]} for k in ("executed", "actual", "correct", "status") if old[k] != r[k]}
        if changed:
            deltas.append({"id": r["id"], "ref": r["ref"], "pin": r["pin"], "metric": r["metric"], "changes": changed})
    return deltas


def public_ref(ref):
    return {k: v for k, v in ref.items() if k != "_rows"}


def run_guard_probes(run_root, freeze_now):
    checks = {}

    try:
        sup.marker(MAIN_ROOT / "evidence/l4_review/post/version.json", nxt.SECOND)
        checks["supMarkerVsSealedPostVersion"] = {"guardTriggered": False, "exceptionType": None, "message": None}
    except Exception as exc:
        checks["supMarkerVsSealedPostVersion"] = {
            "guardTriggered": isinstance(exc, RuntimeError) and str(exc) == "review build changed",
            "exceptionType": type(exc).__name__, "message": str(exc),
        }

    guard_dir = run_root / "native-acceptance-guard"
    guard_dir.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(MAIN_ROOT / "evidence/l4_review/post/version.json", guard_dir / "version.json")
    child_env = dict(os.environ)
    child_env["PYTHONPATH"] = os.pathsep.join([str(WT / "src"), str(WT / "tools")])
    child_env["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    child_env["BOARDWISE_RUST_REVIEW"] = "off"
    child_env["BOARDWISE_HOME"] = str(TMP_HOME)
    child_env["PYTHONUTF8"] = "1"
    t0 = time.perf_counter()
    cmd1 = [sys.executable, "-B", str(WT / "tools/review_l4_acceptance.py"), "replay", str(guard_dir)]
    r1 = subprocess.run(cmd1, cwd=str(WT), env=child_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    ms1 = round((time.perf_counter() - t0) * 1000, 1)
    files_after = sorted(p.name for p in guard_dir.iterdir())
    checks["nativeAcceptanceReplayCli"] = {
        "command": norm_text(subprocess.list2cmdline(cmd1)),
        "exitCode": r1.returncode,
        "guardTriggered": r1.returncode != 0 and "version drift before evaluation" in r1.stderr,
        "stderrTail": norm_text("\n".join(r1.stderr.strip().splitlines()[-3:])),
        "stdoutTail": norm_text(r1.stdout.strip()[-300:]),
        "filesInOutAfter": files_after,
        "wroteNothingBeyondCopiedVersion": files_after == ["version.json"],
        "elapsedMs": ms1,
    }

    seen_out = run_root / "native-seen"
    cmd2 = [sys.executable, "-B", str(WT / "tools/review_l4_next.py"), "seen", str(seen_out), "--input-root", str(MAIN_ROOT)]
    t0 = time.perf_counter()
    r2 = subprocess.run(cmd2, cwd=str(WT), env=child_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    ms2 = round((time.perf_counter() - t0) * 1000, 1)
    checks["nativeNextSeenFreshOutCli"] = {
        "command": norm_text(subprocess.list2cmdline(cmd2)),
        "exitCode": r2.returncode,
        "outDirCreated": seen_out.exists(),
        "stderrTail": norm_text("\n".join(r2.stderr.strip().splitlines()[-3:])),
        "guardOrContractBlockedBeforeAnyWrite": r2.returncode != 0 and not seen_out.exists(),
        "elapsedMs": ms2,
    }

    post_version = read_json(MAIN_ROOT / "evidence/l4_review/post/version.json")
    next_eval_version = read_json(MAIN_ROOT / "evidence/l4_next/eval/version.json")

    orig_nxt_root, orig_nxt_base, orig_acc_root = nxt.ROOT, nxt.BASE, acc.ROOT
    post_version = read_json(MAIN_ROOT / "evidence/l4_review/post/version.json")
    next_eval_version = read_json(MAIN_ROOT / "evidence/l4_next/eval/version.json")

    # Mode A: worktree raw bytes (exact behavior when running tools/review_l4_next.py from this worktree).
    marker_a_exc = None
    try:
        nxt.ROOT = WT
        nxt.BASE = orig_nxt_base
        acc.ROOT = WT
        nxt.marker()
    except Exception as exc:
        marker_a_exc = {"exceptionType": type(exc).__name__, "message": str(exc)}
    finally:
        nxt.ROOT, nxt.BASE, acc.ROOT = orig_nxt_root, orig_nxt_base, orig_acc_root

    # Mode B: main working tree raw paths (same logical content: verified LF-equal across all src .py files).
    marker_b = None
    marker_b_exc = None
    try:
        nxt.ROOT = MAIN_ROOT
        nxt.BASE = MAIN_ROOT / "evidence/l4_next/baseline.json"
        acc.ROOT = MAIN_ROOT
        marker_b = nxt.marker()
    except Exception as exc:
        marker_b_exc = {"exceptionType": type(exc).__name__, "message": str(exc)}
    finally:
        nxt.ROOT, nxt.BASE, acc.ROOT = orig_nxt_root, orig_nxt_base, orig_acc_root

    l4n_base = read_json(MAIN_ROOT / "evidence/l4_next/baseline.json")
    proto_names = ["tools/review_l4_supplement.py", "tools/review_l4_acceptance.py", "tasks/l4_supplement.md", "tasks/l4_m9.md", "blocklib/parts.json"]
    proto_cmp = {}
    for name in proto_names:
        want = next(d for pp, d in l4n_base["files"].items() if pp.replace(chr(92), "/") == name)
        wt_raw_sha = acc.digest(WT / name)
        wt_lf_sha = content_sha(WT / name)
        main_raw_sha = acc.digest(MAIN_ROOT / name)
        proto_cmp[name] = {
            "worktreeRawSha256": wt_raw_sha, "worktreeContentSha256": wt_lf_sha,
            "mainWorkingTreeRawSha256": main_raw_sha, "baselineSha256": want,
            "worktreeRawMatchesBaseline": wt_raw_sha == want,
            "worktreeContentMatchesBaseline": wt_lf_sha == want,
            "mainWorkingTreeRawMatchesBaseline": main_raw_sha == want,
        }

    checks["nextMarkerModes"] = {
        "worktreeRawModeRaised": marker_a_exc,
        "worktreeRawCrlfNote": "worktree checkout materialized some LF-tracked .py/.md files with CRLF; freeze() hashes raw bytes while baseline recorded LF bytes. contentSha256 (CRLF->LF) and mainWorkingTreeRawSha256 both match baseline.",
        "mainTreeRawModeRaised": marker_b_exc,
        "mainTreeRawModeReturned": marker_b is not None,
        "mainTreeRawMarkerNeSealedEvalVersion": (marker_b != next_eval_version) if marker_b is not None else None,
        "line127WouldRaiseBuildChangedBeforeScoringInMainTreeRaw": ((marker_b != next_eval_version) if marker_b is not None else False),
        "sealsMatchInMainTreeRawMarker": (marker_b.get("seals") == next_eval_version.get("seals")) if marker_b is not None else False,
    }
    checks["protocolLibraryFilesCheck"] = {
        "files": proto_cmp,
        "allFiveContentUnchangedVsBaseline": all(v["worktreeContentMatchesBaseline"] for v in proto_cmp.values()),
        "allFiveMainRawMatchBaseline": all(v["mainWorkingTreeRawMatchesBaseline"] for v in proto_cmp.values()),
    }

    cur_lf = {}
    for rel in set(freeze_now["files"]) | set(post_version["files"]):
        pth = WT / rel
        if pth.is_file():
            cur_lf[rel] = content_sha(pth)
    common_post = set(cur_lf) & set(post_version["files"])
    changed_post_lf = sorted(k for k in common_post if cur_lf[k] != post_version["files"][k])
    added_post_lf = sorted(set(cur_lf) - set(post_version["files"]))

    cur_next_lf = dict(cur_lf)
    for rel in nxt.EXTRA:
        src_p = (MAIN_ROOT / rel) if rel.startswith("evidence/") else (WT / rel)
        cur_next_lf[rel] = acc.digest(src_p) if rel.startswith("evidence/") else content_sha(src_p)
    common_next = set(cur_next_lf) & set(next_eval_version["files"])
    changed_next_lf = sorted(k for k in common_next if cur_next_lf[k] != next_eval_version["files"][k])
    added_next_lf = sorted(set(cur_next_lf) - set(next_eval_version["files"]))

    src_wt_files = sorted((WT / "src/boardwise").rglob("*.py"))
    src_parity_all_equal = True
    for p_wt in src_wt_files:
        p_main = MAIN_ROOT / p_wt.relative_to(WT)
        if not p_main.is_file() or content_sha(p_wt) != content_sha(p_main):
            src_parity_all_equal = False
            break
    main_src_count = len(list((MAIN_ROOT / "src/boardwise").rglob("*.py")))

    checks["contentDriftSummary"] = {
        "worktreeSrcPyCount": len(src_wt_files),
        "srcAllPyContentIdenticalToMainWorkingTree": src_parity_all_equal and len(src_wt_files) == main_src_count,
        "driftVsPostVersion": bool(changed_post_lf or added_post_lf),
        "driftVsNextEvalVersion": bool(changed_next_lf or added_next_lf),
        "shelvesChangedVsNextEval": freeze_now["shelves"] != next_eval_version.get("shelves"),
        "changedCommonCountVsPost": len(changed_post_lf),
        "addedCountVsPost": len(added_post_lf),
        "changedCommonCountVsNextEval": len(changed_next_lf),
        "addedCountVsNextEval": len(added_next_lf),
        "sampleChangedFilesVsNextEval": changed_next_lf[:20],
        "rawFreezeDriftVsPost": freeze_now != post_version,
        "rawFreezeDriftVsNextEval": freeze_now != next_eval_version,
    }
    return checks


def history_metrics(h):
    boards = [b for b in h["boards"] if b["reviewed"]]
    rules = [r for b in boards for r in b["rules"]]
    s = lambda k: sum(r.get(k, 0) for r in rules)
    mpn = [r for r in rules if r["rule_id"] == "param-value-mpn-match"]
    by_rule = {}
    for r in rules:
        d = by_rule.setdefault(r["rule_id"], {"detected": 0, "hinted": 0, "hpUnexplained": 0, "hpFindings": 0, "hpTp": 0})
        d["detected"] += r["detected"]
        d["hinted"] += r["defects_hinted"]
        d["hpUnexplained"] += r["hp_false_positives_unexplained"]
        d["hpFindings"] += r["hp_findings"]
        d["hpTp"] += r["hp_true_positives"]
    return {
        "reviewedBoards": len(boards),
        "excludedDraftBoards": len(h["boards"]) - len(boards),
        "ruleCount": h["provenance"]["rule_count"],
        "sameRuleDetected": s("detected"),
        "defectsHinted": s("defects_hinted"),
        "sameRuleDetectedText": f"{s('detected')}/{s('defects_hinted')}",
        "otherRuleMatched": sum(len(b["cross_matches"]) for b in boards),
        "caughtByOtherSum": s("caught_by_other"),
        "missed": s("missed"),
        "mpnDetected": sum(r["detected"] for r in mpn),
        "mpnHinted": sum(r["defects_hinted"] for r in mpn),
        "mpnDetectedText": f"{sum(r['detected'] for r in mpn)}/{sum(r['defects_hinted'] for r in mpn)}",
        "hpFindings": s("hp_findings"),
        "hpTruePositives": s("hp_true_positives"),
        "hpMatchedText": f"{s('hp_true_positives')}/{s('hp_findings')}",
        "hpUnexplained": s("hp_false_positives_unexplained"),
        "fpUnexplainedAll": s("fp_unexplained"),
        "unknownPairs": s("unknown_pairs"),
        "outcomePairs": s("outcome_pairs"),
        "unknownPairsText": f"{s('unknown_pairs')}/{s('outcome_pairs')}",
        "exceptionsHinted": s("exceptions_hinted"),
        "fpOnException": s("fp_on_exception"),
        "hpUnexplainedByRule": {k: v["hpUnexplained"] for k, v in sorted(by_rule.items()) if v["hpUnexplained"]},
        "hintedRulesBreakdown": {k: v for k, v in sorted(by_rule.items()) if v["hinted"] or v["hpUnexplained"]},
        "crossMatches": sorted(x for b in boards for x in b["cross_matches"]),
    }


def run_history_eval(run_root):
    labels_meta = read_json(MAIN_ROOT / "evidence/l4_review/baseline.json")["labels"]
    label_shas = {row["annotations"] for row in labels_meta}
    ann_files = sorted((MAIN_ROOT / "reviewsets").glob("*.json"), key=lambda p: p.name)
    ann_sha_check = []
    for p in ann_files:
        d = acc.digest(p)
        assert d in label_shas, f"reviewset sha not in sealed baseline labels: {p.name}"
        ann_sha_check.append({"file": p.name, "sha256": d, "inBaselineLabels": True})
    signed_count = sum(1 for row in labels_meta if row.get("signed") is True)
    draft_count = sum(1 for row in labels_meta if row.get("signed") is False)
    assert signed_count == 7 and draft_count == 1, (signed_count, draft_count)

    out_json = run_root / "history-current.json"
    args = argparse.Namespace(annotations=[str(p) for p in ann_files], split="holdout", json_path=str(out_json))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = _cmd_review_eval(args)
    assert rc == 0, f"_cmd_review_eval returned {rc}"
    (run_root / "review-eval-stdout.txt").write_text(buf.getvalue(), encoding="utf-8")
    h_cur = read_json(out_json)
    for b in h_cur["boards"]:
        wt_src, main_src = WT / b["source"], MAIN_ROOT / b["source"]
        assert acc.digest(wt_src) == acc.digest(main_src), f"fixture source bytes differ from main: {b['source']}"

    h_post = read_json(MAIN_ROOT / "evidence/l4_review/post/history.json")
    h_next = read_json(MAIN_ROOT / "evidence/l4_next/history-post.json")
    cur_m, post_m, next_m = history_metrics(h_cur), history_metrics(h_post), history_metrics(h_next)
    assert (post_m["sameRuleDetected"], post_m["defectsHinted"], post_m["missed"], post_m["mpnDetected"], post_m["mpnHinted"]) == (22, 57, 31, 17, 19)
    assert (next_m["sameRuleDetected"], next_m["defectsHinted"], next_m["missed"], next_m["mpnDetected"], next_m["mpnHinted"]) == (24, 57, 29, 19, 19)
    assert (next_m["hpTruePositives"], next_m["hpFindings"], next_m["hpUnexplained"], next_m["fpUnexplainedAll"]) == (24, 32, 8, 41)
    assert (next_m["unknownPairs"], next_m["outcomePairs"]) == (55, 97)

    deltas = {}
    keys = ("sameRuleDetected", "defectsHinted", "otherRuleMatched", "missed", "mpnDetected", "mpnHinted",
            "hpTruePositives", "hpFindings", "hpUnexplained", "fpUnexplainedAll", "unknownPairs", "outcomePairs",
            "exceptionsHinted", "fpOnException", "ruleCount")
    for k in keys:
        deltas[k] = {"m9Post": post_m[k], "next1215": next_m[k], "current": cur_m[k]}

    return {
        "split": "holdout",
        "annotatorLabelShaVerifiedAgainstBaseline": True,
        "annotationFilesChecked": len(ann_files),
        "signedLabelsInBaseline": signed_count,
        "draftLabelsExcludedBySplit": draft_count,
        "baselineLabelsSignedFlagCounts": {"signedTrue": signed_count, "signedFalse": draft_count},
        "annotationShaChecks": ann_sha_check,
        "worktreeFixtureBytesEqualMain": True,
        "provenance": {"current": h_cur["provenance"], "m9Post": h_post["provenance"], "next1215": h_next["provenance"]},
        "current": cur_m,
        "historicalM9Post": post_m,
        "historicalNext1215": next_m,
        "deltas": deltas,
        "historicalTableQuotes": [
            find_line(L4NEXT_MD, "| 同规则直接检出 |"),
            find_line(L4NEXT_MD, "| 其他规则同位号配对 |"),
            find_line(L4NEXT_MD, "| 原口径漏检 |"),
            find_line(L4NEXT_MD, "| 数值与型号不符直接检出 |"),
            find_line(L4NEXT_MD, "| WARN 或 ERROR 中有匹配 |"),
            find_line(L4NEXT_MD, "| WARN 或 ERROR 待解释 |"),
            find_line(L4NEXT_MD, "| 含 INFO 待解释 |"),
            find_line(L4NEXT_MD, "| 含 UNKNOWN 的规则与对象组合 |"),
        ],
        "historicalExceptionQuote": find_line(L4NEXT_MD, "历史例外 15 条未触发"),
    }


def log_phase(msg, t0=None):
    extra = f" (+{round(time.perf_counter() - t0, 2)}s)" if t0 is not None else ""
    print(f"[phase {datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}{extra}", file=sys.stderr, flush=True)


def run_archive_pcb(run_root, timings):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        t0 = time.perf_counter()
        acc.replay(run_root)
        timings["replayMs"] = round((time.perf_counter() - t0) * 1000, 2)
        log_phase("acc.replay done", t0)
        t1 = time.perf_counter()
        nxt.detail(run_root)
        timings["detailMs"] = round((time.perf_counter() - t1) * 1000, 2)
        log_phase("nxt.detail done", t1)
        nxt.summary(run_root)
        timings["nativeResultSummaryMs"] = round((time.perf_counter() - t1) * 1000 - timings["detailMs"], 2)
    res_cur = read_json(run_root / "result.json")
    arch_cur = read_json(run_root / "archive.json")
    res_hist = read_json(MAIN_ROOT / "evidence/l4_next/eval/result.json")
    arch_hist = read_json(MAIN_ROOT / "evidence/l4_next/eval/archive.json")

    def summarize(res, arch):
        a = res["archive"]
        return {
            "replayFiles": len(arch),
            "distinctSha256": len({r["sha256"] for r in arch}),
            "pairs": a["pairs"], "localLegPairs": a["local"], "estimatedFullCopperResistance": a["estimated"],
            "fullCopperResistanceText": f"{a['estimated']}/{a['pairs']}",
            "supplyWitness": sum(r["supply_witness"] for r in arch),
            "returnWitness": sum(r["return_witness"] for r in arch),
            "adoptedFacts": sum(v for k, v in a["decisions"].items() if k == "adopted"),
            "referenceFacts": sum(v for k, v in a["decisions"].items() if k == "reference"),
            "decisions": a["decisions"], "demandGaps": a["demand_gaps"],
        }

    cur = summarize(res_cur, arch_cur)
    hist = summarize(res_hist, arch_hist)
    assert (hist["pairs"], hist["localLegPairs"], hist["estimatedFullCopperResistance"], hist["supplyWitness"], hist["returnWitness"], hist["adoptedFacts"], hist["demandGaps"]) == (25, 11, 0, 13, 19, 60, 174), hist
    return {
        "current": cur, "historicalNext1215Sealed": hist,
        "archiveEqualToSealedNext1215": cur == hist,
        "historicalPcbQuote": find_line(L4NEXT_MD, "**25 对 PCB 回路中"),
        "historicalBudgetQuote": find_line(L4NEXT_MD, "仍有 **174 条最大电流缺口**"),
    }


MISSING_FOR_L4 = [
    "① 缺少经工程师签核的新独立高风险真实缺陷样本以形成召回非零分母：tasks/l4_m9.md（第 14 行）规定高风险缺陷召回目标 ≥95% 且「无分母不算百分比」「缺适用的真值不判达标」；当前 first/second/fresh 三份清单中 P0/P1 label=defect 均为 0（high_risk_recall 的 d=0），outputs/review/l4_next/acceptance.md 第 9、18 行明确「独立机器标注未经过工程师签核」「两者分母均为 0，结果留空」。按现有标签实跑只会继续得到 denominator=0，不能判召回达标。",
    "② 缺少非历史复用的新合法例外样本形成误报非零分母与逐项执行证明：例外误报目标 <5%，仅计证实规则实际执行的合法例外（tasks/l4_m9.md 第 12、14 行）。补测 4 条例外同项目、同规则、同系列器件且已参与开发（l4_next/acceptance.md 第 18、27 行明确「不能替代新样本」）；fresh 新批 exception 数为 0；历史 15 条例外「未触发，缺少新协议要求的逐项执行证明」（l4_next/acceptance.md 第 44 行）。L4 验收层面独立新例外分母仍为 0（exceptionFpr.denominator=0）。",
    "③ 25 对 PCB 回路完整铜阻缺口与 8 条高等级 finding 人工裁定项（以 outputs/review/l4_next/acceptance.md 最新数字为准）：第 63 行「完整铜阻 0/25」（13/25 有供电路径见证、19/25 有回流或候选见证、11 对有局部直线走线尺寸；14 对缺多地脚回流分配、5 对多触点共享网络、4 对缺焊盘映射、1 对 GND 连接未证、1 对 NET3 与 $1N127 不符，完整定量还需叠层/铜厚/回流分流/装配/负载/温度条件与可追溯测量记录）；第 44 行「8 条待解释的高等级发现包括该规则 7 条、复位闭合检查 1 条，仍缺人工裁定」（数值与型号规则 7 条 WARN + 复位闭合检查 1 条）；另有第 61 行 174 条最大电流缺口（111 负载脚、46 外接端口、17 供电轨，可能重叠）与第 27 行两处 J4.2 供电方向待核实。",
    "④ 新真值样本需重新封存、冻结新构建后才首测的流程要求：tasks/l4_m9.md 第 3、14 行要求先冻结判据与实现再运行被测版本、独立标注者先看原始设计（不能依据程序输出拟定答案）且「机器独立复核和工程师签核分别登记」；tasks/l4_next.md 第 5 行要求「原件和独立机器标注先封存，冻结实现后才读取原件、身份和标注」「既往归档和两个已见批次只参与开发回归」。12-15 的 fresh 9 行早已解封并用于两处修复（l4_next/acceptance.md 第 5、20-25、75 行），本次及任何后续重跑都只能算解封后开发回归，绝不可冒充新的首次独立盲测；必须另取未接触的新项目族（新公开仓库、非派生、排除既往 sha256），由工程师签核高风险真值与合法例外，重新冻结代码与标注 seal 后只跑一次首封盲测并原样封存。",
]


def run_all(run_id):
    t_start = time.perf_counter()
    sealed_before = collect_sealed_map()
    wt_shelf_before = acc.digest(WT / "blocklib/parts.json")
    main_shelf_before = acc.digest(MAIN_ROOT / "blocklib/parts.json")

    run_root = WT / "outputs/review/l4-recheck-1223" / run_id
    run_root.mkdir(parents=True, exist_ok=False)

    # In-memory build fingerprint on current worktree code BEFORE any read-only ROOT redirection.
    orig_roots = (acc.ROOT, sup.ROOT, nxt.ROOT, nxt.BASE)
    assert acc.ROOT == WT, f"unexpected initial acc.ROOT: {acc.ROOT}"
    freeze_now = acc.freeze()

    guard_checks = run_guard_probes(run_root, freeze_now)

    # Redirect module-level ROOT/BASE used ONLY for read-only baseline/fixture lookups
    # inside blind/evaluate/replay/detail. None of these functions calls freeze() or writes under ROOT;
    # every write target is an explicit 'out' path inside run_root under the worktree outputs dir.
    acc.ROOT = MAIN_ROOT
    sup.ROOT = MAIN_ROOT
    nxt.ROOT = MAIN_ROOT
    nxt.BASE = MAIN_ROOT / "evidence/l4_next/baseline.json"

    timings = {}
    batches = []
    refs = {}
    try:
        first_manifest = MAIN_ROOT / ".tmp_l4_blind/manifest.json"
        second_manifest = MAIN_ROOT / ".tmp_l4_second/manifest.json"
        fresh_manifest = MAIN_ROOT / ".tmp_l4_next_set/manifest.json"
        assert acc.digest(first_manifest) == acc.SEAL
        assert acc.digest(second_manifest) == nxt.SECOND
        assert acc.digest(fresh_manifest) == nxt.FRESH

        t0 = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            acc.blind(first_manifest, run_root / "first")
        timings["firstMs"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        (run_root / "second").mkdir(parents=True, exist_ok=False)
        with contextlib.redirect_stdout(io.StringIO()):
            sup.evaluate(second_manifest, run_root / "second", nxt.SECOND)
        timings["secondMs"] = round((time.perf_counter() - t0) * 1000, 2)

        sources_now = nxt.novel(fresh_manifest)
        sealed_sources = read_json(MAIN_ROOT / "evidence/l4_next/eval/fresh/sources.json")
        fresh_sources_equal_sealed = sources_now == sealed_sources
        assert fresh_sources_equal_sealed, "native novel() sources differ from sealed fresh/sources.json"

        t0 = time.perf_counter()
        (run_root / "fresh").mkdir(parents=True, exist_ok=False)
        with contextlib.redirect_stdout(io.StringIO()):
            sup.evaluate(fresh_manifest, run_root / "fresh", nxt.FRESH)
        timings["freshMs"] = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        log_phase("start archive replay + detail (intrinsically ~180s across two native passes)")
        archive_pcb = run_archive_pcb(run_root, timings)
        timings["archivePcbMs"] = round((time.perf_counter() - t0) * 1000, 2)
        log_phase("archive replay + detail all done", t0)

        t0 = time.perf_counter()
        history = run_history_eval(run_root)
        timings["historyEvalMs"] = round((time.perf_counter() - t0) * 1000, 2)
        log_phase("history review-eval done", t0)
    finally:
        acc.ROOT, sup.ROOT, nxt.ROOT, nxt.BASE = orig_roots

    # Historical sealed summaries computed with the identical compact_metrics_from_rows formula.
    refs["firstBlindOriginal"] = load_sealed_ref(
        "firstBlindOriginal", MAIN_ROOT / "evidence/l4_review/first/blind", "historical-first-sealed",
        find_line(L4ACC_MD, "| 首次盲测 |"), "首轮首版首次盲测封存结果（修复前）")
    refs["firstSeenL4Post"] = load_sealed_ref(
        "firstSeenL4Post", MAIN_ROOT / "evidence/l4_review/post/blind", "historical-post-fix-regression",
        find_line(L4ACC_MD, "| 已见样本回归 |"), "M9 修复版已见样本回归封存结果")
    refs["firstSeenNext1215"] = load_sealed_ref(
        "firstSeenNext1215", MAIN_ROOT / "evidence/l4_next/eval/first", "current-code-historical-seen-reference",
        find_line(L4NEXT_MD, "| 首批已见回归"), "12-15 l4_next 首批已见回归封存结果")
    refs["secondFirstSupplement"] = load_sealed_ref(
        "secondFirstSupplement", MAIN_ROOT / "evidence/l4_review/second", "historical-first-supplement-run",
        find_line(L4ACC_MD, "| 独立补测 |"), "首轮独立补测封存结果（即常被误读的 8/14）")
    refs["secondSeenNext1215"] = load_sealed_ref(
        "secondSeenNext1215", MAIN_ROOT / "evidence/l4_next/eval/second", "current-code-historical-seen-reference",
        find_line(L4NEXT_MD, "| 补测已见回归"), "12-15 l4_next 补测已见回归封存结果")
    refs["freshFirstSealed"] = load_sealed_ref(
        "freshFirstSealed", MAIN_ROOT / "evidence/l4_next/eval/fresh", "historical-first-sealed",
        find_line(L4NEXT_MD, "| **本轮新样本首次执行**"), "12-15 新样本解封前首次封盲执行封存结果")
    refs["freshFollowupSealed"] = load_sealed_ref(
        "freshFollowupSealed", MAIN_ROOT / "evidence/l4_next/followup/fresh", "historical-post-unseal-regression",
        find_line(L4NEXT_MD, "| 解封后修复回归"), "12-15 解封后修复回归封存结果")

    # Verify sealed prose numbers match sealed JSON metrics.
    assert (refs["firstSeenNext1215"]["executed"], refs["firstSeenNext1215"]["total"], refs["firstSeenNext1215"]["matches"]) == (39, 41, 39)
    assert (refs["secondFirstSupplement"]["executed"], refs["secondFirstSupplement"]["total"], refs["secondFirstSupplement"]["matches"]) == (8, 14, 8)
    assert (refs["secondSeenNext1215"]["executed"], refs["secondSeenNext1215"]["total"], refs["secondSeenNext1215"]["matches"]) == (13, 14, 13)
    assert (refs["freshFirstSealed"]["executed"], refs["freshFirstSealed"]["total"], refs["freshFirstSealed"]["matches"]) == (8, 9, 7)
    assert (refs["freshFollowupSealed"]["executed"], refs["freshFollowupSealed"]["total"], refs["freshFollowupSealed"]["matches"]) == (9, 9, 9)

    batch_specs = [
        ("first-seen", "首批已见回归（4 个项目，41 项）", "first", first_manifest, acc.SEAL,
         "使用原生 review_l4_acceptance.blind 实跑（未调用 check_designators，与 review_l4_next.py seen 第 132 行一致）",
         refs["firstSeenNext1215"],
         "l4_next/acceptance.md: " + find_line(L4NEXT_MD, "| 首批已见回归") + " ; l4/acceptance.md: " + find_line(L4ACC_MD, "| 已见样本回归 |") + "（首轮首版盲测为 " + refs["firstBlindOriginal"]["executionText"] + " 执行、" + refs["firstBlindOriginal"]["agreementText"] + " 相符）"),
        ("supplement-seen", "补测已见回归（历史补测 3 项目 4 图，14 项）", "second", second_manifest, nxt.SECOND,
         "使用原生 review_l4_supplement.evaluate（含 check_designators）实跑，与 review_l4_next.py seen 第 134 行一致",
         refs["secondSeenNext1215"],
         "l4_next/acceptance.md: " + find_line(L4NEXT_MD, "| 补测已见回归") + " ; l4/acceptance.md 首轮补测原文: " + find_line(L4ACC_MD, "| 独立补测 |") + "（8/14 是首轮执行项数 8/14、相符 8/8，并非 8 分制得分）"),
        ("l4-next-fresh", "l4_next fresh 批次（2 个项目，9 项——已解封开发回归，非新盲测）", "fresh", fresh_manifest, nxt.FRESH,
         "使用原生 review_l4_supplement.evaluate 与原生 novel() 实跑（含 check_designators），与 review_l4_next.py fresh 第 140-143 行一致；该批 12-15 已解封并用于修复，本次仅为解封后开发回归",
         refs["freshFollowupSealed"],
         "首封盲测原值（historical-first-sealed，只引用封存记录、本次不能重造盲测身份）l4_next/acceptance.md: " + find_line(L4NEXT_MD, "| **本轮新样本首次执行**") + " ; 同报告解封后修复回归: " + find_line(L4NEXT_MD, "| 解封后修复回归")),
    ]

    for name, title, sub, manifest, seal_sha, how, primary_ref, quote in batch_specs:
        summary = read_json(run_root / sub / "summary.json")
        cases = [read_json(cf) for cf in case_files(run_root / sub)]
        rows = [r for c in cases for r in c["rows"]]
        m = compact_metrics_from_rows(rows)
        assert m["executed"] == summary["executed"] and m["matches"] == summary["correct"] and m["mismatches"] == summary["wrong"]
        assert m["mismatches"] + m["matches"] == m["executed"]
        m["ruleErrors"] = sum(len(c.get("rule_errors", [])) for c in cases)
        cur_row_views = sorted((row_view(r) for r in rows), key=lambda x: x["id"])
        board_errors = sum(1 for c in cases if "error" in c)
        row_times = [c["time_ms"]["total"] for c in cases if "time_ms" in c]
        timings[f"{sub}TotalMs"] = round(sum(row_times), 3)
        timings[f"{sub}MedianMs"] = round(sorted(row_times)[len(row_times) // 2], 3) if row_times else None

        deltas_vs_1215 = row_deltas(cur_row_views, refs[{"first": "firstSeenNext1215", "second": "secondSeenNext1215", "fresh": "freshFollowupSealed"}[sub]]["_rows"])
        extra_deltas = {}
        if sub == "first":
            extra_deltas["vsL4PostRegression"] = row_deltas(cur_row_views, refs["firstSeenL4Post"]["_rows"])
            extra_deltas["vsOriginalFirstBlind"] = row_deltas(cur_row_views, refs["firstBlindOriginal"]["_rows"])
        elif sub == "second":
            extra_deltas["vsFirstSupplement8of14"] = row_deltas(cur_row_views, refs["secondFirstSupplement"]["_rows"])
        else:
            extra_deltas["vsOriginalFirstSealedBlind"] = row_deltas(cur_row_views, refs["freshFirstSealed"]["_rows"])

        batches.append({
            "name": name, "title": title, "role": "current-code-post-unseal-regression",
            "isIndependentBlindTest": False, "currentCodeExecuted": True,
            "howExecuted": how,
            "manifestSha256": seal_sha, "annotator": summary.get("annotator"),
            "annotatorIsMachineNotEngineerSigned": True,
            "boards": summary.get("boards"), "families": summary.get("families"), "kinds": summary.get("kinds"),
            "boardErrors": board_errors, "summaryErrorsField": summary.get("errors"),
            **m,
            "nativeSummaryHighRiskRecall": summary["high_risk_recall"],
            "nativeSummaryFalsePositive": summary["false_positive"],
            "rowViews": cur_row_views,
            "historicalReference": quote,
            "primaryComparisonSealedKey": primary_ref["key"],
            "primaryComparisonSealedMetrics": public_ref(primary_ref),
            "rowDeltasVsPrimarySealed": deltas_vs_1215,
            "rowDeltasVsOtherHistorical": extra_deltas,
            "freshSourcesEqualSealedSourcesJson": fresh_sources_equal_sealed if sub == "fresh" else None,
        })

    sealed_after = collect_sealed_map()
    wt_shelf_after = acc.digest(WT / "blocklib/parts.json")
    main_shelf_after = acc.digest(MAIN_ROOT / "blocklib/parts.json")
    evidence_unchanged = (sealed_before == sealed_after and wt_shelf_before == wt_shelf_after and main_shelf_before == main_shelf_after)
    assert evidence_unchanged, "EVIDENCE OR SHELF POLLUTION DETECTED"

    git_now = read_git_head(WT)
    shelf_path_now = Path(default_library_path()).resolve()
    summary_obj = {
        "schema": "boardwise.l4RecheckSummary/1",
        "taskId": "r4-l4-recheck",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runId": run_id,
        "codeCommit": git_now["commit"],
        "branch": git_now["branch"],
        "worktreeRoot": "<WT>",
        "sealedEvidenceRoot": MAIN_ROOT.as_posix(),
        "artifactDir": run_root.relative_to(WT).as_posix(),
        "pythonPathBoardwise": Path(boardwise.__file__).resolve().relative_to(WT).as_posix(),
        "boardwiseVersion": boardwise.__version__,
        "rustReviewMode": os.environ.get("BOARDWISE_RUST_REVIEW"),
        "l4Passed": False,
        "l4PassedReason": "高风险缺陷召回与独立新合法例外误报的分母均为 0（缺工程师签核的独立真值），按 tasks/l4_m9.md「无分母不算百分比」「缺适用的真值不判达标」不能判 L4 通过；fresh 首封盲测原执行率 8/9=88.89% 低于 95% 目标，且该批已解封，本次全部重跑仅属解封后开发回归。",
        "highRiskRecall": {"numerator": 0, "denominator": 0, "rate": None, "status": "missing-ground-truth"},
        "exceptionFpr": {"numerator": 0, "denominator": 0, "rate": None, "status": "missing-ground-truth"},
        "missingForL4Pass": list(MISSING_FOR_L4),
        "evidenceShaUnchanged": True,
        "evidenceFilesHashedCount": len(sealed_before),
        "evidenceShaMapDigest": sha_obj(sealed_before),
        "shelfIntegrity": {
            "defaultLibraryPathRelative": shelf_path_now.relative_to(WT).as_posix() if shelf_path_now.is_relative_to(WT) else norm_text(str(shelf_path_now)),
            "worktreeShelfSha256": wt_shelf_after,
            "mainShelfSha256": main_shelf_after,
            "worktreeAndMainShelfIdentical": wt_shelf_after == main_shelf_after,
            "shelfUnchangedDuringRun": wt_shelf_before == wt_shelf_after,
        },
        "batches": batches,
        "historicalFirstSealedReferences": [public_ref(refs["firstBlindOriginal"]), public_ref(refs["freshFirstSealed"])],
        "sealedReferences": {k: public_ref(v) for k, v in sorted(refs.items())},
        "historySigned": history,
        "archivePcb": archive_pcb,
        "nativeGuardChecks": guard_checks,
        "timingsMs": {**timings, "totalScriptMs": round((time.perf_counter() - t_start) * 1000, 2)},
    }
    return summary_obj, sealed_before, sealed_after, wt_shelf_before, wt_shelf_after


VOLATILE_TOP_KEYS = {"timestamp", "runId", "codeCommit", "branch", "worktreeRoot", "artifactDir", "timingsMs"}


def canonical_for_verify(summary):
    out = {k: v for k, v in summary.items() if k not in VOLATILE_TOP_KEYS}
    out = json.loads(json.dumps(out, ensure_ascii=False))

    volatile_sub = {
        "provenance", "elapsedMs", "command", "stderrTail", "stdoutTail", "sampleChangedFilesVsNextEval",
        "worktreeShelfSha256", "mainShelfSha256", "defaultLibraryPathRelative", "annotationShaChecks",
        "worktreeSrcPyCount", "changedCommonCountVsPost", "addedCountVsPost",
        "changedCommonCountVsNextEval", "addedCountVsNextEval",
        "worktreeRawSha256", "worktreeRawMatchesBaseline", "worktreeRawModeRaised", "worktreeRawCrlfNote",
        "rawFreezeDriftVsPost", "rawFreezeDriftVsNextEval", "mainWorkingTreeRawSha256",
    }

    def clean(node):
        if isinstance(node, dict):
            return {k: clean(v) for k, v in sorted(node.items()) if k not in volatile_sub}
        if isinstance(node, list):
            return [clean(v) for v in node]
        if isinstance(node, str):
            return norm_text(node)
        return node

    return clean(out)


def find_diffs(a, b, prefix="", limit=25):
    diffs = []
    if isinstance(a, bool) != isinstance(b, bool):
        return [f"{prefix}: bool/non-bool mismatch {a!r} != {b!r}"]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if a != b:
            return [f"{prefix}: committed={a!r} recomputed={b!r}"]
        return []
    if type(a) is not type(b):
        return [f"{prefix}: type {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                diffs.append(f"{prefix}.{k}: missing in recomputed")
            elif k not in b:
                diffs.append(f"{prefix}.{k}: extra in recomputed")
            else:
                diffs.extend(find_diffs(a[k], b[k], f"{prefix}.{k}", limit))
            if len(diffs) >= limit:
                return diffs[:limit]
    elif isinstance(a, list):
        if len(a) != len(b):
            return [f"{prefix}: len {len(a)} != {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            diffs.extend(find_diffs(x, y, f"{prefix}[{i}]", limit))
            if len(diffs) >= limit:
                return diffs[:limit]
    else:
        if a != b:
            diffs.append(f"{prefix}: committed={a!r} recomputed={b!r}")
    return diffs[:limit]


def main():
    parser = argparse.ArgumentParser(description="Read-only L4 recheck on current code (single-process scoring).")
    parser.add_argument("--verify", type=Path, help="Recompute and compare key fields against an existing recheck-summary.json")
    args = parser.parse_args()

    run_id = ("verify-" if args.verify else "run-") + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    summary_obj, before, after, ws_b, ws_a = run_all(run_id)

    if args.verify:
        target = read_json(args.verify)
        # Also check sealed evidence still hashes to the committed digest.
        digest_now = summary_obj["evidenceShaMapDigest"]
        digest_committed = target.get("evidenceShaMapDigest")
        diffs = []
        if digest_now != digest_committed:
            diffs.append(f"evidenceShaMapDigest: committed={digest_committed} now={digest_now}")
        diffs.extend(find_diffs(canonical_for_verify(target), canonical_for_verify(summary_obj)))
        if diffs:
            print("AUDIT ERROR")
            for d in diffs[:25]:
                print("DIFF", d)
            return 1
        print(f"VERIFY_OK committedCodeCommit={target.get('codeCommit')} verifyCodeCommit={summary_obj['codeCommit']} batches={[ (b['name'], b['executionText'], b['agreementText']) for b in summary_obj['batches'] ]}")
        return 0

    # Normal mode: write tracked summary and before/after evidence sha manifests (all inside allowed dir).
    write_json(TRACKED_DIR / "evidence-sha-before.json", {
        "capturedAt": datetime.now(timezone.utc).isoformat(), "root": MAIN_ROOT.as_posix(),
        "note": "All files recursively under evidence/l4_review, evidence/l4_next, .tmp_l4_blind, .tmp_l4_second, .tmp_l4_next_set plus reviewsets/*.json and blocklib/parts.json (read-only). Keys relative to root.",
        "fileCount": len(before), "shaMapDigest": sha_obj(before), "files": before,
        "worktreeBlocklibPartsSha256": ws_b,
    })
    write_json(TRACKED_DIR / "evidence-sha-after.json", {
        "capturedAt": datetime.now(timezone.utc).isoformat(), "root": MAIN_ROOT.as_posix(),
        "note": "Recomputed after all recheck batches, archive replay and history review-eval; asserted byte-for-byte equal to evidence-sha-before.json.",
        "fileCount": len(after), "shaMapDigest": sha_obj(after), "files": after,
        "worktreeBlocklibPartsSha256": ws_a,
        "identicalToBefore": before == after and ws_b == ws_a,
    })
    write_json(TRACKED_DIR / "recheck-summary.json", summary_obj)
    brief = {
        "summaryPath": (TRACKED_DIR / "recheck-summary.json").as_posix(),
        "l4Passed": summary_obj["l4Passed"], "evidenceShaUnchanged": summary_obj["evidenceShaUnchanged"],
        "evidenceFilesHashedCount": summary_obj["evidenceFilesHashedCount"],
        "batches": [{"name": b["name"], "exec": b["executionText"], "agree": b["agreementText"], "wrong": b["mismatches"], "undet": b["undetermined"], "p1": b["p1Text"], "fp": b["falsePositive"]} for b in summary_obj["batches"]],
        "history": {k: summary_obj["historySigned"]["current"][k] for k in ("sameRuleDetectedText", "mpnDetectedText", "hpMatchedText", "hpUnexplained", "fpUnexplainedAll", "unknownPairsText", "ruleCount", "fpOnException", "exceptionsHinted")},
        "archivePcb": summary_obj["archivePcb"]["current"],
        "guardTriggered": {k: v for k, v in summary_obj["nativeGuardChecks"].items() if isinstance(v, dict) and ("guardTriggered" in v or "guardOrContractBlockedBeforeAnyWrite" in v)},
        "timingsMs": summary_obj["timingsMs"],
    }
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())