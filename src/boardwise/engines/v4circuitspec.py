"""DesignModel -> CircuitSpec, with incompleteness kept visible.

The parser already proved the model; this adapter only changes its shape. It does
not infer NCs, open interfaces, electrical classes, voltages or page hierarchy.
Those remain open questions or are enriched later from V4 flag evidence.
"""
from __future__ import annotations

from typing import Any, Mapping

from ..core.circuitspec import CircuitSpec, SpecNet, SpecPart
from ..core.model import BoardModel, DesignModel, SymbolPlacement
from ..core.symbolprofile import SymbolProfile


def _pin_key(pin: tuple[str, str]) -> tuple[str, int | str]:
    designator, number = pin
    try:
        return designator, 0, int(number)
    except (TypeError, ValueError):
        return designator, 1, str(number)


def _pin_mismatch(placed: SymbolPlacement, profile: SymbolProfile) -> str:
    if not placed.pins:
        return "no native pin definition"
    actual = {pin.number: pin for pin in profile.pins}
    if len(actual) != len(profile.pins) or actual.keys() != {p[0] for p in placed.pins}:
        return "pin number set differs or contains duplicates"
    if len({pin.tip for pin in profile.pins}) != len(actual):
        return "shared pin tip"
    for number, name, tip in placed.pins:
        if actual[number].name != name:
            return f"pin {number} name differs"
        if actual[number].tip != tip:
            return f"pin {number} local tip differs"
    return ""


def _placement_evidence(placed: SymbolPlacement) -> dict[str, Any]:
    return {
        "symbolUuid": placed.symbol_uuid, "source": placed.source,
        "pageUuid": placed.page, "partId": placed.part_id, "recordId": placed.record_id,
        "pinNumbers": [number for number, _, _ in placed.pins],
        "rotation": placed.rotation, "mirror": placed.mirror,
    }


_UNIT_SOURCE_PREFIX = "parsed-unit:"


def _canonical_unit_source(symbol_uuid: str, part_id: str) -> str:
    return f"{_UNIT_SOURCE_PREFIX}{symbol_uuid}:{part_id}"


def _unit_profile_refusal(
    placed: SymbolPlacement, profile: SymbolProfile | None,
) -> str:
    """Why this placement cannot use this unit profile; "" means it can."""
    if not placed.symbol_uuid:
        return "no native symbol reference"
    if not placed.part_id:
        return "no native unit identity on placement"
    if profile is None:
        return "missing unit profile"
    if profile.unit != placed.part_id:
        return f"profile unit differs: {profile.unit or 'whole symbol'}"
    if profile.symbol_ref != placed.symbol_uuid:
        return f"profile reference differs: {profile.symbol_ref}"
    expected = _canonical_unit_source(placed.symbol_uuid, placed.part_id)
    if profile.unit_source != expected:
        return f"profile unit source differs: {profile.unit_source or 'missing'}"
    if profile.source.startswith((_UNIT_SOURCE_PREFIX, 'parsed-symbol:')) and profile.source != expected:
        return f"profile source differs: {profile.source}"
    if profile.unit_count != placed.unit_count:
        return 'profile unit count differs from placement'
    if not profile.primitive_count or sum(profile.primitive_kinds.values()) != profile.primitive_count:
        return 'incomplete primitive evidence'
    mismatch = _pin_mismatch(placed, profile)
    if mismatch:
        return mismatch
    if profile.body is None:
        return "missing symbol body"
    if not profile.allows(placed.rotation, placed.mirror):
        return "placement pose not allowed by profile"
    return ""


def native_unit_bindings(
    model: BoardModel, unit_profiles: Mapping[tuple[str, str], SymbolProfile],
) -> dict[str, dict[str, Any]]:
    """Per-placement evidence against unit-specific native profiles (P1b).

    Every placement is judged on its own ``(symbolUuid, partId)`` and its own
    pins/body/pose.  A unit may independently succeed while the whole board
    still cannot be represented: a designator with several placements keeps
    ``wholeBoardBindable=False`` and a refusal, and no placement is dropped or
    merged into another unit's geometry.
    """
    result: dict[str, dict[str, Any]] = {}
    for ref in sorted(model.components):
        occurrences = model.symbol_placements.get(ref, [])
        rows: list[dict[str, Any]] = []
        for placed in occurrences:
            profile = unit_profiles.get((placed.symbol_uuid, placed.part_id))
            refusal = _unit_profile_refusal(placed, profile)
            rows.append({
                **_placement_evidence(placed),
                "unit": placed.part_id,
                "unitCount": placed.unit_count,
                "profileSource": profile.source if profile else "",
                "unitSource": profile.unit_source if profile else "",
                "primitiveCount": profile.primitive_count if profile else 0,
                "primitiveKinds": dict(profile.primitive_kinds) if profile else {},
                "poseSource": profile.pose_source if profile else "",
                "poseCalibrated": False,
                "pinMatch": not refusal,
                "refusal": refusal,
            })
        unit_all_bound = bool(rows) and all(not row["refusal"] for row in rows)
        if not rows:
            result[ref] = {
                "placements": [], "unitCount": 0, "pinMatch": False,
                "poseCalibrated": False, "unitAllBound": False,
                "wholeBoardBindable": False, "refusal": "no schematic placement",
            }
            continue
        if len(rows) == 1:
            row = rows[0]
            result[ref] = {
                **row,
                "placements": rows,
                "unitCount": 1,
                "unitAllBound": unit_all_bound,
                "wholeBoardBindable": unit_all_bound,
                "refusal": row["refusal"],
            }
            continue
        failed = [f"{row['partId']}: {row['refusal']}" for row in rows if row["refusal"]]
        refusal = "multiple placements require separate unit bindings"
        if failed:
            refusal += "; unit refusals: " + "; ".join(failed)
        result[ref] = {
            "placements": rows,
            "unitCount": len(rows),
            "pinMatch": unit_all_bound,
            "poseCalibrated": False,
            "unitAllBound": unit_all_bound,
            "wholeBoardBindable": False,
            "refusal": refusal,
        }
    return result


def native_symbol_bindings(
    model: BoardModel, profiles: Mapping[str, SymbolProfile],
    *, unit_profiles: Mapping[tuple[str, str], SymbolProfile] | None = None,
) -> dict[str, dict[str, Any]]:
    """Audit the whole board even when one refusal prevents CircuitSpec export.

    Matching a profile to a drawing does not calibrate its legal host poses.
    Never substitute a catalogue match for a missing native definition.
    """
    result: dict[str, dict[str, Any]] = {}
    unit_rows = (
        native_unit_bindings(model, unit_profiles) if unit_profiles is not None else {}
    )
    for ref, component in sorted(model.components.items()):
        occurrences = model.symbol_placements.get(ref, [])
        if len(occurrences) != 1:
            row = {
                "refusal": ("multiple placements require separate unit bindings" if occurrences
                            else "no schematic placement"),
                "placements": [_placement_evidence(p) for p in occurrences],
                "pinMatch": False, "poseCalibrated": False,
            }
            if unit_profiles is not None:
                evidence = unit_rows.get(ref, {})
                row["unitBindings"] = evidence.get("placements", [])
                row["unitAllBound"] = bool(evidence.get("unitAllBound"))
            result[ref] = row
            continue
        placed = occurrences[0]
        uuid = placed.symbol_uuid
        # A requested unit view is strict: a missing/refused unit must not
        # fall through to a whole-symbol envelope from a different projection.
        if unit_profiles is not None:
            profile = unit_profiles.get((uuid, placed.part_id))
        else:
            profile = profiles.get(uuid) if uuid else None
        row = result[ref] = {
            **_placement_evidence(placed),
            "deviceSymbolUuid": component.props.get("library_symbol_uuid", ""),
            "profileSource": profile.source if profile else "",
            "poseSource": profile.pose_source if profile else "",
            "poseCalibrated": False, "pinMatch": False, "refusal": "",
        }
        if unit_profiles is not None:
            row["unit"] = placed.part_id
            row["unitSource"] = profile.unit_source if profile else ""
        if not uuid:
            row["refusal"] = "no native symbol reference"
        elif unit_profiles is not None or (profile is not None and profile.unit):
            row["refusal"] = (unit_rows[ref]['refusal'] if unit_profiles is not None
                              else _unit_profile_refusal(placed, profile))
            if not row["refusal"] and sorted(
                (p.number, p.name) for p in component.pins
            ) != sorted((number, name) for number, name, _ in placed.pins):
                row["refusal"] = "model pin identity differs from placement"
            if not row["refusal"]:
                row["pinMatch"] = True
        elif placed.unit_count > 1:
            row["refusal"] = "multi-unit symbol requires a unit-specific profile"
        elif profile is None:
            row["refusal"] = "missing native profile"
        elif profile.symbol_ref != uuid:
            row["refusal"] = f"profile reference differs: {profile.symbol_ref}"
        elif profile.source.startswith("parsed-symbol:") and profile.source != f"parsed-symbol:{uuid}":
            row["refusal"] = f"profile source differs: {profile.source}"
        elif mismatch := _pin_mismatch(placed, profile):
            row["refusal"] = mismatch
        elif sorted((p.number, p.name) for p in component.pins) != sorted(
            (number, name) for number, name, _ in placed.pins
        ):
            row["refusal"] = "model pin identity differs from placement"
        else:
            row["pinMatch"] = True
            if profile.body is None:
                row["refusal"] = "missing symbol body"
            elif not profile.allows(placed.rotation, placed.mirror):
                row["refusal"] = "placement pose not allowed by profile"
    return result


def circuit_spec_from_design_model(
    model: DesignModel,
    profiles: Any = None,
    *, unit_profiles: Any = None,
) -> tuple[CircuitSpec, dict[str, Any]]:
    """Convert one complete model, refusing any lossy/invalid representation.

    With no book, keep the historical unbound DEVICE draft. A book binds a
    schematic by its native records. Only models without schematic placement
    evidence use the legacy external-library, unique-LCSC path.
    """
    repeated = sorted(set(model.duplicate_designators) | set(model.cross_page_designators))
    cross_board = sorted(getattr(model, "cross_board_designators", ()))
    if repeated:
        raise ValueError(
            "the model has repeated designators, so a CircuitSpec cannot name "
            "one placement without dropping another: " + ", ".join(repeated)
        )
    if not model.components:
        raise ValueError("the model has no components; an empty circuit is not a CircuitSpec")

    bindings = {}
    by_lcsc: dict[str, list[str]] = {}
    if ((profiles is not None or unit_profiles is not None)
            and isinstance(model, BoardModel) and model.symbol_placements):
        bindings = native_symbol_bindings(
            model, profiles or {}, unit_profiles=unit_profiles,
        )
        refused = [f"{ref}: {row['refusal']} ({row.get('symbolUuid') or 'no single symbol'})"
                   for ref, row in bindings.items() if row["refusal"]]
        if refused:
            raise ValueError("native symbol binding refused: " + "; ".join(refused))
    elif unit_profiles is not None:
        raise ValueError('unit profiles require native schematic placements')
    elif profiles is not None:
        for symbol_ref in profiles:
            _prefix, separator, number = symbol_ref.rpartition("-C")
            if separator and number.isdigit():
                by_lcsc.setdefault(f"C{number}", []).append(symbol_ref)

    parts: list[SpecPart] = []
    missing_refs: list[str] = []
    for designator in sorted(model.components):
        component = model.components[designator]
        symbol_ref = str(component.props.get("device_uuid") or "")
        if bindings:
            symbol_ref = bindings[designator]["symbolUuid"]
        elif profiles is not None:
            candidates = sorted(by_lcsc.get(component.lcsc_part, []))
            if len(candidates) > 1:
                raise ValueError(
                    f"ambiguous measured profile/LCSC binding for {designator} "
                    f"({component.lcsc_part}): " + ", ".join(candidates)
                )
            symbol_ref = candidates[0] if candidates else ""
        if not symbol_ref:
            missing_refs.append(designator)
        parts.append(SpecPart(
            id=designator,
            symbol_ref=symbol_ref,
            value=component.value,
            mpn=component.mpn,
            lcsc=component.lcsc_part,
            provenance="",
        ))
    if missing_refs:
        reason = (
            "component(s) have no measured profile/LCSC binding for SpecPart.symbolRef: "
            if profiles is not None else
            "component(s) have no device_uuid for SpecPart.symbolRef: "
        )
        raise ValueError(reason + ", ".join(missing_refs))

    nets: list[SpecNet] = []
    for name in sorted(model.nets):
        net = model.nets[name]
        nets.append(SpecNet(
            id=name,
            members=[f"{designator}.{number}" for designator, number in sorted(
                net.pins, key=_pin_key,
            )],
            provenance="",
            scope="",
        ))

    single_member = sorted(name for name, net in model.nets.items() if len(net.pins) == 1)
    questions: list[dict[str, str]] = [{
        "kind": "nc-status-unproven",
        "detail": (
            "DesignModel does not carry a deliberate-NC decision; nc=[] only means "
            "no NC declaration was inferred, not that every unmentioned pin is connected."
        ),
    }]
    if single_member:
        questions.append({
            "kind": "open-interface-unproven",
            "detail": (
                "Single-member net(s) " + ", ".join(single_member)
                + " may be open interfaces, stubs, or truncated evidence; no "
                "SpecOpenInterface was invented."
            ),
        })
    if cross_board:
        questions.append({
            "kind": "cross-board-designator-shared",
            "detail": (
                "Designator(s) also used on another board were kept as board-local "
                "facts, not merged or treated as a within-board duplicate: "
                + ", ".join(cross_board)
            ),
        })
    unproven = []
    for name in sorted(model.unproven_nets):
        reason, detail = model.unproven_reason(name)
        unproven.append({
            "net": name,
            "pages": list(model.unproven_nets[name]),
            "reason": reason,
            "detail": detail,
        })
    return CircuitSpec(parts=parts, nets=nets), {
        **({"symbolBindings": bindings} if bindings else {}),
        "singleMemberNets": single_member,
        "openQuestions": questions,
        "unprovenNets": unproven,
        "crossBoardDesignators": cross_board,
    }
