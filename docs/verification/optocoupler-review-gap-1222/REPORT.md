# 为什么原理图审查对光耦共地「能够通过」——根因调查报告（optocoupler-review-gap-1222）

> 性质：**查因批**。本批只读代码与归档、做内存受控实验，**未修改 `src/boardwise/` 任何生产代码、规则或编译器**，未把任何变异写入磁盘。遵守挖洞与修复分批：下文第五节只列修复建议，是否另开规则缺口批由岳裁定。
> 保密说明：样本归档里的真实场景工程名、板名一律不写，模型内板子按 `boards[i]` 下标指代；本地未跟踪证据路径一律用行内代码表示。

> **后续修复状态（2026-12-23）**：本文记录的是修复前（含已发布的 `v0.6.9-rc.1`）的盲区现状。经岳批准，`conn-optocoupler-shared-return` 审查规则已由规则批 `opto-iso-rule-1223` 补进本地 `main`（验证记录见 [../opto-iso-rule-1223/REPORT.md](../opto-iso-rule-1223/REPORT.md)）。已发布的 `v0.6.9-rc.1` 预发布附件不含该规则；本地 `main` 的规则修复新提交须岳另行批准后才推送远端。

## 0. 一句话结论

光耦两端地接在一起（实测 `U18`/`U16` 的 pin 2 与 pin 3 同为 `GND`）在现有审查与落图链里**不会触发任何 `ERROR` 或 `WARN` finding**，原因是四层叠加，而不是某一个开关没开：

1. **规则集里根本没有「光耦隔离两侧禁共地」这条规则**：默认 `BUILTIN_RULES` 共 23 条，全部是复位、上下拉、NC/must_connect、去耦、RC/LDO 参数、电压域、选型等规则，没有检查光耦两侧地域关系或「指定两脚禁同网」的原理图规则。
2. **facts 四态协议把「货架没资料」挡在 `Finding` 之外**：`PC817` / LCSC `C7437` 不在 `blocklib/parts.json`（货架共 **109** 条，按 `PC817`、`C7437` 检索均 **0 命中**）。`conn-*` / `pwr-*` / `decap-*` 等 L2-facts 规则对无货架 facts 的 IC 按四态协议返回 `UNKNOWN`，由 `rules/unproven.py` 记为未证实/缺资料行，**不产生 `Finding`**，更不产生 `ERROR`。
3. **普通 `boardwise review` 的退出码只看 `ERROR` 计数，且根本不计算 `completion`**：非空模型传死 `"complete"` 进退出码函数，0 条 `ERROR` 就 **exit 0**；`checkup` 即便报 `incomplete`，拒因也只是「缺手册/PCB 一致性/未分诊」等，从不点名光耦共地；`parts accept-unknown` 接受未审后 verdict 为 `complete-with-open-items`，同样保持 **exit 0**。
4. **画图的自审与落图闸各管一段，都不判「源拓扑在物理上对不对」**：`draw apply` 的新增 findings 闸只比 `run_review` 产生的 `Finding` 签名集合增量（`ERROR` 必拦、`WARN` 无 `--force` 拦、`INFO` 永不拦，`UNKNOWN`/unproven 不在集合里）；`verification` 只验证「落画布 == plan == 源 CircuitSpec」**一致性**——源网表写成了共地，忠实画成共地反而一致性通过。画图文法里只有反激专用 `flyback` 文法拒绝「两地域并一网」，本次光耦用的 `mixed-island` 文法没有这条拒绝。

## 1. 样本与实测证据

### 1.1 共地样本事实

本地未跟踪归档 `.tmp_pwrcal_1222/live_aa_export.epro2`（00:39 从活测试工程导出的历史快照）经 `boardwise.cli._parse_archive` 解析后，`boards[3]` 上实测有两只共地光耦：

| 位号 | MPN | LCSC | pin 1 | pin 2 | pin 3 | pin 4 |
| --- | --- | --- | --- | --- | --- | --- |
| `U18` | `PC817X2NIP0F` | `C7437` | `NET2` | `GND` | `GND` | `NET1` |
| `U16` | `PC817X2NIP0F` | `C7437` | `NET4` | `GND` | `GND` | `NET3` |

对 PC817 四脚封装而言，1/2 脚是发光二极管侧（阳极/阴极），3/4 脚是光敏三极管侧（发射极/集电极）。把 pin 2（LED 阴极）和 pin 3（光敏管发射极）接进同一个 `GND`，等于让光耦两侧参考地直接共地，失去电气隔离意义。

### 1.2 默认规则集无隔离规则

实测 `boardwise.engines.review.BUILTIN_RULES` 共 **23 条**（无 DesignIntent 时不新增不同规则）：

`xtal-load-caps`、`shunt-sense-link`、`path-sampling-bias`、`conn-duplicate-designators`、`conn-nc-and-must-connect`、`conn-library-pins`、`pwr-supply-on-known-domain`、`pwr-domain-vs-range`、`path-ldo-dropout`、`decap-required-caps`、`param-led-current`、`param-divider-output`、`param-rc-cutoff`、`param-value-mpn-match`、`conn-usb-cc-pulldown`、`pwr-cap-voltage-rating`、`path-ldo-dissipation`、`arch-rail-voltage-clash`、`arch-opendrain-pullup`、`arch-nrst-closure`、`arch-sense-bias-closure`、`sel-tvs-standoff-rail`、`sel-ldo-fixed-output`。

对 `src/boardwise/rules/` 全部规则类做 AST/文本检索：没有任何原理图光耦隔离规则或「指定两脚禁共网」规则；`光耦`/`optocoupler`/`PC817` 命中只出现在 PCB 侧规则文件，与原理图审查无关。

### 1.3 受控内存对照实验（`run_review`）

实验脚本：`.tmp_pwrcal_1222/review_blindness_experiment.py`（输入 `.tmp_pwrcal_1222/live_aa_export.epro2`，只对 `boards[3]` 跑 `review.run_review(model, board_uuids={...})`；内存修改后均已还原，未写盘）。

| 实验 | 操作 | 总 findings 数 | `U18` 名下 findings | 结论 |
| --- | --- | --- | --- | --- |
| 基线（共地） | `U18` pin 2 = pin 3 = `GND` | **6**（4 条 `param-rc-cutoff` + `U15` 的 `decap-required-caps` 1 条 + `sel-ldo-fixed-output` 1 条） | **0** | 共地完全不产生 finding |
| 变异 A（解共地） | 内存中把 `U18` pin 3 `.net` 改为独立 `SEC_GND` | **6**（`diff=False`，与基线完全一致） | **0** | 引擎对「pin 2/pin 3 是否共地」**零区分能力** |
| 阳性对照 | 内存中把 `R18.value` 改为 `'999k'` | `param-value-mpn-match` 在 `R18` 上 **从 0 变 1** | — | 引擎确实在正常遍历评估该模型，不是空跑 |

## 2. 为什么三条「审查/落图闸」都放行

### 2.1 普通 `boardwise review`：退出码恒看 `ERROR` 数，无 `completion` 概念

实测命令：

```text
.venv/Scripts/python.exe -m boardwise.cli review .tmp_pwrcal_1222/live_aa_export.epro2 --json .tmp_pwrcal_1222/review_cli_report.json --md .tmp_pwrcal_1222/review_cli_report.md
```

实测读数：

- 控制台汇总：`findings: 0 ERROR, 2 WARN, 7 INFO`（2 条 WARN 为 `U15` 的 `decap-required-caps` 和另一块板的 `xtal-load-caps`），`U16`/`U18` 名下 0 条；
- 进程退出码：**`REVIEW_EXIT=0`**；
- JSON 顶层键只有 `['summary', 'findings', 'power_paths']`，**没有 `completion` 字段**。

代码依据：

- `src/boardwise/cli.py:1677`（`_cmd_review` 返回处）：
  `return _exit_code_with_verdict(1 if counts["ERROR"] else 0, "incomplete" if read_nothing else "complete")` —— 只要模型非空，传给退出码函数的 verdict 就是写死的 `"complete"`，基准退出码仅由 `counts["ERROR"]` 是否为 0 决定。
- `src/boardwise/cli.py:1095-1114`（`_exit_code_with_verdict`）：只在 `verdict == "incomplete"` 时把 0 抬成 3；文档字符串明确 `complete-with-open-items` **保持 exit 0**。
- `src/boardwise/rules/facts.py:1-40` 文件头协议：L2-facts 规则读 `core.parts` 货架与电压域推断，无 facts 时说 `UNKNOWN` 并指明缺什么事实，驱动资料收集优先级——**它本来就不把 UNKNOWN 变成违规 Finding**。`src/boardwise/rules/unproven.py:428` 的 `unproven_outcome` 负责把这些记成未证实结果。

### 2.2 `boardwise checkup`：会报 `incomplete`，但拒因与「光耦共地」无关

实测命令：

```text
.venv/Scripts/python.exe -m boardwise.cli checkup --file .tmp_pwrcal_1222/live_aa_export.epro2 --out .tmp_pwrcal_1222/checkup_aa
```

实测读数（`.tmp_pwrcal_1222/checkup_aa/report.json`）：

- 进程退出码 `CHECKUP_EXIT=1`，`summary.exitCode = 1`，`completion.verdict = "incomplete"`。
- `completion.verdictWhy` 原文要点：
  1. `112 项 ERROR`（全部是 `pcb-footprint-consistency`：测试工程里原理图位号未同步到 PCB 的既有板级一致性错误）；
  2. `23 颗器件缺手册未审`；
  3. `2 条 warning 待分诊`；
  4. `2 块板读出 0 器件`（空板覆盖）；
  5. `解析丢弃 1 项记录/定义`；
  6. `PCB DRC 未运行`（`drc.pcb.checked=false`，开放项披露）。
  **没有任何一条提到光耦、地网络或隔离失效。**
- `unreviewed_parts`（共 23 颗）中确实包含 `U14`、`U16`、`U18`：三者 `mpn` 均为 `PC817X2NIP0F`、`supplier` 为 `C7437`、`reasons` 均为 `["货架没有这颗料"]`、`onShelf: false`，列出的 `missingFacts` 是 `supply_pins`/`required_caps`/`nc_pins`/`must_connect` 等通用 IC facts；`needs_datasheet` 里这三颗的 `dependentFindings` 只有 `pcb-footprint-consistency` 这类封装一致性项，没有共地拓扑项。

进一步用生产函数 `cli._completion_body` + `cli._exit_code_with_verdict` 在**干净基线**（0 ERROR、无无关覆盖缺口）上做分情况验证：

| 场景 | `_completion_body` verdict | `_exit_code_with_verdict(0, verdict)` |
| --- | --- | --- |
| `U18` 缺货架 facts 仍在 `unreviewed` | `incomplete`（拒因是「缺手册未审」） | **3** |
| 同一共地电路，但 `C7437` 有货架 facts（或不经该资料门禁） | `complete` | **0** |
| 工程师对缺手册执行 `parts accept-unknown`（`src/boardwise/cli.py:3710-3715` 规则） | 上限 `complete-with-open-items` | **0**（`cli.py:1106-1114`） |

也就是说，`checkup` 的 `incomplete` 只能告诉你「这颗料没手册、没审全」，**不能当成「查出了光耦共地」**；补齐手册资料或做未审接受后，共地本身仍然不会把它挡在 exit 0 之外。

### 2.3 `draw plan` / `draw apply`：只审「画得像不像 plan、网表是否忠实于源」和「有没有新增 Finding」

- **新增 findings 单向闸**：
  - `src/boardwise/cli.py:32547-32561` `_baseline_findings`：直接取 `run_review(model, intent=intent)` 的 `_finding_signature` 集合。
  - `src/boardwise/cli.py:32625-32651` `_new_findings_verdict`：`ERROR` 拦保存（`--force` 也不豁免），`WARN` 在未传 `--force` 时拦，`INFO` 永不拦（只写 note 报告，如 `param-rc-cutoff` 测量行）。
  - 因为光耦共地连一条 `Finding` 都不产生，`grown = after - baseline` 里自然**没有光耦相关 `ERROR`/`WARN`**。`draw apply` 也完全不调用 `_completion_section`，不看 `completion.verdict`。
- **落图一致性验证 `verification`**：核对真机读回的器件、值、导线/旗标与 `ChangePlan` 和源 `CircuitSpec` 一致。源 `CircuitSpec` 本身写了 `GND` 共网时，画成共地即判 `verification.ok=True`。这道闸的职责是「防画错计划」，不是「替源电路纠错」。
- **可读性自审 `readability.check` / `draw lint`**：管几何可读性、文字/旗标避让、机械连接与部分文法义务。连接义务由所选 `grammarRef` 和 `PresentationSpec` 决定。

### 2.4 画图文法里有隔离检查，但只在 `flyback` 文法，不在 `mixed-island`

- `src/boardwise/engines/grammar/flyback.py:55-56` 明确列出拒绝项：
  `circuit-invalid — the two ground families are one net (isolation gone: this is a contradiction in the connections, not a missing fact)`，并在义务中声明「双地分族（PGND / SEC_GND）各自统一、绝不连通」。但它要求反激变压器/开关/副边整流等锚点结构（`flyback.py:23-63`），是给完整反激用的。
- 光耦对标题用的 `mixed-island`（`src/boardwise/engines/grammar/mixed_island.py:1-45`）只是 `ic-periphery` 的策略子类（放宽 `require_core_supply=False` 与 `allow_unowned_branches=True`），没有任何光耦隔离地域约束。
- `src/boardwise/core/netdomains.py` 的 `domain_of` 按网名判域（`PGND` → `'power'`，`GND` → `'logic'`）。当源 `circuit.json` 把 `U1.2` 与 `U1.3` 写进同一个网名 `GND` 时，模型里它们已经是同一个 `Net` 对象，靠「两脚所在网地域不同」工作的逻辑也拿不到两个不同的网去比较。`src/boardwise/core/islands.py` 只读 `PresentationSpec.islands` 里声明的 `bridge` 角色，也不负责判定电路拓扑分岛。

## 3. 源数据是怎么把共地带进来的 + 参考工具对照

### 3.1 对标 `opto` 输入本身就是共地合成夹具

`evidence/sch-parity-1220/modules/exact_run/inputs/opto/circuit.json`（`operatingConditions.note = "D1 synthetic, no source annotations"`）第 5 个网写的是：

```json
{ "id": "GND", "class": "gnd", "members": ["U1.2", "U1.3", "R3.2", "C1.2"] }
```

即夹具作者把 LED 阴极 `U1.2` 和光敏管发射极 `U1.3` 写进了同一个 `GND`。同一目录的 `flyback/circuit.json` 里光耦 `U5` 则是分开的：

- LED 侧（1/2 脚）：`1 = LED_A`（经 `R9` 接 `SEC_12V`），`2 = LED_K`（接 `TL431` 的 `U4.2`，TL431 另一端 `U4.3` 回 `SEC_GND`）；
- 光敏管侧（3/4 脚）：`3 = PGND`（原边功率地），`4 = COMP`（原边补偿/反馈控制）。

也就是说，**隔离光耦在物理上 1/2 脚属于一侧回路、3/4 脚属于另一侧回路，两边必须各自闭环到各自的地**；合成 `opto` 夹具把两侧回路混在一个 `GND` 网上，后续沿用该夹具自然就把共地带进了图里。

### 3.2 参考工具 `easyedatool 0.3.1` 同样不报共地

实测用本机参考程序 `easyedatool 0.3.1`（仅离线 `gen`/`render`/`erc`，不连编辑器）对同一份共地 `opto` 输入（`evidence/068d1c/fixed/opto/base/design.toml`）生成工程并跑 ERC：

- 默认 `erc`：0 致命、0 错误、2 警告——警告只是 `VCC_5V` 与 `SIG` 的「单引脚导线（SHOWDANDLING）」，**没有一条指 `U1` pin 2/pin 3 共 `GND`**；
- 加 `--pins` 查引脚类型冲突：多出的只是合成符号未填 pinType 导致的 `Undefined 类型的引脚接在一起` 提示，`GND` 网只按普通网络列出 `U1.2、U1.3、R3.2、C1.2`，**同样没有隔离规则判它错**（本地读数见 `.tmp_pwrcal_1222/iso6_ref_exact/ref_iso6_summary.json` 的 `common_ground_opto_erc_pins`）。

这印证了一个事实：**「光耦隔离两侧不得共地」属于器件应用/拓扑语义规则，通用 ERC（嘉立创 DRC 口径）和没有建模这条语义的审查器都不会自动判它。**

## 4. 附：今晚 `Board4` 4 件隔离输入落图页为什么也不合格（如实披露）

今晚在 `Board4` 页（uuid `b1f689513a5a254b`）落过一版改成 `PGND`/`GND` 分离的 4 件电路（`R1`、`U1`、`R2`、`C1`）。主代理事后亲眼查看原生 PNG 并解析 Protel2 网表，确认该页**也不合格、不作交付**（证据已移本地隔离区 `.tmp_pwrcal_1222/rejected_common_ground_evidence/`，当前页数据 `.tmp_pwrcal_1222/bad_page_*.json`）：

1. 电气上 Protel2 网表确实是分开的：`PGND = {U15-2}`、`GND = {C7-2, U15-3}`，没有共地；
2. 但视觉上 `localLabelObligations` 把本该直连的 `AN`（`R1.2`↔`U1.1`）和 `OPT_OUT`（`U1.4`/`R2.2`/`C1.1`）拆成 5 单位短桩+标签，没有器件间直连铜线；
3. 宿主没有独立 net-label 图元，落图走「导线 `Name` 属性」通道后，可见的 `OPT_OUT` 标签落在 `X=356`，而它所属导线在 `x=280..285`（漂离 **71 单位**到空白处），其余 2 个 `OPT_OUT` 标签 `ValueVisible=false`——违反 `boardwise-draw` §5A「每条不连续导线都要有可见去向、不能删掉读者理解连接所需的信息」；
4. `SIG` 网只有 `R1.1` 一个脚（无输入源驱动的悬网）；且原对标 `opto` 的 `R3` 下臂也在简化时被删掉了。

教训：光耦两侧不仅要地分开，还要**各自形成完整有逻辑的电流回路（有输入来源、有限流、有上拉/负载、有输出去向），信号走直连铜线、地电源走清晰旗标**。这也是随后重做 6 件完整闭环隔离光耦通道的原因。

## 5. 修复建议（供岳裁定是否另开批，本查因批未实施）

1. **新增原理图「光耦隔离两侧禁共网/禁共地」规则**（属规则/拓扑语义新增，走 `tasks/shared-platform.md` 集成锁与规则线派单）：
   - 不能写「同一 IC 任意两脚不许同地」这种一刀切（普通 IC 多脚共地是正常的）；必须绑定**隔离耦合器件语义**（光耦/数字隔离器）与**两侧引脚分组**（如 PC817 的 `{1,2}` LED 组 vs `{3,4}` 光敏管组）。
   - 两侧地网身份相同，或两侧引脚经当前网表落入同一电气连通组，即报 `ERROR`；识别不出隔离器件或引脚分组时按四态协议报 `UNKNOWN`/unproven，不伪装通过。
   - 配套补 `C7437`（PC817）货架 facts（引脚功能分组、典型 LED 电流/CTR 范围等）作为事实底座，但注意：**只补货架不加隔离规则仍然查不出共地**。
2. **落图前确定性拓扑闸**：在 `draw preflight` / `draw compile` / `draw plan` 对声明或识别出的光耦隔离边界增加「两侧地网不相交」检查（可参照 `flyback` 文法已有的 `circuit-invalid: two ground families are one net` 思路，抽象成通用隔离边界合同而非塞进 `mixed-island` 特判）；`draw apply` 保留现有 findings 增量闸作为兜底。
3. **隔离器件跨带画法表达**：光耦在 `PresentationSpec` 里应有显式的跨带 `bridge` 角色与两侧地族约束（类似 `flyback` 的裁决 e/f），让编译器原生按「两侧各回各地、光耦唯一跨带」布局，而不是靠单岛通用外设猜测。
4. **标签可见性一致性**：走导线 `Name` 属性承载标签时，保证每个需要读者看到的独立导线都有**贴近载体的可见名字**（或优先直连铜线减少断点），不再出现「电气靠隐藏属性连通、可见标签漂在远处」的假连通图面。

## 6. 本批证据清单

- 根因实验与探针脚本（本地 `.tmp_pwrcal_1222/`）：
  - `.tmp_pwrcal_1222/review_blindness_experiment.py`（基线 / 解共地变异 / R18 阳性对照）
  - `.tmp_pwrcal_1222/repro_review_on_common_gnd.py`
  - `.tmp_pwrcal_1222/review_cli_report.json`、`.tmp_pwrcal_1222/review_cli_report.md`（普通 `review` 实测报告，退出码 0）
  - `.tmp_pwrcal_1222/checkup_aa/report.json`（`checkup` 实测 `report.json`，`completion.verdict=incomplete`、退出码 1）
  - `.tmp_pwrcal_1222/bad_page_geometry.json`、`.tmp_pwrcal_1222/bad_page_netlist.json`（`Board4` 4 件页的 live 几何与 Protel2 网表）
  - `.tmp_pwrcal_1222/iso6_ref_exact/ref_iso6_summary.json`（参考 `easyedatool` ERC 含 `--pins` 对照输出）
