"""A two-pad strap beside a decoupling bank, using only synthetic symbols."""
import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc, readability


def _profile(ref, box, pins=(), rows=()):
    return SymbolProfile.from_dict({
        'symbolRef': ref, 'title': ref, 'body': box,
        'pins': [dict(number=str(i), tip=[x, y], name=name, length=10,
                      direction='left' if x < 0 else 'right')
                 for i, (name, x, y) in enumerate(pins, 1)],
        'texts': [dict(kind=kind, x=x, y=y, **pose)
                  for pose, x, y1, y2 in rows
                  for kind, y in [('reference', y1), ('value', y2)]],
    })


def _case(flag=True):
    functions = {1: 'VBAT', 7: 'NRST', 12: 'MODE', 27: 'VSSA', 29: 'VDDA',
                 **dict.fromkeys((15, 31, 47, 63), 'VSS'),
                 **dict.fromkeys((16, 32, 48, 64), 'VDD')}
    pins = [(functions.get(i, f'IO{i}'), -95 if i <= 32 else 95,
             165 - 10*i if i <= 32 else 10*i - 485) for i in range(1, 65)]
    ends = [('1', -20, 0), ('2', 20, 0)]
    up = dict(rotation=90, mirror=False)
    down = dict(rotation=270, mirror=False)
    book = {
        'HOST': _profile('HOST', [-85.5, -165.5, 85.5, 165.5], pins),
        'R': _profile('R', [-10.5, -4.5, 10.5, 4.5], ends,
                      [({}, -10, 5, -15), (up, 7, 0, -10), (down, 10, 0, -10)]),
        'C': _profile('C', [-5.5, -8.5, 5.5, 8.5], [('1', -15, 0), ('2', 15, 0)],
                      [({}, -5, 10, -20), (up, 15, -5, -15)]),
        'BULK': _profile('BULK', [-10, 0, 10, 0], ends),
        'PWR-GND': _profile('PWR-GND', [-10.5, 0, 10.5, 19.5]),
    }
    if flag:
        book['PWR-VCC_3V3'] = _profile('PWR-VCC_3V3', [-5.5, 0, 5.5, 10.5])
    parts = [('U7', 'HOST', 'CONTROLLER-64'),
             *((f'C{i}', 'C', '100nF') for i in (1, 2, 3, 4, 6)),
             ('C5', 'BULK', '10uF/16V'), ('R1', 'R', '10k'), ('R8', 'R', '10k')]
    nets = [('VCC_3V3', 'power', 'U7.16 U7.29 U7.32 U7.48 C1.1 C2.1 C3.1 C4.1 C5.1 R1.1'),
            ('GND', 'gnd', 'U7.15 U7.27 U7.31 U7.47 R8.2 C6.2 C1.2 C2.2 C3.2 C4.2 C5.2'),
            ('RESET', 'signal', 'U7.7 R1.2 C6.1'), ('STRAP', 'signal', 'U7.12 R8.1')]
    c = CircuitSpec.from_dict({
        'parts': [dict(id=k, symbolRef=s, value=v) for k, s, v in parts],
        'nets': [{'id': k, 'class': cls, 'members': members.split()} for k, cls, members in nets],
    })
    p = PresentationSpec.from_dict({'grammarRef': 'ic-periphery', 'textPlacement': 'native-attr'})
    return c, p, book, dc.CompileBudget(page_box=(0, 0, 1170, 825))


def _draw(c, p, book, budget):
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    gate = readability.check(plan, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations and not gate.grammar_findings
    nl = readability.derive_netlist(plan, book)
    expected = {net.id: set(net.members) for net in c.nets}
    expected['GND'].add('U7.63')
    expected['VCC_3V3'].add('U7.64')
    joined = set().union(*expected.values())
    assert set(nl.wired_pins) == joined and len(joined) == 28
    for members in expected.values():
        assert all(set(nl.group_of(pin)) == members for pin in members)
    unused = set(nl.pin_points) - joined
    assert len(unused) == 52 and 'U7.1' in unused
    assert all(set(nl.group_of(pin)) == {pin} and not nl.names_of(pin) for pin in unused)
    assert [s.points for s in plan.segments if s.net == 'RESET'] == [[(300, 675), (415, 675)]]
    return plan, nl.pin_points, gate.soft_metrics


def _wire(plan):
    paths = [s.points for s in plan.segments if s.net == 'STRAP']
    assert len(paths) == 1
    return paths[0]


def test_shorter_strap_keeps_the_rest_of_the_sheet():
    c, p, book, budget = _case()
    plan, pins, metrics = _draw(c, p, book, budget)
    assert pins['R8.2'] == (pins['U7.15'][0] - budget.stub, pins['U7.15'][1])
    assert _wire(plan) == [(385, 635), (410, 635), (410, 625), (415, 625)]
    assert metrics['crossings'] == 0 and metrics['bends'] <= 18
    assert metrics['wire_length'] <= 2482.5
    assert sum(s.net == 'VCC_3V3' for s in plan.power_symbols) == 11
    assert {q.part_id: (q.x, q.y) for q in plan.parts if q.part_id != 'R8'} == {
        'C1': (355, 570), 'C2': (295, 570), 'C3': (235, 570), 'C4': (175, 570),
        'C5': (125, 565), 'C6': (355, 660), 'R1': (300, 695), 'U7': (510, 580)}


def test_straight_strap_stays_put_without_the_rail_glyph():
    plan, pins, metrics = _draw(*_case(flag=False))
    assert _wire(plan) == [(120, 625), (415, 625)]
    assert pins['R8.2'] == (120, 585) and metrics['wire_length'] == 3320


def _first_attempt(**settings):
    c, _, book, budget = _case()
    p = PresentationSpec.from_dict(dict(grammarRef='ic-periphery', textPlacement='native-attr', **settings))
    ctx = dc._prepare(c, p, dc.bind_grammar(c, p, book), book, budget).context
    assert ctx is not None
    fallbacks = []
    built, error, violations = dc._build_candidate(ctx, dc._variants(ctx)[0], fallbacks)
    assert built and not (error or violations or fallbacks or built.tolerated)
    return built.plan


@pytest.mark.parametrize('settings', [
    {'userLocks': [dict(partId='U7', x=510, y=580, rotation=0)]},
    {'sidePreferences': {'input': 'right'}},
])
@pytest.mark.parametrize('legacy_clearance', [False, True])
def test_explicit_layout_keeps_the_original_lane(settings, legacy_clearance, monkeypatch):
    # 717C changes the first route before the optional 068I repair. Exercise
    # both the current clearance policy and the original regression geometry.
    if legacy_clearance:
        monkeypatch.setattr(dc, '_lead_body_too_close', lambda *args, **kwargs: None)
    original = dc._build_one_variant
    first = []

    def capture(*args, **kwargs):
        assert kwargs.get('placement_override') is None
        result = original(*args, **kwargs)
        first.append(result[0].plan.to_jsonable())
        return result

    monkeypatch.setattr(dc, '_build_one_variant', capture)
    plan = _first_attempt(**settings)
    assert first == [plan.to_jsonable()]
    if legacy_clearance:
        assert _wire(plan) == [(120, 625), (100, 625), (100, 775), (410, 775), (410, 625), (415, 625)]
    else:
        assert _wire(plan) == [(120, 625), (120, 775), (410, 775), (410, 625), (415, 625)]


def test_rejected_second_build_leaves_the_accepted_plan_untouched(monkeypatch):
    _check_fallback(monkeypatch, 'refusal')


@pytest.mark.parametrize('obstacle', ['bends', 'reset', 'missing_wire'])
def test_worse_second_build_is_discarded(monkeypatch, obstacle):
    _check_fallback(monkeypatch, obstacle)


def _check_fallback(monkeypatch, obstacle):
    build = dc._build_one_variant
    accepted = []
    accepted_bends = []
    refused = []

    def reject_trial(ctx, variant, label_fallbacks, **kwargs):
        override = kwargs.get('placement_override')
        if override and override.origins['R8'] == (385, 615):
            refused.append(override.origins['R8'])
            if obstacle != 'refusal':
                result = build(ctx, variant, label_fallbacks, **kwargs)
                assert result[0] and result[0].checked.soft_metrics['crossings'] == 0
                if obstacle == 'bends':
                    assert len(accepted_bends) == 1
                    result[0].checked.soft_metrics['bends'] = accepted_bends[0] + 1
                elif obstacle == 'reset':
                    reset = next(s for s in result[0].plan.segments if s.net == 'RESET')
                    reset.points.insert(1, (340, 675))
                else:
                    result[0].plan.segments[:] = [s for s in result[0].plan.segments if s.net != 'STRAP']
                return result
            return None, dc.GrammarFailure(category=dc.FAILURE_LAYOUT_UNSAT, subject='R8',
                                           detail='occupied trial seat', action='keep the original'), []
        result = build(ctx, variant, label_fallbacks, **kwargs)
        if result[0]:
            accepted.append(result[0].plan.to_jsonable())
            accepted_bends.append(result[0].checked.soft_metrics['bends'])
        return result

    monkeypatch.setattr(dc, '_build_one_variant', reject_trial)
    plan = _first_attempt()
    assert accepted == [plan.to_jsonable()]
    assert refused == [(385, 615)]
