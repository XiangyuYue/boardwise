# 646 对账：待修洞 ↔ 当前 HEAD 是否还成立（wave 30）

## ① 前因后果

用户 2026-11-28 22:02 的原话：**「现在分支线还有哪些洞没有去清理掉，还有哪一些没有开挖的，都告诉我。然后已经修过了几批，你重新派一批子 agent 去把它们搞清楚。希望修完这一轮之后，AI 画原理图的能力能更强一些」**。

背景：645 收口时台账是 **367 条累计 / 已修 249 / 待修 118**（623–645 二十三批）。但修复线在 16:27 之后又落了四笔，把 634B、635B、631A、630A 的一批洞修掉了；台账的「待修」清单**已经不再等于 HEAD 的事实**。这批的任务不是再挖新洞，而是：

1. 把各自缝内的**每一条待修洞**对 HEAD 判一次：`FIXED` / `STILL` / `CHANGED` / `GONE` / `UNVERIFIED`；
2. 标出每条洞对「**AI 画出一张工程师认得的原理图**」的边际影响（这是用户这轮最关心的排序）；
3. 列出缝内**从没被挖过**的面（零测试 / 零引用 / 只有申明没有读者），作为下一批开挖候选。

不要求逐条重新推导洞的根因——只要求「现在还在不在」有读数、有证据。

## ② 当前树状态

- HEAD = `7183955`（2026-11-28 19:19:15，`feat(power-entry): judge a branch's rating against the contract's bus (631A-03, 630A-01)`）。
- `git log 5e381f6..HEAD` 恰好四笔（都已核父链与文件面）：

| 提交 | 时间 | 主题 | 声称修掉 |
|---|---|---|---|
| `6920058` | 17:5x | changeplan：两半互校 | 634B-05…-13、635B-02/-03/-04/-05 |
| `8f8bd08` | 18:5x | edit：重画线的网比对；634B-10 旗规则收窄 | 635B-01/-06/-07 |
| `decb728` | 19:0x | values：复合 Value 字段读数量 | 631A-04 |
| `7183955` | 19:19 | power-entry：支路额定对母线判据 | 631A-03、630A-01 |

- **工作树仍是混合脏树**（别人的在途 621/634 系列）：`M src/boardwise/__init__.py`、`M core/measure.py`、`M engines/router.py`、`M parsers/{eprj3,epro2_model,epru}.py`、`M rules/pcb/ipc.py`，以及 `M tests/...` 十余个（含 `test_540_cli_draw.py` 的模块数 165→173）。**你跑测试时踩到这些文件要在报告里披露。**
- 本批关心的四个文件 **干净 = HEAD**：`core/presentationspec.py`、`engines/pagecompiler.py`、`core/pageframe.py`、`core/changeplan.py`（`git status` 全空）。
- **645 的红项还在**：`tests/test_548j_service_groups.py::test_a_positional_spec_keeps_every_old_position` 在 HEAD 仍 `AssertionError`（主代理 22:05 复跑，`presentationspec.py` 自 `a892052` 未再动）。这是既有红，**不是本批要修的**，但如果你域的读数撞上它，按既存红披露，不陪跑。

## ③ 文件域与禁触清单

| | 646-A（页/布局/可读性） | 646-B（语义/值/文法/摆放） |
|---|---|---|
| 覆盖批次 | 631（A+B）、633A、634A、636、637、638、645-B | 623、624、625、626、627、628、629、630、631A |
| 主要文件（只读） | `engines/pagecompiler.py`、`core/pageframe.py`、`engines/pagepacking.py`、`engines/archipelago.py`、`engines/readability.py`、`core/flaggroups.py`、`core/partvisibility.py` | `core/values.py`、`engines/grammar/*.py`、`engines/power_entry.py`、`engines/placement.py`、`engines/islandproposal.py`、`engines/intentproposer.py`、`rules/railratings.py` |
| 可写 | `outputs/hole646/a/`、`.tmp_hole646/a/` | `outputs/hole646/b/`、`.tmp_hole646/b/` |

**禁触**：任何 `src/` 与 `tests/` 写（本批**不做源码变异**）；`outputs/hole6xx` 其他目录；`evidence/`；`tests/fixtures/`；`docs/`、`tasks/TASKMAP.md`、`PROGRESS.md`；git 写（`add/commit/checkout/restore/stash/reset/clean`）；任何删除命令；真机 / bridge / daemon。

## ④ 交付物与验收

每缝三件：

**`outputs/hole646/<缝>/STATUS.md`**：一张表，覆盖你域内**每一条**待修洞（从 `outputs/hole6xx/TRIAGE.md` 与 `tasks/TASKMAP.md` 汇总，按批号逐条列，不许抽样）：

| 洞号 | 批次 | 严重度 | 判定 | 证据（命令/行号 → 读数） | 绘图影响（高/中/低 + 一句） |
|---|---|---|---|---|---|

判定词只有五个：`FIXED` / `STILL` / `CHANGED` / `GONE` / `UNVERIFIED`。

- `FIXED`：必须指出修它的提交（`git log -S`/`git blame`）+ 一条读数（旧版 vs HEAD，或新用例名 + 我复跑）。
- `STILL`：必须有一条可复跑的读数或代码行；不许只写「看起来没改」。
- `CHANGED`：洞名还对、但表现/射程变了——写清变在哪。
- `GONE`：洞的前提已不存在（代码被删/路径退役）——给出删它的提交。
- `UNVERIFIED`：你判断不了（要真机、要造大样本、超预算）——写清卡在哪，**不许猜**。

**`outputs/hole646/<缝>/UNDUG.md`**：你域内「从没被挖过」的面：

- 模块/函数级：零测试引用、零 src 引用的，逐个列出（用 `grep -rn "<name>" src tests | wc -l` 式的可复跑计数）；
- 语义级：有测试但没有「坏输入」面的（只测 happy path）；
- 每条给一句「挖它可能换来什么绘图能力」。

**`outputs/hole646/<缝>/summary.json`**：`{"seam":"a|b","baseline":"7183955","counts":{"FIXED":n,"STILL":n,"CHANGED":n,"GONE":n,"UNVERIFIED":n},"top5":[...]}`。

**验收硬要求**：

1. 表必须穷举你域内的**全部**待修洞（数量对不上台账的，要解释少了/多了哪几条）。
2. 至少**亲验 10 条** `STILL`/`FIXED`（每条一行命令），其余可标「台账引用」但要在证据列写明来源，不许冒充亲验。
3. 绘图影响排序必须给理由（例：标题栏 keep-out 没接线 → 页脚被表格盖住 → 工程师一眼判废；`pagepacking` 终止性 → 大页直接不出图）。

## ⑤ 纪律与红线

- 只判不修；`src/`、`tests/` 零写；本批**禁止源码变异**（工作树有他人未提交改动）。
- pytest 只跑聚焦文件、必带 `--basetemp=.tmp_pt_646a`（或 `646b`）、禁 `-n auto`、禁全量；单次最多 2 个文件。
- 探针单进程、放 `.tmp_hole646/<缝>/`；旧版用 `git show <父提交>:<路径>` 导出 + `importlib` 加载（模块名前缀保留 `boardwise.<pkg>`）。
- 零删除命令（含临时目录）；零 git 写；零真机。
- 遇到必须改 src 才能判的：停，写进 STATUS 的 `UNVERIFIED`。
- 报告里禁止把「测试绿」当成「洞已修」；也禁止把「台账说修了」当成 `FIXED`。

## ⑥ 预算与交卷格式

- 上限 **40 步 / 30 分钟**（这批要读多份 TRIAGE，比常规宽一档）；先到先停。
- 最终答复 ≤2000 字，五段：
  1. 一句话：你域内 `STILL/CHANGED` 还剩多少条、`FIXED` 多少条；
  2. `STILL` 清单（洞号 | 严重度 | 一句现状 | 绘图影响）；
  3. `FIXED` 清单（洞号 | 修它的提交）；
  4. `UNVERIFIED` 与原因；
  5. 你域内**最该先修的 5 条**（按绘图能力收益排序）+ 未开挖面 Top 3。
- 明细全放 `STATUS.md` / `UNDUG.md`，不塞进答复。
