# 717K-K2 勘误：对象相同、hash 不同

K2 实现报告曾把 T0/T1 的 `geometrySha256` 不同直接写成“与最终几何相同不符”。主代理独立逐字段比较后更正：**两臂的几何对象相同，不能据此断言布局不同。**

`k2-geometry-compare.log` 对两个候选逐字段比较：

- `parts`、`segments`、`labels`、`power_symbols`、`texts`、`junctions` 全部 `True`，数量也一致；
- 每个候选只有 3 个 JSON 差异：`geometrySha256`、`provenanceSha256`、`source.presentationSha256`；
- T0/T1 的 PresentationSpec 本来就只差 `stubLaneReserve`，所以来源摘要及其派生 hash 不同是预期现象，不是布局差异，也不是预约有效的证据。

因此正确口径是：**T0/T1 的几何对象相同，完整 hash 随输入来源/provenance 不同。** K2 的有效性只来自开关读取、pre-group/local_first 轨迹、预约格与交付 stub 对账以及生产变异，不来自几何或 hash 是否变化。

原实现文件保留，当前 `K2-REPORT.md` 第 3 项已由主审更正；本勘误与 `k2-geometry-compare.log` 为独立复核证据。
