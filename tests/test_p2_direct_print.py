"""Keeping a pin label keeps its printed row, not just its electrical anchor."""
from xml.etree import ElementTree as ET

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import LayoutPart, LayoutSegment
from boardwise.core.presentationspec import PresentationModule, PresentationSpec
from boardwise.engines import svgpreview
from test_p2_direct_labels import _plan, _solo_before, _write_inputs


def test_kept_label_still_prints_at_its_bound_box_not_at_the_new_wire_midpoint(tmp_path):
    a = _write_inputs(tmp_path)
    after = _plan(tmp_path, a, 'keep').after

    def printed_position(plan):
        svg = svgpreview.render_svg(plan, a.profiles, page_box=a.page_box, scale=1.5)
        node, = [e for e in ET.fromstring(svg).iter() if e.tag.endswith('text') and e.text == 'X']
        return node.get('x'), node.get('y'), node.get('text-anchor')

    assert printed_position(after) == printed_position(a.layout)
    assert after.labels[0].bbox == a.layout.labels[0].bbox
    assert len(after.segments) == 1


# P2b ink: a direct-label declaration owns its anchor, not a right to put a
# foreign wire through the printed box.  This synthetic 9-unit-high box is the
# real failure shape: under readability's 10-unit chord threshold the generic
# gate is silent, so only a strict-interior check of the declared label sees it.
INK_BOX = (95.0, 445.5, 115.0, 454.5)


def _ink_inputs(tmp_path, action, *, crossing="center", hidden=False):
    """R1 carries the direct label; fixed R2 closes an OTHER-net loop.

    The loop's spine enters the nine-unit-high label box (or runs on its right
    border for ``crossing="border"``) while both of its endpoints land on real
    R2 pin tips — no dangling ends, and OTHER is a declared two-pin net.
    """
    layout = _solo_before()
    template = layout.parts[0]
    layout.parts.append(LayoutPart(
        part_id="R2", symbol_ref=template.symbol_ref,
        symbol_hash=template.symbol_hash, x=400.0, y=400.0,
        rotation=0.0, reference="R2",
    ))
    layout.labels[0].bbox = INK_BOX
    if hidden:
        layout.labels[0].text_mode = "native-hidden"
    label_x = 100.0 if action == "keep" else 250.0
    spine_x = label_x + (5.0 if crossing == "center" else 15.0)
    turn_x = spine_x + 15.0
    layout.segments.append(LayoutSegment(net="OTHER", points=[
        (400.0, 450.0), (400.0, 456.0), (spine_x, 456.0),
        (spine_x, 440.0), (turn_x, 440.0), (turn_x, 320.0),
        (400.0, 320.0), (400.0, 350.0),
    ]))
    circuit = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=template.symbol_ref, value="10k"),
            SpecPart(id="R2", symbol_ref=template.symbol_ref, value="10k"),
        ],
        nets=[
            SpecNet(id="X", cls="signal", members=["R1.1"]),
            SpecNet(id="OTHER", cls="signal", members=["R2.1", "R2.2"]),
        ],
    )
    presentation = PresentationSpec(
        modules=[PresentationModule(id="solo", parts=["R1", "R2"], role="divider")],
        grammar_ref="voltage-divider",
    )
    return _write_inputs(
        tmp_path, layout=layout, circuit=circuit, presentation=presentation,
    )


@pytest.mark.parametrize("action", ["keep", "move-with-group"])
def test_foreign_wire_inside_a_nine_unit_direct_label_box_is_refused(tmp_path, action):
    inputs = _ink_inputs(tmp_path, action)
    with pytest.raises(ValueError, match=r"direct label.*foreign wire.*segments\[0\]"):
        _plan(tmp_path, inputs, action)


def test_keep_added_same_net_wire_through_a_direct_label_box_is_exempt(tmp_path):
    layout = _solo_before()
    layout.labels[0].bbox = INK_BOX
    inputs = _write_inputs(tmp_path, layout=layout)
    result = _plan(tmp_path, inputs, "keep")
    assert result.after_proof["review"]["ok"] is True


@pytest.mark.parametrize("action", ["keep", "move-with-group"])
def test_foreign_wire_flush_with_direct_label_box_border_is_not_refused(tmp_path, action):
    # The right border after projection: touching the box is not entering it.
    inputs = _ink_inputs(tmp_path, action, crossing="border")
    result = _plan(tmp_path, inputs, action)
    assert result.after_proof["review"]["ok"] is True


@pytest.mark.parametrize("action", ["keep", "move-with-group"])
def test_native_hidden_direct_label_box_is_exempt(tmp_path, action):
    inputs = _ink_inputs(tmp_path, action, hidden=True)
    result = _plan(tmp_path, inputs, action)
    assert result.after_proof["review"]["ok"] is True
    assert result.after.labels[0].text_mode == "native-hidden"
