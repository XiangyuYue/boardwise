# 068Q1a · 两类电路的覆盖与评测基线

1. **起因**　[068Q 首批](review_quality_068.md)需要应查清单和改动前读数。现有 `review-eval` 按板和规则聚合，无法仅据一条合计签认每个对象。现存开发标注只涉及一类电路。使用独立合成样本，所有预期在首次评测前声明，不调整生产规则。
2. **工作树**　2026-12-14，主仓 `main`，`b8f875400659ffb3c2ff533c9658519784bcf32b`，开批 100 条混合工作区记录。规划文档备份 `.tmp_068q1_20261214/before/`。已有评测、CLI、owner 和 layer 聚焦基线 173 passed，3 deselected。
3. **范围**　仅新增 `tools/review_quality_068*.py`、`tests/test_review_quality_068*.py`、本任务书与 `evidence/068q1/`。主代理更新 `tasks/review_quality_068.md`、`tasks/review-line.md`、`tasks/TASKMAP.md` 的 068Q 记录。临时文件用 `.tmp_068q1_20261214/` 与独立 `.tmp_pt_068q1_*`。现有样本、标注、生产代码、共享层、CLI 合同、绘制和安规线均不修改。无插件或版本号变更。
4. **预期与验收**　只把自建 dev 文件传给 `review-eval --split dev`，同时读取 `review --json` 逐项定位。晶振 X1 两端有对地电容且外壳接地时不应报警，仅断开 C2 接地端时须定位 X1 的 OSC_OUT 负载缺失。LED 串联电阻 R1 的 FRC0805J471 对 470 Ω 不应报警，仅将数值改成 1 kΩ 时须定位 R1 标值矛盾，仅撤去型号时应保留缺证。各样本只评一个标注目标，区分异常、正常对照和待核。PCB 以 `pcb net-path` 对照同网两焊盘的直线连接、只靠铺铜、移除铺铜，后两种在该入口均不得判定断路。明确覆盖六类对象的已查边界和剩余缺口。保留原始输出、预期、指纹、成本与重跑对照。合成标签未人工签核，留出集不参与调试。
5. **验证**　聚焦 `tests/test_review_quality_068*.py`、`tests/test_review_eval.py`、`tests/test_017_eval_metrics.py`、`tests/test_540_cli_review.py`、`tests/test_owner_rules.py`、`tests/test_layer_rules.py` 和相关文档测试。独立 `--basetemp`，两次以上单条件变异，失败后按备份和 SHA-256 恢复。全量、真实工程、联网、Git 写、删除移动和发布均不在本批。
6. **交接**　主代理不超过 60 步，独立子任务不超过 40 步或 30 分钟。记录实测命令、样本与证据、误报和漏报分母、未知与未执行、余项和下一批最小动作。只判断本批样本范围。

## 首轮之后的独立诊断

首次执行的五个输入已封存在 `.tmp_068q1_20261214/baseline/`。1 kΩ 对 470 Ω 的预期未命中，保留原判和原始分母。[现有规则](../src/boardwise/rules/params.py#L137)规定普通电阻差异达到 3 倍才告警。另加 1409 Ω、1410 Ω 两个边界输入验证 `< 3` 和 `= 3`，只作阈值诊断，不进入原五例成绩。详情见[既有取舍的回归记录](../tests/test_review_eval.py#L420)。

## 工作树实测

Q1、Q3 的首批样本和评测工具已可重跑。当前开发树的入口自报版本 0.6.6，规则 23 条，`ruleset a0c5e0a0`，`rulebody 7942b63e`。0.6.8 是计划交付版本。本地首轮报告为 `outputs/review/068q1/run-1/report.md`，验证记录在 `evidence/068q1/ACCEPTANCE.md`。两次运行的 `inputs.json`、`summary.json` 和 `report.md` 分别逐字节相同。

已知的 10 项由 5 个原理图标注目标、2 个 U1 上下文检查和 3 个 PCB 路径查询组成。**9 项有对象执行证据，其中 3 项 UNKNOWN，2 项 NOT_PROVEN。** 另 1 项仅观察到零告警，无法证明规则检查过该对象。未纳入本批的三类风险没有分母。此处未测整板覆盖率。

| 对象与输入 | 单项变化与预期 | 实得与可核对证据 | 分类与处理 |
|---|---|---|---|
| 晶振 X1，`osc_grounded` | 从双负载接地改为仅断开 C2.2，应定位 OSC_OUT | 正常时无报警且 `outcomes` 为空。`osc_open.report.json` 的 WARN 指向 `X1 pin3 @ OSC_OUT` | 能命中缺陷。正常样本缺对象级执行证据，见 `eval.json` 的 `xtal-load-caps` |
| 指示灯 R1，`led_matched` | 固定 FRC0805J471，仅将 470 Ω 改为 1 kΩ，严格对照要求提示不一致 | `eval.json` 中 `led_matched` 和 `led_mismatch` 的 `param-value-mpn-match` 均为 OK。`1409R.report.json` 无报警，`1410R.report.json` 有报警 | 现有抑制噪声的阈值与严格预期不同。保留原规则，后续另评估阈值和例外 |
| 同一 R1，`led_no_mpn` | 只撤型号，应保留待核 | `eval.json` 记录 `mpn-undecodable`，恢复型号后为 OK | 需补型号，待核样本独立列示 |
| 3V3 与 U1 引脚，`osc_grounded` | 需据器件资料查供电和必接脚 | `eval.json` 两条 `shelf-part-unknown` 均指向 U1 | 缺器件资料。后续仅补器件事实复测，尚无已知型号对照 |
| GND 回流 J1.1 到 J2.1 | `trace` 只去直线变 `pour`，再只去铺铜变 `missing` | 三份 `*.path.json` 依次为 CONNECTED、NOT_PROVEN、NOT_PROVEN。仅前两份含 `pour_excluded`。独立几何检查确认同一块铺铜覆盖两个焊盘中心 | `pcb net-path` 明确排除铺铜。入口无法证明仅依赖铺铜的路径，不能据此判断路。另查几何能力能否复用 |
| 保护与单点失效、大电流路径、绝缘边界 | 待构造含明确工况或约束的正反例 | 三行 `NOT_EXERCISED` | 适用样本缺失，尚无依据判断算法缺口 |

两例预期 WARN 的合成缺陷漏检 1 例。两个正常对照观测到 0 条目标误报，其中可证明执行的只有 1 例。合成标注未经人工签核，真实留出集未用作本批独立验收。后续还需扩充风险级别和项目类型、单独签核留出集，完善成本采集。

## 重跑与定位

从仓库根目录在已安装 Boardwise 的环境运行[评测工具](../tools/review_quality_068.py)。每次选未使用的输出目录，避免覆盖旧证据。

```powershell
.venv/Scripts/python.exe -B -m tools.review_quality_068 --out outputs/review/068q1/check-a
.venv/Scripts/python.exe -B -m tools.review_quality_068 --out outputs/review/068q1/check-b --compare outputs/review/068q1/check-a/summary.json
```

从 `report.md` 点入逐例报告或 `eval.json` 按样本和规则查找。`inputs.json` 保存输入摘要与预期，`run.json` 保存逐条参数、退出码和进程内耗时。未采集 Token 和人工补查次数，保留空值。`--compare` 检出变化时返回 1，`delta.diff` 给出变更行，按 `case`、`check`、`object` 对照 `summary.json`。时间和运行目录不参与对照。

**下一批最小动作**　为晶振负载检查补齐对象级执行证据。沿用[现有对照](../tests/test_review_quality_068.py)，分别核对正常、断开 C2.2 和规则未执行，确保正常与跳过可区分。保留现有告警定位和板级结论。Q2、Q4、Q5 按[排期](SCHEDULE.md)另行实施。
