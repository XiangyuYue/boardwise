# BB47 契约实测报告（旗 Name 水平移动 / 竖线标签 / 引脚 u_out）与公共输入包冻结

任务：`contract-probe-1228`（分支 `task/contract-probe-1228`，worktree `E:/boardwise/.tmp_wt/contract_probe_1228`，基线 `84a52f85d9e14bd0e6bc8cb5ae30c130a91c17ba`）。
实测日期：2026-12-28。宿主立创 EDA Pro 窗口实例 `inst-002445500-5abhv72e`，connector `0.6.4`，bridge daemon `127.0.0.1:61190`（daemon version `0.6.9-rc.4`）。全程未重启立创 GUI、未重启 daemon、未重装 connector、未拉起 `lceda-pro.exe` 探针、未 `taskkill`、未 CUA 操作立创窗口、未调用 `sys.set_document_source`/`sys.self_update`/`sys.probe`/外部 `lceda` CLI。

## 0. 纪律、锁与环境基线

- 所有 bridge 调用与宿主导出全部包在 `swarm_task.py lock-run --name bridge-real --repo E:/boardwise/.tmp_wt/contract_probe_1228` 全局互斥锁内串行执行；锁内用生产 `BridgeClient`（`boardwise.bridge.client`，`role='cli'`、`target_project='test v4'`、每次调用带 `confirm=True` 与显式 `pageUuid` 守卫）在**单进程、单事件循环**内复用一条 WebSocket，无 `multiprocessing`、无线程池。
- 子进程/宿主调用环境：`BOARDWISE_HOME=E:/boardwise/.tmp_bridge_home`，`TEMP=TMP=E:/boardwise/.tmp_draw_diag/accept_tmp`，`PYTHONDONTWRITEBYTECODE=1`，并去除 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`。
- R1/R3 身份核对：`doc.list` 焦点工程名 `/test v4`（规范化 `test v4`），`projectUuid = 1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`（匹配），焦点窗口 `sys.identity` 一致，`boardwise bridge status` 显示 1 窗口在线 connector `0.6.4`。非 `test v4` 工程一律未触碰。
- 写动作白名单与禁写执行：每次 `sch.place_power`/`sch.place_wire`/`sch.place_component`/`sch.move_attribute`/`doc.delete_page` 前均经 `ensure_focus(temp_page)` 核实当前活动页 uuid 等于目标临时页（连接器 `guardPage` 亦二次核对 `pageUuid`），绝不往 `P14`（`7f2b02953860f950`）或任何基线页写入。对 `P14` 全程只调用过 `doc.open` 切回焦点（零写入）。
- 保护页基线：`baseline_doc_list.json` 的 uuid 集合并入保护集；新建临时页 uuid 落笔前断言不在保护集且不等于 `P14`。
- 基线磁盘哈希：`baseline_disk_hashes.txt` 共解析出 **40 条且全部为 `.esch2`**（格式为 `绝对路径<空格>64位大写SHA-256`，行尾无多余字段），开工前逐字节重算 **40/40 SHA-256 匹配**；`Schematic11` 开工前恰为 **13 个 `.esch2`**：`p1, p14, p16, p17, p18, p19, p2, p20, p21, p3, p4, p5, p6`（`.esch2` 后缀）。
- 初始打开页签（由 `doc.focus` 对不存在 uuid 的安全 `NOT_FOUND` 分支读取 `BridgeError.detail.openTabs`，该分支在任何 `activateDocument` 之前返回、零副作用）：`['tab_page1', '7f2b02953860f950@1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b']`（其中 `tab_page1` 是宿主非文档起始页标签，始终未动）。
- 进程基线与沙箱说明：本机 Python 子进程命名空间被沙箱过滤（Toolhelp/`EnumProcesses` 只枚举到 48 个受限进程且 PowerShell 子进程 cmdlet 异常），因此进程 PID 快照统一用**外层 PowerShell 的精确命令** `Get-Process lceda-pro -ErrorAction SilentlyContinue | Select-Object Id,StartTime,Path` 在每次 `lock-run` 前后紧夹记录。开工前原 5 个 `lceda-pro` 进程为：
  - PID `92164`（`2026-12-28T08:07:48.1645504+08:00`），PID `25888`（`08:07:48.8648989`），PID `77020`（`08:07:49.0158775`），PID `72684`（`08:07:49.1056797`），PID `12720`（`08:07:51.5450866`），`Path` 均为 `D:\lceda-pro\lceda-pro.exe`。
- 中间过程透明披露（审计完整性）：
  1. 首轮脚本因小写 `hexdigest()` 与大写基线值比较写错判 `40` 不符，**在写入任何页面前立即停手**（0 页写入），修正大小写比较后复测 40/40 通过。
  2. 首轮写页临时页 `4693f3df91a7647b`（宿主名 `P22`）在放置完测试件后、移动与保存前因脚本误写 `from boardwise.engines import textmetrics`（正确为 `boardwise.core.textmetrics`）中止。该临时页随后在 `bridge-real` 锁内经 `doc.delete_page` + `sch.doc.save` 完整删除，实测宿主自动回收其磁盘 `p22.esch2` 并自动关闭对应页签，`Schematic11` 恢复 13 个 `.esch2`、活动页恢复 `P14`。此轮未改动任何基线页（40/40 SHA 保持）。
  3. 正式契约测试在全新临时页 `005bd86998c3796c`（宿主名 `P22`，不在基线 uuid 集）上完成，Q1 测试件避开标题栏放在上方干净区（`y=620/730`），测试结束后已整页删除并复核全部清理项。

## 1. Q1 电源旗 `Name` 契约实测结论

**结论：`sch.move_attribute` 传 `rotation=0, alignMode=3, x, y` 在 connector `0.6.4` 下对三面旋转电源旗（`place_power` `rotation=90/180/270`）的 `Name` 全部一次生效（`applied=True`），真正变水平、落在指定绝对坐标、不压红横杠；保存到磁盘后 `.esch2` 内记录逐项保持，切走再切回（及放置 Q3 器件后）回读全部零回弹。**

### 1.1 放置与属性结构（先实测后写）

- 电源旗放置动作：`sch.place_power`，参数 `{kind: 'Power'|'Ground', net, x, y, rotation, mirror: false, pageUuid}`。`place_power(kind='Power', net=...)` 落的就是 **`Power-5V` 字形**（`Description='Power-5V'`、`Symbol` uuid `a7e66288f8b095b4`），`Name` 的 `value` 直接等于传入网名（`VBUS_OUT`/`3V3`/`5V`）、`valueVisible=True`，另有隐藏子属性 `Global Net Name`（同网名、`valueVisible=False`）。GND 旗 `place_power(kind='Ground', net='GND')` 落 `Ground-GND` 字形，默认 `Name` 与 `Global Net Name` 均 `valueVisible=False`。
- `sch.list_attributes` 参数：`{pageUuid, parentPrimitiveId}`（`parentPrimitiveId` 传旗 `primitiveId`；返回行字段为 `primitiveId, parentPrimitiveId, key, value, x, y, rotation, alignMode, fillColor, keyVisible, valueVisible`）。
- `sch.move_attribute` 参数键名清单（闭集，来自 `cli.py:18731-18738` 与 `connector/src/actions.ts:9369-9711` 实测核对）：
  `pageUuid`, `primitiveId`（该 `Name` ATTR 自身的 `primitiveId`）, `parentPrimitiveId`（所属旗/线 `primitiveId`）, `expectedKey`（`'Name'`）, `expectedValue`（**逐字取当前回读 `row.value`**，如 `'VBUS_OUT'`）, 以及请求字段 `x`, `y`, `rotation`, `alignMode`（`x/y/rotation` 有限数，`alignMode` 为 `1..9` 的 `ESCH_PrimitiveTextAlignMode`；`valueVisible` 为可选严格布尔，本轮未用）。
  **严禁传** `key/value/keyVisible`、字体/颜色等其它键（连接器按名拒写、零写入）；`expectedKey/expectedValue/parentPrimitiveId` 任一不匹配也零写入。
- 坐标系与锚点实测：`sch.list_attributes` / `sch.geometry` / `sch.place_*` 共用的 API 坐标系为 **y-up**（`y` 增大在画布上**向上**，`y` 减小向下接近图纸底边标题栏）。`alignMode=3` 在类型包 `@jlceda/pro-api-types/index.d.ts` 中确认为 `ESCH_PrimitiveTextAlignMode.LEFT_BOTTOM`（左下锚点）。本轮 4 个被移动标签的实测渲染 bbox（`sch.geometry` `bboxes`）与 `nameRow` 对照：

| 目标 | 初始 `Name`（x,y,rot,align,visible） | `move_attribute` 请求 `x,y,rot,align` | `applied` / 立即 `after` | 实测文字 bbox（移动后） | 锚点核对 |
| --- | --- | --- | --- | --- | --- |
| P90 `VBUS_OUT`（place rot 90） | `(160,620,90,4,true)` | `(175,615,0,3)` | `True` / `(175,615,0,3)` | `minX=175, minY=615, maxX=212.73, maxY=623` | `minX-x=0, minY-y=0` |
| P180 `3V3`（place rot 180） | 横排近杠下 | `(345,585,0,3)` | `True` / `(345,585,0,3)` | `minX=345, minY=585, maxX=357.46, maxY=593` | `minX-x=0, minY-y=0` |
| P270 `5V`（place rot 270） | `(540,620,90,6,true)` | `(515,615,0,3)` | `True` / `(515,615,0,3)` | `minX=515, minY=615, maxX=523.56, maxY=623` | `minX-x=0, minY-y=0` |

- 精确锚点结论：因为 API 坐标 y-up，`bbox` 的 `minY` 就是文字下边缘、`minX` 是左边缘；实测 `bbox.minX == x` 且 `bbox.minY == y`（误差 0），文字从 `(x,y)` 向 **`+x`（右）** 与 **`+y`（上）** 出字。`alignMode=3` 确为**左下锚点**。（注：`move_attribute` 响应里的 `applied` 用 `Object.is` 比较 `getState_Rotation` 与请求值；本轮 `rotation=0` 回读即为 `0`，未出现 `360` 归一化假阴性。）

### 1.2 持久化与“重载”边界（诚实区分 `saved` / 磁盘字节 / 关页重载）

- bridge 动作目录（68 个动作）**没有 `doc.close`，也没有 close-project 动作**；`doc.open` 只把已打开页签切到前台、**不从磁盘重新加载**。现行 SOP `docs/draw.md:403` 与 `docs/draw-agent-workflow.md:607,613` 明确规定这种情况记 **`saved_unverified`**，不许拿切页冒充从磁盘重载。
- 本任务书又明确禁用 `lceda` 外部 CLI、`lceda-pro.exe` 直启、CUA 点立创窗口、重启 GUI/daemon，因此**未做也无法用 bridge 单独完成关闭页签/关闭工程后从磁盘重开**；持久化等级如实记 **`saved_unverified`（严格关工程/关页签重载未验收）**。
- 但为避免只给内存视图读数，额外做了三重独立证据（全部在锁内完成）：
  1. **`sch.doc.save` 后直接解析磁盘 `.esch2` 原始字节**：保存返回 `saved:true`（`savedVerified:false`），磁盘 `p22.esch2` 刷新（SHA-256 `8b2559e5c44a596b7f8cd928279e573b9470eb78e569e9306d1be74a79df475e`）。按 `parentId`（6 旗 + 2 线真实 `primitiveId`）直读文件原始 `ATTR` 记录（**不做 `transform_text` 翻转**——实测 `yAxisDirection:'up'` 下文件原始 `y` 与 API `y` 同值，且用未移动的 `Global Net Name` 原位置做交叉核对 `sameXY=true` 验证），4 个目标的 `Name`/载线记录全部 **`persistedExactlyOnDisk=true`**：
     - `VBUS_OUT`：`x=175, y=615, rotation=0, align='LEFT_BOTTOM'`
     - `3V3`：`x=345, y=585, rotation=0, align='LEFT_BOTTOM'`
     - `5V`：`x=515, y=615, rotation=0, align='LEFT_BOTTOM'`
     - 竖线标签 `OSC_IN`：文件里键为 **`key='NET'`**（活页 `sch.list_attributes` 把导线这个标签 surfaced 为 `key='Name'`），`x=760, y=635, rotation=0, align='LEFT_BOTTOM'` —— 位置、角度、对齐全部落盘保持。
     - 附带观察：旗上隐藏的 `Global Net Name`（`valueVisible=false`）仍在原位原角度（如 `160,620,rot=90`），它不渲染、且按 SKILL 改 `x/y` 不改电气归属（`NET` 看 `ATTR.parentId`），所以不影响画面与网表。
  2. **切页重开回读对比**：`sch.doc.save` 后执行 `doc.open(P14)`（确认 active 为 `7f2b02953860f950`）→ 等 1.2s → `doc.open(临时页)` → 等 1.5s，逐 `parentPrimitiveId` 重读 `sch.list_attributes`：4 个标签的 `x/y/rotation/alignMode` 与移动后读数差值 **全部 `0.0`（≤0.01）**，无任何回弹；放置 Q3 MCU/晶振后再次回读仍不变。
  3. **原生 PNG 对比与亲眼核对**：`export.render`（`format='png', scope='page', channel='document'`）产物：
     - `render_before_move.png`：移动前，3 面旋转电源旗 `Name` 为竖排或贴杠，`OSC_IN` 竖排沿线。
     - `render_after_move.png` 与 `render_after_reload.png`：**两文件 SHA-256 完全相同**（字节数均为 `356321`），亲眼看图确认 `VBUS_OUT` 在竖红杠右侧外端水平、`5V` 在竖红杠左侧外端水平、`3V3` 在红横杠下方外端水平，`OSC_IN` 在竖线右侧上方水平，均无叠字、无压红横杠、无压线、远离标题栏。

### 1.3 推荐下发契约公式（旗 `Name` 水平落字）

输入量（全部先由宿主回读，不猜符号模板）：
- 旗锚点/原点 `ox = state.X, oy = state.Y`（`sch.geometry` `components[].state`）；红横杠包围盒 `[xmin..xmax] × [ymin..ymax]`（可由 `sch.geometry` 带 `bboxIds=[flagUuid]` 的实测 bbox 或几何字形得到；本轮电源旗实测 bbox 即红横杠矩形，中心 `(bcx,bcy)` 距原点约 7.5 单位，`dx=bcx-ox, dy=bcy-oy` 指向红杠在引脚上/下/左/右的外侧方向）。
- 文字估计宽 `w = textmetrics.render_width(net)`（`boardwise.core.textmetrics`），字高估计 `h ≈ 8..11`（本轮实测 8）。坐标取 5 的整数倍（原生网格 5，`round5/floor5/ceil5` 均对 5 取整），`x/y` 非空绝对值，`rotation=0, alignMode=3`：
  - 红杠在 `+x`（`dx` 主导且 `>=0`，如 `place_power(rotation=90)`）：`x = ceil5(xmax + 12)`，`y = round5(bcy - 5.5)`（本轮实测 `xmax=160.5` → `x=175, y=615`，字在杠右外侧）。
  - 红杠在 `-x`（`dx` 主导且 `<0`，如 `place_power(rotation=270)`）：`x = floor5(xmin - 12 - w)`，`y = round5(bcy - 5.5)`（本轮 `xmin=539.5, w=8.74` → `x=515, y=615`，左下锚点文字向右伸但仍停在 `xmax_text≈523.6 < 539.5`，与杠净距 15.9，务必按 `w` 预留，不能直接贴 `xmin-10`）。
  - 红杠在 `+y`（`dy` 主导且 `>0`）：`x = round5(bcx - w/2)`，`y = ceil5(ymax + 12)`（文字在杠上方继续向 `+y` 生长）。
  - 红杠在 `-y`（`dy` 主导且 `<0`，如 `place_power(rotation=180)`）：`x = round5(bcx - w/2)`，`y = floor5(ymin - 12 - h)`（`h` 取 11；文字底在 `y`、顶到 `y+8`，整体落在红横杠下方外端。本轮 `ymin=609.5` → `y=585`，字 bbox `y 585..593` 距杠底 16.5 单位）。

## 2. Q2 竖直标签载线契约实测结论

**结论：竖直导线（`points=[[750,620],[750,670]]`，长 50，`net='OSC_IN'`）的 `Name` 用 `sch.move_attribute` 传 `rotation=0, alignMode=3, x=760, y=635` 一次生效（`applied=True`），标签变水平显示在竖线右侧上方，且文字 `y` 跨度完整落在竖线段 `y` 范围内（543I 语义成立），保存落盘与切页往返后保持。**

- 竖线放置：`sch.place_wire` 传 `{points: [[x0,y0],[x1,y1]], net: 'OSC_IN', pageUuid}`。宿主放置时自动生成 `key='Name', value='OSC_IN', valueVisible=True` 的属性行（初始 `rotation=90`，竖排在线中点）。
- 移动参数：`{pageUuid, primitiveId: <该 Name 行 primitiveId>, parentPrimitiveId: <竖线 uuid>, expectedKey: 'Name', expectedValue: 'OSC_IN', x: 760, y: 635, rotation: 0, alignMode: 3}`（`expectedValue` 同样按 `list_attributes` 当前回读 `row.value` 传）。
- 回读值：移动后、切走再切回后、放 Q3 器件后三次 `list_attributes` 均为 **`x=760, y=635, rotation=0, alignMode=3, value='OSC_IN'`**；实测文字 bbox 为 **`minX=760, minY=635, maxX=786.06, maxY=643`**。
- 543I `y` 跨度核验：竖线段 `y` 区间 `[620, 670]`，标签实测墨盒 `y` 区间 `[635, 643]` 完整包含在其中（下端余量 15、上端余量 27 单位）；同时 `x` 从 `760` 起、在导线 `x=750` 右侧留 10 单位净距，水平文字绝不跨压竖导线。
- 推荐公式：竖直载线位于 `x=w_x`、端点 y 区间 `[ya, yb]`（先排序为 `ylo, yhi`）时，传 `x = round5(w_x + 10)`（右侧留 10 净距；若线左侧无物也可镜像留 `-10` 并校净距），`y = round5(ylo + 15)` 并校验 `y + 8 <= yhi - 10`（即同时保证锚点 `y` 与墨盒 `y` 跨度都落在 `[ylo, yhi]` 内），`rotation=0, alignMode=3`。
- 磁盘文件键名差异（供 E2 预检/回读注意）：落盘 `.esch2` 中导线标签行是 `key='NET'`（`valueVisible=true`），而活页 `sch.list_attributes` 读回为 `key='Name'`。`sch.move_attribute` 的 `expectedKey` 应按 `list_attributes` 的实时行 `key`（实测为 `'Name'`）传，二者在该宿主上自洽且实测通过。

## 3. Q3 引脚坐标与 `u_out`（`out_dir`）实测核对

在临时页指定坐标放置：MCU `SYM_MCU_F334R8`（`circuit_rev1` 中 `lcsc='C80577'`）在 `(400,400,rotation=0)`，晶振 `SYM_XTAL_27M`（`lcsc='C2216'`）在 `(650,400,rotation=90)`（`sch.place_component` 传 `{lcsc, x, y, rotation, mirror:false, pageUuid}` 均一次成功，宿主给位号 `U?`/`X?` 因未传 `designator`）。

**核对结果（宿主实读 `sch.geometry` `state` + `sch.component_pins`（`getAllPinsByPrimitiveId`）对比离线 `_al_part_geom`）：**

- 脚数与 pin tip 精确匹配（容差 `<=0.01`，取 `max(|dx|,|dy|)`）：
  - MCU（`rotation` 参数传 `_al_part_geom = 0`）：**64/64 脚完全匹配（100%）**，原点用 `state.X=400, state.Y=400`。
  - XTAL（`place_component(rotation=90)`）：用 `_al_part_geom rotation = 270` 得 **2/2 脚完全匹配（100%）**；反面对照：若误传 `rotation=90` 则 **0/2 匹配**（两 pin 位置互换）——证明本对拍器非恒绿、对旋转符号敏感。
  - 合计 **66/66 脚（100%）** 完全匹配，最大偏差 `0.0`。
- `u_out`（`_al_part_geom` 返回的 `out_dir[num]`）与宿主引脚方向核对：
  - 66/66 脚满足直接向量等式 **`u_out == (cos(R), sin(R))`**（误差 `<=1e-6`，实测精确到整数向量），其中 `R` 是 `sch.component_pins` 返回的该脚 `Rotation`（单位：度，y-up 画布坐标系）：
    - `u_out = (1, 0)` ↔ 宿主 pin `Rotation = 0`（向右）
    - `u_out = (0, 1)` ↔ 宿主 pin `Rotation = 90`（向上）
    - `u_out = (-1, 0)` ↔ 宿主 pin `Rotation = 180`（向左）
    - `u_out = (0, -1)` ↔ 宿主 pin `Rotation = 270`（向下）
  - 该映射在 MCU 四方向（左 180/上 90/右 0/下 270）与 XTAL 上下两方向（270/90）上均为单值双射，无歧义。即 `u_out` 定义与宿主 `getAllPins` 针脚 `Rotation` 完全一致，都是**从本体指向外部出线方向**（pin tip 外指方向）。
- 旋转角三量关系（防混淆，实测钉死）：
  1. `sch.place_component`/`sch.place_power` 参数 `rotation = R_place` 是编辑器 API 顺时钟角；
  2. 落图后 `sch.geometry` `components[].state.Rotation` 回读值为 `(-R_place) % 360`（实测 `R_place=90` → `state.Rotation=270`；`R_place=270` → `state.Rotation=90`；`R_place=0` → `0`）；
  3. 离线 `_al_part_geom(profile, x, y, rotation, mirror, ...)` 的 `rotation` 参数是 CCW 布局角，应传 **`state.Rotation % 360`（即 `(-R_place) % 360`）**，`x/y` 传 `state.X/state.Y`，`mirror` 传 `state.Mirror`。这样 pin tip 与 `out_dir` 双双 100% 对上。
- `render_q3_pins.png`（额外第 4 张原生 PNG）已亲眼核对：MCU 在 `(400,400)` 摆正、脚号与方向正确，晶振在 `(650,400)` 竖直放置，周围旗字/标签位置未受影响。

## 4. 现场清理 7 项核验结果（`cleanup_verification.json`）

正式测试临时页 `005bd86998c3796c`（非基线 uuid）在 `bridge-real` 锁内执行 `doc.delete_page({pageUuid, confirm:true})`：返回 `deleted:true, confirmed:true, readBack.pagePresent:false`；随后 `sch.doc.save`（`saved:true`）并 `doc.open(P14)` 恢复焦点。另在 `finally`/异常场景均预留了只删自有临时页的清理逻辑。

| # | 核验项 | 结果 | 实测证据 |
| --- | --- | --- | --- |
| 1 | 临时测试页已删除 | 通过（True） | `doc.delete_page` `confirmed=true` 且 `doc.list` 中 `tempPageAbsentFromDocListAfterDelete=true`；`docListPagesNotInBaselineDocUuids=[]`（工程内无任何非基线页残留，含中途废弃的 `4693f3df91a7647b` 也已删净） |
| 2 | 删除后已保存 | 通过（True） | `sch.doc.save` 返回 `saved: true`（`hostAnswer: true`） |
| 3 | 活动页恢复 `P14` | 通过（True） | `doc.list` `active.uuid = 7f2b02953860f950`（对 `P14` 仅 `doc.open` 聚焦，零写入，`p14.esch2` SHA 未变） |
| 4 | 非基线打开页签为 0 | 通过（True） | `openTabs` 回读为 `['tab_page1', '7f2b02953860f950@1ea6af...']`，非基线文档页签 `[]`（计数 0），`rawOpenTabs` 为开工前子集、无新增页签 |
| 5 | `Schematic11` 13 个 `.esch2` 与开工前一致 | 通过（True） | 文件名列表逐一等于开工前 13 个（`doc.delete_page`+`save` 由宿主自动回收了 `p22.esch2`，我们未手工直删任何磁盘文件） |
| 6 | 40 个基线 `.esch2` SHA-256 未变 | 通过（True） | 40/40 重算 SHA-256 与 `baseline_disk_hashes.txt` 完全一致，`baselineHashMismatchesAfter=[]` |
| 7 | `lceda-pro` 基线进程未崩溃未重启 | 通过（按基线进程口径 True）；另如实披露完整 PID 列表不完全相同 | 原 5 个基线进程 `12720/25888/72684/77020/92164` **5/5 全部存活**，`StartTime` 与 `Path` 逐一未变（`missingBaselinePids=[]`、`changedBaselinePids=[]`）。同时 `lcedaFullPidListIdentical=false`：宿主 Electron 在页签打开/渲染/删除生命周期中自起过辅助子进程（观察到 `109132`、`108044` 自行出现后退出，最终快照另存宿主自起辅助子进程 `109464`），故收尾快照总 PID 数为 6（原 5 + `109464`）。我们未启动、未杀、未重启任何立创进程，daemon 与 connector 实例 `inst-002445500-5abhv72e` 全程在线未换 |

`cleanup_verification.json` 中同时保存了 `lcedaCheck7Definition` 对上述口径的显式说明，两种布尔值均原样保留，绝不混写。

## 5. 冻结的干净公共输入包（供唯一责任绘图子代理直接使用）

目录：`docs/verification/draw-bb47-1228/contract/inputs/`；清单：`docs/verification/draw-bb47-1228/contract/inputs_manifest.json`（记录来源路径、SHA-256、大小与全部验证布尔值）。

| 文件 | 来源 | SHA-256 | 校验结果 |
| --- | --- | --- | --- |
| `inputs/circuit_rev1.json` | `E:/boardwise/.tmp_draw_diag/r2_inputs/circuit_rev1.json`（逐字节复制） | `cc69ef25d7e3eb604cfe88e0da73d7cccd3abe1bd7f20213f7b128f2b5d1b58e` | 47 件、32 网、`nc` 字段为 list（1 条显式 NC 声明）、全部件 `provenance='engineer_confirmed'`；`CircuitSpec.load()` 通过 |
| `inputs/profiles.json` | `E:/boardwise/.tmp_a_side/bb100w_input/profiles.json`（逐字节复制） | `4e519d44fff655b24ea5b85e48902f8d2ee4d85d6396d563e4fcb8b8ef19c7bc` | `drawapply.load_library` 加载 30 个 profile；`circuit_rev1` 去重后 22 个 `symbolRef` 100% 覆盖（`missing=[]`） |
| `inputs/presentation.json` | 最小干净重构（非原文件复制） | `58ccf397e22b137b38091282ffc1c64f77421af949c6fa3e46cb7380391ab2a8` | `PresentationSpec.load()` 通过；`service_layout=None`；`native_carrier_settings(pres)=False`；内存 `plan_agent_adjusted_layout` 烟测返回 `ok=True` |

原 `presentation.json` 结构检查（只读）：顶层 keys 为 `kind, specVersion, modules, moduleOrder, moduleColumns, serviceLayout, mainPaths, feedbackPaths, portRoles, grammarRef, directWiringObligations, labelPolicy, sidePreferences, userLocks, textPlacement`。
- 它不含数值坐标（`PresentationSpec` 解析器 `_refuse_coordinates` 本就拒绝坐标键），但含**历史功能分岛/模块接法倾向字段**：`modules`（8 个模块的 `parts` 归属与 `core`）、`moduleOrder`、`moduleColumns: 4`、`serviceLayout: {'pinGap': 25}`、`labelPolicy`/`sidePreferences` 等。为避免向唯一责任绘图子代理预置模板分岛/模块顺序，最小干净版**只保留**：`kind='boardwise-presentation-spec'`、`specVersion=1`、`textPlacement='native-attr'`（与原值一致）、`grammarRef=''`（与原值一致），落盘为 `PresentationSpec.to_jsonable()` 的规范序列化（不含 `serviceLayout`/`modules`/`moduleOrder`/任何模板坐标或参考接法）。

`service_layout` 与 `native_carrier_settings` 布尔值（E2 判断 `agent_direct_plan` 避坑关键）：
- 最小干净 `presentation.json`：`service_layout` = **`None`**，`native_carrier_settings(pres)` = **`False`**。按 `drawapply.py:2483-2486`，`native_carrier_settings` 为 `False` 时**不会仅凭该开关触发 `_native_carrier_cover`** 长桩覆盖逻辑。
- 对照原 `presentation.json`：`serviceLayout={'pinGap': 25}` → 解析后 `service_layout = ServiceLayout(pin_gap=25.0, local_seats=False)`（非 None）→ `native_carrier_settings` = **`True`**。若后续有路径直接消费带 `serviceLayout` 的原 `presentation.json`，`agent_direct_plan` 仍需自行注意避开 `_native_carrier_cover` 长桩行为。

## 6. 可复跑命令

- 离线输入包冻结与校验（不碰 bridge）：
  `PYTHONDONTWRITEBYTECODE=1 python -B docs/verification/draw-bb47-1228/contract/probe_contract.py --phase inputs`
- 真机探针（必须在 `bridge-real` 锁内、确认外层 PID 快照后运行）：
  `python tools/swarm_task.py lock-run --name bridge-real --repo E:/boardwise/.tmp_wt/contract_probe_1228 --timeout-seconds 300 --command-timeout-seconds 900 -- python -B docs/verification/draw-bb47-1228/contract/probe_contract.py --phase probe`
- 清理与 PID 汇总：锁内 `--phase cleanup`（或 `--phase finish_live` 先补 Q3 只读回读再清理），锁外 `--phase finalize`（合并外层 `Get-Process` 快照并生成 `cleanup_verification.json` 最终结论）。

## 7. 剩余风险与边界提示（供主代理/E1/E2）

1. **严格关闭重载未验收**：bridge 无 `doc.close`/关工程动作且本任务禁用 CUA/CLI/重启，因此按 SOP 本轮持久化标签为 `saved_unverified`（严格关页签/关工程重载未做）；但我们提供了直接 `.esch2` 磁盘字节核对 + 保存后切页回读零漂移 + 两张 PNG SHA 相同 + 原生 PNG 亲看，移动结果本身有充分证据成立。正式 47 件整图若岳要求 SOP 完整持久化闭环，仍须由获准人机/授权通道完成关工程重开。
2. **辅助子进程变化**：原 5 个立创进程 0 退出 0 重启，但 Electron 在新建/删除页签期间自起/回收辅助渲染子进程导致收尾总 PID 列表比开工多 1 个（`109464`），非异常重启，如实披露供主代理知悉。
3. **设备 `lcsc` 放置位号**：Q3 用 `lcsc` 放置未传 `designator` 时宿主给 `U?`/`X?` 占位（临时页随后整页删除、已保存，不影响工程位号池基线页）；正式绘图由 `draw apply` 传 `designator` 即可。
4. **隐藏 `Global Net Name` 未动**：电源旗只移动可见 `Name`，隐藏 `Global Net Name` 保持原位（`valueVisible=false`），不影响画面与电气连通；若未来打开显示网名开关需另行核对。
