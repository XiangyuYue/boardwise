# LW5-SOFT — 删模型文字座位冲突与 value 假宽框、非锁退回提案座位、rail 跨轮重试与末轮 detour 保底

- Worktree：`E:\boardwise\.tmp_wt\lw5_soft`，分支 `task/lw5-soft`，基线 `base_sha=9dd8743700f5aa83a898411474443d640b41f633`。
- 修改文件：`src/boardwise/engines/agentadjusted.py`（`git diff --numstat` 实测 **+27 / −34，净删 7 行**，满足 `deletions > insertions`）、`docs/draw-agent-assets.md`（§5.1 原位同步）与本目录 `metrics.json` / `REPORT.md`。
- 纯离线验证（`BOARDWISE_NO_AUTO_DAEMON=1`，全程未触碰 bridge/daemon/立创 GUI，未改 `src/**` 其它文件与 `tests/**`）。

## 1. 实现机制（精确减法契约）

1. **`value` 框按真实 `value` 宽度**：`_al_part_geom` 删除 `elif kind == "value":` 整段 `min_w` 分支（原先取 `value`/`profile.title`/`mpn` 最大宽），直接沿用 `textmetrics.symbol_rows` 按实际 `value` 算出的自然宽（保留 `reference` 两位位号宽度保护）。实测 `R1`（`120Ω`）value 框宽由 **62.77** 降至 **17.878**、`L1`（`51uH`）由 **75.086** 降至 **17.085**。
2. **`_al_part_conflicts` 删除模型文字/pin row 框硬冲突**：删除 `cand["text_boxes"]` 出框/压 keepout、本方 `text_boxes+pin_boxes` 压 `obody`、他方 `text_boxes+pin_boxes` 压 `body`、以及 text/pin row 两两互叠共 4 段。一字不动保留：本体出 `page_box`、压 `keepouts`、压 `baseline_boxes`、相邻 `body` 净距 `<8.0`、pin tip 出框/撞 `baseline_pins`、pin tip 重合/落入他方 `body` 内部及他方 pin tip 落入本方 `body` 内部，以及用户锁分支。
3. **非锁座位无物理间隙退回提案原坐标 + soft**：`_al_place_parts` 非锁分支 `if chosen is None:` 不再 `return [problems]`（消除非锁 `unsat_placement`），改为按提案原坐标 `(px, py)` 构造 `chosen` 落位并向 `notes` 追加 `soft: <pid> placed at proposed seat despite physical clearance (<why>)`，正常 `ctx.part_geoms.append(chosen)`（不记假位移 `adjustments`）。用户锁分支未动。
4. **`rail_failed` 跨轮重试 + 末轮 detour 2.0/80 保底**：
   - `plan_agent_adjusted_layout` 中 `if rail_failed:` 由 `return last_result` 改为 `continue`（`last_result` 在 `break` 前已赋值为该轮失败结果），与 `label_failed`/`copper_failed` 一致跨轮重试，末轮仍失败由函数末尾正常返回 `last_result`。
   - `_al_find_route` 增加关键字参数 `last_resort: bool = False`，阶梯为 `((1.25, 15.0), (1.6, 40.0), (2.0, 80.0)) if last_resort else ((1.25, 15.0), (1.6, 40.0))`；`ratio > 1.6` 采纳记 `detour-last-resort: net ... route ... accepted under ratio=2.0 slack=80`，`1.25 < ratio <= 1.6` 保持原 `detour-relaxed` 文案。
   - **接线核实**：窄读源码确认 `_al_route_copper_tree` 铜网主路径实际调内部子函数 `_al_connect_options`（seed pair 与 growth pass 两处，内部直调 `route_orthogonal` 并做 detour 判定），而非 `_al_find_route`（后者只在电源簇 `tap_one_pin` 调用）。故给 `_al_connect_options` 与 `_al_route_copper_tree` 均加默认参数 `last_resort: bool = False`（其它调用方签名零破坏），只给铜网主路径两处 `_al_connect_options` 调用透传，并在主循环 `_al_route_copper_tree` 调用处传 `last_resort=(round_idx == 2)`；电源簇组调用与 `tap_one_pin` 保持默认 `False`。
5. **必要物理伴随修正（防 `wire-through-body`，零新增拒图）**：删文字冲突后 Case D 座位不再因文字挪移，暴露出既有放旗候选漏洞——后放的同网旗 `glyph` 候选没查**已提交铜线**，导致后放旗 `5V_CAN` 的 glyph `(475,485,485,495)` 套住先放下的同网旗 stub `(480,470)->(480,510)`，三轮全触发物理终闸 `wire-through-body`。在既有 `_al_flag_respects_pin_exits` 中补 `glyph` 内域与已提交铜线相交检查（候选阶段跳过坏旗位继续试后续候选，不新增拒图；直连与绕线两处放旗循环共用该函数自动覆盖）。

## 2. 轻量验证指标（`plan_agent_adjusted_layout`）

输入加载与 CLI 相同：`CircuitSpec.load` / `PresentationSpec.load` / `drawapply.load_library`；`page_box=(0,0,1170,825)`、`keepouts=cli._draw_title_block_keepout(page_box, {}, [])`、`search_radius=80.0`。脚本 `<wt>/.tmp_lw5/smoke.py` 单进程运行（原始 `before.json` 保留未覆盖；下表 before 统一取同一最终 4 份提案在 `git show HEAD` 原模块独立加载下的实测，保证同输入对比，完整读数见 `metrics.json`）。

- Case A：`dev02-r2/proposal_r2.json` 原样（`L1`/`R1` 提案 `valueVisible=false`，故其 value 框宽为 `null`）。
- Case B：所有 `parts` 强制 `valueVisible=True`（保留全部 `51uH`/`120Ω` 参数值）。
- Case C：在 Case B 上收紧为紧凑提案——`J2.x` `890→835`、`D1.x` `825→795`（收紧 30）、`L1` 微调 `(635,495)→(645,490)`、`JP1.y` `480→485`，提案及改后实测 `L1–J2` 中心距精确 **190.0**（≤190）。改后全部件坐标：C1=(235,565)、C2=(310,565)、C3=(405,420)、C4=(480,420)、D1=(795,430)、D2=(665,560)、J1=(170,480)、J2=(835,490)、JP1=(760,485)、L1=(645,490)、R1=(710,475)、R2=(550,445)、U1=(300,480)、U2=(475,495)。（注：若取 `L1=(650,495), JP1=(760,480)`，`CANL` 在收紧后 `JP1.2` 周围受 `CANH` 铜线围阻走不通，故按任务书「微调」授权取上述全绿紧凑提案。）
- Case D：`dev02/proposal_r1.json` 原样（回归保护）。

| Case | 指标 | before | after |
|---|---|---|---|
| Case A `r2_asis` | `ok` | true | true |
| Case A `r2_asis` | 墙钟 s（<10s） | 5.939 | 5.773 |
| Case A `r2_asis` | `adjustments` 条数 / 文字原因条数 | 0 / 0 | 0 / 0 |
| Case A `r2_asis` | 实际座位移动 | 0（不动） | 0（不动） |
| Case A `r2_asis` | `L1` / `R1` value 框宽 | null（提案隐藏） / null（提案隐藏） | null（提案隐藏） / null（提案隐藏） |
| Case A `r2_asis` | `rawSegSum` / `segCount` | 1250 / 47 | 1250 / 47 |
| Case A `r2_asis` | 同网共线重叠对数 | 0 | 0 |
| Case A `r2_asis` | `detour-relaxed` / `detour-last-resort` | 0 / 0 | 0 / 0 |
| Case A `r2_asis` | 独立几何 UF `partEq`（锚点/跨网合并） | true（62/0） | true（62/0） |
| Case B `r2_allvalues` | `ok` | true | true |
| Case B `r2_allvalues` | 墙钟 s（<10s） | 6.441 | 6.225 |
| Case B `r2_allvalues` | `adjustments` 条数 / 文字原因条数 | 1 / 1 | 0 / 0 |
| Case B `r2_allvalues` | 实际座位移动 | R1 10u | 0（不动） |
| Case B `r2_allvalues` | `L1` / `R1` value 框宽 | 75.086 / 62.77 | 17.085 / 17.878 |
| Case B `r2_allvalues` | `rawSegSum` / `segCount` | 1260 / 48 | 1250 / 47 |
| Case B `r2_allvalues` | 同网共线重叠对数 | 0 | 0 |
| Case B `r2_allvalues` | `detour-relaxed` / `detour-last-resort` | 0 / 0 | 0 / 0 |
| Case B `r2_allvalues` | 独立几何 UF `partEq`（锚点/跨网合并） | true（62/0） | true（62/0） |
| Case C `r2_tight` | `ok` | true | true |
| Case C `r2_tight` | 墙钟 s（<10s） | 0.569 | 0.703 |
| Case C `r2_tight` | `adjustments` 条数 / 文字原因条数 | 1 / 1 | 0 / 0 |
| Case C `r2_tight` | 实际座位移动 | R1 11.18u | 0（不动） |
| Case C `r2_tight` | `L1` / `R1` value 框宽 | 75.086 / 62.77 | 17.085 / 17.878 |
| Case C `r2_tight` | `rawSegSum` / `segCount` | 1220 / 52 | 1180 / 48 |
| Case C `r2_tight` | 同网共线重叠对数 | 0 | 0 |
| Case C `r2_tight` | `detour-relaxed` / `detour-last-resort` | 0 / 0 | 0 / 0 |
| Case C `r2_tight` | 独立几何 UF `partEq`（锚点/跨网合并） | true（62/0） | true（62/0） |
| Case D `r1_old` | `ok` | true | true |
| Case D `r1_old` | 墙钟 s（<10s） | 3.417 | 4.051 |
| Case D `r1_old` | `adjustments` 条数 / 文字原因条数 | 2 / 2 | 0 / 0 |
| Case D `r1_old` | 实际座位移动 | C2 10u<br>U2 15u | 0（不动） |
| Case D `r1_old` | `L1` / `R1` value 框宽 | 75.086 / 62.77 | 17.085 / 17.878 |
| Case D `r1_old` | `rawSegSum` / `segCount` | 1535 / 53 | 1540 / 54 |
| Case D `r1_old` | 同网共线重叠对数 | 0 | 0 |
| Case D `r1_old` | `detour-relaxed` / `detour-last-resort` | 2 / 0 | 1 / 0 |
| Case D `r1_old` | 独立几何 UF `partEq`（锚点/跨网合并） | true（62/0） | true（62/0） |

补充：改后四案 `ok=True` 已通过终闸 `netlist-partition-mismatch` 电气节点分区核对；独立几何 UF 的 `partEq` 核对同网原子段清理前后全部 62 个保护锚点（43 引脚尖端 + 19 旗锚点）的铜皮连通分区不变且无跨网合并（不同 GND 旗岛经旗名电气相连，不要求铜皮并成一岛）。改后四案均未触发非锁原坐标兜底，也未动用 2.0/80 末轮放宽（`detour-last-resort` 自然触发数为 0）。

### 未在 A–D 自然触发的保底分支因果自测（`.tmp_lw5/mech_test.py`）

- 非锁无间隙退回：桩 `_al_part_conflicts` 对 `R1` 恒报冲突后，`_al_place_parts` 返回 `problems=[]`，落位精确为 `(710.0, 475.0)`，note 为 `soft: R1 placed at proposed seat despite physical clearance (synthetic physical blockage)`（PASS）。
- `last_resort` 阶梯与文案：桩 detour 仅在 `ratio>=2.0` 放行时，`last_resort=True` 实测依次尝试 `[(1.25,15.0),(1.6,40.0),(2.0,80.0)]` 并记 `detour-last-resort: net N1 route (0, 0)->(100, 0) accepted under ratio=2.0 slack=80`；`last_resort=False` 只试 `[(1.25,15.0),(1.6,40.0)]` 且记原 `detour-relaxed` 文案（PASS）。
- `rail_failed` 跨轮重试：桩首次 `_al_place_flag_for_pin` 失败（旧代码立即 `return last_result` 拒图），改后进入后续轮重试并最终 `ok=True`（PASS）。
- 重叠 `text_boxes` 冲突返回 `[]`、18 位 MPN 下 `R1` value 框宽 `17.878`（PASS），总判定 `all_pass=true`。

## 3. Case B（全 `valueVisible=True`）离线 CLI 实测

命令（`PYTHONPATH` 指向本 worktree `src` 与根、`BOARDWISE_NO_AUTO_DAEMON=1`）：
```bash
E:/boardwise/.venv/Scripts/python.exe -X utf8 -m boardwise.cli draw plan --agent-proposal .tmp_lw5/caseB.json --circuit E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json --presentation E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json --profiles E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/profiles.json --page-box 0,0,1170,825 -o .tmp_lw5/plan.json --out-layout .tmp_lw5/layout.json --json .tmp_lw5/sum.json
```
- 实测 **`exit 0`**，stdout 尾行 `boardwise draw plan: 14 part(s), 47 wire(s), 19 flag(s); route=agent-adjusted; land with draw apply`。
- `sum.json`：`ok=true, outcome=planned, reason=, exitCode=0`；`plan.json` 直译 `wires=47`、`flags=19`、`parts=14`，note 含 `agent-adjusted adjustments: none` 与 `direct 1:1 draw-module translation`。

## 4. 唯一 pytest（`test_doc_claims`）

命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw5_soft --mode quick tests/test_doc_claims.py`
- 结果行：`121 passed, 2 skipped in 3.75s`，exit **0**（最终文档与证据写盘前/后均复跑通过，交卷前最后一次见 closeout 前输出）。

## 5. 残余风险

- 本批按任务书纯离线、禁 bridge/真机：未在立创 V4 宿主落图、未跑宿主 Protel2 重载对拍与原生 PNG 视觉签字；真机端到端闭环仍由后续授权批次执行。
- `ok=True` 下仍有模型文字类 `soft:` 记录（如个别 `text-overlap` 位号/旗名相交），按 LW1–LW4 口径软记录不作一票否决，需真机原生 PNG 亲看确认。
- Case A 输入提案本身将 `L1`/`R1` 设为 `valueVisible=false`（A 中这两颗值不印）；工程交付应优先用 Case B/C 这类全 `valueVisible=True` 提案。
