"""685 — 声明过的共享件不再被两个编译器同拒：一条判据，两个入口。

682（`5fcb8c6`）收在**文档边界**，并在交卷里留下一条未闭合读数：

    `shared_parts` 在 HEAD 没有任何引擎读者 —— 正确声明 `["R1"]` 后两个
    `_reference_failures` 仍报 `presentation-poor`。

即这个键当时只有惩罚、没有收益：作者正确声明「R1 是故意的共享件」，编译器照样
拒，声明是死的。本批把声明接上：`drawcompiler.declared_shared_part` 是两个入口
共用的**唯一**判据，`drawcompiler._reference_failures` 与
`pagecompiler._reference_failures` 都只问它——在 `shared_parts` 里就不报这条
失败，不在就照旧报（静默仍是拒绝，660/682 的读法不变）。

本文件钉四件事：

* 声明 `["R1"]`：单模块入口与页入口都不再把 R1 读成 `presentation-poor`；
* 未声明（缺键）：两个入口仍拒，仍点名 `'a'`/`'b'`（M2 的靶子）；
* 声明一个只被一个模块宣称的件：边界仍拒（682 的话仍算数，M2 不能把边界
  也变成「声明就放行」）；
* 判据是共用的：两个入口对同一份文档给同一个答案（M3 的靶子——只改
  `drawcompiler` 不改 `pagecompiler` 时页用例必红）。

范围外（685 交卷时只记录、不钉）**已由 688 关闭**：真实双模块页面上，声明过共享
件的页原先在 `readability` 的 `[module-part-unassigned] parts[R1]` 处拒；688 让
`readability._check_part_membership` 也问 `drawcompiler.declared_shared_part`，该发现
消失，读数与回归钉见 `tests/test_688_page_shared_part.py`。本文件的三条断言与
「判据共用」的靶子一字未改。688 之后页仍 `pages=0`，但拒因已换成装配把共享件画了
两次（`dangling-wire-end`），属 `pagecompiler` 的缺口，不在 685/688 的文件域。
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import (
    PresentationSpec,
    PresentationSpecError,
)
from boardwise.engines import drawcompiler, pagecompiler

#: The A4-landscape sheet 056 calibrates against: a page compile needs a sheet.
PAGE = pagecompiler.PageCompileBudget(page_box=(0.0, 0.0, 1169.0, 826.0))

_ABSENT = object()


def _circuit() -> CircuitSpec:
    """682's minimal circuit: R1 and C1, each on its own two one-pin nets."""
    parts = [
        {"id": "R1", "value": "10k", "symbolRef": "Device:R"},
        {"id": "C1", "value": "100n", "symbolRef": "Device:C"},
    ]
    nets = []
    for part_id in ("R1", "C1"):
        nets.append({"id": f"{part_id}_A", "members": [f"{part_id}.1"]})
        nets.append({"id": f"{part_id}_B", "members": [f"{part_id}.2"]})
    return CircuitSpec.from_dict({"parts": parts, "nets": nets})


def _document(
    shared: object = _ABSENT, modules: list[dict] | None = None
) -> dict:
    root: dict = {
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": modules
        or [
            {"id": "a", "parts": ["R1"], "role": "input"},
            {"id": "b", "parts": ["R1", "C1"], "role": "output"},
        ],
    }
    if shared is not _ABSENT:
        root["sharedParts"] = shared
    return root


def _spec(shared: object = _ABSENT) -> PresentationSpec:
    return PresentationSpec.from_dict(_document(shared))


def _claim_failures(failures) -> list:
    """Only the part-claim refusal: `presentation-poor` on the part itself."""
    return [
        failure
        for failure in failures
        if failure.category == "presentation-poor" and failure.subject == "R1"
    ]


# ------------------------------------------------- 声明过：两个入口都放行这条


def test_the_declared_part_is_not_presentation_poor_in_the_single_module_entry():
    """M1 的靶子：退回「声明过也拒」，本用例必须红。"""
    spec = _spec(["R1"])
    assert spec.shared_parts == ["R1"]
    assert spec.modules_of_part("R1") == ["a", "b"]

    assert drawcompiler.declared_shared_part(spec, "R1") is True
    assert _claim_failures(drawcompiler._reference_failures(_circuit(), spec)) == []

    result = drawcompiler.compile(_circuit(), spec)
    assert result.failures, "this document still has its own named gap"
    assert _claim_failures(result.failures) == [], [
        (failure.category, failure.subject, failure.detail)
        for failure in result.failures
    ]
    # The gate the document does not answer is the missing grammar — a
    # different, still-named refusal; removing the claim failure must not
    # fabricate a drawing.
    assert result.ok is False
    assert [failure.category for failure in result.failures] == ["facts-missing"], [
        (failure.category, failure.subject) for failure in result.failures
    ]


def test_the_declared_part_is_not_presentation_poor_in_the_page_entry():
    """M3 的靶子：只改 `drawcompiler` 不改 `pagecompiler`，本用例必须红。"""
    spec = _spec(["R1"])
    assert _claim_failures(pagecompiler._reference_failures(_circuit(), spec)) == []

    page = pagecompiler.compile_page(_circuit(), spec, budget=PAGE)
    assert _claim_failures(page.failures) == [], [
        (failure.category, failure.subject, failure.detail)
        for failure in page.failures
    ]
    assert page.pages == []
    assert page.failures, "the page still has its own named gap (the grammar)"


# ------------------------------------------------------------ 反例：仍然拒绝


def test_an_undeclared_shared_part_is_still_refused_by_both_entries():
    """M2 的靶子：忽略 `shared_parts`、只看「被同抢」就放行，本用例必须红。

    缺键是静默（660/682 的读法）：边界放行，两个编译器各报 `presentation-poor`
    并点名两个组。
    """
    spec = _spec()
    assert spec.shared_parts == []
    assert spec.modules_of_part("R1") == ["a", "b"]
    assert drawcompiler.declared_shared_part(spec, "R1") is False

    drawn = _claim_failures(drawcompiler.compile(_circuit(), spec).failures)
    assert len(drawn) == 1, [(failure.category, failure.subject) for failure in drawn]
    assert "'a'" in drawn[0].detail and "'b'" in drawn[0].detail, drawn[0].detail

    page = pagecompiler.compile_page(_circuit(), spec, budget=PAGE)
    named = _claim_failures(page.failures)
    assert len(named) == 1, [(failure.category, failure.subject) for failure in named]
    assert "'a'" in named[0].detail and "'b'" in named[0].detail, named[0].detail


def test_a_declaration_only_one_module_makes_is_still_refused_at_the_boundary():
    """声明不能凭空造出共享：只被一个模块宣称的件，边界仍拒（682 的话算数）。"""
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(_document(["C1"], modules=[
            {"id": "a", "parts": ["R1", "C1"], "role": "input"},
            {"id": "b", "parts": ["R1"], "role": "output"},
        ]))
    message = str(exc.value)
    assert "$.sharedParts" in message, message
    assert "'C1'" in message, message
    assert "only module 'a' declares" in message, message


# ------------------------------------------------------- 同一判据，两个入口


@pytest.mark.parametrize(
    ("shared", "refused"),
    [(["R1"], False), (_ABSENT, True)],
)
def test_both_entries_answer_the_claim_with_one_criterion(shared, refused):
    """两个入口对同一份文档必须给同一个答案，且答案由 `shared_parts` 决定。"""
    spec = _spec(shared)
    assert drawcompiler.declared_shared_part(spec, "R1") is not refused
    for entry in (drawcompiler, pagecompiler):
        named = _claim_failures(entry._reference_failures(_circuit(), spec))
        assert (len(named) == 1) is refused, (
            entry.__name__,
            [(failure.category, failure.subject) for failure in named],
        )
