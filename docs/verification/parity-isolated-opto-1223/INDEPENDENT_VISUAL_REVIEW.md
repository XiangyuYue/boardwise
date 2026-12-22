VERDICT: PASS

# parity-isolated-opto-1223 独立视觉验收报告

- 验收上下文：独立子代理（只读离线），不复用实现者结论；主审对象为本目录的 `native_final.png`、`render_final.svg`，参考 `native_base_auto.png`/`ref/*.png` 未作为判据。
- 边界：未连接 daemon、未调用 bridge、未运行 draw/编辑器命令、未做任何 git 写、未跑 pytest、未改任何既有文件；仅新增本报告与 `.tmp_pwrcal_1222/reviewer_iso_final/` 下临时脚本/输出（均已保留）。
- 复算脚本：`.tmp_pwrcal_1222/reviewer_iso_final/check_svg.py`；原始输出 `.tmp_pwrcal_1222/reviewer_iso_final/check_stdout.txt`、`check_output.json`。脚本只读 `render_final.svg`、`inputs/{circuit,presentation}.json`、`.tmp_pwrcal_1222/live_iso6/pins_after_adjust.json`、`bboxes_after_adjust.json`；`post_audit.json` 仅作线索与对照。
- 方法：XML 解析 SVG，取全部 `<polyline c_partid="wire">`（17 根，均 2 顶点）；按 SVG 坐标 `(X,-Y)` 转宿主坐标后用「端点落在另一线段上即并」的并查集重算铜连通域。14 脚 tip 一律取 `pins_after_adjust.json` 的 `X/Y/Rotation`，并用 SVG 内 `part` 组的 `path.pin-bar` 起点逐一对照（6 件/14 脚全部一致）；首段方向用该脚 `Rotation` 映射的朝外轴与首个相邻顶点向量求平行/点积。文字/图形重叠用 `bboxes_after_adjust.json` 自算矩形交面积，另用线段-矩形求交查导线穿字/穿件。

实测命令与关键输出（原文）：

```
$ .venv\Scripts\python.exe .tmp_pwrcal_1222\reviewer_iso_final\check_svg.py
WIRES 17 vertices [2,...,2]
PINS 14 components 6
component_count = 9
missing_pins = []            offwire_flags = []
mixed_net_components = []    components_with_both_PGND_GND = []
pgnd_component_count = 2     gnd_component_count = 3     vcc_component_count = 1
flag_errors = []             signal_trees = {'IN_SIG': [1], 'LED_A': [2], 'OUT_SIG': [3]}
crossings = []               nonorthogonal_segments = []  wire_segment_count = 17
isolation_ok = True
S22_PASS 14 / 14
OVERLAP text-text= 0 []  text-part= 0 []  text-flag= 1 [('8254f44234d0eb27','3a78368bf17062ee',(11.0,0.5))]  part-part= 0 []  part-flag= 0 []  flag-flag= 0 []
PENETRATION wire-text= 0 []  wire-part= 0 []
TEXT_TOTAL 69  NONZERO_ROT_TEXT 0 []
KEEPOUT_CONTENT_PARTS_TEXT_FLAGS []   KEEPOUT_CONTENT_WIRES []   MIN_Y=406
SENSITIVE_SCAN_patterns 6 hits []
```

## 一、第一关：电路物理与隔离（先判）

亲看 `native_final.png` 后的独立读图：单一功能岛，读向从左到右——`J1.2`（IN_SIG）→ `R15 1k` → `U16.1`（AN，LED 阳极），`U16.2`（CAT，LED 阴极）→ `PGND`；输入回流 `J1.1`→`PGND`。输出侧 `VCC_5V` 电源旗 → `R16 4.7k` → `U16.4`（COL，光敏管集电极）形成 `OUT_SIG` 节点，同时送 `J2.1`、`C8 1nF` 上端；`U16.3`（EM，发射极）→ `GND`，`C8` 下端→`GND`，`J2.2`→`GND`。图文一致，输入/输出两个域没有交叉铜。

自有并查集得到 9 个铜连通域（同名网之间不合并）：

| # | 铜域内的脚 | 网类 | 该局部铜域上的旗标（形状，连接点） |
|---|---|---|---|
| 0 | R16.1 | VCC_5V | VCC_5V，power-bar，(365,600) |
| 1 | J1.2, R15.1 | IN_SIG | 无（2 脚直连铜） |
| 2 | R15.2, U16.1 | LED_A | 无（2 脚直连铜） |
| 3 | C8.1, J2.1, R16.2, U16.4 | OUT_SIG | 无（4 脚直连铜） |
| 4 | C8.2 | GND | GND，三横地（3-bar），(400,435) |
| 5 | J1.1 | PGND | PGND，圆地（circle+3 短横），(135,475) |
| 6 | U16.2 | PGND | PGND，圆地（circle+3 短横），(210,465) |
| 7 | U16.3 | GND | GND，三横地（3-bar），(350,455) |
| 8 | J2.2 | GND | GND，三横地（3-bar），(425,475) |

- **三个层面隔离**：① Protel2（`post_audit.protel2PinRows` 14 行 `ok=true`）：`PGND` 组恰为 `{J1.1,U16.2}`，`GND` 组恰为 `{C8.2,J2.2,U16.3}`，其余 4 个网组各恰为一组（我另做「每组只含一个源网」断言，见变异 3）；② `.epro2` 模型审计（`model_pin_audit.json`）：`pinCount=14`、`pinPartitionAllOK=true`、`pgndLiveNet=["PGND"]`、`gndLiveNet=["GND"]`、`strongGroundSeparationInModel=true`，两两 liveMates 未见跨地合并；③ **SVG 铜域（我自己的复算）**：`mixed_net_components=[]`、`components_with_both_PGND_GND=[]`、`pgnd=2` 域与 `gnd=3` 域无共同 root，`isolation_ok=True`。三个层面均严格分离。
- **无跨隔离带回线/大回环**：17 段导线全部正交（`nonorthogonal_segments=[]`），跨网/断域交叉 0（`crossings=[]`），无悬空脚、无脱线旗（`missing_pins=[]`、`offwire_flags=[]`）；不存在一根铜线连接 PGND 与 GND。PGND 两脚各自所在局部铜域各恰挂一面 `Ground-PGND` 圆地旗；GND 三脚各自所在局部铜域各恰挂一面 `Ground-GND` 三横地旗；`flag_errors=[]`。
- **功能闭环可读**：光耦 LED 侧回路 = `J1.2 → R15(1k) → U16.1(AN) → U16.2(CAT) → PGND`，电流方向明确；光敏管侧 = `VCC_5V → R16(4.7k) → U16.4(COL) → U16.3(EM) → GND`，集电极节点直接送 `J2.1` 并由 `C8(1nF)` 对 `GND` 滤波，回流完整。信号网脚数：`IN_SIG` 2、`LED_A` 2、`OUT_SIG` 4，**没有只有 1 个脚的有源信号网**。`VCC_5V` 是单脚（仅 R16.1）+ 电源旗的外部电源轨，不是悬空信号桩；非阻断观察见第七节。
- **图面符号与标签**：PGND 为圆地、GND 为三横地，形状/字形差异一眼可辨；2 面 PGND 旗同形同向、3 面 GND 旗同形同向，6 个旗名（VCC_5V、GND×3、PGND×2）全部可见。`VCC_5V` 用电源旗；地/电源 0 个网络标签。SVG `c_partid` 统计无 `netlabel` 类，可见线载网络名 0。`IN_SIG`/`LED_A`/`OUT_SIG` 全部为直连铜线、0 网络标签，与 S-14/S-15/S-16/S-19 对照的裁决见第四节。

## 二、第二关：S-22 全 14 脚独立复算

脚尖取自 `pins_after_adjust.json`，且与 SVG `pin-bar` 起点 14/14 逐点一致。`first` 为从脚尖出发的第一个相邻顶点差（宿主坐标，Y 向上），`len` 为沿轴直出长度。

| 脚（live 位号） | Rotation | 朝外轴 | 脚尖 | 首段向量 / 直出长度 | S-22 |
|---|---|---|---|---|---|
| C8.1 | 90 | (0,1) | (400,490) | (0,20) / 20 | OK |
| C8.2 | 270 | (0,-1) | (400,460) | (0,-25) / 25 | OK |
| J1.1 | 0 | (1,0) | (110,500) | (25,0) / 25 | OK |
| J1.2 | 0 | (1,0) | (110,510) | (45,0) / 45 | OK |
| J2.1 | 180 | (-1,0) | (445,510) | (-45,0) / 45 | OK |
| J2.2 | 180 | (-1,0) | (445,500) | (-20,0) / 20 | OK |
| R15.1 | 180 | (-1,0) | (155,510) | (-45,0) / 45 | OK |
| R15.2 | 0 | (1,0) | (195,510) | (45,0) / 45 | OK |
| R16.1 | 90 | (0,1) | (365,570) | (0,30) / 30 | OK |
| R16.2 | 270 | (0,-1) | (365,530) | (0,-20) / 20 | OK |
| U16.1 | 180 | (-1,0) | (240,510) | (-45,0) / 45 | OK |
| U16.2 | 180 | (-1,0) | (240,490) | (-30,0) / 30 | OK |
| U16.3 | 0 | (1,0) | (330,490) | (20,0) / 20 | OK |
| U16.4 | 0 | (1,0) | (330,510) | (35,0) / 35 | OK |

**14/14 通过**，全部 `first` 与朝外轴平行且同向、长度正；无脚尖立即垂直拐弯、无反向折返。图面上 4 个水平朝外地脚（J1.1、U16.2、U16.3、J2.2）都是先水平直出再垂直下旗的 L 引线，C8.2 是沿轴直下；最短短桩 20 单位且目检可见（`len` 只作读数，不作“自然长度”常数）。`post_audit.s22LiveSvg` 的 14 行与本表逐项一致。base 自动稿的 S-22 未独立复算，仅引用 `post_audit.route` 的微调说明，不据此加绿。

## 三、S-01…S-22 逐项与文字/标题栏/敏感词

| 条款（级别） | 裁决 | 实测依据 |
|---|---|---|
| S-01 [硬] 标题栏禁地 | 通过 | keepout `[460,10,1160,190]`；我算件/文字/旗标/导线对矩形相交 **0**（`KEEPOUT_CONTENT_*=[]`），图形区最高内容 Y=406，远在禁地外；图下方留有大量空白 |
| S-02 [统计] 岛内密、岛间疏 | 通过/N/A | 单岛（6 件一岛），无岛间问题 |
| S-03 [统计] 岛=功能模块、主器件居中 | 通过 | U16 为唯一 core，位于岛中部；6 件全部为同一隔离光耦链路 |
| S-04 [统计] 两脚件贴服务脚 | 通过 | R15 紧贴 U16.1，R16 紧贴 U16.4/OUT_SIG，C8 紧贴 OUT_SIG 节点 |
| S-05 [统计] 去耦贴供电脚 | N/A | 本页无 IC 电源去耦；C8 是 OUT_SIG 对 GND 的输出滤波，已就近 U16.4/J2 |
| S-06 [观察] 同规格同功能等距成排 | 通过 | R15/R16 轴对齐；PGND 同形旗、GND 同形旗 |
| S-07 [硬原则] 不为布局拆岛 | 通过 | 6 件同一 island，无拆岛/标签 |
| S-08 [硬] 横平竖直 | 通过 | 17 段全部水平/垂直，`nonorthogonal_segments=[]` |
| S-09 [统计] 少拐弯 | 通过 | 每根 wire 均 2 顶点直线；水平地脚 L 引线各 1 弯（先沿脚轴）；P3 每网 excess=0 |
| S-10 [硬] 导线不穿器件框 | 通过 | `PENETRATION wire-part=0` |
| S-11 [硬] 交叉趋零 | 通过 | `crossings=[]`（0 处） |
| S-12 [统计] 短网拉线、长网断线 | 通过/记账 | 无跨岛线；岛内全部直连。OUT_SIG 责任路径 155（>~100、<200 灰区），4 脚同岛，不拆标签，见下 |
| S-13 [硬] 脚对脚零长 | N/A | 本页 14 脚无零长对接 |
| S-14 [硬] 每坨连通导线恰一名 | 通过（按可命名集合） | 6 个带旗铜域↔6 面旗，一一对应、无重复/无缺；3 个岛内信号铜域无名，属 S-19/§七.5 明文允许的不印线网名（详见裁决） |
| S-15 [硬] 跨岛长导线 0 | 通过 | 仅 1 岛，无跨岛连接；0 标签、0 跨岛长线 |
| S-16 [硬] 地/电源一律旗标不拉母线 | 通过 | PGND×2、GND×3、VCC_5V×1 全旗标；0 电源/地网络标签；各旗只汇聚本地 1 脚，无母线 |
| S-17 [硬] 标签成对 | 通过 | 标签总数 0，无单处标签 |
| S-18 [观察] 标签对齐成列 | N/A | 无标签 |
| S-19 [统计] 无名网仅岛内短网（≤4 脚、跨度≤~100） | 通过并记账 | 无名信号网 3 个：IN_SIG 2 脚/45、LED_A 2 脚/45、OUT_SIG 4 脚/155；OUT_SIG 超 "~100" 近似统计值，但满足 ≤4 脚且岛内、无跨岛边界，见裁决 |
| S-20 [硬] 文字全水平、位值随件 | 通过（有显式声明偏离默认方位） | 69 个 `<text>` 中 `rotate≠0` 为 0；全部 R/C/L/IC 位号与值可见；R16 右、C8 左、其余 above 为 `partTexts` 显式声明，不是碰撞自由搜索 |
| S-21 [硬] 文字不撞邻居、R/C/L/IC 位值不藏 | 通过（1 处自旗贴边记账） | text-text 0、text-part 0、wire-text 0；text-flag 1 处=VCC_5V 名称框与自身电源旗图形框交 11×0.5，放大目检文字完整可读；全部 6 个位号+6 个值可见 |
| S-22 [视觉硬] 先直出后弯 | 通过 | 14/14，见第二节 |

**S-14/S-19/S-20 的口径裁决（按派单要求明说级别与理由）**：S-14 是 `[硬]`，但其对象是“旗/标签承载的网”；S-19 是 `[统计]`，§七.5 又明确“导线网名一律不印、未挂名字的是岛内自动名”。因此 3 个松耦合短信号铜域无文字名不按 S-14 判废；反过来若给 OUT_SIG 打标签，会让同在单岛的 4 脚网失去直连可读性且多出仅一处标签（触 S-17）。`OUT_SIG` 的 155 单位责任路径超出 S-19 的 “~100”（整体 `[统计]`，带约数），但它是 4 脚岛内核网、无跨岛边界、无绕过，且用户明确要求 `labelPolicy.highFanout="wire"`，故判通过并记账，不冒称落在统计区间内。S-20 的硬核心是“全水平 + 跟器件、不做方位搜索”；R16/C8/R15 等的文字方位是 `PresentationSpec.partTexts` 在上游显式声明（`textPlacement="native-attr"`），不是布局器搜出来的，故不作 `[硬]` 违反；但这不是 S-20 默认“位号左上、值左下”的严格图形，已在账上。

**逐岛四问（本页只有一个功能岛）**：
1. 功能归属：U16 光耦 + 限流 R15 + 上拉 R16 + 输出滤波 C8 + 两侧端子 J1/J2，完整“隔离数字输入/集电极开路隔离输出”通道；输入侧 PGND、输出侧 GND，两个域在图上分属不同地符号。
2. 同类/成对一致性：2 面 `Ground-PGND` 圆地旗同形、同向、同字形/同字号，3 面 `Ground-GND` 三横地旗同形、同向、同名；L 引线都先沿脚轴水平、再垂直下旗。J1/J2 同为 TJL1-2，左右镜像放置，脚号随镜像相反（J1 上→下 1/2，J2 上→下 2/1），但信号都落在 Y=510、地都落在 Y=500，脚号和短线清楚；记作观察，不判错。
3. 多余拐点/绕线/跨网穿越/旗标绕合：0 交叉；P3 全部网 excess=0；无跨网/绕合；4 根 L 引线是为满足 S-22 的受控必要弯折，不是装饰绕线；C8、R16 支路直接挂在 OUT_SIG 节点。
4. 读写方向与标签方向：输入在左、光耦居中、输出在右，读向从左到右；电源旗向上、地旗向下；文字全水平，无旋转 90° 的位号/值/旗名。无网络标签，故没有标签方向问题。

**文字/结点/标题栏/敏感词实测**：
- 文字框：text-text 0、text-part 0、text-flag 1（VCC_5V 与其自身电源旗，11×0.5 单位）、part-part 0、part-flag 0、flag-flag 0、导线穿字 0、导线穿件 0；`post_audit.textBboxOverlapsCount=0` 的口径不含旗标图形，本报告显式补记该 1 处贴边。
- 结点：SVG 共 4 个 `<circle>`，其中 2 个为 r=2.5 结点圆点，位于 OUT_SIG 的 `(400,510)` 与 `(365,510)`，恰对应 C8 分支与 R16 分支的 T 结点；其余 2 个是 PGND 圆地符号（r=9），无多余结点圆点。
- 标题栏：`preflight_summary.json` keepout `[460,10,1160,190]`，如上 0 相交；`native_final.png` 目检标题栏区域无原理图内容。
- 敏感词：对 SVG 全部 `<text>` 文本 + `post_audit.json` + `preflight_summary.json` 按派单 R4b 的 6 个敏感词形态扫描，**0 命中**（词表不在本报告复写）；标题栏可见中性标识仅为 `test v4` / `Board5` / `Schematic6` / `P1` / 日期等，无场景词。报告自身不含敏感词。

## 四、P44 四条读数（`post_audit.p44`，官方 `_draw_p44_p1..p4` 输出）

| 读数 | baseAutomaticCandidate0 | finalLiveMirroredLayout | 含义与我的复核 |
|---|---|---|---|
| P1 | status=unverified；parts=6, segments=11, labels=0, powerSymbols=6；flagsByNet {GND:3,PGND:2,VCC_5V:1} | status=unverified；parts=6, **segments=17**, labels=0, powerSymbols=6；flags {GND:3,PGND:2,VCC_5V:1} | P1 是宿主脚分组与“脚到宿主”诊断计数；件/旗数及 GND/PGND/VCC 旗数与我的 9 铜域（6 件/6 旗/17 wire）一致。segments 为 plan 里的导线记录数（final 17 根）。 |
| P2 | status=unverified；flagsByNet {GND:3,PGND:2,VCC_5V:1}；labelledPartsByNet={} | 同 base；flagsByNet {GND:3,PGND:2,VCC_5V:1}；labelledPartsByNet={} | P2 是旗域同形/共簇诊断；我独立数到 2 面同形 PGND 圆地、3 面同形 GND 三横地、1 面 VCC_5V 电源旗，0 标签，无全板母线；5 个地带脚各自本地一旗。 |
| P3 | byNet 路径/直连/绕行：GND 3/75/75/0，IN_SIG 1/45/45/0，LED_A 1/45/45/0，OUT_SIG 3/155/155/0，PGND 2/50/50/0，VCC_5V 1/30/30/0；maxExcess=0 | GND 5/125/125/0，IN_SIG 1/45/45/0，LED_A 1/45/45/0，OUT_SIG 5/155/155/0，PGND 4/105/105/0，VCC_5V 1/30/30/0；maxExcess=0 | P3 是无绕行诊断（path/direct/excess）。我复算 final：17 段中有 0 非正交、0 交叉，所有网 excess=0；base→final 增加 6 根导线记录（GND+2、PGND+2、OUT_SIG+2），路径增量 GND+50、PGND+55、OUT_SIG+0，全部是 socket 内必要分支/直出，无绕行。 |
| P4 | status=unverified；span=[375,75]；parts=6 | status=unverified；span=[375,75]；parts=6 | P4 是器件原点两维跨度：x=90→465=375，y=475→550=75，与 `userLocks` 的 6 件坐标一致；6 件均在同一岛内。 |

四条在 `post_audit.json` 里均保留 `status:"unverified"`，且 `reason` 明确说明 pin 分组、旗簇、绕行、对齐都要读图/人工确认。这是官方 `_draw_delivery` 设计上的“待人视觉签字”状态，**不是机器检查失败**；本报告为视觉签字，不把 `unverified` 改写成 verified。

## 五、记账真实性（显式声明 vs 裸自动）

- `inputs/presentation.json` **确有**：`textPlacement:"native-attr"`；`labelPolicy:{highFanout:"wire",stub:"straight",stubMin:20}`；`partTexts` 6 件（U1/J1/J2/R1 above，R2 right，C1 left）；`flagShareGroups`（PGND 分 J1.1、U1.2 两组；GND 分 U1.3、C1.2、J2.2 三组）；`userLocks` 6 件完整 x/y/rotation（如 J1(90,505,180)、R1(175,510,0)、U1(285,500,0)、R2(365,550,270)、C1(400,475,270)、J2(465,505,0)）。`inputs/circuit.json` 6 件/14 脚/6 网，PGND 成员仅 {J1.1,U1.2}，GND 仅 {U1.3,C1.2,J2.2}。
- `compile_summary.json`：`ok=true`、`candidateCount=1`、selected=0、离线/落盘几何 sha256 同为 `2996b59f…aa6a64`；`apply_summary.json`：`draw apply (no --force, automatic base candidate)`、`ok=true`、`outcome=applied`、`verificationOk=true`、`verificationLiveDiff=[]`、`verificationCanvasDiff=[]`；`newBySeverity` 仅 INFO 一条 `param-rc-cutoff…33,863 Hz`（报告项，非 ERROR/WARN）；`saveOk=true`、`persistenceNote=saved_unverified`。
- 结论：**没有冒称“零声明裸自动”**。`post_audit.route` 与产物明写 `automatic` 基稿来自带 `userLocks/flagShareGroups/partTexts/textPlacement/labelPolicy` 的上游规格，再叠加受守卫 `agent-adjusted` 的 L 引线与地旗 Name 可见性调整；并保留了 `native_base_auto.png`、`render_before_adjust.svg` 等前后证据。需要说准的边界是：`userLocks` 已给出全部 6 件的坐标与旋转，因此这里的 `automatic` 是“显式座位后的自动编译/布线候选”，**不是零锁全自动布局**；把它口头说成“全自动生成/零声明”才是假的，当前报告口径没有这样声称。
- 微调记账的小观察：base→final 的 P3 还出现 OUT_SIG 由 3 根导线记录变为 5 根（路径同为 155、excess=0，几何无新增/绕行）；route 文字只点名地脚 L 引线与地旗 Name 可见性，未细列 OUT_SIG 的水平线分段。这属同一受守卫编辑的线段切分记账粒度，不影响功能/视觉，但若被追问“是否只改了 4 个地脚”，应补说明 OUT_SIG 也被切成 3 段。base 的 S-22 未由我独立复算，见第七节。

## 六、能证伪变异检查（只改内存副本，原文件未动）

1. **变异 1（跨地桥接）**：在内存 wires 追加一段正交桥 `(210,465)→(350,465)→(350,455)`（连接 PGND 圆地局部铜到 GND 三横地局部铜）。
   实测：`component_count=8`（原 9→8）；`mixed_net_components=[(13, ['GND','PGND'])]`；`components_with_both_PGND_GND=[(13, ['PGND','GND'], ['PGND','GND'])]`；`isolation_ok=False`。**检查器变红，隔离断言可证伪。**
2. **变异 2（脚尖垂直直下）**：把 `U16.2` 的两段 L 线 `(240,490)→(210,490)`、`(210,465)→(210,490)` 替换为 `(240,490)→(240,465)`、`(240,465)→(210,465)`（首段从朝外轴 `(-1,0)` 变成垂直 `(0,-1)`，仍回到同一 PGND 旗以保证连接不断）。
   实测：`S22_PASS 13 / 14`，`FAILED [('U16.2', ['first-segment-not-on-outward-axis dir=(0.0,-25.0) axis=(-1,0)'], [(0.0,-25.0)])]`；同时 `isolation_ok=True`、`component_count=9`。**S-22 检查器独立变红，且不是因连通性坏了才红。**
3. **变异 3（分组跨地污染）**：在 `protel2PinRows` 的副本里把 `U16.3` 的 `srcNet` 由 `GND` 改为 `PGND`。
   实测：改前 `groups single-net: True`、PGND 组仅 `('J1.1','U16.2')`；改后 `groups single-net: False`，违例组 `('C8.2','J2.2','U16.3')` 同时含 `{PGND,GND}`。**强隔离/分组断言变红。**

## 七、保留意见与未做项（不阻断本报告 PASS 的已判事项，但交主代理处置）

1. **VCC_5V 名称与自身电源旗 0.5 单位 bbox 接触**：`text-flag` 唯一一处，11×0.5 单位；1 单位旗横线的一半描边。放大 `crop_vcc.png` 目检：蓝字 `VCC_5V` 完整可读、未被线遮住、仍明显归旗。按 S-21 的“压字”判否我判否（不以半个描边当压字）；如坚持“文字框零重叠面积”，这是唯一可修项，改法只需把该文字上移 ~1 单位，不应为它重判整张图。主审 `textBboxOverlapsCount=0` 未计旗标图形，本报告已显式记账。
2. **VCC_5V 仅 1 脚（R16.1）且有电源旗、无片内电源来源**：与源规格一致，属外部电源轨接口；若交付口径要求“本页自含完整供电回路”，应补外部供电来源页/连接器，但当前不构成 S-14/S-16/S-19 的违例。
3. **OUT_SIG 155 单位无名直连**：S-19 为 `[统计]` 且阈值带 `~`，本报告按岛内 4 脚核心节点放行并记账；如审核方按严格 ≤100 判，则需重新评估（但拆标签会与 S-14/S-17/S-19 的岛内短网优先规则冲突，不建议为数字打标签）。
4. **J1/J2 镜像脚序**：J1 脚 1 在上、J2 脚 1 在下（同型端子左右镜像），信号脚下对齐 Y=510、地脚下对齐 Y=500，无电气歧义，属观察。
5. **验证范围限制**：我全程只读落盘产物，未连接 daemon、未调用 bridge、未在活编辑器里重放，也未独立复算 `native_base_auto` 的 S-22 与其原始 SVG；lint 报告本身注明 `source:"replay"`（离线快照重放），不是活页 lint。`apply_summary` 另记 `persistenceNote:"saved_unverified"`，持久化状态沿用实现者记录。上述均是派单禁止真机动作下的已知边界，不冒充已做。
6. **lint 核对**：`lint_report.json` findings=[]、counts ERROR=0/WARN=0/INFO=0、exitCode=0；netlist 6 components/14 pins/6 nets；bodies 6/6 measured、6 parts；skipped=[]。`apply_summary.newBySeverity` 的 1 条 INFO `param-rc-cutoff`（R16 4700Ω + C8 1nF，fc=33,863 Hz）是报告性参数，不是 ERROR/WARN，也不影响视觉裁决；show 在账上。

**最终结论：VERDICT: PASS** —— 第一关（物理隔离/功能回路）、第二关（S-22 14/14）、第三关（S-01…S-22、文字、标题栏、keepout、敏感词）均通过；3 个变异均先红证明检查器非恒绿；仅有第七节第 1 条 0.5 单位自旗贴边与第 2–4 条非阻断观察项。
