# B04 — 离线 checkup 的持久进度与中断部分产物

> 状态：**主代理最终联合验收通过（2026-12-13）；B05 可开工**

## ① 前因后果

大工程 `checkup` 一旦中断，`--out` 里只剩 `.checkup.lock`：下一次运行无法从磁盘判断上一次走到哪、
审完了哪些单元、已收集了哪些 findings。B03 加了默认关闭的七阶段 timings（403 项联合验收），
但 timings 只在 `--timings` 打开时打到 stderr，不落盘、也不区分「跑完但结论 incomplete」与
「运行没跑完」。B04 要把这两件事补成默认行为：一次**运行**的持久进度，以及中断时明确的
**未完成**部分产物。板级 verdict 与运行状态必须分开：exit 3（跑完、结论 incomplete）不是
运行失败。live 范围与断线恢复是 B11 的事，本批只做离线 `--file`。

## ② 当前树状态

HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交（B01–B03 与他线改动同在）。
B04 开工前用 `cp` 备份到 `.tmp_large_project/b04/backup/`，SHA-256 与任务书逐字一致：

| 文件 | 开工 SHA-256 |
|---|---|
| `src/boardwise/cli.py` | `0912010F…399250E` |
| `src/boardwise/engines/review.py` | `01C3DE40…8659059` |
| `src/boardwise/engines/pcbreview.py` | `133CEA0F…DDD7BC6` |

收口 SHA-256：`cli.py 163452A6…1A90DF`、`review.py E49AE213…64220F`、
`pcbreview.py A95C651F…C2E7E9`。`pcbreview.py` 最终只有 `on_board` 这一处加法；
另有 `tests/_pcb_cache.py`（B02B 的未提交改动，**非本批**）造成的既有红，见 §④。

## ③ 文件域与禁触

只改/新建：`src/boardwise/cli.py`、`src/boardwise/engines/review.py`、
`src/boardwise/engines/pcbreview.py`、`tests/test_large_project_progress.py`、
`tasks/large_project_b04_progress_partial.md`、`evidence/large-project-b04/REPORT.md`。

不碰：`commands/review.py`、`contracts/`（本批无新 CLI 参数）、`core/`、其他 tests/fixtures
（含 `tests/_pcb_cache.py`、`tests/test_pcb_review_cache.py`）、dsh-plugin/connector、B01–B03 文档、
真实工程与 daemon；无 git 写、无删除、无 worktree、无全量 pytest。

## ④ 交付物与验收

### progress.json（默认、离线）

`<out>/progress.json`，schema `boardwise.checkup-progress/1`，每次运行新建并**原子更新**
（同目录 `<name>.tmp` + `os.replace`；失败只打印一次 stderr，绝不删文件、绝不让运行失败）。
字段：`runId`（uuid4 hex）、`startedAt`/`updatedAt`、`status`（`running`→`finished`/`failed`/`aborted`）、
`outcome`（`completed`/`error`/`aborted`/null）、`currentStage`、`stages[]`、`units[]`（kind/title/
status/findingCount）、`errors[]`（stage+reason）、`completedArtifacts[]`、`input`
（`path+size+mtime`，明确不 hash）、`exitCode`、`report`、`partial`；显式 `--board` 时另有
`boardScopeRequested[]`。

- 正常返回：`finished/completed`，`exitCode` 照抄（**3 也是 finished**），`report` 指向本轮
  `report.json`；`report.json` 本体不新增任何键（progress 不写进报告）。
- 早退/输入失败（exit 2）：`failed/error`，`currentStage`+`errors[0].stage` 指出阶段（模型读取、
  输出写入），无 report.json、无 partial。
- 未捕获异常：先 `failed` 再按旧行为抛出。
- 在线：不创建 `progress.json`（`enabled=False`），不制造 B04 已覆盖的假象；B11 另议。

### report.partial-<runId>.json（中断）

`KeyboardInterrupt` → 退出码 **130**（任务书冻结），写 `<out>/report.partial-<runId>.json`，
schema `boardwise.checkup-partial/1`：`partial: true`、`runId`、`interruptedAt`、`interrupt`
（type/reason/stage）、`input`、`stages`、`units`（只含**已完成**单元）、`findings`（只含这些单元的
行）、`completion {verdict:"incomplete", incomplete:true, complete:false, verdictWhy:[…]}`、
`reportPresent`（**只表示本轮**真实写出 report）、`previousReport`（同目录上一轮 report 是否在）、
`boardScope {kind,requested,complete,projectComplete}`（仅显式 `--board`）、`note`（明示不是
`boardwise.checkup/7`、finalize 不读它）。文件先写、progress 后标 `aborted`；`review finalize`
只认 `report.json`，测试断言 partial 下 finalize 非 0 且无 `finalize.json`。

### 单元证据

`run_review(..., on_board=...)`：每块 schematic 板完成（行已打 board、排序前）后回调；
`run_pcb_review(..., on_board=...)`：每块 PCB 的 `boards.append(_board_entry(...))` 之后回调。
默认 `None` 完全旧行为；observer 抛普通异常被忽略，`KeyboardInterrupt` 不吞。CLI 的 PCB 侧因
`tests/_pcb_cache.py` 的固定签名 shim（域外）不能新增关键字，改由已有的 `boards_out` 列表子类
`_CheckupPcbBoards` 携带同一 observer（真实 runner 一并读取该属性），生产与测试同一条调用路径，
缓存 bypass 计数与 `boards_out` 语义不变。

### 验收（全部已跑）

- `tests/test_large_project_progress.py`：12 passed（正常完成、输入失败、架构中断、显式 scope 中断、
  PCB2 中断保留 PCB1、finalize 拒绝 partial、原子写负例、重跑 runId 不串、在线无 progress、
  两引擎默认 observer 不变）。
- 点名五文件：`115 passed in 11.55s`（`-q -n 6 --dist loadfile --basetemp=.tmp_pt_b04_progress`）。
- 邻域：`71 passed, 1 skipped, 1 failed`；唯一红是 `test_pcb_review_cache.py::
  test_a_caller_that_asks_for_the_geometry_is_never_cached`，用开工前的基线 `cli.py` 同样复现
  （`TypeError: _Recorder.__call__() got an unexpected keyword argument 'units'`），属 B02B 未提交
  shim/recorder 不同步，非本批因果，已在 REPORT 披露。

## ⑤ 纪律与红线

不改规则/verdict/CLI 参数/合同；exit 3 不写成 failed；partial 不能冒充完整报告；不删文件
（原子写失败留 `.tmp`）；不整文件格式化；不删宽断言；变异先红后 `cp` 恢复并核对 SHA，
禁用 `git restore`；不跑全量、不碰真机/daemon。

## ⑥ 预算与交卷

上限 40 步 / 30 分钟，先到先停。交卷列出：progress/partial 合同、真实中断读数、测试原文、
变异恢复 SHA、未覆盖项。未覆盖：在线进度（B11）；`--timings` 与 progress 的字段联动（本批
让 timings 原样）；progress 内容哈希（`identityBasis: path+size+mtime`）；PCB 阶段中断只保留
已完成的 PCB 文档（未完成者不写）。
