# 716B — PC817 原生图元复用与 A/B 视觉复核

## 结论

**A（方框）fail，B（同布局原生图元）离线三关通过。** 生产与 716A 布局未改。原生历史捕获不冒充当前真机实测，逻辑隔离不等于安规。

三关分别为：

1. 生产 compile/readability：1 候选，saved finding 0，checker hard/grammar 为空。
2. 逐脚：12/12 已接脚，GND_PRI 与 GND_SEC 不交集，AN 为 R1.2—U1.1 的连续短网。
3. 独立视觉：B 的内部 LED、光敏管、光箭头、支路和交叉项通过；AN 无文字经 S-12 复核不是缺陷。主审另核 S-22。

## 原生来源与图片

- 图元 `evidence/700q/native-art/SMD-4-PC817.r0.m0.svg`，SHA `e29317ae15c977f862e61784490134771364d312037394bf0f7ad4380ec03c95`。
- manifest primitive `edf504493cf779d2`，captured pose 0°未镜像、4 脚，与当前 U1 姿态一致。
- 使用生产 `NativeSymbolArt`/`svgpreview`，未改图元内容。B 图 `candidate-native.png` 中 LED、光敏管和两枚光箭头可辨。
- 输入布局 geometry `0f255c2357ee8113d3f1fb1d5b77d6b3156e4321e8a2df4f037babbe5672fcd6`，与 716A 相同。

## 独立 A/B 盲读与 AN 复核

`blind_reply.txt` 判定 A 因内部图元缺失 fail，B 的内部光耦图元、支路和交叉项 pass，但暂将 AN 无文字列为未决。

随后向复核者提供样式合同与 AN 成员事实。`label-followup.txt` 明确改判：

- AN 仅含 R1.2、U1.1，且两端可连续追踪，无分叉、无交叉；按 S-12，短网优先连续导线，不是每网都必须有文字标签。
- **AN 无文字不应判 fail**，B 不再受 AN 项阻碍。A 的 fail 不变。
- R2.2 仍为 OPT_OUT，不是 AN；长 U 绕行仍有轻度观感影响，逻辑隔离不等于安规。

`label-review.json` 独立证明 AN `label_count=0`、连续段数 1、成员集合正确，以及 R2.2 的 OPT_OUT 组。主审同意该命名判断，不把无标签当断线。

## P44 与主审

- P1：R1.2→U1.1 = 140，R2.2→U1.4 = 130，R3.1→U1.4 = 200。
- P2：GND_PRI、VCC_5V、GND_SEC 各 1 旗。
- P3：AN excess 140，绕行可解释但仍有观感负担。
- P4：225 × 65。

主审实际读取 B，确认 LED、光敏管和两枚箭头清楚，U1.1/U1.2 输入侧与 U1.3/U1.4 输出侧可辨。各脚首段先沿轴线直出，S-22 通过。长 U 不作为断线或交叉，但后续可另批优化。

## 边界与文档

本次只声明该离线候选三关通过，不证明原生编辑器写入、当前宿主重开、爬电、绝缘耐压、真机或其它光耦拓扑。生产未改，未跑全量、真机、bridge、daemon、提交或发布。文档同步 roadmap、TASKMAP、SCHEDULE、handoff、draw-line、draw-agent-assets、docs/draw.md、任务书与 `tests/test_doc_claims.py`。声明钉 `focused-455f21d94e` 为 **102 passed in 4.15s**。
