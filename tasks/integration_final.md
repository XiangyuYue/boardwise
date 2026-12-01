# 最终四线集成验收（2026-12-02）

> 状态：四线全绿，待提交。未 push、未发布；其他线未提交改动不纳入本批。

## 实测

| 线 | 最终结果 |
|---|---|
| pytest 全量 | **14991 passed, 23 skipped, 1 xfailed**（29:43） |
| connector | **957 passed**，typecheck 通过 |
| dsh-plugin | **245 passed, 1 skipped**，typecheck + build 通过 |
| Rust workspace | `cargo fmt --check`、`cargo clippy -D warnings`、`cargo test` 全绿 |

## 全量轮次与修复

1. 首轮 220 failed：621 系主要是 `_rust/boardwise-cli.exe` 0.6.4 与 Python 0.6.5 混版本；
   Rust release 重建并同步后，621 聚焦 **449 passed**。
2. 第二轮剩 615/193 两个环境项；其余 **14989 passed**。
3. 第三轮仅纠正测试环境（去掉 BOARDWISE_HOME 覆盖、Git usr/bin 入 PATH），
   **14991 passed** 结束。没有第三轮业务代码变更。

## 本批合同修正

- `board.doc.new` 显式加入三段动作家族、create 白名单、docs/bridge 与 CLI v1 合同。
- 547/548C3 的 strict xfail 在缺旗不拆簇修复后转正式通过。
- G3 地网聚簇的 PGND 既有降级病历同步到 119/551a。
- 595 的路径计数常量从 16 更正为 17（562E `pcb path` 已存在）。

## 未覆盖 / 不能宣称

- 反激功能子组语义布局仍是架构阻塞，P5 原图未视觉通过；见
  `tasks/628a02_semantic_redesign.md`。626A-03  likewise未落地。
- 696D 仅完成跨窗口身份验证，严格同窗口需用户保存后手动安排。
- 真机保存均为 saved_unverified（hostAnswer=true、savedVerified=false）。
- 其他线未提交文件保持原样；本提交只含本批测试与合同。
