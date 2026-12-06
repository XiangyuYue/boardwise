"""687 — the page layer forwards the packer's two bounds, and quotes its stop.

686 gave ``pagepacking.pack_frames`` a wall-clock bound next to ``max_nodes``, and
686's own report recorded the leftover this batch closes: ``pagecompiler`` never
forwarded **either** parameter, so the production path could not be bounded at all
(``PageCompileBudget`` had no field for them), and the page layer's truncated
action said "the packing search stopped on its node budget" no matter which bound
stopped it.

The three claims pinned here:

1. ``PageCompileBudget`` carries ``packing_max_nodes`` / ``packing_time_budget_s``
   at its tail, both ``None`` by default, and ``None`` **forwards nothing** — the
   packer's own defaults apply, which is what keeps a default page byte-identical
   to the pre-687 one (pinned by the golden digest below; its scene-3 entry was
   re-anchored for 700AN, see the paragraph under the three claims).
2. A stated bound reaches ``pagepacking.pack_frames`` as that parameter.
3. A truncated page names the bound the **packer** says stopped it: a zero-second
   budget reads as a *time* stop and its action never claims a node budget.

700AN re-anchor: the digest below now has to include scene 3's **legal**
zero-candidate state.  Scene 3 is the chain with page-level ``mainPath`` marks;
700AN refuses it before geometry with one named ``presentation-poor`` failure per
marked edge, so ``pages == []`` and ``candidates == 0`` are the expected values,
not a regression.  ``test_scene_three_stays_a_named_zero_candidate_refusal``
states that state field by field instead of hiding it inside the hash, and checks
that scenes 1/2 still deliver their eight pages each.

No test asserts a measured duration. The timeout test uses a **zero-second**
budget, which fires before the first candidate on every machine (686's own
discipline), so the only timing word pinned is the packer's ``time_budget_s=0s``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys

import pytest

import test_056_pagecompiler as p056
from test_548d_page_arrangement import compact_spec

from boardwise.engines import pagecompiler as pc
from boardwise.engines import pagepacking

A4 = (0.0, 0.0, 1169.0, 826.0)
WHY = "687: a page compile must be able to state a packing bound, and say which one stopped it"


def _scene(number: int = 2):
    """One 056 scene, freshly built, with the compact declaration §30C defines.

    Scene 2 is the three-module chain: three rigid frames on an A4 sheet, so the
    compact packer really runs, and every variant reaches ``_pack_modules``.
    """
    scene = p056.scenes()[number]
    return scene, compact_spec(scene.presentation)


def _compile(budget, number: int = 2):
    scene, presentation = _scene(number)
    return pc.compile_page(scene.circuit, presentation, p056.library(), budget)


def _forwarded(monkeypatch) -> list[dict[str, object]]:
    """Every kwarg set the page layer hands to the real packer, in call order.

    Both owner names are patched, the way 548d's ``install_packer`` does: the page
    compiler reaches the packer through ``pagepacking.pack_frames`` today, and a
    later import style must not be able to make this spy silently see nothing.
    """
    seen: list[dict[str, object]] = []
    real = pagepacking.pack_frames

    def spy(frames, order, page, **kwargs):
        seen.append(dict(kwargs))
        return real(frames, order, page, **kwargs)

    owners = [owner for owner in (pagepacking, pc) if hasattr(owner, "pack_frames")]
    assert owners, "the page compiler must reach the packer through pagepacking"
    for owner in owners:
        monkeypatch.setattr(owner, "pack_frames", spy)
    return seen


# --------------------------------------------------------------------------- #
# 1. The fields exist, at the tail, and default to None
# --------------------------------------------------------------------------- #


def test_the_two_bounds_are_the_budget_tail_and_default_to_none() -> None:
    """Both fields are optional and sit last, so no positional caller moves.

    ``None`` is the shipped default for both: a budget that does not mention them
    cannot accidentally bound anything.
    """
    names = [item.name for item in dataclasses.fields(pc.PageCompileBudget)]
    assert names[-2:] == ["packing_max_nodes", "packing_time_budget_s"], names
    defaults = {item.name: item.default for item in dataclasses.fields(pc.PageCompileBudget)}
    assert defaults["packing_max_nodes"] is None
    assert defaults["packing_time_budget_s"] is None

    stated = pc.PageCompileBudget(
        page_box=A4, packing_max_nodes=777, packing_time_budget_s=0.5
    )
    assert stated.packing_max_nodes == 777
    assert stated.packing_time_budget_s == 0.5
    # And they do not disturb the fields that were already there.
    plain = pc.PageCompileBudget(page_box=A4)
    assert dataclasses.replace(plain, packing_max_nodes=777).packing_max_nodes == 777


# --------------------------------------------------------------------------- #
# 2. None forwards nothing; a stated bound is forwarded verbatim
# --------------------------------------------------------------------------- #


def test_the_default_forwards_nothing_to_the_packer(monkeypatch) -> None:
    """``None`` means "not passed", not "pass the module default".

    Forwarding ``max_nodes=None`` would be a different (invalid) argument, and
    forwarding the packer's own default restated here would be a second copy of
    it; the only shape that keeps the pre-687 call intact is an empty ().
    """
    seen = _forwarded(monkeypatch)
    result = _compile(pc.PageCompileBudget(page_box=A4))
    assert seen, "the compact page never consulted the packer"
    assert all("max_nodes" not in kwargs for kwargs in seen), seen[0]
    assert all("time_budget_s" not in kwargs for kwargs in seen), seen[0]
    assert pc._packing_bounds(pc.PageCompileBudget(page_box=A4)) == {}
    assert result.pages, "the default page must still be delivered"


@pytest.mark.parametrize(
    "field, keyword, value",
    [
        ("packing_max_nodes", "max_nodes", 1234),
        ("packing_time_budget_s", "time_budget_s", 12.5),
    ],
)
def test_a_stated_bound_reaches_the_packer(monkeypatch, field, keyword, value) -> None:
    """The one hop this batch adds: budget field -> ``pack_frames`` parameter."""
    seen = _forwarded(monkeypatch)
    _compile(pc.PageCompileBudget(page_box=A4, **{field: value}))
    assert seen, "the compact page never consulted the packer"
    assert all(keyword in kwargs for kwargs in seen), seen[0]
    assert all(kwargs[keyword] == value for kwargs in seen), seen[0]
    # The other bound stays unstated, so it is still not forwarded.
    other = "time_budget_s" if keyword == "max_nodes" else "max_nodes"
    assert all(other not in kwargs for kwargs in seen), seen[0]


# --------------------------------------------------------------------------- #
# 3. A truncated page names the bound the packer reports
# --------------------------------------------------------------------------- #


def _truncated_refusals(result):
    refusals = [item for item in result.rejected if item.kind == pc.KIND_PACKING_TRUNCATED]
    assert refusals, (
        "a page whose packing search was stopped left no packing-truncated "
        f"refusal; kinds were {sorted({item.kind for item in result.rejected})}"
    )
    for item in refusals:
        assert item.failure is not None, "a truncated refusal must carry its failure"
    return refusals


def test_a_zero_second_budget_is_a_time_stop_and_its_action_names_no_nodes() -> None:
    """The deterministic timeout: 0 s elapses before the first candidate.

    This is the case the old page-layer wording got wrong by construction: with a
    time budget stated, the search stops on the **clock**, and an action saying
    "the node budget ran out" would name a bound nobody set. The action is the
    packer's own line for ``budget-exhausted`` — 686's table — and the detail keeps
    the packer's "stopped on time" reading.
    """
    result = _compile(pc.PageCompileBudget(page_box=A4, packing_time_budget_s=0.0))
    refusals = _truncated_refusals(result)
    failure = refusals[0].failure
    assert "time_budget_s=0s" in failure.detail, failure.detail
    assert "stopped on time" in failure.detail, failure.detail
    assert "max_nodes" not in failure.detail, failure.detail
    assert failure.action == pagepacking.FAILURE_ACTIONS[
        pagepacking.FAILURE_BUDGET_EXHAUSTED
    ], failure.action
    assert "node budget" not in failure.action.lower(), failure.action
    assert "node budget" not in failure.detail.lower(), failure.detail


def test_a_node_stop_quotes_the_packer_too() -> None:
    """One node is not enough to place anything, and the stop reads as nodes.

    Same action either way (the packer's ``budget-exhausted`` line), but the
    detail names ``max_nodes`` — which is how a reader tells the two stops apart
    (686), and why the page layer no longer needs to guess.
    """
    result = _compile(pc.PageCompileBudget(page_box=A4, packing_max_nodes=1))
    refusals = _truncated_refusals(result)
    failure = refusals[0].failure
    assert "max_nodes=1" in failure.detail, failure.detail
    assert "time_budget_s" not in failure.detail, failure.detail
    assert failure.action == pagepacking.FAILURE_ACTIONS[
        pagepacking.FAILURE_BUDGET_EXHAUSTED
    ], failure.action
    assert "node budget" not in failure.action.lower(), failure.action


# --------------------------------------------------------------------------- #
# 4. The default page is the pre-687 page, item by item
# --------------------------------------------------------------------------- #

#: SHA-256 of the six-case fingerprint computed by the **pre-change** module
#: (``cp`` backup ``.tmp_687/pagecompiler_orig.py``, SHA-256
#: ``A70C9FD2ED710AAEAB2D9C0A29F7C70D430D5D56CFB3DD68360A8FD3F753DCDA``): scene
#: 1/2/3, each as written and with §30C's compact declaration, on ``A4``, with a
#: default budget. The fingerprint is every delivered module's id + frame (rounded
#: to 1e-6, i.e. the 5-unit lattice, exact), the candidate count, every failure's
#: category/subject, every rejection's variant/kind/category/action, and the notes.
#:
#: 700AN changed only scene 3, and changed it *legally*: the two marked edges are
#: now refused before geometry, so both spellings of that case have
#: ``pages == []`` / ``candidates == 0`` and the same two named failures.  Scenes
#: 1/2 still compile eight pages each with no failure, so the only movement is
#: scene 3's zero-candidate state (stated explicitly in the test below).
GOLDEN_DIGEST = "d1a320326bff1e17304f6d65d24f529dd1194017c1b188e4ce68ef1a9d576ba9"

#: Scene 3's 700AN-legal state, written out field by field: nothing was placed,
#: nothing was rejected from a search, each marked edge is named once, and the
#: note says the refusal happened before geometry.  Both spellings (plain and
#: compact) must match this — they are the same document until geometry starts.
SCENE3_ZERO = {
    "pages": [],
    "candidates": 0,
    "failures": [
        ["presentation-poor", "presentationSpec.flow[pwr->rc]"],
        ["presentation-poor", "presentationSpec.flow[rc->div]"],
    ],
    "rejected": [],
    "notes": [
        "boardwise-pagecompiler/1: refused 2 page-level mainPath edge(s) before "
        "any geometry was placed — a page joins two modules by label or flag "
        "only, never by a conductor (S-15 / multi-island sec.7)"
    ],
}


def _fingerprint(result) -> dict:
    return {
        "pages": [
            [[module.id, [round(value, 6) for value in module.frame]]
             for module in page.modules]
            for page in result.pages
        ],
        "candidates": len(result.ranked),
        "failures": [[item.category, item.subject] for item in result.failures],
        "rejected": [
            [item.variant, item.kind,
             item.failure.category if item.failure else None,
             item.failure.action if item.failure else None]
            for item in result.rejected
        ],
        "notes": list(result.notes),
    }


def _digest(cases: dict) -> str:
    blob = json.dumps(cases, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _default_page(number: int, compact: bool):
    scene = p056.scenes()[number]
    presentation = compact_spec(scene.presentation) if compact else scene.presentation
    return pc.compile_page(
        scene.circuit, presentation, p056.library(), pc.PageCompileBudget(page_box=A4)
    )


def test_the_default_page_is_identical_to_the_pre_687_module() -> None:
    """``None`` must change nothing: status, category, action and geometry.

    The digest was recorded from the module *before* this batch's edit, so a
    default that starts bounding the search, or a truncated action that stops
    quoting the packer, breaks this line even when every other test still passes.
    """
    cases = {
        f"scene{number}{'-compact' if compact else ''}":
            _fingerprint(_default_page(number, compact))
        for number in (1, 2, 3)
        for compact in (False, True)
    }
    assert _digest(cases) == GOLDEN_DIGEST, (
        "the default page changed: " + ", ".join(
            f"{name} pages={len(case['pages'])}" for name, case in sorted(cases.items())
        )
    )


def test_scene_three_stays_a_named_zero_candidate_refusal() -> None:
    """The changed part of the digest is explicit, not an opaque new hash.

    700AN turned scene 3 into a legal refusal.  This test states that state
    directly (pages/candidates/rejected empty, one named failure per marked edge,
    the "before any geometry" note) and confirms scenes 1/2 still deliver eight
    pages each with no failure, so the digest movement is accounted for.
    """
    for compact in (False, True):
        case = _fingerprint(_default_page(3, compact))
        assert case == SCENE3_ZERO, (compact, case)
    for number in (1, 2):
        for compact in (False, True):
            delivered = _fingerprint(_default_page(number, compact))
            assert len(delivered["pages"]) == 8, (number, compact)
            assert delivered["failures"] == [], (number, compact)


def test_the_two_spellings_of_the_default_compile_the_same_page() -> None:
    """``PageCompileBudget()`` and ``(…=None, …=None)`` are the same budget."""
    scene, presentation = _scene()
    omitted = pc.compile_page(
        scene.circuit, presentation, p056.library(), pc.PageCompileBudget(page_box=A4)
    )
    spelled = pc.compile_page(
        scene.circuit, presentation, p056.library(),
        pc.PageCompileBudget(
            page_box=A4, packing_max_nodes=None, packing_time_budget_s=None
        ),
    )
    assert _fingerprint(omitted) == _fingerprint(spelled)
