# B 侧单图作业手册（B_SIDE_PLAYBOOK.md）

> 适用对象：双绘评测中 **B 侧（参考工具 `easyedatool` 侧）唯一责任子代理**。
> 本手册只写**通用方法、命令、契约与纪律**，不含任何具体赛题的电路答案或器件选型答案。
> 依据版本：参考 `easyedatool` 0.3.1（`easyedatool --version` 实测 `easyedatool 0.3.1`，exe SHA-256 `639941244fe28529b194dbd7e31a8bf5833a0bf509c946cf9c29263c06480991`）；参考自带 SOP（`D:/dsh/pcbclitool-re/src/skill/SKILL.md` 及 `references/`）；boardwise 总纲 `docs/draw-development-process.md`（2026-12-26 口径）与丙校准 `docs/verification/ref-calib-1226/REPORT.md` 实测教训。
> 规则冲突时优先级：岳 / 当前任务书红线 > boardwise 现行 SOP 隔离与保密纪律 > 参考项目自带 `SKILL.md` > 本手册经验提示。

---

## 0. 角色铁律：一张图只由一个子代理负责到底

- 你是这张图的 **B 侧唯一责任 Agent**：从读题、查器件资料、01 意图冻结、02 写 TOML 与 `gen` 绘制、自检查漏、视觉自审与预算内返工、直到首稿/终稿封存，**全程由你一个人完成**。
- **不按电源 / MCU / 接口拆多个并行绘图子代理拼接口**（`docs/draw-development-process.md:118` 明令禁止）；你也不再派生子代理。
- 主代理只统筹、给题面和规则、收封存件，**不替你画**；03 / C（电气）/ D（视觉）是后续**全新上下文**的独立审查者，**只审不画**，你也不许替他们写评审结论。
- 你自己**不能给自己签 `accepted`**（`docs/draw-development-process.md:124`：执行者不得自签 `accepted`）。你交卷能写的状态只有：
  - `submitted`：已产出工程并完成自检，送交独立审查（有残余已披露问题也如实写 `submitted` 并附缺陷清单）；
  - `blocked`：工程无法生成/无法解析/关键条件受阻，写清硬阻塞与最小复现命令；
  - `needs_user_decision`：遇到影响电路正确性或安全性的关键歧义（见 §3.2），列出具体问题等岳/设计者决定；
  - `needs_more_evidence`：缺必要器件资料/封装数据，无法可靠闭合电气意图。
- `accepted` / `rejected` 只能由独立审查与主代理复核给出。

---

## 1. 输入边界与 A/B 隔离纪律（违反即污染作废）

### 1.1 你只允许读什么

1. 任务书指定的**中立题面**（A、B 两边逐字相同的文本与附件）：
   - **自然语言开放题**：功能、供电、性能、接口、环境与约束描述。没有隐藏源网表。允许在约束满足下做**合理等价选型与等价拓扑**，但每处等价要有 datasheet 参数依据并写进 01 冻结意图（`docs/draw-development-process.md:107`）。
   - **原理图 / 指定复现题**：题面同份给 A、B 的参考图片、PDF 或指定工程文件。逐脚对源复现，不擅自「帮源纠错」（源有冲突保留源并在自评注明属源问题，`draw-development-process.md:99`）。
2. 参考工具自带文档与示例（只读）：`D:/dsh/pcbclitool-re/tool/easyedatool/SKILL.md`、`references/design-format.md`、`references/commands.md`、`references/eda.md` 及你任务书允许阅读的参考 `references/`；`examples/demo.toml` 看写法格式（只看语法，不把示例电路当赛题答案）。
3. 你自己的 `<B_ROOT>` 目录（见 §2）内的一切文件，以及**复制到你私有库 `<B_ROOT>/lib` 之后**的库文件。
4. 通用工具用法：如果你需要看参数，跑 `easyedatool <子命令> --help` 和 `easyedatool --version`（纯只读打印帮助，安全）。

### 1.2 严禁读取（含历史校准答案！）

- **A 侧一切文件与信息**：A 侧工作目录、`PresentationSpec`/`presentation.json`、island/分岛文件、A 侧 TOML/网表/冻结意图、A 侧 `.eprj3`/`.esch2`/`.epcb2`、A 侧渲染 PNG、A 侧 lint/编译报错清单。也**不接受**别人中途转述 A 侧选型、网表、错误清单或评审意见（`docs/draw-development-process.md:117` 不互喂纪律）。
- **题面未附的隐藏源网表与岳留档原件**：若岳保留原件只用于评审对照，你没有权限去翻评测侧目录找它。
- **历史校准的具体答案文件（防背题防污染硬条款）**：本机 `E:/boardwise/.tmp_ref_calib/toml/`、`E:/boardwise/.tmp_ref_calib/runs/`、`E:/boardwise/docs/verification/ref-calib-1226/renders/`、`E:/boardwise/blocklib/specs/`、`E:/boardwise/evidence/sch-parity-1220/` 等目录里存有历史 LDO/MCU/光耦/反激题的现成 TOML、`circuit.json` 和渲染图。**即使你的赛题恰好也是这些题型，也严禁打开这些具体题的 TOML/网表/答案图照抄**；你的电路必须来自中立题面 + 你自己查的器件资料。通用工具机制与 SOP 方法已经在本手册里写全，不需要也不允许去翻历史赛题答案。
- **不联网、不碰真机、不改引擎**：严禁任何网络访问（`lib pull`、`lib status --fetch`、`pip`、网页搜索/fetch、curl LCSC 等）；严禁 bridge、立创 GUI 写入或操作岳的立创进程；严禁修改 boardwise 的 `src/`、`tests/` 或参考 exe/原参考库。

---

## 2. 独立工作目录与隔离库环境设置

### 2.1 目录布局（全部落在任务书分配给你的 `<B_ROOT>` 下）

- `<B_ROOT>` 由任务书指定一个**独立空目录**（例如 `E:/boardwise/.tmp_b_side/<题号>/` 或任务书指定路径）。路径尽量用 ASCII 字母数字，避免特殊符号。
- 建议目录结构：

```text
<B_ROOT>/
  task/                    # 中立题面副本与题面 SHA-256（只读保存，不修改）
  lib/                     # 你的私有可写隔离元件库（从上游指定种子库整体复制而来）
  design/                  # design.toml 与旁边的 easyedatool.toml
  proj/                    # 各轮 gen 输出工程（按轮次分目录 proj/r00/、proj/r01/...）
  checks/                  # check/erc/hookup 的 --json、netlist CSV、stdout/stderr 日志
  renders/                 # render 的 PNG 与 pdf 的 PDF
  stages/01-intent/        # 01 冻结意图 JSON（含 SHA-256）、assumptions、NC 依据清单
  stages/02-log/           # 每轮改了什么、为什么改、自检读数变化记录
  stages/seal/r0/          # 首轮首稿封存包（封存后只读不改；后续轮次另存 seal/r1/...）
```

### 2.2 为什么必须隔离库，以及怎么设库路径

- 参考工具三个写副作用事实：
  1. `lib` 系列命令会**自动更新库目录里的 `index.sqlite`**（`references/commands.md:1060`：「平时每个命令都会先自己更新」）；
  2. `lib pull` / `lib new` / `lib build` / `lib assign` / `lib link` 会写库文件或写本机全局配置 `%APPDATA%\easyedatool\config.toml`；
  3. `design-format.md:324,338` 提示 `lcsc` 件「库里没有就先从立创拉进库」「拉过的都缓存了」——若你写了一个**本地库里没有的 `lcsc` C 号**，运行 `gen` 可能触发联网拉取缓存（未实测但须按最严防堵）。
- 所以 **`EASYEDATOOL_LIB` 绝不能指向** `D:/dsh/pcbclitool-re/.../examples/lib` 原库，也不能指向 `.tmp_ref_calib/lib` 原目录；**必须指向你自己 `<B_ROOT>/lib` 副本**。绝不在本机执行 `lib link`（会改全局默认库，污染别人环境）。
- `gen` **没有 `--lib` 参数**（`gen --help` 实测无此项），它靠环境变量和配置文件找库。每次运行前在 PowerShell 设：

```powershell
$env:EASYEDATOOL_LIB = "<B_ROOT>/lib"          # 换成真实绝对路径
$env:PYTHONDONTWRITEBYTECODE = "1"           # 防止 Python 往外部库写 __pycache__
$exe = "D:/dsh/pcbclitool-re/tool/easyedatool/bin/easyedatool.exe"
```

- 同时写**两份** `easyedatool.toml`（UTF-8 无 BOM、LF），内容只有两行（`<B_ROOT>` 替换为绝对路径正斜杠形式）：

```toml
[lib]
path = "<B_ROOT>/lib"
```

  一份放在 `design/easyedatool.toml`（设计文件旁），一份放在 `proj/<轮次目录>/easyedatool.toml`（`--out` 工程目录旁）。原因：文档对「设计文件旁边」（`design-format.md:338`）与「工程旁边」（`commands.md:1071`）措辞不一，双放 + 环境变量三重保险，确保绝不会落回 `%APPDATA%` 全局库。
- **运行目录（`cwd`）纪律**：所有命令的 `cwd` 设为 `<B_ROOT>/checks` 或 `<B_ROOT>/design`，**绝不把 `cwd` 设为 `E:/boardwise` 主仓根目录或 `D:/dsh` 参考目录**。所有 `-o`、`--out`、`--json` 参数**一律显式写全路径到 `<B_ROOT>` 内**，不要用默认输出名（`pdf` 默认 `<工程名>_sch.pdf`、`render` 默认 `<板名>_<视图>.png`、`netlist` 默认 `<工程名>.net` 都会写到当前目录，容易散落）。
- 库查找优先级（有 `--lib` 的命令上）：`--lib <LIB>` > 环境变量 `EASYEDATOOL_LIB` > `easyedatool.toml` > 本机 `lib link` 配置（`lib --help`）。`hookup` 额外建议显式加 `--lib <B_ROOT>/lib` 双保险。

---

## 3. 离线库准备核对、缺件降级与 01 意图冻结

### 3.1 开工先离线盘点隔离库（不联网、不改原库）

- 正常情况下，**离线元件库由评测组织者 / 主代理在赛前准备并复制到 `<B_ROOT>/lib`**（你作为正式作业子代理默认**不联网拉库**）。若任务书明确授权你在隔离库内执行备库命令且允许联网，也只能按单个公开 C 编号或单个 MPN 拉取（R4b 保密纪律，`docs/draw-development-process.md:57`：**绝不发送网名、位号、工程名、电路功能或组合器件清单**，不整库批量猛拉触发 LCSC 403 限流），并用 `lib pull --lib <B_ROOT>/lib --no-3d <C号>`（只拉原理图不需要 3D，`--no-3d` 减小流量与失败面）。`lib pull` 后**不需要**再跑 `lib build`（丙实测 `lib build` 对纯拉取库报「没有要生成的」）。
- 拿到 `<B_ROOT>/lib` 后，先跑下面这段**已实测可跑的只读盘点脚本**（把 `LIB` 改成你的 `<B_ROOT>/lib`；用 Python 直接运行，不写任何库文件）：

```python
import json, pathlib, tomllib
LIB = pathlib.Path(r"<B_ROOT>/lib")
rows = []
for pt in sorted(list((LIB/"parts").glob("*/part.toml")) + list((LIB/"parts/_draft").glob("*/part.toml"))):
    d = tomllib.loads(pt.read_text(encoding="utf-8"))
    lcs = [m.get("lcsc") for m in d.get("mpn", []) if m.get("lcsc")]
    lc = lcs[0] if lcs else (d.get("pn") if str(d.get("pn", "")).startswith("C") else None)
    sym_name = d.get("symbol")
    sj = LIB / "symbols" / (str(sym_name) + ".json")
    des, units_pins = None, []
    if sj.is_file():
        s = json.loads(sj.read_text(encoding="utf-8"))
        des = s.get("designator")
        # 实测：units[].pins 元素直接是脚号字符串，如 ["1","2","3"]
        units_pins = [u.get("pins", []) for u in s.get("units", [])]
    rows.append({"lcsc": lc, "mpn": d.get("name"), "status": d.get("status"),
                "symbol": sym_name, "footprint": d.get("footprint"),
                "sym_designator": des, "units_count": len(units_pins), "unit_pins": units_pins})
for r in rows:
    print(json.dumps(r, ensure_ascii=False))
print("TOTAL parts:", len(rows), "with lcsc:", sum(1 for r in rows if r["lcsc"]))
```

- 这段输出直接告诉你三件保命信息：
  1. 哪些 C 号在本地隔离库里**确定可用**（只有这里列出的 C 号才允许写进 `lcsc`，杜绝 `gen` 联网拉取）；
  2. 每个库符号的 `sym_designator` 是什么（**`pages` 模式对 `lcsc` 库件按符号 `designator` 是否 `U` 前缀决定核心**：`T?` 的变压器会漏核心，`Q?`/`R?`/`C?` 正常当附件，`U?` 的 IC 当核心；偶见上游库把 MOS 或电容错标 `U?` 导致被误判核心——提前看这张表，对这个工具行为有预期）；
  3. 每个符号的真实**脚号列表**（`unit_pins`），以及是否是**多单元符号**（`units_count > 1`，如 SoC 拆多个单元）。写 `nets`/`nc` 脚号前对照这个列表核对存在性，再对照 datasheet 核对**脚号对应的功能与极性**（脚本只给你脚号，不给脚功能！脚功能必须查 datasheet 或可信资料）。
- 也可以用只读命令 `easyedatool lib list --lib <B_ROOT>/lib` 或 `easyedatool lib search --lcsc <C号> --lib <B_ROOT>/lib` 辅助检索（它们只查库，但可能更新你**私有** `lib/index.sqlite`，这没关系，因为是你的隔离库）。

### 3.2 需求关键歧义与「NC / 未提及」纪律

- **关键不明先停下问**（`docs/draw-development-process.md:108`）：供电电压/功率等级不明、隔离耐压与安规边界不清、关键接口协议/极性冲突、题面自相矛盾 → 记 `needs_user_decision` 并列出具体选项交回，**严禁编造**。非关键常规细节（如常规档位内去耦电容容量）可作工程假设，但必须写进 `stages/01-intent/assumptions.md` 披露。
- **`nets`、`nc`、未提及脚三者严格区分**（`design-format.md:314-315,331-332`）：
  - `nets = { "1" = "VCC_5V", "2" = "GND" }`：声明了电气连接；脚号必须同时存在于符号和封装焊盘上；网络名**同名即相连**（全网大小写与拼写必须完全一致）。
  - `nc = ["5"]`：你**有 datasheet 明确依据**判定为 NC / DNC / 保留不接、或电路设计中明确不使用的脚 → 原理图打非连接叉 `×`。脚号在符号上且**不能同时出现在 `nets`**。每个 `nc` 脚要在自评里写明依据类型（datasheet NC / 设计未用 IO / 连接器空位）与出处。
  - **两者都不写 = 未提及脚**：物理悬空、不打叉，`erc` 会报 `CHECKFLOATPIN` **警告（导致 `erc` 退出码为 1）**。
  - **绝不为了把 `erc` 刷成 exit 0 而乱写 `nc` 或把脚接 GND/VCC**：对「指定复现题源未提及且未声明 NC 的脚」，保持未提及，在报告中按类别解释这些 ERC 悬空警告（如「共 N 个源未提及脚悬空，对应 CHECKFLOATPIN，未混入任何网络」）。逐脚正确性由 `netlist` 对 01 期望表核对，而不是靠 ERC 警告数压到 0。

### 3.3 缺件时的离线降级顺序（禁止联网硬拉）

当你需要的器件不在 §3.1 盘点的隔离库里时，按顺序降级并**全部登记进自评**：

1. **换隔离库内同封装、同脚号定义已缓存的 C 号**：用 `value` 写题面要求的真实阻值/容值/型号说明（保持 `value` 简短，如 `"10k"`、`"4.7uF"`）。若封装不得不变（例如题要 0805 库里只有 0603），必须在 `assumptions` 和自评里显著写明「封装偏差替代：原要求 X 封装，离线库只有 Y 封装 C 号替代，脚序 1/2 已核对一致」——封装偏差会影响整机等价判定，不能藏着不说。
2. **二端件优先用内置符号 + 标准封装，完全绕开库**：`RES`、`CAP`、`IND`、`DIODE`（**1=阴极 K，2=阳极 A**）、`LED`（**1=阳极 A，2=阴极 K，和 DIODE 相反！**）、`TEST_POINT`（`design-format.md:178-185`），配标准 `fp`（如 `R0603`/`C0603`）。注意内置符号封装先用 `easyedatool footprint <标准名>`（只读打印尺寸）核对焊盘尺寸，脚号只需 1/2。
3. **非二端件用自建 `[[symbols]]` + `[[footprints]]`**：按 datasheet 引脚表写 `left`/`right`（或 `pins`），脚号与 `package` 形式焊盘封装一一对应。代价：原理图上该器件画成矩形框符号体（不如原生库符号图形直观），且不再自动享有库件属性；要在自评中披露「因离线缺库自建矩形符号」。
4. **若缺的是决定电路安全/主拓扑的关键专用 IC 且脚位无可靠资料**：停止瞎猜，报 `needs_more_evidence` 或 `blocked`，给出你已查过的本地库清单和缺少的具体参数。

---

## 4. 01 阶段：设计意图冻结（画图前完成并记 SHA-256）

按 `docs/draw-development-process.md:104-109` 的口径，动手写正式 `design.toml` 前先产 `stages/01-intent/` 三样东西：

1. **`requirements.md`**：把题面拆成「供电输入 / 电源轨 / 主功率或信号链 / 控制与接口 / 保护 / 隔离边界 / 机械与约束」条目，每条标 `满足` 打算怎么满足；列出 `assumptions`（常规工程假设）与 `needs_user_decision`（若有则先停）。
2. **`topology_and_parts.md`**：你的电路拓扑说明与选型表（位号、型号/值、封装、`lcsc` 或自建符号、选型依据来源页码、与经典参考电路的差异与等价理由）。画文字框图标出：每个功能块包含哪些器件、谁是核心谁是附件、主能量/信号流向（建议左进右出、原边在左副边在右的直观阅读方向来指导你分块）、跨块信号边界。
3. **`expected_pins.json`**（逐脚验收基准，冻结后算 SHA-256 记录）：
   - 结构建议：`{"schema": "b-side-frozen-intent/1", "nets": {"<NET>": ["U1.3", "C1.1"]}, "explicit_nc": ["U1.5"], "unmentioned": ["U1.63", "U1.64"]}`；
   - **生成后禁止画完改期望表迁就图纸**（`draw-development-process.md:109`）。如果画的过程中发现 01 设计本身真有错、必须改设计：另存 `expected_pins_v2.json` 写清「为何改意图」并附 datasheet 依据，同时在自评披露「01 意图发生过修订」——首轮封存包里保留原始 `v1` 与哈希。
   - **期望表来自你自己对题面的 01 设计（自然语言题）或源图/源网表（复现题），绝不来自 A 侧或任何现成校准文件。**

---

## 5. 02 阶段：设计 TOML 编写顺序与铁律

参考 `S/SKILL.md:215-225`、`S/references/design-format.md` 与丙实测，按以下固定顺序组装 TOML，避免漏必填项或触发未知字段拒绝：

### 5.1 字段顺序与每块要点

1. `[project]`：
   - `name = "<ASCII工程名>"`：决定 `<name>.eprj3` 文件名。让 `--out` 路径最后一级文件夹名与它一致（嘉立创按文件夹名认工程）。
   - `time = "2026-01-01 00:00:00"`：**固定写死**，保证同一份设计每次生成字节完全一样，方便 diff 看真改动。
   - 可选 `schematic = "Schematic1"`、`sheet = "P1"`（默认值即这两个，可不写）。
2. `[board]`：`outline = [[0, 0], [W, 0], [W, H], [0, H]]`（**必填**，毫米）。给合理大小的矩形（如小型 10–20 件给 `200 × 150` 或 `300 × 220` 级别），让后续未写 `pcb` 的器件自动排得下、不在 `check` 报「伸出板外」。这只是工程必填板框，不决定原理图长相。
3. `[schematic]`：
   - `layout = "pages"`（必须用这个，**严禁 `build.py`**：旧单图全标签模式，丙实测在 flyback 上把 `SW` 与 `SEC_12V` 两段线共线重叠造成铜短接 `check` exit 1，还大面积侵入标题栏）。
   - `size = "A4"`（默认；遇到确因单块过高导致严重压字/分页不理想时可在后续轮次试 `"A3"`，A3 标题栏在右下，尺寸参数 TOML 无自动 A3 开关）。
   - `power = [...]`：把电路里**所有电源网络名**一个不落地写进去，特别是 `HVDC`、`SEC_12V`、`+3V3`、`5V` 以外的自定义电源名（参考工具内置只自动认 `VCC/VDD/VIN/VBUS` 等少数名，不写进 `power` 的非标电源名会落成网络标签而不是电源符号）。
   - `ground = [...]`：把所有地网络名写进去（`GND` 以及 `PGND`、`SEC_GND`、`AGND` 等全部列出，隔离地与非隔离地分开列准）。
   - 提醒：名单写全只是保证电源/地符号候选资格，参考 `pages` 仍可能在核心根线上打电源/地 `NET` 网标（工具无关闭开关），自审时用对象核对如实记录，别谎称 S-16 全过。
4. `[[footprints]]` 与 `[[symbols]]`（**先声明自建件，再在 parts 里引用**）：
   - 库 `lcsc` 件不写 `sym`/`fp`（除非特意用 `fp` 覆盖封装），自建符号/内置符号必须写 `sym`、`fp`；**`[[parts]]` 里绝不写 `ic` 或 `core` 键**（未知字段一律报错拒绝；`ic = true` 只写在 `[[symbols]]` 里）。
   - 自建 `[[symbols]]` 要写 `name`、`designator`（IC 写 `"U"`，连接器写 `"J"` 等）、`left`/`right`（或 `pins`）；需要它在 `pages` 里当核心让附件连线就靠左竖排时写 `ic = true`；注意自建符号是矩形符号体，变压器/光耦这类原生图形优先用库 `lcsc` 件（如果库里有且脚位对）。
   - 封装优先级：标准名 → `package` 形式 `[[footprints]]`（照 datasheet 推荐焊盘图填脚数/脚距/两排中心距/焊盘长宽/本体）→ 手写焊盘。标准名是典型值，用前用 `footprint <标准名>` 核对 datasheet。
5. `[[blocks]]`（**至少一个**）：每个块写 `name`、`title`、`regions`。
   - `group`/`blocks` 是**原理图分框 + PCB 自动排位区**：`title` 会作为块框标题显示在原理图上，写成简短达意的功能/流向说明（如 `"Input Protection"`、`"LDO 3V3"` 或简短中文，别写机械内部代号长前缀）。
   - **分块服务于读图**：把一颗核心 IC 和它强耦合的附件放在同一个块里；**不要**把主功率链或一条反馈链毫无理由地拆进多个块（跨核心/跨块的网络会被 `pages` 换成标签断开，块多了也容易出现块框紧凑间距仅 20 和流向交错）。块数按真实功能复杂度定，不机械凑多岛。
   - `regions = [[x0, y0, x1, y1]]` 画在 `[board] outline` 内部（毫米），留足面积；若报 `block X: no room left in its regions for …`，放大 `regions` 或给器件写 `pcb = [x, y]`。
6. `[[parts]]`（每个器件一段）：
   - 必填：`ref`（不重复）、`nets`（或 `nets = {}` 仅机械件）、`group`（必须是已定义块名）；来源三选一：库 `lcsc = "C..."`（且已确认在隔离库内）/ 库 `part = "<型号>"`（建议单独用不叠 `lcsc`）/ 自建或内置 `sym` + `fp`；有值给短 `value`（过长 `value` 如 `"4N60 (600V 4A NMOS)"` 极易压线压标签，`value` 写 `"4N60"` 就够，详细参数写进自评）。
   - `nc` 按 §3.2 纪律写。多单元库芯片只写**一个** `[[parts]]`，`nets`/`nc` 按完整物理脚号写全，工具自动分到各单元单独摆放。
   - `[[parts]]` **声明顺序会影响初始槽位**：按「功能块 → 主链信号流向 → 核心在前附件随后」的自然顺序写，定稿后不要无意义大改顺序（丙实测逆序 `[[parts]]` 让 MCU 9/9 器件全动、30/31 线变）。
   - `pcb`、`angle` 是 PCB 摆放参数（毫米、度），不写由工具自动排即可；原理图块位置与阅读方向由 `pages` 引擎定，**TOML 没有直接指定原理图器件 X/Y 或块的坐标字段**，不要编造 `sch_x`/`pos` 字段。
   - 注意 `[[texts]]` 是 PCB 丝印字（`layer = 3/4`），不会出现在原理图上，纯原理图不用写。

### 5.2 TOML 落盘自检（防语法错与 CRLF/BOM）

- **永远用 UTF-8 无 BOM + LF 二进制写入**（Python 示例）：

```python
import pathlib, tomllib
p = pathlib.Path(r"<B_ROOT>/design/design.toml")
text = "\n".join(toml_lines) + "\n"   # 你的 TOML 行列表
tomllib.loads(text)                     # 写盘前先内存解析，确认 TOML 语法合法
p.parent.mkdir(parents=True, exist_ok=True)
p.write_bytes(text.encode("utf-8"))     # 二进制写：保证 LF 且无 BOM
```

- **禁止**在 Windows 上用 `Set-Content`/`Out-File`/`echo >` 或 Python 默认 `open(p,"w")`/`write_text`（Windows 默认 `\r\n`，PowerShell 还可能加 BOM/UTF-16）写任何工程相关文件。虽然 `design.toml` 对 CRLF 的容忍未实测，原生 `.esch2`/`.epcb2` 一旦 CRLF/BOM 会让嘉立创读成空白并在关工程时删索引版本号（`S/SKILL.md:165`）——统一 LF 无 BOM 一劳永逸。

---

## 6. 生成命令与推荐参数（按场景选对，不混互斥参数）

设 `$exe = "D:/dsh/pcbclitool-re/tool/easyedatool/bin/easyedatool.exe"`，且 `$env:EASYEDATOOL_LIB` 已指向你的私有库。

### 6.1 首建 / 每轮干净整图重生成（首选，用于首轮封存与正式对比）

```text
<exe> gen <B_ROOT>/design/design.toml --out <B_ROOT>/proj/r00/<工程名> --no-pour --layout pages
```

- 每轮要整图重生成时建议用**新的轮次目录**（`proj/r00` → `proj/r01` → …）而不是反复覆盖同一目录：这样①首轮首稿原样保留、绝不覆盖失败件（`docs/draw-development-process.md:119`）；②不会受旧工程 `layout.toml` 或外部手改状态干扰；③方便对比相邻轮差异。
- **注意**：`--out` 会「`sch`、`pcb` 整个换掉，索引文件就地覆盖」（`gen --help`），所以绝不要 `--out` 指向任何已有真实工程或外部目录！
- 产物是文件夹工程：`<工程名>.eprj3` + `sch/.../*.esch2` + `pcb/PCB1.epcb2`（自动摆放未布线 PCB）。看 stdout 时：**自动 DRC 的「没连上 N / 飞线」是 PCB 飞线提示，不是原理图断线**；重点看首行 `位号藏起`、第二行 `原理图 N 页：出图框 A，压标题栏 B，重叠 C` 与末尾 `自动 ERC`。
- 自检阶段**不要加 `--no-drc`**（`gen` 的 `--no-drc` 会同时关掉自动 ERC 和接法检查，让你失去免费的 ERC 反馈）。

### 6.2 已有工程纯改值 / 微调重画原理图（可选迭代手段）

```text
<exe> gen <B_ROOT>/design/design.toml --out <B_ROOT>/proj/r00/<工程名> --schematic-only --layout pages
```

- **绝不同时写 `--no-pour` 和 `--schematic-only`**（实测互斥会失败，虽然 `--help` 没写）。
- 前提：目标工程与 `pcb/PCB1.epcb2` 已存在且器件封装都在板上（否则「板子上缺器件或封装就不干」）。优点：PCB 文件逐字节不动、沿用 Unique ID，纯改 `value` 实测零邻件位移；局限：改连接或增删件仍可能局部重排，且每轮覆盖同一工程不利于首轮封存——**正式送审首轮建议始终保留 §6.1 干净重生成的那份目录**。

### 6.3 严禁跑的命令（离线 B 侧黑名单）

`lib pull`（离线未授权时）、`lib link`、`lib new`/`build`/`assign`（除非任务书专门允许在私有库做）、`serve`、`view`（起窗口和本地 HTTP 后台；丙实测后台 `serve` 在本机报 `Error: 拒绝访问。 (os error 5)` 两次失败，且非授权不开 GUI）、`route`（会删光旧 PCB 走线重布）、`pour` / `pair` / `widen` / `tune` / `constraints`（带 `--write` 的全禁）、`fab` / `gerber` 相关导出（本双绘不考生产文件）、`repair`（只在确认无 EDA 打开且工程真坏了时由主代理决定，B 侧优先换干净新目录重 `gen`）、`import`（除非题面本身就是正式发给的 `.DSN` 专用导入要求且经主代理确认；`.DSN`/`.SchDoc` 的 `orcad`/`altium --out` 导入只有在题面向 A、B 双方提供同文件时才可用并须披露通道）。

---

## 7. 自检命令顺序与读数判读（每轮按此顺序跑）

下面所有 `<R>` 代指当前轮工程目录 `<B_ROOT>/proj/rNN/<工程名>`，`<TAG>` 代指轮次标签如 `r00`。所有命令设超时（单命令建议 ≤60–120s）并把 stdout/stderr/exit code 存到 `<B_ROOT>/checks/<TAG>_*.log`（用 UTF-8 LF 写日志）。

### 第 1 步：`gen` 回执与日志核对
- 跑 §6.1 命令，`exit` 必须为 `0`（非 0 先看 stderr/TOML 报错改 TOML，不要瞎试参数）。
- 记录 4 个数：首行 `器件 N … 位号藏起 H`、次行 `出图框 A，压标题栏 B，重叠 C`、`自动 ERC` 的 `致命错误 / 错误 / 警告 / 提示`。
- 合格目标：`H = 0`、`A = 0`、`B = 0`，`C = 0` 或把 `C > 0` 列出的具体碰撞条目当返工清单（自报 `C > 0` 仍 exit 0！）。

### 第 2 步：`check`（文件健康 + 原理图/PCB 自洽）
```text
<exe> check <R> --json <B_ROOT>/checks/<TAG>_check.json
```
- 通过判据（全满足才算这一步过）：退出码 `0`；stdout 含 `工程文件  没问题（换行、编码、记录格式、索引版本号）`、`网表` 行 `逐脚差异 0`、末行 `全部通过`。
- 若 `逐脚差异` 非 0：查符号脚号与封装焊盘号是否一一对应（库件一般不容易错，自建封装/自建符号最容易错脚号）。
- **记住盲区**：`check` 的 `逐脚差异 0` 只是「同一 TOML 的原理图和 PCB 自比一致」，**证明不了你的电路和题面/01 意图一致**！

### 第 3 步：`erc`（默认 ERC 必跑；`--pins` 作附加参考另算）
```text
<exe> erc <R> --top 0 --json <B_ROOT>/checks/<TAG>_erc.json
<exe> erc <R> --pins --top 0 --json <B_ROOT>/checks/<TAG>_erc_pins.json
```
- 第一条（默认口径）的通过判据：退出码 `0`，`致命错误 0、错误 0、警告 0`，末行 `全部通过`。
- 若退出码为 `1`（注意：**警告也是 exit 1**）：用 `--top 0` 看全部对象。逐条分三类处理：
  1. 真漏接/网名冲突/多网并线/脚焊盘不符 → **必须改 TOML 修到消失**；
  2. datasheet 明确 NC 的脚忘了写 `nc` → 核对依据后补 `nc`（与冻结意图同步升版说明）；
  3. 按 01 纪律故意保留的「未提及悬空脚」或源设计本身的单脚信号网 → **不改电气去凑 0**，在自评列出警告类别、对象数量与保留理由。
- 第二条（`--pins`）**单独记账**：它查库 `Pin Type` 类型冲突（默认关），常因上游库脚类型标错出现提示；逐条核 datasheet 后在自评写「附加 `--pins` 报告 N 条，其中属库元数据问题/真实电路问题的分别是…」，不与默认 ERC 计数混在一起。
- **严禁**用 `--rules` 里的 `[erc] levels` 把警告设成 `ignore` 来骗 exit 0。

### 第 4 步：`hookup`（看覆盖数，防「0 规则空转 exit 0」）
```text
<exe> hookup <R> --lib <B_ROOT>/lib --json <B_ROOT>/checks/<TAG>_hookup.json
```
- 先看 stdout 第一行 `写了规则的芯片 X 种` 与第二句 `工程里对上 Y 颗`，再看退出码和「错误/警告」。
- **若 `X = 0` 或 `Y = 0`（`lib pull` 拉来的件几乎总是这样）**：即使 `exit=0` 也**只能**在报告写「`hookup` 未覆盖（隔离库内无芯片接法规则），exit 0 为空转，不作为电路正确性证据」。只有 `Y > 0` 且「错误 0、警告 0」「全部对上」时，才可写「对已覆盖的 Y 颗库规则芯片 hookup 通过」。

### 第 5 步：`netlist` 导出并逐脚对 01 冻结意图（最重要的电气防错步）
```text
<exe> netlist <R> --format csv -o <B_ROOT>/checks/<TAG>_netlist.csv
```
- 读 CSV（每引脚一行，先看表头列名再写解析，不猜列顺序）。逐脚对比你 `stages/01-intent/expected_pins.json`：
  - 声明连接的脚：实际所在网络是否与期望网完全一致（同名连通的脚集合比对）；
  - 短接检查：有没有两个期望不同的网在图纸上被并成一个网（`erc` 多网络名也会报，交叉核对）；
  - `explicit_nc` 脚：是否确实未挂到任何业务网络；
  - `unmentioned` 未提及脚：是否**没有被接进任何电源/地/信号网**（混入 1 脚就是严重失败项）。
- 输出指标写进自评：`声明脚精确匹配 a/b`、错网脚清单（`位号.脚号: 期望网 → 实际网`）、未提及脚混入数（目标 `0`）。注意 CSV 里未连接的脚可能显示为空网或 `$` 开头的自动网号，归入「未连接」分类，不算电源信号网。

### 第 6 步：`render` 出原理图 PNG 并**逐张亲眼打开看**
```text
<exe> render <R> --view sch --page 1 -o <B_ROOT>/renders/<TAG>_p1.png
```
- **必须显式 `--view sch`**（默认是 `top` PCB 正面实物图！）。
- 多页时逐页指定 `--page 2`、`-o ..._p2.png` …（页数从 `gen` 的「原理图 N 页」或 `sch/` 下页文件数确认；从 1 开始数）。这样每个页码对应一个确定文件名，不依赖多页默认命名猜测。成功后 stdout 每页一行 `<路径> 第 N 页 WxH px`，确认文件确实存在且非空。
- **必须用图像查看工具（如 `read_image`）实际打开每一张 PNG 亲看**，只生成不打开 = 没做视觉自审。如果整页字太小，可用 `--ppmm` 提高分辨率重新输出到另一个文件名（或结合窗口局部定位），不要凭猜写读图结论。
- 注意：这是参考工具自带软件渲染器，**不是立创宿主原生渲染 PNG**；自评里必须写清「图为参考工具离线 render」。

### 第 7 步：`pdf` 留档（建议做）
```text
<exe> pdf <R> -o <B_ROOT>/renders/<TAG>_sch.pdf
```
- 矢量 PDF 每页一页、文字可搜索，便于 C/D 评审与人工对照检索（`--font` 默认带中文字体，中文块标题若乱码可显式指定系统中文字体路径）。

### 关于官方 `format validate` 与宿主三关（边界写清，不越权）
- 参考 `gen` 出的工程官方 `lceda-pro format validate` 在丙实测为 `error=0, warning=1`（`COMPANION_MISSING`：缺 `CANVAS` 画布配置）——这是参考格式的已知警告，**不要手改 `.esch2` 去补 `CANVAS`**（手改违反 `SKILL.md:317` 且下次 `gen` 会被冲掉）。
- 本阶段 B 侧交付**离线工程 + 自检证据**，宿主真实加载 → 保存 → 关闭磁盘重载 → `Protel2` 逐脚 → 原生 PNG 三关由后续主代理在**获准串行真机窗口**统一执行。B 侧不得自行开 bridge、动立创客户端或把离线 `render` PNG 称为原生三关通过。

---

## 8. 视觉自审清单与旗/网标对象核对（不拿渲染颜色猜）

### 8.1 用 `.esch2` 对象属性核对 S-16（已实测脚本，只读）

参考渲染器会把**电源旗文字也画成蓝色**，外观像蓝色网络标签（丙 critic 盲读曾因此误判）。判断一个网络到底是旗还是可见网标，必须读 `.esch2` 记录：旗是带 `ATTR key="Global Net Name"` 的组件，可见网络标签是 `WIRE` 上的 `ATTR key="NET"` 且 `valueVisible=True`。下面代码已在本机真实 LDO `.esch2` 实测跑通（精确读出旗组件合计 4 个（`GND`: 3 个、`VCC_3V3`: 1 个）和 3 个可见网标 `GND`/`VCC_3V3`/`VCC_5V`（各 1 处））：

```python
import json, pathlib

def sch_summary(page_file):
    p = pathlib.Path(page_file)
    docs, cur = [], None
    for ln in p.read_bytes().decode("utf-8").splitlines():
        if "||" not in ln:
            continue
        mp, _, rest = ln.partition("||")          # 只切第一个 ||
        try:
            m = json.loads(mp)
        except Exception:
            continue
        mt = m.get("type") if isinstance(m, dict) else None
        if mt == "DOCHEAD":
            cur = {"docType": None, "flags": {}, "visible_net_labels": {}}
            docs.append(cur)
        # 载荷：空串表示墓碑/删除记录，末尾可能有一个 |
        cand = rest[:-1] if rest.endswith("|") else rest
        pay = None
        if cand:
            try:
                pay = json.loads(cand)
            except Exception:
                # 容错：有些行尾带额外字符时用原始 JSON 解码器截第一个完整 JSON
                try:
                    pay, _ = json.JSONDecoder().raw_decode(rest.lstrip())
                except Exception:
                    pay = None
        elif rest == "":
            pay = {}
        if cur is None:
            cur = {"docType": "PREDOC", "flags": {}, "visible_net_labels": {}}
            docs.append(cur)
        if isinstance(pay, dict) and "docType" in pay and cur["docType"] is None:
            cur["docType"] = pay["docType"]
        if (mt == "ATTR" or (isinstance(pay, dict) and pay.get("type") == "ATTR")) and isinstance(pay, dict):
            k, v, vv = pay.get("key"), pay.get("value"), pay.get("valueVisible")
            if k == "Global Net Name":
                cur["flags"][str(v)] = cur["flags"].get(str(v), 0) + 1
            if k == "NET" and vv is True:
                cur["visible_net_labels"][str(v)] = cur["visible_net_labels"].get(str(v), 0) + 1
    return [d for d in docs if str(d["docType"]) == "SCH_PAGE" or d["flags"] or d["visible_net_labels"]]

page = r"<R>/sch/Schematic1/P1.esch2"   # 多页时遍历 sch/ 下所有页 .esch2（按 gen 输出清单）
for s in sch_summary(page):
    if str(s["docType"]) == "SCH_PAGE":
        print("PAGE", page, "flags:", s["flags"], "visible NET labels:", s["visible_net_labels"])
```

> 说明：脚本按页汇总 `Global Net Name` 计数（旗组件）与 `valueVisible=True` 的 `NET`（可见网标）；若同一 `docType` 非 `SCH_PAGE` 的内嵌库文档也出现在列表中，只看 `docType == "SCH_PAGE"` 的页记录（或对照 `gen` 输出的 `sch/.../*.esch2` 页文件清单逐文件跑）。对电源/地名单里的每个网，检查 `visible NET labels` 是否为 0：若不为 0，如实记录哪些电源地网存在可见网标（S-16 残余问题），不要改 `.esch2` 手删。

### 8.2 逐张 PNG 人眼/视觉自查清单

每页打开图后，逐项写下你的观察（好就是好，坏就写位置和原因）：
1. **逐岛说得清**：指着每一组/每个块，能否用一句话说清「这是什么电路（如降压反馈/整流滤波）、怎么接的、和 `expected_pins` 对不对得上」？说不清的那一块回去查连接或查 TOML。
2. **阅读流向**：信号/能量主方向是否顺畅（常规习惯左进右出、隔离电源原边在左副边在右）？有没有出现输入组在右输出组在左、原边开关管跑到变压器副边侧这类交错（丙 stock flyback 就犯过，直接视觉判废）？如果 `pages` 自动排成交错而你无法通过分块改善，如实判视觉未过、不强行自夸。
3. **岛内连线与断线标签**：同一核心和它的附件之间是否实线清楚？有没有本该一根短线连上的两端被拆成两个标签跳读？注意：参考跨核心/跨块天然爱用短桩标签，属工具特性，区分「工具固定跨核心标签行为」与「你的分块把本该在一起的链拆散了」。
4. **文字与遮挡**：对照 `gen` 自报的 `重叠 N` 明细，亲眼核对是否真有值字压线、网标压脚名/脚号、位号贴字；有没有 **90° 竖排网络标签**（参考在部分竖脚上会出竖网标，影响阅读）；位号是否全部可见（`位号藏起 0`）。
5. **框线与旗标**：块框线不要误看成导线（参考块间距很窄，容易看错）；电源/地旗有没有对称挂在该挂的位置（结合 §8.1 对象表核对，别只看蓝色）。
6. **器件极性与特殊图形**：二极管方向、LED 方向、电解/极性电容极性、光耦输入输出侧是否与电路功能一致（库里原生符号图形可看，自建矩形符号只能核脚号名和外部连线方向）。

---

## 9. 返工闭环、硬止损与首稿封存

### 9.1 返工怎么改（只改该改的层）

- **画法/版面/分块问题**（压字、重叠、块太碎、标题不直观、`value` 太长）：只改 TOML 的 `[[blocks]]`/`group`/`title`/`value`/`[schematic] size`，**不改电气 `nets`**，重跑 §6 与 §7 全链确认没有引入电气回归（对比上一轮的 `netlist` 对拍结果，声明脚必须保持全对或同步解释）。
- **电气连接笔误**（TOML 写错脚号或网名，和已冻结 `expected_pins` 不一致）：改 TOML `nets`/`nc` 对齐冻结意图，重 `gen` + 全自检。
- **01 意图本身设计错了**（查 datasheet 后确认原设计拓扑/选型有误）：修改 01 设计要给出具体 datasheet 依据，另存新版 `expected_pins_v2.json`（保留 v1 与哈希），更新 TOML 后完整重跑 02 自检（对齐「意图变从 01 重来、图纸变从 02 重来」，`draw-development-process.md:124`）。**绝不因为图碰巧画出来是这样就回头把期望表改成图的样子**。
- **源设计本身有问题**（复现题源原理图存在 `BOOT0` 脚功能冲突、缺上拉等）：不改源电气定义去「替源纠错」；作为设计变更只能写修改提案放进自评，等设计者/岳确认（`draw-development-process.md:99`）。

### 9.2 两轮硬止损（严禁「再试最后一个参数」续命）

- 同一视觉/机器拒因（例如某种网标、某处流向交错、某个顽固重叠）**连续两轮修改都没有新证据改善**，或确认需要参考 TOML 不存在的开关（如强制关掉核心根线网标、强制全铜跨核心走线、改块间距 ≥100）才能消除时 → **立即停止改参数续跑**。
- 停下后做三件事：① 保留当前最佳一轮（及原始首轮）全部产物；② 在自评中如实列出残余缺陷、对应命令输出和渲染图位置；③ 状态按实写 `submitted`（图已成但带已披露残余问题送审）或 `blocked`（工程都没成），绝不靠改 `src/`、改参考 exe、改库原文件或手改 `.esch2` 来假装过闸。
- 遵守预算：任务书给你的步数/时间/token 上限是停止线，接近上限时按现状封存交回（附已完成内容、真实读数、剩余问题与下一步最小动作），不扩项续命。

### 9.3 首稿封存（评审前必做，失败件也封存）

一旦首轮完整工程产出并完成自检（或你在受阻/超预算/两轮止损点终止），**在做任何后续修订之前先封存首轮**：

1. 把首轮 `design.toml`、`easyedatool.toml`、`expected_pins.json`、`assumptions.md`、自检输出 JSON/CSV/日志、全部原理图渲染 PNG、PDF 复制进 `<B_ROOT>/stages/seal/r0/`（或在 `<B_ROOT>/stages/seal/r0/` 放一份清单指向 `proj/r00/...` 原目录并记录 SHA-256，**推荐物理复制小文件 + 对工程目录做 SHA-256 清单**）。
2. 生成 `MANIFEST.sha256.json`：列出封存包内每个文件的相对路径、字节数和 SHA-256，以及**工程目录内 `.eprj3` 和 `sch/*.esch2` 的 SHA-256**（工程容器只留在本地目录供评审读取，**绝不 git add 进仓库**——R4 保密纪律）。
3. 写 `SELF_REVIEW.md`（自评报告），至少包含：
   - 运行环境：`easyedatool --version` 输出、exe SHA-256、`EASYEDATOOL_LIB` 隔离库路径与库内件数、模型/上下文若平台给出则填；
   - 预算与耗时：总墙钟耗时、各阶段耗时、模型步数/工具调用计数（有 usage 则附 input/output/cacheRead/cacheWrite）；
   - 命令→原始摘要行→退出码表：§7 每一步的实际命令、退出码、关键 stdout 原句（`check` 的 `逐脚差异 0`/`全部通过`、`erc` 致命/错误/警告计数、`hookup` 覆盖种数与颗数、`gen` 页数与重叠/藏位号数）；
   - 逐脚核对读数：对 `expected_pins` 的精确匹配数/总数、错网清单、未提及脚混入数（必须为 0 才合格，非 0 如实标红）、显式 NC 数；
   - 旗/网标对象统计（来自 §8.1 脚本）与逐页视觉自评结论；
   - **干预与工具改动声明**：人工/外部提示次数（自主首稿必须为 `0`）、是否改过库元数据（默认应为否；若任务书特别授权改了私有库副本 `designator`，逐文件列出原值→新值）、是否依赖任何评测期新改工具；
   - `assumptions` 与 `nc` 依据清单、等价/替代选型清单与依据；
   - **已知残余问题与未做项**：明确写「未做立创宿主加载/重载 Protel2/原生 PNG 三关（本阶段 B 侧未授权）」，离线 render 与 `check` 不等于交付三关通过。
4. 后续若进入迭代轮次，另建 `seal/r1/`、`proj/r01/` 等新目录，**绝不覆盖 `seal/r0/` 与 `proj/r00/`**。
5. 交卷给主代理时只交「封存路径 + `MANIFEST.sha256.json` 哈希 + `SELF_REVIEW.md` 摘要 + 当前状态（`submitted`/`blocked`/`needs_user_decision`/`needs_more_evidence`）」，由主代理安排全新上下文的 03 / C / D 独立审查。

---

## 附：一页速查命令链（在 `<B_ROOT>/checks` 目录下执行）

```powershell
$exe = "D:/dsh/pcbclitool-re/tool/easyedatool/bin/easyedatool.exe"
$env:EASYEDATOOL_LIB = "<B_ROOT>/lib"
$B = "<B_ROOT>"
$P = "$B/proj/r00/<工程名>"
# 1. 首建（--no-pour 不配 --schematic-only）
& $exe gen "$B/design/design.toml" --out $P --no-pour --layout pages
# 2. check / erc / hookup / netlist（全写显式输出路径）
& $exe check $P --json "$B/checks/r00_check.json"
& $exe erc $P --top 0 --json "$B/checks/r00_erc.json"
& $exe erc $P --pins --top 0 --json "$B/checks/r00_erc_pins.json"
& $exe hookup $P --lib "$B/lib" --json "$B/checks/r00_hookup.json"
& $exe netlist $P --format csv -o "$B/checks/r00_netlist.csv"
# 3. 原理图 PNG（按页数逐页指定 --page 与唯一 -o；多页页码从 1 数）
& $exe render $P --view sch --page 1 -o "$B/renders/r00_p1.png"
# 4. PDF 留档
& $exe pdf $P -o "$B/renders/r00_sch.pdf"
```

- 纯改值后想只重画原理图：另用 `gen "$B/design/design.toml" --out $P --schematic-only --layout pages`（**去掉 `--no-pour`**），跑完仍要重跑 `check` 确认 `逐脚差异 0` 与 PCB 哈希未变。
- 写完任何文件用回收站纪律：不直接 `rm`/`Remove-Item` 删除任何目录；要保留失败轮次本就不删，确实需要清理自己临时文件时按任务书规定的 Windows 回收站 API 处理，或干脆不清理留给主代理回收。
