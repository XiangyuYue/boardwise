"""709C: a standalone ``.esch2`` page is a **general CLI input**.

709B taught the public seam (:func:`boardwise.parsers.epru_stream.load_epru_text`)
to read one saved schematic page, and both consumers that matter —
``collect_symbol_details`` / ``build_schematic_model`` — already read it. The
gap this batch closes is dispatch: ``cli._load_model`` answered every
``.esch2`` with ``unsupported input type``, so ``boardwise review page.esch2``
never reached the parser that had learned the container.

These tests pin the public contract from the outside, on **synthetic pages
only** (no fixture, no ``D:`` reference bundle, no editor):

* the suffix is advertised, and says what it is;
* ``_load_model(view="schematic")`` returns the page's parts/pins/NC with
  ``board is None``, through the existing ``build_project_model`` (the caller's
  ``parse_stats`` is filled by that same parse — task 020's contract);
* ``view="pcb"`` is a **named refusal**: a lone page has no PCB document, and
  an empty board model would read as "a clean board" (SKILL pit 14);
* ``review`` and ``compare`` reach the page end to end, and the unknown-suffix
  refusal still answers 2 (its supported list now names ``.esch2`` — the one
  intended change).

The page itself is 709B's own synthetic one, reused rather than re-spelled so
the NC shape (``NO_CONNECT`` parented on the PIN row's own id, not
``e<zIndex>``) is the same page 709B measured.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.geometry import ParseStats

#: 709B's page builder — the same synthetic page (SYMBOL with PIN ids that are
#: not ``e<zIndex>``, one placement, one no-connect pin). Loaded by path so the
#: helper works both under pytest and from a plain interpreter.
_HELPER = Path(__file__).with_name("test_709b_standalone_esch2.py")
_spec = importlib.util.spec_from_file_location("_test_709b_page_helpers", _HELPER)
assert _spec is not None and _spec.loader is not None, _HELPER
_helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_helpers)
_write_page = _helpers._write_page
PIN_NAMES = _helpers.PIN_NAMES


# --------------------------------------------------------------------------
# 1. the advertised surface
# --------------------------------------------------------------------------


def test_the_suffix_is_advertised_as_a_standalone_eprj3_page():
    assert ".esch2" in cli.SUPPORTED_SUFFIXES
    description = cli.SUPPORTED_SUFFIXES[".esch2"]
    assert "eprj3" in description and "schematic" in description
    assert "PCB" in description, "the container's limitation has to be stated"


# --------------------------------------------------------------------------
# 2. `_load_model`: the schematic reading, and the named pcb refusal
# --------------------------------------------------------------------------


def test_load_model_reads_the_page_as_one_implicit_board(tmp_path):
    page = _write_page(tmp_path / "P1.esch2")
    stats = ParseStats()

    model, board = cli._load_model(page, view="schematic", parse_stats=stats)

    assert board is None, "a schematic page carries no board geometry"
    assert sorted(model.components) == ["U1"]
    assert sorted(model.nets) == ["NET1"]
    pins = model.components["U1"].pins
    assert [(pin.number, pin.name) for pin in pins] == [
        ("1", PIN_NAMES["1"]), ("2", PIN_NAMES["2"])]
    by_number = {pin.number: pin for pin in pins}
    assert by_number["1"].net == "NET1"
    assert by_number["2"].net is None, "the page's NO_CONNECT pin stays open"
    # `parse_stats` is the caller's own object and this parse filled it — the
    # same object `review` hands to its drop counters (task 020 §WI-1).
    assert stats.source == str(page)
    assert stats.total_records > 0


def test_load_model_refuses_the_pcb_view_by_name(tmp_path):
    page = _write_page(tmp_path / "P1.esch2")

    with pytest.raises(ValueError) as caught:
        cli._load_model(page, view="pcb")

    message = str(caught.value)
    # A named refusal, not a model: no empty board model (which reads as "a
    # clean board") and no silent fall-back to the schematic view.
    assert "`.esch2`" in message
    assert "--view pcb" in message
    assert "没有 PCB" in message


# --------------------------------------------------------------------------
# 3. `review`: exit code from findings, report written, part count on stdout
# --------------------------------------------------------------------------


def test_review_reads_the_page_end_to_end(tmp_path, capsys):
    page = _write_page(tmp_path / "P1.esch2")
    report = tmp_path / "review.json"

    code = cli.main(["review", str(page), "--json", str(report)])
    out = capsys.readouterr().out

    assert code in (0, 1), out
    assert report.is_file(), "`--json` must write the report for this input"
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert set(payload["summary"]) == {"ERROR", "WARN", "INFO"}
    assert isinstance(payload["findings"], list)
    # The exit-code contract (005/017): 1 exactly when the walk found an ERROR.
    assert code == (1 if payload["summary"]["ERROR"] else 0)
    # The console line reports the model this page really built, not 0/0.
    assert "(1 components, 1 nets)" in out


def test_review_refuses_the_pcb_view_with_exit_2(tmp_path, capsys):
    page = _write_page(tmp_path / "P1.esch2")

    code = cli.main(["review", str(page), "--view", "pcb"])
    err = capsys.readouterr().err

    assert code == 2, err
    assert "`.esch2`" in err
    assert "--view pcb" in err


# --------------------------------------------------------------------------
# 4. `compare`: the page is naturally both golden and candidate
# --------------------------------------------------------------------------


def test_compare_accepts_the_page_as_both_sides(tmp_path, capsys):
    page = _write_page(tmp_path / "P1.esch2")

    code = cli.main(["compare", str(page), "--golden", str(page)])
    out = capsys.readouterr().out

    assert code == 0, out
    assert "no differences" in out


# --------------------------------------------------------------------------
# 5. the old refusal still answers 2 — with `.esch2` now in its list
# --------------------------------------------------------------------------


def test_unknown_suffix_still_exits_2_and_lists_the_new_suffix(tmp_path, capsys):
    target = tmp_path / "board.brd"
    target.write_text("not a reviewable input", encoding="utf-8")

    code = cli.main(["review", str(target)])
    err = capsys.readouterr().err

    assert code == 2
    assert "unsupported input type .brd" in err
    assert ".esch2" in err
