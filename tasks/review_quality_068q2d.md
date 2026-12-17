# 068Q2d 跨网最近铜边与绝缘条件

`pcb net-clearance` 已接入工作树。它分别报告两个网络之间的同层最小间距和平面投影距离。12 组合成板均与 [Q1e](review_quality_068q1e.md) 的预期一致。11 组能定位同层最近点，1 组只有异层投影。

[交互报告](../outputs/review/068q2d/report.html) · [单页 PDF](../outputs/review/068q2d/068Q2d-report.pdf) · [离线包](../outputs/review/068q2d/068Q2d-evidence.zip) · [逐项验收](../evidence/068q2d/ACCEPTANCE.md) · [Q3 开发集](../outputs/review/068q2d/q3-after/report.html)

## 1. 基线与范围

Q1e 在评估脚本中从焊盘几何推导最近点。本批将定位能力接入独立只读命令，复用既有 `net_clearance`、焊盘几何、工况校验、同层间距筛查与 `VoltageSpacing`。常规 `review` 和 `checkup` 没有自动启用这个入口。无需迁移原数据。

`masked_tight` 中，J1.1 在顶层，J3.1 在底层，两者的投影间距为 0。顶层最近焊盘则是 J2.1 与 J4.1，最近点从 `(230, 0)` 到 `(233, 0)`，相距 **3 mil（0.0762 mm）**。`cross_only` 的两网没有共用铜层。同层距离未知，投影仍为 0。

## 2. 运行方法

解压离线包，使用包含本批改动的 Boardwise 在包根目录运行。只要几何读数时，可同时省略 `--conditions` 和 `--safety-gap`。多板用 `--board TITLE_OR_UUID` 唯一指定目标。

```powershell
boardwise pcb net-clearance inputs/nominal.epro2 --net-a HV --net-b LV --conditions inputs/nominal.json --safety-gap inputs/dev.gap.json
```

`--conditions` 接收 UTF-8 JSON。`conditions` 中的四个值决定所需工况是否齐备。`rails` 单独提供各网络的电压，供电压间距规则使用。

```json
{"conditions":{"workingVoltageV":19,"pollutionDegree":2,"insulationType":"基本绝缘","altitudeM":1000},"rails":{"HV":24,"LV":5}}
```

`--safety-gap` 只接受一个有序网络对。下面的 0.127 mm 仅用于合成对照。调用方负责核实条款来源、工况适用性和下限，程序不从工况推定产品所需间距。

```json
{"schema":"boardwise.safetyGap/1","source":"合成对照","groupA":["HV"],"groupB":["LV"],"minimumMm":0.127}
```

## 3. 如何读取结果

`boardwise.pcbNetClearance/1` 的 `same` 和 `projection` 包含焊盘对、最近点、各自铜层、共用层、重叠标记及 mil 和 mm 读数。无法定位时相应字段为 `null`。`measurements` 保留测量内核的原始结果，具体缺口见 `gaps` 和 `missing_conditions`。

| 状态与退出码 | 含义 |
| --- | --- |
| `measured`，0 | 请求的测量证据齐备。即使 `screen.status` 为 `fail` 也可返回 0。 |
| `partial`，2 | 已输出 JSON。可能缺少同层读数、坐标、有效档案记录、工况或电压证据。 |
| 参数用法错误，2 | 参数解析器输出用法提示，无结果 JSON。 |
| 输入拒绝，3 | 命令报告输入问题，例如工况非法、筛查表与所选网络不匹配或无法唯一选板。 |

没有提供表时 `screen.status` 为 `not_requested`。有表但缺工况为 `pending`，无法判定同层间距为 `unknown`。工况齐备时按表给出 `pass` 或 `fail`。电压规则 `ipc` 单独保留原始条目。无告警不代表达到表中下限。

## 4. 实测结果

- 合成表筛查中，7 组低于下限，3 组达到下限，1 组无同层结果，1 组待补绝缘类型。电压规则有 6 组告警、5 组无条目、1 组提示缺轨电压。
- `ipc_equal` 恰为 4 mil，电压规则无条目，仍低于合成表 5 mil。`diagonal` 在两个方向分别相差 4 mil、3 mil，合计 5 mil，恰好达到合成下限。
- 缺绝缘类型时保留 2 mil 读数，暂停表格筛查。缺 HV 轨电压时，电压规则提示缺项，合成表仍可依据单独填写的工况筛查。
- 独立读取板内原始记录，逐一核对 48 个候选焊盘对。两轮交付数据各 40 份，逐字节相同。定向回归 381 项通过，跳过 0 项。Q3 开发集 380 条、28 组均无变化。

## 5. 兼容性与限制

| 范围 | 实测结论 |
| --- | --- |
| V4 `4.1.60` 合成 `.epro2` | 12 组单板命令重放通过，读取器返回空 UUID 时保留 `null`。 |
| 合成 `.eprj3` 目录 | 按标题分别选 PCB1、PCB2，测得 2 和 8 mil。未指定目标、未知或歧义标题、重复板 UUID、封装副本冲突均拒绝。未单独验证成功按 UUID 选板。 |
| 其他容器 | `.eprj2` 拒绝。V3 和 CBB 未验证。 |
| 坐标 | 限身份唯一、单一已知表层、未旋转、无孔的矩形贴片焊盘。支持边缘相接。面积重叠、其他形状、层或引脚身份不明时保留可得读数，省略不可靠坐标。 |

仅覆盖离线合成板的二维几何。不能由这些读数判定实际空气间隙、爬电距离或整机绝缘合格。未读取真实项目、留出集，未运行在线桥接、真机、全量套件或发布流程。

## 6. 交接

[引擎](../src/boardwise/engines/pcbspacing.py)、[适配器](../src/boardwise/pcb_netpath.py)、[核心测试](../tests/test_068q2d_spacing.py)和 [CLI 测试](../tests/test_068q2d_cli.py)均留在混合工作树。合同与任务索引同步更新。未提交、未发布。变异、失败复测和改动边界见[验收记录](../evidence/068q2d/ACCEPTANCE.md)。下一批可沿用 [Q1f](review_quality_068q1f.md) 的逐负载保护路径对照。
