"""Independent geometry controls for the two Test V4 mains routing failures."""

from boardwise.engines import readability


def test_fuse_body_half_unit_invasion_and_boundary_are_distinguished():
    body = (74.5, 512.5, 107.5, 519.5)
    through = [(75, 538), (75, 510), (55, 510)]
    beside = [(75, 538), (74.5, 538), (74.5, 510), (55, 510)]
    assert readability._first_box_crossing(through, body) == (75, 516)
    assert readability._first_box_crossing(beside, body) is None


def test_bridge_pin_lead_and_an_outward_approach_are_distinguished():
    tip, inside = (120, 560), (130, 560)
    assert readability._collinear_overlap((124.5, 560), tip, tip, inside) == 4.5
    assert readability._collinear_overlap((117.5, 560), tip, tip, inside) == 0
