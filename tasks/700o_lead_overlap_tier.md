# 700O：沿引脚线路径不得保持 tier-1 候选

> 状态：完成（_route层级修复与117项聚焦通过）；但C11真正生产者为边界桩，页级硬拒未变。后续归700P补stub lead检查，不能用700O冒充P5通过。

## ① 前因后果

700N 的真机合成 P5 仍0候选。被拒 plan 中 C11.1 的 lead 从 `(1045,240)` 到 `(1062,240)`，VOUT 却从同一点直走到 `(1075,240)`，恰好沿脚线17单位，触发 `wire-on-pin-line`。`_route` 已计算 `lead_overlap` 并列入软 key，但 tier 只看 crossings/pin_hits/landing，因此该路径仍是 tier1 并凭短胜出。本批只让 lead_overlap 进入 tier 判定：有干净候选时沿脚线者降级；没有候选时才允许具名保留，不静默。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 为700B/D/F/H/I/J，SHA-256 `059076a8845ce40dd128527cbd95546c2f1efd8c5ebad4742ca95be84436c34c`；备份 `.tmp_700j/main-review/islandlayout.good.py`。
- 700J同23文件 **350 passed**；700N 合成 profile/circuit/presentation已生成，未apply、未保存。
- 700M WiFi 合同复用成功但几何失败，不能当通过基准。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- 新建 `tests/test_700o_lead_tier.py`；
- `.tmp_700o/**`、`evidence/700o/**`。

禁止改 presentationspec/drawcompiler/islandcompile/readability/pagecompiler/placement、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/700A–N证据/P5输入。禁止 git、删除、daemon、真机、全量测试；不得改页框、阈值、搜索顺序或新建router。

## ④ 交付物与验收

1. 先 cp+SHA 备份 islandlayout；新测试在未改生产上先红。以最小 C11.1 同形 lead + start/end 证明：当前 `_route` 会选沿 lead 的 tier1 短路径；修后若存在干净候选，沿 lead 候选不得留在 tier1，最终路径不得与 lead 共线重叠。
2. 保持既有 tier 语义：lead_overlap 不应掩盖 crossings/pin_hits/landing 的既有优先级；没有无重叠候选时允许具名保留最少违规路径，不得假报完全干净。测试同时钉“有替代”和“无替代”两例。
3. 用700N synthetic circuit/presentation/profiles重跑正式 page_box：保存 candidates/failures/rounds与新的硬拒。若本次只消除 wire-on-pin-line，其他 text/crossing 问题仍原样披露，不写成P5通过。
4. 聚焦：新测试 + `test_530c_island_routing.py`、`test_542_horizontal_label_carriers.py`、`test_542_fb_sense_route.py`、`test_201b_placement.py`、`test_538_island_compile.py`、`test_620a_replay_engine_current.py`、`test_618_p126_provenance.py`，独立 `--basetemp=.tmp_pt_700o`；不跑全量。
5. 至少两项变异：从tier判定删除lead_overlap→直接路径回tier1/测试红；把lead_overlap提到高于其它电气违规→既有优先级负控红。cp+SHA恢复。保存修改前后路径/gate。

## ⑤ 纪律与红线

复用现有route/tier/gate，不用软权重掩盖硬缺陷，不改普通网络习惯以外规则。不得改宽断言、skip/xfail、放页框或改网表。单进程带timeout；不真机、不git、不删除、不派下级、不workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多40步或30分钟，交回≤2000字：直接路径前后tier/坐标、先红/两变异、700N最新拒因、聚焦计数、证据路径。没有新路径或复跑只能交部分/停止。
