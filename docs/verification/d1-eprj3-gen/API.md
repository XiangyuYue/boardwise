# eprj3gen API（D1 受控离线模块）

模块：`boardwise.engines.eprj3gen`，文件 `src/boardwise/engines/eprj3gen.py`，在 `contracts/module-owners.json` 登记为 `draw`。只依赖标准库与 owner 为 `shared`/`draw` 的既有模块：`core.geometry`、`core.pageframe`、`core.textmetrics`、`parsers.epru_stream`、`parsers.schematic`。不导入 review 模块、`cli.py` 或 `commands/draw.py`。

本模块是 `docs/draw.md`「Project-file generation route」第 4–6 条与 Gate 1 离线自审的正式受控落点：纯函数、确定性、无模块级可变状态；所有输入（`str`、记录字典、`EpruRecord`、参数字典）在返回前不被原地修改。带 `text` 返回的变换函数原样保留输入形态：传 `.esch2` 记录流文本返回新 `text`，传记录序列返回深拷贝的新 `records`。

## 坐标系与对齐约定

- 公开坐标一律是**记录坐标**：`COMPONENT.x/y`、`ATTR.x/y`、`LINE.startX/startY/endX/endY` 中写的数值。既有 parser 的 canvas 视图会把存储 y 取反一次；本模块在边界处复用 parser 后把结果还原为记录坐标。
- 布线路线中的 `.eprj3` 页在此坐标系里 y 向上：GND 旗 bars 位于 `fy-10 .. fy-19`，名称在 `fy-25`；Power 旗 bar 位于 `fy+10`，名称在 `fy+15`（与 `docs/draw.md` 规则 4 的字面坐标一致）。
- `conservative_text_box` 的对齐语义（0°）：`LEFT` 文字从锚点向右延伸，`RIGHT` 向左延伸，`CENTER` 以锚点居中；`BOTTOM` 从锚点向上延伸（锚点在文字底边），`TOP` 向下延伸，`MIDDLE` 垂直居中。高度取 `max(TEXT_ROW_HEIGHT, FLAG_NAME_ROW)=10`；宽度用 `core.textmetrics.render_width`；若记录带正数 `fontSize`，宽度再与 `advance(text, font_px=fontSize)` 取大、高度取 `max(10, fontSize)`。非 0 旋转把盒角绕锚点旋转后取包围盒，只会高估。无法解析的 `align` 抛 `ValueError`。

## 公开函数

### 1. `sync_flag_name_attr(page, *, flag_table=None, overrides=None) -> dict`

对页内旗标实例（复用 `parsers.schematic._net_markers` 的现有记录属性/DEVICE/SYMBOL 识别：Ground-* / Power-*）把其 `Name` ATTR 行写成显式非空绝对记录坐标与对齐：

| 旗类 | 默认 offset（相对旗锚 `(fx, fy)`） | 默认 align |
|---|---|---|
| `gnd`（Ground-*，rotation=0，GROUND 符号锚在引线顶） | `(0, -25)` → `(fx, fy-25)` | `CENTER_MIDDLE` |
| `power`（Power-*，rotation=0） | `(0, +15)` → `(fx, fy+15)` | `CENTER_BOTTOM` |

- 目标绝对坐标按最近 5 取整（`snap5`，恰好半格向 +∞）；默认表在网格上保持规则 4 字面坐标。
- `flag_table` 按类覆盖 `{"dx","dy","align"}`；`overrides` 以实例 record id 或网名覆盖单个旗（优先级：实例覆盖 > 类表 > 内置表）。
- 不改 `parentId`、不清写 `valueVisible`、不改旗 `COMPONENT.x/y`。同一 `Name` 行已等于目标时不动。
- 不硬猜的姿态原样保留并在 `skipped` 列具名 `reason` 与网名/类：`flag-rotation-unsupported`（rotation 非 0）、`flag-mirror-unsupported`、`unknown-flag-class`、`name-attr-missing`；同时写入 `notes`。
- 返回 `{"schema":"boardwise.eprj3FlagSync/1","ok":bool,"text"|"records":...,"changes":[{"objectId","attrId","attrLine","net","class","key":"Name","before":{"x","y","align"},"after":{...}}],"notes":[],"skipped":[{"objectId","net","class","reason"}],"issues":[],"summary":{"checked","updated","unchanged","skipped"}}`。
- 线方向约束（审计/布线须遵守，本函数不移动导线）：GND rotation=0 的导线必须从上方或沿 `y=fy` 水平到达，从下方沿 `x=fx` 上行会穿过 bars 与名称；Power rotation=0 必须从下方或水平到达。同步后的 `Name` 文字框用 `conservative_text_box` 度量并纳入 Gate 1 审计。

### 2. `audit_grid5(page) -> dict` 与 `snap_to_grid5(page) -> dict`

职责分离：前者只报不改几何；后者才把 `LINE` 端点、旗锚（旗 `COMPONENT.x/y` 与独立 `Global Net Name` 锚）、标签坐标（`NET` 标签与旗 `Name` ATTR 的 `x/y`）归到最近 5 的倍数。

- `audit_grid5`：返回 `{"schema":"boardwise.eprj3Grid5Audit/1","ok":bool,"issues":[...],"summary":{"step":5.0,"checked","offGrid"}}`。每条 issue：`code="off-grid-5"`、`severity="error"`、`message`、`objectId`、`where="<TYPE>[<line>].<field>"`、`role∈{line-endpoint,flag-anchor,flag-name,net-label}`、`field`、`value`、`nearest`、`recordLine`。只检查 `WIRE` 拥有的 `LINE`（`lineGroup` 属于 `WIRE` 头），不把符号自身图元当导线。`ok = offGrid == 0`。
- `snap_to_grid5`：返回 `{"schema":"boardwise.eprj3Grid5Audit/1","ok":bool,"text"|"records":...,"changes":[{"objectId","recordType","recordLine","role","field","before","after"}],"issues":[],"summary":{"step"...}}`。只改上述数值字段并逐项列原值→新值；`ATTR.parentId`、网名、key、对齐与其余字段/记录顺序逐字保留。第二遍 `changes==[]`。独立 `Global Net Name` 锚的 `x/y` 也按旗锚处理；已附着在实例属性上的 `x:null` 不处理。

### 3. `ensure_flag_library_blocks(prefix_docs, page, flag_blocks) -> dict`

- `prefix_docs`：已有前缀文档序列，每项为单 `DOCHEAD` 的记录流 `str`，或带 `"text"` / `"records"` 的 mapping。`flag_blocks`：调用方提供的真实可用库文档映射，键为 `uuid`（或 `"SYMBOL:<uuid>"` / `"DEVICE:<uuid>"`），值为同样两种文档形态。**模块不生成/猜测任何库 UUID 或文档内容。**
- 从 `page` 的旗标实例读取引用：每面旗需要其 `SYMBOL` uuid 与（若记录有 `Device` 属性）其 `DEVICE` uuid；按 `(docType, uuid)` 聚合网名与旗 record id。
- 同 `(docType, uuid)` 在前缀已存在且内容一致（规范化签名：`DOCHEAD` 只比 docType+uuid，其余记录比 type/id/规范 JSON body；忽略信封 `ticket`/`client` 与行序无关信息）→ 不重复添加，计入 `summary.alreadyPresent`。
- 同 `uuid` 在前缀或前缀内部内容/类型冲突 → `library-block-conflict`（error，列出 uuid、既有/请求类型、网名、旗引用）；不添加冲突块。
- 调用方未提供某引用块，或所提供文档的 `DOCHEAD` 与请求 `docType/uuid` 不符或不可读 → `missing-library-block`（error，具名列出网名 `nets`、符号/器件引用 `uuid` 与旗 `references`、`reason`）。
- 返回 `{"schema":"boardwise.eprj3FlagLibrary/1","ok":bool,"documents":[...新列表...],"added":[{"docType","uuid","nets","references","index"}],"conflicts":[issue...],"missing":[issue...],"issues":[...],"notes":[...],"summary":{"flags","requestedBlocks","added","alreadyPresent","conflicts","missing"}}`。输入列表、字典与文档对象不被原地修改。
- 官方 `lceda-pro format validate` 对跨工程 `META` 引用可能给 info 级 `REF_UNVERIFIABLE`；本函数只做离线前缀块补齐与冲突/缺失检查，**不冒充跑过官方 validate**，也不把 info 级提示当成本函数错误。

### 4. `conservative_text_box(text, x, y, align="LEFT_BOTTOM", *, rotation=0.0, font_px=None)` 与 `plan_label_placement(requests, *, wires=None, bodies=None, refdes_boxes=None, existing_boxes=None, page=None, grid=5.0) -> dict`

- `conservative_text_box` 返回记录坐标 `(x0,y0,x1,y1)`；复用 `core.textmetrics`（见上）。
- `requests`：`{"id","text","kind":"stub"|"bus","tip":(x,y),"side":"left"|"right","carrier":wireId,"align","offset":(dx,dy),"candidates":[{"dx","dy","align"?}]}`；`tip` 也可写 `top`/`anchor`。
  - 短桩 `kind="stub"`（默认）：默认目标为自身外端点上移 5：`tip+(0,5)`。`side="left"`（桩在器件左侧，文字向外）默认 align `RIGHT_BOTTOM`；`side="right"` 对称 `LEFT_BOTTOM`。绝不放行间空档。
  - 母线 `kind="bus"`：默认 `tip+(0,0)`、align `LEFT_BOTTOM`，贴母线顶端端点。
  - 显式 `align` 覆盖默认；`offset` 覆盖默认基偏移；`candidates` 覆盖整个阶梯（条目为相对 tip 的绝对 dx/dy，可带逐候选 align）。所有候选锚点按 `grid`（默认 5）取整。
  - 默认阶梯有限确定（stub 8 个：基偏移 +(0,0),(0,5),(0,10),(out*5,0),(out*5,5),(out*5,10),(-out*5,0),(-out*5,5)，out 为向外方向；bus 8 个：基偏移 +(0,0),(0,5),(0,10),(0,-5),(-5,0),(-5,5),(5,0),(5,5)）。去重并保持顺序。
- 合法性过滤（保守盒）：候选盒不得与已放标签/`existing_boxes` 正面积重叠（`text-box-overlap:<id>`）；不得压 `bodies` 本体盒（`overlaps-symbol-body:<id>`）；不得压 `refdes_boxes` 位号/值文字盒（`overlaps-refdes-box:<id>`）；不得与任何**非本标签 carrier** 的 `wires` 线段相交（闭合线段-矩形相交，含边界；`crosses-wire:<wireId>`）。`carrier` 匹配的导线允许穿过/接触该标签自己的文字盒。按输入顺序放置，已放标签盒成为后者障碍，故两两不重叠。
- `wires` 项：`{"id","segments":[((x,y),(x,y)),...]}` 或 `{"id","points":[(x,y),...]}`；`bodies`/`refdes_boxes`/`existing_boxes` 项：`{"id","box":(x0,y0,x1,y1)}`（原始四元组也可）。给了 `page` 且对应参数缺省（`None`）时自动从页记录解析：`wires` 来自 `WIRE`/`LINE`；`bodies` 来自页内 `SYMBOL` 图元（RECT/POLY/CIRCLE）按实例位姿测得的盒；`refdes_boxes` 来自业务器件可见 `Designator`/`Value` ATTR 行。显式传参（含空列表）优先。
- 每个请求只生成自己的一条 placement，绝不合并丢标签：`{"id","text","kind","carrier","status":"placed"|"label-unplaceable","x","y","align","box","candidateIndex","rejected":[{"candidateIndex","x","y","align","reasons":[...]}]}`；全候选受阻时 `status="label-unplaceable"`、`x/y/align/box=null`，并报 error `label-unplaceable`（`reasons` 逐候选列出被谁挡住）；`placements` 仍保留该行。空文本/坏 tip/坏 align 同样具名 `reason`。
- 返回 `{"schema":"boardwise.eprj3LabelPlan/1","ok":bool,"placements":[...],"issues":[...],"summary":{"requested","placed","unplaceable","grid","wires","bodies","refdesBoxes"}}`。本函数只规划 `NET` 标签的 `x/y/align`，**绝不改 `parentId`**；`NET` 电气归属只由 `parentId` 绑定导线决定，本模块从不修改任何标签的 `parentId`。

### 5. `audit_esch2_page(page, *, expected_nets=None, expected_nc=None, sheet_attrs=None, flag_table=None) -> dict`

`page` 为单页 `.esch2` 记录流 `str` 或记录字典序列（`{"type","id","body"}`，如 `envelope` 包装也接受）；`sheet_attrs` 可显式给已测图幅属性。返回版本化字典：

```json
{"schema":"boardwise.eprj3Gate1Audit/1","ok":bool,"issues":[{"code","severity","message","objectId","where",...}],
 "summary":{"pageUuid","sheet":{"width","height","status","titleBlockBox","titleBlockChecked"},"components","pins","nets":{name:[pin...]},"explicitNc":[pin...],"explicitNcCount","expectedNc":[...]|null,"expectedNcCount":int|null,"unmentionedPins":[pin...],"unmentionedCount","expectedNetlistChecked":bool,"expectedNcChecked":bool,"flagName":{"checked","skipped":[...]},"errorCount","warningCount","infoCount","issueCounts":{code:count},"notes":[...]}}
```

**ok 语义**：仅当无 `severity=="error"` 的 issue 时为 `true`；warning/info 不失败。未给 `expected_nets` 时仍执行全部内部一致性与几何检查并令 `summary.expectedNetlistChecked=false`：此时 `ok=true` 只表示“未发现离线内部错误”，**不表示已对上源网表**。`expected_nc` 独立检查并记 `expectedNcChecked`。

#### 5.1 图幅与标题栏禁地

- 真实 `Width`/`Height` 优先取 `sheet_attrs`，否则取 `parsers.schematic._sheet_declarations` 的 `declared` 属性；缺失、冲突、非数值或 ≤0 报 error `page-size-unreadable`，`summary.sheet.width/height/titleBlockBox=null`，**绝不默认 A4**。
- 标题栏矩形复用 `core.pageframe.title_block_from_sheet_attrs`（`Title Block="0"` 视为无禁地）。`Title Block Position` 为空时沿用工具对已测默认角 3 的假定；若声明了工具不认识的角、不可读/非正的 `Blade Width`/`Border` 或未知 `Title Block` 模板，报 error `title-block-unsupported` 并令 `titleBlockChecked=false`、`titleBlockBox=null`，不猜框。标题栏超出页框报 `title-block-outside-sheet`。
- 几何：业务器件/旗标/其余非页框实例的符号本体盒（页内 `SYMBOL` RECT/POLY/CIRCLE 经位姿变换；无本体则用锚点）与每条 `WIRE` 线段、每个文字框：不得越出 `(0,0,W,H)`（`outside-sheet` / `text-outside-sheet`），不得正面积进入标题栏禁地（`title-block-intrusion` / `text-in-title-block`）。

#### 5.2 逐脚连通与网表核对规则

离线并查集（单进程、确定性）建图，规则：

1. 仅 `WIRE` 头拥有的 `LINE` 组是导线；每条线段两端在同一簇，所有位于同一记录坐标（6 位小数取整）的导线端点/脚坐标/旗锚接触点合并。脚坐标贴合（含零长贴合/S-13 读法）即连接；只共享内部交叉点不算连接（与既有 parser 端点语义一致）。
2. 业务脚：带 `Designator` 且不以 `?` 结尾的实例，其 `SYMBOL` 引脚（`pin_key="pin_id"`，eprj3 以 PIN 行自身 id 为键）按实例位姿变换到页坐标；`NO_CONNECT` 的 `parentId == "<container>-<pinId>"`（container 取实例 container id 或 record id）把该脚标为**显式 NC**并排除出连通图。无符号文档的业务器件报 `symbol-missing`。
3. 旗/端口标记锚在其符号引脚端点上；独立 loose `Global Net Name` 在自身 `(x,y)` 锚定；同名电源/端口名施加到所接触的簇。旗缺符号报 `flag-symbol-missing`/`port-symbol-missing`。
4. `NET` 标签通过 `parentId` 绑定其 `WIRE` 组，把网名施加到该组导线所在簇；指向非导线组或无 `LINE` 的标签报 warning `label-unbound`。同一导体簇带多个不同显式网名报 `net-name-conflict`。
5. 同名标签/旗名/独立旗载体合并为一个业务网（多个不同簇共享显式名 `N` 时合并其成员为网 `N`）。无显式名的簇按规范顺序自动命名 `NET1`、`NET2`…（跳过已被显式名占用的名字）。
6. 若一个簇同时携带多个不同显式网名，其每个脚属于每个名字的业务网，逐脚报 `pin-on-multiple-nets`（列出全部网名）。重复位号报 `duplicate-designator`。
7. 给 `expected_nets` 时：键为期望网名，值为脚引用集合 `"<Designator>.<pinNumber>"`（也接受 `(designator, number)` 二元组）。每个期望网名与同名实际网的业务脚集合必须精确相等，差集报 `net-member-mismatch` 并给出 `missing`/`extra` 具体脚；不在期望中的实际多脚网也报 `net-member-mismatch`（`extra` 为该网全部脚）；期望表自身把一脚列进两网或同时列进 `expected_nc` 报 `expected-netlist-conflict`。
8. 给 `expected_nc` 时：每个期望 NC 脚不得出现在任何 ≥2 脚的实际网中，否则报 `nc-pin-connected`（列出网名）；期望 NC 脚在页上不存在报 warning `nc-pin-unknown`；页上存在但无 `NO_CONNECT` 行报 warning `nc-marker-missing`。
9. **显式 NC 与未提及脚分开**：`summary.explicitNc` = 页上带 `NO_CONNECT` 的业务脚；`summary.unmentionedPins` = 期望表已给时，页上业务脚中既不在任何 `expected_nets` 也不在 `expected_nc` 的脚（`expected_nets` 未给时为空，不参与比较）。未提及脚不会被计入 `explicitNc`。自动命名单脚孤立簇（未提及脚）不产生 `net-member-mismatch`；只有出现在期望网或形成多脚网时才参与差异。

#### 5.3 静态规则与具名 code（均 severity=error 除注明外）

- `off-grid-5`：`LINE` 端点、旗锚、`NET` 标签 `x/y`、旗 `Name` ATTR `x/y` 非 5 倍数（与 `audit_grid5` 同一实现）。
- `flag-name-attr-null`：GND/Power 旗（rotation=0、未镜像、已知类）的 `Name` ATTR `x` 或 `y` 为 `null`。
- `flag-name-attr-stale`：上述旗的 `Name` 坐标不等于预期 `(fx+dx, fy+dy)`（含 `dx/align` 表，`flag_table` 可覆盖）、`align` 不符或 rotation 非 0。
- `flag-name-attr-missing`：旗缺 `Name` ATTR 行。
- `text-box-overlap`：任两文字框正面积重叠（文字框来源：非空 `NET` 标签、旗 `Name` ATTR；使用 `conservative_text_box` 与各自 `align`/`rotation`/`fontSize`）。
- `text-over-wire`：文字框与**非自身 carrier** 的导线线段闭相交（NET 标签 carrier 为其 `parentId` 导线组；旗名的 carrier 为空，检查所有导线）。
- `text-over-symbol`：文字框与任一非页框实例本体盒正面积重叠。
- `text-over-refdes`：文字框与业务器件可见 `Designator`/`Value` 文字盒正面积重叠。
- `text-box-unreadable`：文字框的 `align` 或数值非法无法保守度量。
- `outside-sheet`、`title-block-intrusion`、`text-outside-sheet`、`text-in-title-block` 见 5.1。
- 警告（不使 `ok` 失败）：`label-unbound`、`nc-pin-unknown`、`nc-marker-missing`。
- `summary.flagName.skipped` 列非零旋转、镜像、未知类的旗（不检查其 `Name` 姿态）；这些旗仍参与网格/连通/几何检查。

## 与 `draw compile` 的分工与后续 CLI 接线建议（本批未改 CLI）

- `draw compile` / `draw plan` / `draw apply`：负责语义分岛、布局、布线、候选生成与落画布；`draw preflight` 负责真机图幅/标题栏/身份读回；它们是布局与真机链。
- `eprj3gen`：只负责已生成/已修改的 `.eprj3 + .esch2` 页级离线后处理（旗 `Name` 同步、5 网格、旗库前缀块补齐、标签贴线端避障定位）与 Gate 1 离线自审（图幅/禁地/网格/文字碰撞/逐脚连通/期望网表）。不自动语义分岛、不布局、不改 `parentId`/网名归属、不读写工程容器；不替代官方 `lceda-pro format validate`、不替代 Gate 2 宿主 Protel2 逐脚回读、不替代 Gate 3 原生 PNG 视觉与宿主 DRC。
- 后续串行薄批（须走 `tasks/shared-platform.md` 集成锁）：在 `src/boardwise/commands/draw.py` 注册 `boardwise draw eprj3` 子命令组（或 `boardwise eprj3` 组），至少暴露：
  - `... audit-page <page.esch2> [--expected-nets <json>] [--expected-nc <json>] [--sheet-attrs <json>] --json` → `audit_esch2_page`；退出码 0 仅当 `ok=true`，非 0 输出 issue 列表；
  - `... sync-flags <page.esch2> [--in-place | --out <path>] --json` → `sync_flag_name_attr`（写回须显式路径/授权，不默认覆盖）；
  - `... grid-audit <page.esch2> --json` / `... snap-grid <page.esch2> --out <path> --json`；
  - `... ensure-lib <page.esch2> --prefix <dir/清单> --blocks <manifest.json> --out <path> --json`；
  - `... place-labels <requests.json> [--page <page.esch2>] --json`。
  接入层只做 argparse/文件 IO/退出码与 JSON 序列化；逻辑保持在 `eprj3gen`。`cli.py` 与 `commands/draw.py` 属共享热文件，由 Integrator 在并行批收敛后串行接线，Worker 不触碰。

