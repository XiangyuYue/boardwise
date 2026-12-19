# P2a｜已编译布局的全页脚位证明

基线：本地 `19ca008`；`agentadjusted.py` 在该提交干净，工作树另有 708–712、独立页 SVG 接线及审查线改动。仅改离线 `plan_layout_move` 及其局部校验、新增 `tests/test_p2_page_pins.py`，更新绘制盘点；不修改共享模型、规划器、真机入口或工作单 schema。原件和指纹在 `.tmp_p2a/before/`，回退只反向本批差分，不整文件覆盖混合工作树。

## 复现及约束

1. 冻结 M11 C 方案，C19 左移 10，线上 VCC3V3 旗随动，路径按工作单。旧入口已经读到 6 件 15 脚，却报 `needs page_pins covering every ordinary part`。输入与历史工单五个摘要逐项一致。
2. `layoutgeometry.pin_points` 是坐标唯一来源。按放置位号和对应 profile 的脚号核对整页，包括固定件和未连网脚；缺行、空行、缺脚、错误脚号、非有限值均须在生成计划前拒绝。这是相对输入档案的覆盖，不是对档案外实物脚位的测量。
3. 把这份表传给 `plan_attachments` 和 `plan_wires` 内的二次推导；`after` 的 `pinTips` 仍只列移动组，复核仍以全图网表和 `verify_after_proof` 为准。保留手工折点、固定件姿态及文字；`keep`、随动、仅路径和普通移动分别覆盖。没有绕过 `edit apply` 离线拒绝。
4. 缺 U1 必拒；完整表只能把 M11 推进到直挂 GND 拒绝，不能当作合法移动。其余五道历史题按旧 delta 和输入逐项比较。直挂附件、跨界 T、落点搜索、原始页适配与锁语义另批；本批不授权原生写回、全量或提交。

## 验证范围

`tools/release_check.py` 先 quick / retry-failed，再点名 release：`test_p2_page_pins`、`test_offline_move_plan`、`test_agentadjusted`、`test_037_moveblock`、`test_700s_attachment_move_plan`、`test_700s2_move_after`、`test_700t_after_proof`、`test_700z_agent_wire_paths`、`test_owner_rules`、`test_architecture`、`test_layer_rules`。隔离变异：漏传首次附件、漏传重算、绕过完整性核对；点名用例必须红。另核两条合成正控、过期摘要/假页面/占位/离网格四个负控、六份冻结工单。记录见本地 `evidence/p2a-pins/`。
