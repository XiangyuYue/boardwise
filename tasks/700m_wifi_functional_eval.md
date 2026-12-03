# 700M：WiFi 第二拓扑 functional/decoupling/side 验证

> 状态：评估完成，合同复用成功但第二拓扑未通过。wifi_core两处text-overlap、pullups一处undeclared-junction，整页0候选；源为18脚/7网/1NC（IO2），未改网表或生产。几何与文字/native缺口另行处置。

## ① 前因后果

700E–J 已在反激 P5 验证 functional/mainPaths/attachments/side，700K 派生合同350全绿，700L 已写回 skill。还需第二拓扑检验：ESP-01S 多脚核心、上拉、去耦的 owner 关系能否直接复用，避免只适配 flyback。WiFi 选用既有547真实网表和真机实测profiles，但不读取547G人工坐标作为布局输入。P5文字/native未校准仍单独开放，本批不掩盖。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islands.py` 为700E `98b9b272…65B`；`islandlayout.py` 为700J `059076a8…C34C`；本批不改生产。
- 700J同23文件 **350 passed**；两份boardwise-draw已同步，doc_claims 60 passed。
- 输入只读：
  - `evidence/547/g4/live/spec/final.circuit.json`（仅抽J2/C8/C9/R4/R5/R6与相关网）；
  - `evidence/547/g4/live/profiles/profiles.json`（P40实测，含ESP01S-8P）；
  - `evidence/547/a/smart_medicine_box.presentation.json`（只读语义，不读人工坐标）。

## ③ 文件域与禁触清单

评估代理只能新增 `.tmp_700m/**`、`evidence/700m/**`。不得修改任何src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/skills/700A–L证据/547证据/原始P5输入。禁止 git、删除、daemon、真机、全量测试、生产修复；不得读547G人工LayoutPlan坐标作为输入，不改网表、不转agent-adjusted。

## ④ 交付物与验收

1. 生成 `evidence/700m/wifi.functional.circuit.json`：只含J2,C8,C9,R4,R5,R6及这些件的网，保留外部TX/RX/EN/RST/IO0为跨岛命名连接。预期6件、18脚、7网、0NC，逐脚身份与源一致。
2. 生成 `evidence/700m/wifi.functional.presentation.json` 和语义说明：
   - 一个 `wifi` module，core=J2；
   - `wifi_core`（J2）kind=core, role=control, owner=J2；
   - `pullups`（R4,R5,R6）kind=functional, role=control, owner=J2，共享ESP_EN/RST/IO0与3V3；
   - `decoupling`（C8,C9）kind=decoupling, role=control, owner=J2，共享3V3，无signal；
   - side只用于表达上拉/去耦相对core的阅读关系，未写处保持默认，不写mainPaths/seriesBranches/坐标。
3. 跑 `compile_islands` 与正式 `page_box=0,0,1170,825` 的 `drawcompiler.compile`，保存每岛/整页 candidates、refusals、plan/SVG、实际slots/包块。若合同/几何不支持，保存原始拒因，不直接修生产。
4. 独立18脚/7网/0NC审计：分区、名字、岛戳、无额外短接/分裂/未连脚。保存输入/产物hash。机器结果与视觉分开；主代理随后逐岛目检。
5. 给“第二拓扑是否复用成功”的明确结论与最小未决缺口（若有），不得为了通过改kind、owner、网表、页框或全局权重。

## ⑤ 纪律与红线

语义归属优先；复用现有functional/decoupling/side和三关，不读人工坐标，不改生产。机器与视觉不互替，automatic与agent-adjusted不混。单进程带timeout；不真机、不git、不删除、不派下级、不用workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个评估代理，最多35步或25分钟，交回≤2000字：规格与owner证据、每岛/整页读数、18脚审计、渲染路径、未覆盖项。没有整图候选或渲染只能交部分/停止，不能写第二拓扑通过。
