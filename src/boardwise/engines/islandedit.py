"""Offline island edits: an agent's decided split, applied to the document.

The page compiler's job is the **initial placement and its checks**; deciding
*which part belongs to which island* is the agent's.  When the agent has made
that decision, this module performs the two data operations that carry it out,
and nothing else:

* :func:`isolate_part` — move one part out of its island into a **new** island
  of the same group;
* :func:`attach_part` — move one part into **another existing** island of the
  same group.

Both return a **new** :class:`~boardwise.core.presentationspec.PresentationSpec`
and never mutate the input: they copy the document, move the part in the island
list, drop the part's now-stale ``mainPaths[].attachments`` entries, and hand the
result to the readings this build already has — ``core.islands``' structure pass
and, when a circuit is supplied, ``core.archipelago.validate_archipelago``.  The
module owns no second model: there is no placer, router, netlist or coordinate
in it, no ``LayoutPlan`` is produced, no canvas is written, and the circuit is
never edited.

**What it refuses, by name.**  Both operations refuse a part the document does
not declare, a part two islands claim, a part whose source island is the group's
``core`` (that is not a satellite), a part that is some island's ``owner`` (the
dependent islands would lose the picture they hang off, and re-pointing them is
a separate decision), and a part in a declared ``seriesBranches`` arm (splitting
the arm across islands would silently break the chain the document states — the
arm is named, never deleted).  ``attach_part`` also refuses a target that does
not exist, the source island itself, and a target in another group.  A source
island left with no parts is deleted: an island with no parts is a caption, and
this build's structure pass would refuse it.

**The circuit argument is optional and is the honest part of the contract.**
``validate_archipelago(circuit, presentation)`` needs the circuit, while both
edits are stated over the presentation alone; so a caller **that holds the
circuit must pass it** (``circuit=``) and the full electric reading runs —
satellites share a net with their owner, rail kinds hold no signal.  Without it
only the structure half can run (the same ``validate_archipelago_structure``
call ``validate_archipelago`` itself makes first), and a relation that needs the
netlist is *not claimed* by this module.

Why this is not a solver: ``isolate_part`` takes the owner and the role from the
caller; it does not search for a legal owner, re-derive islands from the
netlist, or repair a partition that is already wrong.  ``docs/draw-agent-assets.md``
is the inventory this module belongs to, and the agent/compiler split is
`docs/p5-agent-decision.md`'s ruling.
"""

from __future__ import annotations

import copy
from typing import Iterable, Sequence

from ..core.archipelago import validate_archipelago
from ..core.circuitspec import CircuitSpec
from ..core.islands import (
    IMPLICIT_ISLAND_ID,
    ISLAND_ROLES,
    LayoutIsland,
    validate_archipelago_structure,
)
from ..core.presentationspec import PresentationSpec

__all__ = ["IslandEditError", "attach_part", "isolate_part"]

#: The kind of the island :func:`isolate_part` creates.  A part an engineer
#: singles out is an ordinary functional satellite of its group — it is not a
#: rail island (``decoupling`` / ``bulk`` hold a supply and refuse signal nets)
#: and it is not the group's ``core`` (that one already exists).  The kind is not
#: a parameter because the signature states the part's ``role``, and inventing a
#: second degree of freedom here would be this module deciding more than the
#: agent asked it to.
_NEW_ISLAND_KIND = "functional"


class IslandEditError(ValueError):
    """An island edit this build will not make, named by island and part.

    A ``ValueError`` like every refusal in the document layer, so a caller's
    ``except ValueError`` still works; the class exists so the message can be
    read as one refusal rather than as a parser failure.
    """


# --------------------------------------------------------------- public API


def isolate_part(
    presentation: PresentationSpec,
    part_id: str,
    island_id: str,
    *,
    owner: str,
    role: str,
    name: str = "",
    circuit: CircuitSpec | None = None,
) -> PresentationSpec:
    """Move ``part_id`` out of its island into a new island ``island_id``.

    ``owner`` and ``role`` are required: the new island's owner is the core part
    its picture hangs off, and the role is the closed-vocabulary word for what
    the island is (``primary`` / ``secondary`` / ``feedback`` / ``bridge`` /
    ``control``).  ``name`` is the human label and may stay empty.

    The new island is a child of the source island's **group**, and its owner
    must be a part of that group's ``core`` island.  When ``circuit`` is given,
    the moved part must also share at least one net with that owner — the same
    relation ``validate_archipelago`` asks of every non-core island, asked here
    first so the refusal names this island and this part.

    Returns a new spec; the input object and the input file are untouched.  The
    moved part's stale ``mainPaths[].attachments`` entries are removed (the host
    relation belonged to the old island); no other field of those paths changes,
    and no attachment is ever invented.
    """
    islands = _declared_islands(presentation)
    _require_text(part_id, "part_id")
    _require_text(island_id, "island_id")
    _require_text(owner, "owner")
    if island_id == IMPLICIT_ISLAND_ID:
        raise IslandEditError(
            f"island id {island_id!r} is the id of the implicit island a spec "
            "states by saying nothing — a new island takes an id of its own"
        )
    if role not in ISLAND_ROLES:
        raise IslandEditError(
            f"role {role!r} is not one this build knows ({', '.join(ISLAND_ROLES)}) "
            f"— island {island_id!r} would promise a meaning nobody can honour"
        )
    existing = {island.id for island in islands}
    if island_id in existing:
        raise IslandEditError(
            f"island {island_id!r} already exists — isolate_part makes a new "
            f"island, and the document's islands are {', '.join(sorted(existing))}"
        )

    source = _source_island(islands, part_id)
    _refuse_core_source(source, part_id)
    _refuse_owner_dependency(islands, part_id)
    _refuse_series_branch(presentation, part_id)

    group = source.group
    core = _core_island(islands, group)
    if owner not in core.parts:
        _refuse_owner_outside_core(presentation, owner, group, core)
    if circuit is not None and not _shares_net(circuit, part_id, owner):
        raise IslandEditError(
            f"island {island_id!r} owner {owner} shares no net with the moved "
            f"part {part_id} — a child island hangs off its owner, and a picture "
            "attached to nothing is not part of that group's drawing (§2.3)"
        )

    new_islands = [copy.deepcopy(island) for island in islands]
    kept = _island_in(new_islands, source.id)
    kept.parts.remove(part_id)
    if not kept.parts:
        new_islands.remove(kept)
    new_islands.append(
        LayoutIsland(
            id=island_id,
            parts=[part_id],
            role=role,
            name=name,
            group=group,
            owner=owner,
            kind=_NEW_ISLAND_KIND,
        )
    )
    return _finish(presentation, new_islands, part_id, circuit)


def attach_part(
    presentation: PresentationSpec,
    part_id: str,
    target_island_id: str,
    *,
    circuit: CircuitSpec | None = None,
) -> PresentationSpec:
    """Move ``part_id`` into the existing island ``target_island_id``.

    The target must be a declared island of the **same group**, and must not be
    the part's own island.  Its ``owner`` is not changed: attaching moves one
    part's body into an existing picture, it does not re-hang that picture.
    The source island is deleted when the move leaves it empty.

    The moved part's stale ``mainPaths[].attachments`` entries are removed for
    the same reason as in :func:`isolate_part`.  When ``circuit`` is given, the
    result must pass ``validate_archipelago``; a non-core target must share a net
    with its owner, and that refusal names this part and this island before the
    general pass runs.
    """
    islands = _declared_islands(presentation)
    _require_text(part_id, "part_id")
    _require_text(target_island_id, "target_island_id")

    source = _source_island(islands, part_id)
    _refuse_core_source(source, part_id)
    _refuse_owner_dependency(islands, part_id)
    _refuse_series_branch(presentation, part_id)

    target = next(
        (island for island in islands if island.id == target_island_id), None
    )
    if target is None:
        raise IslandEditError(
            f"island {target_island_id!r} does not exist — attach_part moves a "
            f"part into a declared island, and this document declares "
            f"{', '.join(sorted(island.id for island in islands))}"
        )
    if target.id == source.id:
        raise IslandEditError(
            f"part {part_id} is already in island {source.id!r} — attaching it "
            "there is not a move, and the document would be rewritten for nothing"
        )
    if target.group != source.group:
        raise IslandEditError(
            f"cross-group attach refused: part {part_id} is in group "
            f"{source.group!r} and island {target.id!r} is in group "
            f"{target.group!r} — an island is a partition of its own group, and "
            "a part from outside it is a statement about another drawing"
        )
    if (
        circuit is not None
        and target.kind != "core"
        and not _shares_net(circuit, part_id, target.owner)
    ):
        raise IslandEditError(
            f"island {target.id!r} owner {target.owner} shares no net with the "
            f"moved part {part_id} — a child island hangs off its owner, and a "
            "picture attached to nothing is not part of that group's drawing (§2.3)"
        )

    new_islands = [copy.deepcopy(island) for island in islands]
    kept = _island_in(new_islands, source.id)
    kept.parts.remove(part_id)
    moved_to = _island_in(new_islands, target.id)
    moved_to.parts.append(part_id)
    if not kept.parts:
        new_islands.remove(kept)
    return _finish(presentation, new_islands, part_id, circuit)


# ----------------------------------------------------------------- checks


def _declared_islands(presentation: PresentationSpec) -> Sequence[LayoutIsland]:
    """The document's declared islands, or a refusal that says why not."""
    if presentation.islands is None:
        raise IslandEditError(
            "the presentation declares no islands — isolate/attach edit a "
            "declared archipelago partition, and a legacy spec's single implicit "
            "island has no group, owner or kind to edit"
        )
    if not presentation.is_archipelago:
        raise IslandEditError(
            "the presentation's islands are not an archipelago (no entry states "
            "group/owner/kind) — isolate/attach need the group and owner each "
            "island hangs off, and inventing them would be this module deciding "
            "the partition"
        )
    return list(presentation.islands)


def _source_island(
    islands: Sequence[LayoutIsland], part_id: str
) -> LayoutIsland:
    """The one island holding ``part_id``; unknown and duplicate are refused."""
    holders = [island for island in islands if part_id in island.parts]
    if not holders:
        raise IslandEditError(
            f"part {part_id!r} is in no declared island — the edit moves a part "
            "the document places, and an id no island names has nothing to move"
        )
    if len(holders) > 1:
        raise IslandEditError(
            f"part {part_id!r} is in more than one island "
            f"({', '.join(island.id for island in holders)}) — every part sits in "
            "exactly one island, and two answers about where it goes is a "
            "question the layout cannot ask back"
        )
    return holders[0]


def _island_in(islands: Sequence[LayoutIsland], island_id: str) -> LayoutIsland:
    found = next((island for island in islands if island.id == island_id), None)
    if found is None:  # pragma: no cover - the caller looked it up a moment ago
        raise IslandEditError(f"island {island_id!r} is not in the rebuilt list")
    return found


def _refuse_core_source(source: LayoutIsland, part_id: str) -> None:
    if source.kind == "core":
        raise IslandEditError(
            f"part {part_id} is in core island {source.id!r} — the core island "
            "is what its group is arranged around, so a part there is not a "
            "satellite and moving it is a new partition, not an island edit"
        )


def _refuse_owner_dependency(
    islands: Sequence[LayoutIsland], part_id: str
) -> None:
    owned = [island.id for island in islands if island.owner == part_id]
    if owned:
        raise IslandEditError(
            f"part {part_id} is the owner of island(s) {', '.join(sorted(owned))} "
            "— those islands hang their picture off it, so moving it would leave "
            "them owned by a part in another island; re-point them explicitly "
            "first, and this module will not choose an owner for you"
        )


def _refuse_series_branch(
    presentation: PresentationSpec, part_id: str
) -> None:
    """A part in a stated two-part arm is refused, and the arms are named.

    Splitting one arm across two islands would turn the chain the document
    states (``from — parts[0] — middle — parts[1] — to``) into two drawings with
    the middle net crossing between them.  Deleting the arm would be this module
    rewriting the electrical intent; so the edit stops and names the arms.
    """
    arms = [
        branch.id or f"parts[{branch.parts[0]},{branch.parts[1]}]"
        for branch in presentation.series_branches
        if part_id in branch.parts
    ]
    if arms:
        raise IslandEditError(
            f"part {part_id} is in series branch(es) {', '.join(arms)} — a series "
            "arm is one chain, and moving one of its two parts to another island "
            "would split the chain across two drawings; delete or re-state the "
            "arm explicitly first (this module never drops it silently)"
        )


def _core_island(
    islands: Sequence[LayoutIsland], group: str
) -> LayoutIsland:
    cores = [
        island
        for island in islands
        if island.group == group and island.kind == "core"
    ]
    if len(cores) != 1:
        raise IslandEditError(
            f"group {group!r} declares {len(cores)} core island(s) "
            f"({', '.join(island.id for island in cores) or 'none'}) — a group is "
            "arranged around exactly one core island, and an edit cannot choose "
            "which one that is"
        )
    return cores[0]


def _refuse_owner_outside_core(
    presentation: PresentationSpec,
    owner: str,
    group: str,
    core: LayoutIsland,
) -> None:
    """An owner outside this group's core island is refused, cross-group named."""
    for island in presentation.effective_islands():
        if island.kind == "core" and island.id != core.id and owner in island.parts:
            raise IslandEditError(
                f"cross-group owner refused: {owner} is the core part of group "
                f"{island.group!r}, not of group {group!r} (whose core island is "
                f"{core.id!r} holding {', '.join(core.parts)}) — a new island is "
                "a child of its own group and hangs off that group's core part"
            )
    raise IslandEditError(
        f"owner {owner} is not in core island {core.id!r} of group {group!r} "
        f"(it holds {', '.join(core.parts)}) — a satellite's owner is the core "
        "part its connection picture hangs off, and an owner outside that island "
        "names a picture that does not exist (§2.3)"
    )


def _shares_net(circuit: CircuitSpec, part_id: str, owner: str) -> bool:
    """Do this part and this owner sit on one net? (read from the circuit)"""
    nets = _nets_of(circuit, (part_id, owner))
    return bool(nets.get(part_id, set()) & nets.get(owner, set()))


def _nets_of(
    circuit: CircuitSpec, part_ids: Iterable[str]
) -> dict[str, set[str]]:
    """``part id → net ids`` for the parts asked about, from the circuit alone."""
    wanted = set(part_ids)
    out: dict[str, set[str]] = {part_id: set() for part_id in wanted}
    for net in circuit.nets:
        for member in net.members:
            part_id = member.split(".", 1)[0]
            if part_id in wanted:
                out[part_id].add(net.id)
    return out


# --------------------------------------------------------------- finishing


def _finish(
    presentation: PresentationSpec,
    islands: Sequence[LayoutIsland],
    part_id: str,
    circuit: CircuitSpec | None,
) -> PresentationSpec:
    """Build the new spec, clear the stale attachments, then run the readings.

    The copy is made here so every refusal above costs the input nothing; the
    structure pass runs on the rebuilt islands even without a circuit (it is the
    first half of ``validate_archipelago``), and the full pass runs when the
    caller supplied the circuit.  Errors are the existing ones — ``IslandError``
    / ``ArchipelagoError`` — and both are ``ValueError``s that name the island
    and, where the relation is a part's, the part.
    """
    result = copy.deepcopy(presentation)
    result.islands = list(islands)
    _clear_attachments(result, part_id)
    validate_archipelago_structure(result.modules, result.islands)
    if circuit is not None:
        validate_archipelago(circuit, result)
    return result


def _clear_attachments(presentation: PresentationSpec, part_id: str) -> None:
    """Drop this part's host attachments: its host island is no longer its own.

    Only ``mainPaths[].attachments`` entries naming the part are removed; every
    other field of every path (id, chain, note) and every other path object stays
    as it was, and no attachment is created.
    """
    for path in presentation.main_paths:
        path.attachments = [
            attachment
            for attachment in path.attachments
            if attachment.part != part_id
        ]


def _require_text(value: str, where: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise IslandEditError(
            f"{where} must be a non-empty string, got {value!r} — an island edit "
            "names the part and the island it acts on"
        )
