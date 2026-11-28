"""621E2: ``auto`` is Rust, and a **named** backend refusal falls back to Python.

The contract (``tasks/621e2_auto_mode.md``) says ``auto`` = try Rust, and on a
``ReviewMathBackendError`` answer the whole slice in Python — atomically, silently
and without becoming a broken rule. This file pins it in four groups:

1. **the mode face** — ``auto`` is accepted, the default is still ``off``, and
   every other spelling is still refused by name;
2. **the helper's contract** — :func:`boardwise.core.reviewmath.rust_or_python`
   is the one spelling of the switch: ``off``/``require``/``auto`` dispatch,
   **only** ``ReviewMathBackendError`` is swallowed (a programming error travels
   unchanged), the fallback is silent unless ``BOARDWISE_RUST_DEBUG`` is on, and
   then it is exactly one stderr line naming the slice;
3. **the three slices** this batch wires — ``pcb-track-ampacity``'s width batch,
   ``pcb-voltage-spacing``'s whole rule and ``pour_connectivity``'s touching
   pairs — each meet the four-way differential of §4: ``auto`` success equals
   ``require`` (same bytes, same process count), ``auto`` against three forced
   backend failures equals ``off`` (same bytes, zero pollution), ``require``
   against the same failures still raises by name, and the debug switch produces
   one line;
4. **the engine's half** — a fallback is not a broken rule: ``rules_errored``
   stays empty and the findings are ``off``'s own.

Every process here is a stub, so nothing in this file needs a Rust binary.
"""

from __future__ import annotations

from dataclasses import asdict
import inspect
import json
from pathlib import Path
import subprocess

import pytest

from boardwise.core import measure
from boardwise.core import measuremath
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.geometry import (
    BoardGeometry,
    LayerInfo,
    Point,
    TrackSegment,
)
from boardwise.rules import reviewmath
from boardwise.rules.pcb.ipc import TrackAmpacity, VoltageSpacing
from test_621b_track_ampacity_rust import Stub as WidthStub
from test_621b_track_ampacity_rust import _ctx, _two_layer_board
from test_621c_voltage_spacing_rust import _cases
from test_621d7_voltage_spacing_rule import RuleStub

LAYERS = {1: LayerInfo(layer_id=1, name="Top Layer", layer_type="TOP")}

#: The three slices this batch wires, and the slice name each one reports.
SLICES = {
    "widths": "pcb-track-ampacity width batch",
    "voltage-spacing": "pcb-voltage-spacing rule",
    "pour-connectivity": "pour_connectivity touching pairs",
}

#: §4's three forced backend failures: no binary, a foreign build, a crash.
FAILURES = ("no-binary", "wrong-version", "crash")


# ---------------------------------------------------------------------------
# the three slices, driven through their own public entry points
# ---------------------------------------------------------------------------


def _pour_board() -> BoardGeometry:
    """One net, two touching tracks and one apart: two islands, one process."""
    return BoardGeometry(
        source="synthetic",
        name="SYNTH",
        layers=dict(LAYERS),
        components=[],
        pads=[],
        tracks=[
            TrackSegment(
                id="t1", net="GND", layer_id=1,
                start=Point(0.0, 0.0), end=Point(100.0, 0.0), width=10.0,
            ),
            TrackSegment(
                id="t2", net="GND", layer_id=1,
                start=Point(100.0, 0.0), end=Point(200.0, 0.0), width=10.0,
            ),
            TrackSegment(
                id="t3", net="GND", layer_id=1,
                start=Point(0.0, 900.0), end=Point(100.0, 900.0), width=10.0,
            ),
        ],
        pours=[],
    )


def _run_slice(slice_name: str):
    """What this slice concludes, in the form both modes must agree on."""
    if slice_name == "widths":
        return [
            asdict(finding)
            for finding in TrackAmpacity().check(_ctx(_two_layer_board(), "3A"))
        ]
    if slice_name == "voltage-spacing":
        ctx, _ = _cases()["warn-24v-gnd"]
        return [asdict(finding) for finding in VoltageSpacing().check(ctx)]
    connectivity = measure.pour_connectivity(_pour_board(), "GND")
    return [
        connectivity.island_count,
        [sorted(island.element_ids) for island in connectivity.islands],
    ]


# ---------------------------------------------------------------------------
# stubs: one at each slice's own seam
# ---------------------------------------------------------------------------


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class PourStub:
    """The geometry kernel's ``touching_pairs``, answered by the same double loop."""

    def __init__(self) -> None:
        self.calls: list[list] = []

    def __call__(self, shapes_with_ids, **_kwargs):
        records = list(shapes_with_ids)
        self.calls.append(records)
        pairs = []
        for i in range(len(records)):
            for j in range(i + 1, len(records)):
                first, second = records[i][1], records[j][1]
                if first.bbox is None or second.bbox is None:
                    continue
                if measure._bbox_distance(first.bbox, second.bbox) > 1e-9:
                    continue
                if measure._touching(first, second):
                    pairs.append((i, j))
        return pairs


@pytest.fixture
def seams(monkeypatch):
    """Every slice's backend answered by a stub, with a binary path that need not exist."""
    widths, rules, pour = WidthStub(), RuleStub(), PourStub()
    monkeypatch.setattr(reviewmath, "_run_process", widths)
    monkeypatch.setattr(
        reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    monkeypatch.setattr(core_reviewmath, "_run_process", rules)
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    monkeypatch.setattr(measuremath, "touching_pairs", pour)
    return {"widths": widths, "voltage-spacing": rules, "pour-connectivity": pour}


def _install_failure(monkeypatch, kind: str) -> None:
    """Force one of §4's three backend failures, at the real seam, no stub left over."""
    monkeypatch.delenv(reviewmath.MODE_ENV, raising=False)
    if kind == "no-binary":
        monkeypatch.setenv(core_reviewmath.BINARY_ENV, "/nonexistent/boardwise-cli")
        return
    if kind == "wrong-version":
        # An existing file — this one — answering `version` with another build.
        monkeypatch.setenv(core_reviewmath.BINARY_ENV, str(Path(__file__)))
        document = {
            "schema": core_reviewmath.VERSION_SCHEMA,
            "command": core_reviewmath.VERSION_COMMAND,
            "exitCode": 0,
            "version": "0.0.0-not-this-build",
        }
        monkeypatch.setattr(
            core_reviewmath,
            "_run_version_process",
            lambda argv, timeout: _completed(json.dumps(document).encode("utf-8")),
        )
        return
    if kind == "crash":
        def crash(argv, payload, timeout):  # pragma: no cover - called, not inspected
            return _completed(b"", b'{"error":{"message":"segfault"}}', 3)

        for module in (reviewmath, core_reviewmath):
            monkeypatch.setattr(
                module, "resolve_binary", lambda environ=None: Path("boardwise-cli")
            )
            monkeypatch.setattr(module, "_run_process", crash)
        return
    raise AssertionError(f"unknown failure kind {kind!r}")


def _mode(monkeypatch, mode: str | None) -> None:
    if mode is None:
        monkeypatch.delenv(reviewmath.MODE_ENV, raising=False)
    else:
        monkeypatch.setenv(reviewmath.MODE_ENV, mode)


# ---------------------------------------------------------------------------
# §1 the mode face
# ---------------------------------------------------------------------------


def test_auto_is_one_of_the_three_modes_and_the_default_is_auto():
    assert reviewmath.MODES == ("off", "auto", "require")
    # 621E5: absent/empty is `auto`; the three explicit spellings do not move.
    assert reviewmath.backend_mode({}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: ""}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "off"}) == "off"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: " auto "}) == "auto"
    assert core_reviewmath.backend_mode({core_reviewmath.MODE_ENV: "auto"}) == "auto"
    assert measuremath.backend_mode({core_reviewmath.MODE_ENV: "auto"}) == "auto"
    for value in ("AUTO", "python", "rust", "1", "on"):
        for module in (reviewmath, core_reviewmath):
            with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
                module.backend_mode({module.MODE_ENV: value})
            assert value in str(caught.value), str(caught.value)


# ---------------------------------------------------------------------------
# §2 the shared helper's contract
# ---------------------------------------------------------------------------


def test_the_helper_signature_is_the_one_the_task_book_freezes():
    parameters = inspect.signature(core_reviewmath.rust_or_python).parameters
    assert list(parameters) == [
        "mode",
        "rust_fn",
        "python_fn",
        "slice_name",
        "environ",
    ]
    assert parameters["slice_name"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["environ"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["environ"].default is None


def test_off_calls_python_require_calls_rust_and_auto_prefers_rust():
    calls: list[str] = []

    def rust():
        calls.append("rust")
        return "rust"

    def python():
        calls.append("python")
        return "python"

    def both(mode):
        return core_reviewmath.rust_or_python(
            mode, rust, python, slice_name="unit"
        )

    assert both("off") == "python"
    assert both("require") == "rust"
    assert both("auto") == "rust"
    assert calls == ["python", "rust", "rust"]


def test_auto_falls_back_only_on_a_backend_refusal():
    def refusal():
        raise core_reviewmath.ReviewMathBackendError("no binary")

    mode = "auto"
    assert (
        core_reviewmath.rust_or_python(
            mode, refusal, lambda: "python", slice_name="unit", environ={}
        )
        == "python"
    )

    # A programming error is not an environment's answer: it travels unchanged.
    for error in (ValueError("bug"), KeyError("key"), RuntimeError("bug")):
        def broken(error=error):
            raise error

        with pytest.raises(type(error)):
            core_reviewmath.rust_or_python(
                mode, broken, lambda: "python", slice_name="unit", environ={}
            )


def test_require_does_not_fall_back_and_a_mode_nobody_defined_is_refused():
    def refusal():
        raise core_reviewmath.ReviewMathBackendError("no binary")

    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        core_reviewmath.rust_or_python("require", refusal, lambda: "python", slice_name="unit")
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        core_reviewmath.rust_or_python("sometimes", lambda: "rust", lambda: "python", slice_name="unit")
    assert "sometimes" in str(caught.value)
    assert "auto" in str(caught.value)


def test_the_fallback_is_silent_until_the_debug_switch_asks(capsys):
    def refusal():
        raise core_reviewmath.ReviewMathBackendError("no binary is there")

    for environ in ({}, {core_reviewmath.DEBUG_ENV: ""}, {core_reviewmath.DEBUG_ENV: "0"}):
        assert (
            core_reviewmath.rust_or_python(
                "auto", refusal, lambda: "python", slice_name="unit", environ=environ
            )
            == "python"
        )
    out, err = capsys.readouterr()
    assert (out, err) == ("", "")


def test_the_debug_switch_writes_exactly_one_line_naming_the_slice(capsys):
    def refusal():
        raise core_reviewmath.ReviewMathBackendError(
            "no binary is there: looked at a, b, c"
        )

    answer = core_reviewmath.rust_or_python(
        "auto",
        refusal,
        lambda: "python",
        slice_name="unit-slice",
        environ={core_reviewmath.DEBUG_ENV: "1"},
    )
    out, err = capsys.readouterr()
    assert answer == "python"
    assert out == ""
    assert err.count("\n") == 1, err
    assert "unit-slice" in err
    assert "no binary is there" in err
    assert core_reviewmath.MODE_ENV in err


# ---------------------------------------------------------------------------
# §4.1 auto success == require
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("slice_name", sorted(SLICES))
def test_auto_success_equals_require(monkeypatch, seams, slice_name):
    _mode(monkeypatch, "require")
    require = _run_slice(slice_name)
    calls = len(seams[slice_name].calls)

    _mode(monkeypatch, "auto")
    auto = _run_slice(slice_name)

    assert auto == require, slice_name
    assert len(seams[slice_name].calls) == calls + 1, "one more backend answer"


@pytest.mark.parametrize("slice_name", sorted(SLICES))
def test_auto_never_falls_back_when_the_backend_answers(
    monkeypatch, seams, slice_name, capsys
):
    _mode(monkeypatch, "off")
    off = _run_slice(slice_name)
    _mode(monkeypatch, "auto")
    dark = _run_slice(slice_name)
    monkeypatch.setenv(core_reviewmath.DEBUG_ENV, "1")
    loud = _run_slice(slice_name)
    out, err = capsys.readouterr()

    assert dark == off == loud, slice_name
    assert (out, err) == ("", ""), "a success says nothing, even in debug"


# ---------------------------------------------------------------------------
# §4.2 auto failure == off, with zero pollution
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", FAILURES)
@pytest.mark.parametrize("slice_name", sorted(SLICES))
def test_auto_failure_equals_off(monkeypatch, slice_name, kind, capsys):
    _mode(monkeypatch, "off")
    off = _run_slice(slice_name)

    _install_failure(monkeypatch, kind)
    _mode(monkeypatch, "auto")
    auto = _run_slice(slice_name)
    out, err = capsys.readouterr()

    assert auto == off, (slice_name, kind)
    assert (out, err) == ("", ""), "no debug switch, no bytes"


# ---------------------------------------------------------------------------
# §4.3 require against the same failures still raises by name
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", FAILURES)
@pytest.mark.parametrize("slice_name", sorted(SLICES))
def test_require_still_raises_by_name_on_the_same_failures(
    monkeypatch, slice_name, kind, capsys
):
    _install_failure(monkeypatch, kind)
    _mode(monkeypatch, "require")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _run_slice(slice_name)
    out, err = capsys.readouterr()
    assert str(caught.value)
    assert (out, err) == ("", "")


# ---------------------------------------------------------------------------
# §4.4 the diagnostic: one line, the slice's name, the original reason
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("slice_name", sorted(SLICES))
def test_the_debug_switch_names_the_slice_it_fell_back_for(
    monkeypatch, slice_name, capsys
):
    _mode(monkeypatch, "off")
    off = _run_slice(slice_name)

    _install_failure(monkeypatch, "crash")
    _mode(monkeypatch, "auto")
    monkeypatch.setenv(core_reviewmath.DEBUG_ENV, "1")
    auto = _run_slice(slice_name)
    out, err = capsys.readouterr()

    assert auto == off, slice_name
    assert out == ""
    assert err.count("\n") == 1, err
    assert SLICES[slice_name] in err, err
    assert "segfault" in err, "the original refusal's own words"


# ---------------------------------------------------------------------------
# §1 the engine's half: a fallback is not a broken rule
# ---------------------------------------------------------------------------


def test_an_auto_fallback_is_not_a_named_broken_rule(monkeypatch):
    from boardwise.engines.review import _run_rules

    ctx = _ctx(_two_layer_board(), "3A")

    _mode(monkeypatch, "off")
    off_collector: list[str] = []
    off = _run_rules(ctx, [TrackAmpacity()], rules_errored=off_collector)

    _install_failure(monkeypatch, "crash")
    _mode(monkeypatch, "auto")
    collector: list[str] = []
    findings = _run_rules(ctx, [TrackAmpacity()], rules_errored=collector)

    assert collector == []
    assert off_collector == []
    assert [asdict(finding) for finding in findings] == [
        asdict(finding) for finding in off
    ]
