"""Read-only facts from a V4 (``.eprj3``) folder project — ``boardwise.v4-facts/1``.

The V4 audit (``evidence/v4-info-audit.md``) proved there is **no V4-only
semantic field**: an ``.eprj3`` project is the same record stream an ``.epro2``
carries, cut into one file per page. Its real advantage is attribution — which
page a flag/label/pin came from — and two distinctions the shared ``DesignModel``
merges away: a ``Global Net Name`` **flag** versus a page ``NET`` **label**, and
the raw ``Pin Type`` code. This module is the thin evidence layer for those
distinctions. It reuses the selected board's markers rather than inferring a layout.

What it deliberately does **not** do:

* it never maps ``Pin Type`` (``"1"``, ``"Power"``, …) to a direction or an
  electrical function — the code table is not calibrated;
* it never derives ``class`` from a net name. ``gnd`` / ``power`` come only from
  native SYMBOL/DEVICE family titles (``Ground-*`` / ``Power-*``), otherwise
  the class stays ``""``;
* it never treats a same-named flag on two pages (or a flag plus a label) as
  proof that the pages are electrically connected. ``crossPageConnectivityProven``
  is always ``False`` and :func:`open_questions` says so;
* it does not extract BUS/BUSENTRY members — it only counts the records.

The output is ordinary JSON-safe Python data, deterministic under
``json.dumps(..., sort_keys=True)``: reads follow the parser's path/stream order,
and every list is built in that order (or explicitly sorted).
"""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any

from .. import __version__
from ..core.circuitspec import CircuitSpec, DEFAULT_NET_CLASS
from ..core.model import BoardModel
from ..core.presentationspec import PresentationModule, PresentationSpec
from ..core.symbolprofile import SymbolPose
from ..parsers.eprj3 import load_eprj3_text
from ..parsers.epru_stream import iter_epru_records
from ..parsers.schematic import build_project_model, flag_class_from_title, page_y

#: Schema id of the fact document this module returns.
SCHEMA = "boardwise.v4-facts/1"

#: Who wrote a fact document: this module and the package that shipped it. A
#: product without it predates the pose/metadata contract and cannot be read as
#: "the project declares no pose" (see :func:`presentation_evidence`).
GENERATOR = f"boardwise.v4facts {__version__}"

#: One x/y unit of a page coordinate — 10 mil. Stated, not left to the reader to
#: infer from an A4 page (1170x825 units = 297x210 mm).
UNITS = "page-unit (10 mil)"

#: The explicit name on a flag. Markers may instead use Name or DEVICE.title.
FLAG_KEY = "Global Net Name"
#: The attribute key of a page **net label** (page scope).
LABEL_KEY = "NET"


def _text(value: Any) -> str:
    """The record field as the string it is; ``None`` becomes ``""``."""
    return "" if value is None else str(value)


def _is_pose_number(value: Any) -> bool:
    """A measured coordinate: a finite number, and not the bool ``True``/``False``.

    JSON ``true`` parses to a Python ``int``, but it is a flag, not a page
    position, so it must not be counted as a declared pose.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _page_keys(evidence: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Distinct ``(pageUuid, page)`` pairs of one net's evidence, sorted."""
    return sorted(
        {
            (_text(entry.get("pageUuid")), _text(entry.get("page")))
            for entry in evidence
        }
    )


def select_board_model(path: str | Path, board: str = ""):
    """Return one board model/ref, never a merged multi-board approximation."""
    project = build_project_model(path)
    titles = project.board_titles()
    if len(project.boards) > 1 and not board:
        raise ValueError(
            "this is a multi-board project; select --board explicitly: "
            + ", ".join(titles)
        )
    if board:
        matches = [
            item for item in project.boards
            if item.board.uuid == board or item.board.title == board
        ]
        if len(matches) != 1:
            raise ValueError(
                f"board {board!r} does not identify exactly one board; choices: "
                + ", ".join(titles)
            )
        selected = matches[0]
    elif project.boards:
        selected = project.boards[0]
    else:
        raise ValueError("the project contains no board model")
    return selected, selected.board


def flag_facts_from_board(board: BoardModel) -> dict[str, Any]:
    """Flag-only input to enrich_circuit_spec, for either archive or folder.

    Not a V4 page/pose product. Copy the native placements so downstream
    metadata edits cannot change the parser's evidence or select a symbol.
    """
    nets = []
    for row in board.flag_facts:
        fact = copy.deepcopy(row)
        fact['name'] = fact.pop('net')
        fact['scope'] = 'project'
        fact['crossPageConnectivityProven'] = False
        nets.append(fact)
    return {'nets': nets}


def read_v4_facts(path: str | Path, board: str = "") -> dict[str, Any]:
    """Read one ``.eprj3`` project (index file or folder) into evidence facts.

    Records come from :func:`~boardwise.parsers.eprj3.load_eprj3_text` — the one
    existing V4 container reader, y-flip included — and are decoded with
    :func:`~boardwise.parsers.epru_stream.iter_epru_records`. Document heads are
    used only to attribute a record to a page or a SYMBOL document; no second
    parser. Native flag evidence comes from the same selected board as the circuit.
    """

    selected_model, selected_board = select_board_model(path, board)
    flag_facts = {item['name']: item for item in flag_facts_from_board(selected_model)['nets']}
    selected_pages = set(selected_board.page_uuids)
    text, meta = load_eprj3_text(path)
    page_names = [_text(name) for name in (meta.get("pages") or [])]

    pages: list[dict[str, str]] = []
    net_evidence: dict[str, list[dict[str, Any]]] = {}
    net_order: list[str] = []
    symbols: dict[str, dict[str, Any]] = {}
    symbol_order: list[str] = []
    instance_symbols: dict[tuple[str, str], str] = {}
    instance_designators: dict[tuple[str, str], str] = {}
    instance_rows: list[dict[str, Any]] = []
    bus_counts = {"BUS": 0, "BUSENTRY": 0}

    current_page_uuid = ""
    current_page_name = ""
    page_seen = 0
    symbol_buffer: list[Any] = []

    def commit_symbol() -> None:
        """Turn the buffered SYMBOL document into one ``symbols`` entry."""
        nonlocal symbol_buffer
        if not symbol_buffer:
            return
        head = symbol_buffer[0].body or {}
        uuid = _text(head.get("uuid"))
        title = ""
        pins: dict[str, dict[str, str]] = {}
        pin_order: list[dict[str, str]] = []
        for record in symbol_buffer[1:]:
            body = record.body or {}
            if record.type == "META":
                if not title:
                    title = _text(body.get("title"))
                continue
            if record.type == "PIN":
                pin_id = _text(record.id)
                pin = {"number": "", "name": "", "pinType": ""}
                pins[pin_id] = pin
                pin_order.append(pin)
                continue
            if record.type != "ATTR":
                continue
            pin = pins.get(_text(body.get("parentId")))
            if pin is None:
                continue
            key = _text(body.get("key"))
            value = _text(body.get("value"))
            if key == "Pin Number":
                pin["number"] = value
            elif key == "Pin Name":
                pin["name"] = value
            elif key == "Pin Type":
                # Verbatim: no direction/electrical mapping happens here.
                pin["pinType"] = value
        if uuid and uuid not in symbols:
            symbols[uuid] = {"uuid": uuid, "title": title, "pins": pin_order}
            symbol_order.append(uuid)
        symbol_buffer = []

    for record in iter_epru_records(text):
        body = record.body or {}

        if record.type == "DOCHEAD":
            commit_symbol()
            doc_type = _text(body.get("docType"))
            if doc_type == "SCH_PAGE":
                page_uuid = _text(body.get("uuid"))
                page_name = (
                    page_names[page_seen] if page_seen < len(page_names) else ""
                )
                pages.append({"uuid": page_uuid, "name": page_name})
                current_page_uuid = page_uuid
                current_page_name = page_name
                page_seen += 1
            elif doc_type == "SYMBOL":
                symbol_buffer = [record]
            continue

        if record.type == "COMPONENT":
            part_id = _text(body.get("partId"))
            if part_id and current_page_uuid:
                instance = {
                    "partId": part_id,
                    "instanceId": _text(record.id),
                    "designator": "",
                    "symbolUuid": "",
                    "symbolTitle": "",
                    "pageUuid": current_page_uuid,
                    "page": current_page_name,
                    "rotation": body.get("rotation", 0),
                    "isMirror": bool(body.get("isMirror", False)),
                }
                # The record's own page pose, copied only when the COMPONENT
                # declares it. Two layers, one negation each, in this order:
                #   * V4 `up` file -> V3 stored frame: eprj3.load_eprj3_text
                #     flips the schematic y once and strips the marker (a file
                #     with no marker is `down` and is left as stored);
                #   * stored -> canvas: the shared schematic.page_y negates it
                #     once, which is the whole conversion this reader adds.
                # So x is copied verbatim and y is the stored value negated
                # once. An axis the record does not state stays absent so a
                # consumer can refuse instead of reading a fabricated 0 as a
                # measured pose.
                #
                # The join itself is **page**-scoped, never marker-scoped (604,
                # U-03): a COMPONENT with no `SCH_PAGE` head in front of it has
                # no page to belong to and is skipped below, and a markerless
                # record still becomes an instance — its file is simply `down`.
                for axis in ("x", "y"):
                    if axis in body:
                        instance[axis] = body[axis] if axis == "x" else page_y(body[axis])
                instance_rows.append(instance)
            continue

        if record.type == "BUS":
            bus_counts["BUS"] += 1
        elif record.type == "BUSENTRY":
            bus_counts["BUSENTRY"] += 1

        if symbol_buffer:
            symbol_buffer.append(record)

        if record.type != "ATTR":
            continue
        parent_id = _text(body.get("parentId"))
        key = _text(body.get("key"))
        value = _text(body.get("value"))
        if key == "Symbol" and parent_id:
            instance_symbols[(current_page_uuid, parent_id)] = value
        elif key == "Designator" and parent_id:
            instance_designators[(current_page_uuid, parent_id)] = value
        if key != LABEL_KEY or not value:
            continue
        if value not in net_evidence:
            net_evidence[value] = []
            net_order.append(value)
        net_evidence[value].append(
            {
                "kind": "label",
                "pageUuid": current_page_uuid,
                "page": current_page_name,
                "parentId": parent_id,
                "key": key,
                "value": value,
                "symbolUuid": "",
                "symbolTitle": "",
            }
        )

    commit_symbol()

    if selected_pages:
        pages = [page for page in pages if page["uuid"] in selected_pages]
        instance_rows = [
            instance for instance in instance_rows
            if instance["pageUuid"] in selected_pages
        ]
        net_evidence = {
            name: [entry for entry in evidence if entry["pageUuid"] in selected_pages]
            for name, evidence in net_evidence.items()
        }
        net_evidence = {name: evidence for name, evidence in net_evidence.items() if evidence}
        net_order = [name for name in net_order if name in net_evidence]

    # Do not derive a second flag inventory from GNN attributes. That would
    # miss title-only placements and promote ordinary parts with a GNN field.
    names = {p['uuid']: p['name'] for p in pages}
    by_instance = {}
    for name, fact in flag_facts.items():
        rows = [dict(r, page=names.get(r['pageUuid'], '')) for r in fact['evidence']]
        for r in rows:
            by_instance[r['pageUuid'], r['instanceId']] = r
        if name not in net_evidence:
            net_order.append(name)
        net_evidence[name] = rows + net_evidence.get(name, [])

    for instance in instance_rows:
        key = (instance["pageUuid"], instance["instanceId"])
        part_key = (instance["pageUuid"], instance["partId"])
        symbol_uuid = (by_instance[key]['symbolUuid'] if key in by_instance else
                       instance_symbols.get(key) or instance_symbols.get(part_key, ""))
        instance["designator"] = (
            instance_designators.get(key) or instance_designators.get(part_key, "")
        )
        instance["symbolUuid"] = symbol_uuid
        instance["symbolTitle"] = _text(symbols.get(symbol_uuid, {}).get("title"))

    if selected_pages:
        used_symbols = {
            _text(instance.get("symbolUuid"))
            for instance in instance_rows if instance.get("symbolUuid")
        }
        used_symbols.update(
            _text(entry.get("symbolUuid"))
            for evidence in net_evidence.values() for entry in evidence
            if entry.get("kind") == "flag" and entry.get("symbolUuid")
        )
        symbol_order = [uuid for uuid in symbol_order if uuid in used_symbols]

    nets: list[dict[str, Any]] = []
    for name in net_order:
        evidence = net_evidence[name]
        flags = [entry for entry in evidence if entry["kind"] == "flag"]
        # The flag decides scope/class/identity; it does not decide connectivity.
        deciding = flags[0] if flags else evidence[0]
        fact = flag_facts.get(name, {})
        nets.append(
            {
                "name": name,
                "scope": fact.get('scope', 'page'),
                "class": fact.get('class', ''),
                "symbolUuid": fact.get('symbolUuid', ''),
                "ambiguity": fact.get('ambiguity', []),
                "pageUuid": deciding["pageUuid"],
                "page": deciding["page"],
                "parentId": deciding["parentId"],
                "key": deciding["key"],
                "crossPageConnectivityProven": False,
                "evidence": evidence,
            }
        )

    # The container's meta describes the project; the fact document adds the
    # provenance a consumer needs to tell this product from an older one: who
    # wrote it, how many instances actually carry a measured pose, and in which
    # unit every x/y is expressed.
    meta = dict(meta)
    meta["generator"] = GENERATOR
    meta["units"] = UNITS
    meta["instancesWithPose"] = sum(
        1 for instance in instance_rows
        if _is_pose_number(instance.get("x")) and _is_pose_number(instance.get("y"))
    )

    return {
        "schema": SCHEMA,
        "source": str(Path(path)),
        "sourceBoard": {
            "uuid": _text(selected_board.uuid), "title": _text(selected_board.title),
        },
        "meta": meta,
        "pages": pages,
        "instances": instance_rows,
        "nets": nets,
        "symbols": [symbols[uuid] for uuid in symbol_order],
        "bus": {
            "recordCounts": dict(bus_counts),
            "memberSemanticsProven": False,
        },
        "notes": [
            "V4 shares the V3 record stream; this reader adds page/file attribution, "
            "not a V4-only semantic field.",
            "Pin Type is preserved verbatim and is not mapped to a direction or "
            "electrical function.",
            "A Global Net Name flag and a NET label of the same name are one name; "
            "the flag decides project scope/class, which does not prove the pages "
            "are electrically connected.",
            "BUS/BUSENTRY records are counted only; no bus member is extracted.",
        ],
    }


def power_rails(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Deep copies of the nets whose class is ``gnd`` or ``power``.

    A copy, so a draft built from these facts cannot mutate the evidence the
    report cites.
    """
    return [
        copy.deepcopy(net)
        for net in facts.get("nets", [])
        if net.get("class") in ("gnd", "power")
    ]


def signal_interfaces(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Deep copies of page-scope nets, with direction explicitly unclaimed.

    ``direction`` is a human/工单 fact: the evidence layer cannot derive it, so
    it is ``""`` and ``directionProvenance`` says the field is empty rather than
    letting a consumer read a missing direction as a known one.
    """
    interfaces: list[dict[str, Any]] = []
    for net in facts.get("nets", []):
        if net.get("scope") != "page":
            continue
        interface = copy.deepcopy(net)
        interface["direction"] = ""
        interface["directionProvenance"] = ""
        interfaces.append(interface)
    return interfaces


def open_questions(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """The unknowns these facts do **not** resolve, as ``{kind, detail}`` rows.

    Deterministic order: uncalibrated Pin Type values (sorted), BUS counts, then
    project-scope nets with evidence on more than one page (sorted by name), then
    any flag-symbol class disagreement. Nothing here is a pass: every row names
    the fact that is missing.
    """
    questions: list[dict[str, Any]] = []

    pin_type_counts: dict[str, int] = {}
    for symbol in facts.get("symbols", []):
        for pin in symbol.get("pins", []):
            pin_type = _text(pin.get("pinType"))
            if pin_type:
                pin_type_counts[pin_type] = pin_type_counts.get(pin_type, 0) + 1
    for pin_type in sorted(pin_type_counts):
        questions.append(
            {
                "kind": "pin-type-uncalibrated",
                "detail": (
                    f"Pin Type {pin_type!r} appears on {pin_type_counts[pin_type]} "
                    "pin(s); the code table is not calibrated, so the value is kept "
                    "verbatim and no direction or electrical function is claimed."
                ),
            }
        )

    bus = facts.get("bus") or {}
    record_counts = bus.get("recordCounts") or {}
    bus_total = sum(
        int(record_counts.get(name) or 0) for name in ("BUS", "BUSENTRY")
    )
    if bus_total:
        questions.append(
            {
                "kind": "bus-members-unproven",
                "detail": (
                    f"BUS={int(record_counts.get('BUS') or 0)}, "
                    f"BUSENTRY={int(record_counts.get('BUSENTRY') or 0)} records were "
                    "counted; bus member semantics are not proven and no member was "
                    "extracted."
                ),
            }
        )

    multi_page: list[tuple[str, list[tuple[str, str]]]] = []
    for net in facts.get("nets", []):
        if net.get("scope") != "project":
            continue
        keys = _page_keys(net.get("evidence") or [])
        if len(keys) > 1:
            multi_page.append((_text(net.get("name")), keys))
    for name, keys in sorted(multi_page):
        page_labels = sorted({page or uuid for uuid, page in keys})
        questions.append(
            {
                "kind": "cross-page-connectivity-unproven",
                "detail": (
                    f"Project-scope net {name!r} has evidence on {len(keys)} page(s) "
                    f"({', '.join(page_labels)}); a Global Net Name flag plus per-page "
                    "files does not prove those pages are electrically connected."
                ),
            }
        )

    for net in facts.get("nets", []):
        classes = sorted(
            {
                flag_class_from_title(_text(entry.get("symbolTitle")))
                for entry in net.get("evidence", [])
                if entry.get("kind") == "flag"
            }
            - {""}
        )
        if 'multiple-symbols' in net.get('ambiguity', []):
            questions.append({'kind': 'flag-symbol-ambiguous',
                              'detail': f"Net {net.get('name')!r} has multiple placed symbols; no redraw symbol selected."})
        if len(classes) > 1 or 'class-conflict' in net.get('ambiguity', []):
            questions.append(
                {
                    "kind": "net-class-conflict",
                    "detail": (
                        f"Net {net.get('name')!r} has flags whose symbol titles imply "
                        f"different classes ({', '.join(classes)}); the class is left "
                        "empty instead of choosing one."
                    ),
                }
            )

    return questions


def enrich_circuit_spec(
    facts: dict[str, Any], circuit: CircuitSpec,
) -> tuple[CircuitSpec, dict[str, Any]]:
    """Fill existing ``SpecNet.scope/cls`` from flag evidence, never from names.

    The circuit supplies every net and every member. This function only changes
    metadata on a net it can match exactly by name: a flag raises neutral
    ``signal`` to its symbol-proven class and ``page`` to ``project``. An
    existing non-default class or a scope the evidence would weaken is kept and
    recorded as a conflict. Unknown nets are never added, and the original
    object is left untouched.
    """
    enriched = copy.deepcopy(circuit)
    fact_by_name = {
        _text(net.get("name")): net for net in facts.get("nets", [])
    }
    report: dict[str, Any] = {
        "changes": [],
        "conflicts": [],
        "unmatchedFacts": [],
        "openQuestions": open_questions(facts),
    }

    for net in enriched.nets:
        fact = fact_by_name.get(net.id)
        if fact is None:
            continue
        evidence = copy.deepcopy(fact.get("evidence") or [])
        scope = _text(fact.get("scope"))
        if scope and net.scope != scope:
            before = net.scope
            if not before or (before == "page" and scope == "project"):
                net.scope = scope
                report["changes"].append({
                    "net": net.id, "field": "scope", "before": before,
                    "after": scope, "evidence": evidence,
                })
            else:
                report["conflicts"].append({
                    "net": net.id, "field": "scope", "kept": before,
                    "candidate": scope, "evidence": evidence,
                })

        net_class = _text(fact.get("class"))
        if net_class and net.cls != net_class:
            before = net.cls
            if before in ("", DEFAULT_NET_CLASS):
                net.cls = net_class
                report["changes"].append({
                    "net": net.id, "field": "class", "before": before,
                    "after": net_class, "evidence": evidence,
                })
            else:
                report["conflicts"].append({
                    "net": net.id, "field": "class", "kept": before,
                    "candidate": net_class, "evidence": evidence,
                })

    circuit_names = {net.id for net in enriched.nets}
    report["unmatchedFacts"] = sorted(
        name for name in fact_by_name if name not in circuit_names
    )
    return enriched, report


def _require_pose_metadata(facts: dict[str, Any]) -> dict[str, Any]:
    """The meta of a current product, or a named refusal for a legacy one.

    ``boardwise.v4-facts/1`` is the same schema id before and after poses and
    provenance were recorded, so an old document cannot be told apart from a
    project whose parts declare no pose. Only documents that *claim* this schema
    are checked; anything else keeps whatever behaviour it had.
    """
    if _text(facts.get("schema")) != SCHEMA:
        return {}
    meta = facts.get("meta") or {}
    if _text(meta.get("generator")) and "instancesWithPose" in meta:
        return meta
    raise ValueError(
        "legacy boardwise.v4-facts/1 product: it has no meta.generator / "
        "meta.instancesWithPose, so this reader cannot tell a project whose "
        "parts declare no pose from an old file that never recorded poses. "
        "Regenerate it with `draw v4-facts` from the current boardwise before "
        "deriving presentation evidence."
    )


def presentation_evidence(facts: dict[str, Any]) -> dict[str, Any]:
    """Build a page-evidence sidecar, not a PresentationSpec or module guess.

    A page is an attribution boundary, not a functional island. Each group keeps
    the instances and net evidence physically declared on that page, so an AI or
    engineer can propose modules without mistaking same-named evidence on two
    pages for proven cross-page connectivity or a functional assignment.

    A legacy fact document — same schema, no generator/pose count — is refused by
    name: deriving from it would report "no instance has a pose" for a project
    that merely predates the field.
    """
    source_meta = _require_pose_metadata(facts)
    groups: list[dict[str, Any]] = []
    for page in facts.get("pages", []):
        page_uuid = _text(page.get("uuid"))
        page_name = _text(page.get("name"))
        instances = [
            copy.deepcopy(instance)
            for instance in facts.get("instances", [])
            if _text(instance.get("pageUuid")) == page_uuid
        ]
        nets: list[dict[str, Any]] = []
        for net in facts.get("nets", []):
            evidence = [
                copy.deepcopy(entry)
                for entry in net.get("evidence", [])
                if _text(entry.get("pageUuid")) == page_uuid
            ]
            if not evidence:
                continue
            deciding = evidence[0]
            nets.append({
                "name": _text(net.get("name")),
                "scope": _text(net.get("scope")),
                "class": _text(net.get("class")),
                "pageUuid": page_uuid,
                "page": page_name,
                "parentId": _text(deciding.get("parentId")),
                "key": _text(deciding.get("key")),
                "crossPageConnectivityProven": False,
                "evidence": evidence,
            })
        groups.append({
            "pageUuid": page_uuid,
            "page": page_name,
            "instances": instances,
            "nets": nets,
        })
    return {
        "schema": "boardwise.v4-presentation-evidence/1",
        "source": _text(facts.get("source")),
        "sourceMeta": {
            key: source_meta[key]
            for key in ("generator", "units", "instancesWithPose")
            if key in source_meta
        },
        "pageGroups": groups,
        "openQuestions": open_questions(facts),
        "notes": [
            "A page group is an attribution boundary, not a functional island "
            "or a module declaration. AI/engineer judgement is still required.",
            "Instances keep identity and pose: x/y are not inferred — x is copied "
            "verbatim and y uses the shared _page_y canvas conversion exactly once. "
            "That conversion is the second of two layers: eprj3.load_eprj3_text has "
            "already flipped a V4 `up` file's schematic y once into the V3 stored "
            "frame (and stripped the marker; no marker means `down`), so page_y "
            "negates the stored y once into canvas and this reader adds no further "
            "flip. An undeclared coordinate stays absent rather than becoming 0, "
            "and rotation/mirror are copied verbatim. " + UNITS + " is the unit of "
            "every x/y, as sourceMeta.units repeats from the fact document.",
            "Same-named evidence on multiple pages does not prove cross-page "
            "connectivity; every page group's flag is explicitly unproven.",
        ],
    }


def presentation_seed_from_facts(
    facts: dict[str, Any], circuit: CircuitSpec,
) -> tuple[PresentationSpec, dict[str, Any]]:
    """Return a page-grouped seed for the existing islands proposal, no verdict.

    The temporary modules only hold parts that the CircuitSpec actually has.
    ``islands`` stays ``None`` so the existing propose/apply judgement path, not
    this seed, decides the functional partition. No role, core, flow or branch
    order is inferred from page membership.
    """
    circuit_parts = set(circuit.part_ids())
    modules: list[PresentationModule] = []
    report_modules: list[dict[str, Any]] = []
    unassigned: list[str] = []
    for page in facts.get("pages", []):
        page_uuid = _text(page.get("uuid"))
        page_name = _text(page.get("name"))
        parts: list[str] = []
        for instance in facts.get("instances", []):
            if _text(instance.get("pageUuid")) != page_uuid:
                continue
            designator = _text(instance.get("designator"))
            if designator in circuit_parts:
                parts.append(designator)
            else:
                unassigned.append(_text(instance.get("partId")) or designator)
        if not parts:
            continue
        module_id = f"page-{len(modules) + 1}"
        parts = sorted(parts)
        modules.append(PresentationModule(id=module_id, parts=parts, role="unassigned"))
        report_modules.append({
            "id": module_id, "pageUuid": page_uuid, "page": page_name,
            "parts": parts,
        })
    if not modules:
        raise ValueError("no V4 instance matches a CircuitSpec part; no seed to propose")
    questions = open_questions(facts)
    if unassigned:
        questions.append({
            "kind": "instances-not-in-circuit",
            "detail": (
                "Instance(s) not represented in the CircuitSpec were left out of "
                "the page-grouped seed: " + ", ".join(sorted(unassigned))
            ),
        })
    return PresentationSpec(modules=modules), {
        "modules": report_modules,
        "openQuestions": questions,
        "unassignedInstances": sorted(unassigned),
    }


def with_instance_poses(
    profiles: dict[str, Any], facts: dict[str, Any], circuit: CircuitSpec,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Add V4 instance poses to a profile book without inventing text geometry.

    Rotation/mirror is an instance fact, not a new text or pin measurement. The
    report therefore keeps ``geometryVerified=False`` and requires the compiler
    and lint to re-prove the drawing. Existing poses and profile objects are
    preserved; only missing, explicitly observed poses are appended.
    """
    instances = {
        _text(instance.get("designator")): instance
        for instance in facts.get("instances", [])
        if instance.get("designator")
    }
    out = copy.deepcopy(profiles)
    additions: list[dict[str, Any]] = []
    unmatched: list[str] = []
    missing_instances: list[str] = []
    for part in circuit.parts:
        profile = out.get(part.symbol_ref)
        if profile is None:
            unmatched.append(part.id)
            continue
        instance = instances.get(part.id)
        if instance is None:
            missing_instances.append(part.id)
            continue
        rotation = int(instance.get("rotation", 0))
        if rotation not in (0, 90, 180, 270):
            raise ValueError(f"unsupported instance rotation {rotation!r} on {part.id}")
        pose = SymbolPose(rotation=rotation, mirror=bool(instance.get("isMirror")))
        if pose in profile.poses:
            continue
        profile.poses.append(pose)
        profile.notes.append(
            f"instance pose evidence: {part.id} rotation={rotation} "
            f"mirror={pose.mirror}; text/pin geometry is not re-measured"
        )
        additions.append({
            "part": part.id, "symbolRef": part.symbol_ref,
            "rotation": rotation, "mirror": pose.mirror,
            "pageUuid": _text(instance.get("pageUuid")),
        })
    return out, {
        "addedPoses": additions,
        "unmatchedProfiles": sorted(unmatched),
        "missingInstances": sorted(missing_instances),
        "geometryVerified": False,
    }
