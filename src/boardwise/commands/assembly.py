"""Assembly-owned CLI surface registration and dispatch (540B6)."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any


def register_install_skill_parser(sub: Any) -> None:
    """Register the historical `install-skill` command surface."""
    # The harness list comes from the module that writes to them: a harness added
    # there (and given a doctor line) must not need a second edit here to be
    # reachable from `--harness`, which is the shape the silently-missing Claude
    # Code copy had (issue #11).
    from .. import skill_install

    install_skill = sub.add_parser(
        "install-skill",
        help=(
            "Copy the bundled SKILL.md into the user-level skill directory of each "
            "agent harness (Kimi Code, Claude Code) — or into the current "
            "workspace's .agents/skills/boardwise with --harness dsh — or, with "
            "--agent, print the prompt that has any other harness's AI install it "
            "itself."
        ),
        description=(
            "Writes the SKILL.md this build carries where the agent reads it: "
            "~/.kimi-code/skills/boardwise/SKILL.md for Kimi Code (override the "
            "directory with BOARDWISE_SKILL_HOME) and "
            "~/.claude/skills/boardwise/SKILL.md for Claude Code (override with "
            "BOARDWISE_SKILL_HOME_CLAUDE). --harness picks one side; the default is "
            "all of them, because this toolchain is meant to work under either agent "
            "and one of them having no SOP is exactly the state that is impossible to "
            "notice from the outside. Idempotent: an identical file says 'already "
            "current' and is left alone. A *different* file is backed up to "
            "SKILL.md.bak-<YYYYMMDD-HHMMSS> first — never silently overwritten, and "
            "never overwritten by a second install on the same day either. --uninstall "
            "removes the installed copy from the selected harnesses, and each "
            "directory when it empties. --harness dsh (704) is the one destination "
            "that is not user-level: dsh loads the SOP from the workspace it was "
            "opened on, so that run writes <cwd>/.agents/skills/boardwise/SKILL.md "
            "and its references/ — the same path `doctor` judges for a dsh session "
            "— while the default `all` writes nothing for dsh, because 'every "
            "harness' must not mean 'whatever directory this ran from'. --agent "
            "writes nothing: it prints the "
            "absolute path of the bundled SKILL.md and a paragraph to hand to an "
            "agent this build knows nothing about (Codex, Hermes, ...), whose skill "
            "directory *it* knows and we would only be guessing at (062)."
        ),
    )
    # `--uninstall` and `--agent` are the two that contradict each other outright
    # (tear the copy down / write nothing at all), and argparse refuses that pair
    # with a usage error (exit 2) instead of letting one silently win. `--harness`
    # stays out of the group: it legitimately combines with `--uninstall`, and a
    # group refuses *every* pair of its members, so putting all three in would
    # break `--uninstall --harness claude`. Its clash with `--agent` is refused in
    # the command instead, the same way `compare` refuses `--spec` next to a
    # candidate (the two are equally exclusive; only argparse's shape differs).
    # The default is None rather than "all" so that spelling the default out is
    # still visible to that check.
    action = install_skill.add_mutually_exclusive_group()
    action.add_argument(
        "--uninstall", action="store_true",
        help="Remove the installed copy instead of installing one.",
    )
    action.add_argument(
        "--agent", action="store_true",
        help=(
            "Print the absolute path of the bundled SKILL.md and a prompt to paste "
            "into any other agent harness, which installs it itself. Writes nothing."
        ),
    )
    install_skill.add_argument(
        "--harness", choices=(*skill_install.HARNESSES, *skill_install.ADVISORY_HARNESSES, "all"), default=None,
        help=(
            "Which agent harness to act on (default: all of them; `dsh` = this "
            "workspace's .agents/skills/boardwise)."
        ),
    )


def register_lceda_parser(sub: Any) -> None:
    """Register the read-only official LCEDA CLI adapter surface.

    The adapter has no ambient executable discovery: ``--cli`` is explicit on
    every command. Status probes run through the closed in-process runner
    (bytes capture, explicit timeout); static metadata alone is never runtime
    verification, and an empty or non-JSON answer stays unverified.
    """
    lceda = sub.add_parser(
        "lceda",
        help="Read-only status, identity preflight and native DRC evidence for the official LCEDA CLI.",
        description=(
            "Read-only adapter for the official LCEDA Pro CLI. The executable "
            "path is explicit; status/preflight never open a project, select a "
            "session or run DRC, while `drc` permits only one fixed native read "
            "after identity preflight. No subcommand starts a GUI fallback. "
            "Static installation metadata is not runtime verification."
        ),
    )
    lceda_sub = lceda.add_subparsers(dest="lceda_command", required=True)
    status = lceda_sub.add_parser(
        "status",
        help="Inspect one explicit installation and its closed runtime probes.",
        description=(
            "Read installation metadata, then query doctor and session list "
            "through the closed internal runner. No session is selected "
            "automatically; an empty, non-JSON or failed answer is refused and "
            "the result stays not runtime verified."
        ),
    )
    status.add_argument(
        "--cli", required=True, metavar="PATH",
        help="Explicit lceda-pro.exe path or its installation directory.",
    )
    status.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned status JSON to PATH; its parent must already exist.",
    )
    preflight = lceda_sub.add_parser(
        "preflight",
        help="Verify one explicit session is focused on the expected project/page.",
        description=(
            "Run a fixed identity-only read for the explicitly named session. "
            "The command never chooses from session list, opens/closes a session, "
            "runs DRC, or returns a boardwise verdict."
        ),
    )
    preflight.add_argument(
        "--cli", required=True, metavar="PATH",
        help="Explicit lceda-pro.exe path or its installation directory.",
    )
    preflight.add_argument("--session", required=True, metavar="ID")
    preflight.add_argument("--project", required=True, metavar="UUID")
    preflight.add_argument("--page", required=True, metavar="UUID")
    preflight.add_argument(
        "--page-type", required=True, choices=("schematic", "pcb"),
        help="Expected focused page type.",
    )
    preflight.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned preflight JSON to PATH; its parent must already exist.",
    )

    # DRC is deliberately a separate, fixed operation family.  It is not an
    # escape hatch for arbitrary `invoke` JavaScript and it does not reuse the
    # bridge/checkup path: the caller gets the host's native payload as evidence
    # only, after an identity read against the explicitly named session.
    drc = lceda_sub.add_parser(
        "drc",
        help="Collect one read-only native LCEDA DRC evidence envelope.",
        description=(
            "Run one fixed official LCEDA DRC read after an identity-only preflight. "
            "The session, project and page are explicit; the command never opens, "
            "switches, saves or closes a document, falls back to bridge/offline "
            "results, or emits a Boardwise verdict."
        ),
    )
    drc_sub = drc.add_subparsers(dest="lceda_drc_command", required=True)
    pcb = drc_sub.add_parser(
        "pcb",
        help="Read PCB_Drc.getDrcResult or PCB_Drc.checkDetailed.",
        description=(
            "Collect native PCB DRC evidence. `cached` reads the host's cached "
            "result; `get-fresh` requests one fresh detailed result."
        ),
    )
    pcb.add_argument(
        "--mode", required=True, choices=("cached", "get-fresh"),
        help="Native PCB operation to call exactly once after preflight.",
    )
    pcb.add_argument("--cli", required=True, metavar="PATH",
                     help="Explicit lceda-pro.exe path or its installation directory.")
    pcb.add_argument("--session", required=True, metavar="ID")
    pcb.add_argument("--project", required=True, metavar="UUID")
    pcb.add_argument("--page", required=True, metavar="UUID")
    pcb.add_argument(
        "--include-groups", action="store_true",
        help="Ask fresh PCB DRC for native groups; rejected for cached mode.",
    )
    pcb.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned DRC evidence JSON to PATH; its parent must already exist.",
    )
    schematic = drc_sub.add_parser(
        "schematic",
        help="Read SCH_Drc.check(true, false, true) for the focused schematic page.",
        description=(
            "Collect the host's fresh schematic DRC error array after identity "
            "preflight. There is no cached mode and no PCB groups option."
        ),
    )
    schematic.add_argument("--cli", required=True, metavar="PATH",
                           help="Explicit lceda-pro.exe path or its installation directory.")
    schematic.add_argument("--session", required=True, metavar="ID")
    schematic.add_argument("--project", required=True, metavar="UUID")
    schematic.add_argument("--page", required=True, metavar="UUID")
    schematic.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned DRC evidence JSON to PATH; its parent must already exist.",
    )

    # The netlist family is a separate, single schematic text read.  There is
    # deliberately no `--format`: the adapter always asks for the fixed
    # `Protel2` text and never exposes `invoke`, `setNetlist` or a save route.
    netlist = lceda_sub.add_parser(
        "netlist",
        help="Read the focused schematic's native netlist text (fixed Protel2).",
        description=(
            "Read the native Protel2 netlist after an "
            "identity-only schematic preflight. The session, project and page "
            "are explicit; the format is fixed and there is no write-back, no "
            "PCB DRC, no render and no boardwise verdict."
        ),
    )
    netlist_sub = netlist.add_subparsers(dest="lceda_netlist_command", required=True)
    netlist_schematic = netlist_sub.add_parser(
        "schematic",
        help="Read the Protel2 netlist for the focused schematic page.",
        description=(
            "Collect the host's Protel2 netlist text after identity preflight. "
            "Empty text is NETLIST_EMPTY and incomplete; it is never a clean or "
            "zero-net result."
        ),
    )
    netlist_schematic.add_argument(
        "--cli", required=True, metavar="PATH",
        help="Explicit lceda-pro.exe path or its installation directory.",
    )
    netlist_schematic.add_argument("--session", required=True, metavar="ID")
    netlist_schematic.add_argument("--project", required=True, metavar="UUID")
    netlist_schematic.add_argument("--page", required=True, metavar="UUID")
    netlist_schematic.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned netlist evidence JSON to PATH; its parent must already exist.",
    )

    # The render family is a separate, single native PNG read.  There is no
    # caller-selected file name, resolution, format or path inside the host
    # call: the only local path is `--out`, which must be a new file.
    render = lceda_sub.add_parser(
        "render",
        help="Render the focused schematic to one local native PNG artifact.",
        description=(
            "Run one fixed SCH_ManufactureData.getPngFile() read after an "
            "identity-only schematic preflight and write the returned PNG to a "
            "new local file. The host call takes no arguments; an existing "
            "--out is refused rather than overwritten, and the result is "
            "evidence, not a visual or boardwise verdict."
        ),
    )
    render_sub = render.add_subparsers(dest="lceda_render_command", required=True)
    render_schematic = render_sub.add_parser(
        "schematic",
        help="Read getPngFile() for the focused schematic page.",
        description=(
            "Collect the host's native schematic PNG after identity preflight. "
            "No file name, resolution or format is caller-selectable. An "
            "undefined File is RENDER_EMPTY. A multi-page ZIP must match the "
            "entire schematic page list by name and number; ambiguous archives "
            "are refused. Only the focused PNG is written to a new --out path."
        ),
    )
    render_schematic.add_argument(
        "--cli", required=True, metavar="PATH",
        help="Explicit lceda-pro.exe path or its installation directory.",
    )
    render_schematic.add_argument("--session", required=True, metavar="ID")
    render_schematic.add_argument("--project", required=True, metavar="UUID")
    render_schematic.add_argument("--page", required=True, metavar="UUID")
    render_schematic.add_argument(
        "--out", required=True, metavar="IMAGE",
        help="New local PNG path; its parent must exist and the file must not.",
    )
    render_schematic.add_argument(
        "--json", dest="json_path", default="", metavar="PATH",
        help="Write the versioned render evidence JSON to PATH; its parent must already exist.",
    )


def dispatch_assembly(
    args: argparse.Namespace,
    handler: Callable[[argparse.Namespace], int],
) -> int:
    """Resolve an assembly-owned handler at call time."""
    return handler(args)


def register_pcb_parser(sub: Any) -> None:
    """038Y5: `pcb gate` — the read-only last step after a board change."""
    pcb = sub.add_parser(
        "pcb",
        help="Read-only PCB gate: the editor's own DRC, then a fresh checkup.",
    )
    # `pcb_sub`, not `gate_commands`: tests/test_doc_claims._cli_commands reads the
    # registration text with `(\w+)_sub = <parser>.add_subparsers`, so a variable
    # without that suffix hides `pcb gate` from the command guard entirely.
    pcb_sub = pcb.add_subparsers(dest="pcb_command", required=True)
    gate = pcb_sub.add_parser(
        "gate",
        help=(
            "Run the host PCB DRC and a fresh checkup against the active board and "
            "report one verdict (0 GREEN / 2 RED / 3 cannot be stated)."
        ),
        description=(
            "The read-only last step after a board change. `doc.list` must show the "
            "active document to be a PCB in the project the caller named — the gate "
            "never switches documents and never falls back to the first board listed — "
            "then `pcb.drc_check` (strict, no editor UI, verbose leaves) and a fresh "
            "`boardwise checkup` run on the same project/instance/port with a report "
            "directory of its own at DIR/checkup. Nothing is written to the design: "
            "there is no doc.open, no save, no autofix and no --skip-checkup, so the "
            "DRC is asked exactly once. `DIR` must be a new directory (parents may be "
            "created); an existing one is refused before anything is read, because a "
            "report already in there is some earlier run's. GREEN requires all of: DRC "
            "checked, available, untruncated, errors=0; checkup actually ran; its "
            "completion.verdict complete or complete-with-open-items; no ERROR; no "
            "declared coverage gap (modelEmpty/parseIncomplete/rulesErrored/"
            "recordsDropped/rulesRefused/pagesDropped/boardsEmpty/pcbReviewMissing); and "
            "the report's own exitCode equal to "
            "the run's. Exit 2 = RED (errors found), exit 3 = INCOMPLETE or an input, "
            "identity or output that cannot be used — an `incomplete` checkup outranks "
            "an ERROR, because a review that did not see the whole board cannot be "
            "quoted as having found them all."
        ),
    )
    gate.add_argument(
        "--out",
        required=True,
        metavar="DIR",
        help=(
            "New directory for this run's gate-report.json and the checkup inside it "
            "(DIR/checkup). Must not exist yet — the gate never reuses a directory."
        ),
    )
    gate.add_argument(
        "--project",
        default="",
        help=(
            "Which editor project to gate, by name or uuid (023). Checked verbatim "
            "against what doc.list reports; a mismatch is refused, never re-routed."
        ),
    )
    gate.add_argument(
        "--instance",
        default="",
        help=(
            "The same choice spelled as the window key `bridge status` prints — and the "
            "only identity the gate accepts when doc.list cannot prove the project."
        ),
    )
    gate.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190)."
    )

    net_path = pcb_sub.add_parser(
        "net-path",
        help=(
            "Offline copper-path evidence between two pads of one board "
            "(0 CONNECTED / 2 NOT_PROVEN / 3 INDETERMINATE or refused)."
        ),
        description=(
            "Read-only, offline, no report file: is there an ordered chain of the "
            "copper primitives this batch supports (pad, straight track, via) that "
            "physically joins these two pads of this net on this board? The answer is "
            "machine JSON on stdout and one of three verdicts. CONNECTED means a path "
            "was walked; every hop shares a copper layer and the pair's copper bodies "
            "meet under the repository's own measurement, and a net *name* is never "
            "the evidence. NOT_PROVEN means the supported graph had no path **and** "
            "nothing unknown could change that — it says 「this batch's copper "
            "inventory did not prove a connection」, not 「开路」: copper pour, PLANE "
            "layers and ARC copper are outside the graph (see `ignored` and `scope`), "
            "so read the JSON's `scope` before quoting a negative. INDETERMINATE "
            "means the input does not hold (a reference that is not REF.PAD, an "
            "unknown or ambiguous pad, two nets, or an unreadable layer table) or some "
            "evidence gap could overturn a negative answer. `FILE` must be an .epro2 "
            "archive or an .eprj3 folder project — KiCad, a lone .epcb2 and the live "
            "editor are refused by name, because this batch reads archives only. A "
            "container with several boards needs `--board`, matched verbatim against "
            "the title or board uuid the review runner reports; the first board is "
            "never assumed. This batch does not expose --through, --layer, --json or "
            "--project: order and measurement are the core batch's next step, and a "
            "loose flag would promise evidence that is not there."
        ),
    )
    net_path.add_argument(
        "file",
        metavar="FILE",
        help="An .epro2 archive or an .eprj3 folder project (read-only).",
    )
    net_path.add_argument(
        "--from",
        dest="from_ref",
        required=True,
        metavar="REF.PAD",
        help="Start pad as DESIGNATOR.PAD, for example U9.2.",
    )
    net_path.add_argument(
        "--to",
        dest="to_ref",
        required=True,
        metavar="REF.PAD",
        help="Destination pad as DESIGNATOR.PAD, for example CN3.1.",
    )
    net_path.add_argument(
        "--board",
        default="",
        metavar="TITLE_OR_UUID",
        help=(
            "Which board to ask about, by title or board uuid. Required when the "
            "container holds more than one board; a name that matches nothing or "
            "several boards is refused, never resolved by position."
        ),
    )
    net_path.add_argument(
        "--return-evidence",
        dest="return_evidence",
        action="store_true",
        help=(
            "Add returnEvidence on via and poured copper dependence without "
            "changing the verdict or exit code."
        ),
    )

    connection = pcb_sub.add_parser(
        "connection",
        help=(
            "Online, read-only host evidence that two pads sit on the same copper "
            "(0 CONNECTED / 2 NOT_PROVEN / 3 INDETERMINATE or refused)."
        ),
        description=(
            "Read-only, online, no report file: did the running editor itself hand "
            "back proof that these two named pads share copper? The answer is one "
            "machine JSON on stdout (`schema` = `boardwise.pcbConnection/1`) and one "
            "of three verdicts. `CONNECTED` means a **typed, sourced direct** "
            "intersection was found — both ends' `getConnectedPrimitives(false)` "
            "answers name the same Line/Arc, or one end's direct answer names the "
            "other end's pad — and every `sharedId` names the calls it came from. "
            "**This contract is direct-only**: it never reads `getEntireTrack`, "
            "because on a real net that call answered ids belonging to copper "
            "components the offline model separates (see the action's "
            "`evidence/559/entire-track-rejection.json` entry), so an id set is not "
            "a connected component. Multi-hop copper needs its own graph contract "
            "and is not claimed. **`sharedIds` is intersection evidence, not a "
            "path**: no hop order, net length or DRC conclusion is claimed. "
            "`NOT_PROVEN` (exit 2) means the host gave no direct shared primitive "
            "**and** nothing was withheld — it says 「在 direct 范围内两端没有共享图元」, "
            "**not 「开路」**: via/fill/pour adjacency and multi-hop copper are "
            "outside this contract and appear in `unknown`/`scope`. When the probe "
            "answers, `INDETERMINATE` (exit 3) is a **measured** answer: an end that "
            "did not resolve to exactly one pad, an empty or differing net, a failed "
            "direct call, a directly connected primitive that is not a proof type "
            "(`direct-non-proof-type`), a legacy `tracks[]` "
            "(`entire-track-unsupported`), or any "
            "other gap that could overturn a negative. A **refusal** is a different "
            "thing and never prints a verdict: a focus that is not a read-only PCB "
            "page, a missing connector, an older build without the action and a "
            "malformed REF.PAD each write one line on stderr with an **empty stdout** "
            "at exit 3, so an unasked question is never printed as a verdict. The "
            "focused PCB **is** the board identity: there is no FILE, no `--board` "
            "and no `--live`, the command never opens or switches a document, and "
            "it never writes a design — the only two actions it reaches are "
            "`sys.probe` (the version pair, whose unreadable half is named in "
            "`missing` with a reason in `error`) and the `risk: read` "
            "`pcb.connection_probe`."
        ),
    )
    connection.add_argument(
        "--from",
        dest="from_ref",
        required=True,
        metavar="REF.PAD",
        help="One end as DESIGNATOR.PAD, for example U9.2.",
    )
    connection.add_argument(
        "--to",
        dest="to_ref",
        required=True,
        metavar="REF.PAD",
        help="The other end as DESIGNATOR.PAD, for example CN3.1.",
    )
    connection.add_argument(
        "--project",
        default="",
        help=(
            "Which editor project to ask, by name or uuid (023). Passed to the "
            "daemon's router; a mismatch is refused there, never re-routed."
        ),
    )
    connection.add_argument(
        "--instance",
        default="",
        help="The same choice spelled as the window key `bridge status` prints.",
    )
    connection.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190)."
    )

    path = pcb_sub.add_parser(
        "path",
        help=(
            "Online, read-only multi-hop copper path between two pads "
            "(0 CONNECTED / 2 NOT_PROVEN / 3 INDETERMINATE or refused)."
        ),
        description=(
            "Read-only, online, no report file: is there an ordered, hop-by-hop "
            "sourced copper path between these two named pads of the focused PCB? "
            "The answer is one machine JSON on stdout (`schema` = "
            "`boardwise.pcbLivePath/1`) and one of three states. `CONNECTED` (exit "
            "0) means a walk was found whose every hop is backed by a reciprocal "
            "host answer — a pad's own `getConnectedPrimitives(false)` naming a "
            "Line, or two vertices whose `getAdjacentPrimitives()` name each "
            "other — and every hop carries the host call it came from. An "
            "unrelated gap does not overturn a positive answer but is disclosed "
            "beside it (`coverage.partial`). `NOT_PROVEN` (exit 2) means the whole "
            "reachable legal graph was exhausted with no truncation, no error, no "
            "unexpanded `frontier` and both ends complete — it says 「在这张已证图上"
            "没有找到路径」, **not 「开路」**: Arc, pad↔via contact, poured copper and "
            "every unproven type are named in `unknown`/`ignored`, so read `scope` "
            "before quoting a negative. `INDETERMINATE` (exit 3) is the honest "
            "default: an input that does not hold (an end that is not exactly one "
            "pad, the same pad twice, two nets, a failed direct call) or any "
            "evidence gap that could change a negative answer. `coverage.complete` "
            "is the connector's own summary and is never a premise — every "
            "truncation is re-derived from the individual readings. A **refusal** "
            "is a different thing and never prints a verdict: a focus that is not "
            "a read-only PCB page, a missing connector, an older build without the "
            "action and a malformed REF.PAD each write one line on stderr with an "
            "**empty stdout** at exit 3. The focused PCB **is** the board "
            "identity: there is no FILE, no `--board` and no `--live`, the command "
            "never opens or switches a document, and it never writes a design — "
            "the only two actions it reaches are `sys.probe` (the version pair, "
            "whose unreadable half is named in `missing` with a reason in `error`, "
            "and which never changes the state) and the `risk: read` "
            "`pcb.path_probe`. `--json PATH` writes that same JSON to PATH through "
            "a sibling temporary file and `os.replace` and leaves stdout empty; a "
            "write that fails names the reason at exit 3, prints no state and "
            "discloses the temporary file it left behind (it is never deleted "
            "here)."
        ),
    )
    path.add_argument(
        "--from",
        dest="from_ref",
        required=True,
        metavar="REF.PAD",
        help="One end as DESIGNATOR.PAD, for example U9.2.",
    )
    path.add_argument(
        "--to",
        dest="to_ref",
        required=True,
        metavar="REF.PAD",
        help="The other end as DESIGNATOR.PAD, for example CN3.1.",
    )
    path.add_argument(
        "--project",
        default="",
        help=(
            "Which editor project to ask, by name or uuid (023). Passed to the "
            "daemon's router; a mismatch is refused there, never re-routed."
        ),
    )
    path.add_argument(
        "--instance",
        default="",
        help="The same choice spelled as the window key `bridge status` prints.",
    )
    path.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190)."
    )
    path.add_argument(
        "--json",
        dest="json_path",
        default="",
        metavar="PATH",
        help=(
            "Write the same JSON to PATH instead of stdout, through a temporary "
            "file in the same directory and an atomic replace. The parent "
            "directory may be created; a failed write exits 3 without printing a "
            "state and names the temporary file it left behind."
        ),
    )

    power_loop = pcb_sub.add_parser(
        "power-loop",
        help=(
            "Offline DC estimate of a declared supply/sense/return loop "
            "(0 estimated / 2 partial / 3 refused)."
        ),
        description=(
            "Read a declared DC loop offline and print boardwise.pcbPowerLoop/1 JSON. "
            "Each leg requires a single-layer chain of straight tracks. The unloaded "
            "sense tap must share the start and a prefix of the supply path. "
            "The 20 °C estimate covers track copper only. Vias, pours and uncertain "
            "current splits prevent estimation. Exit 0 for an estimate, 2 for partial "
            "evidence and 3 for rejected input or board selection."
        ),
    )
    power_loop.add_argument(
        "file",
        metavar="FILE",
        help="An .epro2 archive or an .eprj3 folder project (read-only).",
    )
    power_loop.add_argument(
        "--conditions",
        required=True,
        metavar="FILE",
        help=(
            "UTF-8 JSON object with supply, sense and return REF.PAD pairs, "
            "positive current_a and copper_um, and sense_current_a set to 0."
        ),
    )
    power_loop.add_argument(
        "--board",
        default="",
        metavar="TITLE_OR_UUID",
        help=(
            "Select one board by exact title or board UUID. Required for multiple boards."
        ),
    )

    clearance = pcb_sub.add_parser(
        "net-clearance",
        help=(
            "Offline closest cross-net copper of one declared pair "
            "(0 measured / 2 partial / 3 refused)."
        ),
        description=(
            "Measure two nets on one offline board. The JSON "
            "(boardwise.pcbNetClearance/1) reports same-layer and projected distances "
            "separately. Edge coordinates require supported rectangular pads. Missing "
            "product conditions leave the optional gap screen pending. Check "
            "screen.status and ipc.status independently. Exit 0 means complete "
            "evidence, even for a failed screen. Exit 2 means partial evidence or a "
            "usage error. Exit 3 means refused input. This is a planar measurement "
            "only."
        ),
    )
    clearance.add_argument(
        "file",
        metavar="FILE",
        help="An .epro2 archive or an .eprj3 folder project (read-only).",
    )
    clearance.add_argument(
        "--net-a",
        dest="net_a",
        required=True,
        metavar="NET",
        help="One net of the pair, by its exact net name (for example HV).",
    )
    clearance.add_argument(
        "--net-b",
        dest="net_b",
        required=True,
        metavar="NET",
        help="The other net of the pair, by its exact net name (for example LV).",
    )
    clearance.add_argument(
        "--conditions",
        default=None,
        metavar="FILE",
        help=(
            "UTF-8 JSON with conditions (workingVoltageV, pollutionDegree, "
            "insulationType, altitudeM) and rails (net names mapped to numeric "
            "volts). Omitted fields leave the screen pending."
        ),
    )
    clearance.add_argument(
        "--safety-gap",
        dest="safety_gap",
        default=None,
        metavar="FILE",
        help=(
            "UTF-8 JSON boardwise.safetyGap/1 table (groupA, groupB, minimumMm) for "
            "the same pair. The minimum is the caller's; none is supplied here."
        ),
    )
    clearance.add_argument(
        "--board",
        default="",
        metavar="TITLE_OR_UUID",
        help=(
            "Which board to ask about, by title or board uuid. Required when the "
            "container holds more than one board; a name that matches nothing or "
            "several boards is refused, never resolved by position."
        ),
    )


def dispatch_pcb(
    args: argparse.Namespace,
    checkup: Callable[[argparse.Namespace], int],
    bridge: Callable[[argparse.Namespace], Any],
) -> int:
    """Route `pcb` by its subcommand, keeping `gate` on its own adapter."""
    if getattr(args, "pcb_command", "") == "connection":
        from .. import pcb_connection

        return pcb_connection.run_cli_connection(args, bridge=bridge)
    if getattr(args, "pcb_command", "") == "path":
        from .. import pcb_path

        return pcb_path.run_cli_path(args, bridge=bridge)
    if getattr(args, "pcb_command", "") == "net-path":
        from .. import pcb_netpath

        return pcb_netpath.run_cli_net_path(args)
    if getattr(args, "pcb_command", "") == "power-loop":
        from .. import pcb_netpath

        return pcb_netpath.run_cli_power_loop(args)
    if getattr(args, "pcb_command", "") == "net-clearance":
        from .. import pcb_netpath

        return pcb_netpath.run_cli_net_clearance(args)
    return dispatch_pcb_gate(args, checkup=checkup, bridge=bridge)


def dispatch_pcb_gate(
    args: argparse.Namespace,
    checkup: Callable[[argparse.Namespace], int],
    bridge: Callable[[argparse.Namespace], Any],
) -> int:
    """Hand the run to the assembly-owned gate, with the two cli-side callables."""
    from .. import pcb_gate

    return pcb_gate.run_cli_gate(args, checkup=checkup, bridge=bridge)
