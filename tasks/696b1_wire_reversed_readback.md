# 696B1：wire 回读接受整点列反向（离线批）

> 状态：离线实现与主代理验收完成；真机重验属 696B2。

## ① 前因后果

696B 在 EDA 4.1.100 / `test V4` 新 P6（`19104c12cfda71d8`）唯一一次写入
`[[100,100],[200,100]] / U14B_NET`，宿主创建 wire `676d9caa87820d31` 后返回
`Line=[200,100,100,100]`、`Net=U14B_NET`。真实 geometry 证明它与请求是同一条无向线段，
但 `maxCoordinateDelta` 只逐坐标正序比较，于是 `landed:false` / maxDelta=100。
证据：`evidence/696b/07-wire-reversed-geometry.json`。696B 已按停止条件提交 `f8d66e7`，
本批不得把该失败当既存红跳过。

## ② 当前树状态

- HEAD `f8d66e7`；696 修复 `fef6f84` 已入库。
- 本批三个生产/合同文件开工干净，备份于 `.tmp_696b1/before/`：
  - actions.ts `651EE8E44E94298E1511B4ED6289313BFA782078D17872F824D4847259208C93`
  - 572b-readback.test.mjs `3454B68AA66D5CA1923A450B3BD3479569B0026C43BD2737B3D19DB7BC950706`
  - bridge.md `54DECAACBB6D08B984A9757AB4AF116493562B3A2E09F757613004520D026050`
- 工作树其他线修改不属于本批，不得格式化、覆盖或提交。

## ③ 文件域与禁触清单

实现者只许改：
1. `connector/src/actions.ts` 的 `maxCoordinateDelta` 及其 `schPlaceWire` 说明/必要 basis；
2. `connector/tests/572b-readback.test.mjs`；
3. `docs/bridge.md` 的 `sch.place_wire` 合同行。

主代理拥有本任务书、`.tmp_696b1/`、`evidence/696b1/`。禁止：其他 connector helper/action、
Python、tests/、package/版本/protocol/daemon/dsh-plugin、TASKMAP/PROGRESS/handoff/draw-line、
fixtures、真实工程、既有证据、真机/热更/新页、git 写、全量 pytest、删除或发布。
不另建第二套几何比较生产入口；复用现有 `maxCoordinateDelta` 调用点。

## ④ 交付物与验收

### 合同

- 折线是无向图元：请求与回读在**正序**或**整点列完全反向**时，对应坐标最大误差≤0.01 才可
  `landed:true`。反向必须按 `[x,y]` 点整体反转，禁止把 flat 数组逐标量 reverse（会交换 x/y）。
- 误差取正序与完整反向两种比较的较小值；长度不一致仍为 null。实际 `readback.points`、请求
  `points`、net 和错误三态保持不变；basis/docs 应让读者知道接受的是无向整列反向。
- 任意部分重排、交换相邻点、旋转以外的其他序列变化、平移、长度变化仍拒绝。不得放宽容差，
  不得先排序点列，不得接受子集/超集，不得把 net 检查或 readError 改成假绿。

### 先红测试与负控

先在 572b 文件新增用例并在生产改动前亲见红：
1. 真机两点形状：请求 `[[100,100],[200,100]]`，回读 `[200,100,100,100]` → true、maxDelta=0；
2. 至少三点完整反向 → true，证明不是只特判两点；
3. 至少三点部分乱序/交换相邻点 → false，证明不是任意排列；
4. 反向但整体平移 → false 且 maxDelta 正确；
5. 既有正序、elsewhere、无 get、无 polyline、长度/其他负例不得改宽。

修后跑 `cd connector && npm run typecheck && npm test`；另跑
`.venv/Scripts/python.exe -m pytest tests/test_doc_claims.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_696b1`。
主代理至少两项因果变异：①只保留正序，真机反转用例红；②把“按点反向”错成“flat 标量反向”，
真机/多点反转用例红。每项 cp 备份→红→cp+SHA 恢复→绿，禁 git restore。

本批无新原理图候选、无真机，三关不适用；不得宣称 696B 受控写已闭环。

## ⑤ 纪律与红线

保留全部旧断言，不改宽、不 skip/xfail、不排序凑过、不扩公差。先红后实现；同一硬拒两轮无新证据即停。
单进程、命令带 timeout；不并行真机/全量，不派下一级代理，不动他人未提交文件，不直删。
最终提交由主代理在独立 diff、测试和变异后只点名本批四文件执行。

## ⑥ 预算与交卷格式

一个实现子代理，最多 40 步或 30 分钟。交回≤2000字：实际 diff、前红原文、命令→真实汇总行、
兼容/负控、变异与 SHA 恢复、未覆盖项。详细日志落 `.tmp_696b1/`。无真实读数只能交停止。
