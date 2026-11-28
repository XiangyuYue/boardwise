# 621C — VoltageSpacing 单规则 Rust 批量垂切

- 母计划：`tasks/621_review_rust_migration.md`；前置 621A/B 已验收。
- 状态：**实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 边界：只迁 `pcb-voltage-spacing` 的 required-spacing 判据。Python/shared 继续计算电压、
  `judged`、几何间距、same-potential/footprint/branch 逻辑和 Finding；**不是 PCB 几何 Rust 化**。
- 默认仍 `off`；只许 `off` / `require`，不开放 `auto`，不改 exe/pip 打包。

## 1. 基线与分发

- 公开 ROBOT + 既有 intent，Track 外的 VoltageSpacing 单规则：**1 条 INFO**，
  `checksRun=['pcb-voltage-spacing']`、`rulesErrored=[]`，Finding+section+voltages+conflicts
  canonical SHA-256 `3825637434044742e6e28a812e18f76b63ab1af8742b744f1d9d9695a339069d`。
  载荷 `.tmp_621c/off-robot.json`，探针 `.tmp_621c/baseline_robot.py`。
- 该板 priced 电压为 12 V / 3.3 V，加地 0 V。可能的 judged 去重后为
  `{0.0, 3.3, 8.7, 12.0}`，所以 require 必须是 **一个进程、四个查询**，不是每网对一个进程。
- 开工聚焦基线：**154 passed in 32.57s**（126C/516/621A/B/540c cross-language）。
- 沿用 621B 的源码 debug / `BOARDWISE_RUST_BIN` 发现；exe/pip 仍未携带 Rust。
  Rust `review-math` 已支持 spacing 和 null，本批**不需要改 Rust 生产代码或 golden**。

## 2. 电压批合同（不复制几何）

`VoltageSpacing.check` 在生成 `priced`（含地网）后，取 `priced.values()` 的唯一电压集合 V，
构造所有当前规则可能使用的 `judged`：

1. 每个 `abs(v)`，覆盖 same-nominal 的 `max(abs(a), abs(b))`；
2. 每个无序 `a,b ∈ V` 的 `abs(a-b)`，覆盖普通 differential。

这些值去重、排序，形成一批 `SpacingQuery`；`_one_pair` 仍按原公式算 `judged`，
在 require 时只查 map。浮点值都由同一个 Python `abs`/减法产生，键与调用点一致。
这是对实际查询的**小型超集**，不重跑 `_gap`、不复制 same-potential 或 Finding 逻辑。

- `off` 保持 `_one_pair` 里原 `required_spacing_mil(judged)` 调用及 monkeypatch 面；
- `require` 每次 `VoltageSpacing.check` 至多一个进程，空批零进程；
- 90 / 91 个唯一电压的查询数**上界**分别为 4095 / 4186；重复差值会继续去重，
  并非每个电压集合都达到上界。实际超过 4096 必须整批具名拒绝，不得改成逐网对进程绕上限；
- `BOARDWISE_RUST_REVIEW`、二进制发现、4 MiB/30 s、错误与 `rules_errored` 全部沿用 621B。

## 3. 适配器扩展

在既有 review-owned `rules/reviewmath.py` 中：

- 新增 `SPACING_OPERATION`、`SPACING_BATCH_NAME='pcb-voltage-spacing'` 和 `SpacingQuery`；
- `SpacingQuery` 校验非空 queryId、有限 number（bool 拒绝），payload 为
  `required_spacing_mil` + `differentialVolts`；
- WidthQuery/SpacingQuery 各自提供 operation；响应按**查询自己的 operation**校验；
- spacing 允许 `value=null` 且此时 `displayMil=null`；数值时仍须有限 JSON float 且
  `displayMil == format(value, '.1f')`。int/bool/字符串、null 配非 null display 均拒绝；
- 进程/上限/错误路径抽成两个操作共用的私有实现，`rust_required_widths` 的公开行为不变；
  新增 `rust_required_spacings`，不得复制一份不同的进程纪律；
- `request_document` 接受两种查询，root/row 封闭键、重复 id、少/多结果等原闸不变。

`ipc.py` 新增私有 `_spacing_batch(priced)` 和可选 `spacings` 传递；不改变其他公开函数。

## 4. 文件域

- `src/boardwise/rules/reviewmath.py`、`src/boardwise/rules/pcb/ipc.py`；
- 新建 `tests/test_621c_voltage_spacing_rust.py`；必要时只改 621B 测试的共用 fake
  （不得放宽其 width 断言）；
- 新建 `tasks/621c_voltage_spacing_rust.md` 的验收记录由主代理填写；
- 不改 Rust、owner 清单、其他生产模块、fixtures、golden、CLI/DSH/draw/daemon。

开始先 `cp` 备份到 `.tmp_621c/backups/`，日志和探针放 `.tmp_621c/`。
禁止 git 恢复混合工作树、全量 pytest、真机、auto、发布。

## 5. 验收矩阵

- `off`：126C/516 与 621B 不翻转；缺二进制可用；required_spacing 的调用点不变。
- `require`：真实 ROBOT 的 Finding+section+voltages+conflicts 与基线 canonical bytes 完全一致；
  一次进程、上述四个 judged 查询、rulesErrored=[]。
- 合成差分：24/5 V WARN 与 pass、same-nominal 311 V swing bound、双地/几何重合豁免、
  cross-layer drop、footprint pitch INFO 与外部 WARN、touching WARN、>1000 V UNKNOWN、
  缺失电压、unmeasurable drop、同层/跨层及同器件豁免；off/require Finding 全等。
- 适配器：spacing null/数值正例、错 operation、int/bool/string、null/display 不匹配、
  少/多结果、重复 id、超时/非零/坏 JSON/错 schema 都拒绝；width 的 621B 测试不放宽。
- 上限：用达到上界的输入验证 90=4095 可一批、91=4186 在进程前拒绝；空批零进程。
- 测试：新 621C + 621B/621A + 126C/516 + 540c/owner/layer/doc claims；Cargo fmt/clippy/test；
  跨语言实跑非 skip。日常不跑全量。
- 主代理至少两项变异：off 意外走 Rust、same-nominal/differential 查询漏项、
  spacing null 或 operation 校验删除、逐对进程；先红后 cp+SHA 恢复。
- 性能：公开 ROBOT off/require 各 3 次取 median，记录 1 进程 4 查询；不宣称加速。

## 6. 完成定义与未覆盖

完成只表示「VoltageSpacing 的间距判据可在源码 require 模式走 Rust，完整 Finding 不变」。
不表示几何迁移、默认 Rust、auto、exe/pip 打包、全量通过、V3 真机、多板/CBB/在线额外覆盖。
后续 621D 不在本批启动。

## 7. 验收记录（2026-11-25）

- **实现**：适配器按查询自身 operation 校验；spacing 数值须有限 JSON float + 一位 display，
  超范围允许 value/display 同 null。`_spacing_batch` 复用 priced 电压生成 abs∪差值超集，
  off 原调用不动，require 每 check 至多一批。Rust 生产代码与 golden 未改。
- **主代理 Python 终验**：621C/B/A、126C/516、125b/127b/#85、540c、owner/layer/doc/hygiene
  联合 `-n 6 --dist loadfile` → **696 passed in 24.49s**；新 621C **44 passed**，
  真实二进制实跑非 skip。日志 `.tmp_621c/final-python.log`。
- **Rust 终验**：fmt、Clippy 零告警，workspace **206 passed / 4 ignored / 0 failed**；
  本批没有 Rust 代码改动，门禁用于排除前序垂切回归。
- **完整 Finding**：ROBOT off/require 与基线逐字节一致，SHA-256 均为
  `3825637434044742e6e28a812e18f76b63ab1af8742b744f1d9d9695a339069d`；
  require 实际 **1 进程、4 查询** `[0.0, 3.3, 8.7, 12.0]`，rulesErrored=[]。
  11 个合成形状（WARN/pass/swing/双地/重合/short/cross-layer/pitch/>1000 V/缺电压）亦全等。
- **性能**：顺序测量受首轮缓存影响明显，改用 require/off 交替四对。去掉第一对后的
  median：off **2.70767 s**、require **2.66452 s**；直接四查询 Rust batch **0.02734 s**。
  只说明本机该小样本没有稳定回退证据，不宣称加速。证据 `.tmp_621c/perf-alternating.json`。
- **主代理独立变异**：off 也走 Rust 得 1 failed；漏掉 abs(v) swing 查询得 1 failed；
  删除 null/display 配对闸得 1 failed。均先红后 cp+SHA 恢复，恢复后才有上述全绿。
- **流程**：子代理漏做开工备份；主代理使用 621B 已留 hash/备份作前置基线，并在变异前
  重新备份现版。开发期间外部绘制线提交使 HEAD 变为 `961b3b7`，本批未撤销该提交。
  未跑全量、未做真机/发布/exe/pip 打包；默认仍 off，auto 未开放，621D 未开工。
