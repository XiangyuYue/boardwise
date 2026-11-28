# 621 — 审查线 Rust 迁移计划

- 状态：**621A/B/C/D1–D5 已完成/评估完成；621D6/D7 已完成；§4 剩余候选评估完成；621E 四条阻断消除/成文；621E5 默认切换已落地（默认 auto，off 保留显式）**。
- 归属：审查线发起；跨语言合同、shared parser/model/core/CLI 的改动另走
  `tasks/shared-platform.md` 集成锁，不夹在规则迁移批里。
- 总原则： strangler 垂直迁移，不批量翻译，不在迁移批改变规则判据。
- 构建与既有差分入口：`docs/rust-platform.md`；本文件只安排审查线的下一批和后续顺序。

## 1. 现状判断与首个切片裁决

540C 已有 Cargo workspace、结构化 JSON envelope、schema 校验和 Python/Rust differential；
038L/M/N/T 已覆盖 SYMBOL、DEVICE、FOOTPRINT 与声明解析投影。它们是迁移底座，
**不等于 Rust 已接管 `review` / `checkup`**。本计划不重复建设第二套 runner、报告模型或规则框架。

首个新切片选 `src/boardwise/rules/pcb/ipc.py` 的两个纯函数：

- `required_width_mil()`：载流所需线宽；生产消费点是 `TrackAmpacity`，现有手算锚和
  `1e-9` 数值容差见 `tests/test_126c_pcb_ipc_rules.py`。
- `required_spacing_mil()`：电压间距查表/有限外推；生产消费点是 `VoltageSpacing`，
  现有边界与 UNKNOWN 锚同见上述测试及 `tests/test_516_same_potential_spacing.py`。

选择它们而不是中文摘要，是因为首批就要建立**审查计算的跨语言合同**，不是只搬报告措辞。
首批不直接迁规则类、不碰 PCB 几何，也不把「纯函数对拍成功」写成「规则已迁移」。

## 2. 全程冻结的公开行为

每个迁移批都必须先列实际消费者和反例，以下任一项要变就停止迁移、另立规则/合同任务：

- `boardwise` 既有 CLI 参数、stdout/stderr、退出码、DSH 工具名和 JSON 形状；
- Finding 的身份、ruleId、severity、mode、message/evidence、排序，以及报告 digest；
- `completion.verdict`、UNKNOWN/INCOMPLETE/NOT_PROVEN 的语义；
- 既有 Python 公开函数供测试和其他调用方读取的行为；
- V3/V4、`.epro2/.eprj2/.eprj3`、在线/离线、单/多板、普通器件/CBB 的既有边界；
  未覆盖维度必须继续具名披露，不能借 Rust 重写宣称兼容完成。

不引入 PyO3、WASM 或 Node native addon；不迁移 draw、daemon/connector；
connector/DSH 薄适配继续由各自 owner 维护。

## 3. 进程与回退架构

### 3.1 禁止逐函数起进程

Rust CLI + structured JSON 是进程边界，**不是每个焊盘、网对或数学函数都启动一次 exe**。
调用粒度固定为：

1. 纯函数差分阶段：一个 case 数组一次运行；
2. 单规则迁移阶段：一个规则在一次审查中的所有查询合成一个 batch；
3. shared 几何阶段：归一化 shape 集合复用，一次提交多个 clearance 查询；
4. 后续整规则/整审查阶段：一个受支持的规则集合一次运行，逐步减少 Python 编排。

输入必须带稳定 `queryId`，输出按 `queryId` 回接；数组顺序、空数组、重复 id、未知操作、
非有限数、schema 版本和结构化错误都要有合同。批大小、超时和输出上限在首个生产适配批
从真实基线定稿，超限具名拒绝，不得截断后仍给确定 verdict。

### 3.2 二进制发现与三种模式

生产适配开工前先核实 exe/pip/源码三种分发里的 Rust 二进制位置、版本握手和退出码。
适配层只支持一个共享开关，不为每条规则发明环境变量：

- `off`：迁移期默认，完全走 Python；
- `require`：显式要求 Rust，缺二进制、版本不符或进程失败时具名失败，不静默回退；
- `auto`：优先 Rust，失败回退 Python；只在回退路径本身完成差分验收后开放。

正常回退不得污染既有 stdout/stderr 或新增报告字段；诊断只在显式调试开关下输出。
`auto` 是否成为默认由后续集成批根据发布件证据裁定，不在 621A 提前切换。

Python fallback 是过渡实现。删除某个旧实现前，必须完成对应支持矩阵、默认 Rust 的发布验收，
并另获岳批准；不因“Rust 测试全绿”自动删除 Python。

## 4. 分批路线

### 621A — IPC 纯计算合同与差分（工作树完成）

**完成条件**：只建立纯函数合同、Rust 实现和双侧重金，不接管生产调用。
**验收记录**：`tasks/621a_ipc_math_differential.md` §9——Python 547 passed、Rust 193/4 ignored、
17/17 对拍与原始值一致、三项主代理变异恢复；未跑全量，未接管生产。

- 源：`rules/pcb/ipc.py:255-316`；目标建议 `rust/crates/boardwise-core/src/review_math.rs`。
- 输入采用版本化 batch schema，操作仅限 `required_width_mil` / `required_spacing_mil`；
  复用 `tools/differential.py`、`contracts/json`、`contracts/differential`，不另建 case runner。
- 新跨语言 schema/kind 走 shared 集成锁；`boardwise` 用户 CLI、Finding 和报告不变。
- 正例：手算 3 A 外层/内层、0/负电流、非默认铜厚；间距 `15/30/150/300/500/1000 V`
  各档边界及边界的两侧、负压差、超 1000 V 的 `null`。
- 负例：缺参数、未知操作、重复 queryId、bool 冒充数字、NaN/Infinity/溢出 JSON 数字；
  不得把超范围电压夹到最后一档。
- 浮点口径：宽度原始值只允许在新 kind 的具名字段使用现有 `1e-9` 绝对容差，不能给全局
  differential comparator 加 epsilon；本批的一位小数 `displayMil` 必须精确一致。
  阈值两侧判定和最终 Finding 属于 621B/C 的生产规则对拍，不在纯函数批伪造验收。
  若不能证明这一口径，停止在差分阶段，不接生产。
- 变异：宽度指数/内外层系数改错、间距 `<= high` 改成 `< high`、超 1000 V 返回末档，
  主代理均须先看到对应测试红，再 `cp + SHA-256` 恢复。

### 621B — TrackAmpacity 单规则批量垂切（工作树完成）

- Python 继续读取 DesignModel、解析电流声明、收集层/线宽事实并创建 Finding；
  Rust 首批只接管一次审查中全部 required-width 查询，**不把 current parsing 或 Finding 文案复制过去**。
- 一次 `TrackAmpacity.check` 至多一个 Rust batch 进程，空查询零进程；`off` 保留原逐层
  Python 调用与 monkeypatch 面，`require` 失败绝不回退，`auto` 尚未开放。
- 对拍单位是完整规则输出，不只是数学值：finding identity、severity、message/evidence、沉默项、
  UNKNOWN、阈值 `min_width + 1e-9` 两侧和最终报告必须一致。
- 先 `off` + `require` 验收，再裁 `auto`；exe/pip 未入发布件前不得宣称默认可用。
- 验收记录：`tasks/621b_track_ampacity_rust.md` §9——Python 588、Rust 206/4 ignored、
  ROBOT 完整 Finding 哈希一致、一次进程两个查询、三项变异恢复；median 0.33194→0.34385 s，
  默认仍 off，未跑全量。

### 621C — VoltageSpacing 单规则批量垂切（工作树完成）

- 首批仍由 Python/shared 计算实测几何间距与电压事实；Rust 只接管批量 required-spacing 查询。
  因此本批完成时只能写「间距判据迁移」，**不能写「PCB 几何已 Rust 化」**。
- 必须覆盖同名/不同名电压、same-potential swing bound、UNKNOWN band、跨层/同层、
  同器件豁免、缺失电压和现有 WARN/INFO 排列。
- 进程、回退、报告和发布门槛同 621B；不与几何算法变化同批。
- 验收记录：`tasks/621c_voltage_spacing_rust.md` §7——Python 696、Rust 206/4 ignored、
  ROBOT 1 进程 4 查询、完整 Finding 哈希一致、11 个合成形状与三项变异恢复；默认仍 off。

### 621D — shared 几何与模型前置（逐批另立任务书）

以下不是一张大批，也不由普通审查规则批顺手完成：

1. `core/measure.py` 的净间距 shape 归一化与批量距离查询；先选 `net_clearance` 实际使用的
   圆盘/胶囊/多边形/铺铜挖孔子集，不一次翻译整个 3600 行模块。
2. **621D1 已工作树完成**：`pcb-voltage-spacing` 与 `pour_connectivity` 两个真实消费者共享
   Rust 几何内核，ROBOT 六变体、1 island/295、完整 Finding 均一致；每 check 一个 geometry
   进程、12 输出查询、172476 内部候选对。Python 913 passed/4 个其他线既有红、Rust 241/4 ignored，
   验收见 `tasks/621d_geometry_rust.md` §10；默认仍 off。
3. **621D2 已工作树完成**：先落地 canonical `pcb-declarations` 域，Python 保留容器/行框/
   `parse_id_tuple`，Rust 每 context 一批投影 LayerInfo/StackupEntry/NetMeta；两个消费者与完整
   BoardGeometry off/require 一致。Python 1188 passed/4 个其他线既有红、Rust 271/4 ignored，
   验收见 `tasks/621d2_canonical_model.md` §8。完整 DesignModel 与其他 PCB 域仍未迁移。
4. **621D3 已工作树完成**：canonical `pcb-connectivity` 由 Python 已读 PcbContext/库表组装完整
   DesignModel；ROBOT/LLC/第二公开板 model、run_review、generate_architecture 均 off/require 一致。
   Python 1257 passed/4 个其他线既有红、Rust 292/4 ignored，验收见
   `tasks/621d3_design_connectivity.md` §8。原始 DEVICE/FOOTPRINT/SYMBOL 解析仍未迁移。
5. **621D4 已工作树完成**：`pcb-design` 将原始 DEVICE/FOOTPRINT/SYMBOL 与 PcbContext 合为一批，
   library 与 DesignModel 使用同一事实源；公共库 API 和两个消费者均 off/require 一致。Python
   首轮 1525 passed/12 failed，迁移线测试卫生收尾后同范围复跑 1533 passed/4 failed，仅余其他线 CLI 红；
   Rust 315/4 ignored。
   验收见 `tasks/621d4_pcb_design_library.md` §9。原始库 1.57MB 传输仍使 ROBOT 从 0.026s 到 0.267s。
6. **621D5 技术评估完成，生产不采用 stream**：surviving 原行切片与 D4 全等，但过滤后 stream
   仍 0.527s，canonical 0.167s；共享语义过滤将 ROBOT 从 5997 降至 2066 work items，故生产固定
   canonical，stream 仅作显式实验 API。Python 1664 passed/4 个其他线红、Rust 337/4 ignored，
   记录见 `tasks/621d5_stream_design.md` §9。
7. **621D6 已工作树完成**：`pcb-board` 将 declarations+library+DesignModel 合为单板一批，
   deferred 后回填同一 PcbContext，新鲜 build 从 2 进程降为 1，后续 geometry 不再起 D2。
   Python 1702 passed/4 个其他线红、Rust 355/4 ignored；ROBOT 从 0.1668495s 降至 0.1493572s。
   验收见 `tasks/621d6_pcb_board.md` §8。
8. **621D7 已工作树完成**：`rule` 子命令 + `boardwise.review-rule/1` 域，VoltageSpacing 整规则
   一批产出五出口判定；`_spacing_batch`/`_clearance_batch` 退役，required-spacing 通道与
   geometry 域降为 differential/pour_connectivity 消费面。ROBOT off=require=冻结 SHA、
   11 合成形状真二进制 11/11、沉默行不携带数字（主代理裁定）。Python 661 passed、
   Rust 386/0 failed；require median 0.8114915s 首次显著低于 off 1.4299095s。
   验收见 `tasks/621d7_voltage_spacing_rule.md` §7；默认仍 off。
9. `core/livepath.py`、unproven/triage/report 等后续候选只有在各自输入合同稳定后才排产；
   不把 1253 行的 livepath 当“简单 BFS”一次吞入。**排产评估已于 2026-11-26 完成，结论如下。**

### 621 §4 剩余候选排产评估（2026-11-26，主代理裁定）

- **`core/livepath.py`：可排产，但走 shared-platform 独立批，不作 621D8**。归属是 shared
  （`tests/test_owner_rules.py:245`），不夹进规则迁移批；输入是 bridge JSON 响应（字段集在
  `bridge/protocol.py:817-833` 逐字冻结），是四候选里唯一真 JSON 合同。首批只迁「图归一 +
  三态判定内核」（`_read_edges`/`_build_hops`/`_adjacency`/`_walk` + verdict 算术），立
  `boardwise.live-path-graph/1` 域，输出只含 `{verdict, path, hops, counts, refusalCodes[]}`；
  **71 处 `gaps.refuse|unknown|ignore|truncation` 措辞一行都不搬**。无性能动机（Python 端
  毫秒级），价值仅在判定内核单一实现，故优先级排在本计划所有更高 ROI 事项之后。
- **`rules/unproven.py`：不排产**。输入是 Python 示意 DesignModel（Rust 侧不存在，
  `connectivity.rs:42` 明写该路径无 unproven provenance）；35 处调用在规则体内部且每处要拿
  Python `Outcome` 继续判据，跨进程粒度违反 §3.1；448 行里约 250 行是措辞模板，算法只有
  两次 dict.get；行为仍在演进（107/038Q18 近期加码）。重新评估触发：(i) Rust 出现示意
  canonical-model 域（届时属输入侧迁移）；(ii) 规则体整体迁 Rust；(iii) unproven 正确性事故
  需要单一实现。
- **triage：不排产**。`warning_triage_slots` 吃 DesignModel、`report.json` 无 schema 版本号；
  消费者面 28 个测试文件且写侧/重算侧/渲染侧三处独立读；537B/537D、issue #12/#13 说明行为
  仍在高频演进。可 JSON 化的谓词对只是 dict 查找，迁移收益≈0 反而造两份「唯一谓词」。
  重新评估触发：(i) report.json 版本化；(ii) triage 判定不再要 DesignModel；(iii) 537 系列
  停演进一个发布周期。
- **report：不排产**。纯 dict→中文 Markdown 模板拼装，输出即措辞（§2 全程冻结项、§6 明写
  非目标），`report.json` 未版本化，ROI 为负。重新评估触发：(i) report.json 版本化且措辞
  移出代码；(ii) 单一实现才能解决的一致性事故（届时先抽共享 section，而非跨语言）；
  (iii) 621E 之后 checkup 整条编排迁 Rust。

### 621E 就绪评估（2026-11-26，默认切换后更新）

**默认切换已落地（621E5）**：unset 即 auto（优先 Rust、具名失败回退 Python），off 保留
显式调试/回滚。ROBOT default==off==require 逐字节一致；集成全量 13844 passed/19 failed，
默认切换未引入任何后端敏感新红；主代理两项变异恢复。验收见
`tasks/621e5_default_auto.md` §5。
**剩余事项**：① 默认切换的 exe/pip 发布件验收（发布批，未发布）；② Python 旧实现退役
按 `tasks/621e_retirement_plan.md` 在发布验收后逐切片批准；③ 其他线 18 条全量红项
（540c×4、620a×2、548/543×10、133c×1、548p44×1）发布前由 owner 处置或书面披露。
1. ~~exe/pip 发布件均未携带 Rust 二进制~~ **已消除（621E1，2026-11-26）**：四档发现
   （显式/frozen/pip/源码）+ 版本握手（异版具名拒不购物），exe/pip 同件 off==require
   逐字节一致，验收见 `tasks/621e1_rust_distribution.md` §7；
2. ~~`auto` 仍具名拒绝——回退路径本身的差分验收未做，不开放~~ **已消除（621E2，
   2026-11-26）**：auto 开放，回退只吞 `ReviewMathBackendError`、原子整块回退、零污染、
   `rules_errored==[]`；ROBOT `--view pcb` off==auto==autofb 逐字节一致，require 同失败
   exit 2 具名拒。验收见 `tasks/621e2_auto_mode.md` §6；**默认仍 off**；
3. ~~迁移议题的集成全量（pytest `-n 6 --dist loadfile` + connector + DSH + Rust，附
   durations/JUnit）未做，按全量闸应放在集成点一次~~ **已消除（621E3，2026-11-26）**：
   四线实测完成——Python 13781 passed/21 failed（40:08，附 JUnit），connector 926、
   DSH 218、Rust 392 全绿；本线 4 条锚点失更已重钉（聚焦复验 41 passed），其余 17 条
   其他线红项按 owner 披露。验收见 `tasks/621e3_integration.md`；
4. Python 旧实现（off 路径）逐切片删除未启动，每次删除须单独验收并另获岳批准。
   **退役方案已成文（621E4，2026-11-26）**：`tasks/621e_retirement_plan.md`——总前提
   （默认 Rust 发布验收后逐切片批准）、auto 回退连带退役、differential 改 golden 直读、
   R1–R4 切片顺序与消费者矩阵、逐切片验收模板；未执行任何删除。
默认切换讨论以上四条全消为前提；默认仍 `off`。

### 621E — 默认 Rust 与旧实现退场（里程碑，不是单批）

- 只有受支持切片在源码、exe、pip 三种分发中都具备可发现的 Rust 二进制，才讨论默认切换。
- 同一议题做一次集成全量：Python `-n 6 --dist loadfile`、connector、DSH、Rust；
  附 durations/JUnit。小批仍只跑聚焦，不因迁移天天跑全量。
- 默认切换与算法/判据修复分批；红项按 owner 披露，不用 Python fallback 隐藏 Rust 红项。
- Python 旧实现的删除逐切片验收、逐次批准；0.7.0 验收受支持主流程，不追求逐行翻译。

## 5. 每批兼容矩阵与证据

| 维度 | 621A 纯计算 | 621B/C 单规则 | 后续几何/模型 |
|---|---|---|---|
| V3 / V4 | 不读容器，不能据此声称兼容 | 沿用既有模型，另列实际归档对拍 | 分别列真实/合成覆盖，缺失就披露 |
| `.epro2` / `.eprj2` / `.eprj3` | 不适用 | 只核实际消费者使用的格式 | 逐格式、逐版本列 golden 与未知边界 |
| 在线 / 离线 | 纯函数离线 | 首要是既有离线规则；在线采集层不变 | connector 证据与离线模型不得混为一谈 |
| 单 / 多板 | 不适用 | 多板只复用既有逐板编排 | 重复 PCB 不双审、分歧库不串板仍是反例 |
| 普通器件 / CBB | 不适用 | 按规则真实输入列覆盖 | 块内部未展开就继续 unproven，不猜连接 |

每批交卷必须有：公开行为基线、实际命令/读数、负例、至少两项主代理变异、SHA-256 恢复、
一个真实公开或匿名合成输入的端到端对拍、性能读数、未覆盖项。真实工程不入库、不为了对拍
新建公司板夹具。全量绿不替代真机，真机也不替代跨语言 golden。

## 6. 明确非目标

- 不在本计划首批迁移中文摘要、daemon、connector、DSH、draw/layout/router。
- 不新增第二套 ReviewReport、Finding、规则注册表或 differential runner。
- 不用全局浮点容差、skip/xfail、减少规则或减少兼容矩阵换取迁移通过。
- 不把「Rust 编译成功」「函数对拍一致」「单规则接入」分别夸大为整板审查迁移完成。

## 7. 当前唯一下一步

621D7、621E1/E2/E3/E5 全部完成，**默认已是 auto**（off 保留显式）。剩余事项：
① 默认切换的 exe/pip 发布件验收（发布批，需岳点头发版）；② Python 旧实现退役按
`tasks/621e_retirement_plan.md` 在发布验收后逐切片批准（R1 为首个候选，golden 直读
可先行立项）；③ 其他线 18 条全量红项发布前由 owner 处置或书面披露。
低优先级候选：livepath 的 shared-platform 独立批（只迁判定内核）。
