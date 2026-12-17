"""068F: a single-foot native label must not sit where its own pin cannot see it.

068E's page printed the one-foot `VCC_5V` name four rungs left of its pin, and
the run from the pin to that box went straight through R1's placeholder: every
hard check (``occupied``, ``avoid``, a foreign conductor) passed, because none
of them asks whether the *anchor* can still be read as attached to the box.

The ladder therefore remembers the first **legal but hidden** box, keeps trying
the remaining directions, and only returns to that box when no direction gives
a legal box the anchor can see. This file drives the production
:func:`boardwise.engines.drawcompiler._label_for` with the switch the fix adds;
only the pin-orientation lookup is stubbed, so the preferred direction is the
input the real ``_label_for`` would receive from the symbol profile.

The geometry is synthetic on purpose (a permanent test may not read workspace
samples). It reproduces the 068E shape relative to the real ruler:
the rung next to the anchor is blocked by an occupied box, the second rung is
legal but its anchor run cuts that box, and one vertical direction is clear.
"""

from __future__ import annotations

from types import SimpleNamespace

import boardwise.engines.drawcompiler as dc

NET = "VCC_5V"
POINT = (240.0, 665.0)
WIDTH = dc.text_width(NET)
HALF_X = WIDTH / 2.0 + dc.TEXT_GAP
HALF_Y = dc.TEXT_SIZE / 2.0 + dc.TEXT_GAP
RUNG1 = dc.font_text_box(NET, x=POINT[0] - HALF_X, y=POINT[1])
RUNG2 = dc.font_text_box(NET, x=POINT[0] - 2.0 * HALF_X, y=POINT[1])
RIGHT1 = dc.font_text_box(NET, x=POINT[0] + HALF_X, y=POINT[1])
VERTICAL = dc.font_text_box(NET, x=POINT[0], y=POINT[1] + HALF_Y)


def _blocker():
    """The 068E obstacle: between the legal rung's centre and the anchor.

    It covers the near rung's box (so rung 1 is illegal) and stops short of the
    vertical box, so the vertical direction stays legal while the horizontal
    rungs are legal-but-hidden.
    """
    right = POINT[0] - WIDTH / 2.0 - 1.0
    return (RUNG2[2] + 1.0, POINT[1] - 10.0, right, POINT[1] + 10.0)


def _pin_shadow():
    """Two thin boxes that cut both vertical anchor runs, not the boxes."""
    upper = (POINT[0] - 3.0, POINT[1] + 1.0, POINT[0] + 3.0, POINT[1] + 7.0)
    lower = (POINT[0] - 3.0, POINT[1] - 7.0, POINT[0] + 3.0, POINT[1] - 1.0)
    return (upper, lower)


def _body():
    """The symbol the pin belongs to: right of the anchor, clear of vertical."""
    return (
        POINT[0] + WIDTH / 2.0 + 2.0, POINT[1] - 25.0,
        POINT[0] + WIDTH / 2.0 + 82.0, POINT[1] + 25.0,
    )


class _Policy:
    stub = "auto"
    stub_min = 0.0
    row_model = "anchored"


class _Circuit:
    def __init__(self, members):
        self._net = SimpleNamespace(members=list(members))

    def net(self, net_id):
        return self._net if net_id == NET else None


class _Ctx:
    def __init__(self, placement, members):
        self.presentation = SimpleNamespace(
            text_placement=placement, label_policy=_Policy(),
        )
        self.circuit = _Circuit(members)

    def lateral(self):
        return (-1.0, 0.0)


def _run(monkeypatch, placement="native-attr", members=("R2.1",),
         blocks_vertical=False, page_members=None):
    # Only the symbol-local pin lookup is stubbed: the ladder, the switch, the
    # hard checks and the single append are the production ones.
    monkeypatch.setattr(dc, "_pin_direction", lambda *args: None)
    ctx = _Ctx(placement, members)
    if page_members is not None:
        ctx.net_members = {NET: page_members}
    occupied = [_blocker(), _body()]
    if blocks_vertical:
        occupied.extend(_pin_shadow())
    label = dc._label_for(
        ctx, NET, "R2", "1", POINT, SimpleNamespace(poses={}), occupied,
    )
    return label, occupied


def _centre_x(box):
    return (box[0] + box[2]) / 2.0


def test_the_synthetic_page_is_still_the_068e_shape():
    """Pin the premise the other tests reason about, so a ruler change shows."""
    assert 20.0 < WIDTH < 60.0, WIDTH
    assert dc._overlaps(RUNG1, _blocker()), "near rung must be illegal"
    assert not dc._overlaps(RUNG2, _blocker()), "second rung must be legal"
    assert dc._segment_hits_box(
        POINT, (_centre_x(RUNG2), POINT[1]), _blocker(),
    ), "the anchor run to rung 2 must cut the obstacle"
    assert not dc._overlaps(VERTICAL, _blocker())
    assert not dc._overlaps(VERTICAL, _body())
    assert dc._overlaps(RIGHT1, _body()), "the far side must be the body"
    upper, lower = _pin_shadow()
    assert not dc._overlaps(VERTICAL, upper)
    assert not dc._overlaps(VERTICAL, lower)
    assert dc._segment_hits_box(
        POINT, (POINT[0], POINT[1] + HALF_Y), upper,
    ), "the upper shadow must cut the upward anchor run"


def test_native_single_foot_prefers_the_visible_box(monkeypatch):
    label, occupied = _run(monkeypatch)

    assert label.bbox == VERTICAL, (label.bbox, VERTICAL)
    assert label.bbox != RUNG2, "the legal-but-hidden rung must not win"
    assert (label.x, label.y) == POINT, "the anchor is the electrical fact"


def test_the_switch_appends_exactly_one_box_and_keeps_the_anchor(monkeypatch):
    label, occupied = _run(monkeypatch)

    assert len(occupied) == 3, occupied
    assert occupied[-1] == label.bbox
    assert occupied.count(label.bbox) == 1


def test_default_mode_keeps_the_first_legal_box(monkeypatch):
    """A page that did not ask for `native-attr` must not move by one unit."""
    label, _ = _run(monkeypatch, placement="host")

    assert label.bbox == RUNG2, (label.bbox, RUNG2)


def test_a_multi_member_net_keeps_the_first_legal_box(monkeypatch):
    """Only a net with one member is in scope for the visible-box preference."""
    label, _ = _run(monkeypatch, members=("R2.1", "R3.2"))

    assert label.bbox == RUNG2, (label.bbox, RUNG2)


def test_a_cross_module_net_with_one_local_pin_keeps_its_carrier(monkeypatch):
    label, _ = _run(monkeypatch, page_members=2)
    assert label.bbox == RUNG2


def test_a_single_pin_on_the_whole_page_prefers_a_visible_box(monkeypatch):
    label, _ = _run(monkeypatch, page_members=1)
    assert label.bbox == VERTICAL


def test_no_visible_box_falls_back_to_the_first_legal_one(monkeypatch):
    """With every direction hidden, the first legal box — not rung 1 — is used."""
    label, _ = _run(monkeypatch, blocks_vertical=True)

    assert label.bbox == RUNG2, (label.bbox, RUNG2)
    assert label.bbox != RUNG1, "the first candidate is not the first legal box"
