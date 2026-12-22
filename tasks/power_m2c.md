# 供电路径审查 · 多电源竞争与切换

接续 [M2b](power_m2b.md)。任务域为审查线的 `engines/powersources.py`、`powerroles.py`、`powerreview.py`、`protection.py` 和 `review.py`，在 `contracts/module-owners.json` 登记新增审查模块。相邻验证包括 `tests/test_power_m2c_sources.py`、M1、M2、068Q2e、双命令、分板、续跑及模块归属。保留原始规则、单源拒判、退出码与放行语义。仅使用离线合成板和归档，不动共享模型、CLI 注册、绘制线、真实工程、版本或交付包。

## 基线与验收范围

[改动前读数](../evidence/power_m2c/baseline.json)显示显式三路入口产生三次单源拒判。多脚 USB 的 VBUS 缺方向，当前只列另外两个入口。原报告缺少入口间回供和切换中间态的判断。

- 沿用 `props`，在电源器件上用 `Boardwise.Source` 声明本工况，`Boardwise.NextSource` 可选。状态为 `on`、`off`、`disconnected`、`unknown`。`off` 仍物理连接。未声明整组时沿用原结果，部分声明时未知项不得默认关闭。仅明确的输入脚和有方向声明的 USB 供电脚能当作确定入口。
- 逐负载区分确认可达、可能可达和无路径，给出每个入口到负载及其他入口的有向证据。逐器件断开，检查仍可达入口及跨入口回供。针对已声明的切换比较先断后接、先接后断和终态，不推定实际时序、优先级、供电能力或分流。
- 防止板间拼接、重复引脚、同源多焊盘、模糊端点、非法工况、未配对触点和超限导致确定性误报。无保险丝的显式工况也要出现在 `review` 和 `checkup` 的离线报告中。运行独立算法、历史差分、变异、定向 L2 和命令实测。

## 2026-12-15 离线验收完成

[交互式报告](../outputs/review/power_m2c/index.html)含十种合成接线与 69 个视图。[验收记录](../outputs/review/power_m2c/acceptance.md)提供输入示例、阅读顺序、可复算命令、盲测对照及局限。模块清单与四个固定数量的归属锚点同步到 189，新增模块归 review。绘制与共享命令测试只更新清单断言。

首轮 22 个失败用例，最终新增 31 个测试。核心批定向 L2 通过 580 项。检查无保险丝样例时识别出正文与中文摘要不一致，按[单独的摘要集成批](power_m2c_summary.md)修复。最终 L2 验证 29 个目标，[676 项通过](../evidence/power_m2c/final-release.json)。独立三入口对照 1,280 块，35 份历史读数与 M2b 相同。随 v0.6.8-rc.1 预发布候选打包；仅覆盖离线审查，未做 L3 全量集成。
