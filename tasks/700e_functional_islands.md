# 700E：单群五岛 functional 子岛合同与 P5 垂直切片

> 状态：合同与 P5 电气闭环通过；整页视觉判废，P5 三关未完成。主代理已复核变异与32脚审计；后续先以 700F 消费既有 seriesBranches 修分压阅读链。不是新增分组模型、不做多 group assembler。

## ① 前因后果

700A 证明现有 archipelago 只有 core/decoupling/bulk/clock/programming，不能诚实表达含信号网和多脚件的一般功能子岛；每功能一 module 不是单群目标。700B/700D 已修复 length=null 脚尖漏登记与假 no-clear，并有独立变异/视觉证据。主代理比较后选定 **5 岛**：primary、aux、output、feedback、bridge(T1+U5)。bridge 是多中心隔离接口，primary/aux/output 挂 T1，feedback 挂 U5；6 岛各自 owner 会迫使核心岛塞入全部 owner，不作为本批目标。`drawcompiler._archipelago_failures` 只在多 group 时要求 assembler，单 group 多子岛可复用 island-page。本批只补通用 `functional` kind 并验证这一现有路径。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `core/islands.py` 未改，SHA-256 `6020a772e4d869da2ac4e3ddee0faef82768871b0ddcb13cac6ac36603a79073b`。
- `islandlayout.py` 为 700B+700D，SHA-256 `602690e2b8bd226c4260a9566864e3c8b5906a400336a8f8fb06a8b036f9841c`；本批不改。
- `tests/test_700b_island_sibling_pin.py` 8 条，主代理聚焦 **166 passed**。
- P5 三输入只读，hash 与 `evidence/700a/BASELINE.md` 一致。
- 700C 变体 A 已视觉拒收，D 已验收；不得回滚这些成果。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/core/islands.py`（闭集增加 `functional` 及注释）；
- `docs/drawing-archipelago-route.md`（仅该 kind 的合同说明与后续状态证据）；
- 新建 `tests/test_700e_functional_islands.py`；
- `.tmp_700e/**`、`evidence/700e/**`。

主代理只新增本任务书并独立验收。禁止修改 drawcompiler/islandlayout/islandcompile/readability/pagecompiler、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–D 证据和 P5 原输入。禁止 git、删除、daemon、真机、全量测试；不得新建第三套分组模型/builder/router/placer，不改 ROLES/阈值/页框/全局权重。

## ④ 交付物与验收

1. 先 cp+SHA 备份 islands/文档；新测试在未改生产上先红。`functional` 是**一般功能卫星岛**：可含 signal 网和多脚件，仍须 owner 在该 group 唯一 core 岛内且与 owner 至少共享一网；`role` 继续表达 primary/secondary/feedback/control/bridge，不复制成新 kind 词表。旧 kind 的电气限制不变，缺省文档字节/digest/几何不变。
2. 测试至少钉住：functional 接受合法 signal/多脚子岛；owner 不在 core 或与 owner 无共享网仍拒；decoupling/bulk 含 signal 仍拒；旧文档 round-trip/digest 不变。至少两项变异：删掉 functional 词表 → 解析先红；跳过 functional 的 owner 共享网校验 → 负例先红。
3. 新建 `evidence/700e/p5.single-group.functional.json`：一个 `flyback` module（core=T1，12件各一次）与五岛：
   - `bridge`: T1,U5，kind=core，role=bridge，owner=T1；
   - `primary_switch`: Q1,R5，kind=functional，role=primary，owner=T1；
   - `aux_bias`: D7,C7，kind=functional，role=control，owner=T1；
   - `output_rectifier`: D3,C11，kind=functional，role=secondary，owner=T1；
   - `feedback`: R7,R8,U4,R9，kind=functional，role=feedback，owner=U5。
   每岛在语义说明中写功能理由、共享网、边界与预期图形；不含坐标/锁。
4. 用冻结 profiles 跑 `compile_islands`：保存每岛 gate/plan/SVG/refusal。再跑单 group `drawcompiler.compile`（含正式 `page_box=0,0,1170,825`）：要求复用现有 island-page，未改 assembler；保存 candidates/failures/rounds/plan/SVG。零候选不得转 agent-adjusted。
5. 若有整图候选，独立逐脚审计：32脚、14网、0NC，逐脚网名/分区与 CircuitSpec 一致，无额外短接/分裂；不能用 `ok=True` 代替逐脚。保存机器审计与渲染。主代理随后逐岛视觉四问；feedback 历史视觉拒因不得被机器绿掩盖。
6. 聚焦：新测试 + 700B/700D 同 9 文件邻域，独立 `--basetemp=.tmp_pt_700e`；另跑 owner/layer 必要测试。若 `test_doc_claims` 因文档新声明失败，保存原文并停下，不擅自改钉。
7. 保存输入/产物 SHA-256、测试与变异日志。子代理无视觉签字权；只有主代理三关分别通过才写 P5 单群完成，否则只交合同结果与具体未通过项。

## ⑤ 纪律与红线

语义归属优先，不为编译方便拆/并功能岛；复用现有 island-page/ChangePlan/三关。机器与视觉不互替，automatic 与 agent-adjusted 不混账。不得改宽断言、skip/xfail、放宽页框或改电气网表凑过。单进程探针带 timeout；不真机、不 git、不删除、不派下级、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，交回≤2000字：最小合同 diff、先红/变异、P5 每岛与整图真实读数、32脚审计、渲染路径、旧基线计数、未覆盖项。没有整图候选或渲染只能交部分/停止，不能写 P5 完成。
