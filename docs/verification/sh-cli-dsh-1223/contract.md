# sh-cli-dsh-1223 合同、兼容矩阵与验证读数

工作树：`E:\boardwise\.tmp_wt\sh-cli-dsh-1223`，分支 `swarm/sh-cli-dsh-1223`，基线 `af45dd83d402fb2462062f01c1da29613d8e5533`。
全部改动为**新增可选参数**；默认 argv、默认输出与既有退出码不变。

## 1. 新参数合同

### A. `review finalize --dry-run` / DSH `boardwise_review_finalize({dryRun:true})`

- 选项挂在 `review` parser（`review finalize` 是 positional `file == "finalize"` 分派），`action="store_true"`, 默认 False。
- 复用正式路径的读取、重算（triage 侧车合并、`_apply_warning_triage`、`refresh_datasheets`、`_derive_checkup_report_sections`）、`validate_review_summary`、`artifact-*` 检查：**同一个 `issues` 列表、同一段构造代码**。dry-run 只在 `if issues:` 处把同一列表输出为 JSON（不再逐行打印），并在“gate is open”写盘块**之前**返回；成功路径不执行任何 `_write_*`、summary 写回或 `_write_finalize_receipt`。
- stdout 一个 UTF-8 JSON：`{"dryRun": true, "ok": bool, "issues": [...], "stage": "validation", ...}`；成功时另有 `verdict`/`exitCode`/计数与布尔预览字段 `receiptPreview.previewOnly=true, wouldSign=true`（仅布尔预览，不落盘）。
- 退出码：`ok=true` → 0；校验 issues → **1**（`REVIEW_FINALIZE_INVALID`，与正式 finalize 校验失败退出码相同）；不可用输入（含 `--dry-run --live`、缺 `--out`/`report.json` 等）沿用正式路径退出码 2/3。dry-run 的 JSON 只在完成读取进入校验后输出；输入不可用沿用既有 stderr + 退出码，且零写入。
- `--live` + `--dry-run` 被既有 mixed-flags 检查以 exit 2 拒绝，零写入、不连 bridge。
- DSH 插件：`dryRun` 为可选布尔，true 时 argv 为 `review finalize --out D --dry-run`；该分支在检查 projection/session 之前直接 `runBoardwise`，解析 stdout JSON 返回，**不读 finalize.json、不调用 `appendPluginRecord`**，因此不签发 `review-finalized` Session 收据、不改 projection、不推进 stage gate 或 HARD FLOW。exit 0 与 exit 1 都返回该 JSON；exit 2/3 抛错。`stage` 仍会附带 `--strict-partial`，仅作为校验参数。

### B. `parts hunt --cache-only` / DSH `boardwise_parts_hunt({cacheOnly:true})`

- 选项挂在 `parts hunt` parser，`action="store_true"`, 默认 False。`--offline --cache-only` 同时允许。
- 跳过 `_pdf_runtime_problem()` 预检（`if not args.offline and not cache_only:`）；executor 的 `pdf_text` 换成调用即抛错的守卫；stage one 每一行仅当 `cache.read_pages(identity) is not None` 时才把 cache 传给 `hunt.execute(..., offline=True)`，否则传 `cache=None`，于是走既有 offline deferred/no-document/no-identity/needs-search 分支，绝不会进入 `_from_cache()` 的 `pdf_text(pdf_path)` 路径。`_pdf_text`、`_fetch_url`、`urllib_product_fetcher` 均零调用；audit 0 行。
- stage three `--apply-facts`、stage four `--apply-attempts`、四件产物（report/plan/md/audit）与 candidates/shelf 写出逻辑照常执行；返回码与正常 hunt 一致（成功写报告为 0）。缓存页文本可接受 claims 并写 `facts-accepted`。report 增加可选 `board.cacheOnly = true`（仅 cache-only 时出现）；`board.offline` 仍只反映 `--offline`，默认输出形状不变。
- `--live` 与 `--offline/--cache-only` 互斥（exit 2）。
- `_pdf_runtime_problem()` 保留全部原有子串（含 `` `<python>` `` 占位），追加：当前 `os.getcwd()`、解析出的解释器绝对路径、可复制安装命令 `& "<resolved>" -m pip install pypdf`、设置命令 `$env:BOARDWISE_PDF_PYTHON='<resolved>'`。
- DSH `cacheOnly` 透传 `--cache-only`；`offline`/`claims`/`attempts`/`cacheOnly` 描述明确：基于已缓存页面文本提交 `claims`/`attempts` 传 `cacheOnly:true`（或 `offline:true`）零外呼核对并落盘，不触发 pypdf 预检；`cacheOnly` 还会用缓存事实刷新四件产物而不下载。

### C. DSH `boardwise_review_read({compact, limit, offset})`（纯插件本地，CLI 无新 flag）

- `compact` 默认 false；不传 `limit`/`offset` 时返回对象与基线逐字节一致（`JSON.stringify` 相同，测试负控）。
- `compact:true`：`section=coverage` → `status`/`verdict`/`missingSections`、各顶层子项 `counts`（数组 count / 对象 keys）、递归收集 `ok===false` / `complete===false` / 非正向 `status` 的 `anomalies`，按 `limit/offset` 切片并给 `total/hasMore/nextOffset`；`section=findings` → warning 计数、`findings.total` 与切片、`hasMore/nextOffset`，每行保留 `rule_id`/`severity`/`board`/截断 `message` 与 target/ref 类字段（designator/net/pin/page/targets 等），去掉长噪声与重复 `warning_triage`。
- `limit` 默认 20、整数 1..200；`offset` 默认 0、非负整数；两者仅在 `compact:true` 时允许，否则 spawn 前拒绝。argv 始终是历史 `review-read --out D --section S --json TMP`。

## 2. 共用 issues 计算的证明方式

- 代码事实：`_cmd_review_finalize` 的 `issues` 在 dry-run 分支之前由同一段代码构造（render-errors、`validate_review_summary`、artifacts）；dry-run 失败分支只做 `json.dumps(issues)` 后同步返回同一个 `REVIEW_FINALIZE_INVALID`。
- 行为事实：新测试用同一份 synthetic review 目录，分别断言正式 finalize 与 `--dry-run` 的判定（成功/篡改 one-liner 触发 `summary-conclusion-mismatch`），且 dry-run 前后目录所有文件 SHA-256 映射完全一致、无 `finalize.json`。
- 变异：M1 把成功 dry-run 守卫改为 `if False and dry_run:` 后，`test_dry_run_ok_is_exit_0_json_and_zero_writes` 红（详见 `mutation.md`）。
- DSH 收据安全：真实 Session + 真实 projection 的 vitest 断言 dryRun exit 0/1 后 `session.seq === 0`、`stateOf(...).receipts` 仍为 `{}`、结果无 `sessionRecord`；dryRun 分支在 receipt 读取与 `appendPluginRecord` 之前返回。

## 3. 兼容矩阵

| 维度 | 结论与覆盖 | 证据/边界 |
|---|---|---|
| V3 / V4 | 未做实机或编辑器覆盖；finalize 校验的是已交付的 `report.json` + summary + 引用证据，不读工程版本；`--live`+`--dry-run` 直接 exit 2；cache-only 不走 bridge/在线模型 | synthetic 交付夹具；`allow_bridge=false`；无 bridge 调用 |
| 离线 `--file` | 覆盖：dry-run 零写；cache-only 零外呼/零 pypdf，四件产物与 0 行 audit；默认路径预检仍调用一次并 exit 2 | `tests/test_sh1223_cli_dryrun_hunt.py` 8 passed |
| 在线 `--live` | **未覆盖**（本批禁 bridge/真机）；默认在线逻辑未改；`--live --cache-only` 拒绝 exit 2，`--live --dry-run` 拒绝 exit 2 | 仅源码/参数契约；无实机读数 |
| 单板 | 覆盖：synthetic 单板、单颗 U2（C601651/MPN）用缓存页文本通过 `--apply-facts` | 新测试 |
| 多板 | **未新增测试**：本批未改 `_hunt_parts`/`_hunt_match`/板级身份逻辑；缓存键仍由 C 号优先、否则 MPN 决定，跨板同身份共享缓存是既有行为；同设计号不同身份仍按既有规则配对 | 风险披露：未新增多板 fixture |
| 普通器件 | 覆盖：合成 U2 普通器件的缓存文本 claims 通过六道闸；无 identity/MPN-only 走既有 offline outcome | 新测试 + 既有 701 套件 |
| CBB | **未覆盖**：不新增/不改 CBB 层级或子电路逻辑；cache-only 复用既有 `_hunt_parts` 分类 | 风险披露 |

## 4. 反向声明（本批未改变）

- **重复 PCB 不双审**：未改 review/checkup/PCB 审查、几何或去重逻辑；cache-only 不做 PDF 重提取，只读已存在的 pages JSON；同一缓存项不会引发第二次审查或外呼。
- **分歧库不串板**：未改共享 parts 库、货架写入或 `_hunt_match`；`--shelf` 仍只在显式给出时写；缓存键不含板名，按器件身份（C号/MPN）复用，不会因板名/目录把事实写到另一块板。分歧库合并语义未改动。

## 5. 验证读数（本树）

- Python 聚焦（受控入口，workdir=worktree）：
  `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_sh1223_cli_dryrun_hunt.py tests/test_537d_finalize_cli.py tests/test_520_parts_hunt.py tests/test_701_hunt_attempts.py tests/test_dsh_plugin_sync.py tests/test_540_cli_review.py`
  → 汇总行 `L1 focused passed  26.3s  ...\focused-f04d6e7a2a\result.json`，`175 passed`，exit 0。变异恢复后新测试文件复跑：`8 passed in 5.24s`，`L1 focused passed  6.03s`，exit 0。
- DSH：`npm run typecheck` → `TYPECHECK_EXIT=0`；`npm run build` → `BUILD_EXIT=0`；
  `npx vitest run tests/parts-hunt.spec.ts tests/finalize.spec.ts tests/review-tools.spec.ts tests/cache-compact.spec.ts tests/delivery-gate.spec.ts`
  → `Test Files  5 passed (5)` / `Tests  85 passed (85)`，`VITEST_EXIT=0`。
- 构建注意：`tsc` 对若干无关 `lib/*` 产生仅行尾（LF/CRLF）差异；已把非白名单/未改内容的 lib 产物还原为 HEAD 原字节，**未提交** `lib/index.js`、`lib/types/index.d.ts` 或任何白名单外文件；最终提交只含白名单内容。`node_modules` 为指向共享目录的目录联接，已保留在原地、未运行安装或删除。
