# boardwise

English | [中文](#中文)

Review a schematic with your AI assistant, trace power from source to load,
and check proposed edits before applying them in EasyEDA Pro.

Current development version: **0.6.9-rc.1**. Published packages are in
[Releases](https://github.com/XiangyuYue/boardwise/releases).

Boardwise gives coding agents such as Claude Code, Codex and Kimi Code access
to components, pins and nets directly from design files. You can
[try an offline review](#try-an-offline-power-review) with a sample from this
repository, or connect to an open EasyEDA Pro project. KiCad support covers
offline review of flat, single-sheet schematics and PCB files.

## What it does

**Review.** With the EasyEDA Pro connector running and your project open, run

```bash
boardwise checkup
```

The report brings together 24 design rules, available editor checks and
missing datasheets. Follow a finding back to the relevant components, pins
and nets. Use `review-mark` to mark findings on the active page. If a rail's
target voltage is missing, `intent audit` lists the gap and `intent set-rail`
records the design requirement for future reviews.

**Power and function.** Trace which loads depend on a fuse, which could lose
power during a source change and where a signal connects. With the operating
conditions supplied, the report can estimate current demand, voltage drop and
converter losses. Estimating resistance from PCB tracks also requires copper
thickness and an unambiguous series path through both supply and return.

**Edit.** Find a problem, get a change preview; nothing moves until you
approve; afterwards it reads back and re-reviews to confirm the problem
is actually gone. Edit kinds today: change a component value, add a
missing part, repair a single pin connection, insert an RC/divider
subcircuit, move a functional block.

**Export.** One `export-fab` writes the whole fab bundle — Gerber,
pick-and-place and BOM together. (There is no netlist export command;
the netlist is read internally for review, not written out as a file.)

**Draw.** You or your agent check the parts, values and pin connections,
then decide how to group the circuit by function, which path the reader
should follow and where the supporting parts belong. The compiler uses
those instructions to place parts, route wires and check an offline draft.
It can reject a draft for wiring errors, lack of space or conflicts with
locked positions. Check the result pin by pin and read the rendered sheet.

With your permission, Boardwise can also place parts in the open editor,
read back pins before wiring, save and render the result. Multiple modules
can share a page. Existing objects act as keep-outs, locked positions stay
fixed and power rails use flags. Use `draw discard` to undo the page placement.

### Try an offline power review

From the repository root, install the current source with `python -m pip install -e .`
in a virtual environment. This example uses the bundled parts library and needs
no editor or connector. Run either command independently.

```bash
boardwise review reviewsets/injected/ldo-no-headroom.epro2
boardwise checkup --file reviewsets/injected/ldo-no-headroom.epro2 --out outputs/review/ldo-demo
```

**Expect exit code `1` from both commands.** The sample ties regulator U5's input
and output to the same 3.3 V rail. The `path-ldo-dropout` rule reports **0 mV**
of headroom where the regulator needs **400 mV**.

`review` prints the finding. `checkup` also writes `report.md` and `report.json`
under `outputs/review/ldo-demo`. In `power_paths.boards[]`, follow `paths` from
`U5.5` to `U1.16`, then read `questions`. The wiring identifies the load, but
the engineer still needs to confirm its operating mode (`Boardwise.SupplyMode`).

For your own project, replace the sample path and choose a fresh output directory.
See the [power review guide (Chinese)](tasks/l4_usage.md) for operating conditions,
missing evidence and the limits of the estimates. Verify startup, protection
and temperature on hardware before sign-off.

### Example: a full A2 schematic in EasyEDA Pro

[![DER-114-based smart-lock flyback power and control schematic, rendered natively by EasyEDA Pro](docs/assets/der114-flyback-a2.png)](docs/assets/der114-flyback-a2.png)

This DER-114-based smart-lock power/control page was assembled with boardwise in
EasyEDA Pro and exported through the host's native renderer — it is not a composite
mock-up. Open the image for the full-size A2 page.

The example's verification record: **95 components, 68 nets and 21 explicitly
declared NC pins**; the live page pin check passed **95/95 components, 68/68 nets,
21/21 NC pins, with 0 shorts**; **38/38 electrical assertions** passed; and an
**independent visual review** passed. That P5 result does not carry over to later
pages: a P7 candidate with the same component/net/NC counts failed independent
native visual review and is retained only as rejected evidence.

This is an agent-assisted reference example, not a promise of one-click generation
for an arbitrary schematic. It is **not DRC-clean or production-signed-off**: grid,
attribute and net-name DRC items remain open, while transformer artwork, BOM,
safety, EMC and thermal reviews remain engineering work.

### Example: a 256-LED matrix badge schematic (3 A2 sheets)

[![Prompt badge schematic sheet P1: USB-C power, 3.3V LDO, CH32V203C8T6 MCU, IMU and SWD, rendered natively by EasyEDA Pro](docs/assets/badge-schematic-p1.png)](docs/assets/badge-schematic-p1.png)

[![Prompt badge schematic sheet P2: left 128-LED matrix LED1-LED128 and HT16K33A U4 with I2C1 pull-ups, native EasyEDA Pro render](docs/assets/badge-schematic-p2.png)](docs/assets/badge-schematic-p2.png)

[![Prompt badge schematic sheet P3: right 128-LED matrix LED129-LED256 and HT16K33A U5 with I2C2 pull-ups, native EasyEDA Pro render](docs/assets/badge-schematic-p3.png)](docs/assets/badge-schematic-p3.png)

These three A2 sheets are native EasyEDA Pro renders of a standalone `.eprj3`
project built from scratch (no mouse-drawn edits and no composite mock-up): an
offline generator wrote the `.esch2` pages and checked them with the official
`lceda-pro format validate` CLI before opening them in the host. Open each image
for the full-size sheet.

The circuit is a 32×8 red 0402 LED matrix (256 LEDs) driven by two 28-pin HT16K33A
drivers — one 16×8 half per driver, with separate I²C buses (`I2C1` and `I2C2`)
and 4.7 kΩ pull-ups to 5 V. A CH32V203C8T6 MCU with a 12 MHz crystal talks to the
host over USB-C (5.1 kΩ CC pull-downs, 33 Ω series resistors); power comes from
USB-C through a 0.75 A PPTC fuse into a ME6211 3.3 V LDO, while the drivers run on
5 V. A LSM6DS3TR-C six-axis IMU runs on SPI at 3.3 V, and the board also has RESET,
BOOT and MODE buttons plus a 1×4 SWD header.

Measured verification on the delivered host project: `format validate` reports
**0 errors and 0 warnings** on all three pages; the host's exported Protel2 netlist
matches all **73 expected multi-pin net member sets exactly** (**73/73**), keeps
all **31 NC pins** off every multi-pin net, and puts **0 pins on more than one
net**; the **294 business components** (30 + 132 + 132) match the page designators
exactly. Native visual review covered full sheets and detail crops, and host ERC
reports **0 errors** (`NETOBJECTONGRID` is **0**; 9 `ATTRMATCHCODE` attribute-match
warning groups remain as hints).

Scope and boundaries: this is a **schematic-only** delivery — PCB layout was not
part of it, and it is not production sign-off. Every component carries an LCSC
C-number, but JLCPCB SMT stock for 28-pin HT16K33A (`C5444738` SSOP / `C5444737`
SOP) was **0** when checked at selection time; smaller HT16K33A packages have
too few ROW lines for a 16×8 half matrix, so stock must be confirmed or sourcing
arranged before assembly.

Newer pieces worth knowing:

- **Offline geometry render** — `checkup --file` draws each board to
  `canvas-<board>.svg` (two views, findings highlighted); it is drawn from the
  archived geometry, not a screenshot.
- **`parts accept-unknown`** — an engineer puts on record that a part's unknowns
  are acceptable, so the datasheet gate stops owing it; it is **not** a pass, and
  the conclusion still counts the accepted parts.
- **[Product scope](tasks/product_scope.md)** — EasyEDA schematic and netlist review
  excludes a placement only when both BOM and PCB inclusion are explicitly
  disabled. `product_exclusions` records the affected placements and reasons.
  A DNP flag alone does not trigger this exclusion.
- **KiCad bare net ids** — a `(net 3)` with no name is read (as `net#3`) instead
  of the whole board being refused for carrying no net names.
- **V4 and cross-board evidence** — archived V4 projects can review multiple PCBs
  board by board, with duplicate-board and divergent-library refusal. An explicit
  `review <file> --interconnect <declaration.json>` (also on `checkup --file`)
  discloses engineer-declared cross-board ties without merging netlists or moving
  findings and verdicts.
- **Copper paths and real net classes** — `pcb net-path FILE --from REF.PAD --to
  REF.PAD [--board ...]` proves a pad/track/via chain from an `.epro2` or `.eprj3`
  archive, with `CONNECTED` / `NOT_PROVEN` / `INDETERMINATE` rather than treating a
  net name or a missing answer as connectivity. `pcb.net_class.list` reads the
  host's persisted classes and net rules; an unreadable class list is `null`, never
  an invented empty list. PCB ARC records are preserved and scoped by net, but arc
  geometry and non-empty net classes are still outside the verified boundary.
- **Live copper connectivity** — `pcb connection --from REF.PAD --to REF.PAD`
  proves direct shared copper in the focused PCB. `pcb path` adds an ordered
  multi-hop Line/Via path with per-hop host evidence and an optional `--json PATH`
  transport. Arc and direct Pad↔Via contact stay unproven; `NOT_PROVEN` never means
  open circuit. DSH exposes the direct connection tool, not the multi-hop path.
- **Part identity and datasheet work** — multi-unit symbols no longer become
  duplicate physical parts, and sharing a designator across different boards is not
  an ERROR. `parts hunt --live` and the DSH parts-hunt tool collect candidates by
  real part identity; mechanical parts, connector pinouts and unresolved identity
  are separate obligations instead of one generic missing-datasheet bucket.
- **Guarded drawing recovery** — a saved page candidate can be preflighted with
  `draw plan --layout` without recompiling. Zero-candidate recovery is explicitly
  `agent-adjusted`; empty-page reuse, page-deletion confirmation, pin-NC writes and
  lock-based move proposals keep their identity and readback guards. These are
  bounded drawing aids, not a promise that any schematic can be drawn automatically.
- **Geometry and shelf fixes** — round, oval and non-round elliptical pads are no
  longer all measured as bounding rectangles. The checkout's default parts shelf
  resolves independently of the caller's working directory, and a missing shelf is
  not silently described as an empty one.
- **PCB geometry rules and a read-only gate** — three board-level rules measure
  pads as their real copper/ink shape instead of a bounding box:
  `pcb-pad-overlap` (pads of two different parts with a positive intersection on a
  shared copper layer, same net or not), `pcb-silk-on-foreign-pad` (silk ink over
  another part's pad) and `pcb-silk-under-body` (silk under a part body).
  `boardwise pcb gate --out <new-dir>` is the read-only last step after a board
  change: `doc.list` must prove the active document is the PCB you named (no
  fallback to the first board), then one strict host DRC plus a fresh `checkup`
  inside `<new-dir>/checkup`. Exit **0** GREEN / **2** RED / **3** INCOMPLETE or
  unusable input; an `incomplete` checkup never turns GREEN, the out directory must
  not already exist, and there is no `--skip-checkup`, no autofix and no save.
  Authorized V4 test boards have covered the live RED and INCOMPLETE paths; V3 and
  a naturally GREEN production board remain outside the verified boundary.
- **Staged, interruptible review** — after **one** `checkup` the first checkpoint
  (`initial`/`partial`: environment and versions, `report.conclusion`, ERROR / host
  DRC, open items, artifact paths) is delivered **before** any deeper digging; deeper
  work then runs in small batches (at most 3 findings each). An existing report can be
  read again instead of re-run, and an aborted run is summarised as `partial` from what
  is already on disk. The first-checkpoint order remains a process constraint. The
  optional `checkup --file --strict` gate refuses recomputation over an unchanged
  baseline, and `review finalize --strict-partial` validates the four evidence
  categories. These opt-in gates do not claim a harness-wide pre-execute guard;
  that piece is not implemented.
- **Honest multi-PCB footprint scope** — when one BOARD links to several PCB
  documents without a partition mapping, footprint reconciliation does not run
  and reports `footprintScope.checked: false` instead of false missing-footprint
  ERRORs; CLI `--resume` keeps those PCB units apart with disambiguated keys, and
  `completion.verdict` stays `incomplete` (never quotable as passed) until the
  footprint scope is actually checked.
- **Assembly-aware duplicate designators** — `DuplicateDesignators` reads each
  placement's `Add into BOM` and `Convert to PCB` facts: all copies explicitly
  unmounted report `INFO`, a mixed set reports `WARN`, and fitted, undeclared or
  conflicting copies keep the legacy `ERROR` (missing flags keep legacy behaviour).
- **Board endpoint disclosure** — `pcb_review` adds an additive `boardEndpoints`
  summary per PCB entry separating non-component mounting/unnamed/unassigned pads
  from ordinary component pads and flagging nets whose endpoints need external
  circuit evidence; it never emits a Finding or changes `verdict`.
- **Faster and resumable review runs** — `review finalize --dry-run` checks a
  delivery without writing files or issuing receipts; `parts hunt --cache-only`
  uses only locally cached documents with zero network calls. Bridge source and
  readback calls accept optional `offset`/`limit` paging and `withHash` snapshot
  hashes, and `checkup` adds `reviewScope` plus a front-page manufacturability
  summary to `board-report.md`.

## Architecture and roadmap

Three layers, all on your own machine — nothing goes through a cloud:

```
AI assistant
  │  calls short commands (CLI / skill / dsh plugin)
  ▼
offline engine      parse · review rules · drawing compiler · change plans
  │  loopback only
  ▼
daemon + editor extension      reads design data; writes go preview → approve → readback
  ▼
EasyEDA Pro editor (available) · KiCad editor integration (planned)
```

Standing rules: the checks and the delivery validation live in tools;
orchestration constraints that have no runtime gate yet are disclosed in the SOP as
exactly that; every conclusion carries evidence; writes are preview → authorize → readback;
on a timeout or disconnect it reads back first and never blindly
retries.

| Stage | Status |
|---|---|
| Schematic review (rule families + datasheet gate + eval harness) | Usable, in maintenance |
| Power and functional review | Available in the source tree. [Independent L4 acceptance](tasks/l4_m9.md) remains open. High-risk defect recall still lacks enough independently verified cases |
| Review-to-local-edit (preview / authorize / readback / re-review) | Usable |
| Drawing compiler (divider / RC / LDO / IC periphery / power entry) | Flyback, CH343 and CH340 example pages have passed their stated connectivity, lint and visual checks; CH343 also passed close/reopen persistence. Arbitrary circuits and CH340 persistence are not claimed |
| PCB review (DRC closure → module-by-module layout → device checks) | Stages A–E done, including device checks and integrated reports; V4 archives support per-PCB review. Real multi-board + library projects and live PCB bitmaps remain uncovered |
| Full schematic capture → PCB generation → SPICE simulation | In that order |
| KiCad | Offline `.kicad_sch` (flat, single sheet) and `.kicad_pcb` review available. Live editor integration planned |

One sentence on how the review rules are scored: the annotated eval
sets are signed and split into a tuning pile and an acceptance pile,
and the harness is built so the acceptance pile cannot leak into the
scores — `--split` defaults to `dev` and holdout records enter no
denominator. Two tuning constants predate the split discipline; their
comments declare their evidence boards, and
`tests/test_doc_claims.py` keeps this paragraph honest.
See the [evaluation tests](tests/test_017_eval_metrics.py) for the scoring rules.

## Install & supported environments

Three artifacts in [Releases](https://github.com/XiangyuYue/boardwise/releases):

| File | For |
|---|---|
| `boardwise.exe` | Anyone who doesn't want Python: single-file CLI, part library embedded |
| `boardwise-connector-x.x.x.eext` | Import this extension for live EasyEDA Pro access. Offline review works without it |
| `boardwise-dsh-x.x.x.tgz` | DeepSeek users: the dsh plugin, optional |

Environment: Windows. Python ≥ 3.10 (source installs only; 3.9 and
below are not supported). EasyEDA Pro **3.2.149 / 3.2.186 / 4.1.60 / 4.1.93**
are all verified on real machines; older versions are not guaranteed.
macOS/Linux are untested — the offline review probably runs, the bridge
is unverified.

The [installation guide](docs/install.md) walks through each step in Chinese.
For live review from source, run `python -m pip install -e .` in the repository
root, import the `.eext` in EasyEDA Pro, then run `boardwise doctor` before
`boardwise checkup`.

Getting the review checklist into your AI: `boardwise install-skill`
installs it for Kimi Code and Claude Code (one side only: `--harness kimi`
or `--harness claude`; a different file already there is backed up to
`SKILL.md.bak-<YYYYMMDD-HHMMSS>`, never quietly replaced, and a second
install on the same day gets its own file rather than displacing the first).
Using another agent —
Codex, Hermes, anything? `boardwise install-skill --agent` prints a short
prompt to paste into your AI, and it puts the file where it looks for
skills, which it knows better than we do. If your AI is working inside a
clone of this repo, [`AGENTS.md`](AGENTS.md) already points it at the
checklist — nothing to install.

## Common errors & notes

- **Nothing connects** — nine times out of ten it's one of three: the
  daemon isn't running, the extension's
  *external interaction* permission wasn't granted, or the extension
  never activated. The extension's **About…** menu tells you which.
  The daemon is the one that looks after itself: any command that needs
  the bridge starts one that isn't there and waits for it (the log it
  writes is `${BOARDWISE_HOME:-~/.boardwise}/log/daemon-<date>.log`, and
  the failure it prints names it). If it still is not up, run
  `boardwise bridge start` in the foreground and read what it says;
  `BOARDWISE_NO_AUTO_DAEMON=1` turns the automatic start off for the
  setups that manage it themselves.
- **First pairing — the editor shows a code, you authorise it.** Since 549 a
  connector no longer pairs itself by arriving first. Open the extension's
  **boardwise** panel / **About…**, read the 8-symbol pair code it displays
  (`7K3M-9QXZ`), and run `boardwise bridge pair 7K3M-9QXZ` on the daemon host.
  That authorises **one** connector for **five minutes** (daemon memory only:
  a restart drops it) and the window then pairs and prints the announcement.
  The code is public and safe to read out; the token is never shown. After
  that, ordinary reconnects need nothing — an existing pairing reconnects on
  any `Origin`. `bridge revoke` and the connector's **Re-pair on next connect**
  both make a new authorisation necessary; a re-pair also mints a **new** code,
  so an ordinary *Reconnect* is what you want unless you are deliberately resetting.
- **Several project windows open** — name one: `--project <name>`. It
  refuses to guess.
- **Daemon / connector versions** — only the `major.minor` series must match;
  patch numbers are independent. A 0.6.1 daemon can use a 0.6.0 connector for
  established actions, but a newer action may require the connector that provides
  it and otherwise answers `UNKNOWN_ACTION`. A series bump such as 0.6.x → 0.7.0
  requires both sides to upgrade together.
- **Encrypted `.epro2` export** — unreadable; re-export with encryption
  off.
- **A `.eprj2` file holds no drawing** — it's just the project shell.
  Read live through the bridge, or export an `.epro2` backup.
- **Review exit codes** — `1` means an ERROR was found. `3` means the review
  was incomplete, which can also happen offline when datasheets are missing.
  `0` can still leave open items. Check `completion.verdict` and the evidence
  in `report.json` before signing off.
- **It always previews before touching your drawing.** Don't skip the
  confirmation out of habit — the readback after your yes is the point,
  not the ceremony.
- Canvas screenshots return a cached frame on 3.2.186 — use the OS
  snipping tool when you need a real one.

## Acknowledgments

We're glad these projects exist:

- [easyeda-agent](https://github.com/zhoushoujianwork/easyeda-agent)
  (zhoushoujianwork) — our thanks for the ideas and the inspiration in
  the details. It is their continued progress that let us sidestep the
  pitfalls and reach our own goals faster and more efficiently.
- [@jlceda/pro-api-types](https://www.npmjs.com/package/@jlceda/pro-api-types) —
  the official API type definitions the connector stands on.
- The EasyEDA team — opening real extension APIs to the community is
  what makes any of this possible. Thank you.

## License

MIT

---

## 中文

让 AI 助手读原理图、从电源入口追到负载，在立创 EDA 专业版里预览并按你的授权改图。

当前开发版本：**0.6.9-rc.1**。已发布安装包见
[Releases](https://github.com/XiangyuYue/boardwise/releases)。

boardwise 让 Claude Code、Codex、Kimi Code 等助手直接读取设计文件中的器件、引脚和网络。可以用仓库自带的样例
[试跑离线供电审查](#试跑离线供电审查)，也可以连接已打开的立创 EDA 专业版工程。
KiCad 目前支持离线审查单页非分层原理图和 PCB 文件。

### 它能做什么

**审板子。** 连接立创 EDA 专业版扩展、打开工程后，运行下面的命令。

```bash
boardwise checkup
```

报告汇总 24 条设计规则、编辑器实际完成的检查和缺少数据手册的器件。
可以从问题追到相关器件、引脚和网络，用 `review-mark` 在当前页标记。
电源网缺少目标电压时，先用 `intent audit` 找出缺项，再用 `intent set-rail`
记录设计要求，供后续审查使用。

**查供电与功能。** 一只保险丝断开会影响哪些负载？两个电源切换时，哪些引脚
可能断供？接口信号接到了哪里？报告会列出能从接线确认的路径。补充工作电流、
电压等工况后，还能估算电流需求、压降和转换损耗。要从 PCB 走线估算铜阻，
还需知道铜厚，并确认供电与回流构成无分支的串联回路。

**改图。** 发现问题后，它给修改预览，你点头它才动，动完自己回读、再跑
一遍审查确认问题真的消失。已经支持的改法：改器件值、补一颗缺失的器件、
修单个引脚连接、插入 RC/分压子电路、局部移动一个功能块。

**导出。** 一条 `export-fab` 同时出 Gerber、坐标文件和 BOM 三样。
（网表没有单独的导出命令；它在内部读取供审查，不落文件。）

**画图。** 你或 Agent 先核对器件、参数和引脚连接，再按功能分组，确定读图时要顺着哪条主链走、
每个附件跟着哪个器件。编译器按这些意图放件、布线、检查，生成离线首稿。接线错误、空间不足或与锁定位置冲突时，
编译器可以拒绝出图。出图后仍要逐脚核对，并看渲染图能否读懂电路。

经你授权，Boardwise 也可以在已打开的编辑器里放件，拉线前先回读引脚，保存后再渲染。
多个模块可以共用一页，已有图元作为禁布区，锁定位置保持不动，电源轨用旗标表示。
一条 `draw discard` 能把落好的整页撤下来。

### 试跑离线供电审查

在仓库根目录激活虚拟环境，用 `python -m pip install -e .` 安装当前源码。
样例使用仓库自带的器件库，无需打开编辑器或连接扩展。下面两条命令可以单独运行。

```bash
boardwise review reviewsets/injected/ldo-no-headroom.epro2
boardwise checkup --file reviewsets/injected/ldo-no-headroom.epro2 --out outputs/review/ldo-demo
```

**两条命令都应返回 `1`。** 样例故意把稳压器 U5 的输入和输出接在同一条 3.3 V
电源轨上。`path-ldo-dropout` 报出输入输出压差只有 **0 mV**，而这颗稳压器需要 **400 mV**。

`review` 在终端列出问题。`checkup` 还会在 `outputs/review/ldo-demo` 下生成
`report.md` 和 `report.json`。在 JSON 的 `power_paths.boards[]` 中，先看 `paths`
里从 `U5.5` 到 `U1.16` 的通路，再看 `questions`。接线能确认 U1 的供电脚，
但要判断它在该工况下需要多大电流，仍需工程师确认工作模式 `Boardwise.SupplyMode`。

审自己的板时，替换样例路径并指定新的输出目录。工况怎么填、缺证项怎么核对、
估算有哪些限制，见[供电与功能联合审查指南](tasks/l4_usage.md)。上电时序、保护动作
和温升仍需实板验证。

### 示范：立创 EDA 专业版里的完整 A2 原理图

[![DER-114 反激供电智能门锁原理图，立创 EDA 专业版原生渲染](docs/assets/der114-flyback-a2.png)](docs/assets/der114-flyback-a2.png)

这张 DER-114 反激供电智能门锁示例页由 boardwise 辅助装配到立创 EDA 专业版，
再用宿主原生渲染导出，不是后期拼接的效果图。点开图片可看完整 A2 原图。

本页验收读数：**95 件、68 网、21 个显式声明的 NC 引脚**；真机逐脚检查
**95/95 件、68/68 网、21/21 NC、0 短路**；**38/38 电气断言**通过；
**独立视觉复核**通过。P5 的结果不外推到后续页面：同样件数/网数/NC 数的
P7 候选在独立原生视觉复核中被判废，仅保留为拒收证据。

它是 agent-assisted 的参考示范，不承诺任意原理图一键全自动生成，也不声称
**DRC 全绿或生产签核**：网格、属性与网名类 DRC 项仍未关闭，变压器符号、BOM、
安规、EMC 与热设计仍需工程师签核。

### 示范：256 灯点阵徽章三页原理图（A2，共 3 页）

[![提示符徽章原理图 P1：USB-C 供电、3.3V LDO、CH32V203C8T6 主控、IMU 与 SWD，立创 EDA 专业版原生渲染](docs/assets/badge-schematic-p1.png)](docs/assets/badge-schematic-p1.png)

[![提示符徽章原理图 P2：左半 128 灯矩阵 LED1–LED128 与 HT16K33A U4、I2C1 上拉，立创 EDA 原生渲染](docs/assets/badge-schematic-p2.png)](docs/assets/badge-schematic-p2.png)

[![提示符徽章原理图 P3：右半 128 灯矩阵 LED129–LED256 与 HT16K33A U5、I2C2 上拉，立创 EDA 原生渲染](docs/assets/badge-schematic-p3.png)](docs/assets/badge-schematic-p3.png)

这三页 A2 图来自一个独立从零创建的 `.eprj3` 工程：离线脚本生成 `.esch2` 页并先过官方
`lceda-pro format validate` 格式闸，再交给立创 EDA 专业版宿主原生渲染导出——不是鼠标手画，
也不是后期拼接的效果图。点开每张图片可看完整尺寸原图。

电路是一块 32×8 共 256 颗 0402 红灯的点阵徽章：两颗 28 脚 HT16K33A 各管一半（每颗 16×8），
各走独立的一路 I²C（`I2C1` 与 `I2C2`）并配 4.7 kΩ 上拉到 5 V。主控是 CH32V203C8T6 加 12 MHz
晶振，USB-C 既供电又走 USB 通信（CC 5.1 kΩ 下拉、数据线 33 Ω 串阻），5 V 经 0.75 A 自恢复
保险丝进 ME6211 LDO 输出 3.3 V，而两颗驱动 IC 用 5 V 供电。LSM6DS3TR-C 六轴 IMU 走 3.3 V
SPI，板上还有 RESET、BOOT、MODE 三个按键和一个 1×4 SWD 排针。

在已交付的宿主工程里实测：`format validate` 三页全部 **0 错误、0 警告**；从宿主导出的
Protel2 网表逐脚比对，**73 个期望多脚网络成员集合 73/73 精确相等**，**31 个 NC 脚**全部没有
混入任何多脚网，落在多个网里的脚数为 **0**；**294 颗业务器件**（30 + 132 + 132）位号与页面
逐一相符。视觉复核看过三页整图与局部放大图；宿主 ERC 为 **0 error**（`NETOBJECTONGRID` 为
**0**，另有 9 组 `ATTRMATCHCODE` 属性匹配提示性警告未关）。

边界说明：这是**仅原理图**示范——本次交付不包含 PCB 布局布线，也不构成生产签核。所有器件
都有立创 C 号，但选型时实测 28 脚 HT16K33A（`C5444738` SSOP / `C5444737` SOP）在嘉立创 SMT
的库存为 **0**；小封装（24 脚 / 20 脚）ROW 路数不够带 16×8 半屏，所以装配前需要确认补货
或安排采购。

几件新东西值得知道：

- **离线几何渲染**——`checkup --file` 给每块板出 `canvas-<board>.svg`（顶/底两个
  视窗、finding 高亮）；它是按归档几何**画**出来的，不是截图。
- **`parts accept-unknown`**——工程师当面记下「这颗器件的未知我接受」，数据手册闸
  不再欠它；它**不是审过**，结论里照样数着这些被接受的器件。
- **[产品审查范围](tasks/product_scope.md)**　审查立创 EDA 原理图和网表时，只有明确
  同时排除在 BOM 和 PCB 之外的实例才会跳过。`product_exclusions` 记录排除的实例和依据。
  单独标记 DNP 不会触发这项排除。
- **KiCad 裸网序号**——没有名字的 `(net 3)` 照读（记成 `net#3`），不再因为一块板
  网名全丢就整盘读不出来。
- **V4 与跨板证据**——V4 归档工程可逐块 PCB 审查，重复 PCB 和分歧库副本会明确拒绝。
  `review <file> --interconnect <声明.json>`（`checkup --file` 同样支持）只披露工程师确认的
  板间连接，不合并网表、不改变 finding 或 verdict。
- **铜路径与真实网络类**——`pcb net-path FILE --from REF.PAD --to REF.PAD [--board …]`
  从 `.epro2` / `.eprj3` 归档找出 pad/track/via 铜链，以 `CONNECTED` / `NOT_PROVEN` /
  `INDETERMINATE` 区分「找到 / 未证明 / 证据不足」，不把网名或读不到当成连通。
  `pcb.net_class.list` 读宿主持久化网络类和网规则；读不到是 `null`，不伪造成空列表。
  PCB ARC 已按网保留，但弧几何和非空网络类仍属未验证边界。
- **在线铜连通证据**——`pcb connection --from REF.PAD --to REF.PAD` 证明焦点 PCB 上两端
  直接共享铜；`pcb path` 进一步给出有序多跳 Line/Via 路径、逐跳宿主证据和可选
  `--json PATH` 传输。Arc 与 Pad↔Via 直接接触仍不当作已证连接，`NOT_PROVEN` 不等于开路。
  DSH 目前提供 direct connection 工具，不提供多跳 path 工具。
- **器件身份与手册链**——多单元符号不再被拆成重复物理器件，跨板共用位号不再报 ERROR。
  `parts hunt --live` 与 DSH 手册工具按真实身份收集候选；机械件、连接器脚位和身份未决
  分别披露，不再混成一个笼统的「缺手册」桶。
- **受守卫的绘制恢复**——`draw plan --layout` 可复用保存的页候选而不重新编译；
  零候选恢复明确标为 `agent-adjusted`。空页复用、删页确认、引脚 NC 写入和关系锁移动
  提案都保留身份与回读闸。这些是有限绘制辅助，不承诺任意原理图都能自动画好。
- **几何与货架修复**——圆盘、`OVAL` 和非圆 `ELLIPSE` 焊盘不再统一按外接矩形量间距；
  默认货架不再受启动目录影响，文件缺失也不会被静默说成「真实空架」。
- **分阶段、可中断的审查**——**一次** `checkup` 之后，先把首轮检查点
  （`initial`/`partial`：环境与版本、`report.conclusion`、ERROR / 宿主 DRC、待确认项、
  产物位置）交付出去，再分批深挖；每批最多 3 条 finding。已有报告可以复读而不必重跑，
  中止的 run 基于已在盘上的产物整理成 `partial`。首轮顺序仍是流程约束；显式
  `checkup --file --strict` 可拒绝同基准重算，`review finalize --strict-partial` 可校验
  四类证据披露。它们都是 opt-in，不代表 harness 级 pre-execute 闸已经实现。
- **多 PCB 封装作用域如实门控**——同一个 BOARD 关联多份 PCB 且没有器件分区映射时，不再把
  没对账说成「缺封装 ERROR」，而是给出 `footprintScope.checked: false`；CLI `--resume` 用
  消歧键区分这几份 PCB 单元，且 `completion.verdict` 保持 `incomplete`（不可引用为通过），
  直到封装对账真正做过。
- **按装配标志分流重号**——`DuplicateDesignators` 读取各放置的 `Add into BOM` 与
  `Convert to PCB` 事实：全部副本明确不贴报 `INFO`，部分不贴报 `WARN`，多贴、未声明或标志
  矛盾保持 `ERROR`（没有标志字段时维持原 `ERROR` 行为）。
- **板外端点披露**——`pcb_review` 的每块板新增纯增量 `boardEndpoints` 汇总，把安装孔/未命名
  放置等非普通器件脚焊盘与正常器件焊盘分开统计，并标出需要板外电路证据的网络；它绝不产生
  Finding，也不改变 `verdict`。
- **更快、可断点续跑的审查与预览**——`review finalize --dry-run` 只校验交付，不写盘也不签
  收据；`parts hunt --cache-only` 只读本地缓存手册，零外呼。bridge 的源文本与回读接口支持
  可选 `offset`/`limit` 分页与 `withHash` 快照哈希；`checkup` 还会输出 `reviewScope` 作用域
  披露，并在 `board-report.md` 首屏给出可制造性速览。

### 架构和规划

三层，全跑在你自己电脑上，不经过任何云端：

```
AI 助手
  │  调很短的命令（CLI / skill / dsh 插件）
  ▼
离线引擎      解析工程文件 · 审查规则 · 画法编译 · 修改计划
  │  本机回环
  ▼
daemon + 编辑器扩展      读工程数据，写之前先预览、你授权、它回读
  ▼
立创 EDA 专业版编辑器（已支持） · KiCad 编辑器联动（规划中）
```

规矩就几条：**检查与交付校验**住在工具里；**尚未形成硬闸的编排约束**在 SOP 里明确
披露，不当成工具已自动执行；每个结论带证据；
写操作一律预览 → 授权 → 回读；超时断连先读回，绝不盲目重试。

路线图：

| 阶段 | 状态 |
|---|---|
| 原理图审查（规则族 + 数据手册闸 + 评测体系） | 可用，维护中 |
| 供电与功能联合审查 | 当前源码可用。[L4 独立验收](tasks/l4_m9.md)尚未通过，评估高风险缺陷召回率还缺少经独立核实的案例 |
| 审查到局部修改（预览/授权/回读/复查） | 可用 |
| 画法编译器（分压/RC/LDO/IC 外围/电源入口） | 反激、CH343 与 CH340 示例页已通过各自声明的连通、lint 和视觉验收；CH343 另通过关闭重开持久化。任意电路与 CH340 持久化不作承诺 |
| PCB 审查（DRC 闭环 → 按模块布局 → 器件检查） | A–E 阶段完成，含器件检查与整合报告；V4 归档可逐块 PCB 审查。真实多板＋库工程和实时 PCB 位图仍未覆盖 |
| 完整原理图绘制 → PCB 生成 → SPICE 仿真 | 按序推进 |
| KiCad | 支持离线审查单页非分层 `.kicad_sch` 和 `.kicad_pcb`，编辑器联动仍在规划中 |

审查规则的评测方式说一句人话：我们有一套签名标注过的评测集，分成
调参用和验收用两摞；harness 在结构上堵死验收摞混进分数——`--split` 默认
`dev`，验收摞不进任何分母。有两条调参常量先于分堆制度诞生，它们的注释
里写明了取证板，`tests/test_doc_claims.py` 盯着这段话不许它过期。
计分规则见[评测测试](tests/test_017_eval_metrics.py)。

### 安装包和环境支持

[Releases](https://github.com/XiangyuYue/boardwise/releases) 里三样：

| 文件 | 给谁 |
|---|---|
| `boardwise.exe` | 不想装 Python 的人：单文件 CLI，器件库已内嵌 |
| `boardwise-connector-x.x.x.eext` | 连接立创 EDA 专业版时导入，离线审查无需安装 |
| `boardwise-dsh-x.x.x.tgz` | DeepSeek 用户：dsh 插件，可选 |

环境：Windows；Python ≥ 3.10（仅开发/源码安装需要，3.10 以下不支持）；
立创 EDA 专业版 **3.2.149 / 3.2.186 / 4.1.60 / 4.1.93** 都真机验证过，更低版本
不保证。macOS/Linux 没测过——理论上离线审查能跑，桥没验证。

按[中文安装指南](docs/install.md)可以逐步核对安装结果。使用源码连接编辑器时，
先在仓库根目录运行 `python -m pip install -e .`，再到立创 EDA 专业版导入 `.eext`。
用 `boardwise doctor` 确认连接正常后，运行 `boardwise checkup`。

把审查清单装进你的 AI：`boardwise install-skill` 给 Kimi Code 和 Claude Code 装上
（只装一侧加 `--harness kimi` 或 `--harness claude`；目标位置已有别的版本会先备份成
`SKILL.md.bak-<年月日-时分秒>`，不会静默覆盖；同一天装两次是两个备份文件，第二个不覆盖第一个）。用的不是这两个 agent——Codex、Hermes
之类——跑 `boardwise install-skill --agent`：它打印一段引导指令，粘给你在用的 AI，
放哪儿由它自己定，它比我们清楚。AI 就在本仓库 clone 里干活的话，根目录
[`AGENTS.md`](AGENTS.md) 已经指到了清单，不用装。

### 常见错误和注意事项

- **连不上**，九成是三件事之一：daemon 没起、
  扩展的"外部交互"权限没给、扩展没激活。扩展菜单里的 **About…** 会直接
  告诉你卡在哪步。daemon 这一条现在会自己解决：任何需要桥的命令发现它不在，
  自己把它拉起来并等它就绪（它的输出写在
  `${BOARDWISE_HOME:-~/.boardwise}/log/daemon-<日期>.log`，拉起失败时报错会点名这个文件）。
  还是没起来就跑 `boardwise bridge start`（前台运行，原因直接打在窗口里）；
  自己管 daemon 的部署（计划任务/服务）用 `BOARDWISE_NO_AUTO_DAEMON=1` 关掉自动拉起。
- **首次配对：编辑器给编号，你在终端授权**（549 起）。Connector 不再"谁先连上就信谁"：
  打开扩展的 **boardwise** 面板 / **About…**，读出 8 位配对编号（形如 `7K3M-9QXZ`），在 daemon
  所在机器上敲 `boardwise bridge pair 7K3M-9QXZ`。这一条授权只放行**一个** Connector、只活
  **5 分钟**、只存在 daemon 内存里（重启即失效），随后那个窗口自己完成配对并打印公告。
  编号是公开值，可以照抄；token 永不显示。授权过之后普通重连什么都不用做——有效旧配对在任何
  Origin 都直接重连。`bridge revoke` 与编辑器里的 **Re-pair on next connect** 都会让下一次需要
  重新授权；re-pair 还会换**新编号**，所以除非你就是想重置，否则点普通 **Reconnect**。
- **开了好几个工程窗口**：命令要指名，`--project <名字>`，否则它拒绝猜。
- **daemon / connector 版本**：只要求 major.minor 系列相同，补丁号独立。
  0.6.1 daemon 可以配 0.6.0 connector 做既有动作；较新的动作需要支持它的 connector，
  否则明确返回 `UNKNOWN_ACTION`。进入新系列（如 0.6.x → 0.7.0）时两边必须一起升级。
- **`.epro2` 导出时勾了加密**：读不了，重新导一次别勾加密。
- **`.eprj2` 单文件里没有图纸**：那只是工程壳，图纸要么在线走桥读，
  要么导出 `.epro2` 备份。
- **退出码 3 不是"板子干净"**：是**说不清**——在线状态读不出来（daemon 没起、扩展没连上），
  或者 `completion.verdict` 是 `incomplete`（没读到模型 / 有器件缺手册未审 / 骨架没生成 /
  覆盖有缺口）。`review --live` 拿到了模型、但模型是空的（0 器件 0 网络）也算（075）——
  它与"根本没拿到模型"是两句话，两句都不许读成通过。审查没跑成的部分报告里会写
  `{checked: false}`，不带计数。**CI 里别把 3 当通过**（073 起 `review` / `checkup` 都这样；
  有 ERROR 仍是 1，`complete-with-open-items` 仍是 0）。
- **它要改你的图之前**一定会先给预览，别图快跳确认——确认完它自己
  还会回读验证，这一步省不掉也不该省。
- 画布截图在 3.2.186 上返回的是缓存帧，要真实截图请用系统截图工具。

### 致谢

站在这些项目的肩膀上，我们很庆幸它们存在：

- [easyeda-agent](https://github.com/zhoushoujianwork/easyeda-agent)（zhoushoujianwork）——
  感谢 EasyEDA-Agent 提供的一些思路和细节上的灵感。正是他们的不断前进，
  才让我们少踩了坑，能够以更高效、更快速的方式接近自己的目标。
- [@jlceda/pro-api-types](https://www.npmjs.com/package/@jlceda/pro-api-types)——
  官方 API 类型定义，connector 开发站在它上面。
- 立创 EDA 团队——愿意把扩展接口真正开放给社区，这个项目才有机会存在。谢谢。

### License

MIT
