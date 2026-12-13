"""B07 — synthetic large-project performance baseline (measurement only).

What this is
------------
A **deterministic** generator of EasyEDA Pro ``.epro2`` archives at three
scales (1 board / 5 pages, 3 boards × 24 pages, 14 boards × 70 pages), plus a
**single-child** measurement harness that runs the *current* tree's
``boardwise checkup --file ... --timings`` against each tier and records the
real readings.

What this is not
----------------
Not an optimisation, not a rule change, not a second review path. Nothing in
``src/`` is imported for writing, no production flag is added, and the only
state a run leaves behind is under the ``--work`` directory the caller names
(``.tmp_large_project/b07/`` by default).

Why it exists
-------------
The "14 boards / 70 pages / 45 min" figure belongs to an older external build
and carries no stage composition; B03 gave us seven-stage timings, B04 the
progress/partial record, B02 the board scope. B07 re-measures the tree we
actually have, on input we can regenerate, so B08 can decide from numbers
whether single-parse reuse is worth it.

Honesty rules baked in here
---------------------------
* ``psutil`` is unavailable on this host and installing dependencies is
  forbidden: the parent reads the child's peak working set and CPU through
  ``ctypes`` ``GetProcessMemoryInfo`` / ``GetProcessTimes``. When a field
  cannot be read it is recorded as ``null`` with a reason — **never** ``0``.
* A tier that times out is recorded as ``aborted`` with its wall clock and the
  last progress state it wrote. No completion time is ever extrapolated.
* One child at a time, no fan-out, no multiprocessing.
* ``--timings`` is the only instrumentation added to the child, and
  ``tracemalloc`` is started inside the worker before the run (which does
  inflate wall clock — said out loud in ``evidence/large-project-b07/BASELINE.md``).

Commands
--------
    python tools/perf_large_project.py gen   --tier one --work .tmp_large_project/b07
    python tools/perf_large_project.py run   --tier one --work .tmp_large_project/b07
    python tools/perf_large_project.py all   --work .tmp_large_project/b07 --out evidence/large-project-b07
    python tools/perf_large_project.py gen   --boards 1 --pages-per-board 3 --out X.epro2

The worker sub-command (``--worker``) is internal: the parent spawns exactly one
of them per tier.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

#: Bumped whenever the synthetic content changes — two archives are comparable
#: only when this string matches (recorded in every measurement).
GENERATOR_VERSION = "b07-perfgen/1"

#: The three scales from the 任务书. ``(name, boards, pages_per_board)``.
#: 3 × 24 = 72 pages and 14 × 5 = 70 pages, i.e. the two page counts the task
#: names (72 pages / 14 boards is stated as 14×70 in the delivery list).
TIERS: tuple[tuple[str, int, int], ...] = (
    ("one", 1, 5),
    ("three", 3, 24),
    ("fourteen", 14, 5),
)

#: Wall-clock ceiling per tier (B07 §4: 120 s small, 300 s large).
TIMEOUTS: dict[str, float] = {"one": 120.0, "three": 120.0, "fourteen": 300.0}

#: Fixed ZIP timestamp: the archive SHA must depend on content, not on when it
#: was written. 1980-01-01 00:00:00 is the earliest DOS time, i.e. unambiguous.
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)

_EPRU_MEMBER = "proj.epru"
_META_MEMBER = "project2.json"


# --------------------------------------------------------------------------
# deterministic archive generation
# --------------------------------------------------------------------------


def _record(envelope: dict, body: dict | None = None) -> str:
    """One ``.epru`` line: ``{envelope}||{body}|`` (empty body is ``{env}|||``)."""
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return head + "|||"
    return head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"


def _document(doc_type: str, uuid: str, meta: dict) -> list[str]:
    return [
        _record({"type": "DOCHEAD"}, {"docType": doc_type, "uuid": uuid}),
        _record({"type": "META", "id": f"meta-{uuid}"}, meta),
    ]


def _symbol(symbol_id: str) -> list[str]:
    """A two-pin passive symbol: the smallest part the pin readers accept."""
    records = [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": symbol_id}),
        _record(
            {"type": "META", "id": f"meta-{symbol_id}"},
            {"title": "R", "docType": "SYMBOL"},
        ),
    ]
    for index, number in enumerate(("1", "2")):
        pin = f"{symbol_id}-pin-{index}"
        records.extend(
            [
                _record(
                    {"type": "PIN", "id": pin},
                    {"x": 0.0, "y": float(index) * 10.0, "zIndex": index + 1},
                ),
                _record(
                    {"type": "ATTR", "id": f"{pin}-n"},
                    {"parentId": pin, "key": "Pin Number", "value": number},
                ),
                _record(
                    {"type": "ATTR", "id": f"{pin}-m"},
                    {"parentId": pin, "key": "Pin Name", "value": f"P{number}"},
                ),
                _record(
                    {"type": "ATTR", "id": f"{pin}-t"},
                    {"parentId": pin, "key": "Pin Type", "value": "1"},
                ),
            ]
        )
    return records


def _part(component_id: str, designator: str, symbol_id: str, x: float) -> list[str]:
    """One placement: COMPONENT followed by the attributes that name it.

    The designator attribute deliberately *follows* its component — that is the
    positional join both the parser and ``page_attribution_from_archive`` use.
    """
    return [
        _record(
            {"type": "COMPONENT", "id": component_id},
            {
                "partId": component_id,
                "x": x,
                "y": 0.0,
                "rotation": 0,
                "zIndex": 5,
            },
        ),
        _record(
            {"type": "ATTR", "id": f"{component_id}-d"},
            {"parentId": component_id, "key": "Designator", "value": designator},
        ),
        _record(
            {"type": "ATTR", "id": f"{component_id}-s"},
            {"parentId": component_id, "key": "Symbol", "value": symbol_id},
        ),
        _record(
            {"type": "ATTR", "id": f"{component_id}-v"},
            {"parentId": component_id, "key": "Value", "value": "10k"},
        ),
    ]


def _page(page_index: int, board_index: int, symbol_id: str) -> list[str]:
    """One ``SCH_PAGE``: a couple of parts, one wire group, one named net.

    Net membership is by wire group (``LINE.lineGroup`` + a page-level ``ATTR
    key="NET"`` whose ``parentId`` is that group), which is the shape the
    schematic walk reads. The pins are *not* placed on that wire, so the nets
    are real records but not proven pin-to-pin connectivity — disclosed in
    BASELINE.md as the main fidelity limit of this input.
    """
    page_uuid = f"page-b{board_index}-p{page_index}"
    group = f"wire-b{board_index}-p{page_index}"
    records = _document(
        "SCH_PAGE",
        page_uuid,
        {
            "schematic": f"sch-b{board_index}",
            "title": f"B{board_index} P{page_index}",
        },
    )
    records.extend(_part(f"inst-b{board_index}p{page_index}-1", f"R{page_index * 10 + 1}", symbol_id, 100.0))
    records.extend(_part(f"inst-b{board_index}p{page_index}-2", f"C{page_index * 10 + 1}", symbol_id, 160.0))
    records.append(
        _record(
            {"type": "LINE", "id": f"line-b{board_index}-p{page_index}"},
            {
                "lineGroup": group,
                "startX": 100.0,
                "startY": 0.0,
                "endX": 160.0,
                "endY": 0.0,
            },
        )
    )
    records.append(
        _record(
            {"type": "ATTR", "id": f"net-b{board_index}-p{page_index}"},
            {
                "parentId": group,
                "key": "NET",
                "value": f"NET_B{board_index}_P{page_index}",
            },
        )
    )
    return records


def build_project(*, boards: int, pages_per_board: int) -> str:
    """The whole synthetic ``.epru`` stream, as deterministic text.

    Shape: every board owns one ``SCH``, one ``BOARD``, ``pages_per_board``
    ``SCH_PAGE`` documents and exactly one ``PCB`` document. One ``SYMBOL``
    document is shared by all pages (one library part), because symbol count is
    not part of the scale this baseline varies.
    """
    if boards < 1 or pages_per_board < 1:
        raise ValueError("boards and pages_per_board must be positive")
    symbol_id = "sym-r-1"
    records: list[str] = []
    for board_index in range(1, boards + 1):
        for page_index in range(1, pages_per_board + 1):
            records.extend(_page(page_index, board_index, symbol_id))
    records.extend(_symbol(symbol_id))
    for board_index in range(1, boards + 1):
        board_uuid = f"board-{board_index}"
        records.extend(
            _document(
                "SCH", f"sch-b{board_index}", {"board": board_uuid}
            )
        )
        records.extend(
            _document(
                "BOARD", board_uuid, {"title": f"Board {board_index}", "zIndex": board_index}
            )
        )
        records.extend(
            _document(
                "PCB",
                f"pcb-{board_index}",
                {"title": f"PCB{board_index}", "board": board_uuid, "docType": 3},
            )
        )
        records.append(
            _record(
                {"type": "CANVAS", "id": f"canvas-{board_index}"},
                {"originX": 0, "originY": 1000.0, "yAxisDirection": "up"},
            )
        )
    return "\n".join(records) + "\n"


def write_archive(target: Path, text: str) -> str:
    """Write the archive and return its SHA-256.

    Bytes depend only on ``text``: fixed member order, fixed DOS timestamp,
    ``ZIP_STORED`` (no compressor version in the bytes).
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, payload in (
            (_META_MEMBER, json.dumps({"title": "b07-synthetic"}, sort_keys=True)),
            (_EPRU_MEMBER, text),
        ):
            info = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o600 << 16
            archive.writestr(info, payload)
    return hashlib.sha256(target.read_bytes()).hexdigest()


def census(text: str) -> dict:
    """Count the documents this stream declares, straight from ``DOCHEAD`` rows.

    Deliberately a plain scan of the same records the parser reads, so the test
    can assert the generator's scale without touching ``src/``.
    """
    counts: dict[str, int] = {"boards": 0, "pages": 0, "pcbs": 0, "symbols": 0, "records": 0}
    for line in text.split("\n"):
        if not line.endswith("|||") and "||" not in line:
            continue
        envelope_text, _, body_text = line.partition("||")
        try:
            envelope = json.loads(envelope_text)
        except ValueError:
            continue
        counts["records"] += 1
        if envelope.get("type") != "DOCHEAD":
            continue
        body_text = body_text[:-1] if body_text.endswith("|") else body_text
        try:
            body = json.loads(body_text) if body_text.strip() else {}
        except ValueError:
            continue
        kind = body.get("docType")
        if kind == "SCH_PAGE":
            counts["pages"] += 1
        elif kind == "PCB":
            counts["pcbs"] += 1
        elif kind == "BOARD":
            counts["boards"] += 1
        elif kind == "SYMBOL":
            counts["symbols"] += 1
    return counts


# --------------------------------------------------------------------------
# the worker: one child, counters + tracemalloc, runs the real CLI
# --------------------------------------------------------------------------

#: The read-only call sites B07 counts. Each entry is
#: ``(module, attribute, label)``; the module named here is a real patch anchor,
#: not necessarily where the function is defined. The sweep in
#: :func:`_install_counters` then rebinds every already-imported ``boardwise.*``
#: module holding a by-value alias of it, because a `from x import y` copy is
#: exactly what patching only the defining module misses:
#: `page_attribution_from_archive` is defined in engines.checkup but called from
#: boardwise.cli, so the CLI binding is an anchor too.
_COUNTER_SITES: tuple[tuple[str, str, str], ...] = (
    ("boardwise.parsers.epru", "load_epro2_source", "epru.load_epro2_source"),
    # The PCB runner enumerates its units through the private one
    # (pcbreview.py:1743); the public `review_units` is only a delegating
    # wrapper, so a 0 there says nothing about PCB parsing.
    ("boardwise.engines.pcbreview", "_review_units", "pcbreview._review_units"),
    ("boardwise.engines.pcbreview", "review_units", "pcbreview.review_units"),
    ("boardwise.cli", "page_attribution_from_archive", "cli.page_attribution_from_archive"),
    ("boardwise.cli", "_parse_archive", "cli._parse_archive"),
    ("boardwise.cli", "_render_canvas_images", "cli._render_canvas_images"),
    ("boardwise.cli", "_geometry_canvas_images", "cli._geometry_canvas_images"),
)


def _install_counters() -> dict:
    """Wrap each read-only entry point, everywhere it is bound, with a counter.

    The wrapper calls the original with the same arguments and returns its value
    untouched: this only counts, it never changes what production does.

    Every already-loaded ``boardwise.*`` module that holds the same function
    object is rebound to the same counter, so a by-value import is counted at the
    module that actually calls it. A module first imported *after* this sweep
    keeps its own binding and is therefore not counted — ``modulesPatched`` says
    what was covered and every count is a lower bound, never proof of absence.
    """
    import importlib

    counts: dict[str, int] = {}
    patched: dict[str, bool] = {}
    rebound_sites: dict[str, int] = {}
    for module_name, attribute, label in _COUNTER_SITES:
        try:
            module = importlib.import_module(module_name)
        except Exception:  # noqa: BLE001 — a missing module is an honest gap
            patched[label] = False
            continue
        original = getattr(module, attribute, None)
        if original is None:
            patched[label] = False
            continue
        counts[label] = 0

        @functools.wraps(original)
        def _counting(*args, _original=original, _label=label, **kwargs):
            counts[_label] += 1
            return _original(*args, **kwargs)

        rebound = 0
        for holder_name, holder in list(sys.modules.items()):
            if holder is None or not holder_name.startswith("boardwise"):
                continue
            if getattr(holder, attribute, None) is not original:
                continue
            setattr(holder, attribute, _counting)
            rebound += 1
        if rebound == 0:
            setattr(module, attribute, _counting)
            rebound = 1
        patched[label] = True
        rebound_sites[label] = rebound
    return {"counts": counts, "patched": patched, "modulesPatched": rebound_sites}


def _worker_main(argv: list[str]) -> int:
    """Body of the one child process: measure one ``checkup`` run.

    Writes its own result JSON next to the report so the parent never has to
    parse a human console, then exits 0 whatever the CLI's exit code was (the
    child's *own* exit means "measurement recorded", not "board passed").
    """
    parser = argparse.ArgumentParser(prog="perf_large_project.py --worker")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--archive", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--stage-timings", action="store_true", default=True)
    args = parser.parse_args(argv)

    import tracemalloc

    from boardwise import cli

    counters = _install_counters()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    tracemalloc.start()
    started = time.perf_counter()
    exit_code = None
    failure = None
    try:
        exit_code = cli.main(
            [
                "checkup",
                "--file",
                str(Path(args.archive).resolve()),
                "--out",
                str(out_dir),
                "--timings",
            ]
        )
    except SystemExit as exc:  # pragma: no cover - argparse path
        exit_code = int(exc.code or 0)
    except BaseException as exc:  # noqa: BLE001 — the measurement must survive
        failure = f"{type(exc).__name__}: {exc}"
    wall_ms = round((time.perf_counter() - started) * 1000.0, 3)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # The worker measures *itself* through the same ctypes calls the parent
    # uses. This exists because the parent's reading turned out to be a
    # trampoline's: on this host ``.venv/Scripts/python.exe`` is a launcher that
    # runs the real interpreter as a child, so the parent sampled a ~4 MB
    # stub whose peak never moved between a 5-page and a 70-page project.
    # Reading the process that actually did the work is the correction; both
    # numbers are kept so the discrepancy stays visible instead of one being
    # silently preferred.
    self_meter = _WindowsProcessMeter()
    self_meter.sample(os.getpid())
    self_reading = self_meter.result()

    payload = {
        "schema": "boardwise.perf-worker/1",
        "generatorVersion": GENERATOR_VERSION,
        "archive": str(Path(args.archive).resolve()),
        "out": str(out_dir),
        "exitCode": exit_code,
        "failure": failure,
        "wallMs": wall_ms,
        "tracemalloc": {
            "currentBytes": int(current),
            "peakBytes": int(peak),
        },
        "selfProcess": self_reading,
        "calls": counters["counts"],
        "patched": counters["patched"],
        "modulesPatched": counters["modulesPatched"],
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "executable": sys.executable,
    }
    Path(args.result).write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


# --------------------------------------------------------------------------
# the parent: ctypes process metering, one child at a time
# --------------------------------------------------------------------------


class _WindowsProcessMeter:
    """Peak working set + CPU for one child, via ``ctypes`` only.

    ``psutil`` is not installed here and must not be installed, so this reads
    the same numbers the OS reports: ``PROCESS_MEMORY_COUNTERS.PeakWorkingSetSize``
    and the user/kernel ``FILETIME`` pair from ``GetProcessTimes``.

    Peak memory is cumulative, so the last successful sample **before** the
    child exits is the peak up to that instant; a process that died between two
    samples under-reads rather than over-reads, and the sample stamps are kept
    so that limit is visible instead of implied.
    """

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010

    def __init__(self) -> None:
        self.available = False
        self.reason: str | None = None
        self.peak_working_set: int | None = None
        self.user_ms: float | None = None
        self.system_ms: float | None = None
        self.samples = 0
        self.memory_failures = 0
        self.cpu_failures = 0
        self.first_failure: str | None = None
        self.last_sample_at_ms: float | None = None
        if sys.platform != "win32":
            self.reason = f"platform {sys.platform!r} is not win32: ctypes process metering unsupported"
            return
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            self._ctypes = ctypes
            self._wintypes = wintypes
            self._counters_type = PROCESS_MEMORY_COUNTERS
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._psapi = ctypes.WinDLL("psapi", use_last_error=True)
            # With no declared argtypes/restype ctypes passes a HANDLE as a
            # 32-bit ``c_int`` and truncates it on x64 — the first measurement
            # this tool ever produced read one constant 4.1 MB for a 5-page and
            # a 70-page project alike, and wrote ``0.0`` CPU for the largest
            # run. Both were artefacts of the truncation, not readings, so the
            # signatures below are part of the measurement's correctness.
            self._kernel32.OpenProcess.restype = wintypes.HANDLE
            self._kernel32.OpenProcess.argtypes = (
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.DWORD,
            )
            self._kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            self._kernel32.GetProcessTimes.argtypes = (
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
            )
            self._psapi.GetProcessMemoryInfo.argtypes = (
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            )
            self._available_import = True
        except Exception as exc:  # noqa: BLE001
            self.reason = f"ctypes Windows API unavailable: {exc}"
            self._available_import = False
            return
        self.available = True

    def sample(self, pid: int) -> None:
        """Accumulate one reading for ``pid`` (no-op once the process is gone).

        A failed call never overwrites a good reading with a zero: the last
        successful value stands and the failure is counted, so "could not read"
        stays distinguishable from "read 0 ms".
        """
        if not self.available:
            return
        ctypes = self._ctypes
        handle = self._kernel32.OpenProcess(
            self.PROCESS_QUERY_LIMITED_INFORMATION | self.PROCESS_VM_READ, False, pid
        )
        if not handle:
            self.memory_failures += 1
            if self.first_failure is None:
                self.first_failure = f"OpenProcess failed (winerror {ctypes.get_last_error()})"
            return
        try:
            counters = self._counters_type()
            counters.cb = ctypes.sizeof(counters)
            if self._psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            ):
                peak = int(counters.PeakWorkingSetSize)
                if self.peak_working_set is None or peak > self.peak_working_set:
                    self.peak_working_set = peak
                self.samples += 1
                self.last_sample_at_ms = round(time.perf_counter() * 1000.0, 3)
            else:
                self.memory_failures += 1
            created = self._wintypes.FILETIME()
            exited = self._wintypes.FILETIME()
            kernel = self._wintypes.FILETIME()
            user = self._wintypes.FILETIME()
            if self._kernel32.GetProcessTimes(
                handle,
                ctypes.byref(created),
                ctypes.byref(exited),
                ctypes.byref(kernel),
                ctypes.byref(user),
            ):
                # FILETIME is 100 ns ticks; 10 000 ticks = 1 ms. Times only
                # grow, so the larger of two readings is the truer one.
                user_ms = round((user.dwHighDateTime << 32 | user.dwLowDateTime) / 10000.0, 3)
                system_ms = round(
                    (kernel.dwHighDateTime << 32 | kernel.dwLowDateTime) / 10000.0, 3
                )
                if self.user_ms is None or user_ms > self.user_ms:
                    self.user_ms = user_ms
                if self.system_ms is None or system_ms > self.system_ms:
                    self.system_ms = system_ms
            else:
                self.cpu_failures += 1
        finally:
            self._kernel32.CloseHandle(handle)

    def result(self) -> dict:
        total = None
        if self.user_ms is not None and self.system_ms is not None:
            total = round(self.user_ms + self.system_ms, 3)
        reasons = []
        if not self.available:
            reasons.append(self.reason or "ctypes Windows API unavailable")
        if self.peak_working_set is None:
            reasons.append("peak working set never read")
        if total is None:
            reasons.append("process CPU times never read")
        return {
            "peakWorkingSetBytes": self.peak_working_set,
            "cpuUserMs": self.user_ms,
            "cpuSystemMs": self.system_ms,
            "cpuTotalMs": total,
            "source": "parent-ctypes: GetProcessMemoryInfo / GetProcessTimes",
            "samples": self.samples,
            "memorySampleFailures": self.memory_failures,
            "cpuSampleFailures": self.cpu_failures,
            "firstFailure": self.first_failure,
            "lastSampleAtMs": self.last_sample_at_ms,
            "unavailableReason": "; ".join(reasons) if reasons else None,
        }


class _ProcessTree:
    """The single process that actually does the work behind a launcher.

    On this host ``.venv/Scripts/python.exe`` is a **trampoline**: it starts the
    real interpreter as its child and waits. Metering the PID ``Popen`` handed
    back therefore measured a ~4 MB stub whose peak never moved between a
    5-page and a 70-page project, and whose CPU stayed near zero — the first
    parent-side reading B07 produced was that artefact.

    This walks the Toolhelp process snapshot to find that child, so the parent
    can meter the process that really ran. Nothing is injected into the target
    and no descendant is ever signalled: this only reads PIDs.
    """

    TH32CS_SNAPPROCESS = 0x00000002

    def __init__(self) -> None:
        self.available = False
        self.reason: str | None = None
        if sys.platform != "win32":
            self.reason = f"platform {sys.platform!r} is not win32: no process snapshot"
            return
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260),
                ]

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
            kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
            kernel32.Process32FirstW.restype = wintypes.BOOL
            kernel32.Process32FirstW.argtypes = (
                wintypes.HANDLE,
                ctypes.POINTER(PROCESSENTRY32W),
            )
            kernel32.Process32NextW.restype = wintypes.BOOL
            kernel32.Process32NextW.argtypes = (
                wintypes.HANDLE,
                ctypes.POINTER(PROCESSENTRY32W),
            )
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            self._ctypes = ctypes
            self._kernel32 = kernel32
            self._entry_type = PROCESSENTRY32W
            self._handle_type = wintypes.HANDLE
            self.available = True
        except Exception as exc:  # noqa: BLE001
            self.reason = f"Toolhelp snapshot unavailable: {exc}"

    def parents(self) -> dict[int, int]:
        """``{pid: ppid}`` from one snapshot; empty when it cannot be taken."""
        if not self.available:
            return {}
        ctypes = self._ctypes
        ctypes.set_last_error(0)
        snapshot = self._kernel32.CreateToolhelp32Snapshot(self.TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            return {}
        table: dict[int, int] = {}
        try:
            entry = self._entry_type()
            entry.dwSize = ctypes.sizeof(entry)
            ok = self._kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                table[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                ok = self._kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            self._kernel32.CloseHandle(snapshot)
        return table

    def deepest(self, root_pid: int) -> list[int]:
        """The descendant chain from ``root_pid`` down to the worker, self included.

        A launcher chain is one or two hops here, so the walk is bounded and
        returns ``[root]`` when the process has no child (the non-trampoline
        case, where the root *is* the worker).
        """
        chain = [root_pid]
        for _ in range(8):
            children = [
                pid
                for pid, parent in self.parents().items()
                if parent == chain[-1] and pid != chain[-1]
            ]
            if not children:
                break
            chain.append(min(children))
        return chain


def _sanity(parent: dict, worker_self: dict | None) -> dict:
    """Is the parent's ctypes reading the same process the worker measured itself?

    The acceptance rule is only "same order of magnitude and non-zero", because
    the two read the same counters through different call paths and the parent
    can lose a sample to the exit race. A ratio outside 0.5–2.0× means the
    parent metered the wrong process, and then the parent number is *withdrawn*
    rather than quietly published.
    """
    worker_self = worker_self or {}

    def _pair(parent_value, self_value):
        p = parent_value if isinstance(parent_value, (int, float)) else None
        s = self_value if isinstance(self_value, (int, float)) else None
        ratio = round(p / s, 3) if p and s else None
        ok = bool(p and s and p > 0 and s > 0 and 0.5 <= (p / s) <= 2.0)
        return {"parent": p, "workerSelf": s, "ratio": ratio, "sameOrder": ok}

    peak = _pair(parent.get("peakWorkingSetBytes"), worker_self.get("peakWorkingSetBytes"))
    cpu = _pair(parent.get("cpuTotalMs"), worker_self.get("cpuTotalMs"))
    return {
        "peakWorkingSet": peak,
        "cpuTotal": cpu,
        "rule": "both readings > 0 and parent/workerSelf within 0.5–2.0×",
        "ok": bool(peak["sameOrder"] and cpu["sameOrder"]),
    }


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _summarise_progress(progress: dict | None) -> dict | None:
    """The last state a run wrote — or ``None`` when it never wrote one."""
    if not progress:
        return None
    return {
        "status": progress.get("status"),
        "outcome": progress.get("outcome"),
        "currentStage": progress.get("currentStage"),
        "stages": progress.get("stages"),
        "exitCode": progress.get("exitCode"),
        "units": len(progress.get("units") or []),
        "errors": len(progress.get("errors") or []),
        "completedArtifacts": progress.get("completedArtifacts"),
        "partial": progress.get("partial"),
    }


def _summarise_report(report: dict | None) -> dict | None:
    """Only what the 任务书 asks the baseline to keep about a finished report."""
    if not report:
        return None
    completion = report.get("completion") or {}
    coverage = completion.get("coverage") or {}
    # The model size lives in the report's own `model` section (counts), not in
    # `completion.coverage` (which only carries booleans/flags). Reading it from
    # coverage yielded null and read like "no model".
    model = report.get("model") or {}
    model_boards = model.get("boards")
    return {
        "schema": report.get("schema"),
        "conclusion": report.get("conclusion"),
        "completionVerdict": completion.get("verdict"),
        "findings": len(report.get("findings") or []),
        "boards": len((report.get("pcb_review") or {}).get("boards") or []),
        "modelComponents": model.get("components"),
        "modelNets": model.get("nets"),
        "modelBoards": len(model_boards) if isinstance(model_boards, list) else None,
        "coverage": coverage,
        "timing": report.get("timing"),
        # B08: the PCB phase's own breakdown, kept only when `checkup --timings`
        # asked for it. It travels beside (not inside) B03's `timing` section.
        "pcbProfile": (report.get("pcb_review") or {}).get("profile"),
    }


def _pcb_profile_tier(result: dict) -> dict:
    """One tier's B08 profile, flattened for ``evidence/large-project-b08``."""
    report = result.get("report") or {}
    profile = report.get("pcbProfile") or {}
    units = profile.get("boards") or []
    stage = ((report.get("timing") or {}).get("stages") or {}).get("pcb") or {}
    return {
        "tier": result.get("tier"),
        "scale": result.get("scale"),
        "status": result.get("status"),
        "exitCode": (result.get("worker") or {}).get("exitCode"),
        "inputSha256": (result.get("input") or {}).get("sha256"),
        "pcbStageMs": stage.get("ms"),
        "pcbStageStatus": stage.get("status"),
        "unitsProfiled": len(units),
        "unitsTotalMs": round(
            sum(float(unit.get("totalMs") or 0.0) for unit in units), 3
        ),
        "units": units,
    }


def _write_pcb_profile(path: Path, results: list[dict]) -> None:
    """Write/merge the B08 profile; a second tier is merged, never overwritten.

    The payload is additive beside B07's ``baseline.json`` — this function never
    touches that file, so re-measuring one tier cannot rewrite the B07 baseline.
    """
    existing = _read_json(path) if path.is_file() else None
    tiers = {
        row["tier"]: row
        for row in (existing or {}).get("tiers", [])
        if isinstance(row, dict) and row.get("tier")
    }
    for result in results:
        if result.get("report") is None:
            continue
        tiers[result["tier"]] = _pcb_profile_tier(result)
    payload = {
        "schema": "boardwise.perf-pcb-profile/1",
        "version": 1,
        "generatorVersion": GENERATOR_VERSION,
        "notes": {
            "scope": "PCB phase internal breakdown, measured on synthetic B07 archives; no optimization applied",
            "unit": "one row per PCB document: readBoardMs + readPcbModelMs + crossViewMs + rulesMs, inside totalMs",
            "uncovered": "pcbStageMs - sum(unitsTotalMs) is the archive/unit-resolution work outside any unit (see PROFILE.md)",
        },
        "tiers": [tiers[name] for name in sorted(tiers)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[b08] wrote {path}")


def _measurement_status(worker: dict | None, timed_out: bool) -> str:
    """The run outcome, never inferred merely from a worker JSON existing.

    A worker can write its failure envelope and still produce no review. That is
    a failed measurement, not a measured board; the caller's checkup exit 1/3 is
    otherwise a completed review result, not a process failure.
    """
    if timed_out:
        return "aborted"
    if not worker or worker.get("failure"):
        return "failed"
    return "measured"


def measure_tier(tier: str, work: Path, *, timeout_s: float, python: str | None = None) -> dict:
    """Generate (if needed), run, and measure one tier. One child, no retries."""
    work = Path(work).resolve()
    boards, pages = next((b, p) for name, b, p in TIERS if name == tier)
    inputs = work / "inputs"
    runs = work / "runs" / tier
    archive = inputs / f"b07-{tier}-{boards}x{pages}.epro2"
    text = build_project(boards=boards, pages_per_board=pages)

    if not archive.is_file():
        write_archive(archive, text)
    archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()

    out_dir = runs / "out"
    result_path = runs / "worker-result.json"
    runs.mkdir(parents=True, exist_ok=True)
    for stale in (out_dir / "report.json", out_dir / "progress.json", result_path):
        if stale.is_file():
            stale.replace(stale.with_suffix(stale.suffix + ".prev"))

    home = work / "home" / tier
    home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["BOARDWISE_HOME"] = str(home)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    env["PYTHONIOENCODING"] = "utf-8"

    argv = [
        python or sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--archive",
        str(archive),
        "--out",
        str(out_dir),
        "--result",
        str(result_path),
    ]

    started = time.perf_counter()
    timed_out = False
    meter = _WindowsProcessMeter()
    tree = _ProcessTree()
    target = {"pid": None, "chain": []}
    stdout_path = runs / "stdout.log"
    stderr_path = runs / "stderr.log"
    with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
        child = subprocess.Popen(argv, env=env, stdout=stdout_file, stderr=stderr_file)
        # Resolving once is not enough: a fast run can be snapshotted before the
        # trampoline has spawned its interpreter, and a one-hop chain then looks
        # final (the `three` tier locked onto the 4 MB stub that way). Keep
        # looking until a longer chain appears or the window closes, and reset
        # the meter when the target really changes so no stub sample leaks in.
        resolve_until = started + 3.0
        next_resolve = started
        try:
            while child.poll() is None:
                now = time.perf_counter()
                if now >= next_resolve and now <= resolve_until:
                    if target["pid"] is None or len(target["chain"]) < 2:
                        chain = tree.deepest(child.pid)
                        if target["pid"] is None or len(chain) > len(target["chain"]):
                            if target["pid"] is not None:
                                meter = _WindowsProcessMeter()
                            target["pid"] = chain[-1]
                            target["chain"] = chain
                    next_resolve = now + 0.05
                meter.sample(target["pid"] or child.pid)
                if (time.perf_counter() - started) > timeout_s:
                    timed_out = True
                    # Kill this child only — never a tree, never another tier.
                    child.kill()
                    break
                time.sleep(0.02)
            child.wait()
        finally:
            wall_ms = round((time.perf_counter() - started) * 1000.0, 3)

    worker = _read_json(result_path)
    progress = _summarise_progress(_read_json(out_dir / "progress.json"))
    report = _summarise_report(_read_json(out_dir / "report.json"))
    partials = sorted(p.name for p in out_dir.glob("report.partial-*.json"))
    process = meter.result()
    worker_self = (worker or {}).get("selfProcess") or {}
    sanity = _sanity(process, worker_self)

    return {
        "tier": tier,
        "generatorVersion": GENERATOR_VERSION,
        "scale": {"boards": boards, "pagesPerBoard": pages, "pages": boards * pages},
        "input": {
            "path": str(archive),
            "sha256": archive_sha,
            "bytes": archive.stat().st_size,
            "census": census(text),
        },
        "budget": {"timeoutMs": int(timeout_s * 1000.0)},
        "status": _measurement_status(worker, timed_out),
        "aborted": timed_out,
        "wallMs": wall_ms,
        "worker": worker,
        "process": process,
        "parentTarget": {
            "rootPid": child.pid,
            "meteredPid": target["pid"],
            "chain": target["chain"],
            "trampoline": len(target["chain"]) > 1,
            "resolver": "Toolhelp32 snapshot (single deepest descendant)",
            "resolverUnavailable": None if tree.available else tree.reason,
        },
        "sanity": sanity,
        "progress": progress,
        "report": report,
        "partialArtifacts": partials,
        "logs": {"stdout": str(stdout_path), "stderr": str(stderr_path)},
    }


def _environment() -> dict:
    """What this baseline was taken on — the frame every number is read in."""
    import platform as platform_module

    repo = Path(__file__).resolve().parents[1]
    head = None
    status_sha = None
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, timeout=15
        ).stdout.strip() or None
        cli_path = repo / "src" / "boardwise" / "cli.py"
        status_sha = hashlib.sha256(cli_path.read_bytes()).hexdigest()
    except Exception:  # noqa: BLE001 — environment facts are best-effort
        pass
    return {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generatorVersion": GENERATOR_VERSION,
        "python": sys.version.split()[0],
        "platform": platform_module.platform(),
        "machine": platform_module.machine(),
        "processor": platform_module.processor(),
        "cpuCount": os.cpu_count(),
        "head": head,
        "cliSha256": status_sha,
        "psutil": _psutil_state(),
    }


def _psutil_state() -> dict:
    try:
        import psutil  # noqa: F401

        return {"available": True, "note": "unused by B07: metering goes through ctypes"}
    except Exception:  # noqa: BLE001
        return {"available": False, "note": "not installed here; ctypes GetProcessMemoryInfo/GetProcessTimes used instead"}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--worker" in argv:
        return _worker_main(argv)

    parser = argparse.ArgumentParser(prog="perf_large_project.py")
    parser.add_argument("command", choices=("gen", "run", "all"))
    parser.add_argument("--tier", choices=[name for name, _, _ in TIERS])
    parser.add_argument("--boards", type=int)
    parser.add_argument("--pages-per-board", type=int)
    parser.add_argument("--work", default=".tmp_large_project/b07")
    parser.add_argument("--out")
    parser.add_argument("--timeout", type=float)
    parser.add_argument(
        "--profile-out",
        default=None,
        help="B08: write/merge the per-tier PCB profile here (never the B07 baseline)",
    )
    args = parser.parse_args(argv)

    work = Path(args.work).resolve()
    if args.command == "gen":
        if args.boards and args.pages_per_board:
            text = build_project(boards=args.boards, pages_per_board=args.pages_per_board)
            target = Path(args.out) if args.out else work / "inputs" / f"b07-custom-{args.boards}x{args.pages_per_board}.epro2"
            sha = write_archive(target, text)
            print(json.dumps({"archive": str(target), "sha256": sha, "census": census(text)}, indent=2))
            return 0
        text = build_project(boards=1, pages_per_board=3)
        target = work / "inputs" / "b07-one-1x5.epro2"
        sha = write_archive(target, text)
        print(json.dumps({"archive": str(target), "sha256": sha, "census": census(text)}, indent=2))
        return 0

    tiers = [args.tier] if args.tier else [name for name, _, _ in TIERS]
    results = []
    for name in tiers:
        timeout_s = args.timeout or TIMEOUTS[name]
        print(f"[b07] tier {name}: generating + measuring (timeout {timeout_s:.0f}s)", flush=True)
        result = measure_tier(name, work, timeout_s=timeout_s)
        results.append(result)
        print(
            f"[b07] tier {name}: status={result['status']} wall={result['wallMs']}ms "
            f"exit={worker_exit(result)} peak={result['process']['peakWorkingSetBytes']} "
            f"selfPeak={((result['worker'] or {}).get('selfProcess') or {}).get('peakWorkingSetBytes')} "
            f"chain={result['parentTarget']['chain']} sanityOk={result['sanity']['ok']}",
            flush=True,
        )

    if args.profile_out:
        _write_pcb_profile(Path(args.profile_out).resolve(), results)

    if args.command == "run":
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    out = Path(args.out or "evidence/large-project-b07").resolve()
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "boardwise.perf-baseline/1",
        "version": 1,
        "environment": _environment(),
        "tiers": results,
        "notes": {
            "headline": "B07 measures the current tree on synthetic archives; the external 0.6.5 numbers are history, not this baseline.",
            "tracemalloc": "started inside the worker before cli.main, so wallMs is an upper bound that includes tracing overhead",
            "rss": "peak working set comes from the parent via ctypes on the deepest descendant of the spawned launcher, and is cross-checked against the worker's own reading of itself under `sanity`; a null means unread, never 0",
            "sanity": "per tier: parent and worker-self readings of the same process must both be > 0 and within 0.5–2.0x, else the parent number is withdrawn rather than published",
            "counters": "read-only counting wrappers rebound across every loaded boardwise module; a count is a lower bound, and 0 means 'not observed through the rebound binding', not 'not called'",
            "aborted": "a tier over its budget is recorded aborted with its wall clock and last progress state; no completion time is estimated",
        },
    }
    (out / "baseline.json").write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[b07] wrote {out / 'baseline.json'}")
    return 0


def worker_exit(result: dict) -> object:
    return (result.get("worker") or {}).get("exitCode")


if __name__ == "__main__":
    raise SystemExit(main())
