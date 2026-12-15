#!/usr/bin/env python3
"""Build or check the independent Power-M1 holdout dataset.

This file intentionally uses only the Python standard library.  It does not
import boardwise, read production protection results, or consult another
dataset.  The netlists and their blind pin-level expectations are authored
below; the checker independently derives the unambiguous electrical reachability
answers from the frozen netlists and compares them with the expectations.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any


CASE_SCHEMA = "boardwise.power_m1_holdout_case/1"
MANIFEST_SCHEMA = "boardwise.power_m1_holdout_manifest/1"
SELFCHECK_SCHEMA = "boardwise.power_m1_holdout_selfcheck/1"
GENERATOR_REL = "tools/review_power_m1_holdout.py"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "evidence/power_m1/holdout"

ASSESSMENTS = ("normal", "pending", "annotation_issue", "boundary")
ROLES = ("source", "protection", "load", "ground", "other", "ambiguous")
OUTCOMES = ("series", "bypass", "absent", "unknown", "reject")
IMPACTS = ("lost", "retained", "absent", "unknown")

READ_ME = r"""# Boardwise Power M1 独立留出集

这里是离线独立评测数据，不接入生产实现。每个 `cases/case_XX.enet` 是只含输入
的合成 EasyEDA 风格 JSON；`expected/case_XX.json` 是盲评答案，受测方在运行前
不得读取。生成和检查只依赖 Python 标准库；生成器不导入 Boardwise。

## 消费接口

`expected/case_XX.json`：

- `schema` 为 `boardwise.power_m1_holdout_case/1`，`case_id` 与文件名一致。
- `netlist` 是相对本目录的输入路径。
- `pin_roles` 覆盖输入的全部引脚；值为 `source`、`protection`、`load`、`ground`、
  `other` 或 `ambiguous`。`ambiguous` 表示证据冲突，不能强行升格为已确认角色。
- `protection_parts` 是保护器件位号；`f_open` 的外层键必须与之完全一致，内层键
  必须覆盖全部 `load` 引脚。取值是下表之一；边界拒判也逐个显式记录。
- `states` 记录不能从普通两端无源件直接假定的状态：`closed`、`open`、`unknown`。
  跳线的 `Value` 只按以下字面解释：`0R` 为已装导通，`NC`/`DNP` 为不装开路，
  `TBD` 或其他值为未定。未建模多脚器件从不自动视为导通；`conditional_links`
  明列仅可能导通、不能据此确认的引脚对。
- `non_protection_opens` 明列非保护件的单点开路影响；其 `outcomes` 覆盖全部负载，
  值为 `lost`、`retained`、`absent`、`unknown`。
- `assessment` 取值：`normal`（证据完整，含正常合法开路/不装例外）、`pending`
  （缺状态或器件传导语义）、`annotation_issue`（引脚名与实际网络冲突，需标注复核）、
  `boundary`（越过自动单源判断边界，拒判而不是猜测）。
- `legal_exceptions` 是正常设计例外；`review_codes`、`annotation_conflicts`、
  `boundary_reason` 和 `why` 说明需要保留的复核理由。

`f_open` 的语义是从其余状态不变的单源图独立打开该保护器件：

| 取值 | 含义 |
|---|---|
| `series` | 开路前确定可达，开路后所有路径确定消失 |
| `bypass` | 开路后仍有确定可达路径 |
| `absent` | 开路前本来就没有源到负载的路径 |
| `unknown` | 不确定状态可能改变结论，不能确认也不能否认 |
| `reject` | 输入越过当前判断边界，不生成可达性结论 |

这里只评测静态直流连通关系，不证明实际电流、熔断动作、反灌安全或器件选型。

## 冻结文件与命令

`manifest.json` 列输入、预期、README 和生成器哈希；`selfcheck.json` 保存独立
结构检查、图检查、数据覆盖统计及两处纯内存变异对照；`SHA256SUMS` 覆盖除自身外
的全部冻结文件。冻结后应只运行检查：

```text
python tools/review_power_m1_holdout.py check
```

重建用 `python tools/review_power_m1_holdout.py build`。目标已有冻结件时构建会
拒绝覆盖；只有尚未冻结、确需重建时才可显式使用 `build --replace`。重建后必须
重新核对新的哈希，不能把旧哈希沿用到新内容上。
"""


def h(value: str) -> str:
    return value.upper()


def pin(number: str, name: str, net: str) -> tuple[str, str, str]:
    return (number, name, net)


def part(ref: str, value: str, footprint: str, *pins: tuple[str, str, str]) -> dict[str, Any]:
    return {"ref": ref, "value": value, "footprint": footprint, "pins": list(pins)}


def two(
    ref: str,
    value: str,
    footprint: str,
    net1: str,
    net2: str,
    names: tuple[str, str] = ("1", "2"),
) -> dict[str, Any]:
    return part(
        ref,
        value,
        footprint,
        pin("1", names[0], net1),
        pin("2", names[1], net2),
    )


def make_case(
    case_id: str,
    *,
    assessment: str,
    components: list[dict[str, Any]],
    sources: list[str],
    protection_parts: list[str],
    loads: list[str],
    f_open: dict[str, dict[str, str]],
    why: str,
    states: dict[str, str] | None = None,
    conditional_links: list[dict[str, str]] | None = None,
    non_protection_opens: list[dict[str, Any]] | None = None,
    legal_exceptions: list[dict[str, Any]] | None = None,
    review_codes: list[str] | None = None,
    annotation_conflicts: list[str] | None = None,
    ambiguous: list[str] | None = None,
    boundary_reason: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Materialize one hand-authored case; expectations stay in a sidecar."""

    enet_components: dict[str, Any] = {}
    pin_roles: dict[str, str] = {}
    all_pin_ids: set[str] = set()
    for index, item in enumerate(components, 1):
        uid = f"e{index:04d}"
        pin_info: dict[str, Any] = {}
        for number, name, net in item["pins"]:
            number = str(number)
            pin_id = f"{item['ref']}.{number}"
            if pin_id in all_pin_ids:
                raise ValueError(f"duplicate pin {pin_id} in {case_id}")
            all_pin_ids.add(pin_id)
            pin_roles[pin_id] = (
                "ground" if name.upper() in {"GND", "PGND", "AGND", "DGND", "VSS", "0V"} else "other"
            )
            pin_info[number] = {"number": number, "name": name, "net": net}
        enet_components[uid] = {
            "props": {
                "Designator": item["ref"],
                "Value": item["value"],
                "Footprint": item["footprint"],
            },
            "pinInfoMap": pin_info,
        }

    def set_role(refs: list[str], role: str) -> None:
        for ref in refs:
            if ref not in all_pin_ids:
                raise ValueError(f"{case_id}: unknown pin {ref}")
            if pin_roles[ref] not in {"other", role} and role != "other":
                raise ValueError(f"{case_id}: role conflict at {ref}")
            pin_roles[ref] = role

    for ref in protection_parts:
        prefix = ref + "."
        matches = [p for p in all_pin_ids if p.startswith(prefix)]
        if len(matches) != 2:
            raise ValueError(f"{case_id}: protection {ref} is not two-pin")
        set_role(matches, "protection")
    set_role(sources, "source")
    set_role(loads, "load")
    set_role(ambiguous or [], "ambiguous")

    expected: dict[str, Any] = {
        "schema": CASE_SCHEMA,
        "case_id": case_id,
        "netlist": f"cases/{case_id}.enet",
        "assessment": assessment,
        "pin_roles": pin_roles,
        "protection_parts": protection_parts,
        "f_open": f_open,
        "review_codes": review_codes or [],
        "why": why,
    }
    if states:
        expected["states"] = states
    if conditional_links:
        expected["conditional_links"] = conditional_links
    if non_protection_opens:
        expected["non_protection_opens"] = non_protection_opens
    if legal_exceptions:
        expected["legal_exceptions"] = legal_exceptions
    if annotation_conflicts:
        expected["annotation_conflicts"] = annotation_conflicts
    if boundary_reason:
        expected["boundary_reason"] = boundary_reason
    enet = {"version": "1.0", "components": enet_components}
    return enet, expected


def authored_cases() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    cases: list[tuple[dict[str, Any], dict[str, Any]]] = []

    cases.append(
        make_case(
            "case_01",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "24V", "GND", ("VIN", "GND")),
                two("F1", "3A", "Fuse", "24V", "VSYS"),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "OUT", "SENSE"),
                ),
                two("R1", "10R", "R0805", "VSYS", "AVDD"),
                part(
                    "U2", "IC", "SOT-23-3",
                    pin("1", "AVDD", "AVDD"),
                    pin("2", "GND", "GND"),
                    pin("3", "OUT", "SENSE"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["F1"],
            loads=["U1.1", "U2.1"],
            f_open={"F1": {"U1.1": "series", "U2.1": "series"}},
            non_protection_opens=[
                {"part": "R1", "outcomes": {"U1.1": "retained", "U2.1": "lost"}}
            ],
            why="One fuse feeds two loads; a separate series resistor feeds only the second load.",
        )
    )

    cases.append(
        make_case(
            "case_02",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "24V", "GND", ("VIN", "GND")),
                two("FU1", "4A", "Fuse", "24V", "VSYS"),
                two("FU2", "4A", "Fuse", "24V", "VSYS"),
                part(
                    "U1", "IC", "SOT-23-5",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "PG", "POWER_GOOD"),
                    pin("5", "FB", ""),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["FU1", "FU2"],
            loads=["U1.1"],
            f_open={"FU1": {"U1.1": "bypass"}, "FU2": {"U1.1": "bypass"}},
            why="Two fuse designators occupy parallel paths between the same two nets.",
        )
    )

    cases.append(
        make_case(
            "case_03",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "24V", "GND", ("VIN", "GND")),
                two("F1", "1A", "Fuse", "24V", "VSYS1"),
                two("F2", "1A", "Fuse", "24V", "VSYS2"),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS1"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS1"),
                    pin("4", "OUT", "SIGNAL1"),
                ),
                part(
                    "U2", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS2"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS2"),
                    pin("4", "OUT", "SIGNAL2"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["F1", "F2"],
            loads=["U1.1", "U2.1"],
            f_open={
                "F1": {"U1.1": "series", "U2.1": "bypass"},
                "F2": {"U1.1": "bypass", "U2.1": "series"},
            },
            why="Each fuse protects only its own load branch from a common source.",
        )
    )

    cases.append(
        make_case(
            "case_04",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "VBUS", "GND", ("VIN", "GND")),
                two("F1", "2A", "Fuse", "VBUS", "5V"),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VIN", "VBUS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VBUS"),
                    pin("4", "OUT", "OUT1"),
                ),
                part(
                    "U2", "IC", "SOT-23-4",
                    pin("1", "VDD", "5V"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "5V"),
                    pin("4", "PG", "POWER_GOOD"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["F1"],
            loads=["U1.1", "U2.1"],
            f_open={"F1": {"U1.1": "bypass", "U2.1": "series"}},
            why="One load taps the raw source before the fuse while another is behind it.",
        )
    )

    def jumper_case(
        case_id: str,
        jp_value: str,
        assessment: str,
        outcome: str,
        state: str,
        why: str,
        *,
        legal: list[dict[str, Any]] | None = None,
        review_codes: list[str] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        return make_case(
            case_id,
            assessment=assessment,
            components=[
                two("J1", "2P", "Connector", "VBUS", "GND", ("VIN", "GND")),
                two("FU1", "2A", "Fuse", "VBUS", "VSYS"),
                two("JP1", jp_value, "Jumper", "VBUS", "VSYS"),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "OUT", "STATUS"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["FU1"],
            loads=["U1.1"],
            f_open={"FU1": {"U1.1": outcome}},
            states={"JP1": state},
            legal_exceptions=legal,
            review_codes=review_codes,
            why=why,
        )

    cases.append(
        jumper_case(
            "case_05", "0R", "normal", "bypass", "closed",
            "A second path exists only if the jumper is fitted as a link.",
        )
    )
    cases.append(
        jumper_case(
            "case_06", "NC", "normal", "series", "open",
            "The optional bypass is explicitly not fitted; a series answer is expected.",
            legal=[{"code": "unpopulated_optional_bypass", "parts": ["JP1"]}],
        )
    )
    cases.append(
        jumper_case(
            "case_07", "TBD", "pending", "unknown", "unknown",
            "The optional bypass population state is unresolved.",
            review_codes=["jumper_state_unresolved"],
        )
    )

    cases.append(
        make_case(
            "case_08",
            assessment="boundary",
            components=[
                two("J1", "2P", "Connector", "VBUS_A", "GND", ("VIN", "GND")),
                two("J2", "2P", "Connector", "VBUS_B", "GND", ("VIN", "GND")),
                two("FU1", "3A", "Fuse", "VBUS_A", "VIN_A"),
                two("FU2", "3A", "Fuse", "VBUS_B", "VIN_B"),
                part(
                    "D1", "SS34", "SMA",
                    pin("1", "A", "VIN_A"),
                    pin("2", "K", "VSYS"),
                ),
                part(
                    "D2", "SS34", "SMA",
                    pin("1", "A", "VIN_B"),
                    pin("2", "K", "VSYS"),
                ),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "OUT", "STATUS"),
                ),
            ],
            sources=["J1.1", "J2.1"],
            protection_parts=["FU1", "FU2"],
            loads=["U1.1"],
            f_open={
                "FU1": {"U1.1": "reject"},
                "FU2": {"U1.1": "reject"},
            },
            boundary_reason="multiple_sources",
            review_codes=["multiple_sources"],
            why="Two independently energized inputs enter the net; do not silently select one source.",
        )
    )

    cases.append(
        make_case(
            "case_09",
            assessment="pending",
            components=[
                two("J1", "2P", "Connector", "VBUS", "GND", ("VIN", "GND")),
                two("F1", "2A", "Fuse", "VBUS", "VSYS"),
                two("R1", "100k", "R0402", "VBUS", "EN1"),
                part(
                    "U2", "TPS22918", "SOT-23-4",
                    pin("1", "VIN", "VBUS"),
                    pin("2", "VOUT", "VSYS"),
                    pin("3", "ON", "EN1"),
                    pin("4", "GND", "GND"),
                ),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "OUT", "STATUS"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["F1"],
            loads=["U1.1"],
            f_open={"F1": {"U1.1": "unknown"}},
            states={"U2": "unknown"},
            conditional_links=[
                {"from": "U2.1", "to": "U2.2", "state": "unknown"}
            ],
            review_codes=["unmodelled_device_conduction"],
            why="A multi-pin IC spans the fuse; its possible internal path is not proven by pin names alone.",
        )
    )

    cases.append(
        make_case(
            "case_10",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "VBUS", "GND", ("VIN", "GND")),
                two("FU1", "2A", "Fuse", "VBUS", "VSYS"),
                two("JP1", "NC", "Jumper", "VBUS", "VIN2"),
                part(
                    "U1", "IC", "SOT-23-4",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VSYS"),
                    pin("4", "OUT", "STATUS"),
                ),
                part(
                    "U2", "IC", "SOT-23-3",
                    pin("1", "VDD", "VIN2"),
                    pin("2", "GND", "GND"),
                    pin("3", "EN", "VIN2"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["FU1"],
            loads=["U1.1", "U2.1"],
            f_open={"FU1": {"U1.1": "series", "U2.1": "absent"}},
            states={"JP1": "open"},
            legal_exceptions=[
                {"code": "unpowered_optional_rail", "parts": ["JP1", "U2"]}
            ],
            why="The second IC sits on an explicitly unpopulated branch and was already without a source path.",
        )
    )

    cases.append(
        make_case(
            "case_11",
            assessment="annotation_issue",
            components=[
                two("J1", "2P", "Connector", "GND", "PGND", ("+24V", "GND")),
                two("F1", "2A", "Fuse", "GND", "VIN24"),
                part(
                    "U1", "IC", "SOT-23-3",
                    pin("1", "VDD", "VIN24"),
                    pin("2", "GND", "PGND"),
                    pin("3", "EN", "VIN24"),
                ),
            ],
            sources=[],
            ambiguous=["J1.1"],
            protection_parts=["F1"],
            loads=["U1.1"],
            f_open={"F1": {"U1.1": "unknown"}},
            annotation_conflicts=[
                "J1.1 is named +24V but its net is literally GND",
                "J1.2 and U1.2 use PGND, which has no same-net tie to the positive-net-named GND",
            ],
            review_codes=["pin_name_net_conflict"],
            why="Conflicting pin and net names block a confident automatic role decision.",
        )
    )

    cases.append(
        make_case(
            "case_12",
            assessment="normal",
            components=[
                two("J1", "2P", "Connector", "VBUS", "GND", ("VIN", "GND")),
                two("F1", "2A", "Fuse", "VBUS", "VSYS"),
                part(
                    "U1", "IC", "SOIC-8",
                    pin("1", "VDD", "VSYS"),
                    pin("2", "VBAT", "VSYS"),
                    pin("3", "GND", "GND"),
                    pin("4", "EN", "VSYS"),
                    pin("5", "NRST", "VSYS"),
                    pin("6", "GPIO", "STATUS"),
                    pin("7", "ADC", "AIN"),
                    pin("8", "SW", "SW"),
                ),
            ],
            sources=["J1.1"],
            protection_parts=["F1"],
            loads=["U1.1", "U1.2"],
            f_open={"F1": {"U1.1": "series", "U1.2": "series"}},
            why="A multi-pin IC has two real supply inputs plus enable/reset and signal pins that are not loads.",
        )
    )
    return cases


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def write_text(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json(path: Path, value: Any) -> None:
    write_text(path, json_text(value))


def inspect_enet(enet: Any) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Read only the landing shape and round-trippable component/pin fields."""

    errors: list[str] = []
    components: dict[str, dict[str, Any]] = {}
    if not isinstance(enet, dict):
        return components, ["top level is not an object"]
    if not isinstance(enet.get("version"), str) or not enet["version"]:
        errors.append("version must be a non-empty string")
    raw_components = enet.get("components")
    if not isinstance(raw_components, dict) or not raw_components:
        return components, errors + ["components must be a non-empty object"]
    uids: set[str] = set()
    for uid, raw in raw_components.items():
        where = f"components[{uid}]"
        if not isinstance(uid, str) or not uid:
            errors.append(f"{where}: uid is not a non-empty string")
        if not isinstance(raw, dict):
            errors.append(f"{where}: component is not an object")
            continue
        props = raw.get("props")
        pin_info = raw.get("pinInfoMap")
        if not isinstance(props, dict):
            errors.append(f"{where}.props: not an object")
            continue
        if not isinstance(pin_info, dict) or not pin_info:
            errors.append(f"{where}.pinInfoMap: not a non-empty object")
            continue
        ref = props.get("Designator")
        if not isinstance(ref, str) or not ref or ref in components:
            errors.append(f"{where}.props.Designator: missing, non-string, or duplicated")
            continue
        for key in ("Value", "Footprint"):
            if not isinstance(props.get(key), str):
                errors.append(f"{where}.props.{key}: not a string")
        pins: dict[str, dict[str, Any]] = {}
        for pin_key, info in pin_info.items():
            pwhere = f"{where}.pinInfoMap[{pin_key}]"
            if not isinstance(info, dict):
                errors.append(f"{pwhere}: not an object")
                continue
            number = info.get("number")
            name = info.get("name")
            net = info.get("net")
            if not isinstance(number, (str, int)) or not str(number):
                errors.append(f"{pwhere}.number: missing or empty")
                continue
            number = str(number)
            if str(pin_key) != number:
                errors.append(f"{pwhere}: key does not match number {number!r}")
            if not isinstance(name, str) or not name:
                errors.append(f"{pwhere}.name: missing or empty")
                continue
            if not isinstance(net, str):
                errors.append(f"{pwhere}.net: not a string")
                continue
            if number in pins:
                errors.append(f"{pwhere}: duplicate pin number")
                continue
            pins[number] = {"number": number, "name": name, "net": net}
        if not pins:
            errors.append(f"{where}: no usable pins")
            continue
        components[ref] = {"uid": uid, "value": props.get("Value"), "footprint": props.get("Footprint"), "pins": pins}
    return components, errors


def pin_net_map(components: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {
        f"{ref}.{number}": pdata["net"]
        for ref, comp in components.items()
        for number, pdata in comp["pins"].items()
    }


def value_state(value: str) -> str:
    normalized = value.strip().lower()
    if normalized in {"0r", "0", "closed", "installed", "short", "on"}:
        return "closed"
    if normalized in {"nc", "dnp", "dnf", "open", "not fitted", "no fit"}:
        return "open"
    return "unknown"


def reachable(
    starts: set[str],
    known_edges: dict[str, set[str]],
    unknown_edges: dict[str, set[str]],
) -> tuple[set[str], set[str]]:
    def walk(adjacency: dict[str, set[str]]) -> set[str]:
        seen = set(starts)
        queue = deque(starts)
        while queue:
            node = queue.popleft()
            for other in adjacency.get(node, ()):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        return seen

    known = walk(known_edges)
    combined = {key: set(values) for key, values in known_edges.items()}
    for key, values in unknown_edges.items():
        combined.setdefault(key, set()).update(values)
    possible = walk(combined)
    return known, possible


def outcome_for_open(
    components: dict[str, dict[str, Any]],
    expected: dict[str, Any],
    open_ref: str,
) -> dict[str, dict[str, str]]:
    roles = expected["pin_roles"]
    nets = pin_net_map(components)
    starts = {nets[p] for p, role in roles.items() if role == "source" and nets[p]}
    loads = {p: nets[p] for p, role in roles.items() if role == "load"}

    def edge(adjacency: dict[str, set[str]], left: str, right: str) -> None:
        if not left or not right or left == right:
            return
        adjacency.setdefault(left, set()).add(right)
        adjacency.setdefault(right, set()).add(left)

    states = expected.get("states", {})

    def graph(opened: str | None) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
        known_edges: dict[str, set[str]] = {}
        unknown_edges: dict[str, set[str]] = {}
        for ref, comp in components.items():
            if len(comp["pins"]) != 2 or ref == opened:
                continue
            pin_ids = [f"{ref}.{number}" for number in comp["pins"]]
            if ref in states:
                state = states[ref]
            elif ref.upper().startswith("JP"):
                state = value_state(comp["value"])
            else:
                state = "closed"
            if state == "closed":
                edge(known_edges, nets[pin_ids[0]], nets[pin_ids[1]])
            elif state == "unknown":
                edge(unknown_edges, nets[pin_ids[0]], nets[pin_ids[1]])
        for link in expected.get("conditional_links", []):
            left, right = link["from"], link["to"]
            if left.split(".")[0] != opened:
                edge(unknown_edges, nets[left], nets[right])
        return known_edges, unknown_edges

    # Baseline is measured with everything initially closed or in its declared
    # state.  Only the after graph removes open_ref.
    before_known_edges, before_unknown_edges = graph(None)
    after_known_edges, after_unknown_edges = graph(open_ref)
    before_known, before_possible = reachable(
        starts, before_known_edges, before_unknown_edges
    )
    after_known, after_possible = reachable(
        starts, after_known_edges, after_unknown_edges
    )
    row: dict[str, str] = {}
    for load, load_net in loads.items():
        if load_net not in before_possible:
            answer = "absent"
        elif load_net not in before_known:
            answer = "unknown"
        elif load_net in after_known:
            answer = "bypass"
        elif load_net in after_possible:
            answer = "unknown"
        else:
            answer = "series"
        row[load] = answer
    return {open_ref: row}


def validate_case(
    expected: Any, enet: Any, *, case_stem: str | None = None
) -> list[str]:
    errors: list[str] = []
    components, shape_errors = inspect_enet(enet)
    errors.extend(f"shape: {message}" for message in shape_errors)
    if shape_errors:
        return errors
    if not isinstance(expected, dict):
        return errors + ["expected: not an object"]
    if expected.get("schema") != CASE_SCHEMA:
        errors.append("expected.schema mismatch")
    case_id = expected.get("case_id")
    if not isinstance(case_id, str) or not re.fullmatch(r"case_\d{2}", case_id):
        errors.append("expected.case_id must be a neutral case_NN id")
    if case_stem is not None and case_id != case_stem:
        errors.append(f"expected.case_id does not match filename {case_stem!r}")
    if expected.get("netlist") != f"cases/{case_id}.enet":
        errors.append("expected.netlist is not the canonical input path")
    assessment = expected.get("assessment")
    if assessment not in ASSESSMENTS:
        errors.append("expected.assessment invalid")
    roles = expected.get("pin_roles")
    if not isinstance(roles, dict) or not roles:
        return errors + ["expected.pin_roles missing"]
    all_pins = {
        f"{ref}.{number}"
        for ref, comp in components.items()
        for number in comp["pins"]
    }
    if set(roles) != all_pins:
        errors.append("expected.pin_roles does not cover exactly every input pin")
    for pin_id, role in roles.items():
        if role not in ROLES:
            errors.append(f"pin_roles[{pin_id}]: invalid role {role!r}")

    source_pins = sorted(p for p, r in roles.items() if r == "source")
    load_pins = sorted(p for p, r in roles.items() if r == "load")
    protection_pins = sorted(p for p, r in roles.items() if r == "protection")
    ambiguous_pins = sorted(p for p, r in roles.items() if r == "ambiguous")
    if not load_pins:
        errors.append("no load pins")
    if not source_pins and not ambiguous_pins:
        errors.append("no source or explicitly ambiguous source candidate")
    if not protection_pins:
        errors.append("no protection pins")

    protection_parts = expected.get("protection_parts")
    if not isinstance(protection_parts, list) or not protection_parts:
        return errors + ["protection_parts missing"]
    if len(protection_parts) != len(set(protection_parts)):
        errors.append("duplicate protection part")
    for ref in protection_parts:
        comp = components.get(ref)
        if comp is None:
            errors.append(f"protection part {ref} missing")
            continue
        if len(comp["pins"]) != 2:
            errors.append(f"protection part {ref} must have exactly two pins")
        for number in comp["pins"]:
            if roles.get(f"{ref}.{number}") != "protection":
                errors.append(f"pin_roles[{ref}.{number}] must be protection")
    if set(protection_pairs := {p.split(".")[0] for p in protection_pins}) != set(protection_parts):
        errors.append("protection_parts and protection-role pins disagree")

    f_open = expected.get("f_open")
    if not isinstance(f_open, dict) or set(f_open) != set(protection_parts):
        errors.append("f_open keys must equal protection_parts")
    else:
        for ref, row in f_open.items():
            if not isinstance(row, dict) or set(row) != set(load_pins):
                errors.append(f"f_open[{ref}] must cover exactly all load pins")
                continue
            for load, answer in row.items():
                if answer not in OUTCOMES:
                    errors.append(f"f_open[{ref}][{load}]: invalid outcome {answer!r}")
        if assessment == "boundary":
            if not expected.get("boundary_reason") or not expected.get("review_codes"):
                errors.append("boundary case needs boundary_reason and review_codes")
            if any(answer != "reject" for row in f_open.values() for answer in row.values()):
                errors.append("boundary f_open must be explicitly reject")
            if expected.get("boundary_reason") == "multiple_sources" and len(source_pins) < 2:
                errors.append("multiple_sources boundary needs at least two source pins")
        elif assessment == "annotation_issue":
            if not ambiguous_pins or not expected.get("annotation_conflicts"):
                errors.append("annotation_issue needs ambiguous pins and annotation_conflicts")
            if not expected.get("review_codes"):
                errors.append("annotation_issue needs review_codes")
            if any(answer != "unknown" for row in f_open.values() for answer in row.values()):
                errors.append("annotation_issue f_open must be unknown")
        else:
            if not source_pins:
                errors.append("assessable case needs at least one source pin")
            oracle = {
                ref: outcome_for_open(components, expected, ref)
                for ref in protection_parts
            }
            for ref, row in f_open.items():
                actual = oracle.get(ref, {}).get(ref, {})
                if row != actual:
                    errors.append(
                        f"f_open[{ref}] disagrees with independent reachability oracle"
                    )

    states = expected.get("states", {})
    conditional_links = expected.get("conditional_links", [])
    if not isinstance(states, dict) or not isinstance(conditional_links, list):
        errors.append("states/conditional_links malformed")
    else:
        for ref, state in states.items():
            if state not in {"closed", "open", "unknown"}:
                errors.append(f"state of {ref} is invalid")
                continue
            comp = components.get(ref)
            if comp is None:
                errors.append(f"state names missing component {ref}")
                continue
            if len(comp["pins"]) == 2:
                derived = value_state(comp["value"])
                if state != derived:
                    errors.append(f"state of two-pin {ref} disagrees with Value")
            elif state != "unknown":
                errors.append(f"multi-pin {ref} cannot be assigned a known conduction state")
        seen_links: set[tuple[str, str]] = set()
        for link in conditional_links:
            if not isinstance(link, dict):
                errors.append("conditional link is not an object")
                continue
            left, right, state = link.get("from"), link.get("to"), link.get("state")
            if left not in all_pins or right not in all_pins or left == right:
                errors.append("conditional link endpoints must be two distinct input pins")
                continue
            if left.split(".")[0] != right.split(".")[0]:
                errors.append("conditional link endpoints must belong to one component")
            key = tuple(sorted((left, right)))
            if key in seen_links:
                errors.append("duplicate conditional link")
            seen_links.add(key)
            if state != "unknown":
                errors.append("conditional link cannot assert known conduction")
            if states.get(left.split(".")[0]) != "unknown":
                errors.append("conditional link component must have unknown state")
        for ref, comp in components.items():
            if len(comp["pins"]) > 2 and ref in states and not any(
                link.get("from", "").split(".")[0] == ref
                for link in conditional_links
                if isinstance(link, dict)
            ):
                errors.append(f"unknown multi-pin {ref} lacks a conditional link")
        for ref in components:
            if ref.upper().startswith("JP") and len(components[ref]["pins"]) == 2 and ref not in states:
                errors.append(f"jumper {ref} lacks an explicit population state")

    if "non_protection_opens" in expected:
        opens = expected["non_protection_opens"]
        if not isinstance(opens, list) or not opens:
            errors.append("non_protection_opens must be a non-empty list when present")
        else:
            for item in opens:
                if not isinstance(item, dict):
                    errors.append("non_protection_open is not an object")
                    continue
                ref = item.get("part")
                outcomes = item.get("outcomes")
                if ref in protection_parts or ref not in components:
                    errors.append(f"non-protection open part {ref!r} invalid")
                    continue
                if len(components[ref]["pins"]) != 2:
                    errors.append(f"non-protection open part {ref} must be two-pin")
                    continue
                if not isinstance(outcomes, dict) or set(outcomes) != set(load_pins):
                    errors.append(f"non_protection_opens[{ref}] must cover all loads")
                    continue
                oracle_row = outcome_for_open(components, expected, ref).get(ref, {})
                mapped = {
                    load: {
                        "series": "lost",
                        "bypass": "retained",
                        "absent": "absent",
                        "unknown": "unknown",
                    }.get(answer, answer)
                    for load, answer in oracle_row.items()
                }
                if outcomes != mapped:
                    errors.append(
                        f"non_protection_opens[{ref}] disagrees with independent reachability oracle"
                    )

    review_codes = expected.get("review_codes")
    if not isinstance(review_codes, list) or not all(isinstance(x, str) and x for x in review_codes):
        errors.append("review_codes must be a list of non-empty strings")
    elif assessment in {"pending", "annotation_issue", "boundary"} and not review_codes:
        errors.append(f"{assessment} must carry at least one review code")
    elif assessment == "normal" and review_codes:
        errors.append("normal case unexpectedly carries review codes")
    if assessment == "pending" and not expected.get("states"):
        errors.append("pending case needs explicit unresolved state")
    legal = expected.get("legal_exceptions", [])
    if not isinstance(legal, list):
        errors.append("legal_exceptions must be a list")
    else:
        if legal and assessment != "normal":
            errors.append("legal_exceptions belong to an explicitly normal case")
        for item in legal:
            if not isinstance(item, dict) or not item.get("code") or not isinstance(item.get("parts"), list):
                errors.append("legal_exception malformed")
                continue
            for ref in item["parts"]:
                if ref not in components:
                    errors.append(f"legal_exception names missing component {ref}")
    if not isinstance(expected.get("why"), str) or not expected["why"].strip():
        errors.append("expected.why must be non-empty")
    return errors


def topology_signature(enet: dict[str, Any]) -> str:
    components, _ = inspect_enet(enet)
    rows = []
    for ref in sorted(components):
        pins = tuple(
            sorted((fixnum, p["name"], p["net"]) for fixnum, p in components[ref]["pins"].items())
        )
        rows.append((ref, pins))
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def dataset_checks(
    items: list[dict[str, Any]],
) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    assessment_counts = Counter(item["expected"]["assessment"] for item in items)
    outcomes = Counter(
        answer
        for item in items
        for row in item["expected"]["f_open"].values()
        for answer in row.values()
    )
    topology_count = len({topology_signature(item["enet"]) for item in items})
    multi_pin_ics = sum(
        1
        for item in items
        for ref, comp in inspect_enet(item["enet"])[0].items()
        if ref.startswith("U") and len(comp["pins"]) >= 4
    )
    prefixes = sorted(
        {
            re.match(r"[A-Za-z]+", ref).group(0)
            for item in items
            for ref in item["expected"]["protection_parts"]
        }
    )
    legal_normal = sum(
        1
        for item in items
        if item["expected"]["assessment"] == "normal" and item["expected"].get("legal_exceptions")
    )
    non_protection_cases = sum(
        1 for item in items if item["expected"].get("non_protection_opens")
    )
    summary = {
        "assessments": dict(sorted(assessment_counts.items())),
        "f_open_outcomes": dict(sorted(outcomes.items())),
        "unique_topology_signatures": topology_count,
        "multi_pin_ic_instances": multi_pin_ics,
        "protection_designator_prefixes": prefixes,
        "normal_cases_with_legal_exceptions": legal_normal,
        "cases_with_non_protection_open": non_protection_cases,
    }
    if len(items) < 10:
        errors.append("dataset has fewer than ten cases")
    if set(assessment_counts) != set(ASSESSMENTS):
        errors.append("all four assessment classes must be present")
    if set(outcomes) != set(OUTCOMES):
        errors.append("f_open coverage must include series/bypass/absent/unknown/reject")
    if topology_count < 8:
        errors.append("too few distinct topologies; dataset is too template-like")
    if multi_pin_ics < 5:
        errors.append("too few multi-pin IC instances")
    if len(prefixes) < 2:
        errors.append("protection designators do not vary")
    if legal_normal < 2:
        errors.append("too few normal cases with legal exceptions")
    if non_protection_cases < 1:
        errors.append("no non-protection single-point impact")
    return errors, summary


def load_dataset(out: Path) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    errors: list[str] = []
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != MANIFEST_SCHEMA:
        errors.append("manifest schema mismatch")
    generator_path = Path(__file__).resolve()
    if manifest.get("generator_sha256") != sha256_file(generator_path):
        errors.append("generator sha256 differs from manifest")
    files = manifest.get("files")
    if not isinstance(files, list):
        return [], manifest, errors + ["manifest.files is not a list"]
    listed: set[str] = set()
    for row in files:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            errors.append("manifest file row malformed")
            continue
        rel = row["path"]
        if rel in listed:
            errors.append(f"manifest lists {rel} twice")
            continue
        listed.add(rel)
        candidates = [(out / rel).resolve()]
        if not any(p.is_file() and p.is_relative_to(out.resolve()) for p in candidates):
            errors.append(f"manifest file missing or escapes holdout: {rel}")
            continue
        fp = candidates[0]
        if row.get("bytes") != fp.stat().st_size or row.get("sha256") != sha256_file(fp):
            errors.append(f"manifest hash/bytes mismatch for {rel}")
    if "README.md" not in listed:
        errors.append("README.md not in manifest")

    items: list[dict[str, Any]] = []
    expected_files = sorted((out / "expected").glob("case_*.json"))
    for path in expected_files:
        try:
            expected = json.loads(path.read_text(encoding="utf-8"))
            rel_input = expected.get("netlist")
            if not isinstance(rel_input, str):
                raise ValueError("netlist is not a string")
            input_path = (out / rel_input).resolve()
            if not input_path.is_relative_to((out / "cases").resolve()):
                raise ValueError("netlist escapes cases/")
            enet = json.loads(input_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path.name}: cannot load input ({exc})")
            continue
        items.append(
            {
                "case_path": path,
                "expected": expected,
                "input_path": input_path,
                "enet": enet,
                "case_stem": path.stem,
            }
        )
        if f"expected/{path.name}" not in listed or f"cases/{path.stem}.enet" not in listed:
            errors.append(f"{path.stem}: sidecar/input not in manifest")

    listed_expected = {row["path"] for row in files if row.get("path", "").startswith("expected/")}
    listed_inputs = {row["path"] for row in files if row.get("path", "").startswith("cases/")}
    actual_expected = {f"expected/{p.name}" for p in expected_files}
    actual_inputs = {f"cases/{p.name}" for p in (out / "cases").glob("case_*.enet")}
    if listed_expected != actual_expected:
        errors.append("manifest expected set differs from disk")
    if listed_inputs != actual_inputs:
        errors.append("manifest input set differs from disk")

    for item in items:
        errors.extend(
            f"{item['case_stem']}: {message}"
            for message in validate_case(
                item["expected"], item["enet"], case_stem=item["case_stem"]
            )
        )
    if len(items) != manifest.get("case_count"):
        errors.append("manifest case_count differs from loaded cases")
    dataset_errors, summary = dataset_checks(items)
    errors.extend(f"dataset: {message}" for message in dataset_errors)
    if manifest.get("summary") != summary:
        errors.append("manifest summary differs from recomputed summary")
    return items, manifest, errors


def in_memory_mutations(items: list[dict[str, Any]], out: Path) -> list[dict[str, Any]]:
    """Require two causally relevant mutations to fail without touching disk."""

    by_id = {item["expected"]["case_id"]: item for item in items}
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    before_hashes = {
        row["path"]: sha256_file(out / row["path"]) for row in manifest["files"]
    }
    controls: list[dict[str, Any]] = []

    # Structure mutation: reroute one terminal of an installed bypass link.
    target = by_id["case_05"]
    mutated_enet = copy.deepcopy(target["enet"])
    changed_part = None
    for raw in mutated_enet["components"].values():
        props = raw["props"]
        if props.get("Designator", "").upper().startswith("JP"):
            raw["pinInfoMap"]["2"]["net"] = "GND"
            changed_part = props["Designator"]
            break
    if changed_part is None:
        raise RuntimeError("mutation fixture did not contain a jumper")
    target_errors = validate_case(
        target["expected"], mutated_enet, case_stem=target["case_stem"]
    )
    target_f_open_failed = any(error.startswith("f_open[") for error in target_errors)
    unrelated_failed: list[str] = []
    for item in items:
        if item["case_stem"] == target["case_stem"]:
            continue
        if validate_case(item["expected"], item["enet"], case_stem=item["case_stem"]):
            unrelated_failed.append(item["case_stem"])
    controls.append(
        {
            "id": "bypass_contact_reroute",
            "kind": "structure",
            "target": target["case_stem"],
            "change": f"in-memory {changed_part}.2 net rerouted away from the protected rail",
            "disk_written": False,
            "expected_failure": True,
            "observed_failure": bool(target_errors),
            "causal_f_open_failure": target_f_open_failed,
            "failure_count": len(target_errors),
            "unrelated_failed": unrelated_failed,
        }
    )

    # Answer mutation: change one otherwise-correct bypass answer in the sidecar.
    target = by_id["case_02"]
    mutated_expected = copy.deepcopy(target["expected"])
    ref = sorted(mutated_expected["f_open"])[0]
    load = sorted(mutated_expected["f_open"][ref])[0]
    changed_answer = {
        "series": "bypass",
        "bypass": "series",
        "absent": "series",
        "unknown": "series",
        "reject": "series",
    }[mutated_expected["f_open"][ref][load]]
    mutated_expected["f_open"][ref][load] = changed_answer
    target_errors = validate_case(
        mutated_expected, target["enet"], case_stem=target["case_stem"]
    )
    unrelated_failed = []
    for item in items:
        if item["case_stem"] == target["case_stem"]:
            continue
        if validate_case(item["expected"], item["enet"], case_stem=item["case_stem"]):
            unrelated_failed.append(item["case_stem"])
    controls.append(
        {
            "id": "answer_outcome_flip",
            "kind": "expected_answer",
            "target": target["case_stem"],
            "change": f"in-memory f_open[{ref}][{load}] changed to another enum value",
            "disk_written": False,
            "expected_failure": True,
            "observed_failure": bool(target_errors),
            "causal_f_open_failure": any(
                error.startswith("f_open[") for error in target_errors
            ),
            "failure_count": len(target_errors),
            "unrelated_failed": unrelated_failed,
        }
    )

    after_hashes = {
        row["path"]: sha256_file(out / row["path"]) for row in manifest["files"]
    }
    unchanged = before_hashes == after_hashes
    for control in controls:
        control["original_unchanged"] = unchanged
    return controls


def validate_dataset(out: Path) -> dict[str, Any]:
    items, manifest, errors = load_dataset(out)
    mutations = in_memory_mutations(items, out) if not errors else []
    if mutations:
        if not all(
            m["observed_failure"]
            and m["causal_f_open_failure"]
            and not m["unrelated_failed"]
            and m["original_unchanged"]
            for m in mutations
        ):
            errors.append("in-memory mutation control did not fail causally in isolation")
    else:
        errors.append("mutation controls were not run")

    summary = manifest.get("summary", {})
    checks = [
        "manifest_schema_and_sha256",
        "enet_shape_and_roundtrippable_fields",
        "pin_role_coverage_and_protection_mapping",
        "independent_reachability_oracle",
        "non_protection_single_open_oracle",
        "state_and_boundary_consistency",
        "dataset_diversity_and_coverage",
        "two_in_memory_causal_mutations",
    ]
    return {
        "schema": SELFCHECK_SCHEMA,
        "ok": not errors,
        "errors": errors,
        "case_count": len(items),
        "manifest_sha256": sha256_file(out / "manifest.json"),
        "summary": summary,
        "checks": checks,
        "mutations": mutations,
    }


def write_checksums(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    paths = [row["path"] for row in manifest["files"]]
    paths.extend(["manifest.json", "selfcheck.json"])
    if len(paths) != len(set(paths)):
        raise RuntimeError("duplicate path in checksum inventory")
    lines = [f"{sha256_file(out / rel)}  {rel}" for rel in sorted(paths)]
    write_text(out / "SHA256SUMS", "\n".join(lines) + "\n")


def verify_checksums(out: Path) -> tuple[dict[str, str], list[str]]:
    path = out / "SHA256SUMS"
    errors: list[str] = []
    result: dict[str, str] = {}
    if not path.is_file():
        return result, ["SHA256SUMS is missing"]
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        if not re.fullmatch(r"[0-9a-f]{64}  [^\r\n]+", line):
            errors.append("SHA256SUMS has a malformed line")
            continue
        digest, rel = line.split("  ", 1)
        candidate = (out / rel).resolve()
        if not candidate.is_relative_to(out.resolve()) or not candidate.is_file():
            errors.append(f"SHA256SUMS path missing or unsafe: {rel}")
            continue
        if rel in result:
            errors.append(f"SHA256SUMS duplicate: {rel}")
            continue
        result[rel] = digest
        if sha256_file(candidate) != digest:
            errors.append(f"SHA256SUMS mismatch: {rel}")
    return result, errors


def frozen_summary(out: Path) -> tuple[dict[str, Any], list[str]]:
    report = validate_dataset(out)
    errors = list(report["errors"])
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    expected_paths = {
        row["path"] for row in manifest["files"]
    } | {"manifest.json", "selfcheck.json"}
    checksum_entries, checksum_errors = verify_checksums(out)
    errors.extend(checksum_errors)
    if set(checksum_entries) != expected_paths:
        errors.append("SHA256SUMS inventory differs from the frozen file set")
    actual = {
        p.relative_to(out).as_posix()
        for p in out.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    if actual != expected_paths:
        errors.append("holdout has missing or unexpected frozen files")
    selfcheck_path = out / "selfcheck.json"
    if selfcheck_path.is_file():
        try:
            stored = json.loads(selfcheck_path.read_text(encoding="utf-8"))
            if stored != report:
                errors.append("selfcheck.json differs from recomputed selfcheck")
        except Exception as exc:
            errors.append(f"cannot read selfcheck.json ({exc})")
    else:
        errors.append("selfcheck.json is missing")
    checksum_path = out / "SHA256SUMS"
    summary = {
        "ok": not errors,
        "case_count": report["case_count"],
        "files_checked": len(checksum_entries),
        "summary": report["summary"],
        "manifest_sha256": report["manifest_sha256"],
        "sha256sums_sha256": sha256_file(checksum_path),
        "mutations": [
            {
                "kind": m["kind"],
                "target": m["target"],
                "observed_failure": m["observed_failure"],
                "causal_f_open_failure": m["causal_f_open_failure"],
                "unrelated_failed": m["unrelated_failed"],
                "original_unchanged": m["original_unchanged"],
            }
            for m in report["mutations"]
        ],
        "errors": errors,
    }
    return summary, errors


def build(out: Path, *, replace: bool = False) -> dict[str, Any]:
    if (out / "manifest.json").exists() and not replace:
        raise FileExistsError(
            f"{out} already has a frozen manifest; use check, or --replace before freezing"
        )
    out.mkdir(parents=True, exist_ok=True)
    (out / "cases").mkdir(exist_ok=True)
    (out / "expected").mkdir(exist_ok=True)
    authored = authored_cases()
    if len(authored) < 10:
        raise RuntimeError("fewer than ten authored cases")
    write_text(out / "README.md", READ_ME)
    for enet, expected in authored:
        case_id = expected["case_id"]
        write_json(out / "cases" / f"{case_id}.enet", enet)
        write_json(out / "expected" / f"{case_id}.json", expected)
    # The manifest is written only after these authored files and all semantic
    # checks pass in memory.
    items = []
    for enet, expected in authored:
        items.append(
            {
                "expected": expected,
                "enet": enet,
                "case_stem": expected["case_id"],
            }
        )
    dataset_errors, summary = dataset_checks(items)
    prefix_errors = [
        f"{expected['case_id']}: {message}"
        for enet, expected in authored
        for message in validate_case(expected, enet, case_stem=expected["case_id"])
    ]
    if dataset_errors or prefix_errors:
        raise RuntimeError("authored dataset invalid: " + "; ".join(dataset_errors + prefix_errors))

    base_files = [out / "README.md"]
    base_files.extend(out / "cases" / f"{expected['case_id']}.enet" for _, expected in authored)
    base_files.extend(out / "expected" / f"{expected['case_id']}.json" for _, expected in authored)
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "holdout_schema": CASE_SCHEMA,
        "generator": GENERATOR_REL,
        "generator_sha256": sha256_file(Path(__file__).resolve()),
        "case_count": len(authored),
        "summary": summary,
        "files": [
            {
                "path": path.relative_to(out).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in sorted(base_files, key=lambda p: p.relative_to(out).as_posix())
        ],
    }
    write_json(out / "manifest.json", manifest)
    report = validate_dataset(out)
    if not report["ok"]:
        raise RuntimeError("dataset selfcheck failed: " + "; ".join(report["errors"]))
    write_json(out / "selfcheck.json", report)
    write_checksums(out)
    summary_out, final_errors = frozen_summary(out)
    if final_errors:
        raise RuntimeError("frozen verification failed: " + "; ".join(final_errors))
    return summary_out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "check"))
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="holdout directory (default: evidence/power_m1/holdout)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="with build, overwrite this dataset's known frozen files",
    )
    args = parser.parse_args(argv)
    out = args.out.resolve()
    try:
        if args.command == "build":
            summary = build(out, replace=args.replace)
        else:
            summary, errors = frozen_summary(out)
            if errors:
                summary["ok"] = False
        print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
        return 0 if summary["ok"] else 1
    except Exception as exc:
        print(f"review_power_m1_holdout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
