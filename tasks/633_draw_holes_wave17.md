# 任务书：633 — 绘制线挖洞第十七批（禁地矩阵元素级补测 / presentationspec 专缝，只读）

- 批号 **633**　日期 2026-11-26　HEAD **`cdbf749`**
- 承接 565…572（138）、623（13 已修）、624（7 已修）、625（14 已修）、626（12 已修）、627（19 已修）、628（14）、629（10）、630（13）、631（15）、632（11）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **633-A**：禁地矩阵第 1–5 行的**元素级**补测 + `pagecompiler:4029` / `_frame_inset` 钳制并表
  - **633-B**：`core/presentationspec.py`（139692 B）专缝

## ① 前因后果

632 画出了「入口 × 禁地」矩阵 8 行，但缝 A 自己承认：**第 1–5 行没有块内对象数**——
`LayoutPlan` 的对象成员名没查出来，`E1/E3` 打印的 `objects=0` 是抽取失败，那几行只据「禁地集合 / ok / floor」
判事。也就是说矩阵证明了「谁拿到了什么禁地」，**没证明「谁的产物里真有东西落在禁地里」**。本缝补这一半：
先 `dir(LayoutPlan)` 找到对象成员，再对每个入口数「块内对象」，把矩阵从「口径表」变成「事实表」。
同时把 631B-07 的 `_frame_inset`/`_page_inner` 钳制与 `pagecompiler:4029` 并进来：那是同一条「纸边静默钳制」的线。

`core/presentationspec.py`（140 KB）是绘制输入的唯一封闭 schema，623B-01（一件两组）、624B-03（legacy 岛内重复）、
627A-04/05（`module_of_part` 两套口径）都在它的边上暴露过问题，但它**从没有过专缝**。
本缝做一次正面审查：模块/部件/流/岛/侧偏好/角色六面，逐面问「什么坏输入能进来」。

## ② 当前树状态（开工复核）

- HEAD **`cdbf749 fix(islands): refuse a proposal made against another declaration (626B)`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/core/presentationspec.py` | `12CAFB0CA687CADD` | 139692 B |
| `src/boardwise/core/layoutplan.py` | `73A55C4E0B1C61A8` | 55921 B |
| `src/boardwise/engines/pagecompiler.py` | `7CBE49F9C751D453` | 273319 B |

- 参考：`outputs/hole632/a/REPRO.md`（8 行矩阵与两行实跑反例）、`outputs/hole631/b/REPRO.md`（631B-07 `_frame_inset` 钳制）、
  `outputs/hole623/TRIAGE.md`（623B-01 一件两组）、`outputs/hole624/TRIAGE.md`（624B-03 岛内重复）
- **树在动**：开工/收工各算一次 sha256

## ③ 文件域与禁触清单

**633-A（禁地元素级）**

- 只读：`src/boardwise/core/layoutplan.py`、`core/pagelayoutplan.py`、`engines/pagecompiler.py`、`engines/drawcompiler.py`（工作树有他人改动，先记 sha256）、
  `engines/islandlayout.py`、`engines/generate.py`、`core/pageframe.py`；`docs/schematic-style-spec.md` S-01
- 可写（仅新建）：`.tmp_hole633/a/**`、`outputs/hole633/a/**`

**633-B（presentationspec）**

- 只读：`src/boardwise/core/presentationspec.py`；对照 `core/islands.py`、`core/circuitspec.py`、`docs/draw.md`（PresentationSpec 段）
- 可写（仅新建）：`.tmp_hole633/b/**`、`outputs/hole633/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`log`/`show`/`status -- <path>`/`diff` 只读可以）
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；纯离线
- pytest 必须 `--basetemp=.tmp_pt_633<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole633/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole633/<a|b>/holes.json` —— schema `boardwise.hole633/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole633/<a|b>/`

**硬要求**

- **633-A 必须先把 `dir(LayoutPlan)` / `dir(PageLayoutPlan)` 的对象成员名查出来写进报告**，
  再交一张「入口 × 块内对象数」表（至少 6 行），每行给「对象总数 / 落在 `title_block_keepouts(页)` 内的对象数 / 是哪个对象」；
  凡 `objects=0` 必须标明是「真的没有」还是「抽取失败」
- **633-B 必须交「PresentationSpec 坏输入矩阵」**：六面（modules / parts / flow / islands / sidePreferences / role）
  × 至少 3 种坏输入，逐格标「拒绝 / 接受 / 崩 / 静默改写」，并给出实跑读数
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「坏输入静默接受 / 禁地里真有对象 / 崩而不是具名拒绝」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show cdbf749:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  **矩阵行数**（A：入口×对象；B：六面×坏输入）、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点）

**633-A（禁地元素级）**

- `dir(LayoutPlan)` / `dir(PageLayoutPlan)`：对象列表成员名（632 卡在这）
- `pageframe.TITLE_BLOCK` 与 `title_block_keepouts(box)`：页框变化时块是否跟着变（固定 700×180？）
- `pagecompiler:4029`（631B 指的第二处 keepout 读点）与 `_frame_inset`/`_page_inner` 的钳制
- 每个入口取一个「内容必然落在块内」的页框，数块内对象
- 与 622 的「门与打包器两套 keepout」并表

**633-B（PresentationSpec）**

- modules：重复 id、空 id、`parts` 重复、一件两组、`role` 词表外、`kind`/`grammarRef` 不一致
- flow：边指向不存在的 module、自环、重复边、`mainPath` 多条
- islands：部分声明、岛内重复件、一件两岛、`role` 缺失/词表外（626B 修过一面，看还有没有别的）
- sidePreferences：非法值、重复角色、大小写、纵向值
- role：空串、未知角色、与 grammar 期望不符
- 往返：`to_jsonable` → `load` 是否逐字节等价；未知键是否具名拒绝
