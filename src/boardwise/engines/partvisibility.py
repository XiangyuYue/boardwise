"""Hiding a placed part's **value row** (532) — what the host actually reads.

S-21's way out of a text collision is 「值应隐藏」, and until 532 that sentence
stopped at the plan: `islandlayout` left the row out of the plan's text list and
`drawapply` wrote no visibility at all, so the host painted it anyway. Measured on
a live landing (`evidence/531/report.md` §5.4): four values the plan had hidden,
**4/4 printed**, because a placed part's designator and value rows are the host's
own annotations — "C1 places no text primitive, so the drawn text is the host's".

Where the flag lives, measured on `test/P1` (`evidence/532/probes/10_hide_probe.py`,
the whole document source read and written back with one byte changed): a placed
part is a ``COMPONENT`` record, and the row the host prints for its **value** is
the ``ATTR`` record whose ``key`` is ``"Name"`` and whose ``parentId`` is that
component (``value: "={Value}"`` for most devices, ``"={Manufacturer Part}"`` for
the four whose drawn name is the device's own).  Its ``valueVisible`` is the flag:
set ``false`` and the row leaves the render — verified, 2 rows → 1, same page,
same instant, one flag changed.

The channel is ``sys.set_document_source``, and it is the *only* one this host
offers: `sch_PrimitiveComponent.modify` takes ``otherProperty`` (the BOM's string
map, where the design value lives) and nothing else, `sch.modify_primitive` is
pose-only by construction, and there is no connector action that addresses an
attribute record — this batch may not add one either, because the daemon's action
catalogue is a load-time constant and the connector already running in the editor
(0.5.18) is the one this repository can call.  So the write is the whole
document's source text, read back after the write, which is exactly the shape
`sys.set_document_source` states for itself.

Nothing here talks to the bridge: the two functions take the document source as a
string and return it changed (or a reason it could not be), so the parsing is
tested offline and the CLI does the I/O.
"""

from __future__ import annotations

import json
import re

__all__ = [
    "VALUE_ROW_KEY",
    "hide_value_rows",
    "value_row_attributes",
    "value_row_visible",
]

#: The attribute key whose record the host prints a placed part's **value row**
#: with.  Measured, not chosen: on `test/P1` the 19 parts' rows the render draws in
#: ``#0000FF`` are the ``Name`` records, and the designator rows (``#000080``) are
#: the ``Designator`` ones (`evidence/532/probes/12_pin_text.py` reads the fills).
VALUE_ROW_KEY = "Name"

#: The key and its spacing, **once** for both halves (638A-06).  The host prints
#: `"valueVisible":true` and also `"valueVisible" : true`; these are the same
#: record to it, so they have to be the same record to the writer and to the
#: read-back.  The tolerance used to be spelled twice — the writer took ``\s*``
#: and the reader only the tight form, so a page the host re-serialised with a
#: space read back as ``None`` and the CLI refused a page that was in fact hidden.
#: One constant: neither half can drift away from the other again.
_FLAG_PREFIX = r'"valueVisible"\s*:\s*'
_VISIBLE_TRUE = re.compile(_FLAG_PREFIX + r"true")
_VISIBLE_FALSE = re.compile(_FLAG_PREFIX + r"false")


def _payload(body: str) -> dict | None:
    """The record's JSON object, or ``None`` when this line carries none.

    The trailing ``|`` is the record terminator, and a ``\\r`` before the line
    break is the document's own line ending rather than a parse error: a CRLF
    document used to fail every join and read as "no value row at all" (638A-07).
    """
    try:
        parsed = json.loads(body.rstrip("|\r"))
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _prints_designator(payload: dict) -> bool:
    """Does this ``Name`` row print the **designator** rather than the value?

    A placed part's designator row is usually the ``Designator`` ATTR, but a row
    can also be a ``Name`` record whose ``value`` is ``={Designator}`` — the host
    prints that row from the designator, so hiding it takes the designator off
    the page, which S-21 never allows (638A-02 measured exactly that: the
    designator vanished and the value stayed printed).  A template that *mentions*
    the designator is read the same way: the row is printed from it, so it is not
    this module's to hide.
    """
    value = payload.get("value")
    if not isinstance(value, str):
        return False
    text = value.strip()
    return text.startswith("={") and text.endswith("}") and "Designator" in text


def _records(source: str) -> list[tuple[dict, str, int, int]]:
    """``(head, body, bodyStart, bodyEnd)`` for every record line of a document.

    The source is a line per record, ``<head>||<body>|``, which is the shape
    ``sys.get_document_source`` returns and the shape the ``.epro`` stream uses.
    A line that does not parse is skipped rather than fatal: this reader is looking
    for one attribute inside a file the host owns, and a record it cannot read is
    not evidence about the one it can.
    """
    out: list[tuple[dict, str, int, int]] = []
    position = 0
    for line in source.split("\n"):
        line_start = position
        position += len(line) + 1
        if "||" not in line:
            continue
        head, body = line.split("||", 1)
        try:
            out.append((
                json.loads(head), body,
                line_start + len(head) + 2, line_start + len(line),
            ))
        except ValueError:
            continue
    return out


def _value_rows(source: str) -> dict[str, list[tuple[str, int, int]]]:
    """``designator -> [every value-row entry]``, in document order.

    Two joins, both stated by the document itself: the ``Designator`` attribute
    names the part (its ``value``) and owns it (its ``parentId`` is the component
    record's id), and the ``Name`` attribute of that same component is the value
    row.  A ``Name`` row that prints the designator (``={Designator}``) is a
    *designator* row and is not returned (638A-02).

    A designator can own **several** rows — a duplicated designator across two
    components, or one part with two ``Name`` records — and every one of them is
    returned.  Hiding only the first is how 638A-01 got a page that still printed
    a value while the read-back answered "hidden".
    """
    records = _records(source)
    component_of: dict[str, str] = {}
    for head, body, _start, _end in records:
        if head.get("type") != "ATTR" or '"Designator"' not in body:
            continue
        payload = _payload(body)
        if payload is None or payload.get("key") != "Designator":
            continue
        parent = str(payload.get("parentId") or "")
        designator = str(payload.get("value") or "")
        if parent and designator:
            component_of[parent] = designator
    out: dict[str, list[tuple[str, int, int]]] = {}
    for head, body, start, end in records:
        if head.get("type") != "ATTR" or '"Name"' not in body:
            continue
        payload = _payload(body)
        if payload is None or payload.get("key") != VALUE_ROW_KEY:
            continue
        if _prints_designator(payload):
            continue
        designator = component_of.get(str(payload.get("parentId") or ""))
        if designator:
            out.setdefault(designator, []).append(
                (str(head.get("id") or ""), start, end)
            )
    return out


def value_row_attributes(source: str) -> dict[str, tuple[str, int, int]]:
    """``designator -> (attributeId, bodyStart, bodyEnd)`` for the value rows.

    The single-row view: the **first** value row of each designator, which is the
    shape this accessor has always had.  The write and the read-back below use
    :func:`_value_rows` and cover *every* row of the designator, so a duplicated
    designator is never half-hidden (638A-01).  A part with no value row is kept
    out rather than guessed at.
    """
    return {
        designator: entries[0]
        for designator, entries in _value_rows(source).items()
    }


def hide_value_rows(
    source: str, designators: list[str],
) -> tuple[str, list[str], list[str]]:
    """``source`` with those parts' value rows set ``valueVisible: false``.

    Returns ``(source, hidden, missing)``: the changed text, the designators whose
    row was actually flipped, and the ones the document does not carry a value row
    for.  A designator whose flag was **already** ``false`` is reported as hidden
    (the page is in the state the plan asks for) rather than as a change — this
    runs on a page this same run may have just drawn, and the substitution is
    idempotent by construction: it only ever writes ``false``.

    The edit is a byte-level substitution **inside one record**, and the record's
    own text is left alone otherwise: the host re-serialises the document it is
    given, so rewriting the JSON would be this module's formatting defending
    itself against a file it does not own.

    Every value row of a designator is flipped, and a designator named twice is
    processed once: hiding only the first row is a half-hidden page that reads
    back as hidden (638A-01), and rewriting the same record twice grows the
    document by a byte (638A-05).
    """
    rows = _value_rows(source)
    hidden: list[str] = []
    missing: list[str] = []
    edits: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for designator in designators:
        if designator in seen:
            continue
        seen.add(designator)
        entries = rows.get(designator)
        if not entries:
            missing.append(designator)
            continue
        for _attribute_id, start, end in entries:
            body = source[start:end]
            flipped = _VISIBLE_TRUE.sub('"valueVisible":false', body, count=1)
            if flipped != body:
                edits.append((start, end, flipped))
        hidden.append(designator)
    # Applied from the **end** of the document backwards, so an edit that changes
    # the text's length cannot move the offsets of the records still to come.
    out = source
    for start, end, flipped in sorted(edits, reverse=True):
        out = out[:start] + flipped + out[end:]
    return out, hidden, missing


def value_row_visible(source: str, designator: str) -> bool | None:
    """Is this part's value row printed on this document? ``None`` if unknowable.

    The read-back half of :func:`hide_value_rows`: the flag lives in the record the
    write addressed, so the caller reads **those records** rather than searching
    the document for the string. ``False`` is only answered when **every** value
    row the document gives this designator reads ``false`` — with a duplicated
    designator, a row still printing is a row the host paints (638A-01: the first
    row was false, the second still printed, and this answered ``False``).
    ``None`` means the document carries no value row for the designator at all —
    not "not printed", which would be the flattering way to read a missing record —
    or a row whose flag is absent/``null``.
    """
    entries = _value_rows(source).get(designator)
    if not entries:
        return None
    answers: list[bool | None] = []
    for _attribute_id, start, end in entries:
        body = source[start:end]
        if _VISIBLE_FALSE.search(body):
            answers.append(False)
        elif _VISIBLE_TRUE.search(body):
            answers.append(True)
        else:
            answers.append(None)
    if any(answer is True for answer in answers):
        return True
    if all(answer is False for answer in answers):
        return False
    return None
