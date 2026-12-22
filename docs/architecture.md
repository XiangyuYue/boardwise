# boardwise Architecture

Status: current architecture handbook, revised 2026-12-22. This is the stable
description of the modules and the boundaries between them. Batch histories,
measured dead ends, and the local beta deployment record are preserved in the
[architecture notes history](archive/architecture-notes-history-2026-12.md);
they are evidence about how the design was reached, not current instructions.

## Design principles

1. **Checkability first.** Work lands with observable artifacts: the real canvas
   result, a semantic change list, and a review report. No black-box automation.
2. **Brain and hands are separate.** Parsers, rules, geometry and simulation run
   offline on files. The bridge is a transport for senses and hands, not a second
   place to make decisions.
3. **One implementation of each decision.** The reviewer and the drawing chain
   consume the same public model, geometry and contracts. A second answer hidden
   in a UI, adapter, or tool wrapper is a defect.
4. **The model is not a geometry engine.** The runtime assigns coordinates,
   rotations, wire routes, net names and page geometry to deterministic code;
   tests and gates hold the code to those decisions.

## System shape

```
AI harness / user
   ├── boardwise CLI (assembly) ── offline files ── parsers → core model → rules/engines
   ├── DSH plugin (thin TS) ────── spawns local CLI; transport and host projections only
   └── live editor path
         boardwise daemon ← websocket ← connector (.eext, in the editor, owns eda.*)
         boardwise CLI → daemon (compatibility fallback for editor actions)

Official LCEDA CLI (primary for its native assessment path)
   └── closed, read-only adapter → provenance / evidence, never a board verdict
```

The Python package is a modular monolith:

| Area | Responsibility |
|---|---|
| `core/` | Shared public model, connectivity, geometry, contracts and deterministic helpers. It is the bottom of the import graph. |
| `parsers/` | Read supported design/container formats and turn them into the public model. File formats live here. |
| `rules/` | Review rule definitions and the shared parameter/value contract. Review rules do not belong to drawing. |
| `engines/` | Deterministic review, planning, drawing, assembly, rendering helpers and report producers. Both review and draw engines depend only downwards. |
| `bridge/` | The Python daemon/client plus their protocol. Transport and routing; no review or drawing logic. |
| `commands/` | Command registration and dispatch at the assembly surface. Commands do not hold a second business implementation. |
| `cli.py`, root modules | Assembly of command surfaces and adapters (`lceda_cli.py`, `pcb_*.py`, `skill_install.py`). |
| `connector/` | Editor-side TypeScript `.eext`: the only code that calls the host `eda.*` API. Speaks WebSocket to the daemon and owns pairing and live-window mechanics. |
| `dsh-plugin/` | DeepSeek Harness tool registration and transport. It returns CLI results and artifacts and never rejudges them. |
| `rust/` | A small, explicitly migrated Rust workspace alongside Python, not a replacement shell. See [Rust boundary](#rust-boundary-and-migration-discipline). |

Offline execution needs no editor or daemon. A file is parsed, judged or compiled
into deterministic artifacts, and the CLI renders the result. The live bridge and
the official CLI are separate input channels: their evidence is labelled, they
are never implicitly merged, and neither replaces the offline model.

## Official LCEDA CLI primary channel and evidence (2026-12-07)

The official LCEDA CLI is the **primary channel** for the native checks it can
perform; the live bridge remains the **compatibility fallback**, and the offline
parser/model keeps its own meaning. This is not a second bridge. `lceda_cli.py` is
an assembly-owned, deliberately closed read-only adapter: it invokes the official
client and shapes the answer into provenance and evidence, imports no review
rule, writes no verdict, and exposes no arbitrary-JavaScript `invoke`. It does
not open, stop, close, switch, or focus an editor window. Findings from this path
are labelled `source=lceda-cli` and are kept apart from bridge evidence and the
offline verdict.

The fixed operation set is `cached`, `get-fresh`, `schematic-fresh`,
`schematic-netlist`, and `schematic-render-png`. These map only to
`PCB_Drc.getDrcResult`, `PCB_Drc.checkDetailed`, `SCH_Drc.check`,
`SCH_ManufactureData.getNetlistFile`, and `SCH_ManufactureData.getPngFile`.
Every result is checked against the expected document UUID and recorded under
`boardwise.lceda-cli-evidence/1`; an absent or incomplete host answer is never
read as an empty DRC. The top-level CLI surface is
`boardwise lceda status | preflight | drc | netlist | render`. DSH exposes the
five corresponding tools plus `boardwise_review_official_evidence`. A host whose
executable carries the **Low mandatory** label cannot run this path; start the
official client from a normal-label location or the user's Medium session.

Verified on 2026-12-07 against official `4.1.123` from a normal-integrity host:

- A direct CLI run on schematic page `b6fbe5be75b71b39` returned **26 native
  warnings** (`state=failed`). Exit 0 meant the evidence was read in full, not
  that the board was clean.
- A **real DSH** run of all three tools passed transport and identity checks. On
  the different page `d87d88fe7344edee`, schematic DRC contained 0 items, scoped
  to that page alone. This is a separate measurement; see
  `evidence/lceda-cli-dsh/REAL-CALL.md`. An older connector version predating
  the verified DSH surface is not evidence against this result.
- On PCB `260f9f1388330f3c`, cached DRC returned one `Import Changes / Netlist
  Error`; get-fresh with groups returned zero items. Both `checkedAt` snapshots
  stay separate in `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`; a fresh result
  never rewrites the cached one.

Consumption was accepted against the same host and is **evidence and not a board
pass**. `boardwise_lceda_netlist` returned a 38,563 B / 2,792-line Protel2
netlist (43 device and 40 net segments; `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`).
`boardwise_lceda_render` returned a native 281,796 B PNG at 1191×846
(`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`).
`boardwise_review_official_evidence` merged one schematic get-fresh capture into
a separate report `officialCli` section (4,458 B, `verifiedAgainstReport=true`),
which `boardwise_review_read` projects with `section=officialCli`; the nine
verdict/count fields stayed unchanged (`VERDICT_FIELDS_CHANGED=[]`, see
`evidence/lceda-cli-review/REAL-DSH.md`). The top-level conclusion remains
`incomplete` with 76 errors and `mayClaimPassed:false`. Exit 0 only means the
evidence was read in full. Render evidence remains image/hash evidence, not a
visual or whole-board pass.

## Module rules (v0.3, 2026-09-16)

The layer graph is normative, and a violation is a pull-request rejection. The
rules are enforced on every run by [`tests/test_layer_rules.py`](../tests/test_layer_rules.py),
which parses imports with the AST rather than trusting prose.

| Layer | May import | Must not import |
|---|---|---|
| `core` | nothing inside the package | `parsers`, `rules`, `engines`, `bridge`, `render` |
| `parsers` | `core` | everything else |
| `rules` | `core` | everything else |
| `engines` | `core`, `parsers`, `rules` | `bridge`, `render` |
| `bridge` | itself only | the brain — it is transport, not a caller |
| `render` | `core` | everything else |
| `cli.py`, `commands/`, `boardwise/__init__.py` | anything | nothing; this is the assembly surface |

`core` is the bottom: a helper needed from above moves down or the need is a
design error. A private name (`_helper`) never crosses a layer; if two layers need
it, it belongs in the lower layer's public interface. A function-local import is
checked exactly like a module-level import, so hiding an edge in a function body
does not evade the rule. The guard still reserves the narrow `render` layer
(`core`-only); the current rendering helpers live under `engines/`, and no
`src/boardwise/render/` package exists at present.

### Module owners and the import guard

The six layers are not fine-grained enough for a codebase where drawing must not
reach into the reviewer's rule objects. Every production module under
`src/boardwise` therefore has exactly one owner in
[`contracts/module-owners.json`](../contracts/module-owners.json). At this
revision there are **199 modules**: 61 `shared`, 71 `review`, 55 `draw`, and 12
`assembly`. A new or missing entry fails [`tests/test_owner_rules.py`](../tests/test_owner_rules.py);
there is no silent default.

| Owner | May import | Scope (examples; the manifest is authoritative) |
|---|---|---|
| `shared` | `shared` | `parsers/**`, `bridge/**`, most of `core/**`, `rules.base` / `rules.values`, `engines/assemble.py`, `resources.py`, `pdf_text.py` |
| `review` | `shared`, `review` | review rules, review engines (including `engines/canvasrender.py`, `checkup.py`, `review*`, `power*`, `officialcli.py`), review-owned `core` modules such as `annotations.py`, `railquery.py`, `pcbpower.py`, `pcbreturn.py`, `rulejson.py` |
| `draw` | `shared`, `draw` | the drawing model in `core/**` (`presentationspec`, `layoutplan`, `pagelayoutplan`, `islands`, `archipelago`, `candidate`, `verify`, `pageframe`, `textmetrics`), draw engines and grammars, `commands/draw.py` |
| `assembly` | any owner | CLI and package wiring, `commands/assembly.py`, `lceda_cli.py`, live PCB adapters, `engines/lcedaapply.py`, `skill_install.py` |

The guard covers package-vs-module resolution, relative imports, and private
names directionally. Inside one owner a private name may be imported; across
owners only the allowed directions exist. No cross-owner exceptions remain:
`LEGACY_EDGES` is empty and asserted as such. Examples of shared seams that keep
this true include `core/netdomains.py` (shared ground/auto-net vocabulary),
`core/connectivity.py` (one pin-net reading with compatibility aliases), and
`core/decap.py` (shared capacitor inventory and decision). The drawing grammar
`engines/grammar/power_entry.py` is draw-owned; similar names do not make it part
of the review path.

## CLI, offline model, and bridge

The command surface is assembled from owner modules. Offline file arguments
select the parser and public model; `review`, `checkup`, `arch`, `intent`,
`parts`, `draw` and the related query commands then run deterministic Python.
Reports distinguish what was read, what was computed, and what remains missing.
A result can be `incomplete`; it is never silently promoted to a pass.

The live bridge is the compatibility channel for editor actions:

- The **connector** runs inside each open editor window and is the only code with
  hands (`eda.*`). It dials out to the daemon, so the daemon is the WebSocket
  server; the editor never listens for inbound connections.
- The **daemon** authenticates, routes frames to the right live window, applies
  the action allowlist and confirmation gate, and records audit entries. It does
  not open project files or make review decisions.
- The **CLI client** sends short-lived requests. One project may have several
  windows: callers address `--project` or `--instance`, and the daemon refuses
  ambiguous or stale targets rather than guessing.
- Write flows follow **preview → authorization → readback**, then re-check the
  intended effect. `create` actions are the only confirmation-gated class: the
  daemon requires `confirm: true` and consumes that flag before forwarding.
  Read-only probes and reports never write design content.

### Adding a bridge action

An action touches five places, in this order:

1. `src/boardwise/bridge/protocol.py` — an `ACTIONS` entry (`name`, `summary`,
   `risk`, `owner`, `params`, `returns`; names are `domain.verb`).
2. `connector/src/actions.ts` — the handler.
3. `connector/src/actions.ts` — register it in `buildHandlers`.
4. Tests on both sides: `tests/` for protocol/daemon and `connector/tests/` for
   the handler.
5. `docs/bridge.md` — the action table.

`tests/test_action_catalogue.py` validates the catalogue; the connector contract
drift test checks handler keys set-equal to catalogue names. Because `ACTIONS`
is a load-time constant in the daemon and the installed connector, an action
change requires restarting the daemon and reinstalling the extension, not only a
reload of the page.

## Drawing chain

Drawing is a set of explicit deterministic stages with inspectable artifacts.
The offline compiler must work without an editor; landing is a separate step.

- **Planning.** `engines/replay.py` is the default golden-replay planner;
  `engines/generate.py` plus `engines/layout.py` is the generic fallback.
  `replay.replay_or_solver(...)` is the only chooser and returns
  `(plan, source)`, with a fallback explained in `plan.notes`. `draw.py` never
  calls either planner directly. `engines/assemble.py` is not a third planner:
  it turns templates plus a spec into a model and a `PageLayout` and hands them
  to the same replay path.
- **Compiler and page composition.** `engines/drawcompiler.py` accepts a
  `CircuitSpec`, a `PresentationSpec` and a measured symbol profile, then emits
  legal `LayoutPlan` variants, best first. It computes geometry from pins, the
  lattice and the stated page, not from a reference drawing. The independent
  readability gate and grammar checker are acceptance; failure categories are
  `facts-missing`, `circuit-invalid`, `layout-unsat`, and `presentation-poor`.
  Failure rounds are reported per attempted search round, not padded to a fixed
  length. `engines/pagecompiler.py` composes modules into `PageLayoutPlan`
  (`core/pagelayoutplan.py`).
- **Landing.** `engines/drawapply.py` turns one candidate into a `draw-module`
  `ChangePlan`, carrying spec/layout digests, the geometry table, page identity
  and the primitive census. `draw apply` checks guards and postconditions, places
  parts and values, reads pin geometry back before wiring, applies wires/flags,
  runs the plan's netlist and canvas checks, saves, and renders. Placement poses
  go through `engines/draw.py::editor_pose`, whose measured transform is kept in
  one place.

### Where a drawn layout comes from (053)

The page rules are part of the drawing contract:

- Page-level modules are physical islands, and **no conductor may join two of
  them**. Inter-module nets are named at each end (a rail by a flag); a chain that
  needs direct copper must live in one module. A page-level `flow` edge marked
  `mainPath` is refused before compilation — merge the islands or remove that
  key. `flow` states reading order; an island's own `mainPaths[]` still routes
  inside it.
- Page locks pin a part to an absolute page point; existing page objects act as
  keep-outs. The page path is selected when the presentation carries `modules[]`;
  `draw compile` and `draw apply` use the page document's embedded plan. Offline
  plans are never landed without being built against a page, and a plan carrying
  an existing page refuses a new-page argument.
- The grammars in `engines/grammar/` bind circuits structurally (pin/role and
  stated facts, never designator prefix or value) and emit topology constraints
  and obligations. `power_entry`, `voltage_divider`, `flyback`, `ldo`,
  `rc_lowpass`, `ic_periphery`, and `mixed_island` are draw-owned; the grammar
  base defines the constraint vocabulary. Conventions and style rules are specs
  for code, not prompts.

**Values are read, and judged (676).** The bind is still the structural one
described above; what 676 added is a judgement over the values the bound
circuit states, and it is three checkable things. *The numbers are read* —
`voltage-divider` reads both arms' `Value`s and reports `V_calc` and `err`
(only when the contract prices **both** ends of the chain: one end priced is
not a requirement, and the note names the end that is unstated); `flyback`
reads the feedback pair and the reference the contract names and reports the
ratio; `power-entry` reads the rating of the series element against the
`continuousCurrent` its rail declares — speaking of it as a fuse only when the
part's own fields (`Value`, `params`, `symbolRef`, `mpn`) say so — and a
capacitor's voltage from `Value`, `params` or the symbol's own name;
`ic-periphery` refuses a core row whose five identity fields (`symbolRef`,
`Value`, `mpn`, `lcsc`, `params`) are all empty. *The tolerance is the
contract's to state, and this build supplies none* — the one machine-readable
slot beside a subject is `decisions[<subject>].value` (`±1%`, or an absolute
voltage or current); with no such entry the computed numbers are reported and
the note says **no declared tolerance, so not judged**, and no default is
written into these grammars (the divider's own test asserts neither `1%` nor
`5%` appears in the note it emits). *A value that cannot be read is a
`facts-missing` failure that quotes the field*, never a silent pass —
`Value 'banana'`, *an empty Value*, `symbolRef 'Fuse-1206'` each arrive as a
`facts-missing` naming the designator, quoting what the field says, and
naming the field to write in its `action`; a ratio that misses a **declared**
tolerance is `circuit-invalid` instead, because there the facts are present
and they disagree. A judgement moves no part: the note and the failure live in
the evidence, and the geometry it accompanies is the geometry the values never
touched (pinned by `tests/test_676_divider_values.py`,
`test_676_flyback_values.py`, `test_676_power_entry_values.py` and
`test_676_periphery_roles.py`).

The explanatory context for this clause and the four grammars is preserved in
the [value-clause guard](../tests/test_676_docs_value_clause.py) and the
[architecture history archive](archive/architecture-notes-history-2026-12.md).

## Where design intent comes from (090 A1)

`core/designintent.py` is the fourth contract, prior to the circuit,
presentation and layout contracts. A `DesignIntent` document has
`intentVersion` and three sections — `requirements`, `blocks`, `decisions`. It
is what a circuit is judged against, so it is written before the other
artifacts and is where conflicts are resolved:

- the schema is closed and an optional field with no answer is absent, never
  written as an empty placeholder;
- provenance rides on every entry over the repository's three-state order
  (`user_stated` > `verified_recipe` > `ai_asserted`), with an unstated basis
  read as `ai_asserted`;
- the tool validates and asks, never rewrites a judgement: an unstated rail or
  closure obligation is reported as `intent-missing`, not invented;
- regeneration preserves every existing answer. `designintent.merge` adds slots
  the drawing now owes, marks disappeared objects `stale`, and leaves the bytes
  of every existing entry untouched.

The enumeration of rails, chains and bus families lives in
`core/architecture.py`; because it is in `core`, it may not import `engines`.
The contract lands at `~/.boardwise/design-intent/<projectUuid>.json`
(`--intent PATH` overrides; `BOARDWISE_HOME` moves the store). `checkup` and
`boardwise arch` read it; `boardwise arch --intent PATH` is the explicit writer.
A run not asked to regenerate never creates a file in the user's home.

## Three coordinate spaces (corrected 2026-09-18)

Three spaces coexist; only one conversion is ours to make.

| Space | Units | y axis | Who sees it |
|---|---|---|---|
| **file** (`.epru` records) | mil | down | parsers |
| **canvas** (live editor API) | page units, 1:1 with file | up | engines, editor |
| **mm** | millimetres | — | human-facing reports only |

Rules enforced by [`tests/test_coordinate_guards.py`](../tests/test_coordinate_guards.py)
and the layer guard:

1. **One conversion at the parser boundary.** `parsers/schematic.py::_page_y` /
   `_page_box` apply the single negation (`stored_y = -canvas_y`); models and
   engines downstream already speak canvas coordinates. The named
   `engines/generate.py::canvas_pin_offsets` entry point is kept as the guard's
   check-in point for pin geometry; it is not a second conversion.
2. **`engines` never speaks mil or converts units.** `mil_to_mm`, `mm_to_mil`,
   `25.4`, `39.37`, and their decimal variants are forbidden under
   `src/boardwise/engines/**`. The unit constants and `core/geometry.py`'s
   `transform_point` are shared from `core`.
3. **Parsers do not name canvas coordinates.** Identifiers containing `canvas`
   are forbidden in `src/boardwise/parsers/**`; comments, docstrings, and the
   format record type `"CANVAS"` are not code identifiers and remain allowed.
   `transform_point` lives in `core/geometry.py` so parsers and engines share it
   without a layer inversion.
4. **Names carry spaces.** Canvas coordinates end in `_canvas` (for example
   `part_positions_canvas`); file coordinates end in `_file`. At a seam the
   suffix makes the arithmetic checkable.
5. **mm is output.** It appears in report text, not in rules or internal
   comparisons.

## DSH plugin boundary

`dsh-plugin/` is a thin TypeScript adapter over the local Python CLI. It owns
tool registration, argv/file transport, host projection receipts, delivery
gates, and rendering tool results. It spawns the `boardwise` CLI and returns its
exit code, complete JSON artifact, and output paths. It does not reimplement a
parser, rule, candidate filter, severity decision, or verdict. `draw compile`
and `draw lint` tools return the CLI's complete `--json` file only when the CLI
wrote it; an accepted exit without that file is an error. Offline draw tools do
not expose live page or apply operations. The tool surface remains read-first;
write actions require the CLI's own identity, authorization, preview and
readback guards.

### Historical local beta deployment (2026-12-05)

On 2026-12-05, `boardwise-dsh 0.6.5-beta.700an.2` was installed into this
machine's `desktop` profile as a **deployment adaptation, not a release**. It
pinned a private backend and moved the installed JSON transport/default plan directories under
`E:/boardwise/.tmp_boardwise_dsh` to avoid sandbox writes outside the workspace.
TypeScript still recomputes nothing, the repository package files were untouched,
and nothing was published. A four-part RC `draw compile` result of `ok=true` was
**neither a visual pass** nor a whole-board performance claim. This is a
historical local deployment record, not the current release version or a
portable package; details are in the [architecture history archive](archive/architecture-notes-history-2026-12.md).

## Rust boundary and migration discipline

`rust/` is a minimal Cargo workspace with two crates:

- `boardwise-core` — language-neutral JSON projections, layout geometry hashes,
  contract input-schema validation, structured CLI envelopes, `.epru` line-frame
  and library projections, and approved IPC/geometry/model/connectivity slices.
- `boardwise-cli` — explicit process boundaries such as `differential`, `smoke`,
  `module-import`, `review-math`, `geometry`, and `model` stdin/stdout commands.

It is not an alternative `boardwise` CLI, does not connect to the editor or
daemon, and does not yet take over review orchestration, container consistency
decisions, layout/routing algorithms, or the general command surface. No PyO3,
WASM, or Node native addon is introduced. The workspace carries one version and
the Python side rejects a Rust binary whose reported version differs from
`boardwise.__version__`.

Migration proceeds in explicit vertical slices:

1. Preserve a pure-function/geometry slice first, then parser/model, review,
   draw, and daemon last. New 0.6.x tools/engines default to Rust unless an
   exception is recorded; legacy tools migrate through contract alignment →
   Rust default → temporary Python fallback → removal of the old path.
2. A Python fallback is transitional and never becomes a second business
   implementation. Production calls run per batch at a declared process
   boundary, never by spawning Rust per function, record, or net.
3. Every migrated slice is checked against the existing behavior through
   `contracts/differential/` and the Python/Rust comparators before it becomes
   default. Golden outputs are not regenerated for unrelated changes. Shared
   contracts/boundaries use the integration lock; migration and algorithm
   changes do not share a batch.
4. Toolchain gates are `cargo fmt --check`, `cargo clippy -- -D warnings`, and
   `cargo test --workspace`; `rust/target/` is not committed. Schema validation
   must keep Python/Rust agreement, and corpora marked ignored are not passes.
   The complete boundary and slice register is in
   [Rust platform](rust-platform.md).

## Model-freedom boundary

Skills and convention documents are specs for code, not runtime prompts that a
model is expected to obey. Freedom is removed by deterministic code and hard
gates; the model never holds a geometric decision at runtime.

| Decision | Runtime owner |
|---|---|
| component coordinates, rotation, wire routes, net naming, page geometry | deterministic code only (replay/solver/lint) |
| connectivity and layout acceptance | hard gates (per-pin comparison, layout lint); failure blocks the bridge call or rejects the artifact |
| strategy choice (replay vs solver, naming mode, golden source) | model may choose, and every choice is gated by the same checks |
| authoring or changing implementation and tests | model may write; tests, independent re-verification and review gate it |
| novel circuit without a golden source | model proposes structure; placement still comes from compiled rules and templates |

Every new feature states which decisions remain with the model; the default
answer is none at runtime.

## History and authority

The authoritative current contracts are this document and the executable guards
that read the code and manifests: `tests/test_layer_rules.py`,
`tests/test_owner_rules.py`, `tests/test_coordinate_guards.py`,
`tests/test_action_catalogue.py`, `tests/test_doc_claims.py`, and
`tests/test_676_docs_value_clause.py`. A prose rule whose guard is missing is
not yet a guarantee. Earlier v0.3 rationale, module-owner batch history, retired
planning phases, coordinate measurements, the 676 value discussion, and the
2026-12-05 local beta record are kept verbatim in the
[architecture notes history archive](archive/architecture-notes-history-2026-12.md).
