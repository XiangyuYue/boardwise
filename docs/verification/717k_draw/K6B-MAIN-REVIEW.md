# 717K-K6B 主代理验收：HOST_OUT 单项通过，整页未验收

## 裁决

K6B 通过其实现与单项视觉验收：`svgpreview` 可选消费真实 `module_plan.change.draw_wires`，T0/T1 的 HOST_OUT 均由 J1.2 经绿色短横线接到蓝色虚线框和名字。只关闭 HOST_OUT 单项，T3 native-off-carrier 与 K5 的 GND、支路、S-22、小蓝标问题均未关闭，整页仍不交付。

## diff 与合同

主代理按开工备份而非 HEAD 检查增量，避免混入 svgpreview 既有未提交 hunk。实际新增：

- `_delivery_sequence` / `_delivery_carriers`：容器、net、有限二维点校验，按 net+points 去重；
- `_label_carrier_row`：交付线成为 carrier，centered 复用 `drawapply._StubRun/_stub_name_row`；
- `render_svg`：交付线绘制、name-row、caption、无 page_box frame，缺省空路径保持原分支；
- `_content_boxes`：交付线进入边界。

缺省与 `delivery_wires=()`、`[]` 均与 K5 保存 SVG 逐字节一致。T0/T1 的 10 条交付线仅新增 HOST_OUT 一条，其它 9 条去重；LayoutPlan、输入 wires 与几何 hash 未改。T3 的 `module_plan` 拒绝仍原样存在。

## 独立复跑与聚焦

- `<local>/Python314\python.exe -B -X utf8 evidence/717k_draw/k6_replay.py`：T0/T1 交付预览和 T3 拒绝均重放，日志 `k6-main-replay.log`。
- `focused-b28af08e51`（717K + 8 个预览相关文件）：**126 passed in 30.90s**，L1 focused passed，日志 `k6-main-focused.log`。

HOST_OUT 实际为 `(355,715)→(365,715)`，name-row 为 `(360,715)-(398.9227,725)`，文字与短桩同源，不再显示远处静态预约盒。

## 主代理生产变异

备份在 `.tmp_717k_draw/backup/main-k6b/`，恢复只用 Copy-Item 并核 SHA。

| 变异 | 实测 | 恢复 |
|---|---|---|
| 绘制循环丢弃 delivery wire | `focused-3c998371b5`：**6 failed, 120 passed** | `retry-failed-84cdaac3a3`：**6 passed**；SHA 恢复 `036BDF73…1081D23C` |
| `_label_carrier_row` 忽略 delivery wire | `focused-a9fa1fb752`：**4 failed, 119 passed, 3 errors**，含校验绕过 | `retry-failed-7ec11c88ee`：**7 passed**；SHA 恢复 |

原始失败和恢复日志均保留，变异轮次不写成正式通过。

## 独立视觉

第一位盲读者对整页降采样只能给“无法判”。主代理随后从既有 SVG 渲染 J1.2 局部矢量细节，未改候选；同一读者复核后签 **T0 PASS、T1 PASS**：蓝点→绿色短横线→蓝色虚线框左下/下边线及 `HOST_OUT` 文字连续可追。灰色脚号 2 与首字母局部拥挤，但不挡线和名字辨认。

证据：`k6-blind-visual.md` 与 `renders/k6/details/`。此通过只限 HOST_OUT 单项，不是整页或原生通过。

## 下一步与人员

下一批只处理 **T3 native-off-carrier**：`module_plan` 对 OUT 在 `(305,630)` 和 `(420,630)` 的名字离各自 wire run 的具名拒绝。K5 的 GND 混向、R2/C1 地端、T0/T1 S-22、T2 小蓝标及原生/全量另行分批，不把本批进展外推。

实现由 1 个子代理完成，主代理负责备份 diff、重放、两类生产变异和局部细节渲染，独立视觉由另一上下文完成。主代理本批约 30 个模型步骤，未接近 60 步停止线。无后台进程遗留。
