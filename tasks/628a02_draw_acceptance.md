# 628A-02-draw：声明化 P5 编译与三关验收

> 状态：**停止 / 未验收**。机器与逐脚通过、四候选视觉全拒；转 628A-02-layout 查 LED_A 长轨。

## ① 前因后果

`c359fc7` 已让声明化 P5/P5b 的文法角色正确，未声明保持旧行为。此批回答另一个问题：
这些角色进入生产 `draw compile` 后，是否能得到 `ok=True` 的候选，且逐脚连通、逐岛视觉合格？
文法测试通过不等于图面通过。不得修改既有 fixtures，也不得以手工坐标或 agent-adjusted 冒充 automatic。

## ② 当前树状态

- HEAD `c359fc7`；工作树其他线未提交改动禁触，真机后续必须先新建独立 test board，本批不真机。
- P5 声明为 primary `T1.P1/T1.P2`、secondary `T1.S1/T1.S2`、aux `T1.A1/T1.A2`；
  rail=A15，目标 bus=HVDC、aux-D=D7、aux-C=C7、vcc=A15。
- 113 的合成 `T_3W` 与器件 profile 仅在进程内读取并导出临时 profiles，既有文件不改。

## ③ 文件域与禁触清单

只许新建：本任务书、`.tmp_628a02_draw/`、`evidence/628a02_draw/`。
不得修改 src/tests/blocklib/docs/connector/tasks 其他文件、fixtures、真实工程、真机/git/全量/删除。
不得新建第二套 builder/router、不得手写 LayoutPlan 或补坐标；compile 失败只记录真实拒因。

## ④ 交付物与验收

1. 用 `test_628a02_winding_declaration._p5` 与 113 library 导出临时 circuit/presentation/profiles，
   记录三份 SHA-256；走生产 `boardwise draw compile --circuit … --presentation … --profiles … --out …`。
2. **机器闸**：必须 ok=True 且至少一个 candidate；记录 candidates/failures/rejected/categories。
   ok=False 即停止，只交首拒和证据。
3. **逐脚连通**：用独立路径重算源网表与候选图元，不照抄 compiler 自己的 ok。每个源成员必须
   同节点或有明确的 NC 合同；aux 链 `T1.A2→D7.1`、`D7.2/C7.1→A15`、`C7.2→PGND` 必须存在；
   bus=HVDC 而不是 A15，禁止跨网短接、悬脚、只接一边。
4. **视觉**：渲染候选并由主代理逐岛看：原边/副边/辅助/反馈各自功能、支路顺序、成对一致性、
   无多余拐点/绕线/跨网穿越、地/电源用旗标、文字标签不压器件/导线/彼此，标题栏无内容。
   记录 P44 四项距离/旗域同形/无绕行/岛两维跨度；任一岛说不清即判废，证据保留。
5. 若三关都过，写 ACCEPTANCE 并提交任务书；否则 STOP/未验收，不能写完成。

## ⑤ 纪律与红线

三关各自独立，不互相替代；不落地真实画布、不跑真机、不做全量。只读复用生产解释器和测试库，
不手写计划、不放宽阈值/页框/GAP、不删失败证据、不直删。探针单进程、带 timeout。

## ⑥ 预算与交卷格式

主代理执行，最多 40 步或 30 分钟。交回≤2000字：compile 读数、独立逐脚、渲染路径与逐岛视觉、
P44 四项、未覆盖和下一最小动作。没有渲染或视觉不合格只能交停止。
