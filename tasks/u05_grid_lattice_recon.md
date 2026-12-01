# U-05-recon：`grid=2.5` 拒因层只读侦察

> 状态：已完成。原输入找回并由主代理独立复算；确认 label 拒因为真，转 U-05-fix 修页级披露。

## ① 前因后果

原 U-05 称 `grid=2.5` 时 0 页/rejected=0，拒因却指向 module label 短跑而非 lattice。
`evidence/u05/REPORT.md` 已在 056 八场景×5.0/2.5 证明结果逐行相同，唯一 0 页场景两档都是
module `circuit-invalid`，所以原输入缺失时不能乱改归因。岳现要求完成全部待办，本批先尽力找回
原输入；找不到则用现有公开合同构造可证伪复现，再决定是归因问题还是 0 页披露问题。

## ② 当前树状态

- HEAD `3f307e0`；696 系列已提交到 696B4 停止点，真机暂停。
- 工作树有其他线未提交改动，均禁触。既有 `evidence/u05/REPORT.md` 只读，不覆盖。
- 允许的新写位置仅本任务书、`.tmp_u05_recon/`、`evidence/u05/recon.md` 及其新证据文件。

## ③ 文件域与禁触清单

只读侦察仓库/已有输出；新建证据仅限上述目录。不得修改 src/tests/connector/docs/tasks 其他文件、
fixtures、历史证据、TASKMAP/PROGRESS/handoff/draw-line；不得真机、daemon、git、删除、全量 pytest、
skip/xfail 或实现修复。合成输入必须放 `.tmp_u05_recon/`，不污染 fixtures。
不得用放大页框、放宽 GAP/reach/预算来制造“通过”。

## ④ 交付物与验收

按顺序完成：

1. 在已有 outputs/evidence/tasks/PROGRESS 与合理临时证据索引中检索原症状、确切命令、
   circuit/presentation/spec 路径和页框；若找到原输入，记录 hash 并直接复现。
2. 若找不到，基于当前公开 CircuitSpec/PresentationSpec 与既有测试场景构造最小输入，目标必须
   同时出现：grid=2.5、0 pages/rejected=0、lattice 残差非零而实际 refusal 指向 label；或明确证明
   该组合在当前代码不可达，并给出调用链/条件证据。不得把不同拒因冒充原症状。
3. 对关键输入逐 module 记录 `_lattice_residue`、module 自身 refusal、页面最终 rejection/ok/pages/
   rejected，grid 5.0 对照；给出原始 JSON/日志和可重跑单进程脚本。
4. 产出二选一结论：
   - **可复现**：指出决定拒因的具体生产行、三种最小修复及预测读数，供 U-05-fix 派单；
   - **不可复现/不可达**：说明搜索面、反证和是否只剩“0 页时披露 module 失败原因”的独立缺口。

没有真实复现或不可达证明，只能交停止，不得转实现。

## ⑤ 纪律与红线

只读优先，脚本单进程、前台 timeout；pytest 若需要必须独立 `.tmp_pt_u05_recon` 并使用已审读的
Windows shim，不跑全量。不得改源码做实验、不得用别线未提交改动当基线修复、不碰真实工程、
不直删。相同硬拒两轮无新证据即停。

## ⑥ 预算与交卷格式

一个只读子代理，最多 40 步或 30 分钟。交回≤2000字：原输入是否找到、命令→真实读数、
逐 module residue/refusal 表、结论、下一批最小动作、证据路径。详细数据落 `.tmp_u05_recon/` 与
`evidence/u05/`。主代理独立复算关键读数后才决定是否开 U-05-fix。
