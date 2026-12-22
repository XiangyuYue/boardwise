# auto-spec-enrich-1222 — 显式 opt-in 的上游 `PresentationSpec` 丰富函数

基线 `52059bb1ddb560a54cdafa621826ea7567ce0b9f`（`task/auto-spec-enrich-1222`）。
只改白名单三文件：`src/boardwise/engines/intentproposer.py`（+247 / -0，既有函数体零改动）、
`tests/test_first_draft_spec_enrichment.py`（新建，自包含 29 项测试）、本报告（新建）。

## 1. 语义与边界（为什么不动 `propose()` 与 CLI）

`intentproposer.py` 模块 docstring 79–81 行与 `docs/draw-agent-assets.md` 的默认草稿合同明确：
`propose()` 不写 `labelPolicy` / `seriesBranches` / `partTexts` 等字段；已有
`tests/test_109_intent_proposer.py`、`tests/test_623b_intent_proposer.py` 钉住默认行为。
因此本批只**新增一个显式 opt-in 纯函数**，不修改 `propose()`、任何现有函数体或 `__all__`
（导出表面不变；调用方以具名导入 `from boardwise.engines.intentproposer import
enrich_auto_first_draft` 使用）。不接 CLI 参数、不接 DSH 新工具；后续接入须由 Integrator 按
shared / 插件纪律另批。

```python
_LOCAL_FANOUT_THRESHOLD = 3  # 与 drawcompiler.HIGH_FANOUT 按值对齐，不 import 编译器

def enrich_auto_first_draft(
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    profiles: Mapping[str, Any] | None = None,
    *,
    fanout_wire: bool = True,
    series: bool = True,
    host_text: bool = True,
) -> PresentationSpec:
```

纯函数：不改 `circuit` / `presentation` / `profiles`，返回新 `PresentationSpec`；无规则触发时
返回值与输入值相等。只写上游声明字段，不写坐标、锁、`userLocks`、offset、rotation；不 import
`drawcompiler`（`Mapping` 来自 `collections.abc`，`SeriesBranch` 来自已有
`..core.presentationspec` import）。`profiles` 元素可为 `SymbolProfile` 对象或含 `"pins"` 的
dict（私有 `_profile_pins` / `_pin_direction` 同时兼容属性与映射键）。

### 三条规则（独立开关、严格触发/abstain）

| 规则 | 触发（全部成立才写） | 写入 | Abstain（一律不碰对应字段） |
|---|---|---|---|
| A `fanout_wire` | `circuit.nets` 中至少一个 `cls == "signal"` 且 `len(members) > 3` | `labelPolicy.highFanout="wire"`，用 `replace(label_policy, ...)` 保留其余字段 | 无 signal 网超过阈值（P01–P03/P06/P07/P08 保持原值） |
| B `series` | `series_branches` 为空、`user_locks` 为空、`grammar_ref=="mixed-island"`；恰 1 个非空 module 且 `core` 非空、`len(parts)==3`；`circuit.parts` 恰 3 个唯一 id 且 `set(module.parts)==part_ids`；所有网成员可解析为 `owner.token` 且 owner 为电路件；存在**恰好 1 个**候选链：中点 `M` 为 signal 且恰 2 成员（两不同非 core 件 `pf`/`pt` 各一脚），`pf`/`pt` 总脚成员数各恰 2 且各只触 2 网，`pf` 另一端 `F` 为 signal、恰 2 成员且 owner 集 `{core,pf}`，`pt` 另一端 `T` 为 `gnd` 且恰 1 成员（owner 为 `pt`），`F/M/T` 两两不同；`set(module.parts)=={core,pf,pt}` | `SeriesBranch(id=f"series-{F}-{T}", from_net=F, to_net=T, parts=(pf,pt), middle_net=M)` | 任一条件不满足；0 个或 ≥2 个候选；已有用户 `seriesBranches` 或 `userLocks`；非 3 件干净电路；成员不可解析/外来 owner |
| C `host_text` | `profiles is not None` 且为 Mapping；恰 1 个非空 module 且 `core` 非空；`core` 尚不在 `part_texts`；电路存在该 `core` 件，其 `symbol_ref` 在 profiles 中查到；profile `pins` 长度 ≥ 3，且**全部** pin `direction` 同为 `"left"` 或同为 `"right"` | `partTexts[core] = "left"`（全 right）或 `"right"`（全 left），保留 `part_texts` 其它已有键 | 无 profiles / 查不到 profile / 少于 3 脚 / 方向混合或非水平 / `core` 已有 partTexts 条目 |

用户显式声明优先：已有非空 `seriesBranches` 时规则 B 完全不进入；`partTexts` 中已有 `core`
键时规则 C 不改，其它件键原样保留；规则 B 在候选数为 2 时整组 abstain，不挑第一个。幂等：
对已 enriched 的 spec 再次调用（`seriesBranches` 非空、`core` 已在 `partTexts`、
`highFanout` 已为 `wire`）结果 `to_jsonable()` 与 `sha256()` 不变。

> 关于「≥2 个竞争候选」的诚实说明：在「干净 3 件电路（core + pf + pt）」且每个非核心件
> 恰 2 脚 / 2 网的限制下，数学上不可能同时出现两个不同的合法候选链（两候选都必须消耗
> 同一对非核心件的全部两脚，无脚留给 `F` 或 `T`）。实现仍严格要求 `len(candidates) == 1`；
> 测试既构造了自然的 5 件双链电路（`_series_candidates` 实测返回 2 个候选，公开函数 abstain），
> 又在干净 3 件电路上用 monkeypatch 强制返回两个相同候选，验证 `len == 1` 守卫拒绝而不取首项。

### 类型 / 序列化往返

`SeriesBranch` 字段注解 `parts: tuple[str, str]`，派生时传 tuple；三个端到端用例与专门测试均断言
`PresentationSpec.from_dict(copy.deepcopy(rich.to_jsonable())) == rich`、
`loaded.to_jsonable() == rich.to_jsonable()`、`loaded.sha256() == rich.sha256()`，且输出
`to_jsonable()` 无 `x`/`y`/`coordinates`，`userLocks == []`。`LabelPolicy` 用
`dataclasses.replace` 保留 `local/crossModule/stub/...` 全字段。

## 2. 官方尺负控与三组自包含端到端读数

测试文件全部内嵌合成输入（`_series_raw` / `_fanout_raw` / `_host_raw`，对应 P07 串联、
P04 并联高扇出、P08 四脚全右宿主形状），不读 `evidence/`、`.tmp` 或任何外部路径；官方尺通过
`import test_p3_rail_stems as ruler` 复用 `ruler._pin_for`、`ruler._DIRECTIONS`、
`ruler._axis_stem_defects`，期望元素为 `(member, net.id, netlist.pin_points[member],
(mx,my))`，其中 outward 轴由 `transform_point(dx, dy, rotation=part.rotation,
mirror=part.mirror, ox=0.0, oy=0.0)` 得到。

**官方尺负控**（`test_official_ruler_negative_control_rejects_perpendicular_first_leg`）：
tip `(10,20)`、outward `(1,0)`，垂直首段 `[(10,20),(10,30)]`（沿 y 偏移 10）→
`_axis_stem_defects` 返回非空 `axis:` defect；直线段 `[(10,20),(20,20)]` → `[]`。

| 用例 | 状态 | ok / cands | hard / grammar / labels | crossings / bends | 官方尺直出 | 连通性 |
|---|---|---|---|---|---|---|
| P07 串联（未 rich 对照） | base | True / 1 | 0 / 0 / 0 | 0.0 / 3.0 | 5 脚中 2 defect（U1.1 toe 转向 `(0,-10)` 等） | — |
| P07 串联（enriched：`series=1`，`from=OUT,middle=MID,to=GND,parts=(R1,R2)`，policy 仍 `label`，partTexts `{}`） | rich | True / 1 | 0 / 0 / 0 | 0.0 / 1.0 | **5/5 空 defects**（OUT/MID/GND 全脚） | 5/5 wired，pin_group 与声明一致；5 脚同 y（760），x 沿 U1.1<R1.1<R1.2<R2.1<R2.2 单调；OUT/MID 单段水平 2 点线 |
| P04 并联高扇出（未 rich 对照） | base | True / 1 | 0 / 0 / **4** | 0.0 / 0.0 | 7 脚中 4 defect（如 U1.1 disconnected） | — |
| P04 并联高扇出（enriched：`highFanout="wire"`，series `0`，partTexts `{}`） | rich | True / 1 | 0 / 0 / **0** | 0.0 / 1.0 | **7/7 空 defects** | 7/7 wired，4 脚 OUT 组 + 3 脚 GND 组精确匹配 |
| P08 四脚同侧宿主（未 rich 对照） | base | True / 1 | 0 / 0 / 0 | **1.0** / 4.0 | 12 脚中 7 defect（U1.2 toe 转向等） | — |
| P08 四脚同侧宿主（enriched：`partTexts={"U1":"left"}`，policy 仍 `label`，series `0`） | rich | True / 1 | 0 / 0 / 0 | **0.0** / 5.0 | **12/12 空 defects**（8 signal + 4 GND） | 12/12 wired：PA/PB/PC/PD 每组恰 U1.x+对应件脚；GND 组 R1.2/C1.2/L1.2/D1.2 |

（读数由 `test_first_draft_spec_enrichment.py` 断言并另以同构探针复核；`wire_length` 分别
P07 190→135、P04 160→330、P08 140→685，均来自官方 `readability.check` 的 `soft_metrics`。）

## 3. 必跑测试：命令 → 汇总行原文 → 退出码

全部经 `E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo
E:\boardwise\.tmp_wt\auto-spec-enrich-1222 ...` 单进程串行执行。

1. 新增测试（L0 quick，`--timeout-seconds 300 tests/test_first_draft_spec_enrichment.py`）：
   - 汇总行原文：`29 passed in 2.58s` / `L0 quick passed  3.18s ...`（run `quick-97b1831458`）
   - 退出码：`EXITCODE=0`
2. 默认 `propose()` 合同与层/owner 回归（L1 focused，`--timeout-seconds 300`）。合并条目
   `focused-3590bd1c2b` 返回 `80 passed in 34.93s` / `L1 focused passed  35.59s`，退出码 0
   （80 恰等于下列 7 文件之和；日志命令行只显示首个 target，故又逐文件单独各跑一遍确认）：

| 目标文件 | 汇总行原文 | 退出码 | run id |
|---|---|---|---|
| `tests/test_109_intent_proposer.py` | `26 passed in 0.35s` / `L1 focused passed  0.91s` | 0 | `focused-58b757bc91` |
| `tests/test_623b_intent_proposer.py` | `5 passed in 0.24s` / `L1 focused passed  0.86s` | 0 | `focused-ce90b2df6f` |
| `tests/test_p07_series_inline.py` | `7 passed in 0.28s` / `L1 focused passed  0.86s` | 0 | `focused-f0306fb65a` |
| `tests/test_owner_rules.py` | `16 passed in 9.27s` / `L1 focused passed  9.82s` | 0 | `focused-a811a7a32e` |
| `tests/test_layer_rules.py` | `9 passed in 18.51s` / `L1 focused passed  19.07s` | 0 | `focused-2813286c60` |
| `tests/test_540_cli_draw.py` | `10 passed in 0.31s` / `L1 focused passed  0.90s` | 0 | `focused-2bf36b6218` |
| `tests/test_p3_rail_stems.py` | `7 passed in 0.58s` / `L1 focused passed  1.17s` | 0 | `focused-f18fb3a81d` |

合计 26+5+7+16+9+10+7 = **80 passed，0 failed，0 skip**；每个文件单独退出码均 0。
`test_109_intent_proposer.py` 与 `test_623b_intent_proposer.py` 一行未改、全部通过，证明默认
`propose()` 行为未动。

## 4. 变异验证（备份 + SHA-256 还原，未用 git checkout/restore）

备份：`.tmp_auto_spec_1222/intentproposer.py.bak`（gitignored）。
原文件与备份 SHA-256 均为
`73E146D494BA3189E9DE3AE5D171B31B12BACB7637BCB7A03A59B0160C313DDC`。

- **M1（打掉规则 B 串联派生）**：把 `_derive_series_branch` 的
  `if candidates is None or len(candidates) != 1:` 临时改为
  `... len(candidates) != 999:`（使唯一候选也 abstain）。
  变异后文件 SHA-256 `CFDECCD111F64FE199DFB46F34B3E2B0DFED6DEA886CC8AFB72FE42F8B04D5C6`
  （确认已写盘且变化）。跑新增测试（`quick-0da85445e2`）：
  - 红汇总行原文：`3 failed, 26 passed in 2.42s` / `L0 quick failed  2.97s`，退出码 `1`
  - 首个失败为端到端串联用例：`tests/test_first_draft_spec_enrichment.py:304: AssertionError:
    assert 0 == 1`（`series_branches` 为空）；其余两个失败为依赖串联派生的开关/确定性用例；
    23 项 abstain/保留/负控等其余测试（含非串联 abstain 参数组）仍绿。
  - `Copy-Item -Force` 还原后 SHA-256：
    `73E146D494BA3189E9DE3AE5D171B31B12BACB7637BCB7A03A59B0160C313DDC`（`M1_SHA_MATCH=True`）。
- **M2（打掉规则 A 高扇出为实线的因果效果）**：把规则 A 内的
  `label_policy=replace(result.label_policy, high_fanout="wire")` 临时改为
  `... high_fanout="label"`。变异后 SHA-256
  `0185DE0A8B402162FD0442157533FD5B53199404C2BF71552AD65AA5D761C0F6`（确认已写盘且变化）。
  跑新增测试（`quick-f7a24c8a6b`）：
  - 红汇总行原文：`3 failed, 26 passed in 2.44s` / `L0 quick failed  2.99s`，退出码 `1`
  - 端到端并联用例在真实编译输出上失败：`tests/test_first_draft_spec_enrichment.py:274:
    AssertionError: assert [LayoutLabel(...)] == []`（`assert plan.labels == []`，`Left contains
    4 more items`，标签重新出现）；另外开关/阈值测试失败。
  - `Copy-Item -Force` 还原后 SHA-256：
    `73E146D494BA3189E9DE3AE5D171B31B12BACB7637BCB7A03A59B0160C313DDC`（`M2_SHA_MATCH_ORIG=True`）。
  - 还原后 `git diff --numstat HEAD -- src/boardwise/engines/intentproposer.py` 为
    `247  0`（与变异前一致）。

## 5. 确定性 / 顺序无关与评测保留项

- 同一输入连续两次调用 `to_jsonable()`、`sha256()` 逐字节相等；对 enriched 结果再次调用幂等。
- 倒序 `modules[0].parts`（P07）后派生字段完全一致（`seriesBranches` 的 id/parts 顺序、
  `part_texts`、`label_policy` 不变）；把倒序输出的 `modules[0].parts` 仅还原为原声明后，整份
  enriched spec 的 `to_jsonable()` 与正序逐字节相同。**编译器既有行为**：正/倒序编译出的
  parts 姿态与 segments 完全一致（同为内联 5 脚），但 `LayoutPlan.geometry_sha256()` 不同，
  因为该摘要密封 presentation 源哈希（倒序输入使 `spec.sha256()` 不同）；按任务书不手改
  module.parts 顺序，特此如实记录。
- 未解决、明确不在本批范围：`SP3 / SP2GAP / TALL` 或光耦引擎缺口；未改 `drawcompiler.py` /
  `placement.py` / `pagecompiler.py`（纯上游规格丰富，不触发引擎证据三连）；离线简化 profile
  与预览不代表原生 symbol art 或真机验收；真机、bridge、push、merge 均未触碰。
