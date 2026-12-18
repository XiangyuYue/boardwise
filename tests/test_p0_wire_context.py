"""Exercise the shared reader through actual document containers, not mocked PIN keys."""

import json
import zipfile

import pytest

from boardwise.parsers.schematic import build_schematic_model, collect_page_layout


def _row(kind, uid, **body):
    head = {'type': kind, 'id': uid, 'ticket': 1}
    return json.dumps(head, separators=(',', ':')) + '||' + json.dumps(body) + '|'


def _archive(tmp_path, rows):
    source = tmp_path / 'test.epro2'
    with zipfile.ZipFile(source, 'x') as out:
        out.writestr('page.epru', '\n'.join(rows) + '\n')
    return source


def test_replay_does_not_chain_touching_wires_from_two_sheets(tmp_path):
    rows = []
    for page, start, label in [('a', 10, 'SENSE'), ('b', 20, 'CTRL')]:
        rows += [
            _row('DOCHEAD', page, docType='SCH_PAGE', uuid=page),
            _row('WIRE', 'e1', zIndex=1),
            _row('LINE', 'e2', lineGroup='e1', startX=start, startY=0, endX=start+10, endY=0),
            _row('ATTR', 'e3', parentId='e1', key='NET', value=label),
        ]
    layout = collect_page_layout(_archive(tmp_path, rows))
    assert sorted((run.group, run.net, sorted(run.points)) for run in layout.wires) == [
        ('e1', 'CTRL', [(20, 0), (30, 0)]), ('e1', 'SENSE', [(10, 0), (20, 0)]),
    ]


@pytest.mark.parametrize(('parent', 'archive_nc', 'folder_nc'), [
    ('c-e11', True, False), ('c-e42', False, True), ('c-e99', False, False),
])
def test_nc_requires_the_container_pin_key_not_a_union_of_both_spellings(
    tmp_path, parent, archive_nc, folder_nc,
):
    rows = [
        _row('DOCHEAD', 'lib', docType='SYMBOL', uuid='lib'),
        _row('PIN', 'e42', x=0, y=0, zIndex=11),
        _row('ATTR', 'num', parentId='e42', key='Pin Number', value='3'),
        _row('DOCHEAD', 'p', docType='SCH_PAGE', uuid='p'),
        _row('COMPONENT', 'c', x=20, y=10, zIndex=1, partId='sw'),
        _row('ATTR', 'ref', parentId='c', key='Designator', value='SW1'),
        _row('ATTR', 'sym', parentId='c', key='Symbol', value='lib'),
        _row('ATTR', 'nc', parentId=parent, key='NO_CONNECT', value='true'),
    ]
    folder = tmp_path / 'project'
    page = folder / 'sch' / 'Schematic1' / 'P1.esch2'
    page.parent.mkdir(parents=True)
    (folder / 'project.eprj3').write_text(json.dumps({'name': 'project', 'format': 'folder'}),
                                         encoding='utf-8')
    page.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    for source, nc in [(_archive(tmp_path, rows), archive_nc), (folder, folder_nc)]:
        model = build_schematic_model(source)
        pin, = model.components['SW1'].pins
        assert pin.number == '3'
        assert (pin.net is None) is nc
        # A foreign key is not proof of NC, nor evidence of connection to any other pin.
        if not nc:
            assert model.nets[pin.net].pins == [('SW1', '3')]
