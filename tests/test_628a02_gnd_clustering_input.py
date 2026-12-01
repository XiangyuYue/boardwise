"""628A-02/G3：单模块 ``compile()`` 必须把文档的 ``gndClustering.radius`` 灌进预算。

前因：053f 的 `gndClustering` 是**文档语句**，pagecompiler 逐模块把它搬进
``module_budget``（`pagecompiler.py` L787），但 standalone `compile()` 入口只搬了
`railClustering.radius`（548M），`gndClustering` 一条语句因此对单模块编译逐字节无效：
P5 文档写 ``gndClustering:{radius:60}``，侦察实测与不写时同图。本批只把**已有的**灌入
补齐，分簇算法（`_gnd_clusters` / `_cluster_radius_for`）、文法角色与默认值一行不动。

夹具不自造：直接复用 548M 的真宿主/5 脚返回轨场景（`tests/test_548m_rail_clustering.py`
的 builder），它已含 548M 的既有读数（无键几何哈希 `57e87566d051…`）。三条钉法：

1. 文档写 60 + 裸预算 ⇒ 预算里读到 60、`_gnd_clusters` 真的被调用、地网按 60 分簇、
   每簇一枚旗标；
2. 调用方 explicit 写 100 + 文档 60 ⇒ 仍 100（文档不覆盖显式值），图上与只写 100 相同；
3. 文档无键 ⇒ 预算 0、`_gnd_clusters` 一次不调、几何哈希与改前逐字节相同。
"""

from __future__ import annotations

from dataclasses import replace

import test_548m_rail_clustering as m548

from boardwise.engines import drawcompiler as dc

#: 无键（预算 0）的几何哈希：548M 已记录的同一读数（`PRE_548M_GEOMETRY`），本批不得动。
NO_KEY_HASH = "57e87566d051ed4461bcac0a3ebb985ca9735919246fffb3f268a23a5d225f04"
#: 文档写 60 后的实测几何哈希（修后重编译量得；修前这条用例在 budget 读数上先红）。
GND60_HASH = "00c1335a8f3d322ea5f4f1946b4cd9536f214a14e69f08dff48db1b31ec0aae2"
#: 调用方显式写 budget=100、文档 60 时的几何：与只写 budget=100 相同。
EXPLICIT_100_HASH = "42561e76b0c035d434c499b9eae98c8616c8d2b41493d0bf97bf6a1590d3f35a"
#: 只写 railClustering=100：548M 的既有路径，gnd 由 rail 半径分簇。
RAIL_100_HASH = "cd7fe90daa9f8d73af29d6d63057abf26cad565b060b0eaec1d886404f69f21c"
#: 同时写 railClustering=100 与 gndClustering=60：较大者规则，仍是 100。
RAIL_100_GND_60_HASH = "286781f862ad86365183fc878a20d6dfc05342434111b72a54409aa6edfa7394"
#: 5 个返回轨焊盘在半径 60 下的实测分簇（`dc._gnd_clusters` 的产物，成员序列表）。
GND60_CLUSTER_SIZES = [1, 1, 3]


def _compile(spec, budget=None):
    """Real ``compile()``; records the budget each net's radius was read from."""
    budget = budget if budget is not None else m548._budget()
    radii: list[tuple[float, float, str]] = []
    splits: list[float] = []
    real_radius = dc._cluster_radius_for
    real_clusters = dc._gnd_clusters

    def radius_spy(seen_budget, net_cls):
        radii.append((
            float(getattr(seen_budget, "rail_cluster_radius", 0.0) or 0.0),
            float(getattr(seen_budget, "gnd_cluster_radius", 0.0) or 0.0),
            net_cls,
        ))
        return real_radius(seen_budget, net_cls)

    def clusters_spy(points, radius=dc.GND_LOCAL_RADIUS):
        splits.append(float(radius))
        return real_clusters(points, radius)

    dc._cluster_radius_for = radius_spy
    dc._gnd_clusters = clusters_spy
    try:
        result = dc.compile(m548._circuit(), spec, m548._book(), budget)
    finally:
        dc._cluster_radius_for = real_radius
        dc._gnd_clusters = real_clusters
    assert result.ok, [(f.category, f.subject, f.detail) for f in result.failures]
    plan = result.best()
    assert plan is not None
    return plan, radii, splits


def _gnd_segments(plan):
    return [segment for segment in plan.segments if segment.net == "RET"]


def _gnd_length(plan) -> float:
    return sum(
        abs(b[0] - a[0]) + abs(b[1] - a[1])
        for segment in _gnd_segments(plan)
        for a, b in zip(segment.points, segment.points[1:])
    )


# ------------------------------------------------ 文档 60 必须生效（本批的因果项）


def test_the_documents_gnd_radius_reaches_the_bare_budget():
    """文档写 `gndClustering=60`、调用方给裸预算 ⇒ 预算读到 60，地网按 60 分簇。

    修前：`compile()` 只搬 `railClustering`，这里的 ``gnd_cluster_radius`` 恒为 0，
    `_gnd_clusters` 一次都不被调用，5 脚返回轨仍是改前的一枚旗标 + 整条母线。
    """
    plan, radii, splits = _compile(m548._spec(None, 60.0), m548._budget())

    gnd_reads = [item for item in radii if item[2] == "gnd"]
    assert gnd_reads, radii
    assert {item[1] for item in gnd_reads} == {60.0}, (
        "the document's gndClustering.radius must be in the budget the split reads "
        f"(reads: {radii})"
    )
    assert splits and set(splits) == {60.0}, splits

    pads, groups = m548._clusters(plan, "RET", 60.0)
    assert len(pads) == 5
    assert [len(group) for group in groups] == GND60_CLUSTER_SIZES, groups
    flags = m548._flags(plan, "RET")
    assert len(flags) == len(groups) == 3, [(flag.x, flag.y) for flag in flags]
    # 分簇真的发生了：535 的簇注记在场，且地网段长比整条母线短。
    assert [note for note in plan.notes if "535" in note]
    assert _gnd_length(plan) == 115.0, _gnd_length(plan)
    assert plan.geometry_sha256() != NO_KEY_HASH
    assert plan.geometry_sha256() == GND60_HASH


def test_an_explicit_budget_wins_over_the_document():
    """调用方 explicit budget=100 + 文档 60 ⇒ 仍是 100，文档不覆盖显式值。"""
    budget = replace(m548._budget(), gnd_cluster_radius=100.0)
    plan, radii, splits = _compile(m548._spec(None, 60.0), budget)

    gnd_reads = [item for item in radii if item[2] == "gnd"]
    assert gnd_reads and {item[1] for item in gnd_reads} == {100.0}, radii
    assert splits and set(splits) == {100.0}, splits
    assert len(m548._flags(plan, "RET")) == 2
    assert plan.geometry_sha256() == EXPLICIT_100_HASH


# ------------------------------------------------ 无键：预算 0、图逐字节不变


def test_without_the_key_the_budget_stays_zero_and_the_drawing_is_unchanged():
    """文档无 `gndClustering`：预算 0、分簇一次不调、几何哈希与改前逐字节相同。"""
    plan, radii, splits = _compile(m548._spec(None, None), m548._budget())

    assert splits == [], "0 就是关：分簇函数不许被调用"
    assert {item[1] for item in radii} == {0.0}, radii
    assert len(m548._flags(plan, "RET")) == 1
    assert _gnd_length(plan) == 565.0
    assert plan.geometry_sha256() == NO_KEY_HASH


# ------------------------------------------------ rail 灌入与较大者规则：一行不动


def test_a_document_rail_radius_still_clusters_the_ground():
    """只写 `railClustering=100`：548M 的灌入不变，gnd 仍由 rail 半径分簇。"""
    plan, _radii, splits = _compile(m548._spec(100.0, None), m548._budget())

    assert splits and set(splits) == {100.0}, splits
    assert len(m548._flags(plan, "RET")) == 2
    assert plan.geometry_sha256() == RAIL_100_HASH


def test_rail_and_gnd_keys_keep_the_larger_radius_rule():
    """同时写 rail=100 与 gnd=60：`_cluster_radius_for` 的较大者规则不变，仍 100。"""
    plan, _radii, splits = _compile(m548._spec(100.0, 60.0), m548._budget())

    assert splits and set(splits) == {100.0}, splits
    assert len(m548._flags(plan, "RET")) == 2
    assert plan.geometry_sha256() == RAIL_100_GND_60_HASH
