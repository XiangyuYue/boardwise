"""B03 — `checkup --timings`, the default-off stage observation.

The contract is in ``tasks/large_project_b03_checkup_timings.md``: without the
flag nothing is measured, printed or written (report.json, console, exit code
and verdict unchanged); with it, one JSON line per stage goes to stderr and an
additive ``timing`` section lands in report.json, with `skipped` / `error`
never dressed up as a successful 0 ms.

The input is the existing synthetic NC fixture `tests/fixtures/ch340_golden.epro2`
— no real project is read.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from boardwise import cli

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = FIXTURES / "ch340_golden.epro2"
SHELF = Path(__file__).resolve().parents[1] / "blocklib" / "parts.json"

STAGES = set(cli.CHECKUP_TIMING_STAGES)


def _checkup(tmp_path: Path, name: str, *extra: str) -> tuple[int, dict, Path]:
    out = tmp_path / name
    code = cli.main(
        [
            "checkup",
            "--file",
            str(GOLDEN),
            "--out",
            str(out),
            "--library",
            str(SHELF),
            *extra,
        ]
    )
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    return code, report, out


def _timing_lines(stderr: str) -> list[dict]:
    lines = []
    for line in stderr.splitlines():
        if "boardwise.checkup-timing/1" not in line:
            continue
        # A line that carries the schema must parse on its own: the event is a
        # JSON object, never a prose sentence with JSON glued on.
        lines.append(json.loads(line))
    return lines


def _normalised(report: dict, out: Path) -> str:
    """The report's bytes minus what two runs legitimately differ in.

    Only three things are removed: the run timestamp, the opt-in timing section
    (the thing under test), and the ``--out`` path that the report prints back
    to the reader (the two runs write to two directories). Nothing else is
    tolerated: a single changed reading fails the comparison.
    """
    body = json.loads(json.dumps(report))
    body.pop("generatedAt", None)
    body.pop("timing", None)
    text = json.dumps(body, ensure_ascii=False, sort_keys=True)
    for spelling in {
        str(out),
        str(out).replace("\\", "/"),
        # The report is a JSON document: a Windows path appears escaped there.
        json.dumps(str(out))[1:-1],
    }:
        text = text.replace(spelling, "<OUT>")
    return text


def test_default_off_is_silent_and_the_on_run_changes_nothing_else(
    tmp_path, capsys
):
    code_off, off, out_off = _checkup(tmp_path, "off")
    stdout_off, stderr_off = capsys.readouterr()
    code_on, on, out_on = _checkup(tmp_path, "on", "--timings")
    stdout_on, stderr_on = capsys.readouterr()

    # --- default off: no key, no event, same call/exit/verdict --------------
    assert "timing" not in off
    assert code_off == 3, "the synthetic fixture is incomplete, never a clean board"
    assert _timing_lines(stderr_off) == []
    assert "checkup-timing" not in stdout_off

    # --- on: one parseable JSON object per stage, plus one closing summary --
    events = _timing_lines(stderr_on)
    assert events, "the flag must print its events to stderr"
    assert all(event["schema"] == cli.CHECKUP_TIMINGS_SCHEMA for event in events)
    stages = {event["stage"]: event for event in events if event["event"] == "stage"}
    assert set(stages) == STAGES, "all seven stages, no more, no fewer"
    assert {event["event"] for event in events} == {"stage", "summary"}
    for name, event in stages.items():
        assert isinstance(event["ms"], (int, float)), name
        assert event["ms"] >= 0, name
        assert event["status"] in {"ok", "skipped", "error"}, name

    # --- honest statuses on this offline fixture ----------------------------
    timing = on["timing"]
    assert timing["schema"] == cli.CHECKUP_TIMINGS_SCHEMA
    assert timing["version"] == 1
    assert timing["enabled"] is True
    for name in ("model", "architecture", "rules"):
        assert timing["stages"][name]["status"] == "ok", name
    for name in ("drc", "pcb", "canvas"):
        # Offline there is no host DRC and this archive carries no PCB, so
        # these stages never ran — `skipped`, not a successful 0 ms.
        assert timing["stages"][name]["status"] == "skipped", name
        assert timing["stages"][name]["applicable"] is False, name
        assert timing["stages"][name]["ms"] == 0.0, name

    # --- write: measured for real, but not recordable in its own product ----
    write = timing["stages"]["write"]
    assert write["status"] == "not-recorded"
    assert write["recorded"] is False
    assert write["ms"] is None
    assert write["reason"]
    assert stages["write"]["status"] == "ok"
    assert stages["write"]["ms"] >= 0
    assert stages["write"]["files"] >= 5

    # --- the sum can never exceed the wall clock it was taken from ---------
    measured = [
        entry["ms"]
        for entry in timing["stages"].values()
        if entry["ms"] is not None
    ]
    assert sum(measured) <= timing["totalMs"] + 0.05
    assert timing["totalMs"] > 0
    summary = [event for event in events if event["event"] == "summary"][0]
    assert summary["totalMs"] == timing["totalMs"]
    assert summary["writeMs"] == stages["write"]["ms"]
    assert summary["wallMs"] >= summary["totalMs"]

    # --- everything the flag does not own is byte-identical -----------------
    assert code_on == code_off
    assert on["completion"]["verdict"] == off["completion"]["verdict"]
    assert on["summary"]["exitCode"] == off["summary"]["exitCode"]
    assert _normalised(on, out_on) == _normalised(off, out_off)
    normalised_stdout = stdout_on.replace(str(out_on), "<OUT>").replace(
        str(out_on).replace("\\", "/"), "<OUT>"
    )
    expected_stdout = stdout_off.replace(str(out_off), "<OUT>").replace(
        str(out_off).replace("\\", "/"), "<OUT>"
    )
    assert normalised_stdout == expected_stdout


def test_a_failed_stage_is_error_and_is_never_counted_as_ok(
    tmp_path, capsys, monkeypatch
):
    from boardwise.core import architecture as architecture_module

    def _boom(*_args, **_kwargs):
        raise RuntimeError("synthetic architecture failure")

    monkeypatch.setattr(architecture_module, "generate_architecture", _boom)

    code, report, _out = _checkup(tmp_path, "failed", "--timings")
    _stdout, stderr = capsys.readouterr()
    stage = report["timing"]["stages"]["architecture"]

    assert stage["status"] == "error", "a stage that raised is not a 0 ms success"
    assert stage["ms"] >= 0
    assert "synthetic architecture failure" in stage["reason"]
    # The existing contract for a failed skeleton stands: the key is absent,
    # no empty section is faked.
    assert "architecture" not in report
    # Its stderr event says the same thing, and the rest of the run still lands.
    events = {event["stage"]: event for event in _timing_lines(stderr) if event["event"] == "stage"}
    assert events["architecture"]["status"] == "error"
    assert code == report["summary"]["exitCode"]
    assert (Path(tmp_path) / "failed" / "report.json").is_file()


def test_pcb_and_canvas_are_timed_apart_and_never_nested(tmp_path, monkeypatch):
    """A real PCB + geometry canvas: pcb may not swallow the canvas stage.

    The regression the lead caught: ``pcb_started`` was read before
    ``_run_pcb_runner`` but the pcb entry was only recorded after
    ``_geometry_canvas_images``, so ``pcb.ms`` contained ``canvas.ms`` — the two
    stages overlapped and the recorded sum could exceed ``totalMs``. A 150 ms
    delay inside the canvas renderer proves the separation: a nested pcb entry
    would be ≥150 ms, an honest one is far below it.
    """
    import sys

    tests_dir = str(Path(__file__).resolve().parent)
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    import test_large_project_board_scope as helper

    project = helper._archive(tmp_path / "pcb.epro2", helper._stream())

    real_geometry_canvas = cli._geometry_canvas_images
    clock = 0.0

    def _slow_canvas(*args, **kwargs):
        nonlocal clock
        clock += 0.150
        return real_geometry_canvas(*args, **kwargs)

    # A logical clock, not wall-clock sleep: the 150 ms canvas window is fixed,
    # so xdist load cannot turn the separation assertion into a timing flake.
    monkeypatch.setattr(cli.time, "perf_counter", lambda: clock)
    monkeypatch.setattr(cli, "_geometry_canvas_images", _slow_canvas)

    out = tmp_path / "pcb-out"
    code = cli.main(
        [
            "checkup",
            "--file",
            str(project),
            "--out",
            str(out),
            "--library",
            str(helper.SHELF),
            "--timings",
        ]
    )
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    stages = report["timing"]["stages"]

    assert stages["pcb"]["status"] == "ok"
    assert stages["canvas"]["status"] == "ok"
    assert stages["canvas"]["images"] >= 1, "the geometry canvas really ran"
    assert stages["canvas"]["ms"] >= 140, "the injected 150 ms delay is in canvas"
    assert stages["pcb"]["ms"] < 140, "pcb must not contain the canvas stage"
    measured = [entry["ms"] for entry in stages.values() if entry["ms"] is not None]
    assert sum(measured) <= report["timing"]["totalMs"] + 0.05
    assert code == report["summary"]["exitCode"]
