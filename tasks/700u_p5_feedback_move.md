# 700U：P5 反馈岛 U4 单次附件感知离线移动

> 状态：停止/未验收。唯一评估 `U4 (dx=0, dy=-50)` 造成 FB_SENSE 与 LED_K 短接，
> after-proof 正确拒绝；主代理独立复算与视觉结论一致。详见 `evidence/700u/MAIN-REVIEW.md`。
> 不扫其它 delta，不写 EDA，不扩生产算法。

## ① 前因后果

700Q 方向校正后的 P5 候选有 1 candidate、32 个应接脚 + 2 NC，missing/extra/unwired/wiredNc
全空，但独立视觉仍拒绝：U4.REF/CATHODE 同侧造成 FB_SENSE×LED_K 交叉，U4.3 的
SEC_GND 为约 195 的长回流，R9/R7 的 VOUT 结点过挤。随后六岛拆分、合并但删除 attachment
均被独立视觉否决；直接裸改 R8 LayoutPlan 还产生短接和未声明 T。

700R–700T 已补齐附件合同、规划、完整 after、after-proof 和受守卫执行，并在 `test V4`
合成页证明 R11 左移 50 的闭环；该成果不是 P5 图面通过。用户 2026-12-03 在进度盘点后明确
“可以，继续”，批准建议的下一步：**只做离线 P5 的一处局部调整**。本批因此只评估 U4
向分压链平移 `(0,-50)`，R7/R8/R9 不动，目标是分离 REF/CATHODE 与原分压干线并缩短
U4.3 回流。若这一形状不能由现有工具安全表达，停止，不回退到自动优化或裸改坐标。

持久目标仍为 paused/disarmed；本批是用户明确继续后的人工小批，不改变目标状态。

## ② 当前树状态

- HEAD `80d31f2`，`main...origin/main [ahead 29]`，混合未提交。其它 src/tests/docs/contracts/
  connector/dsh-plugin/tasks/skills 改动均不属本批，禁止覆盖、恢复或格式化。
- 关键生产 SHA-256：
  - `agentadjusted.py` = `8FF4467F7365B64F303E3D67CFE334CABCBDD535DCBA06DD0398CD703EB36200`
  - `moveblock.py` = `99DF86F3BB837EA485199914AF8D998FDEA05483E6C613F5D9A21262FD963BB8`
  - `cli.py` = `FFE6A44FCA7F3D63004BD41BC20421D10E59AC7401F928F6127159108E48CD42`
- 只读输入及其已核 SHA-256：
  - `evidence/700q/direction-fix/variant-compile/cand1.layout.json` =
    `74F1DE6B758546AC48433F79CC56719FC6A9EF5DB6960339E02B71FA7117ECEE`
  - `evidence/700q/main-path-anchor/p5-main-paths.presentation.json` =
    `69E84EDBA96C53CEEBBE48C0B6E58D9383D583AE070FA9963DAC43D32F73DBF3`
  - `evidence/700n/synthetic.circuit.json` =
    `290F00078622172271966F502EBE2E25BCDC5C9ADB0C12023F1D3CADDEE8DA09`
  - `evidence/700q/direction-fix/synthetic.profiles.json` =
    `7C72E165B2158A485097D2FA04A4D6139ADD1A8912A65C863834DC387076CAEB`
- 700Q candidate 只是局部操作输入，**不是质量基准或交付基线**。真实 profile 的合成选型
  未数据手册验证，不能用于真实设计或投板。

## ③ 文件域与禁触清单

实施代理只能新建/修改：

- `.tmp_700u/**`：探针、复算脚本、日志、备份和变异副本；
- `evidence/700u/**`：工作单、after-input、ChangePlan、after-proof、审查读数、诊断渲染和报告。

本任务书由主代理写入，实施代理不得修改。禁止改任何既有文件，包括生产 src/tests/docs/
contracts/fixtures/connector/dsh-plugin/其它 tasks/skills、700A–T 证据和上述四份 P5 输入。
不得移动或删除任何文件；变异用副本，恢复用 `cp` 并核 SHA。禁止 git 全写、全量 pytest、
daemon、bridge、EDA、apply、保存、native-art 真机捕获、额外代理和 workflow。

不得新增第二套布局器、网表模型、执行器、CLI、DSH 工具或生产测试；不得用
`recompile-with-locks`、自动拆合岛、姿态梯、路由梯、评分器或 delta 扫描替代本次局部评估。

## ④ 交付物与验收

1. 先读取 before 的 U4 三脚、R7/R8/R9、相关导线、LED_K 标签和 SEC_GND 旗，写出单一移动的
   功能理由、空间/信号边界和预期图形结果。只生成 `U4 dx=0,dy=-50` 的
   `boardwise.agent-adjusted-move/1` 工作单；不得换其它器件、姿态或 delta。
2. 用现有模型构造 `boardwise.move-after-input/1`：完整 beforeLayout/circuit/presentation/profiles、
   显式 wire/label/flag 索引、全页 pinTips、pageBox 和 keepouts。offline pageUuid 若需填值，
   plan 与 before 必须一致并明确是离线身份。
3. 必须实际调用现有 `plan_attachments` / `plan_wires` / ChangePlan reader 或等效现有生产入口，
   不得手造 attachmentOps 绕过 T、其它脚和覆盖检查。生成 plan 与 `<stem>.after.json`，再用
   `verify_after_proof` 从 input 全量重算。规划拒绝时保存原始拒因和最小输入，不得补生产算法。
4. 无论成功或拒绝都交付 `result.json` 与 `REPORT.md`；有 after 时另交诊断 SVG/PNG。至少记录：
   - 32 个应接脚 + 2 NC；missing/extra/unwired/wiredNc 全空；
   - 分区、网名、岛戳、wired/unwired 状态；
   - hard/soft-floor、文本离线、180° 共线、未声明 T、穿体、压脚线、文字重叠、页框/标题栏；
   - U4 三脚和受影响线的 before/after 坐标、FB_SENSE×LED_K 是否仍交叉、SEC_GND 路径长度。
   任一硬条件失败只能交诊断/停止，`ok=false` 的 proof 不是候选。
5. 两个负控用**副本**完成：篡改 proof/input/afterLayout 任一项必须被 `verify_after_proof`
   拒绝；从 plan 删除一条受影响 wire op 或制造等价缺线必须被 after 审查具名发现。恢复/保留
   正本 SHA，不用 git restore，不直删副本。
6. 跑受影响的现有聚焦测试（至少 after-proof、move-after、attachment plan、037 moveblock），
   使用独立 `--basetemp=.tmp_pt_700u`、`-n 6 --dist loadfile`，不跑全量。
7. 实施代理只交机器事实和诊断渲染，不给自己签最终视觉。主代理随后独立复算并亲看渲染；
   缺完整 native art 时必须明确 `visual=unverified`，不得宣称 P5 可交付或可 apply。

## ⑤ 纪律与红线

语义归属优先，U4 仍属 feedback；不得改网表、NC、器件归属、页框、阈值、keep-out 或文字可见性。
不得删线凑过、隐藏必要名字、把 90° 无结点交叉当短接，也不得放过 180° 共线或未声明 T。
不得用编译 ok、proof ok 或逐脚全通替代视觉，不得把 diagnostic box preview 当完整 native。
相同拒因两轮无新证据、需要新算法/第二执行器/其它 delta 才能继续时立即停止并交接。
真机写入、native 捕获、git、发布、移动/删除均不在本次“继续”的授权内。

## ⑥ 预算与交卷格式

一个离线实施代理，最多 40 步或 30 分钟，先到先停；交回不超过 2000 字，详细日志落
`.tmp_700u/`。交卷必须包含：实际文件与 SHA、真实规划链、命令→汇总行、32+2 NC 和全部硬闸
读数、两个负控原文、渲染路径、未做项和下一步最小动作。没有 after 或渲染时只能交停止/
未验收，不得写“完成”。主代理必须亲看关键 diff、独立重跑并做视觉裁决。
