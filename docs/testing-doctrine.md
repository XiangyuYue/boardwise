# 测试为什么没拦住 —— 161 挖洞的流程复盘（2026-10-12）

> 起因：岳问「随便一扫就 30 多个洞，开发测试流程是不是有问题」。本文是根因归类与
> 流程对策。实例编号见 `tasks/161-hole-triage.md`。

## 先说公道话

5000+ 测试不是没用——每批的变异抽验全被抓，套件证明的是「**没变**」。问题是我们要的
是「**没错**」。这两者之间的缝，就是 30 个洞全部的来路。按根因归类，六类：

## 模式 1：钉住现状 ≠ 钉住真相

Golden-master 钉值把代码当天的输出封为真理；代码错，错答案就进钉，之后套件一直在
证明「错得很稳定」。

实例：H1（ARC 顶点错位被钉成「解析结果」）、G1/G2（错误的最近对被钉成净空值）、
D4（永远匹配不上的正则钉在名单里）。

防线：
- 翻钉必须附「新值为何是真相」的**独立推导**（已在执行，此处明文固化）；只有
  「新值是新代码算出来的」的翻钉在收口时拒收。
- 承重计算配一把**独立 oracle**：暴力枚举对拍（162a 的 8+6 随机板）、双实现互证、
  手工算一个数。

## 模式 2：测试形状 ≠ 生产形状

测试 helper 绕过生产接线（`run_pcb_review` 不传 `model=`、fake client 的 doc.open
永远成功），测的是平行宇宙——生产路径里的真分支在测试里从未被执行。

实例：F 系列（131b/d/e/f 钉了一年 PCB 占位假值，生产却走原理图）、P1（lint --page
的 fake 不会演「doc.open 没切过去」）、163b 拿历史快照当活体证据。

防线：
- helper 必须走生产入口（169/170 已修完全部实例）；
- **反模式进架构测试**（grep 级禁令）：`run_pcb_review(path)` 不传 model、
  `_load_model(view="pcb")` 当 ctx.model 传；
- fake 必须能演宿主的失败模式（167 给 fake 补「doc.open 会移动焦点」就是样板）。

## 模式 3：静默分支

`except: continue`、`or ""`、找不到就回退——每个静默分支都是一条没人看的缝。

实例：166 的 runner 吞规则（59→57 不可复现）、F3 多板静默取 board[0]、F5 负压轨
被丢、P4 零文本节点报 clean、D2 EARTH 从所有域消失。

防线：**静默分支登记制**——要么发 note、要么注释明写「为何沉默是对的」并进登记清单，
meta-test 钉住清单（变动必过审）。169 的 rulesErrored 是正面样板。

## 模式 4：两把尺 / 两条路

同一件事两条代码路径，必然漂移；测试往往只压其中一条。

实例：165（单窗路径补了 confirm、--all 没有）、E3（搜索时避让、终检没有）、
G4（文档说向下、代码向上，测试钉的是代码）。

防线：能抽同一把尺就抽（168 的 `annotation_foreign_wire_contacts`，solver/replay
共用）；抽不了就加「两路对拍」测试。

## 模式 5：没有不变量/属性测试

最伤的全是**不变量**破坏：粗筛必须下界真值、报告声称 ⊆ 实际跑了、在线 ≡ 离线。
断言具体数值的测试看不到这类错，因为错数值也会老老实实等于它自己。

防线：给承重不变量配属性测试（随机合成 + 暴力 oracle），162a 已立样板。清单：
解析往返（parser 输出顶点 ∈ 原始记录）、粗筛下界、coverage 声称 ⊆ 实跑、
在线 ≡ 离线对拍、两视图一致性。

## 模式 6：真机 / 真数据断层

写≠激活、冷导出缺层、daemon 死了——只在真宿主上可见。

防线：发版真机冒烟清单（下）。

## 流程对策（可执行清单，自此版起生效）

1. **挖洞常态化**：每波功能落地后派一轮只读审计 swarm（六缝模板见 tasks/161 的
   派发记录）。一次 ~10 分钟，本轮 ROI：30 洞。
2. **探针转回归 + 翻钉给据**：红先行；翻钉附独立推导（模式 1）。
3. **承重不变量属性测试层**：按模式 5 的清单逐波补。
4. **测试形状反模式进架构测试**（模式 2）。
5. **静默分支登记制**（模式 3）。
6. **发版真机冒烟清单**（模式 6）：`bridge status` / 在线 checkup vs `--file` 对拍 /
   `update-connector` 验收话术 / `draw lint` test 工程各一次，全部只读。
7. **每版人读一份报告**：挑一块真板把报告从头读到尾（166 就是这么被抓到的——
   「声称完整但一栏是空」只有眼睛能抓）。

## 重编译类测试的缓存写法约定（647 立，2026-11-29）

全量墙时的主账是**同一输入被几十条用例重复编译**（647 实测：前 10 个重文件合计
4645s，共享化后 2246s，−51.7%）。新增重编译类测试（含跨平台、debug 场景）默认按
以下写法，不再把墙时线性推高：

1. **何时缓存**：纯编译/摆放/候选生成函数（`base._base`、`dc.compile`、
   `pc.compile_page`、`_seat_first_*` 等）被多条用例以**相同输入**调用时，在**测试文件内**
   建模块级缓存共享结果。不许把缓存塞进生产模块。
2. **键怎么取**：场景参数的可哈希表达（payload 文本、内容 sha256、场景名），
   不用对象 id。输入文档按内容哈希，不按 mtime。
3. **钩子身份闸**：被 monkeypatch 替换的函数（spy、stub、补丁 preflight 等）必须
   **直连真函数、不答缓存**——按「原函数身份」（`is` 比较）设闸，否则把测量本身掏空。
4. **防串扰**：返回对象可能被用例修改时，出口一律 `copy.deepcopy`（成本 ≪ 重编译）；
   或用 pickle/sha256 证明全链路不可变。validator 类改输入的用例只缓存不可变的输入构造。
   热态副作用（如 ctx.topology 被烤热）要还原到「新建」语义。
5. **不许缓存的**：确定性用例（两次全新计算互比）、被 spy 观察的 pass、每个场景只有
   一个调用者的编译（无共享空间）——这些写清理由，不硬上。
6. **验收口径**：改造前后收集数一致、断言与场景零删改、无 skip/xfail；
   记录前后墙时与共享点清单；连续 3 遍无污染探针。

参考实现：`tests/test_548d_panel_seat_first.py`、`test_548d_service_consumers.py`、
`test_543g_second_topology.py`、`test_145a_walls.py`、`test_548p142_joint_channel_candidates.py`。
全量验收时以 `--durations=50 --junitxml` 的前后对照为准，不靠感觉。

## 发布闸

**普通补丁默认 L2。环境修复只复测失败项和关联用例。** 2026-12-14 起，先核对候选与上一版的差异，
列出受影响的行为、调用方、依赖和交付件，再确定验证级别。发布节奏仍按议题闭环，同日原则上只发一版
（致命热修除外）。何时发布由岳决定。发布授权、全量授权、真机写入授权分别确认。

| 级别与入口 | 何时用 | 验证内容 | 建议耗时 |
| --- | --- | --- | --- |
| L0 `quick` | 局部编辑 | 点名直接用例，按需检查语法或类型 | 30 秒 |
| L1 `focused` | 开发批次、排错、修复 | 相关文件或节点、调用方合同、差分、变异和点名组件 | 1–3 分钟 |
| L2 `release` | 常规补丁 | 上一版至候选的变更审查、针对性回归、版本、受影响组件和下列发布件验收 | 5–10 分钟 |
| L3 `full` | 大版本、重大共享模型或架构变更、阶段集成 | 明确授权后跑完整 Python、Connector、DSH、Rust，发布时另做适用的专项验收 | 单独排期 |

耗时是汇报和调整安排的参考。超出时说明剩余范围与预计时间，禁止靠删断言、加 worker 或跳过失败项赶时间。
风险取决于实际行为。补丁触及全局合同且无法界定影响面时，说明为什么需要 L3，等岳决定。普通补丁无需先取得 L3 绿色记录。

### 按变更选择范围

| 触及的行为 | 随候选验证 |
| --- | --- |
| 文档、SOP、安装 | 相关文档声明、两份 SOP 字节一致、安装引用与打包清单 |
| DSH 适配、CLI 参数 | CLI/插件同步、`--component dsh`、包导入，涉及注册时用新会话验证 |
| 审查规则 | 相关规则、真实输入差分、报告及消费方 |
| 绘制算法 | 受影响的几何和网表回归、渲染与视觉自审，保留绘图交付三关 |
| Bridge、Connector、宿主行为 | 动作合同、`--component connector`、受影响的真机路径 |
| 共享解析器、模型或 Rust | 按调用图列派生合同，覆盖受影响的网表、摘要、报告、跨视图与 CBB，按需 `--component rust` 或 L3 |

每波功能开发仍做缺陷审查。发布时核对自上一版以来的差异与审查记录，重大变更沿用 `tasks/161` 的六缝审计。
发现问题要修复或由岳明确接受并在发布说明中披露。真机只在相关行为需要时做，先 `bridge status`，再 `doc.list`
逐字确认获准的 V4 测试工程 `test v4`（或任务显式放行的测试工程）及页面身份。按影响面选在线 checkup 与 `--file` 对拍、`draw lint` 或新动作实测。
缺宿主或连接时报告未覆盖的行为，禁止拿离线测试或重复全量代替。写入仍须另行授权。

### 从失败恢复

1. 在原候选目录执行 `report`。保留原始退出码、失败节点、跳过项、执行过的组件和未执行步骤。
   先对照代码与基线区分环境缺项、既有失败、偶发失败、本次回归和原因未知。不能仅凭失败数量判定环境问题。
2. 缺输入时一次核对同组依赖，在当前候选修复路径、工具、字节或本地证据。预检失败不消耗全量次数。
   例如 0.6.7 的文档用例按顺序检查文件，首个缺件会挡住后面的缺件，预检应把整组列出来。
3. 运行 `retry-failed <原轮次>`，可追加关联节点或文件。只执行这些 pytest 目标，使用 `-n 0` 和独立临时目录。
   没有有效失败节点就停止，禁止空参数、`--lf` 或笼统的 `tests/` 回落到全量。组件失败或未运行时，
   单独 `focused --component <组件>` 补验。偶发失败先小范围复现，无新证据不循环重试。
4. 已验证且相关源码、输入、依赖和环境未变的部分可以引用原记录。局部代码修复扩到受影响的调用方。
   原轮次和复测分别报告，例如「L3 原有 3 项失败，补齐输入后 L1 复测 3 项通过」。**聚焦通过不得改写为全量通过**。
   L2 所需项已覆盖且无未决风险时，按 L2 交付。仍有产品回归、未知原因、必要项缺失或 L3 未通过时，
   报告影响、缺口和可选处理，交岳决定是否接受例外。不得自行降低已选级别。
5. **同一版本第二次及以后全量须岳逐次明确批准**。先给上轮证据、聚焦不足的理由和时间成本。
   只在获批后传 `full --approve-repeat <上次全量轮次>`，旧轮次不能再次使用。启动后中断也计次。
   不得换目录、改版本或清记录绕过限制。原目录不可用时先核对交接记录。

### 执行入口与记录

在候选仓库根目录运行。下面各行是独立示例，按实际范围选择，最后一行的轮次取自 `report`。

```powershell
.venv/Scripts/python.exe tools/release_check.py report
.venv/Scripts/python.exe tools/release_check.py preflight tests/test_doc_claims.py
.venv/Scripts/python.exe tools/release_check.py quick tests/test_doc_claims.py::test_skill_md_stays_within_its_line_budget
.venv/Scripts/python.exe tools/release_check.py focused tests/test_release_check.py
.venv/Scripts/python.exe tools/release_check.py release tests/test_dsh_plugin_sync.py --component dsh
.venv/Scripts/python.exe tools/release_check.py retry-failed full-001
```

- `preflight` 不运行测试。无参数时检查 L3 已知依赖，点名后只查相关条件。每次执行前自动预检，
  覆盖已知 Git/工具、候选解释器、本地输入和字节合同，无法预知全部运行期依赖。预检不自动安装或修改输入。
- `quick`、`focused`、`release` 须点名范围。`release` 增查版本和仓库容器合同。`--component` 可重复，
  Connector 跑测试和类型检查，DSH 跑类型检查、测试和构建，Rust 跑 fmt、clippy 和 workspace 测试。
  组件构建可能重写生成物，须使用已核对的候选。遇失败先停，`result.json` 中 `steps` 才是实际执行项。
- `full` 只在明确授权后执行。pytest 直接选仓库根或 `tests/` 时，入口守卫引导使用 `full`。
  L3 使用 `-n 6 --dist loadfile`，保存 `--durations=50 --durations-min=1.0` 与 `.tmp_perf_pytest/` 下的 JUnit。
- 各轮写入本地 `.tmp_release_checks/v<版本>/<轮次>/`。`start.json` 记录版本、选定范围、运行环境及源码摘要，
  `nodes.json` 记录 pytest 失败节点和计数，`result.json` 记录耗时、步骤、退出码和复测来源。摘要只用于辅助比较，
  不覆盖本地 evidence、outputs 等全部输入。全量次数按当前工作区和版本保留，修环境或改源码都不会重置。
  `--approve-repeat` 核对轮次，授权本身由执行人核实。这些记录只留本地，公开说明不得包含私有路径或材料。

### 每次公开发布的必要检查

`release` 的退出码只表示所选自动步骤的结果。发布前还要核对候选差异、版本和实际打包内容，重建变更的发布件，
验证 exe/connector/dsh 三件套完整性、内嵌版本、隔离端口 exe 启动与状态、install-skill 同步和适用的专项验收。
保密四道闸继续执行，最终附件与公开说明可用 `release --asset <文件>` 逐项追加扫描并记 SHA-256，
确认实际扫描覆盖所有成品。取得发布授权后再发布，逐项核对远端 digest。入口不执行 git 写入、安装、上机或发布。

**版本号纪律（岳 2026-11-06 修订）**：daemon 与 connector 只要求 **major.minor 系列同步**，
补丁号各自独立。connector 无改动时不因 daemon 的补丁发布而升号；进入新系列（如 0.6.x →
0.7.0）时，connector 即使无改动也必须同步升号。`src/boardwise/__init__.py` / `pyproject.toml`
仍与 daemon 外部版本同号，`connector/package.json` / `extension.json` 与 connector 自身补丁同号。
doctor 和审查报告按同系列判定 `compatible`，不把补丁差当作失效；较新的动作仍以能力探测为准，
旧补丁缺少动作时明确 `UNKNOWN_ACTION`。DSH 插件与 boardwise 外部版本的同号策略不受本条影响。

## 进程闸与保密闸的地图（193 立，2026-10-17）

规矩写在文档里只是提醒，闸要装在进程和命令自己走的路上。193 把两件事变成机器拦截：CPU
（三个子代理各 4 worker 铺满机器）和保密（186 漏掉的 docstring / 提交说明 / 发布件）。

**进程闸**——`tests/_process_guards.py`，由 `tests/conftest.py` 接到
`pytest_load_initial_conftests` 与 `pytest_configure` 两端，对**任何一次** pytest 调用生效
（含没读过规矩的人直接调用）。四个机制全部 fail-open（闸自己坏了不许把测试搞死）：

| 机制 | 行为 | 逃逸 |
| --- | --- | --- |
| 降优先级 | Windows `BELOW_NORMAL_PRIORITY_CLASS`，POSIX `nice 10`；xdist worker 继承 | `BOARDWISE_NO_TEST_GUARDS=1` |
| 整机并发槽 = 2 | 只对**完整套件**生效（带文件名/节点/`-k` 的范围运行不占槽）；`msvcrt.locking` / `fcntl.lockf` 锁 `<BOARDWISE_HOME>/pytest-slots` 的两个字节段；拿不到就排队并打印一行，锁随进程死释放。**减法类选项照占槽**（S3#5）：`-m/--markexpr`、`--lf/--ff/--deselect/--ignore`、`--collect-only` 都不是「范围运行」——它们把整套减一点，CPU 账没变 | 同上 |
| worker 上限 = 6 | `-n auto` / `-n logical` / `-n >6` → `pytest.exit` 使用错误退出；`-n 0`、`-n 6` 放行，`-n auto --maxprocesses=6` 放行（上限才是要点）。号码按 xdist 的读法读（`int(v,10)`）：`-n +8`、`--numprocesses=+8`、`-n 08` 都是 8（S3#4，xdist 本来就这么解） | 同上 |
| 线程库封顶 | `OMP/MKL/OPENBLAS/NUMEXPR_NUM_THREADS=1`（`setdefault`，不覆盖显式设置） | 同上 |

总闸 `BOARDWISE_NO_TEST_GUARDS=1` 关的是**四项全部**（S3#7：降优先级与线程封顶原本跑在总闸
之前，文档说「全关」而代码只关了两项）；它放在 `apply_guards` 最前面读。

测试在 `tests/test_193_process_guards.py`，全部用真 pytest 子进程验证（槽排队、拒绝 `-n auto` 与
`-n +8`、范围运行不占槽、减法类选项占槽、槽文件坏掉 fail-open、线程封顶、优先级读回、总闸把
四项一起关掉）。

**保密四道闸**——`tools/check_repo_hygiene.py`（词表 `.sensitive-words`，本机私有、gitignored，
不在场即关闸）。一道比一道靠外：

| 闸 | 模式 | 管什么 | 装在哪 |
| --- | --- | --- | --- |
| 1 容器 + 暂存区正文 | （默认）/ `--staged` | 跟踪文件里的工程容器与敏感词；`--staged` 读**索引**而非工作树 | `.githooks/pre-commit` |
| 2 提交说明 | `--message <file\|->` | commit message（186 的漏点之一：它既不在工作树也不算 `git add` 的内容） | `.githooks/commit-msg` |
| 3 发布件 | `--assets <file...\|->` | 任意文件原始字节；`.exe/.dll/.pyd` 另叠 PyInstaller **zlib 压缩流**扫描（`packaging/check_exe_secrets.py` 逐流解压后扫；**只有解压到 `eof` 的流才算数**——截断的假头曾把其后的真流全吞掉，S3#3） | `packaging/build_exe.py` 构建后**自动**跑；命中 exit 1 |
| 4 推出前 | 钩子组合 2+3 | `git push` 前扫 outgoing 提交的 message + `git diff`（>100 提交只扫 message 并打印提示）；**范围解析不出来 = 拒绝推送**（S3#1：`rev-list --count` 失败曾被 `\|\| echo 0` 吞成「0 个提交」，两个扫描都没跑还 exit 0） | `.githooks/pre-push` |

**读不到 ≠ 干净**（S3#2）：`--message` / `--assets` 的输入打不开是 **exit 1**，不是打一行继续——
闸读不到自己的输入时「0 命中」与「干净」长得一样；`--assets` 还会印 `已扫/给了` 的文件数并把
读不到的逐个点名。这条与词表无关，所以在取词表之前判。

钩子不再是 `.git/hooks` 里的裸拷贝：`scripts/install-hooks.bat`（Windows）与
`scripts/install-hooks.sh`（POSIX：另做 `chmod +x`）设 `git config core.hooksPath .githooks`
（幂等；旧裸 pre-commit 判等价后进回收站）。三个阶段都
**fail-closed**：找不到 python 或工具文件就拒绝提交/推送，不许静默放过。命中报告只印
「敏感词表第 N 条」，从不回显词本身。**索引里的钩子必须是 `100755`**（S3#6）：POSIX git 只跑
可执行的钩子，而 `100644` 会让它**一声不响**地跳过；Git for Windows 不看这一位，所以这个洞在
本机永远看不见（`git update-index --chmod=+x` 是修法，`tests/test_193_secrecy_hooks.py` 钉住）。
## Swarm 测试分级、全局槽位与文档维护棘轮（2026-12-22，岳批准）

为 agent swarm 并发开发配套的测试与文档机器闸；实现位于 `tools/swarm_task.py`、`tools/check_git_governance.py`、`tests/_process_guards.py` 与 `tests/test_agent_governance.py`。

### 任务内受控测试入口与级别权限

Worker 在任务 worktree 内运行测试统一走（示例）：

```bash
python tools/swarm_task.py run-tests --mode focused tests/test_agent_governance.py
python tools/swarm_task.py run-tests --mode quick tests/test_agent_governance.py -k slot
```

- `quick`→L0、`focused`/`retry-failed`→L1、`release`→L2、`full`→L3。任务清单 `.boardwise-task.json` 的 `allow_levels` 默认 `["L0","L1"]`：Worker 直接跑 `release`/`full` 会被 `run-tests` 拒绝（退出码 2）且根本不 spawn pytest；`L2`/`L3` 只在 Integrator 任务或显式授权任务中放开。
- `run-tests` 底层仍调 `tools/release_check.py`（复用同一测试闸，不另起测试器）：脚本路径取任务 worktree 内的 `tools/release_check.py`（其 `ROOT` 即本 worktree），解释器取任务清单的 `test_python`（claim 时记录的主仓 `.venv` Python），因此 worktree 无需自建 `.venv` 即可跑测试。
- `run-tests` 强制给子进程设 `PYTHONPATH=<worktree>/src`、`BOARDWISE_NO_AUTO_DAEMON=1`、`TEMP`/`TMP=<worktree>/.tmp_swarm_tmp`（已 gitignore），并**移除 `BOARDWISE_HOME`** 后显式设 `BOARDWISE_TEST_SLOT_DIR=<共享槽目录>`。
- `full` 除须 `allow_levels` 含 `L3` 外，还会在进入 `release_check.py` 前占用 `l3-full` 全局命名互斥锁，且原样受 `release_check.py` 的全量轮次与 `--approve-repeat` 批准纪律约束。

### 跨 worktree 共享的 pytest 全机并发槽（修复 DSH 下 fail-open）

`tests/_process_guards.py` 的 `slot_file()` 解析优先级：

1. `BOARDWISE_HOME` 目录下的 `pytest-slots`（调用方/测试显式覆盖最高优先：例如 `test_193` 的 `test_broken_slot_file_fails_open` 故意注入坏路径测 fail-open，不能被父进程继承的槽目录变量掩盖）；
2. `BOARDWISE_TEST_SLOT_DIR` 目录下的 `pytest-slots`（swarm `run-tests` 在已移除 `BOARDWISE_HOME` 的直接子进程环境中设置，所有 worktree 因此锁同一文件）；
3. **`DSH_SHELL` 环境变量存在时**：`<主仓根>/.boardwise_swarm/slots/pytest-slots`。原因（2026-12-22 实测）：DSH `pwsh` 子进程在受限令牌下写 `C:\Users\<user>\.boardwise` 报 WinError 5，导致默认槽文件 `_try_lock` **fail-open 静默丢失全机 2 槽限制**；而若按 handoff 旧建议给每个 worktree 设各自的 `BOARDWISE_HOME=<该 worktree 内路径>`，又会把全机槽拆成每 worktree 2 槽。统一落主仓 `.boardwise_swarm/slots` 同时满足“受限令牌可写”与“跨所有 worktree 同一物理锁文件”。主仓根通过 `.git` 指针（`gitdir: .../.git/worktrees/<name>`）纯路径解析，无需起 git 子进程。
4. 非 DSH 普通终端维持 `~/.boardwise/pytest-slots` 不变。

全机全量并发槽仍保持 2、单 run worker 上限 6、BELOW_NORMAL 优先级与 BLAS 线程封顶 1 不变；蜂群并发放宽的是“写代码的文件域”，不是共享硬件与测试槽的并发上限。

### 命名互斥锁与真机执行串行

`python tools/swarm_task.py lock-run --name <锁名> --timeout-seconds N -- <命令>` 在主仓 `.boardwise_swarm/locks/<锁名>.lock` 上持跨进程文件锁运行子命令，进程退出或崩溃锁自动释放；等锁超时返回退出码 3 且不执行命令。

- `bridge-real`：真机 / bridge 写命令专用全局串行锁。任务清单存在时要求 `allow_bridge=true`（在 `claim` 时由主代理按岳点名 `test v4` 或显式放行工程的授权设置），否则直接拒绝退出码 2；执行时仍须遵守 R1–R3、`doc.list` 逐字焦点核验与 `BOARDWISE_WRITE_PROJECTS`。
- `l3-full`：全量测试串行锁（任务须含 `L3`）。
- `integration`：Integrator 合入 `main` 或跑批次合并验证时的串行锁（任意集成 worktree/主仓共用同一把锁）。

### 文档维护单一事实源与测试元棘轮（`tests/test_agent_governance.py`）

- **SSOT 分工**：批号/一句话状态/证据指针只写 `tasks/TASKMAP.md` 对应行（由 Integrator 单写者更新）；批次过程、命令读数、三关与变异记录只写该批 `tasks/<批号>*.md` 或跟踪的 `docs/verification/<批号>/`；长期手册（`draw.md`、`bridge.md`、`review-sop.md` 等）**原位更新正文为当前事实**，禁止追加“某批补充”日期流水段；超过一屏的大段历史记录原文移入 `docs/archive/` 跟踪归档。
- **跨 worktree 证据可见性**：`evidence/`、`outputs/`、`.tmp_*` 都是 gitignored 目录，在每个 worktree 里各自独立存在，**不会随 git 分支合并到主仓**。需要随代码长期验收的证据 JSON/报告必须写进跟踪的 `docs/verification/<批号>/` 并列入该任务 `allowed` 白名单提交；本机大体量原始日志可留 worktree 本地 `evidence/`，由 Integrator 合并时按需挑选拷入主仓 `evidence/`。
- **本地产物引用写法**：引用 `evidence/`、`outputs/`、`.tmp_*` 本地产物时一律写**行内代码路径**（如 `` `evidence/548C/` ``），**禁止写成 Markdown 链接形式**——它们在 GitHub 与干净 clone 上是死链，且会导致同一测试在主仓有本地文件时绿、在新 worktree 红。
- **机器棘轮（AST 静态扫描，全部只减不增）**：
  1. 禁止新增或扩张“遍历 ≥3 个 `.md` 字面路径并 `assert <字面字符串> in`”的测试循环（现有基线按 `文件::函数` 冻结计数，新增函数/文件基线为 0）；
  2. 禁止在现行 `docs/handoff.md` / `docs/roadmap.md` 内容上新增任何字面字符串 `assert ... in` 钉（现有少量路由/边界字面钉冻结基线，允许删除不允许新增；新文案请钉任务书、`docs/verification` JSON 或 `docs/archive`）；
  3. 禁止新增正向断言含 `"工作树已是混合未提交"` / `"工作树是混合未提交"` / `"未 commit"` 的瞬时工作树状态钉（唯一历史条目也只许断言在 `archive` 变量上）；
  4. `handoff.md` 的 `## 当前状态` 标题全文件只能有 1 个且 ≤160 行，`roadmap.md` ≤320 行；`AGENTS.md` + 全部顶层 `docs/*.md` + 全部顶层 `tasks/*.md` 的普通相对 Markdown 链接在 `git ls-files` 跟踪口径下 **0 死链**；本地产物 Markdown 链接按逐文件基线棘轮只减不增（新文件 0 上限）；`draw.md`/`draw-agent-assets.md`/`draw-line.md`/`SCHEDULE.md`/`TASKMAP.md` 设行数防暴涨上限。
