# LCEDA CLI 原生 DRC 命令面（2026-12-05）

## ① 前因后果

上一批已完成 `boardwise lceda status` 与 `boardwise lceda preflight`：CLI 安装可
静态识别，显式 session/project/page 身份可做固定 identity-only 预检；但三种已有的
封闭 DRC evidence 操作仍只有 Python 适配器入口，用户无法从 CLI 取到原理图或 PCB 的
宿主原始结果。本批把这三个固定操作接到只读命令面，解决“能预检但不能取 DRC”的缺口。

原始拒因仍有效：官方 Electron launcher/context、真实 CLI session 尚未验证；因此本批
不把 fake runner 或静态安装写成官方 CLI 已接通，也不借 bridge/offline 结果补齐。

## ② 当前树状态

分支 `main`，HEAD `d2626046347fd7dd2874c131c0236ef1793886f6`。工作树为混合未提交状态，
绘制线、shared、文档和环境产物均属既有改动，不在本批范围。本批实现前已备份并记录：

```text
src/boardwise/commands/assembly.py  2E9B1CC9C1960E28C8425243C2BF1B34C98F50B633F5672AE15A1BD20412D72C
src/boardwise/cli.py                B2B4CA0ED58FC8692C3AB45716A6016C909B1B1C15C802FC40094563681076D5
tests/test_lceda_cli_surface.py     0E22E74AF532E1CB105DDAC975351CC878E87225422740B211FE8549689A6159
tools/cli_contract.py               F3DCE16AA6AB8633A48F0431BB8D0A3626EC8288EF05208A53AD44092A1C4497
```

实现因果项是 assembly 的 `lceda drc` 子解析器、CLI `_cmd_lceda` 的 preflight→一次
evidence 调用顺序、合同快照与 surface 测试；适配器生产逻辑未改。

## ③ 文件域与禁触清单

允许修改：`src/boardwise/commands/assembly.py`、`src/boardwise/cli.py`、
`tests/test_lceda_cli_surface.py`、`tools/cli_contract.py`（若合同生成器需要）、
`contracts/cli/v1.json`（仅由生成器更新）、本任务书。`PROGRESS.md` 由主代理记录。

禁止触碰 `src/boardwise/lceda_cli.py`、review/checkup、DSH、connector、bridge action、
shared、绘制代码、既有 fixtures、历史 evidence、真实工程和其他代理未提交改动；不把
新命令接进 Boardwise verdict 或审查流程。

## ④ 交付物与验收

新增：

```text
boardwise lceda drc pcb --mode cached|get-fresh --cli PATH --session ID \
  --project UUID --page UUID [--include-groups] [--json PATH]
boardwise lceda drc schematic --cli PATH --session ID --project UUID --page UUID \
  [--json PATH]
```

命令先做显式安装发现和 identity-only preflight，成功后只调用一次相应固定操作：
`PCB_Drc.getDrcResult`、`PCB_Drc.checkDetailed({includeGroups})` 或
`SCH_Drc.check(true, false, true)`。输出 `boardwise.lceda-cli-drc/1`，保留 installation、
preflight、evidence 和原始 transport；预检或 evidence 不完整返回 3，输出父目录缺失或
参数拒绝返回 2，完整宿主 evidence 返回 0。错误不折叠成空 DRC，不输出 verdict。

负控制必须钉住：预检失败时不得进行第二次 DRC 调用；原理图必须使用 schematic 页型和
`SCH_Drc.check`；`--include-groups` 只能和 PCB `get-fresh` 组合；不接受任意 JS，不回退
bridge/offline。

## ⑤ 纪律与红线

本批不执行 git add/commit/push/checkout/restore，不删除文件，不启动官方 GUI/CLI，不做
真机 `test`/`test2` DRC，不接 review/checkup/DSH。pytest 使用独立 basetemp；合同由
`tools/cli_contract.py --write` 生成。变异必须用副本恢复并核 SHA-256。

## ⑥ 预算与交卷

聚焦测试：

```text
.venv/Scripts/python.exe -m pytest tests/test_lceda_cli_surface.py \
  tests/test_lceda_cli_adapter.py tests/test_540c_contracts.py tests/test_owner_rules.py \
  -q --basetemp=.tmp_pt_lceda_drc_surface_final
```

本批交付应报告测试汇总、合同校验、两项变异的首红读数与恢复 SHA、未覆盖的真实
launcher/session/真机和 review/checkup 集成。DSH 不新增工具面，因此不做 dsh-plugin
同步；理由是本批仅增加本地 CLI 适配入口，尚未形成 DSH 可调用合同。
