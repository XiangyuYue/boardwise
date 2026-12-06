# 700AD：P5 LED_K 目标与 SEC_GND 路径的单一修正

> 状态：在途。只修正 700AC 点名的文字盒与 U4.3 引脚线，不搜索、不改生产、不写 EDA。

## ① 前因后果

700AC 的电气与 S-09 已通过，但有 3 条 hard：w23 从 U4.3 向左先压自己的引脚线再穿本体；
l10 的文字实际向右延伸约 37.5，目标 940 仍与 w24 的 REF 横线相交。主代理确认不能删文字或放宽。
修正必须同时满足：l10 改到 900，使其文字右缘 <965，离开 REF 横线；w23 从 U4.3 向右经过
现有 SEC_GND 旗，并在同一路径中保留 R8.2，避免 U4.3 的左向 lead 和 U4 本体。

本批只验证这一组 move-to + wirePaths，不扫其它目标/路径。若同网旗文字也形成不可接受 hard，
或无合法 after，停止，不再扩路径。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- 700AC 已证明：move-to v2 与 wirePaths 可真实生成，l10 anchor 正确，32+2NC 四空、S-09 空、
  w24/w25/w28/w23 每线≤2弯；但 3 条 hard 未过。
- 当前生产只读：`changeplan.py=C20A8A10…7139A`、`agentadjusted.py` 当前含目标表构建修复、
  `moveblock.py` 当前含浮点版本与障碍/显式路径、`cli.py=9267ED83…1099B1`。
- 700Q/P5 输入与 700W 任务书 SHA 一致，只读；合成 profile 不是 BOM/投板依据。
- 备份 `.tmp_700ad/baseline/`；700AC 证据不改。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700ad/**`、`evidence/700ad/**`、`.tmp_pt_700ad*`。禁止生产、旧 tests/docs/
tasks/fixtures/connector/dsh/700A–AC 证据/P5 输入。禁止 git、删除/移动、自动清理、daemon/bridge/
EDA/native、全量、额外线代理/workflow、其它目标/路径/recompile-with-locks。

## ④ 交付物与验收

1. 工作单保持 U4 `toRotation=0, dx=50, dy=-85`，仅将 `attachmentTargets` 改为
   `{"l10":[900,305]}`；l10 move-to、网名/id/rotation 不变，其它位号/网络标签/RCL值/芯片文字不动。
2. 唯一允许路径：
   - `w24 FB_SENSE`: `(1015,310)→(965,310)→(965,335)`，1 弯；
   - `w25 FB_SENSE`: `(1015,310)→(1015,325)→(1065,325)→(1065,335)`，2 弯；
   - `w28 LED_K`: `(1015,300)→(1015,305)→(900,305)`，1 弯、水平段为主；
   - `w23 SEC_GND`: `(1125,305)→(1135,305)→(1135,335)→(1105,335)`，2 弯，
     从 U4.3 向右到现有 SEC_GND 旗，再到 R8.2，R8.2 不得丢。
3. 真实 plan/proof/fake apply 验证：pointsAfter 逐点一致、label anchor+bbox 到 (900,305)、
   proof 全量重算。交付 result/audit、before/after 整页与 feedback 放大 SVG/PNG、REPORT.md：
   - 32+2NC、missing/extra/unwired/wiredNc 全空、partition/名字/岛戳/wired 不变；
   - hard=[]、softFloor=[]（每线≤2弯）、无180°/T/穿体/压脚线/文本离线/文字穿线/出页；
   - 三脚、bends/长度、LED_K 水平段、l10 文字右缘与 w24 无交叠。
4. 任一 hard/softFloor 不为空只能交诊断/停止；proof ok 仍需主代理视觉，native 未完整前
   visual=unverified，不能 apply 或称 P5/发布完成。
5. 两个负控副本：proof 篡改拒绝；目标/路径被改点或漏传 attachmentTargets 必须具名拒绝。
6. 跑最小相关聚焦：700AC/AB2/Z + 700V3A/V3/V2/V + 700W/X3 相关与 doc-claims，
   独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
7. 主代理独立重建 proof/audit 并亲看 after；实施代理不签最终视觉。

## ⑤ 纪律与红线

U4 仍属 feedback；不得改网表/NC/器件归属/页框/keep-out/阈值/文字可见性，不得删线/删字凑过。
不得把 90° 无结点交叉误报短接，不得放过 180°/T/超过2弯，不得为了避旗而丢 R8.2。
相同拒因两轮无新证据、需要其它目标/路径/新算法/真机才能继续时立即停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：命令→汇总行、proof/audit/bends、负控、渲染路径与 SHA、未做项。
超预算或有本批红项只能停止/未验收。主代理负责独立复算与视觉裁决。
