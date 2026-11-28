"""The Rust review-math backend, as the review side asks for it (621B).

**Two operations, one process discipline.** ``pcb-track-ampacity``'s required
width (621B) and ``pcb-voltage-spacing``'s required spacing (621C) are both asked
of the Rust core **one process per rule run**:

```text
check() → collect every unique question → one ``boardwise-cli review-math``
       → {queryId: answer} → each component/layer/pair looks its own number up
```

This module owns the two documents and nothing else: the queries, the request
document, and the per-row validation of the answer against what was asked. The
part every ``boardwise-cli`` subcommand shares — the mode switch, the binary's
discovery, the batch limits and the one process call — lives in
:mod:`boardwise.core.reviewmath` (621D1 §2), so a second consumer
(``boardwise-cli geometry``) gets the same discipline instead of a second copy of
it; the names below are that module's by alias, and ``_one_batch`` hands it this
module's ``_run_process`` / ``resolve_binary`` so the historical monkeypatch
surface keeps working. It does **not** decide which nets to judge (that is
:mod:`boardwise.rules.pcb.ipc`), it does not own IPC-2221 (the Rust core does,
field for field, in ``rust/crates/boardwise-core/src/review_math.rs``), and it
imports nothing but the standard library and the shared core, so the review layer
keeps its direction.

**The mode's default is ``auto``** (621E5). ``BOARDWISE_RUST_REVIEW`` absent or
empty is ``auto``: the ported slices are asked of Rust first and, on a **named**
backend refusal, answered by the same Python arithmetic through the shared
:func:`boardwise.core.reviewmath.rust_or_python` (621E2). ``off`` is the explicit
Python-only mode, kept for debugging and rollback; ``require`` runs Rust with no
fallback. Every other value is refused **by name** — a mode that silently meant
something else would be a fallback nobody chose.

**No fallback under ``require``.** A missing binary, a version/schema mismatch, a
timeout, a non-zero exit, bad JSON, or a result whose identity, type, count or
display does not match the request all raise :class:`ReviewMathBackendError`. The
rule engine catches that as one *named* broken rule (``rules_errored``) and the
report says the rule is missing; it never gets a silently-Python number dressed
as a Rust
one. The mirror image is also true: an empty batch returns without starting a
process at all, and a rule with no arithmetic subject needs no binary.

**Where the binary may be.** ``BOARDWISE_RUST_BIN`` names one explicitly. Without
it the only candidate is this checkout's own debug build
(``rust/target/debug/boardwise-cli[.exe]``) — the source-development path. The
``exe`` and ``pip`` distributions do **not** carry it (``packaging`` ships no
Rust binary and 621B does not change that), so there the variable is the only
way in and its absence is a named refusal, not a quiet fallback.

**The limits are the contract's, not tuning knobs.** At most
:data:`MAX_QUERIES` queries, at most :data:`MAX_INPUT_BYTES` of request, and
:data:`PROCESS_TIMEOUT_S` seconds of process. Over any of them the batch is
refused whole — never truncated, never partially answered, because a partial
batch would silently judge some layers by a different arithmetic than others.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import math
from pathlib import Path
from typing import cast

from ..core import reviewmath as core

#: The batch request's schema tag (shared with the 540C differential).
SAMPLE_SCHEMA = "boardwise.review-math-sample/1"
#: The projection's schema tag.
RESULT_SCHEMA = "boardwise.review-math/1"
#: The operation :func:`ipc.required_width_mil` answers (621B).
WIDTH_OPERATION = "required_width_mil"
#: The operation :func:`ipc.required_spacing_mil` answers (621C). It is the one
#: operation whose answer may be ``null`` — the simplified table declining a pair
#: above :data:`ipc.SPACING_TABLE_MAX_V`.
SPACING_OPERATION = "required_spacing_mil"

#: Which backend ``check`` uses: absent/``off`` is Python, ``require`` is Rust,
#: ``auto`` is Rust with a Python fallback (621E2).
MODE_ENV = core.MODE_ENV
#: An explicit binary path, for distributions that do not carry one.
BINARY_ENV = core.BINARY_ENV
#: The three modes this build carries, shared with the core.
MODES = core.MODES

#: The subcommand this module asks (its document's `name` may differ per rule).
COMMAND = "review-math"

#: The most queries one batch may carry (§3).
MAX_QUERIES = core.MAX_ITEMS
#: The most request bytes one batch may carry (§3).
MAX_INPUT_BYTES = core.MAX_INPUT_BYTES
#: How long one batch may take before it is refused (§3).
PROCESS_TIMEOUT_S = core.PROCESS_TIMEOUT_S

#: The batch's ``name`` field for the rule that asks for widths.
BATCH_NAME = "pcb-track-ampacity"
#: The batch's ``name`` field for the rule that asks for spacings (621C).
SPACING_BATCH_NAME = "pcb-voltage-spacing"

#: ``ipc.COPPER_THICKNESS_MIL``: 1 oz copper, the standard's own thickness.
DEFAULT_THICKNESS_MIL = 1.378

#: The shared refusal the rule engine reads as one named broken rule.
ReviewMathBackendError = core.ReviewMathBackendError
#: The mode switch itself is shared: same variable, same three values, same
#: refusal. ``auto`` (621E2) is Rust with a Python fallback.
backend_mode = core.backend_mode
#: The one fallback switch, shared: every slice falls back the same way (621E2).
rust_or_python = core.rust_or_python
#: The binary's search order is shared; ``resolve_binary`` below stays a wrapper
#: so a test that replaces *this* module's ``binary_candidates`` is still heard.
binary_candidates = core.binary_candidates
#: The one process call, shared by every subcommand.
_run_process = core._run_process


@dataclass(frozen=True)
class WidthQuery:
    """One ``required_width_mil`` question, with the id its answer comes back as.

    ``amps`` and ``thickness_mil`` must be finite and ``thickness_mil`` positive —
    the same refusals :func:`boardwise.rules.pcb.ipc.required_width_mil` implies
    by dividing by the thickness. They are checked here so a malformed query
    fails before a process is started, not as a mysterious Rust refusal.
    """

    query_id: str
    amps: float
    inner: bool
    thickness_mil: float = DEFAULT_THICKNESS_MIL

    def __post_init__(self) -> None:
        if not isinstance(self.query_id, str) or not self.query_id:
            raise ReviewMathBackendError(
                f"a width query states a non-empty string queryId, got {self.query_id!r}"
            )
        if isinstance(self.amps, bool) or not isinstance(self.amps, (int, float)):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a numeric amps, got {self.amps!r}"
            )
        if not math.isfinite(float(self.amps)):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a finite amps, got {self.amps!r}"
            )
        if not isinstance(self.inner, bool):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a boolean inner, got {self.inner!r}"
            )
        if isinstance(self.thickness_mil, bool) or not isinstance(
            self.thickness_mil, (int, float)
        ):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a numeric thicknessMil, "
                f"got {self.thickness_mil!r}"
            )
        if not math.isfinite(float(self.thickness_mil)) or self.thickness_mil <= 0.0:
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a thicknessMil greater than 0, "
                f"got {self.thickness_mil!r}"
            )

    def payload(self) -> dict:
        """This query as the request document spells it (``inner`` explicit)."""
        return {
            "queryId": self.query_id,
            "operation": self.operation,
            "amps": float(self.amps),
            "inner": self.inner,
            "thicknessMil": float(self.thickness_mil),
        }

    @property
    def operation(self) -> str:
        """The operation this query states, and the one its result must state."""
        return WIDTH_OPERATION


@dataclass(frozen=True)
class SpacingQuery:
    """One ``required_spacing_mil`` question, with the id its answer comes back as.

    ``differential_volts`` is the number the rule judges a pair by — already the
    swing bound or the difference, decided by
    :meth:`~boardwise.rules.pcb.ipc.VoltageSpacing._one_pair`. It must be finite:
    a non-finite question has no answer to look up. The answer itself may be
    ``null`` (the table declines above
    :data:`~boardwise.rules.pcb.ipc.SPACING_TABLE_MAX_V`), which is why this
    query's results are read differently from a width's.
    """

    query_id: str
    differential_volts: float

    def __post_init__(self) -> None:
        if not isinstance(self.query_id, str) or not self.query_id:
            raise ReviewMathBackendError(
                f"a spacing query states a non-empty string queryId, "
                f"got {self.query_id!r}"
            )
        if isinstance(self.differential_volts, bool) or not isinstance(
            self.differential_volts, (int, float)
        ):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a numeric differentialVolts, "
                f"got {self.differential_volts!r}"
            )
        if not math.isfinite(float(self.differential_volts)):
            raise ReviewMathBackendError(
                f"query {self.query_id!r} states a finite differentialVolts, "
                f"got {self.differential_volts!r}"
            )

    def payload(self) -> dict:
        """This query as the request document spells it."""
        return {
            "queryId": self.query_id,
            "operation": self.operation,
            "differentialVolts": float(self.differential_volts),
        }

    @property
    def operation(self) -> str:
        """The operation this query states, and the one its result must state."""
        return SPACING_OPERATION


def resolve_binary(environ: object | None = None) -> Path:
    """The one binary to run, or a refusal that names where it was looked for.

    The search order and the refusal are the shared core's; this wrapper exists
    so that *this* module's :func:`binary_candidates` is the one consulted — the
    name the historical (and perfectly legal) monkeypatch in the tests replaces.
    """
    return core.resolve_binary(environ, candidates=binary_candidates(environ))


def request_document(
    queries: Iterable[WidthQuery | SpacingQuery], *, name: str = BATCH_NAME
) -> dict:
    """The ``boardwise.review-math-sample/1`` document for ``queries``.

    One document carries one operation's questions: the queries each state their
    own operation and the batch ``name`` says whose they are, so a spacing batch
    is asked under :data:`SPACING_BATCH_NAME`.
    """
    return {
        "schema": SAMPLE_SCHEMA,
        "name": name,
        "queries": [query.payload() for query in queries],
    }


def _refusal(message: str) -> ReviewMathBackendError:
    return ReviewMathBackendError(message)


def _checked_results(
    raw: object, queries: Sequence[WidthQuery | SpacingQuery]
) -> dict[str, float | None]:
    """Validate one response against the batch that asked for it, id by id.

    Each row is checked against **its own query's** operation: a width answer is
    a finite float with a one-decimal display, a spacing answer is either the
    same or ``null`` on both fields. Nothing here reads the batch's ``name`` —
    the rows are the answers, and they must answer the question that was asked.
    """
    if not isinstance(raw, dict):
        raise _refusal(
            f"the Rust review-math response is a JSON object, got {type(raw).__name__}"
        )
    expected_root = {"schema", "results"}
    if set(raw) != expected_root:
        raise _refusal(
            f"the Rust review-math response states {sorted(raw)}; it states "
            f"{sorted(expected_root)} only"
        )
    if raw["schema"] != RESULT_SCHEMA:
        raise _refusal(
            f"the Rust review-math response is tagged {raw['schema']!r}, not "
            f"{RESULT_SCHEMA!r} — this build's adapter and binary disagree"
        )
    rows = raw["results"]
    if not isinstance(rows, list):
        raise _refusal(
            f"the Rust review-math results are a JSON array, got {type(rows).__name__}"
        )
    if len(rows) != len(queries):
        raise _refusal(
            f"the Rust review-math response carries {len(rows)} result(s) for "
            f"{len(queries)} query(ies); a partial batch is refused, not read"
        )
    answers: dict[str, float | None] = {}
    for index, (row, query) in enumerate(zip(rows, queries)):
        where = f"results[{index}]"
        if not isinstance(row, dict):
            raise _refusal(f"{where} is a JSON object, got {type(row).__name__}")
        expected_row = {"queryId", "operation", "value", "displayMil"}
        if set(row) != expected_row:
            raise _refusal(
                f"{where} states {sorted(row)}; a result states "
                f"{sorted(expected_row)} only"
            )
        if row["queryId"] != query.query_id:
            raise _refusal(
                f"{where}.queryId is {row['queryId']!r}, not the {query.query_id!r} "
                f"asked at that position — results are matched by id and order"
            )
        if row["operation"] != query.operation:
            raise _refusal(
                f"{where}.operation is {row['operation']!r}, not the "
                f"{query.operation!r} the query asked"
            )
        answers[query.query_id] = _checked_value(row, where, query.operation)
    return answers


def _checked_value(row: dict, where: str, operation: str) -> float | None:
    """One row's ``(value, displayMil)`` pair, read as ``operation`` spells it."""
    value = row["value"]
    display = row["displayMil"]
    if operation == SPACING_OPERATION and value is None:
        # The table declining a pair is an answer, not a missing one — but it is
        # spelled ``null`` on both fields, so a display beside it would be a
        # number nobody computed.
        if display is not None:
            raise _refusal(
                f"{where}.value is null and .displayMil is {display!r}; a declined "
                f"spacing states null in both"
            )
        return None
    # ``bool`` is an ``int`` and an integer is not the float this contract
    # states: the check is on the parsed type, not on "is it numeric".
    if not isinstance(value, float) or not math.isfinite(value):
        raise _refusal(
            f"{where}.value is {value!r} ({type(value).__name__}); the contract "
            f"states a finite JSON float"
        )
    if not isinstance(display, str):
        raise _refusal(
            f"{where}.displayMil is {display!r} ({type(display).__name__}); the "
            f"contract states the one-decimal string"
        )
    if display != format(value, ".1f"):
        raise _refusal(
            f"{where}.displayMil is {display!r}, not the {format(value, '.1f')!r} "
            f"its value {value!r} displays as"
        )
    return value


def _one_batch(
    queries: Iterable[WidthQuery | SpacingQuery],
    *,
    name: str,
    environ: object | None,
) -> dict[str, float | None]:
    """Ask the Rust core every ``queries`` question in **one** process.

    The process discipline is the shared core's (621D1 §2): the empty batch, the
    two limits, the duplicate-id refusal, the document's bytes, the binary, the
    timeout, the exit code, the stderr and the JSON. What stays here is this
    document — its ``name`` and its queries — and the answer's per-row identity,
    which is the only part a shared module could not check without learning this
    subcommand's vocabulary. Both public entry points are the same call with a
    different default ``name``, so neither can drift into a second, slightly
    different set of limits.
    """
    batch = list(queries)
    raw = core.run_document(
        request_document(batch, name=name),
        command=COMMAND,
        environ=environ,
        process=_run_process,
        resolver=resolve_binary,
        item_ids=[query.query_id for query in batch],
        max_items=MAX_QUERIES,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )
    if not batch:
        # An empty batch asks nothing, so there is no answer to check.
        return {}
    return _checked_results(raw, batch)


def rust_required_widths(
    queries: Iterable[WidthQuery],
    *,
    name: str = BATCH_NAME,
    environ: object | None = None,
) -> dict[str, float]:
    """Ask the Rust core every width ``queries`` states, in **one** process.

    Answers come back keyed by ``queryId``, so the caller looks its own number up
    instead of trusting an order it cannot verify. An empty batch returns ``{}``
    without resolving a binary or starting anything: a rule with no question does
    not need the backend.
    """
    answers = _one_batch(queries, name=name, environ=environ)
    # A width answer is never null: `_checked_value` refuses one unless the query
    # itself asked for the spacing operation.
    return cast("dict[str, float]", answers)


def rust_required_spacings(
    queries: Iterable[SpacingQuery],
    *,
    name: str = SPACING_BATCH_NAME,
    environ: object | None = None,
) -> dict[str, float | None]:
    """Ask the Rust core every spacing ``queries`` states, in **one** process.

    Same batch, same limits, same process discipline as
    :func:`rust_required_widths`; the difference is only what an answer may say.
    ``None`` is the core's own refusal to answer a pair above the table's last
    band — a real answer the rule reports as UNKNOWN, so it travels as a value
    and not as an exception.
    """
    return _one_batch(queries, name=name, environ=environ)


__all__ = [
    "BATCH_NAME",
    "BINARY_ENV",
    "DEFAULT_THICKNESS_MIL",
    "MAX_INPUT_BYTES",
    "MAX_QUERIES",
    "MODE_ENV",
    "MODES",
    "PROCESS_TIMEOUT_S",
    "RESULT_SCHEMA",
    "ReviewMathBackendError",
    "SAMPLE_SCHEMA",
    "SPACING_BATCH_NAME",
    "SPACING_OPERATION",
    "SpacingQuery",
    "WIDTH_OPERATION",
    "WidthQuery",
    "backend_mode",
    "binary_candidates",
    "request_document",
    "resolve_binary",
    "rust_or_python",
    "rust_required_spacings",
    "rust_required_widths",
]
