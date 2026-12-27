# LW7-PAGECOMP：`pagecompiler` 多模块 5 硬 kind 闸与 `_flag_pins` 旗座减重

- 任务：`LW7-PAGECOMP`（Wave A 纯离线），worktree `E:/boardwise/.tmp_wt/lw7_pagecomp`，分支 `task/lw7-pagecomp`，基线 `c6d8b1fcbf91b8318c2a4640c016680e28b6fddb`（含 LW1–LW6 减重）。
- 全程纯离线（`BOARDWISE_NO_AUTO_DAEMON=1`，`PYTHONPATH=<wt>/src;<wt>`，断言 `boardwise.__file__` 含 `lw7_pagecomp`），未触碰 bridge/daemon/立创；未改 `cli.py`/`drawapply.py`/`lcedaapply.py`/`moveblock.py`/`agentadjusted.py`/`readability.py`/`tests/**`/`docs/draw-agent-assets.md` 等白名单外文件；未改 `single_module_gate_violations`/`island_gate_violations` 与入口事实校验。
- 跟踪证据文件：本目录 `REPORT.md`、`metrics.json`、`before.json`、`after.json`（`before.json`/`after.json` 与 `metrics.json` 同源，来自 `<wt>/.tmp_lw7p/smoke.py` 子进程串行 `subprocess.run`（timeout=120s）实测）。

## 1. `_flag_pins` / DEV-02 `GND2` 第 3 簇失败的实测根因与改动

### 1.1 根因（探针实测，非猜测）

1. 改前 DEV-02（`presentation_p3_sp_pinGap.json` + `--page-box 0,0,1170,825`）失败在 `_rail_flag`（`drawcompiler.py` 069 sec.7 电源/地轨旗通道，535 分组循环）内 `net 'GND2' cluster 3/3 near (-40, 5)`（脚 `U2.2`）。`U2.1..U2.4` 是位于 `x=-40` 的 10 单位密脚列（`y=15, 5, -5, -15`），引脚向 `-x` 出线，上下 10 单位即有相邻脚顶点（`(-40,15)`、`(-40,-5)`）占用 `blocked`，故 `x=-40` 的竖直直线引线梯子全部 `_span_free` 失败。
2. 预留座位 replay 被 `_flag_seat_replay_refusals` 拒掉后，`_flag_pin_lead`/`_rail_flag_seat` 的 `_flag_anchor` 粗档梯子水平首腿只试 `2*grid=10`、`FLAG_LEAD=25`、`2*FLAG_LEAD=50`（`4*FLAG_LEAD=100` 又被美观半径 `flag_lead_limit=60` 截掉），jog 只试 `{0, ±10, ±20}`——**不含 `grid=5`（1 格首腿）档**。探针 5 单位格 BFS 证明周围存在大量物理自由位，最近的干净解是 `(-40,5) -> (-45,5) -> (-45,25)`（左走 1 格 5 单位再向上 20 单位、仅 1 折、不穿本体/别网引脚/别网铜线），恰好落在旧梯子缺失的 `length=grid` 档上。
3. 修通 `GND2`（及后续 `5V_CAN`）后，`5V_CAN cluster 2/2`（`U2.3` 在 `(-40,-5)`）暴露出第二个同类搜索网格问题：`5V_CAN` 为 `rail` 电源旗，`flag_name_box` 盒宽约 38 单位，短半径 1 折引线大量卡在 `own-glyph`（引线穿自己名字行盒）与 `solid`；Dijkstra 实测周围有 **358 个满足全部物理/线尺尺的自由座位**，最近的干净 **1 折** 座位在 `x=-130`（首腿沿出线方向 90 单位 + 末端转折，如 `(-40,-5)->(-130,-5)->(-130,20)`），超出美观半径 `flag_lead_limit=60`。3 折短阶梯引线虽总长可缩到 50，但属 5 单位碎折线，按岳「少折角、不造碎折线」路线不采用。
4. 模块编译全部打通后，原页框 `1170×825` 剩下的是**纯物理页面包络放不下**（非软闸）：4 个模块自然外框为 `logic_if 266×240`、`iso 322×254.5`、`can_phy 370×183.5`、`bus_if 926×429.5`（全部实测尺寸，无一个被兜底旗拉大——10 次兜底命中全在 `can_phy` 内，其中 8 次为极短就近引线，仅 `U2.3` 延伸到 `x=-130` 且 `can_phy` 左边界 `-240` 由其它图元决定）。`moduleColumns: 2` 下 2 列最小需 `1302.5×690`；换列数（1 列高 1115+、3 列宽 1671+、4 列宽 1982+）或 `pack_frames`（精确角点回溯，状态 `unsat` 非预算截断）在 40 单位模块净距与标题栏 keepout `(460,10,1160,190)` 下均放不下 `1170×825`。按红线 `_overflow`/物理越界/真重叠不放宽，未硬塞重叠页。

### 1.2 代码改动

- `src/boardwise/engines/drawcompiler.py`（numstat 见 `git diff`）：新增 `_flag_grid_fallback`，并仅在 `_flag_pin_lead` 原有梯子（含 `body_fallback`）全部落空且 `only_length is None` 时调用，**因此不改变任何旧梯子已能选中的座位**。兜底搜索 1 格 `grid` 起步的加密首腿（`grid*1..max_k`）与加密 jog（`0, ±FLAG_JOG, ±FLAG_JOG/2, ±grid, ±2*FLAG_JOG, ±3*grid, ±4*grid`），首腿半径上限 `wide_limit = max(flag_lead_limit, 120.0)`；每个候选逐一通过原有 `_span_free`（`lead_boxes`、blocked 节点、`wire=False`）、`_vertex_clear`、`_flag_room`（含 `inner` 页内边距、`router.edges`/`own_edges` 线距与 `reserve_strict` 预留）、`_flag_wire_ruler`（gate 同尺 `_flag_body_offence`）、`_flag_lead_refusal`（`own-glyph`/`pin-wall`）与 `_lead_crossing`（074 禁跨别网导线），绝不把旗放在自己引脚（`length>=grid`，148 底线保留）；兄弟引线间距与异体线距保持原有「偏好+fallback」语义。由于 `_flag_pin_lead` 同时服务预留通道（`_seat_wire_flags` 等）与落图通道（`_flag_pins_seats`/`_rail_flag_seat`），预留与落图自动一致。
- `src/boardwise/engines/pagecompiler.py`：`_gate` 减重——合并图 `readability.check` 的 `hard_violations` 经 `drawcompiler.island_gate_violations` 过滤，只硬拒 `GATE_HARD_KINDS` 5 类；页域 `check_page.hard_violations` 经新增 `_page_gate_keeps` 过滤，只硬拒出图框（`module-frame-overflow`）、真实框体面积重叠（`module-frame-overlap` 中 `module_gap` 纯间距项已剥离）、标题栏/keepout 冲突（`page-keepout-conflict`）与器件归属事实（`module-part-unassigned`）。其余非硬项写入 `page.plan.evidence.notes`、`page.page_evidence.notes` 与 `page.plan.notes`，拒图时 `rejected[].kind` 记录真实首条硬 kind。入口事实校验、`_place`/`_lock_origins`/`_overflow` 类构造期物理拒、archipelago 分区校验一律未动。

## 2. 纯离线冒烟 before → after

命令形（照抄 LW6）：`E:/boardwise/.venv/Scripts/python.exe -m boardwise.cli draw compile --circuit <C> --presentation <P> --profiles <PROFILES> --out <DIR> --json <DIR>/result.json`（DEV-02 另加 `--page-box`）。单元格：`rc / ok / 候选数 / 墙钟秒`。

| 用例 | before | after | 说明 |
|---|---|---|---|
| DEV-02（`--page-box 0,0,1170,825`，任务书原参数） | 5 / False / 0 / 4.86s | 5 / False / 0 / 2.61s | before `layout-unsat:modules[can_phy]`（`GND2` cluster 3/3 旗座失败，0 模块完成）；after **4 个模块全部编译成功**，页级拒因变为 `presentation-poor:page`（2 列最小外框物理宽度超 `1170` 页框） |
| DEV-02 诊断对照（同一三输入，仅 `--page-box 0,0,1500,950` 物理够大页幅） | 5 / False / 0（A/B 进程内基线 1.565s，`GND2` `layout-unsat`） | **0 / True / 4 / 7.502s**（干净子进程） | 改前连页变体都不跑；改后产出 4 个 `ok=True` 候选草稿 |
| `ascii.circuit.json` + `t0.presentation.json` | 0 / True / 3 / 2.432s | 0 / True / 3 / 3.048s | 候选数持平，未回退 |
| `out.circuit.json` + `t3.presentation.json` | 0 / True / 2 / 1.545s | 0 / True / 2 / 1.986s | 候选数持平，未回退 |
| `ascii.circuit.json` + `t2a.presentation.json` | 0 / True / 1 / 1.602s | 0 / True / 1 / 1.882s | 候选数持平，未回退 |
| 错配负控 `ascii.circuit.json` + `t3.presentation.json` | 5 / False / 0 / 0.372s | 5 / False / 0 / 0.411s | 前后均 `facts-missing:None:PresentationSpec.localLabelObligations names 'OUT', which the circuit does not declare` |

- DEV-02 `1500×950` 第 1 候选 `plan` 实测几何：`parts=14, segments=21, power_symbols=19, labels=20, texts=28, modules=4`（完整合并页 `LayoutPlan` 草稿）。4 个候选每个的 `plan.evidence.notes` 都带有 `lightweight delivery gate kept 2 non-hard readability finding(s) as notes (text-on-wire 2)...`——证明 `_gate` 的非 5 硬 readability 容差在 DEV-02 上实际生效（改前这 2 条 `text-on-wire` 会直接判死页候选）。
- 离线 `draw plan --page-box 0,0,1500,950 --candidate 0 -o ...` 实测 `rc=5`（9.01s）：候选编译与合并页装配已过，进入 `drawapply.module_plan` 时因其内部的可见标签落线检查报 `CANH_PHY`/`CANL_PHY` 标签框不在承载线段上（属 `drawapply.py`/`module_plan` 域，不在本批白名单；且整图主链按岳裁定走轻量 `agent-adjusted`）。按任务书替代口径已直接核验候选 `plan` 的线/器件/旗数如上。

## 3. 负控硬拒保护实测

- 错配负控 `ascii+t3` 改后仍 `rc=5`、`facts-missing` 硬拒（见上表原文）。
- 5 硬 kind 单元级过滤验证：`island_gate_violations` 与 `single_module_gate_violations` 对 5 个 `GATE_HARD_KINDS`（`nc-pin-connected`、`netlist-partition-mismatch`、`out-of-page`、`user-lock-violated`、`wire-through-body`）合成的 5 条 `HardViolation` 全部判入 `refusing`（5 条），混入的 1 条软 `text-overlap` 判入 `tolerated`（`unit_five_hard_kinds_refused=true`）；`pagecompiler._gate` 直接复用 `drawcompiler.island_gate_violations`，`island_gate_violations`/`single_module_gate_violations` 源码未改。
- 页域物理 keep 验证：`_page_gate_keeps` 对 `module-frame-overflow`、真框体重叠、`page-keepout-conflict`（标题栏 keepout）、`module-part-unassigned` 均保持 `True`（硬拒）。CLI 物理/输入越界硬拒另测 `--page-box 0,0,80,80`：`rc=5` 硬拒（`--page-box '0,0,80,80' is 80x80 canvas units — too small to be a page (100 units is 1 inch)`）。

## 4. 文档同步、测试与旧测试只读清单

- `docs/draw.md` 原位更新（保留全部 `## Preflight` 标题与 claim 原句未动）：§落图前门处与「落图 SOP 与机器闸」处均明确 **轻量 `agent-adjusted` 是整图初稿唯一默认主链，`draw compile` 仅为可选草稿器**；原位写明多模块 `pagecompiler._gate` 的 5 硬 kind + 页域物理 keep 口径、软项进 `notes`，以及 `_flag_pin_lead` 的 `_flag_grid_fallback` 兜底口径。`docs/draw-agent-assets.md` 因任务书列入禁触清单未改。
- `python -m py_compile src/boardwise/engines/pagecompiler.py src/boardwise/engines/drawcompiler.py`：exit 0。
- `E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_pagecomp --mode quick tests/test_doc_claims.py`：`121 passed, 2 skipped`，exit 0（复跑一次亦 `121 passed, 2 skipped`）。
- 只读多模块/页闸测试（`run-tests --mode quick`，未改任何测试文件）：
  - `tests/test_538_island_compile.py tests/test_539_island_compile.py tests/test_520m_island_page.py tests/test_056_pagecompiler.py` → `99 passed`（exit 0）；
  - `tests/test_057_page_offline.py` → `39 passed`（exit 0）。
- **交 Wave B 的旧拒图断言失败 nodeid 列表：无（空列表 `[]`）**，上述只读测试全部通过。

## 5. 残余边界

1. DEV-02 在任务书原给定 `--page-box 0,0,1170,825` 下仍 `rc=5 / ok=False / 0` 候选：已从「模块 `can_phy` `GND2` 旗座构造失败、整页变体 0 搜索」推进到「4 模块全部编译成功、页级因 `bus_if` 等 4 个刚性模块框 + 40 单位净距 + 标题栏 keepout 物理排不进 `1170×825` 而报 `presentation-poor`」。这是 `_overflow`/物理排布底线必须保留的拒因；同一输入页框放到 `1500×950` 即稳定产出 `ok=True`、4 候选（或整图走唯一默认主链轻量 `agent-adjusted` 紧凑座位提案）。
2. 兜底搜索对像 `U2.3` 这样四周被密脚列/文字/引脚墙包夹的电源旗会给出 1 折但首腿较长的引线（90 单位横走 + 转折）；该引线不穿本体、不穿引脚墙、不跨异网线，但落图前仍应按三关核对视觉与逐脚网表。
3. DEV-02 候选进入 `draw plan` 的 `drawapply.module_plan` 时仍会被其内部可见标签位置检查拒绝（`CANH_PHY`/`CANL_PHY` 标签落线），属 `drawapply.py`/`module_plan` 范畴，不在本批文件域，按主链转型走 `agent-adjusted` 或交后续对应批次处理。
