"""676-6 文档守卫：`docs/architecture.md` 的**值条款**（631A-08）不许被删。

条款落点：`docs/architecture.md` → `### Where a drawn layout comes from (053)`
→ `* **the grammars**` 这条末尾的 `**Values are read, and judged (676).**` 段。

护的三句话（本批要写清的正是这三件事）：

1. 值会被读、会被判（不是只印在图上）；
2. 容差必须由合同给出，本构建**不发明**默认容差，没有就只报数不判；
3. 值缺失/读不懂是 `facts-missing` 且引原文，不是静默通过（有容差不达标才是
   `circuit-invalid`）。

失效时的样子（人删掉条款后的现场）：换人来读架构文档，以为「值进判据」这件事
不存在，于是照着旧文写「只读拓扑、不读值」。第 2 条被删或改写成「按 1%/5% 判」
同样红——那是把发明出来的阈值写成事实。

钉子读源头：文档里引的句子必须**真的是**文法模块里发的那句（`no declared
tolerance, so not judged`），文档漂了代码或代码漂了文档都红。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DOC = REPO / "docs" / "architecture.md"
GRAMMARS = REPO / "src" / "boardwise" / "engines" / "grammar"


def _squash(text: str) -> str:
    """换行是排版不是语义：先把空白归一，再按整句对拍。"""
    return re.sub(r"\s+", " ", text)


@pytest.fixture(scope="module")
def clause() -> str:
    """条款本体（从段首到段尾），不是整篇架构文档。"""
    raw = DOC.read_text(encoding="utf-8")
    start = raw.find("**Values are read, and judged (676).**")
    assert start != -1, (
        "docs/architecture.md 丢了 676 的值条款段首 "
        "`**Values are read, and judged (676).**` —— 631A-08 会重新变成「文档无值须合法条款」"
    )
    end = raw.find("## Where design intent comes from", start)
    assert end != -1, "值条款后面那节 `Where design intent comes from` 不见了，条款边界无法确定"
    return _squash(raw[start:end])


def test_the_clause_says_values_are_read_and_judged(clause: str) -> None:
    """第 1 条：值会被读、会被判。"""
    for token in (
        "Values are read, and judged",
        "V_calc` and `err",
        "reports the ratio",
        "continuousCurrent",
    ):
        assert token in clause, (
            f"值条款不再说「值会被读会被判」（缺 {token!r}）——读文档的人会以为判据只看拓扑"
        )


def test_the_clause_says_no_tolerance_is_invented(clause: str) -> None:
    """第 2 条：容差由合同给出，本构建不发明默认容差。"""
    assert "this build supplies none" in clause, (
        "值条款丢了「容差由合同给出、本构建不发明」这句（`this build supplies none`）"
        "——没有它，下一个人会以为 1%/5% 默认容差是树的真话"
    )
    assert "decisions[<subject>].value" in clause, (
        "值条款不再点名容差唯一可能的机读槽位 `decisions[<subject>].value`，"
        "读者就核不到「容差从哪来」"
    )
    assert "no declared tolerance, so not judged" in clause, (
        "值条款丢了「没有声明容差就只报数不判」的原话"
    )


def test_the_clause_says_an_unreadable_value_is_facts_missing(clause: str) -> None:
    """第 3 条：值缺失/读不懂是 `facts-missing` 且引原文，不是静默通过。"""
    assert "facts-missing" in clause and "quotes the field" in clause, (
        "值条款不再说「读不懂 = facts-missing 且引原文」——静默通过会重新变成默认行为"
    )
    assert "circuit-invalid" in clause, (
        "值条款不再区分 `circuit-invalid`（有容差但不达标）与 `facts-missing`（读不出）"
    )
    assert "never a silent pass" in clause, "值条款丢了「never a silent pass」这句定性"


def test_the_quoted_sentence_is_the_one_the_grammars_emit(clause: str) -> None:
    """钉子读源头：文档引的那句必须是文法模块真的发的那句。"""
    quote = "no declared tolerance, so not judged"
    emitters = [
        path.name
        for path in sorted(GRAMMARS.glob("*.py"))
        if quote in _squash(path.read_text(encoding="utf-8"))
    ]
    assert len(emitters) >= 3, (
        "文档引的句子 'no declared tolerance, so not judged' 不再由三个以上文法发出，"
        f"实际只在 {emitters} —— 文档与代码至少有一边漂了"
    )


def test_the_clause_names_the_tests_that_pin_it(clause: str) -> None:
    """条款自带可核路径：它点到的四个钉必须真的在树上。"""
    named = set(re.findall(r"test_676_[a-z_]+\.py", clause))
    assert named, "值条款不再点名把这三句话钉住的测试文件"
    missing = sorted(name for name in named if not (REPO / "tests" / name).is_file())
    assert missing == [], f"值条款点的钉不存在：{missing}"
