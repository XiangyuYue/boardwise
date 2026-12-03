"""700Q — the official entry contract for a **single-group** archipelago.

The public contract this file pins down (700Q, decided 2026-12-02):

* A presentation whose islands are an archipelago (536 reading: any island states
  ``group`` / ``owner`` / ``kind`` / ``side``) but which has **exactly one
  module**, **no module-level ``flow``** and **no page lock** is consumed by the
  existing ``drawcompiler`` single-group island path.  The module's own
  ``grammarRef`` no longer counts as a "page statement" for that one shape: it
  is a property of the group's drawing, not a request for a page of several
  groups, so ``pagecompiler.wants_page`` stays ``False`` and ``draw compile`` /
  ``draw plan`` never enter the ordinary page compiler.
* Every other shape keeps its old answer.  Two or more modules, a module-level
  ``flow``, or a page-scope ``userLock`` still make ``wants_page`` ``True``, so
  the ordinary page compiler is asked and refuses an archipelago **by name**
  (``[presentation-poor] islands: ...``).  Those statements are page-level
  constraints; routing them to a single drawing would silently drop them.
* A presentation that is **not** an archipelago is completely unchanged: a
  module that states its own ``grammarRef`` is still a page.
* :func:`pagecompiler.compile_page` still refuses an archipelago when it is
  called directly (tests/test_536_archipelago_schema.py owns that assertion; it
  is not duplicated here).

Point 5 of the batch is a real-command run: the original 700N synthetic input
must reach the island path on **both** CLI consumers and come back with the same
honest layout refusal (``layout-unsat``, S-11 2 crossings / 39 segments = 5.13%)
instead of the entry refusal.  The later statement-gap batch removed the S-21
half of that refusal, so the assertions pin S-11 and check S-21 is gone.  Zero
candidates, no plan file — the entry contract is what this batch fixes, not the
geometry.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.presentationspec import FlowEdge, PresentationSpec
from boardwise.engines import pagecompiler

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_700N = ROOT / "evidence" / "700n"
SYNTHETIC_PRESENTATION = EVIDENCE_700N / "synthetic.presentation.json"
SYNTHETIC_CIRCUIT = EVIDENCE_700N / "synthetic.circuit.json"
SYNTHETIC_PROFILES = EVIDENCE_700N / "synthetic.profiles.json"

PAGE_BOX = "0,0,1170,825"


def _synthetic_payload() -> dict:
    """The original 700N document, read, never written back."""
    return json.loads(SYNTHETIC_PRESENTATION.read_text(encoding="utf-8"))


def _namespace(presentation: Path) -> argparse.Namespace:
    return argparse.Namespace(presentation=str(presentation))


# ------------------------------------------------- the one new dispatch clause


def test_the_original_synthetic_is_a_single_group_archipelago_off_the_page_path():
    """700N's own input: archipelago, one module, five islands, no page asked for.

    This is the batch's causal assertion: on the baseline ``wants_page`` returns
    ``True`` here only because ``modules[0].grammarRef == "flyback"``, and the
    ordinary page compiler then refuses the archipelago — 0 page candidates.
    """
    spec = PresentationSpec.load(SYNTHETIC_PRESENTATION)
    assert spec.is_archipelago, "700N states group/owner/kind/side on its islands"
    assert len(spec.modules) == 1, "one group, the single-group island path's shape"
    assert len(spec.islands or ()) == 5, "five islands inside that one group"
    assert spec.modules[0].grammar_ref == "flyback", (
        "the module states its own grammar — the trigger this batch must not let "
        "override the single-group island path"
    )
    assert not spec.flow and not spec.page_locks()
    assert pagecompiler.wants_page(spec) is False, (
        "a single-group archipelago with no page-level constraint is a drawing "
        "the existing island compiler draws, not a page"
    )
    assert cli._draw_is_page(_namespace(SYNTHETIC_PRESENTATION)) is False, (
        "both CLI consumers read this predicate; it must answer False too"
    )


def test_the_single_group_exception_does_not_swallow_a_flow():
    """``flow`` is a page-level statement even when only one module is present.

    A *document* can only state a flow between two declared modules, so this is
    built in memory: the point is that the predicate itself must never let the
    single-group exception outrank a flow that is there.
    """
    spec = PresentationSpec.load(SYNTHETIC_PRESENTATION)
    flow_spec = PresentationSpec(
        modules=list(spec.modules),
        islands=list(spec.islands or ()),
        flow=[FlowEdge(from_module="flyback", to_module="flyback")],
    )
    assert flow_spec.is_archipelago and len(flow_spec.modules) == 1
    assert pagecompiler.wants_page(flow_spec) is True, (
        "the exception is 'no flow', not 'one module wins'"
    )


def test_the_single_group_exception_does_not_swallow_a_page_lock():
    """A page-scope lock is measured on a sheet, so it is never a drawing."""
    payload = _synthetic_payload()
    payload["userLocks"] = [
        {"partId": "R5", "x": 100, "y": 100, "scope": "page"},
    ]
    spec = PresentationSpec.from_dict(payload)
    assert spec.is_archipelago and len(spec.modules) == 1
    assert spec.page_locks(), "the lock was read as a page lock"
    assert pagecompiler.wants_page(spec) is True


def test_two_groups_are_still_a_page():
    """Multi-group is out of this batch: it keeps the ordinary page compiler."""
    spec = PresentationSpec.from_dict({
        "modules": [
            {"id": "a", "parts": ["R1", "R2"], "role": "divider",
             "core": "R1", "grammarRef": "voltage-divider"},
            {"id": "b", "parts": ["C1", "C2"], "role": "filter", "core": "C1"},
        ],
        "islands": [
            {"id": "ia", "parts": ["R1", "R2"], "group": "a", "owner": "R1",
             "kind": "core"},
            {"id": "ib", "parts": ["C1", "C2"], "group": "b", "owner": "C1",
             "kind": "core"},
        ],
    })
    assert spec.is_archipelago
    assert len(spec.modules) == 2
    assert not spec.flow and not spec.page_locks()
    assert pagecompiler.wants_page(spec) is True


def test_a_non_archipelago_module_grammar_is_still_a_page():
    """The old trigger is untouched outside the archipelago reading (057)."""
    plain = PresentationSpec.from_dict({
        "modules": [{"id": "d", "parts": ["R1", "R2"], "role": "divider",
                     "grammarRef": "voltage-divider"}],
    })
    assert not plain.is_archipelago
    assert pagecompiler.wants_page(plain) is True


def test_a_plain_single_module_document_is_still_one_drawing():
    """The 054/057 baseline this predicate's exception must not widen."""
    plain = PresentationSpec.from_dict({
        "modules": [{"id": "d", "parts": ["R1", "R2"], "role": "divider"}],
    })
    assert not plain.is_archipelago
    assert pagecompiler.wants_page(plain) is False


# ------------------------------------------------------ the two CLI consumers


def _run_compile(tmp_path: Path, capsys) -> tuple[int, str]:
    out = tmp_path / "compile"
    out.mkdir()
    report = out / "result.json"
    code = cli.main([
        "draw", "compile",
        "--circuit", str(SYNTHETIC_CIRCUIT),
        "--presentation", str(SYNTHETIC_PRESENTATION),
        "--profiles", str(SYNTHETIC_PROFILES),
        "--out", str(out),
        "--json", str(report),
        "--page-box", PAGE_BOX,
    ])
    printed = capsys.readouterr()
    return code, printed.out + printed.err


def test_draw_compile_sends_the_original_single_group_input_to_the_island_path(
    tmp_path, capsys,
):
    """No entry refusal any more — the honest layout refusal, on the same input."""
    out = tmp_path / "compile"
    code, printed = _run_compile(tmp_path, capsys)
    assert code == 5, printed
    assert "ordinary pagecompiler" not in printed, (
        "the entry refusal must be gone: the archipelago reached the island path"
    )
    assert "layout-unsat" in printed, printed
    assert "S-11: 2 crossing(s) in 39 wire segment(s) (5.13%)" in printed, printed
    assert "S-21: two text statements are 0 units apart" not in printed, printed
    payload = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert payload["ok"] is False
    assert payload["candidates"] == []
    assert "layout-unsat" in payload["categories"], payload["categories"]
    assert "document" not in payload, (
        "the page-shaped payload ('document': 'page') is the path this batch removes"
    )
    assert "pages" not in payload
    assert not list(out.glob("*.page.json")), "no page candidate may be written"


def test_draw_plan_sends_the_original_single_group_input_to_the_island_path(
    tmp_path, capsys,
):
    """``draw plan`` shares the predicate; it must agree and write no plan."""
    out = tmp_path / "plan.json"
    code = cli.main([
        "draw", "plan",
        "--circuit", str(SYNTHETIC_CIRCUIT),
        "--presentation", str(SYNTHETIC_PRESENTATION),
        "--profiles", str(SYNTHETIC_PROFILES),
        "--page-box", PAGE_BOX,
        "--out", str(out),
    ])
    printed = capsys.readouterr()
    text = printed.out + printed.err
    assert code == 5, text
    assert "ordinary pagecompiler" not in text, (
        "the entry refusal must be gone: plan takes the same single-group path"
    )
    assert "layout-unsat" in text, text
    assert "S-11" in text and "S-21" not in text, text
    assert not out.exists(), "a refused compile produces no ChangePlan"
    assert not (tmp_path / "plan.page.json").exists()
