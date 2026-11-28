# 636 绘制线挖洞第二十批（pagepacking 终止性 / archipelago 契约）

> 本批只**挖洞**，不修代码。任何 `src/` 改动都超出授权。

## ① 前因后果

### 这批从哪来
635 结单（9 条：高 2 / 中 4 / 低 3，`outputs/hole635/TRIAGE.md`）后按仓库既定方法选面：把
`src/boardwise/` 全部模块按 basename 去 `outputs/hole565…635` 与 `outputs/fix-verify` 里数引用
（探针 `.tmp_hole636/lead/refmatrix.py`）。实测 **173 个模块、23 个零引用**。零引用里最大的
一批是审查线的（`reviewfinalize`/`liveevidence`/`drc`/`evidence`/`reviewread`/`pcb_gate`/`datasheet`/
`catalog`/`commands/assembly`），另有 **7 个是别人未提交的新文件**
（`core/{boardjson,designjson,libraryjson,modeljson,rulejson,measuremath,reviewmath}.py`）；
绘制线真正没被碰过的是本批两缝：

| 缝 | 模块 | 规模 | 引用次数 | 为什么现在做 |
|---|---|---|---|---|
| A | `engines/pagepacking.py` | 527 L | **1** | 631B 留下一条**未定论**的存疑：「640×420 / 320×200 超满页搜索两次 **>110 s 被 kill**，『拒绝 / 静默丢模块 / 缩几何』仍未定论」。而这个模块自述「exhaustive **or truncated**, never best effort」，有 `max_nodes` 上界——**终止性到底由谁保证，从没量过** |
| B | `core/archipelago.py` | 373 L | **1** | 536 群岛契约的「电路读法」一半，被 `drawapply.py:1148`、`drawcompiler.py:20197-20206`/`24800-24807`、`islandcompile.py:525` 四处消费，**从无专缝** |

### 为什么这两条值得挖（而不是猜）
- A 的问题不是风格，是**工具会挂**。一个 `draw compile` 在超满页上跑 110 s 仍未返回，对一个
  交互式 CLI 就是失败；而「truncated 之后发生了什么」直接决定用户看到的是一句拒绝、一张少了
  模块的图、还是被缩过的图。三者里**只有一种是可接受的**，而现在没人知道是哪一种。
- B 的判据是**两份文档之间的事实**（presentation 的声明 vs plan 的盖章），没有解析器能决定；
  它一旦漏判，图会画出「岛在分组外」「卫星没接宿主」这种**语义错但几何全绿**的图，正是绘制线
  最贵的一类错。

## ② 当前树状态

- **HEAD**：`7bc9831 fix(islands): refuse an unjudged apply and make a re-apply a no-op (629B)`
- 工作树**混合未提交 81 项**，全部是**别的线**的：
  - 新增未跟踪：`src/boardwise/core/{boardjson,designjson,libraryjson,measuremath,modeljson,reviewmath,rulejson}.py`、`src/boardwise/rules/reviewmath.py`、`tasks/600_*.md`、`tasks/621*.md`、`docs/debug.log`
  - 已改：`parsers/{eprj3,epro2_model,epru}.py`、`engines/router.py`、`core/measure.py`、`rules/pcb/ipc.py`、`tests/_process_guards.py`、`tests/test_038*`、`tests/test_540*`、`docs/*`、`tasks/*`
  - **一项都不许碰、不许 `git add`、不许当成你的改动写进报告。**
- 本批被审文件（**只读**）：`src/boardwise/engines/pagepacking.py`、`src/boardwise/core/archipelago.py`，
  以及为回答「truncated 之后谁消费」需要读的 `src/boardwise/engines/pagecompiler.py`（2382-2510 附近）
  与 `src/boardwise/core/islands.py`（共享的 `validate_archipelago_structure`）。

## ③ 文件域与禁触清单

**636-A 只许新建**：`outputs/hole636/a/REPRO.md`、`outputs/hole636/a/holes.json`、`.tmp_hole636/a/**`
**636-B 只许新建**：`outputs/hole636/b/REPRO.md`、`outputs/hole636/b/holes.json`、`.tmp_hole636/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只挖洞。证明守卫缺失靠读源码 + 跑纯函数，不是去补守卫 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md`、`outputs/` 下非本缝目录 | 台账由主代理统一改；`tasks/draw-line.md`/`docs/handoff.md` 正被修复线重构 |
| `tests/fixtures/**`、`outputs/011e*`、`014_*`、`015b_*`、`016_*` | 既有夹具/证据，只读引用可以，写不行 |
| 那 7 个未跟踪的 `core/*json.py`（别人的在途工作） | 改了会撞坏另一条线的未提交工作 |
| 任何 git 写（`add`/`commit`/`checkout`/`restore`/`stash`/`push`） | 铁律 |
| 任何删除（`rm`/`unlink`/`Remove-Item`/直删目录） | 铁律，临时目录也不清 |
| 真机编辑器、bridge、daemon | **本批两缝全部离线** |
| `.tmp_hole634/`、`.tmp_hole635/`、`.tmp_hole636/lead/` | 主代理存档，只读引用 |

## ④ 交付物与验收

### 636-A（`pagepacking` 终止性，必须给出 631B 的定论）

必须回答，缺一条算没交卷：

1. **631B 的三选一**：页太小装不下全部 frame 时，`pack_frames` 返回的是 `STATUS_UNSAT`、
   `STATUS_TRUNCATED` 还是 `STATUS_REJECTED`？给出**实测**与触发条件。
2. **上界在哪**：`max_nodes` 的默认值、来源（谁传的）、以及有没有**墙钟**上界（有没有
   `time.monotonic()` / `deadline` 之类）。有就给行号；没有就明说「只有节点数上界，没有时间上界」。
3. **耗时表**：≥5 行 `页框 × max_nodes → status × 访问节点数 × 墙钟秒`。要有一行是「装不下」的
   真实场景（例如 640×420 / 320×200，631B 正是这两组被 kill）。**每行都必须能在 ≤30 s 内返回**；
   跑已知会 >110 s 的配置时**必须先证明你能用 `max_nodes` 或超时把它截住**，不许把机器占住。
4. **truncated 之后谁消费**：读 `pagecompiler.py:2382-2510`，说出
   `KIND_PACKING_UNSAT`/`KIND_PACKING_TRUNCATED`/`KIND_PACKING_REJECTED` 各自变成什么——
   **具名拒绝 / 静默少画模块 / 缩几何**，三者选一，给行号与拒绝文本原文。
5. **坏输入矩阵（≥10 格）**：`gap` 负/NaN/inf、`grid` 0/负/NaN、`order` 缺 frame / 重复 / 未知名、
   keep-out 反向框（x1<x0）、page box 反向、`frames={}`、单 frame 比页还大。
   每格给 `status` 与是否抛异常（**抛裸异常算洞**）。

### 636-B（`archipelago` 契约，两份文档之间的事实）
矩阵 ≥12 格，三个入口分别覆盖：`validate_archipelago(circuit, presentation)`、
`validate_archipelago_plan(plan, presentation)`、`validate_archipelago_island_plan(plan, presentation, island_id)`。

| 输入 | 关注点 |
|---|---|
| 岛声明了 `group`，但该组没有 core 岛 | 谁拒？原文 |
| 同一个 part 出现在两个组 | 拒还是接受 |
| `owner` 指向不存在的岛 | 拒 |
| `side`/`kind` 不在词表 | 拒（`islands.py` 已有词表，确认 `archipelago.py` 不另写一套） |
| 卫星岛不接触 owner（电路上没共网） | 拒？还是接受 |
| 去耦岛里放了信号（非电源网） | 拒？还是接受 |
| presentation 的 parts 与 circuit 的 parts 不一致（多/少各一格） | 拒 |
| plan 的盖章分区 ≠ 声明分区 | 拒（`validate_archipelago_plan`） |
| plan 少一个岛 / 多一个岛 | 拒 |
| **legacy**：一个 `group/owner/kind/side` 都不写的 spec | **必须原样通过**（模块 docstring 的承诺，验证它别误伤老文档） |
| 群岛 spec 但 `modules=[]` | 拒 |

**要分清「真没有 vs 抽取失败」**：如果某个检查根本没被调用，写清调用链断在哪一行。

### 断言要钉住什么
每条洞必须给「命令 → 实测输出原文 → 修好后应有的输出」三行。**「可能有问题」「只核了一半」不算。**
`strength` 标 `two-path`（两条独立路径复算同一个数）或 `single-path`，我按强度折价。

### `holes.json`
`636-A` 用 schema `boardwise.hole636a/1`、`636-B` 用 `boardwise.hole636b/1`，字段：
`{"id","severity","title","file","lines","claim","cmd","observed","expected","strength","refutes"}`。
若你判定某条是本系列**已有洞的重复**，写进顶层 `duplicates` 数组（`{"of":"<编号>","evidence":"一句话"}`），
**不计入洞数**；已有的洞表在 `outputs/hole{565..635}/TRIAGE.md`。

## ⑤ 纪律与红线

1. **零 git 写**（只许 `git log`/`git status`/`git diff`）。2. **零删除**。3. **不改 `src`/`tests`/`docs`/`tasks`**。
4. **不碰真机**：不起 daemon、不 `bridge call`、不 `draw apply`。
5. **不跑全量 pytest**；确需 pytest 用 `--basetemp=.tmp_pt_636a`（或 `636b`）、禁 `-n auto`、禁 `-n >6`。
   `PYTHONPATH` 需要时：`$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`。
6. **不许把机器占住**：任何已知会长跑的组合必须先截断（`max_nodes` 或 30 s 超时），
   跑了 >110 s 不返回就是违纪。
7. **引用行号前必须自己核**（`Select-String` 或读一遍）。仓库已出过两次「引用不存在路径/行号」事故。
8. 子代理只交自己这一缝，不代主代理改台账。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 交卷正文 **≤2000 字**：洞数按严重度、每条洞一句话 + `文件:行`、矩阵行数、**636-A 必须直接写出
  631B 的三选一定论**、一条最硬的实测原文、没做成的项及原因、产物路径。
- 详细日志落 `.tmp_hole636/<缝>/`，报告给路径，不许把长日志贴回正文。
