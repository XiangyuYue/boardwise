"""Assembly-owned adapter for ``boardwise pcb net-path`` (task 550).

The judgement lives in :mod:`boardwise.core.netpath`; this module owns only the
things a :class:`~boardwise.core.geometry.BoardGeometry` cannot answer by
itself — **which container** was read, **how many boards** it holds, and **which
one** the caller asked for. That is the same split ``pcb gate`` uses, and the
same reader chain: boards come from ``engines.pcbreview.review_units``, one at a
time, lazily, so a single query never parses every board of a multi-board
archive.

Three refusals are deliberate and loud (never a fallback to the first board):

* a container this batch does not read — KiCad, a lone ``.epcb2``, anything
  else — is refused **by name before** ``review_units`` sees it, so the review
  runner's wider container support never quietly widens this command's promise;
* a multi-board container without ``--board`` is refused, because 「the first
  board」 is a guess and a wrong-board path is worse than no answer;
* ``--board`` that matches nothing, or matches several boards (duplicate title),
  is refused rather than resolved by position.

Exit codes are the contract's: ``0`` CONNECTED, ``2`` NOT_PROVEN, ``3``
INDETERMINATE and every input/container/selection refusal. argparse still exits
``2`` on a usage error, so ``--through``/``--layer``/``--json``/``--project``
are rejected as unknown options instead of being silently ignored.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

CONTAINER_SUFFIXES = (".epro2", ".eprj3")

# Named refusals. Each one is a container this batch could otherwise reach
# through the review runner, so the reason is written down where it is refused.
_REFUSED_BY_NAME = {
    ".kicad_pcb": "a KiCad board is not a supported net-path container in this batch",
    ".kicad_pro": "a KiCad project is not a supported net-path container in this batch",
    ".kicad_sch": "a KiCad schematic is not a supported net-path container in this batch",
    ".epcb2": (
        "a lone .epcb2 board file carries no container identity (no board uuid, no "
        "sibling documents); export the project as .epro2 or point at the .eprj3 folder"
    ),
    ".epru": (
        "a raw .epru stream is not a container; use the .epro2 export that wraps it"
    ),
}

EXIT_CONNECTED = 0
EXIT_NOT_PROVEN = 2
EXIT_INDETERMINATE = 3

#: `pcb power-loop` reuses 0/2/3 for estimated/partial/refused (068Q2c).
#: `pcb net-clearance` reuses the same 0/2/3 for measured/partial/refused
#: (068Q2d): a full measurement exits 0, a requested evidence gap exits 2.
EXIT_ESTIMATED = 0
EXIT_PARTIAL = 2

_VERDICT_EXIT = {
    "CONNECTED": EXIT_CONNECTED,
    "NOT_PROVEN": EXIT_NOT_PROVEN,
    "INDETERMINATE": EXIT_INDETERMINATE,
}


class ContainerRefused(Exception):
    """The input is not a container (or board) this batch reads."""


class ConditionsRefused(Exception):
    """The work-condition file is not a JSON object this batch can measure."""


def _fail(message: str) -> int:
    """One refusal line on stderr, exit 3 — never a partial JSON answer."""
    import sys

    print(f"boardwise pcb net-path: {message}", file=sys.stderr)
    return EXIT_INDETERMINATE


def _fail_power(message: str) -> int:
    """The `pcb power-loop` spelling of :func:`_fail` (068Q2c)."""
    import sys

    print(f"boardwise pcb power-loop: {message}", file=sys.stderr)
    return EXIT_INDETERMINATE


def _fail_clearance(message: str) -> int:
    """The `pcb net-clearance` spelling of :func:`_fail` (068Q2d)."""
    import sys

    print(f"boardwise pcb net-clearance: {message}", file=sys.stderr)
    return EXIT_INDETERMINATE


def _check_container(path: Path) -> str:
    """The container suffix (``".epro2"``/``".eprj3"``) this batch reads, else refuse.

    The suffix check runs **before** any parser, so a wider reader downstream
    cannot turn an unsupported format into a quiet success. A folder is only a
    container when ``parsers.eprj3.looks_like_eprj3`` says so (a directory
    holding an ``*.eprj3`` index), rather than any directory the caller
    happened to point at.

    A ``.eprj3`` **file** is that same index read by its own path — the reader
    accepts it, so the label has to say ``".eprj3"``. Calling it ``".epro2"``
    would put a container this run never read into ``source``, which is
    evidence and may not be a guess.
    """
    if not path.exists():
        raise ContainerRefused(f"{path} does not exist")
    if path.is_dir():
        from .parsers.eprj3 import looks_like_eprj3

        if not looks_like_eprj3(path):
            raise ContainerRefused(
                f"{path} is a folder without a {path.name}.eprj3 project index; "
                "this command reads .epro2 archives and .eprj3 folder projects only"
            )
        return ".eprj3"
    refused = _REFUSED_BY_NAME.get(path.suffix.lower())
    if refused:
        raise ContainerRefused(f"{path.name}: {refused}")
    if path.suffix.lower() not in CONTAINER_SUFFIXES:
        raise ContainerRefused(
            f"{path.name} is not a .epro2 archive or .eprj3 folder project; "
            "this batch reads those two containers only "
            "(KiCad, .epcb2 and the online editor are refused by name)"
        )
    if path.suffix.lower() == ".eprj3":
        from .parsers.eprj3 import looks_like_eprj3

        if looks_like_eprj3(path):
            return ".eprj3"
        raise ContainerRefused(
            f"{path.name} is not an .eprj3 project index this batch can read; "
            "this command reads .epro2 archives and .eprj3 folder projects only"
        )
    return ".epro2"


def _select_unit(units: list[tuple[str, str, Any, Any]], wanted: str) -> int:
    """Index of the board ``wanted`` names, or a refusal that lists the choices.

    A title and a board uuid are both identity spellings the review runner
    already reports, so both are accepted — but **exact**, and never by
    position: several matches mean duplicate titles, which is a refusal because
    picking one of them would be picking arbitrarily.
    """
    if not wanted:
        if len(units) > 1:
            choices = ", ".join(
                _describe(title, uuid) for title, uuid, _read, _model in units
            )
            raise ContainerRefused(
                f"this container holds {len(units)} boards; pass --board with one of: "
                f"{choices} (the first board is never assumed)"
            )
        return 0
    matches = [
        index
        for index, (title, uuid, _read, _model) in enumerate(units)
        if wanted == title or (uuid and wanted == uuid)
    ]
    if not matches:
        choices = ", ".join(
            _describe(title, uuid) for title, uuid, _read, _model in units
        )
        raise ContainerRefused(
            f"--board {wanted!r} matches no board of this container; available: {choices}"
        )
    if len(matches) > 1:
        choices = ", ".join(_describe(*units[index][:2]) for index in matches)
        raise ContainerRefused(
            f"--board {wanted!r} matches {len(matches)} boards ({choices}); "
            "the container has duplicate titles, so pass the board uuid instead"
        )
    return matches[0]


def _describe(title: str, uuid: str) -> str:
    return f"{title} ({uuid})" if uuid else (title or "<untitled>")


def _read_conditions(path: Path, label: str = "conditions") -> dict[str, Any]:
    """One UTF-8 JSON object, refusing what `json.loads` alone would accept.

    A repeated key silently keeps the last spelling, `NaN`/`Infinity` are not
    JSON, and a non-object has no fields to measure — each is refused here, by
    name, so the core only ever sees a declared mapping. The ordinary field
    rules (unknown key, negative or missing quantity, malformed pair) stay in
    :func:`boardwise.core.pcbpower.analyze_power_loop`.

    ``label`` names the file in the refusal without changing the default
    spelling of `pcb power-loop`; `pcb net-clearance` reads two inputs through
    this same strict parser (068Q2d) and says which one it refused.
    """

    def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        row: dict[str, Any] = {}
        for key, value in pairs:
            if key in row:
                raise ValueError(f"duplicate JSON key {key!r}")
            row[key] = value
        return row

    def finite_float(token: str) -> float:
        # A nonzero sense current must never underflow to an unloaded branch.
        import math
        from decimal import Decimal

        value = float(token)
        if not math.isfinite(value) or (value == 0 and not Decimal(token).is_zero()):
            raise ValueError(f"number outside the supported range: {token}")
        return value

    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise ConditionsRefused(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise ConditionsRefused(f"{path}: is not UTF-8 ({error})") from error
    try:
        conditions = json.loads(
            text, object_pairs_hook=unique_pairs, parse_float=finite_float, parse_constant=finite_float
        )
    except ValueError as error:
        raise ConditionsRefused(
            f"{path}: is not a usable {label} JSON object ({error})"
        ) from error
    if not isinstance(conditions, dict):
        raise ConditionsRefused(f"{path}: {label} must be a JSON object")
    return conditions


def run_cli_net_path(args: argparse.Namespace) -> int:
    """Run one query and print its JSON payload; return the verdict's exit code."""
    from .core.netpath import find_net_path
    from .engines.pcbreview import review_units

    path = Path(str(args.file)).expanduser()
    try:
        kind = _check_container(path)
        units = review_units(path)
        if not units:
            raise ContainerRefused(
                f"{path.name} holds no PCB document; there is no board to ask about"
            )
        index = _select_unit(units, str(getattr(args, "board", "") or "").strip())
    except ContainerRefused as refusal:
        return _fail(str(refusal))
    except Exception as error:  # a parser refusal is still an input refusal
        return _fail(f"{path.name}: {error}")

    title, uuid, read_board, _read_model = units[index]
    try:
        board = read_board()
    except Exception as error:
        return _fail(f"{path.name}: board {_describe(title, uuid)} could not be read: {error}")

    result = find_net_path(
        board,
        str(args.from_ref),
        str(args.to_ref),
        source={
            "container": kind,
            "boardCount": len(units),
            "title": title,
            "uuid": uuid or None,
            "path": str(path),
        },
    )
    if getattr(args, "return_evidence", False):
        # 068Q2b: opt-in only. The judgement is core.pcbreturn's; this adapter
        # adds one section to the same payload and never changes the verdict,
        # the exit code or the default serialisation below.
        from .core.pcbreturn import return_evidence

        payload = result.as_dict()
        payload["returnEvidence"] = return_evidence(board, result)
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False))
    else:
        print(result.to_json(indent=None))
    return _VERDICT_EXIT.get(result.verdict, EXIT_INDETERMINATE)


def run_cli_power_loop(args: argparse.Namespace) -> int:
    """Measure one declared DC loop from a work-condition file (068Q2c).

    Assembly owns only the input chain — the same ``_check_container`` /
    ``review_units`` / ``_select_unit`` seam as `pcb net-path`, one board read
    exactly once — and the JSON envelope. Every judgement (the three declared
    paths, the series-chain checks, the 20 °C series estimate) belongs to
    :func:`boardwise.core.pcbpower.analyze_power_loop`.
    """
    from .core.pcbpower import analyze_power_loop
    from .engines.pcbreview import review_units

    path = Path(str(args.file)).expanduser()
    conditions_path = Path(str(args.conditions)).expanduser()
    try:
        conditions = _read_conditions(conditions_path)
        kind = _check_container(path)
        units = review_units(path)
        if not units:
            raise ContainerRefused(
                f"{path.name} holds no PCB document; there is no board to measure"
            )
        index = _select_unit(units, str(getattr(args, "board", "") or "").strip())
    except (ContainerRefused, ConditionsRefused) as refusal:
        return _fail_power(str(refusal))
    except Exception as error:  # a parser refusal is still an input refusal
        return _fail_power(f"{path.name}: {error}")

    title, uuid, read_board, _read_model = units[index]
    try:
        board = read_board()
    except Exception as error:
        return _fail_power(
            f"{path.name}: board {_describe(title, uuid)} could not be read: {error}"
        )

    source = {
        "container": kind,
        "boardCount": len(units),
        "title": title,
        "uuid": uuid or None,
        "path": str(path),
    }
    try:
        result = analyze_power_loop(board, conditions, source=source)
        encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (ValueError, OverflowError) as error:
        return _fail_power(f"{conditions_path.name}: {error}")

    print(encoded)
    return EXIT_ESTIMATED if result.get("state") == "estimated" else EXIT_PARTIAL


def run_cli_net_clearance(args: argparse.Namespace) -> int:
    """Measure the closest cross-net copper of one declared pair (068Q2d).

    Assembly owns only the input chain — the same ``_check_container`` /
    ``review_units`` / ``_select_unit`` seam as `pcb power-loop`, one board read
    exactly once — and the JSON envelope. The conditions file and the optional
    ``boardwise.safetyGap/1`` table are read through :func:`_read_conditions`,
    so a repeated key, a non-finite number or a non-object is refused here
    rather than measured. Every judgement (the same-layer and projection
    witnesses, the voltage rule, the screening state and its gaps) belongs to
    :func:`boardwise.engines.pcbspacing.analyze_net_clearance`.

    Exit 0 means the requested measurement evidence is complete — a
    ``screen.status`` of ``fail`` is an answer, not a shortfall — and exit 2 is
    the declared partial state (no same-layer point, a requested work condition
    missing, a missing rail voltage, screening pending or unknown). Nothing
    here signs off insulation, air clearance or creepage.
    """
    from .engines.pcbspacing import analyze_net_clearance
    from .engines.pcbreview import review_units

    path = Path(str(args.file)).expanduser()
    conditions: dict[str, Any] | None = None
    table: dict[str, Any] | None = None
    conditions_arg = getattr(args, "conditions", None)
    table_arg = getattr(args, "safety_gap", None)
    net_a = str(args.net_a)
    net_b = str(args.net_b)
    try:
        # An explicitly empty option is a caller error, not "not provided": the
        # two spellings mean different things and only omission is silent.
        if conditions_arg is not None:
            if not str(conditions_arg).strip():
                raise ConditionsRefused(
                    "--conditions is empty; pass a work-condition JSON file or "
                    "leave the option out"
                )
            conditions = _read_conditions(
                Path(str(conditions_arg)).expanduser(), label="conditions"
            )
        if table_arg is not None:
            if not str(table_arg).strip():
                raise ConditionsRefused(
                    "--safety-gap is empty; pass a boardwise.safetyGap/1 table or "
                    "leave the option out"
                )
            table_path = Path(str(table_arg)).expanduser()
            table = _read_conditions(table_path, label="safety-gap")
            schema = table.get("schema")
            if schema != "boardwise.safetyGap/1":
                raise ConditionsRefused(
                    f"{table_path.name}: is not a boardwise.safetyGap/1 table "
                    f"(schema={schema!r}); this command reads one declared pair's "
                    "safety-gap table only"
                )
        if not net_a.strip() or not net_b.strip():
            raise ConditionsRefused(
                "--net-a and --net-b must name the two nets of the pair; an empty "
                "net name is refused rather than measured"
            )
        kind = _check_container(path)
        units = review_units(path)
        if not units:
            raise ContainerRefused(
                f"{path.name} holds no PCB document; there is no board to measure"
            )
        index = _select_unit(units, str(getattr(args, "board", "") or "").strip())
    except (ContainerRefused, ConditionsRefused) as refusal:
        return _fail_clearance(str(refusal))
    except Exception as error:  # a parser refusal is still an input refusal
        return _fail_clearance(f"{path.name}: {error}")

    title, uuid, read_board, _read_model = units[index]
    try:
        board = read_board()
    except Exception as error:
        return _fail_clearance(
            f"{path.name}: board {_describe(title, uuid)} could not be read: {error}"
        )

    source = {
        "container": kind,
        "boardCount": len(units),
        "title": title,
        "uuid": uuid or None,
        "path": str(path),
    }
    try:
        result = analyze_net_clearance(
            board,
            net_a,
            net_b,
            conditions=conditions,
            table=table,
            source=source,
        )
        encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (ValueError, OverflowError) as error:
        return _fail_clearance(str(error))

    print(encoded)
    return EXIT_ESTIMATED if result.get("state") == "measured" else EXIT_PARTIAL
