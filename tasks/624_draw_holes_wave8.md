# 任务书：624 — 绘制线挖洞第八批（legacy 直出链 / 语义分岛与规格闸，只读）

- 批号 **624**　日期 2026-11-26　承接 565…572（138 条）与 **623**（13 条 + 4 条独立发现）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：缝 A 只碰 `engines/layout.py` + `engines/generate.py`；缝 B 只碰 `core/islands.py` + `engines/validate_spec.py`。

## ① 前因后果

623 用引用矩阵（扫 152 份洞报告按文件名聚合，对照 98 个模块）找出了六批从没点过名的面，挖出 13 条洞
（高 2：值码截断、propose 一件两组）与 4 条独立发现。矩阵里剩下的空白面，按影响排序，本批取前两条：

1. **`engines/layout.py`（109 KB）+ `engines/generate.py`（47 KB）** —— 这是 `boardwise draw --from/--spec/`
   那套 **legacy 直出链**（不是 `compile→plan→apply` 新链）。验过它在链上：`generate.py:608/612` 调
   `layout.plan_placement`、`:679` 调 `layout.route_nets`；`layout` 被 `cli.py`(12504/18634)、`draw.py`(55/1088/1091)、
   `assemble.py:370`、`pageframe.py:38/45`、`measure.py:424` import。**六批洞报告对它的引用是 0。**
   几何承重函数全在里面：`_pack`、`_widen_gaps`、`_outward_direction`、`_stub_end`、`_line_cells`、`_bfs_chain`、
   `_unroutable_names`、`net_exits`、`component_bbox`。这类函数一旦「静默降级」，产物就是 `ok=True` 的坏图。
2. **`core/islands.py`（38 KB）+ `engines/validate_spec.py`（44 KB）** —— 前者是绘制线 skill §1
   「语义分岛」的**模型层**（`parse_islands` :259、`validate_archipelago_structure` :419、`cross_island_nets` :224、
   `part_island_map` :211），后者是 `boardwise validate` 的闸。she 引用都是 0。
   623B-02 刚证到「地网被当作相邻证据」会让 propose 造出假 flow 边——`cross_island_nets` 是**同族陷阱**的下一处，
   本批要正面验它。`validate_spec` 有 74 个测试却零洞覆盖：74 条全绿恰恰是「测了什么、漏了什么」的问题。

## ② 当前树状态（开工复核）

- HEAD **`4134b8b fix(draw): rank the repair pass by the shared ruler and gate a stated sheet's block (622)`**
  —— 注意：**622 已被提交**（6 文件，+418/−9），623 报告里写的 `edb5d67` 是当时读数对应的版本；
  本批一切读数以 `4134b8b` 为准。
- 工作树**混合未提交**（48 M / 59 ??）。本批四个被审文件 `git status` 全干净，未被任何人改动：

| 文件 | SHA-256 | 大小 |
|---|---|---|
| `src/boardwise/engines/layout.py` | `6526AFBF4F82AA8B9FFADCE2B451F5DA8D1DDF2AE4F33A06274F47B4B096BAC1` | 111568 B |
| `src/boardwise/engines/generate.py` | `784839B6F31BE2D5AA6EDB9D383062056B491DD6A272C787DF68F3341BACD726` | 47665 B |
| `src/boardwise/core/islands.py` | `08A5FBEC26B7A1AC2BB9CE17CFCF1A0F0ED77E47D15F64931880B009495924C4` | 39416 B |
| `src/boardwise/engines/validate_spec.py` | `4112A1721B5731A21E40D01B24F48E5EC8231FDFD48B8DA604E28F51DD6A438B` | 44577 B |

- 别人/别线的未提交改动（**一律不碰**）：`src/boardwise/cli.py`、`engines/{drawcompiler,router,v4facts}.py`、
  `core/measure.py`、`parsers/{epru,epro2_model,eprj3}.py`、`rules/pcb/ipc.py`、`contracts/*`、`rust/**`、
  `tests/*`（多条）、`docs/{handoff,rust-platform,testing-doctrine}.md`、`tasks/{TASKMAP,draw-line,review-line}.md`、
  `AGENTS.md`、`PROGRESS.md`（623 段是本线写的）。
- **树在动**：开工与收工各算一次被审文件 sha256；中途变了，报告里标出结论对应版本。

## ③ 文件域与禁触清单

**缝 A（legacy 直出链）**

- 只读：`src/boardwise/engines/layout.py`、`src/boardwise/engines/generate.py`；
  对照可读 `src/boardwise/core/layoutplan.py`、`src/boardwise/core/presentationspec.py`、`docs/draw.md`（legacy 那几段）
- 可写（仅新建）：`.tmp_hole624/a/**`、`outputs/hole624/a/**`

**缝 B（语义分岛 + 规格闸）**

- 只读：`src/boardwise/core/islands.py`、`src/boardwise/engines/validate_spec.py`；
  对照可读 `src/boardwise/core/presentationspec.py`、`src/boardwise/core/archipelago.py`、
  `tests/test_validate_spec.py`（只读，理解已被钉住什么）、`tests/test_536_archipelago_schema.py`
- 可写（仅新建）：`.tmp_hole624/b/**`、`outputs/hole624/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、`outputs/hole56x…`、
  `outputs/fix-verify/**`、`tests/fixtures/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`add`/`commit`/`checkout`/`restore`/`stash`/`clean`/`push`）；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止，临时文件也不删）
- **不碰 bridge/daemon/编辑器**；本批纯离线
- pytest 必须 `--basetemp=.tmp_pt_624<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 个文件；禁 `-n auto`；禁全量；**能不用 pytest 就不用**
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole624/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞 `FIX:` 一行（指向改法，**不实施**）
3. `outputs/hole624/<a|b>/holes.json` —— schema `boardwise.hole624/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole624/<a|b>/`，报告写脚本名与调用命令

**硬要求**

- 每条洞必须有**实跑读数**（`observed` 是命令输出原文首行，不是「读代码觉得会错」）
- 每条洞附一句**变异说明**：「把 X 行改成 Y，这条探针读数会变成什么」
- 没跑通的、只有怀疑的，单列 `## 存疑（不进洞表）`
- 洞表按严重度排序；**高**优先给「`ok=True` 但图是错的 / 闸放行了坏输入」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 4134b8b:path`
3. 零删除，临时目录不清理（交卷列路径即可）
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest；聚焦测试按 ③ 的 basetemp/PYTHONPATH 规则
6. 不为让探针「过」改输入凑数；「读了代码感觉不对」不算洞
7. 单条命令带超时；不并发 fan-out
8. 探针写错就保留错误版本 + 修正版，不抹痕迹

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤20 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：两缝猎区（起点，不是穷举）

**缝 A（`layout.py` + `generate.py`）**

- `plan_placement` / `_pack`：重叠、越界、确定性（同输入两次逐字节）、keepout 有没有被消费、空/单件/超密输入
- `route_nets` / `_bfs_chain` / `_line_cells`：是否出现非正交段、跨网穿越、`_unroutable_names` 是否把布不通的网**静默丢掉**而成 `ok=True`
- `net_exits` / `_outward_direction` / `_stub_end` / `_relative_box`：缺 offsets 的件返回 `None` 时是跳过还是崩；桩长/方向口径
- `Violation` 分级：违反项有没有被丢弃或降级；`_widen_gaps` 失败是否静默放弃
- `generate.py`：入口函数、`--from`/`--spec` 双检口径、退出码、异常吞没、与 `drawapply`/`cli.py` 重复判断的两份口径

**缝 B（`islands.py` + `validate_spec.py`）**

- `parse_islands`：closed schema？未知键、跨岛重复 part、空岛、`group`/`owner`/`kind`/`side` 非法值、part 不在 circuit
- `validate_archipelago_structure`：构造反例看它**是否真校验**（跨岛同网、重复归属、缺 `side`）
- **`cross_island_nets`：是否把 gnd/power 算作跨岛网**（与 623B-02 同族陷阱，本缝重点）
- `part_island_map` / `island_of_part`：一件属两岛时返回什么（静默取一个？）
- `validate_spec`：74 个测试**没覆盖什么**——未知字段是否被接受、必填缺失、类型错、`kind` 枚举外、空 spec、超大 spec、错误是 `ValueError` 还是退出码
- 交叉：`islands` 的 `side`/`kind` 与 `presentationspec` 的 closed schema 是否同一把尺
