# G01 报告：参考 Agent 流程与 B 侧独立绘图作业法拆解（easyedatool 0.3.1）

> 批次：`draw-gen-s1` / 任务 `draw-gen-s1-g01`（只读调研，不写代码、不出图）
> 任务 worktree：`E:/boardwise/.tmp_wt/draw-gen-s1-g01`，分支 `task/draw-gen-s1-g01`，基线 `cfd112e920d2ba9ddf78058951fe9c57463c98ac`
> 唯一写入目录：`docs/verification/draw-gen-s1/G01/`（本文件 `REPORT.md`、`B_SIDE_PLAYBOOK.md`、`evidence_notes.json`）
> 纪律声明：全程零 `src/`、`tests/` 改动；零外部参考目录写入；零联网；零 bridge/真机/GUI 操作（岳的 5 个 GUI PID `7204,12820,36304,37816,48884` 未碰）；只运行了 `easyedatool.exe --version` 与各子命令纯只读 `--help`（`--help`/`--version` 只打印帮助/版本后退出，不写工程文件、不联网），其余证据全部来自磁盘文件只读阅读。

## 0. 版本基线、一手资料清单与路径约定

- 参考二进制：`D:/dsh/pcbclitool-re/tool/easyedatool/bin/easyedatool.exe`
  - 字节数：`36,623,872`；SHA-256：`639941244fe28529b194dbd7e31a8bf5833a0bf509c946cf9c29263c06480991`（与 `docs/draw-development-process.md:318` 记录一致）。
  - `easyedatool --version` 实测：`exit=0`，stdout 原文 `easyedatool 0.3.1`。
  - `D:/dsh/pcbclitool-re/tool/easyedatool/VERSION` 原文（5 行 LF 无 BOM）：`easyedatool 0.3.1`、`CLI_source 9b4a20f1f05eb27811c276ca791924bd8e3bd23e`、`VIEWER_source 9b4a20f1f05eb27811c276ca791924bd8e3bd23e`、`public_docs 5ecbd8ee20fcb656e9cbfadce02719f7952fd97e`、`platform windows-x64`。
- SOP 与发行目录两份文件关系：`D:/dsh/pcbclitool-re/src/skill/` 下的 `SKILL.md`、`AGENTS.md`、`INSTALL.md`、`references/design-format.md` 在磁盘上是 CRLF（如 `SKILL.md` 363 行全 CRLF、SHA-256 `9630f221…`），而 `tool/easyedatool/` 下对应发行副本是 LF（363 行全 LF、SHA-256 `a5055730…`）；**将 CRLF 归一成 LF 后逐字节相同，行号完全一致**。本报告统一引用 `src/skill/` 相对路径与行号（记作 `S/` 简写，下文 `S/SKILL.md:165` 即 `D:/dsh/pcbclitool-re/src/skill/SKILL.md` 第 165 行），同样行号适用于 `tool/easyedatool/` 副本。
- 参考文件哈希实测（UTF-8 无 BOM）：
  - `S/SKILL.md`（363 行）：`9630f221d5e3b1e5922db2e1a8c1fbb11784c782b3e2ea2332021a5bd60be2ff`
  - `S/AGENTS.md`（5 行，原文「给 AI 的使用说明在 `SKILL.md`，动手前先读它」，行 3-5）：`fea68f9051f16468cb795255ed2a7a2c297635eb287ca1375590e794a5a0a256`
  - `S/INSTALL.md`（83 行）：`32d5067fc11f93905d9cc287cb301a425d5df835bb126560ea1220f3bf81c132`
  - `S/references/design-format.md`（546 行）：`23473fa0f017d2784d54c793384ea8173f8f08561c053d11ac27e129f1372e9a`
  - `S/references/commands.md`（1090 行，文件头注明「由 `tools/package.py` 从各命令的 `--help` 生成，别手改」，第 3 行）：`6ada6a94a12b969ff569683fe8443ac62228fc68972a88ac865bc07293f7dadd`
  - `S/references/eda.md`（44 行）：`6b7ceb3510221514c0e6a95bcf19d9a23d448270a7d49b632699cfd52c83f048`
  - `S/references/smps-pfc-llc.md`（92 行）、`S/references/transformers.md`（72 行）。
  - 示例：`S/examples/demo.toml`（127 行）、`S/examples/easyedatool.toml`（2 行：`[lib]` / `path = "lib"`）、`S/examples/mp157demo.toml`（3472 行）。
- 丙校准（`ref-calib-1226`）本地产物（只读引用，行内代码路径，不作 GitHub 链接，工程容器不入 git）：
  - 跟踪报告：`docs/verification/ref-calib-1226/REPORT.md`（下文简称 `丙报告`）及 `docs/verification/ref-calib-1226/metrics/c2_supplementary_probes.json`。
  - 本地脚本与日志：`E:/boardwise/.tmp_ref_calib/setup_lib_and_plan.py`、`smoke_ldo2.py`、`run_supplementary_c2.py`、`run_supplementary_c2_v3.py`、`run_supplementary_c2_v4.py`、`toml/flyback__pages_erc.toml`、`logs/*.txt`、`lib/symbols/*.json`（仅作只读复盘证据，非本批产出）。

### 0.1 `--help` 实测关键结果（严禁凭记忆写参数）

| 实测命令 | 退出码 | 关键原文/事实 |
|---|---|---|
| `easyedatool --help` | 0 | `Commands:` 段实测共 52 个条目（含末尾 `help` 子命令）；**没有 `pages` 子命令**；全局选项只有 `--no-drc`、`-h, --help`、`-V, --version` |
| `easyedatool pages --help` | **2** | stderr/stdout 报错原文：`error: unrecognized subcommand 'pages'`、`tip: some similar subcommands exist: 'place', 'pads'`、`Usage: easyedatool.exe [OPTIONS] <COMMAND>` |
| `easyedatool gen --help` | 0 | `Usage: easyedatool.exe gen [OPTIONS] --out <OUT> <DESIGN>`；选项仅 `--no-drc`、`--out <OUT>`、`--keep-fills`、`--no-pour`、`--schematic-only`、`--layout <LAYOUT>`；**无 `--lib`、无 `--no-pcb`** |
| `check --help` / `erc --help` / `hookup --help` / `render --help` / `pdf --help` / `view --help` | 全 0 | 精确选项见 §4 逐项表，已逐项与本报告命令核对 |
| `netlist --help` / `footprint --help` / `orcad --help` / `altium --help` / `repair --help` | 全 0 | 选项见 §1、§4 |
| `lib --help` / `lib pull --help` / `lib search --help` / `lib list --help` / `lib status --help` / `lib build --help` / `review --help` / `import --help` | 全 0 | 选项见 §2、§5 |

`gen --help` Options 段实测原文：

```text
Options:
      --no-drc           改板子的命令和嘉立创旧工程导入跑完不自动查 DRC（gen 也不查原理图 ERC 和接法）
      --out <OUT>        工程文件夹：sch、pcb 整个换掉，索引文件就地覆盖
      --keep-fills       保留 EDA 算好的铺铜填充（不自己算）：EDA 里重建铺铜并保存后再跑一次，除填充外 EDA 的 PCB 必须和生成的一模一样
      --no-pour          不算铺铜填充（默认照 EDA 的规则算好写进工程）
      --schematic-only   只重画原理图，PCB 一点不动（布线、铺铜都留着）：原理图器件沿用板子上的 Unique ID 和封装 id，EDA 照样配对。板子上缺器件或封装就不干
      --layout <LAYOUT>  原理图排版，盖过设计文件里的 [schematic] layout：pages（分页，芯片附件连实线）或 build.py（一张图、短线加标签）
  -h, --help             Print help
```

`gen --help` 中 `--layout` 原文给出两个合法值：`pages`（分页，芯片附件连实线）与 `build.py`（一张图、短线加标签）。`--no-pour`、`--keep-fills`、`--schematic-only` 在 `--help` 里未写互斥说明，互斥关系来自丙实测（见 §1.2 与 §5）。

---

## 1. 问题 1：Agent 完整作业链（从需求到原理图工程）

### 1.1 参考 SOP 让 Agent 怎么一步步做

参考 SOP 的总纲不是「操作 EDA 点鼠标」，而是**写一份设计文件（TOML/JSON），让离线 Rust 工具一次性生成文件夹工程（`.eprj3` + `sch/*.esch2` + `pcb/*.epcb2`）并跑检查**（`S/SKILL.md:51`：「画板不用操作 EDA 客户端：写一个**设计文件**（器件、网络、位置），工具生成原理图和 PCB、布线、铺铜、检查，结果都是文字报告」）。

SOP 规定的阅读顺序与每步输入/命令/反馈/迭代：

1. **加载入口 SOP 与确认版本**：`S/AGENTS.md:5` 规定「给 AI 的使用说明在 `SKILL.md`，动手前先读它」；`S/INSTALL.md:75` 强调「不要只复制一个 SKILL.md，遗漏命令说明、示例和元件库」；`S/SKILL.md:79` 要求先用 `easyedatool --version` 确认版本，`S/SKILL.md:61-69` 指明程序在 `bin/easyedatool.exe`、参数全集看 `--help` 与 `references/commands.md`（`commands.md:3` 声明由 `tools/package.py` 从 `--help` 自动生成）。
2. **按需读参考资料**：写设计文件前读 `references/design-format.md` 并照 `examples/demo.toml` 改（`S/SKILL.md:66`）；和运行中的嘉立创 EDA 客户端配合时读 `references/eda.md`（`S/SKILL.md:68`）；涉及开关电源 PFC/LLC 时读 `references/smps-pfc-llc.md`（`S/SKILL.md:101`），涉及变压器时读 `references/transformers.md`（`S/SKILL.md:89`）。注意后两份主要讲**电气设计资料、磁件规格书、3D 来源与 PCB 版图专项规则检查**，并不提供「自动设计电路拓扑/绕组」的命令（详见 §2.5）。
3. **写设计文件 TOML（核心输入）**：SOP「画一块新板」（`S/SKILL.md:215-233`）第 1 步要求：
   - 写板框 `[board] outline`（毫米）；选符号：芯片/连接器可用自建 `[[symbols]]`（`left`/`right` 两列引脚），阻容感/二极管/LED/测试点用内置 `RES` `CAP` `IND` `DIODE` `LED` `TEST_POINT`（`S/SKILL.md:219`）；或者更直接地按 `lcsc`/`part` 用公司库件（`S/references/design-format.md:324-325`）。
   - 封装按顺序选：① 标准名写进 `fp`（`footprint list` 列全部，内置 `R0603`/`C0603`/`R0402`/`C0402` 等）→ ② `package` 形式 `[[footprints]]` 填数据手册推荐焊盘图数字 → ③ 不规则连接器手写每个焊盘（`S/SKILL.md:220`、`design-format.md:189-193`）。
   - 每个器件 `[[parts]]` 写 `ref`、`sym`、`fp`、`value`、`nets = { 脚号 = "网络名" }`、`group`，或库件写 `lcsc`/`part`；**`group` 每个器件都要写，至少定义一个 `[[blocks]]`**（`S/SKILL.md:221`）。
   - 位置：芯片/连接器/大器件给 `pcb = [x, y]`（毫米）和 `angle`，小阻容可不给、在块 `regions` 自动排（`S/SKILL.md:222`）——这是 PCB 坐标，不是原理图手摆坐标。
   - SOP 强调整条链最容易错的是封装且工具查不出与真器件是否匹配（`S/SKILL.md:225`），须按「封装检查单」用 `easyedatool footprint <标准名>` 量出脚间距/两排中心距/焊盘尺寸对照 datasheet land pattern（`S/SKILL.md:239-242`）。
4. **生成**：`easyedatool gen 设计.toml --out <工程文件夹>`（`S/SKILL.md:226`）。设计文件写错会直接报错并指出哪一项（未知符号、脚号不在符号上、位号重复、未知字段等），改了再跑。`[schematic]` 未写 `layout` 时默认就是 `pages`（`design-format.md:514`）。
5. **核对**：`easyedatool check <工程文件夹>`，再 `easyedatool erc <工程文件夹>`；SOP 注明 `gen` 跑完已自动查过一遍 ERC（`S/SKILL.md:227`，实测 `gen` stdout 末尾打印 `自动 ERC（…）：致命错误 0、错误 0…`）。需要查接法时跑 `easyedatool hookup <工程文件夹> [--lib <库>]`（`S/SKILL.md:192,252`）。
6. **（仅当连 PCB 一起做时）规则文件 → 布线 → DRC → 生产文件**：复制 `examples/demo.rules.toml` 写 `[nets] pour` 和 `power` 与 `[[keepout]]` → `route <工程> --rules 规则.toml` → `drc <工程> --rules 规则.toml` → `fab`/`bom`/`pdf`，看图用 `render`（`S/SKILL.md:228-231`）。
7. **失败迭代闭环**：`S/SKILL.md:233` 原话「改了电路就改设计文件、从第 2 步重来（`gen` 会清掉布线）。设计文件里写了 `[project] time` 的话，同一份设计每次生成的文件一模一样，git diff 只显示真改动」。各类报错的精确改法在 `S/SKILL.md:262-271`「不成功时」（详见 §4）。

### 1.2 「纯原理图」路径 vs「连 PCB 一起 gen」路径（精确命令与互斥参数）

实测最重要的纠偏：**`pages` 不是子命令**（`easyedatool pages --help` 返回 `exit=2`、`error: unrecognized subcommand 'pages'`）；「`pages` 流程」在参考 0.3.1 CLI 里指的是 `gen` 的 `--layout pages`（或 TOML `[schematic] layout = "pages"`）。另外，**从 TOML 新建工程时没有 `--no-pcb` 开关**：`--schematic-only` 的 `--help` 原义是「只**重画**原理图，PCB 一点不动」，即只作用于**已经存在 PCB 的工程**。

下面把四条相关路径分开（参数全部经 `--help` 实测）：

#### 路径 A：TOML 首建「原理图为目标」的 `pages` 工程（B 侧双绘主路径）

```text
easyedatool gen <设计.toml> --out <工程目录> --no-pour --layout pages
```

- 依据：`--layout pages` 对应 `gen --help` 与 `design-format.md:514,521`；`--no-pour`（`--help`：「不算铺铜填充（默认照 EDA 的规则算好写进工程）」）省去铺铜计算。
- **首次生成不要加 `--schematic-only`**：`--help` 写明「板子上缺器件或封装就不干」，它是重画既有工程 PCB 配对件原理图的开关。丙 C1 主臂 17 次首建全部用 `gen <toml> --out <out> --no-pour`（`--layout` 不写时默认即 `pages`；见 `.tmp_ref_calib/logs/ldo__pages_erc__gen.txt:1`、`flyback__pages_erc__gen.txt:1` 与 `smoke_ldo2.py:62`），全部 `exit=0`。
- 实际产物（`logs/ldo__pages_erc__gen.txt:6-10` 原文）：目录下有 `<工程名>.eprj3`、`sch/Schematic1/Schematic1.ecfg`、`sch/Schematic1/Schematic1.evar`、`sch/Schematic1/P1.esch2`，**同时也生成 `pcb/PCB1.epcb2`**（器件已自动摆进板框的 PCB，无走线、无铺铜填充）。因此「TOML 纯原理图流程」准确说是「**只消费原理图、不布 PCB 的 `gen` 流程**」，不是磁盘上没有 `.epcb2`。
- 首行与版面行（实测 `ldo__pages_erc__gen.txt:4-5`）：`<路径>：器件 4，符号 11，封装 12，网络 3，原理图连线 8，位号藏起 0（用时 30 ms）`、`原理图 1 页：出图框 0，压标题栏 0，重叠 0`。
- 自动检查输出怎么读（`ldo__pages_erc__gen.txt:11-22` 与 `flyback__pages_erc__gen.txt:15-30` 原文）：
  - 默认有 `自动 DRC（…，--no-drc 关掉；细看 easyedatool drc）：没连上 10；…` 并列出 `GND U1.1 没连上，飞线到 C1.2 (16.70, 65.00)`。**这是未布线 PCB 的焊盘飞线「没连上」，不是原理图断线**（`丙报告:121` 明确澄清；PCB 焊盘网络与原理图是一致的，`check` 逐脚差异 0）。
  - 随后是 `自动 ERC（…）：致命错误 0、错误 0、警告 3、提示 0（单引脚导线 2 条 2 个，引脚悬空 1 条 2 个）` 及具体警告（如 flyback 的 `导线 VFB_NF 是单网络，仅连接了一个元件引脚`、`发现元件引脚悬空…T1.2、T1.5`）。**即便有 `重叠 4` 或 ERC 警告，`gen` 退出码仍是 0、文件照常落盘**（`丙报告:42`）。
- `--no-drc` 的位置与副作用：`--no-drc` 既可作全局选项写在子命令前（`easyedatool --no-drc gen …`，见 `S/INSTALL.md:65` 与 `.tmp_ref_calib/smoke_ldo.py:70`），也在 `gen --help` 选项列表里（写在 `gen` 后同样被 clap 接受）。但 `gen --help` 明确写「**gen 也不查原理图 ERC 和接法**」：加 `--no-drc` 会把自动 ERC 也关掉（`丙报告` 对比了 `pages_erc` 与 `pages_nodrc` 两臂，`.esch2` 逐字节相同但 stdout 少了 ERC 反馈，`docs/verification/ref-calib-1226/REPORT.md:41`）。因此自检阶段推荐**保留默认 ERC**，只有刻意做「ERC 开/关确定性对照」时才加 `--no-drc`。

#### 路径 B：已有工程上只重画原理图（局部迭代/改值/换图框排法）

```text
easyedatool gen <设计.toml> --out <已有工程目录> --schematic-only --layout pages
```

- 依据：`S/SKILL.md:295` 原文「板子布好了，只重画原理图：`easyedatool gen 设计 --out <工程> --schematic-only`（加 `--layout pages`）。只换原理图，PCB 一个字节不动，器件沿用板子上的 Unique ID 和封装 id；跑完 `check` 要『逐脚差异 0』」；`design-format.md:524` 也说它用于「换图框、改排法后用」。
- 互斥参数（`--help` 未写、丙实测铁证）：**`--schematic-only` 与 `--no-pour` 不可同传**。丙首版脚本 `run_supplementary_c2.py:111` 传 `['gen', tpath, '--out', proj, '--no-pour', '--schematic-only']` 失败；修正版 `run_supplementary_c2_v3.py:111` 与 `_v4.py:111` 改为 `['gen', str(tpath), '--out', str(proj), '--schematic-only']`（去掉 `--no-pour`）后成功，`丙报告:117` 明确记录「`--schematic-only`（与 `--no-pour` 互斥，不可同传）改值最优」。对应实测回执（`docs/verification/ref-calib-1226/metrics/c2_supplementary_probes.json:8-18`）：`genSchematicOnlyRc: 0`、`pcbByteIdentical: true`、`otherPartsMovedCount: 0`、`wireSegmentsUnchanged: 13/13`，stdout 原文 `只写了原理图 1 页（器件 4，沿用板子上的 Unique ID 4 个、封装 id 0 个），PCB 没动`。
- 边界：若 PCB 被删掉、板子缺器件或缺封装，`--schematic-only` 拒绝执行（`gen --help` 原文「板子上缺器件或封装就不干」）。纯改值最稳（0 邻件动），但插入新件或改连接仍会重排部分旧件与走线（`丙报告:113-118`：表首插 C99 使 LDO 1/4、flyback 3/19 旧件移动；逆序 `[[parts]]` 使 MCU 9/9 全动）。

#### 路径 C：连 PCB 一起 `gen`（参考 SOP「画一块新板」完整默认流程）

```text
easyedatool gen <设计.toml> --out <工程目录>
easyedatool check <工程目录>
easyedatool erc <工程目录>
easyedatool route <工程目录> --rules <规则.toml>
easyedatool drc <工程目录> --rules <规则.toml>
easyedatool pdf <工程目录> -o <输出.pdf>
```

- 默认即算铺铜填充并写进工程（`gen --help` `--no-pour` 说明）、默认跑自动 DRC + ERC + 接法检查（`S/SKILL.md:183,227`）。`route` 会「删掉全部旧走线、过孔和铺铜填充…重新布线」并写回 `.epcb2`（`easyedatool --help` 的 `route` 说明、`S/SKILL.md:158` 规矩 2：「`route` 只用在生成的板子上，或者用户明确要全板重布」）。
- **双绘选型裁决**：阶段一双绘按 `docs/draw-development-process.md:116` 规定「B = 参考侧 Agent，用 `easyedatool` `pages` 流程独立画整图」，考的是**原理图**而非 PCB 布线，故 B 侧主路径应走路径 A（首建 `gen --no-pour --layout pages`）+ 必要时路径 B 迭代，**不主动跑 `route`/`pour --write`/`fab`**，避免把 PCB 飞线 DRC 噪声当原理图问题去改电路、也避免覆盖无关板级几何。

#### 路径 D（特殊题面才可用）：从现成原理图文件导入「只有原理图」的工程

- 实测 `orcad --help` 与 `altium --help` 原文明确写了 `--out <OUT>`：`转成嘉立创EDA工程（文件夹工程 .eprj3，只有原理图），写到这个文件夹（要空文件夹，或上次导入的同名工程）`。命令：
  - `easyedatool orcad <输入.DSN> --out <空目录>`（另有 `--netlist <csv>`、`--name <NAME>`、`--json <JSON>`）
  - `easyedatool altium <输入.SchDoc> --out <空目录>`（另有 `--netlist <csv>`、`--name <NAME>`）
- SOP 用法与判据（`S/SKILL.md:303-304`）：OrCAD 先看不带 `--out` 的摘要要「读不了的：0 处」才算读全（报 `no pages to import` 说明给的是库文件 `.OLB` 或读不懂），再 `--out` 看「连接自检」要「断开的网络 0，短到一起的 0」，再 `render <工程> --view sch` 对照原图；Altium 同样看「断开的网络 0，短到一起的 0」并注意网络名大小写差异（`:303`）。这两条路径也解释了 `gen` 参数名 `--layout build.py` 的历史来源（旧脚本核对模式，`design-format.md:515`）。
- **公平性约束（硬）**：只有当正式题面**本身向 A、B 双方同样提供 `.DSN` / `.SchDoc` 文件**时才允许 B 走此导入路径；若题面只给图片/PDF 或自然语言，B 绝不能去岳封存原件目录找 `.DSN` 来导入（违 `docs/draw-development-process.md:113,117` 同题面与不互喂纪律）。用了导入路径必须在台账披露「通道 = orcad/altium 导入转换」而非 TOML 自主建模。

### 1.3 每次反馈后改什么（迭代映射）

- `gen` 直接报错（退出码非 0）：照报错改 TOML。`design-format.md:8` 规定「不认识的字段一律拒绝」；常见报错原文在 `S/SKILL.md:264`：`unknown footprint X`（换标准名或补 `[[footprints]]`）、`U1: group "" is not one of the blocks`（补 `group` 或定义 `[[blocks]]`）、`block X: no room left in its regions for R5`（放大 `regions` 或给器件显式 `pcb` 坐标；`design-format.md:304`）。若报 `no pin N on symbol`（`design-format.md:331`），说明 `nets`/`nc` 的脚号不在符号上。
- `gen` 成功但版面计数非 0（`出图框`、`压标题栏`、`重叠` 非 0，或 `位号藏起` 非 0）：不能当通过（详见 §3、§4），通过合并/调整 `group` 功能块划分、缩短过长的 `value` 文本（如把 `"4N60 (600V 4A NMOS)"` 缩短为 `"4N60"`）、必要时把 `size` 从默认 `A4` 改为 `A3`（`design-format.md:516`）后重跑路径 A（或已有工程用路径 B）。
- `check` 逐脚差异非 0：SOP 指出「多半是脚号和焊盘号没对上（封装少了这个号，或符号脚号写错）」（`S/SKILL.md:265`）——改 `fp` 封装或 `[[symbols]]`/`nets` 脚号，不改网名糊弄。
- `erc` 报错/警告：按 §4.2 的「悬空→核对 datasheet 决定 `nc` 或补 `nets`；多网络名→改网名」处理。
- `hookup` 报错：按 `S/SKILL.md:270`，照报出的脚和数据手册出处页码核对是否两脚对调/电源脚接错/缺外围 L/C；只有确认是库规则本身写错时才改库规则且「请用户审」（B 侧离线作业不改共享库规则）。
- 局部只改文字位置：SOP 给了 HTTP `POST /api/edit/sch` 的 `caption` 操作（`S/SKILL.md:168` 原文 JSON：`{"op":"caption","page":1,"part":"J1","at":[300,-600],"to":[250,-640]}`，加 `"value":true` 移值；先 `/api/edit/start` 后 `/api/edit/done`）。但丙实测本机 `easyedatool serve` 两次均 `exit=1`、`Error: 拒绝访问。 (os error 5)`，HTTP 从未连通，`caption`/`SchOp` 全部 `[U]` 未证（`docs/verification/ref-calib-1226/REPORT.md:15,120`），且本批/本阶段禁 `serve`。**结论：B 侧离线自审不依赖 `caption`/`serve`，图面问题一律改 TOML 重 `gen`**。
- 人在自家预览窗口改过原理图后的保护机制：手改画法存在 `<设计>.layout.toml` 的 `[sch]` 段（注意 `commands.md` 与 `gen --layout` 的 `[schematic]` 不是一回事；`easyedatool --help` 的 `layout` 命令说明明确写「和 `gen --layout` 的原理图排版无关」）。有 `[sch]` 时 `gen` 照人手画法回放并自动对账设计文件改动（`S/SKILL.md:299`、`S/INSTALL.md` 与 `layout --help` 描述）；SOP 明确警告「别为了重新排版去跑 `layout --forget-sch`（人画的全没了），要的话先问用户」（`S/SKILL.md:299`）。外部在嘉立创或二进制手改 `.esch2` 而不进 `[sch]` 时，下一次 `gen` 会告警「上次生成以后，原理图 … 在外面（嘉立创里？）改过，这次照设计文件重写」并**冲掉手改**（`S/SKILL.md:299`；丙实测 `丙报告:119`）。故 B 侧纪律：要么纯 TOML→`gen` 闭环，要么若使用了窗口交互必须先读懂 `edits.log`/`layout.toml`，绝不混用外部二进制手改 `.esch2`。

---

## 2. 问题 2：需求 → 电气输入的建模规则

### 2.1 TOML 顶层骨架与「即使只画原理图也必须写 PCB 相关表」

- 格式：扩展名 `.json` 按 JSON 读，其余按 TOML 读，结构相同（`design-format.md:7,528`）。**写错/多写字段名会直接报错**（`design-format.md:8`：「写错字段名会报错（不认识的字段一律拒绝），照报错改就行」）——这决定了绝不能往 `[[parts]]` 塞 boardwise 的 `core` 或 `ic`。
- 单位：板上坐标/尺寸一律毫米、y 向上；自建符号 `[[symbols]]` 的引脚坐标是 EDA 原理图单位（10 mil），`left`/`right` 写法连接点固定在 `x = -50 / +50`、间距 10（`design-format.md:10,161-162`）；封装内焊盘用封装自己的 `unit`（默认毫米，可选 mil，`:10`）。
- 必填顶层表（`design-format.md:18-27`）：`[project]`（`:20`）、`[board]` 板框（`:21`）、`[[blocks]]` 至少一个（`:25`）、`[[parts]]`（`:26`）。`[schematic]` 可选（`:32`）。
- **纯原理图最小骨架含义**：即便只想出原理图，也必须给 `[board] outline`（可给一个合理大小的矩形毫米轮廓，如 `[[0,0],[200,0],[200,150],[0,150]]`）和至少一个 `[[blocks]]`，且每个 `[[parts]].group` 指向存在的 `blocks.name`（`design-format.md:299`、`S/SKILL.md:221,264`）。板框大小会影响 PCB 自动排位/出界检查（`check` 报伸出板外），所以 `outline` 不要给得比器件总面积还小——参考丙 LDO 4 件给了 `[0,0,120,90]`、flyback 19 件给了 `[0,0,300,220]`（`smoke_ldo2.py:24`、`toml/flyback__pages_erc.toml:6`）。

### 2.2 器件选型与 `[parts]` 三种写法、库索引与离线缓存、缺件处理

#### （a）三种器件来源写法（字段白名单）

1. **公司元件库（PartsLib）件：`lcsc` 或 `part`**（`design-format.md:322-329,336-338`）：
   - `lcsc = "C45843"`（立创 C 编号）或 `part = "910119748"`（注释原文：`……或者料号 / 草稿文件夹名 / 厂家型号`）。文档写「这两种都不用写 `sym`、`fp`」（`:325`）。
   - `value` 可选：给了就写进 `Value` 并在原理图显示（阻容写 `10k`、`100nF` 这类短值）；不给显示厂家型号（`:326`）。
   - 可选 `fp` 覆盖：`:336` 规定「`lcsc` / `part` 的件再写 `fp` 时用设计里的这个封装（自建的或标准名）代替元件库的，料号、厂家这些属性照样从元件库来」。注意 `S/SKILL.md` 与示例 `mp157demo.toml:1313-1315` 同时写了 `part`、`lcsc`、`fp` 三字段，而 `design-format.md:325` 把 `part` 和 `lcsc` 写成二选一注释；两者同给时的优先级 SOP 未明文定义 `[U]`。稳妥做法：**只用 `lcsc = "C..."`（或只用 `part`），不叠写 `part`+`lcsc`**。
   - 库件自动写入属性：`:338` 说明会自动写 `Manufacturer`、`Manufacturer Part`、`Supplier`（LCSC）、`Supplier Part`（C 编号），`bom` 可直接读。
2. **内置符号 + 封装 `sym` + `fp`**（`design-format.md:310-316,176-185`）：
   - 内置符号仅限 6 个：`RES`（1、2）、`CAP`（1、2）、`IND`（1、2）、`DIODE`（**1 = K 阴极、2 = A 阳极**）、`LED`（**1 = A 阳极、2 = K 阴极——和 DIODE 相反！**）、`TEST_POINT`（1）（`design-format.md:178-185`、`S/SKILL.md:223` 双重强调）。极性脚号写反 `check` 不会知道二极管反了（它只对 PCB 焊盘和符号脚号一致性，只要 1/2 都在封装上，`check` 逐脚差异照样 0！），只能靠 Agent 查 datasheet/手册核对。
   - `fp` 用标准名（如 `R0603`、`C0603`、`SOT-23`、`SOIC-8`；标准名清单用只读 `easyedatool footprint list` 查看——注意：本批未运行 `footprint list` 因其虽只读列表但非 `--help`，以 `--help` 说明为准）或自建 `[[footprints]]`。标准名是「典型值」，用前须跑 `easyedatool footprint <标准名>`（只打印测量尺寸，不写工程）对照 datasheet（`design-format.md:191`、`S/SKILL.md:239`）。
   - `attrs` 采购属性数组（`design-format.md:337`）：仅用于「自建 `sym`+`fp` 已验证」时补 `Manufacturer`/`Manufacturer Part`/`Supplier`/`Supplier Part` 等 BOM 描述属性；**不能与 `part`/`lcsc` 同用**，不能重复或覆盖 `Symbol`/`Footprint`/`Designator`/`Name` 等结构属性。
3. **自建 `[[symbols]]` + `fp`**（`design-format.md:151-174`）：
   - 写法一（两列）：`name`、`designator`（注释写 `"U"` 或 `"U?"`，示例 `demo.toml:27` 也写 `"J"`）、`description`、可选 `ic = true`、`left = [["3", "IN"], …]`、`right = [["2", "OUT"], …]`（`[脚号字符串, 脚名]`，从上往下）。
   - 写法二（自由坐标）：`pins = [["1", "VDD", -60, 20, 0], …]`，五元组 `[脚号, 名字, x, y, 方向]`，方向 `0` = 引脚在左朝右、`180` = 在右朝左（`:169`）。
   - 命名/显示规则（`:172-174`）：脚号是字符串，须与封装焊盘号、`nets` 键一致；脚名和脚号不同才显示脚名；**三个脚以上显示脚号**；符号名不能重名也不能和内置符号重名。
   - 外观边界：`[[symbols]]` 生成的是工具按引脚表画的符号体（矩形框风格），丙实测「自建 `ic` 符号只画矩形」（`丙报告:154`），没有 LCSC 原生光耦内部结构、变压器绕组或二极管特殊图形那么丰富（原生图形见 `丙报告:153`）。

#### （b）`lib` 索引、离线缓存与缺件处理

- **库查找顺序**（`design-format.md:338`、`lib --help`、`lib search --help`）：`--lib <LIB>`（仅部分子命令支持——`lib` 各子命令、`hookup` 支持；**`gen` 不支持 `--lib`**，已用 `gen --help` 核实）→ 环境变量 `EASYEDATOOL_LIB` → 旁边 `easyedatool.toml` 的 `[lib] path` → 本机 `lib link` 写入的 `%APPDATA%\easyedatool\config.toml`（`lib link` 子命令说明）。
  - 配置文件路径措辞差异（如实披露）：`design-format.md:338` 写「设计文件旁边的 `easyedatool.toml`」，而 `commands.md:1071`（`lib --help` 生成）写「工程旁边的 `easyedatool.toml`」。示例 `S/examples/easyedatool.toml:1-2` 原文为 `[lib]` 换行 `path = "lib"`（相对路径相对于配置文件所在处）。B 侧统一用**进程环境变量 `EASYEDATOOL_LIB` 指向隔离库绝对路径**为主，并在设计文件目录与 `--out` 工程目录各放一份 `[lib] path = "<隔离库绝对正斜杠路径>"` 的 `easyedatool.toml`，彻底消除措辞歧义和落回本机全局库的风险。
- **`index.sqlite` 与自动更新**：库根目录的 `index.sqlite` 是数据库索引（`lib` 子命令说明，`commands.md:1060`）：「平时每个命令都会先自己更新，不用手动跑」。`lib search` 走索引（`lib search --help`：按料号、型号、描述、分类、厂家、厂家型号、立创编号词匹配，可加 `--lcsc`、`--footprint`、`--pin`、`--status`、`--category`）。**副作用推论（已核实文字依据）**：`lib list` / `lib search` 虽不改工程，但可能更新所指向库目录里的 `index.sqlite`——所以 `EASYEDATOOL_LIB` 必须指向 B 侧自己可写的隔离副本，**绝不能直接指向 `D:/dsh/pcbclitool-re/.../examples/lib` 原库**（任务书 §③ 禁写外部目录）。
- **`lib pull` 与缓存**：`lib pull --help` 原文：「从立创拉元件：按 C 编号取立创库的符号、封装（转成嘉立创专业版，和嘉立创自己库里的一样）、3D 模型（STEP），建草稿 `part.toml`…库里已有这个编号的不重复拉」。参数：`--fresh`（重新下载；**默认用上次存在 `preview/_lcsc/` 里的**）、`--lib <LIB>`、`--no-3d`（不下 3D 模型）、`--preview`（出预览图）。
- **`lib pull` 后不需要 `lib build`**（丙实测纠偏）：`lib pull` 已直接写出立创原生转换的 `symbols/<符号>.json` 与 `footprints/<封装>.json`。丙 `setup_lib_and_plan.py:70` 在 `lib pull` 后跑了 `lib build --no-preview`，但落盘日志 `.tmp_ref_calib/logs/lib_build.txt` 原文为：`exit=0` / `没有要生成的（symbols/<符号名>.toml、footprints/<封装名>.toml 都没有）`。原因是 `lib build --help` 的职能是「按定义生成：`symbols/<名>.toml` + 引脚表 `.pins.csv` → 写 `symbols/<名>.json`」，针对 PADS 导入或手抄 datasheet 建的 `.toml` 定义件，不针对 `lib pull` 件。`--no-preview` 这个 flag 在实测 `lib build --help` 中存在，但 `commands.md:1061` 的一级汇总只写了 `build` 简述未展开 flags——这印证了 SOP `SKILL.md:63`「参数全集：每个命令加 `--help`」的要求。
- **联网与限流风险**：`design-format.md:338` 原文：「拉立创要联网，连着拉很多个会被嘉立创限流，报错就过几分钟再生成（拉过的都缓存了）」；`:324` 注释还写 `lcsc = "C45843" # 用公司元件库里的件：立创编号（库里没有就先从立创拉进库）……`。这两句合起来强烈表明：**当 `gen` 遇到本地库未缓存的 `lcsc` C 号时，存在触发联网拉取/下载缓存的行为或路径**（未在本批实测复现，标 `[U]` 机制边界，但文本依据充分）。丙实测更是第 6 次连续拉取就遇到 LCSC **HTTP 403 限流**（`丙报告:23`）。
  - **离线硬纪律推论**：在「严禁联网」的阶段一正式双绘中，B 侧**绝不在作业期运行 `lib pull`、绝不使用 `lib status --fetch`（会 `git fetch` 内部仓库，见 `lib status --help`）、绝不使用 `render3d --download-models` 或 `lib compare`**；更重要的是，**写进 TOML 的每个 `lcsc` 在运行 `gen` 前必须先离线确认已存在于隔离库**（查 `parts/*/part.toml` 与 `parts/_draft/*/part.toml` 的 `lcsc`/`pn`，或跑只读的 `lib list --lib <隔离库>`），从源头上杜绝 `gen` 因缺库去尝试联网。
- **SOP 缺件处理 vs 离线 B 侧降级顺序**：
  - SOP 正常口径（`S/SKILL.md:275-286`、`design-format.md:338`）：先 `lib search` 找现成件（`:277`「能用现成的就别新建」）→ 有 C 号就 `lib pull` → 没有就 `lib new` + 抄 datasheet 填 `.pins.csv`/`footprints`/`part.toml` + `lib build` + `lib check`（料号 `pn` 由用户定，AI 别编，`S/SKILL.md:275`）。注意 `lib new/build/assign` 都会写库文件（`S/SKILL.md:275`）。
  - 离线 B 侧（禁止联网、禁止写共享库）降级优先级：
    1. **隔离库内换同封装同脚序已缓存 C 号**，`value` 写题面真实参数，并在自评中登记「库替代（C 号 A 替代 C 号 B）」及封装/脚位是否完全一致（丙 C5 用已缓存 C0603 的 `C15849` 替 C0805 就属于**封装偏差**，必须显式披露，`丙报告:23`）；
    2. **二端件/标准封装用内置 `sym`（`RES`/`CAP`/`IND`/`DIODE`/`LED`）+ 标准 `fp`** 或 `package` 封装（`design-format.md:192` 按 datasheet 焊盘图填数生成封装），完全不依赖 LCSC 库，零联网；
    3. **特殊脚序 IC/连接器/变压器**若库中无对应 C 号，用自建 `[[symbols]]`（注明脚号与脚名出处 datasheet 页码）+ `package`/手写焊盘 `[[footprints]]`，接受「符号体为矩形框」的外观代价并在自评中披露；
    4. **关键器件脚位/极性无法核实且影响安全或核心功能**：停止编造，记录 `needs_user_decision`（对齐 `docs/draw-development-process.md:108` 关键不明先问），不得猜脚号蒙混。

### 2.3 `nets` 声明脚、`nc` 与「未提及脚」的区别（逐脚验收核心）

- `nets`：`nets = { 3 = "VIN", 1 = "GND" }` 或带引号键 `{ "1" = "VCC_5V" }`（`design-format.md:314`、`smoke_ldo2.py:43`），BGA 字母数字脚号写 `"B5"` 这类字符串键（`mp157demo.toml:1771` 用裸键 `H18 = "DDR_A0"`，TOML 键统一解析为字符串）。网络名同名即相连（`:334`）。
  - 约束：`nets` 里的脚号必须在符号上（否则 `gen` 报 `no pin N on symbol`），也必须在封装焊盘上（否则 `check` 报逐脚差异）（`:331`）。
- `nc`（显式非连接）：`nc = [4]` 或 `nc = ["B5", …]`（`design-format.md:315`、`mp157demo.toml:1773`）。
  - SOP 原文语义（`:332`）：「`nc`：数据手册写着 NC / DNC / 保留不接的脚、没用到的 IO、连接器空着的位，写进 `nc`，原理图上画嘉立创的非连接标识，`erc`（和嘉立创自己的检查）就不报『引脚悬空』。脚号要在符号上，不能同时写在 `nets` 里。」
  - 更严的人确认要求（`S/SKILL.md:266`）：「写着 NC / DNC / 保留不接的、没用到的 IO、连接器空位，**列给用户确认后**写进这个器件的 `nc`」。在自动双绘无用户可追问的预算内，B 侧应把「依据 datasheet 明确判定 NC/DNC/不用的脚」写进 `nc` 并把清单+依据列入自评披露。
- **未提及脚**（既不写进 `nets` 也不写进 `nc`）：物理悬空、不画 `×` 标识，照样报 ERC 悬空——`:332` 原文：「没写进 `nets` 也没写进 `nc` 的脚照样悬空，`erc` 报出来：多半是漏接了。」
  - 实测后果：`erc` 报 `警告 引脚悬空（CHECKFLOATPIN）`，且 `erc --help` 规定**有警告退出码就是 1**。丙 MCU 故意保留 54 个源未提及脚不接，实测 `erc` `exit=1`、stdout `警告 引脚悬空（CHECKFLOATPIN）2 条，54 个对象`、`有 2 条要处理（致命错误、错误、警告）`（`.tmp_ref_calib/logs/mcu__pages_erc__erc.txt:2-8`）。
- **为什么「未提及 ≠ 显式 NC」在双绘里极其关键**：`docs/draw-development-process.md:34,109,138` 要求「NC、隔离域…正确」「显式 NC 与未提及脚分列」，未提及脚被偷偷接上 GND/VCC 是「混入/错接」严重错误（丙 boardwise 辅助链正是把源未提及的 `U1.63` 接到 `GND`、`U1.64` 接到 `VCC_3V3` 被判电气混入失败，`丙报告:18,80,147`）。因此：
  - **严禁**为了消 `erc` 悬空警告把题面没说的脚一律填进 `nc`（这会篡改「显式 NC vs 未提及」账目）或接电源/地；
  - **允许且应当**把 datasheet 明确标注 NC/DNC 或功能上不用的脚写进 `nc`（开放自然语言题下这是设计者正当决策），但必须在冻结意图/自评里登记每个 `nc` 脚与 datasheet 依据，让 C 审查能区分「题面要求 NC」「datasheet 要求 NC」「Agent 假设未用而 NC」三类；
  - 对「源指定复现题且源未声明 NC」的脚，保持不提及，接受对应 `erc` 警告并在报告中逐类解释（参考丙做法，`丙报告:25`），绝不为了 `erc` 退出码 0 牺牲电气忠实。

### 2.4 `power` / `ground` 名单与电源/地呈现

- 字段位置：`[schematic]` 下 `ground = ["GND", "GND_ISO"]`（可选：地网络名单，不给就按名字认）、`power = ["+3V3", "VIN"]`（可选：电源网络名单）（`design-format.md:517-518`）。
- 默认识别范围：`design-format.md:334` 说「地叫 `GND` 这类、电源叫 `+3V3`、`VCC`、`VIN`、`3V3A` 这类，原理图上会自动画成地 / 电源符号（也可以在 `[schematic]` 里列名单）」。总纲逆向/实测把名单外漏点说得更具体（`docs/draw-development-process.md:327`）：内置电源识别只有 `GND` 与 `VCC`/`VDD`/`VIN`/`VBUS` 等，**其它电源名如 `HVDC`、`SEC_12V` 必须写进 `power`/`ground` 名单，否则落网络标签**。丙 flyback 因此显式写 `power = ["HVDC", "SEC_12V"]`、`ground = ["PGND", "SEC_GND"]`（`toml/flyback__pages_erc.toml:10-11`；注：PGND/SEC_GND 带 GND 字根也要显式列 `ground` 最稳）。
- 关键局限（SOP 未承诺、实测打脸直觉的地方）：写进 `power`/`ground` **不等于图面上全用旗标、零电源网标**！丙 5 题全部声明了名单，但 stock `pages` 核心根线仍大量打 `NET` 网络标签：LDO 的 `GND`、`VCC_3V3`、`VCC_5V` 都出了可见网标（其中 `VCC_5V` 无旗），MCU 的 `GND` 左半边打标签右半边挂旗，flyback 出 `SEC_12V` 网标（`丙报告:14,34-38,44-45,151`）。且参考 TOML **没有关闭这种根线网标的开关**（`丙报告:166`「参考 TOML 无关闭开关」）。B 侧能做的是把名单写全（确保该有旗的网具备旗标候选资格，非标准名不漏旗），剩下的 S-16 残余问题如实记录为参考流程已知视觉缺陷，不得谎称 S-16 已过。

### 2.5 连接器、多单元、变压器绕组怎么表达

- **连接器**：
  - 库件：`lcsc`（原生库连接器符号与封装），用 `lib search`（离线库内）或已知 C 号；
  - 自建符号：`[[symbols]]` 设 `designator = "J"`，需要它当核心挂附件（例如端子排上挂保护阻容）就写 `ic = true`——`S/examples/demo.toml:25-30` 的 `PWR2` 就是 `designator = "J"` + `ic = true` 的实例。丙光耦隔离题 `J1/J2` 也用了自建 `sym="TERM2P_396_SELF"`（`ic=true`），但因为自己把两个脚画在同一水平线左右，参考把它画成了「水平穿接盒形态」，电气虽全对但形态不自然（`丙报告:23,46`）——**提示自建连接器时左右脚排布要符合真实连接器外观直觉，能用库 `lcsc` 原生符号优先用库件**。另一个例子 `mp157demo.toml:60-79` 的 `HDR2`/`HDR3`/`HDR4` 均设 `ic = true`。
  - 无电气引脚机械件（散热片/螺丝柱等）：`[[footprints]]` 设 `mechanical = true`、`pads = []`、正宽高 `outline`（`design-format.md:12`），对应 `[[symbols]]` 也设 `mechanical = true`、器件 `nets = {}`（`:14`），不设 `mechanical` 空焊盘会报错。机械安装孔写 `[[board.holes]]`（`at`、`diameter`），**不要虚构原理图器件或加进采购 BOM**（`S/SKILL.md:237`）。
- **多单元（多 part/unit 符号）**：
  - 多单元定义在**库符号**层：库 `symbols/<名>.json` 含 `"units"` 数组（实测 `STM32MP157DAB1.json` 与 `4N60.json` 第 7 行起均为 `"units": [{"id": …, "pins": […]}]`）。PartsLib 自建多单元库件时是在 `symbols/<型号>.pins.csv` 里填 `unit` 列分组（如 DDR、各组 GPIO、音频、电源、地，`S/SKILL.md:280`），`lib build` 按「一个 unit 一个单元」生成（`lib build --help`）。设计 TOML 的简易 `[[symbols]]`（`left/right` 或 `pins`）**没有 `unit` 字段**（`design-format.md:156-170`）。
  - 使用规则（`design-format.md:338` 原文）：「符号有几个单元的（SoC 分 DDR、GPIO、电源、地……）每个单元单独摆，`nets` 照样按脚号写全，`gen` 自己分到各单元。」即 Agent **不需要也不应该**手工把一颗芯片拆成多个 `ref`；只写一个 `[[parts]]`（如 `ref = "U1"`、`lcsc = "C1236721"`），`nets` 与 `nc` 用完整物理脚号，`gen` 负责分到各单元并在原理图上分别摆放。
- **变压器绕组与电源拓扑专项资料的真实边界**：
  - `S/references/transformers.md` 是**磁件电气设计参数与绕制规格书指南**：要求确定拓扑与工况（输入电压范围、输出电压电流、隔离耐压/爬电，`:9-16`）、磁芯/材料/气隙/`AL`/`Lm`（`:22-23`）、匝数与变比方向（`Np:Ns`）、**每绕组起止脚、同名端和绕向**（`:24`）、骨架针脚与缺针/脚距（`:28,63`）。它明确写：「当前没有`transformer design`命令，也没有可直接写入设计/布线文件的磁芯/绕组参数表，不编造未实现命令或字段」（`:70`）。
  - 所以设计 TOML 里**没有**「同名端圆点、匝数比、绕组数组」的专用字段。表达变压器只有两条现实路径：
    1. **库 `lcsc` 成品变压器件**：有真实原生绕组线圈图形和脚号（`丙报告:153` 实测「真库绕组/光耦图/二极管方向齐全」），但 `pages` 下库 `designator` 为 `T?` 导致不当核心（见 §2.6），同名端圆点是否有取决于库符号图形本身，绕组起止脚与变比写入 `value`/自评说明；
    2. **自建 `[[symbols]]`**：`designator = "T"`（或 `"T?"`）、按需 `ic = true` 当核心，`left` 放初级/辅助绕组脚、`right` 放次级绕组脚，`fp` 按骨架实际脚位封装（`designator` 字段只是默认位号前缀，不决定符号图形）。缺点是**符号画成矩形，不能画出真实线圈与同名端圆点图形**（`丙报告:154`）——同名端与绕向只能靠**脚名标签**（如 `left = [["1", "Np_dot"], ["3", "Np"]]`）表达并在文字/自评披露，不能声称画出了标准变压器图形。这也是参考工具在电源变压器题上的明确短板（丙 flyback `T1` 库件方案与原副边布局交错问题见 `丙报告:47,97`）。
  - `smps` 与 `S/references/smps-pfc-llc.md` 的定位：`smps` 是 **PCB 版图与铜回路检查器**（查热回路面积、开关节点铜皮/过孔、FB/COMP 安静网络距离、去耦铜路径，`S/SKILL.md:194`），`smps-pfc-llc.md` 的 `required_profiles`/`[[smps.converter]]` 也是写在**规则文件（`.rules.toml`）里对 PCB 焊盘与铜路径做检查**（`smps-pfc-llc.md:8-25,92`），**不是原理图生成输入，也不检查原理图拓扑对不对**。它明确「不计算变比、增益曲线或 ZVS 边界」（`:86`），「静态检查不代表 PF、THD、ZVS 及整机温升实测通过」（`:3`）。变压器磁件损耗 `thermal` 的 `transformer` 项也只是按给定 `dcr`/`i_rms`/`p_core` 估发热（`transformers.md:69`）。B 侧画反激/PFC/LLC **原理图**时，拓扑、匝比、辅助供电、反馈补偿、同名端极性必须由 Agent 自己查控制器 datasheet 设计并冻结，不能指望 `smps` 或 `hookup` 替你想出来。

### 2.6 `group` / `core` / `ic` 的真实语义与丙校准核心错乱根因

把四个易混概念一次讲透（每条都有原文或实测行号）：

| 概念 | 存在于哪里 | 真实语义 | 常见误写/误解 |
|---|---|---|---|
| `core` | **boardwise** `PresentationSpec`（如 `modules[].core`，见 `.agents/skills/boardwise-draw/SKILL.md:66-71`）；**不在 easyedatool TOML** | 在 boardwise 里显式声明功能核心器件 | **easyedatool 设计 TOML 全文无 `core` 建模字段**（grep `design-format.md` 无 `core`；仅 `mp157demo` 有块名 `"CORE"`、规则文件有 `p_core` 损耗参数）。往 TOML 写 `core = true` 会触发未知字段报错（`design-format.md:8`） |
| `ic` | **只在 `[[symbols]]` 自建符号表**（`design-format.md:160`） | `ic = true` 表示该符号是芯片/连接器类核心：「原理图上它的附件（阻容、LED…）用导线连到引脚，块里靠左竖排」。缺省/不写即为非核心附件 | **不能写在 `[[parts]]` 里**（丙 `丙报告:24` 实测确认「`[[parts]]` 无 `ic` 键」，配合 `design-format.md:8` 未知键拒绝）。也不能写进 `[project]`/`[schematic]` |
| `group` | `[[parts]].group`（必填字符串）指向 `[[blocks]].name` | 功能分块：① 原理图按块分框、框标题用 `blocks.title`（`design-format.md:25,295`、`demo.toml:47-51`）；② PCB 未指定 `pcb` 坐标的器件在该块 `regions` 矩形内自动排位（`design-format.md:296-304`） | `group` **不是**「挂到哪个核心」的归属字段，也不是「谁是核心」的标志。同组里可有多个核心多个附件；把同一耦合链拆到两个 `group` 会分进两个框，触发跨框标签连接 |
| 库 `designator` | 库符号文件 `symbols/<名>.json` 顶层 `"designator"` 字段（以及立创符号内 `ATTR key="Designator"`） | **`lcsc`/`part` 库件的核心判定依据**（SOP `design-format.md:338`：「库里位号是 U 的件原理图上按芯片排（附件挂在脚上）」） | 不是由你实例的 `ref` 首字母决定（`ref="Q1"` 救不了库 `designator="U?"`），也不是由 `[[blocks]]` 名决定 |

#### 丙校准 T1 漏核心、MOS 与电容被当核心的完整因果链（本批亲验库 JSON 一手证据）

1. 丙 TOML 主臂用的是 stock `lcsc` 库件（`.tmp_ref_calib/toml/flyback__pages_erc.toml:33-45`）：
   - `T1`：`ref = "T1"`、`lcsc = "C17189451"`（伍尔特变压器料号 749118105）；
   - `Q1`：`ref = "Q1"`、`lcsc = "C2681894"`（4N60 MOS）。
2. 本批只读打开丙隔离库对应符号 JSON 核实元数据：
   - `E:/boardwise/.tmp_ref_calib/lib/symbols/749118105.json` 顶层 `"designator": "T?"`（全文检索 `"designator"` 与内部 `key":"Designator","value":"T?"` 均为 `T?`）；
   - `E:/boardwise/.tmp_ref_calib/lib/symbols/4N60.json:5` 实测第 5 行原文就是 `  "designator": "U?",`（尽管它是 `4N60` MOS！上游 LCSC 库该符号本身就把位号前缀建错成了 `U?`）；
   - `E:/boardwise/.tmp_ref_calib/lib/symbols/220UF_25V-SMT.json` 顶层同样 `"designator": "U?"`（220µF 电容符号也被上游标成 `U?`）。
3. 于是 `pages` 按「库里位号是 `U` 的件按芯片排」规则运行时：**`T?` 的变压器 T1 不被认作核心** → 落到第二排、与副边元件位置错乱（`丙报告:14,47,97` 原副边穿插视觉判废）；**`U?` 的 4N60 MOS 和 220µF 电容反被认作核心** → 附件不再挂它们、核心之间只走标签/竖脚出标签（`Q1` 竖脚出 90° 竖网标 `SW`/`SRC`，`丙报告:48`），stock flyback S-22 只有 `40/44`、S-16 也不达标。
4. 丙 `dq` 控制臂怎么修的（`丙报告:24`）：在**隔离库副本** `E:/boardwise/.tmp_ref_calib/lib_dq` 里直接改 3 个符号 JSON 的 `designator`（`749118105` `T?→U?`、`4N60` `U?→Q?`、`220UF_25V-SMT` `U?→C?`），**原生库不动**。结果 `T1` 居核心、`T1.4→D3→SEC_12V` 整流链水平干净，S-22 升到 `44/44`、S-16 电源地 0 网标（`丙报告:48`）。
5. **为什么这暴露的是 SOP 能力缺口而非丙脚本粗心**：
   - SOP 给的核心控制手段只有自建符号的 `ic = true`（`design-format.md:160`），而 `lcsc` 库件路径没有提供 `core`/`ic` 覆盖参数（`[[parts]]` 不能写 `ic`）；
   - 若为了用 `ic = true` 把变压器/MOS 改成自建 `[[symbols]]`，虽然能拿回核心控制权，却失去了 LCSC 原生线圈/器件符号图形（变成矩形框，`丙报告:154`）；
   - 改库副本 `designator` 是丙校准用的实验性库元数据修正，SOP 正文并未教这种做法。
   - **给正式 B 侧的裁决建议（写入手册与评测披露）**：默认 stock 公平臂**不改库 `designator`**，让 B 侧子代理按参考原生 SOP 尽力画并如实暴露 `U` 前缀核心缺陷（这正是双绘要测量的参考工具真实泛化能力）；若主代理/岳决定允许 B 侧在「自己的隔离库副本」内做显式符号元数据修正，则必须在任务书里统一授权口径，并在评测台账 `interventions`/`assumptions` 记明改了几个符号的 `designator`、原值与现值——**绝不修改 `D:/dsh` 下的原始库，也绝不把改库后的成绩冒充 stock 无干预首稿**。`docs/draw-development-process.md:119,139` 要求「首次独立成图率只计 Agent 自主完成的首稿」并单列干预次数，此条正好对齐。

#### 附件挂接与去耦的特殊规则（补充 `pages` 行为预期）

- SOP 文字层只说「它的附件（阻容、LED…）用导线连到引脚」（`design-format.md:160`）与「附件挂在脚上」（`:338`）；逆向与总纲核实给出更精确判据（`docs/draw-development-process.md:325`）：附件 = **非核心且恰好一脚接核心网**，承载共享网的脚朝向核心（右附件 rot0、左附件 rot180），核心恒 rot0。也就是说，附件是**通过共享电气网络**找到核心脚的，不是靠声明顺序（总纲 `:325` 反例 A/B/D 零变化）——但丙 `丙报告:118` 又实测**逆序整个 `[[parts]]` 列表会引起大面积重排**（MCU 9/9 动、53/54 线变等）。两者不矛盾：归属（挂在谁身上）不看声明先后，但同组内初始槽位/排序位置受声明顺序影响。所以 B 侧写 `[[parts]]` 时应**把主链核心件和它的附件放在一起按信号流向合理排序，定稿后避免无意义整体重排 `[[parts]]`**。
- 去耦电容自动脱钩（`design-format.md:523` 原文）：「一个芯片连同附件比一页还高（DDR 芯片挂着一长串去耦电容）时，两头都是电源 / 地的电容（去耦）不再挂在芯片脚上，改成单独排、两头用电源和地标志连；没超高的照旧挂在脚上。」这解释了 MCU 去耦电容排与页高超限时去耦排布的变化，属于工具内建行为，TOML 无开关。

---

## 3. 问题 3：连线、标签、旗标与图纸风格

### 3.1 实线、网络标签、旗标：SOP 什么时候用，工具实际怎么画

- **SOP 给的模式选择**（`design-format.md:510-521`）：`[schematic]` 公开字段**只有 4 个**：`layout`（默认 `"pages"`，可选 `"build.py"`）、`size`（`"A4"` 默认 / `"A3"`）、`ground`（数组）、`power`（数组）。`gen --layout pages|build.py` 命令行参数盖过 TOML（`:521`）。
  - `pages`：「分页，芯片的附件连实线，避开标题栏，放不下自动加页」（`:514`）。
  - `build.py`：「旧画法：一张图、每个引脚短线加网络标签（核对用）」（`:515`）。**丙实测 `build.py` 有严重几何 bug**：flyback 在 `T1.3`（SW）与 `D3.1`（SEC_12V）之间两段 `LINE` 在 `y=-150, x∈[560,580]` 共线重叠 20 单位，造成 **`SEC_12V` 与 `SW` 铜线短接**（`check` 退出码 1、逐脚差异 3 脚、冲突 1；`丙报告:58-60`），且跳过图框版面检查导致标题栏侵入 24–64 项、电源地网无旗多。因此 **`build.py` 只作历史核对参考，B 侧严禁用它当正式原理图输出模式**。
- **`pages` 实际画实线 vs 标签的边界**（总纲 `docs/draw-development-process.md:327-328` 逆向/模型实证，非 SOP 承诺）：
  - 只给「核心↔本岛附件」的**一根绘制根网络**画正交 T 形实线树；
  - **跨核心/跨岛不连铜、改走网络标签**；同一网络有多个核心脚时也只画一棵树，其余脚给约 30 单位短桩 + 网络标签；
  - 几何参数固定：行距恒 40、直连横距 20、车道步进 10、附件脚到旗恒 10、坐标吸附 10（总纲 `:326`），碰撞谓词为包围盒 + 20 边距 + 10 步进；
  - 统计证据（总纲 `:328`）：全库 127 份模型中 880 个 `WIRE` 组仅 1017 段 `LINE`（平均 1.16 段/组），**它的干净图面很大程度来自「难连的网换成短桩标签」，而不是复杂铜网布线能力**。丙实测纯物理铜（不借旗/标签合并）整网连通的网占比：LDO `1/3`、MCU `2/4`、opto_common `3/5`、opto_iso `2/6`、flyback `4/16`（`丙报告:14`）。
- **对 B 侧的含义**：你无法通过 TOML 参数让 `pages` 把所有多核心信号也画成实线铜连；TOML 层唯一能影响「哪里连实线、哪里出标签」的手段是：
  1. **选对核心归属**（避免不该当核心的件被当核心，否则它们之间全变标签——见 §2.6）；
  2. **合理划分 `group`/`[[blocks]]` 与分页密度**：把强耦合、要求实线可读的主链放在同一功能块/核心附件圈内，不要把一根需要直读的局部串联链拆到多个块；
  3. **网络命名规范**：同名即连（`design-format.md:334`），起清晰、专业、无歧义的信号名（如 `VFB`、`GATE_DRV`、`SW`、`SEC_12V`），避免同一物理网在不同器件上写出不同大小写/拼写（否则 TOML 里就是两个独立网，`check`/`erc` 都按你写的名字算，不会替你纠正拼写）。

### 3.2 电源/地网如何声明与呈现、与 boardwise 红线的对照

- 声明方式见 §2.4（`ground`/`power` 名单 + `GND`/`+3V3` 等命名习惯）。在参考工具的模型里，电源/地连接靠**电源/地旗标（netflag）**或**网络标签（net label）**完成，不拉全板电源母线。
- 实测风格缺陷（对照 boardwise `AGENTS.md` 绘图交付红线与 S-16/S-20/S-21/S-02）：
  - **S-16（地/电源网一律旗标、禁网络标签）**：参考 stock `pages` 核心根线爱打电源/地 `NET` 网标（`丙报告:14,151`），甚至同一 `GND` 网左边打标签右边挂旗（`:45`）。`power`/`ground` 名单无关闭根线网标开关。
  - **判 S-16 的视觉陷阱（丙 03 审查重大发现，`丙报告:95`）**：参考自带渲染器把**电源旗的文字也画成蓝色**，外观酷似蓝色 `NET` 网标——critic 盲读时曾把电源旗误认作网标。解封后用 `.esch2` 核对：flyback stock 的 `HVDC` 实际是 **3 旗 0 网标**（`fl3/lb0`），部分 `VCC_5V` 蓝字也是旗。所以 B 侧自审**不能只看 PNG 颜色判 S-16**；必须检查 `.esch2` 记录类型：`COMPONENT` 带非空 `ATTR` `"Global Net Name"` 的是旗组件，而 `WIRE` 上 `"key":"NET"` 且 `valueVisible=true` 的 `ATTR` 才是可见网络标签（`docs/draw-development-process.md:339` 也给出同样口径）。B 侧自评写「电源网标数量」时须注明按对象属性核对，不能凭蓝色文字猜。
  - **旗名显示不对称**：`opto_iso` 上 `GND` 旗 `valueVisible=False`（不印地名）而 `PGND` 旗印 `PGND`（`丙报告:95`），属参考旗块行为。
  - **S-20（文字水平）**：`dq` 臂与 stock 竖脚连接时会出现 **90° 竖排网标**（如 `SW`、`SRC`），`丙报告:14,48` 判违 S-20。TOML 无文字方向开关。
  - **S-20/S-21（位号与值排版、不藏不撞）**：二端件位号与值被排成**横排同一行**（总纲 `:329`，不符 boardwise S-20 默认竖排分行）；**位号放不下会自动隐藏并只在 stdout 报计数**（总纲 `:329`、`S/SKILL.md:249` 称「只是提示」）——B 侧要把 `gen` 首行的 `位号藏起 0` 当硬指标（非 0 必须重排）。此外文字出线长度按字符数估算而非真实字形宽（总纲 `:329`），即使自报 `重叠 0` 也可能有实际视觉擦碰，必须亲看 PNG。
  - **S-02（岛/块间距）**：块框间距恒 20 单位（总纲 `:329`，boardwise S-02 目标岛间 ≥100），且盲读时**块框线容易被误认为导线**（总纲 `:329`）。丙 flyback stock 块框净距实测仅 20（`丙报告:14,47`）。`[[blocks]]` 没有设置框间距的字段。
  - **阅读流向无显式方向参数**：`pages` 自动把核心放块左、附件放右（`design-format.md:160`），多核心块之间怎么排由工具决定——丙 `opto_iso` 出现 `J2` 组在左、`J1` 组在右（输入在右、输出在左，`丙报告:46`），flyback stock 原边 `Q1` 跑到变压器右侧、副边 `D3/C11` 跑到左侧（`丙报告:97`）。TOML **没有原理图核心/块 X/Y 坐标或阅读流向字段**（`pcb`/`angle` 是 PCB 坐标，`design-format.md:317-318`，对原理图块流向无效）。这是参考 `pages` 自主布局的固有局限，B 侧只能在分块粒度上间接影响，不能手摆原理图坐标。

### 3.3 分页、多页、图纸标题与文字编码坑

- **工程与页命名**（`design-format.md:53-62`）：
  - `[project] name = "..."`：工程名，生成的索引文件为 `<name>.eprj3`（`:55`；实测 `ldo` 用 `name="CalLdo"` 产出 `CalLdo.eprj3`，见 `logs/ldo__pages_erc__gen.txt:6`）。注意「嘉立创按文件夹名认工程」（`orcad --help` `--name` 说明、`S/SKILL.md:304`），若希望 EDA 里名称一致，让 `--out` 最后一级文件夹名与 `[project].name` 保持一致最稳妥。
  - `schematic = "Schematic1"`（可选，默认 `Schematic1`，决定 `sch/<名>/` 目录名）与 `sheet = "P1"`（可选，默认 `P1`，首页文件名 `<sheet>.esch2`，实测 `sch/Schematic1/P1.esch2`）。`pcb = "PCB1"`（默认 `PCB1`）。`owner` 与 `[project.ids]` 可固定文档 id（`:60-62`），常规 B 侧无需写。
  - `[project] time = "2026-01-01 00:00:00"`：固定时间戳使相同设计每次生成**逐字节相同**（`:56`、`S/SKILL.md:233`；丙 5 题 `pages_erc` 与 `pages_nodrc` 的 `.esch2` 5/5 逐字节相同，`丙报告:41`）。**强烈建议 B 侧固定写 `time`**，便于迭代时对比 diff、证明哪些变化来自电气改动。
- **分页规则与多页未证项**：
  - `pages` 模式自动避开标题栏，单页放不下时**自动加页**（`design-format.md:514`）；按块分框排版（`demo.toml:47`「原理图按块分框排版」）。
  - `size = "A4"`（默认）或 `"A3"`（嘉立创 A3 图框，标题栏在右下）（`:516`）。`mp157demo.toml:24` 用了 `size = "A3"`（289 器件 8 页，`tool/easyedatool/README.md:106,121`）。
  - 未证边界：SOP 未写多页时第 2 页起的 `.esch2` 命名规则与块跨页优先级；丙 5 题 5 臂全部为 1 页（`丙报告:34-38`）。B 侧若出现多页，以 `gen` stdout 列出的文件清单（`sch/.../*.esch2`）和 `render` 逐页输出为准，不要猜文件名。
- **图面文字从哪来（没有原理图自由文本字段）**：
  - `[[blocks]].title` 是原理图上块框的标题（`design-format.md:295`：`title = "5V in -> LDO 3V3 -> LED" # 原理图上块框的标题`）——这是给功能块写「一句话电路说明」的唯一 TOML 入口（`demo.toml:50`、`mp157demo.toml:173`）。建议 `title` 写得短而达意（含核心功能与输入→输出关系，纯中文或中英短句均可；注意标题长度本身也参与版面占位）。
  - 器件 `value` 会显示在原理图上（`design-format.md:313,326`），过长 `value` 是压线/压网标主因（`flyback` `Q1` 值 `4N60 (600V 4A NMOS)` 压 `SRC` 标和线，`丙报告:47`）——**保持 `value` 简短（型号或阻值/容值），详细封装/耐压/厂家参数留在自评说明而非 `value` 里**。
  - `[[texts]]` 是 **PCB 丝印字**（`design-format.md:438-446`：`text`/`at` 毫米/`size` 毫米/`layer = 3` 顶丝印或 `4` 底丝印），**不会画到原理图页上**，别指望用它加原理图注释。也不要往 TOML 里编 `note`/`comment`/`schematic_texts` 之类字段（会被 `design-format.md:8` 拒绝）。
- **CRLF / BOM 禁令原文、原因与后果**（`S/SKILL.md:165` 规矩 9，逐字摘录核心句）：
  > 「**在 Windows 上别用文本方式写工程文件**（Python `open(f, "w")` / `write_text`、PowerShell `Set-Content` / `Out-File`、记事本另存）：会写成 CRLF 换行或加 BOM，嘉立创整个文件读不了，PCB / 原理图打开是空的，关工程时还会删掉索引里的版本号。」
  - **机理补充**：`S/references/eda.md:9` 还指出关页/关工程时 EDA 会把它记着的版本号写回索引（`.eprj3` 的 `profile.pcbs.<uuid>.version`）并重写 `sch/<原理图>/<原理图>.ecfg` 文件头。当原生记录文件带 CRLF 或 BOM 时，嘉立创解析器直接读不了整份文件（表现为原理图/PCB 空白），关闭时又把内存里的坏状态写回磁盘、抹掉索引版本号，造成二次破坏。
  - **修复路径**（`S/SKILL.md:165,185` 与 `repair --help`/`commands.md:345-358`）：先在嘉立创里**关掉这个工程**（防止 EDA 内存旧版覆盖），再运行 `easyedatool repair <工程>`（功能：换行改回 LF、去 BOM、补回索引里丢掉的版本号、删掉没写完的空临时文件，别的一个字节不动），最后重新打开工程并跑 `easyedatool check <工程>`，确认输出 `工程文件  没问题（换行、编码、记录格式、索引版本号）`（实测原文见 `.tmp_ref_calib/logs/ldo__pages_erc__check.txt:7`）。
  - **B 侧预防写法**：
    - Python 写任何文件都用二进制模式并显式 LF：`p.write_bytes(text.encode("utf-8"))`（文本自身只用 `\n` 换行）。丙脚本标准写法见 `smoke_ldo2.py:45` 原文 `toml_path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))`；若用 `Path.write_text`，也必须显式传 `encoding="utf-8"`（不带 BOM）与 `newline="\n"`（Python 3.10+ 支持 `newline` 参数），但最稳是 `write_bytes`。
    - PowerShell 写文本用 `[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))`（参数 `$false` = 不写 BOM；并确保 `$content` 内换行已替换为 `` `n `` 即 LF）。**禁止** `Set-Content` / `Out-File` / `echo > file` 重定向写工程或 TOML。
    - 边界说明：规矩 9 原文直接点名的是「工程文件」（`.esch2`/`.epcb2`/`.eprj3` 等原生记录，单行 `<meta>||<payload>|` 格式见 `eda.md:37`）；`gen` 对输入 `.toml` 是否容忍 CRLF/BOM 本批未实测 `[U]`，但统一用 **UTF-8 无 BOM + LF** 写 TOML 零成本零风险。
- **EDA 客户端缓存与写盘互斥（若后续阶段获准连宿主验证才用得上）**：
  - `S/references/eda.md:7-21`：EDA 开着工程时页面有缓存；重开页面只有当索引中该页版本号比内存新才从磁盘重读；`gen` **不改**索引版本号（为了字节可复现），所以顺序必须是 **先在 EDA 关掉页面/工程 → 跑 `gen` 写盘 → 再打开页面/工程**，反过来「开着写、再关、再开」会让关页时旧版本号写回、重开仍是旧内容（`:17`）；若 EDA 自己保存过该页，最保险是**关掉整个工程再打开**（`:19`）。
  - 禁用桥 `sys_FileManager.setDocumentSource` 灌源码（会丢线、合并记录，`eda.md:23`）；不要乱用 `dmt_Project.openProject` 打开别的工程（会丢当前未保存改动，`eda.md:22`）。
  - 人机互斥（`S/SKILL.md:166` 规矩 10）：若参考自家预览窗口里有人点了「开始改」，所有写工程命令会拒绝并提示「预览窗口里有人在改这个工程」——这时应停下告知用户，等「改完了，交给 AI」，先读工程内 `.easyedatool/edits.log` 和跑 `easyedatool review <工程>` 再继续，**绝不绕过拒写直接改文件**。`review` 按器件内容（值、封装、每脚网络）记哈希，改动后原「已审」自动失效（`review --help` 与 `docs/draw-development-process.md:331`）。

---

## 4. 问题 4：自检与返工闭环（查什么、退出码、改什么、抓不到什么）

### 4.1 六个命令逐项对照表（参数全部经本批 `--help` 实测）

| 命令与精确语法 | 查什么 / 产出什么 | 退出码含义 | SOP 要求看到的成功输出（原文锚点） | SOP 让 Agent 看到反馈后改什么 |
|---|---|---|---|---|
| `easyedatool check <工程> [--rules <规则.toml>] [--json <报告.json>]` | ① 工程文件换行/编码/坏行/索引版本号；② PCB 器件重叠、伸出板外；③ 原理图没接到引脚的导线、两个网络名连在一起、引脚或符号贴着却没接导线、只接一个引脚的网络（提示）；④ 原理图↔同工程 PCB 焊盘逐脚网络对比（`check --help`、`S/SKILL.md:184`） | 全过 `0`；有问题 `1`（`--help`「有问题时退出码 1」；`S/SKILL.md:161` 说明 exit 1 是检查结果不是程序崩溃） | `工程文件  没问题（换行、编码、记录格式、索引版本号）`、`原理图 … 没接到引脚的导线 0，两个网络名连在一起 0…`、`网表 … 逐脚差异 0`、末行 `全部通过`（`S/SKILL.md:250`；实测 `logs/ldo__pages_erc__check.txt:7,11-13`） | 逐脚差异非 0 → 脚号与焊盘号没对上：查封装缺号或符号脚号写错（`S/SKILL.md:265`）；重叠/伸出板外 → 挪 `pcb` 坐标，故意伸出的连接器写规则 `[check] allow_outside`（`:265`）；报 CRLF/BOM → 先关 EDA 工程再 `repair`（`:165`） |
| `easyedatool erc <工程> [--pins] [--top <N>] [--rules <规则.toml>] [--json <报告.json>]` | 照嘉立创原理图 DRC：引脚悬空、导线没接引脚/只接一个引脚、一组导线多个网络名、网络标识和导线名不一致、引脚端点重叠、位号、缺器件/封装、引脚和焊盘对不上、多部件、超出图纸、不在格点。`--pins` 另查引脚类型冲突（**默认关**）（`erc --help`） | **有致命错误、错误或警告均为 `1`**；无致命/错误/警告为 `0`（提示不算 0 失败，`--help` 原文「有致命错误、错误或警告时退出码 1」；实测 `ldo` `警告 0` exit 0 输出 `全部通过（提示 0 条不算）`，`mcu` `警告 2` exit 1） | `致命错误 0、错误 0`、末行 `全部通过`（`S/SKILL.md:251`） | 引脚悬空 → 对 datasheet 看是 NC/DNC/保留/未用 IO 还是漏接；确认不接的写进 `nc` 重 `gen`，该接的补 `nets`（`S/SKILL.md:266`）；「一组导线多个网络名」/「网络标识和导线名不一致」→ 查一根线上不同名标签，避免嘉立创按名并联两网（`:266`）；「引脚和焊盘对不上」→ 修符号脚号与封装焊盘号一一对应（`:266`） |
| `easyedatool hookup <工程> [--lib <库>] [--json <报告.json>]` | 照**元件库里写了 `[hookup]` 接法规则的芯片**（按数据手册参考电路和外部元件表写）查：两脚间该有的 L/R/C 及取值与额定电压、该同网的脚、该接地或悬空的脚、几种参考接法里用的是哪一种（`hookup --help`、`S/SKILL.md:192`） | 有错误或警告为 `1`，否则 `0`（`hookup --help`） | 每颗芯片 `错误 0、警告 0`、末行 `全部对上`；认出的接法变体与设计意图一致；`没写额定电压` 只是提示（`S/SKILL.md:252`） | 按报出的脚和方括号内规格书出处查：是否两脚对调、电源脚接错网、缺电感/电容（`S/SKILL.md:270`）；规则本身错了才对库规则修正并请用户审（B 侧离线不改共享库） |
| `easyedatool render <工程> --view sch [-o <PNG路径>] [--page <N>] [--ppmm <N>] [--font <ttf>]` | 渲染 PNG；`--view` 默认是 `top`（PCB 正面实物！），**画原理图必须显式写 `--view sch`**（可选 `top, bottom, layers, sch`）。`--page` 从 1 数只出指定页；`--font` 默认系统 Arial 等（`render --help`） | 正常 `0`；失败非 0（SOP 未单列特殊码） | 实测 stdout 每页一行：`<输出路径>  第 1 页  2380x1690 px  40 ms`（`.tmp_ref_calib/logs/ldo__pages_erc__render.txt:4`，`exit=0`） | **必须实际打开 PNG 亲看**（`read_image` 或视觉工具），逐岛核对拓扑、方向、文字遮挡、标签归属、标题栏；发现错接先改 TOML 重 `gen`，发现遮挡/长值压字改 `group`/`value`/`size` 重 `gen` |
| `easyedatool pdf <工程> [-o <PDF路径>] [--font <ttf>]` | 输出矢量原理图 PDF：每页一页，文字嵌入字体子集、能搜索复制；`-o` 默认 `<工程名>_sch.pdf`，`--font` 默认系统带中文字体（微软雅黑、黑体等）（`pdf --help`） | 正常 `0`；失败非 0 | 生成指定路径 PDF；SOP 将其列为出图交付物与「让人看原理图」入口（`S/SKILL.md:203,231,271`） | 用于留档与人工翻阅/文字搜索；Agent 自动视觉自审仍以 `render` PNG 为主（PDF 需再转图才适合模型逐像素看） |
| `easyedatool view <工程> [--page <N>] [--find <位号或网络>] [--3d]` | 打开 `viewer/` 里 Flutter 实时预览窗口：显示 PCB 分层图/原理图，工程文件一改就重画；`view --help` 明示「窗口只读文件，不写」。`--page` 先显示第几页原理图（不给先显示 PCB）；`--find` 定位位号或网络（`view --help`） | 是启动桌面窗口的命令（SOP `S/SKILL.md:211`：输出「预览窗口打开了」后马上返回、窗口自己开着）；后台服务异常时失败非 0 | SOP 定位是「让用户看着你画」/窗口验收（`S/SKILL.md:139,296`）；窗口放大可显示走线网络名（那是 PCB 走线）、`Ctrl+单击` 高亮网络（`:55`） | **本机与阶段一限制**：窗口后台是 `serve`（在 `127.0.0.1` 起 HTTP 服务并转发进度，`commands.md:648-664`）。丙实测 `serve` 在本机两次 `exit=1`、`Error: 拒绝访问。 (os error 5)`（`丙报告:15,120`），窗口端到端链路 `[U]` 未证；且 G01 与禁 GUI 阶段严禁启动。故 B 侧离线自审**不依赖 `view`**，只用无窗口命令 |

补充两个相邻参数细节（均有实测行号）：
- `erc --top <TOP>` 默认 `10`（`[default: 10]`），`0` 表示全列。当悬空脚很多时默认只列前 10 个会遮住全貌，自审排查建议加 `--top 0` 并配合 `--json <自己的路径>.json` 读结构化明细（实测 `smoke_ldo2.py:68` 就用了 `--top 0`）。`--rules` 里的 `[erc] levels` 可以把规则级别改为 `"ignore"` 关掉某条检查（`erc --help`）——**B 侧严禁用 `levels = "ignore"` 屏蔽警告来伪造 ERC 全绿**（同样禁止在规则里关 `drc` 项；`S/SKILL.md:16` 强调未启用时要显示「未启用」不能把旧版显示的 0 当证据）。`--pins` 打开后常报库 `Pin Type` 元数据冲突（`丙报告:121`），要逐条核 datasheet 电气脚性后如实说明，不能靠 `--pins` 一键判死刑也不靠不开它装看不见——建议自审跑两遍：默认 `erc`（对齐嘉立创默认口径）+ 一次 `erc --pins`（作为附加参考信息单列，不混入默认 ERC 计数）。
- `render --ppmm` 标称「每毫米像素数 [default: 20]」，但实测 A4 原理图在默认 `--ppmm` 下输出 `2380x1690 px`（`render.txt:4`），并非 `297mm × 20 = 5940px`——说明原理图渲染的分辨率换算与 PCB 毫米口径不同或有内部比例，**不要按 PCB 公式心算像素尺寸**；若看细节嫌字小，优先用 `--page N` 单页出图并实测调整 `--ppmm`，或阅读 `.esch2` 坐标辅助定位。

### 4.2 机器检查抓不到什么（防虚报核心清单）

1. **`check` 的 `逐脚差异 0` 是自比，不对题面/源网表负责**：`check` 比的是「同一份 TOML 生成的原理图」↔「同一份 TOML 生成的 PCB 焊盘」网络（`丙报告:100` critic-b 核实；`check` stdout 原文也是 `原理图 10 个引脚接了网络，PCB 10 个焊盘有网络：逐脚差异 0`）。**只要 TOML `nets` 本身把 U1 的 EN 脚写到了 GND 而datasheet 要求接 VIN，`check` 照样报 `逐脚差异 0` 和 `全部通过`！** 它只能抓「原理图与 PCB 两边不一致」（例如符号脚号与封装焊盘号错位导致的映射丢失），抓不到 TOML 电气意图本身的错。
2. **未路由 PCB 的 `gen` 自动 DRC「没连上 N」是飞线噪声，不是原理图断线**：首建 `--no-pour` 不布线，`gen` 自动 DRC 列出一堆 `飞线到 …`（`ldo` 10 条、`flyback` 42 条 + `飞线交叉 29 处`，`logs/*__gen.txt`）。B 侧绝不要因为看到 `没连上 42` 就去改原理图 `nets` 或乱加导线！要看原理图连接是否齐全，跑 `erc` + 导出 `netlist` 逐脚比对。
3. **`hookup` 在 `lib pull` 拉取的库件上几乎必然「空转 exit 0」**：立创拉下来的件 `part.toml` 状态为 `draft`，符号定义里**没有 `[hookup]` 规则表**（`lib pull` 只拉符号/封装/3D/基础属性）。丙 17 臂 `hookup` **全部**输出（实测 `.tmp_ref_calib/logs/ldo__pages_erc__hookup.txt` / `flyback__pages_erc__hookup.txt`，`exit=0`）：
   ```text
   接法检查（照元件库里芯片的接法规则，规则按数据手册写）：元件库 E:\boardwise\.tmp_ref_calib\lib（环境变量 EASYEDATOOL_LIB），写了规则的芯片 0 种（）；工程里对上 0 颗（用时 11 ms）
   工程里没有元件库写了规则的芯片
   ```
   退出码是 **0**，但「写了规则的芯片 0 种」「对上 0 颗」！SOP `S/SKILL.md:271` 也承认「元件库里写了接法规则的芯片 `hookup` 查；没写规则的工具查不出来」。因此 B 侧交自检结果时**必须引用 `hookup` 的「写了规则的芯片 N 种 / 对上 M 颗」原文**：`N=0` 时只能写「hookup 未覆盖（库内无接法规则），命令 exit 0 空转」，**严禁简写成「hookup 通过」**。（`hookup` 有规则的件只可能来自 PartsLib 里人工按 datasheet 编写过 `[hookup]` 并经 `S/SKILL.md:286` 验证的库件——那种符号 `.toml` 里带 `[hookup]`；`lib pull` 的原生立创符号 json 不带。）
4. **默认 `erc`（含多数情况下的 ERC）抓不到器件脚功能冲突、选型错误、隔离失效与开放题等价判断**：
   - 脚功能冲突：丙 MCU 源把 `BOOT0_N` 接到了 `U1.12 (PA0)`（真正的 `PB8-BOOT0` 在 pin 60），默认 `erc` **完全没有识别出这个脚功能冲突**，只报了 54 个未提及脚悬空（`丙报告:131,161`）。`--pins` 只按库 `Pin Type` 查电气类型冲突（输出/电源/接地冲突，`erc --help`），脚是不是 `BOOT0` 功能它也不知道——`--pins` 能否抓到 `BOOT0_N` 未证 `[U]`，不得声称能抓。
   - 隔离/安规与共地：`opto_common` 光耦初次级两侧共用 `GND`，默认 ERC 不报隔离失效（`丙报告:131,161`）。安规爬电间隙规则需显式配网络类与 `creepage_style` 等规则文件（`S/SKILL.md:301`），属于 PCB 规则检查，且静态检查不等于安规认证。
   - 选型/参数/极性/拓扑合理性：`S/INSTALL.md:77` 原文「工具可以检查文件结构、铜连接和配置规则，**器件引脚功能、极性、选型及实际电气设计仍须核对**。不能把布通或 DRC 通过等同于已具备生产条件。」例如 LED 限流电阻阻值是否合适、`DIODE` 1=K/2=A 与 `LED` 1=A/2=K 有没有接反、LDO 输入输出电容耐压与 ESR、反激同名端极性反馈方向、`NC` 与悬空脚决策，都要 Agent 自己对照 datasheet 做工程判断，机器全绿不能代替。
   - 开放题等价设计判断：`docs/draw-development-process.md:107` 规定开放题允许等价选型/等价电路实现——参考 `check`/`erc` 更不可能判断「另一种方案是否等价满足需求」，这只能靠 01 冻结意图 + C 独立电气审查（`draw-development-process.md:121`）。
5. **官方 `format validate` 与宿主三关不在参考自检链内**：参考工具没有立创官方 `lceda-pro format validate`（`docs/draw-development-process.md:331`）。丙用官方 `format validate` 检查参考 17 页，结果全部 `ok=true, error=0, warning=1`（唯一 warning 为 `COMPANION_MISSING`：`SCH_PAGE` 缺 `CANVAS` 画布配置块，官方提示编辑器将使用缺省画布）+ `info=1`（SOP 允许的 `REF_UNVERIFIABLE`），**未达到 boardwise 交付要求的 `error=0, warning=0`**（`丙报告:12`）。同时参考的「出图框0/压标题栏0/重叠0」只是提示计数、不改几何也不拒写（`draw-development-process.md:331`、`丙报告:42`）；参考自带渲染 PNG 也**不是立创宿主原生渲染**（`丙报告:43,94`）。
   - 给 B 侧的定位：阶段一 B 侧按参考原生流程交付**离线候选工程与自检证据**，不得把参考离线 `render` PNG 或 `check` 全绿宣称成「过了立创原生三关/可交付给用户」。宿主加载→保存→关闭从磁盘重载→`Protel2` 逐脚核对→宿主原生 PNG 三关，以及官方 `format validate`，按 `docs/draw-development-process.md:36,121-123` 由后续获准的串行真机环节与 C/D 独立评审执行（B 侧本阶段禁真机/bridge）。
6. **推荐的补充自检（标注为 B 侧对齐双绘逐脚验收的加强步骤，非参考 SOP 原步骤）**：
   - 参考自带 `netlist` 命令（`netlist --help` 实测）：`easyedatool netlist <工程> --format csv -o <B侧目录>/netlist.csv`（`--format` 可选 `protel`/`csv`，不给看扩展名，`.csv` 写 CSV、每引脚一行；`--help` 说明 CSV 每引脚一行）。B 侧在自审目录导出 CSV 后，用脚本/逐行阅读把**每个器件每一脚的实际网络**与自己 01 阶段冻结的期望电气表（开放题为冻结意图，复现题为源网表）逐脚对拍：输出精确匹配脚数/总声明脚数、错网脚清单、未提及脚是否混入任何非预期网、显式 `nc` 脚是否确为无网。
   - 这一步正是丙校准 `ref_measure.py` 的核心做法（`丙报告:26,100`），能一举堵住「`check` 只自比 PCB、`erc` 不懂功能、`hookup` 空转」三大盲区。若 CSV 中包含未提及的悬空脚（如显示空网或 `$...` 默认名），逐脚分类统计，不混入声明网。

---

## 5. SOP 原文 vs 丙校准脚本用法冲突/差异专表（不强行调和）

按任务书 §⑤ 要求，把 SOP 怎么写、丙脚本怎么做、导致什么差异逐条摆明：

| # | 议题 | 参考 SOP 原文怎么说 | 丙校准脚本/报告怎么写 | 导致的实际差异与对正式 B 侧的裁决 |
|---|---|---|---|
| 1 | 从零画原理图的命令 | `S/SKILL.md:295` 与 `design-format.md:524` 把 `--schematic-only` 定位在「板子布好了，只重画原理图」/「换图框、改排法后用」；`--help` 说板子上缺器件或封装就不干。SOP **未给**「从零只画原理图」专门命令 | 丙 C1 主臂从零用 `gen <toml> --out <out> --no-pour`（不带 `--schematic-only`，`logs/ldo__pages_erc__gen.txt:1`） | 从零建出了 `sch/` + 完整自动摆放但无走线的 `pcb/PCB1.epcb2`，并触发 PCB 飞线 DRC（`没连上 10` 等）噪音。正式 B 侧首建沿用 `gen --out ... --no-pour --layout pages`，并在读反馈时忽略 PCB 飞线噪音、只看 ERC 与原理图项 |
| 2 | `--no-pour` × `--schematic-only` 互斥 | `gen --help` 把两者平列展示，未写互斥 | 丙首版 `run_supplementary_c2.py:111` 两者同传失败；`run_supplementary_c2_v3.py:111` / `_v4.py:111` 改为仅传 `--schematic-only`；`丙报告:117` 记「与 `--no-pour` 互斥，不可同传」 | 若 B 侧机械地把「首建参数」+「`--schematic-only`」叠加会直接报错。规则写死：**首建用 `--no-pour` 不用 `--schematic-only`；迭代重画用 `--schematic-only` 不用 `--no-pour`** |
| 3 | 核心识别与 `ic` 字段 | `design-format.md:160` 自建符号写 `ic = true`；`:338` 库件「库里位号是 U 的件原理图上按芯片排」；`:325` 库件不写 `sym`/`fp`（也未给 `ic` 覆盖口） | 丙主臂用 `lcsc` stock 库（`T?` 变压器漏核心、`U?` MOS/电容误判核心）；`dq` 控制臂直接改**隔离库副本**里 3 个符号 JSON 的 `designator` 字符串（`丙报告:24`），而非改 TOML | stock 臂出现 flyback S-22 `40/44`、原副边穿插视觉判废；`dq` 改库元数据臂升到 `44/44` 但含非 SOP 的库干预。正式 B 侧默认 **stock 不改库元数据**（保真实 baseline），若主代理/岳允许库副本 `designator` 修正须统一授权并记干预台账（§2.6） |
| 4 | `nc` 写法与 ERC 退出码 | `design-format.md:332`、`S/SKILL.md:251,266` 要求把 NC/DNC/未用 IO 写进 `nc` 以画 × 且让 `erc` 不报悬空（`erc` 有警告 exit 1） | 丙为了对齐「源未声明 NC、未提及脚不得冒充 NC」的口径，**`nc` 一律不写**（`丙报告:25`） | 丙保住了「未提及脚 0 混入」与显式 NC 纯度，代价是 `erc` 稳定 exit 1 带 `CHECKFLOATPIN` 警告（MCU 54 对象、flyback T1.2/T1.5）。正式 B 侧按题面类型区分：自然语言开放题可依据 datasheet 写 `nc` 并登记依据；指定复现题源未声明 NC 时不强行写 `nc`，如实解释 ERC 警告（§2.3） |
| 5 | `lib pull` 后是否 `lib build` | `S/SKILL.md:278-283` 的 `lib build` 出现在「按 datasheet 做新件（`.toml`+`.pins.csv`）」流程里；`lib pull` 在 SOP 单独描述为「拉符号、封装…建草稿 `part.toml`」（`commands.md:1064`） | 丙 `setup_lib_and_plan.py:57` 先 `lib pull --no-3d`，又在 `:70` 跑 `lib build --no-preview` | `lib build` 日志报 `没有要生成的（symbols/<符号名>.toml、footprints/<封装名>.toml 都没有）`——纯拉取件不需要 `lib build`（`lib pull` 已直接写 `symbols/*.json`）。B 侧备库阶段只做 `lib pull`，无需 `lib build` |
| 6 | 分块来源与题面输入 | 参考 SOP `S/SKILL.md:221` 要求 Agent 按电路功能自己划分 `[[blocks]]` 并给 `title`；`docs/draw-development-process.md:113,117` 规定正式双绘自然语言题 A/B 只拿逐字相同的中立题面、不互喂中间规格 | 丙属于给定源输入的校准实验：按 boardwise 的 `presentation.json` `islands` 机械映射 `group` 与 `title`（如 `title = "bridge: power_stage"`，见 `toml/flyback__pages_erc.toml:13-31` 与 `丙报告:25`） | ① 丙的块划分来自 boardwise 既有产物，正式自然语言双绘 B 侧**严禁**读取 A 侧 `presentation.json`/`islands`/源网表/冻结意图文件，必须自己从题面做功能分块并起工程师风格的 `title`（如 `"5V Input & LDO 3V3 Regulation"` 或简洁中文功能名，避免机械前缀）；② 丙复用 boardwise 指定 `lcsc` 映射（`setup_lib_and_plan.py:98-104`）也是校准设定，正式自然语言题 B 侧应**自主选型**，其选型与 A 侧不同属开放题等价范畴（`draw-development-process.md:107`），不与 A 侧互喂 C 号 |

---

## 6. 问题 6：给 A 侧的可借鉴方法 vs 不可照搬的缺陷

> **硬边界（先于一切方法借鉴）**：`docs/draw-development-process.md:55-56,116-117` 已终裁——旧「R-B：参考工具作 boardwise C1 初稿通道/适配器」**已撤销**；`easyedatool` 只作 B 侧独立参照流程与对照基准，**绝不作为 A 侧初稿来源、底稿、布局或网表输入**。A 侧子代理**严禁调用 `easyedatool` 生成任何底稿/布局/TOML 网表**，下面借鉴的纯粹是 **Agent 的工作方法、信息组织与自检纪律**，不是把参考工具接进 A 侧链路。

| 维度 | 可借鉴给 A 侧的 Agent 工作方法 / 信息组织 / 自检闭环（吸收思想，用 boardwise 现有工具落地） | 不可照搬的参考工具特定 TOML 格式 / 机制 / 风格缺陷（A 侧坚决排斥） |
|---|---|---|
| 单一意图源与确定性 | ① 把电路意图收敛成**一份显式、可读、可 diff 的结构化文档**，改电路改意图源再生成，不手改底层输出记录（对应 `S/SKILL.md:233,317`）。A 侧对应：01 冻结意图（记 SHA-256，`draw-development-process.md:109`）+ 现行 `PresentationSpec` / `.eprj3` 离线生成手册，不手改 `.esch2` 原生 ticket 记录。② 固定时间戳/版本复现与 diff 意识（`[project] time` 思路）→ A 侧用文件哈希与版本化 `LayoutPlan`/工作单追踪「哪次修改引入了什么差异」。 | **不把 easyedatool TOML 格式搬进 A 侧**（`[[parts]]`/`nets = {…}`/`[[blocks]] regions` 是参考私有 schema，且与 PCB 毫米坐标、封装强绑定）。A 侧继续用 `PresentationSpec` / `.eprj3` 主链，绝不另造第三套 TOML 平行序列化格式（违 `AGENTS.md` §0.3）。 |
| 语义分块与标题表达 | ① 先按电路功能划块再给块起**讲清信号流的标题**（如 `demo.toml:50` `"5V in -> LDO 3V3 -> LED"`），让标题本身帮助读者建立阅读预期。② 核心—附件显式归属意识（哪些阻容是某颗 IC 的外围，哪些去耦独立成排）。A 侧对应：Agent 显式语义分岛、写清 `modules`/`islands` 的阅读方向、`core` 与 `modules[].attach`（`boardwise-draw/SKILL.md:66-71`）。 | ① `lcsc` 核心识别绑死库 `designator` 的 `U` 前缀，导致 `T?` 变压器漏核心、`U?` 电容/MOS 误判核心且**无 TOML 字段纠正**；自建 `ic` 又丢原生图形。A 侧必须坚持**显式语义 `core`**，绝不靠位号字母前缀猜核心。② 分块框标题机械拼接、跨核心/跨岛一刀切断铜换标签的窄构造——A 侧岛内短网必须实线连通（`AGENTS.md` 与 `boardwise-draw` P7），网络标签只许跨岛信号边界。 |
| 核心与附件判据 | 借鉴「附件必须能追溯到它所服务的核心脚」的语义核查：每个非核心外围件自审时要能回答「这是谁的偏置/去耦/反馈/保护，接在哪个脚网之间」，避免孤岛附件。 | 逆向判据「恰好一脚接核心网」+「超高页时两头电源/地电容自动脱钩改旗标排」（`design-format.md:523`）是固定启发式，不保证符合工程师阅读逻辑（如把本该贴近核心某个电源脚的电容抽走单列）；A 侧由 Agent 按 datasheet 参考应用与功能语义决定 `attach`，不让死公式替代理解决定。 |
| 风格与排版理念 | 「**干净可读 > 强行多连铜但乱**」这一被丙盲读证实的经验（`docs/draw-development-process.md:333`：参考即便退化输出也在盲读中赢了当时 boardwise 编译器多弯/穿引线/线压字的图）——A 侧自审要把**线不压字、不穿本体、少无意义折弯、阅读链顺**放到与连通同等重要的位置，机器 `ok=True` 不算完。 | 具体风格缺陷一项都不能学（多项直接撞 `boardwise-draw` / S 规格红线）：① S-16 电源地网混打 `NET` 网标、同网一半旗一半标、地旗不显名；② S-20 90° 竖排网标；③ 二端件位号与值横排同一行（违 S-20 默认）；④ 位号放不下自动隐藏只报计数（违 S-21）；⑤ 岛框间距恒 20（违 S-02 ≥100）且块框线像导线误导盲读；⑥ 文字宽按字符数估算导致漏算重叠、`重叠 N` 不拒写；⑦ `build.py` 模式共线重叠造真实铜短接；⑧ 核心/块流向不可控导致输入在右输出在左、原副边穿插（违 P7.2）。A 侧严格按 `docs/schematic-style-spec.md` 与 `boardwise-draw` 视觉闸逐条判。 |
| 自检闭环与「防空转」意识 | ① **分层检查、不拿一个绿灯代替全部**：文件结构/互比（`check`）、原理图 ERC 规则（`erc`）、应用接法规则（`hookup`）分开看。② **「未启用/未覆盖明示，不拿 0 充数」的纪律**（参考做得好的地方：`hookup` 明说「工程里没有元件库写了规则的芯片」、`S/SKILL.md:16` 要求未开 `check_dangling` 时显示「未启用」而不是冒充 0 违规）——A 侧直接借鉴到三关与审查：每次报告必须写清**检查器实际覆盖了多少对象**（如规则覆盖数、核对脚数），防止 `hookup 0 规则 exit 0`、`drc 未启用项显示 0` 这类**空转假绿**（丙 17 臂 `hookup` 空转、boardwise 侧 `audit-page` 与内部 T 接口径问题都是同类教训）。③ `review` 按内容哈希记已审、改动即失效（`review --help`、总纲 `:331`）→ A 侧严格执行「源/意图变从 01 重来、图纸变从 02 重验 02+03」（`draw-development-process.md:124`）。④ 自审必须亲看渲染图（`S/SKILL.md:324` 反向同理：机器全绿也看不出选型/极性错，渲染图也必须看对地方）+ 人机互斥/改前关页改后重开保护现场。 | ① `check` 只比自家原理图↔自家 PCB，不比外部源/冻结意图——A 侧绝不能拿「自洽 diff=0」当电气验收，必须做宿主重载后 `Protel2` 对 01 冻结表/源网表逐脚比对。② `hookup` 依赖人工给库件预写规则导致对陌生题 0 覆盖，以及默认 ERC 抓不到 `BOOT0_N` 脚功能冲突和光耦共地——A 侧审查规则库不能假设覆盖，C 独立审查必须人工/模型核 datasheet 脚功能与拓扑。③ 参考没有官方 `format validate`（丙全 17 页 `0E/1W` 缺 `CANVAS`）——A 侧必须坚持 `.eprj3` + 官方 `format validate`（`error=0, warning=0`）+ 宿主重载 Protel2 + 原生 PNG 三关。④ 参考 `serve`/`/api/edit/sch` 在本机 `os error 5` 不可用、手改 `.esch2` 重 `gen` 被冲掉、`layout.toml` `[sch]` 依赖自家窗口会话——A 侧局部修改走受守卫的 `agent-adjusted` 主链（`move-propose` → `edit plan --move` → `moveblock` 逐脚后置条件 → 授权后 `edit preview/apply`），不走参考私有 HTTP 接口。 |

---

## 7. 反向核对与交付验收自证

本节结果同时以机器可读形式落盘在同目录 `evidence_notes.json`（由只读核验脚本现场重跑 `--help` 与文件读取计算生成）。

### 7.1 命令参数 vs `--help` 逐项核对

本报告与 `B_SIDE_PLAYBOOK.md` 出现的所有命令行参数逐项与实测 `--help` 比对（含全局 `--no-drc`）：

| 命令 | 报告使用到的 flag | `--help` 实测比对结果 |
|---|---|---|
| `easyedatool`（全局） | `--version`、`--help`、`--no-drc` | 全部存在于 `--help` Options |
| `gen` | `--out`、`--no-pour`、`--layout`、`--schematic-only`、`--no-drc` | 全部存在于 `gen --help`；未写 `--lib`（`gen` 确实没有） |
| `check` | `--rules`、`--json` | 全部存在于 `check --help` |
| `erc` | `--pins`、`--top`、`--rules`、`--json` | 全部存在于 `erc --help` |
| `hookup` | `--lib`、`--json` | 全部存在于 `hookup --help` |
| `render` | `--view`、`--out` / `-o`、`--page`、`--ppmm`、`--font` | 全部存在于 `render --help`；`--view` 取值限定 `top, bottom, layers, sch` |
| `pdf` | `--out` / `-o`、`--font` | 全部存在于 `pdf --help` |
| `view` | `--page`、`--find` | 全部存在于 `view --help`（仅作 SOP 说明，B 侧离线自审不推荐执行） |
| `netlist` | `--format`、`--out` / `-o` | 全部存在于 `netlist --help`；`--format` 取值 `protel, csv` |
| `footprint` | `--name`（仅在说明封装检查单时提及 `footprint list` 与 `<标准名>`，以及 `design.toml --name`） | 全部存在于 `footprint --help` |
| `repair` | 位置参数 `<INPUT>`（未加额外 flag） | 与实测 `repair --help`（`exit=0`）一致 |
| `orcad` / `altium` | `--out`、`--netlist`、`--name`、`--json`（仅 `orcad` 有 `--json`） | 全部存在于各自实测 `--help`；`altium --help` 无 `--json`，报告未给 `altium` 写 `--json` |
| `lib` / `lib pull` / `lib search` / `lib list` / `lib status` / `lib build` | `lib` 级 `--lib`；`pull` 的 `--lib`、`--no-3d`、`--fresh`、`--preview`；`search` 的 `--lcsc`、`--footprint`、`--pin`、`--status`、`--category`；`list` 的 `--lib`；`status` 的 `--fetch`（仅作禁项警告）；`build` 的 `--no-preview` | 全部存在于对应实测 `--help`（含 `lib list --help` 实测 `exit=0`、`--lib` 在 Options 中） |

特别标注两处「`--help` 之外但有实测依据」的事实，不伪装成 `--help` 原文：
1. `--schematic-only` 与 `--no-pour` 互斥：依据 `丙报告:117` 及 `run_supplementary_c2.py:111` vs `run_supplementary_c2_v3.py:111` 脚本 diff 与 v4 成功回执。
2. `pages` 核心画线机制（跨核心换标签、同网多核心一棵树等）与核心 `U` 前缀判据：依据 `docs/draw-development-process.md:325-328`（逆向已核实部分）与 `design-format.md:338` 原文「库里位号是 U 的件原理图上按芯片排」及丙实测，不冒充 `SKILL.md` 原话。

### 7.2 引用路径存在性与「已支持 / 不支持」原句抽查

本批写完后用单进程 Python 脚本做以下三项硬核对（实测结果写入 `evidence_notes.json`）：
1. 报告中引用的所有外部参考文件与本地证据文件逐个 `is_file()` / `is_dir()` 检查存在，记录 SHA-256；
2. 抽取 **6 条**「已支持 / 不支持」断言（超过任务书要求的 3 条），每条到所引文件**指定行号**做逐字子串匹配（非模糊转述）：
   - 断言 A（支持 `--schematic-only` 保 PCB）：`S/SKILL.md:295` 含 `只换原理图，PCB 一个字节不动`；
   - 断言 B（不支持 `pages` 子命令）：实测 `pages --help` `exit=2` 且 stderr/stdout 含 `error: unrecognized subcommand 'pages'`；
   - 断言 C（不支持在 `[[parts]]` 写未知字段/未知键拒绝）：`design-format.md:8` 含 `写错字段名会报错（不认识的字段一律拒绝）`；
   - 断言 D（支持 `power`/`ground` 自定义名单）：`design-format.md:517` 含 `ground = ["GND", "GND_ISO"]` 且 `:518` 含 `power = ["+3V3", "VIN"]`；
   - 断言 E（不支持自动磁件/绕组建模字段）：`transformers.md:70` 含 `也没有可直接写入设计/布线文件的磁芯/绕组参数表`；
   - 断言 F（不支持「`--forget-sch` 可随意丢弃重排」与「外部手改自动回放保留」）：`S/SKILL.md:299` 同一行同时含精确子串 `在外面（嘉立创里？）改过` 与 `layout --forget-sch`（脚本用固定精确子串逐条验证 `match == true`，结果落 `evidence_notes.json`）。
3. 校验输出 JSON 可被标准 `json.loads` 解析、不含工程容器扩展名文件入 git。

### 7.3 本批未做项与已知边界（如实披露）

- 未运行任何 `gen` / `pages`（非子命令）/ `build` / `serve` / `view` / `lib pull` / `route` / `pour` / `repair` / `--write` 命令；未写任何 `.eprj3` / `.esch2` / `.epcb2` / TOML 工程文件；未触发 `lceda-pro` 官方 CLI。
- 因此：`gen` 对输入 `.toml` 带 BOM/CRLF 的容忍度 `[U]` 未测；`gen` 遇到未缓存 `lcsc` 时是否确实自动联网拉取未实测（标文本强暗示 `[U]`，手册按最严离线预检防堵）；多页 `pages` 第 2 页起的 `.esch2` 命名规则未实测 `[U]`；`render --view sch` 多页 `-o` 文件命名规则未实测 `[U]`（手册要求按 stdout 核对或 `--page N` 指定不同 `-o`）；`lceda-pro format validate` 本批未重跑（引用丙 `0E/1W` 已落盘结论）。
- 参考工具的逆向机制描述（如行距 40、附件一脚判据、标签树规则）引用自现行 `docs/draw-development-process.md` §7.1 与丙实测报告，本批未重新做逆向工程。
