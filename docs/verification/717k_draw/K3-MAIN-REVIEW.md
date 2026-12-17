# 717K-K3 主代理独立验收

## 裁决

K3 通过，K4 待做。主代理逐段审查了 K3 测试与 `k3_replay.py`，确认两个臂的每个 fresh 候选、每个 OUT LayoutLabel 都逐一与当前 `text_width` 和 `font_text_box` 对账；另直接测 `_local_label_trial_box`，不是只检查一个宽度常量或静态 review。

生产最终未改，SHA-256 恢复并保持 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`；K1/K2 replay/review 与 inputs manifest 的当前 SHA 与 K2 基线一致。

## 独立重放与聚焦

- `.venv/Scripts/python.exe -B -X utf8 evidence/717k_draw/k3_replay.py`：T2a/T2b 各 3 候选，18 个 OUT 标签全部记录；日志 `k3-main-replay.log`。
- `.venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_717k_rc_mechanism_experiment.py`：`focused-bcf3742d11`，**21 passed in 13.84s**，L1 focused passed；日志 `k3-main-focused.log`。

18 个标签盒宽全部为 T2a=21、T2b=48，且与 `font_text_box` 同尺。独立 Arial `textmetrics.render_width` 分别为 9.52159162303665 与 47.17905759162304，余量分别为 11.47840837696335 与 0.8209424083769576，均被保守覆盖。

每个候选 saved/independent hard/grammar 为空，11 脚审计通过，K1 collisionLedger 的 collisionPairs 为空。标签数量仅用于测宽覆盖，不作 K4 可见去向裁决。

## 主代理生产变异

修改前备份到 `.tmp_717k_draw/backup/main-k3/`，恢复只用 Copy-Item 并核 SHA。

| 变异 | 实测红项 | 恢复复测 |
|---|---|---|
| `text_width` 按字符数计宽 | `focused-ad758253ac`：**6 failed, 15 passed**；读到 6 vs 21，盒与 review 均不再匹配 | `retry-failed-dec6083202`：**6 passed**；SHA 恢复 |
| `font_text_box` 固定 10 宽 | `focused-1f383112f6`：**7 failed, 14 passed**；盒断言及实际碰撞相关检查变红 | `retry-failed-e9d3f5f57b`：**7 passed**；SHA 恢复 |

原始失败与恢复日志均保留。子代理此前的内存替换探针只作辅助，以上落盘生产变异才是主验收依据；变异轮次不写成正式通过。

## 边界与未做

本批只证明**编译器 LayoutPlan 层的 glyph-aware 文字包络**，并证明它保守覆盖独立 Arial advance 参照。`textmetrics.render_width` 不是中文宿主真实墨迹位图测量，不能外推为视觉通过。

K4 分载体可见性、K5 局部回退/P44/独立视觉均未做；中文宿主墨迹、原生渲染/写回、真机/bridge/daemon 和全量/L3 未做。

文档钉初次为 **1 failed, 114 passed**：K1 旧索引断言要求所有文档永远包含 K2，进入 K3 后失效。仅将 K1–K3 的文档存在性检查统一为不随阶段过期的 `717K`，数据与变异断言未改；`retry-failed-9a74db8371` 为 **1 passed**，随后 `focused-a3a441d390` 全文件 **115 passed**。原始红项保存为 `k3-doc-claims-first-red.json` 与 `k3-doc-claims-first-red-nodes.json`，复测日志为 `k3-doc-claims-retry.log`，最终全文件日志为 `k3-doc-claims.log`。

实现由 1 个子代理完成；主代理负责 diff 审查、独立重放、两类落盘生产变异、恢复复测和文档同步。主代理本批约 25 个模型步骤，未接近 60 步停止线。无后台进程遗留。
