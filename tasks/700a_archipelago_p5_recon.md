# 700A：P5 单群 archipelago 语义映射与子岛侦察

> 状态：侦察与主代理复核完成；生产零改动。合同/几何缺口已定位，候选未过三关。下一批 700B 只修同件兄弟脚穿越；单群合同另批。

## ① 前因后果

用户已批准“agent 主导语义、解释器确定性执行”的绘制路线并开始长期目标。628A-02 已证 led-series、hard/soft body、peripheral、panelGroups/serviceGroups 不能解决反激功能子组；536/538 已有 module→island 合同和独立子岛编译，缺组内装配。本批只回答：P5 能否用既有 archipelago 诚实表达，现有子岛编译能走到哪里，最小下一缺口是什么。不得新建第三套分组模型、布局器或手画坐标旁路。

## ② 当前树状态

- HEAD `80d31f2`，`main...origin/main [ahead 29]`，混合未提交工作树。
- 他人/在途改动包括 `.agents`、`.kimi-code`、PROGRESS、docs、 dsh-plugin、drawexplain/reviewnet、circuitsemantics/netlist、flyback、若干 tests/tasks；均不碰、不还原、不纳入本批。
- P5 输入只读：
  - circuit `.tmp_628a02_draw/p5.circuit.json`，SHA-256 `3705786a6f5ea59f33521c32ba030e1fb51fe554316f76173533008cceb063bb`；
  - presentation `.tmp_628a02_draw/p5.presentation.json`，SHA-256 `5e2b0a6b939c9972d489342cba06ffb467fd6cd733ba30731491c3ba6062d190`；
  - profiles `.tmp_628a02_draw/p5.profiles.json`，SHA-256 `055fa3bd5dfd8452bcaf42131e645d8a8da2487c9bcea57184d7be1a199f5734`。
- 架构源基线：presentationspec `9337fa0819cf4a76360f327ef41cac9b74f9a6b925024644d72cd7678a52e6cd`；islands `6020a772e4d869da2ac4e3ddee0faef82768871b0ddcb13cac6ac36603a79073b`；archipelago `460ea18b1047deb6b68013b1f51716a5ce431445dc455a0b1daef026a3f704bb`；islandcompile `ad45add75942d25bbac61ccc705d82e5fe4bdafeb132c78b84355047f38669af`；islandlayout `b52aa8047c6e200a0deed20a2680d220461b0ef56da119a0111faf8483c268f8`。
- 当前 `flyback.py` 是他人未提交版本，SHA-256 `cb29232a2a986ed8edbeabe04763a42ce4a509aa96bbc6834f63f5699848de9`；本批不得借它改图或归并成果。

## ③ 文件域与禁触清单

主代理只新增本任务书与 `evidence/700a/BASELINE.md`。侦察代理可新增/修改仅限：

- `evidence/700a/**`（BASELINE.md 除外）；
- `.tmp_700a/**`。

只读上述三份 P5 输入、`src/boardwise/core/{presentationspec,islands,archipelago}.py`、`src/boardwise/engines/{islandcompile,islandlayout}.py` 及必要邻域。禁止修改 src/tests/docs/contracts/connector/dsh-plugin/既有 tasks、fixtures、旧 evidence/outputs/.tmp；不得改 P5 原输入。删除、git 写、真机、daemon、全量测试均禁止。

## ④ 交付物与验收

1. `evidence/700a/SEMANTIC-MAP.md`：一个 module 的完整 part→island 分区；每岛写功能理由、owner、共享网证据、跨岛边界、预期图形结果。每个 part 恰好一次，不得为编译方便拆功能。
2. `.tmp_700a/p5.archipelago.draft.json`：显式 PresentationSpec，不含坐标/线段/锁；CircuitSpec 不变。
3. 运行现有文档解析与 `compile_islands` 的真实探针，保存命令、日志、结构化结果和输入/产物 SHA-256。若合同缺少通用功能子岛类型，先用当前词表做负例并保留原始拒绝；不得拿 `clock/programming/decoupling` 冒充。
4. 对每个能编译的子岛保存 plan/SVG（若现有公开渲染入口可用）与 gate 读数；对失败者保存 stage/category/detail/action，零候选不得转 agent-adjusted。
5. 给下一批唯一最小缺口及先红方式。单岛 ok 只代表本岛，不是组内装配、整页或视觉通过。

## ⑤ 纪律与红线

语义归属优先；机器闸与视觉闸不互替。不得改 ROLES/全局权重/阈值/页框，不得新建 builder/router/flag/text 子系统，不得手摆坐标或伪造 kind。只做单进程、带超时的离线探针；不跑全量、不真机、不 git、不删除、不派下级 agent。相同拒绝两轮无新证据即停。

## ⑥ 预算与交卷格式

侦察代理最多 40 步或 30 分钟，交回≤2000字：语义表、真实命令与拒绝/通过读数、产物 hash、唯一最小缺口。主代理随后亲看关键 spec/diff 与渲染，独立复算；本批不提交 git，完成与否以实际三关边界如实记录。
