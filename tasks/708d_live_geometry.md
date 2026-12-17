# 708D：官方十段几何与 bridge 同页只读真机验证

> 状态：指定 test v4 / P16 只读真机对拍通过，fingerprint/digest 一致；未提交、未发布。

## ① 前因后果

708C 已完成官方 sections → flat census 的离线严格投影，但 JS 未在宿主执行。用户“继续吧”明确授权下一项只读真机验证。本批不实现新代码，目标是确认官方 `_BODY_GEOMETRY` 在真实宿主上能否读取十段并与 bridge 同页几何产生相同的 `primitive_fingerprint` 和 digest，特别是 V4 attribute-netlabel 回退。任何不一致只留证，不在验证批顺手修代码。

## ② 当前树状态与身份基线

- HEAD `dae4761b…`，混合未提交；708C `lcedaapply.py` SHA-256 `3A92D6D1F2AD0668E08F475B30B0A15BBEB3EC220319E672D797BF30A134E1B7`。
- 708C 主审：核心 89 passed；扩展 438 passed/1 skipped，owner 1 红归另一线 `reviewsafety.py`。本批不陪跑、不改生产。
- `bridge status`：本批启动的 daemon 上只有一个连接窗口，friendlyName **test v4**，项目 UUID `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`，connector 0.6.4。
- `doc.list`：焦点项目就是上述 test v4；活动页 **P16**，UUID `77e062b7f4aa9113`，`type=page`、`active=true`、parent `Schematic2`，9 原理图页+3 PCB。另一官方 session 列表含关闭的禁地窗口，本批不读不写。
- 官方 `lceda status`：`runtimeVerified=true`；明确选择 alive session `e93dfea4-0819-4362-9086-f74a82a3345b`，标题 `test V4 | 嘉立创EDA(专业版) - V4.1.123`。
- 官方 `lceda preflight`：宿主/CLI 4.1.123，expected project/page/type 全匹配，`coverage.complete=true`。
- 官方 exe `D:\lceda-pro\lceda-pro.exe`；Python 使用正常标签的 `C:\Python314\python.exe`，避免树内 Low 标签误导。

## ③ 文件域与禁触清单

只允许新建/修改：`tasks/708d_live_geometry.md`、`tasks/TASKMAP.md`、`evidence/708d/**`、`.tmp_708d/**`。不得修改 `src/`、connector、其他 tests/fixtures、docs、PROGRESS、其他线文件。禁止一切设计写入、页面创建/切换/打开/关闭/保存、apply、edit、invoke 任意 JS、真实工程、禁地窗口、git 写、删除/移动、依赖安装和网络检索。

## ④ 交付物与验收

1. 官方 `LcedaApplier.call(ACTION_GEOMETRY,{})` 只读获取同页 sections；不得调用 `execute_plan`。
2. Bridge `sch.geometry` 只读获取同页 flat geometry；保存两路原始 payload、命令、hash 和页身份。
3. 独立复算：十段 available/reason/readErrors、逐项 ID、官方投影、两路 `primitive_fingerprint`、`canvas_census` 与 digest。V4 netlabel 必须能解释来自 native 或 attribute 回退，不能默认空。
4. 完成条件：官方投影通过且两路 fingerprint/digest 一致；若宿主本身字段语义不同导致 digest 不同，必须列出具体差异，不得改数据凑等。
5. negative control：任取一处官方与 bridge 已确认的字段，人工改变官方读取条件不可行时不得伪造；以现有错误/缺段为自然负例，证明不会当成空页。若全部通过，额外对投影结果篡改一个 ID，投影必须拒绝。
6. 只做本页几何，不做 DRC、render、netlist、写回或视觉验收；不宣称 baseline/真机写图通过。

## ⑤ 纪律与红线

严格执行 R1–R3：工程名/UUID/页特征不符即停，目标缺失即问，不用相似电路替代。只读官方和 bridge 固定动作，不自动 open/stop/close/abort/mode switch/切页。运行本批 daemon 由主代理显式停止，既有编辑器与其他进程不动。失败保留真实读数，不重试同一错误超过一次，不放宽校验。

## ⑥ 预算与交卷格式

主代理窄步执行，无实现子代理、无并行真机。交卷列：实际身份、两路命令和原始证据路径、十段计数、指纹/digest 是否一致、差异字段、自然/人工负例、未覆盖项、daemon 清理状态。未对拍一致只能交“未通过/停止”，不能交“完成”。

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 官方 4.1.123 / test v4 P16 | 指定 alive session、指定 page、只读十段 | 其它版本/工程/页或自动 session 选择 |
| bridge connector 0.6.4 | 同页 flat geometry 与 digest 对照 | bridge 与官方字段必然同名同义，未对拍不豁免 |
| V4 netlabel | native/attribute 来源与逐行状态 | native 缺失=空或回退已对所有页成立 |
| 在线 / 离线 | 在线只读真机；708C 离线合同不变 | 真机写回、baseline、发布或视觉通过 |
| 多窗口 / 多板 / CBB | 未覆盖 | 不自动选 session、不触碰禁地、不外推 |
| 全量 / 视觉 / DRC / netlist | 未做 | 不用本批几何对拍替代其它验收 |
