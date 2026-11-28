"""621D2 — the canonical PCB declaration model behind its two real consumers.

What this file pins, in the task book's order:

* **the request document** (§2) — root, document, identity and record are
  closed; the three declaration record types travel with the keys
  ``parse_id_tuple`` already decided, in file order, with the raw body; a
  record the projection skips (empty body, an id that is not an integer, a
  ``NET`` with no name) never reaches the batch.
* **the process count** (§4) — one model process per ``collect_pcb_context``,
  **zero** for an empty batch and **zero** in ``off``; a document with no
  declaration records still asks, and gets three empty collections.
* **the answer document** (§3) — schema, domain, ``queryId`` order, identity,
  every row's closed field set, types (a bool is not an integer), finiteness
  and null-ness; a wrong ``diffPositive`` type, a zero permittivity written as
  ``0.0``, a non-finite thickness or a reordered answer is a **named refusal**,
  never a Python fallback.
* **the two anchors** (§4) — ROBOT and 毕设FOC 1.0.0 keep their canonical
  declaration hashes, their declared differential pairs and their physical
  copper layers, and ``require`` reproduces them through the **real binary**
  along with ``identify_diff_pairs``, ``read_stackup`` and the complete
  ``BoardGeometry``.
* **the V4 seam** (§6) — a synthetic ``.eprj3`` folder with one and with two
  boards: ``off`` and ``require`` agree, each board is its own batch under its
  own identity, and ``off`` starts no process at all.

The synthetic vocabulary is 038F4's folder builder, so this file adds the
declaration seam rather than a second fixture language. Nothing here widens an
existing test: the multi-board and diverging-library refusals stay where 038P /
038P1 wrote them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from boardwise.core import modeljson
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.geometry import LayerInfo, NetMeta, StackupEntry
from boardwise.core.highspeed import identify_diff_pairs
from boardwise.core.measure import read_stackup
from boardwise.parsers.epru import (
    PCB_DOC_TYPE,
    collect_pcb_context,
    declaration_records,
    extract_board,
    load_epro2_source,
    parse_epru_text,
)
from boardwise.parsers.eprj3 import load_eprj3_pcb_source

from test_038f4_eprj3_pcb_source import _head, _record, _write_project  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
ROBOT = FIXTURES / "ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
FOC_100 = FIXTURES / "ProPrj_毕设FOC驱动板_v1.0.0_2026-10-07.epro2"

#: §4's two anchors: the declaration counts, the declared pairs, the physical
#: copper layers and the canonical SHA-256 of the three arrays.
ROBOT_ANCHOR = {
    "layers": 62,
    "stackup": 13,
    "net_meta": 46,
    "sha256": "1a6b4a1821ec212e6a8db65faa1aaf37572875f41eb0818f1bfe25681d0d9a31",
    #: The flag is the file's own statement and is never normalised against the
    #: net name (182): ``isPositiveNet`` is true on ``D-`` here.
    "pairs": [("DP1", "D-", "D+")],
    "copper": [1, 2, 15, 16],
}
FOC_ANCHOR = {
    "layers": 92,
    "stackup": 13,
    "net_meta": 87,
    "sha256": "a5a77828e6b078b4ace13750060e0ab5ce29153ae90f2de6dd136acea59dec43",
    "pairs": [("DP1", "D-", "D+"), ("DP2", "CAN_L", "CAN_H")],
    "copper": [1, 2, 15, 16],
}


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
#: The **only** skip condition: no binary at all. A binary that is there but
#: predates this batch (no ``model`` subcommand) must fail these tests — a
#: stale build is a red, not a skip.
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason=(
        "the Rust boardwise-cli is not built in this checkout "
        "(`cargo build -p boardwise-cli`); the off/require comparison is the "
        "one thing a Python-only run cannot answer"
    ),
)


# --------------------------------------------------------------------------
# the canonical hash (§4): the three arrays of dataclass fields, sorted keys,
# compact UTF-8 JSON — the envelope is not part of it
# --------------------------------------------------------------------------


def declarations_hash(layers, stackup, net_meta) -> str:
    document = {
        "layers": [asdict(value) for value in layers],
        "stackup": [asdict(value) for value in stackup],
        "netMeta": [asdict(value) for value in net_meta],
    }
    payload = json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def board_hash(board) -> str:
    return declarations_hash(
        board.layers.values(), board.stackup, board.net_meta.values()
    )


def _board_of(path: Path):
    """``(board geometry, source)`` of one ``.epro2`` — built once per call."""
    source = load_epro2_source(path)
    document = next(d for d in source.documents if d.doc_type == PCB_DOC_TYPE)
    board = extract_board(
        document, source.footprints(), source.stats, source.footprint_artwork()
    )
    return board, source


# --------------------------------------------------------------------------
# a synthetic board with declaration rows, built the 038F4 way
# --------------------------------------------------------------------------


def _layer(layer_id: int, name: str, layer_type: str) -> str:
    return _record(
        {"type": "LAYER", "id": json.dumps(["LAYER", layer_id])},
        {"layerName": name, "layerType": layer_type},
    )


def _phys(layer_id: int, **body) -> str:
    return _record(
        {"type": "LAYER_PHYS", "id": json.dumps(["LAYER_PHYS", layer_id])}, body
    )


def _net(name: str, **body) -> str:
    return _record({"type": "NET", "id": json.dumps(["NET", name])}, body)


DEFAULT_DECLARATIONS = [
    _layer(1, "Top Layer", "TOP"),
    _layer(2, "Bottom Layer", "BOTTOM"),
    _phys(1, zIndex=1000, material="Copper", thickness=1.378),
    _phys(
        15,
        zIndex=1002,
        material="FR4",
        thickness=59.449,
        permittivity=4.5,
        lossTangent=0.02,
    ),
    _net("D+", differentialName="DP1", isPositiveNet=True),
    _net("D-", differentialName="DP1", isPositiveNet=False),
]


def _pcb_stream(
    *,
    uuid: str = "pcb-uuid",
    version: str | None = "4.1.60",
    title: str = "PCB1",
    declarations: list[str] | None = None,
) -> str:
    """One PCB document: a head, a META, a placed part, and the records given."""
    lines = [
        _head("PCB", uuid, version),
        _record({"type": "META", "id": "META"}, {"title": title, "docType": 3}),
        _record(
            {"type": "COMPONENT", "id": "part-u1"},
            {"partId": "part-u1", "x": 10.0, "y": 20.0, "rotation": 0, "zIndex": 1},
        ),
        _record(
            {"type": "ATTR", "id": "attr-u1"},
            {"parentId": "part-u1", "key": "Designator", "value": "U1"},
        ),
    ]
    lines.extend(DEFAULT_DECLARATIONS if declarations is None else declarations)
    return "\n".join(lines) + "\n"


def _geometry(text: str):
    return parse_epru_text(text, source="synthetic.epru")


# --------------------------------------------------------------------------
# the stub: an answer built from the request, the way the contract says
# --------------------------------------------------------------------------


def _as_float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def _positive(value: object) -> float | None:
    number = _as_float(value)
    return number if number > 0 else None


def _text_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def emulate(request: dict) -> dict:
    """The contract's answer for ``request``, computed independently here.

    This is the test's own reading of §3, not a call into the production
    adapter: the stub has to be able to disagree with the adapter, which is
    what makes it useful — and it is how ``off`` and ``require`` are compared
    on a board small enough to read by eye.
    """
    results = []
    for document in request["documents"]:
        layers: dict[int, dict] = {}
        stackup: list[dict] = []
        net_meta: dict[str, dict] = {}
        for record in document["records"]:
            body = record["body"]
            if record["kind"] == "layer":
                layers[record["key"]] = {
                    "layerId": record["key"],
                    "name": str(body.get("layerName") or ""),
                    "layerType": str(body.get("layerType") or ""),
                }
            elif record["kind"] == "stackup":
                stackup.append(
                    {
                        "layerId": record["key"],
                        "zIndex": int(_as_float(body.get("zIndex"))),
                        "material": str(body.get("material") or ""),
                        "thickness": _as_float(body.get("thickness")),
                        "permittivity": _positive(body.get("permittivity")),
                        "lossTangent": _positive(body.get("lossTangent")),
                    }
                )
            else:
                positive = body.get("isPositiveNet")
                net_meta[record["key"]] = {
                    "name": record["key"],
                    "diffPair": _text_or_none(body.get("differentialName")),
                    "diffPositive": positive if isinstance(positive, bool) else None,
                    "equalLengthGroup": _text_or_none(body.get("equalLengthGroupName")),
                    "netClass": None,
                    "declaredDiffWidth": None,
                    "declaredDiffGap": None,
                }
        stackup.sort(key=lambda entry: entry["zIndex"])
        results.append(
            {
                "queryId": document["queryId"],
                "identity": document["identity"],
                "declarations": {
                    "layers": list(layers.values()),
                    "stackup": stackup,
                    "netMeta": list(net_meta.values()),
                },
            }
        )
    return {
        "schema": modeljson.OUTPUT_SCHEMA,
        "domain": modeljson.DOMAIN,
        "results": results,
    }


def _responding(*, mutate=None, calls=None, raw=None):
    """A ``process`` stand-in: record the call, then answer the contract."""

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        if calls is not None:
            calls.append({"argv": list(argv), "request": request, "payload": payload})
        if raw is not None:
            return subprocess.CompletedProcess(argv, 0, raw, b"")
        answer = emulate(request)
        if mutate is not None:
            mutate(answer)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    return run


def _boom(*_args, **_kwargs):  # pragma: no cover - it must never run
    raise AssertionError("this batch must not start a process")


@pytest.fixture
def require(monkeypatch):
    """``require`` mode with a stubbed process; yields the recorded calls."""
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    return calls


# --------------------------------------------------------------------------
# 1. the request document: closed, in file order, only the three kinds
# --------------------------------------------------------------------------


def test_the_batch_is_one_closed_document_in_file_order(require):
    stream = _pcb_stream(
        declarations=[
            _layer(1, "Top Layer", "TOP"),
            _net("", differentialName="DP9"),
            _net("D+", differentialName="DP1", isPositiveNet=True, netType=None),
            _record({"type": "NET", "id": '["NET","NO_BODY"]'}, None),
            _record({"type": "LAYER", "id": '["LAYER","abc"]'}, {"layerName": "x"}),
            _record({"type": "LAYER", "id": "no-array"}, {"layerName": "y"}),
            _phys(
                15,
                zIndex=1002,
                material="FR4",
                thickness=59.449,
                permittivity=4.5,
                lossTangent=0.02,
            ),
            _layer(1, "Top Layer (edited)", "TOP"),
        ]
    )
    board = _geometry(stream)

    # one process for the whole document, and it is `boardwise-cli model`
    assert len(require) == 1
    assert require[0]["argv"][1] == "model"
    request = require[0]["request"]

    assert set(request) == {"schema", "domain", "documents"}
    assert request["schema"] == "boardwise.canonical-model-input/1"
    assert request["domain"] == "pcb-declarations"
    (document,) = request["documents"]
    assert set(document) == {"queryId", "identity", "records"}
    assert document["queryId"] == "pcb0"
    # §2: the uuid in full, the title unknown, the document's own editVersion
    assert document["identity"] == {
        "source": "synthetic.epru",
        "boardUuid": "pcb-uuid",
        "title": None,
        "editVersion": "4.1.60",
    }
    # the skipped records never arrive: an empty body, a NET with no name, a
    # LAYER id that is not an integer, and an id that is not even an array
    assert [(record["kind"], record["key"]) for record in document["records"]] == [
        ("layer", 1),
        ("net", "D+"),
        ("stackup", 15),
        ("layer", 1),
    ]
    for record in document["records"]:
        assert set(record) == {"kind", "key", "body"}
    # the body is the record's own object: the field this domain does not read
    # is still there, and the one it does is untouched
    assert document["records"][1]["body"] == {
        "differentialName": "DP1",
        "isPositiveNet": True,
        "netType": None,
    }
    # «首次位置、最后值» survives the round trip, in one position
    assert board.layers[1].name == "Top Layer (edited)"
    assert list(board.layers) == [1]


def test_the_projection_carries_no_bodyless_row():
    source = load_epro2_source(ROBOT)
    document = next(d for d in source.documents if d.doc_type == PCB_DOC_TYPE)
    records = declaration_records(document)
    assert all(record.body is not None for record in records)
    assert {record.kind for record in records} == {"layer", "stackup", "net"}
    # ROBOT's anchor counts, straight from the projection
    assert [
        sum(1 for record in records if record.kind == kind)
        for kind in ("layer", "stackup", "net")
    ] == [62, 13, 46]


# --------------------------------------------------------------------------
# 2. one process per context, zero for an empty batch, zero in `off`
# --------------------------------------------------------------------------


def test_an_empty_batch_starts_no_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    assert modeljson.declare([]) == []


def test_a_document_with_no_declaration_records_still_asks(require):
    board = _geometry(_pcb_stream(declarations=[]))
    assert len(require) == 1
    assert require[0]["request"]["documents"][0]["records"] == []
    assert board.layers == {}
    assert board.stackup == []
    assert board.net_meta == {}


def test_off_never_starts_a_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    board = _geometry(_pcb_stream())
    assert list(board.layers) == [1, 2]
    assert [entry.layer_id for entry in board.stackup] == [1, 15]
    assert list(board.net_meta) == ["D+", "D-"]


def test_off_and_require_agree_on_a_synthetic_board(monkeypatch, require):
    stream = _pcb_stream(
        declarations=[
            _layer(1, "Top Layer", "TOP"),
            _layer(1, "Top Layer (edited)", "TOP"),
            _layer(2, "Bottom Layer", "BOTTOM"),
            _phys(2, zIndex=2000, material="Copper", thickness=1.378),
            _phys(
                15,
                zIndex=1002,
                material="FR4",
                thickness=59.449,
                permittivity=4.5,
                lossTangent=0.02,
            ),
            _phys(
                16,
                zIndex=1002,
                material="PP",
                thickness=3.9,
                permittivity=0,
                lossTangent=-1,
            ),
            _net("D+", differentialName="DP1", isPositiveNet=True),
            _net("D-", differentialName="DP1", isPositiveNet="false"),
            _net("CLK", equalLengthGroupName="  EL1  "),
        ]
    )
    required = _geometry(stream)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    python = _geometry(stream)

    assert board_hash(required) == board_hash(python)
    assert required.layers == python.layers
    assert required.stackup == python.stackup
    assert required.net_meta == python.net_meta
    # the three tricky declarations, spelled out
    assert [(entry.layer_id, entry.z_index) for entry in python.stackup] == [
        (15, 1002),
        (16, 1002),
        (2, 2000),
    ]
    # a zero and a negative dielectric are 未声明, never 0.0
    assert python.stackup[1].permittivity is None
    assert python.stackup[1].loss_tangent is None
    assert python.stackup[0].permittivity == 4.5
    # the string "false" is not a polarity; a group name is stripped
    assert python.net_meta["D-"].diff_positive is None
    assert python.net_meta["CLK"].equal_length_group == "EL1"
    assert python.net_meta["D-"].equal_length_group is None


# --------------------------------------------------------------------------
# 3. the answer document: every disagreement is a named refusal
# --------------------------------------------------------------------------


def _first(answer: dict) -> dict:
    return answer["results"][0]


def _row(answer: dict, key: str, index: int = 0) -> dict:
    return _first(answer)["declarations"][key][index]


REJECTIONS = {
    "wrong schema": lambda a: a.__setitem__("schema", "boardwise.canonical-model/2"),
    "wrong domain": lambda a: a.__setitem__("domain", "pcb-geometry"),
    "root extra field": lambda a: a.__setitem__("note", "extra"),
    "root missing results": lambda a: a.pop("results"),
    "results not an array": lambda a: a.__setitem__("results", {}),
    "no result for the document": lambda a: a.__setitem__("results", []),
    "wrong queryId": lambda a: _first(a).__setitem__("queryId", "pcb1"),
    "result extra field": lambda a: _first(a).__setitem__("extra", 1),
    "identity title changed": lambda a: _first(a)["identity"].__setitem__("title", "PCB1"),
    "identity editVersion dropped": lambda a: _first(a)["identity"].pop("editVersion"),
    "declarations extra field": lambda a: _first(a)["declarations"].__setitem__(
        "netClass", []
    ),
    "declarations missing netMeta": lambda a: _first(a)["declarations"].pop("netMeta"),
    "layers not an array": lambda a: _first(a)["declarations"].__setitem__("layers", {}),
    "layer row extra field": lambda a: _row(a, "layers").__setitem__("zIndex", 1),
    "layer row missing name": lambda a: _row(a, "layers").pop("name"),
    "layerId is a bool": lambda a: _row(a, "layers").__setitem__("layerId", True),
    "layerId is a float": lambda a: _row(a, "layers").__setitem__("layerId", 1.0),
    "layer name is null": lambda a: _row(a, "layers").__setitem__("name", None),
    "thickness is a string": lambda a: _row(a, "stackup").__setitem__(
        "thickness", "1.378"
    ),
    "thickness is infinite": lambda a: _row(a, "stackup").__setitem__(
        "thickness", float("inf")
    ),
    "zIndex is a bool": lambda a: _row(a, "stackup").__setitem__("zIndex", False),
    "permittivity written as 0.0": lambda a: _row(a, "stackup").__setitem__(
        "permittivity", 0.0
    ),
    "permittivity is negative": lambda a: _row(a, "stackup").__setitem__(
        "permittivity", -4.5
    ),
    "permittivity is a string": lambda a: _row(a, "stackup").__setitem__(
        "permittivity", "4.5"
    ),
    "lossTangent is infinite": lambda a: _row(a, "stackup").__setitem__(
        "lossTangent", float("-inf")
    ),
    "diffPositive is the string false": lambda a: _row(a, "netMeta").__setitem__(
        "diffPositive", "false"
    ),
    "diffPositive is an int": lambda a: _row(a, "netMeta").__setitem__("diffPositive", 0),
    "net name is empty": lambda a: _row(a, "netMeta").__setitem__("name", ""),
    "net row netClass is not null": lambda a: _row(a, "netMeta").__setitem__(
        "netClass", "HV"
    ),
    "net row missing netClass": lambda a: _row(a, "netMeta").pop("netClass"),
    "declaredDiffWidth is a number": lambda a: _row(a, "netMeta").__setitem__(
        "declaredDiffWidth", 0.2
    ),
}


@pytest.mark.parametrize("case", sorted(REJECTIONS))
def test_a_broken_answer_is_a_named_refusal(monkeypatch, case):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=REJECTIONS[case]))
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        _geometry(_pcb_stream())


def test_an_answer_out_of_request_order_is_refused(monkeypatch):
    def swap(answer):
        answer["results"].reverse()

    identity = modeljson.Identity(source="s", board_uuid="u")
    queries = [
        modeljson.query(
            f"d{index}",
            modeljson.Identity(source="s", board_uuid=f"board-{index}"),
            [modeljson.DeclarationRecord("net", f"N{index}", {"isPositiveNet": True})],
        )
        for index in range(2)
    ]
    assert identity.source == "s"
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=swap))
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        modeljson.declare(queries)


def test_a_missing_binary_is_a_named_refusal(monkeypatch, tmp_path):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setenv(core_reviewmath.BINARY_ENV, str(tmp_path / "no-such-cli"))
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        _geometry(_pcb_stream())
    assert "no binary is there" in str(caught.value)


def test_a_non_zero_exit_is_a_named_refusal(monkeypatch):
    def exit_two(argv, payload, timeout):
        envelope = {
            "schema": "boardwise.cli-result/1",
            "command": "model",
            "error": {"code": "BAD_REQUEST", "message": "documents[0].records[0]"},
        }
        return subprocess.CompletedProcess(argv, 2, b"", json.dumps(envelope).encode())

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", exit_two)
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        _geometry(_pcb_stream())
    assert "documents[0].records[0]" in str(caught.value)


def test_a_response_that_is_not_json_is_a_named_refusal(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(raw=b"not json"))
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        _geometry(_pcb_stream())


def test_an_over_budget_batch_is_refused_before_the_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    monkeypatch.setattr(modeljson, "MAX_RECORDS", 2)
    records = [modeljson.DeclarationRecord("layer", 1, {"layerName": "x"})] * 3
    queries = [
        modeljson.query(f"d{index}", modeljson.Identity(source="s", board_uuid="u"), records)
        for index in range(2)
    ]
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        modeljson.declare(queries)


def test_a_projection_that_cannot_be_expressed_is_refused():
    identity = modeljson.Identity(source="s", board_uuid="u")
    for query_id, record in [
        ("", modeljson.DeclarationRecord("layer", 1, {})),
        ("d", modeljson.DeclarationRecord("net", "", {})),
        ("d", modeljson.DeclarationRecord("layer", "1", {})),
        ("d", modeljson.DeclarationRecord("via", 1, {})),
    ]:
        with pytest.raises(core_reviewmath.ReviewMathBackendError):
            modeljson.query(query_id, identity, [record])


# --------------------------------------------------------------------------
# 4. the two anchors: hashes, pairs, copper layers, then the real binary
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path,anchor",
    [(ROBOT, ROBOT_ANCHOR), (FOC_100, FOC_ANCHOR)],
    ids=["robot", "foc-1.0.0"],
)
def test_an_anchor_keeps_its_declarations_and_its_two_consumers(path, anchor):
    board, _source = _board_of(path)
    assert board_hash(board) == anchor["sha256"]
    assert (
        len(board.layers),
        len(board.stackup),
        len(board.net_meta),
    ) == (anchor["layers"], anchor["stackup"], anchor["net_meta"])
    assert sorted(
        (pair.group, pair.positive, pair.negative) for pair in identify_diff_pairs(board)
    ) == sorted(anchor["pairs"])
    stackup = read_stackup(board)
    assert [info.layer_id for info in stackup.copper_layers] == anchor["copper"]
    assert stackup.copper_count == len(anchor["copper"])


@requires_rust
@pytest.mark.parametrize(
    "path,anchor",
    [(ROBOT, ROBOT_ANCHOR), (FOC_100, FOC_ANCHOR)],
    ids=["robot", "foc-1.0.0"],
)
def test_the_real_projection_reproduces_the_python_board(monkeypatch, path, anchor):
    calls: list[dict] = []
    real = core_reviewmath._run_process

    def counting(argv, payload, timeout):
        calls.append(
            {"argv": list(argv), "request": json.loads(payload.decode("utf-8"))}
        )
        return real(argv, payload, timeout)

    monkeypatch.setattr(core_reviewmath, "_run_process", counting)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off_board, _off_source = _board_of(path)
    assert calls == [], "off must not start a process"
    off_hash = board_hash(off_board)

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    on_board, on_source = _board_of(path)
    assert len(calls) == 1, "one model batch per collect_pcb_context"
    assert calls[0]["argv"][1] == "model"
    assert len(calls[0]["request"]["documents"]) == 1

    assert board_hash(on_board) == anchor["sha256"]
    assert board_hash(on_board) == off_hash
    assert on_board.layers == off_board.layers
    assert on_board.stackup == off_board.stackup
    assert on_board.net_meta == off_board.net_meta
    assert identify_diff_pairs(on_board) == identify_diff_pairs(off_board)
    assert read_stackup(on_board) == read_stackup(off_board)
    # the negative control: every non-declaration bit of the board is unchanged
    assert on_board == off_board
    assert on_source.stats.pcb_records == _off_source.stats.pcb_records


@requires_rust
def test_the_real_binary_answers_the_canonical_document(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setenv(core_reviewmath.BINARY_ENV, str(RUST))
    source = load_epro2_source(ROBOT)
    document = next(d for d in source.documents if d.doc_type == PCB_DOC_TYPE)
    identity = modeljson.Identity(
        source=str(ROBOT),
        board_uuid=str(document.uuid or ""),
        title=None,
        edit_version=document.edit_version,
    )
    (declarations,) = modeljson.declare(
        [modeljson.query("pcb0", identity, declaration_records(document))]
    )
    assert (
        declarations_hash(
            declarations.layers.values(),
            declarations.stackup,
            declarations.net_meta.values(),
        )
        == ROBOT_ANCHOR["sha256"]
    )


# --------------------------------------------------------------------------
# 5. the V4 seam: a synthetic folder project, one board and two
# --------------------------------------------------------------------------


BOARD_ONE = [
    _layer(1, "Top Layer", "TOP"),
    _phys(1, zIndex=1000, material="Copper", thickness=1.378),
    _net("D+", differentialName="DP1", isPositiveNet=True),
]
BOARD_TWO = [
    _layer(1, "Top Layer", "TOP"),
    _layer(20, "Inner1", "PLANE"),
    _phys(1, zIndex=1000, material="Copper", thickness=1.378),
    _phys(20, zIndex=1002, material="FR4", thickness=10.0, permittivity=4.2),
    _net("CAN_H", differentialName="DP2", isPositiveNet=True),
]


def test_a_synthetic_eprj3_board_agrees_in_both_modes(tmp_path, monkeypatch, require):
    root = _write_project(
        tmp_path / "proj",
        pcb={"pcb/PCB1.epcb2": _pcb_stream(uuid="board-one", declarations=BOARD_ONE)},
    )
    required = load_eprj3_pcb_source(root).pcb_context()
    assert len(require) == 1
    assert require[0]["request"]["documents"][0]["identity"] == {
        "source": str(root),
        "boardUuid": "board-one",
        "title": None,
        "editVersion": "4.1.60",
    }

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    python = load_eprj3_pcb_source(root).pcb_context()
    assert declarations_hash(
        required.layers.values(), required.stackup, required.net_meta.values()
    ) == declarations_hash(
        python.layers.values(), python.stackup, python.net_meta.values()
    )


def test_two_synthetic_boards_are_two_batches_under_two_identities(
    tmp_path, require
):
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _pcb_stream(uuid="board-one", declarations=BOARD_ONE),
            "pcb/PCB2.epcb2": _pcb_stream(uuid="board-two", declarations=BOARD_TWO),
        },
        pcb_titles={"board-one": "first", "board-two": "second"},
    )
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    assert len(documents) == 2

    contexts = [
        collect_pcb_context(
            document, source.footprints(), source.stats, source.footprint_artwork()
        )
        for document in documents
    ]
    assert len(require) == 2, "one batch per context, never one per record"
    identities = [call["request"]["documents"][0]["identity"] for call in require]
    assert [item["boardUuid"] for item in identities] == ["board-one", "board-two"]
    assert [len(call["request"]["documents"][0]["records"]) for call in require] == [3, 5]
    assert list(contexts[0].layers) == [1]
    assert list(contexts[1].layers) == [1, 20]
    assert list(contexts[0].net_meta) == ["D+"]
    assert list(contexts[1].net_meta) == ["CAN_H"]
    assert [entry.permittivity for entry in contexts[1].stackup] == [None, 4.2]


def test_the_rebuilt_rows_are_the_walk_s_dataclasses():
    board = _geometry(_pcb_stream())
    assert all(isinstance(value, LayerInfo) for value in board.layers.values())
    assert all(isinstance(value, StackupEntry) for value in board.stackup)
    assert all(isinstance(value, NetMeta) for value in board.net_meta.values())
