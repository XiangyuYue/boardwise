# 任务书：626 — 绘制线挖洞第十批（文法两本 / 岛提案入口，只读）

- 批号 **626**　日期 2026-11-26　承接 565…572（138）、623（13）、624（7）、625（14）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：缝 A 只碰 `engines/grammar/ic_periphery.py` + `engines/grammar/mixed_island.py`；
  缝 B 只碰 `engines/islandproposal.py`。

## ① 前因后果

1. **`grammar/ic_periphery.py`（96 KB）与 `grammar/mixed_island.py`（4.4 KB）**：570-C 的派单书里写着
   「`engines/grammar/{flyback,power_entry,ldo,voltage_divider,rc_lowpass,base}.py`（**不碰 ic_periphery/mixed_island，已审**）」——
   但 `outputs/hole570/` 里**没有这两本的独立报告**，也没有任何一批的证据文件点名它们。
   也就是说这是「**声称已审、无证据**」的第三块面（前两块是 `islandcompile` 的死代码与 `layout.py` 的零覆盖）。
   而 143 的 04-H1…04-H7 家族当年正是在这类文法上翻出来的（假诊断、缺 edges 守卫、硬编码 left/right、
   忽略 sidePreferences、空 direction 放行、伪造地网名、只核一半），570-C2 就在 flyback/power_entry 上翻案一半。
   96 KB 的 IC 周边文法从没人按这套清单重扫过。
2. **`engines/islandproposal.py`（48 KB）**：623 缝 B 只定位到入口就因预算停下（原文：「只定位到生产入口
   `draw islands propose|apply`，预算内未跑通 `build_proposal`，**未登记任何洞**」），624 没碰。
   这条链负责「声明优先 + 未声明部分自动聚类 + AI 语义判断」，`apply` 还带 §5.5 六道闸——
   **零洞覆盖，且从没被真实跑通过一次**。

## ② 当前树状态（开工复核）

- HEAD **`70b8387 fix(draw): widen a self-framed preview to its caption and leave a stated sheet alone (U-06)`**
  —— 注意这条提交是**别线刚修掉 U-06 的一半**（自帧预览按 caption 加宽），
  625B-04 报的「声明 page 框时 caption 仍裁」属**另一半**，本批若复现要注明 HEAD 已是 `70b8387`。
- 工作树混合未提交，别人的改动一律不碰。本批三个被审文件 `git status` 干净：

| 文件 | SHA-256 | 大小 |
|---|---|---|
| `src/boardwise/engines/grammar/ic_periphery.py` | `830151AD7781FB776686C45B3613E0055D6964646243F5AD66FB70BF9860EFF6` | 96221 B |
| `src/boardwise/engines/grammar/mixed_island.py` | `4BFCB24B593B356CA0E37B87D1CDE3DF15668CBE9D4776E9C2C8309BBF917BB3` | 4441 B |
| `src/boardwise/engines/islandproposal.py` | `48B29257CC93599225333D4E6F824672E7D645A411BAEB3DF1A0A53450919C63` | 48047 B |

- CLI：`.venv\Scripts\boardwise.exe` 一个入口。`draw islands {propose,apply}` 的 help 原文：
  「`propose` reads a presentation spec — including one whose `islands[]` names only *some* of its parts,
  which `PresentationSpec` itself refuses to load — clusters the parts no island names (锚=≥3 脚器件,
  挂共网或 <40, 离所有锚 >120 自成岛) and writes one work order per cluster; `apply` reads that document back
  with a `judgement[]` filled in, runs §5.5's six gates and writes the partition into `islands[]`.
  Nothing here reaches the editor, and `draw compile` never runs either half」。
- 可用输入：`blocklib/specs/*.circuit.json` / `*.presentation.json`（23 份，结构已验合法）；
  `tests/fixtures/drawapply/library.json`（`drawapply.load_library` 唯一吃的库）。
- **树在动**：开工/收工各算一次 sha256，中途变了在报告里标出。

## ③ 文件域与禁触清单

**缝 A（文法两本）**

- 只读：`src/boardwise/engines/grammar/ic_periphery.py`、`src/boardwise/engines/grammar/mixed_island.py`；
  对照可读 `src/boardwise/engines/grammar/base.py`、`src/boardwise/engines/grammar/flyback.py`（看已修好的形状长什么样）、
  `docs/schematic-style-spec.md`、`outputs/hole570/c2/REPRO.md`（04-H 家族原始判据；**2026-11-26 更正**：原写 `hole570/c/`，该目录不存在）
- 可写（仅新建）：`.tmp_hole626/a/**`、`outputs/hole626/a/**`

**缝 B（岛提案）**

- 只读：`src/boardwise/engines/islandproposal.py`；对照可读 `src/boardwise/cli.py` 的 `draw islands` 段、
  `src/boardwise/core/presentationspec.py`、`src/boardwise/core/islands.py`、`blocklib/specs/**`（只读）
- 可写（仅新建）：`.tmp_hole626/b/**`、`outputs/hole626/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、`outputs/hole5xx`/`hole62x`、
  `tests/fixtures/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；本批纯离线（`draw islands` 与 `draw compile` 都不需要 daemon）
- pytest 必须 `--basetemp=.tmp_pt_626<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole626/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞 `FIX:` 一行（指向改法，**不实施**）
3. `outputs/hole626/<a|b>/holes.json` —— schema `boardwise.hole626/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole626/<a|b>/`，报告写脚本名与调用命令

**硬要求**

- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附一句**变异说明**：「把 X 行改成 Y，这条探针读数会变成什么」
- **缝 A 必须先交一张「04-H1…H7 现状表」**：七条家族项各自「仍在 / 已修 / 不适用」，带行号与读数，
  再谈新洞——这是回答「声称已审」到底审没审的唯一办法
- **缝 B 必须真实跑通一次 `draw islands propose`**（拿 `blocklib/specs` 里一份 presentation +
  `tests/fixtures/drawapply/library.json`），把 work order 与 exit code 贴出来；跑不通就停下报卡点，
  不许改写成「读代码判断」
- 洞表按严重度排序；**高**优先给「闸放行了坏输入 / 产物不可读 / 与文档承诺相反」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 70b8387:path`
3. 零删除，临时目录不清理（交卷列路径即可）
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest；聚焦测试按 ③ 的规则
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  最重要一条的「命令 → 输出首行 → 应有」；缝 A 另附 04-H1…H7 现状表行数，缝 B 另附 `propose` 的 exit code
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：两缝猎区（起点，不是穷举）

**缝 A（`ic_periphery.py` 96 KB + `mixed_island.py`）**

- 04-H 家族七条逐条核：假诊断（诊断说 A 其实 B）、缺 edges 守卫、硬编码 left/right、忽略 `sidePreferences`、
  空 `direction` 放行、伪造地网名、只核一半（只查进不查出 / 只查一侧）
- 兜底与拒因：引脚数不符、缺 `symbolRef`、多单元件、两 unit 同件、NC 脚处理、
  decap 与宿主的相对位置、电源脚是否拿到旗标、`attach`/`branchOrder` 是否被消费
- 空/单件/畸形电路：合法通过还是假拒？拒因是否点名真实原因
- `mixed_island.py` 只有 4.4 KB：阈值（锚≥3 脚、共网、<40、离锚>120）逐条边界试，看有没有
  「刚好卡在阈值上」的静默归类

**缝 B（`islandproposal.py`）**

- 真实跑：`draw islands propose` 对 `blocklib/specs` 里 islands[] 只写了一部分的 presentation
  （没有就自己造一份，放 `.tmp_hole626/b/`）→ work order 结构、exit code、确定性
- 聚类：锚判定（≥3 脚 / 0 脚 / 2 脚）、共网（gnd/power 算不算？与 624B-01 同族）、`<40` 与 `>120` 的边界、
  part 不属于任何 block、block 不属于任何岛
- `apply`：`judgement[]` 缺项/多项/指向不存在 part、§5.5 六闸各自在什么条件下放行、
  空 cluster、两 cluster 抢同一 part、写回 `islands[]` 后 `PresentationSpec` 是否能 load
- 错误面：缺文件、坏 JSON、未知键、与 `docs/draw.md` 承诺相反的行为
