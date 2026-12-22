# 审查线资产索引

本文是审查线源码与使用说明的导航，不是另一个器件数据库或规则登记表。生产模块的完整归属以 [`contracts/module-owners.json`](../contracts/module-owners.json) 为准，每个模块恰有一个 owner；边界测试见 [`tests/test_owner_rules.py`](../tests/test_owner_rules.py)。架构层次和依赖方向见 [`architecture.md`](architecture.md#module-owners-and-the-import-guard-540b01-540b1b6)，工程师操作步骤见 [`l4_usage.md`](../tasks/l4_usage.md)。绘制线资产仍归 [`draw-agent-assets.md`](draw-agent-assets.md)，不要把供电审查逻辑复制进绘制清单。

## 代码如何到达报告

| 职责 | 唯一实现入口 | 负责什么与边界 |
|---|---|---|
| 角色与证据发现 | [`discover_power`](../src/boardwise/engines/powerroles.py) | 从一块 `DesignModel` 得出入口、负载、链路、冲突、缺口和控制端。器件名、脚名、网络名只是不同等级的线索；未证引脚、重复位号和未核验类别不得静默升级为确定结论。 |
| 参数化事实 | [`powerfacts.collect`](../src/boardwise/engines/powerfacts.py)、[`l4_usage.md` 的属性表](../tasks/l4_usage.md) | 从受支持的器件事实、逐脚声明和明确的 `Boardwise.*` 属性产生有来源的输入。值为零不是“未声明”，属性遗漏不能由 AI 补猜。只补型号依据时先更新既有货架事实，不需复制新规则。 |
| 通路预算、转换与事件 | [`powerbudget`](../src/boardwise/engines/powerbudget.py)、[`powerconversion`](../src/boardwise/engines/powerconversion.py)、[`powerevents`](../src/boardwise/engines/powerevents.py)、[`powersources`](../src/boardwise/engines/powersources.py) | 分别计算供电分配与余量、转换级、时间事件、入口及反向回供。拓扑、声明、证据等级和算术属于不同问题，不在报告 renderer 中重算。 |
| 模块、控制与 PCB 关联 | [`powermodules`](../src/boardwise/engines/powermodules.py)、[`powerpcb`](../src/boardwise/engines/powerpcb.py)、[`core/pcbpower.py`](../src/boardwise/core/pcbpower.py)、[`core/pcbreturn.py`](../src/boardwise/core/pcbreturn.py) | 前两者把器件与功能/PCB 观察接回供电审查；`core/pcbpower.py` 和 `core/pcbreturn.py` 虽在 `core/`，owner 均为 review，在 shared 几何类型上投影铜路径及回流证据。shared 层不依赖 review。PCB 估计或部分几何不能冒充电气连通、手册规格或板级通过。 |
| 单板与多板组合 | [`power_review`](../src/boardwise/engines/powerreview.py) 的 `_board`、`power_review` | 协调角色、证据、支路及各专用分析器，保留待确认项和覆盖缺口；多板下仍保持板界。这个入口汇总已有结论，不是新一份器件分类表。 |
| 用户报告 | [`review.render_json`](../src/boardwise/engines/review.py)、[`checkup` 报告](../src/boardwise/engines/checkup.py) | review 与 checkup 显示同一供电分析的不同视图。Markdown/checkup 展示逐板证据和待确认项；轻量多板 `review --json` 会按现有契约有条件省略纯自动推导段。请勿以某个输出视图没有 `power_paths` 推断分析未运行。 |
| 类似名称但不同的资产 | [`engines/grammar/power_entry.py`](../src/boardwise/engines/grammar/power_entry.py)、[`reviewfront`](../src/boardwise/engines/reviewfront.py) | `grammar/power_entry.py` 属 draw，生成布局/表达语法，不做供电路径报告；`reviewfront.py` 汇总 checkup 首页提示，也不替代供电模型。所有权以合同文件而非模块名猜测。 |

完整 API 与模型适配约束以各模块当前实现和对应测试为准；此索引仅给常见阅读顺序。角色到报告的主要链是 `review/checkup → powerreview.power_review → powerroles.discover_power + powerfacts/专用分析器 → review/checkup renderer`。PCB 证据只有输入已匹配且覆盖允许时才进入这条链。

## 增补器件或工况时从哪里改

**仅给既有器件补型号资料：**按货架约定核实来源、脚号和工作条件，更新既有 verified facts；由 [`powerfacts` 型号分支和现有回归](../src/boardwise/engines/powerfacts.py) 消费。引用的手册页面、封装与逐脚映射须一起钉住。未核实事实应留缺口，不能用值字符串或相邻器件推断额定能力。

**算法尚不认识新器件或拓扑：**先确定它改变的是脚角色、串联通路、开关/转换、功能接口还是 PCB 回流证据，再在对应的角色/分析模块添加最小规则。为证据充分、缺引脚、装配未知、矛盾声明及相似非目标器件各准备反例。供电角色从 [`test_power_m1_roles.py`](../tests/test_power_m1_roles.py) 与 [`test_power_m1_boundaries.py`](../tests/test_power_m1_boundaries.py) 起步；主路径和待确认项查 [`test_power_m1_paths.py`](../tests/test_power_m1_paths.py)。

**新增工作点、负载变化或时序条件：**只新增其确实描述的 `Boardwise.*` 输入，沿用 [`l4_usage.md`](../tasks/l4_usage.md) 的名字、单位、空缺和零值约定；分别核对预算、转换、控制事件以及反向回供是否需要消费。用对应的 [`budget`](../tests/test_power_m3_budget.py)、[`converter`](../tests/test_power_m6_conversion.py)、[`module`](../tests/test_power_m7_modules.py)、[`event`](../tests/test_power_m8_events.py) 和 [`condition`](../tests/test_power_m10_conditions.py) 测试覆盖边界。不要把一种局部工作点写成全板、所有峰值或任何时刻都成立的能力。

每个改动要沿同一证据路径进入报告，查验 Markdown、JSON、checkup 的问题来源是否一致；已有多板轻量 JSON、严重度、退出码与 `completion.verdict` 行为需有意维护。读数不足时让工程师按报告中的位号、工作模式、资料缺口逐项核实，未核实的候选、预算或功能声明仍待确认。

## 报告阅读与验证入口

- `review` 适合快速查看 finding 与路径摘要；`checkup --file` 还会输出逐板报告、完整供电 JSON、问题来源和完成状态。使用办法、属性例子和工程师应核实的问题见 [`l4_usage.md`](../tasks/l4_usage.md)。
- `ERROR` 表示已观察到问题；待确认项、未审手册、未知工作模式或覆盖不足不是“没有问题”。`review` 返回 0 不等于 checkup 可定稿；退出 3 必须连同 `report.json` 的 `completion.verdict` 解释。模型/规则扫描结果也不代替工程师核实高风险缺陷。
- 日常定向开发先读 [`tools/release_check.py report` 说明及级别](testing-doctrine.md#发布闸)，再由所改资产选点名测试。关键消费链至少涉及 `powerroles`、`powerreview`、`review`/`checkup`；跨 owner 的 core、parser、CLI 改动另服从 [`tasks/shared-platform.md`](../tasks/shared-platform.md) 的集成锁。
- 历史留出与验收结果仍以 [`review-line.md` 任务索引](../tasks/review-line.md) 引用的验收记录为准。**M4–M9 的 L4 未通过**，独立补测只执行 8/14，高风险缺陷召回仍缺独立真值；本索引及普通回归通过都不构成 L4 通过。
