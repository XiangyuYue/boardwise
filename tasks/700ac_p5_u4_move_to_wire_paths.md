# 700AC：P5 U4 旋转平移 + LED_K move-to + 显式路径

> 状态：在途。只评估一个组合，不搜索、不改生产、不写 EDA。

## ① 前因后果

700AA 证明 REF/CATHODE 同 x 使上方竖线进 REF 必然穿过 CATHODE；固定 LED_K 标签又挡住水平路径。
700AB/AB1/AB2 已补齐 netlabel `move-to` 合同、after 与真实 fake apply：42 项全绿，两个主代理变异
（apply 早退、构建漏目标表）均先红并恢复。现在可将 LED_K 从 (990,305) 平移到 (940,305)，
让 REF 水平通过，同时保留网名/id/rotation/电气身份。

本批只评估 U4 `toRotation=0, dx=50, dy=-85`、`l10 move-to=(940,305)` 与固定四条正交路径。
不得搜索、删标签或把 fake 能力当 P5 通过。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `changeplan.py=C20A8A101F5127383D2B590ED1A5F7B372F17527306B4317A0F08A968371139A`、
  `agentadjusted.py` 当前含目标表构建修复、`moveblock.py` 当前含浮点版本与障碍/显式路径、
  `cli.py=9267ED8379010586E35059B4CA498D15E8AA572901226C9545AE4CF4681099B1`。
- 700Z 显式路径与 700AB2 fake apply 已验收；700AA 失败现场只作诊断。
- 700Q/P5 输入与 700W 任务书 SHA 一致，只读；合成 profile 不是 BOM/投板依据。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700ac/**`、`evidence/700ac/**`、`.tmp_pt_700ac*`。禁止生产、旧 tests/docs/
tasks/fixtures/connector/dsh/700A–AB2 证据/P5 输入。禁止 git、删除/移动、自动清理、daemon/bridge/
EDA/native、全量、额外线代理/workflow、其它 delta/路径/recompile-with-locks。

## ④ 交付物与验收

1. 工作单：U4、`toRotation=0`、`dx=50`、`dy=-85`、`l10 move-to`、
   `attachmentTargets={"l10":[940,305]}`、完整 afterInput。PlanMove from (1020,390) 90° →
   to (1070,305) 0°。所有位号/其它网络标签/RCL值/芯片文字保留。
2. 唯一允许 wirePaths：
   - `w24 FB_SENSE`: `(1015,310)→(965,310)→(965,335)`，1 弯；
   - `w25 FB_SENSE`: `(1015,310)→(1015,325)→(1065,325)→(1065,335)`，2 弯；
   - `w28 LED_K`: `(1015,300)→(1015,305)→(940,305)`，1 弯、水平段为主；
   - `w23 SEC_GND`: `(1125,305)→(1105,305)→(1105,335)`，1 弯。
   w24 从 REF 水平到 R7.2；w25 从 U4 下方到 R8.1；LED_K 水平到新标签，SEC_GND 短回 R8.2。
3. 真实 plan/proof/fake apply 验证：pointsAfter 逐点一致、move-to 行 version 2、label anchor+bbox
   到 (940,305)，proof 全量重算。交付 result/audit、before/after 整页与 feedback 放大 SVG/PNG、
   REPORT.md：
   - 32+2NC、missing/extra/unwired/wiredNc 全空、partition/名字/岛戳/wired 不变；
   - hard=[]、softFloor=[]（每线≤2弯）、无180°/T/穿体/压脚线/文本离线/文字穿线/出页；
   - 三脚、bends/长度、LED_K 水平段、固定文本无丢失。
4. 任一 hard/softFloor 不为空只能交诊断/停止；proof ok 仍需主代理视觉，native 未完整前
   visual=unverified，不能 apply 或称 P5/发布完成。
5. 两个负控副本：proof 篡改拒绝；目标/路径被改点或漏传 attachmentTargets 必须具名拒绝。
6. 跑最小相关聚焦：700AB2/700Z + 700V3A/V3/V2/V + 700W/X3 相关与 doc-claims，
   独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
7. 主代理独立重建 proof/audit 并亲看 after；实施代理不签最终视觉。

## ⑤ 纪律与红线

U4 仍属 feedback；不得改网表/NC/器件归属/页框/keep-out/阈值/文字可见性，不得删线/删字凑过。
不得把 90° 无结点交叉误报短接，不得放过 180°/T/超过2弯。相同拒因两轮无新证据、需要其它 delta/
路径/新算法/真机才能继续时立即停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：命令→汇总行、proof/audit/bends、负控、渲染路径与 SHA、未做项。
超预算或有本批红项只能停止/未验收。主代理负责独立复算与视觉裁决。
