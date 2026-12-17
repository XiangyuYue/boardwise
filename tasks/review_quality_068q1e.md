# 068Q1e · 跨网最近铜边与绝缘条件的合成对照

1. **起因与证据**　[上一批](review_quality_068q1d.md)建议验证最近铜边随几何变化的定位能力。`core.measure.net_clearance` 能返回对象、引脚、层和距离，未返回最近点坐标。`review --safety-gap` 支持按指定同层下限筛查，`review --safety-source --safety-plan` 预览能列出所缺产品工况。`pcb-voltage-spacing` 单独按电压规则判断。需区分这三种证据。
2. **基线**　2026-12-14，主仓 `main` 基点 `b8f875400659ffb3c2ff533c9658519784bcf32b`，开批 122 条混合记录。`.tmp_068q1e/hashes.txt` 的相关原件已逐一复制并核对。`outputs/review/068q1e/before-1b`、`before-1c`、`before-1d` 三批摘要与原记录一致。聚焦基线 155 passed，16 deselected，39.08 秒，补跑两组安规入口 88 passed，2.06 秒。
3. **文件域**　新增 `tools/review_quality_068_spacing_cases.py`、`tools/review_quality_068_spacing.py`、`tests/test_068q1e_cases.py`、`tests/test_068q1e_spacing.py`。更新本任务书、`tasks/review_quality_068.md`、`tasks/TASKMAP.md`、`tasks/review-line.md` 的相应入口。留存 `.tmp_068q1e/`、`.tmp_pt_068q1e_*`、`outputs/review/068q1e/` 和 `evidence/068q1e/`。
4. **交付与验收**　冻结两网四个未旋转矩形贴片焊盘，每个变体相对其指定父样本只改一个字段。核对最近对象迁移、平行边、对角、边界、同层相接、异层投影遮挡和同层无读数，分开撤去绝缘类型和轨电压。以既有测量结果选定对象，在支持范围内从焊盘角点推导一对最近点，独立验证身份、层、坐标、距离、单位及判据。复跑差分，至少两次独立变异先红，复制恢复核验 SHA-256。测试范围为 `.tmp_068q1e/pre-tests.txt`、`tests/test_safety068_gap.py`、`tests/test_safety068_conditions.py`、新增用例及 `tests/test_doc_claims.py` 相关入口。
5. **限制**　合成参数只用于开发对照，不代签工况确认，不用 IPC 或二维结果推定整机绝缘合格、空气间隙或爬电距离。仅离线，不改共享层、几何、规则、CLI、旧样本、旧证据、fixtures、绘制线或版本。禁真实工程、留出集、真机、全量、联网、Git 写、移动删除和发布。
6. **预算与交接**　主代理最多 60 步，子任务最多 40 步或 30 分钟，先到即停。交卷保留命令、读数、单变量差异、红绿和耗时。分母与前批独立。

## 结果 · 2026-12-14 工作树

[十二组对照报告](../outputs/review/068q1e/run-1/report.md) · [基准工况](../outputs/review/068q1e/run-1/inputs/nominal.json) · [验收记录](../evidence/068q1e/ACCEPTANCE.md) · [独立复算数据](../evidence/068q1e/comparison.json)

独立枚举 12 块合成板上共 48 对跨网焊盘，12 组实测与预期一致。J3 的中心从 x=62 移到 70 mil 后，最近对由 J1.1 与 J3.1 的 2 mil 变为 J2.1 与 J4.1 的 8 mil。将 J4 移近后读数为 3 mil。异层投影为零时，仍能找到这对同层焊盘的 3 mil 间距。全异层时无同层读数，筛查结果为 `unknown`。

**判据与缺口**　11 组有同层坐标，其中缺绝缘类型的一组保留 2 mil 读数，工况预览要求补证，评估脚本暂停该组的独立筛查。合成表下限为 5 mil，电压规则在本批已知电压下采用 4 mil。两者分别列示。测量接口选取最近对象，坐标由评估脚本从矩形角点推导。常规审查未接入坐标输出。本批不覆盖走线、铺铜、过孔、旋转或非矩形焊盘。

**下一批建议**　用单变量合成电路验证保护器件是否串入供电至目标负载的路径。分别检查存在旁路、连接证据不足、单点失效时的影响范围。
