"""695 (637A-03 + 637A-04): the style-spec soft floor is measured once per
**listed** page, and the page liveness assertion can see an absolute number.

637A-03, measured before it was changed (`.tmp_695/probe.txt`, eight offline
scenes): `readability.soft_floor_violations` was called inside `_gate`, once per
candidate the variant search gated — scene 1 and 2 and 8 paid 8 calls for 8
candidates, scene 7 paid 4. Both questions the triage asked are answered by that
probe:

* the **inputs never repeated**: in every scene each call's
  `plan.geometry_sha256()` was a different digest (`calls == distinct geoms`), so
  a memo keyed on the geometry would have answered exactly as often as it was
  asked — option A saves nothing, and keying on `soft_metrics` alone would be
  wrong in `2 of 8` scenes (scene 2 and 8: 8 calls over only 2 distinct metric
  fingerprints);
* what the search really wasted was the reading of candidates the ranking cut
  before any caller could see them, so the floor is now measured on
  `result.pages` **after** the ranking (option B, `_record_soft_floor`). On the
  triage's board (16 gated candidates, `max_candidates=8`) that is 16 -> 8.

What a caller may notice is stated rather than hidden: a `ranked` entry beyond
`max_candidates` no longer carries the soft-floor note. **Every page in
`pages` carries the line it always carried, byte for byte** — that is what
`test_the_delivered_page_keeps_its_floor_line_byte_for_byte` pins, with the
pre-change string as a literal, and `..._keeps_its_geometry` pins the geometry
digest the same way. `readability.soft_floor_violations` itself is untouched.

700AN re-anchor: scene 7 used to be the chain with a page-level ``mainPath``,
which is now refused before geometry; its old geometry digest therefore belongs
to a document that can no longer compile. The scene is re-pinned in its legal
spelling (no mark). That legal page draws **no** cross-module conductor
(``cross_wires() == []``, asserted below), so this batch pins the current legal
candidate rather than restoring the old cross-island wiring. The
``..._floor_answer_does_not_move_the_geometry`` control then proves the deferral
itself is still geometry-neutral.
"""

from __future__ import annotations

import dataclasses

import test_056_pagecompiler as m056

from boardwise.engines import pagecompiler, readability

#: The soft-floor line the delivered page carried **before** 695, taken verbatim
#: from `.tmp_695/probe.txt` (scene 7, and scenes 1/2/3/8 alike).
FLOOR_LINE_BEFORE = "style spec soft floor (534 R5): no breach"

#: The breach wording, likewise verbatim from the pre-695 source
#: (`pagecompiler.py:_gate`, the `if soft_floor` branch). Pinned through a stub so
#: the branch no offline scene happens to reach is still held to its own words.
FLOOR_BREACH_LINE = (
    "style spec soft floor — 1 breach(es), recorded not refused "
    "(534 R5; the island gate refuses on the same numbers): crops[0]"
)

#: `pages[0].plan.geometry_sha256()` for scene 7 in its 700AN-legal spelling.
#: The old constant (``93c09a39…``) belonged to the pre-700AN scene 7, whose
#: page-level ``mainPath`` made the compiler draw a cross-island conductor; that
#: document is now refused before geometry. This digest is pinned together with
#: the structural facts that make it the *legal* candidate: three modules
#: ``pwr/rc/div`` and ``cross_wires(page) == []`` (no conductor leaves a frame).
GEOMETRY_BEFORE = (
    "121245dba86e9de3b96c901b7a476249b1e5b136e87703cacdf3f5e9a7e9197b"
)

#: How many times the floor was measured in one compile of scene 1 before 695:
#: one per gated candidate (8 of them), independent of `max_candidates`.
FLOOR_CALLS_BEFORE = 8


def _counting_floor(monkeypatch) -> list[int]:
    """Count calls, keep the real answer. Returns the live counter (one cell)."""
    original = readability.soft_floor_violations
    seen = [0]

    def counting(plan, soft_metrics, book):
        seen[0] += 1
        return original(plan, soft_metrics, book)

    monkeypatch.setattr(readability, "soft_floor_violations", counting)
    return seen


def test_the_floor_is_measured_once_per_listed_page(monkeypatch):
    """637A-03: the count is bounded by the pages handed over, not by the search.

    Scene 1 gates eight candidates and lists `max_candidates` of them; asking for
    two must cost **two** floor readings, where the pre-695 code paid eight
    (`FLOOR_CALLS_BEFORE`, measured by the probe: `_gate` ran the floor before the
    ranking cut, so `max_candidates` could not lower the count).
    """
    scene = m056.scenes()[1]
    budget = dataclasses.replace(scene.budget, min_candidates=1, max_candidates=2)
    seen = _counting_floor(monkeypatch)
    result = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), budget,
    )
    assert result.pages, "the scenario must deliver pages for this bound to mean anything"
    assert len(result.ranked) > len(result.pages), (
        "this scenario is only a saving if the ranking actually cuts candidates"
    )
    assert seen[0] <= len(result.pages), (
        f"the soft floor was measured {seen[0]} time(s) for {len(result.pages)} "
        f"listed page(s); the count must be bounded by the listed pages, not by "
        f"the candidates the search gated ({FLOOR_CALLS_BEFORE} before 695)"
    )
    assert seen[0] < FLOOR_CALLS_BEFORE, (
        f"{seen[0]} call(s) is not fewer than the {FLOOR_CALLS_BEFORE} the "
        "pre-695 code made on this same scenario"
    )


def test_the_delivered_page_keeps_its_floor_line_byte_for_byte(monkeypatch):
    """637A-03's non-negotiable: the delivered page's evidence does not move.

    Same scenario, same position in the notes, same characters — and the breach
    branch is held to its own literal too, because "the line is unchanged" has to
    cover both spellings the note can take.
    """
    scene = m056.scenes()[7]
    result = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget,
    )
    notes = result.pages[0].plan.evidence.notes
    floor = [note for note in notes if "soft floor" in note]
    assert floor == [FLOOR_LINE_BEFORE], (
        f"the delivered page's soft-floor line moved: {floor!r}"
    )
    assert notes.index(FLOOR_LINE_BEFORE) == 3, (
        "the floor line stays the fourth note, as before 695 — a reader (and the "
        "534 R5 evidence) finds it where it was"
    )

    def breaching(plan, soft_metrics, book):
        return ["crops[0]"]

    monkeypatch.setattr(readability, "soft_floor_violations", breaching)
    breached = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget,
    )
    assert FLOOR_BREACH_LINE in breached.pages[0].plan.evidence.notes, (
        "the breach wording is a literal too: "
        f"{breached.pages[0].plan.evidence.notes!r}"
    )


def test_the_delivered_page_keeps_its_geometry():
    """637A-03's other half: deferring the measurement moves no geometry."""
    scene = m056.scenes()[7]
    result = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget,
    )
    page = result.pages[0]
    # The structural half of the pin: the legal spelling has three islands and
    # no conductor between them (the old marked page drew one).
    assert [module.id for module in page.modules] == ["pwr", "rc", "div"]
    assert m056.cross_wires(page) == []
    assert page.plan.geometry_sha256() == GEOMETRY_BEFORE


def test_the_floor_answer_does_not_move_the_geometry(monkeypatch):
    """The deferral is geometry-neutral whichever answer the floor gives.

    Compiling the same legal scene with the real soft floor and with a stub that
    reports a breach must leave the geometry digest identical; only the recorded
    line changes.  This is the "after vs before the measurement" control the
    700AN re-anchor needs, since the old pre-695 digest can no longer be used.
    """
    scene = m056.scenes()[7]
    baseline = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget,
    )
    monkeypatch.setattr(
        readability, "soft_floor_violations",
        lambda plan, soft_metrics, book: ["crops[0]"],
    )
    breached = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), scene.budget,
    )
    assert baseline.pages[0].plan.geometry_sha256() == GEOMETRY_BEFORE
    assert breached.pages[0].plan.geometry_sha256() == GEOMETRY_BEFORE
    assert FLOOR_LINE_BEFORE in baseline.pages[0].plan.evidence.notes
    assert FLOOR_BREACH_LINE in breached.pages[0].plan.evidence.notes


def test_each_listed_page_is_measured_against_its_own_geometry(monkeypatch):
    """The deferral measures **each** listed page, not one page per run (695).

    A cache is only wrong where its inputs differ, so this pins the property that
    would make a per-run memo unsafe: the answer is asked for with *that page's*
    own plan. `geometry_sha256()` is the identity such a cache would have to key
    on, so the stub answers with it and every listed page must carry its own.
    """
    scene = m056.scenes()[1]
    budget = dataclasses.replace(scene.budget, min_candidates=1, max_candidates=2)

    def by_geometry(plan, soft_metrics, book):
        return [f"crops[{plan.geometry_sha256()[:8]}]"]

    monkeypatch.setattr(readability, "soft_floor_violations", by_geometry)
    result = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), budget,
    )
    assert len(result.pages) == 2
    for page in result.pages:
        own = page.plan.geometry_sha256()[:8]
        assert any(
            f"crops[{own}]" in note for note in page.plan.evidence.notes
        ), (
            f"the page with geometry {own} carries another page's reading: "
            f"{page.plan.evidence.notes!r}"
        )


def test_only_the_listed_pages_carry_the_floor_line():
    """The B semantics, stated: the ranking's tail is where the note goes away.

    Option B buys its saving by not measuring candidates nobody is handed, so the
    tail of `ranked` is exactly the evidence that gets shorter. Saying so here is
    the difference between a documented trade and a silent hole.
    """
    scene = m056.scenes()[1]
    budget = dataclasses.replace(scene.budget, min_candidates=1, max_candidates=2)
    result = pagecompiler.compile_page(
        scene.circuit, scene.presentation, m056.library(), budget,
    )
    assert len(result.pages) == 2
    for page in result.pages:
        assert FLOOR_LINE_BEFORE in page.plan.evidence.notes
    dropped = result.ranked[len(result.pages):]
    assert dropped, "this scenario must have a tail for the assertion to mean anything"
    for candidate in dropped:
        assert not [
            note for note in candidate.page.plan.evidence.notes
            if "soft floor" in note
        ], "a discarded candidate is not measured: its evidence has no floor line"
        assert len(candidate.page.plan.evidence.notes) == 3
