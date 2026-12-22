# 参考项目 `easyedatool 0.3.1` vs boardwise：同一套隔离光耦电路同题对比（parity-isolated-opto-1223）

> 起因：岳要求「用那个参考项目画一遍，再用我们的项目画一遍，好好对比一下」，并给出两条硬标准：
> 1. 光耦隔离两侧**绝不能共地**、不能拉大段跨隔离回环，「该分开的时候分开」；
> 2. 最终要呈现一套**完整的有逻辑的一套原理图**。
> 本文全部对比基于**完全相同的电路拓扑、完全相同的引脚编号与网名、同一台机器实测**；参考项目只在本机离线跑 `gen`/`render`/`erc`/`netlist`（不连编辑器），boardwise 在 V4 测试工程 `test v4` 新独立板落真机并回读。

## 1. 先讲清楚电路本身：为什么叫「完整有逻辑」

光耦 PC817 内部是 **1/2 脚发光二极管（阳极 1、阴极 2）** 与 **3/4 脚光敏三极管（集电极 4、发射极 3）** 通过光耦合，电气上本应隔离。因此隔离光耦要画对，两条边必须各自闭环到**各自的地**，不能两边共 `GND`：

| 侧 | 回路路径 | 地网与地旗 |
| --- | --- | --- |
| 输入侧（原边 / LED 侧） | 输入端子 `J1`（`TJL1-2`）pin 2 → `R1`（`1k` 限流）→ `U1`（PC817）pin 1 阳极 → LED → pin 2 阴极 → `PGND` | `PGND`（`domain_of = 'power'`），2 面圆地 `Ground-PGND` 旗 |
| 输出侧（副边 / 光敏管侧） | `VCC_5V` 电源旗 → `R2`（`4.7k` 上拉）→ `OUT_SIG`（`U1` pin 4 集电极、滤波电容 `C1` 上端、输出端子 `J2` pin 1）；发射极 `U1` pin 3 → `GND`；`C1` 下端、`J2` pin 2 也回 `GND` | `GND`（`domain_of = 'logic'`），3 面三横地 `Ground-GND` 旗 |

- 共 **6 个器件、14 个引脚、6 个网**。`IN_SIG`（`J1.2, R1.1`）、`LED_A`（`R1.2, U1.1`）各 2 脚，`OUT_SIG`（`U1.4, R2.2, C1.1, J2.1`）4 脚——**没有任何一个单引脚信号悬网**；`VCC_5V` 由电源旗供电（正常轨表达）。
- 原对标输入 `evidence/sch-parity-1220/modules/exact_run/inputs/opto/circuit.json` 是合成夹具，把 `U1.2` 与 `U1.3` 写进同一个 `GND`（加上单脚 `SIG`、删掉 `R3`），这是今晚第一版把光耦画成共地的数据源头。该输入已被判废，旧报告已补更正段；本对比不使用它作为交付拓扑。

### 引脚编号与网名（两边严格一致）

- `J1`（输入端子）：pin `1` = `PGND`，pin `2` = `IN_SIG`（与 `TJL1-2` 在 180° 姿态下 pin 2 居上、pin 1 居下的物理位置对应，使信号走上行直通、地走下支路，互不交叉）；
- `R1`：`1 = IN_SIG`，`2 = LED_A`（`1k`）；
- `U1`：`1 = LED_A`，`2 = PGND`，`3 = GND`，`4 = OUT_SIG`（`PC817`）；
- `R2`：`1 = VCC_5V`，`2 = OUT_SIG`（`4.7k` 上拉）；
- `C1`：`1 = OUT_SIG`，`2 = GND`（`1nF` 滤波）；
- `J2`（输出端子）：pin `1` = `OUT_SIG`，pin `2` = `GND`。

`easyedatool` 的输入 `.toml` 见 `ref/easyedatool_iso6_1blk.toml`（单岛块 `B0`）与 `ref/easyedatool_iso6_2blk.toml`（左右两功能块 `B_IN`/`B_OUT`）；boardwise 的输入见 `inputs/circuit.json`、`inputs/presentation.json`、`inputs/profiles.json`。两边 CSV/Protel 网表分组实测一致（参考 CSV 见 `ref/easyedatool_iso6_1blk_netlist.csv`，本页 Protel2 分组见 `post_audit.json`）。

## 2. 三张并排图：先看图再谈指标

### A. 参考项目 `easyedatool 0.3.1`（单岛输入，`23 ms` 生成）

![参考 easyedatool 单岛 6 件隔离光耦](ref/easyedatool_iso6_1blk.png)

### B. 参考项目 `easyedatool 0.3.1`（左右两功能块输入，`20 ms` 生成）

![参考 easyedatool 双岛 6 件隔离光耦](ref/easyedatool_iso6_2blk.png)

### C. boardwise 最终落图（`test v4` 新独立板 `Board5` / `Schematic6` / 页 `P1`，原生渲染）

![boardwise 最终隔离光耦原生渲染](native_final.png)

> 补充对照：参考项目画**原共地合成夹具**（`opto`）的图见 `ref/easyedatool_common_ground_opto.png`；boardwise 本次自动初稿微调前的原生图见 `native_base_auto.png`。

## 3. 硬指标逐项对比（全部实测读数）

| 维度 | 参考 `easyedatool` 单岛（`iso6_1blk`） | 参考 `easyedatool` 双块（`iso6_2blk`） | boardwise 最终（`test v4` 真机页 `4b4a637a79066b0d`） |
| --- | --- | --- | --- |
| 执行层与速度 | 离线 Rust 引擎直接生成 `.eprj3`/`.esch2`，`gen` 23 ms、`render` PNG 38 ms，极快 | `gen` 20 ms、`render` 38 ms，极快 | 离线编译器出几何 + bridge 驱活宿主落图、回读、保存、原生渲染（秒级到分钟级；两者执行层不同，不拿 ms 硬比快慢） |
| 光耦符号 | 合成方框（写 `CAT/AN/EM/COL` 字母） | 合成方框 | EasyEDA 库原生 `PC817X2NIP0F` 符号（二极管、发光箭头、光敏三极管与内部隔离虚线完整可见） |
| 器件间信号铜线 | **0 根器件间直连铜线**：全部靠 40 单位短桩上的网络标签配对（线载标签 **8 个**：`IN_SIG`×2、`LED_A`×2、`OUT_SIG`×4） | 同样 **0 根器件间直连铜线**、**8 个线载标签** | **3 个信号网全部实线铜直连、0 个信号网络标签**：`IN_SIG` 一段直线、`LED_A` 一段直线、`OUT_SIG` 一条连续水平铜干线（带 2 个结点圆点分别接 `R2` 上拉和 `C1` 滤波） |
| 电源 `VCC_5V` | `extract` 记为 `VCC_5V` 旗条目、图面为带字短桩引线；其自带 ERC 报 **`VCC_5V` 单引脚导线警告（`SHOWDANDLING`）** | 同样 **1 条警告** | 正式电源旗（`Power-5V` 字形、蓝色 `VCC_5V` 文字在旗上方可见），本页 `draw lint` **0 ERROR / 0 WARN / 0 INFO** |
| 地旗与网名 | `PGND`（2 面）与 `GND`（3 面）分开（做对），普通三横地符号 + 下方网名文字，各自短桩直接下挂 | 同左（5 面地旗分开） | `PGND` 用 `Ground-PGND`（圆地）+ 下方可见 `PGND` 字（全在左半侧），`GND` 用 `Ground-GND`（三横地）+ 下方可见 `GND` 字（全在右半侧），**字形 + 文字双区分**；各自本地 L 引线，不拉跨页地母线 |
| 信号阅读顺序与布局 | 器件原点 x：`J1(190) → U1(350) → C1(590) → J2(830)`，`R1` 在 **x=950（甩到输出端子 `J2` 右边）**、`R2` 在 `(950, 第二行)`——`J1→R1→U1` 输入链在图面上完全断开 | 第一行 `U1(190) — J1(470) — R1(590)`（信号 `J1→R1→U1` 被画成**倒序**），输出 `C1/R2/J2` 散在下一横条 | `J1(x90) → R15(x175) → U16(x285)` 从左到右一字排开；`R16` 上拉在 `OUT_SIG` 干线上方到 `VCC_5V`，`C8` 滤波在下方到 `GND`，`J2` 在最右端；器件原点跨度 `[375, 75]` |
| 交叉 / 绕行 / S-22 | 零交叉、短桩直出（不画铜就不交叉） | 零交叉、短桩直出 | 跨铜连通域导线接触 **0**；**全 14 脚 S-22 首段沿自身朝外轴直出**（原生 SVG polyline 独立复算）；官方 P44-P3 `path 505, direct 505, max excess 0` |
| 隔离分地正确性（本题） | 两侧地旗与网名分开，无跨隔离铜线（正确） | 同左（正确） | Protel2、`导出 .epro2` 生产解析、SVG 铜连通并查集三重证实 `PGND={J1.1,U16.2}` 与 `GND={C8.2,U16.3,J2.2}` 严格不相交、零共铜、各自闭环 |
| 对原**共地**夹具的反应 | 忠实画出 `U1.2`/`U1.3` 共 `GND`；ERC 只报 `SIG`/`VCC_5V` 单脚线警告，**不查光耦共地** | — | 普通 `review` exit 0、`mixed-island` 文法也不拒共地；只有 `flyback` 文法拒两地域并一网（详见根因报告） |
| 自带 ERC / lint 结果 | 默认 ERC：`0 致命 / 0 错误 / 1 警告 / 0 提示`（exit 1，`VCC_5V` 单脚网） | 同左（1 警告，exit 1） | 官方 `draw lint`（含 L12 网表谓词）：`0 error / 0 warn / 0 info`，`skipped=[]`，exit 0 |

## 4. 客观结论：参考强在哪、我们强在哪、还差什么

### 参考项目值得承认的长处

1. **快且确定性强**：纯离线 20–25 ms 出整页工程与原理图，同样输入两次生成 SHA-256 相同（包内 `DET1/DET2` 实证）；自带 `render`（PNG）、`pdf`、`netlist`、`erc` 离线工具链，不需要开编辑器。
2. **不拉跨隔离铜线、地旗策略直接**：只要输入 `.toml` 把地分开，它不会把两个地强行连起来，地旗和 `PGND`/`GND` 字都规整给出。
3. **符号简化带来零压字**：方框 + 固定 30/40 单位短桩 + 标签在上，文字避让压力小、无折线交叉。

### 参考项目在这道题上的明显短板（本图实测）

1. **它不会把串联链画成实线电路，只画「标签拼图」**：`J1→R1→U1` 没有任何一根铜线相连，读者要在脑子里配 `IN_SIG`、`LED_A`、`OUT_SIG` 标签（`OUT_SIG` 一张图上出现 4 次）。这不是物理错误，但和「一眼看懂怎么接的」有差距。
2. **器件排布不懂功能流**：单岛版把输入限流电阻 `R1` 排到输出端子 `J2` 右边、把上拉电阻 `R2` 掉到下一行；双块版把 `J1`、`R1`、`U1` 排成 `U1—J1—R1` 逆序。它的 `[[blocks]]` 更像矩形框分组，不是信号流向布局。
3. **`VCC_5V` 表达触发自身 ERC 单脚线警告**：6 件拓扑下它的 ERC 以 exit 1 报 `VCC_5V` `SHOWDANDLING` 警告；boardwise 用标准电源旗 + 独立网名显示，无此警告。
4. **简化方框失去器件图形语义**：PC817 画成写字母的方框，不如原生光耦图形直观；且若输入本身写错成共地（如原 `opto` 夹具），参考工具同样不报警。

### boardwise 本次赢在哪、又怎么记账（绝不冒称裸默认全自动）

1. **画出了工程师习惯的完整物理连接**：左右各成闭环、左进右出、上拉在顶、滤波在底、地旗各自本地回各自地，用原生光耦/端子/阻容符号；三面信号全铜线、零信号标签，两侧地「字形 + 网名」双区分。
2. **三本账严格分开**（`tasks/543_semantic_layout.md` §1）：
   - **不是**零声明裸 `propose()` 自动画成的。初稿是上游 `PresentationSpec` **显式声明后**的 `automatic` 编译（`userLocks` 模块座位、`flagShareGroups` 单脚地旗分组、`textPlacement="native-attr"`、`partTexts`、`labelPolicy.highFanout="wire"`），经官方 `draw preflight → compile → plan → apply` 落图。
   - **有 `agent-adjusted` 受控微调**：编译器 `_rail_flag_seat` 对 4 个水平出脚的地给了脚尖垂直下挂（违反 S-22），我们在真机初稿上用 daemon 守卫动作（`sch.delete_primitives` 单件删旧引线/旧旗、`sch.place_wire` 放 L 引线、`sch.place_component` 按官方 by-symbol 路径放 `Ground-<net>` 地旗、`sch.move_attribute` 调属性 `valueVisible`、最后 `sch.doc.save`）做了最小局部修正，只动这 4 根地脚引线和旗位/可见性；**所有器件位置、信号铜线、结点圆点、器件文字均未手改**。调整前后证据见 `native_base_auto.png` vs `native_final.png`。
   - 微调过程中还按坑 10/坑 32 踩到了 `place_wire` 与旧线被宿主合并导致回读不一致（已在报告披露并按读数幂等收敛处理），以及新 L 线携带了重复可见线名（已用 `sch.move_attribute(valueVisible=False)` 只关重复显示，保留地旗上的唯一名字，满足 S-14）。

## 5. 本页三关与审计读数摘要（完整数据见 `post_audit.json`）

1. **自审闸（编译与可读性）**：
   - `draw compile` `ok=True`（候选 0 `geometrySha256` 与离线基稿 `2996b59f…` 完全一致）；`draw plan` `ok=True`（6 件、11 线、6 旗）；`draw apply`（无 `--force`）`exit=0, ok=True, outcome="applied"`，`values 6/6` 回读相等，`verification.ok=True`（`live=[]`、`canvas=[]`），新增 `ERROR=[]`、`WARN=[]`（仅 1 条其他板 `param-rc-cutoff` 的 `INFO`），`save.ok=True`（持久性按 bridge 能力记 `saved_unverified`）。
   - 官方 `draw lint` 离线重放（snapshot + SVG + 实测 part bodies + EasyEDA netlist）：**exit 0，`0 error / 0 warn / 0 info`，`skipped=[]`**，L12 网表谓词实际运行（6 件 / 14 脚 / 6 网）。
2. **逐脚连通与强隔离回验**：
   - 保存后重新导出 `.epro2`（仅本地 `.tmp_pwrcal_1222/live_iso6/final_live_export.epro2`，不入库）经生产 `_parse_archive` 解析：14 个源引脚 `partitionOK` **14/14 为 True**，强地隔离 `True`。
   - 实时 Protel2 网表：6 个位号 `J1, J2, R15, R16, C8, U16` 全工程唯一（各出现 1 次），14 脚分组与源网表精确一致：`PGND`（宿主网名 `PGND`）恰好 `{J1.1, U16.2}`，`GND`（宿主网名 `GND`）恰好 `{C8.2, U16.3, J2.2}`。
   - 原生 SVG `<polyline c_partid="wire">` 独立并查集（不按合并 `Line` 数组顺序）：`PGND` 两脚分属 2 个本地铜连通域、各挂 1 面 `PGND` 地旗；`GND` 三脚分属 3 个本地铜连通域、各挂 1 面 `GND` 地旗；**两侧铜连通域零交集、跨组件导线接触 0、全 6 个旗连接点都落在导线上**。信号三网各自只有一个铜连通域（纯铜连通）。全 14 脚 S-22 复算 0 缺陷，可见文字框两两重叠 0。
3. **视觉自审**：
   - 主代理逐岛目检 `native_final.png`（逐岛四问、S-01…S-22、P44 四条读数）写入同目录 `self_audit.json`；
   - 独立上下文视觉验收子代理报告见同目录 `INDEPENDENT_VISUAL_REVIEW.md`（`VERDICT` 以其独立报告为准，互不代签）。

## 6. 边界与未覆盖项

- 本页 `power/gnd` 全部旗标、信号全铜直连，**没有演示跨页信号标签**；跨模块信号边界走标签（S-15）的场景不在本页范围。
- `TJL1-2` 使用 2026-12-05 在 `test v4` 实测的 `TERM-2P-3.96` profile，并在本次落图前于校准页重新放置实测核对过脚位（`(-20, ±5)`、脚长 10）与本体框一致，测试件已删除恢复；器件库 `Designator` 默认前缀虽在库属性里写 `U?`，本链路按计划分配为 `J1`/`J2` 并回读一致。
- 光耦「共地」审查盲区本次只做了根因查因，未改生产规则/编译器；是否另开规则缺口批由岳裁定（见根因报告 §5）。
