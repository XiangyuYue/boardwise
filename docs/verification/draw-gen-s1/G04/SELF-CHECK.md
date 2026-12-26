# G04 模板自检记录

- 总结果：`ok=true`（共 21 项检查）
- 重跑命令：`E:/boardwise/.venv/Scripts/python.exe docs/verification/draw-gen-s1/G04/selfcheck_templates.py --out docs/verification/draw-gen-s1/G04/selfcheck-results.json`
- JSON 语法：`E:/boardwise/.venv/Scripts/python.exe -m json.tool <file>` 对三个 JSON 模板逐个实测全部 exit 0（机读回执见同目录 `json-tool-results.json`）

| 检查项 | 结果 | 详情摘要 |
| --- | --- | --- |
| `json-parse:design-intent.template.json` | PASS | `"keys=29, lines=341"` |
| `json-parse:symbol-pin-evidence.template.json` | PASS | `"keys=6, lines=128"` |
| `json-parse:drawing-submission.template.json` | PASS | `"keys=25, lines=468"` |
| `design-intent-required-keys` | PASS | `{"missing": []}` |
| `design-intent-placeholder-purity` | PASS | `{"partRefs": ["<REF 或逻辑位号>"], "netKeys": ["<NET_NAME>"]}` |
| `design-intent-topology-three-sentences` | PASS | `["islandId", "action", "actionEnum", "functionalReason", "spatialSignalRelation", "expectedVisualResult"]` |
| `design-intent-attachments-three-keys` | PASS | `["part", "pin", "side"]` |
| `symbol-evidence-categories` | PASS | `["diodeOrLedKA", "mosGdsAndBodyDiode", "optoInputVsOutputSide", "transformerWindingsAndDots", "opampSupplyOffsetCompPins", "connectorPinOrder"]` |
| `submission-no-self-accepted` | PASS | `["submitted", "blocked", "rejected", "needs_user_decision", "needs_more_evidence"]` |
| `submission-two-negative-controls` | PASS | `2` |
| `drawing-plan-tokens` | PASS | `[]` |
| `visual-selfcheck-tokens` | PASS | `[]` |
| `help-receipts-count` | PASS | `33` |
| `sop-command-lines-flags-verified` | PASS | `{"checkedCommands": 55, "failures": []}` |
| `sop-appendixA-flags-verified` | PASS | `{"checkedRows": 17, "failures": []}` |
| `no-bside-format-or-command-teaching` | PASS | `[]` |
| `zero-markdown-links-in-g04-long-docs` | PASS | `[]` |
| `blacklist-paths-only-inline-code` | PASS | `[]` |
| `circuitspec-top-level-keys-match` | PASS | `["draft", "kind", "nc", "nets", "openInterfaces", "operatingConditions", "parts", "specVersion"]` |
| `series-branch-five-keys-match` | PASS | `["id", "from", "to", "parts", "middleNet"]` |
| `presentationspec-cited-fields-exist-in-source` | PASS | `[]` |
