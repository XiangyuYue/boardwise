"""652: a value row is the row that prints the **value**, and every row of a part.

Two holes from `outputs/hole638/TRIAGE.md`, both in
`engines/partvisibility.py`, and both measured on the page the host would print
rather than on the module's own ``ok``:

* **638A-01** — a duplicated designator: only the **first** component's ``Name``
  row was flipped, the second still printed, and `value_row_visible` read the
  first row and answered ``False``, so `cli._draw_apply_plan` §5c reported
  ``readBack=confirmed`` for a page that still paints a value.  The read-back gate
  was bypassed by a half-hidden page.
* **638A-02** — a ``Name`` row whose ``value`` is ``={Designator}`` is the
  *designator* row, but the selector only looked at ``key == "Name"``; it picked
  that row (the first of the part's two ``Name`` rows) and hid the designator off
  the page while the value stayed.

The counter-example is here as its own test: an ordinary ``Designator`` ATTR and
a ``={Value}``/``={Manufacturer Part}``/literal value row must keep being the
ones this module hides — the new predicate may not turn into "hide nothing" or
"hide everything".

Readings were taken before and after the fix with the same inputs; they are in
`evidence/652/REPORT.md` §2 and §3.
"""

from __future__ import annotations

import json

from boardwise.engines import partvisibility as pv


def _component(ticket: int, ident: str, part: str) -> str:
    body = json.dumps(
        {"partId": part, "x": 100, "y": 200}, separators=(",", ":"),
    ) + "|"
    head = json.dumps(
        {"type": "COMPONENT", "ticket": ticket, "id": ident},
        separators=(",", ":"),
    )
    return f"{head}||{body}"


def _attr(
    ticket: int, ident: str, value: str, key: str, parent: str,
    *, visible: bool | None = True, style: str = "tight",
) -> str:
    """One ATTR record in the host's key order; ``style`` chooses the spacing."""
    if style == "tight":
        flag = "null" if visible is None else ("true" if visible else "false")
        flag_text = f'"valueVisible":{flag}'
    else:
        flag = "null" if visible is None else ("true" if visible else "false")
        flag_text = f'"valueVisible" : {flag}'
    body = (
        '{"x":90,"y":-205,"value":"%s","keyVisible":null,%s,'
        '"key":"%s","parentId":"%s"}|' % (value, flag_text, key, parent)
    )
    head = json.dumps(
        {"type": "ATTR", "ticket": ticket, "id": ident}, separators=(",", ":"),
    )
    return f"{head}||{body}"


_DOCHEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"SCH_PAGE"}|'


def _page(*lines: str) -> str:
    return "\n".join((_DOCHEAD, *lines))


def _prints(source: str) -> list[tuple[str, str, str, object]]:
    """What the host paints: every ATTR record's (id, key, value, valueVisible).

    Parsed independently of the module under test, so a reader bug cannot make
    the expectation agree with itself.
    """
    rows = []
    for line in source.split("\n"):
        if "||" not in line or '"ATTR"' not in line:
            continue
        head, body = line.split("||", 1)
        rows.append((
            json.loads(head)["id"],
            json.loads(body.rstrip("|\r"))["key"],
            json.loads(body.rstrip("|\r"))["value"],
            json.loads(body.rstrip("|\r"))["valueVisible"],
        ))
    return rows


# --------------------------------------------------------- 638A-01: every row


def test_a_duplicated_designator_hides_every_row_and_the_read_back_says_so():
    """638A-01: two components share ``R1``; both value rows must go.

    Branch identity is pinned three ways: which records changed (``nv1`` **and**
    ``nv2``), which did not (both ``Designator`` rows), and what the read-back
    answers on a page where only the first row was hidden — the answer that used
    to be ``False`` and let the CLI call a half-hidden page ``confirmed``.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R1", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb"),
    )
    entries = pv._value_rows(source)["R1"]  # noqa: SLF001
    assert [entry[0] for entry in entries] == ["nv1", "nv2"], (
        "the document gives this designator two value rows and the reader has to "
        f"see both: {entries}"
    )
    # The single-row view keeps answering the first row — its shape is not what
    # changed; the write and the read-back are.
    assert pv.value_row_attributes(source)["R1"][0] == "nv1"

    out, hidden, missing = pv.hide_value_rows(source, ["R1"])
    assert hidden == ["R1"] and missing == []
    assert pv.value_row_visible(out, "R1") is False
    assert _prints(out) == [
        ("d1", "Designator", "R1", True),
        ("nv1", "Name", "={Value}", False),
        ("d2", "Designator", "R1", True),
        ("nv2", "Name", "={Value}", False),
    ], "both value rows left the page and neither designator row moved"
    assert len(out) == len(source) + 2, (
        "exactly one byte per flipped flag: `true` -> `false` twice"
    )

    half = source.replace(
        '"id":"nv1"}||{"x":90,"y":-205,"value":"={Value}",'
        '"keyVisible":null,"valueVisible":true',
        '"id":"nv1"}||{"x":90,"y":-205,"value":"={Value}",'
        '"keyVisible":null,"valueVisible":false',
    )
    assert half != source, "the fixture has to hide one row and leave the other"
    assert pv.value_row_visible(half, "R1") is True, (
        "638A-01's lie: one row is off and one still prints, so `False` here is "
        "the half-hidden page the CLI called confirmed"
    )


def test_hiding_the_same_designator_twice_in_one_call_changes_one_byte():
    """638A-05: a repeated designator used to be rewritten twice and grow a byte."""
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
    )
    once, hidden_once, _missing = pv.hide_value_rows(source, ["R1"])
    twice, hidden_twice, _missing = pv.hide_value_rows(source, ["R1", "R1"])
    assert hidden_twice == ["R1"] and hidden_once == ["R1"]
    assert twice == once, "the same record listed twice is still one edit"
    assert len(twice) == len(source) + 1


# --------------------------------------------- 638A-02: the designator's own row


def test_a_name_row_that_prints_the_designator_is_not_a_value_row():
    """638A-02: ``={Designator}`` stays printed; the ``={Value}`` row is the one hidden.

    Before the fix the selector took the **first** ``Name`` record (``nd1``, the
    designator's) and flipped it: the page lost ``R1`` and kept its value.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nd1", "={Designator}", "Name", "aaa"),
        _attr(5, "nv1", "={Value}", "Name", "aaa"),
    )
    entries = pv._value_rows(source)["R1"]  # noqa: SLF001
    assert [entry[0] for entry in entries] == ["nv1"], (
        "the designator-printing Name row is not a value row: "
        f"{entries}"
    )
    assert pv.value_row_attributes(source)["R1"][0] == "nv1"

    out, hidden, missing = pv.hide_value_rows(source, ["R1"])
    assert hidden == ["R1"] and missing == []
    assert _prints(out) == [
        ("d1", "Designator", "R1", True),
        ("nd1", "Name", "={Designator}", True),
        ("nv1", "Name", "={Value}", False),
    ], "the designator row is untouched and the value row is off"
    assert pv.value_row_visible(out, "R1") is False


def test_a_part_whose_only_name_row_prints_the_designator_has_no_value_row():
    """The same predicate's other half: no value row is reported as missing, not hidden.

    `cli._draw_apply_plan` refuses on a missing row before it writes, which is the
    honest answer — the document has no value row to hide, and hiding the
    designator instead is exactly 638A-02.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nd1", "={Designator}", "Name", "aaa"),
    )
    out, hidden, missing = pv.hide_value_rows(source, ["R1"])
    assert (hidden, missing) == ([], ["R1"])
    assert out == source, "not one byte may move for a row that is not a value row"
    assert pv.value_row_visible(source, "R1") is None
    assert _prints(out)[1][3] is True, "the designator is still printed"


# ------------------------------------------------- the counter-example (no drift)


def test_an_ordinary_value_row_is_still_the_one_that_is_hidden():
    """Counter-example: a plain part's value row is hidden exactly as before.

    Four shapes at once: the ordinary ``={Value}`` template, the
    ``={Manufacturer Part}`` template of the four devices whose drawn name is the
    part's own, a literal value (``TL431``), and a part with no ``Name`` row.  The
    designator records must keep printing, and the literal/template split must not
    matter — a value is a value.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "U5", "Designator", "bbb"),
        _attr(7, "nv2", "={Manufacturer Part}", "Name", "bbb"),
        _component(8, "ccc", "P1.3"),
        _attr(9, "d3", "U6", "Designator", "ccc"),
        _attr(10, "nv3", "TL431", "Name", "ccc"),
        _component(11, "ddd", "P1.4"),
        _attr(12, "d4", "C1", "Designator", "ddd"),
    )
    rows = pv.value_row_attributes(source)
    assert set(rows) == {"R1", "U5", "U6"}, (
        "C1 has no Name record and is kept out rather than guessed at: "
        f"{sorted(rows)}"
    )
    assert {designator: entry[0] for designator, entry in rows.items()} == {
        "R1": "nv1", "U5": "nv2", "U6": "nv3",
    }
    assert pv.value_row_visible(source, "C1") is None

    out, hidden, missing = pv.hide_value_rows(source, ["R1", "U5", "U6", "C1"])
    assert hidden == ["R1", "U5", "U6"] and missing == ["C1"]
    printed = {row[0]: row[3] for row in _prints(out)}
    assert printed["nv1"] is False and printed["nv2"] is False
    assert printed["nv3"] is False, "a literal value is a value row too"
    for designator_row in ("d1", "d2", "d3", "d4"):
        assert printed[designator_row] is True, (
            f"{designator_row}: S-21 hides a value, never a designator"
        )
    assert len(out) == len(source) + 3


# --------------------------------------------- 638A-06/07: the reader's own shape


def test_a_flag_written_with_spaces_reads_back_as_hidden():
    """638A-06: the write accepted ``"valueVisible" : true``; the read-back did not.

    A page the host re-serialised with a space around the colon is the same
    record, so the read-back has to answer for it instead of ``None`` (which the
    CLI refuses as unconfirmed).
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa", style="spaced",
              visible=True),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R2", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb", style="spaced",
              visible=False),
    )
    assert pv.value_row_visible(source, "R2") is False, (
        "a spaced flag is still a flag the host reads"
    )
    out, hidden, _missing = pv.hide_value_rows(source, ["R1", "R2"])
    assert hidden == ["R1", "R2"]
    assert pv.value_row_visible(out, "R1") is False
    assert pv.value_row_visible(out, "R2") is False


def test_a_crlf_document_is_parsed_and_every_flag_still_hides():
    """638A-07: a CRLF document used to fail every join and read as all-missing."""
    lf = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R2", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb"),
    )
    source = lf.replace("\n", "\r\n")
    assert pv.value_row_attributes(source), (
        "the join has to read a CRLF document, not report every row missing"
    )
    out, hidden, missing = pv.hide_value_rows(source, ["R1", "R2"])
    assert (hidden, missing) == (["R1", "R2"], [])
    assert pv.value_row_visible(out, "R1") is False
    assert out.count("\r\n") == source.count("\r\n"), (
        "the document's own line endings are not this module's to rewrite"
    )
    assert len(out) == len(source) + 2
