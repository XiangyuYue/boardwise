# LW8-PAIR 旗位 `clean` 软偏好改进报告

纯离线 builder 改动与离线验收；未触碰 bridge、立创宿主、daemon、CUA，未改 `tests/`、`cli.py`、`drawapply.py`、`readability.py`、`drawlint.py`、`textmetrics.py`。路线依据 `AGENTS.md` §0.2/§0.3（轻量 `agent-adjusted` 主链、软偏好减重、不堆一票否决硬拒）与 `.agents/skills/boardwise-draw/SKILL.md`（机器闸与视觉闸分工）。

## 1. 改动内容与边界

- 文件：`src/boardwise/engines/agentadjusted.py`、`docs/draw-agent-assets.md`（第 250 行 LW4-SEG 段落原位补充，未叠日期段）。
- `_al_flag_box_conflicts(cand_info, existing_infos, bodies, mode, ref_boxes=(), clean_extra=True)`：新增默认参数，外部旧 4 参调用签名完全兼容。
  - `clean` 第一遍新增两项软偏好：① 候选 `row` 与 `ref_boxes` 任一非空框 `_al_box_gap < 4.0` 跳过；② 候选 `glyph` 与 `existing_infos` 任一非空 `g` `_al_box_gap < 3.0` 跳过（对 `row is None` 的 GND 等旗同样生效，故放在 `if row is None: return False` 之前）。
  - `glyph_only` 仍只查原 glyph 互叠 `overlap_area > 2`、压本体 `> 4`；`original` 仍恒返回 `False`。三遍循环顺序 `clean → glyph_only → original`、`_flow_rank`、`cands` 生成、线长去重/避字/座位逻辑均未改。
  - `ref_boxes` 在 `_al_place_flag_for_pin` 内取 `ctx.texts` 中 `kind == "reference"` 的 `bbox` 元组列表（`ctx.texts` 在放旗前已由 `_al_layout_texts_for(g)` 填充，`LayoutText.bbox` 字段）。
- **规划级零新增拒图回退（本批实测新增，超出纯本地 `clean` 必需）**：实测只收紧旗本地 `clean` 时，G2 的新 `clean` 会改选部分 VBUS 旗座位，旗本身都放下了，但新旗 glyph 挡住后续铜网 `B2` 到 `Q2.1` 的通道，导致 3 轮后整页 `unroutable_net` 拒图（见 §5 实测读数）。局部旗框偏好无法预见后续铜走廊，因此把原 `plan_agent_adjusted_layout` 循环原样移入私有 `_plan_agent_adjusted_layout_once(..., flag_clean_extra=True)`，公开 `plan_agent_adjusted_layout` 签名不变并在其上做一层包装：
  - 先试 `flag_clean_extra=True`；若 `ok=True` 或 `refusal_reason == "unsat_placement"`（旗放置之前的失败与旗软偏好无关）直接返回；
  - 否则用 `flag_clean_extra=False`（`_al_flag_box_conflicts` 在该开关下跳过全部 LW8 新增项、逐分支执行原 `clean`/`glyph_only`/`original` 判定）并带全新 `_AL_TIME_BUDGET` 时间预算重跑一次完整规划；
  - 回退成功时写入软说明 note `flag-clean-soft fallback: legacy clean flag margins used after tightened-clean refusal`（不参与 `geometrySha256`）；回退仍失败返回首次结果。数学上 `flag_clean_extra=False` 路径与改前规划器代码路径一致，保证「改前能出的图改后必能出」。

## 2. 实测命令、导入路径与测试

- 环境变量：`PYTHONPATH=E:\boardwise\.tmp_wt\LW8-PAIR\src;E:\boardwise\.tmp_wt\LW8-PAIR`、`BOARDWISE_NO_AUTO_DAEMON=1`；解释器 `E:/boardwise/.venv/Scripts/python.exe`，所有子进程 `cwd` 均为 `E:/boardwise/.tmp_wt/LW8-PAIR`。
- 导入断言：`python -c "import boardwise.engines.agentadjusted as m; print(m.__file__)"` 输出含 `LW8-PAIR`：`E:\boardwise/.tmp_wt/LW8-PAIR/src\boardwise\engines\agentadjusted.py`。
- Golden 输入：
  - G1：proposal `E:/boardwise/docs/verification/draw-lightweight-overnight/dev01-r2/proposal_r1.json`，circuit/presentation/profiles 取自 `E:/boardwise/.tmp_a_side/s2_r0/A/DEV-01/stages/r00_spec/`。
  - G2：proposal `E:/boardwise/.tmp_a_side/lw8_inputs/preflight_runs/gen02_driver_s3_pin_prop.json`（已 `Test-Path` 确认存在），circuit/presentation/profiles 取自 `E:/boardwise/.tmp_a_side/lw8_inputs/gen02_driver/`。
- CLI 模板（before/after 各顺序单进程执行，单次 timeout=60s）：
  `E:/boardwise/.venv/Scripts/python.exe -m boardwise.cli draw plan --agent-proposal <prop> --circuit <cir> --presentation <pres> --profiles <prof> --page-box 0,0,1170,825 -o <plan.json> --out-layout <layout.json> --json <sum.json>`
  - before 落盘于 `E:/boardwise/.tmp_aa_evidence/lw8_pair/before_G1.json`、`before_G2.json`（及对应 `_plan.json`、`_sum.json`）；G1/G2 before 均 `exit=0`、`sum.ok=True`、`sum.exitCode=0`。
  - after 由 `E:/boardwise/.tmp_aa_evidence/lw8_pair/verify_lw8.py` 内 `subprocess.run(..., timeout=60)` 顺序执行并落盘同目录 `after_G1.json`、`after_G2.json` 与 `after_<case>_cli.log`；G1/G2 after 均 `exit=0`、`sum.ok=True`、`sum.exitCode=0`。
- L0 测试命令：`python tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/LW8-PAIR --mode quick tests/test_doc_claims.py`
  - exit code：`0`
  - pytest 汇总行原文：`121 passed, 2 skipped in 4.60s`
  - 机器行原文：`L0 quick passed  5.51s`（结果 JSON：`E:/boardwise/.tmp_wt/LW8-PAIR/.tmp_release_checks/v0.6.9-rc.3/quick-cd9fca5126/result.json`）

## 3. G1 / G2 before → after 对照表

| 指标 | G1 (DEV-01 `proposal_r1`) | G2 (`gen02_driver_s3_pin_prop`) |
| --- | --- | --- |
| ok / CLI exit | true → true / 0 → 0 | true → true / 0 → 0 |
| 是否触发规划级回退 | false | true |
| 最终几何与 before 完全一致 (`geometrySha256`) | true | true |
| 器件数 / 旗数 | 14 / 26 → 26 | 16 / 17 → 17 |
| 总铜线长 | 1380 → 1380 (0%) | 2035 → 2035 (0%) |
| 最长折线长 / 折角数 | 175 → 175 / 0 → 0 | 210 → 210 / 0 → 0 |
| 模型 `reference` 框数 | 0 → 0 | 7 → 7 |
| 旗 `row` 与 `reference` 间距 `<4.0` 对数 | 0 → 0 | 3 → 3 |
| 旗 `glyph` 间距 `<3.0` 对数（补充读数） | 1 → 1 | 1 → 1 |
| 锚点并查集分区等价（引脚两两连通关系） | true（连通分量 14 → 14） | true（连通分量 9 → 9） |
| DSU 分组与源网表期望网络分组完全一致 | true → true | true → true |
| 同网共线重叠对数（原始 / 新增） | 0 → 0 / 新增 0 | 3 → 3 / 新增 0 |
| 5 类硬闸违规数（`layout.evidence.hardViolations`） | 0 → 0（新增 0） | 0 → 0（新增 0） |
| `soft:` 软 note 数（非硬拒） | 8 → 8 | 5 → 5 |

合计：`row` vs `reference` 间距 `<4.0` 对数 `3 → 3`（持平，满足 `after ≤ before`）；`glyph` 间距 `<3.0` 对数 `2 → 2`；两例总线长涨幅均 `0.0%`（≤8%）。

5 个硬违规 kind 指引擎 `_AL_HARD_GATE_KINDS`：`nc-pin-connected`、`netlist-partition-mismatch`、`out-of-page`、`user-lock-violated`、`wire-through-body`。两例改前改后 `layout.evidence.hardViolations` 均为空列表（`sum.notes` 与 `layout.notes` 中的 `soft:` 仅作软参考，不当硬拒）。

## 4. 连通与几何核对口径

- 引脚尖端坐标：对每个 `layout.parts` 用引擎同一函数 `_al_posed_pin_offsets(prof, rotation, mirror)` 计算 `(x+dx, y+dy)`，key 为 `<partId>.<pinNum>`。
- 锚点并查集：折线段来自 `layout.segments[].points`，保护点含全部引脚尖端 + 所有 `powerSymbols` 旗锚点 `(x, y)` + 所有 `labels` 锚点 `(x, y)`；先调用引擎现成 `_al_protected_partition`（顶点落在线段上即并查的 tee 语义），再按网名把同网旗锚点与标签锚点并查（电源/地靠旗名连通、标签网靠标签名连通）。对全部引脚尖端索引比较并查集等价类：G1 14 个连通分量、G2 9 个连通分量，before/after 分组完全相同，且每个分组内部与 `circuit.json` 期望网络一一对应（`dsu_matches_expected_circuit_net_groups = True`）。
- `row`/`glyph` 框：用 `layout.powerSymbols` 与 `drawapply.load_library` 读出的 `SymbolProfile` 调 `_al_flag_geom_info` 复算（两例 profile 匹配率分别 26/26、17/17 = 100%）；`reference` 框取 `layout.texts` 中 `kind == "reference"` 的 `bbox`（与传给 `_al_flag_box_conflicts` 的 `ctx.texts` 完全同源）。

## 5. 变异自检与等价性证明

1. **M1（旗名—位号净空因果项）**：`row=(0,20,30,30)`、`ref_box=(32,20,50,30)`（间距 `2.0`）：旧 `clean` 返回 `false`（改前恒绿漏检），新 `clean` 返回 `true`，同一输入 `glyph_only` 返回 `false`（非 True，符合原逻辑）。
2. **M2（glyph 呼吸距因果项）**：候选 GND `glyph=(0,0,10,10), row=None`，既有 `g=(11.5,0,21.5,10)`（间距 `1.5`、overlap_area=0）：新 `clean` 返回 `true`，`glyph_only` 按原 overlap 规则返回 `false`；边界对照间距 `3.5` 时 `clean` 返回 `false`。
3. **M3（`original` 保底不变）**：同一组输入（含完全重叠 `c_overlap/ex_overlap`）下 `mode='original'` 返回读数依次为 `false`、`false`、`false`（全 False）。
4. **随机等价回归**：2000 组伪随机旗框/本体/参考框输入，比对：① `glyph_only` 新旧一致；② `original` 新旧一致；③ 省略 `ref_boxes` 与显式 `ref_boxes=()` 一致；④⑤ `clean_extra=False` 下 `clean`/`glyph_only`/`original` 与改前参考函数一致。共 10000 次断言，不一致数 = **0**。
   - 过程诚实记录：首轮自检确实抓出了 `if mode != "clean" or not clean_extra:` 会把原 `row` 检查一并跳过的实现错误（123/2000 不一致）；改为只包裹 LW8 新增循环后复测为 0，证明该等价断言非恒绿摆设。
5. **端到端「不加回退会先红」实证**（直接在当前代码调用 `_plan_agent_adjusted_layout_once(..., flag_clean_extra=True)` 跑 G2）：返回 `ok=false`、`refusal_reason=unroutable_net`，`problems[0]` = `net B2: unroutable to pin(s) ['Q2.1']: net B2 wire too close to glyph of VBUS flag at (640.0, 700.0); net B2 wire too close to glyph of VBUS flag at (635.0, 565.0)`。CLI 首次 after（未加回退时）对应 `exit=5`、`sum.ok=False`、`exitCode=5`；加规划级回退后 G2 `exit=0, ok=True` 且 `geometrySha256` 与改前逐字相同。

## 6. 关键事实与残余风险（请 Integrator 如实向岳披露）

- **两个 golden 用例最终几何均与改前逐字节相同**（`geometrySha256` 未变）：G1 模型 `reference` 框为 0（G1 原生 hash profile 在该姿态下未声明 `profile.texts` 文本锚点，`textmetrics.symbol_rows` 按设计返回空、不伪造未测框），且 G1 原 `glyph` `<3` 的那对旗本身落在 `glyph_only`/`original` 保底逻辑中，`clean` 无更优座位，故未触发规划级回退也未改几何；G2 有 7 个模型 `reference` 框、基线有 3 对 `<4` 间距，但新 `clean` 为避开它们而改选的 VBUS 旗位挤占了 `B2` 铜走廊，触发规划级回退回到旧选位，故 `row_ref<4` 为 `3→3`（两例合计 `3→3` 持平）。**本批不声称已让 G1/G2 终稿指标下降**；软偏好在不引发下游布线/终闸失败的新电路上生效，冲突时以零新增拒图优先。
- G1 `reference` 模型框缺失是上游 profile 文本锚点未校准的既有边界；本批未改 `profiles` 或 `textmetrics.py`。若 Phase 2 新电路也用这类未声明文本锚点的 profile，检查 (a) 对无模型框的器件不起作用，只能靠真机 PNG 视觉闸兜底或先做 profile 文本锚点校准。
- G2 同网共线重叠基线读数是 `3`（不是 `0`）：`B1` 网的 5 单位线段 `[695,380]→[695,385]` 同时出现在折线 38/39/40 中形成 3 对两两组合，改前已存在且 `ok=True`。改后 `3→3`、新增重叠对数 `0`（G1 为 `0→0`）。本批按白名单不改 `_al_finalize_segments_graph`/线段生成，不冒充「把 G2 既有 3 对清零」。
- 本批只完成离线规划与几何核对（`allow_bridge=false`），未做真机落图、宿主重载后 Protel2 逐脚核对与原生 PNG 视觉自审；Phase 2 真机绘图仍须按交付三关逐张完成。
