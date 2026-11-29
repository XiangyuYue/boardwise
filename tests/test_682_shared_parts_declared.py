"""682 — 显式空 `sharedParts` 与模块划分互相打脸的一支，钉成具名拒。

洞（岳 2026-11-29 §3.1 第二条，`633B-05`）：

    一份 PresentationSpec 明写 `sharedParts: []`（或干脆没写），而同一份文档的
    模块划分让 `R1` 同时属于 `a` 与 `b` —— 两个答案同时成立，边界接受。

两个答案分别是：

1. `shared_parts == []` —— 文档自己说「没有一件是故意共享的」；
2. `modules_of_part("R1") == ["a", "b"]` —— 同一份文档的分区把 `R1` 放在两个组里。

660（`2f46683`）把「**没写**这个键」的形状收成「边界可读、编译器具名拒
（`presentation-poor`）」，那半边保留不动：静默不是声明。本批只收**写出来的**
那一半：`sharedParts` 一旦以列表出现（`[]` 也是列表），它就是一句关于分区的
话，必须与分区一致；不一致就在边界上具名拒，点名键、件和每一个宣称它的组。

本文件钉住四件事：

* 显式 `[]` + 同抢 → 拒，且消息里同时有 `$.sharedParts`、件、两个组和「两个答案」；
* 声明的列表漏掉一个同抢件 → 同样拒（只拒自相矛盾的声明，不拒「共享」本身）；
* 正确声明（`["R1"]`）与「`[]` 但没有同抢件」→ 边界不拒；
* 三种空形状（缺键 / `null` / `[]`，无同抢）是同一个读法；以及写一句空声明
  不改变任何几何（候选数与逐 float 相同）。

范围外读数（682 当时）：`shared_parts` 在 682 的 HEAD 上**没有引擎读者**，所以
正确声明之后两个编译器仍报 `presentation-poor`（见 `evidence/682/REPORT.md` §6）。
685 已把声明接成两个 `_reference_failures` 的共用判据
（`drawcompiler.declared_shared_part`），该读数已闭合：下面
`test_a_correctly_declared_shared_part_is_not_refused` 补上了引擎读数，边界断言
一字未动；页入口的同一条读数钉在 `test_685_shared_parts_live.py`。
"""

from __future__ import annotations

import pytest

import test_056_pagecompiler as m056

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import (
    PresentationModule,
    PresentationSpec,
    PresentationSpecError,
)
from boardwise.engines import drawcompiler


def _document(shared: object, modules: list[dict] | None = None) -> dict:
    """The contradicting document, with `shared` written only when given."""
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


_ABSENT = object()


def _circuit() -> CircuitSpec:
    parts = [
        {"id": "R1", "value": "10k", "symbolRef": "Device:R"},
        {"id": "C1", "value": "100n", "symbolRef": "Device:C"},
    ]
    nets = []
    for part_id in ("R1", "C1"):
        nets.append({"id": f"{part_id}_A", "members": [f"{part_id}.1"]})
        nets.append({"id": f"{part_id}_B", "members": [f"{part_id}.2"]})
    return CircuitSpec.from_dict({"parts": parts, "nets": nets})


# ------------------------------------------------------------ 洞：显式空声明


def test_the_two_answers_are_named_in_one_refusal():
    """M1 的靶子：删掉这条拒因，本用例必须红。

    消息必须让读者同时看到「声明说没有共享」与「分区把 R1 放在 a、b 里」——
    两个答案就是缺陷本身，所以它们都出现在同一个拒因里。
    """
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(_document([]))
    message = str(exc.value)
    assert "$.sharedParts" in message, message
    assert "R1" in message, message
    assert "'a'" in message and "'b'" in message, message
    assert "two answers" in message, message
    assert "List it in $.sharedParts" in message, message


def test_a_written_list_that_omits_one_shared_part_is_refused():
    """声明不是「随便写一句」：写了 `["C2"]` 也不能把同抢的 R1 藏起来。

    `C2` 是正确声明（a、b 都宣称它），所以它本身不触发任何拒因；被拒的是
    没写进声明的 `R1`。
    """
    modules = [
        {"id": "a", "parts": ["R1", "C2"], "role": "input"},
        {"id": "b", "parts": ["R1", "C2"], "role": "output"},
    ]
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(_document(["C2"], modules))
    message = str(exc.value)
    assert "R1" in message, message
    assert "'a'" in message and "'b'" in message, message
    assert "$.sharedParts" in message, message
    # 被点名的是漏写的 R1，不是已声明的 C2
    assert "'R1' is claimed by modules" in message, message


def test_a_silent_key_is_still_readable_and_the_compiler_names_it():
    """660 的另半边原样保留：静默（缺键）不是声明，边界不拒。"""
    spec = PresentationSpec.from_dict(_document(_ABSENT))
    assert spec.shared_parts == []
    assert spec.modules_of_part("R1") == ["a", "b"]
    failures = [
        failure
        for failure in drawcompiler._reference_failures(_circuit(), spec)
        if failure.subject == "R1"
    ]
    assert len(failures) == 1, [(f.category, f.subject) for f in failures]
    assert failures[0].category == "presentation-poor", failures[0].category
    assert "'a'" in failures[0].detail and "'b'" in failures[0].detail


# ------------------------------------------------------------ 反例：必须绿


def test_a_correctly_declared_shared_part_is_not_refused():
    """反例一：`["R1"]` 说清了共享，边界不许报红；两个答案变成说过的答案。

    685 补上的引擎读数：声明过的共享件，`drawcompiler._reference_failures`
    也不再把它读成 `presentation-poor`（682 当时这里是红的，见模块 docstring）。
    """
    spec = PresentationSpec.from_dict(_document(["R1"]))
    assert spec.shared_parts == ["R1"]
    assert spec.modules_of_part("R1") == ["a", "b"]
    assert spec.declared_part_ids() == ["R1", "C1"]
    assert PresentationSpec.from_dict(spec.to_jsonable()) == spec
    assert spec.to_jsonable()["sharedParts"] == ["R1"]
    named = [
        failure
        for failure in drawcompiler._reference_failures(_circuit(), spec)
        if failure.subject == "R1"
    ]
    assert named == [], [
        (failure.category, failure.subject, failure.detail) for failure in named
    ]


def test_an_empty_declaration_with_no_shared_part_is_not_refused():
    """反例二：`[]` + 没有任何件被两模块共用 → 这是一句真话，不拒。"""
    spec = PresentationSpec.from_dict(
        _document([], [
            {"id": "a", "parts": ["R1"], "role": "input"},
            {"id": "b", "parts": ["C1"], "role": "output"},
        ])
    )
    assert spec.shared_parts == []
    assert spec.modules_of_part("R1") == ["a"]
    assert "sharedParts" not in spec.to_jsonable()


def test_a_code_built_spec_is_not_a_document_statement():
    """代码里构造的 spec 不经文档边界：660 的下游拒绝仍是它的唯一读数。"""
    spec = PresentationSpec(modules=[
        PresentationModule(id="a", parts=["R1"]),
        PresentationModule(id="b", parts=["R1"]),
    ])
    assert spec.shared_parts == []
    assert spec.modules_of_part("R1") == ["a", "b"]


# ------------------------------------------------------ 三种空形状（660 读法）


def test_the_three_empty_shapes_read_as_one_silent_declaration():
    """缺键 / `null` / `[]`：字段都是 `[]`，写回同样的字节；静默的两种不拒。"""
    silent = PresentationSpec.from_dict(_document(_ABSENT))
    null = PresentationSpec.from_dict(_document(None))
    empty = PresentationSpec.from_dict(
        _document([], [
            {"id": "a", "parts": ["R1"], "role": "input"},
            {"id": "b", "parts": ["C1"], "role": "output"},
        ])
    )
    assert silent.shared_parts == null.shared_parts == empty.shared_parts == []
    assert silent == null
    assert silent.to_jsonable() == null.to_jsonable()
    assert "sharedParts" not in silent.to_jsonable()
    assert "sharedParts" not in empty.to_jsonable()
    assert null.modules_of_part("R1") == ["a", "b"]


# ------------------------------------------------------------ 不改图（逐 float）


def test_writing_an_empty_declaration_changes_no_candidate_or_float():
    """写一句 `sharedParts: []` 不改任何几何：候选数与每页 JSON 逐 float 相同。"""
    scene = m056.scenes()[1]
    written = scene.presentation.to_jsonable()
    written.pop("sharedParts", None)
    plain = PresentationSpec.from_dict(written)
    root = dict(written)
    root["sharedParts"] = []
    stated = PresentationSpec.from_dict(root)
    assert stated == plain
    assert stated.sha256() == plain.sha256()

    before = m056.pc.compile_page(scene.circuit, plain, m056.library(), scene.budget)
    after = m056.pc.compile_page(scene.circuit, stated, m056.library(), scene.budget)
    assert before.ok and after.ok, (before.failures, after.failures)
    assert len(before.pages) == len(after.pages)
    assert [page.to_jsonable() for page in before.pages] == [
        page.to_jsonable() for page in after.pages
    ]
