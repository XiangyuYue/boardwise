# 任务书：628 — 绘制线挖洞第十二批（flyback / power_entry / registry，只读）

- 批号 **628**　日期 2026-11-26　承接 565…572（138）、623（13）、624（7）、625（14）、626（12）、627（19）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **628-A**：`engines/grammar/flyback.py`（122699 B，全 series 最大的一本文法）
  - **628-B**：`engines/grammar/power_entry.py`（61871 B）+ `engines/grammar/__init__.py`（9642 B，注册与分派）

## ① 前因后果

626/627 用同一把尺（143 的 **04-H1…H7** 家族）核了五本文法：`ic_periphery` 七条里五条仍在、
`base`/`ldo`/`voltage_divider`/`rc_lowpass` 合计 **14/28 仍在**，且 `base.py` 的 H2/H5/H7 **被六本文法继承**。
结论已经很清楚：570-C 那句「已审」在这些文法上不成立。

本批收尾剩下的两本：`flyback.py`（570-C2 只翻过 04-H 的一半）与 `power_entry.py`；
外加**从没人看过的** `grammar/__init__.py`（注册表与分派）——它决定「哪些文法会被调用、按什么顺序、
角色怎么分派」，一旦漏本或漏角色，整本文法的洞会在下游以「这个模块没绑上」的形式出现，而不是文法自己报错。

## ② 当前树状态（开工复核）

- HEAD **`1fc6466 docs(draw-line): call the pinned revision the code baseline, not HEAD`**
- 工作树混合未提交，别人的改动一律不碰。本批三个被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/grammar/flyback.py` | `C78AEC3594C4A376` | 122699 B |
| `src/boardwise/engines/grammar/power_entry.py` | `2F19F2CA853DFD2B` | 61871 B |
| `src/boardwise/engines/grammar/__init__.py` | `ED34B445FE1C4CF6` | 9642 B |

- 04-H 原始判据：**`outputs/hole570/c2/REPRO.md`**（注意是 `c2`，`outputs/hole570/c/` 不存在）；
  最近三张现状表在 `outputs/hole626/a/REPRO.md` 与 `outputs/hole627/{a,b}/REPRO.md`。
- **树在动**：开工/收工各算一次 sha256，中途变了在报告里标出。

## ③ 文件域与禁触清单

**628-A**

- 只读：`src/boardwise/engines/grammar/flyback.py`；
  对照可读 `grammar/base.py`、`grammar/power_entry.py`、`docs/schematic-style-spec.md`、`outputs/hole570/c2/REPRO.md`
- 可写（仅新建）：`.tmp_hole628/a/**`、`outputs/hole628/a/**`

**628-B**

- 只读：`src/boardwise/engines/grammar/power_entry.py`、`src/boardwise/engines/grammar/__init__.py`；
  对照可读 `grammar/{base,flyback,ldo,voltage_divider,rc_lowpass,ic_periphery,mixed_island}.py`（只读，看注册与角色表）
- 可写（仅新建）：`.tmp_hole628/b/**`、`outputs/hole628/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`/`hole627`、`tests/fixtures/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；本批纯离线
- pytest 必须 `--basetemp=.tmp_pt_628<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole628/<a|b>/REPRO.md` —— 开头 **04-H1…H7 表**（A：flyback；B：power_entry）；
   B 另交一张 **registry 表**（`__init__.py` 里每个注册项：文法 / 名称 / 角色表 / 是否可达 / 与各本文法的 `NAME` 是否一致）；
   之后每条新洞六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole628/<a|b>/holes.json` —— schema `boardwise.hole628/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole628/<a|b>/`

**硬要求**

- 04-H 表每本一张，不许合并
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「闸放行了坏输入 / 诊断说谎 / 产物不可读 / 注册漏本或漏角色」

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
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、**04-H 表「仍在」条数**、
  洞数按严重度、存疑条数、最重要一条的「命令 → 输出首行 → 应有」；B 另附 registry 表行数
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点，不是穷举）

**628-A（`flyback.py` 122 KB）**

- 04-H 七条逐条核（570-C2 已翻案一半，剩下的要写清「哪一半已修、哪一半仍在」）
- 反激特有：变压器/耦合电感的多绕组识别、原副边隔离边界、辅助绕组与偏置、RCD 钳位、启动电阻、
  反馈分压、同步整流与二极管两种形态、多输出（12V/5V 两路）的归属
- 空/单件/畸形电路：合法通过还是假拒？拒因是否点名真实原因
- 多绕组/多输出时的「一件两组或跨岛」判定（与 623B-01、627A-04 同族）

**628-B（`power_entry.py` + `__init__.py`）**

- `power_entry` 特有：USB/DC 输入形态、保险丝/反接保护/TVS、串联链的 `branchOrder`、地/电源旗标归属、
  输入侧与输出侧判定、双入口（USB + DC）时的分支
- `__init__.py` 注册面：每本文法的 `NAME`/角色表是否与注册项一致、有没有**注册了但不可达**或**可达却没注册**、
  角色分派是否两条路径各写一遍（`base.py` 的 `DEFAULT_SIDE_PREFERENCES` 与各本自己的表）
- 注册与 `docs/draw.md` 承诺的文法列表是否一致（多一本、少一本都算洞）
