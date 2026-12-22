# 068Q2c 主回路铜颈与直流铜损

`pcb power-loop` 已接入工作树。给定供电、回流和采样端点，命令会返回三条路径，并在证据充分时定位主回路全部并列最窄段、估算直流线损。Q1d 的九组合成板中，7 组可定位，5 组可计算损耗。4 组缺证，输出明确保留缺项。

[九组对照](../outputs/review/068q2c/report.html) · [单页 PDF](../outputs/review/068q2c/068Q2c-report.pdf) · [离线包](../outputs/review/068q2c/068Q2c-evidence.zip) · [逐项验收](../evidence/068q2c/ACCEPTANCE.md) · [Q3 开发集](../outputs/review/068q2c/q3-after/report.html)

## 1. 基线与范围

沿用 [Q1d](review_quality_068q1d.md) 的九组输入和原始判定。只读入口独立运行，常规 `review` 和 `checkup` 尚未自动调用。原有 `pcb net-path` 及 Q2b 的可选过孔证据继续可用。没有数据迁移。

3 A、35 µm 下，空载采样线从 8 mil 收至 4 mil，主回路仍为 80 mil、119.695 mW。供电中段和负载端分别收至 20 mil，最窄段从 `feed-neck` 移至 `feed-out`，损耗均为 186.192 mW。回流收至 20 mil 时定位到 `return`，损耗为 332.486 mW。

## 2. 入口与工况

在仓库根目录使用包含本改动的 Boardwise。解压离线包后可按包内 `report.md` 的相对路径运行。

```powershell
.venv/Scripts/boardwise.exe pcb power-loop outputs/review/068q2c/final-1/inputs/nominal.epro2 --conditions outputs/review/068q2c/final-1/inputs/nominal.json
```

```json
{"supply":["J1.1","J2.1"],"sense":["J1.1","TP1.1"],"return":["J3.1","J4.1"],"current_a":3,"sense_current_a":0,"copper_um":35}
```

供电从电源到负载，回流从负载回到电源，采样从同一供电起点分出。三对端点为必填。主电流和铜厚如提供须大于零，采样电流须非负。工况使用 UTF-8 JSON，拒绝重复键、未知字段、布尔值充数和非有限数值。多板时用 `--board TITLE_OR_UUID` 唯一选板。

| 输出与退出码 | 可使用的证据 |
| --- | --- |
| `estimated`，0 | 主回路、独立采样支路、电阻、压降和铜损 |
| `partial`，2 | 查看 `gaps` 和 `paths`。缺电流可保留电阻，缺铜厚可保留几何，未证实供电或回流时不推算整环。缺值不可计作零 |
| 输入被拒，3 | 容器、选板或工况无效，在标准错误给出原因 |
| 命令行用法错误，2 | argparse 显示用法，标准输出没有 `partial` JSON |

输出采用 `boardwise.pcbPowerLoop/1`。在 `source`、`conditions` 和 `assumptions` 核对前提，在 `paths` 查看三条原始查询，在 `loop.segments` 查看网络、层和坐标，在 `loop.narrowest` 查看并列段。`branch` 单列独立采样支路，`dc` 使用 mΩ、mV、mW。

## 3. 计算范围与文件归属

`src/boardwise/core/pcbpower.py` 归 review，复用 `find_net_path` 和铜接触几何。`src/boardwise/pcb_netpath.py` 读取工况、复用选板并输出结果。`src/boardwise/commands/assembly.py` 末尾追加命令和调度。`contracts/module-owners.json`、`contracts/cli/v1.json` 及相应的模块数、命令顺序和帮助测试同步注册。旧解析树除 `pcb` 父帮助新增入口外逐字段相同。

各路要求单层直线、焊盘中心到中心连续。供电和采样必须共用起点与一段干路，在内部节点分叉且不重汇。只有显式 `sense_current_a = 0` 才可分离，公共段只计一次。回流须为独立网络。板外电源和负载按声明闭合。按 20 °C 铜电阻率 1.724 × 10⁻⁸ Ω·m、均匀铜厚和原始中心线长度计算 R = ρ Σ(L/W) / 铜厚，压降为 IR，损耗为 I²R。未计焊盘扩散、接触、温升、器件和板外损耗。

未知分流、旁路、跨网接触、重汇、层叠不明或钻孔端点会阻止完整估算。当前检查范围较保守，板上任何网络出现过孔、铺铜、弧线或无法解释的铜形状，都可能让整个估算停止。`NOT_PROVEN` 仅表示未能证实连通。不能据此判定实际电流、载流安全或整板合格。

## 4. 兼容性与反例

| 范围 | 已验证 | 边界与反例 |
| --- | --- | --- |
| V4 单板 `.epro2` | 合成样本标注 4.1.60，普通单焊盘器件 | 切断供电或回流保留缺口，采样线缩窄不改变主路损耗 |
| 多板 `.eprj3` | 同库两板按标题独立计量 | 漏选、未知标题、重名、重复 PCB 标识、库内容冲突均拒绝。样本板 UUID 为空，未实测按 UUID 成功选板 |
| `.eprj2` | 明确拒绝 | V3、CBB、真实工程与在线行为未验证 |
| 物理接触与缺证 | 空载采样、主路缩窄、缺电流、缺铜厚 | 额外铜段、跨网接触、错误采样起点与未知采样电流不输出完整估算 |

## 5. 验收与复跑

[定向发布清单](../evidence/068q2c/release-targets.txt)共 28 项，L2 `release-fc40296f01` 通过 318 项。四种源码变异分别触发 8、7、1、4 项失败，恢复后 SHA-256 一致，59 个新增用例通过。两次 CLI 复跑各 30 个文件逐字节一致，九个样本的 27 条查询中 25 条连通、2 条未证实。原始对照、命令和校验值见[验收记录](../evidence/068q2c/ACCEPTANCE.md)。

## 6. 交接

Q3 开发集前后各 380 条、28 组，退化、改善、待复核均为 0。该结果只说明既有开发集稳定。留出集保持封存。未运行全量、真机或在线检查，未提交、推送或发布。后续可用 Q1e 跨网最近铜边样本单独验收下一项能力。
