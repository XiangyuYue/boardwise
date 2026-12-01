# 628A-02-recon：绕组分界 shared 合同侦察

> 状态：已完成。主代理复算原 P5 与原型一致；采用可选 ends+taps 合同，部分声明不混用启发式，转 shared 集成批。

## ① 前因后果

628A-02 在辅助 rail 名 `A15` 时把它抢成 bus，aux-D/aux-C/vcc 全消失；同一电路改名 VCC 又正确。
`outputs/hole628/a/REPRO.md` §628A-02 证明现有 `_winding_ends` 只取变压器上的 power 网，
`switch_node in nets` 恒真，没有“哪两个/哪些脚属于同一绕组”的事实。`CircuitSpec` 当前只有
parts/nets/nc/openInterfaces，不能表达绕组分界。岳已批准扩 shared 模型，但要求先合同、后实现，
不在 draw 算法批里夹带。

## ② 当前树状态

- HEAD `1df1618`；696/U-05 各批已提交，真机暂停。其他线未提交改动禁触。
- 原复现脚本 `.tmp_hole628/a/probe_a.py`（p5/p5b）与洞表 `outputs/hole628/a/{REPRO.md,holes.json}`。
- 当前 `core/circuitspec.py` 与 `engines/grammar/flyback.py` 只读；真实 flyback spec 的 SEC_12V 不在 T1 上，
  不能被当作覆盖辅助绕组样例。

## ③ 文件域与禁触清单

只读仓库；新写仅本任务书、`.tmp_628a02/`、`evidence/628a02/recon.md` 及新证据。
不得改 src/tests/connector/docs/tasks 其他文件、fixtures、历史证据、TASKMAP/PROGRESS/handoff/draw-line，
不得真机/daemon/git/删除/全量 pytest/skip/xfail/实现修复。合成输入只放 `.tmp_628a02/`。

## ④ 交付物与验收

1. **原样重放** p5/p5b，记录当前 bus、aux-D/aux-C/vcc 与义务，确认根因仍在；给脚本/hash。
2. 设计可选的绕组声明合同，至少比较三种形态并推荐一种。必须回答：
   - 如何指 part/winding/member pins，是否允许中心抽头/多脚绕组/共享脚；
   - 是否必须两件/两脚（没有依据不得硬限制）、重复/空声明/未知件/未知脚/跨件脚如何拒绝；
   - provenance 与 draft 如何进入，省略时旧文档是否逐字节/哈希/draft/几何不变；
   - top-level key、specVersion、序列化省略规则、声明与 nets 成员矛盾如何处理；
   - 如何禁止由网名、net-id、pin 顺序或 class 自动发明绕组。
3. **两个真实消费者**：明确 flyback bus 配对之外的第二个现有消费者是否真需要该事实；
   没有就诚实写没有，不得为了过集成锁新造装饰消费者。给双消费者等价/negative control 方案。
4. 给 P5 声明化后的最小输入与预测：bus=HVDC、aux-D=D7、aux-C=C7、vcc=A15，p5/p5b 仅网名不同
   不应改变结构；同时给未声明旧输入行为合同（保持旧结果还是具名披露，需证据/兼容性理由）。
5. 给 shared 实现批的文件域、校验/测试矩阵（V3/V4、容器、在线/离线、单/多板、普通/CBB，
   不涉及项写未覆盖）、回退和至少两项因果变异设计。

只交设计证据，不改生产。若合同仍需电气猜测，停止并列出待岳裁问题，不得自行补默认。

## ⑤ 纪律与红线

复用现有 CircuitSpec/PresentationSpec 事实，不新增第二套电路模型；不按网名/顺序猜绕组，
不把两个真实消费者的验证写成装饰性序列化测试。单进程、带 timeout，不全量、不真机、不直删。
同硬拒两轮无新证据即停。

## ⑥ 预算与交卷格式

一个只读子代理，40 步或 30 分钟。交回≤2000字：P5读数、推荐schema及备选、关键校验、
双消费者、未声明兼容、实现/变异计划、证据路径。详细数据 `.tmp_628a02/`、`evidence/628a02/`。
主代理审后才开 shared 实现批。
