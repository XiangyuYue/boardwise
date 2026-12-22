# P108 LCD Candidate: Independent Acceptance

## ① 前因后果

来源是当前用户要求继续完成 LCD 自动原理图，收尾时更新交接并停止。本批只独立验收 P108 候选，不实施修复，也不依赖实现代理的推理。P108 的候选来自 `evidence/548P108/module-presentation-local-seats.json` 与 `candidate-0.json`；原始电路、预算、库分别是 P104 attempt-3、P104 attempt-3、P59。P106/P107 的 0 candidate 只作背景，不作为本结论依据。验收基线为 `docs/draw.md` §Baseline P1–P4 与 `.agents/skills/boardwise-draw/SKILL.md` 的机器闸/视觉闸和逐岛四问。

结论：**未验收，不得写 LCD 完成**。独立重编译复现 1 个候选且 geometry SHA-256 相同；readability 0 hard / grammar 0，逐脚连通 10/10。但 `module_plan(..., keep_names=True)` 在补入 P59 的真实 LCSC 来源映射后仍因 3 条 native label carrier 不合规拒绝。5 条信号线全长 10，而输入 `labelPolicy.stubMin=40`。诊断图显示标签框与承载导线明显分离；C4 的目标姿态没有可用 native art，完整视觉关不能通过。

## ② 当前树状态

工作区 `<local>/boardwise`，branch `main`，HEAD `504e766450453d5a10abef03c6f2263f29d910bf`。混合未提交；本批将源码、原始输入、候选、既有文档/测试/evidence 全部视作他人内容，只读。开工源码 SHA-256：

| 路径 | SHA-256 |
|---|---|
| `src/boardwise/engines/drawcompiler.py` | `25ef2fc17fdf058683d81ecf426c54212acb89afb0bf41331e594cc4950df9c5` |
| `src/boardwise/core/presentationspec.py` | `bb9361913c379d7cadfed217cda7a91add6ff467debaf9a8bb7df64bd981a53c` |
| `src/boardwise/engines/placement.py` | `af5413f991b3c289b8ec81f1e09b888af8640c94c413a66d1ae6aee4be617b2b` |

本批唯一新写域是 `evidence/548P108-independent/` 和 `.tmp_548p108_independent/`。独立读取的 15 个输入/源码路径末次 SHA-256 与开工一致，见 [final-input-source-sha256.json](final-input-source-sha256.json)。

## ③ 文件域与禁触清单

只允许新建 `.tmp_548p108_independent/` 与 `evidence/548P108-independent/` 内文件。本批未改任何生产源码、原始输入、候选、测试、文档、任务书、PROGRESS、handoff、draw-line、fixtures、审查线/shared、原 evidence；未接触 bridge/editor/daemon。没有 Git 写、移动或删除。

## ④ 交付物与验收

输入与相对差异：独立递归比较 P106 `module-presentation-output-left.json` 与 P108 presentation，唯一差异是 `$.serviceLayout.localSeats` 从缺省变为 `true`。原始电路是 2 个器件、10 个引脚、7 个 net、0 个 NC。候选物理分区与源网表完全一致：3V3=`J1.1,C4.1`；GND=`J1.2,J1.7,C4.2`；LCD_SCK=`J1.3`；LCD_SDA=`J1.4`；LCD_RES=`J1.5`；LCD_DC=`J1.6`；LCD_BLK=`J1.8`。独立结果 10/10，逐脚位置、分区、可见 wire 与 net 命名见 [per-pin-independent.json](per-pin-independent.json)；所有导线、旗标、标签、文字与器件原始坐标/属性见 [candidate-inventory.json](candidate-inventory.json)。NC 无项。

实际命令与原始汇总：

```powershell
.venv/Scripts/python.exe .tmp_548p108_independent/audit.py *> evidence/548P108-independent/audit.log
```

`audit.log` 的实测行：

```text
COMPILE: {"seconds": 2.4842341000003216, "ok": true, "candidateCount": 1, "rankedCount": 1, "rejectedCount": 5, "failures": [], "candidateGeometrySha256": ["6ab4013271ccc8d1f7b5a61900cfc9c569464d5181af4adeb9cc20cec1ee9785"], "diskCandidateGeometrySha256": "6ab4013271ccc8d1f7b5a61900cfc9c569464d5181af4adeb9cc20cec1ee9785"}
READABILITY: ok=True hard=0 grammar=0 crossings=0.0 bends=1.0 wire_length=245.0
INDEPENDENT PER-PIN: 10/10; source nets=7; NC=0; ok=True
NEGATIVE CONTROL: 8/10; failed=['C4.1', 'J1.1']; expected red=True
FINAL: 未验收; original input/candidate/source hashes unchanged=True; compileCalls=1; no live actions; no pytest; all sequential in one audit process
```

`LayoutPlan.load(candidate-0.json)` 后复算几何；独立 compile 返回的唯一 candidate geometry hash 与磁盘 `candidate-0.json` 相同。负控只在重新加载的内存 plan 中删除 `J1.1 ↔ C4.1` 这条 3V3 线，独立读网表检查从 10/10 降到 8/10，失败脚恰为 C4.1/J1.1；磁盘候选未变。机器完整复算见 [machine-recomputed.json](machine-recomputed.json)。

原始 `module_plan(..., keep_names=True)` 命令在 0.0008205 秒拒绝：

```text
DrawPlanError: C4 has no LCSC number: the circuit spec states none and no `--lcsc C4=Cxxxxx` was given. A compiled drawing places library devices, and an unverified part is never placed silently (029 §.2)
```

为诊断后续门禁，另调用相同只读函数，并只通过既有参数传入 P59 实测 profile 来源里的 `C4=C14663,J1=C492407`；0.0031946 秒仍被 `543I` 拒绝：LCD_DC、LCD_SCK、LCD_SDA 的标签框不在各自载体上，10 单位载体无法在当前障碍/行模型下合法扩至承载框。完整原文见 [module-plan-lcsc-diagnostic.json](module-plan-lcsc-diagnostic.json)。这映射只用于离线诊断，不写回源输入或候选。

五条信号导线均长 10，输入 stubMin 为 40，候选 label.stubMin 为 10；载体锚点均落在线上，但 label bbox 到自身 wire 的净距为：LCD_BLK 43.5、LCD_DC 102.5、LCD_RES 79、LCD_SCK 79、LCD_SDA 79。逐项 bbox、anchor、导线路径见 [p44-checks-final2.json](p44-checks-final2.json)。P44 读数和判定：

| 项 | 实测与判定 |
|---|---|
| P1 host-pin 功能关系 | C4 origin→J1.1 为 50；C4 origin→J1.2 欧氏距离 50.9902；C4.1→J1.1 同行、wire 路径 30；C4.2→J1.2 路径 80；J1.7→本地 GND 旗路径 30。距离均为诊断量，不设统一门槛。 |
| P2 flag grouping | 3 个旗、0 个电源/地文字标签。3V3 旗连接 J1.1/C4.1；一个本地 GND 旗共享 J1.2/C4.2；J1.7 独立本地 GND 旗；没有整岛母线。 |
| P3 detours/crossings | polyline 总长 245、1 个弯、readability crossings=0；10 条 polyline 的 Manhattan 额外绕行均为 0。视觉失败：5 个 visible name 与自身短载体分离，且 module_plan 明确拒绝 DC/SCK/SDA 的载体关系。 |
| P4 island width/height | 器件 origin 跨度 70×35；profile body、文字、label 与 wire 顶点内容包围盒 `[-179.5,-45.5,82,60]`，宽高 261.5×105.5（不含预览边距和旗形 glyph 尺寸）。跨度只是诊断值；标签横向脱离且 C4 图形不可审，故岛不可放行。 |

渲染与目检：[candidate-diagnostic.png](candidate-diagnostic.png)，SHA-256 `fc0aec47781a106b53f689c2033114229c1669c42703e5414481e4651ec23a8c`；同源 SVG 为 `candidate-diagnostic.svg`。P63 exact pose 提供 J1 `LCD-ST7789-8P r0/mirror=false`；P63/P66 均没有 C4 `C0603-100nF r0/mirror=true`。渲染使用 J1 捕获原生图，只省略 C4 body/pins，不伪造符号桩位；旗、导线和计划文字仍为诊断层。目检四问：①唯一 LCD 岛，J1 是 ST7789 八脚接口，C4 是 3V3 去耦；②五路都向左且长度相等，但标签框不齐并脱离载体；③无跨网穿越，GND 一处转弯，五个标签没有可见连接去向；④连接器引脚自上而下，信号左出、文字水平，文字方向虽一致但与短桩分离。C4 原生姿态缺失，且未给 page_box，不能核完整器件视觉与标题栏安全区，故视觉闸未过。

## ⑤ 纪律与红线

只读验收；没有 live bridge / EDA / Apply；没有源码、输入或 candidate 改动；没有放宽规则/距离/页框；没有进入审查线/shared；没有全量 pytest。单进程顺序重算与渲染。起初一次 module_plan 拒绝缺 LCSC 后，只增加一次有明确来源的离线诊断，不重复编译；总计 compileCalls=1。P108 候选及原始输入/源码哈希核验 unchanged=True。工作区混合状态保留，没有 git 写。

## ⑥ 预算与交卷格式

本批在 40 步/30 分钟上限内结束；子代理数量 0；未并发任务；未发生范围漂移、超长参数或无证据复跑。测试命令就是上面的独立审计脚本，不跑 pytest；实际汇总原文如第④节。负控命令在审计脚本中为内存 `LayoutPlan.load(candidate)` 后移除那条 3V3 segment，再调独立逐脚函数；读数 8/10，C4.1/J1.1 红。所有同步命令返回后退出码为 0；最后的 Windows 进程清单查询因访问限制拒绝读取，不能把它报告为已枚举确认。独立脚本和 sharp 渲染均为前台同步命令，已返回完成，无仍运行的会话。

下一最小动作：修复现有生产链生成的 5 根 native 信号载体，使其满足输入 `stubMin=40` 并让可见标签实际落在自己的载体；保持 10 脚/7 网及现有旗分组。另需为 C4 取得获准的精确姿态原生图后再重新渲染、目检和独立验收。本批不实施这些改动。
