# P5 DSH 会话专项审计与 Visio 交付

> 状态：主代理验收通过，待提交。仅审计与文档，不改生产代码或真机。

## 结论

`session-4163c938-b511-4d5f-a7c9-b8957c2cc2f1` 在当时文法不足后绕过 draw compile/plan，
用 `layout.py` 手工坐标与 bridge 原语直接写 `test V4 / Schematic2 / 智能门锁 / P5`。
没有 CircuitSpec/PresentationSpec 候选或 ChangePlan。最终 239/239 网表一致不等于可读、目标正确
或验收完整。

六类根因及证据见 `evidence/p5-session/ROOT-CAUSES.md`：目标身份、无占位文本、手工导线、
合并导体多标签、旗标生命周期、无功能岛无源件。独立 lint 重放为 **2 ERROR / 43 WARN**；
`main.state flags=0`、`snapshot netlabels=0/texts=159`。初版电源短接最终归因为 C3 桩穿 R4
引脚，不是单纯“网名粘性”。

## 桌面交付

- `C:\Users\xiangyu\Desktop\P5-Agent流程与六类根因.vsdx`：原生 Visio，两页，重开验证
  **2 pages / 26+30 shapes**，全部可编辑。
- `C:\Users\xiangyu\Desktop\P5-Agent流程与六类根因-预览.png`：两页合成预览，主代理已目检。
- `C:\Users\xiangyu\Desktop\P5-Agent根因报告.md`：完整证据与 P5-ID/TEXT/ROUTE/LABEL/
  POWER/ISLAND/GATE 派单清单。

## 验证与边界

- 使用 session 投影、layout/state/ops/snapshot、page3/crops、设计说明逐层对证；未把 agent
  自述当结论。会话自报 connector/daemon 0.6.3，未强行归到 0.6.5。
- Visio COM 生成、关闭、重开、导出；两页预览和合并图均视觉复核。第一次合并图的 DPI/黑底
  问题已用显式像素与白底修正。
- 桌面文件不纳入 git；本提交只含本审计记录。未写真机、未改既有 P5。
