# LW7-APPLY-SPEED — `draw apply` 去重复 IPC、隐藏值安全通道与计时可观测

## 0. 结论与边界

- 改动范围：只改 `src/boardwise/cli.py` 的 `_draw_apply_flow`（所有 git diff hunk 均在 `async def _draw_apply_flow` 内，`_cmd_draw_apply` 与 `edit`/`review`/`lcedaapply.py`/`drawapply.py`/`drawcompiler.py`/`pagecompiler.py`/`tests/` 零改动）与本文档目录、原位更新 `docs/draw-agent-assets.md`。
- 本批 `allow_bridge=false`，**全程纯离线 fake 验证**，未碰 daemon/立创/真机；真机提速实测仍须主代理获授权后按「落图→宿主保存→关工程从磁盘重载→Protel2 逐脚对拍 + 原生渲染 PNG」闭环验收，当前状态为「离线提速与安全断言通过、真机未验收」。
- 53 项离线断言全部通过（`metrics_before_after.json` `assertions.ok=true, nChecks=53`）；`tests/test_doc_claims.py` L0 `quick` 通过（见 §5 最终复核读数）。

## 1. 真实 591.8 秒运行产物核对（`E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/retry_long1/apply_result.json`）

- 实测 `durationMs=591349`、`outcome="applied"`、`ok=true`、144 条 `steps`（字段 `action/purpose/ok/wrote/code/message/unknown`，无单步耗时）。直方图：`place_component` 27（14 器件 + 13 按库符号放的地旗）、`set_component_attribute` 14、`place_wire` 45、`place_power` 13、`component_pins` 28、`sys.get_document_source` 3、`sys.set_document_source` 1、`sys.get_project_file` 2、`sch.geometry` 3、`sch.netlist` 2、`doc.list` 2、`lib.device.search` 1、`sys.identity` 1、`sch.doc.save` 1、`export.render` 1。
- **28 次 `component_pins` 的真正位置**：第 3 段幂等探针 `read_pins(geometry)` 在空页上命中 0 个已放器件（0 次 RPC）；第一轮 14 次发生在第 6 段写线前脚位闸（行 `purpose` 全为 `read <des>'s own pin coordinates`），第二轮 14 次发生在第 9 段末尾 `postcondition_problems` 的 `read_pins(verify)`（画线/落旗/写值不移动器件脚，纯重复回读）。
- **14 次 `set_component_attribute` 全是无效重写**：`write.values` 与 `valueReadback` 显示 14 件在放件后 `Value` 已等于计划值（如 D41=`SMBJ5.0A`、J32=`TYPE-C-31-M-12`），随后才进 5b 逐件重写。
- **隐藏值与源码覆盖**：8 件 `valueVisible=false`（`J32,J33,J34,LED8,TP8,TP9,U56,U57`）触发 `doc.list` + `sys.get_document_source`（163KB+ 整页源）+ `sys.set_document_source` 整页灌回覆盖 + 再一次 `sys.get_document_source` 回读。`sys.set_document_source` 会重载文档，是该段高危且重的动作。
- **顺带查明 45 线中 27 条 `place_wire` 报 `!ok` 却不阻断的原因**：报错全是 `CONNECTOR_ERROR: the wire ... was reported created but its read-back does not match the request (the read-back polyline has 4/8/... point(s) but 2 were requested...)`，即宿主 pit 32 共线/搭接把后续短段合并进同一 `primitiveId` 导线，连接器严格逐点相等误报；`unknown=false`，末尾 `postcondition_problems` 双证 `live=[]`/`canvas=[]` 全过，`ok=true, outcome=applied`。本批**不改 `place_wire` 循环对 `CONNECTOR_ERROR`（`unknown=false`）的原行为**，只对 `unknown=true`（TIMEOUT/DISCONNECTED）加停笔保护。

## 2. 提速热点逐刀说明（改了什么、保守保留了什么）

1. **脚坐标缓存（`read_pins` 内按 `(primitiveId, (X,Y,Rotation,Mirror))` 缓存）**：写线前第 6 段仍对每个新放器件实发 `sch.component_pins` 并跑原 `placement_problems`（半格容差），脚位错照旧 exit 3 fail-stop 零拉线；第 9 段 `read_pins(verify)` 对 id 与 pose 均未变的器件复用缓存，`postcondition_problems` 的 `pins` 参数与比对逻辑一字未改；若末尾 `geometry` 中某器件 id 或 pose 变了，缓存自动 miss 重新实读。未应答（`payload` 非 dict）不缓存，避免把空表当事实缓存。
2. **`Value` 已一致跳过 `set_component_attribute`（5b）+ 复用放件后 `placed_geometry`**：放件循环后读一次 `sch.geometry` 存为 `placed_geometry`（替代原第 6 段开头那次 `sch.geometry`，不增净 RPC），用它补齐缺失 `primitive_ids`（省掉 `needs_ids` 单独发的 `ids_geometry` 读），并用原函数 `drawapply.value_problems(plan, placed_geometry)` 预检——某器件不在 problems 列表里（即 `OtherProperty.Value` 已精确等于 `part.value`）则跳过写，`write.values[]` 记 `alreadyMatches: true, skippedWrite: true, applied: true` 并由第 6 段 `value_problems`/`valueReadback` 原样复核兜底。只有真发出过 `set_component_attribute`（`value_write_issued > 0`）时才在第 6 段重读一次 `placed_geometry` 以读到写后值。`valueReadback.written` 保持原口径（resolved 条目数），不破坏既有消费方。
3. **隐藏值彻底改走 053U `sch.list_attributes` + `sch.move_attribute(valueVisible=false)`（第 4 点做了安全通道替换，未保留 `set_document_source`）**：核对 `connector/src/actions.ts` 确认 `schMoveAttribute` 与 `schListAttributes` 用同一个 `readAttributeField` 读 `Key`/`Value`，所以 `expectedValue = row["value"]` 与连接器 `before.value` 严格相等（即使宿主值是 `"={Value}"` 公式串）；`schMoveAttribute` 不限制父图元类型（`changeplan.py` 限 wire 只是 `ChangePlan` 计划 schema 限制，不是 bridge 动作限制），且自带 `guardPage(pageUuid)`、`getAll()` 定位、`parentPrimitiveId/key/value` 身份核对、`getState_ValueVisible` 可读性预检与 `get()` 写后回读。排除 `partvisibility._prints_designator(row)`（`={Designator}` 模板行绝不隐藏），遍历每个目标位号的全部 `Name` 候选行。首写前完成全部 `missing` 与 `unflagged`（缺 `valueVisible` 字段）预检，故这两类拒绝是**零属性写、零 `set_document_source`**（旧版 `unflagged` 会先把其余 7 行写进整页源码才拒，见下方对比）。宿主不支持属性 API 时 exit 3 `unknown` fail-closed，不回退整页源码覆盖。要求宿主活连接器已含 053U 动作（当前仓库连接器已具备；真机部署较旧连接器时需先确认连接器版本）。
4. **保守保留项（逐条给原因）**：
   - `sys.get_project_file` **保留 2 次**：第 1 次（§4 `before_export`）给 `addcomponent.designator_pool` 提供跨页工程位号池（036b 防宿主因他页同位号中途改名）及无 plan findings 基线时的 findings 基线；第 2 次（§10 `after_export`）给 `_baseline_findings(after_model)` 全工程 review 规则重算提供模型（`range` 差分实际用的是 `sch.geometry` 的 `census_items`/`census_changes`，不依赖导出）。第 2 次导出涉及全工程网表重算与 review 规则跨页交互，用「首份快照 + 已知增量」无法等价模拟，语义不确定，按任务书授权保留并在 `findings` 读不通时走原 `unknown` 不冒充 clean 分支。
   - `sys.get_document_source` **保留 1 次（S-01 图幅只读）**：仅 island-page / page-document plan 触发（`island_page_plan or page_document_plan`），`700AJ` 规定图幅 Width/Height 与 `Title Block` 属性唯一权威是页源记录，`sch.geometry` bbox 给不出 `Title Block Position`/`Blade Width`；本批把它旁边的 2 次隐藏值源码读与 1 次 `set_document_source` 全删了，所以 `get_document_source` 从 3 次降到 1 次、`set_document_source` 从 1 降到 0。
   - `sch.geometry` **保留写前 1 + 放件后 1（或写值后 2）+ 末尾验证 1**：分别服务写前 census/digest 守卫与幂等探针、写线前脚位/身份/值硬闸、写后独立 postconditions 与 `census_items` 范围逐图元比对——第 6 段那次是铁律「拉线前脚位校验」载体，不与末尾验证合并。`value_write_issued == 0` 时放件后与第 6 段共用同一次读，净 `sch.geometry` 仍是 3 次（不增反稳）；有实际 Value 写入时第 6 段多一次新鲜读（换取跳过整批属性写的大收益）。
5. **可观测计时与超时语义**：`call()` 内用 `time.perf_counter()` 计量并把 `ms` 写进本流程 `_edit_step` 返回字典（不改全局 `_edit_step`，`edit apply` 不受影响）；`mark_stage()` 累计 9 阶段墙钟 ms 到顶层 `stageTimingsMs` 并由 `done()` 统一落盘。拉线/落旗遇到 `unknown`（`TIMEOUT`/`DISCONNECTED`）立即停笔并 `done(3, "unknown", "wire_write_unknown"/"flag_write_unknown")`，把部分写入尝试写进 `write.connections`（末条带 `unknownOutcome: true`）。

## 3. Fake runner 前后对比（离线）

- 真 plan 来源：离线执行 `draw plan --agent-proposal docs/verification/draw-lightweight-overnight/dev01-r2/proposal_r1.json --circuit .../circuit.json --presentation .../presentation.json --profiles .../profiles.json --page-box 0,0,1170,825 --out-layout ... -o gen_plan_r1.json` 成功生成 `draw-module` plan（rc=0，14 parts / 45 wires / 26 flags，其中 8 件 `valueVisible=false`）。fake 桥接模拟宿主 `sch.geometry`、`sch.netlist`（`patchpin.live_pin_nets` 格式）、`sch.component_pins`（含 `editor_pose` 姿态）、`doc.list`/`sys.identity`、S-01 图幅源文本（`LIVE_SHEET` 1170×825，与计划 `(460,10,1160,190)` 标题栏 keepout 一致）、真 `sch.list_attributes`/`sch.move_attribute` 契约（含 `expectedValue` 严格核对与 `valueVisible` 状态回写）以及 `sys.get_project_file` base64 包。
- fake `match` 场景基线总桥接步数 **144 步**，与真实 591.8s 运行的 **144 步**同量级、每类动作一一对应（除 fake 的 `lib.device.search` 未放 Ground-GND 库器件故 26 旗全走 `place_power`、真机 13 个地旗走 `place_component` 外，动作直方图逐项一致）。

### 3.1 `match`（初始 Value 已等于计划值，8 个值行需隐藏）逐动作次数

| 动作 / 指标 | Before（HEAD `c6d8b1f`） | After（本批补丁） |
|---|---:|---:|
| 器件 `place_component`（含 designator 参数） | 14 | 14 |
| 落旗写入合计（`place_power` + 按库符号放的地旗） | 26 | 26 |
| `sch.place_wire` | 45 | 45 |
| `sch.component_pins` | 28 | 14 |
| `sch.set_component_attribute` | 14 | 0 |
| `sch.list_attributes` | 0 | 1 |
| `sch.move_attribute` | 0 | 8 |
| `sys.set_document_source` | 1 | 0 |
| `sys.get_document_source`（含 S-01 只读图幅 1 次） | 3 | 1 |
| `doc.list` | 2 | 1 |
| `sch.geometry` | 3 | 3 |
| `sys.get_project_file` | 2 | 2 |
| `sch.netlist` | 2 | 2 |
| `lib.device.search` | 1 | 1 |
| `sch.doc.save` / `export.render` | 1 / 1 | 1 / 1 |
| **桥接调用总步数（steps 条数）** | 144 | 121 |

- `match` 场景 before/after 均 `rc=0, ok=True, outcome="applied"`，`guardsChecked` 六项（`circuitSha256/presentationSha256/layoutSha256/profiles/pageUuid/census`）全部 `true`；`verification.ok=True`、`pinReadback.problems=[]`、`valueReadback.problems=[]`、`valueReadback` 全 14 件 `applied=True` 且 `readBack` 等于计划值；模拟宿主中 8 个目标 `valueVisible` 实值全部变为 `False`，`hiddenValues.confirmed` 8 件齐全、`readBack="confirmed"`。
- after `match` 的 `stageTimingsMs` 实测结构：`preconditionsMs/partsMs/attributesMs/pinReadbackMs/wiresMs/flagsMs/verifyMs/saveMs/renderMs` 九键齐全且全为 ≥0 int；所有 `steps` 均带 `ms`（int ≥0）。fake 不 sleep 模拟网络延迟，毫秒数很小，只证字段存在与累计逻辑；真机耗时分布需真机跑一次读取。

### 3.2 各模式与故障注入前后行为（证明铁律未削弱）

| 模式 | Before | After |
|---|---|---|
| `match` | ok=true, outcome=applied, reason=`-`；pins=28, setAttr=14, setDocSrc=1, moveAttr=0, wire=45, flag=26, save=1 | ok=true, outcome=applied, reason=`-`；pins=14, setAttr=0, setDocSrc=0, moveAttr=8, wire=45, flag=26, save=1 |
| `match_allvis` | ok=true, outcome=applied, reason=`-`；pins=28, setAttr=14, setDocSrc=0, moveAttr=0, wire=45, flag=26, save=1 | ok=true, outcome=applied, reason=`-`；pins=14, setAttr=0, setDocSrc=0, moveAttr=0, wire=45, flag=26, save=1 |
| `mismatch` | ok=true, outcome=applied, reason=`-`；pins=28, setAttr=14, setDocSrc=1, moveAttr=0, wire=45, flag=26, save=1 | ok=true, outcome=applied, reason=`-`；pins=14, setAttr=14, setDocSrc=0, moveAttr=8, wire=45, flag=26, save=1 |
| `pin_bad` | ok=false, outcome=unknown, reason=`verification_disagrees`；pins=14, setAttr=14, setDocSrc=1, moveAttr=0, wire=0, flag=0, save=0 | ok=false, outcome=unknown, reason=`verification_disagrees`；pins=14, setAttr=0, setDocSrc=0, moveAttr=8, wire=0, flag=0, save=0 |
| `post_bad` | ok=false, outcome=unknown, reason=`verification_disagrees`；pins=28, setAttr=14, setDocSrc=1, moveAttr=0, wire=45, flag=26, save=0 | ok=false, outcome=unknown, reason=`verification_disagrees`；pins=14, setAttr=0, setDocSrc=0, moveAttr=8, wire=45, flag=26, save=0 |
| `unflagged_hide` | ok=false, outcome=unknown, reason=`value_visibility_unflagged`；pins=0, setAttr=14, setDocSrc=1, moveAttr=0, wire=0, flag=0, save=0 | ok=false, outcome=unknown, reason=`value_visibility_unflagged`；pins=0, setAttr=0, setDocSrc=0, moveAttr=0, wire=0, flag=0, save=0 |
| `wire_timeout` | ok=false, outcome=unknown, reason=`verification_disagrees`；pins=28, setAttr=14, setDocSrc=1, moveAttr=0, wire=45, flag=26, save=0 | ok=false, outcome=unknown, reason=`wire_write_unknown`；pins=14, setAttr=0, setDocSrc=0, moveAttr=8, wire=1, flag=0, save=0 |

- 断言①–⑦全部通过（共 53 项断言，`failures=[]`）：
  - ① 不漏画：四个成功模式逐件核对 `write.placed` 14 件位号集合与坐标 `(part.x, part.y)` 精确一致、45 条 `write.connections` 折线顶点集合与计划 `draw_wires` 完全一致、26 个旗标全部落位，`place_*` 每器件/线/旗各一次；`valueVisible` 全 true 样例（`match_allvis`）`sys.set_document_source=0` 且 `move_attribute=0`（含隐藏值 `match` 也是 `set_document_source=0`）。
  - ② `component_pins` 在 `match`/`match_allvis`/`mismatch`/`match_genplan` 均由 28 降为 **14**（`pin_bad` 写线前也只读 14 次即停）。
  - ③ 初始 Value 一致时 `set_component_attribute=0`；初始 Value 不一致（`mismatch`，放件初始 Value 为 `LIB-PLACEHOLDER-WRONG`）时仍全写 **14** 次并全部 `applied=True`、`readBack` 等于计划值。
  - ④ `sys.set_document_source` 在 after **所有模式（含 8 隐藏值的 `match`）均为 0 次**；`valueVisible` 全 true 时严格 0 次。
  - ⑤ 末尾双证连通验证、`sch.doc.save`、`export.render` 在成功模式照常执行且 `ok=True, outcome="applied"`，`steps[].ms` 与 `stageTimingsMs` 全在。
  - ⑥ 脚位回读不符（`pin_bad` 偏移 +41）：before 与 after 均 **exit 3 / `ok=False` / `outcome="unknown"` / `reason="verification_disagrees"`，在拉线前 fail-stop**（`place_wire=0`、落旗=0、`save=0`、`render=0`）。
  - ⑦ 末尾 postcondition 不符（`post_bad` 第二次 `sch.netlist` 首岛网名被注入错误）：before 与 after 均 **exit 3 / `ok=False` / `outcome="unknown"` / `reason="verification_disagrees"`、`save=0`、`render=0`**，绝不冒充成功也不保存。
  - 附加安全证据 1（`unflagged_hide`，1 件 `Name` 行缺 `valueVisible` 字段）：after 在**零 `move_attribute`（0 次）、零 `set_document_source`（0 次）**下以 `value_visibility_unflagged` / exit 3 停在拉线前；before 则在拒绝前已对其它 7 行做了 **1 次 `sys.set_document_source` 整页覆盖**。after 也消除了这种「部分隐藏写已落盘才失败」的中间态。
  - 附加安全证据 2（`wire_timeout`，第 1 条 `place_wire` 抛 `TIMEOUT`）：before 继续盲写完全部 **45 线 + 26 旗**才在末尾验证报 `verification_disagrees`；after **第 1 条线超时即停**（`place_wire` 只发出 **1 次**、落旗 **0 次**、`save=0`），报 `outcome="unknown"`、`reason="wire_write_unknown"`，`write.connections` 如实记录 1 条 `ok:false, unknownOutcome:true` 尝试。

## 4. 疑似需 Wave B 对齐的测试节点与既有红项（`tests/` 一行未改）

用 `python tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_apply_speed --mode quick ...`（仅 L0 `quick`，未跑 `--mode focused`/全量）实测：

- `tests/test_doc_claims.py`：**121 passed, 2 skipped（exit 0）**（文档同步后复测仍全绿，见 §5）。
- `tests/test_lceda_apply.py` + `tests/test_572e_cli_contracts.py`：**79 passed（exit 0）**。
- 5 个相关文件一起跑（`test_054_draw_cli.py`、`test_664_unflagged_value_rows.py`、`test_054_drawapply.py`、`test_651_page_plan_landing.py`、`test_143d_page_and_census.py`）：**18 failed, 123 passed**。`test_651_page_plan_landing.py` 与 `test_143d_page_and_census.py` 全绿；`test_054_draw_cli.py` 内值写入/值不落地拒拉线/幂等 repeat apply/范围外不动属性等用例均**通过**（含 `test_the_apply_writes_each_parts_value_and_reads_it_back` 在跳过重写下仍全绿，证明兼容字段有效）。

### 4.1 因钉死旧 `sys.set_document_source` 隐藏契约而失败、需 Wave B 给测试 `_FakeEditor` 补 `sch.list_attributes`/`sch.move_attribute` 支持或迁移断言的 15 个节点

- `tests/test_054_draw_cli.py::test_a_flag_that_is_not_false_is_not_already`
- `tests/test_054_draw_cli.py::test_a_hidden_row_that_stays_printed_stops_the_run_before_any_wire`
- `tests/test_054_draw_cli.py::test_a_page_the_editor_will_not_focus_stops_the_run`
- `tests/test_054_draw_cli.py::test_a_read_of_some_other_document_is_not_this_pages_source[the-answer-is-not-a-page]`
- `tests/test_054_draw_cli.py::test_a_read_of_some_other_document_is_not_this_pages_source[the-answer-names-another-document]`
- `tests/test_054_draw_cli.py::test_a_read_that_does_not_say_it_was_complete_is_not_trusted`
- `tests/test_054_draw_cli.py::test_a_row_already_false_is_not_written_and_the_run_continues`
- `tests/test_054_draw_cli.py::test_a_row_the_document_does_not_carry_is_not_already`
- `tests/test_054_draw_cli.py::test_a_truncated_page_read_is_never_rewritten`
- `tests/test_054_draw_cli.py::test_a_write_that_grows_the_page_past_the_cap_is_not_confirmed`
- `tests/test_054_draw_cli.py::test_an_empty_document_is_not_already_either`
- `tests/test_664_unflagged_value_rows.py::test_a_flag_that_is_true_and_did_not_land_keeps_its_own_name`
- `tests/test_664_unflagged_value_rows.py::test_a_row_that_already_reads_false_is_still_confirmed`
- `tests/test_664_unflagged_value_rows.py::test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible`
- `tests/test_664_unflagged_value_rows.py::test_one_flagged_row_and_one_unflagged_row_fall_to_the_unflagged_verdict`

- 共同直接报错原文：`AssertionError: the flow called sch.list_attributes, which this fake does not answer`（来自 `tests/test_054_draw_cli.py` `_FakeEditor.call` 末尾 `raise AssertionError(...)`）。这批测试桩只实现了 `sys.get_document_source`/`sys.set_document_source` 隐藏路径，未实现 053U 属性 API；且 `test_a_page_the_editor_will_not_focus_stops_the_run` 钉的是「隐藏前必须切活动页 `doc.focus`」，而 `sch.move_attribute` 用 `pageUuid` 定位不需要切活动页（连接器内 `guardPage` 校验页身份，跨页寻址不依赖活动焦点），Wave B 对齐时需按新契约重写该测试意图（如改测 `guardPage` 页不匹配拒绝或行寻址身份不符拒绝）。

### 4.2 与本批改动无关的 3 个疑似既有基线红项（按归属披露，不陪跑、不掩藏）

- `tests/test_054_draw_cli.py::test_a_zero_candidate_compile_hands_over_the_guarded_manual_route`
- `tests/test_054_draw_cli.py::test_draw_compile_refuses_a_circuit_it_cannot_draw`
- `tests/test_054_drawapply.py::test_the_shipped_page_places_its_carriers_clear_of_the_floor`

- 证据：本批 `git diff` 全部 49 个 hunk 均在 `_draw_apply_flow` 内部（`-18890` 到 `-20999` 原行号区间），`drawcompiler.py`/`pagecompiler.py`/`drawapply.py`/`agentadjusted.py` 均未改动。前两个失败为 `draw compile` 期望退出码 5 实得 0（`assert 0 == 5`）；第三个是离线 `PageCompileResult` 报 `GrammarFailure(category="presentation-poor", detail="the arrangement of 4 module(s) ...")`（`draw compile`/`pagecompiler` 打包排版失败，与 `draw apply` 无关，方向上与同波 LW7-PAGECOMP 的编译减重域相关）。建议主代理对照 `base_sha=c6d8b1f` 基线确认归属。

## 5. 复现与收尾读数

- 离线 fake 复现脚本（本目录）：`fake_probe.py`（用 worktree `src` 跑；`match`/`match_allvis`/`mismatch`/`pin_bad`/`post_bad`/`unflagged_hide`/`wire_timeout` 及 `draw plan --agent-proposal` 离线生成真 plan）、`assert_after.py`（53 项断言）。运行环境：`BOARDWISE_NO_AUTO_DAEMON=1`，`PYTHONPATH=<wt>/src;<wt>`，解释器 `E:/boardwise/.venv/Scripts/python.exe -X utf8`。
- 完整 before/after 计数、各模式报告摘要与 53 项断言明细见同目录 `metrics_before_after.json`。
- 文档钉复测（`docs/draw-agent-assets.md` 原位更新后重跑）：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_apply_speed --mode quick tests/test_doc_claims.py` → **121 passed, 2 skipped in 3.87s**，`L0 quick passed`（`quick-b9692ad183`），**exit 0**。
