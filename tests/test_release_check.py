"""Exercise release decisions without running the repository suite or any builds."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tools import release_check as runner
from tools import release_preflight as preflight


@pytest.fixture
def project(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]\nname = "probe"\nversion = "1.2.3"\n')
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests/test_one.py').write_text('def test_one(): pass\n')
    (tmp_path / 'tests/test_repo_hygiene.py').write_text('def test_two(): pass\n')
    return tmp_path


def history(root):
    return root / '.tmp_release_checks/v1.2.3'


@pytest.fixture
def simulated(project, monkeypatch):
    calls = []
    monkeypatch.setattr(runner, 'source_digest', lambda root: 'source1')
    monkeypatch.setattr(preflight, 'check', lambda *a, **k: [])
    monkeypatch.setattr(preflight, 'version_issues', lambda root: [])

    def run(argv, **kwargs):
        calls.append(argv)
        if 'pytest' in argv:
            folder = Path(kwargs['env']['BOARDWISE_RELEASE_RUN'])
            runner.write_json(folder / 'nodes.json', {'failed': [], 'passed': 1, 'skipped': 0, 'unverified': []})
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, 'run', run)
    return calls


def test_repeat_needs_a_fresh_decision_even_after_source_or_environment_changes(project, simulated, monkeypatch):
    assert runner.main(['full'], project) == 0
    cmd = simulated[0]
    assert 'tests/' in cmd and cmd[cmd.index('-n') + 1] == '6'
    assert cmd[cmd.index('--dist') + 1] == 'loadfile' and '--durations=50' in cmd
    assert any(a.startswith('--junitxml=') for a in cmd)
    assert len(simulated) == 9  # Python + connector (2), DSH (3), Rust (3)
    monkeypatch.setattr(runner, 'source_digest', lambda root: 'source2')
    monkeypatch.setenv('BOARDWISE_HOME', 'different')
    with pytest.raises(ValueError, match='复跑未批准'):
        runner.main(['full'], project)
    assert len(simulated) == 9
    assert runner.main(['full', '--approve-repeat', 'full-001'], project) == 0
    with pytest.raises(ValueError, match='复跑未批准'):
        runner.main(['full', '--approve-repeat', 'full-001'], project)
    assert len(simulated) == 18


def test_preflight_does_not_spend_full_budget_and_interruption_does(project, simulated, monkeypatch):
    monkeypatch.setattr(preflight, 'check', lambda *a, **k: ['missing input'])
    assert runner.main(['full'], project) == 2
    assert not history(project).exists() and not simulated
    monkeypatch.setattr(preflight, 'check', lambda *a, **k: [])
    assert runner.main(['preflight'], project) == 0
    assert not history(project).exists() and not simulated
    runner.reserve(history(project), 'full', None)  # process stopped after reservation
    with pytest.raises(ValueError, match='复跑未批准'):
        runner.main(['full'], project)
    assert not simulated


def test_l2_only_runs_selected_components_and_hygiene(project, simulated):
    assert runner.main(['release', 'tests/test_one.py', '--component', 'connector'], project) == 0
    assert len(simulated) == 3
    cmd = simulated[0]
    assert 'tests/' not in cmd and cmd[cmd.index('-n') + 1] == '0'
    assert 'tests/test_one.py' in cmd and 'tests/test_repo_hygiene.py' in cmd
    assert any(a.startswith('--basetemp=.tmp_pt_release_') for a in cmd)
    assert simulated[1][1:] == ['test'] and simulated[2][1:] == ['run', 'typecheck']
    assert runner.main(['focused', 'tests/test_one.py'], project) == 0
    assert len(simulated) == 4 and 'tests/test_repo_hygiene.py' not in simulated[3]
    assert not set(a for a in cmd if a.startswith('--basetemp=')).intersection(simulated[3])


def test_python_failure_preserves_pending_components_and_retry_scope(project, simulated, monkeypatch, capsys):
    node = 'tests/test_one.py::test_one'

    def fail_python(argv, **kwargs):
        assert 'pytest' in argv
        folder = Path(kwargs['env']['BOARDWISE_RELEASE_RUN'])
        runner.write_json(folder / 'nodes.json', {'failed': [node], 'passed': 2, 'skipped': 0, 'unverified': []})
        return SimpleNamespace(returncode=1)

    with monkeypatch.context() as patch:
        patch.setattr(runner.subprocess, 'run', fail_python)
        assert runner.main(['full'], project) == 1
    assert runner.main(['retry-failed', 'full-001'], project) == 0
    assert len(simulated) == 1 and simulated[0][-1] == node and 'tests/' not in simulated[0]
    assert runner.main(['report'], project) == 0
    report = capsys.readouterr().out
    assert 'full-001 L3 failed' in report and '未完成 connector,dsh,rust' in report
    assert 'L1 passed' in report and '来源 full-001' in report


def test_l2_asset_requires_real_vocabulary_and_stable_bytes(project, simulated, monkeypatch):
    asset = project / 'notes.txt'
    asset.write_bytes(b'first')
    words = project / '.sensitive-words'
    words.write_text('# comment only\n')
    args = ['release', '--asset', 'notes.txt']
    assert runner.main(args, project) == 2 and not simulated
    words.write_text('sampleword\n')
    run = runner.subprocess.run

    def change_after_scan(argv, **kwargs):
        result = run(argv, **kwargs)
        if '--assets' in argv:
            asset.write_bytes(b'changed')
        return result

    monkeypatch.setattr(runner.subprocess, 'run', change_after_scan)
    with pytest.raises(ValueError, match='附件在验证期间已变化'):
        runner.main(args, project)


@pytest.mark.parametrize('args', [['release'], ['focused'], ['quick'], ['quick', 'tests/'],
                                  ['focused', '.'], ['quick', 'tests/missing.py'],
                                  ['focused', 'tests/test_one.py::'], ['retry-failed', '../outside']])
def test_empty_or_broad_targets_never_fall_back_to_full(project, simulated, args):
    with pytest.raises(ValueError):
        runner.main(args, project)
    assert not simulated


def test_node_capture_preserves_setup_errors_and_does_not_accept_skipped_retries(project):
    runner.write_json(project / 'start.json', {'retry': ['tests/test_one.py::test_skipped']})
    recorder = runner.Results(project)
    recorder.pytest_runtest_logreport(SimpleNamespace(failed=True, when='setup', nodeid='a.py::t'))
    recorder.pytest_runtest_logreport(SimpleNamespace(failed=False, skipped=True, when='call',
                                                     nodeid='tests/test_one.py::test_skipped'))
    recorder.pytest_collectreport(SimpleNamespace(failed=True, nodeid='b.py'))
    recorder.pytest_sessionfinish(None, 1)
    summary = json.loads((project / 'nodes.json').read_text())
    assert summary == {'failed': ['a.py::t', 'b.py'], 'passed': 0, 'skipped': 1,
                       'unverified': ['tests/test_one.py::test_skipped']}


def test_real_pytest_retry_runs_only_failed_node_and_retains_original_record(project, monkeypatch, capsys):
    # Standalone miniature project. Only the two explicit cases in this file can run.
    (project / 'tools').mkdir()
    for module in (runner, preflight):
        shutil.copyfile(module.__file__, project / 'tools' / Path(module.__file__).name)
    for key in ('PYTEST_XDIST_WORKER', 'PYTEST_XDIST_WORKER_COUNT', 'BOARDWISE_RELEASE_RUN'):
        monkeypatch.delenv(key, raising=False)
    (project / 'tests/test_one.py').write_text(
        'from pathlib import Path\nimport pytest\n'
        '@pytest.mark.parametrize("item", [1], ids=["has spaces [1]"])\n'
        'def test_needs_input(item): assert Path("ready").is_file()\n'
        'def test_must_not_repeat(): assert not Path("ready").exists()\n')
    assert runner.main(['focused', 'tests/test_one.py'], project) == 1
    first = next(history(project).glob('focused-*'))
    original = (first / 'result.json').read_bytes()
    failed_id = 'tests/test_one.py::test_needs_input[has spaces [1]]'
    assert json.loads(original)['pytest']['failed'] == [failed_id]
    (project / 'ready').touch()
    assert runner.main(['retry-failed', first.name], project) == 0
    retry = next(history(project).glob('retry-failed-*'))
    result = json.loads((retry / 'result.json').read_bytes())
    assert result['targets'] == [failed_id] and result['pytest']['passed'] == 1
    assert result['parent'] == first.name and result['level'] == 'L1'
    assert (first / 'result.json').read_bytes() == original
    with pytest.raises(ValueError, match='没有可复测'):
        runner.main(['retry-failed', retry.name], project)
    assert runner.main(['report'], project) == 0
    output = capsys.readouterr().out
    assert f'{first.name} L1 failed' in output and f'{retry.name} L1 passed' in output


def test_direct_suite_requires_runner_but_explicit_files_and_workers_do_not(monkeypatch, project):
    import conftest

    root = Path(conftest.SRC).parent
    config = SimpleNamespace(option=SimpleNamespace(collectonly=False, keyword=''),
                             pluginmanager=SimpleNamespace(hasplugin=lambda name: False))
    for target in (root, root / 'tests'):
        config.args = [str(target)]
        with pytest.raises(pytest.UsageError, match='retry-failed'):
            conftest._require_release_runner(config)
    config.args = [str(root / 'tests/test_release_check.py')]
    conftest._require_release_runner(config)
    config.args = [str(root / 'tests')]
    config.option.keyword = 'one_case'
    conftest._require_release_runner(config)
    config.option.keyword = ''
    config.pluginmanager.hasplugin = lambda name: name == 'tools.release_check'
    active = runner.reserve(history(project), 'full', None)
    monkeypatch.setenv('BOARDWISE_RELEASE_RUN', str(active))
    runner.write_json(active / 'start.json', {'mode': 'full'})
    conftest._require_release_runner(config)
    runner.write_json(active / 'result.json', {'status': 'failed'})
    with pytest.raises(pytest.UsageError, match='retry-failed'):
        conftest._require_release_runner(config)
    config.workerinput = {}
    conftest._require_release_runner(config)


def test_known_missing_inputs_are_reported_together_and_only_when_relevant(project):
    def issues(*targets):
        return preflight.check(project, full=False, components=set(), targets=list(targets))

    baseline = project / 'outputs/114/previews/098/098_scene08_narrow_refused.txt'
    baseline.parent.mkdir(parents=True)
    baseline.touch()
    problems = issues('tests/test_doc_claims.py', 'tests/test_115_flyback_page.py')
    for expected in ('700v2/MAIN-REVIEW.md', '700v3a/MAIN-REVIEW.md', '700al/MAIN-REVIEW.md',
                     '700al/after.svg', '700al/after.png', '.venv/Scripts/python.exe', '098_previews.py'):
        assert any(expected in problem for problem in problems)
    assert issues('tests/test_doc_claims.py::test_skill_md_stays_within_its_line_budget') == []
    assert issues('tests/test_one.py') == []


def test_preflight_detects_byte_drift_and_does_not_repair_inputs(project):
    manifest = project / 'contracts/differential/manifest.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'sources': {'a.txt': '0' * 64}, 'inputs': {},
                                    'caseBook': {'path': 'b.txt', 'sha256': '1' * 64}}))
    (project / 'a.txt').write_bytes(b'line\r\n')
    problems = preflight.check(project, full=False, components=set(), targets=['tests/test_540c_differential.py'])
    assert any('a.txt' in p and 'SHA-256' in p for p in problems)
    assert any('b.txt' in p for p in problems)
    assert (project / 'a.txt').read_bytes() == b'line\r\n'
