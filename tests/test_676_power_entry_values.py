"""676-4：`power-entry` 的保险丝额定与 `symbolRef`/`params`（631A-06 / 630A-06 / 630A-07）。

三条洞的实测（`evidence/676/DESIGN.md` §1 第 13/14/15 行）：

* `631A-06` —— 入口链上的串联件只被读成**拓扑**：`_entry_chain` 找到它、证据里说
  「the declared entrance is behind … in series」，然后**没有任何额定判据**。把保险
  丝的 Value 从 `1A` 改成 `100A`、改成 `banana`、清空，12 条绑定与判据输出逐字节
  相同（`ok=True failures=0`，digest `fc19e08324bc3ddb`）；
* `630A-06` / `630A-07` —— `symbolRef` 与 `params` 在判据面**零引用**：支路件换型号、
  `params` 写了 `Voltage Rating: 6.3V`，判据仍说「Value 里没有耐压」。

本批落的判据（照 `voltage_divider.py` / `_rating_failures` 的同一条链，不另造）：

* **保险丝**：入口链上的串联件（`_entry_chain` 已经找到的那一只）按自身字段读**额定
  电流**（Value → params → symbolRef，走同一个 `read_value_quantity`），合同
  `rails[].continuousCurrent` 读**负载电流**；
  - 合同没给容差 → 只报 `I_fuse` / `I_load` / 余量，句子具名「no declared tolerance,
    so not judged」——不发明降额系数（岳的裁决 ①）；
  - 合同给了容差（`decisions[<位号>].value` = `±10%` 或一个安培值）且额定低于负载超过
    它 → `circuit-invalid`；
  - 额定读不出 → `facts-missing` 引原文点名位号，但**只有合同真的提出电流要求时**才
    判红（岳的裁决 ②）；合同什么都没说时绑定逐字节不变（095 的规则）。
* **`symbolRef`/`params`**：只在判据真的需要那个数时读（电容的耐压、保险丝的额定），
  读到就用、并在句子里说清是哪个字段答的；**不拿符号名当器件种类**——种类仍由 Value
  决定，符号名不是器件类别（053 §6）。

「改不了图」由最后两条钉住：候选数与 `geometrySha256` 是字面量。
"""

from __future__ import annotations

import pytest

import test_088_power_entry as pe

from boardwise.core import designintent as di
from boardwise.engines import grammar
from boardwise.engines.grammar import base

RAIL = pe.RAIL            # +24V，088 样板的输入轨
ENTRANCE = "VIN_IN"       # 声明了入口的网
VIN = "VIN"               # 保险丝之后、支路所在的网
GND = pe.GND

#: 一条**判得动**的支路：电容 + 耐压，24 V 母线上 50 V 足够，于是保险丝是唯一变量。
GOOD_SHUNT = "100n/50V"
GOOD_SHUNT_SYMBOL = "CAP-TH_BD10.0-P5.00"


# --------------------------------------------------------------------- 夹具


def _part(part_id: str, symbol: str, value: str = "", **extra) -> dict:
    row = pe.part(part_id, symbol, value)
    row.update(extra)
    return row


def chain(*, fuse_value: str = "1A", fuse_symbol: str = "Fuse-1206",
          fuse_params: dict | None = None, series_id: str = "F1") -> object:
    """`J1 → F1 → VIN → {C1}`：保险丝串在声明入口与支路之间。"""
    fuse = _part(series_id, fuse_symbol, fuse_value)
    if fuse_params is not None:
        fuse["params"] = dict(fuse_params)
    return pe.circuit(
        [
            pe.part("J1", "XT30PW-M", "XT30"),
            fuse,
            _part("C1", GOOD_SHUNT_SYMBOL, GOOD_SHUNT),
        ],
        [
            pe.net(ENTRANCE, "power", ["J1.1", f"{series_id}.1"]),
            pe.net(VIN, "power", [f"{series_id}.2", "C1.1"]),
            pe.net(GND, "gnd", ["J1.2", "C1.2"]),
        ],
        interfaces=[{"net": ENTRANCE, "direction": "input", "role": "rail",
                     "part": "J1", "provenance": pe.PROV}],
    )


def plain(*, shunt_value: str = "330uF", shunt_symbol: str = GOOD_SHUNT_SYMBOL,
          shunt_params: dict | None = None) -> object:
    """没有串联件的入口：支路直接挂在声明轨上（保持 symbolRef/params 是唯一变量）。"""
    shunt = _part("C115", shunt_symbol, shunt_value)
    if shunt_params is not None:
        shunt["params"] = dict(shunt_params)
    return pe.circuit(
        [
            pe.part("J1", "XT30PW-M", "XT30"),
            shunt,
        ],
        [
            pe.net(RAIL, "power", ["J1.1", "C115.1"]),
            pe.net(GND, "gnd", ["J1.2", "C115.2"]),
        ],
        interfaces=[{"net": RAIL, "direction": "input", "role": "rail",
                     "part": "J1", "provenance": pe.PROV}],
    )


def contract(*, net: str = VIN, volts=24.0, current="2A", tolerance=None,
             subject: str = "F1"):
    """只有本判据要读的那几格：轨的电压/负载电流、以及保险丝的容差决策。"""
    row = {"net": net, "provenance": "user_stated"}
    if volts is not None:
        row["voltage"] = f"{volts:g}V"
    if current is not None:
        row["continuousCurrent"] = current
    body: dict = {
        "intentVersion": di.INTENT_VERSION,
        "requirements": {"rails": [row]},
    }
    if tolerance is not None:
        body["decisions"] = [{
            "subject": subject,
            "decision": "the fuse is sized for the load this rail declares",
            "value": tolerance,
            "provenance": "user_stated",
        }]
    return di.IntentSource(document=di.DesignIntent.from_dict(body), path="<mem>")


def bind(spec, *, intent=None, presentation=None, rail: str = ENTRANCE):
    page = presentation or pe.inlet_presentation(rail=rail)
    return grammar.grammar_for("power-entry").bind(spec, page, intent=intent)


def evidence(result) -> str:
    return " ".join(item.evidence for item in result.bindings)


def failure_for(result, subject: str):
    return next((item for item in result.failures if item.subject == subject), None)


def refused(result) -> str:
    """The failures as one line — the message an `assert ok` failure shows."""
    return " | ".join(
        f"{item.category} {item.subject}: {item.detail}" for item in result.failures
    )


# --------------------------------------------------- 631A-06：保险丝额定进判据


def test_the_fuse_rating_is_reported_against_the_load_and_not_judged_without_tolerance():
    """合同有负载、没容差：三个数都报出来，并具名「没有声明容差，所以不判」。"""
    result = bind(chain(fuse_value="1A"), intent=contract(current="2A"))
    assert result.ok, refused(result)
    text = evidence(result)
    assert "I_fuse=1 A" in text, text
    assert "I_load=2 A" in text, text
    assert "margin=-1 A" in text, text
    assert "no declared tolerance, so not judged" in text, text
    # 无容差时**不许**判红：这是岳的裁决 ①，不是「查不了就当通过」——
    # 句子已经把三个数与「不判」的理由写进证据，读者看得到它没有被判过。
    assert not result.failures, refused(result)


def test_a_fuse_below_the_load_outside_a_declared_tolerance_is_refused():
    """`1A` 的保险丝带 `2A` 的负载，合同容差 ±10%（=0.2 A）：超差即红。"""
    result = bind(chain(fuse_value="1A"),
                  intent=contract(current="2A", tolerance="±10%"))
    assert not result.ok, refused(result)
    failure = failure_for(result, "F1")
    assert failure is not None, refused(result)
    assert failure.category == base.FAILURE_CIRCUIT_INVALID, failure.category
    assert "1 A" in failure.detail and "2 A" in failure.detail, failure.detail
    assert "0.2" in failure.detail, failure.detail
    assert "±10%" in failure.detail, failure.detail


def test_a_fuse_rated_above_the_load_is_not_refused():
    """反例：额定充足不报红（5 A 带 2 A，容差 ±10%）。"""
    result = bind(chain(fuse_value="5A"),
                  intent=contract(current="2A", tolerance="±10%"))
    assert result.ok, refused(result)
    assert "within the declared tolerance" in evidence(result), evidence(result)


def test_a_fuse_at_the_load_passes_under_a_declared_tolerance():
    """反例：余量为 0 也是「够」（`rating >= load`，不发明 1.25× 降额）。"""
    result = bind(chain(fuse_value="2A"),
                  intent=contract(current="2A", tolerance="±10%"))
    assert result.ok, refused(result)


def test_a_tolerance_stated_in_amperes_is_read_as_an_allowance():
    """容差也可以是一个安培值：0.5 A 的允许缺口。"""
    short = bind(chain(fuse_value="1A"),
                 intent=contract(current="2A", tolerance="0.5A"))
    assert not short.ok, refused(short)
    assert "0.5" in failure_for(short, "F1").detail
    inside = bind(chain(fuse_value="1.6A"),
                  intent=contract(current="2A", tolerance="0.5A"))
    assert inside.ok, refused(inside)


def test_a_fuse_with_no_readable_rating_is_facts_missing_and_quotes_the_field():
    """`banana` 不是额定：查不了就红，并且逐字引原文（大写在 630A-06 之前是静默）。"""
    result = bind(chain(fuse_value="banana"),
                  intent=contract(current="2A"))
    assert not result.ok, refused(result)
    failure = failure_for(result, "F1")
    assert failure is not None, refused(result)
    assert failure.category == base.FAILURE_FACTS_MISSING, failure.category
    assert "banana" in failure.detail, failure.detail
    assert "Fuse-1206" in failure.detail, failure.detail
    assert failure.action, "facts-missing 必须说清往哪写"


def test_the_rating_is_read_from_params_when_the_value_states_none():
    """630A-07：`params` 参与判据——`Current Rating: 1A` 就是额定。"""
    result = bind(chain(fuse_value="", fuse_params={"Current Rating": "1A"}),
                  intent=contract(current="2A"))
    assert result.ok, refused(result)
    text = evidence(result)
    assert "params['Current Rating']" in text, text
    assert "I_fuse=1 A" in text, text


def test_the_rating_is_read_from_the_symbol_name_when_nothing_else_states_it():
    """630A-06：`symbolRef` 参与判据——但它是被**解析**出来的数，不是名字本身。"""
    result = bind(chain(fuse_value="", fuse_symbol="Fuse-1206-2A"),
                  intent=contract(current="2A", tolerance="±10%"))
    assert result.ok, refused(result)
    text = evidence(result)
    assert "I_fuse=2 A" in text, text
    assert "symbolRef 'Fuse-1206-2A'" in text, text


def test_a_missing_rating_is_not_judged_when_the_contract_asks_for_no_current():
    """裁决 ②：合同没对这条链提出电流要求时，不因为读不出额定就判红。"""
    result = bind(chain(fuse_value="banana"),
                  intent=contract(current=None))
    assert result.ok, refused(result)
    text = evidence(result)
    assert "states no current this build can read" in text, text
    assert "states no continuousCurrent" in text, text
    assert not result.failures, refused(result)


def test_with_no_contract_at_all_the_binding_is_what_it_was():
    """095 的硬规则：没有合同的绑定逐字节不变，连一句提示都不加。"""
    result = bind(chain(fuse_value="1A"), intent=None)
    assert result.ok, refused(result)
    text = evidence(result)
    assert "entry chain" in text, text
    assert "fuse" not in text.casefold(), text


def test_an_unreadable_declared_current_is_quoted_not_assumed():
    result = bind(chain(fuse_value="1A"),
                  intent=contract(current="two amps"))
    assert result.ok, refused(result)
    text = evidence(result)
    assert "two amps" in text, text
    assert "cannot read" in text, text


def test_a_series_element_that_is_not_a_fuse_is_not_lectured_about_one():
    """反二极管假阳：串联件是肖特基时，合同写了电流也不该冒出一句保险丝的话。"""
    result = bind(chain(fuse_value="SS34", fuse_symbol="Diode_SMA"),
                  intent=contract(current="2A", tolerance="±10%"))
    assert result.ok, refused(result)
    assert "fuse" not in evidence(result).casefold(), evidence(result)


# ----------------------------------- 630A-06 / 630A-07：symbolRef 与 params


def test_a_capacitor_rating_in_params_is_judged():
    """`params` 写了耐压，判据就读它、并用它判：6.3 V 电解在 24 V 母线上。"""
    result = bind(plain(shunt_value="330uF",
                        shunt_params={"Voltage Rating": "6.3V"}),
                  intent=contract(net=RAIL, current=None),
                  rail=RAIL)
    assert not result.ok, refused(result)
    failure = failure_for(result, "C115")
    assert failure.category == base.FAILURE_CIRCUIT_INVALID, failure.detail
    assert "6.3" in failure.detail and "24" in failure.detail, failure.detail
    assert "params['Voltage Rating']" in failure.detail, failure.detail


def test_a_capacitor_rating_in_the_symbol_name_is_judged():
    result = bind(plain(shunt_value="330uF", shunt_symbol="CAP-6.3V"),
                  intent=contract(net=RAIL, current=None),
                  rail=RAIL)
    assert not result.ok, refused(result)
    failure = failure_for(result, "C115")
    assert failure.category == base.FAILURE_CIRCUIT_INVALID, failure.detail
    assert "symbolRef 'CAP-6.3V'" in failure.detail, failure.detail


def test_a_capacitor_with_no_rating_anywhere_names_every_field_it_read():
    """读不到不是静默：句子要把读过的字段都摆出来。"""
    result = bind(plain(shunt_value="330uF"),
                  intent=contract(net=RAIL, current=None),
                  rail=RAIL)
    assert not result.ok, refused(result)
    failure = failure_for(result, "C115")
    assert failure.category == base.FAILURE_FACTS_MISSING, failure.detail
    assert "no voltage rating" in failure.detail, failure.detail
    assert GOOD_SHUNT_SYMBOL in failure.detail, failure.detail


def test_a_symbol_name_is_not_a_device_kind():
    """630A-06 的另一半：符号名说 `CAP-…` 也不把料号件判成电容。

    器件种类仍由 Value 决定（053 §6：符号名不是器件类别），所以 `SMCJ28CA` 这种
    料号 + 一个带电压的电容符号，答案还是「Value 里既没容值也没电压」，不是
    「这是一只电容、耐压 35 V」。
    """
    result = bind(plain(shunt_value="SMCJ28CA", shunt_symbol="CAP-35V"),
                  intent=contract(net=RAIL, current=None),
                  rail=RAIL)
    assert not result.ok, refused(result)
    failure = failure_for(result, "C115")
    assert failure.category == base.FAILURE_FACTS_MISSING, failure.detail
    assert "states neither a capacitance nor a voltage" in failure.detail, failure.detail
    assert "is a capacitor" not in failure.detail, failure.detail


# --------------------------------------------------------------- 不改图（硬约束）


#: 判据改动的「不改图」读数：5 个候选，几何摘要与候选 0 的落位是字面量。
#: 同一夹具在基线文件（`power_entry.py` 改动前，SHA-256 77a5756…）上跑出的
#: 五个 `geometrySha256` 与这里逐个相同（`.tmp_676d/geometry_before.txt`），
#: 所以它们是「判据改了、图没动」的锚，而不是随手抄下来的当前值。
CANDIDATES = 5
GEOMETRY = (
    "36ba07c2b896899b3f703dae0ae9e8cb7f8ee672f5a4b97b8b300dde9d045299",
    "6601412776a58e5b9ef30c7601178bc0f5e81ae93837e2625a44762b0c16a961",
    "b2664989aeab7ad954a587204083a54bef094e0bc034fe5cd688f0cfb700f646",
    "5c67e887018f3213900b202d2fa709105f2e1a1754dc62a0ef16523f5d5c2903",
    "f44cd50e851b7c482c63364b13fb6af1315d0202f35ac98dcf04bf6e0a41bd70",
)
PLACEMENTS = [("C1", -140.0, 0.0, 0.0), ("F1", 10.0, -110.0, 0.0),
              ("J1", 0.0, 0.0, 0.0)]


def draw_chain():
    """同一形状，但用 088 库里的符号（编译需要 profile）。"""
    return pe.circuit(
        [
            pe.part("J1", "XT30PW-M", "XT30"),
            pe.part("F1", "R0402", "5A"),
            pe.part("C1", "C0402", "100n"),
        ],
        [
            pe.net(ENTRANCE, "power", ["J1.1", "F1.1"]),
            pe.net(VIN, "power", ["F1.2", "C1.1"]),
            pe.net(GND, "gnd", ["J1.2", "C1.2"]),
        ],
        interfaces=[{"net": ENTRANCE, "direction": "input", "role": "rail",
                     "part": "J1", "provenance": pe.PROV}],
    )


def test_the_judgement_changes_no_candidate_and_no_coordinate():
    result = pe.compile_module(draw_chain(),
                               pe.inlet_presentation(rail=ENTRANCE))
    assert result.ok, refused(result)
    assert len(result.candidates) == CANDIDATES, len(result.candidates)
    payloads = [plan.to_jsonable() for plan in result.candidates]
    assert tuple(item["geometrySha256"] for item in payloads) == GEOMETRY
    first = payloads[0]
    assert [(part["partId"], part["x"], part["y"], part["rotation"])
            for part in first["parts"]] == PLACEMENTS, first["parts"]


def test_the_pinned_drawing_is_the_one_the_probe_compiled():
    """钉住的是同一份夹具：判据侧的链与画图侧的链除符号名外逐项相同。"""
    judged = chain()
    drawn = draw_chain()
    assert [part.value for part in judged.parts] == [
        "XT30", "1A", GOOD_SHUNT
    ]
    assert [part.value for part in drawn.parts] == ["XT30", "5A", "100n"]
    assert [net.members for net in judged.nets] == [
        ["J1.1", "F1.1"], ["F1.2", "C1.1"], ["J1.2", "C1.2"]
    ]
    assert [net.members for net in drawn.nets] == [
        ["J1.1", "F1.1"], ["F1.2", "C1.1"], ["J1.2", "C1.2"]
    ]


