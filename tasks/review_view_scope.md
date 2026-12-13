# 审查线 · 原理图空模型与独立 PCB 检查的报告措辞

## 起因与边界

706 的只读报告里，`model.view=schematic`，器件和网络都为 0；同次 `pcb_review` 已读出 168 个器件，板级 `checksRun` 有 35 项。报告却说「整次审查没有输入」「该板对所有规则不可见」。这是**覆盖措辞**的错误，不是规则、DRC、verdict 或退出码的错误。任务来自 `tasks/review-line.md`；不处理绘制线。

共享 `cli.py` 正有绘制开发，当前只在 `.tmp_review_view_scope/candidate/` 改/测审查报告生成（CLI、覆盖行渲染、一个新测试）。基于混合 main `4fc3eeb2cb28a5b5474e197d5645c2ffa2106da6` 快照，**不占用或修改主树共享源码**。`.tmp_review_view_scope/baseline/` 是两份原件的字节备份。交付只含审查差异的补丁；正式落地须按 `tasks/shared-platform.md` 串行。回退是不集成此补丁，不回滚共享文件。

## 合同 / 两个实际消费者

- `checkup --file` 的首报，以及从已有 JSON `triage` / `need-datasheet` 重判，都用已有的原理图视图和 PCB 板级结构化记录判定范围。只在有正向证据时说「原理图缺输入；另有独立 PCB 检查」，不说整板通过，不把 PCB 控制流当宿主 DRC。
- 本批可证明的板级证据：PCB 节明确可用，且**同一板**有正器件计数和执行过的非空规则 ID。无 findings 也可以确有检查；有 PCB 文档、标题、宿主 DRC 状态、非空数组壳或孤立的 findings 都不能替代此证据。多板只陈述项目级事实，不按标题匹配或替空板确认归属。
- `completion.verdictWhy` 与 `conclusion.blockers`、`oneLiner`、`summary.conclusion` 及其新写出的人读报告均不得互相否定。规则、发现/严重度、宿主 DRC、已有覆盖门控、verdict、退出码不放宽；缺旧字段不崩溃、不猜测。历史 `source.notes` 是当次采集记录，重判不重新采集。

## 验收与兼容矩阵

| 输入 / 消费者 | 必守的正反读数 |
|---|---|
| 离线匿名原理图空 + 已有 PCB 读数，首报与旧 JSON 重判 | 只限定原理图；PCB 检查非宿主 DRC；保持 `incomplete` / 3 / 原 findings |
| 真空、PCB 缺节/不可用、空板、未跑检查、缺旧字段 | 不宣称已经独立审过 PCB，不因新增措辞改变 verdict |
| 多板或两板同名 | 不能把甲板器件和乙板检查拼成证据；不能推断某一空原理图板有对应 PCB |
| 706 留档，只回放本地副本 | 168 器件 / 35 检查；0 ERROR / 59 WARN / 21 INFO；宿主 PCB DRC 未跑，`incomplete` / 3 |

聚焦钉：新增正反例，`test_072_coverage_gate`、`test_038r2_host_drc_coverage`、`test_185_conclusion`，就近的 073/039c/126d 合同及 owner/layer。先见正例红，修后通过，再分别禁用混合视图分支、放过无有效 PCB 输入，让不同断言变红，逐项 cp + SHA-256 恢复。候选隔离运行须断言实际导入路径。默认不跑全量、真机、联网；V3/V4 容器解析、重复 PCB 导出拒绝、分歧库隔离、CBB、Rust 不是此报告批的实现或验收范围。

## 2026-12-04 交接：隔离候选已验证，未集成到 main

- 首报与重判从相同板级记录生成可选的 `completion.coverage.independentPcbChecks: true`。没有证据时不写该键；它不是门控，不参与 severity、verdict、退出码或覆盖缺口计数。重判会重新看旧报告里的实际板记录，不盲信缓存标记，也不改历史 `source.notes`。
- 最终匿名新用例 17 passed。主代理两项变异为 **4 failed / 13 passed** 与 **2 failed / 15 passed**，各自恢复后 CLI 的 SHA-256 都相同。含新用例的最终邻域 **165 passed, 1 deselected**（未选择无关的在线窗口模拟）；非全量。
- 706 原报告保持原样。在本地副本保持分诊决定不变、重建 JSON 和两份 Markdown：旧版摘要、整板首句、阻塞原因三处都有绝对化断语，新版三处均已限定原理图视图。80 条发现、PCB 节、DRC 节及旧分诊逐项相等；宿主 DRC 未跑，仍 `incomplete` / 3。这里是**留档回放**，不是新跑实板。
- [独立审查补丁](../evidence/review-view-scope/review-view-scope.patch)及[匿名验收记录](../evidence/review-view-scope/verification.md)留本地。补丁只包括两个源文件的审查 hunk 及一份新测试，不含绘制线 diff。已对当前主树执行 `git apply --check --whitespace=error`（退出 0，只检查）；待共享 CLI 空闲时串行集成，并在届时的主树上重跑聚焦测试。没有写入主树源码、提交或发布。

## 2026-12-13 主树集成与主代理验收

补丁已按 11 个 hunk 串行集成，未用 git apply、未整文件覆盖。改前仅加入测试为
**5 failed / 12 passed**，集成后 17/17，邻域 **165 passed / 1 deselected**；独立复核为
`backup+patch == main tree`、`EXACT_HUNK_ONLY`。最终 cli SHA 前缀 `2B4C330CEE7B14B9`，
checkup `FDAD59633E0DD606`。

主代理两项变异：禁用混合视图披露 **4 failed / 13 passed**；放过空 PCB **2 failed / 15 passed**，
均 cp+SHA 恢复并复跑 17/17。主树 706 留档回放保持 80 findings、PCB/DRC/model/source/triage
与 incomplete/3 不变，三处绝对化措辞均改为原理图视图限定。详见
`evidence/lceda-cli-p3p4/706-view-main.md`。统一四线已跑，但其他线红项仍存在，未发布。
