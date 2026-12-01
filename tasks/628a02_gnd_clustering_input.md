# 628A-02-layout / G3：单模块 `gndClustering` 输入接线

> 状态：**G3 接线与回归通过；正式页框路径未验收**。转页级 COMP 碰撞侦察。

## ① 前因后果

G2/`e70949c` 修好自由件货架方向，LED_A 首选 1560→210，但视觉仍全拒：地网仍是贯穿母线。
侦察实测 `gndClustering:{radius:60}` 与基线逐字节相同。`compile()` 目前只把
`presentation_spec.rail_cluster_radius` 灌进 budget（L1875-1878），完全没灌
`gnd_cluster_radius`，尽管 `_cluster_radius_for` 会同时读取两者。单模块 standalone compile
因此忽略文档已经声明的地网分簇。

## ② 当前树状态

- HEAD `e70949c`；其他线未提交文件禁触，真机后续必须新建独立 test board，本批不真机。
- drawcompiler 开工 SHA `19E70A7CED64063DCF204443BCC7216990F1C09D4EC244254BC9A06CFFC6F6C5`，
  备份 `.tmp_628a02_gnd/before/drawcompiler.py`。
- `railClustering` 已能生效；`gndClustering` 的 PresentationSpec schema/draft/序列化已存在，
  本批不新增键、不改变其语义。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/engines/drawcompiler.py`（gnd_cluster_radius 灌入及必要注释）；
2. 新建 `tests/test_628a02_gnd_clustering_input.py`。

主代理拥有任务书、`.tmp_628a02_gnd/`、`evidence/628a02_gnd/`。禁止改聚簇/旗位算法、文法、
pagecompiler、PresentationSpec、其他测试/docs/fixtures/connector、真机/git/全量/删除。
不得提高默认 radius、默认开启分簇、改 railClustering、拆岛或手摆坐标。

## ④ 交付物与验收

### 合同

- standalone `compile()` 在 budget.gnd_cluster_radius<=0 时，若 PresentationSpec 写了正的
  `gnd_cluster_radius`，必须把它灌入 budget；显式 budget 正值优先，文档不得覆盖。
- 未写 gndClustering 时保持0和几何/结果逐字节不变；railClustering 的既有灌入与较大者规则不变。
- 用真实 compile/context 断言，不能只测 PresentationSpec getter。P5 文档写 `gndClustering=60`
  后必须生效（budget=60、地网分簇确实发生），并给旗数/地网段长实测；不写仍为原图/原hash。
- 负控：budget=100 + 文档60 ⇒ 仍100；budget=0 + 文档60 ⇒ 60；文档无键 ⇒ 0。

### 先红、测试与变异

- 先写“文档60被忽略”回归并见红再修；跑新测试、053e/053f/548m/548c3/548d 邻域。
- 主代理至少两项变异：①去掉 gnd 灌入 → 文档60用例红；②文档覆盖显式 budget=100 →
  显式优先用例红。cp备份→红→cp+SHA恢复→绿。
- drawcompiler 变更后重录 replay → refresh provenance → 620a+618 应7 passed。
- 修后用 P5 `gndClustering=60` 重编译，独立逐脚和视觉重跑；不得把旗数增多直接当聚簇或通过。

## ⑤ 纪律与红线

只复用既有合同，不新造子系统，不默认开启，不改语义分岛、不删改宽旧断言、不 skip/xfail。
单进程带 timeout，不全量、不真机、不直删。主代理亲审 diff、独立测试/变异/渲染后只提交本批文件。

## ⑥ 预算与交卷格式

一个实现子代理，40步或30分钟。交回≤2000字：前红、命令→真实汇总、budget/旗数/段长前后、
变异与SHA、未覆盖。日志 `.tmp_628a02_gnd/`；没有真实读数只能交停止。
