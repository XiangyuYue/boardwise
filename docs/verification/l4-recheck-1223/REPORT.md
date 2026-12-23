# R4② L4 既有管线在当前代码上的只读复评与真值缺口核实（r4-l4-recheck）

- 任务分支 / worktree：`task/r4-l4-recheck` / `E:\boardwise\.tmp_wt\r4-l4-recheck`
- 复评代码基线（本 worktree HEAD，与开工时本地 `main` 一致）：`d6842f37cd55929c1070687d62ffbdb402c6a80b`
- 工具版本与规则指纹（`review-eval` 自报 `provenance`）：当前 `tool=0.6.9-rc.2`、`ruleset=ca5d0b86`、`rule_count=24`、`rulebody=b177dca4`；对比 12-15 `l4_next` 封存为 `0.6.7` / `a0c5e0a0` / `rule_count=23` / `c27abdad`。
- 本批性质：**只读复评与证据交付**。未修改 `src/`、`tools/`、`tests/`、`reviewsets/`、`blocklib/parts.json` 或任何 `evidence/` 封存文件；未伪造或新写任何工程师签核标签；未改任何评分函数。L4 结论仍为 **`l4Passed: false`（未通过）**。

## 0. 复算命令（主代理可直接复制执行）

在任务 worktree（`E:\boardwise\.tmp_wt\r4-l4-recheck`）下用 PowerShell 执行。脚本从自身路径推导 worktree 根 `WT`，从 `E:\boardwise\evidence\...` 只读取封存证据；脚本内部会把 `sys.path` 前两项设为 `<WT>/src` 与 `<WT>/tools` 并断言 `boardwise` 与三份 L4 脚本均加载自 `<WT>`，同时自动把 `BOARDWISE_HOME` 设为 `<WT>/.tmp_l4/home`、`BOARDWISE_NO_AUTO_DAEMON=1`、`BOARDWISE_RUST_REVIEW=off`（外层命令仍显式写全以便核对）。

```powershell
$wt = 'E:\boardwise\.tmp_wt\r4-l4-recheck'   # 合入 main 后也可在 E:\boardwise 下执行（WT 自动等于脚本所在仓库根）
Set-Location $wt
$env:PYTHONPATH = "$wt\src;$wt\tools"
$env:BOARDWISE_NO_AUTO_DAEMON = '1'
$env:BOARDWISE_RUST_REVIEW = 'off'
$env:BOARDWISE_HOME = "$wt\.tmp_l4\home"
$env:PYTHONUTF8 = '1'

# 1) 完整复评（重算三批 + 归档回放 + 历史签核样本，重写本目录 recheck-summary.json 与 before/after 哈希清单）
& E:\boardwise\.venv\Scripts\python.exe -B docs/verification/l4-recheck-1223/probes/run_recheck.py

# 2) 只读自检（重新实算全部批次并与已提交 recheck-summary.json 的关键字段比对）
& E:\boardwise\.venv\Scripts\python.exe -B docs/verification/l4-recheck-1223/probes/run_recheck.py --verify docs/verification/l4-recheck-1223/recheck-summary.json
```

**单次运行时长与超时提示**：每次完整实跑（含 `--verify` 的内部重算）实测耗时约 **201–204 秒**。其中三批评分本身仅约 **1.5 秒**（见 §4 计时），绝大部分时间花在原生归档回放 `review_l4_acceptance.replay` 与 `review_l4_next.detail` 各自对 15 份归档夹具完整调用一遍 `power_review`（各约 **92–95 秒**）。这一耗时与 12-15 历史封存 `evidence/l4_next/eval/archive.json` 的逐文件 `ms` 同量级（3 个大板当时即分别为 42.8s、24.5s、11.5s），属管线固有耗时而非环境异常。因此调用 shell 时单条命令超时请给 **≥280 秒**（或显式后台 job 并 `job_output` 等待），不要用默认 120 秒超时截断。脚本内评分全程单进程（禁 multiprocessing / 线程池），仅原生保护闸取证顺序启动过 2 个极短子进程（各 <7s、均在写评分结果前退出），无并发 fan-out。请不要同时并发跑两个普通模式实例（原生 `save` 对各自新建的 `run_id` 目录无冲突，但普通模式最后写同一跟踪 JSON）。

## 1. 为什么当前代码重跑后执行率/相符率上升（或与某历史值不同），也不等于 L4 通过

1. **「8/14」本来就不是得分，而是首轮补测的执行率 8/14。** `outputs/review/l4/acceptance.md` 原文把首轮「独立补测」记为「执行率 8/14 · 57.14%、相符 8/8、相异 0、未判定 6、P1 执行 2/2、已执行例外误报 0/4」。即 14 个预先标注项里只有 8 项给出了程序判断，已判断的 8 项全对，6 项未判定（执行率未达协议 ≥95% 目标）。到 12-15 `l4_next` 时，同一批已见补测回归已变为 **13/14 执行、13/13 相符**（未判定 1）。本次在当前代码上实跑得 **13/14、13/13**，与 12-15 封存逐行完全一致，**并没有比 12-15 再涨**；它比 12-15 之前的 `8/14` 多出的 5 项是 12-15 已经确认并解释过的历史修复结果（见 §4.2）。
2. **fresh 批的唯一一次独立首次盲测原值仍是 8/9（88.89%）执行、7/8 相符，低于 95% 执行率目标。** 12-15 新取 2 张公开 KiCad 电源页首次封盲：执行 8/9（88.89%）、已执行相符 7/8（87.5%）、不符 1（D2.2）、未判定 1（U9）。随后开发者**解封了这 9 行标注**并据此改了两处代码：D2.2（LED 阴极接地、阳极经 R5 的 10 kΩ 接 U2.5 `+3V3` 后确认为负载角色）与 U9（TPS40305 驱动 Q1/Q2、开关节点经 L1 输出，识别为 `regulator` 降压控制）。解封后同一批即达 9/9 执行、9/9 相符。
   本次在当前代码上重跑 fresh 得到 **9/9 执行、9/9 相符**，与 12-15「解封后修复回归」封存逐行一致（`deltaPrimary` 为 `[]`）；与首封盲测原值相比变化的两行**恰好只有** `c01-d2-anode-load`（D2.2，mismatch→match）与 `c02-u9-module`（U9，unscored→match regulator）。这说明当前代码没有回退当年的两处修复，**但这批样本的答案已在开发期被读过并用于调代码**，按 `tasks/l4_m9.md` 第 3 行「既往回放样本、派生变体、已用于调参的设计家族均不算首次盲测」、`tasks/l4_next.md` 第 5 行「既往归档和两个已见批次只参与开发回归」以及 `l4_next/acceptance.md` 第 85 行「`fresh` 是固定的脚本参数，重复执行都只算回归」，它只能叫**解封后开发回归**，绝不能冒充新的独立首次盲测，更不能拿 9/9 替换历史首封的 8/9。
3. **高风险召回与例外误报的分母仍然为 0，且不能用观察项凑分母。** `tasks/l4_m9.md` 第 14 行规定：「合法例外与正常观察分开，后者不得充当误报分母。无分母不算百分比……参考目标为关键项执行率至少 95%、高风险缺陷召回至少 95%、已评估例外误报低于 5%，另核对证据完整性。缺适用的真值不判达标。」`tasks/l4_supplement.md` 亦明令「不得从观察项推算缺陷召回或例外误报」。三批清单实际标签构成：
   - `first`：`observation=37`、`gap=4`（P1 20 项全部是观察/缺口类，无一条 P0/P1 `label=defect`，exception 为 0）；
   - `second`：`observation=10`、`exception=4`（defect 为 0；4 条例外来自同一项目、同一规则、同系列器件且已用于开发，`l4_next/acceptance.md` 第 18 行明确「不能替代新样本」）；
   - `fresh`：`observation=9`（defect=0、exception=0）。
   因此原生 `aggregate` 算出的 `high_risk_recall` 在三批上全部是 `{"n": 0, "d": 0, "rate": null}`；first 与 fresh 的 `false_positive` 也是 `{"n": 0, "d": 0, "rate": null}`；只有 second 在历史复用的 4 条例外上给出 `{"n": 0, "d": 4, "rate": 0}`（0/4 且 4 条均已执行，`unscored_exceptions=0`），按协议与历史报告口径都不能推断总体误报率 <5%。本汇总顶层 `highRiskRecall` 与 `exceptionFpr` 按 L4 验收独立新真值口径均记 `numerator=0, denominator=0, rate=null, status="missing-ground-truth"`。
4. **三批标注均为独立机器标注，不是工程师签核。** 三份 `manifest.json` 的 `annotator` 分别为 `independent-blind-annotator`、`independent-second-blind-annotator`、`blind-next`；`l4_next/acceptance.md` 第 9 行原文「独立机器标注未经过工程师签核」。协议 `tasks/l4_m9.md` 第 3 行要求「机器独立复核和工程师签核分别登记」。没有工程师签核的独立新真值，机器标注执行率/相符率再高也不满足 L4 验收条件。

## 2. 管线合同核实（先读源码再下结论，行号均对当前 worktree 文件）

### 2.1 `freeze` 是写盘还是纯内存？

- `review_l4_acceptance.py:32-38` 的 **`freeze()` 是纯内存函数**：只对 `ROOT/src/boardwise/**/*.py`、`ROOT/tools/review_l4_acceptance.py`、`ROOT/tasks/l4_m4.md`…`l4_m9.md`、`ROOT/contracts/module-owners.json`、`ROOT/tests/test_power_m*.py` 以及 `default_library_paths()` 货架逐个算 SHA-256，返回 `dict(files=..., shelves=..., manifest_sha256=SEAL)`，**不写任何文件**。
- 会写盘的是 `review_l4_acceptance.py:224-244` CLI `__main__` 中的 `if args.action=='freeze':` 分支（第 231–234 行）：`args.out.mkdir(parents=True, exist_ok=False)` 后 `save(args.out/'version.json', freeze())`。本批**从未执行** `review_l4_acceptance.py freeze` 或 `review_l4_next.py freeze`，也未调用任何会把冻结文件写出覆盖的路径。`review_l4_acceptance.py:202` 的 `replay()` 等评分函数本身也不调用 `freeze()`；版本比对只发生在 CLI `__main__`（第 236–244 行）和 `review_l4_supplement.marker` / `review_l4_next.marker` 中。
- `review_l4_next.py` 的 `marker()`（第 22–35 行）同样是只读校验+返回字典：第 23 行校验 `BASE`（`evidence/l4_next/baseline.json`）sha256 固定为 `801044d3…`；第 26–27 行在 `freeze()` 基础上把 `EXTRA` 10 个文件摘要并入 `version['files']`；第 28–31 行再单独核对 5 个协议/货架文件与基线一致；第 32–33 行核对货架列表一致；第 34 行附上三个 seal。注意 `BASE` 是模块 import 时由 `ROOT` 拼好的常量（第 13 行），改 `nxt.ROOT` 不会自动更新 `nxt.BASE`（实测验证）。

### 2.2 函数签名、输入输出与写盘行为清单

| 函数（文件:行号） | 签名 | 读取 / 计算 | 返回值 | 是否写文件（写到哪里） |
|---|---|---|---|---|
| `acc.freeze`（`tools/review_l4_acceptance.py:32`） | `freeze()` | 读 `ROOT` 下源码/协议/测试文件与 `default_library_paths()` 货架字节算 sha256 | 版本字典 `files/shelves/manifest_sha256` | **否**（纯内存；仅 CLI `freeze` 分支写 `out/version.json`） |
| `acc.blind`（`tools/review_l4_acceptance.py:172`） | `blind(manifest, out)` | 校验 `digest(manifest)==SEAL`；读 `ROOT/evidence/l4_review/baseline.json` 的 `archive`；`validate` 核对每个 case 路径、sha256、字段合法性；逐 case 调 `capture`（不跑 `check_designators`）并再次核对源文件 sha256 未变；`aggregate` 汇总 | `None`（内部 `print` summary JSON；结果落盘） | **只写传入的 `out` 内**：`out.mkdir(exist_ok=False)`（自建目录）、`case-{i}.json`、`summary.json`（`save` 用模式 `'x'` 排他创建，重名报错） |
| `acc.replay`（`tools/review_l4_acceptance.py:202`） | `replay(out)` | 遍历 `ROOT/tests/fixtures` 的 `*.epro2` 与 `board24v.enet`，`_load_model` + `power_review` | `None`（打印 `archives 15 distinct 14` 类信息） | **只写 `out/archive.json`**（不调用 `freeze()`，版本闸在 CLI 第 236–238 行） |
| `sup.evaluate`（`tools/review_l4_supplement.py:50`） | `evaluate(manifest, out, seal)` | 读 `ROOT/evidence/l4_review/baseline.json` 的 `archive` + `ROOT/evidence/l4_review/first/blind/case-*.json` 的 sha256 作排除集；校验 `digest(manifest)==seal`；`validate` 后逐 case `capture` + `check_designators`（补测位号唯一性执行判据），再核源文件 sha256 | `None`（内部 `print` summary JSON；含 `labels` 计数） | **只写传入的 `out` 内** `case-{i}.json`、`summary.json`；**不自己建 `out`**（调用方须先 `mkdir`，对应 `review_l4_next.py:133,141`） |
| `acc.aggregate`（`tools/review_l4_acceptance.py:78`） | `aggregate(rows)` | 纯内存汇总 `rows` | 总表及分 metric 汇总，`execution`/`agreement`/`high_risk_recall`/`false_positive` 均为 `{n,d,rate}`（`d=0` 时 `rate=None`），另有 `unscored_exceptions`、证据完备率 | **否**（纯函数） |
| `acc.score`（`tools/review_l4_acceptance.py:41`） | `score(item, report, refs, findings, executed, errors)` | 纯内存按单个标注行与 `power_review` 证据 / findings / `OutcomeRule` 已执行集合比对 | 单行字典（原字段 + `executed/actual/proof/correct/status`；`status` 为 `match`/`mismatch`/`unscored`） | **否**（纯函数） |
| `acc.capture`（`tools/review_l4_acceptance.py:98`） | `capture(path, case)` | `_load_model(path, view='schematic', product_only=True)` → `run_review`（收 ERROR/WARN findings 与 `rule_errors`）→ `power_review` → 逐 item 调 `score`（含 `OutcomeRule` 逐对象 OK 判 `executed`） | 单行 case 结果字典（`rows/review/findings/rule_errors/time_ms` 等） | **否**（自身不落盘，由 `blind`/`evaluate` 写返回值） |
| `sup.check_designators`（`tools/review_l4_supplement.py:24`） | `check_designators(file, rows, report)` | 对无 pin 的 `conn-duplicate-designators` 行，单板且规则未报错时跑 `DuplicateDesignators().outcomes(model)`；仅整板唯一性 OK 或该位号 VIOLATION 与报告一致时改写该行 `executed/actual/correct/status/proof` | `None`（原地更新 `rows`） | **否**（只重新读模型文件） |
| `sup.marker`（`tools/review_l4_supplement.py:17`） | `marker(version, seal)` | 比较 `freeze() != read(version)` | 相符时返回身份字典（version/evaluator/manifest/protocol sha） | **否**；不符时抛 `RuntimeError('review build changed')` |
| `nxt.marker` / `nxt.novel`（`tools/review_l4_next.py:22,38`） | `marker()` / `novel(manifest)` | `marker` 做上述基线/协议/货架只读校验并返回版本字典；`novel` 校验 fresh manifest sha=FRESH、`baseline['seen']` 去重、公开 https 仓库非既往、至少两仓库/两族/两用途 | 版本字典 / 2 个来源元数据列表 | **否**（只读；`novel` 返回的列表与封存 `evidence/l4_next/eval/fresh/sources.json` 实测完全相等） |
| `nxt.detail` / `nxt.summary`（`tools/review_l4_next.py:61,93`） | `detail(out)` / `summary(out)` | `detail` 读 `ROOT/tests/fixtures` 去重 sha 并核对 `ROOT/evidence/l4_review/baseline.json` 的 `archive` 集合，逐文件 `_load_model`+`power_review`；`summary` 读 `out/{first,second,fresh}` 与 `out/detail.json` 汇总 | `detail` 返回 `None`；`summary` 返回 `None` | **只写** `out/detail.json` / `out/result.json`（`summary` 要求 `out` 下已有 `first/second/fresh` 子目录） |

### 2.3 程序化当前代码复评如何复用原生评分器（绕过的是什么、没绕过什么）

- **未改任何函数、未 monkeypatch 任何函数**：`score`、`aggregate`、`capture`、`check_designators`、`validate`、`blind`、`evaluate`、`replay`、`detail`、`summary`、`novel`、`run_review`、`power_review`、`_load_model` 全部是原生导入对象原样调用。
- 原生 CLI 的 `__main__` 和 `marker()` 硬编码了「构建/协议锁定声明」检查：与封存版本不符就拒绝评分（实测见 §3）。为在当前代码上实跑，本脚本只做了两件事：
  1. 调用 `blind` / `evaluate` / `replay` / `detail` / `summary` 这些**本身内部不调用 `freeze()`/`marker()`** 的原生函数（源码逐行核实见 §2.2），把版本锁定判断留给本报告显式记录（`nativeGuardChecks` 如实记录版本已漂移）。这绕过的**只是构建版本锁定声明**，输入清单 seal 校验（`digest(manifest)` 必须等于 `SEAL`/`SECOND`/`FRESH`）、逐原件 sha256 校验、`validate` 元数据与排除集校验、`novel` 仓库独立性校验、运行前后源文件不变校验**全部照常执行并全部通过**。
  2. 在调用这几个函数期间，临时将模块全局 `acc.ROOT`、`sup.ROOT`、`nxt.ROOT` 与 `nxt.BASE` 指向 `E:\boardwise`（主仓），并在 `finally` 恢复。原因经源码与实测双重确认：
     - `blind` 内 `ROOT` 仅用于第 176 行只读 `evidence/l4_review/baseline.json`；`evaluate` 内 `ROOT` 仅用于第 51–53 行只读 `baseline.json` 与 `first/blind/case-*.json`；`replay`/`detail` 内 `ROOT` 仅用于只读 `tests/fixtures` 与基线文件。**它们没有任何一处向 `ROOT` 写文件**，所有 `save`/`mkdir` 都作用在显式传入的 `out`（本 worktree 的 `outputs/review/l4-recheck-1223/<run_id>/`）。
     - 主仓 `tests/fixtures` 的 15 个原始文件字节全部命中 `evidence/l4_review/baseline.json['archive']`（实测 `mainSeenInArch` 为空）；而 worktree 检出的 `tests/fixtures/board24v.enet` 因换行符差异原始字节 sha256 为 `dd7148e7…` 不在 `archive` 集合内，若指向 worktree `tests/fixtures` 会被 `nxt.detail` 第 88–89 行 `if seen!=set(...): raise ValueError('archive drift')` 拒绝。指向主仓原始只读 fixture 即可保证原生 `detail` 自检原样通过。
     - 评分代码加载路径是 `<worktree>/src`（`PYTHONPATH` 与脚本 `sys.path` 均如此，并断言 `boardwise.__file__` 位于 `<worktree>/src` 下）。实测 worktree 与主仓工作树的 `src/boardwise/**/*.py` 均为 **201** 个文件且 **LF 归一化内容哈希 201/201 完全相同**（`srcAllPyContentIdenticalToMainWorkingTree: true`）——即在当前 main 上运行的 Python 源码逻辑与本次 worktree 评分代码完全一致。货架读取路径 `default_library_path()` 实测为 `<worktree>/blocklib/parts.json`（仅此一个货架，sha256 与主仓货架完全相同）。

## 3. 原生脚本与冻结保护闸实测（原始命令、退出码与异常原文）

以下均由 `run_recheck.py` 在每次复评时实测并写入 `recheck-summary.json` 的 `nativeGuardChecks`（证明保护闸正常工作；这些拒绝**不是**复评结果，复评读数见 §4–§6）：

1. **原生 CLI `review_l4_next.py seen`（对新建空 `out` 目录）**
   - 命令：`python.exe -B <worktree>\tools\review_l4_next.py seen <worktree>\outputs\review\l4-recheck-1223\<run_id>\native-seen --input-root E:\boardwise`
   - 退出码：**1**；`native-seen` 目录跑后**不存在**（`outDirCreated=false`，零文件写入）。
   - 原始异常尾部：
     ```text
         return io.open(self, mode, buffering, encoding, errors, newline)
                ~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
     FileNotFoundError: [Errno 2] No such file or directory: 'E:\\boardwise\\.tmp_wt\\r4-l4-recheck\\outputs\\review\\l4-recheck-1223\\run-20261223T091545968299Z\\native-seen\\version.json'
     ```
   - 源码依据：`review_l4_next.py:120-128`：`seen`/`fresh` 动作把 `out` 当作**此前已用同一构建 `freeze` 过**的目录，第 126 行先 `read(out/'version.json')`，读不到即抛 `FileNotFoundError`，此时 `out.mkdir` 尚未执行；第 127–128 行再做 `if marker()!=frozen: raise RuntimeError('build changed before scoring')`。因此 `seen`/`fresh` 不能对一个全新目录直接开跑。
2. **原生 CLI `review_l4_acceptance.py replay`（`out` 内置入从主仓只读复制来的封存 `version.json`）**
   - 准备：`run_recheck.py` 只读复制 `E:\boardwise\evidence\l4_review\post\version.json` 到 `<worktree>\outputs\review\l4-recheck-1223\<run_id>\native-acceptance-guard\version.json`（主仓 `evidence` 只读，未动）。
   - 命令：`python.exe -B <worktree>\tools\review_l4_acceptance.py replay <该 native-acceptance-guard 目录>`
   - 退出码：**1**；该目录跑后文件列表实测仅 `["version.json"]`（`archive.json` 未生成，`wroteNothingBeyondCopiedVersion=true`）。
   - 原始异常尾部：
     ```text
       File "<WT>\tools\review_l4_acceptance.py", line 238, in <module>
       raise RuntimeError('version drift before evaluation')
     RuntimeError: version drift before evaluation
     ```
   - 源码依据：`review_l4_acceptance.py:236-238`：`frozen=json.loads(marker.read_text('utf8'))`，`if frozen!=freeze(): raise RuntimeError('version drift before evaluation')`，在 `replay(args.out)`（第 242 行）之前拦截。
3. **`review_l4_supplement.marker` 对照封存 `post/version.json`**
   - 进程内调用：`sup.marker(Path('E:/boardwise/evidence/l4_review/post/version.json'), nxt.SECOND)`（只读）。
   - 原始异常：`RuntimeError: review build changed`（`sup.py:18-19` `if freeze() != read(version): raise RuntimeError('review build changed')`）。
4. **`review_l4_next.marker()` 在 worktree / 主仓路径下的分层拒因（含 CRLF 换行符根因核实）**
   - **纯 worktree 默认路径**（不覆盖 `nxt.ROOT`/`nxt.BASE`/`acc.ROOT` 时调用 `nxt.marker()`）：抛 `FileNotFoundError: [Errno 2] No such file or directory: '<worktree>/evidence/l4_next/baseline.json'`。原因是 `review_l4_next.py:13,23` 的 `BASE` 与 `ROOT` 由脚本自身位置推导，而 gitignored 的 `evidence/` 只存在于主仓 `E:\boardwise\evidence`、不在 worktree 内；`--input-root` 只作用于 `main()` 里 manifest 的查找根（第 132/134/139 行），不影响 `marker()` 使用的模块全局 `ROOT`/`BASE`。
   - **混合路径（`nxt.ROOT`/`nxt.BASE` 指主仓，但 `acc.ROOT` 留在 worktree 使 `freeze()` 哈希 worktree 原始字节）**：`nxt.marker()` 在第 31 行抛 `RuntimeError: changed protocol or library tools/review_l4_acceptance.py`。**经逐字节与 LF 归一化双重核实，这是新 worktree checkout 把 LF 跟踪文本物化为 CRLF 所致，不是该脚本内容被改过**：
     - `tools/review_l4_acceptance.py`：worktree 原始字节 sha256 = `eb5910b4bcb795c8155f4bf2aba40e163de686e75dd9121b1a21baeb1725170e`；去掉 `\r\n` 为 `\n` 后 sha256 = `440f7064af93e807cbbcf688f17582361bdccba1d0acfd9df64bd6d7c3435b97`；主仓工作树原始字节 sha256 = `440f7064…`；`l4_next/baseline.json` 封存值 = `440f7064…`（后三者完全相同）。
     - 全部 5 个被检文件（`tools/review_l4_supplement.py`、`tools/review_l4_acceptance.py`、`tasks/l4_supplement.md`、`tasks/l4_m9.md`、`blocklib/parts.json`）的 `worktreeContentMatchesBaseline`（LF 内容口径）与 `mainWorkingTreeRawMatchesBaseline`（主仓原始字节口径）实测**全部为 `true`**——即 `review_l4_acceptance.py` 等协议/货架内容相对 `l4_next` 基线**都没有变**（`blocklib/parts.json` 原始字节 sha256 在 worktree 与主仓均为 `e1db45af…`，与基线一致）。
   - **主仓工作树原始路径模式**（`ROOT=BASE_ROOT=MAIN_ROOT`，代表与 worktree LF 内容 100% 一致的当前 main 源码）：`nxt.marker()` **正常返回、未抛异常**（`mainTreeRawModeReturned=true`），`seals` 与封存一致（`true`），但返回版本与封存 `evidence/l4_next/eval/version.json` 不相等（`mainTreeRawMarkerNeSealedEvalVersion=true`）。按 `review_l4_next.py:126-128` `frozen=read(out/'version.json'); if marker()!=frozen: raise RuntimeError('build changed before scoring')`，若拿 12-15 封存的 `version.json` 来跑 `seen`/`fresh`，就会在此抛出 **`RuntimeError: build changed before scoring`**。
   - 排除 CRLF 噪音后的**真实源码内容漂移**（`.py`/`.md` 按 LF 内容 sha 比对）：相对 `l4_next/eval/version.json` 同键变更 **102** 个文件、新增 **7** 个键；相对 `l4_review/post/version.json` 同键变更 **106** 个、新增 **10** 个。货架内容未变（`shelvesChangedVsNextEval=false`、`shelvesHashInFilesUnchangedVsNextEval=true`）。典型变更文件包括 `src/boardwise/core/model.py`、`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、`src/boardwise/commands/shared.py`、`src/boardwise/core/candidate.py` 等（完整样例列表见 JSON `contentDriftSummary.sampleChangedFilesVsNextEval`）。

## 4. 三批样本当前代码实跑结果 vs 历史封存原值

### 4.1 汇总对照表

全部当前读数均为本次在 `PYTHONPATH=<worktree>\src`（HEAD `d6842f37…`）下用原生 `blind` / `evaluate` 实跑并读取其落盘的 `summary.json` 与 `case-*.json` 计算；`executed` 为程序给出确定判断的行数，`matches` 为已执行且 `correct=True` 的行数，`mismatches` 为已执行但判错行数，`undetermined` 为未执行行数（满足 `matches + mismatches = executed`，脚本内断言）。三批 `rule_errors` 均为 0、`boardErrors`/`summaryErrors` 均为 0。

| 批次与角色 | 执行率 | 相符 / 已执行 | 不符 | 未判定 | P1 执行 | 只凭端点清单未列计分 | 本批例外误报（原生口径） | 本批高风险召回（原生口径） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 首批已见回归（当前代码，`current-code-post-unseal-regression`） | **39/41（95.12%）** | **39/39（100%）** | 0 | 2 | 18/20 | 8 | 无分母 `d=0` | 无分母 `d=0` |
| 历史对照 · 首轮首版盲测（`historical-first-sealed`，首版代码） | 27/41（65.85%） | 20/27（74.07%） | 7 | 14 | 16/20 | 15（报告 §1 文字） | 无分母 | 无分母 |
| 历史对照 · M9 修复版已见回归（`l4` 封存） | 39/41（95.12%） | 39/39 | 0 | 2 | 18/20 | 8 | 无分母 | 无分母 |
| 历史对照 · 12-15 `l4_next` 首批已见回归 | 39/41 | 39/39 | 0 | 2 | 18/20 | 8 | —（原生 `d=0`） | 无分母 |
| 补测已见回归（当前代码，`current-code-post-unseal-regression`） | **13/14（92.86%）** | **13/13（100%）** | 0 | 1 | 2/2 | 3 | 0/4（`n=0,d=4,rate=0`，`unscoredExceptions=0`） | 无分母 `d=0` |
| 历史对照 · 首轮独立补测（`l4` 首轮，即「8/14」出处） | 8/14（57.14%） | 8/8 | 0 | 6 | 2/2 | 1（报告 §1 文字） | 0/4 | 无分母 |
| 历史对照 · 12-15 `l4_next` 补测已见回归 | 13/14（92.86%） | 13/13 | 0 | 1 | 2/2 | 3 | 0/4（`d=4`） | 无分母 |
| `l4_next` fresh 当前代码复跑（`current-code-post-unseal-regression`） | **9/9（100%）** | **9/9（100%）** | 0 | 0 | 1/1 | 4 | 无分母 `d=0` | 无分母 `d=0` |
| **历史 fresh 首封盲测原值**（`historical-first-sealed`，只引用封存） | **8/9（88.89%）** | **7/8（87.5%）** | **1** | **1** | 1/1 | 5 | 无分母 `d=0` | 无分母 `d=0` |
| 历史对照 · 12-15 解封后修复回归（`followup/fresh`） | 9/9 | 9/9 | 0 | 0 | 1/1 | 4 | —（原生 `d=0`） | 无分母 |

计时参考（当前代码本次实跑，`time_ms` 口径）：三批 `total_ms` 分别约 `1175.6 ms`（`first`，`median≈100.6 ms`）、`223.6 ms`（`second`，`median≈65.9 ms`）、`70.0 ms`（`fresh`，`median≈55.5 ms`），与 12-15 封存 `760.9 / 189.2 / 250.2 ms`（首封）同一量级（计时受机器负载影响，不纳入 `--verify` 等值断言）。

### 4.2 逐行差分核对（证明读数来源真实可追）

- **与各自最相近的封存回归基准相比，三批 `deltaPrimary`（按 `id/executed/actual/correct/status` 逐行比较）全部为空列表 `[]`**：首批当前 41 行与 12-15 `eval/first`（也与 `l4_review/post/blind`）逐行相同；补测当前 14 行与 12-15 `eval/second` 逐行相同；fresh 当前 9 行与 12-15 `followup/fresh` 逐行相同。即当前代码在这三批上的每行结果与 12-15 封存回归完全吻合。
- **首批未判定 2 行**：`b002-source-qwiic-3v3`（`J4.2`，metric `source`，P1）与 `b003-source-3v3-output`（`J4.2`，metric `source`，P1）。正是 `l4_next/acceptance.md` 第 27 行所指「仍待核实两处 J4.2 的供电方向，分别涉及 Qwiic 主机和对外 3.3 V 接口」。这两行也是 `P1 执行 18/20` 里未执行的 2 个 P1 项。
- **补测相对首轮 `8/14` 多判定的 5 行**（`rowDeltasVsOtherHistorical.vsFirstSupplement8of14`，全部由 `unscored` 变为 `match`）：
  1. `b2-001-mod-j20`（`J20` module → `connector`）；
  2. `b2-001-src-j17-out-not-input`（`J17.T` source → `False`）；
  3. `b2-002-mod-j2`（`J2` module → `connector`）；
  4. `b2-002-src-j15-out-not-input`（`J15.T` source → `False`）；
  5. `b2-003-mod-u1`（`U1` module → `driver`）。
  与 `l4_next/acceptance.md` 第 27 行「涉及 Helium 的两个插座与两个端口以及 Racer 的 A3908 驱动」一一对应。其中 `J17.T` 与 `J15.T` 两个端口恰好在 `absentIds`（`proof='端点清单无该脚'`）列表里，印证报告所说「两个端口只获得清单缺席证据」（弱证据否定判断）。
- **补测唯一未判定行**：`b2-003-mod-j1`（`J1` module，期望 `connector`），对应 `l4_next/acceptance.md` 第 27 行「Racer J1 虽有连接器符号，但带 `kicad_dnp=yes` 和测试焊盘封装，未确认装配」。
- **fresh 相对首封盲测 `8/9` 的 2 行变化**：`c01-d2-anode-load`（D2.2）与 `c02-u9-module`（U9）——精确对应 §1 所述当年仅有的两处修复；弱证据清单缺席计数由首封的 5 降为当前的 4（当前 `absentIds` 为 `c01-u2-en-not-source`、`c02-j7-pin1-not-source`、`c02-j7-pin2-not-source`、`c02-u9-hdrv-not-source`），与历史报告表中的 `4` 一致。

## 5. 历史签核样本（7 份已签核 + 排除 1 份草稿）当前代码复算

### 5.1 复算方式与标签/源文件同一性证明

- 生产入口为 `boardwise review-eval --annotations 'reviewsets/*.json' --split holdout --json ...`（见 `tasks/l4_usage.md` 与 `l4_next/acceptance.md` 第 108 行）。本脚本在同一进程内直接调用其生产命令处理函数 `boardwise.cli._cmd_review_eval`（`src/boardwise/cli.py:14900-15080`），参数 `split="holdout"`、`json_path` 指向 worktree `outputs/review/l4-recheck-1223/<run_id>/history-current.json`，`cwd` 为 `<worktree>`（其 `source` 相对路径指向 `<worktree>/tests/fixtures`）。
- **8 份标注原始字节未变**：直接读取主仓 `E:\boardwise\reviewsets\*.json`（8 个 json；worktree 的同名 json 仅因 checkout 换行符不同导致原始字节 sha 不同，JSON 语义经核对完全一致），每个文件的 sha256 均断言存在于 `evidence/l4_review/baseline.json['labels']` 的 `annotations` 摘要集合中（8/8 命中，`annotatorLabelShaVerifiedAgainstBaseline: true`）。其中 `baseline.json` 记录 `signed=true` **7** 份、`signed=false` **1** 份（草稿）。
- **被审源原理图字节未变**：`_cmd_review_eval` 输出 `boards` 共 8 条，其中 `reviewed=true` **7** 条、`reviewed=false` **1** 条（草稿 `ch340g-golden` 在 `holdout` 下排除，与封存 `history-post.json` 结构一致）；脚本逐板断言 `<worktree>/<source>` 与主仓对应源文件原始字节 sha256 相等（8/8 通过，`worktreeFixtureBytesEqualMain: true`）。
- 汇总口径直接用生产 JSON 的 `boards[].rules` 与 `boards[].cross_matches` 字段求和（先对封存 `post/history.json` 与 `l4_next/history-post.json` 复算并在脚本中断言精确复现 `22/57`、`17/19`、`24/57`、`19/19`、`24/32`、`8`、`41`、`56/97`、`55/97` 全部历史原值后，才用同一函数算当前输出）。

### 5.2 历史签核样本指标对照（当前代码 vs 历史封存）

| 计量项 | 当前代码实测 | M9 后封存（`post/history.json`） | 12-15 本轮封存（`l4_next/history-post.json`） | 当前 vs 12-15 |
|---|---:|---:|---:|---:|
| 同规则直接检出 | **24/57** | 22/57 | 24/57 | 一致 |
| 其他规则同位号配对 | **4** | 4 | 4 | 一致 |
| 原口径漏检 | **29** | 31 | 29 | 一致 |
| 数值与型号不符直接检出 | **19/19** | 17/19 | 19/19 | 一致 |
| WARN 或 ERROR 中有匹配 | **24/32** | 22/30 | 24/32 | 一致 |
| WARN 或 ERROR 待解释 | **8** | 8 | 8 | 一致 |
| 含 INFO 待解释 | **41** | 41 | 41 | 一致 |
| 含 UNKNOWN 的规则与对象组合 | **55/97** | 56/97 | 55/97 | 一致 |
| 历史例外标签数 / 被误报触发数 | **15 / 0**（`exceptionsHinted=15`、`fpOnException=0`） | 15 / 0 | 15 / 0 | 一致（仍未触发） |

- 57 个历史缺陷真值的分母构成（按 `rule_id` 汇总 `boards[].rules`）：`conn-duplicate-designators` 35 项（同规则检出 2、跨规则配对 4、漏检 29）、`decap-required-caps` 3 项（检出 3/3）、`param-value-mpn-match` 19 项（检出 19/19）；同规则检出合计 `2+3+19=24`，跨规则 4 条为 `R18`（`shunt-sense-link`）、`R8`（`shunt-sense-link`）、`U14`（`param-rc-cutoff`）、`U1`（`arch-nrst-closure`），与 `l4_next/acceptance.md` 第 46 行「28 条跨板同名中 4 条由历史计分器按其他规则同位号配对……余下 29 条由 24 条跨板同名及 5 条同一封装多单元构成」的账目完全吻合。
- **8 条高等级待解释发现按规则拆解（当前代码）**：`param-value-mpn-match` **7** 条 + `arch-nrst-closure` **1** 条 = **8** 条。与 `l4_next/acceptance.md` 第 44 行原文「8 条待解释的高等级发现包括该规则 7 条、复位闭合检查 1 条，仍缺人工裁定」**逐字逐项吻合**——这 8 条人工裁定缺口在当前代码下**依然存在，未减少**。滤波采样 R3/R6 板值 330 Ω vs 物料 `C2903245`（商品名标 1 kΩ、`MF1/4W-1K±1%-ST52` 读数相符）跨过 3 倍门槛发 WARN 的两条即属于这 7 条物料规则 WARN 的背景（`l4_next/acceptance.md` 第 44 行）。
- 工具版本与规则数说明：当前 `tool=0.6.9-rc.2`、`rule_count=24`（12-15 为 `0.6.7`、`rule_count=23`），`ruleset`/`rulebody` 指纹相应不同，但上表全部 L4 历史签核指标读数与 12-15 封存完全一致。历史 15 条例外仍未触发，缺新协议要求的逐项执行证明。

## 6. 工况与 PCB 回路当前代码复算（`replay` + `detail` + `summary`）

通过原生 `acc.replay`、`nxt.detail`、`nxt.summary`（写 `<worktree>/outputs/review/l4-recheck-1223/<run_id>/` 下 `archive.json`、`detail.json`、`result.json`）实跑 15 份归档输入（按 sha256 去重为 14 份），当前读数与 12-15 封存 `evidence/l4_next/eval/result.json` 的 archive 段**逐项相等**（`archiveEqualToSealedNext1215: true`）：

| 指标 | 当前代码实测 | 12-15 封存 |
|---|---:|---:|
| 回放文件数 / 去重 sha256 数 | 15 / 14 | 15 / 14 |
| PCB 回路对数 `pairs` | **25** | 25 |
| 有供电路径见证 `supply_witness` 合计 | **13/25** | 13/25 |
| 有回流或候选见证 `return_witness` 合计 | **19/25** | 19/25 |
| 有局部直线走线尺寸的回路 `local` | **11** 对 | 11 |
| **能给出完整铜阻估算的回路 `estimated`** | **0/25** | **0/25** |
| 手册/事实采纳 `adopted` / 仅供参考 `reference` | **60 / 5** | 60 / 5 |
| 最大电流缺口 `demand_gaps`（board 明细汇总） | **174** | 174 |

与 `l4_next/acceptance.md` 第 52、61、63 行原文完全对齐：完整铜阻缺口**仍是 0/25**（「14 对缺多地脚回流分配，5 对为多触点共享网络，4 对缺焊盘映射（R12.2 和 CN1.2 各两对），1 对 GND 连接未证，1 对 R50.2 的 `NET3` 与 `$1N127` 不符。核对前不把局部尺寸相加。完整定量还需叠层、铜厚、回流分流、装配、负载与温度条件，以及可追溯测量记录。」）；174 条最大电流缺口分为 111 个负载脚、46 个外接端口和 17 条供电轨（可能重叠）。

## 7. 证据与货架零污染证明（SHA-256 前后清单 + 断言）

- 跟踪文件 `docs/verification/l4-recheck-1223/evidence-sha-before.json` 与 `evidence-sha-after.json` 各记录 **671** 个文件的原始字节 SHA-256，范围覆盖：
  - 主仓 `evidence/l4_review/` 下全部递归文件（含 `baseline.json`、`first/version.json`、`first/blind/*`、`post/version.json`、`post/history.json`、`post/blind/*`、`post/archive.json`、`second/*` 等全部 162 个文件）；
  - 主仓 `evidence/l4_next/` 下全部递归文件（含 `baseline.json`、`history-post.json`、`scope.json`、`eval/` 与 `followup/` 全部版本文件、`sources.json`、`summary.json`、`result.json`、`case-*.json`、封签文件与 PDF 等全部 126 个文件）；
  - 三份离线封存输入包目录 `E:\boardwise\.tmp_l4_blind`、`.tmp_l4_second`、`.tmp_l4_next_set` 下全部递归文件（含 `manifest.json` 与全部原始原理图/工程文件；三份 manifest 的 sha256 另在脚本内直接断言等于代码常量 `SEAL`/`SECOND`/`FRESH`）；
  - 主仓 `reviewsets/*.json` 8 份标签文件；
  - 主仓 `blocklib/parts.json`。
  同时两个 JSON 还各自单独记录了 `worktreeBlocklibPartsSha256`（worktree 货架原始字节 sha256）。
- **前后完全一致断言**：`run_recheck.py` 在跑完所有批次、回放、`review-eval` 后重新收集同一清单，断言「相对路径键集合完全一致」且「每个文件 SHA-256 完全一致」且 worktree 货架 sha 不变，任一不符立即抛 `EVIDENCE OR SHELF POLLUTION DETECTED` 并以非零退出；通过后写 `evidenceShaUnchanged: true`。实测 before 与 after 两份文件内容逐字节相同（`identicalToBefore: true`，`fileCount=671`）。
- `evidenceShaMapDigest`（对上述 `files` 映射规范 JSON 再取 sha256）在多轮独立完整实跑中恒为 **`5edeb25180c2b1e6cb11098f55686f3db401ce08b8f3384d59c7f3f97e0f96a8`**；`--verify` 也会重新核对当前磁盘上的 671 个文件摘要映射仍等于该提交摘要。
- 货架只读：主仓与 worktree 的 `blocklib/parts.json` sha256 前后均为 `e1db45afd69b2416aaafaebc6db0f2123363ff3326820c15fa3a1b8e3752b72a`；`default_library_path()` 实测返回 `<worktree>/blocklib/parts.json`。隔离 `BOARDWISE_HOME=<worktree>/.tmp_l4/home` 在整轮跑完后目录内**文件数为 0**（未写任何用户货架或缓存文件）。
- 主仓现有 bridge daemon（PID `39720`、`53208`，`python.exe -u -m boardwise.cli bridge start`）在复评前后均存活，本批未杀、未重启、未连接任何 daemon 或编辑器（`BOARDWISE_NO_AUTO_DAEMON=1`、纯离线 `_load_model`）。

## 8. 聚焦测试与脚本自检/负控实测原文

### 8.1 L1 focused pytest（只经 `swarm_task.py run-tests`）

先核实了 `tests/` 下文件名：**不存在** `tests/test_review_l4*` 文件；与 M9 验收相关的测试文件为 `tests/test_power_m9_acceptance.py`、`tests/test_power_m9_kicad.py`、`tests/test_power_m9_roles.py`（另有 `tests/test_review_catalogue_anchor.py`）。注意 `tools/swarm_task.py run-tests` 位置参数只接受一个目标（把两个文件一起传时只执行了第一个文件），故逐文件分开执行，实测原始输出如下：

1. 任务书点名主目标 `tests/test_power_m9_acceptance.py`：
   - 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\r4-l4-recheck --mode focused tests/test_power_m9_acceptance.py`
   - 退出码：0；原始汇总输出：
     ```text
     [focused-be508cd0de] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\r4-l4-recheck --confcutdir=E:\boardwise\.tmp_wt\r4-l4-recheck --basetemp=.tmp_pt_release_ffaff0b0f086 tests/test_power_m9_acceptance.py
     ....                                                                     [100%]
     4 passed in 5.27s
     L1 focused passed  6.67s  E:\boardwise\.tmp_wt\r4-l4-recheck\.tmp_release_checks\v0.6.9-rc.2\focused-be508cd0de\result.json
     ```
2. 补充 M9 关联聚焦 `tests/test_power_m9_kicad.py`：退出码 0；原始汇总 `.........................                                                [100%]` / `25 passed in 0.45s` / `L1 focused passed  1.11s  E:\boardwise\.tmp_wt\r4-l4-recheck\.tmp_release_checks\v0.6.9-rc.2\focused-67643dc7f1\result.json`。使用独立 `--basetemp=.tmp_pt_release_c363a7f38c1c`，`run-tests` 内部 `-n 0`。首次与 `test_power_m9_roles.py` 同传时只跑了它，随后单独补跑了 roles（见下），没有把只跑一个文件的读数冒充两个文件之和。
3. 补充 M9 关联聚焦 `tests/test_power_m9_roles.py`：退出码 0；原始汇总 `................                                                         [100%]` / `16 passed in 0.24s` / `L1 focused passed  0.9s  E:\boardwise\.tmp_wt\r4-l4-recheck\.tmp_release_checks\v0.6.9-rc.2\focused-60f0983df6\result.json`（独立 `--basetemp=.tmp_pt_release_d3782cb66c92`）。

### 8.2 `--verify` 自检与负控（代替生产代码变异）

本批零生产代码改动，按任务书以只读脚本负控代替生产源码变异。

- **自检比对口径**：`--verify <summary.json>` 会完整重跑全部复评计算（不是只读文件比对自己），然后比对确定性关键字段：三批全部指标与 64 行 `rowViews` 逐行 `(id/ref/pin/metric/risk/label/expected/executed/actual/correct/status)`、与各封存基准的逐行差分、历史签核 8 项指标与按规则拆解、PCB/工况计数与采纳/缺口数、`highRiskRecall`/`exceptionFpr`/`l4Passed`/`missingForL4Pass`、`evidenceShaMapDigest` 及当前 671 个封存文件实测摘要、保护闸触发结论与 5 个协议文件 LF 内容相符性。为避免无意义误报，排除了纯易变或非语义字段：`timestamp`、`runId`、`codeCommit`/`branch`（合并后 commit 会变，但打印时同时给出双方 commit 便于核对）、`artifactDir`、计时字段（`timingsMs`/`elapsedMs`）、含绝对路径的命令行与原始 stderr 文本、`provenance` 中的源码哈希字符串、CRLF 敏感的原始字节 sha 字段（保留 LF 内容哈希比对），以及合入其它任务分支后文件数/变更计数可能增加的几个纯计数与样例路径列表。数值比较按数值相等（兼容 `1` 与 `1.0`），布尔严格区分。合并到 `main` 后若某分支改变了 L4 实际读数，`--verify` 会如实报 `AUDIT ERROR` 提醒重开新基线，而不是强行放行。
- **正向自检（对正式提交的 `recheck-summary.json`）**：
  - 命令（在 §0 环境变量下）：`E:\boardwise\.venv\Scripts\python.exe -B docs/verification/l4-recheck-1223/probes/run_recheck.py --verify docs/verification/l4-recheck-1223/recheck-summary.json`
  - 退出码：**0**（job 返回 `detail: "exit code: 0"`），原始标准输出：
    ```text
    VERIFY_OK committedCodeCommit=d6842f37cd55929c1070687d62ffbdb402c6a80b verifyCodeCommit=d6842f37cd55929c1070687d62ffbdb402c6a80b batches=[('first-seen', '39/41', '39/39'), ('supplement-seen', '13/14', '13/13'), ('l4-next-fresh', '9/9', '9/9')]
    ```
- **负控（篡改副本 `batches[0].executed` 由 39 改为 40）**：
  - 篡改副本位置：`<worktree>\.tmp_l4\mutated-summary.json`（gitignored 临时目录，不入库、不直删），仅把 `batches[0].executed` 从 `39` 改成 `40` 后落盘。
  - 命令：`E:\boardwise\.venv\Scripts\python.exe -B docs/verification/l4-recheck-1223/probes/run_recheck.py --verify .tmp_l4/mutated-summary.json`
  - 退出码：**1**（job 返回 `detail: "exit code: 1"`），原始标准输出（除 heartbeat 一行外）：
    ```text
    AUDIT ERROR
    DIFF .batches[0].executed: committed=40 recomputed=39
    ```

## 9. L4 通过还缺什么：精确缺口清单（与 `recheck-summary.json` 的 `missingForL4Pass` 一致）

以下 4 项为阻止 L4 判通过的硬缺口。只要它们未补齐，无论已见回归或解封后重跑分数多高，`l4Passed` 都必须为 `false`：

1. **① 缺经工程师签核的新独立高风险真实缺陷样本（召回分母为 0）**：`tasks/l4_m9.md` 第 14 行目标为高风险缺陷召回 ≥95%，且「无分母不算百分比」「缺适用的真值不判达标」。三批清单 P0/P1 `label=defect` 均为 0（三批原生 `high_risk_recall` 全为 `n=0, d=0, rate=null`），现有标注又是机器标注而非工程师签核（`l4_next/acceptance.md` 第 9、18 行）。不能拿 P1 观察项（如首批 20 个 P1 观察/缺口项）充当缺陷召回分母。
2. **② 缺非历史复用的新合法例外样本（误报非零分母）与逐项执行证明**：例外误报目标 <5%，只计「证实规则实际执行」的合法例外（`tasks/l4_m9.md` 第 12、14 行）。补测 4 条例外同项目同规则同系列且已开发复用（`0/4` 只描述这 4 次观测），fresh 例外数为 0；历史 15 条例外「未触发，缺少新协议要求的逐项执行证明」（`l4_next/acceptance.md` 第 44 行）。因此 L4 独立新例外误报验收分母仍为 `0`。
3. **③ 25 对 PCB 回路完整铜阻缺口（仍为 0/25）与 8 条高等级 finding 人工裁定（仍为 8 条）及其它未决项**（以 `outputs/review/l4_next/acceptance.md` 最新数字并经本次当前代码复算核实）：
   - PCB 完整铜阻 **0/25**（第 63 行）：13/25 有供电见证、19/25 有回流或候选见证、11 对有局部直线尺寸，但不能把局部尺寸直接相加当整段铜阻；14 对缺多地脚回流分配、5 对多触点共享网络、4 对缺焊盘映射（R12.2、CN1.2 各两对）、1 对 GND 连接未证、1 对 `NET3` 与 `$1N127` 不符；完整定量还需叠层、铜厚、回流分流、装配、负载与温度条件以及可追溯测量记录。
   - 高等级待解释发现 **8 条**（第 44 行，本次实测仍为 `param-value-mpn-match` 7 条 + `arch-nrst-closure` 复位闭合检查 1 条）仍缺人工裁定；其中滤波采样 R3/R6 板值 330 Ω 与物料 `C2903245` 标称 1 kΩ 冲突属于「设计决定改板值还是换物料」，不是机器能自行裁定的。
   - 其他同报告未决工程项：174 条最大电流缺口（111 负载脚、46 外接端口、17 供电轨，可能重叠；第 61 行），两处 `J4.2` 供电方向待核实与 Racer `J1` 装配状态待确认（第 27 行；本次复跑仍恰好是未判定项），历史标签差异（如 FOC 跨板同名 24 条与多单元 5 条的板号/页号/物理封装身份重标，第 46 行及第 117 行第 3 点）。
4. **④ 新真值样本须重新封存、冻结新构建后才首测的流程要求**：
   - `tasks/l4_m9.md` 第 3 行要求「先冻结判据和输入，再运行被测版本」，独立标注者「只看原始设计和公开规格，不能依据程序输出拟定答案」，「机器独立复核和工程师签核分别登记」；第 14 行「首次结果只读封存，修正后另建目录作为回归」。
   - `tasks/l4_next.md` 第 5 行要求「新批次使用相同的 `boardwise.blindReview/1`，项目按公开仓库及派生关系排除重复。至少两类用途，原件和独立机器标注先封存，冻结实现后才读取原件、身份和标注。开发者不挑选评分行」。
   - 执行流程上必须：另取从未参与开发与调试的新公开项目族（非派生仓库、排除既往 sha256；fresh 原清单排除集与既往仓库检查由 `novel()` 同类规则扩展），由独立标注与**工程师签核**共同固定高风险真实缺陷（含复现条件与定位）与非历史复用的合法例外（含适用规则及可证明逐项执行的判据），先封存原件/清单 sha256/标签 sha256，再在**新冻结的代码构建与协议基线**下只跑一次首次盲测并只读封存，把该首封读数与后续任何修复回归分开报告。开发者已见过的这 9 行、三批已见回归、历史例外和合成错误都不能替代该样本（`l4_next/acceptance.md` 第 115 行第 1 点原文亦如此要求）。

## 10. 纪律、范围与交付边界自查

- **写入范围**：Git 跟踪新增文件全部且仅在白名单 `docs/verification/l4-recheck-1223/**` 内：`REPORT.md`、`recheck-summary.json`、`evidence-sha-before.json`、`evidence-sha-after.json`、`probes/run_recheck.py`。本地中间产物（`case-*.json` 原始 `review` 明细、`summary.json`、`archive.json`、`detail.json`、`result.json`、`history-current.json`）全部在 worktree gitignored 的 `outputs/review/l4-recheck-1223/<run_id>/` 与 `.tmp_l4/` 下，不 `git add`。未删除任何文件（临时文件全部留在 gitignored 目录内）。
- **未做项与说明**：本批未重取新公开样本、未联网下载、未做工程师签核、未改任何标签/分母/评分阈值；没有运行原生 `freeze` CLI 子命令；没有触碰 `evidence/`、`blocklib/parts.json`、`src/`、`tools/`、`tests/`、`reviewsets/`、`outputs/review/l4` 与 `outputs/review/l4_next` 历史目录（后两者仅在主仓 `E:\boardwise\outputs\review\l4` / `l4_next` 下**只读**读取了 `acceptance.md` 原文用于引用）。
- **测试范围与红绿披露**：只跑了上述 L0/L1 聚焦测试（点名 3 个文件全绿：4 + 25 + 16 = 45 个用例，分三次独立调用），未跑 L2 release、未跑全量 L3、未做真机测试。未触及 CLI 命令面（`boardwise` CLI 源码零改动），`dsh-plugin` 无需跟随。主仓既有基线说明中提到的 `tests/test_200a_report_integration.py` 既有红项不在本批范围内、未运行也未触碰。
- **规则体指纹说明**：`review-eval` 报 `rulebody` 当前为 `b177dca4`（12-15 封存为 `c27abdad`），这是当前 main 相对 12-15 的真实规则/规则集演进（`rule_count` 23→24）与文件哈希口径结果，本批未修改任何规则文件；本批 `git diff base_sha` 只有 `docs/verification/l4-recheck-1223/**` 新增文件。
