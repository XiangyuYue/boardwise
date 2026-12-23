"""540B6: shared/assembly CLI extraction and the top-level route surface.

038Y5 added the 25th top-level command (`pcb gate`), assembly-owned (`pcb_gate.py`).
652 added the 26th (`review-net`) plus the `draw explain` subcommand registration.
700AI adds draw preflight and LCEDA-CLI adds the 27th top-level command; later net
queries brought `main` to 28 branches. D1-CLI appends `draw eprj3` after preflight:
31 `register_` calls in `build_parser`, 28 top-level `main` branches.
"""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path

import boardwise.cli as cli
from boardwise.commands import assembly as assembly_commands
from boardwise.commands import shared as shared_commands

from test_540_cli_draw import _subparsers
from test_540_shared_naming import PACKAGE, _in_package_imports
import test_owner_rules

ROOT = Path(__file__).resolve().parents[1]
SHARED_DIRECT = {
    "doctor": "_cmd_doctor",
    "compare": "_cmd_compare",
    "persistence": "_cmd_persistence",
    "arch": "_cmd_arch",
}


def test_entry_is_only_parser_assembly_and_28_routes():
    parser_body = inspect.getsource(cli.build_parser)
    assert parser_body.count("register_") == 31
    assert ".add_parser(" not in parser_body
    main_body = inspect.getsource(cli.main)
    assert main_body.count("if args.command ==") == 28
    assert "return _cmd" not in main_body
    assert main_body.count("shared_commands.dispatch_shared(") == len(SHARED_DIRECT)
    for command, handler in SHARED_DIRECT.items():
        assert f'if args.command == "{command}":' in main_body
        assert f"return shared_commands.dispatch_shared(args, {handler})" in main_body
    assert "assembly_commands.dispatch_assembly(args, _cmd_install_skill)" in main_body
    for function, registry in (
        ("dispatch_bridge", "BRIDGE_COMMANDS"),
        ("dispatch_config", "CONFIG_COMMANDS"),
        ("dispatch_intent", "INTENT_COMMANDS"),
    ):
        assert f"shared_commands.{function}(args, {registry})" in main_body


def test_bridge_config_and_intent_subcommand_order_is_frozen():
    top = _subparsers(cli.build_parser())
    bridge = _subparsers(top.choices["bridge"])
    expected_bridge = [
        "start", "status", "revoke", "pair", "screenshot", "export-fab", "call",
        "highlight", "update-connector",
    ]
    assert list(bridge.choices) == expected_bridge
    assert list(cli.BRIDGE_COMMANDS) == expected_bridge
    config = _subparsers(top.choices["config"])
    assert list(config.choices) == ["get", "set", "show"]
    assert list(cli.CONFIG_COMMANDS) == ["get", "set", "show"]
    intent = _subparsers(top.choices["intent"])
    assert list(intent.choices) == ["audit", "set-rail"]
    assert list(cli.INTENT_COMMANDS) == ["audit", "set-rail"]
    assert "3.2.149" in top.choices["doctor"].description


def test_shared_and_assembly_modules_have_their_declared_dependencies():
    assert _in_package_imports(PACKAGE / "commands" / "shared.py") == set()
    # 038Y5: assembly also reaches the assembly-owned `pcb_gate.py` — one module,
    # for `pcb gate`; neither command module gains a `cli.py` edge.
    # 550: assembly reaches `pcb_netpath.py` too — the offline `pcb net-path`
    # adapter, which is assembly-owned and keeps its judgement in the shared
    # `core/netpath.py`. Still no `cli.py` edge in either command module.
    # 559 B2: assembly also reaches `pcb_connection.py` — the read-only online
    # `pcb connection` adapter, which calls the closed `pcb.connection_probe`
    # action and projects the printed answer through `core/connection.py`; the
    # adapter is assembly-owned, the judgement is shared. Still no `cli.py` edge.
    # 562 B2: assembly reaches `pcb_path.py` — the read-only online `pcb path`
    # adapter, which calls the closed `pcb.path_probe` action and projects the
    # printed or written answer through `core/livepath.py`; same split, still no
    # `cli.py` edge in the command module.
    assert _in_package_imports(PACKAGE / "commands" / "assembly.py") == {
        "pcb_connection.py", "pcb_gate.py", "pcb_path.py", "pcb_netpath.py",
        "skill_install.py",
    }


def test_owner_manifest_covers_the_final_command_modules():
    data = json.loads(
        (ROOT / "contracts" / "module-owners.json").read_text(encoding="utf-8")
    )
    assert data["batch"] == "540B6"
    assert data["modules"]["commands/shared.py"] == "shared"
    assert data["modules"]["commands/assembly.py"] == "assembly"
    #: 038Q4 added the elibz2 reader as a shared parser, so the manifest grew by
    #: exactly one. Pinned here, on the shared side, because that is the layer the
    #: module was added to; draw/review only carry the count.
    #: 038Y5: 152 rows — 038Y1–Y4 added three PCB rule modules, 038Y5 `pcb_gate.py`.
    #: 550: 154 rows — `core/netpath.py` (shared judgement) and `pcb_netpath.py`
    #: (assembly adapter), both added by the offline `pcb net-path` slice.
    assert data["modules"]["parsers/elibz.py"] == "shared"
    assert data["modules"]["core/netpath.py"] == "shared"
    assert data["modules"]["pcb_netpath.py"] == "assembly"
    #: beta 2 adds agentadjusted (draw), v4facts (draw), v4circuitspec (shared).
    #: 559 adds `core/connection.py` (shared judgement) and `pcb_connection.py`
    #: (assembly adapter) — 159 rows.
    #: 562 adds `core/livepath.py` (shared judgement) and `pcb_path.py`
    #: (assembly adapter) — 161 rows.
    #: 563A/B add `core/netlist.py` and `core/circuitsemantics.py` (shared), and
    #: the smart-lock batch adds `engines/grammar/mixed_island.py` (draw) — 164 rows.
    #: 598 adds `home.py` (shared, the dynamic `BOARDWISE_HOME` resolver) — 165 rows.
    #: 621B adds `rules/reviewmath.py` (review) — 166. 621D1 D0 adds
    #: `core/reviewmath.py` (shared) — 167; 621D1 adds `core/measuremath.py` — 168.
    #: 621D2 adds `core/modeljson.py` — 169. 621D3 adds `core/designjson.py` — 170.
    #: 621D4 adds `core/libraryjson.py` — 171. 621D6 adds `core/boardjson.py` — 172.
    #: 621D7 adds `core/rulejson.py` (review) — 173 rows.
    #: 652 adds `commands/reviewnet.py` (review) and `commands/drawexplain.py`
    #: (draw) — 175: one netlist-query ruling, two command front doors.
    #: 707 adds `engines/islandedit.py` (draw) — 176 rows.
    #: LCEDA-CLI adds `lceda_cli.py` (assembly) — 177.
    #: Offline move adds `engines/layoutgeometry.py` (draw) — 178.
    #: 0.6.6 adds `engines/lcedaapply.py` (assembly) — 179.
    #: official-CLI consumption adds `engines/officialcli.py` (review) — 180.
    #: 068B adds `engines/reviewsafety.py` (review) — 181.
    #: 068Q2b adds `core/pcbreturn.py` (review) — 182.
    assert data["modules"]["core/pcbreturn.py"] == "review"
    assert data["modules"]["core/pcbpower.py"] == "review"  # 068Q2c
    assert data["modules"]["engines/pcbspacing.py"] == "review"  # 068Q2d
    assert data["modules"]["engines/protection.py"] == "review"  # 068Q2e
    assert data["modules"]["engines/reviewfront.py"] == "review"
    assert data["modules"]["engines/powerroles.py"] == "review"
    assert data["modules"]["engines/powerreview.py"] == "review"
    assert data["modules"]["engines/powersources.py"] == "review"
    assert data["modules"]["engines/powerbudget.py"] == "review"
    assert data["modules"]["engines/powerfacts.py"] == "review"
    assert data["modules"]["engines/powerpcb.py"] == "review"
    assert data["modules"]["engines/powerconversion.py"] == "review"
    assert data["modules"]["engines/powermodules.py"] == "review"
    assert data["modules"]["engines/powerevents.py"] == "review"
    #: ca5cf37 adds four offline drawing modules — directlabels, fixedjunctions,
    #: lockframes and pageimport (draw) — 199 rows.
    assert data["modules"]["engines/directlabels.py"] == "draw"
    assert data["modules"]["engines/fixedjunctions.py"] == "draw"
    assert data["modules"]["engines/lockframes.py"] == "draw"
    assert data["modules"]["engines/pageimport.py"] == "draw"
    # D1 (1223) adds engines/eprj3gen.py (draw) — 201 rows (manifest keys == package scan == 201).
    assert len(data["modules"]) == 201
    assert test_owner_rules.LEGACY_EDGES == frozenset()


def test_bridge_help_callback_is_resolved_when_parser_is_built(monkeypatch):
    monkeypatch.setattr(cli, "_bridge_help_epilog", lambda: "B6-HELP-SENTINEL")
    top = _subparsers(cli.build_parser())
    assert "B6-HELP-SENTINEL" in top.choices["bridge"].format_help()


def test_main_resolves_direct_shared_and_assembly_handlers(monkeypatch):
    monkeypatch.setattr(cli, "_cmd_compare", lambda args: 81)
    monkeypatch.setattr(cli, "_cmd_install_skill", lambda args: 82)
    assert cli.main(["compare", "candidate.epro2"]) == 81
    assert cli.main(["install-skill"]) == 82


def test_main_dispatches_bridge_and_config_through_live_registries(monkeypatch):
    monkeypatch.setitem(cli.BRIDGE_COMMANDS, "status", lambda args: 83)
    monkeypatch.setitem(cli.CONFIG_COMMANDS, "show", lambda args: 84)
    assert cli.main(["bridge", "status"]) == 83
    assert cli.main(["config", "show"]) == 84


def test_dispatch_bridge_uses_the_selected_registry_entry():
    args = argparse.Namespace(bridge_command="status")
    handlers = {"start": lambda _args: 91, "status": lambda _args: 92}
    assert shared_commands.dispatch_bridge(args, handlers) == 92


def test_dispatch_intent_uses_the_selected_registry_entry():
    args = argparse.Namespace(intent_command="audit")
    handlers = {"set-rail": lambda _args: 93, "audit": lambda _args: 94}
    assert shared_commands.dispatch_intent(args, handlers) == 94
