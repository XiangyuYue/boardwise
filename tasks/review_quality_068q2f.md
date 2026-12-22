# 068Q2f · 普通电阻标称值核对

2026-12-14，基线 `26c3b759` 加主仓当时的审查工作副本。改前散列见 `evidence/068q2f/pre.txt`。开发集 `led_mismatch` 中 R1 写 1 kΩ，FRC0805J471 解码为 470 Ω。按 [015](015-review-rules-m2.md) 的 3 倍门槛，2.13 倍落在放行区。保留这项裁定和[分流电阻口径](shunt_tolerance.md)。

只在 `review` 离线入口、该命令的契约分支、`engines.review` 的逐次装配和 `ValueMpnMatch` 增加显式 `--strict-resistors` 核对。匹配、缺料号、无锚点、分流、电容和默认阈值分别作对照。停止条件为默认开发集发生退化、诊断虚报达到门槛、状态串入下一次、契约写出越界或证据不足仍判错。断开阈值分支及 CLI 传参，核对相应测试先红和不受影响的对照仍绿。聚焦验收限本批测试、参数与分流规则和开发集审查回归。禁用真机、绘制、留出集和发布。

## 使用和复验

```text
boardwise review board.enet --strict-resistors --json checked.json
```

保留原规则数值相等判定。新纳入核对的区间里，无锚点或不同的候选值无法唯一定位时保留 `UNKNOWN`。只对能判定的矛盾报 `WARN`，设计值和料号哪边该改仍取决于设计意图。`review` 的 JSON 仅列告警，缺证须查看规则 `outcomes`。

[五组同输入对照](../outputs/review/068q2f/nominal/report.md)里，标注缺陷漏检由 1/1 降至 0/1，正常对照误报均为 0/1，另有一条缺料号仍是未知。1409 Ω 和 1410 Ω 是阈值探针，不计进这两个分母。`evidence/068q2f/verify.py` 逐一校验命令和规则原始记录。两轮 `python -m tools.review_quality_068_q3 --out <新目录> --compare <上一轮目录>` 仍按默认策略，[380 项对照](../outputs/review/068q2f/after/report.html)差异为零，包含原先默认放行的一条。严格模式的五组读数不可外推到全开发集。

```powershell
boardwise review demo.enet --strict-resistors --json strict.json
```

`focused-c00dad850d` 通过 55 项，`focused-6bd6687a79` 通过 9 项。早期 7 项测试中，移除严格阈值有 5 红 2 绿，仅切断命令传参有 1 红 6 绿，隔离副本复原后散列相符。原始记录见 `evidence/068q2f/red.log`。最终联验见 [068Q5](review_quality_068q5.md)。
