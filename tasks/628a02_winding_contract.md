# 628A-02-shared：可选绕组合同与 flyback 三读取点

> 状态：shared 集成与主代理验收完成；不自动派生绕组，后续 draw 批另验图形三关。

## ① 前因后果

628A-02 的 P5 证明辅助 rail 名 A15 时被 id 序抢成 bus，aux-D/aux-C/vcc 消失；改名 VCC 又正常。
`85e37db` 的侦察与主代理复算确认：`CircuitSpec` 不记绕组，现有 `_winding_ends` 的
`switch_node in nets` 恒真。推荐可选 `windings` 的 ends+taps 声明，原型使 P5/P5b 仅网名不同、
真板两绕组全等。原型只实际替换了 bus/aux，故本批必须把 secondary 也作为真实消费者验收，
不得照抄“三处已证”。

主代理合同裁决：
- 完全未声明的 transformer 保持今日旧行为（包括已有 `_bus_ownership_note` 披露）。
- 同一件一旦有声明，bus/secondary cold end/aux 全只从声明读取；**不混用启发式**。部分声明若
  不足以形成所求配对，就不产生该读取，不把一半猜测当完整事实。
- 不引入工具生成 winding id，诊断用 `windings[i]`。

## ② 当前树状态

- HEAD `85e37db`；其他线未提交文件禁触，真机后续必须新建独立 test board，当前不真机。
- 开工备份 `.tmp_628a02_impl/before/`：
  - circuitspec.py `55E4EE11D666DD76C9F582C04A2ACC00EAF10A25EFDEC400F7E7FEF2DBBF70A6`
  - flyback.py `B91DBF3A6ED0DCEBECA5408B14971D192A17BDB8C2EE8D4DC90F11C6C9D20592`
  - test_053a_specs.py `09E007236DAD04C4DA14CD29B2179372C4D80E0C6FF7ED07F47EEB2995D3DB66`
  - test_676_flyback_values.py `74675F17D1D8A8A89EB948C03AB53A86ED309C07A417A81E3C493FF075C450D0`
- 原 P5/P5b 与真实 spec 已由主代理独立重放；原 P5 bus=A15，声明原型 bus=HVDC、aux 链齐。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/core/circuitspec.py`；
2. `src/boardwise/engines/grammar/flyback.py`；
3. `tests/test_053a_specs.py`；
4. `tests/test_676_flyback_values.py`（仅声明存在时的 note 新断言，旧未声明断言不放宽）；
5. 新建 `tests/test_628a02_winding_declaration.py`；
6. `docs/draw.md` 的 CircuitSpec 可选 `windings` 合同窄段。

主代理拥有任务书、`.tmp_628a02_impl/`、`evidence/628a02_impl/`。禁止：其他 parser/model/
drawcompiler/pagecompiler/CLI/connector/dsh-plugin/tests/docs、fixtures、TASKMAP/PROGRESS/handoff/
draw-line、真机/git/全量/删除/发布。V4 或其他 importer 一律不得自动合成 windings；不得新建
第二套电路模型、第二套绕组推导器或装饰消费者。

## ④ 交付物与验收

### A. CircuitSpec 合同

顶层可选 `windings`，每项：
```json
{"ends":["T1.P1","T1.P2"],
 "taps":["T1.CT"] ,
 "provenance":"engineer_confirmed",
 "memberProvenance":{"T1.CT":"ai_asserted"}}
```

- `ends` 恰两个不同 `_pin_ref`；taps 可缺省/空/多脚，不能与 ends 相交；同绕组内不得重复。
- 同一项 ends+taps 必须同 part，part 由脚前缀导出，不设 part 键；未知件/跨件拒绝。
- 同一绕组重复声明（至少按同 part+无序 ends 判重）拒绝；共享脚跨不同绕组允许（中心抽头/
  公共端）。脚不在符号、未被网提及、两脚同网均不在本层拒；绕组脚与 nc 冲突必须拒。
- memberProvenance 只能指本绕组 ends/taps；provenance 复用现有三态与 draft，不能新增档位。
- 空列表归一化为省略；只有非空才写 `windings`。省略时规范化 JSON/digest/draft/LayoutPlan source
  hash/几何不变。specVersion 保持 1，旧构建遇新键仍响亮拒绝。
- 不从网名/net-id/class/pin顺序/脚数/件类别推导；绕组不向 nets 添加成员、不参与连接并查集。

### B. flyback 三读取点

- 对完全未声明的 part，bus/secondary/aux 与 note 必须逐行为旧版。
- 对有声明的 part：
  - bus 只能来自“同一声明绕组的一端是 switch_node、另一端是 power 网”；
  - secondary cold end 只能来自声明，`_secondary` 必须验证 rectifier hot 与 sec_gnd 是同一声明
    绕组的两端，不能只靠 tx_nets；
  - aux 只能从声明中排除 bus/vout/pgnd 后的绕组配对，不能再按变压器上任意 power 网猜；
  - 声明不足所求配对时返回空/既有具名失败，**不得回退 id 序或任意 power 网**。
- `_bus_ownership_note` 只有未声明时保留现有“net-id order/no winding boundary”原文；声明后必须
  改说声明配对，不能继续写 no boundary。旧未声明断言不改；声明 note 新断言放在 test_676。
- 不需要给 aux/secondary 编造新角色或新 id，不改变既有公开结果结构。

### C. 先红测试与负控

1. schema：合法 ends+taps/共享脚/部分声明；拒绝 ends≠2、跨件、未知件、重复、 taps∩ends、
   memberProvenance 越界、NC 冲突；draft/roundtrip/空列表省略。
2. P5/P5b 同一声明：bus=HVDC、aux-D=D7、aux-C=C7、vcc 各为自己的 rail，义务形状一致；
   完全不声明时 P5 仍 bus=A15 且 aux 缺，证明兼容。
3. 真板声明 T1.1/T1.3 与 T1.4/T1.6：bindings/constraints/obligations/ok 与未声明全等。
4. 部分声明：只有 primary 时不得用旧 sec_gnd 搜索凑出 reading；只有 primary+secondary 时不得
   用旧 aux 搜索猜第三绕。secondary 读取点的独立负例不可省。
5. 旧 spec 无 windings 的规范化 JSON/digest/notes/几何不变；旧 test_676 未声明 note 不变。

### D. 测试、影响面与变异

- 聚焦：新测试、053a、113 flyback、676、owner/layer、doc claims、必要的 CircuitSpec 派生钉。
- 影响面必须逐项记：net/members、grammar edges、digest/draft、note/markdown、NC；crossView、
  容器、在线、单/多板、CBB、V4派生均**未覆盖**，且不得自动合成。
- 主代理至少三项变异：①无条件写空 windings → 无声明 digest 用例红；②声明时 bus 退回 power/id
  → P5 回 bus=A15；③secondary 不核声明配对或声明不足仍回落 → 部分声明负例红。
  每项 cp 备份→红→cp+SHA 恢复→绿。
- 本批无新页面候选，视觉三关不适用；628A-02-draw 才编译声明化 P5 并做几何/逐脚/视觉。

## ⑤ 纪律与红线

先合同后实现，先红后改；不把部分声明与启发式混用，不自动派生，不删改宽旧断言，不 skip/xfail。
算法与迁移不同批，shared 单独提交；单进程带 timeout，不全量、不真机、不直删。主代理亲审最终 diff、
独立复算 P5/真板/部分声明与三项变异后只提交本批文件；不 push。

## ⑥ 预算与交卷格式

一个实现子代理，40 步或 30 分钟。交回≤2000字：schema、三读取点、前红、命令→真实汇总、
兼容矩阵、变异与 SHA、未覆盖。详细日志 `.tmp_628a02_impl/`；没有真实读数只能交停止。
