# 068Q1c · 主控供电和必接脚的合成对照

1. **起因与证据**　[上一批](review_quality_068q1b.md)的 U1 缺器件信息，供电域和必接脚均为 `shelf-part-unknown`。内置库里同时声明供电脚和无条件必接脚的条目只找到 CH340G，其必接目标是描述性文字。离线探针 `.tmp_068q1c/probe0.enet` 至 `probe5.enet` 证实，电源域规则读得出 +5V，按合成器件上限 4.0 V 判断超限还需既有 `pwr-domain-vs-range`。正常必接脚的 OK 行没有引脚证据列表，验收须同时核对输入网络和必接目标。
2. **基线**　2026-12-14，主仓 `main`，基点 `b8f875400659ffb3c2ff533c9658519784bcf32b`，开批 112 条混合记录。已复制相关文件并校验 `.tmp_068q1c/hashes.txt`。`outputs/review/068q1c/before` 和 068Q1b 摘要相同，原邻域 300 passed，3 deselected，37.87 秒。
3. **文件域**　新增 `tools/review_quality_068_mcu_cases.py`、`tools/review_quality_068_mcu.py`、`tests/test_068q1c_cases.py` 和 `tests/test_068q1c_mcu.py`。`src/boardwise/engines/review_eval.py` 仅允许把已有可选记录器扩至同时观察三条规则。任务书、068Q 主计划与 `tasks/TASKMAP.md`、`tasks/review-line.md` 更新入口。留存 `.tmp_068q1c/`、`.tmp_pt_068q1c_*`、`outputs/review/068q1c/` 和 `evidence/068q1c/`。
4. **交付与验收**　使用独立合成器件资料、开发标注、公开网表和已有规则。以 3V3 和必接 GND 为正常对照。分别只改电源为 +5V、无来源的 AUX，必接脚为 3V3、悬空，或移除型号。核对同板其他判断、对象、引脚、网络、证据、告警等级及目标。缺资料只认器件级 UNKNOWN。保留原始读数、独立分母和对照差异，重复运行结果确定。至少两处单条件变异须先红，复制还原并比对 SHA-256。
5. **限制**　不修改真实器件库、规则语义、阈值、共享层、CLI、旧样本、旧证据、fixtures、绘制线或版本号。仅离线合成对照，不涉及真实工程、留出集、真机、全量、联网、Git 写、删除移动或发布。新读数不合并进原 10 项，不据此判断整板通过。
6. **预算与交接**　主代理最多 60 步，子任务 40 步或 30 分钟，按较早者停。报告复跑命令、改动范围、红绿、分母、耗时、证据位置、限制和下一步。

## 结果 · 2026-12-14 工作树

[六组对照报告](../outputs/review/068q1c/run-1/report.md) · [合成条件](../outputs/review/068q1c/run-1/inputs/synthetic-spec.md) · [验收记录](../evidence/068q1c/ACCEPTANCE.md) · [独立核对数据](../evidence/068q1c/comparison.json)

本批固定一个虚构型号 BW-DEV-MCU。U1.1 接 3V3，合成工作范围为 3.0 至 3.6 V，绝对上限为 4.0 V。U1.2 必须接 GND。连接器 J1 始终保留 3V3、GND、+5V、AUX 端点，保证电源或必接脚改变时，其他条件不变。未向正式器件库写入任何型号或参数。

| 与正常样本相比 | 供电域 | 电压范围 | 必接脚 | 复核依据 |
|---|---|---|---|---|
| [正常](../outputs/review/068q1c/run-1/mcu_ok.json) | OK | OK | OK | 3.3 V 在工作范围内，2 脚实际接到 GND |
| [U1.1 改为 +5V](../outputs/review/068q1c/run-1/mcu_overvoltage.json) | OK | ERROR | OK | 5.0 V 可识别，超过合成上限 4.0 V |
| [U1.1 改为 AUX](../outputs/review/068q1c/run-1/mcu_unknown_rail.json) | UNKNOWN | UNKNOWN | OK | 两条供电规则均缺电压来源 |
| [U1.2 误接 3V3](../outputs/review/068q1c/run-1/mcu_miswired.json) | OK | OK | ERROR | 告警指向 2 脚，当前网络为 3V3，要求 GND |
| [U1.2 悬空](../outputs/review/068q1c/run-1/mcu_open.json) | OK | OK | ERROR | 告警指向 2 脚，当前无网络，要求 GND |
| [移除 U1 型号](../outputs/review/068q1c/run-1/mcu_no_mpn.json) | UNKNOWN | UNKNOWN | UNKNOWN | 三条规则均保留器件级 `shelf-part-unknown`，无引脚结论 |

授予检出信用需同时核对评测记录和实际告警，要求板、规则、位号、引脚、网络、严重度及适用的目标一致。单有判定、引脚错配或缺少实际告警都无法命中。正常必接脚的原始 OK 行不带引脚列表，另从输入引脚网络和器件约束复核。使用现有评测引擎和显式注入的独立器件库，默认 `review` 命令不会加载这份虚构资料。

6 个样本各 3 项，共 18 项有执行证据，3 项已标缺陷均命中，10 项正常对照未见误报，5 项缺证单列。重复执行的可比摘要相同。原清单保持 10/10，有 5 项缺证或未证实，LED 的既有漏检仍为 1/2。两组样本未签核，不外推到真实工程或整板结论。

**下一批建议**　固定一组含主回路和细控制支路的合成 PCB。先只改变控制支路宽度，再只改变主回路的最窄段，核对工具能否识别真正影响主回路的瓶颈。分别记录路径、端点、层及缺失的工况，作为 Q1 大电流路径清单与 Q2 后续接入的依据。
