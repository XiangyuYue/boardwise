from boardwise.engines import drawcompiler as dc


def test_generic_lead_body_clearance_ruler():
    # A vertical lead beside a box: one unit is inside the two-unit visible
    # clearance, four units is not. Deliberately unrelated to the MCU page.
    tight = dc._lead_body_too_close(
        [(10.0, 0.0), (10.0, 40.0)], [(0.0, 8.0, 9.0, 30.0)]
    )
    clear = dc._lead_body_too_close(
        [(10.0, 0.0), (10.0, 40.0)], [(0.0, 8.0, 6.0, 30.0)]
    )
    assert tight is not None
    assert "1 units" in tight
    assert clear is None
    assert dc.LEAD_BODY_CLEARANCE >= 2.0


def test_generic_lateral_path_leaves_along_pin_axis_first():
    # S-22: any vertical flag lead shifted sideways must first run along the
    # pin's own axis for at least one grid step, then turn, never past anchor.
    for point, anchor in (((40.0, 20.0), (40.0, 80.0)),
                          ((40.0, 80.0), (40.0, 20.0))):
        path = dc._lateral_flag_path(point, anchor, 15.0, 5.0)
        assert path is not None and len(path) == 4
        direction = 1.0 if anchor[1] > point[1] else -1.0
        first_x = abs(path[1][0] - point[0]) <= 1e-9
        first_y = (path[1][1] - point[1]) * direction
        assert first_x and 5.0 - 1e-9 <= first_y < abs(anchor[1] - point[1])
        assert abs(path[2][1] - path[1][1]) <= 1e-9
        assert abs(path[3][0] - path[2][0]) <= 1e-9
        assert abs(path[3][1] - anchor[1]) <= 1e-9
        # The jog row stays between the pin and the original anchor.
        assert 0.0 < (path[2][1] - point[1]) * direction < abs(
            anchor[1] - point[1]
        )
    assert dc._lateral_flag_path((0.0, 0.0), (0.0, 5.0), 10.0, 5.0) is None
