"""Read-only, board-local DC path evidence for review and checkup.

Discovery proposes the endpoints. The declared-path engine owns continuity,
the path witnesses and independent opens. Keep design intent out of the graph.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, replace

from ..core.model import DesignModel, ProjectModel, is_ground_net
from ..core.netlist import NetlistView, PinRef
from ..core.partkind import classify_part
from ..core.parts import PartLibrary
from ..core.values import parse_resistance_ohms
from ..rules.facts import read_default_library
from . import powerbudget, powerfacts, powerpcb, powerconversion, powermodules, powerevents
from .powerroles import discover_power, operating_evidence, source_declarations
from .powersources import build_group, render_group
from .protection import analyze_protection, operating_routes, operating_traces
from .reviewfront import _text


SCHEMA = "boardwise.powerReview/1"
LIMITS = (
    "按板内直流稳态分析，每次只断开一件，其余器件保持原状态。",
    "分别从各入口推演，不穿过稳压器、跨板接口或未建模器件。",
    "通路只说明模型内连通性。实际带载、保护范围、熔断条件和动作时间另行核实。",
)
_COVERAGE = {"lost": "series", "retained": "bypass", "unknown": "unknown", "absent": "absent"}
_DEFAULT = object()


def _regions(links, nets):
    """Partition before projection. Include open links so absent loads stay visible."""
    adj = defaultdict(set)
    for link in links:
        for net in link["nets"]:
            if net:
                adj[net].update(n for n in link["nets"] if n)
    seen = set()
    for start in sorted(set(nets) | set(adj)):
        if not start or start in seen:
            continue
        region = set()
        todo = [start]
        while todo:
            node = todo.pop()
            if node not in region:
                region.add(node)
                todo.extend(adj[node] - region)
        seen.update(region)
        yield region


def _on_route(links, start, end, opened=None):
    """Refs on *some simple* start/end path, including parallel alternatives.

    An edge belongs iff it shares a biconnected block with a temporary
    end-to-start edge. A dangling sibling fuse is not a bypass. Parent edges
    are identified by ref, not by net pair. The caller bounds region size.
    """
    graph = defaultdict(list)
    for link in links:
        if link["ref"] == opened or link["state"] == "open":
            continue
        a, b = link["nets"]
        if a and b and a != b:
            graph[a].append((b, link["ref"]))
            graph[b].append((a, link["ref"]))
    if start == end:
        return set()
    marker = object()
    graph[start].append((end, marker))
    graph[end].append((start, marker))
    depth, stack, route = {}, [], set()

    def visit(net, parent):
        depth[net] = low = len(depth)
        for other, ref in graph[net]:
            if ref == parent:
                continue
            if other not in depth:
                cut = len(stack)
                stack.append(ref)
                below = visit(other, ref)
                low = min(low, below)
                if below >= depth[net]:
                    if marker in stack[cut:]:
                        route.update(stack[cut:])
                    del stack[cut:]
            elif depth[other] < depth[net]:
                stack.append(ref)
                low = min(low, depth[other])
        return low

    visit(start, None)
    route.discard(marker)
    return route


def _projection(model, links, source, loads):
    selected = defaultdict(set)
    for endpoint in [source, *loads]:
        pin = PinRef.parse(endpoint.pin)
        selected[pin.designator].add(pin.number)
    refs = {link["ref"] for link in links}
    if refs.intersection(selected):
        raise ValueError("同一器件同时被识别为端点和串接件")
    parts = {}
    for link in sorted(links, key=lambda x: x["ref"]):
        ref = link["ref"]
        part = model.components[ref]
        if link["kind"] == "controlled":
            # Project one real pad per equipotential terminal into the existing
            # two-terminal engine. Never offer it gate, enable or ground pins.
            pins = [p for p in part.pins if f"{ref}.{p.number}" in link["pins"]]
            if len(pins) != 2:
                raise ValueError(f"{ref} 通流脚缺失或重复")
            part = replace(part, pins=pins)
        parts[ref] = part
    for ref, numbers in selected.items():
        part = model.components[ref]
        pins = [p for p in part.pins if str(p.number) in numbers]
        if len(pins) != len(numbers):
            raise ValueError(f"{ref} 引脚缺失或重复")
        parts[ref] = replace(part, pins=pins)
    repeats = set(model.duplicate_designators) | set(model.cross_page_designators)
    if repeats.intersection(parts):
        raise ValueError("板内位号重复 " + ", ".join(sorted(repeats.intersection(parts))))
    view = NetlistView.from_model(DesignModel(components=parts, unproven_nets=model.unproven_nets))
    spec = {
        "source": source.pin, "loads": [load.pin for load in loads],
        "states": {x["ref"]: x["state"] for x in links if x["state"] != "unknown"},
    }
    return view, spec


def _material_options(links, start, end, opened):
    """Contract definite continuity so a shorted-out option cannot be a question."""
    fixed = [x for x in links if x["state"] == "closed" and x["ref"] != opened]
    nets = [n for link in links for n in link["nets"] if n]
    regions = _regions(fixed, [start, end, *nets])
    compressed = {net: i for i, region in enumerate(regions, 1) for net in region}
    switches = [{**x, "nets": [compressed.get(n) for n in x["nets"]]} for x in links
                if x["state"] == "unknown" and x["ref"] != opened]
    return _on_route(switches, compressed[start], compressed[end])


def _coverage(links, start, end, result, fuses, possible):
    """Distinguish continuity after an open from a demonstrated bypass.

    A known, independent feed can survive opening a fuse on an optional
    branch. The fuse has to be on a confirmed route to claim a bypass.
    Recheck membership after each individual change of state as well.
    """
    coverage = {ref: _COVERAGE[result["faults"][ref]["impact"]] for ref in fuses}
    if "bypass" not in coverage.values():
        return coverage
    fixed = _on_route([x for x in links if x["state"] == "closed"], start, end)
    for ref, link in fuses.items():
        a, b = link["nets"]
        if a != b and ref not in fixed and coverage[ref] == "bypass":
            coverage[ref] = "unknown" if ref in possible else "off_route"
    return coverage


def _branch_options(links, start, end, fuses, candidates):
    """Which individual switches can change membership of any candidate fuse?

    Connectivity is already known. Contracting closed edges here would also
    collapse the fuse itself. Compare only route membership, not fault trials.
    """
    refs = sorted(candidates)
    if len(refs) > 8:
        return None
    fixed = [x for x in links if x["state"] == "closed"]
    optional = {x["ref"]: x for x in links if x["ref"] in candidates}
    table = []
    for mask in range(1 << len(refs)):
        active = fixed + [optional[r] for i, r in enumerate(refs) if mask & (1 << i)]
        table.append(fuses & _on_route(active, start, end))
    return {r for i, r in enumerate(refs) if any(
        row != table[mask ^ (1 << i)] for mask, row in enumerate(table))}


def _control_options(blocked, region):
    """Add only hypothetical edges to the question search, never to a witness."""
    options = []
    for ref, terminals in blocked.items():
        pins = sorted(region & terminals)
        if len(pins) < 2:
            continue
        # A private star node avoids a quadratic set of pin combinations on a
        # relay whose contact pairing is unknown. Distinct edge IDs are needed.
        common = "\0device." + ref
        for index, net in enumerate(pins):
            options.append({"ref": (ref, index), "state": "unknown", "nets": [common, net]})
    return options


def _assembly_faults(faults, links):
    # Opening a non-fitted link is inapplicable. Keep the electrical reading.
    for ref, link in links.items():
        if link["state"] == "open" or (link["state"] == "unknown" and link["kind"] == "jumper"):
            fault = faults[ref]
            fault["continuity"] = fault["impact"]
            fault["impact"] = "absent" if link["state"] == "open" else "unknown"
            fault["assembly"] = link["state"]


def _label_trial(trial, controls, links):
    for reading in [trial["before"], *(f["after"] for f in trial["faults"].values())]:
        reading["gaps"] = ["device." + gap[7:] if gap.startswith("states.") and gap[7:] in controls
                           else gap for gap in reading["gaps"]]
    _assembly_faults(trial["faults"], links)


def _inlet_routes(model, links, source, targets):
    view, spec = _projection(model, links, source, targets)
    by_ref = {link["ref"]: link for link in links}
    controls = {ref for ref, link in by_ref.items() if link["kind"] == "controlled"}
    entries = {p: state for x in links if "operating" in x for p, state in x["operating"]["entries"].items()}
    routes = operating_routes(view, spec, entries)
    for trial in routes.values():
        _label_trial(trial, controls, by_ref)
    return routes


def _scenario(traces, load, inlet, controls, links, refs):
    scenario = {"schema": "boardwise.powerOperating/1", "devices": sorted(refs)}
    for direction, by_load in traces.items():
        trial = by_load[load.pin]
        before, faults = trial["before"], trial["faults"]
        _label_trial(trial, controls, links)
        faults[inlet] = {"impact": {"reachable": "lost", "unknown": "unknown", "absent": "absent"}[before["status"]],
                         "after": {"status": "absent", "nets": [], "steps": [], "gaps": []}}
        scenario[direction] = trial
    return scenario


def _paths(model, links, source, loads, ask, competition, options):
    view, spec = _projection(model, links, source, loads)
    results = analyze_protection(view, spec)["loads"]
    by_ref = {link["ref"]: link for link in links}
    controls = {ref for ref, link in by_ref.items() if link["kind"] == "controlled"}
    evidence = {x["ref"]: x["operating"] for x in links if "operating" in x}
    traces = None
    uncertain = {ref for ref, link in by_ref.items() if link["state"] == "unknown"}
    # Conditional fault trials change one state and never overwrite the observation.
    trials = {}

    def state_key(ref):
        return ("device." if ref in controls else "states.") + ref

    def trial(ref, state):
        if (ref, state) not in trials:
            variant = {**spec, "states": {**spec["states"], ref: state}}
            trials[ref, state] = analyze_protection(view, variant)["loads"]
        return trials[ref, state]

    paths = []
    for load in loads:
        observation = results[load.pin]
        before = observation["before"]
        relevant = _on_route(links, source.net, load.net)
        faults = observation["faults"]
        readings = [(None, before)] + [(k, f["after"]) for k, f in faults.items()]
        if controls:
            for _, reading in readings:
                reading["gaps"] = [state_key(g[7:]) if g.startswith("states.") else g for g in reading["gaps"]]
        device_gaps = set()
        if options:
            # A switch may restore an interrupted path, but cannot invalidate
            # a demonstrated path. Re-evaluate this separately for each open.
            for opened, reading in readings:
                if reading["status"] == "reachable":
                    continue
                possible = _material_options(links + options, source.net, load.net, opened)
                devices = sorted({item[0] for item in possible if isinstance(item, tuple)})
                if not devices:
                    continue
                device_gaps.update(devices)
                reading["status"] = "unknown"
                reading["gaps"].extend("device." + ref for ref in devices)
                reading["gaps"].extend(state_key(ref) for ref in sorted(
                    r for r in possible if isinstance(r, str) and state_key(r) not in reading["gaps"]))
            for fault in faults.values():
                if "unknown" in (before["status"], fault["after"]["status"]):
                    fault["impact"] = "unknown"
        # A direct net tie across both fuse pins needs no conducting link.
        route_nets = {source.net, load.net}
        for ref in relevant:
            route_nets.update(by_ref[ref]["nets"])
        physical = relevant
        if before["status"] == "absent":
            physical = _on_route([{**x, "state": "closed"} for x in links], source.net, load.net)
        fuses = {}
        for ref, link in by_ref.items():
            if link["kind"] != "fuse":
                continue
            a, b = link["nets"]
            if ref in physical or (a == b and a in route_nets):
                fuses[ref] = link
        protections = _coverage(links, source.net, load.net, observation, fuses, relevant)
        gaps = set()
        conditional = {ref for ref in protections if protections[ref] == "unknown"
                       and faults[ref]["impact"] == "retained"}
        if conditional:
            branch = _branch_options(links, source.net, load.net, conditional, relevant & uncertain)
            if branch is None:
                for ref in sorted(conditional):
                    key = f"branch.{ref}.{load.pin}"
                    gaps.add(key)
                    ask(key, ref, f"候选开关组合超过推演上限，请确认 {ref} 所在支路是否向 {load.pin} 供电")
            else:
                gaps.update(state_key(r) for r in branch)
        for opened, reading in readings:
            if reading["status"] != "unknown" or (opened is not None and opened not in relevant):
                continue
            gaps.update(g for g in reading["gaps"] if not g.startswith("states.")
                        and not (g.startswith("device.") and g[7:] in controls))
            # The engine returns one witness. Parallel unresolved straps can
            # each change the result, including ones not on that witness.
            if any(g.startswith(("states.", "device.")) for g in reading["gaps"]):
                possible = _material_options(links + options, source.net, load.net, opened)
                gaps.update(state_key(ref) for ref in possible if isinstance(ref, str))
        for endpoint, label in ((source, "供电入口"), (load, "负载供电脚")):
            if not endpoint.certain:
                gaps.add("role." + endpoint.pin)
                ask("role." + endpoint.pin, endpoint.pin, f"请确认 {endpoint.pin} 是否为{label}")
        competing = bool(competition) and before["status"] != "absent"
        refused = competing and competition == "confirmed"
        conditions = {}
        for gap in sorted(gaps):
            if refused and gap.startswith(("states.", "device.")):
                continue
            if gap.startswith("states.") or (gap.startswith("device.") and gap[7:] in controls):
                ref = gap[7:]
                if ref in controls:
                    a, b = by_ref[ref]["pins"]
                    if ref in evidence:
                        ask(gap, ref, f"请核实 {a} 与 {b} 的实际工况。" + evidence[ref]["basis"])
                    else:
                        ask(gap, ref, f"请核实 {a} 与 {b} 在本工况下的通流条件和反向阻断能力")
                else:
                    ask(gap, ref, f"请确认 {ref} 在本工况是否装配并导通")
                if not device_gaps and len(uncertain) <= 8 and len(links) * len(loads) <= 512:
                    outcomes = {}
                    for state in ("open", "closed"):
                        result = trial(ref, state)[load.pin]
                        variant = [{**x, "state": state} if x["ref"] == ref else x for x in links]
                        possible = relevant if state == "closed" else _on_route(variant, source.net, load.net)
                        outcomes[state] = {
                            "before": result["before"]["status"],
                            "protections": _coverage(variant, source.net, load.net, result, fuses, possible),
                        }
                    if outcomes["open"] != outcomes["closed"]:
                        conditions[ref] = outcomes
            elif gap.startswith("device."):
                ref = gap[7:]
                ask(gap, ref, f"请核实 {ref} 的通流端、开关状态及反向通路")
            elif not gap.startswith(("role.", "branch.")):
                ask(gap, gap, f"请核实 {gap} 的接线及其网络归属")
        if competing:
            gaps.add("sources." + load.pin)
        if refused:
            ask("sources." + load.pin, load.pin, f"请确认给 {load.pin} 供电的入口及其同时导通工况")
        uncertain_role = not source.certain or not load.certain or competing
        if uncertain_role:
            protections = dict.fromkeys(protections, "unknown")
            conditions = {}
        _assembly_faults(faults, by_ref)
        # Disconnecting this source is a single fault as well. No claim about
        # alternate sources is possible when source direction is unresolved.
        inlet = source.pin.rpartition('.')[0]
        loss = "unknown" if uncertain_role or before["status"] == "unknown" else (
            "lost" if before["status"] == "reachable" else "absent")
        faults[inlet] = {"impact": loss, "after": {
            "status": "unknown" if loss == "unknown" else "absent", "nets": [], "steps": [],
            "gaps": sorted(gaps) if loss == "unknown" else [],
        }}
        for ref in sorted({option["ref"][0] for option in options}):
            # The passive witness already excludes every controlled switch.
            known = before["status"] == "reachable" and not uncertain_role
            faults[ref] = {"impact": "retained" if known else "unknown", "after": dict(before)}
        # Raw open observations include upstream and sibling loads. Only path
        # members in `protections` count as a protection bypass to investigate.
        fuse_opens = {ref: "reject" if refused else "unknown" if uncertain_role else
                      protections.get(ref, _COVERAGE[faults[ref]["impact"]])
                      for ref, link in by_ref.items() if link["kind"] == "fuse"}
        paths.append({
            "source": source.pin, "load": load.pin, "before": before,
            "protections": protections, "fuse_opens": fuse_opens,
            "faults": faults, "gaps": sorted(gaps), "conditions": conditions,
            "state": "rejected" if refused else "partial" if gaps else "assessed",
        })
        applied = relevant.intersection(evidence)
        if applied and not uncertain_role and not options:
            if traces is None:
                entries = {pin: state for item in evidence.values() for pin, state in item["entries"].items()}
                traces = operating_traces(view, spec, entries)
            paths[-1]["operating"] = _scenario(traces, load, inlet, controls, by_ref, applied)
    return paths


def _board(model, library, pcb=None, intent=None, scoped=True):
    roles = discover_power(model, library=library if library is not None else PartLibrary())
    identity = getattr(model, "board", None)
    links = []
    gaps = list(roles.gaps)
    if library is None:
        gaps.append("器件库不可读，缺少角色核验依据")
    questions, paths = {}, []

    def ask(key, target, request):
        questions[key] = {"key": key, "target": target, "request": request}

    for link in roles.links:
        pins = model.components[link.ref].pins
        if len(pins) != 2:
            gaps.append(f"{link.ref} 引脚数不适用两端模型")
            continue
        links.append({**asdict(link), "nets": [(p.net or "").strip() for p in pins],
                      "pins": [f"{link.ref}.{p.number}" for p in pins]})
    endpoints = [*roles.sources, *roles.loads]
    for pin, explanation in roles.conflicts.items():
        gaps.append(explanation)
        ask("annotation." + pin, pin, f"请核对 {pin} 的引脚标注和实际网络，{explanation}")
    # Never traverse a ground link as a positive rail. Preserve the component
    # and the reason even when a conflicting label prevented source discovery.
    isolated = [link for link in links if any(is_ground_net(n) for n in link["nets"])]
    links = [link for link in links if link not in isolated]
    for link in isolated:
        gaps.append(f"{link['ref']} 连接地网，不纳入正向通路推演")
    power_nets = {x.net for x in endpoints}
    for link in links:
        if link["kind"] != "unknown":
            power_nets.update(link["nets"])
    for link in links:
        if link["state"] != "unknown" or link["kind"] != "unknown":
            continue
        part = model.components[link["ref"]]
        ohms = parse_resistance_ohms(part.value) if part.value else None
        if (ohms is not None and ohms > 0 and set(link["nets"]) <= power_nets
                and classify_part(part, library=library).kind == "resistor"):
            link.update(kind="resistor", state="closed",
                        basis=f"标称 {ohms:g} Ω，按已装电阻的有限直流通路计算，压降及带载能力未核实")
    for endpoint in endpoints:
        if not endpoint.net:
            gaps.append(f"{endpoint.pin} 未读到网络")
    for link in links:
        if not all(link["nets"]):
            gaps.append(f"{link['ref']} 接线不完整")
    # Device terminals identify a possible connection, never a known rail or
    # an excuse to classify a nearby signal resistor as a supply link.
    modes = operating_evidence(model, roles.controls, library)
    for link in roles.controls:
        row = asdict(link)
        if link.ref in modes:
            row["operating"] = modes[link.ref]
        links.append(row)
    source_index, load_index, link_index = defaultdict(list), defaultdict(list), defaultdict(list)
    for endpoint in roles.sources:
        source_index[endpoint.net].append(endpoint)
    for endpoint in roles.loads:
        load_index[endpoint.net].append(endpoint)
    for link in links:
        link_index[next(filter(None, link["nets"]), "")].append(link)
    retained = list(isolated)
    groups = []
    fields, facts, fact_gaps = powerfacts.collect(model, roles, library)
    stages = powerconversion.identify(model, roles, facts)
    event_data = powerevents.declarations(model)
    plans = []
    for ref in sorted(stages.keys() | event_data.keys()):
        fields.setdefault(ref,{})
    for i, reason in enumerate(fact_gaps):
        ask(f'fact.{i}', reason.split()[0], reason)
    known = {p.pin.rpartition('.')[0] for p in endpoints} | {x['ref'] for x in links}
    uncertain = powerbudget.uncertain_nets(model, fields, known) if fields else {}
    budget_regions, budget_gaps, covered = [], list(fact_gaps), set()
    pending = []
    load_counts = Counter(x.pin.rpartition('.')[0] for x in roles.loads)
    ambiguous = {ref for ref, count in load_counts.items() if count > 1}
    declared = source_declarations(model)
    source_nets = defaultdict(set)
    for endpoint in roles.sources:
        source_nets[endpoint.pin.rpartition('.')[0]].add(endpoint.net)
    unmapped = declared - source_nets.keys()
    for ref in sorted(unmapped):
        gaps.append(f"{ref} 有供电工况声明，未定位可信的入口引脚")
        ask("source." + ref, ref, f"请核实 {ref} 的正极、地脚及入口网络")
    blocked = {p.net for ref in unmapped for p in model.components[ref].pins if p.net}
    # Opaque contacts can still weaken an answer within a region. Only
    # identified terminal pairs above are allowed to connect regions.
    for region in _regions(links, [x.net for x in endpoints if x.net]):
        keys = sorted(region)
        sources = [x for net in keys for x in source_index[net]]
        loads = [x for net in keys for x in load_index[net]]
        local = [x for net in keys for x in link_index[net]]
        fuses = [x["ref"] for x in local if x["kind"] == "fuse"]
        if not (sources or loads or fuses):
            continue
        retained.extend(local)
        refs = {s.pin.rpartition('.')[0] for s in sources}
        requested = bool(declared & refs)
        local_refs = refs | {p.pin.rpartition('.')[0] for p in loads} | {x['ref'] for x in local}
        quantify = bool(fields and local_refs.intersection(fields))
        options = _control_options(roles.opaque_contacts, region) if fuses or requested or quantify else []
        group = None
        if requested and len(refs) < 2:
            gaps.append(f"{min(region)} 所在区域仅识别到一个入口，未推演多源工况")
        if requested and len(refs) >= 2:
            try:
                if options:
                    raise ValueError("存在未配对触点，无法确定入口间连通性")
                if blocked & region or any(len(source_nets[ref]) != 1 for ref in refs):
                    raise ValueError("入口与供电网络未能一一对应")
                group = build_group(model, local, sources, loads, _inlet_routes, ask)
                groups.append(group)
            except ValueError as exc:
                gaps.append(f"{min(region)} 所在区域无法推演多源工况，{exc}")
        if quantify:
            covered.update(local_refs)
            try:
                missing = sorted({ref for net in region for ref in uncertain.get(net, ())})
                if missing:
                    raise ValueError('位号、端点或网络未证，无法汇总 ' + '、'.join(missing))
                if options or blocked & region or any(len(source_nets[r]) != 1 for r in refs):
                    raise ValueError('未配对触点或入口与网络对应不明')
                pending.append((min(region), sources, loads, local, group))
            except ValueError as exc:
                budget_gaps.append(f'{min(region)} 无法核算，{exc}')
        if not sources or not loads:
            if sources or loads or fuses:
                label = "、".join([*fuses, *(x.pin for x in sources + loads)])
                missing = "入口和负载" if not (sources or loads) else "入口" if not sources else "负载"
                gaps.append(f"{label} 未识别到{missing}")
                if fuses:
                    ask("endpoint." + fuses[0], label, f"请指明 {label} 所在支路的{missing}引脚")
            continue
        # Bound the independent-open cross product, never silently sample it.
        if len(local) + len(options) > 128 or len(sources) * len(loads) * (1 + len(local)) > 8192:
            gaps.append(f"{min(region)} 所在区域超出逐项推演上限，未推演 {len(loads)} 个负载")
            continue
        possible_regions = list(_regions([x for x in local if x["state"] != "open"], keys))
        rivals = {}
        for part in possible_regions:
            candidates = {(s.pin.rpartition('.')[0], s.net) for s in sources if s.net in part}
            if len(candidates) > 1:
                confirmed = {(s.pin.rpartition('.')[0], s.net) for s in sources if s.net in part and s.certain}
                rivals.update(dict.fromkeys(part, "confirmed" if len(confirmed) > 1 else "possible"))
        for source in sources:
            try:
                paths.extend(_paths(model, local, source, loads, ask, rivals.get(source.net), options))
            except ValueError as exc:
                gaps.append(f"{source.pin} 无法唯一定位通路，{exc}")
    geometry = powerpcb.inspect_paths(model, pcb, paths, fields, facts) if pcb and paths else None
    for name, sources, loads, local, group in pending:
        try:
            budget_regions.append(powerbudget.analyze_region(
                model, fields, sources, loads, local, group, _inlet_routes, _on_route, ambiguous, plans=plans))
        except ValueError as exc:
            budget_gaps.append(f'{name} 无法核算，{exc}')
    for group in groups:
        for pin in group["before"]["loads"]:
            questions.pop("sources." + pin, None)
    switched = powermodules.controlled_outputs(model,roles,library)
    modules = powermodules.inspect(model,roles,library,intent,scoped,ask,switched)
    has_intent = modules['blocks'] or any(d['intent']!='undeclared' for d in modules['devices'].values())
    if (not has_intent and not fields and not endpoints and not modules.get('signal_ports')
            and not any(link["kind"] == "fuse" for link in retained) and not gaps):
        return None
    budget_gaps.extend(f'{ref} 有定量声明，未匹配供电端点或串接件' for ref in fields.keys() - covered)
    unresolved_opens = {x["ref"]: {load.pin: "unknown" for load in roles.loads if load.net in x["nets"]}
                        for x in isolated if x["kind"] == "fuse"}
    conversion = powerconversion.analyze(stages,plans,fields,ambiguous) if stages else None
    events = powerevents.analyze(stages,plans,fields,ambiguous,event_data) if plans else None
    demands = powerfacts.demand_evidence(model,roles,fields,library,switched.values())
    # Report a proven aggregate only when the route accounts for every load.
    ports = {row['net'] for row in demands.values() if row.get('scope')=='port'}
    for region in budget_regions:
        maximum = region.get('cases',{}).get('before',{}).get('maximum',{})
        for pin, row in maximum.get('sources',{}).items():
            demand = demands.get(pin,{})
            route_nets = {demand.get('net')} | {demands.get(p,{}).get('net') for p in row.get('loads',[])}
            route_nets.update(n for l in links if l['ref'] in maximum['segments'] for n in l['nets'])
            if (demand.get('scope')=='rail' and not (ports & route_nets) and maximum.get('status')=='within'
                    and row.get('current_a') is not None):
                demand.update(missing_current=False,peak_a=row['current_a'],basis='按当前分区已核实的最大同时负载求和')
    if conversion:
        for ref,stage in conversion['cases']['before']['maximum']['stages'].items():
            pin = stages[ref]['input']
            if pin in demands and stage['input_a'] is not None and stage['status']!='over':
                demands[pin].update(missing_current=False,peak_a=stage['input_a'],basis='转换级在最大需求下的条件输入电流')
    return {
        "board": getattr(identity, "title", ""), "boardUuid": getattr(identity, "uuid", ""),
        **({'conversion':conversion} if conversion else {}),
        **({'events':events} if events else {}),
        **({'demand_evidence':demands} if demands else {}),
        **({'modules':modules} if modules['devices'] or modules['blocks'] else {}),
        "sources": [asdict(x) for x in roles.sources], "loads": [asdict(x) for x in roles.loads],
        "links": retained, "paths": paths, "unresolved": sorted(set(gaps)),
        "conflicts": roles.conflicts, "unresolved_opens": unresolved_opens,
        "questions": list(questions.values()),
        **({'pcb':geometry} if geometry else {}),
        **({"budget": powerbudget.summarize(budget_regions, budget_gaps, fields, facts)} if fields or fact_gaps else {}),
        **({"multi_source": groups} if groups else {}),
        **({"source_declarations": sorted(declared)} if declared else {}),
    }


def power_review(model, *, library=_DEFAULT, pcb_units=None, source=None, intent=None) -> dict:
    """Derive a separate evidence section, never a rule or release verdict."""
    units = model.boards if isinstance(model, ProjectModel) else [model]
    if library is _DEFAULT:
        try:
            library = read_default_library()
        except (OSError, ValueError):
            library = None
    bound = powerpcb.match(model, source, pcb_units)
    boards = [result for unit in units if isinstance(unit, DesignModel)
              and (result := _board(unit, library, bound.get(id(unit)), intent, len(units)==1))]
    if not boards:
        return {}
    paths = [p for board in boards for p in board["paths"]]
    scenarios = [p["operating"] for p in paths if "operating" in p]
    counts = {
        "sources": sum(len(b["sources"]) for b in boards),
        "loads": sum(len(b["loads"]) for b in boards),
        "fuses": sum(x["kind"] == "fuse" for b in boards for x in b["links"]),
        "paths": len(paths),
        "bypasses": sum(v == "bypass" for p in paths for v in p["protections"].values()),
        "unknown": sum(p["state"] == "partial" for p in paths),
        "rejected": sum(p["state"] == "rejected" for p in paths),
        "unresolved": sum(len(b["unresolved"]) for b in boards),
        "questions": sum(len(b["questions"]) for b in boards),
    }
    limits = list(LIMITS)
    if events := [b['events'] for b in boards if 'events' in b]:
        counts['events'] = {k:sum(b['counts'][k] for b in events) for k in events[0]['counts']}
        limits.append('事件按离散状态分析，通路中断不等于电压立即归零。')
    modules = [b['modules'] for b in boards if 'modules' in b]
    devices = [d for group in modules for d in group['devices'].values()]
    if any(g['blocks'] or g.get('signal_ports') for g in modules) or any(d['intent']!='undeclared' or
            (d['confirmed'] and d['kind'] in ('mcu','communication','driver','sensor')) for d in devices):
        counts['modules'] = dict(confirmed=sum(d['confirmed'] for d in devices),
            conflicts=sum(d['intent']=='conflict' for d in devices)+sum(b['status']=='conflict' for g in modules for b in g['blocks']))
    if converters := [b['conversion'] for b in boards if 'conversion' in b]:
        counts['conversion'] = {k:sum(b['counts'][k] for b in converters) for k in converters[0]['counts']}
        limits.extend(powerconversion.LIMITS)
    if copper := [b['pcb'] for b in boards if 'pcb' in b]:
        pairs = [row for doc in copper for row in doc['paths']]
        counts['pcb'] = dict(paths=len(pairs), estimated=sum(p['resistance_mohm'] is not None for p in pairs),
                             gaps=sum(len(doc['gaps']) for doc in copper)+sum(bool(p['gaps']) for p in pairs))
    if budgets := [b['budget'] for b in boards if 'budget' in b]:
        counts['budget'] = {k:sum(b['counts'][k] for b in budgets) for k in budgets[0]['counts']}
        counts['budget']['gaps'] = sum(len(b['gaps']) for b in budgets)
        limits.extend(powerbudget.LIMITS)
    if any(b.get("source_declarations") for b in boards):
        groups = [g for b in boards for g in b.get("multi_source", [])]
        pairs = [p for g in groups for p in g["before"]["backfeed"]]
        counts["multi_source"] = {
            "groups": len(groups), "backfeed": sum(p["status"] == "reachable" for p in pairs),
            "possible": sum(p["status"] == "unknown" for p in pairs),
            "lost": sum(row["gap"] == "lost" for g in groups for row in g.get("transfer", {}).values()),
        }
        limits.extend(["只追踪已识别的正向电源网。入口间回供仅表示存在通路，未核实回流、电位差、电流、分流、优先级或隔离能力。",
                       "工况只改变入口状态，其他驱动保持。切换中间态未计时序、储能、瞬态或自动切换。"])
    if scenarios:
        counts["operating"] = {status: sum(op["reverse"]["before"]["status"] == status for op in scenarios)
                               for status in ("reachable", "unknown", "absent")}
        limits.extend(["工况推演假定已装配、驱动及保护状态保持，器件处于手册适用条件内。",
                       "回供按负载侧另有电源推演。未核实实际电压变化、电流、漏电、击穿、输出放电或瞬态。"])
    return {"schema": SCHEMA, "boards": boards, "summary": counts, "limitations": limits}


def include_in_review_json(model, section: dict) -> bool:
    """Keep the lightweight multi-board CLI contract for implicit evidence.

    Markdown and checkup always have the board-local assessment.  Existing
    protection reports and explicit Boardwise scenarios keep their JSON too.
    """
    if not section:
        return False
    if not isinstance(model, ProjectModel) or len(model.boards) <= 1:
        return True
    if any(section['summary'].get(k) for k in ('fuses', 'multi_source')):
        return True
    return any(str(key).startswith('Boardwise.') for unit in model.boards
               for component in unit.components.values() for key in (component.props or {}))


def _interfaces_only(section):
    return all(b.get('modules',{}).get('signal_ports') and not any(b.get(key) for key in
               ('sources','loads','links','unresolved','budget','pcb')) for b in section['boards'])


def power_headline(section: dict) -> str:
    counts = section["summary"]
    text = (f"入口候选 {counts['sources']}，保护件 {counts['fuses']}，负载脚 {counts['loads']}。"
            f"{counts['paths']} 组入口与负载中，旁路 {counts['bypasses']} 项，"
            f"缺证 {counts['unknown']} 组，多源拒判 {counts['rejected']} 组，另有 {counts['unresolved']} 项未覆盖。")
    if _interfaces_only(section):
        text = '本页仅核对信号接口与接线，未确认供电方向或负载。'
    if functions := counts.get('modules'):
        text += f" 有接线支持的功能器件 {functions['confirmed']} 件，意图冲突 {functions['conflicts']} 项。"
    if events := counts.get('events'):
        text += f" 各事件下负载通路中断 {events['lost']} 项，超限风险 {events['risk']} 项，缺证 {events['unknown']} 项。"
    if stages := counts.get('conversion'):
        text += f" 转换级联算超限 {stages['over']} 项，缺证 {stages['unknown']} 项。"
    if copper := counts.get('pcb'):
        text += f" PCB 对照 {copper['paths']} 组，取得回路铜阻 {copper['estimated']} 组，缺证 {copper['gaps']} 项。"
    if budget := counts.get('budget'):
        text += (f" 直流供电预算按区域与工况计，超限 {budget['over']} 项，断供 {budget['unpowered']} 项，"
                 f"缺证 {budget['unknown']} 项，另有 {budget['gaps']} 项无法核算。")
    if multi := counts.get("multi_source"):
        text += (f" 多源工况 {multi['groups']} 组，当前入口间回供有通路 {multi['backfeed']} 条，"
                 f"待核实 {multi['possible']} 条。")
        if multi["lost"]:
            text += f" 先断后接时有 {multi['lost']} 个负载脚失去供电通路。"
        for board in section["boards"]:
            for group in board.get("multi_source", []):
                for pin, transfer in group.get("transfer", {}).items():
                    if transfer["gap"] == "lost":
                        location = " / ".join(filter(None, [board["board"], pin]))
                        return text + f" 优先核对 {_text(location)} 的断供风险与保持时间。"
    if op := counts.get("operating"):
        text += f" 另按工况推演回供，有通路 {op['reachable']} 组，待核实 {op['unknown']} 组，未见通路 {op['absent']} 组。"
        for board in section["boards"]:
            for path in board["paths"]:
                if ("operating" in path and path["operating"]["reverse"]["before"]["status"] == "reachable"):
                    location = " / ".join(filter(None, [board["board"], path["load"], path["source"]]))
                    return text + f" 优先核对 {_text(location)} 的回供路径和两侧电位。"
    for board in section["boards"]:
        for path in board["paths"]:
            for ref, state in path["protections"].items():
                if state == "bypass":
                    location = " / ".join(filter(None, [board["board"], path["source"], path["load"]]))
                    return text + f" 优先核对 {_text(location)}，{_text(ref)} 开路后仍连通。"
    for board in section["boards"]:
        if board["questions"]:
            return text + " " + _text(board["questions"][0]["request"]) + "。"
    return text


def _witness(reading):
    if not reading["nets"]:
        return "无通路" if reading["status"] == "absent" else "证据不足"
    result = [_text(reading["nets"][0])]
    for step, net in zip(reading["steps"], reading["nets"][1:]):
        mark = "（待定）" if step["state"] == "unknown" else ""
        result.extend([_text(step["ref"]) + mark, _text(net)])
    return " → ".join(result)


def _direction_reading(reading):
    label = {"reachable": "有通路", "unknown": "待核实", "absent": "无通路"}[reading["status"]]
    if not reading["nets"]:
        return label
    steps = [_text(reading["nets"][0])]
    for step, net in zip(reading["steps"], reading["nets"][1:]):
        mark = "（待定）" if step["state"] == "unknown" else ""
        steps.extend([f"{_text(step['enter'])} → {_text(step['leave'])}{mark}", _text(net)])
    return label + "　" + " → ".join(steps)


def render_power_paths(section) -> list[str]:
    if not section:
        return []
    title = '## 信号接口与接线' if _interfaces_only(section) else '## 供电路径与单点开路'
    lines = [title, "", power_headline(section), ""]
    states = {"series": "串联，开路后失去通路", "bypass": "存在旁路，开路后仍连通",
              "unknown": "证据不足", "absent": "原本无通路", "off_route": "不在此负载供电路径上"}
    labels = {"lost": "失去通路", "retained": "仍连通", "unknown": "待核实", "absent": "原本无通路"}
    continuity = {"reachable": "有通路", "absent": "无通路", "unknown": "待核实"}
    for board in section["boards"]:
        controlled = {link["ref"] for link in board["links"] if link["kind"] == "controlled"}
        if board["board"]:
            lines.extend(["### " + _text(board["board"]), ""])
        if 'pcb' in board:
            lines.extend(powerpcb.render(board['pcb']))
        if 'modules' in board:
            lines.extend(powermodules.render(board['modules']))
        missing = [pin for pin,r in board.get('demand_evidence',{}).items() if r['missing_current']]
        if missing:
            lines.extend(['**尚缺最大电流依据的供电脚**　'+'、'.join(map(_text,missing)),''])
        if 'conversion' in board:
            lines.extend(powerconversion.render(board['conversion']))
        if 'events' in board:
            lines.extend(powerevents.render(board['events']))
        if 'budget' in board:
            lines.extend(powerbudget.render_budget(board['budget']))
        for group in board.get("multi_source", []):
            lines.extend(render_group(group, _direction_reading))
        if board.get("source_declarations") and board["paths"]:
            lines.extend(["**单源拓扑对照**", "", "以下逐入口读数不采用入口状态声明。", ""])
        for path in board["paths"]:
            src, load = _text(path["source"]), _text(path["load"])
            if path["state"] == "rejected":
                lines.extend([f"**{src} → {load}**　存在多个供电入口，不能按单源判断保护效果。", ""])
                continue
            qualifier = " · 待核实" if path["state"] == "partial" else ""
            if op := path.get("operating"):
                lines.extend([f"**指定工况下的通路 · {src} 与 {load}**", ""])
                for key, title in (("forward", f"供电 {src} → {load}"), ("reverse", f"负载侧外加电源时的回供 {load} → {src}")):
                    trial = op[key]
                    reading = trial["before"]
                    lines.append(f"- {title}　{_direction_reading(reading)}")
                    for ref in path["protections"]:
                        after = trial["faults"][ref]["after"]
                        lines.append(f"  - {_text(ref)} 单独开路后　{_direction_reading(after)}")
                lines.extend(["", "**未采用工况声明的拓扑对照**", ""])
            lines.extend([f"**{src} → {load}{qualifier}**　{_witness(path['before'])}", ""])
            for option, outcomes in path["conditions"].items():
                if option in controlled:
                    off, on = (continuity[outcomes[state]["before"]] for state in ("open", "closed"))
                    if off != on:
                        lines.append(f"- 假设 {_text(option)} 两端完全隔离，{off}。若允许通流，{on}。")
            for ref, state in path["protections"].items():
                after = path["faults"][ref]["after"]
                lines.append(f"- {_text(ref)}　{states[state]}。开路后　{_witness(after)}")
                for option, outcomes in path["conditions"].items():
                    off = outcomes["open"]["protections"][ref]
                    on = outcomes["closed"]["protections"][ref]
                    if off != on:
                        if option in controlled:
                            lines.append(f"  - 假设 {_text(option)} 两端完全隔离，{states[off]}。若允许通流，{states[on]}。")
                        else:
                            lines.append(f"  - 若 {_text(option)} 断开，{states[off]}。若导通，{states[on]}。")
            for impact, label in labels.items():
                names = [_text(ref) for ref, fault in path["faults"].items()
                         if fault["impact"] == impact and ref not in path["protections"] and "assembly" not in fault]
                if names:
                    lines.append(f"- 单独断开其中任一件，{label}　" + "、".join(names))
            for ref, fault in path["faults"].items():
                if "assembly" in fault:
                    label = "已断开或未装，不重复计故障" if fault["assembly"] == "open" else "装配待定"
                    lines.append(f"- {_text(ref)}　{label}。按断开推演，{labels[fault['continuity']]}")
            for ref, result in path["fuse_opens"].items():
                if ref not in path["protections"] and result == "bypass":
                    lines.append(f"- {_text(ref)} 不在此负载供电路径上，开路后仍连通，未计入保护旁路。")
            lines.append("")
        for item in board["questions"]:
            lines.append("- **待确认**　" + _text(item["request"]))
        for gap in board["unresolved"]:
            lines.append("- 未覆盖　" + _text(gap))
        lines.extend(["", "**识别依据与装配假设**", ""])
        for key, label in (("sources", "入口"), ("loads", "负载")):
            for endpoint in board[key]:
                mark = "" if endpoint["certain"] else "候选"
                lines.append(f"- {label}{mark}　{_text(endpoint['pin'])} / {_text(endpoint['net'])}　"
                             + _text(endpoint["basis"]))
        for link in board["links"]:
            state = {"open": "断开", "closed": "导通", "unknown": "待定"}[link["state"]]
            lines.append(f"- {_text(link['ref'])}（{state}）　" + " ↔ ".join(map(_text, link["nets"]))
                         + "　" + _text(link["basis"]))
            for pin in link.get("controls", []):
                lines.append(f"  - 控制脚 {_text(pin['pin'])}（{_text(pin['name'])}）　{_text(pin['net']) or '未接网络'}")
            if item := link.get("operating"):
                lines.append(f"  - {_text(item['mpn'])}　{_text(item['basis'])}")
                if sheet := item.get("sheet"):
                    lines.append(f"  - [{sheet['source']}]({sheet['url']})")
        if controlled:
            lines.extend(["", "受控通路按两端完全隔离或双向允许通流分别假设。关断信号不能证明反向隔离，需核对驱动工况和器件内部通路。"])
        lines.append("")
    lines.extend(["".join(section["limitations"]), ""])
    return lines
