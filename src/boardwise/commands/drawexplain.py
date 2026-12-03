"""`boardwise draw explain` — the draw line's read-only netlist queries (652).

652's ruling is **functions shared, interfaces not shared**: the drawing line
gets its own command surface, and underneath it reads exactly the two modules
563 already publishes — :class:`boardwise.core.netlist.NetlistView` (members /
net_of / nets_of / unconnected / part_inventory) and
:func:`boardwise.core.circuitsemantics.compile_semantics` (``relations`` /
``unknowns``). No second semantics module, no re-derivation: the question the
drawing chain asks ("what does this netlist actually say?") is answered by the
same facts the reviewer reads.

Why the drawing line needs it at all: a redraw is only defensible against the
netlist it claims to reproduce. `draw explain --summary` is the inventory a
plan is judged on, `--net`/`--part` are the two lookups a rejection round
argues about, and `--from`/`--to` answers "are these two pins the same piece of
copper / one chain / one parallel pair" **before** any geometry is planned —
from stated facts, never from the drawing's own proposal.

Registration is onto the draw parser's existing subparsers action, so the
historical `draw` flow (`draw --spec …`) and every earlier subcommand keep the
argv they always had; `draw explain` is additive.

The four questions, the JSON envelope (`schema` = ``boardwise.netQuery/1`` +
``kind``), the exit codes (0 answered / 2 refused / 3 empty model) and the
relation ladder (``same-net`` / ``series`` / ``parallel`` / ``none`` /
``unknown``) are the same contract the review line serves — one document, two
front doors, as the ruling requires. Instance identity is that contract too
(697): `--source-id` constrains both ends of the `--from`/`--to` question,
`--from-source-id` / `--to-source-id` one end each, and the two forms are never
mixed. Board identity is that contract too (698): `--board UUID` names the one
board a multi-board project's question is about, matched verbatim against the
container's BOARD id, and only a named board adds the `board` block — a plan
drawn against "some board" is the failure this line must not produce.
"""

from __future__ import annotations

import argparse
import json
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

__all__ = [
    "KINDS",
    "SCHEMA",
    "answer",
    "register_explain_parser",
    "run_cli_draw_explain",
]

SCHEMA = "boardwise.netQuery/1"

KIND_SUMMARY = "circuitSummary"
KIND_NET = "netDescription"
KIND_PART = "partDescription"
KIND_CONNECTION = "connectionExplanation"
KINDS = (KIND_SUMMARY, KIND_NET, KIND_PART, KIND_CONNECTION)

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_EMPTY_MODEL = 3


class _Refused(Exception):
    """A named question the model does not answer."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


# ------------------------------------------------------------------ the facts


def _pin_fact(ref: PinRef, names: Mapping[PinRef, str]) -> dict[str, Any]:
    return {
        "ref": ref.ref,
        "designator": ref.designator,
        "number": ref.number,
        "source_id": ref.source_id,
        "pin_key": ref.pin_key,
        "name": names.get(ref, ""),
    }


def _pin_facts(
    refs: Iterable[PinRef], names: Mapping[PinRef, str]
) -> list[dict[str, Any]]:
    return [_pin_fact(ref, names) for ref in refs]


def _key(item: Mapping[str, Any]) -> tuple[str, str]:
    return (str(item.get("designator", "")), str(item.get("source_id", "")))


def _resolve(view: NetlistView, text: str, source_id: str) -> tuple[PinRef, str]:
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
    matches = [
        candidate
        for candidate in view.pin_refs()
        if candidate.designator == ref.designator
        and candidate.number == ref.number
        and (not source_id or candidate.source_id == source_id)
    ]
    return (matches[0] if len(matches) == 1 else ref), net


def _relations_of(
    program: Mapping[str, Any],
    *,
    net: str = "",
    key: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """`relations` filtered by one net or one part — a projection, not a reading."""
    relations = program.get("relations") or {}

    def two_pin_here(record: Mapping[str, Any]) -> bool:
        if key is not None:
            return _key(record.get("part") or {}) == key
        return any(
            str(pin.get("net", "")) == net for pin in record.get("pins") or []
        )

    def group_here(group: Mapping[str, Any]) -> bool:
        if key is not None:
            return key in [_key(part) for part in group.get("parts") or []]
        return net in [str(name) for name in group.get("between") or []]

    def chain_here(chain: Mapping[str, Any]) -> bool:
        if key is not None:
            return key in [_key(part) for part in chain.get("parts") or []]
        return net in [str(name) for name in chain.get("nets") or []]

    return {
        "twoPin": [r for r in relations.get("two_pin") or [] if two_pin_here(r)],
        "parallel": [g for g in relations.get("parallel") or [] if group_here(g)],
        "series": [c for c in relations.get("series") or [] if chain_here(c)],
    }


def _unknowns_of(
    program: Mapping[str, Any],
    *,
    net: str = "",
    designator: str = "",
    nets: Iterable[str] = (),
) -> list[dict[str, Any]]:
    names = set(nets) | ({net} if net else set())
    out = []
    for item in program.get("unknowns") or []:
        if item.get("kind") == "unproven_net" and str(item.get("net", "")) in names:
            out.append(item)
        elif designator and str(item.get("designator", "")) == designator:
            out.append(item)
        elif names & {str(name) for name in item.get("nets") or []}:
            out.append(item)
    return out


def _summary(view: NetlistView, program: Mapping[str, Any]) -> dict[str, Any]:
    names = view.pin_names()
    nets = [
        {
            "name": name,
            "memberCount": len(view.members(name)),
            "members": _pin_facts(view.members(name), names),
        }
        for name in view.net_names()
    ]
    parts = [
        {"designator": designator, "source_id": source_id, "pins": pins}
        for designator, source_id, pins in view.part_inventory()
    ]
    relations = program.get("relations") or {}
    return {
        "schema": SCHEMA,
        "kind": KIND_SUMMARY,
        "ok": True,
        "counts": {
            "parts": len(parts),
            "pins": len(view.pin_refs()),
            "nets": len(nets),
            "unconnected": len(view.unconnected()),
        },
        "parts": parts,
        "nets": nets,
        "unconnected": _pin_facts(view.unconnected(), names),
        "duplicateDesignators": list(view.duplicate_designators()),
        "ambiguousDesignators": list(view.ambiguous_designators()),
        "unproven": {name: list(pages) for name, pages in view.unproven_nets.items()},
        "relations": {
            "twoPin": len(relations.get("two_pin") or []),
            "parallel": len(relations.get("parallel") or []),
            "series": len(relations.get("series") or []),
        },
        "unknowns": list(program.get("unknowns") or []),
    }


def _net(view: NetlistView, program: Mapping[str, Any], net: str) -> dict[str, Any]:
    name = str(net)
    if name not in view.net_names():
        raise _Refused(
            "unknown-net",
            f"this model states no net {name!r} — that is not an empty net, it is "
            "a name nothing was placed on",
        )
    members = view.members(name)
    return {
        "schema": SCHEMA,
        "kind": KIND_NET,
        "ok": True,
        "net": name,
        "memberCount": len(members),
        "members": _pin_facts(members, view.pin_names()),
        "unproven": name in view.unproven_nets,
        "pages": list(view.unproven_nets.get(name, ())),
        "relations": _relations_of(program, net=name),
        "unknowns": _unknowns_of(program, net=name),
    }


def _part(
    view: NetlistView, program: Mapping[str, Any], designator: str, source_id: str
) -> dict[str, Any]:
    wanted = str(designator).strip()
    try:
        nets = view.nets_of(wanted, source_id or None)
    except AmbiguousPinError as exc:
        raise _Refused("ambiguous-designator", str(exc)) from None
    except UnknownPinError as exc:
        raise _Refused("unknown-designator", str(exc)) from None
    instances = [
        (name, sid, pins)
        for name, sid, pins in view.part_inventory()
        if name == wanted and (not source_id or sid == source_id)
    ]
    resolved = source_id or (instances[0][1] if instances else "")
    names = view.pin_names()
    refs = [
        ref
        for ref in view.pin_refs()
        if ref.designator == wanted and ref.source_id == resolved
    ]
    return {
        "schema": SCHEMA,
        "kind": KIND_PART,
        "ok": True,
        "part": {"designator": wanted, "source_id": resolved},
        "instances": [
            {"designator": name, "source_id": sid, "pins": pins}
            for name, sid, pins in instances
        ],
        "pins": [{**_pin_fact(ref, names), "net": view.net_of(ref)} for ref in refs],
        "partKind": part_kind_for(view, wanted, resolved),
        "nets": [
            {
                "name": name,
                "memberCount": len(view.members(name)),
                "members": _pin_facts(view.members(name), names),
            }
            for name in nets
        ],
        "unproven": {
            name: list(view.unproven_nets[name])
            for name in nets
            if name in view.unproven_nets
        },
        "relations": _relations_of(program, key=(wanted, resolved)),
        "unknowns": _unknowns_of(program, designator=wanted, nets=nets),
    }


def _connection(
    view: NetlistView,
    program: Mapping[str, Any],
    from_pin: str,
    to_pin: str,
    from_source_id: str,
    to_source_id: str,
) -> dict[str, Any]:
    """Each end resolved with its own instance id (697): a pin is an instance pin."""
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
    welded = sorted(name for name in {from_net, to_net} if name and name in unproven)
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
                "members": _pin_facts(view.members(from_net), view.pin_names()),
            },
        }
    from_key = (from_ref.designator, from_ref.source_id)
    to_key = (to_ref.designator, to_ref.source_id)
    relations = program.get("relations") or {}
    chains = [
        chain
        for chain in relations.get("series") or []
        if {from_key, to_key} <= {_key(part) for part in chain.get("parts") or []}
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
        if {from_key, to_key} <= {_key(part) for part in group.get("parts") or []}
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


# ---------------------------------------------------------------- the command


def answer(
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

    ``from_source_id`` / ``to_source_id`` are the per-end instance ids (697):
    ``None`` falls back to ``source_id``, an explicit value overrides only its own
    end, and any kind but ``--from``/``--to`` refuses them instead of ignoring one
    identity source.
    """
    if kind != KIND_CONNECTION and (
        from_source_id is not None or to_source_id is not None
    ):
        raise ValueError(
            "from_source_id/to_source_id name one end of a from/to question each; "
            f"{kind!r} has no end to name"
        )
    program = compile_semantics(view).as_dict()
    try:
        if kind == KIND_SUMMARY:
            return _summary(view, program), EXIT_OK
        if kind == KIND_NET:
            return _net(view, program, str(net or "")), EXIT_OK
        if kind == KIND_PART:
            return _part(view, program, str(part or ""), source_id), EXIT_OK
        if kind == KIND_CONNECTION:
            body = _connection(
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
        print(f"boardwise draw explain: {refused.message}", file=sys.stderr)
        return {
            "schema": SCHEMA,
            "kind": kind,
            "ok": False,
            "refusal": {"kind": refused.kind, "message": refused.message},
        }, EXIT_REFUSED
    raise TypeError(f"not a net query kind: {kind!r}")


def _asked(args: argparse.Namespace) -> str | Exception:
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
    # 697: one identity source only. A blank per-end id names nothing (malformed
    # call, not an unnamed end), and the two forms are never mixed.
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


def run_cli_draw_explain(
    args: argparse.Namespace,
    load_model: Callable[..., tuple[Any, Any]],
) -> int:
    """Read the file, ask one question, print one JSON document, exit."""
    kind = _asked(args)
    if isinstance(kind, Exception):
        print(f"boardwise draw explain: {kind}", file=sys.stderr)
        return EXIT_REFUSED
    path = Path(args.file)
    try:
        model, _board = load_model(path, view="schematic")
    except (ValueError, OSError) as exc:
        print(f"boardwise draw explain: cannot read {path}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    try:
        view, board = project_netlist_view(model, getattr(args, "board", None))
    except BoardSelectionError as failed:
        print(f"boardwise draw explain: {failed.message}", file=sys.stderr)
        return EXIT_REFUSED
    if not view.part_inventory() and not view.net_names():
        where = f" (board {board['uuid']})" if board else ""
        print(
            f"boardwise draw explain: {path} states no part and no net{where} — "
            "an empty model is not a drawable design and must not be quoted as a "
            "clean one",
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
    payload, code = answer(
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
    """The same four questions `review-net` takes — one contract, two doors."""
    parser.add_argument(
        "file",
        metavar="FILE",
        help="An .epro2 backup or an .eprj3 folder project, read-only.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--summary",
        action="store_true",
        help="The whole netlist inventory the drawing plan would be judged on.",
    )
    group.add_argument(
        "--net",
        default=None,
        metavar="NET",
        help="One net by name: members, unproven disclosure, compiled relations.",
    )
    group.add_argument(
        "--part",
        default=None,
        metavar="REF",
        help="One part by designator: pins, nets and the compiled relations.",
    )
    group.add_argument(
        "--from",
        dest="from_pin",
        default=None,
        metavar="REF.PIN",
        help="One end of a pin-to-pin question, for example C7.1 — needs --to.",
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
            "ambiguous name is refused rather than picked, because the plan "
            "would then be planned against the wrong part. It constrains both "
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
            "The instance the --from pin belongs to. Constrains that end only, "
            "so a redraw can compare two instances of one designator; cannot be "
            "combined with --source-id."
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
            "(the container's board id — not a title, a page uuid or a "
            "position), so a plan is never drawn against board 0. A "
            "single-board project needs no flag; only the named board is read, "
            "and same-named nets on two boards stay two nets (698)."
        ),
    )


def register_explain_parser(draw_sub: Any) -> None:
    """Register `explain` on the draw parser's own subparsers action."""
    explain = draw_sub.add_parser(
        "explain",
        help=(
            "Read-only netlist queries beside the draw flow: --summary, --net, "
            "--part, or --from/--to. One JSON document (boardwise.netQuery/1); "
            "draws nothing and plans nothing."
        ),
        description=(
            "Ask one question of the netlist a plan would be drawn from and "
            "answer it as machine JSON, before any geometry exists. Reads only "
            "the shared `NetlistView` and the compiled "
            "`boardwise.circuitSemantics/1` program, so it adds no semantics of "
            "its own: `--summary` is the inventory a plan is judged on, "
            "`--net NET` and `--part REF` are the two lookups a rejection round "
            "argues about, and `--from A.PIN --to B.PIN` says whether two pins "
            "are one net (`same-net`), one chain (`series`), one parallel pair "
            "(`parallel`), unrelated (`none`) or not provable (`unknown`) — "
            "never a connection welded by name. Exactly one of the four per "
            "run; output is one JSON document with `schema` = "
            "boardwise.netQuery/1 and a `kind`. Exit 0 = answered, 2 = the "
            "parameters or the queried name were refused (a designator two "
            "instances answer to is refused by name, never picked), 3 = the "
            "model states no part at all. Nothing is drawn, saved or planned."
        ),
    )
    add_query_arguments(explain)
