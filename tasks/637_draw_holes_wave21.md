# 637 绘制线挖洞第二十一批（compile_page 阶段耗时 / 端口两路对拍）

> 本批只**挖洞**，不修代码。任何 `src/` 改动都超出授权。

## ① 前因后果

### 这批从哪来
两条都从 636 的存疑直接长出来，不另起话题。

**缝 A**：631B 在 640×420 与 320×200 两张超满页上跑 `draw compile`，**两次都 >110 s 被 kill**，
「拒绝 / 静默丢模块 / 缩几何」当时无定论。636 我已经把那三选一答了（**具名拒绝**，见
`outputs/hole636/TRIAGE.md` §0.2），并且**证伪了最自然的那个解释**：打包器 20000 节点只要
**32.0 / 34.2 ms**（≈60 万节点/秒），物理上跑不到 110 s。所以：

> **那 110 s 花在 `compile_page` 的哪一阶段，至今没有任何读数。** 这是本缝唯一要回答的问题。

**输入是可复现的**（上一批的探针还在，不必重建）：
- `.tmp_hole631/b/probe_d.py` 的 **D4** 就是 `compile_with(page_box=(0.0, 0.0, 640.0, 420.0))`；
- `.tmp_hole631/b/probe_c.py` 是 320×200 那条，`probe_c.out.txt` **0 B**——正是「被 kill、无读数」的证据；
- 两个脚本自带 `compile_with` 这个编译夹具，**先读它**再动手。

**缝 B**：636B-02 判 `core/archipelago.py:106 derive_archipelago_ports` 在 `src/` 内**零生产调用**
（只 `__all__` + 定义），活链走 `islandlayout.island_subgraph(s)`。它产出的是
`{island_id: set(net_id)}` 的**端口表** + `internal`（岛内网）；`island_subgraph` 产出的是
`IslandSubgraph`（本岛器件 + 触及的网，带 pins 与 crossing 标记）。**形状不同，所以不能直接说
「一个替代了另一个」。** 本缝要钉的是：**两条路径在同一份输入上算出的端口集合是否一致**。
一致 ⇒ 死代码（低）；不一致 ⇒ **功能缺口**（高）——因为 §2.1 说 `ports` 只有推导、没有手写。

### 为什么不做「更多模块」
637 起按 636 交卷时排的顺序走：先消化自己留下的存疑，再开新面。存疑不清空就开新面，
等于把「未定论」越堆越高。

## ② 当前树状态

- **HEAD**：`7bc9831 fix(islands): refuse an unjudged apply and make a re-apply a no-op (629B)`
- 工作树**混合未提交 81 项**，全是**别的线**的（`core/*json.py` 等 7 个未跟踪新文件、
  `parsers/{eprj3,epro2_model,epru}.py`、`engines/router.py`、`tests/_process_guards.py`、
  `docs/*`、`tasks/*`）。**一项都不许碰。**
- 本批被审（**只读**）：`src/boardwise/engines/pagecompiler.py`（缝 A）、
  `src/boardwise/core/archipelago.py`、`src/boardwise/engines/islandlayout.py`（缝 B）。
- 台账：**318 条洞（215 已修 / 103 待认领）**；636 交 7 条。

## ③ 文件域与禁触清单

**637-A 只许新建**：`outputs/hole637/a/REPRO.md`、`outputs/hole637/a/holes.json`、`.tmp_hole637/a/**`
**637-B 只许新建**：`outputs/hole637/b/REPRO.md`、`outputs/hole637/b/holes.json`、`.tmp_hole637/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只挖洞。要测阶段耗时就**在探针里**用 `time.perf_counter` 包住调用，不许改生产代码加计时 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md`、`outputs/` 下非本缝目录 | 台账由主代理统一改 |
| `.tmp_hole631/**` | **只读复用**：那是 631 的原始探针与 0 B 的超时证据，改了就毁掉可复现性 |
| 那 7 个未跟踪的 `core/*json.py` | 别人在途工作 |
| 任何 git 写、任何删除、真机/daemon/bridge | 铁律 |

## ④ 交付物与验收

### 637-A（`compile_page` 阶段耗时）
1. **阶段表（必须）**：在探针里给 `compile_page` 的每个阶段包 `perf_counter`——至少覆盖
   **文法绑定 / placement(s) / 打包 / readability / 闸门 / 变体循环**。输出
   `阶段 → 秒 → 占比`，用 **640×420** 与 **320×200** 各一次。
   - **每阶段必须能被打断**：单次运行**总时限 30 s**，超了就记「>30 s，未返回」并按
     **已拿到的阶段秒数**指出嫌疑阶段。**不许把机器占住**（631B 就是这样丢了读数）。
2. **定位句（必须）**：一句「110 s 花在 `<阶段>`，占 `<x>%`，依据 `<行号>`」。若 30 s 内没有
   单阶段超过 5 s，就明说「**本机复现不到 110 s**」，并给出你实际跑了多久、跑的是哪个输入——
   **不要为了凑结论把时间算到某个阶段头上**。
3. **变体循环计数**：`MAX_COMPACT_REPLAY` 之类的重试常数是多少、由谁决定、最坏会调几次
   `pack_frames` / 几次 `readability`。给行号与实测次数（计数器打印）。
4. **坏输入（≥6 格）**：`page_box` 比最小帧还小、`page_box` 恰好等于帧、`keepouts` 覆盖整页、
   `grid` 大于页宽、`module_gap` 大于页宽、`modules` 为空。每格给**耗时 + 结局**（拒绝/崩溃/返回）。

### 637-B（端口两路对拍）
1. **同一份输入的端口集合**：构造一个**真群岛** `presentation`（≥3 岛、≥1 个跨岛网、≥1 个岛内网、
   ≥1 个只触及一个岛的网），分别用
   `archipelago.derive_archipelago_ports(circuit, presentation)` 与
   `islandlayout.island_subgraphs(circuit, presentation)`（或它依赖的 `cross_island_nets`）求端口集合，
   **逐岛对拍**，给 `岛 → 两边的端口网集合 → 是否相同`。≥3 岛 × 2 种网。
2. **`internal` 有没有消费者**：全 `src` grep `derive_archipelago_ports` 的返回值形状；
   若 `internal` 无人读，写清「死代码」还是「该被读却没被读」。
3. **结论必须二选一**：`derive_archipelago_ports` 是**冗余死代码**（低）还是
   **缺失实现的替身**（高）。给判据行号，不许两头都说。
4. **边界格（≥5 格）**：`islands=[]`（legacy 单隐式岛）、某网只触及一个岛的器件、某网不触任何岛、
   同一网触及全部岛、`presentation` 的 parts 与 `circuit` 不一致（断言该抛还是该跳）。

**断言要钉住什么**：每条洞给「命令 → 实测输出原文 → 修好后应有的输出」三行。
`strength` 标 `two-path` / `single-path`。**「可能有问题」不算。**

### `holes.json`
`637-A` 用 `boardwise.hole637a/1`、`637-B` 用 `boardwise.hole637b/1`；
字段 `{"id","severity","title","file","lines","claim","cmd","observed","expected","strength","refutes"}`。
命中已有洞的写进顶层 `duplicates`（`{"of":"<编号>","evidence":"一句话"}`），**不计洞数**；
已有洞表在 `outputs/hole{565..636}/TRIAGE.md`。

## ⑤ 纪律与红线

1. 零 git 写。2. 零删除。3. 不改 `src`/`tests`/`docs`/`tasks`。4. 不碰真机（不起 daemon、不 bridge）。
5. **不许把机器占住**：任何一次编译尝试都要有 30 s 上限；31B 的 110 s 就是没上限丢的读数。
   子进程只用 `stdio: 'inherit'/'ignore'`（本机沙箱禁管道捕获），进程数 <4、总时长 <30 s。
6. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_637a`（或 637b）、禁 `-n auto`、禁全量。
7. **引用行号前自己核**。8. `.tmp_hole631/**` 只读。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：洞数按严重度、每条一句话 + `文件:行`、**637-A 必须给出「110 s 花在 X 阶段」
  或「本机复现不到」的明确一句**、**637-B 必须给出「死代码 or 功能缺口」的明确一句**、
  一条最硬的实测原文、没做成的项、产物路径。
- 详细日志落 `.tmp_hole637/<缝>/`，报告给路径。
