"""Build P07 Hall-sensor VOUT series-leg inputs from live-measured profiles only."""
import json
from pathlib import Path

WT = Path(__file__).resolve().parents[4]
MAIN = Path(r'E:/boardwise')
OUT = Path(__file__).resolve().parents[1] / 'inputs'

def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

hall_book = load(MAIN / 'evidence/doorlock-direct-profiles/profiles.full.json')['profiles']
hall_iter = list(hall_book.values()) if isinstance(hall_book, dict) else hall_book
hall = next(p for p in hall_iter if p.get('symbolRef') == 'HALL')

opto_book = load(MAIN / 'docs/verification/isolated-opto-landing-1222/inputs/profiles.json')['profiles']
opto_iter = list(opto_book.values()) if isinstance(opto_book, dict) else opto_book
vcc_book = load(WT / 'docs/verification/pwr-vcc-profiles-1222/pwr_vcc_measured_profiles.json')['profiles']
vcc_iter = list(vcc_book.values()) if isinstance(vcc_book, dict) else vcc_book

def pick(arr, ref):
    hits = [p for p in arr if p.get('symbolRef') == ref]
    assert len(hits) == 1, (ref, len(hits))
    return hits[0]

r0603 = pick(opto_iter, 'R0603')
pwr_vcc = pick(opto_iter, 'PWR-VCC_5V')
pwr_gnd = pick(opto_iter, 'PWR-GND')
vcc_alt = pick(vcc_iter, 'PWR-VCC_5V')
assert pwr_vcc == vcc_alt, 'PWR-VCC_5V profiles disagree between opto and pwr-vcc books'

# Pin identity / direction guards (no hand-invented pins).
hp = {str(x['number']): x for x in hall['pins']}
assert hp['1']['name'] == 'VSUP' and hp['1']['direction'] == 'left' and hp['1']['tip'] == [-50.0, 0.0]
assert hp['2']['name'] == 'GND' and hp['2']['direction'] == 'down' and hp['2']['tip'] == [0.0, -30.0]
assert hp['3']['name'] == 'VOUT' and hp['3']['direction'] == 'right' and hp['3']['tip'] == [50.0, 0.0]
assert hall.get('texts') and len(hall['texts']) >= 2, 'HALL text anchors missing'
assert hall.get('poses') == [{'rotation': 0, 'mirror': False}]
assert len(r0603.get('texts') or []) == 6, 'R0603 expected 6 measured text anchors'

circuit = {
    'kind': 'boardwise-circuit-spec',
    'specVersion': 1,
    'parts': [
        {'id': 'U1', 'symbolRef': 'HALL', 'lcsc': 'C18221460', 'mpn': 'A3144', 'value': 'A3144'},
        {'id': 'R1', 'symbolRef': 'R0603', 'lcsc': 'C21190', 'value': '1k'},
        {'id': 'R2', 'symbolRef': 'R0603', 'lcsc': 'C21190', 'value': '1k'},
    ],
    'nets': [
        {'id': 'OUT', 'class': 'signal', 'members': ['U1.3', 'R1.1']},
        {'id': 'MID', 'class': 'signal', 'members': ['R1.2', 'R2.1']},
        {'id': 'VCC_5V', 'class': 'power', 'members': ['U1.1']},
        {'id': 'GND', 'class': 'gnd', 'members': ['U1.2', 'R2.2']},
    ],
    'nc': [],
}

profiles = {'profiles': [hall, r0603, pwr_vcc, pwr_gnd]}

presentation = {
    'kind': 'boardwise-presentation-spec',
    'specVersion': 1,
    'grammarRef': 'mixed-island',
    'textPlacement': 'native-attr',
    'sidePreferences': {'input': 'left', 'output': 'right', 'power': 'left', 'gnd': 'bottom'},
    'labelPolicy': {'highFanout': 'wire'},
    'modules': [{'id': 'hall_out', 'core': 'U1', 'parts': ['U1', 'R1', 'R2']}],
    'mainPaths': [
        {'id': 'vout_main', 'chain': ['part:U1', 'net:OUT', 'part:R1', 'net:MID', 'part:R2']}
    ],
    'userLocks': [
        {'partId': 'U1', 'x': 100.0, 'y': 500.0, 'rotation': 0.0},
        {'partId': 'R1', 'x': 210.0, 'y': 500.0, 'rotation': 0.0},
        {'partId': 'R2', 'x': 250.0, 'y': 460.0, 'rotation': 270.0},
    ],
    'flagShareGroups': [{'net': 'GND', 'groups': [['U1.2'], ['R2.2']]}],
    'partTexts': {'R1': 'above', 'R2': 'below'},
}

OUT.mkdir(parents=True, exist_ok=True)
for name, obj in (('circuit.json', circuit), ('profiles.json', profiles), ('presentation.json', presentation)):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for p in profiles['profiles']:
    print('profile', p['symbolRef'], 'pins=', len(p.get('pins') or []), 'texts=', len(p.get('texts') or []))
print('wrote', OUT)