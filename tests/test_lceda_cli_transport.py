"""Transport contract for the closed LCEDA CLI subprocess runner.

These tests pin the production wiring (``cli._LCEDA_CLI_RUNNER`` is a closed
subprocess runner, not ``None``) and the transport facts the previous batch
proved matter: bytes are captured and UTF-8 decoded, an exit-0 blank answer is
still refused by the existing JSON gate, a timeout keeps the bytes it saw and
ends only the timed-out child tree, and the argv is the adapter's existing
whitelist with no shell and no injected launch context.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from boardwise import cli, lceda_cli


def _install_tree(root):
    app = root / "resources" / "app"
    app.mkdir(parents=True)
    exe = root / "lceda-pro.exe"
    exe.write_bytes(b"not a real executable; never run")
    (root / "version").write_text("v41.test\n", encoding="utf-8")
    (app / "package.json").write_text(
        json.dumps({"name": "client.pro.lceda.cn", "version": "4.1.test"}),
        encoding="utf-8",
    )
    return exe


def _envelope(value, *, ok=True):
    payload = {"ok": ok}
    if ok:
        payload["value"] = value
    return json.dumps(payload).encode("utf-8")


def test_default_binding_is_the_closed_runner_and_not_none():
    assert cli._LCEDA_CLI_RUNNER is not None
    assert cli._LCEDA_CLI_RUNNER is cli._default_lceda_cli_runner
    # The default transport is the real subprocess runner: a missing executable
    # is an OSError, never a fabricated empty envelope.
    with pytest.raises(OSError):
        cli._LCEDA_CLI_RUNNER(
            [str(os.getcwd()), "no-such-lceda-cli.exe", "doctor"], 5.0,
        )


def test_runner_captures_raw_bytes_for_a_real_child():
    source = (
        "import sys; "
        "sys.stdout.buffer.write('中文✓'.encode('utf-8')); "
        "sys.stderr.buffer.write(b'err')"
    )
    completed = lceda_cli.subprocess_runner(
        [sys.executable, "-c", source], 30.0,
    )
    assert isinstance(completed, subprocess.CompletedProcess)
    assert completed.returncode == 0
    assert isinstance(completed.stdout, bytes)
    assert completed.stdout.decode("utf-8") == "中文✓"
    assert completed.stderr == b"err"


def test_probe_decodes_utf8_bytes_and_keeps_the_original_payload():
    text = json.dumps(
        {"ok": True, "value": {"connected": True, "note": "中文 ✓"}}, ensure_ascii=False,
    )
    raw = text.encode("utf-8")
    calls = []

    def runner(argv, timeout):
        calls.append((list(argv), timeout))
        return SimpleNamespace(stdout=raw, stderr=b"", returncode=0)

    result = lceda_cli.probe_cli_command("official/lceda-pro.exe", "doctor", runner=runner)
    assert calls == [(["official/lceda-pro.exe", "doctor"], 10.0)]
    assert result["ok"] is True
    assert result["transport"]["stdout"] == text
    assert result["transport"]["stdoutBase64"] == base64.b64encode(raw).decode("ascii")
    assert result["transport"]["stdoutSha256"] == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("payload", [b"", b"\r\n", b"\n\n", b" \r\n\t"])
def test_exit_zero_blank_bytes_is_never_runtime_verified(tmp_path, monkeypatch, payload):
    exe = _install_tree(tmp_path / "official")
    monkeypatch.setattr(
        cli, "_LCEDA_CLI_RUNNER",
        lambda argv, timeout: SimpleNamespace(stdout=payload, stderr=b"", returncode=0),
    )
    out = tmp_path / "status.json"
    code = cli.main(["lceda", "status", "--cli", str(exe), "--json", str(out)])
    assert code == 3
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["runtimeVerified"] is False
    assert result["installation"]["ok"] is True
    for probe in ("doctor", "session-list"):
        assert result["probes"][probe]["ok"] is False
        assert result["probes"][probe]["error"]["code"] == "INVALID_ENVELOPE"
        assert result["probes"][probe]["invocation"]["attempted"] is True


@pytest.mark.parametrize("payload,returncode,code", [
    (b"not json", 0, "INVALID_ENVELOPE"),
    (b'{"ok":true,"value":{}}', 3, "PROCESS_ERROR"),
])
def test_non_json_and_nonzero_exit_are_not_disguised(payload, returncode, code):
    result = lceda_cli.probe_cli_command(
        "official/lceda-pro.exe", "doctor",
        runner=lambda argv, timeout: SimpleNamespace(
            stdout=payload, stderr=b"", returncode=returncode,
        ),
    )
    assert result["ok"] is False
    assert result["error"]["code"] == code
    assert result["transport"]["returncode"] == returncode


def test_timeout_keeps_bytes_and_ends_only_the_child_pid(monkeypatch):
    recorded = []
    spawned = []
    real_popen = subprocess.Popen

    def recording_popen(argv, **kwargs):
        process = real_popen(argv, **kwargs)
        spawned.append(process.pid)
        return process

    def fake_kill(process):
        recorded.append(process.pid)
        process.kill()

    monkeypatch.setattr(lceda_cli.subprocess, "Popen", recording_popen)
    monkeypatch.setattr(lceda_cli, "_kill_process_tree", fake_kill)
    child = (
        "import os, sys, time; "
        "sys.stdout.buffer.write(str(os.getpid()).encode()); "
        "sys.stdout.flush(); time.sleep(60)"
    )
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        lceda_cli.subprocess_runner([sys.executable, "-c", child], 0.5)
    exc = caught.value
    assert isinstance(exc.output, bytes)
    # The child's own pid arrived as bytes; the kill named exactly the process
    # this runner spawned, and no other pid.
    assert exc.output.decode("ascii").strip().isdigit()
    assert len(spawned) == 1
    assert recorded == spawned


def test_tree_kill_argv_names_the_pid_only():
    assert lceda_cli._tree_kill_argv(4321) == ["taskkill", "/PID", "4321", "/T", "/F"]
    with pytest.raises(ValueError):
        lceda_cli._tree_kill_argv(0)


@pytest.mark.skipif(os.name != "nt", reason="taskkill tree termination is Windows-only")
def test_windows_tree_kill_invokes_taskkill_for_only_that_pid(monkeypatch):
    recorded = []

    def recorder(argv, **kwargs):
        recorded.append((list(argv), kwargs))
        return SimpleNamespace(returncode=0)

    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        with monkeypatch.context() as patch:
            patch.setattr(lceda_cli.subprocess, "run", recorder)
            lceda_cli._kill_process_tree(process)
    finally:
        process.kill()
        process.wait()
    assert len(recorded) == 1
    argv, kwargs = recorded[0]
    assert argv == ["taskkill", "/PID", str(process.pid), "/T", "/F"]
    assert kwargs["shell"] is False
    assert "env" not in kwargs


def test_runner_uses_shell_false_and_no_injected_context(monkeypatch):
    captured = {}
    real_popen = subprocess.Popen

    def recording_popen(argv, **kwargs):
        captured["argv"] = list(argv)
        captured["kwargs"] = kwargs
        return real_popen(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(lceda_cli.subprocess, "Popen", recording_popen)
        completed = lceda_cli.subprocess_runner(
            [sys.executable, "-c", "print(1)"], 30.0,
        )
    assert completed.returncode == 0
    assert captured["argv"] == [sys.executable, "-c", "print(1)"]
    assert captured["kwargs"]["shell"] is False
    assert "env" not in captured["kwargs"]
    assert "LCEDA_CLI_CTX" not in " ".join(captured["argv"])


def test_status_probe_argv_is_the_existing_whitelist(tmp_path, monkeypatch):
    exe = _install_tree(tmp_path / "official")
    seen = []

    def runner(argv, timeout):
        seen.append((list(argv), timeout))
        value = {"connected": True} if argv[-1] == "doctor" else [{"sessionId": "s1"}]
        return SimpleNamespace(stdout=_envelope(value), stderr=b"", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    code = cli.main(["lceda", "status", "--cli", str(exe)])
    assert code == 0
    assert seen == [
        ([str(exe), "doctor"], 10.0),
        ([str(exe), "session", "list"], 10.0),
    ]
