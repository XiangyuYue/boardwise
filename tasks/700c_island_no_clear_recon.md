# 700C：子岛 no-clear 出口合同侦察

> 状态：侦察完成；生产零改动。变体 A 已被主代理视觉拒收，变体 D 经复测选定：只放宽 key[4]、保留 key[5]；实施归 700D。

## ① 前因后果

700B 已修复 length=null 脚尖不登记问题，P5 六岛机器全绿，主代理两项变异与 T1 窄视觉通过。但独立负例显示：`compile_island` 对 block note 明确写 `no clear way out / reader must not expect the name to be legible` 的图仍返回 `ok=True`；正例 T1 也仍带该注记。700B 因此只算窄修复通过、批级未完全验收。证据 `evidence/700b/MAIN-REVIEW.md` 与 `.tmp_700b/main-review/negative.log`。本批只回答：附着件自身 extent 是否制造假 no-clear；no-clear 应在 compile 还是视觉层拒绝；下一最小实施批是什么。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 是 700B 本线改动，SHA-256 `534123b373f9125224e4a7572cbb42205aec51ffd37a87c376490854c7392128`；固定备份 `.tmp_700b/main-review/islandlayout.fixed.py`。
- 新测试 `tests/test_700b_island_sibling_pin.py` 未跟踪；其余生产与既有测试未由本线修改。
- 700B 独立聚焦 **163 passed**，恢复后新测试 **5 passed**；P5 六岛 gate 全 ok，其余五岛 hash 不变。

## ③ 文件域与禁触清单

只读 `islandlayout.py`、`islandcompile.py`、`readability.py`、700A/B 证据与相关测试。侦察代理只许新增 `.tmp_700c/**`、`evidence/700c/**`。不得修改任何 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/700A/700B/P5 输入，不得改本任务书。禁止 git、删除、daemon、真机、全量测试、功能 kind/ROLES/页框/全局权重改动。

## ④ 交付物与验收

1. 对正例 T1 与 700B 负例分解 `_stub_cost`：逐项说明哪个 hit/row 使候选非 clear，附着件自身 extent 是否恒触发，body 与 pin-tip extent 各自作用是什么。给实际坐标和候选路径，不靠注释猜。
2. 用不改生产的探针对比至少三种最小处置：A 排除附着件自身 extent；B 只对明显非法 no-clear 在 compile 层拒绝；C 保持 compile ok、由交付/视觉拒绝。预测对 P5 六岛 hash/gate、既有 542/538/520/530 邻域和旧 least-damaging 合同的影响。需要时可在 `.tmp_700c` 复制源做受控探针，但不得写生产。
3. 回答公开合同的正确 refusal 层：区分“电气非法”“文字不可读”“机器候选 ok 但交付视觉判废”，不得为了迎合 700B 原句擅自把所有 no-clear 改成 compile failure。
4. 交付唯一推荐后续小批、先红断言、影响面和停止条件。若证据显示需两批（自身 extent 误判与接受政策），明确先后和原因，不打包。
5. 保存命令、日志、结构化结果与 hash；不转 agent-adjusted，不把探针 ok 写成整页/视觉通过。

## ⑤ 纪律与红线

复用现有 search/gate；机器与视觉不互替。不得删改宽断言、skip/xfail、放宽页框或新建第二套 router/placer。离线单进程、命令带 timeout；不真机、不 git、不删除、不派下级 agent、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

最多 40 步或 30 分钟，交回≤2000字：逐项 cost、三种处置与预测、推荐唯一后续批及先红方式、实际命令/读数/证据路径。没有几何与合同证据不得转实现。
