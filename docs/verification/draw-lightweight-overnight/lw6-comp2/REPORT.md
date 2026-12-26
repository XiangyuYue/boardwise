# LW6-COMP2：`drawcompiler.py` 残余 `soft_floor` / `feedback` / 非硬 readability 拒图净删

- 任务：`LW6-COMP2`（Wave 6a 纯离线），worktree `E:/boardwise/.tmp_wt/lw6_comp2`，分支 `task/lw6-comp2`，基线 `9aed12e4d5bac27a0da99cf8cc9a1c085173855a`（含 LW2 减重）。
- 纯离线：全程 `BOARDWISE_NO_AUTO_DAEMON=1`、`PYTHONPATH=<wt>/src;<wt>`，未触碰 bridge/daemon/立创，未跑 `draw apply`，未改 `pagecompiler.py` / `readability.py` / `agentadjusted.py` / `tests/**`。
- 行数（`git diff --numstat`）：`src/boardwise/engines/drawcompiler.py` **+18 / -96（净删 78 行）**，36392 行 → 36314 行；`docs/draw.md` numstat `4	0	docs/draw.md`。`drawcompiler.py` `deletions > insertions` 达标，`python -m py_compile` exit 0。

## 1. 侦察清单与改法

### 1.1 实际删改（均在 `drawcompiler.py`）

| 位置（原行号 / 所在函数） | 检查什么 | 改后行为 |
|---|---|---|
| 原 22034–22035 `_try_island_variants` | `if feedback is not None` 时 `refusing, tolerated = list(checked.hard_violations), []`：feedback 重试把 LW2 已容忍的非 5 硬 readability 项重新全部判硬拒 | 整段删除（2 行），feedback 不再覆盖 `island_gate_violations` 过滤 |
| 原 22045–22069 `_try_island_variants` | `readability.soft_floor_violations` 样式软底（S-11 交叉率 2%、S-09 平均折角 ≤1 / 单线 ≤2、S-21 文字间距 ≥2），`soft_floor and not refusing` 直接 `layout-unsat` 拒整页 | 整段删除拒图分支（含旧注释 25 行），不再调用 `soft_floor_violations`、不进 `rejected` |
| 原 22070–22088 `_try_island_variants` | `if refusing:` 分支内拼 `soft_floor` 违例数/首条文案与 `soft_floor` violations | 收窄为只按 `refusing`（5 硬 kind）报 reason/detail/violations（净删 8 行） |
| 原 22100–22118 `_try_island_variants` | flyback feedback 多 pass 回路：error-amp 穿本体硬拒后调 `flyback_feedback_block` 并递归重跑 `_try_island_variants`（`feedback=block`）整页重搜索 | 整段删除多 pass 递归重排（19 行），记录硬拒后直接 `return`。签名 `allow_feedback`/`feedback` 形参与显式传 `feedback` 时的 `_feedback` kwarg/note 保留（兼容 `test_520m*` 等直接调用方不 TypeError） |
| 原 21804–21806 `_try_island_variants` docstring | 旧 flyback feedback 二次重试说明 | 同步改为只跑一次、无 feedback 重排与 soft_floor 拒（净删 1 行） |
| 原 25636–25648 `_build_path_first_variant` | service 早退分支把全部 `checked.hard_violations` 直交 `_gate_failure` 拒候选（绕开 `_build_one_variant` 尾部 LW2 过滤） | 改经 `single_module_gate_violations` 过滤，只把 `refusing`（5 硬 kind）交 `_gate_failure`；非硬项 `tolerated=tolerated` 进 `_Built` 并由 `_record_built_candidate` 写 `evidence.notes`（+1 行） |
| 原 36016–36023 `_build_service_group_variant` | joint service 早退分支同上，全量 `checked.hard_violations` 直交 `_gate_failure` | 同上收敛到 5 硬 kind、非硬进 `tolerated`/`evidence.notes`（+1 行） |
| 原 27425 `GATE_REFUSAL_KINDS`、原 27475–27488 `_gate_failure` | `KIND_REQUIRED_PIN_NOT_CONNECTED → FAILURE_FACTS_MISSING` 映射与 14 行分支；三处 `_gate_failure` 调用点收敛后不再可达 | 净删死映射 1 行 + 死分支 14 行；`nc-pin-connected`（circuit-invalid）、`user-lock-violated` 硬拒分支原样保留 |

### 1.2 审计但未改的项与原因（保留电气/物理硬底线）

- `GATE_HARD_KINDS`、`single_module_gate_violations`、`island_gate_violations`、`_build_one_variant` 尾部 LW2 终闸：LW2 已做好，按任务书未动。5 硬 kind（`netlist-partition-mismatch`/`nc-pin-connected`/`wire-through-body`/`out-of-page`/`user-lock-violated`）全部保留硬拒。
- 入口电气与输入事实校验：`facts-missing`（`localLabelObligations` 等电路/标签事实）、`circuit-invalid`、`library`/`ReadabilityError` 事实错误、`check_grammar` 声明合同、`_region_failure`/`_overflow` 出框与区域重叠均未触碰；`net_name_problems` 在本文件 grep 0 命中。
- `_interrow_shunt`（原 24651）与 `_ground_shunt_repair`（原 24431、24506）：候选已产出后的**可选局部下拉/接地支路改读优化**，`return None` 时原 `built` 照常交付，从不调 `_gate_failure`、不写 `result.rejected`；其中 `built.tolerated` 早退只是「已有文字软记录就不额外移动下拉电阻」，不杀候选，故未动。
- `_try_pad_row_repair`（原 21189）与 21386 local-seat retry 的 `built.checked.hard_violations`：LW2 刀 4 已删其调用点，属当前不可达私有死代码，为避免无收益 diff 未删（留后续死代码清理批）。`_bank_text_repair` 后 `review.hard_violations`（原 27029）仅决定是否采用文字微调，不通过就保留原 `plan`，也不拒候选。
- `pagecompiler.py` 的 `_record_soft_floor` 与页级模块闸：任务书明令禁改、不在文件域，未动。

## 2. 纯离线冒烟 before / after 实测读数

- 脚本 `.tmp_lw6c/smoke.py`：单进程串行 `subprocess.run` 调 `draw compile`，每次 `timeout=90s`。原始读数 `.tmp_lw6c/before.json`、`.tmp_lw6c/after.json`（已汇总入 `metrics.json`）。
- fixture 命令（照抄 LW2 REPORT）：`python -m boardwise.cli draw compile --circuit <C> --presentation <P> --profiles tests/fixtures/rc_replay/inputs/profiles.json --out <dir> --json <dir>/result.json`（LW2 不带 `--page-box`）。
- DEV-02 参数：`--circuit E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json --presentation .../presentation_p3_sp_pinGap.json --profiles .../profiles.json --page-box 0,0,1170,825`（`...` 同为 `E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages`）。
- 单元格：`rc / ok / 候选数 / 墙钟秒数`。

| 用例 | before | after | 失败原因（前后一致） |
|---|---|---|---|
| ascii.circuit.json + t0.presentation.json | 0 / True / 3 / 5.23s | 0 / True / 3 / 3.11s | - |
| out.circuit.json + t3.presentation.json | 0 / True / 2 / 5.73s | 0 / True / 2 / 2.41s | - |
| ascii.circuit.json + t2a.presentation.json | 0 / True / 1 / 4.85s | 0 / True / 1 / 2.50s | - |
| ascii.circuit.json + t3.presentation.json（故意错配负控） | 5 / False / 0 / 3.20s | 5 / False / 0 / 1.17s | facts-missing:None:PresentationSpec.localLabelObligations names 'OUT', which the circuit does not de |
| DEV-02 circuit.json + presentation_p3_sp_pinGap.json（--page-box 0,0,1170,825） | 5 / False / 0 / 5.56s | 5 / False / 0 / 3.71s | layout-unsat:modules[can_phy]:module 'can_phy' (grammar 'mixed-island') could not be drawn: net 'GND |

- fixture 候选结论：三组可编译 fixture 候选数持平（`ascii+t0` 3→3、`out+t3` 2→2、`ascii+t2a` 1→1，`ok=True` 不变）。负控 `ascii.circuit.json`+`t3.presentation.json` 前后均 `rc=5`/`ok=False`/0 候选，报 `facts-missing`（`localLabelObligations` 点名电路未声明的 `OUT` 网，逐字原文见 `metrics.json`），入口事实硬拒未被放宽。
- DEV-02 如实结论：前后均 `rc=5`、`ok=False`、0 候选，拒因一致：`layout-unsat` / `modules[can_phy]`，`GND2` 第 3 簇 rail 旗标在 `_flag_pins` 找不到不压本体/文字/别网导体的旗座（069 sec.7）。该输入走 `pagecompiler` 多模块页级路径（模块视图不进 `_try_island_variants`），`_flag_pins` 属构造期旗座物理搜索，按边界未动；整图仍走 `agent-adjusted` 主链。

### 2.1 多岛 `dc.compile`（`_try_island_variants` 真实路径）对照

因 rc_replay 的 `t*.presentation.json` 全部 `islands=0`（走单模块），另用 `blocklib/specs/` 只读规格在独立子进程跑 `dc.compile`（`max_candidates=16`），进程内计数 `readability.soft_floor_violations` 调用次数（Python 复制文件做 swap，测后 SHA-256 校验恢复 patched 文件，未用 git restore/checkout）：

| 规格 | 有效岛数 | before ok / ranked / soft_floor 调用 / 秒 | after ok / ranked / soft_floor 调用 / 秒 |
|---|---|---|---|
| flyback_uc3845（5 岛黄金板） | 5 | True / 1 / **1 次** / 1.749s | True / 1 / **0 次** / 0.678s |
| ch340_serial（单岛对照） | 1 | True / 1 / 0 次 / 0.726s | True / 1 / 0 次 / 0.869s |

- 因果证据：5 岛 `flyback_uc3845` 改动前在 `_try_island_variants` 调 1 次 `soft_floor_violations`（黄金板自身达标故未触发 softRej，非黄金多岛板超 S-09/S-11/S-21 即被软底拒），改动后同路径 `soft_floor_violations` **调用降为 0 次** 且 `ok=True`、`ranked=1` 不变；`ch340_serial` 走单模块本就不调，前后 `ok=True`、`ranked=1` 一致。

## 3. `docs/draw.md` 同步与唯一 pytest

- `docs/draw.md` 在 LW2 两处轻量段旁原位新增两段补充（`## Preflight` 轻量段后、`## 落图 SOP 与机器闸` 轻量主链段后），未改任何既有行；改动前后所有含 `preflight`（忽略大小写）的既有行逐字相等，`## Preflight` 标题顺序不变。
- 唯一 pytest：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw6_comp2 --mode quick tests/test_doc_claims.py` → **exit 0**；尾部输出：`[quick-091c7a7cef] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\lw6_comp2 --confcutdir=E:\boardwise\.tmp_wt\lw6_comp2 --basetemp=.tmp_pt_release_14e5bbe4a50a tests/test_doc_claims.py | .....................................................................ss. [ 58%] | ...................................................                      [100%] | 121 passed, 2 skipped in 4.77s | L0 quick passed  5.8s  E:\boardwise\.tmp_wt\lw6_comp2\.tmp_release_checks\v0.6.9-rc.3\quick-091c7a7cef\result.json`。

## 4. 残余风险与边界

1. 旧软底单测口径冲突（交 Integrator 知悉）：`tests/test_534_soft_floor.py`、`tests/test_695_soft_floor_once.py` 等既有文件钉了「多岛闸在 soft floor 拒绝」旧断言；本批按任务书禁改 `tests/**` 且只跑了 `test_doc_claims.py`，未跑也未改这些旧测试。后续若对它们跑 L1/L2，相关软底拒图断言预期变红，需另经授权的测试清理批原位改写，不能靠保留软底拒图凑绿。
2. 非硬文字/标签项随草稿交付并进 `tolerated`/`evidence.notes`：草稿可读性须由责任绘图子代理在原生渲染 PNG 视觉自审与真机 `Protel2`/网表逐脚核对把关（`draw compile` 仍只是可选草稿器，主链为 `agent-adjusted`）。本批纯离线，未做真机落图闭环。
3. 页级 `pagecompiler.py` 闸与 `_flag_pins` 旗座硬避让未动，DEV-02 多模块输入在 `draw compile` 下仍 `rc=5`（见 §2）。
