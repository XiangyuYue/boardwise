"""Read-only checks for the inputs used by the selected release tests."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def version(root: Path) -> str:
    text = (root / 'pyproject.toml').read_text(encoding='utf-8')
    match = re.search(r'(?m)^version\s*=\s*"([\w.+-]+)"', text)
    if not match:
        raise ValueError('pyproject.toml 缺少版本')
    return match[1]


def version_issues(root: Path) -> list[str]:
    expected = version(root)
    problems = []
    for relative, key in [('src/boardwise/__init__.py', '__version__'), ('rust/Cargo.toml', 'version')]:
        text = (root / relative).read_text(encoding='utf-8')
        if not re.search(rf'(?m)^{key}\s*=\s*"{re.escape(expected)}"', text):
            problems.append(f'{relative} 应与 {expected} 同版')
    for relative in ('package.json', 'dsh-plugin/package.json'):
        if json.loads((root / relative).read_text(encoding='utf-8')).get('version') != expected:
            problems.append(f'{relative} 应与 {expected} 同版')
    connector = [json.loads((root / 'connector' / name).read_text(encoding='utf-8')).get('version')
                 for name in ('package.json', 'extension.json')]
    if connector[0] != connector[1] or str(connector[0]).split('.')[:2] != expected.split('.')[:2]:
        problems.append(f'connector 包与扩展版本需相同，且主次版本须匹配 {expected}')
    return problems


def _contracts(root: Path, manifest: str) -> list[str]:
    """Check bytes directly, including CRLF-sensitive source files. Never regenerate."""
    try:
        book = json.loads((root / manifest).read_text(encoding='utf-8'))
        if manifest.startswith('contracts/'):
            entries = {**book['sources'], **book['inputs'], book['caseBook']['path']: book['caseBook']['sha256']}
        else:
            entries = {prefix + item['path']: item['sha256']
                       for section, prefix in [('inputs', ''), ('outputs', 'blocklib/modules/')]
                       for item in book[section]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f'{manifest} 无法读取清单 {exc}']
    problems = []
    for relative, expected in entries.items():
        path = root / relative
        if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
            problems.append(f'{manifest} 缺少候选内的 {relative}')
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            problems.append(f'{relative} SHA-256 不符，检查内容和换行符')
    return problems


def _git_issues(root: Path, hooks: bool) -> list[str]:
    def git(*args: str) -> str:
        return subprocess.check_output(['git', *args], cwd=root, text=True, stderr=subprocess.PIPE,
                                       timeout=10).strip()

    try:
        if Path(git('rev-parse', '--show-toplevel')).resolve() != root.resolve():
            return ['Git 顶层目录不属于本候选，检查候选索引']
        if hooks:
            listing = git('ls-files', '-s', '.githooks')
            executables = {row.split('\t')[-1] for row in listing.splitlines() if row.startswith('100755 ')}
            return [f'Git 索引缺少可执行的 .githooks/{name}'
                    for name in ('pre-commit', 'commit-msg', 'pre-push')
                    if '.githooks/' + name not in executables]
    except (OSError, subprocess.SubprocessError) as exc:
        return [f'Git 工作树或索引不可用 {exc}']
    return []


def check(root: Path, *, full: bool, components: set[str], targets: list[str]) -> list[str]:
    """Report the entire known missing set, scoped to files or specific node ids."""
    def selected(file: str, test: str = '') -> bool:
        name = 'tests/test_' + file + '.py'
        return full or any(t == name or (t.startswith(name + '::') and (not test or t == name + '::' + test))
                           for t in targets)

    problems = []
    for module in ('pytest', 'xdist'):
        if importlib.util.find_spec(module) is None:
            problems.append(f'当前解释器缺少 {module}')
    for component, folder in [('connector', 'connector'), ('dsh', 'dsh-plugin')]:
        if full or component in components:
            for tool in ('node', 'npm'):
                if not shutil.which(tool):
                    problems.append(f'{folder} 的 PATH 缺少 {tool}')
            if not (root / folder / 'node_modules/typescript/bin/tsc').is_file():
                problems.append(f'{folder} 缺少本地 TypeScript 依赖')
    if (full or 'rust' in components) and not shutil.which('cargo'):
        problems.append('PATH 缺少 cargo')
    hooks = selected('193_secrecy_hooks')
    if hooks or any(selected(name) for name in ('017_eval_metrics', '188b_low_items',
                                               'repo_hygiene', 'workspace_conventions')):
        problems.extend(_git_issues(root, hooks))
    if hooks and not shutil.which('chmod'):
        problems.append('PATH 缺少 chmod，Windows 可在本次进程中加入 Git 的 usr/bin')
    if selected('615_home_tilde') and 'BOARDWISE_HOME' in os.environ:
        problems.append('本次进程设置了 BOARDWISE_HOME，检查 615 的默认 HOME 假设')

    required = []
    if selected('doc_claims', 'test_repose_v2_docs_match_the_contract_and_fake_only_boundary'):
        required.extend(['docs/verification/700v2/MAIN-REVIEW.md', 'docs/verification/700v3a/MAIN-REVIEW.md'])
    if selected('doc_claims', 'test_700al_group_shared_t_is_documented_with_its_proof_boundary'):
        required.extend(['docs/verification/700al/' + name for name in ('MAIN-REVIEW.md', 'after.svg', 'after.png')])
    if (selected('115_flyback_page', 'test_098_scene08_refusal_is_byte_identical_to_the_recorded_baseline')
            and (root / 'outputs/114/previews/098/098_scene08_narrow_refused.txt').is_file()):
        required.extend(['.venv/Scripts/python.exe', 'tools/098_previews.py'])
    if (selected('118_measured_profiles', 'test_every_profile_says_where_its_geometry_came_from')
            and all((root / 'outputs/118' / n).is_file() for n in ('11_geom_bboxes.json', 'bbox_layout.json'))):
        required.append('outputs/147/12_live_bodies.txt')
    problems.extend(f'缺少 {relative}' for relative in required if not (root / relative).is_file())
    if selected('540c_differential') or selected('540c_generator_validation'):
        problems.extend(_contracts(root, 'contracts/differential/manifest.json'))
    if selected('038q2_upstream_module_seed'):
        problems.extend(_contracts(root, 'blocklib/modules/manifest.json'))
    return problems
