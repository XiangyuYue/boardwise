#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双绘评测台账校验与指标统计器（draw-gen-s1 G05）。

依据：docs/draw-development-process.md（GOV1 版）§2.1、§3.4–3.6、§4.4，以及 G05 任务书。
只做防污染台账校验与比率统计，不是编译器/布局器/路由器，不读写真机、不联网、不改 src/。
运行时绝不删除任何文件：report 只写显式 --out 新文件（已存在默认拒写），--force 覆盖前先新建备份。
纯函数 API：validate_manifest / validate_batch / compute_metrics。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "draw-gen-s1-dual-draw/v1"
SPLITS = ("dev", "regression", "blind")
EXPERIMENT_KINDS = ("e2e_prompt", "same_netlist_replay")
PROBLEM_KINDS = ("open_nl", "schematic_repro")
ALLOWED_STATUSES = (
    "completed", "submitted", "accepted",
    "rejected", "blocked", "failed", "refused", "timeout",
    "unverified", "pending", "needs_user_decision", "needs_more_evidence",
)
# 总纲与任务书明确规定 pending / unverified 记为未完成但仍在分母
NON_COMPLETE_STATUSES = ("pending", "unverified")
ATTRIBUTION_BUCKETS = ("①需求", "②知识", "③用法", "④反馈", "⑤流程", "⑥真缺操作", "⑦实现故障")
AGENT_BUCKETS = ("①需求", "②知识", "③用法", "④反馈", "⑤流程")
TOOL_BUCKETS = ("⑥真缺操作", "⑦实现故障")
_BUCKET_ALIASES: dict[str, str] = {}
for _b in ATTRIBUTION_BUCKETS:
    _BUCKET_ALIASES[_b] = _b
    _BUCKET_ALIASES[_b[1:]] = _b

REQUIRED_MANIFEST_KEYS = [
    "problem_id", "source_project_id", "split", "ever_used_for_tuning",
    "experiment_kind", "problem_kind", "prompt_sha256", "a_prompt_sha256",
    "b_prompt_sha256", "model_config", "budget_limits", "sides", "reviewers",
]
REQUIRED_REVIEWER_KEYS = ["critic03_a_id", "critic03_b_id", "c_electrical_id", "d_visual_id"]
REQUIRED_PASS_KEYS = [
    "status", "complete_drawing_bool", "three_gates_passed_bool",
    "sealed_before_review_bool", "tool_code_changed_during_run_bool",
    "manual_design_or_drawing_interventions_int",
]
_MULTI_OWNER_RE = re.compile(r"[\s,;、|]+")
_HEX64_RE = re.compile(r"[0-9a-fA-F]{64}")
_SIDES = ("A", "B")


# ---------------------------------------------------------------------------
# 基础类型工具（防 bool 被当 int 混过计数校验）
# ---------------------------------------------------------------------------

def _is_bool(v: Any) -> bool:
    return isinstance(v, bool)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_nonempty_str(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _is_hex64(v: Any) -> bool:
    return isinstance(v, str) and _HEX64_RE.fullmatch(v) is not None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _owner_id_ok(v: Any) -> bool:
    """单个责任子代理 ID：非空字符串，且不得是数组或分隔符拼接的多人串。"""
    return _is_nonempty_str(v) and _MULTI_OWNER_RE.search(v) is None


def _artifact_manifest_nonempty(v: Any) -> bool:
    if isinstance(v, dict):
        return len(v) > 0
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, list):
        return len(v) > 0
    return False


def _has_seal_evidence(pass_rec: dict) -> bool:
    return _is_nonempty_str(pass_rec.get("sealed_at_utc")) and _artifact_manifest_nonempty(pass_rec.get("artifact_sha256_manifest"))


def _side_rec(item: dict, side: str) -> dict:
    sides = item.get("sides") if isinstance(item, dict) else None
    rec = sides.get(side) if isinstance(sides, dict) else None
    return rec if isinstance(rec, dict) else {}


def _first_pass(item: dict, side: str) -> dict:
    fp = _side_rec(item, side).get("first_pass")
    return fp if isinstance(fp, dict) else {}


def _final_pass(item: dict, side: str) -> dict | None:
    fin = _side_rec(item, side).get("final")
    return fin if isinstance(fin, dict) else None


# ---------------------------------------------------------------------------
# 核心纯函数判据（自测变异通过替换模块内同名引用证明断言因果有效）
# ---------------------------------------------------------------------------

def _denominator_items(items: list) -> list:
    """分母恒为全部派题数：绝不剔除 failed/refused/timeout/unverified/pending。"""
    return list(items)


def _is_first_pass_independent_complete(pass_rec: dict) -> bool:
    """首次独立完整成图：完整 + 先封存后评审 + 未临题改工具 + 0 人工干预 + 有封存证据 + 非未完成态。"""
    if not isinstance(pass_rec, dict):
        return False
    if pass_rec.get("status") in NON_COMPLETE_STATUSES:
        return False
    if pass_rec.get("complete_drawing_bool") is not True:
        return False
    if pass_rec.get("sealed_before_review_bool") is not True:
        return False
    if pass_rec.get("tool_code_changed_during_run_bool") is not False:
        return False
    inter = pass_rec.get("manual_design_or_drawing_interventions_int")
    if not _is_int(inter) or inter != 0:
        return False
    if not _has_seal_evidence(pass_rec):
        return False
    return True


def _is_final_complete(final_rec: dict | None) -> bool:
    """迭代后完整成图：看终稿交付本身，人工干预/工具改动只另计不抹掉终稿，分母不变。"""
    if not isinstance(final_rec, dict):
        return False
    if final_rec.get("status") in NON_COMPLETE_STATUSES:
        return False
    return final_rec.get("complete_drawing_bool") is True


def _is_final_three_gate(final_rec: dict | None) -> bool:
    if not _is_final_complete(final_rec):
        return False
    return final_rec.get("three_gates_passed_bool") is True  # type: ignore[union-attr]


def _passes_owner_separation(m: dict) -> bool:
    """一图一子代理 + 审查者不得自签/代画（A/B 责任者彼此不同且不等于任一审查者）。"""
    if not isinstance(m, dict):
        return False
    sides = m.get("sides")
    reviewers = m.get("reviewers")
    if not isinstance(sides, dict) or not isinstance(reviewers, dict):
        return False
    a_owner = _side_rec(m, "A").get("owner_drawing_subagent_id")
    b_owner = _side_rec(m, "B").get("owner_drawing_subagent_id")
    if not (_owner_id_ok(a_owner) and _owner_id_ok(b_owner)):
        return False
    if a_owner == b_owner:
        return False
    rids = [reviewers.get(k) for k in REQUIRED_REVIEWER_KEYS]
    for rid in rids:
        if not _is_nonempty_str(rid):
            return False
        if rid == a_owner or rid == b_owner:
            return False
    return True


def _owner_separation_messages(m: dict) -> list[str]:
    errs: list[str] = []
    sides = m.get("sides") if isinstance(m.get("sides"), dict) else {}
    a_rec = sides.get("A") if isinstance(sides.get("A"), dict) else {}
    b_rec = sides.get("B") if isinstance(sides.get("B"), dict) else {}
    a_owner = a_rec.get("owner_drawing_subagent_id")
    b_owner = b_rec.get("owner_drawing_subagent_id")
    for label, val in (("sides.A.owner_drawing_subagent_id", a_owner), ("sides.B.owner_drawing_subagent_id", b_owner)):
        if isinstance(val, (list, tuple, dict)):
            errs.append(f"一图一子代理违反：{label} 严禁数组/多人列表，必须是单个非空字符串（当前为 {type(val).__name__}）")
        elif not _is_nonempty_str(val):
            errs.append(f"一图一子代理违反：{label} 必须是非空字符串")
        elif not _owner_id_ok(val):
            errs.append(f"一图一子代理违反：{label} 疑似多人拼接或含空白/分隔符（{val!r}），每张图只能登记一个责任子代理 ID")
    if _owner_id_ok(a_owner) and _owner_id_ok(b_owner) and a_owner == b_owner:
        errs.append(f"一图一子代理违反：A 与 B 的 owner_drawing_subagent_id 相同（{a_owner}），两侧必须由各自独立责任子代理绘制")
    reviewers = m.get("reviewers") if isinstance(m.get("reviewers"), dict) else {}
    for k in REQUIRED_REVIEWER_KEYS:
        rid = reviewers.get(k)
        if not _is_nonempty_str(rid):
            errs.append(f"reviewers.{k} 必须是非空字符串（审查子代理 ID）")
            continue
        if _owner_id_ok(a_owner) and rid == a_owner:
            errs.append(f"审查者代画/自签违反：reviewers.{k}（{rid}）等于 A 侧绘图责任者 owner_drawing_subagent_id，审查者只审不画")
        if _owner_id_ok(b_owner) and rid == b_owner:
            errs.append(f"审查者代画/自签违反：reviewers.{k}（{rid}）等于 B 侧绘图责任者 owner_drawing_subagent_id，审查者只审不画")
    return errs


def _passes_independence_flags(m: dict) -> bool:
    a = _side_rec(m, "A")
    b = _side_rec(m, "B")
    return (
        a.get("used_easyedatool") is False
        and a.get("saw_b_artifacts") is False
        and b.get("used_boardwise_drawing_for_B") is False
        and b.get("saw_a_artifacts") is False
    )


def _independence_messages(m: dict) -> list[str]:
    errs: list[str] = []
    checks = [
        ("A", "used_easyedatool", "A 侧严禁使用 easyedatool 生成底稿/布局/网表"),
        ("A", "saw_b_artifacts", "A 侧严禁读取 B 侧产物/中间网表（参考输出喂 A）"),
        ("B", "used_boardwise_drawing_for_B", "B 侧严禁调用 boardwise 绘图替 B 画（两侧工具链必须分开）"),
        ("B", "saw_a_artifacts", "B 侧严禁读取 A 侧产物/网表（互喂 A 网表给 B）"),
    ]
    for side, key, why in checks:
        rec = _side_rec(m, side)
        val = rec.get(key)
        if val is True:
            errs.append(f"双绘独立性违反：sides.{side}.{key}=true —— {why}")
        elif val is not False:
            errs.append(f"双绘独立性字段缺失或非布尔：sides.{side}.{key} 必须显式写布尔 false（不得省略或填非布尔值绕过检查）")
    return errs


def _root_key(item: dict) -> str:
    df = item.get("derived_from_source_id") if isinstance(item, dict) else None
    sp = item.get("source_project_id") if isinstance(item, dict) else None
    if _is_nonempty_str(df):
        return df.strip()
    return sp.strip() if _is_nonempty_str(sp) else ""


def _lineage_ids(item: dict) -> set[str]:
    ids: set[str] = set()
    if not isinstance(item, dict):
        return ids
    sp = item.get("source_project_id")
    df = item.get("derived_from_source_id")
    if _is_nonempty_str(sp):
        ids.add(sp.strip())
    if _is_nonempty_str(df):
        ids.add(df.strip())
    rk = _root_key(item)
    if rk:
        ids.add(rk)
    return ids


def _find_cross_split_lineage_leaks(items: list) -> list[str]:
    """同一根源（source_project_id / derived_from_source_id 血缘标识）跨不同 split 即泄漏。"""
    by_root: dict[str, list[tuple[str, str]]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        split = it.get("split")
        if not isinstance(split, str):
            continue
        pid = it.get("problem_id") if _is_nonempty_str(it.get("problem_id")) else "<未命名>"
        for lid in _lineage_ids(it):
            by_root.setdefault(lid, []).append((split, pid))
    leaks: list[str] = []
    for lid, pairs in sorted(by_root.items()):
        splits = sorted({s for s, _ in pairs})
        if len(splits) > 1:
            detail = "、".join(f"{s}:{p}" for s, p in sorted(set(pairs)))
            leaks.append(f"同源跨集泄漏：根源/血缘标识 {lid!r} 同时出现在多个 split（{", ".join(splits)}），明细=[{detail}]；同源改名/参数衍生必须同集")
    return leaks


# ---------------------------------------------------------------------------
# 单题与批次校验
# ---------------------------------------------------------------------------

def _validate_pass_record(rec: Any, label: str, is_first: bool, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(rec, dict):
        errors.append(f"{label} 必须是对象（first_pass 必填；final 可选但若给出须为对象）")
        return
    for k in REQUIRED_PASS_KEYS:
        if k not in rec:
            errors.append(f"{label} 缺少必填字段 {k}")
    st = rec.get("status")
    if "status" in rec:
        if not isinstance(st, str) or st not in ALLOWED_STATUSES:
            errors.append(f"{label}.status 非法（{st!r}），允许值：{", ".join(ALLOWED_STATUSES)}")
    for bk in ("complete_drawing_bool", "three_gates_passed_bool", "sealed_before_review_bool", "tool_code_changed_during_run_bool"):
        if bk in rec and not _is_bool(rec[bk]):
            errors.append(f"{label}.{bk} 必须是布尔值 true/false，不能是字符串或数字")
    if "manual_design_or_drawing_interventions_int" in rec:
        iv = rec["manual_design_or_drawing_interventions_int"]
        if not _is_int(iv) or iv < 0:
            errors.append(f"{label}.manual_design_or_drawing_interventions_int 必须是非负整数（0 也显式写 0）")
    for sk in ("sealed_at_utc",):
        if sk in rec and rec[sk] is not None and not isinstance(rec[sk], str):
            errors.append(f"{label}.{sk} 必须是 ISO-8601 UTC 字符串（如 2026-12-26T08:00:00Z）或 null")
    if "artifact_sha256_manifest" in rec and rec["artifact_sha256_manifest"] is not None:
        am = rec["artifact_sha256_manifest"]
        if isinstance(am, dict):
            for ak, av in am.items():
                if not _is_nonempty_str(ak) or not _is_hex64(av):
                    errors.append(f"{label}.artifact_sha256_manifest 的键必须是非空相对路径、值必须是 64 位 SHA-256 hex（问题项：{ak!r}）")
                    break
        elif not isinstance(am, (str, list)):
            errors.append(f"{label}.artifact_sha256_manifest 必须是非空 SHA-256 字典、清单文件路径字符串或清单条目数组")
    if "wall_minutes" in rec and rec["wall_minutes"] is not None:
        if not _is_num(rec["wall_minutes"]) or rec["wall_minutes"] < 0:
            errors.append(f"{label}.wall_minutes 若填写必须是非负有限数值（分钟）")
    if "steps_used" in rec and rec["steps_used"] is not None:
        if not _is_int(rec["steps_used"]) or rec["steps_used"] < 0:
            errors.append(f"{label}.steps_used 若填写必须是非负整数")
    tgd = rec.get("three_gates_detail")
    if tgd is not None and not isinstance(tgd, dict):
        errors.append(f"{label}.three_gates_detail 若填写必须是对象")
    elif isinstance(tgd, dict):
        if "expectedNetlistChecked" in tgd and not _is_bool(tgd["expectedNetlistChecked"]):
            errors.append(f"{label}.three_gates_detail.expectedNetlistChecked 必须是布尔值")
        if "skipped" in tgd and not isinstance(tgd["skipped"], list):
            errors.append(f"{label}.three_gates_detail.skipped 必须是数组（draw lint 跳过项列表）")
        if "negative_control_all_failed" in tgd and not _is_bool(tgd["negative_control_all_failed"]):
            errors.append(f"{label}.three_gates_detail.negative_control_all_failed 必须是布尔值")
        if rec.get("three_gates_passed_bool") is True:
            if tgd.get("expectedNetlistChecked") is False:
                errors.append(f"{label} 声明 three_gates_passed_bool=true 但 three_gates_detail.expectedNetlistChecked=false（未核对期望网表不算三关通过）")
            if isinstance(tgd.get("skipped"), list) and len(tgd["skipped"]) > 0:
                sk_items = tgd["skipped"]
                errors.append(f"{label} 声明 three_gates_passed_bool=true 但 draw lint skipped 非空 {sk_items}（有谓词被跳过，沉默不算电学一致）")
            if tgd.get("negative_control_all_failed") is False:
                errors.append(f"{label} 声明 three_gates_passed_bool=true 但错网负控未全部判 FAIL（negative_control_all_failed=false，疑似恒绿对拍脚本）")

    # 指标纯洁性与一致性提示（任务书规定：这些不阻断语法通过，但影响首次独立分子并必须警告）
    inter = rec.get("manual_design_or_drawing_interventions_int")
    reasons: list[str] = []
    if rec.get("sealed_before_review_bool") is False:
        reasons.append("sealed_before_review_bool=false（未做到先封存后评审）")
    if rec.get("tool_code_changed_during_run_bool") is True:
        reasons.append("tool_code_changed_during_run_bool=true（运行期改过工具代码）")
    if _is_int(inter) and inter > 0:
        reasons.append(f"人工干预 {inter} 次（manual_design_or_drawing_interventions_int>0）")
    if is_first and not _has_seal_evidence(rec):
        warnings.append(f"{label} 缺 sealed_at_utc 或 artifact_sha256_manifest 为空/缺失：首次独立完整成图判 false")
    if is_first and reasons and rec.get("complete_drawing_bool") is True:
        warnings.append(f"{label} 虽 complete_drawing_bool=true，但伴随 {"；".join(reasons)}：首次独立完整成图判 false（终稿另计）")
    if rec.get("three_gates_passed_bool") is True and rec.get("complete_drawing_bool") is False:
        warnings.append(f"{label} three_gates_passed_bool=true 但 complete_drawing_bool=false，口径矛盾：三关率分子按完整且过三关计")
    if st in ("failed", "refused", "timeout") and rec.get("complete_drawing_bool") is True:
        warnings.append(f"{label} status={st} 但 complete_drawing_bool=true，请核对运行状态与完成标记是否填错")


def _norm_c_review(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    out = {}
    for k in ("satisfied", "equivalent", "missing", "wrong"):
        v = raw.get(k)
        if not _is_int(v) or v < 0:
            return None
        out[k] = v
    if sum(out.values()) <= 0:
        return None
    return out


def _norm_pin_match(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    matched = raw.get("matched", raw.get("pinExactMatch"))
    total = raw.get("total", raw.get("pinDeclaredTotal"))
    if not _is_int(matched) or not _is_int(total):
        return None
    if matched < 0 or total <= 0 or matched > total:
        return None
    src = raw.get("source")
    return {"matched": matched, "total": total, "source": src.strip() if _is_nonempty_str(src) else "unspecified"}


def _validate_c_review(raw: Any, label: str, errors: list[str]) -> None:
    if raw is None:
        return
    if _norm_c_review(raw) is None:
        errors.append(f"{label} 必须含非负整数四桶 satisfied/equivalent/missing/wrong 且总数>0（未审 C 请省略该字段或填 null，严禁编 0 冒充已审）")


def _validate_pin_match(raw: Any, label: str, errors: list[str]) -> None:
    if raw is None:
        return
    if _norm_pin_match(raw) is None:
        errors.append(f"{label} 必须提供 matched/total（或 pinExactMatch/pinDeclaredTotal）整数且满足 0<=matched<=total、total>0；无 Protel2/C 读数请省略或填 null")


def _bucket_of(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    return _BUCKET_ALIASES.get(raw.strip())


def _validate_attribution(raw: Any, label: str, errors: list[str]) -> None:
    if raw is None:
        return
    if not isinstance(raw, dict):
        errors.append(f"{label} 必须是对象（七桶归因）")
        return
    pb = _bucket_of(raw.get("primary_bucket", raw.get("primaryBucket")))
    if pb is None:
        errors.append(f"{label}.primary_bucket 必须是七桶之一：{", ".join(ATTRIBUTION_BUCKETS)}（也接受不带圈号写法如 需求）")
        return
    sb = raw.get("secondary_buckets", raw.get("secondaryBuckets"))
    if sb is not None:
        if not isinstance(sb, list) or any(_bucket_of(x) is None for x in sb):
            errors.append(f"{label}.secondary_buckets 若填写必须是七桶名称数组")
    ep = raw.get("evidence_path", raw.get("evidencePath"))
    if ep is not None and not isinstance(ep, str):
        errors.append(f"{label}.evidence_path 必须是字符串路径")
    if pb in TOOL_BUCKETS:
        ex = raw.get("excluded_agent_buckets", raw.get("excludedAgentBuckets"))
        mc = raw.get("minimal_repro_command", raw.get("minimalReproCommand"))
        rp = raw.get("receipt_path", raw.get("receiptPath"))
        ex_ok = (_is_nonempty_str(ex) or (isinstance(ex, list) and len(ex) > 0 and all(_is_nonempty_str(x) for x in ex)))
        if not (ex_ok and _is_nonempty_str(mc) and _is_nonempty_str(rp)):
            errors.append(                f"{label} 归因判工具侧桶 {pb} 缺前置证据：须先排除①–⑤并填写非空 excluded_agent_buckets、"                "minimal_repro_command 与 receipt_path（总纲 §3.6：未排除 Agent 五类与最小复现前不得判⑥/⑦）"
            )


def validate_manifest(manifest: Any) -> dict:
    """单题校验纯函数：返回 {ok, errors, warnings, reviewer_overlap_notes, ...}，不抛输入形状异常。"""
    errors: list[str] = []
    warnings: list[str] = []
    overlap_notes: list[str] = []
    if not isinstance(manifest, dict):
        return {"ok": False, "errors": ["manifest 必须是 JSON 对象（dict）"], "warnings": [], "reviewer_overlap_notes": []}

    for k in REQUIRED_MANIFEST_KEYS:
        if k not in manifest:
            errors.append(f"缺少必填顶层字段 {k}")

    for sk in ("problem_id", "source_project_id"):
        if sk in manifest and not _is_nonempty_str(manifest[sk]):
            errors.append(f"{sk} 必须是非空字符串")
    if manifest.get("derived_from_source_id") is not None and "derived_from_source_id" in manifest:
        if not _is_nonempty_str(manifest["derived_from_source_id"]):
            errors.append("derived_from_source_id 可省略或为 null；若填写必须是非空根源标识字符串")
    sp = manifest.get("source_project_id")
    df = manifest.get("derived_from_source_id")
    if _is_nonempty_str(sp) and _is_nonempty_str(df) and sp.strip() == df.strip():
        warnings.append("derived_from_source_id 与 source_project_id 相同（未发生改名/衍生根分离），通常衍生题 source_project_id 为变体标识、derived_from_source_id 指原根")

    split = manifest.get("split")
    if "split" in manifest and split not in SPLITS:
        errors.append(f"split 必须是 {{'dev', 'regression', 'blind'}} 之一（当前：{split!r}）")
    if "ever_used_for_tuning" in manifest and not _is_bool(manifest.get("ever_used_for_tuning")):
        errors.append("ever_used_for_tuning 必须是布尔值 true/false")
    if split == "blind" and manifest.get("ever_used_for_tuning") is True:
        errors.append("split=blind 但 ever_used_for_tuning=true：凡被开发调试、提示词/SOP 改进或示例引用看过的题永不得报盲测（总纲 §3.6 看过的转回归）")

    for field, allowed in (("experiment_kind", EXPERIMENT_KINDS), ("problem_kind", PROBLEM_KINDS)):
        if field in manifest and manifest[field] not in allowed:
            errors.append(f"{field} 必须是 {list(allowed)} 之一（当前：{manifest[field]!r}）")

    hsrc = manifest.get("hidden_source_netlist_given_to_both")
    if hsrc is not None and not _is_bool(hsrc):
        errors.append("hidden_source_netlist_given_to_both 若填写必须是布尔值")
    if hsrc is True and manifest.get("problem_kind") != "schematic_repro":
        errors.append("hidden_source_netlist_given_to_both=true 但 problem_kind 不是 schematic_repro：自然语言开放题（open_nl）禁止给双方附隐藏源网表，若有附源必须改为 problem_kind=schematic_repro 并披露")

    hashes = [manifest.get(k) for k in ("prompt_sha256", "a_prompt_sha256", "b_prompt_sha256")]
    for k, hv in zip(("prompt_sha256", "a_prompt_sha256", "b_prompt_sha256"), hashes):
        if k in manifest and not _is_hex64(hv):
            errors.append(f"{k} 必须是 64 位十六进制 SHA-256 字符串")
    if all(_is_hex64(hv) for hv in hashes):
        if not (hashes[0].lower() == hashes[1].lower() == hashes[2].lower()):
            errors.append("题面哈希不一致：a_prompt_sha256、b_prompt_sha256 与 prompt_sha256 三者必须完全一致（A/B 题面逐字相同）")

    mc = manifest.get("model_config")
    if "model_config" in manifest:
        if not isinstance(mc, dict):
            errors.append("model_config 必须是对象 {provider, model, reasoning_effort}（可选 difference_note）")
        else:
            for mk in ("provider", "model", "reasoning_effort"):
                if not _is_nonempty_str(mc.get(mk)):
                    errors.append(f"model_config.{mk} 必须是非空字符串（A/B 模型与推理档位须尽量一致并记录）")
            if "difference_note" in mc and not isinstance(mc["difference_note"], str):
                errors.append("model_config.difference_note 若填写必须是字符串（说明 A/B 模型/上下文/工具面差异）")

    bl = manifest.get("budget_limits")
    if "budget_limits" in manifest:
        if not isinstance(bl, dict):
            errors.append("budget_limits 必须是对象 {max_steps, max_minutes}")
        else:
            for bk in ("max_steps", "max_minutes"):
                bv = bl.get(bk)
                if not _is_num(bv) or bv <= 0:
                    errors.append(f"budget_limits.{bk} 必须是 >0 的有限数值（A/B 等预算上限）")

    for mk, mn in (("manifest_path", True), ("manifest_sha256", False)):
        if mk in manifest and manifest[mk] is not None:
            ok = _is_nonempty_str(manifest[mk]) if mn else _is_hex64(manifest[mk])
            if not ok:
                errors.append(f"{mk} 格式非法（manifest_path 为非空路径字符串，manifest_sha256 为 64 位 hex）")

    sides = manifest.get("sides")
    if "sides" in manifest and not isinstance(sides, dict):
        errors.append("sides 必须是含 A、B 两个键的对象")
    elif isinstance(sides, dict):
        for side in _SIDES:
            srec = sides.get(side)
            slabel = f"sides.{side}"
            if not isinstance(srec, dict):
                errors.append(f"{slabel} 必须是对象")
                continue
            wt = srec.get("owner_worktree")
            od = srec.get("owner_dir")
            if not (_is_nonempty_str(wt) or _is_nonempty_str(od)):
                errors.append(f"{slabel} 必须提供非空 owner_worktree 或目录标识 owner_dir（A/B 独立目录）")
            if ("owner_worktree" in srec and wt is not None and not isinstance(wt, str)) or ("owner_dir" in srec and od is not None and not isinstance(od, str)):
                errors.append(f"{slabel}.owner_worktree / owner_dir 必须是字符串")
            fp_val = srec.get("first_pass")
            if "first_pass" not in srec or fp_val is None:
                errors.append(f"{slabel}.first_pass 为必填对象（首稿未交/失败也要填 status 与布尔读数）")
            else:
                _validate_pass_record(fp_val, f"{slabel}.first_pass", True, errors, warnings)
            if "final" in srec and srec["final"] is not None:
                _validate_pass_record(srec["final"], f"{slabel}.final", False, errors, warnings)
            _validate_c_review(srec.get("c_review"), f"{slabel}.c_review", errors)
            _validate_pin_match(srec.get("pin_match"), f"{slabel}.pin_match", errors)
            _validate_attribution(srec.get("attribution"), f"{slabel}.attribution", errors)
        aw = sides.get("A") if isinstance(sides.get("A"), dict) else {}
        bw = sides.get("B") if isinstance(sides.get("B"), dict) else {}
        adir = (aw.get("owner_worktree") or aw.get("owner_dir"))
        bdir = (bw.get("owner_worktree") or bw.get("owner_dir"))
        if _is_nonempty_str(adir) and _is_nonempty_str(bdir) and str(adir).strip() == str(bdir).strip():
            errors.append(f"A 与 B 工作目录标识相同（{adir}）：违反 A/B 独立工作目录物理隔离")

    # 硬判据通过纯函数谓词分派，保证变异替换谓词时错误列表同步变化
    if not _passes_owner_separation(manifest):
        errors.extend(_owner_separation_messages(manifest))
    if not _passes_independence_flags(manifest):
        errors.extend(_independence_messages(manifest))

    reviewers = manifest.get("reviewers")
    if isinstance(reviewers, dict):
        rvals = {k: reviewers.get(k) for k in REQUIRED_REVIEWER_KEYS if _is_nonempty_str(reviewers.get(k))}
        if len(rvals) == len(REQUIRED_REVIEWER_KEYS):
            c_id = rvals["c_electrical_id"]
            d_id = rvals["d_visual_id"]
            for k1 in REQUIRED_REVIEWER_KEYS:
                for k2 in REQUIRED_REVIEWER_KEYS:
                    if k1 >= k2:
                        continue
                    if k1 in ("c_electrical_id", "d_visual_id") and k2 in ("c_electrical_id", "d_visual_id"):
                        continue
                    if rvals[k1] == rvals[k2]:
                        errors.append(f"审查角色兼任违规：{k1} 与 {k2} 使用了同一子代理 {rvals[k1]!r}；除 C/D 允许兼任外各审查角色必须独立（03-A 与 03-B 也不得同人以防跨侧信息串扰）")
            if c_id == d_id:
                note = f"C 与 D 由同一审查子代理兼任（{c_id}）：已在报告 reviewer_overlap_notes 与 warnings 声明，默认建议 C/D 各自独立"
                overlap_notes.append(note)
                warnings.append(note)

    return {
        "ok": not errors,
        "problem_id": manifest.get("problem_id") if _is_nonempty_str(manifest.get("problem_id")) else None,
        "errors": errors,
        "warnings": warnings,
        "reviewer_overlap_notes": overlap_notes,
        "first_pass_independent_complete": {
            "A": _is_first_pass_independent_complete(_first_pass(manifest, "A")),
            "B": _is_first_pass_independent_complete(_first_pass(manifest, "B")),
        },
    }


def _batch_items(batch: Any) -> list | None:
    if isinstance(batch, list):
        return batch
    if isinstance(batch, dict) and isinstance(batch.get("items"), list):
        return batch["items"]
    return None


def validate_batch(batch: Any) -> dict:
    """批次防污染校验：单题全过 + 同源不跨集 + 不混 experiment_kind + 不重复 problem_id。"""
    errors: list[str] = []
    warnings: list[str] = []
    overlap_notes: list[str] = []
    items = _batch_items(batch)
    if items is None:
        return {"ok": False, "errors": ["batch 必须是 manifest 数组，或含 items 数组的对象"], "warnings": [], "reviewer_overlap_notes": [], "count": 0}
    if len(items) == 0:
        return {"ok": False, "errors": ["批次题数为 0，拒绝空分母统计（分母恒等于全部派题数且必须 >0）"], "warnings": [], "reviewer_overlap_notes": [], "count": 0}

    seen_pid: dict[str, int] = {}
    exp_kinds: set[str] = set()
    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            errors.append(f"items[{idx}] 不是 JSON 对象")
            continue
        r = validate_manifest(it)
        pid = it.get("problem_id") if _is_nonempty_str(it.get("problem_id")) else f"items[{idx}]"
        for e in r["errors"]:
            errors.append(f"[{idx}] problem_id={pid}: {e}")
        for w in r["warnings"]:
            warnings.append(f"[{idx}] problem_id={pid}: {w}")
        overlap_notes.extend(f"problem_id={pid}: {n}" for n in r["reviewer_overlap_notes"])
        if _is_nonempty_str(it.get("problem_id")):
            key = it["problem_id"].strip()
            seen_pid[key] = seen_pid.get(key, 0) + 1
        if isinstance(it.get("experiment_kind"), str):
            exp_kinds.add(it["experiment_kind"])

    for pid, cnt in sorted(seen_pid.items()):
        if cnt > 1:
            errors.append(f"同一批次重复出现 problem_id={pid!r}（{cnt} 次）：同轮重复登记硬拒，防重复计数或拿修订件顶替首稿")

    if len(exp_kinds) > 1:
        errors.append(            f"分母混杂：同批次混入多种 experiment_kind（{sorted(exp_kinds)}）；"            "same_netlist_replay（同网表复测）必须单独编号、单独预算、单独分母，不得与 e2e_prompt 端到端双绘混算（总纲 §3.5）"
        )

    errors.extend(_find_cross_split_lineage_leaks(items))
    return {
        "ok": not errors,
        "count": len(items),
        "errors": errors,
        "warnings": warnings,
        "reviewer_overlap_notes": overlap_notes,
        "experiment_kind": next(iter(exp_kinds)) if len(exp_kinds) == 1 else None,
    }


# ---------------------------------------------------------------------------
# 指标计算（纯函数，分开 A/B 再并列对照；不合成单一总分）
# ---------------------------------------------------------------------------

def _rate(num: int, den: int) -> dict:
    if den <= 0:
        raise AssertionError(f"分母必须 >0，实际 {den}")
    if num < 0 or num > den:
        raise AssertionError(f"分子 {num} 越界（分母 {den}）")
    pct_val = round(100.0 * num / den, 4)
    pct_str = (f"{pct_val:.4f}".rstrip("0").rstrip(".") or "0") + "%"
    return {
        "numerator": num,
        "denominator": den,
        "fraction": f"{num}/{den}",
        "percent": pct_str,
    }


def _compute_side_metrics(den_items: list, side: str, assigned: int, warnings: list[str]) -> dict:
    fps = [_first_pass(it, side) for it in den_items]
    fins = [_final_pass(it, side) for it in den_items]

    fp_complete_n = sum(1 for it in den_items if _is_first_pass_independent_complete(_first_pass(it, side)))
    fp_gate_n = sum(        1 for it in den_items        if _is_first_pass_independent_complete(_first_pass(it, side)) and _first_pass(it, side).get("three_gates_passed_bool") is True
    )
    fin_complete_n = sum(1 for fin in fins if _is_final_complete(fin))
    fin_gate_n = sum(1 for fin in fins if _is_final_three_gate(fin))

    inter_vals: list[int] = []
    for it, fp, fin in zip(den_items, fps, fins):
        cand = None
        if isinstance(fin, dict) and _is_int(fin.get("manual_design_or_drawing_interventions_int")) and fin.get("manual_design_or_drawing_interventions_int") >= 0:
            cand = fp.get("manual_design_or_drawing_interventions_int", 0)
            if not (_is_int(cand) and cand >= 0):
                cand = 0
            cand = cand + fin["manual_design_or_drawing_interventions_int"]
        elif _is_int(fp.get("manual_design_or_drawing_interventions_int")) and fp.get("manual_design_or_drawing_interventions_int") >= 0:
            cand = fp["manual_design_or_drawing_interventions_int"]
        if cand is not None:
            inter_vals.append(cand)
    inter_reported = len(inter_vals)
    inter_missing = assigned - inter_reported
    avg_inter = round(sum(inter_vals) / inter_reported, 4) if inter_reported else None

    tool_dep_pids = []
    for it, fp, fin in zip(den_items, fps, fins):
        changed = fp.get("tool_code_changed_during_run_bool") is True or (isinstance(fin, dict) and fin.get("tool_code_changed_during_run_bool") is True)
        if changed:
            tool_dep_pids.append(it.get("problem_id"))

    wall_vals: list[float] = []
    for it, fp in zip(den_items, fps):
        srec = _side_rec(it, side)
        w = srec.get("wall_minutes", fp.get("wall_minutes"))
        if _is_num(w) and w >= 0:
            wall_vals.append(float(w))
    wall_reported = len(wall_vals)
    wall_missing = assigned - wall_reported
    avg_wall = round(sum(wall_vals) / wall_reported, 4) if wall_reported else None

    status_counts: dict[str, int] = {s: 0 for s in ALLOWED_STATUSES}
    for it, fp in zip(den_items, fps):
        st = fp.get("status")
        key = st if isinstance(st, str) else "unverified"
        status_counts[key] = status_counts.get(key, 0) + 1
    if sum(status_counts.values()) != assigned:
        raise AssertionError(f"status_counts 加总 {sum(status_counts.values())} != assigned_count {assigned}")

    c_reviews = []
    for it in den_items:
        cr = _norm_c_review(_side_rec(it, side).get("c_review"))
        if cr is not None:
            c_reviews.append(cr)
    c_reviewed_n = len(c_reviews)
    not_reviewed_n = assigned - c_reviewed_n
    if c_reviewed_n == 0:
        req_cov = None
    else:
        totals = {k: sum(c[k] for c in c_reviews) for k in ("satisfied", "equivalent", "missing", "wrong")}
        item_total = sum(totals.values())
        req_cov = {
            **totals,
            "total_items": item_total,
            "reviewed_problem_count": c_reviewed_n,
            "not_reviewed_count": not_reviewed_n,
            "rates": {k: _rate(totals[k], item_total) for k in ("satisfied", "equivalent", "missing", "wrong")},
        }
        if not_reviewed_n > 0:
            warnings.append(f"sides.{side} 的 requirement_coverage 只汇总 {c_reviewed_n} 道已 C 审题，另有 {not_reviewed_n} 题未审（未计入四桶分母）")

    pin_reads = []
    for it in den_items:
        pm = _norm_pin_match(_side_rec(it, side).get("pin_match"))
        if pm is not None:
            pin_reads.append(pm)
    pin_reviewed_n = len(pin_reads)
    pin_not_reviewed_n = assigned - pin_reviewed_n
    if pin_reviewed_n == 0:
        pin_out = None
    else:
        pm_sum = sum(p["matched"] for p in pin_reads)
        pt_sum = sum(p["total"] for p in pin_reads)
        src_counts: dict[str, int] = {}
        for p in pin_reads:
            src_counts[p["source"]] = src_counts.get(p["source"], 0) + 1
        pin_out = {
            "matched": pm_sum,
            "total": pt_sum,
            "exact_match_rate": _rate(pm_sum, pt_sum),
            "reviewed_problem_count": pin_reviewed_n,
            "not_reviewed_count": pin_not_reviewed_n,
            "source_counts": src_counts,
        }

    bucket_counts = {b: 0 for b in ATTRIBUTION_BUCKETS}
    attr_recorded = 0
    for it in den_items:
        attr = _side_rec(it, side).get("attribution")
        if isinstance(attr, dict):
            b = _bucket_of(attr.get("primary_bucket", attr.get("primaryBucket")))
            if b in bucket_counts:
                bucket_counts[b] += 1
                attr_recorded += 1

    return {
        "assigned_count": assigned,
        "first_pass_complete": _rate(fp_complete_n, assigned),
        "first_pass_complete_rate": _rate(fp_complete_n, assigned),
        "first_pass_three_gate": _rate(fp_gate_n, assigned),
        "first_pass_three_gate_rate": _rate(fp_gate_n, assigned),
        "final_complete": _rate(fin_complete_n, assigned),
        "final_complete_rate": _rate(fin_complete_n, assigned),
        "final_three_gate": _rate(fin_gate_n, assigned),
        "final_three_gate_rate": _rate(fin_gate_n, assigned),
        "avg_intervention_count": avg_inter,
        "intervention_reported_count": inter_reported,
        "intervention_missing_count": inter_missing,
        "tool_change_dependency_count": len(tool_dep_pids),
        "tool_change_dependency_problem_ids": tool_dep_pids,
        "avg_wall_minutes": avg_wall,
        "wall_minutes_reported_count": wall_reported,
        "wall_minutes_missing_count": wall_missing,
        "status_counts": status_counts,
        "requirement_coverage": req_cov,
        "not_reviewed_count": not_reviewed_n,
        "c_reviewed_count": c_reviewed_n,
        "pin_match": pin_out,
        "pin_not_reviewed_count": pin_not_reviewed_n,
        "attribution_bucket_counts": bucket_counts,
        "attribution_recorded_count": attr_recorded,
    }


def compute_metrics(batch: Any) -> dict:
    """计算 A/B 两侧指标与并列对照表。批次未过 validate_batch 时抛 ValueError（污染批次不出报告）。"""
    vb = validate_batch(batch)
    if not vb["ok"]:
        raise ValueError("批次未通过防污染校验，拒绝计算指标：\n" + "\n".join(vb["errors"]))
    raw_items = _batch_items(batch) or []
    den_items = list(_denominator_items(raw_items))
    assigned = len(den_items)
    if assigned == 0:
        raise AssertionError("内部断言失败：assigned_count 分母为 0")

    extra_warnings: list[str] = []
    side_a = _compute_side_metrics(den_items, "A", assigned, extra_warnings)
    side_b = _compute_side_metrics(den_items, "B", assigned, extra_warnings)

    split_counts = {s: 0 for s in SPLITS}
    for it in den_items:
        sp = it.get("split") if isinstance(it, dict) else None
        if isinstance(sp, str):
            split_counts[sp] = split_counts.get(sp, 0) + 1

    comparison: dict[str, Any] = {
        "note": "A/B 逐项并列对照，不合成单一总分掩盖短板（总纲 §3.6 指标 7）",
    }
    for key in ("first_pass_complete", "first_pass_three_gate", "final_complete", "final_three_gate"):
        ra, rb = side_a[key], side_b[key]
        comparison[key] = {
            "A": {"fraction": ra["fraction"], "percent": ra["percent"]},
            "B": {"fraction": rb["fraction"], "percent": rb["percent"]},
            "delta_A_minus_B_percent_points": round(ra["numerator"] * 100.0 / assigned - rb["numerator"] * 100.0 / assigned, 4),
        }
    for key in ("avg_intervention_count", "tool_change_dependency_count", "avg_wall_minutes"):
        va, vb_v = side_a[key], side_b[key]
        delta = round(va - vb_v, 4) if (_is_num(va) and _is_num(vb_v)) else None
        comparison[key] = {"A": va, "B": vb_v, "delta_A_minus_B": delta}
    comparison["requirement_coverage"] = {"A": side_a["requirement_coverage"], "B": side_b["requirement_coverage"], "note": "仅已 C 审题参与四桶汇总；需结合逐条 C 证据看满足/等价/漏/错"}
    comparison["pin_match"] = {"A": side_a["pin_match"], "B": side_b["pin_match"]}

    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_kind": vb.get("experiment_kind"),
        "assigned_count": assigned,
        "split_counts": split_counts,
        "sides": {"A": side_a, "B": side_b},
        "comparison": comparison,
        "reviewer_overlap_notes": vb["reviewer_overlap_notes"],
        "warnings": list(vb["warnings"]) + extra_warnings,
        "caveats": [
            "分母恒等于全部派题数 assigned_count（含 failed/refused/timeout/unverified/pending；pending/unverified 不计完成分子）。",
            "首次独立完整成图与首稿三关率排除人工干预、临题改工具、未先封存及缺封存证据的首稿；终稿率反映迭代后结果。",
            "requirement_coverage 与 pin_match 只汇总已提供 C 审/Protel2 读数的题；完全未审时显式为 null 并报告 not_reviewed_count，绝不编数。",
            "三关通过以真实写入→宿主保存→关闭并从磁盘重新加载→重载 Protel2 逐脚对拍 + 原生 PNG 独立视觉为前提；未闭环只能记未验收。",
        ],
    }



# ---------------------------------------------------------------------------
# 自测与纯内存变异自证（除只读打开模板/schema 外全部纯内存，绝不写删任何文件）
# ---------------------------------------------------------------------------

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pass_record(status: str = "submitted", complete: bool = True, gate: bool = True,
                 sealed_before: bool = True, tool_changed: bool = False,
                 interventions: int = 0, with_seal: bool = True) -> dict:
    return {
        "status": status,
        "complete_drawing_bool": complete,
        "three_gates_passed_bool": gate,
        "sealed_before_review_bool": sealed_before,
        "tool_code_changed_during_run_bool": tool_changed,
        "manual_design_or_drawing_interventions_int": interventions,
        "sealed_at_utc": "2026-12-26T10:00:00Z" if with_seal else None,
        "artifact_sha256_manifest": {
            "design-intent.json": _sha("intent-" + status),
            "netlist.txt": _sha("net-" + status),
        } if with_seal else {},
        "wall_minutes": 25,
        "steps_used": 40,
    }


def _base_manifest(pid: str = "DEV-EX-01", split: str = "dev", exp_kind: str = "e2e_prompt", pkind: str = "open_nl") -> dict:
    h = _sha("共同题面文本:" + pid)
    return {
        "schema_version": SCHEMA_VERSION,
        "problem_id": pid,
        "source_project_id": "SRC-ROOT-" + pid,
        "derived_from_source_id": None,
        "split": split,
        "ever_used_for_tuning": False,
        "experiment_kind": exp_kind,
        "problem_kind": pkind,
        "hidden_source_netlist_given_to_both": hsrc_default(pkind),
        "prompt_sha256": h,
        "a_prompt_sha256": h,
        "b_prompt_sha256": h,
        "model_config": {"provider": "deepseek", "model": "example-model", "reasoning_effort": "high", "difference_note": "A/B 同模型同推理档位"},
        "budget_limits": {"max_steps": 80, "max_minutes": 90},
        "sides": {
            "A": {
                "owner_drawing_subagent_id": f"agent-a-{pid}",
                "owner_worktree": f"E:/eval_root/{pid}/a",
                "used_easyedatool": False,
                "saw_b_artifacts": False,
                "first_pass": _pass_record(),
                "final": _pass_record(status="accepted"),
            },
            "B": {
                "owner_drawing_subagent_id": f"agent-b-{pid}",
                "owner_worktree": f"E:/eval_root/{pid}/b",
                "used_boardwise_drawing_for_B": False,
                "saw_a_artifacts": False,
                "first_pass": _pass_record(),
                "final": _pass_record(status="accepted"),
            },
        },
        "reviewers": {
            "critic03_a_id": f"critic03-a-{pid}",
            "critic03_b_id": f"critic03-b-{pid}",
            "c_electrical_id": f"critic-c-{pid}",
            "d_visual_id": f"critic-d-{pid}",
        },
    }


def hsrc_default(pkind: str) -> bool:
    return False


def _expect_ok(m: Any) -> dict:
    r = validate_manifest(m)
    if not r["ok"]:
        raise AssertionError(f"预期校验通过但失败：{r['errors']}")
    return r


def _expect_err(m: Any, keyword: str) -> dict:
    r = validate_manifest(m)
    if r["ok"] or not r["errors"]:
        raise AssertionError(f"预期校验拒绝（关键词 {keyword}），实际却通过 ok=True")
    if keyword and not any(keyword in e for e in r["errors"]):
        raise AssertionError(f"错误列表缺少关键词 {keyword!r}：实际 errors={r['errors']}")
    return r


def _expect_batch_ok(b: Any) -> dict:
    r = validate_batch(b)
    if not r["ok"]:
        raise AssertionError(f"预期批次校验通过但失败：{r['errors']}")
    return r


def _expect_batch_err(b: Any, keyword: str) -> dict:
    r = validate_batch(b)
    if r["ok"] or not r["errors"]:
        raise AssertionError(f"预期批次拒绝（关键词 {keyword}），实际却通过 ok=True")
    if keyword and not any(keyword in e for e in r["errors"]):
        raise AssertionError(f"批次错误缺少关键词 {keyword!r}：实际 errors={r['errors']}")
    return r


def _g05_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _read_json_ro(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _build_cases() -> list[tuple[str, Any]]:
    cases: list[tuple[str, Any]] = []

    def add(name: str, fn: Any) -> None:
        cases.append((name, fn))

    def c_valid_open_nl():
        r = _expect_ok(_base_manifest())
        assert r["warnings"] == [] and r["reviewer_overlap_notes"] == []
        assert r["first_pass_independent_complete"] == {"A": True, "B": True}
        m = compute_metrics([_base_manifest()])
        assert m["assigned_count"] == 1 and m["experiment_kind"] == "e2e_prompt"
        assert m["sides"]["A"]["first_pass_complete"]["fraction"] == "1/1"
        assert m["sides"]["B"]["first_pass_three_gate"]["percent"] == "100%"
    add("01_合法开放自然语言双绘", c_valid_open_nl)

    def c_valid_repro_blind():
        m = _base_manifest("REPRO-01", split="blind", pkind="schematic_repro")
        m["hidden_source_netlist_given_to_both"] = True
        m["source_disclosure_note"] = "题面附参考原理图复现（已向双方披露）"
        r = _expect_ok(m)
        assert r["warnings"] == []
        vb = _expect_batch_ok([m])
        assert vb["count"] == 1
    add("02_合法原理图复现盲测双绘且附源已披露", c_valid_repro_blind)

    def c_cd_overlap_declared():
        m = _base_manifest()
        m["reviewers"]["d_visual_id"] = m["reviewers"]["c_electrical_id"]
        r = _expect_ok(m)
        assert len(r["reviewer_overlap_notes"]) == 1
        assert any("C 与 D" in w for w in r["warnings"])
        cm = compute_metrics([m])
        assert len(cm["reviewer_overlap_notes"]) == 1
    add("03_C与D兼任允许但自动在报告声明", c_cd_overlap_declared)

    def c_template_manifest():
        t = _read_json_ro(_g05_root() / "templates" / "manifest.template.json")
        assert isinstance(t, dict)
        _expect_ok(t)
        compute_metrics([t])
    add("04_模板manifest文件只读json_load且validate通过", c_template_manifest)

    def c_template_batch():
        t = _read_json_ro(_g05_root() / "templates" / "batch.template.json")
        items = _batch_items(t)
        assert isinstance(items, list) and len(items) >= 1
        _expect_batch_ok(t)
        m = compute_metrics(t)
        assert m["assigned_count"] == len(items)
    add("05_模板batch文件只读json_load且validate-batch通过", c_template_batch)

    def c_schemas_consistent():
        root = _g05_root() / "schemas"
        ms = _read_json_ro(root / "manifest.schema.json")
        bs = _read_json_ro(root / "batch.schema.json")
        assert list(ms["required"]) == list(REQUIRED_MANIFEST_KEYS)
        assert isinstance(bs, dict) and "oneOf" in bs
        for sub in bs["oneOf"]:
            ref = sub.get("items", {}).get("$ref") or ""
            if ref:
                assert (root / ref).is_file()
    add("06_JSON_Schema文件合法且required与脚本常量一致", c_schemas_consistent)

    def c_batch_shapes():
        items = [_base_manifest("B-1"), _base_manifest("B-2")]
        r1 = _expect_batch_ok(items)
        r2 = _expect_batch_ok({"batch_id": "demo", "items": copy.deepcopy(items)})
        assert r1["count"] == r2["count"] == 2
        assert compute_metrics(items) == compute_metrics({"items": items})
    add("07_batch支持顶层数组与items对象两种形态", c_batch_shapes)

    def c_owner_array():
        m = _base_manifest()
        m["sides"]["A"]["owner_drawing_subagent_id"] = ["a1", "a2"]
        _expect_err(m, "严禁数组/多人")
    add("08_两人共画一张_数组owner报错", c_owner_array)

    def c_owner_multi_string():
        m = _base_manifest()
        m["sides"]["B"]["owner_drawing_subagent_id"] = "agent-b1,agent-b2"
        _expect_err(m, "一图一子代理")
    add("09_两人共画一张_逗号拼接多人串报错", c_owner_multi_string)

    def c_ab_same_owner():
        m = _base_manifest()
        m["sides"]["B"]["owner_drawing_subagent_id"] = m["sides"]["A"]["owner_drawing_subagent_id"]
        _expect_err(m, "owner_drawing_subagent_id 相同")
    add("10_A与B责任子代理同人报错", c_ab_same_owner)

    def c_ab_same_dir():
        m = _base_manifest()
        m["sides"]["B"]["owner_worktree"] = m["sides"]["A"]["owner_worktree"]
        _expect_err(m, "工作目录标识相同")
    add("11_A与B工作目录相同报错", c_ab_same_dir)

    def c_critic_is_owner():
        m = _base_manifest()
        m["reviewers"]["c_electrical_id"] = m["sides"]["A"]["owner_drawing_subagent_id"]
        _expect_err(m, "审查者代画/自签")
        m2 = _base_manifest()
        m2["reviewers"]["d_visual_id"] = m2["sides"]["B"]["owner_drawing_subagent_id"]
        _expect_err(m2, "审查者代画/自签")
        m3 = _base_manifest()
        m3["reviewers"]["critic03_b_id"] = m3["sides"]["B"]["owner_drawing_subagent_id"]
        _expect_err(m3, "审查者代画/自签")
    add("12_审查者代画或自签_C_D_03等于绘图owner报错", c_critic_is_owner)

    def c_non_cd_overlap():
        m = _base_manifest()
        m["reviewers"]["critic03_a_id"] = m["reviewers"]["c_electrical_id"]
        _expect_err(m, "审查角色兼任违规")
        m2 = _base_manifest()
        m2["reviewers"]["critic03_b_id"] = m2["reviewers"]["critic03_a_id"]
        _expect_err(m2, "审查角色兼任违规")
    add("13_非CD审查角色兼任报错", c_non_cd_overlap)

    def c_a_easyedatool():
        m = _base_manifest()
        m["sides"]["A"]["used_easyedatool"] = True
        _expect_err(m, "used_easyedatool")
    add("14_A使用easyedatool报错", c_a_easyedatool)

    def c_a_saw_b():
        m = _base_manifest()
        m["sides"]["A"]["saw_b_artifacts"] = True
        _expect_err(m, "saw_b_artifacts")
    add("15_A看B产物_参考输出喂A报错", c_a_saw_b)

    def c_b_boardwise():
        m = _base_manifest()
        m["sides"]["B"]["used_boardwise_drawing_for_B"] = True
        _expect_err(m, "used_boardwise_drawing_for_B")
    add("16_B调用boardwise代画报错", c_b_boardwise)

    def c_b_saw_a():
        m = _base_manifest()
        m["sides"]["B"]["saw_a_artifacts"] = True
        _expect_err(m, "saw_a_artifacts")
    add("17_B拿A网表或看A产物报错", c_b_saw_a)

    def c_missing_indep_flag():
        m = _base_manifest()
        del m["sides"]["A"]["used_easyedatool"]
        _expect_err(m, "used_easyedatool")
    add("18_独立标志缺失或非布尔不得默认绕过", c_missing_indep_flag)

    def c_prompt_ab_diff():
        m = _base_manifest()
        m["b_prompt_sha256"] = _sha("另一份题面")
        _expect_err(m, "题面哈希不一致")
    add("19_A与B题面哈希不同报错", c_prompt_ab_diff)

    def c_prompt_main_diff():
        m = _base_manifest()
        m["a_prompt_sha256"] = _sha("单方改题")
        _expect_err(m, "题面哈希不一致")
    add("20_单侧题面与总prompt_sha256不一致报错", c_prompt_main_diff)

    def c_bad_hex():
        m = _base_manifest()
        m["prompt_sha256"] = "not-a-sha"
        _expect_err(m, "64 位")
    add("21_prompt_sha256非64位hex报错", c_bad_hex)

    def c_open_nl_hidden_source():
        m = _base_manifest(pkind="open_nl")
        m["hidden_source_netlist_given_to_both"] = True
        _expect_err(m, "hidden_source_netlist_given_to_both")
    add("22_open_nl附隐藏源网表未按复现题披露报错", c_open_nl_hidden_source)

    def c_budget_and_model():
        m = _base_manifest()
        m["budget_limits"]["max_minutes"] = 0
        _expect_err(m, "budget_limits.max_minutes")
        m2 = _base_manifest()
        m2["model_config"].pop("reasoning_effort")
        _expect_err(m2, "model_config.reasoning_effort")
    add("23_预算非正数或模型配置缺字段报错", c_budget_and_model)

    def c_cross_split_dev_blind():
        a = _base_manifest("CS-1", split="dev")
        b = _base_manifest("CS-2", split="blind")
        a["source_project_id"] = b["source_project_id"] = "ROOT-SAME"
        _expect_batch_err([a, b], "同源跨集泄漏")
    add("24_同源同ID跨dev与blind硬报错", c_cross_split_dev_blind)

    def c_cross_split_derived():
        a = _base_manifest("DV-1", split="dev")
        b = _base_manifest("DV-2", split="blind")
        b["source_project_id"] = "RENAMED-VARIANT-999"
        b["derived_from_source_id"] = a["source_project_id"]
        b["ever_used_for_tuning"] = False
        _expect_batch_err([a, b], "同源跨集泄漏")
    add("25_同源改名衍生题靠derived_from跨集泄漏报错", c_cross_split_derived)

    def c_blind_tuning():
        m = _base_manifest("BT-1", split="blind")
        m["ever_used_for_tuning"] = True
        _expect_err(m, "ever_used_for_tuning")
        _expect_batch_err([m], "ever_used_for_tuning")
    add("26_blind但ever_used_for_tuning为true报错", c_blind_tuning)

    def c_mixed_exp_kind():
        a = _base_manifest("EK-1", exp_kind="e2e_prompt")
        b = _base_manifest("EK-2", exp_kind="same_netlist_replay")
        _expect_batch_err([a, b], "experiment_kind")
        try:
            compute_metrics([a, b])
        except ValueError:
            return
        raise AssertionError("混入 same_netlist_replay 时 compute_metrics 未抛 ValueError")
    add("27_混入same_netlist_replay报错要求分开统计且拒算指标", c_mixed_exp_kind)

    def c_duplicate_pid():
        a = _base_manifest("DUP-1")
        b = copy.deepcopy(a)
        b["sides"]["B"]["owner_worktree"] = "E:/eval_root/other/b"
        _expect_batch_err([a, b], "重复出现 problem_id")
    add("28_同一problem_id同轮重复登记报错", c_duplicate_pid)

    def c_empty_batch():
        _expect_batch_err([], "题数为 0")
        _expect_batch_err({"items": []}, "题数为 0")
        try:
            compute_metrics([])
        except ValueError:
            return
        raise AssertionError("空批次 compute_metrics 未拒绝")
    add("29_空批次零分母拒绝统计", c_empty_batch)

    def c_manual_intervention():
        m = _base_manifest()
        m["sides"]["A"]["first_pass"] = _pass_record(interventions=3)
        m["sides"]["A"]["final"] = _pass_record(status="accepted", complete=True, gate=True, interventions=0)
        m["sides"]["A"]["final"]["manual_design_or_drawing_interventions_int"] = 0
        r = _expect_ok(m)
        assert any("人工干预" in w for w in r["warnings"])
        assert r["first_pass_independent_complete"]["A"] is False
        cm = compute_metrics([m])
        sa = cm["sides"]["A"]
        assert sa["first_pass_complete"]["fraction"] == "0/1"
        assert sa["first_pass_three_gate"]["fraction"] == "0/1"
        assert sa["final_complete"]["fraction"] == "1/1"
        assert sa["final_three_gate"]["fraction"] == "1/1"
        assert sa["avg_intervention_count"] == 3
        assert sa["intervention_reported_count"] == 1 and sa["intervention_missing_count"] == 0
    add("30_人工干预大于0首次独立不计但终稿计且警告", c_manual_intervention)

    def c_tool_change():
        m = _base_manifest()
        m["sides"]["A"]["first_pass"] = _pass_record(tool_changed=True)
        m["sides"]["A"]["final"] = _pass_record(status="accepted", tool_changed=True)
        r = _expect_ok(m)
        assert r["first_pass_independent_complete"]["A"] is False
        sa = compute_metrics([m])["sides"]["A"]
        assert sa["first_pass_complete"]["fraction"] == "0/1"
        assert sa["final_complete"]["fraction"] == "1/1"
        assert sa["tool_change_dependency_count"] == 1
    add("31_临题改工具首次独立不计但终稿计且记工具依赖", c_tool_change)

    def c_unsealed_and_seal_missing():
        m1 = _base_manifest("U-1")
        m1["sides"]["A"]["first_pass"] = _pass_record(sealed_before=False)
        r1 = _expect_ok(m1)
        assert r1["first_pass_independent_complete"]["A"] is False and r1["warnings"]
        m2 = _base_manifest("U-2")
        m2["sides"]["A"]["first_pass"].pop("sealed_at_utc")
        r2 = _expect_ok(m2)
        assert r2["first_pass_independent_complete"]["A"] is False
        assert any("sealed_at_utc" in w for w in r2["warnings"])
        m3 = _base_manifest("U-3")
        m3["sides"]["A"]["first_pass"]["artifact_sha256_manifest"] = {}
        r3 = _expect_ok(m3)
        assert r3["first_pass_independent_complete"]["A"] is False
        cm = compute_metrics([m1, m2, m3])
        assert cm["sides"]["A"]["first_pass_complete"]["fraction"] == "0/3"
        assert cm["sides"]["A"]["final_complete"]["fraction"] == "3/3"
    add("32_未先封存或缺sealed_at_utc或空SHA清单可过语法但首稿判false并警告", c_unsealed_and_seal_missing)

    def c_denominator_failures():
        statuses = ["failed", "refused", "timeout", "unverified", "pending"]
        items = []
        for i, st in enumerate(statuses):
            m = _base_manifest(f"FAIL-{i}")
            m["sides"]["A"]["first_pass"] = _pass_record(status=st, complete=False, gate=False)
            m["sides"]["A"]["final"] = None
            m["sides"]["B"]["first_pass"] = _pass_record(status=st, complete=False, gate=False)
            items.append(m)
        good = _base_manifest("FAIL-GOOD")
        items.append(good)
        # 额外验证 pending/unverified 即使误标 complete=true 也不计完成分子
        p_item = _base_manifest("FAIL-PEND-TRUE")
        p_item["sides"]["A"]["first_pass"] = _pass_record(status="pending", complete=True, gate=True)
        p_item["sides"]["A"]["final"] = None
        items.append(p_item)
        _expect_batch_ok(items)
        cm = compute_metrics(items)
        sa = cm["sides"]["A"]
        assert cm["assigned_count"] == 7 and sa["assigned_count"] == 7
        assert sa["first_pass_complete"]["fraction"] == "1/7"
        assert sa["final_complete"]["fraction"] == "1/7"
        assert sa["status_counts"]["failed"] == 1 and sa["status_counts"]["refused"] == 1
        assert sa["status_counts"]["timeout"] == 1 and sa["status_counts"]["unverified"] == 1
        assert sa["status_counts"]["pending"] == 2
        assert sum(sa["status_counts"].values()) == sa["assigned_count"]
        assert sa["final_complete"]["percent"] != "100%"
    add("33_失败拒答超时未验证pending全留分母且status_counts加总相等", c_denominator_failures)

    def c_missing_final_not_fallback():
        m = _base_manifest()
        del m["sides"]["A"]["final"]
        _expect_ok(m)
        sa = compute_metrics([m])["sides"]["A"]
        assert sa["final_complete"]["fraction"] == "0/1" and sa["first_pass_complete"]["fraction"] == "1/1"
    add("34_final缺省不拿first_pass顶替终稿分子", c_missing_final_not_fallback)

    def c_c_review_null_when_unreviewed():
        items = [_base_manifest("NR-1"), _base_manifest("NR-2")]
        cm = compute_metrics(items)
        for s in ("A", "B"):
            ss = cm["sides"][s]
            assert ss["requirement_coverage"] is None
            assert ss["not_reviewed_count"] == 2 and ss["c_reviewed_count"] == 0
            assert ss["pin_match"] is None and ss["pin_not_reviewed_count"] == 2
    add("35_未审C时需求覆盖率与pin_match显式null且写not_reviewed_count", c_c_review_null_when_unreviewed)

    def c_c_review_partial_sum():
        m1 = _base_manifest("CR-1")
        m1["sides"]["A"]["c_review"] = {"satisfied": 5, "equivalent": 2, "missing": 1, "wrong": 1}
        m1["sides"]["A"]["pin_match"] = {"matched": 38, "total": 40, "source": "Protel2"}
        m2 = _base_manifest("CR-2")
        m2["sides"]["A"]["c_review"] = {"satisfied": 3, "equivalent": 0, "missing": 2, "wrong": 1}
        m2["sides"]["A"]["pin_match"] = {"pinExactMatch": 20, "pinDeclaredTotal": 20}
        m3 = _base_manifest("CR-3")
        _expect_batch_ok([m1, m2, m3])
        sa = compute_metrics([m1, m2, m3])["sides"]["A"]
        rc = sa["requirement_coverage"]
        assert rc["satisfied"] == 8 and rc["equivalent"] == 2 and rc["missing"] == 3 and rc["wrong"] == 2
        assert rc["total_items"] == 15 and rc["not_reviewed_count"] == 1 and sa["not_reviewed_count"] == 1
        assert rc["rates"]["satisfied"]["fraction"] == "8/15"
        pm = sa["pin_match"]
        assert pm["matched"] == 58 and pm["total"] == 60 and pm["exact_match_rate"]["fraction"] == "58/60"
        assert pm["not_reviewed_count"] == 1
        sb = compute_metrics([m1])["sides"]["B"]
        assert sb["requirement_coverage"] is None
    add("36_C四桶与逐脚读数只汇总已审项且兼容G03字段名", c_c_review_partial_sum)

    def c_bad_c_review_zero():
        m = _base_manifest()
        m["sides"]["A"]["c_review"] = {"satisfied": 0, "equivalent": 0, "missing": 0, "wrong": 0}
        _expect_err(m, "c_review")
    add("37_c_review全零假装已审报错", c_bad_c_review_zero)

    def c_pure_replay_batch_ok():
        a = _base_manifest("RP-1", exp_kind="same_netlist_replay", pkind="schematic_repro")
        b = _base_manifest("RP-2", exp_kind="same_netlist_replay", pkind="schematic_repro")
        _expect_batch_ok([a, b])
        cm = compute_metrics({"items": [a, b]})
        assert cm["experiment_kind"] == "same_netlist_replay" and cm["assigned_count"] == 2
    add("38_纯same_netlist_replay批次单独成批统计通过", c_pure_replay_batch_ok)

    def c_three_gates_detail():
        m = _base_manifest()
        m["sides"]["A"]["first_pass"]["three_gates_detail"] = {"expectedNetlistChecked": True, "skipped": [], "negative_control_all_failed": True}
        _expect_ok(m)
        m2 = _base_manifest()
        m2["sides"]["A"]["first_pass"]["three_gates_detail"] = {"expectedNetlistChecked": False}
        _expect_err(m2, "expectedNetlistChecked")
        m3 = _base_manifest()
        m3["sides"]["A"]["first_pass"]["three_gates_detail"] = {"skipped": ["L12"]}
        _expect_err(m3, "skipped")
        m4 = _base_manifest()
        m4["sides"]["A"]["first_pass"]["three_gates_detail"] = {"negative_control_all_failed": False}
        _expect_err(m4, "negative_control_all_failed")
    add("39_声明三关过但网表未核对或lint跳过或负控恒绿报错", c_three_gates_detail)

    def c_attribution_rules():
        m = _base_manifest()
        m["sides"]["A"]["first_pass"] = _pass_record(status="failed", complete=False, gate=False)
        m["sides"]["A"]["attribution"] = {"primary_bucket": "③用法", "evidence_path": "logs/a.txt"}
        _expect_ok(m)
        cm = compute_metrics([m])
        assert cm["sides"]["A"]["attribution_bucket_counts"]["③用法"] == 1
        m2 = _base_manifest()
        m2["sides"]["A"]["attribution"] = {"primary_bucket": "⑥真缺操作", "evidence_path": "logs/a.txt"}
        _expect_err(m2, "⑥真缺操作")
        m3 = _base_manifest()
        m3["sides"]["A"]["attribution"] = {
            "primary_bucket": "⑦实现故障",
            "excludedAgentBuckets": ["①需求", "②知识", "③用法", "④反馈", "⑤流程"],
            "minimalReproCommand": "boardwise draw ... --minimal",
            "receiptPath": "receipts/min-repro.json",
            "evidencePath": "evidence/min",
        }
        _expect_ok(m3)
        assert compute_metrics([m3])["sides"]["A"]["attribution_bucket_counts"]["⑦实现故障"] == 1
    add("40_七桶归因与⑥⑦工具桶最小复现前置证据校验", c_attribution_rules)

    def c_non_string_owner_and_bool_int():
        m = _base_manifest()
        m["sides"]["A"]["first_pass"]["complete_drawing_bool"] = "true"
        _expect_err(m, "布尔值")
        m2 = _base_manifest()
        m2["sides"]["A"]["first_pass"]["manual_design_or_drawing_interventions_int"] = True
        _expect_err(m2, "非负整数")
    add("41_字符串true与布尔干预计数被严格类型拒绝", c_non_string_owner_and_bool_int)

    def c_wall_and_avg_inter_missing():
        m1 = _base_manifest("WM-1")
        m2 = _base_manifest("WM-2")
        del m2["sides"]["A"]["first_pass"]["manual_design_or_drawing_interventions_int"]
        # 去掉 final 使 m2 也无干预计数来源 -> 缺失数=1
        m2["sides"]["A"]["final"] = None
        _expect_err(m2, "缺少必填字段 manual_design_or_drawing_interventions_int")
        # 直接测纯函数对部分字段的防御性统计（不通过 validate 绕过必填断言）
        raw = [m1, copy.deepcopy(m1)]
        raw[1]["problem_id"] = "WM-3"
        raw[1]["source_project_id"] = "SRC-WM-3"
        raw[1]["sides"]["A"]["owner_drawing_subagent_id"] = "agent-a-WM-3"
        raw[1]["sides"]["A"]["first_pass"].pop("wall_minutes")
        raw[1]["sides"]["A"]["final"].pop("wall_minutes")
        sa = compute_metrics(raw)["sides"]["A"]
        assert sa["avg_wall_minutes"] == 25 and sa["wall_minutes_reported_count"] == 1 and sa["wall_minutes_missing_count"] == 1
    add("42_wall_minutes只统计有字段题且写明缺失数", c_wall_and_avg_inter_missing)

    return cases


# 变异 1 探针：分母必须为全部派题数
def _probe_denominator() -> None:
    items = [_base_manifest("M1-GOOD")]
    for st in ("failed", "refused", "timeout", "pending"):
        m = _base_manifest("M1-" + st)
        m["sides"]["A"]["first_pass"] = _pass_record(status=st, complete=False, gate=False)
        m["sides"]["A"]["final"] = None
        items.append(m)
    res = compute_metrics(items)
    sa = res["sides"]["A"]
    assert res["assigned_count"] == 5, f"分母被缩成 {res['assigned_count']}，预期 5"
    assert sa["first_pass_complete"]["denominator"] == 5
    assert sa["first_pass_complete"]["fraction"] == "1/5"


# 变异 2 探针：人工干预/改工具/未先封存不得计入首次独立成图
def _probe_first_pass_purity() -> None:
    m1 = _base_manifest("M2-A")
    m1["sides"]["A"]["first_pass"] = _pass_record(interventions=2)
    m2 = _base_manifest("M2-B")
    m2["sides"]["A"]["first_pass"] = _pass_record(tool_changed=True)
    m3 = _base_manifest("M2-C")
    m3["sides"]["A"]["first_pass"] = _pass_record(sealed_before=False)
    items = [m1, m2, m3]
    vb = validate_batch(items)
    assert vb["ok"], f"纯洁性下降不应触发语法硬拒（任务书规定语法可过）：{vb['errors']}"
    sa = compute_metrics(items)["sides"]["A"]
    assert sa["first_pass_complete"]["numerator"] == 0, f"首次独立分子被污染：{sa['first_pass_complete']}"
    assert sa["first_pass_complete"]["fraction"] == "0/3"
    assert sa["final_complete"]["numerator"] == 3


# 变异 3 探针：审查者自签/代画与 A/B 同人必须拒绝
def _probe_owner_separation() -> None:
    m1 = _base_manifest("M3-A")
    m1["reviewers"]["c_electrical_id"] = m1["sides"]["A"]["owner_drawing_subagent_id"]
    r1 = validate_manifest(m1)
    assert r1["ok"] is False and any("审查者代画/自签" in e for e in r1["errors"]), f"审查者自签漏拦：{r1}"
    m2 = _base_manifest("M3-B")
    m2["sides"]["B"]["owner_drawing_subagent_id"] = m2["sides"]["A"]["owner_drawing_subagent_id"]
    r2 = validate_manifest(m2)
    assert r2["ok"] is False, "A/B 同一绘图人漏拦"


# 变异 4 探针：同源跨 dev/blind 分集泄漏（盲测题 ever_used_for_tuning=false，单靠血缘查重拦截）
def _probe_cross_split_leak() -> None:
    a = _base_manifest("M4-DEV", split="dev")
    a["source_project_id"] = "ROOT-M4"
    b = _base_manifest("M4-BLIND", split="blind")
    b["source_project_id"] = "ROOT-M4-ANON"
    b["derived_from_source_id"] = "ROOT-M4"
    b["ever_used_for_tuning"] = False
    r = validate_batch([a, b])
    assert r["ok"] is False and any("同源跨集泄漏" in e for e in r["errors"]), f"跨集泄漏漏拦：{r}"


def run_self_tests(verbose: bool = True) -> tuple[int, list[str]]:
    cases = _build_cases()
    failures: list[str] = []
    for name, fn in cases:
        try:
            fn()
            if verbose:
                print(f"  [PASS] {name}")
        except Exception as exc:
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
            if verbose:
                print(f"  [FAIL] {name}: {type(exc).__name__}: {exc}")
    return len(cases), failures


def run_mutation_checks(verbose: bool = True) -> bool:
    """纯内存替换模块内函数引用 -> 断言目标探针变红 -> finally 恢复原引用 -> 复跑确认恢复。"""
    mod = sys.modules[__name__]
    specs = [
        ("M1 剔除失败/拒答/超时/pending缩小分母", "_denominator_items", lambda orig: (lambda items: [m for m in items if isinstance(m, dict) and (_first_pass(m, "A").get("status") not in ("failed", "refused", "timeout", "unverified", "pending"))]), _probe_denominator),
        ("M2 首次独立成图忽略人工干预/改工具/未封存", "_is_first_pass_independent_complete", lambda orig: (lambda fp: isinstance(fp, dict) and fp.get("complete_drawing_bool") is True), _probe_first_pass_purity),
        ("M3 关闭一图一子代理与审查者不自签检查", "_passes_owner_separation", lambda orig: (lambda m: True), _probe_owner_separation),
        ("M4 关闭同源跨集血缘查重", "_find_cross_split_lineage_leaks", lambda orig: (lambda items: []), _probe_cross_split_leak),
    ]
    killed = 0
    details: list[str] = []
    for label, attr, mk_mutant, probe in specs:
        orig = getattr(mod, attr)
        is_killed = False
        note = ""
        try:
            setattr(mod, attr, mk_mutant(orig))
            try:
                probe()
                note = "变异存活：探针断言在变异下仍然通过！"
            except AssertionError as exc:
                is_killed = True
                note = f"按预期变红（AssertionError: {exc}）"
        finally:
            setattr(mod, attr, orig)
        if is_killed:
            killed += 1
        details.append(f"{label}: {note}")
        if verbose:
            print(f"  [MUTATION {"KILLED" if is_killed else "SURVIVED"}] {label} -> {note}")

    restored_ok = True
    for label, _attr, _mk, probe in specs:
        try:
            probe()
        except Exception as exc:
            restored_ok = False
            details.append(f"恢复后复跑失败 {label}: {exc}")

    # 恢复后全量自测再跑一次，确保模块引用彻底复原且无残留污染
    total, fails = run_self_tests(verbose=False)
    all_green_after = (not fails) and total >= 22
    if killed == len(specs) and restored_ok and all_green_after:
        print("MUTATION CHECK PASS 4/4 (restored)")
        return True
    print("MUTATION CHECK FAIL：" + " | ".join(details) + f" | restored_ok={restored_ok} all_green_after={all_green_after} fails={fails}")
    return False



# ---------------------------------------------------------------------------
# CLI 与输出文件保护（绝不删除文件；默认拒覆盖；--force 先新建备份再覆盖）
# ---------------------------------------------------------------------------

def _write_report_json(out_path: Path, payload: dict, force: bool, protected: list[Path]) -> tuple[str | None, str | None]:
    try:
        out_res = out_path.resolve()
    except OSError as exc:
        return None, f"--out 路径非法：{exc}"
    for prot in protected:
        try:
            if out_res == prot.resolve():
                return None, f"拒绝覆盖输入文件或脚本自身路径（即使 --force 也不允许）：{out_path}"
        except OSError:
            pass
    if not out_path.parent.is_dir():
        return None, f"--out 父目录不存在：{out_path.parent}（请先显式创建目录后再写报告）"
    if out_path.exists() and out_path.is_dir():
        return None, f"--out 指向已存在的目录而非文件：{out_path}"

    backup_str: str | None = None
    if out_path.exists():
        if not force:
            return None, f"输出文件已存在，默认拒绝覆盖：{out_path}（最稳妥防误写；确需覆盖请显式加 --force，覆盖前自动新建备份）"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        bak = out_path.with_name(out_path.name + ".bak-" + stamp)
        seq = 0
        while bak.exists():
            seq += 1
            bak = out_path.with_name(out_path.name + f".bak-{stamp}-{seq}")
        try:
            with open(bak, "xb") as bf:
                bf.write(out_path.read_bytes())
            backup_str = str(bak)
        except OSError as exc:
            return None, f"--force 覆盖前备份失败，已中止且未改动原文件：{exc}"

    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        if force:
            with open(out_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        else:
            with open(out_path, "x", encoding="utf-8", newline="\n") as f:
                f.write(text)
    except OSError as exc:
        return backup_str, f"写报告失败：{exc}"
    return backup_str, None


def _load_json_file(path_str: str) -> tuple[Any, bytes | None, str | None]:
    p = Path(path_str)
    if not p.is_file():
        return None, None, f"输入 JSON 文件不存在或不是普通文件：{path_str}"
    try:
        raw = p.read_bytes()
        obj = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, None, f"读取或解析 JSON 失败（{path_str}）：{exc}"
    return obj, raw, None


def _emit_json_and_err_lines(payload: dict, errors: list[str], warnings: list[str]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)


def _cmd_self_test() -> int:
    total, fails = run_self_tests(verbose=True)
    if fails or total < 22:
        print(f"SELF-TEST FAIL passed={total - len(fails)}/{total} failures={len(fails)}")
        for f in fails:
            print("  FAILED CASE: " + f)
        return 1
    print(f"SELF-TEST PASS {total} cases")
    ok_mut = run_mutation_checks(verbose=True)
    return 0 if ok_mut else 1


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dual_draw_ledger.py",
        description="双绘评测台账校验与指标统计（纯标准库、单进程、不删文件、不联网、不碰真机）",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_val = sub.add_parser("validate", help="校验单个双绘题 manifest JSON")
    p_val.add_argument("manifest", help="manifest JSON 路径")
    p_batch = sub.add_parser("validate-batch", help="校验批次防污染（顶层数组或含 items 数组的对象）")
    p_batch.add_argument("batch", help="batch JSON 路径")
    p_rep = sub.add_parser("report", help="校验通过后计算 A/B 指标并写入 --out 新 JSON 报告")
    p_rep.add_argument("batch", help="batch JSON 路径")
    p_rep.add_argument("--out", required=True, help="输出报告 JSON 路径（父目录须已存在；默认拒覆盖已存在文件）")
    p_rep.add_argument("--force", action="store_true", help="显式允许覆盖 --out；覆盖前先在同目录新建 .bak-时间戳 备份，绝不删文件")
    return parser


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in args_list:
        if args_list != ["--self-test"]:
            print("用法错误：--self-test 独立使用，不与子命令混用", file=sys.stderr)
            return 2
        return _cmd_self_test()

    parser = _build_cli_parser()
    try:
        ns = parser.parse_args(args_list)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        return code

    if ns.command == "validate":
        obj, _raw, err = _load_json_file(ns.manifest)
        if err:
            _emit_json_and_err_lines({"ok": False, "errors": [err], "warnings": []}, [err], [])
            return 2
        res = validate_manifest(obj)
        _emit_json_and_err_lines(res, res["errors"], res["warnings"])
        return 0 if res["ok"] else 1

    if ns.command == "validate-batch":
        obj, _raw, err = _load_json_file(ns.batch)
        if err:
            _emit_json_and_err_lines({"ok": False, "errors": [err], "warnings": []}, [err], [])
            return 2
        res = validate_batch(obj)
        _emit_json_and_err_lines(res, res["errors"], res["warnings"])
        return 0 if res["ok"] else 1

    if ns.command == "report":
        batch_path = Path(ns.batch)
        out_path = Path(ns.out)
        obj, raw, err = _load_json_file(ns.batch)
        if err or raw is None:
            msg = err or "读取失败"
            _emit_json_and_err_lines({"ok": False, "errors": [msg], "warnings": []}, [msg], [])
            return 2
        vb = validate_batch(obj)
        if not vb["ok"]:
            payload = {"ok": False, "errors": vb["errors"], "warnings": vb["warnings"], "note": "批次未过防污染校验，未写出任何报告文件"}
            _emit_json_and_err_lines(payload, vb["errors"], vb["warnings"])
            return 1
        metrics = compute_metrics(obj)
        items = _batch_items(obj) or []
        manifest_sources = []
        missing_ref_pids = []
        for it in items:
            mp = it.get("manifest_path") if isinstance(it, dict) else None
            ms = it.get("manifest_sha256") if isinstance(it, dict) else None
            if mp or ms:
                manifest_sources.append({"problem_id": it.get("problem_id"), "manifest_path": mp, "manifest_sha256": ms})
            else:
                missing_ref_pids.append(it.get("problem_id"))
        ref_warnings: list[str] = []
        if missing_ref_pids:
            ref_warnings.append(f"以下题目未在 manifest 内填写 manifest_path/manifest_sha256：{missing_ref_pids}；正式对外报告仍须在正文同时引用各原始 manifest JSON 路径与 SHA-256")

        script_path = Path(__file__).resolve()
        report_obj = {
            "ok": True,
            "report_kind": "dual_draw_metrics_report",
            "schema_version": SCHEMA_VERSION,
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "provenance": {
                "batch_file_path": str(batch_path.resolve()),
                "batch_file_sha256": sha256_bytes(raw),
                "script_path": str(script_path),
                "script_sha256": sha256_bytes(script_path.read_bytes()),
                "manifest_sources": manifest_sources,
            },
            "assigned_count": metrics["assigned_count"],
            "experiment_kind": metrics["experiment_kind"],
            "metrics": metrics,
            "warnings": list(metrics["warnings"]) + ref_warnings,
            "reviewer_overlap_notes": metrics["reviewer_overlap_notes"],
        }
        backup_str, werr = _write_report_json(out_path, report_obj, force=bool(ns.force), protected=[batch_path, script_path])
        if werr:
            _emit_json_and_err_lines({"ok": False, "errors": [werr], "warnings": ref_warnings, "backup_created": backup_str}, [werr], ref_warnings)
            return 2
        summary = {
            "ok": True,
            "out": str(out_path.resolve()),
            "backup_created": backup_str,
            "assigned_count": metrics["assigned_count"],
            "experiment_kind": metrics["experiment_kind"],
            "warnings_count": len(report_obj["warnings"]),
        }
        _emit_json_and_err_lines(summary, [], report_obj["warnings"])
        return 0

    print(f"未知命令：{ns.command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
