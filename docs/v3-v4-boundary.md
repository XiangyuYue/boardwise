# V3 / V4 边界（唯一口径）

日期：2026-10-31（宿主支持口径 2026-12-01 追加） · 适用：审查线、绘制线、在线 bridge / connector
状态：**边界说明，不是“V4 全兼容”声明**；宿主支持范围见 §0，其余章节一律在 §0 之下读

> 一句话：**语义只有一套，差异止于容器与宿主适配层。**
> 任何规则、布局、布线、可读性、报告结论都不得出现 `if V3 / if V4` 两套实现。
> 版本差异只能用**能力（capability）或数据包（profile）**注入。

## 0. 宿主支持口径（0.6.5 正式口径起，唯一承诺）

立创 EDA Pro **V3 宿主（3.2.x）停止支持**：不再安排适配、不再修缺陷、不再真机验收。本文的
V3 列、§3 的 V3 对照、以及全部 3.2.x 实测读数**一概只作历史**，不得读成现行支持。**V4 是唯一
宿主目标**——新能力、缺陷修复、验收都只对 V4 排期。

`.epro2` / `.eprj2` 是**容器格式、不是宿主版本**：legacy 离线读取、解析器、测试夹具与历史证据
**全部保留**（V4 也仍能打开 `.eprj2`，`.epro2` 离线审查照常）。下文的 V3 列留下是因为它记录的是
**容器与适配层差异**（`.eprj2` 壳、`.epro2` 帧、坐标/key），不是宿主支持承诺。

本口径只改承诺与声明：**不动** connector 范围、CLI、parser 和 tag，也不删历史证据。

相关细节件：
[`tasks/038_v4_isolation_plan.md`](../tasks/038_v4_isolation_plan.md)、
[`tasks/038_v4_live_gaps.md`](../tasks/038_v4_live_gaps.md)、
[`tasks/038_v4_draw_line_plan.md`](../tasks/038_v4_draw_line_plan.md)、
[`outputs/review/v4-online-acceptance.md`](../outputs/review/v4-online-acceptance.md)、
[`docs/pits.md`](pits.md)。

## 1. 版本与证据锚

| 项 | V3（历史，宿主停止支持） | V4（唯一宿主目标） |
|---|---|---|
| 宿主 | EasyEDA Pro **3.2.186**（历史真机锚，不再刷新） | EasyEDA Pro **4.1.93**（当前真机锚） |
| 工程壳 | `.eprj2`（SQLite） | `.eprj3` 文件夹；实测也仍可打开 `.eprj2` |
| 导出容器 | `.epro2` ZIP | `.epro2` ZIP，或 `.eprj3` 文件夹 |
| 在线页面单位 | 容器文档 / 页面均可寻址 | **只有 SCH_PAGE 可寻址**；schematic 容器无 tab |
| 当前承诺 | **仅历史**：容器与适配层差异照留，legacy 离线读取照跑；**不再适配/修缺陷/真机验收** | **Tier-A 归档（单/多 PCB 逐板）+ 单 PCB 在线审查/绘制已验证部分** |

“V4 能读”不等于“V4 能写”；“V4 单页能写”不等于“V4 全工程兼容”。
所有结论按下面矩阵逐项说，禁止合并成一句“V4 可用”。

## 2. 分层边界

> V3 列是**历史能力记录**（宿主已停止支持）：它说明 legacy 容器怎么读、以及差异为什么只能落在
> 适配层；**不代表 V3 宿主仍被支持**，也不是新增适配的理由。

| 层 | V3（历史） | V4（唯一宿主目标） | 裁决 | 代码落点 |
|---|---|---|---|---|
| 工程壳 | `.eprj2` | `.eprj3` / 仍可 `.eprj2` | **不直接读设计**，引导导出；壳只做元数据 | `parsers/`、CLI 输入层 |
| 导出容器 | `.epro2` | `.epro2` / `.eprj3` 文件夹 | 适配器隔离 | `parsers/epru_stream.py`、`parsers/eprj3.py` |
| 记录帧 | `{env}||{body}|` | 同帧；真样本 EOF 可缺最后 `|` | **共享** `epru_stream`，只修合法尾帧 | `parsers/epru_stream.py` |
| 原理图变换 | V3 坐标/key | `yAxisDirection`、PIN id、页内嵌库 | 只在 eprj3/schematic 既有分支隔离 | `parsers/eprj3.py`、`parsers/schematic.py` |
| PCB 容器 | `.epro2` 内 PCB 文档 | `pcb/*.epcb2` | 新增 V4 source 适配；`split_documents` 后继承 | `parsers/eprj3.py` → `Epro2Source` |
| 语义模型 | DesignModel / BoardGeometry / ProjectModel | 同左 | **全部继承**，禁止两套规则 | `core/`、`rules/` |
| 审查规则/报告 | Finding、ReviewReport、conclusion、triage/finalize | 同左 | **冻结合同**；只修覆盖与证据真实性 | `rules/`、`review/` |
| 绘制合同 | CircuitSpec / PresentationSpec / LayoutPlan / ChangePlan | 同左 | **全部继承** | `core/*spec.py`、`core/changeplan.py` |
| 编译器/语法/布局/布线 | `drawcompiler` / `pagecompiler` / grammar / island / router | 同左 | **一份实现**，不得复制 | `engines/drawcompiler.py` 等 |
| 可读性/lint 几何 | `readability` / `drawlint` 谓词 | 同左 | 谓词共用；**测量数据按宿主校准** | `engines/readability.py`、`drawlint.py` |
| 页面寻址/图幅/落图 | V3 页 | V4 只认 SCH_PAGE；图幅从 `sys.get_document_source` 记录流读 | **宿主适配层隔离** | `cli.py` 的 draw live 函数 |
| 符号/字体/渲染测量 | V3 profile | 本页 11 件共享 profile 与 V4 引脚回读一致；新符号仍需**真机现量** | 合同共用，数据包隔离 | `core/symbolprofile.py`、`textmetrics.py` |
| 标签载体 | native label + stub 回退 | **native netlabel 在 4.1.93 不可用** → name stub | 能力注入，不复制 apply | `engines/drawapply.py` |

## 3. 在线能力矩阵（V4 4.1.93 实测；V3 列只作历史对照）

> V3 列是 3.2.x 宿主的历史读数：**不再复验、不再修缺陷**，只用来判「这是适配差异还是语义差异」。
> 新读数一律只在 V4 上取。

| 能力 | V3（历史，不再验收） | V4（唯一宿主目标） | 口径 |
|---|---|---|---|
| 归档审查（`.epro2` / `.eprj3`） | 支持 | 支持（单 PCB / 多 PCB 逐板） | Tier-A；多板合流按内容判同一性：同名库**相同副本**允许、**分歧拒绝**、**重复 PCB 拒绝**、无 uuid 板按文件名命名（见 §3、§4.3）；真实多板 + 库工程未实测到非空板；038Z1 三空器件板骨架见下 |
| `doc.list` / `document.current` | 支持 | 支持 | 容器与页面要分清 |
| schematic 容器 `doc.open` | 可用 | **无 tab**，不可作为采集目标 | 只寻址 SCH_PAGE |
| 页面 `sch.readback` / `sch.netlist` | 支持 | 支持（P1/P2 实测） | 焦点必须在页 |
| 页面 `export.render`（PNG/SVG） | 支持 | 支持（原理图页） | 导出前先激活 |
| PCB `export.render` | 支持 | **不适用**：60 s 不返回 | `pcbImage = not-applicable`，不伪造图 |
| 主机 ERC | 聚合计数 | 4.1.93 起逐条对象 | 解析器保留两种形状；`total=0/passed` 不等于通过 |
| 新建原理图页 | 支持 | `sch.doc.new` 可用；**页名可能被忽略** | 以 `doc.list` 实际名为准 |
| `sch.place_component` | 支持 | 支持；LCSC 索引可能漏，CLI 有精确搜索回退 | 回退只在“匹配不到库器件”时触发 |
| `sch.component_pins` | 支持 | 支持 | 引脚回读用于落图前校验 |
| `sch.place_wire` / `sch.place_power` | 支持 | 支持 | 写前带 `pageUuid` |
| `sch.place_netlabel` | 可用 | **4.1.93 超时/不可用** | 继续 name stub，不把降级写成 V4 缺陷 |
| `sch.doc.save` | 支持 | 支持，但只到 `saved_unverified` | 无 close/reopen 就不能写 `saved_verified` |
| 删除页/图元 | 支持 | 支持（逐件慢） | 破坏性动作先确认 |
| 绘制 compile/plan/apply | 支持 | **V4 全链曾在 CH343 六岛页实测**；该实验页验收 20/100 后已撤回，Board1 待重做 | 只按页面类型/符号集合声明，不外推全库 |

**归档逐板的实测范围（038P，工作树）**：`test V4` 的**两个空 PCB**——同一 `source`/`runner`
逐板出 `boards`（title/boardUuid/components/checksRun/findings），`checkup --file` 逐板落地，
在线与离线 `boards`、32 checks、40 findings 一致；空板读 0 已放置器件是**读数**，不是缺板，
且照报 outline 缺失。单板历史形状不变。**未实测**：非空多板、真实多板 + 库工程。

**多板合流的判据（038P1，工作树）**：多份板文件合流时按**内容**判同一性，不按标题聚合、
也不静默去重（`parsers/eprj3.py` 的 `_guard_multi_file_documents`）：

1. **重复 PCB 拒绝**：两份文件声明同一个 PCB 文档 uuid，就是同一块物理板被导出两次；
   合流会把它审两遍、报告凭空多一块板，所以**明确拒绝**并点名两个文件，让人删掉多余副本
   再读。
2. **相同库副本允许**：`FOOTPRINT` / `DEVICE` / `SYMBOL` 文档 uuid 在两个文件里出现时，
   只有**记录序列签名相同**才算同一份库——签名保留记录顺序、元素 id 与 body，只剔除
   `DOCHEAD` 的 `editVersion`/`updateTime`/`version`/`client`/`user` 这些逐次保存的簿记字段；
   两块板各带一份同样的库副本，合并后读到的仍是同一份，允许合流。
3. **分歧库拒绝**：签名不同即真分歧，合并只能留一份（后读覆盖先读），先读那块板就会按
   另一块板的库几何来审（错的焊盘、错的丝印，且不报错），所以**拒绝读取**，点名类型、
   uuid 和两个文件，不产出错误几何、也不串板。
4. **无 uuid 板按文件名命名**：板文档的 `DOCHEAD` 没有 uuid 时按文件 stem 命名，不会变成
   无名板（板名按 PCB 文档顺序逐位消费，不做 uuid 为键的查表）。

单文件工程（`.epro2` 形状）不跑这两道守卫，读数与 038P 前一致。
**证据强度**：守卫是合成样本证据（`tests/test_038p1_eprj3_multi_guards.py`，本地探针在
`.tmp_joint_audit/`，未提交、未跟踪）；真实非空多板 + 库工程仍未实测，别把合成证据当成真实覆盖。

**038Z1 真实三 PCB 骨架对拍（2026-11-15）**：当前 `test V4` 手动归档与在线 checkup 的 project-file
归档均为 117295 B，但 SHA-256 不同，因此只是两次导出的**语义对拍**，不是同一字节对拍。离线/在线
均 exit 1，57 条自有 findings 多重集一致；PCB1/PCB2/晶振的 title、boardUuid、components、
copperLayers、35 项 checks、crossView 及 findings 完整内容一致，逐板 findings 为 20/20/9。
三板 components 全为 0，copperLayers 为 2/0/0，所以只证明真实三 PCB 文档骨架、库文档共存与
逐板规则执行，不证明真实非空多板；单文件 `.epro2` 也不触发上述多文件守卫。证据
`outputs/review/038z1/differential.json`，任务书 `tasks/038z1_v4_live_archive_differential.md`。

**038Z2 真实 eprj3 多文件对拍（2026-11-16，EDA 4.1.100）**：`E:/LC Project/test V4` 的 3 个
`.epcb2` 与 7 个 `.esch2` 只读合流，离线/在线均 exit 1、schema 均为 `boardwise.checkup/7`；
三板字段完全相同，各 35 checks、findings 22/20/9，自有 findings 各 60 条完整多重集一致，
仅 RC 条目顺序不同。`pcbReviewMissing=false`，archivePcb 均 ok 且 errors 一致。三块 PCB 文件
各只有一份 PCB 文档、没有库副本，因此重复 PCB/分歧库/相同库三种 guard **未在真实文件上触发**；
17 个合成多文件测试仅作补充，不冒充真实负例。证据 `outputs/review/038z2/differential.json`。
**038Z3**：7 页共 2603 条 `yAxisDirection` 全为 `up`，`NO_CONNECT=0`，SCH_PAGE 本体内缺省
标记的坐标记录也为 0，真实 NC 与缺省标记仍未覆盖（`outputs/review/038z3/record-scan.json`）。
**038Z4**：逐板 components 全为 0、copperLayers 为 2/0/0，原理图器件数不冒充 PCB 已放置器件，
真实非空多板仍未覆盖（`outputs/review/038z4/board-scan.json`）。

**当前样本归属（2026-11-01 534B 撤回后）**：Board2 P2 `dc46ef64fc7385ec` 已删除，
Board2 只保留岳的参考页 P1；Board1 P3 `5d5f8f9f7ac34562` 为空页，等待重做。
534B 的实验读数（6 岛、lint 0E/1W、17 网/58 脚/3 NC PASS）只作历史证据，**不是当前交付**；
V3 `/test` P4 与旧 V4 P2 `40091c5d26a5db27` 同样不再作为交付页。

V4 实测差异仍成立：LCSC 索引对 11 个器件全 miss（精确搜索/MPN 回退后才落位）、
native netlabel 仍不可用（走 name stub）、H2 `Name` 需改为 `2x5P` 才不压线。
当前新根因：宿主把导线网名**以端点向右排**，5–10 单位短桩会把文字压回引脚/器件体；
统一 40 单位直桩又被 U1 reference 文本（748–763）占住的右标签走廊挡住，V3 只能退成折线。
详见 [`tasks/534b_v4_layout.md`](../tasks/534b_v4_layout.md) 与
[`evidence/534b/report.md`](../evidence/534b/report.md)（实验证据）。

**原生块实例的只读覆盖（038Q17，工作树）**：V4 容器把 CBB 块放成页上一个普通 `COMPONENT`，
身份要**三锚全中**——`partId` 命中某 SYMBOL 文档的 `PART.id`、子 `ATTR Symbol` 逐字等于该文档
uuid、该文档 `META.docType` 是数字 **17**；`Reuse Block`/`Designator`/`Name` 在真块上全为空，
**不作身份**（填了值也不改变判定）。实测 `q46` 页 `393dfe0bb84bf7cb` 上一块
`bf1c81ee9e14827d`：`partId=32c6fc8b0adcd464`、本地符号 `ca89fed3a434c5cb`、`META.source`
两段 = 源符号 `c657f757a2cf294b` | 源 CBB 工程 `e1534426…`、位姿 x400/y300、端口 **0**；
放置前同一容器无块实例，未放置的 17 号符号不产生块。普通读数逐字不变（三块板
`components` 9/0/11、`nets` 63/0/20、20 位号、18 符号），`instances_without_designator`
由 1 回落到 0（块不再被算成"说不清为何没位号的器件"），多板拒绝仍是 3 块板；
`TABLE`/`UNIVERSAL` 不再报格式漂移。块在任何位号状态下都不进模型 `Component`（手填位号只是标签，
不造器件也不进普通网表），同一符号 uuid 多份副本按**首份**读、可见投影不同的副本计入
`conflicting_library_documents`。块端口画在导线上时，该网在 `unproven_nets` 里标
`truncated-by-block-port`（块内部不展开、成员名单缺这一支，规则据此 refuse 而不是按单成员判），
并在 `nets` 里以空成员存在（只有块连着的有名导线也是一条网，不造 `NETn` 位移）；
导线端点没命中的端口不标；UF 不因块新增节点，网名与普通成员逐字不变。**未覆盖**：块内展开网表、
非端点接触、多块同页、嵌套块、`lib.cbb.export`。

## 4. 绘制线专用边界

### 4.1 共用

`CircuitSpec`、`PresentationSpec`、`SymbolProfile` 合同、`draw compile`、`draw plan`、
`ChangePlan`、`draw apply` 的纯计算（位号/引脚/census/回验）、`readability` 与
`drawlint` 的几何谓词，全部一份实现。

### 4.2 必须隔离

1. **容器入口**：`.eprj3` 的页面/PCB 解析只在 parser；绘制编译器不得 import 容器。
2. **页面寻址**：V4 只认 `SCH_PAGE` UUID；schematic 容器只做元数据。
3. **图幅**：V4 从 `sys.get_document_source` 的图纸符号记录读
   `Width/Height/Blade Width/Title Block Position`；读不到就拒绝，不补 A4。
4. **测量包**：V4 符号/文字行必须现量；V3 profile 不得直接套到 V4。
5. **标签能力**：V4 只有 capability 明确为真才走 native label；当前为假，走 stub。
6. **保存语义**：V4 只报 `saved_unverified`；close/reopen 由人做，不能自证。
7. **PCB 图像**：V4 没有独立已验图像通道；PCB 只走 `pcb.readback` + `pcb.geometry`。

### 4.3 明确不承诺

- V4 **多板 + 库**的**真实工程**：合流守卫已落（相同库副本允许、分歧拒绝、重复 PCB 拒绝、
  无 uuid 板按文件名命名，见 §3）；038Z1 已有三块 0 器件 PCB 的真实骨架对拍，但多文件守卫仍只有
  合成证据，**真实多板 + 库工程未实测到非空板**；不按守卫能跑外推成「多板 + 库已支持」，也不按
  「多板能读了」外推跨视图语义；
- V4 **全格式边界**：全部跨视图语义、网差与单位语义（POUR/POURED 等）仍逐项实测；
- **单模型承载多板**：`review --view pcb` 仍拒绝多板（一个 `DesignModel` 就是一块板，
  拒绝时列出板名并指向 `checkup`）；多板走 `checkup` 的逐板路径；
- V3 与生产非空板的实时 PCB 位图；V4 test V4 已有 viewport 在线证据，但不等于 document render、SVG/PDF 或所有板可用；
- V4 native netlabel；
- “V4 全格式、全工程、全电路都能自动画好”；
- 用 V4 单页 D3 的通过，替代任意新页的三关验收。

## 5. 改动检查清单

改任何一层前，先回答：

1. 这是**语义**还是**适配**？语义改动只能有一份，适配改动只能落在上表“隔离”列。
2. 是否在 `rules/`、`drawcompiler`、`readability` 里写了版本分支？写了就是越界。
3. 是否把 V3 实测的符号/文字/页面常量带进 V4？带了就必须改为 capability/profile 注入。
4. 是否把 `saved_unverified`、`incomplete`、`partial`、`not-applicable` 写成了通过？
5. 是否动了 legacy 容器路径？V3 宿主**不再验收**，但 `.epro2` / `.eprj2` 的离线读取、解析器与夹具
   不得回归（逐字节或等价证据）。不要为 V3 宿主新写适配、也不要拿「V3 当年能跑」当通过依据。
6. 文档、测试、证据是否同时更新？只改代码不改边界文档，视为未完成。
7. 这条改动是否在承诺 V3 宿主支持？是就停：V3 已停止支持，V4 是唯一宿主目标（§0）。

## 6. 证据边界

- V3 宿主历史真机锚：3.2.186（**历史校准**——V3 宿主已停止支持，读数不再刷新，不得当作现行支持）；
  V4 当前真机锚：4.1.93。
- 容器与宿主分开看：`.epro2` / `.eprj2` 的 legacy 离线证据继续有效，不因 V3 宿主停更而作废，也不因
  它有效就反推 V3 宿主的在线能力仍被承诺。
- V4 在线只读验收：`outputs/review/v4-online-acceptance.md`（阶段 A/B、O1/O2/O3）。
- V4 绘制基线/写探针/完整链：`outputs/review/v4-draw-baseline.md`、
  `outputs/review/v4-draw-write-probe.md`、`outputs/review/v4-draw-apply.md`。
- V4 单 PCB 审查与 #89：`tasks/038-eprj3-tierA.md`、`docs/handoff.md` §3.0。
- 以上证据只证明**写明的范围**；未写明的 V4 能力一律按“未验证”处理。
