"""P3a: responses larger than 8 MiB through the official-channel transport.

The P1/P2 evidence closed the real CLI/DSH loop with a 148,377 B PNG, so the
"larger than 8 MiB" claim was never demonstrated. These tests pin only what the
production code already promises, on a **real OS child process**:

* ``subprocess_runner`` captures the whole byte stream (length, SHA-256, head
  and tail of the same capture) and the UTF-8 decode is derived from those bytes;
* the probe (``doctor``) and identity (``preflight_session``) consumers read a
  legal envelope larger than 8 MiB and their business result plus the recorded
  transport SHA-256 / Base64 agree with the original bytes;
* a timeout that happens after the child already wrote its answer keeps the
  bytes that really arrived, and only that child's tree is ended;
* truncated JSON, invalid UTF-8, a non-zero exit and an injected timeout are
  named refusals with the raw capture still diagnosable — never empty data,
  ``complete`` or ``runtimeVerified``.

Every size assertion is computed from bytes, never from an already truncated
value: a runner that keeps only a fragment, or a transport hash that stops
binding the original full payload, fails here.
"""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from boardwise import lceda_cli

LARGE_BYTES = 8 * 1024 * 1024

PROBE_HEAD = "BEGIN-大响应-中文-check-✓|"
PROBE_TAIL = "|END-✓-中文-大响应-done"
PATTERN = "row-0123456789abcdef-中文✓\n"

IDENTITY_PROJECT = "11111111-1111-4111-8111-111111111111"
IDENTITY_PAGE = "22222222-2222-4222-8222-222222222222"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _large_body(times: int | None = None) -> str:
    """Deterministic non-ASCII body measurably larger than 8 MiB."""
    unit = PATTERN.encode("utf-8")
    repeats = times if times is not None else LARGE_BYTES // len(unit) + 4096
    return PATTERN * repeats


def _large_stdout() -> bytes:
    return (PROBE_HEAD + _large_body() + PROBE_TAIL).encode("utf-8")


def _large_spec() -> dict[str, object]:
    """A compact argv recipe: the child rebuilds the body from pattern x times."""
    return {
        "head": PROBE_HEAD,
        "tail": PROBE_TAIL,
        "pattern": PATTERN,
        "repeats": LARGE_BYTES // len(PATTERN.encode("utf-8")) + 4096,
    }


def _rebuild(spec: dict[str, object]) -> bytes:
    return (
        str(spec["head"])
        + str(spec["pattern"]) * int(spec["repeats"])  # type: ignore[arg-type]
        + str(spec["tail"])
    ).encode("utf-8")


_CHILD_WRITER = (
    "import json, sys\n"
    "spec = json.loads(sys.argv[1])\n"
    "data = (spec['head'] + spec['pattern'] * int(spec['repeats']) + spec['tail']).encode('utf-8')\n"
    "sys.stdout.buffer.write(data)\n"
    "sys.stdout.buffer.flush()\n"
)


def test_real_os_child_over_8_mib_is_captured_whole():
    """The production runner keeps a >8 MiB pipe read, length and digest intact."""
    spec = _large_spec()
    expected = _rebuild(spec)
    assert len(expected) > LARGE_BYTES
    head = PROBE_HEAD.encode("utf-8")
    tail = PROBE_TAIL.encode("utf-8")
    argv = [sys.executable, "-c", _CHILD_WRITER, json.dumps(spec)]
    completed = lceda_cli.subprocess_runner(argv, 120.0)

    assert isinstance(completed, subprocess.CompletedProcess)
    assert completed.returncode == 0
    assert isinstance(completed.stdout, bytes)
    assert len(completed.stdout) == len(expected)
    assert len(completed.stdout) > LARGE_BYTES
    assert _sha256(completed.stdout) == _sha256(expected)
    assert completed.stdout[: len(head)] == head
    assert completed.stdout[-len(tail):] == tail
    # The UTF-8 decode is of that same byte stream, not a lossy re-encoding.
    decoded = completed.stdout.decode("utf-8")
    assert decoded == expected.decode("utf-8")
    assert "中文✓" in decoded
    assert completed.stderr == b""


def test_probe_consumes_a_legal_envelope_over_8_mib():
    """doctor sees the whole envelope; transport binds the exact original bytes."""
    blob = _large_body()
    text = json.dumps(
        {
            "ok": True,
            "value": {
                "connected": True,
                "note": "中文 ✓",
                "diagnostics": {"blob": blob},
            },
        },
        ensure_ascii=False,
    )
    raw = text.encode("utf-8")
    assert len(raw) > LARGE_BYTES

    result = lceda_cli.probe_cli_command(
        "official/lceda-pro.exe",
        "doctor",
        runner=lambda argv, timeout: SimpleNamespace(stdout=raw, stderr=b"", returncode=0),
    )

    assert result["ok"] is True, result["error"]
    assert result["format"] == "json"
    value = result["envelope"]["value"]
    assert value["connected"] is True
    # A truncated capture cannot produce the full blob from the parsed envelope.
    assert value["diagnostics"]["blob"] == blob
    transport = result["transport"]
    assert transport["stdout"] == text
    assert len(transport["stdout"].encode("utf-8")) == len(raw) > LARGE_BYTES
    assert transport["stdoutSha256"] == _sha256(raw)
    assert transport["stdoutBase64"] == base64.b64encode(raw).decode("ascii")
    assert base64.b64decode(transport["stdoutBase64"]) == raw


def test_identity_consumer_reads_an_envelope_over_8_mib():
    """The identity preflight also consumes the full >8 MiB capture."""
    blob = _large_body()
    text = json.dumps(
        {
            "ok": True,
            "value": {
                "hostVersion": "4.1.test",
                "diagnostics": {"blob": blob},
                "identity": {
                    "projectUuid": IDENTITY_PROJECT,
                    "pageUuid": IDENTITY_PAGE,
                    "pageType": "schematic",
                    "documentUuid": IDENTITY_PAGE,
                },
            },
        },
        ensure_ascii=False,
    )
    raw = text.encode("utf-8")
    assert len(raw) > LARGE_BYTES

    result = lceda_cli.preflight_session(
        "official/lceda-pro.exe",
        "sess-1",
        expected_project_uuid=IDENTITY_PROJECT,
        expected_page_uuid=IDENTITY_PAGE,
        expected_page_type=lceda_cli.PAGE_TYPE_SCHEMATIC,
        cli_version="v41.test",
        runner=lambda argv, timeout: SimpleNamespace(stdout=raw, stderr=b"", returncode=0),
    )

    assert result["error"] is None, result["error"]
    assert result["coverage"]["complete"] is True
    assert result["projectUuid"] == IDENTITY_PROJECT
    assert result["pageUuid"] == IDENTITY_PAGE
    assert result["unreadable"] == []
    transport = result["transport"]
    assert transport["stdout"] == text
    assert transport["stdoutSha256"] == _sha256(raw)
    assert transport["stdoutBase64"] == base64.b64encode(raw).decode("ascii")
    assert len(transport["stdout"].encode("utf-8")) > LARGE_BYTES


@pytest.mark.parametrize(
    "raw,returncode,expected_code",
    [
        # Truncated JSON: the child died (or the pipe closed) mid-document.
        (b'{"ok":true,"value":{"hostVersion":"4.1.test","identity":', 0, "INVALID_ENVELOPE"),
        # Invalid UTF-8 outside a JSON string: the replacement decode is not JSON.
        (b'{"ok":true,\xff\xfe\xfd"value":{"hostVersion":"4.1.test"}}', 0, "INVALID_ENVELOPE"),
        # Invalid UTF-8 inside a JSON string still cannot become a pass: it is a
        # named identity refusal, never complete=true or runtimeVerified.
        (b'{"ok":true,"value":{"note":"\xff\xfe\xfd","identity":{}}}', 0, "IDENTITY_UNREADABLE"),
        # A valid envelope is still not a pass when the child exited non-zero.
        (
            json.dumps(
                {
                    "ok": True,
                    "value": {
                        "hostVersion": "4.1.test",
                        "identity": {
                            "projectUuid": IDENTITY_PROJECT,
                            "pageUuid": IDENTITY_PAGE,
                            "pageType": "schematic",
                            "documentUuid": IDENTITY_PAGE,
                        },
                    },
                }
            ).encode("utf-8"),
            3,
            "PROCESS_ERROR",
        ),
    ],
)
def test_identity_consumer_names_each_failure_and_keeps_the_raw_capture(
    raw, returncode, expected_code,
):
    result = lceda_cli.preflight_session(
        "official/lceda-pro.exe",
        "sess-1",
        expected_project_uuid=IDENTITY_PROJECT,
        expected_page_uuid=IDENTITY_PAGE,
        expected_page_type=lceda_cli.PAGE_TYPE_SCHEMATIC,
        cli_version="v41.test",
        runner=lambda argv, timeout: SimpleNamespace(stdout=raw, stderr=b"", returncode=returncode),
    )

    assert result["coverage"]["complete"] is False
    assert result["error"]["code"] == expected_code
    assert result["projectUuid"] is None
    transport = result["transport"]
    # The refusal is diagnosable: the exact bytes (not the lossy decode) are
    # bound by SHA-256 and recoverable from Base64.
    assert transport["returncode"] == returncode
    assert transport["stdoutSha256"] == _sha256(raw)
    assert transport["stdoutBase64"] == base64.b64encode(raw).decode("ascii")
    assert base64.b64decode(transport["stdoutBase64"]) == raw


def test_identity_consumer_timeout_is_named_and_keeps_the_partial_bytes():
    """An injected TimeoutExpired is REQUEST_TIMEOUT, not an empty identity."""
    partial = _large_stdout()[: 512 * 1024]

    def runner(argv, timeout):
        raise subprocess.TimeoutExpired(argv, timeout, output=partial, stderr=b"still reading")

    result = lceda_cli.preflight_session(
        "official/lceda-pro.exe",
        "sess-1",
        expected_project_uuid=IDENTITY_PROJECT,
        expected_page_uuid=IDENTITY_PAGE,
        expected_page_type=lceda_cli.PAGE_TYPE_SCHEMATIC,
        cli_version="v41.test",
        runner=runner,
    )

    assert result["coverage"]["complete"] is False
    assert result["error"]["code"] == "REQUEST_TIMEOUT"
    transport = result["transport"]
    assert transport["stdoutSha256"] == _sha256(partial)
    assert transport["stdoutBase64"] == base64.b64encode(partial).decode("ascii")
    assert transport["stdout"].encode("utf-8") == partial
    assert transport["stderr"] == "still reading"


def test_real_os_timeout_after_a_full_answer_keeps_every_received_byte():
    """A real child that writes >8 MiB and then sleeps keeps those bytes on timeout."""
    spec = _large_spec()
    expected = _rebuild(spec)
    assert len(expected) > LARGE_BYTES
    child = _CHILD_WRITER + "import time\ntime.sleep(120)\n"
    argv = [sys.executable, "-c", child, json.dumps(spec)]
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        lceda_cli.subprocess_runner(argv, 3.0)

    exc = caught.value
    assert isinstance(exc.output, bytes)
    # Every byte the child managed to write is retained, not dropped on kill.
    assert len(exc.output) == len(expected)
    assert len(exc.output) > LARGE_BYTES
    assert _sha256(exc.output) == _sha256(expected)
    assert exc.output[: len(PROBE_HEAD.encode("utf-8"))] == PROBE_HEAD.encode("utf-8")
    assert exc.output[-len(PROBE_TAIL.encode("utf-8")):] == PROBE_TAIL.encode("utf-8")
