# 645 复验：四笔已提交的「debug」是否引入新洞（wave 29）

## ① 前因后果

用户 2026-11-28 16:19 的指令原文：**「可以派一批子代理确认一下已提交的debug是否会产生新的漏洞」**。

背景：修复线（xianyuyijinban）在 2026-11-28 14:44–16:04 连提四笔，全部对应挖洞线 631B / 633B 的待修洞。挖洞线的规矩是**只判洞、不修**，所以这批的唯一任务是两个判断：

1. 四笔提交是否真的堵上了它们声称堵的原洞；
2. 四笔提交是否在别处开出**新洞**（含：新拒绝误伤合法输入、新提示永远不出现/永远出现、新字段破坏往返或位置构造、异常类型从「具名拒绝」退化成裸抛）。

上一批 642 对 633B 的 `STILL` 结论基于 `978df5c`，而那之后 presentationspec 又前进了两笔（`de90be0`、`a892052`），**旧结论不能直接沿用**，必须按新基线重判。

主代理 2026-11-28 16:26 已亲测到一条**新洞候选**（子代理必须独立复现，不许照抄结论）：

```
_check_budget(PageCompileBudget(page_box=(0,0,600,400), grid=10**400))
-> UNCAUGHT OverflowError: int too large to convert to float
```

`grid` / `module_gap` / `frame_padding` / `gap_ladder=(10**400,)` 四项全中。若成立，这正是 631B-01 要消灭的「输入问题裸抛」，只是异常类型从 `ValueError` 换成了 `OverflowError`——即修复没闭合契约，只是换了崩法。

## ② 当前树状态

- HEAD = `9ffc622`（`fix(pagecompiler): three things that were true and unsaid (631B disclosure half)`），2026-11-28 16:04:35。
- `git log b981d8e..HEAD` 恰好四笔（父链已核）：

| 提交 | 时间 | 主题 | 声称对应的洞 |
|---|---|---|---|
| `de90be0` | 14:44 | presentationspec part 2：模块 `role` 可选；flow 幽灵边具名拒 | 633B-02、633B-04 |
| `a892052` | 15:23 | presentationspec：新增 `sharedParts` 文档键（partial） | 633B-05（部分） |
| `0559964` | 15:48 | pagecompiler：四个预算输入先判后答 | 631B-01、04、05、07 |
| `9ffc622` | 16:04 | pagecompiler：三条「真但没说」 | 631B-02、03、06 |

  父链：`de90be0^=b981d8e`、`a892052^=de90be0`、`0559964^=a892052`、`9ffc622^=0559964`。

- 工作树是**混合脏树**（别人的在途改动，不许碰）：
  - `M src/boardwise/engines/pagecompiler.py`（+19 行，**未提交**）= 633B-01 的 sidePreferences「未使用词表」note。它与本批四笔无因果关系，但**645-B 的所有读数都跑在它之上**，REPRO 里必须披露这一行。
  - `M src/boardwise/core/measure.py`、`M engines/router.py`、`M parsers/{eprj3,epro2_model,epru}.py`、`M rules/pcb/ipc.py` = 621 系列在途，与本批无关。
  - `src/boardwise/core/presentationspec.py` **干净 = HEAD**，645-A 的读数无污染。
  - 四笔自带的测试文件（`tests/test_631b_pagecompiler_inputs.py`、`tests/test_631b_disclosure.py`、`tests/test_633b_presentationspec.py`，以及被 `de90be0` 改过的 `test_053a_specs.py` / `test_056_pagecompiler.py` / `test_098_ic_periphery.py` / `test_113_flyback_grammar.py`）**都不在 `git status` 列表**，盘上即 HEAD 版本，可直接跑。
  - `?? docs/debug.log` 是 11-16 的 crashpad 日志，与本批无关，别当线索。

## ③ 文件域与禁触清单

| | 645-A（presentationspec） | 645-B（pagecompiler） |
|---|---|---|
| 可读（只读） | `src/boardwise/core/presentationspec.py`；`tests/test_633b_presentationspec.py`；`test_053a_specs.py`；`test_056_pagecompiler.py`；`test_098_ic_periphery.py`；`test_113_flyback_grammar.py`；以及 src/tests 下一切**引用** `flow` / `role` / `sharedParts` 的文件 | `src/boardwise/engines/pagecompiler.py`；`tests/test_631b_pagecompiler_inputs.py`；`tests/test_631b_disclosure.py`；`tests/test_620a_replay_engine_current.py`；`tests/test_540_cli_draw.py`（只读） |
| 可写 | `outputs/hole645/a/`（REPRO.md + holes.json）、`.tmp_hole645/a/` | `outputs/hole645/b/`（REPRO.md + holes.json）、`.tmp_hole645/b/` |
| 唯一允许新建的文件 | 上述两个目录内的文件 | 同上 |

**禁触（逐项）**：

1. **任何 `src/` 与 `tests/` 的写操作**——本批**不做源码变异**。理由：`pagecompiler.py` 上压着别人未提交的 +19 行，变异一旦没恢复就是毁人工作；本批复验只靠黑盒读数和 `git show <父提交>:<路径>` 导出的旧版模块做差分。
2. 其他批的产物：`outputs/hole5xx/`、`outputs/hole6xx/`（非 645）、`evidence/`、`tests/fixtures/`、`docs/`、`tasks/TASKMAP.md`。
3. 任何 git 写：`add` / `commit` / `checkout` / `restore` / `stash` / `reset` / `clean`。只读的 `git show` / `git log` / `git diff` 允许。
4. 任何删除命令（`rm` / `del` / `Remove-Item` / `unlink`），包括临时文件。
5. 真机 / bridge / daemon：本批**完全不需要**，不许起。

## ④ 交付物与验收

每缝两个文件：

**`outputs/hole645/<缝>/REPRO.md`**，每条发现一节，必须含：

- 洞号（`645-A-01` / `645-B-01` …）、一句话结论、严重度（高/中/低）；
- **可原样复跑的命令**（单行、含 `cd E:\boardwise`、含解释器路径 `.venv/Scripts/python.exe`）；
- **实测输出原文**（截断只许截中间，保留首尾与异常类型/消息）；
- **应有**（按哪份文档契约/哪条 commit message 的承诺）；
- 若为「新洞」：**父提交上的读数**（用 `git show <父>:<路径>` 导出旧版模块复现），证明不是既存；
- 若是「原洞已修」：父提交上同一命令的输出。

**`outputs/hole645/<缝>/holes.json`**：

```json
{"batch": "645", "seam": "a|b", "baseline": "9ffc622",
 "holes": [{"id": "645-B-01", "severity": "高|中|低",
            "verdict": "NEW_HOLE|FIX_CONFIRMED|FIX_UNPROVEN|OUT_OF_SCOPE",
            "claim": "一句话", "evidence": "REPRO.md#锚"}]}
```

**验收硬要求（缺一条即退回）**：

1. 每条「原洞已修」的判定，必须有**一条对照读数**：合法输入（旧行为下正常编译的那种）在新代码上**仍不报错、不冒新 note**。只证明「非法输入被拒」不叫修好——全拒也能过。
2. 每条「新洞」必须给出**父提交上的旧读数**，证明是这四笔引入的，不是既存。
3. 新 note / 新拒绝的**文案必须与代码实际理由一致**：note 说「inset by PAGE_MARGIN」就要去读钳制代码确认真是 `PAGE_MARGIN`；说「sort last」就要确认排序键第一位真是 legality。
4. 测试绿不算验收：要报出**跑了哪几条测试、passed 数**，并说明这些测试断言的是拒绝消息/异常类型，还是只断言「不抛」。

## ⑤ 纪律与红线

- 零 git 写、零删除、零 `src`/`tests` 写、零真机（见 ③）。
- pytest **只跑聚焦文件**，必带 `--basetemp=.tmp_pt_645a`（或 `645b`），**禁 `-n auto`**，禁全量；单次 pytest 最多 2 个文件。
- 探针一律单进程、单文件放 `.tmp_hole645/<缝>/`，不许线程池/multiprocessing。
- 结论词只用：`NEW_HOLE` / `FIX_CONFIRMED` / `FIX_UNPROVEN` / `OUT_OF_SCOPE`，五选一，不许自造。
- 复合型发现（一半真一半假）必须**拆条**，不许用一句「部分成立」糊过去。
- 读数与代码不一致时**以读数为准**，并把矛盾写进 REPRO（矛盾本身可能就是洞）。
- 遇到需要改 src 才能判断的问题：**停**，写进 REPRO 的「未验」段，交回主代理。
- 不碰 `outputs/hole645/` 以外任何 outputs；不写 `PROGRESS.md` / `TASKMAP.md`（主代理统一收口）。

## ⑥ 预算与交卷格式

- 上限：**25 步 / 25 分钟**，先到先停；接近上限立即交卷，不许扩项。
- 最终答复 ≤2000 字，结构固定：
  1. 一句话结论（这批总共几条新洞、几条原洞确认已修）；
  2. 表：`洞号 | 严重度 | 结论词 | 一句话证据`；
  3. 原洞判定表（631B/633B 各条 → FIX_CONFIRMED/FIX_UNPROVEN + 对照读数一句）；
  4. 未验项与原因；
  5. 纪律声明（跑了哪些测试、passed 数、`git status` 里你只写了哪两个目录）。
- 详细命令与输出放 REPRO.md，不塞进答复。
