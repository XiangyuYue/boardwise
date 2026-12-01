"""The action catalogue's own rules (006c, work item 1).

`connector/tests/contract-drift.test.mjs` checks that the catalogue and the
connector registry agree. This file checks the catalogue against *itself*: that
it has not quietly degraded in the ways a growing hand-written table does.

Both guards exist because the table is written by hand and read by two
programs. A name that drifts out of the naming domain, a duplicate entry, or a
`create` action missing the parameter its own gate demands are all invisible
until something fails on the machine.
"""

from __future__ import annotations

import re

import pytest

from boardwise.bridge.protocol import ACTIONS, ErrorCodes, describe_actions

#: `hello` / `ping` are answered by the daemon itself and predate the
#: `domain.verb` convention; everything else is lowercase, dot-separated.
RESERVED_NAMES = frozenset({"hello", "ping"})

#: Two segments (`sch.netlist`) or three (`lib.device.get`).
#:
#: 006c §1 words the rule as `^(…|[a-z]+\.[a-z_]+)$`, i.e. exactly two segments.
#: Measured 2026-09-16: **seven** existing entries are three-segment and predate
#: this task — `lib.<entity>.<verb>` (symbol/device/footprint get+search) and
#: `{sch,pcb}.doc.<verb>` (new/save). Rather than rename entries the task also
#: forbids touching, the rule is encoded as what the codebase actually observes
#: (lowercase dotted segments), and the *deliberate* three-segment families are
#: pinned below so a new one has to be a decision rather than an accident.
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,2}$")

#: The three-segment families that exist on purpose.
THREE_SEGMENT_FAMILIES = (
    re.compile(r"^lib\.[a-z_]+\.(get|search)$"),
    # 038Q14: native-CBB personal-library discovery, the other libraries' list,
    # and the opaque archive export.
    re.compile(r"^lib\.cbb\.(personal|export|libraries)$"),
    # 696B5: board-entity lifecycle is a reviewed sibling of sch/pcb documents.
    re.compile(r"^(sch|pcb|board)\.doc\.(new|save)$"),
    # 551: the persisted net-class and net-rule read, not a write family.
    re.compile(r"^pcb\.net_class\.list$"),
)

OWNERS = frozenset({"connector", "daemon"})
RISKS = frozenset({"read", "write", "create", "dangerous"})


def test_names_are_unique():
    """A duplicate entry is silently absorbed by the frozenset and the dict.

    Measured 2026-09-16: `lib.device.search` appeared **twice** in the table —
    a bad merge — and nothing noticed, because `ACTION_NAMES` deduplicates and
    `_ACTIONS_BY_NAME` keeps the last one. The rendered `--help` table showed it
    twice while every lookup agreed with itself.
    """
    names = [action.name for action in ACTIONS]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert duplicates == [], f"duplicate catalogue entries: {duplicates}"


def test_names_stay_in_the_naming_domain():
    """Lowercase, dot-separated — two segments normally, three where declared."""
    wrong = []
    for action in ACTIONS:
        if action.name in RESERVED_NAMES:
            continue
        if not NAME_PATTERN.match(action.name):
            wrong.append(action.name)
    assert wrong == [], (
        f"action names outside the lowercase dotted domain: {wrong}. "
        "Reserved daemon names are hello/ping; a new one needs a reason."
    )


def test_three_segment_names_belong_to_a_declared_family():
    unexpected = []
    for action in ACTIONS:
        if action.name in RESERVED_NAMES or action.name.count(".") < 2:
            continue
        if not any(pattern.match(action.name) for pattern in THREE_SEGMENT_FAMILIES):
            unexpected.append(action.name)
    assert unexpected == [], (
        f"three-segment names outside a declared family: {unexpected}. Either use "
        "`domain.verb` or add the family here deliberately — the extra depth is "
        "what the catalogue's readers have to reason about."
    )


def test_the_parse_of_the_rule_actually_rejects_bad_names():
    # Positive control: the pattern above must be a rule, not a rubber stamp.
    for bad in ("Sch.netlist", "sch..netlist", "sch", "sch.", "sch.Netlist", "1sch.x", "sch.x.y.z"):
        assert NAME_PATTERN.match(bad) is None, f"{bad!r} should not be a valid action name"
    for good in ("sch.netlist", "lib.device.get", "pcb.doc.new", "doc.list", "sys.probe"):
        assert NAME_PATTERN.match(good) is not None, f"{good!r} should be valid"


def test_reserved_names_are_actually_reserved():
    # The exemption above must not become a hiding place for sloppy names.
    reserved = {action.name for action in ACTIONS if action.name in RESERVED_NAMES}
    assert reserved == set(RESERVED_NAMES), (
        f"expected exactly {sorted(RESERVED_NAMES)} to use the reserved form, got {sorted(reserved)}"
    )


def test_owner_is_one_of_the_two_sides():
    for action in ACTIONS:
        assert action.owner in OWNERS, f"{action.name}: owner={action.owner!r}"


def test_params_are_unique_within_an_action():
    for action in ACTIONS:
        duplicates = sorted({p for p in action.params if action.params.count(p) > 1})
        assert duplicates == [], f"{action.name}: duplicate params {duplicates}"


@pytest.mark.parametrize("obsolete", ["total", "reqId", "id"])
def test_params_do_not_include_transport_fields(obsolete):
    # The envelope carries these; a catalogue entry that names one is describing
    # the wire format instead of the action's own inputs.
    users = [action.name for action in ACTIONS if obsolete in action.params]
    assert users == []


def test_every_action_declares_a_risk():
    """The gate is only as good as this field's coverage, so it has no default."""
    for action in ACTIONS:
        assert action.risk in RISKS, f"{action.name}: risk={action.risk!r}"


def test_create_actions_declare_confirm():
    """A `create` action must expose the parameter its own gate demands.

    The daemon refuses a `create` action unless `params.confirm is True`. If a
    `create` entry forgot to declare `confirm`, the refusal could never be
    lifted by a caller and the action would be permanently dead — a gate that
    reads correct but blocks its own subject.
    """
    for action in ACTIONS:
        if action.risk != "create":
            continue
        assert "confirm" in action.params, (
            f"{action.name} is a create action but does not declare confirm — "
            "no caller could ever satisfy CONFIRMATION_REQUIRED"
        )


def test_dangerous_actions_declare_confirm():
    """Same gate, same requirement: the dangerous tier (2026-10-06) is refused
    unless `confirm is True`, so a gated action must declare the parameter."""
    for action in ACTIONS:
        if action.risk != "dangerous":
            continue
        assert "confirm" in action.params, (
            f"{action.name} is a dangerous action but does not declare confirm — "
            "no caller could ever satisfy CONFIRMATION_REQUIRED"
        )


def test_the_dangerous_tier_is_exactly_the_reviewed_set():
    """#58 同病的疫苗：危险档的成员是**评审过的清单**，不是谁都能落进来的默认值。

    sys.self_update 曾在 PROGRESS 里被定性「破坏性」而枚举值写 write——事实在
    散文里、没有闸对拍。这条钉双向：名单里的动作必须是 dangerous，dangerous
    的动作必须只有名单里这些。要把新动作放进危险档，先改这个清单——
    那就是评审发生的地方。
    """
    reviewed = {"sys.self_update", "sys.set_document_source"}
    # 评审记录：sys.set_document_source（R1-3，主代理 2026-10-13 裁方案 1）——
    # 写活动文档的源文本，dangerous 档；uuid 必须等于活动文档（DOC_NOT_ACTIVE），
    # 侦察用途、scratch 页限定。
    actual = {action.name for action in ACTIONS if action.risk == "dangerous"}
    assert actual == reviewed, (
        f"the dangerous tier drifted from the reviewed set: "
        f"unexpected {sorted(actual - reviewed)}, missing {sorted(reviewed - actual)}"
    )


def test_only_document_producing_actions_are_create():
    """`create` means "a whole document comes or goes", and the list is short.

    Placement actions write into an existing page; they do not bring a new
    document into the project, so they are `write`. If this set grows, the
    question to answer is "does this bring a new document into existence?".

    `doc.delete_page` (2026-11-19, xianyuyijinban's rule) is the tier's third
    member — the other half of the same document lifecycle. It was `write`
    until then, which meant the "don't delete a page unasked" promise was
    prose in the recovery text and no gate; the daemon's confirmation gate is
    keyed on this field, so filing it here is what makes the rule mechanical.
    """
    creators = {action.name for action in ACTIONS if action.risk == "create"}
    # 696B5: dmt_Board.createBoard really does bring a board entity into existence.
    assert creators == {"sch.doc.new", "pcb.doc.new", "board.doc.new", "doc.delete_page"}, (
        f"create actions are {sorted(creators)}; a new one needs the gate's "
        "reasoning re-checked, not just a label"
    )


def test_the_three_write_surfaces_are_where_they_belong():
    # Cheap tripwire for the labels that matter most: naming, attributes, save.
    assert {a.name for a in ACTIONS if a.risk == "write"} >= {
        "sch.place_component",
        "sch.place_wire",
        "sch.set_component_attribute",
        "doc.rename",
        "sch.doc.save",
    }


def test_page_addressed_placements_declare_pageuuid():
    """A placement that targets a page must name that page in its params.

    `sch.place_netlabel` and `sch.place_text` already carry `pageUuid` so a
    caller can refuse to draw into a page the editor is not focused on (#44).
    The three siblings that draw the same way — wire, power flag, net port —
    must declare it too, otherwise the guard is only reachable on part of the
    placement surface and the catalogue reads as if the guard were universal.
    """
    for name in ("sch.place_wire", "sch.place_power", "sch.place_netport"):
        action = next(a for a in ACTIONS if a.name == name)
        assert "pageUuid" in action.params, (
            f"{name} places into the focused page but does not declare pageUuid"
        )


def test_the_attribute_reader_is_read_only_and_page_addressed():
    """053P: `sch.list_attributes` must stay a read, and must name its page.

    The attribute namespace also carries `createNetLabel` / `modify` / `delete`,
    so the entry that reads it is exactly the place where a write could slip in.
    `pageUuid` is required in the handler because `guardPage` alone treats a
    missing uuid as an unguarded interactive probe; without the parameter in the
    catalogue a caller cannot see that the guard exists.
    """
    action = next(a for a in ACTIONS if a.name == "sch.list_attributes")
    assert action.owner == "connector"
    assert action.risk == "read", "the attribute enumeration must not change content"
    assert action.params == ("pageUuid", "parentPrimitiveId")
    assert "readErrors" in action.returns, "unreadable fields must be reportable, not null"


def test_the_attribute_mover_is_write_but_pose_only():
    """053Q/053U: `sch.move_attribute` stays inside position + one visibility bit.

    The action exists to place a net name that is an attribute, and the whole
    point of the slice is that it cannot become a general attribute editor: the
    catalogue must not advertise `key` / `value` / `keyVisible` as writable, or a
    caller will pass them and read a `BAD_REQUEST` as an accident rather than
    as the boundary. 053U admits exactly one more member — `valueVisible` — so a
    duplicated net name can be hidden without clearing the wire's net.
    """
    action = next(a for a in ACTIONS if a.name == "sch.move_attribute")
    assert action.owner == "connector"
    assert action.risk == "write", "moving text is a design write"
    for required in ("pageUuid", "primitiveId", "parentPrimitiveId", "expectedKey", "expectedValue"):
        assert required in action.params, f"{required} is part of the identity check"
    assert "valueVisible" in action.params, "053U: hiding one ATTR is a stated capability"
    for forbidden in ("key", "value", "keyVisible", "fontSize", "color"):
        assert forbidden not in action.params, (
            f"{forbidden} must not be advertised — the mover writes x/y/rotation/alignMode/valueVisible"
        )
    assert "mismatched" in action.returns, "an unconfirmed move must be reportable"


def test_doc_open_is_risk_write_like_doc_focus():
    """#44: `doc.open` was filed as `read` next to the other focus movers.

    `doc.focus` has been `write` all along, and neither call changes a byte of
    the project — both decide which page the next placement lands on. Leaving
    one of the pair at `read` makes the risk field answer "does it change
    content?" when the editor's real question is "what can this move me onto?".
    """
    by_name = {action.name: action for action in ACTIONS}
    assert by_name["doc.open"].risk == "write"
    assert by_name["doc.open"].risk == by_name["doc.focus"].risk


def test_read_actions_never_claim_to_write():
    for action in ACTIONS:
        if action.risk != "read":
            continue
        assert "confirm" not in action.params, (
            f"{action.name} is a read action but takes confirm — reads are not gated"
        )


def test_confirmation_required_is_a_real_error_code():
    assert ErrorCodes.CONFIRMATION_REQUIRED == "CONFIRMATION_REQUIRED"


def test_the_rendered_table_shows_every_action_and_its_risk():
    rendered = describe_actions()
    for action in ACTIONS:
        assert action.name in rendered, f"{action.name} is missing from --help"
        assert action.risk in rendered
    assert rendered.count("doc.list") == 1, "the rendered table has duplicates"


def test_pair_authorize_is_a_daemon_owned_write_that_takes_a_code():
    """549: the one action that lets a connector write the pairing record.

    Pinned here because the entry is the whole surface: if it became
    connector-owned the editor could authorise its own pairing (exactly the
    trust-on-first-use hole 549 closes), and if it stopped declaring `code` the
    refusal for a missing one would read like an accident.

    `write`, not `read`: no project byte moves, but the answer to "may this
    connector in?" changes, and that is what the risk field is read for. Filing
    it as a read would hand a caller that was promised read-only (`bridge call
    --read-only`, which the DSH tool always sets) the one grant the pairing gate
    rests on. `design_write` is still False — no schematic, no page, no focus —
    so the project whitelist stays out of it, and `confirm` is not declared: the
    typed code *is* the confirmation, and a `write` needs none.
    """
    action = next(a for a in ACTIONS if a.name == "pair.authorize")
    assert action.owner == "daemon"
    assert action.risk == "write"
    assert action.params == ("code",)
    assert action.design_write is False
    assert "confirm" not in action.params
    assert "pairCodeRequired" in action.summary


def test_the_pin_nc_writer_is_a_narrow_parent_scoped_write():
    """044: `sch.set_pin_no_connected` writes one pin flag and nothing else.

    The F1 rebuild's real NC crosses need this write, and the entry is the whole
    advertised surface. It must stay a `write` (it changes existing content, not
    a document's lifecycle), must name the page, the parent and the pin, must
    carry the two identity claims the handler checks, and must not advertise any
    coordinate / net / generic property parameter — the handler refuses unknown
    parameters by name, and the catalogue is where a caller reads that.
    """
    action = next(a for a in ACTIONS if a.name == "sch.set_pin_no_connected")
    assert action.owner == "connector"
    assert action.risk == "write", "setting a pin's NC flag changes the design"
    assert action.params == (
        "pageUuid", "parentPrimitiveId", "primitiveId",
        "expectedPinNumber", "noConnected", "expectedNoConnected",
    )
    assert "mismatched" in action.returns, "an unconfirmed write must be reportable"
    assert "applied" in action.returns, "the read-back verdict must be advertised"
    assert "coordinatesBefore" in action.returns, (
        "the V4.1.100 coordinate evidence must be part of the answer"
    )
    assert "coordinatesAfter" in action.returns, (
        "an after-coordinate that moved must be reportable, not inferred"
    )
    for forbidden in ("x", "y", "net", "pinNumber", "rotation"):
        assert forbidden not in action.params, (
            f"{forbidden} must not be advertised — only noConnected is forwarded"
        )
