# M3 直流电压、电流和裕量

## 审查线定量合同 v1

`evidence/power_m3/before.json` 中 500 mA 入口带 600 mA 负载，旧报告只给通路。新增 `engines/powerbudget.py`，与 `engines/{powerreview,powersources,review}.py`、`tests/test_power_m3_budget.py` 集成。新增 review 模块仅同步 owner 清单和四个数量断言。CLI 摘要仅在独立接线批追加预算提示。无新声明保持旧输出，不变更规则、级别、放行或退出码。回退按 `evidence/power_m3/before-sha.json` 校验后撤本批增量。

仅取 `Boardwise.` 前缀的显式实例量，严格十进制附单位。单个明确电源未给状态时按工作状态计算并披露假设，多源每个状态必须有证据。输入端 `SupplyVoltage`、`CurrentLimit`，负载 `LoadCurrent`、`PeakCurrent`、`MinVoltage`、`MaxVoltage`，串接件 `SeriesResistance` 和可选 `CurrentLimit`、`PowerLimit`。入口至第一处分支、每个串接件之后至下一处分支，分别在入口与各串接件上声明 `CopperResistance` 或矩形铜 `CopperLength`、`CopperWidth`、`CopperThickness`。每段仅计一次，按实际覆盖的下游负载汇总。无铜数据留缺口。分支节点等电位，外部回流、焊点、温升及动态过程另核。按独立输出检查稳压器，不跨转换级推算输入。多供电脚禁止复用整件电流。

按板、区域、入口状态、单件开路、正常及最大需求分别记录 `boardwise.powerBudget/1`。采用 M2 有向证据，在并联或可能通路、反灌、装配存疑、缺单位或额定值时保留可独立验证的分量和缺口。I 为下游电流和，压降 I×R，损耗 I²×R，电压上下限、电流和功率余量有符号。只对有证据的量判断超限，未供电与缺证分开。禁止把静态计算当作保护动作或实际运行保证。

手算基准采用 5 V、500 mA，入口铜阻 10 mΩ，F1 为 90 mΩ 加 20 mΩ 铜阻，F2 为 150 mΩ 加 50 mΩ 铜阻。U5 取 200/400 mA，U6 取 100/200 mA。正常公共支路 300 mA，U5 得 4.924 V，F1 本体损耗 8.1 mW。最大公共支路 600 mA，电流裕量 -100 mA，U5 得 4.848 V。F2 开路后 U6 独自带载。反例覆盖未知需求、零阻、并联、同名板、未装、入口断开和非法数据。独立结点方程对照、历史差分、隔离变异、双命令和定向 L2 串行。只用离线合成与旧样本，不含真机、全量、打包和发布。

## 独立摘要接线批

仅改 `cli.py` 原有 `protection_review` 选择条件，带有 `summary.budget` 的 review Markdown 首屏提示另核对供电，与 checkup 的供电标题对齐。无预算、无保险丝、无多源的原入口不变。兼容矩阵沿用 `product_scope.md` 中单板、分板、归档和模拟入口维度。重复 PCB 拒绝双审、分歧库拒绝串板、CLI 参数和原图读取为负对照。未实测真机或版本全排列。回退仅移除新增条件。
