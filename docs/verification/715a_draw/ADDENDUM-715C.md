# 715A 勘误（715C 保存证据复核）

715A 报告中的“hard/grammar 为空”仅指当时 `readability.check` 返回的 `hard_violations=[]` 与 `grammar_findings=[]`。`readability.check` 未注入 `grammar_checker` 时，后一个列表按合同为空。

真实 `real-after.layout.json` 的 `LayoutEvidence.grammarFindings` 实际有两条：VCC_5V、VCC_3V3 缺电源旗。`LayoutEvidence.verdict=pass` 只由 hard_violations 为空派生，不表示 grammar 或视觉通过。

715C 已完成离线图面与独立盲读，结论为 **视觉 fail、未验收**。证据见 `../715c_draw/REPORT.md`、`layout-review.json` 和 `blind_reply.txt`。`verify_real.py` 已补充 `saved_grammar_findings` 输出，未覆盖原 `real-after.json`。本勘误不改变 715A 的局部角色归一化与逐脚结果。
