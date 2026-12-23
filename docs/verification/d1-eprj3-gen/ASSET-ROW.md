# 资产行草稿（供 Integrator 粘贴到 docs/draw-agent-assets.md 表格）

下表只有一行，链接按 **docs/draw-agent-assets.md 所在目录 docs/** 解析；所列模块/函数/测试名均已存在于本分支。Integrator 粘贴后由 tests/test_doc_claims.py 的链接与符号锚检查复核（本批未改 docs/draw-agent-assets.md 与 tests/test_doc_claims.py）。

| 资产 | 已有实现与证据 | 能做什么 | 边界与当前缺口 |
|---|---|---|---|
| **`.eprj3` 离线页后处理与 Gate 1 自审（`eprj3gen`）** | [`eprj3gen.py`](../src/boardwise/engines/eprj3gen.py)、[`test_eprj3gen.py`](../tests/test_eprj3gen.py)、[API](verification/d1-eprj3-gen/API.md)、[验收报告](verification/d1-eprj3-gen/REPORT.md)、[`contracts/module-owners.json`](../contracts/module-owners.json) | 纯函数离线后处理与 Gate 1 自审：`sync_flag_name_attr` 将旗 `Name` ATTR 写成 5 网格显式绝对坐标（GND `(fx, fy-25)` `CENTER_MIDDLE`、Power `(fx, fy+15)` `CENTER_BOTTOM`，非零旋转/镜像/未知类具名跳过）；`audit_grid5` 只报 `off-grid-5`，`snap_to_grid5` 才落改动且不改 `parentId`；`ensure_flag_library_blocks` 按调用方真实库文档补 `SYMBOL`/`DEVICE` 前缀块并报 `missing-library-block`/`library-block-conflict`；`plan_label_placement` 用 `conservative_text_box`（`textmetrics.render_width`）在有限 5 网格候选阶梯做贴线端标签避障，全阻报 `label-unplaceable`；`audit_esch2_page` 输出 `boardwise.eprj3Gate1Audit/1`（图幅/标题栏禁地、5 网格、旗名、文字框碰撞、逐脚并查集与期望网表） | 仅离线页级后处理与 Gate 1；不是布局器、不替代 `draw compile`，不替代官方 `format validate`（`REF_UNVERIFIABLE` info 边界见 API）、不替代 Gate 2 宿主 Protel2 逐脚回读或 Gate 3 原生 PNG 视觉；`cli.py`/`commands/draw.py` 未接 CLI，后续走集成锁；无工程容器入库 |
