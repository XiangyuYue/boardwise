# 068Q4 · 离线审查的选型决定

基于 `26c3b759` 的混合工作副本和 068Q2f，改前散列在 `evidence/068q4/pre.txt`。旧 `acceptedUnknown` 按位号或料号与板名配对，不能承载“只在本次”或“换料后失效”的语义。本批不迁移既有决定，新增范围限定的决定只处理选型资料，保留基础规则、引脚电气核查、审查人主动标记和原验收闸。

复用 `parts accept-unknown` 写入和撤销、`DesignIntent.decisions`、`checkup --file` 与 `accepted_unknown` 的呈现。只有显式选择保存时才写入工程合同。文件导出没有工程 UUID，使用用户指定的离线工程绝对路径，另核对可读的工程 UUID、板、位号以及该位置的器件和接线指纹。换路径重新确认。同路径替换为无 UUID 的另一个工程，无法单凭文件路径证明身份，须使用独立合同。记录来源、作用域、依据、撤销方法和失效状态。

只改审查入口、`engines/checkup.py` 的决定处理、相应命令契约及 `tests/test_068q4_scope.py`。覆盖不同进程同项目、同图异路径、本轮后不继承、换料仅重问一个、撤销、重复位号、手动标记、缺依据和已有电气风险。短路工程或指纹检查须分别使跨工程或换料断言先红，其余正对照仍绿。邻域限定 191A、审查参数与合同。假定免审、基础风险消失、命令契约越界或读写真实项目即停。

## 使用示例

第一条只对本次调用有效。第二条显式保存，第三条使用同一份合同。第四条撤销，再次执行第三条可见选型资料请求恢复。多板工程保存时加 `--board 板名`。本次免审要求位号唯一，不与冻结审查或续跑合用。

```powershell
boardwise checkup --file demo.enet --out once --waive-selection-once R1 "采购已复核选型"
boardwise parts accept-unknown R1 --save-selection --file demo.enet --intent intent.json --reason "采购已复核选型"
boardwise checkup --file demo.enet --intent intent.json --out project
boardwise parts accept-unknown R1 --save-selection --file demo.enet --intent intent.json --revoke
```

`report.json` 中 `selectionScope.decisions` 只列本工程记录。`applied` 表示本轮实际移出选型待办，`changed` 表示指纹已变，`inactive` 表示不适用，`absent` 表示当前没有对应项。外工程决定不会出现在报告里。`board_report.questions` 汇总设计要求、资料、待分诊告警，保留源字段与下标。[免审示例](../outputs/review/068q5/once.html)可见 R1 的选型决定和仍待处理的电气告警。

## 验收

`evidence/068q4/sessions.py` 在独立用户目录启动 12 次离线命令。`final.log` 中，同字节异目录未继承，本次决定未写合同，R1 换值后仅 LED1 生效，撤销后均恢复。审查者另标的 R1 引脚 1 留在待办。初测三处断言把外工程决定当成可见数据，或把合同路径尾注算入电气读数。按实际字段修正后 `retry-failed-2e75eebdca` 三项通过。分别绕过工程、器件指纹，均为 1 红 8 绿，见 `evidence/068q4/red.log`。换板 UUID、重复位号、人工问询另由 `test_068q5_review_flow.py` 覆盖。
