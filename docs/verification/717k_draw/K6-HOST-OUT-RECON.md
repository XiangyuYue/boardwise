# 717K-K6A HOST_OUT 可见载体根因侦察

## 裁决

HOST_OUT 的交付短桩**真实存在**，K5 的脱线首先是 `svgpreview` 未消费交付结果的问题，不是已证明宿主断线。下一小批只修预览对真实交付线的投影，不改 LayoutPlan、不改 `drawcompiler`、不改 `drawapply`、不让预览自行猜 stub。K5 的 GND、支路、S-22 和小蓝标拒因均不关闭。

## 证据

1. `k6-t0-module-plan.log`：T0 的真实 `module_plan` 返回 `PlanDrawWire(net=HOST_OUT, points=[(355,715),(365,715)], from_pin=J1.2)`。`draw_downgrades` 明确：宿主不能放 netlabel，因此以 10 单位 stub 载名，否则该脚在工程网表中无名。
2. `drawapply.module_plan` 的裸网分支（1765–1857）把无导体的网名补成 PlanDrawWire；`_place_label_stub`（4250 起）从现有候选中选位，`_stub_name_row`（3646 起）按现有宿主 name-row 规则打印，不是静态 LayoutLabel.bbox 的替代品。
3. `svgpreview._label_carrier_row`（612–668）只读 `layout_plan.segments`；`render_svg` 的 wire 循环（1207–1216）也只画这些段。无 carrier 时，1240–1259 仍画静态 bbox 文字作诊断，于是 HOST_OUT 在远处脱线。
4. `k6-t3-module-plan.log`：T3 在 `module_plan` 阶段被具名拒绝，OUT 的 `(305,630)` 与 `(420,630)` 名字不在各自 wire run 上。这是另一项 native-off-carrier 缺陷，不能用预览补线掩盖。

## 三种最小改法

| 方案 | 做法 | 评价 |
|---|---|---|
| A（推荐） | `render_svg` 新增可选 `delivery_wires`，由调用方把真实 `module_plan.change.draw_wires` 传入；复用现有 wire/name-row 规则，默认 `()` | 不修改 LayoutPlan，不改变默认输出，不引入第二布局器；能证明显示的是实际交付线 |
| B | 编译阶段把裸网 stub 直接写进 LayoutPlan.segments | 会改变几何、逐脚、候选与所有既有 hash/门禁，风险最大，不为预览缺口扩合同 |
| C | 预览自行调用 `_label_stub_candidates` 并选首选 | 代码少，但可能不同于 `_place_label_stub` 的真实选位，且会掩盖 T3 的 module_plan 拒绝；只能作明确标注的诊断，不作验收 |

## K6B 实施边界

- 文件域优先只含 `src/boardwise/engines/svgpreview.py`、对应预览测试、`tests/test_717k_rc_mechanism_experiment.py` 与 K6 证据；不改 `drawcompiler.py` / `drawapply.py`。
- 可选输入使用既有 `PlanDrawWire`，不是另建 DeliveryLayout。`write_preview` 继续转发 options；缺省 `delivery_wires=()` 时旧 SVG 必须逐字节不变。
- 交付线参与线绘制、name-row 计算与边界预留；静态预约盒不得再被当成该网唯一可见去向。重复段按 net+points 去重，不改原 LayoutPlan。
- T0/T1 用真实 `module_plan` 产生输入；T2/T3 的 native-off-carrier 拒绝仍具名保留，另批处理。

## 预测读数

1. T0/T1 预览应出现 J1.2→`(365,715)` 的短横线，HOST_OUT 名字沿该线而非远悬于 x=481.5–544.5 的静态盒；其它几何对象不变。
2. 缺省 `delivery_wires` 的既有预览字节不变；加入真实线后只新增对应 wire/name-row 与边界，不改网表。
3. 独立视觉只把 HOST_OUT 这一项重审为可能通过；GND 混向、R2/C1 地端、T0/T1 S-22 和其它拒因仍保持 FAIL，不能写整页通过。
4. T3 的 module_plan 拒绝原文必须仍在证据中，不能用“预览有线”把它消掉。

## 验收与变异

- 解析 SVG 验证 HOST_OUT 线段与文字行来自真实 PlanDrawWire；核对文字行 ruler 与交付一致，而不是仅搜到 `HOST_OUT` 字符串。
- 缺省输出字节回归；错网/错误 anchor/重复线必须拒绝或明确去重，不能静默改变原布局。
- 至少两类变异：移除 delivery wire 应恢复可见脱线；错置 name-row 或 wire 应使对应断言先红。Copy-Item 恢复并核 SHA。
- 新生成的 T0/T1 图必须由未参与实现的读者重看，只签 HOST_OUT 项，不把其它 K5 拒因一并放行。

## 停止线

若需要手写 LayoutPlan、修改电气网表、伪造 module_plan 输出、隐藏 T3 拒绝或让预览自行猜坐标才能通过，立即停止，不称机制成立。原生编辑器写回、保存后回读与真机仍未授权。
