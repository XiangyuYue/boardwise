# 696B4：U-14 受控写最终真机闭环

> 状态：**停止 / 异常待裁、未验收**（P8 焦点漂移，随后 P6/P7 从列表消失；真机全面暂停）。

## ① 前因后果

696B2 已证明 wire 反向修复有效，也发现 createNetLabel 实际落成父 wire 的 Name ATTR（停止记录
`6736eec`）。696B3 已完成 before/after 身份差、geometry Name 投影、非数组/部分 wire dump
诚实性，主代理 952 connector、122 Python/合同、三项变异通过。本批用新 bundle 和新页完成四种写、
真实 Name 派生、保存和按 id 清理；不重用 P6/P7，不再修改生产代码。

## ② 当前树状态与 R1

- HEAD `9da72bb`，其他线未提交文件禁触。
- 当前实例 `inst-004838402-r42zmrr4`，运行 696B1 bundle（0.6.4），活动页为停止现场 P7
  `5c508b21f38d3c48`；项目 `/test V4` / `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`。
- P1/P4/P5/P6/P7/PCB2 和另一窗 `test` 全禁写。唯一图元写目标为本批 create 的新页，
  pageUuid 记录于附录并再次 R1。

## ③ 文件域、操作域与禁触

仓库文件仅本任务书、`.tmp_696b4/`、`evidence/696b4/`。新缺陷停止另批，不改生产/docs。

顺序：
1. `sch.doc.save` 保存 P7 现场；仅 saved:true 允许热更。
2. `bridge update-connector --instance inst-004838402-r42zmrr4 --yes`，只更新此窗；重证新实例、
   bytes/bootstrap、项目与焦点。
3. `sch.doc.new --yes`（别名 U14B4_PROBE）只建一页，记录真实页名/pageUuid 并 R1。
4. 新页各写一次：wire `[[100,100],[200,100]]/U14B4_NET`；text `U14B4_TEXT` @100,80；
   Ground/GND @100,120；netlabel `U14B4_NET` @200,100/timeoutMs=8000。全部带新 pageUuid。
5. geometry/list_attributes/readback 取证后保存。
6. 全部成功后按实际 id 逐件单发删除本批 wire/text/power；不批量、不删页、不盲删 ATTR。
   再读 Name ATTR 是否随 wire 清理并保存；清不掉保留披露。

禁止既有页/PCB/另一窗、`--all` 热更、重复 create/place/save、doc.delete_page、任意 JS、
全量 pytest、rm/unlink、git 写（最终主代理只提交任务书）、push/发布。

## ④ 交付物与验收

- 空白页 netlabels available=true；wire 反向仍 landed:true/maxDelta 0；text/power landed/verified=true。
- netlabel 的宿主若无返回对象，允许 action 信封仍为 CONNECTOR_ERROR，但只有
  `landedAnyway:true` 且 `matches>=1`、消息 do NOT retry 才算落地；false/null 都停止，绝不重试。
- geometry 必须同时保留 wire 自动 Name（约 150,100）与新增 Name（约 200,100）的不同 primitiveId；
  list_attributes 与 geometry 对得上，不能只有 NET 或只有一条。
- 保存均 saved:true；stateReadback/savedVerified 原文记录，不称关闭重开。
- 清理逐件结果及最终 geometry/ATTR 必须真实；残留不得写成已清。
- 无完整电路候选，编译/逐脚/视觉三关不适用；空页实际复用属 696C。

停止即保留现场，不盲重试。证据 `evidence/696b4/`，日志 `.tmp_696b4/`。

## ⑤ 纪律与红线

R1/R2/R3，boardwise CLI 写、bridge 工具只读；写带 pageUuid（save 例外）。真机串行、单进程、
带 timeout；不碰其他线工作树，不删页面，不覆盖失败证据。同一硬拒两轮无新证据即停。
探针通过不等于自动整页，保存不等于关闭重开。

## ⑥ 预算与交卷格式

主代理最多 40 步或 30 分钟，不派实现代理。交回≤2000字：命令→真实字段、Name 正例、保存/清理、
证据路径、未做项。全部满足才更新任务书完成并只提交它；否则停止/未验收。

## 附录 A：create 后焦点不符与一次性处置

- `sch.doc.new` 创建 P8 **`bc3e6acef20f47ac`** 并回 focused=true，但后续 doc.list/sys.identity/
  document.current 均仍指 P7，geometry 也为 P7 旧内容；此时未写任何图元。
- P8 在 doc.list 与 tab 清单中真实存在，目标并未缺失。基于这项新证据，允许只对
  **`{"pageUuid":"bc3e6acef20f47ac"}` 调一次 `doc.focus`**，不得再 create、不得 focus 其他页。
- focus 后必须重新 doc.list + sys.identity + geometry 全指 P8，且 P8 为空白，才可继续 place；
  否则本批停止，不再创建页面。

## 附录 B：异常待裁（未验收）

- 一次性 doc.focus 后三路读数确为空白 P8，但唯一 place_wire 被 PAGE_MISMATCH 拒绝，guard 读到 P5，
  零落件。随后 P6/P7 同时不在 doc.list 与 tab 清单，活动页为 P5。
- 当日审计无 doc.delete_page，本批无 delete、无 create 后保存；尚无磁盘结构对照，不能申报删除或损坏。
- 岳 2026-12-01 选择“先转离线批，保持现场”。全部真机操作暂停；不保存、不 focus、不写、不清理。
  原始时间线与证据见 `evidence/696b4/STOP.md`。
