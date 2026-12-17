"""Local release verification. Run with the repository Python, see --help."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from uuid import uuid4

if __package__:
    from . import release_preflight as preflight
else:
    import release_preflight as preflight


ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = {
    'connector': ('connector', ['npm test', 'npm run typecheck']),
    'dsh': ('dsh-plugin', ['npm run typecheck', 'npm test', 'npm run build']),
    'rust': ('rust', ['cargo fmt --check', 'cargo clippy -- -D warnings', 'cargo test --workspace']),
}
LEVELS = {'quick': 'L0', 'focused': 'L1', 'retry-failed': 'L1', 'release': 'L2', 'full': 'L3'}


def write_json(path: Path, data: dict) -> None:
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


class Results:
    """Capture pytest's actual node ids, including setup/teardown and collection errors."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.failed = set()
        self.passed = set()
        self.skipped = set()

    def pytest_runtest_logreport(self, report):
        if report.failed:
            self.failed.add(report.nodeid)
        elif report.skipped:
            self.skipped.add(report.nodeid)
        elif report.when == 'call':
            self.passed.add(report.nodeid)

    def pytest_collectreport(self, report):
        if report.failed:
            self.failed.add(report.nodeid)

    def pytest_sessionfinish(self, session, exitstatus):
        requested = json.loads((self.directory / 'start.json').read_text(encoding='utf-8'))['retry']
        passed = self.passed - self.failed - self.skipped
        unverified = [key for key in requested if key not in passed and not (
            '::' not in key and any(node.startswith(key + '::') for node in passed))]
        write_json(self.directory / 'nodes.json', {
            'failed': sorted(self.failed), 'passed': len(passed), 'skipped': len(self.skipped),
            'unverified': unverified,
        })


def pytest_configure(config):
    # Loaded only by the run below via -p. Workers send their reports to the controller.
    directory = os.environ.get('BOARDWISE_RELEASE_RUN')
    if directory and not hasattr(config, 'workerinput') and not os.environ.get('PYTEST_XDIST_WORKER'):
        config.pluginmanager.register(Results(Path(directory)))


def source_digest(root: Path) -> str | None:
    """Record actual bytes, including uncommitted sources. Never use this as a retry counter."""
    try:
        names = subprocess.check_output(
            ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--',
             'src', 'tools', 'tests', 'scripts', 'connector', 'dsh-plugin', 'rust', 'packaging',
             'contracts', 'blocklib', 'cases', 'reviewsets', 'docs', 'tasks', '.agents', '.kimi-code',
             '.githooks', 'pyproject.toml', 'package.json', 'README.md', 'AGENTS.md', '.gitattributes'],
            cwd=root, stderr=subprocess.PIPE, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    digest = hashlib.sha256()
    for raw in sorted(set(names.split(b'\0')) - {b''}):
        path = root / os.fsdecode(raw)
        digest.update(raw + b'\0')
        if path.is_symlink():
            digest.update(os.fsencode(os.readlink(path)))
        elif path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        else:
            digest.update(b'missing')
    return digest.hexdigest() if names else None


def targets_in(root: Path, targets: list[str]) -> list[str]:
    """Allow only explicit test files or nodes. No directories or pytest option injection."""
    result = []
    for target in targets:
        file, separator, node = target.partition('::')
        path = (root / file).resolve()
        if (not path.is_relative_to((root / 'tests').resolve()) or path.suffix != '.py'
                or not path.is_file() or (separator and not node.strip()) or '\n' in target or '\r' in target):
            raise ValueError(f'请指定 tests 下的 .py 文件或完整节点，无法使用 {target!r}')
        result.append(path.relative_to(root).as_posix() + separator + node)
    return list(dict.fromkeys(result))


def reserve(base: Path, mode: str, approval: str | None) -> Path:
    """A failed preflight spends no full run. A crash after reservation spends exactly one."""
    base.mkdir(parents=True, exist_ok=True)
    if mode == 'full':
        previous = max((int(p.name[5:]) for p in base.glob('full-*') if p.name[5:].isdigit()), default=0)
        last = f'full-{previous:03d}' if previous else None
        if approval and not last:
            raise ValueError('当前版本没有对应的全量记录，请核对候选目录')
        if last != approval:
            raise ValueError(f'全量复跑未批准。请先 report 和 retry-failed {last}。'
                             f'只有岳另行批准后才可用 full --approve-repeat {last}')
        name = f'full-{previous + 1:03d}'
    else:
        name = f'{mode}-{uuid4().hex[:10]}'
    run = base / name
    run.mkdir()  # Exclusive even when two controllers both observed the same previous run.
    return run


def build_pytest_command(root: Path, run: Path, targets: list[str], full: bool) -> list[str]:
    if not full and not targets:
        raise ValueError('未选择 pytest 节点，拒绝隐式全量')
    options = ['-q', '-n', '6' if full else '0', f'--rootdir={root}', f'--confcutdir={root}',
               f'--basetemp=.tmp_pt_release_{uuid4().hex[:12]}']
    if full:
        perf = root / '.tmp_perf_pytest'
        perf.mkdir(exist_ok=True)
        options += ['--dist', 'loadfile', '--durations=50', '--durations-min=1.0',
                    f'--junitxml={perf / ("junit-" + run.parent.name + "-" + run.name + ".xml")}']
    selection = ['tests/'] if full else targets
    if sum(map(len, selection)) > 12000:
        # pytest >= 8.2 reads one argument per line, even when an id contains spaces.
        argfile = run / 'selection.txt'
        argfile.write_text('\n'.join(selection) + '\n', encoding='utf-8')
        selection = ['@' + str(argfile)]
    return [sys.executable, '-m', 'pytest', '-p', 'tools.release_check', *options, *selection]


def execute(root: Path, run: Path, plan: dict) -> int:
    full = plan['mode'] == 'full'
    steps = []
    if full or plan['targets']:
        steps.append(('pytest', root, build_pytest_command(root, run, plan['targets'], full)))
    for name in plan['components']:
        folder, commands = COMPONENTS[name]
        for command in commands:
            program, *args = command.split()
            steps.append((name, root / folder, [shutil.which(program) or program, *args]))
    if plan['assets']:
        steps.append(('assets', root, [sys.executable, 'tools/check_repo_hygiene.py', '--assets', *plan['assets']]))
    if not steps:
        raise ValueError('没有可执行的检查')

    start = time.monotonic()
    record = {**plan, 'steps': [], 'status': 'interrupted',
              'pending': [name for name, _, _ in steps]}
    try:
        for name, cwd, argv in steps:
            env = os.environ.copy()
            if name == 'pytest':
                env['BOARDWISE_RELEASE_RUN'] = str(run)
                # Options from a caller could silently deselect tests or change scheduling.
                env.pop('PYTEST_ADDOPTS', None)
            print(f'[{run.name}] {name}  {" ".join(argv[:12])}', flush=True)
            before = time.monotonic()
            code = subprocess.run(argv, cwd=cwd, env=env, timeout=3600 if full else 1200).returncode
            record['steps'].append({'name': name, 'command': argv, 'exit': code,
                                    'seconds': round(time.monotonic() - before, 2)})
            record['pending'].pop(0)
            if name == 'pytest':
                nodes = run / 'nodes.json'
                if not nodes.is_file():
                    raise ValueError('pytest 没有产出节点记录，禁止推定通过或自动复跑')
                record['pytest'] = summary = json.loads(nodes.read_text(encoding='utf-8'))
                if summary['failed'] or summary['unverified'] or not summary['passed']:
                    code = code or 1
            if name == 'assets' and any(hashlib.sha256(Path(p).read_bytes()).hexdigest() != digest
                                        for p, digest in plan['assets'].items()):
                raise ValueError('附件在验证期间已变化，请重新核对最终文件')
            if code:
                record['status'] = 'failed'
                return code
        record['status'] = 'passed'
        return 0
    finally:
        record['seconds'] = round(time.monotonic() - start, 2)
        write_json(run / 'result.json', record)
        print(f"{plan['level']} {plan['mode']} {record['status']}  {record['seconds']}s  {run / 'result.json'}")
        if record.get('pytest', {}).get('failed'):
            print(f'修复后仅复测失败项  python tools/release_check.py retry-failed {run.name}')
        if record['pending']:
            print('尚未完成的步骤', *dict.fromkeys(record['pending']))


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description='分级验证。仅记录所选检查，不上传、不发布。')
    modes = cli.add_subparsers(dest='mode', required=True)
    for name, help_text in [('preflight', '只预检，默认检查 L3 环境'), ('quick', 'L0 直接用例'),
                            ('focused', 'L1 聚焦回归'), ('release', 'L2 补丁候选'),
                            ('full', 'L3 仅在明确授权后运行'), ('retry-failed', '只重测指定轮次的失败节点'),
                            ('report', '查看当前版本记录')]:
        sub = modes.add_parser(name, help=help_text)
        if name == 'full':
            sub.add_argument('--approve-repeat', metavar='PREVIOUS_ID')
        elif name == 'retry-failed':
            sub.add_argument('previous')
            sub.add_argument('targets', nargs='*', help='额外关联文件或节点')
        elif name != 'report':
            sub.add_argument('targets', nargs='*', help='tests 下的 .py 或 nodeid')
            if name != 'quick':
                sub.add_argument('--component', choices=COMPONENTS, action='append', default=[])
            if name == 'release':
                sub.add_argument('--asset', action='append', default=[], help='可重复，核对指定附件的保密和 SHA-256')
    return cli


def main(argv=None, root: Path = ROOT) -> int:
    args = parser().parse_args(argv)
    mode = args.mode
    version = preflight.version(root)
    base = root / '.tmp_release_checks' / ('v' + version)
    if mode == 'report':
        print(f'{base}  各轮独立记录，聚焦通过不覆盖全量失败。')
        for run in sorted(base.glob('*'), key=lambda p: p.stat().st_mtime):
            result = run / 'result.json'
            if not result.is_file():
                print(run.name, '运行中或中断')
                continue
            row = json.loads(result.read_text(encoding='utf-8'))
            summary = row.get('pytest')
            print(run.name, row['level'], row['status'], f"{row['seconds']}s",
                  '来源', row['parent'] or row.get('repeatOf') or '-', '未完成',
                  ','.join(dict.fromkeys(row.get('pending', []))) or '-')
            if summary:
                print(f"  pytest 通过 {summary['passed']}  失败 {len(summary['failed'])}  "
                      f"跳过 {summary['skipped']}  复测未证实 {len(summary['unverified'])}")
                for node in summary['failed'][:5]:
                    print(' ', node)
        return 0

    parent = getattr(args, 'previous', None)
    retry = []
    if parent is not None:
        if not re.fullmatch(r'[a-z0-9-]+', parent):
            raise ValueError('无效的来源轮次')
        previous = json.loads((base / parent / 'result.json').read_text(encoding='utf-8'))
        retry = previous.get('pytest', {}).get('failed', [])
        if not retry:
            raise ValueError('没有可复测的失败节点，拒绝回退到全量')
    targets = targets_in(root, [*retry, *getattr(args, 'targets', [])])
    components = set(getattr(args, 'component', []))
    assets = [str((root / path).resolve()) for path in getattr(args, 'asset', [])]
    full = mode == 'full' or (mode == 'preflight' and not targets and not components)
    if full:
        components = set(COMPONENTS)
    elif not targets and not components and not assets:
        raise ValueError('请指定受影响的测试或组件，拒绝自动扩大范围')
    if mode == 'release':
        targets = targets_in(root, [*targets, 'tests/test_repo_hygiene.py'])
    issues = preflight.check(root, full=full, components=components, targets=targets)
    if full or mode == 'release':
        issues.extend(preflight.version_issues(root))
    if assets:
        if __package__:
            from .check_repo_hygiene import sensitive_words
        else:
            from check_repo_hygiene import sensitive_words
        if not sensitive_words(root / '.sensitive-words'):
            issues.append('附件扫描缺少有效的本地词表 .sensitive-words')
    issues.extend(f'缺少附件 {p}' for p in assets if not Path(p).is_file())
    if issues:
        print('预检未通过，未启动测试', *issues, sep='\n  ', file=sys.stderr)
        return 2
    if mode == 'preflight':
        print('所选范围的已知前置条件通过，未启动测试')
        return 0

    approval = getattr(args, 'approve_repeat', None)
    plan = {'version': version, 'sourceSha256': source_digest(root), 'mode': mode, 'level': LEVELS[mode],
            'started': time.time(), 'python': sys.executable, 'pythonVersion': sys.version.split()[0],
            'platform': sys.platform, 'parent': parent, 'repeatOf': approval, 'retry': retry, 'targets': targets,
            'components': sorted(components), 'assets': {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in assets}}
    run = reserve(base, mode, approval)
    write_json(run / 'start.json', plan)
    return execute(root, run, plan)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f'检查停止  {error}')
