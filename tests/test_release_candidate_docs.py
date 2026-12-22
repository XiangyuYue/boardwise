"""Pin the public release candidate's version and evidence boundaries."""

from __future__ import annotations

import json
from pathlib import Path
import re

from boardwise import __version__
from test_621e1_rust_distribution import _toml_version


ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.6.8"
RC_VERSION = "0.6.9-rc.1"


def test_v069_rc1_prerelease_note_names_boundary_and_isolation_blind_spot() -> None:
    note = (ROOT / f"docs/releases/v{RC_VERSION}.md").read_text(encoding="utf-8")
    assert f"# Boardwise v{RC_VERSION}" in note
    assert "预发布候选" in note and "不是正式版" in note
    assert "L4 未通过" in note and "8/14" in note
    assert "completion.verdict" in note
    assert "PGND" in note and "GND" in note and "agent-adjusted" in note
    assert "光耦" in note and "端到端性能保证" in note
    assert f"boardwise-dsh-{RC_VERSION}.tgz" in note
    assert "boardwise-connector-0.6.4.eext" in note
    assert f"/download/v{RC_VERSION}/VERIFICATION.md" in note

    verification = (ROOT / f"docs/releases/v{RC_VERSION}-verification.md").read_text(encoding="utf-8")
    assert f"v{RC_VERSION}" in verification and "L4 未通过" in verification
    assert len(re.findall(r"`[a-f0-9]{64}`", verification)) >= 5


def test_release_note_names_formal_release_and_l4_boundary() -> None:
    note = (ROOT / f"docs/releases/v{VERSION}.md").read_text(encoding="utf-8")
    assert f"# Boardwise v{VERSION}" in note
    assert "预发布候选" not in note and "不是正式版" not in note
    assert "L4 未通过" in note and "8/14" in note
    assert "合成微基准" in note and "端到端性能保证" in note
    assert "真实工程师审板" in note and "宿主真机验收" in note
    assert "boardwise-dsh-0.6.8.tgz" in note
    assert "boardwise-connector-0.6.4.eext" in note
    assert "--protection" in note and "--single-open F1" in note
    assert "product_exclusions" in note and "completion.verdict" in note
    assert f"/download/v{VERSION}/VERIFICATION.md" in note
    verification = (ROOT / f"docs/releases/v{VERSION}-verification.md").read_text(encoding="utf-8")
    assert f"v{VERSION}" in verification and "L4 未通过" in verification
    assert len(re.findall(r"`[a-f0-9]{64}`", verification)) >= 5


def test_python_rust_and_dsh_manifest_versions_stay_in_sync() -> None:
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    rust = (ROOT / "rust/Cargo.toml").read_text(encoding="utf-8")
    assert _toml_version(project, "project") == _toml_version(rust, "workspace.package") == __version__
    lock = (ROOT / "rust/Cargo.lock").read_text(encoding="utf-8")
    for crate in ("boardwise-cli", "boardwise-core"):
        assert f'[[package]]\nname = "{crate}"\nversion = "{__version__}"' in lock

    for relative in ("package.json", "dsh-plugin/package.json", "dsh-plugin/package-lock.json"):
        manifest = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        assert manifest["version"] == __version__, relative
        if relative.endswith("package-lock.json"):
            assert manifest["packages"][""]["version"] == __version__, relative

    connector = json.loads((ROOT / "connector/package.json").read_text(encoding="utf-8"))
    extension = json.loads((ROOT / "connector/extension.json").read_text(encoding="utf-8"))
    assert connector["version"] == extension["version"]
    assert connector["version"].split(".")[:2] == __version__.split(".")[:2]
