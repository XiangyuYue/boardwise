"""P2d: import one schematic page as a LayoutPlan with a verifiable sidecar.

This module only *reads* a standalone schematic page.  It never writes the host,
never talks to the editor and never invents layout evidence.  The returned
``LayoutPlan`` is the part of the page the existing plan contract can carry;
everything else that was read is kept in ``sidecar`` and, where the plan cannot
represent a primitive at all, named once in ``sidecar["unsupported"]``.

Coordinates are the canvas coordinates the existing parsers already expose
(``collect_page_layout`` / ``collect_placed_attributes``): file y has already
been negated exactly once.  The adapter performs no second flip and no page
offset.  Text boxes are measured with ``svgpreview._source_text`` (the font
ruler the preview uses) and converted from SVG y back to canvas y.

Public API
----------
``import_page(path, *, strict=False) -> PageImport``
    ``PageImport.layout`` is a :class:`LayoutPlan`; ``.profiles`` is the
    ``symbolRef -> SymbolProfile`` book needed by ``layoutgeometry``;
    ``.page_box`` is the explicitly declared sheet box; ``.sidecar`` is a JSON
    value. The draft ``.circuit`` and empty ``.presentation`` bind its source
    hashes. ``strict=True`` raises :class:`UnsupportedPageError` when the
    sidecar's ``unsupported`` list is non-empty.

``render_import_preview(layout, profiles, page_box) -> str``
    Render a diagnostic visible projection without editing the electrical data.

``verify_page_import(path, layout, sidecar) -> PageImport``
    Checks the bundle hash, the layout's own hashes, then independently rereads
    ``path`` and requires the rebuilt layout and sidecar to be identical.  The
    source archive hash recorded in the sidecar must therefore equal the hash
    of the file reread here.

Unsupported is disclosed, never silently dropped.  In particular, a page
``LINE`` whose lineGroup has no ``WIRE`` head is *not* wired into the circuit:
each such record is listed with its source record id and raw start/end
coordinates, marked ``editable: False``.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from ..core.circuitspec import CircuitSpec
from ..core.layoutplan import (
    ROUTE_REFERENCE_REPLAY,
    TEXT_MODE_NATIVE,
    TEXT_MODE_NATIVE_HIDDEN,
    LayoutJunction,
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    LayoutTarget,
    LayoutText,
)
from ..core.presentationspec import PresentationSpec
from ..core.symbolprofile import SymbolProfile, from_parsed_symbol, unit_profiles_from_parsed_symbol
from ..parsers.epru_stream import iter_epru_records, load_epru_text, resolve_records
from ..parsers.schematic import (
    build_schematic_model,
    collect_page_layout,
    collect_placed_attributes,
    collect_symbol_details,
)
from . import layoutgeometry, svgpreview
from .v4circuitspec import circuit_spec_from_design_model

SIDECAR_SCHEMA = "boardwise-page-import/1"
PIN_TOLERANCE = 0.011  # page parts are rounded to 2 decimals by the parser


class PageImportError(ValueError):
    """The page cannot be imported without guessing or losing a fact."""


class UnsupportedPageError(PageImportError):
    """The page imported only partially and the caller asked for strictness."""

    def __init__(self, message: str, unsupported: list[dict[str, Any]]):
        super().__init__(message)
        self.unsupported = unsupported


@dataclass
class PageImport:
    layout: LayoutPlan
    profiles: dict[str, SymbolProfile]
    page_box: tuple[float, float, float, float]
    sidecar: dict[str, Any]
    circuit: CircuitSpec
    presentation: PresentationSpec

    def __iter__(self) -> Iterator[Any]:
        yield self.layout
        yield self.profiles
        yield self.page_box
        yield self.sidecar

    @property
    def complete(self) -> bool:
        return not self.sidecar.get("unsupported")


def render_import_preview(
    layout: LayoutPlan,
    profiles: Mapping[str, SymbolProfile] | Sequence[SymbolProfile],
    page_box: tuple[float, float, float, float],
    *,
    scale: float = 1.5,
) -> str:
    """Render a diagnostic SVG without mutating the imported layout.

    Native-hidden labels stay in the source layout for electrical purposes.
    This visible-only projection filters those labels from a render copy and
    puts the original, complete geometry digest in the first note.
    """
    visible_labels = [
        label for label in layout.labels
        if label.text_mode != TEXT_MODE_NATIVE_HIDDEN
    ]
    if len(visible_labels) == len(layout.labels):
        return svgpreview.render_svg(
            layout, profiles, page_box=page_box, scale=scale)
    note = (
        "visible-only projection: original layout geometry sha256 "
        f"{layout.geometry_sha256()}"
    )
    projected = replace(
        layout, labels=visible_labels, notes=[note, *layout.notes])
    return svgpreview.render_svg(
        projected, profiles, page_box=page_box, scale=scale)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _bundle_digest(layout: LayoutPlan, sidecar: Mapping[str, Any]) -> str:
    body = {key: value for key, value in sidecar.items() if key != "bundleSha256"}
    return _sha({"layout": layout.to_jsonable(), "sidecar": body})


def _profile_ref(symbol_uuid: str, unit: str) -> str:
    return f"{symbol_uuid}#{unit}" if unit else symbol_uuid


def _unsupported(kind: str, reason: str, **fields: Any) -> dict[str, Any]:
    return {"kind": kind, "reason": reason, "editable": False, **fields}


def _allocator_metadata_body(body: Any) -> dict[str, Any] | None:
    """Return the allocator slot shape, or None for any unknown placeholder."""
    if not isinstance(body, Mapping) or set(body) != {"dataType", "max"}:
        return None
    data_type, maximum = body["dataType"], body["max"]
    if not isinstance(data_type, str) or not data_type.strip():
        return None
    if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 0:
        return None
    return {"dataType": data_type, "max": maximum}


def _finite_number(value: Any, where: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise PageImportError(f"{where}: not a number: {value!r}") from exc
    if not isfinite(number):
        raise PageImportError(f"{where}: not finite: {value!r}")
    return number


def _text_box(value: Any, anchor: tuple[float, float], *, align: str, rotation: Any,
              mirror: bool, font_size: Any, role: str):
    """Run the preview's own font ruler, then convert SVG y back to canvas y."""
    bounds: list[tuple[float, float]] = []
    svg = svgpreview._source_text(
        value, (float(anchor[0]), -float(anchor[1])), align=align,
        turns=svgpreview._quarter_turn(rotation or 0), mirror=mirror,
        font_size=font_size, bounds=bounds, role=role,
    )
    if not bounds:
        raise ValueError("font ruler returned no text bounds")
    xs = [point[0] for point in bounds]
    ys = [-point[1] for point in bounds]
    box = (min(xs), min(ys), max(xs), max(ys))
    if not all(isfinite(item) for item in box) or box[0] > box[2] or box[1] > box[3]:
        raise ValueError(f"invalid text box {box!r}")
    return box, svg


def _page_box(layout: Any) -> tuple[str, tuple[float, float, float, float], dict[str, Any]]:
    if len(layout.sheets) != 1:
        raise PageImportError(
            "expected exactly one page sheet declaration; got "
            f"{len(layout.sheets)} — a multi-page or undeclared frame is not defaulted"
        )
    page = next(iter(layout.sheets))
    sheet = layout.sheets[page]
    if sheet.status != "declared":
        raise PageImportError(f"sheet {page}: status is {sheet.status!r}, not 'declared'")
    attrs = dict(sheet.attrs)
    if "Width" not in attrs or "Height" not in attrs:
        raise PageImportError(
            f"sheet {page}: Width and Height must both be explicitly declared; "
            "defaulting to A4 is forbidden"
        )
    width = _finite_number(attrs["Width"], f"sheet {page} Width")
    height = _finite_number(attrs["Height"], f"sheet {page} Height")
    if width <= 0 or height <= 0:
        raise PageImportError(f"sheet {page}: Width and Height must be positive")
    try:
        ox, oy = (float(item) for item in sheet.origin)
    except (TypeError, ValueError) as exc:
        raise PageImportError(f"sheet {page}: malformed origin {sheet.origin!r}") from exc
    if not all(isfinite(item) for item in (ox, oy)):
        raise PageImportError(f"sheet {page}: non-finite origin")
    box = (ox, oy, ox + width, oy + height)
    info = {
        "uuid": page, "status": sheet.status, "attrs": attrs,
        "origin": [ox, oy], "frameId": getattr(sheet, "frame_id", ""),
    }
    return page, box, info


def _resolved_attr(attr: Any, component: Any, device_name: str | None) -> tuple[str | None, str]:
    """(resolved display text, resolution basis), never guessing an empty value."""
    raw = attr.value
    if raw is None:
        if attr.key == "Name" and device_name not in (None, ""):
            return str(device_name), "existing device_name (raw value is null)"
        return None, "unresolved: raw value is null and no existing device_name"
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return None, "unresolved: empty or whitespace-only value is not guessed"
        if stripped == "={Value}":
            if component is not None and component.value not in (None, ""):
                return str(component.value), "={Value} resolved through model value"
            return None, "unresolved ={Value}: model value is empty"
        if stripped == "={Manufacturer Part}":
            if component is not None and component.mpn not in (None, ""):
                return str(component.mpn), "={Manufacturer Part} resolved through model mpn"
            return None, "unresolved ={Manufacturer Part}: model mpn is empty"
        return raw, "literal source value"
    return str(raw), "literal source value"


def import_page(path: str | Path, *, strict: bool = False) -> PageImport:
    """Read one standalone page into a zero-offset LayoutPlan plus a sidecar."""
    source = Path(path)
    try:
        source_bytes = source.read_bytes()
    except OSError as exc:
        raise PageImportError(f"{source}: cannot be read ({exc})") from exc
    source_sha = hashlib.sha256(source_bytes).hexdigest()

    try:
        page_layout = collect_page_layout(source)
        placed_attrs = collect_placed_attributes(source)
        details = collect_symbol_details(source)
        model = build_schematic_model(source)
    except Exception as exc:  # keep the refusal's source context
        raise PageImportError(f"{source}: parser refused the page: {exc}") from exc

    text, _ = load_epru_text(source)
    records = resolve_records(iter_epru_records(text))
    # Only records inside the SCH_PAGE document are page primitives.  A SYMBOL
    # (or DEVICE) DOCHEAD ends that scope; keeping its PIN/RECT/ATTR rows under
    # the preceding page would both mis-own source ids and invent primitives.
    scene: list[tuple[str, Any]] = []
    scope: str | None = None
    for record in records:
        if record.type == "DOCHEAD":
            scope = None
            body = record.body
            if body is None:
                continue
            if body.get("docType") == "SCH_PAGE":
                scope = str(body.get("uuid") or "")
                scene.append((scope, record))
            continue
        if scope is None or record.body is None:
            continue  # outside a page, or a resolved tombstone with no body
        scene.append((scope, record))

    page, page_box, page_info = _page_box(page_layout)
    for record in records:
        body = record.body or {}
        if (body.get("docType") == "SCH_PAGE" and str(body.get("uuid") or "") not in ("", page)
                and record.type == "DOCHEAD"):
            raise PageImportError(
                f"{source}: more than one SCH_PAGE ({page!r} and {body.get('uuid')!r}); "
                "import_page takes one page, not a project slice"
            )

    unsupported: list[dict[str, Any]] = []
    source_lines: list[dict[str, Any]] = []
    allocator_metadata: list[dict[str, Any]] = []
    profiles: dict[str, SymbolProfile] = {}
    cache: dict[str, tuple[dict[str, SymbolProfile], dict[str, str]]] = {}
    native_profiles: dict[tuple[str, str], SymbolProfile] = {}

    def unit_profile(symbol_uuid: str, unit: str | None):
        if not symbol_uuid or symbol_uuid not in details:
            raise PageImportError(f"symbol {symbol_uuid!r} has no parsed symbol document")
        if symbol_uuid not in cache:
            detail = details[symbol_uuid]
            got, refusals = unit_profiles_from_parsed_symbol(
                detail, source=f"pageimport:{symbol_uuid}")
            if not got and not getattr(detail, "units", None):
                try:
                    whole = from_parsed_symbol(detail, source=f"pageimport:{symbol_uuid}")
                    got, refusals = {"": whole}, {}
                except Exception as exc:
                    refusals = {"": str(exc)}
            cache[symbol_uuid] = (got, refusals)
        got, refusals = cache[symbol_uuid]
        picked = None
        if unit is not None and unit in got:
            picked = got[unit]
        elif "" in got:
            picked = got[""]
        elif unit is None and len(got) == 1:
            picked = next(iter(got.values()))
        if picked is None:
            why = refusals.get(str(unit)) if unit is not None else None
            if not why:
                why = "; ".join(sorted(set(refusals.values()))) or "unit not declared"
            raise PageImportError(
                f"symbol {symbol_uuid} unit {unit!r}: no usable unit profile ({why})"
            )
        ref = _profile_ref(symbol_uuid, picked.unit)
        if ref not in profiles:
            profiles[ref] = replace(picked, symbol_ref=ref)
        if unit is not None and picked.unit:
            native_profiles[(symbol_uuid, picked.unit)] = picked
        return ref, profiles[ref]

    # ---- page instances and their native unit/profile binding
    owner_components: dict[str, Any] = {}
    owner_devices: dict[str, str | None] = {}

    layout = LayoutPlan(route=ROUTE_REFERENCE_REPLAY)
    instances_side: list[dict[str, Any]] = []
    layout_part_index: dict[str, int] = {}
    for placed in page_layout.parts:
        ref = placed.designator
        candidates = [
            item for item in model.symbol_placements.get(ref, [])
            if item.page == page
        ]
        if len(candidates) != 1:
            raise PageImportError(
                f"instance {ref!r} on page {page}: expected one symbol placement for "
                f"this single-page LayoutPlan, found {len(candidates)} "
                "(multi-unit/duplicate placements are not silently merged)"
            )
        placement = candidates[0]
        if not placement.symbol_uuid or placement.symbol_uuid != placed.symbol_uuid:
            raise PageImportError(
                f"instance {ref!r}: page symbol {placed.symbol_uuid!r} does not match "
                f"model placement symbol {placement.symbol_uuid!r}"
            )
        if float(placement.rotation) != float(placed.rotation) or bool(placement.mirror) != bool(placed.mirror):
            raise PageImportError(
                f"instance {ref!r}: page pose ({placed.rotation}, {placed.mirror}) "
                f"disagrees with model placement ({placement.rotation}, {placement.mirror})"
            )
        if float(placed.rotation) % 90:
            raise PageImportError(
                f"instance {ref!r}: rotation {placed.rotation!r} is not a cardinal pose"
            )
        profile_ref, profile = unit_profile(placement.symbol_uuid, placement.part_id)
        component = model.components.get(ref)
        if component is None:
            raise PageImportError(f"instance {ref!r}: no component in the parsed model")
        if not placement.record_id:
            raise PageImportError(f"instance {ref!r}: placement has no source record id")
        visible_name = any(
            item.parent == placement.record_id and item.key == "Name"
            and item.value_visible is True for item in placed_attrs
        )
        layout.parts.append(LayoutPart(
            part_id=placement.record_id,
            reference=ref,
            symbol_ref=profile_ref,
            symbol_hash=profile.geometry_hash(),
            x=float(placed.x), y=float(placed.y),
            rotation=float(placed.rotation), mirror=bool(placed.mirror),
            value_visible=visible_name,
        ))
        layout_part_index[placement.record_id] = len(layout.parts) - 1
        owner_components[placement.record_id] = component
        owner_devices[placement.record_id] = str(component.props.get("device_name") or "") or None
        instances_side.append({
            "page": page, "recordId": placement.record_id, "reference": ref,
            "partId": placement.part_id, "symbolUuid": placement.symbol_uuid,
            "unitCount": profile.unit_count or placement.unit_count,
            "source": placement.source,
            "profileRef": profile_ref, "symbolHash": profile.geometry_hash(),
            "x": float(placed.x), "y": float(placed.y),
            "rotation": float(placed.rotation), "mirror": bool(placed.mirror),
            "partIdInPlan": placement.record_id,
        })

    # ---- bind the existing draft conversion to this page's layout identities
    by_designator: dict[str, LayoutPart] = {}
    for item in layout.parts:
        if item.reference in by_designator:
            raise PageImportError(
                f"CircuitSpec binding: designator {item.reference!r} names more than one "
                f"layout part ({by_designator[item.reference].part_id!r} and {item.part_id!r})"
            )
        by_designator[item.reference] = item

    placements_by_designator = {
        ref: model.symbol_placements.get(ref, []) for ref in model.components
    }
    unit_bound = bool(model.components) and all(
        len(rows) == 1
        and (rows[0].symbol_uuid, rows[0].part_id) in native_profiles
        for rows in placements_by_designator.values()
    )
    try:
        if unit_bound:
            source_spec, _ = circuit_spec_from_design_model(
                model, unit_profiles=dict(native_profiles))
        else:
            source_spec, _ = circuit_spec_from_design_model(model)
    except Exception as exc:
        raise PageImportError(f"{source}: CircuitSpec conversion refused: {exc}") from exc

    source_parts = {part.id: part for part in source_spec.parts}
    missing_layout = sorted(set(source_parts) - set(by_designator))
    missing_spec = sorted(set(by_designator) - set(source_parts))
    if missing_layout or missing_spec:
        raise PageImportError(
            "CircuitSpec binding: designators do not match layout parts one-to-one; "
            f"no layout part for {missing_layout}; layout parts absent from CircuitSpec "
            f"{missing_spec}"
        )

    def layout_member(member: str) -> str:
        candidates = [ref for ref in source_parts if member.startswith(f"{ref}.")]
        if len(candidates) != 1:
            raise PageImportError(
                f"CircuitSpec binding: member {member!r} names {len(candidates)} "
                "part designator(s) on this page"
            )
        ref = candidates[0]
        pin = member[len(ref) + 1:]
        if not pin:
            raise PageImportError(
                f"CircuitSpec binding: member {member!r} has no pin after its designator"
            )
        return f"{by_designator[ref].part_id}.{pin}"

    bound_parts = [
        replace(part, id=by_designator[part.id].part_id,
                symbol_ref=by_designator[part.id].symbol_ref)
        for part in source_spec.parts
    ]
    bound_nets = []
    for net in source_spec.nets:
        member_provenance: dict[str, str] = {}
        for member, provenance in net.member_provenance.items():
            mapped = layout_member(member)
            if mapped in member_provenance:
                raise PageImportError(
                    f"CircuitSpec binding: member mapping collision at {mapped!r}")
            member_provenance[mapped] = provenance
        bound_nets.append(replace(
            net,
            members=[layout_member(member) for member in net.members],
            member_provenance=member_provenance,
        ))
    if source_spec.nc or source_spec.open_interfaces or source_spec.windings:
        raise PageImportError(
            "CircuitSpec binding: source spec carries NC/open-interface/winding identities "
            "that this layout-record mapping does not define"
        )
    circuit = replace(source_spec, parts=bound_parts, nets=bound_nets)
    presentation = PresentationSpec()
    circuit_sha = circuit.sha256()
    presentation_sha = presentation.sha256()
    layout.source = LayoutSource(
        circuit_sha256=circuit_sha, presentation_sha256=presentation_sha)
    layout.target = LayoutTarget(page_uuid="", snapshot_sha256=source_sha)

    # ---- pins: every pin of every imported part must equal model.pin_wires
    try:
        pin_points = layoutgeometry.pin_points(layout, profiles)
    except Exception as exc:
        raise PageImportError(f"cannot project the imported pin tips: {exc}") from exc
    model_pins = (model.pin_wires or {}).get("pins", {}) if isinstance(model.pin_wires, dict) else {}
    part_refs = {part.reference for part in layout.parts}
    pin_rows: list[dict[str, Any]] = []
    max_delta = 0.0
    for ref in sorted(part_refs):
        got = pin_points.get(ref, {})
        expected_numbers = {
            str(number): entry for (r, number), entry in model_pins.items()
            if str(r) == ref and entry and str(entry[0]) == page
        }
        missing = sorted(set(got) - set(expected_numbers))
        extra = sorted(set(expected_numbers) - set(got))
        if missing or extra:
            raise PageImportError(
                f"instance {ref!r}: pin set disagrees with model.pin_wires; "
                f"missing in model={missing}, extra in model={extra}"
            )
        for number in sorted(got):
            x, y = got[number]
            entry = expected_numbers[number]
            mx, my = float(entry[1]), float(entry[2])
            delta = max(abs(x - mx), abs(y - my))
            if delta > PIN_TOLERANCE:
                raise PageImportError(
                    f"instance {ref!r} pin {number!r}: projected tip ({x}, {y}) "
                    f"differs from model.pin_wires ({mx}, {my}) by {delta}"
                )
            max_delta = max(max_delta, delta)
            pin_rows.append({
                "reference": ref, "number": number, "page": page,
                "x": x, "y": y, "modelX": mx, "modelY": my, "delta": delta,
            })
    pin_rows.sort(key=lambda row: (row["reference"], row["number"]))

    # ---- flags: power symbols have no mirror field in LayoutPlan, so mirror is disclosed
    flags_side: list[dict[str, Any]] = []
    for flag in page_layout.flags:
        profile_ref, profile = unit_profile(flag.symbol_uuid, None)
        supported_flag = not flag.mirror and float(flag.rotation) % 90 == 0
        entry = {
            "page": page, "recordId": flag.record_id, "net": flag.net,
            "kind": flag.kind, "symbolUuid": flag.symbol_uuid,
            "profileRef": profile_ref, "symbolHash": profile.geometry_hash(),
            "x": float(flag.x), "y": float(flag.y),
            "rotation": float(flag.rotation), "mirror": bool(flag.mirror),
            "supported": supported_flag,
        }
        flags_side.append(entry)
        owner_devices[flag.record_id] = str(details[flag.symbol_uuid].title or "") or None
        if not supported_flag:
            unsupported.append(_unsupported(
                "mirrored-or-noncardinal-flag",
                "LayoutPowerSymbol cannot state mirror or a non-cardinal rotation",
                page=page, recordId=flag.record_id, net=flag.net,
                rotation=float(flag.rotation), mirror=bool(flag.mirror),
                symbolUuid=flag.symbol_uuid,
            ))
            continue
        layout.power_symbols.append(LayoutPowerSymbol(
            symbol_ref=profile_ref, symbol_hash=profile.geometry_hash(),
            net=flag.net, x=float(flag.x), y=float(flag.y),
            rotation=float(flag.rotation),
        ))

    # ---- wires: name a group only when every entry of model.wire_nets is equal
    named_net: dict[tuple[str, str], str] = {}
    for key, names in (model.wire_nets or {}).items():
        if not isinstance(names, tuple):
            unsupported.append(_unsupported(
                "wire-nets-not-tuple", "model.wire_nets entry is not a tuple",
                page=key[0] if key else "", group=key[1] if key and len(key) > 1 else "",
            ))
            continue
        named_net[key] = names[0] if names and names[0] and all(n == names[0] for n in names) else ""

    evidence_by_group = {(item.page, item.group): item for item in page_layout.wire_evidence}
    # PageLayout owns WIRE head/adjacent LINE alias resolution. Its only
    # headless evidence entries are NET attributes without a carrier.
    wire_groups = {key for key, trace in evidence_by_group.items() if trace.state != "orphan-label"}
    wire_groups_side: list[dict[str, Any]] = []
    for evidence in page_layout.wire_evidence:
        key = (evidence.page, evidence.group)
        names = named_net.get(key)
        if names is None:
            unsupported.append(_unsupported(
                "wire-nets-missing", "no model.wire_nets tuple for this wire group",
                page=evidence.page, group=evidence.group,
            ))
        if names is not None and len((model.wire_nets or {}).get(key, ())) != len(evidence.segments):
            unsupported.append(_unsupported(
                "wire-nets-count-mismatch",
                "model.wire_nets tuple length differs from the source segment count",
                page=evidence.page, group=evidence.group,
                tupleLength=len((model.wire_nets or {}).get(key, ())),
                segmentCount=len(evidence.segments),
            ))
        for point in evidence.zero_points:
            unsupported.append(_unsupported(
                "zero-length-wire", "zero-length source wire anchor is kept only in the sidecar",
                page=evidence.page, group=evidence.group,
                start=list(point), end=list(point),
            ))
        if evidence.state not in ("single", "split"):
            unsupported.append(_unsupported(
                "wire-state", f"wire group state {evidence.state!r} cannot be a LayoutSegment",
                page=evidence.page, group=evidence.group, state=evidence.state,
                segments=[[list(a), list(b)] for a, b in evidence.segments],
                labels=[[value, list(point) if point is not None else None]
                        for value, point in evidence.labels],
            ))
        raw_edges = sorted(
            (tuple(sorted((tuple(a), tuple(b)))) for a, b in evidence.segments if a != b)
        )
        run_edges: list[tuple[Any, Any]] = []
        for run in page_layout.wires:
            if (run.page, run.group) == key:
                raw_runs = [
                    (tuple(run.points[i]), tuple(run.points[i + 1]))
                    for i in range(len(run.points) - 1)
                    if run.points[i] != run.points[i + 1]
                ]
                run_edges.extend(tuple(sorted((tuple(a), tuple(b)))) for a, b in raw_runs)
        if sorted(run_edges) != raw_edges:
            unsupported.append(_unsupported(
                "wire-edge-mismatch",
                "chained run edges do not equal the source LINE edges",
                page=evidence.page, group=evidence.group, state=evidence.state,
                sourceEdges=len(raw_edges), runEdges=len(run_edges),
            ))
        wire_groups_side.append({
            "page": evidence.page, "group": evidence.group, "state": evidence.state,
            "rawNetTuple": list((model.wire_nets or {}).get(key, ())),
            "net": names or "", "runs": len([1 for r in page_layout.wires
                                                if (r.page, r.group) == key]),
            "segments": [[list(a), list(b)] for a, b in evidence.segments],
            "zeroPoints": [list(p) for p in evidence.zero_points],
            "anchors": [[value, list(point) if point is not None else None]
                        for value, point in evidence.labels],
            "layoutSegments": [],
        })
    wire_groups_by_key = {(row["page"], row["group"]): row for row in wire_groups_side}

    for run in page_layout.wires:
        names = named_net.get((run.page, run.group))
        if names and len((model.wire_nets or {}).get((run.page, run.group), ())) != len(
                evidence_by_group[(run.page, run.group)].segments):
            raise PageImportError(
                f"wire group {run.group!r}: model.wire_nets tuple does not cover every segment"
            )
        net = names or ""
        if len(run.points) < 2:
            raise PageImportError(f"wire group {run.group!r}: a run has fewer than two points")
        layout.segments.append(LayoutSegment(
            net=net, points=[(float(x), float(y)) for x, y in run.points],
        ))
        row = wire_groups_by_key.get((run.page, run.group))
        if row is not None:
            row["layoutSegments"].append(len(layout.segments) - 1)

    # ---- explicit T junctions: degree >= 3 at source vertices, per same net/group.
    # A same-named wire elsewhere on the page shares the net, not this vertex:
    # only groups with an edge incident on the vertex contribute to its `groups`.
    junction_buckets: dict[tuple[Any, ...], dict[str, Any]] = {}
    for evidence in page_layout.wire_evidence:
        key = (evidence.page, evidence.group)
        net = named_net.get(key) or ""
        bucket_key = ("net", evidence.page, net) if net else (
            "group", evidence.page, evidence.group)
        bucket = junction_buckets.setdefault(
            bucket_key, {"net": net, "points": {}})
        for a, b in evidence.segments:
            if a == b:
                continue
            for raw_point in (a, b):
                point = (round(float(raw_point[0]), 2), round(float(raw_point[1]), 2))
                degree, groups = bucket["points"].setdefault(point, [0, set()])
                bucket["points"][point] = [degree + 1, groups | {evidence.group}]
    junction_rows: dict[tuple[tuple[Any, ...], tuple[float, float]], dict[str, Any]] = {}
    for bucket_key, bucket in junction_buckets.items():
        for point, (count, groups) in bucket["points"].items():
            if count < 3:
                continue
            junction_rows[(bucket_key, point)] = {
                "net": bucket["net"], "x": point[0], "y": point[1],
                "degree": count, "groups": sorted(groups),
            }
    for row in junction_rows.values():
        layout.junctions.append(LayoutJunction(net=row["net"], x=row["x"], y=row["y"]))

    # ---- placed component ATTR: all rows retained, with box basis for each drawn row
    owners = {(pg, str(r.id)) for pg, r in scene if r.type == "COMPONENT" and r.id}
    raw_placed = []
    raw_attrs = []
    for pg, record in scene:
        if pg != page or record.type != "ATTR" or not record.body:
            continue
        body = record.body
        raw_attrs.append({
            "recordId": record.id, "page": page, "parent": body.get("parentId"),
            "key": body.get("key"), "value": body.get("value"),
            "x": body.get("x"), "y": body.get("y"),
            "rotation": body.get("rotation"), "fontSize": body.get("fontSize"),
            "align": body.get("align"), "valueVisible": body.get("valueVisible"),
        })
        if body.get("x") is not None and (page, str(body.get("parentId") or "")) in owners:
            raw_placed.append(record)
    if len(raw_placed) != len(placed_attrs):
        raise PageImportError(
            "placed ATTR pairing: raw source rows and parsed placed attributes "
            f"differ ({len(raw_placed)} != {len(placed_attrs)}); no recordId fallback"
        )
    paired_records: list[Any] = []
    for raw_record, attr in zip(raw_placed, placed_attrs):
        raw_body = raw_record.body or {}
        if (not raw_record.id
                or str(raw_body.get("parentId") or "") != str(attr.parent)
                or str(raw_body.get("key")) != str(attr.key)
                or raw_body.get("value") != attr.value):
            raise PageImportError(
                "placed ATTR pairing: raw source record "
                f"{raw_record.id!r} does not match parsed {attr.parent!r}/{attr.key!r}"
            )
        paired_records.append(raw_record)
    attrs_side: list[dict[str, Any]] = []
    for index, attr in enumerate(placed_attrs):
        component = owner_components.get(attr.parent)
        device_name = owner_devices.get(attr.parent)
        resolved, basis = _resolved_attr(attr, component, device_name)
        box = None
        svg = None
        failure = None
        text_kind = "reference" if attr.key == "Designator" else (
            "value" if attr.key == "Name" else "attribute")
        if attr.value_visible is True:
            if resolved is None:
                failure = basis
            else:
                try:
                    box, svg = _text_box(
                        resolved, (float(attr.x), float(attr.y)),
                        align=attr.align or "LEFT_BOTTOM", rotation=attr.rotation,
                        mirror=False, font_size=attr.font_size, role="attribute",
                    )
                    layout.texts.append(LayoutText(
                        kind=text_kind, text=str(resolved), bbox=box,
                        part_id=(
                            layout.parts[layout_part_index[attr.parent]].part_id
                            if attr.parent in layout_part_index else ""
                        ),
                        x=float(attr.x), y=float(attr.y), rotation=float(attr.rotation or 0),
                    ))
                except Exception as exc:
                    failure = f"text not representable: {exc}"
                    unsupported.append(_unsupported(
                        "attribute-text",
                        failure, page=attr.page, parent=attr.parent, key=attr.key,
                        rawValue=attr.value, x=attr.x, y=attr.y,
                    ))
        record = paired_records[index]
        entry = {
            "index": index,
            "recordId": record.id,
            "page": attr.page, "parent": attr.parent, "reference": (
                layout.parts[layout_part_index[attr.parent]].reference
                if attr.parent in layout_part_index else ""
            ),
            "key": attr.key, "rawValue": attr.value, "resolvedValue": resolved,
            "resolutionBasis": basis, "valueVisible": attr.value_visible,
            "x": attr.x, "y": attr.y, "rotation": attr.rotation,
            "fontSize": attr.font_size, "align": attr.align,
            "textBox": list(box) if box is not None else None,
            "textBoxBasis": {
                "ruler": "svgpreview._source_text",
                "role": "attribute", "mirror": False,
                "turns": int(svgpreview._quarter_turn(attr.rotation or 0)),
                "align": attr.align or "LEFT_BOTTOM",
                "fontSize": attr.font_size, "anchorCanvas": [attr.x, attr.y],
                "svgText": svg,
            } if box is not None else None,
            "reason": failure or (
                "source row is not visible (valueVisible is not True)"
                if attr.value_visible is not True else basis
            ),
        }
        attrs_side.append(entry)

    # ---- NET labels: read the page's own ATTR rows, not parser defaults.  The
    # source records carry the id, visibility, font size and alignment needed to
    # reproduce the host text box without moving the electrical anchor.
    labels_side: list[dict[str, Any]] = []
    empty_net_attrs: list[dict[str, Any]] = []
    net_rows = [item for item in scene
                if item[0] == page and item[1].type == "ATTR"
                and item[1].body and item[1].body.get("key") == "NET"]
    for index, (pg, record) in enumerate(net_rows):
        body = record.body
        group = str(body.get("parentId") or "")
        raw_value = body.get("value")
        value = str(raw_value or "").strip()
        has_anchor = body.get("x") is not None and body.get("y") is not None
        if not value:
            reason = None
            if raw_value != "":
                reason = "NET value is not the empty string"
            elif not has_anchor:
                reason = "empty NET row lacks an electrical anchor (x and y are both required)"
            else:
                try:
                    anchor_x = round(_finite_number(body["x"], f"NET {record.id} x"), 2)
                    anchor_y = round(
                        -_finite_number(body["y"], f"NET {record.id} y"), 2)
                except PageImportError as exc:
                    reason = f"empty NET row has an invalid electrical anchor: {exc}"
                else:
                    key = (page, group)
                    evidence = evidence_by_group.get(key)
                    source_names = {
                        str(name).strip()
                        for name, _point in (evidence.labels if evidence is not None else ())
                        if str(name).strip()
                    }
                    raw_model_net = (model.wire_nets or {}).get(key)
                    model_name = named_net.get(key) or ""
                    if key not in wire_groups:
                        reason = "empty NET group has no WIRE head"
                    elif (evidence is None or evidence.state not in ("single", "split")
                          or not any(tuple(a) != tuple(b) for a, b in evidence.segments)):
                        reason = "empty NET group is not a nonempty valid wire group"
                    elif len(source_names) > 1:
                        reason = "wire group carries conflicting nonempty net names"
                    elif (not model_name or not isinstance(raw_model_net, tuple)
                          or not raw_model_net
                          or any(str(name).strip() != model_name for name in raw_model_net)):
                        reason = (
                            "model does not give one single nonempty net name "
                            "for the empty NET wire group"
                        )
                    else:
                        empty_net_attrs.append({
                            "page": page, "recordId": record.id, "group": group,
                            "value": raw_value,
                            "sourceAnchor": [body.get("x"), body.get("y")],
                            "anchor": [anchor_x, anchor_y],
                            "rotation": float(body.get("rotation") or 0),
                            "valueVisible": body.get("valueVisible") is not False,
                        })
                        continue
            unsupported.append(_unsupported(
                "net-label-incomplete", reason, page=page, group=group,
                recordId=record.id, value=raw_value,
                anchor=[body.get("x"), body.get("y")] if has_anchor else None,
            ))
            continue
        if not has_anchor:
            unsupported.append(_unsupported(
                "net-label-incomplete",
                "NET row lacks an electrical anchor; kept in sidecar only",
                page=page, group=group, recordId=record.id, value=raw_value,
                anchor=None,
            ))
            continue
        x = round(float(body["x"]), 2)
        y = round(-float(body["y"]), 2)
        rotation = float(body.get("rotation") or 0)
        visible = body.get("valueVisible") is not False
        align = body.get("align") or "CENTER_BOTTOM"
        font_size = body.get("fontSize")
        unresolved = value.startswith("={") and value.endswith("}")
        box = None
        failure = None
        svg = None
        if unresolved:
            failure = "unresolved visible non-empty NET placeholder"
            unsupported.append(_unsupported(
                "net-label-placeholder", failure, page=page, recordId=record.id,
                group=group, value=raw_value, x=body.get("x"), y=body.get("y"),
                valueVisible=visible,
            ))
        else:
            try:
                box, svg = _text_box(
                    value, (x, y), align=align, rotation=rotation, mirror=False,
                    font_size=font_size, role="net",
                )
            except Exception as exc:
                failure = f"net text not representable: {exc}"
                unsupported.append(_unsupported(
                    "net-label-text", failure, page=page, recordId=record.id,
                    group=group, net=value, x=body.get("x"), y=body.get("y"),
                    rotation=rotation, fontSize=font_size, align=align,
                ))
        layout_index = None
        if box is not None:
            layout.labels.append(LayoutLabel(
                net=value, text=value, bbox=box, x=x, y=y, rotation=rotation,
                text_mode=TEXT_MODE_NATIVE if visible else TEXT_MODE_NATIVE_HIDDEN,
            ))
            layout_index = len(layout.labels) - 1
        labels_side.append({
            "index": index, "recordId": record.id, "page": page, "group": group,
            "net": value, "rawValue": raw_value, "x": x, "y": y,
            "sourceAnchor": [body.get("x"), body.get("y")],
            "rotation": rotation, "valueVisible": visible,
            "textMode": TEXT_MODE_NATIVE if visible else TEXT_MODE_NATIVE_HIDDEN,
            "layoutIndex": layout_index,
            "bbox": list(box) if box is not None else None,
            "textBoxBasis": {
                "ruler": "svgpreview._source_text", "role": "net", "mirror": False,
                "turns": int(svgpreview._quarter_turn(rotation)),
                "align": align, "fontSize": font_size,
                "anchorCanvas": [x, y], "svgText": svg,
            } if box is not None else None,
            "reason": failure or (
                "hidden NET kept electrically" if not visible else "anchored non-empty NET row"
            ),
        })

    for glyph in page_layout.source_glyphs:
        unsupported.append(_unsupported(
            "source-glyph", "source artwork glyph has no LayoutPlan primitive",
            page=glyph.page, recordId=glyph.record_id, symbolUuid=glyph.symbol_uuid,
            x=glyph.x, y=glyph.y, rotation=glyph.rotation, mirror=glyph.mirror,
        ))

    # ---- page records the plan cannot carry (headless LINE = not a wire)
    known_page_records = {"DOCHEAD", "META", "CANVAS", "COMPONENT", "ATTR", "WIRE", "LINE"}
    for pg, record in scene:
        if pg != page:
            continue
        body = record.body or {}
        if record.type == "ELE_PLACEHOLDER":
            allocator_body = _allocator_metadata_body(body)
            if allocator_body is not None:
                allocator_metadata.append({
                    "page": page, "recordId": record.id,
                    "type": record.type, **allocator_body,
                    "body": dict(body),
                })
                continue
        if record.type == "LINE" and body:
            group = str(body.get("lineGroup") or "")
            sx, sy = body.get("startX"), body.get("startY")
            ex, ey = body.get("endX"), body.get("endY")
            source_lines.append({
                "page": page, "recordId": record.id, "group": group,
                "start": [sx, sy], "end": [ex, ey],
                "canvasStart": [sx, -sy] if isinstance(sx, (int, float))
                and isinstance(sy, (int, float)) and not isinstance(sy, bool) else None,
                "canvasEnd": [ex, -ey] if isinstance(ex, (int, float))
                and isinstance(ey, (int, float)) and not isinstance(ey, bool) else None,
            })
            if (page, group) not in wire_groups:
                unsupported.append(_unsupported(
                    "headless-line",
                    "page LINE has no WIRE head; not an electrical wire and not connected by this import",
                    page=page, recordId=record.id, lineGroup=group,
                    start=[sx, sy], end=[ex, ey],
                    canvasStart=[sx, -sy] if isinstance(sy, (int, float)) else None,
                    canvasEnd=[ex, -ey] if isinstance(ey, (int, float)) else None,
                ))
            continue
        if record.type not in known_page_records:
            unsupported.append(_unsupported(
                "page-primitive", f"page {record.type} primitive is not representable in LayoutPlan",
                page=page, recordId=record.id, primitive=record.type, body=body,
            ))

    layout.notes.append(
        "pageimport: zero-offset source read; canvas coordinates preserved; "
        f"{len(unsupported)} unsupported item(s) listed in sidecar"
    )
    layout.notes.append(
        "pageimport: LayoutSource binds the actual draft CircuitSpec and empty "
        "PresentationSpec SHA-256 values; the original page archive SHA is kept in "
        "target.snapshotSha256 and sidecar.sourceSha256"
    )

    # ---- final bundle: hash everything, then reread the source hash before returning
    try:
        after_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    except OSError as exc:
        raise PageImportError(f"{source}: cannot be reread ({exc})") from exc
    if after_sha != source_sha:
        raise PageImportError(f"{source}: source changed while it was being imported")

    sidecar: dict[str, Any] = {
        "schema": SIDECAR_SCHEMA,
        "sourceSha256": source_sha,
        "pageUuid": page,
        "pageBox": list(page_box),
        "page": page_info,
        "layoutSourceBinding": {
            "circuitSha256": circuit_sha,
            "presentationSha256": presentation_sha,
            "meaning": "sha256 of the imported draft CircuitSpec (layout record ids, "
                       "model nets) and the empty PresentationSpec; target.snapshotSha256 "
                       "and sidecar.sourceSha256 retain the original page archive digest",
        },
        "instances": instances_side,
        "profiles": [
            {
                "ref": ref, "symbolUuid": profile.symbol_ref.split("#", 1)[0],
                "unit": profile.unit, "unitCount": profile.unit_count,
                "symbolHash": profile.geometry_hash(), "source": profile.source,
                "unitSource": profile.unit_source,
                "pins": [pin.number for pin in profile.pins],
            }
            for ref, profile in sorted(profiles.items())
        ],
        "wireGroups": wire_groups_side,
        "junctions": [
            {"net": row["net"], "x": row["x"], "y": row["y"],
             "degree": row["degree"], "groups": row["groups"]}
            for row in sorted(junction_rows.values(),
                              key=lambda item: (item["net"], item["x"], item["y"]))
        ],
        "labels": labels_side,
        "emptyNetAttrs": empty_net_attrs,
        "lines": source_lines,
        "allocatorMetadata": allocator_metadata,
        "flags": flags_side,
        "attrs": attrs_side,
        "rawAttrs": raw_attrs,
        "pinValidation": {
            "count": len(pin_rows), "tolerance": PIN_TOLERANCE,
            "maxDelta": max_delta, "pins": pin_rows,
        },
        "unsupported": unsupported,
        "layoutGeometrySha256": layout.geometry_sha256(),
        "layoutDocumentSha256": _sha(layout.to_jsonable()),
    }
    sidecar["bundleSha256"] = _bundle_digest(layout, sidecar)

    if strict and unsupported:
        raise UnsupportedPageError(
            f"{source}: {len(unsupported)} unsupported item(s): "
            + ", ".join(sorted({item["kind"] for item in unsupported})),
            unsupported,
        )
    return PageImport(layout=layout, profiles=profiles, page_box=page_box, sidecar=sidecar,
                      circuit=circuit, presentation=presentation)


def verify_page_import(
    path: str | Path,
    layout: LayoutPlan | Mapping[str, Any],
    sidecar: Mapping[str, Any],
    *,
    strict: bool = False,
) -> PageImport:
    """Re-read ``path`` and prove the supplied serialized layout + sidecar are exactly it.

    All hash or source mismatches are :class:`PageImportError`; nothing is repaired
    or rewritten.  The returned value is the freshly rebuilt :class:`PageImport`.
    """
    if isinstance(layout, LayoutPlan):
        loaded = layout
    else:
        if not isinstance(layout, Mapping):
            raise PageImportError(
                "layout must be a LayoutPlan object or a complete JSON object document")
        try:
            raw_canonical = _canonical(layout)
        except (TypeError, ValueError) as exc:
            raise PageImportError(
                f"layout document is not strict finite canonical JSON: {exc}") from exc
        try:
            loaded = LayoutPlan.from_dict(layout)
        except Exception as exc:
            raise PageImportError(
                f"layout document is not a readable LayoutPlan document: {exc}") from exc
        loaded_document = loaded.to_jsonable()
        loaded_canonical = _canonical(loaded_document)
        if raw_canonical != loaded_canonical:
            raw_keys = set(layout)
            loaded_keys = set(loaded_document)
            missing = sorted(str(key) for key in loaded_keys - raw_keys)
            extra = sorted(str(key) for key in raw_keys - loaded_keys)
            changed = sorted(
                str(key) for key in raw_keys & loaded_keys
                if _canonical(layout[key]) != _canonical(loaded_document[key])
            )
            raise PageImportError(
                "layout document canonical mismatch: "
                f"missing fields={missing}, extra fields={extra}, "
                f"changed value/type fields={changed}; a complete reread document is required"
            )
    if not isinstance(sidecar, Mapping):
        raise PageImportError("sidecar must be an object")
    if sidecar.get("schema") != SIDECAR_SCHEMA:
        raise PageImportError(
            f"sidecar.schema is {sidecar.get('schema')!r}, expected {SIDECAR_SCHEMA!r}")
    if sidecar.get("bundleSha256") != _bundle_digest(loaded, sidecar):
        raise PageImportError("sidecar bundleSha256 does not bind the supplied layout and sidecar")
    if sidecar.get("layoutGeometrySha256") != loaded.geometry_sha256():
        raise PageImportError("sidecar layoutGeometrySha256 does not match the supplied layout")
    if sidecar.get("layoutDocumentSha256") != _sha(loaded.to_jsonable()):
        raise PageImportError("sidecar layoutDocumentSha256 does not match the supplied layout")

    expected = import_page(path, strict=strict)
    if sidecar.get("sourceSha256") != expected.sidecar["sourceSha256"]:
        raise PageImportError(
            "sidecar sourceSha256 does not match the source reread from the supplied path"
        )
    if loaded.to_jsonable() != expected.layout.to_jsonable():
        raise PageImportError("supplied layout differs from the layout rebuilt from the same-hash source")
    if dict(sidecar) != expected.sidecar:
        raise PageImportError("supplied sidecar differs from the sidecar rebuilt from the same-hash source")
    return expected
