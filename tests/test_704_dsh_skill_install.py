"""``boardwise install-skill --harness dsh``: the **workspace** copy (704).

The failure this pins: on a real machine `doctor` was red about
``.agents/skills/boardwise/SKILL.md`` while ``install-skill --harness dsh``
printed "nothing to install" and wrote nothing, so the user copied the file out
of ``_MEI`` by hand. The two answers must come from one path — dsh loads the SOP
from the workspace it was opened on — which is why these cases assert on bytes at
``Path.cwd()/.agents/skills/boardwise/`` and on `doctor`'s own status of the very
same file.

The other half is what must *not* change: the ``all`` default still writes only
the two user-level harnesses and never ``.agents``, because "every harness" must
not mean "whatever directory the command was run from".
"""

from __future__ import annotations

from pathlib import Path

import pytest

from boardwise import skill_install
from boardwise import cli as cli_module
from boardwise.cli import main as cli_main

NEW = b"# the SKILL.md this build carries\n"
OLD = b"# an older workspace copy somebody left behind\n"
REF = b"# roadmap\n"

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def skill_homes(tmp_path, monkeypatch):
    """Kimi/Claude pinned into ``tmp_path`` before any test body runs.

    Several cases below run the bare (default ``all``) command, and without this
    the user-level half of it would write this developer's real
    ``%USERPROFILE%\\.kimi-code\\skills\\`` and ``.claude\\skills\\``.
    """
    homes = {
        harness: tmp_path / "homes" / harness / "skills" / "boardwise"
        for harness in skill_install.HARNESSES
    }
    for harness, path in homes.items():
        monkeypatch.setenv(skill_install.SKILL_HOME_ENVS[harness], str(path))
    return homes


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    """A dsh workspace that is nobody's real one — and this test's cwd."""
    root = tmp_path / "workspace"
    root.mkdir()
    monkeypatch.chdir(root)
    return root


@pytest.fixture()
def bundled(tmp_path, monkeypatch):
    """The build's own SKILL.md + one routing doc, wired into `resources`."""
    source = tmp_path / "bundled" / "SKILL.md"
    source.parent.mkdir(parents=True)
    source.write_bytes(NEW)
    reference = source.parent / "roadmap.md"
    reference.write_bytes(REF)
    monkeypatch.setattr("boardwise.resources.skill_md", lambda: source)
    monkeypatch.setattr(
        "boardwise.resources.skill_reference_paths", lambda: (reference,)
    )
    return source, reference


def dsh_dir(workspace: Path) -> Path:
    return workspace / ".agents" / "skills" / "boardwise"


def test_the_workspace_copy_lands_where_doctor_looks(workspace, bundled, skill_homes,
                                                     monkeypatch, capsys):
    source, reference = bundled

    assert cli_main(["install-skill", "--harness", "dsh"]) == 0

    out = capsys.readouterr().out
    target = dsh_dir(workspace)
    assert (target / "SKILL.md").read_bytes() == NEW
    assert (target / "references" / "roadmap.md").read_bytes() == REF, "references follow"
    assert "[dsh]" in out and "installed" in out
    assert not any(path.exists() for path in skill_homes.values()), "not a user-level install"

    # The one path claim that matters: the installer wrote the file `doctor`
    # judges, and `doctor` answers `current` on it — no second spelling.
    monkeypatch.setenv("DSH_SESSION_ID", "704")
    assert target / "SKILL.md" == skill_install.workspace_skill_path(workspace)
    status, = skill_install.doctor_skill_statuses(source, workspace)
    assert (status.harness, status.state) == ("dsh", "current")
    assert status.path == target / "SKILL.md"


def test_a_second_run_is_current_and_touches_nothing(workspace, bundled, capsys):
    reference = bundled[1]
    assert cli_main(["install-skill", "--harness", "dsh"]) == 0
    capsys.readouterr()
    target = dsh_dir(workspace)
    before = (target / "SKILL.md").stat().st_mtime_ns

    assert cli_main(["install-skill", "--harness", "dsh"]) == 0

    again = capsys.readouterr().out
    assert "already current" in again
    assert (target / "SKILL.md").stat().st_mtime_ns == before, "an identical file is left alone"
    assert list(target.glob("SKILL.md.bak-*")) == [], "and nothing is backed up"
    assert (target / "references" / reference.name).read_bytes() == REF


def test_a_different_workspace_copy_is_backed_up_first(workspace, bundled, capsys):
    target = dsh_dir(workspace)
    target.mkdir(parents=True)
    (target / "SKILL.md").write_bytes(OLD)

    assert cli_main(["install-skill", "--harness", "dsh"]) == 0

    out = capsys.readouterr().out
    assert "updated" in out and "bak-" in out
    backups = list(target.glob("SKILL.md.bak-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == OLD, "the displaced file survives, byte for byte"
    assert (target / "SKILL.md").read_bytes() == NEW


def test_in_the_repository_the_source_and_the_target_are_one_file(monkeypatch, capsys):
    """Run at the repo root, dsh's copy is already this build's: `current`, no write.

    The repo ships ``.agents/skills/boardwise/SKILL.md`` as the byte-identical
    twin of the bundled ``.kimi-code`` one (`tests/test_doc_claims.py` guards
    that), so the honest answer there is "already current" — not a rewrite, and
    not a backup either.
    """
    monkeypatch.chdir(REPO)
    monkeypatch.setattr(
        "boardwise.resources.skill_md",
        lambda: REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md",
    )
    monkeypatch.setattr("boardwise.resources.skill_reference_paths", lambda: ())
    target_dir = REPO / ".agents" / "skills" / "boardwise"
    before_bytes = (target_dir / "SKILL.md").read_bytes()
    before_names = sorted(path.name for path in target_dir.iterdir())

    assert cli_main(["install-skill", "--harness", "dsh"]) == 0

    out = capsys.readouterr().out
    assert "already current" in out and "[dsh]" in out
    assert (target_dir / "SKILL.md").read_bytes() == before_bytes
    assert sorted(path.name for path in target_dir.iterdir()) == before_names, (
        "no backup, no references/, nothing new in the repository"
    )


def test_uninstall_removes_the_workspace_copy_and_says_when_there_is_none(
    workspace, bundled, capsys
):
    assert cli_main(["install-skill", "--harness", "dsh"]) == 0
    target = dsh_dir(workspace)
    capsys.readouterr()

    assert cli_main(["install-skill", "--uninstall", "--harness", "dsh"]) == 0

    removed = capsys.readouterr().out
    assert "[dsh]" in removed and "removed" in removed
    assert not (target / "SKILL.md").exists()
    assert not (target / "references").exists(), "our own routing docs go too"

    assert cli_main(["install-skill", "--uninstall", "--harness", "dsh"]) == 0
    assert "nothing to remove" in capsys.readouterr().out


def test_the_doctor_fix_names_the_command_instead_of_a_manual_copy(workspace, bundled,
                                                                   monkeypatch):
    """The fix line a dsh user reads must be runnable (704 follow-up).

    On the real machine `doctor` said the file was missing and `install-skill
    --harness dsh` said there was nothing to install, so the user copied the
    file out of ``_MEI`` by hand. The fix sentence is where that contradiction
    lived, so it has to carry the command and the behaviour that command has.
    """
    source, _reference = bundled
    monkeypatch.setenv("DSH_SESSION_ID", "704")
    status, = skill_install.doctor_skill_statuses(source, workspace)

    fix = cli_module._dsh_skill_fix(status)

    assert "boardwise install-skill --harness dsh" in fix
    assert "没有安装命令可跑" not in fix
    assert str(status.path) in fix, "the fix names the file doctor judged"
    for promise in ("already current", "bak-", "references/"):
        assert promise in fix, f"the fix has to be honest about {promise}"


def test_the_all_default_still_writes_no_agents_directory(workspace, bundled, skill_homes,
                                                          capsys):
    assert cli_main(["install-skill"]) == 0

    out = capsys.readouterr().out
    assert not (workspace / ".agents").exists(), "the default must not write the cwd"
    assert out.count("installed") == len(skill_install.HARNESSES)
    for directory in skill_homes.values():
        assert (directory / "SKILL.md").read_bytes() == NEW
    assert "[dsh]" in out and "nothing to install by default" in out

    assert cli_main(["install-skill", "--harness", "all"]) == 0
    assert not (workspace / ".agents").exists()
    assert capsys.readouterr().out.count("already current") == len(skill_install.HARNESSES)
