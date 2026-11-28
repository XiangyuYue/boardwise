"""621E5: the default backend mode is ``auto``.

One production change is under test here: with ``BOARDWISE_RUST_REVIEW`` unset or
empty, :func:`backend_mode` answers ``auto`` instead of ``off``. The three
explicit spellings keep their meaning exactly, and every other value is still
refused by name.

What this file pins, in order:

* **the default face** — unset, empty and blank are ``auto``; ``off``,
  ``require`` and ``auto`` stated are themselves; a spelling nobody defined still
  raises a named refusal carrying the value;
* **the default really engages Rust** — unset, plus a stub that answers
  ``version`` and ``review-math`` like the core, starts the handshake and one
  batch, and the findings are the same ``asdict`` fields as explicit ``off``'s
  with ``rules_errored`` left empty;
* **no binary is a fallback, not a failure** — a ``BOARDWISE_RUST_BIN`` naming a
  path that does not exist starts no process, writes no debug line, keeps
  ``rules_errored`` empty and produces ``off``'s findings;
* **``off`` starts nothing at all** — the frozen face, not even a handshake.

Every process here is a stub: no cargo and no built binary are needed, so the
default is testable on a machine that cannot run Rust. The batch stub answers
with the Python arithmetic, which 621A/621B already pinned — this file is about
*which backend the default picks*, not about the arithmetic itself.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import subprocess

import pytest

from boardwise import __version__ as BOARDWISE_VERSION
from boardwise.core import measuremath
from boardwise.core import reviewmath
from boardwise.core.designintent import DesignIntent, IntentSignal
from boardwise.core.geometry import (
    BoardGeometry,
    ComponentPlacement,
    LayerInfo,
    Point,
    TrackSegment,
)
from boardwise.rules import reviewmath as rules_reviewmath
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import TrackAmpacity, required_width_mil

LAYERS = {
    1: LayerInfo(layer_id=1, name="Top Layer", layer_type="TOP"),
    16: LayerInfo(layer_id=16, name="Inner2", layer_type="SIGNAL"),
}

#: What a matching binary answers ``version`` with, as the bytes stdout carries.
VERSION_ANSWER = {
    "schema": reviewmath.VERSION_SCHEMA,
    "command": reviewmath.VERSION_COMMAND,
    "exitCode": 0,
    "version": BOARDWISE_VERSION,
}


# ---------------------------------------------------------------------------
# a synthetic two-layer board: one 10 mil track per face, one 3 A declaration
# ---------------------------------------------------------------------------


def _track(ident: str, *, layer: int) -> TrackSegment:
    return TrackSegment(
        id=ident,
        net="IRbus",
        layer_id=layer,
        start=Point(0.0, 0.0),
        end=Point(1000.0, 0.0),
        width=10.0,
    )


def _board() -> BoardGeometry:
    return BoardGeometry(
        source="synthetic",
        name="SYNTH",
        layers=dict(LAYERS),
        components=[
            ComponentPlacement(id="c-J1", designator="J1", x=0.0, y=0.0, layer_id=1)
        ],
        pads=[],
        tracks=[_track("t1", layer=1), _track("t2", layer=16)],
        pours=[],
    )


def _ctx() -> PcbReviewContext:
    return PcbReviewContext(
        board=_board(),
        board_title="SYNTH",
        model=None,
        intent=DesignIntent(
            signals=[IntentSignal(net="IRbus", slots={"range": "3A"})], rails=[]
        ),
        module_of={},
    )


# ---------------------------------------------------------------------------
# the two process stubs: `version` and `review-math`, both answering like the core
# ---------------------------------------------------------------------------


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def _python_answer(payload: bytes) -> bytes:
    """The batch answer the Rust core gives, computed by the Python copy."""
    rows = []
    for query in json.loads(payload)["queries"]:
        value = required_width_mil(
            query["amps"], inner=query["inner"], thickness_mil=query["thicknessMil"]
        )
        rows.append(
            {
                "queryId": query["queryId"],
                "operation": query["operation"],
                "value": value,
                "displayMil": format(value, ".1f"),
            }
        )
    return json.dumps(
        {"schema": rules_reviewmath.RESULT_SCHEMA, "results": rows}
    ).encode("utf-8")


class Handshake:
    """``_run_version_process``: records the handshake and says a matching build."""

    def __init__(self):
        self.calls: list[list[str]] = []

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        return _completed(json.dumps(VERSION_ANSWER).encode("utf-8"))


class Batch:
    """``_run_process``: records every batch and answers it like the core."""

    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, argv, payload, timeout):
        self.calls.append({"argv": list(argv), "request": json.loads(payload)})
        return _completed(_python_answer(payload))

    @property
    def queries(self) -> list[dict]:
        return [query for call in self.calls for query in call["request"]["queries"]]


@pytest.fixture(autouse=True)
def _fresh_handshakes(monkeypatch):
    """Every test starts with no memoised verdicts (the memo is a process global)."""
    monkeypatch.setattr(reviewmath, "_HANDSHAKES", {})


def _seams(monkeypatch, process, version):
    """Wire both batch seams: the rule layer's alias and the shared core's.

    ``rules.reviewmath._run_process`` is the alias its ``_one_batch`` passes in,
    so patching only the core's would let a real (empty) file be executed and the
    batch would be "engaged" by *falling back* instead.
    """
    monkeypatch.setattr(reviewmath, "_run_process", process)
    monkeypatch.setattr(rules_reviewmath, "_run_process", process)
    monkeypatch.setattr(reviewmath, "_run_version_process", version)


def _findings(monkeypatch, mode: str | None) -> tuple[list[dict], list[str]]:
    """``pcb-track-ampacity``'s findings and ``rules_errored`` in one stated mode."""
    from boardwise.engines.review import _run_rules

    if mode is None:
        monkeypatch.delenv(reviewmath.MODE_ENV, raising=False)
    else:
        monkeypatch.setenv(reviewmath.MODE_ENV, mode)
    errored: list[str] = []
    found = _run_rules(_ctx(), [TrackAmpacity()], rules_errored=errored)
    return [asdict(finding) for finding in found], errored


# ---------------------------------------------------------------------------
# §1 the default face
# ---------------------------------------------------------------------------


def test_the_default_mode_is_auto(monkeypatch):
    assert reviewmath.backend_mode({}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: ""}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "   "}) == "auto"
    # …and the real environment, with the variable genuinely absent.
    monkeypatch.delenv(reviewmath.MODE_ENV, raising=False)
    assert reviewmath.backend_mode() == "auto"
    # The two delegating modules answer with the same default.
    assert rules_reviewmath.backend_mode({}) == "auto"
    assert measuremath.backend_mode({}) == "auto"


def test_the_three_explicit_modes_keep_their_meaning():
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "off"}) == "off"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: " require "}) == "require"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "auto"}) == "auto"
    assert reviewmath.MODES == ("off", "auto", "require")


def test_a_spelling_nobody_defined_is_still_refused_by_name():
    for value in ("AUTO", "python", "rust", "1", "on", "default"):
        for module in (reviewmath, rules_reviewmath):
            with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
                module.backend_mode({module.MODE_ENV: value})
            message = str(caught.value)
            assert value in message, message
            assert "refused" in message, message


# ---------------------------------------------------------------------------
# §2 the default really engages Rust, and the judgement does not move
# ---------------------------------------------------------------------------


def test_the_default_engages_the_rust_slice_and_reaches_off_s_findings(
    monkeypatch, tmp_path
):
    batch, handshake = Batch(), Handshake()
    _seams(monkeypatch, batch, handshake)
    binary = tmp_path / "boardwise-cli"
    binary.write_bytes(b"")
    monkeypatch.setenv(reviewmath.BINARY_ENV, str(binary))
    monkeypatch.delenv(reviewmath.DEBUG_ENV, raising=False)

    off_findings, off_errored = _findings(monkeypatch, "off")
    assert batch.calls == [] and handshake.calls == [], "off starts no process"

    auto_findings, auto_errored = _findings(monkeypatch, None)
    assert handshake.calls == [[str(binary), reviewmath.VERSION_COMMAND]]
    looks = [call["argv"][1] for call in batch.calls]
    assert looks == [reviewmath.DEFAULT_COMMAND], batch.calls
    # One process, two queries: the board's two faces, nothing else.
    assert len(batch.queries) == 2, batch.queries
    assert [query["queryId"] for query in batch.queries] == ["w0-outer", "w0-inner"]
    assert auto_errored == [] and off_errored == []
    assert auto_findings == off_findings
    assert [finding["severity"] for finding in auto_findings] == ["ERROR", "ERROR"]


# ---------------------------------------------------------------------------
# §3 no binary: the default falls back in Python, silently and without pollution
# ---------------------------------------------------------------------------


def test_without_a_binary_the_default_is_off_and_leaves_no_trace(monkeypatch, capsys):
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("a missing binary must start no process")

    _seams(monkeypatch, boom, boom)
    monkeypatch.setenv(reviewmath.BINARY_ENV, str(Path("/nonexistent/boardwise-cli")))
    monkeypatch.delenv(reviewmath.DEBUG_ENV, raising=False)

    off_findings, off_errored = _findings(monkeypatch, "off")
    capsys.readouterr()

    auto_findings, auto_errored = _findings(monkeypatch, None)
    captured = capsys.readouterr()
    assert auto_findings == off_findings
    assert auto_errored == [] and off_errored == []
    # A fallback is not a finding and not a report line: nothing is written.
    assert captured.out == "" and captured.err == ""


# ---------------------------------------------------------------------------
# §4 an explicit `off` starts nothing — the mode kept for debugging and rollback
# ---------------------------------------------------------------------------


def test_an_explicit_off_starts_no_process_even_with_a_binary(monkeypatch, tmp_path):
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    binary = tmp_path / "boardwise-cli"
    binary.write_bytes(b"")
    monkeypatch.setenv(reviewmath.BINARY_ENV, str(binary))

    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("off must not touch the Rust backend")

    _seams(monkeypatch, boom, boom)
    findings = TrackAmpacity().check(_ctx())
    assert [finding.severity for finding in findings] == ["ERROR", "ERROR"]
    messages = "\n".join(finding.message for finding in findings)
    assert "53.8 mil" in messages and "140.0 mil" in messages
