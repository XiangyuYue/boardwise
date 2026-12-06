from boardwise.engines import drawcompiler, readability
from test_530f_gate_tolerance import _flyback


def test_mixed_island_refusal_prioritizes_hard_objects_and_keeps_style_readings(monkeypatch):
    circuit, presentation, profiles = _flyback()
    hard = [
        readability.HardViolation("wire-through-body", ("segments[3]", "parts[C11]"), "first hit"),
        readability.HardViolation("wire-through-body", ("segments[3]", "parts[U4]"), "second hit"),
    ]
    floor = ["S-11: 4 crossing(s) in 53 wire segment(s)", "S-21: 1 unit between rows"]
    check = readability.check

    def body_hits(*args, **kwargs):
        checked = check(*args, **kwargs)
        checked.hard_violations = hard
        return checked

    monkeypatch.setattr(readability, "check", body_hits)
    monkeypatch.setattr(readability, "soft_floor_violations", lambda *args: floor)
    result = drawcompiler.compile(circuit, presentation, profiles)

    assert not result.ok and not result.candidates
    rejected, = result.rejected
    failure, = result.failures
    # The CLI exports the rejected reason and the final failure detail.
    for summary in (rejected.reason, failure.detail):
        assert "2 hard violation" in summary
        assert floor[0] in summary
        for token in ("wire-through-body", "segments[3]", "parts[C11]"):
            assert token in summary and summary.index(token) < summary.index(floor[0])
    assert rejected.violations == [*(finding.render() for finding in hard), *floor]
