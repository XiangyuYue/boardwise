# 696B3：V4 `Name` 网标的写回读与 geometry（shared 双消费者）

> 状态：离线实现与主代理验收完成；真机重验另批 696B4。

## ① 前因后果

696B2 真机 P7=`5c508b21f38d3c48` 证明：`createNetLabel(200,100,'U14B2_NET')` 虽返回空，
却在父 wire `1013d1ad1213a103` 下新增 `Name=U14B2_NET` @ `(200,100)`（新 primitiveId
`a32771face41a23e`）；原自动网名是另一 `Name` @ `(150,100)`。没有 `Key=='NET'`。
所以 `netAttributeLanded` 的 NET-only 回读假阴性，696 的 geometry 也漏掉真实 Name 网标。
证据：`evidence/696b2/09-after-netlabel-{attributes,geometry}.json`，停止记录 `6736eec`。

这是同一宿主事实的两个消费者缺口，按 shared 集成锁一批处理。不得简单全局替换 NET→Name：
已有 Name 不能证明本次新落地，器件/其他父级 Name 也不是 wire 网标。

## ② 当前树状态

- HEAD `6736eec`；696/696B1 已入库，696B2 真机停止证据已入库。
- 四个生产/合同文件开工干净，备份 `.tmp_696b3/before/`：
  - actions.ts `A50E69CEF1AF6A16FE68466C9358CE7BA51E81C489632773B7A7ADA4D72FACDC`
  - actions006.test.mjs `F2587759545EEC8F9CAC468AA7A6FC2478D72BA438EEDC32215C4B6EF45BE5DC`
  - 572b-readback.test.mjs `7B943DAE67EE0A024C1AEA5A0537BF0D8BA561591E29A7046839D3A22CC31CC4`
  - bridge.md `E0728B49C2D8A7007E14F165F1A93F15F6C18FBAB57D2BE6FA1E22FF266B2A06`
- 其他线未提交文件禁触，尤其 tests/、Python、TASKMAP/PROGRESS/handoff/draw-line。

## ③ 文件域与禁触清单

实现者只许改：
1. `connector/src/actions.ts`（netlabel 写回读、V4 geometry 及复用所需窄 helper）；
2. `connector/tests/572b-readback.test.mjs`；
3. `connector/tests/actions006.test.mjs`；
4. `connector/tests/actions006b.test.mjs`（主代理复审纳入：仅把静态 NET fake 改为 create 真新增，保留原超时/落地断言）；
5. `docs/bridge.md` 的 `sch.place_netlabel` / `sch.geometry` 两行。

主代理拥有本任务书、`.tmp_696b3/`、`evidence/696b3/`。禁止：Python、tests/、其他 connector
action、package/版本/protocol/daemon/dsh-plugin、fixtures、真实工程、真机/热更/新页、git 写、
全量 pytest、删除/发布。不得另建第二套 attribute/wire 生产读取链；复用 geometryOf、getState、
readAttributeField、deepDump 和现有 wires dump。

## ④ 交付物与验收

### A. `sch.place_netlabel` 写回读

1. 在写前读取候选 ATTR 基线，在写后读同一把尺。候选至少包括：
   - `Key=='NET' && Value==net`；
   - `Key=='Name' && Value==net` **且 ParentPrimitiveId 是实际 wire，且该 wire.Net==Value**。
   坐标必须在既有 `<30` 范围内；wire 事实复用实际 dump，不猜父级。
2. 写后只有出现**基线中不存在的新 primitiveId** 才可因 readback 判 `landed:true`。
   已有同 Key/Value/坐标的 ATTR 不得让 no-op/TIMEOUT 变成“本次已落”。`matches` 表示本次新证明的
   候选数；created 对象直接返回的既有成功路径不变。
3. 写前读失败而写后读到候选，因无法证明新旧应 `landed:null`；写后读失败也 null。读成功但没有
   新候选才 false。TIMEOUT/CONNECTOR_ERROR、landedAnyway/matches/readbackBasis 三态保持一致，
   不得把 null 写成“没落”。
4. 测试必须有动态宿主：写前空、调用后新增 Name → true；写前已有同 Name、调用不新增 → false；
   写前读失败/写后候选 → null；NET 既有正负例不回归；Name 父级不是 wire 或值不等于 wire.Net
   不得算候选。旧断言不得删宽，可让 fake 的 create 真实改变属性表来符合上述语义。

### B. `sch.geometry.netlabels`

1. 原生 NetLabel 命名空间存在时保持原路径且零 ATTR 读取。
2. V4 缺席时除既有 `Key=='NET'` 外，也投影父级为 wire 且 `Name==wire.Net` 的 ATTR；
   同一 wire 的自动 Name 与 createNetLabel 新增 Name 都应保留各自 primitiveId/坐标/state。
3. 器件/其他父级 Name、值与 wire.Net 不一致、空网名的 Name 都不是本段网标。Parent/Value/Key
   读不出或 NET dump 有披露错误仍 `available:false`；不得把不可分类 ATTR 静默排除。
4. 测试覆盖真机两条 Name 正例、非 wire Name、 mismatch Name、读错负例、既有 NET 正/空例和
   原生零 ATTR。Python `_draw_geometry_readable` 形状不变，570 闸不改。

### 测试、双消费者与变异

- 新用例先红再实现；跑 `cd connector && npm run typecheck && npm test`。
- `.venv/Scripts/python.exe -m pytest tests/test_570_empty_page.py tests/test_doc_claims.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_696b3`。
- 主代理至少三项变异：①geometry 不接收 Name → 真机形状正例红；②Name 不核父 wire/Net →
  非 wire/mismatch 负例红；③place_netlabel 去掉 before 身份差 → 已有 Name 假阳性用例红。
  每项 cp 备份→红→cp+SHA 恢复→绿。
- 本批无真机或完整原理图，三关不适用；696B4 才能宣称真实写/派生闭环。

## ⑤ 纪律与红线

不把 Name 全局当网标，不用已有 ATTR 冒充新落地，不放宽容差，不删改宽旧断言，不 skip/xfail。
先红后实现，单进程带 timeout；不真机、不 git、不直删、不碰其他线文件。同一硬拒两轮无新证据即停。
最终由主代理亲审 diff、独立测试/变异后只提交本批六文件（含任务书与复审纳入的 actions006b 动态 fake）。

## ⑥ 预算与交卷格式

一个实现子代理，最多 40 步或 30 分钟。交回≤2000字：两消费者设计、前红原文、命令→真实汇总、
兼容/负控、变异与 SHA、未覆盖项。详细日志 `.tmp_696b3/`；没有真实读数只能交停止。
