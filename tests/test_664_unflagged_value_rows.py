"""664: a value row that carries **no** `valueVisible` field gets a verdict of its own.

Where this comes from — `outputs/hole638/TRIAGE.md` **638A-04** (judged 「低」:
"靠 `cli.py` 才拦住"), and `outputs/hole646/INVENTORY.md` §2.3, which re-read it
as a missing *word* rather than a missing guard:

* `engines/partvisibility.hide_value_rows` appends every designator it was asked
  about to ``hidden``, unconditionally — the record's bytes only move when the row
  says ``"valueVisible": true``.  A row whose flag is absent (or ``null``) is
  therefore reported as *hidden* while the document is byte-identical, and
  `value_row_visible` answers ``None`` for it, because there is no flag to read.
* `cli.py` §5c had two sentences and both of them were about a **write**: the
  pre-write branch said ``unconfirmed`` ("the document neither changes nor reads
  back as false") and the post-write branch said ``stillVisible``/``unreadable``.
  Neither says the thing that is true of a row with no flag at all: *this row has
  no flag, so whether the host prints it is not something this tool proves.*
  A reader of `report.json` could not tell "the flag is missing" from "the write
  failed", and both were named after a write that never happened.

So the fourth verdict is `value_visibility_unflagged`, carried in
``payload["reason"]``, in ``write.hiddenValues.readBack == "unflagged"`` and in
``write.hiddenValues.unflagged`` — and it is never ``confirmed``, never
``already``, and never a pass.  The existing three states keep their names and
their meanings exactly (``null`` stays ``unconfirmed`` — `test_054` pins that at
line 1700 and this batch may not restate it): the flag row that *has* the field
but states nothing is a write this tool could not confirm; the row that has no
field is a question this tool cannot even ask.

Readings (before/after, the mutation and the regression counts) are in
`evidence/664/REPORT.md`.
"""

from __future__ import annotations

import json

import test_054_draw_cli as m054  # the fake editor and the plan fixture, reused

from boardwise.engines import partvisibility as pv


# --------------------------------------------------------------- the premise


def test_the_engine_reports_a_row_it_could_not_ask_as_hidden():
    """638A-04, at the module: `hidden` is a report of *asking*, not of *writing*.

    This is the state the fix has to answer for, so it is pinned rather than
    assumed: the document is byte-identical after the call, `hidden` still names
    the designator, and the read-back answers ``None`` — "there is no flag here to
    read".  The CLI cannot turn that ``None`` into "hidden" (a pass) or into
    "still printed" (a claim about the host); it needs a third word.
    """
    source = m054._document_source({"R1": ""})
    rewritten, hidden, missing = pv.hide_value_rows(source, ["R1"])
    assert hidden == ["R1"] and missing == [], (hidden, missing)
    assert rewritten == source, "no `true` existed, so no byte may have moved"
    assert pv.value_row_visible(source, "R1") is None
    assert pv.value_row_visible(source, "R1") is not False, (
        "a row nobody could ask must never read back as the hidden state"
    )


def test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible(
    monkeypatch, tmp_path, capsys,
):
    """§5c, `rewritten == source`: the fourth verdict, not `unconfirmed`.

    ``R1``'s value row has no `valueVisible` key at all, so `hide_value_rows`
    flips nothing and the document is the one it was.  The honest sentence is
    "this row has no flag; whether the host prints it is not proven here" — a
    named result of its own, in `--json` and in the printed text.
    """
    plan_path, plan = m054._plan_hiding(tmp_path, "R1")
    editor = m054._FakeEditor(
        exists=False, netlists=[{"components": {}}, m054._live_netlist_for(plan)],
        document_source=m054._document_source({"R1": "", "R2": "true"}),
    )
    code, payload, printed = m054._apply(monkeypatch, tmp_path, plan_path, editor, capsys)

    assert code == 3, printed
    assert payload["reason"] == "value_visibility_unflagged", payload.get("reason")
    hidden = payload["write"]["hiddenValues"]
    assert hidden["unflagged"] == ["R1"], hidden
    assert hidden["readBack"] == "unflagged", hidden
    assert hidden.get("confirmed", []) == [], (
        "a row with no flag is never confirmed hidden"
    )
    assert hidden["readBack"] not in ("confirmed", "already"), (
        "and it is not the already-hidden pass either — no byte moved"
    )
    assert "sys.set_document_source" not in editor.calls, (
        "there was no `true` to flip; a write would have been a no-op dressed up "
        "as one"
    )
    # the printed text and the report say the same thing
    assert "value_visibility_unflagged" in printed
    assert any("no `valueVisible` field" in note for note in payload["notes"]), (
        "the English sentence has to name the missing field, not a failed write"
    )
    assert any("没有 `valueVisible` 这个字段" in note for note in payload["notes"]), (
        "and so does the Chinese one"
    )
    assert all(note in printed for note in payload["notes"]), (
        "`draw apply` prints every note it writes into report.json"
    )
    m054._nothing_was_drawn(editor, payload)


# ------------------------------------------------------------- the controls


def test_a_row_that_already_reads_false_is_still_confirmed(monkeypatch, tmp_path, capsys):
    """The counter-example: a flag that says ``false`` is the state the plan wants.

    Without this, "unflagged" could silently swallow the real pass — a page whose
    row is already hidden is `confirmed`, and the run lands the drawing.
    """
    plan_path, plan = m054._plan_hiding(tmp_path, "R1")
    editor = m054._FakeEditor(
        exists=False, netlists=[{"components": {}}, m054._live_netlist_for(plan)],
        document_source=m054._document_source({"R1": "false", "R2": "true"}),
    )
    code, payload, printed = m054._apply(monkeypatch, tmp_path, plan_path, editor, capsys)

    assert code == 0, printed
    hidden = payload["write"]["hiddenValues"]
    assert hidden["readBack"] == "already", hidden
    assert hidden["confirmed"] == ["R1"], hidden
    assert hidden.get("unflagged", []) == []
    assert payload["reason"] != "value_visibility_unflagged"


def test_a_flag_that_is_true_and_did_not_land_keeps_its_own_name(
    monkeypatch, tmp_path, capsys,
):
    """The other counter-example: a write that did not take is not an absent flag.

    ``R1`` says ``true``, the host accepts `sys.set_document_source` and stores
    nothing, so the row is still printed — that is a *refuted write*
    (`value_visibility_still_visible`, `stillVisible == ["R1"]`), and re-labelling
    it "unflagged" would be exactly the conflation this batch removes.
    """
    plan_path, plan = m054._plan_hiding(tmp_path, "R1")
    editor = m054._FakeEditor(
        exists=False, netlists=[{"components": {}}, m054._live_netlist_for(plan)],
        document_source=m054._document_source({"R1": "true", "R2": "true"}),
        source_write_lands=False,   # the host accepts the call and stores nothing
    )
    code, payload, printed = m054._apply(monkeypatch, tmp_path, plan_path, editor, capsys)

    assert code == 3, printed
    assert payload["reason"] == "value_visibility_still_visible", payload.get("reason")
    hidden = payload["write"]["hiddenValues"]
    assert hidden["stillVisible"] == ["R1"], hidden
    assert hidden.get("confirmed", []) == []
    assert hidden.get("unflagged", []) == [], (
        "a flag that reads `true` was asked; it just was not written"
    )


# ------------------------------------------------------------ the mixed part


def _two_row_document(first: str, second: str) -> str:
    """One part, **two** `Name` value rows — ``first``/``second`` state the flags.

    ``""`` is "this row carries no `valueVisible` key"; anything else is spliced
    in verbatim (``true`` / ``false`` / ``null``).  `_document_source` above can
    only build one row per designator.
    """
    component = "comp-0"
    lines = [
        json.dumps({"type": "DOCHEAD", "id": "", "ticket": 1})
        + "||" + json.dumps({"docType": "SCH_PAGE", "uuid": "page-1"}) + "|",
        json.dumps({"type": "COMPONENT", "id": component, "ticket": 1})
        + "||" + json.dumps({"x": 0, "y": 0, "parentId": ""}) + "|",
        json.dumps({"type": "ATTR", "id": "a0d", "ticket": 1})
        + "||" + json.dumps({"key": "Designator", "value": "R1",
                             "parentId": component}) + "|",
    ]
    for ident, flag in (("a0n1", first), ("a0n2", second)):
        body = '{"key":"Name","value":"={Value}","parentId":"%s"%s}' % (
            component, f',"valueVisible":{flag}' if flag else "",
        )
        lines.append(
            json.dumps({"type": "ATTR", "id": ident, "ticket": 1}) + "||" + body + "|"
        )
    return "\n".join(lines)


def test_one_flagged_row_and_one_unflagged_row_fall_to_the_unflagged_verdict(
    monkeypatch, tmp_path, capsys,
):
    """The mixed part: the rewrite **did** hide one row, the other cannot be asked.

    ``value_row_visible`` answers ``None`` here (one row reads ``false``, the
    other has no flag — and it only answers ``false`` when every row does), so the
    post-write branch's two words both misdescribe it: ``stillVisible`` is a claim
    that the host paints a row nobody read as ``true``, and ``unreadable`` is a
    claim that the read failed when it in fact read one row and the other has
    nothing to read.  The most honest word is the fourth one — the part has a row
    this tool cannot prove anything about, so no pass is stated for the part.
    """
    plan_path, plan = m054._plan_hiding(tmp_path, "R1")
    editor = m054._FakeEditor(
        exists=False, netlists=[{"components": {}}, m054._live_netlist_for(plan)],
        document_source=_two_row_document("true", ""),
    )
    code, payload, printed = m054._apply(monkeypatch, tmp_path, plan_path, editor, capsys)

    assert code == 3, printed
    assert payload["reason"] == "value_visibility_unflagged", payload.get("reason")
    hidden = payload["write"]["hiddenValues"]
    assert hidden["unflagged"] == ["R1"], hidden
    assert hidden["readBack"] == "unflagged", hidden
    assert hidden.get("confirmed", []) == [], (
        "one row was flipped; the part is still not confirmed hidden"
    )
    assert hidden.get("stillVisible", []) == [], (
        "the unflagged row was never read as `true`, so it is not `stillVisible`"
    )
    assert hidden.get("unreadable", []) == [], (
        "the read-back did happen; one row simply has no flag to read"
    )
    assert "sys.set_document_source" in editor.calls, (
        "the flagged row still had a `true` to flip — the write is attempted"
    )
    assert "value_visibility_unflagged" in printed
