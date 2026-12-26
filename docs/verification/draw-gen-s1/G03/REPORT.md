# G03 — 独立七桶差距分析与今日最短 A 侧路径（draw-gen-s1）

- 任务 ID：`draw-gen-s1-g03`；分支：`task/draw-gen-s1-g03`；`base_sha`：`cfd112e920d2ba9ddf78058951fe9c57463c98ac`
- 任务 worktree：`E:/boardwise/.tmp_wt/draw-gen-s1-g03`；交付目录：`docs/verification/draw-gen-s1/G03/`
- 机读矩阵：同目录 `gap_matrix.json`（schema `boardwise.g03GapMatrix/1`）；本批 10 组独立复核与补充探针回执：同目录 `g02_recheck_receipts.json`（schema `boardwise.g03G02Recheck/1`）；实战双绘建议：同目录 `STAGE2_PLAN.md`
- 上游只读证据根（实际读取路径，若 worktree 回收则对应主仓同名相对路径）：G01 `E:/boardwise/.tmp_wt/draw-gen-s1-g01/docs/verification/draw-gen-s1/G01/`（`REPORT.md`、`B_SIDE_PLAYBOOK.md`）；G02 `E:/boardwise/.tmp_wt/draw-gen-s1-g02/docs/verification/draw-gen-s1/G02/`（`REPORT.md`、`tool_matrix.json`、`probe_evidence/01..09`）；GOV1 规则 `E:/boardwise/.tmp_wt/draw-gen-s1-gov1/` 下 `AGENTS.md`、`docs/draw-development-process.md`、`.agents/skills/boardwise-draw/SKILL.md`、`tasks/draw-line.md`。
- 本文所有 `evidence/`、`.tmp*`、上游 worktree 路径一律写行内代码不作 Markdown 链接；工程容器（`.esch2`/`.eprj3` 等）不入 git。

## 0. 红线执行与一句话结论

- **红线零触碰**：`src/`、`tests/`、上游 G01/G02 报告、共享热文件（`AGENTS.md`/`SKILL`/`TASKMAP`/`handoff`/`draw.md`/`draw-agent-assets.md`）**零修改**；零 bridge/真机连接与写入；零联网（无 `lib pull`/web/pip）；**未调用任何 `lceda-pro.exe` 进程**（牢记 G02 §0.1 官方 CLI 探针窗口内岳 5 个立创 GUI 进程于 12:19:58 退出的事故教训）；未派生任何子代理；所有 `boardwise` CLI 子进程统一设 `BOARDWISE_NO_AUTO_DAEMON=1` 且只跑 `--help` 或离线文件子命令。
- **七桶差距计数（按 21 个具体差距条目的主归因桶计，Σ=21）**：

| 侧别 | 桶 | primary 计数 | 对应 GAP 编号 |
| --- | --- | --- | --- |
| Agent 侧 | ①需求 | 2 | GAP-01、GAP-02 |
| Agent 侧 | ②知识 | 2 | GAP-04、GAP-06 |
| Agent 侧 | ③用法 | 5 | GAP-05、GAP-08、GAP-11、GAP-13、GAP-14 |
| Agent 侧 | ④反馈 | 2 | GAP-17、GAP-18 |
| Agent 侧 | ⑤流程 | 4 | GAP-03、GAP-07、GAP-19、GAP-21 |
| **Agent 侧小计** | **①–⑤** | **15** | 纯流程/知识/用法/反馈改进可解，不改 `src/` |
| 工具侧 | ⑥真缺操作 | 4 | GAP-09（离线容器骨架）、GAP-10（活页通用 place/add-wire op）、GAP-12（离线 `.esch2` 构件写入器）、GAP-20（画布 isolate/attach） |
| 工具侧 | ⑦实现故障 | 2 | GAP-15（`audit-page` 坐标系混比）、GAP-16（`audit-page` 内部 T 漏并） |
| **工具侧小计** | **⑥–⑦** | **6** | 仅登记与最小复现，须 §2.3 三步单批报批才动 `src/` |
| **合计** | 七桶 | **21** | 9 个生命周期环节全覆盖 |

- **今日最短 A 侧路径三选一结论：选 b**——在**已授权活页（先单页）**上走受控 `profile/离线初稿 profile → draw preflight → draw compile → draw plan → draw apply` 辅助草稿落图，再用 `agent-adjusted` 主链（`move-propose → edit plan --move → moveblock → edit preview/apply`）与窄接口做看图精修，最后过三关与关工程磁盘重载。
  1. **为什么不选纯离线 a 当今天最短路径**：官方 4.1.123 CLI 根本没有 `project create`，`open` 对不存在路径抛 `database not exists`（手册 `docs/draw.md:67` 口径失真，GAP-08）；即便有了容器，`eprj3gen` 本模块自定义公开函数恰 8 个、全是后处理/审计（本批 V1 实测），把「器件+坐标+折点」写成 `.esch2` 只能手拼 `<meta>||<body>|` 记录行，直接撞 `AGENTS.md §0.3` 禁自搓序列化红线（GAP-12）；就算手写出来，Gate 1 的 `audit-page` 在真实负 y 页上有坐标系混比（本批实测 93 条 `outside-sheet` + 44 条 `text-outside-sheet` 假红，标题栏禁地 0 检出失明，GAP-15）和内部 T 漏并（含显式 `JUNCTION` 仍拆网，GAP-16）两处 ⑦；官方 `format validate` 还受 `ELECTRON_RUN_AS_NODE=1` 污染（本批实测当前 DSH 环境即携带）、`--json` 与 `CANVAS` 缺失 `COMPANION_MISSING` warning 影响（GAP-14）。路径 a 今天只适用于**已有合法容器与页面**的离线后处理。
  2. **为什么 b 是合法公开链里唯一今天能从零落器件和线的**：它是公开 CLI 中唯一自带「守卫→放件→逐件 `component_pins` 对 `dx/dy`（不符不画线）→画线→放旗→网表与画布双回验→review findings ERROR 阻 save→save→`export.render` 文档渲染」闭环的链（`draw apply --help` 本批 V8 exit 0；`drawapply.py:5448`），产物记 `automatic`，后续受控局部修改记 `agent-adjusted`，不混账。
  3. **路径 b 最危险的暗礁（必须写进 G04 SOP）**：当 `draw compile` 拒图或返回 `recovery.route="agent-adjusted"` 时，**`agent-adjusted` 在空白页救不了场**——`draw move-propose` 需要既有页 `--evidence` 或已编译 `--layout`，`moveblock` 只动已有图元（总纲 `draw-development-process.md:82`：「`move` 不能无底稿起图」）。所以撞到 compile 拒图时，**严禁**按惯性去空白页跑 `move-propose` 死循环，更严禁改电气/拆功能岛硬凑编译器；应回 01 核对语义规格（不碰电气事实），若规格无误仍拒图，则如实判「路径 b 在本题首稿落图受阻」，向主代理申请路径 c 的专项授权（已授权单活页原子补缺/对照）或按 §2.3 报批 T1 通用落件/连线 op。
  4. **路径 c（bridge 活页原子创建器件/导线）定位**：源码与 connector 实现核实原子放置原语齐全且**单动作自带写后回读**（`sch.place_wire` 验 `landed`/`net`、`sch.place_power` 验 `verified`、`sch.place_netlabel` 三态 `landedAnyway`、`sch.place_component` 解析阶梯与超时 `landedAnyway`），但跨原语无整组 after-proof 与自动回滚；`docs/draw.md:67` 明确禁用它拼装新多页工程，`AGENTS.md §0.3` 禁把它写成绕主链的手摆全图坐标生成器。因此今天它只作**已授权单活页上的局部补缺**（补 NC 叉、漏旗/标签或少量缺件）或经岳专项批准的授权对照实验，不作默认从零整图主链。本阶段只分析源码与目录，未实跑任何 bridge 写。
  5. **严禁调 `easyedatool` 替 A 画**：总纲 §2.4:56-57 已撤销 R-B；`easyedatool` 及其 TOML/布局/网表绝不流入 A 侧（G01 `REPORT.md:373`）。

## 1. 全链路 9 环节七桶差距矩阵（人读表）

> 机读完整字段（含每项 `factStatus`、`sixSeven` 详卡）见 `gap_matrix.json` 的 `stages` 与 `items`；本表与 `gap_matrix.json` 逐行对应。

| 环节 | B 侧参考方法怎么做（G01 依据） | A 侧现有真实资产与本次实测状态（G02/本批依据） | 主要差距（GAP） | 归因类别 | 最小解法 |
| --- | --- | --- | --- | --- | --- |
| **(1) 自然语言／原理图需求提取与歧义处理** | 前置 01 三件套：`requirements.md` 按供电/电源轨/主链/接口/保护/隔离/机械七类拆条；`topology_and_parts.md` 画文字框图标核心附件与左进右出流向；`expected_pins.json` 记 SHA-256；电压/耐压/协议极性冲突/自相矛盾记 `needs_user_decision`，常规档位写 `assumptions.md`（G01 `B_SIDE_PLAYBOOK.md:129-158`） | 总纲 §3.4:105-110 与 §4.2:184-190 有规则原文；`CircuitSpec`（`circuitspec.py:172`）可装电气事实；`draw propose --intent` 只吃已结构化意图转 `PresentationSpec` 草稿（G02 `d2_propose_islands_v4facts_explain`，`--help` exit 0）。本阶段未跑 01 端到端（无对应 01 机器闸） | **GAP-01**：需求条目化与「满足/等价/漏项/做错」映射模板缺失；**GAP-02**：必停问与可自主假设边界靠口头自觉；**GAP-03**：01 SHA-256 冻结与一图一责任子代理贯穿未模板强制 | ①需求（2）、⑤流程（1） | G04/G06 出 `design-intent.json` 模板：`requirements[]` 挂功能块与网、四类必停问字段、三分表与来源 SHA-256；一图一子代理贯穿 01/02 写进派单与目录合同 |
| **(2) 选型、官方库／符号与引脚／极性／封装资料核实** | 三种写法：`lcsc`（不叠 `part`）、内置 `sym+fp`（注意内置 `DIODE` 1=K 而 `LED` 1=A）、自建 `[[symbols]]+fp`；离线先盘点隔离库 `part.toml` 与符号 `designator`/`units.pins`（`EASYEDATOOL_LIB` 防原库被写与缺库联网）；`footprint` 量尺寸对 land pattern；缺件按库内替代→内置二端→自建矩形符号→停问降级；库 `designator` 会把 `T?` 变压器漏核心、`U?` MOS 误判核心（G01 `REPORT.md:151-185,232-248`；`B_SIDE_PLAYBOOK.md:94-145`） | `SymbolProfile`（`symbolprofile.py:236`）与 `sch.component_pins`（`draw-agent-assets.md:201`）；**本批源码+V10 实测补充 G02 漏项**：`from_parsed_symbol`（`:886`）与 `unit_profiles_from_parsed_symbol`（`:1094`）及 `parsers/elibz.py:141 symbol_profile()` 可离线从解析符号推导脚尖/body/方向（实测返回 tip/direction/length），但 `texts=[]`（`:305-312`）且 rot90/270 宿主重锚文字（`:318-322`）；`v4-facts --out-profiles` 不重测文字几何；`SKILL.md:359` 禁未真机量过的 profile 落图 | **GAP-04**：选型/封装/脚号/极性缺 datasheet 页码级证据字段，库 `designator` 元数据不可信；**GAP-05**：离线 profile 推导函数被漏知、文字锚与 rot 重锚校准工序不清 | ②知识（1）、③用法（1） | G04/G07 器件脚网核对表（每件附 `deviceUuid`/LCSC、封装、逐脚功能与极性出处、显式 `core` 不靠位号字母）；profile 两阶段（离线 `from_parsed_symbol` 出初值 → 落真机前活页实测脚尖与文字锚） |
| **(3) 电气拓扑补全、电源地与隔离域、NC/未提及脚冻结** | `nets` 同名即连、`nc` 打 × 免悬空警告、都不写=未提及脚物理悬空（ERC 警告 exit 1）；严禁为刷 `erc exit 0` 把未提及脚接电源地或冒充 NC；`power`/`ground` 名单声明电源/地；默认 ERC 抓不到 `BOOT0_N` 脚功能错与光耦共地，丙未提及 `U1.63/U1.64` 曾被误接 `GND`/`VCC_3V3`（G01 `REPORT.md:187-205,343-347`） | `CircuitSpec` 电气事实（不塞分岛）；`audit_esch2_page` docstring（`eprj3gen.py:1833-1836`）明确 `explicitNc` 只列带 `NO_CONNECT ATTR` 的脚、`unmentionedPins` 单列；bridge `sch.set_pin_no_connected` 带 `expectedPinNumber`/`expectedNoConnected` 前后核对（`docs/bridge.md:472`）；总纲 §4.2 item 2/6/7:185,189-190 要求三分表与隔离地禁共地。本阶段禁真机未实测落 NC 叉 | **GAP-06**：拓扑补全（去耦/上拉/续流/终端/反馈）、隔离域禁共地与 NC/未提及知识边界易错 | ②知识（1）（交叉 ①需求） | 01 模板强制每颗 IC 逐脚三态归一（`nets`／`explicit_nc` 附 datasheet 依据类型／`unmentioned`）+ 显式 `power`/`ground`/隔离域名单；C 审独立按 datasheet 核脚功能 |
| **(4) 整图功能分岛、主链读向、页幅规划** | TOML `group` 指 `[[blocks]]` 分框、`title` 写信号流标题；核心判定绑死库符号 `designator` 是否 `U`（`ic=true` 只能写自建符号）；核心在左附件在右、跨核心切标签、放不下自动加页；`size` A4/A3。固有缺陷：无核心/块坐标与流向字段、框间距恒 20、流向可颠倒（G01 `REPORT.md:223-254,262-285`） | `PresentationSpec` `modules[].core`/`role`/`mainPaths`+`attachments`/`islands[].side`（SKILL `:73-112`）由 Agent 显式定语义；`draw preflight` 只读实测图幅不默认 A4 并给标题栏禁地（`docs/draw.md:55-61`）；700AN 跨岛铜硬拒（`draw-agent-assets.md:262`）、700AK 空间审计仅 soft evidence（`:261`）；多 group assembler 仅有限合成证据（`:184`）。本批 V3 实测 `rc_replay` compile 候选 `scope=single-module` | **GAP-07**：分岛未先答「两岛有没有铜」（有铜同岛无铜标签）、旗/标签名单靠网名猜（`HVDC` 当信号）、标题栏禁地未前置 | ⑤流程（1）（交叉 ③用法） | G04 分岛前三件事（功能理由/空间信号关系/预期图形结果）+ 跨岛边界表 + `power`/`ground`/禁标签白名单 + `core/pageframe` 标题栏禁地矩形；拒图先查语义不硬凑 |
| **(5) 白纸建工程与器件实例落图** | `easyedatool gen design.toml --out <新目录> --no-pour --layout pages` 离线直建文件夹 `.eprj3`（`P1.esch2` + 自动摆位未布线 `PCB1.epcb2`），固定 `time` 可逐字节复现；首建禁用 `--schematic-only`（与 `--no-pour` 互斥且须 PCB 已有器件封装）；禁离线跑 `serve`/`route`/`lib pull`（G01 `REPORT.md:83-106`；`B_SIDE_PLAYBOOK.md:215-237`） | 离线 a：`eprj3gen` 只后处理不建容器/实例（V1 实测 8 函数、`render_esch2_text` 对 records 抛 TypeError，`eprj3gen.py:264-275`）；官方 CLI 无 `project create`（G02 `d1_official_open`），真实 `dmt_Project.createProject` 须在线 session 且 `fileFormat=EPRJ3` 仅半/全离线模式生效（`api-types.d.ts:2212`）。活页 b：`draw preflight → compile → plan → apply` 受守卫落编译 `draw-module`（`draw apply --help` exit 0，`drawapply.py:5448`）；`move-propose`/`moveblock` 不能白纸起图（V6，`cli.py:40235` 拒离线计划执行）。活页 c：bridge 原子 place 目录存在（`docs/bridge.md:458`） | **GAP-08**：手册「官方 CLI 新建 `.eprj3`」失真（③）；**GAP-09**：纯离线容器骨架初始化缺受守卫入口（⑥）；**GAP-10**：活页缺 Agent 指定坐标的通用 `place-component`/`add-wire` 受守卫 op（⑥，本批 `changeplan.py:1633` 实测拒） | ③用法（1）、⑥真缺操作（2） | 今天从零落图走活页路径 b；容器初始化更正为在线 `createProject`（G08）或授权 `test v4` `sch.doc.new`；⑥ 两项按 §2.3 登记最小复现，不擅自改 `src/` |
| **(6) 导线／网络／旗标／标签／文字落图** | `pages` 只给「核心↔一脚附件」一根绘制根网画正交 T 实线树，跨核心/跨岛改短桩+标签，其余多核心脚短桩+标签；`power`/`ground` 关不掉根线电源网标；块框线像导线；`[[texts]]` 是 PCB 丝印不上原理图，原理图注释只有 `blocks.title` 与 `value`（G01 `REPORT.md:260-300`） | 路径 b 由 `draw apply` 布编译线放旗；`moveblock` `wireOps`/`attachmentOps`（直 stub 附件 `keep`/`move-with-group`、700T netflag 换旗、`wirePaths`、窄 T，`draw-agent-assets.md:149-156`）；`PlanAttributeMove`/`sch.move_attribute` 只挪已有 ATTR 不新建标签（G02 `d4_attribute_moves`）；bridge `place_wire`（自带 readback/net 核对）、`place_power`、`place_netlabel`（离脚补 stub，三态 `landedAnyway`）、`place_text`（装饰无电气，`docs/bridge.md:461-466`）；离线 `eprj3gen` 只 sync 旗 `Name` 坐标（V1/本批源码核 GND `(fx,fy-25)` `CENTER_MIDDLE`）与建议标签位置，不写 `NET ATTR`（GAP-12） | **GAP-11**：旗 `Name` null 留旧位、10 网格、标签掉行间、`place_text` 当网标、S-22 脚尖急折等几何/电气契约易错（③）；**GAP-12**：离线 `.esch2` 构件/WIRE/NET ATTR 记录无受守卫生成写回器（⑥） | ③用法（1）、⑥真缺操作（1） | G04 给旗/线/标签/文字铁律速查（5 网格、`Name` 显式坐标公式、`parentId` 管电气、`x/y` 只管字、跨岛信号标签白名单、禁 `place_text` 代网标）；离线写页缺口由活页落图绕开 |
| **(7) 自审、格式 validate、逐脚电气核对** | 七步自检：`gen` 首行/次行计数（位号藏起/出图框/压标题栏/重叠非 0 仍 exit 0）与自动 ERC（不加 `--no-drc`）→ `check`（LF/BOM/版本号+原理图↔PCB 自比，不证明对题）→ `erc` 与 `--pins` 分开（警告 exit 1）→ `hookup` 先看规则数（0 规则空转）→ `netlist --format csv` 对 01 `expected_pins` 逐脚核 → 导出；官方 `format validate` 不在参考链，丙 17 页 0E/1W（G01 `REPORT.md:318-352`） | 官方 `format validate`（本批未跑官方 exe；受 `ELECTRON_RUN_AS_NODE=1` 污染、`--json`/文件重定向与 `CANVAS` 缺失影响，GAP-14）；`audit-page`（须传 `--expected-nets` 才核网表，但本批实测有坐标系混比 ⑦ 与内部 T 漏并 ⑦）；`draw lint`（本批 V4 实测缺 sidecar 时 exit 0 但 4 谓词 skipped）；`draw compile`（本批 V3 实测 `ok=true` 但 `delivery.ok=false`、`status=unverified`、未建 `--json` 父目录 exit 5）；`lceda netlist`/`sch.netlist` 历史真机已验本批未重跑 | **GAP-13**：只看 exit 0／`ok` 不看 `expectedNetlistChecked`/`checked`/`skipped`/`delivery.ok`（③）；**GAP-14**：官方 CLI/`lceda` env 污染与焦点页前提（③）；**GAP-15**：`audit-page` record 负 y 与 canvas `(0,0,W,H)` 框混比假红+标题栏失明（⑦）；**GAP-16**：`audit-page` 内部 T 含 `JUNCTION` 仍漏并（⑦） | ③用法（2）、⑦实现故障（2） | 回执判读硬清单（核 `expectedNetlistChecked=true`、`checked`、`skipped=[]`、`delivery`）；清 `ELECTRON_RUN_AS_NODE` 后文件重定向跑 `format validate --json`；`audit-page` 两处 ⑦ 绕过用法见 §3，修尺按 §2.3 报批 |
| **(8) 原生渲染看图、语义级看图纠错与局部返工** | `render <工程> --view sch --page N -o <唯一文件>.png`（必须显式 `--view sch`，默认是 PCB 顶视图；自带软件渲染非立创原生）并用图像工具打开亲看；返工按层改 TOML（电气改 `nets`/`nc`、版面改 `group`/`value` 长度/`size`），干净重生成到 `rNN` 新目录保留首稿；两轮硬止损（G01 `B_SIDE_PLAYBOOK.md:289-306,381-396`） | Gate 3 原生通道：`export.render`（`getExportDocumentFile` 文档渲染，传 `pageUuid`，多页激活后等 1.2s）或 `boardwise lceda render`（只读焦点页）；局部主链 `draw move-propose` → `edit plan --move`（`moveblock` after-proof）→ `edit preview/apply`；具名拒：镜像/多人旋转、弯 stub 随动、任意 T、跨未受影响线 T（总纲 `:95`）；画布 `isolate/attach` 无执行器（GAP-20）；离线 `svgpreview`/`render_schematic_svg` 非原生外观（`draw-agent-assets.md:206-208`） | **GAP-17**：把 `compile ok`/自比/空转绿当交付、离线 SVG/视口截图当原生图、旗蓝字误判网标（④）；**GAP-18**：看图后拆岛凑编译/改期望表/窄形状反复试参不停（④）；**GAP-19**：03/C/D 上下文污染、先读解释再看图、退回换并行绘图者（⑤）；**GAP-20**：画布级通用 `isolate_part`/`attach_part` 执行 op 缺失（⑥，仅 C2 绕不过，C1 可绕） | ④反馈（2）、⑤流程（1）、⑥真缺操作（1） | 03/D 全新上下文先盲读原生 PNG 落盘 SHA 再对账；返工退回同一责任子代理另存 `r01` 记 `agent-adjusted`；拒因按「意图→用法→局部窄接口」路由，两轮无新证据硬止损 |
| **(9) 宿主保存关闭重载与持久化验证** | EDA 开着工程有缓存：必须先关页面/工程→写盘→再打开（`gen` 不改索引版本号，反序会旧版本号写回致重开仍旧内容）；禁 `setDocumentSource` 灌源码与乱调 `openProject`；参考本阶段离线自检，宿主三关留待获准串行真机环节（G01 `REPORT.md:309-312,348-349`） | `sch.doc.save` 严格 `saved===true` 才算保存（`docs/bridge.md:485`），bridge 保存最高 `saved_unverified`；`doc.open` 只切标签不从磁盘重载（`docs/draw.md:417`）；`boardwise lceda netlist` 固定 Protel2 带 `--project`/`--page` `TARGET_MISMATCH` 预检但不切页（本批 V7 源码核 `lceda_cli.py:690-700`）；总纲 §4.4:228-235 硬闭环、UniqueId+坐标/rotation/mirror 重编号映射与错网负控规则齐备。本阶段禁真机未实跑 | **GAP-21**：首稿/失败未先封存即覆盖；把切 tab/`saved_unverified` 当重载；保存重编号后用旧位号表硬比；对拍脚本无错网负控恒绿；跨页同名网未按本页 UniqueId 过滤（⑤） | ⑤流程（1）（交叉 ③用法） | G04/G10 持久化十步硬清单：r00 快照 SHA 封存→保存→关工程→核磁盘文件与备份 SHA→磁盘重开→核 `projectUuid`/页 uuid→激活+轮询+1.2s→Protel2 过滤本页 UniqueId+重编号映射→1–2 项错网负控先红后绿→原生 PNG |

## 2. 七桶归因纪律与边界说明

1. **口径依据**：总纲 `draw-development-process.md:148-150`（§3.6）。Agent 侧五桶（①需求、②知识、③用法、④反馈、⑤流程）通过改 SOP、模板、知识核对单、回执判读与流程纪律解决，**不改 `src/`**；工具侧两桶（⑥真缺操作、⑦实现故障）只能在排除 ①–⑤ 并留最小复现真实回执后登记，后续补工具必须走 `AGENTS.md §0.3` 三步单批报批，**严禁夹在画图或双绘批里顺手改**（总纲 `:52`）。
2. **与 G02 `gapClass` 字母口径的映射（本批独立重映射，非照抄）**：G02 的 `a_usage_or_feedback` 在本矩阵按内容拆进 **③用法**（命令/参数/手册口径失真，如 GAP-08/13/14）与 **④反馈**（误读回执/视觉误判，如 GAP-17）；G02 的 `b_input_preparation` 不另设第八桶，凡属 Agent 资料/意图未备齐的归 **①需求／②知识／⑤流程**，凡属命令契约未写清怎么准备的归 **③用法**（如 `SymbolProfile` 校准工序归 GAP-05 ③）。
3. **主归因唯一计数、次归因只作交叉引用**：21 个条目按最主要可解层定唯一 `primaryBucket`（`Σ=21`），交叉桶列在 `secondaryBuckets`。例如 GAP-05 主桶为 ③用法（工序未写清怎么用现有 `from_parsed_symbol` 与真机校准），次桶 ②知识。
4. **精力分配对齐总纲 §2.1**：本矩阵 15/21 项差距属于 Agent 侧（①–⑤），6/21 属于工具侧（⑥–⑦），且 ⑥ 中 GAP-12（离线构件写入）与 GAP-09（纯离线容器）在首轮双绘主走路径 b 时可完全绕开、GAP-20（画布拆接）在 C1 初稿可完全绕开——真正可能卡首轮「能画」的工具侧硬骨头集中在 **GAP-10（compile 拒图时缺通用活页 place/add-wire 受守卫 op）** 与 **GAP-15/16（若拿 `audit-page` 当离线 Gate 1 尺会失真）**。这印证了总纲 **40/25/25/10/0** 精力建议（Agent 流程/Skill/工程判断 40% 优先、编译器算法扩充 0%）是完全正确的。

## 3. 全部 ⑥／⑦ 项逐项审计卡（6 项）

> 以下 4 项 ⑥（GAP-09、GAP-10、GAP-12、GAP-20）与 2 项 ⑦（GAP-15、GAP-16）均给出：①–⑤ 排除理由、G02 与本批源码/CLI 行号、最小复现、最窄通用接口、G06–G11／首轮双绘绕过性。完整结构化版本见 `gap_matrix.json` 同名条目 `sixSeven` 字段。

### GAP-09（⑥真缺操作，环节 5）：纯离线（无在线宿主 session）受守卫初始化空白 .eprj3 容器与页骨架的工具入口缺失

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d1_official_open（app.js openProject throw 'database not exists'）、d1_official_createProject_via_invoke（api-types.d.ts:2212,2237,2496-2517,2543）、gapClassificationAbc.c_missing_guarded_ops c-1；本批复核 V1（draw eprj3 --help exit 0，子命令 4 个）与 V7（lceda --help exit 0 全只读），回执在 g02_recheck_receipts.json
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：需求已明确为空工程 1 页指定图幅，无歧义（非需求提取漏/偏）
  - ②知识：createProject API 名与参数已由 G02 从 api-types.d.ts:2212,2237 核实，非不知道接口知识
  - ③用法：按官方 CLI --help/命令树核实确无 project create；boardwise draw eprj3 --help 本次实测确无 create；非少传参数（用法错误已排除，属手册写法本身与工具现实不符）
  - ④反馈：boardwise 命令直接 exit 0 列出 4 个后处理子命令，非误读回执
  - ⑤流程：严格按 §0-pre 指定的新建整份 .eprj3 路线走第一步初始化，非跳主链改用野路子
- **最小复现输入与回执**：在空目录尝试用 boardwise 公开 CLI/模块 API 生成含 1 页 A4 SCH_PAGE 的 .eprj3 文件夹：枚举 --help 无任何命令返回新容器路径（本次已实测 draw eprj3 / lceda --help 确认）；官方 lceda-pro open --path <不存在目录> 按 G02 静态核 app.js 必抛 database not exists（本阶段禁跑官方 exe，未实跑，标为源码推断复现）。
- **建议的最窄通用操作接口（非电路专用算法）**：新增一个窄域「空白测试工程骨架初始化」受守卫 op（例如 boardwise lceda-project init --name <名> --dir <隔离目录> --sheet A4 --json），内部只调官方 eda.dmt_Project.createProject + createSchematic(Page) 并 waitForReady、回读 projectUuid/pageUuid/Width/Height/离线模式标志后落 receipt；不写任何器件坐标、不做布局布线，严格校验目标目录为空且不在禁地。
- **能否在首轮双绘绕过**：能（有条件）；**能否在 G06–G11 绕过**：能（有条件）。具体通道：G08/G10 在已授权在线宿主窗口内直接用官方 session invoke 调 eda.dmt_Project.createProject（手册更正后的人工/子代理脚本步骤，无需改 src）创建独立测试工程骨架，或在岳点名授权的 test v4 内用 bridge sch.doc.new 新建空白页做单页双绘，由宿主自己生成原生容器
- **绕过边界与代价**：只能在「有在线宿主 session + 已授权」时绕开纯离线容器生成缺口；纯离线零 session 下绕不过。若新建独立测试工程名不在 daemon 默认写白名单（默认仅 test v4），bridge 写入还须预配 BOARDWISE_WRITE_PROJECTS 并走 R1–R3 与 bridge-real 锁；官方 invoke 路径写也须任务书点名授权。
- **绕不过的部分**：无宿主在线 session 的纯离线工程骨架初始化

### GAP-10（⑥真缺操作，环节 5）：活页 ChangePlan/edit apply 缺少 Agent 指定任意坐标/姿态放件与自由连线的通用受守卫 op

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d3_edit_changeplan_kinds（changeplan.py:142 SUPPORTED_KINDS、:943 闭键、:1626 拒绝分支；cli.py:32801,32806,33023-33039,35204）、d3_lcedaapply（lcedaapply.py:2026-2032 只收 draw-module；本次另核 :2035-2045 拒 attribute_moves/valueKey/valueVisible=False）；本批 V2 独立重跑 from_jsonable 在 changeplan.py:1633 拿到 ChangePlanError 原文（g02_recheck_receipts.json）
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：Agent 已给出明确的器件、坐标、姿态与目标网表，意图本身无歧义
  - ②知识：放件原语所需 deviceUuid/LCSC 与坐标均已给定，非脚号知识不清
  - ③用法：严格按 ChangePlan 官方 schema（planVersion/source/target/change/preconditions/expectedPostcondition）构造并调用公开 from_jsonable 仍在 changeplan.py:1633 因 kind 不在 SUPPORTED_KINDS 具名拒绝；即便改 kind='add-component' 也受 cli.py:32801,33030-33034 规则与闭键限制，非调用姿势传错
  - ④反馈：返回显式 ChangePlanError 拒绝文本而非静默失败，非误读回执
  - ⑤流程：已先核对 §0 主链职责：move-propose/moveblock 官方明确只动既有图元（总纲 :82），draw plan/apply 只吃编译 draw-module，不能凭空放任意指定坐标件；不是没走主链，而是主链新增图元段只有编译器一个上游
- **最小复现输入与回执**：已实测（纯离线内存，不改 src、不连 bridge）：调用 boardwise.core.changeplan.ChangePlan.from_jsonable({'planVersion':1,'route':'agent-adjusted','source':{'inputSha256':'a'*64},'target':{'projectUuid':'p','pageUuid':'pg'},'change':{'kind':'place-component','part':'R1','x':100,'y':200},'preconditions':[],'expectedPostcondition':[]}) → ChangePlanError at changeplan.py:1633；kind='add-wire' 同样 :1633 拒绝。
- **建议的最窄通用操作接口（非电路专用算法）**：在现有 ChangePlan 与 edit plan/edit apply 中增加通用 place-component（参数 lcsc／deviceUuid+libraryUuid, x, y, rotation, mirror, designator, pageUuid）与 add-wire（points, net）及窄 add-flag/add-netlabel/set-nc kind：planner 复用现有 live 位号池/空闲检查与 PlanWireOp 结构，apply 复用 draw apply/lcedaapply 已有的「放件→component_pins 对 dx/dy→不符停在线前→画线→放旗/标签→netlist 与画布双回验」顺序，补整批前置快照与失败补偿清理。只提供确定性执行原语组合，不新增任何自动布局/自动布线器。
- **能否在首轮双绘绕过**：部分能；**能否在 G06–G11 绕过**：部分能。具体通道：①首选路径 b：若电路可编译（compile ok=True），用现有受守卫 draw preflight → compile → plan → apply（draw-module 本身在 SUPPORTED_KINDS 内）完成整页新件与导线落图（G09/G11 通道）；②在已授权单活页上，若 compile 草稿只缺少量件/线/NC/旗，可用 bridge 现有受守卫原子写动作局部补缺：sch.place_component（risk=write，docs/bridge.md:458；connector/src/actions.ts:7195 起按 deviceUuid/libraryUuid→lcsc→keyword 顺序解析并写位号）→ sch.component_pins 核脚尖 → sch.place_wire（自带 readback 与 net 一致性核对，docs/bridge.md:461）→ sch.place_power（:464）→ sch.place_netlabel（三态 landedAnyway :462）→ sch.set_pin_no_connected（expectedPinNumber 前后核对 :472），失败用 sch.delete_primitives（:466）按已回读 primitiveId 补偿清理
- **绕过边界与代价**：draw plan/apply 绕不过「compile 拒图」前提；bridge 原子拼装没有跨原语自动事务回滚（须调用方脚本按批次回读与补偿）、不产 ChangePlan route 账（台账如实记 bridge-atomic 证据）、place_netlabel 离脚会让宿主补 stub 导体（SKILL §5C.3）且 landedAnyway=null 禁盲重试、place_text 无电气；docs/draw.md:67 明确禁止用逐件画布放置 API 拼装新多页工程；AGENTS §0.3 禁把原子拼装写成手摆全图坐标的平行布线器。因此路径 c 整图从零批量落图必须先获岳/主代理明确路线授权，不能默认当主链。
- **绕不过的部分**：编译拒图且无既有底稿时，没有一条公开受守卫 CLI 能按任意手摆意图完成带 moveblock 级整组 proof 的从零整图落图；新多页工程从零逐件画布拼装被手册明确禁止。

### GAP-12（⑥真缺操作，环节 6）：离线 .esch2 器件实例/WIRE-LINE/电气 NET ATTR/旗实例写回生成器缺失，eprj3gen 只是后处理器

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d1_eprj3gen_create_capability 与 d2_eprj3gen_coords_to_esch2（eprj3gen.py:1,264,354,571,599,714,889,1196,1813 八个函数行号；probe_evidence/04 render_esch2_text TypeError）、c_missing_guarded_ops c-2；本批 V1 独立复核 8 个本模块公开函数名与 TypeError 原文（g02_recheck_receipts.json）
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：器件清单、坐标、导线折点与网名全部由调用方显式给定，无需工具理解需求
  - ②知识：库 Symbol/Device uuid 与库前缀块由输入提供（缺失属输入准备 b 而非本 op 内部缺陷），但即便库块与坐标齐全也无函数生成实例记录
  - ③用法：render_esch2_text 按 docstring 只接受带 text 的 _emit payload，传 records 抛 TypeError 是其声明行为——问题在于全部 8 个公开函数签名里没有任何一个接受 parts/wires/labels 模型，不是参数拼写错（③已排除）
  - ④反馈：函数签名与返回 JSON 均明确无写回文本能力，非误读
  - ⑤流程：已查资产盘点 draw-agent-assets.md:140 与手册 draw.md:88，二者自己写明 eprj3gen 是后处理非生成器；执行手册「离线写 .esch2」被卡在工具层无受守卫写入端，非跳主链
- **最小复现输入与回执**：已实测：向 eprj3gen 公开 API 找消费 parts=[{'designator':'R1','symbolRef':'sym-r','x':100,'y':200,'rotation':0}]、wires=[[[100,200],[150,200]]] 的构造函数为 0 个；调用 render_esch2_text({'records':[1]}) → TypeError: payload does not carry serialized .esch2 text (pass the page as record-stream text, not a record sequence)。
- **建议的最窄通用操作接口（非电路专用算法）**：在现有 boardwise.engines.eprj3gen 增加纯函数 build_page_records(page_text, *, parts, wires, flags, labels, nc=()) 并在 draw eprj3 下挂一个薄 CLI（如 build-page --page <既有模板页> --intent <显式构件.json> --out <新.esch2>）：内部复用现有 _read_page / parsers.epru_stream / _emit 与 _net_markers 校验，只做「给定 symbol/device uuid + 显式位姿 → COMPONENT 与 Designator/Symbol/Device/Value ATTR；给定折点 → WIRE/LINE 与 parentId 绑定的 NET ATTR；旗实例 + Global Net Name + Name 显式坐标；NO_CONNECT ATTR」的确定性序列化与闭键/5 网格/库引用守卫，不做任何器件自动摆位或导线自动寻路。
- **能否在首轮双绘绕过**：能（有条件）；**能否在 G06–G11 绕过**：能（有条件）。具体通道：首轮双绘与 G09–G11 只要走「活页落图」主通道即可完全绕开离线写 .esch2：可编译电路走 draw preflight → compile → plan → apply（路径 b，由 draw apply 在活页写原生器件/导线/旗并由宿主保存成 .esch2），或经明确授权的 bridge 原子 place 局部补缺；宿主保存重载后即得到原生持久化工程，不需要 Agent 写一行 .esch2 文本
- **绕过边界与代价**：绕开的是「纯离线手写/构造 .esch2」这一环节，不是绕过三关：落活页后仍必须过 format validate（如验文件）/ Gate 1 + 关闭重载 Protel2 + 原生 PNG。若坚持「纯离线零宿主生成整份 .eprj3」路线，本缺口完全绕不过（手写记录流违 §0.3，禁用）
- **绕不过的部分**：无宿主活页参与下从零离线构造整页 .esch2 原生记录的受守卫能力

### GAP-15（⑦实现故障，环节 7）：audit_esch2_page 坐标系混比：record 负 y 与 canvas (0,0,W,H) sheet_box/title_box 直接比，真实页假出界且标题栏失明

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d4_audit_page 与 separateToolBugCandidates7 第 2 条（eprj3gen.py:1938，probe_evidence/03 negativeYSampleIssues）；本批扩展核实 eprj3gen.py:11-15,138-140,1873,1909,1934-1962 与 pageframe.py:354-360,401-413,424-430，并在真实页 evidence/068d1c/fixed/flyback/base/reference/sch/Schematic1/P1.esch2 上无覆盖复现 93+44 假错与 0 标题栏检出（回执 g02_recheck_receipts.json V5 realEvidenceEsch2Audits）
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：页文件自身声明 Width=1170/Height=825（status=declared），输入图幅毫无歧义（①排除）
  - ②知识：与器件脚号/极性知识无关（②排除）
  - ③用法：用默认路径调用 audit_esch2_page(text) 不传任何自定义 sheet_attrs/坐标覆盖，完全按 docs/draw.md:87 手册用法；sheet_box 和 title_box 都是工具内部自算，非用户传错框（③排除）
  - ④反馈：回执 JSON 字段明确给出 outside-sheet 消息与 issueCounts，如实反映工具输出而非读错字段（④排除）
  - ⑤流程：在落图前按 SOP 执行 Gate 1 自审，流程顺序正确（⑤排除）
- **最小复现输入与回执**：已实测最小调用（只读内存/已有文件，零写入）：python -c "from boardwise.engines import eprj3gen as g; from pathlib import Path; a=g.audit_esch2_page(Path(r'evidence/068d1c/fixed/flyback/base/reference/sch/Schematic1/P1.esch2').read_text(encoding='utf-8')); print(a['summary']['issueCounts'])" → outside-sheet=93, text-outside-sheet=44（真实页位于 0..-825 record y 图框内）。
- **建议的最窄通用操作接口（非电路专用算法）**：不新增工具，只修现有 audit_esch2_page 内部坐标换算一处（保持函数与 CLI 签名不变）：把 canvas 系 sheet_box (x0,y0,x1,y1) 与 title_box (tx0,ty0,tx1,ty1) 统一换算到 record 系——按 canvas y = -record y 映射，record 框应为 (x0, -y1, x1, -y0)（即 (0,0,1170,825) → (0,-825,1170,0)，标题栏 (460,10,1160,190) → (460,-190,1160,-10)）；并对 _placed_bodies / 锚点 / wires_raw / text 框在比较前断言同属一个坐标系。按 AGENTS §0.3 须先报批再改 src。
- **能否在首轮双绘绕过**：能（有条件）；**能否在 G06–G11 绕过**：能（有条件）。具体通道：首轮双绘主走路径 b（活页 draw preflight/compile/plan/apply）时：①compile/plan/apply 内部用 canvas 系 pageframe（draw-agent-assets.md:260 out-of-page、preflight 实测 Width/Height 与标题栏，draw.md:55-61）做图幅与标题栏守卫，不依赖 eprj3gen.audit-page 的几何段；②Gate 3 用原生 PNG 逐岛亲看标题栏与边框；若对离线 .esch2 调 audit-page，只采用其并查集连通结果（须给 --expected-nets 且避开内部 T），几何 outside-sheet/title-block 段显式标「已知 ⑦ 口径失真，不作判据，转人工/原生 PNG 复核」
- **绕过边界与代价**：改不了 audit-page 自身的输出真假（不能骗自己说它过了几何闸）；纯离线 .esch2 路线若没有其他 canvas 系标题栏检查器，标题栏禁地在工具层绕不过，必须靠人工核算标题栏矩形（canvas y 转 record y）或原生 PNG 把关
- **绕不过的部分**：audit_esch2_page 自身在真实负 y 页上的 outside-sheet/title-block 判读准确性与 ok 字段可信度

### GAP-16（⑦实现故障，环节 7）：audit_esch2_page 并查集漏并内部 T（一段端点落在另一段内部，含显式 JUNCTION 仍漏并）

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d4_audit_page 与 separateToolBugCandidates7 第 1 条（probe_evidence/03_eprj3_audit_and_t_junction.json；丙校准 docs/verification/ref-calib-1226/REPORT.md:133-138）；源码 eprj3gen.py:1408-1463（_UF 与端点 point_index 构建）；本批 V5 与 followUpChecks 独立复现并补测 JUNCTION 记录仍漏并（g02_recheck_receipts.json）
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：期望网表 VCC_3V3={R1.1,R2.1} 明确无歧义（①排除）
  - ②知识：与器件知识无关，电阻引脚位置已按测试符号定义核对（②排除）
  - ③用法：输入为合法 .esch2 WIRE/LINE 记录流，expected_nets 格式正确；对照组仅把内部 T 拆成共享端点的两个线段即得正确结果，证明不是调用参数传错（③排除）
  - ④反馈：summary.expectedNetlistChecked=true，工具确实执行了网表检查且给了具体 mismatch 回执，非跳过或误读（④排除）
  - ⑤流程：按 Gate 1 正常调用，非跳步骤（⑤排除）
- **最小复现输入与回执**：已实测：构造同一 lineGroup 两段 LINE [(500,250,500,450),(500,350,300,350)] + R1(300,350) + R2(500,250)（及可选 JUNCTION(500,350)）→ audit_esch2_page(..., expected_nets={'VCC_3V3':['R1.1','R2.1']}) 返回 ok=False、net-member-mismatch、derivedNets 中 R1.1 与 R2.1 分属 NET1/NET3；改共享端点分段后合并为同网。
- **建议的最窄通用操作接口（非电路专用算法）**：不新增接口，修现有 eprj3gen._connectivity_audit（:1440 附近）内部并查：在精确端点合并之外，对所有线段的端点/引脚点/标记点做「点在线段内部（含 5 网格共线容差内）则与该段建立内部节点并 union」的正交线段关联（或先把线段按落在其上的接触点切分后再 union），同时按立创导体语义处理 JUNCTION（若业务规定无结点跨线 T 不算接触，则至少对带 JUNCTION 或同 WIRE lineGroup 内的分支端点做接触合并并写清规则）。复用 readability._segment_links 的成熟关联口径，不另起第二套连通模型。
- **能否在首轮双绘绕过**：能（有条件）；**能否在 G06–G11 绕过**：能（有条件）。具体通道：①首轮主走路径 b 活页落图：连通终裁用宿主重载后 Protel2 / sch.netlist 逐脚对拍（总纲 §4.4 Gate 2），不用 audit-page 替代 Gate 2；②若用 audit-page 离线核网表，在显式生成几何时把 T 接点处的干线在分支点拆成共享端点的两段（本次对照组实测这样 audit-page 即正确合并，且不改变铜几何与期望表）
- **绕过边界与代价**：宿主回读后若把线段重新合并成内部 T，离线 audit-page 仍会假红——此时只信宿主 Protel2 分区与原生渲染，不改图纸迁就 audit-page；不在线拆段修补宿主回读记录
- **绕不过的部分**：audit-page 对任意内部 T/带 JUNCTION 页面直接给出正确逐脚分区的能力

### GAP-20（⑥真缺操作，环节 8）：画布级通用 isolate_part / attach_part（语义拆岛/接岛与跨岛重归属）执行 op 缺失

- **G02 与本批源码/CLI 证据**：G02 tool_matrix.json d4_islandedit_semantic 与 c-4（islandedit.py isolate_part/attach_part；cli.py:40322-40330 无分支；assets:148,177,272）；总纲 draw-development-process.md:95；本批核对 changeplan.py:948-951 MOVE_BLOCK_KIND 闭键与 cli.py:32806 patch-pin 限定（g02_recheck_receipts.json）
- **排除 Agent 侧 ①–⑤（逐条）**：
  - ①需求：调用场景假设 Agent 已明确作出拆/接决定（目标岛、目标宿主、保持的电气网表均已确定），不是语义决定缺失（①排除）
  - ②知识：器件电气关系已由 CircuitSpec 明确，非极性/脚功能知识不足（②排除）
  - ③用法：即便按 changeplan.py:948-951 合法字段与 moveblock 契约传参，也没有表达「器件跨岛归属变更 + 跨岛铜改标签」的字段；isolate_part 返回值类型本身不含 ChangePlan（G02 已核签名），非调用参数姿势错（③排除）
  - ④反馈：islandedit 返回数据结构结果而非画布回执，接口文档 assets:148 明写无画布写入，非误读回执（④排除）
  - ⑤流程：C2 修图按主链先查 moveblock/attachmentOps 能力表，发现合同不覆盖后才登记缺口，符合 §6 顺序（⑤排除）
- **最小复现输入与回执**：最小复现设想（离线模块调用，本批未改数据文件）：调用 engines.islandedit.isolate_part(presentation, part=..., ...) 检查返回对象仅为结构变换后的 spec/校验结果，不包含可供 edit apply 执行的 ChangePlan（ChangePlan.from_jsonable 对 change.kind='isolate-part'/'attach-part' 必在 changeplan.py:1626-1633 同处抛 ChangePlanError，与 V2 place-component 同一闭集闸）。
- **建议的最窄通用操作接口（非电路专用算法）**：在现有 edit plan --move / moveblock 中扩展一个窄通用 kind（如 reassign-part 或扩展 MOVE_BLOCK 的可选 targetGroup/targetCore + crossIslandMode 字段）：调用方显式给 part、目标宿主/岛、保持不变的期望网表和 wirePaths/attachmentOps 去向；planner 内部复用 check_target_free / plan_wires / plan_attachments 与 moveblock 的 after 派生网表核对（readability.derive_netlist + netlist identity），只允许表达单件/明确小集合的归属变更与相应边界线/标签调整，不搜索拆岛方案。
- **能否在首轮双绘绕过**：能（有条件）；**能否在 G06–G11 绕过**：部分能。具体通道：首轮双绘是 C1 初稿生成：Agent 在 01 冻结与 02 落图前一次性把分岛与归属定对，跨岛信号直接用标签、电源地用旗，根本不需要先画错再语义拆岛；C2 小修若只是挪动位置，走现有 moveblock v1/v2 覆盖的窄形状（单未镜像件平移/旋转、直 stub 附件 keep/move-with-group）即可
- **绕过边界与代价**：一旦初稿后需要做复杂跨岛铜改标签/多附件拆接，且形状落在 moveblock 具名拒集合（弯 stub 随动、任意 T、无 wire 直接脚附件等）内，则绕不过受守卫缺口，只能如实报 blocked/部分受阻交回，不得用 set_document_source 或手搓脚本硬改画布冒充受守卫完成
- **绕不过的部分**：C2 复杂跨岛语义拆接的通用受守卫执行能力（首轮 C1 双绘不受此阻塞）

## 4. G02 关键结论独立复核（要求 ≥5 条，本批实测复核 10 组）

复核原则：不拿 G02 自报当真理，每条都回到源码行号、CLI `--help` 或最小离线探针重跑；全部探针在任务 worktree（`HEAD=cfd112e9`）下以 `BOARDWISE_NO_AUTO_DAEMON=1` 运行，未连 bridge、未碰 GUI、未跑 `lceda-pro.exe`。原始 argv、exit code、stdout/stderr 片段、源码行摘录与内存对象输出全部保存在同目录 `g02_recheck_receipts.json`。

| 编号 | 复核的 G02 结论与出处 | 本批复核手段 | 实测/源码结果 | 判定 |
| --- | --- | --- | --- | --- |
| **V1** | G02 Top8#1 / d1_eprj3gen_create_capability（eprj3gen 不是生成器，公开函数 8 个，render_esch2_text 对 records 抛 TypeError） | boardwise draw eprj3 --help + inspect 模块函数 __module__ 过滤 + 调 render_esch2_text({'records':[1]}) | 结论属实（精确化口径）：draw eprj3 --help exit 0 仅 audit-page/grid-audit/snap-grid/sync-flags 4 子命令；本模块自定义非下划线公开函数恰 8 个（不滤来源的 inspect 会列出 17 个因含 import 重导出的 dataclass/field/page_box_from_sheet_attrs 等）；render_esch2_text 实测抛 TypeError。 | **属实（口径精确化）** |
| **V2** | G02 d3_edit_changeplan_kinds / c-3（SUPPORTED_KINDS 六值、无通用 place/add-wire、闭键白名单） | 读 changeplan.py:142-149,940-957 与 cli.py:32793-32807，并用合法顶层 schema 调 ChangePlan.from_jsonable 测 place-component/add-wire | 结论属实：SUPPORTED_KINDS=['component-value','add-component','patch-pin','insert-subcircuit','move-block','draw-module']；place-component 与 add-wire 均抛 ChangePlanError at changeplan.py:1633；edit plan --help exit 0。 | **属实** |
| **V3** | G02 Top8#2 / d2_draw_compile（compile ok=true 但 delivery.ok=false/unverified/visualReview=required；--json 父目录须预建否则 exit 5） | 离线跑 draw compile（rc_replay ascii.circuit+t0.presentation+profiles，--out 与 --json 指向 .tmp_draw-gen-s1-g03）及缺父目录负例 | 完全属实：正向 exit 0、ok=true、route=automatic、candidates=1（wall 2.302s），同时 delivery.ok=false、status=unverified、visualReview=required、scope=single-module、P44 全 unverified；未建父目录负例 exit 5 且 stderr 明示 draw compile does not create output directories。 | **完全属实** |
| **V4** | G02 d4_draw_lint（draw lint 不带 netlist/render/bodies 时 exit 0 但 4 谓词 skipped） | 离线跑 draw lint --snapshot tests/fixtures/ch340_p1_geometry.json --json <tmp> | 完全属实：exit 0，skipped 恰 4 项 ['L12-two-pin-same-net','L12-ground-supply-pin-short','L12-ground-flag-absent-from-netlist','L11-part-overlap']。 | **完全属实** |
| **V5** | G02 d4_audit_page / separateToolBugCandidates7（audit-page 内部 T 漏并、负 y 报 outside-sheet） | 内存构造最小同 lineGroup 内部 T vs 共享端点对照（含追加 JUNCTION 变体）+ 对自带图幅真实负 y 参考页与 eprj3_synth 跑 audit_esch2_page | 结论属实且根因比 G02 描述更明确：内部 T 即使带 JUNCTION 仍拆成 NET1/NET3 报 net-member-mismatch，共享端点对照合并同网；负 y 根因是 eprj3gen 把点/框转回 record 负 y 却与 pageframe 的 canvas (0,0,W,H) sheet_box/title_box 直接比——在真实负 y 参考页（Width=1170/Height=825 declared）上无覆盖复现 outside-sheet=93、text-outside-sheet=44 假红，且 title-block-intrusion 为 0（标题栏禁地失明）。 | **属实且根因更深（新发现标题栏失明）** |
| **V6** | G02 Top8#5 / d4_move_propose_moveblock（move-propose 需 --evidence 或 --layout，白纸不能起图；离线 --layout 计划可读不可执行） | draw move-propose --help（exit 0）+ 源码核 cli.py:40235 与总纲 :82 | 结论属实：help 确认围绕既有组 delta/locks/layout；cli.py:40235 存在 'boardwise edit apply: this plan carries offline-layout facts' 拒绝锚；总纲 :82 明写 move 不能无底稿起图。补充关键风险：compile 拒图返回 agent-adjusted 时，空白页无法用 agent-adjusted 兜底。 | **属实（补充白纸死锁风险）** |
| **V7** | G02 d3_official_lceda_cli_and_invoke_division / d5_export_render_vs_getExportDocumentFile（boardwise lceda 封闭只读 5 命令，原生 render/netlist 已历史验） | boardwise lceda --help + 源码核 lceda_cli.py:1-14,219-270,580-611,690-700 | 5 子命令只读属实，但 G02 漏写两个重要使用前提（本批补充）：①netlist/render 读当前焦点页（getCurrentSchematicPageInfo/getPngFile()），前后核 focus 不变，对非期望 pageUuid 报 TARGET_MISMATCH，且模块声明绝不切页/聚焦窗口；②subprocess_runner 明写继承 env untouched，在 ELECTRON_RUN_AS_NODE=1 的 DSH shell 直接调 boardwise lceda 会把污染变量传给 lceda-pro.exe invoke。 | **只读属实，但漏记 env 继承与焦点前提** |
| **V8** | G02 d2_preflight_plan_apply / d3_lcedaapply（draw preflight/plan/apply 受守卫链；LcedaApplier 无公开 CLI 只吃 draw-module 拒属性移动） | draw preflight --help 与 draw apply --help（均 exit 0）+ 源码核 lcedaapply.py:88-105,2025-2045,2090-2115 | 主体属实，发现一处小遗漏：draw apply --help 确认 --page-box 只是额外一致性声明不能替代读真实页、ERROR 阻 save、--render 须 export.render；lcedaapply.py:98-105 WRITE_ACTIONS 实际还包含 sch.doc.new（ACTION_DOC_NEW，:88,:99），G02 正文只列了 4 个 place 动作漏提 doc.new；只收 draw-module（:2026）、拒 attribute_moves（:2035）与 valueKey/valueVisible=False（:2042-2045）均属实；空 baseline 在 :2095-2096 直接 return（不检查）而非「拒绝非空」，非空走 :2113-2141 投影比对，故 G02 把「空 baseline 跳过」列 ⑦ 候选不准确，应归 ③文档与代码口径不同步。 | **主体属实（漏 doc.new；空 baseline 非 ⑦）** |
| **V9** | G02 Top8#6 / d3_bridge_atomic_write_actions（bridge 有原子放置目录；原子拼装无整组 after-proof 与回滚；docs/draw.md:67 禁拼新多页工程） | boardwise bridge call --help（exit 0）+ 读 docs/bridge.md:457-466 风险档与回读合同 + 读 connector/src/actions.ts:7093-7121,7195 附近实现 | 目录与无跨件自动回滚结论属实；本次补充精确化风险档与回读细节：sch.doc.new risk=create（须 confirm 规则），而 sch.place_component/place_wire/place_power/place_netlabel 在 docs/bridge.md:458-464 标 risk=write（非 create 档）；单动作本身并非裸写——place_wire 校验 landed/readback.merged 与 net 一致（不一致 CONNECTOR_ERROR+readbackMismatch）、place_power 返回 landed/readback.verified、place_netlabel 返回 landedAnyway 三态（null 禁盲重试）、place_component 超时报 TIMEOUT 附 landedAnyway/near；connector 源码确认 deviceUuid+libraryUuid→lcsc→keyword 解析阶梯并回报 resolvedBy。 | **属实（风险档与单动作回读精确化）** |
| **V10** | G02 d2_symbolprofile_offline_sources（G02 称无真机时离线只有 fixture profiles 与 v4-facts --out-profiles 可用，隐含陌生符号离线拿不到 profile） | 读 symbolprofile.py:1-35,305-326,886-935,1094-1120 与 parsers/elibz.py:141-162，并用构造的 SymbolDetail 调 from_parsed_symbol | 部分修正 G02：离线不仅可以读现成 profile JSON，还已有公开函数 from_parsed_symbol / unit_profiles_from_parsed_symbol 和 .elibz 解析产物方法 symbol_profile() 能从解析符号生成脚尖 tip/body/方向/长度/角色（本次 V10 实测生成 tip=[0,0] direction=left length=10 的 pin）；但 texts=[]（:305-312 明确不产文字框）且 rot90/270 宿主重锚文字（:318-322），所以「文字锚未校准替身禁落真机」仍成立，只是离线生成 compile 用脚尖/body 初稿 profile 已有正规库函数而非只能借测试 fixture。 | **部分修正 G02（漏列离线 profile 函数）** |

### 4.1 本批对 G02 的五条实质修正／补充（独立分析价值点）

1. **漏列离线 SymbolProfile 推导函数（修正 `d2_symbolprofile_offline_sources`）**：G02 把离线 profile 来源只写成仓库 fixture JSON 与 `v4-facts --out-profiles`。源码 `src/boardwise/core/symbolprofile.py:886`（`from_parsed_symbol`）、`:1094`（`unit_profiles_from_parsed_symbol`）与 `src/boardwise/parsers/elibz.py:141`（`.elibz` 解析产物的 `symbol_profile()` 方法）就是现成的离线 profile 构造函数，且 `engines/pageimport.py:320-324` 已在用。本批 V10 实测能离线得到脚尖 `tip`、方向 `direction`（含来源标注 `pin-record`）、长度 `length`。但 `symbolprofile.py:305-312` 明确 `texts` 为空（parser 不暴露 ATTR 几何），`:318-322` 明确 rot90/270 宿主会重锚文字行——所以**离线可出脚尖/body 初稿 profile 做草稿，落真机前的文字锚/姿态实测仍省不掉**。
2. **`boardwise lceda` 同样受 `ELECTRON_RUN_AS_NODE=1` 环境污染风险，且只读焦点页绝不切页（补充 `d3_official_lceda_cli_and_invoke_division`）**：G02 只写了直接调 `lceda-pro.exe format validate` 时的环境变量问题。本批源码核实 `src/boardwise/lceda_cli.py:585` 注释明写 `the environment is inherited untouched`，`:603-611` `subprocess.Popen` 不传 `env`——即 `boardwise lceda netlist/render/drc` 会把 DSH 父进程里的 `ELECTRON_RUN_AS_NODE=1` 原样传给 `lceda-pro.exe invoke`。本批实测当前 shell 环境确实有该变量（`ELECTRON_RUN_AS_NODE_present=true`）。[推断] 因此若不先在父 shell 清掉 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE` 就调 `boardwise lceda`，可能同样落入纯 Node 模式挂起并被 adapter tree-kill（本阶段禁跑 `lceda-pro.exe`，未实跑）。同时 `lceda_cli.py:219-270` 显示 `render` 直接调无参 `getPngFile()`、读 `getCurrentSchematicPageInfo()` 且前后核对焦点不变，`:690-700` 对非期望 `pageUuid` 返回 `TARGET_MISMATCH`，docstring `:13` 声明绝不切页/聚焦窗口——**多页工程用 `lceda netlist/render` 前必须先由其他受授权动作激活目标页并等 1.2s**。
3. **`LcedaApplier` 的 `WRITE_ACTIONS` 含 `sch.doc.new`，且「空 baseline 跳过 census」不是 ⑦（修正 `d3_lcedaapply` 与 G02 ⑦ 候选清单）**：`lcedaapply.py:88,98-105` 显示 `WRITE_ACTIONS` 实际有 6 个动作（`sch.doc.new`、`sch.place_component`、`sch.place_wire`、`sch.place_power`、`sch.place_netlabel`、`sch.doc.save`），G02 正文漏写了 `sch.doc.new`（尽管它的内部执行模板 `_BODY_DOC_NEW` 在 `:1108` 存在）。另外 `lcedaapply.py:2095-2096` 空 baseline 直接 `return`、`:2105-2111` 声明了 baseline 却无 digest 时抛 `UNVERIFIED_BASELINE` 拒写、`:2113-2141` 支持非空 baseline 投影比对——这是「空 baseline 即不声明不检查」的显式设计，代码行为自洽；错的是 `draw-agent-assets.md:187` 与总纲 `:94` 还写「只接受空 baseline」滞后于代码。因此把该项从 ⑦ 改判为 **③用法/文档不同步**（本批未给 LcedaApplier 任何运行机会，仅源码核实）。
4. **`audit-page` 负 y 根因精确定位到「record 系 vs canvas 系混用」，并证明标题栏禁地随之失明（深化 `d4_audit_page`）**：`eprj3gen.py:11-15` 声明模块公开坐标为 record 坐标，`_raw_point`（`:138-140`）对 parser canvas y 取负、`ay = -float(inst.y)`（`:1532`、`:1952`）转回 record y（真实 `.esch2` 存负 y，如 `-500`、`-735`）；但 `sheet_box`（`:1873`）与 `title_box`（`:1909`）调用的 `pageframe.page_box_from_sheet_attrs`（`pageframe.py:401-413`）与 `title_block_from_sheet_attrs`（`:424-430`）明确返回 **canvas 系** `(0,0,W,H)` y-up 框。两者在 `:1934-1962` 直接比较：本批对自带图幅（`Width=1170, Height=825` declared）的真实负 y 参考页 `evidence/068d1c/fixed/flyback/base/reference/sch/Schematic1/P1.esch2` 不传 `sheet_attrs` 直接跑 `audit_esch2_page`，得到 `outside-sheet=93`、`text-outside-sheet=44`，而 `title-block-intrusion` 为 0（框在 canvas y `10..190`、真实器件在 record y `-735` 等负值，永不相交）！而 `tests/test_eprj3gen.py:61-66` 合成测试直接写正 `y` 进记录，掩盖了真实负 y 格式。映射公式应为 canvas 框 `(x0,y0,x1,y1)` → record 框 `(x0,-y1,x1,-y0)`（即 `(0,0,1170,825)` → `(0,-825,1170,0)`）。（注：上述 `evidence/` 文件只在本批分析阶段由分析者只读用于验证 `audit-page` 坐标 bug，正式 A 侧绘图子代理严禁把参考工程当答案读取，见 `STAGE2_PLAN.md` 隔离边界。）
5. **计数口径与 bridge risk 档精确化（修正 `d1_eprj3gen` 与 `d3_bridge_atomic_write_actions` 细节）**：①对 `eprj3gen` 直接 `inspect.getmembers(..., isfunction)` 不过滤会得 17 个非下划线函数（含 import 进来的 `dataclass`、`field`、`page_box_from_sheet_attrs` 等），「8 个」的准确口径是 `v.__module__ == 'boardwise.engines.eprj3gen'` 且非下划线（本批实测恰 8 个，名单见 V1 回执），结论不变。②`docs/bridge.md:457-464` 中 `sch.doc.new` 是 `risk=create`，而 `sch.place_component`、`sch.place_wire`、`sch.place_power`、`sch.place_netlabel` 标的是 **`risk=write`**（不要笼统以为放件都要 `confirm:true`；写白名单与守卫仍生效）；且这些原子动作各自带写后回读（`place_wire` 验 `net`/`landed`，`place_power` 验 `verified`，`place_netlabel` 三态 `landedAnyway`），connector 源码 `connector/src/actions.ts:7102-7121` 确认 `deviceUuid+libraryUuid → lcsc → keyword` 解析阶梯并回报 `resolvedBy`。真正缺的是**跨原语整组事务 after-proof 与自动回滚**，不是单动作裸奔。

## 5. 反向抽查与防过拟合自检

### 5.1 ⑥ 项反向抽查（随机抽 2 项 ⑥，另附 2 项改判示范）

- **抽查 ⑥-1：`GAP-10`（活页通用 `place-component`/`add-wire` 受守卫 op 缺失）**
  - 反查 G02 已列现有受守卫工具：`draw plan` → `draw apply` 处理的 `draw-module` 本身就在 `SUPPORTED_KINDS` 六值内（本批 V2 源码核实），确实能受守卫地放新器件、回读 pins 后画新线——所以「boardwise 完全不能把新器件和新导线放上画布」是不成立的。
  - 但它只能消费编译器产出的 `draw-module` 计划，不能表达「Agent 指定坐标 `(x,y)` 放一个 `place-component`」。若把 `GAP-10` 写成「任何新增器件/导线都做不到」，就过宽了，必须改窄。
  - **裁决**：维持 ⑥，但标题与范围严格收窄为「**不经编译 `draw-module`、由 Agent 指定坐标与折点的通用受守卫 `place-component`/`add-wire` op**」；并在绕过栏明确写出「编译能过时由 `draw plan/apply` 完成」与「局部补缺可由 bridge 原子 place（无跨件自动回滚）完成」，既不过判也不漏掉首轮主路。
- **抽查 ⑥-2：`GAP-12`（离线 `.esch2` 构件/导线/标签生成写回器缺失）**
  - 反查 G02 已列工具能否产 `.esch2`：`draw compile --out` 与 `svgpreview` 产物是 LayoutPlan JSON 与 SVG 诊断图（`draw-agent-assets.md:185,206`）；`render_schematic_svg` 方向相反，是把已有 `.esch2` 渲成 SVG 且明确只读不重布线（`docs/draw.md:44`）；`LcedaApplier.build_source` 生成的是在线 invoke JS 片段，不是离线 `.esch2` 文件；`ensure_flag_library_blocks` 只补前缀库 `SYMBOL`/`DEVICE` 块，不生成页内实例 `COMPONENT`/`WIRE`。
  - **裁决**：维持 ⑥ 不变，现有受守卫工具确实无法完成离线 `.esch2` 实例记录构造；同时标明它只阻塞纯离线 a 路线，首轮双绘走活页 b 即可绕开。
- **额外改判示范（体现先排 ①–⑤ 再定 ⑥/⑦）**：
  - G02 ⑦ 候选「`lcedaapply` 空 baseline 跳过页 census」→ 改判 **③用法/文档滞后**（源码 `:2095-2111` 设计自洽，是文档写「只接受空 baseline」过时）。
  - G02 `b` 卡点「陌生器件离线无合法 SymbolProfile 来源」→ 修正为 **③用法认知不全 + 落真机前校准硬前提**（离线 `from_parsed_symbol` 能出脚尖初稿 profile，仅 `texts` 未校准替身禁落真机）。

### 5.2 防过拟合自检

- **无特定型号/题型专用算法建议**：本矩阵 4 项 ⑥ 的最窄接口全部是「通用器件/导线放置 op」「显式图元→原生记录序列化」「空白工程骨架初始化」「单件归属变更执行」；2 项 ⑦ 只修现有 `audit-page` 内部坐标映射与线段内部接触并查。没有任何针对 LDO/MCU/光耦/反激特定型号、特定脚名或特定拓扑的算法，也没有任何扩 `drawcompiler`/`jointcompile`/`placement`/`router`/`islandlayout`/`pagecompiler` 的建议（0% 编译器扩充）。
- **不把背提示词模板当泛化**：G04 模板只包含通用字段结构（意图三分表、来源与 datasheet 出处、分岛三句话、回执判读字段、三关与重载检查单），**不内嵌任何具体电路的器件清单、网名答案、坐标或固定布局表**（守总纲 §3.6:139）。
- **区分已实测事实与推断**：本报告中凡写「本次实测/本批 V*」均有 `g02_recheck_receipts.json` 对应回执；涉及真机行为或子代理未来失败频率而本阶段未实跑的推断均已显式标 `[推断]`。

## 6. 今日不改 `src/` 的 A 侧单责任子代理作业路径（三路径详比与选定 b 的操作链）

### 6.1 三条候选路径对比

| 维度 | 路径 a：`.eprj3` + `eprj3gen` 离线构造 + 官方 validate | 路径 b（**今日主选**）：受控 `draw preflight → compile → plan → apply` 辅助草稿 + `agent-adjusted` 看图修 | 路径 c：bridge 活页直接创建器件/导线（只源码分析，本阶段未实跑） |
| --- | --- | --- | --- |
| 完整链路 | （手册设想）官方 CLI 建 `.eprj3` → 离线写 `.esch2` → `format validate` → 宿主加载/重载 Protel2 + PNG | `SymbolProfile`（实测校准）+ `CircuitSpec` + `PresentationSpec` → `draw preflight` → `draw compile` → `draw plan` → `draw apply` → 看图 `move-propose`/`edit` 修 → 保存关工程重载 → Protel2 + `draw lint` + 原生 PNG | 在线宿主已有工程/原理图 →（可选 `sch.doc.new` 建页）→ `sch.place_component` → `sch.component_pins` 核脚尖 → `sch.place_wire` / `sch.place_power` / `sch.place_netlabel` / `sch.set_pin_no_connected` → `sch.doc.save` → 关工程磁盘重载 → Protel2/原生 PNG |
| 今天从零走通的关键断点 | ①官方 CLI 无 `project create`（`open` 抛 `database not exists`）；②无离线 `.esch2` 构件/线/标签受守卫生成器（`eprj3gen` 只后处理）；③手写 `<meta>／／<body>／` 撞 §0.3 序列化红线；④`audit-page` 对真实负 y 页坐标系混比与内部 T 漏并两处 ⑦；⑤`format validate` 传输/env/`CANVAS` 0W 门槛 | 依赖 `compile` 对输入三件套给出 `ok=True` 且 `draw plan/apply` 接该候选；只接编译 `draw-module`；多 group 拼装有限证据 | ①需要在线 bridge daemon+connector 与写白名单（默认仅 `test v4`）；②跨原语无整组 after-proof 与自动回滚（须调用方脚本自管批次快照/补偿 `delete_primitives`/超时先回读不盲重试）；③`docs/draw.md:67` 禁用它拼装新多页工程；④AGENTS §0.3 禁写成绕主链的手摆全图坐标生成器 |
| 受守卫强度 | 后处理与 `audit-page` 有局部守卫但当前几何段失真；手写记录部分无守卫 | **强**：preflight 图幅/页身份/位号池/写授权；plan 重读图幅与页；apply 前置守卫、`already_applied` 零写、逐件 pin `dx/dy` 核对（不符不画线）、netlist/canvas 双回验、ERROR 阻 save、保存与 `export.render` | **中（单动作强、整组弱）**：每个原子动作有页身份/写白名单/参数闭键与写后回读（如 `place_wire` 验 `net`/`landed`），但无跨件原子事务与统一 `ChangePlan` `route` 记账 |
| 适用场景 | ①已有合法容器与页面的离线旗名同步/5 网格吸附/库块补齐；②G08 在线骨架已建好或既有工程副本的多页离线后处理；③将来有构件生成器与修好 `audit-page` 后的离线整页路线 | **今天陌生题从零首稿首选**（单页或受控分步）：电路拓扑可整理为 `CircuitSpec`+`PresentationSpec`、能配到（或真机校准出）`SymbolProfile` 且 `compile` 接受的功能电路；也适合作首轮双绘 A 侧基线主链 | ①路径 b 落图后的局部补缺（补 NC 叉、个别漏旗/标签、`moveblock` 窄集外的少量直导线，在已授权单活页上）；②经岳专项授权的单活页对照实验 |
| 明确撞墙的题型／情形 | 一切「纯离线从零新建多页工程」的陌生题（容器与构件层双断）；负 y 页上靠 `audit-page` 判图框/标题栏/内部 T 必失真 | ①`draw compile` 拒图或返回 `recovery.route=agent-adjusted` 的陌生复杂多 core/多岛拓扑——此时**白纸不能用 `agent-adjusted` 兜底起图**（总纲 `:82`）；②跨岛必须连铜却错拆两岛的图（700AN 硬拒，须先按语义合岛）；③超出 `seriesBranches`（仅两件 private-middle）/未用 `mainPaths[].attachments` 表达的三脚取样关系、`attachments` 姿态锁写坐标等非法规格（`SKILL.md:101-109`）；④多 group 复杂整页拼装（仅有限合成证据）；⑤拿未校准/无文字锚/rot90 重锚 profile 硬落导致文字压叠（机器 `ok` 也不准交付） | ①新多页工程从零拼装（`docs/draw.md:67` 明禁）；②把它脚本化成「手摆全图线段坐标生成器」绕开 plan/apply 主链（AGENTS §0.3 禁）；③目标工程不在 daemon 写白名单或未获任务授权（daemon `BOARDWISE_WRITE_PROJECTS` 启动时只读一次）；④失败中途超时状态为 `landed:null`/`landedAnyway:null` 时盲目重发会叠器件/叠标签（`docs/bridge.md:579`、总纲 G10） |

### 6.2 选定路径 b 的可执行作业顺序（供 G04 吸收，一张图一个责任子代理）

1. **开工与边界确认（主代理给齐，子代理核对）**：确认任务书逐字点名目标工程（默认 V4 `test v4` 或岳另行点名的隔离测试工程）与页策略、模型/步数/时间预算；只读 `AGENTS.md §0`、两份 SKILL、`docs/draw-development-process.md`、`docs/draw-agent-assets.md`、`docs/draw.md` 对应小节、`docs/schematic-style-spec.md`。若任务书写「禁止 bridge/真机」，子代理只做离线 01 冻结与草稿候选并交「未真机落图/未验收」，不自行连 daemon。
2. **01 需求与意图冻结（同一责任子代理）**：写 `design-intent.json`（字段对齐总纲 §4.2 八项：`source` 路径与 SHA-256、`requirements[]` 与等价依据、`assumptions[]`/`needs_user_decision`、期望 `nets`/`explicit_nc`（附 datasheet 依据）/`unmentioned` 三分表、`power`/`ground` 显式名单与隔离域 `isolationDomains`、器件 `lcsc`/`deviceUuid`/`libraryUuid`/封装/脚号极性证据、`modules`/`core`/`owner` 与拆合岛三句话、主链读向与 `mainPaths`/`attachments`、跨岛信号标签白名单与禁标签网、标题栏禁地与图幅目标）。算文件 SHA-256 记入 `stages/01-planning/submission.json`，此后不得暗改期望表。
3. **器件与 `SymbolProfile` 准备（两阶段）**：先离线查本地可用符号/`.elibz` 或已有校准 profile 库；若有解析得到的 `SymbolDetail`，用公开 `boardwise.core.symbolprofile.from_parsed_symbol`（或 `.elibz` 的 `symbol_profile()`）得到脚尖/body 初稿 profile 并标 `offline-unverified-text` 供离线 compile 试算；正式落活页前必须按 `SKILL.md:359` 在授权活页用 `sch.component_pins`（及 `bboxIds`/原生 SVG）核对各使用姿态脚尖与 `Designator`/`Value` 文字锚（rot0/rot90 分别核，不外推），形成校准 `profiles.json`。严禁拿测试 fixture 里别的符号 profile 改个名字冒充当真 profile。
4. **写 `CircuitSpec` 与 `PresentationSpec` 草稿（电气与语义分离）**：`circuit.json` 只放电气事实（件、网、NC、连接），不塞颜色/坐标/视觉偏好；`presentation.json` 放 `modules`/`core`/`owner`/`role`、`islands`（`side` 等页级槽位）、`mainPaths`（取样附件用 `attachments` 的 `part`/`pin`/`side` 三键，不写 `offset`/`rotation`/`seriesBranches` 三脚中点关系）、显式 `power`/`ground` 旗策略字段（按 `docs/draw.md` 现行字段表，不编造字段）。检查：跨岛铜边一律先合岛（700AN），跨岛信号只走标签白名单。
5. **`draw preflight` 前门（只读）**：对授权活页目标页跑 `boardwise draw preflight`（参数按当前 `--help` 与 `docs/draw.md:55`：`--project`/`--page` 等），只接受 `ok=true`、`boardwise.draw-preflight/1` 且含有效 `pageUuid` 和实测 `pageBox` 的报告；`exit 4`（图幅不可读 `page-size-unreadable`、身份/授权/空白页歧义）立即停止排查，**禁止手填 `--page-box` 绕过，禁止默认 A4**。
6. **离线 `draw compile` 试候选**：先 `mkdir` 预建 `--out` 与 `--json` 的父目录（本批 V3 实测不预建 exit 5），跑 `boardwise draw compile --circuit <c.json> --presentation <p.json> --profiles <profiles.json> --preflight <pre.json> --out <dir> --json <dir>/result.json`。读数必须同时看 `ok` 与 `delivery`：本批实测即使 `ok=true` 也固定是 `delivery.ok=false, status=unverified, visualReview=required`（草稿属性），重点看候选几何与 `readability`/grammar/S-22 直出检查与 P44 诊断。若 `ok=false` 或 `recovery.route="agent-adjusted"`：只按拒因回第 2/4 步核对分岛/归属/契约写法（**不改电气事实、不拆功能岛凑过**）；两轮仍拒且非输入错误 → 停并如实报路径 b 首稿受阻（不要对空白页跑 `move-propose`）。
7. **受守卫落图 `draw plan` → `draw apply`**：经授权且任务 `allow_bridge=true`、走 `lock-run --name bridge-real` 串行锁后，`boardwise draw plan --circuit ... --presentation ... --profiles ... --preflight <pre.json> --page <pageUuid> ... --out <plan.json>`，再 `boardwise draw apply <plan.json> --page <pageUuid>`（或任务明确允许的 `--new-page`）带齐 `--render`/`--out`/`--json`（父目录先建）。`draw apply` 内部会做守卫、`already_applied` 判定、放件与 pin 回读 `dx/dy` 校验、连线、放旗、netlist/canvas 回验、review ERROR 阻 save、保存与原生文档渲染。任何 ERROR 停止落图或拒绝 save 都保留现场与回执，不用 `--force` 放 WARN 掩盖问题。
8. **看图精修（`agent-adjusted` 主链）**：先看第 7 步产出的原生 `export.render` PNG（不是离线 SVG），逐岛回答四问并对 S-01…S-22/P7：
   - 需要整块平移/单未镜像件 0/90/180/270 旋转+平移/简单直 stub 附件 `keep` 或 `move-with-group`：写语义工作单 → `boardwise draw move-propose`（`--evidence` v1 或合规 `--layout` v2，**live 执行用 v1 路径，离线 `--layout` 计划会被 `edit apply` 拒，cli.py:40235**）→ `boardwise edit plan --move --work-order <wo.json>` → 查 `moveblock` after-proof 与逐脚 netlist identity → 授权后 `boardwise edit preview` / `edit apply`。
   - 只是已有位号/值/网名 ATTR 压线或偏位：用 `PlanAttributeMove`（`sch.move_attribute`，version 2 才动 `valueVisible`）挪位置/对齐，**永不靠隐藏位号值（S-21）过关**。
   - 缺 NC 叉或个别窄补缺且 `moveblock` 明确不支持：在任务授权单活页内，可由同一责任子代理用 bridge 受守卫原子动作做**最小局部补缺**（`sch.set_pin_no_connected`、`sch.place_power` 等，每次先读身份、写后看回执 `landed`/`applied` 字段、`null` 先回读不重发，补完立即重跑逐脚 Protel2 对拍），台账记清桥接原子修改事实（不伪称 `route=agent-adjusted` ChangePlan 账）。
   - 同一拒因连续两轮无新证据：硬止损，写侦察结论（哪一行决定、三种最小改动设想、预测读数）交回，不续跑。
9. **持久化与三关交付（分三栏报告，缺一写未验收）**：执行 §1 环节 (9) 的持久化十步（保存→关工程→核磁盘→磁盘重开→核 `projectUuid`/页 uuid→激活+1.2s→重载后 Protel2 对 01 冻结表逐脚 100% 相等+UniqueId 重编号映射+1–2 项错网负控先红后绿→`draw lint` 配齐 sidecar 且 `skipped=[]`→`export.render` 原生 PNG）。03 换全新上下文审查者按 §5B 独立复算，首稿 `r00` 与失败件先封存，返工另存 `r01`。

### 6.3 路径 c 的源码支持细节补充（供主代理评估是否申请局部授权）

- **原语覆盖完整度**：新增页 `sch.doc.new`（`risk=create`）；放器件 `sch.place_component`（`lcsc` 或 `deviceUuid+libraryUuid` 或 `keyword`，加 `x/y/rotation/mirror/designator/pageUuid/timeoutMs`）；放线 `sch.place_wire`（`points/net/pageUuid`）；放旗 `sch.place_power`（`kind/net/x/y/rotation/mirror`）；放标签 `sch.place_netlabel`（`x/y/net/pageUuid/timeoutMs`）；打 NC `sch.set_pin_no_connected`（`pageUuid/parentPrimitiveId/primitiveId/expectedPinNumber/noConnected`）；删图元 `sch.delete_primitives`（`pageUuid/primitiveIds` 覆盖 component/wire/text/pin，**ATTR 不能按 id 删**）；改位姿 `sch.modify_primitive`（只写位姿，宿主不拖旧线，wire 无 pose 被拒）；挪字 `sch.move_attribute`；改值 `sch.set_component_attribute`；保存 `sch.doc.save`。（依据：`docs/bridge.md:457-485` 与 G02 `d3_bridge_atomic_write_actions`，本次 V9 核对。）
- **绝对禁碰**：`sys.set_document_source`（`risk=dangerous` RECON ONLY 侦察工具，`docs/bridge.md:438,398`；总纲 §2.2.3 与参考 `eda.md` 均禁用它灌源码画图，会丢线/合并记录）与未经封装的任意 JS `invoke` 写画布（`boardwise lceda` 刻意不暴露，`lceda_cli.py:1-14`）。
- **若主代理/岳批准在单活页用路径 c 做受控补缺，调用方必须自己补齐的最小纪律**：①写前 `doc.list`+`sys.identity` 核工程名/`projectUuid`/`pageUuid`（live 身份）+ 页 census 快照；②分批放件后立即 `sch.component_pins` 核脚尖坐标再画线；③每次 `place_netlabel`/`place_component` 超时或 `landedAnyway:null` 先回读实际图元不重发；④失败只清理本批新建且已记录 `primitiveId` 的图元（`sch.delete_primitives`），绝不按位号猜删既有件；⑤全部落完先 `sch.doc.save` 再关工程磁盘重载做 Protel2 逐脚终验，任何一脚不符整张不交付。

## 7. Top 3 必须补的通用工具操作 vs Top 3 纯流程可解问题

### 7.1 Top 3 通用工具操作缺口（全部须走 §2.3 三步单批报批，本阶段零 `src/` 改动）

| 排名 | 最窄通用工具操作 | 对应缺口 | 为什么值得补／与首轮双绘的先后关系 |
| --- | --- | --- | --- |
| **T1（最高）** | **活页通用 `place-component`（LCSC/deviceUuid+坐标/姿态/位号）与 `add-wire`／`add-flag`／`add-netlabel`／`set-nc` 受守卫 `ChangePlan` op**：在现有 `edit`/`ChangePlan` 内扩展 kind，planner 复用 live 位号池与空闲检查，apply 复用 `draw apply` 已有的「放件→`component_pins` 对 `dx/dy`→画线→放旗/标签→netlist/canvas 双回验」骨架，补整批 before 快照与失败补偿清理 | GAP-10（⑥） | 这是**唯一在首轮双绘主路上都可能直接卡死「能画」的受守卫缺口**：一旦陌生题 `draw compile` 拒图，`agent-adjusted` 白纸起不了图，`edit` 又没有通用放件连线 op。建议首轮双绘先用真实失败做最小复现（证明不是 PresentationSpec 写错），再单批报批 T1；**严禁为让它能画去扩编译器布局布线算法** |
| **T2** | **离线 `.esch2` 显式图元记录构造/写回器**（`eprj3gen` 增加纯函数 + `draw eprj3` 薄 CLI：吃调用方显式给定的 `parts/wires/flags/labels/nc` 与库块引用，经现有 `parsers.epru_stream`/`_emit` 序列化为合规 `COMPONENT`/`WIRE`/`LINE`/`ATTR`，做闭键/5 网格/`parentId`/库引用守卫，**零自动摆位、零自动布线**） | GAP-12（⑥）（配套 GAP-09 骨架初始化） | 让 §0-pre 官方 `.eprj3` 离线工程路线不再逼迫子代理手写 `<meta>／／<body>／` 记录流。首轮主走路径 b 时它不阻塞双绘，故排在 T1 之后；若后续 G09 多页 `.eprj3` 路线成为主力则需提前。配套空白容器骨架初始化（GAP-09）最省做法不是离线自搓清单，而是把在线官方 `dmt_Project.createProject` 包成窄 `init` 命令 |
| **并列修既有尺（非新 op，但极重要）** | **修复现有 `audit_esch2_page` 两处 ⑦**：①内部把 `sheet_box`/`title_box` 从 canvas 系统一换算到 record 系（`(x0,y0,x1,y1)`→`(x0,-y1,x1,-y0)`）再与几何比；②连通并查支持线段内部接触点合并（或接触点切分）并按立创语义处理 `JUNCTION`，复用 `readability._segment_links` 口径 | GAP-15、GAP-16（⑦） | 严格说这是修 bug 不是「缺操作」，但只要在首轮或 G11 拿 `audit-page` 当 Gate 1 自审闸，它在真实负 y 页上就同时产生海量假 `outside-sheet` 与标题栏漏检、对内部 T 假 `net-member-mismatch`——**不修的替代方案就是 Gate 1 弃用它的几何段并明确绕过（本报告 §3 GAP-15/16 已给绕行法）**，所以修尺单批优先级很高，但不得与画图批混做 |

### 7.2 Top 3 纯流程可解问题（零 `src/` 改动，G04/G05/G06 立即吸收）

| 排名 | 纯流程/SOP/模板解法 | 一次解决的 GAP | 落点 |
| --- | --- | --- | --- |
| **P1** | **01 冻结与器件/电气证据模板包**：`design-intent.json` 通用模板（来源 SHA-256、需求条目覆盖与 `needs_user_decision`/`assumptions` 分栏、`nets`/`explicit_nc`/`unmentioned` 三分表、`power`/`ground` 显式名单与隔离域禁共地清单、每件 `deviceUuid`/LCSC/封装/极性 datasheet 出处、分岛三句话与跨岛铜判定、跨岛标签白名单与标题栏禁地）+ 01 哈希冻结与一图一责任子代理贯穿合同 | GAP-01、02、03、04、06（连带缓解 GAP-07） | G04 模板 + G06 需求电气流程 |
| **P2** | **路径 b 作业与回执判读/调用环境手册**：①更正手册「官方 CLI project create」为真实 `createProject` 在线流程或 `sch.doc.new`；②profile 离线初值（`from_parsed_symbol`）→真机文字锚/姿态校准两阶段；③预建 `--out`/`--json` 目录、`compile` 看 `delivery` 而非只看 `ok`、`audit-page` 必传 `--expected-nets` 并核 `expectedNetlistChecked`、`sync-flags` 核 `summary.checked`、`draw lint` 核 `skipped=[]`；④父进程先清 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE` 再调官方 CLI/`boardwise lceda`，`format validate --json` 文件重定向并核 `CANVAS`（`0E/0W`）；⑤旗 `Name` 绝对坐标公式、5 网格、`parentId` 电气归属、S-22 直出速查表 | GAP-05、08、11、13、14 | G04 SOP（另建议 Integrator 合入时同步修正 `docs/draw.md:67,73` 与总纲 `:84` 的 CLI 建工程失真表述） |
| **P3** | **原生 PNG 盲读—分诊返工—持久化与独立评审闭环**：03/C/D 全新上下文只审不画（先拿中立题面/冻结表/原生 PNG 盲写判读并记 SHA 再开 02 报告）；返工退回同一责任子代理另存 `rNN`（首稿与失败先 SHA 封存不覆盖），拒因按「意图→用法→局部窄接口」路由且两轮无新证据硬止损；持久化十步（关工程磁盘重载、UniqueId+位姿重编号映射、错网负控先红后绿、原生 `export.render` PNG） | GAP-17、18、19、21 | G04 SOP + G05 评测规程与台账字段 |

## 8. 本批实际执行命令与验证读数汇总

| 检查 | 命令／方式（工作目录 `E:/boardwise/.tmp_wt/draw-gen-s1-g03`，除注明外均带 `BOARDWISE_NO_AUTO_DAEMON=1`） | 实测读数原文／结果 | 证据位置 |
| --- | --- | --- | --- |
| 认领 | `E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py claim --task-id draw-gen-s1-g03 --branch task/draw-gen-s1-g03 --worktree E:/boardwise/.tmp_wt/draw-gen-s1-g03 --base cfd112e920d2ba9ddf78058951fe9c57463c98ac --allowed docs/verification/draw-gen-s1/G03 --owner draw-gen-s1-g03 --allow-levels L0,L1` | 认领成功；`swarm_task.py list` 含 `draw-gen-s1-g03`；worktree 分支 `task/draw-gen-s1-g03`、HEAD `cfd112e920d2ba9ddf78058951fe9c57463c98ac` | 账本 `.boardwise_swarm/` 与本批 git log |
| G02 复核 CLI `--help` 10 项（`draw eprj3`、`edit plan`、`draw move-propose`、`lceda`、`draw preflight`、`draw apply`、`bridge call` 等） | `python -m boardwise.cli <子命令> --help`（子进程 env `BOARDWISE_NO_AUTO_DAEMON=1`） | 全部 `exitCode=0`（V1/V2/V6/V7/V8/V9 回执内逐项记录） | `g02_recheck_receipts.json` `checks[]` |
| `draw compile` 离线正向与缺目录负例 | `draw compile --circuit tests/fixtures/rc_replay/inputs/ascii.circuit.json --presentation tests/fixtures/rc_replay/inputs/t0.presentation.json --profiles tests/fixtures/rc_replay/inputs/profiles.json --out <.tmp> --json <.tmp>/result.json`（`.tmp` 在主仓 gitignored `.tmp_draw-gen-s1-g03/`） | 正向 `exitCode=0, wallSec=2.302, ok=true, route=automatic, candidateCount=1, delivery={ok:false, status:unverified, visualReview:required, scope:single-module}`；未建父目录负例 `exitCode=5`，stderr `draw compile does not create output directories` | `g02_recheck_receipts.json` `V3` |
| `draw lint` 回放缺 sidecar | `draw lint --snapshot tests/fixtures/ch340_p1_geometry.json --json <.tmp>/lint_replay.json` | `exitCode=0`，`skipped` 恰 4 项（3 条 L12 + `L11-part-overlap`） | `g02_recheck_receipts.json` `V4` |
| `ChangePlan` 未知 kind 拒绝 | 内存调 `ChangePlan.from_jsonable`（`planVersion:1` 合法骨架，`change.kind='place-component'`／`'add-wire'`） | 两者均抛 `ChangePlanError at changeplan.py:1633: change.kind is 'place-component'; this build executes component-value, add-component, patch-pin, insert-subcircuit, move-block, draw-module only`（`add-wire` 同型） | `g02_recheck_receipts.json` `checks[1].kindRefusalTests` |
| `audit-page` 内部 T 与坐标系 | 内存构造同 `lineGroup` 内部 T vs 共享端点对照（含显式 `JUNCTION` 变体）；真实负 y 页只读调 `audit_esch2_page` | 内部 T：`derivedNets` 拆成 `NET1=['R1.1']` 与 `NET3=['R2.1']`（加 `JUNCTION` 仍拆）；共享端点对照：合并 `NET1=['R1.1','R2.1']`。真实参考页（`Width=1170,Height=825` declared，无 `sheet_attrs` 覆盖）：`outside-sheet=93`、`text-outside-sheet=44`、`title-block-intrusion` 0 检出 | `g02_recheck_receipts.json` `V5` 与 `followUpChecks` |
| `SymbolProfile` 离线推导 | 内存构造带 `uuid/offsets/pin_names/pin_rotations/pin_lengths/body` 的解析符号对象调 `from_parsed_symbol` | 成功返回 pin（`number='1'`, `tip=[0.0,0.0]`, `direction='left'`, `length=10.0`），`texts=[]` | `g02_recheck_receipts.json` `V10` |
| 仓库卫生 L0 测试 | `python tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/draw-gen-s1-g03 --mode quick --timeout-seconds 300 tests/test_repo_hygiene.py` | `4 passed in 0.23s`；`L0 quick passed 1.44s`；exitCode `0` | 工具输出 `.tmp_release_checks/v0.6.9-rc.3/quick-b89b986085/result.json`（worktree 本地 gitignored） |

### 未做项与剩余风险（如实披露）

- 本阶段严禁真机/bridge 写、联网与 `lceda-pro.exe`，因此 `draw preflight/plan/apply` 真机落图、`sch.place_*` 真机写后回读、`format validate` 在本机干净 env 下的重跑、保存后关闭磁盘重载 Protel2 均未实跑（对应证据等级标 `仅代码存在` 或引用历史证据路径）。
- 路径 b 对「完全陌生的自然语言电路」能否由当前 `draw compile` 给出 `ok=True` 草稿，是**最大的未实测未知数**（本批只离线重跑了 G02 用过的 `rc_replay` 夹具证明草稿边界，刻意没有拿 LDO/MCU/光耦/反激四题重跑冒充陌生泛化）。这正是 `STAGE2_PLAN.md` 建议立刻用 2–3 道自造开发题跑真实 A/B 基线双绘的原因。
- `GAP-14` 中关于 `boardwise lceda` 在 `ELECTRON_RUN_AS_NODE=1` 下会复现 `lceda-pro.exe` 纯 Node 挂起属于**源码支撑下的推断 `[推断]`**（依据 G02 对 `app.js` `JW` 谓词静态核实 + `lceda_cli.py` 继承 env 源码 + 本批 env 实测），因禁跑官方 exe 未实测验证；规避方法（父进程先清环境变量）无论该推断是否命中都零成本无副作用。
