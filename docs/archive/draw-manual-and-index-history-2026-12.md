# 绘制手册与任务索引历史归档（2026-12 快照）

## 归档元数据

- **来源文件与移出范围**：
  - `docs/draw.md`：原第 869–992 行（岛空间审计的逐页 census/页锁/共享网细合同）、第 993–1352 行（543B–548J 服务支路等合同）、第 1457–1659 行（548D3D-F1 到 591 工作单）、第 1835–1924 行（548C3/C4 合同与实测）、第 1946–2366 行（原落图 SOP 全文）、第 2367–2482 行（700H/I/J 与 0.6.6 多 group 装配）。正文中的 715A–717K 批次流水也在此保留原文。
  - `docs/draw-agent-assets.md`：原第 233–253 行（可直接学习的历史证据段）。
  - `tasks/SCHEDULE.md`：原第 11–24 行（549 首次配对历史长段）、第 26–52 行（旧版本排期表）、第 204–394 行（历史主攻与 038Q 长表）、第 423–465 行（540/200 收口与 548K 四批）。
  - `tasks/draw-line.md`：原第 14–96 行（旧版整合落点、715–717 逐批读数、Test V4 修复计划第一轮）、第 106–203 行（0.6.8 候选及 11-30 落点）、第 290–292 行（旧 worktree 档案）。
  - `tasks/TASKMAP.md`：原第 23–184 行（§0 的逐批状态与历史背景长段）、第 734–746 行（旧待人工核对注记）、第 747–807 行（700AM–717K 原始状态列）。任务行本身仍留在现行索引，只把冗长状态压成索引摘要。
- **目标路径**：`docs/archive/draw-manual-and-index-history-2026-12.md`（git 跟踪归档文件）。
- **归档日期**：2026-12-22。
- **敏感信息审查**：移出内容均来自本仓库已跟踪的公开文档与其原文，不含密钥、个人隐私或工程容器文件；本归档为纯文本历史快照，不改写历史读数。**归档 ≠ 回收**。
- **阅读纪律**：以下全部是**带时间点的历史快照**，其中“当前/工作树/未提交/已发布/验收通过”等说法只代表当时那一刻；不代表当前代码、工作树、发布或视觉验收。现行手册见 [`docs/draw.md`](../draw.md)、[`docs/draw-agent-assets.md`](../draw-agent-assets.md)、[`tasks/draw-line.md`](../../tasks/draw-line.md)、[`tasks/SCHEDULE.md`](../../tasks/SCHEDULE.md) 与 [`tasks/TASKMAP.md`](../../tasks/TASKMAP.md)。
- **内容**：以下按来源文件分节，移出的段落原文保留；Markdown 相对链接已按 `docs/archive/` 的深度换算，`evidence/`、`outputs/`、`.tmp_*` 等本地产物一律写行内代码路径。

---

### 一、`docs/draw.md` 移出的原文

#### 1. 岛空间审计的页级细节（原第 869–992 行）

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


#### 2. 543B–548J 服务支路等合同（原第 993–1352 行）

#### Service interval for a uniquely served shunt (543B)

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

#### Local service seats and rails (548D3C1)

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

#### The island placer consumes the declaration (700F)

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

#### Two-part series declarations (548B1–B3)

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

#### Service channels, paired labels and final-plan bounds (543C–543F)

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

#### Paired shunts and final printed rows (543H)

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

#### Visible carriers and route-aware flags (543I)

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

#### Second topology and constructive clusters (543G)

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

#### Opt-in compact page arrangement (548D3X)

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

#### Panel reading declarations (548D3X3A–C, final drawing replay pending)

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


#### 3. 548D3D-F1 到 591 工作单（原第 1457–1659 行）

#### Independent divider chains in one module (548D3D-F1/F1A)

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

#### Forced topology without a core chain (548D3D-T1)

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

#### Host port columns (548D3D-P1)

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

#### One shared-net reading for branches and relations (547S)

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

#### Pin names and numbers in plan expectations (547F)

`drawapply.module_plan` resolves a circuit pin token through the profile's real
number, its `Pin Name`, and a `<port>-<function>` alias segment. Plan islands
are then stated by pin number, matching the plan's own pin table and the live
read-back. A name shared by sibling supply pins stays one node and is expanded
only through the existing role-sibling rule. Unknown or ambiguous tokens are
still refused rather than guessed. This fixes the measured STM32G431RBT6 case
where `PA3` means pin 17 and `NRST` means pin 7 (`PG10-NRST`), without changing
the existing numeric-pin path. Regression: `tests/test_547_named_pin_plan.py`.

#### Automatic and agent-adjusted tracks (547G, G4 partially verified; paused)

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

#### Route and provenance seal (590)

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

#### The work order becomes a ChangePlan input (591)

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


#### 4. 548C3/C4 合同与实测（原第 1835–1924 行）

#### 548C3 / 548C4 public contracts on compiled pages (2026-11-08)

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


#### 5. 658 落图 SOP 原全文（原第 1946–2366 行）

### 落图 SOP（自 SKILL.md §3.3 迁入，2026-10-06 减重 124）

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


#### 6. 700H/I/J 与 0.6.6 多 group 装配（原第 2367–2482 行）

### 700H：mainPaths 的 `attachments`（宿主位于链的哪一侧）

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
  在指定侧换用镜像姿态，让开 C13.2、D3.2。逐脚与姿态对照（`evidence/draw-tap-occupancy/REPORT.md`）
- 侧与链轴必须垂直：链在宿主默认姿态下沿其附着脚方向展开，因此左右侧对应的链是竖向、
  上下侧对应的链是横向；几何上不可能的侧具名拒绝，不猜。

### 700I：attachments 的中间网按链序布线（脚 → 中点 → 脚）

700H 只摆了宿主，中间网的三个脚仍按 `_chain_order` 的**角度**排链，于是
`R8.1 → R7.2 → U4.REF`：主干被画成绕开宿主的一个 `-50` U，再接 35 的中点引线，
**125** 单位铜箔盖在 **70** 单位的主干上。分压中点是一个 T，不是三脚绕环。

- `_attachment_chains` 从同一个 mainPaths 项读出中间网的脚序。宿主脚就在中点时，
  主干分成 `R7.2 → U4.REF`、`U4.REF → R8.1` 两段。单宿主为避旁脚而退开时，R7.2、R8.1
  和 U4.REF 各接原中点，三段线汇成有结点的 T。两种接法均使用既有 `_route` 与
  `_junction_dots`。[分压中点与旁脚回归](../../tests/test_draw_attachment_foreign_pin.py)
- 其它网、以及不写 `attachments` 的文档继续用 `_chain_order` 的角度链；无附件的 plan
  几何 sha 逐字节不变（700I 有回归钉）。
- 该中间网若还挂着这条链没建模的脚（第四脚），**具名拒绝**并列出该脚：主干没有中点可
  供附着，静默丢脚是唯一不能出现的结果。链序与实际脚集不符同样具名拒绝（`cut off` /
  `not on it`），绝不把错链画成短接。

### 700J：`islands[].side` 的**页级**消费（只决定槽位，不碰岛内几何）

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

### 0.6.6：多 group 装配、part-first 链与内部 `lcedaapply`

0.6.6 只把下面四件事做到各自证据写明的范围：页面入口能装配已声明分区的多 group 板；
part-first 链的奇偶与来源名有具名判据；官方 CLI 的内部写传输有封闭边界；六缝审计
（S1 网表/组/电气、S2 原生证据/逐脚/闸、S3 plan/apply/写与持久化、S4 编译/布局/文法、
S5 CLI/DSH/合同、S6 预览/渲染/文字/公开文档）的可复现项已修。超出这些范围的组数、
拓扑与真机视觉仍未证明。

#### 多 group 整页装配（701A）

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

#### part-first `mainPaths`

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

#### 内部 `lcedaapply`：只写 API 边界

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

### 二、`docs/draw-agent-assets.md` 移出的原文

#### 可直接学习的历史证据（原第 233–253 行）

#### 可直接学习的历史证据

- **agent 工作单闭环**：[`test_agentadjusted.py`](../../tests/test_agentadjusted.py)、
  [`test_591_work_order.py`](../../tests/test_591_work_order.py)。它们证明语义理由可以成为
  ChangePlan 输入，而不是一段无人消费的注释。
- **P44 人工/agent 联合座位**：[`evidence/548J/wifi-canvas/agent-adjusted/RULES.md`](../../docs/verification/548J/wifi-canvas/agent-adjusted/RULES.md)。
  重点是按真实宿主脚侧和功能组联合摆放，供电/回流/文字/宿主路径一起验收；**不是**复制坐标。
- **P42 native art 提取与 manifest**：[`evidence/548P42/README.md`](../../docs/verification/548P42/README.md)。
  可复用“原生组提取、去人工 ATTR、逐脚与来源 hash、限定姿态等价证明”的方法。
- **P108 独立验收**：[`evidence/548P108-independent/README.md`](../../docs/verification/548P108-independent/README.md)。
  有独立重编、逐脚负控、native 载体拒因和缺精确姿态判废，是“机器 ok 也不能交付”的完整样例。
- **moveblock 边界与 P47 附件问题**：[`test_037_moveblock.py`](../../tests/test_037_moveblock.py)。
  说明移动件必须重画导线，label/netflag 附件不能被当成普通远端点。
- **700Q 反例**：[`evidence/700q/direction-fix/REPORT.md`](../../docs/verification/700q/direction-fix/REPORT.md)、
  [`evidence/700q/end-tap/MAIN-REVIEW.md`](../../docs/verification/700q/end-tap/MAIN-REVIEW.md)。
  前四行方向事实修正确实有效；继续扩 attachment 自动座位仍产生短接并回滚。
  **这是自动优化越界的反例，不是质量基准。**
- **P5 agent 功能分解决策与初摆反例**：[`docs/p5-agent-decision.md`](../../docs/p5-agent-decision.md)。
  分压 `R7/R8` 与驱动 `U4/R9` 的拆分和合并无 attachment 对照均被视觉/硬拒否决，
  说明拆/接必须先由 agent 判断并逐次看图，不能用 compile ok 代替功能验收。
  后续 R8 裸改 LayoutPlan 坐标还产生多网短接，**禁止绕过 moveblock 的附件和逐脚后置条件**。

### 三、`tasks/SCHEDULE.md` 移出的原文

#### 1. 549 首次配对历史段落（原第 11–24 行）

> **549 首次配对显式授权（已随 0.6.1 正式版发布，tag `9ffeb3b`）：本地实现、离线验收及 4.1.93 真机/回滚验收完成；4.1.71 仍只有模拟证据**——
> `boardwise bridge pair <CODE>` 用 CLI token 调 daemon-owned `pair.authorize`（政策测试第四个
> `design_write=False` 例外，`risk=write` 不变），daemon 内存单槽 5 分钟 grant，取消 Origin+TOFU
> 授权；错码不作废 grant（红队裁定），失败只进服务端审计；Connector 编号 Web Crypto only，
> `pairCodeUsed===true` 才轮换。读数：主代理 Python 聚焦 **455 passed / 3 skipped**、Connector
> **608 passed** + typecheck、DSH **137 passed / 1 skipped** + build、Rust **111 passed / 4 ignored**、
> CLI 合同一致；**全量一轮 10611 passed / 25 skipped / 1 xfailed / 23 failed / 5 errors，不是全绿**
> （两条 537A 政策红已补登记、聚焦 126 passed 关闭；4 处 549 测试审计写根目录已改 `tmp_path`；
> 其余为既有货架数据、绘制线在途与 MSYS 环境错误，未跑第二轮）。**真机（EDA 4.1.93 `test V4`）**：
> 独立 home 首次 `bridge pair` 成功、`authorizedBy=pair.authorize`，`checkup` 得 77 components /
> 225 nets（exit 1 是工程自身 85 项 ERROR、`incomplete`），daemon 重启后旧 token 自动重连，
> 回滚后 Connector 0.6.0 / daemon 0.6.1 两窗口 connected、指纹不变；证据
> `outputs/review/549_real/ACCEPTANCE.md`。4.1.71 只有模拟 Origin 证据；
> 部署时 daemon 与 Connector 必须同步。版本号与 Release 另批。

#### 2. 旧版本排期表（原第 26–52 行）

| 版本 | 内容 | 状态 | 依赖 |
|---|---|---|---|
| **v0.5.14**（内测）✅ 10-17 已发 | main 已落：187c / 188A / 188B / 189A1 / 189A2 / 189B / 189C / 189Cf / 190；+ **190S** 底层丝印真机定标（含 editor_pose 上机对拍） | 190S 开工（10-17） | test 窗口在线 |
| **v0.5.15**（**正式版**，岳 10-17 裁）✅ 10-17 已发 | **515B** 保密闸/dsh/文档 12 洞（pre-push 解析失败拒推、hygiene 读不到文件 exit 1、zlib 假头吞流、`-n +8` 绕过、钩子可执行位、dsh 截断标注…）· **516** 岳审查反馈：A1 同电位豁免按绝对电压判、A2 载流按连通分量展开、A3 needs-datasheet 侧车自动并入 + B1/B2 + C1-C5 · R4 实验④结论记档（菜单点击免重载激活成立）· **201C 布线协商踢出本版** | 三闸全过：挖洞✓（23 洞→12 修复）· 实测✓（6242 passed / 0 failed）· 上机✓（双窗热更 verified、在线离线 47/47 对拍、draw lint 0 error） | — |

> **201C 处置（岳 10-17 裁 A）**：201C 布线协商**不进 v0.5.15**。150 落地页回归已实锤——
> 软预留走廊把义务网通道占住，逼 `FB_SENSE` 改走竖段，host 印的**网名行**沿竖段竖排压在 `R8` 器体上
> 0.5 单位，readability 硬拒；而 `FB_SENSE` 恰是 `core/textmetrics.py:126` 已记录的模型例外
> （`WIRE_NAME_MODEL_EXCEPTION`，15/16 吻合、它是唯一例外），readability 从未接这个例外。
> HEAD 对照：HEAD `ok=True`（1 合法候选，5 rejected 全「same geometry」）→ 201C `ok=False`（5 变体全死）。
> 改动整体 backup 在 `.tmp_201c_hold/`（router.py `3375da5b` / drawcompiler.py `221c8c9a` / 201c.patch /
> test_201c_routing.py / test_116 预算版），复活时**按 A 修**：布线后自检网名行，压器体/文本则把名字行盒
> 加进 `blocked` **单网重布一次**（201D 文本行代价的雏形），不接线例外豁免。
| **v0.5.16**（**内测**，岳 10-18 裁） | **审查线资料获取（R6）三连**：**520** `parts hunt` 批量寻址（C 号 → 立创 detail API → `pdfUrl` → 下载 → 带页码 `.txt`；46 颗板 24 个唯一 C 号冷启 41 s、热缓存 1.2 s / 0 外呼；`--offline` 零外呼出工单；只发 C 号，`hunt-audit.jsonl` 逐条留证）· **521** `--apply-facts` 收 AI 读 txt 的产出（六道闸，最硬一条**引文逐字**；改一个字 → `no candidates/` 目录）· **522** `facts_verified` 布尔 → `facts_trust` 三档（`candidate` / `machine_verified` / `verified`；**判据=结论 vs 数字**，十一条算数字的规则吃机器核验、结论类仍要人工；每条 finding 统一带「未人工确认」；verdict 不涂绿）· 附带：`docs/drawing-algorithm-brief.md`（绘图困境/证伪路子/接口，给外部算法推演用） | 三闸：挖洞（522 自审出 2 处回归并修）· 实测见下 · 上机待做 | 真机 daemon 需重启以载入 0.5.16 |
| **v0.5.17**（**内测**，岳 10-18 裁：修完再做真机核验） | **v0.5.16 挖洞补做**（5 缝只读 swarm，46b9c1f..ea6b1ce）→ 12 条高严重级缺陷全修：**521 的引文闸**（纯子串 → 10 字符/3 token 下限 + 两端词边界；`pin_appears` → `pin_appears_in_evidence`，pin 必须印在这条 claim 引的那几行里，一并钉死「引文与事实不绑定」）· **522 的两条绕过**（`OpenDrainPullup`/`UsbCcPulldown` 直接读 `entry.facts`，现在走 `FactsRule.admissible`；四处裸读 `entry.category` 改走 `shelf_declaration`）· **保密审计**（新增 `dest` 记目标 host、审计每次运行清空、`--apply` 只收 http(s)）· **假话与崩溃**（`--offline` 报告不再说「都拿到了」、`facts_trust: null` 报错、`--shelf` 继承 uuid/params、无身份件不再 `IdentityLeak` 崩、`quotes: 5` 不再 TypeError、`.txt` 无页码改判 `no-document`）。新回归 6 条 | 三闸：挖洞✓（12 修）· 实测见下 · 上机待做 | v0.5.16 的 release notes 已标「请用 0.5.17」 |
| **v0.5.18**（**内测**，2026-10-19 立） | **527 收口批**（0.6.0 之前必须落地的尾巴，任务书 `tasks/527_pre060_loose_ends.md`）：**527A** `IntentSource` 转发 `rails`/`signals`/`buses`（按文档构造的合成上下文里合同曾被静默读成空）· **527B** connector `readback` 页型守卫（B4：焦点不在 PCB 页时 `TypeError`）+ 信封文档（B3）· **527C** 189A2 跨视图 7/8/6/2 条分类与裁定 · **527D** `parts classify` + `category_trust`（523：机器核验的件终于有分类授予路径）· **527E** 文档收口（189A1 结案不改、088b DRAFT 归档） | **✅ 2026-10-19 已发**（内测，tag `v0.5.18`）：挖洞两条缝 16 洞 / 14 修 2 记 · 全量 6472 passed / 25 skipped / 0 failed · connector 532 + tsc · dsh 50/1 + build · 上机 3 窗 connector 0.5.18 verified（B4 正/反例 + 对照组）；产物 exe `8e547a0b…` / eext `48abe3b5…` / dsh `e84862c1…` | — |
| **v0.5.19**（内测，未排） | **R4-C（岳 10-19 裁）**：`bridge update-connector --no-reload`（写记录、不 reload，点一次扩展菜单生效，**528A 已落工作树**，含 528A-a 版本闸：显式 `--version` 与 `extension.json` 不一致直接 exit 2，避免一次必然假 FAILED 把人赶去卸载重装）；**stub 方案冻结到 0.6.x 之后**（实验④已证明「写 + 点一次菜单」可用，stub 只剩「零点击」的增量，却要换来无认证 WS 上执行远端载荷的风险）。真机已验：`--no-reload` exit 0、instance id 前后不变、无 `--yes` 也不问确认（`outputs/528a/evidence.md`） | **✅ 2026-10-20 已发（内测，tag `v0.5.19`）**：+ **527D2** `category_provenance` 落货架 · **527D3** 17 个分类读点分档感知（`category_verdict` 三态）· **201F** A\* 可采纳下界（A\* 14.2 s→2.05 s，83 预览逐字节相同）· **四条缝的只读红队 21 洞 / 20 修**（含 3 条比改动前更糟的真回归）。读数：pytest 6621 passed / 25 skipped · connector 536 + tsc · dsh 50/1 + build。产物 exe `4a2fda98…` / eext `4f672ec7…` / dsh `e84862c1…` | — |
| **v0.5.20**（**内测**，2026-10-23） | **审查线实板反馈修复**：#83 铺铜包含性判据恒真（间距静默丢行）· #84 载流不建模铺铜/分支（承担铜时细线档降 UNKNOWN(INFO) 逐段点名）· #85 同封装焊盘对误报间距 · #86 旧库 Value 为空按货架 MPN/C 号补容值；**#88 以 5 条 `xfail(strict=True)` 记档**（铺铜弧当弦视图）· **绘图线并回 main**（merge `534d21f`：520a2–533 多岛落图）+ **535 合并暴露三层回归修复**（`2c71844`：pin-text 单模块容忍、地网降级旗标+记账、埋脚逃逸）+ **535 跟进**（`f4f3709`：143 F1 拒绝保持在 gnd 降级之前）· dsh 迁移（`docs/handoff.md`、SKILL 双副本、根 package.json shim `23b2a53`）；dsh-plugin 0.1.3 | 挖洞✓（dsh 子代理只读红队：0 实锤 / 4 存疑记档）· 实测：dsh 侧 6934 passed / **5 环境红**（3 条钩=沙箱拦 msys BaseNamedObjects、1 条 hunt=假接缝+真网络、1 条=并行竞态单跑即绿，机制均定位记档）——**0 红读数待在非沙箱终端补取**（`--basetemp=$env:TEMP\tmp_pt_rel520`）· connector 536 passed + tsc · dsh 50/1 + build；产物 exe `b0e0dce9…` / eext `E523BD6F…` / dsh `16DA3308…` | — |
| **v0.5.21**（**正式版**，2026-10-23） | **dsh 迁移暴露的测试基建三修**（发布 v0.5.20 时被沙箱环境照出的暗伤）：① `parts hunt` 的 fetch_detail 假接缝修复（`cli.py` 函数内局部 import 甩开猴子补丁 → `globals().get` 优先 + 惰性兜底；`test_520_parts_hunt` 离线密封，521/522 两处同名死补丁一并激活）· ② 钩测试 3 条加 sh 共享对象探测 skip（本机 python 子进程受限时自动 skip，非受限环境照真跑）· ③ guard probe 收集竞态根治（`--confcutdir=tests/`，churn 对拍 5/40→0/40）· 附带：epru docstring 抹除机器路径、handoff「在 dsh 里跑测试」基线节 | 挖洞✓（dsh 红队 0 实锤）· 实测✓（**dsh 与终端双边 6936 passed / 0 failed / 25 skipped / 5 xfailed 逐字一致**，互证等价；钩链另有真实 commit/push 触发旁证）· 上机：无新增 bridge/connector 行为面，闸不适用；产物 exe `93a4be1d…` / eext `55FABAA6…` / dsh `16DA3308…`（0.1.3 未变） | — |
| **v0.6.0**（正式版，2026-10-31） | 200A/B/C 报告与高速审查 + 542 反激人工锚 + CH343 示例 + 527D2/D3 + 540 平台准备 + V4 单 PCB 首批 + #89 同网测量与证据披露 | 全量 **8821 passed / 25 skipped / 0 failed**；connector 542、DSH 127/1、Rust 47+显式4；真机 doctor 9/9、evidence exit 0、P4 lint 0/0/0；三件发布件验收通过 | — |
| **v0.6.1**（**正式版**，2026-11-10 发布；工作树定稿 2026-11-06） | V4 多 PCB 与记录一致性 + 041 跨板声明 + 焊盘/货架/去耦/跨视图修复 + 541 R1/R2/R4 opt-in 闸；CH343 成对布局与持久化 + CH340 第二拓扑；DSH 安装与输出加固；**549 首次配对显式授权** | **已正式发布**：main `47713c2`/`8ad625e`/`9ffeb3b`，tag 与 Release `targetCommitish` 均为 `9ffeb3b`（`prerelease=false`、latest）；发布快照 Python 10628 passed / 39 skipped / 1 xfailed（另两条已登记 115/116 的 098 基线差异、0 errors，不称全量全绿）、Connector 608 + typecheck、DSH 137/1 + build、Rust 111/4 ignored；三件附件回读逐字节比对一致；真机边界以本版 Release 记录为准，不把 partial 写成板级通过 | 真实非空多板＋库、4.1.94+ 探针、541 R3/I/R4 桌面部署（隔离实载已验）与 CH340 重开验证仍开放 |
| **v0.6.2**（**正式版**，2026-11-17 发布） | 离线铜路径、真实网络类、V4/PCB 证据、声明式服务支路与布局修复 | Python 11677 passed / 24 skipped / 2 xfailed；Connector 821；DSH 169/1；Rust 177/4 ignored；三件附件已发布 | ARC 几何、非空网络类、V3、真实非空多板与任意自动整页仍开放 |
| **v0.6.3**（**正式版**，2026-11-22 发布） | 在线 direct/多跳铜路径、多单元与跨板位号、手册链、保存候选预检、零候选恢复与页面/局部调整守卫 | 发布前挖洞修复 page lock 二次偏移与 path daemon 提前超时；三件套统一 0.6.3，Connector 893、DSH 218/1、Rust 177/4 ignored；全量、真机、发布件与哈希以本版 Release 为准 | Arc/Pad↔Via、V3、真实非空多板、多跳 DSH 与任意自动整页不承诺 |
| **v0.6.x** | **041 跨板网络**（DRAFT → 细化，040b 已落地）+ **V4 适配**（岳 2026-10-19 裁：**11 月起做**，见 `tasks/038-eprj3-tierA.md` §V4） | 0.6.0 后 | — |
| **0.6.0 后（独立方向）** | **AI 电路语义编译层**：网表 → 类型化、类 C 的可读语言，AI 读编译结果而非原始网表；调研任务 `tasks/038_v4_review_line_research.md` 只登记 V3/V4 共用语义边界，不实施编译器 | 先定义语义合同与可验证还原，再逐规则/逐视图小批接入；不与 V4 适配同批 | — |
| 远景 | **R5 SPICE**：岳 10-17 裁——等**原理图绘制过关** + **041 跨板网络**搞定后再开 | 冻结 | 两个前置 |


#### 3. 历史主攻与 038Q 长表（原第 204–394 行）

  19 旗、lint 0E/0W/0I、网表分区与几何逐脚均 55/55+3 NC、逐岛视觉通过。旧 P36 已删，
  Board2 仅 P1；DRC 仅规格 NC 与库属性 WARN。聚焦 **43 passed**，两处变异均先红后
  字节还原。首轮全量另抓到一个 native 哈希合同钉；对照证明非 native 两页不变，
  合同测试 **21 passed**、主代理原失败用例复跑通过。最终全量 **9390 passed /
  25 skipped / 2 既有环境红**；connector 576、dsh 129+1、Rust 111+4、draw smoke
  与 doc-claims 39 均过。证据 `evidence/543j/`。不做 git 写，持久化未重开验证，
  第二拓扑未做。
- **543K/L 成对姿态、文字与 D± 等长（2026-11-05 工作树）**：岳指出 P37 的 USB
  电阻竖放、B6/B7=60/55。现信号型成对二端支路横向且 shared pin 朝宿主，成对文字
  联合选同侧；两网 localLabelObligation 按几何配对、共同长度同时验两脚。新页
  **P38=`0ec4dc022ef38563`**：R7/R8 横向且文字都在左，CC 各130直连，D± 为
  **40/40、60/60、40/40**；C9/C10 共地、R7/R8 独立地旗，USB 去耦竖直和 CH343
  横向未回退。19 旗、lint 0E/0W/0I、两种逐脚均55/55+3 NC、逐岛视觉通过；旧 P37
  已删，Board2 仅 P1；DRC 仅规格 NC 与库属性 WARN。子代理聚焦 29+30、主代理
  8+10、两处主代理变异均先红后字节还原。543M 首轮全量暴露 auto/V45 兼容回归，
  已补 `stub=straight` 门；auto 与 V45 恢复，P38 重编译逐字节不变。子代理聚焦71、
  主代理35、auto 门独立变异先红后还原。最终全量 **9496 passed / 25 skipped /
  2 既有环境红**；connector 576、dsh 129+1、Rust 111+4、draw smoke 与 doc-claims 39
  均过，证据 `evidence/543kl/`。不做 git 写，持久化未重开验证，第二拓扑未做。
- **543G/N/H 第二拓扑与旧账核销（已随 `44901da` 提交）**：P38 已由543N完成
  关闭重开，**saved_verified**。第二拓扑CH340落 **P39=`62e4828acc56a307`**，
  12器件/36计划导线/17旗，lint 0E/0W/0I，独立逐脚 **45/45+15/15NC=60/60**，
  宿主逐岛视觉通过；P38与Board2 P1保留。通用能力补齐信号支路非去耦判定、
  完整flow阅读列、branchOrder消费与振荡bay，未读参考坐标。证据 `evidence/543g/`、
  `evidence/543n/`。P39持久化未重开验证。最终全量 **9962 passed / 25 skipped /
  14 failed**：12条其他agent货架漂移+2条既有Windows环境红，本批6条回归已全修。
  connector 576、dsh 129+1、Rust、draw smoke、CLI合同与仓库卫生均过。
- **201G/515A/201C/201D核销**：201G当前规格1候选、13条软披露和SEC_12V旗位已钉；
  515A六项旧洞有防回归，旗位预留与页框归属两项已修并变异验证；201C/201D经当前
  实验裁决**不复活**（目标缺陷不可复现、旧patch不可应用、201D前提未满足）。
  证据 `evidence/543h/`、`.tmp_543h_201cd/`。交叉与same-statement指标是独立后续项。
- **547 复杂 MCU 实测未通过（2026-11-07）**：SmartMedicineBox 固件约束逻辑重绘形成
  30件/31网/5NC/8岛完整规格，全页0候选；N>=3重复shunt的共享网/座位/回流联合缺口与
  二件串联支路缺口未关闭。三轮窄修复均无交付并还原生产代码，547C2与真机547B未开。
  复现测试1 passed/1 strict xfailed；任务 `tasks/547_smart_medicine_box.md`，证据 `evidence/547/`。
- **547S 已通过、547D 暂停待续（2026-11-07）**：signal→非GND→GND 统一座位/关系尺/修复/lane，
  主代理87 passed/1 strict xfailed，独立变异通过；整页仍0候选。auto 规格对照消除左列死墙，
  但暴露 LED2/LCD_SDA 标签走廊冲突，未改生产；547E 串联与自动线真机串跑未开。
- **547G 辅助整页 G1–G3 完成、G4 部分完成，当前暂停（2026-11-07）**：自动与 agent-adjusted
  分账，辅助线复用现有 LayoutPlan/ChangePlan、lint、逐脚与渲染入口。30件/31网/5NC/8岛辅助页已过
  离线双层页面闸、独立逐脚/NC 与逐岛视觉；真机 profiles 18 份/122 条记录；test V4 / P41 apply
  30件/95线/57旗、write.calls=242 未 force，位号由实时池分配；主代理 lint 0E/0W/13I（12 条旗标
  方向 INFO 保留，`sch.modify_primitive` 不支持 netflag），宿主网表 30/30+31/31+5/5+0短路。
  DRC 0 error/200 warn `passed=false`，**不得称通过**；持久化仅 `saved_unverified`。剩余：岳手动
  关闭重开 test V4 后只读比对、完整四线/卫生检查与最终复验；本批未跑四线。辅助成果不关闭 547D/E，
  不是自动整页、不可直接投板。547F 命名脚修复已验收（仅聚焦 197 passed/1 strict xfailed + 变异）
  但未提交。详见 `tasks/547_smart_medicine_box.md` §547G，证据 `evidence/547/g4/`。
- **548 自动绘制能力阶梯（2026-11-08；不绑定 0.6.1）**：**A 完整 N≥3 面板支路出口通过（限已测电路族；A-R 补齐灯/蜂鸣器）**（语义窄门 G1–G9，547A
  `--runxfail` 2 passed，4 负控 gate 开/关 74 passed / 2 skipped）；**B 已由岳全部按推荐并由
  B1–B3 落地（数据合同 / 跨文档校验 / 串联几何，见下方三条）**；**C 部分通过**（A/C/D 8/11 单岛变体过、B 0/3 长文本过拟合、
  E 0/2 组合未打通）；**C2 批次前提被证伪**（mcu 的 4 节点与岛数无关，生产代码零改动）；**C3 的
  ②③④ 已落**（成员名过 `_profile_pin_ruler` 解析成脚号、页 label 改画自有水平承载杆、④ strict
  xfail 钉覆盖洞；只改 `pagecompiler.py`；① 已裁禁标签旗入库、C7 三次未通过，一行未碰）；**C4 的 B1 落、B2/B3 未落**（只改
  `drawcompiler.py`，闸点名的 `texts × labels` 相撞才补墙重建 ≤4 轮、无碰撞 0 轮 ⇒ 零移动）；
  **R 只补测试与文档、无生产改动**：聚焦 85 passed / 2 skipped / 1 xfailed，两次独立变异（C3
  `preferred` 改错 → 1 failed/4 passed/1 xfailed、C4 `TEXT_LABEL_REPAIR_ROUNDS=0` → 3 failed/1 passed）
  恢复后哈希 `975e6b1c…`/`9c4e5264…`。索引与停止条件见 `tasks/548_drawing_capability_ladder.md`
  §5–§18（§17 为 548A-R/548B3-R 验收缺口复审，两项已关闭、第二轮全量 16 failed / 10130 passed、0 errors、added=[]、removed=[]；§18 为 548D1/D2/D2R——D2 两版均未通过、生产净零改动），证据 `evidence/548A/`、`548B/`、`548B1/`–`548B3/`、`548C/`、`548C2/`、`548C3/`、`548C4/`、`548R/`、`548C5/`–`548C7B/`。
- **548D3（2026-11-09，局部推进，未闭环）**：base MCU 的原 7 条 xfail 已真实通过后摘除；WiFi
  单岛通过机器、逐脚与主代理放大目检；连续旗引线、页/岛 `PWR-+3V3` 回退和局部文字修复保留，
  CH34 `allMatch=true`。强制 topology 仍 0 候选；整页需要 **1694.75×1009**，放不进 1170×825，
  MCU/整页视觉未签。未接消费者的 corridor binder 不算已交付能力。未调预算/排名或放大图幅，
  548E/547G 继续暂停，未做 git 写。当前交接与复验状态见 `evidence/548D/HANDOFF.md`。
  第二轮全量 **10261 passed / 25 skipped / 1 xfailed / 16 failed**，新增7条兼容回归已消除，
  余16条与既有名单一致，不称全绿；connector 576+typecheck、DSH 137/1+typecheck/build、
  Rust 111/4+fmt/clippy通过，三项独立变异均先红并cp/hash恢复。
- **548D3X（2026-11-10，通用页级 compact 小批通过；548D 未闭环）**：普通岛框最小净距仍 40，
  当前 MCU/WiFi 真实框仅靠 packing 放不进 1170×825。默认关闭的 compact 声明、有限二维 packer、
  端口定点回放、attach/mainPath 与旧网格回退已接生产；主代理聚焦 **215 passed / 1 skipped**。
  固定页compact与attach-bottom各6变体、0候选。panelGroups的数据、电气/切片与placement已推进：
  base/topology均真实2×2，默认near=300，host逃逸/spread预留/重绑与hard面积梯度均落地；
  主代理两项有效变异恢复，最终组合 **224 passed**。最小fixture随后 `dc.compile` **ok=True /
  hard=0**，但主代理亲看最新渲染：2×2成立、GND外框仍在，**9交叉31弯，视觉拒收**。
  per-pin无座、聚簇与seat回放不一致、簇内短接出现5簇3座，seat-first需要新合同，目标在本轮
  **blocked**。后续A新建seat-first合同，B接受 `agent-adjusted`，不得冒称automatic。
  真实整页与本轮全量四线未做，548E/547G继续暂停，未做git写。证据 `evidence/548D/page-layout/`。
- **548D3S7/B3（2026-11-10，生产候选已出、视觉未过）**：ServiceSeat与path-first生产已接，
  `dc.compile` ok=True / hard0，3V3六枚、GND五枚，LED2真实fallback；两项变异先红恢复、CH34 MATCH。
  主代理亲看 `service-seat/path-first-final.svg`：LED1长1220、全页4交叉，视觉拒收。下一批只处理LED
  信号走廊与标签/布局共同约束；真实MCU/整页未验收。提交前全量pytest
  **10628 passed / 25 skipped / 1 xfailed / 16 failed**（均既有），connector 608、DSH 137/1、
  Rust 111/4通过，不称全绿；548E/547G继续暂停，提交前未做git写。证据
  `evidence/548D/service-seat/` 与 `evidence/548D/HANDOFF.md`。
  547G 的暂停收口另算，辅助页不抵扣自动能力。**完整四线已执行**：pytest **10022 passed /
  25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**；16条均非548R新红（12条既有
  货架/分类漂移、2条既有115/116、2条Windows环境），connector 576+typecheck、DSH 137/1+
  typecheck/build、Rust 111/4+fmt/clippy均通过；仓库卫生exit 0，不称全绿。
- **548C5 B2 文字宽度节距（2026-11-08，未通过，生产已还原）**：统一加距与逐件外推均使
  MCU 单列分支超过二维 `near_limit=300`，不是所有布局无解。主代理聚焦 **87 passed /
  2 skipped / 2 xfailed**；connector/DSH/Rust 通过；完整 pytest **10024 passed / 25 skipped /
  2 xfailed / 16 failed / 1 warning、0 errors**，失败节点与 548R 相同、无本批新增。
  注入二维座位的探针经主代理复核为两个候选、hard=0、26 网连通、0 短路，非自动生成能力。
  下一步实现同岛二维座位的闭式生成规则，不默认折行、拆岛或放宽 near。证据 `evidence/548C5/`。
- **548C6 同岛二维支路座位（2026-11-08，离线三关已过；548C6R已收口）**：B2 由生产救援轮自动
  生成 1 候选 `814ed66f…`、hard=0、26网各一节点、0短路、全文完整；C5 strict xfail 已摘为
  3 passed，C6 为12 passed。主代理聚焦 **120 passed / 2 skipped / 1 xfailed**（四负控74/2）、
  CH34 pinned不变，两项变异均先红并cp字节恢复，最终生产渲染逐区目检通过。548B 合同已由 B1–B3
  落地（见下方三条）；B3/548C2① 已由岳 2026-11-08 裁定禁网络标签、允许库内旗标（C7/C7A/C7B
  三次未通过、另批）。多岛与 548D 自动整页、548E 真机前提仍未具备；547G 继续暂停。证据 `evidence/548C6/`。
- **548C6R 绕针后 leg+tail 最终复核（2026-11-08，已通过）**：tail 远端跨网针重合经主代理
  复现后，生产用同一 `_foreign_pins_on_run` 尺在 dodge 后复核两段，残留即整组回退。C6 **13 passed**，
  主代理聚焦 **121 passed / 2 skipped / 1 xfailed**；B2几何/渲染、leg对照、CH34 pinned不变，
  最终复核变异先红并cp恢复。最终全量 **10038 passed / 25 skipped / 1 xfailed / 16 failed /
  1 warning、0 errors**，与548R及第一轮均无新增红；connector/DSH/Rust通过，不称全绿。
  后续仍只剩 B3/548C2① 的落地（岳已裁禁网络标签、旗标入库，C7/C7A/C7B 三次未通过、另批）
  与未具备前提的多岛/548D/E。证据 `evidence/548C6R/`。
- **548C7/C7A/C7B（2026-11-08，未通过，生产零改动）**：岳裁定禁网络标签、旗标可入库；
  三次路径均未出候选，主代理负证据7 passed。后续聚簇与预留/布线契约另批，C3 xfail未摘。
- **548B1 seriesBranches 数据合同（2026-11-08，通过；完整四线已跑）**：岳全部按推荐；
  新测试41 passed、主代理聚焦369/2、旧摘要与CH34 pinned不变、两项变异恢复。完整 pytest
  **10086 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**，16条均既有
  （12条货架/分类漂移、2条115/116、2条Windows环境）；connector 576+typecheck、DSH 137/1+
  typecheck/build、Rust 111/4+fmt/clippy，不称全绿。证据 `evidence/548B1/`。
- **548B2 跨文档校验与页面切片（2026-11-08，通过；本批不做几何；完整四线已跑）**：V1–V8与
  两个消费者前红24/2转26 passed，主代理聚焦423/2，V6与切片变异恢复；CH34 pinned不变。
  完整 pytest **10112 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**
  （同16条既有），connector/DSH/Rust通过。几何属548B3，不称548B完成。证据 `evidence/548B2/`。
- **548B3 串联几何与独立语法检查（2026-11-08，正例 + 不可落座负例通过，禁止静默回退已落地；完整四线已跑）**：每条声明注入
  两件 `RelativeConstraint`，`compile` 与 `check_grammar` 共用 `_with_series_arms`；座位按文档既有
  axis/progress 与真实引脚，几何 宿主→parts[0]→middleNet→parts[1]→终端，pitch 取原布局
  中心距，非GND终端旗挂臂尾真实脚；未声明/[]不变、不自动识别。生产只改 `drawcompiler.py`
  （最终 `d9ba64ab…`），前红10/4→14 passed，主代理聚焦232 passed/2 skipped；高边`9917b0b3cda9…`、
  低边`5eea1a442ce7…`各3候选、六点单调、middle一段10单位，CH34 pinned MATCH。**三项变异均完成：
  第三项先暴露⑤b覆盖洞、测试加强后才复红**；恢复点当时为`2cc92fc0…`，其后520b2兼容修复
  （`getattr` 默认空元组）得到最终hash。第一轮全量 **18 failed / 10124 passed / 25 skipped /
  1 xfailed**，既有16条外2条新红为520b2两条（SimpleNamespace 无 `series_branches` →
  AttributeError），修后 520b2+B3 **21 passed**，测试未改。主代理亲看渲染两件竖直直链、R在
  LED前、中点短、终端旗在臂尾。不跑真机、不落画布、不称 lint 宿主 DRC 或自动整页；
  第二轮最终 **16 failed / 10126 passed / 25 skipped / 1 xfailed、0 errors**（`full-pytest-final.log`，
  与548B2基线比较 added=[]、removed=[]，16条均既有，不称全绿）。证据 `evidence/548B3/`。
- **审查线测试反馈（2026-11-04）**：544P 堵住 DSH `commandLine` 凭据泄露；
  544 修 checkup/arch 写盘异常，545 加同目录 OS 互斥与串行 rerun 提示。主代理邻域
  **226 passed**；connector **576 passed** + typecheck；DSH **129 passed / 1 skipped** +
  typecheck/build；Rust **111 passed / 4 ignored** + fmt/clippy；文档/同步哨兵 **57 passed**。
  全量两轮均 **9301 passed**：首轮 25 skipped / 1 个 MSYS `0xC0000022`，次轮 23 skipped /
  3 个过滤 `sh` 后的钩链环境失败。**没有业务回归红，但也不记为全量全绿**；按纪律不跑第三轮。
  在线 C 组 9 条与真实 500+ 器件样本仍未覆盖。任务书 `tasks/544_checkup_output_errors.md`、
  `tasks/545_checkup_output_lock.md`。

### 038Q 原生 CBB（独立方向，2026-11-03 起）

- **11-11：Q1–Q4 支撑批已完成各自范围**：库只读 `lib.cbb.search/get`、上游候选归一化、
  符号文件只读通路、单符号 elibz2 profile；AMS1117 单符号身份/几何已核对。任务书分别为
  `tasks/038q1_cbb_readonly_inventory.md` 至 `tasks/038q4_elibz2_symbol_profile.md`。
  四模块仍 candidate/unverified/notForDrawCompile，其余器件身份未齐。
- **11-12：Q5 已完成 AMS1117 三个电容的真实身份与 elibz2 profile**（C1525/C440198/C45783）。
  三份容器独立解析、确定性复跑和 Q4 邻域 37 passed；两颗 0805 的 footprint UUID 相同但 symbol
  UUID 不同，未共用 profile。C45783 与旧 C0805 实测逐脚 number/tip 相同，body/length 差异保留。
  AMS 的 U.VOUT*、焊盘和其他模块身份仍未关闭，任务书 `tasks/038q5_ams_passive_profiles.md`。
- **11-12：Q6 已接通封装文件只读通路并取得真实 PAD 证据**。离线 Connector 691、Python 192；
  AMS1117 封装 PAD 1/2/3/4 全部读出，PAD 4=e11、顶层 RECT、无孔。现有 datasheet 的
  `TAB IS OUTPUT` 经坐标与主代理看图均属于 TO-252，不是 SOT-223；因此内部同网**未证实**，
  `U.VOUT*` 保持未展开，不用经验补证据。任务书 `tasks/038q6_footprint_file_read.md`。
- **11-12：Q7 已完成 SY8089 双身份与双 SymbolProfile**。C479074/C78988 的 device/symbol/
  footprint 均不同，输入范围、频率、温度、静态电流和 datasheet 也不同；可互换性未证实。
  两份真实 5 脚映射均为 1=EN、2=GND、3=LX、4=IN、5=FB，但 body/tip/geometry hash 不同，
  不共用 profile。身份 204/204、Q4 reader 37 passed，任务书 `tasks/038q7_sy8089_identity_profiles.md`。
- **11-12：Q8 受管 symbol book 已落地**。`blocklib/symbols/{profiles.json,index.json}` 收编六份
  真实 profile 与身份来源；`tools/check_symbol_book.py` 在 clean checkout 重算 loader、来源、
  身份绑定及全部哈希，不依赖 outputs。Q8 38 passed、主代理组合 105 passed，畸形 ref/重复/
  路径/哈希/合并负例均覆盖。仍是 candidate book，不接 compile；任务书 `tasks/038q8_symbol_book.md`。
- **11-12：Q9 剩余身份集中采集完成**。改为按窗口/交付层分批：39 次元数据只读约56秒，
  一次候选部署读取13份符号/profile约9.4秒、一次回滚；不再逐颗部署。book 现有19份 profile、
  覆盖四个候选全部19个唯一 device UUID；主代理97 passed、Q8自身39 passed，validator exit0。
  CH340 的 DTR#/RTS#、Type-C EP与复合编号只作事实保留，通配脚未裁。任务书
  `tasks/038q9_remaining_identity_sweep.md`。
- **11-12：Q10 真实 symbolRef 已落地，Q11 首个离线试点视觉拒收**。SY8089 block 按 opt-in
  绑定七个真实符号，identityStatus=bound；Rust core 41、主代理 Python 105。Q11 编译3候选、
  6/6逐脚一致，但 ic-periphery 未绑定 C_HF/C_OUT/L/R_FBT，且电源/地缺旗标；主代理亲看
  `cand1.svg` 判一眼不像 Buck，**机器过、视觉拒**，不 apply、不晋升。绘制线缺口见
  `tasks/038q11a_buck_grammar_gap.md`，CBB 不改 grammar。
- **11-12：Q12 CH340C 显式电气脚位合同完成**。五组通配由 curation 显式映射成12个物理脚，
  Type-C 复合脚号保持原子，CH340 七 part 绑定真实 symbolRef；U.7 是唯一 NC，其余未声明脚
  与 SBU 进 unstatedPins，connected/NC/unstated 全脚互斥覆盖。Rust core 56、主代理 Python 125、
  子代理邻域189全绿；生成幂等、两处变异通过。CH340 仍 candidate/notForDrawCompile/draft；
  EP 与 GND 的厂家依据未关闭，不做绘制或原生块声明。任务书
  `tasks/038q12_ch340c_electrical_contract.md`。
- **11-12：Q13 CH340 离线试点机器过、视觉拒**。两岛4候选 hard=0、11/11网及NC一致、四负例
  均被抓，主代理 Python 24；但首候选长自动网名重复压字、无电源/地旗、D_ESD未绑定，主代理
  亲看后拒收。**Q11/Q13 及 Q11A/Q13A 的 CBB 绘制相关工作已由岳裁定搁置**：保留现有证据，
  不再推进内部网语义命名、多脚ESD/短载体或旗标，不 plan/apply、不晋升。
  任务书 `tasks/038q13_ch340c_offline_pilot.md`，缺口 `tasks/038q13a_ch340_presentation_gaps.md`。
- **11-12：提交前挖洞四项修复与四线验收完成**。补齐 portPins 未知 key、跨组重复物理脚、
  book/module LF fresh-clone 合同、catalog symbolRef 对拍；Rust core 58、Q8 46。最终完整 Python
  **10873 passed / 26 skipped / 1 xfailed / 1 warning**（534 的 GBK 子进程线程读警告，
  failures/errors=0），Connector **691** + typecheck，DSH **137/1** + build，Rust **177/4 ignored**
  + fmt/clippy。证据 `.tmp_038q14_final/`、`.tmp_038q14_accept/`；绘制项仍搁置。
- **原生 `block_symbol` 仍是样本驱动**：没有真实 CBB 样件就不开阶段 A，库搜索成功不等于
  原生块解析、放置或端口规则完成；**未承诺版本、未承诺发布日期**。
- shared / connector / 规则 / 真机各自单独成批，先读后写；`core/blocks.py` 的
  `BlockSymbol` 是绘图模板域，不是宿主原生块。type 17 仍只是线索，按实测证实或证伪。

#### 4. 540/200 收口与 548K 四批（原第 423–465 行）

### 540 平台准备与后续双主线（2026-10-31 复核）

| 工作 | 当前状态 | 证据 / 锁 |
|---|---|---|
| 540A/B 工作区与解耦 | 已落；142 模块/0 legacy、24 CLI 命令、DSH 10 工具；三入口与集成锁已建立 | `evidence/540/b-behavior-equivalence.md`；shared/CLI/bridge 改动走集成锁 |
| 540C Rust 平台 | 已落；最小 workspace、合同、fmt/clippy、显式语料与 5 case 双侧差分均已运行 | `evidence/540/c-acceptance.md`；不批量翻译、不全局安装 |
| 540 最终候选验收 | Python **8132 passed / 94 skipped / 5 xfailed / 0 failed**；其他门禁读数见证据 | **`evidence/540/candidate-regression.md`**；这是 540 历史候选读数，不替代 0.6.0 最终全量 |
| 540 真机追加验收 | 历史结论为 `conclusion=incomplete / delivery=partial`（0 器件 0 网络），不是板级通过 | `evidence/540/real-machine-instance-20261025-233933/25-final-report.md`；0.6.0 真机另验 |

- 审查线派单：`tasks/review-line.md`；绘制线派单：`tasks/draw-line.md`；shared 集成锁：
  `tasks/shared-platform.md`。两线可独立派小批，shared/全量/真机串行，算法与迁移不同批。
- 0.6.x：绘制算法与 Rust strangler 并行；新工具/引擎默认 Rust，旧工具垂直迁移。
- 0.7.0：Rust 接管全部受支持主流程，不是逐行翻译全部 Python；connector/DSH 薄适配可留 TS。

### 200 审查线收口（2026-10-31 复核）

| 项 | 当前状态 | 证据 |
|---|---|---|
| 200A 报告整合 | **已落 `d2130b7`** | `outputs/200a/report-integration-evidence.md` |
| 200B 高速 A1 | **已落 `d2130b7`** | `outputs/200b/evidence.md` |
| 200C 高速 A2/A3 | **已落 `d2130b7`** | `outputs/200c1/evidence.md`、`outputs/200c2/evidence.md` |

200 批历史集成读数 **8540 passed / 25 skipped / 2 failed** 与失败原文仍见
`outputs/200/acceptance.md`，不改写历史。当前 0.6.0 的最终全量、真机与发布件验收单独记录；
功能门槛已收口不等于发布件已经签发。

### 2026-11-14 绘制线四批（工作树未提交，未真机）

| 批次 | 内容 | 状态 | 证据 |
|---|---|---|---|
| 548K/548K-R | 名字桩带先于旗位预留（`labelPolicy.stubLaneReserve`，默认关闭） | 已落工作树；校准件开关前 `f4f1c58c…` + plan 拒绝，开关后 `plan ok=True` | `evidence/548K/README.md` |
| 548L | 两脚 wire 网直线走廊先预留（同一开关） | 已落；`wired route not found` 归零 | `evidence/548L/README.md` |
| 548M/548M2 | `railClustering` 轨旗聚簇（power+gnd）；3V3 旗舰 6→3、GND 变成 2 枚本地旗 | 已落；默认页 `8802d317cfae…` 仅指纹（不作验收；见 `docs/draw.md` §Baseline） | `evidence/548M/README.md` |
| 548N/548N2 | 组座位避开已预留开放端口房间 | N 未达成（净零）；N2 已并入主仓；三组真实页仍 `ok=False` | `evidence/548N/README.md`、`evidence/548N2/README.md` |

- 全量 pytest 最后一轮 **2 failed / 11070 passed / 22 skipped / 1 xfailed（26:55）**，两条红均既有
  （`test_548d_panel_base` 的 panel 路由次数、`test_193_secrecy_hooks` 的 Windows 环境）；connector 740、
  dsh-plugin 137/1、Rust 全过。**不称全绿。**
- 视觉：旗域已按岳 P44 判据同形，**仍未过视觉闸**（`ESP_RST` 绕行，根因是上拉离宿主脚 180/240/130 单位）。
  逐项差距见 `evidence/548M/p44-comparison.md`。
- 已裁（2026-11-14）：**选 (b)** —— 接受两组声明（R4/R5 右、R6 左、去耦另组），不解冻
  `test_548j_joint_seats.py` 的"跨侧组 = 具名拒绝"；独立 worktree `E:\boardwise-wt-548n`
  **保留为只读证据档案**（不是当前实现）。

### 四、`tasks/draw-line.md` 移出的原文

#### 1. 旧版整合落点、715–717 逐批读数与 Test V4 第一轮计划（原第 14–96 行）

- **代码基线**：正式版 `v0.6.8` 已发布；本地文档提交 `e2d44a3` 已通过双亲 merge `c89eb39` 与 `origin/main` `8ed670f` 合并，连同 `127a5e4`（slim 减负）、`a46569f`（预览修复）、`8f7e88e`（架构说明）、`70add0e`（显式小核心 binding 准入）、`e8af7d5`（R8 核心脚分列摆位与附件回流首段）共 6 笔已推至 GitHub `origin/main`（`e8af7d5`）。工作树跟踪文件干净。下方 12-14/12-16 与 715–717 各段保留为历史派单与当时验收读数。
- **已完成的小批合入（均有测试与 ≥2 变异先红还原）**：
  - slim 第一刀：撤 `compile()` 自动局部标签派生与第二遍 `_compile_once`，聚焦 5 文件 68 passed / 0 failed。
  - `mixed-island` 显式小核心绑定准入：聚焦 287 passed / 2 skipped；`P01–P07` 不再 `circuit-invalid`。
  - R8 布局/回流增量：只取 `_place_core_pin_attachments` 与 `_attachment_rail_stems`/`_attachment_rail_one` 纯增量（不动 slim、不动主线座位重试），4 个新测试从 21 failed 转 23 passed，16 文件广回归 298 passed / 2 skipped / 0 failed。
- **当前真实画得到哪、还差什么**：
  - `hiddenA` 七题在显式 `labelPolicy.highFanout="wire"` 下已能由生产 `main` 自动编出干净双轨梯形并联页（7/7 几何哈希与 R8 已签存档一致，主代理目检双轨梯形可读；但属同母题变体、`wire` 是显式声明非自动推断、离线简化灰框非原生校准）。
  - `P07_chain` 已能自动出候选但 U1.1→R1.1 仍 U 形绕行（`bends=3`），视觉未过；下一枪候选为 R12 `_inline_series_direction` 串联内联方向小批评估。归档光耦自动首稿仍因 `SIG` 标签框偏离锚点、VCC 缺旗、值框压本体 REFUSE。MCU 仍需权威脚映射。
  - 本地另有两条未合并 WIP 分支：`wip/drawapply-carrier-legs-untested`（无测试咬住）、`wip/dsh-draw-workflow-unfinished`（vitest 8 个注册/listener 合同红，未修）。`boardwise-draw` SKILL 与 `docs/draw-agent-quickstart.md` 暂写有 DSH 首调 `boardwise_draw_workflow`，该 DSH 工具未在 `main` 工具面内，改文档/派单时不得向使用者宣称 `main` 已具备此 DSH 工具。
  - 详细三关读数与证据路径见 `evidence/sch-binding-integrate-1222/REPORT.md`（`evidence/sch-binding-integrate-1222/REPORT.md`）。

### 0.6.8 轻量绘制（2026-12-14）

当前按 [068D](../../tasks/draw_lightweight_068.md) 派单。以 712I 四岛版的补偿实线和副边横排为对照。712J 两种合岛均有 16 项硬错误，不再反复改岛名、顺序或阈值试图过关。先验普通电路的默认画法和局部修改，再验 19 件反激图。下文保留第一轮的起点与后续扩页条件。

### 跨题型泛化（2026-12-16，岳明确授权）

当前新增 713A 跨题型基线（`evidence/713a_draw/REPORT.md`）、713B 停止交接（`evidence/713b_draw/REPORT.md`）、713D 有效对照（`evidence/713d_draw/REPORT.md`）、713E 旗墙归属（`evidence/713e_draw/REPORT.md`）、713F 候选停止（`evidence/713f_draw/CANDIDATE-REPORT.md`） 与 [713G 联合座位](../../tasks/713g_parallel_joint_seat.md)。以 LDO、MCU、共地/隔离光耦和反激的匿名化、并联扰动及后续留出拓扑验证通用性。MCU 当前四组合候选族已停止。714A/B 已完成隔离光耦离线分组、独立地旗和 37 项回归，两项地网变异均先红后恢复绿；下一步转 LDO 新型号或反激分区，不继续扩大 MCU 距离扫描。竞品行为逆向只提供可证伪关系，不复制第二套引擎，不把固定 pin1、车道数或页面容量当质量结论。每批仍只含一个缺口，机器、逐脚和视觉分别验收。此前的自动整页反证继续有效，禁止换名复活；本序列不构成任意电路一键成图承诺。

**715A 已补充 LDO 的 IN/OUT 电源脚角色归一化**：只改 `grammar/ldo.py` 的局部 profile，公共 IN/OUT 角色与异网冲突拒绝不变。真实 LDO3 在 UUID 键修正后旧 0/新 1 候选，9/9 脚、三组导体、hard/grammar 全过；邻域 161 passed / 2 skipped，两项映射移除变异各 3 failed，恢复后 6 passed 且 SHA 一致。证据见 715A 报告（`evidence/715a_draw/REPORT.md`）。后续真实符号扩展仍须逐脚回验，不把这条 LDO 局部能力外推为任意文法、视觉或真机通过。

**715B 已固化同网重复脚边界，生产未改**：IN+既有 VIN 同 SUPPLY、OUT+既有 VOUT 同 REG 各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据含 IN/OUT 别名和 one role, one node。全部 8 条通过，邻域 **163 passed / 2 skipped**；IN、OUT 两项变异各 5 failed / 3 passed，新同网用例均变红，恢复后 8 passed 且 SHA 一致。见 715B 报告（`evidence/715b_draw/REPORT.md`）。

**715C 真实 LDO3 离线视觉 fail，未验收**：匿名裁图经独立盲读，两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，GND/IN 脚号误读。保存的两条 finding 与 checker 空列表已分开，715A 已加勘误。下一批先解决有依据的电源旗 profile 与轨名，再重编盲读；当前不端图、不写真机。见 715C 报告（`evidence/715c_draw/REPORT.md`）。

**715D 补旗后 C 相对最可读但仍 fail**：B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的 VCC_5V/VCC_3V3/GND 各 1 旗。A/B/C 独立视觉仍全部失败，剩余左侧 IN/GND 走线歧义。下一批只诊断左侧回流，不再调旗名；夹具别名不冒充新实测，生产未改、不端图。见 715D 报告（`evidence/715d_draw/REPORT.md`）。

**715E 左侧 4× 视觉 pass，整页未验收**：同一份 C 布局经独立盲读，U1.1 可追到底部 GND，U1.3 与 C1.1、VCC_5V 同网，支旗与 GND 有可见间隔，IN/GND 无短接。此前小图疑点为分辨率误读，生产与布局未改。下一批只复核同布局的高清整页及 R1/出画去向。见 715E 报告（`evidence/715e_draw/REPORT.md`）。

**715F 离线整页三关通过**：同一未改 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪，主审另核 S-22。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，生产与布局未改。后续转向更多真实拓扑与原生回读，不把夹具别名或离线通过写成真机交付。见 715F 报告（`evidence/715f_draw/REPORT.md`）。

**716A 隔离光耦视觉 fail，未验收**：补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持。PC817 方框圆点缺内部图元，AN excess 140。盲读误称 R2.2=AN、副边无正电源，已按网表校正为 R2.2=OPT_OUT、R2.1=VCC_5V，不把误读当拒因。下一批先接有依据的 PC817 原生图元，安规与真机未做。见 716A 报告（`evidence/716a_draw/REPORT.md`）。

**716B PC817 原生图元使 B 离线三关通过**：A 方框 fail，B 的内部 LED、光敏管、光箭头、支路和交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。原生 SHA/primitive/姿态均核验，生产与布局未改，原生历史捕获不冒充当前实测，安规与真机未做。后续转向其它真实拓扑与原生回读。见 716B 报告（`evidence/716b_draw/REPORT.md`）。

**717A MCU 密脚视觉 fail，未验收**：补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉像电源支路，BOOT0_N excess 350，另有 GND excess 310。下一批做 R2/去耦地局部高清和 NC 标记复核，生产未改、真机未做。见 717A 报告（`evidence/717a_draw/REPORT.md`）。

**717B R2/C5 局部 fail，定位为可视贴线**：R2 电气下拉正确，但 C5 VCC 竖线距 R2 本体仅 0.5，R2.2/C5.1 相隔 5；零宽盒无穿越、hard 为空，无电气短接。下一批只修实际线宽下的间隙，长网与 NC 另留。见 717B 报告（`evidence/717b_draw/REPORT.md`）。

**717C R2/C5 可视贴线修复，局部独立视觉 pass**：普通旗标阶梯新增 2 单位外来本体间距偏好与保 S-22 偏置，最小 gap 4.528；生产候选、28 wired、52 未提及脚、saved/hard 保持。关联 focused 90 项通过，两类变异先红恢复。整页 NC、长网和原生未解决。见 717C 报告（`evidence/717c_draw/REPORT.md`）。

**717D NC 合同纠偏**：显式 NC=0，52 是未提及脚，不能打叉冒充设计意图。LayoutPlan/write_preview 无 NC 入口，drawapply 无 NO_CONNECT 写入。717A–C 新增勘误且旧文件不改，当前文档改用 unmentioned。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 717D 报告（`evidence/717d_draw/REPORT.md`）。

**717E BOOT0_N 成对标签声明失败**：default/reserved-auto/reserved-straight 均在 C5.1 VCC 旗处 0 候选，未做视觉。生产未改，非全局无解，自动长网策略未完成。下一批做标签/旗标联合通道选位，不再重试 stub 模式。见 717E 报告（`evidence/717e_draw/REPORT.md`）。

**717F 显式 BOOT0_N 标签路径三项视觉 pass**：联合旗标错位、标签属性框预约和同轴优先得到 1 候选、2 个同轴短标签，旧 U 线消失；C5 gap 4.5，逐脚保持。三类变异先红恢复，focused 21+39 通过。自动长网策略、公共地和原生未做。见 717F 报告（`evidence/717f_draw/REPORT.md`）。

**717G 自动过弯标签停止/未验收**：结构触发与来源记录曾过 191+39 focused；主代理发现 C5 横段穿 R2.2 pin wall。guard 后显式 0 候选、自动回 U 线，当前 2 failed, 6 passed。下一步新增通用合法首段方向/横向行，禁删 guard；717F 通过仅属历史 SHA。见 717G 报告（`evidence/717g_draw/REPORT.md`）。

**717H 拒绝 70 外轴，保持停止/未交付**：生产恢复 `9148DD9B…AC4BFD`，≤60 单行、fits 与五腿搜索均无合法候选。主代理上限/pin-wall 3 passed，合并 2 failed, 23 passed。下一步做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排，不扩大预算。见 717H 报告（`evidence/717h_draw/REPORT.md`）。

**717I 局部座位重排通过，717G/F 红项转绿**：branch 件沿行轴外移，完整 build/gate 与墙钟预算复用。C5 左移 10，自动/显式均 1 候选，旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。下一步转向未见拓扑与声明扰动，不以参考模板冒充泛化。见 717I 报告（`evidence/717i_draw/REPORT.md`）。

**717J 机制对照完成**：学习关系推导、首次适配、成功登记与局部回退，不搬第三方模型；Boardwise 补真实文字包络、独立 readability、逐脚和审计。717K 预注册非 MCU R/C 四输入，验预约因果、真实字形宽度、三成员标签与 P44，拒绝图片相似度指标。见 机制对照（`evidence/717j_draw/MECHANISM-MAP.md`） 与 试验预注册（`evidence/717j_draw/NEXT-EXPERIMENT.md`）。

**717K-K6B HOST_OUT 单项通过，K6C 转 T3 native-off-carrier**：`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**。丢线变异 **6 failed, 120 passed**，忽略 name-row **4 failed, 119 passed, 3 errors**，恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批只处理 T3 在 `module_plan` 中 OUT 名字离载体的拒绝，K5 的 GND、支路、S-22、小蓝标和原生/全量未做。见 K6B 主审（`evidence/717k_draw/K6B-MAIN-REVIEW.md`）。

### Test V4 绘制修复计划（2026-12-05，第一轮进行中）

本轮序列以 Test V4 的实际输入为验收对象。优先让人认出反激，同时让使用 Boardwise 的 Agent 在成功和受阻时都能给出可复核的答案。每轮可拆为多个串行小批，每个小批只改一个缺口。涉及 CLI、bridge、共享合同的工作按[集成锁](../../tasks/shared-platform.md)排。

第一轮已有 19 件五岛候选，离线逐脚 44/44。原边开关、次级整流与输出电容有连续实线，输出到分压仍靠旗标跳读。该候选 14/19 件已能叠加有依据的宿主图形，独立读图者能追主开关和光耦反馈，T1 的绕组与 D3 的极性仍看不到。原候选及实线（`evidence/draw-stage1-review/REPORT.md`） · 逐件符号证据（`evidence/draw-sample-symbols/REPORT.md`）

同一原框内，四岛合并试验已让 U4 让开 D3.2 和 C13.2，九组旧实线及 C11.1→R7.1 新实线均在。功率岛仍有两处穿体和两处压字，电流取样与补偿两岛均超上沿 24.5，编译拒绝。下一小批保留这十组实线，给 T1.4→D3.2 的 SEC_SW 和 U4.2→U5.2 的 LED_K 留出线通道，复核 C11、R7 的本体以及 C11、R8 的文字。逐岛通过后再核原框内的整页摆放与盲读。复核与盲读记录（`evidence/draw-sample-review/REPORT.md`） · 占脚修复（`evidence/draw-tap-occupancy/REPORT.md`）

| 轮次 | 具体工作 | 本轮验收 |
|---|---|---|
| 1 · 先画出能认的反激功率级 | 对照岳已认可的 [542 样例记录](../../tasks/542_schematic_3_0_nov01.md) 和 Test V4 的原生图。用原器件与网表重写阅读关系。Q1 与 T1 原边的开关节点、T1 副边与 D3 的连接、D3 到输出电容的连接都要在同一视野沿实线读通。原副边分居隔离带两侧，反馈取样、TL431 与光耦的方向能从输出追到原边已有端点。需要铜线连续的件归入同一功能岛。先用现有 PresentationSpec 与受守卫调整路径复现，表达受阻时针对该关系派单。 | 对诊断图及新候选分别做盲读。遮住页名、岛名和说明，保留器件符号、位号、网名；独立审图者先说拓扑，再指认原边储能和副边释能各自所走的段、隔离带和反馈方向。记录第一答案及找不到的连接。机检、逐脚和原生视觉均留证后再交岳确认。仅有方框预览时记录待原生视觉。 |
| 2 · 把市电入口与反激放回可读的一页 | 原框 1170 × 825。给 AC_L 与 AC_N 分别留出实线通道，保险丝串在输入上，压敏和 X2 的并联关系可直接看出，两路各到对应的整流桥引脚。按用户参考板的同类支路记录长距离并排、绕行、文字间隙及岛间净距。每一次拆页写出功能边界或具体放置冲突。 | 原 25 件、19 网同页，58 个已声明引脚分区与源网表一致，原副边地分开；入口无导线穿 F1、压 DB1.1 或共线回叠，逐岛与整页检查同时通过。按相同缩放看参考图和新图，重做第一轮盲读。把 700AO 的 RC 反例、电机及蜂鸣器当相邻回归。 |
| 3 · 把 Agent 最常卡住的步骤工具化 | 已有绘制速查和两种整页拒绝示例。后续用本次测过的器件验证批量生成符号书，复用放件、读脚、读几何、清理本次临时件的链；补齐其余阶段的结构化拒因。单独复现 G431 的 64 脚旗位问题，保留真实脚距、电源旗与逐脚回验。 | 用这次反馈的 15 颗器件测试一次批量发起，记录耗时、Agent 调用数、已有 profile 的复用、缺失资料和中断重试后的临时页状态。64 脚独立出结果，成功时核对全部网络与 NC，受阻时精确到哪只脚、哪块空间和已经尝试的受支持操作。让新会话只靠快速入口重做两例。 |
| 4 · 让插件核对 Agent 的交付 | 在 DSH 的 Boardwise 绘制任务里复用已有工具调用记录、页身份、输入及候选摘要、回读与渲染证据。先约定成功、受阻、待验证三种回执，再把证据核对接到绘制交付入口。借用审查线的同会话证据模式，绘制判定留在绘制线。 | 新开 DeepSeek 会话盲跑可成图和故意失败两类输入。已验收图可完成交付，绕过插件手摆、口头声称已调用、换页或拿旧图回执均不能获得“已完成”。宿主不可用、符号缺测或算法拒绝仍能拿到有依据的回执；记录是否发生绕行及卡在哪步。 |

#### 从第一轮起使用的标准回复

P11 五岛候选的「待验证」与四岛合并试验的「受阻」各有一份按实测填写的回执；两者分别列出编译、逐脚、实线与盲读结果。[Agent 绘制速查](../../docs/draw-agent-quickstart.md)

每次列出任务与目标页、实际工具调用及其结果、受阻对象或产物、逐脚和视觉分别验到哪一步、下一步操作。正常用插件的默认链见 [boardwise-draw §8](../../.agents/skills/boardwise-draw/SKILL.md)。自动编译遇阻时，先按拒因修规格，或使用已支持的 `agent-adjusted` 路径重验；复用既有图块记 `reference-replay`。无法继续时交“受阻”，得到候选但尚缺回验或视觉时交“待验证”。DSH 能管住 Boardwise 的完成记录；外部 Agent 绕过插件在其他入口作画，不会得到这份完成记录。

用已有证据填写的一例：“Test V4 市电与反激，离线受阻。整页 `draw compile` 退出 5，AC_N 穿 F1 0.5 单位，AC_L 沿 DB1.1 引脚折返 4.5 单位。诊断布局 58/58；实线仍追不到完整功率路径。下一步调入口并联支路与干线摆位，并重画 Q1、T1、D3 的关系。” 合页复核（`evidence/draw-mains-flyback/REPORT.md`） · 入口实验（`evidence/draw-entry-clearance/REPORT.md`）

#### 验收范围

Test V4 源网中 GATE 只有 Q1.1，VFB_NF 只有 R10.1，未提供 PWM 控制器。此次验收覆盖已有功率级与反馈元件的可读性。完整控制回路用带控制器的独立参考电路验证。542 的人工认可属于那张历史样例，Test V4 每张新候选均需取得自己的验收结果。

#### 2. 0.6.8 候选及 11-30 落点（原第 106–203 行）

### 当前落点（2026-12-08，0.6.6 候选）

- **代码基线**：主仓 `HEAD` 仍是 `0364dbe`（v0.6.5 提交树）；0.6.6 的功能与版本改动在
  工作树/独立候选树，未提交。`pyproject`、dsh、Rust 与 `--version` 已到 0.6.6，
  connector 仍 0.6.4（设计如此）。本批只动绘制功能与必要支撑：审查报告消费、公开
  netlist/render 命令和 701 的 DSH 改动不在 0.6.6。
- **本批落点**：多 group 整页装配（701A）、part-first `mainPaths`、官方 CLI 内部
  `lcedaapply`、六缝可复现项修复。行为与边界见 [`docs/draw.md`](../../docs/draw.md) 的
  0.6.6 小节；本文件只记交接读数。

#### 六缝审计（输出在 `outputs/hole066/s1…s6`）

| 缝 | 只读范围 | 报告 |
|---|---|---|
| S1 | 网表 / 组 / 电气语义 | `outputs/hole066/s1/REPRO.md` |
| S2 | 原生证据 / 逐脚 / 闸门 | `outputs/hole066/s2/REPRO.md` |
| S3 | plan / apply / 写与持久化 | `outputs/hole066/s3/REPRO.md` |
| S4 | 编译 / 布局 / 文法 | `outputs/hole066/s4/REPRO.md` |
| S5 | CLI / DSH / 合同 / 发布集成 | `outputs/hole066/s5/REPRO.md` |
| S6 | 预览 / 原生渲染 / 文字 / 公开文档 | `outputs/hole066/s6/REPRO.md` |

#### 修复后的真实读数

| 批 | 聚焦读数 |
|---|---|
| S1 | 290 passed（part-first / 536 / 700f / 548b / 700q / 700h / 548j 等集合，`-n 0`） |
| S2 | 204 passed（基线 176，新增 28；lceda apply / adapter / transport） |
| S3 | 302 passed, 1 skipped |
| S4 | 148 passed；独立复验 133 |
| S6 | 170 passed（adapter / doc_claims / group assembler） |

发布面读数：Python 全量 **15979 passed / 113 skipped / 1 xfailed**；候选聚焦
**897 passed / 6 skipped**；Connector **983**；DSH **279 passed / 1 skipped**；Rust 全绿。
S5 未单列修复批，其 help/合同漂移与根 shim 版本按 S5 报告交发布面处置。

- **仍未承诺**：任意组数/拓扑、CBB 边界、真机视觉；`lcedaapply` 的公开入口另批决定。
  下一步是把官方 geometry 与 bridge census 统一，之后才谈声明 baseline 的继续写。
- 旧读数（2026-11-30 及更早）保留在下面各节，按时间读，不要当当前状态。

### 当前落点（2026-11-30，代码基线 `b7162d8`，已推送）

- **`origin/main` = `68cb477`**（审查线的 4 笔已由他们推送）；本线今天 11 笔推到了 `b7162d8`。
  本地 HEAD 比远端多 1 笔，就是这份文档更新本身，**未推**。2026-11-30 共八批入库，验收账在
  `evidence/FIXLINE/WAVE-639.md`（`evidence/FIXLINE/WAVE-639.md`）（本地 gitignored）。
- **本线域已收口**：洞只剩三条，且都要先扩模型（见「待派」第 5 条），不是再派一批能解决的。
- **洞的全账不在本文件**：逐条状态看 `outputs/hole6xx/TRIAGE.md`（636–643 各一份），
  对账口径 `outputs/hole646/INVENTORY.md`（截至 `5e381f6`，**数字已过期**）；
  修复账、本线裁决与整合闸见 `evidence/FIXLINE/README.md`（`evidence/FIXLINE/README.md`） §1/§3/§6。
- **别再照旧清单开工**：639/640/643 的共享 18 条、636B-02、691b 已在 2026-11-30 修完；
  下面「待派」第 5 条只列**还没修的**。

### 待派 / 待做（按优先级）

1. **U-05（要输入才能动）**：`grid=2.5` 归因。八场景 × grid 5.0/2.5 逐行相同，仓库内复现不出；
   需要触发时的 **circuit/presentation（或 `--spec` 路径）、页框、确切命令**。拿到后按
   `evidence/u05/REPORT.md` §三 读每个 module 的 `_lattice_residue`（`drawcompiler:4678` /
   `pagecompiler:5575`）与它自己的 refusal，再决定是否改归因。
2. **U-14 ①（受控写）**：572B 写路径——`place_wire/text/power/netlabel` 各一次 + `doc.save`，
   事后 `delete_primitives` 回收；需单独授权，只碰 `test V4`。
3. **U-14 ②（新缺口）**：4.1.100 没有 `sch_PrimitiveNetLabel` 命名空间（网络标签是
   `sch_PrimitiveAttribute` 的 `Key=='NET'`），`sch.geometry` 的 `netlabels` 段永久 `available:false`
   → `_draw_geometry_readable`（`cli.py:12179`）要求十段全可用，真机上**空页复用闸永远 False**。
   两条出路（connector 派生该段 / Python 受控例外）各需单独一批。
4. **U-14 ③（缺环境）**：566-D-1 同窗口切工程，缺第二个被点名的可动工程（现只有 `test V4` 与一个
   禁地窗口）。
5. **本线域的洞已经收口（2026-11-30 核实）**。此前那张「还开着」的表已作废：`636A-03`
   （`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、`633A-06`（`882e893`）、`632A-05`（`761aaa0`）、
   `634A-01/02/05/07`、`635A-01`、`633A-04`、`642A-02`、`632A-02`、`645-B-04` 逐条验过，**全部已修**。

   **只剩三条，都要先扩模型，不是一批能扫掉的**：

   | 洞 | 要什么 |
   |---|---|
   | `628A-02` | 母线被辅助绕组按 net-id 序抢走；真判要「同绕组配对」，而 `CircuitSpec` 不记绕组分界 ⇒ 扩 shared 合同（集成锁），需岳点头 |
   | `626A-03` | `ROLES` 词表未扩（披露已加）；真修会改图 |
   | `H639B-2` 的 `straight` 半条 | `TrackSegment` 没有这个字段（ARC 不进图），先扩 parser/geometry |

   **归别线**：`643A-1…9`（`engines/harvest.py`）与 `640A-N2`（`engines/checkup.py`）属 review 域，
   岳 2026-11-30 明示「审查线有人做」。文法值语义的其余项（`630A`/`631A` 家族）与标题栏接线见
   [`tasks/644_title_block_wiring.md`](../../tasks/644_title_block_wiring.md)。

### 近期完成（2026-11-30）

- **收尾三笔**（本线域最后三处）：`633A-06` 禁地判据下沉到**物件级**（本体/脚尖/文字全集/导线段
  逐子段裁剪，帧级判据原样保留，一禁地一模块一条不重复）；`636A-03` 的残留半条——把
  `packing-unsat/truncated/rejected` 三个 kind 接进具名优先表（裁决未动，只让它们可见）；
  `632A-05` 在 `docs/schematic-style-spec.md` 补「S-01 的四种写法」对照表。
- **共享半段 18 条**（639/640/643 里 owner=shared 的全部）：`core/{connection,netpath,measure,
  livepath,interconnect,model}.py`。病根一句话——**把「读不出」折成「0 / 没有」，于是
  `INDETERMINATE` 被洗成干净的 `NOT_PROVEN`**；或把「声明自相矛盾」当「声明说了算」（静默删铜）。
- **636B-02**：删掉零生产读者的 `derive_archipelago_ports`，测试改钉 `islandlayout.island_subgraphs`
  的投影，并加了「表 ≡ `__all__` − 错误类」自检。
- **691b**：全目录闸抓到 `test_145d` 14 红（691 的回归），只改夹具修掉，`drawapply.py` 未动。
- **全目录闸**：`23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`；27 红逐条回勾与本轮无关
  （14 条已由 691b 修，其余归别条线的未提交改动或环境）。**教训**：闸的范围按调用图算，
  不按「本批改了哪些文件」算——固定 149 文件子集漏掉了 145d。
- **更早**（U 系列结单、572B 真机回读、623–626 挖洞、565/570/571/572 修复）：读数在 `PROGRESS.md`
  与 `evidence/*/`，本文件不再展开。

#### 3. 旧 worktree 档案（原第 290–292 行）

**当前 worktree 状态**：542 经岳批准使用 `E:\boardwise-wt-draw` / `drawing-line`；
`E:\boardwise` 主工作区及其未提交 201H 文件保留，`E:\boardwise-wt520` 仍是只读证据档案。
542 P0 已冻结；后续隔离仍须先写清路径、分支、owner、集成锁和证据保留并逐次申请。

### 五、`tasks/TASKMAP.md` 移出的原文

#### 1. §0 的逐批状态与历史背景长段（原第 23–184 行）

> **0.6.8 审查线开发重点（2026-12-14 在途）**　[068Q 审查质量与可复现性](../../tasks/review_quality_068.md) 按[滚动排期](../../tasks/SCHEDULE.md)推进。已补齐[晶振负载逐对象证据](../../tasks/review_quality_068q1b.md)，并为[主控供电与必接脚](../../tasks/review_quality_068q1c.md)、[大电流路径与铜颈](../../tasks/review_quality_068q1d.md)、[跨网最近铜边](../../tasks/review_quality_068q1e.md)、[保护与单点开路](../../tasks/review_quality_068q1f.md)建立独立合成对照。[068Q1g](../../tasks/review_quality_068q1g.md)汇总五批逐对象证据与缺口。[068Q1i](../../tasks/review_quality_068q1i.md)恢复受阻的联合回归。[068Q2a](../../tasks/review_quality_068q2a.md)用八组合成板核对目标焊盘与实际铺铜的关系。[068Q3](../../tasks/review_quality_068q3.md)已生成五批开发集基线与逐项对比，留出集封存。[068Q2b](../../tasks/review_quality_068q2b.md)已在 `pcb net-path` 接入可选过孔与实际填充证据。[068Q2c](../../tasks/review_quality_068q2c.md)可按声明工况定位主回路铜颈并估算线段铜损。[068Q2d](../../tasks/review_quality_068q2d.md)分别报告同层最近点、跨层投影及绝缘条件缺口。[068Q2e](../../tasks/review_quality_068q2e.md)按负载追踪保护路径、旁路、反向回供与单点开路影响。

> **2026-12-05 增量**：700AN/700AO/700AP 与 LCEDA-CLI 见本文件末行；下方早期资产整理与
> 发布流水保留为历史，不用旧「当前工作集」覆盖这些新状态。

- **提交状态（0.6.3 发布基线）**：550B=`9f73ede`、552–555=`14e8f39`、556–560=`0ac8973`、561=`0b21342`、562=`bd5e8a7`，以及绘制线 `1344464`、`c6d7b25`、`0d989da`、`0364fbc`、`d665034`、`319a76e`、`28b9345` 均已推送；087E/F=`3d4a0d5`。本版另修 page lock 坐标二次偏移与 `pcb.path_probe` daemon 提前超时，三件套统一 0.6.3。
- **562A–D 已随 `bd5e8a7` 推送**：Connector `pcb.path_probe` 仅图证据；Python `core/livepath.py` 双向邻接+BFS；`pcb path`、`--json` 原子写入与真机对拍已完成。发布集成将 daemon path 预算改为 150 s，使 Connector 的 120 s 走查能交回自身证据；Arc、Pad↔Via、V3 与多跳 DSH 仍不开放。
  人工签核、V3/生产非空板与真实设计写边界不变；部署与发布以 GitHub Release 为准。
- **559/560 收尾口径（2026-11-19，560；2026-11-20 原生激活成立后更订）**：`pcb.connection_probe` 的原生 action **已激活**——
  daemon 重启 + connector 写入 + 用户完整重启 EDA 后，新实例 `inst-015644463-2wuenu0j`（`bootstrapAt`/`activateAt`
  =2026-11-20T01:56:44.463/465Z）返回 `boardwise.pcbConnection/1`；正例 `LED1.2→U10.2` exit0 `CONNECTED`、唯一
  `direct-shared-track` `2988899bbc9547de`，反例 `C22.1→C23.2` exit2 `NOT_PROVEN`、`proof=[]`，unknown/errors 均 0，
  与离线 550 一致，`designWrites=0`（权威证据 `evidence/559/native-activation-success.json`）。
  **历史保留**：激活前旧 daemon exit 3、stdout 空、`unknown action`，旧 connector `no handler`；菜单点击只增
  `evaluations` 不改 `bootstrapAt`，必须完整重启。`host-prevalidation.json` 的两条真实对拍仍是**预验**（走已激活 550B
  + 同会话归档身份），与正式激活分开记；范围仍 **direct-only**，多跳铜需另立 `getAdjacentPrimitives` 合同，
  `NOT_PROVEN` 不是开路。558 的三份机器档已由岳签核为 verified；U8 的行内身份与
  EST026 的原始判类没有被伪造（U8 只体现 `pinoutSource: "none"`，EST026 由 558B 精确族词而非补货架转类）；
  机械件退出 hunt 工作清单**不等于**审查通过，它仍留在闸内按 `no-ic-facts` 待人工结案。
- **绘制线资产路由**：先读 `docs/draw-assets.md` 与 `evidence/draw-assets/manifest.json`。
  当前工作集为P125 G3C电路 + P126服务规格与生产 + P118 WiFi锚；548P126**机制通过/页面未通过**；548P127三种分组均证伪；548P128联合座存在但完整未闭环；548P129捕获built=False；548P130捕获path-first首拒；548P131信号有效/标签载体未过；548P132证实预留不一致；548P133重选未过且已回退；548P134定位跨网row-gap误伤；548P135同网过滤**机制通过/页面未通过**；548P136证实BUZZ冲突但offset未解决；548P137**C2最终首拒修复/整图未通过**，真实 `_place` 已5/5；548P138**3V3联合反馈修复/整图未通过**，真实首次plans第二次joint为chain5、expansions6，聚焦77 passed，完整候选首拒前移为C3.2/BUZZ；548P139**规划未实施**。
  P124 GND分组与网格实验是拒绝证据，不是续作基线；仅经明确批准回收12个可再生目录，其他资产未移动或删除。
- **绘制线历史索引 P2–P124（2026-11-14 至 2026-11-16）**：这一段是同一轮绘制线实验/迭代弧，逐批证据在
  `evidence/548P2` … `evidence/548P124`（`-independent` 为独立复验副本），恢复点链与文件清单见
  `tasks/548p140_draw_history_commits.md` §1–§2。除 P2/P6/P14 等少数任务书外，其余批次**没有任务书，
  不伪造 26 份**；查历史按 `evidence/548P*` 与 `PROGRESS.md` 的 2026-11-14/15/16 段。
- **548P140 已由用户落地（2026-11-17）**：历史绘制批次由 `cb44c2e` 一次性提交，`4271fea` 随后做0.6.2发布准备；
  原六批计划不再重复执行。任务书 `tasks/548p140_draw_history_commits.md`。
- **548P141 DSR修复已落地（2026-11-17，`c80eb2c`）**：placement网端点不可平移守卫，基线3红/修复3过、两项变异、聚焦69 passed；
  SHA `752ef006…3f11`。543i后续为CTS脚侧拒绝，J/O/K/L/cross-side/forced/P16等独立处理。任务书 `tasks/548p141_net_endpoint_repair.md`。
- **548P142/P143 机制通过、未提交（2026-11-17）**：detour+foreign联合首拒前移为C1.2；多成员网端点不可裁决使完整543i恢复9 passed。
  P142回归3 passed，P143/P141合计18 passed；drawcompiler `87f82009…cd5473`，placement `0674eb38…96bb82`。
- **548P144 固定glyph场景通过、未提交（2026-11-17）**：固定terminal glyph纳入port-columns的scene，C1.2消失；
  新测试3 passed、两项变异、P43/WiFi geometry不变。drawcompiler `976a4c2c…b2ea`。
- **548P145 规划（2026-11-17）**：U1.18 local-label exception与LED2_K/LCD_SCK回放冲突，见 `tasks/548p145_u18_label_replay.md`。
- **绘制线 2026-11-14 四批（工作树未提交；全量 2 红均既有）**：
  - **548K / 548K-R**：名字桩带先于旗位预留，显式开关 `labelPolicy.stubLaneReserve`（默认关闭、`false` 等价不写、
    只在 true 时序列化、非布尔具名拒绝）。不开开关的校准件几何 `f4f1c58c…` 与 548J 记录逐字相同且 `plan` 拒绝；
    开开关后 `plan ok=True`（6 件/17 线/7 旗）。
  - **548L**：两脚 `style=wire` 网的直线走廊也在旗位之前预留（同一开关门控），`ESP_EN`/`ESP_RST` 变回导线、
    `wired route not found` 三处归零。
  - **548M / 548M2**：新增 `railClustering: {"radius": N}`，把 053E 的 GND 聚簇能力开到 power（声明时该网取
    `wire` 样式；053 sec.7 默认裁决未动；`gndClustering` 语义未动）。`3V3` 旗 6→3、GND 旗 1→2、
    y=795 底边 rail 消失、`crossings=0`、默认页 `8802d317cfae…` 仅指纹（不作验收；见 `docs/draw.md` §Baseline）。
  - **548N / 548N2**：548N 在独立 worktree `E:\boardwise-wt-548n`（分支 `drawing-548n`）试组级座位**未达成、
    净改动为零**（前提被证伪：`IO0` 在左侧 → 应为两组；且与 `test_548j_joint_seats.py:692` 跨侧负例互斥）；
    548N2 修好"组座位不避让已预留开放端口房间"这一真缺陷并**已并入主仓**，只对声明 `serviceGroups` 的页生效。
    **三组真实页仍 `ok=False`**（新一层：宿主 GND 挂旗带与 PWR rail 争地），按停止线停手。
  - 最终生产：`drawcompiler=05139E85…5EA3E`、`presentationspec=F63B89AC…0BA60`；完整 pytest
    **2 failed / 11070 passed / 22 skipped / 1 xfailed**（两条红既有：panel 路由次数、193 Windows 环境）；
    connector 740、dsh-plugin 137/1、Rust 全过。**不称全绿。**
  - 视觉：旗域已按岳 P44 判据同形，**仍未过视觉闸**（`ESP_RST` 绕行）；逐项差距
    `evidence/548M/p44-comparison.md`。派单账 `tasks/draw-line.md`。
- **0.6.1 已正式发布（2026-11-10）**：main `47713c2`、`8ad625e`、`9ffeb3b`；tag 与 Release
  `targetCommitish` 均为 `9ffeb3b`（`prerelease=false`、latest）。0.6.1 含审查线 038W/X、527C2、
  529、541 R1/R2/R4 与**首次配对显式授权（549）**，绘制线 CH340 第二拓扑、CH343 持久化与旧任务核销；
  发布快照以本版 Release 为准，候选货架、临时测试计划与探针产物**未入库**。
- **0.6.0 后的审查落地**：`a4fc387`（V4 多 PCB/Rust 库切片）、`d0275ae`（EPRU 一致性）、
  `683a526`（非矩形焊盘间距）、`6253a0b`（041 S1/S2）与上述 `cdff88b` 已形成本版审查内容。
  真实多板＋库、原始 PCB-A、4.1.94+ 宿主探针与 541 R3 不因此关闭。
- **0.6.0 后的绘制落地**：`336cd59`（原生文字与服务布局）、`924a180`（成对姿态）、
  `44901da`（第二拓扑与持久化）已形成本版绘制内容。只承诺两个已验收拓扑，不承诺任意电路；
  CH340 页持久化仍待关闭重开验证。
- **540 平台与 Rust**：`evidence/540/candidate-regression.md` 是历史候选读数，不替代本版验收；
  Rust 的 DEVICE/FOOTPRINT/SYMBOL 等垂直切片不代表 Python 主流程已迁移完成。
- **547G 辅助整页 G1–G3 完成、G4 部分完成，当前暂停（2026-11-07）**：30件/31网/5NC/8岛
  辅助页已过离线双层页面闸、独立逐脚/NC 与逐岛视觉；真实 profiles 18 份/122 条记录。剩余为
  岳手动关闭重开 test V4 后的只读比对、完整四线与最终复验；本批未跑四线，DRC 非通过
  （0 error/200 warn `passed=false`），持久化仅 `saved_unverified`。自动线 547D 暂停待续，
  辅助成果不关闭 547D/E。任务书 `tasks/547_smart_medicine_box.md` §547G。
- **548 自动绘制能力阶梯（2026-11-08；`tasks/548_drawing_capability_ladder.md`）**：从 547S 已完成的合同之后，逐批补 547D 支路/标签联合几何、547E 串联语义、扰动与组合、自动整页与真机闭环。**当前阶段：A 完整 N≥3 面板支路出口通过（限已测电路族，A-R 补齐灯/蜂鸣器）、B1/B2 完成各自离线范围、B3 正例与不可落座负例通过且禁止静默回退已落地（checker 六点未做）、C 部分通过、C2 批次前提被证伪、C3 的 ②③④ 已落、C4 的 B1 落、B2 已由 C6 关闭而 B3 未落、R 只补测试与文档、C7三次未通过（缺口另批）**；各批细节、证据与失败边界见下列各条与 `tasks/548_drawing_capability_ladder.md` §5–§29（§17 为 548A-R/548B3-R 验收缺口复审，两项已关闭、第二轮全量 16 failed / 10130 passed、0 errors、added=[]、removed=[]；§18 为 548D1/D2/D2R——D2 两版均未通过、生产净零改动、暂停于跨轮串联预留）。
  **548D3 当前状态（2026-11-09，局部推进、未闭环）**：base MCU 的原 7 条 xfail 已真实通过后摘除；
  WiFi 单岛通过机器、逐脚与主代理放大目检；连续旗引线、页/岛 `PWR-+3V3` 回退和局部文字修复保留，
  CH34 `allMatch=true`。强制 topology 仍 0 候选；整页需 **1694.75×1009**，放不进 1170×825，
  MCU/整页视觉未签。未接生产消费者的 corridor binder 不算能力交付。未调预算/排名或放大图幅，
  548E/547G 继续暂停，未做 git 写。权威交接与复验状态 `evidence/548D/HANDOFF.md`，任务书 §19–§29。
  第二轮全量 **10261 passed / 25 skipped / 1 xfailed / 16 failed**，新增7条兼容回归已消除，
  余16条与既有名单一致，不称全绿；connector/DSH/Rust通过，三项独立变异均先红并cp/hash恢复。
  **548D3X（2026-11-10，通用页级 compact 小批通过，548D 未闭环）**：参考普通岛框最小净距 40；
  当前 MCU/WiFi 真实框仅靠 packing 仍放不进固定页。新增默认关闭的 compact 声明、有限二维
  packer、端口定点回放、attach/mainPath 与旧网格回退；主代理聚焦 **215 passed / 1 skipped**，
  变异与恢复证据齐全。固定页compact与attach-bottom各6变体、0候选。panelGroups的数据、电气/切片
  与placement已推进：base/topology均真实2×2，默认near=300，host逃逸/spread预留/重绑与hard面积
  梯度均落地；主代理两项有效变异恢复，最终组合 **224 passed**。最小fixture随后 `dc.compile`
  **ok=True / hard=0**，但主代理亲看最新渲染：2×2成立、GND外框仍在，**9交叉31弯，视觉拒收**。
  per-pin无座、聚簇与seat回放不一致、簇内短接出现5簇3座，seat-first需要新合同，目标在本轮
  **blocked**。后续A新建seat-first合同，B接受 `agent-adjusted`，不得冒称automatic。
  真实整页与本轮全量四线未做，548E/547G继续暂停，未做git写。
  **548D3S7/B3（2026-11-10，生产候选已出、视觉未过）**：ServiceSeat与path-first生产已接，
  `dc.compile` ok=True / hard0，3V3六枚、GND五枚，LED2真实fallback；缺seat/跨seat变异先红恢复，
  CH34 MATCH。主代理亲看 `service-seat/path-first-final.svg`：LED1长1220、全页4交叉，仍拒收。
  下一步只处理LED信号走廊与标签/布局共同约束；真实MCU/整页未验收。提交前全量pytest
  **10628 passed / 25 skipped / 1 xfailed / 16 failed**（均既有），connector 608、DSH 137/1、
  Rust 111/4通过，不称全绿；548E/547G继续暂停，提交前未做git写。
  权威交接 `evidence/548D/HANDOFF.md`，任务书§35–§36。
  **548D3B7（2026-11-11，KEY/LED独立岛离线三关通过）**：共同power coreless bank、return显式left/right
  时纵向等节距及全组旗桩联合选档已接生产，缺省GND/横排与CH34 pinned不变。三岛automatic compile、页闸、
  逐脚通过，主代理亲看LED/KEY独立岛PNG通过；生产 `drawcompiler=95b52424…`、`ic_periphery=7346edba…`，
  两项主代理变异先红恢复。旧同岛与13交叉局部多腿方案不采用。真实MCU整页/强制topology/548E未关闭，
  下一步与岳共同规划整页。证据 `evidence/548D/service-seat/semantic-islands-final.md`，任务书§38。
  **548D3C1（2026-11-11，MCU本地供电/BOOT0/GND离线三关通过）**：serviceLayout.localSeats=true显式启用本地服务支路，
  C1/R1联合落座，固定host通道、本地旗与冲突文字重排同一几何；BOOT0直连，3V3两枚、GND三枚本地旗，
  原外框消失。主代理亲看最终MCU/三岛SVG通过本地结构，C1六文件 **126 passed**，两项变异先红恢复。
  第一轮全量158 failed/22 errors暴露误用旧serviceLayout，C2以默认False的localSeats子键恢复旧文档；
  旧失败族 **81 passed**、本批六文件 **129 passed**。新能力仅在localSeats=true且无panelGroups时开启，
  base/topology同源设置内部联合开关；旧panelGroups逐候选恢复，CH34 pinned不变。右侧标签、真实整页、
  强制topology与548E未关闭，未做git写。**岳复验绘制线全量2 failed**；本 agent混合工作区全量
  **10702 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning**，含其他线未提交改动与既有环境项，
  不能全归绘制线，不称全绿。证据
  `evidence/548D/service-seat/mcu-local/final-c1.md`、`compat-local-seats.md`，任务书§39。
  **547S 098 scene08基线修复（2026-11-11）**：岳指出绘制线全量仅115/116两条failed；逐commit证明
  547S统一支路网尺的合法拒因变化，场景不产图、localSeats无影响。保留pre_547s旧版后依法重钉114基线
  与116 hash，生产未改。主代理相关四文件 **93 passed**，变异先红并cp/hash恢复。证据
  `evidence/548D/scene08-baseline-repair.md`，任务书§40。最终全量 **10775 passed / 26 skipped /
  1 xfailed / 0 failed / 0 errors**，两条目标测试均消失，绘制线全绿（另有1条既有编码警告）。
  **548J（2026-11-13，A合同通过；B1停止、视觉未过）**：`serviceGroups`公开合同/负例/页面切片与两项
  独立变异完成；岳人工P44及ESP-01S双列校准证据可复用。B1目标测试22 passed、交接组合233 passed/1 skipped，
  但当前合成图仍有CFG_A/PWR大回环，主代理视觉拒收；直接令row_y=min(feet)（不扣body/GAP）等实验已回退，真实WiFi未消费，
  B1真机/独立变异/全量四线未做。当前 `drawcompiler=11b2b3b9…`（B1前058a3032…），工作树混合未提交，
  不得git restore或直接续写独立builder。P44人工页/P42/P43/Board2不动，P45空白，daemon已停。
  **权威交接 `evidence/548J/HANDOFF.md`**，任务书 `tasks/548j_pullup_joint_seats.md`；清理或重设计由岳另裁。
  **548D3D-H3–H6/P1 → T1 → F1A → P43（2026-11-13，单岛与三岛闭环，整页仍 BLOCKED）**：
  H3–H6 统一宿主脚绑定、本件文字逃逸、旗位方向与相邻脚独立备选；P1 宿主端口列只在
  `localSeats:true` + `stubMin>0` + 无 `panelGroups` 时启用；T1 强制 topology 三岛 port-native
  （coreless 投影、同网重旗预占）机器与主代理视觉通过，主代理 **79 聚焦全绿**、CH34/seat-first 邻域
  **171 passed**，有效变异 3 failed / 1 failed 先红后 cp+SHA-256 恢复（「删普通信号墙」为**无效变异**，
  不记成功）；F1A 同模块独立分压链族按「信号顶端 + `serviceLayout` + `stubMin>0`」启用（native-attr
  全局门已撤，实测它让 bmp280/wifi 失候选），LED 岛 236×216.5、6/6、**14 测试 + 333/2 邻域**，
  变异 7/7 与 2/12 先红恢复。**P43 automatic 真实 64 脚 MCU 已落 test V4 Board1 `797f20b8a217b331`**：
  三件/19 wire/11 flag、39 写调用、`verify live ok · canvas ok`、独立逐脚 **20/20 + 48/48 NC**、
  `draw lint` **0/0/0**、显式 save 但只记 **`saved_unverified`**；**DRC 开放项照记**（209 WARN/0 ERROR，
  含 6 SHOWDANDLING、3 CHECKFLOATPIN、1 跨页 ATTRMATCHCODE，新增 NRST WARN）；P42 不动。
  B1前历史基线 `drawcompiler=058a3032…`、`drawapply=f713895f…`、`placement=326d96e9…`、
  `voltage_divider=2f67af65…`。**真实整页仍 BLOCKED**：10/10 岛可编译，页级 packer 两次真实调用
  均 unsat，三列差 **41.5**；buzzer 独立岛、`partTexts`、`panelGroups` WiFi 上拉、native-attr 门、
  packer/页框/gap 调参**全部实测排除**；该方向随后进入548J，当前停止状态见上条交接。
  最终全量 **10973 passed / 26 skipped / 1 xfailed / 1 failed /
  1 warning**（唯一红仍为既有 panel 路由次数，无新增失败，不称全绿）；Connector 740、DSH 137/1、Rust 177/4 均通过。
  日志 `evidence/548D/host-binding/full-pytest-final.log`、`connector-final.log`、`dsh-final.log`、`rust-final.log`。
  证据 `evidence/548D/host-binding/p43/ACCEPTANCE.md`、
  `host-binding/three-island/implementation/ACCEPTANCE.md`、`full-page/BLOCKED.md`、
  `full-page/divider-families/README.md`、`full-page/island-packing-review.md`、
  `host-binding/full-pytest-t1.log`，任务书 §44。**不得写成 548D 自动整页或 548E 完成；547G 仍独立暂停。**
  **548B1 数据合同已落（2026-11-08，41 passed；完整四线 10086 passed / 16 failed 均既有）**：`evidence/548B1/`。
  **548C2 多岛共享电源网统一（2026-11-08，未通过，批次前提被证伪）**：E2/E3 的 `layout-unsat/modules[mcu]`
  与「岛数」无关——547A 自己的 mcu 用页面预算（radius 100）编译同样 4 节点；真缺口是三层（模块层拆分地
  零命名陈述 / 页面端口用裸成员名查脚号键 / 页面 label 兜底压文本且竖命名），「不拆」已被反证为跨体母线。
  生产代码零改动，4 负控 74 passed / 2 skipped + 547A 2 passed + CH34 pinned 逐字节不变。**该语义事实
  已裁（2026-11-08）**：禁网络标签、允许库内旗标——拆分地每簇的命名陈述只能走库内旗标，落地由 C7/C7A/C7B（三次未通过）另批。
  证据 `evidence/548C2/`。
  **548C 扰动与组合部分通过（2026-11-08）**：A/C/D 8/11 单岛变体过、B 0/3（长位号/长值行过拟合）、E 0/2（共享 GND 分区未打通）；证据 `evidence/548C/`。
  **548C3 页面端口成员名解析 + 页 label 兜底承载杆（2026-11-08，②③④ 已落）**：只做 548C2 的 ②③④，**①（拆分地每簇命名）一行未碰（岳 2026-11-08 已裁禁网络标签、允许库内旗标；落地由 C7/C7A/C7B 三次未通过、另批）**。② 成员名过 `readability._profile_pin_ruler` 解析成脚号（`J1.VCC→J1.1`），错名点名拒绝；③ 页兜底 label 改画自己的水平承载杆（既有 40…240 梯级、不骑模块导线、竖直杆不做），模拟页 0 hard、GND/3V3 各 1 节点；④ 新增 strict xfail 钉住 547A 在 radius=100 仍失败。新测试 3 passed / 1 xfailed；4 负控 74 passed / 2 skipped、547A 2 passed、CH34 pinned 逐字节不变。生产只改 `pagecompiler.py`。证据 `evidence/548C3/`。
  **548C4 长位号/长值行文字压线（2026-11-08，B1 落、B2/B3 未落）**：判据先写成文（`evidence/548C4/criteria.md` C1–C6 + P1–P7）。实测失败层＝文字栈按「最宽行定宽」落到 above 侧，93 宽位号把 value 行拖进 MCU 的 `LCD_SCK` 行，而 `_part_texts` 的墙集**没有标签走廊**（表达式 11700 才算、标签 12085 才落座），标签自身 4 方向 × 4 梯级已被五条 LCD 标签占满。修法只改 `drawcompiler.py`：闸报 `texts × labels` 时把闸点名的 label 盒补进文字墙集重建 variant（≤4 轮，148 逃生梯同形），**没相撞的页面 0 轮 ⇒ 零移动**。B1 `ok=True`、1 候选 `868cc95b…`、hard 0、26/26 网 sameNode、0 短路、0 未放置、长位号/长值行全部整行印出；基线几何 `b71fcbcf…` 逐字节不变；负控 82 tests/0 failed/3 skipped、CH34 pinned 不变。B2 只剩 159.5 宽值行无自由侧（2.93×–4.79× 节距下同一修复可过）⇒ 缺「节距由文字宽度解出」，布局层未落；B3 仍卡 3V3 无旗符号（548C2 ① 同族；岳已裁禁标签旗入库，C7 三次未通过、另批）。证据 `evidence/548C4/`。
  **548R 审查整改（2026-11-08，只补测试与文档、无生产改动）**：`tests/test_548c3_page_port_members.py` 加经过 `_compile_modules` + `_module_ports` 的正向回归，`tests/test_548c4_text_label_repair.py` 钉 B1 正向与基线零移动；聚焦 **85 passed / 2 skipped / 1 xfailed**。两次独立变异：C3 源码 `preferred` 改错 → **1 failed / 4 passed / 1 xfailed**，恢复后 **5 passed / 1 xfailed**；C4 把 `TEXT_LABEL_REPAIR_ROUNDS` 置 0 → **3 failed / 1 passed**，恢复后 **4 passed**；恢复哈希 `pagecompiler.py` `975e6b1c…`、`drawcompiler.py` `9c4e5264…`。完整四线已执行：pytest **10022 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**，16条均非本批新红（12条既有货架/分类漂移、2条既有115/116、2条Windows环境）；connector/DSH/Rust通过，不称全绿；547G 仍暂停，不借本批关闭 547D/E、自动整页、真机或 547G。 证据 `evidence/548R/`。
  **548C5 B2 文字宽度节距（2026-11-08，未通过，生产已还原）**：实际缺口是 MCU 单列分支座位，统一加距与逐件外推均撞二维 `near_limit=300`，不是所有布局无解。新 `tests/test_548c5_text_pitch.py` 为 **2 passed / 1 strict xfailed**；主代理聚焦 **87 passed / 2 skipped / 2 xfailed**，connector/DSH/Rust 通过；完整 pytest **10024 passed / 25 skipped / 2 xfailed / 16 failed / 1 warning、0 errors**，失败节点与548R相同、无本批新增。注入二维座位的可行性探针经主代理复核为2候选/hard0/26网，非自动生成能力；下一步实现闭式生成规则，不默认折行、拆岛或放宽 near。证据 `evidence/548C5/`。
  **548C6 同岛二维支路座位（2026-11-08，离线三关通过；548C6R已收口）**：单模块救援轮按真实文字/器件/引脚度量生成 line 轴座位，绕针后重核 near/碰撞/文字侧；B2 自动产出1候选 `814ed66f…`、hard0、26网连通、0短路、全文完整。C5摘标3 passed、C6 12 passed；主代理聚焦 **120 passed / 2 skipped / 1 xfailed**（四负控74/2）、CH34 pinned不变，两项变异先红并cp恢复，最终渲染目检通过。B3/548C2①已裁禁标签旗入库，C7三次未通过另批；548B1/B2/B3已完成各自离线范围（见下），多岛/548D/E/547G不因此关闭。证据 `evidence/548C6/`。
  **548C6R 绕针后 leg+tail 最终复核（2026-11-08，已通过）**：tail跨网针重合经主代理复现，现以同一 `_foreign_pins_on_run` 尺在dodge后复核两段，残留整组回退。C6 **13 passed**，主代理聚焦 **121 passed / 2 skipped / 1 xfailed**，B2几何/渲染、leg与CH34 pinned不变，最终复核变异恢复。最终全量 **10038 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**，与548R及第一轮均无新增红；connector/DSH/Rust通过，不称全绿。证据 `evidence/548C6R/`。
  **548C7/C7A/C7B 库内旗标路线（2026-11-08，未通过，生产零改动）**：岳裁定禁网络标签、旗标可入库；三次路径均未出候选，主代理负证据7 passed，聚簇与预留/布线契约另批，C3 xfail未摘。证据 `evidence/548C7/`、`548C7A/`、`548C7B/`。
  **548B1 seriesBranches 数据合同（2026-11-08，通过；完整四线已跑）**：岳全部按推荐；新测试41 passed、主代理聚焦369/2、旧摘要与CH34 pinned不变、两项变异恢复。完整 pytest **10086 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**（16条均既有：12条货架/分类漂移、2条115/116、2条Windows环境）；connector/DSH/Rust通过，不称全绿。证据 `evidence/548B1/`。
  **548B2 跨文档校验与页面切片（2026-11-08，通过；本批不做几何；完整四线已跑）**：V1–V8与两个消费者前红24/2转26 passed，主代理聚焦423/2，V6与切片变异恢复；CH34 pinned不变。完整 pytest **10112 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**（同16条既有）。几何属548B3，不称548B完成。证据 `evidence/548B2/`。
  **548B3 串联几何与独立语法检查（2026-11-08，正例 + 不可落座负例通过，禁止静默回退已落地；完整四线已跑，16 failed 均既有）**：每条声明注入两件 `RelativeConstraint`，`compile` 与 `check_grammar` 共用 `_with_series_arms`；座位按文档既有 axis/progress/真实引脚，几何 宿主→parts[0]→middleNet→parts[1]→终端，pitch 取原布局中心距，非GND终端旗挂臂尾真实脚；未声明/[]不变、不自动识别。生产只改 `drawcompiler.py`（最终 `d9ba64ab…`），前红10/4→14 passed，主代理聚焦232 passed/2 skipped；高边`9917b0b3cda9…`/低边`5eea1a442ce7…`各3候选、六点单调、middle一段10单位，CH34 pinned MATCH；三项变异均完成（第三项先暴露⑤b覆盖洞、测试加强后复红；恢复点`2cc92fc0…`，其后520b2兼容修复得最终hash）；渲染经主代理目检。第一轮全量 **18 failed / 10124 passed**，既有16条外2条新红为520b2（SimpleNamespace 无 `series_branches` → AttributeError），`getattr` 最小兼容修后 520b2+B3 **21 passed**，测试未改。第二轮最终 **16 failed / 10126 passed / 25 skipped / 1 xfailed、0 errors**（`full-pytest-final.log`，added=[]、removed=[]，16条均既有，不称全绿）。证据 `evidence/548B3/`。
- **既有搁置不变**：`201C`、`121b`、`text_overlap` 与 `R4` 阶段二；发布收口不顺手复活。

#### 2. 旧待人工核对注记（原第 734–746 行）

### 待人工核对（不猜测，按原文保守入表）

1. **`052`**：PROGRESS 自述「working tree changes not committed yet」，后续称架构已被 053 采用——表中记「已落（研判）」并注明无独立提交。
2. **有任务书但 PROGRESS 无记录、状态未知**：`002`、`003`、`004b`、`004c`、`004f`、`008`、`008b`、`009c`、`014`、`066`、`067`、`110`、`110a`、`110b`、`110c`、`110d`（多为早期/调查类，未逐条留痕）。其中 `110/110a-d`（反激规划）与「121 反激规划落图暂停」同源，疑为`搁置`，但 PROGRESS 无明文。
3. **`515A`**：任务书存在（10-17），PROGRESS 只有 515B 记录——按 `规划` 记，等 201C/515A 排期明确后升级。
4. **无任务书可引的编号**（「证据」列留空，非歧义）：`132`、`134`–`142`、`123a/b/d`、`124/124b`、`#55`、`E1`–`E4`。
5. **`defect-μ`**：PROGRESS 里唯一无编号的修复条（希腊 μ KeyError），已按原文标题收录。

> **已核（2026-10-17，主代理跑 `git log`）**：草稿中 182–191 长尾、190S、193、193D、201A/201B、R2、R4a 的「工作树」判定**全部升级为 `已落`**，提交号见上表；
> `515B`（`337f742`）与 `516`（`6ef9ded`）已随 v0.5.15 落账。**2026-11-06 新增 `工作树` 行的有
> 038W/038X、189A2d（527C2）、529 与 541 的 R1/R2/R4 strict——均未提交，最终全量在途**；
> 表内其他仍标 `工作树` 的老行按各自证据列自述，未逐条复核提交状态。


#### 3. 700AM–717K 原始状态列（原第 747–807 行）

| 700AM | **多器件旋转及关联导线重建**：多件未镜像普通器件同角旋转 + delta，内部/边界线、附件、共享T与逐脚身份；复用moveblock/ChangePlan/after-proof/edit apply，不另造执行器；先完成当前合格图片交付再开工 | 规划（用户2026-12-04记入待办，未开工） | tasks/700am_multipart_repose.md |
| 700AN | **跨岛零铜**：废止 page-level `flow.mainPath` 整线例外；编译前声明拒 + after-proof 实际导体拒；文档/skill 同步与 RC 单岛重做 | 工作树（规则修复已验；RC 视觉判废转700AO） | tasks/700an_cross_island_wires.md；evidence/700an/REPORT.md |
| 700AO | **单模块内部网误发 port 标签**：RC cand1/cand2 机器绿但独立视觉判废；修 FILT 断头标签与 C1 引脚直出后再谈真机 | 规划（挖洞已登记，未开工） | tasks/700ao_rc_internal_port_labels.md；evidence/700an/VISUAL-REVIEW.md |
| 700AP | **本地 DSH beta（`boardwise-dsh 0.6.5-beta.700an.2`）**：desktop profile 安装并固定独立后端（CLI 0.6.5 + connector 0.6.4，不读 PATH 旧 0.6.3）、工作区临时传输、真 DSH compile/plan 与旧坏 RC 拒因、RC 后端 compile 计时 | **工作树 / 本机安装，未发布**：`application=applied`、bundle `enabled/installed`；typecheck/build 通过、15 files **279 passed / 1 skipped**；真 DSH `draw compile` `ok=true / 2 候选`、`draw plan` `ok=true / outcome=planned`、旧坏 RC `ok=false`；同一 RC 后端 compile 0.418/0.442/0.425 s（均值 0.428 s，几何一致）。**未 apply、未视觉通过、不是可迁移包；性能只限 4 器件单岛 RC 的后端 compile 墙钟** | tasks/700ap_dsh_beta.md；outputs/beta/700an-20261205/INSTALL.md；outputs/beta/700an-20261205/performance.json |
| LCEDA-CLI | **官方 LCEDA CLI 主通道**：`lceda status/preflight/drc/netlist/render` 与六个 DSH 工具。封闭只读、核对 UUID，bridge 兼容回退，不替换离线模型或 verdict。 | **实机已验，发布未通过**：fake runner 42 passed 不是真 session 验收。直接 CLI 原理图 26 warn，真实 DSH 另一页 0 项；PCB `260f9f1388330f3c` cached 1 条、fresh + groups 0 项，分别保留 checkedAt。`boardwise_lceda_netlist` 38,563 B，`boardwise_lceda_render` 单 PNG 281,796 B，`boardwise_review_official_evidence` 合并 DRC 至 `report.officialCli`，`boardwise_review_read` 回读；历史报告仍 `incomplete`/76 ERROR。render P1/P2 完成真实 CLI+DSH，PNG 148,377 B、SHA 前缀 `974bc5fa0c37a840`。P3a 受控 >8 MiB 传输完成、真实宿主未测；P3b 经 initial seq1461 后 bridge 9 页+3 PCB、焦点恢复。P4 四线：Python 211/15986、connector 983、DSH 360/8/1、Rust 392/4，均非本批新红但不全绿。全工具同源 review_read、真实宿主大响应、其他页/布局、多板/CBB/逐脚未覆盖。 | [验收摘要](../../tasks/lceda_cli_acceptance.md)；P3/P4 集成（`evidence/lceda-cli-p3p4/INTEGRATION.md`）；本地 evidence/lceda-cli-large-response/MAIN-ACCEPTANCE.md、evidence/lceda-cli-bridge-fallback/REAL-DSH.md、evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md、evidence/lceda-cli-review-render/P1-OFFLINE.md、P2-CLI.md、P2-DSH.md；evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md、evidence/lceda-cli-render/PCB1-ACCEPTANCE.md、evidence/lceda-cli-review/REAL-DSH.md |
| 066R | **0.6.6 绘制线集成与发布**：多 group assembler、part-first 链、内部 `lcedaapply` 与六缝加固；README 收录 DER-114 A2 原生示范 | **集成验收完成（2026-12-08）**：两组 LDO/四子岛与单组几何锚；六缝可复现问题均修复。Python 全量 **15979 passed / 113 skipped / 1 xfailed**，候选聚焦 **897 passed / 6 skipped**，Connector **983**、DSH **279/1 skipped**、Rust 全绿。声明 baseline 具名拒绝、value 写入未实现，任意多组/CBB/真机视觉与 Adam7 长度不承诺 | docs/draw.md；docs/draw-agent-assets.md；tasks/draw-line.md；outputs/hole066/ |
| LARGE-PROJ | **大工程 checkup 可控性、范围与性能目标（B01–B14）**：board/timings/progress 三视图、resume 断点续跑、review-read 的 run-state 过滤；B12 RC 聚合视图、B13 受限令牌启动、B14 后台断线调查 | **B01–B11 与 DSH 参数透传验收完成；B12 暂缓、B13 未做、B14 只有一次 82.752 s V4 受控重连（重连≠续跑，真实宿主 resume 未验）；decap 9.12→3.75 s 约 59%，80% 门槛未达**。提交前四个挖洞已修（KiCad 组合身份、review-read 覆盖 run-state、superseded 证据、DSH 参数保真）加官方路径 sentinel 17→22；聚焦 341、Rust 636、sentinel 9。终轮 Python 3 failed/16356 passed/21 skipped/1 xfailed（added=0、resolved=208、persistent=3）、connector 983、DSH 372/8/1（8 红归绘制 workflow）、Rust 全过；**集成验收完成，未提交未发布** | tasks/large_project_checkup_plan.md；evidence/review-preflight/main-triage.md；evidence/review-preflight/audit-a.md、audit-b.md；evidence/large-project-b14/REAL-MACHINE.md |
| 708A | **SYMBOL PIN length/rotation 保真**：原始 PIN 字段经 `_PinRun`/`_SymbolDef`/`SymbolDetail` 进入 `SymbolProfile`；raw direction 与 body-box 冲突时文件优先，缺字段回退，重复库按三态比较 | **工作树验收**：主代理聚焦 211 passed，直接消费者 341 passed/4 条非本批红；两项独立变异先红并 cp+SHA 恢复；真实 LDO3 静态探针通过。未提交/未发布；资产文档/doc-claims 待 owner；文字、census、写回、真机姿态与视觉不在本批 | `tasks/708a_pin_fidelity.md`；`evidence/708a/` |
| 708B | **PIN 文字 ATTR 保真与 pinTexts 投影**：保留 Pin Name/Number 的 value/x/y/rotation/fontSize/align/valueVisible；显式可见 kinds 与一致水平 offsets；重复库文字几何三态冲突 | **工作树验收**：主代理聚焦 553 passed；两项独立变异先红并 cp+SHA 恢复；真实 LDO3 得到 name=(13.7,-5.91502)、number=(9.5,-0.91502)。未提交/未发布；资产文档/doc-claims 待 owner；font/align/rotation 仅留 SymbolDetail，真机姿态与视觉不在本批 | `tasks/708b_pin_text_fidelity.md`；`evidence/708b/` |
| 708C | **官方 sections → flat census 严格投影**：十段 deep state、V4 attribute-netlabel 回退；available/reason/items/state/ID/page 全检后复用 guard_problems | **工作树验收**：核心 89 passed，扩展 438 passed/1 skipped；owner 1 红归另一线新增 `reviewsafety.py`。非空官方/flat 指纹与 digest 一致，两项独立零写变异先红并 cp+SHA 恢复。未提交/未发布；JS 未真机执行，资产文档/doc-claims 待 owner | `tasks/708c_official_census.md`；`evidence/708c/` |
| 708D | **官方十段几何与 bridge 同页只读真机验证**：指定 alive session、test v4 P16，比较十段、attribute-netlabel、primitive_fingerprint 与 digest | **真机只读通过**：30 components/25 wires/9 labels，十段 available；两路 fingerprint 无差异，digest 同为 `cf26e65b…2db`。重复 ID 负控拒绝，读后 preflight 身份不变；本批 daemon 已停止，无设计写入、无源码修改、未发布 | `tasks/708d_live_geometry.md`；`evidence/708d/MAIN-ACCEPTANCE.md` |
| 709A | **参考逆向项目能力对账**：Boardwise 与参考独立 extractor 对同一原始 `.esch2` 重算器件、引脚和导线端点，并以 C1 姿态负控证伪 | **工作树验收**：12/12 器件、18/18 引脚坐标一致、18/18 端点命中，C1 180→0 恰好两脚不同；确认公共独立页读取缺口并转 709B。90/270/mirror、全样本矩阵、写回与视觉未覆盖 | `evidence/709a/PARITY.md`；`evidence/709a/demo01-comparison.json` |
| 709B | **独立 `.esch2` 公共只读入口**：复用 `load_epru_text`/记录帧/eprj3 Y 轴变换，严格恰好一个 SCH_PAGE，保留 PIN-id、ZIP 优先和旧拒因 | **工作树验收**：主代理恢复后 127 passed；多页与 format 两项有效变异分别 1 failed/9 passed、3 failed/7 passed 并 cp+SHA 恢复；真实参考页经公共入口仍 18/18。仅 parser/model API，CLI 分派、写回、90/270/mirror、视觉未覆盖；未提交/未发布 | `tasks/709b_standalone_esch2.md`；`evidence/709b/MAIN-ACCEPTANCE.md` |
| 709C | **独立 `.esch2` 接入 CLI 通用输入**：`SUPPORTED_SUFFIXES` 与 `_load_model` 最小分派，schematic 复用 build_project_model，PCB 具名拒绝 | **工作树验收**：主代理恢复后 102 passed；分派/PCB 两项变异分别 4 failed/3 passed、2 failed/5 passed 并 cp+SHA 恢复；真实参考页 review=0、compare=0、pcb=2，报告 0E/0W/1I。多页/多板/CBB、真机、写回、完整姿态与视觉未覆盖；未提交/未发布 | `tasks/709c_esch2_cli.md`；`evidence/709c/MAIN-ACCEPTANCE.md` |
| 709D | **placed component ATTR 文字几何保真**：复用 schematic 记录流和分页，按 `(page, record_id)` 收集直接 parent、带 x 的全 key ATTR，保留源序/重复/异常值 | **工作树验收**：主代理恢复后 145 passed；page/Y 两项变异分别 2 failed/7 passed、3 failed/6 passed 并 cp+SHA 恢复；真实参考 37/37、12 类 key、value/x/Y/rotation 多重集合一致，三类负控均检出。仅只读保真，文字消费者、视觉、全矩阵、写回未覆盖；未提交/未发布 | `tasks/709d_placed_attr_fidelity.md`；`evidence/709d/MAIN-ACCEPTANCE.md` |
| 709E | **SYMBOL RECT/POLY 图元只读保真**：DOCHEAD 全流源序实例、RECT 原角序、POLY 点序/closed、重复与 malformed 保留，不改既有 bbox | **工作树验收**：主代理恢复后 154 passed；document/Y 两项变异分别 2 failed/7 passed、3 failed/6 passed 并 cp+SHA 恢复；真实 6 文档/12 图元源序逐点一致，删增翻Y换序负控全检出。CIRCLE、渲染、视觉、全矩阵、写回未覆盖；未提交/未发布 | `tasks/709e_symbol_graphics.md`；`evidence/709e/MAIN-ACCEPTANCE.md` |
| 709F | **SS34 symbolDoc 记录与极性证据**：无损适配 17 条记录，核对 3 POLY、PIN/隐藏文字与阴阳极共点，并生成无答案标注诊断 PNG 独立盲读 | **机器保真通过，独立视觉 FAIL / 停止未验收**：17 条、3 POLY、PIN/文字与三类负控全过；盲读无法判断阴极、本体不可读。三条 POLY 均来自源文件，非适配丢件；不关闭 D3 native art。原生 JSON 直读由 710A 补专用入口；宿主渲染仍未支持，未提交/未发布 | `tasks/709f_ss34_symbol_evidence.md`；`evidence/709f/MAIN-ACCEPTANCE.md` |
| 710A | **参考 `kind="symbol"` JSON 专用直读**：单 unit/PART/DOCHEAD，身份与 PIN 源序校验，返回 detail/graphics/profile，路径与 JSON 共用图元 helper | **工作树验收**：主代理恢复后 215 passed；UUID/PIN 顺序两项变异均 1 failed/23 passed 并 cp+SHA 恢复；SS34/BSS138 真实读取及负控全过，SS34 与 709F 全字段一致，709E 12 图元不变。多单元由 710B 扩展；原生渲染与视觉未关闭；未提交/未发布 | `tasks/710a_symbol_json.md`；`evidence/710a/MAIN-ACCEPTANCE.md` |
| 710B | **单 DOCHEAD 多 unit 与全 40 语料**：combined detail 仅保真，逐 unit profile，严格 PART/PIN/ATTR/图元归属；限 PIN 全局唯一 | **工作树验收**：原批 233 passed、STM32 `.4` 几何隔离全过；2026-12-14 补齐 711G/L 后的验收口径，全库 **40/40、1016 PIN、136 图元**（RECT 35/POLY 51/CIRCLE 30/ARC 20；旧 86 仅 RECT/POLY），39 份旧 profile 零差异，聚焦 193 passed；漏 CIRCLE/ARC 负控分别 24/5 mismatch，逐类型错 PART 探针先红并 cp+SHA 恢复。仅新增数量/归属覆盖，不冒称全库逐点几何；多 DOCHEAD/复合键/视觉未关闭；未提交/未发布 | `tasks/710b_multiunit_symbol_json.md`；`evidence/710b/MAIN-ACCEPTANCE.md`；`evidence/710b/GRAPHICS-REGRESSION.md` |
| 710C | **全 127 测量模型逐页姿态对账**：独立 0°/未镜像锚驱动 `_transform_point`，多页数组逐项计算，不循环反推 | **指定范围通过**：127 文件/131 页、1019 组件/1420 PIN 全对，含 336 个 180° PIN 且 336/336 对错误 0° 敏感；659 锚无冲突、未验证 0、差异 0，删文件/PIN/首页负控均检出。90/270/mirror 无样本；仅变换，非 SYMBOL parser/视觉/写回；未提交/未发布 | `tasks/710c_model_pose_corpus.md`；`evidence/710c/MAIN-ACCEPTANCE.md` |
| 710D | **demo01 完整逐脚电气拓扑**：真实 LINE/T 接物理并查后再以 wire.net/旗标命名，双向比较 Boardwise 模型并做直接变异 | **指定范围通过**：6 件/13 脚/9 个含普通脚物理分量/4 逻辑网全对，5 旗标脚均有去向；交换异网脚在网脚数不变下由同一比较器报两脚错网，断边保留 wire ID/网名后 U1.1 未连接且匿名并检出。仅本页网表，非视觉/写回；未提交/未发布 | `tasks/710d_demo01_topology.md`；`evidence/710d/MAIN-ACCEPTANCE.md` |
| 710E | **demo01 既有图纸只读视觉重放**：仅消费 parser 几何/图元/PIN/文字与 DEVICE 值，同尺寸 PNG 对照和独立视觉，不接生产 preview/布局器 | **qualified 通过**：18 项机器 checks、32/32 图元、18/18 脚位、710D 拓扑与三组负控全过；24 行可见文字；独立视觉经结点/C1/J1 局部复核后功能/连接/极性未决项 0。仅保留不声称宿主原生渲染；未提交/未发布 | `tasks/710e_demo01_visual_replay.md`；`evidence/710e/MAIN-ACCEPTANCE.md` |
| 711A | **offline wirePaths 与附件决策集成**：offline after-input 由 planner 生成，live 合同不变；声明路径/keep/move-with-group 全量 after-proof | **集成通过，反激受阻**：恢复后 157 passed、owner/layer 47 passed；转发/afterInput 变异分别 5 failed/49 passed、16 failed/38 passed 并 cp+SHA 恢复。反激 after 网表分区/未声明 T/共线/穿体压字未过，未做视觉；下一步回 PresentationSpec，未提交/未发布 | `tasks/711a_offline_wire_paths.md`；`evidence/711a/MAIN-ACCEPTANCE.md` |
| 711B | **U4 bottom 反激候选**：net-first 修正链尾，TL431 attachment top→bottom，T1/U5 网格移动与三条声明路径 | **停止/未验收**：编译 0 candidates、6 hard/11 crossings；after 又遇 before LED_K 在 534.5/535.0 间的 0.5 零长度（SAME_POINT=0.5），不删点不改阈值。仅保留失败几何和 wire-moves 证据，未做视觉；下一步先解决 before 零长度，未提交/未发布 | `tasks/711b_u4_bottom.md`；`evidence/711b/MAIN-ACCEPTANCE.md` |
| 711C | **`_route` 近零段生成守卫**：Z 候选用 patchpin.same_point 排除 start/end 近端 detour，近零后仅 T3 才 None，其它 tier 不变 | **守卫通过，after 仍受阻**：17 专项、154 邻域、24 引擎证据，两项变异均 1 failed/16 passed；重生成 before 零近零段。after 被 `(560,425)` 既有 T 跨未受影响线拒绝迁移，未做视觉；pagecompiler 两条 hash 红归其他线，未提交/未发布 | `tasks/711c_route_zero_length.md`；`evidence/711c/MAIN-ACCEPTANCE.md` |
| 711D | **`(560,425)` T 参与者结构核查**：用生产 resolve_group/check_grid 判断可覆盖全部参与者的移动组 | **停止/未验收**：T1 可移动，D3、C13、T1+C13 均不在 5-unit 网格；没有任何组合能覆盖该 T 全部参与者。停止继续调 delta，下一步回 PresentationSpec/摆放器重建 before；未提交/未发布 | `tasks/711d_t_structure.md`；`evidence/711d/MAIN-ACCEPTANCE.md` |
| 711E | **`userLocks` 网格对齐核查**：尝试把 C13 锁到 `(580,400)` 覆盖 T 参与者 | **停止/未验收**：`islandlayout.island_page` 不读取 userLocks，C13 仍为 398，硬错由 6 增为 7；锁对齐不是当前能力，不能写成已生效。下一步须先裁锁合同或改查 serviceLayout，未提交/未发布 | `tasks/711e_userlock_grid.md`；`evidence/711e/MAIN-ACCEPTANCE.md` |
| 711F | **输出滤波 serviceGroups 核查**：尝试用联合座位让 C13 自然回网格 | **停止/未验收**：`C11 resolves to 0 host part(s) on its rail net(s)`，输出 serviceGroups 不成立，不改 from 网凑过。锁、移动组、serviceGroups 均无合法路径，后续只在已有合同明确表达座位时继续，未提交/未发布 | `tasks/711f_service_group_output.md`；`evidence/711f/MAIN-ACCEPTANCE.md` |
| 711G | **SYMBOL CIRCLE 图元只读保真**：SymbolGraphic 增加可选 radius，圆心一次 Y 取反、半径原样，页级/FOOTPRINT 圆排除，旧 RECT/POLY 与 bbox 不变 | **指定范围通过**：主代理恢复后 237 passed；忽略 CIRCLE 与圆心 Y 两项变异分别 6 failed/3 passed、2 failed/7 passed 并 cp+SHA 恢复。原批无真实 CIRCLE 样本；710B 后续对 30 条真实 CIRCLE 覆盖数量/PART 归属，不替代逐几何专项。未做原生渲染/视觉，未提交/未发布 | `tasks/711g_circle_graphics.md`；`evidence/711g/MAIN-ACCEPTANCE.md` |
| 711H | **island_page 消费 module-scope `userLocks`**：在 place_service_tree 后、_tips 前同时更新 origins/poses，保留 mirror；page/跨岛/未知件/非法旋转具名拒绝 | **指定范围通过**：12 新测试、227 邻域；忽略锁变异 8 failed/4 passed、恢复未锁 origin 变异 2 failed/6 passed/4 errors 并 cp+SHA 恢复。C13 页点 400、LED_K 零近零段；反激其它支路仍未通过，未提交/未发布 | `tasks/711h_island_user_locks.md`；`evidence/711h/MAIN-ACCEPTANCE.md` |
| 711J | **内部既有 T 声明路径迁移**：仅 before 有 T 的内部线可声明，端点含 moved pins、路径含平移后 T，after 按同 net/参与 IDs 唯一重证 | **指定范围通过**：12 新测试、149 邻域、owner/layer 47；内部一律拒绝变异 6 failed/6 passed、忘查平移 T 变异 1 failed/11 passed 并 cp+SHA 恢复。内部 T 可重证 `(560,430)`；反激其它支路仍未通过，未提交/未发布 | `tasks/711j_internal_t_paths.md`；`evidence/711j/MAIN-ACCEPTANCE.md` |
| 711K | **COMPONENT Unique ID 保真**：存在时才写 `component.props["unique_id"]`，uid 仍符号 UUID，缺省无该键，不改其它身份/网表 | **指定范围通过**：真实 demo01 `U1/C1/C2/R1/LED1/J1 ↔ gge1…gge6` 全对，旗标/图框无该键；6 新测试、217 邻域；忽略与符号 UUID 误写变异均 4 failed/2 passed 并 cp+SHA 恢复。多页/多板/全量/真机未覆盖，未提交/未发布 | `tasks/711k_unique_id.md`；`evidence/711k/MAIN-ACCEPTANCE.md` |
| 711L | **SYMBOL ARC 图元只读保真**：kind=arc，按源顺序保留 start/refer/end 三点，Y 一次取反；radius/closed=None，不推圆心/半径，页级/FOOTPRINT 排除，bbox 不变 | **指定范围通过**：真实 CKCS 四条 ARC 三点全对；10 新测试、193 邻域；忽略 ARC 与 referY 变异分别 7 failed/3 passed、3 failed/7 passed 并 cp+SHA 恢复。未做画布渲染，未提交/未发布 | `tasks/711l_arc_graphics.md`；`evidence/711l/MAIN-ACCEPTANCE.md` |
| 713A | **跨题型泛化基线与并联扰动**：行为逆向只提炼可证伪关系；四题匿名化首编，新增同型号并联两端支路并逐脚回验 | **侦察完成，生产未改**：LDO/MCU/光耦/反激匿名化均 exit 0、1 候选；并联扰动 LDO/光耦通过，MCU 文字与地旗空间拒绝，反激分区与交叉未过。视觉、真机和任意拓扑未验收 | `evidence/713a_draw/REPORT.md`；`evidence/713a_draw/reverse-findings.md` |
| 713B | **并联支路通用几何修复**：合成 MCU 复现新增去耦后的文字与地旗空间缺口，复用现有编译器修复并做跨题型回归 | **停止未验收**：合成复现成立；文字修复后相邻 U7.16 电源旗无位，窄补丁仍无候选。生产已 cp 恢复并核 SHA，无新测试、无两项变异、无视觉/真机通过 | `tasks/713b_parallel_branch_generalization.md`；`evidence/713b_draw/REPORT.md` |
| 713C | **U7.16 旗位阻挡与联合可行域**：固定 713B 合成输入，先枚举 blocked/solids/bodies 的真实阻挡，再决定是否求文字/旗位交集 | **侦察完成，未修复**：124 个单盒负控只有 U7 本体改变空旗位集合，文字单删无效；主线独立复算一致。declared+side 原状已失败，新增因果样本无效，转 713D | `tasks/713c_joint_text_flag_domain.md`；`evidence/713c_draw/REPORT.md` |
| 713D | **有效新增对照的 C_GEN.1 阻挡**：native-attr 基准合法、加入并联支路后失败，枚举该次旗位调用的真实阻挡和灵敏度负控 | **侦察完成，未修复**：base=1/add=0；152 个单盒只有既有 flag-wall index4 改判，主线复算一致。后续归属与脚尖核查转 713E | `tasks/713d_parallel_flag_blocker.md`；`evidence/713d_draw/REPORT.md` |
| 713E | **flag-wall 归属前置核验**：稳定记录 index4 的 net/member，判别是否同一新增件回流旗 | **前置条件不符，停止未改生产**：index4 属既有 C4.2；另证实 C_GEN.1 与 R8.2 异网脚尖同 at `(120,585)`，转 713F | `tasks/713e_parallel_flag_pair.md`；`evidence/713e_draw/REPORT.md` |
| 713F | **新增支路异网脚尖局部避让**：以有效 native-attr 前后对照复现重合，只复用现有摆位关系与局部修复入口 | **停止未验收**：base=1/add=0 与脚尖重合均独立复现；左移一格后 R8.2 地旗无位，136 个单盒负控 0 命中。生产未改，联合座位转 713G | `tasks/713f_foreign_pin_tip_repair.md`；`evidence/713f_draw/REPORT.md`；`evidence/713f_draw/CANDIDATE-REPORT.md` |
| 713G | **C_GEN 与 R8 联合座位可行域**：同时满足异网脚尖、本体/脚列、两处旗位与原有关系，非空才允许一次生产构建 | **四组合为空，停止未改生产**：主线复算 joint_set=0、build_calls=0；屏蔽 C_GEN 障碍的负控会穿体，不是解。仅覆盖声明组合与 parts-only 松弛预检，MCU 当前候选族停止 | `tasks/713g_parallel_joint_seat.md`；`evidence/713g_draw/REPORT.md` |
| 714A | **隔离光耦留出样本**：GND_PRI 与 GND_SEC 的真实派生输入、逐脚分区和独立地旗 | **离线指定范围通过**：1 候选，hard/grammar 为空；原边仅 U1.2，副边三件，地旗 `(85,695)/(385,675)`。无生产改动，视觉/安规/真机未验收 | `tasks/714a_isolated_opto.md`；`evidence/714a_draw/REPORT.md` |
| 714B | **隔离光耦自包含回归**：真实 compile、共地反例和两种地网输入变异 | **37 passed in 7.88s**；合并地网与错分成员均先红，恢复后均绿。生产未改，未跑全量/真机 | `tasks/714b_isolated_opto_regression.md`；`tests/test_714b_isolated_opto.py`；`evidence/714a_draw/mutations.json` |
| 715A | **LDO 的 IN/OUT 电源脚角色归一化**：仅在 LDO 局部 profile 副本映射 IN→VIN、OUT→VOUT；公共角色表、068N 和冲突拒绝不变 | **离线指定范围通过**：真实 LDO3 修正 UUID 键后旧 0/新 1 候选，9/9 已接脚、三组导体、hard/grammar 为空；邻域 **161 passed / 2 skipped**，IN、OUT 两项变异各 **3 failed / 3 passed**，恢复 6 passed 且 SHA 一致。未做视觉、真机、全量、提交或发布 | `tasks/715a_ldo_supply_aliases.md`；`tests/test_715a_ldo_supply_aliases.py`；`evidence/715a_draw/REPORT.md` |
| 715B | **LDO 别名与既有同名脚同网边界**：IN/VIN 同 SUPPLY、OUT/VOUT 同 REG 均按一个节点处理，异网仍拒绝 | **覆盖完成，生产未改**：两条真实编译各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空；全部 8 条通过，邻域 **163 passed / 2 skipped**。IN、OUT 两项变异各 **5 failed / 3 passed**，新同网测试均变红，恢复 8 passed 且 SHA 一致。未做视觉、真机、全量、提交或发布 | `tasks/715b_ldo_duplicate_supply_pins.md`；`tests/test_715a_ldo_supply_aliases.py`；`evidence/715b_draw/REPORT.md` |
| 715C | **真实 LDO3 离线视觉与保存证据复核**：生产 render、P44、独立盲读及 saved/checker 证据对账 | **视觉 fail，未验收，生产未改**：两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，GND/IN 脚号误读。保存 2 条缺旗 finding 与 checker 空列表分开；P44 105/105、最大 excess 20、370×20。不端图、不写真机、不跑全量 | `tasks/715c_ldo_visual_review.md`；`evidence/715c_draw/REPORT.md`；`evidence/715c_draw/blind_reply.txt` |
| 715D | **LDO 电源旗与轨名 A/B/C 对照**：VIN/OUT 与保留 VCC 的具名旗，比较 saved finding、逐脚和匿名视觉 | **C 相对最可读但仍 fail，生产未改**：B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的 VCC_5V/VCC_3V3/GND 各 1 旗。A/B/C 视觉均 fail，剩余左侧 IN/GND 歧义。P44 最大 excess 30、370×20。夹具别名非新实测，不端图、不写真机 | `tasks/715d_ldo_power_flags.md`；`evidence/715d_draw/REPORT.md`；`evidence/715d_draw/blind-abc-reply.txt` |
| 715E | **LDO 左侧回流 4× 几何与视觉复核**：同布局高清裁图、逐脚路径和独立盲读 | **左侧 pass，整页未验收**：U1.1(GND) 可追至底部 GND 横轨，U1.3(IN) 与 C1.1、VCC_5V 同网且支旗未接 GND，IN/GND 无短接。小图疑点属预览分辨率误读；右侧/R1/出画去向待整页复核。生产与布局未改 | `tasks/715e_ldo_left_return_detail.md`；`evidence/715e_draw/REPORT.md`；`evidence/715e_draw/blind_reply.txt` |
| 715F | **LDO 高清整页独立视觉验收**：同布局 4× 全器件图、独立整页盲读与主审 S-22 | **离线三关通过**：生产 compile/readability、9/9 脚与三组导体、独立整页视觉均过，VCC_5V/VCC_3V3/GND 各 1 旗。P44 最大 excess 30、370×20。生产与布局未改，夹具别名非新实测，原生/真机/其它拓扑未验收 | `tasks/715f_ldo_full_visual.md`；`evidence/715f_draw/REPORT.md`；`evidence/715f_draw/blind_reply.txt` |
| 716A | **隔离光耦电源旗与整页视觉**：补 VCC_5V、两地与 12 脚、P44 和独立盲读 | **视觉 fail，生产未改**：saved finding 0，三旗各 1、两地保持。PC817 方框圆点缺内部图元，AN excess 140。盲读误称 R2.2=AN/副边无正电源，已校正 R2.2=OPT_OUT、R2.1=VCC_5V。下一步接有依据的 PC817 原生图元，安规/真机未做 | `tasks/716a_isolated_opto_visual.md`；`evidence/716a_draw/REPORT.md`；`evidence/716a_draw/blind_reply.txt` |
| 716B | **PC817 原生图元复用与 A/B 视觉**：同布局比较方框与有来源的内部 LED/光敏管/箭头，复核 AN 命名 | **A fail，B 离线三关通过**：原生 SHA/primitive/姿态核验，B 内部图元、支路和交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。生产与布局未改，原生历史捕获不冒充当前实测，安规/真机未做 | `tasks/716b_pc817_native_art.md`；`evidence/716b_draw/REPORT.md`；`evidence/716b_draw/label-followup.txt` |
| 717A | **MCU 密脚核心电源旗与整页视觉**：补 VCC_3V3、native-attr、pin audit 和独立盲读 | **视觉 fail，生产未改**：saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉被误读为电源支路，BOOT0_N excess 350，另有 GND excess 310。下一步 R2/去耦地局部高清与 NC 标记复核，真机未做 | `tasks/717a_mcu_visual.md`；`evidence/717a_draw/REPORT.md`；`evidence/717a_draw/blind_reply.txt` |
| 717B | **R2 下拉与去耦公共地局部复核**：同布局 4× 裁图、导体组与异网间隙 | **局部视觉 fail，生产未改**：R2 电气下拉正确，但 C5 VCC 竖线距 R2 本体仅 0.5，R2.2/C5.1 相隔 5，实际线宽下贴线。零宽盒无穿越、hard 为空，无电气短接。下一步修可视间隙，长网/NC 另留 | `tasks/717b_mcu_r2_ground_detail.md`；`evidence/717b_draw/REPORT.md`；`evidence/717b_draw/r2-clearance.json` |
| 717C | **电源旗引线与外来本体可视间隙**：普通阶梯间距偏好、S-22 横向偏置、MCU 因果回归 | **局部修复 pass，整页未验收**：C5.1 先直出 5 再横移 20，最小 gap 4.528；1 候选、28 wired、52 未提及脚、saved/hard 为空。独立视觉本项 pass；关联 focused 90 项通过，两类变异先红恢复。NC/长网/真机未做 | `tasks/717c_mcu_visual_clearance.md`；`evidence/717c_draw/REPORT.md`；`tests/test_717c_mcu_flag_clearance.py` |
| 717D | **显式 NC 与未提及脚合同审计**：CircuitSpec、LayoutPlan、preview、drawapply 与旧计数勘误 | **显式 NC=0，52 是未提及脚，未打叉/未改生产**：计划与预览无 NC 合同，drawapply 无 NO_CONNECT 写入。717A–C 新增勘误，旧证据不改；当前文档纠偏。下一步取得显式设计意图并走 shared model/CLI 集成锁 | `tasks/717d_nc_contract_audit.md`；`evidence/717d_draw/REPORT.md`；`evidence/717d_draw/nc-contract.json` |
| 717E | **BOOT0_N 长回线的成对标签声明 A/B**：localLabelObligations 与两种预留模式 | **三种声明均 0 候选，未做视觉**：default/reserved-auto/reserved-straight 均在 C5.1 VCC 旗拒绝 7 变体。生产未改，非全局无解；下一步标签/旗标联合通道选位，不再重试 stub 模式 | `tasks/717e_boot0_label_ab.md`；`evidence/717e_draw/REPORT.md`；`evidence/717e_draw/declaration-review.json` |
| 717F | **BOOT0_N 标签与 C5.1 旗标联合通道选位**：旗标错位、标签框预约、同轴优先 | **显式路径三项视觉 pass，自动策略未做**：1 候选、2 标签、2 条同轴 5 单位短载体，旧 U 线消失；C5 gap 4.5，28 wired/52 unmentioned、saved/hard 空。三类变异先红恢复，focused 21+39 通过。公共地/源网语义/原生另留 | `tasks/717f_boot0_flag_joint_corridor.md`；`evidence/717f_draw/REPORT.md`；`tests/test_717f_boot0_flag_joint_corridor.py` |
| 717G | **过弯信号自动成对标签**：真实弯数触发、内存派生、来源记录、外来 pin-wall guard | **停止/未验收，当前 2 failed, 6 passed**：自动策略与短网/来源曾过 191+39 focused，主代理发现 C5 横段穿 R2.2 pin wall；guard 后显式 0 候选、自动回 U 线。下一步通用首段方向/横向行，禁删 guard；717F 仅历史 SHA 通过 | `tasks/717g_auto_long_signal_labels.md`；`evidence/717g_draw/REPORT.md`；`evidence/717g_draw/current-state.json` |
| 717H | **同时满足旗框、pin wall 与 S-22 的横向路径**：拒绝 70 外轴，核查 ≤60 单行/五腿候选 | **停止/未交付，无生产改动**：70 版撤回，SHA 回 `9148DD9B…AC4BFD`；≤60 无合法候选，上限/pin-wall 3 passed，合并 2 failed, 23 passed。下一步标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排 | `tasks/717h_legal_lateral_row.md`；`evidence/717h_draw/REPORT.md`；`tests/test_717h_legal_lateral_row.py` |
| 717I | **旗标空间不足时局部座位重排**：拒因定位 branch pin，沿行轴外移并完整重建，补墙钟预算 | **通过，717G/F 红项转绿**：C5 左移 10，自动/显式均 1 候选，旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。下一步未见拓扑/声明扰动，不以参考模板冒充泛化 | `tasks/717i_local_seat_retry.md`；`evidence/717i_draw/REPORT.md`；`tests/test_717i_local_seat_retry.py` |
| 717J | **竞品机制×Boardwise 优势对照**：关系推导、首次适配、预约/回退、真实文字与接入边界 | **研究完成，未改生产**：未证明竞品全局联合求解/文字碰撞；确定只作 `_Placement`/`_Variant` 来源并复用同一 LayoutPlan/gate/rank。717K 预注册非 MCU R/C 四输入，验预约、字形、三成员标签、P44与变异，不看图片相似度 | `tasks/717j_mechanism_study.md`；`evidence/717j_draw/MECHANISM-MAP.md`；`evidence/717j_draw/NEXT-EXPERIMENT.md` |
| 717K | **R/C 关系约束、文字预约与分载体标签试验**：三个独立比较组、宿主修订拓扑、证据优先 | **K6B HOST_OUT 单项通过，整页未验收**：render_svg 可选 delivery_wires，缺省与 K5 逐字节一致；主 focused **126 passed**，丢线/name-row 变异先红、恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批 T3 native-off-carrier；K5 其它拒因与原生/全量未做 | `tasks/717k_rc_mechanism_plan.md`；`src/boardwise/engines/svgpreview.py`；`tests/test_717k_rc_mechanism_experiment.py`；`evidence/717k_draw/K6B-MAIN-REVIEW.md` |

### 4. TASKMAP 全部任务行原状态列（原第 185–733 行）


---

## 001–099

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| M0 | 基线统一入口与持久化基线 | 已落 | tag `m0-baseline`；docs/persistence-baseline.md |
| M1 | 原理图审查可用（15规则+度量机具） | 已落 | `5958b1c`；tasks/011-review-rules-m1.md |
| 009d | 持久化基线三态 | 已落 | tasks/009d-persistence-baseline.md |
| 009d2 | 断连诚实（exit 3） | 已落 | tasks/009d2-disconnect-honesty.md |
| 010 | LDO 惯用法 AMS1117 | 已落 | tasks/010-ldo-idiom-ams1117.md |
| 010b | place_wire 锁窗重试（0.4.5） | 已落 | `d409026`；tasks/010b-placewire-retry.md |
| 010c | 坐标约定定案 | 已落 | `ce044a6`；tasks/010c-coordinate-convention.md |
| 011 | M1 审查规则批 | 已落 | `5958b1c`；tasks/011-review-rules-m1.md |
| 011b | facts 库 | 已落 | tasks/011b-facts-library.md |
| 011c | 连接器供电路径规则 | 已落 | tasks/011c-conn-pwr-path-rules.md |
| 011d | decap/param 注入件 | 已落 | tasks/011d-decap-param-injection.md |
| 011e | M1 晋级判据 | 已落 | tasks/011e-m1-graduation.md |
| 012 | 基础体验（内测 0.4.6） | 已落 | `e2bb78c`；tasks/012-basic-experience.md |
| 013 | 真机验证（0.4.10） | 已落 | `1798d7e`；tasks/013-realhost-verification.md |
| 015 | M2 规则批①②（容忍度） | 已落 | `501a2f4`/`5ff0a1d`；tasks/015-review-rules-m2.md |
| 016 | review-to-local-edit（M3 首切片） | 已落 | `15b3da2`；tasks/016-review-to-local-edit.md |
| 017 | 评测集扩充（度量机器/泛化结论） | 已落 | tasks/017-eval-set-expansion.md；outputs/017_* |
| 018 | 朋友内测基础体验 | 已落 | `15b3da2`；tasks/018-beta-basic-experience.md |
| 019 | 空板提示 | 已落 | tasks/019-review-empty-board-hint.md |
| 020 | 上游 issue 加固 | 已落 | `ffbdf77`；tasks/020-upstream-issue-fixes.md |
| 021 | 多工程=多窗口实测 | 已落 | `d70f59b`；tasks/021-multiproject.md |
| 022 | 全新 clone 三 issue | 已落 | `4448c59`；tasks/022-fresh-clone-issues.md |
| 023 | 多窗口路由 | 已落 | `383e524`；tasks/023-multiwindow-routing.md |
| 024 | 3.2.149 bootstrap（0.4.12） | 已落 | `ac465ae`；tasks/024-easyeda-3.2.149-bootstrap.md |
| 024b | About box 读共享运行时（0.4.13） | 已落 | （无独立任务书） |
| 025 | checkup 一条命令（0.4.14–0.4.16） | 已落 | tasks/025-review-flow-v2.md；outputs/025_* |
| 025e | update-connector 假失败修复 | 已落 | outputs/025e_update_connector_false_failed.txt |
| 026 | Worker 闹钟形态定案 | 已落 | tasks/026-worker-watchdog.md；outputs/026_probe.md |
| 026b | Worker 闹钟实现+规格修正 | 已落 | tasks/026b-worker-watchdog-impl.md；outputs/026b_* |
| 026c/026d | 闹钟规格两轮修正 | 已落 | outputs/026c_*；outputs/026d_* |
| 027 | EDITOR_API_FLOOR (3,2,149) | 已落 | tasks/027-editor-api-floor.md |
| 028 | 内测分发三件套（0.4.19） | 已落 | tasks/028-distribution-trio.md |
| 029 | add-component（M3 第2片） | 已落 | tasks/029-edit-add-component.md；outputs/029b_* |
| 030 | update-connector 多窗三档 | 已落 | tasks/030-update-connector-multiwindow.md |
| 031 | export.render PNG 超时→SVG 回退（0.4.20） | 已落 | tasks/031-export-render-png-fallback.md |
| 032 | export.render toast 自清除（0.4.21） | 已落 | tasks/032-export-render-toast-teardown.md |
| 033 | export.render 导出前自激活（0.4.22） | 已落 | tasks/033-export-render-auto-activate.md |
| 034 | activateExportPage 三步补齐（0.4.23） | 已落 | tasks/034-activate-export-page-full.md |
| 035 | patch-pin（M3 第3片） | 已落 | tasks/035-patch-pin.md；outputs/035c_* |
| 036 | insert-subcircuit（M3 第4片） | 已落 | tasks/036-insert-subcircuit.md |
| 036b | 029 位号池盲点修复 | 已落 | tasks/036-insert-subcircuit.md §036b；outputs/036b_* |
| 037 | move-block（M3 第5片收官） | 已落 | tasks/037-move-block.md |
| 038 | eprj3 适配（V4 A 档只读） | 已落 | tasks/038-eprj3-tierA.md |
| 039 | parts 工具链+facts 第一波 | 已落 | tasks/039-parts-toolchain-facts-wave1.md |
| 039b | decap 硬化+REF2033 翻闸 | 已落 | outputs/039b1_* |
| 039批② | 审查流程升级（schema /3） | 已落 | tasks/039b-review-flow-upgrade.md；outputs/039c_* |
| 040 | 解析器页归属修复 | 已落 | tasks/040-parser-page-scope.md |
| 040b | 一板一模型 | 已落 | tasks/040b-per-board-model.md |
| 041 | 跨板网络 | S1/S2 已落（`6253a0b`），S3 暂缓，S4 待真实样本 | tasks/041-cross-board-net-DRAFT.md；tasks/041s1_net_instances.md；tasks/041s2_interconnect.md |
| 042 | 解析器 parentId 双程挂载 | 已落 | `5f7cd58`；tasks/042-parser-attr-parentid.md |
| 043 | MPN 阻值解码偏差 | 已落 | tasks/043-mpn-value-decode.md |
| 044 | arch 骨架生成器 | 已落 | tasks/044-architecture-self-consistency.md |
| 045 | dsh 插件（0.1.0） | 已落 | `f4230e9`/`f01e23d`；tasks/045-dsh-plugin.md |
| 045b | exe 器件库内嵌修复 | 已落 | `634197d`；outputs/045b_blocklib_embed.txt |
| 046 | MPN 译码缺口×4 | 已落 | tasks/046-mpn-decoder-gaps.md |
| 047 | harness 卫生批四修 | 已落 | tasks/047-harness-hygiene-batch.md |
| 048 | 数字指数四位场解码 | 已落 | tasks/048-decoder-numeric-exponent.md |
| 049 | 解析器缺陷批（P2/P3） | 已落 | tasks/049-parser-defect-batch.md |
| 049-P1 | DCDC 并网修复（keep-first） | 已落 | tasks/049-parser-defect-batch.md §P1 |
| 050 | 真构建核对内嵌资源 | 已落 | tasks/050-frozen-build-verification.md |
| 052 | 审查复核与绘制方向建议 | 已落 | tasks/052-schematic-drawing-direction.md（研判；架构被 053 采用，无独立提交） |
| 053 | 画法编译器（阶段 A/B/C 地基） | 已落 | tasks/053-drawing-compiler-ab.md |
| 053B | keepout 真实裁剪等收尾三件 | 已落 | tasks/053-drawing-compiler-ab.md §六 |
| 053C–053F | **画法能力四件**：`modules[].attach`（去耦模块贴宿主岛一侧，只影响摆放）、`partTexts`（位号/型号按器件选边，让开引脚道）、`gndClustering.radius`（地网焊盘按直径上限分簇，每簇一枚 GND 旗标、簇间不连线）、`labelPolicy.stubMin` / `rowModel`（最小桩长与名字行模型）。后三条是**规格声明**：不写＝旧行为逐字节不变 | 已提交 `263929e`；测试 `tests/test_053c_attach.py` / `053d_part_texts.py` / `053e_ground_clusters.py` / `053f_policy_switches.py`；全量 8980 passed / 23 skipped / 2 环境红 | tasks/534b_v4_layout.md 续二–续五 |
| 054 | 画法编译器落图（C1，单模块进编辑器） | 已落 | `aa61768`；tasks/054-draw-stage-c-editor.md |
| 055 | 画图编译器收尾 G1/G2/G3/G6 | 已落 | `50ca8b6`；tasks/055-draw-followups-g1-g6.md |
| 056 | 多模块单页编译（C2a） | 已落 | `0459e74`；tasks/056-draw-stage-c2a-multimodule.md |
| 057 | C2b 编辑器半（离线半，PR #10） | 已落 | `986ecb3`；tasks/057-draw-stage-c2b-editor.md |
| 058 | 手册闸前置（issue #8） | 已落 | `9318506`；tasks/058-review-needs-datasheet.md |
| 059 | 真机验收收口 E1–E7 + 坑36 | 已落 | outputs/059_attr/VERDICT.md |
| defect-μ | 电容解析希腊 μ 崩溃修复 | 已落 | （无编号，PROGRESS.md:158） |
| 060 | 布局质量批（分侧/重复脚/GND 旗） | 已落 | tasks/060-draw-layout-quality.md |
| 061 | install-skill 认 harness（#11） | 已落 | tasks/061-skill-harness-claude.md |
| 062 | install-skill --agent 分发通道 | 已落 | tasks/062-install-skill-agent.md |
| 063 | warning_triage 侧车 + triage 命令（#12） | 已落 | tasks/063-warning-triage-sidecar.md |
| 064 | 旗标罗盘按符号分家 | 已落 | tasks/064-flag-compass-per-symbol.md；outputs/064_railflag/ |
| 065 | 电容挂归属脚物理侧 | 已落 | tasks/065-cap-pin-physical-side.md；outputs/065_capside/ |
| 069 | 岳画法裁决落地（旗/远脚/电源旗） | 已落 | tasks/069-far-sibling-pins-flag-join.md |
| 070 | triage key 撞车修复（#13） | 已落 | tasks/070-triage-key-identity.md |
| 071 | MPN 解码止血批（锚点闸 C） | 已落 | tasks/071-mpn-bleed-stop.md；evidence/071/ |
| 072 | 覆盖闸（#28/#29/#30） | 已落 | tasks/072-coverage-gate.md；evidence/072/ |
| 073 | 边界失败收尾（incomplete 非零退出） | 已落 | tasks/073-boundary-exit-codes.md；evidence/073/ |
| 074 | 旗引线穿越别网硬拒 | 已落 | tasks/074-flag-lead-foreign-crossing.md；evidence/074/ |
| 075 | 退出码一致性 | 已落 | tasks/075-exit-code-consistency.md；evidence/075/ |
| 076 | rc/led 未证实网闸 | 已落 | tasks/076-rc-led-unproven-nets.md；evidence/076/ |
| 077 | 电容中缀记号 | 已落 | tasks/077-capacitance-infix.md；evidence/077/ |
| 078 | MPN 日期码吞锚点 | 已落 | tasks/078-mpn-datecode-anchor.md；evidence/078/ |
| 079 | datasheet 提取器符号/电容口径 | 已落 | tasks/079-datasheet-extractor-signs-caps.md；evidence/079/ |
| 080 | issue 清仓批 0–5 | 已落 | tasks/080-issue-cleanups.md |
| 081 | pintable role≠球名 | 已落 | tasks/081-pintable-role-vs-ball.md；evidence/081/ |
| 082 | 074 遗留两件 | 已落 | tasks/082-074-leftovers.md；evidence/082/ |
| 083 | 值解析统一（values.py 下移 core） | 已落 | tasks/083-value-unification.md；evidence/083/ |
| 084 | doc.open 分类对齐 + pageUuid | 已落 | tasks/084-docopen-pageuuid.md |
| 085 | 覆盖闸补齐丢弃 producer | 已落 | tasks/085-coverage-gate-producer.md |
| 086 | reconcile 收敛 | 已落 | tasks/086-reconcile-convergence.md |
| 087 | 电容中缀无分数族放开 | 已落 | tasks/087-capacitance-nofraction.md；evidence/087/ |
| 088 | power-entry 语法（离线半） | 已落 | tasks/088-power-entry-grammar.md |
| 088b | power-entry 跟进（gnd-outlet/branchOrder） | 已落 | tasks/088b-power-entry-followups.md |
| 089 | power-entry 真机落图 | 已落 | tasks/089-power-entry-landing.md |
| 090 | A1 DesignIntent 合同 | 已落 | tasks/090-A1-design-intent.md |
| 091 | A2a params 冲突方向由 intent 定 | 已落 | tasks/091-A2a-params-fix-direction.md |
| 092 | A2b checkup 接线 + rail 额定核算 | 已落 | tasks/092-A2b-rail-ratings.md |
| 093 | A3a 架构自洽分级框架+三规则 | 已落 | tasks/093-A3a-arch-closure.md |
| 094 | A3b 采样链偏置闭合+合同接进 apply | 已落 | tasks/094-A3b-sense-bias.md |
| 095 | A4 power-entry 消费 intent | 已落 | tasks/095-A4-intent-driven-order.md |
| 096 | 页级两缺陷修复 | 已落 | tasks/096-page-two-defects.md |
| 097 | _annotation_allowance 估算修正 | 已落 | tasks/097-annotation-allowance.md |
| 098 | ic-periphery 语法（离线半） | 已落 | tasks/098-ic-periphery-grammar.md |
| 099 | CH340 真机落成（v0.5.7） | 已落 | tasks/099-ch340-landing.md |
| 099f | stub 阶梯加折线档 | 已落 | tasks/099-ch340-landing.md |

## 100–149

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| 100 | B1 快速守卫批（#3/#9/#10/#15/#16/#19） | 已落 | tasks/100-b1-quick-guards.md |
| 101 | B2 解析器加固（#4/#5） | 已落 | tasks/101-b2-parser-hardening.md |
| 102 | B3 值解析（#8 容值尺寸码） | 已落 | tasks/102-b3-value-sizecodes.md |
| 103 | B5 规则修正（#14/#17） | 已落 | tasks/103-b5-rule-fixes.md |
| 104 | B4a 核心正确性（#11/#6/#2） | 已落 | tasks/104-b4a-reconcile-roles.md |
| 105 | B4b 位号混网（#1 最重） | 已落 | tasks/105-b4b-designator-membership.md |
| 106 | B6 connector 侧（#12/#13/#18+安全注记） | 已落 | tasks/106-b6-connector-side.md |
| 107 | 重复位号网上结论降级 | 已落 | tasks/107-dup-net-unproven.md |
| 108 | 阻值尺寸码孪生开闸 | 已落 | tasks/108-resistance-sizecodes.md |
| 109 | A4 提案器（intent→PresentationSpec） | 已落 | tasks/109-intent-proposer.md |
| 111 | draw lint 可读性检查器 | 已落 | tasks/111-draw-lint.md |
| 111a | draw lint 增补三规则（L10/L5b/L6） | 已落 | tasks/111a-lint-addendum.md |
| 111b | sys.log_read 日志面板只读（0.4.28） | 已落 | tasks/111b-syslog-action.md |
| 112 | 避障布线 wire_route | 已落 | tasks/112-obstacle-routing.md；outputs/112/ |
| 113 | 反激语法 flyback | 已落 | tasks/113-flyback-grammar.md |
| 114 | 编译器补课（支路串/lane） | 已落 | tasks/114-compiler-islands.md；outputs/114/ |
| 115 | 反激整页出图（序关系保守消费） | 已落 | tasks/115-flyback-page-compile.md |
| 116 | 编译器收官（全部序关系） | 已落 | tasks/116-ordinal-consumption.md |
| 117 | 反激整页翻绿 | 已落 | tasks/117-flyback-gate-green.md；outputs/117/ |
| 118 | 符号库实测化+五脚变压器硬伤 | 已落 | （无独立任务书）；outputs/118/ |
| 119 | 换料收口+位姿阶梯加宽 | 已落 | tasks/119-pose-ladder-widening.md |
| 120 | 第二孤岛落子收口 | 已落 | tasks/120-island-placement.md |
| 121a | spec 订正+语法建模修正 | 已落 | （无独立任务书） |
| 121b | 路径2暂停存档 | 搁置 | tasks/121-hand-plan-next.md |
| 121c | 反激手绘规划落图（离线） | 已落 | （无独立任务书） |
| 121d | 真机段（两硬阻塞如实入账） | 已落 | （无独立任务书） |
| 121e | 修 118/120 红灯 | 已落 | （无独立任务书） |
| 122 | PCB 审查路线图（DRC→模块→器件） | 已落 | tasks/122-pcb-review-roadmap.md |
| 123a | issue #58-61 文档批 | 已落 | （无独立任务书） |
| 123b | self_update 危险档 | 已落 | （无独立任务书） |
| 123c | 阶段 A·DRC 闭环 | 已落 | tasks/123-pcb-drc-stage-a.md |
| 123d | 元审查单位修复（mil/mm） | 已落 | （无独立任务书） |
| 124 | SKILL.md 减重（686→279 行） | 已落 | （无独立任务书） |
| 124b | references 打包 | 已落 | （无独立任务书） |
| 125 | 阶段 B·几何测量库 | 已落 | tasks/125-pcb-measure.md |
| 126 | 阶段 C·模块识别+通用层（母批） | 已落 | tasks/126-pcb-module-review.md |
| 126a | 地基（PcbRule/runner/module_of） | 已落 | tasks/126-pcb-module-review.md |
| 126b | 距离类规则 | 已落 | tasks/126-pcb-module-review.md |
| 126c | IPC 类规则 | 已落 | tasks/126-pcb-module-review.md |
| 126d | verdict schema /7 | 已落 | tasks/126-pcb-module-review.md |
| 127b | 盲审修复五连 | 已落 | tasks/127-blind-review-fixes.md |
| 128 | issue #63 分类器族谱修复 | 已落 | （无独立任务书） |
| 129 | 审计三连修（#67/#66/#68） | 已落 | （无独立任务书） |
| 130 | issue #69 同事上手三条 | 已落 | （无独立任务书） |
| 131a | 阶段 D·引脚名地基+pinrole | 已落 | tasks/131-power-pack.md |
| 131b | 电源包·pcb-regulator-cap-distance | 已落 | tasks/131-power-pack.md |
| 131c | 集成修复+pcb-regulator-fb-placement | 已落 | tasks/131-power-pack.md |
| 131d | MCU 包·OSC 修复+晶振规则 | 已落 | tasks/131-power-pack.md |
| 131e | MCU 包·供电组+复位启动 | 已落 | tasks/131-power-pack.md |
| 131f | MCU 包·POUR+keepout | 已落 | tasks/131-power-pack.md |
| 132 | issue #30⑥ 板级空覆盖闸 | 已落 | （无独立任务书） |
| 133a | 阶段 D·FOC 包三新原语 | 已落 | tasks/133-foc-pack.md |
| 133b | FOC 包·快赢五规则 | 已落 | tasks/133-foc-pack.md |
| 133c | FOC 包·地系统三规则 | 已落 | tasks/133-foc-pack.md |
| 133d | FOC 包·热设计三规则 | 已落 | tasks/133-foc-pack.md |
| 134 | 网络标签策略修复 | 已落 | （无独立任务书） |
| 135 | POURED 结果层破解 | 已落 | （无独立任务书） |
| 136 | validate_full 线-线间距盲区 | 已落 | （无独立任务书） |
| 137 | 布线器避让真修 | 已落 | （无独立任务书） |
| 138 | 审计新四条+#62 | 已落 | （无独立任务书） |
| 139 | issue #65 电源轨枚举/写回 | 已落 | （无独立任务书） |
| 139b | 电压键位统一 | 已落 | （无独立任务书） |
| 140 | issue #64 货架选型规则 | 已落 | （无独立任务书） |
| 141 | 绘制线·通道自适应加宽 | 已落 | evidence/141/ |
| 142 | 修 #75/#74（名单/正则） | 已落 | （无独立任务书） |
| 143 | 绘制线挖洞 swarm（33 洞） | 已落 | tasks/143-drawing-dig-triage.md；outputs/143_dig/ |
| 143a | drawcompiler/presentationspec 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 143b | grammar 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 143c | readability 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 143d | drawapply/cli/changeplan 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 143e | generate/layout 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 143f | subcircuit/symbolprofile 修 | 已落 | tasks/143-drawing-dig-triage.md |
| 144 | 反激落图冲刺（旗标闸拒绝） | 已落 | outputs/144/ |
| 145a | 拆三根能力墙 | 已落 | （无独立任务书） |
| 145c | C13 符号几何修 | 已落 | （无独立任务书） |
| 145d | 修 plan 两缺陷 | 已落 | （无独立任务书） |
| 145e | 终落 P1 | 已落 | （无独立任务书） |
| 146 | 反激可读性抛光 | 已落 | （无独立任务书） |
| 147 | 走线穿体硬闸 | 已落 | （无独立任务书） |
| 147b | 硬闸误伤修复 | 已落 | （无独立任务书） |
| 147c | 复活清单生成 | 已落 | outputs/147c/revival_list.md |
| 148 | 硬闸下重新画出干净图 | 已落 | （无独立任务书） |
| 149 | 对齐岳的 P22 最低标准 | 已落 | （无独立任务书） |

## 150–199

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| 150 | 修 149 版四处+验闸 | 已落 | （无独立任务书） |
| 155 | 岳裁五条落地 | 已落 | （无独立任务书） |
| 156 | 两案查证（导出丢件/脚号漂移） | 已落 | outputs/156/export_loss_evidence.md |
| 157 | daemon 自动拉起 | 已落 | （无独立任务书） |
| 158 | 原理图对账原则立项 | 已落 | tasks/158-schematic-reconciliation.md |
| 159 | 测试套件性能瘦身 | 已落 | tasks/159-test-perf.md |
| 160 | pytest-xdist 并行 | 已落 | （无独立任务书） |
| 161 | 挖洞审计（~30 洞） | 已落 | tasks/161-hole-triage.md |
| 162a | 测量库正确性（G1/G2） | 已落 | （无独立任务书） |
| 162b | PCB 解析层正确性（H 系列） | 已落 | （无独立任务书） |
| 163a | 布线/生成器闸门（E 系列） | 已落 | （无独立任务书） |
| 163b | 落页/lint/checkup/cli 闸门 | 已落 | （无独立任务书） |
| 164a | FOC 规则原理图对账 | 已落 | （无独立任务书） |
| 164b | 电源/MCU 规则原理图对账 | 已落 | （无独立任务书） |
| 164c | 静默分支与测量口径 | 已落 | （无独立任务书） |
| 165 | update-connector --all confirm | 已落 | （无独立任务书） |
| 166 | 在线 checkup PCB 审查做实 | 已落 | （无独立任务书） |
| 168 | 严重度架构（L8 降 INFO） | 已落 | （无独立任务书） |
| 169 | 测试形状+静默吞规则 | 已落 | （无独立任务书） |
| 170 | 收尾（测试形状对齐） | 已落 | （无独立任务书） |
| 171 | core 两提案（容值尾注/EARTH） | 已落 | （无独立任务书） |
| 172 | 丝印字宽诚实降级 | 已落 | （无独立任务书） |
| 173 | 绘制线积压（A/C/B） | 已落 | （无独立任务书） |
| 174 | pcb.geometry 桥动作（0.4.30） | 已落 | （无独立任务书） |
| 175 | 穿越代价+旗间距 | 已落 | （无独立任务书） |
| 176 | 采样链偏置规则（issue #76） | 已落 | tasks/176-sampling-bias-rule.md |
| 177 | point_in_polygon 收编 | 已落 | tasks/177-point-in-polygon-consolidation.md |
| 178 | 分域地旗入库 | 已落 | tasks/178-library-ground-flags.md |
| 178b | place_power 字形探针 | 已落 | tasks/178b-place-power-probe.md |
| 179 | connector 0.4.31（两坑修复） | 已落 | tasks/179-connector-document-source-rename.md |
| 180 | 地旗按符号放置+173C 收尾 | 已落 | tasks/180-ground-flag-by-symbol.md |
| 182 | 高速规则架子 | 已落 | tasks/182_highspeed_scaffold.md；outputs/182_highspeed_scaffold/ |
| 183 | 描边板框中心线拼合 | 已落 | tasks/183_bug98b_capsule_outline.md；outputs/183_bug98b/ |
| 184 | 值码解码覆盖不足 | 已落 | tasks/184_value_decode_coverage.md；outputs/184_value_decode/ |
| 185 | 结论收口+needsDatasheet 拆名+INSTANCE_STALE | 已落 | `c41f1c1`；tasks/185_conclusion_unified.md |
| 186 | 喂 PDF 链路闭环+hygiene 敏感串闸 | 已落 | `49bad82`；tasks/186_pdf_facts_path.md；outputs/186_pdf_facts/ |
| 187A | 183 系三洞收口 | 已落 | `1b4d3d7`；tasks/187a_outline_holes.md |
| 187B | 发布闸必拦四洞 | 已落 | `dca0373`；tasks/187b_gate_holes.md |
| 187C | daemon 版本自检+parts add --resolve | 已落 | `5932a78`；tasks/187c_daemon_version.md |
| 188A | 值码族补完+细长环披露 | 已落 | `f4bc630`；tasks/188a_value_decode.md |
| 188B | 185/186 低项清扫 | 已落 | `14ec0fe`；tasks/188b_low_items.md |
| 189A1 | 撤 PadGeometry.layer_id | 已落 | `e97c0fb`；tasks/189a1_layer_id.md |
| 189A2 | 原理图视图伪网（镜像引脚落位） | 已落 | `e97c0fb`；tasks/189a2_schematic_nets.md |
| 189A2c | 跨视图检查读数复核（527C）：**旧 7/8/6/2 是错配探针**（没走 154 板链），真读数 34 条/5 板入口，A 0 / B 34 / C 0；`min_pins` 保持 3 | 已落（本批 v0.5.18） | outputs/189a2c/evidence.md；tasks/527_pre060_loose_ends.md §527C |
| 189A2d | 跨视图 note 按**几何**分成「没画线 / 网名不同 / 落位嫌疑」，并点名全部位号（原来只列前 6） | 工作树（2026-11-06 完成，未提交） | tasks/527c2_cross_view_geometry.md；tasks/527_pre060_loose_ends.md §527C |
| 189B | 中危打包（intent/stale/判型） | 已落 | `e97c0fb`；tasks/189b_mid_pack.md |
| 189C | 离线几何渲染 canvas-svg | 已落 | `e9e914c`；tasks/189c_canvas_render.md |
| 189Cf | 底层位号丝印画出视窗 | 已落 | `de2116c`；（无独立任务书） |
| 190 | 判型口径收口+三条小账 | 已落 | `5f88b13`；tasks/190_type_and_basis.md |
| 190f | checkup --file 元数据盲区修复 | 已落 | `5f88b13`；tasks/190_type_and_basis.md §13 |
| 190S | 底层丝印文字延伸方向定标 | 已落 | `5171ed0`；tasks/190s_bottom_silk_direction.md；outputs/190s/ |
| 191A | accept-unknown 真通道 | 已落 | `5171ed0`；tasks/191_mechanisms.md；outputs/191a/ |
| 191B | 用户架/内置架合并+boards 同形 | 已落 | `5171ed0`；tasks/191_mechanisms.md；outputs/191b/ |
| 191C | KiCad 裸 (net N) 序号读取 | 已落 | `5171ed0`；tasks/191_mechanisms.md；outputs/191c/ |
| 191D | 去耦距离按电源轨分档 | 已落 | `5171ed0`；tasks/191d_decap_rail_tiers.md；outputs/191d/ |
| 192A | 挖洞修复·几何/解析/渲染 | 已落 | `5914ee2`；tasks/192_release_holes.md；outputs/192a/ |
| 192B | 挖洞·判型/闸门/合同 | 已落 | `5914ee2`；tasks/192_release_holes.md；outputs/192b/ |
| 192C | 挖洞·货架 CLI/桥 | 已落 | `5914ee2`；tasks/192_release_holes.md；outputs/192c/ |
| 193 | 进程/CPU 硬闸+保密机制补洞 | 已落 | `3434566`；tasks/193_process_and_secrecy.md；outputs/193/ |
| 193D | 文档补齐（190–193 口径） | 已落 | `02d7b9d`；tasks/193_process_and_secrecy.md；outputs/193d/ |

## 200–299

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| 200A | v0.6.0 122 E 阶段·器件检查收口+报告整合 | 已落 `d2130b7` | tasks/200a_report_integration.md；outputs/200a/report-integration-evidence.md |
| 200B | v0.6.0 高速 A1 跨分割 | 已落 `d2130b7` | tasks/200b_cross_split.md；outputs/200b/evidence.md |
| 200C | v0.6.0 高速 A2 换层地孔+A3 差分对内 | 已落 `d2130b7` | tasks/200c1_ground_via.md、200c2_diffpair.md；outputs/200c1/evidence.md、200c2/evidence.md |
| 201A | 地/电源符号策略重写 | 已落 | `856fb0a`；tasks/201a_flag_strategy.md；outputs/201a/evidence.md |
| 201B | 拓扑感知模块落位+位姿联合搜索 | 已落 | `856fb0a`+`7ce7a5d`；tasks/201b_placement.md；outputs/201b/ |
| 201C | 布线协商三步 | **543H裁不复活**（当前目标缺陷不可复现，旧patch不可应用；交叉账独立） | tasks/201c_routing.md；`.tmp_543h_201cd/` |
| 201D | 落位搜索计价「别人的文本行」 | **部分落**（`pin-text` 随525；`text_overlap` 526撤回；**543H裁不复活**——旧路径前提未满足，island路径已用行租金） | tasks/201d_text_row_cost.md；`.tmp_543h_201cd/` |
| 201E | A* 布线效率 | **已落**（2026-10-19 实测） | outputs/201e/evidence.md；真因：`h` 纯曼哈顿、看不见 `CROSS_COST`，`expanded≈C*²`；23.2 s / 10 次调用（201C 的 68 s / 21 次**不复现**） |
| 201F | A* 可采纳下界（反向 Dijkstra 计价场） | **已完成**（工作树，待发） | outputs/201f/evidence.md；A\* 14.2 s→2.05 s（6.9×）、整页 23.0 s→11.05 s、83 预览逐字节相同；`LED_K`/`COMP` 的 expanded 判据**未达标**（原因见 evidence §4） |
| 201G | 反激整页 0 候选的两个真因（**诊断单**） | **543H已核销**：当前五岛规格1候选，13条软披露与SEC_12V 30单位旗位有5条回归；same-column仍是披露项，非关系全满足 | tasks/201g_flyback_zero_candidate.md；tests/test_543h_201g_islands.py；`.tmp_543h_201g/` |

## 500+

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| 515A | v0.5.15 绘制引擎修洞（缝1/缝2） | **543H已核销**：6项原有防回归；旗位预留全集与器件页框归属两项修复，主代理21+20及变异通过 | tasks/515a_draw_holes.md；tests/test_515a_draw_holes.py；`.tmp_543h_515a/` |
| 515B | 发版前挖洞修复（S3#1–7 + S4#1–5） | 已落（`337f742`） | outputs/515b/evidence.md |
| 516 | 审查反馈（岳真机实测 A/B/C 级） | 已落（`6ef9ded`） | tasks/516_review_feedback.md |
| 519 | 异网 pin 尖间距：布局把两个网的针尖叠在同一点（修短路，12 对 → 0） | 已落（`1453ac7`） | 本批证据在 PROGRESS |
| 520 | L2a 批量寻址 `parts hunt`：C 号 → detail API → PDF → 提取 → candidate 落架 | 已落（随 v0.5.16/v0.5.17） | docs/parts.md §Bulk addressing |
| 551A | 分轮失败报告（`failures` 不再只保第一条） | 已落（`f56dced`） | outputs/algo_eval/（子代理 393） |
| 551B | L0 榨干归档元数据：被动件参数三路交叉（元数据 / 板上值 / MPN 值码） | 已落（`c51e3e8`） | docs/roadmap.md §7 |
| 551C | L2 datasheet 搜索：子代理并行（≤5 并发 / 每批 3–5 颗）、PDF 不进主上下文、三档可信度 | 第一段已落（520）；**三档可信度已落（522）** | docs/roadmap.md §7 |
| 521 | 提取面：**不做「扩正则」**——AI 读 `.txt` 写 facts，工具当收件闸（六道校验，最硬一条是引文逐字） | 已落（随 v0.5.16/v0.5.17） | tasks/521_ai_facts.md；docs/parts.md §Stage three |
| 522 | `facts_verified` 布尔 → `facts_trust` 三档（`candidate` / `machine_verified` / `verified`）；计算类规则吃机器核验，结论类仍要人工；finding 统一标注「未人工确认」；verdict 不涂绿 | 已落（`05b0302`；follow-up `f2bc7d2` 修层边界+重钉指纹） | tasks/522_facts_trust.md；tests/test_522_facts_trust.py；docs/parts.md §The gate |
| 523 | `category` 的授予路径：`--apply-facts` 只写 facts 不写分类，机器核验的件仍判不了（报告已如实点出两条待办） | 已落（527D，v0.5.18）：`parts classify` + `category_trust`，两道闸都问分类自己的档位 | 522 真板三读数的已知边界；tasks/527_pre060_loose_ends.md §527D |
| 527 | **v0.6.0 之前必须收口的尾巴**（527A `IntentSource` 转发三小节 / 527B connector 页型守卫 `/` 信封文档 / 527C 189A2 分类裁定 / 527D = 523 / 527E 文档收口） | 已落（v0.5.18 内测） | tasks/527_pre060_loose_ends.md |
| 527D2 | `parts classify` 的证据**不落货架**（`machine_verified` 的分类事后无法追溯出处，与 521 口径不一致）；冻结态下内置架条目改不了的提示也没有 | 规划 | tasks/527_pre060_loose_ends.md §527D「已知边界」 |
| 527D3 | **`entry.category` 的直读点**（`rules/pcb/mcureset`/`mcusupply`/`crystal`/`regulator`/`fbplacement`/`foc`/`focground`、`rules/params`/`paramspec`/`decap`/`archclosure`/`railratings`、`core/architecture`/`power_domains`）绕过 `shelf_declaration`，机器档分类仍能驱动结论规则 | **已落**（2026-10-19，工作树待发） | `partkind.declared_category` + `partkind.category_verdict`（ACCEPTED/GATED/ABSENT）+ `facts.category_gate_finding`；17 个读点逐条判档；证据 `outputs/527d3/evidence.md`；指纹 `b05d3384` / `674e07e1` |
| 528 | **0.6.0 门槛重写 + 四条裁决落地**（R4-C `update-connector --no-reload`；191D 数值不动；绘图线做硬门槛；527D2/D3 升为 0.6.0 阻塞项） | 已落 | tasks/528_060_gate.md |
| 529 | 191D 的**分类空白带**（`HF ≤ 1µF` 与 `bulk ≥ 10µF` 之间的 2.2µF/4.7µF 落 unknown → 假 WARN；补档后撤销 191D 的「输入侧无候选才 WARN」收窄） | 工作树（2026-11-06 完成，未提交；mid 档补齐，全 bulk 输入档保留 INFO 特例） | tasks/529_decap_mid_band.md；tasks/528_060_gate.md §4 |
| 528A | `bridge update-connector --no-reload`：写记录不 reload，点一次扩展菜单生效（R4 实验④的产物） | 已落（`6a563e3`） | tasks/528_060_gate.md §1；tests/test_528a_no_reload.py |
| 530A | **岛页旗标**：`IslandBlock.power_symbols`（加性）+ 跨岛地/电源一律旗标（S-16），旗标进 `bbox`；真机 10 旗标落 `test` 新页，连通 44 脚 0 失配。设计见 `evidence/523/DESIGN.md` | 工作树 | evidence/530a/（报告 + probes + raw + 落图 PNG/SVG） |
| 530B | **岛内布局核心**：主器件居中（S-03）+ 两脚件贴它服务的引脚（S-04）+ 去耦贴供电脚 ≤30（S-05）+ 同规格成排（S-06）；单岛路径几何逐字节不变 | 工作树 | evidence/530b/ |
| 530C | **岛内连线修订**：`_route` 加 `bends` / `true_crossings` 两键与「压外来针尖 / 落在外来导体上」两档过滤（S-09/S-11）；导线网名清空档实测硬违反 8→0 并查出开关 | 工作树 | evidence/530c/ |
| 530D | **命名分量化**（S-14：一条网每个连通分量恰好一个名）+ **落图不印导线网名**（岳裁定 A，`label_wire_indices`）+ 连通回验改**分区核对**；真机 16 条 spec 网 / 44 脚 / 0 失配；闸 8→1（残余是 `LED_K` 标签自己的行压 `R7`） | 工作树 | evidence/530d/ |
| 530E | `draw islands propose`（几何聚类只产出**待写的文档**）与 `draw islands apply`（六道闸 + §5.6 四级保守回退 + 件守恒）；离线两条命令，不碰编辑器 | 工作树 | evidence/530e/ |
| 530F | **多岛总验收**：① 闸降级口径落地——电学类硬拒，被容忍的**主机自印行**每页有上限且**逐条点名**（`ISLAND_GATE_TOLERATED_LIMITS`）；② 5 条老红销账（201b/551a 换夹具、113/119 改账簿、145a 改账簿）后全量 0 红；③ `LayoutIsland.name`（加性）+ `apply` 写入 + 岛页 notes 报名字；④ 真机落图终验：`draw compile` ok=True（1 条被容忍且点名）→ 落 `test` 新页 → 连通 0 失配 / 12 根带名导线=标签 / 10 旗标 / 标题栏零相交 → PNG + plan SVG → 删页存盘 | 工作树 | evidence/530f/（报告 + probes + raw + 落图 PNG/SVG） |
| 530G | **标题栏 keepout 进岛打包**（S-01）：矩形是**图页符号自己的 `TABLE`**（700×180，锚在角上、不随图幅缩放，`core.pageframe`）+ 下方留白 15%；真反激岛页对真矩形零相交；无 page_box 的岛页摘要仍冻结 | 工作树 | evidence/530g/ |
| 534 | **CH343 USB 转 UART 小板**：CH343G + Type-C 16P + 2×5P 排针，绘图线第一次全新设计 | **示例已入库 `a8613c5`（四岛版落 `test Board2 P3`）；交付由 534A/534B 收口**：独立 5 岛 spec；**V4 `/test V4` Board2 P2 六岛页全链通过**，V3 P4 与旧 V4 P2 为历史落图 | tasks/534_ch343_uart.md；tasks/534a_ch343_finish.md；tasks/534b_v4_layout.md；evidence/534b/report.md |
| 534A | **CH343 交付收口**：拆岛降低 `usb_c` 线团、三关全过、lint/连通/视觉证据 | **历史五岛页**：`40091c5d26a5db27`（`test V4` P2）；lint 0E/2W；17 网/58 脚/3 NC PASS；已被 534B 六岛页取代，不再作为交付页 | tasks/534a_ch343_finish.md；evidence/534a_v4/report.md |
| 534B | **CH343 V4 布局重做**：从六岛实验页（岳验收 20/100）转成 `attach` 去耦行 + `partTexts` + 地网分簇 | **已落 Board1 P13 `9e6240c6c29a8642`**（唯一原理图页；旧 P2/P3/P4/P5…P12 全部删除）：11 器件 / 54 wire / 18 flag；`draw lint` 0E/1W；宿主 DRC 0E/5W；逐脚 55/55。commit `263929e`。左列标签、去耦行间距、USB回环与D±背对背已由后续543H–M在P38收口；当前页见543行 | tasks/534b_v4_layout.md；evidence/534h/、evidence/534i/ |
| 533 | **岛页落图强制保护**（补 530G 的缺口：`--page-box` 是可选的，不带就没有 keepout → 530F 偏离 4 与 532 页 A 两次落进标题栏）：① 真机探明页面图幅**读得出来**——`sys.get_document_source` 的记录流里图纸符号自己带 `Width/Height/Blade Width/Title Block Position`（`document.current` 的 `schematicPage` 盒是 `{}`，读不出），接进 `parsers.schematic.sheet_attrs_from_text` → `pageframe.title_block_from_sheet_attrs`；② `draw plan` 绑活页 + 多岛时**自动**读图幅推 page_box+keepouts，读不到又没给 `--page-box` 则 exit 5；③ `draw apply` 核对 plan 自己记的 keep-out（`keep_out_note`）与目标页图幅，没记/对不上/读不到则 exit 5，**绝不静默落进标题栏**；④ 真机回归：新建 test 页自动读图幅 → 落图 → 标题栏矩形内 **0** 图元（同口径 532 页 A 仍 32）→ 连通 0 失配 → 删页存盘 | 工作树 | evidence/533/（报告 + probes + raw + 落图 PNG/SVG） |
| 536 | 岛群→子岛：schema、plan 身份与 hard 校验（不含装配/多群页级） | 已提交 `0f638de`（含在 0.5.22 历史） | tasks/536_archipelago_schema.md；tests/test_536_archipelago_schema.py；tests/test_archipelago_contract.py |
| 537 | 审查流程环境/证据/权限/交付硬闸，含已复现的采样值输入与 Windows 编码缺口 | 已提交 `0f638de`（含在 0.5.22 历史） | tasks/537_review_workflow_gates.md；Python 7650 passed；connector 536 passed；dsh-plugin 113 passed/1 skipped |
| 538 | archipelago 独立子岛编译与局部回滚（不含组装配/页级 pack/整页交付） | 已提交 `0f638de`（含在 0.5.22 历史） | tasks/538_island_compile.md；Python 7708 passed；connector 536 passed；dsh-plugin 113 passed/1 skipped |
| 539 | 537/538 对抗审查、真机只读验收与交付证据修复（F1–F9） | 已提交 `0f638de`（含在 0.5.22 历史） | tasks/539_adversarial_real_acceptance.md；真机 incomplete/partial 如实交付；最终 Python 7731 / connector 536 / DSH 113+1 |
| 540 | 0.6.0 前工作区整理、审查/绘制解耦、Rust 迁移平台准备；不改业务算法、不批量翻译 | 已落（A/B/C + 对抗修复 + 只读真机追加验收；最终候选 8132 passed / 94 skipped / 5 xfailed） | tasks/540_pre060_platform.md；tasks/540b_review_draw_decoupling.md；tasks/540c_rust_platform.md；**evidence/540/candidate-regression.md**；outputs/review/540/ |
| 541 | **审查分阶段交付与可中断流程**：initial/partial 检查点、冻结输入、同基准复读、中止只读已有产物出 partial；运行时闸 R1 RunManifest、R2 `--strict` 重算 guard、R4 `--strict-partial`（显式 opt-in）；R3/I/R4 见下 | 纪律层及 R1/R2/R4 strict 已随 `cdff88b` 落地；R3/I/R4 工作树实现，隔离真实 DSH 已验，桌面未部署 | docs/review-sop.md §3.0a；tasks/review-stage-runtime-gates.md；tasks/541_offline_runtime_gates.md；tests/test_review_stage_delivery.py、test_541_run_manifest.py、test_541_strict_reuse.py、test_541_partial_categories.py |
| 541R3 | **DSH 检查点与预算 pre-execute**：显式 out、receipt+callId+stage 配对、跨目录欠账拒绝、30 分钟/60 model steps；新收据开新预算段，read/finalize/doctor 可收尾且不取消已派发命令 | **工作树实现与隔离实载（2026-11-16）**：DSH 169 passed/1 skipped；文件收据不解锁、initial/partial 解锁、跨目录欠账均实跑；桌面 profile 未部署 | tasks/541r3_dsh_stage_gate.md；dsh-plugin/src/review-stage-gate.ts；dsh-plugin/tests/review-stage-gate.spec.ts；.tmp_541_live/session-4-events.jsonl |
| 541I | **公开接口 allowlist 与 tool-gap**：受管工具固定 argv、review_read 六 section enum；bridge 复用 protocol 唯一目录的 `--read-only`，非 read/未知动作在 daemon 前拒绝并附 tool-gap，不复制第二份动作名单 | **工作树实现与独立复核完成**：Python 目录闸 36 passed；DSH 联合 169/1；真实 DSH tool-gap + READ_ONLY_VIOLATION 已验；任意宿主 Read/Grep/Bash 私有解析仍不覆盖，桌面未部署 | tasks/541i_public_interface_allowlist.md；dsh-plugin/src/shared-tools.ts；dsh-plugin/tests/tools.spec.ts；.tmp_541_live/session-3-events.jsonl |
| 541R4 | **DSH error `tool/result` 记账**：真实 DSH 对被 pre-execute 拒绝的调用也写 error result；只清 pending 并推进 step，不增加 diveCount/检查点，exit 1/3 正常返回与缺 isError 旧日志不变 | **工作树实现与隔离实载（2026-11-16）**：主代理变异 3 failed/22 passed 后恢复 25 passed；同一 Session 拒绝文案由错误的 2 修为 1，initial/partial 均放行；桌面未部署 | tasks/541r4_dsh_error_result_fold.md；dsh-plugin/src/review-stage-gate.ts；tests/review-stage-gate.spec.ts；.tmp_541r4/；.tmp_541_live/session-4-events.jsonl |
| 087E | **#87⑤ `sch.readback` 可选 value/MPN**：`OtherProperty.Value` 与 ManufacturerId 优先/OtherProperty 回退，附 valueSource/mpnSource；空白为 null、getter 失败计 unreadable，pcb 行和 fields 折叠不变；旧 connector 缺键仍走归档 | **已落 `3d4a0d5`（origin/main）；test V4 在线验收完成（2026-11-16），未发布**：主代理 node 22、Python 41+13+60、connector 809；两类变异先红后恢复；P43 三器件 readback 与公开 ATTR 双源一致，11 netflag 为 null；V3/CBB/多板未覆盖 | tasks/087e_readback_value_mpn.md；connector/src/actions.ts；connector/tests/readback-component-value.test.mjs；.tmp_087f3/p43-readback-new.json；.tmp_087f3/p43-document-source-new.json |
| 087F1/F2 | **#87② PCB viewport 与证据能力闸**：确证 PCB 后 activate/re-read + zoom + viewport PNG，channel/evidenceGrade 明示；`capabilities.pcbRenderViewport` 让旧 connector 零 render，新能力才接 liveevidence；document render 不冒充 viewport | **已落 `3d4a0d5`（origin/main）；PCB viewport 在线验收完成（2026-11-16），未发布**：F1 74、F2 Python 242、connector 809；独立变异均先红后恢复；直接 render 两板目检、SVG 拒绝，review-evidence exit0/capture.ok=true/pcbImage ok 三板/livePcb ok/焦点恢复；V3/生产非空板未覆盖 | tasks/087f_pcb_render.md；tasks/087f1_pcb_viewport_render.md；tasks/087f2_pcb_evidence_integration.md；tasks/087f3_pcb_visual_docs_live.md；outputs/review/087f3/ |
| 542 | **原理图绘制 3.0**：drawing-line 集成、反激整页三关、四缝挖洞修复、RC 冻结与 V4 交接；CH343 示例 | **P0 完成并纳入 0.6.0**：P4 三关、岳人眼与重开 `saved_verified` 全过 | tasks/542_schematic_3_0_nov01.md；evidence/542/final-p4.md；evidence/201h/live/ |
| 543 | **拓扑角色驱动的构造式布局**：去耦服务关系、文字/旗标/通道硬预留、成对信号与同拓扑自动基准；**agent 语义分岛，解释器负责几何**；自动、参考重放和 agent 微调分开验收 | **CH343 P38 与CH340 P39均过三关**：P38=`0ec4dc022ef38563` 已关闭重开`saved_verified`；P39=`62e4828acc56a307` 为第二拓扑，12器件/36计划导线/17旗、lint 0E/0W/0I、独立逐脚45/45+15NC=60/60、宿主视觉通过。543G补齐非去耦信号支路、完整flow阅读列、branchOrder与振荡bay；无参考坐标。P39持久化未重开验证；最终全量9962 passed/25 skipped/14 failed（12条外部货架漂移+2条环境红，本批6条回归已修） | tasks/543_semantic_layout.md；evidence/543g/、evidence/543n/；543K/L已随`924a180`提交 |
| 544 | **checkup / arch 写盘失败边界**：目录不可写、`--out` 为普通文件、`arch --out` 为目录或骨架写不进去，均 exit 2 + 人话、无 traceback；部分产物已落盘时如实报未完整交付 | **已落**：8 条专项测试，主代理含邻域 213 passed；其它命令写盘合同不改，真实 ACL 只用 monkeypatch 等效分支覆盖 | tasks/544_checkup_output_errors.md；tests/test_544_output_errors.py；.tmp_544/ |
| 544P | **DSH 命令行凭据打码**：`commandLine` 在正常返回与 spawn 异常进入模型前统一过 `redactSecrets`，实际 spawn argv 不变 | **已落**：新增 2 回归；DSH 129 passed / 1 skipped + typecheck/build；原 T-E07 rawOccurrences=0、maskedOccurrences=2 | dsh-plugin/src/cli.ts；dsh-plugin/tests/cli.spec.ts；.tmp_test_run/T-E07/ |
| 545 | **checkup 同目录 OS 互斥与串行重跑提示**：并发后到者在模型/daemon/报告前 exit 2，锁不可用也失败关闭；崩溃由内核释放，串行续审保留并打印 rerun | **已落**：13 条专项含真实跨进程/崩溃释放；主代理含 544 与邻域 226 passed；POSIX 分支未实测 | tasks/545_checkup_output_lock.md；tests/test_545_checkup_output_lock.py；.tmp_545/ |
| 546 | **daemon / connector 同系列版本兼容**：只要求 major.minor 同步，补丁号独立；同系列双向 compatible，新动作按能力探测；0.6.1 daemon 可与 0.6.0 connector 做既有动作 | 工作树（2026-11-06 完成）；聚焦 457 passed / 3 skipped + 桥邻域 153 passed，变异已恢复；**已随 0.6.1 正式版发布（`9ffeb3b`）**；真实编辑器内 0.6.1 daemon + 0.6.0 connector 混跑仍未做真机验收 | tasks/546_version_series.md；tests/test_doctor.py、test_537c_environment.py、test_069c_guided_doctor.py |
| 547 | **SmartMedicineBox 固件约束逻辑原理图实测**：30 件 / 31 网 / 5 NC / 8 岛；来源与假设分账，agent 分岛、解释器几何 | **自动整页仍未通过；547S 已通过**：共享网三档合同统一，主代理 87 passed / 1 strict xfailed + 独立变异通过；四键已锚各自 KEY。547D 暂停于 auto 的 LED2/LCD_SDA 标签走廊。**547F 命名脚/编号同脚生产修复已验收但未提交**：仅聚焦 197 passed / 1 strict xfailed + 独立变异，真实 MCU v5 出 draw-module/65 岛/14 件，不冒充自动整页 | tasks/547_smart_medicine_box.md；evidence/547/；tests/test_547_shared_branch_nets.py、test_547_repeated_shunts.py、test_547_named_pin_plan.py |
| 547G | **自动 / agent-adjusted 双轨与辅助整页**：agent 局部几何计划复用现有 LayoutPlan/ChangePlan 与确定性校验，不互记自动成果 | **G1–G3 完成、G4 部分完成、当前暂停**：30件/31网/5NC/8岛辅助页过离线双层闸+独立逐脚/NC+逐岛视觉；主代理 lint 0E/0W/13I、宿主网表 30/30+31/31+5/5、0短路；DRC 0 error/200 warn `passed=false`（非通过）；持久化仅 `saved_unverified`，待岳手动关闭重开 test V4 + 完整四线/复验。辅助成果不关闭 547D/E，不是自动整页、不可投板 | tasks/547_smart_medicine_box.md §547G；docs/draw.md；evidence/547/g4/ |
| 548 | **自动绘制能力阶梯**：N≥3 支路与标签走廊、显式二件串联、扰动/多岛组合、547 自动整页及真机闭环 | **A 完整 N≥3 面板支路出口通过（限已测电路族，A-R 补齐灯/蜂鸣器）、B1/B2 完成、B3 正例与不可落座负例通过且禁止静默回退已落地（checker 六点未做）、C 部分通过、C2 前提被证伪、C3 的 ②③④ 已落、C4 的 B1 落、B2 已由 C6 关闭而 B3 未落、R 只补测试与文档（2026-11-08）**：548A 冻结夹具与失败证书（`repro.py` 从冻结夹具回读，不随测试漂移），并查出 547D 夹具**缺 `PC0` 脚**（`BUZZ` 声明的 `U1.PC0` 不在内联 `MCU32` 里，真实 547A 库有）——已按真实库左侧补回，电路/网表/断言不动；联合几何实测杠杆＝**支路体体位**（`probe_pose.py` 可 `ok=True` 且四键各成节点），窄门尝试（坐标判据）曾让 547A `--runxfail` 见绿并出现 strict XPASS，但同时把飞反激页面 5 条改红（gate 开 5 failed/69 passed ↔ gate 关 74 passed），已整体回退、xfail 恢复。2026-11-08 补 G9「同宿主同回流支路组（同宿主、同 other 网、两脚件、组 ≥3）」后：547A 命中 8/9，`--runxfail` 2 passed、出现 `[XPASS(strict)]` 后摘标（断言未动）2 passed；4 负控（`201b`×2、`119`、`120`、`534`）gate 开/关均 **74 passed / 2 skipped**。**548A 完整 N≥3 面板支路出口通过（限已测电路族；A-R 补齐灯/蜂鸣器独立断言）；仍不记自动整页**（未跑真机、未落画布）。548B 串联语义不属这批；**548B 语义合同已获岳全部按推荐并实施完毕（2026-11-08）——B1 数据合同、B2 跨文档校验、B3 串联几何与独立 checker，状态见 §13–§15，证据 `evidence/548B/`、`evidence/548B1/`、`evidence/548B2/`、`evidence/548B3/`**；**548C 扰动与组合部分通过（2026-11-08）：A/C/D 8/11 过，B 0/3（长文本过拟合），E 0/2（GND 分区未打通），证据 `evidence/548C/`**；**548C2 批次前提被证伪**（E 的拒因与岛数无关——547A 自己的 mcu 在页面预算 radius=100 下同样 4 节点；生产代码零改动）；**548C3 的 ②③④ 已落**（成员名过 `_profile_pin_ruler` 解析成脚号、页 label 改画自有水平承载杆、④ strict xfail 钉覆盖洞；只改 `pagecompiler.py`，① 已裁禁标签旗入库、C7 三次未通过）；**548C4 的 B1 落、B2/B3 未落**（只改 `drawcompiler.py`，闸点名的 `texts × labels` 相撞才补墙重建 ≤4 轮、无碰撞 0 轮；B2 节距、B3 3V3 陈述未落）；**548R 无生产改动**：聚焦 85 passed / 2 skipped / 1 xfailed，C3 `preferred` 变异 1 failed/4 passed/1 xfailed、C4 `TEXT_LABEL_REPAIR_ROUNDS=0` 变异 3 failed/1 passed，恢复哈希 `975e6b1c…`/`9c4e5264…`。未跑真机、未落画布、不记自动整页；548R完整四线已执行：pytest **10022 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**，16条均非548R新红（12条既有货架/分类漂移、2条既有115/116、2条Windows环境）；connector/DSH/Rust通过，不称全绿。**548C5 B2未通过，生产已还原**：单列分支统一加距与逐件外推均撞二维 `near_limit=300`，不是所有布局无解；主代理聚焦 **87 passed / 2 skipped / 2 xfailed**，完整 pytest **10024 passed / 25 skipped / 2 xfailed / 16 failed / 1 warning、0 errors**，失败节点与548R相同、无本批新增；注入二维座位的可行性探针经主代理复核为2候选/hard0/26网，非自动生成能力。**548C6 已把闭式生成落入生产并通过离线三关**：B2自动1候选 `814ed66f…`、hard0、26网、0短路、全文完整；主代理聚焦120 passed/2 skipped/1 xfailed、四负控74/2、CH34 pinned不变、两项变异恢复及最终视觉通过。**548C6R 已补绕针后leg+tail最终复核**：跨网针残留整组回退，C6增至13 passed，主代理聚焦121 passed/2 skipped/1 xfailed，最终复核变异恢复；最终全量10038/16与548R及第一轮均无新增红。**548C7/C7A/C7B 三次旗标路线未通过、生产零改动**，聚簇与预留/布线契约另批。**548B1 数据合同已落**：41 passed、主代理聚焦369/2、旧摘要与CH34 pinned不变、两项变异恢复；548B2 跨文档校验（本批不做几何）与 548B3 串联几何均已通过各自离线范围（B1 完整 pytest 10086/25/1/16、B2 10112/25/1/16，16 failed 均既有；B3 最终 16 failed/10126 passed、0 errors（`full-pytest-final.log`，added=[]、removed=[]，16条均既有）；第一轮 18/10124 与 520b2 两条新红→21 passed 记录保留）。 | tasks/548_drawing_capability_ladder.md §5–§18；evidence/548A/、548B/、548C/、548C2/、548C3/、548C4/、548R/、548C5/、548C6/、548C6R/、548C7/、548C7A/、548C7B/、548B1/、548B2/、548B3/；tests/test_547_repeated_shunts.py、test_548c3_page_port_members.py、test_548c4_text_label_repair.py、test_548c5_text_pitch.py、test_548c6_two_dimensional_seats.py、test_548b_series_branches.py、test_548b_series_validation.py、test_548b_series_geometry.py |
| 549 | **首次配对显式授权**：取消"Origin + TOFU 即可写配对"；CLI `bridge pair <CODE>` 用 CLI token 调 daemon-owned `pair.authorize`，daemon 内存单槽 5 分钟 grant，编号 8 位 Crockford base32 公开可显示、token 永不显示 | **工作树实现，未提交、未发布、未做真机**：未认证的任何 Origin（`pro.lceda.cn` / `https://client` / 无 Origin）都不能首配或换配，有效旧配对任意 Origin 可重连；旧无编号 Connector 首配报 `code-missing` 要求升级；错码不销毁 grant（红队 2026-11-10 推翻任务书旧的"10 次作废"），失败次数只进服务端审计；未认证 detail 仅 `pairCodeRequired`+`reason`；严格非法码 `BAD_REQUEST` 且不覆盖有效 grant；活动窗口不许顶掉；记录写盘用同目录临时文件 + `os.replace`，成功后才消费 grant；hello `data.pairCodeUsed` 只在真写了记录时 true，Connector 此时才轮换公开编号；Web Crypto only，无 `Math.random`、零/恒定随机失败关闭；编号独立键、重连稳定、re-pair 换 token 和编号。读数：**已随 0.6.1 正式版发布（tag/Release `targetCommitish=9ffeb3b`）；本地实现、离线验收及 4.1.93 真机/回滚验收完成；4.1.71 仍只有模拟证据**。**真机（EDA 4.1.93 `test V4`，独立 BOARDWISE_HOME）**：新 Connector `--no-reload` 写入后经宿主菜单激活，首次 `bridge pair` 成功（审计 `authorizedBy=pair.authorize`，编号只留掩码），`sys.probe`（报 4.1.93）/`doc.list` 通过，`checkup` 得 **77 components / 225 nets**（exit 1 是工程自身 85 项 ERROR，`completion=incomplete`）；隔离 daemon 重启后未再授权、旧 token 自动重连且 `doc.list` 成功（审计 `pair-authorize=1 / pairing=1 / re-pairing=0`）；再用原 0.6.0 bundle `--no-reload` 回滚，最终 Connector **0.6.0** / daemon **0.6.1** / 两窗口 connected、paired fingerprint 不变，源 package/extension 元数据逐字节恢复。主代理 Python 聚焦 **455 passed / 3 skipped**、Connector **608 passed** + typecheck、DSH **137 passed / 1 skipped** + typecheck/build、Rust **111 passed / 4 ignored**、CLI 合同一致；**全量 Python 一轮 10611 passed / 25 skipped / 1 xfailed / 23 failed / 5 errors（27:15），不是全绿**：两条 `test_537a_daemon_write_policy`（549 新动作未登记非 design-write 例外，`pair.authorize` 已补为第四个 `design_write=False` 例外、`risk=write` 不变）由聚焦 **126 passed** 关闭，4 处 549 测试审计写仓库根已改 `tmp_path`，其余为既有货架数据、绘制线在途与已知 MSYS 环境错误，未跑第二轮。红队两轮 7 条 + 3 条非阻断项已修，无已知阻断项。4.1.71 无真机（只有模拟 Origin 证据），新版 daemon 与 Connector 必须同步部署；未做提交/推送/版本 bump/发布/生产升级、未做整板验收 | tasks/549_pairing_authorization.md；outputs/review/549_real/ACCEPTANCE.md；outputs/review/549_real/checkup/；src/boardwise/bridge/{daemon.py,protocol.py}；src/boardwise/cli.py；src/boardwise/commands/shared.py；connector/src/{random,config,transport,index}.ts；tests/test_549_pairing_authorization.py、test_bridge.py、test_bridge_cli.py、test_537a_daemon_write_policy.py；connector/tests/pairing-code.test.mjs、config.test.mjs |
| 550B | **在线只读 PCB 实例探针**：`sys.probe.instances` 封闭调用 connected/entireTrack/adjacent；精确 PCB 页守卫、只回 ID；基类 pad 缺方法时有界 ComponentPad 回退 | **已本地提交 `9f73ede`，未推送；EDA 4.1.100 真机验收完成（2026-11-18）**：line/arc/via 方法实测可用，includeVias 差分成立；ComponentPad 回退 55 组件唯一匹配、零读错误，true/false 各 2 条走线。Connector 全量 846 passed + typecheck，Python 合同/政策 113 passed；主代理变异先红后恢复。V3 未验，不宣称 live net-path，未推送、未发布 | tasks/550b_live_primitive_probe.md；connector/src/actions.ts；connector/tests/pcb-instance-probe.test.mjs；.tmp_550_live/ |
| 552 | **多单元器件身份与真实网表**：按 `PIN.partId` 拆单元；同板同位号仅在相同非空 Unique ID/Device 且不同 partId 时合并，冲突与复制件保留重号 | **已本地提交 `14e8f39`，未推送**：既有归档四个双单元器件不再误报；宿主网表 4 件 / 32 脚成员集合全对拍通过；17 条专项含 NC/真重号负对照，主代理变异先红后恢复。DSH 实际 CLI 同档复跑 0 ERROR、0 位号 finding。未跑全量 | tasks/552_multi_unit_designators.md；tests/test_552_multi_unit_designators.py；evidence/552/ |
| 553 | **跨板共用位号不再报 ERROR**：保留跨板事实与项目级歧义，只取消缺陷判决；同板同页/跨页重号不变 | **已本地提交 `14e8f39`，未推送**：双板 18 个跨板名由 18 ERROR 降为 0，同板负对照仍 ERROR；7 条专项，主代理变异先红后恢复。未跑全量 | tasks/553_cross_board_designators.md；tests/test_553_cross_board_designators.py；evidence/553/ |
| 554 | **552/553 派生基线与差分合同集成**：签名评审集不改，报告/041/规则指纹按真实语义同步 | **已本地提交 `14e8f39`，未推送**：A 域 80 passed、B 域 188 passed；最终综合 552 passed，另有 127 项合同/卫生通过；差分 `cases.json` 不变。综合命令另暴露 4 条绘制线 CLI 合同漂移，layer 另有 1 条既有跨层红，均未越线处理；不称全量全绿 | tasks/554_designator_integration.md；evidence/554/；contracts/differential/ |
| 555 | **批量手册链 live/DSH 集成**：`parts hunt --live`、按 checkup `needs_datasheet` 精确过滤、跨板同位号按真实身份寻址、候选 sidecar 身份后缀、DSH `boardwise_parts_hunt` | **已本地提交 `14e8f39`，未推送；真实试点完成**：18 个身份行；4 份 claims 过生产闸、0 拒绝，其中 3 颗转为机器核验待签核，另 1 颗原已 verified。真缺资料桶 20→17，机器待签 0→3；needs_datasheet 仍 15、verdict 仍 incomplete，不宣称全部清闸。Python 218 passed、DSH 207/1、真实适配层零外呼冒烟通过；无全局货架/真实设计写入。U8 身份、EST026 图像文字层、4 个机械件与部分连接器仍需人工；CLI 合同快照已由 556 生成同步，559 新增命令的合同由 560 再核 | tasks/555_datasheet_hunt_integration.md；evidence/555/；tests/test_555_parts_hunt_live.py；dsh-plugin/src/parts-hunt.ts |
| 556 | **CLI 合同与 `_page_y` 跨层集成**：`parsers.schematic.page_y` 公有化（保留 `_page_y` 兼容别名），`engines/v4facts.py` 只消费公有入口；`tools/cli_contract.py --write` 从真实 parser 一次生成，把 hunt/draw/bridge 三类既有漂移同批收口 | **已本地提交 `0ac8973`，未推送**：父验两次独立变异先红后 cp+SHA 恢复——v4facts 回退私有 `_page_y` → 1 failed/8 passed，去掉 `page_y` 负号 → 4 failed/37 passed；恢复后 50 passed in 15.23s。540c/layer/owner/v4_facts/agentadjusted 聚焦绿 | tasks/556_shared_cli_layer_integration.md；evidence/556/；.tmp_556/ |
| 557 | **审查线台账提交状态校正**：550B/552–555/087E-F 的“工作树未提交”改按真实归属；handoff 顶部加当前路由 | **已本地提交 `0ac8973`，未推送**：只改文档；文档/工作区测试 67 passed（557 读数）。558 开始时那两条 `owner` 红来自他批新增 `core/connection.py` 未登记 157→159，与本批无关，559 已同步 | tasks/557_review_ledger_status.md |
| 558 | **手册异常件义务分类**：四类义务（ic-facts/connector-pinout/identity-unresolved/no-ic-facts）+ 机械件三通道 `ok:null/applicable:false` + 连接器 `pinout/引脚定义/脚位图`；机械件退出 hunt 但仍留闸 | **已本地提交 `0ac8973`，未推送**：真实重算 unreviewed **23→23**、needs_datasheet **15→11**、机器待签 3 与 `verdict=incomplete` 不变；父验 135 passed、变异 A 4 红 / B 2 红，恢复 SHA `2e2b228f…`。EST026 三行本批仍 ic-facts（`partkind` 禁触），交 558B。三份机器档已由岳签核为 verified | tasks/558_datasheet_obligations.md；evidence/558/ |
| 558B | **EST026 精确族词判型**：`partkind` 精确族词后 EST026 三行转 `connector-pinout`；机械 marked seed 仍收集、过滤下沉到 facts 触发循环 | **已本地提交 `0ac8973`，未推送**：父移除该族词 → **3 failed**，cp+SHA 恢复后 EST026 三行回到 connector-pinout；聚焦 5 文件 135 passed、修复后子集复跑 109 passed、真实重算 needs 15→11 不变 | tasks/558b_est026_part_kind.md；evidence/558/558b-marked-seed-fix.md |
| 559 | **在线 PCB 连通证据（550B → typed tool）**：纯函数 `core.connection.project_connection`（`boardwise.pcbConnection/1`，无 path/hop）+ `pcb connection` CLI + connector `pcb.connection_probe` 只读 action | **已本地提交 `0ac8973`，未推送**：父验 268 Python + 43 Node/typecheck 全绿、两有效变异先红后 cp+SHA 恢复（类型闸 2 红、缺口闸 9 红）；真实**预验**用已激活 550B + 同会话归档身份，正反 verdict 与离线 550 一致（CONNECTED / NOT_PROVEN），但原生 action 在旧 daemon 上报 `unknown action 'pcb.connection_probe'`、exit 3、stdout 空——**当时未热更、未部署**（历史保留）。**2026-11-20 原生激活已成立**：daemon 重启 + connector 写入 + 用户完整重启 EDA 后，新实例 `inst-015644463-2wuenu0j` 正例 CONNECTED（唯一 `direct-shared-track` `2988899bbc9547de`）/ 反例 NOT_PROVEN，unknown/errors 0，与离线 550 一致，`designWrites=0`；证据 `evidence/559/native-activation-success.json`，预验与正式激活分记 | tasks/559_live_pcb_connection.md；evidence/559/ |
| 559B | **在线连通收窄为 direct-only（实测否决 entireTrack）**：真实板上 6 个离线分离铜分量的网，`getEntireTrack(true)` 返回 76 ID 且 truncated，含其他分量 4 ID ⇒ 成员资格不能证明连通。删除两类 track 正证据与 connector 的 entireTrack 调用/`tracks[]`/总 ID 预算/`coverage.ids`；legacy 非空 `tracks[]` 只记 `entire-track-unsupported` 并压否定；`NOT_PROVEN` 语义重定为「direct 范围内无共享图元」 | **已本地提交 `0ac8973`，未推送**：保留 P2 三项披露修复（direct-non-proof-type / refusal 文案 / versions.missing·error）；新反例「from direct=t1、to direct=t2、from.tracks 含 t2」不得 CONNECTED，Connector happy path 断言 entireTrack 调用为零；`contracts/cli/v1.json` 官方重生成。真实预验仍为**预验**；原生 action 激活已于 2026-11-20 另行成立（见 559 行），本行不改 direct-only 范围 | tasks/559b_direct_only_connection.md；evidence/559/entire-track-rejection.json |
| 560 | **目标 1/2/4/5 总集成与文档收尾**：#87 改已落 `3d4a0d5`、550B/555 行尾与 direct/last-dot 说明校正、556–560 实况入账 | **已本地提交 `0ac8973`，未推送**：第三轮全量 **11 failed / 11921 passed / 26 skipped / 2 xfailed in 2593.86s**——二轮 9 处审查/shared 红（537A/540/038）已消失，剩余 11 处全为绘制线（116/548m/543h2/548c7×4/548d_wifi_ground/543h3b/draw_plain_carrier/548k）按绘制线归属披露，**不写全仓全绿、无第四次全量计划**；connector 864、DSH 207/1、Rust 177/4 ignored 为各线读数，合同父变异 2/4/3 红后 cp 恢复 119 passed。本轮不推送、不部署 DSH、不发布；native `pcb.connection_probe` 激活已于 2026-11-20 另行成立（`evidence/559/native-activation-success.json`），三份机器档已由岳签核为 verified | tasks/560_goal_integration.md；evidence/560/ |
| 561 | **DSH `boardwise_pcb_connection`**：parts hunt 后、draw 前注册第 14 个工具；只构造 `pcb connection` argv 并复用文本 transport，不重判 direct/verdict | **已随 `0b21342` 推送**：DSH **218 passed / 1 skipped** + typecheck/build，文档/同步 **58 passed**；父变异撤注册 13 failed/12 passed、argv 换端 4 failed/7 passed，均 cp+SHA 恢复并复绿。未部署/pack/发布；多跳合同另立 562 | tasks/561_dsh_pcb_connection.md；evidence/561/ |
| 562 | **在线多跳 PCB 铜路径**：独立 `pcb.path_probe` / `pcb path` / `boardwise.pcbLivePath/1`；Connector 收集证据、Python BFS；双向邻接 proof、固定预算、entireTrack 禁用 | **562A–D 已随 `bd5e8a7` 推送；多跳 DSH 不做**：主代理 52/376/85 passed、Connector 876 passed；真机 direct/多 Line+Via CONNECTED、分离负例 NOT_PROVEN、Pad↔Via INDETERMINATE，内部图元与离线一致；20 组跨层直接边=0，Arc 未启用。562 时全量 Python 35 failed/11997 passed/26 skipped/2 xfailed/3 errors 为当时混合树记录，不能代替 0.6.3 发布读数；0.6.3 另将 daemon path 预算修为 150 s | tasks/562_live_pcb_path_graph.md；tasks/562a_connector_path_probe.md；tasks/562b1_live_path_projection.md；tasks/562b2_live_path_cli.md；tasks/562c_live_path_live_acceptance.md；tasks/562d_live_path_hole_fixes.md；evidence/562a/、562b1/、562b2/、562c/、562d/ |
| 563 | **共享网表查询与可回验电路语义**：统一 drawlint/candidate 的 EasyEDA 读取；PinRef 以 source_id+pin_key 保留同名实例与同号脚；`boardwise.circuitSemantics/1` 投影原始事实、two_pin/parallel/series 与 unknowns，series 含端网，闭环和 unproven 不误产串联；类 C 输出与整体回验 | **563A/B 聚焦验收完成**：246 passed；主代理四项变异分别 5/1/5/1 红后 cp+SHA 恢复。`f508328` 已含主体，最终闭环修复、测试与文档仍在工作树，未推送。无新 CLI/DSH/真机/全量；器件功能语义、CBB 内部与跨板仍不开放 | tasks/563_netlist_semantics.md；docs/circuit-semantics.md；tests/test_563_netlist_view.py；tests/test_563_circuit_semantics.py |
| 600R | **不可达路由在 A* 前快速拒绝**（R=router，区别并行 600 owner 修复）：完整 cost field 不含 start 时，只在 start/goal 均在 bounds 且 start 非 wall 才等价提前 None；保留出界与墙起点反例 | **聚焦与探针验收完成，工作树未提交**：同一 panel 探针 501.31→85.61s，48 个 route 结果多重集一致；六条不可达调用约 402s→毫秒级。聚焦 119 passed，父级变异先红后 cp+SHA 恢复。未跑全量，收益不冒充全量读数 | tasks/600_router_unreachable_fast_refusal.md；tests/test_201f_admissible_heuristic.py；.tmp_perf_pytest/route-profile.json |
| 564 | **绘制验收链与 P1 闭环**：查明原会话自写放件/贴标签绕过生产链，修复电气硬闸、saved-page 标题栏双闸、空属性身份、0.01 量化回读和预览文字模型；原生逐脚、完整 lint、独立视觉和持久化四关 | **已本地提交 `f508328`，未推送**：P1 47 件/52 旗，171 连接+18 NC=189/189，GND 41/+3V3 27/+5V 7，lint 0E/1W/7I，独立视觉 ACCEPT，关闭重开 saved_verified（96 件/45 网/218 图元）。全量 12101 passed/18 failed：9 项 HEAD 基线失败、4 项合同和 4 项 owner 已修、1 项 POSIX；聚焦 84 passed，connector/DSH/Rust 通过。仅证明本页与当前输入，不宣称任意自动布局 | `.tmp_lock_p1/j7-final-candidate/live/delivery-summary.json`；`.tmp_lock_p1/j7-final-candidate/live/designators.json`；`.tmp_lock_p1/p1-final.png` |
| 565 | **绘制线挖洞第一批**：六缝只读审计，24 洞，覆盖 `28b9345..f508328` 的保存候选、计划/apply、页面锁、几何与文字 | **挖洞完成 + 2026-11-25 修复集成**：表内 23 条全部有结论——6 条由其它批已修（565a 3、565c 2、S6-H3 1，关单证据），17 条由 565b/d/e/f/g 修掉（语义投影 6、预览 3、声明闭合 2、CLI 合同 2、L11/L12 判据 4），岳复核的两条 PARTIAL（pin 行静默丢弃、前置 `--render` 被吞）已补；集成交叉 **465 passed**，父级独立变异 17 项先红后复原。**未跑全量、未提交、未推送**；565d 未做视觉验收 | tasks/565_draw_holes.md；outputs/hole565/TRIAGE.md；evidence/565/INTEGRATION.md；evidence/565b|d|e|f|g/PARENT-ACCEPTANCE.md |
| 566 | **绘制线挖洞第二批·已发布 delta**：566-A…D 审查 0.6.3 的空页复用、页面锁、旗座与桥写守卫 | **挖洞完成，工作树证据**：与 567 合计 14 reproduced / 27 suspect / 6 falsified；零生产改动 | tasks/566_draw_holes_wave2.md；outputs/hole566/TRIAGE.md |
| 567 | **绘制线挖洞第二批·存量不变量**：567-E…H 审查量化/共线/幂等、packer 页框、文本度量与承重覆盖 | **挖洞完成，工作树证据**：14 reproduced 全分派修复；21 条覆盖 suspect 不冒充缺陷 | tasks/566_draw_holes_wave2.md；outputs/hole566/TRIAGE.md；outputs/hole567/ |
| 569 | **W-T 标题栏口径**：page compile/fresh plan 真正预留 S-01，plan marker/note 接入 apply，keep-out note 精度往返 | **工作树，逐批及集成复验完成**：父验 130 passed，三变异先红恢复；候选 6 页 163 盒零相交 | tasks/569_wt_title_block.md；evidence/569/PARENT-ACCEPTANCE.md |
| 570 | **W-A 空页复用**：十类 namespace 明确可读才可证空，六类绘图 primitive 入 geometry，created/reused 同过写前非空闸 | **工作树，逐批及集成复验完成**：父验 271 Python + 895 Connector，三变异恢复；旧 Connector 只失去自动复用资格 | tasks/570_wa_empty_page.md；evidence/570/PARENT-ACCEPTANCE.md |
| 571 | **W-B 页面锁**：recompile 必须给 PresentationSpec 证明整模块覆盖，非自然姿态拒绝，direct-move 不变 | **工作树，逐批及集成复验完成**：父验 276 passed + CLI 合同一致，三变异恢复 | tasks/571_wb_page_locks.md；evidence/571/PARENT-ACCEPTANCE.md |
| 572 | **W-E3 半厘量化**：默认页面精度改判同一 0.01 格点，折线先量化再复用原判定 | **工作树，逐批及集成复验完成**：4001/4001 半厘点、179 passed、两变异恢复 | tasks/572_we3_quantization.md；evidence/572/PARENT-ACCEPTANCE.md |
| 573 | **W-E2 宿主合线**：同网共线合线 postcondition 与窄范围豁免，hostMerges 逐项披露 | **工作树，逐批及集成复验完成**：父验 303 passed，正反三变异恢复；完整 apply 正例保存、异网/折线仍拒 | tasks/573_we2_collinear_merge.md；evidence/573/PARENT-ACCEPTANCE.md |
| 574 | **W-E1 逐图元 census**：全图元几何指纹覆盖 pins/drawing sections，旧 counts-only 具名拒绝 | **工作树，逐批及集成复验完成**：父验 308 passed，三变异恢复；执行者自报超 35 步，已记流程违例 | tasks/574_we1_census_digest.md；evidence/574/PARENT-ACCEPTANCE.md |
| 575 | **W-G 文本度量**：非 ASCII fallback 1.1em 且 ASCII 分流不变，声明 font-size 驱动盒宽/高 | **工作树，逐批及集成复验完成**：父验 410 passed/2 skipped，两变异恢复；旧五元组接口保留 | tasks/575_wg_text_metrics.md；evidence/575/PARENT-ACCEPTANCE.md |
| 576 | **W-C empty-legacy 死路径**：非 native 直接返回 old，删除不存在的 empty-legacy rescue，native expanded 不变 | **工作树，逐批及集成复验完成**：legacy 调用 2→1、native 对照 2；548J 同红已独立证实为基线红；一次 bridge status 违例已记 | tasks/576_wc_empty_legacy.md；evidence/576/PARENT-ACCEPTANCE.md |
| 577 | **W-D1 实时写闸（shared）**：目标窗口写锁内 sys.identity 现读→校验→实际写，身份不可读/不一致 fail closed | **工作树，逐批及集成复验完成**：父验 369 passed，四变异恢复；name/uuid 任一非空兼容原合同；真机未覆盖 | tasks/577_wd1_fresh_write_gate.md；evidence/577/PARENT-ACCEPTANCE.md |
| 578 | **W-D2 删页回读（shared）**：删除后完整页表对账，确认识别没删/删错/额外删/回读失败，confirmed/readBack 加性返回 | **工作树，逐批及集成复验完成**：父验 900 Connector + 296 Python，三变异恢复；D-2 可恢复性仍 suspect | tasks/578_wd2_delete_readback.md；evidence/578/PARENT-ACCEPTANCE.md |
| 579 | **textmetrics 浮点舍入回归**：恢复内置 `sum(<generator>)`，保留 575 全角/ASCII 分流，消除手动累加 1 ulp 几何差 | **工作树，逐批及集成复验完成**：父验 36 passed、变异 8 红后恢复；530e/530g/530d 三条新增回归关闭；执行者超预算已记 | tasks/579_textmetrics_sum_rounding.md；evidence/579/PARENT-ACCEPTANCE.md |
| 580/580B/580C | **572-F SVG 五项（非 32 条）**：空画布宽 0、无页框裁切、缩放不动视觉属性、体遮穿线与结点、反向盒负宽；580B 只改三处旧期望，580C 把两条恒真负控换成半径结构性断言 | **工作树，已复验**：先红 `8 failed/3 passed` → 五文件 `56 passed`；5 个生产变异各自先红，cp+SHA 还原 `79eed51c…`；580C 变异 `2 failed/30 passed` | tasks/580_svgpreview_holes.md、580b_svgpreview_compat.md、580c_svgpreview_negative_controls.md；evidence/580、580b、580c；596 汇总（`evidence/596/INTEGRATION.md`） |
| 581 | **W-N 页框校验**：`_draw_page_box`/`check_box` 加 `isfinite` 与每边 100000 上界，nan/inf/1e308 不再 exit 0 | **工作树，已复验**：先红 `31 failed/10 passed` → `176 passed`；三个变异 9F/7F/15F；绕过 CLI 直接喂编译器与"挂死循环"未定位仍留 | tasks/581_wn_page_box.md；evidence/581；596 汇总（`evidence/596/INTEGRATION.md`） |
| 582/582B/583 | **W-S 计划 schema 往返**：非有限数/非 UTF-8/版本类型/kind/0→0.0/第三分量（582）、闭合键与身份误喂（583）；582B 修夹具 | **工作树，已复验**：582 先红 `54 failed/24 passed` → `221 passed, 1 skipped`；583 先红 `48 failed/14 passed` → `438 passed`；174 份 ChangePlan 172 可载、字节漂移 0 | tasks/582_ws_draw_plan_schema.md、582b_draw_plan_fixture.md、583_ws_changeplan_schema.md；evidence/582、582b、583；596 汇总（`evidence/596/INTEGRATION.md`） |
| 584–588 | **W-P 输出与进程级 HOME**：CLI 输出预检具名 exit 5（584）、`ChangePlan.dump` 原子写（585）、config 写失败/相对 HOME（586）、daemon/autostart 动态 HOME（587）、`_PARTS_MEMO` 隔离副本（588） | **工作树，已复验**：`143`/`269`/`13`/`312`/`129` passed（各组先红 14/8/7/6/4）；584 影响面 411、半成品 6→0；F-7 真实并发与 `_write_shelf_document` 非原子写仍留 | tasks/584_wp_draw_cli_outputs.md…588_wp_parts_cache.md；evidence/584–588；596 汇总（`evidence/596/INTEGRATION.md`） |
| 589/589B | **W-Q 风格闸**：新增 `L13-non-orthogonal`（45° ERROR）与 `L13-crossing-budget`（S-11）；589B 改判据 `> max(3, 2%×segments)` | **工作树，已复验**：589 先红 `9 failed/4 passed`、首轮 P24 撞验收页 `1 failed/188 passed`；589B 指定组 `192 passed`，3/102 静默、4/102 ERROR；三个变异 4F/6F/3F；H4 仍 suspect | tasks/589_wq_style_gates.md、589b_wq_crossing_floor.md；evidence/589、589b；596 汇总（`evidence/596/INTEGRATION.md`） |
| 590–592 | **W-R provenance / work order / 交付分离**：route 三值词表与重封检测、`--move` 消费 work order、`delivery.ok=false/status=unverified` + P1–P4 | **工作树，已复验**：590 `294 passed, 1 skipped`、591 先红 `22 failed/2 passed`→`255 passed`、591B `190 passed`、592 先红 `7 failed/1 passed`→`175 passed`；`provenanceSha256` 只自洽非签名，P1/P2 语义与视觉未验证 | tasks/590_wr_plan_provenance.md、591_wr_work_order_consumer.md、592_wr_p44_delivery.md（含 590B/590C/591B）；evidence/590–592；596 汇总（`evidence/596/INTEGRATION.md`） |
| 593 | **W-L lint 真值**：坏 replay/NaN/空 `{}` exit 2，`--bodies` 包装不再整份丢弃，缺 netlist/bodies 输出 `skipped`/`bodies` 不再称 clean | **工作树，已复验**：先红 `42 failed/1 passed` → `224 passed`，契约+文档 `237 passed`；三个变异 2F/2F/24F；live `--page`/bridge 未验；`components:null` 无几何改 exit 2 为口径变更 | tasks/593_wl_lint_truth.md；evidence/593；596 汇总（`evidence/596/INTEGRATION.md`） |
| 594 | **W-C2 CLI 合同口径**：`edit plan` 无输入 usage exit 2 无栈；`docs/bridge.md` `doc.open` 改 `write` | **工作树，已复验**：先红 `4 failed/2 passed` → `181 passed`/`224 passed`；§4 表 67 行与 `protocol.ACTIONS` 零不符；两个变异各打红对应用例 | tasks/594_wc2_cli_contract.md；evidence/594；596 汇总（`evidence/596/INTEGRATION.md`） |
| 595 | **W-DSH 全 argv 哨兵**：哨兵改为生产 argparse 完整路径+flag 对比（68 命令节点、14 工具/70 flag） | **工作树，已复验**：Python `64 passed`、dsh-plugin `218 passed/1 skipped` + typecheck/build；三个反例旧哨兵绿、新哨兵红并点名模块；M1 1F、M2 2F | tasks/595_wdsh_full_argv_sentinel.md；evidence/595；596 汇总（`evidence/596/INTEGRATION.md`） |
| 596 | **32 条修复集成（本议题）**：全量两轮、R2 后 7 项收口、四线读数、9 条剩余基线名单 | **工作树，未提交**：最终全量 `12 failed / 12743 passed / 26 skipped / 2 xfailed in 3100.49s`；3 条 540 owner 计数由 600 单独修复，**剩 9 条已登记基线，未跑第三轮，12746 非实测**；首次全量 91% 因 HOME 隔离风险主动停止 | tasks/596_integration.md；evidence/596/INTEGRATION.md、STOPPED-FIRST.md、FIXES-AFTER-R2.md、CHANGE-INVENTORY.md |
| 597/597B | **HOME 测试隔离迁移**：9 处旧式 `monkeypatch.setattr(...BOARDWISE_HOME...)` 改 `setenv`（candidate_draw 3、persistence 4、187c 1、157 autostart 1） | **工作树，已复验**：五文件 `131 passed`、157+587 `30 passed`；真实 audit SHA/mtime 前后一致；全仓旧式残留为零 | tasks/597_daemon_home_test_isolation.md、597b_autostart_home_isolation.md；evidence/597、597b；596 汇总（`evidence/596/INTEGRATION.md`） |
| 598/599/600 | **R2 后收口三批**：598 新建包根 `home.py`（stdlib-only 动态 HOME，owner=shared，模块 165）；599 route/provenance 六项测试兼容与合同重生成；600 三处 540 owner 计数 164→165 | **工作树，已复验**：598 相关 177、联合 437 passed，真实 audit 62 份不变；599 聚焦 260、联合 437 passed，未改几何/route；600 聚焦 `50 passed`，反向变异 owner 侧 5 红后 cp+SHA 恢复 | tasks/598_shared_home_module.md、599_route_test_compatibility.md、600_owner_count_165.md；evidence/598、599、600；596 汇总（`evidence/596/INTEGRATION.md`） |
| V4 | **立创 EDA Pro 4.x 适配**：归档与 `.eprj3` 单 PCB 审查、在线容器/page、主机 ERC 与证据边界 | **首批已随 `e431e94` 落入 0.6.0**；**归档多 PCB 逐板已随 `a4fc387` 提交（038P）**；多板 + 库文档同名、真实 NC、缺省 `yAxisDirection`、部分跨视图语义、实时 PCB 位图与后续真样本仍开放。**边界口径见 `docs/v3-v4-boundary.md`** | tasks/038-eprj3-tierA.md；tasks/038_v4_live_gaps.md；tests/test_038p_eprj3_multi_pcb.py；docs/v3-v4-boundary.md |
| 038R | **V4 审查线差分调研**：容器/在线通道与 P0–P2 顺序、共享模型边界 | 调研完成，首批已实施 | tasks/038_v4_review_line_research.md；outputs/review/v4-review-line-research.md |
| 038S | **真实 eprj3 样本只读差分**：证实原理图一致与 PCB builder 复用，发现 EOF、覆盖、版本与 POUR/POURED 单位差 | 样本调研完成，首批适配已实施；POURED 1:10 与旋转矩形已由 038K 关闭，归档多 PCB 已由 038P 关闭并于 `a4fc387` 提交；真实 NC、缺省 yAxisDirection 与 eprj3 在线容器仍开放 | tasks/038_v4_sample_research.md；outputs/review/v4-review-line-research.md §6；.tmp_v4_sample_20261031/REPORT.md |
| 038F | **V3/V4 容器隔离与单 PCB Tier-B**：F1 EOF、F2 版本、F3 覆盖、F4 source、F5 CLI/checkup；共享规则/报告 | **已随 `e431e94` 落入候选**；**归档多 PCB 逐板已由 038P 关闭并随 `a4fc387` 提交（`test V4` 两空板对账，真实多板 + 库工程未实测到非空板）**；单模型 `review --view pcb` 多板仍拒绝，真实 NC 与 eprj3 在线容器未关闭，POURED 单位与旋转矩形不再列为开放项 | tasks/038_v4_isolation_plan.md；outputs/review/v4-eof-frame.md；v4-eprj3-version.md；v4-eprj3-pcb-coverage.md；v4-eprj3-pcb-source.md；v4-eprj3-tierb.md；tests/test_038p_eprj3_multi_pcb.py |
| 038O | **V4.1.93 在线只读验收与 O1–O3 修复**：doctor 9/9、page 采集、PCB render 不适用、逐条 ERC 与证据缺口披露 | **已随 `e431e94`/`643cf6d` 落入候选**；板级仍 incomplete，多 PCB/全格式语义未关闭 | tasks/038_v4_online_acceptance.md；tasks/038_v4_live_gaps.md；outputs/review/v4-online-acceptance.md；outputs/review/v4-live-gaps-acceptance.md |
| 038G | **Short-Symbol 网表语义**：跳线不再产生假 `Symbol` 网，按页并网；冗余跳线不再翻转普通簇的显式标签/电源旗标优先级 | 已落 `466ca6e`，冗余守卫随 `d542f14` 收口；合成回归含跨页隔离、悬空脚与命名优先级 | tests/test_038g_short_symbol.py；tests/test_040_page_scope.py |
| 038G2 | **Short-Symbol 显式标签别名闭包**：短接主名不再吞掉另一侧 NET 别名；同名孤岛按闭包归并，forced 优先且定序，board 边界不变 | **已落 `6b82189`（2026-11-15，离线 + test V4 在线验收完成）**：四个离线样本共 30 个受影响脚与归档 PAD_NET 一致；test V4 P45 宿主与离线均把 R901.1/R902.1 归入 PHASE、无 SENSE 网；最终扩大聚焦 396 passed；此前全量 11232 passed / 26 skipped / 3 xfailed / 3 failed（三红均为既有绘制线 548D/K/P）；Connector 774、DSH 137/1、Rust 177/4；R23 脚号、V3、多板与 CBB 内部展开未覆盖 | tasks/038g2_short_symbol_aliases.md；src/boardwise/parsers/schematic.py；tests/test_038g_short_symbol.py、test_040_page_scope.py、test_040b_boards.py、test_041_cross_board_nets.py、test_041s2_interconnect.py、test_105_b4b_designator_membership.py、test_527c2_cross_view_geometry.py |
| 038J | **V4 分歧库副本诊断**：SYMBOL/DEVICE 同 UUID 的模型可见定义不同才计数，纯元素重编号不误报；first-wins 不变，冲突进入 console/md 与 coverage 闸 | 已落 `d542f14`；相同复制 0、真实冲突逐份计数，`coverage.recordsDropped` 含第四项 | tests/test_038_eprj3.py；tests/test_020_parse_drops.py；tests/test_072_coverage_gate.py |
| 038K | **旋转矩形与 POURED 几何**：R 路径按存储 `(x,y)` pivot、声明角度 CCW 读取；空 POURED supersession 语义不变 | 已落 `d542f14`；54 父区域/1843 点 containment 全过，PGND 铜岛 30→12 有元素与面积证据；旋转圆角和 BOARD_OUTLINE 不扩支持 | tests/test_038k_rotated_rectangles.py；tests/test_135_poured_result.py；tests/test_131f_mcu_crystal_keepout.py |
| 038L | **Rust SYMBOL 垂直迁移**：V3 zIndex/V4 pin_id、两阶段 ATTR、重复脚号逐字段合并、重编号不参与冲突判断 | 已落 `d542f14`；Python/Rust 9-case 差分一致，工作区 74 passed/4 ignored | rust/crates/boardwise-core/src/symbol.rs；tests/test_038l_symbol_differential.py；docs/rust-platform.md |
| 038M | **Rust DEVICE 垂直迁移**：`device-library-sample` 成为第 8 个 kind，首 `META`、重复 uuid first-wins、模型可见差异才计冲突 | 已落 `a4fc387`；case book 9→11，Python/Rust 投影一致，旧 9 case 不变；**属性浮点溢出的文本差分已修**（与 Python 对齐 `inf`/`-inf`，`json.dumps` 的 `NaN`/`Infinity` 拼写保留、有限值不变） | rust/crates/boardwise-core/src/device.rs；tests/test_038m_device_differential.py；docs/rust-platform.md |
| 038N | **Rust FOOTPRINT 库垂直迁移**：`footprint-library-sample` 成为第 9 个 kind，首 `META` 生效、重复 uuid first-wins（空标题占位）、字面 `"null"` 标题保留；输出只有 `schema`+`footprints`，无 stats、无冲突计数 | 已落 `a4fc387`；case book 11→13，Python/Rust 投影一致，旧 11 input 不变 | rust/crates/boardwise-core/src/footprint.rs；tests/test_038n_footprint_differential.py；docs/rust-platform.md |
| 038P | **eprj3 多 PCB 逐板审查**：同一 `source`/`runner` 逐板出 `boards`（title/boardUuid/components/checksRun/findings），`checkup --file` 逐板落地；`_load_model(view=pcb)` 多板**列出板名后拒绝**并指向 `checkup`，单板历史形状不变；**合流守卫见 038P1**（重复板拒绝、分歧库拒绝、相同副本允许、无 uuid 板按 stem 命名） | 已落 `a4fc387`；`test V4` 两个空 PCB 在线/离线 `boards`、32 checks、40 findings 一致；**真实多板 + 库工程未实测到非空板**（守卫只有合成证据）；`review --view pcb` 多板仍拒绝 | tests/test_038p_eprj3_multi_pcb.py；src/boardwise/parsers/eprj3.py；src/boardwise/engines/pcbreview.py；docs/v3-v4-boundary.md |
| 038P1 | **多文件合流的三处说谎面**：① 无 `DOCHEAD.uuid` 的板按文件 stem 命名（`pcbTitles` 改为按 PCB 文档顺序的列表，不做 uuid 查表）；② 两份文件同一个 PCB 文档 uuid **明确拒绝**（同一块板导出两次不审两遍、不按标题聚合、不静默去重）；③ `FOOTPRINT`/`DEVICE`/`SYMBOL` 同 uuid 只有**记录序列签名相同**（保留顺序/id/body，仅剔 `DOCHEAD` 的 editVersion/updateTime/version/client/user）才允许合流，**分歧拒绝**、不串板 | 已落 `a4fc387`；单文件旧行为不变，旧差分 case 与两空板读数不变；**合成样本证据**，真实多板 + 库工程未实测到非空板 | tests/test_038p1_eprj3_multi_guards.py；src/boardwise/parsers/eprj3.py；docs/v3-v4-boundary.md；本地探针 `.tmp_joint_audit/`（ignored，非已提交产物） |
| 038T | **Rust 声明解析投影垂直迁移**：`footprint-declared-sample` 成为第 10 个 kind，输入 `text`+`value` 走同一对 Python 阅读器（`_collect_footprint_titles` → `_resolve_declared_footprint`），只回答原理图 `Footprint` 字段声明了什么；输出 `schema`+`footprint`+`libraryId`，三个分支不单独出字段 | 已落 `a4fc387`；case book 13→15，Python/Rust 15/15 一致，旧 13 input 不变 | rust/crates/boardwise-core/src/footprint.rs；tests/test_038t_footprint_declared.py；docs/rust-platform.md |
| 038W | **`PAD_NET` 增量日志的每脚判优**：PCB 每脚投影键只有 `(component, pin)`，旧实现用 `setdefault` 让文件靠前的旧网获胜；改为复用 038U 原子视图的同一 ticket/client 判优，不复制第二套比较规则 | 工作树（2026-11-06 完成，未提交）；最终全量在途 | tasks/038w_pad_net_journal.md；tests/test_038w_pad_net_journal.py |
| 038X | **默认货架路径与缺失披露**：非 frozen 的默认读写改用 `resources.parts_library()` 绝对路径，只读入口不再把「文件不存在」静默读成「货架为空」；`load_parts` 的「缺文件可建空架」合同不变 | 工作树（2026-11-06 完成，未提交）；最终全量在途 | tasks/038x_shelf_resolution.md；tests/test_038x_shelf_resolution.py |
| 038Y | **PCB 几何三规则 + 只读 `pcb gate`**：`pcb-pad-overlap`（异器件焊盘共享铜层正面积相交，同网不豁免）、`pcb-silk-on-foreign-pad`、`pcb-silk-under-body` 分别复用 038Y1 铜面、038Y3A 墨迹×铜面及现有文字/真实本体几何，不再以外接框作最终判定；`boardwise pcb gate --out <新目录>` 只读编排活动 PCB 身份 → 一次严格宿主 DRC → 新鲜 checkup → verdict（0/2/3，incomplete 不绿、无 `--skip-checkup`、无 autofix/保存） | **Y1–Y5 已落 `d422e7a`**：联合生产 **1505 passed / 2 skipped**；两条既有归档 4 板实跑 WARN=0、近似 INFO 4（不是所有板干净）；038Y5L/M/N 已完成活动页拒绝、PCB1/2 DRC RED、第三板 DRC=0 后真实 checkup（工程 INCOMPLETE）；V3 与天然 GREEN 仍未覆盖；038Y6 silk autofix **暂缓** | tasks/038y1_pad_copper_overlap.md；tasks/038y2_pad_overlap_rule.md；tasks/038y3a_pad_ink_overlap.md；tasks/038y3b_silk_on_foreign_pad.md；tasks/038y4_silk_under_body.md；tasks/038y5_pcb_gate.md；tasks/038y5l_pcb_gate_live.md；tasks/038y5m_pcb_gate_checkup_live.md；tasks/038y5n_pcb_gate_third_live.md；tasks/038y6_silk_autofix.md |
| 038Y5L | **`pcb gate` 在线只读验收**：test V4 活动 P45 时 exit 3、零 DRC/checkup；PCB1 严格 DRC `checked=true / errors=1 / truncated=false` 得 exit 2 RED 并按合同不跑 checkup；旧目录复用 exit 3，焦点恢复 P45 | **已完成本轮真实路径（2026-11-15）**；未写设计、未改生产代码。DRC 清洁后的在线 checkup 已由 038Y5N 补齐；V3 与天然 GREEN 未覆盖，不为凑路径制造缺陷 | tasks/038y5l_pcb_gate_live.md；outputs/review/038y5l/ |
| 038Y5M | **PCB2 在线 gate**：test V4 PCB2 严格 DRC `checked=true / errors=1 / items=1 / truncated=false`，exit 2 RED、checkup 未运行；恢复 P43 | **已完成本轮真实路径（2026-11-16）**；没有为跑 checkup 换真实工程或制造清洁板 | tasks/038y5m_pcb_gate_checkup_live.md；outputs/review/038y5m/ |
| 038Y5N | **第三板 DRC 清洁后的真实 checkup**：test V4 第三板严格 DRC `errors=0 / items=0 / truncated=false`，新鲜 checkup 真跑 exit 1；因工程 26 ERROR、缺手册/分诊与 boardsEmpty，gate INCOMPLETE / exit 3 | **已完成 DRC 清洁后的在线编排（2026-11-16）**；不是 GREEN。天然 GREEN 不再本机必做，V3 宿主验收等待外部反馈 | tasks/038y5n_pcb_gate_third_live.md；outputs/review/038y5n/ |
| 038Y5O | **V3 `test` 在线 gate**：宿主实测仍为 4.1.100，PCB1/2 各严格 DRC errors=1 / items=1 / truncated=false，gate RED / exit 2，checkup 均未运行；Start Page 已恢复 | **只完成 `.eprj2` 路径验证（2026-11-16）**；不是 3.2.x 宿主验收，也没有 GREEN。天然 GREEN 不再本机必做，V3 宿主验收等待外部反馈 | tasks/038y5o_v3_gate_live.md；outputs/review/038y5o/ |
| 038Z1 | **test V4 真实三板归档在线/离线差分**：两次 117295 B 导出哈希不同，只做语义对拍；两侧 exit 1、57 条自有 findings 一致；三板各 35 checks、findings 20/20/9，title/uuid/components/copperLayers/crossView 全一致 | **已完成真实骨架范围（2026-11-15）**：PCB1/2/晶振全 0 器件、铜层 2/0/0；不是非空多板，也不是同字节对拍。真实多文件守卫、真实 NC、缺省 yAxisDirection 仍待样本 | tasks/038z1_v4_live_archive_differential.md；outputs/review/038z1/differential.json；docs/v3-v4-boundary.md |
| 038Z2 | **真实 eprj3 多文件与 4.1.100 在线/离线差分**：3 个 `.epcb2`、7 个 `.esch2` 合流；三板字段一致，60 条 findings 多重集一致，archivePcb ok/errors 一致 | **已完成真实多文件正路径（2026-11-16）**：无库副本，三种 guard 未在真实文件上触发；17 个合成测试仅补充，不冒充真实负例 | tasks/038z2_v4_folder_live.md；outputs/review/038z2/differential.json；tests/test_038p1_eprj3_multi_guards.py |
| 038Z3 | **真实 NC 与 yAxisDirection 样本核查**：2603 条标记全为 up；NO_CONNECT=0；SCH_PAGE 本体内缺省标记的坐标记录=0 | **样本不存在，保持未覆盖**：未修改工程制造 NC 或缺省坐标，未用其它工程替代 | tasks/038z3_nc_yaxis_live.md；outputs/review/038z3/record-scan.json |
| 038Z4 | **真实非空多板判据核查**：三块 PCB components 全为 0、copperLayers 为 2/0/0；原理图器件数不冒充 PCB 已放置器件 | **非空多板仍未覆盖**：没有 `components>0 && copperLayers>0` 样本，未放置器件或借真实工程补样本 | tasks/038z4_nonempty_multiboard_live.md；outputs/review/038z4/board-scan.json |
| 038Q | **原生 CBB 与复用模块准备**：Q1 库只读搜索/身份，Q2 上游候选归一化，Q3 符号文件只读通路，Q4 单符号 elibz2 profile，Q5 AMS 三电容，Q6 封装文件与 PAD，Q7 SY8089 双身份/profile，Q8 受管 symbol book，Q9 剩余身份集中采集，Q10 真实 symbolRef，Q11/Q13 离线试点，Q12 CH340 显式电气脚位，Q14 原生块只读取档，Q15 库路径幻影放置，Q16 项目内真实放置，Q17 块实例只读识别，Q18 块端口 unproven 与 N1–N3；原生 `block_symbol` 首轮垂直链已验证 | **Q1–Q10、Q12 已完成各自范围；Q11/Q13 及 Q11A/Q13A 的 CBB 绘制相关工作全部搁置（岳 2026-11-12 裁）**。已有离线试点与视觉拒证据保留，不再推进内部网语义命名、多脚ESD/短载体或旗标，不 plan/apply。19 身份已齐，SY8089/CH340 已 bound；CH340 五组通配显式落成12脚、U.7 唯一 NC；EP 厂家依据未关闭，book/模块仍 candidate/notForDrawCompile；提交前四项挖洞已修，完整 Python 10873 passed / 26 skipped / 1 xfailed，Connector 691、DSH 137/1、Rust 177/4。**Q14–Q18 在工作树：真实 block_symbol 的放置、回读、导出、三锚识别及 N1–N3 已验证；已接块端口转 TRUNCATED_BY_BLOCK_PORT unproven，普通真悬空仍报，无块 findings 不变；V3/嵌套/非端点接触/块内部展开未覆盖；最终全量 11226 passed / 26 skipped / 3 xfailed / 3 failed（三红均属绘制线 548D/K/P，本批新增失败清零），Connector 774、DSH 137/1、Rust 177/4** | tasks/038q_cbb_native.md；tasks/038q14_native_block_bootstrap.md；tasks/038q1_cbb_readonly_inventory.md；tasks/038q2_upstream_module_seed.md；tasks/038q3_symbol_file_read.md；tasks/038q4_elibz2_symbol_profile.md；tasks/038q5_ams_passive_profiles.md；tasks/038q6_footprint_file_read.md；tasks/038q7_sy8089_identity_profiles.md；tasks/038q8_symbol_book.md；tasks/038q9_remaining_identity_sweep.md；tasks/038q10_sy8089_symbol_binding.md；tasks/038q11_sy8089_offline_pilot.md；tasks/038q11a_buck_grammar_gap.md；tasks/038q12_ch340c_electrical_contract.md；tasks/038q13_ch340c_offline_pilot.md；tasks/038q13a_ch340_presentation_gaps.md |
| 602 | **flyback 全部异名地网对**：Y99 短路闸从 `sorted(ground)[:2]` 改为枚举全部 gnd 类异名网对，第三地网不再解锁 | **工作树，父验通过**：第三地网输入保持拒绝；聚焦测试与变异已落 | tasks/602_flyback_all_ground_pairs.md；tests/test_602_flyback_ground_pairs.py；evidence/602/ |
| 603 | **power_entry 垂直侧**：`input=top/bottom` 与 flyback 四值表同源，折成 ABOVE/BELOW，理由串与实际一致 | **工作树，父验通过**：横向/default 行为不变 | tasks/603_power_entry_vertical_sides.md；tests/test_603_power_entry_vertical_sides.py；evidence/603/ |
| 604 | **V4 facts 元数据**：meta 写 generator/instancesWithPose/units，旧 facts 派生前具名拒绝；G2-H1 由成对格式证据反证（up/down 是文件坐标，生产零改） | **工作树，父验通过**：G2-H2 修、G2-H1 反证、G2-H3 仍 suspect | tasks/604_v4_facts_evidence_metadata.md；tests/test_604_v4_facts_metadata.py；evidence/604/ |
| 605 | **未度量文字盒**：单旗标两盒不再抛 `AssertionError`，统一返回 `-1.0` UNMEASURED | **工作树，父验通过** | tasks/605_readability_unmeasured_text_gap.md；tests/test_605_unmeasured_text_gap.py；evidence/605/ |
| 606 | **跨岛导体聚合**：先按网表并集聚成一根导体再取外端点，段无网名时回落导体网，消除假 “no wire” | **工作树，父验通过**：无证据不猜 VIN | tasks/606_cross_module_conductors.md；tests/test_606_cross_module_conductors.py；evidence/606/ |
| 607 | **多岛引擎标题栏**：声明 `page_box` 即派生 `title_block_keepouts` 并与显式 keepout 同源合并 | **工作树，父验通过**：有纸无表入口不再把盒放进标题栏 | tasks/607_island_engine_title_keepouts.md；tests/test_607_island_engine_keepouts.py；evidence/607/ |
| 608 | **岛块器件体盒**：`IslandBlock` 存姿态后的 `pose_box` 并并入 `bbox()`，packer/页底看得到真实体 | **工作树，父验通过** | tasks/608_island_block_part_bodies.md；tests/test_608_island_part_boxes.py；evidence/608/ |
| 609/609B | **落点与拒绝 CLI**：点到线段最近点按线段投影、导线中段占点栅格化、非有限输入拒绝；拒绝路径 `--json` 父目录不自动 mkdir 并具名 exit | **工作树，父验通过**：D1/D2/D3 关闭 | tasks/609_addcomponent_wire_landing.md、609b_landing_refusal_cli.md；tests/test_609_addcomponent_wire_landing.py、test_609b_landing_refusal_cli.py；evidence/609/ |
| 610 | **位号分配身份**：重复位号拒绝、同帧 `resolve_on_page` 歧义判据、非字母 prefix 具名拒绝 | **工作树，父验通过**：D6/D7 关闭 | tasks/610_addcomponent_identity_allocation.md；tests/test_610_addcomponent_identity.py；evidence/610/ |
| 611 | **patch-pin 线合同**：奇数长度 `Line` 具名拒绝，`wires_through_pin` 按 net 过滤 | **工作树，父验通过**：D9 关闭 | tasks/611_patchpin_wire_contract.md；tests/test_611_patchpin_wire_contract.py；evidence/611/ |
| 612 | **select 身份对拍**：C 号命中仍需 MPN 一致才 `resolved`，与对称分支同判据 | **工作树，父验通过**：D8 关闭 | tasks/612_select_identity_crosscheck.md；tests/test_612_select_identity_crosscheck.py；evidence/612/ |
| 613 | **moveblock 网格有限性**：NaN/inf/零 grid 走 `MoveRefused`，不再 ValueError/OverflowError/ZeroDivisionError | **工作树，父验通过**：D4 关闭 | tasks/613_moveblock_grid_finite.md；tests/test_613_moveblock_grid.py；evidence/613/ |
| 614 | **画布文件名大小写**：规范化按 casefold 去重，`BoardA`/`boarda` 不再静默覆盖 | **工作树，父验通过**：D5 关闭 | tasks/614_canvas_name_casefold.md；tests/test_614_canvas_name_casefold.py；evidence/614/ |
| 615 | **shared HOME 波浪号**：`~/…` 展开，空串/普通相对路径沿用 586–598 合同 | **工作树，父验通过**：D10 关闭 | tasks/615_shared_home_tilde.md；tests/test_615_home_tilde.py；evidence/615/ |
| 616 | **拒绝路径输出回归**：F2-07 已由 584 关闭；补“布局拒绝 × 输出拒绝”真实 CLI 回归，锁住不自动建目录、具名 exit | **工作树，父验通过** | tasks/616_compile_refusal_output_regression.md；tests/test_616_compile_refusal_outputs.py；evidence/616/ |
| 617/617B–E | **543d 回放与阅读流**：恢复四候选可编译；USB 姿态根因、成对支路文字逃逸、RXD 标签载体与 agent-adjusted 主阅读流逐项收口 | **工作树，父验通过**：四候选编译、逐脚与当前视觉三关（620D 最终复验） | tasks/617_543d_ic_periphery_replay.md…617e_agent_adjusted_reading_flow.md；tests/test_617c/617d/617e*.py；evidence/617/、617e/ |
| 618 | **P126 重放 provenance**：补 argv 与三件套 sha256，`reference-replay` 可重算；原 argv 仍 preserved=false、分类 reconstructed-input | **工作树，父验通过** | tasks/618_p126_replay_provenance.md；tests/test_618_p126_provenance.py；evidence/618/ |
| 619 | **pits 当前合同**：死证据链接标 raw not preserved + 现存机器闸；旗标盒、坑 12、图元来源、坑 2/53 速率口径按实际代码改写 | **工作树，父验通过**：E-H1/H2/H3/H4/H5 关闭 | tasks/619_pits_current_contracts.md；tests/test_619_pits_current.py；evidence/619/ |
| 620A–E | **hole570 集成子批**：620A 引擎刷新、620B PageLayoutPlan `provenance_sha256()` 别名、620C/620D 534z 同器件引线分级净距、620E P43/WiFi 最终重放 | **工作树，父验通过**：620B 230 passed、620D 36 passed + 两项生产变异 + 四候选三关（RXD stub=20、C3 gap=36）、620E 重放一致 | tasks/620a…620e*.md；evidence/620a–620e/ |
| 620 | **hole570 修复集成（本议题）**：26 条 reproduced 覆盖账、两轮全量、三线/合同/卫生、文档声明钉 | **工作树，最终验收**：第二轮 **9 failed / 12976 passed / 26 skipped / 2 xfailed in 1912.19s**，`newFailures=[]`、resolved 590/534z，剩余 9 条与既有基线逐名一致；未跑第三轮，**不称全绿** | tasks/620_hole570_integration.md；evidence/620/INTEGRATION.md、COVERAGE.md、full-r2-summary.json |
| 660 | **审查线漏洞集成与货架闭环**：654–659 + 652 锚点 + 货架保留验证字段再生成 | **工作树，联合验收完成**：候选仅 107 条 params 删 `Supplier Footprint`，`harvest_parts --check` exit 0；主代理五组变异恢复；最终 **913 passed**，无 deselect | tasks/660_review_hole_integration.md；.tmp_harvest_shelf/ |
| 661–695 | **绘制线修复 waves（661–695，逐批见总账）**：双标题栏块/无块页落图（661/662）、角 3 幻影（666）、天花板模型（665）、值语义收账 669–677、687–695（页过小快拒、打包墙钟、liveness 绝对上界、RCD RC、共享件只画一次等） | 每批的「改了什么/验收读数/变异恢复」见 `evidence/FIXLINE/README.md` §1/§7/§8；**本行只做全图索引，不复制读数**（654–660 已有单行） | evidence/FIXLINE/README.md；evidence/661/、662/、665/、666/、667/ |
| 659 | **harvest 证据三项**：冲突出处、真实放置位号 category、`?` 不作证据；digest 不吃冲突文案 | **工作树，联合验收完成**：114 passed（集成前含两项货架 deselect），四项子代理变异 + 主代理变异恢复 | tasks/659_harvest_evidence.md；tests/test_659_harvest_evidence.py |
| 658 | **harvest 来源身份与顺序**：稳定 source 序、projectUuid+内容 digest 去重副本、分歧拒并 | **工作树，联合验收完成**：99 passed + 影响面 423 passed（集成前读数），换序字节/冲突序列一致，主代理变异恢复 | tasks/658_harvest_source_identity.md；tests/test_658_harvest_source_identity.py |
| 657 | **同板重复位号收录**：列表型 placement collector + 两个 harvest 消费者全列表 | **工作树，联合验收完成**：157 passed（集成前含两项货架 deselect），同位号第二器件不丢/unused 不误报；跨页跨板同名未覆盖 | tasks/657_duplicate_designator_harvest.md；tests/test_657_duplicate_designator_harvest.py |
| 656 | **Supplier Footprint 参数污染修复**：人类封装标签退出 params，库封装名不变 | **工作树，联合验收完成**：6 新例；旧断言纠正，货架 107 条差分由 660 闭环 | tasks/656_supplier_footprint_param.md；tests/test_656_supplier_footprint_param.py |
| 655 | **跨板 Markdown 注入修复**：所有动态字段单行投影，JSON 原文保留 | **工作树，联合验收完成**：7 新例、普通输出逐字节不变；主代理变异 3 红后 SHA 恢复 | tasks/655_cross_board_markdown_safety.md；tests/test_655_cross_board_markdown_safety.py |
| 654 | **harvest 两条高危身份洞**：空白 C 不进最宽等价类；同板冲突进入总报告 | **工作树，联合验收完成**：65 passed + 主代理变异恢复；board→harvest→shelf 回归 | tasks/654_harvest_identity.md；tests/test_654_harvest_identity.py |
| 653 | **圆/圆弧板框读取修复**：CIRCLE/ARC 展开环优先（<3 点记录），0/1 点报「读取失败」非「未闭环」 | **工作树，验收完成**：ROBOT 120 点闭环、46mm、面积 1661.14 ≈ πR²、出板框检查真跑；419 passed 邻域、两项主代理变异恢复 | tasks/653_circle_outline.md §5；src/boardwise/parsers/epru.py；src/boardwise/engines/pcbreview.py；tests/test_653_circle_outline.py |
| 652 | **网表函数层两线出口**：`review-net` 与 `draw explain` 只读命令 + DSH 薄工具（函数共用 NetlistView/compile_semantics，接口不共用） | **工作树，验收完成**：ROBOT 四组输出正确（64 nets/48 GND members/parallel），164 passed + DSH 230/1；same-net 变异恢复；无新语义模块 | tasks/652_netlist_query_layer.md §5；src/boardwise/commands/reviewnet.py、drawexplain.py；dsh-plugin/src/net-queries.ts |
| 651 | **页文档 route 也走 S-01 腿**（`632A-02`）：`_draw_plan_is_page_plan` 具名 reason，page 文档 route 不再跳过标题栏 | **验收完成**：5 passed；整合闸；主代理变异 4 红后恢复 | evidence/651/；src/boardwise/cli.py |
| 650 | **pageframe assumed-corner note 收尾**：句子写全、inset 说明来源（`5cd4bfe`/`a0d256a`） | **验收完成**：42 passed + 6 passed；变异 A（派生关掉）/B（残句复原）各 1 红后恢复 | evidence/650/；evidence/667/ACCEPTANCE.md |
| 647 | **全量墙时治理**：十大重文件测试内编译共享化 + 缓存写法约定入测试纪律 | **已完成**：前 10 文件合计 4645s → 2246s（−51.7%），收集数不变、断言零删改、连续 3 遍无污染；全量 14208 passed/7 其他线红（33:56），总 CPU −19.5%、墙时 −20.8% | docs/testing-doctrine.md（缓存约定）；tests/test_548d_*、test_543g_*、test_145a_walls.py 等 10 文件；PROGRESS 2026-11-29 |
| 621 | **审查线 Rust 迁移计划**：IPC 纯计算对拍 → TrackAmpacity/VoltageSpacing 单规则批量垂切 → shared 几何/模型 → 默认切换；禁止逐函数起进程，公开行为与 verdict 冻结 | **621A/B/C/D1–D5 已完成/评估完成，621D6/D7 已完成；§4 剩余候选评估完成；621E 四条阻断全部消除/成文，621E5 默认切换已落地（默认 auto）**；off 保留显式；剩余：默认切换发布件验收、发布验收后逐切片退役（R1 候选）、其他线 18 条全量红项 owner 处置 | tasks/621_review_rust_migration.md；docs/rust-platform.md §5/§13/§14；tasks/621e5_default_auto.md；tasks/621e_retirement_plan.md |
| 621A | **IPC 纯计算合同与双侧差分**：第 11 kind、两个合成 case；宽度 raw float 局部 1e-9 容差，其余精确；旧 15 case 不变 | **工作树，聚焦验收完成**：Python 547 passed、Rust 193 passed/4 ignored、17/17 对拍 SHA `66438406…833`，原始 actual 17/17 相等；三项主代理变异恢复。未跑全量、未接生产 | tasks/621a_ipc_math_differential.md §9；rust/crates/boardwise-core/src/review_math.rs；tests/test_621a_review_math_differential.py |
| 621B | **TrackAmpacity 单规则批量垂切**：`review-math` stdin/stdout 不读仓库 schema；off 原逐层 Python，require 每次 check 至多一批；4096 queries/4 MiB/30 s，失败不 fallback | **工作树，聚焦验收完成**：Python 588、Rust 206/4 ignored；ROBOT Finding+section+currents SHA `e50f535c…` 双后端一致，1 进程 2 查询；median 0.33194→0.34385 s；三项变异恢复。默认 off，无 auto/全量/打包 | tasks/621b_track_ampacity_rust.md §9；src/boardwise/rules/reviewmath.py；rust/crates/boardwise-cli/tests/review_math.rs；tests/test_621b_track_ampacity_rust.py |
| 621C | **VoltageSpacing 单规则批量垂切**：priced 电压 abs∪差值超集一批；Python/shared 保留几何与 Finding；spacing 数值/null 严格配对，off 原调用不变 | **工作树，聚焦验收完成**：Python 696、Rust 206/4 ignored；ROBOT SHA `38256374…` 双后端一致，1 进程 4 查询，11 合成形状与三项变异恢复；默认 off，无几何迁移/auto/全量/打包 | tasks/621c_voltage_spacing_rust.md §7；src/boardwise/rules/reviewmath.py；tests/test_621c_voltage_spacing_rust.py |
| 621D1 | **shared 几何首个垂切**：D0 下沉通用进程底座；rings 几何内核、四变体净距一批、pour touching 一批；VoltageSpacing 与 pour_connectivity 两消费者 | **工作树，聚焦验收完成**：Python 913 passed/4 个其他线既有红，Rust 241/4 ignored；ROBOT 509f/3825 哈希一致、1岛295，geometry 每 check 1进程12查询/172476候选；三项变异恢复。默认 off，无 auto/全量/打包 | tasks/621d_geometry_rust.md §10；src/boardwise/core/{reviewmath,measuremath}.py；rust/crates/boardwise-core/src/geometry.rs；tests/test_621d_geometry_rust.py |
| 621D2 | **canonical PCB declarations 模型垂切**：版本化 model 合同与 CLI；LayerInfo/StackupEntry/NetMeta 每 context 一批，Python 保留容器/行框/parse_id_tuple；identify_diff_pairs 与 read_stackup 两消费者 | **工作树，聚焦验收完成**：Python 1188 passed/4 个其他线既有红，聚焦 214/0 skipped，Rust 271/4 ignored；两公开板声明哈希、两消费者及完整 BoardGeometry 一致，合成 eprj3 单/双板通过；17/17 旧差分不变，两项主代理变异恢复。ROBOT 0.01988→0.04459s，默认 off，无 auto/全量/打包 | tasks/621d2_canonical_model.md §8；src/boardwise/core/modeljson.py；rust/crates/boardwise-core/src/model.rs；tests/test_621d2_canonical_model.py |
| 621D3 | **canonical PCB DesignModel connectivity**：PcbContext+Python 库表 → Rust 完整 components/pins/nets；props/值/封装回退、Pin 分组与自然排序、位号折叠和反向构网；run_review 与 generate_architecture 两消费者 | **工作树，聚焦验收完成**：Python 1257 passed/4 个其他线既有红，Rust 292/4 ignored；ROBOT/LLC/第二公开板完整 model、Finding、architecture 均一致，合成 eprj3 单/双板通过；17/17 旧差分不变，两项主代理变异恢复。ROBOT 0.02834→0.09043s，默认 off，无 auto/全量/打包 | tasks/621d3_design_connectivity.md §8；src/boardwise/core/designjson.py；rust/crates/boardwise-core/src/connectivity.rs；tests/test_621d3_design_connectivity.py |
| 621D4 | **原始 PCB 库+design 合批**：原始 DEVICE/FOOTPRINT/SYMBOL+PcbContext → 同批 library+DesignModel；PCB last-META、双 pin 键、空 table 与公共库 API 全对齐 | **工作树，聚焦验收完成**：D4+D3 111/0 skipped，Rust 315/4 ignored；三公开板 library/model/两消费者一致，17/17 旧差分不变，两项主代理变异恢复；陈旧差分计数与 Rust 临时目录竞态已收尾。ROBOT 5997 items/1.57MB，0.02615→0.26692s，默认 off，无 auto/全量/打包 | tasks/621d4_pcb_design_library.md §9；src/boardwise/core/libraryjson.py；rust/crates/boardwise-core/src/pcb_design.rs；tests/test_621d4_pcb_design_library.py |
| 621D5 | **原文流评估与 canonical 性能修正**：surviving EPRU 原行切片、raw chunk 映射、共享语义记录过滤；D4/D5 输出全等 | **技术评估完成，生产不采用 stream**：过滤后 stream 0.527s，canonical 0.167s，故生产固定 canonical，stream 仅显式差分 API；ROBOT 5997→2066 items，联合 1664/4 其他线红、Rust 337/4 ignored，两项变异恢复。默认 off，无 auto/全量/打包 | tasks/621d5_stream_design.md §9；src/boardwise/core/libraryjson.py；rust/crates/boardwise-core/src/pcb_design_stream.rs；tests/test_621d5_stream_design.py |
| 621D6 | **declarations+design 单板合批**：D2 declarations+D4 designInput → 同批 declarations+library+DesignModel；deferred 后回填同一 PcbContext，新鲜 build 2→1 进程 | **工作树，聚焦验收完成**：Python 1702/4 其他线红，Rust 355/4 ignored；三公开板 declarations+library+model+geometry+两消费者一致，D6 38/0 skipped；ROBOT 2187 items/667213B，0.03033→0.14936s，默认 off，无 auto/全量/打包 | tasks/621d6_pcb_board.md §8；src/boardwise/core/boardjson.py；rust/crates/boardwise-core/src/pcb_board.rs；tests/test_621d6_pcb_board.py |
| 621D7 | **VoltageSpacing 整规则垂切**：新 `rule` 子命令 + `boardwise.review-rule/1` 域，一批产出五出口判定（含几何+判据进程内复用）；`_spacing_batch`/`_clearance_batch` 退役，沉默行不携带数字（主代理裁定） | **工作树，聚焦验收完成**：Python 661 passed（18 文件聚焦），Rust 386/0 failed；ROBOT off=require=冻结 SHA `38256374…`、1 rule 进程 655792B，11 合成形状真二进制 11/11；两项主代理变异恢复；require median 0.8114915s 首次低于 off 1.4299095s；旧差分 17/17。默认 off，无 auto/全量/打包 | tasks/621d7_voltage_spacing_rule.md §7；src/boardwise/core/rulejson.py；rust/crates/boardwise-core/src/rule.rs；tests/test_621d7_voltage_spacing_rule.py |
| 621E1 | **Rust 二进制分发与版本握手**：四档发现（显式/frozen/pip/源码），`version` 子命令 + 异版具名拒不购物；exe/pip 携带 release 二进制 | **工作树，验收完成**：exe off==require==源码 off 逐字节一致，pip 同件 off==require；Rust 392、Python 聚焦 600+32；两项主代理变异恢复；默认 off，无发布 | tasks/621e1_rust_distribution.md §7；src/boardwise/core/reviewmath.py；packaging/boardwise.spec；tests/test_621e1_rust_distribution.py |
| 621E2 | **auto 回退模式开放**：`rust_or_python` 原子整块回退，只吞 BackendError、零污染、rules_errored 空；D6 deferred 回退从零完整 build | **工作树，验收完成**：ROBOT `--view pcb` off==auto==autofb 逐字节一致，require 同失败 exit 2 具名拒；新测试 35+22，主代理聚焦 200+57；两项主代理变异恢复（另记录一次无效变异）；默认仍 off | tasks/621e2_auto_mode.md §6；src/boardwise/core/reviewmath.py；src/boardwise/parsers/epro2_model.py；tests/test_621e2_auto_mode.py、tests/test_621e2_auto_model.py |
| 621E4 | **Python 旧实现逐切片退役方案**：总前提、auto 连带退役、differential 改 golden 直读、R1–R4 顺序与消费者矩阵 | **方案成文，未执行任何删除**；R1（IPC 纯函数）为首个候选，golden 直读可先行立项 | tasks/621e_retirement_plan.md |
| 621E3 | **迁移议题集成全量**：pytest `-n 6 --dist loadfile`（durations/JUnit）+ connector + DSH + Rust 四线一次 | **验收完成**：Python 13781 passed/21 failed（40:08），本线 4 条锚点失更重钉（聚焦复验 41 passed），其余 17 条其他线红按 owner 披露；connector 926、DSH 218、Rust 392 全绿 | tasks/621e3_integration.md |
| 621E5 | **默认切换 auto**：unset→auto（优先 Rust、具名失败回退 Python），off 保留显式调试/回滚；28 处 delenv 重锚 + 默认行为钉 | **工作树，验收完成**：ROBOT default==off==require 逐字节一致、无二进制默认==off 零污染；集成全量 13844 passed/19 failed（42:52）且默认切换零后端敏感新红，126a 指纹重钉（15 passed）；connector 926、DSH 218、Rust 392 全绿；两项主代理变异恢复；无发布、无 Python 删除 | tasks/621e5_default_auto.md §5；src/boardwise/core/reviewmath.py；tests/test_621e5_default_auto.py |
| 634 | **绘制线挖洞第十八批（只读）**：`core/pageframe.py` 几何 + `core/changeplan.py` 专缝 | 已交 **22** 条洞（高 6/中 11/低 5；原 23，**634A-10 已撤回**——「常量多占 270」是只取 5 条文字的抽样错，补全 15 条子属性后文字实占 `x 1043–1587`，常量框完整盖住它，尺寸另由 CH340G `TABLE` 原文证实）；页框×块 21 行、plan 坏输入 91 行；真机补测证实宿主无 `Position` 属性（标题栏是 `Sheet-Symbol_A3` 组件，`meta.sheets` 可读） | tasks/634_draw_holes_wave18.md、outputs/hole634/{TRIAGE.md,a/POSITION-PROBE.md} |
| 649 | **第三十一批（复验 11-29 晚修复轮：值进文法）**：18 笔（`3bc7826`…`26f08b9`） | **33 条 FIXED**：值进文法（`voltage_divider` `.value` 0→5、`flyback` 0→11、`power_entry` 0→5；630A-02/03/04、631A-01/02/05/06、628A-02/03）、`637A-01` 快拒、`637B-01`、`638A-04…07`、`645-B-04`、`633A-03/632A-04/634A-09`、`626/624/625`、`623A-07/08`；上轮 631b 红转绿。负控全过、`blocklib/specs` 24 份 **0 误拒**。**但 HEAD 有两条红**（我亲跑，均不在既存名单）：`test_098::test_scene_9…` 归 `c3af99e`（派生块与模框重叠 3 单位）、`test_548d_page_arrangement::…ragged_fill…` 归 `b551bbd`（合成 606×566 小纸被 ≥710×190 规则拒）。**仍开约 38 条**：`642A-02` note、`633B-05`、`637A-02/03/04`、`637B-02`、`636` 系、`639`（10）、`640`（4）、`643`（14）、`631A-07`、`676b1`（`103→103 Ω` 字面读） | tasks/649_verify_round32.md、outputs/hole649/REPORT.md |
| 648 | **第三十批（复验 11-29 修复轮）**：9 笔修复（`c3af99e`…`bd5df14`）是否真修 + 回归 | **25 条声称里 24 条真 FIXED**（另顺带 `638A-04/05/06/07`、`645-A-01`、`645-B-03`、`633A-04`），`633B-06` 只改文档。**两条只修一半**：`642A-02`（`position='1'` 返回角 1、note 仍写 assumed `'3'`）、`634A-02`（`title_block_fits` 未接进 `pagecompiler`）。**HEAD 留 1 条红**：`test_631b_disclosure::test_b03…says_s01_was_not_checked`（归 `c3af99e`）。仍开约 **69** 条（63 STILL + 5 CHANGED + 1 未验）；没动的硬骨头：**值进文法 14 条**、`633B-05`、`637A-01…04`、`639`、`640`、`643`。回归 226 passed / 1 failed（即上面那条） | tasks/648_verify_round31.md、outputs/hole648/{REPORT.md,LEAD-CHECK.md} |
| 646 | **第二十九批（对账 + 未开挖盘点）**：623–645 全部待修洞对 HEAD 逐条复判，并盘未开挖面 | **三缝 213 条 → 去重后仍开 95（高约 24/中约 40/低约 31）**，本轮确认 FIXED 89（633A-04 函数层已修、接线层记 CHANGED）。扎眼：**636/637/638 自 `7bc9831` 零提交、一条没修**；**标题栏「披露做了、图没变」**（`633A-01` 页编译器不派生、`635A-01` 落图不比较矩形、`634A-01/02/05` CHANGED——四个消费点仍只传 `page_box`）；**文法零值**（`voltage_divider.py`/`flyback.py` 全文 `.value` 引用 **0**，12V→5V 与 1:1 同图；`628A-02` 母线被辅助绕组抢）；`638A-02` 位号行被当值行；`645-A-01` 红测试仍在（`test_548j` 1 failed）。未开挖：`islandcompile`/`circuitsemantics`/`cut`/`harvest` 在 src 无调用者；`drawapply.validate_layout_partition`（矩形互斥）与 `livepath.has_gap` **0 测试**。台账去重：原 367 含约 7 条跨批重复 → 累计约 360 | tasks/646_reconcile_wave30.md、outputs/hole646/INVENTORY.md |
| 645 | **第二十八批（纯复验）**：修复线 2026-11-28 四笔「debug」（633B-02/04、633B-05 partial、631B 输入半 + 披露半） | **5 条新洞（中 2/低 3）+ 7 条 FIX_CONFIRMED + 3 条未闭合**。中：**`sharedParts` 插错字段位**（下标 3）顶掉 23 个位置参数 → `test_548j_service_groups.py` **1 failed**（`de90be0` 提交说明误归既存，实际归 `a892052`）；**631B-07 新 note 与实现相反**（`_frame_inset=max(0,20-padding)`，`padding=21` 几何变、`1e6` 0 页/8 拒）。低：role 写回实体化成 `""`、S-01 披露以 keepouts 为空为条件、`ca907f5` 默认四名豁免仍静默。未闭合：**631B-01**（`10**400` 四字段仍裸抛 `OverflowError`；旧版同一异常在 `compile_page` 的 `:g` 处 → 换位置）、**631B-07**、**633B-05**（未声明共享件两答案仍在）。基线漂移 `9ffc622`→`ca907f5`→`5e381f6` | tasks/645_verify_debug_wave29.md、outputs/hole645/TRIAGE.md |
| 644 | **待办（只记录，未实施、未认领）**：把 `pageframe` 的属性读取接到标题栏消费点 | `title_block_keepouts` 已能收 `position=`/`border=`/`has_title_block=`/`notes=`（`pageframe.py:285-292`），但**四个消费点全不传**（`cli.py:12043/16015/16428`、`drawcompiler.py:20101`），而 `title_block_from_sheet_attrs` **生产零调用**。接上可修 `634A-01`/`633A-04`/`635A-01`/`634A-05`/`634A-07`；**不修** `634A-02`/`633A-05`（块比纸大，仍返回 `(-110,10,590,190)`）与 `642A-01`（`fits` 与 `MINIMUM_TITLE_BLOCK_PAGE` 矛盾）；`634A-10` 已撤回，勿重记 | tasks/644_title_block_wiring.md |
| 643 | **第二十七批（只读）**：`engines/harvest.py` 器件库收割 + `core/livepath.py` 多跳路径 | 已交 **14** 条洞（高 4/中 5/低 5），全程离线。高：`harvest` **空白 C-number 成最宽等价类**（电阻与电容合成一条）、**同板冲突永不记录**（`_merge` 收空 list）；`livepath` **`perCallTruncated` 被 `_count(...) or 0` 吞成 0 截断**、**`coverage` 的 `direct`/`adjacent` 缺失即跳过检查**。四条/五条契约各判成一半真；`livepath` 六格门与五种非类型全成立。**跨模块同型**：`_count(x) or 0` 在 `connection.py:359` 与 `livepath.py:929/959` 复制两处。主代理推翻自己一条怀疑（`ignored` 不升级）。边界：`engines.harvest` 在 `src` 内 import 为 0，唯一入口 `tools/harvest_parts.py` | tasks/643_draw_holes_wave27.md、outputs/hole643/TRIAGE.md |
| 642 | **第二十六批（纯复验：634A / 633B p1，收尾）** | **新修 7 条**：`634A-04`/`634A-06`/`634A-08`、**`635A-02`**（`Blade Width=0`，主代理独立复现）、`633B-03`/`633B-07`/`633B-08`。**6 条 CHANGED**：`title_block_keepouts` 能收 `position=` 了但**四个消费点没接线**，矩形逐值未变（634A-01/633A-04/634A-02/633A-05/634A-05/634A-07）。**两条高洞仍开**：`633B-01`（`imput` 仍被接受）、`633B-02`（`role` 无词表）。**新发现 2 条**：`title_block_fits` 与 `MINIMUM_TITLE_BLOCK_PAGE=(720,200)` 矛盾（`fits(710×190)=True`，中）、note 措辞错。**台账更正**：`634A-03` 编号漂移已加注。**至此自 `7bc9831` 起七笔全部复验完毕** | tasks/642_verify_wave26.md、outputs/hole642/TRIAGE.md |
| 641 | **第二十五批（纯复验：629 / 630）** | **新修 14 条**：629 修 9/10（`10c7204` p1 + `74a753f` p2 + `7bc9831` B）、630B 修 5/6（`1cdf052`+`1f5324f`）。**2 条 CHANGED 仍开**：629A-04（无电容的钳位把电阻绑 `clamp-C`，根因 `flyback.py:2005-2007` 假设电容必然存在）、630B-03（「power tree」仍误报 `answer-leak`）。**630A 七条判 `OUT_OF_SCOPE`**（`git grep` 在 `grammar/` 0 命中证仍活）。新增结论词 `OUT_OF_SCOPE`；主代理自曝第二个流程错（按 `git log -5` 划射程漏掉 `10c7204`） | tasks/641_verify_wave25.md、outputs/hole641/TRIAGE.md |
| 640 | **第二十四批（挖洞 + 复验）**：`core/interconnect.py` 挖洞 / **632B 六条复验** | **632B 6/6 FIXED**（同进程新旧版对照 + 原探针重跑 + 防过拒对照组；632B-01 另有源头/出口/调用点三处佐证，拒绝在首次写入前）。新交 **4** 条洞（中 1/低 3）：**报告 Markdown 可被 `note` 注入伪造标题**（中）、实参非路径抛裸 `TypeError`、「≥2 可寻址板」的门先于 payload 校验、空白 uuid 板上 model 三方法裸 `ValueError`。**1 条子代理洞被我降为观察**（`project_uuid` 非 str：实参在文件不 pin 项目时本就不参与裁决） | tasks/640_draw_verify_wave24.md、outputs/hole640/TRIAGE.md |
| 639 | **绘制线挖洞第二十三批（只读）**：`core/connection.py` 在线裁决 + `core/netpath.py` 离线铜路径 | 已交 **10** 条洞（中 5/低 4/边界 1）。中：坏 `REF.PAD` 仍给 `NOT_PROVEN`；`_count(unreadable) or 0` 把 `"2"`/`-1` 折成 0（⇒「无缺口」）；裸布尔 `coverage.direct.truncated` 被忽略（与顶层通道**失败方向相反**）；端点索引与 track 共用 id 字典 ⇒ track id 撞 `REF.PAD` 即**顶替 pad** 得伪 `CONNECTED`；`unused_inner_layers` 点名外层时静默缩层。缝 B 五条契约**全真**。主代理更正一处引用（`netpath.py` → `measure.py:1737-1738`）并自查 HEAD 落后三提交 | tasks/639_draw_holes_wave23.md、outputs/hole639/TRIAGE.md |
| 638 | **绘制线挖洞第二十二批（只读）**：`flaggroups.py` + `partvisibility.py`；顺带 CLI 层计时收 631B | 已交 **8** 条洞（中 3/低 5，全在缝 A；缝 B 0 条）。中：位号重复只藏第一个组件而回读答 `False` ⇒ **回读闸被绕过**；印位号（`={Designator}`）的 `Name` 行被当值行藏掉；`reach=inf` 把不可达两座合一旗。**631B 结案 = 探针伪影**：同进程 7 次编译累计 ≈126 s、`flush` 0 次，CLI 只调 `compile_page` 1 次 | tasks/638_draw_holes_wave22.md、outputs/hole638/TRIAGE.md |
| 637 | **绘制线挖洞第二十一批（只读）**：`compile_page` 阶段耗时 + 群岛端口两路对拍 | 已交 **6** 条洞（中 4/低 2）。**631B 换位**：超满页 `pack_frames` 调用 **0 次**（无 `pageArrangement`），`compile_page` 17.37/17.28 s（我复跑 18.82 s），**99.8% 在 stage 2**、`build_one_variant` 21 次 18.75 s（max 3.84 s）；**正常页 24.90 s 最慢**；唯一 liveness 断言是比值测试，看不见绝对耗时。页框不裁剪 stage 2；`crossing=()` 默认失效开放。端口两路全等 ⇒ 636B-02 为冗余死代码 | tasks/637_draw_holes_wave21.md、outputs/hole637/TRIAGE.md |
| 636 | **绘制线挖洞第二十批（只读）**：`engines/pagepacking.py` 终止性 + `core/archipelago.py` 契约 | 已交 **7** 条洞（高 1/中 2/低 4）；选面用引用矩阵（173 模块 / 23 零引用）。高：反向 keep-out **失效开放**（同矩形正向 `unsat`、反向 `packed` 且 frame 落在其中）。**631B 定案**：三态皆具名拒绝，非静默丢模块/缩几何；但实测 20000 节点仅 32 ms ⇒ **110 s 不在打包器**，仍未定位。archipelago 矩阵 29 格；`derive_archipelago_ports` 零生产调用 | tasks/636_draw_holes_wave20.md、outputs/hole636/TRIAGE.md |
| 635 | **绘制线挖洞第十九批（只读）**：`pageframe` 落图侧矩形守卫 + `changeplan` move 破坏面 | 已交 **9** 条洞（高 2/中 4/低 3）；另 5 条归位为 634/632 重复、1 条不可达、1 条 634 错账撤回。高：① 岛页支内页框相等即放行（`recorded_rect` 无一处进 `if`，属性读者生产零调用，假过矩阵 6/7）② `wireOps[*].net` 写进 `sch.place_wire` 而回读腿不读它。补证 634A-02：块比纸大报的是「outside the stated page」而非「标题栏放不进」 | tasks/635_draw_holes_wave19.md、outputs/hole635/TRIAGE.md |
| 633 | **绘制线挖洞第十七批（只读）**：禁地元素级补测 + `core/presentationspec.py`(139 KB) 专缝 | 已交 14 条洞（高 4/中 7/低 3）；`LayoutPlan` 无 `objects`（632 的 objects=0 是抽取失败）；页编译器 `keepouts=()` 时 4 个元素落标题栏块；presentationspec 46 行坏输入矩阵（`imput` 词表缺失等） | tasks/633_draw_holes_wave17.md、outputs/hole633/TRIAGE.md |
| 632 | **绘制线挖洞第十六批（只读）**：标题栏禁地全链矩阵 + `drawapply.py`(375 KB) 专缝 | 已交 11 条洞（高 3/中 5/低 3）；禁地矩阵 8 行、drawapply 判据表 16 行；页编译器不自派生禁地（给不给派生读数逐字相同）、落图守卫只对岛页开门、keep_names 计划期拒 apply 期放行 | tasks/632_draw_holes_wave16.md、outputs/hole632/TRIAGE.md |
| 631 | **绘制线挖洞第十五批（只读）**：值应判缺口清单 + `pagecompiler.py`(273 KB) 专缝 | 已交 15 条洞（高 6/中 4/低 5）；核对表 12 行 + 判据表 37 行；`grid=nan` 崩、页路径 keep-out 从不派生（622 教训页侧副本）、intent 通路已通但两本文法 0 处读 | tasks/631_draw_holes_wave15.md、outputs/hole631/TRIAGE.md |
| 630 | **绘制线挖洞第十四批（只读）**：值是否参与文法判据 + `validate --benchmark` 与 `_as_evidence` 消费 | 已交 13 条洞（高 5/中 5/低 3）；「值→判据」矩阵 25 行、24 对只改值全 `DIGEST IDENTICAL`（值零消费）；benchmark 覆盖表 20 行、3 格 fail-open | tasks/630_draw_holes_wave14.md、outputs/hole630/TRIAGE.md |
| 629 | **绘制线挖洞第十三批（只读）**：`flyback` 三个深水构造（RCD/启动/第二路分压）+ 岛链 `propose→apply→compile` 端到端 | 已交 10 条洞（高 4/中 5/低 1）；**岛链是通的**（四步全 exit 0，未 apply 时 compile exit 5），问题在零判断落无 `role` 岛；被审文件 sha256 复原 | tasks/629_draw_holes_wave13.md、outputs/hole629/TRIAGE.md |
| 628 | **绘制线挖洞第十二批（只读）**：`flyback` + `power_entry` + `grammar/__init__.py`（registry 首次审） | **部分已修** `b310378`（12/14）；**两条高留档未做**：628A-02（`bus` 取变压器任一 power 网，需「同绕组配对」判据而 spec 不记绕组分界；`P5 bus='A15'` 仍复现）、628A-03（第二路输出静默消失，需动 `_result` 证据结构；`P6` roles 与基线逐字相同） | tasks/628_draw_holes_wave12.md、outputs/hole628/TRIAGE.md |
| 627 | **绘制线挖洞第十一批（只读）**：文法四本（`base`/`ldo`/`voltage_divider`/`rc_lowpass`）04-H 表 | **已修** `1cfbb2d`（627A：被丢弃的臂与花掉的预算点名）+ `5472b0f`（627B：模块切分藏起来的分路与没人取的读数点名）；抽验 P3b 失败句点名 `nc[]` 脚、P4 拒因点名 C1/M2/M1 | tasks/627_draw_holes_wave11.md、outputs/hole627/TRIAGE.md |
| 626 | **绘制线挖洞第十批（只读）**：`grammar/ic_periphery` + `mixed_island` / `islandproposal`（`draw islands propose|apply`） | **已修** `f13c0ac`（626A：无名分器件点名）+ `cdbf749`（626B：跨声明提案拒绝）；抽验 P8 证据句点名 C3、propose 簇说明改为「已声明锚不再聚类」的解释 | tasks/626_draw_holes_wave10.md、outputs/hole626/TRIAGE.md |
| 625 | **绘制线挖洞第九批（只读）**：23 份出货规格全量 + `core/blocks.py` 加载器 / `partkind` + `textmetrics` | **已修** `7c8e6c8`（blocks 证据引用）+ `aa2cc69`（partkind CJK/接口词）：`MOS管`→transistor、`TVS管`→diode、`USB 转串口 CH340C`→ic、全角 `Ｒ１`→resistor；`param_evidence` 未声明 id 与目录型 `path` 均 REFUSED | tasks/625_draw_holes_wave9.md、outputs/hole625/TRIAGE.md |
| 624 | **绘制线挖洞第八批（只读）**：legacy 直出链（`layout`/`generate`）+ 语义分岛（`islands`）+ 规格闸（`validate_spec`） | **已修** `e11ae72`（layout：零引脚件折叠、无框件按原点判、栅格外引脚点名）+ `45d183b`（validate：轨地共网与未比较的电平拒绝）；抽验 `beyond frame` 4→0、`S6` `may proceed`→`STOPPED/class-mix` | tasks/624_draw_holes_wave8.md、outputs/hole624/TRIAGE.md |
| 623 | **绘制线挖洞第七批（上游两面，只读）**：值/MPN 解析 + `draw propose` 意图→草稿 | **已修** `1572f34`（values）+ `ebf6e51`（propose）：`RTT034702FTP` 不再产出 `'702'`、`0R`→0.0；报告新增 `sharedParts`/`unresolvedParts`、flow 边带 `nets`/`groundOnly` | tasks/623_draw_holes_wave7.md、outputs/hole623/TRIAGE.md |
| 622 | **绘制线收尾 + 未处理清单 U 系列**：placement 修复趟字典序、非岛页标题栏闸、同盒守卫、文案；随后逐条收 U-01…U-14 | **已提交**：622 收尾 `4134b8b`、U 系列 `4253a9c`（18 文件）、U-06 `70b8387`、U-10 `3dfe1fa`、572B connector 回读 `72fff89`；清单 14→2（U-05 待原输入；U-14 真机：`Line` 回读已修、`netlabels` 缺口新开、写路径待授权、566-D-1 缺第二工程）。三提交未推送 | evidence/622/UNRESOLVED.md；evidence/u06|u10|u14/；outputs/fix-verify/ |

| 706 | **近零占位孔跨层误报修复**：`ROUND + width=height=0.03937 mil`（1e-6 容差）归一化为无孔；真实孔/其它正孔径不变，不改规则或报告合同 | **已随 `4fc3eeb` 落地；P4 复验完成**：历史影响面 380/1，本轮当前文件集 **324 passed/1 skipped**；真实归档 8 条重叠 ERROR + 11 条跨层器件间距 WARN + 另 8 条跨层丝印 WARN 消失，新增 0；0 ERROR/59 WARN/21 INFO、incomplete/3。全量已跑但 211 红均非本批；其它容器/多板/CBB/新真机/Rust 未覆盖，未发布 | tasks/706_near_zero_hole_placeholder.md；tests/test_706_near_zero_hole_placeholder.py；evidence/lceda-cli-p3p4/706-near-zero.md |

## 字母/别名批号与里程碑（E / R / perf / bug98 / releases）

| 编号 | 主题 | 状态 | 证据/任务书路径 |
|---|---|---|---|
| 068Q | 0.6.8 审查质量与可复现性，含覆盖、工具、评估、范围和报告五项 | 在途 | [审查质量计划](../../tasks/review_quality_068.md) |
| 068Q1a | Q1、Q3 首批，晶振与 LED 对照、回流路径证据和可复跑评测 | 工作树 | [首批合成基线](../../tasks/review_quality_068q1.md) |
| 068Q1b | 晶振负载按板和位号记录执行结果，区分已查、缺证和漏跑 | 工作树 | [晶振负载逐对象证据](../../tasks/review_quality_068q1b.md) |
| 068Q1c | 主控供电域、电压范围和必接脚的六组独立合成对照 | 工作树 | [主控供电与必接脚](../../tasks/review_quality_068q1c.md) |
| 068Q1d | 供电、采样和回流路径的九组对照，含铜颈定位与缺证时抑制铜损估计 | 工作树 | [大电流路径与铜颈](../../tasks/review_quality_068q1d.md) |
| 068Q1e | 跨网矩形焊盘的十二组对照，含最近点迁移、异层投影与绝缘条件缺失 | 工作树 | [跨网最近铜边](../../tasks/review_quality_068q1e.md) |
| 068Q1f | 供电保护与单点开路的十六组对照，含长旁路、反向回供和逐负载缺证 | 工作树 | [保护与单点开路](../../tasks/review_quality_068q1f.md) |
| 068Q1g | 五批合成样本的逐对象覆盖矩阵，保留入口证据、评估推导和缺口 | 工作树 | [五批覆盖矩阵](../../tasks/review_quality_068q1g.md) |
| 068Q1h | 恢复审查总结的本轮安规段落与 CLI 导入 | 工作树 | [总结模板](../../tasks/review_quality_068q1h.md) |
| 068Q1i | 单独恢复安规命令分派及原联合回归 | 工作树 | [命令分派](../../tasks/review_quality_068q1i.md) |
| 068Q2a | 用填充前后两个视图核对指定焊盘是否同岛，保留路径原判 | 工作树 | [铺铜对照](../../tasks/review_quality_068q2a.md) |
| 068Q2b | 给指定焊盘补充过孔有效层与实际填充对照，原判定和退出码不变 | 工作树 | [入口和证据](../../tasks/review_quality_068q2b.md) |
| 068Q2c | 分离空载采样支路，定位主回路最窄段并估算直流铜损 | 工作树 | [入口和证据](../../tasks/review_quality_068q2c.md) |
| 068Q2d | 定位两网最近铜边，区分同层读数与投影并列出缺失工况 | 工作树 | [入口和证据](../../tasks/review_quality_068q2d.md) |
| 068Q2e | 按声明工况逐负载追踪保护路径，区分新增失路、原本无路和证据不足 | 已落 | [入口和证据](../../tasks/review_quality_068q2e.md) |
| 068Q3 | 固定开发集与留出集，按项目、规则和预设风险比较漏检、误报与成本 | 工作树 | [复跑与验收](../../tasks/review_quality_068q3.md) |
| 068S | 四类电路双工具基线的匿名独立图面盲读 | 工作树 | 盲读报告（`evidence/068s_blind/REPORT.md`）；输入哈希清单（`evidence/068s_blind/manifest.csv`） |
| E1 | 封装一致性对账 | 已落 | （无独立任务书） |
| E2 | 极性/丝印检查 | 已落 | （无独立任务书） |
| E2b | 方向不统一降 INFO | 已落 | （无独立任务书） |
| E3 | 降额物理层 | 已落 | （无独立任务书） |
| E3b | 修 focground 读错视图 | 已落 | （无独立任务书） |
| E4 | 报告整合（E 阶段收口） | 已落 | （无独立任务书） |
| bug98-A | 板框描边拼合 | 已落 | tasks/bug98-A-outline-stitch.md |
| bug98-B | footprint id 回退 | 已落 | tasks/bug98-B-footprint-id-fallback.md |
| bug98-C | 控制台 UTF-8（查证=旧 exe） | 已落 | tasks/bug98-C-console-utf8.md |
| perf-01 | 性能热力图测量 | 已落 | tasks/perf-01-measure.md；outputs/perf/heatmap.md |
| perf-02A | 生产备忘化 | 已落 | tasks/perf-02A-memoization.md |
| perf-02B | 测试侧缓存 | 已落 | tasks/perf-02B-test-cache.md |
| R1 | 桥能力补齐 | 已落（v0.5.12） | tasks/roadmap/R1-bridge-completion.md |
| R2 | PCB 审查加深 | 已落（v0.5.13） | tasks/roadmap/R2-pcb-review-deepening.md |
| R3 | KiCad 第二宿主 | 规划（0.6.0 后） | tasks/roadmap/R3-kicad-harness.md |
| R4 | 真热更 stub | 在途（阶段二待立） | tasks/roadmap/R4-true-hot-update.md；outputs/R4/design-proposal.md |
| R4a | 真热更阶段一收尾+安全设计定稿 | 已落 | `779b953`；tasks/R4a_hot_update_stage1b.md；outputs/R4/evidence.md |
| R5 | SPICE 远景侦察 | 规划（冻结） | tasks/roadmap/R5-simulation-recon.md |
| 路线图任务包 | tasks/roadmap/ 五包+README | 已落 | tasks/roadmap/ |
| 六PR合并 | PR #77–#82 合并+修补波 | 已落 | （无独立任务书） |
| 测试制度与发布闸 | 三闸纪律入文档 | 已落 | docs/testing-doctrine.md |
| dsh-market 上架 | 上架 awesome-dsh-plugin+仓库 topics | 已落 | PR #5981 |
| DSH STORE 适配 | dsh-plugin 0.1.2 lib 入库+repository | 已落 | `344f2e1`/`4489750`/`5475f35`/`c04ae32` |
| release v0.5.0 | 补 4 天拖欠（画法编译器全链） | 已落 | `560dae4` |
| release v0.5.2 | 107/108/109/111/111a/111b | 已落 | `a46acbd` |
| release v0.5.7 | 绘制线封存转 PCB 主线 | 已落 | — |
| release v0.5.8 | E 阶段四件 | 已落 | — |
| release v0.5.9 | 157 daemon 自动拉起 | 已落 | — |
| release v0.5.10 | 审查正确性大修 | 已落 | `d6896fd` |
| release v0.5.11 | 地族隔离+connector 诚实化 | 已落 | — |
| release v0.5.12 | R1 桥能力补齐 | 已落 | — |
| release v0.5.13 | R2 PCB 审查加深 | 已落 | tag `v0.5.13` |
| release v0.5.14 | 挖洞修复+192 批+190S | 已落 | tag `v0.5.14`（`5914ee2`/`f2c53ae`） |
| release v0.5.15 | 515B + 516（201C 踢出） | 已发（tag `v0.5.15`） | tasks/SCHEDULE.md |
| release v0.5.16 | 520 + 521 + 522（审查线资料获取三连）+ 绘图推演简报；内测 | 已发（tag `v0.5.16`，prerelease） | tasks/SCHEDULE.md；PROGRESS |
| 524 | **v0.5.16 挖洞补做**（5 缝只读 swarm，12 条高严重级全修：引文闸子串/pin 未绑引文/两规则绕档位/审计无 dest/offline 假话/shelf 清身份/null 变 verified） | 已落（`8c87070`） | PROGRESS；6 条新回归 |
| release v0.5.17 | v0.5.16 的洞修复；内测 | 已发（tag `v0.5.17`，prerelease）；v0.5.16 notes 已标「请用 0.5.17」 | tasks/SCHEDULE.md |
| 525 | **新布局目标**：CP-SAT 六轮推演收口 + 两处真缺陷修复（`_elbow_route` 拐点漏检 → netlist 并点；布局里缺 pin/文字行净空 → 21 处 pin 尖被邻居 value 行埋葬）。新增 `placement.pin-text` 项（topology 轮开） | 已落（`bbf85a4`） | `tests/test_525_pin_text_row.py`；PROGRESS |
| 526 | **走廊不是瓶颈**：探针筛选零收益（restart 0 本来就 7/7 通且代价最小）；reserved 审计推翻上一条（清空 60 个预留道后 `goal_wall` 逐字不变）；真凶是 `U4.1` 压在 `R8` 值行上沿。**「文字行参与占位」试过又撤回**：`presentation_nolocks` 上 pin-text 1.5→1.0、走廊消失，但 A/B 在整页 presentation 上从「拒 `SEC_12V`」退化成 14 条 `text-overlap`（代价项只看见器件行，readability 还数电源旗/网名/旗名）——**只做一半的约束比不做更差** | 结论已记，代码撤回 | PROGRESS；`experiments/reserved/`（`.tmp_corridor`） |

## 补充归档：tasks/SCHEDULE.md 历史批次与已裁小节原文

- **来源文件**：`tasks/SCHEDULE.md`（2026-12-22 精修前版本）。
- **移出范围**：原第 3–7 行（两条过时顶部 blockquote）、第 42–80 行（0.6.8 绘制线批次流水）、第 92–127 行（当前主攻/历史主攻与逐批读数）、第 130–149 行（已裁并落账与已结案小节）。
- **归档日期**：2026-12-22。
- **敏感信息审查**：全部来自本仓库已跟踪公开文档，不含密钥、个人隐私或工程容器文件；历史读数不改写。
- **阅读纪律**：以下均为历史时点快照，**非现行排期或当前规则**；现行排期见 [`tasks/SCHEDULE.md`](../../tasks/SCHEDULE.md)。
- **链接说明**：相对 Markdown 链接已按 `docs/archive/` 深度重锚；指向 `evidence/`、`outputs/`、`.tmp` 或本地产物的 Markdown 链接改为行内代码路径，其余正文逐字保留。

### 1. 顶部过时 blockquote（原第 3–7 行）

> **2026-10-17 岳裁：v0.6.0 押后到 10 月底**。这段时间不发新版，打磨存量功能，
> 主攻**原理图绘制质量**（目标：先把一个模块画好；布线和布局算法重写），
> 岳会跑测试用例给反馈。0.6.0 的 122 E 阶段 + 高速 A 档冻结到月底前一周再动。

> **当前议题（2026-11-25，568/569 第三批挖洞修复集成）**：`outputs/hole568/TRIAGE.md` 的 32 条 reproduced 已由 580–595 在工作树修复并逐批复验（580 另收 572-F 五项 SVG；597/597B 把 9 处 HOME 测试隔离迁到 `setenv`；598 新建 shared 包根 `home.py`；599 收 route/provenance 测试兼容；600 修 3 条 540 owner 计数）。最终全量 `12 failed / 12743 passed / 26 skipped / 2 xfailed in 3100.49s`，其中 3 条计数已单独修复（聚焦 50 passed），**剩 9 条已登记基线（564/579 线），未跑第三轮全量，12746 不是实测数**。Connector **900 passed** + typecheck；DSH **218 passed / 1 skipped** + typecheck/build；Rust **177 passed / 4 ignored**；合同与仓库卫生通过。**未提交、未推送、未部署、未发布**，真机/V3/V4/容器/多板/CBB 未覆盖，suspect 未修。本议题不改变发版节奏，汇总见 `evidence/596/INTEGRATION.md`。

### 2. 0.6.8 绘制线批次流水（原第 42–80 行）

**2026-12-16 泛化推进（岳明确授权）**：713A 建立四题匿名化和并联扰动对照，生产未改。713B 窄补丁无候选，生产恢复。713C/D/E 排除文字单根因、确认旗墙归属并证实异网脚尖重合。713F 左移一格虽分离脚尖，R8.2 地旗仍无位，136 个单盒负控 0 命中，局部方案停止。713G 四组联合座位均为空，生产构建 0 次，MCU 当前候选族停止。714A/B 已完成隔离光耦离线覆盖，1 候选、两地两旗独立、37 项回归通过，两项地网变异均先红后恢复绿。下一步按 LDO 新型号和反激分区继续留出验证，不把局部空集写成全局无解，也不把隔离分组写成安规或视觉通过。见 714A/B 证据（`evidence/714a_draw/REPORT.md`）。见 713A（`evidence/713a_draw/REPORT.md`）、713D（`evidence/713d_draw/REPORT.md`）、713E（`evidence/713e_draw/REPORT.md`）、713F 候选停止（`evidence/713f_draw/CANDIDATE-REPORT.md`） 与 [713G 任务书](../../tasks/713g_parallel_joint_seat.md)。

**715A 已关闭 LDO 的 IN/OUT 角色缺口（离线指定范围）**：归一化只在 `grammar/ldo.py` 的局部 profile 副本生效，公共 IN/OUT 角色不改。真实 LDO3 使用解析器原始 UUID 键，旧代码 0 候选、新代码 1 候选，9/9 脚与三组导体通过，hard/grammar 为空；邻域 **161 passed / 2 skipped**，IN、OUT 两项变异各 3 failed，恢复后 6 passed 且 SHA 一致。下一步优先验证别名与既有同名脚同网/异网边界及更多真实 LDO 符号；未做视觉、真机、全量或发布。见 715A 报告（`evidence/715a_draw/REPORT.md`）。

**715B 补齐同网重复脚回归，生产未改**：IN/VIN 同 SUPPLY、OUT/VOUT 同 REG 各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据含别名和 one role, one node。全部 8 条通过，邻域 **163 passed / 2 skipped**；IN、OUT 两项变异各 **5 failed / 3 passed**，恢复后 8 passed 且 SHA 一致。后续扩展更多真实 LDO 符号与原生视觉，不把同网/异网边界外推为任意 LDO 或真机通过。见 715B 报告（`evidence/715b_draw/REPORT.md`）。

**715C 视觉闸未通过**：真实 LDO3 的离线匿名图经独立盲读判 fail，两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，GND/IN 脚号误读。保存的两条 finding 与 checker 空列表已分开，715A 已加勘误。下一批先解决有依据的电源旗 profile 与轨名表达，再重编和盲读；不得用未实测合成旗冒充真实库，不端当前图、不写真机。见 715C 报告（`evidence/715c_draw/REPORT.md`）。

**715D 补旗对照完成但视觉仍失败**：B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的 VCC_5V/VCC_3V3/GND 各 1 旗且轨名电压最清楚。A/B/C 独立盲读仍全部 fail，剩余左侧 IN/GND 走线歧义。下一批只诊断左侧回流，不再调网名或旗标；夹具别名不冒充新实测，生产未改、不端图。见 715D 报告（`evidence/715d_draw/REPORT.md`）。

**715E 左侧细节通过，整页待验**：同一份 C 布局的 4× 左区图经独立盲读，U1.1 可追到底部 GND，U1.3 与 C1.1、VCC_5V 同网且支旗未接 GND，IN/GND 无短接。此前小图疑点为分辨率误读，生产与布局未改。下一批只用同布局复核高清整页及 R1/出画去向，不端当前整页结论为通过。见 715E 报告（`evidence/715e_draw/REPORT.md`）。

**715F 离线整页三关通过**：同一 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪，主审另核 S-22。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，生产与布局未改。后续转向更多真实拓扑与原生回读，不把夹具别名或离线整页通过写成真机交付。见 715F 报告（`evidence/715f_draw/REPORT.md`）。

**716A 隔离光耦视觉未过**：补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持，PC817 方框圆点缺内部图元，AN excess 140。盲读误称 R2.2=AN、副边无正电源，已按网表校正，不把误读当拒因。下一批先接有依据的 PC817 原生符号，另批评估输入串阻自然摆位，安规与真机未做。见 716A 报告（`evidence/716a_draw/REPORT.md`）。

**716B PC817 原生图元使 B 离线三关通过**：A 方框 fail，B 的内部 LED、光敏管、光箭头及支路交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。生产与布局未改，原生历史捕获不冒充当前实测，安规与真机未做。后续转向其它真实拓扑与原生回读。见 716B 报告（`evidence/716b_draw/REPORT.md`）。

**717A MCU 密图视觉未过**：补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉被误读为电源支路，BOOT0_N excess 350，另有 GND excess 310。下一批做 R2/去耦地局部高清和 NC 标记复核，生产未改、真机未做。见 717A 报告（`evidence/717a_draw/REPORT.md`）。

**717B R2/C5 局部视觉仍未过**：电气分组正确，但 C5 VCC 竖线距 R2 本体仅 0.5，R2.2/C5.1 相隔 5，4× 下贴线并被误读为串联支路。零宽盒无穿越、hard 为空，无电气短接。下一批只修可视间隙，长网与 NC 另留。见 717B 报告（`evidence/717b_draw/REPORT.md`）。

**717C R2/C5 可视贴线已修，局部独立视觉 pass**：普通旗标阶梯以 2 单位间距偏好选择保 S-22 的偏置，C5.1 先直出 5 再横移 20，最小 gap 4.528；生产候选、28 wired、52 未提及脚、saved/hard 保持。关联 focused 90 项通过，两类变异先红恢复。整页 NC/长网/原生未做。见 717C 报告（`evidence/717c_draw/REPORT.md`）。

**717D NC 合同纠偏**：原 MCU 显式 NC=0，52 是未提及脚，不能未经授权打叉。LayoutPlan/write_preview 无 NC 入口，drawapply 无 NO_CONNECT 写入。717A–C 新增勘误，旧证据与 manifest 不改，当前文档改用 unmentioned。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 717D 报告（`evidence/717d_draw/REPORT.md`）。

**717E BOOT0_N 标签声明未出候选**：default、reserved-auto、reserved-straight 均在 C5.1 VCC 旗处拒绝 7 变体，没有视觉验收。生产未改，不能把声明试验写成自动长网修复。下一批做标签/旗标联合通道选位，不再重试 stub 模式。见 717E 报告（`evidence/717e_draw/REPORT.md`）。

**717F 显式 BOOT0_N 标签路径三项视觉 pass**：联合旗标错位、标签属性框预约和同轴优先得到 1 候选；R2.1 竖直 5、U1.12 水平向左 5，旧 U 线消失，C5 gap 4.5。三类变异先红恢复，focused 21+39 项通过。自动长网策略、公共地和原生未做。见 717F 报告（`evidence/717f_draw/REPORT.md`）。

**717G 自动过弯标签当前停止/未验收**：实际 >2 弯的两成员 signal 自动派生标签，来源与短网对照曾过 191+39 focused；主代理高倍发现 C5 横段穿 R2.2 pin wall。guard 后显式 0 候选、自动回 U 线，当前 2 failed, 6 passed。下一步新增通用合法首段方向/横向行，不得删除 guard。见 717G 报告（`evidence/717g_draw/REPORT.md`）。

**717H 拒绝 70 外轴并保持停止态**：70 单位远座位违反 `FLAG_LEAD_LIMIT=60`，已撤回，生产恢复 `9148DD9B…AC4BFD`。≤60 单行、fits 与五腿搜索均无解；主代理上限/pin-wall 3 passed，合并聚焦 2 failed, 23 passed。下一步做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排。见 717H 报告（`evidence/717h_draw/REPORT.md`）。

**717I 局部座位重排通过，717G/F 红项转绿**：拒因驱动 branch 件沿行轴外移，完整 build/gate 与墙钟预算复用。C5 左移 10，自动/显式均 1 候选，近端旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。后续转向未见拓扑与声明扰动，不以参考模板冒充泛化。见 717I 报告（`evidence/717i_draw/REPORT.md`）。

**717J 机制对照完成**：逆向支持关系推导、首次适配、成功登记和局部回退，未证明全局联合求解或文字进入碰撞。Boardwise 补真实文字包络、独立 readability、逐脚和审计回退。717K 预注册非 MCU R/C 四输入，验预约因果、字形宽度、三成员标签与 P44，拒绝图片相似度指标。见 机制对照（`evidence/717j_draw/MECHANISM-MAP.md`） 与 试验预注册（`evidence/717j_draw/NEXT-EXPERIMENT.md`）。

**717K-K6B HOST_OUT 单项通过，下一批 T3 native-off-carrier**：`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**，两类生产变异先红、恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批只处理 T3 在 `module_plan` 中 OUT 名字离载体的拒绝；K5 的 GND、支路、S-22、小蓝标和原生/全量未做。见 K6B 主审（`evidence/717k_draw/K6B-MAIN-REVIEW.md`）。

### 3. 当前主攻/历史主攻与逐批读数（原第 92–127 行）

## 当前主攻（2026-11-24：566–579 修复集成在途）

- **566–578 的 14 条 reproduced 已逐批修复并独立复验**：569 标题栏、570 空页、571 页面锁、572/573/574 量化/合线/census、575 文本、576 empty-legacy、577 实时写闸、578 删页回读；579 另关闭 575 引入的内置 sum 舍入回归。每批任务书与 `evidence/<批号>/PARENT-ACCEPTANCE.md` 已落，Connector **900 passed + typecheck**；DSH **218 passed / 1 skipped** + typecheck/build；Rust fmt/clippy/test 通过（**177 passed / 4 ignored**）；最终全量 Python **12343 passed / 26 skipped / 2 xfailed / 9 failed**，9 条与 564 既有失败逐名一致，没有本批新增红项；不写成全仓全绿、已提交或已发布。

## 历史主攻（2026-11-17：548P138 机制通过/整图未通过；P142/P143/P144 未提交、P145 规划）

- **548P138 当前点（2026-11-17）**：3V3 联合座位经一次 cheapest 单脚 seed 反馈通过真实首次plans（chain=5、expansions=6、聚焦 77 passed），完整候选首拒前移为 C3.2/BUZZ；**整图未通过**。`drawcompiler=24f13da5…`、`placement=f550f6ea…`，HEAD `3d4a0d5e`，混合工作树保留。证据 `evidence/548P138/README.md`。
- **548P142/P143 机制通过、未提交（2026-11-17）**：detour+foreign使C3.2/BUZZ与3V3联合成立，多成员网不可裁决使完整543i恢复9 passed；P142回归3 passed，P143/P141合计18 passed。drawcompiler `87f82009…cd5473`，placement `0674eb38…96bb82`，证据 `evidence/548P143/README.md`。
- **548P144 固定glyph场景通过、未提交（2026-11-17）**：固定terminal glyph纳入port-columns的scene.solids/bodies，C1.2消失；新测试3 passed、两项变异，drawcompiler `976a4c2c…b2ea`。
- **548P145 下一缺口（规划，未实施）**：只查U1.18 local-label exception与LED2_K/LCD_SCK回放冲突，任务书 `tasks/548p145_u18_label_replay.md`。禁止删除名称、移动固定terminal、扩reach/GAP/预算/页框或恢复P124实验；只有真实 `ok=True` 才做逐脚/渲染/视觉。
- **548P140 已由用户落地**：`cb44c2e` 一次性提交历史绘制批次，`4271fea` 完成0.6.2发布准备；原六批不重复执行。提交前集成13红转入后续小批，任务书 `tasks/548p140_draw_history_commits.md` §7。
- **548P141 DSR修复（已随 `c80eb2c` 落地）**：placement任一端点无origin即不可平移修复，基线3红/修复3过、两项变异、聚焦69 passed，SHA `752ef006…3f11`；543i后续CTS脚侧拒绝及其他红项分批，任务书 `tasks/548p141_net_endpoint_repair.md`。

- **548J 当前停止点（2026-11-13）**：A `serviceGroups` 合同、页面切片与两项变异已验收；B1目标测试22 passed、交接组合233 passed/1 skipped，但当前合成图有CFG_A/PWR大回环，主代理视觉拒收，独立builder不再续写。最近脚端子行等实验未形成正例，真实WiFi未消费，B1真机/独立变异/全量四线未做。当前 `drawcompiler=11b2b3b9…`（B1前058a3032…），工作树混合未提交；P44人工页/P42/P43/Board2不动，P45空白，daemon已停。**下一批不是自动接续，先由岳裁保留人工页/批准清理/重设计**；权威交接`evidence/548J/HANDOFF.md`，任务书 `tasks/548j_pullup_joint_seats.md`。
- **已收口、不进后续清理或重设计批**：P43 automatic 单岛真机（`saved_unverified`，DRC开放项另记）、T1强制topology三岛、F1A LED分压链族、H3–H6/P1宿主绑定与端口列。较早基线`drawcompiler=058a3032…`、`drawapply=f713895f…`、`placement=326d96e9…`、`voltage_divider=2f67af65…`。
- **另行排期（不夹带）**：①`pagepacking` unsat 分支回填 `nodes` 的报数口径修复（单文件、单批、带负例，不动判据/gap/max_nodes）；②整页成立后才谈548E真机（单独真机合同，P43不代替）；③547G仍是**独立暂停**的agent-adjusted收口，不因P43/P44关闭。
- **回归边界**：548D较早全量 **10973 passed / 26 skipped / 1 xfailed / 1 failed / 1 warning**（唯一红为既有panel路由次数）；Connector 740、DSH 137/1、Rust 177/4 是当时的读数，**不是当前B1全量**。当前只复跑交接组合233 passed/1 skipped，命令见 `evidence/548J/HANDOFF.md` §7。

- **547S 098 scene08基线修复（2026-11-11）**：岳指出绘制线全量仅115/116两条failed；逐commit证明547S统一支路网尺的合法拒因变化，场景不产图、localSeats无影响。保留pre_547s旧版后依法重钉114基线与116 hash，生产未改。主代理相关四文件 **93 passed**，变异先红并cp/hash恢复。证据`evidence/548D/scene08-baseline-repair.md`。最终全量 **10775 passed / 26 skipped / 1 xfailed / 0 failed / 0 errors**，两条目标测试均消失，绘制线全绿（另有1条既有编码警告）。

- **548D3C1 MCU本地供电/BOOT0/GND（2026-11-11，离线三关通过）**：岳明确先修MCU、右侧标签后置。serviceLayout.localSeats=true显式启用服务支路，C1/R1联合落座，BOOT0直连，3V3/GND本地旗取代外框；主代理亲看定稿MCU/三岛SVG通过本地结构，C1六文件 **126 passed**，两项变异先红恢复。第一轮全量158 failed/22 errors暴露误用旧serviceLayout，C2以默认关闭的localSeats子键恢复；旧失败族81 passed、本批六文件129 passed。旧panelGroups逐候选兼容、CH34 pinned不变。下一步才处理右侧标签、真实整页与强制topology，不进入548E。证据 `evidence/548D/service-seat/mcu-local/final-c1.md` 与 `compat-local-seats.md`。最终全量**岳复验绘制线全量2 failed**；本 agent混合工作区全量 **10702 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning**，含其他线未提交改动与既有环境项，不能全归绘制线，不称全绿；最终源码变异6红后cp恢复15 passed，hash一致。

- **548D3B7 KEY/LED独立岛（2026-11-11，离线三关通过）**：岳明确两功能可独立成岛。共同power coreless bank、return侧向驱动的纵向支路与全组旗桩联合选档已接生产；三岛automatic compile、页闸、逐脚通过，LED/KEY独立岛渲染由主代理签收，缺省行为与CH34 pinned不变。**当前只与岳共同规划MCU整页边界名/布局和强制topology，不重开LED/KEY，不进入548E**。最终证据 `evidence/548D/service-seat/semantic-islands-final.md`。

- **548A 语义窄门：完整 N≥3 面板支路出口通过（2026-11-08，限已测电路族；A-R 补齐灯/蜂鸣器）**：上一轮坐标窄门已回退；本批按证书 §7 补G9「同宿主同回流支路组」——同一宿主、同一 other 网、两脚件、组 ≥3 才改行向体位，只读网表拓扑与符号脚数，不调坐标阈值/权重。547A 命中 8/9，`--runxfail` 2 passed、出现`[XPASS(strict)]` 后摘标（断言未动）2 passed；4 个负控（`201b`×2、`119`、`120`、`534`）gate 开/关均 **74 passed / 2 skipped**。邻域 3 条红为工作树既有（gate 关同红），`test_547_named_pin_plan` 4 个 error 仍是沙箱 `os.scandir`。**548A 完整 N≥3 面板支路出口通过（限已测电路族，A-R 已补灯/蜂鸣器），仍未跑真机/未落画布、不记自动整页**；548B 串联语义不属本批。

- **548C 扰动与组合部分通过（2026-11-08）**：固定 547A 电气夹具，只换表面；A 同功能换符号4/4、C 长网名 2/2、D 允许姿态 2/2 过；B 长位号/长值行 0/3 被结构化拒绝（**过拟合**）；E 2–3 岛组合 0/2，卡在 mcu 的 GND 7 脚被画成 4 节点。CH343/CH340 既有 pinned 几何前后逐字节 identical。未跑真机/未落画布；证据 `evidence/548C/`。
- **548C2 多岛共享电源网统一未通过（2026-11-08，批次前提被证伪）**：E2/E3 的 `layout-unsat/modules[mcu]`与岛数无关——547A 自己的 mcu 在 `gndClustering.radius=100` 下**同样** 4 节点失败，它的绿来自出厂测试不传预算。真缺口三层：模块层拆分地零命名陈述、页面端口用裸成员名查按脚号建的 `_pin_points`、页面label 兜底压住 `texts[7] 'LED'` 且 `segments[20]` 竖命名。「不拆」已被反证（GND 母线横穿 `parts[U1]`）。生产代码零改动；4 负控 74 passed / 2 skipped、547A 2 passed、CH34 pinned 逐字节不变。**2026-11-08 岳已裁定：禁网络标签、允许库内旗标**；落地由 C7/C7A/C7B（三次未通过）另批。证据 `evidence/548C2/`。

- **0.6.0 四个功能门槛均已完成**：① `200A/200B/200C` 随 `d2130b7` 入库；② 542 P0 反激整页三关、岳人眼和关闭重开验收通过；③ `527D3` 已落；④ `527D2` 已落。早期诊断和失败读数保留在任务书中，不再当作当前进度。
- **本版追加内容**：540 平台准备、CH343 示例、V4 首批单 PCB 工作流，以及 #89 稳压器/FB同网测量与证据披露修复。V4 归档的**多 PCB 逐板**已在工作树完成（038P，未提交，`test V4` 两个空板对账），多文件合流守卫（038P1，未提交）也已落：同名库**相同副本允许**、**分歧拒绝**、**重复 PCB 拒绝**、无 uuid 板按文件名命名；**真实多板 + 库工程、真实 PCB 位图和部分样本语义**仍是公开边界（守卫目前只有合成证据）。
- **本版验收已完成**：全量测试、真机、三件发布件与保密闸分别记录；服务端哈希在 Release上传后回读。不用旧批次的绿读数替代本版，不把 `incomplete/partial` 写成板级通过。
- **0.6.x**：绘制算法与 Rust strangler 并行；`041` 跨板网络、V4 后续样本与真实多板 + 库工程按任务书分批；`R4 stub` 仍冻结，未经岳裁不复活。算法与迁移不同批，shared/全量/真机串行。
- **非阻塞**：R6 的 `L2b`/`L2c`；`529` 去耦分类空白带；`527C2` 跨视图 note 按几何分两句。
- **存量打磨**：岳跑测试用例 → 反馈 → 修复，循环。
- **543J 并联去耦双端共旗返修（2026-11-05 工作树）**：岳发现 P36 的 +5V 共旗而GND 不共旗；根因是所有 branch 的 other_net 被写死 `SHARE_ALONE`，未进入距离判断。现仅同一 owner/shared_net/other_net 的并联支路开放回流端共簇，CC 等异信号端仍独立。新页 **P37=`6087631c7d711217`**：C5/C6 的 GND 合法绕行距离 90≤100，共一面旗；

### 4. 已裁并落账与已结案小节（原第 130–149 行）

### 2026-10-19 已裁（四条，落地见 `tasks/528_060_gate.md`）

- **R4 → C**：先做 `update-connector --no-reload`（528A），stub 冻结到 0.6.x 之后。
- **191D → 数值不动**：`200 / 300 / 800 / 200` mil 保持；改立 `529` 分类空白带（2.2µF/4.7µF 落 unknown）。
- **绘图线磨清楚了才能发 0.6.0**：判据取 roadmap §4 的锚 + §8 三条区域级裁定（不新造判据）。
- **527D3 + 527D2 在 0.6.0 前完成**：从 0.6.x 规划升为 0.6.0 阻塞项。

### 2026-11-08 已裁并落账

- **548B 全部按推荐**：`seriesBranches` 数据合同已由548B1落地，41条新测试通过；548B2 跨文档校验（不做几何）与 548B3 正例 + 不可落座负例通过，「禁止静默回退」已落地；548D 仍不得用 LED 直连或 agent 坐标冒充完整串联，自动整页需另行复验。
- **548C2① / B3 禁止网络标签、允许库内旗标**：C7/C7A/C7B三次路径均未出候选，生产零改动；剩余是聚簇与预留/布线契约，另派小批，不得恢复标签或放宽网表闸。

### 仍待裁

- 121 反激规划落图（10-06 暂停；绘图线 201E/进针/文字行之后才轮得到）
- R4 `stub` 是否复活（冻结到 0.6.x 之后再看；前置是**去工作电脑 `About…` 读一次宿主版本**——若那是 3.2.149，懒求值会让 stub 同样不生效，真该做的是升级宿主）
### 已结案（2026-10-19，527E）

- **两份过时 DRAFT 标注归档**：051 早有「已被 052 取代」横幅；088b-deltas 三条偏差已由岳 10-02 逐条裁定并随 followups 落账，本轮加归档横幅，只留作裁决原文。
- **189A1 不改**：`read_stackup.used_copper_layer_ids` 维持「文档声明口径」。改读 `effective_layer_ids` 会把通孔盘的内层带进 used 集，与 `test_125_pcb_measure.py::test_foc_main_board_used_layers` 的实读 `[1,2,16]`（岳 2026-10-07 亲裁值）冲突；裁决注释已在 `core/measure.py:321`。
