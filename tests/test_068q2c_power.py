"""068Q2c independent expectations for the review-owned power-loop core.

The nine inputs are Q1d's frozen synthetic archives, written into a throwaway
directory; this file never reads a real project, ``outputs/review/068q3`` or
the holdout set. Every assertion goes through the current public parser
(:func:`boardwise.parsers.epru.parse_epro2`) and the public core entry point
(:func:`boardwise.core.pcbpower.analyze_power_loop`).

What is pinned, and why:

* ``nominal`` has a *main* loop of the three 80-mil supply tracks plus the
  100-mil return track, and a separate zero-current sense branch of the 8-mil
  tap. The tap is **not** a main-loop bottleneck and does not enter its DC
  resistance.
* narrowing the tap (``thin_tap``) leaves the main loop and its DC estimate
  byte-for-byte unchanged; narrowing a supply or return track moves the
  narrowest segment and changes the DC estimate.
* missing ``current_a`` keeps the resistance but withholds drop/loss; missing
  ``copper_um`` withholds all three; a broken supply or return leg keeps the
  declared gap instead of inventing a loop or a loss.
* renaming, splitting and reversing the same copper proves the estimate is
  measured from the board, not replayed from Q1d's track ids; a different
  current and copper thickness scale the three DC values as physics says.
* the negative controls refuse to turn an extra bypass, a cross-net contact,
  a non-zero/missing sense current or malformed conditions into a plausible
  estimate: the core raises ``ValueError`` or returns ``state="partial"`` with
  no loop and no DC numbers.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from boardwise.core.geometry import Point, TrackSegment
from boardwise.core.pcbpower import analyze_power_loop
from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068_power_cases import CASES, SCENARIO, write_cases

#: Nominal loop: 5 + 5 + 5 squares on supply and 12 on return, at 35 µm.
NOMINAL_DC = dict(
    resistance_mohm=13.2994285714,
    drop_mv=39.8982857143,
    loss_mw=119.694857143,
)

LOOP_IDS = ['feed-in', 'feed-neck', 'feed-out', 'return']


@pytest.fixture(scope='module')
def cases(tmp_path_factory):
    """All nine archives and their paired condition JSON, in a temp directory."""
    directory = tmp_path_factory.mktemp('q2c') / 'cases'
    write_cases(directory)
    return directory


def board_for(cases, name: str):
    return parse_epro2(cases / f'{name}.epro2')


def conditions_for(cases, name: str) -> dict:
    return json.loads((cases / f'{name}.json').read_text(encoding='utf-8'))


def analyze(cases, name: str, conditions: dict | None = None, board=None) -> dict:
    """One call through the public core API, optionally on mutated copper."""
    chosen = board if board is not None else board_for(cases, name)
    scenario = conditions_for(cases, name) if conditions is None else conditions
    return analyze_power_loop(chosen, scenario)


def mutated(board, tracks):
    """A board with ``tracks`` and a rebuilt net index (a stale index would lie)."""
    return replace(board, tracks=tracks, nets={})


def assert_partial_without_estimate(result: dict) -> None:
    """The shared contract for a gap: partial, no loop, no DC numbers."""
    assert result['state'] == 'partial'
    assert result['loop'] is None
    assert result['branch'] is None
    assert all(value is None for value in result['dc'].values())


def test_all_nine_controls_are_analyzed(cases):
    assert len(CASES) == 9
    for name in CASES:
        assert (cases / f'{name}.epro2').is_file()
        assert (cases / f'{name}.json').is_file()
        result = analyze(cases, name)
        assert result['schema'] == 'boardwise.pcbPowerLoop/1'
        assert set(result['paths']) == {'supply', 'sense', 'return'}
        for path in result['paths'].values():
            assert path['schema'] == 'boardwise.pcbNetPath/1'
            assert path['query']['from']['ref'] and path['query']['to']['ref']
        assert isinstance(result['gaps'], list)
        assert all(isinstance(gap, str) for gap in result['gaps'])
        assert result['assumptions']


def test_nominal_loop_and_the_separate_sense_branch(cases):
    result = analyze(cases, 'nominal')

    assert result['state'] == 'estimated'
    assert result['gaps'] == []
    assert result['conditions']['current_a'] == 3
    assert result['conditions']['copper_um'] == 35
    assert result['conditions']['sense_current_a'] == 0

    for role, pair in [('supply', ('J1', 'J2')), ('sense', ('J1', 'TP1')),
                       ('return', ('J3', 'J4'))]:
        path = result['paths'][role]
        assert path['verdict'] == 'CONNECTED'
        assert [path['query'][key]['ref'] for key in ('from', 'to')] == list(pair)
        assert path['path'] and not path['errors'] and not path['unknown']

    loop = result['loop']
    assert loop['width_mil'] == 80
    assert set(loop['narrowest']) == {'feed-in', 'feed-neck', 'feed-out'}
    segments = {segment['id']: segment for segment in loop['segments']}
    assert set(segments) == set(LOOP_IDS)
    assert segments['return']['role'] == 'return'
    assert all(segments[ident]['role'] == 'supply'
               for ident in ('feed-in', 'feed-neck', 'feed-out'))
    assert {segment['width_mil'] for segment in segments.values()} == {80.0, 100.0}
    assert segments['return']['width_mil'] == 100
    assert segments['return']['length_mil'] == pytest.approx(1200)
    assert [segments[ident]['length_mil'] for ident in
            ('feed-in', 'feed-neck', 'feed-out')] == pytest.approx([400, 400, 400])
    assert 'sense-tap' not in segments

    branch = result['branch']
    assert branch['width_mil'] == 8
    assert branch['narrowest'] == ['sense-tap']
    assert [segment['id'] for segment in branch['segments']] == ['sense-tap']
    assert branch['segments'][0]['role'] == 'sense'
    assert branch['segments'][0]['length_mil'] == pytest.approx(400)

    assert result['dc'] == pytest.approx(NOMINAL_DC)


def test_the_tap_belongs_to_sense_and_never_to_the_main_loop(cases):
    nominal = analyze(cases, 'nominal')
    thin = analyze(cases, 'thin_tap')

    assert thin['state'] == 'estimated' and thin['gaps'] == []
    assert thin['loop'] == nominal['loop']
    assert thin['dc'] == nominal['dc']
    assert thin['branch']['width_mil'] == 4
    assert [segment['id'] for segment in thin['branch']['segments']] == ['sense-tap']
    # The narrowed tap remains visible in its own path, not as a loop segment.
    assert 'sense-tap' in [row['id'] for row in thin['paths']['sense']['path']]
    assert 'sense-tap' not in [row['id'] for row in thin['loop']['segments']]


@pytest.mark.parametrize('name,ident,loss', [
    ('main_neck', 'feed-neck', 186.192),
    ('moved_neck', 'feed-out', 186.192),
    ('return_neck', 'return', 332.485714286),
])
def test_narrowing_a_main_segment_moves_the_neck_and_the_loss(cases, name, ident, loss):
    result = analyze(cases, name)
    assert result['state'] == 'estimated' and result['gaps'] == []

    loop = result['loop']
    assert loop['width_mil'] == 20
    assert loop['narrowest'] == [ident]
    segment, = [row for row in loop['segments'] if row['id'] == ident]
    assert segment['width_mil'] == 20
    assert segment['role'] == ('return' if ident == 'return' else 'supply')
    assert result['dc']['loss_mw'] == pytest.approx(loss)
    assert result['dc']['drop_mv'] == pytest.approx(loss / 3)
    # The rest of the loop is untouched: only the named segment became narrow.
    widths = {row['id']: row['width_mil'] for row in loop['segments']}
    assert [row for row in widths.values() if row == 20] == [20]
    assert result['branch']['width_mil'] == 8


def test_missing_current_keeps_resistance_only(cases):
    result = analyze(cases, 'no_current')
    assert result['state'] == 'partial'
    assert 'current_a' in result['gaps']
    assert result['conditions'].get('current_a') is None
    assert result['loop'] == analyze(cases, 'nominal')['loop']
    assert result['dc']['resistance_mohm'] == pytest.approx(
        NOMINAL_DC['resistance_mohm'])
    assert result['dc']['drop_mv'] is None
    assert result['dc']['loss_mw'] is None
    assert result['branch']['width_mil'] == 8


def test_missing_thickness_withholds_every_dc_number(cases):
    result = analyze(cases, 'no_thickness')
    assert result['state'] == 'partial'
    assert 'copper_um' in result['gaps']
    assert result['conditions'].get('copper_um') is None
    assert result['loop'] == analyze(cases, 'nominal')['loop']
    assert result['dc'] == dict(resistance_mohm=None, drop_mv=None, loss_mw=None)
    assert result['branch']['width_mil'] == 8


@pytest.mark.parametrize('name,role', [('gap', 'supply'), ('return_gap', 'return')])
def test_one_broken_leg_keeps_the_gap_and_fabricates_nothing(cases, name, role):
    result = analyze(cases, name)
    path = result['paths'][role]
    assert path['verdict'] == 'NOT_PROVEN'
    assert path['path'] == [] and path['hopCount'] == 0
    assert_partial_without_estimate(result)
    assert role in result['gaps']
    # The other two declared legs are still proven; the gap is not contagious.
    for other in ({'supply', 'sense', 'return'} - {role}):
        assert result['paths'][other]['verdict'] == 'CONNECTED'
        assert result['paths'][other]['path']


def test_renamed_split_reversed_copper_scales_with_declared_quantities(cases):
    """The estimate follows the board, not Q1d's ids, order or direction."""
    board = board_for(cases, 'nominal')
    tracks = [
        TrackSegment(id='A1', net='VBUS', layer_id=1,
                     start=Point(0.0, 0.0), end=Point(200.0, 0.0), width=80.0),
        TrackSegment(id='A2', net='VBUS', layer_id=1,
                     start=Point(200.0, 0.0), end=Point(400.0, 0.0), width=80.0),
        TrackSegment(id='N1', net='VBUS', layer_id=1,
                     start=Point(800.0, 0.0), end=Point(400.0, 0.0), width=80.0),
        TrackSegment(id='O1', net='VBUS', layer_id=1,
                     start=Point(1200.0, 0.0), end=Point(800.0, 0.0), width=80.0),
        TrackSegment(id='S1', net='VBUS', layer_id=1,
                     start=Point(400.0, 400.0), end=Point(400.0, 0.0), width=8.0),
        TrackSegment(id='R1', net='GND', layer_id=1,
                     start=Point(0.0, -500.0), end=Point(1200.0, -500.0),
                     width=100.0),
    ]
    conditions = dict(SCENARIO, current_a=6, copper_um=70)
    result = analyze(cases, 'nominal', conditions, board=mutated(board, tracks))

    assert result['state'] == 'estimated' and result['gaps'] == []
    loop = result['loop']
    assert {segment['id'] for segment in loop['segments']} == {
        'A1', 'A2', 'N1', 'O1', 'R1'}
    assert not {segment['id'] for segment in loop['segments']} & set(LOOP_IDS)
    lengths = {segment['id']: segment['length_mil'] for segment in loop['segments']}
    assert lengths == pytest.approx(
        {'A1': 200, 'A2': 200, 'N1': 400, 'O1': 400, 'R1': 1200})
    assert loop['width_mil'] == 80
    assert set(loop['narrowest']) == {'A1', 'A2', 'N1', 'O1'}
    # 27 squares at 70 µm and 6 A: half the nominal resistance, double the loss.
    assert result['dc']['resistance_mohm'] == pytest.approx(6.64971428571)
    assert result['dc']['drop_mv'] == pytest.approx(39.8982857143)
    assert result['dc']['loss_mw'] == pytest.approx(239.389714286)
    assert result['branch']['width_mil'] == 8


def test_non_zero_sense_current_suppresses_both_loops(cases):
    conditions = dict(SCENARIO, sense_current_a=0.5)
    result = analyze(cases, 'nominal', conditions)
    assert_partial_without_estimate(result)
    assert 'sense_current_a' in result['gaps']


def test_missing_sense_current_suppresses_both_loops(cases):
    conditions = dict(SCENARIO)
    del conditions['sense_current_a']
    result = analyze(cases, 'nominal', conditions)
    assert_partial_without_estimate(result)
    assert 'sense_current_a' in result['gaps']


def test_an_extra_bypass_cannot_silently_widen_the_loop(cases):
    """A second same-net route must not replace the declared series witness."""
    board = board_for(cases, 'nominal')
    bypass = TrackSegment(
        id='bypass', net='VBUS', layer_id=1,
        start=Point(0.0, 0.0), end=Point(1200.0, 0.0), width=200.0)
    result = analyze(cases, 'nominal', dict(SCENARIO),
                     board=mutated(board, [*board.tracks, bypass]))

    assert_partial_without_estimate(result)
    assert 'supply' in result['gaps']


def test_a_cross_net_contact_never_merges_the_two_legs(cases):
    """VBUS copper touching the GND pad must not become a GND witness."""
    board = board_for(cases, 'nominal')
    contact = TrackSegment(
        id='cross-net', net='VBUS', layer_id=1,
        start=Point(0.0, 0.0), end=Point(1200.0, -500.0), width=80.0)
    result = analyze(cases, 'nominal', dict(SCENARIO),
                     board=mutated(board, [*board.tracks, contact]))

    assert_partial_without_estimate(result)
    assert 'supply' in result['gaps']
    # Neither declared path borrows a row from the other net.
    for role, net in [('supply', 'VBUS'), ('return', 'GND')]:
        rows = [row for row in result['paths'][role]['path']
                if row.get('kind') in ('pad', 'track')]
        assert rows and all(row.get('net') == net for row in rows)


@pytest.mark.parametrize('field,value', [
    ('current_a', True),
    ('current_a', 0),
    ('current_a', 10**400),
    ('current_a', 1e200),
    ('current_a', -3),
    ('current_a', float('nan')),
    ('current_a', float('inf')),
    ('copper_um', False),
    ('copper_um', 0),
    ('copper_um', 1e-320),
    ('copper_um', -35),
    ('copper_um', float('-inf')),
    ('sense_current_a', '0'),
    ('sense_current_a', -0.1),
])
def test_malformed_numbers_are_refused_before_any_estimate(cases, field, value):
    conditions = dict(SCENARIO)
    conditions[field] = value
    with pytest.raises(ValueError):
        analyze(cases, 'nominal', conditions)


@pytest.mark.parametrize('change', [
    {'unknown_field': 1},
    {'supply': ['J1.1']},
    {'supply': 'J1.1'},
])
def test_unknown_or_malformed_conditions_are_refused(cases, change):
    conditions = dict(SCENARIO)
    conditions.update(change)
    with pytest.raises(ValueError):
        analyze(cases, 'nominal', conditions)


def test_a_duplicate_endpoint_is_a_gap_not_a_measurement(cases):
    conditions = dict(SCENARIO)
    conditions['return'] = ['J3.1', 'J3.1']
    result = analyze(cases, 'nominal', conditions)
    assert_partial_without_estimate(result)
    assert 'return' in result['gaps']


def test_repeat_calls_are_byte_stable_and_never_emit_nan(cases):
    first = analyze(cases, 'nominal')
    second = analyze(cases, 'nominal')
    encode = lambda value: json.dumps(  # noqa: E731 - one local spelling
        value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode('utf-8')
    assert encode(first) == encode(second)

    untouched = conditions_for(cases, 'nominal')
    before = copy.deepcopy(untouched)
    result = analyze(cases, 'nominal', untouched)
    assert untouched == before
    assert json.dumps(result, allow_nan=False)


def test_a_touching_return_is_a_short_not_a_complete_loop(cases):
    """Move the whole GND leg to y=-40: every leg still walks, but they touch.

    The supply pads at y=0 are 60 mil tall and the return track is 100 mil
    wide, so at y=-40 the two declared nets physically overlap. Each query is
    still CONNECTED on its own; the short is precisely what a loop estimate
    must not hide.
    """
    board = board_for(cases, 'nominal')
    pads = [
        replace(pad, y=-40.0) if pad.component in ('J3', 'J4') else pad
        for pad in board.pads
    ]
    tracks = [
        replace(track, start=Point(track.start.x, -40.0),
                end=Point(track.end.x, -40.0))
        if track.net == 'GND' else track
        for track in board.tracks
    ]
    result = analyze(cases, 'nominal', dict(SCENARIO),
                     board=replace(board, pads=pads, tracks=tracks, nets={}))

    for role in ('supply', 'sense', 'return'):
        assert result['paths'][role]['verdict'] == 'CONNECTED'
        assert result['paths'][role]['path']
    assert_partial_without_estimate(result)


def test_the_sense_leg_must_start_at_the_supply_source(cases):
    """A Kelvin tap from the load end is not the declared source-side branch."""
    conditions = dict(SCENARIO, sense=['J2.1', 'TP1.1'])
    result = analyze(cases, 'nominal', conditions)
    assert result['paths']['sense']['verdict'] == 'CONNECTED'
    assert_partial_without_estimate(result)
    assert 'sense' in result['gaps']


@pytest.mark.parametrize('role', ['supply', 'sense', 'return'])
def test_missing_role_preserves_the_other_queries(cases, role):
    declared = {k: v for k, v in SCENARIO.items() if k != role}
    result = analyze(cases, 'nominal', declared)
    assert_partial_without_estimate(result)
    assert role in result['gaps'] and result['paths'][role] is None
    assert sum(bool(p and p['verdict'] == 'CONNECTED') for p in result['paths'].values()) == 2


def test_path_overlap_does_not_prove_series_geometry(cases):
    board = board_for(cases, 'nominal')
    first, *other = board.tracks
    for altered in (
        replace(board, stackup=[]),
        replace(board, pads=[replace(board.pads[0], hole_diameter=10), *board.pads[1:]], nets={}),
        mutated(board, [replace(first, start=Point(20, 0)), *other]),
        mutated(board, [replace(first, end=Point(400.0000005, 0)), *other]),
        mutated(board, [*board.tracks, replace(first, net='OTHER', id='third-net')]),
    ):
        result = analyze_power_loop(altered, SCENARIO)
        assert all(p['verdict'] == 'CONNECTED' for p in result['paths'].values())
        assert_partial_without_estimate(result)


def test_width_and_resistance_use_original_unrounded_geometry(cases):
    board = board_for(cases, 'nominal')
    first, *other = board.tracks
    for width in (79.9999999, 1e-8):
        altered = mutated(board, [replace(first, width=width), *other])
        result = analyze_power_loop(altered, SCENARIO)
        assert result['loop']['narrowest'] == [first.id]
        assert result['loop']['width_mil'] == width
        assert result['dc']['resistance_mohm'] == pytest.approx((400 / width + 22) * 17.24 / 35)
