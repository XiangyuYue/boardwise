"""068Q2b span report: fixed simulated captures, no production CLI dependency."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from tools import review_quality_068_span as span
from tools.review_quality_068_span_cases import CASE_NAMES, write_span_cases


# The original command's baseline on these controls; independent of the new
# supplement, and taken from the written cases rather than from its output.
_ORIGINAL = {
    "reach": ("NOT_PROVEN", 2),
    "skip": ("NOT_PROVEN", 2),
    "skip_other": ("NOT_PROVEN", 2),
    "same": ("NOT_PROVEN", 2),
    "outer": ("INDETERMINATE", 3),
    "unknown": ("INDETERMINATE", 3),
    "no_phys": ("NOT_PROVEN", 2),
    "region": ("NOT_PROVEN", 2),
    "short": ("NOT_PROVEN", 2),
    "track": ("CONNECTED", 0),
    "track_skip": ("NOT_PROVEN", 2),
}

# (without_fill.same_island, with_fill.same_island); None means omitted.
_VIEWS = {
    "reach": (False, True),
    "skip": (False, False),
    "skip_other": (False, True),
    "same": (False, True),
    "outer": (False, False),
    "unknown": (None, None),
    "no_phys": (False, False),
    "region": (False, False),
    "short": (False, False),
    "track": (True, True),
    "track_skip": (False, False),
}

_STATE = {
    "reach": "fill_dependent",
    "skip": "not_proven",
    "skip_other": "fill_dependent",
    "same": "fill_dependent",
    "outer": "not_proven",
    "unknown": "not_proven",
    "no_phys": "not_proven",
    "region": "not_proven",
    "short": "not_proven",
    "track": "independent",
    "track_skip": "not_proven",
}

_VIA_DEPENDENT = {
    "reach": True,
    "skip": None,
    "skip_other": True,
    "same": False,
    "outer": None,
    "unknown": None,
    "no_phys": None,
    "region": None,
    "short": None,
    "track": True,
    "track_skip": None,
}

_PHYSICAL = {
    "no_phys": [1, 16, 2],
}

_FILL = {
    "reach": [15],
    "skip": [15],
    "skip_other": [15],
    "same": [1],
    "outer": [15],
    "unknown": [15],
    "no_phys": [],
    "region": [],
    "short": [15],
    "track": [],
    "track_skip": [],
}

# Invalid exclusions leave V1 with no trusted layers in the proof.
_V1 = {
    "reach": ([1, 15, 16, 2], []),
    "skip": ([1, 16, 2], [15]),
    "skip_other": ([1, 15, 2], [16]),
    "same": ([1, 16, 2], [15]),
    "outer": ([], [2]),
    "unknown": ([], [99]),
    "no_phys": ([1, 16, 2], []),
    "region": ([1, 15, 16, 2], []),
    "short": ([1, 15, 16, 2], []),
    "track": ([1, 15, 16, 2], []),
    "track_skip": ([1, 16, 2], [15]),
}

_GAPS = {
    "skip": [{"code": "via_skips_fill_layer", "layer": 15}],
    "short": [{"code": "fill_reaches_end_only", "layers": [15]}],
}


def _view(same: bool) -> dict:
    return {
        "same_island": same,
        "islands": [],
        "island_count": 2,
        "start_island_id": 1,
        "end_island_id": 1 if same else 2,
    }


def _evidence(case: str) -> dict:
    physical = _PHYSICAL.get(case, [1, 15, 16, 2])
    layers, excluded = _V1[case]
    without_same, with_same = _VIEWS[case]
    return {
        "schema": span.SCHEMA,
        "state": _STATE[case],
        "reason": "simulated_fixture",
        "viaDependent": _VIA_DEPENDENT[case],
        "physicalLayers": physical,
        "fillLayers": _FILL[case],
        "vias": [
            {
                "id": "via-v2",
                "layers": physical,
                "excluded": [],
                "reason": None,
            },
            {
                "id": "via-v1",
                "layers": layers,
                "excluded": excluded,
                "reason": None if layers else "via_unused_layer_invalid",
            },
        ],
        "gaps": _GAPS.get(case, []),
        "with_fill": None if with_same is None else _view(with_same),
        "without_fill": None if without_same is None else _view(without_same),
    }


def _original(case: str, relative: str) -> dict:
    verdict, _code = _ORIGINAL[case]
    return {
        "schema": "boardwise.pcbNetPath/1",
        "verdict": verdict,
        "source": {
            "container": ".epro2",
            "boardCount": 1,
            "title": "PCB1",
            "uuid": None,
            "path": relative,
        },
        "errors": [],
        "unknown": [] if verdict != "INDETERMINATE" else [{"code": "layer_unknown"}],
        "ignored": [],
        "path": [],
        "hopCount": 0,
        "scope": {"note": "simulated fixture"},
    }


def _fake_pair(source: Path, directory: Path, name: str) -> tuple[dict, dict]:
    """Write canonical JSON files and return normalized captures."""
    relative = source.relative_to(directory).as_posix()
    original = _original(name, relative)
    evidence = _evidence(name)
    candidate = dict(original, returnEvidence=evidence)
    code = _ORIGINAL[name][1]
    for suffix, payload in (("path", original), ("return", candidate)):
        (directory / f"{name}.{suffix}.json").write_bytes(
            (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        )
    return (
        {"exit": code, "report": original},
        {"exit": code, "report": candidate, "returnEvidence": evidence},
    )


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict]:
    monkeypatch.setattr(span, "_capture_pair", _fake_pair)
    directory = tmp_path / "run"
    return directory, span.run(directory)


def test_new_call_is_the_same_args_plus_the_evidence_flag(monkeypatch):
    calls: list[list[str]] = []

    def fake_main(args):
        calls.append(list(args))
        print("{}")
        return 2

    monkeypatch.setattr(span.cli, "main", fake_main)
    source = Path("inputs/pcb_span_reach.epro2")
    code, text = span._run_cli(source, evidence=True)
    assert code == 2
    assert text == "{}\n"
    assert calls == [
        [
            "pcb",
            "net-path",
            str(source),
            "--from",
            "J1.1",
            "--to",
            "J2.1",
            "--return-evidence",
        ]
    ]


def test_report_prints_measured_fields_and_reachable_files(tmp_path, monkeypatch):
    directory, summary = _run(tmp_path, monkeypatch)
    assert summary["schema"] == "068Q2b/1"
    assert [row["case"] for row in summary["rows"]] == list(CASE_NAMES)
    assert len({row["sha256"] for row in summary["rows"]}) == 11
    assert summary["counts"]["independent"] == 1
    assert summary["counts"]["fill_dependent"] == 3
    assert summary["counts"]["not_proven"] == 7
    assert summary["counts"]["via_yes"] == 3
    assert summary["counts"]["via_no"] == 1
    assert summary["counts"]["via_unknown"] == 7

    by_case = {row["case"]: row for row in summary["rows"]}
    assert by_case["outer"]["observed"]["v1_layers"] == []
    assert by_case["same"]["observed"]["via_dependent"] is False
    assert by_case["reach"]["observed"]["fill_layers"] == [15]
    assert by_case["region"]["observed"]["fill_layers"] == []

    for row in summary["rows"]:
        case = row["case"]
        source = directory / "inputs" / f"pcb_span_{case}.epro2"
        assert hashlib.sha256(source.read_bytes()).hexdigest() == row["sha256"]
        relative = f"inputs/pcb_span_{case}.epro2"
        assert row["path"]["report"]["source"]["path"] == relative
        assert row["return"]["report"]["source"]["path"] == relative
        assert row["return"]["report"]["returnEvidence"] == _evidence(case)
        assert (directory / f"{case}.path.json").is_file()
        assert (directory / f"{case}.return.json").is_file()

    html = (directory / "report.html").read_text(encoding="utf-8")
    for needle in (
        'lang="zh-CN"',
        'name="viewport"',
        "overflow-x:auto",
        "V1 有效层",
        "实际填充层",
        "依赖过孔",
        "未证实",
        "不能据此推断断路",
        "1 · 15",
        "展开输入摘要和两份归一后的 JSON",
        "without_fill</code> / <code>with_fill",
    ):
        assert needle in html
    assert html.count("<details>") == 11
    links = re.findall(r'href="([^"]+)"', html)
    assert len(set(links)) == 34
    assert len(links) == 56
    for link in set(links):
        assert (directory / link).is_file(), link


def test_replay_is_byte_stable_and_refuses_an_existing_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(span, "_capture_pair", _fake_pair)
    first = tmp_path / "first"
    second = tmp_path / "second"
    span.run(first)
    span.run(second)
    for name in ("summary.json", "report.html"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    with pytest.raises(FileExistsError):
        span.run(first)


def test_payload_comparison_rejects_a_changed_original():
    original = _original("reach", "inputs/pcb_span_reach.epro2")
    candidate = dict(original, returnEvidence=_evidence("reach"))
    span._verify_same("reach", original, candidate, 2, 2)

    injected = dict(candidate)
    injected["ignored"] = [{"code": "injected"}]
    with pytest.raises(ValueError, match="returnEvidence"):
        span._verify_same("reach", original, injected, 2, 2)

    with pytest.raises(ValueError, match="returnEvidence"):
        span._verify_same("reach", original, dict(original), 2, 2)

    with pytest.raises(ValueError, match="exit"):
        span._verify_same("reach", original, candidate, 2, 0)


def test_report_prints_the_measured_v1_layers_not_a_constant(tmp_path, monkeypatch):
    _, summary = _run(tmp_path, monkeypatch)
    outer = next(row for row in summary["rows"] if row["case"] == "outer")
    assert outer["observed"]["v1_layers"] == []
    assert "1 · 47 · 2" not in span._report(summary)

    changed = copy.deepcopy(summary)
    changed_outer = next(row for row in changed["rows"] if row["case"] == "outer")
    changed_outer["observed"]["v1_layers"] = [1, 47, 2]
    assert span._report(changed).count("1 · 47 · 2") == 1


def test_unproved_pair_has_no_via_dependency_and_cannot_use_an_absent_layer():
    with pytest.raises(ValueError, match='viaDependent'):
        span._validate_evidence('skip', {'returnEvidence': dict(_evidence('skip'), viaDependent=True)})
    with pytest.raises(ValueError, match='fillLayers'):
        span._validate_evidence('no_phys', {'returnEvidence': dict(_evidence('no_phys'), fillLayers=[15])})


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "state",
        "viaDependent",
        "physicalLayers",
        "fillLayers",
        "vias",
        "with_fill",
        "without_fill",
        "gaps",
    ],
)
def test_invalid_supplement_is_refused(fault):
    evidence = _evidence("reach")
    broken = copy.deepcopy(evidence)
    if fault == "schema":
        broken["schema"] = "other/1"
    elif fault == "state":
        broken["state"] = "connected"
    elif fault == "viaDependent":
        broken["viaDependent"] = "yes"
    elif fault == "physicalLayers":
        broken["physicalLayers"] = [1, "15"]
    elif fault == "fillLayers":
        broken["fillLayers"] = [None]
    elif fault == "vias":
        broken["vias"] = []
    elif fault == "with_fill":
        broken["with_fill"] = {"same_island": "yes"}
    elif fault == "without_fill":
        broken["without_fill"] = {}
    elif fault == "gaps":
        broken["gaps"] = [1]
    with pytest.raises(ValueError):
        span._validate_evidence("reach", {"returnEvidence": broken})


def test_state_and_island_views_must_agree():
    evidence = _evidence("reach")
    contradiction = copy.deepcopy(evidence)
    contradiction["state"] = "not_proven"
    with pytest.raises(ValueError, match="not_proven"):
        span._validate_evidence("reach", {"returnEvidence": contradiction})


def test_control_inventory_is_the_eleven_written_cases(tmp_path):
    files = write_span_cases(tmp_path / "inputs")
    assert tuple(files) == CASE_NAMES
    assert len(files) == 11
