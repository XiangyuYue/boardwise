# 696B / U-14①：`test V4` 受控写与 ATTR NET 真机验证

> 状态：**停止 / 未验收**（首个 wire 回读暴露反向点列新缺陷，转 696B1）；本批不再叠加写入。
> 只允许下述 `test V4` 与新探针页；不 push、不发布。

## ① 前因后果

696/`fef6f84` 已完成 connector ATTR 派生及离线验收（936 connector、207 Python/合同、两项主代理变异）。
U-14 仍缺 572B 的真实写路径：`place_wire/text/power/netlabel` 的回读与 `doc.save` 严格布尔；
同时 696 的派生只有 fake-host 证据，必须在 EDA 4.1.100 的真实 `Key=='NET'` 属性上验证。
本批只做这些探针，不将简单探针页称为原理图候选，不做空页实际复用（另批 696C）。

## ② 当前树状态与 R1 身份

- 696 已提交 `fef6f84`；本批不预设生产代码改动。其他线工作树修改一律不碰。
- `bridge status`：daemon 0.6.3、两个窗口 `test V4` 与 `test`；只允许 `test V4`，另一窗不读写。
- 目标窗口：`inst-035954719-xddee8fu`，在线 connector 0.6.3，bootstrap `2026-11-30T03:59:54.720Z`。
- `doc.list` / `sys.identity` 双读一致：
  - focused project `/test V4`；
  - uuid `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`；
  - Schematic2 `e5fda5bc45dc38c8`；
  - 当前页 P5 `bc77abc845c4023d`，项目现有 P1/P4/P5 与 PCB2。
- 所有既有页和 PCB 都是禁写目标。唯一图元写目标为本批新建的 `U14B_PROBE` 页；
  create 返回 pageUuid 后必须写入本任务书附录并再次做 R1，才可继续。

## ③ 文件域、操作域与禁触清单

允许新建/修改的仓库文件仅：本任务书、`.tmp_696b/`、`evidence/696b/`。若真机暴露新缺陷，
停止并另开修复批，不在本批改 connector/Python/docs。

允许的宿主操作，顺序不可颠倒：

1. 对 `test V4` 调 `sch.doc.save` 保存当前状态；只有 `saved===true` 才允许 reload，否则停止。
2. `.venv/Scripts/python.exe -m boardwise.cli bridge update-connector --instance inst-035954719-xddee8fu --yes`，
   只热更此窗口。重新解析实例并复查项目/页/版本/bootstrap；若激活旧包或身份不明，停止。
3. `sch.doc.new --yes`，`name=U14B_PROBE`，只建一页。记录 pageUuid，重新 `doc.list`+`sys.identity`。
4. 在新页各写一次：
   - `sch.place_wire`: `pageUuid=<新页>`, `points=[[100,100],[200,100]]`, `net=U14B_NET`；
   - `sch.place_text`: `pageUuid=<新页>`, `content=U14B_TEXT`, `x=100`, `y=80`；
   - `sch.place_power`: `pageUuid=<新页>`, `kind=Ground`, `net=GND`, `x=100`, `y=120`；
   - `sch.place_netlabel`: `pageUuid=<新页>`, `x=200`, `y=100`, `net=U14B_NET`, `timeoutMs=8000`。
5. `sch.geometry`、`sch.list_attributes`、`sch.readback` 只读回验，再 `sch.doc.save`。
6. 仅在全部回读取证后，按实际返回 id 删除本批创建的 wire/text/power；ATTR 不可按 id 删除时不得
   盲调。若 wire 删除能带走其 NET ATTR，可用回读证明；不能证明就保留探针页并披露。不得删除页面。

禁止：写 P1/P4/P5/PCB2 或 `test` 窗；真实工程；全窗 `--all` 热更；重复 create/place/save 撞运气；
`doc.delete_page`；清空属性/网表；任意 JS；新页面以外的 create；全量 pytest；git 写（最终由主代理
仅提交本批任务书）；rm/unlink；移动/清理他人文件；发布或 push。

## ④ 交付物与验收

证据落 `evidence/696b/`：status/identity/doc.list 前后、更新回执、每次写原始答复、geometry、
attributes、readback、save、清理回读和审计摘录。每步同时留 `.tmp_696b/` 原始 CLI 输出。

必须逐项达到：

- 热更前 `saved:true`；热更后运行 connector 报告 0.6.4，bootstrap 为本次，R1 重新一致。
- 新页恰为 `U14B_PROBE` 且 focused；既有页不写。
- 空白新页 `sch.geometry` 十段可读，尤其 `netlabels.available=true` 且空表，证明 696 的真实空读数。
- wire `landed:true` 且 maxDelta≤0.01；text `landed:true`；power `landed:true` 且 readback verified。
- netlabel 不得把 null/false 当成功；只有回读确认才继续。真实 ATTR 表须有本批 `Key=='NET'` 行，
  geometry 派生出同一 primitiveId；网名到底在 `Net` 还是 `Value` 只记录实读，不预先写死。
- `doc.save` 的 `saved===true`；`savedVerified` 与 `stateReadback` 原文记录，不混同落盘/关闭重开。
- 清理只点名本批 id；清理后再读，无法删除的 ATTR 或页面保留必须如实列出，不扩大删除面。
- 本批无编译候选、无完整电路，编译/逐脚/视觉三关记“不适用”；不得称为自动绘制通过。

停止条件：身份不符、保存非 true、热更版本不符、create/page focus 不符、任一写回读 false/null、
ATTR NET 不派生、同一硬拒两轮无新证据。停止即保留现场与证据，不盲重试、不转手工替代。

## ⑤ 纪律与红线

执行 R1/R2/R3；所有写都带新 pageUuid（`sch.doc.save` 无该参数为例外），先预览任务书再操作。
daemon 动作旧但本批所用 action 已存在；若 `UNKNOWN_ACTION`，停止，不自行重启或改动作表。
只使用 boardwise CLI 写，DSH bridge 工具仅只读。长命令带 timeout，单进程，不并行真机。
不删页面、不碰其他窗口、不动 git 历史、不直删文件。保存回执不等于关闭重开持久化。

## ⑥ 预算与交卷格式

主代理亲自执行窄真机操作，最多 40 步或 30 分钟；不派实现子代理、不并行其他线真机。
交回≤2000字：逐步命令→真实关键字段、NET 正例、保存/清理读数、证据路径、未做项。
全部满足后更新本任务书状态并只提交它；真机未闭环只能写“停止/未验收”，不得写“完成”。

## 附录 A：create 后的实际 R1（2026-12-01）

- 热更后实例：`inst-002912541-2445h8um`；运行 connector 0.6.4，bootstrap `2026-12-01T00:29:12.541Z`。
- 人工保存后的唯一保存重试：`saved:true`、`hostAnswer:true`、`stateReadback:"unavailable"`、
  `savedVerified:false`；不称关闭重开持久化。
- `sch.doc.new` 返回 pageUuid **`19104c12cfda71d8`**、focused=true。宿主在既有 Schematic2 中自动命名
  为 **P6**；`U14B_PROBE` 只是本批探针别名，不冒充宿主页名，也不调 `doc.rename`。
- create 后 `doc.list` + `sys.identity`：focused project 仍为 `/test V4` / `1ea6af15…`，active document
  为 P6 / `19104c12cfda71d8`，consistent=true；P1/P4/P5 均非活动页，PCB2 未碰。
- 空白 P6 的真实 `sch.geometry`：十段和 bboxes 全 available=true，`netlabels=[]` 且
  `meta.available.netlabels=true`；这是 696 派生的真机空读数正例。

## 附录 B：停止记录（未验收）

- 首次保存 TIMEOUT 后没有热更；岳手动保存后的唯一重试为 `saved:true`，但 stateReadback 不可用。
- 唯一一次 wire 写入返回 `CONNECTOR_ERROR`：uuid `676d9caa87820d31`，请求
  `[[100,100],[200,100]]`，读回 `[200,100,100,100]`，maxDelta=100。真实 geometry 同时证明
  `Net=U14B_NET`，所以这是同一无向线段的整点列反向，不是位置偏移。
- 按停止条件未继续其他三种写、未重发 wire、未做第二次保存、未清理；P6 与该 wire 留作失败现场。
- 后续 696B1 修无向折线比较；另批用新页重验，不在 P6 叠加写入。详见 `evidence/696b/STOP.md`。
