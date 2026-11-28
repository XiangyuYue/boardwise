# 任务书：629 — 绘制线挖洞第十三批（flyback 深水构造 / 岛链端到端，只读）

- 批号 **629**　日期 2026-11-26　承接 565…572（138）、623（13）、624（7）、625（14）、626（12）、627（19）、628（14）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **629-A**：`engines/grammar/flyback.py`（122699 B）的三个未构造面
  - **629-B**：岛链端到端 `draw islands propose → apply → draw compile`（只读 `islandproposal.py`、`core/islands.py`、`core/presentationspec.py`、`cli.py` 的 `draw islands` 段）

## ① 前因后果

628 收尾了文法七本，04-H 家族合计 **28/49 仍在**。但 628-A 交卷时自己列了三个**没构造过**的面：
RCD 钳位、启动电阻、第二路自带分压链——预算停在 20 步，这三个形状**一次都没跑过**，
而它们正是反激最常见的三条支路。同一份报告还留了一条可疑读数（`_transformers_on` 的 `switch_nets` 建完即删）。

岛链那一侧：624B 查 `core/islands.py`（4 条洞）、626B 查 `islandproposal.py`（6 条洞），但两边都只到**入口**：
`apply` 写回的 `islands[]` 有没有被 `draw compile` **真的消费**、分区能不能活到产物，从没人验过。
626B 已给出三条可疑读数：`apply` 从不读提案自己的 `declared[]`（`judgement: []` 也 exit 0 落岛）、
12 件全测不出仍 exit 0。本批把这条链**首尾接起来**看。

## ② 当前树状态（开工复核）

- HEAD **`1fc6466 docs(draw-line): call the pinned revision the code baseline, not HEAD`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/grammar/flyback.py` | `C78AEC3594C4A376` | 122699 B |
| `src/boardwise/engines/islandproposal.py` | `48B29257CC935992` | 48047 B |
| `src/boardwise/core/islands.py` | `08A5FBEC26B7A1AC` | 39416 B |
| `src/boardwise/core/presentationspec.py` | `12CAFB0CA687CADD` | 139692 B |

- 可用输入：`tests/fixtures/drawapply/{divider.circuit.json, divider.presentation.json, library.json}`；
  `blocklib/specs/*.circuit.json` / `*.presentation.json`（23 份，结构已验合法）；`blocklib/symbols/*.json`。
- 626B 的入口读数与 work order 样例在 `.tmp_hole626/b/`（只读参考，不写它）。
- **树在动**：开工/收工各算一次 sha256，中途变了在报告里标出。

## ③ 文件域与禁触清单

**629-A**

- 只读：`src/boardwise/engines/grammar/flyback.py`；对照 `grammar/base.py`、`grammar/power_entry.py`、
  `outputs/hole628/a/{REPRO.md,readout*.txt}`（628-A 自己的读数与三个待补构造）
- 可写（仅新建）：`.tmp_hole629/a/**`、`outputs/hole629/a/**`

**629-B**

- 只读：`src/boardwise/engines/islandproposal.py`、`src/boardwise/core/islands.py`、
  `src/boardwise/core/presentationspec.py`、`src/boardwise/cli.py`（只看 `draw islands` 段与 `_cmd_draw_compile`）、
  `tests/fixtures/drawapply/**`、`blocklib/**`（只读）
- 可写（仅新建）：`.tmp_hole629/b/**`、`outputs/hole629/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；本批纯离线
- pytest 必须 `--basetemp=.tmp_pt_629<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole629/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole629/<a|b>/holes.json` —— schema `boardwise.hole629/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole629/<a|b>/`

**硬要求**

- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附一句**变异说明**：「把 X 行改成 Y，这条探针读数会变成什么」
- **629-A 必须把 628-A 列的三个未构造面各自跑出读数**（RCD 钳位 / 启动电阻 / 第二路自带分压），
  跑不出来就明说卡在哪一行、缺什么输入，不许写成「已判断」
- **629-B 必须把链首尾接起来**：构造一份 `islands[]` 只声明了一部分的 presentation → `draw islands propose`
  → 手工填 `judgement[]` → `draw islands apply` → 用写回的 spec 跑 `draw compile`；
  每一步记 exit code，最后一步若 `ok=False` 要给出拒因与「它是否点名了刚写回的分区」
- 洞表按严重度排序；**高**优先给「闸放行了坏输入 / 诊断说谎 / 分区静默丢失」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 1fc6466:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  最重要一条的「命令 → 输出首行 → 应有」；A 另报「三个构造各自跑出来了没有」，B 另报四个 exit code
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：两缝猎区（起点）

**629-A（flyback 深水）**

- RCD 钳位：R/C/D 三件跨原边绕组与开关节点；D 的方向；C 的耐压；钳位是否被当 `shunt` 或丢失
- 启动电阻：HVDC→VCC 高阻；是否与辅助绕组供电冲突；两路都接 VCC 时谁被绑
- 第二路输出自带分压：反馈分压 vs 输出分压同名角色；第二路整条是否被丢
- 628-A 的存疑项：`_transformers_on` 的 `switch_nets` 建完即删（docstring 声称排除开关但未实现）
- PSR/原边反馈形态（628A-07 已判「被拒且断言反激必光耦」，看是否还有别的形态同样被断言掉）

**629-B（岛链端到端）**

- `propose`：部分声明 + 未声明件的分簇；`declared[]` 是否被 `apply` 采用
- `apply`：`judgement[]` 缺项/空/多项；写回的 `islands[]` 是否过 `PresentationSpec` 的 closed schema；
  两 cluster 抢同一 part；cluster 里含不存在 part
- `compile`：写回后的 spec 是否还报「islands 未声明」；分区是否进入 `PageCompileBudget` / 页产物；
  同一内容两次 `apply` 是否幂等（逐字节）
