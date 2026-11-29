"""Task 649: a keep-out is judged by the same rectangle rule as a frame (636A-01).

Before this batch `pack_frames` validated a keep-out with `_as_box` alone, while
the page and every frame were also refused for ``x1 <= x0 or y1 <= y0``.  A
reversed keep-out therefore passed validation and then matched nothing in
``_overlaps``: the *same* rectangle read ``unsat`` when written normally and
``packed nodes=3`` with both frames inside it when written reversed.  The before
and after readings are in ``evidence/649/REPORT.md``.
"""

from __future__ import annotations

import pytest

from boardwise.engines.pagepacking import (
    FAILURE_INVALID_FRAME,
    FAILURE_INVALID_KEEPOUT,
    FAILURE_INVALID_PAGE,
    FAILURE_UNSAT,
    STATUS_PACKED,
    STATUS_REJECTED,
    STATUS_UNSAT,
    pack_frames,
)

PAGE = (0.0, 0.0, 640.0, 420.0)
FRAMES = {"a": (0.0, 0.0, 100.0, 100.0), "b": (140.0, 0.0, 240.0, 100.0)}
ORDER = ["a", "b"]


# ---------------------------------------------------------------- 636A-01 正例


@pytest.mark.parametrize(
    ("keepout", "where"),
    [
        # The triage's own reading: whole page stated inverted used to pack.
        ((640.0, 420.0, 0.0, 0.0), "the whole page"),
        # The sharpest one: a left-half keep-out used to pack both frames INTO it.
        ((320.0, 420.0, 0.0, 0.0), "the left half"),
    ],
)
def test_a_reversed_keepout_is_refused_instead_of_becoming_free_space(
    keepout: tuple[float, float, float, float], where: str
) -> None:
    """*(x1, y1, x0, y0)* names no area: it must be refused, never honoured as empty."""

    result = pack_frames(FRAMES, ORDER, PAGE, keepouts=[keepout])

    assert result.status == STATUS_REJECTED, where
    assert not result.ok, where
    # Branch identity, not just "not ok": this is the keep-out's own refusal.
    assert result.failure is not None
    assert result.failure.code == FAILURE_INVALID_KEEPOUT, where
    assert result.failure.subject == "keepouts[0]", where
    assert result.failure.detail.startswith("keepouts[0] has no extent:"), where
    # And no packing is delivered with the frames sitting in the region.
    assert result.placements == () and result.frames == {}, where


def test_a_zero_area_keepout_is_refused_by_the_same_rule() -> None:
    """A keep-out stated as a line has no inside either; it is not "already clear"."""

    result = pack_frames(FRAMES, ORDER, PAGE, keepouts=[(0.0, 200.0, 640.0, 200.0)])

    assert result.status == STATUS_REJECTED
    assert result.failure is not None
    assert result.failure.code == FAILURE_INVALID_KEEPOUT
    assert "has no extent" in result.failure.detail
    assert result.frames == {}


# --------------------------------------------------------- 正向对照：仍如实拒绝


def test_the_same_rectangle_stated_normally_is_unsat_and_counts_the_search() -> None:
    """The normal spelling still refuses, and the exhaustion is no longer 0 nodes."""

    result = pack_frames(FRAMES, ORDER, PAGE, keepouts=[(0.0, 0.0, 640.0, 420.0)])

    assert result.status == STATUS_UNSAT
    assert not result.ok and not result.truncated
    assert result.failure is not None
    assert result.failure.code == FAILURE_UNSAT
    assert "corner-candidate space" in result.failure.detail
    assert result.placements == () and result.frames == {}
    # 636A-02: "the whole space was searched" and "nothing was searched" were
    # both reported as 0; an exhausted search must now report what it tested.
    assert result.nodes > 0


def test_one_no_extent_rule_is_shared_by_page_frame_and_keepout() -> None:
    """The fix is one predicate, not a second geometry check beside the frame's."""

    page = pack_frames({"a": (0.0, 0.0, 10.0, 10.0)}, ("a",), (100.0, 100.0, 0.0, 0.0))
    assert page.failure is not None and page.failure.code == FAILURE_INVALID_PAGE

    frame = pack_frames({"a": (10.0, 10.0, 0.0, 0.0)}, ("a",), (0.0, 0.0, 100.0, 100.0))
    assert frame.failure is not None
    assert frame.failure.code == FAILURE_INVALID_FRAME
    assert "has no extent" in frame.failure.detail

    keepout = pack_frames(FRAMES, ORDER, PAGE, keepouts=[(10.0, 10.0, 0.0, 0.0)])
    assert keepout.failure is not None
    assert keepout.failure.code == FAILURE_INVALID_KEEPOUT
    assert "has no extent" in keepout.failure.detail


# ------------------------------------------------ 反例：放宽没有把拒绝变成通过


def test_a_well_formed_keepout_still_blocks_the_only_remaining_slot() -> None:
    """A legal keep-out that takes the last room is still `unsat`, not `packed`."""

    frames = {"a": (0.0, 0.0, 100.0, 100.0), "b": (0.0, 0.0, 100.0, 100.0)}

    result = pack_frames(
        frames, ("a", "b"), (0.0, 0.0, 240.0, 100.0),
        keepouts=[(140.0, 0.0, 240.0, 100.0)],
    )

    assert result.status == STATUS_UNSAT
    assert result.failure is not None and result.failure.code == FAILURE_UNSAT
    assert result.frames == {} and result.placements == ()


def test_a_well_formed_keepout_is_still_accepted_and_avoided() -> None:
    """The stricter validation did not turn a legal keep-out into a refusal."""

    result = pack_frames(FRAMES, ORDER, PAGE, keepouts=[(0.0, 0.0, 320.0, 420.0)])

    assert result.status == STATUS_PACKED
    assert set(result.frames) == {"a", "b"}
    assert all(box[0] >= 320.0 for box in result.frames.values()), result.frames
