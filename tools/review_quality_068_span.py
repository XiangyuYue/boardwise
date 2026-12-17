"""Replay the eleven 068Q2b via-span controls and juxtapose both CLI readings.

Run from the checkout:

    python -m tools.review_quality_068_span --out NEW_DIR

``NEW_DIR`` must not exist.  For each control the run keeps the original
``boardwise pcb net-path`` stdout and the stdout of the same command with
``--return-evidence``.  The second payload must equal the first after removing
the top-level ``returnEvidence`` key and normalizing only ``source.path``; a
mismatch refuses the run instead of publishing a pair that was not measured
together.

The report does not judge an electrical open or short.  ``not_proven`` means
this batch's evidence did not prove the two pads share one measured island; it
is never an open-circuit verdict.  Equally, sharing an island does not prove
current capacity, impedance, drop or safety compliance.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from pathlib import Path

from boardwise import __version__, cli
from tools.review_quality_068 import _digest
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_return import _capture
from tools.review_quality_068_span_cases import CASE_NAMES, write_span_cases

__all__ = ["run"]

#: The supplement's fixed schema tag.
SCHEMA = "boardwise.pcbReturnEvidence/1"

#: Exit code of each original verdict (the supplement must not change it).
ORIGINAL_EXIT = {"CONNECTED": 0, "NOT_PROVEN": 2, "INDETERMINATE": 3}

STATES = {
    "independent": "撤去填充仍同岛",
    "fill_dependent": "计入填充才同岛",
    "not_proven": "未证实",
}

LABELS = {
    "reach": "两枚过孔均接全部铜层",
    "skip": "V1 不接内层 1（15）",
    "skip_other": "V1 不接内层 2（16）",
    "same": "填充移到顶层，V1 不接 15",
    "outer": "V1 声明排除底层 2",
    "unknown": "V1 声明排除未知层 99",
    "no_phys": "撤去 15 层的叠层记录",
    "region": "只留区域声明，撤去填充",
    "short": "填充只覆盖 V2 一端",
    "track": "内层 15 用直线代替填充",
    "track_skip": "内层直线 + V1 不接 15",
}

#: Independent reading of the controls.  It is used to check the measurement,
#: never to build one: every value shown in the report comes from the CLI.
EXPECTED_STATE = {
    "reach": "fill_dependent",
    "skip": "not_proven",
    "skip_other": "fill_dependent",
    "same": "fill_dependent",
    "outer": "not_proven",
    "unknown": "not_proven",
    "no_phys": "not_proven",
    "region": "not_proven",
    "short": "not_proven",
    "track": "independent",
    "track_skip": "not_proven",
}

#: Only the contrasts the controls state explicitly (``same`` needs no via).
EXPECTED_VIA_DEPENDENT = {
    "reach": True,
    "skip_other": True,
    "same": False,
    "track": True,
}

#: Fill layers implied by the written controls; ``None`` means not asserted.
EXPECTED_FILL_LAYERS = {
    "reach": {15},
    "skip": {15},
    "skip_other": {15},
    "same": {1},
    "no_phys": set(),
    "outer": {15},
    "unknown": {15},
    "region": set(),
    "short": {15},
    "track": set(),
    "track_skip": set(),
}

_GAPS = {
    "skip": [{"code": "via_skips_fill_layer", "layer": 15}],
    "short": [{"code": "fill_reaches_end_only", "layers": [15]}],
}


def _run_cli(source: Path, *, evidence: bool) -> tuple[int, str]:
    """Run the real net-path command, returning its exit code and stdout."""
    args = [
        "pcb",
        "net-path",
        str(source),
        "--from",
        "J1.1",
        "--to",
        "J2.1",
    ]
    if evidence:
        args.append("--return-evidence")
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(args)
    if err.getvalue():
        raise ValueError(f"{source.name} net-path exit {code} {err.getvalue()}")
    if not out.getvalue():
        raise ValueError(f"{source.name} net-path exit {code} produced no JSON")
    return code, out.getvalue()


def _capture_pair(
    source: Path, directory: Path, name: str
) -> tuple[dict, dict]:
    """Capture both stdout files; only ``source.path`` is normalized in memory.

    The bytes written beside the report are the untouched stdout, so a reader
    can see the machine-dependent absolute path the command actually printed.
    """
    path_capture = _capture(source, directory / f"{name}.path.json")
    code, text = _run_cli(source, evidence=True)
    (directory / f"{name}.return.json").write_bytes(text.encode("utf-8"))
    report = json.loads(text)
    if not isinstance(report.get("source"), dict):
        raise ValueError(f"{name}: --return-evidence source is not an object")
    if report["source"].get("path") != str(source):
        raise ValueError(f"{name}: --return-evidence source mismatch")
    report["source"]["path"] = source.relative_to(directory).as_posix()
    return path_capture, {
        "exit": code,
        "report": report,
        "returnEvidence": report.get("returnEvidence"),
    }


def _int_list(value: object) -> bool:
    return isinstance(value, list) and all(type(item) is int for item in value)


def _via(evidence: dict, ident: str) -> dict:
    hits = [via for via in evidence["vias"] if via.get("id") == ident]
    if len(hits) != 1:
        raise ValueError(f"returnEvidence must name exactly one via {ident!r}")
    return hits[0]


def _excluded_ids(items: list) -> set[int]:
    """Layer ids disclosed in ``excluded`` even when an item is an object."""
    found: set[int] = set()
    for item in items:
        if type(item) is int:
            found.add(item)
        elif isinstance(item, dict):
            for key in ("layer", "layerId", "id"):
                value = item.get(key)
                if type(value) is int:
                    found.add(value)
    return found


def _validate_evidence(name: str, report: dict) -> dict:
    """Require the fixed supplement shape and its state/island coherence."""
    evidence = report.get("returnEvidence")
    if not isinstance(evidence, dict):
        raise ValueError(f"{name}: returnEvidence is not an object")
    required = (
        "schema",
        "state",
        "reason",
        "viaDependent",
        "physicalLayers",
        "fillLayers",
        "vias",
        "gaps",
        "with_fill",
        "without_fill",
    )
    missing = [key for key in required if key not in evidence]
    if missing:
        raise ValueError(f"{name}: returnEvidence missing {missing}")
    if evidence["schema"] != SCHEMA:
        raise ValueError(f"{name}: returnEvidence schema {evidence['schema']!r}")
    state = evidence["state"]
    if state not in STATES:
        raise ValueError(f"{name}: returnEvidence state {state!r}")
    if not isinstance(evidence["reason"], str) or not evidence["reason"]:
        raise ValueError(f"{name}: returnEvidence reason is empty")
    if evidence["viaDependent"] is not None and type(evidence["viaDependent"]) is not bool:
        raise ValueError(f"{name}: returnEvidence viaDependent is not bool/null")
    if not _int_list(evidence["physicalLayers"]):
        raise ValueError(f"{name}: returnEvidence physicalLayers is not a list[int]")
    if not _int_list(evidence["fillLayers"]):
        raise ValueError(f"{name}: returnEvidence fillLayers is not a list[int]")
    if not isinstance(evidence["vias"], list):
        raise ValueError(f"{name}: returnEvidence vias is not a list")
    for via in evidence["vias"]:
        if not isinstance(via, dict) or not isinstance(via.get("id"), str) or not via["id"]:
            raise ValueError(f"{name}: returnEvidence via has no string id")
        if not _int_list(via.get("layers")):
            raise ValueError(f"{name}: returnEvidence via layers is not a list[int]")
        if not isinstance(via.get("excluded"), list):
            raise ValueError(f"{name}: returnEvidence via excluded is not a list")
        if via.get("reason") is not None and not isinstance(via["reason"], str):
            raise ValueError(f"{name}: returnEvidence via reason is not str/null")
    _via(evidence, "via-v1")
    if not isinstance(evidence["gaps"], list) or not all(
        isinstance(gap, dict) for gap in evidence["gaps"]
    ):
        raise ValueError(f"{name}: returnEvidence gaps is not a list[dict]")
    for key in ("with_fill", "without_fill"):
        view = evidence[key]
        if view is not None and (
            not isinstance(view, dict) or type(view.get("same_island")) is not bool
        ):
            raise ValueError(f"{name}: returnEvidence {key} has no bool same_island")

    without = evidence["without_fill"]
    with_fill = evidence["with_fill"]
    if (state == 'not_proven') != (evidence['viaDependent'] is None):
        raise ValueError(f"{name}: {state} disagrees with viaDependent")
    if not set(evidence['fillLayers']).issubset(evidence['physicalLayers']):
        raise ValueError(f"{name}: fillLayers outside physicalLayers")
    if state == "independent":
        if without is None or not without["same_island"]:
            raise ValueError(f"{name}: independent without_fill is not same_island")
    elif state == "fill_dependent":
        if without is None or without["same_island"]:
            raise ValueError(f"{name}: fill_dependent without_fill is same_island")
        if with_fill is None or not with_fill["same_island"]:
            raise ValueError(f"{name}: fill_dependent with_fill is not same_island")
        if not evidence["fillLayers"]:
            raise ValueError(f"{name}: fill_dependent has no fillLayers")
    else:
        if without is not None and without["same_island"]:
            raise ValueError(f"{name}: not_proven without_fill is same_island")
        if with_fill is not None and with_fill["same_island"]:
            raise ValueError(f"{name}: not_proven with_fill is same_island")
    return evidence


def _verify_same(
    name: str,
    original: dict,
    candidate: dict,
    original_exit: int,
    candidate_exit: int,
) -> None:
    """Check that only the supplemental field was added to the parsed payload."""
    if candidate_exit != original_exit:
        raise ValueError(
            f"{name}: --return-evidence exit {candidate_exit} != {original_exit}"
        )
    if "returnEvidence" not in candidate:
        raise ValueError(f"{name}: --return-evidence produced no returnEvidence")
    stripped = {
        key: value for key, value in candidate.items() if key != "returnEvidence"
    }
    if stripped != original:
        raise ValueError(
            f"{name}: payload differs after removing returnEvidence"
        )


def _check_original(name: str, capture: dict) -> None:
    report = capture["report"]
    if report.get("schema") != "boardwise.pcbNetPath/1":
        raise ValueError(f"{name}: original schema {report.get('schema')!r}")
    verdict = report.get("verdict")
    if verdict not in ORIGINAL_EXIT:
        raise ValueError(f"{name}: original verdict {verdict!r}")
    if capture["exit"] != ORIGINAL_EXIT[verdict]:
        raise ValueError(f"{name}: original exit {capture['exit']} != {verdict}")


def _check_expected(name: str, evidence: dict) -> None:
    """Compare the measurement with the controls' independent reading."""
    state = evidence["state"]
    if state != EXPECTED_STATE[name]:
        raise ValueError(f"{name}: state {state} != {EXPECTED_STATE[name]}")
    if name in EXPECTED_VIA_DEPENDENT:
        expected = EXPECTED_VIA_DEPENDENT[name]
        if evidence["viaDependent"] is not expected:
            raise ValueError(
                f"{name}: viaDependent {evidence['viaDependent']} != {expected}"
            )

    physical = set(evidence["physicalLayers"])
    if name != "no_phys" and physical != {1, 2, 15, 16}:
        raise ValueError(f"{name}: physicalLayers {sorted(physical)}")
    if name == "no_phys" and 15 in physical:
        raise ValueError("no_phys: layer 15 still present in physicalLayers")

    v1 = _via(evidence, "via-v1")
    effective = set(v1["layers"])
    excluded = _excluded_ids(v1["excluded"])
    if name == "reach" and effective != physical:
        raise ValueError(f"reach: V1 effective layers {sorted(effective)}")
    if name in {"skip", "same", "track_skip"}:
        if 15 in effective or 16 not in effective:
            raise ValueError(f"{name}: V1 effective layers {sorted(effective)}")
        if 15 not in excluded:
            raise ValueError(f"{name}: V1 does not disclose layer 15 as excluded")
    if name == "skip_other":
        if 16 in effective or 15 not in effective:
            raise ValueError(f"skip_other: V1 effective layers {sorted(effective)}")
        if 16 not in excluded:
            raise ValueError("skip_other: V1 does not disclose layer 16 as excluded")
    if name == "reach" and v1["excluded"]:
        raise ValueError("reach: V1 unexpectedly excludes a layer")
    if name in {'outer', 'unknown'} and (effective or v1.get('reason') != 'via_unused_layer_invalid'):
        raise ValueError(f'{name}: invalid via admitted or missing reason')

    expected_fill = EXPECTED_FILL_LAYERS.get(name)
    if expected_fill is not None and set(evidence["fillLayers"]) != expected_fill:
        raise ValueError(
            f"{name}: fillLayers {evidence['fillLayers']} != {sorted(expected_fill)}"
        )


def _observe(evidence: dict) -> dict:
    """The measured fields the report table prints."""
    v1 = _via(evidence, "via-v1")
    return {
        "state": evidence["state"],
        "reason": evidence["reason"],
        "v1_id": v1["id"],
        "v1_layers": list(v1["layers"]),
        "v1_excluded": list(v1["excluded"]),
        "v1_reason": v1.get("reason"),
        "physical_layers": list(evidence["physicalLayers"]),
        "fill_layers": list(evidence["fillLayers"]),
        "via_dependent": evidence["viaDependent"],
        "gap_count": len(evidence["gaps"]),
        "gaps": list(evidence["gaps"]),
        "with_fill": evidence["with_fill"],
        "without_fill": evidence["without_fill"],
    }


def run(directory: Path) -> dict:
    """Write one new run directory and return its stable summary."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    files = write_span_cases(directory / "inputs")
    if tuple(files) != CASE_NAMES:
        raise ValueError("unexpected span control inventory")

    rows = []
    for name, source in files.items():
        path_capture, return_capture = _capture_pair(source, directory, name)
        _check_original(name, path_capture)
        _verify_same(
            name,
            path_capture["report"],
            return_capture["report"],
            path_capture["exit"],
            return_capture["exit"],
        )
        evidence = _validate_evidence(name, return_capture["report"])
        _check_expected(name, evidence)
        row = {
            "case": name,
            "label": LABELS[name],
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "path": path_capture,
            "return": return_capture,
            "observed": _observe(evidence),
        }
        rows.append(row)

    counts = {
        state: sum(1 for row in rows if row["observed"]["state"] == state)
        for state in STATES
    }
    counts["via_yes"] = sum(
        1 for row in rows if row["observed"]["via_dependent"] is True
    )
    counts["via_no"] = sum(
        1 for row in rows if row["observed"]["via_dependent"] is False
    )
    counts["via_unknown"] = sum(
        1 for row in rows if row["observed"]["via_dependent"] is None
    )
    summary = {
        "schema": "068Q2b/1",
        "version": __version__,
        "unit": "mil",
        "counts": counts,
        "rows": rows,
    }
    summary["digest"] = _digest(summary)
    write_json(directory / "summary.json", summary)
    (directory / "report.html").write_bytes(_report(summary).encode("utf-8"))
    return summary


def _items_text(items: list) -> str:
    if not items:
        return "—"
    parts = []
    for item in items:
        if type(item) is int:
            parts.append(str(item))
        else:
            parts.append(json.dumps(item, ensure_ascii=False, sort_keys=True))
    return " · ".join(parts)


def _same_text(view: dict | None) -> str:
    if view is None:
        return "未给出"
    return "同岛" if view["same_island"] else "分属不同岛"


def _via_text(value: bool | None) -> str:
    if value is True:
        return "是"
    if value is False:
        return "否"
    return "未证"


def _gap_text(gaps: list[dict]) -> str:
    if not gaps:
        return "无"
    notes = []
    for gap in gaps[:2]:
        code = gap.get('code')
        if code == 'via_unused_layer_invalid':
            notes.append('V1 排除层无效，已忽略该过孔')
        elif code == 'unconfirmed_fill_layer':
            notes.append(f"叠层未确认第 {gap.get('layer')} 层")
        else:
            notes.append(str(code or '详见原始证据'))
    return "，".join(notes)


_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f4f7f9;color:#163044;font:15px/1.55 'Microsoft YaHei',sans-serif}
main{max-width:1500px;margin:auto;padding:24px 3%}
header{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
h1{font-size:26px;margin:8px 0}
p{margin:7px 0 13px}
a{color:#155679;text-underline-offset:4px}
small,header{color:#526779;font-size:13px}
small{display:block;font-weight:400}
.legend{font-size:14px;margin:6px 0 12px;color:#3f586a}
.wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;border-radius:9px}
table{background:#fff;width:100%;border-collapse:collapse;min-width:1140px;table-layout:fixed;font-size:14px}
th,td{padding:9px 6px;text-align:left;border-bottom:1px solid #dce4e8;vertical-align:top}
th{background:#19394a;color:#fff;font-weight:500}
th:first-child{width:17%}th:nth-child(2){width:13%}th:nth-child(5){width:12%}
th:nth-child(6){width:10%}th:last-child{width:11%}
th:nth-child(3),th:nth-child(4),th:nth-child(8){width:8%}
th:nth-child(7){width:7%}th:nth-child(9){width:6%}
td a{font-weight:bold}td[class] a{color:inherit}td small{font-size:12px;line-height:1.45}
td:first-child,th:first-child{padding-left:13px}
tr.detail td{padding:4px 13px;font-size:13px}
.result{background:#e2f2ed;border-left:4px solid #087660;padding:12px 16px}
.result strong{color:#005541}
body{overflow-wrap:anywhere}
tr.detail td{background:#f9fbfc;white-space:normal}
details{max-width:100%}
summary{cursor:pointer;color:#155679}
pre{max-height:380px;overflow:auto;background:#0f2230;color:#e7f0f5;padding:12px;border-radius:6px;
    font:12px/1.5 Consolas,monospace;white-space:pre}
.independent{color:#174c79;font-weight:bold}
.fill_dependent{color:#00634e;font-weight:bold}
.not_proven{color:#8e4a0f}
footer{margin-top:18px;font-size:14px}
@media (max-width:700px){
  main{padding:16px 12px}
  h1{font-size:21px}
  th,td{padding:7px 6px}
  tr:not(.detail)>:first-child{position:sticky;left:0;background:white;box-shadow:2px 0 5px #153c4b16}
  thead tr:not(.detail)>:first-child{background:#19394a}
}
@page{size:A4 landscape;margin:10mm}
@media print{
  body{background:#fff;font-size:10pt}
  main{max-width:none;padding:0}
  .wrap{overflow:visible;border-radius:0}
  table{min-width:0;font-size:9pt}
  th,td{padding:5px 3px}
  th,thead tr:not(.detail)>:first-child{color:#163044;background:#edf2f5;font-weight:bold}
  td:first-child,th:first-child{padding-left:4px}
  td small{font-size:8pt}
  tr{break-inside:avoid}
  tr.detail{display:none}
  a{color:inherit;text-decoration:none}
  h1{font-size:16pt}
  footer,.legend{font-size:9pt}
}
"""


def _report(summary: dict) -> str:
    rows = []
    for row in summary["rows"]:
        name = row["case"]
        observed = row["observed"]
        path = row["path"]
        returned = row["return"]
        original = path["report"]
        supplement = returned["report"]
        without = observed["without_fill"]
        with_fill = observed["with_fill"]
        rows.append(
            f"""<tr>
<td><a href="inputs/pcb_span_{name}.epro2">{escape(row['label'])}</a>
<small>{name}</small></td>
<td><a href="{name}.path.json">{escape(str(original.get('verdict')))}</a>
<small>退出 {path['exit']} · 原命令</small></td>
<td>{_same_text(without)}</td>
<td>{_same_text(with_fill)}</td>
<td class="{observed['state']}"><a href="{name}.return.json">{STATES[observed['state']]}</a></td>
<td>{escape(_items_text(observed['v1_layers']))}</td>
<td>{escape(_items_text(observed['v1_excluded']))}</td>
<td>{escape(_items_text(observed['fill_layers']))}</td>
<td>{_via_text(observed['via_dependent'])}</td>
<td><small>{escape(_gap_text(observed['gaps']))}</small></td>
</tr>
<tr class="detail"><td colspan="10"><details>
<summary>展开输入摘要和两份归一后的 JSON</summary>
<p>输入 <code>inputs/pcb_span_{name}.epro2</code> · SHA-256 <code>{row['sha256']}</code></p>
<p>原命令 <code>{name}.path.json</code>（退出 {path['exit']}）与追加
<code>--return-evidence</code>（退出 {returned['exit']}）。原始文件
<a href="{name}.path.json">{name}.path.json</a> 和
<a href="{name}.return.json">{name}.return.json</a>。以下为报告归一
<code>source.path</code> 后的记录。</p>
<h3>原命令 pcb net-path</h3>
<pre>{escape(json.dumps(original, ensure_ascii=False, indent=2))}</pre>
<h3>同一参数 + --return-evidence</h3>
<pre>{escape(json.dumps(supplement, ensure_ascii=False, indent=2))}</pre>
</details></td></tr>"""
        )
    counts = summary["counts"]
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>过孔跨层与填充依赖 · 068Q2b</title>
<style>{_CSS}</style>
<main><header><span>068Q2b　/　十一组过孔跨层对照　·　{summary['version']}</span>
<a href="summary.json">summary.json 含逐组 SHA-256、实测字段与两份 JSON ↗</a></header>
<h1>GND 焊盘 J1.1 与 J2.1 在哪些条件下同岛？</h1>
<p class="result"><strong>{counts['fill_dependent']} 组依赖填充　·　{counts['independent']} 组无须填充　·　{counts['not_proven']} 组未证实</strong><br>
在已证明同岛的样本中，移除全部过孔后，{counts['via_yes']} 组失去连接证据，{counts['via_no']} 组仍同岛。</p>
<p>四层合成板从上到下为 1、15、16、2 层。对照分别改变过孔排除层、填充位置、物理叠层记录或内层连接方式。
原命令排除铺铜。加上 <code>--return-evidence</code> 可对比移除与计入实际填充的结果，原判定和退出码不变。</p>
<div class="legend">填充前后分别对应 <code>without_fill</code> / <code>with_fill</code>。有效层只列可用于证明的层。
点击样本名称打开输入，点击判定查看原始 JSON。窄屏可横向滚动表格。</div>
<div class="wrap"><table>
<thead><tr><th>样本原件</th><th>原命令判定</th><th>填充前</th><th>填充后</th>
<th>补充证据</th><th>V1 有效层</th><th>V1 排除</th><th>实际填充层</th>
<th>依赖过孔</th><th>解析缺口</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<footer><strong>边界</strong>　未证实（not_proven）只表示本批证据没有证明两端同岛，
<strong>不能据此推断断路</strong>。原命令的 NOT_PROVEN 同样不是开路结论。同岛也不证明载流、
阻抗、压降或安规达标。<br>
<strong>复核</strong>　每组输入、两份 CLI JSON 都在本目录。summary.json 只归一了
<code>source.path</code>，其余 payload 与 stdout 保持一致。</footer>
</main></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--compare", type=Path, help="previous summary.json")
    args = parser.parse_args()
    summary = run(args.out)
    if args.compare and json.loads(args.compare.read_bytes()) != summary:
        raise SystemExit("non-identical replay")
    print(summary["counts"], summary["digest"])


if __name__ == "__main__":
    main()
