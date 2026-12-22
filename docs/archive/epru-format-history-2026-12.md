# `epru-format` 历史归档（2026-12 清理）

## 归档元数据

- **来源**：`docs/epru-format.md`（清理前 973 行；基线 commit `9e93f8910cf2618dae4ccdc9668711616c955643`）中被移出的历史逆向过程、实测取证、夹具计数与旧勘误原文；逐段原行段见各节标题。
- **原行段**：原第 3–22、67–74、87–99、115–134、150–162、192–220、247–268、288–297、315–336、350–359、400–434、474–514、524–551、580–691、728–755、759–780、818–857、894–899、901–917、919–925、956–961 行。
- **目标路径**：`docs/archive/epru-format-history-2026-12.md`（git 跟踪归档）。
- **归档日期**：2026-12-22。
- **敏感信息审查结论**：原文全部来自本仓库已跟踪公开文档 `docs/epru-format.md`，不含密钥、凭据、工程容器文件或个人隐私，未引入外部材料。
- **阅读纪律**：**历史逆向记录非现行规范**。本文件只保留取证过程、旧测量与已被替换的旧表述；现行格式定义以 [`docs/epru-format.md`](../epru-format.md) 为准。

---

## 1. 原前言：逆向日期、夹具与置信度约定（原第 3–22 行）

Reverse-engineering date: 2026-09-12.
Fixture: `tests/fixtures/llc_board.epro2` — an LLC full-bridge secondary-side
board, `editorVersion 3.2.121`, PCB document `editVersion 3.2.91`, 3.0 MB,
11,798 records.

There was **no official documentation** when these notes were written;
everything below was derived by reading the fixture. An official (MIT) type
reference has since been published and every inference was re-checked against
it — see [§12 Calibration against the official V3
documentation](../epru-format.md#12-calibration-against-the-official-v3-documentation). Each
claim is tagged:

- **[confirmed]** — directly observable in the fixture, or a measurement that
  only has one plausible reading.
- **[inferred]** — a reasonable reading that has *not* been cross-checked
  against editor rendering or a second board. Treat as a hypothesis.

Corrections to previously recorded facts are listed in
[§9 Deviations from the earlier survey](../epru-format.md#9-deviations-from-the-earlier-survey)
— read that section first if you already know the format, then read §12.

---

## 2. 原 §2：空 body 记录与 038U1 墓碑读数（原第 67–74 行）

- **Empty body**: a record may carry no payload, written as `{envelope}|||`.
  The raw framing reader counts it in `empty_body_records` and yields no body.
  Since 038U1, the model-input consistency view reads it as the official
  **atomic tombstone** for that id: a winning empty body retires every live
  version but remains as an ordering boundary. On the original fixture 558 of
  11,798 records are like this, and none has another version under the same id,
  so its model reading is unchanged. **[confirmed]** — this was **not** in the
  earlier survey.

---

## 3. 原 §3：文档类型计数（docType census）（原第 87–99 行）

| docType | Count |
|---|---|
| SYMBOL | 83 |
| FOOTPRINT | 81 |
| DEVICE | 81 |
| DOCHEAD (schema) | — |
| BOARD | 1 |
| SCH | 1 |
| SCH_PAGE | 1 (1,821 records) |
| **PCB** | **1 (1,419 records)** |
| CONFIG | 1 |
| FONT | 1 |
| BLOB | 1 |

---

## 4. 原 §3.1：多板链实测（原第 115–134 行）

Measured 2026-09-26 on six real exports (1 to 3 boards each; the 毕设 project has
3 boards, 3 schematics and 4 pages, one board owning two of them — a board is not
a page):

```
SCH_PAGE.META.schematic  ->  SCH.META.board  ->  BOARD.META.title
```

The same chain in the **folder** format lives in the index JSON:
`profile.sheets[<page uuid>].schematic_uuid` → `profile.schematics[<uuid>].board`
→ `profile.boards[<uuid>].title`. The official example's `P1.esch2` really does
carry its sheet uuid in the `SCH_PAGE` DOCHEAD (`ea6d0c40a1576515`), which is
what makes the link resolvable without path guessing; a sample that declares
neither (`tests/fixtures/eprj3_synth`) is one implicit board.

A page whose `schematic` reference dangles is a page no schematic registers
(measured: an injected orphan page), and it must not be guessed into a board:
one board → fold in, several → an explicit `unattached` group.
`boardwise.parsers.schematic.board_partition` is the one reader of all this, and
`build_project_model` turns it into one model per board (040b).

---

## 5. 原 §4：y 轴向上与角度旋向的推断（原第 150–162 行）

**y increases upwards** (right-handed). **[inferred, but tightly constrained]**
The outline rectangle is `["R", -1.811, -3.189, 6102.3622, 3149.6063, 0, 150]`
and *every* copper coordinate on the board is negative in y — pads span
y = -3034 … -94, vias/tracks y = -3075 … -186. That only fits inside the
outline if the rectangle's height runs along **−y**, i.e. the board occupies
y = -3.19 … -3152.80. Under the alternative reading (height along +y) all
copper would sit off the board, which is impossible. A regression test asserts
that no element falls outside the outline.

Component rotation: `angle` is in degrees, positive **anti-clockwise** in that
right-handed frame. **[inferred]** — not verified against the editor, and the
fixture's angles (0 / 90 / 180 / 270 / -90) are symmetric enough that a
sign error would not show up in bounding boxes.

---

## 6. 原 §5.1：`LAYER_PHYS` 消费历史与介电常数实测（原第 192–220 行）

`LAYER` is what the *editor* knows (all 32 possible inner layers on a 2-layer
board); `LAYER_PHYS` is the fabrication truth — one record per **physical**
layer, copper or dielectric, ordered by `zIndex`. `boardwise.parsers.epru` has
consumed it into `BoardGeometry.stackup` since 125a (a `StackupEntry` per
record, sorted by `z_index`); 182 added the two dielectric columns.

```jsonc
{"type":"LAYER_PHYS","ticket":…,"id":"[\"LAYER_PHYS\",361]"}||
{"material":"FR4","thickness":59.449,"permittivity":4.5,"lossTangent":0,
 "isKeepIsland":true,"zIndex":5}
```

| key | lands in | note |
|---|---|---|
| `material` | `StackupEntry.material` | free text, verbatim (`FR4`, `外层铜厚1oz`, `7628 RC49% 8.6mil`, `-`) |
| `thickness` | `StackupEntry.thickness` | **mils** (1 oz copper 1.378, a 1.5 mm core 59.449) |
| `zIndex` | `StackupEntry.z_index` + the sort key | only the *ordering* means anything, never the magnitude (llc uses 1…9, 毕设FOC 1000/1002/9000) |
| `permittivity` | `StackupEntry.permittivity` | **182** — Er |
| `lossTangent` | `StackupEntry.loss_tangent` | **182** — Df |

**A non-positive value is 未声明, not a value**: llc writes `permittivity 0` on
its copper layers and `lossTangent 0` on its `FR4` core beside a real Er of 4.5,
毕设FOC 1.0.0 writes `0` in *both* columns of all 13 records, and the
DCDC-12V9V转5V3V3 backup writes `null` where 毕设FOC writes `0` — one meaning,
two spellings. So both columns read `None` for 0 and for a missing key, and a
consumer that wants a dielectric constant reads `None` as 「the file did not
state one」. Measured real numbers: llc's `FR4` core (361) is Er 4.5, its two
solder masks (5/6) are Er 3.3 / Df 0.02, and 智能药箱's core is Er 4.5 / Df 0.02.
**[confirmed]**

---

## 7. 原 §6.1：底面翻转实测与真机校准（原第 247–268 行）

The measurement is the board's own copper (a pad's centre must sit on its own
net, and the tracks carrying that net are drawn at the real positions): over
every bottom-face pad of every `.epro2` fixture, exact landing on a same-net
copper endpoint is 54 unflipped vs **69** with the local-`y` flip, no pad loses
its landing, and the "own-net margin" reading sums to −4049.5 mil unflipped vs
**+2731.3 mil** flipped. **Live** (editor 3.2.186, connector 0.5.13): an
AMS1117-3.3 (SOT-223) placed to `layer: bottom` at rotation 0 and 90, read back
through `pcb.readback` and cross-checked against the parsed `.epro2` — **8/8 pins
within 0.057 mil**. Evidence: `outputs/192a/evidence.md` §1.

**This is *not* the `mirror_x ∘ CCW(angle)` transform 189A2 settled for schematic
symbols, and the two must not be tied together.** They are both "a mirror", but they answer different
questions: 189A2's `transform_point` (`core/geometry.py`) is a **schematic**
symbol placed mirrored on a page — a pose in canvas space, adjudicated by wire
endpoints — while this one is a **footprint** mounted on the other board face, a
change of the library's own frame. On the same pads the `mirror_x ∘ CCW` reading
scores 49 exact (below the unflipped 54 and the flip's 69) and makes 16 pads
*worse* than doing nothing — at 0°/180° it reverses the two pads of a chip part
while the file's own `PAD_NET` puts pin 2 on pin 1's copper. The two are equal
only at 90°/270°, which is exactly why a reading that only looks there gets the
wrong answer. `ComponentPlacement.transform` (`core/geometry.py`) is the live
implementation and its docstring carries the full argument.

---

## 8. 原 §6.2：ATTR 计数与 Origin Footprint 测量（原第 288–297 行）

**[confirmed]** — on the fixture: 47 `Designator`, 47 `Device`, 43
`Footprint` (the 4 without a footprint also have no pads). `Device` values
resolved **47/47** against the 81 DEVICE documents.

Note the two uuid-valued keys are easy to confuse with names: the PCB carries
*no* `Value` attribute at all on this fixture (value comes from the DEVICE
document, §10), and `COMPONENT.attrs["Origin Footprint"]` is the footprint
the part was **imported** with, which goes stale when the designer swaps it
(measured: C1 has `Origin Footprint` `CAP-TH_L7.9-W3.5-P7.50-D0.5-S2.4` but
sits on the FOOTPRINT titled `CAP-SMD_L8.0-W6.0-LS11.4`).

---

## 9. 原 §6.3：孔型与 `plated` 历史取证（原第 315–336 行）

- `hole.holeType` is `ROUND` or `SLOT` **[confirmed — 162b]**. A `ROUND` hole
  usually has `width == height` (the diameter), but 9 records over the fixture
  set spell `ROUND` with two **different** dimensions (a USB shield hole at
  126 × 118.1102 mil) and 101 carry `width == height == 0` as the editor's "no
  hole" placeholder. A `SLOT` (141 records, always `width > height`, e.g.
  86.62 × 47.24) puts the **long** axis in `width`: `hole.width` is not a
  diameter there, and the two fields are the hole's two dimensions. Before 162b
  the parser read only `width` and called it the diameter, so a slot was
  described as a circle of its own length and `height` was never read.
- `netName` is **empty here** even on the board — the net comes from `PAD_NET`
  (6.4). **[confirmed]**
- `plated` is the hole-wall plating flag (「是否金属化孔壁」 in both the v2.2 and
  the v3 format specifications; v3 writes it `1`/`0`) and the editor's drill
  table / drill export splits PTH from NPTH on it. **[confirmed — R2-2]** Every
  one of the 3583 PAD records in the board fixtures says `true` (SMD pads and the
  M2/M3 screw holes included), so no fixture carries an NPTH. Since R2-2 the
  parser reads it tri-state (absent ⇒ unstated, still a barrel) and an NPTH pad
  is **no barrel**: it occupies only the outer faces its land is on, or no
  copper layer at all when the land is no larger than the hole.
- `padAngle` / `relativeAngle`: rotation of the pad shape and of the pad inside
  the component. The parser records `padAngle` but does not apply it to the
  position. **[inferred — unused]**

---

## 10. 原 §6.4：`PAD_NET` 官方类型与计数（原第 350–359 行）

The official `TPadNet` type puts the same triple **in the body** —
`componentId`, `padNum`, `padId`, all required — alongside `padNet`. The
fixture (editVersion 3.2.91) predates that and carries only `padNet`, so the
parser accepts either: body fields first, id tuple as fallback. **[confirmed —
both forms now supported]** The official type also requires `padLen` and
`propagationDelay` (3.4+); neither appears on the fixture.

Only **121 of 390** `PAD_NET` records carry a body (the rest are the empty-body
form from §2). 11 instantiated pads end up without a net — plausibly
mechanical / mounting holes. **[confirmed count, inferred reason]**

---

## 11. 原 §6.7：板框、铜分类与 ARC 取证（原第 400–434 行）

- `polyType` is the discriminator: `BOARD_OUTLINE` records name the board frame.
  **[confirmed on this fixture]** 一处一个的假设已被证伪（bug98）：圆角矩形
  板框会被编辑器拆成**多段**独立记录（现场板 16 段），解析层按端点拼合成环
  （`_stitch_outline`），拼不出则 `outline_fragments` 显性计数。
  拼出来的环还要过**形状不变量**（面积非零、bbox 两轴非零、无重复顶点，
  `_is_board_shaped_ring`）：闭合但退化的环（出去再原路折回）同样落
  `outline=None` + `outline_fragments`，不当板框。 **[updated 2026-10-16]**
- The `NORMAL` polygons on this board mostly have an empty `netName` and sit on
  layers such as 6 (bottom solder mask), so they are **not all copper** — some
  are mask openings / keep-out style shapes. **[inferred]**
- **Which ones reach `BoardGeometry.pours` (162b)**: a `FILL` / `POLY` / `POUR`
  whose layer the document calls copper (`TOP` / `BOTTOM` / `SIGNAL` / `PLANE`)
  or multi-layer (`MULTI`, 7 records over the fixture set — a filled region on
  layer 12 is copper on every layer at once). Everything else goes to
  `BoardGeometry.non_copper_shapes`: measured, llc's 105 `POLY` records on
  layer 6 and 级联多电平-主拓扑's 56, which is what made the board summary
  report 137 pours where 32 polygons are copper. A polygon whose layer the
  document does not define stays on the copper side (unknown, never dropped).
- **`ARC` in an artwork `path`** (162b): a `POLY` / `FILL` inside a **FOOTPRINT**
  document carries the same three-number encoding as `POURED` (§6.9) —
  `[sweep, x, y]`, sweep first. Measured: 596 such records across the fixture
  set (毕设FOC 1.0.0: 66), 908 arc segments. Both readers (`_path_points`,
  `_artwork_path`) skip the sweep and keep the endpoint; `_artwork_path` used
  to read the sweep as an x coordinate.
- `path` rectangle form: `["R", x, y, w, h, rotation, cornerRadius]`.
  **[inferred]** — the fixture cannot distinguish `(x, y, w, h)` from
  `(x1, y1, x2, y2)` because `x` ≈ 0; the height-along-−y part *is* forced by
  the copper coordinates (§4).
- `rotation` is applied about the rectangle's **own stored `(x, y)` corner**,
  counter-clockwise in the y-up frame. **[confirmed — 038K]** Two `rotation=-90`
  POUR anchors each have all five POURED points exactly 4 mil inside the rotated
  rectangle; centre-pivot and sign-flipped alternatives leave them outside. All
  54 parent regions / 1843 filled points across the three fixtures now pass
  containment. This covers the straight-corner R path only: `cornerRadius` is
  still ignored, and `_ring_points` still refuses a rotated `BOARD_OUTLINE`.

---

## 12. 原 §6.9：`POURED` 坐标与父链接取证（原第 474–514 行）

> **Coordinates: `board = 10 × local`, origin (0, 0), no flip. [confirmed]**
> `POURED.pourFill[].path` is **not** in board coordinates — it is a uniform
> 1:10 scale of them. This was the open question 125b recorded and 135 closed.
>
> The evidence is a parent `POUR` region whose own rectangle is a clean anchor.
> On 毕设FOC 1.0.0, `POUR` `00b83083c1b59f8f` (net `IA+`) is
> `["R", 6695.1024, -1625.2362, 144.8998, 149.7638, 0, 0]` — x
> 6695.1024…6840.0022, y −1625.2362…−1475.4724 — and its `POURED` fills
> x 669.9102…683.6002, y −177.1000…−1629.2362 locally. Times ten:
> 6699.102…6836.002, −1771.000…−1629.236, which is inside the region and
> inset by exactly **4 mil** on each side. That 4 is the pour's own edge
> clearance, not a frame offset: across seven board fixtures the offsets
> `(region_min − 10·local_min, 10·local_max − region_max)` are `(+4, −4)` on
> 30 of the 35 rect-anchored records, the rest being fragments that stop short
> of the region edge. **[confirmed: the scale is a constant, not a function of
> the document's DPI or grid — the `CANVAS` record reads `unit: "mil"`,
> `gridXSize: 5` on every fixture checked, and all of them land on their parent
> under this one factor.]**
>
> An earlier reading of this record called the path "parent-relative" with an
> offset. It is neither: `board = 10 × local`, plain. Every competing origin
> hypothesis (the parent's corner, the board outline's origin, a ±4 shift)
> leaves filled points outside their own parent region; this one leaves none,
> which `tests/test_135_poured_result.py` re-measures for every parent-linked
> `POURED` on three board fixtures. The official type confirms the field is
> `pourFill: TPourFill[]` and says nothing about the coordinate space.

> **The parent link is only half the story. [confirmed]** The second id slot
> resolves to a `POUR` record on most records and to nothing at all on the
> rest: 毕设FOC 1.0.0 splits 27 / 24, 1.1.0 33 / 22, ROBOT 3 / 1, llc 0 / 4.
> Those orphans are **not** a different record type, and their ids are **not**
> recoverable by any other key — checked by ticket (`POURED.firstTicket` never
> matches any record's `ticket`, and the parent's `firstTicket` is not
> `POURED.firstTicket − 1` either), by scanning every record id in the file for
> the value, and against the `LAYER_FILL` records that carry the inner-plane
> regions. They are pours whose region the editor had already replaced before
> saving: the *copper* is real and parses, but the net is not recoverable, so
> the parser counts them on `ParseStats.poured_orphans` and leaves `net`
> `None`. A file always writes a region before its result — 135 of 135
> resolvable parent links across the fixtures are forward — so one pass
> suffices. **[confirmed]**

---

## 13. 原 §6.10：`NET` 声明实测（原第 524–551 行）

The **net name is the record's id tuple** (`["NET","D+"]`), not a body key. Net
*names* on the PCB side are a mix of schematic names (`DC-`, `DC+`, `CHS`,
`DHS`, `CHG`, `CLG`, `DHG`, `DLG`) and internal ids (`$1N144223`). Many records
carry an empty body (`…||`): measured 73 records / 47 empty on the llc backup,
and 115 / 27 on 毕设FOC 1.0.0's `PCB1`.

**182 consumes three of the body's keys** into
`BoardGeometry.net_meta[<net name>]` as a `NetMeta` row — the first per-net
*declaration* the geometry reader has ever kept:

| key | lands in | meaning |
|---|---|---|
| `differentialName` | `NetMeta.diff_pair` | the editor's own differential-pair group name |
| `isPositiveNet` | `NetMeta.diff_positive` | which member of the group is positive |
| `equalLengthGroupName` | `NetMeta.equal_length_group` | the editor's equal-length group |

`netType`, `specialColor` and `retLine` stay unread (`netType` is `null` on every
fixture and has no slot in `NetMeta`; the other two are display options). A
record with an empty body declares nothing and gets **no** row — the same
「absent, not empty」 rule the rest of the parser follows (so 毕设FOC 1.0.0's 115
records make 87 rows: 27 empty bodies and the no-net row dropped).

Measured declarations: 毕设FOC 1.0.0's `PCB1` declares `D+/D-` as **`DP1`** and
`CAN_H/CAN_L` as **`DP2`**, and nothing else; ROBOT's and 智能药箱's `PCB1` declare
`D+/D-` as `DP1`. **`isPositiveNet` is not derivable from the name**: 1.0.0 writes
`true` on `D-` and `CAN_L`, ROBOT and 智能药箱 write `true` on `D-` as well, while
毕设FOC's older 2026-09-17 backup writes `true` on `D+` for the same pair — the
flag is carried verbatim and never normalised. **[confirmed]**

---

## 14. 原 §7：丝印、designator 与底面文字框定标（原第 580–691 行）

- **`RULE` / `RULE_SELECTOR`** — the design rules (`safeClearance`,
  `trackWidth`, …) with per-net selectors. This is the board's own rule set and
  is the natural input for a real DRC pass.
  ```jsonc
  {"type":"RULE","ticket":74,"id":"[\"RULE\",\"SAFE\",\"safeClearance\"]"}||{...}
  {"type":"RULE_SELECTOR","ticket":59675,"id":"[\"RULE_SELECTOR\",[\"NET\",\"VS2\"]]"}||{...}
  ```
- ~~**`STRING` / `TEXT`** — silkscreen text~~ — **consumed since 152.** Silkscreen
  arrives in three places, all of them now read into
  `BoardGeometry.silk_texts` / `.silk_shapes`:
  - a **PCB** `STRING` is free text the designer drew on the board
    (``CLK``/``DIO``/``GND`` at ``fontSize`` 40 on 毕设FOC 1.0.0's ``PCB1``,
    rotated to the connector's axis);
  - a **FOOTPRINT** `STRING` is a printed *mark* the library part carries —
    ``+`` / ``-`` / ``*`` / ``1``/``2``/``3`` — instantiated per placement like
    a pad (measured: four of 毕设FOC 1.0.0's 68 footprint documents carry one);
  - a **placement's designator** is neither: it is an ``ATTR`` record with
    ``key="Designator"`` and **its own x/y/angle/fontSize/layerId/valueVisible**,
    joined to the ``COMPONENT`` by ``parentId``. That is the fact the whole
    silkscreen rule rests on — the designator text is not rendered from the
    footprint at read time, it is stored per placement. Measured on 毕设FOC
    1.0.0 ``PCB1``: 122 records for 122 placements, all on layer 3, all
    ``fontSize`` 45, 91 with ``valueVisible`` true; ROBOT's ``PCB1`` has 50 for
    49, the extra one a stale duplicate of ``R6`` whose ``parentId`` names no
    component.

    **What the format does *not* carry is the glyph advance**: ``fontSize`` is
    the text height and nothing states how wide a character is, so a text box
    is a *model* (`rules/pcb/silk.py::ADVANCE_BAND`) and any consumer must say
    which ratio it assumed.

    **A bottom-face silk record's box runs in the *bottom view's* frame**
    **[confirmed — 190S, live-calibrated]**. A PCB-document silk record (a
    designator ``ATTR`` or a free ``STRING``) on the bottom layer carries its
    ``angle`` and its ``x``/``y`` in **two different frames**: the anchor is in
    board coordinates, the direction is in the *bottom view's*, i.e. the frame
    whose x axis is the mirror of the board's. The measured box is the top-face
    box **reflected in x about the anchor**, so the advance axis is
    ``u = (cos a, sin a)`` with its x component negated. Calibrated on editor
    3.2.186 / connector 0.5.13: one 0603 placed at ``{top,bottom} ×
    {0°,90°,180°,270°}`` plus four more bottom ones, each designator's own
    record compared against the host's own primitive bbox
    (``pcb.geometry --bboxIds``) — twelve readings. Evidence:
    ``outputs/190s/evidence.md`` and ``outputs/190s/live/``.

    The equivalent wording is 「in the mirrored frame the text runs along
    ``u(180 − a)`` with the glyph's own side mirrored too」; it degenerates to
    "along ``±u(a)``" only when ``a ∈ {0°, 90°, 180°, 270°}`` — a quarter turn
    leaves the line the text runs on alone (the advance axis turns into its
    negative at 0°/180° and stays put at 90°/270°), while ``45°``/``135°`` and
    their odd multiples are where "mirrored" really shows: the bottom box runs on
    a line the top box does not share at all (measured through
    ``SilkText.frame_axes``: the two advance axes are parallel at the four
    quarter turns — cross product 0 — and at 90° to each other at 45°/135°). That
    is **why "a bottom designator runs along −u" is the wrong rule to remember**:
    it happens to be right at 0°/180°, is the opposite at 90°/270°, and is not
    even a sign question at 45°/135°. The parser keeps
    the raw ``angle`` (``SilkText.stored_angle`` — EasyEDA accumulates whole
    turns; measured values include 810, 1710, 2250) and exposes the reading
    through ``SilkText.frame_axes()``; ``corners()`` is ``anchor + lx·u + ly·v``.
    A ``source == "footprint"`` string is **excluded on purpose**: its anchor is
    posed by ``ComponentPlacement.transform`` and its angle composed with the
    placement's, so it is already board-frame geometry.

    Also 152: a FOOTPRINT document's ``POLY``/``FILL``/``CIRCLE`` primitives are
    instantiated per placement into ``BoardGeometry.silk_shapes`` with **both**
    frames (board and footprint-local) and with their layer read through the
    running document's ``LAYER`` table (3 = ``TOP_SILK``, 48 =
    ``COMPONENT_SHAPE``, 49 = ``COMPONENT_MARKING``, 50 = ``PIN_SOLDERING``).
    The 49-layer pin-1 dot is the one that matters most to get right: it is
    **not** silkscreen (Gerber prints layers 3/4 only), so it is not evidence
    of a printed direction mark.

`BLOB` (1) is a base64 SVG (`data:image/svg+xml;base64,...`) and is the
truncated last line of the fixture.

- ~~**`REGION`** — a copper-prohibition area~~ — **consumed since 162b.**
  Six in 高速电机控制器's PCB document, one more in 毕设滤波采样 (in a document
  this parser drops):

  ```jsonc
  {"type":"REGION","ticket":…,"id":"528d5108078ee52a"}||
  {"partitionId":"","groupId":0,"layerId":2,"width":0.2,"prohibitType":["COPPER"],
   "path":[["CIRCLE",1768.425,-370,93.8415]],"locked":false,"name":"PROHIBIT",
   "regionType":"PROHIBIT"}
  ```

  Filed as `BoardGeometry.prohibit_regions` (board coordinates; the circle form
  keeps its centre and radius, the rectangle form its four corners, and since
  R2-1 a polygon form also carries `rings` with any `ARC` expanded). **Read
  since R2-1 by `pcb-keepout-violation`.** `prohibitType` is written as **words**
  (`["COPPER"]` here) although both format specifications document only numeric
  codes; the editor's own code (3.2.186) has the word set `COMPONENT / VIA /
  TRACK / FILL / COPPER / PLANE` and maps the codes `1 → TRACK+FILL,
  2 → COMPONENT, 3 → VIA, 4 → COPPER+PLANE, 5 → TRACK, 6 → FILL, 7 → COPPER,
  8 → PLANE` — so `COPPER` is 「禁止覆铜」, and its DRC applies it to **poured
  copper** on the same layer (or every layer when the region is on layer 12).
  `regionType` is `PROHIBIT` or `CONSTRAINT`.

  A `POURED` island's `path` is a list of rings — the outline, then one ring per
  **void** the pour engine cut (around foreign pads, and around every copper
  keepout; usually two 180° `ARC`s each). `_path_points` keeps only the first
  ring; `_path_rings` (R2-1) keeps all of them with arcs expanded by the editor's
  own `build5` construction (`["ARC", sweep, x, y]`: from the current point to
  `(x, y)`, counter-clockwise for a positive sweep).

`POUR` and `REGION` were **also absent from `KNOWN_RECORD_TYPES`** until 162b,
which changed nothing about what they carry: every board carrying one reported a
"format drift" on `ParseStats.unknown_types` **while the parser was decoding
it** (measured: `POUR` on 9 of the 14 fixtures, 145 records). A drift signal
that fires on a consumed type hides the real ones (`TABLE`, `UNIVERSAL`,
`LAYER_FILL`, `IMAGE`, ...).

---

## 15. 原 §8.1：三个符号的 pin 属性实测（原第 728–755 行）

Measured 2026-09-27:

- the 级联多电平 module symbol (`f371d0767f223ad5` in both `级联多电平-*` fixtures,
  and the same library part in `llc_board.epro2`) keeps `Pin Number` `'3'..'10'`
  in one block *after* its last `PIN` row, each naming its own pin's record id
  (`52d927f901cf5fe5` …). Reading them by position loses 7 pins per placement
  (14 on the main board's two instances) and writes the wrong number onto the
  pin that happened to be open last;
- the FPC board's PS7516 symbol is the **other** order — every pin's attributes
  precede its `PIN` row — which shifts each number onto its neighbour (12 pins
  lost, U8's ground pin sitting on an auto-named island);
- a run that reaches the end of the document with a position but no
  `Pin Number` **anywhere** is a genuinely unnumbered pin: there is no key to
  file it under, so the whole pin (name, position, connections) is dropped and
  counted in `ParseStats.pins_dropped_no_number`. Since 049 no committed fixture
  drops one.

Two conventions that bite when reading these ids:

- a `PIN` row's `id` and the synthesised `e<zIndex>` **may differ** (12 of the
  golden fixture's PIN rows), and one pin's ref can equal a *neighbour's* id
  (the synthetic eprj3 stream: `id=e1,e2` with refs `e2,e3`) — keep the two
  indexes apart, never merged into one dict;
- a device that exists **only in the PCB document** has no schematic record at
  all, so the schematic model cannot see it. Measured: `U3` on
  `级联多电平-主拓扑_2026-09-27` — the string `U3` occurs exactly once in the
  2 MB stream, as a PCB `Designator`, and the PCB view reads it with 10 pads and
  no nets. That is a source fact, not a parse gap.

---

## 16. 原 §9：Deviations from the earlier survey（原第 759–780 行）

The notes in [docs/api-survey.md](../api-survey.md) and the task brief were right about the
container and the framing, but the following corrections matter:

1. **The record stream is 252 concatenated documents, not one board.**
   `PAD 281 / LINE 680 / POLY 1022 / FILL 444` are *whole-file* counts. Inside
   the single PCB document: `PAD 0`, `LINE 49`, `POLY 106`, `FILL 25`,
   `VIA 257`, `COMPONENT 47`. Counting the whole file would mix 81 footprint
   libraries and 83 symbol libraries into the board.
2. **Pads are not in the PCB document.** They live in FOOTPRINT documents in
   footprint-local coordinates and must be instantiated per placement using the
   component's `Footprint` attribute plus `x`/`y`/`angle`.
3. **Empty-body records exist** — 558 of them (`{envelope}|||`), including 269
   `PAD_NET` and 186 `LINE`. Only 121 of 390 `PAD_NET` records carry a net.
4. **11,798 records, not 11,799** — the last line has neither terminator nor
   trailing newline (a truncated `BLOB`). The earlier count included the
   trailing newline as a record.
5. **`PAD_NET`'s id is a 4-tuple**, not just "a pad↔net table":
   `["PAD_NET", component, pin, footprint-pad]`.
6. **y increases upwards**, and the outline rectangle's height runs along −y.
   All copper on this board has negative y.
7. `editVersion` is per document (PCB: 3.2.91) and differs from the project's
   `editorVersion` (3.2.121); both are worth recording.

---

## 17. 原 §10：`Pin.name` 旧状态与值差异长论（原第 818–857 行）

Deliberately **left empty**, with the reason, not silently faked:

- **`Pin.name`** — pin *names* live in SYMBOL documents, which are dropped at
  parse time to keep memory proportional to useful data. Recovering them
  would need a second join (placement → DEVICE → `attributes["Symbol"]` →
  SYMBOL `PIN` records) and 83 more retained documents. `.enet` models *do*
  carry names; `.epro2` models do not.
- **`Component.role` / `Component.block`** — stage-2 intent metadata, still
  unpopulated everywhere.

Two conventions worth knowing before you trust a value string:

- **`value` is a display string, not a parsed quantity.** Only 10/47 devices
  define `Value`; the rest fall back to the DEVICE title, which is what the
  editor shows (`10k`, `472M 1KV`, `US5M`, `火线输出`). Rules that parse
  values (`shunt-sense-link`, `xtal-load-caps`) therefore behave differently
  on `.epro2` and `.enet` for parts that have no `Value`.
- **Unset attributes are the literal string `"null"`**, not missing and not
  empty (`Manufacturer: "null"` on several parts). The parser normalises
  `"null"`, `"None"`, `"-"` and `""` to `""`.

### What differs from an `.enet`-sourced model

Same `DesignModel`, same rules, but three structural differences decide why
the two paths can report different findings for the *same* board:

1. **Only placed parts exist.** `.enet` lists every schematic component;
   `.epro2` only what reached the PCB. Parts not converted to the board are
   invisible to every rule.
2. **No pin names.** Evidence strings and any future name-based rule degrade
   to pin numbers (§10 above).
3. **`value` is a display string.** On `.enet` it is the `Value` attribute
   (33/50 populated on the `board24v` fixture); on `.epro2` it is `Value`
   **or the DEVICE title** (10/47 real `Value`). Value-driven heuristics —
   `shunt-sense-link` parses ohms, `xtal-load-caps` looks for `MHz`/`kHz` —
   therefore see a different string for parts whose value lives only in the
   device name. Both directions are real: the fallback makes passives
   parseable (`R1` → `"10k"` → 10 000 Ω) and makes semiconductors
   un-parseable (`Q1` → `"B3M040065H"` → `None`), which is the correct answer
   in both cases.

---

## 18. 原 §12：官方 V3 校准背景（原第 894–899 行）

Reference: <https://github.com/easyeda/easyeda-pro-format-skill> (MIT), cloned
to `.ref/easyeda-pro-format-skill` (commit `b2170ff`, 2026-09-09). It publishes
per-primitive field tables and JSON Schemas for SCH_PAGE / SYMBOL / PCB /
FOOTPRINT / DEVICE and more. Note it describes a **newer** format revision
than the fixture (`editVersion 3.2.91`): several fields it marks required do
not exist on the fixture.

---

## 19. 原 §12：官方 V3 校准对照表（原第 901–917 行）

| Claim (§) | Official status | Fixture evidence | Verdict |
|---|---|---|---|
| Framing `{envelope}\|\|{body}\|`, last line unterminated (§2) | `SKILL.md` lines 58, 229–234 show exactly this | matches | **confirmed** |
| Document stream segmented by `DOCHEAD.docType` (§3) | `documents/*.md` are per-document | 252 documents | **confirmed** |
| Units are mils (§4) | not stated directly | 5 independent measurements (§4 table) | **confirmed (measured)** |
| `y` increases upwards, rectangle height along −y (§4) | not stated | all copper negative in y, inside outline | **still inferred** |
| `COMPONENT.angle` in degrees (§6.1) | `TMPcbComponent.angle` = 旋转角度（角度制） | present as `angle` | **confirmed** — and the parser also accepts `rotation`, which the V3 name suggests for `ATTR` |
| `ATTR.key` / `value` / `parentId` (§6.2) | `TPcbAttr` has all three | matches | **confirmed** |
| `Device` attribute → DEVICE uuid (§6.2, §10) | not documented | 47/47 resolve | **confirmed (measured)** |
| Pad shapes live in FOOTPRINT docs (§6.3) | `FOOTPRINT.md` lists `PAD` | 0 PAD in the PCB doc | **confirmed** |
| `PAD_NET` triple in the body (§6.4) | `TPadNet`: `componentId` / `padNum` / `padId` | not on the fixture; id tuple instead | **both forms supported** |
| `PAD_NET.padLen` / `propagationDelay` | required in `TPadNet` | absent | official docs are **newer** than the fixture |
| `LINE` / `FILL` / `POLY` fields (§6.6–6.8) | `line.md` / `fill.md` / `poly.md` match | match | **confirmed** |
| `polyType` `BOARD_OUTLINE` (§6.7) | `poly.md` enum includes `BOARD_OUTLINE` | exactly one per board on this fixture; **can be many** (rounded rect splits into 16 records, bug98) — stitched at parse | **confirmed; updated 2026-10-13** |
| `POURED.pourFill` path is `board / 10` (§6.9) | type says only `pourFill: TPourFill[]` | every filled point of every parent-linked `POURED` lands inside its parent region (re-measured in `tests/test_135_poured_result.py`) | **confirmed (measured), 135** |
| `POURED` parent id resolves to a `POUR` (§6.9) | no documented link | 27/51 on 毕设FOC 1.0.0; the rest resolve to nothing | **partly confirmed, 135 — orphans counted, not guessed** |
| `DEVICE.META` = `TMDevice` (`title` + `attributes`) (§10) | `primitives/DEVICE/meta.md` | 81/81 DEVICE docs match | **confirmed** |

---

## 20. 原 §12：校准结论（原第 919–925 行）

Net result: **nothing in the earlier notes was contradicted**, two inferences
became measurements (units, the `Device` join), and the official docs turned
out to describe a newer revision than the fixture — so the parser keeps
tolerating the older shape rather than switching to the published one. The
`POURED` local-coordinate question that 125b left open is now **closed by
measurement** (§6.9): the path is `board / 10` with no offset, and the parser
uses it.

---

## 21. 原 §13：一致性实测与 038U2 判定（原第 956–961 行）

All 14 archived `.epro2` fixtures have zero duplicate element ids within a
document, so 038U1 leaves their models and findings unchanged. Two archives
also carry a `DELETE_DOC` marker on an otherwise empty schematic page. With the
explicit 038U2 compatibility ruling, those two page uuids now leave the model;
the fingerprints **after normalising page-uuid lists** and all findings still
have **zero mismatches**. No other model delta is accepted.

---
