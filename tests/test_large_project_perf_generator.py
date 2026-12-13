"""B07 — the synthetic large-project generator is deterministic and self-describing.

Scope of this test, deliberately narrow (任务书 §4): the small tier's
board/page/PCB **counts**, and that the same input produces the same archive
SHA twice. It never reads a real EasyEDA project, never runs ``checkup`` and
never asserts a performance number — a timing assertion on a shared CI host is
a broken test, so the readings live in ``evidence/large-project-b07/`` instead.

The generator is the whole point of B07 being reproducible: if the bytes of the
input move, every archived measurement stops meaning anything, so the SHA
repeatability here is the guard that makes ``baseline.json`` revisitable.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import zipfile
from pathlib import Path

import pytest

from tools.perf_large_project import (
    _COUNTER_SITES,
    GENERATOR_VERSION,
    _measurement_status,
    TIERS,
    build_project,
    census,
    write_archive,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# scale: the counts a reader would check by opening the archive
# --------------------------------------------------------------------------


def test_the_small_tier_declares_exactly_one_board_three_pages_and_one_pcb(tmp_path):
    text = build_project(boards=1, pages_per_board=3)
    counts = census(text)

    assert counts["boards"] == 1
    assert counts["pages"] == 3
    assert counts["pcbs"] == 1, "one PCB per board, and this tier is one board"
    assert counts["symbols"] >= 1, "the pages need a part library to point at"


def test_the_two_archived_scales_are_the_documented():
    """TIERS is the 任务书's scale table: 3×24 = 72 pages, 14×5 = 70 pages."""
    by_name = {name: (boards, pages) for name, boards, pages in TIERS}

    assert by_name["one"] == (1, 5)
    assert by_name["three"] == (3, 24)
    assert by_name["fourteen"] == (14, 5)
    assert by_name["three"][0] * by_name["three"][1] == 72
    assert by_name["fourteen"][0] * by_name["fourteen"][1] == 70


def test_a_multi_board_tier_carries_one_pcb_per_board():
    counts = census(build_project(boards=3, pages_per_board=4))

    assert (counts["boards"], counts["pcbs"], counts["pages"]) == (3, 3, 12)


def test_the_generator_refuses_a_scale_it_cannot_build():
    with pytest.raises(ValueError):
        build_project(boards=0, pages_per_board=5)
    with pytest.raises(ValueError):
        build_project(boards=2, pages_per_board=0)


# --------------------------------------------------------------------------
# determinism: same input -> same bytes
# --------------------------------------------------------------------------


def test_the_same_input_stream_is_byte_identical_twice():
    first = build_project(boards=2, pages_per_board=3)
    second = build_project(boards=2, pages_per_board=3)

    assert first == second


def test_the_archive_sha_repeats_across_two_writes_and_two_paths(tmp_path):
    text = build_project(boards=1, pages_per_board=3)
    first = tmp_path / "a.epro2"
    second = tmp_path / "nested" / "b.epro2"

    sha_first = write_archive(first, text)
    sha_second = write_archive(second, text)

    assert sha_first == sha_second
    assert _sha(first) == sha_first, "the returned digest must be the file's digest"
    assert first.read_bytes() == second.read_bytes(), "the path must not enter the bytes"


def test_a_different_scale_moves_the_sha(tmp_path):
    small = write_archive(tmp_path / "small.epro2", build_project(boards=1, pages_per_board=3))
    large = write_archive(tmp_path / "large.epro2", build_project(boards=1, pages_per_board=4))

    assert small != large


def test_the_zip_timestamps_and_order_are_fixed(tmp_path):
    """A wall-clock timestamp in the archive would make every SHA meaningless."""
    target = tmp_path / "fixed.epro2"
    write_archive(target, build_project(boards=1, pages_per_board=3))

    with zipfile.ZipFile(target) as archive:
        infos = archive.infolist()

    assert [info.filename for info in infos] == ["project2.json", "proj.epru"]
    assert {info.date_time for info in infos} == {(1980, 1, 1, 0, 0, 0)}


def test_the_archive_is_a_readable_epro2_with_one_epru_stream(tmp_path):
    target = tmp_path / "readable.epro2"
    write_archive(target, build_project(boards=1, pages_per_board=2))

    with zipfile.ZipFile(target) as archive:
        members = archive.namelist()
        stream = archive.read("proj.epru").decode("utf-8")

    assert "proj.epru" in members
    assert json.loads(zipfile.ZipFile(target).read("project2.json").decode("utf-8"))["title"]
    assert stream.count("DOCHEAD") >= 1
    assert stream.endswith("\n")


def test_the_generator_version_is_pinned():
    """Every measurement records this string; two baselines compare only when it matches."""
    assert GENERATOR_VERSION == "b07-perfgen/1"


def test_every_counter_site_is_a_real_unique_callable_anchor():
    """The metering anchors must be importable and named without collisions.

    In particular the page-attribution anchor is the CLI binding used by the
    caller, and the PCB unit anchor includes the runner's actual private entry;
    a typo here would silently turn a real call into a meaningless zero.
    """
    labels = []
    for module_name, attribute, label in _COUNTER_SITES:
        module = importlib.import_module(module_name)
        assert callable(getattr(module, attribute, None)), (module_name, attribute)
        labels.append(label)
    assert len(labels) == len(set(labels))
    assert "cli.page_attribution_from_archive" in labels
    assert "pcbreview._review_units" in labels


def test_a_worker_failure_envelope_is_not_a_measured_review():
    """A JSON failure receipt is not evidence that checkup produced a report."""
    assert _measurement_status({"failure": "ConfigError: relative home"}, False) == "failed"
    assert _measurement_status(None, False) == "failed"
    assert _measurement_status({"exitCode": 1}, False) == "measured"
    assert _measurement_status({"exitCode": 3}, False) == "measured"
    assert _measurement_status({"exitCode": 1}, True) == "aborted"
