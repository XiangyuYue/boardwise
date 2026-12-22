# 068Q1b · 晶振负载的逐对象执行证据

1. **起因**　[068Q1a](review_quality_068q1.md)正常 X1 只有零告警，未能证明该规则查过它。改动前复跑 `outputs/review/068q1b/before` 与首批摘要相同，执行 9/10，既有聚焦测试 268 passed，3 deselected。正常和断开 C2.2 两例的离线 `checkup` 均为 incomplete，退出 3。将 OSC_OUT 标为跨页同名未证，旧规则在正常例静默，在断开例仍给 WARN，均无缺证记录。
2. **工作树**　2026-12-14，主仓 main，`b8f875400659ffb3c2ff533c9658519784bcf32b`，开批 106 条混合记录。改动前副本和 SHA-256 存在 `.tmp_068q1b/before/`、`.tmp_068q1b/hashes.txt`。上一批的工具、测试和规划文档也在工作树。`cli.py` 和其他任务的未提交内容保持原样。
3. **范围**　规则侧限 `src/boardwise/rules/connectivity.py` 中 CrystalLoadCaps 及必要导入、`rules/unproven.py` 注册与说明、`tests/test_checkup_cli.py` 注册对照和新建 `tests/test_068q1b_crystal.py`。证据侧限 `tools/review_quality_068.py`、`tests/test_review_quality_068.py`，必要时使用 review 自有 `engines/review_eval.py`。只更新本任务书、068Q 主计划和任务入口索引。产物限 `.tmp_068q1b/`、独立 `.tmp_pt_068q1b_*`、`outputs/review/068q1b/`、`evidence/068q1b/`。禁止改 shared、CLI 组装、基础协议、样本生成器、旧证据、现存标注、fixtures、真实工程、绘制线、桥和版本号。
4. **验收**　沿用现有识别及接地逻辑，按晶振给出四态记录。正常 X1 应能定位两个实际对地电容，断开 C2.2 保留原有唯一 WARN 和引脚证据，未接或网络归属未证时禁止凭空报 OK。无晶振不伪造行。记录按对象核对，其他对象的 OK、规则漏跑、证据丢失都不能冒充 X1 正常。板级对照只比较同输入的确定性结论和告警，跨页未证网络另验拒判。免审沿用现有范围约定，不凭规则静默推断。不上新 CLI，不改其他规则。
5. **验证**　离线合成单板 `.enet`、规则模型、合成 `.epro2` 告警分诊、既有邻域与 owner/layer。用上批同一清单重跑前后及重复对照，核对输入、报告、分母和非目标结果。至少两次单条件变异先红，复制还原比对 SHA-256。禁止全量、真机、联网、Git 写、删除移动、部署与发布。真实工程、宿主、CBB 和跨工程免审不在本批。
6. **预算与交付**　主代理最多 60 步，子任务 40 步或 30 分钟，按较早者停。记录命令、红绿、改动范围、反例、耗时、未覆盖项与下一批动作。

## 结果 · 2026-12-14 工作树

[合成样本报告](../outputs/review/068q1b/run-1/report.md) · [改动前后差异](../outputs/review/068q1b/run-1/delta.diff) · [验收记录](../evidence/068q1b/ACCEPTANCE.md) · [整板对照](../evidence/068q1b/comparison.json)

| 单项条件 | 观察到的结果 | 验收依据 |
|---|---|---|
| 两个电容均接地 | X1 为 OK | [实际引脚](../outputs/review/068q1b/run-1/osc_grounded.outcomes.json)分别列出 C1、C2 的信号端和接地端 |
| 只断开 C2.2 | X1 为 VIOLATION | [原始报告](../outputs/review/068q1b/run-1/osc_open.report.json)只有一条 OSC_OUT 告警，定位、文字、等级、引脚与原来一致 |
| 信号网跨页同名或成员被截断 | 该网拒判 | [规则测试](../tests/test_068q1b_crystal.py)覆盖 UNKNOWN 和另一条已证网确有缺陷的情况。后者只对已证网报警 |
| 评测撤去规则 | 两例均为 NOT_RUN | [评测测试](../tests/test_review_quality_068.py)中执行降至 8/10，缺陷漏检升至 2/2，正常 X1 不计入误报分母 |
| 记录丢失、位号或板号错配 | 正常样本为 NO_OBJECT_EVIDENCE | 同名板复用 X1 时分开记录。重复或矛盾记录中止评分 |

规则复用四态协议。识别不到候选晶振时没有对象行。缺脚、缺引脚网络或只有接地脚时记录缺证，保留独立可证的告警。地网仍按名称识别，未验证负载电容值、选型和起振性能。评测仅在请求时记录当次执行的对象行，公开 CLI 参数和报告格式保持原样。

同一清单中有执行证据的对象从 9/10 增至 10/10。正常对照中有执行证据的误报从 0/1 变为 0/2。严格标注的漏检仍为 1/2，R1 标值和型号对应阻值相差约 2.13 倍，未触发现行 3 倍阈值。未调整阈值或标注。5 项仍缺证或未证实，涉及 U1 的供电和必接脚、R1 缺型号、两项回流路径。保护与单点失效、大电流和绝缘尚无适用样本。两例整板均有 4 颗器件缺资料，仍为 `incomplete`，退出码 3。

**下一批建议**　为 `pwr-supply-on-known-domain` 和 `conn-nc-and-must-connect` 另建已知器件的合成对照。保留当前 U1 的 `shelf-part-unknown`，分别只改供电网或必接脚连接，验证正常、异常和缺证各自的证据。独立记录新增分母。
