"""`boardwise review-net` — the review line's read-only netlist queries (652).

652's ruling is **functions shared, interfaces not shared**: this module builds
no semantic layer of its own. Every answer is read out of
:class:`boardwise.core.netlist.NetlistView` (members / net_of / nets_of /
unconnected / duplicate_designators / part_inventory) and
:func:`boardwise.core.circuitsemantics.compile_semantics` (``relations`` and
``unknowns``) — the two modules 563 already publishes — and nothing is derived
here that those two do not state. ``relations`` is filtered, never recomputed.

Four questions, one machine document (``schema`` = ``boardwise.netQuery/1``,
``kind`` says which of the four was asked), exactly one per run:

``--summary``    ``circuitSummary``        the whole inventory, nets, clues
``--net NET``    ``netDescription``       one net's members and relations
``--part REF``   ``partDescription``      one part's pins, nets, relations
``--from A.P`` ``--to B.P``
                 ``connectionExplanation`` how two pins stand to each other

Instance identity, one end at a time (697): ``--source-id`` still constrains both
ends of the ``--from``/``--to`` question (and names the one instance a ``--part``
designator means); ``--from-source-id`` / ``--to-source-id`` constrain one end
each, so two pins of one repeated designator on two host instances can be asked
about. The two forms are one identity source and are never mixed.

Board identity (698): one netlist is **one board**, so ``--board UUID`` names
which board of a multi-board project is read — matched verbatim against the
container's BOARD id, never by title, page uuid or position, and a uuid two
boards carry is refused rather than first-won. Without the flag a single-board
project answers exactly as it did before (no extra key), and a multi-board
project keeps its ``multi-board-project`` refusal. Only a named board adds the
top-level ``board: {uuid, title, pageUuids}`` block; two boards' same-named nets
are never merged.

Exit codes: 0 the question was answered; 2 the parameters do not name exactly
one question, or the model does not hold the name that was asked for (the
refusal is printed as JSON with ``ok: false`` so a machine reader gets the
reason, and the message is on stderr as well); 3 the model states no part at
all — an empty model reads as "a clean board" (SKILL pit 14), so it is refused
rather than answered with four empty sections.

The two-pin relation on ``--from``/``--to`` is one of ``same-net`` / ``series``
/ ``parallel`` / ``none`` / ``unknown``, and every step of that ladder is a fact
already in the document: equal ``net_of`` answers ``same-net``; membership in
one ``series`` chain (or one ``parallel`` group) of the compiled program answers
``series`` (``parallel``); otherwise ``none``. An unproven net or a designator
the view cannot resolve answers ``unknown`` — the same reading ``unknowns``
already carries — never a connection welded by name.

068Q2e adds one independent, opt-in question the four above do not answer:
``--protection SPEC.json`` reads one ``.enet`` netlist (strict UTF-8 JSON, never
an ``.epro2``/``.eprj3`` project) and one declared DC condition, and prints
``boardwise.protectionPaths/1`` — per declared load, whether the positive feed
runs through the named protection part, what each single open would do to it,
and the evidence gaps that leave the answer partial. ``--single-open REF``
(repeatable, one part each) names the opens to simulate; it is one fault
roster, never a fifth question mixed with the four. Exit 0 = assessed, 2 =
partial (the document states its gaps), 2 = parameter misuse, 3 = the netlist
or condition was refused before any answer. A refusal prints nothing on stdout.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from ..core.circuitsemantics import compile_semantics, part_kind_for
from ..core.netlist import (
    AmbiguousPinError,
    BoardSelectionError,
    NetlistView,
    PinRef,
    UnknownPinError,
    project_netlist_view,
)
from ..parsers.enet import components_of, enet_dict_to_model, optional_object, require_object

__all__ = [
    "KINDS",
    "SCHEMA",
    "answer_query",
    "register_review_net_parser",
    "run_cli_review_net",
]

#: Schema for the four original queries.
SCHEMA = "boardwise.netQuery/1"

KIND_SUMMARY = "circuitSummary"
KIND_NET = "netDescription"
KIND_PART = "partDescription"
KIND_CONNECTION = "connectionExplanation"
KINDS = (KIND_SUMMARY, KIND_NET, KIND_PART, KIND_CONNECTION)

#: Exit codes, named so a reader of this module never has to guess.
EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_EMPTY_MODEL = 3
#: 068Q2e: the same two codes as the query branch, named for its own document.
EXIT_PARTIAL = EXIT_REFUSED
EXIT_INVALID_INPUT = EXIT_EMPTY_MODEL


class _Refused(Exception):
    """A named query the model does not answer, carried to the envelope."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


# ------------------------------------------------------------------- the pins


def _pin(ref: PinRef, names: Mapping[PinRef, str]) -> dict[str, Any]:
    """One pin's identity, as ``core.netlist.PinRef`` states it, plus its name."""
    return {
        "ref": ref.ref,
        "designator": ref.designator,
        "number": ref.number,
        "source_id": ref.source_id,
        "pin_key": ref.pin_key,
        "name": names.get(ref, ""),
    }


def _pins(refs: Iterable[PinRef], names: Mapping[PinRef, str]) -> list[dict[str, Any]]:
    return [_pin(ref, names) for ref in refs]


def _part_key(item: Mapping[str, Any]) -> tuple[str, str]:
    return (str(item.get("designator", "")), str(item.get("source_id", "")))


def _resolve(
    view: NetlistView, text: str, source_id: str
) -> tuple[PinRef, str]:
    """``("R1.2", "")`` → the one instance pin and the net it sits on."""
    try:
        ref = PinRef.parse(text)
    except ValueError as exc:
        raise _Refused("not-a-pin-reference", str(exc)) from None
    try:
        net = view.net_of(ref, source_id=source_id or None)
    except AmbiguousPinError as exc:
        raise _Refused("ambiguous-pin", str(exc)) from None
    except UnknownPinError as exc:
        raise _Refused("unknown-pin", str(exc)) from None
    resolved = ref
    # `net_of` resolved exactly one instance; re-resolve to state which one it
    # was, through the same public reading (no private attribute is read).
    matches = [
        candidate
        for candidate in view.pin_refs()
        if candidate.designator == ref.designator
        and candidate.number == ref.number
        and (not source_id or candidate.source_id == source_id)
    ]
    if len(matches) == 1:
        resolved = matches[0]
    return resolved, net


# ------------------------------------------------------------ the projections


def _relations_for_net(program: Mapping[str, Any], net: str) -> dict[str, Any]:
    """The compiled relations that name ``net``, filtered — never recomputed."""
    relations = program.get("relations") or {}
    two_pin = [
        record
        for record in relations.get("two_pin") or []
        if any(str(pin.get("net", "")) == net for pin in record.get("pins") or [])
    ]
    parallel = [
        group
        for group in relations.get("parallel") or []
        if net in [str(name) for name in group.get("between") or []]
    ]
    series = [
        chain
        for chain in relations.get("series") or []
        if net in [str(name) for name in chain.get("nets") or []]
    ]
    return {"twoPin": two_pin, "parallel": parallel, "series": series}


def _relations_for_part(
    program: Mapping[str, Any], key: tuple[str, str]
) -> dict[str, Any]:
    relations = program.get("relations") or {}
    two_pin = [
        record for record in relations.get("two_pin") or []
        if _part_key(record.get("part") or {}) == key
    ]
    parallel = [
        group for group in relations.get("parallel") or []
        if key in [_part_key(part) for part in group.get("parts") or []]
    ]
    series = [
        chain for chain in relations.get("series") or []
        if key in [_part_key(part) for part in chain.get("parts") or []]
    ]
    return {"twoPin": two_pin, "parallel": parallel, "series": series}


def _unknowns_for_net(program: Mapping[str, Any], net: str) -> list[dict[str, Any]]:
    out = []
    for item in program.get("unknowns") or []:
        if item.get("kind") == "unproven_net" and str(item.get("net", "")) == net:
            out.append(item)
        elif net in [str(name) for name in item.get("nets") or []]:
            out.append(item)
    return out


def _unknowns_for_part(
    program: Mapping[str, Any], designator: str, nets: Iterable[str]
) -> list[dict[str, Any]]:
    names = set(nets)
    out = []
    for item in program.get("unknowns") or []:
        if str(item.get("designator", "")) == designator:
            out.append(item)
        elif names & {str(name) for name in item.get("nets") or []}:
            out.append(item)
    return out


def _describe_summary(view: NetlistView, program: Mapping[str, Any]) -> dict[str, Any]:
    names = view.pin_names()
    nets = [
        {
            "name": name,
            "memberCount": len(view.members(name)),
            "members": _pins(view.members(name), names),
        }
        for name in view.net_names()
    ]
    inventory = [
        {"designator": designator, "source_id": source_id, "pins": pins}
        for designator, source_id, pins in view.part_inventory()
    ]
    relations = program.get("relations") or {}
    return {
        "schema": SCHEMA,
        "kind": KIND_SUMMARY,
        "ok": True,
        "counts": {
            "parts": len(inventory),
            "pins": len(view.pin_refs()),
            "nets": len(nets),
            "unconnected": len(view.unconnected()),
        },
        "parts": inventory,
        "nets": nets,
        "unconnected": _pins(view.unconnected(), names),
        "duplicateDesignators": list(view.duplicate_designators()),
        "ambiguousDesignators": list(view.ambiguous_designators()),
        "unproven": {
            name: list(pages) for name, pages in view.unproven_nets.items()
        },
        "relations": {
            "twoPin": len(relations.get("two_pin") or []),
            "parallel": len(relations.get("parallel") or []),
            "series": len(relations.get("series") or []),
        },
        "unknowns": list(program.get("unknowns") or []),
    }


def _describe_net(
    view: NetlistView, program: Mapping[str, Any], net: str
) -> dict[str, Any]:
    name = str(net)
    if name not in view.net_names():
        raise _Refused(
            "unknown-net",
            f"this model states no net {name!r} — it is not an empty net, it is "
            "a name nothing was placed on",
        )
    members = view.members(name)
    return {
        "schema": SCHEMA,
        "kind": KIND_NET,
        "ok": True,
        "net": name,
        "memberCount": len(members),
        "members": _pins(members, view.pin_names()),
        "unproven": name in view.unproven_nets,
        "pages": list(view.unproven_nets.get(name, ())),
        "relations": _relations_for_net(program, name),
        "unknowns": _unknowns_for_net(program, name),
    }


def _describe_part(
    view: NetlistView, program: Mapping[str, Any], designator: str, source_id: str
) -> dict[str, Any]:
    requested = str(designator).strip()
    try:
        nets = view.nets_of(requested, source_id or None)
    except AmbiguousPinError as exc:
        raise _Refused("ambiguous-designator", str(exc)) from None
    except UnknownPinError as exc:
        raise _Refused("unknown-designator", str(exc)) from None
    inventory = [
        (name, sid, pins)
        for name, sid, pins in view.part_inventory()
        if name == requested and (not source_id or sid == source_id)
    ]
    # The instance `nets_of` answered for: naming a source_id answers only when
    # exactly one instance carries it, so the resolved id is the one inventory
    # row that survived.
    resolved_id = source_id or (inventory[0][1] if inventory else "")
    refs = [
        ref
        for ref in view.pin_refs()
        if ref.designator == requested and ref.source_id == resolved_id
    ]
    names = view.pin_names()
    return {
        "schema": SCHEMA,
        "kind": KIND_PART,
        "ok": True,
        "part": {"designator": requested, "source_id": resolved_id},
        "instances": [
            {"designator": name, "source_id": sid, "pins": pins}
            for name, sid, pins in inventory
        ],
        "pins": [
            {**_pin(ref, names), "net": view.net_of(ref)} for ref in refs
        ],
        "partKind": part_kind_for(view, requested, resolved_id),
        "nets": [
            {
                "name": name,
                "memberCount": len(view.members(name)),
                "members": _pins(view.members(name), names),
            }
            for name in nets
        ],
        "unproven": {
            name: list(view.unproven_nets[name])
            for name in nets
            if name in view.unproven_nets
        },
        "relations": _relations_for_part(program, (requested, resolved_id)),
        "unknowns": _unknowns_for_part(program, requested, nets),
    }


def _explain_connection(
    view: NetlistView,
    program: Mapping[str, Any],
    from_pin: str,
    to_pin: str,
    from_source_id: str,
    to_source_id: str,
) -> dict[str, Any]:
    """How two pins stand to each other — from the facts, in a fixed order.

    Each end is resolved with its own instance id (697): the same designator may
    stand for two host instances, and the pin asked about is an instance pin, not
    a name. One id per end is what makes ``U15.1`` of one instance comparable to
    ``U15.8`` of another.
    """
    try:
        from_ref, from_net = _resolve(view, from_pin, from_source_id)
        to_ref, to_net = _resolve(view, to_pin, to_source_id)
    except _Refused as refused:
        return {"relation": "unknown", "refusal": refused.kind, "reason": refused.message}
    ends = {
        "from": {"ref": from_ref.ref, "source_id": from_ref.source_id, "net": from_net},
        "to": {"ref": to_ref.ref, "source_id": to_ref.source_id, "net": to_net},
    }
    unproven = view.unproven_nets
    welded = sorted(
        name for name in {from_net, to_net} if name and name in unproven
    )
    if welded:
        return {
            **ends,
            "relation": "unknown",
            "refusal": "",
            "reason": (
                "membership on " + ", ".join(welded) + " was welded by name, not "
                "read — an unproven net derives no connection"
            ),
            "unproven": {name: list(unproven[name]) for name in welded},
        }
    if from_net and from_net == to_net:
        return {
            **ends,
            "relation": "same-net",
            "refusal": "",
            "reason": f"both pins sit on {from_net}",
            "evidence": {
                "net": from_net,
                "members": _pins(view.members(from_net), view.pin_names()),
            },
        }
    from_key = (from_ref.designator, from_ref.source_id)
    to_key = (to_ref.designator, to_ref.source_id)
    relations = program.get("relations") or {}
    chains = [
        chain
        for chain in relations.get("series") or []
        if {from_key, to_key} <= {_part_key(part) for part in chain.get("parts") or []}
    ]
    if chains:
        return {
            **ends,
            "relation": "series",
            "refusal": "",
            "reason": "both parts sit in one compiled series chain",
            "evidence": {"series": chains},
        }
    groups = [
        group
        for group in relations.get("parallel") or []
        if {from_key, to_key} <= {_part_key(part) for part in group.get("parts") or []}
    ]
    if groups:
        return {
            **ends,
            "relation": "parallel",
            "refusal": "",
            "reason": "both parts sit in one compiled parallel group",
            "evidence": {"parallel": groups},
        }
    return {
        **ends,
        "relation": "none",
        "refusal": "",
        "reason": (
            "the netlist states no relation between these two pins: not one net, "
            "not one series chain, not one parallel group"
        ),
        "evidence": {},
    }


# ------------------------------------------------------------- the dispatcher


def answer_query(
    view: NetlistView,
    *,
    kind: str,
    net: str | None = None,
    part: str | None = None,
    from_pin: str | None = None,
    to_pin: str | None = None,
    source_id: str = "",
    from_source_id: str | None = None,
    to_source_id: str | None = None,
) -> tuple[dict[str, Any], int]:
    """One question against one view. Pure: no file, no host, no write.

    ``from_source_id`` / ``to_source_id`` are per-end instance ids (697): ``None``
    means "not given" and falls back to ``source_id``, an explicit value overrides
    only its own end. They name ends of a ``--from``/``--to`` question, so any
    other kind refuses them rather than quietly ignoring one identity source.
    """
    if kind != KIND_CONNECTION and (
        from_source_id is not None or to_source_id is not None
    ):
        raise ValueError(
            "from_source_id/to_source_id name one end of a from/to question each; "
            f"{kind!r} has no end to name"
        )
    program = compile_semantics(view).as_dict()
    if kind == KIND_SUMMARY:
        return _describe_summary(view, program), EXIT_OK
    try:
        if kind == KIND_NET:
            return _describe_net(view, program, str(net or "")), EXIT_OK
        if kind == KIND_PART:
            return _describe_part(view, program, str(part or ""), source_id), EXIT_OK
        if kind == KIND_CONNECTION:
            body = _explain_connection(
                view,
                program,
                str(from_pin or ""),
                str(to_pin or ""),
                source_id if from_source_id is None else from_source_id,
                source_id if to_source_id is None else to_source_id,
            )
            payload = {
                "schema": SCHEMA,
                "kind": KIND_CONNECTION,
                "ok": not body.get("refusal"),
                **body,
            }
            return payload, EXIT_REFUSED if body.get("refusal") else EXIT_OK
    except _Refused as refused:
        payload = {
            "schema": SCHEMA,
            "kind": kind,
            "ok": False,
            "refusal": {"kind": refused.kind, "message": refused.message},
        }
        print(f"boardwise review-net: {refused.message}", file=sys.stderr)
        return payload, EXIT_REFUSED
    raise TypeError(f"not a net query kind: {kind!r}")


# ---------------------------------------------------------------- the command


def _selected_query(args: argparse.Namespace) -> str | Exception:
    """Exactly one group, and instance ids only where they can name an instance."""
    wanted = []
    if getattr(args, "summary", False):
        wanted.append(KIND_SUMMARY)
    if getattr(args, "net", None) is not None:
        wanted.append(KIND_NET)
    if getattr(args, "part", None) is not None:
        wanted.append(KIND_PART)
    if getattr(args, "from_pin", None) is not None or getattr(args, "to_pin", None) is not None:
        wanted.append(KIND_CONNECTION)
    if len(wanted) != 1:
        return ValueError(
            "name exactly one question: --summary, --net NET, --part REF, or "
            f"--from A.PIN with --to B.PIN (got {len(wanted)})"
        )
    kind = wanted[0]
    if kind == KIND_CONNECTION and not (
        getattr(args, "from_pin", None) and getattr(args, "to_pin", None)
    ):
        return ValueError("--from and --to are one question: give both, or neither")
    if getattr(args, "source_id", "") and kind not in (KIND_PART, KIND_CONNECTION):
        return ValueError(
            "--source-id names one instance, which only --part and --from/--to "
            "can be asked about"
        )
    # 697: the per-end ids. A blank one names nothing, so it is a malformed call
    # rather than an unnamed end; and they are one identity source with
    # `--source-id`, never a second one beside it.
    for flag, value in (
        ("--from-source-id", getattr(args, "from_source_id", None)),
        ("--to-source-id", getattr(args, "to_source_id", None)),
    ):
        if value is not None and not str(value).strip():
            return ValueError(
                f"{flag} names one instance of a repeated designator; a blank "
                "value names nothing"
            )
    if getattr(args, "from_source_id", None) is not None or (
        getattr(args, "to_source_id", None) is not None
    ):
        if kind != KIND_CONNECTION:
            return ValueError(
                "--from-source-id/--to-source-id name one end of --from/--to each, "
                f"which {kind!r} cannot be asked about"
            )
        if getattr(args, "source_id", ""):
            return ValueError(
                "--source-id constrains both ends and --from-source-id/"
                "--to-source-id one end each: give one identity source, not two"
            )
    return kind


# ------------------------------------------------------ the protection branch
#
# 068Q2e: one independent question, read before the four. It owns the input
# contract only — one strict JSON netlist, one strict JSON condition, one model
# built by the shared parser — and then hands the view to
# `boardwise.engines.protection`. Nothing here derives a path, so the four
# queries above keep exactly their old reading.


class _InvalidInput(Exception):
    """A file the protection branch refuses to read at all."""


def _strict_json(path: Path, what: str) -> Any:
    """Read one UTF-8 JSON file, refusing repeated keys and non-finite values."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise _InvalidInput(f"cannot read the {what} {path}: {exc}") from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _InvalidInput(f"the {what} {path} is not UTF-8: {exc}") from None

    def no_repeated_key(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        seen: dict[str, Any] = {}
        for key, value in pairs:
            if key in seen:
                raise _InvalidInput(
                    f"the {what} {path} states the key {key!r} twice; a repeated "
                    "key is refused, never last-won"
                )
            seen[key] = value
        return seen

    def no_non_finite(name: str) -> Any:
        raise _InvalidInput(
            f"the {what} {path} states the non-finite JSON constant {name}; a "
            "condition states finite values only"
        )

    def finite_float(token: str) -> float:
        value = float(token)
        if not math.isfinite(value):
            no_non_finite(token)
        return value

    try:
        return json.loads(
            text, object_pairs_hook=no_repeated_key,
            parse_constant=no_non_finite, parse_float=finite_float,
        )
    except json.JSONDecodeError as exc:
        raise _InvalidInput(f"the {what} {path} is not JSON: {exc}") from None


def _enet_components(data: Any, path: Path) -> Mapping[str, Any]:
    """The stated components, checked before ``enet_dict_to_model`` keys them.

    ``enet_dict_to_model`` writes ``model.components[designator]``, so two
    component ids carrying one ``Designator`` silently collapse to one part. The
    check is made here, before any evidence is lost: a repeated designator, a
    repeated pin number and a non-string net are refused, never first-won.
    """
    components = components_of(require_object(data, str(path)))
    owners: dict[str, str] = {}
    for uid, comp in components.items():
        where = f"components[{uid!r}]"
        require_object(comp, where)
        props = optional_object(comp.get("props"), f"{where}.props")
        stated = props.get("Designator")
        if stated is not None and not isinstance(stated, str):
            raise _InvalidInput(f"{where}.props.Designator must be a string")
        designator = stated or uid
        if not designator.strip() or designator.strip() != designator:
            raise _InvalidInput(f"invalid designator in {where}")
        if designator in owners:
            raise _InvalidInput(
                f"duplicate designator {designator!r} on {owners[designator]!r} and {uid!r}"
            )
        owners[designator] = uid
        pin_info = optional_object(comp.get("pinInfoMap"), f"{where}.pinInfoMap")
        numbers: set[str] = set()
        for pin_key, info in pin_info.items():
            require_object(info, f"{where}.pinInfoMap[{pin_key!r}]")
            number = info.get("number", pin_key)
            if (type(number) not in (str, int) or not str(number).strip()
                    or str(number).strip() != str(number) or "." in str(number)):
                raise _InvalidInput(f"invalid pin number on {designator!r} at {pin_key!r}")
            number = str(number)
            if number in numbers:
                raise _InvalidInput(f"duplicate pin number {number!r} on {designator!r}")
            numbers.add(number)
            if info.get("net") is not None and not isinstance(info["net"], str):
                raise _InvalidInput(f"{designator}.{number} needs a string or an absent net")
    return components


def _protection_request(args: argparse.Namespace) -> str | None:
    """The protection branch's own argument check, before any file is read."""
    protection = getattr(args, "protection", None)
    singles = getattr(args, "single_opens", None)
    if protection is None:
        if singles is not None:
            return (
                "--single-open names one part the protection analysis opens; it "
                "is only meaningful with --protection SPEC.json"
            )
        return None
    if not str(protection).strip():
        return "--protection needs one SPEC.json path; a blank value names no file"
    mixed = [
        name
        for name, present in (
            ("--summary", bool(getattr(args, "summary", False))),
            ("--net", getattr(args, "net", None) is not None),
            ("--part", getattr(args, "part", None) is not None),
            (
                "--from/--to",
                getattr(args, "from_pin", None) is not None
                or getattr(args, "to_pin", None) is not None,
            ),
            ("--source-id", bool(getattr(args, "source_id", ""))),
            ("--from-source-id", getattr(args, "from_source_id", None) is not None),
            ("--to-source-id", getattr(args, "to_source_id", None) is not None),
            ("--board", getattr(args, "board", None) is not None),
        )
        if present
    ]
    if mixed:
        return (
            "--protection is one independent question: it cannot be combined "
            "with " + ", ".join(mixed)
        )
    if singles is not None:
        if not singles:
            return "--single-open needs one reference; give it at least once"
        if any(not str(item).strip() for item in singles):
            return "--single-open needs one reference each; a blank value names no part"
    return None


def _run_protection(args: argparse.Namespace) -> int:
    """Read one ``.enet`` and one condition, print the engine's document."""
    try:
        path = Path(str(args.file))
        if path.suffix.lower() != ".enet":
            raise _InvalidInput(
                f"{path} is not an .enet netlist; --protection reads the exported "
                "NET only (an .epro2/.eprj3 project is the four queries' input)"
            )
        data = _strict_json(path, ".enet")
        components = _enet_components(data, path)
        model = enet_dict_to_model(data)
        if len(model.components) != len(components):
            raise _InvalidInput(
                f"{path} states {len(components)} component(s) but keys them into "
                f"{len(model.components)} designator(s); a name two parts answer "
                "to is refused, never last-won"
            )
        view = NetlistView.from_model(model)
        if not view.part_inventory() and not view.net_names():
            raise _InvalidInput(
                f"{path} states no part and no net; an empty netlist answers nothing"
            )
        spec = _strict_json(Path(args.protection), "condition")
        from ..engines.protection import analyze_protection

        payload = analyze_protection(
            view, spec, single_opens=getattr(args, "single_opens", None)
        )
        state = payload["state"]
        document = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        document.encode("utf-8")
    except (_InvalidInput, ValueError, RecursionError) as exc:
        print(f"boardwise review-net: {exc}", file=sys.stderr)
        return EXIT_INVALID_INPUT
    print(document)
    return EXIT_OK if state == "assessed" else EXIT_PARTIAL


def run_cli_review_net(
    args: argparse.Namespace,
    load_model: Callable[..., tuple[Any, Any]],
) -> int:
    """Read the file, ask one question, print one JSON document, exit."""
    problem = _protection_request(args)
    if problem is not None:
        print(f"boardwise review-net: {problem}", file=sys.stderr)
        return EXIT_REFUSED
    if getattr(args, "protection", None) is not None:
        return _run_protection(args)
    kind = _selected_query(args)
    if isinstance(kind, Exception):
        print(f"boardwise review-net: {kind}", file=sys.stderr)
        return EXIT_REFUSED
    path = Path(args.file)
    try:
        model, _board = load_model(path, view="schematic")
    except (ValueError, OSError) as exc:
        print(f"boardwise review-net: cannot read {path}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    try:
        view, board = project_netlist_view(model, getattr(args, "board", None))
    except BoardSelectionError as failed:
        print(f"boardwise review-net: {failed.message}", file=sys.stderr)
        return EXIT_REFUSED
    if not view.part_inventory() and not view.net_names():
        where = f" (board {board['uuid']})" if board else ""
        print(
            f"boardwise review-net: {path} states no part and no net{where} — an "
            "empty model answers nothing (and must not be quoted as a clean "
            "board)",
            file=sys.stderr,
        )
        print(
            json.dumps(
                {
                    "schema": SCHEMA,
                    "kind": kind,
                    "ok": False,
                    "refusal": {"kind": "empty-model", "message": str(path)},
                    **({"board": board} if board else {}),
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
        return EXIT_EMPTY_MODEL
    payload, code = answer_query(
        view,
        kind=kind,
        net=getattr(args, "net", None),
        part=getattr(args, "part", None),
        from_pin=getattr(args, "from_pin", None),
        to_pin=getattr(args, "to_pin", None),
        source_id=getattr(args, "source_id", "") or "",
        from_source_id=getattr(args, "from_source_id", None),
        to_source_id=getattr(args, "to_source_id", None),
    )
    if board:
        payload = {**payload, "board": board}
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return code


def add_query_arguments(parser: Any) -> None:
    """The four questions, in one block — `draw explain` takes the same set."""
    parser.add_argument(
        "file",
        metavar="FILE",
        help="An .epro2 backup or an .eprj3 folder project, read-only.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--summary",
        action="store_true",
        help="Every part, pin, net and empty-net pin the model states, with the "
        "disclosed duplicates, unproven nets and refused relations.",
    )
    group.add_argument(
        "--net",
        default=None,
        metavar="NET",
        help="One net by name: its members, whether it is unproven, and the "
        "compiled relations that name it.",
    )
    group.add_argument(
        "--part",
        default=None,
        metavar="REF",
        help="One part by designator: its pins, its nets and the compiled "
        "relations it appears in.",
    )
    group.add_argument(
        "--from",
        dest="from_pin",
        default=None,
        metavar="REF.PIN",
        help="One end of a pin-to-pin question, for example R1.2 — needs --to.",
    )
    parser.add_argument(
        "--to",
        dest="to_pin",
        default=None,
        metavar="REF.PIN",
        help="The other end of the --from question.",
    )
    parser.add_argument(
        "--source-id",
        dest="source_id",
        default="",
        metavar="ID",
        help=(
            "Which instance a repeated designator means (the host components "
            "key). Only --part and --from/--to can be asked about; an unnamed "
            "ambiguous name is refused rather than guessed. It constrains both "
            "ends of --from/--to; use --from-source-id/--to-source-id for one "
            "end each, never both forms at once."
        ),
    )
    parser.add_argument(
        "--from-source-id",
        dest="from_source_id",
        default=None,
        metavar="ID",
        help=(
            "The instance the --from pin belongs to, for example the host "
            "components key of one of two same-designator instances. Constrains "
            "that end only; cannot be combined with --source-id."
        ),
    )
    parser.add_argument(
        "--to-source-id",
        dest="to_source_id",
        default=None,
        metavar="ID",
        help=(
            "The instance the --to pin belongs to. Constrains that end only; "
            "cannot be combined with --source-id."
        ),
    )

    parser.add_argument(
        "--board",
        default=None,
        metavar="UUID",
        help=(
            "Which board of a multi-board project to read, by its BOARD uuid "
            "(the container's board id, not its title, a page uuid or a "
            "position). A single-board project needs no flag; a project of "
            "several boards is refused by name without one. Only the named "
            "board is read: same-named nets on two boards are two nets (698)."
        ),
    )


def register_review_net_parser(sub: Any) -> None:
    """Register `review-net` on the top-level subparsers action."""
    review_net = sub.add_parser(
        "review-net",
        help=(
            "Read-only netlist queries (--summary, --net, --part, --from/--to) "
            "or declared DC paths in an .enet file (--protection)."
        ),
        description=(
            "Ask one read-only question. --summary, --net, --part and --from/--to "
            "return boardwise.netQuery/1. Pin relations are same-net, series, parallel, "
            "none or unknown. Exit 0 means answered, 2 means invalid arguments or a "
            "refused name, and 3 means an empty model. For an exported .enet file, "
            "use --protection alone or with --single-open to get boardwise.protectionPaths/1. "
            "Exit 0 means assessed, 2 with JSON means partial, 2 without JSON means "
            "invalid arguments, and 3 means invalid input."
        ),
    )
    add_query_arguments(review_net)
    review_net.add_argument(
        "--protection",
        default=None,
        metavar="SPEC.json",
        help=(
            "Read a DC condition with source pin, loads, states (open or closed) "
            "and optional protection part. Requires an .enet file. Omitted states "
            "are uncertain. Incompatible with other queries and instance or board selectors."
        ),
    )
    review_net.add_argument(
        "--single-open",
        dest="single_opens",
        action="append",
        default=None,
        metavar="REF",
        help=(
            "Open one link at a time with --protection. Repeat to select several "
            "links. Defaults to all non-endpoint links. The declared protection "
            "part is always included."
        ),
    )
