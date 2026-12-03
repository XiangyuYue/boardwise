# 700F：island 局部 placer 消费既有 seriesBranches

> 状态：通用 series 消费者与独立变异通过；P5 因 FB_SENSE 第三脚被 V4 正确拒绝，且中点绕行视觉未过。保留合法声明能力，不宣称 P5 完成；后续改以 mainPaths 表达取样链并先做姿态侦察。

## ① 前因后果

700E 的 `functional` 单群五岛已出整图候选且32脚/14网/0NC一致，但主代理与独立视觉均拒收：R7/R8 分压关系不清、长回线、名字碰撞、位号/值未证明。主代理裁决见 `evidence/700e/MAIN-REVIEW.md`。R7/R8 是现有 `seriesBranches` 已能表达的 `VOUT → R7 → FB_SENSE → R8 → SEC_GND`，无需新字段/角色；但 `islandlayout.place_service_tree` 只按 anchor/BFS/net 选父节点，R8 会横放在 U4 左侧而不跟随 R7。本批只让既有串联声明驱动局部座位，其他视觉问题另批。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `core/islands.py` 为 700E，SHA-256 `98b9b2725224f06d0def155b3a6eb2376c1a8dfd51ff6276058cdc06e51ab65b`；本批不改。
- `islandlayout.py` 为 700B+700D，SHA-256 `602690e2b8bd226c4260a9566864e3c8b5906a400336a8f8fb06a8b036f9841c`。
- `islandcompile.py` 基线 `ad45add75942d25bbac61ccc705d82e5fe4bdafeb132c78b84355047f38669af`。
- 700E 合同测试 **175 passed**，P5 整图电气通过、视觉 REJECT；不得把旧机器绿当质量基准。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- `src/boardwise/engines/islandcompile.py`（仅把既有 presentation.series_branches 传给同一局部 placer）；
- `docs/draw.md`（仅 seriesBranches 的 island 消费合同）；
- 新建 `tests/test_700f_island_series.py`；
- `.tmp_700f/**`、`evidence/700f/**`。

主代理只新增本任务书并独立验收。禁止改 core/presentationspec/drawcompiler/readability/pagecompiler/placement、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–E 证据和 P5 原输入。禁止 git、删除、daemon、真机、全量；不得新建 series 字段/第三套 builder/router/placer，不改 ROLES/kind/阈值/页框/全局权重。

## ④ 交付物与验收

1. 先 cp+SHA 备份两个引擎与文档；新测试在未改生产上先红。复用 `SeriesBranch`（from/to/parts/middleNet），不得发明平行合同。
2. 以**可选、默认空**的 series 输入贯穿 `island_blocks` 与 `compile_island(s)` 到同一 `layout_island/place_service_tree`；未声明输入保持字节/digest/几何不变。局部 placer 只消费完全落在本岛的 arm；跨岛 arm 不得静默丢弃，须具名拒绝。
3. 对声明 arm 的第二个件，父节点与服务脚必须来自声明的 parts[0] 和 middleNet，而不是 BFS 偶然选择；姿态/原点仍由现有 pin outward、lead、row/pitch 推导。声明顺序与 BFS 冲突时用确定性的顺序约束或具名拒绝，不得靠改 island.parts 顺序凑图，不得写绝对坐标。
4. 测试至少钉住：
   - R7/R8 同列、竖向分压，FB_SENSE 顺序为 R7→R8→U4.REF 且无明显长回线；
   - 分区/网名/水平标签等既有安全性质不退化；
   - 无 series 输入时旧几何逐字节不变；跨岛 arm 与循环/歧义声明具名拒绝；
   - 不用位号/网名特判，不改测试凑过。
5. 新建 `evidence/700f/p5.single-group.functional.series.json`：在 700E 规格上加唯一 `seriesBranches: [{id:"feedback_divider",from:"VOUT",to:"SEC_GND",parts:["R7","R8"],middleNet:"FB_SENSE"}]`，其余不变。保存语义说明。
6. 重跑五岛与正式 page_box 整图：保存 candidates/failures/rounds、R7/R8/U4几何、独立32脚审计与 SVG。若整图因 grammar relation 等其他拒因失败，保存原文，不放宽闸。
7. 聚焦：新测试 + 700E 同 10 文件 + `test_548b_series_branches.py`、`test_548b_series_validation.py`、`test_548b_series_geometry.py`、`test_548b_series_failures.py`、`test_620a_replay_engine_current`、`test_618_p126_provenance`，独立 `--basetemp=.tmp_pt_700f`；不跑全量。
8. 至少两项变异：删除 series 服务父节点覆盖 → R8 回到旧姿态/测试红；破坏声明顺序约束或 middleNet 选脚 → 先红。cp+SHA 恢复。保存修后渲染，主代理逐岛复核后才判断该缺口是否关闭。

## ⑤ 纪律与红线

语义归属优先；series 是阅读关系，不是为排版方便改电路。复用现有 local placer/route/gate，机器与视觉不互替，automatic 与 agent-adjusted 不混。不得改宽断言、skip/xfail、放页框、隐藏文字或改网表凑过。单进程探针带 timeout；不真机、不 git、不删除、不派下级、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，交回≤2000字：最小 diff、先红/两变异、R7/R8实际几何、整图与32脚读数、旧基线计数、渲染路径、未覆盖项。没有渲染或整图仍视觉未验只能交部分/停止，不能写 P5 完成。
