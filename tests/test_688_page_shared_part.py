"""688 — 页域的共享件判据：`readability` 也问 `drawcompiler.declared_shared_part`。

685（`9fff0ba`）把「声明过的共享件」接进了两个 `_reference_failures`，并在交卷里
留下一条未闭合读数（`evidence/685/probe-real-page.txt`）：

    module pwr: ok=True / module sense: ok=True，页仍 Page ok = False | pages = 0，
    `[layout-unsat] ... [module-part-unassigned] parts[R1]: the part is claimed by
    modules pwr, sense`

位置是 `readability._check_part_membership`：它对「被两个模块同抢」直接判
`module-part-unassigned`，**没有读** `sharedParts`。本批让它问
:func:`boardwise.engines.drawcompiler.declared_shared_part`——685 定下的那一条
判据——而不是在 `readability` 里再写一份键判断。

本文件钉四件事：

* 真实双模块页面（056 scene 1，R1 同时被 pwr/sense 宣称）声明 `["R1"]` 后，页报告
  里不再有 `module-part-unassigned`（M1 的靶子：退回「不查声明」必红）；
* 未声明的同抢件仍报这条（M2 的靶子：只看「被两模块同抢」就放行必红——而且声明
  也挡不住「不属于任何模块」那一半）；
* 页闸读的是**同一个函数**，不是同一份键（M3 的靶子：在 `readability` 里写第二份
  `shared_parts` 判断，替换掉判据函数时本用例必红）；
* 声明判据在两个引擎入口给同一个答案。

范围外（只记录、不钉）：本批之后页仍 `pages=0`——装配把 R1 画了**两次**（pwr 框内
与 sense 框内各一份，`_merge` 逐模块拼接），十一个约束只能把它读成
`dangling-wire-end`。那是 `pagecompiler` 的装配缺口，不在本批文件域。

> **689b 注**：那个缺口已由 689（页上只画一份）与 689b（承属由**语法绑定**决定，
> 不是文档顺序）补上，所以本文件末尾「页仍被拒」那条读数已随因果项一起改写——
> 见 `_declared_page` 用例末段的说明。本文件真正钉的那条判据不变：页报告里不许
> 出现 `module-part-unassigned`。
"""

from __future__ import annotations

import dataclasses

import pytest

import test_056_pagecompiler as m056

from boardwise.core.layoutplan import LayoutPart, LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler, readability

KIND = readability.KIND_MODULE_PART_UNASSIGNED

#: The minimal page-domain input: two parts, one of them claimed by both modules.
PLAN = LayoutPlan(parts=[LayoutPart(part_id="R1"), LayoutPart(part_id="C1")])
CLAIMS = {"R1": ("a", "b"), "C1": ("a",)}


#: "the document said nothing" — 682 refuses a written `[]` that omits a shared
#: part, so silence and `["R1"]` are the two legal shapes this size has.
_ABSENT = object()


def _spec(shared: object = _ABSENT) -> PresentationSpec:
    root: dict = {
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": [
            {"id": "a", "parts": ["R1", "C1"], "role": "input"},
            {"id": "b", "parts": ["R1"], "role": "output"},
        ],
    }
    if shared is not _ABSENT:
        root["sharedParts"] = shared
    return PresentationSpec.from_dict(root)


def _kinds(violations) -> list[str]:
    return [violation.kind for violation in violations]


def _objects(violations) -> list[tuple[str, ...]]:
    return [violation.objects for violation in violations]


# ------------------------------------------------- 真实页面：复现用例（M1 的靶子）


def _declared_page():
    """056 scene 1 with the divider's R1 claimed by both modules, declared shared."""
    scene = m056.scenes()[1]
    spec = scene.presentation
    shared = spec.modules[1].parts[0]
    modules = list(spec.modules)
    modules[0] = dataclasses.replace(
        modules[0], parts=list(modules[0].parts) + [shared]
    )
    document = dataclasses.replace(spec, modules=modules, shared_parts=[shared])
    result = m056.pc.compile_page(
        scene.circuit, document, m056.library(), scene.budget
    )
    return scene.circuit, document, result


def test_the_declared_shared_part_is_not_unassigned_on_the_real_page():
    """复现 685 那条读数：声明过之后，页报告里不许再出现 `module-part-unassigned`。

    685 的原读数（`evidence/685/probe-real-page.txt`）是
    `[layout-unsat] ... [module-part-unassigned] parts[R1]: the part is claimed by
    modules pwr, sense`。本用例就是它：M1（不查声明）下必红。
    """
    circuit, document, result = _declared_page()

    # The input really is the shape the batch is about: one part, two claims, a
    # written declaration.
    assert document.shared_parts == ["R1"]
    assert document.modules_of_part("R1") == ["pwr", "sense"]
    assert drawcompiler.declared_shared_part(document, "R1") is True
    # 689b：这句前置断言按新行为改写。688 写它时，页把 R1 剪掉后承属是「文档顺序
    # 第一个」（pwr），于是分压器 `sense` 丢掉上臂、自己编译失败。689b 之后承属
    # 由**语法绑定**决定：`sense` 的语法把 R1 读成 `upper_arm`，所以 `sense` 画它、
    # `pwr` 不画——两个模块都 ok（`pwr` 本来就只需要 `VIN` 的旗标，不需要 R1）。
    assert result.modules["sense"].ok, (
        [failure.detail for failure in result.modules["sense"].failures],
    )
    assert result.modules["pwr"].ok, (
        [failure.detail for failure in result.modules["pwr"].failures],
    )

    text = m056.render(result)
    assert "module-part-unassigned" not in text, text
    for rejection in result.rejected:
        assert not any(
            KIND in violation for violation in rejection.violations
        ), rejection.violations
    assert not any(
        KIND in failure.detail or failure.subject == "R1"
        for failure in result.failures
    ), [(failure.category, failure.subject, failure.detail)
        for failure in result.failures]

    # 689b：页不再被拒。688 记的 `pages == []` 是 689 之前的装配缺口（R1 被画了
    # 两次 → `dangling-wire-end`）；689 让页只画一份，689b 把那一份交给语法读到它
    # 的模块，所以页现在装得出来。本文件钉的仍然只有上面那条判据。
    assert result.pages, "689b: the once-drawn shared part assembles"


# -------------------------------------------------------- 反例：未声明仍然拒绝


def test_an_undeclared_multi_claim_is_still_a_page_finding():
    """M2 的靶子：忽略声明、只看「被两个模块同抢」就放行，本用例必红。"""
    undeclared = _spec()
    declared = _spec(["R1"])
    assert drawcompiler.declared_shared_part(undeclared, "R1") is False
    assert drawcompiler.declared_shared_part(declared, "R1") is True

    found = readability._check_part_membership(PLAN, CLAIMS, undeclared)
    assert _kinds(found) == [KIND], [(v.kind, v.objects) for v in found]
    assert _objects(found) == [("parts[R1]",)]
    assert "a, b" in found[0].evidence, found[0].evidence

    assert readability._check_part_membership(PLAN, CLAIMS, declared) == []


def test_the_declaration_does_not_excuse_a_part_in_no_module():
    """声明只legalise「第二个宣称」，不legalise「没有模块」——闸没放空。"""
    orphan = LayoutPlan(parts=[LayoutPart(part_id="R1")])
    found = readability._check_part_membership(orphan, {}, _spec(["R1"]))
    assert _kinds(found) == [KIND], [(v.kind, v.evidence) for v in found]
    assert "belongs to no module" in found[0].evidence, found[0].evidence


# --------------------------------------------- 同一判据：页闸问的是同一个函数


def test_the_page_gate_asks_the_draw_entries_own_criterion(monkeypatch):
    """M3 的靶子：在 `readability` 里写第二份 `shared_parts` 键判断，本用例必红。

    规格里**没有**声明 R1，却把 `drawcompiler.declared_shared_part` 换成一个
    说「是」的替身：只有真的去问那个函数，这条发现才会消失。读键的第二份判断
    看不见替身，必红。
    """
    stale = _spec()
    assert readability._check_part_membership(PLAN, CLAIMS, stale), (
        "the fixture must start refused"
    )
    monkeypatch.setattr(
        drawcompiler, "declared_shared_part", lambda spec, part_id: True
    )
    assert readability._check_part_membership(PLAN, CLAIMS, stale) == []


@pytest.mark.parametrize("shared", [_ABSENT, ["R1"]])
def test_the_page_gate_and_the_draw_gate_answer_the_declaration_alike(shared):
    """两个引擎入口对同一份文档必须给同一个答案（053B：一层一套判据不行）。"""
    spec = _spec(shared)
    assert readability._declared_shared_part(spec, "R1") is (
        drawcompiler.declared_shared_part(spec, "R1")
    )
