# 628A-02-layout / G1：光耦指示串联支路 `led-series`

> 状态：**停止 / 未验收，已回滚**。当前布局评估模型与新增支路角色不兼容，保留反证，改立语义布局重构项。

## ① 前因后果

G2 修自由件货架方向、G3 接地网聚簇、stubLaneReserve 解决 COMP 后，独立逐脚仍全通但视觉全拒。
共同剩余根因之一是 R9（VOUT→LED_A）没有文法角色，`kind=free`，反馈/指示支路没有宿主。
`ROLES` 只有 transformer/switch/sense/clamp/sec/output/feedback/opto/compensation/aux 等，
没有“输出到光耦 LED 另一侧的串联电阻”。需要让文法说出这条支路，而不是让 agent 手摆它。

## ② 当前树状态

- HEAD `55376d2`；其他线未提交文件禁触，真机后续必须新建独立 test board，本批不真机。
- flyback.py SHA `B206F734E3E9C8466C7BB5EA0B9CFCB59BFD4CE9CB7C9D4CD08A4FA52C263C3B`；
  test_113 SHA `8034384B44E9A7913093EE472283911DB1934B609AE4D0DB189504671C8F6667`；
  test_676 SHA `AAD18C478CCF717C8FE604ABDF6196B1E98FEBA50A70D84DF529B61447FB0141`。
  均备份 `.tmp_628a02_led/before/`。
- P5 现状：R9 free，LED_A=1560→210（G2已缩短），但功能关系仍不成立；独立视觉另有地母线/绕行，
  本批不承诺一并解决。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/engines/grammar/flyback.py`；
2. 新建 `tests/test_628a02_led_series.py`；
3. `tests/test_113_flyback_grammar.py`（仅真实命中后的角色计数/关系断言）；
4. `tests/test_676_flyback_values.py`（同上）；
5. `tests/test_602_flyback_ground_pairs.py`（仅新增 led-series/led-anode 角色行）；
6. `tests/test_143b_grammar_contracts.py`（仅新增 near(R9,U5) 约束）；
7. `tests/test_628a02_free_shelf_direction.py`（G1 后改钉 R9=led-series，不断言几何变化）。

主代理拥有任务书、`.tmp_628a02_led/`、`evidence/628a02_led/`。禁止改 drawcompiler/pagecompiler/
PresentationSpec/其他测试/docs/fixtures/connector、真机/git/全量/删除。不得改 REQUIRED_ROLES、
把支路设为必备、按 id 顺序挑候选、把 LED_A 接到 COMP、改电气连接或手摆坐标。

## ④ 交付物与验收

### 结构判据

- 识别且只识别：`found.vout` 经一个二端件到光耦 LED 的另一侧网（非 `led_cathode`、非 sec_gnd/
  pgnd/bus/vout 等），该二端件为 `led-series`，该网为 `led-anode`。按网 class、光耦两侧和 edges
  判定，不按位号/脚名/网名/id顺序。
- 无此支路时为空；多个不同候选网/件无法唯一裁决时不得偷偷挑第一个，须留未绑定/披露。
- **保守边界（主代理复核 2026-12-01 追加）**：`_comp_node` 在无补偿网络时返回空，此时光耦的
  三极管面**未命名**。若光耦此时仍有多个可辨的面，即使只有一个 VOUT 支路，也不能证明它喂的是
  LED 阳极（`VOUT→COMP` 与 `VOUT→LED_A` 在结构上同形），必须**不绑定并披露**；只有唯一未命名面
  时才可绑定。单脚悬空网（光耦独占、页面上无第二个件）不算一个面，不得据此拒绝。
  两种拒绝都要在证据里点名每个候选网与其件，并写明「no candidate is taken by id order」。
- `describe()`、stray bound 集、ROLES/ROLES_BY_ROLE、bindings 必须同步；REQUIRED_ROLES 不加。
- `led-series` 在光耦的**输出侧**（`_side_kind(out_side, RIGHT_OF)`；默认页 `right-of`，镜像页自然变
  `left-of`，不写死方向）作为宿主，不得只改角色表而布局不变；不得用裸 `near` 代替——G1 第二轮实测：
  `near` 把支路塞进隔离器邻域后，副边岛合拢到变压器上（D3 体框与 T1 体框重叠）。独立
  `owned-branch` 义务表达它是 VOUT 的本地指示支路，反馈义务仍 `sense_tap→led_cathode` 止于 LED，
  不延伸到 COMP。
- 文档规范 JSON/其他网表不变；新角色是可选结构，不改变已有未命中角色的绑定。

### 先红回归

1. P5：R9→led-series、LED_A→led-anode，R9 不再 free/不再 stray；`near(R9,U5)` 存在，
   owned-branch 理由属于指示支路而非反馈/补偿。
2. 113/110 与 676 真实命中后的角色计数与顺序更新，必须写明为何从17/29变为新值，不能只改数字。
3. 无 LED 支路 fixture 的 bindings/constraints/obligations 逐值不变；多候选不得按 id 选中。
4. 绑定证据能说清 VOUT→R9→LED_A→U5.1，且 COMP 不被拉进该支路义务。
5. 保守边界两条各一例（G1 第二轮）：`comp` 为空 + 两个面（COMP 上有控制器脚、无补偿网络）→
   不绑定并披露「transistor face is not named」；同一页加上补偿网络后 → 正常绑定（对照）。

### 测试与变异

- 跑新测试、113、676、flyback 相关邻域与 owner/layer/doc claims。
- 主代理至少两项变异：①删掉 led-series 判据 → R9回free/P5用例红；②多个候选按id取第一个 →
  歧义负例红。cp备份→红→cp+SHA恢复→绿。
- 本批不是视觉验收：主代理修后还需重编译 P5，独立逐脚和独立视觉，不能仅凭角色变绿交付。

## ⑤ 纪律与红线

语义归属优先，不新造第二套角色推导/布局器，不改电气语义，不拆岛、不删改宽旧断言、不 skip/xfail。
单进程带 timeout，不全量、不真机、不直删。主代理亲审 diff、独立测试/变异后只提交本批文件。

## ⑥ 预算与交卷格式

一个实现子代理，40步或30分钟。交回≤2000字：判据、前红、命令→真实汇总、角色/约束/义务变化、
变异与SHA、未覆盖。日志 `.tmp_628a02_led/`；没有真实读数只能交停止。
