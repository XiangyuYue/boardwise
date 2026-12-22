# `.epru` / `.epro2` format notes (reverse-engineered)

Reverse-engineered on 2026-09-12 from `tests/fixtures/llc_board.epro2` (LLC
full-bridge secondary-side board; `editorVersion 3.2.121`, PCB document
`editVersion 3.2.91`, 3.0 MB, 11,798 records). Claims are tagged **[confirmed]**
(directly observable in the fixture, or a measurement with one plausible
reading) or **[inferred]** (a hypothesis not cross-checked against editor
rendering or a second board).

The reverse-engineering history, probe logs and earlier survey corrections are
in
[`docs/archive/epru-format-history-2026-12.md`](archive/epru-format-history-2026-12.md)
(2026-12-22). Section numbers (§1–§13) are stable: `src/boardwise/` and the
format tests cite them.

---

## 1. Container

`.epro2` is a ZIP archive. **[confirmed]**

| Entry | Size | Note |
|---|---|---|
| `IMAGE/` | 0 | directory entry |
| `project2.json` | 141 B | project metadata |
| `LLC全桥副边.epru` | 3,091,255 B | the record stream |

```json
{"title": "LLC全桥副边", "cbb_project": 0, "editorVersion": "3.2.121",
 "introduction": "", "description": "", "tags": "[]"}
```

- **Match the `.epru` member by extension, never by name** — the entry name is
  mojibake'd Chinese. **[confirmed]**
- A backup may contain several `.epru` files; the parser picks the largest.
  **[inferred]** (one on the fixture)
- `editorVersion` 3.2.121 vs per-document `editVersion` 3.2.91: record both.
  **[confirmed]**

## 2. Record framing

One record per line: `{envelope-json}||{body-json}|` followed by `\n`.
**[confirmed]**

```jsonc
{"type":"LAYER","ticket":1,"id":"[\"LAYER\",1]"}||{"layerType":"TOP","layerName":"Top Layer", ...}|
```

- Envelope fields: `type`, `ticket` (monotonic edit counter), optional `id`
  (opaque, or a JSON array serialised as a string such as `"[\"LAYER\",1]"`),
  optional `firstTicket`, optional `client` (consistency-view tie-breaker, §13).
  Array ids are composite keys: parse them with `json.loads`, they are *strings*
  in the envelope. **[confirmed]**
- Line shapes: `{env}||{body}|`; `{env}|||` (empty, terminated); `{env}||`
  (empty, terminator missing — the real V4 EOF shape); `{env}` (malformed). The
  fixture's last line is the unterminated `BLOB`. **Empty body** counts in
  `empty_body_records` and is, under 038U1, the id's **atomic tombstone**.
  **[confirmed]**

## 3. The stream is a concatenation of documents

Every document starts with a `DOCHEAD` record whose body carries `docType`. The
stream is not one flat board — it is a library plus the design. **[confirmed]**

The fixture has 252 documents: 83 SYMBOL, 81 FOOTPRINT, 81 DEVICE, 1 SCH,
1 SCH_PAGE (1,821 records), **1 PCB (1,419 records)**, 1 BOARD, and 1 each of
CONFIG, FONT and BLOB (per-document counts are archived).

```jsonc
{"type":"DOCHEAD","ticket":68375}||{"docType":"FOOTPRINT","client":"20ac4b53a32a3d96",
 "uuid":"a29b576e85021282","updateTime":1772353699198,"version":"943d6248e79077b28fa49707e182de5c",
 "editVersion":"3.2.91","user":{"uuid":"a29b576e85021282"}}
```

**Consequence:** everything *copper* comes from the single `PCB` document.
`LAYER` (2,628 records), `PRIMITIVE` (622), `ATTR` (2,420) and friends repeat
once per document, so the whole-file census is dominated by library content.
Anything counting records for board-level purposes must segment first.

### 3.1 A project can hold several boards, and the stream says which pages belong to which **[confirmed]**

```
SCH_PAGE.META.schematic  ->  SCH.META.board  ->  BOARD.META.title
```

The folder format carries the same chain in the index JSON:
`profile.sheets[<page uuid>].schematic_uuid` →
`profile.schematics[<uuid>].board` → `profile.boards[<uuid>].title`.
A page whose `schematic` reference dangles must not be guessed into a board:
one board → fold in, several → an explicit `unattached` group.
`boardwise.parsers.schematic.board_partition` is the one reader of all this;
`build_project_model` turns it into one model per board (040b).

## 4. Units and coordinate frame

**All coordinates and dimensions are in mils (1/1000 inch).** 1 mil = 0.0254 mm.
**[confirmed]** — six independent measurements agree:

| Field (fixture value) | mil | mm | Why it is decisive |
|---|---|---|---|
| `VIA.viaDiameter` = 39.37 | 39.37 | **1.000** | a standard 1 mm via |
| `VIA.holeDiameter` = 19.685 | 19.685 | **0.500** | 0.5 mm drill, half the via |
| outline 6102.3622 × 3149.6063 | — | **155.00 × 80.00** | a sane board size |
| C7 pad pitch 295.28 (2 × 147.64) | 295.28 | **7.50** | footprint `CAP-TH_L12.5-W5.0-P7.50-D1.2` |
| C7 `hole.width` = 47.244 | 47.244 | **1.20** | that footprint's `D1.2` |
| `LINE.width` = 60 | 60 | 1.524 | plausible power trace |

**y increases upwards** (right-handed). **[inferred, but tightly constrained]**
The outline rectangle `["R", -1.811, -3.189, 6102.3622, 3149.6063, 0, 150]` and
negative copper y (pads -3034 … -94, vias/tracks -3075 … -186) fit only with
the height along **−y** (board y = -3.19 … -3152.80); a regression test asserts
no element falls outside the outline. Component `angle` is in degrees, positive
**anti-clockwise** in that frame. **[inferred]** — not verified against the
editor; the fixture's symmetric angles would hide a sign error.

## 5. Layers

`LAYER` records in the PCB document map `layerId` → name. Copper layers have
`layerType` in `{TOP, BOTTOM, SIGNAL, PLANE}` (`COPPER_LAYER_TYPES`); `MULTI` is
the multi-layer designation and a filled region on it counts as copper on every
layer. **[confirmed]** (type names literal; the copper class is **[inferred]**).

| id | layerType | name |
|---|---|---|
| 1 | TOP | Top Layer |
| 2 | BOTTOM | Bottom Layer |
| 3 | TOP_SILK | Top Silkscreen Layer |
| 4 | BOT_SILK | Bottom Silkscreen Layer |
| 5 | TOP_SOLDER_MASK | Top Solder Mask Layer |
| 6 | BOT_SOLDER_MASK | Bottom Solder Mask Layer |
| 7 | TOP_PASTE_MASK | Top Paste Mask Layer |
| 8 | BOT_PASTE_MASK | Bottom Paste Mask Layer |
| 9–10 | *_ASSEMBLY | assembly layers |
| **11** | **OUTLINE** | **Board Outline Layer** |
| 12 | MULTI | Multi-Layer (through-hole pads live here) |
| 13 | DOCUMENT | Document Layer |
| 14 | MECHANICAL | Mechanical Layer |
| 15–46 | SIGNAL | Inner1 … Inner32 |
| 47–57 | HOLE / 3D_SHELL_* / DRILL_DRAWING / OTHER (Ratline) | … |
| 71–100 | CUSTOM | Custom1 … Custom30 |
| 361 | SUBSTRATE | Dielectric1 |

### 5.1 `LAYER_PHYS` — the fabricated stackup **[confirmed]**

`LAYER` is what the *editor* knows (all 32 inner layers on a 2-layer board);
`LAYER_PHYS` is the fabrication truth — one record per **physical** layer,
copper or dielectric, ordered by `zIndex`. Consumed into
`BoardGeometry.stackup` as `StackupEntry` rows sorted by `z_index`.

```jsonc
{"type":"LAYER_PHYS","ticket":…,"id":"[\"LAYER_PHYS\",361]"}||
{"material":"FR4","thickness":59.449,"permittivity":4.5,"lossTangent":0,
 "isKeepIsland":true,"zIndex":5}
```

| key | lands in | note |
|---|---|---|
| `material` | `StackupEntry.material` | free text, verbatim (`FR4`, `外层铜厚1oz`, `7628 RC49% 8.6mil`, `-`) |
| `thickness` | `StackupEntry.thickness` | **mils** (1 oz copper 1.378, a 1.5 mm core 59.449) |
| `zIndex` | `StackupEntry.z_index` + the sort key | only the *ordering* means anything, never the magnitude (llc 1…9, 毕设FOC 1000/1002/9000) |
| `permittivity` | `StackupEntry.permittivity` | **182** — Er |
| `lossTangent` | `StackupEntry.loss_tangent` | **182** — Df |

**A non-positive value is 未声明, not a value**: both dielectric columns read
`None` for `0` and for a missing key — 「the file did not state one」. `null`
and `0` are two spellings of one meaning. **[confirmed]**

## 6. Records that carry board geometry

### 6.1 `COMPONENT` — a placed instance **[confirmed]**

```jsonc
{"type":"COMPONENT","ticket":67151,"id":"ef9d4d4060179ba4","firstTicket":58058}||
{"partitionId":"","groupId":0,"layerId":1,"x":5175.0035,"y":-170,"angle":180,
 "attrs":{"Unique ID":"gge2b62e3e2007d9e5c","Channel ID":"$1I145082",
          "Origin Footprint":"CAP-TH_L12.5-W5.0-P7.50-D1.2","Contributor":"LCSC",
          "spicePre":"C","nameAlias":"Capacitance"},"locked":false,"zIndex":-1}
```

`x`/`y` are the placement origin in board coordinates, `angle` the rotation.
The component carries **no pads** — see 6.3.

**A placement on the bottom face (`layerId` 2) flips the footprint's own local
`y` axis.** **[confirmed — 192A, live-calibrated]** A footprint-local `(lx, ly)`
then lands at `R(angle) · (lx, −ly)` — the flip comes **before** the rotation.

**This is *not* the `mirror_x ∘ CCW(angle)` transform** 189A2 settled for
schematic symbols, and the two must not be tied together: `transform_point`
(`core/geometry.py`) mirrors a **schematic** symbol on a page, while
`ComponentPlacement.transform` places a **footprint** on the other board face.

### 6.2 `ATTR` — attributes hanging off another object **[confirmed]**

```jsonc
{"type":"ATTR","ticket":67155,"id":"ef9d4d4060179ba4e12","firstTicket":58062}||
{"parentId":"ef9d4d4060179ba4","layerId":3,"x":5450.0035,"y":-135,
 "key":"Designator","value":"C7","keyVisible":false,"valueVisible":true,
 "fontFamily":"default","fontSize":45,"strokeWidth":6,"angle":360,...}
```

`parentId` links to the owning object. The keys that matter for review are
`Designator`, `Device` and `Footprint`:

| key | value | used for |
|---|---|---|
| `Designator` | `C7` | the human reference — the key of `DesignModel.components` |
| `Device` | `be59313648131898` | **uuid of a DEVICE document** — library metadata (§10) |
| `Footprint` | `ee8589d6ab3bfe1c` | **uuid of a FOOTPRINT document** — pad shapes |

The uuid-valued keys are easy to confuse with names: the PCB carries *no*
`Value` attribute here (value comes from DEVICE, §10), and
`COMPONENT.attrs["Origin Footprint"]` is the **imported** footprint — stale
after a swap. Measured: 47 `Designator`, 47 `Device`, 43 `Footprint`;
`Device` resolved **47/47** against 81 DEVICE documents. **[confirmed]**

### 6.3 `PAD` — pad shape, in a FOOTPRINT document, footprint-local **[confirmed]**

Pads are **not** in the PCB document. They live in the FOOTPRINT library
document and are expressed relative to the footprint origin.

```jsonc
{"type":"PAD","ticket":25,"id":"e9"}||
{"groupId":0,"netName":"","layerId":12,"num":"1","centerX":-147.64,"centerY":0,
 "padAngle":0,"hole":{"holeType":"ROUND","width":47.244,"height":47.244},
 "defaultPad":{"padType":"ELLIPSE","width":70.866,"height":70.866},
 "specialPad":[],"padOffsetX":0,"padOffsetY":0,"relativeAngle":0,"plated":true,
 "padType":"NORMAL","topSolderExpansion":2,...}
```

- `layerId` 12 (MULTI) = through-hole; 1 = top-side SMD. `hole` present ⇒
  through-hole; absent ⇒ SMD. **[inferred]**
- `hole.holeType` is `ROUND` or `SLOT` **[confirmed — 162b]**. `ROUND` usually
  has `width == height` (the diameter); differing values occur and `0 × 0` is
  the "no hole" placeholder. `SLOT` (always `width > height`, e.g. 86.62 ×
  47.24) puts the **long** axis in `width`, so `hole.width` is not a diameter
  there; `hole_diameter` is `None` for a slot.
- `netName` is **empty here** even on the board — the net comes from `PAD_NET`
  (6.4). **[confirmed]**
- `plated` is the hole-wall plating flag（「是否金属化孔壁」; v3 writes `1`/`0`）；
  the editor's drill export splits PTH from NPTH on it. Every one of the 3583
  PAD records in the board fixtures says `true` (SMD pads and M2/M3 screw holes
  included), so no fixture carries an NPTH. The parser reads it tri-state:
  `True`/`1`, `False`/`0`, else `None` ("did not say", still a barrel). An NPTH
  pad is **no barrel**: only the outer faces its land is on, or no layer when
  the land is no larger than the hole. **[confirmed — R2-2]**
- `padAngle` / `relativeAngle`: recorded, not applied to the position.
  **[inferred — unused]**

### 6.4 `PAD_NET` — pad ↔ net association **[confirmed]**

```jsonc
{"type":"PAD_NET","ticket":67152,"id":"[\"PAD_NET\",\"ef9d4d4060179ba4\",\"1\",\"e9\"]","firstTicket":58059}||
{"partitionId":"","padNet":"$1N144224","padLen":null,"attrsMap":{}}
```

The id is a **4-tuple**: `["PAD_NET", <component id>, <pin number>, <pad element id>]`.
The association is: this pin of this placed instance of this footprint pad sits
on `padNet`. Indexing by `(component, pad id)` with a `(component, pin)` fallback
resolved all 47 components on the fixture.

The official `TPadNet` puts the same triple **in the body** — `componentId`,
`padNum`, `padId` — alongside `padNet` (and requires `padLen` /
`propagationDelay` in 3.4+; absent here and unread). The 3.2.91 fixture carries
only `padNet`, so the parser accepts either: body fields first, id tuple as
fallback. **[confirmed — both forms supported]**

Only **121 of 390** `PAD_NET` records carry a body (the rest are empty-body, §2).
11 instantiated pads have no net — plausibly mechanical / mounting holes.
**[confirmed count, inferred reason]**

### 6.5 `VIA` **[confirmed]**

```jsonc
{"type":"VIA","ticket":66940,"id":"e81b6a6b48f31806"}||
{"partitionId":"","groupId":0,"netName":"CHS","ruleName":"","centerX":2560,"centerY":-2500,
 "holeDiameter":19.685,"viaDiameter":39.37,"viaType":"NORMAL",
 "topSolderExpansion":null,"bottomSolderExpansion":null,"locked":false,"unusedInnerLayers":[]}
```

Has a direct `netName`; no `layerId` (vias span the stack).

### 6.6 `LINE` — a straight track **[confirmed]**

```jsonc
{"type":"LINE","ticket":68006,"id":"07c8e25c3fa445ec"}||
{"partitionId":"","groupId":0,"netName":"CHG","layerId":1,"startX":2345,"startY":-2970,
 "endX":2265,"endY":-2970,"width":60,"locked":false,"zIndex":-1}
```

### 6.7 `POLY` — polygon; two very different roles **[confirmed]**

Board outline:

```jsonc
{"type":"POLY","ticket":65328,"id":"e0","firstTicket":1589}||
{"groupId":0,"netName":"","layerId":11,"width":10,
 "path":["R",-1.811,-3.189,6102.3622,3149.6063,0,150],
 "polyType":"BOARD_OUTLINE","locked":false,"zIndex":-1}
```

Ordinary polygon (105 of 106 in the PCB document):

```jsonc
{"type":"POLY","ticket":67534,"id":"707d9937a87845a5"}||
{"groupId":0,"netName":"","layerId":6,"width":118.1102,
 "path":[2193.7905,-2523.7905,"L",2279.998,-2609.998,2279.998,-2709.996],
 "polyType":"NORMAL",...}
```

- `polyType` is the discriminator: `BOARD_OUTLINE` records name the board frame.
  A frame can be several records (a rounded rectangle splits into 16);
  `_stitch_outline` joins endpoints, failures land in `outline_fragments`, and
  `_is_board_shaped_ring` rejects degenerate rings (zero area/bbox, duplicate
  vertices). **[updated 2026-10-16]**
- **Copper vs not (162b)**: a `FILL` / `POLY` / `POUR` on a copper layer
  (`TOP` / `BOTTOM` / `SIGNAL` / `PLANE`) or `MULTI` goes to
  `BoardGeometry.pours`; everything else goes to `non_copper_shapes`; an
  undefined layer stays copper (unknown, never dropped). Many `NORMAL`
  polygons here are mask openings on layer 6 (empty `netName`) — not all copper.
  **[inferred]**
- **`ARC` in an artwork `path`** (162b): a FOOTPRINT `POLY` / `FILL` uses the
  `POURED` encoding `[sweep, x, y]` (§6.9); both readers (`_path_points`,
  `_artwork_path`) skip the sweep and keep the endpoint.
- `path` rectangle form: `["R", x, y, w, h, rotation, cornerRadius]`.
  **[inferred]** — the fixture cannot tell `(x, y, w, h)` from
  `(x1, y1, x2, y2)` (`x` ≈ 0); height-along-−y is forced by §4.
- `rotation` is about the rectangle's **own stored `(x, y)` corner**,
  counter-clockwise in the y-up frame. **[confirmed — 038K]** Straight-corner R
  path only: `cornerRadius` is ignored and `_ring_points` refuses a rotated
  `BOARD_OUTLINE`.

### 6.8 `FILL` — filled region, usually a real pour **[confirmed]**

```jsonc
{"type":"FILL","ticket":69814,"id":"de532d473516ee3b","firstTicket":66135}||
{"groupId":0,"netName":"CHS","layerId":1,"width":0.2,"fillStyle":"SOLID",
 "path":[[1545,-2770,"L",1270,-2770,1225,-2725,1225,-2625,1520,-2330, ... ,1545,-2770]],
 "isBridgingCopper":false,"networkList":[],"refs":[null]}
```

The path is **nested one level deeper** than `POLY`'s. `netName` is populated,
so this is the record type that actually carries pours with nets (25 in the PCB
document).

### 6.9 `POURED` — the result of pouring **[confirmed]**

```jsonc
{"type":"POURED","ticket":58344,"id":"[\"POURED\",\"e294\"]","firstTicket":1612}||
{"pourFill":[{"strokeWidth":0,"fill":true,
  "path":[73.33,-93.9,"L",76.39,-96.96,73.31,-96.96,"ARC",0.1803,73.298,-96.96008,"L", ...]}]}
```

Its id tuple names the element poured from; the parser borrows its `netName`
and `layerId`. `ARC` appears here and in FOOTPRINT artwork (§6.7) as
`[sweep, x, y]`, sweep first, an angle (45.0, 28.27, 50.80; 0.1803 = radians);
the parser drops the sweep and keeps the point.

`pourFill` is an **array** (one region can pour several disjoint islands).
`fill: true` + `strokeWidth: 0` is copper; `fill: false` + non-zero width is the
region outline. Only the former is copper; one polygon per `fill: true` entry.
**[confirmed by measurement]**

> **Coordinates: `board = 10 × local`, origin (0, 0), no flip. [confirmed]**
> `pourFill[].path` is not in board coordinates; the 1:10 scale is constant
> (not DPI/grid), confirmed on 30 of 35 rect-anchored records. Competing origin
> hypotheses leave filled points outside their parent region; this one leaves
> none (`tests/test_135_poured_result.py`).

> **Parent link:** the second id slot resolves to a `POUR` on most records and
> to nothing on the rest (27 / 24, 33 / 22, 3 / 1, 0 / 4 across four boards).
> Orphans are not another type and no ticket, id scan or `LAYER_FILL` recovers
> their id: the copper parses but the net is gone — counted on
> `ParseStats.poured_orphans`, `net=None`. A region precedes its result (135 of
> 135 links are forward), so one pass suffices. **[confirmed]**

### 6.10 `NET` — net metadata, not geometry **[confirmed]** **[consumed since 182]**

```jsonc
{"type":"NET","ticket":69974,"id":"[\"NET\",\"$1N144223\"]","firstTicket":57540}||
{"netType":null,"specialColor":null,"retLine":true,"differentialName":null,
 "isPositiveNet":false,"equalLengthGroupName":null}
```

The **net name is the record's id tuple** (`["NET","D+"]`), not a body key. PCB
net names mix schematic names (`DC-`, `DC+`, `CHS`, …) with internal ids
(`$1N144223`). Many bodies are empty: 73 records / 47 empty on the llc backup.

**182 consumes three body keys** into `BoardGeometry.net_meta[<net name>]`
(`NetMeta`):

| key | lands in | meaning |
|---|---|---|
| `differentialName` | `NetMeta.diff_pair` | the editor's own differential-pair group name |
| `isPositiveNet` | `NetMeta.diff_positive` | which member of the group is positive |
| `equalLengthGroupName` | `NetMeta.equal_length_group` | the editor's equal-length group |

`netType`, `specialColor` and `retLine` stay unread (`netType` is `null` on every
fixture and has no `NetMeta` slot; the other two are display options). An empty
body declares nothing and gets **no** row — 「absent, not empty」. `isPositiveNet`
is carried verbatim and is **not derivable from the name** (older backups
disagree). **[confirmed]**

## 6.11 PCB `ARC` records (550A: data only)

A top-level `ARC` in a **PCB document** is consumed into `ArcGeometry` with its
`id` / `netName` / `layerId` / start / end / `angle` / `width` / `arcType` /
`locked` / `zIndex` preserved. The angle's unit and screen direction are **not
verified**, so the reader derives no centre, radius, tangent, length,
intersection or containment. `BoardGeometry.arcs` and `NetGeometry.arcs` group
these facts by net; legacy `element_count` / `track_length` / `bbox` and
`_net_shape_records` exclude them. `summary()` adds `arcs` only when present. A
same-net ARC downgrades a negative `pcb net-path` result to `INDETERMINATE`; it
cannot become a path edge. A footprint `ARC` command is different and handled
by §6.7. Tests: `tests/test_550a_arc_copper.py`.

## 7. Records present but not consumed

`ParseStats.unconsumed_types` (copper walk, llc fixture): `RULE` (242
whole-file), `RULE_SELECTOR`, `RULE_TEMPLATE`, `PRIMITIVE`, `ELE_PLACEHOLDER`,
`META`, `CANVAS`, `ACTIVE_LAYER`, `PANELIZE`, `PREFERENCE`, `SILK_OPTS`,
`DIMENSION`; `GROUP` is not in the PCB walk. `STRING` / `TEXT` are consumed by
the silk pass but this census still counts them. `LAYER_PHYS` was never on it;
`NET` left in 182; `POUR` / `REGION` in 162b.

- **`RULE` / `RULE_SELECTOR`** — the design rules (`safeClearance`,
  `trackWidth`, …) with per-net selectors, the natural input for a real DRC:
  ```jsonc
  {"type":"RULE","ticket":74,"id":"[\"RULE\",\"SAFE\",\"safeClearance\"]"}||{...}
  {"type":"RULE_SELECTOR","ticket":59675,"id":"[\"RULE_SELECTOR\",[\"NET\",\"VS2\"]]"}||{...}
  ```
- **`STRING` / `TEXT` — silkscreen text** — **consumed since 152** into
  `BoardGeometry.silk_texts` / `.silk_shapes`. A **PCB** `STRING` is free text
  (`CLK`/`DIO`/`GND`), a **FOOTPRINT** `STRING` a printed *mark* (`+` / `-` /
  `*` / `1`/`2`/`3`) instantiated per placement, and a **designator** an `ATTR`
  with `key="Designator"` and its own x/y/angle/fontSize/layerId/valueVisible,
  joined by `parentId` — stored per placement, not rendered from the footprint.

  **No glyph advance in the format:** `fontSize` is the text height; width is a
  *model* (`rules/pcb/silk.py::ADVANCE_BAND`), so a consumer must state its
  ratio. **Bottom-face silk boxes are in the *bottom view's* frame** **[confirmed
  — 190S]**: anchor in board coordinates, direction in the x-mirrored frame;
  the box is the top-face box **reflected in x about the anchor** — advance axis
  `u = (cos a, sin a)` with x negated (= `u(180 − a)` with the glyph's own side
  mirrored); it reduces to "along `±u(a)`" only at quarter turns
  (`SilkText.frame_axes`).
  A `source == "footprint"` string is excluded (already posed in board frame by
  `ComponentPlacement.transform`).

  FOOTPRINT `POLY`/`FILL`/`CIRCLE` primitives become `silk_shapes` per placement
  with both frames and layers from `LAYER` (3 `TOP_SILK`, 48 `COMPONENT_SHAPE`,
  49 `COMPONENT_MARKING`, 50 `PIN_SOLDERING`); layer 49's pin-1 dot is **not**
  silkscreen (Gerber prints 3/4 only).

- **`REGION` — a copper-prohibition area — consumed since 162b.**
  ```jsonc
  {"type":"REGION","ticket":…,"id":"528d5108078ee52a"}||
  {"partitionId":"","groupId":0,"layerId":2,"width":0.2,"prohibitType":["COPPER"],
   "path":[["CIRCLE",1768.425,-370,93.8415]],"locked":false,"name":"PROHIBIT",
   "regionType":"PROHIBIT"}
  ```
  Filed as `BoardGeometry.prohibit_regions` (board coordinates); read since R2-1
  by `pcb-keepout-violation`. `prohibitType` is **words** (`["COPPER"]`) although
  both specs document numeric codes. `COPPER` = 「禁止覆铜」, applied to poured
  copper on the same layer (or every layer on layer 12); `regionType` is
  `PROHIBIT` or `CONSTRAINT`.
  A `POURED` island's `path` is a ring list: outline plus one ring per **void**
  (foreign pads, keepouts). `_path_points` keeps the first ring; `_path_rings`
  (R2-1) keeps all rings with `ARC`s expanded (`[sweep, x, y]`, CCW if positive).

## 8. Parser behaviour

`boardwise.parsers.epru`:

- One streaming pass: read the zip member → split lines → decode envelope and
  body → segment by `DOCHEAD` → keep only the PCB, FOOTPRINT, DEVICE and SYMBOL
  documents (`epru_stream.KEPT_DOC_TYPES`) → instantiate pads → build
  `BoardGeometry`.
- **One parse, two views.** `load_epro2_source()` returns an `Epro2Source`
  whose PCB document is walked **once** into a cached `PcbContext`.
  `build_board_geometry()` (copper) and `build_design_model()` (netlist) both
  read that context, so the views cannot disagree and stats are never
  double-counted.
- Unknown types count in `stats.unknown_types`; malformed lines count in
  `stats.malformed_records`; both are skipped, never fatal.
- Empty bodies count in `stats.empty_body_records`; the 038U1 consistency view
  retires older live versions of the id and keeps a `body=None` ordering
  boundary (§2, §13). Raw counters are not recomputed.
- No PCB document: returns an empty `BoardGeometry` (schematic-only backups
  still batch).
- `stats.records_by_type` is the **whole-file** census; `stats.pcb_records` and
  the element lists are PCB-document only. Do not compare them directly.

### 8.1 Schematics: a SYMBOL pin attribute is owned by `parentId` **[confirmed]**

A SYMBOL document's pins arrive as `PIN` records and their attributes
(`Pin Number`, `Pin Name`, `Pin Type`) as `ATTR` records whose `parentId` is the
pin's element id — the `PIN` row's own `id`, or the synthesised `e<zIndex>` a V3
export writes for `NO_CONNECT` parents. **Position is not ownership** (042's
lesson, one level down): 3.2.186's incremental save appends a changed pin's
attributes to the **end** of the document.

- Read attributes by `parentId`, never adjacency: the 级联多电平 module symbol
  keeps `Pin Number` `'3'..'10'` after its last `PIN` row, while the FPC board's
  PS7516 symbol has every pin's attributes before its `PIN` row; position-based
  reading loses or misnumbers pins in both orders.
- A pin with a position but no `Pin Number` anywhere is dropped whole and
  counted in `ParseStats.pins_dropped_no_number`; no committed fixture drops one.
- A `PIN` row's `id` and the synthesised `e<zIndex>` **may differ** (12 golden
  PIN rows), and one pin's ref can equal a *neighbour's* id (`id=e1,e2`, refs
  `e2,e3` in the synthetic eprj3 stream) — keep the two indexes apart.

## 9. Deviations from the earlier survey

The earlier survey (`docs/api-survey.md`) and the task brief were right about the
container and framing; the full correction list and measurements are in the
[历史归档](archive/epru-format-history-2026-12.md). In short: 252 concatenated
documents (not one board); pads live in FOOTPRINT documents; empty-body records
exist; 11,798 records (not 11,799 — the last line has no terminator); `PAD_NET`'s
id is a 4-tuple; y increases upwards; `editVersion` is per document and differs
from the project `editorVersion`. Each fact is stated in §2–§4.

---

## 10. Library metadata: the DEVICE join → `DesignModel`

`.epro2` has no netlist file: `parsers/epro2_model.py` rebuilds the same
`DesignModel` as `parsers/enet.py` from the placed board, so L1 rules run on
either input unchanged. The join is **placement → DEVICE**:

```
PCB ATTR key="Device" (value = DEVICE uuid)
      └─> DEVICE document, META record
             ├─ title        -> Component.value fallback, props["DeviceTitle"]
             └─ attributes   -> Value / Supplier Part / Manufacturer / ...
```

The DEVICE `META` is the official `TMDevice` (`title`, `source`, `tags`,
`images`, `attributes`); attribute keys are the **same strings** the `.enet`
export uses. Measured on the fixture (47 placed components):

| `Component` field | source | filled |
|---|---|---|
| `designator` | `ATTR key="Designator"` | 47 / 47 |
| `value` | DEVICE `Value`, else DEVICE `title` | 47 / 47 (only **10** have a real `Value`) |
| `footprint` | FOOTPRINT doc `title` behind `ATTR key="Footprint"` | 43 / 47 |
| `lcsc_part` | DEVICE `Supplier Part` | 44 / 47 |
| `manufacturer` | DEVICE `Manufacturer` | 44 / 47 |
| `mpn` | DEVICE `Manufacturer Part` | 44 / 47 |
| `datasheet` | DEVICE `Datasheet` | 36 / 47 |
| `props` | DEVICE attributes + instance `attrs` + `Device` / `DeviceTitle` / `Footprint` / `FootprintName` | all |
| `pins` | footprint pads (`num`) + `PAD_NET.padNet`; names via SYMBOL (`Pin Name`, 131a) | 117 pads → 118 pins |

**`Pin.name`** is filled since 131a via `placement → DEVICE →
attributes["Symbol"] → SYMBOL` (`Pin Name`): 122/122, 33/33, 49/49 and 47/47
placements across four board fixtures; empty if no SYMBOL documents exist.
Deliberately left empty: **`Component.role` / `Component.block`**.

A value-string convention: **unset attributes are the literal `"null"`** (not
missing/empty); the parser normalises `"null"`, `"None"`, `"-"` and `""` to `""`.

### What differs from an `.enet`-sourced model

Two structural differences can change findings on the *same* board:

1. **Only placed parts exist.** `.enet` lists every schematic component;
   `.epro2` only what reached the PCB.
2. **`value` is a display string.** `.enet` uses `Value` (33/50 on `board24v`);
   `.epro2` uses `Value` **or the DEVICE title** (10/47 real `Value`), so
   value-driven rules see different strings — `R1` → `"10k"` parses, `Q1` →
   `"B3M040065H"` does not.

Measured on the fixture: `boardwise review tests/fixtures/llc_board.epro2`
reports 47 components / 25 nets / 0 ERROR / 7 WARN, all `decoupling-per-ic`
on `U1`–`U7` (supply nets `DC+` / `DC-`; no `C`-prefixed part on a `U` pin
net). *(2026-09-21, task 015: that rule is retired — the same run now reports
0 ERROR / 0 WARN / 0 INFO; the paragraph above is the measurement it was made
from.)*

Net names come straight from `PAD_NET.padNet`; there is **no** id → friendly
name lookup in `NET`: the 73 llc records carry the net's own declaration row
(§6.10) or display options, not a mapping; `$1N…` is EasyEDA's auto-name for an
unlabelled net. 25 nets are used by pads here. **[confirmed]**

## 11. Encrypted and unreadable backups

EasyEDA Pro's *save as (local)* dialog has an optional **encryption** checkbox;
encrypted input is unreadable here:

- `.epro2` (encrypted) — not a ZIP (`zipfile.is_zipfile()`).
- `.eprj2` (SQLite *project* database) — `project_history` blobs are
  **aes-128-gcm**: key = `project_history.key` (32 hex → 16 bytes), IV = history
  uuid (hex → 16 bytes), plaintext gzipped, 16-byte tag appended (out of scope).
- A ZIP whose entries carry the encryption bit (general purpose bit 0).

All three raise `EncryptedProjectError` with the advice *"if the export was
encrypted, re-export it with that option disabled"* instead of a `BadZipFile` /
`JSONDecodeError` stack. The CLI prints it and exits `2`.

## 12. Calibration against the official V3 documentation

Reference: <https://github.com/easyeda/easyeda-pro-format-skill> (MIT), cloned
to `.ref/easyeda-pro-format-skill` (commit `b2170ff`, 2026-09-09). It publishes
per-primitive field tables and JSON Schemas for SCH_PAGE / SYMBOL / PCB /
FOOTPRINT / DEVICE — a **newer** revision than the fixture (`editVersion
3.2.91`): several fields it marks required do not exist here.

The per-claim calibration table is in the
[历史归档](archive/epru-format-history-2026-12.md). Equivalently: framing,
`docType` segmentation, units, `COMPONENT.angle`, `ATTR` fields, the `Device`
join, pad shapes in FOOTPRINT docs, `LINE` / `FILL` / `POLY` fields and
`DEVICE.META` match the official schemas; `y`-up stays inferred; `PAD_NET` body
triples are supported both ways; `padLen` / `propagationDelay` are newer than
the fixture; the `POURED` `board / 10` path is confirmed by measurement while
parent links are only partly resolvable (orphans counted, not guessed). The
current official reference moved to `easyeda-format-skill` (§13).

## 13. Record consistency and tombstones (038U1–U2)

The current official reference is
[`easyeda-format-skill` SKILL.md](https://github.com/easyeda/easyeda-format-skill/blob/4fcab1747d47b2ae01d7f93a485859970c5cf933/SKILL.md);
its「最终一致性」and「删除怎么表达」state the rules directly:

- the competition key is **document + normalised id**; envelope `type` is not a
  key, so an `ATTR` and a `TEXT` under one id compete;
- the larger `ticket` wins, then the larger source `client` in lexicographic
  order (the old 2.0 note's smaller-client direction is explicitly obsolete);
- an empty body is an **element tombstone**, while `DELETE_DOC` with
  `{"isDelete":true}` is a **document tombstone**. `isDelete:false` can revive a
  document. The two forms are not interchangeable.

`iter_epru_records()` is the raw framing view (stream order, original counters);
`resolve_document()` / `resolve_records()` and
`split_documents(..., consistent=True)` give the model-input view shared by
schematic, PCB and library readers. A duplicate winner takes the id's first
slot (schematic adjacency); a winning empty body stays `body=None`.

An invalid ticket, a top-ticket tie without a client, or conflicting payloads
at one `(client,ticket,id)` stays **unresolved** rather than settled by stream
order. `ParseStats.consistency_unresolved` counts them; `coverage.parseIncomplete`
and the non-zero-only `consistencyUnresolved` disclose them; settled groups use
`consistency_duplicate_groups` and do not gate.

`DELETE_DOC` is a known record type now; `deleted_documents` / `deletedDocuments`
report confirmed deletion without adding to `recordsDropped` or `parseIncomplete`.
`isDelete:false` revives a document, an empty `DELETE_DOC` body means
not-deleted, and an invalid or unsettled marker keeps the document and
increments `consistency_unresolved`.

Out of scope: multi-`DOCHEAD` physical merging, collaborative pend/revoke, Rust
consumption of the resolved view, type-prefix stripping; only exactly equivalent
JSON-array ids merge, different arrays are never guessed to be the same id.
