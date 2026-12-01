# 628A-02-layout / 114：顺序关系的体缘净空

> 状态：**停止 / 未验收，已回滚**。hard/soft 体缘代价都会改写既有取舍，不能作为通用修复。

## ① 前因后果

G1 给 R9 加了 `near(R9,U5)` 后，114 的 D3 与 T1 变为 D3 原点(-60,175)、T1 原点(-70,245)。
D3 体左缘 -67.5 < T1 体右缘 -30，违反 114「沿轴让开」。y 区间实际不相交，故 `result.hard=[]`
不是漏检本体面积重叠，而是 `evaluate()` 只比较 origins：right-of 原点成立，体缘却不分离。
placement 的选择键会让任何正 hard 值否决答案，因此可让搜索改选真正让开的解，不能放宽 near_limit、
删除 114 或改 G1 角色。

## ② 当前树状态

- HEAD `55376d2`；G1 在工作树（flyback `2483D536…`），G2/G3 已提交。其他线未提交文件禁触。
- placement.py 开工 SHA `AE5E04DAE93C6D985F8DE647F40E43075940422C29BFFBC2E669A6132E32D1EC`，
  备份 `.tmp_628a02_clear/before/placement.py`。
- 114 当前 1 failed/15 passed，D3/T1 体框 x 相交、y 不相交；114 的断言不是面积重叠，是体缘顺序。
- R9 near 的对照：去掉它可让 D3/T1 分离，说明至少存在一个可用解，不必接受重叠解。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/engines/placement.py`（left-of/right-of 体缘净空评估及必要注释）；
2. 新建 `tests/test_628a02_order_clearance.py`。

主代理拥有任务书、`.tmp_628a02_clear/`、`evidence/628a02_clear/`。禁止改 G1 文法、114、
drawcompiler/pagecompiler/其他测试/docs/fixtures/connector、真机/git/全量/删除。
不得改 near_limit、放宽体缘断言、按 id 选解、手摆 D3/T1 或新建第二套 placement。

## ④ 交付物与验收

### 合同

- 对 left-of/right-of 除现有 origin 关系外，评估实际体缘：
  - right-of：subject 体左缘必须 > object 体右缘，缺少距离为 miss>0；
  - left-of：subject 体右缘必须 < object 体左缘。
- 体缘 miss>0 必须是 hard violation，让 `_selection_key` 否决此解并改找其他解；若无解则具名拒绝，
  不能返回原点方向正确的体缘冲突。零 miss 不改变选择/几何。
- 复用 `_boxes_of`、CostTerm/选择键，不新增第二套 evaluate。不得把 above/below 夹进本批。

### 先红与负控

1. 用当前 G1 的 114 真实输入先红：原实现 D3 体左缘<T1体右缘；修后必须 >，且 D3 原点仍 right-of。
2. 去掉 R9 near 的既有对照不得改变 origins/poses/结果（零 miss）。
3. 另一 left-of 用例不能被 right-of 的判据误放行；缺 body 的件不虚构 miss。
4. 114 全文件及 113/201b/G2/G3 邻域必须复跑，不能为迁就新 hard 而改测试。

### 测试与变异

- 主代理至少两项变异：①删掉体缘 hard 项 → 114红；②把 miss 恒写0 → 硬否决失效、114红。
  cp备份→红→cp+SHA恢复→绿。
- 修后 P5 重编译与独立逐脚/视觉仍要做；不得仅凭 114 变绿称视觉通过。

## ⑤ 纪律与红线

通用约束、不新造子系统、不改语义分岛、不删改宽旧断言、不 skip/xfail、不手摆、不调参。
单进程带 timeout，不全量、不真机、不直删。主代理亲审 diff 后只提交本批文件。

## ⑥ 预算与交卷格式

一个实现子代理，40步或30分钟。交回≤2000字：硬项机制、前红、命令→真实汇总、D3/T1体缘前后、
变异与SHA、未覆盖。日志 `.tmp_628a02_clear/`；没有真实读数只能交停止。
