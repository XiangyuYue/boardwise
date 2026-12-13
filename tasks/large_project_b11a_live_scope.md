# B11A — live checkup 的 project-file tier 板级范围

> 状态：**主代理 fake 复验通过（2026-12-13）；B11B 已完成。只做选板，真实 V4 未验收。**

## ① 前因后果

B02B 的离线 `checkup --file --board UUID` 已验收，B10B 离线 PCB resume 已闭环。B11 需要
live 范围与断线恢复；本批先做范围。旧 `_checkup_out_preflight` 对任何无 `--file` 的
`--board` 直接 `board-unsupported-online`；`_read_online_drc` / `_render_canvas_images`
逐页、逐 PCB 打开全部文档。B11A 只支持 project-file tier：该档模型/归档有 BOARD uuid
和 `BoardRef.page_uuids`；per-page/netlist 没有可证明的板身份，具名拒绝
`board-unsupported-tier`，不按标题猜。

## ② 当前树状态

HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交。B02/B10B 离线语义不动；
本批因果 hunk：preflight 放行 live `--board`、在线加载后复用 B02 选择器、DRC/render 按
所选 uuid 过滤、PCB DRC 用归档 `Document.uuid` 匹配 `doc.list`、PCB runner 传 B02 units。

本批文件 SHA-256：

| 文件 | SHA-256 |
|---|---|
| src/boardwise/cli.py | 9340DFA3AE90275523502B52ED19A831E0E71E32DD3B45C42089AEF3E42344BA |
| src/boardwise/commands/review.py | 86915BAD3988579C95623AC752875D7AE4292A19F8DBA94DD3EADC5F637E5581 |
| src/boardwise/engines/pcbreview.py | A20B3EB89DA9FF564B3F8500250447206709070544EB169B65635C1E668D6821 |
| contracts/cli/v1.json | F201A0DAB46FA0E2F41D3BEDE26303605E48192643CA8353B6B9D3E5BE483719 |
| tests/test_large_project_live_scope.py | BBB3FC8DB5F05A6A437AB4B2EC01FC9E952B83704E7BE49801135276217D9B8E |
| tests/test_large_project_board_scope.py | 8EE093FF6E81B3DCF32C0F602B2B3887D40CBCBC272696DF27C20297B15958DC |

## ③ 文件域与禁触

只改/新建：`src/boardwise/cli.py`、`commands/review.py`、`engines/pcbreview.py`、
`contracts/cli/v1.json`、`tests/test_large_project_live_scope.py`、本文件、
`evidence/large-project-b11a/REPORT.md`。另有一处**例外并披露**：B02 的
`tests/test_large_project_board_scope.py` 中 `test_online_board_is_refused_before_touching_the_daemon`
断言的是 B11A 明确取代的旧行为（live `--board` 在 preflight 即拒），已改为
`test_online_board_reaches_the_tier_ladder`（断言梯级被调用、无模型 exit 3、不写报告），
其余 B02 用例未动。未改 rules、fixtures、dsh/connector、B01–B10B 其它文档。

## ④ 交付物与验收

- preflight 放行 live `--board`，live `--resume` 仍由 `_checkup_resume_preflight` 拒。
- 在线 project-file 加载后复用 `_explicit_board_scope/_board_scope_model/_explicit_pcb_units/
  _finish_board_scope`；只保留所选板。per-page/netlist 具名拒绝，exit 2、不写报告。
- 原理图 DRC/render 按所选 `BoardRef.page_uuids`；PCB DRC 按归档自己的 PCB `Document.uuid`
  与 `doc.list` 匹配；缺 uuid 拒绝 `pcb-unit-uuid-missing`，doc.list 缺该 uuid 则具名 missing。
- PCB runner 传所选 B02 units；`drc.ruleset` 第一节即所选 PCB；`pcbDocuments` 只计所选；
  焦点 finally 恢复。
- scope/omitted/missing/projectComplete 与 B02 一致；显式范围恒 incomplete，无 ERROR exit 3。
- 默认（无 board）行为不变、无 `scope`。

## ⑤ 纪律与红线

除下方披露的一次误连外，其余全程 fake bridge，未写设计，未改规则/verdict，未按标题猜身份，未新增第二套
选择器，未删宽断言，未做 live resume，未 git 写、未 rm/unlink，未跑全量。变异用 `cp` 备份 +
SHA-256 恢复，未用 `git restore`。

## ⑥ 预算与交卷

命令与读数见 `evidence/large-project-b11a/REPORT.md`。未覆盖：live resume（B11B）、
真实 V4 编辑器上机、真实断线恢复、跨机器 partial。

## 纪律披露（必须读）

本机 61190 上有一个 **2026-12-12 10:06 就已存在** 的 boardwise daemon。第一次跑新测试时
六个用例尚未请求 fake fixture，`BOARDWISE_NO_AUTO_DAEMON=1` 只阻止**启动**新 daemon、
不阻止连接已存在的 daemon，因此那一次 run 连上了它，只做了 checkup 的只读动作
（doc.open/sch.drc_check/pcb.drc_check/render + 焦点复位），没有写设计。发现后立即给六个
用例补上 `fake_bridge` fixture，此后所有读数均来自 fake bridge；161+6 条测试与变异均未再连
daemon。该 daemon 不是本批启动的，未杀、未重启。这个披露同样写进任务书与交卷。
