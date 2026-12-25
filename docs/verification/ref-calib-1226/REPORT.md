# 丙：无污染校准对照实测报告（ref-calib-1226）

> **状态**：`submitted（已并入 03 独立审查修正）`（critic 验收文件在 `stages/03-review/`，主代理复验记录见 `stages/03-review/ACCEPTANCE.md`；丙 Phase 0 校准证据供岳裁定 C1 路线，**不代表任何原理图三关验收通过**）。
> **规则权威**：`AGENTS.md` §0、`.agents/skills/boardwise/SKILL.md`、`.agents/skills/boardwise-draw/SKILL.md`、`docs/draw-development-process.md`（均为磁盘现行版）。
> **运行基线**：本地 `main` `7dac70844319e6e887f4dd4467639ead6a243acd`（`origin/main` 为 `c0b726e`，本地另含未推送总纲提交 `7dac708`，**未 push**）。**本批零 `src/` 生产代码改动、`tests/` 既有夹具零改动**。
> **亲看与通道声明**：主代理已用 `read_image` 亲看参考 6 张关键渲染 PNG 与 boardwise 辅助链裸/叠加预览 PNG。工程容器（`.eprj3`/`.esch2`/`.epcb2`）只放本地 gitignored `.tmp_ref_calib/`，永不入 git（R4）。本文中 `evidence/`、`.tmp_ref_calib/` 路径均为行内代码本地产物指针，不作 Markdown 链接。

## 0. 一页决策摘要

1. **放下通用布局/布线搜索扩编译器是对的（实证支持岳判定）**：参考 `easyedatool` 靠**单次直通窄构造**（核心件+一脚附件 + 固定行距/车道 + 连不上换标签/旗）在 **65–111ms** 出图；5 题 `pages` **源网表逐脚电气分区 100% 精确相等、0 短接、未提及脚 0 混入、100% 横平竖直、0 跨网交叉、0 穿本体、0 压标题栏、位号 0 隐藏**。LDO T 树与 `dq` 变压器整流链亲看干净可读。相比之下 boardwise 辅助链 `draw compile` 虽 5 题 CLI `ok=True`，但 3/5（LDO、MCU、opto_common；flyback 由 2 个构造变体直接产出未走搜索、4.75s 但 grammar=15） 裸输入走 `topology search` 全局搜索兜底（3.2–13.7s），`delivery.ok=False (unverified)`，LDO/MCU S-22 仅 `3/10`、`10/26`，MCU 还有 7 处交叉。
2. **参考不能原样端给用户，有明确硬缺陷**：
   - **官方 `format validate` 严格线未过**：17/17 参考页 `ok=true, error=0, warning=1`（`COMPANION_MISSING`：SCH_PAGE 缺 `CANVAS`，官方提示编辑器用缺省画布配置）+ `info=1`（SOP 允许的 `REF_UNVERIFIABLE`）；LF 无 BOM、5 网格全过，但 **SOP 要求 `error=0, warning=0`**。
   - **S-16 电源/地旗纪律违项**：核心根线爱打电源/地 `NET` 网标（LDO 三个电源地网全有网标，`GND` 在 U1.1 打网标不挂旗、`VCC_5V` 无旗；MCU 左地打标签右地挂旗两词汇混用）；`dq` flyback 出 **90° 竖排网标 `SW`/`SRC`**（违 S-20 文字全水平）。
   - **核心识别绑库 `designator` 的 `U` 前缀**：`lcsc` 模式只把库位号 `U?` 当核心——变压器 `T1`（`T?`）漏核心放第二排，而库标 `U?` 的 `4N60` MOS 与 `220µF` 电容反被当核心，致 stock flyback 4 竖脚 S-22 失败（`40/44`）、块框间距仅 20 单位（S-02 目标 ≥100）。且**断线标签占比高**：纯物理铜（不借旗/标签合并）整网连通的网只有 LDO `1/3`、MCU `2/4`、opto_common `3/5`、opto_iso `2/6`、flyback `4/16`——它的干净部分来自「连不上/跨核心就换标签」，不是复杂铜布线能力。
- **参考 HTTP 局部编辑（`/api/edit/sch`）本批受阻未证**：`easyedatool serve` 在两次独立非保留端口（59577、60102，均不在系统 TCP 排除段内）以 `--exit-with-stdin --no-drc` 启动，**两次均 `exit=1`、stderr 原文 `Error: 拒绝访问。 (os error 5)`、stdout 为空、HTTP 未连通、未留进程**。时间读数按落盘证据区分：第一次（59577）2.233s 轮询未就绪，关闭 stdin 后于总寿命 **4.276s** 退出（完整落盘于 `metrics/c2_reference_edit_probes.json` 与 `logs/c2_serve_stderr.txt`）；第二次诊断（60102）在 6s 窗口内已自行退出（`exitedWithin6s=true`），其 `serveLifetimeS=0.127` 与端口 `60102` 当时仅打印到会话 stdout 未落 JSON（03 critic-b 指出落盘文件直接证明的是 os error 5/exit 1 而非 0.127 计时，本报告采纳修正；脚本 `.tmp_ref_calib/serve_diag.py` 可复跑，stderr 落盘 `logs/serve_diag2.err.txt`）。遵守权限拒绝纪律未绕过、未提权，残留 `easyedatool` 进程为 0；`caption` 与 `SchOp Move/Wire/Cut` 全部仍属 **`[U]` 未实测/未证**。
3. **顺带查出 boardwise 自身两处独立缺口（只复现、零 `src/` 改动，待岳批专项）**：
   - **`.esch2` 内部 T 接与 Gate-1 `audit-page` 口径不兼容**：参考同 `WIRE` 的横支线端点落在竖干线 `LINE` 内部中点，立创/参考 `check` 认连通，但 boardwise `audit-page` 在 MCU 上把 `C1.1..C4.1` 从 `VCC_3V3` 拆成 `NET1..NET4`（误报 `net-member-mismatch`）；`outside-sheet` 拿负 `y` 的 body/LINE 与正 `y` `sheet_box` 混比（LDO 16 条误报全是这 8 body + 8 LINE）；值字只认 `key="Value"` 不认参考 `key="Name"`；旗检查把 `valueVisible=False` 的 GND `Name` 当可见字算碰撞并报 `unknown-flag-class`（§4.3 最小复现）。
   - **辅助 `draw compile` 在 MCU 多接源未提及脚**：源未提及的 `U1.63`、`U1.64` 被拉线分别接到 `GND` 与 `VCC_3V3`（`LayoutPlan.segments` 实有导线 `[610,725→605,725]`、`[715,735→605,735]`），违 01 未提及脚不自动并入源网的合同。

## 1. 无污染边界与输入忠实性（对比 068D1c/068Q 教训）

- **授权与隔离**：隔离库 `.tmp_ref_calib/lib` 与 `EASYEDATOOL_LIB`，工作目录全在 `.tmp_ref_calib`，不碰全局库配置、不碰 `/test v4` 与真实工程、不碰岳的 5 个 `lceda-pro` 会话。岳原 5 个 GUI PID（`7204,12820,36304,37816,48884`）全批前后完全未变（`official_format_validate.json` `lcOriginalPidsUnchanged=true`）。
- **LCSC 限流与离线披露**：前 17 个 C 号拉取缓存成功，第 6 次拉 `C28233` 遇 LCSC **HTTP 403 限流后未再联网**。剩余两处离线解决：① `mcu` `C5`（`C0805`）用已缓存 `C15849`（**C0603 封装替代**，脚 1/2 一致、`value` 用源值覆盖，显式披露）；其余通用 `R0603`/`C0603` 用同封装同符号族 C 号（`C22936`/`C14858`）并由 `value` 覆盖源值；② `opto_iso` `J1/J2` 用自建 `sym="TERM2P_396_SELF"`（`ic=true`）+ 3.96mm 双焊盘封装（**披露**：自建脚放同一水平线左右，参考画成水平穿接盒形态，电气脚网与源完全一致）。
- **R/C/D 绝不误标核心**：`[[parts]]` 无 `ic` 键；R/C/D 库 `designator` 为 `R?/C?/D?` 自然为附件。`flyback` 另跑 `pages_dq_erc` 控制臂：只在隔离副本 `.tmp_ref_calib/lib_dq` 改 3 个符号 `designator`（`749118105` `T?→U?`、`4N60` `U?→Q?`、`220UF_25V-SMT` `U?→C?`），原生库不动，差分存 `metrics/flyback_dq_library_delta.json`；**stock 主臂与 `dq` 控制臂分开报**。
- **源网表不改、NC 不冒充**：显式 `[schematic] power/ground` 全名单（含 `HVDC/SEC_12V/PGND/SEC_GND`）确保旗标候选；`nets` 只写源声明脚网；源未声明 NC 故 **`nc` 一律不写**（未提及脚不画 ×、不混 NC）；`BOOT0_N→U1.12(PA0)` 源冲突原样保留；`[project] time` 固定，所有 TOML 二进制写 LF 无 BOM。分块按现有 `presentation.json` `islands` 映射（flyback 另测 `modules` 单块臂）。
- **测量尺可信性**：`scripts/ref_measure.py` 含 **3 项内存变异负控**（改期望单脚网、删最长线组、交换跨网期望脚；判据为含分区对称差的分歧标量严格增加或物理接线/S-22 下降），**17/17 臂 `NCok=True`**；并与参考 `check` 逐脚差异、`erc` 悬空对象数独立交叉一致（MCU 未提及 54 脚 = `erc` `CHECKFLOATPIN` 54 对象；flyback `build.py` 双方同抓 `SEC_12V/SW` 合并）。

## 2. C1 初稿对照实测

### 2.1 参考 `pages` 主臂（stock 库、开 ERC、`--no-pour`）

| 案例 | 页/件 | 精确电气网 | 分区精确/短接 | 未提及/混入 | S-22 通过 | 藏位号 | 电源地可见网标（无旗网） | 交叉/穿体/压标题栏 | 估计文字重叠 | 官方 E/W |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ldo | 1/4 | 3/3 | 是/0 | 0/0 | 10/10 | 0 | ['GND', 'VCC_3V3', 'VCC_5V']（无旗：['VCC_5V']） | 0/0/0 | 6 | 0/1 |
| mcu | 1/9 | 4/4 | 是/0 | 54/0 | 26/26 | 0 | ['GND', 'VCC_3V3']（无旗：无） | 0/0/0 | 12 | 0/1 |
| opto_common | 1/5 | 5/5 | 是/0 | 0/0 | 12/12 | 0 | ['GND']（无旗：无） | 0/0/0 | 0 | 0/1 |
| opto_iso | 1/6 | 6/6 | 是/0 | 0/0 | 14/14 | 0 | 无（无旗：无） | 0/0/0 | 0 | 0/1 |
| flyback | 1/19 | 16/16 | 是/0 | 2/0 | 40/44 | 0 | ['SEC_12V']（无旗：无） | 0/0/0 | 9 | 0/1 |

补充读数：
- **确定性**：`pages_erc` 与 `pages_nodrc` `.esch2` 在 5 题上逐字节相同（5/5 = `true`，`metrics/determinism_erc_on_off_bytes.json`）；17 臂非正交线段数全 0。
- **参考自报提示不拦截**：flyback stock `gen` 自报 `重叠 4`、`dq` `重叠 3`，仍 `exit=0` 落盘；`gen` 默认自报版面检查是提示性计数不改几何。
- **主代理亲看要点**（图链接均指参考自带软件渲染器 PNG，非立创宿主原生渲染）：
  - LDO [图](renders/ldo__pages_erc__ldo__pages_erc__render.png)：`VCC_3V3` T 树与输入 L 线干净，但左侧 `GND`/`VCC_3V3`/`VCC_5V` 三个蓝网标挤在 `1 ADJ(GND)`/`2 VOUT`/`3 VIN` 旁（重叠估计 6 处），`U1.1` 用 GND 网标不挂地旗。
  - MCU [图](renders/mcu__pages_erc__mcu__pages_erc__render.png)：去耦成排清楚，`BOOT0_N` 画在 `U1.12 PA0`；但左侧地脚 `GND` 蓝标签压脚号而右地脚挂旗，估计重叠 12 处全为网标压脚名/脚号。
  - `opto_iso` [图](renders/opto_iso__pages_erc__opto_iso__pages_erc__render.png)：`PGND`/`GND` 旗严格分开、S-16 全过、0 估计文字重叠；但 `J2` 组在左 `J1` 组在右（输入右输出左），且 `J1/J2` 因我们自建水平脚呈穿接盒形态。
  - `flyback` stock [图](renders/flyback__pages_erc__flyback__pages_erc__render.png)：`T1` 被放第二排，`SW` 标签跳读；`Q1` 值字 `4N60 (600V 4A NMOS)` 压线压 `SRC` 标，`PGND` 标贴 `C6` 值；块框净距 20 单位。
  - `flyback` `dq` 控制臂 [图](renders/flyback__pages_dq_erc__flyback__pages_dq_erc__render.png)：`T1` 居核心后 `T1.4→D3→SEC_12V` 整流链水平干净，S-22 升到 **44/44**、S-16 电源地 0 网标；但 Q1 竖脚出 2 个 90° 竖网标（S-20 违），估计文字重叠 11 处。

### 2.2 参考 `build.py` 对照

| 案例 | 分区精确（网数） | 短接 | check 差异/冲突 | S-22 | 无旗电源地网 | 估计文字重叠 | 标题栏侵入项 | ERC 超图框对象 | 官方 warning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ldo | 是（3/3） | 0 | 0 / 0 | 10/10 | ['GND', 'VCC_3V3', 'VCC_5V'] | 8 | 24 | 0 | 1 |
| mcu | 是（4/4） | 0 | 0 / 0 | 26/26 | ['GND', 'VCC_3V3'] | 19 | 48 | 0 | 1 |
| opto_common | 是（5/5） | 0 | 0 / 0 | 12/12 | ['GND', 'VCC_5V'] | 4 | 32 | 0 | 1 |
| opto_iso | 是（6/6） | 0 | 0 / 0 | 14/14 | ['GND', 'PGND', 'VCC_5V'] | 3 | 24 | 0 | 1 |
| flyback | 否（14/16） | 1 | 3 / 1 | 40/44 | ['HVDC', 'PGND', 'SEC_12V', 'SEC_GND'] | 22 | 64 | 18 | 1 |

`build.py` 是纯「一图全标签」核对模式：纯铜整网连通网仅 0–2 个；跳过图框版面检查，标题栏侵入统计 24–64 项；**flyback 在 `T1.3`（SW）与 `D3.1`（SEC_12V）之间把两组 `LINE`（`(580,-150)→(540,-150)` 与 `(600,-150)→(560,-150)`）在 `y=-150, x∈[560,580]` 共线重叠 20 单位造成铜线短接（`C11.1` 仅为 `check` 冲突条目点名脚）**（参考 `check` `rc=1`、冲突 1、差异 3 脚，我们的几何尺同步抓到）——`build.py` 绝不能作产品初稿链。

### 2.3 boardwise 辅助 `draw compile` 对照（`--page-box 0,0,1170,825`）

裸输入为 `exact_run` 原 `profiles.json`（含占位 `PWR-*` profile）；官方叠加配方臂复用跟踪 `docs/verification/pwr-vcc-profiles-1222/` 的 `merge_profiles` + `presentation_overlays.json` 深合。flyback 叠加臂与裸臂 `geometrySha256` 相同。

| 案例 | 臂 | compilerOk / hard / grammar | wired/declared（exact/scope） | 旗 / 标签 | S-22 有桩通过 | 交叉/弯/min_text_gap | 耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ldo | 裸输入 | True / 0 / 2 | 10/10（exact 10, scope 10） | 1 / 0 | 3/10（直贴标签 0） | 1.0 / 7.0 / 0.0 | 5.723s |
| ldo | 官方叠加配方 | True / 0 / 0 | 10/10（exact 10, scope 10） | 4 / 0 | 4/10（直贴标签 0） | 0.0 / 9.0 / 0.0 | 0.548s |
| mcu | 裸输入 | True / 0 / 1 | 26/26（exact 5, scope 26） | 1 / 0 | 10/26（直贴标签 0） | 7.0 / 16.0 / 0.0 | 13.723s |
| mcu | 官方叠加配方 | True / 0 / 0 | 26/26（exact 5, scope 26） | 12 / 0 | 17/26（直贴标签 0） | 1.0 / 21.0 / 0.0 | 2.317s |
| opto_common | 裸输入 | True / 0 / 1 | 12/12（exact 12, scope 12） | 1 / 6 | 2/6（直贴标签 6） | 0.0 / 5.0 / 0.0 | 3.189s |
| opto_common | 官方叠加配方 | True / 0 / 0 | 12/12（exact 12, scope 12） | 2 / 5 | 5/7（直贴标签 5） | 1.0 / 12.0 / 0.0 | 3.488s |
| opto_iso | 裸输入 | True / 0 / 0 | 14/14（exact 14, scope 14） | 6 / 0 | 14/14（直贴标签 0） | 0.0 / 4.0 / 5.0 | 0.209s |
| opto_iso | 官方叠加配方 | True / 0 / 0 | 14/14（exact 14, scope 14） | 6 / 0 | 14/14（直贴标签 0） | 0.0 / 4.0 / 5.0 | 0.222s |
| flyback | 裸输入 | True / 0 / 15 | 44/44（exact 44, scope 44） | 5 / 8 | 27/44（直贴标签 0） | 1.0 / 12.0 / 0.0 | 4.752s |
| flyback | 官方叠加配方 | True / 0 / 15 | 44/44（exact 44, scope 44） | 5 / 8 | 27/44（直贴标签 0） | 1.0 / 12.0 / 0.0 | 4.494s |

- **CLI `ok=True` 不等于交付或完整 Gate 1**：报告 `delivery.ok=False`（`status=unverified`、`visualReview=required`），LDO/MCU/opto_common/flyback 构造变体全败后走 `topology search`；flyback 裸/叠加均 **`grammar_count=15`、`min_text_gap=0`**，不过 `boardwise-draw` SKILL Gate 1 的文法与 S-21 要求。叠加配方把 LDO/MCU/光耦 `grammar` 降到 0、LDO 旗升到 4 个，但 `min_text_gap` 仍 0、预览绕线/布局仍乱。
- **`pin_audit` 精确解释**：声明脚子集 `scope_match` 五题全 100%；MCU `exact=5/26` 的原因已定位：实际 `VCC_3V3` 组 = 源 10 脚 + 未提及 `U1.64`，实际 `GND` 组 = 源 11 脚 + 未提及 `U1.63`（21 个源脚因组内多出这 1 个未提及脚而不满足 `act==exp`，其余 5 个信号网脚相等）；跨源网短接组数为 0，未提及脚被接线 **2/54**（参考为 **0/54**）。`pin_audit` 变异负控 `10→4`（`caught=true`）。
- **标签直贴脚非断线**：boardwise `labels` 锚点 `(x,y)` 与脚尖精确重合时，`readability._derive`（`readability.py:849-852`）认作连通并计 `wired`（注释「a label sitting on a pin tip」）。`opto_common` 有 6 个声明脚属标签直贴脚（0 短桩），S-22 因此只统计有导线段脚（分母 6），无「有脚无任何连接」项（5 题 `noneAtTip=0`）。
- **预览通道声明**：boardwise PNG 来自离线 `svgpreview` SVG 经纯 Python 光栅器 `scripts/svg_to_png.py`（5×7 点阵字按 Arial 字距排布）渲染，非原生符号图形、非宿主字锚/原生渲染，不作字宽像素判据。双方 C1 完整宿主三关均未做，全部记未证。


### 2.4 03 独立审查后的修正与新增视觉证据（critic-a 盲读 + critic-b 证伪复核，主代理已逐条复验）

- **独立性与盲读顺序可机器证明**：critic-a 在接触封存映射前写完 `stages/03-review/critic-a/visual-first-notes.md` 并计算 SHA-256 落 `blind-phase-receipt.json`；主代理独立重算当前文件 SHA-256 与凭据 `notesSha256` 完全一致（未改动），解封后对比另写在 `post-unblind-review.md`。critic-a 亲看完全部 10 张图（含局部放大）；critic-b 用自己独立编写的解析器对 17 臂 7 项字段重算与 `metrics/` **0 差异**，并自做断线注入（删最大线组 17/17 抓出、删单根 `LINE` 使精确网数下降 17/17 命中）证实物理连通检查非恒绿（我们的 NC1/NC3 扰动内存期望源网表证明比较器非恒绿；NC2 与 critic-b 断线实验证明几何检查非恒绿）。
- **【重大新实证】boardwise 标签「电气锚点」与「画出文字框 bbox」分离，机器判通 ≠ 人眼读对**：`opto_common` 的 `LayoutPlan.labels` 中，电气挂接点 `(x,y)` 贴在脚尖（故 `derive_netlist` 给 `wired=12/12, scope_match=12/12`），但预览画出的文字框 `bbox` 离 `(x,y)` 很远且中间没有引线：
  - `VCC_5V`：锚点 `(240,665)`，`bbox` 中心 `(116,665)`，**相距 124.0 单位**（文字框画在左侧远处）；
  - `SIG`：锚点 `(160,665)`，`bbox` 中心 `(213.2,665)`，**偏右 53.2 单位**（`bbox` 为 `[203.5, 660.5, 223, 669.5]`，critic-a 放大实测离相邻 `AN` 绿线头仅约 2px 而离自己锚点很远）；
  - 三条 `OPT_OUT` 标签偏移 12.5–35.5 单位。
  后果如 critic-a 盲读实证：**按图面文字框位置读图会把 `VCC_5V` 与 `SIG` 读对调、或把 `SIG` 读到 `AN` 线上**，尽管机器 `derive_netlist` 给满分 `scope_match`。这直接推翻了我先前只看锚点贴脚就开脱的「标签直贴脚无碍」表述——主代理先前判断有误，特此更正。同时按 SOP 界定：这是离线 `LayoutPlan`/`svgpreview` 自带的锚点与 `bbox` 分离事实；宿主 `draw plan/apply` 落地后标签文字的最终位置由落地路径决定，本批未落宿主，不直接等同于宿主原生渲染结果，但离线预览的「人眼读错网」缺陷成立。
- **离线预览无 pin 引线造成「脚体分离」观感**：boardwise `svgpreview` 只画本体框与孤立脚端灰方块、不画引脚引线，critic-a 在 `opto_iso` 预览（`S4_B`）实测灰方块离本体有 24–26px 白隙，绿线止于灰方块，视觉上像引脚没接在本体上（电气上 `LayoutPlan`/`derive_netlist` 是连通的，`S-22` 也是 `14/14`）。因此**预览页脚 `verdict Pass`（仅 `boardwise-readability/1` 子检查器）与 `S-22 14/14` 都不能当视觉可读性通过证据**。
- **通道不对称与盲读方法限制（如实披露）**：进盲读的 boardwise 图全部是**裸输入臂**（叠加改善臂未入盲读），用简化灰框预览；参考图是**原生立创库符号 + 自带软件渲染**。两者不是同一渲染/符号通道，比较只能说明「当前离线预览与输入下的图面可读性倾向」，不能替代同宿主原生渲染下的公平视觉对比。图上还保留了标题/页脚文字（参考含岛名、boardwise 页脚含 boardwise/Pass），通道与岛名未严格遮蔽——本批只证明了「先盲写并哈希再解封」的顺序独立，不冒充双盲试验。
- **参考软件渲染肉审 S-16 的局限（critic-a 自纠，主代理核实属实）**：参考自带渲染把**电源旗文字也画成蓝色字**，外观接近 `NET` 蓝网标——critic-a 盲读时曾把部分电源旗误归为网标，解封后用 `.esch2` 核对确认：flyback stock 的 `HVDC` 是 **3 旗 0 网标**（`fl3/lb0`），部分 `VCC_5V` 蓝字也是旗（`fl1/lb0`）。因此判 S-16 必须看 `.esch2` 对象类型（`Global Net Name` 旗组件 vs `valueVisible=True` 的 `NET` 属性），不能只看渲染颜色。本文 S-16 判定全部来自对象级 `sSpecSummary`，LDO 的 `GND/VCC_3V3/VCC_5V` 网标是真实 `valueVisible=True` 的 `NET` 属性（非旗误认）。另在 `opto_iso` 上 `GND` 旗 `valueVisible=False` 不印地名、`PGND` 旗印 `PGND` 名，两个地网标字不对称（P7 地处理一致性观察项）。
- **补充视觉判废/扣分项（主代理对照原图认可）**：
  - **flyback stock 的 P7.2 原副边布局穿插**：Q1 被摆在变压器 `T1` 右侧（副边侧），副边整流 `D3`/`C11` 摆在 `T1` 左侧（原边侧方向），原副边元件在能量流向上左右交错，且 `C11` 处有导线穿字——即使电气分区精确，拓扑阅读路径也不成立（不符 P7.2「原边开关与绕组、隔离边界、副边整流和输出应形成可追踪阅读路径」）。叠加 S-16 与文字重叠，stock flyback `pages` **视觉判废、不能直接交付**（`dq` 对照臂布局方向改善但仍有竖网标/重叠且非 stock 主臂）。
  - **MCU boardwise 裸预览新增问题**：除多接 `U1.63/64` 外，critic-a 亲见 GND 支线与 `U1.10(PC2)`/`U1.19(PA5)` 脚端间隙极小造成误接地观感、竖向总线穿过脚号列、`C5/R2/C4` 文字框挤叠。
  - **整体视觉闸结论**：参考 LDO 与 `opto_iso` 的电路连线干净可读性较好（`opto_iso` 有端子形态/排序与地标字不对称问题）；参考 MCU 与 flyback 未达视觉交付线；boardwise 辅助链离线预览 5 题全部未达到可直接端给用户标准。双方宿主原生三关均未做。
- **critic-b 其它口径修正已落实**：(a) 参考 `check` 的 `diff=0` 是「自家原理图↔自家 PCB 焊盘」自比一致，不等于外部源 `circuit.json` 核对；本文所有对外部源的结论均来自 `ref_measure` 对源 `circuit.json` 的逐脚比较（并由 critic-b 独立解析器复算一致）。(b) `metrics/official_and_bw_gate1_on_reference.json` 内的 `lcPidSetUnchanged` 因取 PID 子命令返回空串而是空串恒真，已在该 JSON 加 `pidComparisonValidityNote` 声明作废；有效 PID 证据为 `official_format_validate.json`（`lcOriginalPidsUnchanged=true`）与 `critic-b/final_compliance_check.json`（现场核对仍恰为 5 个原 PID）。(c) `c2_supplementary_probes.json` 中 `postInsertPartitionExactAgainstExtendedSource` 原为字面量 `null` 占位，已加说明；实际计算字段为 `postInsertPartitionExactWithC99Added: true`（critic-b 独立补算亦为 `true`）。

## 3. C2 修图对照实测

| 参考操作（离线隔离） | 案例与目标 | 目标件位姿动 | 未涉及件动 | 未涉及文字锚变 | 原线未变/原线数 | PCB 逐字节同 | 电气分区精确 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TOML 改 value 重 gen（不带 --schematic-only） | ldo R1 → 4.7k | 0 | 0 | 0 | 13/13 | False | 是 |
| TOML 改 value 重 gen（不带 --schematic-only） | flyback R3 → 100k 0.1% | 0 | 0 | 0 | 53/54 | False | 是 |
| TOML 改 value 重 gen --schematic-only | ldo R1 | 0 | 0 | 0 | 13/13 | **True** | 是（check 差异 0） |
| TOML 改 value 重 gen --schematic-only | flyback R3 | 0 | 0 | 0 | 53/54 | **True** | 是（check 差异 0） |
| 逆序 [[parts]] 全表重 gen | ldo | — | **2/4** | 2 | 11/13 | False | True |
| 逆序 [[parts]] 全表重 gen | mcu | — | **9/9** | 9 | 1/31 | False | True |
| 逆序 [[parts]] 全表重 gen | flyback | — | **19/19** | 19 | 0/54 | False | True |
| 表首插入新电容 C99 重 gen | ldo（组 ldo） | — | 1/4 | — | 12/13 | — | True（含 C99） |
| 表首插入新电容 C99 重 gen | flyback（组 power_stage） | — | 3/19 | — | 47/54 | — | True（含 C99） |

参考 C2 补充事实：
1. **`--schematic-only`（与 `--no-pour` 互斥，不可同传）改值最优**：回执「只写了原理图…沿用板子上的 Unique ID…PCB 没动」，`PCB1.epcb2` 逐字节不变、0 邻件动、原线全不动、`check` 差异 0。被改件 `R1` 因值串变长，位号与值整对左移 `9.2` 单位重新对齐（自身文字锚有动、邻件全零）。
2. **声明顺序敏感**：逆序 `[[parts]]` 使 LDO 动 2 件、MCU **9/9 全动（30/31 线变）**、flyback **19/19 全动（53/54 线全变）**——推翻早期小样可外推「与顺序无关」的概括。前插一颗电容扰动较小（LDO 1/4、flyback 3/19 旧件动，47/54 线保留）且带新件电气仍全对，但仍非「未涉及件零差分」。
3. **外部手改不保留（两次 `gen` 分开说）**：外部二进制改 `.esch2` 把 `R1` 位号移到 `[115.6,-693.5]` 后，`layout --save` 只写 `[parts]`/`[copper]`（无 `[sch]`）；**第一次无 layout.toml 的重 `gen`** 明确警告「上次生成以后，原理图…在外面（嘉立创里？）改过，这次照设计文件重写了；要留那些改动，从 git 里找回来对着改设计文件」，并把 `R1` 位号重置回 `[95.6,-698.5]`；**随后恢复 layout.toml 且把 `value` 改为 `4.7k` 的第二次 `gen`** 把位号锚点变为 `86.4`（`95.6→86.4` 是改值后位号+值对重对齐，不是手改回放）。`[sch]` 快照只由参考自家窗口会话写出。
- **参考 HTTP 局部编辑（`/api/edit/sch`）本批受阻未证**：`easyedatool serve` 在两次独立非保留端口（59577、60102，均不在系统 TCP 排除段内）以 `--exit-with-stdin --no-drc` 启动，**两次均 `exit=1`、stderr 原文 `Error: 拒绝访问。 (os error 5)`、stdout 为空、HTTP 未连通、未留进程**。时间读数按落盘证据区分：第一次（59577）2.233s 轮询未就绪，关闭 stdin 后于总寿命 **4.276s** 退出（完整落盘于 `metrics/c2_reference_edit_probes.json` 与 `logs/c2_serve_stderr.txt`）；第二次诊断（60102）在 6s 窗口内已自行退出（`exitedWithin6s=true`），其 `serveLifetimeS=0.127` 与端口 `60102` 当时仅打印到会话 stdout 未落 JSON（03 critic-b 指出落盘文件直接证明的是 os error 5/exit 1 而非 0.127 计时，本报告采纳修正；脚本 `.tmp_ref_calib/serve_diag.py` 可复跑，stderr 落盘 `logs/serve_diag2.err.txt`）。遵守权限拒绝纪律未绕过、未提权，残留 `easyedatool` 进程为 0；`caption` 与 `SchOp Move/Wire/Cut` 全部仍属 **`[U]` 未实测/未证**。
5. **参考 `hookup` 对拉取库件空转**：17 臂全部回「工程里没有元件库写了规则的芯片」（`draft` 件未 `lib assign` 规则），默认 `erc` 不查 `--pins`（开后多为库 `Pin Type` 元数据冲突）；`gen` 未路由 PCB，自动 DRC 的「没连上」是 PCB 飞线不是原理图问题。

boardwise `agent-adjusted` 离线局部修改（`move-propose --layout` → `edit plan --move --layout`）：
- 合法网格移动 `move-propose` 全出 v2 工作单（绑 5 哈希、`identity` 全 null）；非 5 网格 `dx=13` 在 propose 阶段 exit 5 拒（`the delta (13, 0) is not a multiple of the 5-unit grid`）。
- 两批共 **16 次合法移动到达 `edit plan --move --layout`**，结果 **16/16 全部 exit 5 具名拒绝（0 通过）**：① 边界线上有 `netflag`/`netlabel` 非组附着（拒绝重画丢失）；② 共享 junction 同时被重画与未重画线引用（LDO `junctions[1] at (240,595)`）；③ 目标位占用；④ after-proof 抓到会产生 `undeclared-junction` 与 `collinear-wire-overlap`（flyback `C11`）。守卫很稳不乱写坏图，但在编译器自产旗/标签图上离线直接 move 可用面极窄。
- `recompile-with-locks --layout` 出的 v2 单 `nextCommand` 仍是 `edit plan --move --layout`，`openQuestions` 明确离线 `layout-index` 计划 `edit apply` 拒执行；`PlanAttributeMove`（`core/changeplan.py:631`）是 apply 时解析宿主 id 的 `sch.move_attribute` 动词，无离线 LayoutPlan 改字 CLI。活页 `--evidence` 主链本批未授权未测（未证）。

## 4. C3 审查后的修改对照实测

- **图面忠实度类 finding 离线闭环已证**：flyback `build.py` 短接 `SEC_12V/SW`（finding 检出）→ 判定为画法问题不改源 → 切 `pages` 重生成 → 复跑 `check`：冲突 `1→0`、逐脚差异 `3→0`，独立几何尺 `14/16→16/16`、全局分区 `false→true`（`metrics/c3_review_modification_baseline.json`）。但这是**整页换模式重生成**，不是局部定点修线；残余含参考 ERC 报出的单引脚导线 `GATE/VFB_NF`（源单脚信号网各仅 1 脚）与源未提及脚 `T1.2/T1.5` 悬空（未打 NC 冒充）；此外按 S-17 口径统计的单处可见网标 `singleLabelNetNames` 在 flyback stock 上精确为 `["GATE","SEC_12V","VFB_NF"]`（之前漏写 `SEC_12V`，03 审查修正；LDO 为 `["GND","VCC_3V3","VCC_5V"]`、opto_common 为 `["GND","SIG"]`，MCU 与 opto_iso 为空）。真机重载未做。
- **源设计问题类必须人审**：`mcu` `BOOT0_N` 接 `U1.12(PA0)`（`PB8-BOOT0` 在 pin 60）属源电路问题——参考默认 `erc` 只报 54 个未提及脚悬空，**未识别脚功能冲突**；`opto_common` 两侧共 `GND` 也不报隔离（boardwise 光耦共地审查盲区在 `docs/handoff.md` 同样披露未修）。按总纲 §3.3 只出修改提案待设计者/岳确认，本批未改源。

### 4.3 附带发现：boardwise `audit-page` 审参考 `.esch2` 的三类口径问题（最小复现，未改 `src/`）

- `grid-audit` 17/17 页 `offGrid=0`（全在 5 网格）。
- **内部 T 接漏并（最小 2 线段复现）**：`mcu` `P1.esch2` 同一 `lineGroup`（前缀 `aa9044d4`）内，竖干线 `L1=(165,-575)-(165,-395)` 与 `C1.1` 横支线 `L2=(165,-555)-(135,-555)`（`C1` 在 `(120,-555)` rot 180，pin1 在 `(135,-555)`）。`L2` 端点落在 `L1` 内部中点，立创/参考 `check` 判连通、我们的 `ref_measure` 判 `VCC_3V3` 10/10 全通；`audit-page` 却把 `C1.1/C2.1/C3.1/C4.1` 拆成 `NET1..NET4` 并报 `VCC_3V3` `net-member-mismatch`（缺这 4 脚）。而 `LayoutPlan` 层 `readability._derive` 用 `_segment_links` 认顶点在其它线上的 T 接——**漏在 `.esch2` 解析层而非 `LayoutPlan` 层**。
- **坐标与文字口径**：`eprj3gen.py:1952` 组件锚点用 `-inst.y` 转正值，但 `:1935–1962` 的 `bodies`/`wires_raw` 保留负 `y` 直接与 `(0,0,1170,825)` 比——LDO 16 条 `outside-sheet` 全为 `{'body':8,'LINE':8}` 误报（亲看全在页左上、参考自报出图框 0）。`eprj3gen.py:1079` 只认 `key in ("Designator","Value")` 漏参考 `Name` 值字；旗检查把 `valueVisible=False` 的 GND `Name` 当可见字导致 `GND` 字撞位号误报，`unknown-flag-class` 全 skipped。可见网标 `label:...` 的 `text-over-wire` 则属实（如 LDO `GND` 标签框下缘 `-690` 贴到下一横线 `-690`）。
- **处置**：§0.3 前两步（核对契约源码行号 + 最小 2 线段复现与三方回执）已齐，零 `src/` 改动；是否批第 ③ 步窄域引擎批（或在适配层把内部 T 干线在 T 点切分为共享端点线段）请岳裁定。

## 5. T11「已追平 / 未达 / 未证」矩阵（按 C1 / C2 / C3）

已追平 = 声明范围内实测达到该项（不等于整页三关验收）；未达 = 实测有明确违项/差距；未证 = 未做真机/未闭环/环境受阻，未知不等于通过。

| 阶段 | 能力项 | 参考 `easyedatool` | boardwise（`7dac708`） | 结论 |
| --- | --- | --- | --- | --- |
| C1 | 直通初稿速度与确定性 | `pages` 65–111ms，固定 `time` 字节确定，无搜索 | 0.21–13.7s，3/5 裸输入（LDO/MCU/opto_common）走 topology search（flyback 2 变体构造产出但 grammar=15） | 参考窄域内已追平且更快更稳 |
| C1 | 电气逐脚忠实 + 未提及 0 混入 | 5/5 100% 精确、0 短接、混入 0 | `scope_match` 100%，但 MCU 混入 `U1.63/64` 2 脚 | 参考已追平；辅助链未达 01 未提及合同 |
| C1 | 官方 `format validate` 0E/0W | 全 `ok=true, 0E/1W`（缺 `CANVAS`），严格 0W 未过 | 本批未用 `.eprj3` 链出 5 题跑 validate | 参考严格线未达；boardwise 本批未证 |
| C1 | 正交/交叉/穿体/标题栏 | `pages` 全过（0/0/0） | 交叉 0–7（MCU 7）、LDO 绕线 excess 60 | 参考 `pages` 已追平；辅助链未全达 |
| C1 | S-22 脚尖直出 | stock 除 flyback 40/44 外全满；`dq` flyback 44/44 | LDO 3/10、MCU 10/26、opto_common 2/6（有桩脚口径；全声明脚口径 2/12，另 6 脚标签直贴脚；参考 12/12 全有桩）、opto_iso 14/14、flyback 27/44 | 参考窄域内接近追平；辅助链明显未达 |
| C1 | S-16 电源地全旗 / S-17 标签成对 | stock 核心根线打电源地网标（LDO 3 网全有标）；仅 `opto_iso`/`dq` 干净 | 裸输入缺 VCC 旗 profile 退化；叠加 LDO 4 旗 0 标但布局乱 | 参考 stock 未达 S-16；辅助链裸输入未达 |
| C1 | S-20 文字水平锚位 / S-21 不藏不撞 | 位号 0 藏；默认锚位比例低、`dq` 2 个竖网标、有碰撞 | `min_text_gap=0` 多题；flyback 字贴字 | 不藏位号双方达；S-20/S-21 双方均未稳定达 |
| C1 | 原生库符号图形 | 真库绕组/光耦图/二极管方向齐全 | 离线预览灰框非原生图元 | 参考离线原生图形优于灰框（落宿主另验） |
| C1 | 核心语义可控（非 `U` 核心） | `lcsc` 只认库 `U` 前缀；自建 `ic` 符号只画矩形 | 语义 `core` 输入显式，几何执行受限 | 参考 `lcsc` 核心合同未达 |
| C1 | 完整三关（重载 Protel2 + 原生 PNG） | 未做宿主加载/重载/Protel2/原生图 | 未落宿主，`delivery.ok=False` | **双方均未证** |
| C2 | 纯改值零扰动保 PCB | `--schematic-only` 实测零邻件扰动、原线不动、PCB 逐字节同 | 值改合同在册，本批离线链未含、活页未重验 | 参考离线已证优；boardwise 本批活页未证 |
| C2 | 局部移件可用且守卫 | `serve` 受阻 Move 未证；外部手改不保留 | 守卫严但离线 0/16 通过，活页未测 | 参考 Move 未证/手改保留未达；辅助离线极窄 |
| C2 | 文字独立挪位 | `caption` 合同在册，`serve` 受阻 `[U]` | `PlanAttributeMove` 在册（活页 apply 动词），离线无 CLI | 双方本批均未证 |
| C2 | 加件/改表零差分与回放防冲 | 插电容部分旧件动（非零差分）；外部改文件告警覆盖 | 画法快照回放对账未实现（Phase 2） | 参考未达零差分；boardwise 回放未证 |
| C3 | 图面 finding→修→复验消除 | 检出准；靠换 `pages` 整页重生成消除（非定点） | 规则/修图资产在册，本批未跑活页闭环 | 参考离线重生成式复验有效；定点真机双方未证 |
| C3 | 源设计问题（脚冲突/隔离）拦截 | `BOOT0_N` 冲突与共地光耦默认 ERC 均不报 | 共地盲区未修，`BOOT0_N` 专项未验 | 双方自动检出均未达/未证；人审纪律待产品化 |
| C3 | 修改后三关与持久化 | 未做 | 未做 | **双方均未证** |

## 6. C1 初稿主路线选项（请岳选单一主路进 Phase 1）

- **R-B：参考工具作可选 C1 初稿通道 + boardwise 判断/核对/精修层**。优点是唯一实测 ~0.1s 用真库原生符号出 100% 电气精确、正交干净底稿的通道，最贴 `product-boundary.md`「外部做通道、我们做判断层」，零 `drawcompiler` 改动。**硬前提**：① Agent 01 显式定核心而非靠库 `U?`（需实测参考别名/`ic` 映射或批准受控库元数据适配）；② 在 `.eprj3` 离线后处理或受守卫精修阶段把电源地网标改旗、竖网标改水平（参考 TOML 无关闭开关）；③ 解决 `CANVAS` 缺失（用 `eprj3gen` 现有序列化补齐）与内部 T 接兼容（获批的解析最小兼容批，或适配层 T 点切分线段），拿到官方 `0E/0W`；④ 闭源 exe 不分发不打包、未配置具名 `draft-source-not-configured`、库用本地已审缓存防 LCSC 限流与 `draft` 空壳规则；⑤ Phase 1 在隔离新生成测试工程跑通「宿主加载→保存→关闭磁盘重载→Protel2→宿主原生 PNG」三关（重点验参考旗 `Name` 坐标原生渲染不漂移）。
- **R-C：自研极窄非搜索初稿构造器挂 `.eprj3` 链**。用实测 `SymbolProfile` + 显式 `core/owner/group` 纯函数行/列轨道一次构造，超域具名 `abstain`，由 `eprj3gen` 落盘（自带 `CANVAS`），原生满足 S-16/S-20 不背参考适配债、无闭源/限流风险；**前提**是岳按 §0.3 与总纲 §2.3 特批窄域引擎立项（点名 `product-boundary.md` 授权），工作量高于 R-B 适配但完全自主可控。
- **R-A（`reference-replay`）**：需已有参考页才能回放，不能从源网表白纸生成，不单独作 C1 主路。
- **主代理倾向**：想最快补起常规模块初稿选 **R-B**（限 2–4 题先过 Phase 1 隔离真机三关，接受并把上述 5 条适配条件写死）；更看重长期零闭源、原生全合岳规格选 **R-C** 窄域特批。两者都不碰通用编译器扩充。

## 7. 未做/未验收清单（严禁引用为通过）与请岳裁定事项

未做项：① 双方宿主「写入→保存→关闭磁盘重载→Protel2→原生 PNG + `draw lint`」全部未做（未验收）；② 参考 `serve` `caption`/`SchOp` 受阻未测 `[U]`；③ 参考窗口内 `[sch]` 回放未证；④ boardwise 活页 `agent-adjusted --evidence` 与 `PlanAttributeMove` 活页改字未测（无活页授权）；⑤ C3 真机 `Finding→edit plan→apply→重载→原规则消除→findings diff` 未做。

请岳裁定：
1. **C1 主路线**：选 **R-B** 还是 **R-C** 作 Phase 1 单一主路；若选 R-B，同时裁定 `.esch2` 内部 T 接与 `CANVAS` 规范化走获批的 `parsers`/`eprj3gen` 兼容批还是适配层转换。
2. **`test_618` 既有 3 条合同红**（`not-replayable` 下 1 条 status 钉 + 2 条 P43 旧几何钉，当前 3 failed / 2 passed，`test_620a` 已 2/2 绿，本批未改断言）：继续挂账还是另批重立 P43 合同。
3. **push 授权**：本地 `main` 含未推总纲提交 `7dac708`（ahead 1），本批再交 1 个本地提交后仍不 push，请岳明确是否批准推送 `origin/main`。
