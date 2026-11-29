"""657: two `flaggroups` contracts the 638 audit found unpinned, and one audit helper.

638A-03 — ``reach=math.inf`` used to join seats with **no legal run at all**:
``inf <= inf`` is true, so the club rule's "unreachable never joins" held only
while the reach was finite. The tests below pin the branch identity on the same
input the audit used: A–B = 40, B–C = 40, A–C = ∞, ``reach=∞``. The reachable
pair stays one group, the unreachable seat stays outside it, and — the other
half of the same line — a *finite* run still joins under ``reach=∞``, so the
fix narrows the rule to unreachable runs rather than switching ∞ off.

638A-08 — the parallel-branch key used to be ``"\\x1f".join(...)`` on the
assumption that net and part ids carry no U+001F. They are the document's own
text, and the audit's pair ``("A", "B\\x1fC", "")`` / ``("A", "B", "C\\x1f")``
spelled one key, putting two different circuits on one flag. The tests pin the
framed spelling of both triples literally, and that the two keys no longer
merge.

`group_pairs` — the audit's raw material. It reports the pair a group **claims**
and the freshly measured cost, never a verdict: a pair that no longer has a run
is reported with ``math.inf`` rather than dropped (filtering it would hide the
evidence the audit reads), it never pairs across groups, and empty or singleton
input has nothing to pair. `test_the_audit_pairs_of_a_fixed_partition_are_all_-
reachable` closes the loop: after 638A-03, no partition the grouper returns can
contain an unreachable pair.
"""

from __future__ import annotations

import math

import pytest

from boardwise.engines import flaggroups


def _seat(member: str, point: tuple[float, float], share: str = flaggroups.SHARE_CHAIN):
    return flaggroups.FlagCandidate(member=member, point=point, share=share)


def _names(groups) -> list[list[str]]:
    return [[candidate.member for candidate in group] for group in groups]


def _table_distance(table: dict[tuple[str, str], float], points: dict[str, tuple[float, float]]):
    """Distance by member name, so a test states the run it means."""
    where = {point: name for name, point in points.items()}

    def distance(start, end):
        left, right = where[start], where[end]
        return table.get((left, right), table.get((right, left)))

    return distance


# ---------------------------------------------------------------- 638A-03


def test_an_infinite_reach_never_joins_two_unreachable_seats():
    """The audit's own pair: no legal run, a generous ∞ reach, still two flags."""
    points = {"A.1": (0.0, 0.0), "B.1": (40.0, 0.0)}
    distance = _table_distance({("A.1", "B.1"): math.inf}, points)

    groups = flaggroups.group_flag_candidates(
        [_seat("A.1", points["A.1"]), _seat("B.1", points["B.1"])],
        distance,
        math.inf,
    )
    assert _names(groups) == [["A.1"], ["B.1"]], groups


def test_a_finite_run_still_joins_under_an_infinite_reach():
    """The fix is about ``∞``, not about refusing every infinite reach."""
    points = {"A.1": (0.0, 0.0), "B.1": (40.0, 0.0)}
    distance = _table_distance({("A.1", "B.1"): 40.0}, points)

    groups = flaggroups.group_flag_candidates(
        [_seat("A.1", points["A.1"]), _seat("B.1", points["B.1"])],
        distance,
        math.inf,
    )
    assert _names(groups) == [["A.1", "B.1"]], groups


def test_an_unreachable_seat_is_not_pulled_into_a_reachable_pair():
    """A–B 40, B–C 40, A–C ∞: the pair keeps together, C does not ride along."""
    points = {"A": (0.0, 0.0), "B": (40.0, 0.0), "C": (200.0, 0.0)}
    distance = _table_distance(
        {("A", "B"): 40.0, ("B", "C"): 40.0, ("A", "C"): math.inf}, points
    )
    candidates = [_seat(name, point) for name, point in points.items()]

    # Under an infinite reach the two reachable seats are one group and the
    # unreachable one is alone — precisely the branch identity 638A-03 broke.
    groups = flaggroups.group_flag_candidates(candidates, distance, math.inf)
    assert _names(groups) == [["A", "B"], ["C"]], groups

    # A finite reach answers the same way here: the fix may not widen a split
    # that the finite rule already made.
    finite = flaggroups.group_flag_candidates(candidates, distance, 100.0)
    assert _names(finite) == [["A", "B"], ["C"]], finite


def test_the_audit_pairs_of_a_fixed_partition_are_all_reachable():
    """638A-03's contract, stated by the audited pairs the grouper produces."""
    points = {"A": (0.0, 0.0), "B": (40.0, 0.0), "C": (200.0, 0.0)}
    distance = _table_distance(
        {("A", "B"): 40.0, ("B", "C"): 40.0, ("A", "C"): math.inf}, points
    )
    groups = flaggroups.group_flag_candidates(
        [_seat(name, point) for name, point in points.items()], distance, math.inf
    )
    assert flaggroups.group_pairs(groups, distance, math.inf) == (("A", "B", 40.0),)


# ---------------------------------------------------------------- 638A-08


def test_a_unit_separator_inside_a_name_cannot_make_two_keys_one():
    """The audit's collision pair, pinned by the framed spelling of each key."""
    left = flaggroups.share_branch_return("A", "B\x1fC", "")
    right = flaggroups.share_branch_return("A", "B", "C\x1f")
    assert left == "branch-return:1:A:3:B\x1fC:0:"
    assert right == "branch-return:1:A:1:B:2:C\x1f"
    assert left != right

    # Two different circuits, therefore two flags — the exact merge 638A-08
    # produced on the same two candidates.
    groups = flaggroups.group_flag_candidates(
        [
            _seat("C1.2", (0.0, 0.0), left),
            _seat("C2.2", (10.0, 0.0), right),
        ],
        lambda _start, _end: 10.0,
        100.0,
    )
    assert _names(groups) == [["C1.2"], ["C2.2"]], groups


def test_the_ordinary_branch_key_is_a_spelling_of_its_triple_only():
    """The external meaning is unchanged: same circuit, same key; other, other."""
    key = flaggroups.share_branch_return("USB1", "+5V", "GND")
    assert key == "branch-return:4:USB1:3:+5V:3:GND"
    assert key == flaggroups.share_branch_return("USB1", "+5V", "GND")
    assert key != flaggroups.share_branch_return("USB1", "CC1", "GND")
    assert key != flaggroups.share_branch_return("USB1", "CC2", "GND")
    assert key != flaggroups.share_branch_return("U1", "+5V", "GND")
    assert key not in (flaggroups.SHARE_ALONE, flaggroups.SHARE_CHAIN)

    # ... and the two seats it names do share one flag.
    groups = flaggroups.group_flag_candidates(
        [
            _seat("C1.2", (0.0, 0.0), key),
            _seat("C2.2", (10.0, 0.0), key),
        ],
        lambda _start, _end: 10.0,
        100.0,
    )
    assert _names(groups) == [["C1.2", "C2.2"]], groups


# ---------------------------------------------------------------- group_pairs


def test_group_pairs_reports_each_claimed_pair_with_its_measured_run():
    """One tuple per unordered pair **inside** a group, in group order."""
    points = {
        "A": (0.0, 0.0),
        "B": (30.0, 0.0),
        "C": (0.0, 40.0),
        "D": (9.0, 9.0),
        "E": (9.0, 9.0),
    }
    calls: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def distance(start, end):
        calls.append((start, end))
        return abs(start[0] - end[0]) + abs(start[1] - end[1])

    groups = [
        [_seat("A", points["A"]), _seat("B", points["B"]), _seat("C", points["C"])],
        [_seat("D", points["D"]), _seat("E", points["E"])],
        [_seat("F", (99.0, 99.0))],
    ]
    pairs = flaggroups.group_pairs(groups, distance, 100.0)
    assert pairs == (
        ("A", "B", 30.0),
        ("A", "C", 40.0),
        ("B", "C", 70.0),
        ("D", "E", 0.0),
    ), pairs
    # A, C never appear together though both are in the same group's page;
    # D/E are never paired with A/B/C, and the singleton asks nobody.
    assert len(calls) == 4, calls


def test_group_pairs_reports_an_unreachable_pair_as_infinite_rather_than_dropping_it():
    """The audit needs the measurement, not a filtered pass: ∞ is the evidence."""
    groups = [[_seat("A", (0.0, 0.0)), _seat("B", (100.0, 0.0))]]
    pairs = flaggroups.group_pairs(groups, lambda _start, _end: math.inf, 10_000.0)
    assert pairs == (("A", "B", math.inf),), pairs


def test_group_pairs_has_nothing_to_pair_for_empty_or_singleton_input():
    calls: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def distance(start, end):
        calls.append((start, end))
        return 0.0

    assert flaggroups.group_pairs((), distance, 100.0) == ()
    assert flaggroups.group_pairs([[_seat("A", (0.0, 0.0))]], distance, 100.0) == ()
    assert calls == []
