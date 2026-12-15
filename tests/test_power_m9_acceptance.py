import json
import pytest
from tools.review_l4_acceptance import aggregate, capture, digest, score, validate
from test_power_m4_facts import standby, enet


def item(metric='module', expected='mcu', label='observation',pin=''):
    return dict(id='test',metric=metric,expected=expected,label=label,pin=pin,ref='U5',basis='pin table',risk='P1')


def test_absent_denominators_and_no_implicit_success():
    row=score(item(),{}, {'U5':1},[],set(),[])
    result=aggregate([row])
    assert result['execution']['rate']==0
    for k in ('false_positive','high_risk_recall','agreement','evidence'):
        assert result[k]['rate'] is None


def test_unrun_defect_remains_miss_and_exception_requires_execution():
    rows=[score(item('rule','R',label),{},{'U5':1},[],set(),[]) for label in ['exception','defect']]
    assert aggregate(rows)['high_risk_recall']['rate']==0
    assert aggregate(rows)['unscored_exceptions']==1
    ok=score(item('rule','R','exception'),{},{'U5':1},[],{('R','U5','')},[])
    hit=score(item('rule','R','exception'),{},{'U5':1},[dict(id='R',refs=['U5'],pins=[],message='x')],set(),[])
    assert aggregate([ok,hit,*rows])['false_positive']==dict(n=1,d=2,rate=.5)


def test_capture_synthetic_only(tmp_path):
    f=tmp_path/'dev.enet'
    f.write_text(json.dumps(enet(standby())),encoding='utf8')
    case=dict(id='synthetic',family='dev',kind='bus',url='local',license='local',revision='1',
              file=f.name,sha256=digest(f),items=[item('load',True,pin='3')])
    manifest=dict(annotator='unit',schema='boardwise.blindReview/1',cases=[case])
    [(src,case)] = validate(manifest,tmp_path,[])
    assert capture(src,case)['rows'][0]['correct']
    missing = dict(case,items=[item('load',False,pin='999')])
    assert not capture(src,missing)['rows'][0]['executed']
    with pytest.raises(ValueError): validate(manifest,tmp_path,[digest(f)])
    f.write_text('{}',encoding='utf8')
    with pytest.raises(ValueError): validate(manifest,tmp_path,[])


def test_no_credit_for_unresolved_pin_or_duplicate():
    data={'loads':[dict(pin='U5.3',certain=False)]}
    assert not score(item('load',True,pin='3'),data,{'U5':1},[],set(),[])['executed']
    assert not score(item('load',False,pin='2'),data,{'U5':2},[],set(),[])['executed']
    assert not score(item('missing_current',True,pin='3'),data,{'U5':1},[],set(),[])['executed']
