# boardwise — AI 协作约定（轻量）

本仓库 AI 通用约定的**唯一权威**是 SOP 的**两份同步副本**：
[`.kimi-code/skills/boardwise/SKILL.md`](.kimi-code/skills/boardwise/SKILL.md)（kimi 的约定路径）
与 [`.agents/skills/boardwise/SKILL.md`](.agents/skills/boardwise/SKILL.md)（dsh 等通用入口——
它们的 skill 扫描根是 `.agents/skills`，`.kimi-code/` 不在其中）：何时加载、审查闭环、
真机纪律 R1–R3、bridge 动作速查、真机坑表、三线命令与交付纪律，全在那里。两份是**同一份
文件放在两个地方**，同步由 `tests/test_doc_claims.py` 盯着（逐字节不一致即红），
**clone 下来读哪份都行**。本文件只列最常被违反的红线，**不复制**那份内容；
两处说法冲突时以 SKILL.md 为准。绘制线的专项裁决（分岛/合岛、成对支路、机器闸与
视觉闸的分工）不在总 SOP 里，在 `boardwise-draw` 的两个同步副本（见「业务线派单」）。

## 0. 现行文档与路线铁律（防失忆、防硬嗑编译器，先于一切任务执行）

本节为最高执行优先级：**每次新会话、每次上下文压缩或 checkpoint 续接之后、每次领受画图或改工具任务时，第一个动作都是重读本节与下方指定文档，不得沿用记忆中的规则。**

1. **只认磁盘现行文档，严禁凭记忆/摘要开发**
   - 任何开发或绘制动作前，必须先只读打开现行 `AGENTS.md` 与 `.agents/skills/boardwise/SKILL.md`；**凡涉及画原理图、拆页、布局布线、改 `PresentationSpec`、落图或修图，还必须当场读 `.agents/skills/boardwise-draw/SKILL.md` 和 `docs/draw-agent-assets.md`**（以及 `docs/draw.md` 对应操作手册小节）。
   - **交接摘要、checkpoint 笔记、压缩历史、上一轮对话里自己对 SOP 的转述，一律不是权威规则，只能当线索**。摘要里出现的路线名、命令、契约参数（例如「自动编译出整页」「某底层落地器已修好」）若与现行文档原文不一致，**以现行文档原文为准**，先向用户说明差异再行动，严禁直接沿用旧记忆开干。
   - 给子代理或 swarm 写任务书前，必须先在现行文档里核实路线，并在任务书中**给出依据文件的相对路径与行号引用**；不得只写自己转述的二手规则。因主代理任务书给错路线或错误契约导致子代理返工，责任归主代理，不得归咎于工具或子代理。

2. **绘制对标参考项目 EasyEdaTool，按声明式离线生成路线发展；旧编译器砍掉重做（岳 2026-12-29 裁）**
   - **唯一参考/对标项目（岳 2026-12-29 裁）**：原理图绘制的对标与路线蓝本是 **EasyEdaTool（`PcbCliTool`，CLI `easyedatool`，本地 `D:/dsh/pcbclitool-re`）**；**今后不再对标其它 AI 绘图项目**，除 `README.md` 外现行文档不再提及旧对标项目名。路线研发阶段允许只读学习参考项目的格式契约、生成机制与文档；仅举行正式横向盲测对比时才按任务书临时隔离参赛上下文防背题。
   - **绘制线保留并继续发展，按参考项目路线走**：AI 只做电路理解、功能分块与**声明式设计表达**（器件与 `lcsc`、脚号→网名表、NC 脚、写全电源/地名单、功能块分组、简短 `value`），**不让 AI 在活立创盲猜坐标逐根拉线**；由离线生成器**整图离线生成标准 `.eprj3` 工程**（块内就近实线、跨块用标签、电源地用旗）；返工只改声明、换干净目录**整图重生成**（首稿封存、轮次另存），不在画布上补丁摞补丁。先做离线逐脚网表对拍冻结意图与渲染亲看，再在立创保存关开重载后做 **`Protel2` 逐脚核对 + 原生渲染 PNG 亲看**；不靠放宽电气事实画假图。
   - **旧规划/编译/闸链冻结、砍掉重做，基础能力保留**：`module_plan`、`draw compile` 自动编译、`agent-adjusted` 规划器、自动布线器与多 pass 改写/内部硬闸链**即刻冻结，不再扩充或打参数补丁**，按砍掉重做列入清理清单（此前 2026-12-26/27 旧主链裁被本裁决覆盖）。**保留** bridge 基础通道与原语放置/接线/旗标读写、`Protel2` 逐脚核对、`.eprj3` 解析与 `export.render` 原生渲染能力；局部已有页改图可用 `edit plan/preview/apply` 或 `move-propose`。离线生成底座路线（岳 2026-12-29 拍板）：为赶明日新版本，第一阶段**直接复用参考项目 EasyEdaTool 的离线生成底座**先把声明式离线绘制链跑通发版，**后续再逐步自研替换**。
   - **一张图一个责任子代理（岳 2026-12-26 裁）**：每张完整原理图（粒度＝一份完整交付原理图/整份工程图纸，多页工程也不按功能岛拆）只由**唯一一个专门的绘图子代理**从意图到落图全权负责到底（01 需求提取与电气意图冻结、器件库与脚号核实、02 放置/连线/旗标标签/文字绘制与看图自纠错并产出提交）。严禁按电源/MCU/光耦/接口等功能岛拆多个子代理拼画，严禁主代理亲自画图、替责任子代理改图冒充自主或 A/B 两侧互代；A 侧一张图＝一个 boardwise 绘图子代理，B 侧同题一张图＝另一个独立的参考流程绘图子代理。主代理只负责目标拆解、派单、题面与信息隔离、资源与真机串行调度、审核 diff 与证据、独立验收与集成，不亲自画整图；03/C/D 是全新上下文审查子代理，**只审不画、不改画布**，不合格退回该图唯一责任子代理（或其同责修订会话）修订，另存轮次、首稿封存不覆盖。
   - **单图责任子代理作业手册与模板**：单图唯一责任绘图子代理的通用作业闭环与交卷合同见 `docs/draw-agent-workflow.md`（其中基于 `agent-adjusted` 的整图主链流程已冻结作历史参考）；派单模板从 `docs/draw-agent-templates/` 实例化。正式盲测任务中 A 侧临时禁读参考输出与历史答案坐标防背题；非盲测路线研发允许只读参考项目文档与机制。
   - **严禁临时直启 `lceda-pro.exe` 探针（2026-12-26 事故禁令）**：禁止用 Python/PowerShell/cua 脚本自行 Popen/Start-Process/subprocess 拉起 `lceda-pro.exe`（含 `--help`、`format validate`、去掉 `ELECTRON_RUN_AS_NODE` 直启）或对超时子树执行 `taskkill /T /F`——当日 G02 此类探针窗口内岳正在使用的立创实例（主 PID 48884）全部进程于 12:19:58 优雅退出。官方 LCEDA CLI 只准走受控 `boardwise lceda` 通道且须经岳确认宿主状态与授权；查明命令参数读源码或静态包文件，不靠启动 exe 试 `--help`。事故与证据见 `docs/verification/draw-gen-s1/INCIDENT-official-exe-gui-exit.md`。

3. **绘制工具改动配合重做方向删减清理（岳 2026-12-29 对齐 §0.2，取代继续修补旧编译器的口径）**
   - 对臃肿的旧编译器、规划器、布线器与闸链做**删减与砍掉清理**，配合 §0.2 的声明式离线生成新路线重做；不再往旧编译器堆新规则、新 pass 或新测试矩阵。
   - 保留底线：不另造平行 builder/自搓文件序列化格式冒充生产链；不靠放宽电气事实画「连错的假图」。每次改动**同批原位同步相关文档**，并以真机落图后的逐脚网表核对 + 原生 PNG 亲看效果验收。

4. **真机闭环才算「可用」，单测/mock 绿灯禁止冒充**
   - 任何经批准的工具或执行代码改动，**pytest/单元测试通过不等于在立创里可用**。宣布「工具修好/优化完成/链路可用」或合入 `main` 前，必须完成一次真实立创端到端闭环：**真实动作写入 → 宿主保存 → 关闭并从磁盘重新加载 → 宿主 `Protel2` 逐脚对拍通过 + 原生渲染 PNG 亲眼核对**。少一环只能写「未验收」，禁止写「已完成/已验证可用」。

5. **契约先实测后下发、连续两轮受阻硬止损**
   - 向子代理下发任何引脚坐标、旋转角、脚号归属或格式契约前，**必须先在真实宿主采样/回读实测核对**（如宿主 `getAllPins` 实读坐标），严禁凭假设公式下发未验证契约让整批子代理返工。
   - 同一目标连续两轮未过且无新的决定性证据时，**必须停止尝试并交回真实阻塞、已验证读数与现行 SOP 指向的备选主链**，禁止「再试最后一个参数」续跑，禁止靠加派子代理或开新 worktree 掩盖路线错误，更不得通过改台账/删测试来掩盖失败。

6. **文档每步同步、测试轻量化（岳 2026-12-27 裁）**
   - 每改一处路线、命令参数或契约，**同一批内原位更新相关文档**（本节/SKILL、`docs/draw-agent-assets.md`、`docs/draw-agent-workflow.md`、`docs/draw.md` 对应小节），删除过时错误说法，绝不让旧文档误导后续开发方向。
   - 绘图与绘制线轻量化改动**不再以 L2 `release` / L3 `full` / 全量 pytest 或新增测试矩阵为交付前提**；只做最小必要冒烟与真机出图核对。防事故安全纪律（R1–R3、`test v4` 白名单与参考页禁改、禁裸启 `lceda-pro.exe`、删除进回收站、git 不 push 与令牌核销）不变。

## 项目地图（动手前先读这三份）

- [`docs/roadmap.md`](docs/roadmap.md)——**稳定层**：当前在哪、版本骨架（0.5.x→0.6.0→远景）、
  五个方向（R1–R5）、绘制主线的验收锚（「一眼认出反激」）。
- [`docs/product-boundary.md`](docs/product-boundary.md)——**边界**：做什么、不做什么（硬边界清单）、
  撞车区/独有区、威胁雷达。判断「这算不算我们的活」看它。
- [`tasks/TASKMAP.md`](tasks/TASKMAP.md)——**任务全图**：001–516+ 的编号/主题/状态（已落/工作树/
  搁置/在途/规划）/证据路径。按编号查，不按时间查。
- [`docs/draw-agent-assets.md`](docs/draw-agent-assets.md)——**绘制线资产盘点（动手前必查）**：
  agent 工作单、局部操作、数据合同、检查器、证据与缺口。新增或修改绘制工具前先查复用面并
  同步更新；不得绕开盘点另起第三套模型、布局器或真机执行器。
- [`docs/draw-development-process.md`](docs/draw-development-process.md)——**绘制线长期开发流程与路线总纲（绘制开发领批前必读）**：
  全生命周期目标（初稿→修图→审查后修改）、阶段门、三阶段交接与三关/真机重载闭环、反虚报纪律。

`tasks/SCHEDULE.md` 是**滚动排期**（最近几个版本的具体任务与依赖）；
`PROGRESS.md` 是按时间的**流水账**，**不要从头读**——只在需要查历史细节时 grep 它。
[`docs/handoff.md`](docs/handoff.md) 是**当前状态与入口路由**（不是规则权威）：三条线的状态与下一步、铁律索引、
怎么干活。**新会话/压缩续接后先读 `AGENTS.md` §0 与现行两份 SKILL 原文，再读它了解当前状态**；
凡它与现行 SOP 不一致，一律以现行 SOP 为准，严禁把交接摘要当规则背诵执行。

## 业务线派单（540B8）

- 审查线从 [`tasks/review-line.md`](tasks/review-line.md) 派单；绘制线从
  [`tasks/draw-line.md`](tasks/draw-line.md) 派单。两者共享一个模块化单体，不复制业务逻辑。
- **绘制线任务开工前必须加载 `boardwise-draw` skill**：
  [`.kimi-code/skills/boardwise-draw/SKILL.md`](.kimi-code/skills/boardwise-draw/SKILL.md)
  与 [`.agents/skills/boardwise-draw/SKILL.md`](.agents/skills/boardwise-draw/SKILL.md)
  （两份逐字节相同，dsh 扫 `.agents/skills`，由 `tests/test_doc_claims.py` 盯着）。
  它只写绘制线裁决——语义分岛、成对支路、机器闸与视觉闸互不替代、修复优先级；
  通用 SOP、R1–R3 与真机纪律仍以 `boardwise` skill 为唯一权威。
- shared parser/model/bridge/core/CLI 的改动一律走
  [`tasks/shared-platform.md`](tasks/shared-platform.md) 的**集成锁**，不得夹在规则或算法批里。
- shared、全量测试与真机串行；算法与迁移不得同批。旧 `E:\boardwise\.tmp_review_line` 只标记废弃，不自动回收。
  **子代理与 swarm 派单默认在任务 worktree 的非 `main` 分支开发**（岳 2026-12-22 裁，取代旧“审查线直接在主仓
  `main` 开发”的常规口径；岳另行逐字点名的主仓集成批除外），按任务书白名单隔离文件域，不碰他人未提交改动。
  派单任务书点名的任务 worktree 路径与分支（默认 `<主仓>\.tmp_wt\<批号>`）视为已预授权 `git worktree add`。
  **已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的
  swarm/任务 worktree，由 Integrator 在合入核验与 `mark-merged` 后及时回收**：先核对独有 ignored 备份
  （有需要先拷出并 SHA-256 核对），再将目录整体送 Windows 回收站并 `git worktree prune`（或 `git worktree remove`，
  绝不 `--force` 强删、不用 `rm`）。删分支、未合入或含未提交/未跟踪独有内容的 worktree、外部或旧实验 worktree
  仍逐次经岳批准，绝不自动回收他人 worktree。

## 工作区落点

- 一次性探针/中间态放 `.tmp_<批号>/`，pytest 用独立 `.tmp_pt_<批号>`；**不在仓库根散放临时文件**。
- 长期依据放 `evidence/<批号>/`，可重跑审查产物放 `outputs/review/<批号>/`；两者默认本地，
  未跟踪/ignored 不等于可回收。实验说明与生成物分别按 `experiments/`、`outputs/experiments/` 落位。
- 分类、保留/归档/回收判据和 worktree 边界见
  [`docs/workspace-conventions.md`](docs/workspace-conventions.md)；**移动文件、文件回收删除与删分支仍逐次问岳**；
  已合入且核验干净的 swarm/任务 worktree 按上节由 Integrator 及时回收（任务 worktree 白名单内自主 commit 按红线 1 执行）。
  DSH `pwsh` 受限令牌写不了仓库外目录，仓库内任务 worktree 统一放已 gitignore 的点目录 `.tmp_wt/<批号>`
  （pytest `testpaths=["tests"]` 不会收集）。

## 红线

1. **分区 git 纪律（岳 2026-12-22 晚更新）**：主仓主工作树（无论哪个分支）、`main` 分支、游离 HEAD 的本地 `commit` 以及任务分支合入本地 `main` **不再逐次经用户点头**，由主代理 / 唯一 Integrator 按既定任务自主执行，**仍逐笔签发一次性令牌**（`tools/check_git_governance.py --approve-main-commit --note`，`pre-commit` 校验暂存清单与 HEAD 完全匹配后立即核销）；**`push` 到远端一律逐次经用户批准**（岳明确等功能追平后再推）。
   **在派单点名的任务 worktree 非 `main` 分支内，允许按 `.boardwise-task.json` 白名单自主小批 `git add <具体文件>` /
   `git commit`**（禁 `git add -A` / `git add .`、禁空提交、禁提交 `.boardwise-task.json` 本身）。任何分支禁
   `git checkout --` / `git restore` / `git reset --hard` / `git clean` / `git stash` 动他人改动。
2. **pytest 必带独立 `--basetemp=.tmp_pt_<批名>`**，Windows 上否则可能丢失汇总行、假 exit 1。
   全量/并行默认 `-n 6 --dist loadfile`，单 run 上限 6（**不许 `-n auto`**——打满主机被岳叫停过；
   不许 `--dist load`——它把同文件的测试对拆到不同 worker，test_bridge_cli 的
   审计序就这么死过）；多前场并行时各用各的 basetemp（`.tmp_pt_<批名>`）。

   ```bash
   .venv/Scripts/python.exe tools/release_check.py report
   .venv/Scripts/python.exe tools/release_check.py focused tests/test_release_check.py
   ```

   上例演示查询历史与点名测试，按实际影响面替换。Rust 组件包含 `cargo fmt --check`、
   `cargo clippy -- -D warnings`、`cargo test --workspace`。只有 L3 的 Python、Connector、DSH、Rust
   都通过才可报全量通过。普通补丁默认 L2。
   Rust 构建/差分与迁移派单见 [`docs/rust-platform.md`](docs/rust-platform.md)。
3. **真机只碰 V4 测试工程 `test v4`**（岳 2026-12-22 夜裁：`test`/`test2` 是老版本 V3 工程，不作 V4 默认目标）：动手前先 `boardwise bridge status`（daemon 会自行死亡），
   `doc.list` 报的焦点工程名（`"/test v4"` 或 `"test v4"`）与任务书**逐字一致**才算对上身份；daemon 默认写白名单只含 `test v4`（规范化忽略大小写与前导 `/`），`test`/`test2` 须显式 `BOARDWISE_WRITE_PROJECTS` 放行。**禁地**：毕设FOC驱动板、
   `CH340G.eprj2`、`ROBOT ctrl FOC.eprj2`，以及一切真实工程；任务书没点名 = 不许写。
   目标缺失就停下来问（R3），不许自行解释、自行替代。宿主 GUI 未运行或状态未获岳确认时，严禁子代理自行重启 GUI 或用裸 `lceda-pro.exe` 探针替代。
4. **删除一律进回收站，禁止任何直删命令**（xianyuyijinban 2026-09-28 定、2026-10-02 重申、
   2026-11-12 再次强调）：明确禁止 `rm` / `rm -f` / **`rm -rf`** / `unlink` 等直接删除；
   任何文件或目录，包括临时目录、测试产物、变异备份和废弃产物，**没有例外**。Git Bash 走
   Windows 原生 PowerShell 通道（`DeleteFile`/`DeleteDirectory` + `SendToRecycleBin`），
   写法照抄 SKILL.md §7。

其余纪律——变异验证 ≥2（`cp` 备份 + `sha256` 还原，禁用 `git checkout --`）、append 落盘后
`grep -c` 防双执行、不碰 `outputs/011e*` / `014_*` / `015b_*` / `016_*` 与 `tests/fixtures/`
既有夹具——见 SKILL.md §7。

## 测试成本与全量闸

执行入口为 `tools/release_check.py`。先看 `report`，按本次变更及调用方选择级别，
详见 [分级发布规则](docs/testing-doctrine.md#发布闸)。交卷、修环境和发布指令均不自动授权全量。

1. **L0 `quick`** 点名直接用例。**L1 `focused`** 覆盖受影响模块、owner/layer、合同、真实输入或模型差分及必要变异。
   **L2 `release`** 用于常规补丁，做变更审查、关联回归、受影响组件和发布件验收。**L3 `full`** 留给
   明确授权的阶段集成、大版本和重大共享变更。真机按影响面单独授权，绘图交付三关与保密检查照常执行。
2. **全量前先算影响面**：shared parser/model 批次必须先列所有已知派生钉及对应聚焦测试，
   至少按实际涉及维度覆盖网表/成员、net/group/edge、digest、report/markdown、crossView、
   unproven/NC 和 CBB；一次算全再启动全量。禁止首轮漏算后拿第二轮全量寻找已知类型的遗漏。
3. **环境修复只复测失败项和关联用例**。`preflight` 一次列出已知缺项，修完用 `retry-failed <轮次>`。
   没有失败节点时点名文件或组件，禁止空选回落全量。相同失败无新证据就停并报告。
   保留原始结果，聚焦通过不得改写为全量通过。其他线既有红项核对基线并按归属披露。
4. **同一版本第二次及以后全量须岳逐次明确批准**。先说明上次结果、为何聚焦不足、预计耗时。
   未获批准不得传 `--approve-repeat`，不得换目录、改版本、清记录或直调 pytest 绕过限制。
   上次中断也计次。发布授权与全量授权分开，未通过的必要项、未知风险和例外须先交岳裁定。
5. **性能靠逐测试证据**。入口在 L3 附带 `--durations=50 --durations-min=1.0` 和
   `--junitxml=.tmp_perf_pytest/junit-<round>.xml`（先建父目录，basetemp 仍按批次独立）。
   同树同参数跨轮 diff，先区分测试本体、调度长尾和机器环境再优化；不得擅自加 worker、
   改 `--dist`、skip/xfail，或为了补计时额外跑一轮全量。

## 绘图交付红线

任何画出来的原理图，端给用户之前三关全过，缺一关不许端（分岛/成对支路的裁决细则与
逐条检查清单见 `boardwise-draw` skill）：

1. **轻量自审（替代旧「`ok=True` 一票否决」）**：不拿内部模型 `ok=False` 卡死出图；
   但电气事实明显错、或几何上已见大回环/碎折线/器件摆太远的粗稿不端给用户，先调紧凑座位/直连重画。
2. **连通回验**：画完对照源网表逐脚核对连通——任何一脚不通（电阻只接一边、
   栅极悬同类）整张判废。
3. **视觉自审**：渲染成图后自己用视觉看一遍，逐个岛说清「这是什么、怎么接的、
   和网表对不对得上」；说不清就回去改，不端。

配套硬规矩：地/电源网（GND/PGND/HVDC/SEC_12V 等）一律**旗标**，禁网络标签；
**一个旗标可汇聚多个就近引脚**（岳 2026-10-20 裁定，黄金板常态），但不拉全板母线；
网络标签只许跨岛信号边界。图纸标题栏是禁地，岛打包必须避开。

「什么叫读得懂」的对照规格在 [`docs/schematic-style-spec.md`](docs/schematic-style-spec.md)
（521/522 黄金板解剖提炼，S-01…S-21），视觉自审逐条对照它核。

## 子代理纪律

并行子代理是这台机器上最大的 CPU 来源：三个子代理各开 4 个 xdist worker 再叠加探针/变异
重跑，旗舰机直接被铺满。四条规矩，**机器侧已经拦住了**（`tests/conftest.py` →
`tests/_process_guards.py`，机制地图见 `docs/testing-doctrine.md`）——下面写的是为什么，
不是唯一防线：

1. **单全量**：一次只跑一轮全量 pytest。要并发并发别的，别并发全量（整机槽只有 2）。
2. **探针/脚本单进程**：一次性探针、变异、测量脚本不许 multiprocessing / 线程池 fan-out；
   非并发不可时，子进程数 < 4 且总时长 < 30 秒。
3. **长命令带超时**：前台命令给 timeout，后台任务标 timeout，别让一条挂死的命令把机器占住。
4. **交卷前清理自己起的子进程**：daemon、watcher、后台 pytest 一律收干净。

机器侧实际拦的是：pytest 进程降到 BELOW_NORMAL 优先级、整机全量并发槽 = 2（拿不到就排队并
打印提示）、`-n auto` / `-n >6` 直接拒绝（`-n 0` 与 `-n 6` 放行，单 run 上限 6）、
OMP/MKL/OpenBLAS/NumExpr 线程数封顶 1；`BOARDWISE_NO_TEST_GUARDS=1` 一次全关。
保密是另外四道闸（暂存区正文 / 提交说明 / 发布件 / 推出前 diff+message），见同一份地图。

## 开发运行边界

不得以减少必要审查、测试或验收来省额度；只减少重复上下文、无效调用和范围漂移。
以下预算是停止线，不是目标值；平台硬限制优先于本节。AGENTS.md 只能要求代理自停与汇报，
不能代替运行时对步数、时间和 token 的硬截断。

1. **角色边界**
   - 主代理负责规划、派单、关键 diff 审查、失败证据复核和独立验收。
   - 实现、机械修改、重复读取和报告整理优先交给子代理。
   - 主代理不得连续亲自开发；为独立复验而执行的窄读、测试和变异检查不属于连续开发。
2. **小批与停止线**
   - 一批只含一个缺口、一个文件域和一个完成条件。非 swarm 小批默认串行、并行最多两个互不重叠的文件域；**swarm 蜂群写代码并发不受“2 个”上限约束**（并发规模由主代理按机器 CPU/内存预算控制，文件域不交叠由 swarm 账本 `claim` 机器拦截；L2/L3 测试、全量与真机仍按级别授权与全局互斥锁串行）。
   - 挖洞与修复分批：挖洞只提交可复现问题，不得顺手转实施。
   - 主代理每批最多 60 个模型步骤；子代理最多 40 步或 30 分钟，先到先停。
   - **岳 2026-12-26 裁（swarm 额度与阶段派单授权）**：swarm 子代理数量与模型额度不设人为小上限，由主代理按任务与机器负载自主调度；单任务仍须写清完成条件与停止线。岳已批准「建立目标，按阶段完成」，授权主代理在已确认路线内自主派发子代理推进各阶段任务（子代理数量与模型额度不限，按机器 CPU/内存与测试/真机互斥约束调度），不必每小批再回来问要不要派子代理。当前阶段一 `draw-gen-s1`（`G01∥G02∥GOV1 → G03 → G04∥G05`，批次证据目录 `docs/verification/draw-gen-s1/`，路径写行内代码）已获授权；G01–G05 只产出研究、流程、模板、评测合同与离线验证脚本，不授权改 `src/`/引擎，后续引擎缺口仍按 §0.3 三步单批报批。bridge/真机写仍须逐任务点名目标、`allow_bridge=true`、`bridge-real` 全局锁与 R1–R3（默认只碰 V4 `test v4`，且不得干扰岳正在使用的立创会话）；L3 全量与 push 远端仍按原纪律逐次经岳批准，机器侧 CPU/全量/真机保护条款不变。
   - 平台可读 usage 时，每批派生日志量（input+output+cacheRead+cacheWrite，非账单）软上限 3000 万。
   - 接近上限必须交回：已完成内容、真实测试读数、剩余问题、下一步最小动作；不得扩项续命。
3. **上下文纪律**
   - 先 grep/glob 定位，再读窄区间；默认每次不超过 300 行，超出须说明具体证据缺口。
   - 文件未变且证据仍在，不重复读取；不得反复整读 cli.py、TASKMAP、长报告或旧日志。
   - 长日志放 `.tmp_<批号>/` 或 `evidence/<批号>/`；主代理只读汇总、失败项、hash、测试计数和证据路径。
   - 子代理结论最多 2000 字；详细日志落文件。使用完成通知，不轮询代理状态。
   - 独立批次优先新会话；需要清理上下文时明确告知，不得自称已清理实际未清理的上下文。
4. **派单与异常停止**
   - **派单必须写全六节，不许写短派单**（岳 2026-11-14 定，起因见本节末）。缺任何一节，子代理就只能
     猜上下文，产出的东西看着绿、其实空转：

     | 节 | 必须写的内容 |
     |---|---|
     | ① 前因后果 | 这批从哪来、上一个批号卡在哪一句、原始拒因原文、为什么现在做这件事。**不是"已实测，不用你重新论证"就够** |
     | ② 当前树状态 | HEAD、工作树是混合未提交还是干净、哪些未提交改动是别人的、哪几处 hunk 是本批的因果项（可贴代码） |
     | ③ 文件域与禁触清单 | 唯一允许新建/修改的文件；**逐项列出**不许碰的目录与文件（他人未提交改动、证据目录、fixtures），以及为什么碰了会造成什么损坏 |
     | ④ 交付物与验收 | 要什么产物、断言要钉住什么、**并要求在指定变异下先红**（"测试通过"不等于覆盖了因果项） |
     | ⑤ 纪律与红线 | git 写、删除、`git restore`、改他人文件、调参数凑过、跑全量 pytest 等，逐条写死 |
     | ⑥ 预算与交卷格式 | 步数/时间上限；交卷必须带**实测读数原文**（命令 → 汇总行 → 差异），不许只写结论 |

   - 派单里必须写清"哪些断言在变异下仍然绿"的检验方式：子代理自报"测试都过了"不是验收，
     主代理必须自己跑一次变异复验；本次事故就是一个空转用例在变异下 3 passed。
   - 范围漂移、连续失败无新信息、无意义重复输出、超长参数或长时间无新证据，均为停止信号。
   - 不得通过增加子代理数量掩盖任务拆分问题。
   - 事故记录（2026-11-14，548K）：回归子代理派单只写了"背景已实测、不用重新论证"，结果三条用例
     全部钉在改动前就恒成立的值上，把因果 hunk 变异成 `if False:` 后仍然 3 passed——真缺口是
     **单脚标签网先预留**这一项，测试一条都没覆盖。

   - **Swarm 模式下六节填写硬补充**（“派单必须写全六节”的六节结构不变）：
     - ② 当前树状态写明任务 `worktree` 绝对路径、任务分支名、基线 `base_sha`（由 `tools/swarm_task.py claim` 产出）；
     - ③ 文件域即机器白名单（写进 `.boardwise-task.json` 的 `allowed`），与所有 active 任务零重叠；共享热文件（`TASKMAP`/`PROGRESS`/`handoff`/`roadmap`/`SCHEDULE`/`SKILL`/`AGENTS.md`）由 Integrator 单写者统一改，Worker 禁改（任务书显式指定唯一写者的批次除外，如 GOV1）；
     - ④ 验收必须包含 `python tools/swarm_task.py closeout` 返回 `ok=true`（账本转 `ready_for_integration`）与 commit SHA 区间；**有未提交尾差的交卷一律不算完成**；
     - ⑤ 写明只准用 `python tools/swarm_task.py run-tests` 跑 `allow_levels` 内测试级别（默认 L0/L1），真机命令只走 `lock-run --name bridge-real` 且任务须 `allow_bridge=true` 并遵守 R1–R3；禁止 push、禁止自行 merge 到 `main`、禁止 `--no-verify` 绕钩子。

5. **开工、续跑与停止交接（2026-11-14 固化，548J 复盘）**
   - **开工先证输入与基线**：真机符号 profile 未校准不得落图；先记当前 SHA-256、混合工作树归属和
     聚焦基线。实现开始前必须 `cp` 备份本批文件，不能指望事后用 git 恢复别人的未提交改动。
   - **不得另造生产子系统**：已有 build/route/flag/text/page-anchor 必须优先复用。任务书未证明旧链
     不能消费并明确批准架构前，禁止新增第二套 builder、路由器、旗位器或页锚来绕开局部缺口。
   - **token 不限额 ≠ 步数/时间/范围不限额**。`resume` 只能携带新证据、同一文件域和同一完成条件；
     不得因"再试一个参数/最后一处"连续续跑。相同硬拒或视觉拒因连续两轮无新证据、超预算、需要
     扩页框/放宽阈值/另起一套算法才能继续时，立即停止并交接，不拿下一轮修补当进展。
   - **测试不得被代理做成表面绿**：不得删改宽既有断言、用错误 helper、skip/xfail 遮缺口、扩大页框或
     以自写宽松检查替代生产尺。开发期只跑任务书点名的聚焦测试；全量、真机、git、移动/删除文件
     都必须有明确授权。交卷时有本批未解决红项或没有渲染，不得写"完成"；其他线红项按归属披露，不陪跑、不掩藏。
   - **主代理验收不可转述**：关键 diff 亲看、独立变异先红后 cp+SHA-256 恢复、渲染亲眼目检。
     合成图未过视觉，不得接真实模块或真机；任一验收缺失都只能交"停止/未验收"，不能交"通过"。
   - **停止交接也是交付**：写当前 hash、真实红绿、视觉结论、未做项、混合工作树风险、证据路径和
     下一步最小动作；停自己起的进程并核对 daemon 没被自动重拉。不得以长时间尝试代替交接，更不得擅自清理工作树或提交主仓 git（本任务 worktree 白名单内按规 commit 除外）。

6. **工具与测试**
   - 不主动使用 workflow；用户明确要求时参数不得超过 32KB，不得包含占位字段、重复片段或原始测试日志。一次无效后改普通子代理，不盲目重试。
   - 按上文「测试成本与全量闸」选 L0–L3。环境修复后定向复测，禁止代理自行追加全量。
   - 按选定级别报告实测范围、跳过项、未做项和风险。保密、真机身份、写入授权及 git 纪律不变。
7. **交卷报告**
   - 报告主代理步骤数、子代理数量及各自实际完成内容。
   - 报告关键证据、实际测试命令与结果，以及范围漂移、重复重试、超长参数和预算接近情况。
   - 平台提供 usage 时附 input/output/cacheRead/cacheWrite；没有则只报可观察的步骤和工具计数。

## Swarm 蜂群与文档维护硬约束（岳 2026-12-22 定）

为并发蜂群推进立的机器流程；细则在 [`docs/testing-doctrine.md`](docs/testing-doctrine.md) 与
[`docs/workspace-conventions.md`](docs/workspace-conventions.md)，由 `tools/check_git_governance.py`、
`tools/swarm_task.py`、`.githooks/pre-commit` 和 `tests/test_agent_governance.py` 强制，不靠口头自觉：

1. **角色与单写者**：只有主代理 / 唯一 Integrator 把任务分支合入 `main`、更新 `TASKMAP.md`/`PROGRESS.md`/`handoff.md` 等共享台账、签发主仓令牌；Worker 只在自己的任务 worktree 分支改白名单文件、小批 commit。
2. **认领先于开工**：并行写任务必须先 `swarm_task.py claim` 登记非重叠文件白名单（冲突即拒）；账本、互斥锁和 pytest 全机槽统一放在主仓 `.boardwise_swarm/`（跨 worktree 同一物理路径，DSH 受限令牌可写），禁止用各 worktree 私有路径拆散全机锁。
3. **分级与真机硬闸**：Worker 默认只跑 L0 `quick` / L1 `focused`（`run-tests` 机器拦截超级别运行）；L3 `full` 须任务含 `L3` 权限并占 `l3-full` 全局锁（仍受 `release_check.py` 全量授权闸约束）；bridge/真机写必须 `lock-run --name bridge-real` 全局串行且 `allow_bridge=true`，R1–R3 与 V4 `test v4` 白名单（`test`/`test2` 老工程须显式放行）不变。
4. **证据随分支走**：跨 worktree 需保留与验收的报告/JSON 放**跟踪的** `docs/verification/<批号>/` 并列入任务 `allowed`；只写进 worktree 本地 gitignored `evidence/` 的读数合并分支时不会带进主仓。引用 `evidence/outputs/.tmp` 本地产物一律写行内代码路径，不写 Markdown 链接（GitHub 上是死链）。
5. **文档单一事实源（反沉积）**：批号状态只写 `TASKMAP` 一行索引（由 Integrator 写），批次过程与读数只写该批任务书或 `docs/verification/<批号>/`；长期手册（`draw.md` 等）原位更新当前事实正文、不叠日期补丁段，大段历史原文移 `docs/archive/` 跟踪归档。测试禁止新增跨 ≥3 个 md 的齐刷文案循环、禁止给现行 `handoff`/`roadmap` 加新字面量钉、禁止正向钉“混合未提交/未 commit”——元测试棘轮只减不增（`tests/test_agent_governance.py`）。

## 给 clone 本仓库的 AI（入口指引，不是第五条红线）

- 审查 SOP 的权威文件是
  [`.agents/skills/boardwise/SKILL.md`](.agents/skills/boardwise/SKILL.md)
  （[`.kimi-code/skills/boardwise/SKILL.md`](.kimi-code/skills/boardwise/SKILL.md) 是它的同步
  副本，两份逐字节相同，由 `tests/test_doc_claims.py` 盯着）：
  **仓库内文件，clone 下来直接读，零安装**。要审板子先读它。
- 你的 harness 若有用户级 skill 目录：把这份文件复制成
  `<你的用户级 skills>/boardwise/SKILL.md`（约定在哪你自己知道；已有一份异版先备份成
  `SKILL.md.bak-<年月日-时分秒>` 再覆盖，别覆盖已经存在的同名备份），复制完用你自己发现 skill 的方式确认它在场。
- 手上只有 exe、没有仓库：`boardwise install-skill`（Kimi Code / Claude Code 两处）或
  `boardwise install-skill --agent`——后者打印一段引导指令，粘给你在用的 AI，它自己装。
- **DeepSeek Harness（dsh）读工作区里的 SOP**：它扫 `<工作区>/.agents/skills`，所以把本仓库当
  工作区打开是**零安装**的——仓库自带 `.agents/skills/boardwise/SKILL.md`（与 kimi 路径那份逐字节
  相同，`tests/test_doc_claims.py` 盯着同步），`AGENTS.md` 也已指向 `docs/roadmap.md` /
  `docs/product-boundary.md` / `tasks/TASKMAP.md`。**别的工作区要显式装**：在目标工作区根目录跑
  `boardwise install-skill --harness dsh`，它把 SKILL.md 和 `references/` 写到
  `.agents/skills/boardwise/`——同一份再说一次是 `already current`（不重写），原有的异版先备份成
  `SKILL.md.bak-<年月日-时分秒>` 再覆盖。默认 `--harness all` 只装 Kimi Code / Claude Code 两处
  用户级目录，**不写任何工作区**。
