# 621E2 — auto 回退模式与差分验收（任务书）

- 状态：**合同已冻结，实现中**。
- 归属：审查线；`core/reviewmath.py` 的模式面改动按 shared 集成锁单独复审（本批不含其他
  shared 语义变化）。
- 上游：`tasks/621_review_rust_migration.md` §4「621E 就绪评估」阻断②（auto 未开放）。
- 冻结：off/require 语义、Finding、报告、退出码、`rules_errored` 语义、既有 monkeypatch
  面全部不变；**默认仍 off**；auto 永不写报告、永不污染 stdout/stderr（诊断仅在显式调试
  开关下）。

## 1. 语义（一句话钉死）

`auto` = **先试 Rust，Rust 具名失败就整块回退 Python**——粒度是「一次 check / 一次 build」，
原子切换，不许半 Rust 半 Python 的结果拼在一起。回退不是规则坏掉：
`rules_errored` 保持空，报告与退出码与 off 逐字节一致。

- off：纯 Python（现状，默认）。
- require：纯 Rust，失败具名抛（现状）。
- auto：`try: Rust; except ReviewMathBackendError: Python`。回退原因只在
  `BOARDWISE_RUST_DEBUG=1` 时写一行 stderr（带 slice 名与原始错误），否则完全静默。
  非 `ReviewMathBackendError` 的异常（编程错误）**不回退**，原样抛——回退只吞环境类失败。

## 2. 共享助手（合同，两个实现子代理共同依赖）

`core/reviewmath.py` 新增：

```python
def rust_or_python(mode, rust_fn, python_fn, *, slice_name, environ=None):
    """off → python_fn(); require → rust_fn(); auto → rust_fn() 或具名失败后 python_fn()。"""
```

- `MODES` 增 `"auto"`；`backend_mode` 接受 auto；其他值仍具名拒。
- 诊断助手 `_diagnose_fallback(slice_name, error, environ)`：仅当 environ 的
  `BOARDWISE_RUST_DEBUG` 为真值时写一行 stderr。
- 既有 `run_document`/`resolve_binary`/握手/上限一字节不动；`ReviewMathBackendError`
  仍是唯一被吞的异常类型。

## 3. 逐切片接法（每个切片都要有原子的 Python 退路）

| 切片 | Rust 调用点 | Python 退路 | 文件 |
|---|---|---|---|
| TrackAmpacity 宽度批（621B） | `rules/reviewmath.rust_required_widths` | 既有逐层 Python 调用 | `rules/pcb/ipc.py` |
| VoltageSpacing 整规则（621D7） | `core/rulejson.voltage_spacing` | `_judged_in_python` 全路径 | `rules/pcb/ipc.py`、`core/rulejson.py` |
| pour_connectivity 几何（621D1） | `core/measuremath.touching_pairs` | 既有 Python 双重循环 | `rules/pcb/`（pour_connectivity 所在）、`core/measuremath.py` |
| 模型合批（621D2–D6） | `core/boardjson` 等 | 完整 Python build（**全新构建，不读 deferred 半成品**） | `core/boardjson.py` 等、epro2_model/epru |

- 每个调用点统一 `mode = backend_mode()` 后走 `rust_or_python`；调用点的进程计数断言
  （off 零进程、require 一进程）语义不变，auto 成功路径按 require 计。
- **D6 deferred 特别注意**：auto 回退必须是干净的完整 Python build——require/auto 的
  deferred 上下文失败后，off 的 `DeferredDeclarationsError` 语义不适用于 auto 回退路径，
  auto 回退不读半成品、也不报 deferred 错，而是从零构建（这是 auto 与 off 唯一的行为差，
  必须在测试里钉住）。

## 4. 差分验收（本批的硬门槛）

每个切片四组对拍（stub 驱动，不依赖真二进制）：

1. **auto 成功 == require**：同一输入，auto 与 require 的结果逐字节一致（Finding/模型/
   报告），进程数相同。
2. **auto 失败 == off**：强制 Rust 失败（`BOARDWISE_RUST_BIN` 指向不存在路径、异版假
   二进制、崩溃假二进制三种），auto 结果与 off 逐字节一致；`rules_errored == []`；
   报告/退出码一致；无调试开关时 stdout/stderr 零新增字节。
3. **require 同失败仍具名抛**（现状冻结）。
4. **诊断**：`BOARDWISE_RUST_DEBUG=1` 时 stderr 恰好一行，含 slice 名。

端到端（主代理）：ROBOT 真二进制 auto == require == off 三方逐字节一致；
`BOARDWISE_RUST_BIN=/nonexistent` 时 auto == off 且零污染。

## 5. 测试与验收

- 新测试文件 `tests/test_621e2_auto_mode.py`：模式面（auto 接受/其他值仍拒）、助手
  语义（回退只吞 ReviewMathBackendError、诊断开关、slice 名）、四组对拍按切片
  （合成形状 + ROBOT payload）、deferred 回退干净性。
- 既有 621 全系列、126c/516、owner/doc/hygiene 不许红；既有 monkeypatch 面
  （`_run_process`/`resolve_binary`/计数断言）语义冻结。
- Rust 不动（无 Rust 侧改动）；cargo fmt/clippy/test 复绿确认即可。
- 主代理：ROBOT 三方对拍 + 两项变异（auto 误吞非 BackendError 异常、诊断泄到
  stdout/无开关也输出）先红后 cp+SHA-256 恢复；文档同步（本文件 §6、母计划阻断②、
  TASKMAP、review-line、PROGRESS、rust-platform、reviewmath 模块 docstring 的
  auto 段）。

## 6. 验收记录（2026-11-26）

- **语义落地**：`MODES=("off","auto","require")`；`rust_or_python` 只吞
  `ReviewMathBackendError`，其他异常原样抛；诊断仅 `BOARDWISE_RUST_DEBUG=1` 一行 stderr；
  回退 `rules_errored==[]`。规则侧三切片（TrackAmpacity/VoltageSpacing/pour_connectivity）
  与模型侧（D2–D6 build/library）全部接通；D6 deferred 的 auto 回退 = 丢弃半成品 +
  `restore_stats()` + 从零完整 Python build，off 仍抛 `DeferredDeclarationsError`（冻结）。
- **测试**：规则侧新文件 35 例、模型侧新文件 22 例（全 stub 驱动）；主代理聚焦
  **200 passed**（两 auto 文件 + 621b/d6/d7/owner）与 **57 passed**（两 auto 文件）。
  两子代理邻域 328 + 347 绿。
- **CLI 级三方对拍**（主代理，ROBOT `review --view pcb`）：off == auto（真二进制）==
  autofb（`BOARDWISE_RUST_BIN` 指向不存在路径）报告逐字节一致；同失败下 require
  **exit 2 具名拒绝**（"no binary is there: looked at E:\nonexistent\…"）。stdout 差异
  已逐字节溯源为报告文件名长度（off 4137/auto 4138/autofb 4140），stderr 全零，
  无真实污染。
- **主代理变异**（先红后 cp+SHA-256 恢复并复绿）：① `_diagnose_fallback` 调试闸失效 →
  红 10（三切片零污染组）；② 删 `backend_mode` 的 auto 分支（降级 require）→ 红 35。
  另记录一次**无效变异**：改 `if value=="require"` 分支但 165 行 auto 早退使其落死分支，
  未红——已用真变异替代，不计入两项。恢复 SHA `8dceed81…c81a` 一致。
- **探针教训（如实记录）**：ROBOT `review`（schematic 默认视图）不触发任何 Rust 切片，
  off/require/auto 报告平凡相同；有效对拍必须 `--view pcb`（D6 模型合批在 PCB 视图
  才起进程）。已以此更正验收口径。
- **过程披露**：`test_621b` 两处「auto 必拒」旧钉按语义重锚（auto 接受、其他值仍拒）；
  模型侧回退路径耗时为 off 两倍（仅失败路径，行为一致）。
- **未覆盖（具名）**：auto 成为默认的裁定不启动；非 Windows 实测；daemon 常驻进程
  首次握手耗时画像。默认仍 `off`，无 git 写/发布。

## 7. 兼容矩阵与未覆盖

| 维度 | 本批口径 |
|---|---|
| V3/V4、格式、在线/离线、单/多板、CBB | 不改判定/解析行为，沿既有覆盖；auto 只是后端选择器 |
| 分发 | auto 在 exe/pip/源码三形态语义一致；exe/pip 实测沿 621E1 形态不重复 |

未覆盖（具名）：auto 成为默认的裁定（属 621E 默认切换议题，本批不启动）；非 Windows
实测；auto 下 daemon 常驻进程的首次握手耗时画像。
