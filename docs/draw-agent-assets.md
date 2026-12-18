# 绘制线资产架构与复用清单

> **用途**：这是绘制线后续开发的**复用入口和资产边界**，不是新一轮自动布局路线。
> 开工先读本文，再决定是否需要新工具；能复用就不新写。新增/修改命令、合同、动作、
> 检查规则或证据时，必须同步更新本文和 `tests/test_doc_claims.py` 的对应声明钉。
>
> **当前路线**：**agent 判断功能关系与局部调整，编译器提供基础摆放/接线和检查。**
> 编译器不替 agent 决定最终布局，也不以全局最优为目标。

## 0. 开发前必读与记账规则

1. 通用纪律读根 [`AGENTS.md`](../AGENTS.md) 与 `boardwise` skill；绘制裁决读
   `boardwise-draw` skill。任务派单入口仍是 [`tasks/draw-line.md`](../tasks/draw-line.md)。
2. **先查本文的资产表，再写派单。** 派单必须写明：复用哪个现有资产、它为什么
   不够、只补哪一层薄缺口。禁止绕开资产盘点另起第三套模型、布局器、网表语义或
   真机执行器。
3. 所有 agent 局部调整记 **`agent-adjusted`**；编译器生成记 `automatic`，历史重放记
   `reference-replay`。三者不得混账。`route` 只说明来源，不证明图好。
4. 本文所列“已有”指**仓库中存在代码/合同/测试或证据**，不等于当前混合工作树
   已经验收，也不等于已发布。具体批次仍需核当前 SHA、测试和适用边界。
5. 新旧事实冲突时：**CircuitSpec 的电气事实、宿主回读、实际 pin 几何优先**；
   几何 hash 只证明“没动”，不证明“能看”。没有新的独立视觉，不得把旧判废图当基准。

## 1. 资产总图：已有的 agent 主链与辅助链

```text
电气事实 / 宿主回读
  ↓
draw explain、v4-facts、doc.list、geometry、component_pins、netlist、render
  ↓
AI：判断功能组、必须共岛的拓扑、拆/接/局部移动及停止条件
  ↓
draw move-propose（语义理由 → v1 工作单；`--layout` 从离线 LayoutPlan 写 v2 工作单）
  ↓
edit plan --move（工作单一致性检查 → ChangePlan；`--layout` 离线规划同一 planner，写 plan+after）
  ↓
moveblock：目标空闲、导线重画、逐脚后置条件、netlist identity
  ↓
edit preview / edit apply（经授权才写）
  ↓
sch.netlist + draw lint + export.render + 独立逐岛视觉
```

辅助链 `draw propose / draw compile / draw plan / draw apply` 可以产生初始草稿，
**不是这条 agent 主链的替代品**。编译失败时返回的 `recovery.route="agent-adjusted"`
和 `boardwise edit plan --move` 应该接入上面的主链，而不是被忽略后继续扩自动算法。

## 2. agent 可直接复用的工作单与局部操作资产

| 资产 | 已有实现与证据 | 能做什么 | 边界与当前缺口 |
|---|---|---|---|
| **`draw preflight` + `--preflight` 图幅证据** | [`cli.py`](../src/boardwise/cli.py)、[`commands/draw.py`](../src/boardwise/commands/draw.py)、[`test_700ai_draw_preflight.py`](../tests/test_700ai_draw_preflight.py)、[`test_700aj_page_size_chain.py`](../tests/test_700aj_page_size_chain.py) | 只读确认项目/页身份、真实 Width/Height、项目位号池与写授权；compile/plan 消费同一份版本化报告，live plan 在 compile/build 前重读图幅和页身份，apply 再核图幅与标题栏，A3↔A4、异页证据、unreadable 与手工声明冲突均拒绝 | 纯离线显式 `--page-box` 只是诊断，不是 live 证明；apply 不再接受手工 box 替代 unreadable 真实页。页编译器只消费默认 box-derived 标题栏，非默认角/inset 目前具名拒绝；未新增 DSH 工具，真机由当批评审单独记账 |
| **`draw move-propose`** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`cli.py`](../src/boardwise/cli.py)、[`commands/draw.py`](../src/boardwise/commands/draw.py)、[`test_agentadjusted.py`](../tests/test_agentadjusted.py) | 从 V4 evidence、designators、grid delta 和语义理由生成 `boardwise.agent-adjusted-move/1` 工作单；`nextCommand` 指向既有 `edit plan --move`；可选 `toRotation` 只声明单未镜像器件的 LayoutPlan/file 角旋转，目标空闲与网表一致仍标为未证明。`--layout` 离线分支从已编译 `boardwise-layout-plan` 写 **v2** 工作单：`evidenceSchema=boardwise-layout-plan`（真实值，不写 V4）、`sourceKind=offline-layout`、五个输入 hash、`identity` 全 `null`、`coverage.complete=false` 列三处缺口 | **不是布局器，也不执行写入。** `recompile-with-locks` 只适用于 direct move 被附件拒绝后的特定场景，且要求整 module 成员、合法旋转、非镜像；不能拿它解决任意拆/接或镜像问题 |
| **`edit plan --move --work-order`** | [`test_591_work_order.py`](../tests/test_591_work_order.py)、[`docs/draw.md`](./draw.md) §「The work order becomes a ChangePlan input」 | 在打开 bridge 前核工作单 schema、`mode=agent-adjusted`、`status=proposed`、器件组与 delta；生成带 `route="agent-adjusted"` 的 ChangePlan。`--layout` 离线分支在 `_open_cli` 前核五个 hash 与 v2 来源，用**同一** `plan_wires`/`check_target_free`/`plan_islands` 规划并写 `<stem>.after.json`；产出的计划 `source.mode=offline-layout`、`source.idKind=layout-index`，**`edit apply` 按三个独立锚拒绝（可读不可执行）**；`move`/`wireOp`/附件行的结构化 id 以 `layout:part:`/`layout:seg:`/`layout:label:`/`layout:flag:` 开头时同样在 `_open_cli` 前拒绝，全删三来源键不可绕过，只查结构化 id 字段不扫理由/值文本 | 工作单只是声明一致性检查，**不是质量证明**。仍需 moveblock 和 live guards；离线计划永不等于宿主可执行 |
| **P2a 已编译布局移动** | [全页脚位](../tasks/p2_page_pins.md)、[回归](../tests/test_p2_page_pins.py) | `plan_layout_move` 按 profile 核对全页脚位；附件规划与布线重算共用同一张表，`after.pinTips` 仍仅移动组 | 只生成离线计划。缺脚拒绝；未声明的直挂标签和跨界 T 仍拒绝，不能自动挪动占位器件 |
| **P2b/c 离线附件与固定 T** | [工作单约束](../tasks/p2_local_edit.md)、[直挂标签](../src/boardwise/engines/directlabels.py)、[固定 T](../src/boardwise/engines/fixedjunctions.py) | v2 `directLabelDecisions` 指定唯一脚尖标签随动或留置；`keepJunctions` 与显式 `wirePaths` 配对，重新证明原点上同网的一动一静两条线仍构成相同 T。计划绑定摘要，投影时重新推导，仍跑原有全页检查 | 留置仅直线接回原锚点，保留文字盒；[可见直挂字被异网线穿过则拒绝](../tests/test_p2_direct_print.py)。不迁移跨界 T，不接受重叠、额外交点、删折点或网名猜测。占用备选是逐张显式工作单，不是自动寻位 |
| **P2d 原始页读回** | [读回与回退](../tasks/p2_page_replay.md)、[适配](../src/boardwise/engines/pageimport.py)、[合成回归](../tests/test_p2_page_import.py) | `import_page` 返回 `reference-replay` 布局、符号表、图幅、来源清单及绑定摘要的 `.circuit` 草稿与 `.presentation`。`verify_page_import` 重读原件核对实例、单元、脚尖、线组、文字盒和附件，回退不覆盖源页；`render_import_preview` 只在诊断副本过滤隐藏字 | 归档页 UUID 不是宿主目标。`strict=True` 拒绝含未支持项的页，逐项见 `sidecar.unsupported`。读回相同不等于整页可读、宿主校准或计划可执行 |
| **P2e 锁的坐标系** | [锁合同](../tasks/p2_lock_frames.md)、[转换](../src/boardwise/engines/lockframes.py)、[回归](../tests/test_p2_lock_frames.py) | `module` 局部点加 frame 原点得到页点，含旋转；`page` 直接使用页点，只锁位置。先在同一页编译器验证同位，再测冲突 | 不将页锁解释成岛内锁；不能据此推断单模块入口接受 page 锁 |
| **离线 `isolate_part` / `attach_part` 数据 API** | [`engines/islandedit.py`](../src/boardwise/engines/islandedit.py)、[`test_islandedit.py`](../tests/test_islandedit.py)、``evidence/islandedit/SUMMARY.md``（本机路径 `../evidence/islandedit/SUMMARY.md`） | agent 已决定目标后，把器件从非 core 源岛隔离为新功能岛或接回同组目标岛；清理过期 attachment，保留 module.parts，复用结构与 archipelago 校验 | **只有引擎 API，没有 CLI/自动布局/画布写入。** 必须处理 core、owner 依赖、重复件、跨 group 和 seriesBranches 拒绝；传 `circuit=` 才运行完整网表关系校验，未传只有结构半段 |
| **`moveblock` 整块移动** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_037_moveblock.py`](../tests/test_037_moveblock.py) | 组解析、grid 检查、目标空闲、内部线平移、边界线正交重画、`postcondition_problems`、逐脚网表身份；v2 另支持单未镜像普通器件旋转 | 宿主不会替移动件拖动旧导线，所以必须重画。带 label/netflag 附件的边界线会拒绝；跨 pin T、未知/重复位号、off-grid 也会拒绝。**没有通用的 isolate/attach 语义操作** |
| **700V–700V3A 单器件旋转（moveVersion 2）** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`cli.py`](../src/boardwise/cli.py)、[`test_700v_repose.py`](../tests/test_700v_repose.py)、[`test_700v2_repose_after.py`](../tests/test_700v2_repose_after.py)、[`test_700v3_repose_live.py`](../tests/test_700v3_repose_live.py)、[`test_700v3a_sibling_routes.py`](../tests/test_700v3a_sibling_routes.py)、``700V2 验收``（本机路径 `../evidence/700v2/MAIN-REVIEW.md`）、``700V3A 验收``（本机路径 `../evidence/700v3a/MAIN-REVIEW.md`） | 工作单可选 `toRotation`；v2 显式 `moveVersion: 2 + to.rotation`（LayoutPlan/file 角），支持单件 0/90/180/270 旋转及可选平移。旋转后的 pin/body/text、目标占位、after-proof、fake live 写回均有证据，live 边界经 `editor_pose()` 做 raw↔LayoutPlan/file 转换；新脚尖与兄弟路径会避让并在返回前检查 T/180° | **只限单个未镜像普通器件，且附件只允许 keep。** 镜像、多器件、CBB/netflag repose、直接脚附件、受影响线 junction 具名拒绝；无附件 v2 也必须有 proof。只有离线/fake 证据，真机、P5、native 和视觉未覆盖 |
| **`move-block attachmentOps` 数据合同** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_700r_attachment_move_contract.py`](../tests/test_700r_attachment_move_contract.py)、[`700R 任务书`](../tasks/700r_attachment_move_contract.md) | 用版本化行陈述 netlabel/netflag 的 `keep` / `move-with-group`、所属 wireOps、原/目标位置与姿态；reader/builder 同责校验，旧计划缺省字节不变 | **合同本身不是移动能力。** 700S1/S2 已补离线规划与 after，700T 已接执行；无有效 after-proof 时 apply 仍零写拒绝 |
| **700S1 附件清单与受守卫导线规划** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_700s_attachment_move_plan.py`](../tests/test_700s_attachment_move_plan.py)、[`700S1 任务书`](../tasks/700s_attachment_move_plan.md) | `plan_attachments` 从合成 sch.geometry 生成附件行；`keep` 保留固定远端，`move-with-group` 平移一脚一直 stub 一末端附件；`plan_wires` 重算期望行，手造 ops 不能绕过其它脚/T/覆盖检查 | **只有两种简单形状的离线规划。** 700S2 已有 after；page_pins 空表也算未覆盖，700T 的执行仍需 after-proof 与 live 回读 |
| **700S2 LayoutPlan after 与完整离线检查** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/readability.py`](../src/boardwise/engines/readability.py)、[`test_700s2_move_after.py`](../tests/test_700s2_move_after.py)、[`test_700s2_collinear.py`](../tests/test_700s2_collinear.py) | `layout_after_move` 按显式 id→索引映射投影器件、导线、附件和所属文字；`review_move_after` 比较全页派生网表/wired 状态并跑 readability 与显式 `collinear_wire_overlaps`；受影响线附件必须全覆盖 | **只有离线 after，不是视觉通过或执行能力。** 旧 check 不自动增加 180° 规则；无法由 after wireOps 唯一重证的受影响线 junction、无 wire 直接脚附件仍拒绝，700T 才接 apply |
| **700T 工作单、after-proof 与受守卫执行** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`cli.py`](../src/boardwise/cli.py)、[`test_700t_after_proof.py`](../tests/test_700t_after_proof.py)、[`test_700t_attachment_apply.py`](../tests/test_700t_attachment_apply.py)、[`test_700t_v4_wire_attr.py`](../tests/test_700t_v4_wire_attr.py)、[`test_700t_netflag_replacement.py`](../tests/test_700t_netflag_replacement.py) | 工作单携带附件决定与 after-input；live planner 生成附件行和 `plan.after.json`，apply 重算 proof 后按 parts→删线→附件→重画→回读执行；支持 netflag delete+place_power、V4 wire-attr 换 id 和边界线 `wireRoutes: straight` | **仅限已验证形状。** 无 wire 直接脚附件、无法唯一重证的受影响线既有 junction 和 wire-attr move-with-group 仍拒绝；replacement 必须同 net/to/rotation/glyph 且唯一，额外增删不通过，P5 未验收 |
| **700AF 共享直出干线与显式结点** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_700af_shared_wire_junctions.py`](../tests/test_700af_shared_wire_junctions.py)、``P5 离线结果``（本机路径 `../evidence/700af/p5/result.json`）、``700AF 主审``（本机路径 `../evidence/700af/MAIN-REVIEW.md`） | 显式 `wirePaths` 的分支起点可落在唯一同网 sibling 内部顶点，after 派生 `LayoutJunction`；或终点接唯一未受影响同网既有端点。每根最多改一个锚，依赖有根无环，异网/歧义/双端改锚/共线重叠仍拒；不改 ChangePlan 或 after-input schema | 本行只覆盖 v2 + attachment path + 显式点列；v1 由 700AL 扩展。不允许重复共享段，不给自动 router/wireRoutes 新自由度；共享干线 live/apply/native 未验收；700AL 另证 fake apply，P5 诊断视觉与机器读数分开记账 |
| **700AL 多器件平移与既有 T 唯一迁移** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`test_700al_group_shared_t.py`](../tests/test_700al_group_shared_t.py)、``after 预览``（本机路径 `../evidence/700al/after.png`）、``主审``（本机路径 `../evidence/700al/MAIN-REVIEW.md`） | v1 多器件同一 delta 也可声明 wirePaths；before T 只在 after wireOps 以同非空 net、同参与 wire IDs 唯一重证时迁移，未受影响 T 保留、旧 T 替换、新 T 去重。复合链覆盖两移动件、内部线、两个 keep 标签、电源旗、共享 T、NC 和全部文字，fake apply 保存一次，NC 误接不保存 | **只证明该显式复合形状。** 跨未受影响线、异网、歧义、参与集变化、mid-run 和无 after T 仍拒绝；不支持任意 T、自动干线、多人旋转或真机。after.svg/png 是诊断预览，不冒充 native/视觉验收 |
| **700AG 目标姿态文字与 measured pin rows** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/svgpreview.py`](../src/boardwise/engines/svgpreview.py)、[`test_700ag_measured_text_after.py`](../tests/test_700ag_measured_text_after.py)、``校准证据``（本机路径 `../evidence/700ag/calibration.json`）、``700AG 主审``（本机路径 `../evidence/700ag/MAIN-REVIEW.md`） | v2 after-proof 用目标 pose 的 `symbol_rows` 只补 before 缺失的 reference/value kind；preview/readability 共用 `pin_rows`，measured number 替代通用脚号，name-only 不删通用 number；无校准 profile 保持旧 SVG 字节 | **只消费已有测量，不推广到其它姿态。** 直接 layout_after_move 缺省不变，非 v2/缺测量不补字；校准来自既有 native SVG，不是新真机测量。P5 的 U5 基线文字冲突未清，native/live/apply/最终视觉另账 |
| **700AH U5 功能岛平移** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、``离线结果``（本机路径 `../evidence/700ah/result.json`）、``U5 放大图``（本机路径 `../evidence/700ah/after-u5-zoom.png`）、``700AH 主审``（本机路径 `../evidence/700ah/MAIN-REVIEW.md`） | 复用 v1 整块移动与附件合同：U5 `(50,15)`，LED_K/PGND/COMP 以 move-with-group 平移合法直桩，LED_A 以 keep 保留原标签并用 `wireRoutes: straight` 直连；after-proof 与 32+2NC 全通 | **仅限这个已测形状与离线证据。** bent stub 不得 move-with-group；不改生产算法、不碰 U4/SEC_GND、不称 native/live/apply/最终视觉通过 |
| **`edit preview / edit apply`** | [`cli.py`](../src/boardwise/cli.py)、[`core/changeplan.py`](../src/boardwise/core/changeplan.py) | ChangePlan 预览、前置条件、执行、回读、后置条件与失败保留现场 | 写操作必须另获授权、工程白名单和 pageUuid；plan 可执行不等于视觉通过 |
| **位姿-only `sch.modify_primitive`** | bridge 动作目录与 [`docs/bridge.md`](./bridge.md) | 在受控局部调整中修改器件位置/旋转/镜像，不修改 BOM 属性 | 只写位姿；移动后导线仍需 moveblock 等机制处理，不能假设宿主会保持连接 |
| **ATTR `sch.move_attribute` / `PlanAttributeMove`** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_534r_attribute_moves.py`](../tests/test_534r_attribute_moves.py)、[`tasks/shared-platform.md`](../tasks/shared-platform.md) §053R/053U | 对 reference/value/net ATTR 做受控坐标、rotation/alignMode 调整；version 2 可在 wire/net 上控制重复网名可见性 | 必须唯一解析父图元和实际行，完成探针核对；不能清空网名或隐藏必要的可见去向。V3 已停止支持，真机以 V4 为准 |
| **`draw explain`** | [`commands/drawexplain.py`](../src/boardwise/commands/drawexplain.py)、[`test_652_draw_explain.py`](../tests/test_652_draw_explain.py) | 离线只读 `--summary`、`--net`、`--part`、`--from/--to`；查询同网/串联/并联/无关系/未知，支持 source-id 与多板 `--board` | 是 agent 的事实查询，不是布局决策器。`unknown` 和 unproven 不得被改写成已连通 |
| **`draw v4-facts`** | [`engines/v4facts.py`](../src/boardwise/engines/v4facts.py)、[`cli.py`](../src/boardwise/cli.py) | 从 V4 folder project 提取页证据、电源轨、接口、开放问题，可派生 CircuitSpec、PresentationSpec seed、profile book | seed **不是功能分岛**；跨页连通、方向、电压和总线成员仍需 agent 判断，不能自动补齐 |
| **P1 原生证据（离线 API）** | [单元与图元](../tasks/p1_units.md)、[旗标与页内事实](../tasks/p1_page_facts.md) | `native_unit_bindings` 逐放置核对；`flag_facts_from_board` 供 `enrich_circuit_spec` 使用；`collect_page_layout` 保留每页图幅、零段及标签锚点 | 多符号不代选，多放置不压平；缺图幅不补 A4。单元匹配不是姿态校准，也不证明可画、可写回 |
| **P3 旗标占位与求解预算（离线 API）** | [单脚投影](../tasks/p3_native_flag_projection.md)、[预约与改尾](../tasks/p3_flag_replay.md)、[旗脚实接](../tasks/p3_rail_contact.md)、[多脚轨首段](../tasks/p3_rail_stems.md)、[编译预算](../tasks/p3_draw_budget.md)、[拒因](../tasks/p3_diagnosis.md) | `flag_glyph_box` 按原生脚尖投影；`drawcompiler` 用现有旗位梯子复核引线、余量和现场预约。先看 `CompileResult.truncated` 与 `stop`，再看 `ok` 和已验候选 | 同形地旗不等于同网，同名也不能证明实接。预算是协作式停止，不是响应时限；截断不等于无解，当前排列超框也不是全局下界。机器通过不能代替逐脚和视觉验收 |

### 当前主路径应优先复用哪一个？

局部移动优先顺序：

1. `draw move-propose` 写语义工作单；
2. `edit plan --move --work-order` 生成 ChangePlan；
3. `moveblock` 判目标与逐脚后置条件；
4. 经授权才 `edit apply`；
5. `sch.netlist` / `draw lint` / `export.render` / 独立视觉。

**只有这条链无法表达时，才讨论新工具。** 例如当前没有通用 `isolate` / `attach`
命令，不能用 `moveblock` 的成功移动冒充语义拆岛/接岛已完成。

## 3. 数据与执行合同：必须复用，不能另造模型

| 合同 | 职责 | 使用边界 |
|---|---|---|
| [`CircuitSpec`](../src/boardwise/core/circuitspec.py) | 器件、网、NC、开放接口、连接等**电气事实** | 不塞功能分岛、阅读方向或视觉偏好；开放接口需要显式事实，而不是让几何器猜 |
| [`PresentationSpec`](../src/boardwise/core/presentationspec.py) | 功能模块、islands、mainPaths、旗/文字/侧向等**表达语义** | 是 agent 的语义输入，不是让编译器无限扩算法的许可证；多 group assembler 仅覆盖已入库的合成两组回归，不承诺任意多组页面 |
| [`LayoutPlan` / `PageLayoutPlan`](../src/boardwise/core/layoutplan.py) | 器件、导线、旗、标签、文字、岛戳、几何/provenance | 可用于机器检查与预览；`draw plan --layout` 只接受 PageLayoutPlan，单 module candidate 走 candidate 路径 |
| [`ChangePlan`](../src/boardwise/core/changeplan.py) | 受守卫局部变化、pre/postconditions、route、工作单关联 | 是 automatic 与 agent-adjusted 的共同执行合同，不应再建第二套 move executor |
| [`lcedaapply.py`](../src/boardwise/engines/lcedaapply.py) | 把既有 draw-module ChangePlan 翻译成官方 CLI 的封闭动作模板；写前核对工程/页 UUID，放件后逐脚回读，再进入导线阶段 | **只有内部 API，没有公开 CLI verb，也不自动选择 session/page**；保存默认关闭，超时/断连为 `unknown`，不得自动重试；只接受空 baseline 离线计划，声明 baseline 在官方 geometry 与 census 形状统一前具名 `UNVERIFIED_BASELINE`，不写第二套 census；布局与网表判断仍来自既有编译器和 ChangePlan |
| `PlanIsland / PlanMove / PlanWireOp / PlanAttachmentOp / PlanAttributeMove` | 组移动、导线操作、附件去向、ATTR 操作 | 属于 ChangePlan 的局部操作，不是新的功能分岛模型；`PlanMove` v1 只平移，v2 才写 `moveVersion: 2 + to.rotation` 并只支持单未镜像器件旋转；`PlanAttachmentOp` 有 700R 合同、700S1 简单规划、700S2 离线 after 和 700T 受守卫执行；无有效 proof 仍拒绝 |
| [`SymbolProfile`](../src/boardwise/core/symbolprofile.py) | 实测 body、pin tip、方向、长度、文字锚、合法姿态 | 必须实测并做方向一致性校验；raw Rotation 与 body/tip 冲突时以几何事实为准 |
| [`NativeSymbolArt`](../src/boardwise/engines/svgpreview.py) | 按 `symbol_ref + rotation + mirror` 注入实测原生 SVG | **独立于 SymbolProfile**。精确姿态缺失时 renderer 拒绝同符号部分回退，不能把方框当原生图 |
| `route = automatic / reference-replay / agent-adjusted` | 记录来源 | 不是质量等级；agent-adjusted 仍须全部 guard 与视觉验收 |

## 4. 回读、渲染与证据资产

| 资产 | 用途 | 必须遵守的限制 |
|---|---|---|
| `doc.list` | 工程、板、页身份和活动焦点 | R1 先核工程名、uuid、页名和现场，不能只靠拓扑相似度 |
| `sch.readback` | 页内器件与关键属性 | `unreadable/problems` 非空时不能继续当可靠输入 |
| `sch.geometry` | 器件、导线、文字、图幅、bbox | 有些段可能不可用；缺读数不能当“没有” |
| [`sch.place_wire`](bridge.md) | 按返回的 primitive ID 回验请求路径。宿主合并导线时检查全部线段及端部延伸的网名 | `readback.merged` 只描述该导线的回读。整页仍按源网表逐脚核对，离线回归见 [connector 测试](../connector/tests/572b-readback.test.mjs) |
| `sch.component_pins` | 实测 pin 坐标、编号、名字、Rotation、PinLength | profile 标定的基础，可与 body/tip 推导交叉验证 |
| `sch.netlist` | 编辑器自己的工程级网表 | 不用字符串网表代替逐脚分区；注意工程级视角与 host 自动命名 |
| `export.render` | 宿主文档 PNG/SVG/PDF，最终视觉证据 | 传 pageUuid；viewport screenshot 不能代替 document render |
| `sys.get_document_source` | 页源记录与图幅补充事实 | 可能截断，截断处不得解释为属性不存在 |
| `canvas.highlight` | 给 agent 标出待审器件/区域 | 先核当前焦点和 uuid 解析结果 |
| [`svgpreview`](../src/boardwise/engines/svgpreview.py) | 离线 LayoutPlan 诊断预览、文本/keep-out/native art | 默认 body/pin 是诊断层，不等于宿主外观；缺 native art 或文字锚时不得称完整视觉 |
| **官方 LCEDA CLI 适配（[`lceda_cli.py`](../src/boardwise/lceda_cli.py)）** | `lceda status` / `preflight` / `drc` / `netlist` / `render`。原生 DRC 取 PCB cached / fresh 或原理图 fresh；另可读 Protel2 和原生 PNG。 | assembly 层，封闭只读。`boardwise.lceda-cli-evidence/1` 保留 invocation、transport 与预期 UUID 核验；`source=lceda-cli` 与 bridge 证据不混。缺答案或 `incomplete` 不得当作无发现。见 §6.17 与[验收摘要](../tasks/lceda_cli_acceptance.md)。 |

### 本机工具与证据（2026-12-05，均非发布）

- **本机 DSH beta**：`boardwise-dsh 0.6.5-beta.700an.2`（desktop profile，绑定独立后端
  `outputs/beta/700an-20261205/backend`，不读 PATH 旧 0.6.3）。安装与真 DSH 读数在
  ``outputs/beta/700an-20261205/INSTALL.md``（本机路径 `../outputs/beta/700an-20261205/INSTALL.md`），
  逐次计时在 ``performance.json``（本机路径 `../outputs/beta/700an-20261205/performance.json`），
  「只限 4 器件单岛 RC 后端 compile、不是视觉通过、不是可迁移包」的边界写在同一份
  INSTALL.md 与本线任务书 [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)。
- **官方 CLI 事实盘点**：[验收摘要](../tasks/lceda_cli_acceptance.md)
  （能力、命令面与未验项）；adapter 合同 [`tasks/lceda_cli_readonly_adapter.md`](../tasks/lceda_cli_readonly_adapter.md)、
  [`tasks/lceda_cli_target_contract.md`](../tasks/lceda_cli_target_contract.md)；传输接线
  [`tasks/lceda_cli_transport.md`](../tasks/lceda_cli_transport.md)；
  [网表迁移](../tasks/lceda_cli_netlist_file.md)、[多页 ZIP 选图](../tasks/lceda_cli_render_zip.md)。

### 可直接学习的历史证据

- **agent 工作单闭环**：[`test_agentadjusted.py`](../tests/test_agentadjusted.py)、
  [`test_591_work_order.py`](../tests/test_591_work_order.py)。它们证明语义理由可以成为
  ChangePlan 输入，而不是一段无人消费的注释。
- **P44 人工/agent 联合座位**：``evidence/548J/wifi-canvas/agent-adjusted/RULES.md``（本机路径 `../evidence/548J/wifi-canvas/agent-adjusted/RULES.md`）。
  重点是按真实宿主脚侧和功能组联合摆放，供电/回流/文字/宿主路径一起验收；**不是**复制坐标。
- **P42 native art 提取与 manifest**：``evidence/548P42/README.md``（本机路径 `../evidence/548P42/README.md`）。
  可复用“原生组提取、去人工 ATTR、逐脚与来源 hash、限定姿态等价证明”的方法。
- **P108 独立验收**：``evidence/548P108-independent/README.md``（本机路径 `../evidence/548P108-independent/README.md`）。
  有独立重编、逐脚负控、native 载体拒因和缺精确姿态判废，是“机器 ok 也不能交付”的完整样例。
- **moveblock 边界与 P47 附件问题**：[`test_037_moveblock.py`](../tests/test_037_moveblock.py)。
  说明移动件必须重画导线，label/netflag 附件不能被当成普通远端点。
- **700Q 反例**：``evidence/700q/direction-fix/REPORT.md``（本机路径 `../evidence/700q/direction-fix/REPORT.md`）、
  ``evidence/700q/end-tap/MAIN-REVIEW.md``（本机路径 `../evidence/700q/end-tap/MAIN-REVIEW.md`）。
  前四行方向事实修正确实有效；继续扩 attachment 自动座位仍产生短接并回滚。
  **这是自动优化越界的反例，不是质量基准。**
- **P5 agent 功能分解决策与初摆反例**：[`docs/p5-agent-decision.md`](./p5-agent-decision.md)。
  分压 `R7/R8` 与驱动 `U4/R9` 的拆分和合并无 attachment 对照均被视觉/硬拒否决，
  说明拆/接必须先由 agent 判断并逐次看图，不能用 compile ok 代替功能验收。
  后续 R8 裸改 LayoutPlan 坐标还产生多网短接，**禁止绕过 moveblock 的附件和逐脚后置条件**。

## 5. 编译器与检查器的正确位置

### 5.1 编译器只保留辅助职责

- `draw propose`：把意图提成 PresentationSpec 草稿，不能替 agent 决定功能拓扑；
- `draw compile`：生成初始候选与具名拒因，`ok=True` 只说明存在合法候选；
- `draw plan`：把候选变成受守卫的 ChangePlan，不是额外的美学评分；
- `draw apply`：执行已有 ChangePlan 并回读，不替 agent 决定拆/接/停止；
- `islandlayout / drawcompiler / pagecompiler`：基础摆放、辅助接线和具名拒绝，
  不再作为 agent 的主决策器；
- `draw islands propose` / `serviceGroups` / `mainPaths`：是语义表达入口，
  不能被宣传为已经解决所有功能拓扑或任意三脚 attachment。

**停止原则**：不再以“覆盖所有方案”为目标扩姿态梯、路由梯、评分层和 attachment 特例。
需要瘦身的算法先列调用面、公开合同、旧证据和测试，再决定保留、降级或删除；
不能为了简化而一刀切破坏旧 ChangePlan 与已验收页。

### 5.2 检查器是硬边界，不是优化目标

当前可复用的检查主要来自 [`readability.py`](../src/boardwise/engines/readability.py)、
`derive_netlist`、`draw lint`、`moveblock.postcondition_problems` 与 apply 的范围守卫。

| 问题 | 当前资产与口径 |
|---|---|
| 器件与器件重叠 | body/pin 几何和 occupied 检查，不能放过 |
| 导线穿器件/旗标本体 | `wire-through-body` / `flag-body-on-wire`，不能放过 |
| 文本、网络标签、位号、值重叠 | `text-overlap`、host row 与 `pin-text-press` 等；不能用隐藏文字冒充修复 |
| 导线压在引脚线上 | `wire-on-pin-line`，不能放过 |
| 未声明 T 结/错误短接 | `undeclared-junction` 与逐脚分区，不能放过 |
| NC 误接、声明脚漏接 | `nc-pin-connected` / `required-pin-not-connected`，不能放过 |
| 分压取样脚与旁脚重合 | `mainPaths[].attachments` 把取样脚放到分压中点时，若宿主异网引脚与任一端脚或中点重合，将宿主沿声明侧退出一个引脚间距，三段实线接到同一 T 结点。现有正常中点接法仍可用。无法形成合法支线时，整页编译回报冲突和调整建议。回归见 [脚位与 T 结点](../tests/test_draw_attachment_foreign_pin.py) 和 [编译拒绝回执](../tests/test_draw_island_attachment_refusal.py)。Test V4 候选已离线逐脚核对，原生整页视觉待验。`第一轮复核`（本机路径 `../evidence/draw-stage1-review/REPORT.md`） |
| 侧接器件挡住其他器件的接线脚 | `mainPaths[].attachments` 摆位按实测符号的合法姿态逐个检查侧接后的本体。已坐定器件的声明接线脚落在本体内部时，继续检查同侧姿态，耗尽时报告受挡的脚。Test V4 中 U4 让开 D3.2、C13.2，仍须逐岛重验穿体、压字与共线回叠。见[真实功率岛及侧移边界回归](../tests/test_draw_attachment_covered_pin.py)与`局部、整页对照`（本机路径 `../evidence/draw-tap-occupancy/REPORT.md`）。 |
| 整页同时遇到几何硬错与样式超限 | `draw compile` 在同一条拒绝中先列硬错总数、第一项的类型与对象，再列样式超限数及第一项实测值。需要所有明细时读引擎的 `RejectedCandidate.violations`。Agent 可据此回到具体器件和线段。见[混合拒绝回归](../tests/test_draw_island_mixed_refusal.py)与`Test V4 同一输入前后回执`（本机路径 `../evidence/draw-mixed-refusal/REPORT.md`）。 |
| 编译后岛块越出图框 | 拒绝回执逐边给出超量与达到该边最远处的岛。多个岛并列时列出前三个及剩余数。Agent 先检查这些岛的局部布局、同页摆位和标题栏。见[越界与并列回归](../tests/test_draw_island_overflow_guidance.py)和`原框拒绝回执`（本机路径 `../evidence/draw-overflow-reading/combined.json`）。 |
| 混合功能岛内的异网贴线与绕行 | `mixed-island` 在既有布线器中比较两种直角拐法，并在格点搜索时按相邻异网的平行投影长度计价。普通信号按端点跨度占用通道，已声明的直连主干优先。同一宿主的双信号端子可优先就近放置。三格是布线偏好，器件引脚附近仍可能更近。回归见 [test_draw_close_parallel_runs.py](../tests/test_draw_close_parallel_runs.py)。电机与蜂鸣器的原框对照见`测量记录`（本机路径 `../evidence/draw-close-runs/verification.md`）。逐脚与走线读数通过，真机文字及整页视觉待验。 |
| 越出图幅/标题栏禁地 | `out-of-page` 与 pageframe keep-out，不能放过 |
| 岛间距离与功能分区空间审计 | `check_page` 的 700AK 六项 soft evidence：`page_spatial_audit`、`page_min_drawing_gap`、`page_min_frame_margin`、`page_min_drawing_margin`、`page_frame_utilization`、`page_drawing_utilization`；复用 `_page_drawn_objects`，逐岛 role/parts/frame/最终 bounds，给最近对象精确距离和四侧余量。测试 [`test_700ak_page_spatial_audit.py`](../tests/test_700ak_page_spatial_audit.py)；compile JSON 与 pageEvidence 同步输出 |
| 岛间铜导线（700AN） | **硬拒，不是软度量**：先问两岛之间有没有铜——有则必须同岛，无则只靠名字，`mainPath` 不是例外。归属 `engines/pagecompiler.py`（页级 `flow.mainPath=true` 的模块间边在编译前具名拒绝）与 `engines/readability.py`（对声明与实际跨模块导体双硬拒）；回归 `tests/test_700an_cross_island_wires.py`；**未做全量或真机验收；RC 离线视觉已做且两候选均判废**，不得写成已验 |
| 网名竖排/载体不对 | `name-row-vertical`、`native-label-off-carrier`，不能放过 |
| 90° 无结点穿插 | `_proper_crossing` 可以识别；当前部分 island 编译还用 soft floor 限制比例，**agent 主导的新口径应把无结点 90° 穿插当诊断，不为零交叉绕大图；变更前必须单独裁决，不能静默放宽** |
| 180° 共线重叠 | 必须作为硬错误。700S2A 的 `collinear_wire_overlaps` 已覆盖异网/同网/反向/自回叠正反例，并由 move-after 显式合并；**旧 `readability.check` 不自动调用，不能宣称所有既有编译入口都有这道闸** |

特别提醒：endpoint 落在另一网导线上与 90° 穿插不是一回事；未声明 T 结必须拒绝。
同名不等于可以任意共线，异名也不等于 90° 就短接，最终要看铜连接和 junction。

## 6. 当前明确不能宣称已经有的能力

1. **没有通用 `isolate` / `attach` 命令**能把器件按语义安全拆成新岛或接回宿主岛；
   `moveblock` 的移动与 netlist identity 是必要基础，但不是完整语义操作。
2. **没有完整的一条 agent 循环命令**自动完成 inspect → 拆/接 → check → render。
   当前应该先用现有小命令组成短循环，而不是再写第二套 executor。
3. **多 group archipelago assembler 只有有限合成证据**。两组 LDO、四个子岛及单组几何锚已入库回归；任意组数、任意拓扑、真机与原生视觉仍未覆盖，不得写成通用多组页面能力。
4. **NativeSymbolArt 不是所有符号/姿态的现成库**。每份 art 必须有精确姿态来源或限定等价证明。
5. **180° 共线硬闸目前只由 move-after 显式调用**，不能仅凭函数存在就宣称旧 `check()`、
   所有编译入口或真机回读已自动覆盖；其它入口需要各自显式接入与反例。
6. **`recompile-with-locks` 不是通用局部移动方案**：要求整 module 成员，且镜像/非 360 旋转等会被拒绝。
7. **编译 ok、ChangePlan 可执行、route=agent-adjusted、逐脚全通，都不等于视觉通过。**
8. **700R/700S1/700S2/700T 已有附件合同、规划、after 与受守卫执行**：只覆盖已验证的
   两种简单形状、netflag replacement、V4 wire-attr replacement 和边界线 `straight`；无有效
   after-proof 仍拒绝，无法唯一重证的受影响线**既有** junction 与无 wire 直接脚附件未支持，P5 交付图未验收。
9. **700V–700V3A 的旋转不是通用 repose**：只支持单未镜像普通器件、四分之一转和附件 `keep`，
   证据止于离线 after-proof 与 fake live。镜像、多器件、CBB/netflag、真机、P5/native/视觉
   均未覆盖；带标签旋转若留下竖排名字或其它 hard 拒因，仍必须拒绝而不是删字放行。
10. **700AF 的共享干线不是通用改网或真机执行能力**：只覆盖两种显式锚与 after 的声明 T；
    自动布线、任意 mid-span 接入、重复共线、异网结点仍拒绝，live/native 未验收；fake apply 由 700AL 覆盖。
11. **700AG 的文字行只补有测量的缺口**：rot0 数据不能外推 rot90/镜像；preview 的 measured box
    不是 native export；U5 基线由 700AH 另批验收，本项能力本身不把 P5 整页/native 写成通过。
12. **700AH 只证明一次 U5 离线平移**：不是所有岛的自由搬移；附件形状、目标占位、逐脚身份与
    视觉必须逐次重证，native/live/apply 仍未覆盖。
13. **700AK 是空间审计，不是自动布局优化或视觉签字**：它不改岛、不改 packer/排名，
    利用率是 bounding extent 而非真实占用/油墨覆盖率；要改善岛群座位仍需另批规格、布局与视觉验收。
14. **700AL 只证明显式多器件共享 T 复合形状**：before T 必须同网同参与集唯一重证；
    任意 T、自动干线、多人旋转、真机和 native/最终视觉仍未覆盖，fake apply 不得外推。
15. **700AN 的岛间零铜是编译前具名拒绝与检查器硬拒，不是已验收的整页能力**：拒绝路径与
    回归是在本树内实现的规则闸，**全量、真机与 native 渲染未覆盖**；RC 两张离线候选已经独立
    视觉复核并全部判废（FILT 断头标签 / C1 引脚不直出等，见 700AO），不带这一句就宣称
    「跨岛已经有闸、RC 已交付」等于拿文案跑赢数据。
16. **700AO（单模块内部网误发 port 标签）未开工**：700AN 同批的两张单岛 RC 候选机器 ok、
    8 脚连通，但**独立视觉判废**（FILT 断头标签、C1 引脚不直出）；它修好之前，RC 候选不得
    记自动整页、不得交付，`compile ok` 也不得写成视觉通过。
17. **官方 LCEDA CLI 是主通道：只读、封闭、证据型**（岳 2026-12-07 裁，此前写「可选事实提供器」）：
    `lceda_cli.py` 提供三种 DRC、原理图网表和原生渲染，
    **不暴露官方客户端的任意 JS `invoke`**、不产出 verdict、不替换离线模型；正常标签宿主 + 官方 4.1.123
    下，直接 CLI 的 `b6fbe5be75b71b39` 页 **26 条原生 warn**（`state=failed`，**不得写成 clean**）。
    真实 DSH 三工具也已验，当前 `d87d88fe7344edee` 页 preflight complete、原生 DRC 为 0 项，
    只限该页（本地 `evidence/lceda-cli-dsh/REAL-CALL.md`）。
    PCB `260f9f1388330f3c` cached/fresh + groups 已验：cached 1 条网表不一致、fresh 0 项，
    两个 `checkedAt` 并列保留（本地 `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`）。
    netlist、native render、review 消费三工具已验（2026-12-07）：`boardwise_lceda_netlist`
    38,563 B / 2,792 行 Protel2（43 器件段/40 网络段）、`boardwise_lceda_render` 原生 PNG
    281,796 B / 1191×846（SHA `82C1639B…C1E750`，视觉非空）、
    `boardwise_review_official_evidence` 合并 `report.officialCli` 独立节（capture 4,458 B、
    `verifiedAgainstReport=true`）、`boardwise_review_read` 支持 `section=officialCli`，
    `VERDICT_FIELDS_CHANGED=[]`，当时插件 23 个工具；报告仍 `incomplete`/76 ERROR，
    退出 0 = 证据完整读取、**不是 clean、不可投板**。12 月 9 日已迁移 `getNetlistFile`，
    12 月 12 日多页 ZIP 已核 P16（7/7）。报告入口仅合并 DRC；真实 bridge `review_evidence` 受既有
    检查点闸阻塞、`finalize` 因 222 项人工摘要未签。证据
    `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、
    `evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-DSH.md`。
    Low 完整性标签宿主（树内 exe）注定失败，验收必须用正常标签位置或用户 Medium 会话启动。
    多 session 显式选择，不自动 open/stop/close/abort/切页，只碰任务书点名的 `test V4`。

这些缺口要派单时，先写清“现有资产为何不足”，不得把缺口重命名为新框架来绕过。

## 7. 后续开发的标准动作

### 7.1 开始一个绘制任务前

- [ ] 已读 `boardwise` / `boardwise-draw` skill 与本文；
- [ ] 已用 `draw explain` / V4 facts / 宿主回读确认电气事实，不从旧图猜；
- [ ] 已写出必须共岛的功能拓扑和允许拆出的附属件；两岛之间有没有铜先问清（有则同岛，无则名字，`mainPath` 不是例外）；
- [ ] 已在资产表选择现有工作单、局部操作、检查和渲染路径；
- [ ] 若主张新工具，已写清现有资产为什么不能完成，以及只补哪一层；
- [ ] 已定义“够读即停”的条件，而不是全局最优目标。

### 7.2 做一次 agent 调整时

- [ ] 先存 before：geometry、netlist、render、必要的 pin/profile hash；
- [ ] 用 `draw move-propose` 写语义工作单，或说明为什么现有工作单不适用；
- [ ] 用 `edit plan --move --work-order` / ChangePlan 执行受守卫变化；
- [ ] 重新检查目标空闲、逐脚身份、重叠、180° 共线、未声明 T、NC 与图幅；
- [ ] 重新 `export.render`，由 agent 逐岛判断功能、同类一致性、绕线和标签方向；
- [ ] 记录 `agent-adjusted`、after 证据和未解决项；达到“够读”就停止。

### 7.3 完成或停止一批时

- [ ] 编译/检查、逐脚、视觉三项分开报，不能互相替代；
- [ ] 没有把 90° 无结点穿插误报成短接，也没有把 180° 共线或未声明 T 放过去；
- [ ] 没有把缺 native art、缺方向/文字事实或缺 profile 说成已验收；
- [ ] 已更新本文的资产状态、边界和证据链接；
- [ ] 已更新 `tests/test_doc_claims.py` 的对应声明钉，并跑受影响测试而非默认全量；
- [ ] apply、git 写、push、发布、移动/删除均按当时授权执行，没有借文档授权代替操作授权。

## 8. 本文维护原则

- 资产新增、改名、退役或边界变化时，先改本表再宣传能力；
- 每条“已有”都应有源码/测试/证据链接，不能只写口号；
- 每条“没有”都要能由反例或 named refusal 复核，不能把未评估写成不支持；
- 旧证据只说明当时能力，不自动覆盖当前混合工作树；当前状态以实际 SHA、测试和回读为准；
- **复用优先于新造，agent 判断优先于自动优化，检查器负责拦住坏图而不是追求美图。**
