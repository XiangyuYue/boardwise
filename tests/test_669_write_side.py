"""669: the **write** half of the value-row flag, and an input that repeats.

The three low holes left in `outputs/hole646/INVENTORY.md` §2.1's `638A-01…08`
row — 638A-05, 638A-06, 638A-07 — live in `engines/partvisibility.py`.  This file
pins them from the write side, in **bytes**, not in truthiness:

* **638A-05** — `['R1', 'R1']` in one call used to rewrite the same record twice
  and grow the document by one byte per repetition (`outputs/hole646/a/STATUS.md`
  measured `len delta=+2`).  Two independent pins: one call that repeats a
  designator, and one document written twice.
* **638A-06** — a hand-written `"valueVisible" : false` (spaces around the colon)
  read back as ``None``, because the writer took ``\\s*`` and the reader only the
  tight form; a ``None`` read-back is what the CLI refuses as unconfirmed.
* **638A-07** — a CRLF document failed every join and read as "no value row".

**Premise, measured before a test was written**: at HEAD `1ddd055` all three
already read green.  `7b7e043` (the 652 commit) rewrote this module and carried
the dedupe (`+ seen: set[str] = set()`), the shared ``\\s*`` tolerance
(`+ _VISIBLE_TRUE = re.compile(r'"valueVisible"\\s*:\\s*true')`) and the ``\\r``
rstrip (`+ parsed = json.loads(body.rstrip("|\\r"))`) with it — `git show 7b7e043`
is the evidence.  So this batch changes one structural thing (the tolerance is
now **one** constant instead of two spellings) and these tests exist to make the
three answers *pinned* rather than incidentally green.
"""

from __future__ import annotations

import json

from boardwise.engines import partvisibility as pv

# The exact byte cost of each flip, computed from the two texts rather than
# assumed: `true` -> `false` is one byte longer, and normalising a hand-written
# `"valueVisible" : true` (a space on each side of the colon) into the tight
# `"valueVisible":false` is one byte shorter.
FLIP = len('"valueVisible":false') - len('"valueVisible":true')
SPACED_FLIP = len('"valueVisible":false') - len('"valueVisible" : true')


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
    *, flag: str = '"valueVisible":true',
) -> str:
    """One ATTR record in the host's key order; ``flag`` spells the record's own
    ``valueVisible`` field, so a hand-written page can be built verbatim."""
    body = (
        '{"x":90,"y":-205,"value":"%s","keyVisible":null,%s,'
        '"key":"%s","parentId":"%s"}|' % (value, flag, key, parent)
    )
    head = json.dumps(
        {"type": "ATTR", "ticket": ticket, "id": ident}, separators=(",", ":"),
    )
    return f"{head}||{body}"


_DOCHEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"SCH_PAGE"}|'


def _page(*lines: str) -> str:
    return "\n".join((_DOCHEAD, *lines))


def _printed(source: str) -> list[tuple[str, str, str, object]]:
    """What the host paints: ``(id, key, value, valueVisible)`` per ATTR record.

    Parsed with :mod:`json` alone — not through the module under test — so a
    reader bug cannot make the expectation agree with itself.
    """
    rows = []
    for line in source.split("\n"):
        if "||" not in line or '"ATTR"' not in line:
            continue
        head, body = line.split("||", 1)
        payload = json.loads(body.rstrip("|\r"))
        rows.append((json.loads(head)["id"], payload["key"],
                     payload["value"], payload["valueVisible"]))
    return rows


def _one_row_part() -> str:
    """R1 and R2, one ``Name`` row each, both flags tight and true."""
    return _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R2", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb"),
    )


# ------------------------------------- 638A-05: a designator named more than once


def test_a_repeated_designator_in_one_call_is_one_write():
    """638A-05: `['R1', 'R1']` must equal `['R1']`, byte for byte.

    Before the fix the second entry rewrote the record a second time: the
    document grew by one byte per repetition and the record text was no longer
    the host's.  Here the delta is exactly one flag — ``FLIP == 1`` — and R2,
    which was never asked about, does not move.
    """
    assert FLIP == 1 and SPACED_FLIP == -1, "the two costs the pins are written on"
    source = _one_row_part()
    once, hidden_once, missing_once = pv.hide_value_rows(source, ["R1"])
    twice, hidden_twice, missing_twice = pv.hide_value_rows(source, ["R1", "R1"])
    assert (hidden_once, missing_once) == (["R1"], [])
    assert hidden_twice == ["R1"], (
        "a repeated designator is answered once, not once per repetition"
    )
    assert missing_twice == []
    assert twice == once, "the same record listed twice is still one edit"
    assert len(twice) - len(source) == FLIP, (
        f"one R1 is one byte: {len(twice) - len(source):+d}"
    )
    printed = {row[0]: row for row in _printed(twice)}
    assert printed["nv1"][3] is False, "R1's value row is the one hidden"
    assert printed["nv2"][3] is True, "R2 was not in the call and may not move"
    assert printed["d1"][3] is True and printed["d2"][3] is True
    assert twice.count('"valueVisible":false') == 1, (
        "exactly one record carries the flipped flag"
    )


def test_a_repeated_designator_with_two_rows_writes_each_row_once():
    """The same call where the document gives R1 **two** value rows.

    A designator can own two rows (two components, or two ``Name`` records); the
    repetition in the list may flip each row once, never twice, so the delta is
    two flags and the document gains no fragment, no extra ``|`` and no second
    ``false`` inside one record.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa"),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R1", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb"),
    )
    out, hidden, missing = pv.hide_value_rows(source, ["R1", "R1"])
    assert (hidden, missing) == (["R1"], [])
    assert len(out) - len(source) == 2 * FLIP, (
        f"two rows, one flip each: {len(out) - len(source):+d}"
    )
    printed = {row[0]: row for row in _printed(out)}
    assert printed["nv1"][3] is False and printed["nv2"][3] is False
    assert printed["d1"][3] is True and printed["d2"][3] is True
    assert out.count('"valueVisible":false') == 2
    assert out.count('"valueVisible":true') == source.count('"valueVisible":true') - 2
    assert out.count("|") == source.count("|"), "no record gained a terminator"
    assert out.count("||") == source.count("||")


def test_writing_the_same_document_twice_is_a_no_op():
    """The second write over an already-hidden page must not move one byte.

    The page a run just drew is this run's own output, so `hide_value_rows` is
    called on a document that already answers ``false``; the write only ever
    writes ``false``, and this pins that as bytes rather than as a comment.
    """
    source = _one_row_part()
    first, hidden_first, _ = pv.hide_value_rows(source, ["R1"])
    assert len(first) - len(source) == FLIP
    second, hidden_second, missing_second = pv.hide_value_rows(first, ["R1", "R1"])
    assert (hidden_second, missing_second) == (["R1"], []), (
        "a designator already in the asked-for state is still reported hidden"
    )
    assert second == first, "the second write has to be byte-identical"
    assert len(second) - len(first) == 0, (
        f"the second write may not grow the document: {len(second) - len(first):+d}"
    )
    assert pv.value_row_visible(second, "R1") is False
    assert second.count('"valueVisible":false') == 1
    assert second.count('"valueVisible":true') == source.count('"valueVisible":true') - 1, (
        "exactly one row left the printed set: R1's value row"
    )


# ------------------------------- 638A-06: the write and the read share one tolerance


def test_a_hand_written_spaced_false_reads_back_as_false_not_none():
    """638A-06: `"valueVisible" : false` is the same record as the tight form.

    ``None`` here is not a safe non-answer: the CLI refuses it as unconfirmed, so
    a page that *is* hidden would fail its own gate.  The write half already took
    ``\\s*``; the read half has to take it through the same constant.
    """
    source = _page(
        _component(2, "aaa", "P1.1"),
        _attr(3, "d1", "R1", "Designator", "aaa"),
        _attr(4, "nv1", "={Value}", "Name", "aaa",
              flag='"valueVisible" : true'),
        _component(5, "bbb", "P1.2"),
        _attr(6, "d2", "R2", "Designator", "bbb"),
        _attr(7, "nv2", "={Value}", "Name", "bbb",
              flag='"valueVisible" : false'),
    )
    assert pv.value_row_visible(source, "R2") is False, (
        "a spaced false is a hidden row, not an unreadable one"
    )
    assert pv.value_row_visible(source, "R2") is not None
    assert pv.value_row_visible(source, "R1") is True

    out, hidden, missing = pv.hide_value_rows(source, ["R1"])
    assert (hidden, missing) == (["R1"], [])
    assert pv.value_row_visible(out, "R1") is False
    assert pv.value_row_visible(out, "R1") is not None
    assert len(out) - len(source) == SPACED_FLIP, (
        "the spaced true is normalised into the tight false: one byte shorter"
    )
    assert '"valueVisible" : true' not in out, "the row was really rewritten"
    assert out.count('"valueVisible":false') == 1
    assert out.count('"valueVisible" : false') == 1, (
        "R2's own hand-written row is not this call's to reformat"
    )


def test_the_writer_and_the_reader_do_not_spell_the_tolerance_separately():
    """One flag prefix, so the two halves cannot drift apart again.

    The pattern text is the shared constant plus the word; if a later change
    respells one half tight (or wide), it fails here and in the spaced test above
    rather than on a live page.
    """
    assert pv._VISIBLE_TRUE.pattern == pv._FLAG_PREFIX + "true"  # noqa: SLF001
    assert pv._VISIBLE_FALSE.pattern == pv._FLAG_PREFIX + "false"  # noqa: SLF001
    assert r"\s*" in pv._FLAG_PREFIX  # noqa: SLF001


# ----------------------------------------------- 638A-07: the CRLF document


def test_a_crlf_document_reads_and_writes_and_keeps_its_line_endings():
    """638A-07: a CRLF page used to answer "no value row for anything".

    Both halves must live on such a document, the write must flip one byte per
    flag, and the document's own line endings are not this module's to rewrite.
    """
    lf = _one_row_part()
    source = lf.replace("\n", "\r\n")
    assert sorted(pv.value_row_attributes(source)) == ["R1", "R2"], (
        "the join has to read a CRLF document, not report every row missing"
    )
    out, hidden, missing = pv.hide_value_rows(source, ["R1", "R2"])
    assert (hidden, missing) == (["R1", "R2"], [])
    assert len(out) - len(source) == 2 * FLIP
    assert out.count("\r\n") == source.count("\r\n")
    assert out.count("\n") == source.count("\n"), "no line ending was rewritten"
    assert "\r\r" not in out
    for designator in ("R1", "R2"):
        assert pv.value_row_visible(out, designator) is False
    # Reversed and repeated order meets the same bytes: the edits are applied
    # from the end of the document, so no edit moves another record's offsets.
    reordered, _, _ = pv.hide_value_rows(source, ["R2", "R1", "R2"])
    assert reordered == out
