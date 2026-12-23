# R2 triage disposition 与 contextHash 自动重开 — 集成锁合同

批次：`r2-triage-disposition-1223`；分支：`task/r2-triage-disposition-1223`；基线：`774df9879b284ec9a98aeaaf2d5e97fe765c59b3`。
本批独占集成锁域：`src/boardwise/cli.py`、`src/boardwise/engines/checkup.py`、`src/boardwise/engines/reviewfinalize.py`、`src/boardwise/commands/review.py`、`contracts/cli/v1.json`；新增测试与证据只在 `tests/test_r2_triage_disposition.py`、`docs/verification/r2-triage-disposition/**`。

## 1. 不变量（向后兼容）

- `TRIAGE_VERDICTS = ("有益", "有害", "无害")` 不变；`TRIAGE_UNJUDGEABLE = "needs-manual"` 不变；`TRIAGE_VERDICT_CHOICES` 仍为四词。
- 旧 `warning-triage.json` 条目没有 `disposition` 键时：读取、合并、`warning_triage[]`、`completion` 的既有键与值、`warningsPendingTriage` / `warningsNeedsManual` / `manualReviewRequired`、`summary.conclusion`、`summary.exitCode`、进程退出码、`report.md` 与命令 stdout/`--json` 形状与基线逐键一致；不新增键、不改措辞。
- `needs-manual` 仍是 pending：`triage_slot_is_closed` / `triage_slot_is_manual` 不改；它永远不进入有效 disposition 计数，也永远不因 disposition 变 closed。
- ERROR、宿主 DRC 不完整、`incomplete` 硬结论、191A `acceptedUnknown` 既有逻辑一律不改；既有已分诊计数口径不改。
- 只有非 `needs-manual` 且 `triage_slot_is_closed` 成立的槽位才能携带有效 disposition。

## 2. 公开字段 schema（版本化）

### 2.1 `warning-triage.json` 条目可选键 `disposition`（`boardwise.triageDisposition/1`）

```json
{
  "schema": "boardwise.triageDisposition/1",
  "kind": "explained",
  "reason": "<非空白字符串>",
  "actor": "ai",
  "contextHash": "<64 位小写 hex>",
  "createdAt": "2026-12-23T10:00:00+0800"
}
```

严格校验（读侧与写侧同一判定，`engines/checkup.py:triage_disposition_problem`）：

- 必须是 JSON 对象，键集合**恰好**为 `schema/kind/reason/actor/contextHash/createdAt` 六键（多键、缺键都非法）。
- `schema` 必须逐字等于 `boardwise.triageDisposition/1`。
- `kind` 只能是 `explained` 或 `accepted`；其他词（含大小写变体、空、非字符串）非法。
- `reason` 必须是字符串且 `strip()` 后非空。
- `actor` 只能是 `engineer` 或 `ai`；`kind=accepted` 时还要求 `actor=engineer`（AI 不能替工程师接受，仿 191A）。
- `contextHash` 必须是字符串且匹配 `^[0-9a-f]{64}$`。
- `createdAt` 必须是非空字符串且可被 `datetime.fromisoformat` 解析（CLI 写 `time.strftime` 的 `%Y-%m-%dT%H:%M:%S%z`）。
- 槽位当前 verdict 为 `needs-manual`（或不属于三词 / 不可受理）时，带任何 disposition 都非法/被拒收；该行仍 pending 并计入 `warningsNeedsManual`。

读侧遇到非法 disposition：不认作已处置、不挂到槽位，记入 `invalidDispositions` 并对外披露；条目原样留在侧车，不删不改。

### 2.2 `contextHash` 算法（`boardwise.triageContext/1`）

报告没有全局输入身份/归档摘要字段，且 `triage`/`triage-batch` 是纯文件操作、不重读工程；因此按任务书回退口径：对**该条 warning 槽位的稳定披露字段 + 判决词**做规范 JSON 哈希，不另造文件哈希体系。

```python
payload = {
  "schema": "boardwise.triageContext/1",
  "key": str(slot.get("key") or ""),
  "verdict": verdict,                 # 合并/写入后的判决词（三词之一）
  "source": str(slot.get("source") or ""),
  "severity": str(slot.get("severity") or ""),
  "count": slot.get("count"),         # 原样（JSON null/number）
  "text": str(slot.get("text") or ""),
  "textUnavailable": str(slot.get("textUnavailable") or ""),
  "rule_id": str(slot.get("rule_id") or ""),
  "attribution": slot.get("attribution") if isinstance(slot.get("attribution"), dict) else {},
  "evidence": slot.get("evidence") if isinstance(slot.get("evidence"), list) else [],
}
canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
contextHash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

不进入哈希的字段：`reason`（triage 理由）、`disposition` 自身、`createdAt`。因此：同一 warning、同一 verdict、同一稳定披露内容与证据引用 → 哈希一致，保持有效；warning 文本/归属/计数/严重级/证据引用/rule_id/key 或 verdict 变化 → 哈希不匹配 → 自动重开。

### 2.3 报告披露（仅当存在有效/重开/非法 disposition 时出现；旧报告不新增键）

`report.warningDispositionSummary`：

```json
{
  "schema": "boardwise.triageDispositionSummary/1",
  "explained": 1, "accepted": 1, "dispositioned": 2, "reopened": 1, "invalid": 1,
  "explainedRows": [{"key": "...", "schema": "boardwise.triageDisposition/1", "kind": "explained", "reason": "...", "actor": "ai", "contextHash": "...", "createdAt": "..."}],
  "acceptedRows": [{"key": "...", "...": "六键同左"}],
  "reopenedDispositions": [{"key": "...", "kind": "accepted", "storedContextHash": "...", "currentContextHash": "..."}],
  "invalidDispositions": [{"key": "...", "problem": "<具名原因>"}]
}
```

- `dispositioned = explained + accepted = len(explainedRows) + len(acceptedRows)`；`reopened = len(reopenedDispositions)`；`invalid = len(invalidDispositions)`。
- `report.completion.warningDisposition = {"explained": n, "accepted": n, "reopened": n, "invalid": n}`（同条件出现）。
- 有效 disposition 同时挂在对应 `report.warning_triage[].disposition`；无效/重开的不挂（槽位只保留 verdict/reason）。
- `report.md` 在「警告分诊」表后增加「处置披露（disposition）」小节：计数、有效行（key/kind/actor/reason/contextHash/createdAt）、`reopenedDispositions` 与 `invalidDispositions` 条目标识。
- `checkup` 的 `source.notes`、`triage`/`triage-batch` 的控制台行在存在重开/非法记录时具名披露；无 disposition 时输出不变。

## 3. verdict / finalize 边界

- `accepted` 是工程师接受风险，不是审过：存在有效未重开 `accepted`（`completion.warningDisposition.accepted > 0`）时，原本会判 `complete` 的报告降为 `complete-with-open-items`；原本就是 `complete-with-open-items` 的保持；原本 `incomplete`（ERROR / 宿主 DRC 不可枚举 / 未审 / 标记待手册 / 架构缺失 / 覆盖缺口 / 封装对账未做等）保持 `incomplete` 且硬结论不改。
- `verdictWhy` 追加「N 条 warning 工程师接受处置（accepted disposition：接受不等于审过）」；`summary.conclusion` 同步追加 accepted 子句（保持 `conclusion` 为「无 ERROR」当且仅当 verdict 为 `complete` 的既有配对）；`summary.exitCode` 仍由 `_regate_exit_code` 依 verdict 重算（与 191A 同口径）。
- `explained` / `reopened` / `invalid` 不改 verdict、不改 conclusion 句子；只在 `warningDispositionSummary` / `completion.warningDisposition` / report.md / notes / 控制台披露。
- `needs-manual` pending 计数、`manualReviewRequired`、`warningsNeedsManual` 一字不改；手改 JSON 给 `needs-manual` 塞 disposition 不会减少任何 pending/manual 计数，并进 `invalidDispositions`。
- `review finalize` / `--dry-run`：finalize 先从侧车重新合并 verdict + disposition（非法/重开同样分类），重算 `warningDispositionSummary` 与 `completion.warningDisposition`。在重算前捕获交付报告里存的 `report.warningDispositionSummary` 与 `report.completion.warningDisposition`；若与按侧车+槽位重算的结果不一致（例如手改 report.json 藏掉 accepted、或改侧车抹掉 disposition 而报告仍声明），报 `triage-disposition-summary-mismatch` / `triage-disposition-completion-mismatch` issue，exit 1 且零写入；`--dry-run` 在 issues 分支输出该 issue。若只是槽位缺少 disposition 而侧车与报告摘要一致，finalize 以侧车为准补回槽位并交付一致披露。dry-run 成功 JSON 仅在存在 disposition 时增加 `warningDispositionSummary`。

## 4. CLI 新可选参数与调用方

### 4.1 `boardwise triage`（`src/boardwise/commands/review.py:register_triage_parser` 注册，handler `cli._cmd_triage`）

新增可选参数（不传时旧行为完全不变）：

- `--disposition {explained,accepted}`：写入本条判决的处置。`explained` 不带 `--by-engineer` 时 `actor="ai"`，带 `--by-engineer` 时 `actor="engineer"`；`accepted` 必须显式带 `--by-engineer`，记 `actor="engineer"`。
- `--by-engineer`：`store_true`；只能与 `--disposition` 同用，单独传 exit 2 具名拒绝。
- `--reason` 已存在且必填非空白：`explained`/`accepted` 都要求；空白 reason 照旧 exit 2。

拒绝规则（均在写任何文件前，exit 2，具名 stderr，report/sidecar 字节不变）：

- `accepted` 未带 `--by-engineer`：`accepted 必须显式 --by-engineer`。
- `--by-engineer` 无 `--disposition`。
- 当前判为 `needs-manual`（本轮 `--verdict needs-manual`）同时给 `--disposition`：拒绝写入关闭性 disposition，说明 `needs-manual` 需先人工给出三词判断或补证据（仍计 pending）。
- 词表外 `--disposition` 由 argparse choices 拒绝（exit 2）。

调用方：CLI 用户/AI；写 `report.json`（槽位 + completion + summary + `warningDispositionSummary`）、`warning-triage.json`、`report.md`、`board-report.md`。`--json` 仅在带 disposition 时新增 `disposition` 截图键；旧调用输出逐字节不变。

### 4.2 `boardwise triage-batch --input`（`cli._load_triage_batch` / `_cmd_triage_batch`）

批次行新增可选键（不出现时旧行为完全不变）：

- `"disposition": "explained" | "accepted"`：字符串，其他值整批 exit 2。
- `"byEngineer": true | false`：JSON 布尔；未给按 `false`。只能和 `disposition` 同用。
- `accepted` 必须 `byEngineer: true`（记 actor engineer），否则整批 exit 2、零写入；`explained` 默认 actor ai，`byEngineer: true` 记 engineer。
- `verdict == "needs-manual"` 且带 `disposition`：整批 exit 2、零写入。
- 其余旧规则（key/reason/verdict 非空、词表、重复 key、逐条可受理、原子写入）不变；contextHash 用报告中匹配槽位（同一 key 多槽位取第一条，与既有「同一 key 同一 warning」口径一致），verdict 取该行值。

### 4.3 `contracts/cli/v1.json`

由 `python tools/cli_contract.py --write` 官方重生成；diff 只应出现 `triage` 新增 `--disposition`、`--by-engineer` 两个可选节点（以及工具自动写入的必然后果）。受影响合同测试：`tests/test_540c_contracts.py`。

## 5. 行为基线、回退方式、兼容矩阵

基线：`focused` 点名 `test_063_warning_triage.py` `test_070_triage_key.py` `test_537b_triage_manual.py` `test_537d_triage_batch.py` `test_537d_finalize_validation.py` `test_537d_finalize_cli.py` = 268 passed / 0 failed。

回退：本批全部改动限定在白名单五文件 + 新测试/证据；回退按本批 commit 逐笔 `git revert`（或在集成时整批不合并）即可恢复基线；无迁移、无资产/夹具改动、无新模块。

| 维度 | 本批覆盖 | 证据 |
|---|---|---|
| 离线 `.epro2`（`checkup --file`） | 覆盖：用仓内既有公开测试 fixture 只读跑 checkup → triage → 重算 | 新测试消费者① |
| 离线 `.eprj3` | 未单独跑本批新用例；沿用既有 063/537d 回归 | 既有回归 |
| 单板 / 多板 | 单板由新测试覆盖；多板沿用既有回归（disposition 只按槽位 key/哈希计数，不含 per-board 算术） | 既有回归 + 代码路径 |
| live / bridge / 真机 | **未涉及、未覆盖、不承诺**；本批纯离线文件命令，`allow_bridge=false`，未调用 bridge | — |
| Windows 路径/CRLF | 覆盖新写 sidecar/report 走既有 writer；未额外改换行策略 | 既有回归 |

## 6. Negative control（不该变的必须不变）

1. 旧侧车（无 disposition）：`triage`/`triage-batch`/`checkup` 的 `completion` 既有键值、`warning_triage[]`、退出码、stdout/`--json` 与基线一致；报告不出现 `warningDispositionSummary` / `completion.warningDisposition` / report.md 处置小节。
2. `TRIAGE_VERDICTS` 仍是三词；`TRIAGE_UNJUDGEABLE` 值不变。
3. `needs-manual`：CLI 带 `--disposition` 被 exit 2 拒绝且零写入；手改侧车「needs-manual + 形状合法且哈希匹配的 disposition」仍计入 `warningsPendingTriage` 与 `warningsNeedsManual`，且出现在 `invalidDispositions`，绝非零 pending。
4. `accepted` 未带 `--by-engineer` / 批次未 `byEngineer:true`：exit 2、报告与侧车字节不变；手改 disposition actor=ai 的 accepted 判非法。
5. 非法 disposition（坏 schema / 空 reason / 坏 kind / 非 64 hex / 缺键 / 多键）：读取时不认作已处置，进 `invalidDispositions`，不会静默变干净。
6. `accepted` 有效：原本 `complete` → 最多 `complete-with-open-items`，绝不 `complete`；原本 `incomplete` 或带 ERROR 保持 `incomplete`/ERROR；宿主 DRC 不可枚举等硬结论不变。
7. `contextHash` 一致且条目身份/verdict 不变 → 保持有效（不误重开）；哈希不匹配（verdict 或 warning 稳定字段变化）→ `reopenedDispositions` 计数与 key 披露、不计入有效 disposition；accepted 重开后 `complete-with-open-items` 回到原本 `complete` 口径。
8. finalize / dry-run：报告披露与侧车/槽位重算不一致 → 具名 issue、非零退出、零写入（dry-run 同样 fail）；既有 `test_537d_finalize_validation.py`、`test_537d_finalize_cli.py` 不改全绿。
9. 治理：`test_owner_rules.py`、`test_agent_governance.py` 全绿；无新 `.py` 模块入库；`tests/fixtures/` 与热文件零改动。
