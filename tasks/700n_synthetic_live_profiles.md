# 700N：合成测试拓扑的真机 profile 标定

> 状态：停止/未验收。真机profile已标定，合成映射明确非BOM；最终编译仍0候选（交叉、脚线、文字与竖排问题），未apply、未保存。后续先修实际profile驱动布局，不再重复放件。

## ① 前因后果

用户已允许在 `test V4` 新建独立 test board/schematic 做 profile 标定、P5候选 apply/lint/render，并允许合成测试选型。原始 P5 是测试生成拓扑，12件无 LCSC/MPN/value。已创建 Board2（不再创建第三块板），其 Schematic4/P1 `a022b5e42f06f80d` 已验证只有图框。两颗变压器探针已放：T901 EE16_3+3_V02（5脚，排除）与 T902 EE16-210112（8脚，候选）。T902 的原生符号和 pin读数已取，现采用明确标注为**合成假设、未数据手册验证**的映射：1-2=primary、4-5=aux、6-7=secondary、9-10=NC。其它器件采用已知recipe，需逐件实测profiles后才能apply。

## ② 当前树状态与真机身份

- HEAD `80d31f2`，混合未提交；生产改动只读，不纳入本批。
- daemon 是本代理启动的后台任务 `pwsh-796c2b7e610c401d`，0.6.5，唯一窗口 `test V4` / `inst-033419780-h2ymg7ab`；不要重启/停止它。
- 写范围只有 `test V4` 和其 UUID `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`，命令用源码 `.venv/Scripts/python.exe -m boardwise.cli`。
- Board2 / Schematic4 `5de7e922cb0b1bf0` / P1 `a022b5e42f06f80d`。T901=`15cd568d5a3332c2`，T902=`196ba0405d7f90ff`。当前页只有这两颗探针和图框。
- 禁地：旧“智能门锁”Schematic2/P5、Board1/Schematic3/P1、一切真实工程；不得 `board.doc.new`、不得删除、不得保存/apply整页、不得打开其它文档。
- P5 原输入与700J规格只读；已验证离线整图1候选、32脚一致、FB_SENSE=70。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700n_live/**` 与 `evidence/700n/**`。不得改 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/skills/700A–M证据/P5原输入。真机只允许：
- `doc.open` 到上述 P1；
- `sch.place_component` 放下表指定件；
- `sch.component_pins`、`sch.geometry`、`export.render` 读回；
- 离线 `draw compile` 验证。
禁止其它写动作、删除、保存、apply、daemon重启、git、全量测试。

## ④ 交付物与验收

1. 先读 P1 geometry 证明只有 T901/T902。逐个放置并读回：
   - Q1 4N60 C2681894 at100,650 Q901；
   - R5 1R C22936 at200,650 R901；
   - D3 SS310 C9900021858 at300,650 D901；
   - C11 220uF C9900017672 at400,650 C901；
   - R7 17.8k C1370938 at500,650 R902；
   - R8 4.7k C99782 at600,650 R903；
   - R9 1k C25271 at700,650 R904；
   - U4 TL431 C2887585 at800,650 U901；
   - U5 PC817 C7437 at900,650 U902；
   - D7 UF4007 C212802 at1000,650 D902；
   - C7 100nF C14663 at1100,650 C902。
   任一设计号冲突、身份不符或读数失败即停，不盲目重试。
2. 生成 `evidence/700n/synthetic.circuit.json`：保持原12 part/14 net/32脚连接，只把T1映射到实测脚号1-2/4-5/6-7，T1.9/T1.10列NC；填上表 LCSC/value，并给每条映射标 `synthetic-test-selection`。另写 `RECIPE.md` 全表，特别声明T1绕组假设未验证，不是原BOM。
3. 生成 `evidence/700n/synthetic.profiles.json`：以T902实测pin/body为T_3W替代profile，其它器件逐件以 `component_pins + geometry(bboxIds)` 生成实际 SymbolProfile；source必须写 Board2/P1、primitiveId和“live measured”。旗标profile可复用既有实测glyph，但 VOUT/A15 的映射和来源要如实写，不能伪造 native profile。
4. 用新 circuit/profiles 和700J PresentationSpec 跑离线 `draw compile`（page_box 0,0,1170,825），保存 candidates/failures/32脚审计与SVG。若拒因来自profile不匹配，保存原文，不强行apply。
5. 保存所有place/pins/geometry JSON与输入/产物SHA-256。真机render只作探针证据，不等于P5视觉通过。

## ⑤ 纪律与红线

R1逐字核对 test V4 + Board2/P1；R3目标缺失即停。不得改网表连接、伪造profile、改页框、删探针、扩大写范围。每次写前 `doc.open` P1，写后读回；超时先回读不盲重试。单进程，不派下级、不workflow。

## ⑥ 预算与交卷格式

最多40步/30分钟，交回≤2000字：实际器件uuid/pin读数、profile/circuit路径与hash、离线compile与32脚读数、未验证映射和未覆盖项。没有真实profile或离线候选只能交停止/部分，不能写真机可apply。
