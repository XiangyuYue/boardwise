"""Board-local supply scenarios over a fixed set of directed terminal traces."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from .powerroles import assembly_uncertain
from .protection import _impact
from .reviewfront import _text


STATES = {"on": "供电", "off": "连接但不供电", "disconnected": "断开", "unknown": "待核实"}


def _state(value):
    return value if isinstance(value, str) and value in STATES else "unknown"


def _stage(sources, loads, routes, states, opened=None):
    """Only drivers and receivers change. A disconnected port never cuts its local PCB net."""
    readings = {load.pin: {"status": "absent", "confirmed": [], "possible": []} for load in loads}
    roles = {load.pin: load.certain for load in loads}
    backfeed = []
    for origin, paths in routes.items():
        if states[origin] in ("off", "disconnected"):
            continue
        driving = states[origin] == "on" and sources[origin]["certain"]
        for target, trace in paths.items():
            reading = trace["before"] if opened is None else trace["faults"][opened]["after"]
            if reading["status"] == "absent":
                continue
            known = driving and reading["status"] == "reachable"
            if target in readings:
                row = readings[target]
                row["confirmed" if known and roles[target] else "possible"].append(origin)
                row["status"] = "reachable" if row["confirmed"] else "unknown"
            elif states[target] != "disconnected":
                connected = states[target] != "unknown" and sources[target]["certain"]
                backfeed.append({"from": origin, "to": target,
                                 "status": "reachable" if known and connected else "unknown"})
    return {"states": states, "loads": readings, "backfeed": backfeed}


def _overlap(row):
    if len(row["confirmed"]) >= 2:
        return "multiple"
    if row["possible"]:
        return "unknown"
    return "single" if row["confirmed"] else "absent"


def _transition(group, stage):
    initial = group["before"]["states"]
    final = {pin: item["next"] for pin, item in group["sources"].items()}
    changed = {pin for pin in initial if initial[pin] != final[pin]}
    if not changed:
        return
    group["after"] = stage(final)
    # Compare the two orders only when the transition consists of known
    # departing and arriving drivers. Do not order unrelated contact changes.
    leaving = {pin for pin in changed if initial[pin] == "on"}
    joining = {pin for pin in changed if final[pin] == "on"}
    if (not leaving or not joining or leaving | joining != changed
            or any("unknown" in (initial[p], final[p]) for p in changed)):
        return
    group["break_first"] = stage({p: final[p] if p in leaving else s for p, s in initial.items()})
    group["make_first"] = stage({p: final[p] if p in joining else s for p, s in initial.items()})
    group["transfer"] = {
        pin: {"gap": _impact(row["status"], group["break_first"]["loads"][pin]["status"]),
              "overlap": _overlap(group["make_first"]["loads"][pin])}
        for pin, row in group["before"]["loads"].items()
    }


def build_group(model, links, endpoints, loads, trace, ask, *, assume_single=False):
    pads = defaultdict(list)
    for endpoint in sorted(endpoints, key=lambda e: e.pin):
        pads[endpoint.pin.rpartition(".")[0]].append(endpoint)
    n = len(pads)
    if n > 12 or len(links) > 128 or n * (len(loads) + n - 1) * (1 + len(links)) > 8192:
        raise ValueError("多入口与开路组合超出逐项推演上限")
    origins, sources = [], {}
    targets = []
    for load in loads:
        ref = load.pin.rpartition(".")[0]
        if assembly_uncertain(model.components[ref]):
            load = replace(load, certain=False)
            ask("assembly." + load.pin, ref, f"请核实 {load.pin} 所在负载的未装标记和装配状态")
        targets.append(load)
    for ref, terminals in pads.items():
        part = model.components[ref]
        endpoint = terminals[0]
        pin = endpoint.pin
        props = part.props or {}
        default = "on" if assume_single and n == 1 else None
        state = _state(props.get("Boardwise.Source", default))
        future = _state(props.get("Boardwise.NextSource", state))
        if assembly_uncertain(part):
            state = future = "unknown"
            ask("assembly." + pin, ref, f"请核实 {ref} 的未装标记和实际接入状态")
        if state == "unknown":
            ask("source." + pin, pin, f"请确认 {pin} 当前供电、仅连接还是已断开（Boardwise.Source）")
        if future == "unknown" and "Boardwise.NextSource" in props:
            ask("next_source." + pin, pin, f"请核实 {pin} 切换后的接入状态（Boardwise.NextSource）")
        origins.append(endpoint)
        sources[pin] = {"net": endpoint.net, "pads": [t.pin for t in terminals],
                        "state": state, "next": future, "certain": all(t.certain for t in terminals)}
    routes = {s.pin: trace(model, links, s, [t for t in origins if t != s] + targets) for s in origins}

    def stage(states, opened=None):
        return _stage(sources, targets, routes, states, opened)

    initial = {pin: item["state"] for pin, item in sources.items()}
    faults = {ref: stage({**initial, terms[0].pin: "disconnected"})
              for ref, terms in pads.items() if initial[terms[0].pin] != "disconnected"}
    for link in links:
        if link["state"] != "open":
            faults[link["ref"]] = stage(initial, link["ref"])
    group = {"schema": "boardwise.multiSource/1", "sources": sources, "routes": routes,
             "before": stage(initial), "faults": faults}
    _transition(group, stage)
    for paths in routes.values():
        for trial in paths.values():
            for reading in [trial["before"], *(f["after"] for f in trial["faults"].values())]:
                for key in reading["gaps"]:
                    if key.startswith(("states.", "device.")):
                        ref = key[7:]
                        ask(key, ref, f"请核对 {ref} 的装配、通流方向及该工况下的导通状态")
    return group


def _feeds(row):
    parts = []
    if row["confirmed"]:
        parts.append("确认可达 " + "、".join(map(_text, row["confirmed"])))
    if row["possible"]:
        parts.append("可能可达 " + "、".join(map(_text, row["possible"])))
    return "，".join(parts) or "无可达入口，存在断供风险"


def _pairs(stage):
    return "、".join(_text(p["from"]) + " → " + _text(p["to"]) + ("（待核实）" if p["status"] == "unknown" else "")
                    for p in stage["backfeed"]) or "未见通路"


def render_group(group, direction_reading):
    lines = ["**多入口供电与切换**", ""]
    for pin, entry in group["sources"].items():
        label = STATES[entry["state"]]
        if entry["next"] != entry["state"]:
            label += " → " + STATES[entry["next"]]
        if not entry["certain"]:
            label += "（入口角色待核实）"
        lines.append("- " + "、".join(map(_text, entry["pads"])) + "　" + _text(entry["net"]) + "　" + label)
    for key, name in (("before", "当前"), ("break_first", "先断后接的间隙"),
                      ("make_first", "先接后断的重叠期"), ("after", "切换后")):
        if key not in group:
            continue
        stage = group[key]
        lines.extend(["", f"**{name}**", ""])
        for pin, row in stage["loads"].items():
            lines.append(f"- {_text(pin)}　{_feeds(row)}")
        lines.append("- 入口间回供　" + _pairs(stage))
    if group["faults"]:
        lines.extend(["", "**当前工况下逐件断开**", ""])
    for ref, stage in group["faults"].items():
        rows = [f"{_text(pin)} {_feeds(row)}" for pin, row in stage["loads"].items()]
        lines.append(f"- {_text(ref)} 断开　" + "。".join([*rows, "入口间回供 " + _pairs(stage)]))
    lines.extend(["", "**端子间有向通路依据**", "", "假设从各端子分别输入，实际接入状态见上方工况。", ""])
    for origin, targets in group["routes"].items():
        for target, trial in targets.items():
            lines.append(f"- {_text(origin)} → {_text(target)}　{direction_reading(trial['before'])}")
    return [*lines, ""]
