# 700AN：跨岛零铜与 page-level mainPath 例外退役

## 前因与权威规则

700AM 的 RC 页把连续铜信号链拆成 `filter` / `divider` 两个页级 module，并用
`flow.mainPath=true` 生成跨模块长导线。编译、after-proof 与 lint 曾放行，但图被工程师判废。
这不是新规则：`docs/schematic-style-spec.md` S-15 与 `docs/multi-island-design.md` §7 已明确
跨岛零导线、只靠名字，且不采用 `pagecompiler.main_path_wire` 先例。本批修复实现与旧回归的冲突。

## 完成条件

- 页级 `flow.mainPath=true` 在几何编译前具名拒绝：需要直接铜连接的功能链必须合并为同一
  module；真正分岛则去掉 `mainPath`，由既有网络标签/旗标连接。
- `readability.check_page` 对该声明和任何实际跨模块导体分别硬拒，旧 LayoutPlan 不能绕过编译器。
- 普通 `flow` 阅读顺序、岛内 `mainPaths[]`、合法标签/旗标边界保持不变。
- 两份 `boardwise-draw` skill、`docs/draw.md`、架构与资产盘点同步；文档声明有机器钉。
- 至少两处独立变异先红，`cp` 备份 + SHA-256 恢复；主代理亲审 diff。
- RC 以单一 `rc-sample` 岛重新编译；真机 apply 前必须另有独立视觉验收，落图后三关分别报告。

## 文件域与回退

代码：`engines/pagecompiler.py`、`engines/readability.py`；回归：
`test_700an_cross_island_wires.py` 及明确钉住旧整线合同的邻域测试。文档：draw skill 两副本、
`docs/draw.md`、`docs/architecture.md`、`docs/draw-agent-assets.md`、`tests/test_doc_claims.py`。
开工前原样备份在 `.tmp_700an_cross_island/backup/`；回退只能按文件 `cp` 回并核 SHA-256，
不得用 git 恢复混合工作树。

## 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 不得外推 |
|---|---|---|
| 离线 page compile | mainPath 拒绝、普通 flow/岛内 mainPaths 对照 | 不声称所有历史页面都可重编 |
| 离线 after-proof | 声明与实际跨模块导体双拒；合法标签/旗标边界不误报 | 不把 soft metric 当许可 |
| 在线 V4 / TEST V4 | 仅在独立视觉接受新候选后新建页验证；旧废页不自行删除 | 不碰真实工程与 `test`；未验持久化就写 `saved_unverified` |
| V3、容器解析、多板、CBB | 未改、未覆盖 | 不宣称这些维度兼容完成 |
| CLI / DSH / connector | 无新命令、参数、工具或 JSON 传输面 | 不需要 DSH 工具跟版；无 connector bump/release |

Negative control：去掉页级 `mainPath` 的普通流仍编译；岛内 `mainPaths[]` 不被误拒；
跨模块同名标签/旗标且无导体仍可通过；删掉实际导体检查或编译前声明检查，对应测试必须红。

## 证据与状态

证据目录 `evidence/700an/`，临时日志与备份 `.tmp_700an_cross_island/`。状态：规则修复已在
工作树完成并由主代理变异复验，未提交；RC 两张新候选均被独立视觉判废，未落画布，后续布局
缺口转 `tasks/700ao_rc_internal_port_labels.md`。最终读数见 `evidence/700an/REPORT.md`。
