# 供电与功能联合审查使用说明

以下示例使用当前源码。在仓库根目录激活虚拟环境，运行 `python -m pip install -e .`。首次试用可以直接运行 [README 中的稳压器样例](../README.md#试跑离线供电审查)，无需安装编辑器扩展。

## 审查自己的工程

将 `path/to/design.epro2` 换成未加密的工程备份。`review` 适合快速定位问题，`checkup` 会生成包含各板证据和待确认项的报告。两条命令可以单独运行。复查时换一个输出目录以保留上轮结果。

```powershell
New-Item -ItemType Directory -Path outputs/review/demo -Force
boardwise review path/to/design.epro2 --json outputs/review/demo/review.json --md outputs/review/demo/review.md
boardwise checkup --file path/to/design.epro2 --out outputs/review/demo/checkup
```

有供电证据时，`review` 的 Markdown 和 `checkup` 的 `report.md` 可显示结果。`checkup` 的 `report.json` 以 `power_paths.boards[]` 记录各板。多板工程没有保险丝、多入口声明或 `Boardwise.` 属性时，轻量 `review --json` 可能省略自动推导的供电段，完整数据请看 `checkup`。缺少供电端点、相关声明和可报告证据的纯信号页可能没有该段。这种情况要单独核对功能和接口。

## 如何区分报错和待确认项

以仓库里的 `reviewsets/injected/ldo-no-headroom.epro2` 为例，打开 `checkup` 生成的 `report.json`。

| 先看哪里 | 这个样例显示什么 | 工程师接下来核对什么 |
|---|---|---|
| `findings[]` | `path-ldo-dropout` 报告 U5 输入输出压差为 0 mV，低于所需的 400 mV | 对照原理图核实 U5 输入脚和输出脚为何都接到 VCC |
| `power_paths.boards[].paths` | U5.5 到 U1.16 有通路 | 查看这条通路上有哪些串接件，以及单件开路会影响哪些负载 |
| `power_paths.boards[].questions` | U1.16 的工作模式还不能唯一确定 | 核对实物接线和手册，确认后再填 `Boardwise.SupplyMode` |

这里两条命令都因发现 ERROR 返回 `1`。报告可以同时存在未完成项。若没有 ERROR 但审查不完整，退出码为 `3`。即使返回 `0`，也要查看 `completion.verdict` 和待确认项。供电分析本身只提供证据，不单独改变规则结论。

KiCad 解析器修正了 `PWR_FLAG` 跨网合并、同页多单元封装误判重号、原生 DNP 与供电脚类型丢失，原有规则可能因此改变发现和退出结果。详见[解析与回归记录](l4_m9_regression.md)。单页结果不能外推到整个分层工程。

## 如何补充已知工况

已有网表不需要添加属性才能读取识别结果。下表的属性用于补充已确认的工况，填入对应器件的自定义属性，每个键都以 `Boardwise.` 开头。缺值留空。填 `0Ω` 表示明确按零铜阻假设计算。

| 对象 | 属性与示例 | 含义 |
|---|---|---|
| 入口 | `SupplyVoltage=5V`、`CurrentLimit=1A`、`CopperResistance=20mΩ` | 入口端电压、允许持续电流和入口铜段电阻。串接件另给 `SeriesResistance` 与下一铜段电阻 |
| 直连或串联 PCB | 在入口给 `CopperThickness=35um` | 仅在供电和地都能证明为无分支串联回路时由原始走线算铜阻。入口承担首段及回流，串接件承担其出线。手工几何另给 `CopperLength` 和 `CopperWidth`，不得和铜阻同时声明 |
| 负载 | `LoadCurrent=200mA`、`PeakCurrent=400mA`、`MinVoltage=3V`、`MaxVoltage=3.6V` | 正常与最大恒流需求、负载端允许电压。多供电脚不均摊。货架的多模式工作范围须匹配 `SupplyMode` |
| 转换器 | `Converter=LDO`、`QuiescentCurrent=1mA`、`Dropout=200mV` | 同一器件的 `SupplyVoltage` 与 `CurrentLimit` 用于输出，`MinVoltage` 与 `MaxVoltage` 用于输入。LDO 的静态电流应取对应工作点的接地电流 |
| 降压或升压 | `Converter=Buck` 或 `Converter=Boost`、`Efficiency=90%` | 总效率包含静态损耗。仅适用于已确认的输入、输出和负载工况。开关节点 SW 不能当作稳压输出 |
| 热预算 | `PowerLimit=500mW`、`ThermalResistance=100°C/W`、`AmbientTemperature=40°C`、`MaxJunctionTemperature=125°C` | 热阻应适用于实际板况。结温按环境温度加耗散功率乘热阻估算，未做瞬态热仿真 |
| 功能 | `Function=sensor` | 允许 `mcu`、`communication`、`sensor`、`driver`、`protection`、`regulator`、`connector`。也可用 `checkup` 已加载的意图合同 `blocks`。器件独立识别后才核对声明 |
| 启动 | 入口或转换器 `ReadyTime=1ms`，负载 `StartupCurrent=600mA`、`RequiredBy=2ms` | 逐级累加就绪时长，负载同时启动。没有声明启动电流的负载不会套用正常电流或峰值 |
| 切换 | 各入口 `Source=on`、`NextSource=disconnected` 等 | 可选 `on`、`off`、`disconnected`。`off` 仍接在电路中。先断后接检查断供，先接后断检查重叠与回供 |
| 保持 | 负载 `HoldCapacitance=100uF`、`TransferGap=40us`、`HoldIsolated=yes` | 仅在确认储能隔离且该负载独享有效电容时使用。理想保持上界为 C × (断开前负载电压 − 最低电压) ÷ 最大需求。正余量仍需核实偏压降容、ESR、反灌与实际波形 |

## 如何复核

1. 先按 `boardUuid` 和引脚看 `sources`、`loads`、`paths`，再核对 `demand_evidence` 中缺少的电流上界。未证角色不算明确入口或负载。`budget.evidence` 含已取用的型号、脚号、工况、手册引用及冲突处理。手册快照指纹只适用于所列版本。
2. `pcb.paths` 保留供电和回流见证，普通见证上最窄走线不代表整网瓶颈。多个地脚仅列可核对的组合。涉及填充、过孔、其它并联铜或接触不明的回路不自动赋予串联铜阻。
3. `budget.regions` 分区计算。`conversion.cases.before` 独立迭代跨级输入，先查看 `gaps`，再查看每级的 `input_a`、`loss_w` 和 `junction_margin_c`。最大工况是同时达到峰值的压力测试。负压差或越界时的数值是稳压所需条件。
4. `modules.devices` 给出识别和声明的独立依据，`signals` 列出共网端点。`events.cases` 分开记录启动、切换、单件开路及其下游影响。`lost` 表示模型中的供电通路中断，储能可能维持一段时间。`risk` 表示存在越界，`unknown` 需补证。实际电流、保护动作、上电顺序和温升仍需测量。
5. 固定 USB-C 受电端需核实 VBUS、地和两个各自通过 5.1 kΩ 下拉的 CC 脚。识别成功仍需另查供电能力。Qwiic 串接口要核实实际主机，稳压轨外送接口要确认能量方向。只看到电源网名时请保留候选。

## M9 后续增量

- `modules.signal_ports` 给出 KiCad 接口触点、网络和一个可核对的对端。无供电端点的纯信号页也可显示接线。装配不明、测试点或孤立单针不能凭符号取得单针接口确认。驱动功能不能证明电机已经接入。
- `loads` 中的指示 LED 需要有明确的接地阴极和经单个限流电阻连接已证电源的阳极。这个负载证据不能确定 LED 是否点亮。`modules.devices` 可用双管与输出电感的接线确认 TPS40305 的降压控制功能，开关节点不因此成为供电入口。
- `budget.evidence` 中 `decision=reference` 只供比对工况。例如 CH340N 工作态的 12 mA 限于 25 °C、V3 与 VCC 同接 3.3 V，且不包含 USB 总线引脚。它不会填充 `PeakCurrent`。TLV9062 需核对负电源脚接地，LM5164 的输入推荐范围不能用于推断输出电压。SN65HVD231 的 1 µA 睡眠上限要求 RS、D 同接 VCC，不能用于正常通信。
- `pcb.paths[].supply[]` 及回流见证里的 `straight_tracks` 列明逐条直线走线的长度、宽度及方块数。它们可能落在分支或多个见证中，不能直接相加。只有整条回路通过几何与身份核对才能估算铜阻。串接器件自身的电阻仍需单独声明。

## 验收状态

**L4 独立验收尚未通过。** 仍缺少足够的独立高风险缺陷标注来核算召回率。工程师复核后，请记录设计版本、板名、位号和引脚，并附上实际工况、预期行为、实测结果或手册页码。把已确认的缺陷、允许的例外和暂时缺证的项目分开记录。已用于修复的案例只计入回归。

仓库内可查阅[独立复验协议](l4_m9.md)、[补测说明](l4_supplement.md)和[修复记录](l4_next_followup.md)。首次评分、复跑记录和外部样本保存在本地，未随源码分发。保留了本轮产物的工作区可以打开 `outputs/review/l4_next/index.html` 和 `outputs/review/l4_next/acceptance.md`。

## 维护者复跑 M9 验收

先核实当前代码与首次冻结清单。复跑时用新目录，保留首次结果。M9 标注和外部样本只在本机隔离目录中使用。历史回放输入和盲测样本分开。新目录须为空且尚未创建。

```powershell
$env:PYTHONUTF8='1'
$env:BOARDWISE_RUST_REVIEW='off'
$env:BOARDWISE_NO_AUTO_DAEMON='1'
& .venv/Scripts/python.exe -B tools/review_l4_acceptance.py freeze evidence/l4_review/recheck
& .venv/Scripts/python.exe -B tools/review_l4_acceptance.py replay evidence/l4_review/recheck
& .venv/Scripts/python.exe -B tools/review_l4_acceptance.py blind evidence/l4_review/recheck --manifest .tmp_l4_blind/manifest.json
& .venv/Scripts/boardwise.exe review-eval --annotations 'reviewsets/*.json' --split holdout --json evidence/l4_review/recheck/history.json
```

上述命令评估当前版本。首轮和修复后的冻结副本分别在 `.tmp_l4_review/verified-first` 与 `.tmp_l4_review/verified`。补测前工作区的 `islandlayout.py` 已变动，复验在隔离目录中使用了原始字节。不要把副本写回主仓。复跑已封存的补测可在新的 PowerShell 进程中使用以下命令。执行前确认本机仍保有隔离输入和副本。

```powershell
$env:PYTHONUTF8='1'
$env:BOARDWISE_RUST_REVIEW='off'
$env:BOARDWISE_NO_AUTO_DAEMON='1'
$env:PYTHONPATH=(Resolve-Path '.tmp_l4_review/verified/src').Path
& .venv/Scripts/python.exe -B .tmp_l4_review/verified/tools/review_l4_supplement.py evidence/l4_review/recheck-second .tmp_l4_second/manifest.json da7537777656036899a8f5e4c946739e42be2cb0b4fd76d05fdb4f6ae164053d
```

如需复跑首轮或修复后回归，在上例中选对应副本并同时切换 `PYTHONPATH` 与脚本路径。先把相应的 `first/version.json` 或 `post/version.json` 复制到新建目录，调用该副本内的 `tools/review_l4_acceptance.py blind`，传入新目录及首轮 `--manifest` 参数。脚本在开始和结束时均校验版本。重复运行只算回归。原始摘要及判定保存在本机 `outputs/review/l4/acceptance.md`，`outputs/review/l4/index.html` 可查看位号、引脚、判据和来源。
