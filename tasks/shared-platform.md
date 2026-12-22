# 共享底座与集成锁（540B8）

> shared 不是第三条业务线，也不是“谁都能顺手改”的公共目录。它承载 review/draw 共同
> 依赖的公开合同；任何变化都按**两线集成改动**单独复审。

## 1. 范围

- `.epro2` / netlist parser、DesignModel、单位/几何、设计身份、CircuitSpec/DesignIntent、
  ChangePlan/SymbolProfile/Compare/Blocks/PinTable 等公开合同。
- bridge/connector/daemon 的传输、权限和身份；纯 `engines.assemble`。
- B1–B3 的 `core/netdomains.py`、`core/connectivity.py`、`core/decap.py`。
- `commands/shared.py` 与 assembly 的 24 命令组装；`commands/assembly.py` 仅 assembly 表面。
- 540C 的跨语言合同、差分/golden 和最小 Rust 进程骨架。

shared 只能 import shared。`core.annotations`/`core.railquery` 等既有 review 模块和
`core.presentationspec`/`core.layoutplan` 等 draw 模块不因放在 core 就变成 shared。
逐模块权威是 `contracts/module-owners.json`，由 `tests/test_owner_rules.py` 机器执行。

## 2. 集成锁

1. shared 改动必须单独成批，先写公开合同、调用方、行为基线和回退方式；不得夹在 review
   规则或 draw 算法批里，也不得为了“顺手”改变 verdict、几何或输出。
2. 至少验证两个实际消费者的等价性。Finding/severity/mode 留 review，绘制决策留 draw；
   shared 不复制任何一端的业务判断。
3. AST/owner/layer 守卫必须保持：shared→review/draw=0，review→draw=0，legacy 集合为空。
   新跨线边不能靠登记例外偷偷通过，必须先回到架构裁定。
4. CLI 旧参数/顺序/退出码/输出与 monkeypatch 可观察面要冻结；DSH 旧名与 JSON 同理。
   新业务一律先给版本化合同，不给隐式默认值。
5. **shared、全量测试、真机全部串行**。全量 pytest 一次一轮，connector/DSH/Rust 随后；
   真机只读或写入都需任务书逐字授权，真实工程不写。
6. git 写、push、发布、删除、全局安装与 worktree add/remove/prune 逐次问岳。
7. **每批任务书必须写兼容矩阵与 negative control**：按该批实际涉及的维度逐项列
   （V3/V4、`.epro2`/`.eprj2`/`.eprj3`、在线/离线、单/多板、普通器件/CBB），
   并写清「不该变的东西必须不变」的反向断言。矩阵里没有的维度就是**未覆盖**——
   未覆盖不得写「兼容完成」，也不得用别的维度的绿读数替代。
   多板这一维的反向断言要有两个具体例子：**重复 PCB 不许双审**（同一块板导出两次即拒绝，
   不按标题聚合、不静默去重），**分歧库不许串板**（同名库副本只有内容相同才合流，
   内容分歧就拒绝读取，不拿另一块板的几何去审）。

## 3. 交接与证据

- 当前行为矩阵：`evidence/540/b-behavior-equivalence.md`。它记录邻域和结构证据，
  不把邻域读数冒充最终全量。
- CLI 兼容锚：完整 argparse 树/帮助/默认值/namespace 对拍；规则源码指纹只说明源码位置，
  不能代替行为测试。
- 每批交接写清实际命令、读数、变异与 SHA-256 恢复、未覆盖项和对两线的影响。
- 证据/探针按 `docs/workspace-conventions.md` 落位；未跟踪/ignored 不等于可回收。

## 4. Rust strangler 接口

迁移顺序固定为：**纯函数/几何 → parser/model → review → draw → daemon 最后**。
进程边界优先 Rust CLI + structured JSON，不引入 PyO3/WASM/Node native addon。
0.6.x 新工具/引擎默认 Rust，例外登记；旧工具按「合同对齐 → Rust 默认 → 临时 Python
fallback → 删除旧实现」垂直迁移。Python fallback 只过渡，不形成长期双业务实现。
0.7.0 的目标是 Rust 接管全部受支持主流程，不是逐行翻译所有 Python；connector/DSH 薄适配可留 TS。

540C 的任务书与完成定义见 `tasks/540c_rust_platform.md`，构建/差分命令见
`docs/rust-platform.md`，证据见 `evidence/540/c-acceptance.md`。迁移与算法变化不得同批；
没有真实工程夹具、全局安装或发布。

## 5. worktree 与并行派单

审查/绘制子代理与 swarm 默认在派单任务 worktree 的非 `main` 分支开发，按 `.boardwise-task.json`
的 `allowed` 白名单隔离文件域；主仓 `main` 仅限岳逐字点名集成批并走一次性令牌。旧
`E:\boardwise\.tmp_review_line` 只标记废弃，不自动回收。两线可独立派小批，但 shared 集成、
全量测试与真机由本文件串行。证据区不按名字清理；`git worktree add` 在派单任务书点名标准路径
与分支时视为已预授权，已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、
无未跟踪非忽略文件、无独有未备份证据的 swarm/任务 worktree，由 Integrator 按 `AGENTS.md` /
`docs/workspace-conventions.md` 在合入核验与 `mark-merged` 后及时回收；其余 worktree 与删分支
按批准边界逐次经岳批准，绝不自动回收他人 worktree。已注册 worktree 不可解释成可写工作区或临时目录。

## 6. 053R：可选 ATTR 移动的 ChangePlan / apply 集成

### 公开合同与边界（先合同，后实现）

- 053P/Q 已分别验证 `sch.list_attributes` / `sch.move_attribute`，没有改绘制决策。本批只把
  既有能力接进公开计划与 draw-module apply，**不改 compiler、readability、label stub 或 attach**。
- `PlanChange` 增加可选 `attributeMoves`，缺省 `[]` 且序列化时**整个键省略**。每行：

  ```json
  {"moveVersion": 1, "owner": {"kind": "part", "specId": "R1"},
   "role": "reference", "to": {"x": 280, "y": 335}}
  {"moveVersion": 1, "owner": {"kind": "wire", "index": 0},
   "role": "net", "to": {"x": 370, "y": 320}}
  ```

  part 只允许 reference/value，wire 只允许 net；wire.index 是 `draw_wires` 的非负整数下标。
  `to` 只含 x/y/rotation/alignMode，至少一项，数值有限，alignMode=1..9。moveVersion 只认 1；
  拒绝任意 primitiveId、key/value 改写、visibility/字体、额外键和不合理 owner/role 组合。
  `plan_version` 不变：这是带行级版本的可选附加合同，旧文档不含它。
- apply 以本 plan 的 `spec_id` / wire 顺序解析父图元，以页面真实位号、导线网名、可见 Name
  文字行解析目标，再交给已有 `sch.move_attribute` 的页+父级+原键值守卫。目标不是任意 id；
  重复候选、找不到、父级/键值不符、回读不符均拒绝，不挑第一个、不改文字内容、不动导线。
- 仅在非空 moves 时增加写前 `sch.list_attributes` + `sys.probe(modify)` 能力检查；失败在器件
  写入前停止。检查只证明 API 面，不冒充移动成功。运行时移动失败保留现场、不保存、不清理、
  不静默退回折线。空 moves 的 monkeypatch 调用序、CLI 参数/退出码、旧 JSON 输出保持不变。
- `attributeMoves` 由后续显式绘制规格开关生成，本批不增加那个开关、不决定布局。P22 的计划
  是**一次性合成计划探针**：用现有 compiler 出一颗 R0603-1k 和一条 V3 标签线，再只附加
  reference/net 两行移动；不得把这份探针规格说成 CH343 成品或自动生成能力。

### 两个消费者与回退

- review/edit 的 component-value / patch-pin 既有计划：不含新键，round-trip、动作序、finding/
  verdict 不变；shared 不读 review 业务。
- draw-module 的旧计划（含 `.tmp_fix/v44.presentation.json` 编译结果）：不含新键，计划字节、
  apply 调用序和退出码不变；新行只走 draw-module 的明确附加段，不改变其他 edit 命令。
- 回退是去掉可选行/规格开关即恢复旧行为；无需删数据库、迁移文件或改旧计划。不得用
  `git checkout/restore` 回退未提交源码，变异一律 cp 备份 + sha256 恢复。DSH 无新 CLI 参数、
  工具或 JSON 字段，本批不扩 DSH 工具面；connector 版本不 bump、不 release。

### 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 3.2 宿主 | fake：旧计划零 ATTR 调用；新计划在写器件前拒绝 | 不声称 V3 真机可用；不许退回折线后称新合同成功 |
| V4 4.1.93 宿主 | test V4 新 P22，一普通 R、一直线 V3、两个 move | P20/Board2 P1/ROBOT 不写；R 右 pin 仍 V3、Line 不变 |
| 在线 / 离线 | 离线 JSON round-trip/apply fake；在线合成 plan/apply | 离线通过不冒充宿主移动；真机移动不冒充自动生成布局 |
| `.epro2/.eprj2/.eprj3` | parser 未改，**未覆盖** | 不声称三种容器兼容完成 |
| 单/多板 | 仅 test V4 单工程、页 UUID 守卫，**多板未覆盖** | 重复 PCB 双审与分歧库串板均不得借本批宣称改变或验证 |
| 普通器件 / CBB | 仅 C21190 普通器件，**CBB 未覆盖** | 不声称 CBB 属性行形状已支持 |
| 旧 connector / 新 connector | 旧计划不调用新动作；新计划缺能力先拒绝 | UNKNOWN/NOT_IMPLEMENTED 不得视为空属性或移动成功 |
| 单线单名 | P22 不再调用 createNetLabel，父 wire 恰一枚 Name=V3 | 两枚同名、选第一枚、网表丢名、导线折弯均不通过 |

### 实施与验收

- 文件域：`core/changeplan.py`、draw-module apply 的 `cli.py` 必要段、对应现有测试与公开
  `docs/changeplan.md`/`docs/draw.md`（若合同实际所在文件不同以仓库索引为准，不新写综述）。
  connector 的 053P/Q 动作已验收，本批不扩 JS 写面、不改 review 规则、不改 draw 算法。
- 测试：新旧计划 round-trip、空 moves 调用序、非法行零写、目标重复/缺失零移动、applied=false
  不保存、owner/layer 守卫；两处独立变异必须红并 cp+sha256 恢复。全量只在最终交付批一次串行。
- 真机：沿用 `.tmp_534q/home` 的 BOARDWISE_HOME 与写白名单、真实审计；R1 两旧页 UUID 同前。
  新建 P22 且保持 P21/P20/参考页不动；合成 plan/apply 后取 ATTR/source/netlist/lint/PNG/SVG。
  P22 必须一 R、一根直 V3 线、每线一枚 Name，参考文字/网名到计划位置，55/55 之类整板口径
  不得套到这颗探针。失败页只进 evidence，不删页/件，不替换 P20。
- 预算：一个 coder，40 步/30 分钟，证据 `evidence/534r/`，临时 `.tmp_534r/`；不跑全量、
  零 git 写、零 rm、零额外线 agent。交回≤1500字，含测试计数、兼容矩阵逐项证据、未覆盖项。

#### 053R 续审：负合同夹具与完成探针（同一公开合同）

- 首轮未交卷：1 红且 P22 未做。主代理复跑为 108 passed / 1 failed；失败实际是空 profiles
  先拒，参数化用例又未断言错误内容，不能当成行校验通过。改为 `base._plan()` 的真实有效
  payload 注入非法行，并断言 `attributeMoves[0]` 与相应原因；移除无效的最小夹具，不放宽校验。
- **完成探针补充**：非空 moves 必须在 early `already_applied` 前读取整页 ATTR，逐行核对
  role、内容、可见性和 `to` 中所声明的字段。part 的父级由本页实际 designator 器件解析；
  wire 的父级须属于本页 wires，按该 wire 的 net 找匹配文字。允许用同网的实际父级完成重跑判定
  （宿主可合并线、id 可变），但同一 move 多个候选、不同 move 复用同一 attr、readErrors、
  坐标/姿态不符均不得 already_applied。空 moves 不增加这次读取或报告字段。
- 新钉：文字未到位 → 不得成功/不得 already_applied；全部到位 → already_applied 且零
  `sch.move_attribute` / 零器件导线重写。这里只读，不借完成探针提前执行移动。
- 修正后重跑 053R/054/121c/532/owner 聚焦集，再做 P22。续单最多 35 步/25 分钟，仍不扩范围。

#### 053R P22 载体裁定（不缩实验收）

- 单件 R + 单信号网没有合法 grammar，编译实测四种配置均拒绝，零 bridge 写；原文一颗 R 的
  **载体**不可行，不新增单件 grammar、不手工补线。原始输出 `evidence/534r/p22-compile-failure.md`。
- 改用仓库既有 `divider` 拓扑：两颗同实测 R0603-1k-C21190，VCC(power)=R1.1、
  V3(signal)=R1.2+R2.1、GND(gnd)=R2.2；`grammarRef=voltage-divider`，V3=output。
  本决定替代本节前面 P22「一颗 R / R 右 pin」的载体描述，其他合同不变。
- 必须先确认 plan 有 net=V3 的 label wire，再附 R1.reference 与该 wire.net 两个 move。
  验收是 **R1.2 与 R2.1 均属于 V3**、该连续 wire 恰一枚可见 Name=V3、文字移动、Line 不变、
  lint/PNG/SVG 目检；这不是减少连通或视觉条件，也不代表 CH343 的 55 脚验收。

#### 053R P22 失败与 P23 重验

- P22=`f5be857b564e7f3c` 已落两 R/线/旗标，但 apply 以 `attribute_move_failed` 停止、未保存，
  无 render/lint，判为实验页。根因是 `primitive_ids` 按实际 designator 键、move 却按 specId 查，
  fake 两者相同而漏测；不得重用 P22 叠加写入。
- 修正只做 `spec_id → 本 plan 的 designator → primitive_ids` 映射，并新增 designator≠specId
  的 apply 钉，断言移动父级是实际 `c-R7`、不是猜测的 `c-R1`。聚焦测试全绿后，先建空 P23，
  `draw plan --page P23` 再附同两行 moves、apply 到 P23；不得在 P22 或任何旧页重放。
- P23 成功才补齐移动后 ATTR、netlist、source、lint、PNG/SVG 与审计。若宿主合线导致 wire 父级
  失效，同样停下取证，不把缺失父级当成可随意选择的标签。

#### 053R P23 图幅失败与 P24 强制条件

- 主代理亲看 P23 并亲跑页级 `draw lint`：文字移动/netlist 虽成功，但内容在图框外，
  **15E/0W/1I**，P23=`11466f39d6ac4507` 改为拒收实验页，上一条“成功”仅指 ATTR 动作。
  原因是 plan 未给真实图幅，落入测试默认负坐标；apply 的 exit0 不是视觉/图幅验收。
- P24 必须新建空页，`draw plan --page <新uuid> --page-box 0,0,1170,825`（当前实测 A4），
  落图前断言所有 part/wire/flag/文本目标在图内。R1 reference 移到本体左侧净空，V3 Name
  移到水平直段上方20，不沿用负坐标页的手写目标。成功后必须跑 `boardwise draw lint`
  （不是 `boardwise lint`）0E，PNG/SVG 由主代理亲看；缺一项仍不算 P22/P23/P24 探针通过。

#### 053R P24 验收与 value 幂等收尾

- 主代理亲看 `evidence/534r/p24.png` 全图与局部：P24=`fa854ea5b0442773`，R11 位号左侧
  净空、V3 单枚且在直线上方、R12/GND 清楚，无文字压线；`draw lint 0E/0W/1I`（L9 仅小探针
  面积提示）。R11/R12 中点两端 V3、两个 move after=to、Line 不变，**能力切片通过**；
  这不是 CH343 整页通过，也不外推 V3/多板/CBB/容器格式。
- 主代理审完成探针发现未覆盖的真实形状：R900 可见 `Name` 是 `={Value}`，不是设计值 `1k`。
  `_draw_attribute_move_problems` 对 role=value 不应把显示公式与设计值比较。收尾仅允许：
  在已解析的实际器件父级下，要求**唯一有坐标且 valueVisible=true 的 Name**，再比 to 字段；
  不猜公式、不读别的器件、不放宽重复候选拒绝。fake 改用 `Name="={Value}"` + part.value=`1k`，
  钉住全部到位可 already_applied、未到位不可 already_applied；其余 reference/net 行为不变。
- 这是一个共享小修，不改 draw 算法。子代理显式 `opencode go/deepseek-v4.1-flash`，最多 12 步/
  12 分钟；跑 053R/054/121c/532/owner 聚焦集与一次针对该行的 cp+sha256 变异。真机 value 移动
  留给下一批显式 textPlacement，不在这批新建页面。

## 7. 053U：版本化 ATTR 可见性与重复网名隐藏

### 公开合同与 negative control

- Type-C 可逆脚需要各自保留 NET 才能合并电气网络，但不需要每个脚都显示同名文字。
  本批只增加“隐藏已确认的一个 ATTR 文字”，**不把导线 net 清空、不删除 ATTR、不跨脚拉线**。
  这也不改 053T 的物理连通去重；页内显示策略是下一批绘制线的职责。
- `sch.move_attribute` 新增可选 `valueVisible`（严格 bool），与 x/y/rotation/alignMode 共用既有
  page/parent/id/expectedKey/expectedValue 守卫，至少一项；仍禁 key/value/keyVisible/字体/任意 JS。
  前后 fresh get 必须含 ValueVisible，缺该读口写前拒绝。未提供 valueVisible 的调用逐字节旧行为。
- `PlanAttributeMove` 增加 `move_version`（缺省 1）与可缺省 `value_visible`。version=1 保持
  x/y/rotation/alignMode；**version=2** 才允许 `to.valueVisible`，且只允许 wire/net，可单独
  构成一次隐藏。旧 plan 无该字段/版本仍 1，序列化和 apply 调用序不变；未知版本、part/ref/value
  的可见性、非 bool、其它可见性键均拒绝。version=2 是显式新合同，不偷偷改写 version=1。
- apply 的隐藏目标仍是父 wire 下唯一 Name=net；找不到/重复不挑。隐藏完成探针不得再要求
  valueVisible=true；应核对该 ATTR `valueVisible=false`、net/父级不变。显示目标仍要求可见。
  version=2 的移动 after/to 必须逐字段一致，失败不保存。缺 API/旧 connector 写器件前拒绝。
- 两消费者：review/edit 旧计划不含 v2，动作/verdict 不变；draw-module 无 moves 或 version=1
  计划保持调用/输出。文件格式、多板、CBB、V3 真机仍**未覆盖**，不称兼容完成。
  negative control：隐藏后宿主 netlist 必须逐字节等价，绝不能用“看不见”冒充“电气断开”。

### P21 垂直切片与验收

- 文件域限 connector move handler及测试、protocol/docs bridge、changeplan/cli 的 v2 必要段、
  053R/Q 相关测试；不改 compiler/readability/drawapply/review/package.json/cases。
- 先离线：v1 旧 roundtrip、v2 net 隐藏、v2 part 拒绝、非 bool 零写、缺 ValueVisible 写前拒绝、
  hidden idempotence、重复候选不挑、原Name/netlist不变。两处变异（bool白名单、hidden完成判定）
  红后 cp+sha256 恢复；connector/目录聚焦测试，不全量。
- 真机只 `test V4` 的 P21=`6f7a271dfc7ec3e0`，R1 同前，允许聚焦 P21 但不写其它页。
  写前重新 list 必须仍见 wire=`826fcdf4abadc39b` 下两枚 Name=V3：中点 `ce37cb4e5d0aff36`
  @ `(370,320)`、末端 `157f86e71e6e601b` @ `(420,300)`。只隐藏末端这一枚（valueVisible=false），
  不移动中点、不再 createNetLabel、不删图元。热更仅当前 test V4 connector；不 bump/release。
  后读必须一枚可见 V3、一枚隐藏 V3，R900.pin2 仍 V3、Line/netlist不变；保存 source/netlist/
  PNG/SVG/审计到 `evidence/534u/`。这是属性能力证据，不是 CH343 成品。
- 一个 coder，显式 `opencode go/deepseek-v4.1-flash`，35 步/25 分钟；临时 `.tmp_534u/`，
  零 git 写/零 rm/零额外线 agent。交回≤1200字含测试计数、真实 before/after、网表/图片/未覆盖项。

### 053U 主代理复验：版本必填与图片结论

- P21 图片已亲看：只剩中点 V3，R900/1kΩ/直线不变；hide_write 的 after=false，source 仅
  valueVisible 变化，netlist 字节相同。R900.pin2 不在本次独立读数中重新断言，只沿用053O记录，
  不拿“器件中心网表读不到”冒充新的逐脚证据。
- `moveVersion` 自 053R 就是**行内必填**。当前 parser 的 `item.get("moveVersion", 1)` 不当放宽
  旧合同，须改回缺失拒绝；`PlanAttributeMove(move_version=1)` 仅是程序构造默认值，输出仍写 1。
  新增缺失版本负例与文档钉，跑053R/doc_claims聚焦，一次该行的cp+sha256变异，不跑全量/真机。
- 执行记录：053U 子代理自报约48步/30分钟，超过35步/25分钟预算，未扩任务范围；本复验
  新派一个显式 `opencode go/deepseek-v4.1-flash` 小批，最多8步/8分钟，不做额外套件或真机。

## 8. 053AD：回归修正与最终集成状态

- **兼容裁决**：053W 的5单位净距只在显式 `textPlacement=native-attr` 时进入
  `readability.check()`；不写该键的旧计划/调用序/判定不变。`_check_flag_body_on_wire`
  仍可被专项审计直接调用。第一次全量的97 failed/13 errors主要来自该无条件启用，
  修正后225项指定回归通过（仅093旧结构钉另修），negative control与变异证据在`evidence/534ad/`。
- **公开合同**：`contracts/cli/v1.json` 已由`.venv/Scripts/python.exe -m tools.cli_contract --write`
  重建，新增 `sch.list_attributes`（read）与 `sch.move_attribute`（write，位姿/可选可见性）。
  无任意JavaScript执行入口，page/parent/id/expectedKey/expectedValue与回读是写前必需。
  540c+093共81项通过，旧render打印函数不被误当成实际门禁。
- **两消费者证据**：旧edit/review计划无新字段/新动作，draw-module无moves保持原调用；
  native的新draw计划才产生ATTR动作。P24/P25验证reference/value/net移动，P21验证隐藏后
  可见名减少而netlist不变，P29验证完整CH343落地。未覆盖V3真机、多板、CBB和三种容器格式，
  不得写成这些维度已完成兼容。
- **真机交付**：P29=`6625ff26bf59d14c`，lint 0E/0W/0I、全工程DRC通过、独立58/58，
  模板证据`evidence/534ab/`，清后证据`evidence/534ac/`。P20–P28由用户既定“新页删旧页”
  授权清理，Board2 P1不变。持久化未关闭重开验证，不能据此发版或宣称真实工程已交付。
- **最终复验**：全量pytest **9213 passed / 25 skipped / 2 failed**，只有既有的pytest槽位ACL与
  MSYS POSIX安装器权限两条环境红，第一次的97+13回归全部消除，未跑第三轮。
  connector **576 passed**+typecheck；dsh-plugin **127 passed / 1 skipped**+typecheck/build+
  draw smoke；Rust **111 passed / 4 ignored**（fmt/clippy/test）；doc-claims **33 passed**。
  这些读数不替代P29视觉验收，也不把未覆盖维度写成兼容完成；本任务没有commit/add/push。

## 9. 543N：persistence 自动网名重编号（集成小批）

### 公开合同与回退

- `core.compare.reconcile_names` 复用既有 membership 匹配与防合并逻辑，新增默认关闭的
  `auto_only` 过滤；只接受**源名与目标名都满足 `core.netdomains.is_auto_net`** 的改名。
  通用 compare/calibration 缺省行为不变，不修改 `compare_models` 的严格网名合同。
- `cli._compare_persistence` 在调用 `compare_models` 前，以 golden=baseline 对 reopened 做
  `reconcile_names(..., auto_only=True)`。自动编号可以变，成员分区不能变；用户命名网改名、
  命名↔自动、拆网、并网、丢脚、改脚仍失败。回退是去掉该调用，缺省 reconcile 不变。
- 真实基线：P38 重开前后 11 器件不变，四个 `$19N…`→`$1N…` 自动网的成员集合逐一相同，
  所有用户命名网相同，几何没有缺失；证据 `evidence/543n/`。不把这次误报写成丢图，也不
  在未修比较器前写 `saved_verified`。

### 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V4 在线 | `test V4` P38 已关闭重开后的真实 netlist/geometry | Board2 P1、ROBOT 不写；P38 分区一致才可验收 |
| V3 在线 | **未覆盖** | 不把 V4 读数写成 V3 宿主兼容 |
| 离线比较 | persistence 与既有 compare/calibration 测试 | 缺省 reconcile、Finding/verdict、CLI 旧退出码不变 |
| `.epro2/.eprj2/.eprj3` | 仅在线 EasyEDA netlist 文本；容器 parser 未改，**未覆盖** | 不声称三种容器持久化兼容完成 |
| 单/多板 | 单工程单页；多板**未覆盖** | 重复 PCB 双审、分歧库串板不在本批改变或宣称验证 |
| 普通器件/CBB | 11 个普通器件；CBB **未覆盖** | 不声称 CBB 持久化语义已支持 |
| 自动→自动且分区相同 | 允许，返回 `saved_verified` | 必须披露这是成员归并，不是网名稳定 |
| 命名网变化 / 命名↔自动 | 拒绝 | 同成员集合也不许冒充名字未变 |
| 自动网拆并、脚移动/丢失 | 拒绝 | negative control 必须红，不得用自动名豁免真实电气差异 |

实施文件域限 `core/compare.py`、`cli.py`、`tests/test_persistence.py` 与必要的
compare 邻域测试。至少两处变异、owner/layer 守卫、两个消费者证据；全量与真机串行。

## 10. 548D3I：宿主随动串联座位的 draw 内部 placement 合同（设计登记，未实施）

### 合同、调用方与回退

548D3A 只读审计证明 `_seat_series_arms` 事后移动两件无法同时约束 base 普通支路与
topology 搜索。完整设计与判据见 `evidence/548D/series-seat-plan.md` 和
`series-seat-plan-criteria.md`。本批登记的是 **draw 内部 placement API**，不是 parser、
DesignModel、CircuitSpec、PresentationSpec、ChangePlan、CLI、DSH 或 Rust 公共合同。

- `PlacementInput` 新增默认空的 series templates；纯数据描述 branch/host/两件 pin 与
  pose、方向及节距来源。`PlacementResult` 可携带默认空的 bound plans，包含两件
  origin/pose、reserved boxes、普通支路 yield 与结构化拒绝。
- topology 的唯一消费者是 `drawcompiler._topology_placement`：普通 seed 后绑定一次，
  所有 restart 固定 pitch；candidate move 后重投影，宿主移动时整臂随动。外国件侵入
  reserved box 是具名 hard cost，返回残留 hard 时由 compiler 转 `layout-unsat`。
- base 的另一消费者在下一小批接入 `_chain_and_shelf_layout`，与 topology 共用 binder。
  两个消费者未共同通过前不得宣称集成完成。不得伪造 engineer `locked_origin`、跑两次
  独立退火、用 soft 权重替代 hard 预留或移动真实 userLock。
- 空 tuple 时不创建计划、不增加 cost term、不改变 seed/move 随机轨迹或结果。回退为
  移除可选字段和投影/消费者适配；任何源码恢复均 cp 备份并核 SHA-256，禁 git 写。

### 兼容矩阵与 negative control

| 维度 | 本批覆盖条件 | 必须不变 / 不得声称 |
|---|---|---|
| base / topology | 各自窄测试后再接 548D 双臂 MCU | 一方的绿不代替另一方；未共同通过不称完成 |
| 未声明 / `[]` | 旧构造器、成本、随机轨迹和 CH34 pinned 不变 | 不能只比最终候选而漏掉搜索轨迹变化 |
| userLocks | 真锁优先，冲突点名拒绝 | 禁止伪造/挪动锁，禁参考坐标 |
| 在线 / 离线 | 仅离线；真机未覆盖 | 不进入548E，不宣称宿主兼容 |
| `.epro2/.eprj2/.eprj3` | parser未改，未覆盖 | 不声称三种容器兼容完成 |
| 单 / 多板 | 单模块离线；多板未覆盖 | 重复PCB双审与分歧库串板均不在本批改变或宣称验证 |
| 普通器件 / CBB | 普通 SymbolProfile；CBB未覆盖 | 不声称CBB几何支持 |
| V3 / V4 | 均不跑真机 | 不以离线读数声称V3/V4宿主兼容 |

第一阶段文件域仅 `engines/placement.py` 和新 placement 窄测试；不得改 drawcompiler、
core 公共合同、CLI/DSH、connector、旧 fixtures 或 package.json。第二阶段才允许按同一
任务书接 base/topology 两个真实消费者。至少验证空输入等价、宿主随动、臂联合 lane、
外国件 hard yield、结构化拒绝；owner/layer 守卫与两线回归按最终批串行运行。

## 11. 548D3G：连接器相邻旗脚的内部 FlagCorridor（内部数据试验，未接生产消费者）

WiFi 的真实最小失败不是 MCU 的 series 通道：J2 同侧 3V3/GND 相邻脚需要不同方向的旗标，
去耦支路与注释占据同一出走空间。单件座位、旗引线形状和统一聚簇均实测无合法候选，见
`evidence/548D/full-page/wifi-ground.md`。21C 已修后布导线跨连续旗引线漏检，不等于 WiFi 通过。
随后 `drawcompiler` 的相邻 power/GND 联合预留让 WiFi 单岛出候选，但这**不是**本节的
placement corridor 集成证明。

本节内部 FlagCorridorTemplate/BoundPlan/ServicePinGap 已有数据与 binder 测试，缺省空时旧行为
不变；没有真实候选生成、base/topology 两个消费者或最终回放。不得把内部 API 测试当成交付。
它仍不修改 CircuitSpec、
PresentationSpec、ChangePlan、CLI/DSH/Rust，也不增加用户坐标或自动功能分岛。输入只能来自
现有绑定关系、SymbolProfile 的引脚/旗形和已有 CompileBudget；缺省空 tuple 时随机轨迹、
成本、几何和 CH34 输出均不变。必须论证 base/topology 同一数据源，不能把 `_flag_pin_lead`
事后失败换名为 placement 成功，也不能用 soft 权重或伪造 userLock 代替 hard 空间约束。

| 维度 | 本批覆盖条件 | 不得声称 / negative control |
|---|---|---|
| 同侧相邻电源/地脚 | WiFi 最小复现，真实盒/文本/旗形 | 相邻不意味可重叠；无空间具名拒绝 |
| 并联去耦支路 | 同宿主、同两端网的现有绑定关系 | 不合并不同信号支路，不改电气分区 |
| base / topology | 同一 corridor 绑定/投影；各测 | 任一方绿不替代另一方；不恢复 series 失败实验 |
| 未声明 / 无该结构 | 默认空；CH34 pinned MATCH | 不得改变已有布局、随机轨迹或旗位策略 |
| userLocks / reach / page | 真锁优先；原 reach、page-box 不变 | 禁伪造锁、放大图幅、加 reach、调硬闸/排名 |
| 在线 / 离线 | 仅离线单页；真机未覆盖 | 不进入548E，不宣称V3/V4宿主兼容 |
| 容器 / 多板 / CBB | parser未改，均未覆盖 | 不宣称 `.epro2/.eprj2/.eprj3`、多板或CBB兼容完成 |

先在 `tasks/548_drawing_capability_ladder.md` 写清字段、绑定者、空间不变量、拒绝、回退和
两个真实消费者，再决定是否实施。若需要公共输入合同或无法证明普通支路/文本与旗引线同看
一份走廊，停止并交最小失败证书。任何实现仍按一个小文件域、聚焦测试、cp+SHA-256变异、
独立逐脚分区与主代理视觉验收串行进行，不真机、不git写、不rm。

**548D3X4D-A2/A3集成裁决（2026-11-10）**：不复用本节corridor解决panel独立支路。其模板硬拒单pin，
只投影调用方已给座且不枚举；本件label corridor被既有障碍表排除，而C1.2的实测阻挡正是本件印字。
placement.FlagReservation同样不含完整lead/文字。当前先后次序冲突由drawcompiler候选联合选择解决，
C1.2由同一SeatFirstPlan驱动一次既有文字重排尝试；均不改placement.py或shared公共合同。若后续确需
移动器件/计价或新增placement字段，必须停止并另按本节集成锁登记，不得夹带进draw算法批。

## 12. 548D3X3C：PanelSeatPlan 的 draw 内部 placement 合同（base/topology已接，最终回放待接）

`PanelSeatTemplate/PanelCell` 与 `BoundPanelSeatPlan` 是 draw 内部 API，不是 CircuitSpec、
DesignModel、ChangePlan、CLI/DSH/Rust 公共合同。输入来自已验证的 panelGroups、普通 SymbolProfile、
真实引脚/旗形与现有 CompileBudget；没有绝对 origin、参考坐标或 userLock。`panel_templates` 与
`panel_plans` 都默认空，空时旧随机轨迹、成本、JSON与CH34不变。

唯一binder按宿主body box和真实part/text/flag预留求bottom网格；其它side拒绝，不做复杂yield。
topology `placement.place`在seed后绑定，panel件不得单独move/swap/turn/repair，宿主每个候选在
evaluate前由同一binder重投影。base在series后、anchor前消费同一模板，anchor后仅translate并复核。
panel件从普通spread/series yield排除，topology spread把panel预留当障碍，spread后重绑。未落座plan
也是hard；外国件侵入按真实相交面积计hard以提供搜索梯度，任何正面积仍拒，不改near/权重/页框。
host pin按真实pose的逃逸方向离开本体，无方向具名拒绝，不默认+x。

自动cell/host侧向与near启发式由显式below和更具体的PanelSeatPlan替代，默认near_limit=300不变；
非panel关系不变。compiler与check_grammar共用 `_with_panel_groups`，错误位置仍失败。

| 维度 | 当前证据 | 必须不变 / 未覆盖 |
| --- | --- | --- |
| base / topology | 真实2×2、逐候选投影、move排除、anchor稳定、spread后重绑 | 最终route/text/flag未接，不宣称整图或整页 |
| 未声明 / [] | 空字段不进入binder/cost/move，旧轨迹与JSON不变 | 不得改变CH34或既有轻量对象 |
| userLocks / foreign | 锁、外国侵入、无方向pin具名拒绝 | 禁伪造/移动锁、参考坐标或默认逃逸方向 |
| 默认near=300 | 具体panel计划替代自动near，不调整阈值 | 禁420、排名/near/page-box调参 |
| 在线/容器/多板/CBB/V3/V4 | 均未覆盖 | 不进入548E，不声称兼容完成 |

主代理组合179条邻域通过后，方向负例与文档/卫生收尾另计。base不消费、未落座plan不计hard两项变异
均先红并cp/hash恢复；spread去预留一次未变红记无效。33C1候选投影/move排除变异此前已闭合。
生产 `drawcompiler.py` = `f1e47b11bce6aa482032fb918d935b299b9b6da505db2a70ba0894ce6b8f7c50`，
`placement.py` = `abc285ef48fecbb4eacbe0630cf84f546e8355ef0a3c2c1f5661320eca234f05`。
最终route/text/flag按任务书§34接同一plan，不新建第二套路由或文字度量。

## 13. 548D3S：ServiceSeatTemplate 的 draw 内部 placement 集成锁（S1通过，S2在途）

34D-B2a/B2b证明draw-only顺序试验不能解决U1左列真实走廊冲突：VSS在两条梯子上仅一合法座，
C1/R1/LED与宿主信号、文字和旗座必须在placement共同预留。合同与兼容矩阵见
`evidence/548D/service-seat-criteria.md`。本批不是parser、DesignModel、CircuitSpec、PresentationSpec、
ChangePlan、CLI/DSH/Rust公共合同；公共panelGroups不扩成单支路。

新增默认空的 `PlacementInput.service_templates` / `PlacementResult.service_plans` 与独立
`ServiceSeatTemplate`。模板复用PanelCell的真实from/to/host pin、pose、text/flag reserve；新增默认空
`PanelCell.flag_lead`只供后续draw回放，空值保持旧panel向下行为。输出复用BoundPanelSeatPlan形状但
**永不进panel_plans**。left/right单cell在本地帧复用bottom求解和cache，宿主平移/换姿重投影，
外国件真实reserve相交具名hard/refusal；普通move/yield不得独立移动服务件。

S1只改 `engines/placement.py` 与新 `tests/test_548d_service_placement.py`：证明left/right单元、宿主随动、
cache key、外国件/锁/非法输入与空模板等价，不接drawcompiler或生产compile。S2才接drawcompiler真实
C1/R1/D1/D2与base/topology两个消费者；S3才接SeatFirstPlan和最终回放。任一阶段不得以binder或placement
绿冒称整图/整页通过。

| 维度 | 必须验证 | negative control / 未覆盖 |
| --- | --- | --- |
| base / topology | S2各自接同一binder并实测 | binder绿不代替两个消费者 |
| 空模板 | 无cost/move/cache/轨迹变化，JSON/digest与CH34不变 | 不只比较最终候选 |
| userLocks / foreign | 真锁、侵入、非法side/token/pose具名拒绝 | 禁伪造锁、参考坐标、soft重叠许可 |
| 默认near/reach/page-box | 全保持 | 禁420、调排名/硬闸、放大图幅 |
| 在线/容器/多板/CBB/V3/V4 | 均未覆盖 | 不进入548E，不声称兼容完成；重复PCB双审/分歧库串板不在本批 |

回退为移除可选字段与消费者适配，源码恢复只用cp备份+SHA-256。S2至少两项独立变异（base不消费、
宿主候选不重投影）先红后恢复；owner/layer守卫与两线回归最终串行，不真机、不git写、不rm。

**S1复验（2026-11-10）**：主代理63 passed、CH34 allMatch=true；from脚同轴缺陷与恒等测试已修复并补
lattice负例，placement=`9be2c565…`。S2实现按任务书§35A：真实服务模板只在显式panelGroups文档生成，
服务件排除panel cells，owner内唯一宿主脚；base/topology共享 `_service_templates` 与binder，service_plans
不混panel_plans。host pose与side出脚不符具名拒绝；普通move/spread/yield排除服务件，外国reserve仍hard。
S2只验placement消费者，不接最终compile/视觉，两项主代理变异通过后才关闭集成。

**S2复审**：首轮65 passed/4 failed，不签收。宿主脚改由既有 `_series_host_candidates` 在owner内唯一
解析，禁符号顺序首脚。四条panel detour/普通foreign-yield旧测试允许在测试内显式隔离ServiceSeat，
原场景/断言/计数不动；不得在生产关闭、改xfail或改成允许拒绝。让位上限由request器件数决定，不新增
魔数预算。全69条、CH34与两项变异补齐后才关闭S2。

**S2关闭与S3边界**：主代理最终70 passed、CH34 MATCH；base不消费与topology候选不重投影两项变异
均先红并cp/hash恢复，见 `evidence/548D/service-seat/mutations.md`。S3只把service模板的文字与固定
flag_lead接入 `_panel_text_map`、`_panel_terminal_seats` 和SeatFirst来源，placement不再改；ordered
原型通过前不接生产compile，任何placement/binder绿都不等于最终三关。

**S3合同纠偏**：`_panel_terminal_seats` 继续panel-only；新增 `_service_terminal_seats` 和
`_seat_first_terminal_seats` 合并并附source，禁止把service net纳入panel_nets。旧seat-first整册以autouse
隔离ServiceSeat以保留原算法场景，新service测试另册覆盖，禁止逐个改期望或xfail。首次接入已由主代理
用S2 cp备份恢复并复验70 passed；后续ordered原型和生产回放仍须各自验收。

## 14. 548D3B5：panel/service联合走廊集成锁（设计批，尚未实施）

`service-seat/led-corridor-verdict.md` 已证明：冻结KEY host channels时，LED普通走线只能长回环，
显式裸名无可见归属，MCU侧短载体的name row/name box也没有共同合法且可读的档。下一缺口不再是
draw-only标签梯子，而是panel/service共享几何。任何 `placement.py` 改动只能在本节边界内串行实施。

文件域限定 `engines/placement.py`、必要的 `engines/drawcompiler.py` 接点与新增B5专测；不改公共
PresentationSpec/CircuitSpec/ChangePlan/CLI/DSH/Rust，不改旧fixtures，不进入548E。先给只读设计：
四键host channel与成对LED支路的有限候选、base/topology同一binder、path-first实际回放和审计。
保持功能岛与automatic，禁止参考坐标、userLocks、功能拆岛、页框/字体/near/reach/排名/穿越价调整。

验收至少包括：空模板无cost/move/cache/轨迹变化；宿主平移/换姿重投影；服务件不被普通move/yield
单独搬走；两条LED各自逐脚连通、无共点/T接/跨座接线；真实compile与逐脚分区、grammar/readability、
CH34 MATCH、默认与派生SVG主代理视觉。base不消费、topology候选不重投影、错误跨seat/跨网接线至少
三类独立变异先红并cp/hash恢复。placement/binder绿不冒称整图或整页通过；未出可读候选就不关闭B4。

## 15. 548D3B7：coreless bank共享drawcompiler集成锁（离线范围已关闭）

岳已裁决KEY、LED可各自独立成岛，§14的同岛联合走廊不再作为当前实施路线；局部多腿版本虽111 passed
但有13交叉，已cp回滚且证据留档，不恢复。当前只修 `grammar/ic_periphery.py` 的共同power回路及
`drawcompiler.py` 的coreless结构识别/free shelf阅读方向，合同见
`evidence/548D/service-seat/coreless-bank-charter.md`。

这不是公共输入schema、placement、CLI/DSH/Rust变更。共同power只绑rail/out/shunt；共同return在
sidePreferences显式left/right时才纵向排，旧GND与缺省top/bottom逐字节不变。文件域限上述两生产文件、
`tests/test_548d_semantic_islands.py` 与对应evidence/spec；禁坐标、userLocks、电路改动、页框/字体/
near/reach/排名/穿越价调参。验收需keys/led独立与三岛page真实候选、逐脚/页闸、CH34 MATCH、两项
独立变异及主代理视觉，不能用module binder绿冒称交付。

**关闭复验（2026-11-11）**：生产 `drawcompiler=95b52424…`、`ic_periphery=7346edba…`、placement未改。
keys/led独立与三岛page真实候选、页闸和逐脚通过；主代理亲看两独立岛PNG通过。邻域514/3、独立复审350/3、
主代理恢复态25 passed；禁用共同power与联合旗桩两项主代理变异分别4红/1红并cp/hash恢复。CH34 pinned不变。
真实MCU整页、强制topology与548E不在本锁范围，未做git写。全量与工具链读数归
`evidence/548D/service-seat/semantic-islands-final.md`，后续整页另开任务，不沿用本锁扩项。

## 16. 548D3C0：MCU 本地供电 / BOOT0 / GND 集成锁（诊断先行）

岳指出当前外框来自 C1/R1 随意落座以及绕既有 GND 旗接线；本批按功能就近落座和局部短支路加旗修复，
不再用长线包三张网。合同见 `evidence/548D/service-seat/mcu-local-readability-charter.md`。C1去耦与
R1下拉继续留在MCU岛，KEY/LED独立岛与右侧标签不在本批。先分别定位座位、导线/旗标的真实生产者，
不得未核实就归咎某个函数。

首选只改 `engines/drawcompiler.py`、新 `tests/test_548d_mcu_local_power.py` 及语义规格的服务构造声明，
`placement.py` 与 `grammar/ic_periphery.py` 先只读；确需扩大文件域须先补数据流、缺省兼容、base/topology
消费者和回退边界。诊断后采用既有 `serviceLayout.pinGap=30` 显式启用服务座位，复用path-first本地终端旗；
不伪造panelGroups，不新增schema。原语义断言不得删改，KEY/LED独立岛须继续过原三关。禁公共schema/CLI/DSH/connector/Rust、参考坐标、userLocks、功能拆岛及页框/字体/near/reach/
排名/穿越价/硬闸调参。现有语法角色与局部旗应直接表达支路，不要求全网一枚旗或旗间连线。

验收须含当前生产MCU及三岛页、逐脚分区、外框消失的结构断言、主代理视觉、CH34与缺省回归、
至少两项独立变异cp/hash恢复。完整四线及既有16红对照后如实交卷，不进入548E、不git写。

**C0第一次实施回滚**：serviceLayout同源开通与path-first虽出候选且GND本地化，但C1的向下终端旗穿BOOT0
宿主行，3V3同件两脚夹VSS仍强制共旗；主代理亲看 `mcu-local/candidate-serviceLayout-mcu.svg` 后拒收，
drawcompiler已cp/hash恢复到95b52424。详见 `mcu-local/route-attempt-3c0.md`，不得把该候选当交付。

## 17. 548D3C1：服务支路联合排序与rails结构分组（串行两个文件域）

第一域只许 `engines/placement.py` 与新 `tests/test_548d_mcu_service_placement.py`：服务座位记录宿主到
from脚的真实直线路径，后续支路的器件体/终端旗预留不得穿它，已座支路预留也不得被后续宿主路径穿过。
印刷文字仍由draw的文字排布、terminal检查及readability硬闸逐页测量，不能因placement不预留文字就删除或放宽；
实测四支路文字可重排，若把暂定文字盒当座位硬墙会无解，这不等于允许最终文字压线。
仅当原绑定顺序发生这些实测冲突时才尝试由终端旗方向决定的联合顺序（向下旗先低行、向上旗先高行），
让靠下支路占近端、上方去耦向外让位；原顺序无冲突则逐字节保持。无合法顺序具名拒绝，不调权重、
坐标、near/reach或锁。空模板与旧service正例保持，base/topology继续共用同一binder。

第二域只许 `engines/drawcompiler.py` 与 `tests/test_548d_mcu_local_power.py`：重接C0的serviceLayout消费者，
并在path-first语义分组中把直线跨度被异网引脚阻断的同件同轨脚拆成各自本地旗；不靠扩大绕行距离共旗，
不改普通页reach。两域都完成后才跑真实MCU/三岛页和邻域，不能把单域测试绿当整图通过。

**C1关闭复验（2026-11-11）**：新增内部 `PlacementInput.service_joint_order=False`，由base/topology的
`_service_layout_page` 同源设置；仅serviceLayout且无panelGroups开启联合座位、host通道、备用旗档、冲突文字
重排与共线压缩。默认False恢复旧panelGroups逐候选轨迹（被拒plan仍占预留），只新增真实host_paths；
CH34 pinned不变。生产 `drawcompiler=fd5eff52…`、`placement=a8aa1d35…`。主代理六文件 **126 passed**、
恢复态25 passed；总开关与联合碰撞两项变异分别9红/3红后cp/hash恢复。主代理亲看最终MCU/三岛SVG，
本地结构通过，右侧标签/真实整页/强制topology/548E不在本锁关闭范围。证据 `mcu-local/final-c1.md`。

## 18. 548D3C2：localSeats显式子开关兼容修复（离线范围已关闭）

C1第一轮全量 **158 failed / 10534 passed / 25 skipped / 22 errors**，远超既有16红，主代理不签收。
根因是把新能力挂在已有serviceLayout对象上，改变旧543/547/548页面；不得以其他agent或环境为由放行。
现新增 `serviceLayout.localSeats: bool=False`：缺省False只保留543B pinGap旧语义，仅True序列化且开启C1
本地服务支路，非布尔/未知键具名拒绝。`_service_seats_stated` 与 `_service_layout_page` 都必须要求该子键，
旧panelGroups逻辑不变。文件域允许 `core/presentationspec.py`、drawcompiler、对应schema/semantic/MCU测试与
文档；冻结语义规格改为 `{"pinGap":30,"localSeats":true}`。先证明旧543/547/548族和CH34 pinned恢复，
再跑六文件与第二轮全量；不许改旧期望消红，不进入548E、不git写。

**关闭复验**：独立schema/geometry审查后的路径、并存校验、弱断言与文档问题已修。主代理19文件
**210 passed**、审查修复8文件 **178 passed**；**岳复验绘制线全量2 failed**；本 agent混合工作区
全量 **10702 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning**，含其他线未提交改动与既有环境项，
不能全归绘制线，不称全绿。Connector 660+typecheck、DSH 137/1+
build、Rust 150/4+fmt/clippy。最终总开关变异6红后cp恢复15 passed，生产
`drawcompiler=48c2c89d…`、`presentationspec=9f72836f…`、`placement=a8aa1d35…`。
证据 `mcu-local/final-c1.md`、`compat-local-seats.md`、`full-final-compare.md`。后续115/116两条
按547S合法拒因演进重钉（`evidence/548D/scene08-baseline-repair.md`），最终全量
**10775 passed / 26 skipped / 1 xfailed / 0 failed / 0 errors**，两条均消失。

## 19. 548D3D-H：宿主脚候选集合与BoundPlan同源回放集成锁（2026-11-12）

岳裁定先统一宿主脚绑定，再做右侧端口列、强制topology三岛与真实整页。根因与验收合同见
`tasks/548_drawing_capability_ladder.md` §41。本锁只允许 `engines/placement.py` 的内部服务模板/
binder/BoundPlan、必要的 `engines/drawcompiler.py` 接点、548D专测和本批证据；不改公共输入schema、
CircuitSpec、ChangePlan、CLI/DSH/connector/Rust，不改其它线工作树文件，不进入548E或git写。

模板保留允许宿主脚集合，binder在当前真实pose/origin上、支路排序与座位之前一次选脚；base/topology及
最终文字/旗标/host path回放消费同一BoundPlan，缺位姿不得退回首脚。显式服务脚不可被同网其它脚替换。
host path起点须审计为选定脚的真实pin tip且属于shared net。默认空模板、旧panelGroups、未开启
localSeats的页面与CH34轨迹不变；新能力仍只属 `serviceLayout.localSeats:true`。

验收必须覆盖同位姿base/topology一致、平移/合法换姿/pin顺序扰动、当前MCU禁止base兜底的真实候选、
逐脚/grammar/readability/视觉和CH34；不能以binder测试代替整图。至少两项独立变异先红并cp+SHA-256恢复。
如果当前MCU强制topology仍失败，交具体首个真实障碍，不能调near/reach/排名/硬闸或退回base冒充完成。

## 20. 548D3D-H3：跨侧宿主脚的内部选侧集成锁（2026-11-12）

H2已关闭15脚MCU的宿主绑定与强制topology（tasks §42最终读数）。真实64脚输入的同一电源网跨左右侧，
需在同一 `placement.py` / `drawcompiler.py` 内部服务模板和binder中增加“阅读侧+脚”的联合选择；
合同见tasks §43。只允许这两生产文件、548D专测与新证据；不改公共PresentationSpec/CircuitSpec/
ChangePlan/CLI/DSH/connector/Rust，不进入真机或git写。

模板不得退回首侧/首脚，显式脚归属仍优先；支路pose/文字随binder选定侧同源生成并进入BoundPlan回放。
所有允许(侧,脚)与既有档位的有限组合都由真实候选数界定，完整旗位/导体判据不放宽。真实64脚全部
VDD/VSS必须被驱动或有本地旗，禁止删脚/隐藏NC/P42坐标/userLocks。旧panelGroups、未开localSeats、
15脚H2与CH34轨迹不变。跨侧负例、真实64脚compile/逐脚/视觉、两项主代理变异与邻域通过后才关闭；
单岛标签桩/P43真机另批。

## 21. 700V–700V3A：move-block v2 单器件旋转集成（离线/fake 已验收）

### 公开合同与回退

- `PlanMove` 默认 v1，旧 JSON 不写 `moveVersion` 或 `to.rotation`，旧字节、pre/post 文案、
  CLI 参数与 fake 调用序不变。v2 行显式 `moveVersion: 2 + to.rotation`，from/to 都是
  LayoutPlan/file 角，仅 0/90/180/270（mod 360），单未镜像普通器件实际旋转，可带 grid 平移。
- 工作单可选 `toRotation`；只有真实旋转允许 `(dx,dy)=(0,0)`。afterInput 必填，空
  `attachmentDecisions` 只允许表示无受影响附件；附件仅 `keep`。镜像、多器件、CBB/netflag、
  `move-with-group`、直接脚附件和受影响线 junction 均拒绝。
- pin/body/text 使用 `core.geometry.transform_point` 绕原点做 file CCW 投影；live 边界用既有
  `editor_pose()` 做 raw↔file 转换。v2 的新脚尖与已规划兄弟路径都进入障碍，最终再查非共享
  端点 T 与 180° 共线；共享 pin/附件 endpoint 和 90° 无结点交叉不拒。
- 无附件 v2 与有 keep 的 v2 都必须有有效 after-proof 才能 apply。回退是不写 toRotation，
  无迁移、无旧计划重写、无 connector/DSH 新面。

### 两个实际消费者与读数

1. **离线 LayoutPlan after-proof**：700V 合同 86 passed；700V2 经主代理补修 vacated-pin 后
   **342 passed in 7.04s**，两项变异（旋转失效、文本审查退化为平移）先红并 cp+SHA 恢复。
2. **fake live plan/apply**：700V3 first-red 21/2，兄弟线阶段 9/15；700V3A 接管冻结后
   **29 passed in 4.90s**，恢复后扩展聚焦 **489 passed in 13.12s**。主代理两项变异：
   新脚尖障碍移除 9 failed/20 passed，最终 T 守卫移除 1 failed/28 passed，均恢复固定 SHA。

证据：`evidence/700v/CHECKPOINT.md`、`evidence/700v2/MAIN-REVIEW.md`、
`evidence/700v3a/MAIN-REVIEW.md`。公开说明见 `docs/draw.md` §move-block v2 与
`docs/draw-agent-assets.md` §2/§6。

### 兼容矩阵与未覆盖

| 维度 | 本批实际覆盖 | 不得声称 |
|---|---|---|
| v1 平移 / v2 旋转 | 旧字节/调用序不变；v2 单件旋转+可选平移 | 多器件 repose、同角伪 v2、隐式升级不支持 |
| file / host 角 | file CCW 与 `editor_pose()` 边界，90/270 负控 | 不把 raw 当 file，不另建角度表 |
| 镜像 / 附件 | 仅未镜像；无附件或 keep | 镜像、move-with-group、直接脚附件、junction 未支持 |
| 离线 / fake live | after-proof 全量重算；fake 写参/回读/保存守卫 | 真机、保存、关闭重开未覆盖 |
| V3 / V4 / connector | 仅 fake 现有 modify_primitive 写口 | 未做真机；V3 停止支持不变；connector 未改 |
| 容器 / 单多板 / CBB | 单页合成几何；普通器件 | `.epro2/.eprj2/.eprj3`、多板、CBB/netflag 未覆盖；重复 PCB 与分歧库行为未改变 |
| P5 / native / 视觉 | 未做 | fake/离线通过不是 P5、发布或视觉通过；带标签的 hard 拒因不得删字放行 |

701A hunt 与 install-skill 的既有 hunk 全部保留。外部并发写入期间的主代理复跑无效，只有用户
确认停止后、外部进程为 0 且 run 前后 SHA 稳定的接管读数计入验收。全量四线、真机、git、发布
均未做。

## 700AI — `boardwise draw preflight`（共享 CLI 集成记录）

- **决定**：preflight 只做只读前置检查，不改 compiler / 布局 / moveblock / drawapply
  算法，不做第二套 builder 或第二套预检器；所有读取复用
  `_draw_live_context` 的部件、`addcomponent.designator_pool`、
  `drawapply.canvas_census`、`pageframe.*`、`_draw_candidate_pages`、
  `_draw_layout_digest`、`sys.identity`、`sys.get_document_source` +
  `parsers.schematic.sheet_attrs_from_text`。
- **命令面**：`commands/draw.py` 新增 `register_preflight_parser`；
  `cli.py` 在 `register_explain_parser` 之后调用，draw 子命令顺序只在尾部增长。
  `DRAW_COMMANDS["preflight"]` 同样置末。既有 `test_540_cli_draw.py` 的冻结列表
  仍写死到 `explain`；按本批文件域未改既有测试，集成时需把 `preflight` 追加到
  `DRAW_PARSER_COMMANDS` 与 `DRAW_REGISTRY_COMMANDS` 末尾（唯一待办）。
- **DSH**：本批不新增 DSH 工具暴露。理由：先在 CLI 验证只读命令、契约与退出码，
  尚未发布；DSH 侧等 CLI 稳定后再评估，不把未验证命令包装成工具。
- **测试**：`tests/test_700ai_draw_preflight.py`（13 例，全 fake）覆盖 A3/A4、
  无图幅、页 box 不匹配、撞名、空白 0/1/多、无连接、错页、layout 误用、焦点
  不一致、new-page 复用提示、nextCommand 仅 ok。未做真机、未跑全量、未改
  connector/daemon。

## 700AJ — preflight 图幅证据接入 compile / plan / apply

- **公开合同**：`draw compile` 与 `draw plan` 新增 `--preflight PATH`，只读
  `boardwise.draw-preflight/1` 的 `ok=true` 报告；writer/reader 共用
  `DRAW_PREFLIGHT_SCHEMA`。报告必须含 pageUuid 与合法 pageBox，显式 `--page-box`
  只能与其一致；`nextCommand` 同时携带报告占位符和实测 box。旧离线显式 box 保留。
- **两个以上消费者**：单 module compile/plan、PageLayoutPlan compile/plan、draw apply
  都走同一 pageframe / live-source 事实。live plan 在 compile/build 前重读目标页，
  A3↔A4 与同尺寸异页具名拒绝；apply 在 unreadable 或手工声明冲突时零写拒绝。
  非默认标题栏角/inset 由 CLI 在 pagecompiler 前具名拒绝，不扩共享预算合同。
- **兼容与回退**：旧命令名、参数顺序、ChangePlan/PageLayoutPlan schema、离线 compile
  与 DSH 工具输入不变；回退是去掉 `--preflight`，回到纯离线显式 box，但不会获得
  live 落图资格。700AJ 明确推翻 533 的“apply 手工 box 可替代 unreadable live”旧合同，
  对应旧测试已改成零写拒绝，不是删宽。
- **DSH**：不新增工具、不改 TS 判断；`test_dsh_plugin_sync.py` 纳入聚焦验收。
- **证据**：`tests/test_700aj_page_size_chain.py`、`evidence/700aj/`。未跑全量四线、
  connector/dsh-plugin/Rust 或真机；这些不得由聚焦绿外推。

## 709B / 709D — 独立原理图页与已放置属性（P2 读回前置）

`load_epru_text` 仍返回 `(text, meta)`，只在目录与 ZIP 识别之后接受恰有一个
`SCH_PAGE` 的独立 `.esch2`，复用目录坐标转换和引脚 ID 规则，不推断工程身份。
`collect_placed_attributes` 按源顺序返回不可变的 `PlacedAttribute`；所属页与器件记录 ID
必须同时匹配，重复属性不合并，文件 y 只转换一次。不改 CLI，也不作绘制决策。

| 离线普通器件 | 兼容基线与反向检查 |
|---|---|
| V3 `.epro2` / V4 工程目录 | 归档仍按 ZIP 读取，包括改名的 ZIP；目录的多页边界和原有 PIN 关联不变 |
| V4 独立页 | 同页单独读与目录内读的引脚、NC、属性坐标一致；无页、双页、仅改后缀均拒绝 |
| 同号组件跨页 | 不能跨页借父记录，容器、导线和引脚的属性不能冒充器件文字 |

用 `tests/test_709b_standalone_esch2.py`、`tests/test_709d_placed_attr_fidelity.py`
核对 `build_schematic_model` 与 `collect_symbol_details` 两个消费者的读数。未覆盖在线、
多板工程、CBB 或宿主落图。回退前先停用依赖这两项接口的读回入口，再撤独立页分支和属性投影，
保留既有归档、目录读取及其他解析改动。

## 068F1 供电角色的同节点判定（2026-12-14）

单独复核 `core/symbolprofile.py` 的 `role_siblings`。旧版把 `VBAT` 和其他名称的 `VIN` 都视作同一节点。补脚时，若双方角色都是 `VIN`，按去除首尾空白并转大写后的名称是否为 `VBAT` 分组。`role_of_pin`、符号文件、序列化、命令参数及显式声明不变。此规则没有推断其他电源域是否独立。

| 离线单板普通器件 | 旧行为 | 预期与反向检查 |
|---|---|---|
| MCU 未写后备脚 | 10 个主网成员扩成 12 个 | 只补同名 VDD，得到 11 个 |
| MCU 单列后备网 | U1.64 被补进两网 | U1.64 只归主网，U1.1 只归后备网 |
| 显式同网、NC、重复 VOUT、专用角色 | 沿用原声明及同节点规则 | 四项保持原义 |

调用方为编译器 `_sibling_members`、计划端 `_role_siblings_of_net` 和可读性 `_role_node_expectations`。`evidence/068f/supply.py` 保留原输入和内存对照。回退时只撤本批 `role_siblings` 的过滤及两个私有辅助，保留并行修改，重新验证三处消费者。聚焦 `tests/test_068f_backup_pin.py`、`tests/test_143f_symbolprofile.py`、`tests/test_owner_rules.py`、`tests/test_layer_rules.py`，其余见 `tasks/draw_lightweight_068.md`。独立排字批不依赖此行为。未覆盖在线、原生工程格式、多板或 CBB。
