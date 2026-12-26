"""Draw CLI parser registration and runtime dispatch (540B4).

Only command-surface assembly lives here; drawing decisions remain in the engines.
This module never imports :mod:`boardwise.cli`. The assembly layer supplies the
historical handler registry at call time, so existing monkeypatches keep their
observable behavior and the command module cannot become a second implementation.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Mapping
from typing import Any

from ..engines.generate import DEFAULT_NAMING_STRATEGY, NAMING_STRATEGIES

#: Where `draw islands propose` writes when no `--out` is given.  A directory of
#: its own rather than beside `outputs/054_drawcompile`: a proposal is not a
#: drawing, and the two must not be mistaken for each other in a directory listing.
DEFAULT_ISLANDS_OUT = "outputs/530e_islands"
EDIT_DIRECTIONS = ("value", "mpn")
#: `draw move-propose --strategy` vocabulary, in the engine's own spelling and
#: order (:data:`boardwise.engines.agentadjusted.STRATEGIES`). This module's
#: import whitelist is `engines/generate.py` + `core/portmeta.py`, so the engine
#: is not imported here; `tests/test_agentadjusted.py` pins the two lists equal
#: and the default to the engine's `STRATEGY_DIRECT`. `direct-move` is the
#: existing `edit plan --move` command; `recompile-with-locks` adds the group's
#: page locks as data for the existing PresentationSpec compiler.
MOVE_STRATEGIES = ("direct-move", "recompile-with-locks")
DEFAULT_MOVE_STRATEGY = "direct-move"


class _ParentDrawOption(argparse.Action):
    """A legacy `draw` option that also records *that it was given* (565f §⑦).

    The namespace value cannot answer "was this stated?": a subcommand that
    registers the same option (`--render` on `draw apply` / `draw lint`) parses
    into a fresh namespace and copies its own default over the parent's value,
    and `--naming auto` is stated while the value equals the default. The flag
    string is appended to a private attribute no subparser touches, so the
    position survives the parse.
    """

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        _record_parent_draw_option(namespace, option_string)


class _ParentDrawSwitch(_ParentDrawOption):
    """`store_true` semantics, with the flag recorded as given."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(
            option_strings, dest, nargs=0, const=True, default=False, **kwargs
        )

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, True)
        _record_parent_draw_option(namespace, option_string)


def _record_parent_draw_option(
    namespace: argparse.Namespace, option_string: str | None
) -> None:
    if not option_string:
        return
    seen = getattr(namespace, "_parent_draw_seen", None)
    if not isinstance(seen, list):
        seen = []
        setattr(namespace, "_parent_draw_seen", seen)
    if option_string not in seen:
        seen.append(option_string)


def register_draw_parser(sub: Any, *, force_help: str) -> None:
    """Register the legacy draw flow and its seven subcommands, in old order."""
    from ..core.portmeta import default_port_meta_path

    draw = sub.add_parser(
        "draw",
        help=(
            "Redraw a golden board on a blank schematic page through the "
            "bridge and diff the result per pin (task 006). With --spec the plan "
            "is assembled from block templates instead of replayed from the "
            "golden page (task 008a), and the spec first passes the product "
            "validation gates — a refused spec draws nothing (009-M0). "
            "Exit 0 equal / 1 differences or failures / 2 bad input / "
            "3 a write's outcome is unknown (a timeout or a dropped connection), "
            "which outranks 0 and 1 — the page's state cannot be stated."
        ),
    )
    draw.add_argument(
        "--from", dest="from_file", default=None, action=_ParentDrawOption,
        help="Path to the golden .epro2 whose connectivity is the design input.",
    )
    draw.add_argument(
        "--spec", default=None, action=_ParentDrawOption,
        help=(
            "Path to a board spec. The design is assembled from its block "
            "templates; --from is then only used for the double-check."
        ),
    )
    draw.add_argument(
        "--golden", default=None, action=_ParentDrawOption,
        help=(
            "With --spec: the .epro2 to double-check the spec netlist against "
            "**before** anything is created. A mismatch aborts the run."
        ),
    )
    draw.add_argument(
        "--yes", action=_ParentDrawSwitch,
        help="Skip the execution gate (print the plan and go).",
    )
    draw.add_argument(
        "--screenshot", default=None, action=_ParentDrawOption,
        help="Where to write the post-draw canvas screenshot (PNG path).",
    )
    draw.add_argument(
        "--overrides", default=None, action=_ParentDrawOption,
        help=(
            "Golden-corrections sidecar (JSON). Default: the file next to the "
            "golden fixture, `<stem>.overrides.json`. The fixture itself is "
            "evidence and is never edited; the sidecar carries the corrections "
            "and every hit is reported with its provenance."
        ),
    )
    draw.add_argument(
        "--render", default=None, action=_ParentDrawOption,
        help=(
            "Where to write the acceptance image — an `export.render` document "
            "render (PNG). A viewport screenshot is NOT evidence (cached frames)."
        ),
    )
    draw.add_argument(
        "--solver", action=_ParentDrawSwitch,
        help=(
            "Use the generic layout solver instead of replaying the golden "
            "page's own geometry (the default)."
        ),
    )
    draw.add_argument(
        "--naming", choices=NAMING_STRATEGIES, default=DEFAULT_NAMING_STRATEGY,
        action=_ParentDrawOption,
        help=(
            "How signal nets are named (default: %(default)s). "
            "auto: name a signal net only when it is long or cross-page — "
            "everything else is read off its wires (a net label is an "
            "electrical net port in EasyEDA, so naming everything buries "
            "connections); "
            "wire: the wire carries the net name only; "
            "text: wire plus a decorative text label beside every signal net "
            "(visible, not an electrical object — the report says so); "
            "label: the native net-label API (needs an EDA v4 host; dormant); "
            "none: no signal names at all. Rails always keep their flags."
        ),
    )
    draw.add_argument(
        "--port-meta", default=default_port_meta_path(), action=_ParentDrawOption,
        help=(
            "Spec mode only: the port-metadata sidecar the pre-draw validation "
            "reads (default: %(default)s, same convention as `validate`). "
            "Without it the levels and power-tree gates answer \"cannot tell\", "
            "which refuses the draw."
        ),
    )
    draw.add_argument(
        "--library", default="", action=_ParentDrawOption,
        help=(
            "Spec mode only: curated part library a `part` reference in the "
            "spec can cite (default: none; a part citation without a library "
            "is undecidable, which refuses the draw)."
        ),
    )
    # ---- 054 stage C1: the compiled drawing's three commands ----------------
    #
    # The group sits *beside* the 006 flow rather than replacing it: the legacy
    # invocation carries no positional (`draw --spec X`), so an optional
    # subparsers group leaves it untouched, and `draw compile|plan|apply` are the
    # compiled-drawing path (053's `LayoutPlan`, landed through a ChangePlan).
    draw_sub = draw.add_subparsers(dest="draw_command", required=False)

    draw_compile = draw_sub.add_parser(
        "compile",
        help=(
            "Offline: compile two specs into legal drawings, rank them, and write "
            "the previews (053 stage B, task 054)."
        ),
        description=(
            "The compiler that turns a CircuitSpec + PresentationSpec + a symbol "
            "library into the legal drawings that survived its hard gate, best "
            "first — at most eight, and one or two is a normal success. It prints "
            "the ranking "
            "(the layers are compared, never summed), the four refusal categories "
            "with the action that would fix each one, and writes one SVG preview "
            "and one LayoutPlan JSON per candidate. Nothing here touches the "
            "editor. Exit 0 at least one candidate / 5 the compiler refused or an "
            "input could not be read."
        ),
    )
    draw_compile.add_argument(
        "--circuit", required=True, metavar="PATH", help="The CircuitSpec JSON.",
    )
    draw_compile.add_argument(
        "--presentation", required=True, metavar="PATH",
        help="The PresentationSpec JSON (the grammar to draw the circuit in).",
    )
    draw_compile.add_argument(
        "--profiles", required=True, metavar="PATH",
        help=(
            "The symbol library: `{\"profiles\": [SymbolProfile, …]}`, a bare list, "
            "or a symbolRef -> SymbolProfile mapping. Every symbol the circuit "
            "cites must be in it, with the geometry the layout is drawn against."
        ),
    )
    draw_compile.add_argument(
        "--page-box", default=None, metavar="X0,Y0,X1,Y1",
        help=(
            "The sheet the drawing must fit in, in canvas units. Given, the "
            "drawing is anchored at that page's own top-left corner, so the "
            "plan's coordinates are canvas coordinates a landing can use."
        ),
    )
    draw_compile.add_argument(
        "--preflight", default=None, metavar="PATH",
        help=(
            "The `boardwise draw preflight --json` report for the page this drawing "
            "is for: its proved `pageBox` is the sheet (and its `sheetAttrs` the "
            "page's own title block), so a drawing is compiled for the sheet the "
            "page really is instead of a stated guess. A refused or sheetless "
            "report is refused by name — this never falls back to A4. An explicit "
            "--page-box must agree with it."
        ),
    )
    draw_compile.add_argument(
        "--out", dest="out_path", default=None, metavar="DIR",
        help="Where the previews go (default: outputs/054_drawcompile).",
    )
    draw_compile.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    draw_compile.add_argument(
        "--intent", default="", metavar="PATH",
        help=(
            "The DesignIntent contract the grammar reads (095 A4 / 090 A1) — today "
            "the branch order of a `power-entry` drawing and the core of an "
            "`ic-periphery` one: a `decisions[]` entry that says which branch "
            "clamps the rail places it nearest the inlet, and a `blocks[]` entry "
            "whose parts name exactly one multi-pin part of the drawing says which "
            "part it is arranged around, so the fact is stated once for the review "
            "and the drawing alike. Explicit "
            "path only: this command compiles before anything names a project, so "
            "the user-level default (`~/.boardwise/design-intent/<uuid>.json`) has "
            "no uuid to be found from. `PresentationSpec.modules[].branchOrder` "
            "still outranks it, and the two disagreeing is a refusal naming both."
        ),
    )

    draw_plan = draw_sub.add_parser(
        "plan",
        help="Offline (or page-bound): one candidate -> the ChangePlan a human authorises.",
        description=(
            "Turn candidate N of a compiled drawing into a `draw-module` "
            "ChangePlan: every part with its recipe, its library symbol and its "
            "pose, every wire, every rail flag, the netlist the finished page must "
            "show, and the guards (both spec digests, the layout digest, the "
            "library geometry table, the page and its primitive census). With "
            "--page (or --project) the designators come from the page *and* the "
            "project export (036b), the census is recorded and the project's "
            "findings become the baseline. Exit 0 planned / 5 refused / 3 the "
            "daemon is unreachable for the live legs."
        ),
    )
    draw_plan.add_argument(
        "--circuit", required=True, metavar="PATH", help="The CircuitSpec JSON.",
    )
    draw_plan.add_argument(
        "--presentation", required=True, metavar="PATH", help="The PresentationSpec JSON.",
    )
    draw_plan.add_argument(
        "--profiles", required=True, metavar="PATH", help="The symbol library JSON.",
    )
    draw_plan.add_argument(
        "--candidate", type=int, default=0, metavar="N",
        help="Which compiled candidate to land (default: 0, the ranked leader).",
    )
    draw_plan.add_argument(
        "--layout", default=None, metavar="PATH",
        help=(
            "Preflight this saved PageLayoutPlan without compiling again. The file "
            "selects the candidate; --candidate must remain 0. Specs and profiles "
            "are still required and checked. The sheet defaults to the document; "
            "an explicit --page-box must match it."
        ),
    )
    draw_plan.add_argument(
        "--lcsc", action="append", default=None, metavar="R1=C25744",
        help=(
            "The LCSC number of a part the circuit spec does not carry one for. "
            "Repeatable. Without it (and without the spec's own `lcsc`) the plan "
            "is refused naming the parts: a compiled drawing places library "
            "devices, and an unverified part is never placed silently."
        ),
    )
    draw_plan.add_argument(
        "--value", action="append", default=None, metavar="R2=4k7",
        help=(
            "The value of a part the circuit spec states none for. Repeatable. "
            "The value is what the read-back and the reviewer compare."
        ),
    )
    draw_plan.add_argument(
        "--page-box", default=None, metavar="X0,Y0,X1,Y1",
        help="The sheet to draw into (see `draw compile --page-box`).",
    )
    draw_plan.add_argument(
        "--preflight", default=None, metavar="PATH",
        help=(
            "The `boardwise draw preflight --json` report for the page this plan is "
            "for (see `draw compile --preflight`). Bound to a live page, the sheet is "
            "still re-read off that page before anything is compiled or built, and a "
            "report that disagrees with it is refused (`page-size-mismatch`)."
        ),
    )
    draw_plan.add_argument(
        "--keep-names", action="store_true",
        help=(
            "Land every part under its spec id instead of a freshly allocated "
            "number (121c: the engineer's `C10` stays `C10`, not a renumbered "
            "`C3`). Checked, not forced — a spec id already in the page/project "
            "pool refuses the plan by name, because the host would rename it "
            "mid-run (036b)."
        ),
    )
    draw_plan.add_argument(
        "--page", default=None, metavar="UUID",
        help=(
            "Bind the plan to a page: its census, its designator pool (with the "
            "project export's) and its findings are read live and recorded."
        ),
    )
    draw_plan.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help="Write the ChangePlan JSON here (default: print it to stdout).",
    )
    draw_plan.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    draw_plan.add_argument(
        "--intent", default="", metavar="PATH",
        help=(
            "The DesignIntent contract the grammar reads (095 A4) — see "
            "`draw compile --intent`. It travels into the compilation (the layout "
            "this plan lands was drawn with it) and, since 094, into the findings "
            "baseline the plan records for a bound page."
        ),
    )
    draw_plan.add_argument(
        "--agent-proposal", default=None, metavar="PATH",
        help=(
            "Versioned boardwise.agent-adjusted-layout/1 proposal JSON: instead "
            "of running draw compile, prove the declared agent seats, rail mode "
            "and signal policies offline with plan_agent_adjusted_layout and "
            "emit the same draw-module ChangePlan (land it with draw apply). "
            "Mutually exclusive with --layout; --candidate must remain 0."
        ),
    )
    draw_plan.add_argument(
        "--out-layout", dest="out_layout", default=None, metavar="PATH",
        help=(
            "Write the validated route=agent-adjusted LayoutPlan JSON here so "
            "draw apply --layout / draw plan --layout can re-check the layout "
            "digest (requires --agent-proposal and a passing proposal)."
        ),
    )

    draw_apply = draw_sub.add_parser(
        "apply",
        help="On the live page: guard, land the drawing, read it back, save, render.",
        description=(
            "Land one `draw-module` plan: the guards first (both spec digests, the "
            "layout digest, the library geometry table, the page's identity and its "
            "primitive census) with nothing written if any of them fails; then the "
            "plan's own postconditions read on the page (satisfied = "
            "already_applied, zero writes); then the parts, a pin read-back against "
            "the plan's expected offsets *before* any wire, the wires and the rail "
            "flags; then both verification legs (the editor's own netlist and the "
            "canvas), the range on a fresh export and the findings' one-way rule "
            "graded by severity (an ERROR always stops the save, a WARN unless "
            "--force, an INFO never); "
            "then the save and the render. Exit 0 applied (or already applied) / 2 "
            "the promised effect is not there / 3 the state cannot be stated or the "
            "read-back disagrees / 4 a guard refused / 5 the plan is unusable."
        ),
    )
    draw_apply.add_argument("plan", help="The ChangePlan JSON `draw plan` wrote.")
    draw_apply.add_argument(
        "--page", default=None, metavar="UUID",
        help=(
            "The page to land on, when the plan is not bound to one. Required for a "
            "repeat run (`already_applied`) unless the plan carries its page."
        ),
    )
    draw_apply.add_argument(
        "--new-page", action="store_true",
        help=(
            "Create a page for this drawing (`sch.doc.new`, a `create` action), when "
            "the plan is not bound to one and `--page` is not given. Refused (exit 5) "
            "when either is — a run cannot both land on a settled page and create one, "
            "and the flag is never ignored. The host ignores the name (pit 24), so the "
            "page's uuid is the identity and it is confirmed against the listing "
            "afterwards."
        ),
    )
    draw_apply.add_argument(
        "--page-name", default=None, metavar="NAME",
        help=(
            "The name handed to `sch.doc.new` (cosmetic: the host ignores it). Read "
            "only where a page is created; a run that creates none says so."
        ),
    )
    draw_apply.add_argument(
        "--expect-census", default=None, metavar="SHA256",
        help=(
            "The page census this run must find before it writes — the digest a "
            "previous run's report quoted. This is 054's C5 guard for a plan built "
            "offline: a page somebody changed by hand then refuses (exit 4, zero "
            "writes) instead of being drawn over."
        ),
    )
    for flag, text in (
        ("--circuit", "The CircuitSpec JSON to re-digest for the stale guard."),
        ("--presentation", "The PresentationSpec JSON to re-digest for the stale guard."),
        ("--profiles", "The symbol library, for the library-geometry guard (C6)."),
        ("--layout", "The LayoutPlan JSON to re-digest for the layout guard."),
    ):
        draw_apply.add_argument(flag, default=None, metavar="PATH", help=text)
    draw_apply.add_argument(
        "--keep-names", action="store_true",
        help=(
            "A page document only: keep every part's spec id as its designator "
            "when the plan is built at apply time (see `draw plan --keep-names`). "
            "A `draw-module` plan already carries the designators it was built "
            "with, so this flag does nothing on that route."
        ),
    )
    draw_apply.add_argument(
        "--render", default=None, metavar="PATH",
        help=(
            "Where to write the acceptance image — an `export.render` document render "
            "(PNG). A viewport screenshot is NOT evidence (cached frames)."
        ),
    )
    draw_apply.add_argument(
        "--out", dest="out_path", default=None, metavar="DIR",
        help="Where the render goes when --render is not given (default: outputs/054_apply).",
    )
    draw_apply.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    draw_apply.add_argument("--force", action="store_true", help=force_help)
    draw_apply.add_argument(
        "--page-box", default=None, metavar="X0,Y0,X1,Y1",
        help=(
            "An *extra consistency declaration* about the sheet the drawing lands "
            "on, in canvas units. It cannot replace reading the page: the landing "
            "reads the sheet off the live page itself and refuses "
            "(`landing_sheet_unreadable`) when that read states no Width/Height, "
            "even with this flag. A declaration that disagrees with the readable "
            "page is refused too (`landing_sheet_declaration_mismatch`)."
        ),
    )
    draw_apply.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to write to (023 routing hint; the daemon will not guess).",
    )
    draw_apply.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key, for a window that cannot name a project.",
    )
    draw_apply.add_argument(
        "--port", type=int, default=None, help="Daemon port (default: 61190).",
    )
    draw_plan.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to read the page, pool and findings from.",
    )
    draw_plan.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key.",
    )
    draw_plan.add_argument(
        "--port", type=int, default=None, help="Daemon port (default: 61190).",
    )

    # ---- 057 sec.5: the explicit clean-up ---------------------------------
    draw_discard = draw_sub.add_parser(
        "discard",
        help="On the live page: delete exactly one plan's drawing, identity-checked.",
        description=(
            "Take one landed drawing back off its page (057 G5): the plan's own "
            "primitives and nothing else. Every part is identified by designator, "
            "position and value before anything is deleted, every flag by net and "
            "point, every wire by net and by all of its points lying on the plan's "
            "wiring — one mismatch refuses the whole batch (exit 4, nothing "
            "deleted). Lines go first, then flags, then parts; the page is read back "
            "and everything outside the plan must be unchanged. A second run finds "
            "nothing and says so (exit 0). A page document is accepted with "
            "--circuit/--presentation/--profiles (its parts are then found by "
            "position). Exit 0 discarded or nothing to discard / 2 a delete refused "
            "or the read-back disagrees / 3 state unknown (never retried) / 4 "
            "identity mismatch or guard refused / 5 unusable input."
        ),
    )
    draw_discard.add_argument(
        "plan", help="The draw-module plan that was applied, or the page document.",
    )
    draw_discard.add_argument(
        "--page", default=None, metavar="UUID",
        help="The page the drawing is on (required when the plan is not bound to one).",
    )
    for flag, text in (
        ("--circuit", "Page document only: the CircuitSpec (values and recipes)."),
        ("--presentation", "Page document only: the PresentationSpec."),
        ("--profiles", "Page document only: the symbol library."),
    ):
        draw_discard.add_argument(flag, default=None, metavar="PATH", help=text)
    draw_discard.add_argument(
        "--save", action="store_true",
        help="Save the page after a verified clean-up (default: leave it unsaved).",
    )
    draw_discard.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    draw_discard.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to clean (023 routing hint; the daemon will not guess).",
    )
    draw_discard.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key.",
    )
    draw_discard.add_argument(
        "--port", type=int, default=None, help="Daemon port (default: 61190).",
    )

    # ---- 111: the page lint (read-only; live snapshot or a captured dump) --
    draw_lint = draw_sub.add_parser(
        "lint",
        help=(
            "Read-only readability lint of one page: 19 predicates "
            "(16 geometric + 3 netlist-only), findings by severity (task 111)."
        ),
        description=(
            "The machine gate for the defects 110's re-review caught by eye: "
            "a wire printed through a label, a value stacked on a part, a pin "
            "crossed mid-span — all purely geometric, all judgeable from one "
            "read-only page snapshot. The snapshot is the page's `sch.geometry` "
            "plus the editor's own SVG render of the same page (the render is "
            "where the text geometry lives: the host exposes no text-extent "
            "read, so every text box is estimated from the render's anchors "
            "and marked `estimate` in the findings). Default reads the live "
            "page (`--page` focuses it first, exactly like `draw apply`'s "
            "guard); `--snapshot` + `--render` replay a captured pair with no "
            "daemon at all. Exit 0 no ERROR (INFO/WARN reported) / 1 ERROR "
            "findings / 2 bad input / 3 the page's state cannot be stated."
        ),
    )
    draw_lint.add_argument(
        "--page", default=None, metavar="UUID",
        help=(
            "The page to lint (default: the focused page). Reads only: "
            "doc.open + sch.geometry + export.render format=svg — no page "
            "content is written. `doc.open` does move the editor's tab, so the "
            "focus is re-read to confirm it really moved (a page that would not "
            "open is refused, exit 3) and put back where it was before the run."
        ),
    )
    draw_lint.add_argument(
        "--snapshot", default=None, metavar="PATH",
        help=(
            "A captured `sch.geometry` dump to lint instead of the live page "
            "(offline replay; with --render there is no daemon contact)."
        ),
    )
    draw_lint.add_argument(
        "--render", default=None, metavar="PATH",
        help=(
            "The captured SVG render of the same page (the text-geometry "
            "sidecar for --snapshot; without it the text predicates answer "
            "'unreadable' and only wire/flag geometry is judged)."
        ),
    )
    draw_lint.add_argument(
        "--bodies", default=None, metavar="PATH",
        help=(
            "Per-part measured body boxes (JSON: primitiveId → [minX, minY, "
            "maxX, maxY], from `sch.geometry --params {\"bboxIds\":[id]}`). "
            "Without them L3/L4's body half answers 'unreadable' — the host "
            "gives no body extent in the page dump."
        ),
    )
    draw_lint.add_argument(
        "--netlist", default=None, metavar="PATH",
        help=(
            "A captured `sch.netlist` answer (JSON: {\"type\": \"EasyEDA\", "
            "\"text\": \"<netlist JSON>\"}, or the EasyEDA netlist itself) used "
            "by the electrical predicates: a two-terminal part whose pins share "
            "one net, one device's ground and supply pins sharing one net, and "
            "a Ground flag whose net is absent from the netlist. Works on both "
            "replay and live paths. Without it those predicates do not run and "
            "the report says so; an unreadable netlist is exit 2, never a skip."
        ),
    )
    draw_lint.add_argument(
        "--json", dest="json_path", metavar="PATH",
        help="Write the machine-readable findings report here.",
    )
    draw_lint.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to read (023 routing hint; the daemon will not guess).",
    )
    draw_lint.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key.",
    )
    draw_lint.add_argument(
        "--port", type=int, default=None, help="Daemon port (default: 61190).",
    )

    # ---- 109 A4: the intent proposer (offline, no editor) ------------------
    draw_propose = draw_sub.add_parser(
        "propose",
        help=(
            "Offline: one DesignIntent contract -> one PresentationSpec draft "
            "(module list + flow + roles, 109)."
        ),
        description=(
            "The proposer (109 A4): it reads the contract **once** and writes down a "
            "whole draft of the presentation — the module list from `blocks[]` "
            "(id/parts/kind), the flow from the nets the blocks share, the branch "
            "order from the contract's own clamping claims — instead of making every "
            "grammar read the contract one clause at a time. The draft goes through "
            "the **same** closed schema as a hand-written spec (`PresentationSpec`), "
            "so the compiler still judges it: the proposer writes, it does not decide "
            "correctness. Nothing is guessed silently — an unmapped kind, a core two "
            "sources disagree about and a flow direction no role table entry decides "
            "are left empty and **named** in the report (R3). Exit 0 a draft with at "
            "least one module / 2 an input could not be read / 5 nothing could be "
            "proposed."
        ),
    )
    draw_propose.add_argument(
        "--intent", required=True, metavar="PATH",
        help=(
            "The DesignIntent contract to turn into a draft (090 A1: "
            "`design-intent-channel.md` §二). Explicit path only, exactly as `draw "
            "compile --intent` takes it: this command runs before anything names a "
            "project, so the user-level default (`<home>/design-intent/<uuid>.json`) "
            "has no uuid to be found from (095 §8③'s recorded limit)."
        ),
    )
    draw_propose.add_argument(
        "--circuit", default="", metavar="PATH",
        help=(
            "The CircuitSpec the draft is proposed against. The netlist decides the "
            "three facts a document cannot: which groups share a net (the flow's "
            "adjacency), which part is a group's core (pin counts) and which parts "
            "hang between the rails (the branch order). Without it those three stay "
            "empty and **the report says so** — they are never guessed."
        ),
    )
    draw_propose.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help="Write the draft here (default: print it to stdout).",
    )
    draw_propose.add_argument(
        "--json", dest="json_path", metavar="PATH",
        help=(
            "Write the machine-readable proposal report: the two declared tables, "
            "one row per module with its notes, the flow edges and its undetermined "
            "candidates, what was read out of every contract element, and the list of "
            "everything that was not."
        ),
    )

    draw_islands = draw_sub.add_parser(
        "islands",
        help=(
            "Offline: propose the islands a spec has not declared, and write a "
            "judged proposal into it (530E)."
        ),
        description=(
            "The mixed-island path (`evidence/523/DESIGN.md` §5, 岳 2026-10-20: "
            "声明优先 + 未声明部分自动聚类 + AI 语义判断). `propose` reads a "
            "presentation spec — including one whose `islands[]` names only *some* "
            "of its parts, which `PresentationSpec` itself refuses to load — clusters "
            "the parts no island names (锚=≥3 脚器件, 挂共网或 <40, 离所有锚 >120 "
            "自成岛) and writes one work order per cluster; `apply` reads that "
            "document back with a `judgement[]` filled in, runs §5.5's six gates and "
            "writes the partition into `islands[]`. Nothing here reaches the editor, "
            "and `draw compile` never runs either half: it reads the `islands[]` "
            "that `apply` wrote and nothing else."
        ),
    )
    islands_sub = draw_islands.add_subparsers(dest="islands_command", required=True)

    islands_propose = islands_sub.add_parser(
        "propose",
        help="A presentation spec -> a proposal document (one work order per cluster).",
        description=(
            "Read the spec and the circuit, cluster every part no `islands[]` entry "
            "names, and write `<out>/islands-proposal.json`: the declared islands "
            "copied verbatim, then one work order per cluster holding only facts "
            "(library symbol, value, pin count), the cluster's own nets and "
            "classes, which nets cross to which neighbour, and the evidence the "
            "clustering acted on — **no coordinates**, because the question is "
            "semantic. Identical inputs give a byte-identical file. Exit 0 written "
            "(including the case where the declaration is already complete, which "
            "gives an empty proposal) / 2 an input could not be read / 5 the "
            "document states no parts at all."
        ),
    )
    islands_propose.add_argument(
        "--circuit", required=True, metavar="PATH",
        help="The CircuitSpec JSON: the netlist decides which parts share a net.",
    )
    islands_propose.add_argument(
        "--presentation", required=True, metavar="PATH",
        help=(
            "The PresentationSpec JSON. Read **leniently** here: the modules decide "
            "which parts this document has, and `islands[]` decides which of them "
            "are already placed. A document where some part sits in no island is "
            "exactly the input this command exists for, and `parse_islands`' "
            "\"every part in exactly one block\" invariant is not touched."
        ),
    )
    islands_propose.add_argument(
        "--profiles", required=True, metavar="PATH",
        help="The symbol library JSON (`draw compile --profiles`).",
    )
    islands_propose.add_argument(
        "--intent", default="", metavar="PATH",
        help=(
            "The DesignIntent the proposal is proposed against, if there is one. Its "
            "`blocks[]` ids are listed in the document so a judgement can see what "
            "would be updated rather than added."
        ),
    )
    islands_propose.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help=(
            "Where the proposal goes (default: "
            f"{DEFAULT_ISLANDS_OUT}/islands-proposal.json)."
        ),
    )
    islands_propose.add_argument(
        "--json", dest="json_path", metavar="PATH",
        help="Write the machine-readable run report (the same facts, as a report).",
    )
    islands_propose.add_argument(
        "--print", dest="print_document", action="store_true",
        help="Print the proposal document to stdout as well as writing it.",
    )

    islands_apply = islands_sub.add_parser(
        "apply",
        help="A judged proposal -> the spec's `islands[]` and the intent's `blocks[]`.",
        description=(
            "Read the proposal back through §5.5's six gates — the id one, the "
            "verdict one, 件守恒 (the only judgement that refuses the whole "
            "document), the role vocabulary, the reason that must cite a name the "
            "work order printed, and the rule that nothing crosses a declared "
            "island — then write the declared islands **verbatim** plus the judged "
            "partition into `islands[]`, and one `blocks[]` entry per written "
            "cluster with `provenance = ai_asserted` into the design intent (which "
            "turns the whole intent document into a draft, on purpose). A judgement "
            "that fails a gate falls back to the geometric cluster it was given, "
            "never to a guess (§5.6); a proposal with no judgement at all is refused "
            "rather than written, because that fallback is the answer to a judgement "
            "and not a substitute for one. Exit 0 written (a second run of the same "
            "proposal rewrites the same bytes and says which islands were already "
            "there) / 2 an input could not be read (a file, a JSON object, a key this "
            "build does not define) / 5 nothing was written — the proposal, the "
            "judgement, or the partition the two documents make together was refused "
            "on the merits (the input contract, 件守恒, or one part with two homes)."
        ),
    )
    islands_apply.add_argument(
        "--proposal", required=True, metavar="PATH",
        help="The proposal document `draw islands propose` wrote, with `judgement[]`.",
    )
    islands_apply.add_argument(
        "--presentation", required=True, metavar="PATH",
        help=(
            "The PresentationSpec the proposal was made from. Its declared islands "
            "are copied into the output verbatim; by default the file is "
            "**rewritten** in the normal form (see --out-spec)."
        ),
    )
    islands_apply.add_argument(
        "--out-spec", dest="out_spec", default=None, metavar="PATH",
        help=(
            "Write the updated presentation spec here instead of rewriting "
            "`--presentation`. The document is written through "
            "`PresentationSpec`, so it comes out in the normal form (key order and "
            "formatting are the writer's, not the input file's)."
        ),
    )
    islands_apply.add_argument(
        "--intent", default="", metavar="PATH",
        help=(
            "The DesignIntent to merge the judgements into. Without it no intent is "
            "written, and the judgements live only in the proposal document — which "
            "is where they are read from next time anyway."
        ),
    )
    islands_apply.add_argument(
        "--out-intent", dest="out_intent", default=None, metavar="PATH",
        help="Write the updated intent here instead of rewriting `--intent`.",
    )
    islands_apply.add_argument(
        "--json", dest="json_path", metavar="PATH",
        help="Write the machine-readable apply report (one row per judgement).",
    )
    draw_v4_facts = draw_sub.add_parser(
        "v4-facts",
        help="Read an .eprj3 project and emit evidence-bound V4 net/pin facts.",
        description=(
            "Offline, read-only: preserve page/flag/label provenance and raw Pin Type "
            "values without guessing electrical direction, voltage, bus membership or "
            "cross-page connectivity. The JSON uses schema boardwise.v4-facts/1 and "
            "can feed the thin semantic functions in engines.v4facts."
        ),
    )
    draw_v4_facts.add_argument(
        "--file", required=True, metavar="PATH",
        help="The .eprj3 folder project (or its index file) to read.",
    )
    draw_v4_facts.add_argument(
        "--board", default="", metavar="UUID_OR_TITLE",
        help="Board to read in a multi-board project (required when several boards exist).",
    )
    draw_v4_facts.add_argument(
        "--profiles", default="", metavar="PATH",
        help=(
            "Optional measured symbol library. LCSC ids bind CircuitSpec parts to "
            "these symbolRefs instead of relying on device_uuid."
        ),
    )
    draw_v4_facts.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help="Write the deterministic JSON here (default: print it to stdout).",
    )
    draw_v4_facts.add_argument(
        "--circuit", default="", metavar="PATH",
        help=(
            "Optional CircuitSpec to enrich with matching flag evidence. "
            "Requires --out-circuit; nets and members are never invented."
        ),
    )
    draw_v4_facts.add_argument(
        "--out-circuit", default="", metavar="PATH",
        help=(
            "Write an enriched CircuitSpec here. With --circuit, enrich that base; "
            "without it, first build the full spec from the V4 DesignModel."
        ),
    )
    draw_v4_facts.add_argument(
        "--out-evidence", default="", metavar="PATH",
        help=(
            "Write a boardwise.v4-presentation-evidence/1 sidecar: page-attributed "
            "instances, net evidence and open questions, not a module assignment."
        ),
    )
    draw_v4_facts.add_argument(
        "--out-presentation", default="", metavar="PATH",
        help=(
            "Write a page-grouped PresentationSpec seed for draw islands propose. "
            "It is not a functional partition: islands/roles/flow stay unstated."
        ),
    )
    draw_v4_facts.add_argument(
        "--out-profiles", default="", metavar="PATH",
        help=(
            "Write the profile book augmented with V4 instance rotation/mirror "
            "evidence (requires --profiles; does not re-measure text geometry)."
        ),
    )

    draw_move_propose = draw_sub.add_parser(
        "move-propose",
        help="Propose an agent-adjusted move from V4 evidence or an offline layout.",
        description=(
            "Validate designators, grid delta and a semantic reason, then write an "
            "agent-adjusted work order. Target occupancy and netlist identity stay "
            "unproven until the existing edit plan/apply --move path judges them. "
            "Two exclusive ways in: --evidence (V4 page evidence, v1 order) and "
            "--layout (a saved boardwise-layout-plan, v2 order bound to the bytes "
            "of the layout, circuit, presentation, profiles and page box)."
        ),
    )
    move_source = draw_move_propose.add_mutually_exclusive_group(required=True)
    move_source.add_argument(
        "--evidence", metavar="PATH",
        help=(
            "The V4 page evidence the move was read from. Writes the v1 order, "
            "whose JSON and exit codes are byte-for-byte what they always were."
        ),
    )
    move_source.add_argument(
        "--layout", metavar="PATH",
        help=(
            "An offline boardwise-layout-plan. Writes the v2 order: "
            "schema boardwise.agent-adjusted-move/2, evidenceSchema "
            "boardwise-layout-plan, five input hashes, null host identity and "
            "coverage.complete=false. Needs --circuit, --presentation, "
            "--profiles and --page-box; nothing live is read or written."
        ),
    )
    draw_move_propose.add_argument(
        "--circuit", default="", metavar="PATH",
        help="For `--layout`: the CircuitSpec the layout was drawn from (hashed).",
    )
    draw_move_propose.add_argument(
        "--profiles", default="", metavar="PATH",
        help=(
            "For `--layout`: the measured symbol profile book (hashed). A placed "
            "part with no profile is refused by name before any planning."
        ),
    )
    draw_move_propose.add_argument(
        "--page-box", dest="page_box", default="", metavar="X0,Y0,X1,Y1",
        help=(
            "For `--layout`: the page box, four numbers. A LayoutPlan stores no "
            "page box, so this is required; its hash is the canonical text's, not "
            "a file's."
        ),
    )
    draw_move_propose.add_argument("--designators", required=True, metavar="R7,C9")
    draw_move_propose.add_argument("--dx", required=True, metavar="UNITS")
    draw_move_propose.add_argument("--dy", required=True, metavar="UNITS")
    draw_move_propose.add_argument("--reason", required=True, metavar="TEXT")
    draw_move_propose.add_argument(
        "--presentation", default="", metavar="PATH",
        help=(
            "The PresentationSpec that already describes this page. It is the "
            "member proof for --strategy recompile-with-locks: a page lock derives "
            "the named part's whole module origin, so every member of each module "
            "the group touches must be in --designators, and a subset is refused "
            "naming the companions it would drag along. The spec proves "
            "membership only: the measured evidence must also give every name in "
            "the group a pose a page lock can keep (rotation a multiple of 360, "
            "not mirrored), and refuses otherwise. When given it is read and "
            "validated for either strategy, but a direct move's work order is the "
            "same document with or without it."
        ),
    )
    draw_move_propose.add_argument(
        "--strategy", choices=MOVE_STRATEGIES, default=DEFAULT_MOVE_STRATEGY,
        help=(
            "The work order's alternative (default: %(default)s). direct-move is "
            "the existing `edit plan --move` command the order names. "
            "recompile-with-locks adds one segment — the same group's page "
            "locks (measured page pose plus delta, no rotation) for the existing "
            "PresentationSpec compiler — for when that direct move is refused "
            "for a flag/label attachment. Page locks, not module locks: the page "
            "translates a module lock by its module's offset and passes a page "
            "lock through as it is. It is an alternative somebody chooses, never "
            "an automatic step, and it proves neither live guard."
        ),
    )
    draw_move_propose.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help="Write the work order here (default: print it to stdout).",
    )


def register_edit_parser(sub: Any, *, force_help: str) -> None:
    """Register edit plan/preview/apply without owning their handlers."""
    edit = sub.add_parser(
        "edit",
        help=(
            "Review-to-local-edit (task 016): turn one review finding into an "
            "authorised, verified change of a single component's value."
        ),
        description=(
            "The M3 loop's middle: `edit plan` turns one finding into a "
            "ChangePlan (data, inspectable), `edit preview` re-checks it "
            "offline against the snapshot, `edit apply` executes it on the live "
            "canvas — one write, then a read-back, a save and a re-review. "
            "`--file` repairs one component's value (`param-value-mpn-match`, "
            "whose finding records a contradiction rather than a repair, so the "
            "direction is stated with it); the other kinds are reached by "
            "`--report` / `--insert` / `--move`, and a rule outside that table "
            "is refused by name. Exit 0 applied (or "
            "already applied) / 2 the promised effect is not on the board (a "
            "refused write, a read-back that disagrees, a save the editor "
            "refused, a re-review that still reports the finding) / 3 the "
            "page's state cannot be stated (a timeout or a dropped connection; "
            "nothing is retried) / 4 a precondition of the plan no longer "
            "holds, or the snapshot is stale / 5 the plan or the input is "
            "unusable."
        ),
    )
    edit_sub = edit.add_subparsers(dest="edit_command", required=True)

    edit_plan = edit_sub.add_parser(
        "plan",
        help="Offline: read a finding and write the ChangePlan that would fix it.",
        description=(
            "Parse the snapshot, run one rule, take the VIOLATION finding for "
            "that designator and assemble the plan. Refuses (exit 5) when the "
            "rule is unknown, is not repairable, has no violation there, the "
            "designator is ambiguous in the file, or the finding records a "
            "contradiction without a repair direction and the operator has "
            "stated none (--after / --direction, 052 §2.1) — a plan that "
            "cannot be acted on is worse than no plan."
        ),
    )
    edit_plan.add_argument(
        "--file", default=None,
        help=(
            "The .epro2 / .enet snapshot the plan is built against. Required by the "
            "`--file` and `--report` ways in (it is the snapshot's sha256 the plan "
            "carries); `--insert` builds from the live page and records the live "
            "export's own sha256 instead, so it refuses this flag rather than "
            "quietly ignoring it."
        ),
    )
    edit_plan.add_argument(
        "--rule", default=None,
        help=(
            "Rule id whose finding the plan repairs (e.g. param-value-mpn-match). "
            "Required except with `--insert`, which has no rule to name (036)."
        ),
    )
    edit_plan.add_argument(
        "--designator", default=None,
        help=(
            "The component to change, e.g. U3. Required except with `--insert "
            "divider`, which anchors on a net (036)."
        ),
    )
    edit_plan.add_argument(
        "--after", default=None,
        help=(
            "The value to write. Required for `param-value-mpn-match` unless the "
            "finding carries a suggestion of its own, which since 052 §2.1 it "
            "does not: that finding records a contradiction whose two repairs are "
            "fixing Value to the MPN's decoded value or swapping in a part that "
            "matches the design value, and the direction is the operator's to "
            "state (--after names the value of the first)."
        ),
    )
    edit_plan.add_argument(
        "--direction", choices=EDIT_DIRECTIONS, default=None,
        help=(
            "Which field the repair writes (052 §2.1), for the --file path "
            "only: `value` repairs the board's Value field and still needs "
            "--after <value>; `mpn` would repair the MPN/LCSC field, whose change "
            "kind this build does not have, so it is refused and says so. Neither "
            "flag leaves the direction unstated, and a plan is not built then — "
            "the MPN-decoded value is a candidate, not the answer (048)."
        ),
    )
    edit_plan.add_argument(
        "-o", "--out", dest="out_path", default=None, metavar="PATH",
        help="Write the ChangePlan JSON here (default: print it to stdout).",
    )
    edit_plan.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    edit_plan.add_argument(
        "--view", choices=("schematic", "pcb"), default="schematic",
        help=(
            "Which model of a .epro2 to parse (default: schematic — the view the "
            "011-family rules are written against; a schematic-only export's pcb "
            "view is empty)."
        ),
    )
    # ---- 029-a: the same command, the other way in -----------------------
    edit_plan.add_argument(
        "--report", default=None, metavar="PATH",
        help=(
            "Build the plan from a checkup report.json instead of re-running the "
            "rule: the finding there carries the anchor, the supply pin, the net "
            "and the recipe (`decap-required-caps` findings only). Needs --lcsc "
            "and a live editor (the landing spot and the designator pool come "
            "from `sch.geometry`) — `edit plan --help`, §029-a."
        ),
    )
    edit_plan.add_argument(
        "--pin", default=None, metavar="NUMBER",
        help=(
            "Which pin's finding to repair (035 四轮). A report can carry several "
            "findings for one designator under one rule — the NC pin and the "
            "must_connect pin of the same part, one decap row per supply pin — and "
            "the selector will not pick one for you: with more than one match it "
            "refuses and names the pins. Required then, optional otherwise; when "
            "given it must match exactly one finding."
        ),
    )
    edit_plan.add_argument(
        "--lcsc", default=None, metavar="Cxxxxx",
        help=(
            "The orderable part number of the part to add (§二.2: an LCSC number "
            "from the facts shelf, or this). Without one the plan is refused: an "
            "unverified recipe is not something to place silently."
        ),
    )
    # ---- 036: the third way in — an explicit request, with no rule at all ----
    edit_plan.add_argument(
        "--insert", default=None, metavar="TEMPLATE",        help=(
            "Insert a whole sub-circuit instead of repairing a finding (036): "
            "`rc-lowpass` (series R with a shunt C to ground — it removes the wire "
            "that joins the anchor pin to its net, so it needs --pin) or `divider` "
            "(two resistors from a net to ground with the tap in the middle — it "
            "creates only, so it needs --net). Both need their values and LCSC "
            "numbers explicitly: there is no rule and no recipe lookup here, and an "
            "unverified part is never placed silently."
        ),
    )
    edit_plan.add_argument(
        "--net", default=None, metavar="NAME",
        help=(
            "For `--insert divider`: the net the divider taps (its own wire vertex "
            "is the anchor). Refused when it has no geometry on the page — a "
            "divider hanging off nothing is not a divider."
        ),
    )
    # ---- 037: the fourth way in — the caller names a group and a delta ------
    edit_plan.add_argument(
        "--move", action="store_true",
        help=(
            "Move a block of parts locally (037): `--designators R7,C9 --dx 100 --dy 0`. "
            "The delta must be a whole number of 5-unit grid steps, the group must be "
            "parts (not a sheet frame), and every wire attached to the group is taken off "
            "and drawn again — the host moves a part without dragging its wires "
            "(measured, `outputs/037_probe.txt`). Refuses anything it cannot move without "
            "guessing: a label or flag on a boundary wire, a T through a group pin, a "
            "target area that is occupied, an unknown or duplicated designator."
        ),
    )
    edit_plan.add_argument(
        "--designators", default=None, metavar="R7,C9",
        help="For `--move`: the parts to move together, comma-separated (≥1).",
    )
    edit_plan.add_argument(
        "--dx", default=None, metavar="UNITS",
        help="For `--move`: the horizontal delta, in canvas units (a multiple of 5).",
    )
    edit_plan.add_argument(
        "--dy", default=None, metavar="UNITS",
        help="For `--move`: the vertical delta, in canvas units (a multiple of 5).",
    )
    edit_plan.add_argument(
        "--work-order", dest="work_order", default=None, metavar="PATH",
        help=(
            "For `--move`: the agent-adjusted work order the move comes from "
            "(`draw move-propose -o work.json`). Read and judged **before** the "
            "editor is opened: it must be a `boardwise.agent-adjusted-move/1` "
            "object with mode `agent-adjusted`, status `proposed`, and the same "
            "designators and delta the command names — a missing file, bad JSON, "
            "another schema and a disagreeing group are all named refusals (exit 5, "
            "no bridge call). The plan then records `route: \"agent-adjusted\"`, a "
            "label for where the proposal came from — not a proof that the move is "
            "right: the live move-block guards still decide that. With `--layout` "
            "this flag becomes mandatory: an offline plan takes its designators, "
            "delta and semantic reason from the order alone."
        ),
    )
    # ---- offline layout: the same planner, no bridge -------------------------
    edit_plan.add_argument(
        "--layout", default=None, metavar="PATH",
        help=(
            "Plan a move **offline** from a saved boardwise-layout-plan instead of "
            "the live page. Needs --work-order (a v2 order from `draw move-propose "
            "--layout`, whose five input hashes are re-checked here), --circuit, "
            "--presentation, --profiles and --page-box, and it refuses "
            "--designators/--dx/--dy: the semantics come from the order, never from "
            "the call. Everything is read and judged before the bridge is opened; "
            "the plan records source.mode=offline-layout and is written with the "
            "existing move-block planner, followed by `<plan>.after.json`. The live "
            "branch does not change when this flag is absent."
        ),
    )
    edit_plan.add_argument(
        "--circuit", default=None, metavar="PATH",
        help="For `--layout`: the CircuitSpec the layout was drawn from (hash-bound).",
    )
    edit_plan.add_argument(
        "--presentation", default=None, metavar="PATH",
        help="For `--layout`: the PresentationSpec the layout was drawn from (hash-bound).",
    )
    edit_plan.add_argument(
        "--profiles", default=None, metavar="PATH",
        help="For `--layout`: the measured symbol profile book (hash-bound).",
    )
    edit_plan.add_argument(
        "--page-box", dest="page_box", default=None, metavar="X0,Y0,X1,Y1",
        help=(
            "For `--layout`: the page box, four numbers. A LayoutPlan stores none, "
            "so the after input is refused without it; the order hashes the "
            "canonical text."
        ),
    )
    for flag, text in (
        ("--r", "For `--insert rc-lowpass`: the series resistor's value (e.g. 1k)."),
        ("--r-lcsc", "For `--insert rc-lowpass`: the series resistor's LCSC number."),
        ("--c", "For `--insert rc-lowpass`: the shunt capacitor's value (e.g. 1n)."),
        ("--c-lcsc", "For `--insert rc-lowpass`: the shunt capacitor's LCSC number."),
        ("--r1", "For `--insert divider`: the upper resistor's value."),
        ("--r1-lcsc", "For `--insert divider`: the upper resistor's LCSC number."),
        ("--r2", "For `--insert divider`: the lower resistor's value."),
        ("--r2-lcsc", "For `--insert divider`: the lower resistor's LCSC number."),
    ):
        edit_plan.add_argument(flag, default=None, metavar="VALUE", help=text)
    edit_plan.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to read the geometry from (023 routing hint).",
    )
    edit_plan.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key, for a window that cannot name a project.",
    )
    edit_plan.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190).",
    )

    edit_preview = edit_sub.add_parser(
        "preview",
        help="Offline: check the plan against the snapshot and print the diff.",
        description=(
            "Re-read --file, compare its sha256 with the plan's, re-parse it and "
            "confirm the target is still there with the value the plan expects. "
            "Exit 4 for a stale snapshot or a target that moved; nothing is "
            "written, ever. --file is required: the plan carries the input's "
            "hash, not its path, so without the file there is nothing to check."
        ),
    )
    edit_preview.add_argument("plan", help="The ChangePlan JSON `edit plan` wrote.")
    edit_preview.add_argument(
        "--file", default=None, help="The snapshot the plan was built against."
    )
    edit_preview.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    edit_preview.add_argument(
        "--view", choices=("schematic", "pcb"), default="schematic",
        help="Which model of a .epro2 to parse (default: schematic).",
    )
    edit_preview.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to read from (023 routing hint; add-component plans only).",
    )
    edit_preview.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key.",
    )
    edit_preview.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190).",
    )

    edit_apply = edit_sub.add_parser(
        "apply",
        help="On the live canvas: re-check, write once, read back, save, re-review.",
        description=(
            "The four protections, in order: re-read the page and refuse a stale "
            "snapshot; write exactly one key on exactly one primitive; verify "
            "with the action's own read-back **and** an independent geometry "
            "read; and treat a timeout or a dropped connection as unknown — read "
            "the page back and never retry. Then `sch.doc.save` and a re-review: "
            "for `add-component` the live project is re-exported and the rule re-run "
            "(029-d §②), for `component-value` the snapshot `--file` is re-read. A "
            "repeated run recognises the work is already done and writes nothing "
            "(exit 0, already_applied)."
        ),
    )
    edit_apply.add_argument("plan", help="The ChangePlan JSON `edit plan` wrote.")
    edit_apply.add_argument(
        "--file", default=None,
        help=(
            "The snapshot to re-review after the save (`component-value`: the file "
            "the editor rewrites; an `add-component` apply re-exports the live "
            "project instead and falls back to this when that cannot answer). "
            "Without it the re-review is reported as unknown — never claimed."
        ),
    )
    edit_apply.add_argument(
        "--json", dest="json_path", metavar="PATH", help="Write the machine-readable result."
    )
    edit_apply.add_argument("--force", action="store_true", help=force_help)
    edit_apply.add_argument(
        "--view", choices=("schematic", "pcb"), default="schematic",
        help="Which model of a .epro2 to re-parse (default: schematic).",
    )
    edit_apply.add_argument(
        "--port", type=int, default=None, help="Daemon port (default 61190)."
    )
    edit_apply.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help=(
            "Which editor window to write to (023 routing hint). Needed whenever "
            "several windows are online: the daemon refuses to guess."
        ),
    )
    edit_apply.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key, for a window that cannot name a project.",
    )

def register_layout_lint_parser(sub: Any) -> None:
    """Register the offline layout-lint command (not draw lint)."""
    lint = sub.add_parser(
        "lint",
        help=(
            "Offline layout lint of the plan (overlap / out-of-frame / through-part / "
            "floating or stacked names). No bridge, no editor. "
            "Exit 0 clean / 1 violations."
        ),
    )
    lint.add_argument(
        "--from", dest="from_file", default=None,
        help="Path to the golden .epro2 the plan is replayed from.",
    )
    lint.add_argument(
        "--spec", default=None,
        help="Path to a board spec: lint the plan assembled from its blocks instead.",
    )
    lint.add_argument(
        "--plan", choices=("replay", "solver"), default="replay",
        help="Which plan to lint (default: replay the golden geometry).",
    )
    lint.add_argument(
        "--naming", choices=NAMING_STRATEGIES, default=DEFAULT_NAMING_STRATEGY,
        help="Signal-naming policy to lint under (default: %(default)s).",
    )
    lint.add_argument(
        "--json", action="store_true", help="Print the machine-readable report.",
    )

def register_validate_parser(sub: Any) -> None:
    """Register the draw-domain board-spec validation command."""
    from ..core.portmeta import default_port_meta_path

    validate = sub.add_parser(
        "validate",
        help=(
            "Run a board spec through the validation gates of task 008c item 4 "
            "(sources, pin budget, levels, power tree; --benchmark adds the "
            "closed book). Exit 0 clean / 1 blocked / 2 bad input. An "
            "undecidable result blocks like a violation does; a skipped gate "
            "says so instead of passing."
        ),
    )
    validate.add_argument("--spec", required=True, help="Path to the board spec.")
    validate.add_argument(
        "--benchmark", action="store_true",
        help=(
            "Also run the closed-book gate: the generation benchmark's "
            "discipline (nothing may trace to the --target board, and every "
            "field must cite a declared input). Product validation leaves it "
            "out on purpose: a board being drawn owes sound electricity, not "
            "a bibliography."
        ),
    )
    validate.add_argument(
        "--target", action="append", default=[],
        metavar="NAME",
        help=(
            "Benchmark mode only: the board being generated — the one whose "
            "artifacts may not be consulted. Give every alias it has (the "
            "export AND the local project), or the closed-book gate stays "
            "undecidable; repeat the option for more than one."
        ),
    )
    validate.add_argument(
        "--table", default="",
        help="Firmware pin table to check the MCU block against (gate 2).",
    )
    validate.add_argument(
        "--library", default="",
        help="Curated part library a `part` reference can cite (default: %(default)s).",
    )
    validate.add_argument(
        "--port-meta", default=default_port_meta_path(),
        help=(
            "Port-metadata sidecar saying what each port is electrically "
            "(default: %(default)s). Voltage, direction and IO level are "
            "declarations, so they live beside the blocks rather than inside "
            "them — `--recut` reproduces the block files byte for byte. Without "
            "it every gate that needs those fields answers \"cannot tell\"."
        ),
    )
    validate.add_argument(
        "--root", default=None,
        help="Directory declared input paths are read relative to (default: the "
        "directory the spec itself lives in).",
    )
    validate.add_argument(
        "--block", default="",
        help="Block id of the MCU (default: the one the pin table names, or one named 'mcu').",
    )
    validate.add_argument(
        "--mcu-component", default="",
        help="Designator of the MCU inside that block, when the block has more than one part.",
    )
    validate.add_argument(
        "--json", action="store_true", help="Print the machine-readable report.",
    )

def register_pintable_parser(sub: Any) -> None:
    """Register the draw-domain firmware pin-table check."""
    pintable = sub.add_parser(
        "pintable",
        help=(
            "The firmware pin table (task 008c): what the MCU is wired to, read "
            "from firmware and cross-checked against the CubeMX .ioc baseline."
        ),
    )
    pt_sub = pintable.add_subparsers(dest="pintable_command", required=True)
    check = pt_sub.add_parser(
        "check",
        help=(
            "Check a pin table: closed function vocabulary, one row per pin, "
            "and the two-way difference against a spec. Exit 0 clean / 1 defect "
            "/ 2 bad input. Open questions are printed but do not block."
        ),
    )
    check.add_argument("--table", required=True, help="Path to the pintable JSON.")
    check.add_argument(
        "--spec", default="",
        help="Board spec to compare nets against (gate 3).",
    )
    check.add_argument(
        "--block", default="",
        help="Block id of the MCU inside that spec (default: every block named 'mcu').",
    )
    check.add_argument(
        "--ioc", default="",
        help="CubeMX .ioc file to cross-check against. Disagreements are reported, "
             "never resolved.",
    )
    check.add_argument(
        "--json", action="store_true", help="Print the machine-readable report.",
    )

#: Parent options a subcommand registers for itself: `--render` on `draw apply`
#: (read by the render step) and on `draw lint` (the captured SVG). Argparse
#: gives both the same `render` dest, and a value written *before* the
#: subcommand is overwritten by the subparser's own default. The parse-time
#: seen list keeps that position, so the guard can tell the two apart.
#: `eprj3` owns none of the legacy parent options (it registers its own
#: subcommand-level `--json` as `json_path`, and parent `draw` has no `--json`).
_SUBCOMMAND_OWN_PARENT_OPTIONS = {
    "apply": ("--render",),
    "lint": ("--render",),
    "eprj3": (),
}


def _parent_draw_options_given(args: argparse.Namespace) -> list[str]:
    """The parent `draw` options the parse actually saw (565f S5-H2 §⑦).

    Not a value comparison: `--naming auto` equals the default, and a parent
    `--render` written before a subcommand is overwritten by that subcommand's
    own default. The flag list recorded by :class:`_ParentDrawOption` answers
    both, because it is written while the position is still known.
    """
    return list(getattr(args, "_parent_draw_seen", ()) or ())


def dispatch_draw(
    args: argparse.Namespace,
    handlers: Mapping[str, Callable[[argparse.Namespace], int]],
    legacy_handler: Callable[[argparse.Namespace], int],
) -> int:
    """Resolve the old handler registry at call time; never bind a second copy."""
    command = getattr(args, "draw_command", None)
    if command:
        seen = _parent_draw_options_given(args)
        if seen:
            owned = tuple(_SUBCOMMAND_OWN_PARENT_OPTIONS.get(command, ()))
            swallowed = [flag for flag in seen if flag not in owned]
            misplaced = [flag for flag in seen if flag in owned]
            if swallowed:
                flags = ", ".join(swallowed)
                print(
                    f"boardwise draw: the parent option(s) {flags} never reach the "
                    f"subcommand {command!r} — the parent options drive the legacy "
                    "whole-redraw flow only, and no subcommand reads them, so giving "
                    "them beside a subcommand would be a setting nobody applied. "
                    "Drop them, or run `draw` without a subcommand.",
                    file=sys.stderr,
                )
            if misplaced:
                flags = ", ".join(misplaced)
                print(
                    f"boardwise draw: {flags} is read by the subcommand "
                    f"{command!r}, but it was written before the subcommand, where "
                    "argparse overwrites it with that subcommand's own default for "
                    "the same option — the value is lost, so write it after the "
                    "subcommand (or drop it).",
                    file=sys.stderr,
                )
            return 2
        return handlers[command](args)
    return legacy_handler(args)



def dispatch_edit(
    args: argparse.Namespace,
    handlers: Mapping[str, Callable[[argparse.Namespace], int]],
) -> int:
    """Resolve edit plan/preview/apply through the historical live registry."""
    return handlers[args.edit_command](args)


def dispatch_draw_utility(
    args: argparse.Namespace,
    handler: Callable[[argparse.Namespace], int],
) -> int:
    """Resolve a direct draw-domain handler at call time (lint / validate)."""
    return handler(args)



def dispatch_pintable(
    args: argparse.Namespace,
    handlers: Mapping[str, Callable[[argparse.Namespace], int]],
) -> int:
    """Resolve the pin-table check through its historical live registry."""
    return handlers[args.pintable_command](args)


def register_preflight_parser(draw_sub: Any) -> None:
    """700AI: the read-only front door, registered after `explain`."""
    # ---- 700AI: the read-only front door ---------------------------------
    draw_preflight = draw_sub.add_parser(
        "preflight",
        help=(
            "Read-only: prove the page, sheet, pool and write policy before "
            "compile or apply. Nothing is compiled or written."
        ),
        description=(
            "Read every precondition the landing chain used to discover after a "
            "35-minute run: the daemon/window identity and versions, the current "
            "process's write authorisation for the focused project, the page "
            "identity (or the blank-page scan when --page is absent), the page's "
            "**real** Width/Height and title-block keep-outs, the project-level "
            "designator pool, and — with --layout — that the saved document is a "
            "LayoutPlan/PageLayoutPlan and its parts still allocate. Reads only: "
            "no compile, no plan, no apply, no write. Exit 0 every check passed / "
            "2 the live environment or an input could not be read / 4 the checks "
            "ran and refused. nextCommand is present only at exit 0."
        ),
    )
    draw_preflight.add_argument(
        "--page", default=None, metavar="UUID",
        help=(
            "Bind the preflight to this page. Omit it to scan the focused "
            "schematic for provably empty pages (0 = creation is allowed but a "
            "real sheet size cannot be read; 1 = reuse it; more = ambiguity)."
        ),
    )
    draw_preflight.add_argument(
        "--project", default=None, metavar="NAME_OR_UUID",
        help="Which editor window to read (the daemon will not guess between windows).",
    )
    draw_preflight.add_argument(
        "--instance", default=None, metavar="INSTANCE_ID",
        help="The same choice by window key, for a window that cannot name a project.",
    )
    draw_preflight.add_argument(
        "--port", type=int, default=None, help="Daemon port (default: 61190).",
    )
    draw_preflight.add_argument(
        "--layout", default=None, metavar="PATH",
        help=(
            "Optional saved LayoutPlan or PageLayoutPlan: its type is checked, "
            "a PageLayoutPlan's pageBox is compared with the live sheet, and its "
            "parts' designators are previewed against the pool."
        ),
    )
    draw_preflight.add_argument(
        "--new-page", action="store_true",
        help=(
            "State that this run intends to create a page. With a provably empty "
            "page already present the flag is refused with the reuse command; "
            "with none, creation is allowed but the sheet is still unknown."
        ),
    )
    draw_preflight.add_argument(
        "--keep-names", action="store_true",
        help=(
            "Preview each layout part under its spec id, checked for the "
            "allocator's shape and for a pool collision (036b)."
        ),
    )
    draw_preflight.add_argument(
        "--json", dest="json_path", metavar="PATH",
        help="Write the machine-readable checks/problems/nextCommand result.",
    )

def register_eprj3_parser(draw_sub: Any) -> None:
    """D1-CLI: offline .esch2 post-processing and Gate-1 audit (registered last)."""
    eprj3 = draw_sub.add_parser(
        "eprj3",
        help=(
            "Offline .esch2 page tools: Gate-1 self-audit, flag Name sync, "
            "5-grid audit and 5-grid snap. No bridge, no editor."
        ),
        description=(
            "Offline post-processing and Gate-1 self-audit for .esch2 pages from "
            "the .eprj3 generation route (engines/eprj3gen.py). Operates on page "
            "files only, never opens project containers or contacts the editor. "
            "Exit 0 ok/clean / 1 audit violations or refused page (same scale as "
            "draw lint: 0 no ERROR, 1 ERROR) / 2 bad input or path refusal. "
            "Does not replace official format validate, Gate 2 host Protel2 "
            "readback or Gate 3 native visual review."
        ),
    )
    eprj3_sub = eprj3.add_subparsers(dest="eprj3_command", required=True)

    audit_page = eprj3_sub.add_parser(
        "audit-page",
        help="Offline Gate-1 audit of one .esch2 page (exit 0 ok / 1 error issues / 2 bad input).",
        description=(
            "Run eprj3gen.audit_esch2_page on one .esch2 page file. Exit 0 when "
            "ok=True, 1 when ok=False (ERROR-severity issues, like draw lint), "
            "2 bad input or output refusal. Without --expected-nets, "
            "summary.expectedNetlistChecked is false. --json writes the full "
            "boardwise.eprj3Gate1Audit/1 report and must be written after the "
            "subcommand (parent draw has no --json)."
        ),
    )
    audit_page.add_argument("page", metavar="PAGE_ESCH2", help="Path to one .esch2 page record stream.")
    audit_page.add_argument(
        "--expected-nets", default=None, metavar="JSON",
        help='JSON file of {net: ["<Designator>.<pinNumber>", ...]} expected business nets.',
    )
    audit_page.add_argument(
        "--expected-nc", default=None, metavar="JSON",
        help='JSON file of expected NC pin references, e.g. ["U1.3"].',
    )
    audit_page.add_argument(
        "--sheet-attrs", default=None, metavar="JSON",
        help="JSON file of explicit sheet attributes (default: parse page declarations; never assume A4).",
    )
    audit_page.add_argument(
        "--json", dest="json_path", default=None, metavar="PATH",
        help="Write the full boardwise.eprj3Gate1Audit/1 JSON report here (place after the subcommand).",
    )

    sync_flags = eprj3_sub.add_parser(
        "sync-flags",
        help="Sync flag Name ATTR coordinates into a new .esch2 (requires --out; never overwrites input).",
        description=(
            "Run eprj3gen.sync_flag_name_attr and write the new page to required "
            "--out. In-place overwrite is not offered: --out resolving to the "
            "input path is refused with exit 2 and input bytes unchanged. "
            "Exit 0 written / 1 module refused page (no --out written) / 2 bad input or path refusal. "
            "Skips of rotated/mirrored/unknown flags are reported, not errors."
        ),
    )
    sync_flags.add_argument("page", metavar="PAGE_ESCH2", help="Input .esch2 page (read-only).")
    sync_flags.add_argument(
        "--out", required=True, metavar="NEW_ESCH2",
        help="New .esch2 output path (must differ from input page; no in-place mode).",
    )
    sync_flags.add_argument(
        "--json", dest="json_path", default=None, metavar="PATH",
        help="Write the sync summary JSON (schema/summary/changes/skipped/issues/out) here.",
    )

    grid_audit = eprj3_sub.add_parser(
        "grid-audit",
        help="Read-only 5-grid audit of one .esch2 page (exit 0 on-grid / 1 off-grid / 2 bad input).",
        description=(
            "Run eprj3gen.audit_grid5 read-only (never modifies any file). "
            "Exit 0 ok=True (no off-grid-5), 1 ok=False (off-grid-5 or invalid page "
            "document), 2 bad input or output refusal."
        ),
    )
    grid_audit.add_argument("page", metavar="PAGE_ESCH2", help="Input .esch2 page (read-only).")
    grid_audit.add_argument(
        "--json", dest="json_path", default=None, metavar="PATH",
        help="Write the boardwise.eprj3Grid5Audit/1 JSON report here.",
    )

    snap_grid = eprj3_sub.add_parser(
        "snap-grid",
        help="Snap 5-grid coordinates into a new .esch2 (requires --out; parentId/net unchanged).",
        description=(
            "Run eprj3gen.snap_to_grid5 and write the snapped page to required "
            "--out. Only numeric grid-covered coordinates change; parentId and "
            "net membership stay unchanged. --out equal to input is refused "
            "(exit 2). Exit 0 written / 1 module refused page / 2 bad input."
        ),
    )
    snap_grid.add_argument("page", metavar="PAGE_ESCH2", help="Input .esch2 page (read-only).")
    snap_grid.add_argument(
        "--out", required=True, metavar="NEW_ESCH2",
        help="New .esch2 output path (must differ from input page).",
    )
    snap_grid.add_argument(
        "--json", dest="json_path", default=None, metavar="PATH",
        help="Write the snap summary and changes JSON (changes/summary/out) here.",
    )

