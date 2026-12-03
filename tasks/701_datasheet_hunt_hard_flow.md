# 701：器件资料获取升级为审查硬流程

## ① 前因后果

555 已交付 `parts hunt` / `boardwise_parts_hunt`，但合同把联网获取留给 Agent 显式调用；`checkup` 工具面没有硬后续，正式审查仍可能直接把几十颗 `needs_datasheet` 交给工程师。岳 2026-12-01 明确要求“把它升级为硬流程”。目标不是保证每颗都找到，而是保证最终交付前每颗都有真实的获取尝试或具名人工出口；不得用“调用过一次 hunt”冒充搜索与读册已完成。

## ② 当前树与基线

- 主仓 `E:/boardwise`，开工 HEAD `80d31f2`，混合工作树。审查线 697/698/699 与绘制线 700 系均有未提交改动。
- `src/boardwise/cli.py` 只允许改 `parts hunt` 私有 helper / 注册执行段；`commands/review.py` 只允许改 hunt parser。`dsh-plugin/src/index.ts`、`parts-hunt.ts` 及生成物有审查线在途改动，必须逐 hunk 保留。
- 旧 `answers`、`claims`、下载/缓存、audit、三档 facts trust、`checkup` 退出码与报告 verdict 全部冻结。硬闸证明的是“努力证据”，不把找不到变成通过，不代工程师签核。

## ③ 公开合同

### A. 分器件未解决尝试（701A）

新增 `parts hunt --apply-attempts PATH`，JSON 闭合列表，每行：

```json
{
  "designator": "U1",
  "lcsc": "C12345（可选）",
  "mpn": "MPN（可选）",
  "stage": "search | read",
  "reason": "为什么仍未解决",
  "evidence": ["实际查询词/检查过的来源，或读过的缓存文档与页码"]
}
```

- 至少一种 locator；`stage/reason` 必填，`evidence` 至少一条非空字符串；未知键、空 reason/evidence、错误类型均为输入 2，不写报告。
- 复用 `_hunt_match` 精确身份匹配，跨板同位号歧义不得选第一颗。无法匹配保留原行并追加具名拒因，不能静默成功。
- `search` 只适用于 `needs-search/service-unknown/pdf-unavailable/no-pdf-url/download-failed`；成功为 `search-unresolved`。`read` 只适用于已有缓存文档的 `no-facts/parse-failed/facts-rejected`；成功为 `read-unresolved`。不适用不得覆盖原 outcome。
- 两个新 outcome 只表示 **Agent 声明已尝试、仍需人工**，不写 shelf、不写 facts、不清 `needs_datasheet`、不改 verdict。`parts[].attempt` 仅在这两类行出现，含 stage/reason/evidence/trust=`agent-declared`；旧行不增加键。
- 在 answers/claims 后应用；重复 attempt、与已完成答案冲突或不适用均保留原行并给拒因。`hunt-plan.json` 不再把已声明 `search-unresolved` 的行写成未尝试。
- 四产物名称不变，`OUTCOMES/counts` 同步扩词表；无外呼的新增记录不写 audit 外呼行。

### B. DSH 硬流程（701B，后续小批）

- `boardwise_parts_hunt` 增加 `attempts` 数组并转交 `--apply-attempts`。
- `checkup` 后 `needs_datasheet` 非空时，最终（无 stage）`boardwise_review_finalize` 必须有同 Session、同 report 的 hunt exit 0 证据；initial/partial 检查点仍放行。
- hunt 的 `board.fromReport` 记录绝对路径与当时的完整 `needs_datasheet` 列表；最终 finalize 与当前 report 逐字段对拍。空 parts、`--limit` 截断、同目录重跑 checkup 后的新清单、缺该字段的旧 hunt 均不得解锁。覆盖按每块 `boards[]` 的 `(designator, mpn/lcsc)` 身份计算，同位号不同料不能只处理第一颗。
- CLI 在真实 checkup `source` 可用时先核对 hunt 输入与报告来源（离线文件绝对路径；live tier + projectUuid，测试无 uuid 时按既有 project 标签），不一致 exit 2、无外呼；成功才写 `fromReport.sourceMatched=true`。最小旧报告没有 source 时保留 CLI 兼容但缺该字段，DSH 最终闸不得解锁。
- 最终 finalize 的 `report.json` 缺失或不可读均为拒绝，避免 Session workingDirectory 与 CLI process cwd 不同时把真实漏审当成“无清单”。`needs_datasheet` 缺失/非数组/空数组仍保持旧 finalize 行为。
- 最新 hunt 产物中仍有 Agent 可推进的 outcome（未搜索、已下载未读、无效 claim、非离线的 deferred-online）时拒绝最终 finalize，拒因逐类给出 `answers/claims/attempts` 下一步。`search-unresolved/read-unresolved/no-identity` 的具名未解决证据允许最终 **incomplete** 交付，不得要求 facts accepted。
- 显式 `offline` hunt 是零外呼出口，豁免所有网络搜索组，但不豁免已有缓存文档的 read；最终报告仍按原 verdict，不得被描述成已联网搜寻。`present` 仍要求现有 Session receipt，阶段检查点语义不偷改。
- hunt exit 2、缺产物、fromReport 指向别目录、旧 Session 或其他目录的 hunt 均不满足。不得仅看“工具调用过”。

## ④ 文件域、验证与 negative control

A 仅：`src/boardwise/engines/hunt.py`、`src/boardwise/cli.py` hunt 段、`src/boardwise/commands/review.py` hunt parser、新 `tests/test_701_hunt_attempts.py`、`docs/parts.md`、`contracts/cli/v1.json`（仅官方生成器，若混入其他 drift 则留集成）、本任务书与 `.tmp_701a/` / `evidence/701/`。

B 仅：`dsh-plugin/src/parts-hunt.ts`、`review-tools.ts`、可复用阶段/交付闸及必要新模块、`index.ts`、对应 tests 与生成 `lib/`、`dsh-plugin/README.md`、两份同步 SKILL、`docs/review-sop.md`、本任务书与 `.tmp_701b/`。

禁改绘制线算法/文件、fixtures/reviewsets、真实设计、全局货架、其他线在途 hunks。零 git 写、零删除、零部署、零发布；不跑全量侦察。每批开工 cp 备份并记 SHA，至少两个因果变异先红后 cp+SHA 恢复。

A 聚焦：新测试 + 520/521/522/555/558 + owner/layer/doc-claims；B 聚焦：新测试 + parts-hunt/review-stage-gate/review-finalize/review-delivery/register/projection + typecheck/build。全量与真机留集成验收。

兼容矩阵：离线 `.epro2` 单/多身份由 520/555 夹具覆盖；live 仅 fake ladder，不声称真机；V3 宿主不支持政策不变；`.eprj2/.eprj3` parser 未改，本批不新增实测；普通器件覆盖，CBB 内部未覆盖；多板同位号不同身份必须反证不串料。重复 PCB、分歧库、报告 verdict 与绘制输出均不变。

## ⑤ 纪律

禁止把 attempt 当 machine_verified 或 verified；禁止自动写全局 shelf；禁止因为硬闸而强迫联网或编造 URL/引文。离线、无身份、真实找不到必须能诚实结案为未完成。不得新增第二套下载、搜索判定或 facts 闸。

## ⑥ 预算与交卷

每批一个 coder，≤40 步/30 分钟，结论≤1800字；实测命令→汇总行→差异、变异与恢复 SHA、未覆盖项。主代理亲看关键 diff、独立变异和 DSH 真实 projection 测试，未验收不得写完成。

## ⑦ 实际交付（工作树，主代理聚焦验收完成）

- **A（CLI）**：`--apply-attempts` 提供 `search-unresolved` / `read-unresolved` 与
  `attempt.trust=agent-declared`，不写 facts/货架/audit 外呼、不清 needs、不动 verdict。
  `board.fromReport` 记录绝对路径、完整 needs 和 `sourceMatched=true`；离线文件路径或 live
  tier/projectUuid 不一致在外呼前 exit 2，旧最小报告无 source 时不伪造来源证明。
- **B（DSH）**：`datasheet-flow.ts` 只拦无 stage 的最终 finalize。Session 内 hunt 必须 exit 0、
  产物在场、来源已核、完整 needs 逐字段相等，并按每块板的 `(designator, mpn/lcsc)` 覆盖；
  同位号不同 MPN/空身份、`--limit`、空 parts、旧清单、别 Session/目录均拒。未搜索/未读与无效
  attempt 逐类点名下一步；缺 `report.json` 也拒，避免 cwd 不一致静默放行。initial/partial 不拦；
  offline 只豁免网络搜索，不豁免本地 read；放行仅允许 incomplete 交付，不是板级通过。
- **公开文档**：`docs/parts.md`、`docs/review-sop.md`、两份同步 SKILL、`dsh-plugin/README.md`
  与 `tasks/review-line.md` 已更新为四阶段 + 来源/身份硬闸；两份 SKILL 逐字节一致。
- **挖洞与父级变异**：独立挖洞修复 offline 死锁、旧/空/截断清单、同位号不同身份、错来源和
  缺报告五类旁路。父级撤掉 Python 来源检查 → 3 failed/26 passed；撤掉 DSH sourceMatched 检查 →
  1 failed/31 passed；均 cp 恢复且 SHA-256 与备份一致（`ee8909ed…e5fd7`、`9003617c…5956`）。
- **最终实测**：Python 影响面 **310 passed**（701/520/521/522/555/558/540c/doc/owner/hygiene）；
  DSH **279 passed / 1 skipped**，其中 datasheet-flow **33 passed**，typecheck/build 通过；CLI
  合同匹配，`git diff --check` 无错误。真实 CH340 夹具 checkup 2 needs + offline hunt exit 0、
  0 外呼，`sourceMatched=true` 且 needs 逐字段相等。以上不是全量 Python，也未做真机。
- **未覆盖/待集成**：全量 pytest、connector、真机与发布闸未在本批执行；未提交、未部署、未发版。
