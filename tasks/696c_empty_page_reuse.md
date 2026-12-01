# 696C / Board1 空页实际复用

> 状态：主代理验收通过，待提交。仅真机与证据，无生产代码改动。

## 输入与目标

Board1 / Schematic3 / P1（pageUuid `ae45e482ff90bcee`），使用 power-entry 小电路，
pageBox 1170×825。首次 C1/C2/D1 位号冲突被 guard 拒绝且 **0 写入**；临时输入改为
C901/C902/D901/CN901 并 `--keep-names`，不改 blocklib 或旧工程。

## 三关

1. 编译：2 个合法候选，`ok=True`；plan `ok=True`。
2. 连通：apply 14 次写调用，live netlist + canvas 全过，4 件/4 线/2 旗标；文档列表仍是
   同一 pageUUID，schematicPages=5、count=9，未新增页。
3. 视觉：原生 render 目检，无压字/穿件；`draw lint` **0 ERROR / 0 WARN**，仅 2% 占地 INFO。

## 异常与清理

两个 ghost netlabel 在 render 可见但 geometry/删除索引不可见。最终用 scratch 页允许的
`sys.set_document_source` 精确移除这两条 `_NETLABEL_`，按记录 ID + 忽略 ticket/DOCHEAD/
末尾分隔符做全量差分，证明其他记录不变。第一次过严比较导致回滚，随后以真实差异修正判据，
未盲重试。最终 TEST_SIG 消失。

保存 hostAnswer=true，但 `savedVerified=false/stateReadback=unavailable`，故只记
**saved_unverified**，不宣称关闭重开已验证。证据：`.tmp_696c/`、
`evidence/696c/ACCEPTANCE.md`。
