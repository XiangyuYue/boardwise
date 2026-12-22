# 717K-K1 主代理独立验收

## 裁决

K1 通过，K2 待做。主代理逐段审查了 `tests/test_717k_rc_mechanism_experiment.py`、`evidence/717k_draw/k1_replay.py`、输入 manifest 与实现报告，确认负控调用同一脚账/碰撞账户，碰撞对象覆盖非零，没有只用 `compile.ok` 或候选数放行。

本批没有生产改动。`src/boardwise/engines/drawcompiler.py` SHA-256 保持 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`；既有 planning 探针与结果 SHA 也未变。

## 独立重放与聚焦

1. `.venv/Scripts/python.exe -B -X utf8 evidence/717k_draw/k1_replay.py`：五臂全部产出候选；每候选 saved/independent hard/grammar 为空、11/11 脚一致、collisionPairs 为空。日志 `k1-main-replay.log`。
2. `.venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_717k_rc_mechanism_experiment.py`：`focused-6fbf6fad7b`，**9 passed in 7.17s**，L1 focused passed。日志 `k1-main-focused.log`。

五臂候选数为 T0/T1 各 2、T2a/T2b/T3 各 3；这些数量只是本次读数，不是测试钉。每个候选均有独立 `readability.check(..., grammar_checker=check_grammar)` 与逐脚审计。

## 主代理变异

修改前把证据尺和测试备份到 `.tmp_717k_draw/backup/main-k1/`。两项变异都直接破坏证据尺，而不是修改期望来凑红。

| 变异 | 预期与实测 | 恢复 |
|---|---|---|
| M1：`audit_netlist` 的 `group_ok` 恒真 | `focused-e8023b1f35`：**1 failed, 8 passed**；删 OUT 载体后 `ok=True` 被测试拒绝 | Copy-Item 恢复，SHA `7D626993…2EA0DC`；`retry-failed-7f55d2f560`：**1 passed** |
| M2：`collision_ledger` 跳过全部 overlap | `focused-924df9c4f5`：**1 failed, 8 passed**；人工重叠未再被捕获 | Copy-Item 恢复，SHA 同上；`retry-failed-2504ab38fa`：**1 passed** |

原始失败保留在 `k1-m1-group-mutation.log` / `k1-m2-collision-mutation.log`，恢复读数在 `k1-m1-restored.log` / `k1-m2-restored.log`。变异轮次不得写成正式通过；正式主聚焦是上面的 9 passed。

## 机器证据边界

- 五臂全部候选 saved/independent hard/grammar 为空，11 个声明脚逐脚分区一致。
- 三类网表负控与人工重叠负控均会拒绝；碰撞 coverage 每类非零，T0/T1 每候选 35 对象/595 对，T2a/T2b/T3 每候选 38 对象/703 对，collisionPairs 为空。
- profile 是合成/既有离线几何，无校准文字锚、native symbol art 或宿主墨迹身份；pin-channel 只是 `PIN_TEXT_WALL` 方形脚点足迹，不是实测 inward lead。
- T0/T1 的 OUT 无可见网名但分区正确，K1 不作 K4 可见性主张。

## 未做

K2 预约轨迹/审计、K3 字宽与生产变异、K4 正式可见性变异、K5 局部回退/P44/渲染/独立视觉均未做。未做原生编辑器写回、保存回读、真机、bridge/daemon、全量/L3、git 写或对外交付。

## 文件与人员

实现由 1 个子代理完成；主代理负责 diff 审查、独立重放、两类变异和恢复复测。主代理本批约 20 个模型步骤，未接近 60 步停止线。无后台进程遗留。
