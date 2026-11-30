"""684 — every ``KIND_PACKING_*`` refusal carries a sentence its author can act on.

Hole 636A-03: ``packing-unsat`` and its siblings reached the user through
``pagecompiler``, whose ``action`` was chosen from the *status* alone. Three of
the six packer refusal codes (``invalid-keepout``, ``invalid-frame``,
``invalid-page``) are the author's own typo in the document they wrote, and HEAD
told them **"the packer refused its own input, which is a compiler defect and not
a property of the page"** — the wrong address, and the wrong direction: the
reader is told to file a bug instead of fixing the box they typed.

These tests pin the two halves of the fix and nothing else:

* the packer's refusals carry a read-only ``action`` derived from their code
  (``pagepacking.FAILURE_ACTIONS``), and the page compiler hands that sentence on
  for ``rejected`` answers;
* **no judgement moved**: the same inputs still answer the same ``status``,
  ``ok`` / ``truncated`` flags and the same ``category``, and the same frames are
  packed where anything is packed at all — this batch is text only, zero geometry.

Nothing here reads a file, an editor or a model: the packer is a pure function and
``_packing_failure`` is the page layer's own constructor.
"""

from __future__ import annotations

import pytest
from types import SimpleNamespace

from boardwise.engines import pagecompiler, pagepacking

#: The packer's refusal codes. Fixed as a list rather than discovered, so a new
#: code cannot be added without this file being looked at: a code with no sentence
#: is exactly the hole.
ALL_CODES = [
    pagepacking.FAILURE_UNSAT,
    pagepacking.FAILURE_BUDGET_EXHAUSTED,
    pagepacking.FAILURE_INVALID_PAGE,
    pagepacking.FAILURE_INVALID_KEEPOUT,
    pagepacking.FAILURE_INVALID_FRAME,
    pagepacking.FAILURE_INVALID_ORDER,
    pagepacking.FAILURE_UNKNOWN_ORDER,
    pagepacking.FAILURE_DUPLICATE_ORDER,
    pagepacking.FAILURE_MISSING_ORDER,
    pagepacking.FAILURE_TOO_MANY_FRAMES,
    pagepacking.FAILURE_INVALID_ARGUMENT,
]

#: The six codes a document's author caused and can fix. For these an action that
#: tells them to report a bug is a mis-addressed message, not a wording choice.
AUTHOR_FIXABLE = [
    pagepacking.FAILURE_INVALID_KEEPOUT,
    pagepacking.FAILURE_INVALID_FRAME,
    pagepacking.FAILURE_INVALID_PAGE,
    pagepacking.FAILURE_INVALID_ORDER,
    pagepacking.FAILURE_TOO_MANY_FRAMES,
    pagepacking.FAILURE_INVALID_ARGUMENT,
]

#: Words that only mean something inside this module. An action may not explain a
#: refusal with them *instead of* naming an input.
INTERNAL_WORDS = (
    "__all__",
    "max_nodes",
    "corner-candidate",
    "PackingFailure",
    "packed.status",
)

#: The verbs that make a sentence an instruction. An action has at least one.
CHANGE_VERBS = (
    "state",
    "rewrite",
    "shrink",
    "split",
    "drop",
    "remove",
    "add",
    "list",
    "give",
    "fix",
    "correct",
    "enlarge",
    "move",
)

WHY = "636A-03: a refusal has to tell its author which input to change"


def _pack(*args, **kwargs):
    return pagepacking.pack_frames(*args, **kwargs)


# --------------------------------------------------------------------------- #
# The sentence every code carries
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("code", ALL_CODES)
def test_every_refusal_code_has_an_author_action(code: str) -> None:
    """One sentence per code, and it tells the reader what to change.

    A code missing from the table answers ``""`` — which is what a reader saw
    before this batch for every code, because ``PackingFailure`` had no action at
    all.
    """
    failure = pagepacking.PackingFailure(code, "some reading")
    assert failure.action, f"{code} has no action ({WHY})"
    assert any(verb in failure.action for verb in CHANGE_VERBS), (
        f"{code}'s action names no change to make: {failure.action!r} ({WHY})"
    )


@pytest.mark.parametrize("code", ALL_CODES)
def test_an_action_does_not_explain_itself_in_internal_words(code: str) -> None:
    action = pagepacking.PackingFailure(code, "some reading").action
    for word in INTERNAL_WORDS:
        assert word not in action, (
            f"{code}'s action leans on the internal word {word!r}: {action!r} ({WHY})"
        )


@pytest.mark.parametrize("code", AUTHOR_FIXABLE)
def test_an_author_caused_refusal_never_says_report_a_bug(code: str) -> None:
    """The mis-addressed sentence this batch removed, pinned per code.

    HEAD answered all six of these with "the packer refused its own input, which
    is a compiler defect and not a property of the page". Five of them are a box
    the reader typed.
    """
    action = pagepacking.PackingFailure(code, "some reading").action
    for wrong in ("report this run", "report the run", "compiler defect", "bug"):
        assert wrong not in action, (
            f"{code} is the author's own input, but its action says {wrong!r}: "
            f"{action!r} ({WHY})"
        )


def test_the_two_sheet_level_answers_may_still_ask_for_a_report() -> None:
    """"we ran out of budget" is not an input, so a report stays honest there.

    The exception is stated rather than assumed: these two are about the sheet and
    the search, and a run that stops on a generous page really is worth seeing.
    Both still open with what the author can change.
    """
    for code in (pagepacking.FAILURE_UNSAT, pagepacking.FAILURE_BUDGET_EXHAUSTED):
        action = pagepacking.PackingFailure(code, "some reading").action
        assert action.split(",")[0], action
        assert any(verb in action for verb in CHANGE_VERBS), action


def test_the_action_is_read_only_and_derived_from_the_code() -> None:
    failure = pagepacking.PackingFailure(pagepacking.FAILURE_INVALID_KEEPOUT, "x")
    with pytest.raises(Exception):
        failure.action = "hand-written"  # type: ignore[misc]
    assert failure.action == pagepacking.FAILURE_ACTIONS[
        pagepacking.FAILURE_INVALID_KEEPOUT
    ]


# --------------------------------------------------------------------------- #
# The four refusals a document can actually reach, through the packer
# --------------------------------------------------------------------------- #


def test_a_reversed_keepout_names_the_keepout_itself() -> None:
    """Reader typed the box backwards — the action has to point at that box."""
    result = _pack(
        {"A": (0.0, 0.0, 50.0, 50.0)}, ("A",), (0.0, 0.0, 400.0, 400.0),
        gap=40.0, grid=5.0, keepouts=[(300.0, 200.0, 100.0, 100.0)],
    )
    assert result.status == pagepacking.STATUS_REJECTED
    assert result.failure is not None
    assert result.failure.code == pagepacking.FAILURE_INVALID_KEEPOUT
    assert result.failure.subject == "keepouts[0]"
    assert "keep-out" in result.failure.action
    assert "x0 < x1" in result.failure.action


def test_a_zero_area_frame_names_the_module() -> None:
    result = _pack(
        {"A": (10.0, 10.0, 10.0, 10.0)}, ("A",), (0.0, 0.0, 400.0, 400.0),
        gap=40.0, grid=5.0,
    )
    assert result.status == pagepacking.STATUS_REJECTED
    assert result.failure is not None
    assert result.failure.code == pagepacking.FAILURE_INVALID_FRAME
    assert result.failure.subject == "A"
    assert "module" in result.failure.action


def test_unsat_still_unsat_and_its_action_offers_a_smaller_module() -> None:
    result = _pack(
        {"A": (0.0, 0.0, 300.0, 200.0), "B": (0.0, 0.0, 300.0, 200.0)},
        ("A", "B"), (0.0, 0.0, 100.0, 100.0), gap=40.0, grid=5.0,
    )
    assert result.status == pagepacking.STATUS_UNSAT
    assert not result.ok and not result.truncated
    assert result.failure is not None and result.failure.code == pagepacking.FAILURE_UNSAT
    assert "shrink the module" in result.failure.action


def test_truncated_is_still_not_unsat_and_its_action_says_so() -> None:
    result = _pack(
        {"A": (0.0, 0.0, 300.0, 300.0), "B": (0.0, 0.0, 300.0, 300.0)},
        ("A", "B"), (0.0, 0.0, 500.0, 500.0), gap=40.0, grid=5.0, max_nodes=1,
    )
    assert result.status == pagepacking.STATUS_TRUNCATED
    assert result.truncated and not result.ok
    assert result.failure is not None
    assert result.failure.code == pagepacking.FAILURE_BUDGET_EXHAUSTED
    assert "not a proof" in result.failure.action


# --------------------------------------------------------------------------- #
# What the page compiler hands the user (the surface 636A-03 is about)
# --------------------------------------------------------------------------- #

_VARIANT = SimpleNamespace(label="compact#1", order=("A", "B"))
_BUDGET = SimpleNamespace(module_gap=40.0, grid=5.0, page_box=(0.0, 0.0, 100.0, 100.0))
_INNER = (10.0, 10.0, 90.0, 90.0)
_LOCAL = {"A": (0.0, 0.0, 300.0, 200.0), "B": (0.0, 0.0, 300.0, 200.0)}


def _compiler_failure(packed):
    return pagecompiler._packing_failure(_VARIANT, packed, _BUDGET, _INNER, _LOCAL)


def test_the_compiler_hands_on_the_packers_own_sentence_for_a_rejected_answer() -> None:
    """The wiring 636A-03 asked for: rejected no longer collapses to one sentence."""
    packed = _pack(
        {"A": (0.0, 0.0, 50.0, 50.0)}, ("A",), (0.0, 0.0, 400.0, 400.0),
        gap=40.0, grid=5.0, keepouts=[(300.0, 200.0, 100.0, 100.0)],
    )
    failure = _compiler_failure(packed)
    assert failure.action == packed.failure.action
    assert "keep-out" in failure.action
    assert "compiler defect" not in failure.action
    # Judgement untouched: the category is whatever this answer already produced.
    assert failure.category == "layout-unsat"
    assert failure.to_jsonable()["action"] == failure.action


def test_two_rejected_answers_no_longer_share_one_sentence() -> None:
    """Distinct inputs, distinct advice — the fold that made the hole."""
    reversed_keepout = _pack(
        {"A": (0.0, 0.0, 50.0, 50.0)}, ("A",), (0.0, 0.0, 400.0, 400.0),
        gap=40.0, grid=5.0, keepouts=[(300.0, 200.0, 100.0, 100.0)],
    )
    empty_frame = _pack(
        {"A": (10.0, 10.0, 10.0, 10.0)}, ("A",), (0.0, 0.0, 400.0, 400.0),
        gap=40.0, grid=5.0,
    )
    first = _compiler_failure(reversed_keepout).action
    second = _compiler_failure(empty_frame).action
    assert first and second and first != second


def test_the_compilers_own_two_sentences_keep_their_meaning() -> None:
    unsat = _compiler_failure(_pack(
        {"A": (0.0, 0.0, 300.0, 200.0), "B": (0.0, 0.0, 300.0, 200.0)},
        ("A", "B"), (0.0, 0.0, 100.0, 100.0), gap=40.0, grid=5.0,
    ))
    truncated = _compiler_failure(_pack(
        {"A": (0.0, 0.0, 300.0, 300.0), "B": (0.0, 0.0, 300.0, 300.0)},
        ("A", "B"), (0.0, 0.0, 500.0, 500.0), gap=40.0, grid=5.0, max_nodes=1,
    ))
    assert unsat.category == "layout-unsat"
    assert "shrink the module" in unsat.action and "split the page" in unsat.action
    assert truncated.category == "presentation-poor"
    assert "not a proof" in truncated.action


# --------------------------------------------------------------------------- #
# Text only: the geometry this batch must not have touched
# --------------------------------------------------------------------------- #


def test_a_normal_page_still_packs_to_the_same_frames() -> None:
    """Pinned boxes, measured on the tree this batch started from.

    A change of wording must not move a frame; if these numbers move, the batch
    stopped being text-only.
    """
    result = _pack(
        {"A": (0.0, 0.0, 120.0, 90.0), "B": (0.0, 0.0, 80.0, 60.0)},
        ("A", "B"), (0.0, 0.0, 400.0, 400.0), gap=40.0, grid=5.0,
        keepouts=[(0.0, 300.0, 400.0, 400.0)],
    )
    assert result.status == pagepacking.STATUS_PACKED
    assert result.ok and not result.truncated
    assert result.failure is None
    assert result.frames == {
        "A": (0.0, 0.0, 120.0, 90.0),
        "B": (160.0, 0.0, 240.0, 60.0),
    }


def test_the_kind_strings_the_user_reads_are_unchanged() -> None:
    """The six kinds are the caller-facing vocabulary; this batch adds text, not kinds."""
    assert pagecompiler.KIND_PACKING_UNSAT == "packing-unsat"
    assert pagecompiler.KIND_PACKING_TRUNCATED == "packing-truncated"
    assert pagecompiler.KIND_PACKING_REJECTED == "packing-rejected"
    assert pagecompiler.KIND_PACKING_OSCILLATION == "packing-port-oscillation"
    assert pagecompiler.KIND_PACKING_NO_FIXED_POINT == "packing-port-replay-exhausted"
    assert pagecompiler.KIND_PACKING_LOCKED == "packing-page-lock"


# --------------------------------------------------------------------------- #
# 636A-03, the half 97c2f13 left: the kind has to reach the reader
# --------------------------------------------------------------------------- #
# ``render_failures`` prints ``[category] subject: detail — try: action``, so the
# kind is never printed itself. What a kind decides here is *which* refusal the
# page layer cites: a named cause must no longer swallow the packing lines, and a
# page that failed only because it could not pack cites the packer's own answer
# instead of the one variant that happened to be tried first.

GENERIC_DETAIL = "the module needs 300 units of height and the sheet states 200"


def _rejection(
    kind: str, detail: str, *, variant: str = "compact#1", subject: str = "page",
) -> pagecompiler.PageRejection:
    return pagecompiler.PageRejection(
        variant=variant,
        reason=detail,
        failure=pagecompiler.GrammarFailure(
            category=pagecompiler.FAILURE_LAYOUT_UNSAT,
            subject=subject,
            detail=detail,
            action="state a taller sheet",
        ),
        kind=kind,
    )


def _no_candidate(rejections):
    result = pagecompiler.PageCompileResult(rejected=list(rejections))
    return pagecompiler._no_candidate_failures(result)


def test_a_page_that_only_failed_to_pack_cites_its_packing_kinds() -> None:
    """Every packing answer is the packer's own reading, so each one is cited.

    Nothing else is wrong with this page: no lock, no keep-out, no main-path edge.
    Before the kinds entered the named table the answer was the single fallback
    line for ``with_failure[0]`` — one of the two readings, not both. 687 is why
    that matters: ``truncated`` says "stopped on time" and ``unsat`` says "no
    packing exists", and a reader who sees only one cannot tell which they got.
    """
    unsat = _rejection(
        pagecompiler.KIND_PACKING_UNSAT,
        "compact#1: packer status 'unsat' (code 'unsat'): no packing exists",
    )
    truncated = _rejection(
        pagecompiler.KIND_PACKING_TRUNCATED,
        "compact#2: packer status 'truncated' (code 'budget-exhausted'): "
        "the search stopped on time",
        variant="compact#2",
    )
    failures = _no_candidate([unsat, truncated])
    assert len(failures) == 2, [item.detail for item in failures]
    assert "packer status 'unsat'" in failures[0].detail, failures[0].detail
    assert "packer status 'truncated'" in failures[1].detail, failures[1].detail
    for item in failures:
        assert "2 variant(s) were built and refused" in item.detail, item.detail
        assert "none recorded a reason" not in item.detail, item.detail


def test_a_keepout_conflict_and_a_packing_refusal_are_both_reported() -> None:
    """A named cause no longer eats the packing line, and the input comes first.

    The rejections are handed in packing-first on purpose: the order of the lines
    has to be the table's (a keep-out is an input the author can edit, a packing
    refusal is the result of the page they wrote), not the order the variants were
    tried in.
    """
    packing = _rejection(
        pagecompiler.KIND_PACKING_TRUNCATED,
        "compact#1: packer status 'truncated' (code 'budget-exhausted'): "
        "the search stopped on time",
    )
    keepout = _rejection(
        pagecompiler.readability.KIND_PAGE_KEEPOUT_CONFLICT,
        "island 'bridge' sits inside a keep-out after packing",
        variant="grid#1",
        subject="modules[bridge] + keepouts[0]",
    )
    result = pagecompiler.PageCompileResult(rejected=[packing, keepout])
    failures = pagecompiler._no_candidate_failures(result)
    assert len(failures) == 2, [item.detail for item in failures]
    assert "keep-out" in failures[0].detail, failures[0].detail
    assert "packer status" not in failures[0].detail, failures[0].detail
    assert "packer status 'truncated'" in failures[1].detail, failures[1].detail
    result.failures = failures
    rendered = result.render_failures()
    assert rendered.count("\n") == 1, rendered
    assert "keep-out" in rendered.splitlines()[0], rendered
    assert "packer status 'truncated'" in rendered, rendered
    assert "— try: state a taller sheet" in rendered, rendered


def test_a_page_that_failed_for_no_named_kind_renders_byte_for_byte_as_before() -> None:
    """The reverse control: this batch adds visibility, it does not change a line.

    A rejection with no kind still falls through to the one summary line, word for
    word as HEAD wrote it — the only difference this batch makes is for the kinds
    it added to the table.
    """
    generic = _rejection("", GENERIC_DETAIL, subject="U1")
    failures = _no_candidate([generic])
    assert len(failures) == 1, [item.detail for item in failures]
    assert failures[0].detail == (
        f"{GENERIC_DETAIL} — 1 variant(s) were built and refused"
    ), failures[0].detail
    assert failures[0].subject == "U1"
    assert failures[0].action == "state a taller sheet"
    assert failures[0].category == pagecompiler.FAILURE_LAYOUT_UNSAT
