# 643 挖洞批（harvest 器件库收割 / livepath 多跳路径）

> 只**挖洞**不修。任何 `src/` 改动都超出授权。

## ① 前因后果

### 这批从哪来
642 收尾后，`docs/handoff.md` 的「待认领」第一次全部是「确认还没修」。回到挖洞，按引用矩阵继续吃绘制线剩下的近零引用模块——这两个在 173 个模块里**各只被引用 1 次**：

| 模块 | 规模 | 真身（读过契约段，不是按名字猜） |
|---|---|---|
| `engines/harvest.py` | 839 行 | 从真板收割器件库（008b）；四条规则：只收被放置的器件 / 词汇必须用库自己的 / 按身份合并并累积 provenance / **冲突只记录不裁决** |
| `core/livepath.py` | 1253 行 | **在线多跳**铜路径（562B1）：对 `pcb.path_probe` 回包做纯函数判定，三态 `CONNECTED`/`NOT_PROVEN`/`INDETERMINATE` |

**两缝全程离线**：`livepath` 的 docstring 自己写「No host call, no bridge, no file, no clipboard」，
它吃的是**回包**；`harvest` 吃的是**板文件/夹具**。所以本批不许起 daemon。

### 为什么值得挖
- `harvest` 的四条规则里有两条是**会静默出错**的类型：「词汇必须是库自己的」（006b 量过把 `R0402`
  和 `0603` 当一回事的后果）与「冲突只记录不裁决」（#202：不可解的分歧要报告，绝不平均成
  一个看起来合理的数）。这两条在代码里守没守住，从没量过。
- `livepath` 把「什么算证明」写得极细：**只有相互邻接算证明**、`Arc`/`Pad↔Via`/pour/其他类型各自
  是具名 `unknown` 或 `ignored`、`NOT_PROVEN` 要求「整张可达合法图穷尽 **且** 无 unknown/error/
  truncation/budget/未展开 frontier」。这些句子每一条都是一个可证伪命题。

## ② 当前树状态

- **HEAD**：`b981d8e`（自 642 起无新提交，`git log b981d8e..HEAD` 为空）
- 工作树**混合未提交 81 项**，全是**别的线**的（7 个未跟踪 `core/*json.py`、`parsers/*`、
  `tests/test_038*`、`docs/*`、`tasks/*`、`M src/boardwise/core/measure.py`）。**一项都不许碰。**
- 台账：**348 条洞（242 已修 / 106 待认领）**。
- 被审文件（**只读**，两者 `git status` 均干净）：`engines/harvest.py`、`core/livepath.py`。

## ③ 文件域与禁触清单

**643-A 只许新建**：`outputs/hole643/a/REPRO.md`、`outputs/hole643/a/holes.json`、`.tmp_hole643/a/**`
**643-B 只许新建**：`outputs/hole643/b/REPRO.md`、`outputs/hole643/b/holes.json`、`.tmp_hole643/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只挖洞 |
| `tests/**`、`docs/**`、`tasks/**`、`PROGRESS.md` | 台账与用例都由别人改 |
| `tests/fixtures/**`、`outputs/011e*`/`014_*`/`015b_*`/`016_*` | 既有夹具/证据；**读取可以，写入不行** |
| 那 7 个未跟踪的 `core/*json.py`、`M src/boardwise/core/measure.py` | 别人在途工作 |
| 任何 git 写、任何删除、真机/daemon/bridge | 铁律 |
| `outputs/hole63*/**`、`outputs/hole64*/**` | 前批洞表，只读比对 |

## ④ 交付物与验收

### 643-A（`harvest.py`）
**逐条判真假**（docstring 四条规则，不许换题）：

1. **只收被放置的器件**：项目库里存在但**未被放置**的器件，不得进入结果（它没有位号、没有 provenance）。
2. **词汇必须是库自己的**：`footprint_name` 必须是封装文档自己的标题（`R0402`），
   **绝不能**是 `Supplier Footprint` 里的人类标签（`0603`）。给一个两者不同的例子，逐字给出结果里的值。
   读不出时必须是**空 + 标记 unverified**，不许猜。
3. **按身份合并、保留历史**：同一个 C-number 跨板合并成一条，`provenance.designators` 累积
   `"U1@board"` 形式；**重复不重复添加 ⇒ 同一输入跑两次，输出必须逐字节相同（幂等）**。
4. **冲突只记录不裁决**：两块板对同一 C-number 给出不同 MPN 时，条目保留**第一个**（按确定性顺序）
   并附一条点名双方的 note；**不得平均、不得静默取最后一个**。给两份板的读数原文。

bad-input 矩阵 ≥10 格：C-number 缺失、位号是 `?`、同板内两个相同位号、空板、封装读不出、
两板同 uuid、非 ASCII 名称、`Supplier Footprint` 有值而封装标题空、同 C 同 MPN（应合并）、
同 C 不同 MPN（应留冲突）。

### 643-B（`livepath.py`）
**逐条判真假**：

1. **只有相互邻接算证明**：A 的邻接表点名 B、而 B 不点名 A → 必为 `unknown:non-reciprocal-adjacency`，
   **永远不得成为一跳**。给正反两格（互相点名 → 可成跳）。
2. **顶点与网的约束**：只有 `Line`/`Via` + 两个查询端，每个都必须带**非空 net 且等于两端共同的 net**。
   构造一格「网名不同但几何相连」→ 不得成路径。
3. **五种非证明类型各自具名**：`Arc` → `arc-unverified`；`Pad↔Via` → `pad-via-contact`；
   pour → `ignored:pour-excluded`；其他类型 → `unknown:unsupported-adjacent-type`；
   中间 pad → `unknown:intermediate-pad-unsupported`。五格各给读数原文。
4. **`CONNECTED` 不被无关缺口推翻，但缺口要披露**：一条走通的路 + 一个无关 `unknown` →
   仍 `CONNECTED`，且 `coverage.partial` 被置起。
5. **`NOT_PROVEN` 的门有多严**：分别注入 error / per-call truncation / graph truncation /
   budget exhaustion / 未展开 `frontier` / 某端不完整 —— **每一格都必须翻成 `INDETERMINATE`**。
   这是本缝最重要的一条：六格全测，缺一格不算做完。

bad-input 矩阵 ≥10 格：空回包、缺 `nodes`/`edges`、同一 pad 作两端、`seeds` 与 `frontier` 矛盾、
`edges` 指向不存在的节点、net 为空、两端 net 不同、重复边、自环、`coverage` 缺失。

**要分清「真没有 vs 抽取失败」**：若某条检查没被调用，写清调用链断在哪一行。

### 断言要钉住什么
每条洞给「命令 → 实测输出原文 → 修好后应有的输出」三行；`strength` 标 `two-path` / `single-path`；
**「可能有问题」不算**。**每缝至少一条洞要有反向读数**（同一份输入、按契约修好后的预期结论）。

### `holes.json`
`643-A` 用 `boardwise.hole643a/1`、`643-B` 用 `boardwise.hole643b/1`；
字段 `{"id","severity","title","file","lines","claim","cmd","observed","expected","strength","refutes"}`。
命中已有洞写进顶层 `duplicates`（`{"of":"<编号>","evidence":"一句话"}`），**不计洞数**；
已有洞表在 `outputs/hole{565..642}/TRIAGE.md`。**先 grep 一遍**——注意 639 批已审过
`core/connection.py`（在线**直接**连接）与 `core/netpath.py`（离线**多跳**），本缝是**在线多跳**，
别把它们的结论重报。

## ⑤ 纪律与红线

1. 零 git 写。2. 零删除。3. 不改 `src`/`tests`/`docs`/`tasks`。
4. **不碰真机**：不起 daemon、不 `bridge call`——`livepath` 吃回包，`harvest` 吃夹具。
5. 长跑带超时（单次 ≤60 s）。6. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_643a`（或 643b）、
   禁 `-n auto`、禁全量。
7. 引用行号前自己核。**本系列已出过五次引用/射程错**（`hole570/c` vs `c2`、`drawcompiler:4873`、
   639 把 `unused_inner_layers` 引到 `netpath.py`、640 一条被降为观察、641 按 `git log -5` 漏掉
   `10c7204`）。对**工作树里别人改过的文件**（如 `measure.py`）引用行号必须注明「工作树行号」。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：洞数按严重度、每条洞一句话 + `文件:行`、**643-A 必须逐条判那四条规则**、
  **643-B 必须给出「六格缺口」各自的结论**、一条最硬的实测原文（带反向读数）、没做成的项、产物路径。
- 详细日志落 `.tmp_hole643/<缝>/`，报告给路径。
