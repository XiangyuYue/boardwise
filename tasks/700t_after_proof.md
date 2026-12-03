# 700T1：agent 工作单与 move-after proof 接入 live planner

## ① 前因后果

700S2 已有完整 LayoutPlan after，但 700R apply 仍对所有 attachmentOps 零写拒绝。直接打开
执行会让手造 ChangePlan 绕过 after。本批只让 agent 工作单、live planner 和 after-proof
形成可重算证据链，**不执行附件移动，不上真机**。700T2 才允许有效 proof 进入既有 apply。

为冻结旧 CLI/DSH 合同，不新增命令行参数：工作单携带 `attachmentDecisions + afterInput`，
proof 固定为 ChangePlan 旁的 `<stem>.after.json`。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700R/700S1/700S2 文件保留。
- agentadjusted SHA `076EC2BB3D91D6C9A8264396A342447C06D51483469B5852B60091FE51FC9B4B`。
- cli 当前 SHA `407B4309A2138133CF3C7E5E0511F336C1EC0B069649C77A3E534127ADFBFE8B`
  （仅 700R 的 21 行 apply 守卫）；moveblock `434DE521…56A6F` 只读复用。
- 备份 `.tmp_700t/baseline/`；相关基线 **207 passed in 4.01s**。
- 其它未提交改动不属本批。

## ③ 文件域与禁触清单

只许改 `src/boardwise/engines/agentadjusted.py`、`src/boardwise/cli.py` 的 move plan 必要段，
新建 `tests/test_700t_after_proof.py` 和 `evidence/700t/`。禁止改 moveblock/readability/
changeplan/commands/draw.py/contracts/cli/v1.json/旧测试/docs/fixtures/P5/dsh/connector/Rust。
不得改 argparse、DSH 工具、apply 的 700R 拒绝或真机执行段，不得新增第二套 executor/model。

## 公开合同

### 工作单

`propose_agent_adjusted_move(..., attachment_decisions=None, after_input="")` 可选：

```json
"attachmentDecisions": {"VINFLAG": "move-with-group", "MIDLABEL": "keep"},
"afterInput": "after-input.json"
```

- decisions 必须是非空 mapping，id 非空，action 只认 keep/move-with-group；afterInput 是
  非空字符串路径。decisions 与 afterInput 必须同时出现或同时缺省；空 decisions 拒绝。
- 不传这两个参数时，旧工作单字段/字节/nextCommand 完全不变。live `_move_work_order`
  在 `_open_cli` 前验证这些字段并返回工作单供 plan 使用。

### after-input/1

```json
{
  "schema": "boardwise.move-after-input/1",
  "beforeLayout": {"planVersion": 1, "...": "LayoutPlan"},
  "circuit": {"specVersion": 1, "...": "CircuitSpec"},
  "presentation": {"modules": [], "...": "PresentationSpec"},
  "profiles": [{"profileVersion": 1, "...": "SymbolProfile"}],
  "wireIndices": {"v1": 0},
  "labelIndices": {"MIDLABEL": 0},
  "flagIndices": {"VINFLAG": 0},
  "pinTips": {"R1": {"1": [100, 450]}},
  "pageBox": [0, 0, 1000, 800],
  "keepouts": []
}
```

`load_after_input(path)` 必须解析为现有 LayoutPlan/CircuitSpec/PresentationSpec/SymbolProfile，
拒绝未知 schema/类型/缺键/坏 JSON。不得发明第二套规格。

### after-proof/1

```json
{
  "schema": "boardwise.move-after-proof/1",
  "planSha256": "<ChangePlan 文件实际 SHA>",
  "sourceSha256": "<plan.source.inputSha256>",
  "input": {"...": "完整 after-input"},
  "afterLayout": {"...": "review.plan.to_jsonable()"},
  "review": {"checker": "boardwise-move-after/1", "ok": true,
             "identityDifferences": [], "hardViolations": []}
}
```

- `build_after_proof(plan, input_doc, plan_path)` 调现有 `layout_after_move` 和
  `review_move_after`，proof 含完整输入和 review.plan；review.ok=false 也生成供诊断，但
  `edit plan` 必须 exit 5，不能当可执行候选交付。
- `verify_after_proof(plan, proof, plan_path)` 从 proof.input 重新计算整个 expected proof，
  要求 review.ok=true 且**整个 JSON 文档相等**。计划/proof 任一字节被改、after 不合法、
  sourceSha 不一致或 LayoutPlan pageUuid 与 plan.source.page_uuid 不一致都拒绝。
- proof 路径由 plan 路径派生：`.with_suffix('.after.json')`；无附件计划不写 sidecar。

### live edit plan

- `_move_work_order` 返回工作单；有 decisions 时在打开 bridge 前加载 after-input。
- live group pins 仍按旧读取；任一 move-with-group 时，为页面所有普通 part 读取
  `sch.component_pins` 形成 page_pins（空表也算未覆盖）。
- 依次调用 `plan_attachments`、`plan_wires(attachment_ops=..., page_pins=...)`、既有
  `move_block_plan`，再生成 proof。review 不 ok 时 exit 5 并指出 proof 诊断位置。
- 无 decisions 时保持旧附件拒绝、旧 plan/JSON/调用序；有 decisions 的 `--json` 才增加
  `afterProof` 路径。

**700R 的 `_cmd_edit_apply` 零写拒绝在本批一字不改；有效 proof 仍不能 apply。**

## ④ 交付物与验收

- 工作单旧输出不变、非法 decisions/afterInput 在 bridge 前拒绝。
- after-input/proof 全 round-trip；有效 keep+move 合成页能经 fake live planner 生成
  attachmentOps 与 proof，proof 重算相等。
- 篡改 plan、proof.input、afterLayout、review.ok、sourceSha/pageUuid 均拒绝；缺 proof
  apply 仍走 700R exit5 且 `_open_cli` 未调用。
- review 不 ok 的 plan exit5；无附件旧 plan 不写 after sidecar，旧 JSON 键不变。
- 至少两项变异：verify 只比较 ok 而不重算/比较 after，篡改用例先红；live planner 不传
  attachment_ops 给 move_block_plan，proof/计划一致性用例先红。cp+SHA 恢复。

聚焦：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700t_after_proof.py tests\test_agentadjusted.py `
  tests\test_591_work_order.py tests\test_037_moveblock.py `
  tests\test_700r_attachment_move_contract.py tests\test_700s2_move_after.py `
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700t
```

另跑 `tests/test_540_cli_draw.py` 证 CLI 树未变；不重建 cli/v1.json，不跑全量。

## ⑤ 纪律与红线

零 git/restore/rm/移动删除/真机/daemon/doc.list/geometry/netlist/render/apply/P5/全量/
旧断言放宽/skip/xfail/调参/搜索梯/额外代理。不得删除 700R 守卫、不得声称执行/视觉能力。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤2000字，含文件/API、命令→汇总行、两项变异
红项和恢复 SHA、旧 CLI/工作单兼容与未覆盖；明确未做执行/P5/视觉/真机。主代理独立复验。
