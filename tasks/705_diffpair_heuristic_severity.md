# 705：网名启发式差分等长不得直接升 WARN

## ① 前因后果

外部板 `IU+/IU−`、`IV+/IV−`、`IW+/IW−` 被网名后缀识别成差分对并产生 3 条等长 WARN，实际是相电流采样网，不需要按高速差分整改。`identify_diff_pairs` 已区分 `declared` 与 `heuristic`，但 `DiffPairSkew` 对两者一律 WARN。岳要求收窄，不能给具体项目网名写黑名单。

## ② 当前树与基线

- HEAD `4509eb8` + 702/703/704 工作树改动；绘制线禁碰。
- 本批仅 `src/boardwise/rules/pcb/highspeed.py` 的 DiffPairSkew 相关段、新 `tests/test_705_diffpair_heuristic.py`、既有 `tests/test_200c2_diffpair.py` 的等级断言、`tests/test_126a_pcb_review_plumbing.py` 的 rulebody 钉值（多规则最终统一重钉）、本任务书与 `.tmp_705/`。
- `identify_diff_pairs`、`measure_diff_pair`、阈值 5.0 mil、via parity、CrossSplit 不变。

## ③ 公开合同

- `reading.source == "declared"`：超阈值/层集合不同仍 WARN。
- `reading.source == "heuristic"`：同样的测量与清单保留，但降为 INFO，evidence 明示网名启发式弱证据，不得写成确定差分缺陷。
- 文案不能继续对 INFO 行说“超过才 WARN”；按来源分别说“超过才 WARN（宿主声明）/ INFO（网名启发式）”。
- 不改变 pairing、长度/层集合测量、5.0 阈值、severity 其他规则、跨分割或地孔规则。

## ④ 测试与 negative control

- IU/IV/IW 形态超阈值：INFO、不报 WARN，来源和实际长度保留。
- declared 同形状仍 WARN。
- 既有 200C2 所有 heuristic 期望按新合同更新，declared 锚不动。
- 至少两变异：所有来源仍 WARN、把 declared 也降 INFO，均先红后 cp+SHA 恢复。
- 运行 200C2/200B/182/highspeed/200a/owner/layer/doc-claims；126a 钉值在最终字节统一更新，不用删测试逃避。

## ⑤ 纪律

不增加 IU/IV/IW 特殊名单，不自动推断频率/电流类型，不改 fixtures、真实工程、绘制线、git；零删除/联网/部署。只证明严重度与来源一致，不声称板子实际无需等长。

## ⑥ 预算与交卷

一个 coder，≤40 步/30 分钟，≤1200 字，命令→汇总、变异恢复 SHA、未覆盖项；主代理独立 diff/变异复核。未验收不得写完成。

## ⑦ 实际交付（工作树，聚焦验收完成）

- `DiffPairSkew` 按 `reading.source` 分档：declared 仍 WARN，heuristic 保留测量但降 INFO，文案明确弱证据、不要求按等长整改；无项目网名黑名单。
- 新 `tests/test_705_diffpair_heuristic.py` 10 例，旧 200C2 declared/heuristic 锚同步；126a rulebody 按最终字节重钉为 `3f4c8dbe`。
- 两个变异（全 WARN、declared 也降 INFO）均先红后 cp+SHA 恢复。扩大影响面暴露的 041 报告计数已按真实变化重钉：20 ERROR 不变，WARN 20→17、INFO 172→175，总 212 不变。
- 最终联合回归 **645 passed / 1 skipped**（含 702–705、PCB/highspeed、footprint、install-skill、CLI 合同、文档与卫生），DSH **279 passed / 1 skipped**；typecheck/build 通过。未跑全量 Python、未做真机、未提交或发布。
