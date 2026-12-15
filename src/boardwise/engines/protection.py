"""068Q2e — declared DC protection paths and single-open impacts.

``analyze_protection`` is a read-only projection over one
:class:`~boardwise.core.netlist.NetlistView`. For each declared load pin it
reports the declared path from the source pin (``before``) and what happens to
that path when exactly one link is opened (``faults``), so a protection part
can be classified as in series with the feed, bypassed, or irrelevant.

The output is the ``boardwise.protectionPaths/1`` envelope. Nothing here reads
a file, the editor, ``tools/`` or a case name: every answer is derived from the
view and the spec, so the same input yields the same bytes.

Declared semantics (and only these):

* one positive feed from ``spec["source"]``; return current is not traced;
* every part that owns the source pin or a load pin is an **endpoint** and is
  never traversed; every other part must have exactly two pins and is an ideal
  bidirectional link, addressed by its actual pin numbers;
* ``states`` maps a designator to ``"open"`` or ``"closed"``; a part it does
  not name is treated as *possibly* closed;
* a path made only of declared-closed links is ``reachable``; a path that needs
  at least one undeclared link is ``unknown`` (possible reachability only); no
  path at all is ``absent``;
* missing or unproven pin evidence makes that load ``unknown`` instead of
  guessing; the load's own pin evidence missing is such a gap.

``ValueError`` is raised for a spec that cannot be read as declared, for an
ambiguous designator or pin, and for a non-endpoint part that is not a
two-terminal link — the engine refuses such input instead of guessing.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from boardwise.core.netlist import (
    AmbiguousPinError,
    NetlistView,
    PinRef,
    UnknownPinError,
)

SCHEMA = "boardwise.protectionPaths/1"

#: What this projection deliberately does not establish.
LIMITATIONS = (
    "Only one declared positive feed is traced from the source pin; return "
    "current is not checked.",
    "Every non-endpoint two-terminal part is an ideal bidirectional link: no "
    "resistance, rating, fusing, current or safety conclusion is made.",
    "A part declared open is not traversed; a part whose state is not declared "
    "is treated as possibly closed.",
    "The parts that own the source pin or a load pin are endpoints only; a "
    "non-endpoint part without exactly two pins is refused, never guessed.",
    "A load is 'unknown' when only an undeclared link could connect it or its "
    "pin evidence is missing; 'absent' means no declared path exists.",
)

_KEYS = frozenset({"source", "loads", "states", "protection"})
_REQUIRED = ("source", "loads", "states")
_STATES = frozenset({"open", "closed"})


def analyze_protection(
    view: NetlistView,
    spec: dict,
    *,
    single_opens: list[str] | None = None,
) -> dict:
    """Read one declared source-to-load protection question out of ``view``.

    ``spec`` carries ``source`` (one ``DESIGNATOR.NUMBER`` pin), ``loads``
    (non-empty, unique pin references), ``states`` (designator to
    ``"open"``/``"closed"``) and optionally ``protection`` (one link name).

    ``single_opens`` names the links opened one at a time; ``None`` opens every
    non-endpoint link. A declared ``protection`` is always included even when
    the caller did not name it.
    """
    return _analyze(view, spec, single_opens)


def operating_routes(view: NetlistView, spec: dict, entry_states: dict[str, str]) -> dict:
    """Trace one inlet to every selected destination for each independent open."""
    return _analyze(view, spec, None, entry_states=entry_states)


def operating_traces(view: NetlistView, spec: dict, entry_states: dict[str, str]) -> dict:
    """Conditional continuity only. Keys are actual entering pads of projected links.

    The reverse trial walks the transposed graph from the same inlet, so all
    loads can still share one pair of search trees for each independent open.
    """
    return {name: _analyze(view, spec, None, entry_states=entry_states, reverse=reverse)
            for name, reverse in (("forward", False), ("reverse", True))}


def _analyze(view, spec, single_opens, *, entry_states=None, reverse=False):
    if not isinstance(view, NetlistView):
        raise TypeError(
            "analyze_protection reads a NetlistView, "
            f"not {type(view).__name__}"
        )
    source, load_refs, states, protection = _read_spec(spec)

    ambiguous = view.ambiguous_designators()
    if ambiguous:
        raise ValueError(
            "ambiguous designator(s) "
            f"{', '.join(sorted(ambiguous))}: refusing to pick one instance"
        )

    pins: dict[str, str | None] = {}
    by_part: dict[str, list[PinRef]] = {}
    for ref in view.pin_refs():
        if ref.ref in pins:
            raise ValueError(
                f"ambiguous pin reference {ref.ref!r}: more than one instance "
                "pin answers to it"
            )
        pins[ref.ref] = _pin_net(view, ref)
        by_part.setdefault(ref.designator, []).append(ref)

    unproven = set(view.unproven_nets)
    endpoint_parts = {PinRef.parse(source).designator}
    endpoint_parts.update(PinRef.parse(ref).designator for ref in load_refs)

    elements = _elements(view, endpoint_parts, by_part, pins)
    element_names = {item["ref"] for item in elements}

    unknown_states = sorted(set(states) - element_names)
    if unknown_states:
        raise ValueError(
            "spec.states must name two-terminal links, invalid part(s): "
            f"{', '.join(unknown_states)}"
        )

    if protection is not None:
        if protection in endpoint_parts:
            raise ValueError(
                f"spec.protection {protection!r} names the source or a load "
                "part, which is an endpoint, not a link"
            )
        if protection not in element_names:
            raise ValueError(
                f"spec.protection {protection!r} is not a known "
                "two-terminal part"
            )

    opens = _effective_opens(single_opens, elements, endpoint_parts, protection)

    # Index each conducting link at both nets once. Parallel links retain their
    # own identity and inventory order, including when only one is opened.
    adjacency: dict[str, list[dict[str, Any]]] = {}
    missing: list[tuple[str, str]] = []
    for link in elements:
        name = link["ref"]
        if states.get(name) == "open":
            continue
        if entry_states is not None:
            link["entries"] = entry_states
            link["transpose"] = reverse
        for pin in link["pins"]:
            net = pins[pin]
            if not net or net in unproven:
                missing.append((name, pin))
            else:
                adjacency.setdefault(net, []).append(link)

    loads: dict[str, Any] = {load: {"faults": {}} for load in load_refs}
    all_gaps: set[str] = set()
    for opened in [None, *opens]:
        # Share the search trees across loads, then release them at the next fault.
        trees: dict[bool, dict[str, Any]] = {}
        link_gaps = [pin for ref, pin in missing if ref != opened]
        for load, answer in loads.items():
            gaps = [p for p in (source, load) if not pins.get(p) or pins[p] in unproven]
            gaps.extend(link_gaps)
            reading = {"status": "unknown" if gaps else "absent", "nets": [], "steps": [], "gaps": gaps}
            if not gaps:
                for possible in (False, True):
                    if possible not in trees:
                        trees[possible] = _search(adjacency, states, opened, pins[source], possible=possible)
                    if pins[load] in trees[possible]:
                        nets, steps = _walk(trees[possible], pins[load])
                        if reverse:
                            nets.reverse()
                            steps = [{**s, "enter": s["leave"], "leave": s["enter"]} for s in reversed(steps)]
                        gaps.extend("states." + step["ref"] for step in steps if step["state"] == "unknown")
                        reading.update(status="unknown" if gaps else "reachable", nets=nets, steps=steps)
                        break
            all_gaps.update(gaps)
            if opened is None:
                answer["before"] = reading
            else:
                answer["faults"][opened] = {
                    "after": reading,
                    "impact": _impact(answer["before"]["status"], reading["status"]),
                }

    if entry_states is not None:
        # Directed continuity alone does not prove fuse membership or coverage.
        return loads

    # A load's gaps concern coverage. The document also accounts for missing
    # evidence in requested faults that leave this coverage conclusive.
    for answer in loads.values():
        gaps = list(answer["before"]["gaps"])
        if protection is None:
            coverage = "unknown"
            gaps.append("protection")
            all_gaps.add("protection")
        else:
            observation = answer["faults"][protection]
            coverage = _COVERAGE[observation["impact"]]
            gaps.extend(observation["after"]["gaps"])
        answer.update(coverage=coverage, gaps=sorted(set(gaps)))

    echo: dict[str, Any] = {"source": source, "loads": load_refs}
    if protection is not None:
        echo["protection"] = protection
    echo["states"] = dict(states)

    return {
        "schema": SCHEMA,
        "state": "partial" if all_gaps else "assessed",
        "spec": echo,
        "singleOpens": opens,
        "loads": loads,
        "gaps": sorted(all_gaps),
        "limitations": list(LIMITATIONS),
    }


# --------------------------------------------------------------- spec reading

_COVERAGE = {
    "lost": "series",
    "retained": "bypass",
    "absent": "absent",
    "unknown": "unknown",
}


def _impact(before: str, after: str) -> str:
    """Classify one open against the unopened reading."""
    if before == "absent":
        return "absent"
    if before == "unknown" or after == "unknown":
        return "unknown"
    return "lost" if after == "absent" else "retained"


def _pin_text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"spec.{where} must be a non-empty DESIGNATOR.NUMBER pin reference"
        )
    try:
        return PinRef.parse(value).ref
    except ValueError as exc:
        raise ValueError(
            f"spec.{where} is not a DESIGNATOR.NUMBER pin reference: {value!r}"
        ) from exc


def _read_spec(
    spec: dict,
) -> tuple[str, list[str], dict[str, str], str | None]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    unknown = set(spec) - _KEYS
    if unknown:
        raise ValueError(
            f"unknown spec field(s): {', '.join(sorted(map(str, unknown)))}"
        )
    missing = [key for key in _REQUIRED if key not in spec]
    if missing:
        raise ValueError(f"spec is missing {', '.join(missing)}")

    source = _pin_text(spec["source"], "source")

    loads = spec["loads"]
    if not isinstance(loads, (list, tuple)) or not loads:
        raise ValueError("spec.loads must be a non-empty list of pin references")
    load_refs: list[str] = []
    for item in loads:
        ref = _pin_text(item, "load")
        if ref in load_refs:
            raise ValueError(f"duplicate load pin {ref!r}")
        load_refs.append(ref)

    states = spec["states"]
    if not isinstance(states, dict):
        raise ValueError("spec.states must be an object")
    clean_states: dict[str, str] = {}
    for designator, value in states.items():
        if not isinstance(designator, str) or not designator.strip():
            raise ValueError("spec.states names must be non-empty strings")
        if not isinstance(value, str) or value not in _STATES:
            raise ValueError(
                f"spec.states[{designator!r}] must be 'open' or 'closed'"
            )
        name = designator.strip()
        if name in clean_states:
            raise ValueError(
                f"spec.states repeats designator {name!r} after trimming"
            )
        clean_states[name] = value

    protection = spec.get("protection")
    if protection is not None:
        if not isinstance(protection, str) or not protection.strip():
            raise ValueError("spec.protection must be a non-empty part name")
        protection = protection.strip()
    return source, load_refs, clean_states, protection


def _pin_net(view: NetlistView, ref: PinRef) -> str | None:
    """One addressable pin's net, ``None`` when it sits on none."""
    try:
        net = view.net_of(ref)
    except UnknownPinError as exc:
        raise ValueError(
            f"unknown pin {ref.ref!r} while reading the netlist"
        ) from exc
    except AmbiguousPinError as exc:
        raise ValueError(f"ambiguous pin {ref.ref!r}: {exc}") from exc
    return net or None


def _elements(
    view: NetlistView,
    endpoint_parts: set[str],
    by_part: dict[str, list[PinRef]],
    pins: dict[str, str | None],
) -> list[dict[str, Any]]:
    """Every non-endpoint part as one two-terminal link, in source order."""
    out: list[dict[str, Any]] = []
    for designator, _source_id, _stated in view.part_inventory():
        if designator in endpoint_parts:
            continue
        refs = by_part.get(designator, [])
        if len(refs) != 2:
            raise ValueError(
                f"part {designator!r} is not a two-terminal link "
                f"({len(refs)} pins); refusing to guess its conduction"
            )
        out.append(
            {
                "ref": designator,
                "pins": (refs[0].ref, refs[1].ref),
                "nets": (pins[refs[0].ref], pins[refs[1].ref]),
            }
        )
    return out


def _effective_opens(
    single_opens: list[str] | None,
    elements: list[dict[str, Any]],
    endpoint_parts: set[str],
    protection: str | None,
) -> list[str]:
    names = {item["ref"] for item in elements}
    if single_opens is None:
        chosen = [item["ref"] for item in elements]
    else:
        if not isinstance(single_opens, (list, tuple)) or not single_opens:
            raise ValueError("single_opens must be a non-empty list of part names")
        chosen = []
        for value in single_opens:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "single_opens entries must be non-empty part names"
                )
            name = value.strip()
            if name in endpoint_parts:
                raise ValueError(
                    f"single open {name!r} names the source or a load part; "
                    "only links can be opened"
                )
            if name not in names:
                raise ValueError(
                    f"single open {name!r} is not a known two-terminal part"
                )
            if name in chosen:
                raise ValueError(f"duplicate single open {name!r}")
            chosen.append(name)
    if protection is not None and protection not in chosen:
        chosen = [*chosen, protection]
    return chosen


# --------------------------------------------------------------- graph search

def _search(
    adjacency: dict[str, list[dict[str, Any]]],
    states: dict[str, str],
    opened: str | None,
    source_net: str | None,
    *,
    possible: bool,
) -> dict[str, Any]:
    """One breadth-first search from the source net.

    ``possible`` includes links whose state is undeclared; the closed-only pass
    searches the same graph without them. Per scenario the caller runs this at
    most twice and shares the tree with every load. Nets are visited once, so
    parallel links stay distinct edges while the witness stays a simple path.
    """
    if source_net is None:
        return {}
    parents: dict[str, Any] = {source_net: None}
    queue = deque([source_net])
    while queue:
        net = queue.popleft()
        for item in adjacency.get(net, ()):
            if item["ref"] == opened:
                continue
            first_net, second_net = item["nets"]
            if first_net is None or second_net is None:
                continue
            first_pin, second_pin = item["pins"]
            if first_net == net and second_net not in parents:
                enter, leave, dest = first_pin, second_pin, second_net
            elif second_net == net and first_net not in parents:
                enter, leave, dest = second_pin, first_pin, first_net
            else:
                continue
            state = states.get(item["ref"], "unknown")
            if "entries" in item:
                pad = leave if item["transpose"] else enter
                state = item["entries"].get(pad, state)
            if state == "open" or (state != "closed" and not possible):
                continue
            parents[dest] = (
                net,
                {
                    "ref": item["ref"],
                    "enter": enter,
                    "leave": leave,
                    "state": state,
                },
            )
            queue.append(dest)
    return parents


def _walk(
    parents: dict[str, Any], target: str
) -> tuple[list[str], list[dict[str, Any]]]:
    """The witness path stored in one search tree, source first."""
    nets = [target]
    steps: list[dict[str, Any]] = []
    net = target
    while parents[net] is not None:
        previous, step = parents[net]
        steps.append(dict(step))
        nets.append(previous)
        net = previous
    steps.reverse()
    nets.reverse()
    return nets, steps
