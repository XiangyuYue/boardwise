"""The shared Rust-backend discipline: one mode, one binary, one process (621D1).

Every ``boardwise-cli`` call the review side makes has the same shape: a JSON
document on stdin, a JSON document on stdout, and a named refusal on a non-zero
exit. The mode switch, the binary's discovery, the batch limits, the argv, the
captured streams, the timeout, the exit code, the stderr and the JSON are the
same for ``review-math`` and — from 621D1's geometry batch on — for
``geometry``, so 621D1 §2 moved that shape to the **shared** layer rather than
letting a second consumer carry a second copy of it.

**What this module does not know.** It owns no rule, no arithmetic, no document
schema beyond "JSON", and no geometry. It refuses what any batch can be refused
for — a repeated ``queryId``, too many items, too many bytes, and a process that
times out, cannot start, exits non-zero, writes on stderr, or answers with
something that is not JSON — and it returns the parsed answer untouched. Schema
tags, row identity and every business validation stay with the caller that owns
the document (``boardwise.rules.reviewmath`` for the review-math documents), so
a shared module never has to learn a subcommand's vocabulary to serve it.

**The mode's default is ``auto``** (621E5). ``BOARDWISE_RUST_REVIEW`` absent or
empty is ``auto``: Rust where a slice is ported, and the named environment
refusal behind it (621E2) answers in Python instead. ``off`` is the explicit
Python-only mode, kept for debugging and rollback; ``require`` runs Rust with no
fallback at all. Every other value is refused **by name** — a mode that silently
meant something else would be a fallback nobody chose.

**``require`` has no fallback.** A missing binary, a version/schema mismatch, a
timeout, a non-zero exit, bad JSON, or a result whose identity, type, count or
display does not match the request all raise :class:`ReviewMathBackendError`. The
rule engine catches that as one *named* broken rule (``rules_errored``) and the
report says the rule is missing; it never gets a silently-Python number dressed
as a Rust one. The mirror image is also true: an empty batch returns without
starting a process at all.

**``auto`` is one fallback, whole and silent** (621E2). :func:`rust_or_python` is
the only place the switch is spelled: ``off`` calls the Python function,
``require`` the Rust one, and ``auto`` tries Rust and — **only** on
:class:`ReviewMathBackendError`, the environment-class refusal above — calls the
Python function instead. The granularity is one check / one build: a document is
answered by one backend or the other, never half each, so no result ever mixes
two arithmetics. A fallback is **not** a broken rule: the engine's
``rules_errored`` stays empty and the report and the exit code are byte-identical
to ``off``. A failure that is not :class:`ReviewMathBackendError` (a programming
error) is **not** swallowed — it propagates exactly as it did before, because
only the environment's answer may be re-asked of Python. The reason travels to
exactly one place, ``BOARDWISE_RUST_DEBUG=1``'s single stderr line naming the
slice and the original refusal; with the switch off, ``auto`` writes nothing at
all.

**Where the binary may be.** One order, four shelves (621E1 §2), the first one
that *exists* being the answer: ``BOARDWISE_RUST_BIN`` names one explicitly and
is then the only candidate; a frozen exe reads its own bundle
(``sys._MEIPASS/resources/rust/boardwise-cli[.exe]``, the ``resources.py``
layout); a pip install reads the wheel's ``boardwise/_rust/`` (package data, not
a second download); a source checkout reads ``rust/target/debug/boardwise-cli[.exe]``.

**A binary is not trusted until it says its version.** The one it hits is asked
``boardwise-cli version`` once (10 s, :data:`VERSION_TIMEOUT_S`) and the answer
must be the four fields :data:`VERSION_SCHEMA` names, carrying *this* Python
package's :data:`BOARDWISE_VERSION` verbatim. A distribution that mixed in
another build is refused by name — both versions, the path — and the search does
**not** move on to the next shelf: silently serving a different binary than the
one that matched is an ambiguity nobody chose. The verdict is memoised per
``(path, mtime, size)``, so a process asks each binary at most once and a
rebuild is a new question. ``off`` never resolves anything, so it never shakes
hands.

**The limits are the contract's, not tuning knobs.** At most
:data:`MAX_ITEMS` items, at most :data:`MAX_INPUT_BYTES` of request, and
:data:`PROCESS_TIMEOUT_S` seconds of process. Over any of them the batch is
refused whole — never truncated, never partially answered, because a partial
batch would silently judge some layers by a different arithmetic than others.

**The injection points are the tests'.** ``process`` and ``resolver`` are
parameters of :func:`run_document` rather than names read inside it, so a caller
can hand in the two functions its own tests have always monkeypatched
(``rules.reviewmath._run_process`` and ``rules.reviewmath.resolve_binary``) and
keep that surface working by object identity. The handshake is the one call that
is **not** on that seam (:func:`_run_version_process`): a document stub handed a
``version`` question with no payload would be asked something it was never
written to answer, and "one batch, one process" would count the handshake too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
import json
import os
from pathlib import Path
import subprocess
import sys

from .. import __version__ as BOARDWISE_VERSION
from ..resources import FROZEN_SUBDIR

#: Which backend ``check`` uses: absent/empty is ``auto`` — Rust with a Python
#: fallback (621E5, 621E2) — ``off`` is Python alone, ``require`` is Rust alone.
MODE_ENV = "BOARDWISE_RUST_REVIEW"
#: An explicit binary path, for distributions that do not carry one.
BINARY_ENV = "BOARDWISE_RUST_BIN"
#: The one switch that makes ``auto``'s fallback say why, on one stderr line.
DEBUG_ENV = "BOARDWISE_RUST_DEBUG"
#: The three modes this build carries, in the order the usage text lists them.
MODES = ("off", "auto", "require")
#: The values :data:`DEBUG_ENV` is read as *on* (case-insensitive, trimmed).
_DEBUG_TRUTHY = ("1", "true", "yes", "on")

#: The most items one batch may carry (§3).
MAX_ITEMS = 4096
#: The most request bytes one batch may carry (§3).
MAX_INPUT_BYTES = 4 * 1024 * 1024
#: How long one batch may take before it is refused (§3).
PROCESS_TIMEOUT_S = 30.0

#: The subcommand :func:`run_document` calls unless a caller names another.
DEFAULT_COMMAND = "review-math"

#: The subcommand that says which build this binary is (§3).
VERSION_COMMAND = "version"
#: The document a trusted binary answers ``version`` with (§3).
VERSION_SCHEMA = "boardwise.cli-version/1"
#: How long the handshake may take before the binary is refused (§3).
VERSION_TIMEOUT_S = 10.0

#: The binary's name, without the platform's extension.
BINARY_NAME = "boardwise-cli"
#: Where a pip install keeps it inside the package (package data, §4).
PACKAGE_RUST_SUBDIR = "_rust"
#: Where the frozen bundle keeps it, under ``resources/`` (§2, §4).
FROZEN_RUST_SUBDIR = "rust"

#: ``argv + stdin``, captured streams, no shell — the one process call.
ProcessCall = Callable[[Sequence[str], bytes, float], subprocess.CompletedProcess]
#: ``environ`` → the binary to run, or a refusal that names where it looked.
Resolver = Callable[[object | None], Path]

_USAGE = (
    f"{MODE_ENV} selects the review-math backend: unset or empty is 'auto', which "
    f"runs the Rust core and falls back to the Python arithmetic when the backend "
    f"refuses by name; 'off' runs the Python arithmetic alone and 'require' runs "
    f"the Rust core with no fallback. "
)


class ReviewMathBackendError(ValueError):
    """The Rust backend was asked for and could not answer.

    A :class:`ValueError` because it is always a *statement about the request or
    the environment* — a mode nobody defined, a binary that is not there, a
    response that is not the one asked for — and never a bug to be swallowed.
    The rule engine records the rule id in ``rules_errored``; the direct caller
    sees this exception's message.
    """


def backend_mode(environ: object | None = None) -> str:
    """``'off'``, ``'auto'`` or ``'require'`` — the mode this process was given.

    Unset or empty is ``'auto'`` (621E5): the ported slices are asked of Rust
    first and answered in Python when the environment refuses by name. ``'off'``
    and ``'require'`` are the explicit spellings and mean exactly themselves.
    Anything else raises: a value that means "you decide" without being the one
    spelling this build defines is refused rather than guessed at.
    """
    source = os.environ if environ is None else environ
    raw = source.get(MODE_ENV)  # type: ignore[union-attr]
    value = "" if raw is None else str(raw).strip()
    if not value:
        return "auto"
    if value == "off":
        return "off"
    if value == "auto":
        return "auto"
    if value == "require":
        return "require"
    raise ReviewMathBackendError(
        f"{_USAGE}got {value!r}; every value other than the modes this build "
        f"carries ({', '.join(MODES)}) is refused rather than read as one of them"
    )


def _debug_enabled(environ: object | None = None) -> bool:
    """Whether ``BOARDWISE_RUST_DEBUG`` asks for ``auto``'s fallback to be said."""
    source = os.environ if environ is None else environ
    raw = source.get(DEBUG_ENV)  # type: ignore[union-attr]
    return raw is not None and str(raw).strip().lower() in _DEBUG_TRUTHY


def _diagnose_fallback(
    slice_name: str, error: BaseException, environ: object | None = None
) -> None:
    """Say why ``auto`` fell back — one stderr line, and only when asked (§2).

    Silent by default: a fallback is not a finding, so it may not arrive as one.
    The line names the slice and carries the original refusal's own words, folded
    onto one line so a debug reader gets exactly one line per fallback.
    """
    if not _debug_enabled(environ):
        return
    reason = " ".join(str(error).split())
    sys.stderr.write(
        f"boardwise: {MODE_ENV}=auto fell back to Python for {slice_name}: "
        f"{reason}\n"
    )


def rust_or_python(
    mode: str,
    rust_fn: Callable[[], object],
    python_fn: Callable[[], object],
    *,
    slice_name: str,
    environ: object | None = None,
) -> object:
    """off → ``python_fn()``; require → ``rust_fn()``; auto → Rust, else Python.

    The one spelling of 621E2's switch, so every slice falls back the same way.
    ``auto`` swallows **only** :class:`ReviewMathBackendError` — the named refusal
    an environment produces — and then answers with the Python function; any
    other exception is a bug and travels unchanged. The granularity is this one
    call: the caller asks one question and gets one backend's answer whole, so no
    result is ever half Rust and half Python. A fallback reports nothing and
    raises nothing: the caller's report is then byte-identical to ``off``'s, and
    the engine's ``rules_errored`` stays empty. The reason reaches
    :func:`_diagnose_fallback`'s single stderr line only under ``DEBUG_ENV``.
    """
    if mode == "off":
        return python_fn()
    if mode == "require":
        return rust_fn()
    if mode == "auto":
        try:
            return rust_fn()
        except ReviewMathBackendError as error:
            _diagnose_fallback(slice_name, error, environ)
            return python_fn()
    raise ReviewMathBackendError(
        f"{_USAGE}rust_or_python got mode {mode!r}; the modes this build carries "
        f"are {', '.join(MODES)}"
    )


def _binary_names() -> tuple[str, ...]:
    """The file names the binary goes by: the exe's, then the bare one (§6)."""
    return (f"{BINARY_NAME}.exe", BINARY_NAME)


def _package_rust_dir() -> Path:
    """``src/boardwise/_rust`` — where a pip install unpacks the binary (§2)."""
    return Path(__file__).resolve().parents[1] / PACKAGE_RUST_SUBDIR


def _frozen_rust_dir() -> Path | None:
    """``sys._MEIPASS/resources/rust``, or ``None`` when not a frozen bundle.

    A frozen process without ``_MEIPASS`` cannot name its own bundle — the same
    broken bootstrap :func:`boardwise.resources.resource_root` refuses by name —
    so that shelf contributes nothing and the refusal lists the others.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if not getattr(sys, "frozen", False) or not meipass:
        return None
    return Path(str(meipass)) / FROZEN_SUBDIR / FROZEN_RUST_SUBDIR


def binary_candidates(environ: object | None = None) -> list[Path]:
    """The paths that could be the binary, in the order they are tried (§2).

    The explicit ``BOARDWISE_RUST_BIN`` wins outright — when it is set it is the
    only candidate, because a caller who named a path must not be silently
    served a different one. Otherwise the three shipped shelves, frozen exe
    first, then the pip wheel, then this checkout's own debug build. Both names
    are listed per shelf: Windows keeps the binary as ``boardwise-cli.exe`` and
    the other platforms keep ``boardwise-cli``.
    """
    source = os.environ if environ is None else environ
    explicit = source.get(BINARY_ENV)  # type: ignore[union-attr]
    if explicit is not None and str(explicit).strip():
        return [Path(str(explicit).strip()).expanduser()]
    names = _binary_names()
    shelves = [_frozen_rust_dir(), _package_rust_dir()]
    root = Path(__file__).resolve().parents[3]
    shelves.append(root / "rust" / "target" / "debug")
    return [
        shelf / name
        for shelf in shelves
        if shelf is not None
        for name in names
    ]


def _version_document(binary: Path, completed: subprocess.CompletedProcess) -> dict:
    """The parsed ``version`` answer, or a refusal that names what was wrong."""
    text = (completed.stdout or b"").decode("utf-8", "replace").strip()
    try:
        answer = json.loads(text)
    except ValueError as error:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} was asked `{BINARY_NAME} "
            f"{VERSION_COMMAND}` and wrote no JSON document ({error}); a binary "
            f"that cannot say which build it is cannot be trusted to run "
            f"{DEFAULT_COMMAND}"
        ) from error
    if not isinstance(answer, dict):
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` with a "
            f"{type(answer).__name__}, not the {VERSION_SCHEMA} object"
        )
    return answer


def _handshake(binary: Path) -> str:
    """Ask one binary ``version`` and return the build it says it is (§3).

    The four fields are the whole check: a binary that answers a different
    schema, a different command, a non-zero ``exitCode`` or a version that is not
    *this* package's version is refused by name — both versions, and the path —
    rather than run and hoped about. Nothing is cached here: the memoised caller
    (:func:`_trusted_version`) is what keeps it to one process per binary.
    """
    argv = [str(binary), VERSION_COMMAND]
    try:
        completed = _run_version_process(argv, VERSION_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} did not answer `{VERSION_COMMAND}` "
            f"within {VERSION_TIMEOUT_S:g} s, so it cannot be trusted to run "
            f"{DEFAULT_COMMAND}"
        ) from None
    except OSError as error:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} could not be started to say "
            f"`{VERSION_COMMAND}`: {error}"
        ) from error
    if completed.returncode != 0:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` with exit "
            f"{completed.returncode}: {_failure_text(completed)}; this build is "
            f"not the one this boardwise ({BOARDWISE_VERSION}) asks for"
        )
    answer = _version_document(binary, completed)
    schema = answer.get("schema")
    if schema != VERSION_SCHEMA:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` with "
            f"schema {schema!r}, not {VERSION_SCHEMA!r}"
        )
    command = answer.get("command")
    if command != VERSION_COMMAND:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` naming "
            f"command {command!r}, not {VERSION_COMMAND!r}"
        )
    exit_code = answer.get("exitCode")
    if isinstance(exit_code, bool) or exit_code != 0:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` with "
            f"exitCode {exit_code!r}, not 0"
        )
    version = answer.get("version")
    if not isinstance(version, str) or not version:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} answered `{VERSION_COMMAND}` with "
            f"version {version!r}, not a non-empty string"
        )
    if version != BOARDWISE_VERSION:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} reports version {version!r} while this "
            f"boardwise is {BOARDWISE_VERSION!r}; a distribution that mixes two "
            f"builds is refused rather than run — rebuild the binary from the "
            f"same revision, or name the matching one with {BINARY_ENV}"
        )
    return version


def _identity(path: Path) -> tuple[str, int, int]:
    """``(path, mtime, size)`` — what makes a handshake verdict answerable again."""
    stat = path.stat()
    return (str(path), stat.st_mtime_ns, stat.st_size)


#: ``(path, mtime, size)`` → the version that binary reported. One handshake per
#: binary per process (§3), and a rebuilt binary is a different question — which
#: is the whole reason the identity carries more than the path.
_HANDSHAKES: dict[tuple[str, int, int], str] = {}


def _trusted_version(binary: Path) -> str:
    """The memoised :func:`_handshake`: at most one ``version`` process per build."""
    try:
        key = _identity(binary)
    except OSError as error:
        raise ReviewMathBackendError(
            f"the Rust binary at {binary} cannot be identified (path, mtime, "
            f"size) for the version handshake: {error}"
        ) from error
    cached = _HANDSHAKES.get(key)
    if cached is not None:
        return cached
    version = _handshake(binary)
    _HANDSHAKES[key] = version
    return version


def resolve_binary(
    environ: object | None = None, *, candidates: Iterable[Path] | None = None
) -> Path:
    """The one binary to run, or a refusal that names where it was looked for.

    ``candidates`` is how a caller that has its own ``binary_candidates`` (a
    historical, monkeypatched name) keeps that name in charge; omitted, this
    module's :func:`binary_candidates` decides.

    The first candidate that exists is the answer **and** is made to answer
    ``version`` before it is returned (§3). A version that is not this package's
    refuses outright — the search does not continue to the next shelf, because
    the candidate that matched is the one the distribution offered.
    """
    paths = list(binary_candidates(environ) if candidates is None else candidates)
    for path in paths:
        if path.is_file():
            _trusted_version(path)
            return path
    looked = ", ".join(str(path) for path in paths)
    raise ReviewMathBackendError(
        f"{MODE_ENV}=require runs the Rust review-math backend, and no binary is "
        f"there: looked at {looked}. A checkout builds it with "
        f"`cargo build -p boardwise-cli`; a pip install carries it as "
        f"boardwise/{PACKAGE_RUST_SUBDIR}/; the exe carries it under "
        f"{FROZEN_SUBDIR}/{FROZEN_RUST_SUBDIR}/; and any other layout must name "
        f"it with {BINARY_ENV}. There is deliberately no Python fallback."
    )


def _run_process(
    argv: Sequence[str], payload: bytes, timeout: float
) -> subprocess.CompletedProcess:
    """The one process call: argv + stdin, captured streams, no shell."""
    return subprocess.run(  # noqa: S603 — argv, no shell, fixed command name
        list(argv),
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def _run_version_process(
    argv: Sequence[str], timeout: float
) -> subprocess.CompletedProcess:
    """The handshake's own call: no document on stdin, its own 10 s budget.

    Deliberately **not** :func:`_run_process`. That name is the *batch* seam every
    caller's tests stub with a function that answers a review-math/model/rule
    document; asking it a ``version`` question would hand a document stub an
    empty payload and count one extra process against the "one batch, one
    process" pins. The handshake is a different question with a different
    budget, so it gets a different call.
    """
    return subprocess.run(  # noqa: S603 — argv, no shell, fixed command name
        list(argv),
        input=b"",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def _failure_text(completed: subprocess.CompletedProcess) -> str:
    """The best available reason a non-zero exit carries."""
    text = (completed.stderr or b"").decode("utf-8", "replace").strip()
    if not text:
        return "no stderr"
    try:
        envelope = json.loads(text)
    except ValueError:
        return text
    error = envelope.get("error") if isinstance(envelope, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    return str(message) if message else text


def _repeated_ids(item_ids: Sequence[str]) -> set[str]:
    seen: set[str] = set()
    repeated: set[str] = set()
    for item_id in item_ids:
        if item_id in seen:
            repeated.add(item_id)
        seen.add(item_id)
    return repeated


def run_document(
    document: Mapping[str, object],
    *,
    command: str = DEFAULT_COMMAND,
    environ: object | None = None,
    process: ProcessCall | None = None,
    resolver: Resolver | None = None,
    item_ids: Iterable[str],
    max_items: int = MAX_ITEMS,
    max_input_bytes: int = MAX_INPUT_BYTES,
    timeout: float = PROCESS_TIMEOUT_S,
) -> object:
    """Ask ``boardwise-cli <command>`` one ``document``, in **one** process.

    The whole process discipline lives here and only here: the empty batch, the
    three limits, the duplicate-id refusal, the document's bytes, the binary, the
    argv, the timeout, the exit code, the stderr and the JSON. ``item_ids`` are
    the batch's own identities — the ``queryId`` of each item, in document order
    — checked for repeats before anything is serialised, so a caller cannot ask
    for two answers under one name.

    The parsed answer comes back untouched: what its schema means, which rows
    must carry which ``queryId`` and what a value may be are the caller's
    document and stay with it.
    """
    ids = list(item_ids)
    if not ids:
        return {}
    if len(ids) > max_items:
        raise ReviewMathBackendError(
            f"a {command} batch carries at most {max_items} queries, got "
            f"{len(ids)}; the batch is refused whole rather than truncated"
        )
    repeated = _repeated_ids(ids)
    if repeated:
        raise ReviewMathBackendError(
            f"a {command} batch repeats queryId(s) {sorted(repeated)}; "
            "each answer must have exactly one identity"
        )
    try:
        payload = json.dumps(
            document,
            sort_keys=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except ValueError as error:
        raise ReviewMathBackendError(
            f"the {command} request is not a JSON document: {error}"
        ) from error
    if len(payload) > max_input_bytes:
        raise ReviewMathBackendError(
            f"a {command} batch carries at most {max_input_bytes} bytes, got "
            f"{len(payload)}"
        )
    binary = (resolve_binary if resolver is None else resolver)(environ)
    run = _run_process if process is None else process
    argv = [str(binary), command]
    try:
        completed = run(argv, payload, timeout)
    except subprocess.TimeoutExpired:
        raise ReviewMathBackendError(
            f"the Rust {command} process did not answer within "
            f"{timeout:g} s; the batch is refused rather than retried or "
            f"answered in Python"
        ) from None
    except OSError as error:
        raise ReviewMathBackendError(
            f"the Rust {command} process at {binary} could not be started: {error}"
        ) from error
    if completed.returncode != 0:
        raise ReviewMathBackendError(
            f"the Rust {command} process exited {completed.returncode}: "
            f"{_failure_text(completed)}"
        )
    if completed.stderr:
        raise ReviewMathBackendError(
            f"the Rust {command} process wrote to stderr on a successful exit: "
            + completed.stderr.decode("utf-8", "replace").strip()
        )
    try:
        return json.loads(completed.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ReviewMathBackendError(
            f"the Rust {command} process wrote no JSON document: {error}"
        ) from error


__all__ = [
    "BINARY_ENV",
    "BINARY_NAME",
    "BOARDWISE_VERSION",
    "DEBUG_ENV",
    "DEFAULT_COMMAND",
    "FROZEN_RUST_SUBDIR",
    "MAX_INPUT_BYTES",
    "MAX_ITEMS",
    "MODE_ENV",
    "MODES",
    "PACKAGE_RUST_SUBDIR",
    "PROCESS_TIMEOUT_S",
    "ProcessCall",
    "Resolver",
    "ReviewMathBackendError",
    "VERSION_COMMAND",
    "VERSION_SCHEMA",
    "VERSION_TIMEOUT_S",
    "backend_mode",
    "binary_candidates",
    "resolve_binary",
    "run_document",
    "rust_or_python",
]
