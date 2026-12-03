# 628A-02-comp-recon：正式页框 COMP×FB_SENSE 碰撞

> 状态：在途。只读定位，不改生产；修复另批。

## ① 前因后果

G3/`55376d2` 已让 standalone `gndClustering` 生效。无 page_box 时 P5 gnd60 有 2 candidates/0 findings，
但正式 `--page-box 0,0,1170,825` 为 0 candidates/7 variants rejected，首拒是 COMP 标签盒
[233,240.5,266.5,249.5] 被 FB_SENSE 走线穿过，VOUT 另有 attachment 降级。必须查明为何只在
页级出现、导线为何后穿标签，不能靠删字、放宽容差、扩大页框或继续换半径。

## ② 当前树状态

- HEAD `55376d2`；其他线未提交文件禁触，真机后续必须新建独立 test board，本批不真机。
- 对照输入：`.tmp_628a02_draw/p5.*` 与 `.tmp_628a02_gnd/p5-gnd60.presentation.json`。
- 失败日志 `.tmp_628a02_gnd/logs/lead-p5-gnd60-pagebox.log`；无页框对照在同目录 `p5-gnd60/`。
- G2 自由货架与 G3 地网聚簇已各自验收，文法角色 G1 是独立后续项，不夹带本碰撞批。

## ③ 文件域与禁触清单

只读仓库；新写仅本任务书、`.tmp_628a02_comp/`、`evidence/628a02_comp/`。
不得修改 src/tests/blocklib/docs/connector/tasks 其他文件、fixtures、真实工程、真机/git/全量/删除。
不得新造 builder/router/label placer/页锚，不得删 COMP、改文本内容、放宽容差/页框或手摆坐标。

## ④ 交付物与验收

1. 对比模块 standalone 与 page compiler 的实际几何：COMP 在哪一阶段生成、盒坐标谁决定、
   FB_SENSE 在哪一阶段改线，为什么页级会发生而模块级不会。给具体函数/调用序/盒与段。
2. 判断根因类别：标签承载与锚定、支路绕行、功能关系/角色缺失、页级标题栏/keepout 或其他。
   必须回答与 G1 文法角色的关系，但不许借“文法没角色”跳过实际几何证据。
3. 给三种最小处置和预测：分别对 COMP 可读性、FB_SENSE 绕行、VOUT 降级、现有负控的影响；
   推荐唯一后续缺口及先红方式。若需要文法角色，说明角色如何决定标签和导线而不发明坐标。
4. 若无通用修复证据，停止并列出反证，不转 agent-adjusted。

## ⑤ 纪律与红线

语义归属优先；复用现有 build/route/flag/text 链，机器闸与视觉闸不互替。单进程带 timeout，
不真机、不git、不直删。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个只读子代理，最多 40 步或 30 分钟。交回≤2000字：调用序、盒与段、根因分类、三种处置及预测、
推荐唯一缺口和先红方式、证据路径。没有真实几何路径不得转实现。
