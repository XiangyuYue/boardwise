"""AA4-CLI: offline `draw plan --agent-proposal` and `draw-module` edit refusals."""
from __future__ import annotations

import json
import socket
import subprocess
from pathlib import Path

import pytest

import boardwise.cli as cli
from boardwise.core import pageframe
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.changeplan import ChangePlan
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import agentadjusted, drawapply


@pytest.fixture(autouse=True)
def _forbid_network_and_bridge(monkeypatch):
    """Hard guarantee: no test in this file ever touches a socket or a daemon."""
    def forbidden(*args, **kwargs):
        raise AssertionError("network/bridge/daemon access is forbidden in test_agent_adjusted_cli")

    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(cli, "_open_cli", forbidden)
    monkeypatch.setattr(cli, "_ensure_daemon", forbidden, raising=False)


def _profiles() -> dict[str, SymbolProfile]:
    r = SymbolProfile(
        symbol_ref="R_TEST", title="R", body=(-10.0, -5.0, 10.0, 5.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )
    u = SymbolProfile(
        symbol_ref="U_DENSE", title="U", body=(-10.0, -15.0, 10.0, 15.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 10.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="3", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )
    gnd = SymbolProfile(
        symbol_ref="PWR-GND", title="GND flag", body=(-10.0, 9.5, 10.0, 19.5), pins=[],
    )
    pwr = SymbolProfile(
        symbol_ref="PWR-5V_OUT", title="5V flag", body=(-5.0, 0.0, 5.0, 10.0), pins=[],
    )
    return {p.symbol_ref: p for p in (r, u, gnd, pwr)}


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="U1", symbol_ref="U_DENSE", value="IC", lcsc="C2002"),
        ],
        nets=[
            SpecNet(id="SIG", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="GND", cls="gnd", members=["R2.2", "U1.1", "U1.2"]),
            SpecNet(id="5V_OUT", cls="power", members=["U1.3"]),
        ],
    )


def _proposal() -> dict:
    return {
        "schema": agentadjusted.AGENT_LAYOUT_SCHEMA,
        "parts": [
            {"partId": "R1", "x": 100, "y": 300},
            {"partId": "R2", "x": 320, "y": 300},
            {"partId": "U1", "x": 520, "y": 300},
        ],
    }


def _write_inputs(tmp_path: Path, proposal=None) -> dict[str, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    cs_path = tmp_path / "circuit.json"
    ps_path = tmp_path / "presentation.json"
    lib_path = tmp_path / "profiles.json"
    prop_path = tmp_path / "proposal.json"
    _circuit().dump(cs_path)
    PresentationSpec().dump(ps_path)
    lib_path.write_text(
        json.dumps({"profiles": [p.to_jsonable() for p in _profiles().values()]}, ensure_ascii=False),
        encoding="utf-8",
    )
    prop_path.write_text(
        json.dumps(_proposal() if proposal is None else proposal, ensure_ascii=False),
        encoding="utf-8",
    )
    return {"circuit": cs_path, "presentation": ps_path, "profiles": lib_path, "proposal": prop_path}


def _plan_argv(paths: dict[str, Path], plan_path: Path, layout_path: Path, summary_path: Path) -> list[str]:
    return [
        "draw", "plan",
        "--circuit", str(paths["circuit"]),
        "--presentation", str(paths["presentation"]),
        "--profiles", str(paths["profiles"]),
        "--agent-proposal", str(paths["proposal"]),
        "--page-box", "0,0,800,600",
        "-o", str(plan_path),
        "--out-layout", str(layout_path),
        "--json", str(summary_path),
    ]


def test_draw_plan_agent_proposal_offline_produces_draw_module_and_layout(tmp_path):
    paths = _write_inputs(tmp_path / "in")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    plan_path = out_dir / "plan.json"
    layout_path = out_dir / "layout.json"
    summary_path = out_dir / "summary.json"

    rc = cli.main(_plan_argv(paths, plan_path, layout_path, summary_path))
    assert rc == 0

    plan = ChangePlan.load(plan_path)
    assert plan.change.kind == "draw-module"
    layout = LayoutPlan.load(layout_path)
    assert layout.route == "agent-adjusted"
    raw_layout = json.loads(layout_path.read_text(encoding="utf-8"))
    assert "provenanceSha256" not in raw_layout

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["ok"] is True
    assert summary["outcome"] == "planned"
    assert summary["exitCode"] == 0
    assert summary["agentProposal"]["ok"] is True
    assert summary["agentProposal"]["route"] == "agent-adjusted"
    assert summary["agentProposal"]["layoutSha256"] == layout.geometry_sha256()
    assert summary["agentProposal"]["layoutSha256"] == plan.change.layout_sha256

    flag_nets = {f.net for f in plan.change.draw_flags}
    assert "GND" in flag_nets
    assert "GND" not in drawapply.label_wire_nets(plan)

    # S-01 stays armed for `draw apply`: the plan carries both the page marker
    # and the machine-readable title-block keep-out note.
    from boardwise.engines import islandlayout
    assert any(
        str(n).startswith(islandlayout.ISLAND_PAGE_KIND) for n in plan.change.draw_notes
    )
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) is not None

    # Also works purely offline with no sheet stated at all.
    rc2 = cli.main([
        "draw", "plan",
        "--circuit", str(paths["circuit"]),
        "--presentation", str(paths["presentation"]),
        "--profiles", str(paths["profiles"]),
        "--agent-proposal", str(paths["proposal"]),
        "-o", str(out_dir / "nosheet_plan.json"),
    ])
    assert rc2 == 0
    assert ChangePlan.load(out_dir / "nosheet_plan.json").change.kind == "draw-module"


def test_draw_plan_agent_proposal_invalid_or_unsat_writes_no_plan(tmp_path, capsys):
    base = _write_inputs(tmp_path / "base")
    plan_path = tmp_path / "p.json"
    layout_path = tmp_path / "l.json"
    summary_path = tmp_path / "s.json"

    # (1) rail net declared as label -> AgentAdjustedLayoutError -> exit 5
    bad_rail = _proposal()
    bad_rail["netPolicies"] = {"GND": "label"}
    p1 = _write_inputs(tmp_path / "case1", bad_rail)
    rc1 = cli.main(_plan_argv(p1, plan_path, layout_path, summary_path))
    assert rc1 == 5
    assert not plan_path.exists() and not layout_path.exists()
    s1 = json.loads(summary_path.read_text(encoding="utf-8"))
    assert s1["ok"] is False and s1["reason"] == "invalid_agent_proposal"
    assert s1["agentProposal"]["ok"] is False
    assert s1["agentProposal"]["problems"]
    capsys.readouterr()

    # (2a) missing a partId -> exit 5
    missing = _proposal()
    missing["parts"] = missing["parts"][:-1]
    # (2b) unknown schema -> exit 5
    wrong_schema = _proposal()
    wrong_schema["schema"] = "boardwise.agent-adjusted-layout/999"
    for idx, prop in enumerate((missing, wrong_schema)):
        sub = tmp_path / f"case2_{idx}"
        sub.mkdir()
        pp, lp, sp = sub / "p.json", sub / "l.json", sub / "s.json"
        paths = _write_inputs(sub / "in", prop)
        assert cli.main(_plan_argv(paths, pp, lp, sp)) == 5
        assert not pp.exists() and not lp.exists()
    capsys.readouterr()

    # (3) --layout and --agent-proposal together -> exit 5, zero files, zero bridge
    sub3 = tmp_path / "case3"
    sub3.mkdir()
    pp, lp, sp = sub3 / "p.json", sub3 / "l.json", sub3 / "s.json"
    rc3 = cli.main(_plan_argv(base, pp, lp, sp) + ["--layout", str(sub3 / "saved.json")])
    assert rc3 == 5
    assert not pp.exists() and not lp.exists() and not sp.exists()
    assert "mutually exclusive" in capsys.readouterr().err

    # (4) explicit non-zero --candidate -> exit 5, zero files
    sub4 = tmp_path / "case4"
    sub4.mkdir()
    pp, lp, sp = sub4 / "p.json", sub4 / "l.json", sub4 / "s.json"
    rc4 = cli.main(_plan_argv(base, pp, lp, sp) + ["--candidate", "2"])
    assert rc4 == 5
    assert not pp.exists() and not lp.exists() and not sp.exists()
    capsys.readouterr()

    # (5) geometrically unsat proposal (far outside the sheet) -> exit 5, no files
    unsat = _proposal()
    for item in unsat["parts"]:
        item["x"], item["y"] = 50000, 50000
    sub5 = tmp_path / "case5"
    pp, lp, sp = sub5 / "p.json", sub5 / "l.json", sub5 / "s.json"
    paths5 = _write_inputs(sub5 / "in", unsat)
    assert cli.main(_plan_argv(paths5, pp, lp, sp)) == 5
    assert not pp.exists() and not lp.exists()
    capsys.readouterr()


def test_edit_preview_and_apply_draw_module_refuse_cleanly_without_bridge(tmp_path, capsys):
    paths = _write_inputs(tmp_path / "in")
    plan_path = tmp_path / "module_plan.json"
    layout_path = tmp_path / "module_layout.json"
    summary_path = tmp_path / "module_summary.json"
    assert cli.main(_plan_argv(paths, plan_path, layout_path, summary_path)) == 0
    assert ChangePlan.load(plan_path).change.kind == "draw-module"

    snap = tmp_path / "snapshot.json"
    snap.write_text("{}", encoding="utf-8")
    capsys.readouterr()

    for argv in (
        ["edit", "preview", str(plan_path)],
        ["edit", "preview", str(plan_path), "--file", str(snap)],
        ["edit", "apply", str(plan_path)],
    ):
        rc = cli.main(argv)
        captured = capsys.readouterr()
        text = captured.err + captured.out
        assert rc == 5, (argv, rc, text)
        assert "draw apply" in text, (argv, text)


def test_parser_surface_pins_untouched():
    parser = cli.build_parser()
    ns = parser.parse_args([
        "draw", "plan", "--circuit", "c.json", "--presentation", "p.json",
        "--profiles", "lib.json", "--agent-proposal", "prop.json", "--out-layout", "lay.json",
    ])
    assert ns.command == "draw"
    assert ns.agent_proposal == "prop.json"
    assert ns.out_layout == "lay.json"
    assert ns.layout is None
    assert ns.candidate == 0
