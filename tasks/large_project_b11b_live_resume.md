# B11B — 任务书：project-file live 断线续跑

> 状态：**主代理 fake 复验通过（2026-12-13）；真实 V4 未验收。**

## ① 前因后果

B11A 已让在线 `checkup --board` 只落在 `project-file` 档（`sys.get_project_file` 整工程归档），
171 项 fake 验收；B10B 已让离线 `--file` 支持 schematic + PCB 断点续跑。但 B04 的在线 progress
仍是禁用形态（`enabled=bool(args.file)`），`_checkup_resume_preflight` 对一切在线 `--resume`
返回 `resume-online-unsupported`；且 live 运行中途桥断（`NO_CONNECTOR`）只会留下一份“DRC 没查”
的完整报告，无法续跑。B11B 补这一缺口：只有 `project-file` 档（有下载 blob SHA 且 host 给出
`projectUuid`）才启用 live progress/partial/resume；per-page/netlist 档保持禁用并由名字拒绝。
身份必须在下载当前归档之后、DRC 之前逐项比对，不能先跑完再拼；Ctrl-C 仍 130；`NO_CONNECTOR`
转成可中断状态（exit 3 + live partial，不硬写 KeyboardInterrupt）。

## ② 当前树状态

- HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交（其它线改动未碰）。
- 本批开工前备份（与开工时 SHA 逐字节一致）：
  - `src/boardwise/cli.py` = `9340DFA3…42344BA`
  - `src/boardwise/commands/review.py` = `86915BAD…7E5581`
  - `contracts/cli/v1.json` = `F201A0DA…E483719`
- 本批因果 hunk：`_CheckupProgress.enable_live/abort`、`_checkup_live_resume_identity`、
  `_checkup_resume_preflight` 的 live 分支、在线分支“下载→身份→DRC”顺序、`NO_CONNECTOR`
  的 `CheckupLiveConnectionLost` 与 wrapper 的 abort、在线 PCB 复用同一份物化归档。

## ③ 文件域与禁触

允许：`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、`contracts/cli/v1.json`、
新建 `tests/test_large_project_live_resume.py`、`tasks/large_project_b11b_live_resume.md`、
`evidence/large-project-b11b/REPORT.md`。合同由 `python -m tools.cli_contract --write` 重新生成。

禁止：engines/rules/其他 tests/fixtures/dsh/connector/B01–B11A 文档、真实编辑器/daemon、git 写、
`rm`/`unlink`/全量 pytest。碰这些会改写他线未提交改动或让 fake 验收失去隔离性。

## ④ 交付物与验收

- `project-file` 加载完成（blob + projectUuid 都在）后 `progress.enable_live`；per-page/netlist
  仍禁用。partial `scope=live-project-file`，`identity.input` 携 SHA-256/bytes/projectUuid，
  外加 engine/library/intent/interconnect/scope；无 blob 或无 projectUuid 不启用 live。
- preflight 只校验 runId/partial 结构；身份比对在下载后、DRC 前，`input/library/intent/
  interconnect/engine/scope` 任一变化 exit 2，不写 report、不改旧 partial。
- Ctrl-C 130 不变；DRC/canvas 的 `NO_CONNECTOR` 经 `progress.abort(interrupt_type=NO_CONNECTOR,
  exit_code=3)` 落 partial，退出 3；其他桥错误保持原语义（报告里的具名空洞）。
- live resume 复用 B10A/B 合并规则：已完成前缀跳过，PCB 只重读 geometry，
  findings/pcb_review/canvas 与一次性跑一致；顺序判断用下载 blob 物化的唯一临时归档。
- fake 验收：①NO_CONNECTOR→3+partial→重连续跑成功；②PCB2 中断→只跑 PCB2 且结果一致；
  ③blob/projectUuid/scope 变化拒绝；④per-page/netlist 拒绝、默认无 resume 无 scope 键。
- 变异：跳过身份比对、NO_CONNECTOR 不写 partial 两处必须先红，`cp` 恢复并核 SHA。

## ⑤ 纪律与红线

不连真实编辑器/daemon；不改规则/verdict；不把其他桥错误当中断；不按标题猜身份；不删宽断言；
不做第二套 resume；变异恢复只用 `cp` + SHA-256，禁 `git restore`；不做任何 git 写与直删。

## ⑥ 预算与交卷

最多 40 步/30 分钟。交卷须列：NO_CONNECTOR 与 PCB 实测命令与汇总行、身份矩阵、测试计数、
两处变异先红后恢复的 SHA、未覆盖（真实 V4/真机未做）。
