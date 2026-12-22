# 708C：官方 sections → 现有 flat census 严格投影（assembly 集成小批）

> 状态：工作树实现与聚焦验收完成；资产文档与 doc-claims 同步待文件 owner，未提交、未发布。

## ① 前因后果

`lcedaapply` 声明 baseline 当前因官方 snippet 只返回 `sections` 且仅含 Component/Wire 的少数字段而 `UNVERIFIED_BASELINE`。既有 `drawapply.guard_problems` 需要 flat 四电段+六绘段、`meta.available`，并对所有 `getState_*` 状态计算 primitive digest。Connector 已有 deepDump、全段读取和 V4 attribute-netlabel 回退。用户已批准做这批；目标不是第二套 census，而是让官方只读结果进入同一个 guard。错 digest、缺证据、身份不符仍零写。

## ② 当前树状态与基线

- HEAD `dae4761b…`，混合工作树；`lcedaapply.py` 开工前未修改，708A/B 的 parser/profile 改动不属于本批文件域。
- `test_lceda_apply.py` 基线 **70 passed in 0.45s**，日志 `evidence/708c/baseline.log`。
- `lcedaapply.py` 开工 SHA-256 `5BE21942823D8F0901F2EE968DC6A70CB475CACF89308C09D12BE2393FD51690`；TASKMAP 备份于 `.tmp_708c/backup/`。
- 不跑真机、全量、网络或公开 CLI；不调用任何真实工程。官方宿主实际可用性仍待独立真机批。

## ③ 文件域与禁触清单

实现子代理仅允许：

- `src/boardwise/engines/lcedaapply.py`
- 新建 `tests/test_708c_official_census.py`（可复用 `test_lceda_apply.py` 的 FakeHost/helper，但不修改该文件）

主代理拥有本任务书、`tasks/TASKMAP.md` 与 `evidence/708c/`。禁止修改 `drawapply.py`、connector、protocol、`lceda_cli.py`、其他测试/fixtures、docs、PROGRESS、CLI/DSH/Rust、真实工程和逆向包。不得新增公开 action/CLI verb、第二套 census 或布局/写回语义。

## ④ 公开合同、交付物与验收

### JS 只读采集

1. `_BODY_GEOMETRY` 对 components、wires、pins、netlabels、texts、buses、circles、rectangles、arcs、polygons 完整读取；沿用已证 getAllPrimitiveId/get 路径，必要时支持 connector 的 getAll 路径，任何异常具名，不将异常当空页。
2. 状态读取必须与 connector `deepDump` 同义：原型 getter、嵌套对象/数组、depth=4、maxArray=512 和显式截断形状；不能只取 X/Y/Net 后冒充完整状态。可选 `getState` 不存在可跳过，抛出异常要披露。
3. 只有 native `sch_PrimitiveNetLabel` 真正不存在时才允许 `sch_PrimitiveAttribute` 回退：`Key=='NET'`，或 wire 上非空 `Name==wire.Net`；wire/Key/Value/Parent 不可读、非数组、任何分类错误均不可判空。命名空间存在但读取失败不得回退。
4. `sections` 每段含 available/items/reason（或 readErrors），pageUuid 保留。该 snippet 仍只读，不增加写动作。

### Python 投影与 guard

5. `_verify_baseline` 先识别官方 sections 并投影为既有 flat geometry，再调用原 `_geometry_shape_problem` 和 `drawapply.guard_problems`；已是 flat 的输入保持旧行为。
6. 官方投影逐段要求：十个命名空间存在、available=True、reason/readErrors 为空、items 为 list、每项为 mapping 且 state 为 mapping；ID 取顶层 `primitiveId` 或 `state.PrimitiveId`，非空且段内唯一。pageUuid 必须与 expected 相同。
7. 任一缺段、不可用、reason/readError、非列表、坏 state、缺/重复 ID、错页都 `UNVERIFIED_BASELINE`，在第一个 place 前拒绝。不得把缺失段或错误当空列表，不得绕过 guard。
8. 不修改 `drawapply` 的 census/digest 算法，不新增 baseline 字段或公开输出合同。

### 必测证据

- **非空等价**：同一器件（含 value/OtherProperty）、折线、pin、netlabel 和绘图项，官方 sections 与 flat 的 `primitive_fingerprint` 和 digest 完全一致；同 baseline 可进入既有 guard 并执行 fake plan。
- 在上述页面单独改变折点或 digest，guard 返回问题且 `host.created=[]`。
- 空官方 sections 也可匹配既有 empty flat digest；现有 flat happy-path 不变。
- 缺段、available=false、非空 reason/readErrors、非 list、坏 state、缺 ID、重复 ID、错页分别零写。
- V4 attribute-netlabel 的合成 sections 与 flat 等价；source 含全部 namespace、deep dump、attribute/Key/Name/Parent 守卫字符串，但没有把 source 字符串当实测。
- 至少两项变异：①投影把缺段/重复 ID 放行，零写测试先红；②绕过 guard 或比较，错 digest 测试先红。cp+SHA 恢复。

### 聚焦范围

新 708C、`test_lceda_apply.py`、054/143d/574 census、相关 lceda adapter/transport、owner/layer；不跑全量或真机，不把 source 检查写成宿主能力。

## ⑤ 纪律与红线

零 git 写、零删除/移动、零全量、零真机、零网络、零 daemon、零依赖安装；不碰他人未提交文件，不改宽断言、不 skip/xfail、不用“未知=空”制造 happy-path。pytest 必带独立 basetemp；一个实现子代理，最多 40 步/30 分钟，单进程，无后台遗留。

## ⑥ 预算、兼容矩阵与交卷格式

交回≤1500字，列 diff、命令→汇总、变异红绿与 SHA、未覆盖项。主代理必须亲看 diff、独立测试/变异和非空指纹对拍。

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 官方 sections / flat | 非空/空合成等价与 guard 调用 | 真实宿主已验证或所有版本兼容 |
| 十段 / deep state | 完整合成状态、折线、标签、绘图项 | 只读少数字段也可证明 digest 兼容 |
| V4 netlabel | attribute 回退的合成等价 | native 缺失=空、读取失败也回退、真机已验 |
| baseline / 写 | 匹配可继续，错 digest/缺证据零写 | 放宽 UNVERIFIED_BASELINE、公开写入口或任意 baseline |
| netlist / NC / crossView / CBB | 未改 | 新电气或跨视图能力 |
| CLI / DSH / Rust / connector | 未改 | 新公开动作、工具或发布 |
| 全量 / 真机 / 视觉 | 未做 | 发布、真机或 P7/反激通过 |
