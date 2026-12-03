"""700J: an archipelago island's stated `side` reaches the page's slot table.

536 put `side` in the document (`islands[].side`, one of left/right/top/bottom)
and 700E-700I drew the P5 page without it: `IslandSubgraph` carried id, role,
parts, nets and group, `IslandBlock` carried the same, and `_page_slots` read
**only** `role`.  So a `feedback` island declared `side: "bottom"` still landed on
the bridge's top row, and the whole-page box stayed 10 units above the sheet.

What this batch adds is one path and one consumption rule, nothing else:

* `IslandSubgraph.side` <- `LayoutIsland.side` (verbatim, empty when unstated);
* `IslandBlock.side` <- `IslandSubgraph.side`, carried through `translated()`;
* `_page_slots` applies it to the **role's own slot**: left/right shift the
  column by one, top/bottom pick the row, and a target another block already
  holds goes through the existing "a column of its own in the bottom row" rule —
  never two blocks in one slot.

Everything here is synthesized (no `.tmp` container, no production fixture, no
editor): the mini feedback island is 700F/700H's own fixture shape.
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.islands import LayoutIsland
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout
from boardwise.engines.islandlayout import (
    ISLAND_SLOTS,
    IslandBlock,
    _page_slots,
    pack_islands,
)

NETS = {
    "VOUT": ("power", ("R7.1",)),
    "SEC_GND": ("gnd", ("R8.2", "U4.A")),
    "FB_SENSE": ("signal", ("R7.2", "R8.1", "U4.REF")),
    "LED_K": ("signal", ("U4.K",)),
}


def _profile(ref: str, body, pins, poses=None) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref=ref, title=ref, body=body,
        poses=list(poses) if poses is not None else
        [SymbolPose(0, False), SymbolPose(90, False), SymbolPose(270, False)],
        pins=[
            SymbolPin(number=number, tip=tip, name=number, direction=direction)
            for number, tip, direction in pins
        ],
    )


def _profiles() -> dict[str, SymbolProfile]:
    return {
        "R": _profile("R", (-20.0, -10.0, 20.0, 10.0),
                      (("1", (-50.0, 0.0), "left"), ("2", (50.0, 0.0), "right")),
                      poses=[SymbolPose(270, False), SymbolPose(0, False)]),
        "U_REF": _profile("U_REF", (-20.0, -20.0, 20.0, 20.0),
                          (("A", (-50.0, 0.0), "left"), ("K", (50.0, 0.0), "right"),
                           ("REF", (0.0, 40.0), "up"))),
    }


def _circuit() -> CircuitSpec:
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "U4", "symbolRef": "U_REF", "value": "TL431"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members)}
            for net_id, (cls, members) in NETS.items()
        ],
        "nc": [],
    })


def _island(side: str = "") -> LayoutIsland:
    return LayoutIsland(
        id="feedback", parts=["U4", "R7", "R8"], role="feedback",
        name="feedback", group="flyback", owner="U5", kind="functional",
        side=side,
    )


def _block(role: str, *, island_id: str | None = None, side: str = "") -> IslandBlock:
    """A hand-made block: no geometry, so only the slot table is under test."""
    return IslandBlock(
        island_id=island_id or role, role=role, anchor="A", side=side,
    )


# ------------------------------------------------- 1. side travels to the block


def test_the_subgraph_carries_the_islands_stated_side():
    circuit = _circuit()
    for side in ("left", "right", "top", "bottom"):
        subgraph = islandlayout.island_subgraph(circuit, _island(side), ())
        assert subgraph.side == side, side


def test_an_island_that_states_no_side_carries_the_empty_word():
    circuit = _circuit()
    assert islandlayout.island_subgraph(circuit, _island(), ()).side == ""


def test_the_block_carries_the_side_from_its_subgraph():
    circuit = _circuit()
    subgraph = islandlayout.island_subgraph(circuit, _island("bottom"), ())
    block = islandlayout.layout_island(circuit, subgraph, _profiles())
    assert block.side == "bottom"


def test_a_moved_block_keeps_its_side_and_moves_whole():
    circuit = _circuit()
    subgraph = islandlayout.island_subgraph(circuit, _island("bottom"), ())
    block = islandlayout.layout_island(circuit, subgraph, _profiles())
    moved = block.translated(35.0, -20.0)
    assert moved.side == "bottom"
    # rigid: same parts, same relative geometry, only the offset differs
    assert [p.part_id for p in moved.parts] == [p.part_id for p in block.parts]
    for before, after in zip(block.parts, moved.parts):
        assert (after.x - before.x, after.y - before.y) == (35.0, -20.0)
    assert moved.plan().geometry_sha256() != block.plan().geometry_sha256() or not block.parts


# ------------------------------------------- 2. the slot table consumes the side


@pytest.mark.parametrize(
    ("role", "side", "expected"),
    [
        # `feedback`'s role slot is (1, 0): left/right move the column only.
        ("feedback", "left", (0, 0)),
        ("feedback", "right", (2, 0)),
        # `bridge`'s role slot is (1, 1): top/bottom move the row only.
        ("bridge", "top", (1, 0)),
        ("feedback", "bottom", (1, 1)),
    ],
)
def test_each_side_moves_only_its_own_axis(role, side, expected):
    slots = _page_slots([_block(role, side=side)])
    assert slots[role] == expected


def test_a_stated_side_that_is_already_taken_moves_to_a_new_bottom_column():
    """`feedback side: bottom` wants (1, 1) — the bridge's own default slot."""
    bridge = _block("bridge")
    feedback = _block("feedback", side="bottom")
    slots = _page_slots([bridge, feedback])

    assert slots["bridge"] == (1, 1)
    assert slots["feedback"] != (1, 1), "two pictures may not share one slot"
    assert slots["feedback"][1] == 1, "it still lands in the bottom row"
    assert slots["feedback"][0] not in (1,), "a column of its own, not the bridge's"
    assert len(set(slots.values())) == 2


def test_negative_control_no_two_blocks_ever_share_a_slot():
    """Every side on one page, all of them colliding: still one slot per block."""
    blocks = [
        _block("primary", side="right"),     # (0, 1) -> (1, 1): bridge's slot
        _block("control", side="bottom"),    # (0, 0) -> (0, 1): primary's slot
        _block("bridge"),
        _block("secondary", side="left"),    # (2, 1) -> (1, 1): taken
        _block("feedback", side="bottom"),   # (1, 0) -> (1, 1): taken
        _block("mystery", island_id="mystery"),
    ]
    slots = _page_slots(blocks)
    assert len(slots) == len(blocks)
    assert len(set(slots.values())) == len(blocks), slots
    # the colliding side still lands in the bottom row rather than the top one
    assert slots["feedback"][1] == 1


def test_a_side_that_reaches_a_free_slot_keeps_its_own_row():
    """`right` on the feedback column lands above `secondary`, not on it."""
    blocks = [_block("feedback", side="right"), _block("secondary")]
    slots = _page_slots(blocks)
    assert slots["feedback"] == (2, 0)
    assert slots["secondary"] == (2, 1)


def test_an_unknown_role_keeps_its_own_bottom_row_column():
    """520m's behaviour, unchanged: a role the table does not name is placed."""
    slots = _page_slots([_block("primary"), _block("mystery")])
    assert slots["primary"] == (0, 1)
    assert slots["mystery"][1] == 1
    assert slots["mystery"][0] >= 3


def test_an_unstated_side_keeps_every_named_role_in_its_own_slot():
    blocks = [_block(role) for role, _c, _r in ISLAND_SLOTS]
    slots = _page_slots(blocks)
    assert slots == {role: (column, row) for role, column, row in ISLAND_SLOTS}


def test_an_unknown_side_word_is_a_no_op():
    """The closed vocabulary is the parser's; a block built by hand stays put."""
    slots = _page_slots([_block("feedback", side="sideways")])
    assert slots["feedback"] == (1, 0)


# ------------------------------------- 3. an unstated side is byte-identical


def test_a_page_with_no_stated_side_packs_exactly_as_before():
    """The 520m numbers, with and without an explicit empty `side`."""
    circuit = _circuit()
    profiles = _profiles()
    subgraph = islandlayout.island_subgraph(circuit, _island(), ())
    plain = islandlayout.layout_island(circuit, subgraph, profiles)
    explicit = islandlayout.layout_island(
        circuit,
        islandlayout.IslandSubgraph(
            island_id=subgraph.island_id, role=subgraph.role,
            parts=subgraph.parts, nets=subgraph.nets, group=subgraph.group,
            side="",
        ),
        profiles,
    )
    assert plain.plan().geometry_sha256() == explicit.plan().geometry_sha256()

    page = pack_islands([plain])
    assert page.slots == {"feedback": (1, 0)}
    assert page.blocks[0].side == ""
    assert page.bbox() == pack_islands([explicit]).bbox()
