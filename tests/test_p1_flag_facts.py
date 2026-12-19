"""Native marker identity must agree across net reading, replay and V4 facts."""
import json
import zipfile

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet
from boardwise.engines.v4facts import enrich_circuit_spec, flag_facts_from_board, read_v4_facts
from boardwise.parsers import schematic as s


def row(kind, uid, **body):
    return json.dumps({'type': kind, 'id': uid, 'ticket': 1}) + '||' + json.dumps(body) + '|'


def attr(uid, parent, key, value):
    return row('ATTR', uid, parentId=parent, key=key, value=value)


def save(root, rows, folder=False):
    text = '\n'.join(rows) + '\n'
    if folder:
        page = root / 'sch' / 'Schematic1' / 'P1.esch2'
        page.parent.mkdir(parents=True)
        (root / 'project.eprj3').write_text(json.dumps({'name': 'project', 'format': 'folder'}))
        page.write_text(text, encoding='utf-8')
        return root
    path = root / 'test.epro2'
    with zipfile.ZipFile(path, 'x') as z:
        z.writestr('page.epru', text)
    return path


def library(uid, title, *, part=False):
    attributes = {'Symbol': uid}
    if part:
        attributes['Designator'] = 'R?'
    return [row('DOCHEAD', 'd'+uid, docType='DEVICE', uuid='d'+uid),
            row('META', 'meta', title=title, attributes=attributes),
            row('DOCHEAD', uid, docType='SYMBOL', uuid=uid),
            row('META', 'meta', title=title), row('PIN', 'p1', x=0, y=0, zIndex=1),
            attr('num', 'p1', 'Pin Number', '1')]


def placed(uid, symbol, x, *, name='', gnn='', ref='', explicit=True):
    fields = {'Device': 'd'+symbol, 'Name': name, 'Global Net Name': gnn}
    if explicit:
        fields['Symbol'] = symbol
    if ref:
        fields['Designator'] = ref
    return [row('COMPONENT', uid, x=x, y=20, zIndex=x, partId=uid+'-part'),
            *[attr(uid+str(i), uid, key, value) for i, (key, value) in enumerate(fields.items())]]


@pytest.mark.parametrize('folder', [False, True])
def test_flags_are_the_same_placed_facts_in_all_consumers(tmp_path, folder):
    rows = library('g', 'Ground-GND_1') + library('r', 'Ordinary-part', part=True)
    rows += library('port', 'Netport-IN') + library('short', 'Short-Symbol')
    rows += [row('DOCHEAD', 'p', docType='SCH_PAGE', uuid='p')]
    nets = ['GND_1', 'AGND', 'PGND', 'GND']
    for i, (name, gnn) in enumerate([('', ''), ('AGND', ''), ('other', 'PGND'), ('', 'GND')]):
        x = 10 + 10*i
        rows += placed('f'+str(i), 'g', x, name=name, gnn=gnn, explicit=i != 0)
        rows += placed('c'+str(i), 'r', x, ref='R'+str(i))
    rows += placed('in', 'port', 100, name='IN') + placed('c4', 'r', 100, ref='R4')
    rows += placed('sh', 'short', 110, name='VCC') + placed('unplaced', 'r', 120, name='R0402')
    rows += placed('ordinary', 'r', 130, ref='R5', name='GND', gnn='FAKE')
    # A bare coincidence is not copper. The host writes a zero-length WIRE
    # when a flag is attached directly to a pin.
    for x in (10, 20, 30, 40, 100):
        group = f'w{x}'
        rows += [row('WIRE', group, zIndex=x),
                 row('LINE', f'l{x}', lineGroup=group, startX=x, startY=20, endX=x, endY=20)]
    source = save(tmp_path, rows, folder)
    board, = s.build_project_model(source).boards
    assert [board.components[f'R{i}'].pins[0].net for i in range(5)] == nets + ['IN']
    flags = s.collect_page_layout(source).flags
    assert [(f.net, f.kind, f.symbol_uuid) for f in flags] == [(n, 'Ground', 'g') for n in nets]
    facts = {f['net']: f for f in board.flag_facts}
    assert set(facts) == set(nets)
    for i, (net, via) in enumerate(zip(nets, ['DEVICE.title', 'Name', 'Global Net Name', 'Global Net Name'])):
        item = facts[net]
        assert (item['class'], item['symbolUuid'], item['ambiguity']) == ('gnd', 'g', [])
        origin, = item['evidence']
        assert (origin['pageUuid'], origin['instanceId'], origin['key']) == ('p', 'f'+str(i), via)
    source_facts = flag_facts_from_board(board)
    circuit = CircuitSpec(nets=[SpecNet(n, members=[f'R{i}.1']) for i, n in enumerate(nets + ['IN'])])
    enriched, report = enrich_circuit_spec(source_facts, circuit)
    assert [n.cls for n in enriched.nets] == ['gnd'] * 4 + ['signal']
    assert [n.members for n in circuit.nets] == [n.members for n in enriched.nets]
    assert all(n.cls == 'signal' for n in circuit.nets) and not report['conflicts']
    source_facts['nets'][0]['evidence'].clear()
    assert facts['GND_1']['evidence']
    if folder:
        v4 = read_v4_facts(source)
        assert {n['name']: n['class'] for n in v4['nets'] if n['scope'] == 'project'} == dict.fromkeys(nets, 'gnd')
        assert all(n['name'] != 'FAKE' for n in v4['nets'])


@pytest.mark.parametrize(('title', 'cls'), [('Ground-PGND', 'gnd'), ('Power-VCC', '')])
def test_same_name_does_not_select_one_of_several_symbols(tmp_path, title, cls):
    rows = library('a', 'Ground-GND') + library('b', title)
    rows += [row('DOCHEAD', 'p', docType='SCH_PAGE', uuid='p')]
    rows += placed('first', 'a', 10, gnn='X') + placed('second', 'b', 20, gnn='X')
    path = save(tmp_path, rows, True)
    board, = s.build_project_model(path).boards
    fact, = board.flag_facts
    assert (fact['net'], fact['class'], fact['symbolUuid']) == ('X', cls, '')
    assert fact['ambiguity'] and [(e['symbolUuid'], e['x']) for e in fact['evidence']] == [('a', 10), ('b', 20)]
    net, = read_v4_facts(path)['nets']
    assert (net['class'], net['symbolUuid'], net['ambiguity']) == (cls, '', fact['ambiguity'])
    assert [(f.net, f.symbol_uuid) for f in s.collect_page_layout(path).flags] == [('X', 'a'), ('X', 'b')]


def test_displaced_global_name_resolves_only_on_its_page(tmp_path):
    rows = library('g', 'Ground-GND')
    for p in ('a', 'b'):
        rows += [row('DOCHEAD', p, docType='SCH_PAGE', uuid=p)]
        rows += placed('same', 'g', 10, name='PGND')
        if p == 'a':
            rows += [row('WIRE', 'w', zIndex=5), attr('late', 'same', 'Global Net Name', 'GND_1')]
    path = save(tmp_path, rows)
    assert [(f.page, f.net) for f in s.collect_page_layout(path).flags] == [('a', 'GND_1'), ('b', 'PGND')]


def test_native_marker_with_plain_title_can_name_copper_but_does_not_prove_class(tmp_path):
    # A native marker can have a plain title rather than a Ground-* family.
    rows = library('g', 'GND')
    rows[3] = row('META', 'meta', title='GND', docType=18)
    rows += library('r', 'Ordinary-part', part=True)
    rows += [row('DOCHEAD', 'p', docType='SCH_PAGE', uuid='p')]
    rows += placed('f', 'g', 20, name='GND') + placed('c', 'r', 20, ref='R1')
    rows += [row('WIRE', 'w', zIndex=1),
             row('LINE', 'l', lineGroup='w', startX=20, startY=20, endX=30, endY=20)]
    path = save(tmp_path, rows)
    board, = s.build_project_model(path).boards
    assert board.components['R1'].pins[0].net == 'GND'
    fact, = board.flag_facts
    assert fact['class'] == '' and fact['ambiguity'] == ['unknown-class']
    assert fact['evidence'][0]['symbolUuid'] == 'g' and fact['evidence'][0]['key'] == 'Name'
    assert not s.collect_page_layout(path).flags
