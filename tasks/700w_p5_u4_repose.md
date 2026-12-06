# 700W：P5 U4 90°→0° 单次离线旋转评估

> 状态：**停止 / 未验收**。U4 90°→0° 保持 32 应接脚+2NC 与全部身份，但 after 有
> `wire-through-body`、`wire-on-pin-line`、`name-row-vertical` 三条 hard；主代理重建 SHA 一致
> 并亲看放大图，结论一致。详见 `evidence/700w/MAIN-REVIEW.md`。不改生产、不写 EDA、不扫姿态。

## ① 前因后果

700U 的 U4 `(0,-50)` 平移造成 FB_SENSE↔LED_K 短接，主代理视觉与 after-proof 均判废。
700V–700V3A 已补齐单未镜像器件旋转：v2 合同、pin/body/text 投影、after-proof、fake live、
新脚尖/兄弟路径避让；最终完整聚焦 **615 passed in 23.87s**。用户希望今晚收口当前 P5 主线，
现按预定顺序只评估 U4 90°→0°，使 REF/CATHODE 从同高同侧转为分列并缩短 ANODE 回流。

本批不是 shared 开发，也不是自动拆合岛/姿态搜索。若现有链拒绝或图面仍不可读，保留证据停止，
不换角度、不删位号/网络标签/RCL值/芯片文字，不把 fake 能力写成真实 P5 通过。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；701A 与 install-skill hunk 保留，其它线文件禁触。
- 生产只读：`changeplan.py=1BCA9693…5362`、`moveblock.py=DA9D5AE1…03B59`、
  `agentadjusted.py=94D85497…8BB2`、`cli.py=D1D7A0C2…5246`。
- 只读输入及已核 SHA：
  - `evidence/700q/direction-fix/variant-compile/cand1.layout.json` = `74F1DE6B…CEE`
  - `evidence/700q/main-path-anchor/p5-main-paths.presentation.json` = `69E84EDB…BF3`
  - `evidence/700n/synthetic.circuit.json` = `290F0007…DA09`
  - `evidence/700q/direction-fix/synthetic.profiles.json` = `7C72E165…CAEB`
- 700U 报告与 `.tmp_700u/chain.py` 仅作复用参考；不得改写旧证据或旧输入。700Q candidate
  是局部操作输入，不是质量基准。合成 profile 未数据手册验证，不能用于投板。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700w/**`、`evidence/700w/**`、`.tmp_pt_700w*`。禁止修改任何生产文件、
旧 tests/docs/tasks/fixtures/connector/dsh/700A–V 证据/P5 输入。禁止 git、删除/移动、自动清理、
daemon/bridge/EDA/native 捕获、全量、额外线代理/workflow、recompile-with-locks、姿态梯/路由梯。

## ④ 交付物与验收

1. 生成 `boardwise.agent-adjusted-move/1` 工作单：U4、`dx=dy=0`、`toRotation=0`，附件决定
   `l10 LED_K keep`，afterInput 完整。位号/网络标签/RCL值/芯片文字全部保留。
2. 真实调用 `resolve_group → plan_attachments(to_rotation=0) → plan_wires(to_rotation=0)
   → check_target_free → move_block_plan(moveVersion=2) → build_after_proof → verify_after_proof`。
   从实测 profile 计算 U4 body bbox，不能只给 sheet；pinTips 必须与 before 的 file 90° 一致。
3. 交付 plan/proof/result/pin-audit、before/after 整页和 feedback 放大 SVG/PNG、REPORT.md。记录：
   - 32 应接脚+2NC，missing/extra/unwired/wiredNc 全空，分区/名字/岛戳/wired 状态；
   - hard/soft-floor、文本离线、180°、未声明T、穿体/压脚线/文字重叠、页框/标题栏；
   - U4 三脚、FB_SENSE/LED_K/SEC_GND 路径、交叉/共线/长度变化。
4. 任一硬条件失败只能交诊断/停止；proof ok 也只是机器候选，主代理还需亲看反馈放大图。
   native art 未完整前 visual=unverified，不能 apply 或称 P5 交付。
5. 两个负控用副本：proof 篡改必须拒绝；目标角/受影响线被改必须被 after 或规划器具名发现。
   正本与输入 SHA 不动，禁止自动清理临时目录。
6. 跑最小相关聚焦：700V3A/V3/V2 + 700U 相关现有测试（如存在）与 doc-claims，独立 basetemp、
   `-n 6 --dist loadfile`，不重跑全量，不拿其它线红项陪跑。
7. 主代理将独立重建 proof、复跑检查并亲看放大图；实施代理不签最终视觉。

## ⑤ 纪律与红线

U4 仍属 feedback；不得改网表/NC/器件归属/页框/keep-out/阈值/文字可见性，不得删线凑过、
删文字或隐藏必要连接。不得把 90° 无结点交叉误报短接，也不得放过 180° 共线/未声明T。
相同拒因两轮无新证据、需要新算法/其它角度/真机才能继续时立即停止交接。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 25 步或 20 分钟。
交回 ≤1600 字：实际命令→汇总行、proof/pin 读数、负控原文、渲染路径与 SHA、未做项。
超预算或有本批红项只能停止/未验收。主代理负责独立复算与视觉裁决。
