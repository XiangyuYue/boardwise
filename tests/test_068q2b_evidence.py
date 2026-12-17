"""Verify the original verdict and the independently measured copper evidence."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace

import pytest

from boardwise import cli
from boardwise.core.geometry import index_by_net
from boardwise.core.netpath import find_net_path
from boardwise.core import pcbreturn
from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068_span_cases import write_span_cases


@pytest.fixture(scope='module')
def cases(tmp_path_factory):
    return write_span_cases(tmp_path_factory.mktemp('span') / 'inputs')


def measure(board):
    board = replace(board, nets=index_by_net(board.pads, board.tracks, board.vias,
                                            board.pours, board.arcs))
    result = find_net_path(board, 'J1.1', 'J2.1')
    before = result.to_json()
    evidence = pcbreturn.return_evidence(board, result)
    assert result.to_json() == before
    return evidence


def run(source, *flags, start='J1.1'):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(['pcb', 'net-path', str(source), '--from', start, '--to', 'J2.1', *flags])
    assert not err.getvalue()
    return code, json.loads(out.getvalue())


@pytest.mark.parametrize('case,state,via,fill,v1', [
    ('reach', 'fill_dependent', True, [15], [1, 15, 16, 2]),
    ('skip', 'not_proven', None, [15], [1, 16, 2]),
    ('skip_other', 'fill_dependent', True, [15], [1, 15, 2]),
    ('same', 'fill_dependent', False, [1], [1, 16, 2]),
    ('outer', 'not_proven', None, [15], []),
    ('unknown', 'not_proven', None, [15], []),
    ('no_phys', 'not_proven', None, [], [1, 16, 2]),
    ('region', 'not_proven', None, [], [1, 15, 16, 2]),
    ('short', 'not_proven', None, [15], [1, 15, 16, 2]),
    ('track', 'independent', True, [], [1, 15, 16, 2]),
    ('track_skip', 'not_proven', None, [], [1, 16, 2]),
])
def test_two_views_and_original_query(cases, case, state, via, fill, v1):
    exit0, payload = run(cases[case])
    code, opt = run(cases[case], '--return-evidence')
    evidence = opt.pop('returnEvidence')
    assert (code, opt) == (exit0, payload)
    assert code == (3 if case in ('outer', 'unknown') else 0 if case == 'track' else 2)
    assert evidence['schema'] == 'boardwise.pcbReturnEvidence/1'
    assert evidence['state'] == state
    assert evidence['viaDependent'] is via
    assert evidence['fillLayers'] == fill
    assert evidence['vias'][0]['layers'] == v1
    assert evidence['physicalLayers'] == ([1, 16, 2] if case == 'no_phys' else [1, 15, 16, 2])
    assert evidence['without_fill']['same_island'] is (state == 'independent')
    assert evidence['with_fill']['same_island'] is (state != 'not_proven')
    if case == 'no_phys':
        assert any(g['code'] == 'unconfirmed_fill_layer' and g['layer'] == 15
                   for g in evidence['gaps'])
    if case in ('outer', 'unknown'):
        assert payload['verdict'] == 'INDETERMINATE'
        assert evidence['vias'][0]['reason'] == 'via_unused_layer_invalid'
        assert evidence['vias'][0]['excluded'] == ([2] if case == 'outer' else [99])


@pytest.mark.parametrize('bad', [True, '15', 15.0, 15.1, 2, 99, None, {'id': 15}])
def test_bad_span_cannot_prove_a_bridge(cases, bad):
    b = parse_epro2(cases['reach'])
    bad_v1 = replace(b.vias[0], unused_inner_layers=[bad])
    evidence = measure(replace(b, vias=[bad_v1, b.vias[1]]))
    assert evidence['state'] == 'not_proven'
    assert evidence['vias'][0]['layers'] == []
    assert evidence['gaps'][0] == {'code': 'via_unused_layer_invalid', 'id': 'via-v1'}
    assert 'via-v1' not in [name for i in evidence['with_fill']['islands'] for name in i['element_ids']]
    json.dumps(evidence, allow_nan=False)


def test_via_gap_does_not_erase_a_top_layer_witness(cases):
    b = parse_epro2(cases['same'])
    e = measure(replace(b, vias=[replace(b.vias[0], unused_inner_layers=[2]), b.vias[1]]))
    assert (e['state'], e['viaDependent']) == ('fill_dependent', False)
    assert e['vias'][0]['layers'] == [] and e['gaps']
    assert b.vias[0].unused_inner_layers == [15]


def test_physical_order_cannot_be_invented_from_layer_numbers(cases):
    b = parse_epro2(cases['reach'])
    assert measure(replace(b, stackup=b.stackup[::-1]))['physicalLayers'] == [1, 15, 16, 2]
    for stack in ([], b.stackup[1:], b.stackup + [b.stackup[1]],
                  [replace(b.stackup[0], z_index=b.stackup[1].z_index), *b.stackup[1:]]):
        e = measure(replace(b, stackup=stack))
        assert e['state'] == 'not_proven' and e['viaDependent'] is None
        assert e['physicalLayers'] == [] and e['fillLayers'] == []
        assert e['reason'] == 'unconfirmed_stackup'


@pytest.mark.parametrize('change', [dict(via_type='BLIND'), dict(via_type=''),
                                     dict(hole_diameter=24), dict(hole_diameter=0)])
def test_unresolved_or_invalid_barrel(cases, change):
    b = parse_epro2(cases['reach'])
    e = measure(replace(b, vias=[replace(b.vias[0], **change), b.vias[1]]))
    assert e['state'] == 'not_proven' and e['vias'][0]['reason']


def test_unsupported_track_and_direct_pad_contact_do_not_bypass_path_scope(cases):
    b = parse_epro2(cases['reach'])
    for bad in (replace(b.tracks[0], straight=False), replace(b.tracks[0], width=0),
                replace(b.tracks[0], layer_id=99)):
        assert measure(replace(b, tracks=[bad, b.tracks[1]]))['state'] == 'not_proven'
    # Make an endpoint span its former stub and touch the via directly.
    wide = replace(b.pads[0], width=200)
    e = measure(replace(b, pads=[wide, b.pads[1]], tracks=b.tracks[1:]))
    assert e['state'] == 'not_proven' and e['vias'][0]['reason'] == 'pad_via_contact'


def test_refused_endpoint_has_no_supplemental_path(cases):
    old_code, old = run(cases['reach'], start='ABSENT.1')
    code, new = run(cases['reach'], '--return-evidence', start='ABSENT.1')
    e = new.pop('returnEvidence')
    assert new == old and old_code == code == 3
    assert e['state'] == 'not_proven' and e['reason'] == 'unresolved_query'
    assert e['with_fill'] is None and e['viaDependent'] is None


def test_filtering_never_resolves_an_endpoint_collision(cases):
    b = parse_epro2(cases['same'])
    # Discarding a malformed via would hide this collision in the selected view.
    via = replace(b.vias[0], id='J1.1', via_type='')
    e = measure(replace(b, vias=[via, b.vias[1]]))
    assert e['state'] == 'not_proven' and e['reason'] == 'endpoint_ambiguous'
    assert e['with_fill'] is None and e['invalid_endpoint'] == 'start'


def test_report_replays_both_real_commands(tmp_path):
    from tools.review_quality_068_span import run as capture

    root = tmp_path / 'report'
    report = capture(root)
    assert report['counts'] == dict(independent=1, fill_dependent=3, not_proven=7,
                                    via_yes=3, via_no=1, via_unknown=7)
    for row in report['rows']:
        name = row['case']
        original = json.loads((root / f'{name}.path.json').read_bytes())
        extra = json.loads((root / f'{name}.return.json').read_bytes())
        evidence = extra.pop('returnEvidence')
        assert original == extra
        assert row['observed']['state'] == evidence['state']
        assert row['observed']['v1_layers'] == evidence['vias'][0]['layers']
        assert row['observed']['via_dependent'] is evidence['viaDependent']
