# 640 绘制线第二十四批（interconnect 挖洞 / 632B 复验）

> **A 缝挖洞，B 缝还账。** 两条都不许改代码。

## ① 前因后果

### 这批从哪来
两件事凑成一批，因为它们互相制衡。

**A 缝（挖）**：639 按契约把 `core/interconnect.py`（501 行）切出去留给了下一批——它是跨板声明读取，
引用矩阵里只 1 次引用，等于没审。它的 docstring 立了三条边界：**不发现**（只读被点名的路径，无默认名、
无目录搜索、无环境变量）、**不焊接**（不碰 `ProjectModel`，声明是报告输入）、**不裁决**（`ProvenNetEdge`
是 `engineer-declared`，缺失从不表示断开），并承诺「a bad file never degrades into '0 declared connections'」。

**B 缝（还账）**：修复线在几小时内推进了 `74a753f`(629A p2) → `1cdf052`/`1f5324f`(630B) →
`f43a290`(632B) → **`978df5c`(633B part 1)**。这些提交**没有任何一条被我复验过**，而 632B 一笔就动了
**六个判据**（提交说明「six judgements that answered without asking」），正好对应
`outputs/hole632/TRIAGE.md` 的 `632B-01…06` 六条。**不复验，账本就在自我安慰。**

### B 缝的判据（不要扩大范围）
只做 **632B 的 6 条**，不做 632A、不做 630、不做 633。它们的洞表行原文：

| id | 严重度 | 原判 |
|---|---|---|
| 632B-01 | 高 | `designator_problems` 的 `keep_names` 分支不回填计划位号：计划内同名两件返回 `[]`（计划期拒、apply 期放行） |
| 632B-02 | 中 | `_prefix_of`：CJK 前缀抛裸 `ValueError`，CLI 只 catch `DrawPlanError` |
| 632B-03 | 中 | `flag_kind`：宿主 `GND` 符号落 `by_symbol=""` → `("VCC","GND")` 静默判成 `Power` |
| 632B-04 | 中 | `posed_pin_offsets`：`int()` 截断 90.7→90、`NaN` 裸抛、45° 不拒 |
| 632B-05 | 低 | `source_digest` 对 profile 表顺序敏感（同内容不同序 → 摘要不同） |
| 632B-06 | 低 | `_prefix_of` 取全串字母，与 docstring「leading letters」不符 |

## ② 当前树状态

- **HEAD**：**`978df5c fix(presentationspec): three documents that were read as something else (633B part 1)`**
  （下面是 `f43a290` 632B、`1f5324f`/`1cdf052` 630B part2/1、`74a753f` 629A p2、`7bc9831` 629B）
- 工作树**混合未提交 81 项**，全是**别的线**的（7 个未跟踪 `core/*json.py`、`parsers/*`、`tests/test_038*`、
  `docs/*`、`tasks/*`，另有 `M src/boardwise/core/measure.py`）。**一项都不许碰。**
- 台账：**342 条洞（215 已修 / 127 待认领）**。**B 缝结出来的 FIXED 会从这里扣。**
- 被审文件（**只读**）：A = `src/boardwise/core/interconnect.py`（`git status` 干净）；
  B = `src/boardwise/engines/drawapply.py` + `cli.py` 的相关段（只读）。

## ③ 文件域与禁触清单

**640-A 只许新建**：`outputs/hole640/a/REPRO.md`、`outputs/hole640/a/holes.json`、`.tmp_hole640/a/**`
**640-B 只许新建**：`outputs/hole640/b/REPRO.md`、`outputs/hole640/b/verify.json`、`.tmp_hole640/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | A 挖洞、B 复验，都不许顺手改 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md`、`outputs/` 下非本缝目录 | 台账由主代理统一改 |
| **`outputs/hole632/**`**（B 缝） | 那是**原始洞表**，是你的比对基准；改了基准就等于改答案 |
| 那 7 个未跟踪的 `core/*json.py`、`M src/boardwise/core/measure.py` | 别人在途工作 |
| 任何 git 写、任何删除、真机/daemon/bridge | 铁律（`git show`/`git diff`/`git log` 只读是允许的） |

## ④ 交付物与验收

### 640-A（`interconnect.py`）
**逐条判真假**（docstring 原话）：

1. **不发现**：没有默认路径、没有项目目录搜索、没有环境变量；不传路径就不读任何文件。
2. **不焊接**：解析完 `ProjectModel` 的 `net_instances()` / `cross_board_net_instances()` / `unproven_edges`
   **逐字节不变**（给同一个 model 前后各取一次，比对）。**这是本缝最重要的一格。**
3. **不裁决**：`ProvenNetEdge` 的证据种类是 `engineer-declared`；空声明**不产生**任何「断开」结论。
4. **每个拒绝都是一条 `InterconnectError`**，带可读理由与来源；CLI 转 exit 2 且**不打印 traceback**；
   **坏文件绝不退化成「0 条声明」**。
5. **未知键被拒**：根层与边层各一格（`_ROOT_KEYS` / `_EDGE_KEYS` 是 frozenset）。

坏输入矩阵 ≥12 格：未知根键、未知边键、缺必填键、`interconnectVersion: 2` / `"1"`（字符串！）、
同一条边重复、**反向重复**（A→B 与 B→A）、端点指名 model 里没有的 board、端点指名不存在的 net、
`from` 与 `to` 是同一端点、`edges: []`、`edges` 非列表、`declaredBy` 非 `"engineer"`、`note` 非字符串、
boardUuid 带空白/大小写差异、**给一个「同名未证明组」写声明**（必须仍是不焊接）。

### 640-B（复验 632B 的 6 条）
1. 先 `git show --stat f43a290`（只读）看它动了哪些文件，**不要假设它只动了 `drawapply.py`**。
2. 逐条重跑原始复现：优先用 `outputs/hole632/b/REPRO.md` 里的命令与探针；探针若已不在，
   按洞表行里的 `文件:行` 与描述重建**最小复现**，并在报告里写明「重建，非原探针」。
3. 每条给一个结论，**四选一**：
   - `FIXED`：原读数不再出现，且给出**新读数原文**；
   - `STILL`：原读数**逐字仍在**，给命令与输出；
   - `CHANGED`：行为变了但**没有真的修好**（说明变成什么样、为什么仍算洞）；
   - `UNREACHABLE`：本机无法复现（说清缺什么，不许猜）。
4. **必须有一条反向读数**：任选一条 FIXED，说明「改之前是什么、改之后是什么」，证明是这次提交改的，
   不是本来就这样（可用 `git show` 的 diff 做静态佐证，但**读数要自己跑**）。

### 断言要钉住什么
每条给「命令 → 实测输出原文 → 结论」三行。**「看起来修了」不算。**
`verify.json`：`{"schema":"boardwise.verify640b/1","head":"978df5c","commit":"f43a290","rows":[{"id","verdict","cmd","observed","note"}]}`。

## ⑤ 纪律与红线

1. 零 git 写（`show`/`diff`/`log`/`status` 只读允许）。2. 零删除。3. 不改 `src`/`tests`/`docs`/`tasks`。
4. 不碰真机（不起 daemon、不 bridge、不 `draw apply`）。5. 长跑带超时，不占机器。
6. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_640a`（或 640b）、禁 `-n auto`、禁全量。
7. 引用行号前自己核——**本系列已出过三次引用错**（`hole570/c` vs `c2`、`drawcompiler:4873`、
   639 的 `unused_inner_layers` 引到 `netpath.py`）。对**工作树里别人改过的文件**（如 `measure.py`）
   引用行号必须注明「工作树行号」。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：A 缝写洞数与五句契约判定 + 不焊接那一格的**前后比对读数**；
  B 缝写 **6 条的结论表**（FIXED/STILL/CHANGED/UNREACHABLE 各几条）与那条反向读数。
- 详细日志落 `.tmp_hole640/<缝>/`，报告给路径。
