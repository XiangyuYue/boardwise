"""621E1: the binary is *shipped*, and a binary is not trusted until it says its version.

Two contracts, pinned separately and then together:

* **the discovery order** (§2) — ``BOARDWISE_RUST_BIN`` alone, then a frozen
  exe's own ``resources/rust/``, then a pip wheel's ``boardwise/_rust/``, then
  this checkout's ``rust/target/debug/``; the first candidate that *exists* is
  the answer, and a miss names every shelf it looked at;
* **the version handshake** (§3) — the candidate that hit is asked
  ``boardwise-cli version`` once, its answer must carry
  ``boardwise.cli-version/1`` / ``command=version`` / ``exitCode=0`` / *this*
  package's ``__version__``, a different version is refused by name (both
  versions, the path), and the search does **not** move on to the next shelf —
  silently serving a different binary than the one that matched is an ambiguity
  nobody chose. The verdict is memoised per ``(path, mtime, size)``.

The handshake is exercised twice: against a stub process (every field, the
timeout, the memo, the refusal text) and against a **real process** — a fake
binary this file writes (``.cmd`` on Windows, ``sh`` elsewhere) that answers the
same document — so the argv and the "no shell" call are pinned by a real
``subprocess.run``, not only by the stub.

Two more pins belong here because nothing else owns them: the **three version
numbers** (§3: ``rust/Cargo.toml`` ``[workspace.package] version`` =
``pyproject.toml`` ``[project] version`` = ``boardwise.__version__``) and the
**frozen monkeypatch surface** — ``rules.reviewmath`` keeps its
``_run_process``/``binary_candidates``/``resolve_binary`` names, and its
``resolve_binary`` still consults *its own* ``binary_candidates``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import types

import pytest

from boardwise import __version__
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
from boardwise.rules.pcb.ipc import TrackAmpacity

ROOT = Path(__file__).resolve().parents[1]

#: What a matching binary answers, as the bytes stdout carries.
MATCHING = {
    "schema": reviewmath.VERSION_SCHEMA,
    "command": "version",
    "exitCode": 0,
    "version": __version__,
}


def _document(**overrides) -> bytes:
    """A ``version`` answer, with ``overrides`` applied to the four fields."""
    document = dict(MATCHING)
    document.update(overrides)
    return json.dumps(document).encode("utf-8")


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


@pytest.fixture(autouse=True)
def _fresh_handshakes(monkeypatch):
    """Every test starts with no memoised verdicts (the memo is a process global)."""
    monkeypatch.setattr(reviewmath, "_HANDSHAKES", {})


@pytest.fixture
def calls(monkeypatch):
    """A stub process that answers ``version`` and records every call."""

    def install(stdout: bytes | None = None, *, returncode: int = 0, stderr: bytes = b""):
        seen: list[list[str]] = []

        def run(argv, timeout):
            seen.append(list(argv))
            return _completed(stdout if stdout is not None else _document(), stderr, returncode)

        monkeypatch.setattr(reviewmath, "_run_version_process", run)
        return seen

    return install


@pytest.fixture
def shelves(tmp_path, monkeypatch):
    """A fake install tree whose three shipped shelves live under ``tmp_path``.

    The module path is redirected rather than the derived directories: the test
    then pins the *derivation* too — ``parents[1]/_rust`` for the wheel and
    ``parents[3]/rust/target/debug`` for the checkout — instead of a helper.
    """
    module = tmp_path / "repo" / "src" / "boardwise" / "core" / "reviewmath.py"
    module.parent.mkdir(parents=True)
    module.write_text("", encoding="utf-8")
    monkeypatch.setattr(reviewmath, "__file__", str(module))
    meipass = tmp_path / "meipass"
    monkeypatch.setattr(
        reviewmath, "sys", types.SimpleNamespace(frozen=True, _MEIPASS=str(meipass))
    )
    return types.SimpleNamespace(
        repo=tmp_path / "repo",
        package=tmp_path / "repo" / "src" / "boardwise",
        frozen=meipass / "resources" / "rust",
        pip=tmp_path / "repo" / "src" / "boardwise" / "_rust",
        checkout=tmp_path / "repo" / "rust" / "target" / "debug",
    )


def _plant(directory: Path, name: str = "boardwise-cli.exe") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(b"fake binary")
    return path


def _fake_binary(directory: Path, version: str = __version__) -> Path:
    """A **real** fake binary: answers ``version`` on stdout, exit 2 otherwise."""
    directory.mkdir(parents=True, exist_ok=True)
    document = json.dumps(
        {
            "schema": reviewmath.VERSION_SCHEMA,
            "command": "version",
            "exitCode": 0,
            "version": version,
        }
    )
    if os.name == "nt":
        path = directory / "boardwise-cli.cmd"
        script = (
            "@echo off\r\n"
            'if not "%1"=="version" exit /b 2\r\n'
            f"echo {document}\r\n"
        )
        path.write_bytes(script.encode("utf-8"))
    else:
        path = directory / "boardwise-cli"
        script = (
            "#!/bin/sh\n"
            '[ "$1" = version ] || exit 2\n'
            f"printf '%s\\n' '{document}'\n"
        )
        path.write_bytes(script.encode("utf-8"))
        path.chmod(0o755)
    return path


# ---------------------------------------------------------------------------
# §2 — the discovery order
# ---------------------------------------------------------------------------


def test_the_explicit_path_is_the_only_candidate():
    """``BOARDWISE_RUST_BIN`` freezes the search: one candidate, stripped, expanded."""
    explicit = reviewmath.binary_candidates({reviewmath.BINARY_ENV: "  /opt/bw/cli.exe  "})
    assert explicit == [Path("/opt/bw/cli.exe")]
    assert len(explicit) == 1
    # An empty or blank value is not a path, so the shipped shelves stay in play.
    assert len(reviewmath.binary_candidates({reviewmath.BINARY_ENV: "   "})) > 1


def test_a_frozen_exe_reads_its_own_bundle_first(shelves):
    """A frozen bundle's first candidate is ``<meipass>/resources/rust`` (§2 shelf 2)."""
    candidates = reviewmath.binary_candidates({})
    assert candidates[0] == shelves.frozen / "boardwise-cli.exe"
    assert candidates[1] == shelves.frozen / "boardwise-cli"


def test_a_pip_install_reads_the_wheels_rust_directory(shelves):
    """Shelf 3 is ``boardwise/_rust/`` — package data beside the module (§2, §4)."""
    candidates = reviewmath.binary_candidates({})
    assert shelves.pip / "boardwise-cli.exe" in candidates
    assert shelves.pip / "boardwise-cli" in candidates
    assert candidates.index(shelves.pip / "boardwise-cli.exe") < candidates.index(
        shelves.checkout / "boardwise-cli.exe"
    )


def test_a_checkout_falls_back_to_the_debug_build(shelves):
    """Shelf 4 is this checkout's own debug build — and it is last (§2)."""
    candidates = reviewmath.binary_candidates({})
    assert candidates[-2:] == [
        shelves.checkout / "boardwise-cli.exe",
        shelves.checkout / "boardwise-cli",
    ]


def test_the_shelves_are_tried_in_the_contract_order(shelves, calls):
    """First existing wins, and moving it aside hands the answer to the next shelf."""
    calls()
    frozen = _plant(shelves.frozen)
    pip = _plant(shelves.pip)
    checkout = _plant(shelves.checkout)

    assert reviewmath.resolve_binary({}) == frozen
    os.replace(frozen, frozen.with_suffix(".off"))
    assert reviewmath.resolve_binary({}) == pip
    os.replace(pip, pip.with_suffix(".off"))
    assert reviewmath.resolve_binary({}) == checkout
    # The pip shelf outranks the checkout even when both are there.
    os.replace(pip.with_suffix(".off"), pip)
    assert reviewmath.resolve_binary({}) == pip


def test_the_explicit_path_beats_every_shipped_shelf(shelves, calls, tmp_path):
    """A caller who named a path is never served a different one (§2 shelf 1)."""
    calls()
    for directory in (shelves.frozen, shelves.pip, shelves.checkout):
        _plant(directory)
    named = _plant(tmp_path / "named", "cli.exe")
    assert reviewmath.resolve_binary({reviewmath.BINARY_ENV: str(named)}) == named
    assert reviewmath.binary_candidates({reviewmath.BINARY_ENV: str(named)}) == [named]


def test_no_binary_names_every_shelf_it_looked_at(shelves):
    """The refusal is the whole search, not "not found" (§2)."""
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({})
    message = str(caught.value)
    candidates = reviewmath.binary_candidates({})
    assert len(candidates) == 6
    for candidate in candidates:
        assert str(candidate) in message
    portable = message.replace("\\", "/")
    for shelf in ("_rust", "resources/rust", "rust/target/debug"):
        assert shelf in portable, shelf


# ---------------------------------------------------------------------------
# §3 — the version handshake
# ---------------------------------------------------------------------------


def test_a_matching_build_is_accepted_and_asked_once(calls, tmp_path):
    """``<binary> version`` on argv, empty stdin, 10 s — and the old answer stands."""
    seen = calls()
    binary = _plant(tmp_path / "bin")
    assert reviewmath.resolve_binary({}, candidates=[binary]) == binary
    assert seen == [[str(binary), "version"]]


def test_a_real_process_answers_the_real_handshake(tmp_path):
    """The argv and the no-shell call, through a real ``subprocess.run`` (§5)."""
    binary = _fake_binary(tmp_path / "real")
    assert reviewmath.resolve_binary({}, candidates=[binary]) == binary


def test_a_real_other_build_is_refused_by_name(tmp_path):
    """A real process reporting another version is refused, not run."""
    binary = _fake_binary(tmp_path / "other", version="0.5.9")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({}, candidates=[binary])
    message = str(caught.value)
    assert "0.5.9" in message and __version__ in message and str(binary) in message


def test_the_handshake_happens_once_per_build(tmp_path, monkeypatch):
    """``(path, mtime, size)`` is the memo key: one process per binary per process."""
    count: list[int] = []

    def run(argv, timeout):
        count.append(1)
        return _completed(_document())

    monkeypatch.setattr(reviewmath, "_run_version_process", run)
    binary = _plant(tmp_path / "bin")
    for _ in range(3):
        assert reviewmath.resolve_binary({}, candidates=[binary]) == binary
    assert len(count) == 1

    # A rebuilt binary is a *new* question — the identity, not the path, is the key.
    binary.write_bytes(b"fake binary, rebuilt" + b"x" * 32)
    assert reviewmath.resolve_binary({}, candidates=[binary]) == binary
    assert len(count) == 2


@pytest.mark.parametrize(
    "stdout",
    [
        pytest.param(_document(schema="boardwise.cli-version/2"), id="schema"),
        pytest.param(_document(command="review-math"), id="command"),
        pytest.param(_document(exitCode=1), id="exitcode-1"),
        pytest.param(_document(version=""), id="version-empty"),
        pytest.param(_document(version=63), id="version-not-a-string"),
        pytest.param(b"[1, 2]", id="json-but-not-an-object"),
        pytest.param(b"boardwise-cli 0.6.3", id="not-json"),
        pytest.param(b"", id="empty-stdout"),
    ],
)
def test_an_answer_that_is_not_the_version_document_is_refused(calls, tmp_path, stdout):
    """Four fields, or refused: the answer is the handshake's whole evidence."""
    calls(stdout)
    binary = _plant(tmp_path / "bin")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({}, candidates=[binary])
    assert str(binary) in str(caught.value)


def test_a_version_that_is_not_this_packages_version_is_refused_by_name(calls, tmp_path):
    """Both versions and the path — the reader can tell which side is wrong (§3)."""
    calls(_document(version="0.6.2"))
    binary = _plant(tmp_path / "bin")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({}, candidates=[binary])
    message = str(caught.value)
    assert "0.6.2" in message, message
    assert __version__ in message, message
    assert str(binary) in message, message
    assert reviewmath.BINARY_ENV in message, message


def test_a_binary_that_will_not_answer_is_refused_with_the_timeout(monkeypatch, tmp_path):
    """A hung handshake is a refusal, never a longer wait or a bypassed check."""

    def hung(argv, timeout):
        raise subprocess.TimeoutExpired(list(argv), timeout)

    monkeypatch.setattr(reviewmath, "_run_version_process", hung)
    binary = _plant(tmp_path / "bin")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({}, candidates=[binary])
    message = str(caught.value)
    assert f"{reviewmath.VERSION_TIMEOUT_S:g} s" in message, message
    assert str(binary) in message, message


def test_a_non_zero_exit_is_refused_with_its_stderr(calls, tmp_path):
    """The exit code and the reason travel together — a stale build says why."""
    calls(b"", returncode=2, stderr=b"unknown command \"version\"")
    binary = _plant(tmp_path / "bin")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({}, candidates=[binary])
    assert "exit 2" in str(caught.value)
    assert "unknown command" in str(caught.value)


def test_the_version_is_not_shopped_for(monkeypatch, tmp_path):
    """First existing is the answer; a wrong version refuses *and stops* (§2)."""
    bad = _plant(tmp_path / "first")
    good = _plant(tmp_path / "second")
    seen: list[str] = []

    def run(argv, timeout):
        seen.append(argv[0])
        version = "0.6.2" if argv[0] == str(bad) else __version__
        return _completed(_document(version=version))

    monkeypatch.setattr(reviewmath, "_run_version_process", run)
    with pytest.raises(reviewmath.ReviewMathBackendError):
        reviewmath.resolve_binary({}, candidates=[bad, good])
    assert seen == [str(bad)], seen


def test_the_explicit_binary_shakes_hands_too(calls, tmp_path):
    """``BOARDWISE_RUST_BIN`` names a path, not an exemption (§3)."""
    calls(_document(version="0.6.2"))
    binary = _plant(tmp_path / "named", "cli.exe")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.resolve_binary({reviewmath.BINARY_ENV: str(binary)})
    assert "0.6.2" in str(caught.value)


# ---------------------------------------------------------------------------
# off never shakes hands (§3) — the mode gate is the only difference
# ---------------------------------------------------------------------------


LAYERS = {
    1: LayerInfo(layer_id=1, name="Top Layer", layer_type="TOP"),
    16: LayerInfo(layer_id=16, name="Inner2", layer_type="SIGNAL"),
}


def _ctx() -> PcbReviewContext:
    board = BoardGeometry(
        source="synthetic",
        name="SYNTH",
        layers=dict(LAYERS),
        components=[
            ComponentPlacement(id="c-J1", designator="J1", x=0.0, y=0.0, layer_id=1)
        ],
        pads=[],
        tracks=[
            TrackSegment(
                id="t1",
                net="IRbus",
                layer_id=1,
                start=Point(0.0, 0.0),
                end=Point(1000.0, 0.0),
                width=10.0,
            )
        ],
        pours=[],
    )
    return PcbReviewContext(
        board=board,
        board_title="SYNTH",
        model=None,
        intent=DesignIntent(
            signals=[IntentSignal(net="IRbus", slots={"range": "3A"})], rails=[]
        ),
        module_of={},
    )


def test_off_never_shakes_hands_and_require_always_does(monkeypatch, tmp_path):
    """Same board, one variable: ``off`` starts no process, ``require`` shakes hands."""
    reached: list[list[str]] = []

    def poisoned(argv, timeout):
        reached.append(list(argv))
        raise reviewmath.ReviewMathBackendError("poisoned handshake")

    binary = _fake_binary(tmp_path / "real", version="0.5.9")
    monkeypatch.setenv(reviewmath.BINARY_ENV, str(binary))
    monkeypatch.setattr(reviewmath, "_run_version_process", poisoned)
    monkeypatch.setattr(
        reviewmath,
        "_run_process",
        lambda argv, payload, timeout: pytest.fail(f"off mode started {argv}"),
    )

    # 621E5: `off` is stated — an unset mode is `auto`, which would shake hands.
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    TrackAmpacity().check(_ctx())
    assert reached == [], f"off mode started a process: {reached}"

    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    with pytest.raises(reviewmath.ReviewMathBackendError):
        TrackAmpacity().check(_ctx())
    assert reached and reached[0][1] == "version", reached


# ---------------------------------------------------------------------------
# the three version pins (§3)
# ---------------------------------------------------------------------------


def _toml_version(text: str, table: str) -> str:
    """The ``version = "…"`` of ``[table]`` in a TOML file, read without a parser."""
    section = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip()
            continue
        if section != table or not stripped or stripped.startswith("#"):
            continue
        key, _, value = stripped.partition("=")
        if key.strip() == "version":
            return value.strip().strip('"')
    raise AssertionError(f"no version under [{table}]")


def test_the_three_version_numbers_are_one_number():
    """rust workspace == pyproject == ``boardwise.__version__`` (621E1 §3)."""
    cargo = _toml_version((ROOT / "rust" / "Cargo.toml").read_text(encoding="utf-8"),
                          "workspace.package")
    pyproject = _toml_version((ROOT / "pyproject.toml").read_text(encoding="utf-8"), "project")
    assert cargo == pyproject == __version__, (
        f"rust/Cargo.toml [workspace.package] version={cargo!r}, "
        f"pyproject [project] version={pyproject!r}, boardwise.__version__={__version__!r}"
    )


def test_the_cli_crate_takes_the_workspace_version():
    """One number for the workspace: the crate must not carry its own (§3)."""
    text = (ROOT / "rust" / "crates" / "boardwise-cli" / "Cargo.toml").read_text(
        encoding="utf-8"
    )
    assert "version.workspace = true" in text
    assert not any(
        line.strip().startswith("version ") or line.strip().startswith("version=")
        for line in text.splitlines()
    ), text


# ---------------------------------------------------------------------------
# §4 — the three packaging places that make the binary discoverable
# ---------------------------------------------------------------------------


def test_the_spec_ships_the_release_binary_into_resources_rust(shelves):
    """The exe's DATAS carries `rust/target/release/…` as ``resources/rust`` (§4)."""
    spec = (ROOT / "packaging" / "boardwise.spec").read_text(encoding="utf-8")
    assert 'RUST_SUBDIR = "rust"' in spec
    assert (
        'RUST_BINARY_NAME = "boardwise-cli.exe" if sys.platform == "win32" else "boardwise-cli"'
        in spec
    )
    assert 'REPO / "rust" / "target" / "release" / RUST_BINARY_NAME' in spec
    assert '"resources/" + RUST_SUBDIR' in spec
    # The spec's target and the frozen reader's shelf are the same two names.
    assert reviewmath.FROZEN_RUST_SUBDIR == "rust"
    assert shelves.frozen.parts[-2:] == ("resources", "rust")
    assert reviewmath._frozen_rust_dir() == shelves.frozen


def test_the_wheel_takes_the_rust_directory_as_package_data():
    """``boardwise/_rust/`` is package data, and it is gitignored (§4)."""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.setuptools.package-data]" in pyproject
    assert 'boardwise = ["_rust/boardwise-cli*"]' in pyproject
    ignoring = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "src/boardwise/_rust/" in ignoring
    assert reviewmath.PACKAGE_RUST_SUBDIR == "_rust"


def test_the_build_runs_cargo_before_pyinstaller_and_reports_the_handshake():
    """Order is the contract: release binary, cross-checked, *then* packaged (§4)."""
    source = (ROOT / "packaging" / "build_exe.py").read_text(encoding="utf-8")
    cargo = source.index('run(["cargo", "build", "--release", "-p", "boardwise-cli"], RUST)')
    pyinstaller = source.index('"-m", "PyInstaller"')
    assert cargo < pyinstaller
    assert "binary_digest, binary_version = rust_handshake()" in source
    assert "f\"  rust     {RUST_BINARY.name} {binary_version} sha256 {binary_digest}\\n\"" in source


# ---------------------------------------------------------------------------
# the frozen monkeypatch surface (§4 of the task book, 621D1 §2)
# ---------------------------------------------------------------------------


def test_the_rules_module_keeps_its_historical_names():
    """The three names the 621 series patches, by object identity where it can."""
    assert rules_reviewmath._run_process is reviewmath._run_process
    assert rules_reviewmath.binary_candidates is reviewmath.binary_candidates
    assert callable(rules_reviewmath.resolve_binary)
    assert rules_reviewmath.ReviewMathBackendError is reviewmath.ReviewMathBackendError


def test_the_rules_resolver_consults_the_rules_candidates(calls, tmp_path, monkeypatch):
    """A test that replaces ``rules.reviewmath.binary_candidates`` is still heard."""
    calls()
    binary = _plant(tmp_path / "bin")
    monkeypatch.setattr(rules_reviewmath, "binary_candidates", lambda environ=None: [binary])
    assert rules_reviewmath.resolve_binary({}) == binary
