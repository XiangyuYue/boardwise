# 2026-12-22 夜间离线自动首稿追平冲刺验收报告（parity-sprint-1222）

> 范围：纯离线推进「原图/自动首稿追平 `easyedatool 0.3.1`」主线。今晚岳明确选择**暂不授权真机**，全程未连接 bridge/daemon/编辑器，未运行参考 `easyedatool.exe` 或任何会调用它的旧脚本（`BOARDWISE_NO_AUTO_DAEMON=1`）。
> 版本号保持 `0.6.8` 不变；本地 `main` 未 push。

## 1. 记账原则与三关边界

本报告严格区分以下维度，绝不混称「已追平 / 已交付」：

1. **上游声明 vs 零声明默认**：凡写了 `highFanout`、`seriesBranches`、`partTexts` 等上游显式声明后编译通过的结果，记为「显式上游声明后的自动编译」，不等于 `propose()` 裸输出零声明默认泛化。其中 `highFanout` / `seriesBranches` / `partTexts` 中的一部分已由上游纯函数 `enrich_auto_first_draft` 自动派生（仍属 opt-in 显式入口，未改默认 `propose()`）。
2. **离线 `LayoutPlan` 几何/连通尺 vs 原生真机三关**：离线编译 `ok=True`、hard/grammar 尺、连通回验属于自审与连通层；离线简化灰框渲染不等于原生字锚/symbol art。未经真机 `test v4` 落图回读，一律不计「原生真机验收通过」。
3. **机器闸 vs 视觉闸**：`TALL` 即典型案例——机器指标全绿但官方 `exits` 直出为 0 且视觉穿脚/穿字，视觉闸一票判废。

## 2. 15 题对标切片：显式上游声明后 15/15 离线通过

- 输入：`evidence/sch-parity-1220/first/P01..P08` 与 `evidence/sch-parity-1220/hiddenA/` 7 题。
- 原尺预算：框 `(0, 0, 1170, 825)`、1 档、1 候选、`time_budget_s=5`；信号与回流网线缺陷尺 `_axis_stem_defects`。
- 结果：15/15 离线通过（`ok=True`、hard=0、信号与回流缺陷均为空、0 网络标签、0 交叉）。

| 题组 | 达到离线全过所需的最小上游声明 | 声明来源 |
| --- | --- | --- |
| `P01`、`P02`、`P03`、`P06`（4 题） | 零额外声明 | 默认 `propose()` 裸输入即可 |
| `P04`、`P05` + 7 题留出（共 9 题） | 局部 signal 扇出 `>3` 成员时设 `labelPolicy.highFanout="wire"` | `enrich_auto_first_draft` Rule A 自动派生 |
| `P07`（1 题） | 派生的 `seriesBranches`（唯一干净私有中点串联链） | 引擎窄合同内联 + `enrich_auto_first_draft` Rule B 派生；裸 `first` 未声明输入仍严格 abstain 保持基线哈希不变 |
| `P08`（1 题） | `partTexts={"U1":"left"}` | `enrich_auto_first_draft` Rule C（宿主 ≥3 同向横脚且传 `profiles`）自动派生 |

补充验证：

- 主代理用真实 `enrich_auto_first_draft` 跑外部 15 个输入：`15/15 PASS`（读数目录 `.tmp_p08_spec_probe/enriched_v2/` 与 `.tmp_parity_now_1222/measure_report.json`，均为本地未跟踪产物）。
- 未声明 `first` 裸输入几何哈希保持 `57c335e6ecdf…` 不变；`hiddenA` 7 题裸输入不变。

## 3. 068D 四功能题首稿状态与 D2 / D3 读数

权威输入：`evidence/sch-parity-1220/modules/exact_run/inputs/{ldo,mcu,opto,flyback}/`（`time_budget_s=15`）。以下为离线 `LayoutPlan` 层读数（本地报告 `.tmp_068d_stab_1222/stability_report.json`、`.tmp_068d_stab_1222/SUMMARY.md`、`.tmp_opto_068d_1222/report.json`）。

### 3.1 D2 局部稳定性（优于参考当年倒序表现）

| 题目 | 等宽改值（改值前后对比） | 倒序声明（绝对与相对核心坐标） |
| --- | --- | --- |
| LDO（改输出电容 `C2`） | 输入侧 0 器件变、0 导线变、0 旗标/标签/结点变 | 不变 |
| MCU | 0 变 | 不变 |
| 光耦 | 0 变 | 不变 |
| 反激 | 0 变 | 不变 |

- 对照参考当年倒序移动读数：2/4、8/9、2/5、12/19 件移动；本题集四题倒序均为 0 移动。
- MCU 同网完整 `exact` 组差异来自 `role_siblings` 自动补 `U1.63`/`U1.64` 的既有设计合同（068F1，scope 26/26），非随机漂移。
- 边界：以上为离线 `LayoutPlan` 层结果，未做原生执行与真机视觉验收。

### 3.2 D3 光耦属性位移

- `partTexts` 生成 `U1` 位号 + 值共 2 条 `attributeMoves`，目标点等于预留框左下角，器件本体不动。
- 诚实项：GND 干线有 **2 段偏移 10 单位**，未达到「全导线不动」，记为部分达标。

### 3.3 光耦候选 B（纯规格三字段改善，未改编译器）

当前 `main` 基线已不是 `REFUSE`（`ok=True`、12/12、hard=0），但存在 6 个网络标签、`OPT_OUT` 走标签、`SIG` 偏锚 53.25、值框压本体 -2.5、`VCC_5V` 无旗。

仅在上游规格写三字段（`textPlacement="native-attr"`、`labelPolicy.highFanout="wire"`、`partTexts={"U1":"above"}`）后：

| 指标 | 基线 | 三字段纯规格 |
| --- | --- | --- |
| 连通 / hard | 12/12，hard=0 | 12/12，hard=0 |
| 连续实线 | 未达标 | **3/3** |
| 值框与本体间隙 | -2.5（压本体） | **+10.5** |
| `SIG` 锚偏移 | 53.25 | **17.75** |
| 交叉 | — | **0** |
| 网络标签 | 6 | 0（`OPT_OUT` 改走实线） |

主代理已亲眼目检离线渲染图（`.tmp_opto_068d_1222/renders/`），确认干净可读。`VCC_5V` 仍受下述旗 profile 资产缺口限制。

### 3.4 剩余 `grammar` 非零的真实根因：`PWR-VCC_*` 旗 profile 缺口

- LDO（`grammar=2`）缺 `PWR-VCC_5V`、`PWR-VCC_3V3`；MCU（`grammar=1`）缺 `PWR-VCC_3V3`；光耦（`grammar=1`）缺 `PWR-VCC_5V`。
- **更正假设**：电路里这些网络的 `class` 已经是 `"power"`，**不是 class 标错**；`grammar` 非零是因为 `profiles` 缺少这些电源旗符号的实测 profile。补 profile 后离线验证 `grammar=0`、`VCC` 正常变旗。
- 离线克隆替身只证明因果，符号身份未验证，**严禁拿替身落真机**。按岳今晚裁决，未做真机测量。

### 3.5 Test V4 反激默认四岛自动首稿

- 默认四岛首稿当前 `ok=True`，但存在 15 条 `grammar relation-broken`，跨岛 `COMP` 靠网络标签连接（S-15 跨岛零铜限制），岛内走线绕行，尚未达到「一眼认出反激」的零额外声明默认泛化。
- 分账纪律：四岛默认与三岛对照为 11/11，两者分开记账，不把三岛对照或加声明结果混称为四岛默认通过。

## 4. 判废与未解项（如实保留，不塞编译器补丁）

### 4.1 `TALL`（去耦高电容柱）视觉闸判废

- 分支 `task/tall-decap-column-1222`（tip `fa70e07b89ec607ab6024458d63e98d5c8eba239`）：机器指标 `ok=True`、hard/grammar=0、连通 24/24、`near` 满足，且 31/31 原有出图输入 `geometry_sha256` 逐字节不变。
- **判废依据**（主代理亲自看图 + 官方尺复验，读数 `.tmp_integration_1222/tall_lead_review.json`）：
  1. 官方 `exits` 尺电源/回流直出 `0/24`；
  2. VCC 干线沿 `U1` 脚尖穿连，另一干线直接穿过 `GND 10/11/12` 脚号文字；
  3. 电容逆序 `C6..C1` 排列，线长 1420。
- 处置：**不合入 `main`**。worktree `.tmp_wt/tall-decap-column-1222` 与分支保留作为判废原型证据（账本状态已 `release`），判废图与报告另备份于 `.tmp_integration_1222/tall_rejected_keep/`。回收该 worktree 或删除分支仍需岳批准。

### 4.2 `SP2GAP` / `SP3` 与电源标签边界

- 参考项目在这类题靠 VCC/GND 网络标签取巧；boardwise 合同禁止 power/gnd 挂网络标签（069 sec.7），坚持旗标纪律，不照抄标签捷径。
- `SP2GAP`：根因为普通 `style=flag` 旗盒未进 `router.flag_walls` 且同网豁免自穿旗体；经 3 次最小内存补丁均只是冲突搬家，决定**不往编译器塞补丁**。
- `SP3`：加 `partTexts` 可出候选，但 `cross=2`、`bends=9`，直出不达标，未通过验收。

## 5. 编译器减重审计结论（刀口结论）

审计报告见本地 `.tmp_slim_audit_1222/required_report.md`：

- **Tier-0 可安全直删死代码实测 = 0 行**：613 个顶层函数中 606 个生产可达，其余 7 个（共 500 行 `_seat_first_*`）被单元测试直接调用。去掉 docstring 后重复函数仅 4 对、合计约省 15 行，不值得改调用点冒险。
- 编译器真实体量来自巨型函数（`_build_one_variant` 1,278 行）与四大板块（各 5k–7.7k 行）。
- **今晚纪律执行**：未往编译器堆新优化算法。唯一引擎侧改动是候选 A 窄合同（单模块 3 件 3 网、`mixed-island`、私有中点两件链 `seriesBranches`）下 `_inline_series_direction` 内联方向——属明确缺口补最小缺口，未声明裸输入严格 abstain。其余追平突破全部放在上游规格层（`enrich_auto_first_draft`）。
- **后续建议**：纯等价的巨型函数拆分/模块减重列为追平后的独立重构里程碑（须配全量差分与哈希不动闸），不在冲刺期混做。

## 6. 今晚已合入本地 `main` 的关键提交

- `cbfa1a9688a55446c00e5fe86502066bf4cc0c80`：上游显式 opt-in 纯函数 `boardwise.engines.intentproposer.enrich_auto_first_draft`（+247/-0，默认 `propose()` 与 CLI 未动，不 import `drawcompiler`；新测试 29 项 + 原 propose 回归 80 项全绿；Rule C 变异先红后主代理 SHA 还原复验）。报告见 `docs/verification/auto-spec-enrich-1222/REPORT.md`。
- `69fd6ec309783a3b1698ecfd55032f007181e6bc`：`boardwise-draw` 两份 SKILL 同步新增 `§0A.4 上游首稿声明补全`（两份逐字节一致）与 `handoff.md` 更新。
- 文档偏移修复（`tasks/draw-line.md` 优先级回到 12-22 自动首稿追平，`tasks/shared-platform.md` 默认非 `main` 任务 worktree，新增 `tests/test_doc_drift_1222.py` 4 项并做队列对调变异先红）。
- v0.6.8 的 18 个基线红全部清零（owner 3、DSH `review finalize` 1 改 AST 可达断言、717K + `test_doc_claims` 14 钉到 commit `5210975` blob CRLF 还原字节并与活 `drawcompiler.py` 解耦）；实测 `test_717k` 43 passed、`test_doc_claims.py` 主仓 119 passed / 1 skipped（worktree 环境另 1 skip），owner/DSH/治理全绿。
- 候选 A（P07 串联内联）窄合同合入；`AGENTS.md` / `workspace-conventions.md` / SKILL / `handoff.md` 同步新 git 授权与已合入 worktree 及时回收纪律。
- 治理收尾：所有已合入本地 `main` 的任务 worktree（含 9 个 `doc-wave1-*` 旧残留）已送 Windows 回收站并 `git worktree prune`（分支 ref 保留未删）；蜂群账本 active 任务为 0。

## 7. 距离 `0.6.9 RC.1` 的剩余清单与需岳拍板项

### 7.1 剩余技术差距（按优先级）

1. ~~电源旗符号实测 profile~~ **（已于 2026-12-22 夜在 `/test v4` 真机实测完成并入库跟踪，见 `docs/verification/pwr-vcc-profiles-1222/REPORT.md`）**：`PWR-VCC_5V`/`PWR-VCC_3V3` 实测 profile 与合并助手、overlay 已就绪；离线生产尺下光耦（零额外声明）、MCU（`native-attr`）、LDO（`native-attr` + `sidePreferences.output=bottom`）`grammar` 均归零、`hard=0`、连通达标（离线层）。剩余为整页原生落图三关验证与上游默认出单链接入。
2. **Test V4 反激「一眼认出反激」默认泛化**：解决四岛默认首稿的 15 条 `grammar relation-broken`、跨岛 `COMP` 连接与岛内绕行，在不往编译器堆补丁的前提下优先从分岛/`PresentationSpec` 声明策略上游突破。
3. **零声明默认泛化比例提升**：把目前依赖 `enrich_auto_first_draft` 显式 opt-in 的规则，评估哪些可安全进入 Agent 默认出单链路（仍不直接改默认 `propose()` 的裸行为合同）。
4. **`SP2GAP`/`SP3` 类局部几何缺口**：只在证明是明确缺口且不破坏既有 31 题哈希/合同时再评估最小补法，否则维持上游声明绕行。
5. **原生真机三关与发布验收**：在 V4 `test v4` 做真机落图、回读连通核对与原生视觉验收；`0.6.9 RC.1` 发布前按发布闸完成 L2（及发布要求的 Python/Connector/DSH/Rust 组件验收），L3 全量须岳明确授权。

### 7.2 需岳拍板事项

1. ~~电源旗真机测量目标工程~~ 已完成：`/test v4`（岳 2026-12-22 裁定），daemon 默认写白名单已改 `test v4`，`PWR-VCC_5V`/`PWR-VCC_3V3` 实测 profile 已入库（`docs/verification/pwr-vcc-profiles-1222/`）。下一步请确认是否授权在 `/test v4` 新页做 LDO/MCU/光耦**整页原生落图三关**验证。
2. `0.6.9 RC.1` 版本号 bump 与发布时机（当前保持 `0.6.8`）。
3. `push` 时机（当前本地领先 `origin/main` 16 个提交，全部未 push），以及判废未合入 worktree `.tmp_wt/tall-decap-column-1222` 与分支 `task/tall-decap-column-1222` 是否允许回收/删除。

## 8. 更正与判废说明（光耦输入夹具共地问题，后续批次补记）

本报告 §3.2、§3.3、§3.4 和 §7.1 中关于「光耦」离线几何读数（`P08`/`opto` 切片、三字段配方、`native-attr` 结果）所使用的 `evidence/sch-parity-1220/modules/exact_run/inputs/opto/circuit.json` 是合成夹具（`note = "D1 synthetic, no source annotations"`），它把光耦 `U1.2`（LED 阴极）和 `U1.3`（光敏管发射极）写进了同一个 `GND` 网。

- 岳随后明确指出：**光耦隔离两侧绝不能共地**，两端地接在一起违反光耦的隔离物理意义。因此上述基于共地合成输入的光耦离线指标只代表几何/文法层读数，**不代表物理正确的光耦隔离电路画通**，也不作为交付依据；原报告中把光耦当作正面追平案例的表述按此更正判废。
- 完整根因见 `docs/verification/optocoupler-review-gap-1222/REPORT.md`（含为何 `review`/`checkup`/`draw apply` 对该共地不报违规的实测证据）。
- 物理正确的完整闭环隔离光耦电路（输入侧 `PGND`、输出侧 `GND` 严格分地）的同题参考工具对照与 V4 真机三关验收见 `docs/verification/parity-isolated-opto-1223/COMPARISON.md`。
