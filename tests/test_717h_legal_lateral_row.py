"""717H (stopped): the S-22 lateral flag row stays inside FLAG_LEAD_LIMIT.

The 717H delivery attempt first added a farther outward rung for
``_lateral_flag_lead`` (C5.1 flag at y=655, 70 units from the pin).  Review
refused it: ``FLAG_LEAD_LIMIT = 60`` is the ceiling for *every* flag lead, and
the comment for it explicitly drops the ``4 * FLAG_LEAD`` rung.  That rung was
reverted together with the production change; this file pins the two facts a
future fix must not break while the explicit BOOT0_N compile remains stopped
at 0 candidates:

* a lateral lead is only tried at the requested anchor, so a ``fits`` ruler
  that accepts nothing inside ``FLAG_LEAD_LIMIT`` returns ``None`` instead of
  wandering to a farther rung;
* the existing guards on the requested-anchor path still hold: S-22's first
  leg along the pin's own outward axis, and the foreign pin-wall refusal.

No MCU integration test is kept here: with the cap enforced the original MCU
auto path still falls back to the unlabeled three-bend wire and the explicit
BOOT0_N path still has 0 candidates (captured red by the existing 717G/717F
tests), so a green integration assertion would be a false claim.
"""

from types import SimpleNamespace

from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines.drawapply import load_library

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def _generic_lateral(fits, foreign=False):
    flag_profile = load_library(FIXTURE)["PWR-OUT"]
    own = SymbolProfile(
        symbol_ref="TL", title="TL", body=(-10.0, -10.0, 10.0, 10.0),
        pins=[SymbolPin(number="1", tip=(40.0, 0.0), name="1",
                        direction="down", length=5.0)],
    )
    profiles = {"P1": own}
    poses = {"P1": SymbolPose(0, False)}
    origins = {"P1": (0.0, 0.0)}
    if foreign:
        other = SymbolProfile(
            symbol_ref="TF", title="TF", body=(0.0, 20.0, 0.0, 20.0),
            pins=[SymbolPin(number="2", tip=(42.5, 0.0), name="2",
                            direction="down", length=20.0)],
        )
        profiles["F1"] = other
        poses["F1"] = SymbolPose(0, False)
        origins["F1"] = (0.0, 0.0)
    ctx = SimpleNamespace(profile=lambda part_id: profiles[part_id])
    placed = SimpleNamespace(poses=poses, origins=origins)
    router = dc._Router(
        grid=5.0, residue=(0.0, 0.0), boxes=[],
        bounds=(0.0, 0.0, 500.0, 500.0),
    )
    return dc._lateral_flag_lead(
        ctx, placed, "SIG", flag_profile, "P1.1", (40.0, 0.0),
        (40.0, 60.0), 1.0, router, set(), [], (),
        fits,
    )


def test_generic_lateral_stays_at_requested_anchor_within_flag_lead_limit():
    # Positive: a fits ruler inside the limit selects the ordinary three-leg
    # S-22 shape at the requested anchor (60 units from the pin, the limit),
    # first leg along the pin's own outward axis for one grid step.
    selected = _generic_lateral(lambda anchor, _hang: anchor[1] >= 60.0)
    assert selected is not None
    anchor, lead = selected
    assert lead == ((40.0, 0.0), (40.0, 5.0), (45.0, 5.0), (45.0, 60.0)), lead
    assert anchor == (45.0, 60.0)
    assert abs(anchor[1] - 0.0) <= dc.FLAG_LEAD_LIMIT


def test_generic_lateral_never_wanders_past_flag_lead_limit():
    # Counterexample: the requested anchor is at the limit (60) and the ruler
    # only accepts anchors strictly beyond it.  No farther rung may be probed:
    # the selector must return None rather than a lead over FLAG_LEAD_LIMIT.
    selected = _generic_lateral(lambda anchor, _hang: anchor[1] > dc.FLAG_LEAD_LIMIT)
    assert selected is None


def test_generic_lateral_still_refuses_foreign_pin_wall_at_requested_anchor():
    # Existing guard: with a foreign drawn pin lead at x=42.5 every rightward
    # lateral candidate's middle leg crosses it, so none is selected.
    selected = _generic_lateral(
        lambda anchor, _hang: anchor[1] >= 60.0 and anchor[0] > 40.0,
        foreign=True,
    )
    assert selected is None
