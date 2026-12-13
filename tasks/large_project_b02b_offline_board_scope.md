# B02B 任务书：离线 `checkup --file ... --board UUID`

> 日期：2026-12-13　批次：B02B（大工程 checkup，M1）　状态：**B02A–B02E 已全部收口，主代理最终集成验收通过**
> 上游：`tasks/large_project_b01_scope_contract.md`（C1–C8，只引用不改）；
> `tasks/large_project_b02a_board_resolver.md`（A1–A7 helper 合同，只引用不改）；
> 总计划 `tasks/large_project_checkup_plan.md`（只引用不改）。

## ① 前因后果

外部大工程 `checkup` 不能选板：14 板 / 70 页工程只能整工程跑，既慢又无法只交一块板的结论。B01 已把
板级寻址、覆盖披露、默认兼容与拒绝语义冻结成合同；B02A 已把唯一 `resolve_board_uuid(boards, value)`
落在 `core/netlist.py`（本批禁止修改）。B02B 只做一件事：让**离线** `checkup --file ... --board UUID`
按容器声明的 BOARD uuid 审查所选板，默认无 flag 一字不变。

## ② 当前树状态

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`；工作树混合未提交，含他人多线改动。
- 开工前备份与 SHA 见 `.tmp_large_project/b02b/backup/`：`cli.py` 2B4C…、`review.py` 073B…、
  `checkup.py` FDAD…、`pcbreview.py` 07A7…（本批复核一致）。
- 本批完成后 SHA：`cli.py` 47C10B3C…、`commands/review.py` 5B45AC67…、`engines/checkup.py`
  E2776E3A…、`engines/pcbreview.py` 133CEA0F…；新测试 `2C81B26A…`。
- 改动只在自有 hunk：解析器加可重复 `--board`；离线模型载入后按 helper 选板并派生 `ProjectModel`；
  PCB runner 增可选 unit/board 过滤；completion 追加显式范围理由；报告 additive `scope`；
  markdown 披露。`core/netlist.py` 未改（7A003BA4…，B02A 成果）。

## ③ 文件域与禁触

允许改/新建（实际）：

- `src/boardwise/commands/review.py`、`src/boardwise/cli.py`、`src/boardwise/engines/checkup.py`、
  `src/boardwise/engines/pcbreview.py`
- `tests/test_large_project_board_scope.py`、`tests/_pcb_cache.py`（见下「越域声明」）
- `tasks/large_project_b02b_offline_board_scope.md`、`evidence/large-project-b02b/REPORT.md`

**越域声明**：`tests/_pcb_cache.py` 是会话级 PCB 缓存包装器，docstring 自述“与真实 runner 签名兼容”；
新增 `units`/`board_uuid` 关键字后它必须透传，否则新路径在 pytest 下 TypeError。改动仅为签名与
bypass 分支（显式范围不进整文件缓存），未改任何断言。其他测试、fixtures、`core/netlist.py`、
`contracts/cli/v1.json`、B01/B02A 文档、TASKMAP/SCHEDULE、dsh-plugin、connector 均未改。

禁触（未碰）：`outputs/011e*`、`014_*`、`015b_*`、`016_*`、依赖目录、真实工程容器；零 git 写、
零 `rm`/`unlink`、零 worktree、零 daemon/编辑器。

## ④ 交付物与验收

1. `checkup --board` 可重复；空白/未知/同值重复/无 UUID/同 UUID 多板分别具名拒绝（`empty-board-flag`、
   `unknown-board`、`duplicate-board-flag`、`non-addressable-board`、`ambiguous-board-uuid`），exit 2，
   读模型后、规则/报告前，不写 `report.json`。
2. 在线 + `--board` 在 `_checkup_out_preflight` 具名拒绝 `board-unsupported-online`，不连 daemon。
3. 显式范围 `scope` 按 C3：`kind/requested/covered/omitted/missing/units/complete/projectComplete`；
   页成员以 `BoardRef.page_uuids` 为权威，`page_attribution_from_archive` 只补存在性/title/components；
   派生模型保留 `source`/`project_raw` 与原 `BoardModel` 对象（身份、跨页、未证数据不丢）。
4. PCB 只复用 `review_units`/`run_pcb_review`：所选板 PCB 才读；他板不读；空链进 `pcbUnlinked`；
   同 uuid 两份 PCB → `ambiguous-pcb-link` exit 2。
5. 跨板声明只在两端都在范围内求值；范围外进 `omitted.crossBoardNets`，`provenCount` 不增，
   `source.crossBoardNets` 增 `declared/evaluated/notEvaluated`；不焊网。
6. 显式范围恒 `projectComplete=false`、`completion.verdict=incomplete`；无 ERROR exit 3、有 ERROR exit 1。
   默认无 flag：无 `scope` 键，按 C2 预热同 out 对拍除顶层 `generatedAt` 外递归全等。
7. 已覆盖主要 C6 路径并有真实差异化 module/datasheet 断言；但主代理确认 re-gate 丢范围理由、测试 `pcbs=()` 前提失真，且 CLI interconnect、unproven/NC、markdown 与同 UUID 负例未闭合。两处因果变异先红后 cp 恢复核 SHA 仅证明已测路径，不等于合同完成。

## ⑤ 纪律与红线

零 git 写；不删文件（本批无需删除）；不跑全量；pytest 只用
`.venv/Scripts/python.exe -m pytest <点名> -q -n 6 --dist loadfile --basetemp=.tmp_pt_b02b_*`；
不 skip/xfail、不删宽既有断言、不调参凑过；不新增第二套 selector/model/PCB runner；不改规则与
verdict 词汇；公开文档不写外部真实工程名。

## ⑥ 预算与交卷

实际约 90 分钟（超 30 分钟预算，因变异恢复期间为对拍换了修改前版本并逐字重建两个文件，SHA 已核回）；
命令 → 原始汇总 → 差异、变异/恢复 SHA、默认对拍、未覆盖与 DSH/contracts 影响见
`evidence/large-project-b02b/REPORT.md`。未完成项：C6.9 的 NC/规则级实跑、CLI 级 interconnect
文件、markdown scope 文案断言（详见 REPORT §5）。
