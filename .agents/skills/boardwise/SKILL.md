---
name: boardwise
description: boardwise —— 立创 EDA Pro（EasyEDA Pro）的 AI harness：离线设计审查（review 规则引擎）、把审查发现画回编辑器画布（review-mark）、从一条 finding 生成并执行局部修改（edit plan/preview/apply）、经本机 bridge 读写活着的编辑器（doc.list / readback / geometry / export.render / export.fab）。当用户提到立创 EDA、EasyEDA、原理图审查、网表检查、.epro2 / .eprj2 导出、打板三件套（Gerber/BOM/坐标）、boardwise、bridge、connector，或要求"审查这块板""把问题画到图上""改掉这个器件的值""导出打板文件"时加载。
whenToUse: 用户提到立创 EDA / EasyEDA / 原理图审查 / 网表 / boardwise / bridge / connector / .epro2 / 打板 / Gerber / BOM / 画板 / 器件位号，或要求在编辑器里读当前工程、在画布上打标、改器件值、导出制造文件时
---

# boardwise（立创 EDA Pro 的 AI harness）

> **本文件是该项目通用 SOP 的唯一权威 skill**（绘制线专项裁决另见 `boardwise-draw` skill，见 §3）。用户级目录里若装有外部其它立创 AI skill，属于**另一个项目**（与本仓库无关）：
> 外部工具的 CLI、门禁与扩展版本体系均与本仓库不同，切勿混用。
> 本仓库一律只用 `boardwise` CLI；通用纪律有分歧时以本文件为准，绘制裁决以加载的 `boardwise-draw` skill 为准。
> **宿主支持口径（0.6.5 正式口径起）**：立创 EDA Pro **V3 宿主（3.2.x）停止支持**——不再安排适配、不再修缺陷、不再真机验收；本文件与 `docs/pits.md` 里涉及 3.2.x 的坑、实测读数与证据**一概只作历史**，**V4 是唯一宿主目标**。`.epro2` / `.eprj2` 是**容器格式、不是宿主版本**，legacy 离线读取、解析器、测试夹具与历史证据**全部保留**（V4 也仍能打开 `.eprj2`）。
> 事实来源：本仓库 `docs/`、`tasks/`、`outputs/`；真机校准锚「立创 EDA Pro **3.2.186**」属**历史校准**（V3 宿主时代，不再刷新，不是现行支持承诺），当前宿主目标是 V4。

## 1. 何时加载 · 先做什么

触发：立创 EDA / EasyEDA / 原理图审查 / 网表 / `.epro2` / `.eprj2` / 位号 / 打板 /
Gerber / BOM / boardwise / bridge / connector / 画布打标 / 改器件值。

第一条命令（无编辑器也能跑，确认这份安装能不能干活）：

```bash
boardwise doctor            # 10 项全绿（skip 不算红）= 装好了；退出 0 = 全绿，1 = 有红项
```

- **只做审查（离线）**：不需要编辑器、不需要 daemon。给一个 `.epro2` 就能跑 `review`。
  KiCad 工程也行（R3 起）：`.kicad_pro` / `.kicad_sch` / `.kicad_pcb` 直接喂
  `review` / `checkup --file`，L1 规则与 PCB 几何判决同引擎；能力边界与待验清单见
  `outputs/R3/capability-matrix.md`。
- **要读/写活着的编辑器**：需要 daemon + 编辑器里的
  connector 扩展（`.eext`）。缺一不可，报错分别是 `daemon not reachable` / `NO_CONNECTOR`。
  **daemon 不用你手动起（157）**：任何需要桥的命令发现它不在，就自己 detached 拉起、
  等端口就绪再继续，输出写 `~/.boardwise/log/daemon-<日期>.log`；拉起失败会把日志尾部
  打在报错上面（唯一挂载点是 `cli.py` 的 `_open_cli`）。想在前台盯着配对公告才用
  `boardwise bridge start`；自己管 daemon 的部署用 `BOARDWISE_NO_AUTO_DAEMON=1` 关掉自动拉起。
- 开发态（从源码 checkout 跑）用仓库自己的解释器：`<你的 checkout>/.venv/Scripts/python.exe -m boardwise.cli <命令>`
  （**按你的 checkout 位置**，别照抄别人机器上的盘符路径）；装了 exe / pip 装好的直接 `boardwise <命令>`。
- **把这份 SOP 交给别的 agent**（与 harness 无关，不依赖专属工具）：`boardwise install-skill`
  写进 Kimi Code / Claude Code 用户级目录（`--harness {kimi,claude,all}`，默认全装；异版先备份成
  `SKILL.md.bak-<年月日-时分秒>`，同日两次是两个备份、后者不覆盖；只留最近 3 份、更老进回收站）；
  **dsh 装在工作区**：在要被它打开的工作区根目录跑 `boardwise install-skill --harness dsh`，写
  `<工作区>/.agents/skills/boardwise/`（幂等、异版先备份、`references/` 同步；本仓库自带那份是
  `already current`；默认 `all` 不写工作区）；别的 harness 跑 `--agent`，粘给你的 AI 按约定装。

## 2. 三个进程与三条入口（官方 CLI 主通道）

```
立创 EDA Pro（宿主，唯一有 eda.* API 的进程）
  └── boardwise connector（.eext，唯一有"手"的代码，主动 dial 出去）
        ⇅ ws://127.0.0.1:61190/eda
boardwise daemon（Python，`boardwise bridge start` 前台运行／由 CLI 按需 detached 拉起，
        路由 + 审计 + 动作白名单）
        ⇅ 同一协议，role="cli"
boardwise CLI（`boardwise bridge call …`，短命进程）
```

- **官方 CLI 为主通道**，bridge 兼容回退。上图是 bridge：编辑器**主动外连**，daemon 是服务端；写仍须预览 → 授权 → 回读。
- 配对是**显式授权**（549 起，不再 TOFU）：扩展面板/`About…` 显示 8 位**公开**编号（`XXXX-XXXX`），本机敲 `boardwise bridge pair <CODE>` 才放行**一个** Connector 写记录；grant 只在 daemon 内存、5 分钟、一次性、重启失效，**token 永不显示**；有效旧配对任意 Origin 可重连，未授权的 `pro.lceda.cn`/`https://client`/无 Origin 都不行。
- 错码**不作废** grant（红队 2026-11-10 推翻"10 次作废"，次数只进服务端审计）；re-pair 换新编号、需再 `bridge pair`，普通 Reconnect 不需要；`revoke` 后不再自动信任。
- 审计日志 `~/.boardwise/audit/`：每个动作都有记录。工程出了怪事，先看当天的日志。
- **多窗口：用 `--project` 或 `--instance` 指哪打哪（023 起）。** 一个工程一个窗口、各连各的，
  daemon 全部登记；`bridge call --project <工程名或uuid>` 只落到那个窗口，`bridge status` 列出所有
  在线窗口（`windowKey` / 工程 / 页 / 路由次数）。不带 hint 且开了多个窗口时会明确报
  `WINDOW_UNSPECIFIED` 并列候选，指错工程报 `PROJECT_NOT_CONNECTED`，同名多窗口报
  `PROJECT_AMBIGUOUS`——**daemon 不猜**。写动作默认只放行 V4 `test v4`；
  018 的拒绝逻辑与 `CONNECTOR_ALREADY_ACTIVE` 拒绝码已退役（码留在词表里）。
  **编辑器刚重启时**每个窗口的 `context` 可能全是 null（API 还没起来），此时 `--project` 谁也匹配
  不上——用 `bridge call --instance <windowKey>` 按实例 id 直达（两个 hint 同时给时 instance 优先，
  未命中报 `INSTANCE_STALE`（**实例可能已失效**：重启/重连后 id 会变，不是「调用成功没数据」）
  并列在线窗口的 `key` / 工程 / 页，就是 `bridge status` 那一行）；`bridge update-connector --instance <windowKey>`
  可热更指定窗口（`--all` 更新全部在线窗口；多窗又不寻址则**拒绝并列窗口表**，见坑 22）；`--no-reload`：只写不激活，点一次扩展菜单生效（有未保存编辑时用它，见 docs/bridge.md §8）。
  **写≠激活**：宿主只在加载时评估扩展包一次，写完验收发现运行版本没变就走手动
  （卸载扩展→重导入 .eext→重启编辑器，165 实测+机理钉死）。

## 3. 审查闭环（朋友主用这条）

> **工作流编译在工具里，skill 只说什么时候调它。** 一条命令把数据取回、把主机 DRC 和自有规则跑完、
> 把要模型判断的东西（不熟器件、画布图、总结）摆成槽位；skill 不再描述流程步骤，
> 只描述"看到什么就跑哪条、槽位怎么填"。

> **深水区外置（124 减重）**：审查 SOP 在 `docs/review-sop.md`（checkup 报告逐段读法、
> 架构走查、断连兜底与单点命令），画法 SOP 在 `docs/draw.md`（落图全流程）。
> 这一节只留路由图——判断「现在该上哪条链」；操作细节到对应文档读。
> **两种读法的家不一样**：在仓库里，引用文档就在 `docs/` 下原样读；用 install-skill 装的，
> 同目录 `references/` 下读同名文件（install-skill 会把引用的 references 全拷到 SKILL.md 旁边，
> 缺了重跑 `boardwise install-skill`，别手抄路径硬找）。

- **审板子**：`boardwise checkup` 一条出报告（ERC/DRC + 自有规则 + 手册闸 + 分诊/器件/总结槽位），一键出 `board-report.md`（**整板报告**，末段答「整工程能不能投板」）。
  **首轮检查点先交付**：完成环境/身份确认与一次 checkup 后，先交付 `initial/partial` 首轮检查点（连接与版本、`report.conclusion`、ERROR/宿主 DRC、待确认项、产物位置，五字段模板见 `docs/review-sop.md` §3.0a），再按批深挖；**不许一上来自由探索**，每批结束先更新阶段报告再决定继续；每批最多 3 条 finding、约 15 分钟，约 30 分钟（自首轮检查点后累计）必交付。
  **收尾固定顺序**（537E，完整口径见 `docs/review-sop.md`）：结构化读取（`boardwise_review_read` 只读完整 JSON 文件，不解析 `runBoardwise` 截断 stdout）→
  分诊（`needs-manual` 仍 pending，不能用有益/有害/无害关掉无细节项）→ environment/evidence 覆盖补全（live 与 archive 分开，`partial` 只描述覆盖）→ 基础检查后做产品安规（默认开启，用户可关闭；依据由用户选，先说明范围与风险，变更及时告知；`boardwise review --safety-source DOC` 出候选，`boardwise review --safety-source DOC --safety-plan CHOICE` 缺项按 `questions` 只追问所选项缺少的产品实况，代填 `conditions`，不照抄标准限值；补齐出提案，用户确认后预览，带板（`FILE.epro2`）才测，`--json NEW_PATH` 可选；无原件仍用 `boardwise review --safety-plan PLAN` 预览，见 `docs/review-sop.md` §3.0c）→
  人工填 `review-summary.md` → `review finalize --out DIR` 校验交付并签 CLI 收据 → 顺序交付。**`finalize.ok`/退出 0 只是交付校验，板级结论只认 `report.conclusion`**；
  `partial`/needs-manual/open-items 披露一致即可交付，不许为过闸编证据。DSH：`boardwise_review_finalize` 成功后本 Session 才有 receipt，`present` 必须等它、不能并行；手写 `finalize.json` 没有 Session 特权；未重启就别声称当前 DSH 已加载新闸。
  连接状态第一句、架构走查、逐段读法、「文件留档 + 当面把结论讲给工程师」全在 `docs/review-sop.md`；**调度/批次预算属「未形成硬约束」**：没跑的 checkup/DRC 不许写成工具已执行。

- **缺手册 → 清闸**：给 PDF **不清闸**。`parts fetch --file` 只写 `facts_verified: false`
  的候选（不驱动规则）；清闸 = 货架条目带**已核验 facts**：
  `boardwise parts add <MPN> --lcsc <C码> --facts <facts.json> --verified`（读完 PDF 写 facts
  JSON 走这条；货架上已有候选条目则**原地补 facts**；不带 `--verified` 仍是候选）。
  板上**只有器件名没有 MPN** 的器件，条目按器件名也能被认出来（报告标「按器件名匹配」）。
  口径见 `docs/review-sop.md` §3.1②。
  货架两架合读（用户架+内置架）：`parts list` 每行标来源；`parts add` 撞内置已核验件要 `--force`。
- **整板缺几十份手册 → 批量 hunt（555 / 701 硬流程）**：checkup 后 DSH 调 `boardwise_parts_hunt`（`file` 或 `project`/`instance` 三选一，`out` 必填，`fromReport` 指向该报告），只处理 `needs_datasheet` 点名的器件；CLI 对应 `parts hunt --file <归档> --from-report <报告> --out <目录>` 或 `--live`。四阶段：① C 号下载/缓存 → ② MPN-only 搜索后以 `answers` 回灌 URL → ③ AI 每批 3–5 颗读相关章节，以 `claims` 回灌 facts+quotes 过逐字引文闸 → ④ 真搜过/真读过仍没结果的以 `attempts`（CLI `--apply-attempts`）声明 `search-unresolved`/`read-unresolved`，`trust=agent-declared` 只记努力证据（不写 facts/货架、不清 `needs_datasheet`、不动 verdict）。**最终硬闸（701）**：`needs_datasheet` 非空时，**无 `stage`** 的 `boardwise_review_finalize` 必须同 Session、跑在该 `report.json` 上且 exit 0 的 hunt 打底——`board.fromReport` 的绝对路径与该报告完整清单逐行相等、`parts[]` 覆盖每个位号（缺 hunt/别目录/别 Session/`--limit` 截断/空 parts/没有该字段的旧 hunt 全拒）；最新 hunt 还有能推进的 outcome（未搜索/已下载未读/无效 claim/非离线 `deferred-online`）也拒；`search-unresolved`/`read-unresolved`/`no-identity` 只允许 **incomplete** 交付，不要求 facts accepted；`stage=initial|partial` 检查点不受影响。显式 `offline` 只豁免网络搜索那一组，**不豁免**已有缓存文档的 read。四产物 hunt-report.json / hunt-plan.json / hunt-report.md / hunt-audit.jsonl；PDF 正文留缓存。`shelf` 仅显式路径才写；过闸为 `machine_verified`（仅计算、仍待签核），不得写成 `verified`/`complete`。
- **两块板 3D 组装结构干涉审查（asm3d-01，离线 OBJ 轻量入口）**：当用户要把两块叠合/组装板「装在一起看结构干涉、重合范围、超出多少毫米、出干涉图或组合 3D 模型给用户自查」时，用纯 Python 标准库模块（零重型 CAD 依赖）：`python -m boardwise.assembly3d --board-a <下板.obj/.zip> --board-b <上板.obj/.zip> --gap-mm <板间净距mm，如5.0> --out-dir <目录>`（可选 `--parts-a/--parts-b` 传 `{designator,x_mm,y_mm}` JSON 标出位号、`--self-mate CN2` 豁免互配连接器自身接触、`--clearance-mm` 设安全净隙、`--dx-mm/--dy-mm` 微调对齐）。它直接读立创官方导出的整板 OBJ（含 `.mtl` 的 zip 可直传），输出总览 3D 干涉标注 PNG（浅蓝=A 侧碰撞件本体、浅橙=B 侧碰撞件本体、鲜红=实测重叠区，斜摆件按真实网格投影不画方框）、各碰撞对特写 PNG、合并 `assembly.obj/.mtl` 与彩色 `assembly.glb`、可旋转及拖动板间距滑块的单文件 `assembly-viewer.html` 和 JSON/MD 报告；**交付用户前必须自己 `read_image` 亲眼看 PNG，干涉深度/超净高毫米数以 JSON 报告为准**。坐标定义、在线获取 OBJ/parts 清单与已知边界见 `docs/assembly3d.md`。
- **工程师接受未审**（191A）：`parts accept-unknown <MPN|位号> --reason "<原话>" --file <工程>`；**不是审过**，verdict 最多 `complete-with-open-items`，结论原样讲「另有 N 颗工程师接受未审」；**AI 不许替工程师接受**。
- **无电压电源网**（`VCC`/`VCCA`/`VREF` 这类名字不带电压的轨）：`boardwise intent audit --file <导出.epro2>` 列待问清单（已答的列 settled 并点名出处）→ 逐条问工程师 →
  `boardwise intent set-rail <网名> --voltage <值> --file <合同>` 落设计意图合同，
  **问一次不再问**（065；口径与收据形态见 `docs/review-sop.md` §3.1b）。
- **断连兜底**：重连、watchdog、匿名期、多窗口见 `docs/review-sop.md`；机制见 `docs/bridge.md`。
- **画图（岳 2026-12-29 路线裁决）**：绘制线继续发展，唯一对标与路线蓝本是 **EasyEdaTool**（`easyedatool`，本地 `D:/dsh/pcbclitool-re`）——按**声明式设计文件离线生成 `.eprj3` 工程**路线重做（AI 写器件/脚网/电源地名单/功能块声明，离线生成布局连线与旗标签，改声明整图重生成），不让 AI 在活立创盲摆坐标逐根拉线。
  旧 `draw compile`、`agent-adjusted` 规划器与自动布线/闸链**已冻结，列入砍掉重做，不再打补丁扩规则**。离线底座岳已拍板**先复用参考项目 EasyEdaTool 离线生成底座跑通发版、回头再自研替换**；保留 bridge 基础读写、离线逐脚网表核对、宿主重载后 `Protel2` 对拍与原生 `export.render` PNG 亲看。
  交付仍看器件紧凑、线短直少折角、无大回环与电气全对（旧 `boardwise draw lint` 仅作历史参考）。规程见 `docs/draw.md` 与 `AGENTS.md` §0；局部已有页改图走 `edit plan/preview/apply` 受守卫链。
  旧 `boardwise draw compile` 与 `draw plan --agent-proposal` 均已冻结不作主链；`boardwise draw propose` 仅作历史草稿接口。绘制线任务必须加载 `boardwise-draw` skill 与 `AGENTS.md` §0。
  编译前门链：`profile → boardwise draw preflight → draw compile → draw plan → draw apply`（`boardwise draw preflight` 核对图幅不默认 A4，compile/plan 带 `--preflight <报告>`，live plan 重读目标页）；轻量 `--agent-proposal` 初稿链不强制走该前门。
- **官方只读**：`boardwise lceda status`（`runtimeVerified=true`）→ `preflight`（会话、工程、页逐字核对）→ `drc` / `netlist` / `render`；Low 强制标签下改用正常目录启动。
  `boardwise.lceda-cli-evidence/1` 的 `source=lceda-cli` 与 bridge 分列；退出 0 仅说明取证完整，26 条 warn **不是 clean**。真实 DSH 另页 0 项不能覆盖它。
  命令、`boardwise_lceda_netlist` 与选页边界见 `docs/review-sop.md` §3.0b；验收见 `tasks/lceda_cli_acceptance.md`（本地 `REAL-CALL.md`、`PCB-ACCEPTANCE.md`）。
- **改图**：edit plan/apply（预览 → 授权 → 回读 → 复查），SOP 见 `docs/review-sop.md`。
- **PCB 审查**：`drc.ruleset` + 规则集元审查 `blocklib/drc_ruleset_reference.json`；按模块/器件路线见 `tasks/122-pcb-review-roadmap.md`。

## 4. 真机纪律（写操作前逐条对，命中即停）

**R1 身份判定**：动手前，`doc.list` 报的焦点工程名与任务书**逐字一致**，且页特征
（页名/器件数/未布线态/标记）**全项命中**；1 项不命中就停手。
**禁止**用页面内容与夹具/参考电路的相似度判定工程身份——测试工程里全是参考电路拷贝，
内容匹配必然全中，什么也证明不了。

**R2 事故申报纪律**：申报"删错/损坏"前，必须先用 R1 同一套证据（工程名 + uuid + 磁盘结构）
重建现场。证据不足只许报"异常待裁"。**假警报与误删同等对待**——都会吓停正确的工作。

**R3 找不到 ≠ 已清**：目标缺失就停下来问，不许自行解释、不许自行替代。
**R5 进程与 exe 安全（2026-12-26 立创会话退出事故后立）**：严禁子代理用自写 Python/PowerShell 脚本直接拉起 `lceda-pro.exe`（含 `--help`、`format validate`、去 `ELECTRON_RUN_AS_NODE` 直启或 `Start-Process` 重定向探针），严禁对 `lceda-pro` 进程或临时探针树执行 `taskkill /T` 强杀——2026-12-26 12:19:58 此类探针窗口内岳的立创实例（主 PID 48884 及 4 个子进程，同属一个实例）整体优雅退出（见 `docs/verification/draw-gen-s1/INCIDENT-official-exe-gui-exit.md`）。官方通道命令只走受控 `boardwise lceda`（仍须岳授权与正常宿主状态）；查官方 CLI 参数读安装包 `app.js` 静态分发或文档，绝不启动 exe 试参；宿主 GUI 未运行时按 R3 停下问，不自行拉起。

**白名单与禁地**：
- 可以写：V4 测试工程 `test v4`（`doc.list` 报 `/test v4` 或 `test v4`，比较忽略大小写与前导 `/`）且经任务书/岳点名授权；`test`/`test2` 是 V3 老工程，须显式 `BOARDWISE_WRITE_PROJECTS` 放行。
- **禁地（任何情况下不许写）**：`毕设FOC驱动板`、`CH340G.eprj2`、`ROBOT ctrl FOC.eprj2`
  ……以及一切真实工程。测试工程同样须**当前任务书或岳**点名；
  任务书没点名 = 不许写，不靠猜，也不把 `test v4` 自行替换成老 `test`/`test2`。
- 写动作一律带 `pageUuid`（守卫实测拦下过两次错位写，见坑 1）。
- 破坏性/外向型操作（删除、推送、发布）先确认再动手；主仓与 main 的本地 commit/合入由主代理/Integrator 按岳 2026-12-22 晚授权自主执行（一次性令牌核销），push 一律逐次经xianyuyijinban点头批准（worktree 分支白名单内自主 commit 按 §7 分区 git 纪律）。

**R4 工程文件永不入库（2026-09-26 起，公司板红线）**：真实工程容器
（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）**一律不 commit**——公司板进公开仓库 =
设计泄漏，删文件没用，历史里还在。**派生副本同罪**（080/#41，推翻 047 的放行）：
`foo.epro2.bak/.orig/.backup/.old/.txt` 是同一容器换件马甲，守卫正则的
`(?:\.[^/]*)?` 后缀段一并拦，误报代价=同一提交里一行 ALLOWLIST。审查产物只进
`outputs/`、`.tmp_*`（均 gitignore）；不 harvest 公司板进 blocklib，不做成夹具。
机械防线：`tools/check_repo_hygiene.py`（pytest `tests/test_repo_hygiene.py` 常跑 +
本机 pre-commit 钩子已装）；新夹具要入库 = 在同一笔提交里**显式**加 `ALLOWLIST`
路径，那就是评审时刻。

**R4b 公司板命名规范（2026-09-26 起）**：公司板在**一切公开产物**——commit 信息、
任务书、issue、release notes、文档、测试名——只用 `PCB1`/`PCB2`/`PCB3`… 匿名代号；
产品名、应用场景、客户、关键型号（能反推出产品的芯片/方案组合）**零出现**。方法论
数字可以留（如"5A 级控制器 vs 2.62A 电感"是教训本体），能定位到"是谁的板"的信息
一律抹掉。提交前 `grep -rli` 自查一遍。

## 5. bridge 高频动作速查（全表：`docs/bridge.md` §4）

调用形态：`boardwise bridge call --action <名字> --params '<JSON>'`；
`create` 类动作（新建文档）需 `--yes`，否则 daemon 回 `CONFIRMATION_REQUIRED`。
开了多个编辑器窗口时加 `--project <工程名或uuid>` 或 `--instance <windowKey>`（023）：
见 §2 多窗口那条。**多窗口验证基线是 3.2.186（V3 宿主，历史校准，见文件头宿主支持口径）**——3.2.149 上第二个窗口的 connector 不上线
（页面重载后才上线；issue #4，见 §6 坑 18）。

| 动作 | 用途 / 关键参数 | 要点 |
|---|---|---|
| `ping` | daemon 活着吗 | daemon 自己答，`version` 是 daemon 版本；`bridge status` 就是它 |
| `doc.list` | 焦点工程 + 所有页/板 + 多工程视图 | 非焦点工程只给 `brief`（无文档树）；无焦点文档时 `active: null` |
| `document.current` | 活动文档/标签属于哪个工程 | 与 `doc.list` **不一致**是已知坑（坑 1） |
| `sys.probe` | 宿主 API 面在位检查 | `params:{"checks":true}` 按生成的名单逐个 `typeof`；`{"checks":{...}}` 显式名单逐名覆盖；`{"call":"<动作>","params":{...}}` 调白名单内四个只读动作（025 批 1，绕坑 8 的加载期目录，probe 专用）；`{"realm":true}` 跑内置常量探针测扩展 realm 能力（PR#82，参数不参与构造、无任意执行面）；权威依据是**真机 probe**，不是类型包声明 |
| `doc.open` | 打开/切到某个 uuid 的文档 | `{uuid}`；只在**活动工程**内寻址，跨工程找不到（坑 1） |
| `sch.readback` | 页内器件清单 | 087E 起每行**可选**带 `value`/`mpn`/`valueSource`/`mpnSource`（`value` ← `OtherProperty['Value']`，`mpn` 先 `ManufacturerId` 后回退 `OtherProperty` 料号键，空白为 `null`；旧 connector 没有这四个键——缺键才回落到 §3.2 归档配方，坑 3）；527B 起**焦点不是原理图页就 `PAGE_MISMATCH`**（以前会读 PCB 命名空间、返回幻影行或 `TypeError`）。`unreadable` 是**计数**（含宿主留的 null 空槽与失败的 getter），`problems` 非空 = 焦点读数不可用、守卫没跑 |
| `sch.geometry` | 原始几何 + 实测页面 bbox | `{bboxIds}`；整页只读一次的坐标来源（打标/定位用） |
| `sch.netlist` | 编辑器自己的网表 | 60 s；**没有** connector 内回退（旧 `getNetlist()` 实测会挂） |
| `export.render` | 页/选区/工程的 PNG/SVG/PDF；PCB 走 viewport 分支（工作树实现，test V4 已在线验收 2026-11-16，未发布） | **验收图走这条**；`scope:'selection'` 需 `ids`；多页工程可能回 zip；PCB 只在 `sys.connector_status.capabilities.pcbRenderViewport===true` 时可用，答 `channel=viewport`/`evidenceGrade=viewport`（png+page only，svg/pdf/selection/project 具名拒绝；`review-evidence` 已跑出 exit 0、`pcbImage.status=ok` 三板 artifact），**viewport≠document render、PNG≠视觉通过**；旧 connector 缺该键 = 零 render 调用（历史 60.01 s schematic-only 边界见坑 23）；V3/生产非空板未覆盖 |
| `canvas.highlight` | 按 uuid 画框（overlay） | `{uuids, color, clear}`；uuid 解析不上的在 `unresolved`，非空 = 先确认焦点在哪张画布 |
| `review.mark` | 把审查发现画到焦点原理图页 | `{pageUuid, marks:[{ref,ruleId,severity,text}], clear, focus, markers}`；CLI 封装是 `boardwise review-mark` |
| `sch.set_component_attribute` | 改器件属性（单键 + 读回） | `applied` 的含义是**回读匹配**；`clobberedOtherKeys` 非空要警觉 |
| `sch.doc.save` | 显式保存 | `{saved:true}` ≠ 已落盘（坑 5） |
| `sch.delete_primitives` | 删件（按 id，逐件诚实结果） | **~3.7 s/件**，daemon 预算 150 s（坑 2）；`sch_PrimitiveAttribute` 无法按 id 寻址 |
| `export.fab` | Gerber + 坐标 + BOM + manifest | 240 s；`boardwise bridge export-fab --out DIR [--pcb] [--vendor generic]` 负责落盘 |

常用但不入表：`sys.identity`（018 新增：一次给两边焦点 + 是否一致；老版本报
`UNKNOWN_ACTION` 时改用 `doc.list` + `document.current` 双查）、`pcb.readback`、
`doc.focus`、`doc.delete_page`、`pcb.doc.new`（需 `confirm`）、`sch.modify_primitive`、
`sch.place_*`（画板流，见 `docs/draw.md`）、`lib.device.search` / `lib.recommend`、
`sch.component_pins`、`doc.rename`、`sys.self_update`（`boardwise bridge update-connector`）。

错误码（`docs/bridge.md` §5）：`UNAUTHENTICATED` 配对不对——549 起配对拒绝带 `detail.pairCodeRequired` + `reason`（`no-grant`/`grant-expired`/`code-missing`/`code-mismatch`/`record-changed`/`connector-attached`/`role-not-allowed`），照 reason 去 `bridge pair`、升级 Connector 或关掉另一窗口
/ `PROTOCOL_VIOLATION` 两个编辑器 / `NO_CONNECTOR` 编辑器没连上 / `UNKNOWN_ACTION` 动作不在目录（多为 daemon 版本旧）
/ `PAGE_MISMATCH` 焦点不在你以为的那页 / `NOT_FOUND`、`NOT_IMPLEMENTED`、`TIMEOUT`。

## 6. 真机事实坑表（每条都真机踩过，出处可查）

> **124 减重**：全表外置到 `docs/pits.md`（53 条全文 + 用法 + 出处）；这里只留索引
> ——命中关键词就去 `docs/pits.md` 读全行。**加新坑两边一起加**（这里一行 + 全表一行）；标 3.2.x 的坑来自 **V3 宿主（已停止支持）**，只作历史，不据此承诺现行行为、不再复验。
> 仓库里读 `docs/pits.md`；install-skill 装的读 SKILL.md 旁边的 `references/pits.md`。

| # | 一句话 |
|---|---|
| 1 | 两层焦点可以不一致 |
| 2 | 删除逐件 ~3.7 s |
| 3 | sch.readback` 的 value/mpn 是可选键（旧 connector 缺，缺键走 §3.2 归档配方） |
| 4 | .eprj2` 只是工程目录册 |
| 5 | 保存是异步落盘 |
| 6 | 缓存空帧 |
| 7 | 没有 page 守卫 |
| 8 | 动作表是 daemon 加载期常量 |
| 9 | 根本不能用 |
| 10 | 超时但已经落件 |
| 11 | 坐标契约 |
| 12 | 已修（018 §C.1）：断 daemon 的 `edit apply` 返 3（页状态不可陈述），有回归测试 |
| 13 | 编辑器整关重开后读数可能是同步滞后的陈旧视图 |
| 14 | review` 读 `.epro2` 的视图口径 |
| 15 | 没有 `parts |
| 16 | 热更/自更新后页面 reload |
| 17 | 主机 ERC 计数是 host-wide |
| 18 | 3.2.149 开两个窗口时第二个编辑器窗口的 connector 不上线 |
| 19 | 宿主 `sys_Timer` 也吃页面节流 |
| 20 | 让窗口真"后台"只能抢走前台 |
| 21 | 诊断脚本自己会把现场搞死 |
| 22 | 多窗口 update-connector 的三档行为与共享存储盲区；V4.1.100 菜单仅激活旧包时须完整重启（550B） |
| 23 | export.render` 挂死 = 目标页自载入后从未被激活；PCB 例外：缺 `pcbRenderViewport` 零 render 调用、有旗标走 viewport（工作树实现，test V4 已在线验收、未发布，见 docs/pits.md 坑 23） |
| 24 | 导出文件对删除永不重算 |
| 25 | 036 三条宿主习性（真机实证） |
| 26 | 037 两条宿主习性（真机实证） |
| 27 | V3 主机 ERC 只有聚合；V4.1.93 起可返回逐条对象 |
| 28 | 增量保存拆散 ATTR 邻接 |
| 29 | 镜像与旋转的复合顺序是"先转后镜像" |
| 30 | 编辑器网表是工程级 |
| 31 | export.render` 的 `format` 词表是 `png|svg|… |
| 32 | 相接的线会被宿主合并成一个 primitive、结点在点表里重复 |
| 33 | 真机 AMS1117 符号是"单侧出脚" |
| 34 | 落图后的导出 `value` 字段是空的 |
| 35 | tests/fixtures/drawapply/library.json` … |
| 36 | sch.modify_primitive` 是"位姿-only" |
| 37 | 位号池在 plan 与 apply 之间会变 |
| 38 | 手放件先落成 `R? |
| 39 | findings 基线与 after 都读"活工程"（含未保存的落图） |
| 40 | INFO 级 report-only 规则也会挡保存 |
| 41 | 模块级文法 finding 在 `draw plan` 命令行完全不可见 |
| 42 | 渲染内容的机器可读记录 |
| 43 | 旗标自然姿态按符号分家 |
| 44 | sch.geometry` 没有 `pageUuid` 参数 |
| 45 | 旗引线/stub 段穿越别网导体 = 缺陷（硬拒） |
| 46 | delete 超时后宿主后台续删、`delete returned false` 也已删 |
| 47 | `getDocumentSource()` 不吃参数（只读活动文档）；`modifySchematicPageName` 在 3.2.186 是假动作（179） |
| 48 | 岛页落图忘了带 sheet（`--page-box`）→ 内容落进标题栏（530F / 532 连踩两次，533 起编译侧自动读图幅、apply 侧拒绝无保护的岛页 plan） |
| 49 | 页面图幅属性读不出 `getCurrentSchematicPageInfo`（`document.current` 的 `schematicPage` 是 `{}`），但 `sys.get_document_source` 的记录流里有（图纸符号自己的 `Width/Height/Blade Width/Title Block Position`） |
| 50 | `bridge status` / `--project` 可能看不到「在线但还没报名」的窗口（530A：`--project test` 报 PROJECT_NOT_CONNECTED 但窗口在线；逐窗口 `document.current`/`sys.identity` 核实），用 `--project` 判在线的测试两次全量会差 2 条 |
| 51 | `sch.geometry` 的 `netflag.Component.name` 是**字形名**（`Ground-PGND`/`Power-5V`），网名在 `Net`/`Name`/`Global Net Name`——当旗标符号读会误判没落上 |
| 52 | 器件删除**一次送多个 part id 必 `delete returned false`、同一 id 单发必成**（534：3 件 / 2 件批量 13 ms 全 false，单发就成；按单件发，或失败后单件重试——对照坑 46「超时也可能其实已删」） |
| 53 | 删除耗时**不是恒 3.7 s/件**（534：首轮 20 根导线 150 s 只走完 10 根 ≈15 s/件，宿主后台续删 10–40 s/件，队列排空后 0.15 s/件；超时先回读、靠计数下降确认，绝不重发） |
| 54 | P7 原生落图与历史复核七坑（54–60：自动改名、标签自动 stub、合并点表、工程级 Protel2、断点续画、原生视觉、十月模板/闸门路线已证伪泛化）——详见 `docs/pits.md` |
宿主声明 ≠ 宿主实现（`sch_ManufactureData.getPngFile` 声明 v3.2.183 却回 `NOT_IMPLEMENTED`，两台实测互证）；每一节的第一步都是真机 probe，probe 不通就如实降级，**不许照类型包硬写**。

## 7. 红线（开发/测试，改代码也照办）

- **分区 git 纪律（岳 2026-12-22 定，晚批本地免逐次点头）**：主仓主工作树、`main` 分支、游离 HEAD 的本地 `commit` 以及任务分支合入本地 `main` 由主代理/Integrator 按既定任务自主执行，逐笔用一次性令牌钩子核销（`--approve-main-commit --note`，见 `AGENTS.md`）；**`push` 到远端一律逐次经xianyuyijinban批准**（功能追平后再推）。Worker 在派单任务 worktree 非 `main` 分支内按 `.boardwise-task.json` 白名单自主小批 `git add <具体文件>` / `git commit`（禁 `-A`/`.`、禁空提交、禁提交清单本身、禁共享热文件、禁自行合 `main`）。禁 `git checkout --`/`git restore`/`reset --hard`/`clean`/`stash`；删分支与未合入/他人 worktree 清理仍逐次经xianyuyijinban批准，已合入且核验干净的任务 worktree 由 Integrator 及时回收（见 `AGENTS.md`）。
- 仓库内先看 `.venv/Scripts/python.exe tools/release_check.py report`，分级范围见 `AGENTS.md`「测试成本与全量闸」（绘图轻量化改动按 `AGENTS.md` §0.6 不强制跑 L2/全量）。
  L0 `quick` 点名用例，L1 `focused` 关联回归，普通补丁默认 L2 `release`，重大变更或集成经明确授权才跑 L3 `full`。
  pytest 必带独立 `--basetemp=.tmp_pt_<批名>`，入口自动分配。环境修复只复测失败项和关联用例，用 `retry-failed <轮次>`。
  同一版本第二次及以后全量须岳逐次明确批准。保留原始结果，聚焦通过不得改写为全量通过。
  按风险补验受影响组件及真机路径。发布件构建、冒烟、保密、哈希和发布授权仍必需。
- **新功能同步 dsh-plugin（045 §7，xianyuyijinban定的长期纪律）**：CLI 命令面变更时检查 dsh-plugin
  工具面要不要跟（跟=工具+bump+重 pack；不跟在交卷记录写明理由）；release 从 v0.4.26 起
  带第三附件 boardwise-dsh tgz；市场上架后 registry 版本同步 PR。漂移哨兵
  `tests/test_dsh_plugin_sync.py` 常跑。
- **变异验证 ≥2 个**：改一行源码 → 测试必须红 → 还原后 `sha256` 一致。
  **还原用 `cp` 备份做，禁用 `git checkout --`**（它会拉回 HEAD，把未提交的改动整个冲掉）。
- **release notes 是公开文案**（岳 2026-10-08 定）：面向任意读者——只写变更内容、
  影响与升级指引；**禁内部语境**（同事/朋友/领导/明天演示/客户名/会议纪要），
  禁进度语气（「今晚」「终于」）；人称一律「本工具/本版本」，不写「我/我们」。
- **派单纪律：串行小批，不派两小时黑箱**（xianyuyijinban 2026-09-28 定）：一个任务书只装一个缺口/一个文件域；多缺口的大批拆成串行小批（并行会同文件撞车），每批目标半小时内交卷。
  子代理上下文 500k 是 TaskStop 红线，但设计目标是**根本到不了**——上下文越重幻觉越多、返工越多（060 三缺口合一批：41 万 tokens、跑满 2h timeout 被斩，实证）。
- **issue 不由我们关**（xianyuyijinban 2026-09-29 定，原话「问题还没确定解决就关掉」）：修复落地后只 comment「待验证」+ 验证步骤/commit hash，**由提出人实测确认后自己关**（或明说「关掉吧」）。代码完成 ≠ 问题解决。
- **删除一律进回收站，禁 `rm` / `unlink` 直删**（xianyuyijinban 2026-09-28 定）——包括临时目录、
  变异备份、废弃产物，没有例外。Git Bash 里用 Windows 原生通道：

  ```bash
  # 文件（路径用绝对路径）：
  powershell -NoProfile -Command "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('D:\\path\\file', 'OnlyErrorDialogs', 'SendToRecycleBin')"
  # 目录（第三参同，方法换 DeleteDirectory）：
  powershell -NoProfile -Command "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory('D:\\path\\dir', 'OnlyErrorDialogs', 'SendToRecycleBin')"
  ```
- **append 落盘后立刻 `grep -c` 独立计数**：出现 2 就是双执行，按偏移截断重写。
- **文档声明钉（doc-claims，xianyuyijinban 2026-10-03 定，issue #57 #7「病在文案」）**：
  README/docs 里的 load-bearing 声明**必须机器可验**（量化/对拍/grep 判真伪）并在
  `tests/test_doc_claims.py` 有钉；验不了的散文不许写成断言式口号（要么改写，要么补一个
  能验的机制）。规则常量凡引用板级证据必须在注释里声明 `evidence-boards:`（逗号分隔，
  评审集记录可唯一解析）。**声明失效=同批测试红——文案永远不许跑赢数据。**
- 真机作业前先 `boardwise bridge status`（**daemon 会自行死亡**；157 起连不上它会自己
  detached 拉起并等就绪——`status` 自己就会把它带回来，只有拉起也失败时才需要看
  `~/.boardwise/log/` 或前台跑 `bridge start`）。
- 新增动作：`protocol.py` 目录 + connector handler + `docs/bridge.md` §4 三处必须同步
  （`tests/test_action_catalogue.py` 与 `connector/tests/contract-drift.test.mjs` 会拦）。
- 不碰历史证据：`outputs/011e*`、`014_*`、`015b_*`、`016_*`；不碰 `tests/fixtures/` 既有夹具。
- **connector 版本号每 bump 一次就发一个 GitHub Release**（xianyuyijinban 2026-09-25 定的规矩：版本史公开，
  更新节奏可视化）：`npm run package` 出 eext → `packaging/build_exe.py` 出 exe（内嵌 bundle 哈希
  进 notes）→ `gh release create v<版本> --prerelease` 双附件 → 验服务端 digest 与本机 sha256 一致。

## 8. 故障速查

| 症状 | 先看什么 |
|---|---|
| `daemon not reachable` | 157 起命令会自己拉起 daemon，所以这一条意味着**拉起也没成功**：看报错上面的日志尾部（`~/.boardwise/log/`），或前台 `boardwise bridge start` 看原因；`boardwise bridge status` 会重试一次 |
| `UNKNOWN_ACTION` | daemon 是旧版本 → 停掉它（`scripts\stop-daemon.bat`）再跑一条需要桥的命令（用新代码重新拉起），或 Ctrl-C 后前台重启（动作表是加载期常量） |
| `NO_CONNECTOR` | 编辑器 `boardwise → About…` 看状态；扩展是否启用、是否重启过编辑器 |
| `PAGE_MISMATCH` | 焦点不在你以为的那页/那块板：先 `bridge call --action doc.list` 拿 uuid |
| 打标成功但看不到 | 标记画在最后聚焦的画布上；加 `--page <uuid>` 或先点一下目标页 |
| 命令答的是别的工程 | 多层焦点不一致（坑 1）：关掉多余编辑器窗口，`document.current` 双查 |
| 工程文件里多了东西 | `~/.boardwise/audit/` 当天日志逐动作可查 |
| `review` 退出 2 | `.epro2` 是加密导出 → 重新导出并取消加密；也见结构坏（072/073：明文一句话报位置，无 traceback） |
| `review`/`checkup` 退出 3 | **不是"板子干净"**：daemon/connector 不在，或 `completion.verdict` 是 `incomplete`（看 `completion.verdictWhy`）。空模型（0 器件 0 网络）多半是导出不全/被截断，或 `--view pcb` 看了一份只有原理图的导出。**`review --live` 也一样**（075）：在线拿到了模型、但模型是空的也退 3（与「根本没拿到模型」是两句不同的话，都不许读成通过） |

装环境与首次跑通，看 `docs/getting-started.md`（6 步，给非程序员写的）；
桥的协议与全部动作看 `docs/bridge.md`；画板流看 `docs/draw.md`。
