"""SymbolProfile: the geometry of one library symbol, as the parser can give it.

The fourth contract of 053 stage A (the other three are
:mod:`~boardwise.core.circuitspec`, :mod:`~boardwise.core.presentationspec` and
:mod:`~boardwise.core.layoutplan`). A CircuitSpec says "R1 is a 10k resistor";
this says where that symbol's pins actually are, how big its body is, which
poses it may be drawn in and which pins mean what electrically. It is the one
input to the drawing compiler that comes from a **file** rather than from
someone's intent.

Offline by construction: 053 sec.2 puts the source at "解析器已读的 SYMBOL 文档
(.epro2 夹具/库导出)，不进编辑器". So :func:`from_parsed_symbol` takes the
`SymbolDetail` a parser already produced and maps it — it does not parse, and it
does not import `boardwise.parsers` (the layering rule: `core` is the bottom).

**What the parser does not give is left empty, never invented.** Two facts are
worth naming here because a reader will look for them:

* **A pin's direction prefers the file, and says so.** A `PIN` record may carry
  ``rotation`` and ``length``; the parser passes both through
  (`SymbolDetail.pin_rotations` / `pin_lengths`, keyed like `offsets`). When a
  rotation of 0/90/180/270 is stated the outward direction is read off it and
  the pin records :data:`DIRECTION_SOURCE_PIN`; otherwise the direction is
  *derived* from where the tip sits relative to the body box and labelled
  :data:`DIRECTION_SOURCE_BODY`. A stated value that is unusable (a length that
  is not finite, an angle outside those four) is **not** passed off as measured:
  the pin falls back and `notes` says what was wrong. A field the file never
  states is left empty, never invented.
* **Text geometry is absent.** `collect_symbol_details` reads RECT / POLY /
  CIRCLE to bound the drawn extent and nothing else; a symbol's ``Designator`` /
  ``Pin Name`` ATTR records (which do carry x, y, align and fontSize) are not
  exposed. So :attr:`SymbolProfile.texts` comes back **empty** from a parsed
  symbol: the reference/value default positions are not claimed, and the text
  boxes a LayoutPlan must carry are computed by the compiler, not read here.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .geometry import COORD_PRECISION
from .model import is_ground_net

__all__ = [
    "DIRECTIONS",
    "DIRECTION_SOURCE_BODY",
    "DIRECTION_SOURCE_PIN",
    "PIN_LINE_OVERLAP",
    "DEFAULT_POSES",
    "FLAG_GLYPH_KINDS",
    "FLAG_GLYPH_KIND_GND",
    "FLAG_GLYPH_KIND_RAIL",
    "FLAG_GLYPH_ROTATION_OFFSETS",
    "PIN_ROTATION_DIRECTIONS",
    "POSE_ROTATIONS",
    "POSES_SOURCE_DECLARED",
    "POSES_SOURCE_UNRESTRICTED",
    "ROLE_BY_PIN_NAME",
    "ROLE_SOURCE_PIN_NAME",
    "SYMBOL_PROFILE_KIND",
    "SYMBOL_PROFILE_VERSION",
    "Box",
    "SymbolPin",
    "SymbolPose",
    "SymbolProfile",
    "SymbolProfileError",
    "SymbolText",
    "check_box",
    "flag_glyph_box",
    "flag_glyph_kind",
    "from_parsed_symbol",
    "pose_box",
    "role_of_pin",
    "role_siblings",
    "unit_profiles_from_parsed_symbol",
]

#: How much of a pin's **drawn lead**, measured from its tip inward, is *not*
#: reserved against a wire (147). One canvas unit is the pin's own stroke width,
#: so this is "the wire touches the pin's first unit" rather than "the wire lies
#: on the pin".
#:
#: One number, three consumers, and they have to agree or a drawing the compiler
#: routes would be refused by the layer that grades it:
#:
#: * `readability`'s `wire-on-pin-line` reports an overlap **longer** than this;
#: * `drawcompiler._pin_walls` keeps the lead as a routing obstacle **from** this
#:   distance inward, which is what makes the router approach a tip from outside
#:   the symbol rather than from inside it;
#: * the tip itself must stay a reachable lattice node — a wall that starts *at*
#:   the tip covers the point every wire has to arrive at, and the search then
#:   finds no path to any pin at all (measured: "net 'HVDC' has a direct-wire
#:   obligation and its pins could not be joined" on the page this was written
#:   for, with the wall starting at the tip).
PIN_LINE_OVERLAP = 1.0

#: An axis-aligned box in canvas units (0.01 in), as ``(min_x, min_y, max_x,
#: max_y)`` — the same plain shape `SymbolDetail.body` uses for a symbol's drawn
#: extent. Deliberately not `core.geometry.BBox`, which is declared in *mils*:
#: one canvas unit is 10 mil, and a shared type would invite exactly the
#: conversion bug this paragraph exists to prevent.
Box = tuple[float, float, float, float]

SYMBOL_PROFILE_KIND = "boardwise-symbol-profile"

#: Same rule as `changeplan.PLAN_VERSION`: a stated version this build does not
#: have is refused rather than guessed at.
SYMBOL_PROFILE_VERSION = 1

#: The rotations a symbol is drawn in, in degrees (052 sec.6's "有限合法姿态").
POSE_ROTATIONS: tuple[int, ...] = (0, 90, 180, 270)

#: Which way a pin points, measured *outward* from the body: the direction the
#: escape stub leaves in. Empty means the profile cannot tell.
DIRECTIONS: tuple[str, ...] = ("left", "right", "up", "down")

#: Where a pin's direction came from: derived from the tip against the body box.
#: Never used for a pin whose row stated a usable rotation — that one is
#: :data:`DIRECTION_SOURCE_PIN` — so a derivation can never be read as a
#: measurement.
DIRECTION_SOURCE_BODY = "body-box"

#: Where a pin's direction came from: the **PIN row's own ``rotation``** field.
#: ``0/90/180/270`` map to ``left/down/right/up`` outward, because the row's
#: angle points from the tip toward the body and `SymbolPin.direction` is the
#: escape direction from the body outward (see :data:`PIN_ROTATION_DIRECTIONS`).
#: This is a symbol-local pin field, **not** ``COMPONENT.rotation``: it neither
#: reads nor implies a placed part's pose.
DIRECTION_SOURCE_PIN = "pin-record"

#: ``PIN.rotation`` -> the outward direction the row implies. The angle is
#: measured from the connection point **toward the body** (0 right, 90 up,
#: 180 left, 270 down — the direction the original ``.esch2`` rows express),
#: while a pin's direction is the escape from the body **outward**, so each
#: angle maps to the opposite side. Only these four angles are mapped: an
#: arbitrary angle is not guessed at, and nothing here is a ``COMPONENT`` pose
#: formula (mirror / 90 / 270 placement remains unproven).
PIN_ROTATION_DIRECTIONS: dict[int, str] = {
    0: "left",
    90: "down",
    180: "right",
    270: "up",
}

#: Where the allowed pose set came from. A parsed symbol file states no pose
#: restriction (there is no such field), so the default set is *assumed*, not
#: read — and it says so, because "all poses allowed" and "the file allows all
#: poses" are different claims.
POSES_SOURCE_UNRESTRICTED = "unrestricted-default"
POSES_SOURCE_DECLARED = "declared"

#: Where an electrical role came from.
ROLE_SOURCE_PIN_NAME = "pin-name"

#: The two families a power flag can belong to, by the side its library symbol
#: hangs the glyph on at rotation 0 — see :func:`flag_glyph_kind`. ``"gnd"`` is
#: the ``Ground-*`` family (bars *below* the connection), ``"rail"`` the
#: ``Power-*`` one (a bar *above* it).
FLAG_GLYPH_KIND_GND = "gnd"
FLAG_GLYPH_KIND_RAIL = "rail"
FLAG_GLYPH_KINDS: tuple[str, ...] = (FLAG_GLYPH_KIND_GND, FLAG_GLYPH_KIND_RAIL)

#: The turn from the rotation the editor is given to the rotation this module's
#: glyph convention (the glyph *away from* the connection, see
#: :data:`FLAG_GLYPH_KINDS`) is measured at, **per family**: see
#: :func:`flag_glyph_box`. Written as one table per family because both halves of
#: the 060 fix — the rotation a flag is drawn at and the box the drawing reserves
#: — have to turn by the same amount, and two constants in two files would
#: eventually disagree.
FLAG_GLYPH_ROTATION_OFFSETS: dict[str, float] = {
    FLAG_GLYPH_KIND_GND: 180.0,
    FLAG_GLYPH_KIND_RAIL: 0.0,
}

#: The pin-name tokens this build maps to a role, and nothing else.
#:
#: Conservative on purpose (052 sec.5 asks for "引脚名推断", not for guessing):
#: only exact, unambiguous supply / port names are mapped, matched
#: case-insensitively. A name that is not here gets no role — a wrong role is
#: worse than an absent one, because the drawing reads it. Single-letter names
#: ("A", "K" on an LED, but also an address pin) and numbered forms ("IN1") are
#: deliberately left out; the raw `name` is carried for whoever wants them.
ROLE_BY_PIN_NAME: dict[str, str] = {
    "GND": "GND", "AGND": "GND", "DGND": "GND", "GNDA": "GND", "VSS": "GND",
    "GROUND": "GND",
    "VIN": "VIN", "VCC": "VIN", "VDD": "VIN", "VBUS": "VIN", "VBAT": "VIN",
    "VS": "VIN",
    "VOUT": "VOUT", "VOUTA": "VOUT",
    "IN": "IN", "OUT": "OUT", "EN": "EN", "NR": "NR",
}

#: Every pose permitted when nothing says otherwise: four rotations, mirrored or
#: not. Mirror legality is *unstated* by the file, not granted by it. Built from
#: `SymbolPose`, so it is defined below that class — the name is resolved when a
#: profile is constructed, not when this module is read.

_JSON_KEYS = (
    "kind",
    "profileVersion",
    "symbolRef",
    "title",
    "body",
    "pins",
    "poses",
    "poseSource",
    "texts",
    "valueRow",
    "pinTexts",
    "source",
    "notes",
    "unit",
    "unitCount",
    "unitSource",
    "primitiveCount",
    "primitiveKinds",
)
_PIN_KEYS = (
    "number",
    "name",
    "tip",
    "direction",
    "directionSource",
    "electricalRole",
    "roleSource",
    "pinType",
    "length",
)
_TEXT_KEYS = ("kind", "x", "y", "bbox", "rotation", "mirror")


class SymbolProfileError(ValueError):
    """The profile is not one this build can use."""


@dataclass(frozen=True)
class SymbolPose:
    """One legal pose: a rotation and whether the symbol is mirrored.

    Frozen because it is used as a dictionary/set member and because a pose is a
    value — the drawing either uses it or does not.
    """

    rotation: int = 0
    mirror: bool = False

    def label(self) -> str:
        """``"90"`` or ``"90+mirror"`` — the spelling a report can print."""
        return f"{self.rotation}+mirror" if self.mirror else str(self.rotation)

    def to_jsonable(self) -> dict[str, Any]:
        return {"rotation": self.rotation, "mirror": self.mirror}


#: Every pose permitted when nothing says otherwise: four rotations, mirrored or
#: not. Mirror legality is *unstated* by a symbol file, not granted by it, which
#: is why a parsed profile records :data:`POSES_SOURCE_UNRESTRICTED` — see
#: :func:`from_parsed_symbol`.
DEFAULT_POSES: tuple[SymbolPose, ...] = tuple(
    SymbolPose(rotation=rotation, mirror=mirror)
    for rotation in POSE_ROTATIONS
    for mirror in (False, True)
)



@dataclass
class SymbolPin:
    """One pin: its number, its **tip**, and how it points.

    ``tip`` is the connection end — the point a wire lands on, which is what
    `SymbolDetail.offsets` measured — not the point where the pin meets the
    body. The tool needs the tip (wiring) and the direction (escape), so both
    are here; the pin's length is not derivable from them and stays ``None``.
    """

    number: str
    tip: tuple[float, float]
    #: The symbol's own ``Pin Name`` — the identity that survives a library
    #: revision (measured 2026-09-14: a symbol numbering its pins 1..14 against
    #: library names A1B12/CC1), which is why it is carried beside the number.
    name: str = ""
    direction: str = ""
    direction_source: str = ""
    #: A free string — VIN / VOUT / GND / IN / OUT / EN / NR (052 sec.5). Empty
    #: when the name is not one this build maps.
    electrical_role: str = ""
    role_source: str = ""
    #: The symbol's own ``Pin Type`` (``Undefined`` / ``Power`` / ``Input``…),
    #: verbatim. Carried rather than folded into the role because it is a
    #: measured fact and the role is an inference.
    pin_type: str = ""
    #: The pin's drawn length, as the ``PIN`` row stated it. ``None`` when the
    #: row states none **or** states a value this build cannot use as a finite
    #: number; the second case is named in the profile's ``notes``, so an
    #: unreadable value is never silently spelled like a silent one.
    length: float | None = None


@dataclass
class SymbolText:
    """One piece of text the symbol itself places (reference, value, …).

    Coordinates and box are all optional because a symbol need not state either:
    `Designator`'s x/y came back ``None`` on the golden fixture, and the parser
    exposes no ATTR geometry at all, so :func:`from_parsed_symbol` produces no
    texts. A caller that has them fills them; a caller that does not must not
    guess a box, because the readability contract measures overlap against it.

    ``rotation`` / ``mirror`` are 531's addition, and they are a **measurement**,
    not a mode. 147 read the host as "the anchor is the symbol's offset from the
    part's origin and the host does not turn the row with the pose"; a fresh
    landing on `test` says that is only true of the upright pose. On
    `evidence/531/raw/anchor_landed_before.txt` every **rot-0** row matches its
    declaration to the unit (11/11) while every rotated one is re-anchored by the
    host — `C0603` at rot 90 draws its rows at ``(+15, -5)`` / ``(+15, -15)``
    where the declaration says ``(-5, +10)`` / ``(-5, -20)``, `R0603` at rot 90/270
    at ``(+7..+10, 0)`` where it says ``(-10, +5)``.  A pose-qualified entry is
    therefore the row **as measured in that pose**; an entry with neither field
    is the pose-independent declaration 146/147 wrote, and a lookup prefers the
    exact pose and falls back to it (:func:`~boardwise.core.textmetrics.symbol_rows`).
    """

    kind: str
    x: float | None = None
    y: float | None = None
    bbox: Box | None = None
    #: The pose this measurement belongs to, or ``None`` for "any pose".
    rotation: float | None = None
    mirror: bool | None = None


@dataclass
class SymbolProfile:
    """One symbol's geometry and its inferred roles."""

    symbol_ref: str
    title: str = ""
    #: The drawn extent (RECT/POLY/CIRCLE union), or ``None`` when the parser
    #: found none. Used for body/collision checks; pin tips sit outside it.
    body: Box | None = None
    pins: list[SymbolPin] = field(default_factory=list)
    poses: list[SymbolPose] = field(default_factory=lambda: list(DEFAULT_POSES))
    pose_source: str = POSES_SOURCE_DECLARED
    texts: list[SymbolText] = field(default_factory=list)
    #: The string the host **draws** for this symbol's value row, when it is not
    #: the part's value (531).
    #:
    #: Measured, because it surprised us: `drawapply` writes the spec's value into
    #: the instance's ``Value``, but the host prints the instance's ``Name`` — the
    #: **device name** it resolved from the LCSC at placement — and on the landing
    #: of 2026-10-21 those differ for 4 of the flyback's 19 parts
    #: (`evidence/531/raw/netlist_after_names.txt`, read straight off
    #: `sch.netlist`): the spec's ``4N60 (600V 4A NMOS)`` is drawn as ``4N60``,
    #: ``SS310 (100V 3A schottky)`` as ``SS310``, ``TL431 (SOT-23-3)`` as ``TL431``,
    #: ``220uF/25V SMD electrolytic`` as ``220uF/25V-SMT`` and ``1nF/1kV`` as
    #: ``1nF/1KV``. The **box** is what this module's readers measure, so a value
    #: row reserved at the spec string's width is 30-60 units wider than the paper:
    #: `220uF/25V SMD electrolytic` measures 88.6 units where the drawn
    #: `220uF/25V-SMT` measures 52.2, and that phantom 36 units is enough to have
    #: the gate report a collision no reader can see.
    #:
    #: Empty — the default, and every profile written before 531 — means "the host
    #: draws the part's own value", which is what 15 of the flyback's 19 rows do.
    value_row: str = ""
    #: ``"name"``/``"number"`` -> ``(|dx|, dy)``, measured from the pin's own
    #: **tip** — where the host prints a pin's name and number (532).
    #:
    #: Measured off the page 531 landed, against the same page's `sch.geometry`
    #: (`evidence/532/probes/12_pin_text.py`, the offsets in
    #: `evidence/532/raw/pin_text_offsets.txt`): a pin's texts are drawn at a fixed
    #: offset from **its own tip**, on the pin's own axis, and the row is as wide as
    #: the string. The measured numbers are per **symbol**, and deliberately so:
    #: `SMD-4-PC817` and `XFMR-WE-749118105` have the same pin length (20) and print
    #: their numbers at the same ``|dx|`` (15) but at different ``dy`` (−0.505
    #: against −0.915), so no formula over pin length and font can produce them —
    #: this is symbol data the file carries and the parser does not expose.
    #:
    #: Let ``sx`` be the sign of the pin's tip along x (the direction it points):
    #: the row's anchor is ``(tip.x − sx·|dx|, tip.y + dy)`` and the text grows
    #: **away** from the tip for a name and **toward** it for a number. A vertical
    #: pin is unmeasured and therefore silent — the same honest gap `SymbolText`
    #: states for a pose nobody measured.
    pin_text_offsets: dict[str, tuple[float, float]] = field(default_factory=dict)
    #: Pin number -> which of those rows the host draws for it (532). Per **pin**,
    #: because that is the shape the measurement has: on the flyback's transformer
    #: the host prints both the name and the number for pins 2 and 5 (the NC ends,
    #: whose names are the numbers) and only the number for the other four.
    pin_text_kinds: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Where this profile came from ("parsed-symbol:<uuid>", a file path, …).
    source: str = ""
    notes: list[str] = field(default_factory=list)
    #: P1b: the native ``partId`` this profile was projected from.  Empty means
    #: the profile describes the whole SYMBOL (the pre-P1b reading).
    unit: str = ""
    #: How many units the SYMBOL document declared (0 when not a unit profile).
    unit_count: int = 0
    #: Provenance of a unit projection: ``parsed-unit:<uuid>:<partId>``.
    unit_source: str = ""
    #: Count and kinds of the drawn primitives that produced this unit's body.
    primitive_count: int = 0
    primitive_kinds: dict[str, int] = field(default_factory=dict)

    # ------------------------------------------------------------ derived

    def pin(self, number: str) -> SymbolPin | None:
        """The pin with this number, or ``None``."""
        for item in self.pins:
            if item.number == number:
                return item
        return None

    def pin_numbers(self) -> list[str]:
        return [item.number for item in self.pins]

    def role_pins(self, role: str) -> list[SymbolPin]:
        """Every pin carrying this electrical role — the **same ruler** as
        :func:`role_of_pin`.

        Two definitions of "what role does this pin have" in one module would be
        two answers, and a caller reading this method by its name ("has this
        symbol a VIN pin?") would get the opposite of what the module's own
        :func:`role_of_pin` — and ``grammar.base.role_pins_of``, which copies
        that rule — say about the same pin. The measured CH340G profile is the
        case: its ``GND`` pin carries no ``electricalRole`` (a hand-written
        library document does not write one), so a role read from the field
        alone is empty while the pin is plainly the ground. Delegating makes the
        fallback exist once.
        """
        return [item for item in self.pins if role_of_pin(item) == role]

    def allows(self, rotation: float, mirror: bool = False) -> bool:
        """May the symbol be drawn at this pose?"""
        return any(
            pose.rotation == rotation and pose.mirror == mirror for pose in self.poses
        )

    def canonical_json(self) -> str:
        """Sorted, whitespace-free JSON of the **geometry** (see `geometry_hash`).

        Pins are re-sorted by number here rather than taken in list order: the
        order a file happens to emit its pins in is not geometry (049 measured
        the same symbol emitted in different orders by two container formats),
        so two profiles of one symbol must hash alike.
        """
        payload = {
            "symbolRef": self.symbol_ref,
            "body": list(self.body) if self.body else None,
            "pins": [
                {
                    "number": pin.number,
                    "name": pin.name,
                    "tip": list(pin.tip),
                    "direction": pin.direction,
                }
                for pin in sorted(self.pins, key=lambda item: _pin_sort_key(item.number))
            ],
        }
        if self.unit:
            payload["unit"] = self.unit
        return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False)

    def geometry_hash(self) -> str:
        """The hash a LayoutPlan records for this symbol's geometry.

        Exactly: symbol_ref, body box, and each pin's number, name, tip and
        direction. **Excluded on purpose** — the title, notes and source (where
        the profile came from, not what it says); the electrical role and its
        source (an inference from a name table: a better table must not
        invalidate a plan that is geometrically identical); the pose set (a
        statement about legality, not a coordinate); the texts (the parser
        produces none, and a text box is a layout decision). A hash whose domain
        is not written down cannot be reasoned about when it changes.
        """
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    # --------------------------------------------------------------- JSON

    def to_jsonable(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": SYMBOL_PROFILE_KIND,
            "profileVersion": SYMBOL_PROFILE_VERSION,
            "symbolRef": self.symbol_ref,
            "title": self.title,
            "body": list(self.body) if self.body else None,
            "pins": [
                {
                    "number": pin.number,
                    "name": pin.name,
                    "tip": list(pin.tip),
                    "direction": pin.direction,
                    "directionSource": pin.direction_source,
                    "electricalRole": pin.electrical_role,
                    "roleSource": pin.role_source,
                    "pinType": pin.pin_type,
                    "length": pin.length,
                }
                for pin in self.pins
            ],
            "poses": [pose.to_jsonable() for pose in self.poses],
            "poseSource": self.pose_source,
            "valueRow": self.value_row,
            "texts": [
                {
                    "kind": text.kind,
                    "x": text.x,
                    "y": text.y,
                    "bbox": list(text.bbox) if text.bbox else None,
                    "rotation": text.rotation,
                    "mirror": text.mirror,
                }
                for text in self.texts
            ],
            "pinTexts": {
                "offsets": {
                    kind: list(offset)
                    for kind, offset in sorted(self.pin_text_offsets.items())
                },
                "pins": {
                    number: list(kinds)
                    for number, kinds in sorted(self.pin_text_kinds.items())
                },
            },
            "source": self.source,
            "notes": list(self.notes),
        }
        if self.unit:
            payload["unit"] = self.unit
            payload["unitCount"] = self.unit_count
            payload["unitSource"] = self.unit_source
            payload["primitiveCount"] = self.primitive_count
            payload["primitiveKinds"] = dict(sorted(self.primitive_kinds.items()))
        return payload

    @classmethod
    def from_dict(cls, payload: Any) -> SymbolProfile:
        root = _object(payload, "$")
        _check_keys(root, _JSON_KEYS, "$")
        version = root.get("profileVersion", SYMBOL_PROFILE_VERSION)
        if version != SYMBOL_PROFILE_VERSION:
            raise SymbolProfileError(
                f"$.profileVersion is {version!r}, this build reads "
                f"{SYMBOL_PROFILE_VERSION}"
            )
        kind = root.get("kind")
        if kind is not None and kind != SYMBOL_PROFILE_KIND:
            raise SymbolProfileError(
                f"$.kind is {kind!r}, expected {SYMBOL_PROFILE_KIND!r}"
            )
        pins = _pins_from(root.get("pins"))
        _refuse_shared_tips(pins)
        poses = _poses_from(root.get("poses"), root.get("poseSource"))
        texts = _texts_from(root.get("texts"))
        unit = _text(root.get("unit"), "$.unit") if "unit" in root else ""
        unit_count = root.get("unitCount", 0)
        unit_source = _text(root.get("unitSource"), "$.unitSource") if "unitSource" in root else ""
        primitive_count = root.get("primitiveCount", 0)
        if isinstance(unit_count, bool) or not isinstance(unit_count, int) or unit_count < 0:
            raise SymbolProfileError("$.unitCount must be a non-negative integer")
        if (isinstance(primitive_count, bool) or not isinstance(primitive_count, int)
                or primitive_count < 0):
            raise SymbolProfileError("$.primitiveCount must be a non-negative integer")
        raw_kinds = root.get("primitiveKinds", {})
        if not isinstance(raw_kinds, Mapping):
            raise SymbolProfileError("$.primitiveKinds must be an object")
        primitive_kinds: dict[str, int] = {}
        for key, value in raw_kinds.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise SymbolProfileError(
                    f"$.primitiveKinds.{key} must be a non-negative integer"
                )
            primitive_kinds[str(key)] = value
        if unit:
            if not unit_count or not unit_source or not primitive_count or sum(primitive_kinds.values()) != primitive_count:
                raise SymbolProfileError('incomplete unit or primitive evidence')
        elif unit_count or unit_source or primitive_count or primitive_kinds:
            raise SymbolProfileError('unit evidence requires a unit id')
        profile = cls(
            symbol_ref=_text(root.get("symbolRef"), "$.symbolRef", required=True),
            title=_text(root.get("title"), "$.title"),
            body=check_box(root.get("body"), "$.body"),
            pins=pins,
            poses=poses,
            pose_source=str(root.get("poseSource") or POSES_SOURCE_DECLARED),
            texts=texts,
            value_row=_text(root.get("valueRow"), "$.valueRow"),
            pin_text_offsets=_pin_text_offsets(root.get("pinTexts")),
            pin_text_kinds=_pin_text_kinds(root.get("pinTexts")),
            source=_text(root.get("source"), "$.source"),
            notes=_text_list(root.get("notes"), "$.notes"),
            unit=unit,
            unit_count=unit_count,
            unit_source=unit_source,
            primitive_count=primitive_count,
            primitive_kinds=primitive_kinds,
        )
        _check_pose_source(profile)
        return profile

    def dump(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_jsonable(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> SymbolProfile:
        """Read a profile file. Every failure is a :class:`SymbolProfileError`."""
        source = Path(path)
        try:
            text = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise SymbolProfileError(f"{source}: cannot be read ({exc})") from exc
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise SymbolProfileError(f"{source}: is not JSON ({exc})") from exc
        try:
            return cls.from_dict(payload)
        except SymbolProfileError as exc:
            raise SymbolProfileError(f"{source}: {exc}") from exc


# -------------------------------------------------------------- flag glyphs


def pose_box(
    box: Box | None,
    *,
    rotation: float,
    mirror: bool,
    ox: float,
    oy: float,
) -> Box | None:
    """A **symbol-local** box in page coordinates: the four corners through the
    pose, re-bounded (147).

    One implementation, because "where does this symbol's drawn extent land" was
    answered in four places — `readability._body_in_page`, `drawcompiler._body_box`,
    `drawapply`'s stub pass and `pagecompiler._body_box` — plus
    :func:`flag_glyph_box`'s own copy. Four copies of one rigid transform is the
    shape of defect this repo keeps paying for: a check and the router that
    disagrees with it are two rulers (052 sec.7), and the disagreement shows up
    as a drawing no gate complains about.

    The fold is **four corners then an axis-aligned bound**, not the local box's
    own corners: a box turned by 90 degrees is no longer the same rectangle, which
    is why every caller in this repo re-bounds rather than reusing the local
    numbers. The pose is
    :func:`boardwise.core.geometry.transform_point`'s — CCW rotation, then the
    mirror, then the part's origin (189A2 measured that order) — so a body box and
    a pin tip can never disagree about which way a part is drawn.

    ``None`` (a profile that states no extent) comes back ``None``: "nobody
    measured this" is not "a zero-area box at the origin", and a caller that
    turned the second into the first would silently stop checking anything.
    """
    if box is None:
        return None
    from .geometry import transform_point

    x0, y0, x1, y1 = box
    corners = [
        transform_point(x, y, rotation=rotation, mirror=mirror, ox=ox, oy=oy)
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def flag_glyph_kind(profile: SymbolProfile) -> str:
    """Which family of power flag ``profile`` is: ``"gnd"`` or ``"rail"``.

    The two families hang their glyph on **opposite sides** of the connection at
    the same rotation, measured in the library's own SYMBOL documents
    (``outputs/060_layout/flag_glyph_evidence.txt``, ``outputs/057_live/lib.json``):
    ``Ground-GND`` carries ``BBOX (-10, 0, 10, -19)`` — connection at the top of
    the stem, bars running *below* it — while ``Power-VCC`` / ``Power-5V`` carry
    ``(-5, 10, 5, 0)`` / ``(-5, 10, 5, 5)``, a bar *above* the connection. 064's
    live probe (``outputs/064_railflag/``) re-measured both on the canvas.

    So "which rotation does this flag want" and "which box does it occupy" are
    facts about the *symbol*, not about flags in general, and both callers
    (:func:`flag_glyph_box` here, ``drawcompiler._flag_rotation``) have to ask
    first. 060 turned every flag by the ground family's 180 and landed every
    rail flag upside down; this function is the single place that keeps the two
    apart.

    The judgement is the flag's **name**: a flag library title ends in the net
    the flag stands for (``Ground-GND`` / ``Power-VCC``; this repo's own books
    spell the same pair ``PWR-GND`` / ``PWR-<net>``), so the family is decided by
    :func:`~boardwise.core.model.is_ground_net` — the one place this repo calls a
    name ground — applied to the name's hyphen-separated tokens. The glyph
    *numbers* cannot decide it: every library this repo ships used to state one
    convention box for a ground and a rail flag alike, which is exactly how six
    batches of one family drawn backwards stayed invisible offline (147 measured
    the two apart, and both are stated per profile now).
    """
    reference = (profile.symbol_ref or profile.title or "").upper()
    for token in reference.split("-"):
        if is_ground_net(token.strip()):
            return FLAG_GLYPH_KIND_GND
    return FLAG_GLYPH_KIND_RAIL


def flag_glyph_box(
    profile: SymbolProfile, *, rotation: float, anchor: tuple[float, float]
) -> Box | None:
    """The page box a rail/ground **flag**'s glyph occupies, or ``None``.

    The caller has already selected a flag. A native one-pin SYMBOL has a
    measured connection tip and its artwork is already oriented in that frame;
    :func:`_native_one_pin_flag_box` therefore applies only the stated rotation.

    A conventional pinless flag's origin *is* the connection point. Its ``body``
    follows 053B's convention — the glyph's extent taken **away from the pin** the
    flag names. Every library this repo ships states it that way, and 147
    corrected the numbers to the extent the host really draws (``PWR-GND``
    ``(-10, 0, 10, 19)``: a 10-unit leader then 20-wide bars; every ``PWR-<rail>``
    ``(-5, 0, 5, 10)``: a 5-unit leader then a 10-wide pennant) — measured off the
    landed page's own render, `outputs/147/07_measured_bodies.txt` and
    `outputs/147/FINDINGS.md` sec.1.

    The editor's own power symbols do not all hang that way, and that is the fact
    this function exists for. Read out of an export's own SYMBOL documents (see
    :func:`flag_glyph_kind` for the two BBOXes), the two families hang on
    opposite sides — so for the conventional library the box is not the profile's box
    at the rotation the editor is given, but the box that hangs away from the
    pin, turned by **that family's own** offset
    (:data:`FLAG_GLYPH_ROTATION_OFFSETS`). The same offset is what
    ``drawcompiler._flag_rotation`` adds to the compass, so the number in the
    plan and the box reserved for it can never describe opposite sides.

    One function for the compiler's occupancy, the page compiler's extents and
    the SVG preview, because all three draw this one box: a preview that computed
    its own would be self-consistent and wrong, which is exactly how six batches
    of upside-down flags stayed invisible (`outputs/057_live/e1b/render.png`).
    Since 147 the fold itself is :func:`pose_box` — the one rigid transform a
    placed symbol's box goes through anywhere in this repo.
    """
    if profile.body is not None and len(profile.pins) == 1:
        return _native_one_pin_flag_box(
            profile.body, profile.pins[0], rotation=rotation, anchor=anchor,
        )
    return pose_box(
        profile.body,
        rotation=rotation + FLAG_GLYPH_ROTATION_OFFSETS[flag_glyph_kind(profile)],
        mirror=False,
        ox=anchor[0],
        oy=anchor[1],
    )


def _native_one_pin_flag_box(
    body: Box, pin: SymbolPin, *, rotation: float, anchor: tuple[float, float],
) -> Box | None:
    """The envelope of a native one-pin flag, relative to its unique tip.

    A parsed one-pin flag is still in the SYMBOL document's own coordinates:
    ``body`` and ``pin.tip`` share that frame. In this explicit flag call the
    sole tip is the connection, so the measured body and the drawn pin line are
    first expressed about that tip — the tip itself is always included, and the
    inward end is included only when both a usable direction and a positive
    measured length exist. The resulting local envelope then goes through the
    one rigid :func:`pose_box` at the given rotation; no family offset is added.
    """
    tip_x, tip_y = pin.tip
    x0, y0, x1, y1 = body
    xs = [x0 - tip_x, x1 - tip_x, 0.0]
    ys = [y0 - tip_y, y1 - tip_y, 0.0]
    inward = {
        "up": (0.0, -1.0),
        "down": (0.0, 1.0),
        "left": (1.0, 0.0),
        "right": (-1.0, 0.0),
    }.get(pin.direction)
    if inward is not None and pin.length is not None and pin.length > 0.0:
        xs.append(inward[0] * pin.length)
        ys.append(inward[1] * pin.length)
    return pose_box(
        (min(xs), min(ys), max(xs), max(ys)),
        rotation=rotation,
        mirror=False,
        ox=anchor[0],
        oy=anchor[1],
    )


# ------------------------------------------------- one role, several pins


def role_of_pin(pin: SymbolPin) -> str:
    """The electrical role this pin plays: the profile's own, else its pin name."""
    role = (pin.electrical_role or "").strip()
    if role:
        return role
    return ROLE_BY_PIN_NAME.get((pin.name or "").strip().upper(), "")


def _is_backup_supply(pin: SymbolPin) -> bool:
    """Is this pin the part's **backup** supply — a ``VBAT``, not a main one? (068F)

    Read off the pin's *name*, normalized the way the role itself is read, because
    that is the only place the difference is stated: :data:`ROLE_BY_PIN_NAME`
    folds ``VBAT`` into the coarse ``VIN`` on purpose (both are supply inputs), so
    an inferred ``electricalRole`` says ``VIN`` for either. The backup rail is a
    *wiring* decision — 068E's input declared ten pins on a flag net and the
    drawing grew twelve — so the coarse role alone may not join the two.
    """
    return (pin.name or "").strip().upper() == "VBAT"


def _supplies_apart(here: SymbolPin, pin: SymbolPin, role: str) -> bool:
    """Do two pins of one coarse role belong to **different** supplies? (068F)

    Only the coarse ``VIN`` is split, and only on backup-vs-main: every other
    role (``VOUT``'s two pads, ``VSS``, an explicit dedicated role) keeps the old
    "one role, one node" rule untouched.
    """
    return (
        role.strip().upper() == "VIN"
        and _is_backup_supply(here) != _is_backup_supply(pin)
    )


def role_siblings(profile: SymbolProfile, token: str) -> tuple[SymbolPin, ...]:
    """Every **other** pin of `profile` that plays the same role as `token` does.

    060 sec.2: a symbol may carry one role on several pins — the measured AMS1117
    draws VOUT on both sides of its body, one of them the pad that carries the
    heat. Those pins are **one node inside the symbol**, so connecting one
    connects the role, and an empty pad beside a wired one is a shape an engineer
    does not draw. The ruling is that they are all connected by default, and
    `nc[]` is the explicit exception.

    Both halves of that live here, because both halves have to mean the same
    thing: the compiler wires the siblings it finds, and the readability checker
    expects them on the role's node. Two implementations would eventually
    disagree about which pins are "the same role", and the disagreement would
    show up as a drawing that is wired correctly and reported as an undeclared
    short.

    The token is resolved with the tree's **one ruler**: by number first, then by
    name (:meth:`SymbolProfile.pin` then a name sweep — the same rule
    ``drawcompiler._pin_of_token`` and ``grammar.base.profile_pin_for`` apply).
    A profile whose pin *name* equals another pin's *number* used to get the
    list-order winner here and the number's winner everywhere else, and the two
    then held different roles to be siblings of — the exact shape of "wired
    correctly, reported as an undeclared short" this function's docstring warns
    about.

    068F: the role ``VIN`` is **coarse** — it says "a supply input", not "the same
    supply". A ``VBAT`` is the backup rail, so it is never a sibling of a
    non-``VBAT`` ``VIN`` in either direction (:func:`_supplies_apart`); duplicates
    of the *same* supply, and every dedicated non-``VIN`` role, still fold.
    """
    if not token:
        return ()
    here = profile.pin(token)
    if here is None:
        for pin in profile.pins:
            if pin.name == token:
                here = pin
                break
    if here is None:
        return ()
    role = role_of_pin(here)
    if not role:
        return ()
    return tuple(
        pin for pin in profile.pins
        if pin is not here and role_of_pin(pin) == role
        and not _supplies_apart(here, pin, role)
    )


# ------------------------------------------------------------------ extract


def from_parsed_symbol(
    symbol: Any, *, source: str = "", unit: str | None = None,
) -> SymbolProfile:
    """Map a parser `SymbolDetail` into a :class:`SymbolProfile`.

    Takes the object, not a path: `core` may not import `parsers`, and the
    `SymbolDetail` a parser produced is a plain value — ``uuid``, ``title``,
    ``offsets`` (pin number -> tip), ``pin_names``, ``pin_types`` and ``body``.

    Everything the parser does not expose is left empty and the gap is written
    into `notes`; nothing here computes a fact the file did not state. The two
    exceptions are named, derived and labelled:

    * each pin's **direction** comes from the PIN row's own ``rotation`` when it
      states one of the four angles this build maps (source
      :data:`DIRECTION_SOURCE_PIN`), and otherwise from its tip against the body
      box (source :data:`DIRECTION_SOURCE_BODY`);
    * each pin's **electrical role** comes from :data:`ROLE_BY_PIN_NAME`, and the
      pin records :data:`ROLE_SOURCE_PIN_NAME`.

    A pin's ``length`` is carried as the row stated it; a value that is not a
    finite number leaves it empty and is named in `notes` — never reported as if
    the row had stated no length, and never given the ``pin-record`` source.

    Five pin-keyed maps are read through **one key space**: `offsets` may be
    keyed by int while `pin_names`/`pin_types`/`pin_lengths`/`pin_rotations` are
    keyed by `str` (the parser's own contract), so every map is normalized to
    `str` keys and every query is made with `str(number)` — the same spelling
    that becomes the pin's `number`. A map that shares no key with `offsets` at
    all is named in `notes` rather than passed off as a symbol whose pages state
    no names.

    A library symbol whose pins cannot be told apart (two pins sharing one tip)
    is refused: 053 sec.2 makes that the entry point for "禁止换脚号迁就版式" —
    a symbol that cannot be wired as drawn must be swapped for a compatible one
    or reported as a capability boundary, never bent into fitting.
    """
    detail = _checked_unit(symbol, str(unit)) if unit is not None else symbol
    offsets = getattr(detail, "offsets", None)
    if not isinstance(offsets, dict):
        raise SymbolProfileError(
            "expected a parser SymbolDetail (an object with `.offsets`: pin "
            f"number -> tip), got {type(symbol).__name__}"
        )
    symbol_ref = str(getattr(symbol, "uuid", "") or "")
    if not symbol_ref:
        raise SymbolProfileError(
            "the parsed symbol carries no uuid, so a profile built from it could "
            "not say which symbol it describes"
        )
    names = _attr_map(detail, "pin_names")
    types = _attr_map(detail, "pin_types")
    lengths = _raw_map(detail, "pin_lengths")
    rotations = _raw_map(detail, "pin_rotations")
    text_map = _pin_text_map(detail)
    body = check_box(getattr(detail, "body", None), "symbol.body")

    pins: list[SymbolPin] = []
    field_notes: list[str] = []
    for number in sorted(offsets, key=_pin_sort_key):
        tip = _point(offsets[number], f"symbol.offsets[{number!r}]")
        # The lookup is `str(number)` because `_attr_map` keys by `str` — the two
        # helpers have to agree on the key space or every name, `Pin Type` and
        # the role derived from the name disappear at once, and "the parser did
        # not give one" (the rule this module is built on) is spelled exactly like
        # "the name was lost". `offsets` is the *caller's* map and may be keyed by
        # int (a hand-built `SymbolDetail`); the maps are normalized, the query
        # goes through the same normalization.
        name = names.get(str(number), "")
        role = ROLE_BY_PIN_NAME.get(name.strip().upper(), "")
        length, length_note = _pin_length(lengths.get(str(number)), number)
        direction, direction_source, rotation_note = _pin_direction(
            tip, body, rotations.get(str(number)), number,
        )
        field_notes.extend(note for note in (length_note, rotation_note) if note)
        pins.append(SymbolPin(
            number=str(number),
            tip=tip,
            name=name,
            direction=direction,
            # One or the other, never both: a pin the file answered is
            # `pin-record`, a pin only the geometry answered is `body-box`, and
            # a pin neither answered keeps an empty source rather than claiming
            # an answer that was not given.
            direction_source=direction_source,
            electrical_role=role,
            role_source=ROLE_SOURCE_PIN_NAME if role else "",
            pin_type=types.get(str(number), ""),
            length=length,
        ))
    _refuse_shared_tips(pins)

    notes = [
        "poses: the symbol file states no pose restriction, so every rotation "
        "and both mirror states are assumed allowed "
        f"({POSES_SOURCE_UNRESTRICTED}); a polarised symbol must narrow this "
        "explicitly",
        "texts: the parser exposes no symbol text records (collect_symbol_details "
        "reads RECT/POLY/CIRCLE only), so no reference/value position or text box "
        "is claimed here",
    ]
    # The old blanket "length is never available" is gone: the field now reaches
    # the profile when the file states it. What is still true — and is a fact
    # about *this* symbol, not about the parser — is that a symbol whose rows
    # state none leaves every pin empty, and that must not look like a value the
    # parser lost.
    if pins and all(pin.length is None for pin in pins):
        notes.append(
            "pin length: this symbol's PIN rows state no `length` (or none this "
            "build can read), so every pin's `length` stays None rather than "
            "being guessed"
        )
    notes += field_notes
    notes += _keyed_apart_notes(offsets, names, types, lengths, rotations)
    pin_text_kinds, pin_text_offsets, text_notes = _pin_text_projection(pins, text_map)
    notes += text_notes
    profile = SymbolProfile(
        symbol_ref=symbol_ref,
        title=str(getattr(symbol, "title", "") or ""),
        body=body,
        pins=pins,
        poses=list(DEFAULT_POSES),
        pose_source=POSES_SOURCE_UNRESTRICTED,
        texts=[],
        # 708B: the only half of the pin-text ATTR the existing contract can state
        # without inventing one. `fontSize`/`rotation`/`align` stay in
        # `SymbolDetail.pin_texts`; nothing here claims the layout layer reads them.
        pin_text_offsets=pin_text_offsets,
        pin_text_kinds=pin_text_kinds,
        source=source or f"parsed-symbol:{symbol_ref}",
        notes=notes,
    )
    if unit is not None:
        profile.unit = str(unit)
        profile.unit_count = len(symbol.units)
        profile.unit_source = f'parsed-unit:{symbol_ref}:{unit}'
        profile.source = source or profile.unit_source
        profile.primitive_count = len(detail.primitives)
        for primitive in detail.primitives:
            kinds = profile.primitive_kinds
            kinds[primitive.kind] = kinds.get(primitive.kind, 0) + 1
        notes[1] = 'texts: no reference/value position or text box is claimed for a unit'
        notes.append(f'unit: {profile.unit_source}; poses are not calibrated')
    return profile


def _checked_unit(symbol: Any, unit: str) -> Any:
    """Select ONE native unit (``SymbolDetail.units[partId]``) before projection.

    Only the unit's own pins and drawn primitives are read.  Anything the
    projection cannot prove is refused here, never filled from the whole
    symbol: an undeclared partId, an incomplete partition, no pins, shared
    tips, no primitive of its own, or a primitive without an exact envelope.
    """
    units = getattr(symbol, "units", None)
    if not isinstance(units, Mapping):
        raise SymbolProfileError(
            "the parsed symbol exposes no per-unit projection (`SymbolDetail.units`); "
            "a unit profile cannot be guessed from the whole symbol"
        )
    symbol_ref = str(getattr(symbol, "uuid", "") or "")
    if not symbol_ref:
        raise SymbolProfileError(
            "the parsed symbol carries no uuid, so a unit profile could not say "
            "which symbol it describes"
        )
    refusal = str(getattr(symbol, "units_refusal", "") or "")
    if refusal:
        raise SymbolProfileError(
            f"symbol {symbol_ref}: unit projection refused: {refusal}"
        )
    part_id = str(unit)
    row = units.get(part_id)
    if row is None:
        declared = ", ".join(sorted(str(key) for key in units)) or "none"
        raise SymbolProfileError(
            f"symbol {symbol_ref}: {part_id!r} is not a declared partId "
            f"(declared units: {declared})"
        )
    unit_refusal = str(getattr(row, "refusal", "") or "")
    if unit_refusal:
        raise SymbolProfileError(
            f"symbol {symbol_ref} unit {part_id!r}: {unit_refusal}"
        )
    offsets = getattr(row, "offsets", None)
    if not isinstance(offsets, dict) or not offsets:
        raise SymbolProfileError(
            f"symbol {symbol_ref} unit {part_id!r}: no pins projected for this unit"
        )
    body = check_box(getattr(row, "body", None), f"symbol.units[{part_id!r}].body")
    if body is None:
        raise SymbolProfileError(
            f"symbol {symbol_ref} unit {part_id!r}: missing symbol body "
            "(no drawn primitive could be attributed to this unit)"
        )
    primitives = tuple(getattr(row, "primitives", ()) or ())
    if not primitives:
        raise SymbolProfileError(
            f"symbol {symbol_ref} unit {part_id!r}: no drawn primitive survives "
            "the unit projection"
        )

    if row.part_id != part_id or any(p.symbol != symbol_ref or p.part_id != part_id or
                                     not p.record_id or p.box is None for p in primitives):
        raise SymbolProfileError(f'symbol {symbol_ref} unit {part_id!r}: inconsistent primitive source')
    return row


def unit_profiles_from_parsed_symbol(
    symbol: Any, *, source: str = "",
) -> tuple[dict[str, SymbolProfile], dict[str, str]]:
    """Project every declared unit independently: ``(profiles, refusals)``.

    A valid unit succeeds even when another unit of the same symbol is refused;
    the refused ones are named with their reason and are never filled from the
    whole symbol.  A document-level partition refusal makes every unit an error.
    """
    units = getattr(symbol, "units", None)
    if not isinstance(units, Mapping) or not units:
        return {}, {"": "symbol declares no per-unit partition"}
    refusal = str(getattr(symbol, "units_refusal", "") or "")
    if refusal:
        return {}, {str(key): refusal for key in units}
    profiles: dict[str, SymbolProfile] = {}
    errors: dict[str, str] = {}
    for key in units:
        part_id = str(key)
        try:
            profiles[part_id] = from_parsed_symbol(symbol, source=source, unit=part_id)
        except SymbolProfileError as exc:
            errors[part_id] = str(exc)
    return profiles, errors


def _attr_map(symbol: Any, name: str) -> dict[str, str]:
    """One of the parser's pin-keyed maps, **normalized to `str` keys**.

    The normalization is the point: the parser's own contract
    (`SymbolDetail.pin_names` / `pin_types`) is ``dict[str, …]``, but
    ``from_parsed_symbol`` also accepts a hand-built value, whose maps may be
    keyed by int. Keying by `str` here means one spelling reaches the lookup, and
    :func:`from_parsed_symbol` queries with the same ``str(number)`` — the two
    helpers have to agree on the key space, or a whole map is silently missed
    (see :func:`_keyed_apart_notes`).
    """
    value = getattr(symbol, name, None)
    if not isinstance(value, dict):
        return {}
    return {str(key): str(item) for key, item in value.items()}


def _raw_map(symbol: Any, name: str) -> dict[str, Any]:
    """One of the parser's pin-keyed **raw value** maps, normalized to `str` keys.

    Unlike :func:`_attr_map` this keeps values as they came: ``length`` and
    ``rotation`` have to stay numbers, and a value the file got wrong has to stay
    distinguishable from a field the file never wrote. A ``None`` value is
    dropped — "stated as null" is "stated nothing", not an unreadable value.
    """
    value = getattr(symbol, name, None)
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items() if item is not None}


def _finite_number(value: Any) -> float | None:
    """``value`` as a finite float, or ``None`` when it is not one.

    Booleans are refused rather than read as 1/0: a JSON ``true`` is not a
    measurement, and quietly turning it into a length would be inventing one.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _pin_length(value: Any, number: Any) -> tuple[float | None, str]:
    """``(length, note)`` for one pin: the row's length when usable, else empty.

    ``value is None`` means the row stated no length at all — the old fallback,
    silently. A stated value that is not finite is **not** treated as a
    measurement: it leaves the field empty and gets a note, because "the file
    said something unreadable" and "the file said nothing" are different facts.
    """
    if value is None:
        return None, ""
    length = _finite_number(value)
    if length is None:
        return None, (
            f"pin {number}: the PIN row states length {value!r}, which is not a "
            "finite number, so the pin's `length` stays None instead of being "
            "passed off as measured"
        )
    return length, ""


def _pin_direction(
    tip: tuple[float, float], body: Box | None, rotation: Any, number: Any,
) -> tuple[str, str, str]:
    """``(direction, source, note)`` for one pin.

    The file wins when it states one of the four angles
    :data:`PIN_ROTATION_DIRECTIONS` maps, and the pin says so. A stated but
    unsupported / unreadable angle is **not** measured: it falls back to the
    body-box reading (empty when the body answers nothing) and gets a note.
    A field that is simply absent is the long-standing body-box path, silently —
    that is what every pre-708A container states.

    Only the pin's direction is decided here. Nothing in this function reads or
    changes ``COMPONENT.rotation`` / `_transform_point`: the placement pose is a
    separate fact this batch does not touch.
    """
    if rotation is not None:
        angle = _finite_number(rotation)
        if angle is not None and angle.is_integer():
            mapped = PIN_ROTATION_DIRECTIONS.get(int(angle))
            if mapped is not None:
                return mapped, DIRECTION_SOURCE_PIN, ""
        derived = _direction(tip, body)
        return (
            derived,
            DIRECTION_SOURCE_BODY if derived else "",
            f"pin {number}: the PIN row states rotation {rotation!r}, which is "
            "not one of 0/90/180/270; the direction falls back to the body-box "
            "reading rather than being passed off as pin-record",
        )
    derived = _direction(tip, body)
    return derived, DIRECTION_SOURCE_BODY if derived else "", ""


#: How close two pins' measured text offsets have to be to count as the same
#: symbol-wide offset (708B). The rows carry canvas geometry to ~5 decimals, so
#: two pins a reader would call "the same offset" differ only by float noise,
#: while a real disagreement (another font step, a moved row) is orders of
#: magnitude larger. The tolerance never *corrects* a value: it only decides
#: whether this symbol may claim one offset for a kind at all.
PIN_TEXT_OFFSET_TOLERANCE = 1e-6


def _pin_text_map(symbol: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """The parser's raw pin-text ATTR map, normalized to `str` pin numbers.

    Same key-space rule as :func:`_raw_map` — the profile queries with
    ``str(number)``, so the two have to agree. A hand-built symbol without the
    field reads as "no text records at all", which is exactly what every profile
    written before 708B states.
    """
    value = getattr(symbol, "pin_texts", None)
    if not isinstance(value, dict):
        return {}
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for number, rows in value.items():
        if not isinstance(rows, dict):
            continue
        out[str(number)] = {
            str(kind): dict(row) for kind, row in rows.items() if isinstance(row, dict)
        }
    return out


def _text_is_visible(row: Mapping[str, Any]) -> bool:
    """Does the host actually draw this text row?

    Exactly ``valueVisible is True`` — a boolean, not a truthy value — **and** a
    non-empty text. An absent flag, ``false`` or the string ``"true"`` is not a
    row the file states as drawn, and treating any of them as visible would put
    a text box on a canvas where the host prints nothing.
    """
    return (
        row.get("valueVisible") is True
        and str(row.get("value") or "").strip() != ""
    )


def _pin_text_projection(
    pins: list[SymbolPin],
    text_map: dict[str, dict[str, dict[str, Any]]],
) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[float, float]], list[str]]:
    """``(kinds, offsets, notes)`` for the existing ``pinTexts`` contract (708B).

    ``kinds`` is per pin: the rows the file states as drawn. ``offsets`` is per
    **kind** and only when the measurement is unambiguous — every visible pin of
    that kind is horizontal, states finite coordinates, and the resulting
    ``(|dx|, dy)`` agrees across those pins. A missing coordinate, a vertical or
    unknown direction, or two disagreeing rows leaves that kind empty and says
    why in ``notes``. Picking the first row (or averaging two) would present a
    measurement the file did not state, which is the one thing this module may
    not do.

    The two halves are independent: a symbol can state *which* rows it draws
    without stating a symbol-wide offset for them, and a kind with no visible
    pin at all claims nothing (and needs no note — nothing was asserted).

    ``dx`` is ``abs(attr.x - tip.x)`` and ``dy`` is ``attr.y - tip.y``, both in
    canvas coordinates (the parser already put the ATTR's y through ``page_y``).
    """
    kinds: dict[str, tuple[str, ...]] = {}
    for pin in pins:
        rows = text_map.get(pin.number) or {}
        visible = tuple(
            kind
            for kind in ("name", "number")
            if _text_is_visible(rows.get(kind) or {})
        )
        if visible:
            kinds[pin.number] = visible

    offsets: dict[str, tuple[float, float]] = {}
    notes: list[str] = []
    for kind in ("name", "number"):
        holders = [pin for pin in pins if kind in kinds.get(pin.number, ())]
        if not holders:
            continue
        named = ", ".join(pin.number for pin in holders)
        sideways = [pin for pin in holders if pin.direction not in ("left", "right")]
        if sideways:
            notes.append(
                f"pin text offsets: the {kind} row is drawn for pin(s) {named}, "
                f"and pin(s) {', '.join(pin.number for pin in sideways)} are not "
                "horizontal (direction "
                f"{', '.join(pin.direction or 'unknown' for pin in sideways)}); "
                f"`pinTexts.offsets.{kind}` stays empty because this build has no "
                "measured offset for a pin that is not on the x axis"
            )
            continue
        anchors: list[tuple[float, float]] = []
        missing: list[str] = []
        for pin in holders:
            row = (text_map.get(pin.number) or {}).get(kind) or {}
            x = _finite_number(row.get("x"))
            y = _finite_number(row.get("y"))
            if x is None or y is None:
                missing.append(pin.number)
                continue
            anchors.append((abs(x - pin.tip[0]), y - pin.tip[1]))
        if missing:
            notes.append(
                f"pin text offsets: the {kind} row is drawn for pin(s) {named}, "
                f"and pin(s) {', '.join(missing)} state no usable x/y; "
                f"`pinTexts.offsets.{kind}` stays empty rather than borrowing "
                "another pin's anchor"
            )
            continue
        first = anchors[0]
        if any(
            abs(dx - first[0]) > PIN_TEXT_OFFSET_TOLERANCE
            or abs(dy - first[1]) > PIN_TEXT_OFFSET_TOLERANCE
            for dx, dy in anchors[1:]
        ):
            notes.append(
                f"pin text offsets: the {kind} row's offset differs across this "
                f"symbol's horizontal pins ({named}), so no symbol-wide "
                f"`pinTexts.offsets.{kind}` is claimed"
            )
            continue
        offsets[kind] = (
            round(first[0], COORD_PRECISION),
            round(first[1], COORD_PRECISION),
        )
    return kinds, offsets, notes


def _keyed_apart_notes(
    offsets: Mapping[Any, Any],
    names: Mapping[str, str],
    types: Mapping[str, str],
    lengths: Mapping[str, Any] | None = None,
    rotations: Mapping[str, Any] | None = None,
) -> list[str]:
    """A note for each parser map that shares **no** key with ``offsets``.

    "The parser did not give one" is what this module leaves empty and never
    invents — which is exactly why a map that *was* given and missed anyway must
    say so: an empty name and a lost name look identical on the profile. A whole
    map missing (rather than one pin) is the signature of a key-space
    disagreement, which is the failure mode the two helpers above exist to rule
    out; when it happens anyway, the reading is reported as partial instead of
    being passed off as a symbol whose pages state no names.
    """
    notes: list[str] = []
    keys = {str(item) for item in offsets}
    for label, table in (
        ("pin_names", names),
        ("pin_types", types),
        ("pin_lengths", lengths or {}),
        ("pin_rotations", rotations or {}),
    ):
        if table and not (set(table) & keys):
            notes.append(
                f"{label}: the parser gave {len(table)} entry/entries keyed "
                f"{sorted(table)[:3]}, none of which is one of this symbol's pin "
                f"numbers ({sorted(keys)[:3]}) — every pin is left without this "
                "field rather than filled with a guess"
            )
    return notes


def _pin_sort_key(number: Any) -> tuple[int, int, str]:
    """Natural order, so ``1 < 2 < 10`` and letters follow numbers.

    The file's own pin order is a formatting artifact — 049 measured the same
    library symbol emitting its pins in different orders across two container
    formats — so a profile sorts. Without this, two parses of one symbol would
    hash differently for no electrical reason.

    Two things the key has to carry or the promise above breaks:

    * **The text breaks the tie.** ``"1"`` and ``"01"`` are the same *number*,
      and the numeric branch alone gave them the same key — so the sort kept the
      emission order and two profiles of one symbol hashed apart, which
      `canonical_json`/`geometry_hash` promise cannot happen. The key ends with
      the text itself, so equal numbers still have one fixed order.
    * **Only ASCII digits are numbers.** ``str.isdigit()`` is true for ``"²"``
      and ``"①"``, which ``int()`` then refuses — a bare `ValueError` raised
      inside :meth:`SymbolProfile.geometry_hash`, i.e. outside every
      ``except SymbolProfileError``, although :meth:`SymbolProfile.load` promises
      "every failure is a SymbolProfileError". A pin number is a free string
      (the file may number pads any way it likes): one that is not plain ASCII
      digits is ordered as text, not turned into an integer.
    """
    text = str(number).strip()
    if text.isascii() and text.isdigit():
        return (0, int(text), text)
    return (1, 0, text)


def _direction(tip: tuple[float, float], body: Box | None) -> str:
    """Which way a pin points, from its tip against the body box.

    The tip is the connection end, so it sits outside the drawn body and the
    outward direction is the axis on which it left:

    * strictly left/right/below/above the box -> that side;
    * outside on two axes (a corner) -> the axis it overshoots further;
    * on or inside the box -> "" (a zero-length or interior pin: the geometry
      does not say, and guessing would put the escape stub inside the body).

    Derived, used only when the file did not answer: a real ``PIN`` row may
    carry ``rotation``, and a usable one is read by :func:`_pin_direction`
    instead of this function. The caller is told which happened by each pin's
    ``direction_source``.
    """
    if body is None:
        return ""
    x, y = tip
    min_x, min_y, max_x, max_y = body
    overshoot = {
        "left": min_x - x,
        "right": x - max_x,
        "down": min_y - y,
        "up": y - max_y,
    }
    outward = {side: gap for side, gap in overshoot.items() if gap > 0}
    if not outward:
        return ""
    return max(outward, key=lambda side: outward[side])


def _refuse_shared_tips(pins: Iterable[SymbolPin]) -> None:
    """Two pins on one tip is a symbol that cannot be wired as drawn.

    Refused here rather than at the wire because this is the *entry point* for
    the failure 053 sec.2 names: a symbol whose pin mapping does not fit wants a
    compatible symbol or an honest capability boundary, and the one repair that
    is forbidden is renumbering pins to make the layout work.
    """
    seen: dict[tuple[float, float], str] = {}
    for pin in pins:
        key = (round(pin.tip[0], 6), round(pin.tip[1], 6))
        if key in seen:
            raise SymbolProfileError(
                f"pins {seen[key]!r} and {pin.number!r} share the tip at "
                f"({pin.tip[0]:g}, {pin.tip[1]:g}) — the symbol cannot be wired as "
                "drawn; use a symbol whose pin mapping has been verified, or "
                "report the capability boundary (053 sec.2). Renumbering the pins "
                "to fit the drawing is forbidden"
            )
        seen[key] = pin.number


# ------------------------------------------------------------------ readers


def _pins_from(value: Any) -> list[SymbolPin]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SymbolProfileError(f"$.pins must be a list, got {value!r}")
    out: list[SymbolPin] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        spot = f"pins[{index}]"
        body = _object(item, spot)
        _check_keys(body, _PIN_KEYS, spot)
        number = _text(body.get("number"), f"{spot}.number", required=True)
        if number in seen:
            raise SymbolProfileError(f"{spot}.number is {number!r}, already used")
        seen.add(number)
        direction = str(body.get("direction") or "")
        if direction not in ("", *DIRECTIONS):
            raise SymbolProfileError(
                f"{spot}.direction is {direction!r}; expected one of "
                f"{', '.join(DIRECTIONS)}, or empty when it is not known"
            )
        length = body.get("length")
        if length is not None:
            length = _number(length, f"{spot}.length")
        out.append(SymbolPin(
            number=number,
            tip=_point(body.get("tip"), f"{spot}.tip"),
            name=_text(body.get("name"), f"{spot}.name"),
            direction=direction,
            direction_source=str(body.get("directionSource") or ""),
            electrical_role=_text(body.get("electricalRole"), f"{spot}.electricalRole"),
            role_source=str(body.get("roleSource") or ""),
            pin_type=_text(body.get("pinType"), f"{spot}.pinType"),
            length=length,
        ))
    return out


def _poses_from(value: Any, source: Any) -> list[SymbolPose]:
    if value is None:
        if source is not None:
            raise SymbolProfileError(
                "$.poseSource is stated but $.poses is absent — the source "
                "describes a set that is not there"
            )
        return list(DEFAULT_POSES)
    if not isinstance(value, list) or not value:
        raise SymbolProfileError(
            f"$.poses must be a non-empty list of poses, got {value!r} — a symbol "
            "that may be drawn in no pose cannot be placed"
        )
    out: list[SymbolPose] = []
    for index, item in enumerate(value):
        spot = f"poses[{index}]"
        body = _object(item, spot)
        _check_keys(body, ("rotation", "mirror"), spot)
        rotation = body.get("rotation")
        if isinstance(rotation, bool) or rotation not in POSE_ROTATIONS:
            raise SymbolProfileError(
                f"{spot}.rotation is {rotation!r}; expected one of "
                f"{', '.join(str(item) for item in POSE_ROTATIONS)}"
            )
        mirror = body.get("mirror", False)
        if not isinstance(mirror, bool):
            raise SymbolProfileError(f"{spot}.mirror must be a boolean, got {mirror!r}")
        pose = SymbolPose(rotation=int(rotation), mirror=mirror)
        if pose in out:
            raise SymbolProfileError(f"{spot} repeats the pose {pose.label()!r}")
        out.append(pose)
    return out


def _check_pose_source(profile: SymbolProfile) -> None:
    if profile.pose_source not in (POSES_SOURCE_DECLARED, POSES_SOURCE_UNRESTRICTED):
        raise SymbolProfileError(
            f"$.poseSource is {profile.pose_source!r}; expected "
            f"{POSES_SOURCE_DECLARED!r} (a caller narrowed the set) or "
            f"{POSES_SOURCE_UNRESTRICTED!r} (nothing said, so every pose is "
            "assumed allowed)"
        )
    if (
        profile.pose_source == POSES_SOURCE_UNRESTRICTED
        and sorted((pose.rotation, pose.mirror) for pose in profile.poses)
        != sorted((pose.rotation, pose.mirror) for pose in DEFAULT_POSES)
    ):
        raise SymbolProfileError(
            "$.poses narrows the set but $.poseSource says "
            f"{POSES_SOURCE_UNRESTRICTED!r} — say {POSES_SOURCE_DECLARED!r} when a "
            "caller chose the set, so a reader can tell an assumption from a "
            "decision"
        )


def _pin_text_offsets(value: Any) -> dict[str, tuple[float, float]]:
    """``$.pinTexts.offsets`` — ``"name"``/``"number"`` -> ``(|dx|, dy)`` (532).

    Absent, empty, or a kind this build does not know: nothing is read. A row whose
    offset is unknown is a row nobody measured, and inventing one would put a box
    on the canvas at a place the host does not print — the exact failure 531
    removed from the designator/value half.
    """
    if value is None:
        return {}
    body = _object(value, "$.pinTexts")
    raw = body.get("offsets")
    if raw is None:
        return {}
    table = _object(raw, "$.pinTexts.offsets")
    out: dict[str, tuple[float, float]] = {}
    for kind in ("name", "number"):
        entry = table.get(kind)
        if entry is None:
            continue
        if not isinstance(entry, list) or len(entry) != 2:
            raise SymbolProfileError(
                f"$.pinTexts.offsets.{kind} must be [|dx|, dy] in canvas units, "
                f"got {entry!r}"
            )
        dx = _number(entry[0], f"$.pinTexts.offsets.{kind}[0]")
        dy = _number(entry[1], f"$.pinTexts.offsets.{kind}[1]")
        if dx < 0:
            raise SymbolProfileError(
                f"$.pinTexts.offsets.{kind}[0] is {dx!r} — the offset is measured "
                "from the pin's tip along the pin's own axis, so its magnitude is "
                "what is stated and the side is the pin's direction"
            )
        out[kind] = (dx, dy)
    return out


def _pin_text_kinds(value: Any) -> dict[str, tuple[str, ...]]:
    """``$.pinTexts.pins`` — which rows the host draws, pin by pin (532)."""
    if value is None:
        return {}
    body = _object(value, "$.pinTexts")
    raw = body.get("pins")
    if raw is None:
        return {}
    table = _object(raw, "$.pinTexts.pins")
    out: dict[str, tuple[str, ...]] = {}
    for number, kinds in table.items():
        if not isinstance(kinds, list):
            raise SymbolProfileError(
                f"$.pinTexts.pins.{number} must be a list of kinds, got {kinds!r}"
            )
        out[str(number)] = tuple(str(kind) for kind in kinds)
    return out


def _texts_from(value: Any) -> list[SymbolText]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SymbolProfileError(f"$.texts must be a list, got {value!r}")
    out: list[SymbolText] = []
    for index, item in enumerate(value):
        spot = f"texts[{index}]"
        body = _object(item, spot)
        _check_keys(body, _TEXT_KEYS, spot)
        x = body.get("x")
        y = body.get("y")
        out.append(SymbolText(
            kind=_text(body.get("kind"), f"{spot}.kind", required=True),
            x=None if x is None else _number(x, f"{spot}.x"),
            y=None if y is None else _number(y, f"{spot}.y"),
            bbox=check_box(body.get("bbox"), f"{spot}.bbox"),
            rotation=(
                None if body.get("rotation") is None
                else _number(body["rotation"], f"{spot}.rotation")
            ),
            mirror=(
                None if body.get("mirror") is None
                else bool(body["mirror"])
            ),
        ))
    return out


# ------------------------------------------------------------------ helpers


def _object(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SymbolProfileError(
            f"{where} must be a JSON object, got {type(value).__name__}"
        )
    return value


def _text(value: Any, where: str, required: bool = False) -> str:
    if value is None:
        if required:
            raise SymbolProfileError(f"{where} is required and missing")
        return ""
    if not isinstance(value, str):
        raise SymbolProfileError(f"{where} must be a string, got {value!r}")
    if required and not value.strip():
        raise SymbolProfileError(f"{where} is empty")
    return value.strip()


def _text_list(value: Any, where: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise SymbolProfileError(f"{where} must be a list of strings, got {value!r}")
    return list(value)


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SymbolProfileError(
            f"{where} must be a number in canvas units, got {value!r}"
        )
    return float(value)


def _point(value: Any, where: str) -> tuple[float, float]:
    if (
        not isinstance(value, (list, tuple))
        or len(value) < 2
        or any(isinstance(item, bool) or not isinstance(item, (int, float))
               for item in value[:2])
    ):
        raise SymbolProfileError(f"{where} must be [x, y] in canvas units, got {value!r}")
    return (float(value[0]), float(value[1]))


def check_box(value: Any, where: str, error: type[ValueError] = SymbolProfileError) -> Box | None:
    """Validate ``[minX, minY, maxX, maxY]`` (canvas units), or ``None``/absent.

    Public because :mod:`~boardwise.core.layoutplan` measures text and glyph
    boxes in the same units and with the same rules — one validator, so a
    LayoutPlan cannot accept a box a SymbolProfile would refuse.

    ``error`` is the caller's exception: each module raises its own type, and a
    refusal has to arrive as the error the caller's callers catch.

    Coordinates must be finite. NaN used to pass both tests here for the same
    reason it passed `cli._draw_page_box`: ``nan < x`` is false. There is no
    page-size cap: this validator also measures text boxes and keep-outs, which
    are not sheets (the page cap belongs to the page's own entry point).
    """
    from math import isfinite

    if value is None:
        return None
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 4
        or any(isinstance(item, bool) or not isinstance(item, (int, float))
               for item in value)
    ):
        raise error(
            f"{where} must be [minX, minY, maxX, maxY] in canvas units, got {value!r}"
        )
    box = (float(value[0]), float(value[1]), float(value[2]), float(value[3]))
    if not all(isfinite(item) for item in box):
        raise error(
            f"{where} is {value!r} — every coordinate must be finite: a NaN or "
            "infinite box has no extent, so nothing can be measured against it"
        )
    if box[2] < box[0] or box[3] < box[1]:
        raise error(
            f"{where} is {value!r} — maxX/maxY are below minX/minY, which is not a box"
        )
    return box


def _check_keys(body: dict[str, Any], allowed: tuple[str, ...], where: str) -> None:
    unknown = sorted(set(body) - set(allowed))
    if unknown:
        raise SymbolProfileError(
            f"{where}: unknown key(s) {', '.join(unknown)}; allowed: "
            f"{', '.join(allowed)}"
        )
