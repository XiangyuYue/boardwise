# 696B2：U-14 受控写真机重验（新页）

> 状态：**停止 / 未验收**（netlabel 实际落成 `Name` ATTR，现有 NET-only 回读漏判，转 696B3）。
> 岳已授权真机写、热更与验收后提交；不 push、不发布。

## ① 前因后果

696B 首轮取得空白 netlabels 真机正例，但 wire 因整点列反向误报而停止（`f8d66e7`）。
696B1 已用五点正反/乱序/平移/长度矩阵修复，主代理实测 941 connector、75 Python/合同、
两项变异并提交 `17708ec`。本批用新 bundle 和新页验证四种写、真实 ATTR NET、保存及按 id 清理；
不得在失败 P6 上叠加写，不得把离线结果冒充真机完成。

## ② 当前树状态与 R1

- HEAD `17708ec`，无本批生产代码预定改动；其他线未提交文件禁触。
- 目标实例 `inst-002912541-2445h8um`，运行 connector 0.6.4（696 bundle，尚未含 696B1）。
- 当前项目 `/test V4`，uuid `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`；
  Schematic2 `e5fda5bc45dc38c8`，活动页为失败现场 P6 `19104c12cfda71d8`。
- P1/P4/P5/P6/PCB2 与另一窗口 `test` 全部禁写。唯一图元写目标是本批 create 返回的新页；
  pageUuid 必须写入附录并再次 R1。

## ③ 文件域、操作域与禁触

仓库文件仅本任务书、`.tmp_696b2/`、`evidence/696b2/`。真机若再暴露新缺陷，停止另开修复批，
不在本批改生产或 docs。

操作顺序：
1. `sch.doc.save` 保存含 P6 失败现场的工程；仅 `saved:true` 允许热更，TIMEOUT/失败不盲重试。
2. `bridge update-connector --instance inst-002912541-2445h8um --yes`，只更新此窗；重证新实例、版本、
   bootstrap、项目与焦点。
3. `sch.doc.new --yes`，别名 `U14B2_PROBE`，只建一页；记录宿主页名/pageUuid 并重做 R1。
4. 新页各写一次：
   - wire `[[100,100],[200,100]]`, net `U14B2_NET`；
   - text `U14B2_TEXT` @ `(100,80)`；
   - power `Ground/GND` @ `(100,120)`；
   - netlabel `U14B2_NET` @ `(200,100)`, timeoutMs=8000。
   全部带新 pageUuid；任一 false/null/CONNECTOR_ERROR 即停。
5. geometry/list_attributes/readback 取证后 `sch.doc.save`。
6. 仅在全部成功后，按实际 id **逐件单发**删除本批 wire/text/power；不批量、不删页、不盲删 ATTR。
   回读确认 NET ATTR 是否随父 wire 清理，再保存。清不掉就保留并披露，不扩大删除面。

禁止：既有页/PCB/另一窗、`--all` 热更、重复 create/place/save、doc.delete_page、任意 JS、
生产代码改动、全量 pytest、rm/unlink、git 写（最终主代理只提交任务书）、push/发布。

## ④ 交付物与验收

- 保存/热更/新实例/R1 全部原文入 `evidence/696b2/`；bundle 应包含 696B1，运行版本仍 0.6.4 时
  以本次 bytes+bootstrap+随后真实反向 wire 结果共同证明新鲜度，不单靠版本号。
- 空白新页 netlabels available=true；wire 即使整点列反向也必须 `landed:true`、maxDelta≤0.01。
- text/power landed=true 且各自 readback verified；netlabel 只有回读确认才算成功。
- ATTR 表与 geometry 必须指向同一真实 NET primitiveId；记录 Net/Value 实读，不猜字段。
- 首次保存及探针后保存均 `saved:true`；stateReadback/savedVerified 原文单列，不称关闭重开。
- 清理逐件结果和最终 geometry/ATTR 必须说明本批对象是否仍存在；残留不得写成已清。
- 无完整电路候选，编译/逐脚/视觉三关不适用；空页实际复用仍属 696C。

停止即保留现场与原始答复，不重试、不转手工替代。真实证据落 `evidence/696b2/`，CLI 日志落
`.tmp_696b2/`。

## ⑤ 纪律与红线

执行 R1/R2/R3；只 boardwise CLI 写，bridge 工具只读；所有写带 pageUuid（save 例外）。单进程、
带 timeout、真机串行；不碰其他线工作树，不删除页面，不覆盖失败证据。同一硬拒两轮无新证据即停。
保存成功不等于关闭重开持久化；探针成功不等于自动整页能力。

## ⑥ 预算与交卷格式

主代理亲自执行，最多 40 步或 30 分钟，不派实现代理。交回≤2000字：命令→真实字段、NET 正例、
保存/清理读数、证据路径、未做项。全部满足才更新任务书为完成并只提交它；否则停止/未验收。

## 附录 A：热更与 create 后 R1

- 696B1 bundle：520796 bytes；新实例 `inst-004838402-r42zmrr4`，bootstrap
  `2026-12-01T00:48:38.403Z`，connector 0.6.4。
- 新页宿主页名 **P7**，pageUuid **`5c508b21f38d3c48`**；`U14B2_PROBE` 仅批次别名，不改名。
- create 后双读：focused project `/test V4` / `1ea6af15…`，active P7 / `5c508b21f38d3c48`，
  consistent=true；P1/P4/P5/P6 非活动页，PCB2 未碰。
- P7 空白几何十段+bbox 全 available=true，`netlabels=[]` 且 available=true。

## 附录 B：停止记录（未验收）

- wire `1013d1ad1213a103` 的真实反向 Line 已 `landed:true,maxDelta:0`；text/power 也均真实落地。
- 唯一 netlabel 调用返回 CONNECTOR_ERROR，但 ATTR 直接读出新增 `Name=U14B2_NET` @ `(200,100)`、
  parent 为上述 wire；原有自动 Name 在 `(150,100)`。没有 `Key=='NET'` 行。
- 这证明 V4 createNetLabel 落成 `Name` ATTR，现有 NET-only 回读假阴性，geometry 也漏投影；
  不是可以盲重试的“没落”。
- 未重发、未第二次保存、未清理；P7 与全部现场保留。转 696B3 修两个消费者的 Name 网标合同。
