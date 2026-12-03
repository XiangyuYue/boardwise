# 700L：把已验证的 agent 子岛工作流写回 boardwise-draw

> 状态：完成（主代理内容复核与60项文档钉通过）。两副本同步，误用serviceGroups和几何改岛措辞已纠正；未改生产几何、未落图。

## ① 前因后果

用户最初询问“继续熬解释器还是做 skill 让 agent 深入参与”。700E–J 已证明正确答案是 agent 写显式语义、解释器确定性执行：`functional` 子岛、`mainPaths` 阅读链、`attachments` 宿主侧接、`side` 页级槽位。P5 整图1候选、32脚/14网/0NC一致、FB_SENSE=70、包块合格；700K 主代理复跑 **350 passed**。同时仍有 LED/AUXSW 文字碰撞、位号/值/native art 未校准，P5不能写成最终视觉完成。现有 skill 只写原则，没有这套可操作路径与失败分诊，需同步固化。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 `.agents/skills/boardwise/SKILL.md` 与 `.kimi-code/skills/boardwise/SKILL.md` 未提交改动禁触。
- 本批只允许改两个 `boardwise-draw/SKILL.md` 副本，二者当前逐字节相同。
- `test_538/620a/618` 与700J同23文件已 **350 passed**，`test_doc_claims.py` 60 passed。
- P5 evidence 700E–K 可读；主代理视觉裁决 `evidence/700j/MAIN-REVIEW.md` 明确最终原生证据未过。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `.agents/skills/boardwise-draw/SKILL.md`；
- `.kimi-code/skills/boardwise-draw/SKILL.md`；
- `.tmp_700l/**`、`evidence/700l/**`。

禁止改生产src/tests/docs/contracts/其他skills/tasks/700A–K证据/P5输入。禁止 git、删除、daemon、真机、全量；不得新增第二套SOP或第三套分组模型，不把证据写成P5已通过。

## ④ 交付物与验收

1. 在现有 `boardwise-draw` 的总分工之后增加一个简洁、可执行的「agent 子岛工作台」段（不是另起SOP），两份逐字节一致。必须包括：
   - 事实查询→module/core/islands→mainPaths/attachments/side→compile_islands/draw compile→逐脚→独立视觉的实际顺序；
   - `functional` 何时使用，owner必须在core且共享网；
   - `seriesBranches` 仅限 private-middle 两件链；有第三脚取样时用 `mainPaths`，不得放宽V4；
   - `attachments` 仅 `part/pin/side`，用于宿主离轴侧接，禁止坐标/offset/姿态锁，缺省不改变旧图；
   - `side` 只管页级槽位，冲突走防重叠，不改功能归属；
   - automatic 与 agent-adjusted 分账不变。
2. 加一个短小的“拒因路由”表：V4 private-middle、假/真no-clear、U形链、包块超界、文字/native未校准。每项写 agent 应改语义/解释器应修通用能力/必须停止的边界；明确禁止 variant A（key[4]+key[5]同放）、放大页框、删字、改网表。
3. 给一个最小 P5 风格声明片段（bridge core + 一个 functional satellite + mainPaths attachment + side），不写完整大 JSON、不写坐标；所有字段必须与生产合同一致。
4. 明确当前边界：多 group assembler未做；文字/native profile未校准不得落图；机器ok不等于P5视觉通过；需要独立上下文视觉。不得把700E–J写成最终交付。
5. 跑 `test_doc_claims.py` 并逐字节diff两副本；附实际行数/hash。主代理亲读最终diff，确认没有过时或超能力声明。

## ⑤ 纪律与红线

通用SOP仍以boardwise为准，绘制裁决以boardwise-draw为准；机器与视觉不互替，agent不直接手画整页坐标。不得夸能力、改生产、隐藏未验收项或绕过compile/plan/apply。不得 git、删除、真机、派下级、workflow。

## ⑥ 预算与交卷格式

一个文档代理，最多25步/20分钟，交回≤1500字：新增段落要点、两副本hash与diff、test_doc_claims真实计数、未覆盖项。若出现超能力声明必须改回，不得只报“文档完成”。
