# 700AA：P5 U4 旋转平移 + agent 显式反馈路径

> 状态：在途。只评估一个器件组合和一組 wirePaths，不搜索、不改生产、不写 EDA。

## ① 前因后果

700W–700Y 证明单纯旋转/平移与自动 router 不能同时满足电气、S-09 和视觉。700Z 已提供受守卫
`wirePaths`，主代理独立聚焦 **420 passed**，两项变异先红并恢复。现在由 agent 对功能关系与局部
路径负责：U4 转 0° 后 `dx=50,dy=-85`，本体离开固定 LED_K 标签，再用四条显式短线消除绕路。

本批只允许这一組，不扫 delta、不扫路径、不改生产。目标是 proof、32+2NC、S-09 与主代理视觉
共同通过；任何 hard/softFloor 非空或视觉不清即停止。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `moveblock.py=06AB730106ADE4A53BE1DD5C35B2E53A8914132F8C54DAFC9710D939EBBF640A`、
  `agentadjusted.py=1A942CF11FD55D1554B9AE6BAC5CB830024DE1F0C6966CA4478ABE9F5BDE4E86`、
  `cli.py=DD0A92E276FB07433B7E2A11043DD4ADDE22334DF5460F1DB470A58B7D353840` 只读。
- 700Q/P5 输入与 700W 任务书 SHA 一致，只读；合成 profile 不是 BOM/投板依据。
- 700Z 合同与 fake 已验收；700W/X/Y 失败证据只作诊断，不能当质量基准。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700aa/**`、`evidence/700aa/**`、`.tmp_pt_700aa*`。禁止生产、旧 tests/docs/
tasks/fixtures/connector/dsh/700A–Z 证据/P5 输入。禁止 git、删除/移动、自动清理、daemon/bridge/
EDA/native、全量、额外线代理/workflow、recompile-with-locks、姿态/路径梯、其它 delta。

## ④ 交付物与验收

1. 工作单：U4、`toRotation=0`、`dx=50`、`dy=-85`、`l10 LED_K keep`、完整 afterInput；
   PlanMove from (1020,390) 90° → to (1070,305) 0°。所有位号/网络标签/RCL值/芯片文字保留。
2. 唯一允许的 wirePaths（按 before wire id，真实 plan 必须逐点相同）：
   - `w24 FB_SENSE`: `(965,335)→(965,295)→(1015,295)→(1015,310)`，2 弯；
   - `w25 FB_SENSE`: `(1015,310)→(1015,325)→(1065,325)→(1065,335)`，2 弯；
   - `w28 LED_K`: `(1015,300)→(1015,305)→(990,305)`，1 弯且水平段为主；
   - `w23 SEC_GND`: `(1125,305)→(1105,305)→(1105,335)`，1 弯。
   路径意图：w24 从 R7.2 上方绕行到 REF，w25 从 U4 下方到 R8.1，避免 U4/R7/R8 本体与
   LED_K 文字盒；LED_K 从 CATHODE 短接固定标签；SEC_GND 短回 R8.2。
3. 真实调用新 wirePaths planner 与 after-proof，不调用 wire_route 改点。交付 plan/proof/result/audit、
   before/after 整页与 feedback 放大 SVG/PNG、REPORT.md：
   - 32+2NC、missing/extra/unwired/wiredNc 全空、partition/名字/岛戳/wired 不变；
   - hard=[]、softFloor=[]（每线≤2弯）、无180°/T/穿体/压脚线/文本离线/文字穿线/出页；
   - 三脚、各线 bends/长度、LED_K 水平段、固定文本无丢失。
4. 任一 hard/softFloor 不为空或路径被改写只能交诊断/停止；proof ok 仍需主代理视觉，
   native 未完整前 visual=unverified，不能 apply 或称 P5/发布完成。
5. 两个负控副本：proof 篡改拒绝；任一声明路径被改点/目标角或 delta 被改必须由规划/after 具名拒绝。
6. 跑最小相关聚焦：700Z + 700V3A/V3/V2/V + 700W/X3 相关与 doc-claims，独立 basetemp、
   `-n 6 --dist loadfile`，不跑全量。
7. 主代理独立重建 proof/audit 并亲看 after；实施代理不签最终视觉。

## ⑤ 纪律与红线

U4 仍属 feedback；不得改网表/NC/器件归属/页框/keep-out/阈值/文字可见性，不得删线/删字凑过。
不得把 90° 无结点交叉误报短接，不得放过 180°/T/超过2弯。相同拒因两轮无新证据、需要其它 delta/
路径/新算法/真机才能继续时立即停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：命令→汇总行、proof/audit/bends、负控、渲染路径与 SHA、未做项。
超预算或有本批红项只能停止/未验收。主代理负责独立复算与视觉裁决。
