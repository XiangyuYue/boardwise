"""Synthetic page-id collisions, checked via the public project reader and pin geometry."""

from itertools import permutations
import json
import zipfile

import pytest

from boardwise.parsers.schematic import build_project_model


def _record(kind, uid=None, **body):
    envelope = {"type": kind, "ticket": 1}
    if uid is not None:
        envelope["id"] = uid
    payload = json.dumps(body) if body else ""
    return json.dumps(envelope, separators=(",", ":")) + "||" + payload + "|"


def _doc(kind, uid, **meta):
    return [_record("DOCHEAD", docType=kind, uuid=uid), _record("META", "META", **meta)]


def _attr(parent, key, value):
    return _record("ATTR", f"{parent}-{key}", parentId=parent, key=key, value=value)


def _symbol(uid, pins):
    rows = _doc("SYMBOL", uid, title=uid)
    for i in range(pins):
        rows += [
            _record("PIN", f"pin-{i}", x=0, y=-20*i, zIndex=i+2),
            _attr(f"e{i+2}", "Pin Number", str(i+1)),
            _attr(f"e{i+2}", "Pin Name", f"P{i+1}"),
        ]
    return rows


def _part(ref, uid=None, *, displaced=False, value="10k"):
    uid = uid or f"comp-{ref}"
    kind = ref[0]
    return [
        _record("COMPONENT", uid, partId=f"part-{ref}", x=100 if kind == "R" else 300,
                y=-100, zIndex=10),
        *([_record("LINE")] if displaced else []),  # ends the adjacent ATTR run
        _attr(uid, "Designator", ref), _attr(uid, "Value", value), _attr(uid, "Symbol", kind),
    ]


def _wire(target=1, *, label=None, graphic=False, placeholder=False):
    # The target pin on U is at (300, 100 + 20*(target-1)) in canvas coordinates.
    return [
        *([] if graphic else [_record("WIRE", "w", zIndex=40)]),
        *([_record("LINE")] if placeholder else []),
        _record("LINE", "line", lineGroup="w", startX=100, startY=-100,
                endX=300, endY=-100-20*(target-1)),
        *([_attr("w", "NET", label)] if label else []),
    ]


def _project(tmp_path, pages, *, separate=False):
    rows = _symbol("R", 2) + _symbol("U", 3)
    # Declarations are independent of stream order. Only the page blocks move.
    for z, tag in enumerate("ABC" if separate else ["all"], 1):
        rows += _doc("BOARD", f"b-{tag}", title=f"Board-{tag}", zIndex=z)
        rows += _doc("SCH", f"s-{tag}", board=f"b-{tag}")
    for tag, parts in pages:
        rows += _doc("SCH_PAGE", tag, schematic="s-" + (tag if separate else "all"))
        rows += parts
    source = tmp_path / "scope.epro2"
    with zipfile.ZipFile(source, "x") as archive:
        archive.writestr("test.epru", "\n".join(rows) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "scope"}))
    return build_project_model(source)


def _assert_partition(board, *connected, nc=()):
    """Assert every pin in both directions. A bare pin is a singleton, not an NC."""
    actual = {f"{ref}.{p.number}": p.net for ref, c in board.components.items() for p in c.pins}
    expected_pins = {f"{ref}.{n}" for ref in board.components
                     for n in range(1, 3 if ref.startswith("R") else 4)}
    assert set(actual) == expected_pins
    assert {pin for pin, net in actual.items() if net is None} == set(nc)
    groups = [sorted(group) for group in connected]
    groups += [[pin] for pin in expected_pins.difference(nc, *connected)]
    members = {name: sorted(f"{d}.{n}" for d, n in net.pins) for name, net in board.nets.items()}
    assert sorted(members.values()) == sorted(groups)
    assert all(actual[pin] == name for name, pins in members.items() for pin in pins)
    return actual


@pytest.mark.parametrize("order", list(permutations("ABC")), ids="".join)
def test_reused_wire_group_id_is_page_local_in_every_order(tmp_path, order):
    pages = [(tag, _part("R1", f"r-{tag}") + _part("U1", f"u-{tag}")
              + _wire("ABC".index(tag)+1)) for tag in order]
    project = _project(tmp_path, pages, separate=True)
    assert [b.board.uuid for b in project.boards] == ["b-A", "b-B", "b-C"]
    for board, tag, target in zip(project.boards, "ABC", (1, 2, 3)):
        assert board.board.title == f"Board-{tag}"
        assert board.board.page_uuids == (tag,)
        assert set(board.components) == {"R1", "U1"}
        _assert_partition(board, {"R1.1", f"U1.{target}"})
        assert board.pin_wires["wires"] == {tag: [((100, 100), (300, 100+20*(target-1)))]}


def test_equal_ids_do_not_join_nets_but_explicit_same_board_labels_still_do(tmp_path):
    pages = []
    for i, label in enumerate(("SIG_A", "SIG_B", "SIG_A"), 1):
        rows = _part(f"R{i}")
        if i == 1:
            rows += _symbol("interleaved", 1)  # library block does not end this page
        rows += _part(f"U{i}") + _wire(label=label, placeholder=i == 1)
        pages.append((f"page-{i}", rows))
    board, = _project(tmp_path, pages).boards
    assert set(board.components) == {"R1", "U1", "R2", "U2", "R3", "U3"}
    pins = _assert_partition(board, {"R1.1", "U1.1", "R3.1", "U3.1"}, {"R2.1", "U2.1"})
    assert pins["R1.1"] == "SIG_A" and pins["R2.1"] == "SIG_B"


def test_a_wire_head_does_not_promote_a_graphic_on_another_page(tmp_path):
    board, = _project(tmp_path, [
        ("graphic", _part("R1") + _part("U1") + _wire(graphic=True)),
        ("wire", _part("R2") + _part("U2") + _wire()),
    ]).boards
    assert set(board.components) == {"R1", "U1", "R2", "U2"}
    _assert_partition(board, {"R2.1", "U2.1"})
    assert board.pin_wires["wires"]["graphic"] == []


def test_no_connect_with_a_reused_container_id_only_hits_its_own_page(tmp_path):
    board, = _project(tmp_path, [
        ("nc", _part("U1", "shared") + [_attr("shared-e3", "NO_CONNECT", True)]),
        ("connected", _part("U2", "shared") + _part("R1") + _wire(2)),
    ]).boards
    assert set(board.components) == {"U1", "U2", "R1"}
    _assert_partition(board, {"R1.1", "U2.2"}, nc={"U1.2"})


@pytest.mark.parametrize("reverse", [False, True])
def test_displaced_attrs_find_the_local_component_in_either_order(tmp_path, reverse):
    pages = [("one", _part("R1", "shared", value="1k")),
             ("two", _part("R2", "shared", displaced=True, value="2k"))]
    board, = _project(tmp_path, pages[::-1] if reverse else pages).boards
    assert {d: c.value for d, c in board.components.items()} == {"R1": "1k", "R2": "2k"}
    _assert_partition(board)
