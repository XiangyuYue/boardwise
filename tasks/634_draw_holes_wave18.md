# 任务书：634 — 绘制线挖洞第十八批（pageframe 几何 / changeplan 专缝，只读）

- 批号 **634**　日期 2026-11-26　HEAD **`b310378`**
- 承接 565…572（138）、623（13 已修）、624（7 已修）、625（14 已修）、626（12 已修）、627（19 已修）、
  628（14，**12 已修 / 2 条高留档未做**）、629（10）、630（13）、631（15）、632（11）、633（14）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **634-A**：`core/pageframe.py`（14186 B）几何专缝（标题栏块本身）
  - **634-B**：`core/changeplan.py`（169201 B）专缝

## ① 前因后果

633 把禁地矩阵补到元素级，暴露出更底下的一层：**标题栏块本身的几何**。
633A-04 实测 `title_block_keepouts` 没有 `position` 参数——Position=2 的页会保留**错角**的块；
633A-05 实测块固定 700×180 **不随页缩放**，400×450 的窄页上禁用区从 `x=-310` 起、**越出纸外**。
也就是说：元素级判据再准，只要块摆错角或越界，禁地本身就不可信。本缝正面审 `pageframe.py`（14 KB，小但承重）：
块的尺寸/位置/派生规则、与 `title_block_keepouts` 的关系、四种 position、纸张缩放、以及**谁在消费它**。

`core/changeplan.py`（169 KB）是所有 plan 文档的封闭 schema 与守卫（`PlanSource/PlanTarget/PlanPart/
PlanConnection/PlanMove/PlanWireOp/PlanIsland/PlanAttachment/PlanDrawPin/PlanDrawPart/PlanDrawWire/
PlanAttributeMove`…）。569-E 只审过它的 load/save 往返，632B 只从 drawapply 侧看它，**从没有过专缝**。

## ② 当前树状态（开工复核）

- HEAD **`b310378 fix(grammar): guard the barrier, the entry chain and the published roles (628A+628B)`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/core/pageframe.py` | `195F336371267D82` | 14186 B |
| `src/boardwise/core/changeplan.py` | `A39B541728E4487B` | 169201 B |

- 参考：`outputs/hole633/a/REPRO.md`（13 行矩阵；633A-04/05 的块错角与越界读数）、
  `outputs/hole633/b/REPRO.md`（presentationspec 46 行矩阵）、`outputs/hole569/e/REPRO.md`（changeplan 往返）
- **树在动**：开工/收工各算一次 sha256

## ③ 文件域与禁触清单

**634-A（pageframe）**

- 只读：`src/boardwise/core/pageframe.py`；对照 `core/pagelayoutplan.py`、`engines/pagecompiler.py`、
  `engines/drawcompiler.py`（工作树有他人改动，先记 sha256）、`docs/schematic-style-spec.md` S-01
- 可写（仅新建）：`.tmp_hole634/a/**`、`outputs/hole634/a/**`

**634-B（changeplan）**

- 只读：`src/boardwise/core/changeplan.py`；对照 `core/layoutplan.py`、`core/pagelayoutplan.py`、
  `engines/drawapply.py`（只读）、`docs/draw.md`（plan 段）
- 可写（仅新建）：`.tmp_hole634/b/**`、`outputs/hole634/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`log`/`show`/`status -- <path>`/`diff` 只读可以）
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；纯离线
- pytest 必须 `--basetemp=.tmp_pt_634<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole634/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole634/<a|b>/holes.json` —— schema `boardwise.hole634/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole634/<a|b>/`

**硬要求**

- **634-A 必须交「页框 × 块」表**：至少 6 种页框（含 4:3、16:9、A4、窄页 400×450、超宽 1600×500、
  以及 Position=0/1/2/3 各一）× 「块矩形 / 是否越出纸 / 是否与图框重叠 / 与 `title_block_keepouts` 是否一致」，
  每行实跑读数
- **634-B 必须交「plan 字段 × 坏输入」表**：12 个 dataclass 每类至少 2 个坏输入（未知键、缺字段、类型错、
  自引用、悬空引用、重复 id），逐格标「拒绝 / 接受 / 崩 / 静默改写」
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「禁地/图框本身错位或越界 / 坏 plan 静默接受 / 崩而不是具名拒绝」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show b310378:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  **表行数**、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点）

**634-A（pageframe）**

- `TITLE_BLOCK` 常量与 `title_block_keepouts(box)`：固定尺寸？随页缩放？有无 position？
- 四种 Position（0/1/2/3）：块应该在哪一角，代码实际给哪一角
- 与图框（`FRAME`/边框）的关系：块是否可能压到图框线、是否越出纸
- 消费点：`pagecompiler`/`drawcompiler`/`islandlayout`/`layout.py` 各自拿到的块是否同一份
- 窄页/超宽页：块与可用绘图区的最小面积

**634-B（changeplan）**

- 12 个 dataclass 的构造与 `from_dict`：未知键、缺字段、类型错、`None`
- 引用一致性：`PlanDrawPart` 的 pin → part、`PlanWireOp` 的 net → connection、`PlanAttachment` 的两端
- 重复与自引用：同一 designator 两次、自己引用自己
- 版本与兼容：`planVersion` 升级/降级、未知键是否具名拒
- `sha256_of` / `PlanSource`：摘要覆盖范围、路径语义
