# 任务书：625 — 绘制线挖洞第九批（规格库全量扫 + 加载器 / 部件类与文本度量，只读）

- 批号 **625**　日期 2026-11-26　承接 565…572（138 条）、623（13 条）、624（7 条）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：缝 A 只碰 `blocklib/specs/**`（只读）与 `src/boardwise/core/blocks.py`；
  缝 B 只碰 `src/boardwise/core/partkind.py` 与 `src/boardwise/core/textmetrics.py`。

## ① 前因后果

623 用引用矩阵找出六批零覆盖的面，624 挖了其中两块（legacy 直出链、语义分岛+规格闸，7 条洞）。
624 报告 §3 列的下一批候选里，本批取两块**成本最低、影响最上游**的：

1. **`blocklib/specs` 23 个 json 从没被全量跑过 + `core/blocks.py` 加载器（67 KB）**。
   624-B 的原话是「无 path 的 ref、未知 role、空 spec 都被 `core/blocks.py` 加载器先拦」——
   即**闸就在加载器里**。那么问题变成：加载器自己有没有漏（未知键、重复 id、类型、跨引用）？
   以及 23 份**出货规格**里有没有「结构不合法但没人跑过」的样本。23 份里 7 组是
   circuit/presentation/library 三元组，可以离线 `draw compile`（`compile` 是纯离线命令），
   于是可以做**全量差分**：ok=True 的样本是否真的读得懂、ok=False 的拒因是否点名真实原因。
2. **`core/partkind.py`（45 KB，19 个 importer）+ `core/textmetrics.py`（33 KB）**。
   前者决定「这是什么件」（电阻/电容/二极管/磁珠/TVS/连接器/IC），下游 `decap`、`railratings`、
   `islandlayout`、`params` 全按它分派——判错等于整条分析走错分支。后者是**文字宽度的唯一把尺**：
   572 只碰了一部分，而 580 的 caption 裁切（U-06）已经证明这把尺会给出「图裁了但闸过了」。

## ② 当前树状态（开工复核）

- HEAD **`4253a9c fix(draw): close the unhandled-issues list's draw items (U-02/03/07/08/09/10/11/13)`**
  （622 的 `4134b8b` 之下）。工作树**混合未提交**，别人的改动一律不碰。
- 三个被审文件 `git status` 干净，未被任何人改动：

| 文件 | SHA-256 | 大小 |
|---|---|---|
| `src/boardwise/core/blocks.py` | `FBFA5A6F2D6C91AF3CD8B916E228526F99D362F2014DF0A085DA46DB0DC72086` | 67733 B |
| `src/boardwise/core/partkind.py` | `05A2AAE97F576C9D639DFFA4C7DA4452622BDA181BB49967243B8C5E42EAA5F3` | 45302 B |
| `src/boardwise/core/textmetrics.py` | `A85BFA0079CEBAFF09DD5328BAB8E4DB5706BA085763E741121F290B053A14BC` | 33711 B |

- 输入：`blocklib/specs/*.json` **23 个**；符号库 `blocklib/symbols/profiles.json`（72262 B）与
  `blocklib/symbols/index.json`（33640 B）。
- CLI：只有 `.venv\Scripts\boardwise.exe` 一个入口（`python -m boardwise` 不存在）。
  `draw compile --circuit PATH --presentation PATH --profiles PATH [--json PATH]`（纯离线）。
- **树在动**：开工/收工各算一次文件 sha256，中途变了在报告里标出。

## ③ 文件域与禁触清单

**缝 A（规格库 + 加载器）**

- 只读：`blocklib/specs/**`、`blocklib/symbols/**`、`src/boardwise/core/blocks.py`；
  对照可读 `src/boardwise/core/presentationspec.py`、`src/boardwise/core/circuitspec.py`、`docs/draw.md`
- 可写（仅新建）：`.tmp_hole625/a/**`（含 compile 的 `-o`/`--json` 输出）、`outputs/hole625/a/**`

**缝 B（部件类 + 文本度量）**

- 只读：`src/boardwise/core/partkind.py`、`src/boardwise/core/textmetrics.py`；
  对照可读 `src/boardwise/engines/svgpreview.py`、`src/boardwise/engines/drawlint.py`（只看宽度/文字相关段）、
  `tests/test_580_svgpreview.py`（只读，了解已被钉住的 caption 行为）
- 可写（仅新建）：`.tmp_hole625/b/**`、`outputs/hole625/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole56x…`/`outputs/hole62x`、`tests/fixtures/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、
  `blocklib/**` 的**写**（specs 与 symbols 只读）
- git 任何写；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止，临时文件也不删）
- **不碰 bridge/daemon/编辑器**；本批纯离线
- pytest 必须 `--basetemp=.tmp_pt_625<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；**能不用就不用**
- 单条命令带超时（≤120 s），不并发 fan-out；**循环跑 compile 必须串行**，每条记 exit code

## ④ 交付物与验收

每缝四件：

1. `outputs/hole625/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞 `FIX:` 一行（指向改法，**不实施**）
3. `outputs/hole625/<a|b>/holes.json` —— schema `boardwise.hole625/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole625/<a|b>/`，报告写脚本名与调用命令

**硬要求**

- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附一句**变异说明**：「把 X 行改成 Y，这条探针读数会变成什么」
- **缝 A 必须产出全量矩阵**：23 份规格逐个一行（文件 / 结构是否合法 / compile exit code / ok / 拒因首行），
  哪怕全部通过也要把矩阵交上来（那是「跑过了」的证据）
- 洞表按严重度排序；**高**优先给「闸放行了坏输入 / 出货规格本身不合法 / ok=True 但图读不懂」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 4253a9c:path`
3. 零删除，临时目录不清理（交卷列路径即可）
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest；聚焦测试按 ③ 的规则
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**（缝 A 因为要跑 23 份 compile，时间放宽 5 分钟），先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  最重要一条的「命令 → 输出首行 → 应有」；缝 A 另附矩阵行数（跑了几份规格）
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：两缝猎区（起点，不是穷举）

**缝 A**

- 加载器 `core/blocks.py`：未知键是否具名拒绝、重复 block id、`kind` 枚举外、`at` 坐标缺失/非数、
  `references` 指向不存在的东西、`connections.ports` 指向不存在 role、空 spec、超大 spec、
  错误类型（`ValueError` vs 返回码）与 CLI 退出码是否一致
- 23 份规格：Closed schema 自检（用 `presentationspec` / `circuitspec` 自己的 load 跑一遍）；
  **跨引用**：presentation 的 part 是否都在 circuit 里、circuit 的 `symbolRef` 是否都在
  `blocklib/symbols/index.json`、profiles 是否覆盖每个 `symbolRef`
- `draw compile` 全量：exit code / `ok` / `failures` / `categories`；两次同输入是否同指纹（确定性）；
  `ok=True` 的样本里抽 2 份看候选数、页框、还有没有 `failures` 非空
- `ok=False` 的样本：拒因首行是否点名真实原因（抽 3 条人工核）

**缝 B**

- `partkind.py`：0 Ω 电阻 vs 跳线、磁珠 vs 电阻、TVS vs 二极管、双二极管封装、引脚数极少/极多的 IC、
  值缺失/MPN 缺失/符号名缺失时的兜底、大小写与全角、未知件的默认类是否会**静默变成**某个真类
- 下游影响：`decap`/`railratings`/`islandlayout` 拿到错类会怎样（举例即可，不必全跑）
- `textmetrics.py`：宽度常量与 `svgpreview`/`drawlint` 是否同一把尺、CJK/全角/emoji 宽度、`FLAG_NAME_ROW`
  的语义与消费点、caption 换行宽度（580 的 78 字符 ≈ 300.6 px）、低估时闸是否仍 pass
