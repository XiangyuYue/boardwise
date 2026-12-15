"""Fill dependence of two terminals on a single net.

``return_evidence`` is the versioned supplement to a resolved net-path query.
It restricts the measurement to physically confirmed copper, quarantines
uncertain barrels, and repeats a positive measurement without any vias.
``query_return`` is the original Q2a comparator for caller-selected geometry.
It does not validate the physical stack or the via declarations itself.

The question is narrow and deliberately two-sided:

* **without the pour result** — ``start`` and ``end`` are measured on tracks,
  vias and pads only: every ``POURED`` result is removed and every declared
  region shape (``POUR`` / ``FILL`` / ``POLY``) is excluded;
* **with the pour result** — the same board plus this net's usable ``POURED``
  pieces (``kind == "poured"``, known copper layer and finite, nondegenerate rings).

Both views are built from a :func:`dataclasses.replace` copy whose ``nets``
index is rebuilt by :func:`boardwise.core.geometry.index_by_net`; the caller's
board is never modified. Connectivity is read through
:func:`boardwise.core.measure.pour_connectivity`, and the answer is decided by
**the two named terminals being in one island** in each view — never by a total
island count (a net may have extra isolated copper on purpose).

State:

==================  =====================================================
``independent``     same island with the results removed
``fill_dependent``  different islands without, same island only after the
                    ``POURED`` results are added
``not_proven``      everything else (including invalid endpoints); this is
                    **not** an open-circuit verdict
==================  =====================================================

Why declared regions are excluded from both views: a ``POUR`` record is the
designer's intent, not the copper the pour engine produced. Admitting it would
let the generic geometry join the terminals without a real result — the exact
false positive this query exists to keep separate from the CLI's conclusion.

Endpoint rules (a query that cannot be located is never answered with
connectivity):

* ``start`` / ``end`` must be different names, must be exactly one track, via
  or pad of ``net``, and must be measured by both views. Pad names use
  :func:`boardwise.core.measure._pad_key` (designator + pin), because a pad
  template id repeats across placements.
* A name that also names a pour element of the same net is refused
  (``endpoint_id_conflict``): island membership is by element id, so a pour
  carrying the endpoint's id makes the two records unaddressable. Two
  ``POURED`` pieces sharing one id with **each other** are legal (a split
  result), and the returned island member lists expose both pieces.
* A name owned only by another net is ``endpoint_other_net``; a name that is
  nowhere is ``endpoint_unknown``; a pour-only name is
  ``endpoint_not_measured``. A pad reference must be unique across the board. Track and via IDs
  are scoped to the requested net.

This module judges **fill dependence of the named terminals only**. It does not
judge return-path quality, current capacity, or open-circuit status; a
``not_proven`` answer says the two terminals were not proven to share one
measured island, not that the board is open.
"""

from __future__ import annotations

from dataclasses import replace
from math import isfinite

from .geometry import BoardGeometry, PourShape, ViaGeometry, index_by_net
from .measure import (
    PourConnectivity,
    _pad_key,
    _signed_area,
    pour_connectivity,
    via_layers,
)
from .netpath import (
    NetPathResult,
    _pad_finite,
    _pad_supported,
    _track_degenerate,
    _track_usable,
    _via_usable,
)

__all__ = ["query_return", "return_evidence"]

#: Stable reason codes (part of the returned contract).
REASON_JOINED_WITHOUT_RESULTS = "joined_without_poured_results"
REASON_JOINED_ONLY_BY_RESULTS = "joined_only_by_poured_results"
REASON_NO_POURED_RESULTS = "no_poured_results"
REASON_RESULTS_DO_NOT_JOIN = "poured_results_do_not_join"
REASON_ENDPOINTS_IDENTICAL = "endpoints_identical"
REASON_ENDPOINT_UNKNOWN = "endpoint_unknown"
REASON_ENDPOINT_OTHER_NET = "endpoint_other_net"
REASON_ENDPOINT_AMBIGUOUS = "endpoint_ambiguous"
REASON_ENDPOINT_ID_CONFLICT = "endpoint_id_conflict"
REASON_ENDPOINT_NOT_MEASURED = "endpoint_not_measured"


def _usable_poured_result(pour: PourShape, copper: set[int]) -> bool:
    """Reject a collapsed outline or an unreadable void before testing contact."""
    if (pour.kind != "poured" or type(pour.layer_id) is not int
            or pour.layer_id not in copper or len(pour.points) < 3 or not pour.rings):
        return False
    for ring in pour.rings:
        area = _signed_area(ring)
        if not isfinite(area) or area == 0:
            return False
    return True


def _terminal_members(
    board: BoardGeometry, net: str
) -> dict[str, list[tuple[str, object]]]:
    """Map element id -> the one track / via / pad records carrying it.

    Only terminals are collected. Pours are deliberately absent: they are not
    measured by the without-fill view, and their ids are checked separately for
    collisions with a terminal name. A pad's id is the designator + pin pair
    (:func:`_pad_key`), never the repeating footprint template id.
    """
    members: dict[str, list[tuple[str, object]]] = {}

    def add(ident: str, kind: str, element: object) -> None:
        if ident:
            members.setdefault(ident, []).append((kind, element))

    for track in board.tracks:
        if track.net == net:
            add(track.id, "track", track)
    for via in board.vias:
        if via.net == net:
            add(via.id, "via", via)
    for pad in board.pads:
        if pad.net == net:
            add(_pad_key(pad), "pad", pad)
    return members


def _nets_owning(board: BoardGeometry, ident: str) -> set[str]:
    """Every net that carries an element named ``ident`` (any element kind)."""
    owners: set[str] = set()
    for track in board.tracks:
        if track.id == ident and track.net:
            owners.add(track.net)
    for via in board.vias:
        if via.id == ident and via.net:
            owners.add(via.net)
    for pad in board.pads:
        if _pad_key(pad) == ident and pad.net:
            owners.add(pad.net)
    for pour in board.pours:
        if pour.id == ident and pour.net:
            owners.add(pour.net)
    return owners


def _resolve_endpoint(
    board: BoardGeometry,
    net: str,
    members: dict[str, list[tuple[str, object]]],
    pour_ids: set[str],
    ident: str,
) -> tuple[tuple[str, object] | None, str | None]:
    """Locate one endpoint name inside ``net``, or say why it cannot be used."""
    hits = members.get(ident, [])
    if len(hits) > 1 or sum(_pad_key(p) == ident for p in board.pads) > 1:
        return None, REASON_ENDPOINT_AMBIGUOUS
    if ident in pour_ids:
        # A pour record carries this name. If a terminal also does, island
        # membership is unaddressable; if only the pour does, it is not one of
        # the measured terminals. Both are refusals, for different reasons.
        return (
            None,
            REASON_ENDPOINT_ID_CONFLICT if hits else REASON_ENDPOINT_NOT_MEASURED,
        )
    if len(hits) == 1:
        return hits[0], None
    if _nets_owning(board, ident) - {net}:
        return None, REASON_ENDPOINT_OTHER_NET
    return None, REASON_ENDPOINT_UNKNOWN


def _view(board: BoardGeometry, pours: list[PourShape]) -> BoardGeometry:
    """Replace both representations, since the measurement reads the net index."""
    nets = index_by_net(board.pads, board.tracks, board.vias, pours, board.arcs)
    return replace(board, pours=pours, nets=nets)


def _locate(connectivity: PourConnectivity, ident: str) -> int | None:
    """The island holding ``ident``, or ``None`` when it is not measured once."""
    hits = [
        island
        for island in connectivity.islands
        if ident in island.element_ids
    ]
    return hits[0].island_id if len(hits) == 1 else None


def _describe_view(
    connectivity: PourConnectivity, start: str, end: str
) -> dict:
    """A view as locatable evidence: per-island members plus the two lookups."""
    start_island = _locate(connectivity, start)
    end_island = _locate(connectivity, end)
    return {
        "same_island": (
            start_island is not None and start_island == end_island
        ),
        "islands": [
            {
                "island_id": island.island_id,
                "element_ids": list(island.element_ids),
                "layer_ids": list(island.layer_ids),
            }
            for island in connectivity.islands
        ],
        "island_count": connectivity.island_count,
        "start_island_id": start_island,
        "end_island_id": end_island,
    }


def _finish(
    out: dict,
    state: str,
    reason: str,
    *,
    invalid_endpoint: str | None = None,
    with_fill: dict | None = None,
    without_fill: dict | None = None,
) -> dict:
    out["state"] = state
    out["reason"] = reason
    out["invalid_endpoint"] = invalid_endpoint
    out["with_fill"] = with_fill
    out["without_fill"] = without_fill
    return out


def query_return(
    board: BoardGeometry, net: str, start: str, end: str
) -> dict:
    """Does ``start`` reach ``end`` on ``net`` only because of ``POURED`` copper?

    See the module docstring for the state table, the two views, the endpoint
    rules and the boundary (no return-quality / open-circuit judgement). The
    returned dict always carries ``state``, ``reason``, ``net``, ``start``,
    ``end``, ``regions`` (declared ``POUR`` records of the net), ``results``
    (usable ``POURED`` pieces of the net), ``with_fill`` and ``without_fill``;
    the two views are ``None`` exactly when an endpoint is invalid.
    """
    declared = [
        pour for pour in board.pours if pour.net == net and pour.kind == "pour"
    ]
    copper = {layer.layer_id for layer in board.copper_layers()}
    pieces = [p for p in board.pours if p.net == net and _usable_poured_result(p, copper)]
    out: dict = {
        "net": net,
        "start": start,
        "end": end,
        "regions": len(declared),
        "results": len(pieces),
        "evidence": {
            "start_member": None,
            "end_member": None,
            "declared_pour_ids": [pour.id for pour in declared],
            "poured_piece_ids": [pour.id for pour in pieces],
        },
    }

    if start == end:
        return _finish(out, "not_proven", REASON_ENDPOINTS_IDENTICAL)

    members = _terminal_members(board, net)
    pour_ids = {pour.id for pour in board.pours if pour.net == net}

    for side, ident in (("start", start), ("end", end)):
        member, reason = _resolve_endpoint(board, net, members, pour_ids, ident)
        if reason is not None:
            return _finish(out, "not_proven", reason, invalid_endpoint=side)
        out["evidence"][f"{side}_member"] = {"id": ident, "kind": member[0]}

    views = {}
    for name, selected in (("without_fill", []), ("with_fill", pieces)):
        view = _describe_view(pour_connectivity(_view(board, selected), net), start, end)
        for side in ("start", "end"):
            if view[f"{side}_island_id"] is None:
                return _finish(out, "not_proven", REASON_ENDPOINT_NOT_MEASURED,
                               invalid_endpoint=side)
        views[name] = view

    if views["without_fill"]["same_island"]:
        return _finish(out, "independent", REASON_JOINED_WITHOUT_RESULTS, **views)
    if pieces and views["with_fill"]["same_island"]:
        return _finish(out, "fill_dependent", REASON_JOINED_ONLY_BY_RESULTS, **views)
    reason = REASON_RESULTS_DO_NOT_JOIN if pieces else REASON_NO_POURED_RESULTS
    return _finish(out, "not_proven", reason, **views)


def _physical_layers(board: BoardGeometry) -> list[int]:
    """Require a unique, ordered pair of faces. Never fall back to editor layers."""
    copper = {layer.layer_id: layer.layer_type for layer in board.copper_layers()}
    rows = [row for row in board.stackup if row.layer_id in copper]
    if (len(rows) < 2
            or any(type(r.z_index) is not int or type(r.layer_id) is not int for r in rows)
            or len({r.z_index for r in rows}) != len(rows)
            or len({r.layer_id for r in rows}) != len(rows)):
        return []
    layers = [row.layer_id for row in sorted(rows, key=lambda r: r.z_index)]
    if (copper[layers[0]] != 'TOP' or copper[layers[-1]] != 'BOTTOM'
            or any(copper[i] in ('TOP', 'BOTTOM') for i in layers[1:-1])):
        return []
    return layers


def _via_reason(via: ViaGeometry, physical: list[int], contacts: set[str]) -> str | None:
    if not physical:
        return 'unconfirmed_stackup'
    if via.via_type != 'THROUGH':
        return 'unconfirmed_via_type'
    if not _via_usable(via) or via.hole_diameter <= 0:
        return 'invalid_via_geometry'
    # The clearance primitive conservatively retains a rejected exclusion. That
    # extra copper cannot be a witness for reachability in this query.
    excluded = via.unused_inner_layers
    if not isinstance(excluded, list) or any(
        type(entry) is not int or entry not in physical[1:-1] for entry in excluded
    ):
        return 'via_unused_layer_invalid'
    # The path contract deliberately withholds direct pad-to-via edges. The
    # island primitive cannot suppress a single edge, so omit the whole via.
    if via.id in contacts:
        return 'pad_via_contact'
    return None


def _trusted_geometry(board: BoardGeometry, net: str, result: NetPathResult, out: dict) -> BoardGeometry:
    """Select only measurable records. Preserve rejected records as gaps."""
    physical = out['physicalLayers']
    allowed = set(physical)
    contacts = {i['via'] for i in result.unknown if i['code'] == 'pad_via_contact'}
    pads, tracks, vias, pours = [], [], [], []
    gaps = out['gaps']
    for via in board.vias:
        if via.net != net:
            continue
        reason = _via_reason(via, physical, contacts)
        span = set() if reason else set(via_layers(board, via))
        raw = via.unused_inner_layers
        excluded = [i if type(i) is int else repr(i) for i in raw] if isinstance(raw, list) else []
        out['vias'].append(dict(id=via.id, layers=[i for i in physical if i in span],
                                excluded=excluded, reason=reason))
        if reason:
            gaps.append(dict(code=reason, id=via.id))
        else:
            vias.append(via)
    for pad in board.pads:
        if pad.net != net:
            continue
        layers = pad.effective_layer_ids
        if (layers and all(type(i) is int and i in allowed for i in layers)
                and _pad_finite(pad) and _pad_supported(pad) and pad.width > 0 and pad.height > 0
                and (len(layers) == 1 or (pad.plated and (pad.hole_diameter or 0) > 0))):
            pads.append(pad)
        else:
            gaps.append(dict(code='unconfirmed_pad', id=_pad_key(pad)))
    for track in board.tracks:
        if track.net != net:
            continue
        if (type(track.layer_id) is int and track.layer_id in allowed and track.straight
                and _track_usable(track) and not _track_degenerate(track)):
            tracks.append(track)
        else:
            gaps.append(dict(code='unconfirmed_track', id=track.id))
    for pour in board.pours:
        if pour.net != net:
            continue
        if pour.kind == 'pour' or _usable_poured_result(pour, allowed):
            pours.append(pour)
        elif pour.kind == 'poured':
            if type(pour.layer_id) is int and pour.layer_id not in allowed:
                gaps.append(dict(code='unconfirmed_fill_layer', id=pour.id, layer=pour.layer_id))
            else:
                gaps.append(dict(code='invalid_fill', id=pour.id))
    fill_layers = {p.layer_id for p in pours if p.kind == 'poured'}
    out['fillLayers'] = [i for i in physical if i in fill_layers]
    # _view rebuilds the net index from these records for every measurement.
    return replace(board, pads=pads, tracks=tracks, vias=vias, pours=pours, arcs=[], nets={})


def return_evidence(board: BoardGeometry, result: NetPathResult) -> dict:
    """Supplement a ``find_net_path`` result for the same board and pad pair.

    ``viaDependent`` compares the successful view to that view minus all vias.
    A plated through-hole pad may also bridge layers. A negative reading is
    limited to supported copper and never asserts a physical open circuit.
    """
    net = result.coverage.get('net')
    out = dict(schema='boardwise.pcbReturnEvidence/1', net=net, start=None, end=None,
               physicalLayers=_physical_layers(board), fillLayers=[], vias=[], gaps=[],
               viaDependent=None, withoutVias=None)
    if result.errors or not net:
        return _finish(out, 'not_proven', 'unresolved_query')
    start, end = (f"{row['ref']}.{row['pad']}" for row in (result.query['from'], result.query['to']))
    out.update(start=start, end=end)
    safe = _trusted_geometry(board, net, result, out)
    if not out['physicalLayers']:
        return _finish(out, 'not_proven', 'unconfirmed_stackup')
    # Filtering must not accidentally resolve an ambiguous endpoint identity.
    members = _terminal_members(board, net)
    ids = {p.id for p in board.pours if p.net == net}
    for side, ident in (('start', start), ('end', end)):
        _, reason = _resolve_endpoint(board, net, members, ids, ident)
        if reason:
            return _finish(out, 'not_proven', reason, invalid_endpoint=side)
    out.update(query_return(safe, net, start, end))
    if out['state'] != 'not_proven':
        pieces = [p for p in safe.pours if p.kind == 'poured'] if out['state'] == 'fill_dependent' else []
        view = _view(replace(safe, vias=[]), pieces)
        without = _describe_view(pour_connectivity(view, net), start, end)
        out['withoutVias'] = without
        out['viaDependent'] = not without['same_island']
    return out
