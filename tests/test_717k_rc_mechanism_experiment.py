"""717K-K1: frozen R/C inputs and independent evidence rulers (no production edits)."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "rc_replay"
REPLAY_PATH = FIXTURE_DIR / "k1_replay.py"
REVIEW_PATH = FIXTURE_DIR / "k1-review.json"

# ---------------------------------------------------------------------------
# 717K frozen provenance helpers (used only by the live-vs-frozen tests).
# The 717H/717I/717K hashes in the frozen JSON were taken from Windows CRLF
# working trees, while the git blobs are LF.  Pin the historical blob commit
# 5210975 (whose drawcompiler blob is identical to ee633d6's) and rebuild the
# CRLF checkout bytes explicitly.  Later legal compiler evolution must not
# make these historical provenance checks red.
# ---------------------------------------------------------------------------
HISTORICAL_717K_COMMIT = "52109753d194c40fa2458586458b8ec4e862b656"
HISTORICAL_717I_DRAWCOMPILER_SHA256 = "047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe"
HISTORICAL_717H_DRAWCOMPILER_SHA256 = "9148dd9b603429c2ef0d545ab9e04a0999ab418192354124d7f1c92579ac4bfd"
HISTORICAL_717K_READABILITY_SHA256 = "305e19316ed59cdfae64e400c8e0f5a2f086ec5d950b7109b4db3530b64c23dc"
HISTORICAL_717K_SVGPREVIEW_SHA256 = "036bdf73b16ed7ae01e84fc5b71f988dc8dae6979720c63a3164e7de1081d23c"


def _historical_git_blob(relative_path, commit=HISTORICAL_717K_COMMIT):
    import subprocess

    proc = subprocess.run(
        ["git", "show", f"{commit}:{relative_path}"],
        cwd=ROOT,
        capture_output=True,
    )
    assert proc.returncode == 0, (commit, relative_path, proc.stderr[:200])
    assert proc.stdout, (commit, relative_path)
    return proc.stdout


def _historical_checkout_bytes(relative_path, commit=HISTORICAL_717K_COMMIT):
    blob = _historical_git_blob(relative_path, commit)
    assert b"\r\n" not in blob, relative_path  # git blobs store LF
    return blob.replace(b"\n", b"\r\n")


def _assert_historical_source_sha256(relative_path, expected):
    source = _historical_checkout_bytes(relative_path)
    assert hashlib.sha256(source).hexdigest() == expected
    # Built-in negative control: one flipped byte cannot keep the pin.
    flipped = bytearray(source)
    flipped[len(flipped) // 2] ^= 1
    assert hashlib.sha256(bytes(flipped)).hexdigest() != expected
    return source


def _assert_frozen_fixture_blob(relative_path):
    # tests/fixtures/rc_replay/** is marked -text; the worktree bytes must be
    # exactly the historical commit's blob or local tampering is detected.
    assert (ROOT / relative_path).read_bytes() == _historical_git_blob(relative_path)


def _assert_hex64(value):
    assert isinstance(value, str) and len(value) == 64
    assert all(ch in "0123456789abcdef" for ch in value)


def _assert_k5_p44_snapshot_invariants(candidate):
    p1, p2, p3, p4 = candidate["P1"], candidate["P2"], candidate["P3"], candidate["P4"]
    counts = p1["counts"]
    assert counts["parts"] > 0 and counts["segments"] > 0
    assert counts["labels"] > 0 and counts["powerSymbols"] > 0
    assert sum(counts["flagsByNet"].values()) == counts["powerSymbols"]
    assert sum(counts["labelsByNet"].values()) == counts["labels"]
    assert len(p1["hostDistances"]) == 4
    for entry in p2["byNet"].values():
        assert entry["flagCount"] == len(entry["flags"])
        if entry["flags"]:
            assert entry["sameShape"] is (entry["distinctShapeCount"] == 1)
            assert p2["sameShapeByNet"][entry["net"]] == entry["sameShape"]
        else:
            assert entry["sameShape"] is None
    assert sum(entry["segmentCount"] for entry in p3["byNet"].values()) == len(
        p3["segments"]
    )
    assert p3["globalMaxExcessSegment"]["excess"] == max(
        entry["excess"] for entry in p3["segments"]
    )
    assert p3["globalMaxPathSegment"]["path"] == max(
        entry["path"] for entry in p3["segments"]
    )
    origins = p4["origins"]
    xs = [item[0] for item in origins]
    ys = [item[1] for item in origins]
    assert p4["originCount"] == p4["planPartCount"] == len(origins)
    assert p4["extraOriginCount"] == 0
    assert p4["minX"] == min(xs) and p4["maxX"] == max(xs)
    assert p4["minY"] == min(ys) and p4["maxY"] == max(ys)
    assert p4["span"] == [round(max(xs) - min(xs), 6), round(max(ys) - min(ys), 6)]


_spec = importlib.util.spec_from_file_location("boardwise_717k_k1_replay", REPLAY_PATH)
assert _spec is not None and _spec.loader is not None
k1 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = k1
_spec.loader.exec_module(k1)

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec

REQUIRED_COLLISION_KINDS = (
    "placed-body",
    "pin-channel",
    "flag-glyph",
    "flag-name",
    "label",
    "layout-text",
)


@pytest.fixture(scope="module")
def book():
    return k1.load_profiles()


@pytest.fixture(scope="module")
def runs(book):
    return {arm: k1.run_arm(arm, book) for arm in k1.ARMS}


@pytest.fixture(scope="module")
def t3_compiled(book):
    loaded, result = k1.compile_arm("t3", book)
    return loaded, result


def test_inputs_are_raw_on_disk_and_file_and_normalized_digests_are_separate():
    manifest = k1.load_manifest()
    rows = manifest["files"]
    assert len(rows) == 9
    assert {row["path"] for row in rows} == {
        "out.circuit.json",
        "ascii.circuit.json",
        "cjk.circuit.json",
        "t0.presentation.json",
        "t1.presentation.json",
        "t2a.presentation.json",
        "t2b.presentation.json",
        "t3.presentation.json",
        "profiles.json",
    }
    for row in rows:
        path = k1.INPUTS / row["path"]
        raw_bytes = path.read_bytes()
        assert hashlib.sha256(raw_bytes).hexdigest() == row["fileSha256"]
        if row["role"] == "profiles":
            assert row["normalizedSpecSha256"] is None
            continue
        raw = json.loads(raw_bytes.decode("utf-8"))
        parsed = (
            CircuitSpec.from_dict(raw)
            if row["role"].startswith("circuit-")
            else PresentationSpec.from_dict(raw)
        )
        assert row["normalizedSpecSha256"] == parsed.sha256()
        assert row["fileSha256"] != row["normalizedSpecSha256"]
    manifest_on_disk = json.loads(k1.MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest_on_disk == manifest


def test_frozen_inputs_have_only_the_planned_comparison_differences():
    presentations = {
        arm: k1.load_arm(arm)["presentation_raw"]
        for arm in k1.ARMS
    }
    circuits = {
        arm: k1.load_arm(arm)["circuit_raw"]
        for arm in k1.ARMS
    }

    reserve_only = copy.deepcopy(presentations["t0"])
    assert reserve_only["labelPolicy"]["stubLaneReserve"] is False
    reserve_only["labelPolicy"]["stubLaneReserve"] = True
    assert reserve_only == presentations["t1"]

    local_only = copy.deepcopy(presentations["t0"])
    local_only["localLabelObligations"] = copy.deepcopy(
        presentations["t3"]["localLabelObligations"]
    )
    assert local_only == presentations["t3"]
    assert "localLabelObligations" not in presentations["t0"]

    ascii_as_cjk = json.dumps(
        presentations["t2a"], ensure_ascii=False, sort_keys=True
    ).replace("iiiiii", "隔离反馈节点")
    assert json.loads(ascii_as_cjk) == presentations["t2b"]
    ascii_circuit_as_cjk = json.dumps(
        circuits["t2a"], ensure_ascii=False, sort_keys=True
    ).replace("iiiiii", "隔离反馈节点")
    assert json.loads(ascii_circuit_as_cjk) == circuits["t2b"]
    assert len("iiiiii") == len("隔离反馈节点") == 6

    for arm in ("t0", "t1", "t3"):
        assert k1.load_arm(arm)["circuit_file_sha256"] == k1.load_arm("t0")["circuit_file_sha256"]
    for arm in ("t0", "t1", "t2a", "t2b", "t3"):
        spec = k1.load_arm(arm)["presentation"]
        assert spec.grammar_ref == "mixed-island"
        assert spec.text_placement == "native-attr"
        assert any(module.core == "J1" for module in spec.modules)
        assert "OUT" not in {net for net in (spec.port_roles or {})}


def test_five_arms_compile_to_candidates_with_empty_saved_evidence(runs):
    assert set(runs) == {"t0", "t1", "t2a", "t2b", "t3"}
    for arm, row in runs.items():
        assert row["compileOk"] is True, arm
        assert row["candidateCount"] >= 1, arm
        assert len(row["candidates"]) == row["candidateCount"]
        loaded = k1.load_arm(arm)
        parsed_circuit = CircuitSpec.from_dict(json.loads(
            loaded["circuit_path"].read_text(encoding="utf-8")
        ))
        parsed_presentation = PresentationSpec.from_dict(json.loads(
            loaded["presentation_path"].read_text(encoding="utf-8")
        ))
        for candidate in row["candidates"]:
            assert candidate["source"]["matchesParsedInputFiles"] is True
            assert candidate["source"]["circuitSha256"] == parsed_circuit.sha256()
            assert (
                candidate["source"]["presentationSha256"]
                == parsed_presentation.sha256()
            )
            assert candidate["saved"]["hard"] == []
            assert candidate["saved"]["grammar"] == []


def test_independent_readability_check_with_injected_grammar_is_empty(runs):
    for arm, row in runs.items():
        for candidate in row["candidates"]:
            independent = candidate["independent"]
            assert independent["ok"] is True, arm
            assert independent["hard"] == [], arm
            assert independent["grammar"] == [], arm


def test_independent_derived_netlist_audit_covers_all_eleven_declared_pins(runs):
    for arm, row in runs.items():
        out_net = row["outNet"]
        expected_counts = {"VIN": 3, out_net: 3, "GND": 4, "HOST_OUT": 1}
        for candidate in row["candidates"]:
            audit = candidate["pinAudit"]
            assert audit["ok"] is True, (arm, audit["failures"])
            assert audit["declaredPinCount"] == 11
            assert audit["derivedPinCount"] == 11
            assert audit["missing"] == []
            assert audit["extra"] == []
            assert audit["unwired"] == []
            assert audit["failures"] == []
            assert {
                net: info["declared"] for net, info in audit["counts"].items()
            } == expected_counts
            assert {
                net: info["landedCorrectly"]
                for net, info in audit["counts"].items()
            } == expected_counts
            assert len(audit["perPin"]) == 11
            assert all(pin["ok"] for pin in audit["perPin"])
            assert {
                pin["pin"] for pin in audit["perPin"]
            } == {
                "R1.1", "R1.2", "R2.1", "R2.2",
                "C1.1", "C1.2", "C2.1", "C2.2",
                "J1.1", "J1.2", "J1.3",
            }


def test_netlist_negative_controls_reject_through_the_same_audit_helper(
    book, t3_compiled,
):
    loaded, result = t3_compiled
    assert result.candidates

    # 1) Delete one named OUT carrier from the compiled T3 plan; keep every
    # other byte and the source circuit.  The production-derived partition of
    # that pin must lose its OUT peers.
    carrier_plan = result.candidates[0]
    mutated_plan, removed = k1.delete_one_out_label(carrier_plan, "OUT")
    carrier_report = k1.audit_netlist(mutated_plan, loaded["circuit"], book)
    assert carrier_report["ok"] is False
    carrier_failures = carrier_report["failures"]
    assert any(
        failure["kind"] == "group-mismatch"
        and failure["pin"].startswith(removed["partId"] + ".")
        for failure in carrier_failures
    ), (removed, carrier_failures)
    assert carrier_report["missing"] == [] and carrier_report["extra"] == []

    # 2) Wrongly merge C2.2 into OUT in the source; the untouched production
    # plan still has C2.2 on GND, so the old expectation must reject it.
    merged = k1.move_pin_between_nets(
        loaded["circuit"], "C2.2", "GND", "OUT"
    )
    merged_report = k1.audit_netlist(carrier_plan, merged, book)
    assert merged_report["ok"] is False
    merged_kinds = {failure["kind"] for failure in merged_report["failures"]}
    assert {"group-mismatch", "name-mismatch"} <= merged_kinds
    failed_pins = {
        failure.get("pin") for failure in merged_report["failures"]
    }
    assert {"C2.2", "R1.2", "R2.1", "C1.1"} <= failed_pins

    # 3) Swap R1.2 and J1.2 between OUT and HOST_OUT.  All four per-net counts
    # stay 3/3/4/1, so only the pin-to-partition/name expectation can reject.
    swapped = k1.swap_pins_between_nets(
        loaded["circuit"], "R1.2", "OUT", "J1.2", "HOST_OUT"
    )
    swapped_report = k1.audit_netlist(carrier_plan, swapped, book)
    assert swapped_report["ok"] is False
    assert {
        net: info["declared"] for net, info in swapped_report["counts"].items()
    } == {"VIN": 3, "OUT": 3, "GND": 4, "HOST_OUT": 1}
    swapped_failures = [
        failure for failure in swapped_report["failures"]
        if failure["kind"] == "group-mismatch"
    ]
    assert {"R1.2", "J1.2"} <= {failure["pin"] for failure in swapped_failures}


def test_collision_ledger_has_nonzero_coverage_for_required_object_kinds(runs):
    for arm, row in runs.items():
        for candidate in row["candidates"]:
            ledger = candidate["collisionLedger"]
            coverage = ledger["coverage"]
            object_count = coverage["objectCount"]
            assert object_count > 0, arm
            assert coverage["pairCount"] == object_count * (object_count - 1) // 2
            assert coverage["pairCount"] > 0, arm
            assert len(ledger["objects"]) == object_count
            assert coverage["requiredKinds"] == {
                kind: coverage["byKind"].get(kind, 0)
                for kind in REQUIRED_COLLISION_KINDS
            }
            for kind in REQUIRED_COLLISION_KINDS:
                assert coverage["byKind"].get(kind, 0) > 0, (arm, kind)
            counted: dict[str, int] = {}
            for obj in ledger["objects"]:
                assert {"id", "kind", "bbox"} <= set(obj)
                assert len(obj["bbox"]) == 4
                x0, y0, x1, y1 = obj["bbox"]
                assert x0 <= x1 and y0 <= y1
                counted[obj["kind"]] = counted.get(obj["kind"], 0) + 1
            assert counted == coverage["byKind"]
            assert ledger["collisionPairs"] == [], (
                arm, candidate["index"], ledger["collisionPairs"]
            )
            assert ledger["limitations"]
            assert any(
                "calibrated" in item for item in ledger["limitations"]
            )


def test_manual_overlap_is_caught_by_the_same_collision_account(book, t3_compiled):
    _loaded, result = t3_compiled
    plan = result.candidates[0]
    base = k1.collision_ledger(plan, book)
    assert base["coverage"]["objectCount"] > 0
    assert base["collisionPairs"] == []
    target = next(
        obj for obj in base["objects"]
        if obj["kind"] in {"label", "flag-glyph", "layout-text"}
    )
    injected = [{
        "id": "manual-overlap-control",
        "kind": "manual-test-box",
        "bbox": list(target["bbox"]),
        "text": "manual overlap negative control",
    }]
    caught = k1.collision_ledger(plan, book, injected=injected)
    assert caught["coverage"]["objectCount"] == base["coverage"]["objectCount"] + 1
    assert caught["collisionPairs"]
    assert any(
        "manual-overlap-control" in {pair["a"], pair["b"]}
        and target["id"] in {pair["a"], pair["b"]}
        for pair in caught["collisionPairs"]
    )


def test_k1_review_file_records_the_same_fresh_arms(runs):
    review = json.loads(REVIEW_PATH.read_text(encoding="utf-8"))
    assert review["schema"] == "boardwise.717k-k1-review/1"
    assert review["recordedBaselineHead"] == k1.BASELINE_HEAD
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    assert (
        review["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k1-review.json")
    _assert_hex64(hashlib.sha256(k1.DRAWCOMPILER_PATH.read_bytes()).hexdigest())
    assert set(review["arms"]) == set(runs)
    for arm, fresh in runs.items():
        saved = review["arms"][arm]
        assert saved["compileOk"] is True and fresh["compileOk"] is True
        assert saved["candidateCount"] == len(saved["candidates"]) >= 1
        assert fresh["candidateCount"] == len(fresh["candidates"]) >= 1
        for saved_candidate in saved["candidates"]:
            _assert_hex64(saved_candidate["geometrySha256"])
            assert saved_candidate["saved"] == {"hard": [], "grammar": []}
            assert saved_candidate["pinAudit"]["ok"] is True
            assert saved_candidate["collisionLedger"]["collisionPairs"] == []
        saved_candidate = saved["candidates"][0]
        fresh_candidate = fresh["candidates"][0]
        assert saved_candidate["source"] == fresh_candidate["source"]
        assert saved_candidate["saved"] == fresh_candidate["saved"]
        assert fresh_candidate["pinAudit"]["ok"] is True
        assert fresh_candidate["collisionLedger"]["collisionPairs"] == []
        _assert_hex64(fresh_candidate["geometrySha256"])
    # Fresh replay determinism: a second compile of one arm must agree.
    again = k1.run_arm("t0", k1.load_profiles())
    assert (
        again["candidates"][0]["geometrySha256"]
        == runs["t0"]["candidates"][0]["geometrySha256"]
    )


# ---------------------------------------------------------------------------
# 717K-K2 (appended): reservation causality and audit via a narrow in-process
# spy.  K1 assertions above are unchanged.  No production file is edited.
# ---------------------------------------------------------------------------
K2_REPLAY_PATH = FIXTURE_DIR / "k2_replay.py"
K2_REVIEW_PATH = FIXTURE_DIR / "k2-review.json"

_k2_spec = importlib.util.spec_from_file_location(
    "boardwise_717k_k2_replay", K2_REPLAY_PATH
)
assert _k2_spec is not None and _k2_spec.loader is not None
k2 = importlib.util.module_from_spec(_k2_spec)
sys.modules[_k2_spec.name] = k2
_k2_spec.loader.exec_module(k2)

_K2_TRUE_CHECKS = (
    "reservationMatchesFinalAnchorAndDirection",
    "previewAnchorMatchesFinal",
    "stubLaneReserveReadTrue",
    "reservationSuccess",
    "anchorMatchesReservationPoint",
    "reservationDirectionMatchesLabelBox",
    "productionLabelStubLaneMatchesBox",
    "reservationCellsOwnedByTarget",
    "deliveryPreferredStartsAtAnchor",
    "deliveryPreferredDirectionMatchesLabelBox",
    "deliveryPreferredCellsSubsetOfReservationCells",
    "deliveryCellsUnownedByOtherNets",
    "noForeignPlanSegmentOnReservation",
)


@pytest.fixture(scope="module")
def k2_collected():
    # Fresh process-local spy compile on every pytest run; never a cached
    # state from another module import or earlier mutation.
    return k2.collect_all()


def _k2_build(row, build_id):
    return next(build for build in row["builds"] if build["buildId"] == build_id)


def test_k2_spies_bind_every_accepted_candidate_to_its_own_build(k2_collected):
    for arm in ("t0", "t1"):
        row = k2_collected["arms"][arm]
        assert row["inputStubLaneReserve"] is (arm == "t1")
        assert row["compileOk"] is True
        assert row["candidateCount"] >= 1
        assert len(row["candidates"]) == row["candidateCount"]
        accepted: set[int] = set()
        for candidate in row["candidates"]:
            build = candidate["build"]
            assert build is not None
            assert build["binding"] == "plan-object-identity"
            assert build["bindingCount"] >= 1
            assert build["invocationIds"]
            host = candidate["hostOut"]
            assert host["buildId"] == build["buildId"]
            assert host["variant"] == build["variant"]
            assert host["labelCount"] == 1
            assert candidate["saved"]["hard"] == []
            assert candidate["saved"]["grammar"] == []
            audit = candidate["pinAudit"]
            assert audit["ok"] is True
            assert audit["declaredPinCount"] == 11
            assert audit["derivedPinCount"] == 11
            assert audit["missing"] == []
            assert audit["extra"] == []
            assert audit["unwired"] == []
            assert audit["failures"] == []
            accepted.add(build["buildId"])
        for build in row["builds"]:
            if build["planProduced"]:
                assert build["invocationIds"], (
                    "a produced plan lost its lead-reservation invocation",
                    arm,
                    build["variant"],
                )
                if build.get("acceptedCandidateIndex") is not None:
                    assert build["buildId"] in accepted
        assert all(
            item["variant"] and (item["reason"] or item["failure"])
            for item in row["rejected"]
        )


def test_k2_t1_stub_lane_reserve_is_read_true_and_pre_group_reserves_host_out(
    k2_collected,
):
    row = k2_collected["arms"]["t1"]
    assert row["inputStubLaneReserve"] is True
    for candidate in row["candidates"]:
        host = candidate["hostOut"]
        build = _k2_build(row, candidate["build"]["buildId"])
        assert build["stubLaneReserveReads"]
        assert all(build["stubLaneReserveReads"]) is True
        # Direct read of the actual local_first/passes locals at 29125+:
        # removing the single-foot union (29120-29124) empties this.
        assert host["localFirstLineTraceCaptured"] is True
        assert host["localFirstObservedContainsHostOut"] is True
        assert host["localFirstObserved"] == ["HOST_OUT"]
        assert build["preGroupReservedLabels"] == ["HOST_OUT"]
        reservation = host["reservation"]
        assert reservation is not None
        assert reservation["success"] is True
        assert reservation["inLeadInvocation"] is False
        order = host["order"]
        assert order["labelReservationPrecedesFlagOrHostBranch"] is True
        assert order["successfulReservationPrecedesFlagOrHostBranch"] is True
        assert all(
            item["phase"] not in (
                "flag_branch", "planned_seat_or_other", "seat_wire_flags",
            )
            for item in host["earlierNonLabelTakesBeforeLabel"]
        )


def test_k2_t1_final_label_matches_reservation_and_delivery_stub_contract(
    k2_collected,
):
    row = k2_collected["arms"]["t1"]
    for candidate in row["candidates"]:
        host = candidate["hostOut"]
        checks = host["checks"]
        reservation = host["reservation"]
        assert host["labelCount"] == 1
        assert reservation is not None
        for key in _K2_TRUE_CHECKS:
            assert checks.get(key) is True, (
                "delivery/reservation contract failed",
                candidate["index"],
                key,
                checks,
            )
        assert reservation["ownersAfter"]
        assert set(reservation["ownersAfter"].values()) == {"HOST_OUT"}
        assert reservation["ownersAllTargetAfter"] is True
        # The preview label was chosen before the final label seat and only
        # anchor+direction+carrier cells are required to agree.  A different
        # preview bbox is recorded, not hidden:
        assert checks["previewLabelRecorded"]["final"]["bbox"] == host["labels"][0]["bbox"]
        assert host["deliveryPreferredStub"]["side"] == [1.0, 0.0]
        assert host["layoutSegmentCount"] == 0


def test_k2_t0_control_reports_switch_false_and_honest_order(k2_collected):
    row = k2_collected["arms"]["t0"]
    assert row["inputStubLaneReserve"] is False
    for candidate in row["candidates"]:
        host = candidate["hostOut"]
        build = _k2_build(row, candidate["build"]["buildId"])
        assert build["stubLaneReserveReads"]
        assert not any(build["stubLaneReserveReads"])
        assert not (build["preGroupReservedLabels"] or [])
        assert host["localFirstLineTraceCaptured"] is True
        assert host["localFirstObservedContainsHostOut"] is False
        assert host["localFirstObserved"] == []
        reservation = host["reservation"]
        assert reservation is not None
        assert reservation["success"] is True
        assert reservation["inLeadInvocation"] is True
        # Control truth: in this frozen fixture T0's HOST_OUT label lane was
        # also promised before the first flag/host branch take.  The earlier
        # non-label take is the pre-existing service_return promise.
        assert host["order"]["labelReservationPrecedesFlagOrHostBranch"] is True
        assert host["order"]["successfulReservationPrecedesFlagOrHostBranch"] is True
        assert host["earlierNonLabelTakesBeforeLabel"]
        assert all(
            item["phase"] == "service_return"
            for item in host["earlierNonLabelTakesBeforeLabel"]
        )


def test_k2_local_first_isolation_probe_exercises_29120_to_29124(k2_collected):
    row = k2_collected["localFirstIsolation"]
    assert row["isolateLocalFirst"] is True
    assert row["inputStubLaneReserve"] is True
    assert row["compileOk"] is True
    assert row["candidates"]
    for candidate in row["candidates"]:
        host = candidate["hostOut"]
        build = _k2_build(row, candidate["build"]["buildId"])
        assert build["preGroupDisabledForIsolation"] is True
        assert host["preGroupReservedLabels"] is None
        assert build["stubLaneReserveReads"]
        assert all(build["stubLaneReserveReads"]) is True
        assert host["localFirstLineTraceCaptured"] is True
        assert host["localFirstObservedContainsHostOut"] is True
        assert host["localFirstObserved"] == ["HOST_OUT"]
        reservation = host["reservation"]
        assert reservation is not None
        assert reservation["success"] is True
        assert reservation["inLeadInvocation"] is True
        assert (
            host["order"]["successfulReservationPrecedesFlagOrHostBranch"]
            is True
        )
        for key in _K2_TRUE_CHECKS:
            assert host["checks"].get(key) is True, (
                "isolated local_first delivery/reservation contract failed",
                candidate["index"],
                key,
                host["checks"],
            )


def test_k2_review_file_records_same_fresh_trace_and_k1_evidence_unchanged(
    k2_collected,
):
    saved = json.loads(K2_REVIEW_PATH.read_text(encoding="utf-8"))
    assert saved["schema"] == k2.K2_SCHEMA
    assert saved["recordedBaselineHead"] == "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k2-review.json")
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k1-review.json")
    assert (
        saved["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    assert saved["baseline"] == {
        **k2.baseline(),
        "drawcompilerSha256": HISTORICAL_717I_DRAWCOMPILER_SHA256,
    }
    assert set(saved["arms"]) == set(k2_collected["arms"])
    for arm, saved_row in saved["arms"].items():
        fresh_row = k2_collected["arms"][arm]
        assert saved_row["compileOk"] is True and fresh_row["compileOk"] is True
        assert saved_row["candidateCount"] == len(saved_row["candidates"]) >= 1
        assert fresh_row["candidateCount"] == len(fresh_row["candidates"]) >= 1
        for row in (saved_row, fresh_row):
            for candidate in row["candidates"]:
                _assert_hex64(candidate["geometrySha256"])
                assert candidate["source"]["matchesParsedInputFiles"] is True
                assert candidate["saved"] == {"hard": [], "grammar": []}
                assert candidate["pinAudit"]["ok"] is True
    saved_iso = saved["localFirstIsolation"]
    fresh_iso = k2_collected["localFirstIsolation"]
    assert saved_iso["compileOk"] is True and fresh_iso["compileOk"] is True
    assert saved_iso["candidateCount"] == len(saved_iso["candidates"]) >= 1
    assert fresh_iso["candidateCount"] == len(fresh_iso["candidates"]) >= 1
    for row in (saved_iso, fresh_iso):
        for candidate in row["candidates"]:
            _assert_hex64(candidate["geometrySha256"])
            assert candidate["saved"] == {"hard": [], "grammar": []}
            assert candidate["pinAudit"]["ok"] is True
    assert k2.file_sha256(k2.K1_REPLAY_PATH) == saved["baseline"]["k1ReplaySha256"]
    assert k2.file_sha256(k2.K1_REVIEW_PATH) == saved["baseline"]["k1ReviewSha256"]


# 717K-K3 (appended): glyph-aware text envelope and independent render ruler.
# K1/K2 assertions above are unchanged.  Production is never edited here; K3
# compiles the frozen T2 inputs afresh and reads the returned LayoutPlans.
K3_REPLAY_PATH = FIXTURE_DIR / "k3_replay.py"
K3_REVIEW_PATH = FIXTURE_DIR / "k3-review.json"

_k3_spec = importlib.util.spec_from_file_location(
    "boardwise_717k_k3_replay", K3_REPLAY_PATH
)
assert _k3_spec is not None and _k3_spec.loader is not None
k3 = importlib.util.module_from_spec(_k3_spec)
sys.modules[_k3_spec.name] = k3
_k3_spec.loader.exec_module(k3)

_K3_TEXT_WIDTHS = {"t2a": 21.0, "t2b": 48.0}
_K3_RENDER_WIDTHS = {
    "t2a": 9.52159162303665,
    "t2b": 47.17905759162304,
}


@pytest.fixture(scope="module")
def k3_fresh():
    book = k1.load_profiles()
    compiled = k3.collect_compiled(book)
    return compiled, k3.build_review(compiled), book


def test_k3_t2_declarations_differ_only_by_out_name_and_members_match_exactly():
    eq = k3.declaration_equivalence()
    assert eq["codePointCounts"] == {"t2a": 6, "t2b": 6}
    assert len(eq["t2aOutNet"]) == len(eq["t2bOutNet"]) == 6
    assert eq["outMembersExactCharacterMatch"] is True
    assert eq["members"]["t2a"] == eq["members"]["t2b"]
    assert eq["outMemberCount"] >= 1
    assert eq["circuitDeclarationsEqualIgnoringOutName"] is True
    assert eq["presentationDeclarationsEqualIgnoringOutName"] is True
    assert (
        eq["normalizedCircuitSha256"]["t2a"]
        == eq["normalizedCircuitSha256"]["t2b"]
    )
    assert (
        eq["normalizedPresentationSha256"]["t2a"]
        == eq["normalizedPresentationSha256"]["t2b"]
    )
    assert eq["fileDigests"]["t2a"] != eq["fileDigests"]["t2b"]
    assert eq["parsedNormalizedDigests"]["t2a"] != eq[
        "parsedNormalizedDigests"
    ]["t2b"]


def test_k3_text_width_is_glyph_aware_and_render_reference_is_conservatively_covered():
    from boardwise.core import textmetrics

    assert dc_text_width("iiiiii") == pytest.approx(
        _K3_TEXT_WIDTHS["t2a"], abs=1e-9
    )
    assert dc_text_width("隔离反馈节点") == pytest.approx(
        _K3_TEXT_WIDTHS["t2b"], abs=1e-9
    )
    assert dc_text_width("iiiiii") != dc_text_width("隔离反馈节点")
    for arm in k3.ARMS:
        net = k1.load_arm(arm)["out_net"]
        width = dc_text_width(net)
        reference = textmetrics.render_width(net)
        assert width == pytest.approx(_K3_TEXT_WIDTHS[arm], abs=1e-9)
        assert reference == pytest.approx(
            _K3_RENDER_WIDTHS[arm], rel=1e-12, abs=1e-12
        )
        assert width >= reference
        assert width - reference > 0.0


def dc_text_width(text: str) -> float:
    # Read the production ruler at every call, never a K1/K2/review snapshot.
    from boardwise.engines import drawcompiler

    return float(drawcompiler.text_width(text))


def test_k3_every_fresh_candidate_has_three_out_label_boxes_on_the_glyph_ruler(
    k3_fresh,
):
    from boardwise.core import textmetrics
    from boardwise.engines import drawcompiler

    compiled, _fresh_review, _book = k3_fresh
    for arm in k3.ARMS:
        loaded, result = compiled[arm]
        out_net = loaded["out_net"]
        assert result.ok is True
        assert result.candidates
        known_width = _K3_TEXT_WIDTHS[arm]
        live_text_width = float(drawcompiler.text_width(out_net))
        assert live_text_width == pytest.approx(known_width, abs=1e-9)
        assert live_text_width == pytest.approx(
            float(drawcompiler.text_width(out_net)), abs=1e-9
        )
        for plan in result.candidates:
            labels = [label for label in plan.labels if label.net == out_net]
            assert len(labels) == 3
            for label in labels:
                assert label.text == out_net
                bbox = [float(value) for value in label.bbox]
                assert all(value == value for value in bbox)
                width = bbox[2] - bbox[0]
                height = bbox[3] - bbox[1]
                center_x = (bbox[0] + bbox[2]) / 2.0
                center_y = (bbox[1] + bbox[3]) / 2.0
                expected_box = drawcompiler.font_text_box(
                    label.text, x=center_x, y=center_y
                )
                assert width == pytest.approx(known_width, abs=1e-9)
                assert width == pytest.approx(
                    float(drawcompiler.text_width(label.text)), abs=1e-9
                )
                assert width == pytest.approx(
                    float(expected_box[2]) - float(expected_box[0]), abs=1e-9
                )
                assert height == pytest.approx(
                    float(drawcompiler.TEXT_SIZE), abs=1e-9
                )
                assert bbox == pytest.approx(
                    [float(value) for value in expected_box], abs=1e-9
                )
                reference = float(textmetrics.render_width(label.text))
                assert reference >= 0.0
                assert width >= reference


def test_k3_local_label_trial_box_uses_the_same_live_glyph_ruler():
    from boardwise.engines import drawcompiler

    for arm in k3.ARMS:
        out_net = k1.load_arm(arm)["out_net"]
        trial = drawcompiler._local_label_trial_box(
            out_net,
            (100.0, 100.0),
            (1.0, 0.0),
            1,
            [],
            [],
            set(),
            "K3-RULER-PROBE",
        )
        assert trial is not None
        bbox = [float(value) for value in trial.bbox]
        center_x = (bbox[0] + bbox[2]) / 2.0
        center_y = (bbox[1] + bbox[3]) / 2.0
        assert trial.net == trial.text == out_net
        assert bbox[2] - bbox[0] == pytest.approx(
            _K3_TEXT_WIDTHS[arm], abs=1e-9
        )
        assert bbox[2] - bbox[0] == pytest.approx(
            float(drawcompiler.text_width(out_net)), abs=1e-9
        )
        assert bbox == pytest.approx(
            [
                float(value)
                for value in drawcompiler.font_text_box(
                    out_net, x=center_x, y=center_y
                )
            ],
            abs=1e-9,
        )


def test_k3_every_fresh_candidate_keeps_saved_independent_pin_and_collision_invariants(
    k3_fresh,
):
    compiled, _fresh_review, book = k3_fresh
    for arm in k3.ARMS:
        loaded, result = compiled[arm]
        for plan in result.candidates:
            assert [str(value) for value in plan.evidence.hard_violations] == []
            assert [str(value) for value in plan.evidence.grammar_findings] == []
            independent = k1.independent_check(
                plan,
                loaded["circuit"],
                loaded["presentation"],
                book,
            )
            assert independent["ok"] is True
            assert independent["hard"] == []
            assert independent["grammar"] == []
            audit = k1.audit_netlist(plan, loaded["circuit"], book)
            assert audit["ok"] is True
            assert audit["declaredPinCount"] == 11
            assert len(audit["perPin"]) == 11
            assert all(row["ok"] for row in audit["perPin"])
            ledger = k1.collision_ledger(plan, book)
            assert ledger["collisionPairs"] == []


def _review_without_test_version(review):
    # Test files grow by appending later K stages.  Their version hash is
    # provenance, not layout evidence; every other field remains exact.
    stripped = copy.deepcopy(review)
    stripped["baseline"].pop("testSha256", None)
    return stripped


def test_k3_review_file_matches_fresh_replay_and_k1_k2_evidence_hashes(k3_fresh):
    _compiled, fresh_review, _book = k3_fresh
    saved = json.loads(K3_REVIEW_PATH.read_text(encoding="utf-8"))
    assert saved["schema"] == k3.K3_SCHEMA
    assert saved["recordedBaselineHead"] == k3.BASELINE_HEAD
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k3-review.json")
    saved_static = _review_without_test_version(saved)
    fresh_static = _review_without_test_version(fresh_review)
    for review in (saved_static, fresh_static):
        review.pop("arms")
        review["baseline"].pop("drawcompilerSha256")
    assert saved_static == fresh_static
    assert (
        saved["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    for arm, row in fresh_review["arms"].items():
        assert row["compileOk"] is True
        assert row["candidateCount"] == len(row["candidates"]) >= 1
        for candidate in row["candidates"]:
            _assert_hex64(candidate["geometrySha256"])
            assert candidate["saved"] == {"hard": [], "grammar": []}
            assert candidate["pinAudit"]["ok"] is True
    _again_loaded, again_result = k1.compile_arm("t2a", _book)
    assert (
        again_result.candidates[0].geometry_sha256()
        == _compiled["t2a"][1].candidates[0].geometry_sha256()
    )
    k2_saved = json.loads(K2_REVIEW_PATH.read_text(encoding="utf-8"))
    assert k3.file_sha256(k3.K1_REPLAY_PATH) == k2_saved["baseline"][
        "k1ReplaySha256"
    ]
    assert k3.file_sha256(k3.K1_REVIEW_PATH) == k2_saved["baseline"][
        "k1ReviewSha256"
    ]
    assert k3.file_sha256(k3.INPUTS / "manifest.json") == k2_saved["baseline"][
        "inputsManifestSha256"
    ]


# 717K-K4 (appended): OUT expression and visible per-carrier destinations.
# K1/K2/K3 assertions above are unchanged.  Production is never edited here;
# K4 compiles T0/T3 afresh and reads the returned LayoutPlans plus a narrow spy.
K4_REPLAY_PATH = FIXTURE_DIR / "k4_replay.py"
K4_REVIEW_PATH = FIXTURE_DIR / "k4-review.json"

_k4_spec = importlib.util.spec_from_file_location(
    "boardwise_717k_k4_replay", K4_REPLAY_PATH
)
assert _k4_spec is not None and _k4_spec.loader is not None
k4 = importlib.util.module_from_spec(_k4_spec)
sys.modules[_k4_spec.name] = k4
_k4_spec.loader.exec_module(k4)

_K4_OUT_PINS = ("C1.1", "R1.2", "R2.1")
_K4_KEPT_NETS = ("VIN", "GND", "HOST_OUT")


@pytest.fixture(scope="module")
def k4_fresh():
    book = k1.load_profiles()
    compiled = k4.collect_compiled(book)
    review = k4.build_review(compiled)
    return compiled, review, book


def test_k4_t0_t3_inputs_differ_only_by_out_local_obligations_and_keep_policy(
    k4_fresh,
):
    _compiled, review, _book = k4_fresh
    declarations = review["declarationComparison"]
    assert declarations["circuitRawEqual"] is True
    assert declarations["circuitFileDigestsEqual"] is True
    assert declarations["circuitNormalizedDigestsEqual"] is True
    assert declarations["presentationOtherFieldsIdentical"] is True
    assert declarations["t0PlusOutLocalLabelObligationsEqualsT3"] is True
    assert declarations["t0LocalLabelObligations"] is None
    assert len(declarations["t3LocalLabelObligations"]) == 1
    assert declarations["t3LocalLabelObligations"][0]["nets"] == ["OUT"]
    assert declarations["labelPolicy"]["t0"] == declarations["labelPolicy"]["t3"]
    assert declarations["textPlacement"]["t0"] == declarations["textPlacement"]["t3"]
    assert declarations["textPlacement"]["t0"] == "native-attr"
    assert declarations["grammarRef"]["t0"] == declarations["grammarRef"]["t3"]

    t0_circuit = k1.load_arm("t0")["circuit"]
    t3_circuit = k1.load_arm("t3")["circuit"]
    for net_id in (*_K4_KEPT_NETS, "OUT"):
        t0_net = t0_circuit.net(net_id)
        t3_net = t3_circuit.net(net_id)
        assert t0_net is not None and t3_net is not None
        assert sorted(str(pin) for pin in t0_net.members) == sorted(
            str(pin) for pin in t3_net.members
        ), net_id

    policy = review["preservedPolicy"]
    assert policy["identicalAcrossT0AndT3"] is True
    for arm in ("t0", "t3"):
        rows = policy["byArm"][arm]
        assert rows
        for row in rows:
            flags = {
                (item["net"], item["symbolRef"]): item["count"]
                for item in row["flagsByNetAndSymbol"]
            }
            labels = {
                (item["net"], item["textMode"]): item["count"]
                for item in row["labelsByNetAndTextMode"]
            }
            assert flags == {("GND", "PWR-GND"): 4, ("VIN", "PWR-VIN"): 2}
            assert labels == {("HOST_OUT", ""): 1}


def test_k4_t0_out_is_one_continuous_wire_without_local_labels(k4_fresh):
    _compiled, review, _book = k4_fresh
    row = review["arms"]["t0"]
    assert row["compileOk"] is True
    assert row["candidateCount"] >= 1
    assert len(row["candidates"]) == row["candidateCount"]
    for candidate in row["candidates"]:
        k4.assert_out_carrier_contract("t0", candidate)
        assert len(candidate["outComponents"]) == 1
        component = candidate["outComponents"][0]
        assert component["pins"] == list(_K4_OUT_PINS)
        assert component["labelIndices"] == []
        assert candidate["outLabels"] == []
        assert candidate["outLabelSummary"]["native"] == 0
        assert candidate["outLabelSummary"]["nativeHidden"] == 0


def test_k4_t3_each_discontinuous_out_carrier_has_one_visible_same_name_label(
    k4_fresh,
):
    _compiled, review, _book = k4_fresh
    row = review["arms"]["t3"]
    assert row["compileOk"] is True
    assert row["candidateCount"] >= 1
    assert len(row["candidates"]) == row["candidateCount"]
    for candidate in row["candidates"]:
        k4.assert_out_carrier_contract("t3", candidate)
        components = candidate["outComponents"]
        assert len(components) == 3
        assert sorted(pin for component in components for pin in component["pins"]) == list(
            _K4_OUT_PINS
        )
        for component in components:
            assert len(component["pins"]) == 1
            assert len(component["visibleLabelIndices"]) == 1
            assert component["hiddenLabelIndices"] == []
            label = next(
                item for item in candidate["outLabels"]
                if item["index"] == component["visibleLabelIndices"][0]
            )
            assert label["text"] == "OUT"
            assert label["textMode"] == "native"
            assert label["anchor"] == label["reservationMatches"][0]["far"]
        summary = candidate["outLabelSummary"]
        assert summary["native"] == 3
        assert summary["visibleSameName"] == 3
        assert summary["nativeHidden"] == 0
        assert summary["other"] == 0


def test_k4_t3_every_final_out_label_has_same_build_reservation_with_cells(k4_fresh):
    _compiled, review, _book = k4_fresh
    for candidate in review["arms"]["t3"]["candidates"]:
        assert candidate["buildBinding"]["boundToAcceptedBuiltPlan"] is True
        reservations = candidate["outReservations"]
        assert reservations
        for reservation in reservations:
            assert reservation["net"] == "OUT"
        calls = [
            call for call in candidate["visibilityCalls"]
            if call["requestedSeparateRuns"] is True
        ]
        assert len(calls) == 1
        assert calls[0]["effectiveSeparateRuns"] is True
        for label in candidate["outLabels"]:
            matches = [
                reservation for reservation in reservations
                if reservation["net"] == "OUT"
                and reservation["partId"] == label["partId"]
                and k4._same_point(reservation["far"], label["anchor"])
                and reservation["cellCount"] > 0
            ]
            assert matches, (label["partId"], label["anchor"])
            for match in matches:
                assert match["cellBounds"] is not None
                trial_same_as_final = k4._cell_bounds_equal_bbox(
                    match["cellBounds"], label["bbox"]
                )
                recorded = [
                    entry["trialCellBoundsEqualsFinalBbox"]
                    for entry in label["reservationMatches"]
                    if entry["far"] == match["far"]
                    and entry["cellCount"] == match["cellCount"]
                    and entry["cellBounds"] == match["cellBounds"]
                ]
                assert recorded
                assert all(value is trial_same_as_final for value in recorded)


def test_k4_m3_forced_separate_runs_false_hides_two_carriers_and_reds_positive(
    k4_fresh,
):
    _compiled, review, _book = k4_fresh
    m3 = review["negativeControls"]["M3"]
    assert m3["compileOk"] is True
    assert m3["candidateCount"] >= 1
    assert m3["allPositiveAssertionsRejected"] is True
    for candidate in m3["candidates"]:
        summary = candidate["outLabelSummary"]
        assert summary["native"] == 1
        assert summary["nativeHidden"] == 2
        assert summary["other"] == 0
        visible = [
            len(component["visibleLabelIndices"])
            for component in candidate["outComponents"]
        ]
        assert visible == [1, 0, 0]
        assert sorted(
            len(component["hiddenLabelIndices"])
            for component in candidate["outComponents"]
        ) == [0, 1, 1]
        assert candidate["positiveAssertionRejected"] is True
        assert "visible=0" in candidate["positiveAssertionError"]
        assert any(
            call["requestedSeparateRuns"] is True
            and call["effectiveSeparateRuns"] is False
            for call in candidate["visibilityCalls"]
        )


def test_k4_m4_empty_reservations_make_the_cellcount_assertion_red(k4_fresh):
    _compiled, review, _book = k4_fresh
    m4 = review["negativeControls"]["M4"]
    assert m4["compileOk"] is True
    assert m4["candidateCount"] >= 1
    assert m4["allPositiveAssertionsRejected"] is True
    for candidate in m4["candidates"]:
        counts = candidate["outReservationCellCounts"]
        assert counts, "M4 must still show that the reservation call was observed"
        assert all(count == 0 for count in counts)
        assert candidate["positiveAssertionRejected"] is True
        assert "cellCount>0" in candidate["positiveAssertionError"]


def test_k4_saved_review_matches_fresh_replay_and_baseline(k4_fresh):
    _compiled, fresh, _book = k4_fresh
    saved = json.loads(K4_REVIEW_PATH.read_text(encoding="utf-8"))
    assert saved["schema"] == k4.K4_SCHEMA
    assert saved["recordedBaselineHead"] == k4.BASELINE_HEAD
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k4-review.json")
    saved_static = _review_without_test_version(saved)
    fresh_static = _review_without_test_version(fresh)
    for review in (saved_static, fresh_static):
        for key in ("arms", "negativeControls", "preservedPolicy"):
            review.pop(key)
        review["baseline"].pop("drawcompilerSha256")
        review["baseline"].pop("readabilitySha256")
    assert saved_static == fresh_static
    assert saved["preservedPolicy"]["identicalAcrossT0AndT3"] is True
    assert set(saved["preservedPolicy"]["byArm"]) == set(
        fresh["preservedPolicy"]["byArm"]
    ) == {"t0", "t3"}
    for arm in ("t0", "t3"):
        assert len(saved["preservedPolicy"]["byArm"][arm]) == saved["arms"][arm][
            "candidateCount"
        ]
        assert len(fresh["preservedPolicy"]["byArm"][arm]) == fresh["arms"][arm][
            "candidateCount"
        ]
    for key in ("M3", "M4"):
        saved_control = saved["negativeControls"][key]
        fresh_control = fresh["negativeControls"][key]
        assert saved_control["options"] == fresh_control["options"]
        assert saved_control["compileOk"] is True is fresh_control["compileOk"]
        assert (
            saved_control["allPositiveAssertionsRejected"]
            is fresh_control["allPositiveAssertionsRejected"]
            is True
        )
        assert saved_control["candidateCount"] == len(saved_control["candidates"]) >= 1
        assert fresh_control["candidateCount"] == len(fresh_control["candidates"]) >= 1
    for arm in ("t0", "t3"):
        for row in (saved["arms"][arm], fresh["arms"][arm]):
            assert row["compileOk"] is True
            assert row["candidateCount"] == len(row["candidates"]) >= 1
            for candidate in row["candidates"]:
                _assert_hex64(candidate["geometrySha256"])
                assert candidate["saved"] == {"hard": [], "grammar": []}
                assert candidate["pinAudit"]["ok"] is True
                assert candidate["collisionLedger"]["collisionPairs"] == []
    assert (
        saved["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    assert (
        saved["baseline"]["readabilitySha256"]
        == HISTORICAL_717K_READABILITY_SHA256
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/readability.py",
        HISTORICAL_717K_READABILITY_SHA256,
    )
    assert k4.file_sha256(Path(k4.__file__)) == saved["baseline"]["k4ReplaySha256"]
    assert k4.file_sha256(k4.K1_REVIEW_PATH) == saved["baseline"]["k1ReviewSha256"]
    assert k4.file_sha256(k4.K2_REVIEW_PATH) == saved["baseline"]["k2ReviewSha256"]
    assert k4.file_sha256(k4.K3_REVIEW_PATH) == saved["baseline"]["k3ReviewSha256"]


# 717K-K5 (appended): fallback truth, independent P44 recount, negative
# controls, fresh review comparison and the five-arm diagnostic render manifest.
# K1-K4 assertions above are unchanged.  Production is never edited here.
K5_REPLAY_PATH = FIXTURE_DIR / "k5_replay.py"
K5_REVIEW_PATH = FIXTURE_DIR / "k5-review.json"
K5_RENDERS_DIR = FIXTURE_DIR / "renders"

_k5_spec = importlib.util.spec_from_file_location(
    "boardwise_717k_k5_replay", K5_REPLAY_PATH
)
assert _k5_spec is not None and _k5_spec.loader is not None
k5 = importlib.util.module_from_spec(_k5_spec)
sys.modules[_k5_spec.name] = k5
_k5_spec.loader.exec_module(k5)


@pytest.fixture(scope="module")
def k5_fresh():
    book = k1.load_profiles()
    compiled = k5.collect_compiled(book)
    review = k5.build_review(compiled)
    return compiled, review, book


def test_k5_local_seat_retry_and_label_fallback_truth_is_not_manufactured(
    k5_fresh,
):
    _compiled, review, _book = k5_fresh
    assert set(review["arms"]) == set(k5.ARMS)
    for arm, row in review["arms"].items():
        assert row["compileOk"] is True, arm
        assert row["candidateCount"] == len(row["candidates"]) >= 1
        seat = row["fallbackAudit"]
        assert seat["status"] == "not-triggered"
        assert seat["notTriggered"] is True
        assert seat["functionCalled"] is False
        assert seat["acceptedSeatRetry"] is False
        assert seat["tryLocalSeatRetryCallCount"] == 0
        assert seat["localSeatRetryTargetsCallCount"] == 0
        assert seat["tryLocalSeatRetryCalls"] == []
        assert seat["localSeatRetryTargetsCalls"] == []
        fallback = row["labelFallbackAudit"]
        assert fallback["status"] == "not-triggered"
        assert fallback["notTriggered"] is True
        assert fallback["acceptedExpressionFallback"] is False
        assert fallback["labelFallbackType"].endswith(".LabelFallback")
        assert fallback["spyLabelFallbackCreationCallCount"] == 0
        assert fallback["spyLabelFallbackCreationCalls"] == []
        assert fallback["resultLabelFallbackCount"] == 0
        assert fallback["resultLabelFallbacks"] == []
        assert fallback["resultSummmarizeCount"] == 0
        assert all(
            count == 0 for count in fallback["rankedCandidateLabelFallbackCounts"]
        )
        assert all(
            items == [] for items in fallback["rankedCandidateLabelFallbacks"]
        )
        assert all(
            count == 0 for count in fallback["rejectedCandidateLabelFallbackCounts"]
        )
        assert all(
            items == [] for items in fallback["rejectedCandidateLabelFallbacks"]
        )
        assert fallback["acceptedLabelFallbackCount"] == 0
        assert fallback["rejectedLabelFallbackCount"] == 0
        assert fallback["allObservedEntriesAreLabelFallback"] is True


def test_k5_p44_covers_every_candidate_with_fresh_recompute(k5_fresh):
    compiled, review, book = k5_fresh
    total = sum(row["candidateCount"] for row in review["arms"].values())
    assert total >= len(k5.ARMS)
    same_shape_states = set()
    for arm, row in review["arms"].items():
        result = compiled[arm]["result"]
        loaded = compiled[arm]["loaded"]
        assert row["candidateCount"] == len(result.candidates)
        assert len(row["candidates"]) == row["candidateCount"]
        for index, (plan, cand) in enumerate(
            zip(result.candidates, row["candidates"])
        ):
            assert cand["index"] == index
            assert cand["geometrySha256"] == plan.geometry_sha256()
            recomputed = k5.p44_candidate(plan, loaded, book)
            for item in ("P1", "P2", "P3", "P4"):
                assert cand[item] == recomputed[item], (arm, index, item)

            p1 = cand["P1"]
            counts = p1["counts"]
            assert counts["parts"] == len(plan.parts) > 0
            assert counts["segments"] == len(plan.segments) > 0
            assert counts["labels"] == len(plan.labels) > 0
            assert counts["powerSymbols"] == len(plan.power_symbols) > 0
            assert sum(counts["flagsByNet"].values()) == len(plan.power_symbols)
            assert sum(counts["labelsByNet"].values()) == len(plan.labels)
            distances = p1["hostDistances"]
            assert len(distances) == 4
            assert [(item["partId"], item["hostPin"]) for item in distances] == [
                ("R1", "J1.3"), ("C2", "J1.3"), ("R2", "J1.1"), ("C1", "J1.1")
            ]
            for item in distances:
                assert item["euclidean"] > 0.0
                assert item["manhattan"] > 0.0
                assert item["euclidean"] == pytest.approx(
                    (
                        (item["bodyOrigin"][0] - item["hostPinPoint"][0]) ** 2
                        + (item["bodyOrigin"][1] - item["hostPinPoint"][1]) ** 2
                    ) ** 0.5,
                    abs=1e-6,
                )

            p2 = cand["P2"]
            declared_net_ids = {str(net.id) for net in loaded["circuit"].nets}
            assert len(declared_net_ids) == 4
            assert set(p2["byNet"]) == declared_net_ids
            assert p2["flagsByNet"] == {"GND": 4, "VIN": 2}
            assert len(p2["memberGrouping"]) == 4
            for entry in p2["byNet"].values():
                assert entry["flagCount"] == len(entry["flags"])
                if entry["flags"]:
                    assert entry["sameShape"] is (
                        entry["distinctShapeCount"] == 1
                    )
                    assert p2["sameShapeByNet"][entry["net"]] == entry["sameShape"]
                else:
                    assert entry["sameShape"] is None
            same_shape_states.update(
                entry["sameShape"]
                for entry in p2["byNet"].values()
                if entry["flags"]
            )
            for net, entry in p2["byNet"].items():
                for flag in entry["flags"]:
                    assert flag["net"] == net
                    assert flag["mirrorFieldPresent"] is False
                    assert flag["mirror"] is None
                    assert flag["symbolRef"] and flag["symbolHash"]

            p3 = cand["P3"]
            assert len(p3["segments"]) == len(plan.segments)
            for segment_row, segment in zip(p3["segments"], plan.segments):
                points = [tuple(item) for item in segment_row["points"]]
                assert points == [
                    (float(x), float(y)) for x, y in segment.points
                ]
                path = round(
                    sum(
                        abs(points[i + 1][0] - points[i][0])
                        + abs(points[i + 1][1] - points[i][1])
                        for i in range(len(points) - 1)
                    ),
                    6,
                )
                direct = round(
                    abs(points[-1][0] - points[0][0])
                    + abs(points[-1][1] - points[0][1]),
                    6,
                )
                assert segment_row["path"] == path
                assert segment_row["direct"] == direct
                assert segment_row["excess"] == round(path - direct, 6)
                assert segment_row["net"] == segment.net
            assert sum(
                item["segmentCount"] for item in p3["byNet"].values()
            ) == len(plan.segments)
            assert p3["globalMaxExcessSegment"]["excess"] == max(
                item["excess"] for item in p3["segments"]
            )
            assert p3["globalMaxExcessSegment"]["points"]
            assert p3["globalMaxPathSegment"]["path"] == max(
                item["path"] for item in p3["segments"]
            )
            for net, aggregate in p3["byNet"].items():
                rows = [item for item in p3["segments"] if item["net"] == net]
                assert aggregate["path"] == round(sum(item["path"] for item in rows), 6)
                assert aggregate["direct"] == round(
                    sum(item["direct"] for item in rows), 6
                )
                assert aggregate["excess"] == round(
                    sum(item["excess"] for item in rows), 6
                )
                assert aggregate["maxPathSegment"]["path"] == max(
                    item["path"] for item in rows
                )
                assert aggregate["maxExcessSegment"]["excess"] == max(
                    item["excess"] for item in rows
                )

            p4 = cand["P4"]
            origins = [[float(part.x), float(part.y)] for part in plan.parts]
            xs = [item[0] for item in origins]
            ys = [item[1] for item in origins]
            assert p4["origins"] == origins
            assert p4["originCount"] == p4["planPartCount"] == len(plan.parts)
            assert p4["extraOriginCount"] == 0
            assert p4["minX"] == min(xs)
            assert p4["maxX"] == max(xs)
            assert p4["minY"] == min(ys)
            assert p4["maxY"] == max(ys)
            assert p4["span"] == [round(max(xs) - min(xs), 6), round(max(ys) - min(ys), 6)]
    # Current fresh readings include both homogeneous and mixed-rotation flag
    # groups; which net is mixed is engine output, not a frozen 717K constant.
    assert same_shape_states == {True, False}


def test_k5_negative_controls_directly_exercise_the_same_helpers(k5_fresh):
    compiled, review, _book = k5_fresh
    plan = compiled["t0"]["result"].candidates[0]
    circuit = compiled["t0"]["loaded"]["circuit"]
    saved = review["negativeControls"]

    p2_control = k5.p2_negative_controls(plan, circuit)
    assert p2_control == saved["P2SameShapeFlag"]
    assert p2_control["baselineSameShape"] is True
    assert p2_control["mirrorFieldInProductionSchema"] is False
    assert set(p2_control["cases"]) == {"rotation", "mirror", "symbolHash"}
    assert p2_control["allCasesIdentified"] is True
    for field, case in p2_control["cases"].items():
        assert case["identified"] is True, field
        assert case["sameShapeAfter"] is False
        assert case["before"] != case["after"]
    assert p2_control["cases"]["mirror"]["injectedAttribute"] is True
    assert p2_control["cases"]["mirror"]["flagMirrorFieldPresentAfter"] is True

    p3_control = k5.p3_negative_extra_bend(plan)
    assert p3_control == saved["P3ExtraBend"]
    assert p3_control["originalExcess"] == 0.0
    assert p3_control["mutatedExcess"] > 0.0
    assert p3_control["mutatedPointCount"] == p3_control["originalPointCount"] + 2
    assert p3_control["mutatedPath"] == pytest.approx(
        p3_control["originalPath"] + 40.0, abs=1e-6
    )
    assert p3_control["mutatedDirect"] == p3_control["originalDirect"]
    assert p3_control["mutatedExcess"] == pytest.approx(
        p3_control["originalExcess"] + 40.0, abs=1e-6
    )
    assert p3_control["excessIncreased"] is True
    assert p3_control["showsPositiveExcess"] is True

    p4_translation = k5.p4_translation_control(plan)
    assert p4_translation == saved["P4Translation"]
    assert p4_translation["beforeSpan"] == p4_translation["afterSpan"]
    assert p4_translation["spanUnchanged"] is True
    assert p4_translation["originsShiftedExactly"] is True
    assert p4_translation["beforeOrigins"] != p4_translation["afterOrigins"]

    p4_artificial = k5.p4_artificial_origin_control(plan)
    assert p4_artificial == saved["P4ArtificialOrigin"]
    assert p4_artificial["spanChanged"] is True
    assert p4_artificial["matchesExpected"] is True
    assert p4_artificial["beforeSpan"] != p4_artificial["afterSpan"]


def test_k5_saved_review_matches_fresh_replay_and_baseline(k5_fresh):
    _compiled, fresh, _book = k5_fresh
    saved = json.loads(K5_REVIEW_PATH.read_text(encoding="utf-8"))
    assert saved["schema"] == k5.K5_SCHEMA
    assert saved["recordedBaselineHead"] == k5.BASELINE_HEAD
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k5-review.json")
    saved_static = _review_without_test_version(saved)
    fresh_static = _review_without_test_version(fresh)
    for review in (saved_static, fresh_static):
        review.pop("arms")
        review.pop("negativeControls")
        review["baseline"].pop("drawcompilerSha256")
        review["baseline"].pop("readabilitySha256")
    assert saved_static == fresh_static
    for key in ("P3ExtraBend", "P4Translation", "P4ArtificialOrigin"):
        assert saved["negativeControls"][key] == fresh["negativeControls"][key]
    saved_shape = saved["negativeControls"]["P2SameShapeFlag"]
    fresh_shape = fresh["negativeControls"]["P2SameShapeFlag"]
    assert set(saved_shape["cases"]) == set(fresh_shape["cases"]) == {
        "rotation", "mirror", "symbolHash"
    }
    for control in (saved_shape, fresh_shape):
        assert control["allCasesIdentified"] is True
        for case in control["cases"].values():
            assert case["identified"] is True
            assert case["before"] != case["after"]
            assert case["sameShapeAfter"] is False
    for arm, row in saved["arms"].items():
        assert row["compileOk"] is True
        assert row["candidateCount"] == len(row["candidates"]) >= 1
        assert row["preferredIndex"] == 0
        assert row["preferredGeometrySha256"] == row["candidates"][0]["geometrySha256"]
        for index, candidate in enumerate(row["candidates"]):
            assert candidate["index"] == index
            _assert_hex64(candidate["geometrySha256"])
            _assert_k5_p44_snapshot_invariants(candidate)
    for arm, row in fresh["arms"].items():
        assert row["compileOk"] is True
        assert row["candidateCount"] == len(row["candidates"]) >= 1
        assert row["preferredIndex"] == 0
        assert row["preferredGeometrySha256"] == row["candidates"][0]["geometrySha256"]
    for key, path in {
        "inputsManifestSha256": k5.INPUTS / "manifest.json",
        "k1ReplaySha256": k5.K1_REPLAY_PATH,
        "k1ReviewSha256": k5.K1_REVIEW_PATH,
        "k2ReplaySha256": k5.K2_REPLAY_PATH,
        "k2ReviewSha256": k5.K2_REVIEW_PATH,
        "k3ReplaySha256": k5.K3_REPLAY_PATH,
        "k3ReviewSha256": k5.K3_REVIEW_PATH,
        "k4ReplaySha256": k5.K4_REPLAY_PATH,
        "k4ReviewSha256": k5.K4_REVIEW_PATH,
        "k5ReplaySha256": K5_REPLAY_PATH,
    }.items():
        assert saved["baseline"][key] == k5.file_sha256(path), key
    assert (
        saved["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    assert (
        saved["baseline"]["readabilitySha256"]
        == HISTORICAL_717K_READABILITY_SHA256
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/readability.py",
        HISTORICAL_717K_READABILITY_SHA256,
    )
    # Fresh replay determinism on a representative arm.
    _again_loaded, again_result = k1.compile_arm("t0", _book)
    assert (
        again_result.candidates[0].geometry_sha256()
        == _compiled["t0"]["result"].candidates[0].geometry_sha256()
    )


def test_k5_render_manifest_matches_fresh_layout_svg_and_png(k5_fresh):
    compiled, review, book = k5_fresh
    from boardwise.engines.svgpreview import render_svg
    from xml.etree import ElementTree as ET

    manifest_path = K5_RENDERS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema"] == k5.RENDER_SCHEMA
    assert manifest["diagnosticOnly"] is True
    assert manifest["status"] == "diagnostic-preview-unverified"
    settings = manifest["renderSettings"]
    assert settings["qtPlatform"] == "offscreen"
    assert settings["fontFamily"] == "Arial"
    assert len(settings["loadedFontFiles"]) == 4
    assert settings["scale"] == k5.RENDER_SCALE
    assert settings["pageBox"] == list(k5.PAGE_BOX)
    assert settings["pixelSize"] == [4680, 3300]
    assert set(manifest["arms"]) == set(k5.ARMS)
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/renders/manifest.json")
    saved_review = json.loads(K5_REVIEW_PATH.read_text(encoding="utf-8"))
    for arm in k5.ARMS:
        entry = manifest["arms"][arm]
        plan = compiled[arm]["result"].candidates[0]
        assert entry["preferredIndex"] == 0
        assert (
            entry["geometrySha256"]
            == saved_review["arms"][arm]["preferredGeometrySha256"]
        )
        assert plan.geometry_sha256() == review["arms"][arm]["preferredGeometrySha256"]
        _assert_hex64(entry["geometrySha256"])
        files = entry["files"]
        for kind in ("layout", "svg", "png"):
            path = K5_RENDERS_DIR / files[kind]["path"]
            assert path.is_file(), (arm, kind, path)
            assert files[kind]["sha256"] == k5.file_sha256(path)
            assert files[kind]["bytes"] == path.stat().st_size
            _assert_frozen_fixture_blob(
                "tests/fixtures/rc_replay/renders/" + files[kind]["path"]
            )
        layout = json.loads(
            (K5_RENDERS_DIR / files["layout"]["path"]).read_text(encoding="utf-8")
        )
        assert layout["geometrySha256"] == entry["geometrySha256"]
        assert layout["parts"] and layout["segments"] and layout["labels"]
        fresh_layout = json.loads(json.dumps(plan.to_jsonable(), ensure_ascii=False))
        assert fresh_layout["parts"] and fresh_layout["segments"]
        _assert_hex64(fresh_layout["geometrySha256"])
        svg_text = (K5_RENDERS_DIR / files["svg"]["path"]).read_text(encoding="utf-8")
        assert svg_text.lstrip().startswith("<svg")
        ET.fromstring(svg_text)
        fresh_svg = render_svg(
            plan, book, page_box=k5.PAGE_BOX, title="", scale=k5.RENDER_SCALE
        )
        assert fresh_svg.lstrip().startswith("<svg")
        ET.fromstring(fresh_svg)
        assert (
            render_svg(
                plan, book, page_box=k5.PAGE_BOX, title="", scale=k5.RENDER_SCALE
            )
            == fresh_svg
        )
        png_bytes = (K5_RENDERS_DIR / files["png"]["path"]).read_bytes()
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        assert int.from_bytes(png_bytes[16:20], "big") == files["png"]["width"] == 4680
        assert int.from_bytes(png_bytes[20:24], "big") == files["png"]["height"] == 3300
        assert len(png_bytes) > 10000


# ---------------------------------------------------------------------------
# 717K-K6B: optional consumption of real module_plan delivery_wires
# ---------------------------------------------------------------------------

K6_DIR = FIXTURE_DIR
K6_REPLAY_PATH = K6_DIR / "k6_replay.py"
K6_REVIEW_PATH = K6_DIR / "k6-review.json"
K6_RENDERS_DIR = K6_DIR / "renders" / "k6"


@pytest.fixture(scope="module")
def k6_replay_module():
    spec = importlib.util.spec_from_file_location(
        "boardwise_717k_k6_replay_test", K6_REPLAY_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def k6_delivered(book, k6_replay_module):
    return k6_replay_module.compile_delivery(book)


@pytest.fixture(scope="module")
def k6_review(book, k6_delivered, k6_replay_module):
    return k6_replay_module.build_review(book, k6_delivered)


def test_k6b_default_bytes_match_k5_saved_and_empty_delivery(k6_delivered, book):
    from boardwise.engines.svgpreview import render_svg
    from xml.etree import ElementTree as ET

    for arm in ("t0", "t1"):
        plan = k6_delivered[arm]["plan"]
        kwargs = dict(page_box=k1.PAGE_BOX, title="", scale=k5.RENDER_SCALE)
        base = render_svg(plan, book, **kwargs)
        assert render_svg(plan, book, delivery_wires=(), **kwargs) == base
        assert render_svg(plan, book, delivery_wires=[], **kwargs) == base
        assert render_svg(plan, book, **kwargs) == base
        saved_rel = f"tests/fixtures/rc_replay/renders/{arm}/{arm}-preferred.svg"
        saved = (k5.RENDERS_DIR / arm / f"{arm}-preferred.svg").read_text(encoding="utf-8")
        assert saved == _historical_git_blob(saved_rel).decode("utf-8").replace(
            "\r\n", "\n"
        )
        _assert_frozen_fixture_blob(saved_rel)
        assert base.lstrip().startswith("<svg")
        ET.fromstring(base)
        assert "delivery projection" not in base


def test_k6b_real_module_plan_projects_host_out_wire_and_row(k6_delivered, book):
    from xml.etree import ElementTree as ET
    from boardwise.core.textmetrics import RENDER_TEXT_PX, wire_name_row
    from boardwise.engines.svgpreview import _label_carrier_row, render_svg

    for arm in ("t0", "t1"):
        entry = k6_delivered[arm]
        plan = entry["plan"]
        wires = entry["wires"]
        host = [wire for wire in wires if wire.net == "HOST_OUT"]
        assert len(host) == 1
        wire = host[0]
        assert wire.from_pin == "J1.2"
        assert "name stub" in wire.purpose
        assert [
            tuple(float(value) for value in point) for point in wire.points
        ] == [(355.0, 715.0), (365.0, 715.0)]
        assert not any(segment.net == "HOST_OUT" for segment in plan.segments)
        label = next(item for item in plan.labels if item.net == "HOST_OUT")
        assert (float(label.x), float(label.y)) == (355.0, 715.0)
        assert tuple(label.bbox) == (481.5, 710.5, 544.5, 719.5)
        rows = _label_carrier_row(plan, label, wires)
        assert len(rows) == 1
        row = rows[0]
        expected = wire_name_row([(355.0, 715.0), (365.0, 715.0)], label.text)
        assert row == expected
        assert row.horizontal and row.axis == "h"
        assert row.run == ((355.0, 715.0), (365.0, 715.0))
        assert row.box[0] == 360.0 and row.box[1] == 715.0
        assert row.box[2] > 360.0 and row.box[3] == 725.0
        svg = render_svg(
            plan, book, page_box=k1.PAGE_BOX, title="", scale=4.0, delivery_wires=wires
        )
        root = ET.fromstring(svg)
        polys = [
            element for element in root.iter()
            if element.tag.endswith("polyline")
            and element.get("data-delivery-wire") == "HOST_OUT"
        ]
        assert len(polys) == 1
        assert polys[0].get("points") == "1420.000,440.000 1460.000,440.000"
        texts = [
            element for element in root.iter()
            if element.tag.endswith("text") and (element.text or "") == "HOST_OUT"
        ]
        assert len(texts) == 1
        text = texts[0]
        assert text.get("text-anchor") == "start"
        assert float(text.get("x")) == pytest.approx(360.0 * 4.0)
        assert float(text.get("y")) == pytest.approx((825.0 - 715.0) * 4.0 - 3.0 * 4.0)
        assert text.get("font-size") == f"{RENDER_TEXT_PX * 4.0:g}"
        rects = [
            element for element in root.iter()
            if element.tag.endswith("rect") and element.get("stroke") == "#1d4ed8"
        ]
        assert len(rects) == 1
        rect = rects[0]
        assert float(rect.get("x")) == pytest.approx(row.box[0] * 4.0)
        assert float(rect.get("y")) == pytest.approx((825.0 - row.box[3]) * 4.0)
        assert float(rect.get("width")) == pytest.approx((row.box[2] - row.box[0]) * 4.0)
        assert float(rect.get("height")) == pytest.approx((row.box[3] - row.box[1]) * 4.0)
        static_centre_x = ((label.bbox[0] + label.bbox[2]) / 2.0) * 4.0
        assert all(abs(float(element.get("x")) - static_centre_x) > 1.0 for element in texts)
        assert "delivery projection: 1 delivery wire(s)" in svg


def test_k6b_delivery_wires_dedupe_plan_segments_and_rows(k6_delivered, book):
    from xml.etree import ElementTree as ET
    from boardwise.core.changeplan import PlanDrawWire
    from boardwise.engines.svgpreview import (
        _delivery_carriers,
        _label_carrier_row,
        render_svg,
    )

    for arm in ("t0", "t1"):
        entry = k6_delivered[arm]
        plan = entry["plan"]
        wires = entry["wires"]
        label = next(item for item in plan.labels if item.net == "HOST_OUT")
        host = next(wire for wire in wires if wire.net == "HOST_OUT")
        extras = _delivery_carriers(plan, wires)
        assert extras == [("HOST_OUT", ((355.0, 715.0), (365.0, 715.0)))]
        segment = plan.segments[0]
        segment_copy = PlanDrawWire(net=segment.net, points=list(segment.points))
        kwargs = dict(page_box=k1.PAGE_BOX, title="", scale=4.0)
        delivered = render_svg(plan, book, delivery_wires=[host], **kwargs)
        assert delivered == render_svg(plan, book, delivery_wires=wires, **kwargs)
        assert delivered == render_svg(
            plan, book,
            delivery_wires=[host, host, segment_copy, host, *wires],
            **kwargs,
        )
        root = ET.fromstring(delivered)
        polys = [
            element for element in root.iter()
            if element.tag.endswith("polyline") and element.get("data-delivery-wire")
        ]
        assert len(polys) == 1 and polys[0].get("data-delivery-wire") == "HOST_OUT"
        texts = [
            element for element in root.iter()
            if element.tag.endswith("text") and (element.text or "") == label.text
        ]
        assert len(texts) == 1
        assert len(_label_carrier_row(plan, label, [host, host, wires[-1]])) == 1


def test_k6b_delivery_wires_enter_no_page_box_frame(k6_delivered, book):
    from xml.etree import ElementTree as ET
    from boardwise.core.changeplan import PlanDrawWire
    from boardwise.core.layoutplan import LayoutPlan
    from boardwise.engines.svgpreview import _content_box, render_svg

    plan = k6_delivered["t0"]["plan"]
    far = PlanDrawWire(net="HOST_OUT", points=[(2000.0, 2000.0), (2010.0, 2000.0)])
    base = _content_box(plan, book)
    with_far = _content_box(plan, book, delivery_wires=[far])
    assert with_far[2] == pytest.approx(2050.0)
    assert with_far[3] == pytest.approx(2040.0)
    assert with_far[0] == base[0] and with_far[1] == base[1]
    assert base[2] < with_far[2] and base[3] < with_far[3]
    svg = render_svg(plan, book, page_box=None, title="", scale=1.0, delivery_wires=[far])
    root = ET.fromstring(svg)
    assert float(root.get("width")) >= with_far[2] - with_far[0]
    assert float(root.get("height")) >= with_far[3] - with_far[1]
    assert any(
        element.tag.endswith("polyline") and element.get("data-delivery-wire") == "HOST_OUT"
        for element in root.iter()
    )
    wire = PlanDrawWire(net="HOST_OUT", points=[(355.0, 715.0), (365.0, 715.0)])
    empty = LayoutPlan()
    assert _content_box(empty, book) == (-40.0, -40.0, 40.0, 40.0)
    assert _content_box(empty, book, delivery_wires=[wire]) == (315.0, 675.0, 405.0, 755.0)
    minimal = render_svg(
        empty, book, page_box=None, title="", scale=1.0, delivery_wires=[wire]
    )
    minimal_root = ET.fromstring(minimal)
    assert float(minimal_root.get("width")) >= 90.0
    assert float(minimal_root.get("height")) >= 80.0


def test_k6b_centered_row_reuses_drawapply_stub_name_row(monkeypatch, book):
    from xml.etree import ElementTree as ET
    from boardwise.core.changeplan import PlanDrawWire
    from boardwise.core.layoutplan import LayoutLabel, LayoutPlan
    from boardwise.core.textmetrics import WIRE_NAME_ROW, wire_name_row
    from boardwise.engines import drawapply as da
    from boardwise.engines import svgpreview as sp

    wire = PlanDrawWire(net="HOST_OUT", points=[(355.0, 715.0), (365.0, 715.0)])

    def make(model: str) -> LayoutPlan:
        label = LayoutLabel(
            net="HOST_OUT", text="HOST_OUT", bbox=(481.5, 710.5, 544.5, 719.5),
            x=355.0, y=715.0, row_model=model,
        )
        return LayoutPlan(labels=[label])

    centered_plan = make("centered")
    anchored_plan = make("anchored")
    calls = []
    original = da._stub_name_row

    def spy(run, text, row_model="anchored"):
        calls.append((run, text, row_model))
        return original(run, text, row_model)

    monkeypatch.setattr(da, "_stub_name_row", spy)
    centered = sp._label_carrier_row(centered_plan, centered_plan.labels[0], [wire])
    assert len(centered) == 1 and len(calls) == 1
    run, text, model = calls[0]
    assert isinstance(run, da._StubRun)
    assert run.points == ((355.0, 715.0), (365.0, 715.0))
    assert text == "HOST_OUT" and model == "centered"
    expected = original(run, "HOST_OUT", "centered")
    assert tuple(centered[0].box) == tuple(expected)
    assert centered[0].horizontal
    assert centered[0].run == ((355.0, 715.0), (365.0, 715.0))
    anchored = sp._label_carrier_row(anchored_plan, anchored_plan.labels[0], [wire])
    assert len(anchored) == 1 and len(calls) == 1
    anchored_box = wire_name_row([(355.0, 715.0), (365.0, 715.0)], "HOST_OUT").box
    assert tuple(anchored[0].box) == tuple(anchored_box)
    assert centered[0].box[1] == pytest.approx(anchored[0].box[1] - WIRE_NAME_ROW / 2.0)
    svg = sp.render_svg(
        centered_plan, book, page_box=k1.PAGE_BOX, title="", scale=1.0,
        delivery_wires=[wire],
    )
    root = ET.fromstring(svg)
    texts = [
        element for element in root.iter()
        if element.tag.endswith("text") and (element.text or "") == "HOST_OUT"
    ]
    assert len(texts) == 1 and texts[0].get("text-anchor") == "start"
    assert float(texts[0].get("x")) == pytest.approx(expected[0])
    assert float(texts[0].get("y")) == pytest.approx((825.0 - expected[1]) - 3.0)
    rects = [
        element for element in root.iter()
        if element.tag.endswith("rect") and element.get("stroke") == "#1d4ed8"
    ]
    assert len(rects) == 1
    assert float(rects[0].get("y")) == pytest.approx(825.0 - expected[3])


def test_k6b_invalid_delivery_wires_are_rejected_by_name(k6_delivered, book):
    from boardwise.core.changeplan import PlanDrawWire
    from boardwise.engines.svgpreview import _label_carrier_row, render_svg

    plan = k6_delivered["t0"]["plan"]

    def wire(net="HOST_OUT", points=None):
        return PlanDrawWire(
            net=net,
            points=[(355.0, 715.0), (365.0, 715.0)] if points is None else points,
        )

    empty_net = r"delivery_wires\[0\]\.net must be a non-empty string"
    short_points = r"delivery_wires\[0\]\.points must contain at least 2 points, got "
    bad_point = r"delivery_wires\[0\]\.points\[1\] must be a finite \(x, y\) pair"
    cases = [
        ([wire(net="")], empty_net),
        ([wire(net="   ")], empty_net),
        ([wire(net=123)], empty_net),
        ([wire(points=[(355.0, 715.0)])], short_points + "1"),
        ([wire(points=[])], short_points + "0"),
        ([wire(points=[(355.0, 715.0), (float("inf"), 715.0)])], bad_point),
        ([wire(points=[(355.0, 715.0), (float("nan"), 715.0)])], bad_point),
        ([wire(points=[(355.0, 715.0), (1.0, 2.0, 3.0)])], bad_point),
        ([wire(points=[(355.0, 715.0), "bad"])], bad_point),
        ([wire(points=[(355.0, 715.0), (True, 715.0)])], bad_point),
        ([wire(points=123)], r"delivery_wires\[0\]\.points must be a sequence of at least 2 points"),
        ([object()], r"delivery_wires\[0\] must be a PlanDrawWire with net and points"),
        ("not-a-sequence", r"delivery_wires must be a sequence of PlanDrawWire, got str"),
        (None, r"delivery_wires must be a sequence of PlanDrawWire, got NoneType"),
        (wire(), r"delivery_wires must be a sequence of PlanDrawWire, got PlanDrawWire"),
    ]
    for delivery_wires, pattern in cases:
        before = json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True)
        with pytest.raises(ValueError, match=pattern):
            render_svg(
                plan, book, page_box=k1.PAGE_BOX, delivery_wires=delivery_wires
            )
        assert json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True) == before
    with pytest.raises(ValueError, match=empty_net):
        _label_carrier_row(plan, plan.labels[0], [wire(net="   ")])


def test_k6b_projection_does_not_mutate_layout_plan_or_wires(k6_delivered, book):
    from boardwise.engines.svgpreview import (
        _delivery_carriers,
        _label_carrier_row,
        render_svg,
    )

    for arm in ("t0", "t1"):
        entry = k6_delivered[arm]
        plan = entry["plan"]
        wires = entry["wires"]
        before = json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True)
        geometry = plan.geometry_sha256()
        segments = [(segment.net, [tuple(p) for p in segment.points]) for segment in plan.segments]
        labels = [
            (label.net, label.text, label.x, label.y, tuple(label.bbox), label.row_model)
            for label in plan.labels
        ]
        wire_snapshot = [
            (wire.net, [tuple(p) for p in wire.points], wire.from_pin, wire.purpose)
            for wire in wires
        ]
        delivered = render_svg(
            plan, book, page_box=k1.PAGE_BOX, title="", scale=4.0, delivery_wires=wires
        )
        _delivery_carriers(plan, wires)
        for label in plan.labels:
            _label_carrier_row(plan, label, wires)
        assert json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True) == before
        assert plan.geometry_sha256() == geometry
        assert [
            (segment.net, [tuple(p) for p in segment.points]) for segment in plan.segments
        ] == segments
        assert [
            (label.net, label.text, label.x, label.y, tuple(label.bbox), label.row_model)
            for label in plan.labels
        ] == labels
        assert [
            (wire.net, [tuple(p) for p in wire.points], wire.from_pin, wire.purpose)
            for wire in wires
        ] == wire_snapshot
        assert len(plan.segments) == 9 and len(plan.labels) == 1
        assert delivered.count('data-delivery-wire="HOST_OUT"') == 1


def test_k6b_t3_module_plan_rejection_is_preserved(k6_review, k6_replay_module, book):
    t3 = k6_review["t3"]
    assert t3["arm"] == "t3" and t3["status"] == "rejected"
    assert t3["errorType"] == "DrawPlanError"
    message = t3["message"]
    assert message.startswith(
        "543I: every visible `native` name must print on the conductor that carries it"
    )
    assert "net OUT: the visible name at (305, 630)" in message
    assert "not on the y 625..630 run of wire[7] that carries it" in message
    assert "net OUT: the visible name at (420, 630)" in message
    assert "not on the y 625..630 run of wire[9] that carries it" in message
    fresh = k6_replay_module.t3_rejection(book)
    assert fresh == t3


def test_k6b_saved_review_matches_fresh_replay(k6_review):
    saved = json.loads(K6_REVIEW_PATH.read_text(encoding="utf-8"))
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/k6-review.json")
    assert saved["schema"] == "boardwise.717k-k6-review/1"
    assert saved["baseline"]["head"] == "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
    assert k6_review["schema"] == saved["schema"]
    for key in ("method", "contractChecks", "limitations"):
        assert saved[key] == k6_review[key], key
    # Baseline: drawcompiler/svgpreview/drawapply are historical byte pins
    # (checkout-eol sensitive), and the edited test file is live provenance;
    # everything else must still match exactly.
    saved_baseline = dict(saved["baseline"])
    fresh_baseline = dict(k6_review["baseline"])
    for key in (
        "drawcompilerSha256", "svgpreviewSha256", "drawapplySha256",
        "testFileSha256",
    ):
        saved_baseline.pop(key)
        fresh_baseline.pop(key)
    assert saved_baseline == fresh_baseline
    assert (
        saved["baseline"]["drawcompilerSha256"]
        == HISTORICAL_717I_DRAWCOMPILER_SHA256
    )
    assert (
        saved["baseline"]["svgpreviewSha256"]
        == HISTORICAL_717K_SVGPREVIEW_SHA256
    )
    assert saved["baseline"]["testFileSha256"] == hashlib.sha256(
        _historical_checkout_bytes("tests/test_717k_rc_mechanism_experiment.py")
    ).hexdigest()
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawcompiler.py",
        HISTORICAL_717I_DRAWCOMPILER_SHA256,
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/svgpreview.py",
        HISTORICAL_717K_SVGPREVIEW_SHA256,
    )
    _assert_historical_source_sha256(
        "src/boardwise/engines/drawapply.py",
        saved["baseline"]["drawapplySha256"],
    )
    for key, path in {
        "k1ReplaySha256": K6_DIR / "k1_replay.py",
        "k5ReviewSha256": K6_DIR / "k5-review.json",
    }.items():
        assert saved["baseline"][key] == hashlib.sha256(path.read_bytes()).hexdigest()
    # t3: only message/planGeometry changed with the engine; structure equal.
    saved_t3 = {
        key: value for key, value in saved["t3"].items()
        if key not in ("message", "planGeometrySha256")
    }
    fresh_t3 = {
        key: value for key, value in k6_review["t3"].items()
        if key not in ("message", "planGeometrySha256")
    }
    assert saved_t3 == fresh_t3
    assert "543I" in saved["t3"]["message"]
    assert "543I" in k6_review["t3"]["message"]
    _assert_hex64(saved["t3"]["planGeometrySha256"])
    _assert_hex64(k6_review["t3"]["planGeometrySha256"])
    # Arms: strip only engine-derived geometry/SVG fields; every other field
    # (host wire, rows, delivery facts, wire counts) must still match exactly.
    for arm in ("t0", "t1"):
        saved_row = copy.deepcopy(saved["arms"][arm])
        fresh_row = copy.deepcopy(k6_review["arms"][arm])
        for row in (saved_row, fresh_row):
            row.pop("planGeometrySha256")
            for key in ("bytes", "sha256", "matchesK5SavedSvg"):
                row["defaultSvg"].pop(key)
            for key in ("bytes", "sha256"):
                row["deliverySvg"].pop(key)
        assert saved_row == fresh_row, arm
    for arm in ("t0", "t1"):
        row = saved["arms"][arm]
        assert row["hostOutWire"]["net"] == "HOST_OUT"
        assert row["hostOutWire"]["points"] == [[355.0, 715.0], [365.0, 715.0]]
        assert row["hostOutWire"]["fromPin"] == "J1.2"
        assert row["suppliedDeliveryWireCount"] == 10
        assert row["projectedDeliveryWireCount"] == 1
        assert row["duplicateDeliveryWireCount"] == 9
        assert len(row["hostOutRows"]) == 1
        assert row["hostOutRows"][0]["axis"] == "h"
        assert row["hostOutRows"][0]["box"][0] == 360.0
        assert row["defaultSvg"]["matchesK5SavedSvg"] is True
        assert row["dedupeRenderEqualsDelivery"] is True
        assert row["layoutPlanUnchanged"] is True
        facts = row["deliverySvg"]["facts"]
        assert facts["deliveryPolylines"] == [
            {"net": "HOST_OUT", "points": "1420.000,440.000 1460.000,440.000"}
        ]
        assert len(facts["hostOutTexts"]) == 1
        assert facts["hostOutTexts"][0]["text-anchor"] == "start"
        assert len(facts["labelRects"]) == 1
    checks = saved["contractChecks"]
    assert checks["centeredReusesStubNameRow"] is True
    assert len(checks["invalidInputsRejected"]) == 3
    assert checks["noPageBoxFrameIncludesDeliveryWire"] is True


def test_k6b_delivery_render_manifest_and_files_match_fresh_svg(
    k6_delivered, k6_review, book
):
    from boardwise.engines.svgpreview import render_svg
    from xml.etree import ElementTree as ET

    manifest = json.loads(
        (K6_RENDERS_DIR / "manifest.json").read_text(encoding="utf-8")
    )
    saved_review = json.loads(K6_REVIEW_PATH.read_text(encoding="utf-8"))
    assert manifest["schema"] == "boardwise.717k-k6-renders/1"
    assert manifest["diagnosticOnly"] is True
    assert manifest["status"] == "diagnostic-preview-unverified"
    _assert_frozen_fixture_blob("tests/fixtures/rc_replay/renders/k6/manifest.json")
    assert manifest["t3Rejection"] == saved_review["t3"]
    assert k6_review["t3"]["arm"] == saved_review["t3"]["arm"] == "t3"
    assert k6_review["t3"]["status"] == saved_review["t3"]["status"]
    assert "543I" in k6_review["t3"]["message"]
    _assert_hex64(k6_review["t3"]["planGeometrySha256"])
    settings = manifest["renderSettings"]
    assert settings["qtPlatform"] == "offscreen"
    assert settings["fontFamily"] == "Arial"
    assert len(settings["loadedFontFiles"]) == 4
    assert settings["scale"] == 4.0
    assert settings["pageBox"] == list(k1.PAGE_BOX)
    assert settings["pixelSize"] == [4680, 3300]
    assert settings["deliveryOption"] == "delivery_wires=module_plan.change.draw_wires"
    assert set(manifest["arms"]) == {"t0", "t1"}
    for arm in ("t0", "t1"):
        entry = k6_delivered[arm]
        plan = entry["plan"]
        wires = entry["wires"]
        row = manifest["arms"][arm]
        assert (
            row["planGeometrySha256"]
            == saved_review["arms"][arm]["planGeometrySha256"]
        )
        assert (
            plan.geometry_sha256()
            == k6_review["arms"][arm]["planGeometrySha256"]
        )
        _assert_hex64(row["planGeometrySha256"])
        assert row["hostOutWire"]["points"] == [[355.0, 715.0], [365.0, 715.0]]
        assert row["hostOutRow"]["box"] == k6_review["arms"][arm]["hostOutRows"][0]["box"]
        assert row["hostOutRow"]["axis"] == "h"
        assert row["svgFacts"]["deliveryPolylines"] == [
            {"net": "HOST_OUT", "points": "1420.000,440.000 1460.000,440.000"}
        ]
        files = row["files"]
        for kind in ("svg", "png", "wires"):
            path = K6_RENDERS_DIR / files[kind]["path"]
            assert path.is_file()
            assert files[kind]["sha256"] == k5.file_sha256(path)
            assert files[kind]["bytes"] == path.stat().st_size
            _assert_frozen_fixture_blob(
                "tests/fixtures/rc_replay/renders/k6/" + files[kind]["path"]
            )
        saved_svg = (K6_RENDERS_DIR / files["svg"]["path"]).read_text(encoding="utf-8")
        assert saved_svg.lstrip().startswith("<svg")
        ET.fromstring(saved_svg)
        fresh_svg = render_svg(
            plan, book, page_box=k1.PAGE_BOX, title="", scale=k5.RENDER_SCALE,
            delivery_wires=wires,
        )
        assert fresh_svg.lstrip().startswith("<svg")
        ET.fromstring(fresh_svg)
        assert (
            render_svg(
                plan, book, page_box=k1.PAGE_BOX, title="",
                scale=k5.RENDER_SCALE, delivery_wires=wires,
            )
            == fresh_svg
        )
        png_bytes = (K6_RENDERS_DIR / files["png"]["path"]).read_bytes()
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        assert int.from_bytes(png_bytes[16:20], "big") == files["png"]["width"] == 4680
        assert int.from_bytes(png_bytes[20:24], "big") == files["png"]["height"] == 3300
        assert len(png_bytes) > 10000
