# 717K-K4 主代理独立验收

## 裁决

K4 通过，K5 待做。主代理逐段审查了 K4 测试与 `k4_replay.py`，确认组件来自生产 `derive_netlist.segment_conductors`，label anchor 由生产 `_on_polyline` 绑回组件；预约只归属于接受 `_Built.plan` 的构建。没有以 3 个 label 对象数代替可见去向，也没有把 hidden 的网表作用当可见性。

生产最终未改，SHA-256 恢复并保持 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`；K1/K2/K3 replay/review 与 inputs 未改。

## 独立重放与聚焦

- `.venv/Scripts/python.exe -B -X utf8 evidence/717k_draw/k4_replay.py`：T0/T3 正向与 M3/M4 反控均重放，日志 `k4-main-replay.log`。
- `.venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_717k_rc_mechanism_experiment.py`：`focused-eab2e71747`，**28 passed in 19.67s**，L1 focused passed；日志 `k4-main-focused.log`。

T0 的 OUT 为 1 个连续组件、0 标签。T3 每候选为 3 个单脚组件，每组件恰好 1 个 `native` 同名可见标签、0 hidden。9/9 标签都有同构建同 net/partId、`far==anchor` 且 `cellCount>0` 的预约；9/9 试框与最终 bbox 不同，未冒充逐点一致。

## 测试版本元数据修正

实现返回时仅有 **1 failed, 27 passed**：K3 的 `baseline.testSha256` 把测试文件版本也纳入全量相等，追加 K4 后必然 stale。主代理仅将 K3/K4 的 review 比较排除该项测试版本元数据，生产、输入、几何、行为与其余 hash 仍逐字比较；没有重写 K3 历史证据，也没有放宽任何布局/连通断言。修正后完整聚焦为 28 passed。

## 主代理生产变异

修改前备份到 `.tmp_717k_draw/backup/main-k4/`，恢复只用 Copy-Item 并核 SHA。

| 变异 | 实测红项 | 恢复复测 |
|---|---|---|
| `_native_label_visibility` 强制 `separate_runs=False` | `focused-b41e70c2cd`：**7 failed, 21 passed**，正向可见组件与 review 防 stale 变红 | `retry-failed-c8c37282b3`：**7 passed**；SHA 恢复 |
| `_reserve_local_label_box` 返回空集 | `focused-8328cbeb26`：**7 failed, 21 passed**，`far==anchor + cellCount>0` 断言及 review 防 stale 变红 | `retry-failed-a519e1f219`：**7 passed**；SHA 恢复 |

进程内反控另证明：M3 每候选 `1 native + 2 native-hidden`、组件分布 `[1,0,0]`；M4 每候选仍有 3 个 native，但预约格全 0，因此先红的是预约断言而非无关编译失败。落盘变异日志均保留，不写成正式通过。

## 边界与人员

结论只到离线 LayoutPlan/text_mode；最终原生导体、宿主墨迹、渲染与视觉未验。K5 局部回退/P44/独立视觉、原生写回、真机/bridge/daemon 和全量/L3 未做。

实现由 1 个子代理完成；主代理负责 diff 审查、独立重放、两类落盘生产变异、测试版本比较修正和文档同步。主代理本批约 25 个模型步骤，未接近 60 步停止线。无后台进程遗留。
