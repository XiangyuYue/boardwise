"""540B5: review CLI registration/dispatch moves without behavior drift."""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path

import boardwise.cli as cli
from boardwise.commands import review as review_commands

from test_540_cli_draw import _subparsers
from test_540_shared_naming import PACKAGE, _in_package_imports
import test_owner_rules

ROOT = Path(__file__).resolve().parents[1]

DIRECT_HANDLERS = {
    "review": "_cmd_review",
    "checkup": "_cmd_checkup",
    "review-eval": "_cmd_review_eval",
    "review-mark": "_cmd_review_mark",
    "need-datasheet": "_cmd_need_datasheet",
    "triage": "_cmd_triage",
    "triage-batch": "_cmd_triage_batch",
    "review-evidence": "_cmd_review_evidence",
    "review-official-evidence": "_cmd_review_official_evidence",
    "review-read": "_cmd_review_read",
}
PARTS_PARSER_COMMANDS = [
    "missing", "show", "list", "add", "accept-unknown", "fetch", "hunt",
    "classify", "select",
]
PARTS_REGISTRY_COMMANDS = [
    "select", "missing", "show", "list", "add", "accept-unknown", "fetch",
    "hunt", "classify",
]


def test_all_review_routes_use_the_command_module():
    body = inspect.getsource(cli.main)
    assert body.count("review_commands.dispatch_review(") == len(DIRECT_HANDLERS)
    for command, handler in DIRECT_HANDLERS.items():
        assert f'if args.command == "{command}":' in body
        assert f"return review_commands.dispatch_review(args, {handler})" in body
    assert "return review_commands.dispatch_parts(args, PARTS_COMMANDS)" in body
    assert "return review_commands.dispatch_bom(args, BOM_COMMANDS)" in body


def test_parts_and_bom_subcommand_order_is_frozen():
    top = _subparsers(cli.build_parser())
    parts = _subparsers(top.choices["parts"])
    assert list(parts.choices) == PARTS_PARSER_COMMANDS
    assert list(cli.PARTS_COMMANDS) == PARTS_REGISTRY_COMMANDS
    bom = _subparsers(top.choices["bom"])
    assert list(bom.choices) == ["export"]
    assert list(cli.BOM_COMMANDS) == ["export"]


def test_review_command_module_dependencies_stay_inside_review():
    assert _in_package_imports(PACKAGE / "commands" / "review.py") == {
        "engines/checkup.py", "engines/reviewread.py",
    }
    assert review_commands.TRIAGE_VERDICT_CHOICES is cli.TRIAGE_VERDICT_CHOICES
    assert review_commands.REVIEW_READ_SECTIONS is cli.REVIEW_READ_SECTIONS


def test_owner_manifest_covers_review_commands():
    data = json.loads(
        (ROOT / "contracts" / "module-owners.json").read_text(encoding="utf-8")
    )
    assert data["batch"] == "540B6"
    assert data["modules"]["commands/review.py"] == "review"
    # 550: the manifest is 154 rows — 038Y5's 152 plus `core/netpath.py`
    # (shared) and `pcb_netpath.py` (assembly). The count is pinned in all
    # three command-module anchors on purpose.
    # beta 2 adds agentadjusted (draw), v4facts (draw), v4circuitspec (shared).
    # 559 adds `core/connection.py` (shared) and `pcb_connection.py` (assembly) — 159.
    # 562 adds `core/livepath.py` (shared) and `pcb_path.py` (assembly) — 161.
    # 563A/B add `core/netlist.py` and `core/circuitsemantics.py` (shared), and
    # the smart-lock batch adds `engines/grammar/mixed_island.py` (draw) — 164.
    # 598 adds `home.py` (shared, the dynamic `BOARDWISE_HOME` resolver) — 165.
    # 621B adds `rules/reviewmath.py` (review) — 166. 621D1 D0 adds
    # `core/reviewmath.py` (shared) — 167; 621D1 adds `core/measuremath.py` — 168.
    # 621D2 adds `core/modeljson.py` — 169. 621D3 adds `core/designjson.py` — 170.
    # 621D4 adds `core/libraryjson.py` — 171. 621D6 adds `core/boardjson.py` — 172.
    # 621D7 adds `core/rulejson.py` (review) — 173.
    # 652 adds `commands/reviewnet.py` (review) and `commands/drawexplain.py`
    # (draw) — 175: one netlist-query ruling, two command front doors.
    # 707 adds `engines/islandedit.py` (draw, the island-level局部编辑 engine) — 176.
    # LCEDA-CLI adds `lceda_cli.py` (assembly) — 177.
    # Offline move adds `engines/layoutgeometry.py` (draw) — 178.
    # 0.6.6 adds `engines/lcedaapply.py` (assembly) — 179.
    # official-CLI consumption adds `engines/officialcli.py` (review) — 180.
    # 068B adds `engines/reviewsafety.py` (review) — 181.
    # 068Q2b adds `core/pcbreturn.py` (review) — 182.
    assert data["modules"]["engines/reviewsafety.py"] == "review"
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
    # ca5cf37 adds four offline drawing modules — directlabels, fixedjunctions,
    # lockframes and pageimport (draw) — 199 rows.
    # D1 (1223) adds `engines/eprj3gen.py` (draw) — 201 rows (matches test_owner_rules package scan; two entries since 182 line are protection/eprj3gen reconciled below).
    assert data["modules"]["engines/directlabels.py"] == "draw"
    assert data["modules"]["engines/fixedjunctions.py"] == "draw"
    assert data["modules"]["engines/lockframes.py"] == "draw"
    assert data["modules"]["engines/pageimport.py"] == "draw"
    assert len(data["modules"]) == 201
    assert test_owner_rules.LEGACY_EDGES == frozenset()


def test_main_resolves_a_review_handler_at_call_time(monkeypatch):
    monkeypatch.setattr(cli, "_cmd_review", lambda args: 61)
    assert cli.main(["review"]) == 61


def test_main_dispatches_parts_and_bom_through_live_registries(monkeypatch):
    monkeypatch.setitem(cli.PARTS_COMMANDS, "missing", lambda args: 62)
    monkeypatch.setitem(cli.BOM_COMMANDS, "export", lambda args: 63)
    assert cli.main(["parts", "missing", "--file", "board.epro2"]) == 62
    assert cli.main(["bom", "export", "--spec", "spec.json"]) == 63


def test_dispatch_parts_uses_the_selected_registry_entry():
    args = argparse.Namespace(parts_command="missing")
    handlers = {"select": lambda _args: 71, "missing": lambda _args: 72}
    assert review_commands.dispatch_parts(args, handlers) == 72
