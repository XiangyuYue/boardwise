"""A named read-only board view is not a project-scoped identity grant."""

import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.circuitsemantics import compile_semantics
from boardwise.core.model import BoardModel, BoardRef, Component, Net, Pin, ProjectModel
from boardwise.core.netlist import BoardSelectionError, NetlistView, project_netlist_view


def _board(uid, rail):
    return BoardModel(
        board=BoardRef(uuid=uid, title=uid, page_uuids=(uid + '-sheet',)),
        components={'R1': Component(uid='res', designator='R1', pins=[
            Pin(number='1', name='A', net=rail), Pin(number='2', name='B', net='GND'),
        ])},
        nets={rail: Net(name=rail, pins=[('R1', '1')]),
              'GND': Net(name='GND', pins=[('R1', '2')])},
        cross_board_designators={'R1': ['a', 'b']},
    )


def test_uuid_narrows_the_query_not_the_model_or_other_views():
    a, b = _board('a', 'VCC'), _board('b', 'AVDD')
    project = ProjectModel(boards=[a, b])
    default = NetlistView.from_model(b)
    for model in (project, b):
        scoped, identity = project_netlist_view(model, 'b')
        assert identity == {'uuid': 'b', 'title': 'b', 'pageUuids': ['b-sheet']}
        assert scoped.source is b
        assert scoped.ambiguous_designators() == ()
        assert scoped.net_of('R1', '1') == 'AVDD'
        before, after = [compile_semantics(v).as_dict() for v in (default, scoped)]
        assert before['relations']['two_pin'] == []
        assert len(after['relations']['two_pin']) == 1
        assert after['unknowns'] == []
        for field in ('pins', 'parts', 'nets', 'unconnected'):
            assert before[field] == after[field]
    assert project.repeated_designators() == b.repeated_designators() == ['R1']
    assert b.cross_board_designators == {'R1': ['a', 'b']}
    assert default.ambiguous_designators() == ('R1',)
    assert project_netlist_view(b)[0].ambiguous_designators() == ('R1',)
    assert project_netlist_view(ProjectModel(boards=[b]))[0].ambiguous_designators() == ('R1',)


@pytest.mark.parametrize('on_same_page', [True, False])
def test_local_conflict_is_retained_even_when_the_name_is_also_cross_board(on_same_page):
    b = _board('b', 'AVDD')
    if on_same_page:
        b.duplicate_designators = ['R1']
    else:
        b.cross_page_designators = {'R1': ['p1', 'p2']}
    b.unproven_nets = {'AVDD': ('p1', 'p2')}
    view, _ = project_netlist_view(ProjectModel(boards=[_board('a', 'VCC'), b]), 'b')
    assert view.ambiguous_designators() == ('R1',)
    assert view.duplicate_designators() == (('R1',) if on_same_page else ())
    assert view.unproven_nets == b.unproven_nets
    assert compile_semantics(view).as_dict()['relations']['two_pin'] == []


@pytest.mark.parametrize(('uuid', 'kind'), [
    (None, 'multi-board-project'), ('', 'empty-board-flag'),
    ('wrong', 'unknown-board'), ('a', 'ambiguous-board-uuid'),
])
def test_cross_board_collision_never_licenses_a_guess(uuid, kind):
    project = ProjectModel(boards=[_board('a', 'VCC'), _board('a', 'AVDD')])
    with pytest.raises(BoardSelectionError) as exc:
        project_netlist_view(project, uuid)
    assert exc.value.kind == kind


def test_both_cli_consumers_disclose_only_ambiguity_inside_the_requested_board(capsys):
    path = 'tests/fixtures/ProPrj_高速电机控制器_2026-09-16.epro2'
    model, _ = cli._load_model(Path(path), view='schematic')
    board = next(b for b in model.boards if b.board.uuid == '6e067d9e017e2d90')
    assert board.cross_board_designators
    local = sorted(set(board.duplicate_designators) | set(board.cross_page_designators))
    assert set(board.cross_board_designators) - set(local)
    for argv in (['review-net'], ['draw', 'explain']):
        assert cli.main([*argv, path, '--summary', '--board', board.board.uuid]) == 0
        data = json.loads(capsys.readouterr().out)
        assert data['board']['uuid'] == board.board.uuid
        assert data['ambiguousDesignators'] == local
        assert [x['designator'] for x in data['unknowns']
                if x['kind'] == 'ambiguous_designator'] == local
