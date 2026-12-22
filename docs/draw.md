# Drawing with boardwise (`boardwise draw`)

第一次用 Agent 画原理图，可从[绘制快速入门](draw-agent-quickstart.md)开始。里面有实测符号、原框离线编译、真机落图的命令，以及拒绝时如何定位器件和导线。

Two flows share this command family:

- **The drawing compiler (053–074, the main line).** You state circuit intent —
  a `CircuitSpec` (what the circuit is) plus a `PresentationSpec` (how a human
  should read it) — and `draw compile` turns it into ranked `LayoutPlan`s
  offline, behind an independent readability gate; `draw plan` / `draw apply`
  land one into the open editor, and `draw discard` takes it back off.
  Grammars today (seven, in `grammar.NAMES` order): voltage divider, RC low-pass, LDO, power entry, IC periphery, flyback, mixed island.; several modules compose
  onto one page. See **The compiled page** below and `docs/architecture.md`;
  the drawing rules it enforces are `docs/schematic-conventions.md` R6–R10.
- **The golden replay (006/006b, this document's original flow).** Redraws a
  golden board — currently the CH340 USB-UART schematic — on a **blank page of
  the open EasyEDA Pro project**, and diffs what the editor actually
  understood against the golden netlist, pin by pin. Zero differences is the
  definition of "drawn correctly"; since 006b the drawing also has to be
  *readable*, which is why the layout is replayed rather than solved.

This page is the operator manual: what the flow does, what must be measured on
the machine before it can be trusted, and the step-by-step verification
checklist. Protocol details of the actions live in `docs/bridge.md` (the
catalogue is also rendered by `boardwise bridge --help`).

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

此图用于检查源记录，线宽、配色和字体取本地预览样式。它不提供宿主实测证据，不能用来替代 `NativeSymbolArt`、连通性检查或成图验收。复核方法见 [712A](../evidence/712a/REPORT.md)。

## Standalone page preview

核对独立保存的 `.esch2` 时，可把整页画到原图框坐标中。此入口沿用上面的符号绘制函数，保留原始放置、导线折点和可见文字位置。只有在至少三条线段共享显式端点时才画接点，单纯交叉不画点。

```python
from pathlib import Path
from boardwise.engines.svgpreview import render_schematic_svg

svg = render_schematic_svg(Path("page.esch2"))
with Path("page-preview.svg").open("x", encoding="utf-8") as output:
    output.write(svg)
```

需要显式的图框宽高和可解析的单单元符号。缺图、单元不明确或导线读取不完整会报错。页内注释支持矩形和文字，器件属性显示可见的位号、名称和全局网名。标题栏表格、分区标识及编辑器的精确字形和样式仍需对照原图。此入口只读，不会重新布线或校验电气连通。参考页的逐脚检查及同尺度对照见 [712B](../evidence/712b/REPORT.md)。

## Preflight: the one default chain (700AI)

A drawing lands through this chain, in this order; each step refuses rather than
guessing:

```
profile → boardwise draw preflight → draw compile → draw plan → draw apply
        → readback → render → draw lint
```

`boardwise draw preflight` is the **read-only entry point**, and it must run
before `draw compile` whenever the drawing is bound to a live page. It reads the
daemon/window identity and versions, the current process's write authorisation
for the focused project, the page identity (or scans the focused schematic when
`--page` is absent: 0 provably empty pages = creation is allowed but the sheet is
still unknown; 1 = reuse it and bind; more = a named ambiguity, never a guess),
the page's **real** `Width`/`Height` through `sys.get_document_source` +
`parsers.schematic.sheet_attrs_from_text`, the title-block keep-outs through
`pageframe.title_block_from_sheet_attrs`, the **project-level** designator pool
(`addcomponent.designator_pool` over the live export), and — with `--layout` —
that the saved document is a `LayoutPlan`/`PageLayoutPlan`, that a page
document's `pageBox` matches the live sheet, and that its parts still allocate
(`--keep-names` collisions refuse by name).

**The page size is measured, never assumed.** A page that states no usable
`Width`/`Height` is refused (`page-size-unreadable`, exit 4); there is no A4
fallback. An A3 drawing on an A4 page is exactly the accident this step exists
to stop, and a page document whose declared `pageBox` disagrees with the live
page is `page-size-mismatch`, naming both boxes.

Pass the same report to both `draw compile --preflight <PREFLIGHT.json>` and
`draw plan --preflight <PREFLIGHT.json>` (700AJ). The reader accepts only
`boardwise.draw-preflight/1` with `ok=true`, a page UUID and a valid pageBox;
a refused report, missing sheet, disagreeing manual `--page-box`, or a report
about another page is a refusal, never an A4 default. Compilation records the
report path, page UUID and SHA-256. A live plan re-reads the target page before
compiling or building and refuses `page-size-mismatch` /
`page-size-evidence-page-mismatch` before writing a plan. Apply reads the sheet
again: `landing_sheet_unreadable` is zero-write even when `--page-box` was given,
and a manual box that contradicts the readable page is
`landing_sheet_declaration_mismatch`. An explicit `--page-box` without preflight
remains an **offline diagnostic** route, not proof of a live page's sheet.

Exit 0 only when every check passed; then `nextCommand` is the `draw compile`
command with `--preflight <PREFLIGHT.json>` and the measured, agreeing
`--page-box`. Exit 2 = the live environment or an input could not be read
(daemon, connector, window, page source, project export, layout). Exit 4 = the
checks ran and refused (identity, write authorisation, page identity/blank-page
choice, sheet size, designators). A refused run never prints a `nextCommand`,
and nothing is compiled, planned, applied or written.
The write-authorisation check states the **CLI process's** policy only; the
daemon reads `BOARDWISE_WRITE_PROJECTS` once at startup and no read action
exposes its copy, so `draw apply` remains the final write guard.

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

**The placement gate (revision 4).** The replay copies the golden's wire
endpoints on the assumption that the library resolves to *the same symbol*. In
round 4 it did not — a 0402 became a 0603, a 470 Ω part became a 1 kΩ one, and
USB1's pins were renumbered — and every replayed endpoint missed its pin, so
the whole page was 51 differences with no drawing error behind them. Since
0.3.8 the flow therefore reads the page back **after placement and before any
wire**, maps each part's pins to the golden's (by number, else by **name** —
`core/verify.py`), and:

* **refuses to draw** when a part cannot be mapped (fail fast: a broken page
  costs nothing but a refusal);
* **remaps the comparison** for a part whose numbering drifted with the library
  (`compare_models(..., pin_maps=...)`), so a renumbered part is compared
  pin-for-pin instead of reporting every pin as a difference;
* **continues unverified** when the netlist export returns nothing — *not
  knowing* is deliberately kept distinct from *knowing it is broken*.

**Honest limit.** There is no API that returns a *placed* symbol's pin
geometry (`sch_PrimitivePin.getAll()` is empty on a schematic page, a
component's `Symbol` state is an empty object, `lib_Symbol.get` is metadata
only, and the geometry dump's `pins` is empty). Endpoints are therefore still
replayed at the **golden** pin tip: exactly right when a redraw kept the pad
positions (only the numbering moved), and caught by the gate when the mapping
cannot be built at all. See `tasks/006b-schematic-readability.md` §I-3.

**The decision that fixed 006.** The 006 solver's output was judged
"completely unusable" (wires crossing parts, no zoning, off the frame). The
answer was not a better solver: the golden `.epro2` already holds a human's
placement — every COMPONENT's `x/y/rotation/mirror`, every WIRE's segments,
every visible net-label anchor — so the default plan **copies it** onto the new
page, inheriting zoning, orientation and spacing. The generic solver in
`engines/layout.py` stays as the fallback for boards with no reference
geometry, and `boardwise draw --solver` forces it.

## Coordinate contract (rewritten by task 010c, 2026-09-18)

| Space | Convention |
|---|---|
| editor canvas | **y up**, x right — measured by a two-marker test, GUI-confirmed |
| `.epru` page as stored | **y down** — measured: `stored_y = -canvas_y` on 35 of 42 parts |
| our file space = canvas | **y up**, x right |

**One negation, at one boundary.** The parser negates the stored y as it hands its
result over (`parsers/schematic.py::_page_y` / `_page_box`); everything past that
point — replay, layout, the candidate builders, the plan — is canvas space and
negates nothing. The earlier revision of this table had the canvas and the file
labels the wrong way round, which is what made hand-authored geometry come out
vertically mirrored while the golden replay stayed self-consistent (two
negations cancelling). `engines/generate.py::canvas_pin_offsets` survives as the
named checkpoint for that boundary and is now an identity.

Pin offsets rotate **counter-clockwise** — the file's own convention, restored in
`core/geometry.py::transform_point` — and then mirror across the vertical axis;
the instance origin is added last. (The **order** of those two is a measurement
too, not a formality: 189A2 pinned it against a real board's wire endpoints and
corrected `transform_point`, which had been mirroring first. 0°/180° cannot tell
the two apart, which is why only a mirrored 90°/270° part could expose it.) Note that the *editor API* turns clockwise, so
`engines/draw.py::_editor_rotation` negates the angle when it hands it over: the
file's angle and the API's angle are opposite, and the two ends of that pair must
be changed together (010c's appendix B moved one and broke the golden). The page
offset is snapped to a 5-unit lattice so pin tips keep the grid the wire endpoints
share.

A replay is therefore byte-exact apart from one integer page translation — and
the self-check proves it: a replayed part's rotated pin tip must land on a
replayed wire (`test_replay.py::test_every_replayed_pin_tip_lands_on_its_own_wire`).

## The sheet frame is measured, never assumed

- **Frame**: the focused page's sheet primitive bbox, via `getPrimitivesBBox`
  (the sheet's `getState_*` fields carry an anchor, not an extent, so
  `Width`/`Height` would have to be *trusted* from the file — they are used only
  as a provenance-tagged fallback, and when neither is available the replay
  **refuses** instead of inventing an A4).
- **Title block**: carved from that bbox by the A-series-landscape ratio the
  reference implementation also uses (0.6 x 0.24, bottom-right), cross-checked
  against a rendered page. It is a *keep-out*, and it is deliberately
  conservative (larger than the real block).
- **Offset**: centred in the drawable area, then shifted left/above the title
  block if centring would land on it, then clamped inside the frame. Every
  deviation is a `note` in the gate output — a silent clamp is a lie about what
  the picture will look like.

## Names: labels for signals, flags for rails

xianyuyijinban's rule: **signal nets are named with net labels; I/O ports are banned**
(`sch.place_netport` stays in the catalogue for the solver's last resort, but
the replay never emits one). Power/ground rails keep the standard flag drawing.

**岳 2026-11-16 重申：打了旗标就不要再打网络标签。** 有电源/地旗标陈述的导线不再显示
同名 `NET` 标签；旗标自己的名字保留，跨岛信号仍保留必要的可见标签。既有 `draw apply`
已经只给信号标签载体传 `net`，由实际相连的旗标给电源/地命名；不要绕过此策略给全部导线
强行加名字。P47 人工 LCD 样例去掉了全部 3V3/GND 导线标签，10 脚/7 网保持一致，见
`evidence/548P97/human-reference-summary.json`。

P47 同时示范了 LCD 局部的功能关系：去耦与 VCC 同行，去耦回地与紧邻的 J1.2 共用本地地旗，
J1.7 单独就近落地，五个跨岛信号用等长有名短桩。样例中的 55 单位去耦正端至 VCC 路径、
100 单位信号桩和 95×35 器件原点跨度只作测量依据，不写成通用硬阈值，也不复刻绝对坐标。

`sch.place_netlabel` is **timeout-bounded and self-reporting**:

- the call races an 8 s deadline (`timeoutMs` may shorten it, 200..30000 ms);
- when it does not settle, the handler **reads the attribute list back** before
  failing, and says in the error whether a `NET` attribute for that name
  appeared anyway. The reference lesson: a timed-out call may well have created
  the marker, and a blind retry stacks duplicates;
- the result or the error always carries `elapsedMs` and `landedAnyway`.

**Measured 2026-09-14 on 3.2.186.b52e3e87** (see
`tasks/006b-netlabel-finding.md`): the call hung for 6963 ms against a 6000 ms
bound and **nothing landed** (`landedAnyway: false`, `matches: 0`). The cause is
in the type package, not the host: `createNetLabel` is documented **"ADD since
EDA v4"** and this host is the v3.2 line — so it is not flaky here, it is a call
that can never settle. The timeout is what turns that into a reportable failure
instead of a dead action slot.

The type package has **no path for a *connectivity-bearing* signal-net name**:
`createNetFlag` accepts only `Power / Ground / AnalogGround / ProtectGround`, and
`sch_PrimitiveNetLabel` is not a namespace on this host. The only visible form
the package offers is `sch_PrimitiveText` — a decoration with no connectivity.

## Naming strategies (006b revision 3; default changed by 134, 2026-10-08)

xianyuyijinban's rule is fixed: **signal nets are named with a visible label, never an
I/O port**; power and ground keep their flags. What varies is *how* the visible
name is realised, and — since 134 — *whether* one is placed at all.

**Why this stopped being a cosmetic choice.** In EasyEDA Pro a net label is
equivalent to a network port: drawing one **creates an electrical connection**.
So labelling every signal net was not "a bit busy", it was burying implicit
connections all over the page *and* masking routing mistakes. An engineer's
complaint that the AI-drawn flyback came back as a screenful of network
identifiers smeared over parts and wires is precisely this.

| Strategy | Wire carries the net? | Signal name primitive | Status |
|---|---|---|---|
| `wire` | yes (`WireStep.net`) | none | **verified** — measured 2026-09-14: the editor's netlister honours the wire's own net attribute (3 resistors + a wire tagged `PROBE_WIRE_NET` → `R1.2/R2.2/R3.1 → PROBE_WIRE_NET` in `getNetlistFile`) |
| `auto` | yes (`WireStep.net`) | only on long or cross-page nets | **default** (134) — see below |
| `text` | yes | `sch.place_text` (`sch_PrimitiveText`), one per signal net | was the 006b default; visible but decorative, and every report line says so |
| `label` | yes | `sch.place_netlabel` (`createNetLabel`) | **dormant** — documented *v4*, never settles on 3.2.186; kept behind its timeout |
| `none` | no | none | for a bare-connectivity run |

### `auto`: a name only where a name is the only way to read the net

A signal net is named on either of two grounds (岳裁 2026-10-08，长距离/跨页才打):

1. **long distance** — its routed wire runs past `LONG_NET_LABEL_UNITS`
   (1500 canvas units ≈ 38 mm at 1 unit = 1 mil). The threshold answers *how
   far can a reader follow a net*, not how tidy the page looks: past roughly a
   third of an A4 landscape sheet a net has to be traced, and tracing is what a
   name saves. It is a **house rule pending confirmation of the exact number** —
   one named constant in `engines/generate.py`, so moving it moves the policy
   for every page at once. Measured on the CH340G golden board the longest
   signal net runs 1395 units, i.e. *just under* the threshold, so that page
   now carries rail flags only.
2. **cross page** — the net's members sit on more than one sheet
   (`DesignModel.unproven_nets`; an empty page tuple counts too, because it
   means "seen twice, page ids unavailable" — issue #19).

Everything else is read off its wires, as a schematic is meant to be read. The
**wire still carries the net name** under `auto`: the ruling removes the visible
decoration, never the electrical name (measured 2026-09-14 — the editor's own
netlister reads the wire's net attribute).

### Where a placed label is allowed to land

Every label that *is* placed goes through `layout.clear_label_point`, which
walks the on-wire candidates of *that* net — never off it, because a name off
its wire is a floating marker rather than a name — and scores each by the
clearance its predicted text box has from every foreign component box, every
foreign wire, and every name already placed. When nothing along the route
clears the bar, the plan records that in `notes` instead of dropping a label
somewhere it reads as a smudge: a nameless net is legible, an unreadable one is
worse than either.

**Power/ground flags go through the same search, and that is 173/A's fix.** The
sentence above used to be true of signal names only: under `auto` a rail's flag
was pinned to the router's own candidate (`route.attach`) without the search
ever looking at it, and 163a/E3 caught the consequence on the golden page — the
`+5V` flag's anchor sat on another net's wire, 5 units from the electrical
anchor, which is the `LABEL_ON_FOREIGN_WIRE` reading (a short to a reader). The
two are one search now, with one difference in the bar: a signal name may refuse
a placement the search cannot clear (`LABEL_CLEARANCE`, 20 units — a
readability preference), while a rail's flag is *the* naming of that net, so it
is placed at the cleanest point the search finds under `margin=0.0` — it may
never land on a foreign wire, a body, or another name, but it is never dropped
in exchange for a preference (`naming_steps_for` in `engines/generate.py` is the
whole of that policy).

`boardwise draw --naming <strategy>` and `boardwise lint --naming <strategy>`
select it; an unknown value falls back to the default **and the fallback is
reported**, never silent. The gate printout and the acceptance report both name
the strategy, and any strategy that draws a text name carries an explicit
"(decorative, NOT native net labels)" disclaimer.

The golden replay lints clean (**0 violations**) under all five strategies. That
is a deliberate invariant, not a coincidence: the human's wire ends where the
human's label sits, so the validator's legal terminals include the golden
page's flag / label anchors regardless of whether the current strategy draws a
name there. Deriving them from the plan's naming steps alone made the two
strategies that draw no name report ten phantom `ENDPOINT_NOT_TERMINAL` rows.
On the replay path `auto` decides **whether** a golden label is drawn; the
human's own anchor still decides **where**, because a replay that moved the
human's labels would not be a replay.

## Two design sources (008a added the second)

| Source | Flag | The design comes from | The diff answers |
|---|---|---|---|
| golden replay | `--from <golden.epro2>` | the golden page's own layout (006b) | "did we draw what the golden has?" |
| **assembly** | `--spec <board spec>` | block templates + a spec (`docs/blocks.md`) | "did we draw what the **specification** says?" |

With `--spec` the spec first passes the **product validation gates**
(009-M0 P0, `docs/validate_spec.md`: sources, levels, power tree, and pin
budget when a table is given) before anything is assembled — a refused spec
draws nothing, the bridge is never opened, and the report's `spec sha256:`
prefix binds the verdict to the exact bytes that were checked (nothing is
cached; an edited spec is re-judged on the next run).

With `--spec`, `--golden` turns on the **double check** that runs before a
single bridge call: `compare` the assembled spec netlist against the golden
(fixture plus its correction sidecar). A mismatch aborts the run, so a wrong
specification cannot mutate a project. `boardwise lint --spec …` and
`boardwise compare --spec …` are the same two checks without an editor.

`compare` applies a corrections sidecar **only when `--overrides` names one**
(its task-005 contract is a raw file-against-file comparison); `draw` keeps
defaulting to the sidecar beside the fixture, as it always has.

## A candidate symbol book stays behind explicit gates

`blocklib/symbols/` holds the managed, checked-in symbol library that 038Q4/Q5/Q7
measured and 038Q9 completed: **nineteen profiles, one per unique `deviceUuid`
the module catalog declares** (Q4/Q5/Q7 admitted six, Q9 the remaining thirteen;
the two SY8089 identities stay two entries because the catalog declares two
device uuids behind the shared part number). `profiles.json` is a plain
`{"profiles": [...]}` document that `engines.drawapply.load_library` reads like
any other library, and `index.json` is the identity, binding and hash ledger
beside it (`symbolRef`, catalog `deviceUuid`/`lcsc`/`mpn`, archive and geometry
hashes, where each one came from). `tools/check_symbol_book.py` verifies both
against `blocklib/modules/catalog.json`, including every bound part's `symbolRef`
against the book's device binding, with no `outputs/` and no editor. The book and
module JSON are pinned to LF in `.gitattributes`, so their byte hashes survive a
Windows fresh clone. **Every profile remains a candidate**
(`notForDrawCompile=true`): Q10/Q12 let a module opt into identity binding through
module-import, so its catalog and CircuitSpec carry the book's real `symbolRef`;
that does not promote the module or the book for drawing. Q11/Q13 used the profiles
only in explicitly offline compile pilots and preserved their machine-versus-visual
evidence; all CBB drawing follow-up is paused, with no plan/apply or production
promotion. `tests/test_038q8_symbol_book.py` is the book's receipt, and 038Q9's
`outputs/review/038q9/book-admission.json` records what the thirteen brought:
feet, repeated pin numbers, shared tips, and the body facts the reader does not
expose (shape, text, pin length — recorded as absent, never guessed).

`evidence[]` is provenance, not a fixed shape. The six older admissions carry an
`acceptance` record; the thirteen Q9 admissions carry three (profile, archive,
device response) because Q9 wrote no ACCEPTANCE document, and a record that was
never written is left out rather than pointed at a path that does not exist.

Two readings of the ledger that look like discrepancies and are not. A binding's
optional `catalogFootprint` copies the catalog's **own** footprint label
(`C0402`, `SOT-223-3`) so drift is compared exactly; it is never mixed with the
device response's `supplierFootprint` family name (`0402`, `SOT-223`), a
different vocabulary. And `profileSha256` is the profile object's hash after
LF-normalisation (`json.dumps(..., indent=2) + "\n"` on the object as stored),
so a profile file that was written with CRLF has a different *file* sha256 than
its normalised object hash — AMS1117 is exactly that case
(`e85c8b64…` file vs `6b6cf8fc…` object); the content is identical, the line
endings are not.

## The acceptance image is a document render

`export.render` calls `sch_ManufactureData.getExportDocumentFile(fileName,
fileType, typeParams, object)` — a *document* render. `export.screenshot`
(`getCurrentRenderedAreaImage`) returns **cached frames** on this host (the
reference measured two byte-identical captures across different board states),
so it stays available as a diagnostic of the viewport and is never evidence.
`format: png|svg|pdf` (default png) selects the render type — svg is the
vector, zoomable option — and `scope: page|selection|project` (default page)
selects what is rendered; `scope: 'selection'` requires `ids` and selects the
primitives first. A multi-page project can come back as a zip; the action
reports `format: 'zip'` rather than saving an archive with a `.png` name.

**Ported 2026-09-18** from the reference's live-verified `schematicExportImage`
(reference issue #166). Before that, this action targeted `getPngFile`, which
answers `NOT_IMPLEMENTED` on this host even though the package marks it *added
in v3.2.183* and the host reports 3.2.186. One trap the type package cannot
warn about: the `object` argument must be the literal strings `'Current
Page' | 'Current Page Selected Items' | 'Project'` — the values the `.d.ts`
declares make the host promise never settle (a stuck 1% toast), which is why
the connector races the call against a 30 s deadline and its timeout error
says to reload the document to clear the toast.

## Offline lint (self-produced detail)

`boardwise lint --from <golden.epro2> [--plan replay|solver] [--json]` runs the
whole plan — layout, routing, naming — with **no bridge and no editor**, and
prints one row per violation plus a tally:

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

`LABEL_ON_FOREIGN_WIRE` has **two paths, one ruler** (168). The solver / terminal
check (`layout.annotation_anchor_violations`) keeps it **blocking**: a generated
page is ours to fix, so a name pressed on a stranger's wire must not be drawn. The
**replay** path measures the same defect on the **glyph boxes the replayed page
really draws** (`layout.annotation_foreign_wire_contacts`), but a replayed page is
the human's own, so there it is an **INFO observation** written into
`plan.notes` ("INFO (observation, not a refusal) — [LABEL_ON_FOREIGN_WIRE] …") and
printed by `boardwise lint` / `draw plan`. It is deliberately *not* an entry in
`plan.violations`: that list is the gate, and an observation must not be in it.

`boardwise draw` runs the same lint as part of its self-check and **refuses to
execute** when anything fails — the whole point is that the burden of proof
moved from the reviewer's eyes to the generator.

Parts are bounded by their **measured drawn geometry** (`collect_symbol_bodies`:
the symbol's `RECT`/`POLY`/`CIRCLE` records), not by their pin extents. This is
not cosmetic: with a pin-extent box inflated by 20 units, the human's own
decoupling capacitors register as 19 overlapping pairs, and the wires reaching
their IC register as 25 crossings. With the drawn extent and zero pad, the
human's board lints clean — which is the calibration that makes the lint
trustworthy at all.

## Machine probe (006b additions)

Prerequisites: connector **0.4.2** sideloaded, daemon restarted (the action
catalogue grew — a stale daemon answers `UNKNOWN_ACTION`), editor open on the
project to draw into.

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

1. **`compare` per-pin: 0 differences** — the existing 005 referee, printed by
   the draw report (`no differences — designs match`).
2. **Self-produced lint: 0 violations** — printed before and after the run;
   `boardwise lint` reproduces it offline.
3. **xianyuyijinban reads the `export.render` image** and judges it readable — the
   human gate the solver failed. The viewport screenshot is not evidence.

Verification steps:

1. Stop anything on 61190 that is not the current daemon (`netstat -ano |
   grep 61190`), then `boardwise bridge start`.
2. Sideload connector **0.4.2**, restart the editor, open the **test** project,
   `boardwise bridge status` must say `connector: connected`.
3. `boardwise lint --from tests/fixtures/ch340_golden.epro2` → `0 violations`.
   (Offline, no editor — do this first.) Repeat for
   `--naming auto|wire|text|label|none`: all five must be 0, because the
   human's geometry does not depend on our naming policy.
   **Task 008a adds the assembled path**, also offline:
   `boardwise lint --spec blocklib/specs/ch340g_usb_uart.json` → 0 violations,
   and `boardwise compare --spec blocklib/specs/ch340g_usb_uart.json --golden
   tests/fixtures/ch340_golden.epro2 --overrides
   tests/fixtures/ch340_golden.overrides.json` → `no differences`.
4. Create a fresh page **after asking xianyuyijinban** (new rule: never create a page
   unprompted), then `boardwise draw --from tests/fixtures/ch340_golden.epro2
   --render out.png` (default `auto` strategy — signal nets are named only
   when long or cross-page) — or, for the 008a acceptance,
   `boardwise draw --spec blocklib/specs/ch340g_usb_uart.json --golden
   tests/fixtures/ch340_golden.epro2 --render out.png`. Do **not** draw into
   P1 — the
   probes above left primitives on it. Read the gate output: plan source
   `golden replay`, the measured frame, the offset note, 17 placements with
   their rotations, the naming line, 45 wires.
   In `--spec` mode the report opens with the assembly (each block, where it
   went, every port and connection) and with the double check's verdict.
   If the netlist export fails and the flow falls back to geometry, the report
   prints a **page census** (`page census (netlist failed): <type>=<n>, …`) —
   that is what tells "a net-port poisoned the exporter" apart from "our parser
   is wrong". Report the census; do not guess.
5. The report prints the candidate source, the **placement check** line, failed
   actions, then the per-pin diff. Read the placement check first:

   ```
   placement check: 17 parts, 0 drifted with the library version, 0 unmappable
   ```

   `0 unmappable` is the pass mark — anything else means the flow **stopped
   before drawing a single wire** and printed why (`✗ unmappable parts …`).
   A non-zero **drifted** count is not a failure: it means the library redrew
   those symbols, the diff is being compared by pin name, and the wire
   endpoints stay at the golden pin tips (see the honest limit above).
   If the netlist export failed and the flow fell back to geometry, the report
   prints a **page census** (`page census (netlist failed): <type>=<n>, …`) —
   that is what tells "a net-port poisoned the exporter" apart from "our parser
   is wrong". Report the census; do not guess.
6. The diff below it: **0 differences** is the pass mark.
7. Open `out.png` and read it as a schematic: zoning inherited from the golden,
   wires orthogonal, every rail flagged, every signal name on its wire. The
   `text` strategy's names are decorative — if the readability gate rejects
   disguised text, flip to `--naming wire` and re-run: zero rework, the wire
   already carries the net.

### Baseline: a fingerprint is not a quality reference (548O ruling, 2026-11-14)

A `geometry_sha256` recorded in `evidence/` is a **fingerprint**. It proves the
drawing did not move — nothing more. It never proves the drawing is readable, and
it must never be reported as a gate: "the geometry is byte-identical" is a note,
is not a pass.

The only quality baseline is **a page a human accepted**. Until one exists this
line has no quality baseline and must say so. The current reference is 岳's
hand-drawn P44 (`evidence/548J/wifi-canvas/agent-adjusted/P44-render.svg`, with
the corresponding `.png` and `RULES.md`): a human reference, not an automatic
delivery.

**Retired — do not reintroduce.** `8802d317cfae…` was 548L's own candidate for
the calibrated WiFi page. 548M carried it as "默认页逐字节不变", 548N2 and 548O
repeated it, and three batches read that as a pass. It is the fingerprint of a
drawing the visual gate had already rejected, and the spec behind it is not a
defaults page either: it carries `stubLaneReserve: true` (the switch-off page is
`81557467…`). Both are fingerprints; neither is a reference.

Rules that follow:

1. A byte pin is allowed **only** over a synthetic unit-test fixture, and only to
   prove "this feature is off by default" — never over a page whose readability
   is still open.
2. A batch that touches the page reports the three gates separately; a
   fingerprint may appear in the machine-gate line as a note, never as the
   reason the gate passed.
3. A rejected geometry stays in `evidence/` with its rejection reason; repetition
   never promotes it to a reference.

岳's 2026-11-14 correction is explicit: **以 P44 样例为准，按功能关系修正机械指标**.
The former universal body-to-host distance of 30–65 and minimum origin y-span
of 60 reject P44 itself and are retired. Distances and origin spans are
diagnostics, not universal acceptance thresholds. The archived editor readback
measures R17→RST **50**, R16→EN **95**, R18→IO0 **70**, C25→VCC **205**, and
C26→VCC **165**; the component-origin span is **265 × 25**
(`evidence/548P2/reference-metrics.json`). These values describe P44; they do not
become new thresholds or coordinates to replay.

The P1–P4 checklist now records functional relationships and their evidence:

| # | P44 property | How it is read | Reference / rejected-candidate evidence |
|---|---|---|---|
| P1 | functional host-pin groups: pull-ups follow the actual pin side and pin order; the decoupling pair remains one functional group | inspect host paths, shared terminal alignment and branch membership; body-origin → host-pin distances are diagnostic only | P44: 50 / 95 / 70 / 205 / 165; a distant local decoupling group is not rejected by distance alone |
| P2 | local flags follow functional groups: right pull-ups share VCC, left boot pull-up is independent, the decoupling pair shares VCC/GND, host GND is local | inspect connected flag clusters and member pins, with no full-page bus | flag counts alone cannot prove that the right pins share a cluster |
| P3 | no gratuitous detours, host-body crossings, foreign-net crossings or hidden connection destinations; open TX/RX have visible equal outward stubs | inspect actual wire paths, obstacles and visible names; necessary obstacle avoidance is not a gratuitous detour | 548M `ESP_RST`: drawn path 420 versus direct Manhattan 240; the unnecessary detour remains a rejection |
| P4 | functional subgroup relationships and consistent alignment make the island readable | inspect same-group orientation, terminal rows and reading order; component-origin spans are diagnostic only | P44: 265 × 25; 548M: 370 × 45. Neither span alone establishes readability |

Report the four checks separately, including diagnostic distances/spans and the
actual path or grouping evidence. None replaces reading the render; numerical
agreement alone is not a visual pass. A rejected candidate remains rejected
until its functional and visual defects are resolved.

#### Delivery status: a compile's `ok` is not an acceptance (592, hole568 D-6)

A successful `draw compile` states two different facts and never merges them.
The payload's `ok` and the exit code keep their meaning: legal candidates were
produced. The `delivery` object answers the other question — was the drawing
*accepted* — and until a person has read the render it is
`ok: false, status: "unverified", visualReview: "required"`, with `route` taken
from the plan itself (590), so the compiler's drawing stays distinguishable from
a replay or a hand adjustment. No code path may flip that status to a pass; a
pass needs a human reference, and none exists for a fresh candidate.

`delivery.p44` carries the four checks of the table above, each with its own
`status: "unverified"`, and `delivery.missing` lists none of them:

- **P1** lists the plan's part/segment/label/flag counts together with
  `countsProveNothing`: a distance does not make a branch a host's branch, and a
  part count does not make a decoupling pair one group.
- **P2** lists flags per net and the parts a label names on each net, and says a
  count cannot prove that the right pins share a cluster.
- **P3** recomputes, per segment, `path` (the sum of the sub-edges' Manhattan
  lengths), `direct` (the Manhattan distance between the two endpoints) and
  `excess = path - direct`, plus a per-net aggregate and the largest excess. A
  detour around an obstacle is necessary, so excess is a diagnostic: it neither
  rejects a drawing nor passes one.
- **P4** states the part origins' two-dimensional span
  `[maxX - minX, maxY - minY]` (`[0, 0]` for a plan with no parts). P44's
  265 × 25 is that page's measurement and a threshold for no other page.

The console prints `delivery: UNVERIFIED` and `P44-P1` … `P44-P4`, one line
each, for the best-ranked candidate; the page path prints the same five lines for
the page's merged plan and carries the same object in its JSON. A zero-candidate
compile gains no `delivery` — it keeps its `recovery` and exit 5, because there
is no drawing to deliver. `tests/test_592_delivery_p44.py` recomputes P3 and P4
from the written plan independently and pins the printed lines against the JSON.

#### Native-apply reconciliation and visual acceptance (P7, 2026-12-08)

A completed `apply` and a passing offline plan are only the start of native verification. The P6/P7 runs added these non-negotiable steps; the detailed incidents are `docs/pits.md` rows 54–59.

1. **Establish page identity from the live preflight, not from the plan.** `plan.target.pageUuid` can still name the page an earlier candidate came from. Use `doc.list` / `lceda preflight` for the actual page, and use the plan only for geometry and connectivity intent.
2. **Save, then re-read designators.** The host may rename every part to keep the project namespace unique. Map expected parts to actual parts by origin, rotation and mirror, then prove the one-to-one relation with each component's `UniqueId` in the Protel2 component records. Do not report missing parts from the pre-save designators.
3. **Treat an off-wire `createNetLabel` as a conductor-writing operation.** It can create a stub carrying the Name attribute. Plan that carrier with boardwise instead of letting the host choose it blindly. `created` and `missing=0` do not prove that the new stub is clear of another net.
4. **Do not rebuild wires from adjacent points in a merged native `Line`.** The point table is not necessarily a polyline: a branch can create a diagonal that was never drawn. Use planned endpoints, the mapped native netlist and the native render; an unresolved contact is `unknown`, never a fabricated short or a fabricated pass.
5. **Filter a project-wide Protel2 netlist to the page's Unique IDs.** Other pages may share net names and contribute pins to the same net section. They are not this page's `extra` pins. Check every expected conducted pin, every NC and every unexpected page pin, and run a wrong-net negative control so the audit cannot be vacuously green.
6. **Resume from a read-back prefix, not by replaying the plan.** A zero-part continuation is refused by `execute_plan`. Read which wires are actually present, then continue from the failed index through the same guarded single-action applier; never recreate parts or replay confirmed wires.
7. **Read the native PNG independently.** Offline `hard=[]`, 68/68 nets and 274 mapped conducted pins can coexist with unreadable native text, vertical names, flag collisions and S-22 violations. Native DRC warnings and native symbol-art coverage are separate disclosures. A visual failure remains a failure and the candidate stays in `evidence/`.

**Historical boundary (2026-12-09):** these are evidence and acceptance steps, not a recommendation to build another general layout solver. October already implemented draw lint, orthogonal routing, the flyback grammar and solver, label/spacing/cost rules, gates and ground-family handling. The record includes `0 candidates` for the flyback page and only `49→47` on the golden routing metric. Do not present the same template-plus-constraints-plus-gates route as a new solution. New whole-page automation needs case-by-case approval and fresh evidence; the reusable defaults are review, evidence, guarded local edits and `reference-replay`.

The worked example is `evidence/doorlock-a2-engineered/native-v2/`: its machine reconciliation passed, while `independent-visual.md` records **layout visual fail** and `official-drc-p7.json` records 303 warning groups. It is evidence, not an accepted drawing.

## Persistence: the facts about a write (M0-P0d, extended 2026-09-18)

"The write API said ok", "the editor's page is right" and "the file kept it" are
different facts. The report names which one it established, and prints the state
with its qualifier attached:

| state | established by | meaning |
|---|---|---|
| `not_placed` | zero write attempts acknowledged | the page was never touched |
| `unknown` | the run stopped with writes acknowledged or unanswered | what is on the page **cannot be stated** |
| `placed` | the netlist compare | written, and the editor's own readback agrees. **Not saved** |
| `saved_unverified` | a `sch.doc.save` that answered ok | the editor accepted a save; nothing checked the disk |
| `saved_verified` | a close-and-reopen in which the snapshot's content is all still present (content added afterwards is reported as extras, not failed) | the content reached the file |

`unknown` is not a weaker rung on the ladder — it is the statement that the
ladder cannot be climbed. It exists because of a measured defect: killing the
daemon mid-draw left **five parts on the page** while the report said "nothing
was written". A reader who believed that would redraw onto a page that already
had them, ending with two sets of parts on one sheet. So the one state that
asserts an *absence* requires positive evidence of the absence: zero write
attempts acknowledged **and** zero unanswered.

Two properties are structural, not oversights:

* **`draw` tops out at `saved_unverified`.** `saved_verified` needs a reopen, and
  the bridge cannot perform one: `doc.open` is a `read` that moves the focused tab
  without reloading it from disk, and there is no close-project action in the
  catalogue. The report therefore says "NOT verified on disk" out loud rather than
  borrowing the word "saved" for a state it never reached.
* **A failed write is not "nothing happened", in either of its two shapes.** A
  **timeout** means the daemon stopped waiting without telling the editor to
  cancel; a **disconnect** means the answer never arrived because the connection
  died in flight. Both leave the outcome unknown, so every write the flow issues
  goes through a timeout-aware wrapper: on either failure it reads the page back
  (`sch.geometry`), reports what it saw — or that it **could not look**, which is
  not the same as "it is empty" — and never re-issues the call, because a retry
  after a write that landed is a duplicate part. Transport deaths are normalised
  into `BridgeError(DISCONNECTED)` by the layer that owns the transport:
  `bridge/client.py` when the daemon connection dies, and `bridge/daemon.py`
  when the editor's window closes while the call is already on the wire (#43 —
  reporting that second case as `CONNECTOR_ERROR` is what used to make an
  in-flight write read as `not_placed`).

The exit code for an unknown outcome is **3** ("cannot say"), distinct from 2
("nothing was executed"), and it **outranks both 0 and 1**: "the diff happened to
match" and "the diff differed" are claims about a page whose contents we are no
longer sure of.

The third state is reachable only through a human step, and
`boardwise persistence` turns that step's result into an exit code —
see `docs/persistence-baseline.md` for the four-scenario checklist.

## Known limits (006b scope)

- The replay reproduces the golden's *drawing*, so it inherits the golden's own
  quirks (a 4-unit overhang past one VCC junction, unlabelled local nets). The
  lint's tolerances are documented next to the codes; nothing is silently
  "fixed" away, because a replay that edits the source is no longer evidence.
- The title block is a ratio-derived keep-out, not a measured rectangle: the
  API exposes no title-block bbox. It is conservative, and a violation inside it
  is reported with that provenance.
- Annotation marker boxes are predictions (flag glyph = measured symbol body +
  a text band; labels = 6 units per character). The reference implementation's
  rule applies: generation and checking must use the same ruler, which they do.
- Rotation is replayed verbatim; a host that applies `rotation` differently from
  the file would show up immediately as a per-pin diff (and as a failed pin-tip
  invariant in the self-check).
- No PCB anything (task 007). The generic solver remains for boards without
  reference geometry, and is still "legal but ugly" by design.

## The compiled page (057: `draw compile|plan|apply` on a page, `draw discard`)

054 landed one compiled module; 056 compiled several modules into one page
offline; 057 lands that page. The three existing `draw` commands accept a page:

| input | `draw compile` | `draw plan` | `draw apply` |
|---|---|---|---|
| a presentation with ≥2 modules, a `flow`, a module `grammarRef` or a page lock | page compiler; `candN.page.json` + framed `candN.svg`; `--preflight` (live evidence) or explicit offline `--page-box` required | the chosen page's `plan` field → the same `draw-module` plan; `<plan>.page.json` written beside it; live binding re-reads the real sheet before compile/build | — |
| a page document (`kind=boardwise-page-layout-plan`) | — | `--layout candN.page.json`: preflight the saved candidate without recompiling | as `--layout` (digests its `plan`), or as the positional (needs `--circuit/--presentation/--profiles` and `--page`/`--new-page`; the plan is built at apply time) |

The page compiler currently consumes only the default box-derived title-block
rectangle. If the real `sheetAttrs` put that block at another corner or inset,
page compile/plan refuses `page-title-block-unsupported` before the compiler;
it does not print a false “S-01 not protected” result. `Title Block = 0` remains
legal: packing is conservative and the plan records that there is no block.

**Reuse a compiled page**: `boardwise draw plan --layout out/cand1.page.json
--circuit circuit.json --presentation presentation.json --profiles library.json
--out plan.json` uses that file as the selected candidate. The three current input
files remain required. `--candidate` must be 0; select another file to select
another candidate. The sheet defaults to the document's `pageBox`; an explicit
`--page-box` must match. Schema/digests, both source hashes, module membership,
symbol geometry and the current page/drawing readability checks must pass before
the existing ChangePlan builder's output is written. The report names
`layoutSource` and current `checks`; it invents no candidate count or ranking.
Old documents carry no compiler fingerprint: passing these checks establishes
current preflight acceptance, not provenance for every engine version or visual
acceptance. With `--page`, existing measured primitives are checked as keep-outs;
occupied or unreadable geometry refuses preflight instead of rearranging or
recompiling the saved drawing. Plan only reads the editor. Apply keeps its own
guards and read-back requirements. Omitting `--layout` keeps the original compile
and candidate-selection path.

**Zero copper between islands (700AN).** Page-level `modules[]` are **physical
islands**: the ruling in `docs/multi-island-design.md` §7 and S-15 holds with no
exception. A functional chain that needs direct copper belongs in the **same**
module; a signal that really crosses islands is carried by a network label and a
rail by a flag — never by a conductor between two islands. What is preserved is
the ordinary `flow` reading order and each island's own `mainPaths[]` (with
`attachments`): those route **inside** one island. What no longer exists is the
096-era whole-edge reading, where a page-level `flow` edge marked `mainPath` was
drawn as one wire from port to port. Such an edge is now a **named refusal before
compilation**: merge the islands, or drop `mainPath` from that edge. The
`readability.check_page` after-proof refuses an actual inter-module conductor as
well as a declared one, so passing one gate does not carry the drawing past the
other. The old exception is a **retired historical contract**: the 096 receipts
stay as history and are not a licence to draw the wire.

### Island spatial audit (700AK)

`readability.check_page` keeps its existing hard gates and adds six additive
soft-evidence keys. They are written to `candN.page.json` under
`pageEvidence.softMetrics / softReasons`, and the same metrics appear in
`draw compile --json` as `pages[].metrics`:

| key | what it reports |
|---|---|
| `page_spatial_audit` | each module's role, parts, stated frame, final local drawing bounds and object count; page-level / ambiguous objects are named separately |
| `page_min_drawing_gap` | the nearest island pair, the two nearest final objects and their exact distance |
| `page_min_frame_margin` | the overall frame bounds' left / bottom / right / top margins and the limiting side |
| `page_min_drawing_margin` | the same four margins over every final object and pin tip (a conductor between two islands is a refusal now, so the metric only ever measures one that was already on the page) |
| `page_frame_utilization` | the existing `page_area` (frame-bounds area) divided by the page-box area |
| `page_drawing_utilization` | all final objects' overall bounds area divided by the page-box area |

An object belongs to an island's local bounds only when exactly one frame holds
it whole. Clipped objects, ambiguous objects and any pre-existing cross-island
wire (measured as page-level, never read as a permission to draw one) are
disclosed as page-level rather than assigned by net-name guessing; they still
count toward the whole-page drawing margins. Object-to-object gaps use exact box, point and
polyline geometry, never a polyline bounding-box approximation.

Both utilization values are **bounding-extent utilization**, not true occupied
area or ink coverage; the frame bounds include gaps between modules. The old
`page_min_module_gap` remains the frame-distance metric, and
`page_min_drawing_gap` is a separate final-geometry reading. None of these new
values ranks a candidate, changes `check_page.ok`, moves an island or proves
visual quality.

**A non-empty page** (`draw plan --page`): every primitive already on the page
(part, wire segment, flag, net label — parts and labels at their `bboxIds`-measured
extent, anything unmeasured at an assumed ±50 box the notes name) becomes a
keep-out, and the arrangement moves off them as a rigid body
(`PageCompileBudget.relocate_around_keepouts`; nothing is squeezed). A page the
census fills is `presentation-poor`, the keep-out named by what it is ("existing
R5 c-17"). After the landing, **every primitive that was on the page before is
compared field by field** (designator, value, LCSC, net, origin, pose; a wire's
point list; a label's net, text and pose) — one changed item is exit 2 and no save
(`range.outOfScope`). This applies to every `draw apply`, single module or page.
**One exemption, disclosed**: the host merges a wire this run lands into copper
that was already on the page when the two touch and are collinear (pit 32), so the
existing primitive comes back longer under the same id. That is not an edit
somebody made, but it is exempted only when `drawapply.host_merges` can prove it
item by item — the net name is the same before and after and is one the plan
draws, the merged point list is **one straight line**, the existing wire is
completely contained in it, and a planned wire of that net lies on it, touches the
existing wire and reaches beyond it; nothing the plan did not draw may be part of
the merged primitive. Every such id is printed in `range.outOfScope.hostMerges`
with its before/after points and the criterion. A foreign net, a primitive whose
net name changed, a re-routed (elbow) merge, an existing wire no longer contained,
or an extension no planned wire asked for remain one changed item = exit 2, no
save. The landing's own canvas leg reads the same merge (a joint that stopped
being a vertex is still the wire reaching its point), but only for a page segment
that carries the wire's own net **and** lies along the wire's own line.
The C5 digest behind all of this covers **every primitive the page holds**, one
row each: the four electrical sections (`components`/`wires`/`pins`/`netlabels` —
a part's designator, value, LCSC and pose, a flag's net and pose, a wire's net and
point list, a label's net, text and pose) and the six drawing sections
(`texts`/`buses`/`circles`/`rectangles`/`arcs`/`polygons`). The sheet is the page,
not a primitive on it, and is left out; the measured `bboxes` are a reading of the
page rather than content and are left out too. Rows are ordered by section and
primitive id and hashed with sorted keys, so re-reading the same page hashes the
same. A digest written by the **counts-only** algorithm that preceded this
coverage (574 / 567-E-1: it could not see a part moved, a wire re-routed, a flag
moved or a value changed) is recognised and **refused** with its own reason —
regenerate the plan, or take a fresh `--expect-census` — and never accepted as
"the page did not change". The empty-page proof separately requires all six
drawing sections to be readable and checks their counts before reusing a page, so
a note or graphic is not mistaken for a blank page.

**Page locks**: a `userLocks[]` entry with `"scope": "page"` (x, y only — the pose
is the module's) pins the part to that page point in every candidate: the
module's origin is `P − L(generation)`. A lock point off the page, two locks in
one module that disagree, a locked frame off the page / on a keep-out / on
another locked frame are `presentation-poor` naming the lock(s). A module lock
and a page lock may sit on the same part.

**Recompile with locks** (`draw move-propose --strategy recompile-with-locks`):
the segment a work order adds when the direct move is refused for an attachment.
It states page locks only, and two consequences of that are enforced before a
lock is written. (1) Because the origin is derived from the lock point, a lock
moves the part's **whole module**, so the group must name every member of every
module it touches: the page's `PresentationSpec` is required (`--presentation`)
as the member proof, a part no module claims is refused, and a subset is refused
naming the companions it would drag along. Modules the group does not name are
still re-packed by the page packer, which the order says in
`presentationSpecReview` — review the whole recompiled plan, not only the named
parts. (2) A page lock pins a position and never a pose, so a measured rotation
that is not a multiple of 360, a mirror, or no finite rotation is refused
(use the direct move, which moves the part as it stands) instead of silently
landing the part in the module drawing's pose. The direct-move work order is
unchanged: it consults no spec, and its bytes are the same with or without one.

**Shared nets (G4)**: a net that spans modules is named at each end (label or
flag); this host cannot place a net label, so a label whose point no planned wire
reaches becomes a 10-unit **named stub** (declared in the plan's downgrades) —
otherwise the pin sits on an unnamed net and the two modules' same-named nets
never merge in the editor's project-wide netlist. The apply report's
`verification.nets` lists every net's live name(s), `crossModule` and `oneNet`;
findings may only shrink, judged by identity (`rule|severity|designator|pins|named
nets`), never by count. 145d: a **single-module** plan stakes the same stub for a
net that has a name and **no conductor at all** (a one-pin net like the flyback's
`GATE`/`VFB_NF`), because the editor's netlist otherwise holds neither the name
nor the pin — the label's downgrade used to state "the name is on the wire" over a
plan that drew no wire.

**名字桩带 `labelPolicy.stubLaneReserve`（548K）**：默认关闭。不写（或写
`false`）时，桩带预留与 534 r15 的车道顺序完全照旧，老页面逐字节不变。写 `true`
时，本文档要求编译器**先**给只能靠可见名字表达的单脚标签网预留名字桩带，再让旗标
引线与宿主支路取车道；桩带长度以 `labelPolicy.stubMin` 为下限，交付期
`drawapply._label_stub_candidates` 要找的名字桩因此不会落空。开关只改顺序与长度，
不动页框、`near`、`GAP` 或字号。

**待走直线走廊（548L，同一开关）**：`stubLaneReserve` 打开时，编译器还会把
**`style=wire`、恰好两脚、正交**的网的那条直线，在旗位与标签轮到**之前**登记成预留
（`_reserve_pending_runs`）。于是旗标图形盒会让开这条走廊，这条网本身才画得成一条导线，
而不是被压成两截各带名字的桩。它同样只加"谁先占位"，不新增规划器，也不改页框与阈值。

**轨旗聚簇 `railClustering`（548M）**：顶层可选 `{"radius": N}`，形状与校验同
`gndClustering`（只许 `radius`、必须正有限、缺省不写不序列化、非法值具名拒绝）。
声明后，**power 与 gnd** 的同网焊盘按半径分簇，每簇各画一枚旗 + 短轨、簇间不拉母线；
power 网在声明时取 `wire`（轨）样式而不是逐脚旗。`gndClustering` 的既有语义不被改写，
两者对同一 gnd 网都适用时取较大半径；未声明该键的页逐字节不变。若文档另写了
`flagShareGroups`，显式旗域成员分组优先，`railClustering` / `gndClustering` 的聚簇整体不生效，
不叠加两套分组。
按岳 2026-10-20 的旗标裁定与 `boardwise-draw` §5A：power 逐脚、GND 聚簇的旧分歧不是
合法视觉裁决，需要聚簇时两条轨走同一策略。

**Wire ends and vertices (145d)**: the canvas leg asks that **both ends of every
planned wire be vertices of the page's own wiring for that net**. The host merges
collinear wires and keeps a node only where a run ends or something else attaches
(pit 32), so the plan is built to state only points the page will hold: a run
another wire of the same net already covers is **not drawn** (it adds no
conductor), and the wire a flag attaches **inside** of is cut in two at that point
(two wires, one net, connected). Measured on 145c's landed page: the flag's own
anchor `(280,785)` survived the host's merge while the bare run end `(280,760)`,
lying on the same rail, did not.

**`draw discard <plan.json|page.json>`** takes one landed drawing back off its
page, and only that: a part is the plan's by designator + position + value (the
LCSC number for a pre-055 plan), a flag by net + point, a wire by net and *every*
point lying on the plan's own wiring (a primitive the host merged with somebody
else's wire, pit 32, is never deleted). One mismatch refuses the whole batch
(exit 4, nothing deleted). Lines go first, then flags, then parts (≤30 ids per
call, a split is reported); the page is read back — targets gone, everything else
unchanged. A second run answers `nothing_to_discard` (exit 0). `--save` saves; a
timeout is read back and never retried (exit 3). A page document is discarded
with `--circuit/--presentation/--profiles`, its parts found by position, prefix
and value.

Offline evidence: `tools/057_scenarios.py` (writes `outputs/057_offline/`); the
real-machine steps for E1–E7 are `tools/057_live_runbook.md`.

### Service interval for a uniquely served shunt (543B)

`serviceLayout` is an optional top-level PresentationSpec object; it is **not
written when absent**, so every document compiled before 543B keeps its bytes,
digest and drawing. It carries one key:

```json
"serviceLayout": {"pinGap": 30}
```

`pinGap` is a positive, finite number of canvas units. When stated, the compiler
asks the read-only decoupling analysis (`engines/layoutroles.py`, 543A) about each
two-terminal **shunt** branch and uses `pinGap` as the distance between that
shunt's service pin and the host pin it serves, instead of the branch ladder's
first rung. The interval is fixed, not a rung: the ladder's per-branch index does
not add to it. The side, pose and wire are still constructed from the symbols,
the net partition and the relations; the key states a distance, never a
coordinate.

It is consumed only when the relation is `served`, the host is the branch's
owner, the served net is the branch's own shared net, the service pin is the
branch's own shared pin, and the host has **exactly one** pin on that net. An
ambiguous host, several hosts or several equivalent host pins are left to the
ordinary ladder — the key is not a licence to guess. The normal readability and
lint gates still run unchanged.

### Local service seats and rails (548D3C1)

When `serviceLayout.localSeats` is `true` **and `panelGroups` is absent**, the compiler also
materialises ordinary two-terminal shunts as local service cells. This is separate
from the uniquely-served interval rule above: `pinGap` keeps that meaning, while
`localSeats: true` is the switch that opens the local service path — `pinGap`
alone (and `serviceLayout` without the sub-key) keeps the old drawing. The
sub-key is the **only** schema addition this batch makes (`SERVICE_LAYOUT_KEYS`
is now `pinGap` + `localSeats`); no coordinate, lock or page geometry is carried.
`localSeats: true` together with `panelGroups` is refused by name: one page states
one construction, and accepting both would silently drop one.

The host reader considers every same-net host pin and, using the host's actual
pose, chooses the outermost pin in the terminal flag's direction. Service cells
are seated jointly: a branch whose terminal flag hangs towards another branch's
row yields outwards instead of forcing that row's signal into a detour. The
resulting host pin → branch-pin paths are fixed channels consumed by text,
signal pre-flight, rail grouping and the final plan. A channel's own endpoints
may carry a flag; its other spans and foreign nets remain hard obstacles. The
seat allocator can try later legal flag grades, not only the first one that fits.

A service cell's fixed text rows are re-seated through the ordinary four-side
ladder only when they meet **another** service channel. The final path-first plan
removes duplicate conductors and redundant collinear vertices. All connectivity,
readability and geometry gates still run; no gate or reach is relaxed.

All these additions are disabled for legacy `panelGroups` pages and for documents
without `serviceLayout`. The internal `PlacementInput.service_joint_order` flag
is set from the same predicate by both base and topology consumers. The frozen
MCU fixture and tests are in `tests/test_548d_mcu_local_power.py` and
`tests/test_548d_mcu_service_placement.py`; evidence is
`evidence/548D/service-seat/mcu-local/final-c1.md`. The shared switch test does
not close forced topology: without placed poses the topology request still uses
the legacy first-host-token reader, so host-seat unification remains a separate
batch.

### The island placer consumes the declaration (700F)

`islandlayout.place_service_tree` — the local placer every single-island drawing goes through —
takes an optional, default-empty `series` argument, and `layout_island`, `island_blocks` and
`islandcompile.compile_island(s)` pass `presentation.series_branches` into it unchanged. With no
declaration (`()` / absent / `[]`) the placer, the order and the geometry are exactly what they
were, byte for byte.

With a declaration, an arm **wholly inside one island** is read rather than re-derived: the arm's
`parts[1]` takes `parts[0]` as its serving parent, `middleNet` as the net it serves, and the two
feet the island's own netlist puts on that net as its pins. Pose and origin still come from the
pin's outward direction, the lead and the row pitch — the declaration decides *whose pin* a part
stands beside, never a coordinate. The placement order becomes the island's breadth-first order
with every declared parent moved before its child (a deterministic walk of that order, nothing
sorted by size or id), because the net table can only hand a part to one nearer the anchor and on
P5's `feedback` island the declaration runs the other way (`R8` is BFS index 1, `R7` index 2).

An arm the island cannot draw is a **named refusal**, never a silent drop: a cross-island arm (the
local placer has no frame holding both islands), a `middleNet` that does not carry both feet, one
part as `parts[1]` of two arms, a declared cycle, or an arm that tries to seat the island's anchor.
`compile_island` reports these as its `layout`-stage refusal, so the reason survives to the caller.

The claim stops there: the consumer makes the declared part follow its parent's declared pin. It
does not move the anchor, rotate a symbol to make room, or shorten the route the node still has to
take around a body that stands between the two parts; whether the resulting picture reads as a
divider is the visual gate's judgement, not this key's. Tests are in
`tests/test_700f_island_series.py`; evidence under `evidence/700f/`.

### Two-part series declarations (548B1–B3)

`seriesBranches` is an optional top-level PresentationSpec array. It is absent when unstated;
`[]` is exactly the same as absence and is never serialised, so the document's digest and every
old drawing stay unchanged. Each entry has exactly five keys:

```json
{
  "id": "status-led",
  "from": "GPIO_STAT",
  "to": "GND",
  "parts": ["R2", "LED1"],
  "middleNet": "LED_A"
}
```

The reading is `from → parts[0] → middleNet → parts[1] → to`. `parts[0]` is against the host end
and `parts[1]` against the terminal end; this is reading order, not current or polarity direction.
`id` is unique, `parts` contains exactly two distinct part ids, and a duplicate `(from,to,parts)`
statement is refused. Unknown keys, missing fields, empty/non-string values, a different part count,
duplicate ids/statements and coordinate-shaped keys are `PresentationSpecError`s with their paths.
There are no numbers, provenance, module, note, gap, order or coordinates in an entry; `userLocks`
remains the only coordinate entry. `specVersion` and the CLI are unchanged.

548B1 implements the closed data contract. 548B2 adds `validate_series_branches` on the complete
`CircuitSpec` + `PresentationSpec`, before any geometry in both `dc.compile` and `pc.compile_page`:
V1 missing facts, V2 two pins/two nets, V3 declared order, V4 private middle node, V5 distinct ends,
V6 one host, V7 one common module, and V8 one part per arm. Refusals use the existing categories and
name the entry and actual pin/net evidence. A page slice carries an arm only when it owns both parts;
a cross-module arm is refused by V7 before slicing instead of disappearing silently. Undeclared and
empty-array documents keep their old behaviour.

548B3 makes a declaration decide the geometry. Each declared arm becomes a structured
`RelativeConstraint` between its two parts, injected after grammar binding and before layout
preparation, and read by both `compile` and the independent `check_grammar` through
`_with_series_arms`, so the machine gate and the grammar checker see the same relation. The seat's
axis and progress come from the presentation's existing layout and the parts' real pins, never
from a fixed left-to-right rule; the chain is laid out
host → `parts[0]` → `middleNet` → `parts[1]` → terminal, at the pitch the ordinary layout already
used, and an arm whose terminal net is not ground attaches its flag at the arm's own terminal pin
when that pin exists. Every returned candidate keeps the six points monotone along the chain
axis, a `middleNet` of at most two segments, hard 0, circuit-equal partition, no shorts, splits or
unplaced parts, and complete reference and value rows. That holds for the cases B3 covered — the
two declared positive arms and the existing fold-back negative. **The unusable-pose / seat-conflict
paths are now a named refusal under 548B3-R** (`layout-unsat`, no silent fallback to the old
layout); the checker still does not verify the whole six-point chain directly, so no such claim is
made. Undeclared and `[]` documents keep
byte-identical geometry and refusals, and a same-shaped pair is never auto-recognised. Provenance
derivation, native/live landing and whole-page completion are still not done. Permanent tests are
`tests/test_548b_series_branches.py`, `tests/test_548b_series_validation.py`,
`tests/test_548b_series_geometry.py` and `tests/test_548b_series_failures.py`; evidence is under `evidence/548B1/`, `evidence/548B2/` and
`evidence/548B3/`.

### Service channels, paired labels and final-plan bounds (543C–543F)

These are all opt-in behaviours; a document that states neither `serviceLayout`
nor the corresponding native text options keeps its previous drawing. The
current validation case is the CH343 page specified in
`evidence/543d2/effective.presentation.json`, with regression coverage in
`tests/test_543c_service_channels.py`, `test_543d_label_layout.py`,
`test_543d2_usb_pair.py`, `test_543e2_service_siblings.py` and
`test_543f2_changeplan_bounds.py`.

- **Agent owns semantic islands.** Merging the two core decoupling capacitors
  into the CH343 island and splitting the CC pull-downs into their own island
  are PresentationSpec decisions, not automatic island inference. The compiler
  consumes that intent and regenerates every coordinate and conductor.
- **Service channels are hard reservations.** On an island with a uniquely
  served shunt, the return pad/lane and the measured label boxes are reserved
  before routing; labels also avoid the promised ground-flag seats. A later
  shunt on the same host pin may take a perpendicular seat at the same
  `pinGap`, but if no legal seat exists the compiler returns `layout-unsat`
  instead of sharing an origin and reporting a false pass.
- **Native labels follow the declared reading side.** With both
  `serviceLayout` and `textPlacement: native-attr`, local label pins must leave
  toward the module's stated side. Duplicate names remain on their wires and
  keep their net, but only one is visible; page ports prefer that visible name.
  The CH343 case therefore has D+/D− to the right of the mirrored USB
  connector and to the left of the CH343, with straight landing stubs.
- **Bounds apply to the final ChangePlan, not only the LayoutPlan.**
  `drawapply.module_plan(..., page_box=...)` rejects every stub candidate whose
  segment endpoint leaves the sheet and tries the next direction/length; if no
  candidate fits, the label is refused by name. `draw plan` supplies the actual
  page box (and the page-document path supplies `page.page_box`). Passing no
  `page_box` preserves the previous behaviour. This covers stubs generated only
  while the final ChangePlan is built, which is where the P30 `x=-5` defect had
  escaped the LayoutPlan-only check.

The first P31 landing has `draw lint` **0E/0W/0I** and independent per-pin
**55/55 connections + 3/3 NC**, but its CC1 carrier makes the host print CC1
vertically. It is therefore an experiment, not a completed replacement for
P29. A generic second topology, the second same-pin decoupling layout, and
close/reopen persistence remain unverified. Evidence: `evidence/543f2/`.

### Paired shunts and final printed rows (543H)

- **A branch follows its pad's page escape.** When a pin-derived order is still
  in the symbol frame, the placement and the independent grammar checker read
  the same pose-aware relation. With both `native-attr` and `serviceLayout`,
  interchangeable same-role/same-symbol branches with distinct anchors share a
  lane and keep their anchor pitch; paired shunts therefore need not take one
  ladder rung each and route back around the core. One pad, including one pad
  shared across symbol groups, reserves distinct consecutive lanes. The same
  opt-in also gates the pose-aware relation reading at every checker. Either key
  alone keeps the old ladder, as does a document with neither.
- **Visible native names follow the final stub.** The landing pass records a
  name row only for the exact carrier points it measured. A reservation the
  final stub does not reach is re-seated within the carrier's name band, subject
  to sheet bounds, text/part ink and foreign conductors; no legal seat is a
  named refusal. The final row, not the abandoned reservation, feeds later
  label avoidance and duplicate-carrier accounting. Hidden names and documents
  without `native-attr` are unchanged.
- **An explicit `partTexts` side gets a bounded tightening before falling back.**
  Under `native-attr`, after all ordinary rungs fail, the stated side tries
  standoffs 6/4/2 and takes the widest collision-free one; 2 is the floor. It
  never shrinks text, and an unstated side or a non-native document keeps the
  old ladder.

The automatic P32 landing initially passed the machine gates, but visual review
withdrew it: short native-name carriers and hidden duplicate names left the
reversible D+/D− runs visually disconnected, and the Euclidean GND clustering
merged independent branches. It is not an accepted page. Evidence:
`evidence/543h1b/`, `evidence/543h2/`, `evidence/543h3b/`, `evidence/543h4/`.

### Visible carriers and route-aware flags (543I)

- **Every discontinuous run gets a visible name on its own carrier.** Under the
  explicit `native-attr + serviceLayout` path, repeated names on one continuous
  run may be deduplicated, but separate reversible-pin runs each print. A short
  carrier grows through legal rungs until it covers the name row. The final
  `native_carrier_problems` gate rejects detached rows and unnamed runs.
- **Ground and power use one grouping rule.** A branch's shared-net pad belongs
  to the host trunk; an independent branch's return pad keeps a local flag.
  Parallel branches with the same owner, shared net and return net may also
  share the return flag (543J): their common return is a candidate, not an
  unconditional `SHARE_ALONE`. Branches on different signal nets, such as CC1
  and CC2, stay independent. Grouping uses the shortest legal orthogonal route
  between lead endpoints, with obstacles and foreign wires included and no
  route meaning infinity. It never uses pad Euclidean distance or arbitrary
  nearest points on wires. The finished wiring is audited against the same
  groups.
- **Paired signal shunts share pose and text direction (543K).** Under the same
  explicit pair-band opt-in, interchangeable two-terminal signal branches on a
  horizontal owner pad sit horizontally, with the shared pin facing the owner.
  Supply decoupling keeps its functional orientation. Pair text uses the first
  side/rung that fits both members; an explicit `partTexts` statement wins.
  Both connector poses are exercised at module compile level.
- **Two-net local-label obligations choose carriers jointly (543L), only for
  `labelPolicy.stub=straight`.** Pins are paired by placed geometry, not net
  names. One length is checked against both conductors and both name rows before
  either is committed, and the partner replays that decision. No common legal
  length is a named refusal, never two accidental lengths. An `auto` document
  keeps the old per-pin ladder byte for byte (543M's V45/auto regression gate).
- **Reservations preserve signal and text corridors.** Branch host-to-input
  corridors are keep-outs for flags only, and native part rows are modelled at
  the host's actual printed ink, not only at their centred reservations.
- **Off-grid flags move only locally.** A half-grid anchor tries adjacent grid
  points and re-checks its flag box, lead, text, foreign conductors and sheet;
  no safe candidate is a named refusal rather than a global layout change.

P38=`0ec4dc022ef38563` is the accepted automatic landing. Its six D± runs are
40/60/40/40/60/40 with visible attached names: each D+/D− pair is equal while
the A/B fan-out groups may differ. R7/R8 are horizontal, their reference and
value rows are both on the left, CC1/CC2 are straight 130-unit runs, and their
GND flags stay separate. LED_A is one unnamed direct conductor inside its
island, not a detached T-stub. The C9/C10 decoupling pair shares both a +5V
flag and a GND flag. The page has 11 parts, 49 planned wires and 19 flags.
`draw lint` is **0E/0W/0I**; independent geometry and host-netlist partition
checking are each **55/55 connections + 3/3 NC**, and the main agent visually
accepted every island. P37 was withdrawn for the inconsistent branch poses and
the 60/55 pair, and has been deleted after P38 passed. Board2 retains only the
user's P1. DRC contains only the three specified NC pins and three
library-attribute warnings on P38. P38 later survived a real close-and-reopen
and is `saved_verified`; automatic net renumbering is reconciled by membership
only in the persistence command. Evidence: `evidence/543j/`, `evidence/543kl/`,
`evidence/543n/`.

### Second topology and constructive clusters (543G)

The same opt-in path also covers the public CH340 UART example, not only CH343:

- The decoupling reader rejects a capacitor on a signal node that also carries a
  functional non-capacitor (a crystal, resistor or connector). A local internal
  supply such as V3 remains decoupling even when its declared class is `signal`;
  power-net behaviour is unchanged.
- When `moduleColumns` and a flow that is one chain through every module are
  stated, modules fill reading columns before moving to the next column. Partial
  or absent flow keeps the old row-major fill.
- `modules[].branchOrder` is consumed by the ordinary branch seater: declared
  branches come first, unlisted branches keep their rank/id order, and dependency
  order still wins. No declaration preserves the old sequence.
- One bridge branch with one shunt on each of its two nets can be seated as an
  oscillator bay. The compiler anchors each net on its real host pin, accepts at
  most a 30-unit jog required by the symbols' pitch difference, and excludes bay
  members from later sibling realignment. Missing loads, multiple bridges,
  unavailable seats or a larger jog falls back to the old ladder.

The accepted page is Board1 **P39 `62e4828acc56a307`**: 12 parts, 36 planned
wires and 17 flags, with `draw lint` **0E/0W/0I** and independent host-netlist
checking **45/45 connections + 15/15 NC**. Its D± carriers are 40/60/40,
XI/XO are each 90, and all six cross-island carriers are 40 (a 543G reading of
named carriers, kept as history — the 543G-era contract is retired and it is not
a licence for a conductor between islands). The main agent
visually accepted the host render. P38 remains as the CH343 example and Board2's
P1 is untouched. P39 is `saved_unverified` until its own close-and-reopen.
Evidence: `evidence/543g/`, especially `live_mpn/` and the final specification
`blocklib/specs/ch340_uart_543g.*`.

### Opt-in compact page arrangement (548D3X)

`pageArrangement={"strategy":"compact"}` is an optional top-level PresentationSpec
statement. It contains no coordinates, page box, gap, keep-outs, module sizes or
user locks. Agent-owned functional grouping and reading order remain in `modules`,
`flow` and `moduleOrder`; the interpreter computes all module origins. Omitting the
key preserves the historical variants, serialization and drawings.

The compact path packs real, port-inclusive frames and attached-module reservation
boxes on the compilation lattice. It rebuilds ports from clean module candidates
until their directions agree with the actual placement (at most four rounds), then
uses the ordinary attach, route and two-layer readability gates. A cycle, replay
exhaustion, packing truncation, overlap or page-bound violation is a named refusal,
not a best-effort drawing. A page-level main-path edge is **not** attempted as a
wire any more: it is refused by name before slicing (the zero-copper rule above);
inside one island a main-path chain is still wired and never silently renamed. If
no compact candidate is legal, the historical grid remains the
fallback. Compact pages with page locks are refused rather than moved onto a lock
after packing.

The ordinary minimum module-frame gap is **40** canvas units. Compact packing leaves
one extra grid step in its candidate separation so later origin snapping cannot
reduce the delivered gap below that threshold; it is not permission to place modules
closer. `tests/test_548d_page_arrangement.py` covers real compilation, replay,
malformed packer answers and a three-module ragged layout that
the old grid cannot hold. Evidence: `evidence/548D/page-layout/`. This is a generic
opt-in layout capability, **not** a claim that the SmartMedicineBox MCU or its full
1170×825 page now compiles or passes visual acceptance; those remain open in 548D.

### Panel reading declarations (548D3X3A–C, final drawing replay pending)

`panelGroups` is an optional top-level array for Agent-declared reading groups of
repeated two-terminal branches. Each group has a closed `id/side/columns/branches`
shape; each branch names `from`, `to` and one `part`. The side is a host reading
edge and columns is a reading count, never a coordinate, pitch or scale. Groups
need at least two branches; parts must belong to the declared modules, are unique
across groups and cannot also belong to a `seriesBranches` arm. Omission or `[]`
keeps the old digest and drawing.

Standalone and page compilation validate the declaration before any geometry:
each part really has two pins on the two declared nets, each branch resolves to one
host pin, and the whole group belongs to one host part in one module. A keypad's
four GPIOs are four different pins of one MCU, not one shared pin. Page slicing
carries a panel whole or not at all; invalid groups stop before grammar binding or
module compilation. Evidence: `tests/test_548d_panel_validation.py`.

For a `side="bottom"` group, base and topology now consume one `PanelSeatTemplate`
and produce real panel plans. A four-cell, two-column declaration becomes two x
bands and two y bands, with measured part/text/flag reservations and orthogonal
host leads. The search cannot move panel cells independently; a moved host rebinds
the whole panel before candidate evaluation. Foreign intrusion and an unseated
plan are hard failures, with real intersection area used to guide the search.
Other sides and malformed host directions are named refusals. The automatic
cell/host side and near heuristics are replaced by the explicit panel relationship
and concrete plan, not by a larger near budget. See `tests/test_548d_panel_base.py`
and `tests/test_548d_panel_placement.py`.

**This is a placement capability, not a completed schematic.** Final route, text
and flag replay is the next batch; a full `LayoutPlan`, the actual SmartMedicineBox
MCU and the fixed 1170×825 page are not thereby claimed to compile or pass visual
acceptance. See `tasks/548_drawing_capability_ladder.md` §33.

### Joint service groups (548J contract; 548P54/P55 bounded seating)

`serviceGroups` is an optional top-level array of **joint seat and flag domains**: a
host and the local branches that are seated, supplied and returned together (three
pull-ups on one host, a decoupling pair, an MCU and its shunts). It is not a
`panelGroups` side and not a `serviceLayout` interval, and it is never written when
absent, so every document compiled before 548J keeps its bytes, digest and drawing.

```json
"serviceGroups": [
  {"id": "config-pullups",
   "branches": [{"part": "R1", "from": "CFG_A", "to": "PWR"}]}
]
```

The group has a closed `id/branches` pair and each branch the closed
`part/from/to` triple (`from`/`to` are net ids; the same branch shape
`panelGroups` uses). At least one branch — a single arm is still a joint seating
statement. The declared order is what a refusal and the reader's traversal name,
and it **promises no geometry**. Host side, pin side, pose, terminal row, pitch,
flag sites, text boxes and frame are derived from the real `CircuitSpec`,
symbol profile and candidate, so no `side`, `columns`, `gap`, `pitch`, `frame`
or coordinate key exists, and none is honoured.

A group seat yields to the page's **reserved open ports** (548N2): the room an open port's
run and label box already hold is a wall the seat may not stand on, so a branch that would
land there steps outward along the host side instead. When no rung fits, the seat is
refused by name (the branch and the room it collides with) — a joint seat is never silently
dropped back to the scattered pose.

A group is one **joint** statement: one local flag per distinct terminal rail
inside the group, and decoupling pairs whose two ends are both rails share the
group's flags at both ends. A local signal inside the group is drawn as a real
conductor, not as a repeated name; `directWiringObligations` stays a separate
net-level declaration and does not stand in for a group (or the reverse).
Groups do not share rails across each other — a same-net flag in another group
is not a licence to pull a bus. An unsatisfiable or conflicting declaration is
refused by name, never resolved by silently choosing one reading.

Parts must belong to one module, and a part may appear in exactly one of
`seriesBranches`, `panelGroups` and `serviceGroups`. Documents mixing
`panelGroups` and `serviceGroups` — on one module or across modules — are legal;
the series conflict each declaration already states is checked by the parser.
Page slicing carries a group **whole or not at all**: a module carries the group
only when every branch's part belongs to it, and otherwise omits the group
entirely. Absent and `[]` read the same and change nothing.

**Explicit local flag membership (`flagShareGroups`).** This optional top-level key
names the pads that share each local flag seat for one net, for example
`{"net":"GND","groups":[["C4.2","J1.2"]]}`. It is not another spelling of
`serviceGroups`: the latter states joint service seating, while this key states
which pins share a flag. Missing or `[]` keeps the automatic policy. When stated,
`railClustering` and `gndClustering` do not add a second clustering pass. Members
must be real pins of that net, each group stays inside one module, and duplicate,
cross-group, cross-module or otherwise conflicting declarations are refused by name;
it never licenses a page-wide bus.

**Historical 548J-A/B1 status:** 548J-A is the contract and the page slice, not
an accepted algorithm. The
later B1 experiment was stopped: its 22 focused tests pass, but the main agent
rejected the rendered CFG_A/PWR loops, the nearest-host-row experiments were
reverted, and no real WiFi module, live apply, independent B1 mutation or full
regression has accepted it. The independent-builder route must not be continued
as though it were a delivered capability. Current hashes, evidence and the
cleanup/redesign decision are in `evidence/548J/HANDOFF.md`. Contract tests:
`tests/test_548j_service_group_views.py`.
This records the stopped B1 experiment; the later bounded capabilities below do
not turn that rejected drawing into an accepted result.

**Current bounded seating (548P54/P55).** After the original row attempts are
all refused, the existing complete builder can try one column an existing `GAP`
farther outward. Rows, columns and variants share the original complete-build
budget; an unsuccessful attempt cannot move the next attempt's seed. Evidence:
`tests/test_548p54_service_columns.py::test_one_outward_column_reaches_the_complete_builder`,
`tests/test_548p54_service_columns.py::test_complete_build_budget_can_stop_before_the_new_column`
and `tests/test_548p54_service_columns.py::test_refused_complete_build_cannot_move_the_next_columns_seed`.

When `modules[].branchOrder` names at least two members of a power-pull group,
the compiler first tries existing real host **from-pin rows** whose natural
near-to-far foot-distance order matches that declaration. These preferred rows
use the same complete builder and column feedback. Power-pull groups on the
same host and terminal net align only on a common real from-pin row; no common
row means no invented coordinate. A candidate whose natural near-to-far order
contradicts the declaration cannot be accepted; if no matching legal geometry
survives, the compiler refuses by name. Evidence:
`tests/test_548p55_service_order.py::test_stated_near_order_and_shared_rail_reach_the_real_row`,
`tests/test_548p55_service_order.py::test_reversing_intent_selects_the_other_natural_pin_row`,
`tests/test_548p55_service_order.py::test_reversed_intent_is_drawn_when_its_natural_row_is_physically_reachable`
and `tests/test_548p55_service_order.py::test_no_common_real_row_does_not_invent_a_shared_coordinate`.

This near-to-far intent comes from `modules[].branchOrder`, not the
`serviceGroups[].branches` array order, and promises no fixed upper/lower
coordinate. No declaration keeps the original path; pull-downs are outside this
new preference, which makes no claim that all pull-down geometry is correct.
Evidence:
`tests/test_548p55_service_order.py::test_branch_array_order_cannot_change_the_stated_reading`,
`tests/test_548p55_service_order.py::test_no_statement_keeps_the_preexisting_success_byte_for_byte`,
`tests/test_548p55_service_order.py::test_a_pull_on_another_terminal_is_not_aligned_by_its_neighbour`
and `tests/test_548p55_service_order.py::test_pull_down_order_does_not_enable_the_pull_up_preference`.
These are focused synthetic capabilities, not acceptance of an automatic real
WiFi drawing, the complete page or a live editor result. The documentation
checks only retain these boundaries and test references; they do not replace
the algorithm tests or the independent machine, connectivity and visual gates.

### Independent divider chains in one module (548D3D-F1/F1A)

`voltage-divider` can now bind more than one independent chain in the same module. The
trigger is narrow and explicit: the net must be a **signal top**, `serviceLayout` must
exist, and `labelPolicy.stubMin` must be greater than zero. The first attempt gated
this on `textPlacement: "native-attr"`; that global key made `bmp280_optional` and
`wifi` lose every candidate, so it was withdrawn and the real LED specification carries
no `textPlacement`. Omission, `stubMin` absent or zero, `serviceLayout` alone, and
single-chain or power-divider pages keep the old result byte for byte.

Chains must share no arm and no tap; `in`/`gnd` roles are de-duplicated by `(role, net)`,
so a common rail is stated once. Each chain keeps its own `direct-wire` and
`visible-tap` obligation, and sibling chains of the same shape add `same-row`
(vertical) or `same-column` (horizontal) constraints. The measured LED island draws
R2/D1 and R3/D2 with one direction, one pitch and both taps visible on their own side;
the module frame shrinks from 276×241.5 to **236×216.5** and the independent per-pin
check reads 6/6. This is a module-level reading, not a page capability: the real
10-module page still fails page packing (see below). Evidence:
`evidence/548D/full-page/divider-families/README.md`.

### Forced topology without a core chain (548D3D-T1)

When the forced-topology path has to draw a module whose chains carry no core part,
the projection reuses `_place_coreless_column`: it chooses one common legal pose,
makes the shared terminals collinear, keeps the real measured box pitch, and picks the
widest grade that neither presses a part nor leaves the page. It does not call the base
constructor, so `_variants` / `_widened_variants` stay empty and `_place_chain_and_shelf`
is never invoked. Same-net flag pre-reservation and replay both measure the sibling
flag's real box, so a heavy box can no longer fall through to the readability final
check. The forced path also refuses internal crossings between ordinary signal spans
and flag leads/member paths.

Measured on the frozen three-island fixture: all three islands `ok`, per-pin empty, page
hard empty, per-module crossings zero, and the port-native geometry was signed visually
island by island. The baseline variant keeps the old bare labels and the BOOT0 crossing,
so it is recorded as a machine contract only, not as a deliverable drawing. Evidence:
`evidence/548D/host-binding/three-island/implementation/ACCEPTANCE.md`.

### Host port columns (548D3D-P1)

For a page that sets `serviceLayout.localSeats: true` **and** `labelPolicy.stubMin > 0`
(and declares no `panelGroups`), label-style nets already produced by the seat-first
label map get a real port column: pin tip → visible stub segment → `LayoutLabel` at the
stub's far end. One `(host part, escape direction)` group shares one stub length and one
reading column; the document's `stubMin` is tried first and the group moves to a later
legal rung as a whole, never per pin. Before a rung is accepted, the candidate span is
checked with the same conductor walls used elsewhere (`_span_free`), so a stub cannot
cross a neighbour flag lead. When carriers exist the final label boxes are fed back
into `_seat_first_plans`, and flags are re-allocated against the carrier walls; the path
audit refuses a missing, zero-length or wrongly anchored carrier segment.

Boundary: this is not a page-sizing tool. The full SmartMedicineBox page uses
`serviceLayout={"pinGap": 30}` **without** `localSeats`, so P1 does not enter it, and a
visible stub plus a label box can only make a module frame larger. Evidence:
`evidence/548D/host-binding/port-column-p1/`, `tasks/548d_host_port_columns.md`.

### One shared-net reading for branches and relations (547S)

`placement.shared_net_order` is the single ordering contract for a branch's shared
nets: a declared signal first, then the other non-ground nets in sorted order,
and ground last. With no class resolver it preserves the old sorted reading.
The branch seater, placement search, final relation checker, repair pass and
same-line lane edges all consume this one rule. Thus a switch sharing `KEY1` and
`3V3` is seated and measured on `KEY1`, while `VCC`+`GND` still anchors on `VCC`.
The rule is about net classes, never particular net or part names. Regression
coverage includes signal/rail ambiguity, ground fallback, undeclared classes,
lane/repair agreement and the four-key MCU island; the island's remaining seat
and return-routing limitations are separate and are not claimed to be solved.

### Pin names and numbers in plan expectations (547F)

`drawapply.module_plan` resolves a circuit pin token through the profile's real
number, its `Pin Name`, and a `<port>-<function>` alias segment. Plan islands
are then stated by pin number, matching the plan's own pin table and the live
read-back. A name shared by sibling supply pins stays one node and is expanded
only through the existing role-sibling rule. Unknown or ambiguous tokens are
still refused rather than guessed. This fixes the measured STM32G431RBT6 case
where `PA3` means pin 17 and `NRST` means pin 7 (`PG10-NRST`), without changing
the existing numeric-pin path. Regression: `tests/test_547_named_pin_plan.py`.

### Automatic and agent-adjusted tracks (547G, G4 partially verified; paused)

547 keeps two separate execution accounts. In `automatic`, the agent writes semantic
islands and relations, while the compiler generates every coordinate and conductor.
In `agent-adjusted`, the agent may additionally supply an explicit local geometry
plan or a guarded post-layout adjustment; each such change needs a reason and
before/after evidence. Writing an ordinary PresentationSpec does not by itself make
a result agent-adjusted. Neither route may waive readability/lint, independent
per-pin and NC checks, or island-by-island visual review.

The assisted track reuses the existing `LayoutPlan`/`ChangePlan`, offline lint and
render entry points; it does not add a second geometry engine. G1 (interface
inventory) and G2 (one WiFi island through the three gates) are complete, and G3
produced a 30-part / 31-net / 5-NC / 8-island page from the firmware-constrained
circuit (`evidence/547/g4/live/spec/final.circuit.json`, object sha256 `391667fb…`,
presentation `evidence/547/a/smart_medicine_box.presentation.json`, sha256
`18f900d5…`) through the offline dual-layer page gate, an independent per-pin and
NC check, and island-by-island visual review. Real device profiles are in place:
18 profiles and 122 profile pin records
(`evidence/547/g4/live/profiles/profiles.json`). G4 is only partly complete; the
assisted route is still open, and none of these results close the automatic 547D
repeated-branch or 547E series-branch gaps.

The live page is test V4 / P41 (`uuid=037f5a63d7825dfe`, sheet
`93e5fa80765af875`, 2338×1652). Apply delivered 30 parts / 95 wires / 57 flags in
`write.calls=242` without force, letting the live pool allocate designators, so its
first `designator_taken` attempt wrote nothing and the final mapping is not 1:1
(`U1→U5`, `R1→R6`, `D1→D2`, …; `evidence/547/g4/live/apply/designator-map.json`).
Main-agent lint reads 0 ERROR / 0 WARN / 13 INFO: 12 flag-orientation INFOS for
90°/270° flags plus one unjunctioned crossing. Those 12 remain because
`sch.modify_primitive` accepts components only, not netflags, and no flag posture is
faked to clear them. An independent host netlist audit reports 30/30 parts,
31/31 nets, 5/5 NC and no shorts. DRC was executed but is **not** a pass: 0 error /
200 warn entries with `passed=false` (grid, library-attribute and floating-pin
triage; the NC and unused firmware pins are not new shorts). The main agent reviewed
the full-page and local host renders by eye.

Persistence is `saved_unverified`, not `saved_verified`: the page was saved but not
closed and reopened. With several windows open the persistence call returns
`WINDOW_UNSPECIFIED`; the same-shape baseline is
`evidence/547/g4/live/apply-fix/persistence-baseline.json`. What remains is a manual
close-and-reopen of test V4 (ideally with that window alone) and a read-only
comparison, then the full four-line run and the hygiene check. The work is paused
here and the four lines have not been run for this batch. G3/G4 pages are
agent-adjusted redraws of firmware constraints with observed/assumed/optional kept
apart: not automatic whole-page drawing, not a copy of a reference, and not cleared
for fabrication.

Konnect-EDA is an architectural reference for this split between agent decisions
and deterministic local tools, not a code dependency. The inspected legacy Konnect
source is AGPL-3.0 and the current Konnect-EDA internals are not public; no source
is vendored into this MIT repository. The research boundaries, pilot contract and
subagent batches are in `tasks/547_smart_medicine_box.md` §547G.

### Route and provenance seal (590)

A `LayoutPlan` and a `PageLayoutPlan` now state **how they were made**, and an
`automatic` one carries a seal over that route and its own geometry digest.

- `route` is a closed three-value vocabulary: `automatic` (the compiler's own
  candidate), `reference-replay` (a drawing reproduced from a reference page) and
  `agent-adjusted` (a plan the agent edited by hand after a proposal). Any other
  value — a misspelling, `Automatic`, a number, null — is refused by name.
- A plan built in process is `automatic` by default, and its document states
  `provenanceSha256 = sha256("boardwise.layout-plan-provenance/1" + route +
  geometrySha256())`. The page has its own domain
  (`boardwise.page-layout-plan-provenance/1`) over its page geometry digest, so
  moving a module frame is sealed too, not only the merged drawing.
- A document written **before** this contract has no route and no seal. It reads
  as `reference-replay` — silence is not a compilation — and is written back with
  no new keys, so `load` → `dump` is byte for byte the old file. The real 054
  candidates are the regression.
- `draw compile`'s success JSON states `route: "automatic"`, `mode: "automatic"`
  and a `provenance` object (`mode`, `attestation: "self-consistency-only"`,
  `scope`, `sealDomain`, one seal per candidate, and the boundary sentence); each
  candidate/page entry carries its own `provenanceSha256`. A zero-candidate
  compile still carries only `recovery.route: "agent-adjusted"`: a failure is a
  manual route, never an automatic drawing.

**What the seal is and is not.** It detects *staleness*: a document whose
geometry was edited while its provenance stayed put is refused, which is exactly
hole568 D-1's re-sealed plan (edit a coordinate, recompute `geometrySha256`, load
as the compiler's own). The seal is a promise about the geometry the document
carries, so it is compared **whenever it is stated** — deleting the derived
`geometrySha256` (an optional display of that number) does not skip the check
(590B); a genuine automatic document that leaves the digest out still loads. It is
**not** a signature and **not** proof of authorship:
the algorithm is public and anyone willing to recompute every value can re-seal a
document. The seal also does not enter the geometry digest, so no plan this
repository has recorded moves its `geometrySha256` because of it, and `ok` in a
compile still means only "a legal candidate came out" — not visual or delivery
acceptance.

### The work order becomes a ChangePlan input (591)

hole568 D-4 measured that an agent-adjusted work order's `mode`/`status` had no
consumer: `nextCommand` was an argv line and `edit plan --move` never read the
file, so those fields could be changed to anything with no downstream reaction.
This is the one closed link, and nothing else consumes the order:

- `draw move-propose -o work.json` appends `--work-order work.json` to the
  order's own `nextCommand`, so the command it prints runs as it stands. An order
  printed to stdout names no file, and the engine's default document is the one
  570/571 froze, field for field.
- `edit plan --move --work-order work.json` reads the order **before the bridge is
  opened** and refuses by name (exit 5, no traceback, no editor read) when the
  file is missing or not UTF-8/JSON, is not the
  `boardwise.agent-adjusted-move/1` schema, does not say `mode: agent-adjusted`
  and `status: proposed`, or names a different group (same uppercase rule, item
  by item) or delta than `--designators`/`--dx`/`--dy`. The order is a
  *declaration check*: the group and the delta still come from the command line.
- A plan built from one states `route: "agent-adjusted"` at the top level of the
  ChangePlan, and `--json` adds `route` and `workOrder` beside the plan. A
  `ChangePlan` without one writes no `route` key at all — every document from
  before this field, and every plan whose producer states no route, keeps its
  exact bytes and round-trips byte for byte. When stated, the value must be one
  of 590's three (`automatic` / `reference-replay` / `agent-adjusted`); anything
  else is refused by name.
- **`route` is where the proposal came from, not that the move is right.** It
  does not skip the live guards (target free, wire redraw, netlist identity) and
  is not a quality proof: `mode` is a label on a proposal whose guards carry the
  judgement.

### Offline layout: the same order without a bridge (draw-offline-move)

An agent that already compiled a drawing has a `boardwise-layout-plan` and no page to
read. Two existing commands took one optional `--layout` branch for exactly that input;
neither is a second planner.

- `draw move-propose --layout <layout.json> --circuit <c> --presentation <p>
  --profiles <pr> --page-box X0,Y0,X1,Y1 --designators R1,R2 --dx 60 --dy 0
  --reason "<semantic reason>" -o work.json` writes the **v2** order
  (`boardwise.agent-adjusted-move/2`). `--evidence` and `--layout` are a required
  mutually exclusive pair: an order always names what it read, and an invocation
  with neither, or with both, is an argparse refusal (exit 2) before anything is
  read. The v2 keys are the offline disclosure: `evidenceSchema:
  "boardwise-layout-plan"` (the real kind, never V4), `sourceKind:
  "offline-layout"`, `source` = the layout path, `inputHashes` = sha256 of the
  four files plus the canonical `X0,Y0,X1,Y1` page-box text, `identity` = five
  `null`s, `coverage.complete: false` with `host-page-identity`,
  `target-free` and `netlist-identity` named. Both live guards stay `false`; the
  order proves neither. The v1 `--evidence` branch writes exactly the document it
  always wrote.
- `edit plan --move --layout <layout.json> --work-order <work.json> --circuit <c>
  --presentation <p> --profiles <pr> --page-box X0,Y0,X1,Y1 -o plan.json
  [--json report.json]` re-checks the five hashes against the bytes it reads,
  then plans with the **existing** `plan_wires` / `check_target_free` /
  `plan_islands` / `wire_op_from` over an adapter that only projects the layout.
  It refuses `--designators`/`--dx`/`--dy` (the order is the only statement of
  semantics), refuses a v1 order, a tampered hash, a missing `-o` (the after
  proof binds the plan file's sha256, so a plan printed to stdout has nowhere to
  put it), and never opens the bridge. Output: the `move-block` plan with
  `source.mode: "offline-layout"`, `source.evidenceSchema:
  "boardwise-layout-plan"`, `source.idKind: "layout-index"` (every `primitiveId`
  indexes the layout, not a host canvas) and `<stem>.after.json`
  (`boardwise.move-after-proof/1`, real `planSha256`), verified again after it is
  written. Exit 2 = an input or the order cannot be read; 5 = the order or the
  plan is refused.
- **`edit apply` refuses every offline plan**, before `_open_cli`, by **three
  independent source anchors**: `source.mode=offline-layout`, `source.idKind=layout-index`
  or `source.evidenceSchema=boardwise-layout-plan` — any one of them alone is
  enough, so deleting `mode` from a plan is not a way around the refusal.
  Deleting **all three** is not a way around it either: every structured id the
  projection invents is a `layout:part:` / `layout:seg:` / `layout:label:` /
  `layout:flag:` id, and the gate also refuses a plan whose moves, wireOps or
  attachment rows carry one. Only those id fields are read — never a reason, a
  value or any other text — so an ordinary host plan is untouched. The
  plan is readable, not executable: no host page was ever read to judge its target
  or its netlist. This is the offline boundary; `apply` still has no offline mode.

### move-block v2: single-part re-orientation (700V–700V3A)

A move-block v1 row remains a translation: no `moveVersion` or `to.rotation` is written,
and its document, preview and apply calls keep their old shape. A v2 row states
`moveVersion: 2` and a target `rotation` explicitly. The work order carries the same claim as
`toRotation`; it is a **LayoutPlan/file angle**, never the host API's raw angle.

The supported slice is deliberately narrow:

- exactly one unmirrored ordinary component, rotated by 0/90/180/270 degrees (modulo 360),
  with an optional grid translation. `(dx,dy)=(0,0)` is meaningful only when the angle changes;
- `afterInput` is mandatory, including when there is no affected attachment. The decision table
  may be empty only in that no-affected-attachment case. An affected attachment is `keep`, or a
  700AB `move-to` for a netlabel on the wire's far endpoint with a unique 5-grid
  `attachmentTargets` entry. `move-with-group` and direct-pin attachments are refused;
  an existing junction is refused unless 700AL can uniquely re-prove it from the after wireOps;
- the live planner converts the geometry's raw host angle to a file angle before planning. Apply
  converts the target back through the existing `editor_pose()` pair, and the stale/already-applied/
  postcondition checks compare that converted target. A v1 write never gains a `rotation` key;
- pins, body boxes and part-owned text rotate about the component origin. New pin tips and the
  paths already planned by the same v2 move are obstacles for later routes. `plan_wires` also
  rejects non-shared-endpoint tees and 180-degree collinear overlaps before returning; a node-free
  90-degree crossing is not treated as a short;
- every v2 plan, even one with no attachment row, needs a verified `<stem>.after.json` before
  apply. The proof rechecks the whole page's pin partition, wired state, NC, text, junctions,
  collinear overlaps and page constraints. A proof that is missing, stale or not ok writes nothing.

The evidence is offline LayoutPlan after-proof plus fake live plan/apply
(`tests/test_700v_repose.py`, `test_700v2_repose_after.py`, `test_700v3_repose_live.py` and
`test_700v3a_sibling_routes.py`, with main reviews under `evidence/700v2/` and `evidence/700v3a/`).
It is not a real-host, P5, native-art or visual acceptance. Mirrored parts, multi-part reorients,
CBB/netflag reorients and automatic whole-page repose are not supported. A label-bearing rotation
that leaves a vertical name or any other hard violation is refused, not cleaned up by deleting text.

### Declared wire paths and shared-trunk junctions (700Z / 700AB / 700AF / 700AL)

A v1 or v2 work order may state `wirePaths` beside `attachmentDecisions` + `afterInput`.
Each value is an orthogonal, duplicate-free point list drawn **point for point** by
`moveblock.plan_wires`; the planner never calls the router to repair a declared point.
The ordinary anchors are the translated (v1) or rotated (v2) group pin and the original
far endpoint (or keep anchor), and every plan still needs its recomputed after-proof.

700AB adds one attachment exception: a far-end netlabel may use `action: move-to` with a matching
5-grid `attachmentTargets` coordinate. The target is part of both the work order and the attachment
row, and the after projection translates that label's anchor and box to it. Keep / move-with-group
do not take a target. The legal stub-label fake-apply chain is covered; this is not permission to
move a label merely to avoid a wire defect.

700AF adds two **wire-endpoint** exceptions for declared paths only, with at most one per wire:

- a branch **starts** on the strict interior vertex of exactly one non-empty same-net sibling
  declared path. Dependencies must be rooted, acyclic and unambiguous. `layout_after_move` derives
  the corresponding existing `LayoutJunction` from the affected `pointsAfter` rows, so the T is
  declared rather than silently joined;
- a path **ends** on the existing endpoint of exactly one unaffected non-empty same-net host wire.
  A touched sibling's old endpoint, a foreign endpoint, an empty net name or ambiguous candidates
  are refused.

These exceptions never permit two polylines to share a positive-length collinear run. Foreign tees,
starts in the middle of a run, double-anchor changes and every other undeclared meeting remain
refusals; node-free 90-degree crossings and shared endpoints keep their old meaning. No ChangePlan
or after-input schema field was added.

700AL opens the same declared-path entry to a **v1 multi-part translation** and covers existing
junction migration. A before T is not translated by coordinate guesswork: every participating wire
must be affected, and exactly one after T must re-prove the same non-empty net and the same
participating-wire set. Missing, ambiguous, foreign-net, mid-run or unaffected-wire-spanning
candidates refuse. Unaffected junctions stay in order, the migrated T replaces the old one, and a
700AF-derived T is appended only when absent.

The minimum composite proof moves R1/R2 together with their internal wire, keeps two boundary
labels, replaces one power flag, migrates one existing T and preserves one NC plus all
reference/value/NC text. It runs work order → `edit plan --move` → after-proof → fake `edit apply`,
with two part writes, four wire redraws and exactly one save; an after-live NC short refuses the
save. `evidence/700al/after.svg` and `after.png` are diagnostic previews inspected separately, not
native-host visual acceptance. This does not generalise to arbitrary junctions, multi-part
rotation, automatic trunk routing or a real editor.

Focused evidence is 148 passed across `test_700af_shared_wire_junctions.py`,
`test_700ab_attachment_move_to.py`, `test_700z_agent_wire_paths.py`,
`test_700v3a_sibling_routes.py`, `test_700v2_repose_after.py` and `test_700s2_move_after.py`.
The P5 offline after-proof (`evidence/700af/p5/result.json`) reports 32 required pins + 2 NC with
partition equality, zero hard violations and a declared FB_SENSE junction at `(1005,335)`.
**Shared-trunk live apply, a real host, native art and final delivery are not covered by that
sentence.** The diagnostic visual verdict is recorded separately under `evidence/700af/`.

### Measured target-pose text and pin typography (700AG)

A v2 after-proof may fill a reference/value row that the **target pose** has measured but the before
LayoutPlan never carried. `agentadjusted._target_text_rows` calls the existing
`textmetrics.symbol_rows` with the target origin/pose and the CircuitSpec value;
`layout_after_move(target_texts=...)` appends only a `(part_id, kind)` missing from before. Existing
rows are not replaced, direct calls without that optional argument keep their old behaviour, and a
non-v2 plan, an unmeasured pose, a missing profile or a missing circuit part contributes no text.
The proof verifier recomputes those rows from the same after-input, so a stored text addition cannot
be smuggled past it.

`engines.svgpreview` uses the same `textmetrics.pin_rows` as readability for a calibrated pin. A
measured `pinNumber` replaces the generic `tip+(4,-3)` number; a pin measured only for its name
keeps the generic number rather than losing chip text. An uncalibrated profile keeps the old SVG
bytes. These are measured-box diagnostics, not a native editor export and not permission to invent
an offset for another pose.

The focused suite is 178 passed, including the 700AF shared-junction and prior wirePaths/apply
neighbours and the SVG preview contracts. `evidence/700ag/calibration.json` records the existing
native SVGs and the offsets derived from their actual text/pin coordinates. The calibrated P5 run
has no U4/R7/R8/LED_K/SEC_GND hard violation, but its whole-page proof is still refused by the two
U5 text overlaps that are byte-identical before and after this local move. The independent verdict
is **feedback-island visual pass with the whole-page baseline not cleared**
(`evidence/700ag/independent-visual/VERDICT.md`); it is not whole-page, native-art or live acceptance.

### Moving a functional island to make direct stubs (700AH)

The existing v1 `moveblock` attachment path can translate a functional island without inventing a
new router. For the measured U5 case, the agent declared `(dx,dy)=(50,15)`: LED_K / PGND / COMP use
`move-with-group` on their verified one-pin, straight-stub, one-attachment shapes, while LED_A uses
`keep` because its before carrier is bent and is instead redrawn with `wireRoutes: straight` to its
original label anchor. The target is U5 `(655,290)`, with four 30-unit horizontal connections.

`evidence/700ah/result.json` records `reviewOk=true`, a whole-document proof recomputation, 32
required pins + 2 NC with partition equality, no hard violation, no lost text or label, and seven
production refusals covering a bent move-with-group stub, a missing decision, a target on `keep`, a
missing owned attachment, a mismatched keep anchor and proof/plan tampering. The U4 feedback island
and SEC_GND are byte-identical. The independent verdict is **U5 visual pass, whole-page baseline
rejected** (`evidence/700ah/independent-visual/VERDICT.md`): SEC_GND text crosses the right page
edge and R9.1/R7.1 read as “11”. This is an offline agent-adjusted receipt, not whole-page visual,
native-render or live-apply acceptance.

### 548C3 / 548C4 public contracts on compiled pages (2026-11-08)

Two behaviours are public contracts now, not incidental fixes. Both are offline: neither was
exercised on a live canvas, and neither changes the automatic whole-page claim.

**Page port members resolve by the symbol's own pin ruler (548C3 ②).** A page port written as
`<ref>.<token>` is resolved through `readability._profile_pin_ruler` — pin number first, then
pin name — into that symbol's own pin number, and only then looked up in the pin-number keyed
point table, so `J1.VCC` reaches `J1.1` when the symbol names pin 1 `VCC`. A token the symbol
does not carry is a grammar failure whose detail names the member, the symbol and its pin table
(`J1.NOPE` → `symbol 'LCD' carries no pin 'NOPE' (the symbols pins are 1/VCC, 2/GND, …)`).
There is no prefix guessing and no second ruler.

**A page fallback label draws its own horizontal carrier bar (548C3 ③).** When a page adds a
fallback label for a net the module leaves unnamed and the library carries no flag symbol for,
the label no longer adopts the module's own wire as its carrier (the host would name every wire
through the anchor point, pressing value rows and turning short vertical runs into vertical
names). If the anchor rides a module wire, the page draws a horizontal bar of its own:
candidates are the compiler's existing straight stub ladder
(`drawapply.LABEL_STUB_LENGTHS_STRAIGHT`, 40…240, short to long) × member pins ordered by port
facing × the two horizontal directions; an existing same-direction stub is continued from its
far end, so one straight line is drawn once. Bar body, name row and label box all have to clear
the occupied keepout set. Vertical bars are never drawn (S-20 / `name-row-vertical`). No new
thresholds, no coordinate search.

**Texts that collide with labels get a bounded repair round (548C4).** When the readability gate
reports `text-overlap` between `texts[i]` and `labels[j]`, the compiler adds exactly the
gate-named label boxes to the text wall set and rebuilds that variant, up to
`TEXT_LABEL_REPAIR_ROUNDS = 4` rounds (`_build_one_variant`'s `extra_text_walls` /
`text_repair_round`; the same shape as 148's name-row escape ladder). A page with no such
collision runs 0 rounds, so its geometry stays byte-identical. Collisions against `parts[...]`
are not on this path: there the pitched distance leaves no free side, and enlarging the wall set
cannot move the part.

**What these two contracts do not allow.** They are not permission to name ground or power nets
with network labels: the delivery red line (ground and power use flags) still stands, and how
each split-ground neighbourhood states its name (548C2 ①) was ruled on 2026-11-08 — no network
labels, flags may be added to the library — and is carried by the separate 548C7 batch, which has
not produced a candidate yet. 548C4's B3 (a non-wire statement for 3V3), native/live execution and
automatic whole-page drawing remain open.
The permanent C3 regression covers module compilation and `_module_ports`; the final assembled-page
gate remains outside its positive coverage.

Permanent regressions: `tests/test_548c3_page_port_members.py` (positive paths through
`_compile_modules` and `_module_ports`, plus a strict xfail recording that the 547A island still
refuses the page budget) and `tests/test_548c4_text_label_repair.py` (B1 passes and the baseline
geometry does not move). Mutation evidence: inverting `preferred` in `pagecompiler._module_ports`
reds the C3 regression; setting `TEXT_LABEL_REPAIR_ROUNDS = 0` reds the C4 regression. Evidence
under `evidence/548C3/`, `evidence/548C4/` and `evidence/548R/`.

548C5 did not establish a long-value pitch capability. Uniform widening and per-part pushing both
exceeded the two-dimensional `near_limit=300`; the production attempts were restored byte-for-byte.
Its strict xfail recorded that boundary until 548C6 made it XPASS. The independently reproduced
injected-seat probe proved only that downstream routing could accept a two-dimensional band; it was
never an automatic capability.

**Single-module two-dimensional branch seats are a rescue round (548C6).** When both the ordinary
constructive ladder and 119's widened round produce no candidate, and before 201B's topology search,
the compiler retries its own spacing/pose ladder with `_seat_branch_stack`. For an eligible
`(owner, direction)` sibling group, it measures each part's body and left/right `_line_boxes`, computes
the lateral pitch required by those real boxes, and checks that continuing to spend the escape axis
would exceed `near_limit`. It then keeps each member's `rung.base`, assigns distinct line coordinates
on the compilation grid, re-runs `_dodge_foreign_pins`, and rechecks near, part overlap and the text
ladder. Any failure rolls back the whole group.

The pass is deliberately narrow: locked/chain-owned relations, stated service intervals, shared-pad
shunts, declared same-line/sibling orders and groups owned by `_share_one_bay` are excluded. Reseated
members are excluded from both `_share_one_bay` and `_align_branch_lanes`, so a later pass cannot
silently undo the seats. The rescue has its own `CompileResult`: accepted candidates join the real
result, while its refusals stay a count plus first-reason note instead of doubling the constructive
variant counters. Multi-island pages do not enter this round. A page that already compiles never
enters it either, which is the structural zero-move guarantee for 547A, B1 and the CH34 pinned pages.

This does not wrap, shrink or hide text, split functional islands, relax page/near/hard gates or copy
probe coordinates. B2 now has a production-generated hard-zero candidate with all 26 nets connected,
no shorts and complete long value rows; the separate 3V3 power-flag finding remains 548C2①/B3 work,
not something C6 claims to solve. Permanent coverage is in
`tests/test_548c6_two_dimensional_seats.py`; `tests/test_548c5_text_pitch.py` is now positive after
the measured strict XPASS. Main-agent mutations disable the rescue and remove the new dodge, and the
final SVG/PNG and independent netlist readings are under `evidence/548C6/`.

**The dodge is followed by a final leg+tail pin check (548C6R).** The bounded walk inside
`_dodge_foreign_pins` can exhaust its reach while a foreign pin remains on the branch's tail. The
two-dimensional seater therefore reuses the same `_foreign_pins_on_run` ruler after dodging and checks
both `anchor → shared root` and `shared root → other pin`. Any residual foreign pin rolls back the whole
sibling group; “the dodge ran” is not accepted as proof that the run is clear. The original dodge's
return contract and GAP/near/page/text gates are unchanged. The permanent tail regression first failed
with a real `C1.2(GND) × S2.2(3V3)` coincidence, then passed after the fix; normal B2 geometry and the
legal leg-dodge control are unchanged. Evidence and the main-agent mutation are under `evidence/548C6R/`.

## Flag and naming rules on compiled pages (060–074)

After 057 landed pages, xianyuyijinban ruled five drawing conventions on the
live renders; they are compile-time hard constraints, written up as R6–R10 in
`docs/schematic-conventions.md`. The visible consequences on any compiled page:

- capacitors hang on their owning pin's physical side (input cap by the input
  pin, output cap by the output pin — even when the symbol duplicates the pin
  on the far face);
- same-role pins on opposite faces of a body join **by name** (a short stub
  with a flag or label each), never by a wire across the part;
- every power net carries at least one flag, flags are always vertical
  (0°/180°), and a wire on a flagged net carries no text name of its own;
- a flag lead never crosses a foreign net's conductor — the compiler rejects
  such a candidate outright and reports `layout-unsat` rather than shipping a
  crossing.

The apply report's `verification.nets` and the readability evidence are what
prove these held; the renders under `evidence/074/` show the before/after.


## 落图 SOP（自 SKILL.md §3.3 迁入，2026-10-06 减重 124）

053 阶段 B 的编译器离线算出**画法**（`LayoutPlan`：器件+姿态+折线+旗标+文字 bbox，
`engines/drawcompiler.py`），054 把一张画法落进编辑器的一页。三条命令：

```bash
boardwise draw compile --circuit C.json --presentation P.json --profiles LIB.json \
    --page-box 0,0,1170,825 --out outputs/054_x/previews      # 离线：ranked 表 + 四分类 + SVG
boardwise draw plan    --circuit … --presentation … --profiles … --page-box … \
    --page <uuid> --project test --lcsc R1=C25744 --out plan.json   # 一候选 → ChangePlan
boardwise draw apply   plan.json --project test \
    --circuit … --presentation … --profiles … --layout <cand1.layout.json> \
    --render render.png --json apply.json                     # 真机：守卫 → 落图 → 回读 → 保存 → 出图
```

同族另外两条，别漏：**`boardwise draw lint --page …` 是落图之后的机器闸**（只读，111 起；
真机快照或 `--snapshot` 捕获件都吃。P1 的 48E/20W/21I 验收基线就是它量的——**画完一页
先过它再交付**）。谓词以 `engines/drawlint.py` 的 `PREDICATES` 为机器源，这里逐项列全
（568A-H3：本节曾写「九条几何谓词」，568-A 实测当时已在跑 17 条——本批再加 2 条 = 19 条；
`L11-part-overlap`、`L11-rail-without-flag`、`L5-wire-rail-conflict` 与 L12 三项当时连
模块自己的表都没列）：

几何闸（16 条）：`L1-text-on-wire`、`L2-text-on-text`、`L3-text-on-part`、
`L4-wire-through-part`、`L5-duplicate-annotation`、`L5-wire-multiname`、
`L5-wire-rail-conflict`、`L6-wire-crossing`、`L7-label-wire-clearance`、
`L8-flag-orientation`、`L9-board-fill`、`L10-out-of-bounds`、`L11-part-overlap`、
`L11-rail-without-flag`、`L13-non-orthogonal`、`L13-crossing-budget`；
仅网表闸（3 条，只有把 `sch.netlist` 交给这一轮才跑——没给时它们的沉默不算电学一致）：
`L12-two-pin-same-net`、`L12-ground-supply-pin-short`、`L12-ground-flag-absent-from-netlist`。

**replay 形状、skipped 与 bodies 口径（593 / W-L）**：`draw lint --snapshot` 的输入必须是
`sch.geometry` 形状的 JSON——根是对象，`components`/`wires`/`pins`/`netlabels` 是列表
（旧捕获可缺省），`bboxes`/`meta` 是对象，图元 entry/state 是对象，坐标（含 wire `Line`
与 bboxes 四角）是有限数，且至少有一个可检图元（sheet 框也算）；否则 exit 2 具名拒绝，
不再对 `{}` 或坏坐标打 `0 error / 0 warn / 0 info`。`--bodies` 同时接受
`{"bboxes": {id: box}}`（`sch.geometry --params {"bboxIds": …}` 的原样答案）与裸映射；
box 为四元组或 `{minX,minY,maxX,maxY}`，长度不是 4、缺键、非数/bool、NaN/Inf、倒盒一律
具名 `ValueError` → exit 2，绝不静默丢成 0 盒。没给 `--netlist` 时 L12 三项、测量盒未覆盖
全部 part 时 `L11-part-overlap` 记入 skipped：stdout 不再称 clean（有 findings 时也附
「未跑项/未完整检查」），`--json` 增 `skipped`（谓词名）与
`bodies{provided,count,measured,parts}`；材料齐全的合法 clean 页文案与退出码不变。
<a id="live-lint-thresholds"></a>

**S-08/S-11 的两条硬闸（589 / W-Q）**：`L13-non-orthogonal` 逐子边判斜线——判定单位是
`Wire.segments`（实际画出的子边，与渲染的 `<polyline>` 同读法），任一子边 x、y 同时变化即
ERROR，finding 点名 wire、子边两端坐标与 S-08；水平、垂直、零长段不报，折线只报斜的那一段。
`L13-crossing-budget` 给 S-11 的 2% 补上分母——distinct crossing site（同一 unordered pair
在 `L6_CLUSTER_GAP` 内合并，与 L6 同一把尺）除以本轮实际参与检查的导线段数；
**页级 ERROR 的条件是 `cluster_count > max(3, 0.02 × 段数)`，即同时严格超过 3 处和 2%**
（589B：`max(L6_PAGE_WARN, 0.02 × segments)`），message 同时给出 sites、segments、2% 的
计算值、实际采用的阈值（下限还是比例赢）与实测比例。2% 在大页上照常收口（例：21 site /
1000 段 = 2.10% > 20 处额度 ⇒ ERROR），小页退到 3 处的绝对下限（3 site / 102 段 = 2.94%
不报、4 site / 102 段 = 3.92% 报）。旧的 `L6-wire-crossing` >3 site 页级 WARN 与逐簇
WARN/INFO 原样保留，两者是独立 finding，不许用新 ERROR 顶掉旧 WARN。
**这个下限是通用规则，不是 P24 特例**：验收页 P24 实测 2 site / 27 段 = 7.41%，按纯 2%
会被判废（证据 `evidence/589/P24_s11_conflict.txt`），它只是"需要下限"的证据；P24 不特判，
同一页到 4 处仍报。阈值常量（`S11_CROSSING_BUDGET` = 0.02）未改。
（上面 P1 的 48E/20W/21I 是 111 时的读数；589 加了 S-08/S-11 两条硬闸后，同一份 P1
快照的 ERROR 计数会增加，旧读数只作历史对照。）
**168 的严重度口径**：人手页/既有页只观察提醒——L8 横放旗标（90/270）报 INFO，
不进退出码（`FLAG_VERTICAL_ROTATIONS` 仍是 {0,180}，横放仍要报；非直角斜置如 45°
仍是 ERROR）；生成器产出的页不受影响，它的旗标朝向闸在 `draw apply` 的⑮核对，
不在这条只读谓词上）；
**`boardwise draw propose`**（109 A4，纯离线）把一份 DesignIntent 合同提成
PresentationSpec 草稿（模块清单 + flow + 角色），是「意图 → 画法」这条链的入口，
compile/plan 的 `--intent PATH` 消费同一份合同（见下）。

**支路顺序的三个来源（095 A4 起）**：`power-entry` 画法里「哪条支路贴入口」按
`PresentationSpec.modules[].branchOrder` > **DesignIntent 合同** > 位号序 读；后两者都
没说话时与 088/088b 逐字节一致。合同侧读 `decisions[subject=<支路>]` 的 prose 或
`blocks[].kind`（写明 `tvs`/`clamp`·`钳位`/`泄放` 才算），原文 + 出处 + provenance 进
绑定 evidence，`ai_asserted` 照走但标注草稿。**声明与合同不一致 → `circuit-invalid` 拒绝、
两个来源的原文并列**（谁错人裁，不会自动二选一）。`draw compile` / `draw plan` 用
`--intent PATH` 把合同交给编译（`dc.compile(..., intent=…)`）；**只认显式路径**——编译发生在
读工程之前，用户级默认落点 `<home>/design-intent/<projectUuid>.json` 那时还没有 uuid；
页级（057）路径本批不读合同，给了 `--intent` 会明说没读。

<a id="measured-symbol-profiles"></a>

**落图前必须先有"实测符号库"**（本批最关键的一条工序，C1/C2 都是这么过的）：
编辑器**不提供**库符号几何的读接口（`lib.symbol.get` 明说 no geometry），所以
`--profiles` 的那份库要**先在真机上量**——在临时页上放一颗真器件（`sch.place_component
--params '{"lcsc":"C25744","x":400,"y":300}'`），读 `sch.component_pins`（引脚偏移 + PinLength）
和 `sch.geometry --params '{"bboxIds":[<id>]}'`（实测外框 = body），删掉这颗探针件，
再把量到的数字写成 `SymbolProfile`（`source` 里写清量法与出处）。
实测：C25744（0402 10k）引脚 ±20、body ±10.5×±4.5；C1525（0402 100n）引脚 ±20、body ±10.5×±8.5。
拿**竖排 ±50** 这类没量过的 profile 去落图，引脚回读必然点名不符（C6 现场）。

**apply 的执行序**（`_draw_apply_flow`）：① 页（`--page` 或 `--new-page`；plan 未绑页又没给页 → exit 5；
**plan 已绑页或已给 `--page` 时再给 `--new-page` → 显式拒 exit 5**，绝不静默落在绑定页上——143d）
→ ② 守卫（双 spec 摘要 + 布局摘要 + 库几何表 + 页身份；**显式** `--expect-census` 也在这关）
→ ③ 探针（plan 自己的 postconditions，双证齐全 = `already_applied` exit 0 零写入）
→ ④ 页既不是 plan 成品也不是 plan 基线 → `canvas_changed` exit 4 零写入
→ ⑤ 位号池（页面 ∪ 工程导出）→ ⑥ 放件 → ⑦ **写 Value**（055 起：plan 用 `valueKey` 逐件
声明，无 key/无值**不写不报**；`sch.set_component_attribute` 既有通道零新增）
→ ⑧ **引脚回读**（容差半格，同一把 geometry 读同时做值回读；引脚不符、值写不进/回读不符
**都在拉线前**停住 exit 3）→ ⑨ 走线（`net` 承载网名）→ ⑩ 旗标（180：**地旗**按库符号
`Ground-<net>` 走 `sch.place_component`，库无同名符号或**电源旗**回落 `sch.place_power`；
回落与「两族同形」写 plan notes，不拦、不改严重度）→ ⑪ 双证回读
（活网表按**本 plan 自己的引脚**判分区；页面外同名同网只报 `sharedWithOutsidePins`）
→ ⑫ 范围（无删除 → 导出新鲜）+ findings 分级拦（ERROR 必拦 / WARN 需 `--force` / INFO 只报告）
→ ⑬ 保存（`saved_unverified`，要 `saved_verified` 得走 `boardwise persistence` 的关闭重开）
→ ⑭ `export.render` 出图（`already_applied` 也出图：图是证据不是写）
→ ⑮ **旗标朝向核对**（坑 42 的手法、坑 43 的事实）：出图时一并要 `format=svg`，解
`c_partid="netflag"` 组逐颗读"连接点 → 字形往哪边伸"，与 plan 里每颗旗标的 `rotation`
对表；GND 与 PWR-* 两家自然姿态相反，离线预览画的是统一约定盒、看不出这个差
（照抄姿势与判据见 `outputs/064_railflag/`）。

退出码：**0** 落图并被双证确认（或 already_applied 零写入）/ **2** 承诺的效果不在（写被拒、
保存被拒、range/旗标数不对、findings 仍被拦：ERROR 有、或 WARN 有而未给 `--force`）/ **3** 页状态不可陈述或回读不符（超时、拔 daemon、
引脚/值回读不符、postconditions 不满足——**在拉线前**停）/ **4** 守卫拒绝（摘要 stale、库几何变了、
页不是 plan 的、画布被动过、位号被占、半成品件在页上）/ **5** plan 或输入不可用。

幂等与 stale：`draw apply` 同 plan 再跑 → `already_applied` 零写入（C4）；手工动过画布再跑 →
exit 4 零写入（C5）；库几何不符 → exit 4 零写入（C6，写前那条腿用 `--profiles` 的库文档，
编辑器侧那条腿只能靠放完后的引脚回读，所以它是 exit 3 且件已放）。

**053R：`attributeMoves`（可选，公开计划的一部分）**。plan 的 `change` 里可以带一个**可选**数组，
声明「哪几行属性文字要挪到哪里」，每一行是 `{"moveVersion": 1, "owner": ..., "role": ..., "to": {...}}`：

- **空态就是旧行为**：没有 `attributeMoves` 键（空列表也不写这个键）时，plan 的字节、apply 的动作序
  （不调 `sch.list_attributes` / `sys.probe` / `sch.move_attribute`）、CLI 参数、退出码和报告字段
  全部与 053R 之前一致；报告里也不会出现 `attributeMoves` 段。
- **行级版本只认 1**。`owner` 只许 `{"kind": "part", "specId": <本 plan 放置的 specId>}`
  或 `{"kind": "wire", "index": <draw_wires 的非负下标>}`；`role` 只许 part 的
  `reference`/`value` 与 wire 的 `net`；`to` 只许 `x`/`y`/`rotation`/`alignMode` 至少一项，
  数值有限、`alignMode` 1..9。**任意 `primitiveId`、key/value 改写、可见性、字体、颜色或额外键
  一律在读计划时按名拒绝**，不会转发给宿主，也不会被当成"没写"悄悄放过。
  每行**必须显式写 `moveVersion`**：缺失即读计划时拒绝（053R 的行内必填合同，parser 不替行补 1）。
  只有程序里构造 `PlanAttributeMove` 时该字段默认 1，序列化输出仍照写 1。
- **053U：`moveVersion: 2` 才许 `to.valueVisible`**（严格 bool），且只许 wire 的 `net` 行——
  这是"保留 NET、隐藏多余同名文字"的唯一入口：只改那一枚 ATTR 的 `ValueVisible=false`，
  **不清空导线 net、不删 ATTR、不跨脚拉线**，宿主 netlist 必须逐字节不变。它可以单独构成
  一次隐藏（`to` 只有 `valueVisible` 也算"至少一项"）。part 的可见性、非 bool、未知版本、
  版本 1 里出现的 `valueVisible` 一律读计划时拒绝。隐藏完成的幂等探针核对该行
  `valueVisible=false` + 父级/net 不变（**不再**要求它可见）；显示仍要求可见。旧版本
  计划的行、序列化字节与 apply 调用序不变。
- **apply 怎么定位**：父级取这一趟**实际放置**返回的 id（part 的 primitiveId、线段的
  `sch.place_wire` uuid），目标文字从页面自己的属性表解析——part `reference` 用页面回读的
  **实际位号**，part `value` 只认父级下**唯一**有坐标且可见的 `Name` 行，wire `net` 认父级下
  `key=Name` 且值等于该 wire 网名的唯一行。候选缺失、多候选、调用失败或回读不符 → **停**（exit 3），
  现场保留、不清理、不回退折线、**不保存**。
- **只有非空 moves 才做写前能力检查**（`sch.list_attributes` + `sys.probe` 查
  `sch_PrimitiveAttribute.modify`），宿主缺 API 在**器件写入之前** exit 4；检查只证明 API 面，
  不冒充移动成功。空 moves 一次多余调用都不发。
- **幂等**：带 moves 的 plan 再跑时，`already_applied` 之前先读**整页 ATTR**逐行核对
  role/内容/可见性和 `to` 声明的字段；同一条 move 多候选、两条 move 共用同一行、`readErrors`
  非空、坐标/姿态不符都**不算**已到位——文字没挪过去的页面不会被当成"已完成"而跳过移动。
  这一步**只读**，探针本身从不移动文字。
- **053R 时这批不生成它**：`attributeMoves` 最初由一次性合成计划提供，compiler/readability/label
  stub 当时未改，也不决定布局；P22 的合成计划是一次性探针，不是自动布局能力。053S 起由显式
  规格开关生成，规则见下节。

**053S：`textPlacement`（可选顶层开关）——编译器生成 `attributeMoves`**。唯一的非缺省值是
`"native-attr"`；**不写这个键 = 与 053S 之前逐字节相同**（spec 不写 `textPlacement`，plan 没有
`attributeMoves` 键，apply 不调 `sch.list_attributes` / `sys.probe` / `sch.move_attribute`）。
未知值、非字符串、把坐标塞进这个键一律在读 spec 时按名拒绝；pagecompiler 切模块时把它原样
传给每个模块的子 spec。它要求宿主/connector 具备 ATTR 能力（053R 的写前检查），没有能力时在
写任何器件**之前** exit 4，不会静默退回旧画法。

开启后编译器自动生成三类移动（不启用就一个都没有）：

- **器件文字**：`layout.texts` 的 `reference` / `value` 以 `LayoutText.x/y` 为目标（缺省用 bbox
  中心），只写 x/y，不发明 rotation / alignMode。`partTexts` 指定侧的器件即使符号声明了自然
  锚点也走编译器的候选侧阶梯——015S 的声明因此在画布上真正生效；文档没点名的器件仍沿用自然
  锚点，不生成"挪到原地"的空移动。
- **网名**：最终 wires 稳定**之后**（`_drop_covered_runs` / `_cut_at_flag_attachments` 已跑过），
  按 `LayoutLabel` 的 anchor/net 找 `is_label_wire` 的承载线，生成 `role=net`、目标为 label
  bbox 中心的移动。下标取**落地计划里的最终下标**，不拿 layout 的陈旧下标。
- **歧义不猜**：一个 label 找不到承载线、有两根承载线，或两个 label 落在同一根线上，`draw plan`
  以 `DrawPlanError` 明确报 native 标签歧义并拒绝出计划——不挑第一枚、不额外调用
  `createNetLabel`。本批不去重连续多段同名、不禁弯、不改旗标；CH343 这类页面若撞歧义就是
  **不落图**，所以本批不宣称 CH343 已完成。
- 数值目标与移动后的回读核对仍走 053R 的 apply 合同（唯一可见 `Name` 行、坐标/姿态逐行核对、
  不到位的页面不算 `already_applied`）。

**053T：一条连续导线只印一个网名、native 只走直桩、文字按真实盒子建模**。`textPlacement` 不变，
`native-attr` 开启后行为收紧，不开时旧 candidates / labels / plan 逐字节不变：

- **连续段只留一个名**：`LayoutLabel` 多了可选 `textMode`（缺省不序列化、不进 geometry digest）。
  编译在 readability 与 geometry hash **之前**按现有 segments 的同网连通分量筛标签：共享端点、
  或一段的顶点落在另一段上（T 接）算连续，连续的只留第一个名；**同网不等于连续**——断开的同网
  各留一个（Type-C 的可逆脚就是这种），本批绝不为了合并而加线。053V 起再由可见性 pass 把这些
  断开的同名收敛成"一枚显示、其余隐藏"（见下节）。
- **被省略的标签必须本来就有导体**：anchor 不在本网任何导线上的标签原样保留；旗标覆盖的网名
  不走该筛选，也不产生 attr 移动。
- **native 短桩只走直线**：候选阶梯里折线（099f 三折、r19 四折、r23 near stagger）在 `text_mode`
  为 native 时整段不提供；四向直桩全被挡就照旧拒绝，不借折线通过。名字行、owner/其它文字
  碰撞与 `nameCarriers` 都按**保留标签自己的 bbox**（ATTR 打印的位置）量，不按导线中点盒。
- **readability 读真实盒子**：native 标签的名字行取 label bbox（水平 ATTR），不再额外造一个
  导线中点的幽灵 Name 行，也不再用导线方向判竖排；旧 labels / `_named_wire_rows` 行为不变。
- **降级文案**：native 页面的 downgrade 说"wire 承载网名 + ATTR 移字到哪里"，不再声称当前 V4
  的 ATTR 不可用（029 只描述旧宿主）。
- 页面路径要把 `textMode` 一起搬到页坐标（`pagecompiler` 的两处标签拷贝），否则 native 页面会
  静默退回旧画法。
- 实测边界（`evidence/534t/`）：CH343 v45（v44 布局 + `native-attr`）页级 compile 出 4 个候选、
  `legality=0/findings=0`；`draw plan` 在 D- 的两个可逆脚名字行相距 8.5（L5 的 20 下限）处
  **拒绝出计划**，四处候选一致。那是 USB 回环/旗标那批的活，本批不修、不落画布。

**053V：每个模块视图每网只显示一个名，重复名用 `valueVisible: false` 隐藏**。053T 只合并
**连续**段；断开的同网（Type-C 可逆脚）各留一个名，因此仍可能有两行相距 8.5（L5 下限 20）。
053U 已实测：导线 net 不动、只把该行 `Name` 的 `valueVisible` 写 false，宿主 netlist **逐字节不变**。
本批把两件事接起来，`textPlacement: native-attr` 下的行为再收紧一层；不开开关仍逐字节不变：

- **每模块视图每网一枚显示名**：`LayoutLabel.text_mode` 新增 `"native-hidden"`。053T 的物理连通
  去重照旧先跑；之后在同一次模块编译视图内，把该网其余（**不连续**）标签标为 `native-hidden`。
  相关标签仍留在 plan 里——导线继续带该网名、同一名字跨岛仍按名合并——**不清 net、不删标签、
  不跨可逆脚补线**，只是不印字。
- **显示项怎么选**：取 **label bbox 中心离该承载段离开的 pin 更远**的那一枚（即更长更清楚的桩），
  同距离按原顺序（`max` 取第一个），因此 5 单位短桩不会挤掉长桩的名；判定是量出来的，不是猜的。
  pin 由 plan 自己的线段读出：承载段起点是 pin，标签 anchor 是远端，所以取该段离 anchor 最远的
  端点。
- **隐藏项的形状**：`native-hidden` 生成 **version 2**、`owner.kind="wire"`、`role="net"` 的
  `to = {"valueVisible": false}`（无 pose——行留在宿主原地，只改可见性）；显示项仍 version 1、
  移到 label bbox 中心。两种行的 wire 下标都取落地计划的**最终**下标，一 label 一线，重复候选
  照旧拒绝（native 标签歧义）。
- **隐藏项不是墨**：不产生文字盒、不算 `nameCarriers`、不参与 owner/其它文字碰撞；readability
  不再为它造默认中点的幽灵 Name 行、不拿导线方向判竖排、`_text_boxes` 不把它的 bbox 当文字障碍。
  **导线净空与直桩规则照查**（承载段仍要直、仍要过 `_label_stub_candidates` 的净空阶梯）。
- **降级文案**：隐藏标签的 downgrade 说"wire 承载网名 + ATTR 的 `valueVisible: false` 隐藏
  （本模块视图只印一次）"，不说 V4 的 ATTR 不可用（029 只描述旧宿主）。
- **边界**：旗标网维持原例外（旗标名字，不产生 attr 移动）；anchor 不在本网任何导线上的标签不被
  本 pass 挑动。未写 `textPlacement` 的规格仍无 `textMode`、无 `attributeMoves`，plan 与 geometry
  digest 逐字节不变；`pagecompiler` 继续把两种 `textMode` 一起搬到页坐标。

**LDO（C3）现场有两条真机事实，照坑 33/34 走**：真机 AMS1117 符号的 VIN/VOUT/GND 全在**同一侧**
（外加一颗重复 VOUT），`ldo` 文法的默认"in 左 out 右"**无合法姿态**——要么按坑 33 用
`sidePreferences`（这是一个**说明**"下面那条输出支路"，不是"输出在下方"），要么换一颗符号；
另有坑 34：本仓库 facts 要求 AMS1117 输出 ≥22µF（053 场景值 055 起已同步为 22µF），拿 100n
输出落图 `decap-required-caps` 会涨 finding、`draw apply` 按 036 规矩**拒绝保存**（图落好了、没落盘）。

**715A：LDO 的 IN/OUT 脚名只在 LDO 文法内归一化为 VIN/VOUT**。`grammar/ldo.py` 用局部 profile 副本处理无冲突别名，公共 `ROLE_BY_PIN_NAME` 仍保留 IN/OUT 的方向角色，显式冲突 `electrical_role` 不被覆盖；别名与既有 VIN/VOUT 分落不同网时仍按同角色分裂拒绝。固定地 `_fixed_ground_profile` 与别名证据分开。真实 LDO3（1=GND、2=OUT、3=IN）以解析器原始 UUID 为 profile 键，旧代码 0 候选、新代码 1 候选，9/9 已接脚、三组导体、hard/grammar 为空；邻域 161 passed / 2 skipped，分别移除 IN、OUT 映射均 3 failed，恢复后 6 passed 且 SHA 一致。回归 `tests/test_715a_ldo_supply_aliases.py`，证据 `evidence/715a_draw/REPORT.md`。这是离线角色绑定能力，不替代符号实测、视觉或真机验收。

**715B：别名与既有同名脚同网仍是一个节点**。IN 与既有 VIN 同 SUPPLY、OUT 与既有 VOUT 同 REG 各得到 1 候选，10/10 已接脚、三组导体、hard/grammar 为空，证据同时含 IN/OUT 别名与 `one role, one node`；异网拒绝不变。全部 8 条通过，邻域 **163 passed / 2 skipped**；分别移除 IN、OUT 映射均 **5 failed / 3 passed**，两条新同网用例均参与变红，恢复后 8 passed 且 SHA 一致。生产未改，证据 `evidence/715b_draw/REPORT.md`。这是离线同网/异网合同，不替代其它 LDO、视觉或真机验收。

**715C：真实 LDO3 的离线视觉闸为 fail**。匿名裁图经独立盲读，VCC_5V 与 VCC_3V3 缺旗、网名和电压不可辨，输入来源与外部去向不清，且 GND/IN 脚号误读。保存的两条 `LayoutEvidence.grammarFindings` 与未注入 grammar_checker 的 `readability.check` 空列表是不同证据面；`LayoutEvidence.verdict=pass` 只表示 hard_violations 为空，不表示视觉通过。P44 为 P1=105/105、P2=GND 1/电源旗 0、P3 最大 excess 20、P4=370×20。715A 勘误在 `evidence/715a_draw/ADDENDUM-715C.md`，完整证据在 `evidence/715c_draw/REPORT.md`。当前不端图、不写真机，下一批先解决有依据的电源旗 profile 与轨名。

**715D：补旗并不自动消除视觉歧义**。VIN/OUT 与保留 VCC_5V/VCC_3V3 的具名旗均使 saved finding 归零，9/9 脚与三组导体通过；C 的输入 5V、输出 3.3V 最清楚，但 A/B/C 独立盲读仍全部 fail，剩余左侧 IN/GND 走线歧义。P44 最大 excess 30、370×20。夹具别名仅用于离线诊断，不冒充新实测，生产未改、不端图。证据在 `evidence/715d_draw/REPORT.md`，下一批只诊断左侧回流，不再调旗名。

**715E：同布局的左侧 4× 细节通过，整页未验收**。独立读者可逐段追踪 U1.1(GND) 到底部 GND 横轨，区分 U1.3(IN) 与 VCC_5V 支旗，确认 IN/GND 无短接、支旗未误接 GND。此前小图疑点属于预览分辨率误读，生产与布局未改。证据在 `evidence/715e_draw/REPORT.md` 与 `blind_reply.txt`。右侧器件、R1 与出画去向仍需高清整页独立复核，不得把左侧 pass 写成整页通过。

**715F：此 LDO 的离线整页三关已通过**。同一未改 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪，未见穿体、跨网交叉或悬空去向。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，主审另按 S-22 逐根复核首段直出。夹具别名不冒充新实测，原生编辑器、真机和其它拓扑未验收。证据在 `evidence/715f_draw/REPORT.md` 与 `blind_reply.txt`。

**716A：隔离光耦视觉 fail，不把盲读误读当电气事实**。补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持。PC817 方框圆点缺少 LED、光敏管与光箭头，AN excess 140。独立原文误称 R2.2=AN、副边无正电源，已按源网表校正为 R2.2=OPT_OUT、R2.1=VCC_5V，不把这两句当拒因；真正的未验收点是符号识别与绕行。证据在 `evidence/716a_draw/REPORT.md`，下一批先接有依据的 PC817 原生图元，安规与真机未做。

**716B：PC817 原生图元使 B 离线三关通过**。复用 700Q 的 `SMD-4-PC817.r0.m0.svg`，SHA/primitive/0°未镜像与当前 U1 一致。A 方框 fail，B 的内部 LED、光敏管、光箭头、支路和交叉项通过；AN 无文字按 S-12 的短网连续导线原则不是缺陷，主审另核 S-22。原生历史捕获不冒充当前实测，安规与真机未做。证据在 `evidence/716b_draw/REPORT.md`、`blind_reply.txt` 和 `label-followup.txt`。

**717A：MCU 密脚整页视觉 fail**。补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。独立盲读指出 NC 无显式标记、R2 下拉像电源支路、BOOT0_N excess 350 及 GND 回路未决。源网表虽证明 R2 是下拉，不能据此签发视觉通过。下一批做 R2/去耦地局部高清与 NC 标记复核，生产与原始输入未改。证据在 `evidence/717a_draw/REPORT.md`。

**717B：R2/C5 局部仍 fail，根因是 0.5 单位可视贴线**。R2.1=BOOT0_N、R2.2=GND、C5.1=VCC 的坐标与导体组正确，无电气短接；但 VCC 竖线距 R2 本体右缘仅 0.5，R2.2/C5.1 相隔 5，4× 下仍被读成串联支路。零宽盒无穿越、hard 为空，不能覆盖实际线宽。下一批只修可视间隙，长网与 NC 另留。证据在 `evidence/717b_draw/REPORT.md`。

**717C：R2/C5 可视贴线修复，局部独立视觉 pass**。普通旗标阶梯新增 2 单位外来本体间距偏好，`_lateral_flag_path` 保证先沿自身轴线直出一个 grid 再横移。C5.1 路径为 `(125,585)→(125,590)→(145,590)→(145,645)`，最小 gap 4.528；1 候选、28 wired、52 未提及脚、saved/hard 为空。关联 focused 90 项通过，两类变异先红恢复。整页 NC、长网与原生未解决，不能写成 MCU 整页通过。证据在 `evidence/717c_draw/REPORT.md`。

**717D：显式 NC=0，52 是未提及脚，不能直接打叉**。原 MCU `nc[]` 为空；LayoutPlan 无 NC 字段、write_preview 无 NC 参数、drawapply 无 NO_CONNECT 写入。717A–C 的旧 `nc_count` 由新增 ERRATUM-717D 统一解释为 unmentioned，旧证据不改；当前文档已纠偏。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。证据在 `evidence/717d_draw/REPORT.md`。

**717E：BOOT0_N 成对标签声明均未出候选**。default、reserved-auto、reserved-straight 三种模式都在 C5.1 VCC 旗处拒绝 7 个变体，没有视觉验收。生产未改，不能把声明试验写成自动长网策略完成。下一批调查标签/旗标联合通道选位，不再重试 stub 模式。证据在 `evidence/717e_draw/REPORT.md`。

**717F：显式 BOOT0_N 标签路径三项视觉 pass**。联合旗标错位、标签属性框预约和同轴优先得到 2 个 BOOT0_N 标签与两条 5 单位同轴载体，旧 U 线消失；C5 gap 4.5，28 wired/52 unmentioned、saved/hard 空。三类变异先红恢复，focused 21+39 通过。仅显式 localLabelObligations 路径，自动长网策略、公共地和原生未做。证据在 `evidence/717f_draw/REPORT.md`。

**717G：自动过弯标签当前停止/未验收**。两成员 signal 实际 >2 弯自动派生标签，原 digest 与短网保持曾过 191+39 focused；主代理高倍发现 C5 横段穿 R2.2 pin wall。guard 后显式 0 候选、自动回 U 线，当前 **2 failed, 6 passed**。下一步新增通用合法首段方向/横向行，不得删除 guard；717F 通过仅属历史 SHA。证据在 `evidence/717g_draw/REPORT.md`。

**717H：拒绝 70 外轴，≤60 无合法路径，保持停止态**。首轮 70 单位远座位违反 `FLAG_LEAD_LIMIT=60`，已撤回且生产恢复停止基线。单行、fits 与五腿搜索证明标签预留、C4 旗框和 GND 走线联合封死空间；上限/pin-wall 3 passed，合并聚焦 2 failed, 23 passed。下一步做联合选位或局部座位重排，不扩大预算。证据在 `evidence/717h_draw/REPORT.md`。

**717I：局部座位重排通过，717G/F 红项转绿**。`flag-body-on-wire` 拒因驱动 branch 件沿自身行轴逐格外移，同一 build/gate 与墙钟预算完整复用。生产仅将 C5 左移 10，自动/显式均 1 候选，近端旗距 10、pin-wall 0 命中、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。后续转向未见拓扑与声明扰动，不以参考模板冒充泛化。证据在 `evidence/717i_draw/REPORT.md`。

**717J：机制借鉴，不做图片模板**。逆向证据支持关系推导、首次适配、成功登记与局部回退；未证明全局联合求解或文字进入碰撞。Boardwise 以语义合同、真实文字包络、独立 readability、逐脚和审计回退补强项。717K 预注册非 MCU R/C 四输入，验预约因果、真实字形宽度、三成员标签与 P44，拒绝图片相似度指标。证据在 `evidence/717j_draw/MECHANISM-MAP.md` 与 `NEXT-EXPERIMENT.md`。

**717K-K6B：HOST_OUT 单项离线视觉通过，整页仍未验收**。`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**。丢线变异 **6 failed, 120 passed**，忽略 name-row **4 failed, 119 passed, 3 errors**，恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批 T3 native-off-carrier，K5 其它视觉拒因和原生/全量未做。证据在 `evidence/717k_draw/K6B-MAIN-REVIEW.md`。

**057：一页多模块（页文档）与 `draw discard`——不加命令、不加旗标，同三条命令**：

- **什么算"页"**：PresentationSpec 有 ≥2 个 `modules[]`、或写了 `flow`、或某模块自带 `grammarRef`、
  或有页级锁（`pagecompiler.wants_page`）→ 走页级编译；恰一个模块（054 夹具那种）走原单模块路径，输出一字不变。
  页级 `draw compile` 必须给图幅：live 链用 `--preflight <报告>`，纯离线诊断可显式给 `--page-box`；
  产物是 `candN.page.json`（`kind=boardwise-page-layout-plan`）+ 带模块虚线框的 `candN.svg`。
- **`draw plan`（页）**：页级编译后把选中候选的 `plan` 字段交给同一个 `module_plan`，产出的仍是
  `draw-module` plan（layoutSha256 = 页文档 `plan` 的几何哈希），旁边写 `<plan>.page.json`。带 `--page`
  时读页面 census，**每个既有图元（件/线/旗标/网标，件与网标用 `bboxIds` 实测外框，没量到的用原点 ±50 假定框
  并在 notes 里点名）转 keepout**，模块组整体平移避开；
  未编号器件（编辑器自己的 `R5?`）没有位号可点名，只进 census 计数、不进组件集；
  全被占 → `presentation-poor` 点名"existing R5 …"。页文档里的跨模块标签在本机放不了（坑 9），**没有线
  到达的标签点会补一段 10 单位具名短线**（downgrades 里写明），否则两边同名网在工程级网表里合不起来。
- **`draw apply`**：`--layout` 可给页文档；位置参数也可直接给页文档（需 `--circuit/--presentation/--profiles`
  + `--page`/`--new-page`），运行时现建 plan 再走原流程；页文档的"过期守卫" = 它的模块框对页面现状的
  keepout 规则（压到既有图元 → exit 4 零写入）；要"页面任何变动都拒"用 `draw plan --page` 产的 plan
  （census 摘要精确）或 `--expect-census`。**所有落图**新增范围外逐项对比：落图前已在页上的每个图元
  （位号/值/LCSC/网/坐标/姿态/线点；网标另比 网名/文字/坐标/角度）必须原样，改了一件 → exit 2 不保存（`range.outOfScope`）。
  **唯一豁免且逐项披露**：宿主把我方计划线并入落图前已在页上、与之相接且共线的同网铜皮（坑 32）时，该既有图元
  会以更长线点、同一 id 回来——这不是有人改图，但只有 `drawapply.host_merges` 能逐项证明时才豁免（前后网名一致
  且是计划画的网、合并后所有点共线、原线被完整包含、确有一条计划线落在其上并与原线相接且超出原线、合并后的
  图元不得含计划没画的铜），并把这些 id 连同前后线点与判据写进 `range.outOfScope.hostMerges`。异网、网名变了、
  折线改道、原线不再被完整包含、无计划线延伸——一律仍是"范围外图元被改动" → exit 2 不保存。
  报告 `verification.nets` 逐网列出编辑器网表回读名，跨模块网标 `crossModule`、`oneNet`（G4）。
  findings 按身份分级拦（`rule|severity|位号|脚|命名网` 的**第二段**就是严重度）：ERROR 必拦、
  WARN 需 `--force`、INFO 只报告（#55 裁决 B）；仍不按计数。
- **页级锁**：`userLocks[]` 加 `"scope": "page"`（不写 rotation；位姿归模块）→ 该件在每个候选都落在
  页坐标 P（origin = P − 模块内坐标，逐代次不同是对的）；锁点出页 / 两把锁矛盾 / 锁住的框出页、压
  keepout、与另一锁住的框冲突 → `presentation-poor` 点名锁。模块锁（默认 scope）与页锁可同件共存。
- **`draw discard <plan.json|page.json>`**：只删该 plan 自己画的东西。件按**位号 + 坐标 + 值**（无 valueKey
  的旧 plan 用 LCSC）核身份，旗标按网 + 点，线要求**每个点都在 plan 的线上**（被宿主并进别人线的 primitive
  不删，坑 32）；**任何一件不符整批拒删**（exit 4，零删除）。先线、再旗标、后件（每相每次 ≤30 id，分批
  会写进报告）；删后回读：目标全无 + 范围外逐项不变。第二遍 = `nothing_to_discard` exit 0。`--save` 才保存；
  超时/断连先回读、不重试（exit 3）。页文档需 `--circuit/--presentation/--profiles`，按坐标 + 前缀 + 值找件。
- **已知缺口（057 离线实测，`tools/057_scenarios.py`）**：CH340G 核心/晶振/USB 侧**没有文法**（只有
  divider/RC/LDO），页级编译对这三组报 `facts-missing`；金样板上的 RT9013（VIN/GND/EN 同在左侧）在 `ldo`
  文法下 48 种 sidePreferences **全部无合法姿态**——坑 33 的"改输入侧"对它无效。真机 E1–E7 的操作清单见
  `tools/057_live_runbook.md`。
- **074：旗引线不得穿越别网导体**（岳裁「必须改」，命令面一字未增）。069 落下的 pin2 3V3 旗引线
  「横 50 + 竖拐 25」的**竖拐**子线段与 5V0 横轨在 (60,740) 垂直交叉、无 junction 圆点——电气双岛正确，
  但第一眼读成「旗挂在 5V0 轨上」。尺子：候选引线的**每个子线段**与别网导体（`router.edges` +
  已落件引脚）做**严格内部**相交——共享端点、T 型衔接（端点落线 = 有意的 junction）、共线重叠都**不算**；
  只硬化**旗引线/stub 段**（069① 远脚 stub、`_rail_flag` 沿轨段、竖拐 jog），**普通信号布线穿越不硬化**
  （crossings 仍是软指标）。硬拒后按既有梯子升级（距离档 → 逃逸方向 → 三折/两段引线 → 向无轨方向垂挂）；
  梯子穷尽 → `layout-unsat`，报**哪段穿哪条导体 + 交叉点 + 建议动作**，**不许静默产出穿越图、不许假
  junction**（安全阀：`layout-unsat` 是契约内的合法答复，不是 bug）。
- **175/B-1：普通布线的穿越是一条*价*，不是一堵墙**（岳裁 2026-10-12「宁可多绕也不穿干线」）。
  `router.CROSS_COST` 从 2.0（两步——比绕行便宜得多）提到 **120 步（600 单位）**：一次垂直穿越比
  120 步以内的绕行都贵，而它仍是**有限价**——原理图图论上不保证平面，硬拒会把「拥挤的页」变成
  `NET_UNROUTABLE`（画不出的板），所以穿越仍留作最后手段（一折快路与搜索同价：折腿穿别网导线的
  肘不再直接返回，交搜索按同一价决定）。实测：150 落地页的 `COMP` 引线由**穿 `SEC_12V` 干线两次**
  降到一次（第 175 批前该走线出自一折快路，因此单提常量对它无效）；`FB_SENSE` 的穿越从 120 起
  被绕开。另见 `docs/draw.md` 的旗引线一节（074）——**普通信号布线穿越不硬化**这条未变。


- **053W：旗标外形压线是硬检查，native 页按网格避让**。新增硬 kind
  `flag-body-on-wire`（`readability._check_flag_body_on_wire`）：用 `flag_glyph_box`
  实测的旗标外形，按 `FLAG_BODY_CLEARANCE = 5.0` 测导线与它的**净距**，报旗标 net、
  `symbolRef`、位置与 box、被穿 wire 的下标与 net，以及实测 gap。**净距内贴边也报**；
  唯一豁免是从 anchor 向 glyph 反方向离开的正常引线，其余各点仍满足净距。
  **未知 profile/body 不测量、不假装零碰撞**；**同网主干穿过也报**
  （`drawcompiler._flag_room` 本来就是这条规则）。
  该检查在 readability 门里只对 **native 页**启用（`textPlacement == "native-attr"`）；未写
  该键的旧规格保持旧布局与旧判定，`flag-body-on-wire` 不出现。要专项审计任意 `LayoutPlan`
  仍可直接调 `_check_flag_body_on_wire`（053AD：净距 5 是 native 文本模型的排版约束，
  不是对所有旧图纸的追溯判定）。
- **native 的修复在整页拼装之后、readability 之前**（`pagecompiler._relocate_native_flags`，
  只读 `textPlacement == "native-attr"`）：按**最近网格距离**（1..20 步，5 单位/步）、
  固定方向顺序（上、下、左、右）尝试移位；保留 `symbolRef`、net 与**竖直姿态**（不旋转）。
  原 anchor 到候选用**同网直线**连接：旧 anchor 是既有 lead 末端且共线就**延长**该 lead
  （不共线则在该 lead 上追加一段折），没有 lead 才新增两点段——不留悬空、不跨异网。
  候选外形须避开全部导线、器件、文字、其它旗标外形与页界；被移动旗标所属 module 的
  frame 同步扩张且不得与邻框重叠，该 module 的 flag port 锚点同步。plan notes 逐条记
  原位置、候选、距离/步数与 lead 变化。**找不到合法位置即整页失败**（`layout-unsat`），
  不回落压线、不删旗标、不清 net。非 native 规格（未写 `textPlacement`）一个旗标都不动，
  旧图字节不变。
- **053W续（净距 5）**：内部交叉**不是**判据。`flag-body-on-wire` 改成按
  `FLAG_BODY_CLEARANCE = 5.0`（与 `drawcompiler.FLAG_CLEARANCE` 同值同义）测
  **净距**，violation 报实测 gap；边/角接触、2 单位开外的run 一律报，唯一豁免是同网、
  端点落在 anchor、第一步背离 glyph、其余各点仍 ≥5 的自身 lead。同网主干不豁免。
  `pagecompiler` 的碰撞识别与候选复检调同一个 `readability._flag_body_offence`。
  实测：P20 旧计划 GND 旗标被自己的 GND 主干擦过 **1.0 单位**，「0 内部交叉」把这条盖住了。
- **053W续二（模块梯子与整页净距统一）**：模块级旗标梯子
  （`drawcompiler._rail_flag_seat` / `_flag_pin_lead` 的 `fits`）在算出候选 glyph 后，
  对 `router.edges` 与 `router.own_edges` 调**同一个** `readability._flag_body_offence`
  （`drawcompiler._flag_wire_ruler`），原有 solids/page/blocked/lead 净空照旧；非 native
  规格该尺子恒放行，字节不变。同时 `_seat_wire_flags` 为 native 页预留的墙由「只有 glyph」
  改成 `_flag_box(margin=FLAG_CLEARANCE)`——路由器的 1 单位 epsilon 会让导线贴着墙走，
  只留 glyph 的墙就是把旗标交给门禁去判 1 单位。**两处都用同一个常量、同一套语义，
  不是第二把尺子**。不写 `textPlacement` 的规格两处都不变。
- **v45 恢复 4 个合法候选**（`.tmp_534w`/`evidence/534w/offline_v45_ladder.json`）：
  修复前同一输入 0 候选，`usb_c` 的 `R1.2` GND 梯子全被旧 room 判死；修复后四个候选
  `_check_flag_body_on_wire` 全为 0 条，**每个旗标对非引线导线的最小净距 6.0**，
  无需整页移位（plan 无 `053W:` note）。真机 test V4 的空白 P26 `9b729f3ad67a20d6` 上
  `draw plan --page-box 0,0,1170,825` = exit 0 / planned / candidate 0，P26 依旧空白、**未 apply**。
- 053W 早期结论「v45 四候选 0 内部交叉、避障是惰性的」只对**内部交叉**成立；净距 5 之下
  同一批布局是被模块梯子自己的 room 模型选出来的，所以续二必须把两把尺子合成一把。
- **053Z：native 名字必须住在自己的载体上（`native-label-off-carrier`）**。
  `textPlacement: native-attr` 下主机把网名印在 label 的 box 上（`_native_attribute_moves`
  的目标就是 box 中心），所以 box 离自己的引线多远，名字就印在多远。新增硬 kind
  `native-label-off-carrier`（`readability.NATIVE_LABEL_CARRIER_LIMIT = 10`，一个 10 单位网格）：
  对每个 `textMode: "native"` 的可见 label，载体 = 其 anchor 所在的导线（同网优先，其次本页无名
  引线）或 tip 就是 anchor 的引脚线，退路是同网任意一段；**量的是文字盒到 polyline 的最近距**
  （`_box_run_gap`，不是 anchor，也不是 lineGroup）。P27 实测 `CTS=40`、`RI=55` 必须复现
  （`tests/test_534z_label_carriers.py`）；`native-hidden` 不印字不检，非 native 路径字节不变。
  盒心在 anchor 的行/列上（一条直桩到得了）且距离 ≤10 才算合格——页编译器原本就按轴摆放，
  所以 v46 四个候选仍 0 条。
- **053Z：native 候选盒重选（`pagecompiler._native_label_seat`）**。`_add_label(native=True)`
  不再走 `_label_box`，改按固定梯子 `_NATIVE_LABEL_SEATS = (1, 2)`（贴锚点一格 + 第二列）
  四方向试位：盒尺寸与水平阅读不变（`font_text_box`）、盒心在 anchor 的行/列（直桩到得了）、
  距每个**异网**导线 ≥10、直桩本身不跨异网导线；无合法位置返回 `layout-unsat`，**不回退到
  离岸短桩**。该选择发生在整页 `_reseat_native_labels`（`_assemble` 内、flag 迁移之后、
  readability 与 geometry hash 之前），因此 `_native_attribute_moves` 的目标、直桩终点与
  gate 量的是**同一个 box**。非 native 的 `_label_box` 分支一行未改。
- **H1 长型号**：v47 = v46 + `partTexts.H1 = "right"`（`.tmp_534z/v47.presentation.json`），
  不带任何 `localLabelObligations`（053Y 证明它会改契约且不可编译）。离线几何核对长型号
  值框与 x=140 地旗引线（`140,450 → 140,425`）不相交。
- **053Z 真机（未通过，现场保留）**：新页 P28 `ea468a6523625fa0`（工程 `test V4`，
  census 0/0/0 起）apply 成功（11 器件 / 52 导线 / 16 旗标，live+canvas ok，保存，
  `evidence/534z/p28.png`），独立逐脚 **55/55 连接 + 3/3 NC = 58/58**；但 `draw lint`
  **2E/2W/3I**：`L1` H1 长型号被 net DSR 导线穿过 77 单位、`L2` 该文字与 `RI` 盒重叠 7.1×7.0，
  `L5` 仍报 `RXD`/`DSR` 各被印了第二个名字（`CTS`/`RI`）；且页面网表里 `CC1/CC2/V3` 落成
  `$9N4/$9N13/$9N14` 自动名。**0E 未达成**，P28 保留待修，P20/P27/参考页与 Board2 P1 未动、
  未删任何页。缺的那一块写在这里：模块自带的标签（`PAGE_PORT_LABEL` 的 `if labels:` 分支）
  在页面上**没有落地它的直桩**，所以 box 离引线 28–68 单位、属性行照 box 印到邻线上——
  下一批要么让整页为这些标签补直桩导线，要么把它们的 box 收到载体旁≤10。
- **053X：页间标签也必须是 native**。`pagecompiler._port` 复用的模块标签
  （`PAGE_PORT_LABEL` 的 `if labels:` 分支，`_native_text_mode`）与新造的标签
  （`_add_label(..., native=…)`）在 `textPlacement: native-attr` 下都写
  `textMode: "native"`；已有 `native-hidden` **不改可见**，非 native 规格一个字节都不动。
  没有这个标记时跨岛 `V3`/`RTS` 等名是空 `textMode`：readability 继续按导线中点建行
  （旧中点幽灵），`drawcompiler` 也按"沿导线印名"排版，竖直载体就印成折线/竖排。
  回归 `tests/test_534x_page_native_layout.py`（9 项）；v46（C3/C4 并入 `ch343`，
  `C3=(-70,0)`/`C4=(70,0)` 芯片外侧）离线 4 候选、16 旗、`flag-body-on-wire` 0 条，
  真机 P27 `fcbf0ddbe79dc94d` 已 apply（11 件/52 线/16 旗）。

**628A-02：`CircuitSpec` 的可选绕组声明 `windings`。** 顶层可选数组，每项
`{"ends":[两脚], "taps":[脚…], "provenance":…, "memberProvenance":{…}}`。`ends` 恰两个不同
`<partId>.<pin>`；`taps` 缺省/空/多脚皆可，不得与 ends 相交、不得在同一绕组内重复；每项声明的
ends+taps 只能属于同一 part，part 由脚前缀导出（**没有** `part` 键），跨件、未知件、同一绕组重复
声明（同 part + 无序 ends）
一律拒；同一脚可被不同绕组共享（中心抽头/公共端）；未在网表出现的脚允许声明，与 `nc` 冲突必须拒；
`memberProvenance` 只能指本绕组 ends/taps，provenance 复用现有三态（`ai_asserted`/无依据即 draft），
诊断一律写 `windings[i]`，本批不生成 winding id。

它只回答「哪两个脚属于同一绕组」，不回答连通：绕组**不**向 `nets` 加成员、不参与并查集，也不从
网名/net-id/class/脚顺序/脚数/件类别推导。空列表归一化为省略；未声明 `windings` 的文档其规范化
JSON、digest、draft、LayoutPlan 的 source hash 与几何逐字不变，`specVersion` 仍为 1（旧构建遇新键
响亮拒绝）。flyback 的三个读取点（bus、次级冷端、aux）对**已声明**的变压器只读声明：声明的绕组
配对不足以给出所求那一项时，该项为空/既有具名失败，不回退 id 序或"变压器上任意 power 网"；
完全未声明时逐行为旧版（含 `_bus_ownership_note` 的原文），声明后该 note 改说声明配对。

## 700H：mainPaths 的 `attachments`（宿主位于链的哪一侧）

`mainPaths[]` 新增可选 `attachments`，默认空数组；**只有写出来才启用**新的局部座位，
缺省或 `[]` 与旧文档逐字节、逐 digest、逐几何相同（不序列化该键）。

```json
{"id": "feedback_divider",
 "chain": ["net:VOUT", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
 "attachments": [{"part": "U4", "pin": "REF", "side": "right"}]}
```

- 每项恰好三键 `part` / `pin` / `side`，封闭：`x`、`y`、`rotation`、`mirror`、`offset`、
  `gap` 等一律拒绝；`side` ∈ `left` / `right` / `top` / `bottom`（宿主**本体**所在侧）。
  它是阅读关系，不是姿态锁；绝对坐标仍只来自 `userLocks`。
- 链的形状固定为 `net:part:net:part:net`（恰好两件、一个中间节点），两件与宿主必须在
  同一岛；宿主必须有一个脚（`pin`）落在**中间节点**上，且是该脚唯一的链上附着点。
  未知 part/pin、链件自附、跨岛、重复宿主、链形不符、多/无候选均具名拒绝。
- `_series_services` 和 `_series_order` 先按 `from → parts[0] → middle → parts[1] → to`
  摆好链的两件。画文字、旗标和导线之前，摆位器按 profile 的 `poses` 顺序在声明侧放宿主。
  通常附着脚直接落在链中点。若宿主异网旁脚会与链端或中点重合，单宿主沿该侧法向退一个
  引脚间距（按网格取整），附着脚通过一段支线回到原中点。
- 宿主本体要让开主干。每个姿态还要用最终本体核查同岛已坐定器件的声明接线脚，落入本体
  内部即试下一个合法姿态。若同侧姿态用尽，回执点名路径与冲突脚位。Test V4 的 U4 据此
  在指定侧换用镜像姿态，让开 C13.2、D3.2。[逐脚与姿态对照](../evidence/draw-tap-occupancy/REPORT.md)
- 侧与链轴必须垂直：链在宿主默认姿态下沿其附着脚方向展开，因此左右侧对应的链是竖向、
  上下侧对应的链是横向；几何上不可能的侧具名拒绝，不猜。

## 700I：attachments 的中间网按链序布线（脚 → 中点 → 脚）

700H 只摆了宿主，中间网的三个脚仍按 `_chain_order` 的**角度**排链，于是
`R8.1 → R7.2 → U4.REF`：主干被画成绕开宿主的一个 `-50` U，再接 35 的中点引线，
**125** 单位铜箔盖在 **70** 单位的主干上。分压中点是一个 T，不是三脚绕环。

- `_attachment_chains` 从同一个 mainPaths 项读出中间网的脚序。宿主脚就在中点时，
  主干分成 `R7.2 → U4.REF`、`U4.REF → R8.1` 两段。单宿主为避旁脚而退开时，R7.2、R8.1
  和 U4.REF 各接原中点，三段线汇成有结点的 T。两种接法均使用既有 `_route` 与
  `_junction_dots`。[分压中点与旁脚回归](../tests/test_draw_attachment_foreign_pin.py)
- 其它网、以及不写 `attachments` 的文档继续用 `_chain_order` 的角度链；无附件的 plan
  几何 sha 逐字节不变（700I 有回归钉）。
- 该中间网若还挂着这条链没建模的脚（第四脚），**具名拒绝**并列出该脚：主干没有中点可
  供附着，静默丢脚是唯一不能出现的结果。链序与实际脚集不符同样具名拒绝（`cut off` /
  `not on it`），绝不把错链画成短接。

## 700J：`islands[].side` 的**页级**消费（只决定槽位，不碰岛内几何）

536 把 `side`（`left`/`right`/`top`/`bottom`）写进了文档，700E–700I 画 P5 时它到不了页：
`IslandSubgraph`、`IslandBlock`、`_page_slots` 都只认 `role`，于是声明了
`feedback.side: "bottom"` 的岛仍被固定在 bridge 的顶行，整页包块
`(20.484,190.5)-(773.187,835)` 高出 10。

- **传递**：`IslandSubgraph.side` ← `LayoutIsland.side`（逐字，未写就是 `""`，**不**填默认
  方向——「没有岛级偏好」不等于「默认」）；`IslandBlock.side` ← 同一值，
  `IslandBlock.translated()` 刚体平移时原样带走。岛内摆位、`bbox()`、`plan()`、页框、
  包块算法与阈值一律不读它。
- **消费**（`_page_slots`）：`side` 只调整该岛 **role 自己那个槽**——`left`/`right` 把列
  ±1（左端钳到 0），`top`/`bottom` 选行；**一个 side 只动一个轴**，所以「在 bridge 下方」
  不会悄悄变成「在 bridge 旁边」。未知 side 词是空操作（词表在 `core.islands` 的
  `ARCHIPELAGO_SIDES`，那里才是判据）。
- **冲突不叠图**：调整后的槽若已被别的岛占着，继续走 520m 既有规则——给它一个**新的底行
  列**，绝不两块同槽。P5 的 `feedback` 因此从 `(1,0)` 落到 `(3,1)`：bottom 行、
  `output_rectifier` 右边，整页包块降到 `(20.484,190.5)-(995.646,690)`，1 候选 / 0 拒绝。
- **没写 side 的页逐字节不变**：同一份 700H 文档（无 side）包块仍是
  `(20.484,190.5)-(773.187,835)`、五岛 geometry sha 与 700I 逐个相同；`side` 只在文档
  真写了它时才改变任何一个数。
- 语义边界：`side` 只表达空间/阅读关系，**不改功能归属**（parts/nets 与 `owner`/`kind`
  仍是归属的唯一陈述）。回归：`tests/test_700j_island_side.py`，证据 `evidence/700j/`。

## 0.6.6：多 group 装配、part-first 链与内部 `lcedaapply`

0.6.6 只把下面四件事做到各自证据写明的范围：页面入口能装配已声明分区的多 group 板；
part-first 链的奇偶与来源名有具名判据；官方 CLI 的内部写传输有封闭边界；六缝审计
（S1 网表/组/电气、S2 原生证据/逐脚/闸、S3 plan/apply/写与持久化、S4 编译/布局/文法、
S5 CLI/DSH/合同、S6 预览/渲染/文字/公开文档）的可复现项已修。超出这些范围的组数、
拓扑与真机视觉仍未证明。

### 多 group 整页装配（701A）

- **切片**：archipelago 的每个岛必须属于已声明 module，岛的 `parts` 必须与该 module
  的 `parts` 逐字一致；岛点名未声明 group、或持有别组 part，都在任何 module 编译前
  具名拒绝，不切片绕过。一个 group 只有一个子岛合法；没有子岛的 group 拒绝。
- **编译与合并**：每个 group 走既有单 group 岛路径编译并打戳（`single_archipelago` /
  `group` / `island_id`），再合并到一张 sheet；最后用整份文档校验合并后的 partition
  （`core.archipelago.validate_archipelago_plan`）。单 group 页仍走旧路径，几何逐字节
  不变（`test_the_single_group_anchor_is_still_drawn_by_the_old_path`）。
- **跨组只按名字**：共享网在每个组内各自画，页边界用标签/旗标陈述，组间零铜；不同
  net id 同名的两个网（GND / GND_B）仍是两个网，不按文字焊接。
- **证据有限**：入库 fixture `tests/fixtures/doorlock-group-assembler` 是两组 LDO、
  六件、四子岛；任意组数、任意拓扑、CBB 边界与真机视觉没有证据，不承诺。

### part-first `mainPaths`

- 链步严格交替 `part:` / `net:` 并以 part 结尾（奇数步）；每个相邻
  `part — net — part` 三元组给一条 series arm，后者是子件。
- 偶数步链（含 2 步、以 net 结尾）按 path id 具名拒绝：尾网不产生任何 arm，静默丢下
  它就是静默截断；应改到奇数步，或把终端网写进该项的 `attachments`。
- 带 `attachments` 的项仍由 700H 读取；net-first 形状与不带 `attachments` 的旧文档
  保持原行为，几何不变。
- 声明中间网上的未命名 decap 可派生一条跟随 arm，只在该 decap 的电源脚落在已声明
  middle net 时成立；已声明件不被重复占用。派生臂的拒绝用中性来源名，不冒充
  `mainPaths entry`。
- 回归：`tests/test_main_path_part_first.py`，doorlock 正例与拒绝用例同批。

### 内部 `lcedaapply`：只写 API 边界

- `src/boardwise/engines/lcedaapply.py` 是官方 CLI 的受控写传输，不是命令面：不注册
  公开 CLI verb，不选 session/page；调用方给 exe、session id 与期望的 project/page
  UUID，写前先读回身份并逐字比对。
- 只消费既有 `ChangePlan` 的 `draw_parts` / `draw_wires` / `draw_flags`，没有第二套
  布局或布线判断；写完逐脚回读，脚位不符在第一条线前停止。
- **baseline**：只有空/离线 baseline 能继续。声明 baseline 在官方 geometry 与 bridge
  census 未统一前具名 `UNVERIFIED_BASELINE` 拒绝，本模块不另造 census。
- **value 写入**（`valueKey` / `valueVisible`）与 attribute move 具名
  `NOT_IMPLEMENTED`，在进程存在之前拒绝；`save` 默认关闭。
- 六缝审计加固后的具名拒绝包括：矛盾或缺失的宿主 identity、宿主多返回的脚、NaN
  坐标，以及只有签名、空 IDAT 或重复 IHDR 的 PNG。触发概率与真机行为未验。
- 内部传输不写成公开能力；公开入口另批决定，不把本模块注册成通用写命令。
