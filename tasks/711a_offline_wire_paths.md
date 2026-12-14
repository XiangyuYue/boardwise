# 711A — offline LayoutPlan 的显式 wirePaths 集成

## ① 前因后果

Test V4 反激仍有 SEC_SW 穿 C11、LED_K 穿 R7/压字。主代理生成 v1 多器件
工作单（D3/U5 同移 10）和两条正交 wirePaths 后，`edit plan --layout` 实测拒绝：
`this first version translates plain parts only; ... wirePaths ... is a later batch`。
但 `moveblock.plan_wires` 与 700Z/700AL 已支持声明路径和 after-proof。缺口只在
offline `plan_layout_move` 的包装与 after-input 来源，不得 monkeypatch 绕过。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `agentadjusted.py` 派单前无未提交改动，SHA：
  `EFC7C766974ABE65657CF898AE08AA899E211987895B2191FFDC4B93AF49F789`。
- `test_offline_move_plan.py` SHA：
  `ED3F61180DB23581EE5C0BE3299029EC7C2A5F521891EB7F2146BD2B38F79887`。
- 两文件已备份至 `.tmp_711a/backup/`。反激工作单在 `evidence/711a/work.json`，
  仅 evidence，不是生产输入。

## ③ 文件域与禁触清单

允许：`src/boardwise/engines/agentadjusted.py`、`tests/test_offline_move_plan.py`、
本任务书、`evidence/711a/`、`.tmp_711a/`；主代理验收后登记 TASKMAP。

禁止：moveblock、layoutgeometry、ChangePlan、cli.py、drawcompiler/pagecompiler/
placement、fixtures、test_doc_claims、owner、其他线测试和文档、真机/daemon。
不得新建第二套 planner、router 或 after-proof，不得放宽 live 拒绝。

## ④ 交付物与验收

- `plan_layout_move` 接受并转发合法 `wirePaths` 给既有 `moveblock.plan_wires`，
  其它流程 `resolve_group → check_grid → plan_wires → check_target_free →
  plan_islands → ChangePlan → after proof` 不变。未声明时逐字节旧行为。
- offline v2 工作单的 after-input 由 planner 生成（既有事实），因此
  `wire_paths_of` 的 `attachmentDecisions + afterInput` 强制要求只适用于 live；
  offline 允许缺省，但仍做完整形状/正交/重复/有限数校验。不得伪造 afterInput。
  live 缺 afterInput 仍必须拒绝，700Z/700AL 旧测试不得改变。
- offline `attachmentDecisions` 的 `keep` / `move-with-group` 是合法语义输入，
  必须转交 `plan_attachments` 全量重证；`afterInput` 与 `move-to` / targets 仍拒。
  未声明 wirePaths 时给 decisions 也拒，缺决策/错附件不得放行。
- `test_offline_move_plan.py` 的“wirePaths later batch”旧拒绝改为真实能力钉：
  声明路径被逐点画出、router 不被调用、after-proof 重算通过；live 缺 afterInput
  仍拒，非正交/空表/重复点仍拒。旧文档无 wirePaths 不变。
- 聚焦：`test_offline_move_plan.py`、`test_700z_agent_wire_paths.py`、
  `test_700af_shared_wire_junctions.py`、`test_700al_group_shared_t.py`、
  `test_700t_after_proof.py`、owner/layer 邻域，basetemp `.tmp_pt_711a`，不跑全量。
- 至少两项变异先红：删除 wirePaths 转发；把 offline 缺 afterInput 也误拒。
  恢复 cp+SHA。主代理独立复验后用反激工作单跑 after。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| offline v1 多器件平移 | 合成声明路径 + 反激工作单 | 不支持旋转/镜像/CBB |
| offline v2 旋转 | 既有拒绝/行为不变 | 不借本批扩大 |
| live afterInput | 缺失仍拒，700Z/700AL 不变 | 不放宽 live |
| after-proof | 同一 projection/review/recompute | 不等于 native/视觉通过 |
| 单/多板、CBB | 单 LayoutPlan，CBB 仍拒 | 不扩展业务范围 |
| 真机 | 未覆盖 | 不连接或写入 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得 monkeypatch 过闸、
调宽断言、skip/xfail、复制 planner、删旧拒绝或格式化他人 hunk。长命令带超时，
交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_711a/` 或 `evidence/711a/`。主代理负责
关键 diff、独立测试/变异和反激 after/视觉验收。

## 主审结果

offline wirePaths 与附件决策集成通过：恢复后 157 passed、owner/layer 47 passed；
两项主代理变异分别 5 failed/49 passed、16 failed/38 passed 并 cp+SHA 恢复。
反激 after review 未通过，按 `FLYBACK-BLOCKED.md` 停止，不做视觉或交付。
