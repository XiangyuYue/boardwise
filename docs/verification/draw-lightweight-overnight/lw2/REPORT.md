# LW2-COMP：`drawcompiler.py` 拒图闸与搬线逃逸阶梯减重 + `docs/draw.md` 同步

- 任务：`LW2-COMP`（Wave 2 编译器减重），分支 `task/lw2-comp`，基线 `1cb4a82364401e6074bc16677b0a4b21c928affb`。
- 纯离线作业：全程 `BOARDWISE_NO_AUTO_DAEMON=1`，未触碰 bridge/daemon/立创，未跑 `draw apply`，未改 `tests/**` 或 `pagecompiler.py`。
- 行数变化（`git diff --numstat`）：`src/boardwise/engines/drawcompiler.py` **+79 / -272（净删 193 行）**，原文件 36585 行 → 36392 行；`docs/draw.md` +9 / -2。

## 1. 四刀 + 文字硬墙检查落实情况

### 刀 1：终闸收敛 5 个硬 kind、去超帽连坐
- 新增模块常量 `GATE_HARD_KINDS = frozenset({KIND_NETLIST_PARTITION, KIND_NC_PIN_CONNECTED, KIND_WIRE_THROUGH_BODY, KIND_OUT_OF_PAGE, KIND_USER_LOCK_VIOLATED})`（5 个常量在 `readability.py` 均存在并已核实）。
- `single_module_gate_violations` 与 `island_gate_violations` 签名 `(violations) -> tuple[list, list]` 不变，内部统一只把 `item.kind in GATE_HARD_KINDS` 放入 `refusing`，其余全部进 `tolerated`；删除 `is_host_printed_row` 限制与 `ISLAND_GATE_TOLERATED_LIMITS` 超帽整批连坐（`return [*refusing, *tolerated], []`）。
- `ISLAND_GATE_TOLERATED_LIMITS` 常量定义保留（防外部引用报错），但不再用于拒图或 cap 文案；`island_gate_tolerance_notes` 改为不含 cap/超帽的真实描述，逐条 `tolerated: ...` 保留 `HardViolation.render()` 原文。
- 同步修正 `_record_built_candidate`：原先 `hard_violations=[] if built.tolerated else [...]` 在 `tolerated` 扩大后会误清空 `hard_violations` 表达，改为始终按 `item.kind in GATE_HARD_KINDS` 过滤（被接受候选 `refusing` 已为空，故此处恒为 `[]`），所有非硬项原文进 `evidence.notes`，并在 `_build_one_variant` 给 `plan.notes` 追加一条汇总说明。

### 刀 2：删 `NAME_ESCAPE_ROUNDS` 搬线逃逸与 `_text_label_repair_boxes` 递归重建阶梯
- `_build_one_variant` 尾部改为单次 `checked = grade(plan)` → `single_module_gate_violations`：有 `refusing` 走原 `_gate_failure` 拒该变体；无 `refusing` 直接交付 `_Built(plan=plan, checked=checked, tolerated=tolerated)`。
- 删除了循环内 `_escape_named_rows` 搬线 + 重 `assemble` + 重 `grade`、`_text_label_repair_boxes` + 递归 `_build_one_variant` 重搜索，以及随之失效的 `local_seat_retry_seed` 记录分支（仅针对 `KIND_FLAG_BODY_ON_WIRE`，该 kind 已不再进 `refusing`）。
- 保留模块常量 `NAME_ESCAPE_ROUNDS = 4`（约 32473 行另一路径仍在引用，避免 NameError）与 `TEXT_LABEL_REPAIR_ROUNDS` 定义；保留 `assemble` 后 `_overflow` 与 `_bank_text_repair` 非拒图微调。

### 刀 3：文字/标签类中途预拒安全降级（8 处 `return None` 消除）
以下全部改为往 `notes`（`notes` 初始化从原 26192 前移到 `_part_texts` 之前，避免未定义且不被中途重置）追加 `lightweight: ...` 说明并继续构建：
1. `_part_texts` 的 `text_refusal`：原 `return None, text_refusal, []` → `texts = texts or []` 后继续（`_part_texts` 失败返回 `[]` 或部分 `out` 列表，`for text in texts` 与 `assemble(texts=...)` 均安全）。
2. `_pre_group_label_lanes` 的 `pre_group_failure`：失败时返回 `(state, failure)`，`pre_group_lanes` 非 None；补 `router.reserved_exempt = ""` 复位后降级为 note 继续。
3. `_apply_flag_groups` 的 `grouping_failure`：降级为 note 继续（未分组部分走后续普通旗/标签循环），并与 audit 降级配套。
4. `_lead_lane_reservations` 的 `local_label_reservation_failure`：原失败返回可能 `local_label_plan=None`（`_local_label_carriers` 的 `preplan` 参数显式接受 `None`），且 `router.reserve_strict=True` 未复位；降级时显式 `router.reserved_exempt = ""`、`router.reserve_strict = False` 后 note 继续。
5. `_flag_group_audit` 的 `audit_failure`（纯复核函数，无下游结构依赖）：降级为 note。
6. `_local_label_carriers` 的 `failure`（原地追加 `labels/segments/symbols/occupied/solids`，后续 `_junctions`/`assemble` 对列表安全）：降级为 note。
7. `_reseat_crossed_labels` 的 `failure` **连同 `label_text_reseat` 递归 `_build_one_variant` 重建阶梯一起删除**：改为 note 保留当前标签座位。
8. `_riding_label_failure`（纯检查）：移到 `_truthful_flag_notes` 之后 append note，确保不被旗标文案对账吞掉、稳定进入 `plan_notes`。

**保留未动的 `return None`（及原因）**：
- `_region_failure`、`_overflow`（出框/区域重叠类，任务书明令保留）；
- `_flag_pins` 的 `failure`（旗标引线/旗面落座物理冲突，任务书未列入降级名单，且涉及旗标不压别网导体纪律）；
- `_panel_channel_refusal`（`panel_channels` 支腿被物理阻挡/角点落在本体或文字行，属物理落线冲突）、`seriesBranches` 通道失配（显式声明支路几何违背）与 `single_archipelago` 的 `ArchipelagoError`（显式岛划分合同违背）。

### 刀 4：0 候选救援轮收敛到最多 1 轮轻量兜底
- `if not multi_island:` 救援块只保留 `_widened_variants` 首轮尝试，并加 `if widened and not result.ranked:` 条件确保只在基础梯子 0 候选时触发（原先即使已有候选也会跑 widened）。
- 删除后续二维座位轮（`ctx.two_dimensional_seats`）、`_topology_round`、`_try_local_flag_repair`、`_try_local_seat_retry`、`_try_pad_row_repair` 五段重跑。
- 后续 `result.ranked`（`CompileResult` 自带列表）、`result.failures = _no_candidate_failures(...)` 均原样定义可用。

### 第 5 项：`_text_walls` 与文字模型框布线硬墙核查
- 核查结论：`_text_walls`（原 5230 行）**本身不是文字框**，返回的是本体框 + 引脚 drawn segment 盒，且只传给 `_part_texts` / `_attachment_rail_stems` 做文字/轨干避让，**从不直接进入 `router.boxes`**——因此 `_text_walls` 保持不动。
- 真正把文字模型框塞进布线器硬墙的是 `_build_one_variant` 里的 `solids.append(text.bbox)` 与 `solids.append(host)`：`solids` 在 7 处 `router.boxes = [*solids, *router.flag_walls]` 中成为布线硬障碍，迫使导线绕开长长的 `100pF` 等参数/位号文字框走大弯。
- 处理：删去这两行 `solids.append`（文字框仍保留在 `text_walls` 与 `bodies` 中供文字座位与旗引线避让），`solids` 中 keepout、本体 `body`、引脚线 `_pin_walls`、旗墙 `router.flag_walls` 与标签盒全部保留。`plan.notes` 写入一条说明 note。

## 2. `docs/draw.md` 同步（保留全部 `test_doc_claims.py` 字面钉）
- `## Preflight` 节末（`## Project-file generation route` 前）新增「轻量化闸口径」段：主链 `agent-adjusted`（`draw plan --agent-proposal`）、`draw compile` 降为可选草稿器、只硬拒 5 类 kind、文字/标签项进 notes、已去搬线/重建阶梯与文字框布线硬墙、去超帽连坐、`ok=True` 不再作 `draw plan`/`draw apply` 一票否决、`draw lint` 作参考、交付以真机 Protel2/网表逐脚核对 + 原生 PNG 亲看紧凑无大回环为准；原有 `preflight` 标题、顺序与全部 claim 句原样未动。
- `## Acceptance (three gates, all three required)` 第 3 条后补充轻量化口径块（原三条与标题逐字保留）。
- `## 命令面速查` 的 `draw compile` 行补充「终闸仅硬拒 5 类 kind，文字/标签项降级 notes」。
- `## 落图 SOP 与机器闸` 在谓词段前新增「轻量主链与闸口径」段（保留 `几何闸（`、`仅网表闸（` 及 S-08/S-11 钉），并在 `053W / 053Z` 段末补注 `native-label-off-carrier` 已归非硬拒 notes。

## 3. 离线冒烟与对照实测（全部 `BOARDWISE_NO_AUTO_DAEMON=1`，`PYTHONPATH=<wt>\src;<wt>`）

环境断言：`import boardwise` → `E:\boardwise\.tmp_wt\lw2_comp\src\boardwise\__init__.py`（含 `lw2_comp`）。
CLI 参数确认：`draw compile --help` → `-o` 不存在，输出目录参数为 `--out DIR`，机器结果参数为 `--json PATH`；退出码 `0` 有候选 / `5` 拒图或输入不可读。

### 单模块前后对照（同机、同输入、串行子进程；对照通过 Python 读写备份文件完成，未用 git restore/checkout，测后 SHA-256 校验恢复 patched 文件）
命令模板：`python -m boardwise.cli draw compile --circuit <C> --presentation <P> --profiles tests/fixtures/rc_replay/inputs/profiles.json --out <tmp> --json <json>`

| 用例（`tests/fixtures/rc_replay/inputs/` 下） | 改动前 rc / ok / 候选数 / 耗时 | 改动后 rc / ok / 候选数 / 耗时 |
|---|---|---|
| `ascii.circuit.json` + `t0.presentation.json` | `0` / `True` / **1** / 4.39 s | `0` / `True` / **3** / 4.30 s |
| `out.circuit.json` + `t3.presentation.json` | `0` / `True` / **1** / 1.82 s | `0` / `True` / **2** / 1.59 s |
| `ascii.circuit.json` + `t3.presentation.json`（故意错配） | `5` / `False` / `0` / 0.44 s（`facts-missing`） | `5` / `False` / `0` / 0.38 s（同 `facts-missing`） |

- 直接因果证据：改动后 `cand1` 的 `evidence.notes` 含 `lightweight delivery gate kept 2 non-hard readability finding(s) as notes (text-overlap 2)...` 及两条 `tolerated: [text-overlap]`（`texts[5] '3-pin interface'` 与 `powerSymbols[5] 'VIN'` 旗标重叠）——这类编译器自放文字重叠在旧闸下直接杀变体，现在出候选并如实记录；同时错配输入的入口事实校验（`facts-missing: PresentationSpec.localLabelObligations names 'OUT', which the circuit does not declare`）依然立即硬拒，证明未放宽电气/输入事实。

### DEV-02 输入离线 `draw compile`（本批要求记录的真实读数）
- 输入：`--circuit E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json --presentation .tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json --profiles .tmp_a_side/s2_r1/A/DEV-02/stages/profiles.json --page-box 0,0,1170,825`（实际命令含 `--out <wt>/.tmp_lw2/out_dev02_p3 --json <wt>/.tmp_lw2/dev02_p3.json`）。
- 实测：**`rc=5`、`ok=false`、候选数 `0`、耗时 `5.06 s`**（无异常栈、非崩溃，5 秒快速返回）。
- 拒因归属：该 `presentation_p3_sp_pinGap.json` 带多模块声明，走页级多模块路径（返回键含 `pages`/`document`/`moduleFailureRounds`），`failures[0]` 为 `category=layout-unsat, subject=modules[can_phy]`：`module 'can_phy' (grammar 'mixed-island')` 在构造期给 `GND2` 第 3 簇挂 rail 旗标时 `_flag_pins` 找不到不压本体/文字/别网导体的旗位（069 sec.7 构造期旗座拒绝，属上面「保留未动」项），`recovery.route` 正确给出 `agent-adjusted`。
- 结论：DEV-02 这类整板多模块草稿的剩余拒点在页级多模块编排与构造期旗座搜索（`pagecompiler.py` 与 `_flag_pins`），按任务书边界本批不动；整图主链按 `AGENTS.md` §0.2 交由 DEV-02 责任绘图子代理走 `agent-adjusted`。

### `draw plan` 顺手离线试跑（可选，未强制）
- 直接 `--layout cand1.layout.json`：`rc=5`（0.61s），提示单模块 `candN.layout.json` 应走 `--candidate N` 而非页级 `--layout`。
- 改跑 `draw plan --candidate 0`（`ascii.circuit.json` + `t0.presentation.json`）：`rc=5`（2.46s），已通过候选编译并进入落图准备，但卡在库器件身份守卫 `C1 has no LCSC number`（合成 fixture 无 LCSC/`deviceUuid`，029 §二.2 防乱摆未核实器件），与本次 readability 减重无关。

### 唯一 pytest（L0 quick，经 `swarm_task.py run-tests`）
- 命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw2_comp --mode quick tests/test_doc_claims.py`
- 结果：exit `0`；汇总行 `121 passed, 2 skipped in 4.41s`（外层 `L0 quick passed 5.3s`）。

## 4. 残余风险与交接说明
1. 页级 `pagecompiler.py` 的 `readability` 闸、多岛路径 `soft_floor_violations` 软底拒（约 22169 行）与 `feedback` 覆盖（约 22158 行）按任务书文件域未改，整页/多岛自动编译仍可能被这些闸拒；留待下一波。
2. 构造期 `_flag_pins` 旗座搜索仍会因周围文字行（`bodies` 含 `text.bbox`）/邻脚阻挡拒绝个别变体（如 DEV-02 `GND2` 簇）；若后续要让编译器整板也出草稿，可在下一波单独评估旗座对文字框的软让位。
3. 非硬文字/标签项（如 `text-overlap`、`text-on-wire`）现在会随草稿交付，必须在原生渲染 PNG 视觉自审时确认可读性；本次验证仅覆盖离线 `draw compile` 与文档测试，未做真机落图闭环（按纪律须由责任绘图子代理完成真机网表逐脚核对 + 原生 PNG 亲看后才能宣称落图可用）。
