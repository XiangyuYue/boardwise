# 638 绘制线挖洞第二十二批（旗标聚簇 + 值可见性 / CLI 层计时）

> 本批只**挖洞**，不修代码。任何 `src/` 改动都超出授权。

## ① 前因后果

### 缝 A 从哪来
引用矩阵（173 模块）里 `engines/flaggroups.py`（208 行）与 `engines/partvisibility.py`（178 行）**各 0 次引用**——
从没被任何一批审过。而它们承载的是**绘制线两条被当面骂过的硬裁决**：

- `boardwise-draw` §5A：**一个旗标可汇聚多个就近引脚，但不许拉全板母线**；成对但独立的支路
  默认各自本地旗；并联支路的两端同类判定要一致。`flaggroups.py` 的 docstring 把判据写死了：
  「a **walking** distance … not a straight line」、「**every pair** in it is within the reach and
  reachable」（拒绝单链传递）、「Unreachable is ``math.inf`` and never joins」、「**branch** 件
  :data:`SHARE_ALONE` 保留自己的本地旗」。
- S-21/S-05：**值应隐藏**，且 `valueVisible=false` 不等于「没有值」。`partvisibility.py` 说它只改
  `key=="Name"` 且 `parentId` 是那个 `COMPONENT` 的 `ATTR` 的 `valueVisible`。

这两句话在代码里到底守住了没有，**从没量过**。

### 缝 B 从哪来
637 把 631B 的 >110 s 赶出了打包器（超满页 `pack_frames` 调用 **0 次**），也证了单次
`compile_page` 只要 **17–19 s**。剩下唯一没测的层就是 **CLI**：`draw compile` 是不是把
`compile_page` 调了多次，或者还有别的重活。**这是 631B 最后一块。**

## ② 当前树状态

- **HEAD**：`7bc9831 fix(islands): refuse an unjudged apply and make a re-apply a no-op (629B)`
- 工作树**混合未提交 81 项**，全是**别的线**的（7 个未跟踪 `core/*json.py`、`parsers/*`、`tests/test_038*`、
  `docs/*`、`tasks/*`）。**一项都不许碰。**
- 台账：**324 条洞（215 已修 / 109 待认领）**；637 交 6 条。
- 本批被审（**只读**）：`src/boardwise/engines/flaggroups.py`、`src/boardwise/engines/partvisibility.py`
  （缝 A）；`src/boardwise/cli.py` 的 `draw compile` 段与 `src/boardwise/engines/pagecompiler.py`
  （缝 B，只为计时与计数）。
- 可复现输入：`docs/examples/archipelago_min/{mcu_cluster.circuit.json,mcu_cluster.presentation.draft.json}`；
  测试里的模块级 `PRESENTATION`/`LIBRARY` 常量（`tests/test_054_draw_cli.py`）。

## ③ 文件域与禁触清单

**638-A 只许新建**：`outputs/hole638/a/REPRO.md`、`outputs/hole638/a/holes.json`、`.tmp_hole638/a/**`
**638-B 只许新建**：`outputs/hole638/b/REPRO.md`、`outputs/hole638/b/holes.json`、`.tmp_hole638/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只挖洞。计时与计数**都在探针里包函数**（wrap/monkeypatch），不许改生产代码 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md` | 台账由主代理统一改 |
| `tests/fixtures/**`、`outputs/011e*`/`014_*`/`015b_*`/`016_*` | 既有夹具/证据 |
| 那 7 个未跟踪的 `core/*json.py` | 别人在途工作 |
| 任何 git 写、任何删除、真机/daemon/bridge | 铁律（`draw compile` 是离线命令，不需要编辑器） |
| `.tmp_hole631/**`、`.tmp_hole637/**` | 前批存档，只读 |

## ④ 交付物与验收

### 638-A（`flaggroups` + `partvisibility`）
**必须逐条证伪或证实下面五个契约句**（模块 docstring 的原话），每条给「命令 → 实测 → 结论」：

1. **不可达即 `math.inf`、永不合并**：构造两个座，绕行不可达（被器件/禁地完全隔开）→ 必须分开。
2. **club rule 不是单链**：A–B 近、B–C 近、A–C 远（> reach）→ **三件必须分开**（535 在 CH343 上
   量过 500 单位母线逐跳串联的教训）。
3. **branch 件各自本地旗**：上下拉/去耦/指示这类 `SHARE_ALONE` 件，即便多件共网且近在咫尺，
   **默认不共享**；除非它是「同 owner、同共享网的并联支路」。
4. **并联支路可进共簇候选**：同 owner、两端网络相同的并联去耦 → 允许共簇；而**信号端不同**的
   独立支路（CC1/CC2）仍各自本地旗。这两格必须给出**相反**的结果才对。
5. **一个旗标不拉全板母线**：同一网 20+ 个座散布全页 → 旗数不能塌成 1；给出旗数与最大簇成员数。

`partvisibility` 侧（≥8 格坏输入）：
- `key=="Name"` 的 ATTR 但 `parentId` 缺失/指向不存在的组件；
- **位号行是否会被误伤**（这是最要紧的一格：若位号行的 key 也是 `Name`，隐藏值行会不会连位号一起藏）；
- 一个器件有**两条** `Name` 行；已有 `valueVisible=false`；`value` 不是 `={...}` 形式；
- 位号不在页上；重复位号；**空文档源**；非 JSONL 的垃圾行夹在中间。

### 638-B（CLI 层，收 631B）
1. **调用计数**：在探针里 wrap `pagecompiler.compile_page`，再在**同进程**调 `cli.main(["draw",
   "compile", ...])`，数它被调几次、各多久、总多久。**必须给次数**（1 次 / 2 次 / N 次）。
2. **墙钟对照**：同一输入用子进程跑真 CLI（`--circuit/--presentation/--profiles/--page-box`），
   给总墙钟；与 `compile_page` 的 17–19 s 对比，**说清差额花在哪**（JSON 载入 / profile 载入 /
   打印 / 二次编译）。
3. **结论必须三选一**：110 s **能在 CLI 层复现**（给阶段）／**不能复现**（给实测总时长）／
   **输入不可复现**（说清缺什么）。**不许写「可能与并发有关」了事**——那是 637 已经拒绝过的说法。
4. **超时纪律**：每一次 CLI 运行 ≤60 s，超了记「未返回」并 kill。**不许把机器占住。**

**断言要钉住什么**：每条洞给「命令 → 实测输出原文 → 修好后应有的输出」三行；
`strength` 标 `two-path` / `single-path`；**「可能有问题」不算**。

### `holes.json`
`638-A` 用 `boardwise.hole638a/1`、`638-B` 用 `boardwise.hole638b/1`；
字段 `{"id","severity","title","file","lines","claim","cmd","observed","expected","strength","refutes"}`。
命中已有洞写进顶层 `duplicates`（`{"of":"<编号>","evidence":"一句话"}`），**不计洞数**；
已有洞表在 `outputs/hole{565..637}/TRIAGE.md`。**先 grep 一遍**，别把 632/633/634 的已报项重报。

## ⑤ 纪律与红线

1. 零 git 写。2. 零删除。3. 不改 `src`/`tests`/`docs`/`tasks`——**计时/计数都靠 wrap，不靠改源码**。
4. 不碰真机（不起 daemon、不 bridge、不 `draw apply`）。5. 每次长跑带超时，不占机器。
6. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_638a`（或 638b）、禁 `-n auto`、禁全量。
7. 引用行号前自己核。8. 前批 `.tmp_hole631/**`、`.tmp_hole637/**` 只读。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：洞数按严重度、每条一句话 + `文件:行`、**638-A 必须逐条回答那五个契约句是真是假**、
  **638-B 必须给出「能复现 / 不能复现 / 输入不可复现」三选一 + `compile_page` 调用次数**、
  一条最硬的实测原文、没做成的项、产物路径。
- 详细日志落 `.tmp_hole638/<缝>/`，报告给路径。
