# 任务书：627 — 绘制线挖洞第十一批（文法其余五本 + base，04-H 表逐本核）

- 批号 **627**　日期 2026-11-26　承接 565…572（138）、623（13）、624（7）、625（14）、626（12）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **627-A**：`engines/grammar/base.py`（44656 B）+ `engines/grammar/ldo.py`（28299 B）
  - **627-B**：`engines/grammar/voltage_divider.py`（39196 B）+ `engines/grammar/rc_lowpass.py`（20809 B）

## ① 前因后果

626 那批把 570-C 派单书里「不碰 `ic_periphery`/`mixed_island`，**已审**」这句话拿去核了：按 143 的 **04-H1…H7** 家族逐条过，
结果 **七条里五条仍在**（H3 硬编码 left/right 与 H5 空 direction 是真修了；H1 假诊断、H2 缺 edges 守卫、
H4 纵向 `sidePreferences`、H6 伪造地网名（反向形态）、H7 只核一半都还在）。结论很硬：
**「已审」这个标记不能代替证据文件**。

本批把同一把尺推到**其余五本文法**：`base.py`、`ldo.py`、`voltage_divider.py`、`rc_lowpass.py`（本轮）
与 `flyback.py`（122 KB）+ `power_entry.py`（62 KB）（留 628，因为 570-C2 已在这两本上翻案一半、需单独一轮）。
`base.py` 是共享框架——它的缺陷会**由所有文法继承**，所以 A 缝报 base 的洞时必须写**影响面**（哪几本受影响）。

## ② 当前树状态（开工复核）

- HEAD **`72fff89 fix(connector): read a wire's polyline under the field the live host uses (572B)`**
- 工作树混合未提交，别人的改动一律不碰。本批四个被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/grammar/base.py` | `30FC61F2A0C84CD4` | 44656 B |
| `src/boardwise/engines/grammar/ldo.py` | `B263A595F17E6B6C` | 28299 B |
| `src/boardwise/engines/grammar/voltage_divider.py` | `8D1A96FBA44EB515` | 39196 B |
| `src/boardwise/engines/grammar/rc_lowpass.py` | `15BBB9C4EF9DDA62` | 20809 B |

- 参考：626 缝 A 的 **04-H1…H7 现状表**（含原始判据与已修形状）在 `outputs/hole626/a/REPRO.md`；
  原始家族判据在 `outputs/hole570/c2/REPRO.md`（**2026-11-26 更正**：原写 `hole570/c/`，该目录不存在；570 下实际是 a2/b/b2/c2/d/e/f2/g2/h2）；已修好的写法可对照 `ic_periphery.py` 的 H3/H5 两处。
- **树在动**：开工/收工各算一次 sha256，中途变了在报告里标出。

## ③ 文件域与禁触清单

**627-A**

- 只读：`src/boardwise/engines/grammar/base.py`、`src/boardwise/engines/grammar/ldo.py`；
  对照可读 `ic_periphery.py`（已修形状）、`docs/schematic-style-spec.md`、`outputs/hole626/a/REPRO.md` 的 04-H 表
- 可写（仅新建）：`.tmp_hole627/a/**`、`outputs/hole627/a/**`

**627-B**

- 只读：`src/boardwise/engines/grammar/voltage_divider.py`、`src/boardwise/engines/grammar/rc_lowpass.py`；
  对照同上
- 可写（仅新建）：`.tmp_hole627/b/**`、`outputs/hole627/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写；`log`/`show`/`status -- <path>`/`diff` 只读可以
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；本批纯离线（`draw compile`/`draw validate` 都不需要 daemon）
- pytest 必须 `--basetemp=.tmp_pt_627<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole627/<a|b>/REPRO.md` —— 开头 **每本一张 04-H1…H7 表**（7 行 × 该本，列：家族项 / 仍在·已修·不适用 / 行号 / 实跑读数）；
   之后每条新洞六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole627/<a|b>/holes.json` —— schema `boardwise.hole627/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole627/<a|b>/`

**硬要求**

- **04-H 表必须每本一张**，不许两本合成一张（`base.py` 的表要另标「影响面」：哪些文法继承）
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「闸放行了坏输入 / 诊断说谎 / 产物不可读」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show 72fff89:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、**每本 04-H 表的「仍在」条数**、
  洞数按严重度、存疑条数、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点，不是穷举）

- 04-H 七条逐条核（假诊断 / 缺 edges 守卫 / 硬编码 left/right / 忽略 `sidePreferences` / 空 `direction` 放行 / 伪造地网名 / 只核一半）
- 每本的兜底与拒因：引脚数不符、缺 `symbolRef`、多单元件、两个 unit 同件、NC 脚、decap 相对位置、`attach`/`branchOrder` 是否被消费
- 空/单件/畸形电路：合法通过还是假拒？拒因是否点名真实原因
- `base.py` 特有：共享框架的默认值（side preferences、方向表、近邻/通道常量）是否被各本**各自覆盖**成两套口径
- `ldo.py` 特有：`_core_from` 一类从 core 推输入输出的路径（571 §5 曾把它列为未挖面）
