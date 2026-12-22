# V4 真机实测电源旗 profile：`PWR-VCC_5V` / `PWR-VCC_3V3`（2026-12-22 夜）

> 触发：岳裁定 V4 真机测试工程为 `test v4`（`doc.list` 报 `/test v4`；`test`/`test2` 为 V3 老工程），并授权「自己随便开页去测吧，或者新建一个board」实测电源旗 profile。
> 全程在 V4 宿主（立创 EDA 专业版 **4.1.123**）的 `/test v4` 内自建校准页实测；未碰任何真实工程或禁地工程；未 push；未改编译器（`drawcompiler.py` 零改动）。

## 1. 产物清单（本目录全部跟踪文件）

| 文件 | 作用 |
| --- | --- |
| [pwr_vcc_measured_profiles.json](pwr_vcc_measured_profiles.json) | 两个 V4 真机实测电源旗 `SymbolProfile`（`symbolRef` = `PWR-VCC_5V`、`PWR-VCC_3V3`） |
| [merge_profiles.py](merge_profiles.py) | 纯函数显式合并助手 `merge_profiles(base_doc, pack_doc=None, *, overwrite=False)`：不原地改输入、幂等、同 `symbolRef` 冲突默认拒覆盖 |
| [presentation_overlays.json](presentation_overlays.json) | LDO / MCU / 光耦配套的最小上游 `PresentationSpec` overlay（只用已有字段，无坐标/位姿锁，不改网表） |
| [verify_profiles.py](verify_profiles.py) | 可重跑的纯离线验证脚本（复用 068D 生产尺 `drawcompiler.compile` + `readability.check(..., grammar_checker=drawcompiler.check_grammar)`，不碰 bridge） |
| [verification_results.json](verification_results.json) | 实测结果矩阵（不含耗时，重跑字节稳定） |
| `tests/test_pwr_vcc_profiles_1222.py` | 聚焦回归测试（核心 schema/几何/合并测试不依赖本地 `evidence/`；含光耦离线编译因果测试） |

## 2. 真机校准页与身份核对（R1–R3）

- 焦点工程：`doc.list` 报 `name="/test v4"`、`friendlyName="test v4"`、`projectUuid="1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b"`（每次写前复核 uuid 一致）。
- 校准页：新建 `bw_flag_cal`（`pageUuid="e8516dcaf2bf1d34"`，挂在 `Schematic2` `e5fda5bc45dc38c8` 下，图幅 A4 `pageBox=[0,0,1170,825]`）。
- daemon：重启为**纯默认写策略** `DEFAULT_WRITE_PROJECTS={"test v4"}`（仅在子进程环境移除 `BOARDWISE_WRITE_PROJECTS`，未改用户级持久环境变量），验证新默认白名单下可直接写 `/test v4`。
- 页面保留未删（作为可复查的校准现场）；本地已执行 `sch.doc.save`（宿主回 `hostAnswer=True`、`savedVerified=False`、`stateReadback=unavailable`，随后 `sys.get_project_file` 导出与解析成功，确认数据已在工程导出中可读）。

## 3. 真机落旗实测方法与读数（与 `draw apply` 落旗路径完全一致）

### 3.1 先确认 `draw apply` 实际发什么落旗动作

读源码确认（`cli.py:19748–19788`）：
- **地旗**：查库找 `Ground-<net>` 器件走 by-symbol（`sch.place_component`），失败回落 `sch.place_power(kind=Ground)`。
- **非地电源轨旗**（`flag.kind != Ground`）：固定走 **`sch.place_power`**，参数为 `{"kind": flag.kind, "net": flag.net, "x", "y", "rotation": int(editor_pose(flag.rotation, False)[0]), "mirror": False, "pageUuid"}`。

对本题两网：
- `power_flag_kind("VCC_5V")` / `power_flag_kind("VCC_3V3")` 均返回 `""`（名字正则不认下划线电压写法），由 `PWR-` 前缀判得 **`kind="Power"`**（`drawapply.flag_kind("VCC_5V", "PWR-VCC_5V") == "Power"`，`VCC_3V3` 同）。
- `plan rotation = 0`（rail 朝上挂）经 `editor_pose` 仍为编辑器 `rotation=0`；`plan rotation = 180` 对应 `rotation=180`。

### 3.2 放置与回读

通过 `sch.place_power` 在 `(210,130)`（rot 0）、`(490,500)`（rot 180）放 `VCC_5V`，在 `(210,350)`（rot 0）、`(490,350)`（rot 180）放 `VCC_3V3`，`mirror=False`。四枚均 `landed=True`、`readback.verified=True`（坐标 0 偏差、网名一致）。

**宿主符号事实（重要，不能凭名字猜）**：
- 四个落点全部解析到宿主的同一个通用电源旗符号 **`Power-5V`**：
  - `symbolUuid = "a7e66288f8b095b4"`、`Symbol.name = "Power-5V"`
  - `deviceUuid = "7420e39dc0cef7f7"`、`libraryUuid = "0819f05c4eef4c71ace90d822a990e87"`
- 网名正确由 `Name` / `Net` / `Global Net Name` 携带并显示（PNG 渲染亲眼看：分别清晰写着 `VCC_5V`、`VCC_3V3`，不是「5V」）。
- **这不是替身克隆，而是宿主原生机制**：`sch.place_power` 按 `kind` 挑符号（`kind='Power'` → `Power-5V`；正如 `kind='Ground'` 恒落 `Ground-GND`）。交叉证据：该测试工程原有页面 `P10` 上的电源旗 `VBUS_FUSED` 在解析器 `flag_facts` 里同样挂着 `Power-5V`（`symbolUuid a7e66288f8b095b4`），各电源轨靠旗上 `Global Net Name` 区分。

### 3.3 连接点（pin）与电学验证（可证伪检查，非目测）

1. `sch.component_pins` 实测四枚旗的 pin：
   - `rot=0`：`PinNumber="1"`、`X/Y` 精确等于放置原点 `(210,130)` / `(210,350)`、`Rotation=270`、`PinLength=5`（子 pin primitiveId 后缀 `-e11`）；
   - `rot=180`：`PinNumber="1"`、`X/Y` 精确等于 `(490,500)` / `(490,350)`、`Rotation=90`、`PinLength=5`。
   - 注：`sch.geometry` 的顶层 `pins` 列表不含旗的子 pin（返回 0 条），必须用 `sch.component_pins` 或 pin 子 id 查。
2. **电学连接实验**（在 `(210,350)` 旗上验证）：
   - 从原点 `(210,350)` 拉一根 20 单位导线到 `(210,330)`（`primitiveId=930ac01bf8de0b57`）；
   - 对照导线放在右侧 30 单位外 `(240,350)-(240,330)`（`primitiveId=597df3b957c34345`）；
   - `sch.doc.save` 后导出 live 工程并用 boardwise 生产解析器解析 `ProjectModel`：
     - `wire_nets[(pageUuid, 导线A)] = ('VCC_3V3',)` —— **起点落在放置原点的导线电学并入了 `VCC_3V3` 网**；
     - `wire_nets[(pageUuid, 导线B)] = ('NET63',)` —— **未碰旗的对照线保持独立网**（反例成立）；
   - 注：直接读 `sch.geometry` 线的 `state.Net` 或 `sch.list_attributes` 的 `NET` 在保存前后仍显示空字符串（宿主未给线属性填名），而 `sch.netlist`（`getNetlistFile`）返回的是工程另一板级对象（含 `F501` 等）的 50 KB 网表（坑 30 工程级口径），均不能当本页判据；`ProjectModel.wire_nets` / `flag_facts` 才是本页可靠判据。
3. **解析器 `flag_facts` 核对**：本页恰好识别出 **4 条** `kind="flag"`、`class="power"` 的旗证据（4 个 `instanceId` 与放置 uuid 一一对应），`net` 分别为 `VCC_5V`（2 条）与 `VCC_3V3`（2 条），坐标、rotation 与放置一致。

## 4. `body` 包络与文字锚的实测推导（为什么 `pins` 必须是 `[]`）

### 4.1 旗身 `body`

`sch.geometry` 的 `bboxes`（host per-primitive bbox，与 `sch.place_power` 的 `y` 同一 **y-up** 坐标系；源文件 `COMPONENT` 存的是 `y = -Y`）：

| 样本 | 原点 `(X, Y)` | editor `rotation` | 宿主实测 `bboxes` | 相对原点偏移（y-up） |
| --- | --- | --- | --- | --- |
| `VCC_5V` rot 0（`088a648025c7cdd4`） | `(210,130)` | 0 | `[204.5, 134.5, 215.5, 140.5]` | `x∈[-5.5,+5.5], y∈[+4.5,+10.5]` |
| `VCC_5V` rot 180（`a5995c3642f237de`） | `(490,500)` | 180 | `[484.5, 489.5, 495.5, 495.5]` | `x∈[-5.5,+5.5], y∈[-10.5,-4.5]` |
| `VCC_3V3` rot 0（`0504fcaa6d5fd2ac`） | `(210,350)` | 0 | `[204.5, 354.5, 215.5, 360.5]` | `x∈[-5.5,+5.5], y∈[+4.5,+10.5]` |
| `VCC_3V3` rot 180（`d0d4e95a5cb3d4d0`） | `(490,350)` | 180 | `[484.5, 339.5, 495.5, 345.5]` | `x∈[-5.5,+5.5], y∈[-10.5,-4.5]` |

- `bboxes` 框住的是旗面横杠（距原点 4.5 起、到 10.5）；原点 `0` 到 `4.5` 之间是 `PinLength=5` 的连接引线段。
- profile 按 053B 无脚旗约定记录「从连接点出发含引线的包络」：**`body = [-5.5, 0.0, 5.5, 10.5]`**。
- 与编译器尺自洽核对：`flag_glyph_box`（rail 族 `FLAG_GLYPH_ROTATION_OFFSETS=0`）在 `rotation=0` 给 `[X-5.5, Y, X+5.5, Y+10.5]`、在 `rotation=180` 给 `[X-5.5, Y-10.5, X+5.5, Y]`，均完整包住上述实测横杠 bbox 与引线段。
- **保持 `pins: []`**：`symbolprofile.flag_glyph_box` 对 `len(profile.pins)==1` 会改走 `_native_one_pin_flag_box` 分支（按 `tip` 而非原点 fold）；而本符号 pin tip 就在原点，现有旗 profile（`PWR-HVDC`/`PWR-SEC_12V` 等）一律用 `pins=[]` 走无脚旗约定，保持一致。

### 4.2 `Name` 文本实测包络（记入 `notes`，不改 `texts` 键）

用 `bboxIds` 传 `Name` 的 `ATTR` primitive id 实测：

| 姿态 / 网名 | `Name` bbox（页面坐标） | 相对原点 `(X,Y)` | 对齐方式 |
| --- | --- | --- | --- |
| rot 0 `VCC_5V`（原点 210,130） | `[196.3828125, 140, 223.6171875, 148]` | `x∈[-13.617,+13.617], y∈[+10,+18]` | `CENTER_BOTTOM` |
| rot 180 `VCC_5V`（原点 490,500） | `[476.3828125, 482, 503.6171875, 490]` | `x∈[-13.617,+13.617], y∈[-18,-10]` | `CENTER_TOP` |
| rot 0 `VCC_3V3`（原点 210,350） | `[194.436279296875, 360, 225.563720703125, 368]` | `x∈[-15.564,+15.564], y∈[+10,+18]` | `CENTER_BOTTOM` |
| rot 180 `VCC_3V3`（原点 490,350） | `[474.436279296875, 332, 505.563720703125, 340]` | `x∈[-15.564,+15.564], y∈[-18,-10]` | `CENTER_TOP` |

两种姿态下文字均正立，位于横杠外侧；`Global Net Name` 的 `bboxes` 返回零框（宿主只把 `Name` 属性作为可见渲染框），profile 不写 `texts` 键以维持与现有 rail profile 一致的编译器文字预留行为，实测文字尺寸已完整写入 `notes`。

## 5. 标题栏 keepout 合规与中途纠偏（视觉闸立功）

- 首次试放把一枚 `VCC_5V`（rot 180）放在 `(490,130)`，渲染 PNG 亲眼目检发现**落进了标题栏区域**（经只读 `draw preflight` 读得该页真实 `keepouts = [[460, 10, 1160, 190]]`）。
- 处置：用 `sch.delete_primitives` 传 `{"pageUuid": PAGE_UUID, "primitiveIds": ["1baab0bd7981fb54"]}` **单件精确删除**（第一次脚本误取 `params[0]="pageUuid"` 导致 `deleted=[]` 零删除，已当场修正），在远离禁地的 `(490,500)` 重放。
- 最终页 `draw preflight`：**`ok=True`、`exit 0`、`pageBox=[0,0,1170,825]`、`keepouts=[[460,10,1160,190]]`、`problems=[]`**；4 枚旗连同 `Name` 文字框全部严格在 keepout 外（左列文字最大 X 223.6 < 460；其余旗最低文字 Y 分别 332、482 > 190）。
- **保密与证据边界（R4b）**：该测试工程标题栏自带场景名称字样，因此**原生渲染 PNG 与导出的 `.epro2` 一律只保留在本地 `.tmp_pwrcal_1222/`（gitignored），不 commit、不在文档正文写出场景名**；本报告与 profile 只写机器读数、uuid 与几何数值。

## 6. 离线闭合验证结果（显式上游声明 + 实测 profile，编译器零改动）

### 6.1 复验口径

- 输入：`evidence/sch-parity-1220/modules/exact_run/inputs/{ldo,mcu,opto}/`（原 `evidence/` 文件未改动，合并库只写 `.tmp_pwrcal_1222/merged_profiles/`）。
- 生产尺：`CompileBudget(page_box=(0,0,1170,825), time_budget_s=15.0)`，`drawcompiler.compile` 取首候选后跑 `readability.derive_netlist` 与 `readability.check(..., grammar_checker=drawcompiler.check_grammar, page_box=PAGE)`。
- `merge_profiles` 合并：在各自原 `profiles.json` 上追加 `PWR-VCC_5V` 与 `PWR-VCC_3V3` 两条实测 profile（原库 8 条 → 合并库 10 条）。

### 6.2 结果矩阵（全部数字来自 `verification_results.json`）

| 题目与跑法 | 上游 overlay（在合并实测库之上） | `compiler_ok` / 候选数 | `ok` / `hard` | `grammar` | `flags` / `labels` | 连通 `scope` / `exact` | `flag_kind` 异常 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **LDO** 基线（原库原规格） | 无 | True / 1 | True / 0 | **2** | 1 / 0 | 10/10 / 10 | 0 |
| **LDO** 只补库（原规格不动） | 无 | **False / 0** | — | — | — | — | — |
| **LDO** 补库 + overlay | `textPlacement="native-attr"`、`sidePreferences.output="bottom"` | True / 2 | **True / 0** | **0** | **4 / 0**（2×`PWR-VCC_3V3` + 1×`PWR-VCC_5V` + 1×`PWR-GND`） | **10/10 / 10** | 0 |
| **MCU** 基线（原库原规格） | 无 | True / 1 | True / 0 | **1** | 1 / 0 | 26/26 / 5 | 0 |
| **MCU** 只补库（原规格不动） | 无 | **False / 0** | — | — | — | — | — |
| **MCU** 补库 + overlay | `textPlacement="native-attr"` | True / 1 | **True / 0** | **0** | **12 / 0**（11×`PWR-VCC_3V3` + 1×`PWR-GND`） | **26/26 / 5** | 0 |
| **光耦默认** 基线 | 无 | True / 1 | True / 0 | **1** | 1 / 6 | 12/12 / 12 | 0 |
| **光耦默认** 只补库（零规格改动） | 无 | True / 1 | **True / 0** | **0** | **2 / 5** | **12/12 / 12** | 0 |
| **光耦三字段** 基线 | （基线三字段本身） | True / 3 | True / 0 | **1** | 1 / 2 | 12/12 / 12 | 0 |
| **光耦三字段** 只补库 | 无额外 overlay（保持三字段） | True / 3 | **True / 0** | **0** | **2 / 1** | **12/12 / 12** | 0 |

注：MCU `exact=5` 而 `scope=26/26` 沿用 068D 口径——`role_siblings` 自动补 `U1.63`/`U1.64` 等网组成员使 `group_of` 超出 `declared` 集合，`(act & declared) == exp`（scope 尺）为 26/26；LDO 与光耦连 `exact` 都是满分。

### 6.3 LDO / MCU 只补库为何 0 候选，overlay 为什么这样写（根因清楚，未改编译器）

1. **MCU**：补 `PWR-VCC_3V3` 后编译器要给电源轨挂旗，暴露 `C1.2` 值文本 `'100nF'`（`[350,550]–[370.266,560]`）包住引脚尖，导致 `GND` 旗引线无处可放；编译器 `GrammarFailure.action` 原文即建议 `use textPlacement: native-attr to let the compiler find space for this part's text`。加 `native-attr` 后即全绿。
2. **LDO**：先加 `native-attr` 时仍在 `U1.2`（左侧 `VOUT` 脚）报旗引线四面放不下。
   - 查 LDO 的 `AMS1117-3.3` profile（**2026-12-05 在 `test v4` 真机实测 LCSC C2891839 得来，非合成假 profile**）：pin 1 `ADJ(GND)`、pin 2 `VOUT`、pin 3 `VIN` **三脚全在左侧 `x=-60`、纵向节距仅 10 单位**（`y=+10, 0, -10`），pin 4 `VOUT` 在右侧 `x=+50`。这正是坑表 `docs/pits.md` **坑 33**（真机 AMS1117 单侧出脚族）记录的符号几何事实。
   - 同时 `VCC_3V3` 网含 `U1.2`（左）与 `U1.4`（右），两 pin 相距 110 单位隔本体，硬写 `flagShareGroups` 把它们塞同旗被合法路由尺拒（正确拒绝）；`railClustering` 单独加也与长值文本/左列引脚走廊冲突（两轮上游扫参 24 组无候选后按停止纪律停手）。
   - 采用坑 33 明载的官方上游出路：`sidePreferences.output` 从 `"right"` 改为与符号几何相容的 **`"bottom"`**（坑 33 原文：它是「哪一侧放输出支路」，不是「输出在下方」，不改网表、不碰 `circuit.json`），叠加 `native-attr`（`textPlacement`），一次在原 15s 预算内拿到 `grammar=0`、`exact=10/10`、`flags=4` 的干净候选（`geometrySha256=890f84abee51a8d9fbaac9530c46b793de1deebe055dc15f930048f459ce3d48`）。

## 7. 测试与独立变异验证

- 新增 `tests/test_pwr_vcc_profiles_1222.py`：**6 passed**（本机 6 项全跑、0 skip；缺本地 `evidence` 的环境只会 skip 最后一条光耦编译用例，其余 5 项恒跑）。
- 主代理独立变异（备份→改→核 SHA 变→跑 pytest→`Copy-Item`/`shutil` 还原→核 SHA-256 一致）：
  1. `pack_mA_body`：把 `PWR-VCC_5V` 的 `body` 改成 `[-2,0,2,3]` → **`3 failed, 3 passed`**（schema、`flag_glyph_box` 包络、合并守卫测试红）；
  2. `pack_mB_drop5v`：从 profile 包删掉 `PWR-VCC_5V` 条目 → **`4 failed, 2 passed`**（含 `test_opto_measured_profile_causally_closes_grammar_and_places_flag` 变红，证明光耦 `grammar` 归零与 `VCC_5V` 上旗确由实测 profile 因果闭合，非恒绿测试）。
- 本次会话前段还为真机暴露的 daemon V4 `sys.identity` bug 单独成批修复并提交：
  - 现象：V4 `sys.identity` 的 `activeDocument.project` 只带 `parentProjectUuid`、无名字，旧 `_verified_identity` 返回 `("", uuid)` 并把 `window.project_name` 清成 `""`，导致默认写白名单 `{"test v4"}` 无法命中名字而拒写（本次首次建页被它拦截、零写入）。
  - 修复：`_verified_identity` 在 `consistent is True` 且 uuid 一致（或一侧无 uuid）时用 `focusedProject` 名字补齐 `active.project` 缺的名字，并回退取 `activeDocument.projectUuid`；跨 uuid 绝不借名。单独 shared commit（`0b675b5`），2 个变异（禁借名、去 uuid 相等保护）均先红并 SHA 还原。

## 8. 边界与未做项（三关严格分开）

1. **已完成**：电源旗符号 `PWR-VCC_5V` / `PWR-VCC_3V3` 的 **V4 真机实测 profile**（真机落旗、引脚与连接点电学验证、旗身/文字包络测量、原生 PNG 目检、保存后生产解析器 `flag_facts` 复核）；在 LDO / MCU / 光耦三题上**离线 `LayoutPlan` 层**闭合 `grammar` 并达到 `hard=0` 与连通达标。
2. **尚未做**：
   - LDO / MCU / 光耦三题的**整页原生真机落图三关**（`draw plan → draw apply → readback → render → draw lint` 全链落新页 + 逐脚连通 + 独立上下文视觉签字 `boardwise-draw` §5B）——本节 §6 全部是离线 `LayoutPlan` 结果，未宣称原生整页交付通过。
   - `Power-5V` 字形与 `Power-VCC` 字形的视觉差异说明：原生 `Power-5V` 是横杠旗（pennant/bar），图上已确认干净可读；如后续视觉规格要求特定电源字形，应走 by-symbol 库器件路径另行实测。
   - 环境变量后续更正：本节写入时用户级 `BOARDWISE_WRITE_PROJECTS` 曾为 `test,test2,test V4`；岳随后裁定**清空用户级持久值、由 Agent 按任务在子进程环境自填**，已执行清空并回读为空（代码默认写白名单已收紧为 `{"test v4"}`，见 `docs/bridge.md` §8）。注意已启动的宿主/父 shell 子进程仍继承它启动时的环境块。

## 9. 光耦离线结果的物理判废更正（后续补记）

本报告 §3/§6/§8 中「光耦」题离线 `LayoutPlan` 读数所用的 `evidence/sch-parity-1220/modules/exact_run/inputs/opto/circuit.json` 把光耦 `U1.2`（LED 阴极）与 `U1.3`（光敏管发射极）并入了同一个 `GND` 网。岳随后裁定这种光耦两侧共地违反隔离物理意义、一律判废。因此本报告中「光耦」题的离线几何/文法读数仅代表合成几何指标，**不再作为光耦正确画法的证明**；电源旗 profile 的实测事实不受影响。

物理正确的完整闭环隔离光耦通道（输入侧 `PGND`、输出侧 `GND` 严格分地，真机三关验证）见 `docs/verification/parity-isolated-opto-1223/COMPARISON.md` 及同目录 `post_audit.json`。
