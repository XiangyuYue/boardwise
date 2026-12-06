# 700Y：P5 U4 旋转 0° + 平移 -85 的单次离线评估

> 状态：**停止 / 未验收**。该组合把固定 LED_K 标签留在 U4 本体内，产生穿体、文字重叠与
> 竖排名，softFloor 亦非空。电气 32+2NC 仍一致，但图面不可交付。详见
> `evidence/700y/MAIN-REVIEW.md`。不再试其它 delta、不改生产、不写 EDA。

## ① 前因后果

700W 的 U4 90°→0° 保持 32+2NC，但有穿体/压脚线/竖排名。700X/X2/X3 已把旋转件、非移动件和
可测文字盒纳入 v2 障碍；主代理独立复算当前 `review.ok=True`、32+2NC 四空、hard=[]、verify通过，
但 S-09 仍有单线 4 弯（w25/w28，w24=3），交付闸未过。

本批只评估一个有明确几何目标的组合：U4 file 0° 后 `dy=-85`，向 LED_K 固定标签方向移动，
使 LED_K 以水平段为主、缩短 SEC_GND 回流并减少绕线。不得扫其它 delta、删文字、改阈值或扩页框。
若仍不满足 hard+softFloor 或视觉不可读，停止交接。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `moveblock.py=104EA0A3FC71531CE851A9DA17CD700C0D1DC1DC32DA61EDCE8050772586C209`，
  已有 v2 vacated/occupied/sibling/body/lead/text obstacles；只读。
- 700X3 chain SHA `4D3EE1C25C06B725A9FA34E91010A965C4C266FCF6001F803CEFBE19627E8994`，
  700W finish/work-order 生成方式可复用；旧文件禁改。
- 700Q/P5 四份输入 SHA 与 700W 任务书一致，只读；合成 profile 不是 BOM/投板依据。
- 当前 after：proof ok、32+2NC 四空、softFloor 仅 S-09 单线 4 弯，PNG 尚未主代理验收。

## ③ 文件域与禁触清单

只能新增/修改 `.tmp_700y/**`、`evidence/700y/**`、`.tmp_pt_700y*`。禁止修改生产、旧 tests/docs/
tasks/fixtures/connector/dsh/700A–X3 证据/P5 输入。禁止 git、删除/移动、自动清理、daemon/bridge/
EDA/native、全量、额外线代理/workflow、recompile-with-locks、姿态梯/路由梯/其它 delta。

## ④ 交付物与验收

1. 工作单：U4、`toRotation=0`、`dx=0`、`dy=-85`、`l10 LED_K keep`、完整 afterInput；
   所有位号/网络标签/RCL值/芯片文字保留。PlanMove 为 moveVersion 2、from 90°、to 0°、
   to_at=(1020,305)。
2. 复用 700X3 chain 的实测 text boxes 与 v2 planner，真实执行 plan_attachments/plan_wires/
   check_target_free/move_block_plan/build_after_proof/verify_after_proof。不得手写 after。
3. 交付 plan/proof/result/audit、before/after 整页与 feedback 放大 SVG/PNG、REPORT.md：
   - 32+2NC，missing/extra/unwired/wiredNc 全空，partition/名字/岛戳/wired 状态不变；
   - hard=[]、softFloor=[]（含单线≤2弯）、无180°/未声明T/穿体/压脚线/文本离线/文字穿线/出页；
   - U4 三脚、FB_SENSE/LED_K/SEC_GND 路径、每条线 bends/长度、LED_K 水平承载段。
4. 任一 hard/softFloor 不为空只能交诊断/停止；proof ok 也须主代理放大视觉，native 未完整前
   visual=unverified，不能 apply 或称 P5/发布完成。
5. 两个负控副本：proof 篡改拒绝；目标角/平移或受影响线被改必须被规划/after 具名发现。
6. 跑最小相关聚焦：700X3/X2/X + 700V3A/V3/V2/V + 700W 重放相关测试与 doc-claims，
   独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
7. 主代理独立重建 proof/audit 并亲看 after；实施代理不签最终视觉。

## ⑤ 纪律与红线

U4 仍属 feedback；不得改网表/NC/器件归属/页框/keep-out/阈值/文字可见性，不得删线/删字凑过。
不得把 90° 无结点交叉误报短接，不得放过 180°/T/超过2弯。相同拒因两轮无新证据、需要其它 delta/
新算法/真机才能继续时立即停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：命令→汇总行、proof/audit/bends 读数、负控、渲染路径与 SHA、未做项。
超预算或有本批红项只能停止/未验收。主代理负责独立复算与视觉裁决。
