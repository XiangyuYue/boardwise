# 708B：PIN 文字 ATTR 保真与 pinTexts 投影（shared 集成小批）

> 状态：工作树实现与聚焦验收完成；资产文档与 doc-claims 同步待文件 owner，未提交、未发布。

## ① 前因后果

708A 已保留 PIN length/rotation。逆向包原始 LDO3 还证明 `Pin Name` / `Pin Number` ATTR 携带文字内容、x/y、rotation、fontSize、align、valueVisible；当前 `_fill_pin_attr` 只留下字符串，文字几何和可见性全部丢失。现有 `SymbolProfile.pinTexts` 只能表达每符号 `offsets(name/number)` 与每 PIN 的文字 kinds，不能表达 font/align/rotation。本批因此分两层：原始 ATTR 在 `SymbolDetail` 保真；只把现有合同能无歧义表达的 offsets/kinds 写入 profile。位号/值、字体像素、完整姿态、文字布局和写回不夹带。

## ② 当前树状态与基线

- HEAD 仍为 `dae4761b…`，主仓混合未提交；708A 的三个生产文件是本批前置改动，不得恢复或覆盖成 HEAD。
- 708A 主审：聚焦 **211 passed**；直接消费者 **341 passed / 4 条非本批红**；两项变异恢复完成。4 红归属和沙箱 pytest 权限问题见 `evidence/708a/MAIN-ACCEPTANCE.md`，本批不陪跑。
- 本批开工 hash：`schematic.py=A8EFC483…`、`symbolprofile.py=76321BC5…`、`elibz.py=1074039C…`。
- 备份 `.tmp_708b/backup/`，恢复只用 cp+SHA；禁止 git checkout/restore。

## ③ 文件域与禁触清单

实现子代理仅允许：

- `src/boardwise/parsers/schematic.py`
- `src/boardwise/core/symbolprofile.py`
- 新建 `tests/test_708b_pin_text_fidelity.py`

主代理拥有本任务书、`tasks/TASKMAP.md` 和 `evidence/708b/`。禁止修改 708A 测试、其他测试/fixtures、elibz.py、docs、PROGRESS、connector、dsh-plugin、rust、engines、CLI、真实工程和逆向包。不得新增第二套文字模型、profile JSON 键或布局算法。

## ④ 公开合同、交付物与验收

### 原始记录与 profile 投影

1. `_PinRun`、`_SymbolDef`、`SymbolDetail` 增加缺省空 `pin_texts`：`pin number → {"name"|"number" → ATTR 记录}`。保留 value、x/y、rotation、fontSize、align、valueVisible；y 与 offsets 同样经过 `_page_y`，非法原值保留供 note，不静默修正。first-wins 与 ATTR parent/ref 规则不变。
2. `from_parsed_symbol` 只把明确 `valueVisible=true` 且文字非空的行写入 `pin_text_kinds`；false、缺失或非 bool 不冒充可见。
3. 每种 kind 的 `pin_text_offsets=(|dx|,dy)` 由原始 ATTR 与 pin tip 计算：`dx=abs(attr.x-tip.x)`、`dy=attr.y-tip.y`。仅当该 kind **所有可见水平 PIN** 都有有限坐标且偏移一致时填入；缺坐标、垂直/未知方向或偏移不一致时该 kind 留空并写 note，绝不挑第一条。kinds 与 offsets 独立返回。
4. 原始 fontSize/rotation/align 仅保留在 `SymbolDetail.pin_texts`，当前 profile/布局器不宣称消费；`texts`（位号/值）仍为空。`pinTexts` JSON 仍只有 `offsets` 和 `pins`，不新增顶层/嵌套键、不升 version。
5. 重复库文档增加文字几何冲突检查：对共享 pin/kind 的 x/y/rotation/fontSize/align/valueVisible，双方都有合法值且不同才冲突；单边缺失不冲突，数值 1=1.0，first-wins 不合并。
6. `geometry_hash` 域不新增 pinTexts；未提供原始 ATTR 的 hand-built profile 仍 `pinTexts={offsets:{},pins:{}}` 且字节/预览行为不变。

### 鉴别性测试

- 原始 LDO3 数值：`name=(13.7,-5.91502)`、`number=(9.5,-0.91502)`；左右脚一致，y 已按页面坐标转换。
- 可见 true/false/缺失分别处理；空文字不可见；valueVisible 不影响原 pin_names/types。
- 垂直、未知方向、缺坐标、不同 PIN 偏移不一致均不产 offsets 且有 note；kinds 不因此被伪造。
- 重复文档：仅记录序/ref 不同不冲突；x/y、fontSize、align、valueVisible 分歧分别可检；单边缺失两种顺序均不冲突且 first-wins 不合并。
- `.epro2` 与 `.elibz2` 同一 mapper；JSON round-trip 无新键，pinTexts-only 和 directionSource-only 不改 hash。
- 至少两项变异：①dy 符号/offset 计算改错，LDO3 与投影测试先红；②移除文字冲突检查，重复文字几何分歧测试先红。cp+SHA 恢复。

### 聚焦范围

新 708B、708A、053a、143f、038q4、038、038q17、020、049、owner/layer；另跑直接文字消费者 `textmetrics`/`svgpreview`/readability 的相关既有测试及 038Q 库链，不跑全量或真机。已有 038q2 缺 manifest 和 620a pagecompiler hash 红只按原归属披露，不反复陪跑。

## ⑤ 纪律与红线

零 git 写、零删除/移动、零全量、零真机、零网络、零 daemon、零依赖安装；不碰他人未提交文件，不改断言凑绿、不 skip/xfail、不硬编码输出，不把 font/align/rotation 写成布局器已消费。pytest 必带独立 basetemp；当前环境直接运行原样测试，不用临时替换脚本。一个实现子代理，最多 40 步/30 分钟，单进程、无后台遗留。

## ⑥ 预算、兼容矩阵与交卷格式

交回≤1500字，列实际 diff、命令→汇总行、两项变异和 SHA 恢复、未覆盖项。主代理必须亲看 diff、独立测试与变异，并读真实 LDO3 原始记录探针。

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| V3 `.epro2` | 合成 zIndex pin ref、缺文字字段回退 | V3 真机或全容器覆盖 |
| V4 `.eprj3` / `.elibz2` | pin_id 与共享 mapper、原始 ATTR | 90/270/mirror 的放置文字验收 |
| 在线 / 离线 | 仅离线 parser/profile/preview 邻域 | 原生写回、原生文字验收或 P7 通过 |
| pinTexts JSON / hash | 现有 offsets/pins 两键，hash 域不变 | 新 schema、font/align/rotation 已进入 hash |
| 可见性 / offsets | 显式 true、全体一致的水平偏移 | false/缺失当可见、偏移不一致挑一条、垂直公式已证 |
| 重复库 / 多单元 | 共享 pin/kind 双方差异、first-wins | 单边缺失冲突、真实多板/CBB 覆盖 |
| netlist / NC / net/group/edge / crossView | 708A 与 parser 邻域不变 | 电气行为或跨视图新能力 |
| 文字像素 / ref/value / 布局 | 仅保留原始字段，未消费 | 字体测量、位号值排版、视觉通过 |
| CLI / DSH / Rust / report | 未改 | 新命令、工具或差分覆盖 |
