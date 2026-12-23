"""R1 disclosure-1223: additive unproven truncation buckets and boardEndpoints schema.

All fixtures are synthetic and in-memory or built under pytest tmp_path; no real
project container is committed. The pure bucket function reads the same
``source.unprovenNets`` shape ``cli`` writes (nets/reasons), the front page
renders it through the existing ``render_front`` seam, and the JSON schema is
checked with the repository's own subset validator (same vocabulary the Rust
reader uses).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from boardwise.core.geometry import BoardGeometry, ComponentPlacement, PadGeometry
from boardwise.core.model import (
    TRUNCATED_BY_BLOCK_PORT,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_DESIGNATOR,
    WELDED_BY_NAME,
)
from boardwise.engines import pcbreview, reviewfront
from boardwise.engines.checkup import (
    board_report_section,
    render_board_report,
    render_report_markdown,
)
from boardwise.engines.review import (
    TRUNCATED_REASON_KEYS,
    unproven_truncation_summary,
)
from tools.contract_validate import validate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads(
    (ROOT / "contracts" / "json" / "review-report-v1.schema.json").read_text(
        encoding="utf-8"
    )
)
OLD_REPORT = json.loads(
    (ROOT / "contracts" / "differential" / "inputs" / "review-report.json").read_text(
        encoding="utf-8"
    )
)


def _report(unproven=None, *, verdict="incomplete"):
    report = {
        "source": {
            "tier": "per-page",
            "tierLabel": "逐页导出",
            "attempts": [],
            "notes": [],
        },
        "model": {
            "boards": [
                {
                    "uuid": "u1",
                    "title": "Board1",
                    "components": 3,
                    "pages": ["p1", "p2"],
                    "nets": 6,
                }
            ],
            "components": 3,
            "nets": 6,
        },
        "pcb_review": {"boards": []},
        "modules": [],
        "findings": [],
        "summary": {
            "errorCount": 0,
            "warnCount": 0,
            "infoCount": 0,
            "errors": [],
            "conclusion": "无 ERROR",
        },
        "completion": {
            "verdict": verdict,
            "verdictWhy": ["合成样本：缺手册未审"] if verdict == "incomplete" else [],
            "unreviewedParts": 0,
            "warningsPendingTriage": 0,
        },
        "conclusion": {
            "verdict": verdict,
            "exitCode": 3 if verdict == "incomplete" else 0,
            "mayClaimPassed": False,
            "mayQuotePassed": verdict == "complete",
            "oneLiner": "合成结论句",
            "blockers": ["合成样本：缺手册未审"] if verdict == "incomplete" else [],
        },
        "drc": {
            "schematic": {"checked": False, "reason": "no editor"},
            "pcb": {"checked": False, "reason": "no editor"},
            "ruleset": {"checked": False, "reason": "no editor"},
        },
        "selectionScope": {"decisions": []},
        "needs_datasheet": [],
        "warning_triage": [],
    }
    if unproven is not None:
        report["source"]["unprovenNets"] = unproven
    return report


def _unproven(nets, reasons=None, *, pages=None):
    """The CLI's source.unprovenNets shape with synthetic names only."""
    reasons = dict(reasons or {})
    pages = dict(pages or {})
    return {
        "count": len(nets),
        "nets": list(nets),
        "pages": {name: list(pages.get(name, [])) for name in nets},
        "reasons": reasons,
        "rulesRefused": ["decap-required-caps", "conn-nc-and-must-connect"],
        "note": "合成未证明网说明，分桶披露不得改写。",
    }


def _mixed_unproven():
    nets = [
        "GND_DUP_A",
        "GND_DUP_B",
        "SENSE_X",
        "NRST",
        "BOOT0",
        "MECH_NET",
        "LEGACY_WELD",
        "OLD_WELD",
    ]
    reasons = {
        "GND_DUP_A": TRUNCATED_BY_DESIGNATOR,
        "GND_DUP_B": TRUNCATED_BY_DESIGNATOR,
        "SENSE_X": TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
        "NRST": TRUNCATED_BY_BLOCK_PORT,
        "BOOT0": TRUNCATED_BY_BLOCK_PORT,
        "MECH_NET": TRUNCATED_BY_BLOCK_PORT,
        "LEGACY_WELD": WELDED_BY_NAME,
        # OLD_WELD deliberately has no recorded reason: the model default
        # welded-by-name applies, so it belongs to `other`, never to a
        # truncation bucket.
    }
    pages = {"GND_DUP_A": ["p1", "p1"], "SENSE_X": ["p1", "p2"]}
    return _unproven(nets, reasons, pages=pages)


def _expected_mixed_summary():
    return {
        "version": 1,
        "totalUnproven": 8,
        "truncatedTotal": 6,
        "truncatedByReason": {
            TRUNCATED_BY_DESIGNATOR: 2,
            TRUNCATED_BY_CROSS_PAGE_DESIGNATOR: 1,
            TRUNCATED_BY_BLOCK_PORT: 3,
        },
        "other": 2,
        "unclassified": 0,
    }


def test_buckets_count_multi_reason_and_conserve_total_without_mutating_source():
    report = _report(_mixed_unproven())
    expected = _expected_mixed_summary()
    assert set(expected["truncatedByReason"]) == set(TRUNCATED_REASON_KEYS)

    summary = unproven_truncation_summary(report)
    assert summary == expected
    assert sum(summary["truncatedByReason"].values()) == summary["truncatedTotal"] == 6
    assert (
        summary["truncatedTotal"] + summary["other"] + summary["unclassified"]
        == summary["totalUnproven"]
        == len(report["source"]["unprovenNets"]["nets"])
    )
    # Pure read: the summary is a fresh object and the report is untouched.
    assert summary is not expected
    summary["truncatedByReason"][TRUNCATED_BY_DESIGNATOR] = 999
    assert unproven_truncation_summary(report) == expected


def test_front_page_carries_additive_buckets_and_markdown_discloses_each_reason():
    report = _report(_mixed_unproven())
    source_before = copy.deepcopy(report["source"])
    summary_before = copy.deepcopy(report["summary"])
    completion_before = copy.deepcopy(report["completion"])
    conclusion_before = copy.deepcopy(report["conclusion"])
    expected = _expected_mixed_summary()

    front = reviewfront.front_page(report, report["drc"])
    assert front["unprovenTruncation"] == expected
    assert set(front) == {
        "risks", "groupCount", "gaps", "safety", "safetyScope", "selections",
        "unprovenTruncation",
    }

    section = board_report_section(report)
    assert section["frontPage"]["unprovenTruncation"] == expected
    assert section["verdict"]["line"] == board_report_section(_report())["verdict"]["line"]

    board_md = render_board_report(report)
    report_md = render_report_markdown(report)
    for markdown in (board_md, report_md):
        assert "**未证明网的截断披露**" in markdown
        assert "共 8 个未证明网名，其中截断 6 个" in markdown
        assert "位号重复截断 2 个" in markdown
        assert "跨页重复位号截断 1 个" in markdown
        assert "CBB 块端口截断 3 个" in markdown
        assert "其余未标注截断原因 2 个" in markdown
        assert "披露≠逐脚连通已证" in markdown
        assert "board_report.frontPage.unprovenTruncation" in markdown
        assert markdown.index("**未证明网的截断披露**") < markdown.index("### 整板阅读顺序")

    # The original payload and every conclusion-bearing section stay verbatim.
    assert report["source"] == source_before
    assert report["summary"] == summary_before
    assert report["completion"] == completion_before
    assert report["conclusion"] == conclusion_before
    assert report["source"]["unprovenNets"]["count"] == 8
    assert report["source"]["unprovenNets"]["reasons"] == _mixed_unproven()["reasons"]


def test_unknown_reason_codes_fall_back_to_unclassified_and_are_still_disclosed():
    unproven = _unproven(
        ["N_KNOWN", "N_FUTURE", "N_WELD", "N_NO_REASON"],
        {
            "N_KNOWN": TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
            "N_FUTURE": "truncated-by-future-mechanism",
            "N_WELD": WELDED_BY_NAME,
        },
    )
    report = _report(unproven)
    summary = unproven_truncation_summary(report)
    assert summary == {
        "version": 1,
        "totalUnproven": 4,
        "truncatedTotal": 1,
        "truncatedByReason": {
            TRUNCATED_BY_DESIGNATOR: 0,
            TRUNCATED_BY_CROSS_PAGE_DESIGNATOR: 1,
            TRUNCATED_BY_BLOCK_PORT: 0,
        },
        "other": 2,
        "unclassified": 1,
    }
    assert sum(summary["truncatedByReason"].values()) == summary["truncatedTotal"]
    assert (
        summary["truncatedTotal"] + summary["other"] + summary["unclassified"]
        == summary["totalUnproven"]
    )
    markdown = render_board_report(report)
    assert "跨页重复位号截断 1 个" in markdown
    assert "未知原因代码 1 个" in markdown
    assert "其余未标注截断原因 2 个" in markdown
    assert "披露≠逐脚连通已证" in markdown

    # An unknown-only report is not silently dropped: recognised truncation is
    # zero, but the unknown code is surfaced in its own fallback bucket.
    only_unknown = _report(
        _unproven(["N_FUTURE"], {"N_FUTURE": "brand-new-reason-code"})
    )
    unknown_summary = unproven_truncation_summary(only_unknown)
    assert unknown_summary == {
        "version": 1,
        "totalUnproven": 1,
        "truncatedTotal": 0,
        "truncatedByReason": {
            TRUNCATED_BY_DESIGNATOR: 0,
            TRUNCATED_BY_CROSS_PAGE_DESIGNATOR: 0,
            TRUNCATED_BY_BLOCK_PORT: 0,
        },
        "other": 0,
        "unclassified": 1,
    }
    unknown_md = render_board_report(only_unknown)
    assert "**未证明网的截断披露**" in unknown_md
    assert "共 1 个未证明网名，其中截断 0 个（无已识别的截断原因）" in unknown_md
    assert "未知原因代码 1 个" in unknown_md


@pytest.mark.parametrize(
    "unproven",
    [
        None,
        {"count": 0, "nets": [], "pages": {}, "reasons": {}, "rulesRefused": [], "note": ""},
        _unproven(["GND", "VCC"], {"GND": WELDED_BY_NAME, "VCC": WELDED_BY_NAME}),
        _unproven(["GND", "VCC"], {"GND": WELDED_BY_NAME}),
    ],
    ids=["no-section", "empty-section", "all-welded", "welded-plus-absent-reason"],
)
def test_empty_or_all_welded_unproven_omits_section_and_changes_no_markdown(unproven):
    report = _report(unproven)
    baseline = _report(None)
    assert unproven_truncation_summary(report) is None
    front = reviewfront.front_page(report, report["drc"])
    assert "unprovenTruncation" not in front
    assert set(front) == {
        "risks", "groupCount", "gaps", "safety", "safetyScope", "selections",
    }
    assert front == reviewfront.front_page(baseline, baseline["drc"])
    assert "unprovenTruncation" not in board_report_section(report)["frontPage"]
    assert "未证明网的截断披露" not in render_board_report(report)
    assert "未证明网的截断披露" not in render_report_markdown(report)
    assert render_board_report(report) == render_board_report(baseline)
    assert render_report_markdown(report) == render_report_markdown(baseline)


def test_disclosure_does_not_change_verdict_conclusion_or_other_sections():
    report = _report(_mixed_unproven(), verdict="complete-with-open-items")
    baseline = _report(None, verdict="complete-with-open-items")
    snapshot = copy.deepcopy(report)

    front = reviewfront.front_page(report, report["drc"])
    assert front["unprovenTruncation"] == _expected_mixed_summary()
    assert report == snapshot  # front_page itself is a pure read

    section = board_report_section(copy.deepcopy(report))
    base_section = board_report_section(copy.deepcopy(baseline))
    for key in (
        "verdict", "totals", "drc", "boards", "unassigned", "order",
        "weights", "note", "readingOrder", "questions",
    ):
        assert section[key] == base_section[key], key
    section_front = copy.deepcopy(section["frontPage"])
    assert section_front.pop("unprovenTruncation") == _expected_mixed_summary()
    assert section_front == base_section["frontPage"]

    board_md = render_board_report(report)
    baseline_md = render_board_report(baseline)
    assert "未证明网的截断披露" in board_md
    assert "未证明网的截断披露" not in baseline_md
    for line in baseline_md.splitlines():
        if line.startswith("### 整工程能不能投板"):
            assert line in board_md.splitlines()
    assert report["summary"] == snapshot["summary"]
    assert report["completion"] == snapshot["completion"]
    assert report["conclusion"] == snapshot["conclusion"]
    assert report["source"] == snapshot["source"]
    assert "unprovenNets" not in baseline["source"]
    assert "unprovenTruncation" not in baseline


# ---------------------------------------------------------------------------
# boardEndpoints: schema mirrors the real producer and stays optional
# ---------------------------------------------------------------------------


def _pad(pad_id, *, component=None, component_id=None, pin_number=None, net=None, **extra):
    return PadGeometry(
        id=pad_id,
        component=component,
        component_id=component_id,
        pin_number=pin_number,
        net=net,
        footprint_layer_id=1,
        x=0.0,
        y=0.0,
        local_x=0.0,
        local_y=0.0,
        width=30.0,
        height=30.0,
        shape="RECT",
        angle=0.0,
        **extra,
    )


def _synthetic_board():
    return BoardGeometry(
        source="synthetic",
        name="SYNTH",
        components=[ComponentPlacement(id="c-R1", designator="R1", layer_id=1)],
        pads=[
            _pad("p-r1-1", component="R1", component_id="c-R1", pin_number="1", net="VCC"),
            _pad("p-r1-2", component="R1", component_id="c-R1", pin_number="2", net="GND"),
            _pad(
                "p-mech-only",
                net="MECH_ONLY",
                hole_type="ROUND",
                hole_width=40.0,
                hole_height=40.0,
                hole_diameter=40.0,
                plated=False,
                effective_layer_ids=[],
            ),
            _pad(
                "p-plated-vcc",
                net="VCC",
                hole_type="ROUND",
                hole_width=40.0,
                hole_height=40.0,
                hole_diameter=40.0,
                plated=True,
                effective_layer_ids=[1, 2],
            ),
            _pad("p-free", net=None),
        ],
    )


def _real_endpoint_summary():
    return pcbreview._offline_board_endpoints_summary(_synthetic_board())


def _enriched_report():
    report = copy.deepcopy(OLD_REPORT)
    report["pcb_review"] = {
        "boards": [
            {
                "title": "PCB1",
                "boardUuid": "u1",
                "components": 1,
                "boardEndpoints": copy.deepcopy(_real_endpoint_summary()),
            }
        ]
    }
    report["board_report"]["frontPage"] = {
        "unprovenTruncation": unproven_truncation_summary(_report(_mixed_unproven()))
    }
    return report


def test_schema_matches_real_producer_output_and_accepts_old_or_absent_sections():
    summary = _real_endpoint_summary()
    defs = SCHEMA["$defs"]
    assert set(summary) == set(defs["boardEndpoints"]["required"])
    assert set(summary["counts"]) == set(defs["boardEndpointCounts"]["required"])
    assert summary["endpoints"], "the synthetic board must produce endpoints"
    for endpoint in summary["endpoints"]:
        assert set(endpoint) == set(defs["boardEndpoint"]["required"])
        assert endpoint["owner_kind"] in (
            defs["boardEndpoint"]["properties"]["owner_kind"]["enum"]
        )
    for row in summary["byNet"]:
        assert set(row) == set(defs["boardEndpointNet"]["required"])
        assert row["statusText"] in defs["boardEndpointNet"]["properties"]["statusText"]["enum"]
    assert summary["version"] == 1
    assert summary["totalEndpoints"] == 3
    assert summary["counts"]["platedHoleEndpointCount"] == 1
    assert summary["counts"]["bareMechanicalHoleCount"] == 1
    assert summary["counts"]["noNetEndpointCount"] == 1
    assert any(row["requiresExternalCircuitEvidence"] is True for row in summary["byNet"])

    # The real producer output is accepted under pcb_review.boards[].boardEndpoints.
    errors = validate(_enriched_report(), SCHEMA)
    assert errors == []

    # An old report with no pcb_review section, no boardEndpoints and no
    # frontPage/unprovenTruncation still passes: nothing new is required.
    assert "boardEndpoints" not in SCHEMA["required"]
    assert "unprovenTruncation" not in SCHEMA["required"]
    assert validate(copy.deepcopy(OLD_REPORT), SCHEMA) == []
    with_pcb_but_no_endpoints = copy.deepcopy(OLD_REPORT)
    with_pcb_but_no_endpoints["pcb_review"] = {"boards": [{"title": "PCB1", "components": 1}]}
    assert validate(with_pcb_but_no_endpoints, SCHEMA) == []
    with_front_but_no_truncation = copy.deepcopy(OLD_REPORT)
    with_front_but_no_truncation["board_report"]["frontPage"] = {"risks": []}
    assert validate(with_front_but_no_truncation, SCHEMA) == []


def test_schema_buckets_match_producer_keys_and_accept_real_summary():
    defs = SCHEMA["$defs"]
    summary = unproven_truncation_summary(_report(_mixed_unproven()))
    assert set(summary) == set(defs["unprovenTruncation"]["required"])
    buckets = defs["unprovenTruncation"]["properties"]["truncatedByReason"]
    assert set(summary["truncatedByReason"]) == set(buckets["required"])
    assert set(summary["truncatedByReason"]) == set(TRUNCATED_REASON_KEYS)
    assert validate(_enriched_report(), SCHEMA) == []


def _set(path, value):
    def mutate(report):
        target = report
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return mutate


def _pop(path):
    def mutate(report):
        target = report
        for key in path[:-1]:
            target = target[key]
        target.pop(path[-1])
    return mutate


@pytest.mark.parametrize(
    ("mutate", "needle"),
    [
        (_set(("pcb_review", "boards", 0, "boardEndpoints"), "not-an-object"), "boardEndpoints"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints"), []), "boardEndpoints"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "totalEndpoints"), "3"), "totalEndpoints"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "version"), 2), "boardEndpoints.version"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "endpoints", 0, "plated"), "yes"), "plated"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "endpoints", 0, "owner_kind"), "mounting_hole"), "owner_kind"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "endpoints", 0, "effective_layer_ids"), "L1"), "effective_layer_ids"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "byNet", 0, "statusText"), "connected"), "statusText"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "byNet", 0, "requiresExternalCircuitEvidence"), "yes"), "requiresExternalCircuitEvidence"),
        (_set(("pcb_review", "boards", 0, "boardEndpoints", "counts", "noNetEndpointCount"), "0"), "noNetEndpointCount"),
        (_pop(("pcb_review", "boards", 0, "boardEndpoints", "counts", "unknownPlatedCount")), "unknownPlatedCount"),
        (_set(("board_report", "frontPage", "unprovenTruncation"), "truncated"), "unprovenTruncation"),
        (_set(("board_report", "frontPage", "unprovenTruncation", "version"), 2), "unprovenTruncation.version"),
        (_set(("board_report", "frontPage", "unprovenTruncation", "truncatedTotal"), "6"), "unprovenTruncation.truncatedTotal"),
        (_pop(("board_report", "frontPage", "unprovenTruncation", "totalUnproven")), "totalUnproven"),
        (_pop(("board_report", "frontPage", "unprovenTruncation", "truncatedByReason", TRUNCATED_BY_DESIGNATOR)), TRUNCATED_BY_DESIGNATOR),
        (_set(("board_report", "frontPage", "unprovenTruncation", "truncatedByReason", TRUNCATED_BY_BLOCK_PORT), "3"), TRUNCATED_BY_BLOCK_PORT),
        (_set(("board_report", "frontPage", "unprovenTruncation", "truncatedByReason", "truncated-by-other"), 1), "truncated-by-other"),
        (_set(("board_report", "frontPage", "unprovenTruncation", "unclassified"), -1), "unclassified"),
        (_set(("board_report", "frontPage", "unprovenTruncation", "other"), True), "unprovenTruncation.other"),
    ],
    ids=[
        "endpoint-section-string",
        "endpoint-section-array",
        "total-endpoints-string",
        "endpoint-version-wrong",
        "endpoint-plated-string",
        "endpoint-owner-enum",
        "endpoint-layers-string",
        "bynet-status-enum",
        "bynet-requires-string",
        "counts-string",
        "counts-missing",
        "truncation-string",
        "truncation-version-wrong",
        "truncated-total-string",
        "truncation-missing-total",
        "reason-bucket-missing",
        "reason-bucket-string",
        "reason-bucket-extra",
        "unclassified-negative",
        "other-boolean",
    ],
)
def test_schema_rejects_wrong_types_enums_missing_keys_and_negative_counts(mutate, needle):
    report = _enriched_report()
    assert validate(report, SCHEMA) == []
    mutate(report)
    errors = validate(report, SCHEMA)
    assert errors, f"mutated enrichment must fail schema validation ({needle})"
    assert any(needle in error for error in errors), errors
