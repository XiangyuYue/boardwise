"""676-5：核/外围的两条洞——「有件没被绑角色」与「空壳件当 IC 核心」。

来源 `evidence/676/DESIGN.md` §1 #9/#10（626A-03、626A-01，CHANGED：由静默变点名，
仍不绑角色、不发义务）与 #20–#22（624B-03/04、625B-06：空壳件当 IC 核心）。

口径（本批裁决，记在 `evidence/676e/REPORT.md`）：

* 一个三脚以上的件落在核心脚网上时，**绑角色就会改图**（`ROLES` 是 098/053 §3 的
  承诺，新词是第二套词汇），而拒绝一切多脚件又会误杀合法读数（626A-03 自己的四脚
  插座夹具就是 `ok=True`）。所以判据层给的是**具名事实**：它落在哪几张核心脚网上、
  几脚、行里写了什么器件、以及「本表没有角色、本语法也不发义务」。
* 核心行的器件身份必须被读出来：一个只有 `symbolRef` 的行**没有器件名**，这句话要
  写进证据；五行全空的行是**空壳**，`facts-missing` 拒绝并点名两个可写的地方。

夹具沿用 `test_098_ic_periphery.py` 的构造器（岳样板与符号库）。
"""

from __future__ import annotations

import hashlib
import json

import test_098_ic_periphery as t098

from boardwise.core.circuitspec import SpecPart
from boardwise.engines.grammar import mixed_island


# --------------------------------------------------------------- fixtures


def _island(parts: list[dict], nets: list[dict], core: str, part_ids: list[str]):
    circuit = t098.circuit(parts, nets)
    presentation = t098.presentation(modules=[
        {
            "id": "island",
            "parts": list(part_ids),
            "role": "the island",
            "grammarRef": "ic-periphery",
            "core": core,
        }
    ])
    return circuit, presentation


def _three_pin_device(symbol: str, value: str):
    """核心 + 去耦电容 + 一个挂在核心脚网上的三脚件（P6 / P6b 的形状）。

    该件三只脚分别落在核心的信号脚网与地网上——正是「臂集只数提到的脚」把它
    挡在门外的形状：它既不是 bridge（三脚），也不是 shunt（三脚），更不是 stray
    （它确实碰核心的脚网）。
    """
    return _island(
        [t098.part("U1", "SOIC-16-CORE", "CH340G"),
         t098.part("C3", "C0402", "100nF"),
         t098.part("Q1", symbol, value)],
        [
            t098.net("VCC", "power", ["U1.16", "C3.1"]),
            t098.net("GND", "gnd", ["U1.1", "C3.2", "Q1.2"]),
            t098.net("XI", "signal", ["U1.4", "Q1.1"]),
            t098.net("XO", "signal", ["U1.5", "Q1.3"]),
        ],
        "U1",
        ["U1", "C3", "Q1"],
    )


def _unnamed_core():
    """核心只有 `symbolRef`：有符号可画，没有器件名。"""
    return _island(
        [t098.part("U3", "SOIC-8-CORE", ""),
         t098.part("C3", "C0402", "100nF")],
        [
            t098.net("VCC", "power", ["U3.8", "C3.1"]),
            t098.net("GND", "gnd", ["U3.4", "C3.2"]),
            t098.net("XI", "signal", ["U3.1"]),
        ],
        "U3",
        ["U3", "C3"],
    )


def _named_core():
    """反例：器件名写出来的核心，不许被说成空壳/未命名。"""
    return _island(
        [t098.part("U2", "SOIC-8-CORE", "LM358"),
         t098.part("C3", "C0402", "100nF")],
        [
            t098.net("VCC", "power", ["U2.8", "C3.1"]),
            t098.net("GND", "gnd", ["U2.4", "C3.2"]),
            t098.net("XI", "signal", ["U2.1"]),
        ],
        "U2",
        ["U2", "C3"],
    )


def _shell_core():
    """核心行只剩 id 与脚：五行身份字段全空（内存构造，解析路径进不来）。"""
    circuit, presentation = _island(
        [t098.part("U9", "PLACEHOLDER", ""),
         t098.part("C3", "C0402", "100nF")],
        [
            t098.net("VCC", "power", ["U9.1", "C3.1"]),
            t098.net("GND", "gnd", ["U9.2", "C3.2"]),
            t098.net("XI", "signal", ["U9.3"]),
        ],
        "U9",
        ["U9", "C3"],
    )
    circuit.parts[0] = SpecPart(id="U9")
    return circuit, presentation


def _second_multi_pin_off_the_core():
    """反例：多脚件两只脚都在**非核心**的网之间，不该被点名成「核心脚网上的件」。"""
    return _island(
        [t098.part("U1", "SOIC-16-CORE", "CH340G"),
         t098.part("C3", "C0402", "100nF"),
         t098.part("K1", "SOT23-3-NMOS", "SI2302")],
        [
            t098.net("VCC", "power", ["U1.16", "C3.1"]),
            t098.net("GND", "gnd", ["U1.1", "C3.2"]),
            t098.net("XI", "signal", ["U1.4"]),
            t098.net("N1", "signal", ["K1.1"]),
            t098.net("N2", "signal", ["K1.2"]),
            t098.net("N3", "signal", ["K1.3"]),
        ],
        "U1",
        ["U1", "C3", "K1"],
    )


def _mixed_branch_without_a_return():
    """mixed-island：核心不坐任何 power/gnd，二端件挂真实 GND（626A-01 的形状）。"""
    return _island(
        [t098.part("U1", "SOIC-16-CORE", "CH340G"),
         t098.part("C1", "C0402", "100nF")],
        [
            t098.net("XI", "signal", ["U1.4", "C1.1"]),
            t098.net("XO", "signal", ["U1.5"]),
            t098.net("SIG2", "signal", ["U1.6"]),
            t098.net("SIG3", "signal", ["U1.7"]),
            t098.net("GND", "gnd", ["C1.2"]),
        ],
        "U1",
        ["U1", "C1"],
    )


# ---------------------------------------------------------------- helpers


def _text(result) -> str:
    return " ".join(item.evidence for item in result.bindings)


def _structure(result) -> dict:
    """roles + constraints + obligations + ok：编译器读的那部分（几何的入口）。"""
    return {
        "ok": result.ok,
        "roles": sorted((b.role, b.part_id) for b in result.bindings),
        "constraints": sorted(
            (c.kind, c.subject, c.object) for c in result.constraints
        ),
        "obligations": sorted((o.kind, tuple(o.nets)) for o in result.obligations),
    }


def _digest(result) -> str:
    text = json.dumps(_structure(result), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ==================================================== 626A-03 / 626A-01
# 三脚以上的件落在核心脚网上：不绑角色（不改图），但必须被写出来。


def test_p6_and_p6b_bind_the_same_roles_and_never_bind_the_three_pin_part():
    """同一块岛只换三脚件的器件（NMOS / BJT）：roles/constraints/obligations 逐字相同。

    626A-03 的台账读数就是这个：两份图纸的 `roles` 逐字相同，那个三脚件在角色表里
    零出现。本钉住「读数没变」——判据层的具名不改绑定，所以两份仍逐字相同。
    """
    p6 = t098.bind(*_three_pin_device("SOT23-3-NMOS", "SI2302"))
    p6b = t098.bind(*_three_pin_device("SOT23-3-BJT", "MMBT3904"))

    assert p6.ok is True and p6b.ok is True
    assert _structure(p6) == _structure(p6b)
    assert _digest(p6) == _digest(p6b) == "f1d55c4fcf91c99f"
    assert [pair for pair in _structure(p6)["roles"] if pair[1] == "Q1"] == []
    assert _structure(p6)["roles"] == [
        ("core", "U1"), ("gnd", "GND"), ("rail", "VCC"), ("shunt", "C3"),
    ]


def test_the_unbound_three_pin_part_is_named_with_its_pins_nets_and_device():
    """Q1 必须被写成一条可读事实：几脚、落在哪、行里写了什么器件、为什么没角色。"""
    result = t098.bind(*_three_pin_device("SOT23-3-NMOS", "SI2302"))
    text = _text(result)

    assert "a multi-pin part on a core pin net with no role here" in text, text
    assert "Q1 (3 stated pins: 1→XI, 2→GND, 3→XO" in text, text
    assert "sits on the core pin net(s) GND, XI, XO" in text, text
    assert "no role in this grammar's table" in text, text
    assert "(core, bridge, shunt, rail, gnd, out)" in text, text
    assert "symbolRef='SOT23-3-NMOS', Value='SI2302'" in text, text


def test_the_unbound_part_says_it_gets_no_role_and_no_obligation():
    """626A-01 的另一半：点名之后仍「不发义务」，这句话必须自己说出来。"""
    result = t098.bind(*_three_pin_device("SOT23-3-NMOS", "SI2302"))
    text = _text(result)

    assert "this grammar binds no role and states no obligation for it" in text, text
    # 义务只有两条（rail 的 owned-branch 与 gnd 的 uniform-gnd），没有为 Q1 新造一条。
    assert sorted(o.kind for o in result.obligations) == ["owned-branch", "uniform-gnd"]


def test_a_multi_pin_part_off_the_core_nets_is_not_named_that_way():
    """反例：K1 三只脚都在自己的信号网上，不碰核心脚网——不是这条事实的对象。"""
    result = t098.bind(*_second_multi_pin_off_the_core())

    assert result.ok is True
    assert "a multi-pin part on a core pin net with no role here" not in _text(result)


def test_a_two_terminal_branch_left_unplaced_says_it_gets_no_obligation_either():
    """626A-01 的二端件形态：点名句里必须有「不发义务」这半句。"""
    result = mixed_island.MixedIslandGrammar(t098.library()).bind(
        *_mixed_branch_without_a_return()
    )

    assert result.ok is True
    text = _text(result)
    assert "this core does not sit on" in text, text
    assert "it binds no role and states no obligation for this part either" in text, text


# ============================================ 624B-03/04、625B-06
# 空壳件当 IC 核心：核心行的器件身份必须被读出来。


def test_a_core_row_that_names_no_device_is_named_as_such():
    """只有 `symbolRef` 的核心：可画，但没有器件名——这句话不能静默。"""
    result = t098.bind(*_unnamed_core())
    text = _text(result)

    assert result.ok is True
    assert "the core row names no device" in text, text
    assert "symbolRef='SOIC-8-CORE' is the only identity field it states" in text, text
    assert "Value, mpn, lcsc and params are all empty" in text, text
    assert "what this island is arranged around is not stated" in text, text


def test_a_core_row_with_a_device_name_is_printed_and_not_called_a_shell():
    """反例：器件名写出来的核心只印它写了什么，不许被说成空壳/未命名。"""
    result = t098.bind(*_named_core())
    text = _text(result)

    assert result.ok is True
    assert "the core row as written: symbolRef='SOIC-8-CORE', Value='LM358'" in text, text
    assert "empty shell" not in text, text
    assert "names no device" not in text, text


def test_an_empty_shell_core_is_refused_with_the_fields_and_the_two_places():
    """五行全空的核心：`facts-missing`，引字段、指两个可写处，不许当真 IC 画下去。"""
    result = t098.bind(*_shell_core())

    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.category == "facts-missing"
    assert failure.subject == "U9"
    assert "states nothing about the device it is" in failure.detail, failure.detail
    assert "symbolRef, Value, mpn, lcsc and params are all empty" in failure.detail
    assert "an empty shell" in failure.detail
    assert "is not the same statement as 'the device is a plain IC'" in failure.detail
    assert "modules[island].core" in failure.action, failure.action
    # 拒绝发生在绑定之前：没有角色、没有约束、没有义务可以被当成真话。
    assert result.bindings == ()


def test_mixed_island_reads_the_same_core_row_the_same_way():
    """同一支：mixed-island 只翻两个策略开关，核心行的读数必须逐字相同。"""
    mixed = mixed_island.MixedIslandGrammar(t098.library())
    shell_failure = mixed.bind(*_shell_core()).failures[0]
    parent_failure = t098.bind(*_shell_core()).failures[0]

    assert (shell_failure.category, shell_failure.subject) == (
        parent_failure.category, parent_failure.subject
    )
    assert shell_failure.detail == parent_failure.detail
    assert "names no device" in _text(mixed.bind(*_unnamed_core()))
