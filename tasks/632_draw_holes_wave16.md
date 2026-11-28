# 任务书：632 — 绘制线挖洞第十六批（标题栏禁地全链矩阵 / drawapply 专缝，只读）

- 批号 **632**　日期 2026-11-26　HEAD **`45d183b`**
- 承接 565…572（138）、623（13 已修）、624（7 已修）、625（14 已修）、626（12）、627（19）、628（14）、629（10）、630（13）、631（15）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **632-A**：「标题栏禁地」全链矩阵（延续 631B-03）
  - **632-B**：`engines/drawapply.py`（375075 B）专缝

## ① 前因后果

631B-03 实测到：`PageCompileBudget(page_box=BOX).keepouts = ()`，而 `drawcompiler._page_keepouts` 与
`pageframe.title_block_keepouts` 都给出 `((490,10,1190,190),)` —— **页路径从不派生标题栏 keep-out**。
622 在「普通路径」上修过一次同样的错（门与打包器两套 keepout），631 证明**页侧副本还在**。

单点修不解决问题：S-01 把标题栏叫「禁地」，那就需要一张矩阵回答「**还有哪些入口能在不知道禁地的情况下放东西**」——
`drawcompiler` 的普通/拓扑/服务组三条、`pagecompiler` 的页路径、`islandlayout` 的岛打包、
`generate.py` 的 legacy 直出、`drawapply` 的落图前守卫。这正是 565/567/570 三批都指向、却**从未有人画出**的那张矩阵
（571 只画了「闸门入口矩阵」的一角）。

`drawapply.py`（366 KB）是落图执行器：位号池、体盒、引脚回读、属性移动、旗标朝向核对、保存与渲染。
572-B/G 只沾了它的边缘，从没有一期以它为专缝；它离线可测的部分（`assign_designators`、`designator_problems`、
`posed_pin_offsets`、`expected_pin_points`、`flag_kind`、`source_digest`、`load_library`、`_pool_match`）相当多。

## ② 当前树状态（开工复核）

- HEAD **`45d183b fix(validate): refuse a rail joined to its return and a level never compared (624B)`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/drawapply.py` | `6AE6481FF3644270` | 375075 B |
| `src/boardwise/engines/pagecompiler.py` | `7CBE49F9C751D453` | 273319 B |
| `src/boardwise/engines/drawcompiler.py` | 只读（工作树有他人改动，先记 sha256） | ~1.56 MB |
| `src/boardwise/core/pageframe.py`、`engines/islandlayout.py`、`engines/generate.py` | 只读 | — |

- 参考读数：`outputs/hole631/b/REPRO.md`（631B-03 的 keepout 两套口径、判据表 37 行）；
  `outputs/hole622/REPORT.md` 与 `evidence/622/REPORT.md`（622-B 的门/打包器教训）
- **树在动**：开工/收工各算一次 sha256

## ③ 文件域与禁触清单

**632-A（标题栏禁地矩阵）**

- 只读：`src/boardwise/engines/pagecompiler.py`、`engines/drawcompiler.py`、`engines/islandlayout.py`、
  `engines/generate.py`、`core/pageframe.py`、`docs/schematic-style-spec.md`（S-01 禁地条款）
- 可写（仅新建）：`.tmp_hole632/a/**`、`outputs/hole632/a/**`

**632-B（drawapply）**

- 只读：`src/boardwise/engines/drawapply.py`；对照 `core/pagelayoutplan.py`、`core/changeplan.py`、
  `core/symbolprofile.py`、`engines/draw.py` 的 apply 流程段（只读）
- 可写（仅新建）：`.tmp_hole632/b/**`、`outputs/hole632/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`log`/`show`/`status -- <path>`/`diff` 只读可以）
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；纯离线（drawapply 只做纯函数级/计划级探针，**不许跑 apply 真机流程**）
- pytest 必须 `--basetemp=.tmp_pt_632<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole632/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole632/<a|b>/holes.json` —— schema `boardwise.hole632/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole632/<a|b>/`

**硬要求**

- **632-A 必须交「入口 × 禁地」矩阵**：行＝每个会放东西的入口（`drawcompiler` 普通/拓扑/服务组、
  `pagecompiler` 页路径、`islandlayout` 岛打包、`generate` legacy、`drawapply` 落图前守卫），
  列＝「它拿到的 keepout 集合」「是否包含标题栏」「实测一个能落进禁地的反例」「为什么没人拦」；
  矩阵里**至少两行**要有实跑反例（不是推测）
- **632-B 必须交「drawapply 纯函数判据表」**：位号池/体盒/引脚回读/属性/旗标/摘要各自在什么输入下会拒、会不会静默
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「禁地能落东西 / 落图前守卫漏一种状态 / 回读不符却报通过」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 45d183b:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge；drawapply 只做离线纯函数探针
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  **矩阵行数 / 判据表行数**、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点）

**632-A（禁地矩阵）**

- `pageframe.py` 的 `TITLE_BLOCK`/`title_block_keepouts(box)`：尺寸固定？页框变化时怎么派生？
- `drawcompiler._page_keepouts` / `_island_keepouts` / 三处 gate（`:23498/:24727/:32989` 一线）与页路径（`:4613` 等）
- `islandlayout` 的岛打包：`IslandBudget` 里有没有 keepout 字段、谁填
- `generate.py` 的 legacy 直出：`plan_placement`/`_pack` 拿到的 keepouts 从哪来
- 反例构造：一份单岛/双岛 spec + 一个让内容必然落在 `(490,10,1190,190)` 的页框

**632-B（drawapply 纯函数）**

- `assign_designators`/`_pool_match`：位号池冲突、前缀不匹配、大小写、跨页池
- `designator_problems`：重复、越界、与库不符
- `posed_pin_offsets`/`expected_pin_points`：旋转/镜像复合顺序（坑 29）、缺 profile 时
- `flag_kind`：GND vs PWR 两族的判定与落回路径
- `source_digest`：摘要是否覆盖了所有影响几何的字段（缺字段 = 守卫看不见的改动）
- `load_library`：坏 JSON、缺字段、重复 symbolRef、超大表
