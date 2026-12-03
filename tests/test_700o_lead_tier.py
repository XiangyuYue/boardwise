"""700O: a run along a pin's lead may not stay a **tier-1** candidate.

The measured case is 700N's rejected synthetic P5: `C11.1`'s lead is
`(1045,240) → (1062,240)` and the router sent `VOUT` from the same point straight
to `(1075,240)` — 17 units riding that lead, which `readability` refuses as
`wire-on-pin-line`.  `_route` already measured the overlap and carried it as key
9, but the tier filter looked at `crossings`/`pin_hits`/`landing` only, so the
short straight run was still T1 and won the tie on `length`.

What this batch pins, and nothing else:

* with a **clean** alternative in the family, the lead-riding candidate is
  demoted and the clean one is chosen, and the returned path shares no collinear
  run with the lead;
* with **no** clean alternative, the lead-riding path is *kept* (a local picture
  with a wire in it says more than one with a gap) but it is a tier-2 route with
  a complaint that names the pin — not a silent T1;
* the existing priority is untouched: a pin hit is still tier 3 and a landing is
  still tier 2 even when no lead is involved, so promoting `lead_overlap` to the
  only tier-1 discriminator turns the negative control red.
"""

from __future__ import annotations

import pytest

from boardwise.engines import islandlayout as il

#: 700N's rejected geometry, verbatim: `C11.1`'s lead, then the straight run the
#: router chose from the same point (`STOP.md` §「当前硬拒证据」).
C11_TIP = (1045.0, 240.0)
C11_LEAD_END = (1062.0, 240.0)
VOUT_END = (1075.0, 240.0)


def _field(**overrides) -> il._Field:
    base = dict(extents=(), bodies=(), pins=(), leads=())
    base.update(overrides)
    return il._Field(**base)


def _lead_overlap(path, lead) -> float:
    return sum(
        il._run_overlap(a, b, lead[0], lead[1]) for a, b in zip(path, path[1:])
    )


def test_a_clean_detour_beats_the_short_run_along_the_lead() -> None:
    """The 700N shape plus one detour: the overlap is not bought with length.

    Both L-shapes of this start/end are the same straight run, which rides
    `C11.1`'s lead for 17 units; only the vertical Z is clear.  Before 700O the
    straight run was T1 (its key was the shortest, so it won inside T1); after
    700O the lead overlap keeps it out of T1 and the Z is the only tier-1
    candidate.
    """
    lead = ("C11.1", (C11_TIP, C11_LEAD_END))
    field = _field(leads=(lead,))
    routed = il._route(C11_TIP, VOUT_END, field, detours=(220.0,))
    assert routed is not None
    path, tier, complaints = routed
    assert tier == 1, (path, tier, complaints)
    assert complaints == []
    assert _lead_overlap(path, lead[1]) == 0.0, (
        f"{path} still rides C11.1's lead; the short straight run won again"
    )
    assert path != [C11_TIP, VOUT_END], path
    assert len(path) > 2, path


def test_with_no_clean_candidate_the_lead_route_is_kept_and_named() -> None:
    """`detours=()`: the straight run is the whole family, so it is *kept*.

    Kept, because a picture with a wire says more than one with a gap — but
    demoted to tier 2 and complained about, with the pin named.  Before 700O
    this returned `tier == 1` with no complaint at all: the silent case the
    batch exists to remove.
    """
    lead = ("C11.1", (C11_TIP, C11_LEAD_END))
    field = _field(leads=(lead,))
    routed = il._route(C11_TIP, VOUT_END, field, detours=())
    assert routed is not None
    path, tier, complaints = routed
    assert path == [C11_TIP, VOUT_END], path
    assert tier == 2, (tier, complaints)
    assert _lead_overlap(path, lead[1]) == 17.0
    assert any("C11.1" in text for text in complaints), complaints
    assert any("wire-on-pin-line" in text for text in complaints), complaints
    assert any("17" in text for text in complaints), complaints


def test_lead_overlap_cannot_promote_a_landing_or_a_pin_hit() -> None:
    """The negative control: the existing tiers still decide these.

    A vertex landing on `CLAMP_B`'s conductor is T2, and running over `R9.2`'s
    tip is T3, whether or not a lead is involved.  A fix that made
    `lead_overlap` the only tier-1 discriminator would return T1 for the landing
    candidate (no lead there) and this test goes red — that is the mutation the
    task book calls 「错误提升 lead 优先级」.
    """
    foreign = [("CLAMP_B", [(50.0, 0.0), (50.0, 100.0)])]
    routed = il._route(
        (0.0, 0.0), (50.0, 50.0), _field(), detours=(), foreign=foreign,
    )
    assert routed is not None
    path, tier, complaints = routed
    assert tier == 2, (path, tier, complaints)
    assert any("CLAMP_B" in text for text in complaints), complaints

    routed = il._route(
        (0.0, 0.0), (100.0, 0.0),
        _field(pins=(("R9.2", (50.0, 0.0)),),
               leads=(("C11.1", ((0.0, 0.0), (17.0, 0.0))),)),
        detours=(),
    )
    assert routed is not None
    path, tier, complaints = routed
    assert tier == 3, (path, tier, complaints)
    assert any("R9.2" in text for text in complaints), complaints
    assert any("C11.1" in text for text in complaints), complaints


def test_a_body_crossing_still_outranks_a_lead_overlap() -> None:
    """`crossings` keeps its tier: a lead overlap may not soften it to T2.

    The run crosses a body *and* rides the lead; both are named, and the body
    crossing keeps the route at T3 exactly as it did before 700O.
    """
    body = (50.0, -5.0, 60.0, 5.0)  # a body the straight run has to cross
    field = _field(
        bodies=(body,), leads=(("C11.1", ((0.0, 0.0), (17.0, 0.0))),),
    )
    routed = il._route((0.0, 0.0), (100.0, 0.0), field, detours=())
    assert routed is not None
    path, tier, complaints = routed
    assert tier == 3, (path, tier, complaints)
    assert any("part body" in text for text in complaints), complaints
    assert any("C11.1" in text for text in complaints), complaints


if __name__ == "__main__":  # pragma: no cover - manual probe
    raise SystemExit(pytest.main([__file__, "-q"]))
