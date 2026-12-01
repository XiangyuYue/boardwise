# 628A-02-layout / G2：自由件货架的有符号位置

> 状态：**G2 机制修复与回归通过；整页视觉未验收**。文法角色、地网聚簇和其他绕行另批。

## ① 前因后果

`be99419` 的侦察与主代理复核证明：P5 的 R9 是唯一 `kind=free`，链 `progress=(0,-1)`，
链尾 U5=(0,-640)，当前 `shelf_y=axial` 恒正，却把自由件放到 (50,+540)，与“past the chain/
row shelf below”相反。LED_A 因而达1560，换 spacing/pose 只缩放。链条自身坐标是
`progress*axial`，所以 shelf_y 必须取该有符号末端的 y，而不是轴向长度绝对值。

## ② 当前树状态

- HEAD `be99419`；其他线未提交文件禁触，真机后续必须新建独立 test board，本批不真机。
- drawcompiler 开工 SHA `FC10A09058F4E2DAF4542E51D68B3116E4B6EC5A33FF79ED0F81686FC74FC5E8`，
  备份 `.tmp_628a02_sign/before/drawcompiler.py`。
- P5 实测：R9 kind=free，U5 是链尾；`640-10-40*2.2=542→snap540`，x/y 均吻合。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/engines/drawcompiler.py`（shelf_y 及必要注释）；
2. 新建 `tests/test_628a02_free_shelf_direction.py`；
3. `tests/test_201b_placement.py`（仅主代理证据核实后的 PGND 病历口径与注释，不改生产判据）。

主代理拥有任务书、`.tmp_628a02_sign/`、`evidence/628a02_sign/`。禁止改文法、PresentationSpec、
gndClustering/railClustering、pagecompiler、其他测试/docs/fixtures/connector、真机/git/全量/删除。
不得引入角色、拆岛、调大页框/GAP/预算、手摆坐标或新建布局子系统。

## ④ 交付物与验收

### 合同

- `shelf_y` 必须等于 `progress * axial` 的 y（向下为负、向上为正、水平为0），不是 `axial` 的
  绝对值。自由件仍落在链尾之后；不改变槽位分类、x 货架、其他 origins/poses/residue。
- P5 回归必须走真实 `_prepare` + `_chain_and_shelf_layout`：R9.y 小于链尾 U5.y，
  LED_A 各段总长≤300；除 R9 外所有 origin 与基线逐值一致。断言实际坐标/总长，不只 `ok`。
- 负控：不改文法角色（R9 仍 free）、旗数与 PGND/SEC_GND/A15/VOUT 合同；现有 CH34/反激/
  服务支路/二维座位测试不得用来凑过。水平/向上语义由既有负控或新增小断言说明，不能回到绝对值。

### 先红、测试与变异

- 先写 P5 回归并在生产改动前亲见 R9.y/LED_A 双红，再修。
- 聚焦：新测试、`test_201b_placement.py`、`test_543g_service_consumers.py`（若存在）、
  `test_548c6_two_dimensional_seats.py`（若存在）、`test_548d_service_consumers.py`、
  `test_548d_series_consumers.py`、`test_548d_page_arrangement.py`；不存在项改列实际相邻测试，不虚报。
- 主代理至少两项变异：①恢复 `shelf_y=axial` → P5 双红；②取反为 `-progress.y*axial`
  （把自由件放到链的另一错误端）→ 同一回归红。cp备份→红→cp+SHA恢复→绿。
- drawcompiler 变更后重录 `replay.py` → `refresh_provenance.py` → 620a+618 应7 passed。
- 修后重新编译 P5，独立逐脚与视觉必须重跑；本批不能仅凭坐标变小就称视觉通过。

## ⑤ 纪律与红线

一处机制，无新子系统、不改语义、不删改宽旧断言、不 skip/xfail、不调参凑过。单进程带 timeout，
不全量、不真机、不直删。主代理亲审 diff、独立测试/变异/渲染后只提交本批文件与必要 provenance。

## ⑥ 预算与交卷格式

一个实现子代理，40步或30分钟。交回≤2000字：根因行、前红、命令→真实汇总、R9/LED_A 前后、
变异与SHA、未覆盖。详细日志 `.tmp_628a02_sign/`；没有真实读数只能交停止。
