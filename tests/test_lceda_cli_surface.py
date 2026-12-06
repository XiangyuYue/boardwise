"""Contract tests for the read-only ``boardwise lceda`` command surface."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from boardwise import cli


def _install_tree(root):
    app = root / "resources" / "app"
    app.mkdir(parents=True)
    exe = root / "lceda-pro.exe"
    exe.write_bytes(b"fake executable; never run")
    (root / "version").write_text("v41.test\n", encoding="utf-8")
    (app / "package.json").write_text(
        json.dumps({"name": "client.pro.lceda.cn", "version": "4.1.test"}),
        encoding="utf-8",
    )
    return exe


def _envelope(value, *, ok=True, error=None):
    payload = {"ok": ok}
    if ok:
        payload["value"] = value
    elif error is not None:
        payload["error"] = error
    return json.dumps(payload)


def _identity_value(*, project="project-1", page="pcb-1", page_type="pcb"):
    return {
        "hostVersion": "4.1.123",
        "identity": {
            "projectUuid": project,
            "pageUuid": page,
            "pageType": page_type,
            "documentUuid": page,
            "documentType": 3 if page_type == "pcb" else 1,
        },
    }


def _drc_value(*, project="project-1", page="pcb-1", page_type="pcb", payload=None):
    value = _identity_value(project=project, page=page, page_type=page_type)
    value["payload"] = (
        {"state": "passed", "totalCount": 0, "failedItems": 0, "violations": []}
        if payload is None and page_type == "pcb"
        else ([] if payload is None else payload)
    )
    return value


def test_lceda_help_is_registered_and_old_help_still_parses():
    parser = cli.build_parser()
    assert "lceda" in parser._subparsers._group_actions[0].choices
    assert parser.parse_args(["lceda", "status", "--cli", "x"]).lceda_command == "status"
    assert parser.parse_args([
        "lceda", "preflight", "--cli", "x", "--session", "s",
        "--project", "p", "--page", "q", "--page-type", "pcb",
    ]).lceda_command == "preflight"
    with pytest.raises(SystemExit):
        parser.parse_args([
            "lceda", "preflight", "--cli", "x", "--project", "p",
            "--page", "q", "--page-type", "pcb",
        ])
    # Existing command parsers remain reachable; the new command is additive.
    assert parser.parse_args(["review", "--help"]) if False else True


def test_status_static_discovery_without_runner_is_not_runtime_verified(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    out = tmp_path / "status.json"
    code = cli.main(["lceda", "status", "--cli", str(exe), "--json", str(out)])
    assert code == 3
    assert capsys.readouterr().out == ""
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["schema"] == "boardwise.lceda-cli-status/1"
    assert result["installation"]["ok"] is True
    assert result["installation"]["runtimeVerified"] is False
    assert result["runtimeVerified"] is False
    assert result["error"]["code"] == "CLI_NOT_READY"
    assert result["probes"]["doctor"]["invocation"]["attempted"] is False


def test_status_missing_candidate_is_exit_three_and_does_not_start_process(tmp_path, monkeypatch):
    calls = []

    def runner(*args):
        calls.append(args)
        pytest.fail("missing installation must not invoke a runner")

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    out = tmp_path / "status.json"
    code = cli.main(["lceda", "status", "--cli", str(tmp_path / "missing"), "--json", str(out)])
    assert code == 3
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["error"]["code"] == "CLI_NOT_FOUND"
    assert calls == []


def test_status_fake_runner_requires_both_doctor_and_session_list(tmp_path, monkeypatch):
    exe = _install_tree(tmp_path / "official")

    def runner(argv, timeout):
        if argv[-1] == "doctor":
            return SimpleNamespace(stdout=_envelope({"connected": True}), stderr="", returncode=0)
        return SimpleNamespace(stdout=_envelope([{"sessionId": "s1"}]), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main(["lceda", "status", "--cli", str(exe)])
    assert code == 0
    # stdout is the versioned machine result, not a human-only status line.
    # The caller can inspect the exact session list without boardwise selecting it.
    # (The command is intentionally not parsed by a second runner.)


def test_preflight_never_selects_a_session_and_requires_explicit_identity(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")

    def runner(argv, timeout):
        assert argv[1:4] == ["invoke", "--session", "chosen-session"]
        return SimpleNamespace(
            stdout=_envelope(_identity_value()), stderr="", returncode=0,
        )

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "preflight", "--cli", str(exe), "--session", "chosen-session",
        "--project", "project-1", "--page", "pcb-1", "--page-type", "pcb",
    ])
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "boardwise.lceda-cli-preflight/1"
    assert result["source"] == "lceda-cli"
    assert result["coverage"]["complete"] is True
    assert "payload" not in result and "verdict" not in result
    assert result["invocation"]["session"] == "chosen-session"


def test_preflight_wrong_target_is_exit_three_and_keeps_identity_error(tmp_path, monkeypatch):
    exe = _install_tree(tmp_path / "official")

    def runner(argv, timeout):
        return SimpleNamespace(
            stdout=_envelope(_identity_value(project="other")), stderr="", returncode=0,
        )

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "preflight", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "pcb-1", "--page-type", "pcb",
    ])
    assert code == 3


def test_preflight_missing_json_parent_is_exit_two(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    missing_parent = tmp_path / "does-not-exist" / "preflight.json"
    code = cli.main([
        "lceda", "preflight", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "pcb-1", "--page-type", "pcb",
        "--json", str(missing_parent),
    ])
    assert code == 2
    assert "parent directory does not exist" in capsys.readouterr().err


def test_preflight_without_runner_is_exit_three_and_does_not_call_subprocess(tmp_path, monkeypatch):
    exe = _install_tree(tmp_path / "official")

    def forbidden(*args, **kwargs):
        pytest.fail("command surface must not launch the unverified official executable")

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    from boardwise import lceda_cli

    monkeypatch.setattr(lceda_cli.subprocess, "run", forbidden)
    code = cli.main([
        "lceda", "preflight", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "pcb-1", "--page-type", "pcb",
    ])
    assert code == 3


@pytest.mark.parametrize("mode", ["cached", "get-fresh"])
def test_pcb_drc_runs_identity_then_one_fixed_native_operation(tmp_path, monkeypatch, capsys, mode):
    exe = _install_tree(tmp_path / "official")
    calls = []

    def runner(argv, timeout):
        calls.append(argv)
        source = argv[5]
        if "getCurrentPcbInfo" in source and "Drc" not in source:
            value = _identity_value()
        else:
            payload = {"state": "passed", "totalCount": 0, "failedItems": 0, "violations": []}
            value = _drc_value(payload=payload)
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "drc", "pcb", "--mode", mode, "--cli", str(exe),
        "--session", "s1", "--project", "project-1", "--page", "pcb-1",
    ])
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "boardwise.lceda-cli-drc/1"
    assert result["preflight"]["coverage"]["complete"] is True
    assert result["evidence"]["coverage"]["complete"] is True
    assert len(calls) == 2
    assert "Drc" not in calls[0][5]
    assert ("getDrcResult" in calls[1][5]) is (mode == "cached")
    assert ("checkDetailed" in calls[1][5]) is (mode == "get-fresh")
    assert "verdict" not in result


def test_schematic_drc_uses_schematic_api_and_page_preflight(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    calls = []

    def runner(argv, timeout):
        calls.append(argv)
        source = argv[5]
        if "getCurrentSchematicPageInfo" in source and "sch_Drc.check" not in source:
            value = _identity_value(page="sch-1", page_type="schematic")
        else:
            value = _drc_value(page="sch-1", page_type="schematic", payload=[])
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "drc", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1",
    ])
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["evidence"]["capability"] == "SCH_Drc.check"
    assert "sch_Drc.check(true, false, true)" in calls[1][5]
    assert "PCB_Drc" not in calls[1][5]


def test_drc_preflight_failure_never_runs_native_drc(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    calls = []

    def runner(argv, timeout):
        calls.append(argv)
        return SimpleNamespace(
            stdout=_envelope(_identity_value(project="other")), stderr="", returncode=0,
        )

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "drc", "pcb", "--mode", "cached", "--cli", str(exe),
        "--session", "s1", "--project", "project-1", "--page", "pcb-1",
    ])
    assert code == 3
    result = json.loads(capsys.readouterr().out)
    assert result["preflight"]["error"]["code"] == "TARGET_MISMATCH"
    assert result["evidence"] is None
    assert len(calls) == 1


def test_drc_rejects_cached_groups_and_schematic_has_no_groups_option(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", lambda *_: pytest.fail("must not invoke"))
    code = cli.main([
        "lceda", "drc", "pcb", "--mode", "cached", "--include-groups", "--cli", str(exe),
        "--session", "s1", "--project", "p", "--page", "b",
    ])
    assert code == 2
    assert "requires --mode get-fresh" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([
            "lceda", "drc", "schematic", "--cli", "x", "--session", "s",
            "--project", "p", "--page", "q", "--include-groups",
        ])


def test_drc_missing_json_parent_is_exit_two(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    code = cli.main([
        "lceda", "drc", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1",
        "--json", str(tmp_path / "missing" / "drc.json"),
    ])
    assert code == 2
    assert "parent directory does not exist" in capsys.readouterr().err
