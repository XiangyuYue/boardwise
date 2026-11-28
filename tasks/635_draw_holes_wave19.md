# 635 绘制线挖洞第十九批（pageframe 宿主派生 + changeplan 坏输入）

> 本批只**挖洞**，不修代码。任何 `src/` 改动都超出授权。

## ① 前因后果

### 这批从哪来
从 634 批的 TRIAGE §3「后续候选」第一条来：`pageframe.title_block_keepouts()` 的
700×180 是**常量**，而宿主可读 `meta.sheets`。634A 那轮真机只读探针留下了一个当时的
判断：「`title_block_keepouts` 在 1655 宽页上保留 `(945,10)-(1645,190)`，真实标题栏文字
`(1215,30)-(1587,180)`，**左侧多占 270 单位**」——记为 634A-10。

**这条在 635 开工复核时被推翻了，不许再当前提用。** 复核读数：同一页
（`test V4`，`Sheet-Symbol_A3`，uuid `4ae87e455a799d75`）的组件子属性**共 15 条**，
其中标题栏字段的 canvas 范围是 `x 1043..1587`（`Reviewed` 与 `Drawed` 在 x=1043，
比先前抽到的 5 条更靠左），`canvasY 30..180`。常量框 `(945,10)-(1645,190)` 把它**完整
盖住**：左余 98、右余 58、上下各 20。所以「多占 270」是抽样错，`TITLE_BLOCK_SIZE` 的
**大小**对 A3/A4 两个符号都成立（CH340G 的 `TABLE` 实测 `colSizes` 合计
`699.9999999999999`、`rowSizes` 合计 `180`）。**634A-10 撤销**。

于是这缝的问题变成：既然模型的大小和锚定是对的，**它在哪里失守**？开工复核已经读到
三个可证伪的点，两个子缝都从这里往下挖。

### 落点（主代理已亲验，子代理只许复现或推翻，不许换题）
1. `core/pageframe.py:207` `title_block_keepouts(page_box)` 只吃 page_box，用
   `DEFAULT_TITLE_BLOCK_POSITION="3"` + `BLADE_WIDTH_DEFAULT=10`；`cli.py:12043`、
   `cli.py:16015` 都用它，`cli.py:12032` 自己写着「there is no attribute read-back on
   this path」，可 `cli.py:12050`/`cli.py:16032` 的 note 却说
   「anchored to the **declared** corner」。
2. `cli.py:14287-14334` 落图侧：读 `live_attrs` → `live_box` → 只做
   `_draw_same_box(sheet, recorded_box)`（**页框**），然后追加 note
   「the plan's own title-block reservation … **matches** the sheet it is landing on」。
   从来没算过 `title_block_from_sheet_attrs(live_attrs)`，也从来没比过**矩形**。
3. `pageframe.title_block_box` 对「块比纸大」没有任何钳制或拒绝。主代理实测
   `title_block_box((0,0,600,400)) == (-110,10,590,190)`、
   `((0,0,200,150)) == (-510,10,190,190)`（后者 y1=190 > 页高 150，**盖住整页**），
   而 `keep_out_note` 仍然逐字写「so the packing and the gate both cleared it」。

### 为什么现在做
634 批已经把 `pageframe` 的**常量假设**变成有实机读数的题面；这批是同一文件域里
**第一次能把洞证伪而不是只能质疑**的机会。此外 629B 已修（HEAD `7bc9831`），
629 批可结，634 的存疑项必须继续往前推，不能挂在那里。

## ② 当前树状态

- HEAD：`7bc9831 fix(islands): refuse an unjudged apply and make a re-apply a no-op (629B)`
  （紧邻 `b310378 fix(grammar): ...`、`cdbf749 fix(islands): ...`）。台账上「累计 303 条：
  215 已修、88 待认领」。
- 工作树**混合未提交 81 项**，全部是**别的线**的：`src/boardwise/core/{boardjson,
  designjson,libraryjson,measuremath,modeljson,reviewmath,rulejson}.py` 等新增，
  `parsers/eprj3.py`、`parsers/epro2_model.py`、`engines/router.py`、`rules/pcb/ipc.py`、
  `tests/_process_guards.py`、`tests/test_038*`、`tests/test_540*`、`docs/*`、`tasks/*` 改动。
  **一项都不许碰、不许 `git add`、不许当成你的改动写进报告。**
- 本批因果项：`src/boardwise/core/pageframe.py`（635-A，只读）、
  `src/boardwise/core/changeplan.py`（635-B，只读）、`src/boardwise/cli.py` 的落图段
  （635-A，只读）。

## ③ 文件域与禁触清单

**635-A 只许新建：**

- `outputs/hole635/a/REPRO.md`
- `outputs/hole635/a/holes.json`
- `.tmp_hole635/a/**`（探针脚本、落盘的 JSONL/日志）

**635-B 只许新建：**

- `outputs/hole635/b/REPRO.md`
- `outputs/hole635/b/holes.json`
- `.tmp_hole635/b/**`

**逐项禁触（碰了即为越权，立即停手交卷）：**

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 本批只挖洞。你要证明「守卫缺失」，用**读源码 + 跑纯函数**，不是去补守卫 |
| `tests/**` | 加用例是修复线的事；加了你就在替修复线定验收 |
| `docs/**`、`tasks/**`、`PROGRESS.md`、`outputs/**` 下非本缝目录 | 台账由主代理统一改；`tasks/draw-line.md` 正被修复线重构 |
| `tests/fixtures/**`、`outputs/011e*`、`014_*`、`015b_*`、`016_*` | 既有夹具/证据，只读引用可以，写不行 |
| 任何 git 写（`add`/`commit`/`checkout`/`restore`/`stash`/`push`） | 铁律 |
| 任何删除（`rm`/`unlink`/`Remove-Item`/直删目录） | 铁律，临时目录也不清 |
| 真机编辑器、bridge、daemon | **本批两缝全部离线**，不许起 daemon、不许 `bridge call` |
| `.tmp_hole634/**`、`.tmp_hole635/lead/**` | 主代理的存档，只读引用 |

## ④ 交付物与验收

### 635-A（`pageframe` / 落图侧矩形证明）
要求 **≥5 条**洞，按下面四条已确认的缝至少各覆盖 1 条，其余自找：

1. **落图只证页框、宣称矩形**（`cli.py:14287-14334`）——必须证明存在一个
   `live_attrs`：`Width`/`Height` 与计划的页框**相同**、但 `Title Block Position`
   或 `Blade Width` **不同**，于是 `_draw_same_box` 过、note 说 matches、而
   `title_block_from_sheet_attrs(live_attrs)` 算出的矩形与 `recorded_rect` **不同**。
   给出两个矩形的具体数值和一个 `--page-box` 级的算例。
2. **块比纸大**（`title_block_box` 无钳制）——至少三种纸（含一种比 700 窄、一种比 180 矮），
   给出 `title_block_box` 实测返回值，并指出 `keep_out_note` 的哪一句在这个返回值下是假话。
   还要回答：这时下游（`islandlayout.PageBudget` / `pagecompiler` 的 keepout 消费者）
   会怎么表现——是明确拒绝、还是报成「排不下」？**真没有 vs 抽取失败要分清**。
3. **「declared corner」与默认角**（`cli.py:12032` 自己说没有属性回读）——给出
   `Title Block Position = "1"` 的页在编译路径上被保留成右下角的算例。
4. **`Title Block = "0"` 静默跳过**（`title_block_from_sheet_attrs` 返回 `None`）——
   指出这与模块自身 docstring「a keep-out that is skipped costs the rule」的矛盾，
   并说明跳过时**有没有任何 note** 记录「这条规则被跳过了」。

另加一条**矩阵**（不是洞，是验收材料）：≥6 种 `(Width, Height, Blade Width,
Title Block Position, Title Block)` 组合 → `title_block_from_sheet_attrs` 的返回值，
并标出哪一种会让矩形越出页框 / 盖住整页。

**断言要钉住什么**：每条洞必须给「命令 → 实测输出原文 → 修好后应有的输出」三行，
数值要能被我照抄复跑。写成「只核了一半」「可能有问题」不算。

### 635-B（`changeplan` move 侧 + flag/baseline 坏输入）
三条 634B 存疑，逐条**证实或推翻**（推翻也要写，写清哪一行让它不成立）：

1. `PlanWireOp.net` 与 `PlanMove` 的对应：`wire_ops` 里的 `net` 到底跟谁对齐——
   源脚、目标脚、还是 `to.valueVisible` 那条版本 2 合约（`changeplan.py:560-593`）？
   给一条 plan 的 `moves`/`wire_ops` 原文 + 消费它的 `engines/moveblock.py:591`
   读到的字段，指出对不上的那一格。
2. `target.connection` 摘要与逐条 `kind` 冲突：摘要说 A，逐条说 B 时谁被信。
3. 同点重复 flag：两行 `PlanDrawFlag` 落在同一 `(x,y)`、同一 `on_pin`，
   有没有去重/拒绝；没有的话落图会得到什么。

坏输入补格（`PlanDrawFlag` `changeplan.py:597` / `PlanDrawBaseline` `:617`），
每格都要有实测返回值或明确「无校验，直接通过」：

| 输入 | 关注点 |
|---|---|
| `PlanDrawFlag.kind` 不在 `{Ground, Power}` | 谁拦？还是照样落？ |
| `PlanDrawFlag.on_pin=""` 而 `x/y` 有值 | 挂到哪个脚？悬空旗？ |
| `PlanDrawFlag.symbol_hash` 空/错 | 与 part 的 symbol 校验是否同一套 |
| `PlanDrawBaseline.digest` 非 hex / 长度不对 / 大小写不同 | 被当成「旧算法」还是「不同页」 |
| `PlanDrawBaseline` 计数为负 / `components` 有重复 | 比较是集合还是计数 |

**变异先红**：本批不修代码，所以不要求变异。但要求**至少一条**洞用**两条独立路径**
复算同一个数（例如：源码里读出的默认角 + 纯函数算出的矩形，两条都要落在纸面上），
只给一条路径的洞在报告里标 `single-path`，我按证据强度折价。

### `holes.json` 格式
```json
{"schema": "boardwise.hole635a/1",
 "generatedAt": "2026-11-28",
 "head": "7bc9831",
 "holes": [
   {"id": "635A-01",
    "severity": "high|medium|low",
    "title": "一句话",
    "file": "src/boardwise/...",
    "lines": "1234-1240",
    "claim": "错在哪",
    "cmd": "可复跑的命令（写明工作目录）",
    "observed": "实测输出原文",
    "expected": "修好后应看到的",
    "strength": "two-path|single-path",
    "refutes": "如果这条其实是伪问题，哪一行会让它不成立"}
 ]}
```
635-B 用 `boardwise.hole635b/1`。

## ⑤ 纪律与红线

1. **零 git 写**。只许读 `git log` / `git status` / `git diff`。
2. **零删除**。临时文件留在 `.tmp_hole635/<缝>/`，不清理。
3. **不改 `src`/`tests`/`docs`/`tasks`**。要证明守卫缺失就读代码，别补。
4. **不碰真机**：不起 daemon、不 `bridge call`、不 `bridge start`、不 `draw apply`。
5. **不跑全量 pytest**。本批两缝都是纯函数/读源码，用
   `.venv\Scripts\python.exe -c "..."` 直接探测即可；确需 pytest 只许
   `--basetemp=.tmp_pt_635a`（或 `635b`）、禁 `-n auto`、禁 `-n >6`、禁全量。
   若必须设 `PYTHONPATH`：`$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`。
6. **不调参数凑绿**、不 skip/xfail、不放大页框。
7. **引用必须核**：写进 `REPRO.md` 的路径和行号，发之前自己 `Select-String` 或读一遍确认。
   本仓库已发生过两次「引用不存在路径」的事故，一次是 `outputs/hole570/c/REPRO.md`
   （真实是 `c2`），一次是把 `drawcompiler.py:4873` 当成普通页打包地板。
8. **`build/lib/boardwise/core/pageframe.py` 是构建副本**，不是源码；引用一律指 `src/`。
9. 子代理只交自己这一缝，不许代主代理改台账。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。范围漂移、连续失败无新信息、无意义重复输出 = 停止信号。
- 交卷正文 **≤2000 字**，只写：洞数与严重度分布、每条洞一句话 + 文件:行、矩阵行数、
  一条最硬的实测读数原文、没做成的项及原因、产物路径。
- 详细日志落 `.tmp_hole635/<缝>/`，报告里给路径，不许把长日志贴回正文。
- 交卷必须带**实测读数原文**（命令 → 输出 → 差异），不许只写结论。
