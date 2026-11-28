# 任务书：630 — 绘制线挖洞第十四批（值是否参与判据 / validate --benchmark 与证据消费，只读）

- 批号 **630**　日期 2026-11-26　HEAD **`ebf6e51`**
- 承接 565…572（138）、623（13，**已修** `1572f34`+`ebf6e51`）、624（7）、625（14）、626（12）、627（19）、628（14）、629（10）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **630-A**：`grammar/{flyback,power_entry,voltage_divider}.py` 里**值**有没有参与判据
  - **630-B**：`validate --benchmark` 这条 opt-in 闸 + `core/blocks.py` 的 `_as_evidence` 消费点

## ① 前因后果

629 把反激的三条真实支路（RCD 钳位 / 启动电阻 / 第二路分压）跑出读数后，暴露的是一个**更上游**的问题：
`flyback` 只判**拓扑**——RCD 里的电容耐压、放电电阻阻值、启动电阻阻值、第二路分压的比，
**一次都没进过判据**。629-A 的 `c1`/`c2` 只在「并联还是串联」上分叉；同一条电路把 `10k` 改成 `470R`
读数会不会变，没人验过。本缝就把这个问题系统化：**哪些声明值真的被消费，哪些只是被转录到图上。**

625-A 那条「真闸在 opt-in 的 `validate --benchmark`」也是同一类：证据台账（`param_evidence` /
`references[].path` / `blocks[].evidence`）在默认装载路径只校验**形式**，指向不存在的东西也 LOADED；
真闸在 `--benchmark`。那这个 `--benchmark` **自己**有没有漏、是不是 fail-closed、覆盖哪些类别、
`_as_evidence` 的其它消费点有没有同样的形式校验，全都没人看过。

## ② 当前树状态（开工复核）

- HEAD **`ebf6e51 fix(propose): report the nets, the ground-only adjacency, shared parts and unresolved parts (623B)`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/grammar/flyback.py` | `C78AEC3594C4A376` | 122699 B |
| `src/boardwise/engines/grammar/power_entry.py` | `2F19F2CA853DFD2B` | 61871 B |
| `src/boardwise/engines/grammar/voltage_divider.py` | `8D1A96FBA44EB515` | 39196 B |
| `src/boardwise/engines/validate_spec.py` | `4112A1721B5731A2` | 44577 B |
| `src/boardwise/core/blocks.py` | `FBFA5A6F2D6C91AF` | 67733 B |

- 参考读数：`outputs/hole629/a/{REPRO.md,readout*.txt}`（629-A 的三条构造与 `c1/c1b` 对照）、
  `outputs/hole625/a/REPRO.md`（625-A 的证据台账洞与 `--benchmark` 线索）、
  `outputs/hole626/a/REPRO.md`、`outputs/hole627/{a,b}/REPRO.md`（04-H 现状表）
- 输入可用：`blocklib/specs/*.json`（23 份，结构已验合法）、`tests/fixtures/drawapply/library.json`、
  `blocklib/symbols/*.json`
- **树在动**：开工/收工各算一次 sha256

## ③ 文件域与禁触清单

**630-A（值 vs 判据）**

- 只读：`src/boardwise/engines/grammar/{flyback,power_entry,voltage_divider}.py`；
  对照可读 `core/values.py`、`engines/grammar/base.py`、`outputs/hole629/a/REPRO.md`
- 可写（仅新建）：`.tmp_hole630/a/**`、`outputs/hole630/a/**`

**630-B（benchmark + 证据消费）**

- 只读：`src/boardwise/engines/validate_spec.py`、`src/boardwise/core/blocks.py`；
  对照可读 `src/boardwise/cli.py` 的 `--benchmark` 参数段（只读）、`docs/draw.md`、`docs/review-sop.md`
- 可写（仅新建）：`.tmp_hole630/b/**`、`outputs/hole630/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`log`/`show`/`status -- <path>`/`diff` 只读可以）
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；纯离线
- pytest 必须 `--basetemp=.tmp_pt_630<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole630/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole630/<a|b>/holes.json` —— schema `boardwise.hole630/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole630/<a|b>/`

**硬要求**

- **630-A 必须交一张「值 → 判据」矩阵**：每条真实支路的每个声明值（RCD 的 C 耐压/容量、放电电阻阻值、
  启动电阻阻值、分压比、TVS 钳位电压、输出电容耐压）× 「改了读数变不变 / 在哪一行被读」；
  只改值的 A/B 对照必须**成对**给出（同拓扑、只改 value 或 MPN）
- **630-B 必须交「--benchmark 覆盖表」**：它检查哪些类别、每类在什么输入下会红、有没有 fail-closed 的反例
  （「查不了」是否被当成「通过」）；`_as_evidence` 的每个消费点也要列出来
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「值非法但全绿 / 证据指向不存在的东西仍通过 / 闸把查不了当通过」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show ebf6e51:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  **矩阵行数**（A：值→判据；B：benchmark 覆盖）、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点）

**630-A（值 vs 判据）**

- RCD：C 的容量/耐压是否参与；放电电阻阻值是否参与；同拓扑只把 C 从 1nF 改到 1uF、R 从 100k 改到 10R
- 启动电阻：阻值是否参与（HVDC 到 VCC 的压差/电流）；两电阻串联时阻值是否被读
- 分压：`voltage_divider` 是否核比值（12V→5V 该是 7:5）；`flyback` 的反馈分压比是否与输出/基准一致
- 电源入口：TVS 钳位电压 vs 母线电压、电容耐压 vs 母线电压、保险丝额定电流
- 结论要能回答一句话：**「这张图里的值，除了印上去，还有没有别的作用？」**

**630-B（benchmark + 证据）**

- `validate --benchmark`：参数、类别、退出码、`--target` 语义、失败是否 exit≠0、`declared-input-exists` 覆盖哪些
- fail-closed 反例：路径存在但不可读 / 指向目录 / 指向符号链接 / 引用 id 大小写差异 / 空 evidence 列表
- `_as_evidence` 的每个消费点（`blocks.py` 里所有调用）逐点看：校验形式还是校验指向
- `docs/draw.md` / `docs/review-sop.md` 对 `--benchmark` 的承诺 vs 实测
