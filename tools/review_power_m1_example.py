"""Run both offline production commands on three copies of one development input."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from review_power_m1_capture import ROOT, digest, freeze, save


def run(out):
    original = ROOT / 'outputs/review/068q3/run-2/f/inputs/nominal.enet'
    initial = digest(original)
    production = freeze()
    executable = Path(sys.executable).with_name('boardwise.exe' if sys.platform == 'win32' else 'boardwise')
    checks = []
    for state in ('unknown', 'open', 'closed'):
        folder = out / state
        folder.mkdir(parents=True, exist_ok=False)
        data = json.loads(original.read_text(encoding='utf-8-sig'))
        if state != 'unknown':
            data['components']['JP1']['props']['State'] = state
        sample = folder / 'input.enet'
        save(sample, data)
        base = str(sample.relative_to(ROOT))
        commands = [['review', base, '--json', str(folder / 'review.json'), '--md', str(folder / 'review.md')],
                    ['checkup', '--file', base, '--out', str(folder / 'checkup')]]
        codes = []
        for cmd in commands:
            with (folder / (cmd[0] + '.txt')).open('wb') as log:
                codes.append(subprocess.run([str(executable), *cmd], stdout=log, stderr=subprocess.STDOUT,
                                            cwd=ROOT, timeout=120).returncode)
        report = json.loads((folder / 'review.json').read_text(encoding='utf-8'))
        full = json.loads((folder / 'checkup/report.json').read_text(encoding='utf-8'))
        section = report['power_paths']
        assert section == full['power_paths']
        assert codes == [0, 3] and full['completion']['unreviewedParts'] == 10, codes
        assert full['completion']['verdict'] == 'incomplete'
        board, = section['boards']
        assert len(board['questions']) == int(state == 'unknown')
        assert {p['load'] for p in board['paths']} == {'U1.1', 'U2.1'}
        for p in board['paths']:
            assert p['source'] == 'J1.1'
            assert p['protections'] == {'F1': {'unknown': 'unknown', 'open': 'series', 'closed': 'bypass'}[state]}
            assert p['faults']['F1']['after']['status'] == {
                'unknown': 'unknown', 'open': 'absent', 'closed': 'reachable'}[state]
            assert p['faults']['R' + p['load'][1]]['impact'] == 'lost'
        for doc in ('review.md', 'checkup/report.md'):
            text = (folder / doc).read_text(encoding='utf-8')
            assert '供电路径与单点开路' in text
            assert {'unknown': '若 JP1 断开', 'open': '串联，开路后失去通路',
                    'closed': '存在旁路，开路后仍连通'}[state] in text
        checks.append({'state': state, 'input': digest(sample), 'codes': codes, 'summary': section['summary'],
                       'equal': True, 'unreviewed': full['completion']['unreviewedParts']})
        print(state, codes, section['summary'], flush=True)
    assert freeze() == production and digest(original) == initial
    save(out / 'checks.json', {'source': production, 'original': initial, 'examples': checks})


if __name__ == '__main__':
    run(ROOT / 'outputs/review' / sys.argv[1])
