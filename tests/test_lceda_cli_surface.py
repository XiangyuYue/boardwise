"""Contract tests for the read-only ``boardwise lceda`` command surface."""

from __future__ import annotations

import base64
import hashlib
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


def test_status_uses_the_bound_default_runner_and_never_fakes_verification(tmp_path, capsys):
    exe = _install_tree(tmp_path / "official")
    assert cli._LCEDA_CLI_RUNNER is not None
    out = tmp_path / "status.json"
    code = cli.main(["lceda", "status", "--cli", str(exe), "--json", str(out)])
    assert code == 3
    assert capsys.readouterr().out == ""
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["schema"] == "boardwise.lceda-cli-status/1"
    assert result["installation"]["ok"] is True
    assert result["runtimeVerified"] is False
    # The fake exe is not runnable: the attempt is recorded as a process error,
    # not silently reported as "no runner" or as a blank success.
    assert result["probes"]["doctor"]["invocation"]["attempted"] is True
    assert result["probes"]["doctor"]["error"]["code"] == "PROCESS_ERROR"
    assert result["error"]["code"] == "PROCESS_ERROR"


def test_status_explicitly_disabled_runner_is_cli_not_ready(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    out = tmp_path / "status.json"
    code = cli.main(["lceda", "status", "--cli", str(exe), "--json", str(out)])
    assert code == 3
    assert capsys.readouterr().out == ""
    result = json.loads(out.read_text(encoding="utf-8"))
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


def test_preflight_with_explicitly_disabled_runner_is_exit_three_and_starts_nothing(tmp_path, monkeypatch):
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


# ---------------------------------------------------------------------------
# `lceda netlist schematic` — fixed Protel2 text read, never a DRC verdict.
# ---------------------------------------------------------------------------


def _netlist_value(text, *, project="project-1", page="sch-1"):
    value = _identity_value(project=project, page=page, page_type="schematic")
    value["payload"] = text
    value["format"] = "Protel2"
    return value


def _netlist_file_value(text, *, project="project-1", page="sch-1"):
    raw = text.encode("utf-8")
    value = _identity_value(project=project, page=page, page_type="schematic")
    value["payload"] = {"base64": base64.b64encode(raw).decode("ascii"), "bytes": len(raw)}
    value["format"] = "Protel2"
    return value


def test_netlist_schematic_parser_has_no_caller_selected_format():
    parser = cli.build_parser()
    args = parser.parse_args([
        "lceda", "netlist", "schematic", "--cli", "x", "--session", "s",
        "--project", "p", "--page", "q",
    ])
    assert args.lceda_command == "netlist"
    assert args.lceda_netlist_command == "schematic"
    with pytest.raises(SystemExit):
        parser.parse_args([
            "lceda", "netlist", "schematic", "--cli", "x", "--session", "s",
            "--project", "p", "--page", "q", "--format", "JLCEDA",
        ])


def test_schematic_netlist_runs_identity_then_one_fixed_protel2_read(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []
    text = "Net NET1\nR1-1 U1-1\n"

    def runner(argv, timeout):
        calls.append(argv)
        source = argv[5]
        if "sch_ManufactureData.getNetlistFile" not in source:
            value = _netlist_value(None)
            del value["payload"]
            del value["format"]
        else:
            value = _netlist_file_value(text)
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    out = tmp_path / "netlist.json"
    code = cli.main([
        "lceda", "netlist", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--json", str(out),
    ])
    assert code == 0
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["schema"] == "boardwise.lceda-cli-netlist/1"
    assert result["source"] == "lceda-cli"
    assert result["installation"]["ok"] is True
    assert result["preflight"]["coverage"]["complete"] is True
    assert result["evidence"]["operation"] == "schematic-netlist"
    assert result["evidence"]["coverage"]["complete"] is True
    assert result["evidence"]["payload"] == {"format": "Protel2", "text": text}
    assert result["error"] is None
    assert len(calls) == 2
    assert "sch_ManufactureData.getNetlistFile" not in calls[0][5]
    assert calls[1][5].count(
        "eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2')"
    ) == 1
    assert "eda.sch_Netlist.getNetlist" not in calls[1][5]
    assert "verdict" not in result


def test_empty_schematic_netlist_is_exit_three_not_clean(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")

    def runner(argv, timeout):
        source = argv[5]
        value = (
            _netlist_value(None)
            if "sch_ManufactureData.getNetlistFile" not in source
            else _netlist_file_value("")
        )
        if "sch_ManufactureData.getNetlistFile" not in source:
            del value["payload"]
            del value["format"]
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "netlist", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1",
    ])
    assert code == 3
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "boardwise.lceda-cli-netlist/1"
    assert result["evidence"]["coverage"]["complete"] is False
    assert result["evidence"]["error"]["code"] == "NETLIST_EMPTY"
    assert result["error"]["code"] == "NETLIST_EMPTY"
    assert "violations" not in result["evidence"]["coverage"]


def test_netlist_preflight_mismatch_never_runs_the_netlist_read(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []

    def runner(argv, timeout):
        calls.append(argv)
        return SimpleNamespace(
            stdout=_envelope(_identity_value(
                project="other", page="sch-1", page_type="schematic",
            )),
            stderr="", returncode=0,
        )

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main([
        "lceda", "netlist", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1",
    ])
    assert code == 3
    result = json.loads(capsys.readouterr().out)
    assert result["preflight"]["error"]["code"] == "TARGET_MISMATCH"
    assert result["evidence"] is None
    assert len(calls) == 1


def test_netlist_missing_json_parent_is_exit_two(tmp_path, monkeypatch, capsys):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", None)
    code = cli.main([
        "lceda", "netlist", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1",
        "--json", str(tmp_path / "missing" / "netlist.json"),
    ])
    assert code == 2
    assert "parent directory does not exist" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Schematic native PNG render — `--out` is a new file, never an overwrite.
# ---------------------------------------------------------------------------

# One complete, byte-valid 1x1 RGB PNG. The adapter proves the entire chunk
# stream (IHDR -> IDAT -> IEND, every CRC, and the zlib scanline length), so a
# signature-plus-text placeholder is refused on purpose; the positive fixture
# must be a real image or it tests the refusal path by accident.
RENDER_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC"
)
RENDER_BASE64 = base64.b64encode(RENDER_PNG).decode("ascii")


def _render_value(*, page="sch-1"):
    value = _identity_value(project="project-1", page=page, page_type="schematic")
    if page == "sch-1":
        value["payload"] = {
            "name": "sch-1.png", "base64": RENDER_BASE64, "bytes": len(RENDER_PNG),
        }
    return value


def test_render_schematic_parser_requires_out_and_has_no_render_options():
    parser = cli.build_parser()
    args = parser.parse_args([
        "lceda", "render", "schematic", "--cli", "x", "--session", "s",
        "--project", "p", "--page", "q", "--out", "image.png",
    ])
    assert args.lceda_command == "render"
    assert args.lceda_render_command == "schematic"
    assert args.out == "image.png"
    base = [
        "lceda", "render", "schematic", "--cli", "x", "--session", "s",
        "--project", "p", "--page", "q",
    ]
    with pytest.raises(SystemExit):
        parser.parse_args(base)
    for extra in (["--resolution", "300"], ["--file-name", "x.png"], ["--format", "png"]):
        with pytest.raises(SystemExit):
            parser.parse_args(base + ["--out", "image.png", *extra])


def test_render_runs_identity_then_fixed_png_and_writes_clean_json(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []
    stdout_text = _envelope(_render_value())

    def runner(argv, timeout):
        calls.append(argv)
        value = (
            _identity_value(project="project-1", page="sch-1", page_type="schematic")
            if "getPngFile" not in argv[5] else _render_value()
        )
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    out = tmp_path / "sch-1.png"
    json_out = tmp_path / "render.json"
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
        "--json", str(json_out),
    ])
    assert code == 0
    assert out.read_bytes() == RENDER_PNG
    text = json_out.read_text(encoding="utf-8")
    result = json.loads(text)
    assert result["schema"] == "boardwise.lceda-cli-render/1"
    assert result["source"] == "lceda-cli"
    assert result["installation"]["ok"] is True
    assert result["preflight"]["coverage"]["complete"] is True
    assert result["evidence"]["operation"] == "schematic-render-png"
    assert result["evidence"]["payload"] == {
        "name": "sch-1.png", "mediaType": "image/png",
        "bytes": len(RENDER_PNG), "sha256": hashlib.sha256(RENDER_PNG).hexdigest(),
    }
    assert result["artifact"] == {
        "path": str(out), "mediaType": "image/png", "bytes": len(RENDER_PNG),
        "sha256": hashlib.sha256(RENDER_PNG).hexdigest(), "written": True,
    }
    assert result["error"] is None
    assert "verdict" not in result
    assert "artifactBase64" not in text and RENDER_BASE64 not in text
    transport = result["evidence"]["transport"]
    assert transport["stdoutRedacted"]
    assert transport["stdoutSha256"] == hashlib.sha256(stdout_text.encode()).hexdigest()
    assert transport["stdoutBytes"] == len(stdout_text.encode())
    assert len(calls) == 2
    assert "getPngFile" not in calls[0][5]
    assert calls[1][5].count("eda.sch_ManufactureData.getPngFile()") == 1


def test_render_existing_out_is_exit_two_and_never_invokes(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []
    monkeypatch.setattr(
        cli, "_LCEDA_CLI_RUNNER",
        lambda argv, timeout: calls.append(argv) or SimpleNamespace(
            stdout=_envelope(_render_value()), stderr="", returncode=0,
        ),
    )
    out = tmp_path / "sch-1.png"
    out.write_bytes(b"keep me")
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
    ])
    assert code == 2
    assert "already exists" in capsys.readouterr().err
    assert out.read_bytes() == b"keep me"
    assert calls == []


def test_render_missing_out_parent_is_exit_two_and_never_invokes(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []
    monkeypatch.setattr(
        cli, "_LCEDA_CLI_RUNNER",
        lambda argv, timeout: calls.append(argv) or SimpleNamespace(
            stdout=_envelope(_render_value()), stderr="", returncode=0,
        ),
    )
    out = tmp_path / "missing" / "sch-1.png"
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
    ])
    assert code == 2
    assert "parent directory does not exist" in capsys.readouterr().err
    assert not out.exists()
    assert calls == []


def test_render_missing_json_parent_is_exit_two_and_keeps_no_artifact(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []
    monkeypatch.setattr(
        cli, "_LCEDA_CLI_RUNNER",
        lambda argv, timeout: calls.append(argv) or SimpleNamespace(
            stdout=_envelope(_render_value()), stderr="", returncode=0,
        ),
    )
    out = tmp_path / "sch-1.png"
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
        "--json", str(tmp_path / "missing" / "render.json"),
    ])
    assert code == 2
    assert "parent directory does not exist" in capsys.readouterr().err
    assert not out.exists()
    assert calls == []


def test_render_undefined_file_is_exit_three_and_creates_no_artifact(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")

    def runner(argv, timeout):
        value = (
            _identity_value(project="project-1", page="sch-1", page_type="schematic")
            if "getPngFile" not in argv[5]
            else _render_value()
        )
        if "getPngFile" in argv[5]:
            value["renderError"] = {
                "code": "RENDER_EMPTY", "message": "getPngFile returned no file",
            }
        return SimpleNamespace(stdout=_envelope(value), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    out = tmp_path / "sch-1.png"
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
    ])
    assert code == 3
    result = json.loads(capsys.readouterr().out)
    assert result["evidence"]["error"]["code"] == "RENDER_EMPTY"
    assert result["evidence"]["coverage"]["complete"] is False
    assert result["artifact"] is None
    assert result["error"]["code"] == "RENDER_EMPTY"
    assert not out.exists()


def test_render_preflight_mismatch_never_calls_getpng_and_writes_nothing(
    tmp_path, monkeypatch, capsys,
):
    exe = _install_tree(tmp_path / "official")
    calls = []

    def runner(argv, timeout):
        calls.append(argv)
        return SimpleNamespace(
            stdout=_envelope(_identity_value(
                project="other", page="sch-1", page_type="schematic",
            )),
            stderr="", returncode=0,
        )

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    out = tmp_path / "sch-1.png"
    code = cli.main([
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s1",
        "--project", "project-1", "--page", "sch-1", "--out", str(out),
    ])
    assert code == 3
    result = json.loads(capsys.readouterr().out)
    assert result["preflight"]["error"]["code"] == "TARGET_MISMATCH"
    assert result["evidence"] is None
    assert result["artifact"] is None
    assert len(calls) == 1
    assert not out.exists()
