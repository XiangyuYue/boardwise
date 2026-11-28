# 任务书：631 — 绘制线挖洞第十五批（值应参与判据的缺口清单 / pagecompiler 专缝，只读）

- 批号 **631**　日期 2026-11-26　HEAD **`aa2cc69`**
- 承接 565…572（138）、623（13，已修）、624（7）、625（14，已修）、626（12）、627（19）、628（14）、629（10）、630（13）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两缝并行、文件域不重叠：
  - **631-A**：「哪些值**应该**参与判据」的缺口清单（延续 630-A）
  - **631-B**：`engines/pagecompiler.py`（273319 B）专缝

## ① 前因后果

630-A 证明了三个文法（`flyback`/`power_entry`/`voltage_divider`）对 `value`/`mpn`/`params` 的读取点是 **0 处**：
25 行矩阵里 24 对「只改值」的 A/B 对照全部 `DIGEST IDENTICAL`，连 `symbolRef` C→R 都不变。
但那只回答了「现在有没有读」，**没回答「哪些值本来就该判」**。本缝补这一半：
从 `docs/schematic-style-spec.md`（S-01…S-21）、`docs/draw.md`、产品承诺与工程常识出发，列出**应有**的判据，
再逐条对照现有消费点，产出「应判而未判」的缺口清单，并挑 2–3 条造最小反例（值非法却全绿）。

`pagecompiler.py`（273 KB）是页级编译的主体（`compile_page`、`PageCompileBudget`、`_check_budget`、
`_measure`、`_reference_failures`、`_page_lock_failures`、`_flow_cycle`），六批里被引用 35 次但**没有一期是它的专缝**。
页级的东西（页框、band、锁、keep-out、多模块）直接决定「图能不能装进纸里」，是画布链最后一个没专审过的大文件。

## ② 当前树状态（开工复核）

- HEAD **`aa2cc69 fix(partkind): read CJK compounds and interface words without losing ICs (625B)`**
- 工作树混合未提交，别人的改动一律不碰。本批被审文件 `git status` 干净：

| 文件 | SHA-256（前 16） | 大小 |
|---|---|---|
| `src/boardwise/engines/pagecompiler.py` | `7CBE49F9C751D453` | 273319 B |
| `src/boardwise/engines/grammar/{flyback,power_entry,voltage_divider}.py` | `C78AEC35…` / `2F19F2CA…` / `8D1A96FB…` | 见前批 |
| `docs/schematic-style-spec.md`、`docs/draw.md` | 只读 | — |

- 参考读数：`outputs/hole630/a/REPRO.md`（25 行「值→判据」矩阵）、`outputs/hole629/a/REPRO.md`（三条反激构造）
- **树在动**：开工/收工各算一次 sha256

## ③ 文件域与禁触清单

**631-A（值应判的缺口）**

- 只读：`docs/schematic-style-spec.md`、`docs/draw.md`、`src/boardwise/engines/grammar/{flyback,power_entry,voltage_divider}.py`、
  `src/boardwise/core/values.py`（看有哪些解析能力可用）、`outputs/hole630/a/REPRO.md`
- 可写（仅新建）：`.tmp_hole631/a/**`、`outputs/hole631/a/**`

**631-B（pagecompiler）**

- 只读：`src/boardwise/engines/pagecompiler.py`；对照 `src/boardwise/core/pagelayoutplan.py`、`core/layoutplan.py`、
  `engines/islandlayout.py`、`engines/drawcompiler.py` 的 `_page_keepouts`/`_island_keepouts`（只读）、`docs/draw.md`
- 可写（仅新建）：`.tmp_hole631/b/**`、`outputs/hole631/b/**`

**两缝共同禁触**

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（本文件只读）、`evidence/**`、
  `outputs/hole5xx`/`hole6xx`、`tests/fixtures/**` 的写、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写（`log`/`show`/`status -- <path>`/`diff` 只读可以）
- **零删除**（`rm`/`unlink`/`Remove-Item` 一律禁止）
- **不碰 bridge/daemon/编辑器**；纯离线
- pytest 必须 `--basetemp=.tmp_pt_631<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 文件；禁 `-n auto`；禁全量；能不用就不用
- 单条命令带超时（≤120 s），不并发 fan-out

## ④ 交付物与验收

每缝四件：

1. `outputs/hole631/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度 / 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**，
   按严重度排序；末尾 `## 存疑`
2. 每条洞 `FIX:` 一行（**不实施**）
3. `outputs/hole631/<a|b>/holes.json` —— schema `boardwise.hole631/1`，
   字段 `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole631/<a|b>/`

**硬要求**

- **631-A 必须交一张「应判 × 现判」核对表**：行＝值/支路（至少覆盖 RCD 电容耐压、放电电阻阻值、启动电阻阻值、
  反馈分压比、TVS 钳位电压、输出电容耐压、保险丝电流、公差），列＝「依据（文档条款/工程常识）」「现在读不读」
  「不判的后果」「是否已造反例」。表格之后**至少 2 条**最小反例（值非法却全绿的实跑读数）
- **631-B 必须交一张「pagecompiler 判据表」**：`_check_budget` 的每个字段、`_measure` 的每个指标、
  `_page_lock_failures`/`_reference_failures`/`_flow_cycle` 的每个拒绝条件，各自「在什么输入下会红」的实跑读数
- 每条洞必须有**实跑读数**；「读代码觉得会错」只能进 `## 存疑`
- 每条洞附变异说明：「把 X 行改成 Y，这条探针读数会变成什么」
- 洞表按严重度排序；**高**优先给「非法值全绿 / 页预算字段被忽略 / 锁与 keep-out 有洞 / 查不了被当通过」

## ⑤ 纪律与红线

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；对照历史用 `git show aa2cc69:path`
3. 零删除，临时目录不清理
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest
6. 不为让探针「过」改输入凑数
7. 单条命令带超时；循环串行
8. 探针写错就保留错误版本 + 修正版

## ⑥ 预算与交卷格式

- 每缝 **≤25 步或 ≤25 分钟**，先到先停
- 交卷正文 **≤1200 字**，含：开工/收工 sha256、跑过的命令、洞数（按严重度）、存疑条数、
  **核对表/判据表行数**、最重要一条的「命令 → 输出首行 → 应有」
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」

## 附：猎区（起点）

**631-A（应判缺口）**

- 文档依据：`docs/schematic-style-spec.md` 里 S-01…S-21 哪些条款其实**要求值**（耐压/阻值/比值/额定）
- 电气常识：TVS 钳位 < 母线 → 常态导通；电容耐压 < 母线 → 击穿；分压比与输出/基准不符 → 输出错；
  保险丝电流 < 负载 → 熔断；RCD 放电时间常数
- 已有能力：`core/values.py` 能解析哪些（`parse_capacitance_farads`/`parse_voltage_volts`/`parse_resistance_ohms`…）
  ——「能力有了但没人调」与「能力也没有」要分开记
- 反例：至少 24 V 母线 + 5 V TVS、12V→5V 的 1:1 分压、启动电阻 1 Ω、反馈分压比 10 倍偏差

**631-B（pagecompiler）**

- `_check_budget`：每个字段（页框、band、gaps、keepouts、grid、near_limit、channel、lane…）哪个被消费、哪个只存不读
- `compile_page`：多模块装不下时的行为（拒绝 / 静默丢模块 / 缩几何）、`min_candidates` 语义
- `_measure` / `_rankable`：指标缺失时的默认值（0？NaN？），排序是否可能把非法候选排第一
- `_page_lock_failures` / `_reference_failures` / `_flow_cycle`：各拒绝条件的必要性与漏判
- 与 `drawcompiler._page_keepouts` 的口径是否同源（622 的教训）
