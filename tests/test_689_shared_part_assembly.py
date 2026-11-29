"""689b — 声明共享件的**承属**由语法绑定决定，而不是 `modules[]` 文档顺序。

689 把「声明共享件页上只画一份」做出来了（剪枝是因果项：关掉它回
`[dangling-wire-end] segments[0]: its end (190, 680) lands on nothing`），承属规则
却是「`modules[]` 里第一个列出它的模块」。派单点名的方向（`pwr, sense`）因此撞墙：

    [facts-missing] modules[sense]: module 'sense' (grammar 'voltage-divider')
    could not be drawn: no net of class 'power': the top of a divider is a supply
    rail, and the grammar has to be told which net that is

原因：`sense` 的供电网 `VIN` 唯一成员是 `R1.1`，`R1` 承属 `pwr` 后被剪掉，分压器
失去上臂。689b 的规则是：

    承属 = 多个持有者中**自己的语法把这个件绑定到某个角色**的那个（按 `modules[]`
    顺序取第一个绑定的）；都不绑定、或多于一个绑定 → 退回 `modules[]` 顺序第一个。

证据（`.tmp_689b/probe_bindings.py`，读每个模块自己的 `CompileResult.grammar.bindings`）：

| 模块 | 语法绑定 | 绑定 `R1`？ |
|---|---|---|
| `pwr`（LDO） | `core=U1, in=VIN, out=3V3, gnd=GND, in_caps=C1, out_caps=C2` | 否 |
| `sense`（分压器） | `upper_arm=R1, lower_arm=R2, in=VIN, gnd=GND, tap=TAP` | 是（`upper_arm`） |

本文件钉九件事（对应派单 ④.4）：两个文档顺序都出页且承属相同、理由是绑定、
`pwr` 不再画 `R1` 且仍 `ok`、位姿来自承属模块、不绑定时退回文档顺序、未声明的
同抢件仍被拒、`core` 指向被剪件仍具名拒、判据不退、默认路径零成本。另外钉住
规则 1 的两半：`grammar is None` 与 `ok is False` 的持有者**不许**凭绑定胜出。
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

import test_056_pagecompiler as m056

from boardwise.core.layoutplan import LayoutPart, LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler, pagecompiler as pc, readability

KIND_UNASSIGNED = readability.KIND_MODULE_PART_UNASSIGNED

#: 056 scene 1 的模块顺序是 `pwr, sense`，`R1` 原本只属于 `sense`（分压器上臂）。
SHARED = "R1"


def _declared_page(order: tuple[str, ...] = ("pwr", "sense")):
    """056 scene 1，`R1` 同时被两个模块宣称并写进 `sharedParts`，按 `order` 排模块。"""
    scene = m056.scenes()[1]
    spec = scene.presentation
    by_id = {module.id: module for module in spec.modules}
    modules = []
    for module_id in order:
        module = by_id[module_id]
        parts = list(module.parts)
        if SHARED not in parts:
            parts = parts + [SHARED]
        modules.append(dataclasses.replace(module, parts=parts))
    document = dataclasses.replace(spec, modules=modules, shared_parts=[SHARED])
    result = pc.compile_page(scene.circuit, document, m056.library(), scene.budget)
    return scene.circuit, document, result


def _notes_about(result, part_id: str = SHARED) -> str:
    hits = [
        note for note in result.notes
        if part_id in note and "sharedParts" in note
    ]
    assert hits, result.notes
    return "\n".join(hits)


# ------------------------------------------ ④.4-1 两个文档顺序都出页，承属相同


@pytest.mark.parametrize("order", [("pwr", "sense"), ("sense", "pwr")])
def test_both_document_orders_draw_the_shared_part_exactly_once(order):
    """M1 的靶子：承属退回「文档顺序第一个」，`pwr, sense` 必回 `facts-missing`。"""
    _circuit, document, result = _declared_page(order)

    assert document.shared_parts == [SHARED]
    assert document.modules_of_part(SHARED) == list(order)
    assert drawcompiler.declared_shared_part(document, SHARED) is True

    assert result.ok is True, [
        (failure.category, failure.subject, failure.detail)
        for failure in result.failures
    ]
    assert len(result.pages) >= 1
    page = result.pages[0]
    assert [part.part_id for part in page.plan.parts].count(SHARED) == 1
    # 承属相同：两个方向都是 `sense` —— 它自己的语法把 `R1` 读成 `upper_arm`。
    assert result.modules["sense"].ok and result.modules["pwr"].ok


# --------------------------------------------------- ④.4-2 理由是「语法绑定」


def test_the_note_names_the_owner_because_its_grammar_binds_the_part():
    """M1 的另一半靶子：note 必须说清「为什么是它」，不是只报个名字。"""
    _circuit, _document, result = _declared_page()

    note = _notes_about(result)
    assert SHARED in note
    assert "'sense'" in note and "'pwr'" in note
    assert "upper_arm" in note, note
    assert "binds" in note, note


# -------------------------------------- ④.4-3 `pwr` 不再画 R1，且它仍然 ok


def test_the_non_owning_module_draws_no_copy_and_still_compiles():
    """M2 的靶子：反向优先（「不绑定它的模块」胜出）下 `pwr` 会画回 `R1`。"""
    _circuit, _document, result = _declared_page()

    assert result.modules["pwr"].ok is True
    drawn = {
        part.part_id
        for candidate in result.modules["pwr"].candidates
        for part in candidate.parts
    }
    assert SHARED not in drawn, sorted(drawn)
    # `pwr` 的 `VIN` 由它自己的旗标表达，不是靠 `R1` 的引脚。
    assert {"U1", "C1", "C2"} <= drawn, sorted(drawn)


# -------------------------------------------- ④.4-4 位姿来自承属模块的偏移


def test_the_shared_part_is_posed_by_the_owning_modules_frame():
    """M3 的靶子：两个持有者都剪（承属方也丢件）时这里读不到位姿。"""
    _circuit, _document, result = _declared_page()
    page = result.pages[0]

    local = {
        part.part_id: (part.x, part.y)
        for part in result.modules["sense"].candidates[0].parts
    }
    assert SHARED in local
    sense_frame = next(item for item in page.modules if item.id == "sense")
    pwr_frame = next(item for item in page.modules if item.id == "pwr")
    posed = {
        part.part_id: (part.x, part.y) for part in page.plan.parts
    }

    owned = (
        local[SHARED][0] + sense_frame.origin[0],
        local[SHARED][1] + sense_frame.origin[1],
    )
    assert posed[SHARED] == pytest.approx(owned)
    # …and it is not the other holder's frame: the two origins really differ, so
    # the equality above is a decision, not a coincidence.
    other = (
        local[SHARED][0] + pwr_frame.origin[0],
        local[SHARED][1] + pwr_frame.origin[1],
    )
    assert sense_frame.origin != pwr_frame.origin
    assert posed[SHARED] != pytest.approx(other)


# ------------------------------- ④.4-5 都不绑定 → 退回 `modules[]` 顺序（+ 规则 1）


def _two_holder_document(shared: str = "CN1") -> PresentationSpec:
    return PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": [
            {"id": "a", "parts": [shared, "R1"], "role": "input"},
            {"id": "b", "parts": [shared, "R2"], "role": "output"},
        ],
        "sharedParts": [shared],
    })


def _binding(part_id: str, role: str):
    return SimpleNamespace(part_id=part_id, role=role)


def test_a_part_no_grammar_binds_falls_back_to_document_order():
    """两个持有者的语法都不读它 → 承属 = `modules[]` 第一个，且 note 说明是退回。"""
    document = _two_holder_document()
    binds_nothing = SimpleNamespace(
        ok=True, grammar=SimpleNamespace(ok=True, bindings=()),
    )
    decisions = pc._shared_part_decisions(
        document, {"a": binds_nothing, "b": binds_nothing}
    )
    assert decisions["CN1"].owner == "a"
    assert decisions["CN1"].role is None

    note = "\n".join(pc._shared_part_notes(
        SimpleNamespace(presentation=document), decisions, {"CN1": "a"},
    ))
    assert "no holder binds it to a role" in note, note
    assert "modules[] order" in note, note


def test_a_grammar_binding_beats_document_order_but_only_from_a_grammar_that_ran():
    """规则 1：绑定优先；但 `ok is False` 或 `grammar is None` 的模块不许凭绑定胜出。"""
    document = _two_holder_document()
    bound = SimpleNamespace(
        ok=True,
        grammar=SimpleNamespace(ok=True, bindings=(_binding("CN1", "entry"),)),
    )
    # b 是第二个持有者：它的语法真的绑定 `CN1` 时，承属越过文档顺序变成 b。
    assert pc._shared_part_decisions(document, {"a": None, "b": bound})["CN1"].owner == "b"
    assert pc._shared_part_decisions(
        document, {"a": None, "b": bound})["CN1"].role == "entry"
    # …但同一条绑定出现在一个没有编译成功 / 没有语法的模块上时，读不到就不许假设。
    failed = SimpleNamespace(ok=False, grammar=bound.grammar)
    assert pc._shared_part_decisions(
        document, {"a": None, "b": failed})["CN1"].owner == "a"
    grammarless = SimpleNamespace(ok=True, grammar=None)
    assert pc._shared_part_decisions(
        document, {"a": None, "b": grammarless})["CN1"].owner == "a"
    # 判据核不过的语法同理（`GrammarResult.ok is False`）。
    refused_grammar = SimpleNamespace(ok=True, grammar=SimpleNamespace(
        ok=False, bindings=(_binding("CN1", "entry"),)))
    assert pc._shared_part_decisions(
        document, {"a": None, "b": refused_grammar})["CN1"].owner == "a"


# ------------------------------------- ④.4-6 未声明的同抢件仍然被拒（688 反例）


def test_an_undeclared_multi_claim_is_still_a_page_finding():
    plan = LayoutPlan(parts=[LayoutPart(part_id="CN1"), LayoutPart(part_id="R1")])
    claims = {"CN1": ("a", "b"), "R1": ("a",)}
    undeclared = PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": [
            {"id": "a", "parts": ["CN1", "R1"], "role": "input"},
            {"id": "b", "parts": ["CN1"], "role": "output"},
        ],
    })
    found = readability._check_part_membership(plan, claims, undeclared)
    assert [violation.kind for violation in found] == [KIND_UNASSIGNED]
    assert pc._shared_part_owner(undeclared) == {}


# --------------------------------- ④.4-7 `core` 指向被剪件仍然具名拒（689 回归）


def test_a_core_naming_a_pruned_shared_part_is_refused_by_name():
    scene = m056.scenes()[1]
    spec = scene.presentation
    modules = list(spec.modules)
    modules[0] = dataclasses.replace(
        modules[0], parts=list(modules[0].parts) + [SHARED], core=SHARED,
    )
    document = dataclasses.replace(spec, modules=modules, shared_parts=[SHARED])
    result = pc.compile_page(scene.circuit, document, m056.library(), scene.budget)

    assert result.ok is False
    refused = [failure for failure in result.failures if failure.subject == SHARED]
    assert len(refused) == 1, [
        (failure.category, failure.subject, failure.detail)
        for failure in result.failures
    ]
    assert "core" in refused[0].detail
    assert "'sense'" in refused[0].detail, refused[0].detail


# ------------------------------------------------------ ④.4-8 判据不退（页闸）


def test_the_page_gate_stays_clean_on_the_once_drawn_shared_part():
    circuit, document, result = _declared_page()
    page = result.pages[0]

    check = readability.check_page(page, circuit, document, m056.library())
    assert check.hard_violations == [], [
        (violation.kind, violation.objects) for violation in check.hard_violations
    ]
    text = m056.render(result)
    assert "dangling-wire-end" not in text, text
    assert "module-part-unassigned" not in text, text


# ------------------------------------- ④.4-9 默认路径零成本（没有第二遍编译）


def test_a_document_without_shared_parts_compiles_each_module_exactly_once(monkeypatch):
    """689b 4.1-4：`_shared_part_owner` 为空时不许有第二遍、不许额外编译。"""
    scene = m056.scenes()[1]
    assert scene.presentation.shared_parts in ([], None)
    calls: list[str] = []
    real_compile = drawcompiler.compile

    def counting(*args, **kwargs):
        calls.append("compile")
        return real_compile(*args, **kwargs)

    monkeypatch.setattr(pc.drawcompiler, "compile", counting)
    result = pc.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget
    )
    assert result.ok is True
    assert len(calls) == len(scene.presentation.modules), calls


def test_a_declared_shared_part_costs_exactly_one_extra_module_compile(monkeypatch):
    """对照组：声明共享件时只多编**失去件的那一个**模块，不是整页重编。"""
    calls: list[str] = []
    real_compile = drawcompiler.compile

    def counting(*args, **kwargs):
        calls.append("compile")
        return real_compile(*args, **kwargs)

    monkeypatch.setattr(pc.drawcompiler, "compile", counting)
    _circuit, _document, result = _declared_page()
    assert result.ok is True
    assert len(calls) == 3, calls  # pwr + sense（第一遍），然后 pwr（第二遍）
