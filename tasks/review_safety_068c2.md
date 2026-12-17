# 068C2b · 多工况表格、续行和表注

1. **根因**：接 068C1 及 [068C2a](../evidence/safety068-c2/BASELINE.md)。原件只按单行扫描，缺表头位置、跨行来源，也不回看后置限定。本批一个缺口：没有明确条件来源的内容不能作为可选同层铜距下限。
2. **树与回退**：主仓 main `dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，50 个 tracked 变更，068C1 的 24 项 SHA 均匹配。`.tmp_safety068_c2/before/`、`before.sha256` 备份，按 hunk 还原不覆盖他人。
3. **域**：仅在 `src/boardwise/engines/reviewsafety.py` 现有提取、依据说明处扩展；复用 reviewfinalize.split_markdown_row、既有 PDF 页、CSV reader、旧确认和计划。新增 `tests/test_safety068_tables.py`，只改 `docs/review-sop.md` §3.0c 及 `tests/test_doc_claims.py` 新断言。本任务书、`evidence/safety068-c2/`、`.tmp_safety068_c2/`、`.tmp_pt_safety068_c2_*` 为交接区。禁改 CLI、合同、共享层、模型、几何、技能、旧断言、fixture、插件及绘制线。
4. **合同**：入口不变，TXT/MD/文本 PDF 保留外竖线的表、CSV。严格单行表头，列顺序可变：`条款,工况,项目,判据,限值,单位` 或 `clause,condition,metric,operator,value,unit`；可带 `备注`/`note`。矩阵 `条款,项目,判据,单位,工况:常温,工况:湿热`，支持 `工况：` 和 `condition:`，至少两个不重复工况。矩阵每格 `P1L2C5`（一基物理列），行表 `P1L2`，保留 `quote` 原行，新增表格 `column` 为值所在列，`support` 为原行定位对象列表（含 `id,page,line,quote`），列出表头、继承工况来源等；未变的旧六列英文 CSV 保持原输出。仅允许紧邻、同页同表、上一行明确工况的“同上”/`same as above`，不连锁/不填空。`7.2 [常温]` 下一行紧邻 `同层铜间距 ≥ 2.54 mm` 合为第一行 ID，第二行进 support。明确备注、孤立同上、缺项、未知单位、显式例外待核；可辨识后置表注但影响范围不明时整表不可选，不跨页拼接。冲突并列，带确认重新提取、来源变化拒绝；工况适用性始终人工判断。其他行为沿用 068C1。
5. **验收**：`.tmp_safety068_c2/check.ps1` 点名 540 CLI、owner/layer、068A/B/C、039C、537D、文档及新增表格测试。`-q -n 6 --dist loadfile --basetemp=.tmp_pt_safety068_c2_<轮次>` 串行。旧快照逐字对拍；合成真实 PDF、CSV、MD/TXT、离线 V4 正反例及两次独立变异（同上保护、后置表注阻断）后 cp 与 SHA 恢复；不联网、不动 git、不删除移动、不跑全量、真机或真实项目。
6. **停止线**：主代理最多 60 步，子代理各至多 40 步或 30 分钟，验收披露实际命令、读数、未覆盖风险及 SHA。不宣称识别任意排版、OCR、物理版面或整机合规。
