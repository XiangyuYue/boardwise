# 696 / U-14②A：V4 ATTR 派生 `sch.geometry.netlabels`（离线批）

> 状态：离线实现与主代理验收完成；真机写、热更和空页复用上机属后续 U-14①/B 批。
> 本批经岳 2026-12-01 明确授权实施并在验收后提交；不 push、不发布。

## ① 前因后果

U-14 在 EDA 4.1.100 / `test V4` 的只读实测证明：宿主没有
`sch_PrimitiveNetLabel` 命名空间，网络标签实际是 `sch_PrimitiveAttribute` 的
`Key=='NET'`。当前 `schGeometry` 只读前者，因此 `meta.available.netlabels`
永久为 false，Python `_draw_geometry_readable` 的十段准入永远失败，`--new-page`
无法复用已证明为空的页面。原始证据：`evidence/u14/REPORT.md` §6.4。

岳已裁定优先修 connector 的宿主事实映射，不给 Python 十段闸开例外。本批只关闭离线
生产合同与 fake-host 回归；真实 NET 样本、受控写和空页复用闭环不得借 fake 结果宣称完成。

## ② 当前树状态

- HEAD：`09c4f07f42094540419327110c360d8037c9d714`（0.6.5 preview 准备）。
- `connector/src/actions.ts`、`connector/tests/actions006.test.mjs`、`docs/bridge.md`
  开工时均无未提交改动，已复制到 `.tmp_u14a/before/`。
- 开工 SHA-256：
  - `actions.ts`：`45E1FA403930E056D7B90112662E5298C103DBE90F3BF4FE33E9F1B6F76F266D`
  - `actions006.test.mjs`：`A9254021BF4979E351BF763321A4D114FCADEC1834B47FC0419B746DAFBC6376`
  - `bridge.md`：`EA138B9B3E4857E322669E6FA5CCD39DCFD6B56ED2F61364EF7E2CE6DBC9D43C`
- 工作树其他文档、`tests/test_doc_claims.py`、审查线/Rust 文件有别人的未提交改动，
  不属于本批，不得格式化、覆盖或提交。

## ③ 文件域与禁触清单

实现者只允许修改：

1. `connector/src/actions.ts`；
2. `connector/tests/actions006.test.mjs`；
3. `docs/bridge.md` 的 `sch.geometry` 合同行。

主代理拥有本任务书与 `.tmp_u14a/`、`evidence/696/` 证据目录。

禁止触碰：Python `_draw_geometry_readable` 与所有 Python 生产文件、`tests/`（含已有未提交的
`test_doc_claims.py`）、`connector/package.json` 与版本号、daemon/protocol 动作目录、
dsh-plugin、review/grammar/drawcompiler/pagecompiler、TASKMAP/PROGRESS/handoff/draw-line、
fixtures、真实工程和任何既有证据。不得新增第二套 geometry/action 生产入口；复用现有
`geometryOf`、`readMember`、`deepDump`/属性读取helper。不得做真机、热更、apply、删除、
git 写、全量 pytest或发版。

## ④ 交付物与验收

### 合同

1. 原生 `sch_PrimitiveNetLabel` 存在时，走原路径，返回值与原行为一致；不得额外读取
   `sch_PrimitiveAttribute.getAll`。
2. 只有原生命名空间**确实缺席**时，才允许用 `sch_PrimitiveAttribute.getAll()` 的
   `Key=='NET'` 项派生 `netlabels`。命名空间存在但 `getAll` 缺失/抛错时不得用 fallback
   掩盖原读错。
3. 属性表成功读取且每条属性的 `Key` 都可判时：
   - 有 NET：返回对应 `{primitiveId, state}` 行，保留原始 `getState_*` 事实；
   - 无 NET：返回 `netlabels: []`、`meta.available.netlabels: true`，这是真实空读数。
4. 属性命名空间/getAll 不存在、调用抛错、非数组合法回答、任一 Key 读不出、deep-dump/read
   有披露错误时，`available.netlabels` 必须为 false 并具名原因；不得返回可被当成完整空页的
   部分结果。只把非 NET 项排除，不修改其 state，不发明字段。
5. 其余九段、bbox、返回键和旧调用参数不变；不增加 Python 例外。

### 测试与负控

- 先写 fake-host 测试并在生产改动前看到新测试红，再实现。
- 至少覆盖：原生路径兼容且零 ATTR 读取；V4 无命名空间+一条 NET 正例；无 NET 真空例；
  只保留 NET 而排除其他 Key；原生 getAll 抛错不 fallback；ATTR getAll 抛错/非数组；
  一条属性 Key 缺失或抛错即不可用；部分 dump 错误不得洗成空。
- 两个消费者等价：connector `sch.geometry` 的派生正/负例，以及现有
  `tests/test_570_empty_page.py` 的 Python 十段准入/census 闸。Python 不改生产，派生回答
  形状必须满足既有合同；读失败仍 fail closed。
- 主代理至少做两项独立因果变异：①禁用 ATTR fallback，V4 正/空例必须红；②把 ATTR
  读取错误/缺失 Key 当非 NET，诚实性负例必须红。每次只改一处，`Copy-Item` 备份并
  SHA-256 还原，禁 `git checkout/restore`。
- 聚焦命令：
  - `cd connector && npm run typecheck && npm test`；
  - `.venv/Scripts/python.exe -m pytest tests/test_570_empty_page.py tests/test_035_patchpin.py -q --basetemp=.tmp_pt_696`；
  - `.venv/Scripts/python.exe -m pytest tests/test_doc_claims.py -q --basetemp=.tmp_pt_696_docs`
    （该测试文件有他线未提交改动，只跑不改，红项须区分归属）。
- 不默认跑全量 Python；本批无绘制候选，编译闸/逐脚/视觉三关记“不适用（无候选、无落图）”，
  不得以 fake-host 测试替代 697 真机验收。

### 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 未覆盖 |
|---|---|---|
| 原生 NetLabel 宿主 | fake 正例，零 ATTR 调用 | 原生返回形状与错误方向不变 |
| V4.1.100 ATTR NET | fake 正例、空例与失败矩阵 | 真机未覆盖，不宣称宿主验收 |
| 其他九段/bbox | 既有 connector 测试 | 键、顺序与可用性不变 |
| Python 空页准入/census | 既有 570/035 测试 | Python 生产零改动，读不出仍拒绝 |
| 在线/离线 | 仅离线 fake-host | 不写编辑器、不热更、不新建页 |
| `.epro2/.eprj2/.eprj3`、单/多板、普通器件/CBB | 不涉及 | 不声称任何容器、多板或 CBB 兼容完成 |

## ⑤ 纪律与红线

遵守总 SOP 与 shared 集成锁：只读既有生产链，不新造 builder/router/action；不降低“读不出
≠没有”的判据，不删改宽旧断言，不调参数凑绿，不用 skip/xfail 遮洞。禁止
`git add/commit/checkout/restore/push`（本批最终提交由主代理在独立验收后执行）、禁止
`rm/unlink` 和任何直删；不动他人未提交改动，不清理工作树，不跑全量，不主动起 daemon。
前台命令带超时，不并行 fan-out。发现同硬拒连续两轮无新证据即停并交回，不扩范围续命。

## ⑥ 预算与交卷格式

一个实现子代理，最多 40 个模型步骤或 30 分钟，先到先停。交回不超过 2000 字，详细日志落
`.tmp_u14a/` 或 `evidence/696/`。必须包含：

- 实际修改文件与关键设计；
- 新测试在生产改动前的红色原文，以及改后命令→汇总行；
- 兼容矩阵逐项实际证据和未覆盖项；
- 自报变异结果（不代替主代理复验）；
- 当前 hash、工作树风险、下一最小动作。

主代理亲看最终 diff，独立复跑测试与两项变异，确认只暂存本批文件后才可提交。停止/未验收
不得写成“完成”。
