# 068Q5 · 审查首页与证据入口

从 `26c3b759` 的混合副本和 068Q4 继续，改前散列在 `evidence/068q5/pre.txt`。旧报告按板、阅读层分组，重要问题可能排在大量提示之后。保留原有分组和每一条发现，首页使用本次报告里的风险、待确认项、证据覆盖和选型决定。优先级用于安排复核，保留原始严重度、基础结论、退出码及交付校验。不得从历史安规摘要推断本轮已执行。

限审查引擎、审查命令与相应契约、合成测试和本文档。只在用户提供计划时沿用安规执行器；缺依据、排除项、未完成的试验单列。默认列出前五组重点，重复项同时保留原始索引。检查八十条相同提示夹一条重要风险、无告警但缺证、同名异板、已免审仍有电气风险四类场景。临时改坏优先级和证据锚点应分别触发失败，覆盖缺口对照应保持通过。人工计时需未参与的工程师独立读报告，自动检查不计入这一项。

## 读报告

`checkup` 生成的 `board-report.md` 和 `report.md` 共用首页。`report.json` 的 `board_report.frontPage` 给出最多五组重点，普通提示最多占一组。相同位置、内容和证据才能归并，`indices` 保留从零开始的全部原始下标。每组可跳到代表项，报告正文保留所有条目。部分 Markdown 阅读器会过滤 HTML 锚点，可按 `findings[N]` 搜索。

| 合成样例 | 可核对的结果 |
| --- | --- |
| [80 条重复提示和一条告警](../outputs/review/068q5/noise.html) | 首页两组。第一组是 BoardA 指示灯页 R1 的 P1 告警，电路工程师需核对设计值与订货型号。[证据 80](../outputs/review/068q5/noise.html#review-finding-80)保留 1410 Ω 与 470 Ω。 |
| [无告警但有缺口](../outputs/review/068q5/gap.html) | 缺页、未查 PCB DRC、缺安规依据均列出，原结论仍未完成。 |
| [仅本次选型免审](../outputs/review/068q5/once.html) | R1 保留原有告警。仍需确认 3V3 的目标电压、其他器件资料和告警处置。 |
| [安规计划](../outputs/review/068q5/safety.html) | 两段合成走线 A 与 B 同层铜距 2.54 mm，低于计划中的示例下限 3 mm。耐压试验缺记录。该归档只用于几何对照，原理图为空，基础审查退出码 3。 |

优先级沿用明确指定的 P0 至 P3。其他规则按有限的复核建议映射，未分类 ERROR 暂按 P1、一般告警按 P2，INFO 仅作提示。分工需结合实际工程确认。没有从数字或规则名称自动推断人身风险。

```powershell
boardwise checkup --file sample.epro2 --out review-out --safety-plan plan.json
```

输入为 [现有专题](review_safety_068.md)的 `boardwise.safetyPlan/1`。只接受单份离线计划，已确认的几何项需 `.epro2`。`--strict`、`--resume` 和 `--board` 暂不与此入口组合。未提供计划时安规仍默认开启，提示待指定依据。`enabled=false` 表示本轮关闭。`report.json` 中 `safetyPlan` 存原始范围、散列、检查结果及缺项。基础退出码和 `conclusion` 维持原语义，判断专题结果须另读 `safetyPlan.items[].status`。不得据此推断整机合规。

## 自动验收记录

首轮锚点落在描述后，另有测试误用了顶层 `coverage`。把锚点前移并按 `completion.coverage` 构造样本后，`retry-failed-0f7eed62e7` 五项通过。`focused-15ba424baf` 通过 27 项，`focused-b17d37fc2e` 通过 7 项。分别改错优先级、锚点，各有 3 红 4 绿。去除计划注入或重复计划检查，各有 1 红 6 绿。见 `evidence/068q5/red.log` 和 `safety-red2.log`。`render.ps1` 使用本地网页临时副本验证点击、滚动目标与证据正文。浏览器直接以片段地址截图出现空白，改用首页点击后记录命中的目标和位置，结果在 `final-jump.png`。交付 HTML 不含脚本。

2026-12-15 联合回归 `release-e4bee06735` 通过 181 项，失败、跳过、未验证均为零。含 Q2f、Q4、Q5、审查命令契约、过滤、安规计划和仓库卫生检查。只运行列出的关联测试，未动绘制、真实工程与留出集。可在仓库根目录按同一清单重跑。

```powershell
$env:BOARDWISE_RUST_REVIEW = 'off'
$env:BOARDWISE_NO_AUTO_DAEMON = '1'
$targets = Get-Content evidence/068q5/joint-targets.txt
& .venv/Scripts/python.exe -B tools/release_check.py release @targets
```

人工验收尚待安排。请让未参与本批工作的工程师只看首页，在 60 秒内给出首要风险、位置、分工、行动，并核对证据入口。记录耗时与遗漏项后再判断是否达标。
