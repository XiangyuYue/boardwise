# D3 MCU 权威脚映射只读侦察（d3-mcu-pinmap-1223）

结论先行：068I / 717A 所涉 MCU 资产不是 CH32V203C8T6，而是 **STM32G431RBT6（LCSC C431633，LQFP-64，64 脚）**。真机历史回读、归档实测 profile 与本地官方库符号只读解码三路独立证据 64/64 脚一致：**12=PA0（左）、61=PB8-BOOT0（右）、63=VSS（右）、64=VDD（右）**。错位根因在**源电路网表**：`BOOT0_N` 只声明了 `U1.12`，而符号里唯一的 BOOT0 命名脚是 `U1.61`；编译器按脚号优先把 token `"12"` 正确解析成 `PA0`，并没有把脚名当脚号、也不存在 48 脚封装与 64 脚号混用。可解性裁定：`resolvable`（脚映射与根因已证）；但“原设计应改接 61 还是改网名/去掉该网”属于电路意图，**未证、须数据所有者确认，本批零改写**。

本报告为只读侦察交付：不改生产代码、测试、夹具、库或真实工程容器，不启动 daemon，不做布局距离扫描，不提交任何工程容器二进制。所有历史在线读数均标明为历史记录，不冒充本批真机新测。

## 1. 交付物与复算入口

- `docs/verification/d3-mcu-pinmap/REPORT.md`：本报告。
- `docs/verification/d3-mcu-pinmap/pinmap-audit.json`：机读证据（标准 `json.loads` 可读），SHA-256 `30039bb928e8bd74a17946eb344341fb42d5b93a55ee0ec6d10ad644fdd520d8`。
- `docs/verification/d3-mcu-pinmap/probes/audit_sources.py`：单进程、仅标准库、只读探针，SHA-256 `28ea9d4fe70235a28224df811103c79fa80b8064ac42a45695da714ab47f1b28`。它读主仓 `E:/boardwise` 的历史证据与本地容器，读本 worktree 的 `tests/fixtures/mcu_synthetic/`，并重建脚表、交叉断言与 717A 计数；`--verify-audit` 对审计 JSON 做独立语义校验。

主仓 `.venv` 复算命令（`workdir` 设为 `E:/boardwise/.tmp_wt/d3-mcu-pinmap-1223`）：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:BOARDWISE_NO_AUTO_DAEMON='1'
& 'E:/boardwise/.venv/Scripts/python.exe' -X utf8 -B docs/verification/d3-mcu-pinmap/probes/audit_sources.py --repo E:/boardwise --out .tmp_d3/pinmap-audit.recomputed.json
& 'E:/boardwise/.venv/Scripts/python.exe' -X utf8 -B docs/verification/d3-mcu-pinmap/probes/audit_sources.py --repo E:/boardwise --verify-audit docs/verification/d3-mcu-pinmap/pinmap-audit.json
```

把 `--out` 指回 `docs/verification/d3-mcu-pinmap/pinmap-audit.json` 即重建跟踪交付件；写 `.tmp_d3/` 仅用于比对，不产生仓库脏文件。

## 2. 实际资产与证据来源（含 SHA-256、身份字段、脚数）

| 来源 id | 路径 | SHA-256 | 身份 / 封装 / 脚数 | 证据等级 |
|---|---|---|---|---|
| `official_symbol_container_smart_pillbox` | `E:/boardwise/blocklib/sources/smart_pillbox.eprj2` | `c8b10b230e07af79351a2bf0672a2b99cf359b4d97df3ad732ee720e6e3d2f22` | device `5e4a0990f2724854a5aecae3ccb52c80`；symbol `a0b9236b919a46789b4ff99d5a9f05d9`；LCSC `C431633`；MPN `STM32G431RBT6`；Supplier Footprint `LQFP-64(10x10)`；64 pins | 历史本地库记录；本批以 SQLite `mode=ro` 现解符号文档（文档 SHA-256 `7d9f33ff41a507b82dc463655cc0cd05a0669df18404502ec6c309a30628f3da`） |
| `live_547_profile` | `E:/boardwise/evidence/547/g4/live/profiles/profiles.json` | `03deb163340cd5454b52b1e519e5c337958acf674a0cb144c4594f08a378526b` | profile `MCU-STM32G431RBT6`；device `8955b7926e45494db2bb3d3bb3c0e631`；library `0819f05c4eef4c71ace90d822a990e87`；LCSC `C431633`；MPN `STM32G431RBT6`；64 pins；`source` 记录 `sch.component_pins + sch.geometry(bboxIds)` 实测 | **历史真机实测记录（547G4D）**，非本批新测 |
| `archive_068d_profile` | `E:/boardwise/evidence/sch-parity-1220/modules/exact_run/inputs/mcu/profiles.json` | `ab60c1871eb6513b48ae5b69e331711eff79b9110ef90cdb72013ec753ad7c3c` | symbolRef `STM32G431RBT6`；title `STM32G431RBT6 LQFP-64`；`source` 记录 2026-12-05 真机实测、LCSC `C431633`；64 pins；每脚 `directionSource=body-box` | 历史真机实测的归档归一化 profile；原始 `.tmp_068d1` 临时路径已不存在 |
| `archive_068d_circuit` | `E:/boardwise/evidence/sch-parity-1220/modules/exact_run/inputs/mcu/circuit.json`（同目录 `presentation.json` SHA-256 `b674f88b48f9fd7a62f74832b786b6e65e7faaad390944c2aea010a3a9fd1234`） | `30a1c88c46372f92f32230d08b0e7d25878aa5df51799d5d326e67db181c70f3` | 9 件、U1 symbolRef `STM32G431RBT6`；无脚表 | 归档源网表；`BOOT0_N` 的唯一 U1 成员是 `U1.12` |
| `mcu_synthetic_fixture_profile` | `E:/boardwise/.tmp_wt/d3-mcu-pinmap-1223/tests/fixtures/mcu_synthetic/profiles.json`（`circuit.json` SHA-256 `e2ceaccd64a8dd6c20666a9fcf104eedae8f9871b368ad1b294d3a40992dd569`） | `961531c16022df82b40b15d16481ea0b6abd4ae2325880d6209b87ab92bcd553` | 合成 `SYN-U-64P`；无厂商身份、无 LCSC/封装；64 pins；保留公开脚名/几何 | 仓内已脱敏合成夹具，**不是官方身份来源** |
| `derived_decode_evidence_547_facts` | `E:/boardwise/evidence/547/g4/facts/symbol-pins.json` | `40fca3d0495ceb311186b451d20cebd4409a9b305ba5d46d4732d7d427002049` | `stm32g431rbt6`；device `5e4a0990…`；symbol `a0b9236b…`；64 pins（含 number/name/x/y/length/rot/id 原始字段） | 历史派生解码；本批重解容器后逐脚逐字段核对一致 |
| `blocklib_parts_metadata` | `E:/boardwise/blocklib/parts.json` | `e1db45afd69b2416aaafaebc6db0f2123363ff3326820c15fa3a1b8e3752b72a` | `ic.stm32g431rbt6`：MPN `STM32G431RBT6`、LCSC `C431633`、device `8955b792…`、library `0819f05c…`、footprint `LQFP-64_L10.0-W10.0-P0.50-LS12.0-BL`；无脚表 | 元数据交叉参照，含 LCSC 数据手册 URL |

要点：

- **不是 CH32V203**：所有与 068I/717A/068D 相关的 profile、容器符号、元数据都指向 `STM32G431RBT6` / `C431633` / `LQFP-64`。CH32V203C8T6 只出现在 README 的项目介绍文字里，不在上述任何引脚库记录中。
- **同一料号在两个库实例里 device UUID 不同**：容器里是 `5e4a0990…`，真机/`parts.json` 里是 `8955b792…`；但 LCSC `C431633`、MPN、封装与 64 脚表一致。说明 `symbolRef`/device UUID 带库实例命名空间，不能只凭自由文本 `symbolRef` 或单一 UUID 认身份；见 §7。
- 源 `live` 与 `archive` 的实测字符串中，`source` 是带日期/页面/量法的历史记录；本批只引用原文摘录，**未运行 daemon、未调用在线 `sch.component_pins`**。

## 3. 权威脚号 → 脚名 → 局部方向（side）对照表

四张 64 脚表（官方容器现解、547 历史实测、068D 归档实测、脱敏夹具）逐脚名称与方向 **64/64 全一致**；方向统计均为 `left: 32, right: 32`。下表为关键脚（tip 单位与 profile 一致，以 U1 原点为基准；长度 10）：

| 脚号 | 脚名 | 局部外向 side | tip (x, y) | 备注 |
|---|---|---|---|---|
| 1 | VBAT | left | (-95, 155) | 备份电源命名脚，未入原网 |
| 7 | PG10-NRST | left | (-95, 95) | 原网 `NRST_N` 接到 U1.7，名称含 NRST，语义一致 |
| 12 | PA0 | left | (-95, 45) | **原网 `BOOT0_N` 声明的脚**；不是 BOOT0 命名脚 |
| 15 | VSS | left | (-95, 15) | 原网 GND |
| 16 | VDD | left | (-95, 5) | 原网 VCC_3V3 |
| 27 | VSSA | left | (-95, -105) | 原网 GND |
| 29 | VDDA | left | (-95, -125) | 原网 VCC_3V3 |
| 31 | VSS | left | (-95, -145) | 原网 GND |
| 32 | VDD | left | (-95, -155) | 原网 VCC_3V3 |
| 47 | VSS | right | (95, -15) | 原网 GND |
| 48 | VDD | right | (95, -5) | 原网 VCC_3V3 |
| 61 | PB8-BOOT0 | right | (95, 125) | **库中唯一含 BOOT0 的脚名**；不在任何原网中 |
| 63 | VSS | right | (95, 145) | 在原 profile 中，但原 CircuitSpec 未声明；717A 仅作为隐式供电加入期望 |
| 64 | VDD | right | (95, 155) | 同上，原 CircuitSpec 未声明 |

完整 64 脚 × 4 张表的 `number/name/direction/tip/length`（官方容器另含 `x/y/rot/primitiveId` 原始字段）见 `pinmap-audit.json::pinsBySource`。官方容器原始 `PIN.rotation`：1–32 脚为 `0`（tip 在左），33–64 脚为 `180`（tip 在右）；按 `PIN_ROTATION_DIRECTIONS` 反向映射得到同一 `left/right`。历史实测与归档 profile 的每脚 `directionSource` 为 `body-box`，未携带原始 rotation；两者仍逐脚一致。

## 4. 代码里的 pin 键语义链（文件:行号）

### 4.1 CircuitSpec 成员只是不透明字符串

- `src/boardwise/core/circuitspec.py:209-212`：`members` 是 `<partId>.<pin>` 字符串，成员关系只是网表事实。
- `src/boardwise/core/circuitspec.py:640-655`：`_nets_from` 经 `_pin_list` 读入并存储；`src/boardwise/core/circuitspec.py:1093-1104`：`_pin_ref` 只检查非空、含点号、part 已声明；**不加载也不校验 SymbolProfile**。所以 `U1.12` 在 CircuitSpec 里就是 token `"12"`。

### 4.2 SymbolProfile 的键字段与生成

- `src/boardwise/core/symbolprofile.py:271-301`：`SymbolPin` 字段为 `number`（脚号，主键）、`tip`、`name`（符号自带 Pin Name/显示别名）、`direction`（局部外向方向）、`direction_source`、`electrical_role`/`role_source`、`pin_type`、`length`。
- `src/boardwise/core/symbolprofile.py:1473-1508`：`_pins_from` 要求 `number` 为非空且唯一的字符串；`name` 是可选文本；`direction` 只许 `left/right/up/down` 或空。`src/boardwise/core/symbolprofile.py:410-415`：`SymbolProfile.pin(number)` 严格按 `item.number == number`。
- `src/boardwise/core/symbolprofile.py:886-975`：`from_parsed_symbol` 由解析器产出的 `offsets`（脚号→tip）、`pin_names`、`pin_rotations` 等键全部规范到 `str(number)` 后生成 pins；脚名不会成为主键。
- `src/boardwise/core/symbolprofile.py:798-803`：`role_of_pin` 先看显式 `electricalRole`，否则才用脚名做电气角色回退；这是角色推断，不改变脚号身份。

### 4.3 网表 token 怎样落到脚：脚号优先，脚名仅第二顺位

- `src/boardwise/engines/drawcompiler.py:3665-3673`：`_part_nets` 把每个 `net.members` 的原始 pin token 直接记到该件名下。
- `src/boardwise/engines/drawcompiler.py:4807-4821`：`_pin_of_token` 先 `profile.pin(token)`（按 number），未命中才扫 `pin.name == token`。`"12"` 在 STM32G431RBT6 表里命中 `number="12", name="PA0"`，绝不会落到 `PB8-BOOT0`。若 spec 写成 `U1.PB8-BOOT0`（完整脚名）则按 name 命中 61；`U1.BOOT0` 这种名段在此函数**不解析**（只有完整 name 或 number）。
- `src/boardwise/engines/grammar/base.py:1166-1178`：语法绑定 `profile_pin_for` 同样“number 先、name 后”，并记录匹配方式。
- `src/boardwise/engines/drawcompiler.py:12435-12458`、`4824-4829`：`_pin_local`/`_pin_point` 经同一 `_pin_of_token` 得到 `SymbolPin`，再由 `_posed_tip` 把 `pin.tip` 按该件所选 `SymbolPose(rotation, mirror)` 变换，加上器件原点。
- `src/boardwise/engines/drawapply.py:974-994`、`997-1030`、`1033-1051`（547F）：`pin_tokens` 给 profile 脚生成 number、完整 name 与 `-` 分段别名；`pin_number_for` 解析顺序仍是 number → 完整 name → **唯一**别名段，答案一律是物理脚号；`_canonical_member` 把 spec 拼写规范为脚号供岛期望/计划/回读共用。注意：这层别名解析在 `drawapply` 的 module_plan/island 路径，不等于 `drawcompiler._pin_of_token` 直接支持别名段。
- `src/boardwise/engines/v4circuitspec.py:24-37`：`_pin_mismatch` 以 `pin.number` 建键，逐号对拍 name 与 tip，说明原生回读侧也以物理脚号为主键。

### 4.4 side（left/right/up/down）由什么推导

- **不是网名/布局器/器件摆放 Rotation 直接决定**。`src/boardwise/core/symbolprofile.py:136-148` 明确：原始 `PIN.rotation` 是“从连接点指向本体”的角度（0 右、90 上、180 左、270 下），而 `SymbolPin.direction` 是“从本体向外逃逸”的方向，所以取反：`0→left, 90→down, 180→right, 270→up`。**这是 pin 记录自身的 rotation，不是放置后的 `COMPONENT.rotation`**。
- `src/boardwise/core/symbolprofile.py:1186-1217`：`_pin_direction` 若该脚 PIN row 给出可映射的 0/90/180/270，则用上表并标 `directionSource="pin-record"`；若 rotation 缺失或不可用，则回退几何并标 `body-box`（不可用值会写 note，不冒充实测）。
- `src/boardwise/core/symbolprofile.py:1416-1445`：`_direction` 只比较 tip 与 body box：tip 严格在左/右/下/上外侧则取该侧；角上取越界更大的轴；在/内 body 则空。**实测/归档 STM32G431RBT6 profile 的 `directionSource` 是 `body-box`**；本地库容器原始 PIN rotation 映射出的方向与之一致。
- `src/boardwise/engines/drawcompiler.py:12788-12824`：`_pin_escape`/`_pin_direction` 把局部 `direction` 映射为向量，再经 `_posed` 施加所选姿态的 rotation/mirror 得到页面方向；`direction` 缺失时才用 posed tip 归一化回退。页面上的“上下左右”是局部方向加姿态后的结果，不是另起一套 side 推导。

## 5. 068I / 717A 对拍与根因裁定

### 5.1 两套“068I”不要混为一谈

- **当前测试 `tests/test_068i_signal_shunt.py` 不读任何库文件**：`tests/test_068i_signal_shunt.py:10-19` 的 `_profile()` 现场 `SymbolProfile.from_dict` 合成符号；`tests/test_068i_signal_shunt.py:22-28` 的 HOST 为 64 脚合成表，**12 脚名为 `MODE`、61 脚默认 `IO61`**，63=`VSS`、64=`VDD`；`:45-51` 的 `STRAP` 网是 `U7.12 R8.1`；`:62-72` 断言 28 个已接/52 个未提及并隐式把 `U7.63→GND`、`U7.64→VCC_3V3`。这只是几何/规则合成题，不是 STM32 或 CH32 的引脚事实来源。
- **717 系列夹具** `tests/mcu_synthetic.py:28-57` 读 `tests/fixtures/mcu_synthetic/profiles.json` 的 `SYN-U-64P`（64 pins，12=`PA0`、61=`PB8-BOOT0`），并按 `tests/fixtures/mcu_synthetic/README.md:9-18` 脱敏：去真实器件名/厂商码/来源，只保留脚号、脚名、几何；`circuit.json` 的 `BOOT0_N` 成员是 `U1.12,R2.1`。它不是官方身份来源。
- **历史 068I/717A 实跑输入**来自已消失的 `.tmp_068d1/inputs/mcu/boardwise`；`evidence/717a_draw/prepare.py:19,38-48` 可证它加载该目录的 `circuit.json/presentation.json/profiles.json`；`evidence/068i/compare.py:57-59` 直接写明 `profiles["STM32G431RBT6"]` 的 12/61 脚名是 `("PA0","PB8-BOOT0")`。现存归档 `E:/boardwise/evidence/sch-parity-1220/modules/exact_run/inputs/mcu/` 是同类输入；其 `profiles.json` 的 `source` 记录 2026-12-05 真机对 LCSC C431633 实测。原始 scratch 路径已不存在，无法对其做直接哈希比对——这是证据链边界，不写成已证同一字节。

### 5.2 `BOOT0_N` 错位根因（已证）

| 对拍项 | 源声明 / 期望 | 权威 profile 实际 | 结论 |
|---|---|---|---|
| `BOOT0_N` 的 U1 成员 | 归档 `circuit.json`：仅 `U1.12`（R2.1 为电阻） | 脚 12 `PA0`，左 | 网名说 BOOT0，所接脚是 PA0；功能语义冲突 |
| 谁是 BOOT0 脚 | — | 只有脚 61 `PB8-BOOT0`，右 | 61 不在任何原网中；脚 61 正是 `PB8` 的 BOOT0 复用/功能命名，与独立 `PA0` 是两只不同的物理脚 |
| 复位 | `NRST_N` 接 `U1.7` | 脚 7 `PG10-NRST` | 至少名称与网路一致 |
| 电源脚 | `VCC_3V3`: U1.16/29/32/48；`GND`: U1.15/27/31/47 | 16/32/48=VDD，29=VDDA；15/31/47=VSS，27=VSSA | 原网声明与名称一致（模拟电源并轨是原输入选择，不在本批改） |
| 未声明供电脚 | 原 CircuitSpec 无 U1.63/U1.64 | 63=`VSS`、64=`VDD` | profile 声明但网表未连；717A 的 `prepare.py:56-57` 与 `pin-audit.json` 把它们作为**隐式供电**加入期望（GND←63、VCC_3V3←64），不是源网表成员 |

### 5.3 717A 的 28 / 52 / 80 计数对账（已证）

- `evidence/717a_draw/pin-audit.json`：`profile_pin_count=80`、`declared_connected_pin_count=26`、`wired_pin_count=28`、`nc_count=52`（后经 717D 勘误：`nc_count` 实为未提及脚，显式 NC=0）、`implicit_supply={"GND":["U1.63"],"VCC_3V3":["U1.64"]}`。
- 本批从归档输入直接复算：9 件中 U1 为 64 脚，另 8 件（C1–C6、R1、R2）各 2 脚，共 **80 个脚点**；原网声明唯一成员 26 个（U1 10 脚 + 无源件 16 脚）；加 717A 隐式 2 脚为 **28 已接**；总未用 = 80−28=**52**，恰好全部是 U1 的脚（U1 64−12=52）。故 `profile_pin_count=80` 是**全图所有器件脚点总数**，不是 80 脚 MCU；不存在“28 已接 + 52 未提及 = 80 脚 U1”的口径。该计数与 717A `pin-audit.json` 完全吻合。

### 5.4 裁定与边界

- `verdict = "resolvable"`：实际器件的 `pin number ↔ name ↔ side` 有权威且互相一致的来源，错位根因可被唯一分类为**源电路成员/意图错误**，不是芯片型号封装矛盾、不是编译器查错表。
- **未决的电路意图**：`BOOT0_N` 接到 U1.12（PA0）是原输入事实；应改接 `U1.61`（PB8-BOOT0）还是改网名/删网，属于数据所有者/用户决定。本批保持零改写，不自动替用户换脚。
- 当前测试 `test_068i` 用 `U7.12=MODE` 也不会因“把 12 当 BOOT0”变绿/变红；717 夹具把 `U1.12` 固定为 PA0 只是保留历史合成题行为。两类测试都不能当作 STM32/CH32 启动电路正确的依据。

## 6. 权威来源优先级与多封装/多型号风险

### 6.1 优先级结论

1. **物理脚号 `pin number` 是权威主键**：官方符号里由 `PIN` 图元与 `ATTR key=NUMBER` 绑定；实测由宿主 `sch.component_pins` 按物理脚回读；两路与容器解码 64/64 一致。Plan/回读/island 也统一用脚号（`drawapply.pin_number_for` 最终返回脚号；`v4circuitspec._pin_mismatch` 以 number 建键）。
2. **`pin name` 是显示/别名/角色线索，不是脚号身份**：`PB8-BOOT0` 的完整名与 `PA0` 都是官方符号的 Pin Name，但功能含义不同；`BOOT0_N` 这种网名更不是库字段。`-` 分段别名（`PB8`、`BOOT0`）只在 `drawapply.pin_tokens/pin_number_for` 对 module_plan/island 做**唯一**解析，完整 name 仍保留；`drawcompiler._pin_of_token` 只认 number 或完整 name。若直接手写 `BOOT0` 给编译器不会解析；若写 `12` 则按号命中 PA0——**仅靠名字或仅靠合成题脚号都会错**。角色回退 `ROLE_BY_PIN_NAME` 只用于电气角色推断，不能替代脚号绑定。
3. **`side` 以官方符号 PIN 记录的局部外向方向为准，并带来源标注**：PIN row 的原始 rotation 可用时按反向映射并标 `pin-record`；缺失/异常则以 tip 与 body box 的几何关系推导并标 `body-box`（不得把推导冒充实测）；摆放后的页面方向再由所选姿态 rotation/mirror 变换（`_pin_escape`）。不能用器件摆放 Rotation 直接反推脚的局部 side，也不能从网名/连通性猜。当前实测与容器原始 rotation 两路同向（32 left / 32 right），但仍应保留原始 rotation 与 provenance 供审计。

### 6.2 多封装 / 多型号风险清单

| 型号/对象 | 本批查到的事实 | 风险与边界 |
|---|---|---|
| `STM32G431RBT6` / LCSC `C431633` | 真机实测、归档实测、本地库容器、`parts.json` 均一致：LQFP-64（容器 `LQFP-64(10x10)`，元数据 footprint `LQFP-64_L10.0-W10.0-P0.50-LS12.0-BL`），64 pins，1–32 左、33–64 右；12=PA0、61=PB8-BOOT0、63=VSS、64=VDD | 仅该精确 MPN/C 号有本批证据；同系列其它后缀/封装未查，不把此 64 脚表外推到其它 STM32G431 订货号 |
| 其它 STM32G431 型号/封装 | 本批未查得其官方脚表 | **未证**，不得凭记忆写死脚数/脚号 |
| `CH32V203C8T6` 及其它 CH32V203 | 仅 README 介绍文字出现；限定根目录搜索文件名 `*CH32V203*` 命中 0；`blocklib/sources/*.eprj2` 只读查 `devices.title LIKE %CH32%` 命中 0；`blocklib/parts.json`、`blocklib/symbols/*.json` 文本无命中 | **本批未查得本地官方 CH32V203 Symbol JSON/型号封装表**；因此不对其封装名/脚数下结论，更不把 STM32G431 的 12/61 映射移植过去。需要 CH32 时须另取其官方库证据 |
| 合成夹具 `SYN-U-64P` / 当前测试 `HOST` | 64 脚几何合成；`SYN-U-64P` 保留 STM32 风格公开脚名但 `symbolRef/title/value` 已脱敏、无厂商码/来源；`HOST` 的 12=MODE、61=IO61 | 只能用于几何/规则回归，不能作为真实器件身份、引脚权威或启动电路设计依据 |
| 同名不同库实例 UUID | 容器 `deviceUuid=5e4a…`，真机/`parts.json` `deviceUuid=8955…`；标题大小写/前缀 `stm32g431rbt6`、`MCU-STM32G431RBT6`、`STM32G431RBT6` 不同 | 绑定键若只写 `symbolRef`/title 或要求单一 device UUID 全局相等，会误拒合法同料号实例或误配同名异料号；须以 LCSC/MPN/封装/符号指纹为主并记录实例 UUID |

搜索边界说明：文件系统候选根为 `E:/boardwise/blocklib`、`E:/boardwise/tests/fixtures`、`E:/LC Project`、`C:/Users/xiangyu/.easyeda`、`C:/Users/xiangyu/.easyeda-agent`、`C:/Users/xiangyu/AppData/Roaming/jlc-assistant`，每个 `Get-ChildItem -Recurse -Depth 4 -Filter '*CH32V203*'` 均限时运行且命中 0；`E:/LC Project` 深度≤3 共 205 项（161 文件）中亦无 CH32V203。该结果只说明这些有界根与 `blocklib` 已存容器内未找到，不等同于全盘不存在。

## 7. 后续最小合同建议（只建议，不改代码）

1. **SymbolProfile 身份绑定成合同**：在 profile 元数据中显式携带并校验 `lcsc`（如 C431633）、`mpn`、`footprint/package`、`deviceUuid`、`libraryUuid`、`symbolUuid`（或符号文档 SHA-256/脚表指纹）及 `pinCount`；`symbolRef` 仅作标签。若同料号多库实例，以 `lcsc+mpn+封装+符号脚指纹` 对齐、把实例 UUID 作为命名空间记录；任一身份字段冲突或缺失必需身份时拒绝进入绘制/回读对拍，不只凭标题或单一 `source` 自由文本。
2. **脚号是唯一主键，脚名只做显示/显式别名**：profile 与 plan/readback 的 pin 主键统一为字符串化物理脚号；`name` 只用于显示、角色回退与显式别名表（如 `PB8-BOOT0` 的完整名或经登记的唯一别名 `BOOT0→61`）。别名表须带作用域与唯一性检查，歧义即拒绝；不要全局默认拆 `-` 段，也不要把“脚号优先”当成语义校验。对容易误写的数字 token，可要求携带 `expectedName`（或等价断言）在解析后核对实际脚名，核对失败即拒绝该网成员。
3. **side 保留来源与原始 rotation**：`SymbolProfile` 同时保存官方符号的原始 PIN rotation（如有）、推导后的局部 `direction` 与 `directionSource`（`pin-record`/`body-box`/unknown）；派生方向与官方记录冲突时拒绝或降级为未知，不静默取其一。页面方向只能由局部方向 × 所选姿态得出，不能从 `COMPONENT.rotation` 单独反推。
4. **合成输入/题面先过脚位核对闸**：凡合成 CircuitSpec 或 Agent 生成网表，在交给布局前把每个有功能语义的网（如 `BOOT0_N`、`NRST_N`、电源脚）解析到 `(physical number, pin name, side)` 并要求与期望功能名对上；像 `BOOT0_N→U1.12(PA0)`、未声明的 `U1.63/64` 供电缺口，应作为待所有者确认的输入问题阻断/披露，不得由编译器或合成脚本猜着补。合成题禁止手写未经 profile 核对的物理脚号；夹具至少记录其对应的已验证 profile 身份/脚表指纹。
5. **回归与审计探针**：把本批只读探针（或同等多源对拍）纳入脚映射资产改动的最小回归：同料号多库实例、number/name 冲突、未知/不可映射 rotation、缺供电脚等都要有正反例；探针自身用“改错临时输入必报错”的负控防恒绿（本批见 §8）。

## 8. 验证读数、负控与未做项

### 8.1 本批实际运行读数

- **在线端口只读检查**：`Get-NetTCPConnection -LocalPort 61190 -State Listen -ErrorAction SilentlyContinue` 无输出，无监听；未启动 daemon，在线 `sch.component_pins` 未做。历史实测读数来自 547G4D 与归档 068D 的 `source` 字段，本批只现解本地容器与本机文件，**没有新增真机测量**。
- **生成审计 JSON**：`--out docs/verification/d3-mcu-pinmap/pinmap-audit.json` 退出 0，输出 `{"ok": true, "out": "docs\\verification\\d3-mcu-pinmap\\pinmap-audit.json", "sources": 7, "verdict": "resolvable"}`。
- **校验审计 JSON**：`--verify-audit docs/verification/d3-mcu-pinmap/pinmap-audit.json` 退出 0，输出 `"ok": true, "verdict": "resolvable", "checkedSources": 7, "checkedPinTables": 4, "pinsPerTable": 64, "actualMcu": "STM32G431RBT6", "actualLcsc": "C431633", "pin12": "PA0/left", "pin61": "PB8-BOOT0/right"`，并输出 80/28/52 对账串。
- **字节可复算**：重跑生成到 `.tmp_d3/pinmap-audit.recomputed.json`，与跟踪件 SHA-256 同为 `30039bb9…520d8`，`byte_identical=True`。
- **探针负控（不是生产变异）**：复制审计到 `.tmp_d3/pinmap-audit.mutated-pin12-name.json`，仅把 `pinsBySource.live_547_profile["12"].name` 从 `PA0` 改为 `PB8-BOOT0`；`--verify-audit` 退出 **1**，stderr 原文 `AUDIT ERROR: live_547_profile: pin 12 is PB8-BOOT0/left, expected PA0/left`。原跟踪件再验退出 0、`ok=true`。证明探针会报错而非恒绿。
- **现有 068I 测试基线**（只读回归，确认当前合成题行为）

```powershell
E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/d3-mcu-pinmap-1223 --mode quick tests/test_068i_signal_shunt.py
```

  实测：`quick-fd8b997534`，`10 passed in 33.55s`，`L0 quick passed 35.05s`，退出 0。

### 8.2 不适用与残余风险

- **生产变异不适用**：本批无任何生产源码 hunk，`allowed` 仅 `docs/verification/d3-mcu-pinmap/**`，不修改 `src/`、`tests/`、`blocklib/`、`contracts/`、夹具或文档其它区；因此不存在“生产 hunk 变异先红后恢复”。替代地做了探针自身负控（§8.1）。
- **未做**：在线 `sch.component_pins` 新测、CH32V203 本地官方库取证、其它 STM32G431 封装/型号表、任何布局/渲染/视觉验收、生产修复或合同落地、全量 L2/L3、真机写入、push/merge。
- **残余风险**：原始 `.tmp_068d1` scratch 已删除，归档输入与 717A 当时实际加载的字节一致性只能由结构/计数/历史脚本引用间接支持；本地库容器是工程内嵌的官方库记录而非本批联网拉取；`pin-record` 映射仅在代码注释与本批符号原始 rot 0/180 上核对，未穷尽所有 rotation 形态。上述均已写入 `pinmap-audit.json::unresolvedBoundaries`，不冒充已证。
