"""653：645-A-01 / 645-A-02 两条 PresentationSpec 合同回归的守护用例。

645 复验在 `a892052` 上记下两条回归：

1. **645-A-01** —— `shared_parts` 被插到字段表**第 3 位**，23 个旧位置参数整体
   错位（`test_548j` 的兼容用例读 `flag_lead_limit` 得 7.5 而不是 12.0）。
   `65f38c4` 已把它追加到尾部；本文件把「追加」本身钉住：不是钉字段个数，而是
   让每一个旧位置参数落回**它自己的**字段，并且取互不相同的值——任何插位都会
   让 `12.0` / `7.5` 换到别的字段上去，而 `[]` 与 `0` / `None` 的分界也会挪。
   另外钉住 `moduleOrder` 仍占第 4 位（下标 3），`sharedParts` 是尾部。

2. **645-A-02** —— `_module_json` 对没写 `role` 的文档写回 `"role": ""`，把
   「这份文档没讨论这个模块的角色」改写成「这个模块的角色是空串」。本文件分别
   钉住三种读法：省略（写回仍是省略）、显式 `""`（写回仍是 `""`，与省略不同）、
   显式值（逐字保留）；并钉住决定 `_module_json` 分支的身份位 `role_stated`。
   `null` 与省略同义（`633B-02` 里 `null` 被接受为「什么都没说」），代码里构造
   的模块仍按历史行为写回自己的 `role`。

只钉这一层合同；几何、页面切片与编译器消费不在本批射程内。
"""

from __future__ import annotations

import dataclasses

from boardwise.core.presentationspec import (
    DEFAULT_SIDE_PREFERENCES,
    LabelPolicy,
    PresentationModule,
    PresentationSpec,
)

#: `sharedParts` 出现之前的那 23 个位置参数（与 `test_548j_service_groups.py`
#: 的位置构造用例同源）。值互不相同是刻意的：插位会让两个断言同时换人。
OLD_POSITIONAL = (
    [], None, [], [], 0, None, 12.0, 7.5, None, [], [], {},
    "voltage-divider", [], [], [], [],
    LabelPolicy(), dict(DEFAULT_SIDE_PREFERENCES), [], {}, "native-attr", 1,
)

_UNSTATED = object()


def _document(role: object = _UNSTATED) -> dict:
    module: dict = {"id": "pwr", "parts": ["R1"]}
    if role is not _UNSTATED:
        module["role"] = role
    return {"kind": "boardwise-presentation-spec", "specVersion": 1,
            "modules": [module]}


# ------------------------------------------------------ 645-A-01（追加位）


def test_a_the_23_old_positional_arguments_land_in_their_own_fields():
    """旧位置参数一位不挪：每个值都落到它自己的字段上（钉值，不钉长度）。"""
    spec = PresentationSpec(*OLD_POSITIONAL)
    assert spec.modules == []
    assert spec.islands is None
    assert spec.flow == []
    # 第 4 个位置参数是 `module_order`；`shared_parts` 若插在这里，下面的
    # 12.0 / 7.5 会整排换人，`page_arrangement` 会变成 12.0。
    assert spec.module_order == []
    assert spec.module_columns == 0
    assert spec.page_arrangement is None
    assert spec.flag_lead_limit == 12.0
    assert spec.gnd_cluster_radius == 7.5
    assert spec.service_layout is None
    assert spec.main_paths == []
    assert spec.feedback_paths == []
    assert spec.port_roles == {}
    assert spec.grammar_ref == "voltage-divider"
    assert spec.direct_wiring_obligations == []
    assert spec.local_label_obligations == []
    assert spec.series_branches == []
    assert spec.panel_groups == []
    assert spec.label_policy == LabelPolicy()
    assert spec.side_preferences == dict(DEFAULT_SIDE_PREFERENCES)
    assert spec.user_locks == []
    assert spec.part_texts == {}
    assert spec.text_placement == "native-attr"
    assert spec.spec_version == 1
    # 新字段只留默认空——它既没吃掉 `module_order` 的 `[]`，也没顶掉任何旧位。
    assert spec.shared_parts == []

    names = [item.name for item in dataclasses.fields(PresentationSpec)]
    assert names[3] == "module_order", (
        f"slot 4 is module_order, not {names[3]!r} — `sharedParts` must be appended"
    )
    assert names[-1] == "shared_parts"


def test_b_a_stated_shared_parts_key_moves_no_old_key():
    """文档里写了 `sharedParts`，旧键仍一一落回自己的字段。"""
    spec = PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": [
            {"id": "pwr", "parts": ["R1"]},
            {"id": "sense", "parts": ["R1", "C1"]},
        ],
        "sharedParts": ["R1"],
        "moduleOrder": ["pwr", "sense"],
        "flagLeadLimit": 12.0,
        "gndClustering": {"radius": 7.5},
        "grammarRef": "voltage-divider",
        "textPlacement": "native-attr",
    })
    assert spec.shared_parts == ["R1"]
    assert spec.module_order == ["pwr", "sense"]
    assert spec.flag_lead_limit == 12.0
    assert spec.gnd_cluster_radius == 7.5
    assert spec.grammar_ref == "voltage-divider"
    assert spec.text_placement == "native-attr"
    assert spec.spec_version == 1
    assert [module.id for module in spec.modules] == ["pwr", "sense"]
    written = spec.to_jsonable()
    assert written["sharedParts"] == ["R1"]
    assert written["moduleOrder"] == ["pwr", "sense"]
    assert PresentationSpec.from_dict(written) == spec


# ------------------------------------------------------ 645-A-02（role 沉默）


def test_c_a_document_that_omits_role_does_not_get_one_written_back():
    """省略仍是省略：写回不新增 `role` 键，往返字节与摘要不变。"""
    spec = PresentationSpec.from_dict(_document())
    module = spec.modules[0]
    assert module.role == ""
    assert module.role_stated is False, (
        "the silence has to be remembered, or the writer cannot keep it"
    )
    written = spec.to_jsonable()["modules"][0]
    assert "role" not in written
    assert written == {"id": "pwr", "parts": ["R1"]}

    again = PresentationSpec.from_dict({"modules": [written]})
    assert again.modules[0].role_stated is False
    assert again.to_jsonable() == spec.to_jsonable()
    assert again.sha256() == spec.sha256()


def test_d_an_explicitly_empty_role_is_not_the_same_statement_as_omitting_it():
    """显式 `""` 是「角色是空串」，省略是「没讨论」——两句话都要留住。"""
    omitted = PresentationSpec.from_dict(_document())
    empty = PresentationSpec.from_dict(_document(role=""))
    assert empty.modules[0].role == omitted.modules[0].role == ""
    assert empty.modules[0].role_stated is True
    assert omitted.modules[0].role_stated is False

    written = empty.to_jsonable()["modules"][0]
    assert written["role"] == ""
    assert written != omitted.to_jsonable()["modules"][0], (
        "collapsing these two documents is exactly the 645-A-02 hole"
    )
    assert empty.sha256() != omitted.sha256()
    assert PresentationSpec.from_dict(
        {"modules": [written]}
    ).modules[0].role_stated is True


def test_e_a_stated_role_is_written_back_verbatim():
    """显式值原样保留：这条是上面两条的反例，防止「一律不写」凑绿。"""
    spec = PresentationSpec.from_dict(_document(role="power-entry"))
    module = spec.modules[0]
    assert module.role == "power-entry"
    assert module.role_stated is True
    assert spec.to_jsonable()["modules"][0]["role"] == "power-entry"
    assert PresentationSpec.from_dict(spec.to_jsonable()) == spec


def test_f_a_null_role_says_nothing_and_is_written_as_nothing():
    """`null` 与省略同义（633B-02 接受它作为「什么都没说」）。"""
    spec = PresentationSpec.from_dict(_document(role=None))
    assert spec.modules[0].role == ""
    assert spec.modules[0].role_stated is False
    assert "role" not in spec.to_jsonable()["modules"][0]


def test_g_a_module_built_in_code_still_writes_its_role():
    """代码里构造的模块保持历史写回（flag 默认 True），旧字节不变。"""
    spec = PresentationSpec(modules=[PresentationModule(id="pwr", parts=["R1"])])
    assert spec.to_jsonable()["modules"][0] == {
        "id": "pwr", "parts": ["R1"], "role": "",
    }
