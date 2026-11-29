"""631B-02 / -03 / -06: the three disclosure holes (岳 J3).

None of these refuses anything — the ruling is 「松一点，但要让 agent 知道」:

  * **B-02** (J3.1) an illegal candidate is **not** dropped; the ranking already
    sorts on legality, and `compile_page` now says out loud that one of the listed
    pages carries hard violations.
  * **B-03** (J3.3) the page chain did **not** derive the sheet's title-block
    keep-out — the island chain did — and the leg stayed closed. What changed then
    is that a page nobody checked reads differently from a page that passed.
    **改判（648）**：page 链现在也派生了（`_page_keepouts`），所以「调用方不声明
    keep-out」不再等于「没查」——那一页有保护、也不许自称没查；「没查」只留给
    最终集合里真的没有块的页（调用方自带的区域里没有那张表）。两条都在下面。
  * **B-06** the `modules=[]` branch of `_reference_failures` was reported as
    unreachable ("the schema refuses it first"). It is reachable: an explicit
    `"modules": []` is a legal document. The test below is the proof, so the
    branch is a judgement with coverage rather than dead code.
"""

from __future__ import annotations

import dataclasses

import test_056_pagecompiler as base

import boardwise.engines.pagecompiler as pc
from boardwise.core import pageframe
from boardwise.core.presentationspec import (
    PRESENTATION_SPEC_KIND,
    PRESENTATION_SPEC_VERSION,
    PresentationSpec,
)


# ------------------------------------------------------------------ 631B-02


def test_b02_a_listed_page_with_a_hard_violation_is_called_out(monkeypatch):
    """J3.1：非法候选**不删**，但必须有一条 note 说「它在列表里，而且不合法」。"""
    real = pc._measure

    def forced(page):
        candidate = real(page)
        key = candidate.key
        return dataclasses.replace(candidate, key=(1,) + tuple(key[1:]))

    monkeypatch.setattr(pc, "_measure", forced)
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        pc.PageCompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0)),
    )
    assert result.pages, "这条用例要有页，才谈得上「它在列表里」"
    text = " ".join(result.notes)
    assert "hard readability violation(s)" in text, text
    assert "listed rather than removed" in text, text


def test_b02_a_clean_page_says_nothing_about_violations():
    """对照组：没有硬违规就不许冒这条 note。"""
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        pc.PageCompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0)),
    )
    assert "hard readability violation(s)" not in " ".join(result.notes), result.notes


# ------------------------------------------------------------------ 631B-03


def test_b03_a_page_with_no_stated_keepout_now_carries_the_block():
    """J3.3 改判（648）：这条腿已经开了，所以「没查」不再适用于这一页。

    631B 时代的读数是「调用方不声明 keep-out 就不查 S-01」——那句话在当时为真，
    在 648 之后不再为真：`_page_keepouts` 用一个 `page_box` 就能派生块。只断言
    「那句话不在」会漏掉「保护其实没接上、只是换了个说法」这一种坏法，所以这里
    同时钉住派生出来的矩形本身。
    """
    box = (0.0, 0.0, 1170.0, 825.0)
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        pc.PageCompileBudget(page_box=box),
    )
    text = " ".join(result.notes)
    assert "S-01's block is NOT protected" not in text, text
    assert "holds no title-block keep-out" not in text, text

    notes: list[str] = []
    keepouts = pc._page_keepouts(pc.PageCompileBudget(page_box=box), notes)
    assert keepouts == pageframe.title_block_keepouts(box), keepouts
    assert any("corner is assumed to be '3'" in note for note in notes), notes


def test_b03_a_page_that_holds_no_block_is_still_told_so():
    """J3.3 的原意仍在：最终集合里真的没有块的页，必须读到自己没被保护。

    调用方自带 keep-out 时 `_page_keepouts` 不派生（648：不许背着调用方加矩形），
    于是这一页最终不含块——「没查」这句话就是为它写的。
    """
    box = (0.0, 0.0, 1170.0, 825.0)
    unrelated = (1150.0, 800.0, 1165.0, 820.0)
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        pc.PageCompileBudget(page_box=box, keepouts=(unrelated,)),
    )
    text = " ".join(result.notes)
    assert "S-01's block is NOT protected" in text, text


def test_b03_a_stated_keepout_is_not_told_it_was_skipped():
    """对照组：调用方自己给了 keep-out，就不该读到「没查」。"""
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        pc.PageCompileBudget(
            page_box=(0.0, 0.0, 1170.0, 825.0),
            keepouts=((460.0, 10.0, 1160.0, 190.0),),
        ),
    )
    assert "S-01's block is NOT protected" not in " ".join(result.notes), result.notes


# ------------------------------------------------------------------ 631B-06


def test_b06_a_document_with_no_modules_is_a_page_level_refusal():
    """`modules: []` 是合法文档，所以这条分支**可达** —— 它就是页级分类的出口。"""
    presentation = PresentationSpec.from_dict(
        {
            "kind": PRESENTATION_SPEC_KIND,
            "specVersion": PRESENTATION_SPEC_VERSION,
            "modules": [],
        }
    )
    scene = base.scenes()[1]
    failures = pc._reference_failures(scene.circuit, presentation)
    assert len(failures) == 1, failures
    assert failures[0].subject == "PresentationSpec.modules"
    assert failures[0].category == pc.FAILURE_PRESENTATION_POOR
