"""Physical board endpoints that are not ordinary component-pin pads.

EasyEDA Pro projects can carry plated or non-plated mounting lands as unnamed
placement instances, and the live editor can expose standalone pads as
primitives without a placement.  Those physical endpoints are invisible to a
pin table keyed by ``(designator, pin_number)``.  This module gives offline
``PadGeometry`` and live ``pcb.readback`` one shared, JSON-native endpoint
vocabulary so later reports can disclose them as an additional view.  It does
not change ``Net.pins``, the core model, geometry, parsers, or any existing
report output.

Two consumer entry points extract the same :class:`BoardEndpoint` objects:

* :func:`endpoints_from_geometry_pads` reads already-instanced offline pads.
* :func:`endpoints_from_pcb_readback` reads a live readback payload, including
  its primitive metadata and non-pad rows.

:func:`summarize_board_endpoints` is the shared aggregation and judgement
layer.  It is pure: the caller supplies the set of nets known to have actual
component pins.  This module never imports the design model at runtime.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .geometry import PadGeometry


_OWNER_KINDS = frozenset({"unassigned_pad", "unnamed_placement_pad"})
_SLOT = "SLOT"
_EXTERNAL_TEXT = "板外端点，需外部电路证据"
_CONNECTED_TEXT = "已连接器件引脚"


def _finite_number(value: Any) -> float | None:
    """Return a finite real as ``float``; booleans and junk are unread."""

    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _bool_or_none(value: Any) -> bool | None:
    """Strict tri-state: only an actual bool is a reading."""

    return value if isinstance(value, bool) else None


def _text_or_none(value: Any) -> str | None:
    """A non-empty string, preserved verbatim; everything else is absent."""

    if isinstance(value, str) and value.strip():
        return value
    return None


def _scalar_text_or_none(value: Any) -> str | None:
    """A non-empty string or scalar rendered as text (pin numbers, ids)."""

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _first_string(
    mapping: Mapping[str, Any], keys: tuple[str, ...]
) -> str | None:
    for key in keys:
        value = _text_or_none(mapping.get(key))
        if value is not None:
            return value
    return None


def _first_scalar_text(
    mapping: Mapping[str, Any], keys: tuple[str, ...]
) -> str | None:
    for key in keys:
        value = _scalar_text_or_none(mapping.get(key))
        if value is not None:
            return value
    return None


def _first_finite(
    mapping: Mapping[str, Any], keys: tuple[str, ...]
) -> float | None:
    for key in keys:
        if key not in mapping:
            continue
        value = _finite_number(mapping[key])
        if value is not None:
            return value
    return None


def _first_bool(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> bool | None:
    for key in keys:
        if key not in mapping:
            continue
        value = _bool_or_none(mapping[key])
        if value is not None:
            return value
    return None


def _layer_tuple(value: Any) -> tuple[int, ...] | None:
    """Preserve the unread/empty distinction: ``None`` stays ``None``."""

    if value is None:
        return None
    try:
        return tuple(value)
    except TypeError:
        return None


def _endpoint_sort_key(endpoint: "BoardEndpoint") -> tuple[Any, ...]:
    """Canonical order: net, x (unknown last), y (unknown last), id, facts."""

    x_key = (0, endpoint.x) if endpoint.x is not None else (1, 0.0)
    y_key = (0, endpoint.y) if endpoint.y is not None else (1, 0.0)
    return (
        endpoint.net or "",
        x_key,
        y_key,
        endpoint.primitive_id,
        json.dumps(endpoint.to_dict(), sort_keys=True, ensure_ascii=False),
    )


def _sorted_endpoints(endpoints: Iterable["BoardEndpoint"]) -> list["BoardEndpoint"]:
    return sorted(endpoints, key=_endpoint_sort_key)


@dataclass(frozen=True)
class BoardEndpoint:
    """One physical pad/hole endpoint outside the designator-pin table.

    Required identity and geometry:

    * ``primitive_id`` — the source pad id (offline ``PadGeometry.id``; live
      row ``primitiveId`` with a ``fields.PrimitiveId`` fallback).
    * ``net`` — net name, or ``None`` when unnamed/unread; empty strings are
      normalized to ``None`` by the extractors.
    * ``x`` / ``y`` / ``width`` / ``height`` — values in the source's own
      units, never converted here.  Unread or non-finite values are ``None``;
      a missing position is never replaced by ``0.0``.
    * ``pin_number`` / ``component_id`` — traceability facts, or ``None`` when
      the source has none.  ``component_id`` is retained even when an offline
      designator is outside the caller's explicit ``named_designators`` set.
    * ``owner_kind`` — exactly one of:

      - ``"unassigned_pad"``: no placement ownership (a standalone free pad),
        or an offline placement reference outside the supplied validity set,
        or a designator explicitly outside ``named_designators``;
      - ``"unnamed_placement_pad"``: belongs to a placement whose designator
        is absent/blank (for example an unnamed mounting-hole footprint).

    Hole and copper facts:

    * ``hole_type`` — verbatim shape text (``"ROUND"``, ``"SLOT"``, or ``""``
      when the source did not say).
    * ``hole_width`` / ``hole_height`` — the hole's two extents when read.
    * ``hole_diameter`` — the diameter for a non-slot hole; always ``None``
      for ``hole_type == "SLOT"`` (162b rule), even if a source sent one.
    * ``plated`` — strict three-state: ``True`` (plated), ``False`` (NPTH), or
      ``None`` (not stated).  ``None`` is never collapsed to a boolean.
    * ``effective_layer_ids`` — tuple of copper layer ids, or:

      - ``None``: copper layers were not read (unknown);
      - ``()``: read as occupying no copper layer (bare mechanical hole).

      ``None`` and ``()`` are deliberately different facts.  Offline values
      come only from the pad's effective-layer reading, never from a
      footprint-layer guess.  The live extractor cannot establish the full
      stack from a single-sided layer id and therefore always leaves this
      field as ``None``.

    Derived read-only properties (:attr:`has_copper`,
    :attr:`copper_layers_unknown`, :attr:`is_bare_mechanical_hole`) are not
    dataclass fields and do not participate in equality.
    """

    primitive_id: str
    net: str | None
    x: float | None
    y: float | None
    width: float | None
    height: float | None
    pin_number: str | None
    component_id: str | None
    owner_kind: str
    hole_type: str = ""
    hole_width: float | None = None
    hole_height: float | None = None
    hole_diameter: float | None = None
    plated: bool | None = None
    effective_layer_ids: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        if self.owner_kind not in _OWNER_KINDS:
            raise ValueError(
                "owner_kind must be 'unassigned_pad' or "
                "'unnamed_placement_pad'"
            )
        if self.effective_layer_ids is not None and not isinstance(
            self.effective_layer_ids, tuple
        ):
            object.__setattr__(
                self, "effective_layer_ids", tuple(self.effective_layer_ids)
            )
        if self.hole_type == _SLOT:
            object.__setattr__(self, "hole_diameter", None)

    @property
    def has_hole(self) -> bool:
        """Whether the pad has a hole of any shape.

        Mirrors ``PadGeometry.has_hole``: a hole is present when either the
        hole width or the hole diameter was read.  A slot retains
        ``hole_width`` even though its ``hole_diameter`` is ``None``.
        """

        return self.hole_width is not None or self.hole_diameter is not None

    @property
    def has_copper(self) -> bool:
        """True only when copper layers were read and at least one exists."""

        return (
            self.effective_layer_ids is not None
            and len(self.effective_layer_ids) > 0
        )

    @property
    def copper_layers_unknown(self) -> bool:
        """True when the copper layer reading is absent (``None``)."""

        return self.effective_layer_ids is None

    @property
    def is_bare_mechanical_hole(self) -> bool:
        """A hole read as occupying no copper layer (``effective == ()``)."""

        return self.has_hole and self.effective_layer_ids == ()

    def to_dict(self) -> dict[str, Any]:
        """Return the fixed-key JSON-native representation.

        Every dataclass field is included; tuples become lists and all
        ``None`` values stay ``None``.  Derived properties are not included.
        """

        return {
            "primitive_id": self.primitive_id,
            "net": self.net,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "pin_number": self.pin_number,
            "component_id": self.component_id,
            "owner_kind": self.owner_kind,
            "hole_type": self.hole_type,
            "hole_width": self.hole_width,
            "hole_height": self.hole_height,
            "hole_diameter": self.hole_diameter,
            "plated": self.plated,
            "effective_layer_ids": (
                None
                if self.effective_layer_ids is None
                else list(self.effective_layer_ids)
            ),
        }


def endpoints_from_geometry_pads(
    pads: Iterable[Any],
    *,
    named_designators: Collection[str] | None = None,
    valid_component_ids: Collection[str] | None = None,
) -> list[BoardEndpoint]:
    """Extract non-component-pin endpoints from offline pad geometry.

    Classification priority (conservative, in this exact order):

    1. Let the trimmed designator be ``(pad.component or "").strip()``.  When
       it is non-empty, the pad is normally an ordinary component pin pad and
       is skipped.  If the caller explicitly supplies ``named_designators``
       and the trimmed designator is not in that normalized set, the pad is
       kept as ``"unassigned_pad"`` (with ``component_id`` retained) rather
       than silently dropped or treated as an unnamed placement.
    2. With a blank designator and a blank/``None`` ``component_id``, the pad
       is ``"unassigned_pad"``.
    3. With a non-blank ``component_id`` and an explicitly supplied
       ``valid_component_ids`` that does not contain it, the reference is
       treated as an orphan and classified ``"unassigned_pad"``.
    4. Otherwise a non-blank ``component_id`` with a blank designator is
       ``"unnamed_placement_pad"``.  When ``valid_component_ids`` is omitted
       no orphan test is performed.

    ``hole_diameter`` is taken from the pad only for a non-slot hole; it is
    always ``None`` when ``hole_type == "SLOT"`` (while ``hole_width`` and
    ``hole_height`` are kept).  ``plated`` is preserved as strict
    ``True``/``False``/``None``.  ``effective_layer_ids`` is converted to a
    tuple verbatim (``None`` remains unknown, ``[]`` becomes ``()``); it is
    never derived from ``footprint_layer_id``.  Positions, sizes, and unit
    values are carried in the source's own units with no conversion; unread
    coordinates become ``None``, never ``0.0``.

    The result is deterministically sorted by ``(net or "", x with unknown
    last, y with unknown last, primitive_id)`` with a final JSON tie-breaker.
    """

    named = (
        None
        if named_designators is None
        else {
            value.strip()
            for value in named_designators
            if isinstance(value, str) and value.strip()
        }
    )
    valid_ids = (
        None
        if valid_component_ids is None
        else {
            value.strip()
            for value in valid_component_ids
            if isinstance(value, str) and value.strip()
        }
    )
    endpoints: list[BoardEndpoint] = []
    for pad in pads:
        raw_designator = getattr(pad, "component", None)
        designator = (
            raw_designator.strip()
            if isinstance(raw_designator, str)
            else ""
        )
        raw_component_id = getattr(pad, "component_id", None)
        component_id = (
            raw_component_id.strip()
            if isinstance(raw_component_id, str)
            else ""
        )
        if not component_id:
            component_id = None
        if designator:
            if named is None or designator in named:
                continue
            owner_kind = "unassigned_pad"
        else:
            if component_id is None:
                owner_kind = "unassigned_pad"
            elif valid_ids is not None and component_id not in valid_ids:
                owner_kind = "unassigned_pad"
            else:
                owner_kind = "unnamed_placement_pad"

        raw_hole_type = getattr(pad, "hole_type", "")
        hole_type = (
            raw_hole_type
            if isinstance(raw_hole_type, str)
            else ("" if raw_hole_type is None else str(raw_hole_type))
        )
        hole_diameter = (
            None
            if hole_type == _SLOT
            else _finite_number(getattr(pad, "hole_diameter", None))
        )
        raw_primitive_id = getattr(pad, "id", "")
        primitive_id = (
            raw_primitive_id
            if isinstance(raw_primitive_id, str)
            else (
                ""
                if raw_primitive_id is None
                else str(raw_primitive_id)
            )
        )
        endpoints.append(
            BoardEndpoint(
                primitive_id=primitive_id,
                net=_text_or_none(getattr(pad, "net", None)),
                x=_finite_number(getattr(pad, "x", None)),
                y=_finite_number(getattr(pad, "y", None)),
                width=_finite_number(getattr(pad, "width", None)),
                height=_finite_number(getattr(pad, "height", None)),
                pin_number=_scalar_text_or_none(
                    getattr(pad, "pin_number", None)
                ),
                component_id=component_id,
                owner_kind=owner_kind,
                hole_type=hole_type,
                hole_width=_finite_number(
                    getattr(pad, "hole_width", None)
                ),
                hole_height=_finite_number(
                    getattr(pad, "hole_height", None)
                ),
                hole_diameter=hole_diameter,
                plated=_bool_or_none(getattr(pad, "plated", None)),
                effective_layer_ids=_layer_tuple(
                    getattr(pad, "effective_layer_ids", None)
                ),
            )
        )
    return _sorted_endpoints(endpoints)


def _live_hole_facts(
    fields: Mapping[str, Any],
) -> tuple[str, float | None, float | None, float | None, bool | None]:
    """Read hole type/extents/diameter/plating without inventing data."""

    raw_hole = fields.get("Hole")
    hole = raw_hole if isinstance(raw_hole, Mapping) else {}
    hole_type = (
        _first_string(hole, ("holeType", "type"))
        or _first_string(fields, ("HoleType", "holeType", "HoleShape"))
        or ""
    )

    explicit_width = _first_finite(hole, ("width", "Width"))
    explicit_height = _first_finite(hole, ("height", "Height"))
    hole_width = explicit_width
    if hole_width is None:
        hole_width = _first_finite(fields, ("HoleWidth",))
    hole_height = explicit_height
    if hole_height is None:
        hole_height = _first_finite(fields, ("HoleHeight",))

    radius = _first_finite(hole, ("radius", "Radius"))
    if radius is None:
        radius = _first_finite(fields, ("HoleRadius",))
    diameter = _first_finite(hole, ("diameter", "Diameter"))
    if diameter is None:
        diameter = _first_finite(fields, ("HoleDiameter",))

    derived_diameter = diameter
    if derived_diameter is None and radius is not None:
        derived_diameter = 2.0 * radius
    if hole_width is None:
        hole_width = derived_diameter
    if hole_height is None and derived_diameter is not None:
        hole_height = derived_diameter

    if hole_type == _SLOT:
        hole_diameter = None
    else:
        # The 162b rule: a non-slot round hole's diameter is its width.
        hole_diameter = (
            derived_diameter if derived_diameter is not None else hole_width
        )

    plated = _first_bool(hole, ("plated", "Plated"))
    if plated is None:
        plated = _first_bool(fields, ("Plated", "plated"))
    return hole_type, hole_width, hole_height, hole_diameter, plated


def endpoints_from_pcb_readback(readback: Mapping[str, Any]) -> dict[str, Any]:
    """Extract physical board endpoints from a live ``pcb.readback`` payload.

    Expected shape is the public ``pcb.readback`` dict:
    ``{"kind": "pcb", "components": [...], "primitives": [...]}``.  Rows with
    a ``__meta`` key are the primitive-reader sentinel, not objects; every
    such row is skipped and its metadata is copied verbatim into
    ``coverage["primitivesMeta"]``.  Only non-meta rows whose namespace is
    exactly ``"pcb_PrimitivePad"`` are pads; other namespaces are counted in
    ``coverage["nonPadPrimitiveRows"]``.

    Component ownership is conservative and never guessed:

    * ``components`` rows with a non-empty string ``designator`` establish
      ``named_comp_ids``; rows with ``designator`` equal to ``None`` or blank
      string establish ``unnamed_comp_ids``.  An id that appears as both is
      contradictory and is never treated as an unnamed placement.
    * For each pad row, the first non-empty string ownership id among
      ``ComponentId``, ``ComponentPrimitiveId``, ``ParentComponentId``, and
      ``PartPrimitiveId`` is the owner id.  A non-empty ``fields.Designator``
      always makes the row a component pin pad and it is skipped.
    * A named component pad is skipped.  A pad with a non-empty owner id is
      emitted only when that id is definitively in ``unnamed_comp_ids`` (and
      not contradicted by ``named_comp_ids``); it is then
      ``"unnamed_placement_pad"`` with ``component_id`` set to that id.
    * An owner id that is named, unknown, or contradictory is skipped
      fail-safe as belonging to some component instance (counted in
      ``componentPadPrimitivesSkipped``); it is never misrepresented as a
      standalone pad.
    * Only a pad with no ownership id and no non-empty ``Designator`` is
      ``"unassigned_pad"``.  Merely having some unnamed placement elsewhere
      in the readback is not evidence tying an unowned pad to it, so no such
      guess is made: correspondence to an unnamed placement requires one of
      the explicit ownership-id keys above.

    Field extraction accepts spelling aliases and otherwise returns ``None``:

    * net: ``Net`` / ``net`` / ``NetName`` (empty becomes ``None``);
    * position: ``X`` / ``x`` and ``Y`` / ``y`` (finite numbers only; missing
      coordinates stay ``None``, never ``0.0``);
    * size: top-level ``Width`` / ``width`` / ``PadWidth`` and ``Height`` /
      ``height`` / ``PadHeight`` only.  Nested default-pad structures are
      not interpreted because their live shape is unproven and guessing
      geometry would be worse than an honest ``None``;
    * hole: an optional ``Hole`` mapping (``holeType``/``type``,
      ``width``/``Width``, ``height``/``Height``, ``radius``/``Radius``,
      ``plated``/``Plated``) or top-level ``HoleRadius``, ``HoleDiameter``,
      ``HoleWidth``, ``HoleHeight``, ``Plated`` (and optionally
      ``HoleType``/``holeType``/``HoleShape``).  Slot holes always end with
      ``hole_diameter is None``; a non-slot hole uses an explicit diameter
      or its width.  Plating is accepted only as a real boolean, otherwise
      ``None``;
    * pin traceability: ``PinNumber`` / ``pinNumber`` / ``PinNo`` when
      present;
    * primitive id: row ``primitiveId``, falling back to
      ``fields.PrimitiveId`` when blank; an empty id is kept as ``""``.

    **Unit and layer honesty.**  Values are carried in the live source's own
    units with no conversion.  Live fields may carry only a single-sided
    ``Layer``/``layerId``; that does not establish the complete copper
    stack, so ``effective_layer_ids`` is always ``None`` here (unknown), not
    a guessed list.  ``plated`` remains an independent tri-state fact.

    Every non-skipped ``pcb_PrimitivePad`` produces one ``BoardEndpoint`` even
    when its coordinates or fields are unreadable; coverage reports
    ``endpointsWithUnknownPosition`` and the component skip count.  Returned
    endpoints use the same deterministic sort as the offline extractor.
    """

    raw_components = readback.get("components")
    components = raw_components if isinstance(raw_components, list) else []
    named_comp_ids: set[str] = set()
    unnamed_comp_ids: set[str] = set()
    for row in components:
        if not isinstance(row, Mapping):
            continue
        raw_id = row.get("primitiveId")
        component_id = (
            raw_id.strip() if isinstance(raw_id, str) else ""
        )
        if not component_id:
            continue
        designator = row.get("designator")
        if isinstance(designator, str) and designator.strip():
            named_comp_ids.add(component_id)
        elif designator is None or (
            isinstance(designator, str) and not designator.strip()
        ):
            unnamed_comp_ids.add(component_id)

    raw_primitives = readback.get("primitives")
    primitives = raw_primitives if isinstance(raw_primitives, list) else []
    primitives_meta: Any = None
    total_pad_primitives = 0
    component_pads_skipped = 0
    non_pad_primitives = 0
    malformed_primitives = 0
    endpoints: list[BoardEndpoint] = []

    for row in primitives:
        if not isinstance(row, Mapping):
            malformed_primitives += 1
            continue
        if "__meta" in row:
            if primitives_meta is None and row.get("__meta") is not None:
                primitives_meta = copy.deepcopy(row.get("__meta"))
            continue
        if row.get("namespace") != "pcb_PrimitivePad":
            non_pad_primitives += 1
            continue

        total_pad_primitives += 1
        raw_fields = row.get("fields")
        fields: Mapping[str, Any] = (
            raw_fields if isinstance(raw_fields, Mapping) else {}
        )
        owner_id = _first_string(
            fields,
            (
                "ComponentId",
                "ComponentPrimitiveId",
                "ParentComponentId",
                "PartPrimitiveId",
            ),
        )
        raw_designator = fields.get("Designator")
        has_designator = (
            isinstance(raw_designator, str)
            and bool(raw_designator.strip())
        )

        if has_designator:
            component_pads_skipped += 1
            continue
        if owner_id is not None:
            if (
                owner_id in unnamed_comp_ids
                and owner_id not in named_comp_ids
            ):
                owner_kind = "unnamed_placement_pad"
            else:
                component_pads_skipped += 1
                continue
        else:
            owner_kind = "unassigned_pad"

        raw_primitive_id = row.get("primitiveId")
        primitive_id = _scalar_text_or_none(raw_primitive_id)
        if primitive_id is None:
            primitive_id = (
                _first_scalar_text(fields, ("PrimitiveId",)) or ""
            )
        (
            hole_type,
            hole_width,
            hole_height,
            hole_diameter,
            plated,
        ) = _live_hole_facts(fields)
        endpoints.append(
            BoardEndpoint(
                primitive_id=primitive_id,
                net=_first_string(fields, ("Net", "net", "NetName")),
                x=_first_finite(fields, ("X", "x")),
                y=_first_finite(fields, ("Y", "y")),
                width=_first_finite(
                    fields, ("Width", "width", "PadWidth")
                ),
                height=_first_finite(
                    fields, ("Height", "height", "PadHeight")
                ),
                pin_number=_first_scalar_text(
                    fields, ("PinNumber", "pinNumber", "PinNo")
                ),
                component_id=(
                    owner_id if owner_kind == "unnamed_placement_pad" else None
                ),
                owner_kind=owner_kind,
                hole_type=hole_type,
                hole_width=hole_width,
                hole_height=hole_height,
                hole_diameter=hole_diameter,
                plated=plated,
                # A single Layer/layerId reading is not the whole copper
                # stack; leave effective_layer_ids honestly unknown.
                effective_layer_ids=None,
            )
        )

    ordered = _sorted_endpoints(endpoints)
    coverage = {
        "primitivesMeta": primitives_meta,
        "totalPadPrimitivesSeen": total_pad_primitives,
        "nonPadPrimitiveRows": non_pad_primitives,
        "malformedPrimitiveRows": malformed_primitives,
        "endpointsProduced": len(ordered),
        "componentPadPrimitivesSkipped": component_pads_skipped,
        "unnamedPlacementPadCount": sum(
            1 for endpoint in ordered if endpoint.owner_kind == "unnamed_placement_pad"
        ),
        "unassignedPadCount": sum(
            1 for endpoint in ordered if endpoint.owner_kind == "unassigned_pad"
        ),
        "endpointsWithUnknownPosition": sum(
            1
            for endpoint in ordered
            if endpoint.x is None or endpoint.y is None
        ),
        "endpointsWithUnknownNet": sum(
            1 for endpoint in ordered if endpoint.net is None
        ),
        "namedComponentIdsSeen": len(named_comp_ids),
        "unnamedComponentIdsSeen": len(
            unnamed_comp_ids - named_comp_ids
        ),
        "contradictoryComponentIds": len(
            named_comp_ids & unnamed_comp_ids
        ),
    }
    return {"endpoints": ordered, "coverage": coverage}


def summarize_board_endpoints(
    endpoints: Iterable[BoardEndpoint],
    *,
    component_nets: Collection[str] = (),
    coverage: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate endpoints into deterministic, JSON-native net judgements.

    ``component_nets`` is supplied by the caller and means "nets with at
    least one real component pin" (for example, names of model nets with
    pins).  This shared module deliberately does not import the model.

    Endpoints with ``net is None`` or a blank string are excluded from
    ``byNet`` and counted only in ``counts.noNetEndpointCount``.  Each named
    net row has fixed keys:

    * ``hasComponentPins`` — net membership in ``component_nets``;
    * ``requiresExternalCircuitEvidence`` — true exactly when the net has
      endpoints and no component pin;
    * ``statusText`` — the exact sentence ``"板外端点，需外部电路证据"``
      when external evidence is required, else ``"已连接器件引脚"``.  This is
      an endpoint-disclosure judgement, never an open-circuit ERROR.

    ``counts`` contains ``platedHoleEndpointCount`` (``plated is True`` and
    a hole exists), ``bareMechanicalHoleCount``, ``unknownPlatedCount``
    (hole exists and plating is ``None``), ``noNetEndpointCount``, and
    ``copperLayerUnknownCount`` (copper layers are ``None``).  A caller's
    ``coverage`` mapping is copied unchanged into the top-level key
    ``"coverage"``; omitted coverage is represented by ``None``.

    The result has fixed top-level keys ``version`` (1), ``totalEndpoints``,
    ``endpoints`` (sorted ``to_dict()`` rows), ``byNet`` (sorted by net),
    ``counts``, and ``coverage``.  Shuffling the input does not change the
    result.  All returned values are native JSON types (tuples become lists).
    """

    ordered = _sorted_endpoints(endpoints)
    known_component_nets = set(component_nets or ())
    grouped: dict[str, list[BoardEndpoint]] = {}
    no_net_count = 0
    for endpoint in ordered:
        net = endpoint.net
        if isinstance(net, str) and net.strip():
            grouped.setdefault(net, []).append(endpoint)
        else:
            no_net_count += 1

    by_net: list[dict[str, Any]] = []
    for net in sorted(grouped):
        group = grouped[net]
        has_component_pins = net in known_component_nets
        requires_external = (
            len(group) > 0 and not has_component_pins
        )
        by_net.append(
            {
                "net": net,
                "endpointCount": len(group),
                "hasComponentPins": has_component_pins,
                "requiresExternalCircuitEvidence": requires_external,
                "statusText": (
                    _EXTERNAL_TEXT if requires_external else _CONNECTED_TEXT
                ),
            }
        )

    counts = {
        "platedHoleEndpointCount": sum(
            1
            for endpoint in ordered
            if endpoint.plated is True and endpoint.has_hole
        ),
        "bareMechanicalHoleCount": sum(
            1
            for endpoint in ordered
            if endpoint.is_bare_mechanical_hole
        ),
        "unknownPlatedCount": sum(
            1
            for endpoint in ordered
            if endpoint.has_hole and endpoint.plated is None
        ),
        "noNetEndpointCount": no_net_count,
        "copperLayerUnknownCount": sum(
            1
            for endpoint in ordered
            if endpoint.effective_layer_ids is None
        ),
    }
    return {
        "version": 1,
        "totalEndpoints": len(ordered),
        "endpoints": [endpoint.to_dict() for endpoint in ordered],
        "byNet": by_net,
        "counts": counts,
        "coverage": (
            None
            if coverage is None
            else copy.deepcopy(dict(coverage))
        ),
    }


__all__ = [
    "BoardEndpoint",
    "endpoints_from_geometry_pads",
    "endpoints_from_pcb_readback",
    "summarize_board_endpoints",
]
