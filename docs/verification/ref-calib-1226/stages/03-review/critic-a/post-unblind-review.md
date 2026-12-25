# 03 解封后核验对账（critic-a 第二阶段）

> 前提：本人已在读取 `sealed_blind_mapping.json` 之前写好 `visual-first-notes.md` 并落 `blind-phase-receipt.json`（PowerShell `Get-FileHash` 与 Node `crypto` 一致，写入后未再改动）。本节对 `sealed_blind_mapping.json`、17 份 `metrics/*measure.json` 与 `REPORT.md`（`status: submitted`）做独立视觉核验，不替执行者或主代理签整批 accepted。

## 1. 盲读顺序与封存映射核对

- `receipt.notesSha256` = `c8a49c74cc35974e84a7b34e81b89218eb15a8f140818130e7a3f393101d318e`；解封后 Node 复算 = `c8a49c74cc35974e84a7b34e81b89218eb15a8f140818130e7a3f393101d318e`；PowerShell `Get-FileHash` 复算一致 = `true`。
- 文件时间：`visual-first-notes.md` mtimeMs = 1798224242889.009 ≤ `blind-phase-receipt.json` mtimeMs = 1798224243738.3804；凭据 `computedAt` = `2026-12-25T18:44:03.730Z` 早于本会话首次读映射的时刻。第一阶段未打开映射/REPORT/measure（第一阶段笔记 §0 已声明，工具历史可核）。
- 解封映射：`S1–S4` 的 **A 全是参考 `pages` 自带软件渲染**（`ldo__pages_erc`、`mcu__pages_erc`、`opto_common__pages_erc`、`opto_iso__pages_erc`），**B 全是 boardwise 裸输入离线预览**；**S5 对调**（A 为 `bw_aux_flyback` 裸预览，B 为 `flyback__pages_erc` stock 参考软件渲染）。这与我盲读笔记 §1 仅从图内样式和页脚印字判断的通道完全一致（盲读时已指出预览页底烧录 `draw compile`/`boardwise-plan-preview`/`verdict Pass`，对通道并非真盲）。
- 盲读抽样范围事实：五张预览页脚的 `bends/crossings/min_text_gap`（LDO 7/1/0、MCU 16/7/0、opto_common 5/0/0、opto_iso 4/0/5、flyback 12/1/0）与 REPORT §2.3 **裸输入臂**逐字吻合——进盲读对的 boardwise 全部是裸输入（缺 `PWR-*` 旗 profile）臂，官方叠加配方改善臂一张未入盲读对。

## 2. 机器 measure 与盲读对账

### 2.1 复算一致、报告未夸大的部分
1. **报告没有把参考说成完美**：§0.2、§2.1、T11 明确披露官方 `format validate` 17/17 为 `0E/1W`（`COMPANION_MISSING: CANVAS`）未过 SOP 严格 `0E/0W`；LDO/MCU 有电源地网标与 GND 两词汇混用；`U` 前缀核心识别缺陷导致 stock flyback 变形；`build.py` flyback 出现 `SEC_12V/SW` 铜短接（14/16 网、短接 1）；断线标签拼接占比高（纯铜整网连通 LDO 1/3、MCU 2/4、opto_common 4/5、opto_iso 2/6、flyback 4/16）；双方 Gate 2/Gate 3 与宿主重载全部未证。故本验收 `hostNativeGate3Verified=false` 与报告自报一致。
2. **MCU 辅助链多接 `U1.63/64` 复算属实**：REPORT §0.3/§2.3 披露 `U1.63` 并入 GND、`U1.64` 并入 VCC_3V3。我盲读在未看报告时已独立看到 S2_B 上这两脚经带结点绿线接入对应网，而 S2_A（参考 `.esch2`）上 63/64 为空脚——盲读与 `pin_audit` 相互印证。源网表未列 63/64 且未声明 NC，报告定性「违反未提及脚合同」成立。
3. **参考 `.esch2` 分区读数与盲读网表核对一致**：五份 `*__pages_erc__measure.json` 均 `partitionExactGlobal=true`、精确电气网数 3/3、4/4、5/5、6/6、16/16、`shortedNetPairs=[]`、`unmentionedPinsWithWire=0`，`ncKeys` 含 3 项内存负控。我盲读逐脚对源核出的「S3_A、S5_B 按标签/旗标并网后成员齐」与此一致。
4. **板级辅助指标如实披露**：报告写明 `compilerOk=True` 但 `delivery.ok=False (unverified)`、走 `topology search`、文法 `grammar_count` 1–15 未过 Gate 1、`min_text_gap` 多题为 0，没有把 CLI ok 冒充完整 Gate 1 或交付通过。

### 2.2 需修正 REPORT 的事实误述与重大视觉漏报

**（1）事实性误述：REPORT §4 漏报电源网 `SEC_12V` 的单网标提示**
- 报告 §4 原文把残余写为「源固有单脚网 `GATE/VFB_NF` 提示与源未提及脚 `T1.2/5` 悬空」。
- 实测 `flyback__pages_erc__measure.json` `sSpecSummary.singleLabelNetNames` 原文为 **`["GATE","SEC_12V","VFB_NF"]`** —— 多了电源网 `SEC_12V`（5 个成员、`flagsPlaced=2` 但 `visibleLabelsOfNetPageTotal=1`，按「可见网标数=1」入列）。同理 `ldo__pages_erc` 的该项是 **`["GND","VCC_3V3","VCC_5V"]`（三个电源地网全在列）**。报告只摘 `GATE/VFB_NF` 且统称「源固有单脚网」与 measure 字段不符，须照抄全列表并解释口径。

**（2）重要通道发现：参考软件渲染器把电源/地旗画成蓝字或三横样式，PNG 肉眼难分旗与网标（同时纠正我本人盲读对个别旗对象的归类）**
解封 measure 的 `flagsPlaced(fl)` 与 `visibleLabels(lb)` 与我盲读在 PNG 上数到的图形逐一核对，发现两者有时不是同一物：
- **LDO（S1_A）**：`GND fl3/lb1`、`VCC_3V3 fl1/lb1`、`VCC_5V fl0/lb1`。我看到的 3 个三横地符号正是 GND 的 3 个旗（`fl3`），U1.1 旁的蓝 `GND` 字是 `lb1` 网标；`VCC_5V` 确实无旗有网标（REPORT 说对）。但 `VCC_3V3` 的 1 个旗在 PNG 上也画成蓝字，和另 1 个网标外观几乎一样——我盲读以为 2 处都是蓝标签，实测是 1 旗+1 标。
- **MCU（S2_A）**：`VCC_3V3 fl2/lb3`（2 旗 3 标）、`GND fl8/lb3`（8 旗 3 标）。我在 S2_A 数到 5 处 `VCC_3V3` 蓝字 = 2 旗 + 3 标；数到 3 处蓝 `GND` 字 + 8 个三横地符号 = 3 标 + 8 旗（3+8=11 个对象精确吻合）。这同时证实部分 GND 旗设了 `valueVisible=False` 不印名（与 REPORT §4.3 所述一致）。
- **opto_common（S3_A）**：`VCC_5V fl1/lb0`（1 旗 0 网标）。我在 S3_A 右上看到的 `VCC_5V` 蓝字**底层是电源旗不是网标**（`pwrNoFlag=[]` 不含 VCC_5V）——此处更正我盲读时的底层归类；但这正证明参考软件渲染把电源旗画得像蓝网标，拿 PNG 肉眼审 S-16 极易误判。
- **opto_iso（S4_A）**：6 旗 0 网标（`PGND fl2`、`VCC_5V fl1`、`GND fl3`，`pwrLbl=[]`、`pwrNoFlag=[]`），REPORT 说「`PGND`/`GND` 旗严格分开、S-16 全过」在对象类型层正确。我在 S4_A 看到的 `VCC_5V` 蓝字也是旗（`fl1/lb0`）而非网标（更正盲读归类）；但视觉上 **GND 旗不印名（三横无字）、PGND 旗印 `PGND` 字、两者地符号图形相同**，加上左侧 J1 旁也是 PGND 地符号，读者极易把两个地域误当同一个地。报告只写对象层 S-16 全过，漏写了 `valueVisible` 不一致带来的隔离地域误读风险。报告 §4.3 虽提到 `valueVisible=False` 的 GND `Name`，但没把它和 S4_A 画面上的不印名现象对应起来。
- **flyback stock（S5_B）**：`pwrNoFlag=[]`（电源地网底层**全有旗**：HVDC `fl3/lb0`、PGND `fl5/lb0`、SEC_12V `fl2/lb1`、SEC_GND `fl5/lb0`，共 15 旗），`pwrLbl` 仅 `["SEC_12V"]`。我在 S5_B 看到的 `HVDC` 蓝字其实是 **HVDC 电源旗**（3 旗之一）的软件渲染外观，不是无旗网标——**更正盲读时「HVDC 无旗」的底层判断：源 caveat `HVDC must be explicit power flags` 在底层已满足**。但 PNG 上 HVDC 旗外观与蓝网标难以区分；`SEC_12V` 则是既有 2 旗又有 1 网标。REPORT T11 写「仅 `opto_iso`/`dq` 干净」只对「0 可见电源地网标」成立（stock flyback 因 `SEC_12V` 有 1 个网标故非 0 网标），但未区分 `pwrNoFlag` 与 `pwrLbl`，易让读者误以为 stock flyback 连旗都没挂。建议 T11 把「无旗网」与「有旗但带网标」拆成两列。

**（3）重大漏报：预览引脚灰方块与本体脱开造成「断线观感」，与 `S-22 14/14`、页脚 `verdict Pass` 冲突**
- REPORT 给 `opto_iso`（S4_B）裸预览 **S-22 `14/14`、wired 14/14**，页底也印 `verdict Pass checker boardwise-readability/1`。
- 盲读像素实测：S4_B 引脚只画一颗灰色小方块端点，**灰方块到本体边框之间不画引脚线**：R1.2 绿线止于 x=361，x=362–363 为灰方块，**x=364..387 为 24 个连续纯白像素**，U1 本体左边框在 x=388；右侧对称位置灰方块在 x≈493（左 362、右 493 的中点 427.5 = 本体中点 (388+467)/2），证明灰方块确为脚端坐标。绿线贴到了脚端坐标上，但人眼看到的是 **R1.2 绿线头悬空、PGND 横线头悬空、U1 左侧脚没接上**（本人初看全图即判为断线，放大对称核验后才知是端点标记）。U1.2 的 PGND 支线也同样终止于灰方块，且两个 PGND 旗标分离无导线互连。
- 报告只说「预览非原生符号图形」，未指出 **预览缺画连续引脚引线直接破坏第 2/3 关「沿图面连续导线追通」的视觉条件**。结论必须加硬：预览 PNG 不能作为逐脚连通视觉回验证据（连通只能看 LayoutPlan / `.esch2` 数据回读）。

**（4）重大漏报：S3_B 标签文字框与锚点分离错位，`scope_match=12/12` 在图面上读不对网**
- 报告用 `readability._derive` 解释「标签直贴脚非断线」、给 `opto_common` `scope_match 100%`。在 LayoutPlan 坐标里锚点确在脚端，但画到 PNG 上时：
  - R1.1 蓝锚点在 (240,240)（无绿线），`VCC_5V` 蓝框在 **x=140..208** —— 框右缘到蓝点隔 **28px 纯白**，框上下均无绿线；
  - R2.1 蓝锚点在 (360,240)（无绿线），`SIG` 蓝框在 **x=305..334** —— 离 R2.1 蓝点 26px，却离 U1.1–R1.2（源 `AN`）绿线末端 (x=302) **仅 2px**；
  - 第 3 个框 `OPT_OUT` (432..514) 与 R2.2 蓝点 (420,240) 满足精确 `dot.x+12=box.x1`（锚点配对规则的直接证据）。
- 后果：按不交叉顺序配锚点会读成 **`VCC_5V→R1.1`、`SIG→R2.1`（与源 `SIG→R1.1`、`VCC_5V→R2.1` 对调）**；按最近绿线读会把 **`SIG` 读到 `AN` 网上、`VCC_5V` 悬空**。无论哪种读法图面都误导。报告只强调「字宽模拟不作字宽判据」，但这里不是字宽问题，而是**标签框中心/边缘偏离自身锚点、贴到别的脚/线上的位置缺陷**，报告完全漏报。

**（5）S2_B 视觉风险补充（超出报告已写的 `U1.63/64` 与 7 交叉）**
- GND 支线在 y≈270（U1.10 `PC2` 脚行）与 y≈405（U1.19 `PA5` 脚行）从总线大绿点向右延伸到 x=619，与 x=620 的引脚端点符 **0 白隙相贴**（未接脚如 pin 2 在 x=617–619 有 3px 白隙），图面极易判成 `PC2`、`PA5` 也接地（源未列这两脚）。
- 两条竖总线（左 x≈615、右 x≈915）从两侧**脚号数字列穿过**（右侧 `64/63/62...` 被竖线压穿，脚号与脚名连写 `1VBAT`/`VDD64`）；左下 R2/C5/C4 堆叠导致 `10uF/16V` 与 `100nF` 黄框重叠、`C4` 位号漂移。报告只笼统写 `min_text_gap=0` 与估计重叠，未点这些具体误导位置。

**（6）S-22 统计口径与页脚 Pass 说明需补充**
- S-22 报告值为「有桩通过」，把直贴标签脚剔出分母（如 `opto_common` 12 脚只取 6 脚得 `2/6`；`opto_iso` `14/14` 满分却满是断线观感）。单看比例会误读，建议附失败脚清单（参考侧 `flyback__pages_erc` 的 measure S-22 失败脚明确为 `C11.1, C11.2, Q1.2, Q1.3`；我在 S1_B 预览亲眼核实脚尖零直出的脚是 U1.3、C1.1、U1.4）。
- 预览页底印 `verdict Pass checker boardwise-readability/1` 同时 S2_B 印 `crossings=7`：页底 Pass 只是 `boardwise-readability/1` 子检查器结论；且 `crossings` 软指标与 `.esch2` 侧 S-11 L13 distinct site 预算（`sites > max(3, 2%)` 小页下限）口径不同（S1_B 的 1 处交叉在小页下限 3 内本就不触页级 S-11 ERROR）。报告已区分 `delivery.ok=False`，但宜把这句话直接写进预览声明防截屏误引。

**（7）S5_B（flyback stock）与 S5_A 的视觉要点补充**
- `S5_B` 底层 16/16 精确、T1.2/5 留空、PGND 与 SEC_GND 分开、U5 两侧归属对源（这些盲读判断与 measure 一致，质量可信）。但报告漏点了 **P7.2 最刺眼的隔离错位**：Q1（原边开关）放在 T1 **副边绕组外侧右边**，D3/C11/C13（副边整流滤波）放在 T1 **原边绕组外侧左边**，隔着变压器交叉换位、靠 `SW`/`SEC_SW` 标签跳读，高低压与能量流一眼拧反。另漏点 `C11` 位号被顶部竖线穿成 `C1|`、`220uF/25V SMD electrolytic` 值被底部绿线穿压（对应 measure `txtWire` 含 `value:1` 与 `txtOvl` 含 `flagText|value`）。报告对 Q1 `SRC` 叠 `4N60...`、块间距 20、flyback S-22 40/44 的描述与 measure 一致（`txtOvl=9`、`s22.failCount=4`）。
- S-20 锚位比例可补具体读数（`s20Anchor.desAboveAndValBelowBothHorizontal`）：LDO `1/4`、MCU `1/9`、opto_common `1/5`、opto_iso `3/6`、flyback stock `13/19`（报告只说「比例低」）。
- `S5_A`（boardwise 裸 flyback 预览）除报告已写 `grammar_count=15`、`min_text_gap=0`、S-22 27/44 外，我盲读+像素核实到 **报告未列的严重预览视觉问题**：`SEC_12V` 与 `SEC_GND` 在画布上**既无旗标也无标签**（源 caveat 明要求 `SEC_12V` 显式电源旗标，预览未满足）；`SEC_GND` 五脚虽在数据集合上对源，但靠一条绕 TL431 和 T1 副边外圈一周的巨型裸母线（y≈285→x=1185→y≈728→x=818 回环）串连，读者不追整圈认不出它是地；`U5.3` 用跨页竖线+长横母线拉回 R5.2 下方的 PGND 旗标（未就近给旗）；**R9.1 处跨网错并/断歧义**：左侧 R7.1 方向来的绿线止于 x=1096，中间隔脚号 `1` 笔画 (x=1097..1104)，而 R9.1 引脚端绿点 (x=1105..1107) 落在 U4.2→U5.2 (`LED_K`) 竖线 x=1106 上——按连线追读会把 R9.1 并到 `LED_K` 而非 `SEC_12V`（此为我按像素的视觉判读，LayoutPlan 内部精确归属建议主代理用原 segments 复核，但视觉歧义确凿）。另外底左钳位组初看像 C5 两端被 HVDC 短接，经 7×7 绿计数核实 `(248,890)` 为**无点交叉（33 vs 结点 48）**——C5 未短接（CLAMP 与 HVDC 各自连通对源），但这是极易误读为短接的跨线，报告未提。

## 3. 「boardwise 灰框离线预览 vs 参考原生图形」对比是否公平

结论：**只在「展示两条不同现状通道各自长什么样」的展示意义上可参考；作为同尺视觉决赛不公平，必须分维度拆开说**。REPORT 正文已部分披露这些前提（无隐瞒），但摘要/结论引用时容易被简化过头：
1. **抽样臂不对称（对 boardwise 偏严）**：盲读 5 张预览全是**裸输入缺 `PWR` 旗 profile 臂**，官方叠加配方改善臂（LDO 旗 1→4 且 0 网标、MCU 旗 1→12、opto_common/MCU/LDO grammar 大降）一张未入盲读；参考侧抽的是 `pages_erc` 较好主臂而非 `build.py` 差臂。故盲读差距是「参考主臂 vs boardwise 裸辅助臂」的差距，不能外推为 boardwise 叠加臂或 `agent-adjusted` 主链的视觉上限。
2. **符号与引脚绘制不同尺**：参考渲染画真库绕组、光耦 LED/晶体管、二极管方向与 MOS 图形；预览大量用灰矩形+中心点，且引脚画成脱离本体的孤立灰方块（无 pin lead），直接制造 S4_B 式「断线观感」和脚号浮空。**这主要是预览器简化造成的，不代表 LayoutPlan 逻辑未连线**；但也因此证明预览器不配当视觉交付证据。在符号识别维度，参考「真库图形优于灰框」（T11 原话）公平成立。
3. **文字框宽与重叠含光栅器模拟失真，不可跨通道比字宽**：预览是自写 `svg_to_png.py` 5×7 点阵字按 Arial 字距排布+黄框，非原生字体度量。因此 `PC817` 框压本体、`PC817X2NIP0F` 字出黄框、Q1 值只显 `4N60` 等含通道模拟成分，不能全算到布局碰撞。**REPORT §2.3 明确声明「不作字宽像素判据」是正确且公平的**。但预览中非字宽的几何硬伤（S1_B 脚尖零直出、S2_B 7 处交叉与母线环、S5_A 母线巨环与 R9.1 接点位置）不受字宽模拟影响，是真几何问题。
4. **S-16 旗标对比须结合 profile 与对象层**：裸预览缺 `PWR` 旗 profile 导致降级（叠加臂可补旗）；参考侧 `.esch2` 对象层 S-16 挂旗与 PNG 蓝字外观不一致（参考软件渲染把电源旗画得像蓝网标）。**两套图都是软件渲染，都没证明宿主原生电源旗的真实外观**，拿它们比「原生旗标好不好看」超出证据。
5. **盲读条件比 P7 宽松且对通道非盲**：预览页脚自印 `boardwise`/`verdict Pass`/`crossings`，参考图保留 `primary: ldo`、`bridge: power_stage` 等岛名标题，P7 要求的「遮住页名岛名盲判」并未严格实现。条件有提示仍看出 S4_A/S5_B 错位，说明错位真实；建议下轮盲读遮岛名并裁页脚。
6. **共同底线公平且无争议**：两边 PNG 均非宿主原生渲染，双方 Gate 2 重载 Protel2 与 Gate 3 原生 PNG 均未做。报告把 T11 相应格全部标「未证」，这一点完全诚实。

## 4. 视觉闸结论

- **参考 `pages` 渲染**：`.esch2` 数据层电气忠实（5/5 精确、0 短接、0 未提及混入）复算成立，可作初稿候选底稿的数据基础；但视觉交付规格未全过（网标拼接/纯铜连通低、部分电源地多网标、默认文字锚位比例低、估计文字重叠、flyback stock 核心误配引发 P7.2 隔离错位与 S-22 40/44、C11 压线），且参考自带软件渲染把电源旗画成蓝字导致 PNG 视觉审 S-16 失真，官方 `0W` 未过，无宿主三关。**不可原样端给用户**，只支持 REPORT 中「R-B 有条件作为可选初稿通道、进受守卫适配与 Phase 1 真机三关验证」的论据，不支持直接验收为可用图。
- **boardwise 辅助 `draw compile`（本批预览）**：离线预览视觉闸不通过（缺旗/母线环、脚尖零直出、交叉与电源地互穿、断线观感、标签框错位、MCU 未提及脚混入及贴脚误接地风险、flyback 预览 SEC_12V/SEC_GND 无旗无标与 R9.1 歧义），且预览 PNG 本身不宜作连通视觉证据；LayoutPlan `wired/scope_match` 达标只证明数据模型，不等于画得可读。叠加臂与 `agent-adjusted` 主链未入盲读，不对其视觉下结论。
- **宿主原生 Gate 3**：`hostNativeGate3Verified: false`（双方均未证）。

## 5. 边界说明

本 critic 只覆盖 03 视觉盲读与视觉声明对账；12 条声明的其余非视觉项（C2/C3 字节表、validate JSON、测试钉等）由 critic-b 复算。本人未修改 `REPORT.md`、`metrics/`、`src/`、`tests/` 或任何非 writeScope 文件，未执行 git 写与删除，未启动宿主/bridge/GUI。第一阶段放大辅助图保存在本目录 `zoom/` 供复核像素坐标。
