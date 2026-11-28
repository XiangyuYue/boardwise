# 任务书：623 — 绘制线挖洞第七批（上游两面：值解析 / 意图→草稿，只读）

- 批号 **623**　日期 2026-11-26　承接 565/566/567/568/569/570/571/572（138 条洞，已全部修复）
- **性质：只读挖洞。只提交可复现问题，不修、不写生产代码与测试、不落画布、不碰真机。**
- 两条缝并行，文件域**不重叠**：缝 A 只碰 `core/values.py`，缝 B 只碰 `engines/intentproposer.py` + `engines/islandproposal.py`。

## ① 前因后果

前六批把画布链的**下游**挖透了：编译（drawcompiler）、布局（placement/islandlayout/pagecompiler）、
闸门（readability/drawlint）、落图（drawapply/engines.draw）、预览（svgpreview）、CLI 契约、
connector 回读、证据回放。138 条洞全部 FIXED，下游再抽的话密度已经很低。

本批换到**上游**，理由是引用矩阵（扫 `outputs/hole565…572` + `outputs/fix-verify` 共 152 份
md/json，按 `.py` 文件名聚合，对照 `src/boardwise/{engines,core,commands}` 98 个模块）：

| 面 | 体量 | 洞报告引用 | 测试引用 |
|---|---|---|---|
| `core/values.py`（值/MPN 解析） | 100 KB | **0** | 15 个测试文件 |
| `engines/intentproposer.py`（`draw propose`） | 42 KB | **0** | **0** |
| `engines/islandproposal.py` | 47 KB | **0** | **0** |
| 对照 `cli.py` | 68 KB | 397 | — |
| 对照 `drawcompiler.py` | 1.5 MB | 126 | — |

两块面为什么值得挖：

1. **值解析是图面文字的源头。** `docs/draw.md` 落图第⑦步「写 Value」逐件声明，图上印什么值
   由 `values.py` 决定；同一份解析还喂 BOM、rail rating、decap、part kind。把 `1M` 读成毫欧、
   把 `4R7` 读成 47，图上是错的字，下游全部读数都对不上——属于"机器全绿但图是错的"。
2. **`draw propose` 是「意图→画法」的入口**（`docs/draw.md:1643`，109 A4，纯离线）：
   合同 → PresentationSpec 草稿。它是**唯一零测试**的绘制入口（`grep -l boardwise.engines.intentproposer tests/*.py` = 0）。
   草稿结构非法或丢模块时，compile 只能照着错草稿出图，用户看到的第一张图从入口就错了。

## ② 当前树状态（开工复核）

- HEAD **`edb5d67 fix(draw): close hole572 draw-line holes and exempt declared pair carriers`**
- 工作树**混合未提交**。本线 622 批未提交：`src/boardwise/cli.py`、`engines/drawcompiler.py`、
  `engines/patchpin.py`、`engines/placement.py` + `tests/test_622_*.py` + 5 处文档。
- 别人的未提交改动（一律不碰）：`core/measure.py`、`engines/router.py`、`parsers/epru.py`、
  `parsers/epro2_model.py`、`rules/pcb/ipc.py`、`docs/{handoff,rust-platform,testing-doctrine}.md`、
  `tasks/{TASKMAP,draw-line,review-line}.md`、`tests/{_process_guards,test_126a*,test_193*,test_201f*,test_540c*,test_owner_rules}.py`、
  `core/{designjson,libraryjson,modeljson,measuremath,reviewmath}.py`、`rules/reviewmath.py`、`blocklib` 无关新增。
- 被审文件 sha256（**开工与收工各算一次**，中途变了要在报告里标出结论对应的版本）：

| 文件 | SHA-256 |
|---|---|
| `src/boardwise/core/values.py` | `2CD2F3F2BF954C87E88E87DA29372BEED0548824FF789A7B1857A39CA5ECD92F` |
| `src/boardwise/engines/intentproposer.py` | `37800AF422111D5ED483214E266782F10B1D85DB4C364C661CA3BC7AEEF5927A` |
| `src/boardwise/engines/islandproposal.py` | `48B29257CC93599225333D4E6F824672E7D645A411BAEB3DF1A0A53450919C63` |

- **跑 CLI 只用** `.venv\Scripts\boardwise.exe`（`python -m boardwise` 不存在，exit 1）。
  `boardwise draw propose --intent PATH [--circuit PATH] [-o PATH] [--json PATH]`，退出码 0/2/5。

## ③ 文件域与禁触清单

**缝 A（值解析）**

- 只读：`src/boardwise/core/values.py`（可通过 `from boardwise.core.values import …` 调函数）
- 可写（仅新建）：`.tmp_hole623/a/**`、`outputs/hole623/a/**`

**缝 B（意图→草稿）**

- 只读：`src/boardwise/engines/intentproposer.py`、`src/boardwise/engines/islandproposal.py`、
  `src/boardwise/cli.py`（只看 `_cmd_draw_propose`）、`src/boardwise/core/designintent.py`、
  `src/boardwise/core/presentationspec.py`、`docs/draw.md`（1640–1700 段）
- 只读输入：`blocklib/intents/robot-ctrl-foc.intent.json`（1836 B）
- 可写（仅新建）：`.tmp_hole623/b/**`、`outputs/hole623/b/**`

**两缝共同禁触**（碰了就是把未提交改动卷进结论，或直接把树改坏）：

- `src/**` 任何修改、`tests/**`、`docs/**`、`tasks/**`（除本任务书只读）、`evidence/**`
- `outputs/hole565`…`outputs/hole572`、`outputs/fix-verify/**`（历史证据，只读都不必）
- `tests/fixtures/**`、`scripts/**`、`connector/**`、`dsh-plugin/**`、`rust/**`、`blocklib/**` 的写
- git 任何写：`add`/`commit`/`checkout`/`restore`/`stash`/`clean`/`push`（`log`/`show`/`status`/`diff` 只读可以）
- 任何删除：`rm`/`unlink`/`Remove-Item` 一律禁止（临时文件也不删）
- **bridge/daemon/编辑器**：本批纯离线，不许 `boardwise bridge`、不许起 daemon、不许碰任何真机工程
- pytest 一律带 `--basetemp=.tmp_pt_623<a|b>` 且先设 `$env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"`；
  单 run ≤2 个文件；禁 `-n auto`；禁全量

## ④ 交付物与验收

每缝产出四件：

1. `outputs/hole623/<a|b>/REPRO.md` —— 每条六栏：**编号 / 严重度（高·中·低）/ 一句话 / 文件:行 / 因果 / 复现命令→实测 vs 应有**
2. 每条洞带 `FIX:` 一行（指向具体改法，**不实施**）
3. `outputs/hole623/<a|b>/holes.json` —— schema `boardwise.hole623/1`，字段
   `id / severity / title / file / line / cause / repro / observed / expected / fix`
4. 探针脚本落 `.tmp_hole623/<a|b>/`，报告里写清脚本名与调用命令

**硬要求：**

- 每条洞必须有**实跑读数**（`observed` 是命令输出原文首行，不是「读代码觉得会错」）
- 每条洞写一句**变异说明**：「把 `X` 行改成 `Y`，这条探针读数会变成什么」——用来证明探针钉的是因果，不是巧合
- 没跑通的、只有怀疑的，单列 `## 存疑（不进洞表）`，不许混进洞表
- 洞表按严重度排序，**高**优先给「用户会看到错值/错图」的条目

## ⑤ 纪律与红线

逐条写死，违一条即整批作废：

1. 只读挖洞，不改一行生产代码、不加测试、不落画布
2. 零 git 写；如需对照历史，用 `git show HEAD:path` 只读
3. 零删除，临时目录不清理（交卷时列路径即可）
4. 不碰真机、不起 daemon、不调 bridge
5. 不跑全量 pytest；聚焦测试也必须按 ③ 的 basetemp/PYTHONPATH 规则
6. 不为了让探针「过」而改输入凑数；不接受「读了代码感觉不对」当洞
7. 单条命令带超时（≤120 s），不并发 fan-out
8. 发现自己的探针写错，把错的和改后的都留在报告里（不抹掉痕迹）

## ⑥ 预算与交卷格式

- 缝 A：**≤25 步或 ≤20 分钟**；缝 B：**≤25 步或 ≤20 分钟**，先到先停
- 交卷正文 **≤1200 字**，必须含：每条洞一行摘要 + 最重要一条的「命令 → 输出首行 → 应有」
- 必须报：开工 sha256、收工 sha256、跑过的命令、洞数（按严重度）、存疑条数
- 到点没挖完就交「已完成 + 剩余 + 下一步最小动作」，不许扩项续命

## 附：两缝的猎区（不是穷举，是起点）

**缝 A（`core/values.py`）**

- 量级与小数点：`1M` vs `1m`、`4R7`/`0R`/`R01`/`2R2`/`3K3`/`10K5`/`220R`、`1e3`/`1E3`
- EIA 与拼写：`104`/`103`、`4u7`/`1n5`/`n10`、`0.1uF`/`100nF`/`100NF`/`100n`
- 尾部噪声：`±1%`/`1%`、`100V`/`50V`、`X7R`/`NP0`、`0603`、TDK 厚度尾、外来单位码、非 EIA 记法
- 双路一致：同器件的 `Value` 与 `MPN` 是否同量级；`decode_eia_3digit` 与 `parse_capacitance_farads` 是否同值
- 边界：空串/纯空白/超长/全角数字/上下标/负值/`inf`/`NaN`/科学计数溢出/纯符号
- 静默错判（重点）：既不抛错也不返回 `None`、但值明显错——这是最高价值的洞

**缝 B（`draw propose`）**

- 结构：draft 用 `core.presentationspec` 自己 load 一遍（closed schema）；未知键/类型错/空 `modules`/
  重复 module id/同一 part 进两个 module/`core` 指向不存在的 part
- 入口边界：空 intent（0 blocks）必须 exit 5 **且不写文件**；重复 block id；超长/中文/emoji 块名；
  block 里 0 个可识别 part；给了 `--circuit` 但 part 不在网表
- 语义：`_propose_branch_order` 从 contract prose 读 `tvs`/钳位/泄放 的误读；角色未定时 `_direction` 的行为；
  `_undetermined_why` 是否点名真实原因（R3：不许静默猜）
- 确定性：同输入两次输出逐字节相同
- 接口：把 draft 喂 `draw compile`（离线，需 circuit + profiles；成本高就只做 schema load，并在报告注明）
- `islandproposal.py`：先用 `grep` 找它的生产入口（谁调用、哪个命令），再照上面四类挖
