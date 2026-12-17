"""Read a dense, synthetic controller without relying on specific net names."""
import math

import pytest

from boardwise.core import textmetrics
from boardwise.engines import drawcompiler as dc
from test_068i_signal_shunt import _case, _draw, _first_attempt, _wire


@pytest.fixture(scope='module')
def bank():
    return _draw(*_case())


def test_return_and_rail_turn_are_separate(bank):
    plan, pins, metrics = bank
    pad = pins['R8.2']
    lead, = [s for s in plan.segments if s.net == 'VCC_3V3' and pins['U7.16'] in s.points]
    assert abs(lead.points[-1][0] - pad[0]) >= dc.FLAG_CLEARANCE
    assert any({pad, pins['U7.15']} <= set(s.points) for s in plan.segments if s.net == 'GND')
    assert metrics['crossings'] == 0 and metrics['bends'] <= 18
    assert metrics['wire_length'] <= 2482.5
    assert sum(math.dist(a, b) for a, b in zip(_wire(plan), _wire(plan)[1:])) == 40
    assert not any('lane of C1.1 was dropped' in note for note in plan.notes)


def test_return_leaves_ink_clearance_on_both_sides(bank):
    plan, _, _ = bank
    # Measure the wire centre against the actual rectangle, independently
    # of the router's obstacle list. C1 borders the other side of the path.
    for left, bottom, right, top in [(380.5, 604.5, 389.5, 625.5),
                                      (346.5, 564.5, 363.5, 575.5)]:
        for s in plan.segments:
            for a, b in zip(s.points, s.points[1:]):
                dx = max(left - max(a[0], b[0]), min(a[0], b[0]) - right, 0)
                dy = max(bottom - max(a[1], b[1]), min(a[1], b[1]) - top, 0)
                assert math.hypot(dx, dy) >= dc.FLAG_CLEARANCE, (s.net, a, b)


@pytest.mark.parametrize('flag', [True, False])
def test_bank_values_belong_to_nearest_part_and_keep_every_row(bank, flag):
    plan, _, _ = bank if flag else _draw(*_case(False))
    centres = {q.part_id: (q.x, q.y) for q in plan.parts}
    for owner, value in [('C4', '100nF'), ('C5', '10uF/16V')]:
        rows = [t for t in plan.texts if t.part_id == owner]
        assert [(t.kind, t.text) for t in rows] == [('reference', owner), ('value', value)]
        for t in rows:
            for box in (t.bbox, textmetrics.host_row_box(t.bbox[:2], t.text)):
                mid = ((box[0]+box[2])/2, (box[1]+box[3])/2)
                assert min(centres, key=lambda k: math.dist(mid, centres[k])) == owner


def test_locked_page_retains_its_text_and_original_signal_lane(monkeypatch):
    def unexpected(*args):
        pytest.fail('a locked page must not enter the free text search')

    monkeypatch.setattr(dc, '_bank_text_repair', unexpected)
    plan = _first_attempt(userLocks=[dict(partId='U7', x=510, y=580, rotation=0)])
    assert [(t.x, t.y) for t in plan.texts if t.part_id == 'C4'] == [(151, 577), (140, 563)]
    assert _wire(plan)[0] == (120, 625)


def test_reject_a_text_trial_outside_the_sheet(monkeypatch):
    from dataclasses import replace

    seen = []

    def outside(ctx, placed, plan):
        seen.append(True)
        return [replace(t, x=-10, bbox=(-20, 100, 0, 110)) if t.part_id == 'C4' else t
                for t in plan.texts]

    monkeypatch.setattr(dc, '_bank_text_repair', outside)
    plan = _first_attempt()
    assert seen and [(t.x, t.y) for t in plan.texts if t.part_id == 'C4'] == [(151, 577), (140, 563)]
    assert _wire(plan)[0] == (385, 635)
