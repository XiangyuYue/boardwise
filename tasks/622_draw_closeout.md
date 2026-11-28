# 任务书：622 — 绘制线收尾批（四小项 + 文档）

- 批号 **622**　日期 2026-11-25
- 来源：六批挖洞（565→572，138 条）复核后剩下的**可修项**。前三批与 570/571/572 已分别随 `76e0806`/`961b3b7`/`a539358`/`edb5d67` 提交；本批只收尾。
- 性质：**实现批**（不再是纯挖洞）。每条都要**先红**：先落一条会红的用例，再改代码，再复跑绿。

## ① 前因后果（每条都带实测依据）

| # | 项 | 依据（谁在什么时候测到的） |
|---|---|---|
| 1 | `placement.py:8615` 的 pin-tip 修复趟仍按标量能量选解 | `571-C-1` 复核（`outputs/fix-verify/571/TRIAGE.md` §1）：`_best_of:8753` 已改用 `_selection_key`/`_key_better`，但 `:8615` 仍是 `if healed_energy < energy - 1e-9`。后果：修复后的解若带硬违规却更便宜，仍会顶掉干净解 |
| 2 | `drawcompiler.py:23498 / 24727 / 32989` 仍 `keepouts=ctx.budget.keepouts` | `571-G-3` PARTIAL（同上 §1、§4）：只有岛页路径（`:19942` 附近 `_island_keepouts`）自派生标题栏；这三处是**非岛页** builder。**先查可达性**再决定修法 |
| 3 | `patchpin` docstring 写「twelve call sites」，实为 **11** | `571-D-1` 复核（§2）：`live_pin_nets` 调用点在 `a539358` 与 `961b3b7` 行文本全同、仅行号漂移 |
| 4 | `cli._draw_same_box` 用 `zip`，长度不等的盒前缀相同即判「同一张页」 | `565-S3-3`（suspect，`outputs/hole565/s3/`）：`PERSISTENCE`/`S-01` 两处用到；未找到生产入口能产短盒，但函数本身不设防 |

## ② 当前树状态（开工先复核）

| 项 | 读数 |
|---|---|
| HEAD | `edb5d67 fix(draw): close hole572 draw-line holes and exempt declared pair carriers` |
| 本批要改的四个文件 | `src/boardwise/engines/placement.py`、`src/boardwise/engines/drawcompiler.py`、`src/boardwise/engines/patchpin.py`、`src/boardwise/cli.py` —— 相对 HEAD **干净**（`git status` 无这些路径） |
| 树里**别人的**未提交改动（禁碰） | `src/boardwise/core/measure.py`、`engines/router.py`、`parsers/epru.py`、`parsers/epro2_model.py`、`rules/pcb/ipc.py`、`docs/{handoff,rust-platform,testing-doctrine}.md`、`tasks/{TASKMAP,draw-line,review-line}.md`、`tests/{_process_guards,test_126a*,test_193*,test_201f*,test_540c*,test_owner_rules,test_candidate_draw}.py`、`contracts/differential/*`、`contracts/module-owners.json` |
| 已提交相关批 | `76e0806`（565/566-569 部分）、`a539358`（570）、`961b3b7`（565/571）、`edb5d67`（572） |

开工先 `git rev-parse HEAD` + 记你要改的每个文件的 sha256；收工再复算一次并写进报告。

## ③ 文件域与禁触清单

**622-A（placement）**
- 允许改：`src/boardwise/engines/placement.py`（只动 `_best_of`/`_selection_key`/`_key_better` 周边与 `place` 里那处修复趟判断）；新建 `tests/test_622_placement_repair_selection.py`
- 做法：把 `:8615` 的比较改成与 `_best_of` 同一把尺（建议抽一个纯函数 `_repair_beats(healed_terms, current_terms) -> bool`，内部 `_key_better(_selection_key(healed), _selection_key(current))`；`place` 只调用它）。**不许**改 `_energy` 的权重、不许改退火温度/随机数、不许改返回结构。
- 先红用例：`healed` 含一条 hard 项、总标量更小 → `_repair_beats` 必须 False；`healed` 全软且更小 → True；两者都 clean 且 healed 更小 → True。另加一条**整链**用例：monkeypatch `_anneal_with_seed` 让修复趟返回带 hard 的更便宜解，断言 `place()` 不采纳（保留原 state）。

**622-B（drawcompiler + patchpin 文案 + cli 小守卫）**
- 允许改：`src/boardwise/engines/drawcompiler.py`、`src/boardwise/engines/patchpin.py`（**只改 docstring**）、`src/boardwise/cli.py`（**只改 `_draw_same_box`**）；新建 `tests/test_622_closeout_guards.py`
- 先做**可达性调查**（写进报告）：`:23498/:24727/:32989` 三处所在的 builder 在什么条件下被调用、调用时 `ctx.budget.page_box` 是否可能非空。
  - 若**可达**：按岛页同一修法派生（`pageframe.title_block_keepouts(ctx.budget.page_box)` 并进 keepouts），并在测试里用「小页框 + 声明 page_box」复现「盒进标题栏」变红。
  - 若**不可达**：**不改逻辑**，在代码处加一行注释说明「为什么这条路径没有 page_box」（引用调查证据），并写一条测试/断言把该前提钉住（例如该 builder 的入口签名或调用点不收 page_box）。报告必须写清结论与证据。
- `patchpin`：数一遍 `live_pin_nets(` 的调用点，把 docstring 的「twelve」改成实数；不动代码。
- `_draw_same_box`：长度不等直接 `False`（`if len(left) != len(right): return False`），保持等长行为逐字不变；先红用例：`(0,0)` vs `(0,0,1169,826)` 必须 False，`(0,0,1169,826)` vs 自身 True。

**禁触**：`src/boardwise/**` 其余文件、`connector/**`、`dsh-plugin/**`、`contracts/**`、`docs/**`、`tests/**` 既有文件（只许新建上面两个测试文件）、`evidence/**`、`tests/fixtures/**`、`outputs/**`。改别人的未提交文件 = 直接判废。

## ④ 交付物与验收

1. 每条：**先红日志**（`pytest <新用例> -q` 的 FAILED 行逐字）+ 改后绿（passed 行）+ 至少一次**变异**（你自己把修复改坏、确认新用例转红、`cp`+`sha256` 复原）。
2. `tests/test_622_placement_repair_selection.py`、`tests/test_622_closeout_guards.py` 两个新文件。
3. 报告 `evidence/622/{A,B}.md`：文件 sha256（改前/改后）、先红/绿/变异三段读数原文、`#2` 的可达性结论与证据。
4. 跑测命令（本机必须这样跑，否则 basetemp 会被宿主 ACL 打成假红）：
   ```powershell
   $env:PYTHONPATH="E:\boardwise\.tmp_565b\pytest_env"
   .venv/Scripts/python.exe -m pytest tests/test_622_*.py -q --basetemp=.tmp_pt_622_a
   ```
   再跑**受影响邻域**（各自点名）：A 跑 `tests/test_201b_placement.py`、`tests/test_201f_admissible_heuristic.py`（只读跑，不改）；B 跑 `tests/test_110*`/`tests/test_169*` 里与 drawcompiler keep-out 相邻的点名文件（自己找 2 个，写清名字）。
5. **不写全量、不加 `-n`、不 skip/xfail、不改宽既有断言**。

## ⑤ 纪律与红线

- **不动 git**（不 add/commit/checkout/restore/stash/push）；**不删任何文件**；不碰 bridge/daemon/编辑器/真机。
- 只改 ③ 列出的文件；别人的未提交改动碰一下就算废批。
- 测试不得做成表面绿：新用例必须在**未改代码时先红**（把红日志原样贴进报告），变异必须自己先做一遍。
- 报告里所有结论句都要带读数；不许写「已修复」而无命令与输出。
- 收工把探针/日志放 `.tmp_622/`，正式证据放 `evidence/622/`。

## ⑥ 预算与交卷格式

- 每个子批 **≤30 步或 ≤25 分钟**，先到先停。
- 交卷正文 ≤800 字：`环境读数（HEAD + 文件 sha256）` → `每条：先红 / 绿 / 变异` → `#2 可达性结论` → `未做项`。
- 主代理会独立复跑新用例 + 自己做一次变异复验；**子代理自报不算验收**。

## ⑦ 文档批（622-C，A/B 完成后由主代理另派）

- `evidence/622/REPORT.md`（汇总 A/B + 本批结论）
- `PROGRESS.md` 追加一节（只追加、不改别人的 600R/621 行）
- `docs/handoff.md` 顶部路由更新（当前 HEAD、剩余未闭合项清单）
- `tasks/TASKMAP.md` 新增 `| 622 | ... |` 行（先看表尾现状，不重排）
- `tasks/draw-line.md` 的「当前落点」段更新
- 追加后每条都 `grep -c` 一次防双写；不重排、不格式化别人的段落。
