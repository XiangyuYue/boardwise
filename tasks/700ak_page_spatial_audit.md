# 700AK — 页级功能岛最终几何审计

状态：完成（离线聚焦验收）；只做空间审计，不改自动布局、不自动分岛、不做 moveblock。

## 1. 前因与完成条件

用户要求图页内岛间距离与功能分区必须做好。700AJ 已完成真实图幅硬闸。
现有 `readability.check_page` 已有 frame 重叠/最小间距、越页、标题栏与最终对象 keepout 硬闸，
但 `pageEvidence` 只给 `page_min_module_gap` 和 `page_area`，无法逐岛验收最终图元。

本批复用现有检查器与 `_page_drawn_objects`，补每岛功能/器件/frame/实际图元 bounds、
最近岛对与最近对象、精确图元距离、四侧页边余量和页幅利用率。
不改 PageLayoutPlan schema、不改打包/排名、不改语义分岛、不新增命令。

## 2. 基线与文件域

- HEAD `4fc3eeb2cb28a5b5474e197d5645c2ffa2106da6`，main 混合未提交树。
- 基线：**102 passed, 1 skipped in 91.60s**。
- `readability.py` 批前 SHA-256：
  `62B4B7CB2D77B57788C6410C534751E3FB3153F415B5AAD87C7B8210492EA87C`。
- 备份：`.tmp_700ak/backups/readability.py.before`。
- 生产文件域只有 `src/boardwise/engines/readability.py`；新测试
  `tests/test_700ak_page_spatial_audit.py`；证据 `evidence/700ak/`。

## 3. 输出合同（additive）

在现有 `pageEvidence.softMetrics / softReasons` 中新增：

| key | 含义 |
|---|---|
| `page_spatial_audit` | 逐岛 role/parts/frame/最终本地图元 bounds/对象数；数值为可测模块数 |
| `page_min_drawing_gap` | 最近岛对、最近两个对象及精确图元距离 |
| `page_min_frame_margin` | 整体 frame bounds 到 page_box 四边的最小余量 |
| `page_min_drawing_margin` | 全部最终图元到 page_box 四边的最小余量 |
| `page_frame_utilization` | 旧 `page_area` ÷ page_box 面积 |
| `page_drawing_utilization` | 全部最终图元整体 bounds 面积 ÷ page_box 面积，非油墨覆盖率 |

无法测量统一用 `UNMEASURED`，不能折成 0。旧 metrics、硬闸、排名键与权重不变。
pagecompiler `_measure` 已把 soft metrics 传给 compile `pages[].metrics`，无需改 CLI/DSH。

## 4. 几何归属与距离

- boxed 完整落在恰好一个 frame 才计入该岛；pin tip 恰好一个 frame；wire 整条在恰好一个
  frame 才计入。跨岛、压边、出框或歧义对象单列，不猜归属，但计入整页 drawing bounds/margins。
- boxed↔boxed、point↔box、wire↔box、point↔wire、wire↔wire 都用精确几何距离；
  不得用 polyline bounds gap 冒充线距。
- 最终对象全集复用 `_page_drawn_objects`：器件 body/pin tips、位号/值/脚名/标签、
  旗标 glyph/name、wire name 和全部 segments，不另造枚举。
- `check_page.ok` 仍只由 hard violations 决定；利用率不是美学分数，也不进入排名。

## 5. 验收

1. 多岛 scene 的逐岛功能与几何行、利用率、四侧余量；旧 metrics/硬闸对拍不变。
2. 最近岛对/对象与距离有独立几何反算。
3. 跨岛 wire 不进本地 bounds、单列披露，但计入整页余量。
4. 出框/歧义对象不静默丢失，原 hard finding 不变。
5. frame 过近、出页、keepout 原 kind 均继续拒绝。
6. 单岛/无 page_box 的 UNMEASURED；重复检查逐字节确定。
7. 至少两项变异先红并 cp+SHA-256 恢复：跨岛线错归本地、用 bounds gap 冒充对象距离等。

聚焦测试：新测试 + `test_056_pagecompiler.py`、`test_057_draw_page_cli.py`、
`test_515a_draw_holes.py`、`test_688_page_shared_part.py`，pytest 必带独立 basetemp、
`-n 6 --dist loadfile`，不跑全量。

## 6. 边界与纪律

本批只给机器空间证据，不宣称视觉通过、不自动把岛群挪得更开、不做多器件拖动。
零 git 写、零直删、零真机、零 DSH 扩展、零改 fixtures。若必须改 packer/schema 才能继续，
停止交接而不是扩批。

## 7. 交付读数

- 最终扩展回归：**267 passed, 1 skipped in 137.32s**；本批新测试 12 例。
- 主代理独立对拍 scene 1/2/3/7：旧 metrics 与 hard findings 全部一致。
- 两项独立变异均先红，恢复后 SHA-256 一致，对照 `2 passed`。
- `draw compile --json` 的 `pages[].metrics` 与 `candN.page.json` 的 `pageEvidence`
  已端到端验证携带同一份审计。
- 主审、性能纠偏和最终哈希见 `evidence/700ak/MAIN-REVIEW.md`。
- 未跑全量四线、未接真机、未做视觉验收；未改岛的位置或功能归属。
