# Drawing with boardwise (`boardwise draw`)

第一次用 Agent 画原理图，可从[绘制快速入门](draw-agent-quickstart.md)开始。里面有实测符号、原框离线编译、真机落图的命令，以及拒绝时如何定位器件和导线。

Two flows share this command family:

- **The drawing compiler (053–074, auxiliary draft and bounded compile chain).** You state circuit intent —a `CircuitSpec` (what the circuit is) plus a `PresentationSpec` (how a human should read it) — and `draw compile` turns it into ranked `LayoutPlan`s offline, behind an independent readability gate; `draw plan` / `draw apply` land one into the open editor, and `draw discard` takes it back off. Grammars today (seven, in `grammar.NAMES` order): voltage divider, RC low-pass, LDO, power entry, IC periphery, flyback, mixed island; several modules compose onto one page. See **The compiled page** below and `docs/architecture.md`; the drawing rules it enforces are `docs/schematic-conventions.md` R6–R10.
- **The golden replay (006/006b, this document's original flow).** Redraws a golden board — currently the CH340 USB-UART schematic — on a **blank page of the open EasyEDA Pro project**, and diffs what the editor actually understood against the golden netlist, pin by pin. Zero differences is the definition of "drawn correctly"; since 006b the drawing also has to be *readable*, which is why the layout is replayed rather than solved.

This page is the operator manual: what the flow does, what must be measured on the machine before it can be trusted, and the step-by-step verification checklist. Protocol details of the actions live in `docs/bridge.md` (the catalogue is also rendered by `boardwise bridge --help`).

## Source symbol preview

在排查库符号的形状、引脚和方向时，可直接从单单元符号 JSON 生成离线 SVG。

```python
from pathlib import Path
from boardwise.engines.svgpreview import render_symbol_svg
from boardwise.parsers.elibz import load_symbol_json

symbol = load_symbol_json(Path("symbol.json"))
svg = render_symbol_svg(symbol, rotation=90, mirror=True)
with Path("symbol-preview.svg").open("x", encoding="utf-8") as output:
    output.write(svg)
```

先在画布坐标系逆时针旋转，再左右镜像。省略两个参数可查看原始方向。图元、引脚和文字锚点一起变换，文字保持正读。引脚名、编号只显示源文件声明可见的行。每个圆弧经过源记录的三个点。多单元文件的整库图形不能代表某一个单元，入口会拒绘。

此图用于检查源记录，线宽、配色和字体取本地预览样式。它不提供宿主实测证据，不能用来替代 `NativeSymbolArt`、连通性检查或成图验收。复核方法见 712A（`evidence/712a/REPORT.md`）。

## Standalone page preview

核对独立保存的 `.esch2` 时，可把整页画到原图框坐标中。此入口沿用上面的符号绘制函数，保留原始放置、导线折点和可见文字位置。只有在至少三条线段共享显式端点时才画接点，单纯交叉不画点。

```python
from pathlib import Path
from boardwise.engines.svgpreview import render_schematic_svg

svg = render_schematic_svg(Path("page.esch2"))
with Path("page-preview.svg").open("x", encoding="utf-8") as output:
    output.write(svg)
```

需要显式的图框宽高和可解析的单单元符号。缺图、单元不明确或导线读取不完整会报错。页内注释支持矩形和文字，器件属性显示可见的位号、名称和全局网名。标题栏表格、分区标识及编辑器的精确字形和样式仍需对照原图。此入口只读，不会重新布线或校验电气连通。参考页的逐脚检查及同尺度对照见 712B（`evidence/712b/REPORT.md`）。

## Preflight: the compiler chain front door (700AI)

Route by scenario per `AGENTS.md` §0: local guarded drawing and fixes take the `agent-adjusted` main chain (`boardwise draw move-propose` → `edit plan --move` → `moveblock` after-proof → authorized `edit preview` / `edit apply` → save and close-reload from disk → Protel2/`sch.netlist` pin-by-pin check + `draw lint` + native PNG per-island review); new whole multi-sheet projects take the `.eprj3` route in the next section. Drawings landed via `draw compile` / `draw plan` / `draw apply` (auxiliary initial drafts and bounded single-page compiles) land through this chain, in this order — compile refusal or `recovery.route="agent-adjusted"` switches to `agent-adjusted` or reports blocked, never forcing the compiler; each step refuses rather than guessing:

```
profile → boardwise draw preflight → draw compile → draw plan → draw apply
        → readback → render → draw lint
```

`boardwise draw preflight` is the **read-only entry point**, and it must run before `draw compile` whenever the drawing is bound to a live page. It reads the daemon/window identity and versions, the current process's write authorisation for the focused project, the page identity (or scans the focused schematic when `--page` is absent: 0 provably empty pages = creation is allowed but the sheet is still unknown; 1 = reuse it and bind; more = a named ambiguity, never a guess), the page's **real** `Width`/`Height` through `sys.get_document_source` + `parsers.schematic.sheet_attrs_from_text`, the title-block keep-outs through `pageframe.title_block_from_sheet_attrs`, the **project-level** designator pool (`addcomponent.designator_pool` over the live export), and — with `--layout` —that the saved document is a `LayoutPlan`/`PageLayoutPlan`, that a page document's `pageBox` matches the live sheet, and that its parts still allocate (`--keep-names` collisions refuse by name).

**The page size is measured, never assumed.** A page that states no usable `Width`/`Height` is refused (`page-size-unreadable`, exit 4); there is no A4 fallback. An A3 drawing on an A4 page is exactly the accident this step exists to stop, and a page document whose declared `pageBox` disagrees with the live page is `page-size-mismatch`, naming both boxes.

Pass the same report to both `draw compile --preflight <PREFLIGHT.json>` and `draw plan --preflight <PREFLIGHT.json>` (700AJ). The reader accepts only `boardwise.draw-preflight/1` with `ok=true`, a page UUID and a valid pageBox; a refused report, missing sheet, disagreeing manual `--page-box`, or a report about another page is a refusal, never an A4 default. Compilation records the report path, page UUID and SHA-256. A live plan re-reads the target page before compiling or building and refuses `page-size-mismatch` / `page-size-evidence-page-mismatch` before writing a plan. Apply reads the sheet again: `landing_sheet_unreadable` is zero-write even when `--page-box` was given, and a manual box that contradicts the readable page is `landing_sheet_declaration_mismatch`. An explicit `--page-box` without preflight remains an **offline diagnostic** route, not proof of a live page's sheet.

Exit 0 only when every check passed; then `nextCommand` is the `draw compile` command with `--preflight <PREFLIGHT.json>` and the measured, agreeing `--page-box`. Exit 2 = the live environment or an input could not be read (daemon, connector, window, page source, project export, layout). Exit 4 = the checks ran and refused (identity, write authorisation, page identity/blank-page choice, sheet size, designators). A refused run never prints a `nextCommand`, and nothing is compiled, planned, applied or written. The write-authorisation check states the **CLI process's** policy only; the daemon reads `BOARDWISE_WRITE_PROJECTS` once at startup and no read action exposes its copy, so `draw apply` remains the final write guard.


**历史轻量化闸口径（岳 2026-12-27 旧裁，已被 2026-12-29 新裁取代并冻结，仅作旧链参数档案）**：旧轻量 `agent-adjusted` 曾是整图初稿默认链（现行路线见 `AGENTS.md` §0.2：对标 EasyEdaTool 按声明式离线生成发展，旧规划/编译/闸链冻结待砍重做，下文参数描述不再代表现行主链）（事实与实测脚号核对 → Agent 紧凑座位提案 → `draw plan --agent-proposal` 直译 `draw-module` → 授权后 `draw apply`），`draw compile` 自动编译链仅为**可选草稿器**，不再承担整图默认主链。单模块 `draw compile` 终闸只硬拒 5 类电气/物理/出框/锁位 kind（`netlist-partition-mismatch`、`nc-pin-connected`、`wire-through-body`、`out-of-page`、`user-lock-violated`）以及入口电路/库事实错误（`circuit.nets` 声明的每个非 NC 成员脚 `REF.PIN` 在符号 profile 引脚表中不存在时，入口以 `facts-missing` 硬拒、`draw compile` 返回 `rc=5` 并走零候选 `recovery`，绝不静默丢脚出候选；候选派生网表若缺少已放置件的非 NC 声明脚 tip，也并入 `netlist-partition-mismatch` 硬拒，不扩 `GATE_HARD_KINDS` 5 类集合）和构造期 `_overflow`/`_region_failure` 出框重叠；`text-on-wire`、`text-overlap`、`pin-text-press`、`native-label-off-carrier` 等文字/标签模型项不再一票否决、不设超帽连坐，全部降级进 `tolerated` 与 `evidence.notes` / `plan.notes` 软记录。编译器已删除 `NAME_ESCAPE_ROUNDS` 搬线逃逸与 `_text_label_repair_boxes`、标签重排递归重建阶梯，把文字模型框移出 `router.boxes` 硬墙（本体、keepout、引脚线物理障碍保留），0 候选救援收敛为最多 1 轮 widened 座位。因此不再要求内部模型 `ok=True` 才准 `draw plan`/`draw apply`；`draw lint` 作轻量参考，交付以真机网表/Protel2 逐脚核对电气无误 + 原生渲染 PNG 亲看器件紧凑、连线短直少折角、无大回环为准。上面的 `preflight` 只读前置与图幅证据合同对绑定活页落图仍然有效。轻量 `agent-adjusted`（`plan_agent_adjusted_layout`）内部同步按此口径减重：单次规划 pass（不再多轮整页重跑与外层二次重跑）、旗位优先沿旗自身 `u_out` 方向做单档 `glyph_only` 搜索（不拒文字框净距，保留旗 glyph 图形不挡其它引脚出线口与防碰异网脚/异网锚点/异网 glyph 内部），导线不查离 glyph 5 单位近距洁癖，铜线绕路采用单档 `ratio=1.6, slack=40.0` 且绕路量距含两端 stem 的完整脚尖到脚尖路径、闭环路径回滚不采纳（无 `1.25`/`1.6`/`2.0` 多档阶梯或 `last_resort` 追加档），异网导线仅允许无连接点的纯十字交叉（同网才生成 junction；标签与主铜线统一由 `segment_problems` 裁决并查脚尖压异网脚线，不再对标签桩单加 `no_intersect_existing` 禁一切相交死限，标签候选沿引脚 `u_out` 直出后沿同一轴外拉水平载字段、不走 Z 型横拐，失败汇总按去重问题类型给出前 4 类真实拒因；`netPolicies` 支持 `{"policy":"label","labelLength":N}` 按网可选指定首选直出标签桩长（默认仍 `"label"`，指定时仅优先尝试该直出桩长、其余候选不变）；支持 `local-label` 字典格式 `{"policy":"local-label","groups":[[...],[...]],"exitPins":[...]}` 声明局部同名标签分组（可选 `exitPins` 指定各组标签出口脚，元素为组内引脚 key 或 `null`；出口标签桩沿 `u_out` 纯直线、不得压同网其它脚尖或既有同网线，`tail` 段防 T 触保护在事务提交内回滚换走廊；不传 `exitPins` 按 `x,y` 自动挑出口脚）；`agent_direct_plan` 对标签载线由 `label_wire_indices` 标 `purpose` 并用 `attributeMoves` 落标签与旗水平 `Name`（`rotation=0, alignMode=3`），543I `native_carrier_problems` 在离线拒标签字盒越出载线，不回退 `module_plan`），`Router.route` 直接用 Manhattan A* 跳过慢速反向 Dijkstra 预场；电气防短接与连通底线仍由 `draw apply` 回读及重载 Protel2 逐脚核对裁决。 多模块整页 `draw compile`（`pagecompiler`）页合并闸 `_gate` 同尺：合并图 `readability.check` 只硬拒上述 5 类 `GATE_HARD_KINDS`；页域 `check_page` 只硬拒出图框（`module-frame-overflow`）、真实框体面积重叠（纯 `module_gap` 间距软项除外）、标题栏/keepout 冲突（`page-keepout-conflict`）与器件归属事实（`module-part-unassigned`），其余框线/mainPath/表达一致性项与全部非 5 硬 readability 项一律写入 `notes` 软记录、不判死草稿。旗座搜索 `_flag_pin_lead` 在原有粗档梯子与本体退让全落空后补一轮 `_flag_grid_fallback` 兜底（首腿从 1 个 `grid` 起步按格步进、jog 加密，必要时首腿半径延伸至 120 单位越过美观半径 `flag_lead_limit`；复用同一套 `_flag_room`/线尺/引脚墙/跨网短线尺，物理碰撞与电气事实不放宽，也不把旗放在自己引脚上）。

LW6 补充（`draw compile` 残余软底与反馈闸净删）：多岛 `_try_island_variants` 同步只硬拒上述 5 类 `GATE_HARD_KINDS`，删除样式软底 `soft_floor_violations`（S-09 折角均值、S-11 交叉率、S-21 文字间距）整页拒图、删除 `feedback` 非空时把非硬项重置回硬拒的覆盖与 flyback feedback 无界多 pass 重排；硬冲突重搜只保留**非递归最多 1 轮**的 `flyback_feedback_block` 座位重试（仅当初排 `refusing` 含 error-amp `wire-through-body` 或 `netlist-partition-mismatch`、`allow_feedback` 且 `intent/page_net_members/page_ground_domains` 均为空、`grammarRef == 'flyback'`、`count < max_candidates` 且 `flyback_feedback_block` 非空时才花 1 个候选空位再调一次 `island_page`，重试轮以 `feedback` 非空与 `allow_feedback=False` 双保险不再重试，候选仍须过 5 硬 kind，不恢复 soft_floor 或非硬项拒图）；service 早退分支 `_build_path_first_variant` / `_build_service_group_variant` 也收敛为经 `single_module_gate_violations` 过滤后只硬拒 5 硬 kind，其余全部进 `tolerated`/`evidence.notes`。入口电气与库事实闸、`facts-missing`/`circuit-invalid` 输入校验、出框/穿本体/NC/网表分区等硬底线保持不变；多模块页级 `pagecompiler.py` 的 `_gate` 与 `_flag_pins`/`_rail_flag` 旗座梯子现已按同一 5 硬 kind 与物理碰撞口径减重（见上段）。

## Project-file generation route (.eprj3 + offline .esch2)
**Stage-1 declarative offline reuse (`boardwise draw pages-gen <design.toml> --out <fresh_dir>`):** the independent entry `draw pages-gen` takes declarative TOML (`[schematic] layout = "pages"`, `[board].outline`, `[[blocks]]`, `[[parts]]` with `lcsc`/`part` or paired `sym`+`fp`, `nets`/`nc`, short `value`) and runs external offline `gen --no-pour --layout pages` into a fresh isolated project folder, then `netlist` CSV pin-by-pin comparison (`--expect` frozen spec, optional `--ref-map`) and per-page `render` PNGs.
The offline base tool is specified only via `--exe` or `BOARDWISE_EASYEDA_TOOL_EXE` and is never bundled in the boardwise repo or release packages; each run isolates a private library `<out>/lib` (optional `--seed-lib` copy, `EASYEDATOOL_LIB` + `easyedatool.toml` pointer). Missing `lcsc` parts refuse offline (`lcsc_missing`, no network) unless `--allow-online-lcsc` is explicitly given (single `^C\d+$` `lib pull --no-3d` per part with 1.5 s spacing).
Reports (`report.json`) always record `hostNativeChecked=false`: `netlist_verified` means offline CSV intent match plus rendered PNGs only — opening in the LCEDA host, save/reload, `Protel2` pin-by-pin check and native render visual review remain separate delivery gates. Frozen `draw compile` / `agent-adjusted` chains are untouched.

Route decision by scenario (岳 ruling, applied on a full multi-sheet project):

- **New, whole multi-sheet schematic project from scratch** → standalone `.eprj3` project verified in the host (readback + Protel2 + native PNG). Measured fact (G02 `draw-gen-s1`, 2026-12-26): official 4.1.123 CLI has **no offline `project create`** (`open` on a nonexistent path fails with `database not exists`), and `eprj3gen` only post-processes/audits existing pages (**no component or wire generator**; hand-writing `.esch2` record streams is forbidden by `AGENTS.md` §0.3). Project container creation today goes through an authorized running host (`dmt_Project.createProject` with runtime-verified format parameters + `createSchematic` after `waitForReady`, isolated folder) or a previously host-verified empty scaffold copied to an isolated folder and identity-checked. Never spawn raw `lceda-pro.exe` probes from agent scripts.
- **Single-page / local bounded compile, replay or guarded local edit on an authorized test page** → guarded local edit takes the `agent-adjusted` main chain above; bounded compile / replay keeps the compiler chain `profile → boardwise draw preflight → draw compile → draw plan → draw apply → readback → render → draw lint` described in **Preflight** above. `boardwise draw preflight` remains the read-only front door for that chain; both routes require a measured sheet and neither falls back to A4 (不默认 A4).

Hard rules for the project-file generation route (validated on a 294-business-component, 3-sheet A2 LED-matrix project with 73 multi-pin nets and 31 NC pins):

1. **Isolation and identity first.** Create a separate project folder/window for generation. Before any host readback or activation, guard on the exact `projectUuid` of the generated project (never rely on window title or active tab). Never write into `test v4` (unless the task explicitly authorizes that test target and follows R1–R3) or any non-authorized/forbidden project. Project containers (`.eprj3`, `.esch2`, `.epcb2`, `.epro2`, etc.) and derived backups **never enter git** (R4); backups before overwriting a deployed `.esch2` go to a timestamped local directory with SHA-256 manifest, and deleted files only go to the Windows Recycle Bin. 2. **Integrity and format gate — raw exe probe ban (incident 2026-12-26).** Never launch `lceda-pro.exe` directly from agent-written Python/PowerShell/`cua` subprocess scripts (`subprocess.run/Popen`, `Start-Process`, `child_process.execFileSync`) for `--help` or `format validate`, and never kill timed-out Electron trees with `taskkill /T /F`: on 2026-12-26 at 12:19:58 such probe runs coincided with the graceful exit of 岳 running LCEDA Pro instance (main PID 48884 and its 4 child processes) — temporal causation established, internal IPC exit chain unproven (`docs/verification/draw-gen-s1/INCIDENT-official-exe-gui-exit.md`). Do not strip `ELECTRON_RUN_AS_NODE` in ad-hoc scripts; look up official CLI flags in `app.js` static sources or docs instead of launching the exe. Official `format validate` may only run through an authorized, verified non-interfering channel after 岳 confirms current host state and approves the run. Until then, Gate 1 is recorded as `format validate 未执行/未验收` (never faked as passed). Include the symbol library blocks for every flag symbol used in the file prefix so component `Symbol`/`Device` references resolve. 3. **Three delivery gates — none substitutes for another.**
   - *Gate 1 (format/self-audit)*: `format validate` clean plus offline union-find connectivity check of business pins on shared wire endpoints, flag anchors and label-bound wires.
   - *Gate 2 (pin-by-pin netlist readback)*: after deployment and host reload, export the host netlist with `eda.sch_ManufactureData.getNetlistFile("badge_netlist", "Protel2")` (read `.text()`, slice large strings in multiple `invoke` calls to avoid truncation) and compare against the expected partition: **100% expected net member sets equal**, every NC pin absent from multi-pin nets, **0 pins on more than one net**, **0 unexpected multi-pin auto-named nets**, and business designator set equal to the page's business `Designator` set. Do not compare designator expectations through guessed JSON manifest keys.
   - *Gate 3 (native visual review)*: for each page run `openDocument(uuid)` → `activateDocument(tabId)` and poll `getCurrentDocumentInfo().uuid === uuid` (then wait ~1.2 s before exporting, otherwise `getExportDocumentFile` hangs). Export native PNG via `eda.sch_ManufactureData.getExportDocumentFile(...)`, view full sheets and detail crops with `read_image`, and check `eda.sch_Drc.check(true, false, true)` separately (record error and warning counts and rule codes honestly; format `0 warning` does not mean host ERC has zero hint groups).
4. **Flag `Name` attribute coordinates must be explicit non-null values.** In `.esch2`, an instance `ATTR` with `x: null, y: null` does **not** follow a component moved by editing `COMPONENT.x/y` on disk — the host keeps drawing the flag name at its stale placement-time absolute position, leaving `GND`/`3V3` text stranded over neighbouring labels while the bars moved. Whenever moving a flag `COMPONENT`, write its `Name` `ATTR` to explicit absolute, grid-aligned coordinates matching `rotation=0` and include that text box in the collision check:
   - GND (`rotation=0`, anchor at top of pin lead): bars at `fy-10..fy-19`, name at `(fx, fy-25)` with `align="CENTER_MIDDLE"`. Wire must approach from above or horizontally along `y=fy` — a wire coming from below along `x=fx` crosses the bars and text.
   - Power (`rotation=0`, anchor at bottom of pin lead): bar at `fy+10`, name above it (e.g. `(fx, fy+15)` with `align="CENTER_BOTTOM"`). Wire must approach from below or horizontally along `y=fy`.
5. **Native grid is 5, not 10.** Symbol pin pitches are commonly 10 with pin coordinates on multiples of 5 (for example `405`, `395`). Put every `LINE` endpoint, flag anchor and `NET`/`Name` label coordinate on a multiple of **5** so `NETOBJECTONGRID` warnings stay at zero (a post-pass using arbitrary offsets produced 215 such warnings; 5-grid alignment cleared all of them). Verify on `U4`-class drivers that labels use `RIGHT_BOTTOM` at the left stub tip (text extends left away from body) and `LEFT_BOTTOM` at the right stub tip (text extends right), each at its own pin's `y` — never `y` shifted by a whole row, and never `LEFT_BOTTOM` placed inward into `bodyBBox` pin names. 6. **Signal labels are bound by `parentId`, geometry is free; LED matrix labels must touch their own stub.** Moving `NET` `ATTR.x/y/align` on its owning `WIRE` cannot change net membership. Keep business `COMPONENT` bodies/positions/ids untouched during label polish. Do not skip dense matrix labels just because matrix buses look tidy: a cathode `LCOM`/`RCOM` label offset below its stub (`y = py - 25`) floats in the gap between LED rows and reads as belonging to another net — place each LED cathode stub label at its **own outer stub endpoint** (for example `(ex, py + 5)` `RIGHT_BOTTOM`, text right above-left of the stub tip), and place vertical row-bus `LROW`/`RROW` labels directly above their own bus top endpoint (`LEFT_BOTTOM`). Every label's conservative text box must pass pairwise non-overlap and non-intersection with non-own wire segments, symbol bodies and refdes boxes before deployment. 7. **Readback and sync expectations.** `.eprj3` two-way sync reloads disk writes automatically; the host may re-serialize and reorder prefix library documents on save, so deployed `.esch2` bytes need not remain byte-identical to generator output. Verify truth from **live editor component readback, host Protel2 export and native renders**, never from post-sync file byte equality alone. Label positions that cannot be placed cleanly offline must be fixed before deployment rather than shipped on machine-green results.

## Offline .esch2 page tools (`boardwise draw eprj3`)

- `boardwise draw eprj3 audit-page <page.esch2>` (`audit_esch2_page`: `--expected-nets`/`--expected-nc`/`--sheet-attrs` JSON files, `--json`; writes full `boardwise.eprj3Gate1Audit/1`) and `boardwise draw eprj3 grid-audit <page.esch2>` (`audit_grid5` read-only 5-grid, `--json`; never writes `.esch2`) are offline readers; without `--expected-nets` `audit-page` reports `summary.expectedNetlistChecked=false` (`ok=True` ≠ netlist match).
- `boardwise draw eprj3 sync-flags <page.esch2>` (`sync_flag_name_attr`) and `boardwise draw eprj3 snap-grid <page.esch2>` (`snap_to_grid5`) require `--out <new.esch2>` (no `--in-place`; `--out` resolving to input or `--json` colliding with `--out`/input exits `2` with input bytes unchanged; atomic writes; `snap-grid` never changes `parentId`/net membership; `sync-flags` skipped flags list `reason`). All four follow the `draw lint` exit scale: `0` ok/written, `1` `ok=False` ERROR issues or module refusal (no `--out` written), `2` bad input/JSON/path/IO refusal (named stderr, no traceback; argparse usage errors also `2`). `--json` is a subcommand option (`json_path`) written **after** the subcommand (`boardwise draw eprj3 audit-page p.esch2 --json out.json`); parent `draw` has no `--json` (`boardwise draw --json out.json eprj3 ...` exits `2` via argparse). `sync-flags`/`snap-grid` `--json` omits embedded `"text"` and adds `"out"`. This is offline post-processing and the Gate-1 self-audit half only — not a replacement for `draw compile`/`plan`/`apply` layout/apply, official `lceda-pro format validate`, Gate 2 host Protel2 readback or Gate 3 native PNG visual; module `ensure_flag_library_blocks` and `plan_label_placement` are not on this CLI (module [`eprj3gen.py`](../src/boardwise/engines/eprj3gen.py), [CONTRACT](verification/d1-eprj3-cli/CONTRACT.md)).

## The flow (006b: layout is data)

```
golden .epro2 ──build_schematic_model──▶ DesignModel   (connectivity, 005)
              └─collect_page_layout────▶ PageLayout    (the human's geometry)
              └─collect_symbol_bodies──▶ bodies        (measured drawn extents)
                    │
                    ▼ engines.replay (pure)
  sch.geometry ─▶ measured sheet frame  ─┐
                    │                    │
                    ▼                    ▼
                ActionPlan  (placements with rotation/mirror, wires, flags, labels)
                    │  self-check: 5 hard constraints + annotation lint
                    │  gate: print plan, human confirms (--yes skips)
                    ▼
   sch.doc.new ─ sch.place_component × N (rotation verbatim)
              ─ sch.doc.save ─ sch.netlist ─▶ core.verify (F2 PLACEMENT GATE)
                   │                              │
                   │                       unmappable part? ──▶ STOP (no wire)
                   ▼                              │
              sch.place_wire ─ sch.place_power (rails) / sch.place_netlabel (signals)
                    │
                    ▼ candidate model (the verified readback is reused)
   sch.netlist (preferred) ─▶ parse  ── otherwise ──▶ sch.geometry ─▶ parse
                    │
                    ▼ core.compare (005 + F4 identity maps)
        per-pin diff + `boardwise lint` table + `export.render` acceptance image
```

**The placement gate (revision 4).** The replay copies the golden's wire endpoints on the assumption that the library resolves to *the same symbol*. In round 4 it did not — a 0402 became a 0603, a 470 Ω part became a 1 kΩ one, and USB1's pins were renumbered — and every replayed endpoint missed its pin, so the whole page was 51 differences with no drawing error behind them. Since 0.3.8 the flow therefore reads the page back **after placement and before any wire**, maps each part's pins to the golden's (by number, else by **name** —`core/verify.py`), and:

* **refuses to draw** when a part cannot be mapped (fail fast: a broken page costs nothing but a refusal);
* **remaps the comparison** for a part whose numbering drifted with the library (`compare_models(..., pin_maps=...)`), so a renumbered part is compared pin-for-pin instead of reporting every pin as a difference;
* **continues unverified** when the netlist export returns nothing — *not knowing* is deliberately kept distinct from *knowing it is broken*.

**Honest limit.** There is no API that returns a *placed* symbol's pin geometry (`sch_PrimitivePin.getAll()` is empty on a schematic page, a component's `Symbol` state is an empty object, `lib_Symbol.get` is metadata only, and the geometry dump's `pins` is empty). Endpoints are therefore still replayed at the **golden** pin tip: exactly right when a redraw kept the pad positions (only the numbering moved), and caught by the gate when the mapping cannot be built at all. See `tasks/006b-schematic-readability.md` §I-3.

**The decision that fixed 006.** The 006 solver's output was judged "completely unusable" (wires crossing parts, no zoning, off the frame). The answer was not a better solver: the golden `.epro2` already holds a human's placement — every COMPONENT's `x/y/rotation/mirror`, every WIRE's segments, every visible net-label anchor — so the default plan **copies it** onto the new page, inheriting zoning, orientation and spacing. The generic solver in `engines/layout.py` stays as the fallback for boards with no reference geometry, and `boardwise draw --solver` forces it.

## Coordinate contract (rewritten by task 010c, 2026-09-18)

| Space | Convention |
|---|---|
| editor canvas | **y up**, x right — measured by a two-marker test, GUI-confirmed |
| `.epru` page as stored | **y down** — measured: `stored_y = -canvas_y` on 35 of 42 parts |
| our file space = canvas | **y up**, x right |

**One negation, at one boundary.** The parser negates the stored y as it hands its result over (`parsers/schematic.py::_page_y` / `_page_box`); everything past that point — replay, layout, the candidate builders, the plan — is canvas space and negates nothing. The earlier revision of this table had the canvas and the file labels the wrong way round, which is what made hand-authored geometry come out vertically mirrored while the golden replay stayed self-consistent (two negations cancelling). `engines/generate.py::canvas_pin_offsets` survives as the named checkpoint for that boundary and is now an identity.

Pin offsets rotate **counter-clockwise** — the file's own convention, restored in `core/geometry.py::transform_point` — and then mirror across the vertical axis; the instance origin is added last. (The **order** of those two is a measurement too, not a formality: 189A2 pinned it against a real board's wire endpoints and corrected `transform_point`, which had been mirroring first. 0°/180° cannot tell the two apart, which is why only a mirrored 90°/270° part could expose it.) Note that the *editor API* turns clockwise, so `engines/draw.py::_editor_rotation` negates the angle when it hands it over: the file's angle and the API's angle are opposite, and the two ends of that pair must be changed together (010c's appendix B moved one and broke the golden). The page offset is snapped to a 5-unit lattice so pin tips keep the grid the wire endpoints share.

A replay is therefore byte-exact apart from one integer page translation — and the self-check proves it: a replayed part's rotated pin tip must land on a replayed wire (`test_replay.py::test_every_replayed_pin_tip_lands_on_its_own_wire`).

## The sheet frame is measured, never assumed

- **Frame**: the focused page's sheet primitive bbox, via `getPrimitivesBBox` (the sheet's `getState_*` fields carry an anchor, not an extent, so `Width`/`Height` would have to be *trusted* from the file — they are used only as a provenance-tagged fallback, and when neither is available the replay **refuses** instead of inventing an A4).
- **Title block**: carved from that bbox by the A-series-landscape ratio the reference implementation also uses (0.6 x 0.24, bottom-right), cross-checked against a rendered page. It is a *keep-out*, and it is deliberately conservative (larger than the real block).
- **Offset**: centred in the drawable area, then shifted left/above the title block if centring would land on it, then clamped inside the frame. Every deviation is a `note` in the gate output — a silent clamp is a lie about what the picture will look like.

## Names: labels for signals, flags for rails

xianyuyijinban's rule: **signal nets are named with net labels; I/O ports are banned** (`sch.place_netport` stays in the catalogue for the solver's last resort, but the replay never emits one). Power/ground rails keep the standard flag drawing.

**岳 2026-11-16 重申：打了旗标就不要再打网络标签。** 有电源/地旗标陈述的导线不再显示同名 `NET` 标签；旗标自己的名字保留，跨岛信号仍保留必要的可见标签。既有 `draw apply`已经只给信号标签载体传 `net`，由实际相连的旗标给电源/地命名；不要绕过此策略给全部导线强行加名字。P47 人工 LCD 样例去掉了全部 3V3/GND 导线标签，10 脚/7 网保持一致，见`evidence/548P97/human-reference-summary.json`。

P47 同时示范了 LCD 局部的功能关系：去耦与 VCC 同行，去耦回地与紧邻的 J1.2 共用本地地旗，J1.7 单独就近落地，五个跨岛信号用等长有名短桩。样例中的 55 单位去耦正端至 VCC 路径、100 单位信号桩和 95×35 器件原点跨度只作测量依据，不写成通用硬阈值，也不复刻绝对坐标。

`sch.place_netlabel` is **timeout-bounded and self-reporting**:

- the call races an 8 s deadline (`timeoutMs` may shorten it, 200..30000 ms);
- when it does not settle, the handler **reads the attribute list back** before failing, and says in the error whether a `NET` attribute for that name appeared anyway. The reference lesson: a timed-out call may well have created the marker, and a blind retry stacks duplicates;
- the result or the error always carries `elapsedMs` and `landedAnyway`.

**Measured 2026-09-14 on 3.2.186.b52e3e87** (see `tasks/006b-netlabel-finding.md`): the call hung for 6963 ms against a 6000 ms bound and **nothing landed** (`landedAnyway: false`, `matches: 0`). The cause is in the type package, not the host: `createNetLabel` is documented **"ADD since EDA v4"** and this host is the v3.2 line — so it is not flaky here, it is a call that can never settle. The timeout is what turns that into a reportable failure instead of a dead action slot.

The type package has **no path for a *connectivity-bearing* signal-net name**: `createNetFlag` accepts only `Power / Ground / AnalogGround / ProtectGround`, and `sch_PrimitiveNetLabel` is not a namespace on this host. The only visible form the package offers is `sch_PrimitiveText` — a decoration with no connectivity.

## Naming strategies (006b revision 3; default changed by 134, 2026-10-08)

xianyuyijinban's rule is fixed: **signal nets are named with a visible label, never an I/O port**; power and ground keep their flags. What varies is *how* the visible name is realised, and — since 134 — *whether* one is placed at all.

**Why this stopped being a cosmetic choice.** In EasyEDA Pro a net label is equivalent to a network port: drawing one **creates an electrical connection**. So labelling every signal net was not "a bit busy", it was burying implicit connections all over the page *and* masking routing mistakes. An engineer's complaint that the AI-drawn flyback came back as a screenful of network identifiers smeared over parts and wires is precisely this.

| Strategy | Wire carries the net? | Signal name primitive | Status |
|---|---|---|---|
| `wire` | yes (`WireStep.net`) | none | **verified** — measured 2026-09-14: the editor's netlister honours the wire's own net attribute (3 resistors + a wire tagged `PROBE_WIRE_NET` → `R1.2/R2.2/R3.1 → PROBE_WIRE_NET` in `getNetlistFile`) |
| `auto` | yes (`WireStep.net`) | only on long or cross-page nets | **default** (134) — see below |
| `text` | yes | `sch.place_text` (`sch_PrimitiveText`), one per signal net | was the 006b default; visible but decorative, and every report line says so |
| `label` | yes | `sch.place_netlabel` (`createNetLabel`) | **dormant** — documented *v4*, never settles on 3.2.186; kept behind its timeout |
| `none` | no | none | for a bare-connectivity run |

### `auto`: a name only where a name is the only way to read the net

A signal net is named on either of two grounds (岳裁 2026-10-08，长距离/跨页才打):

1. **long distance** — its routed wire runs past `LONG_NET_LABEL_UNITS` (1500 canvas units ≈ 38 mm at 1 unit = 1 mil). The threshold answers *how far can a reader follow a net*, not how tidy the page looks: past roughly a third of an A4 landscape sheet a net has to be traced, and tracing is what a name saves. It is a **house rule pending confirmation of the exact number** —one named constant in `engines/generate.py`, so moving it moves the policy for every page at once. Measured on the CH340G golden board the longest signal net runs 1395 units, i.e. *just under* the threshold, so that page now carries rail flags only. 2. **cross page** — the net's members sit on more than one sheet (`DesignModel.unproven_nets`; an empty page tuple counts too, because it means "seen twice, page ids unavailable" — issue #19).

Everything else is read off its wires, as a schematic is meant to be read. The **wire still carries the net name** under `auto`: the ruling removes the visible decoration, never the electrical name (measured 2026-09-14 — the editor's own netlister reads the wire's net attribute).

### Where a placed label is allowed to land

Every label that *is* placed goes through `layout.clear_label_point`, which walks the on-wire candidates of *that* net — never off it, because a name off its wire is a floating marker rather than a name — and scores each by the clearance its predicted text box has from every foreign component box, every foreign wire, and every name already placed. When nothing along the route clears the bar, the plan records that in `notes` instead of dropping a label somewhere it reads as a smudge: a nameless net is legible, an unreadable one is worse than either.

**Power/ground flags go through the same search, and that is 173/A's fix.** The sentence above used to be true of signal names only: under `auto` a rail's flag was pinned to the router's own candidate (`route.attach`) without the search ever looking at it, and 163a/E3 caught the consequence on the golden page — the `+5V` flag's anchor sat on another net's wire, 5 units from the electrical anchor, which is the `LABEL_ON_FOREIGN_WIRE` reading (a short to a reader). The two are one search now, with one difference in the bar: a signal name may refuse a placement the search cannot clear (`LABEL_CLEARANCE`, 20 units — a readability preference), while a rail's flag is *the* naming of that net, so it is placed at the cleanest point the search finds under `margin=0.0` — it may never land on a foreign wire, a body, or another name, but it is never dropped in exchange for a preference (`naming_steps_for` in `engines/generate.py` is the whole of that policy).

`boardwise draw --naming <strategy>` and `boardwise lint --naming <strategy>` select it; an unknown value falls back to the default **and the fallback is reported**, never silent. The gate printout and the acceptance report both name the strategy, and any strategy that draws a text name carries an explicit "(decorative, NOT native net labels)" disclaimer.

The golden replay lints clean (**0 violations**) under all five strategies. That is a deliberate invariant, not a coincidence: the human's wire ends where the human's label sits, so the validator's legal terminals include the golden page's flag / label anchors regardless of whether the current strategy draws a name there. Deriving them from the plan's naming steps alone made the two strategies that draw no name report ten phantom `ENDPOINT_NOT_TERMINAL` rows. On the replay path `auto` decides **whether** a golden label is drawn; the human's own anchor still decides **where**, because a replay that moved the human's labels would not be a replay.

## Two design sources (008a added the second)

| Source | Flag | The design comes from | The diff answers |
|---|---|---|---|
| golden replay | `--from <golden.epro2>` | the golden page's own layout (006b) | "did we draw what the golden has?" |
| **assembly** | `--spec <board spec>` | block templates + a spec (`docs/blocks.md`) | "did we draw what the **specification** says?" |

With `--spec` the spec first passes the **product validation gates** (009-M0 P0, `docs/validate_spec.md`: sources, levels, power tree, and pin budget when a table is given) before anything is assembled — a refused spec draws nothing, the bridge is never opened, and the report's `spec sha256:` prefix binds the verdict to the exact bytes that were checked (nothing is cached; an edited spec is re-judged on the next run).

With `--spec`, `--golden` turns on the **double check** that runs before a single bridge call: `compare` the assembled spec netlist against the golden (fixture plus its correction sidecar). A mismatch aborts the run, so a wrong specification cannot mutate a project. `boardwise lint --spec …` and `boardwise compare --spec …` are the same two checks without an editor.

`compare` applies a corrections sidecar **only when `--overrides` names one** (its task-005 contract is a raw file-against-file comparison); `draw` keeps defaulting to the sidecar beside the fixture, as it always has.

## A candidate symbol book stays behind explicit gates

`blocklib/symbols/` holds the managed, checked-in symbol library that 038Q4/Q5/Q7 measured and 038Q9 completed: **nineteen profiles, one per unique `deviceUuid` the module catalog declares** (Q4/Q5/Q7 admitted six, Q9 the remaining thirteen; the two SY8089 identities stay two entries because the catalog declares two device uuids behind the shared part number). `profiles.json` is a plain `{"profiles": [...]}` document that `engines.drawapply.load_library` reads like any other library, and `index.json` is the identity, binding and hash ledger beside it (`symbolRef`, catalog `deviceUuid`/`lcsc`/`mpn`, archive and geometry hashes, where each one came from). `tools/check_symbol_book.py` verifies both against `blocklib/modules/catalog.json`, including every bound part's `symbolRef` against the book's device binding, with no `outputs/` and no editor. The book and module JSON are pinned to LF in `.gitattributes`, so their byte hashes survive a Windows fresh clone. **Every profile remains a candidate** (`notForDrawCompile=true`): Q10/Q12 let a module opt into identity binding through module-import, so its catalog and CircuitSpec carry the book's real `symbolRef`; that does not promote the module or the book for drawing. Q11/Q13 used the profiles only in explicitly offline compile pilots and preserved their machine-versus-visual evidence; all CBB drawing follow-up is paused, with no plan/apply or production promotion. `tests/test_038q8_symbol_book.py` is the book's receipt, and 038Q9's `outputs/review/038q9/book-admission.json` records what the thirteen brought: feet, repeated pin numbers, shared tips, and the body facts the reader does not expose (shape, text, pin length — recorded as absent, never guessed).

`evidence[]` is provenance, not a fixed shape. The six older admissions carry an `acceptance` record; the thirteen Q9 admissions carry three (profile, archive, device response) because Q9 wrote no ACCEPTANCE document, and a record that was never written is left out rather than pointed at a path that does not exist.

Two readings of the ledger that look like discrepancies and are not. A binding's optional `catalogFootprint` copies the catalog's **own** footprint label (`C0402`, `SOT-223-3`) so drift is compared exactly; it is never mixed with the device response's `supplierFootprint` family name (`0402`, `SOT-223`), a different vocabulary. And `profileSha256` is the profile object's hash after LF-normalisation (`json.dumps(..., indent=2) + "\n"` on the object as stored), so a profile file that was written with CRLF has a different *file* sha256 than its normalised object hash — AMS1117 is exactly that case (`e85c8b64…` file vs `6b6cf8fc…` object); the content is identical, the line endings are not.

## The acceptance image is a document render

`export.render` calls `sch_ManufactureData.getExportDocumentFile(fileName, fileType, typeParams, object)` — a *document* render. `export.screenshot` (`getCurrentRenderedAreaImage`) returns **cached frames** on this host (the reference measured two byte-identical captures across different board states), so it stays available as a diagnostic of the viewport and is never evidence. `format: png|svg|pdf` (default png) selects the render type — svg is the vector, zoomable option — and `scope: page|selection|project` (default page) selects what is rendered; `scope: 'selection'` requires `ids` and selects the primitives first. A multi-page project can come back as a zip; the action reports `format: 'zip'` rather than saving an archive with a `.png` name.

**Ported 2026-09-18** from the reference's live-verified `schematicExportImage` (reference issue #166). Before that, this action targeted `getPngFile`, which answers `NOT_IMPLEMENTED` on this host even though the package marks it *added in v3.2.183* and the host reports 3.2.186. One trap the type package cannot warn about: the `object` argument must be the literal strings `'Current Page' | 'Current Page Selected Items' | 'Project'` — the values the `.d.ts` declares make the host promise never settle (a stuck 1% toast), which is why the connector races the call against a 30 s deadline and its timeout error says to reload the document to clear the toast.

## Offline lint (self-produced detail)

`boardwise lint --from <golden.epro2> [--plan replay|solver] [--json]` runs the whole plan — layout, routing, naming — with **no bridge and no editor**, and prints one row per violation plus a tally:

| Code | Meaning |
|---|---|
| `BOX_OVERLAP` | two parts' measured drawn extents intersect |
| `OUT_OF_SHEET` | a part's box leaves the measured frame |
| `PLACEMENT_ON_TITLE_BLOCK` | a part's box enters the title block |
| `WIRE_THROUGH_BOX` | a wire's interior crosses a part's box |
| `NON_MANHATTAN` | a diagonal segment |
| `WIRE_OUT_OF_SHEET` / `WIRE_ON_TITLE_BLOCK` | a wire endpoint outside / on the block |
| `ENDPOINT_NOT_TERMINAL` | a wire end that is neither a pin tip, a junction, an annotated end, nor a short overhang |
| `CROSS_NET_SHORT` | one net's endpoint lands on another net's wire (the editor junction-dots it) |
| `WIRE_TOO_CLOSE` | two nets' wires running **alongside** each other closer than `WIRE_CLEARANCE` (136) |
| `SEPARATION_GIVEN_UP` | a net that only routed after the retry dropped the router's wire-separation preference (136) |
| `LABEL_FLOATS` | a flag / label not on any of its own wires |
| `LABEL_ON_COMPONENT` | an annotation box overlaps a foreign part |
| `LABEL_OVERLAP` | two annotation boxes intersect |
| `LABEL_ON_TITLE_BLOCK` | an annotation inside the title block |
| `LABEL_ON_FOREIGN_WIRE` | an annotation box touches **another** net's wire — a name drawn across a stranger's wire reads as a connection that is not there (163a) |
| `WIRE_OVERLAP` | two nets' wires coincide (gap ≤ 0) — a true short, unlike the advisory `WIRE_TOO_CLOSE` (163a) |
| `PINS_UNPLACED` | netlist-connected pins no wire reaches — the page would not equal the netlist (163a) |

`LABEL_ON_FOREIGN_WIRE` has **two paths, one ruler** (168). The solver / terminal check (`layout.annotation_anchor_violations`) keeps it **blocking**: a generated page is ours to fix, so a name pressed on a stranger's wire must not be drawn. The **replay** path measures the same defect on the **glyph boxes the replayed page really draws** (`layout.annotation_foreign_wire_contacts`), but a replayed page is the human's own, so there it is an **INFO observation** written into `plan.notes` ("INFO (observation, not a refusal) — [LABEL_ON_FOREIGN_WIRE] …") and printed by `boardwise lint` / `draw plan`. It is deliberately *not* an entry in `plan.violations`: that list is the gate, and an observation must not be in it.

`boardwise draw` runs the same lint as part of its self-check and **refuses to execute** when anything fails — the whole point is that the burden of proof moved from the reviewer's eyes to the generator.

Parts are bounded by their **measured drawn geometry** (`collect_symbol_bodies`: the symbol's `RECT`/`POLY`/`CIRCLE` records), not by their pin extents. This is not cosmetic: with a pin-extent box inflated by 20 units, the human's own decoupling capacitors register as 19 overlapping pairs, and the wires reaching their IC register as 25 crossings. With the drawn extent and zero pad, the human's board lints clean — which is the calibration that makes the lint trustworthy at all.

## Machine probe (006b additions)

Prerequisites: connector **0.4.2** sideloaded, daemon restarted (the action catalogue grew — a stale daemon answers `UNKNOWN_ACTION`), editor open on the project to draw into.

```bash
# 0a. what does the editor's API actually expose? (read-only, always first)
#     NAMED reads — immune to the exotic host objects that killed the first
#     enumeration run with "reading 'prototype'". `checks: true` verifies the
#     type package's declared surface for the namespaces the roadmap uses; the
#     table is generated by tools/api_names.py into connector/src/api-names.ts.
PYTHONPATH=src python -m boardwise.cli bridge call --action sys.probe \
    --params '{"checks": true}'
#   -> checks: {<ns>: {present, checked, missing, status: {member: typeof},
#                      arity: {member: fn.length for the functions}, notes?}}
#   `status` uses the language's own vocabulary — function / object / undefined —
#   plus `threw: …` and `namespace-absent`, so "undeclared" and "the read itself
#   failed" stay distinguishable. `arity` is the declared `fn.length`, reported
#   for the members that are functions — a hint, not a verdict (a wrapper loses
#   the real arity). A method the package marks `ADD since EDA v…` that reads
#   back `undefined` gets a `notes` entry carrying the contradiction.
#   Exit is 0 whether or not names are missing — an answer is the product.
#   Looking for: getExportDocumentFile on sch_ManufactureData (the render path
#   since 0.4.2), and the page/tab switch on dmt_EditorControl / dmt_Schematic.

# 0b. enumerate when you need a name nobody predicted (predictive, but it can
#     fail on a hostile object; one bad level costs one `errors` line, not the call)
PYTHONPATH=src python -m boardwise.cli bridge call --action sys.probe \
    --params '{"namespaces":["sch_ManufactureData","dmt_EditorControl","dmt_Schematic"]}'
#   -> namespaces: {<ns>: {present, ownNames, functions, data, errors?}}

# 1. the measured frame (sheet bbox + which namespaces exist)
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.geometry > frame.json

# 2. does the wire's own net name stick? (this is the `wire` strategy's basis)
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.doc.new
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.place_wire \
    --params '{"points": [[0, 100], [200, 100]], "net": "PROBE_NET"}'
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.geometry

# 3. the net-label probe: bounded, and it reads back what landed
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.place_netlabel \
    --params '{"x": 200, "y": 100, "net": "PROBE_NET", "timeoutMs": 8000}'
#   outcome ok / elapsedMs / landedAnyway       -> the label path works
#   TIMEOUT + landedAnyway true                 -> it landed; the API just never answers
#   TIMEOUT + landedAnyway false                -> no label path on this host

# 3b. the decorative text fallback (the `text` strategy uses this; the `auto`
#     default only places one when a net is long or cross-page)
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.place_text \
    --params '{"content": "PROBE_NET", "x": 200, "y": 80}'

# 3c. placement: a first library resolution can exceed 30 s and STILL land.
#     The action reads the page back and says so — never retry on TIMEOUT.
PYTHONPATH=src python -m boardwise.cli bridge call --action sch.place_component \
    --params '{"lcsc": "C14267", "x": 300, "y": 300, "designator": "U9"}'
#   ok                     -> {uuid, device, resolvedBy, elapsedMs}
#   TIMEOUT landedAnyway   -> true: it is on the page, do NOT resend
#                            false: nothing appeared; `near` lists what is close by

# 4. the acceptance render (format png|svg|pdf, scope page|selection|project;
#    selection needs ids; svg is the zoomable option for the readability gate)
PYTHONPATH=src python -m boardwise.cli bridge call --action export.render
PYTHONPATH=src python -m boardwise.cli bridge call --action export.render \
    --params '{"format": "svg", "scope": "page"}'
```

## Acceptance (three gates, all three required)

1. **`compare` per-pin: 0 differences** — the existing 005 referee, printed by the draw report (`no differences — designs match`). 2. **Self-produced lint: 0 violations** — printed before and after the run; `boardwise lint` reproduces it offline. 3. **xianyuyijinban reads the `export.render` image** and judges it readable — the human gate the solver failed. The viewport screenshot is not evidence.

> 轻量化口径更新（岳 2026-12-27）：上面是旧 replay/golden 对照链的三关写法；现行交付不再把内部模型 `ok=True` 或 `draw lint` 全 0（含文字/标签洁癖项）当 `draw plan`/`draw apply` 与交付的一票否决前提。硬底线是电气逐脚正确（真机 `Protel2`/`sch.netlist` 对拍无差异、NC 不误接、不穿本体、不出图框）与连通回验通过，加上原生 `export.render` PNG 亲看确认器件紧凑、连线短直少折角、无大回环；`draw lint` 的文字/标签项作轻量参考逐条核看，不作机械清零硬闸。

Verification steps:

1. Stop anything on 61190 that is not the current daemon (`netstat -ano | grep 61190`), then `boardwise bridge start`. 2. Sideload connector **0.4.2**, restart the editor, open the **test** project, `boardwise bridge status` must say `connector: connected`. 3. `boardwise lint --from tests/fixtures/ch340_golden.epro2` → `0 violations`. (Offline, no editor — do this first.) Repeat for `--naming auto|wire|text|label|none`: all five must be 0, because the human's geometry does not depend on our naming policy. **Task 008a adds the assembled path**, also offline: `boardwise lint --spec blocklib/specs/ch340g_usb_uart.json` → 0 violations, and `boardwise compare --spec blocklib/specs/ch340g_usb_uart.json --golden tests/fixtures/ch340_golden.epro2 --overrides tests/fixtures/ch340_golden.overrides.json` → `no differences`. 4. Create a fresh page **after asking xianyuyijinban** (new rule: never create a page unprompted), then `boardwise draw --from tests/fixtures/ch340_golden.epro2 --render out.png` (default `auto` strategy — signal nets are named only when long or cross-page) — or, for the 008a acceptance, `boardwise draw --spec blocklib/specs/ch340g_usb_uart.json --golden tests/fixtures/ch340_golden.epro2 --render out.png`. Do **not** draw into P1 — the probes above left primitives on it. Read the gate output: plan source `golden replay`, the measured frame, the offset note, 17 placements with their rotations, the naming line, 45 wires. In `--spec` mode the report opens with the assembly (each block, where it went, every port and connection) and with the double check's verdict. If the netlist export fails and the flow falls back to geometry, the report prints a **page census** (`page census (netlist failed): <type>=<n>, …`) —that is what tells "a net-port poisoned the exporter" apart from "our parser is wrong". Report the census; do not guess. 5. The report prints the candidate source, the **placement check** line, failed actions, then the per-pin diff. Read the placement check first:

   ```
   placement check: 17 parts, 0 drifted with the library version, 0 unmappable
   ```

`0 unmappable` is the pass mark — anything else means the flow **stopped before drawing a single wire** and printed why (`✗ unmappable parts …`). A non-zero **drifted** count is not a failure: it means the library redrew those symbols, the diff is being compared by pin name, and the wire endpoints stay at the golden pin tips (see the honest limit above). If the netlist export failed and the flow fell back to geometry, the report prints a **page census** (`page census (netlist failed): <type>=<n>, …`) —that is what tells "a net-port poisoned the exporter" apart from "our parser is wrong". Report the census; do not guess. 6. The diff below it: **0 differences** is the pass mark. 7. Open `out.png` and read it as a schematic: zoning inherited from the golden, wires orthogonal, every rail flagged, every signal name on its wire. The `text` strategy's names are decorative — if the readability gate rejects disguised text, flip to `--naming wire` and re-run: zero rework, the wire already carries the net.

### Baseline: a fingerprint is not a quality reference (548O ruling, 2026-11-14)

A `geometry_sha256` recorded in `evidence/` is a **fingerprint**. It proves the drawing did not move — nothing more. It never proves the drawing is readable, and it must never be reported as a gate: "the geometry is byte-identical" is a note, is not a pass.

The only quality baseline is **a page a human accepted**. Until one exists this line has no quality baseline and must say so. The current reference is 岳's hand-drawn P44 (`evidence/548J/wifi-canvas/agent-adjusted/P44-render.svg`, with the corresponding `.png` and `RULES.md`): a human reference, not an automatic delivery.

**Retired — do not reintroduce.** `8802d317cfae…` was 548L's own candidate for the calibrated WiFi page. 548M carried it as "默认页逐字节不变", 548N2 and 548O repeated it, and three batches read that as a pass. It is the fingerprint of a drawing the visual gate had already rejected, and the spec behind it is not a defaults page either: it carries `stubLaneReserve: true` (the switch-off page is `81557467…`). Both are fingerprints; neither is a reference.

Rules that follow:

1. A byte pin is allowed **only** over a synthetic unit-test fixture, and only to prove "this feature is off by default" — never over a page whose readability is still open. 2. A batch that touches the page reports the three gates separately; a fingerprint may appear in the machine-gate line as a note, never as the reason the gate passed. 3. A rejected geometry stays in `evidence/` with its rejection reason; repetition never promotes it to a reference.

岳's 2026-11-14 correction is explicit: **以 P44 样例为准，按功能关系修正机械指标**. The former universal body-to-host distance of 30–65 and minimum origin y-span of 60 reject P44 itself and are retired. Distances and origin spans are diagnostics, not universal acceptance thresholds. The archived editor readback measures R17→RST **50**, R16→EN **95**, R18→IO0 **70**, C25→VCC **205**, and C26→VCC **165**; the component-origin span is **265 × 25** (`evidence/548P2/reference-metrics.json`). These values describe P44; they do not become new thresholds or coordinates to replay.

The P1–P4 checklist now records functional relationships and their evidence:

| # | P44 property | How it is read | Reference / rejected-candidate evidence |
|---|---|---|---|
| P1 | functional host-pin groups: pull-ups follow the actual pin side and pin order; the decoupling pair remains one functional group | inspect host paths, shared terminal alignment and branch membership; body-origin → host-pin distances are diagnostic only | P44: 50 / 95 / 70 / 205 / 165; a distant local decoupling group is not rejected by distance alone |
| P2 | local flags follow functional groups: right pull-ups share VCC, left boot pull-up is independent, the decoupling pair shares VCC/GND, host GND is local | inspect connected flag clusters and member pins, with no full-page bus | flag counts alone cannot prove that the right pins share a cluster |
| P3 | no gratuitous detours, host-body crossings, foreign-net crossings or hidden connection destinations; open TX/RX have visible equal outward stubs | inspect actual wire paths, obstacles and visible names; necessary obstacle avoidance is not a gratuitous detour | 548M `ESP_RST`: drawn path 420 versus direct Manhattan 240; the unnecessary detour remains a rejection |
| P4 | functional subgroup relationships and consistent alignment make the island readable | inspect same-group orientation, terminal rows and reading order; component-origin spans are diagnostic only | P44: 265 × 25; 548M: 370 × 45. Neither span alone establishes readability |

Report the four checks separately, including diagnostic distances/spans and the actual path or grouping evidence. None replaces reading the render; numerical agreement alone is not a visual pass. A rejected candidate remains rejected until its functional and visual defects are resolved.

#### Delivery status: a compile's `ok` is not an acceptance (592, hole568 D-6)

A successful `draw compile` states two different facts and never merges them. The payload's `ok` and the exit code keep their meaning: legal candidates were produced. The `delivery` object answers the other question — was the drawing *accepted* — and until a person has read the render it is `ok: false, status: "unverified", visualReview: "required"`, with `route` taken from the plan itself (590), so the compiler's drawing stays distinguishable from a replay or a hand adjustment. No code path may flip that status to a pass; a pass needs a human reference, and none exists for a fresh candidate.

`delivery.p44` carries the four checks of the table above, each with its own `status: "unverified"`, and `delivery.missing` lists none of them:

- **P1** lists the plan's part/segment/label/flag counts together with `countsProveNothing`: a distance does not make a branch a host's branch, and a part count does not make a decoupling pair one group.
- **P2** lists flags per net and the parts a label names on each net, and says a count cannot prove that the right pins share a cluster.
- **P3** recomputes, per segment, `path` (the sum of the sub-edges' Manhattan lengths), `direct` (the Manhattan distance between the two endpoints) and `excess = path - direct`, plus a per-net aggregate and the largest excess. A detour around an obstacle is necessary, so excess is a diagnostic: it neither rejects a drawing nor passes one.
- **P4** states the part origins' two-dimensional span `[maxX - minX, maxY - minY]` (`[0, 0]` for a plan with no parts). P44's 265 × 25 is that page's measurement and a threshold for no other page.

The console prints `delivery: UNVERIFIED` and `P44-P1` … `P44-P4`, one line each, for the best-ranked candidate; the page path prints the same five lines for the page's merged plan and carries the same object in its JSON. A zero-candidate compile gains no `delivery` — it keeps its `recovery` and exit 5, because there is no drawing to deliver. `tests/test_592_delivery_p44.py` recomputes P3 and P4 from the written plan independently and pins the printed lines against the JSON.

#### Native-apply reconciliation and visual acceptance (P7, 2026-12-08)

A completed `apply` and a passing offline plan are only the start of native verification. The P6/P7 runs added these non-negotiable steps; the detailed incidents are `docs/pits.md` rows 54–59.

1. **Establish page identity from the live preflight, not from the plan.** `plan.target.pageUuid` can still name the page an earlier candidate came from. Use `doc.list` / `lceda preflight` for the actual page, and use the plan only for geometry and connectivity intent. 2. **Save, then re-read designators.** The host may rename every part to keep the project namespace unique. Map expected parts to actual parts by origin, rotation and mirror, then prove the one-to-one relation with each component's `UniqueId` in the Protel2 component records. Do not report missing parts from the pre-save designators. 3. **Treat an off-wire `createNetLabel` as a conductor-writing operation.** It can create a stub carrying the Name attribute. Plan that carrier with boardwise instead of letting the host choose it blindly. `created` and `missing=0` do not prove that the new stub is clear of another net. 4. **Do not rebuild wires from adjacent points in a merged native `Line`.** The point table is not necessarily a polyline: a branch can create a diagonal that was never drawn. Use planned endpoints, the mapped native netlist and the native render; an unresolved contact is `unknown`, never a fabricated short or a fabricated pass. 5. **Filter a project-wide Protel2 netlist to the page's Unique IDs.** Other pages may share net names and contribute pins to the same net section. They are not this page's `extra` pins. Check every expected conducted pin, every NC and every unexpected page pin, and run a wrong-net negative control so the audit cannot be vacuously green. 6. **Resume from a read-back prefix, not by replaying the plan.** A zero-part continuation is refused by `execute_plan`. Read which wires are actually present, then continue from the failed index through the same guarded single-action applier; never recreate parts or replay confirmed wires. 7. **Read the native PNG independently.** Offline `hard=[]`, 68/68 nets and 274 mapped conducted pins can coexist with unreadable native text, vertical names, flag collisions and S-22 violations. Native DRC warnings and native symbol-art coverage are separate disclosures. A visual failure remains a failure and the candidate stays in `evidence/`.

**Historical boundary (2026-12-09):** these are evidence and acceptance steps, not a recommendation to build another general layout solver. October already implemented draw lint, orthogonal routing, the flyback grammar and solver, label/spacing/cost rules, gates and ground-family handling. The record includes `0 candidates` for the flyback page and only `49→47` on the golden routing metric. Do not present the same template-plus-constraints-plus-gates route as a new solution. New whole-page automation needs case-by-case approval and fresh evidence; the reusable defaults are review, evidence, guarded local edits and `reference-replay`.

The worked example is `evidence/doorlock-a2-engineered/native-v2/`: its machine reconciliation passed, while `independent-visual.md` records **layout visual fail** and `official-drc-p7.json` records 303 warning groups. It is evidence, not an accepted drawing.

## Persistence: the facts about a write (M0-P0d, extended 2026-09-18)

"The write API said ok", "the editor's page is right" and "the file kept it" are different facts. The report names which one it established, and prints the state with its qualifier attached:

| state | established by | meaning |
|---|---|---|
| `not_placed` | zero write attempts acknowledged | the page was never touched |
| `unknown` | the run stopped with writes acknowledged or unanswered | what is on the page **cannot be stated** |
| `placed` | the netlist compare | written, and the editor's own readback agrees. **Not saved** |
| `saved_unverified` | a `sch.doc.save` that answered ok | the editor accepted a save; nothing checked the disk |
| `saved_verified` | a close-and-reopen in which the snapshot's content is all still present (content added afterwards is reported as extras, not failed) | the content reached the file |

`unknown` is not a weaker rung on the ladder — it is the statement that the ladder cannot be climbed. It exists because of a measured defect: killing the daemon mid-draw left **five parts on the page** while the report said "nothing was written". A reader who believed that would redraw onto a page that already had them, ending with two sets of parts on one sheet. So the one state that asserts an *absence* requires positive evidence of the absence: zero write attempts acknowledged **and** zero unanswered.

Two properties are structural, not oversights:

* **`draw` tops out at `saved_unverified`.** `saved_verified` needs a reopen, and the bridge cannot perform one: `doc.open` is a `read` that moves the focused tab without reloading it from disk, and there is no close-project action in the catalogue. The report therefore says "NOT verified on disk" out loud rather than borrowing the word "saved" for a state it never reached.
* **A failed write is not "nothing happened", in either of its two shapes.** A **timeout** means the daemon stopped waiting without telling the editor to cancel; a **disconnect** means the answer never arrived because the connection died in flight. Both leave the outcome unknown, so every write the flow issues goes through a timeout-aware wrapper: on either failure it reads the page back (`sch.geometry`), reports what it saw — or that it **could not look**, which is not the same as "it is empty" — and never re-issues the call, because a retry after a write that landed is a duplicate part. Transport deaths are normalised into `BridgeError(DISCONNECTED)` by the layer that owns the transport: `bridge/client.py` when the daemon connection dies, and `bridge/daemon.py` when the editor's window closes while the call is already on the wire (#43 —reporting that second case as `CONNECTOR_ERROR` is what used to make an in-flight write read as `not_placed`).

The exit code for an unknown outcome is **3** ("cannot say"), distinct from 2 ("nothing was executed"), and it **outranks both 0 and 1**: "the diff happened to match" and "the diff differed" are claims about a page whose contents we are no longer sure of.

The third state is reachable only through a human step, and `boardwise persistence` turns that step's result into an exit code —see `docs/persistence-baseline.md` for the four-scenario checklist.

## Known limits (006b scope)

- The replay reproduces the golden's *drawing*, so it inherits the golden's own quirks (a 4-unit overhang past one VCC junction, unlabelled local nets). The lint's tolerances are documented next to the codes; nothing is silently "fixed" away, because a replay that edits the source is no longer evidence.
- The title block is a ratio-derived keep-out, not a measured rectangle: the API exposes no title-block bbox. It is conservative, and a violation inside it is reported with that provenance.
- Annotation marker boxes are predictions (flag glyph = measured symbol body + a text band; labels = 6 units per character). The reference implementation's rule applies: generation and checking must use the same ruler, which they do.
- Rotation is replayed verbatim; a host that applies `rotation` differently from the file would show up immediately as a per-pin diff (and as a failed pin-tip invariant in the self-check).
- No PCB anything (task 007). The generic solver remains for boards without reference geometry, and is still "legal but ugly" by design.

## The compiled page (057: `draw compile|plan|apply` on a page, `draw discard`)

054 landed one compiled module; 056 compiled several modules into one page offline; 057 lands that page. The three existing `draw` commands accept a page:

| input | `draw compile` | `draw plan` | `draw apply` |
|---|---|---|---|
| a presentation with ≥2 modules, a `flow`, a module `grammarRef` or a page lock | page compiler; `candN.page.json` + framed `candN.svg`; `--preflight` (live evidence) or explicit offline `--page-box` required | the chosen page's `plan` field → the same `draw-module` plan; `<plan>.page.json` written beside it; live binding re-reads the real sheet before compile/build | — |
| a page document (`kind=boardwise-page-layout-plan`) | — | `--layout candN.page.json`: preflight the saved candidate without recompiling | as `--layout` (digests its `plan`), or as the positional (needs `--circuit/--presentation/--profiles` and `--page`/`--new-page`; the plan is built at apply time) |

The page compiler currently consumes only the default box-derived title-block rectangle. If the real `sheetAttrs` put that block at another corner or inset, page compile/plan refuses `page-title-block-unsupported` before the compiler; it does not print a false “S-01 not protected” result. `Title Block = 0` remains legal: packing is conservative and the plan records that there is no block.

**Reuse a compiled page**: `boardwise draw plan --layout out/cand1.page.json --circuit circuit.json --presentation presentation.json --profiles library.json --out plan.json` uses that file as the selected candidate. The three current input files remain required. `--candidate` must be 0; select another file to select another candidate. The sheet defaults to the document's `pageBox`; an explicit `--page-box` must match. Schema/digests, both source hashes, module membership, symbol geometry and the current page/drawing readability checks must pass before the existing ChangePlan builder's output is written. The report names `layoutSource` and current `checks`; it invents no candidate count or ranking. Old documents carry no compiler fingerprint: passing these checks establishes current preflight acceptance, not provenance for every engine version or visual acceptance. With `--page`, existing measured primitives are checked as keep-outs; occupied or unreadable geometry refuses preflight instead of rearranging or recompiling the saved drawing. Plan only reads the editor. Apply keeps its own guards and read-back requirements. Omitting `--layout` keeps the original compile and candidate-selection path.

**Zero copper between islands (700AN).** Page-level `modules[]` are **physical islands**: the ruling in `docs/multi-island-design.md` §7 and S-15 holds with no exception. A functional chain that needs direct copper belongs in the **same** module; a signal that really crosses islands is carried by a network label and a rail by a flag — never by a conductor between two islands. What is preserved is the ordinary `flow` reading order and each island's own `mainPaths[]` (with `attachments`): those route **inside** one island. What no longer exists is the 096-era whole-edge reading, where a page-level `flow` edge marked `mainPath` was drawn as one wire from port to port. Such an edge is now a **named refusal before compilation**: merge the islands, or drop `mainPath` from that edge. The `readability.check_page` after-proof refuses an actual inter-module conductor as well as a declared one, so passing one gate does not carry the drawing past the other. The old exception is a **retired historical contract**: the 096 receipts stay as history and are not a licence to draw the wire.

### Island spatial audit (700AK)

`readability.check_page` keeps its existing hard gates and adds six additive soft-evidence keys. They are written to `candN.page.json` under `pageEvidence.softMetrics / softReasons`, and the same metrics appear in `draw compile --json` as `pages[].metrics`:

| key | what it reports |
|---|---|
| `page_spatial_audit` | each module's role, parts, stated frame, final local drawing bounds and object count; page-level / ambiguous objects are named separately |
| `page_min_drawing_gap` | the nearest island pair, the two nearest final objects and their exact distance |
| `page_min_frame_margin` | the overall frame bounds' left / bottom / right / top margins and the limiting side |
| `page_min_drawing_margin` | the same four margins over every final object and pin tip (a conductor between two islands is a refusal now, so the metric only ever measures one that was already on the page) |
| `page_frame_utilization` | the existing `page_area` (frame-bounds area) divided by the page-box area |
| `page_drawing_utilization` | all final objects' overall bounds area divided by the page-box area |

An object belongs to an island's local bounds only when exactly one frame holds it whole. Clipped objects, ambiguous objects and any pre-existing cross-island wire (measured as page-level, never read as a permission to draw one) are disclosed as page-level rather than assigned by net-name guessing; they still count toward the whole-page drawing margins. Object-to-object gaps use exact box, point and polyline geometry, never a polyline bounding-box approximation.

Both utilization values are **bounding-extent utilization**, not true occupied area or ink coverage; the frame bounds include gaps between modules. The old `page_min_module_gap` remains the frame-distance metric, and `page_min_drawing_gap` is a separate final-geometry reading. None of these new values ranks a candidate, changes `check_page.ok`, moves an island or proves visual quality.

**页面 census 与页锁、跨模块共享网、`draw discard` 等更细合同**原文保存在[绘制手册与索引历史归档](archive/draw-manual-and-index-history-2026-12.md)；当前以 `draw plan --page`、`draw apply` 的报错与代码合同为准。

### Joint service groups (548J contract; 548P54/P55 bounded seating)

`serviceGroups` is an optional top-level array of **joint seat and flag domains**: a host and the local branches that are seated, supplied and returned together (three pull-ups on one host, a decoupling pair, an MCU and its shunts). It is not a `panelGroups` side and not a `serviceLayout` interval, and it is never written when absent, so every document compiled before 548J keeps its bytes, digest and drawing.

```json
"serviceGroups": [
  {"id": "config-pullups",
   "branches": [{"part": "R1", "from": "CFG_A", "to": "PWR"}]}
]
```

The group has a closed `id/branches` pair and each branch the closed `part/from/to` triple (`from`/`to` are net ids; the same branch shape `panelGroups` uses). At least one branch — a single arm is still a joint seating statement. The declared order is what a refusal and the reader's traversal name, and it **promises no geometry**. Host side, pin side, pose, terminal row, pitch, flag sites, text boxes and frame are derived from the real `CircuitSpec`, symbol profile and candidate, so no `side`, `columns`, `gap`, `pitch`, `frame` or coordinate key exists, and none is honoured.

A group seat yields to the page's **reserved open ports** (548N2): the room an open port's run and label box already hold is a wall the seat may not stand on, so a branch that would land there steps outward along the host side instead. When no rung fits, the seat is refused by name (the branch and the room it collides with) — a joint seat is never silently dropped back to the scattered pose.

A group is one **joint** statement: one local flag per distinct terminal rail inside the group, and decoupling pairs whose two ends are both rails share the group's flags at both ends. A local signal inside the group is drawn as a real conductor, not as a repeated name; `directWiringObligations` stays a separate net-level declaration and does not stand in for a group (or the reverse). Groups do not share rails across each other — a same-net flag in another group is not a licence to pull a bus. An unsatisfiable or conflicting declaration is refused by name, never resolved by silently choosing one reading.

Parts must belong to one module, and a part may appear in exactly one of `seriesBranches`, `panelGroups` and `serviceGroups`. Documents mixing `panelGroups` and `serviceGroups` — on one module or across modules — are legal; the series conflict each declaration already states is checked by the parser. Page slicing carries a group **whole or not at all**: a module carries the group only when every branch's part belongs to it, and otherwise omits the group entirely. Absent and `[]` read the same and change nothing.

**Explicit local flag membership (`flagShareGroups`).** This optional top-level key names the pads that share each local flag seat for one net, for example `{"net":"GND","groups":[["C4.2","J1.2"]]}`. It is not another spelling of `serviceGroups`: the latter states joint service seating, while this key states which pins share a flag. Missing or `[]` keeps the automatic policy. When stated, `railClustering` and `gndClustering` do not add a second clustering pass. Members must be real pins of that net, each group stays inside one module, and duplicate, cross-group, cross-module or otherwise conflicting declarations are refused by name; it never licenses a page-wide bus.

**Historical 548J-A/B1 status:** 548J-A is the contract and the page slice, not an accepted algorithm. The later B1 experiment was stopped: its 22 focused tests pass, but the main agent rejected the rendered CFG_A/PWR loops, the nearest-host-row experiments were reverted, and no real WiFi module, live apply, independent B1 mutation or full regression has accepted it. The independent-builder route must not be continued as though it were a delivered capability. Current hashes, evidence and the cleanup/redesign decision are in `evidence/548J/HANDOFF.md`. Contract tests: `tests/test_548j_service_group_views.py`. This records the stopped B1 experiment; the later bounded capabilities below do not turn that rejected drawing into an accepted result.

**Current bounded seating (548P54/P55).** After the original row attempts are all refused, the existing complete builder can try one column an existing `GAP` farther outward. Rows, columns and variants share the original complete-build budget; an unsuccessful attempt cannot move the next attempt's seed. Evidence: `tests/test_548p54_service_columns.py::test_one_outward_column_reaches_the_complete_builder`, `tests/test_548p54_service_columns.py::test_complete_build_budget_can_stop_before_the_new_column` and `tests/test_548p54_service_columns.py::test_refused_complete_build_cannot_move_the_next_columns_seed`.

When `modules[].branchOrder` names at least two members of a power-pull group, the compiler first tries existing real host **from-pin rows** whose natural near-to-far foot-distance order matches that declaration. These preferred rows use the same complete builder and column feedback. Power-pull groups on the same host and terminal net align only on a common real from-pin row; no common row means no invented coordinate. A candidate whose natural near-to-far order contradicts the declaration cannot be accepted; if no matching legal geometry survives, the compiler refuses by name. Evidence: `tests/test_548p55_service_order.py::test_stated_near_order_and_shared_rail_reach_the_real_row`, `tests/test_548p55_service_order.py::test_reversing_intent_selects_the_other_natural_pin_row`, `tests/test_548p55_service_order.py::test_reversed_intent_is_drawn_when_its_natural_row_is_physically_reachable` and `tests/test_548p55_service_order.py::test_no_common_real_row_does_not_invent_a_shared_coordinate`.

This near-to-far intent comes from `modules[].branchOrder`, not the `serviceGroups[].branches` array order, and promises no fixed upper/lower coordinate. No declaration keeps the original path; pull-downs are outside this new preference, which makes no claim that all pull-down geometry is correct. Evidence: `tests/test_548p55_service_order.py::test_branch_array_order_cannot_change_the_stated_reading`, `tests/test_548p55_service_order.py::test_no_statement_keeps_the_preexisting_success_byte_for_byte`, `tests/test_548p55_service_order.py::test_a_pull_on_another_terminal_is_not_aligned_by_its_neighbour` and `tests/test_548p55_service_order.py::test_pull_down_order_does_not_enable_the_pull_up_preference`. These are focused synthetic capabilities, not acceptance of an automatic real WiFi drawing, the complete page or a live editor result. The documentation checks only retain these boundaries and test references; they do not replace the algorithm tests or the independent machine, connectivity and visual gates.

**543B–548J 其它服务支路合同**（局部座位、串联声明、面板组、紧致排布、成对支路与文字/载体资产等）的逐批原文在[历史归档](archive/draw-manual-and-index-history-2026-12.md)；仍生效的键与语义以 `core/presentationspec.py`、`engines/drawcompiler.py` 及本页 §Joint service groups 为准。

### Offline layout: the same order without a bridge (draw-offline-move)

An agent that already compiled a drawing has a `boardwise-layout-plan` and no page to read. Two existing commands took one optional `--layout` branch for exactly that input; neither is a second planner.

- `draw move-propose --layout <layout.json> --circuit <c> --presentation <p> --profiles <pr> --page-box X0,Y0,X1,Y1 --designators R1,R2 --dx 60 --dy 0 --reason "<semantic reason>" -o work.json` writes the **v2** order (`boardwise.agent-adjusted-move/2`). `--evidence` and `--layout` are a required mutually exclusive pair: an order always names what it read, and an invocation with neither, or with both, is an argparse refusal (exit 2) before anything is read. The v2 keys are the offline disclosure: `evidenceSchema: "boardwise-layout-plan"` (the real kind, never V4), `sourceKind: "offline-layout"`, `source` = the layout path, `inputHashes` = sha256 of the four files plus the canonical `X0,Y0,X1,Y1` page-box text, `identity` = five `null`s, `coverage.complete: false` with `host-page-identity`, `target-free` and `netlist-identity` named. Both live guards stay `false`; the order proves neither. The v1 `--evidence` branch writes exactly the document it always wrote.
- `edit plan --move --layout <layout.json> --work-order <work.json> --circuit <c> --presentation <p> --profiles <pr> --page-box X0,Y0,X1,Y1 -o plan.json [--json report.json]` re-checks the five hashes against the bytes it reads, then plans with the **existing** `plan_wires` / `check_target_free` / `plan_islands` / `wire_op_from` over an adapter that only projects the layout. It refuses `--designators`/`--dx`/`--dy` (the order is the only statement of semantics), refuses a v1 order, a tampered hash, a missing `-o` (the after proof binds the plan file's sha256, so a plan printed to stdout has nowhere to put it), and never opens the bridge. Output: the `move-block` plan with `source.mode: "offline-layout"`, `source.evidenceSchema: "boardwise-layout-plan"`, `source.idKind: "layout-index"` (every `primitiveId` indexes the layout, not a host canvas) and `<stem>.after.json` (`boardwise.move-after-proof/1`, real `planSha256`), verified again after it is written. Exit 2 = an input or the order cannot be read; 5 = the order or the plan is refused.
- **`edit apply` refuses every offline plan**, before `_open_cli`, by **three independent source anchors**: `source.mode=offline-layout`, `source.idKind=layout-index` or `source.evidenceSchema=boardwise-layout-plan` — any one of them alone is enough, so deleting `mode` from a plan is not a way around the refusal. Deleting **all three** is not a way around it either: every structured id the projection invents is a `layout:part:` / `layout:seg:` / `layout:label:` / `layout:flag:` id, and the gate also refuses a plan whose moves, wireOps or attachment rows carry one. Only those id fields are read — never a reason, a value or any other text — so an ordinary host plan is untouched. The plan is readable, not executable: no host page was ever read to judge its target or its netlist. This is the offline boundary; `apply` still has no offline mode.

裸 `edit plan --move`（未给 `attachment_ops` / `decisions` 显式附件决策）对线上任何非组图元附着（含 `netflag` 旗标、netlabel、其它图元，不论在端点、弯折还是 T 点）在 `plan_wires` 一律具名抛 `MoveRefused`（`non-group attachment`），不再默认原地穿旗改线以免扁平 `Line` 多段重画断网；旗标只能经显式 `keep`（原 far endpoint）或 `move-with-group`（两点直 stub）决策处理；`_point_on_runs` / `_internal_tee_points` 仍按 `.runs` 真实切边判定，不把多段扁平 `Line` 点串间的假想对角当导线。

### move-block v2: single-part re-orientation (700V–700V3A)

A move-block v1 row remains a translation: no `moveVersion` or `to.rotation` is written, and its document, preview and apply calls keep their old shape. A v2 row states `moveVersion: 2` and a target `rotation` explicitly. The work order carries the same claim as `toRotation`; it is a **LayoutPlan/file angle**, never the host API's raw angle.

The supported slice is deliberately narrow:

- exactly one unmirrored ordinary component, rotated by 0/90/180/270 degrees (modulo 360), with an optional grid translation. `(dx,dy)=(0,0)` is meaningful only when the angle changes;
- `afterInput` is mandatory, including when there is no affected attachment. The decision table may be empty only in that no-affected-attachment case. An affected attachment is `keep`, or a 700AB `move-to` for a netlabel on the wire's far endpoint with a unique 5-grid `attachmentTargets` entry. `move-with-group` and direct-pin attachments are refused; an existing junction is refused unless 700AL can uniquely re-prove it from the after wireOps;
- the live planner converts the geometry's raw host angle to a file angle before planning. Apply converts the target back through the existing `editor_pose()` pair, and the stale/already-applied/ postcondition checks compare that converted target. A v1 write never gains a `rotation` key;
- pins, body boxes and part-owned text rotate about the component origin. New pin tips and the paths already planned by the same v2 move are obstacles for later routes. `plan_wires` also rejects non-shared-endpoint tees and 180-degree collinear overlaps before returning; a node-free 90-degree crossing is not treated as a short;
- every v2 plan, even one with no attachment row, needs a verified `<stem>.after.json` before apply. The proof rechecks the whole page's pin partition, wired state, NC, text, junctions, collinear overlaps and page constraints. A proof that is missing, stale or not ok writes nothing.

Wire edge-cutting rule for local landing, patch-pin and move proofs (`addcomponent._wire_segments`, `patchpin` through-pin checks): a host flat `state.Line` with an **even point count** is drawn endpoint pairs `(p0,p1),(p2,p3)…` (zero-length pairs skipped), never consecutive cross-pair links, while an **odd point count** or a nested `Points` list reads as a continuous path. Reported `points` of each `WireSegment` stay the full reported vertex tuple for primitive identity and point-membership checks; only drawn-run consumers (`runs`) use the pair rule, matching `avoid_from_geometry` and `drawlint._wire_segments`.

The evidence is offline LayoutPlan after-proof plus fake live plan/apply (`tests/test_700v_repose.py`, `test_700v2_repose_after.py`, `test_700v3_repose_live.py` and `test_700v3a_sibling_routes.py`, with main reviews under `evidence/700v2/` and `evidence/700v3a/`). It is not a real-host, P5, native-art or visual acceptance. Mirrored parts, multi-part reorients, CBB/netflag reorients and automatic whole-page repose are not supported. A label-bearing rotation that leaves a vertical name or any other hard violation is refused, not cleaned up by deleting text.

### Declared wire paths and shared-trunk junctions (700Z / 700AB / 700AF / 700AL)

A v1 or v2 work order may state `wirePaths` beside `attachmentDecisions` + `afterInput`. Each value is an orthogonal, duplicate-free point list drawn **point for point** by `moveblock.plan_wires`; the planner never calls the router to repair a declared point. The ordinary anchors are the translated (v1) or rotated (v2) group pin and the original far endpoint (or keep anchor), and every plan still needs its recomputed after-proof.

700AB adds one attachment exception: a far-end netlabel may use `action: move-to` with a matching 5-grid `attachmentTargets` coordinate. The target is part of both the work order and the attachment row, and the after projection translates that label's anchor and box to it. Keep / move-with-group do not take a target. The legal stub-label fake-apply chain is covered; this is not permission to move a label merely to avoid a wire defect.

700AF adds two **wire-endpoint** exceptions for declared paths only, with at most one per wire:

- a branch **starts** on the strict interior vertex of exactly one non-empty same-net sibling declared path. Dependencies must be rooted, acyclic and unambiguous. `layout_after_move` derives the corresponding existing `LayoutJunction` from the affected `pointsAfter` rows, so the T is declared rather than silently joined;
- a path **ends** on the existing endpoint of exactly one unaffected non-empty same-net host wire. A touched sibling's old endpoint, a foreign endpoint, an empty net name or ambiguous candidates are refused.

These exceptions never permit two polylines to share a positive-length collinear run. Foreign tees, starts in the middle of a run, double-anchor changes and every other undeclared meeting remain refusals; node-free 90-degree crossings and shared endpoints keep their old meaning. No ChangePlan or after-input schema field was added.

700AL opens the same declared-path entry to a **v1 multi-part translation** and covers existing junction migration. A before T is not translated by coordinate guesswork: every participating wire must be affected, and exactly one after T must re-prove the same non-empty net and the same participating-wire set. Missing, ambiguous, foreign-net, mid-run or unaffected-wire-spanning candidates refuse. Unaffected junctions stay in order, the migrated T replaces the old one, and a 700AF-derived T is appended only when absent.

The minimum composite proof moves R1/R2 together with their internal wire, keeps two boundary labels, replaces one power flag, migrates one existing T and preserves one NC plus all reference/value/NC text. It runs work order → `edit plan --move` → after-proof → fake `edit apply`, with two part writes, four wire redraws and exactly one save; an after-live NC short refuses the save. `evidence/700al/after.svg` and `after.png` are diagnostic previews inspected separately, not native-host visual acceptance. This does not generalise to arbitrary junctions, multi-part rotation, automatic trunk routing or a real editor.

Focused evidence is 148 passed across `test_700af_shared_wire_junctions.py`, `test_700ab_attachment_move_to.py`, `test_700z_agent_wire_paths.py`, `test_700v3a_sibling_routes.py`, `test_700v2_repose_after.py` and `test_700s2_move_after.py`. The P5 offline after-proof (`evidence/700af/p5/result.json`) reports 32 required pins + 2 NC with partition equality, zero hard violations and a declared FB_SENSE junction at `(1005,335)`. **Shared-trunk live apply, a real host, native art and final delivery are not covered by that sentence.** The diagnostic visual verdict is recorded separately under `evidence/700af/`.

### Measured target-pose text and pin typography (700AG)

A v2 after-proof may fill a reference/value row that the **target pose** has measured but the before LayoutPlan never carried. `agentadjusted._target_text_rows` calls the existing `textmetrics.symbol_rows` with the target origin/pose and the CircuitSpec value; `layout_after_move(target_texts=...)` appends only a `(part_id, kind)` missing from before. Existing rows are not replaced, direct calls without that optional argument keep their old behaviour, and a non-v2 plan, an unmeasured pose, a missing profile or a missing circuit part contributes no text. The proof verifier recomputes those rows from the same after-input, so a stored text addition cannot be smuggled past it.

`engines.svgpreview` uses the same `textmetrics.pin_rows` as readability for a calibrated pin. A measured `pinNumber` replaces the generic `tip+(4,-3)` number; a pin measured only for its name keeps the generic number rather than losing chip text. An uncalibrated profile keeps the old SVG bytes. These are measured-box diagnostics, not a native editor export and not permission to invent an offset for another pose.

The focused suite is 178 passed, including the 700AF shared-junction and prior wirePaths/apply neighbours and the SVG preview contracts. `evidence/700ag/calibration.json` records the existing native SVGs and the offsets derived from their actual text/pin coordinates. The calibrated P5 run has no U4/R7/R8/LED_K/SEC_GND hard violation, but its whole-page proof is still refused by the two U5 text overlaps that are byte-identical before and after this local move. The independent verdict is **feedback-island visual pass with the whole-page baseline not cleared** (`evidence/700ag/independent-visual/VERDICT.md`); it is not whole-page, native-art or live acceptance.

### Moving a functional island to make direct stubs (700AH)

The existing v1 `moveblock` attachment path can translate a functional island without inventing a new router. For the measured U5 case, the agent declared `(dx,dy)=(50,15)`: LED_K / PGND / COMP use `move-with-group` on their verified one-pin, straight-stub, one-attachment shapes, while LED_A uses `keep` because its before carrier is bent and is instead redrawn with `wireRoutes: straight` to its original label anchor. The target is U5 `(655,290)`, with four 30-unit horizontal connections.

`evidence/700ah/result.json` records `reviewOk=true`, a whole-document proof recomputation, 32 required pins + 2 NC with partition equality, no hard violation, no lost text or label, and seven production refusals covering a bent move-with-group stub, a missing decision, a target on `keep`, a missing owned attachment, a mismatched keep anchor and proof/plan tampering. The U4 feedback island and SEC_GND are byte-identical. The independent verdict is **U5 visual pass, whole-page baseline rejected** (`evidence/700ah/independent-visual/VERDICT.md`): SEC_GND text crosses the right page edge and R9.1/R7.1 read as “11”. This is an offline agent-adjusted receipt, not whole-page visual, native-render or live-apply acceptance.

**548C3/C4 的页端口成员/兜底承载杆与文字修复轮**、**700H/I/J** 与 **0.6.6 多 group 装配 / part-first / `lcedaapply`** 的原文在[历史归档](archive/draw-manual-and-index-history-2026-12.md)。其中的公开能力与边界仍以本页和代码为准。

## Flag and naming rules on compiled pages (060–074)

After 057 landed pages, xianyuyijinban ruled five drawing conventions on the live renders; they are compile-time hard constraints, written up as R6–R10 in `docs/schematic-conventions.md`. The visible consequences on any compiled page:

- capacitors hang on their owning pin's physical side (input cap by the input pin, output cap by the output pin — even when the symbol duplicates the pin on the far face);
- same-role pins on opposite faces of a body join **by name** (a short stub with a flag or label each), never by a wire across the part;
- every power net carries at least one flag, flags are always vertical (0°/180°), and a wire on a flagged net carries no text name of its own;
- a flag lead never crosses a foreign net's conductor — the compiler rejects such a candidate outright and reports `layout-unsat` rather than shipping a crossing.

The apply report's `verification.nets` and the readability evidence are what prove these held; the renders under `evidence/074/` show the before/after.

## 命令面速查（与 `cli.py::DRAW_COMMANDS` 对齐）

`boardwise draw` 当前注册的 12 个顶层子命令（`islands` 含 `propose`/`apply` 两个子动作，下表分 12 行列出；第 12 个 `eprj3` 离线组含 4 个子命令，详见上文 `boardwise draw eprj3` 专节）：

| 子命令 | 作用 | 关键参数 / 边界 |
|---|---|---|
| `draw preflight` | 只读前置：核对身份、写授权、图幅、位号池 | `--layout`、`--page`；退出 0/2/4，拒绝不打印 `nextCommand` |
| `draw compile` | 离线编译 CircuitSpec + PresentationSpec → 排名候选 | `--circuit`、`--presentation`、`--profiles`、`--page-box` 或 `--preflight`、`--intent`；`ok=True` 只说明产出候选，终闸仅硬拒 5 类电气/物理/出框/锁位 kind，文字/标签项降级 notes |
| `draw plan` | 把选中候选变成受守卫的 `ChangePlan` | `--circuit`、`--presentation`、`--profiles`、`--layout <candidate|page>`、`--page`/`--new-page`、`--preflight`、`--json` |
| `draw apply` | 经授权落图、回读、核对、保存、出图 | `--layout`、`--circuit`、`--presentation`、`--profiles`、`--page`/`--new-page`、`--expect-census`、`--render`、`--json`、`--force`（仅 WARN） |
| `draw discard` | 只撤回本 plan 落下的图元 | `<plan.json|page.json>`、`--save`；一处不符整批 exit 4 零删除 |
| `draw lint` | 落图后的只读机器闸（几何闸 + 给网表时的仅网表闸） | `--page`、`--snapshot`、`--bodies`、`--netlist`、`--json`；`skipped` 不许称 clean |
| `draw propose` | 纯离线：一份 `DesignIntent` 合同 → `PresentationSpec` 草稿 | `--intent PATH`（必填）、`--circuit`、`-o/--out`、`--json`；写草稿不替 agent 决定拓扑 |
| `draw move-propose` | 从 V4 证据或离线 LayoutPlan 生成 `agent-adjusted` 工作单 | v1：`--evidence`；v2：`--layout` + `--circuit/--presentation/--profiles/--page-box`（二者互斥且必选其一）；`--designators`、`--dx/--dy`、`--reason`、`--to-rotation`、`-o` |
| `draw islands propose` | 离线为未声明器件聚类提出 `islands[]` 工作单 | `--circuit`、`--presentation`、`--profiles`、`--intent`、`-o`、`--json`、`--print`；不触编辑器、不跑 compile |
| `draw islands apply` | 读取带 `judgement[]` 的提案并通过六道闸写回 `islands[]` | `--proposal`、`--circuit`、`--presentation`、`--profiles`、`-o`、`--json`、`--out-intent`；无 judgement 拒绝，失败回退给定几何簇而非猜测 |
| `draw v4-facts` | 只读提取 `.eprj3` 的页/旗/标签/引脚事实 | `--file`、`--board`（多板必填）、`--profiles`、`-o`、`--circuit`、`--out-circuit`、`--out-evidence`、`--out-presentation`、`--out-profiles`；不猜方向、电压、总线成员或跨页连通 |
| `draw explain` | 离线只读语义查询 | `--summary`、`--net`、`--part`、`--from/--to`、`--source-id`/`--from-source-id`/`--to-source-id`、`--board`、`--json`；关系阶梯 `same-net/series/parallel/none/unknown`，`unknown` 不得改写成已连通 |

`edit`/`lint`/`pintable`/`validate` 是同级命令，不是 `draw` 的子命令。离线 plan 可读不可执行；`edit apply` 不接受离线 plan。

## 落图 SOP 与机器闸

三条命令各守一段：`draw compile` 离线产出排名候选与具名拒因（`ok=True` 只说明有合法候选）；`draw plan` 把候选变成受守卫 `ChangePlan`；`draw apply` 在授权后落图、回读、保存并出图。`draw move-propose` 写 `agent-adjusted` 工作单，`edit plan --move` 消费它；`draw lint --page` 是落图后的只读机器闸，真机快照或 `--snapshot` 捕获件都可检查。谓词以 `engines/drawlint.py` 的 `PREDICATES` 为机器源。

**轻量主链与闸口径（岳 2026-12-27）**：轻量 `agent-adjusted` 是整图初稿**唯一默认主链**（紧凑座位提案 → `draw plan --agent-proposal` → 授权 `draw apply`），`draw compile` 仅为可选草稿器；单模块 `draw compile` 只把 5 类硬 kind（`netlist-partition-mismatch`/`nc-pin-connected`/`wire-through-body`/`out-of-page`/`user-lock-violated`）当硬拒闸，文字/标签模型项进 `tolerated`/`notes` 软记录，已去文字搬线逃逸与文字框布线硬墙。不再以内部模型 `ok=True` 或 `draw lint` 文字项清零作为准落图/准交付的一票否决；以真机逐脚网表核对 + 原生 PNG 亲看紧凑无大回环为准，`draw lint` 作轻量参考。

多岛 `draw compile` 与单模块同尺：只硬拒 `GATE_HARD_KINDS` 5 类，样式软底（`soft_floor_violations`）、`feedback` 非空时的非硬项硬拒覆盖及 service 分支的非 5 硬 readability 项均不再拒图，只作 `notes` 软记录（仅针对硬冲突的非递归最多 1 轮 `flyback_feedback_block` 重试按上文口径保留）。多模块整页 `pagecompiler._gate` 同样只把合并图 5 硬 kind 及出图框/真框体重叠/keepout/器件归属事实当硬拒，其余页域与 readability 项进 `notes`；旗座 `_flag_pin_lead` 粗档走尽后按原物理尺补搜 `grid` 步进首腿与中间 jog 档（兜底半径上限 `max(flag_lead_limit, 120)`，普通档不受影响），减少密脚列旁旗座误拒。

几何闸（16 条）：`L1-text-on-wire`、`L2-text-on-text`、`L3-text-on-part`、`L4-wire-through-part`、`L5-duplicate-annotation`、`L5-wire-multiname`、`L5-wire-rail-conflict`、`L6-wire-crossing`、`L7-label-wire-clearance`、`L8-flag-orientation`、`L9-board-fill`、`L10-out-of-bounds`、`L11-part-overlap`、`L11-rail-without-flag`、`L13-non-orthogonal`、`L13-crossing-budget`；仅网表闸（3 条，只有把 `sch.netlist` 交给这一轮才跑——没给时它们的沉默不算电学一致）：`L12-two-pin-same-net`、`L12-ground-supply-pin-short`、`L12-ground-flag-absent-from-netlist`。

**S-08/S-11 的两条硬闸（589）**：`L13-non-orthogonal` 按实际 `Wire.segments` 逐子边判斜线，任一子边 x、y 同时变化即 ERROR 并点名 wire、两端坐标与 S-08；`L13-crossing-budget` 的页级 ERROR 条件是 `cluster_count > max(3, 0.02 × 段数)`，即**同时严格超过 3 处和 2%**（`max(L6_PAGE_WARN, 0.02 × segments)`），message 给出 sites、segments、2% 计算值、实际阈值与实测比例。这个下限是通用规则，不是 P24 特例：验收页 P24 实测 2 site / 27 段 = 7.41%，按纯 2% 会被判废（证据 `evidence/589/P24_s11_conflict.txt`），它只是需要下限的证据；P24 不特判，同一页到 4 处仍报。阈值常量 `S11_CROSSING_BUDGET` = 0.02 未改；旧的 `L6-wire-crossing` 页级 WARN 与逐簇 WARN/INFO 原样保留。

**`draw lint --snapshot` 的输入口径（593）**：`sch.geometry` 形状的 JSON 必须根是对象、`components/wires/pins/netlabels` 是列表、`bboxes/meta` 是对象、图元 entry/state 是对象、坐标有限且至少有一个可检图元，否则 exit 2 具名拒绝。`--bodies` 接受 `{"bboxes": {id: box}}` 与裸映射，坏盒具名 `ValueError` → exit 2。没给 `--netlist` 时 L12 三项、测量盒未覆盖全部 part 时 `L11-part-overlap` 记入 `skipped`，stdout 不再称 clean，`--json` 增 `skipped` 与 `bodies{provided,count,measured,parts}`。

**074 旗引线不得穿越别网导体**（岳裁）：候选引线的每个子线段与别网导体做严格内部相交（共享端点、T 接、共线重叠不算），只硬化旗引线/stub 段；梯子穷尽回报 `layout-unsat` 及哪段穿哪条导体，不静默产出穿越图、不假 junction。**普通信号布线穿越不硬化**（crossings 仍是软指标）：**175/B-1** 把 `router.CROSS_COST` 从 2.0 提到 120 步（600 单位）作为价格，仍是有限价，避免把拥挤页变成 `NET_UNROUTABLE`。

**053W / 053Z 的 native 文字与旗标净空**：`flag-body-on-wire` 按实测旗标外形测净距（`FLAG_BODY_CLEARANCE = 5.0`），同网主干穿过也报；`native-label-off-carrier` 要求 native 名字住在自己的载体旁（`NATIVE_LABEL_CARRIER_LIMIT = 10`），只对 `textPlacement: native-attr` 启用；无合法位置是具名拒绝，不回落压线、不删旗标、不清 net。未写该键的旧规格逐字节不变。`053X` 起页间标签也写 `textMode: native`。轻量化后上述 `native-label-off-carrier` 等模型项在单模块 `draw compile` 终闸归入非硬拒 notes，不再超帽连坐拒图。

**`draw apply` 的 `attributeMoves` 局部失败容错（现行口径，取代旧 053R「属性移动失败即 exit 3 `attribute_move_failed` 整页中止且不保存」）**：`attributeMoves` 的位置落点统一按宿主行左下角锚点契约写——器件 `reference`/`value` 写移动后文字框左下角；`textPlacement: native-attr` 下 wire `net` 可见标签 `Name` 写预留行框（`native_stub_rows`/`native_carrier_rows`/`label.bbox`）左下角 `(row[0], row[1])` 并显式 `alignMode=LEFT_BOTTOM(3)`（`align_mode=3`），与 `textmetrics.host_row_box` 和器件行左下角约定一致（隐藏标签 `moveVersion=2` 只写 `valueVisible=false`，不写坐标与 `alignMode`）；非地旗 `net` 用 `owner_kind="flag"`（JSON `owner:{"kind":"flag","index":N}`）、`moveVersion=1` 写水平行盒左下角并显式 `rotation=0, alignMode=3`（`rotation`/`alignMode` 随 `to_fields()` 透传给 `sch.move_attribute`，读属性带 `pageUuid`+`parentPrimitiveId` 过滤；旗父级优先取放置回执 `primitiveId`/`uuid`，缺失时按本页 `netflag` 组件 `(x, y)` 精确唯一匹配，预检判重同尺）。非空 `attributeMoves` 仍在写前做能力检查（宿主缺 `sch_PrimitiveAttribute.modify` 或 `valueVisible` 读口时仍在器件写入前 exit 4 具名拒写，不变）。移动阶段逐条独立执行：父级 id 缺失、候选缺失/多候选、移动无答复或回读/字段不符只记该条 `attributeMoves.moves[i].applied=false` 并继续尝试剩余移动项（候选不明仍不猜、不挑第一枚，无回退折线）。有未归位项时 `attributeMoves.applied` 如实为 `false`，并写 `attributeMoves.problems`（原文问题列表）、顶层 `attributeMoveWarnings`（未归位条数），在 `notes` 与 `final` 披露。只要第 9 步 live 网表 + 画布几何双路 postcondition、范围/findings 闸（ERROR 或未 `--force` 的 WARN）与保存本身通过，即使存在未归位属性文字也返回 `exitCode 0` / `outcome: "applied"` 并输出原生渲染 PNG；反之，若电气验证不一致（exit 3 `verification_disagrees` / `readback_unavailable`）、范围或 findings 拦截（exit 2）、保存被拒或未知（exit 2 `save_refused` / exit 3 `save_unknown`），仍保持原非零退出码且不保存，绝不因属性容错变绿。`place_wire` 未返回 uuid 的线其 wire 移动项因父级不可定位记未归位（不猜 id），不影响电气腿核对；`place_wire` 超时/断连（`unknown`）仍在拉线段停止续写并 exit 3 `wire_write_unknown`。无 `attributeMoves` 的 plan 报告字段、调用序与退出码完全不变。

更早的 053R/S/T/U/V 历史批次流水与其余实测读数（含 715–717）在[历史归档](archive/draw-manual-and-index-history-2026-12.md)（归档中的旧 053R 失败即中止不保存说法已被上段现行口径取代）；现行字段以 `core/changeplan.py` 与 `draw apply` 合同为准。
