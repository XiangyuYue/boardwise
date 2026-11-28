# 621D7 — VoltageSpacing 整规则垂切（任务书）

- 状态：**合同已冻结，实现中**。
- 归属：审查线；跨语言进程合同沿用 540C/621 既有底座，不新增 shared 语义。
- 上游计划：`tasks/621_review_rust_migration.md` §7（当前唯一下一步）。
- 参照验收：`tasks/621c_voltage_spacing_rust.md` §7、`tasks/621d_geometry_rust.md` §10、
  `tasks/621b_track_ampacity_rust.md` §9。

## 1. 这批做什么、不做什么

`VoltageSpacing.check` 在 `require` 下从「Python 编排 + 两个批进程（geometry 四变体 +
review-math 判据）」改为「**一个 rule 进程产出全部网对的完整判定**，Python 只渲染」。
off 路径一字节不动；UNKNOWN 行、priced 电压表、Finding 文案/身份/排序、报告与退出码全部留在
Python，且由同一段渲染代码服务 off/require 两条路径。

- **不**把 D1 几何距离或 621C required-spacing 判据复制成第二套：Rust 侧进程内调用
  `geometry::best_pair` 与 `review_math::required_spacing_mil`。
- **不**迁 priced 电压（合同 rails + architecture 枚举 + 地网谓词）与 UNKNOWN 行——它们依赖
  原理图 model 与 intent 合同，不是板文件能回答的（探查结论：ipc.py:561-656、2231-2262）。
- **不**动 `pour_connectivity`、TrackAmpacity、D2–D6 各域、off 路径任何函数。
- Finding 文案/evidence/target/排序、severity、沉默项、`rules_errored`、退出码：行为冻结，
  off/require 逐字节一致。

## 2. 行为基线（已核源码，非转述）

`VoltageSpacing.check`（`src/boardwise/rules/pcb/ipc.py:1813-1868`）：

1. `board is None` → `[]`；`ctx.model is None and not volts` → `[]`（给地定价之前）。
2. priced = drawn ∩ 合同/枚举电压，地网补 `(0.0, …)`；UNKNOWN = drawn ∧ rail ∧ 未定价，
   排在 findings 最前（net 字典序）。
3. 网对 = `sorted(priced)` 的 `i<j` 组合；每对经 `_one_pair` 产出 WARN/INFO/沉默/drop 之一。

`_one_pair`（ipc.py:1870-2090）判定序（**顺序即合同**）：

1. `measured = _gap(…, ignore=False)`：先 same-layer 行；为 `None` 时取 plan-view 行，
   **仅当**该投影 `shares_a_layer`（ipc.py:1592-1620）。
2. `_same_potential`（ipc.py:2182-2228）：双地网豁免；或 `|a-b|<=1e-9 ∧ measured 非 None
   ∧ overlapping ∧ distance<=0` 豁免。命中 → 沉默。
3. `measured is None` → 沉默（pour 盲区 / 跨层对，127b）。
4. `judged = max(|a|,|b|) if same_nominal else |a-b|`（`same_nominal = |a-b|<=1e-9`，swing bound）。
5. `needed = required_spacing_mil(judged)`；`None` → `_unknown_band` INFO（>1000 V）。
6. `measured.distance + 1e-9 >= needed` → 沉默（余量）。
7. `touching = overlapping ∧ distance<=0`；`pitch = within_one_footprint ∧ ¬touching`。
   pitch 时取 `external = _gap(…, ignore=True)`（同选择语义，作用于 ignore 变体）。
   `severity = INFO if pitch and (external_passes or external is None) else WARN`；
   `external_passes = external 非 None ∧ external.distance + 1e-9 >= needed`。

读数回读语义（measuremath.py:454-500 已钉，Rust 侧必须同口径读同一字段，不得复算距离）：

- `shared_layer_ids = sorted(layers_a ∩ layers_b)`；`shares_a_layer = 非空`。
- `overlapping = shared 非空 ∧ distance == 0.0`（distance 即该候选对的 capsule 距离）。
- `within_one_footprint = component_a 非空 ∧ component_a == component_b`。

## 3. 进程与 domain 形态

新子命令 **`rule`**（boardwise-cli），输入/输出同 tag **`boardwise.review-rule/1`**（geometry 先例）。
body 以 `name` 分派，本批唯一 name = **`pcb-voltage-spacing`**。不扩 `model`（documents/identity
root 不合）、不扩 `review-math`（纯函数不知网）、不扩 `geometry`（shared 内核另有消费者）。

输入文档（闭合 root：`schema/name/shapes/clearances/nets/pairs`）：

```json
{
  "schema": "boardwise.review-rule/1",
  "name": "pcb-voltage-spacing",
  "shapes":      [/* 与 geometry §3 逐字同形：radius/layers/component/isPour/rings */],
  "clearances":  [{"queryId":"c0","a":[...],"b":[...],"sameLayerOnly":true,"ignoreWithinComponent":false}],
  "nets":  [{"net":"GND","volts":0.0,"isGround":true}],
  "pairs": [{"queryId":"p0","netA":"+24V","netB":"GND",
             "sameLayer":"c0","sameLayerIgnore":"c1","planView":"c2","planViewIgnore":"c3"}]
}
```

- `shapes`/`clearances` 的记录词汇、解码与上限**复用** geometry（解码器提为 `pub(crate)`，
  禁止第二份 rings 解析）；`nets` 按 net 名唯一；`pairs` 的四个 queryId 显式给出，不靠位置约定。
- `nets[].isGround` 由 Python 按 `is_ground_net` 预先判定传入——Rust **不**实现网名谓词。
- `where`（电压出处文案）不进文档：Python 本地留有 priced 表，渲染自取。

输出文档（闭合 root：`schema/name/pairs`；行按请求序、queryId `p{i}` 回接）：

```json
{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing","pairs":[
  {"queryId":"p0","verdict":"shortfall","severity":"WARN","sameNominal":false,
   "judgedVolts":24.0,"requiredMil":4.0,
   "measured":{"a":12,"b":307,"distance":5.9843},
   "pitch":false,"external":{"a":null,"b":null,"distance":null}}
]}
```

- `verdict ∈ {"exempt_one_node","unmeasurable","band_unknown","pass","shortfall"}`，全覆盖五出口；
  exempt/unmeasurable/pass 行也回（沉默项可钉），`severity` 仅 shortfall/band_unknown 非 null
  （shortfall 为 WARN/INFO，band_unknown 恒 INFO）。
- **数字字段按 verdict 出场**（主代理裁定，对齐 rulejson 校验）：`judgedVolts` 仅在查过表的
  三出口（`band_unknown`/`pass`/`shortfall`）非 null；`requiredMil` 仅在表作答的两出口
  （`pass`/`shortfall`）非 null。豁免/不可测行两字段皆 null——行只携带该判定用过的数，
  沉默行不声明"本会在哪一档"。由此"不可测 ∧ >1000 V"角自然闭合：两字段皆 null，无冲突。
- `measured` 是被选中的读数（§2.1 的选择结果）；无读数时三字段全 null（三 null 同现，
  混合 null 拒绝——measuremath 既有口径）。`external` 仅 pitch 时可能非 null。
- `requiredMil` 可 null（band_unknown）；`judgedVolts` 为判定量（swing bound 已含）。

上限（与 geometry 同常量复用）：输入 64 MiB；clearances ≤ 4096；内部候选对 ≤ 16 000 000
（Python 侧先拒）；pairs ≤ 4096；超时 60 s。超限整批具名拒，不拆、不截、不 fallback。
空 pairs = 合法空答；但 `len(names) ≤ 1` 时 Python **不起进程**（既有纪律）。

## 4. Python 侧垂切

新模块 **`src/boardwise/core/rulejson.py`**（owner=审查线，登记 contracts/module-owners.json）：

- 文档构造复用 measuremath 的 shape 建造（从 `measuremath.clearances` 抽出
  `clearance_document(board, queries)` 公共建造段，geometry 域与 rule 域共用同一事实源，
  不许第二份 `_net_shapes` 遍历）；进程纪律复用 `core.reviewmath.run_document`
  （command=`"rule"`，4096/64 MiB/60 s）。
- 行校验：闭合字段、queryId 序、verdict/severity 词表、三 null 同现、索引 ∈ 该对所给区间、
  距离为有限 JSON float——全部具名 `ReviewMathBackendError` 拒，不 fallback。

`ipc.py` 改动（仅 require 分支）：

- `check` 中 `_spacing_batch`/`_clearance_batch` 两调用删除，改为一次
  `rulejson.voltage_spacing(board, priced, names)`；`mode=="require" and len(names)>1` 条件不变。
- `_one_pair` 拆「判定/渲染」：off 走既有 Python 判定；require 从行重建
  `measured`/`external`（经 measuremath 既有 `_clearance_result` 同口径）并取用行内
  verdict/severity/judgedVolts/requiredMil，**两条路径汇入同一段渲染代码**
  （statement/pitch_clause/message/evidence/target 一字节不复制）。
- `_same_potential`、`_gap`、`_unknown_voltage`、`_unknown_band`、`_rail_names`、
  `declared_voltages` 保持原名原签名——既有 monkeypatch 面（test_621c:689/703、
  test_621d:873/877、test_164c:268/292/319、test_87d:105）不得红。
- 退役：`_spacing_batch`、`_clearance_batch` 从 ipc.py 删除（生产已无调用方）；
  `rules/reviewmath.rust_required_spacings` 与 geometry 域保留（differential 与
  pour_connectivity 的真实消费面），其通道单测不删。

## 5. 测试重锚与新增

新文件 **`tests/test_621d7_voltage_spacing_rule.py`**：

1. off 三调用点不变、零进程；require 整规则**一进程**（argv 子命令=`rule`）。
2. 11 个合成形状（复用 test_621c `_cases()`）off/require `asdict` 逐字段全等 + severity 序列。
3. ROBOT 完整 Finding SHA = `3825637434044742e6e28a812e18f76b63ab1af8742b744f1d9d9695a339069d`
   off/require 双钉；`rules_errored==[]`；checksRun 一致。
4. 多行排序钉：≥3 行同板（UNKNOWN 名序在前、网对按 sorted 名序），断言 `[(severity, net_refs)]`。
5. 分支补钉：pitch 且 external None → INFO；同 footprint touching → WARN；
   同 nominal 不可测 → drop；swing bound 触发 band_unknown。
6. 负例：缺二进制具名拒；坏 schema/行字段/行数/重复 id/混合 null/非有限距离/未知 verdict 拒；
   超上限整批拒不拆；空批零进程；off 零进程；后端失败 → `rules_errored==["pcb-voltage-spacing"]`
   且退出码不变。
7. 变异哨兵：stub 把 311/311 判 0 V、丢 ignore 变体、逆序回行——必须红。

重锚（只许移动/改写，不许削弱断言）：

- `tests/test_621c_voltage_spacing_rust.py`：穿过 `check` 的 require 进程/计数断言移入 D7
  （stub 点改为 rule 通道）；`_spacing_batch` 直调测试改为 `rules/reviewmath.rust_required_spacings`
  通道单测；off 路径与 11 形状渲染测试原样保留。
- `tests/test_621d_geometry_rust.py`：geometry 域经 `measuremath.clearances` 直调与
  pour_connectivity 的测试原样保留；穿过 VoltageSpacing 的四变体进程断言移入 D7（一 rule 进程）。

Rust 侧：`rust/crates/boardwise-core/src/rule.rs`（文档解码 + name 分派 + 判定），
geometry 解码器提 `pub(crate)`；core 测试钉记录拒绝、五出口判定矩阵、**同源性**
（行内 distance 等于 `geometry::best_pair` 同文档答案、requiredMil 等于
`review_math::project_batch` 答案）；CLI 真进程测试钉 exit 0/2、envelope、stderr 空、
字节上限、cwd 无关（照 tests/geometry.rs 形态）。

## 6. 验收门槛（主代理执行，不转述）

1. Python 聚焦：621A/B/C/D1–D7 + 126c/516/127b/164c/87d + owner/layer/doc/hygiene 绿；
   Rust：fmt/Clippy/workspace 绿。已知其他线 4 条 test_540c CLI 红按归属披露，不陪跑。
2. 主代理 ≥2 项独立变异（建议：Rust same-potential 豁免错、pitch severity 映射错、
   Python 行→渲染映射漂移）先红后 `cp + SHA-256` 恢复并复绿。
3. 性能：ROBOT `VoltageSpacing.check` off/require 交替四轮去首对取 median，记录进程数、
   内部候选对与请求字节；不预设加速目标。
4. 旧 17 case differential 不变；Finding/报告/digest 行为冻结逐项核对 §2。
5. 文档同步：本文件 §7 验收记录、母计划状态、TASKMAP、review-line、PROGRESS、
   docs/rust-platform、module-owners。默认仍 `off`，不切 auto，不提交、不推送、不发布。

## 7. 验收记录（2026-11-26）

- **合同裁定一处**：R 侧初版「每行都出数字」与 P 侧 rulejson「沉默行带数即拒」冲突，ROBOT
  无豁免/不可测行未触发。主代理裁为**沉默行不携带数字**（`judgedVolts` 仅 band_unknown/
  pass/shortfall；`requiredMil` 仅 pass/shortfall），已钉入 §3 并由 R 侧
  `a_row_states_only_the_numbers_its_exit_used` 六行五出口钉死。
- **Python 聚焦**（主代理）：621A/B/C/D1–D7、126c/516/127b/164c/87d、owner/doc/hygiene
  18 文件 **661 passed in 29.48s**。其他线 4 条 test_540c CLI 红按归属披露，不陪跑、不称全绿。
- **Rust 三线**（主代理独立复跑）：`cargo fmt --check` 绿；`cargo clippy -- -D warnings`
  零告警；`cargo test` **386 passed / 0 failed**。rule 域 core 24 + CLI 真进程 7。
- **真二进制端到端**（主代理探针 `.tmp_621d7/`）：ROBOT off=require=冻结 SHA
  `3825637434044742e6e28a812e18f76b63ab1af8742b744f1d9d9695a339069d`，整规则**一个 rule
  进程**（655,792 bytes），`rulesErrored=[]`；11 合成形状经真二进制 **11/11 逐字段一致**
  （含双地豁免、同电位重合、跨层 drop、pitch INFO/WARN、>1000 V band_unknown）。
- **主代理变异两项**（先红后 `cp + SHA-256` 恢复）：
  ① Rust 丢 pitch external-none→INFO 从句 → 红 `a_pitch_with_no_outside_pair_at_all_is_an_info`，
  恢复 SHA `0930db4e…13fc0` 复绿（随后 R 收紧沉默行字段，其自身变异红 3 条并恢复
  `f7185042…0eee`）；② Python `_judged_from_row` 硬编码 WARN → 红 2 条 pitch-info 用例，
  恢复 SHA `68a49f0b…c007` 复绿（49 passed）。
- **性能**（ROBOT run_pcb_review 单规则，交替四轮去首对取 median）：off **1.4299095s**、
  require **0.8114915s**。对照 D1 基线 off 1.39595 / require 1.07519、621C 基线
  2.70767/2.66452——整规则合批后 require 首次显著低于 off（少一个进程 + Python 侧逐对
  计算消失）。进程数：每板 review 共 3 进程（2 model + 1 rule），规则自身恰 1；off 恒 0。
- **旧 differential**：**17/17**，双侧 SHA-256 均
  `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`，未变。
- **退役与重锚**：`_spacing_batch`/`_clearance_batch` 从 ipc.py 删除；`rules/reviewmath`
  required-spacing 通道与 geometry 域保留为 differential/pour_connectivity 的真实消费面，
  通道单测不删。off 路径函数名/签名/调用次数契约全部保持（621c:689/703、621d:873/877、
  164c、87d 四组 monkeypatch 门绿）。
- **未覆盖（具名）**：priced 网 >1024 对整批拒仅合成钉；auto 未开放；exe/pip 未携带 Rust
  二进制；真机未跑（R4）；CBB 块内部继续 unproven。默认仍 `BOARDWISE_RUST_REVIEW=off`。

## 8. 兼容矩阵与未覆盖项

| 维度 | 本批口径 |
|---|---|
| V3 / V4 | 与 D1 相同：输入为 BoardGeometry 派生 shapes，不新增容器读取；V4 多板沿用既有逐板编排 |
| `.epro2/.eprj2/.eprj3` | 不新增格式面；沿 D1/D6 既有覆盖 |
| 在线 / 离线 | 离线规则；在线采集层不变 |
| 单 / 多板 | 每板每 check 至多一进程；多板逐板编排不变 |
| 普通器件 / CBB | CBB 块内部未展开继续 unproven，不在本批宣称 |

未覆盖（具名）：priced 网 > 1024 对的整批拒绝只有合成钉；>1000 V swing bound 触发的
band_unknown 为新补钉；真实公司板不上真机（R4）。
