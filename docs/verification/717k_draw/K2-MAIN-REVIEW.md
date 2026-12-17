# 717K-K2 主代理独立验收

## 裁决

K2 通过，K3 待做。主代理逐段审查了 K2 测试与 `k2_replay.py`，确认接受候选按 `_Built.plan` 对象身份绑定，pre-group 与 `_lead_lane_reservations` 的 `local_first` 分开记录，交付 stub 只做 anchor/方向和格包含关系对账，没有虚构 LayoutSegment 或 native 导体。

生产最终未改。`src/boardwise/engines/drawcompiler.py` SHA-256 恢复并保持 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`；K1 replay/review 的 SHA 也未变。

## 独立重放与聚焦

- `.venv/Scripts/python.exe -B -X utf8 evidence/717k_draw/k2_replay.py`：T0/T1 与 local-first 隔离探针均完成，写 `k2-review.json`；日志 `k2-main-replay.log`。
- `.venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_717k_rc_mechanism_experiment.py`：`focused-81652fbfd6`，**15 passed in 12.71s**，L1 focused passed；日志 `k2-main-focused.log`。

T1 的实际先序预约来自 `_pre_group_label_lanes`，主 `_lead_lane_reservations` 因 `reserved_labels` 跳过 HOST_OUT；隔离 pre-group 后，29120–29124 的 `local_first` 独立生效。T0 在本夹具中也早于旗/宿主支路，因此顺序本身不是两臂差异。

普通 HOST_OUT 没有 local carrier plan 条目，也没有 LayoutSegment。最终对账仅为：label anchor/方向一致，delivery 首选 stub 格是预约格子集、owner 全 HOST_OUT、无外网 segment 进入；最终原生导体未验。

## 主代理生产变异

修改前备份到 `.tmp_717k_draw/backup/main-k2/`，恢复只用 Copy-Item 并核 SHA。

| 变异 | 实测红项 | 恢复复测 |
|---|---|---|
| `_stub_lane_reserved` 恒假 | `focused-b5df5826a8`：**5 failed, 10 passed**，包括 T1 开关、pre-group 和隔离断言 | `retry-failed-43708fb522`：**5 passed**；SHA 恢复 |
| 删除单脚 `local_first` | `focused-e27022e6f3`：**4 failed, 11 passed**，主 T1 与隔离的 observed local_first 均变空 | `retry-failed-c89561cc32`：**4 passed**；SHA 恢复 |

变异中的生产 SHA 防 stale 检查也随之变红，证明不会把旧 review 当新鲜结果。原始失败与恢复日志均保留；正式主聚焦为 15 passed，不把变异轮次写成通过。

## 几何 hash 勘误

主代理另写只读比较脚本，逐字段比较 T0/T1 两个候选：`parts`、`segments`、`labels`、`power_symbols`、`texts`、`junctions` 全部相同。每个候选只有 `source.presentationSha256`、provenance 和派生 geometry hash 三项差异。

因此正确结论是“**对象相同、hash 不同**”，不是“布局不同”，也不能用 hash 不同证明预约生效。见 `ERRATUM-K2.md` 与 `k2-geometry-compare.log`。

## 未做与人员

K3 字宽、K4 可见性、K5 局部回退/P44/独立视觉均未做；原生渲染、宿主 font ink、真机/bridge/编辑器写回和全量/L3 未做。

实现由 1 个子代理完成；主代理负责 diff 审查、独立重放、两类生产变异、几何逐字段复核和文档同步。主代理本批约 30 个模型步骤，未接近 60 步停止线。无后台进程遗留。
