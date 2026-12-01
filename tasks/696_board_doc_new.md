# 696B5 / board.doc.new 与独立 test board

> 状态：主代理验收通过，待提交。独立 Board1 已创建并清理；netlabel 假阳性另修复。

前因：`pcb.doc.new` 的 boardName 是“所属板子名称”，不存在即失败；真正的板实体 API 是
`dmt_Board.createBoard(schematicUuid?, pcbUuid?)`，connector 原先没有动作。不得用只读
sys.probe 写板，也不得以旧 Schematic2 或 copyBoard 替代。

文件域：`connector/src/actions.ts`、`connector/tests/doc-actions.test.mjs`、
`src/boardwise/bridge/protocol.py` 与本文件。动作必须 create→可选改名→getBoardInfo→打开关联
文档→当前 UUID 核对；undefined、改名不一致、焦点失败均拒绝。

验收：connector 全量 + typecheck，Python 合同聚焦，至少两项变异先红后恢复。真机只在动作
可用后创建 BOARDWISE_DRAW_TEST，并回读 board/schematic/page UUID 后才写；不碰旧智能门锁。
