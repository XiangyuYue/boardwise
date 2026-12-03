# 700P：边界桩的 lead_overlap 检查

> 状态：在途；只补 `_stub_leg_hits` 的 lead 约束，不改 `_route` 的700O结果。

## ① 前因后果

700O 证明 C11.1 的17单位沿脚线来自边界桩 `_name_one_net/_stub_leg_hits`，不是 `_route` 主连接。当前桩规则只有 foreign run / foreign tip / own run / body / others extent / text 六项，沿脚线的短桩可被判 clear 并胜出。700O 已把 `_route` 的 lead_overlap 降为 tier2并保留具名路径，本批只给桩链补同一约束：沿 lead 的候选不得 clear；无合法出口时仍走既有 least-damaging 并保留真实注记。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 为700O，SHA-256 `ccf1ccc2…8694`（以实施代理当前文件hash复核为准）；700O备份 `.tmp_700o/islandlayout.fixed.py`。
- 700J同23文件 **350 passed**；700O新聚焦 **117 passed**。
- 700N synthetic输入只读，未apply、未保存；C11.1 lead=(1045,240)→(1062,240)，直接桩到(1075,240)。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- 新建 `tests/test_700p_stub_lead.py`；
- `.tmp_700p/**`、`evidence/700p/**`。

禁止改 `_route` 的700O逻辑、presentationspec/drawcompiler/islandcompile/readability/pagecompiler/placement、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/700A–O证据/P5输入。禁止 git、删除、daemon、真机、全量；不得改页框、阈值、搜索顺序或新建stub/router。

## ④ 交付物与验收

1. 先 cp+SHA 备份 islandlayout；新测试在未改生产上先红。用C11.1同形 lead 证明直接短桩与 lead 重叠时不得 clear，存在合法替代时选替代；无替代时保留既有least-damaging和真实注记，不能假干净。
2. 为 `_stub_leg_hits` 增加可选 `lead_lines`（默认空，旧调用不变），将 lead 重叠纳入现有第2类共线拒绝，**保持六标志返回形状与 key 顺序**。`_stub_cost` 与折角检查都必须传入同一 `field.leads`，不能只修直桩不修折角第一腿。
3. 700N 重跑正式 page_box：目标 `wire-on-pin-line C11.1` 消失；保存新路径/tier/硬拒。其它 text/crossing 仍原样披露，不写成P5通过。
4. 聚焦：新测试 + `test_542_horizontal_label_carriers.py`、`test_530c_island_routing.py`、`test_700o_lead_tier.py`、`test_201b_placement.py`、`test_538_island_compile.py`、`test_620a_replay_engine_current.py`、`test_618_p126_provenance.py`，独立 `--basetemp=.tmp_pt_700p`；不跑全量。
5. 至少两项变异：stub调用漏传lead_lines→直接桩回clear/测试红；把lead检查放到只影响报告而不影响clear的位置→硬拒仍在/测试红。cp+SHA恢复。保存修改前后plan/gate。

## ⑤ 纪律与红线

复用现有stub搜索与readability尺，不通过新权重、删字、放页框或改网表凑过。不得改宽断言、skip/xfail。单进程带timeout；不真机、不git、不删除、不派下级、不workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多40步或30分钟，交回≤2000字：直接桩前后路径/clear、先红/两变异、700N最新硬拒、聚焦计数、证据路径。没有实际C11改善或复跑只能交部分/停止。
