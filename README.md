# boardwise

English | [中文](#中文)

A local AI-assistant harness for schematic and board judgment, controlled drawing
and guarded edits — built for EasyEDA Pro (立创 EDA 专业版) and KiCad files, and
usable by coding agents such as Claude Code, Codex, Kimi Code and DeepSeek Harness.

**Version status.** Latest stable release: **`v0.6.8`**
([release notes](docs/releases/v0.6.8.md)). Current development / pre-release
version: **`0.6.9-rc.4`** — pre-release candidate `v0.6.9-rc.4` is published on
[Releases](https://github.com/XiangyuYue/boardwise/releases)
([notes](docs/releases/v0.6.9-rc.4.md)), and `main` continues to receive review
fixes on top of that candidate.

**Channel and host scope.** Offline parsing and judgment run headless on `.epro2`,
`.eprj3` and KiCad files with no editor open. For live EasyEDA Pro work the
**official `lceda-pro` CLI is the primary channel** and the connector bridge is a
compatible fallback. EasyEDA Pro **V4** is the supported online host target
(V3 3.2.x online support has ended; legacy containers are still parsed offline).
KiCad support covers offline review of flat, single-sheet `.kicad_sch` and
`.kicad_pcb` files. Every write goes **preview → authorize → readback**.

## Showcase: a 256-LED matrix badge schematic, drawn from scratch

Three A2 sheets, rendered natively by EasyEDA Pro from a standalone `.eprj3`
project built from scratch — not a composite mock-up. Open each image for the
full-size page.

[![Prompt badge schematic sheet P1: USB-C power, 3.3V LDO, CH32V203C8T6 MCU, IMU and SWD, native EasyEDA Pro render](docs/assets/badge-schematic-p1.png)](docs/assets/badge-schematic-p1.png)

[![Prompt badge schematic sheet P2: left 128-LED matrix LED1-LED128 and HT16K33A U4 with I2C1 pull-ups, native EasyEDA Pro render](docs/assets/badge-schematic-p2.png)](docs/assets/badge-schematic-p2.png)

[![Prompt badge schematic sheet P3: right 128-LED matrix LED129-LED256 and HT16K33A U5 with I2C2 pull-ups, native EasyEDA Pro render](docs/assets/badge-schematic-p3.png)](docs/assets/badge-schematic-p3.png)

- **Circuit.** 32×8 red 0402 LEDs (256 total) driven by two 28-pin HT16K33A drivers,
  one 16×8 half each, on separate I²C buses (`I2C1` and `I2C2`) with 4.7 kΩ pull-ups
  to 5 V. CH32V203C8T6 MCU with a 12 MHz crystal; USB-C power and USB data (5.1 kΩ CC
  pull-downs, 33 Ω series resistors) through a 0.75 A PPTC fuse into a ME6211 3.3 V
  LDO, while the two drivers run on 5 V. LSM6DS3TR-C six-axis IMU on 3.3 V SPI,
  RESET / BOOT / MODE buttons, and a 1×4 SWD header.
- **How it was made.** An offline generator wrote `.esch2` pages into a fresh
  `.eprj3` project and passed them through the official `lceda-pro format validate`
  CLI before loading them into EasyEDA Pro — zero mouse-drawn placement edits.
- **Measured three-gate verification on the delivered project:**
  1. `format validate` passed on all three pages with **0 errors and 0 warnings**.
  2. The host-exported Protel2 netlist matched all **73 expected multi-pin net
     member sets exactly** (**73/73**), kept all **31 NC pins** off every multi-pin
     net, placed **0 pins on more than one net**, and accounted for **294 business
     components** (30 + 132 + 132) matching the page designators one to one.
  3. Independent visual review inspected full native renders and detail crops.
     Host ERC reports **0 errors** (`NETOBJECTONGRID` is **0**; 9 `ATTRMATCHCODE`
     attribute-match warning groups remain as hints).
- **Honest boundary.** This is a **schematic-only** deliverable — PCB layout was
  not part of it and it is not production sign-off. Every part has an LCSC C-number,
  but JLCPCB SMT stock for 28-pin HT16K33A (`C5444738` SSOP / `C5444737` SOP) was
  **0** when checked at selection time (smaller packages lack the ROW count for a
  16×8 half screen), so sourcing must be arranged before assembly.

## What boardwise does today

**1. Schematic and PCB review (the judgment layer).** One `boardwise checkup`
combines **24 design rules**, power-path and protection tracing, host checks that
actually ran, and missing datasheets. It checks circuit semantics rather than
re-running fab DRC: LDO headroom, sampling bias, divider tolerance, capacitor
voltage rating, TVS/LED sizing, USB CC pull-downs, NC/must-connect nets, and power
paths from source to load under stated operating conditions. Domain rule families
cover FOC power stages, high-speed constraints, crystal, MCU supply/reset and
derating. KiCad single-board archives are read by the same rule engine.

**2. Honest verdicts and evidence, never a cosmetic pass.** `completion.verdict` is
three-valued (`complete`, `complete-with-open-items`, `incomplete`); `exit 3` means
the review was incomplete or could not be proven, never "clean". Datasheet-gate
rules only count verified facts, and machine-computed parameters are kept separate
from verified safety evidence. Recent additions on `main`:

- `reviewScope` and a front-page scope/board-inventory plus five-bucket
  manufacturability summary in `board-report.md`.
- Multi-PCB honesty: when one BOARD links several PCB documents without a partition
  map, `footprintScope.checked` is `false`, false missing-footprint ERRORs are
  suppressed, and `completion.verdict` stays `incomplete` (with `mayQuotePassed`
  false) instead of claiming a check that never ran. CLI `--resume` keys keep the
  two PCB units separate.
- Assembly-aware duplicate designators: `DuplicateDesignators` triages per-placement
  `Add into BOM` / `Convert to PCB` flags into `INFO` (all explicitly unmounted),
  `WARN` (mixed) or the legacy `ERROR` (fitted, undeclared or conflicting; unchanged
  when flags are absent).
- Additive `boardEndpoints` in `pcb_review` that discloses mounting / unnamed /
  unassigned pad endpoints and flags nets whose endpoints need external circuit
  evidence, without creating findings or changing verdicts.
- Faster, reproducible workflows: `review finalize --dry-run` (validation with no
  writes or receipts), `parts hunt --cache-only` (local cache only, zero network
  calls), compact paged `review_read` on DSH, and opt-in bridge `sys.get_document_source`
  / readback paging (`offset`, `limit`, `refs`, `nets`) with `withHash` snapshot hashes.

**3. Controlled schematic drawing.** The agent states function: which parts form a
functional island, which part is its core, the reading path and where supporting
branches attach. The compiler handles deterministic geometry, wires, flags and
avoidance checks. Every delivery must pass three separate gates: compiler/format
validation, pin-by-pin netlist readback against the source netlist, and native-render
visual review. Alongside the interactive compiler chain (`profile` → `draw preflight`
→ `draw compile` → `draw plan` → `draw apply` → readback → render → `draw lint`),
the offline `.eprj3` + `.esch2` route validated by `lceda-pro format validate`
(shown above) produces complete multi-sheet projects without driving canvas clicks.
This is bounded, contract-driven capability — **not a promise of one-click generation
for arbitrary circuits**.

**4. Guarded local edits and review-to-canvas marks.** Findings can be drawn back
onto the open page with `review-mark`. An edit plan previews a proposed change
(component value, adding a part, single-pin connection, RC/divider insertion, local
block move), applies only with authorization, then reads back and re-reviews to
confirm the original problem is gone. Datasheet research via `parts hunt` follows a
staged download → search → verbatim-quote facts → explicit unresolved flow and
cannot invent `verified` safety facts.

**5. PCB review and fabrication exports — not automatic layout.** Boardwise reviews
PCBs (pad overlap, silkscreen over pads or under bodies, footprint consistency,
clearance/DRC metadata and domain families) and offers a read-only `boardwise pcb gate`
that checks active document identity, host DRC and a fresh `checkup`. One
`export-fab` command writes the whole fabrication bundle — Gerber, pick-and-place
coordinates and BOM together (the netlist is read internally for review, not
exported by a separate netlist command). **Boardwise does not do automatic PCB
placement or routing.**

## Try it offline in two commands (no editor required)

Install from source in a virtual environment with `python -m pip install -e .`
(Python ≥ 3.10). The bundled sample project uses the repository's parts library
and needs no editor or connector:

```bash
boardwise review reviewsets/injected/ldo-no-headroom.epro2
boardwise checkup --file reviewsets/injected/ldo-no-headroom.epro2 --out outputs/review/ldo-demo
```

**Expect exit code `1` from both commands.** The sample ties regulator U5's input
and output to the same 3.3 V rail, so the `path-ldo-dropout` rule reports **0 mV**
of headroom where **400 mV** is required.

`review` prints the finding. `checkup` also writes `report.md` and `report.json`
under `outputs/review/ldo-demo`. In `power_paths.boards[]`, trace `paths` from
`U5.5` to `U1.16` and read `questions`: the wiring identifies the load, while the
engineer still has to confirm its operating mode (`Boardwise.SupplyMode`).
For your own board, use a fresh `--out` directory and read the
[power review guide (Chinese)](tasks/l4_usage.md) for operating conditions and
estimation limits. Verify startup, protection and temperature on real hardware
before sign-off.

## Architecture, installation and hosts

Everything runs on your own machine over loopback — no cloud service is required.

```text
AI coding agent (Claude Code / Codex / Kimi Code / DeepSeek Harness)
  │  CLI, SKILL.md, or DSH tools
  ▼
boardwise offline engine    parsers · 24-rule engine · power paths · draw compiler · edit plans
  │  primary: official lceda-pro CLI (read-only evidence)   fallback: bridge
  ▼
lceda-pro CLI / bridge daemon + EasyEDA Pro V4 connector (.eext)
  ▼
EasyEDA Pro V4 editor · KiCad (offline file review today)
```

**From Releases.** [Releases](https://github.com/XiangyuYue/boardwise/releases)
carries `boardwise.exe` (single-file Windows CLI with embedded Rust core and parts
library), `boardwise-connector-0.6.4.eext` (or `boardwise-connector-x.x.x.eext` for
live editor access; offline review needs no extension) and `boardwise-dsh-0.6.9-rc.4.tgz`
(or `boardwise-dsh-x.x.x.tgz`, the optional DeepSeek Harness plugin — see
[dsh-plugin/README.md](dsh-plugin/README.md)), plus `VERIFICATION.md` with build
hashes. Windows `boardwise.exe` is unsigned and may trigger SmartScreen; verify
SHA-256 against the release verification notes. Python ≥ 3.10 is needed only for
source installs. Primary environment is Windows; offline review likely works on
macOS/Linux, but bridge and live host paths are unverified there.

From a clone, run `python -m pip install -e .` and `boardwise doctor` to confirm a
healthy install. For live access, import the `.eext` into EasyEDA Pro and grant its
external-interaction permission.

- **Give your AI the review SOP.** `boardwise install-skill` installs the skill for
  Kimi Code and Claude Code (`--harness kimi` or `--harness claude` for one side);
  `boardwise install-skill --harness dsh` installs into the workspace `.agents/skills`
  for DeepSeek Harness, and `boardwise install-skill --agent` prints a paste-in prompt
  for any other agent. Existing differing files are backed up, never silently
  overwritten. Inside a clone of this repository, `AGENTS.md` already routes agents
  to the SOP.
- **Daemon startup and pairing.** The bridge daemon starts itself when a command
  needs it — the CLI starts it on demand and waits for the port (log in
  `${BOARDWISE_HOME:-~/.boardwise}/log/daemon-<date>.log`). Set
  `BOARDWISE_NO_AUTO_DAEMON=1` to disable that automatic start if you run the daemon
  yourself (foreground: `boardwise bridge start`). Pairing is explicit: read the
  8-character code in the extension's **About…** panel and run `boardwise bridge pair`
  with it; tokens are never displayed. With several editor windows open, address one
  with `--project <name>` or `--instance <windowKey>` — never rely on guessing.
- **Versions and exit codes.** Daemon and connector need matching `major.minor`
  series; patch numbers are independent. Newer actions on an older connector return
  `UNKNOWN_ACTION`. Review exit code `1` means an ERROR was found; `3` means
  incomplete/unproven (including empty or missing data or an incomplete completion
  verdict); `0` can still carry open items. Read `completion.verdict` in `report.json`
  and `report.conclusion` for the board verdict — `review finalize` exit `0` only
  proves delivery validation passed, not that the board passed review.
- **File format notes.** Encrypted `.epro2` exports cannot be read — re-export with
  encryption off. A `.eprj2` is a project shell holding no sheet drawings; read live
  or use an `.epro2` backup (`.eprj3` project folders carry `.esch2` page sources).

## Roadmap and current progress

Our product strategy is narrow on purpose: **let the vendor own the transport and
UI channel; we build the offline, domain-aware judgment layer that dares to say
"not proven".** Full authoritative direction and boundaries live in
[docs/roadmap.md](docs/roadmap.md) and
[docs/product-boundary.md](docs/product-boundary.md).

- **Current stage (`0.6.9-rc.4` development cycle).** `v0.6.8` delivered source-to-load
  power paths, protection and reverse-feed review, front-page risk prioritization,
  native-fidelity reads and cross-page identity isolation. The current `main` work
  focuses on **review credibility and reproducibility**: the multi-PCB scope gate,
  board endpoints, assembly-aware duplicate triage, dry-run/cache-only modes and
  paged snapshot reads listed above, together with finalize lint false-positive
  narrowing and a tightened review SOP (batch budgets, partial delivery and scope
  disclosure). Official `lceda-pro` CLI read evidence (`status`, `preflight`, `drc`,
  `netlist`, `render`) is integrated alongside bridge fallback.
- **Schematic drawing quality line (active main focus).** Move from templates to
  **semantic-first, locally stable, text-editable** controlled drawing: explicit
  functional islands, cores and main reading paths declared by the agent, deterministic
  geometry by the compiler, opt-in upstream intent enrichment for supported topologies
  (series branches, RC/LDO, optocoupler and power-entry periphery), and the offline
  `.eprj3` / `.esch2` project-generation route proven by the badge above. Generalization
  across new circuit families is evaluated per case with pin-audit and native visual
  gates — unsupported shapes must fail with a named reason or explicit
  `agent-adjusted` accounting rather than faking a pass. Native symbol art and text
  profile calibration remain explicit gates, not assumed.
- **Cross-board & board-level review deepening.** Project-wide cross-board relations
  and board endpoint context are expanding on the V4 multi-PCB path; coverage and
  false-positive/false-negative measurement of the rule families continue under the
  release tiers (L0–L3) in [testing-doctrine.md](docs/testing-doctrine.md).
- **Toward `v0.7.0` — Rust main-flow migration.** New engine work defaults to Rust
  where supported, with temporary Python fallback only by exception and contract
  alignment first; `v0.7.0` targets Rust handling the supported main flows while
  connector and DSH plugin remain thin TypeScript adapters. The circuit-semantics
  layer (typed, readable projection of netlists for AI consumption) is an ongoing
  exploratory direction, not yet a production guarantee on arbitrary projects.
- **Deliberately out of scope (hard boundaries).** Automatic PCB placement/routing;
  rebuilding vendor fab-process DRC; SPICE simulation (frozen until schematic drawing
  and cross-board network prerequisites are met); cloud/multi-user collaboration;
  letting AI accept datasheet unknowns on the engineer's behalf; submitting paid PCB
  orders, payments or external releases without explicit human confirmation.
  KiCad live-editor integration is planned, not delivered.

## Reference benchmark and drawing guidance: EasyEdaTool (PcbCliTool)

Our schematic-drawing benchmark reference is **[EasyEdaTool](https://github.com/cc38324/PcbCliTool)** (`PcbCliTool`, CLI `easyedatool`). As the project owner noted, EasyEdaTool directly guided us on **how to lower the barrier to schematic drawing and how to draw a schematic correctly**:

- **Lowering the drawing barrier:** instead of asking an AI agent to click coordinates and draw hundreds of wires inside the live EDA GUI, EasyEdaTool takes a **declarative design file (TOML / JSON describing parts, nets, and placement)** and offline-generates a standard EasyEDA Pro folder project (`.eprj3` / `.esch2`, including schematic page layout and wiring). Expressing circuit intent in one compact file instead of hundreds of live-editor tool calls is what makes agent-driven schematic drawing practical.
- **Drawing it right:** generation is paired with **offline pin-by-pin netlist comparison (`check` / `netlist`), ERC, and PDF/PNG rendering for visual review**, separating electrical correctness from readable presentation. Our side-by-side drawing comparisons run boardwise and EasyEdaTool independently from scratch on the same frozen circuit truth and compare netlist-verified correctness, readability, and wall-clock time.
## Evaluation honesty

Review rules are scored against signed evaluation sets split into a development
(tuning) pile and an acceptance (holdout) pile. The harness is built so the acceptance
pile cannot leak into scores: `--split` defaults to `dev`, and holdout records enter
no denominator unless explicitly opted into. Two tuning constants predate the split
discipline; their comments declare the evidence boards they came from, and
`tests/test_doc_claims.py` checks that this disclosure stays in place whenever
holdout-derived constants exist. For the exact scoring code see
[tests/test_017_eval_metrics.py](tests/test_017_eval_metrics.py).

## Earlier reference example (historical record)

An earlier A2 power/control page was assembled with boardwise in EasyEDA Pro and
rendered natively by the host (image below is the original reviewed render, linked
once per language section):

[![Historical A2 flyback power and control schematic, rendered natively by EasyEDA Pro](docs/assets/der114-flyback-a2.png)](docs/assets/der114-flyback-a2.png)

Its recorded result was **95 components, 68 nets and 21 explicitly declared NC pins**;
the live page pin check passed **95/95 components, 68/68 nets, 21/21 NC pins, with 0 shorts**;
**38/38 electrical assertions** passed; and an **independent visual review** passed.
It is an agent-assisted reference example, **not a promise of one-click generation
for an arbitrary schematic**, and **not DRC-clean or production-signed-off** (grid,
attribute and net-name DRC items remained open). That earlier page's result does not
carry over to later pages or arbitrary topologies — use the badge project above for
the current `.eprj3` generation-route evidence.

## 中文

给 AI 助手用的电路「判断层」与受控执行工具：离线读懂立创 EDA 专业版（EasyEDA Pro）
和 KiCad 工程，做原理图与 PCB 审查、受控原理图绘制，以及在立创 EDA 专业版里「先预览、
你授权、再回读」地改图。支持 Claude Code、Codex、Kimi Code、DeepSeek Harness 等编码助手。

**版本状态**：最新正式版为 **`v0.6.8`**（见[发布说明](docs/releases/v0.6.8.md)，也是 Releases
页面的 Latest）。当前开发与预发布版本为 **`0.6.9-rc.4`**：预发布候选 `v0.6.9-rc.4` 已发布在
[Releases](https://github.com/XiangyuYue/boardwise/releases)（见[候选说明](docs/releases/v0.6.9-rc.4.md)），
本地与远端 `main` 分支在这个候选之上继续合入审查线修复。

**通道与宿主口径**：离线解析与判断层不需要打开编辑器。在线操作以**官方 `lceda-pro` CLI 为主通道**，
bridge 扩展为兼容回退。在线宿主只支持立创 EDA 专业版 **V4**（V3 3.2.x 已停止在线支持，老容器文件仍支持
离线解析）；KiCad 目前支持单页非分层 `.kicad_sch` 与 `.kicad_pcb` 的离线审查。所有写操作一律走
**预览 → 授权 → 回读**，任何通道都不给「一句话直接改图」的捷径。

### 主打示范：从零做出的 256 灯点阵徽章原理图（3 页 A2）

下面三页是独立 `.eprj3` 新工程的原生渲染图，不是后期拼图，点开可看完整尺寸原图。

[![提示符徽章原理图 P1：USB-C 供电、3.3V LDO、CH32V203C8T6 主控、IMU 与 SWD，立创 EDA 原生渲染](docs/assets/badge-schematic-p1.png)](docs/assets/badge-schematic-p1.png)

[![提示符徽章原理图 P2：左半 128 灯矩阵 LED1–LED128 与 HT16K33A U4、I2C1 上拉，立创 EDA 原生渲染](docs/assets/badge-schematic-p2.png)](docs/assets/badge-schematic-p2.png)

[![提示符徽章原理图 P3：右半 128 灯矩阵 LED129–LED256 与 HT16K33A U5、I2C2 上拉，立创 EDA 原生渲染](docs/assets/badge-schematic-p3.png)](docs/assets/badge-schematic-p3.png)

- **电路配置**：32×8 共 256 颗 0402 红灯，由两颗 28 脚 HT16K33A 各带一半（每颗 16×8），分走两路
  独立 I²C（`I2C1`、`I2C2`）并配 4.7 kΩ 上拉到 5 V。主控 CH32V203C8T6 配 12 MHz 晶振；USB-C 同时负责
  供电和 USB 通信（CC 5.1 kΩ 下拉、33 Ω 数据线串阻），经 0.75 A 自恢复保险丝进 ME6211 LDO 输出 3.3 V，
  两颗 LED 驱动 IC 用 5 V 供电。LSM6DS3TR-C 六轴 IMU 走 3.3 V SPI，另有 RESET / BOOT / MODE 三个按键
  和 1×4 SWD 排针。
- **制作方式**：离线脚本直接向新建 `.eprj3` 工程写入 `.esch2` 页面，先过官方 `lceda-pro format validate`
  格式校验再交给立创 EDA 专业版加载，全程没有用鼠标在画布上摆件拉线。
- **交付三关实测读数**：
  1. 官方 `format validate` 三页全部 **0 错误、0 警告**。
  2. 宿主导出的 Protel2 网表逐脚比对：**73 个期望多脚网络成员集合 73/73 精确相等**，**31 个 NC 脚**
     全部没有混进多脚网，一脚同时进多个网的数量为 **0**；**294 颗业务器件**（30 + 132 + 132）位号
     与原理图页完全一致。
  3. 独立视觉复核检查了原生整图与局部放大图；宿主 ERC 为 **0 error**（`NETOBJECTONGRID` 为 **0**，
     尚余 9 组 `ATTRMATCHCODE` 属性匹配提示性警告）。
- **诚实边界**：这是**仅原理图**交付，不包含 PCB 布局布线，也不是生产签核。所有器件都有立创 C 号，
  但选型时实测 28 脚 HT16K33A（`C5444738` SSOP / `C5444737` SOP）在嘉立创 SMT 库存为 **0**（24/20 脚
  小封装 ROW 路数不够带 16×8 半屏，因此没有降级），贴片前需要自行安排补货或来料。

### boardwise 现在能做什么

**1. 原理图与 PCB 审查（判断层）。** 一条 `boardwise checkup` 把 **24 条设计规则**、从电源到负载的
供电路径与保护追踪、实际跑到的宿主检查和缺失数据手册汇总到一份报告。我们不做通用工艺 DRC 重造，
专查电路语义：LDO 压差、采样偏置、分压容差、电容耐压、TVS/LED 选型、USB CC 下拉、NC/必连脚闭环、
给定工况下的功率路径，以及 FOC 功率级、高速约束、晶振、MCU 供电复位和降额等领域规则族。KiCad 单板
离线归档走同一套规则引擎。

**2. 诚实结论与证据，绝不粉饰成「通过」。** `completion.verdict` 分三档（`complete`、
`complete-with-open-items`、`incomplete`）；退出码 `3` 表示没审全或证据不足，绝不是「板子干净」。
数据手册闸只认已核验 facts，机器算出的参数与已核验安规证据分开。当前 `main` 上新增的审查改进包括：

- `reviewScope` 作用域披露，以及 `board-report.md` 首屏的板卡清单与五桶可制造性速览。
- 多 PCB 如实门控：一个 BOARD 挂多份 PCB 且缺分区映射时，`footprintScope.checked` 为 `false`，
  不再误报缺封装 ERROR，且 `completion.verdict` 保持 `incomplete`（`mayQuotePassed` 为假），直到
  真正做了封装对账；CLI `--resume` 用消歧键把几份 PCB 分开续跑。
- 按装配标志给重号分三档：`DuplicateDesignators` 读每副本 `Add into BOM` / `Convert to PCB`，
  全部明确不贴报 `INFO`、部分不贴报 `WARN`、多贴或未声明或矛盾保持原 `ERROR`（无标志字段行为不变）。
- `pcb_review` 新增纯增量 `boardEndpoints`：把安装焊盘、未命名或游离焊盘从普通器件脚焊盘里分出来，
  标出需要板外电路证据的网络，不产生 finding、不改 verdict。
- 更快、更可复现的流程：`review finalize --dry-run`（只校验、零写盘零收据）、`parts hunt --cache-only`
  （只读本地缓存、零外呼）、DSH 的 `review_read` 分页精简输出，以及 bridge 源文本与回读接口的可选
  分页参数（`offset`、`limit`、`refs`、`nets`）和 `withHash` 快照哈希。

**3. 受控原理图绘制。** Agent 负责说明功能语义：哪些件是一个功能岛、谁是核心、读者顺着哪条主链看、
附件挂在哪；编译器负责确定性几何、走线、旗标与避让检查。每张图交付前必须分别过三关：编译/格式闸、
对照源网表的逐脚连通回验、原生渲染图独立视觉复核。除了交互编译链（`profile` → `draw preflight` →
`draw compile` → `draw plan` → `draw apply` → 回读 → 渲染 → `draw lint`），上面徽章展示的「离线
`.eprj3` + `.esch2` + 官方 `lceda-pro format validate`」路线可以不操作画布 API 直接生成整份多页工程。
这些都是有合同边界的受控能力，**不承诺任意原理图一键全自动生成**。

**4. 受守卫的局部修改与画布标记。** 审查发现可用 `review-mark` 画回打开的原理图页；改图先生成修改
计划与预览（改器件值、补器件、修单脚连线、插入 RC/分压支路、局部移动功能块），经授权才执行，执行后
自动回读并复审确认原问题消失。手册检索 `parts hunt` 按下载/缓存 → 搜索 → 逐字引文 facts → 显式声明
未解决的分阶段流程走，绝不让 AI 检索参数冒充 `verified` 安规证据。

**5. PCB 审查与打板文件导出（不做自动布局布线）。** PCB 侧做规则审查（焊盘重叠、丝印压盘/入体、封装
一致性、间距与规则集元信息、领域规则族）以及只读的 `boardwise pcb gate`（核对焦点 PCB 身份、宿主
DRC 与新跑 `checkup`）。一条 `export-fab` 同时输出 Gerber、贴片坐标和 BOM 三件套（网表只在内部读取
供审查，没有单独导出网表的命令）。**boardwise 不做 PCB 自动布局布线。**

### 两分钟离线试跑（不用开编辑器）

在仓库根目录激活虚拟环境，运行 `python -m pip install -e .`（需要 Python ≥ 3.10）。自带样例使用仓库
器件库，不需要编辑器或扩展：

```bash
boardwise review reviewsets/injected/ldo-no-headroom.epro2
boardwise checkup --file reviewsets/injected/ldo-no-headroom.epro2 --out outputs/review/ldo-demo
```

**两条命令都应返回退出码 `1`。** 样例故意把稳压器 U5 的输入和输出短在同一条 3.3 V 轨上，`path-ldo-dropout`
规则报出实际压差只有 **0 mV**，而它需要 **400 mV**。

`review` 在终端列出问题；`checkup` 还会在 `outputs/review/ldo-demo` 下写 `report.md` 和 `report.json`。
在 JSON 的 `power_paths.boards[]` 中沿 `paths` 从 `U5.5` 追到 `U1.16`，再读 `questions`：接线能确认负载
通路，但它在这个工况下的工作模式（`Boardwise.SupplyMode`）仍需工程师本人确认。审自己的板时换一个新的
`--out` 目录；工况填法、缺证核对与估算边界见[供电审查指南](tasks/l4_usage.md)。上电时序、保护和温升
仍须在实板上验证。

### 架构、安装与环境

一切计算都在本机回环上完成，不依赖任何云服务：

```text
AI 编码助手（Claude Code / Codex / Kimi Code / DeepSeek Harness）
  │  CLI、SKILL.md 或 DSH 工具
  ▼
boardwise 离线引擎        解析器 · 24 条规则引擎 · 供电路径 · 画法编译器 · 修改计划
  │  主通道：官方 lceda-pro CLI（只读取证）    回退：bridge
  ▼
lceda-pro CLI / bridge daemon + EasyEDA Pro V4 扩展（.eext）
  ▼
立创 EDA 专业版 V4 编辑器 · KiCad（目前为离线文件审查）
```

**从 Releases 安装。** [Releases](https://github.com/XiangyuYue/boardwise/releases) 提供
`boardwise.exe`（单文件 Windows CLI，内嵌同版本 Rust 内核与器件库）、`boardwise-connector-0.6.4.eext`
（或 `boardwise-connector-x.x.x.eext`，在线读编辑器时导入；离线审查不需要它）与
`boardwise-dsh-0.6.9-rc.4.tgz`（或 `boardwise-dsh-x.x.x.tgz`，可选 DeepSeek Harness 插件，详见
[dsh-plugin/README.md](dsh-plugin/README.md)），以及记录构建哈希的 `VERIFICATION.md`。Windows 未签名
的 exe 可能触发 SmartScreen，请按发布验证说明核对 SHA-256。只有源码安装才需要 Python ≥ 3.10。
主环境是 Windows；macOS/Linux 上离线审查理论上可运行，但 bridge 与在线宿主路径在这些平台尚未验证。

源码安装后在仓库根目录跑 `boardwise doctor` 自检。在线读图需在立创 EDA 专业版里导入 `.eext` 扩展，
并允许「外部交互」权限。

- **给 AI 装审查 SOP**：`boardwise install-skill` 默认装给 Kimi Code 和 Claude Code（单边用
  `--harness kimi` 或 `--harness claude`）；`boardwise install-skill --harness dsh` 装到当前工作区的
  `.agents/skills` 给 DeepSeek Harness 用；其它 agent 用 `boardwise install-skill --agent` 打印引导词。
  目标已有异版时会先备份再覆盖，绝不静默冲掉。直接在仓库 clone 里工作的 AI 读 `AGENTS.md` 即可自动找到 SOP。
- **daemon 自动拉起与配对**：需要 bridge 时，daemon 不在会**自动拉起**——CLI 负责 `starts it`（按需启动
  并等端口就绪，日志写在 `${BOARDWISE_HOME:-~/.boardwise}/log/daemon-<date>.log`）。自己管理 daemon 的话
  设 `BOARDWISE_NO_AUTO_DAEMON=1` 关掉自动启动（前台运行用 `boardwise bridge start`）。配对必须显式确认：
  在扩展的 **About…** 面板读 8 位公开配对码，再用 `boardwise bridge pair` 带上配对码执行，token 永不显示。
  开了多个工程窗口时用 `--project <名称>` 或 `--instance <windowKey>` 点名目标，绝不靠猜。
- **版本与退出码**：daemon 与 connector 只要求 `major.minor` 系列一致，补丁号独立；老 connector 收到新动作
  会明确回 `UNKNOWN_ACTION`。审查退出码 `1` 表示发现 ERROR；`3` 表示审查不完整或无法证明（含空模型、缺资料
  或 completion 未完成）；`0` 也可能仍有 open items。板级结论看 `report.json` 的 `completion.verdict` 与
  `report.conclusion`——`review finalize` 退出 `0` 只代表交付校验过了，不代表板子审过了。
- **文件格式提醒**：加密的 `.epro2` 导出读不了，请取消加密重新导出；`.eprj2` 只是工程外壳、不装原理图页，
  要么在线读，要么用 `.epro2` 备份（`.eprj3` 工程目录内按 `.esch2` 页文件存放）。

### 规划与当前进度

我们的策略很窄：**让官方做通道和界面，我们做离线的、懂电路领域、敢说「说不清」的判断层。** 完整权威
方向与硬边界见 [docs/roadmap.md](docs/roadmap.md) 和 [docs/product-boundary.md](docs/product-boundary.md)。

- **当前阶段（`0.6.9-rc.4` 开发周期）**：正式版 `v0.6.8` 已交付从电源入口到逐负载的供电路径、保护、反向
  回供与工作条件审查、首页优先风险、原生保真读取与跨页身份隔离。当前 `main` 的主线是**审查可信度与可复现性**：
  上文列出的多 PCB 封装作用域门控、板外端点披露、三档重号、dry-run / cache-only、分页快照读取，加上
  finalize 文案 lint 误杀收窄与审查 SOP 收紧（批次自停预算、阶段性 partial 交付、作用域披露）。官方
  `lceda-pro` CLI 只读证据（`status`、`preflight`、`drc`、`netlist`、`render`）已与 bridge 回退并行接入。
- **原理图绘制质量主线（当前主攻）**：从模板拼装转向**语义优先、局部稳定、文字可编辑**的受控绘制——
  Agent 显式声明功能岛、核心与阅读主链，编译器做确定性几何；对已支持拓扑提供显式 opt-in 的上游意图
  补全（串联链、RC/LDO、光耦与电源入口外围），并打通上面徽章验证过的「离线 `.eprj3` / `.esch2` 工程级
  生成」路线。跨新电路族的泛化逐案验证，必须过逐脚连通与原生视觉两关；画不了的形状要明确给拒因或如实
  记账为 `agent-adjusted`，不许假装通过。原生符号字形与文字锚 profile 校准仍是显式前置闸。
- **跨板与板级审查加深**：在 V4 多 PCB 基础上扩展跨板连接与板外端点上下文；各规则族的覆盖率、误报与漏报
  测量按 [testing-doctrine.md](docs/testing-doctrine.md) 的 L0–L3 分级闸推进，普通补丁默认 L2。
- **迈向 `v0.7.0` 的 Rust 迁移**：新工具与引擎默认可用 Rust 实现，例外须登记临时 Python 回退并先做合同对齐；
  `v0.7.0` 目标是让 Rust 接管受支持主流程，connector 与 DSH 插件保持薄 TypeScript 适配层。电路语义编译层
  （把网表投影成类型化、可读的电路语言给 AI 阅读）属于仍在推进的探索方向，不提前承诺任意工程的生产可用性。
- **明确不做的事（硬边界）**：PCB 自动布局布线；重造板厂通用工艺 DRC；SPICE 仿真（绘制与跨板网前置未满足前
  冻结）；多用户协作/云服务；让 AI 替工程师接受未知参数；未经你明确确认就提交付费 PCB 订单、付款或对外
  发布。KiCad 在线编辑器联动属于规划中，尚未交付。

### 对标与启发项目：EasyEdaTool（PcbCliTool）

我们的原理图绘制对标项目是 **[EasyEdaTool（PcbCliTool）](https://github.com/cc38324/PcbCliTool)**（离线 CLI `easyedatool`）。正如岳所总结：**它确实指导了我们怎么把原理图绘制的门槛降下来，以及如何把它正确地画好**——

- **把门槛降下来**：不让 AI 在实时立创客户端里逐个坐标摆图元、一根一根拉几百根线，而是把电路意图写成一份**声明式设计文件（TOML / JSON，描述器件、网络与位置）**，由工具离线生成标准嘉立创专业版工程（`.eprj3` / `.esch2`，含原理图分页排版与布线）——用一份清晰的结构化设计替代海量实时界面写调用，使 AI 画原理图真正可落地。
- **把它正确地画好**：生成后配套**离线逐脚网表核对（`check` / `netlist`）、ERC 检查与 PDF / PNG 出图目视复查**，把「电气连对」与「图面画得能看懂」分开闭环验收。我们的双绘对比实验由 boardwise 与 EasyEdaTool 在**同一份冻结电路真值**下各自独立从零画起，横比电气核对结果、视觉可读性与耗时。
### 评测诚实披露

审查规则在带签核标注的评测集上计分，数据分为调参用的 dev 堆和验收用的 holdout 堆。harness 在机制上保证
验收堆不会泄漏进分数：`--split` 默认是 `dev`，holdout 记录不进任何分母。有两条调参常量先于分堆制度诞生，
它们的注释如实声明了当初定参用的取证板；只要还有取证自 holdout 的常量存在，仓库测试就要求这里保留这句
如实披露，不许把早期常量包装成从未接触过验收堆。计分实现见
[tests/test_017_eval_metrics.py](tests/test_017_eval_metrics.py)。
