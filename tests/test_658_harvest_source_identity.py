"""Task 658 — the harvest's **source identity and order** (643A-5 / 643A-7).

643A-5: ``LocalProject.project_uuid`` was read by the parser and never looked at
by the harvest (0 occurrences in ``engines/harvest.py``). Copying one project to
another file name therefore made it "two boards": the copy's designators joined
the same entries, so the shelf grew a second, phantom history (``R1@old`` /
``R1@new``) for parts that were placed once. Listing one path twice repeated the
same way — a duplicate ``library.sources`` label.

643A-7: which side of a disagreement is *kept* was decided by the order the
operator typed ``--sources``. ``A,B`` and ``B,A`` produced different bytes, a
different kept MPN/value and a differently-phrased conflict list.

The fix is deliberately narrow and lives in two places:

* the harvest walks its sources in **stable order** (:func:`source_label`), so
  "keep the first value" stops meaning "keep whatever was typed first";
* a source whose **non-empty ``projectUuid``** was already harvested is a
  *copy* of that project. Same harvested content → not merged, recorded as
  ``duplicate_of``; different content → not merged either, and the disagreement
  is named in ``skipped_reason`` and ``conflicts``. A board without a uuid
  (``.epro2`` exports) keeps the old merge path exactly: no uuid is ever
  inferred from a title or a path.

The tests are end-to-end through the public ``harvest`` on synthetic boards (a
``LocalProject`` returned by a monkeypatched ``load_board_source``, so no fixture
file is touched and no real project is read).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import boardwise.engines.harvest as harvest_module
from boardwise.core.parts import library_to_json
from boardwise.engines.harvest import harvest
from boardwise.parsers.board_source import (
    LocalDevice,
    LocalLibraryDocument,
    LocalPlacement,
    LocalProject,
    LocalProjectError,
)

#: The footprint documents of the synthetic boards: uuid -> library spelling.
FOOTPRINTS = {"fp-r0402": "R0402", "fp-c0402": "C0402"}


def _device(
    uuid: str,
    *,
    lcsc: str | None,
    mpn: str,
    value: str,
    footprint_uuid: str = "fp-r0402",
    designator: str = "R",
    title: str = "Res_0603",
    library_key: str | None = None,
) -> LocalDevice:
    """One library device; ``lcsc=None`` means the attribute is absent."""
    key = library_key or uuid
    attributes = {
        "Manufacturer Part": mpn,
        "Value": value,
        "Footprint": footprint_uuid,
        "Designator": designator,
    }
    if lcsc is not None:
        attributes["Supplier Part"] = lcsc
    return LocalDevice(
        uuid=uuid,
        title=title,
        display_title=title,
        library_doc_uuid=f"libdoc-{key}",
        library_uuid=f"lib-{key}",
        attributes=attributes,
    )


def _project(
    name: str,
    devices: list[LocalDevice],
    placements: list[tuple[str, str]],
    *,
    uuid: str = "",
    title: str | None = None,
) -> LocalProject:
    """A board model. ``path`` is filled in by the loader (see ``boards``)."""
    documents = {
        doc_uuid: LocalLibraryDocument(uuid=doc_uuid, title=doc_title, doc_type=2)
        for doc_uuid, doc_title in FOOTPRINTS.items()
    }
    return LocalProject(
        path=f"/synthetic/{name}.eprj2",
        name=title if title is not None else name,
        project_uuid=uuid,
        kind="eprj2-local",
        library_docs=documents,
        devices={device.uuid: device for device in devices},
        placements=[
            LocalPlacement(designator=designator, device_uuid=device_uuid)
            for designator, device_uuid in placements
        ],
    )


@pytest.fixture
def boards(monkeypatch):
    """``{file name: LocalProject}`` — a board is reachable by its file name.

    The board's own ``path`` is rewritten to the resolved argument, so the
    provenance label the entry records and the label the harvest sorts on are
    the same string — otherwise the two would silently differ and an ordering
    test would be measuring nothing.
    """
    projects: dict[str, LocalProject] = {}

    def load(path):
        name = Path(path).name
        if name not in projects:
            raise LocalProjectError(f"no synthetic board named {name!r}")
        project = projects[name]
        project.path = str(Path(path).resolve())
        return project

    monkeypatch.setattr(harvest_module, "load_board_source", load)
    return projects


def _json_bytes(result) -> bytes:
    """The artifact as it would be written: the bytes a rerun must reproduce."""
    return json.dumps(
        library_to_json(result.library), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")


def _report(result, board: str):
    """The report for a board stem (reports are not in argument order any more)."""
    for report in result.sources:
        if report.board == board:
            return report
    raise AssertionError(f"no report for {board!r}: {[s.board for s in result.sources]}")


# ---------------------------------------------------------------------------
# 643A-5 — one project, two file names, one physical history
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_a_renamed_copy_is_one_project_not_two(boards, order):
    """A copied project must not grow a second phantom designator history."""
    for name in ("a", "b"):
        boards[f"{name}.eprj2"] = _project(
            name,
            devices=[
                _device(
                    "dev-r1",
                    lcsc="C1000",
                    mpn="MPN-R1",
                    value="10kΩ",
                    library_key="shared",
                )
            ],
            placements=[("R1", "dev-r1")],
            uuid="uuid-copied",
        )

    result = harvest([f"src658/{name}.eprj2" for name in order])

    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    # One placement on one project: exactly one history, named after the
    # representative source — whichever order the operator typed.
    assert entry.provenance.designators == ["R1@a"]
    assert entry.provenance.source == "src658/a.eprj2"
    # The copy never reaches the shelf's source list.
    assert result.library.sources == ["src658/a.eprj2"]
    assert result.conflicts == []

    # The copy is disclosed as a copy, and its own report says so.
    copy = _report(result, "b")
    assert copy.project_uuid == "uuid-copied"
    assert copy.duplicate_of == "src658/a.eprj2"
    assert copy.skipped_reason
    assert "uuid-copied" in copy.skipped_reason
    assert _report(result, "a").duplicate_of == ""
    # The count of contributing boards excludes the copy.
    assert any(line.startswith("skip b:") for line in result.report)
    assert any("1 board(s)" in line for line in result.report)


def test_a_renamed_copy_produces_the_same_bytes_either_way(boards):
    """Both argument orders have to converge on one artifact."""
    for name in ("a", "b"):
        boards[f"{name}.eprj2"] = _project(
            name,
            devices=[
                _device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ"),
            ],
            placements=[("R1", "dev-r1"), ("R2", "dev-r1")],
            uuid="uuid-copied",
        )

    forward = harvest(["src658/a.eprj2", "src658/b.eprj2"])
    backward = harvest(["src658/b.eprj2", "src658/a.eprj2"])

    assert _json_bytes(forward) == _json_bytes(backward)
    assert list(forward.conflicts) == list(backward.conflicts)
    assert [s.board for s in forward.sources] == [s.board for s in backward.sources]


def test_the_content_digest_ignores_the_file_name(boards):
    """The digest is a property of the board's content, not of its path."""
    boards["a.eprj2"] = _project(
        "a",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-copied",
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-copied",
    )
    boards["other.eprj2"] = _project(
        "other",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="22kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-copied",
    )

    same = harvest(["src658/a.eprj2", "src658/b.eprj2"])
    a_digest = _report(same, "a").content_digest
    b_digest = _report(same, "b").content_digest
    assert a_digest and a_digest == b_digest

    differs = harvest(["src658/a.eprj2", "src658/other.eprj2"])
    assert _report(differs, "other").content_digest != a_digest


# ---------------------------------------------------------------------------
# 643A-5 — same uuid, different content: disclosed, never merged, never silent
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_two_different_boards_claiming_one_uuid_are_refused(boards, order):
    """Same uuid, divergent content: neither merged nor quietly overwritten."""
    boards["a.eprj2"] = _project(
        "a",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-A", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-diverged",
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-B", value="22kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-diverged",
    )

    result = harvest([f"src658/{name}.eprj2" for name in order])

    # The representative (stable first) is harvested; the other is not merged in.
    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    assert entry.mpn == "MPN-A"
    assert entry.value == "10kΩ"
    assert entry.provenance.designators == ["R1@a"]

    # The disagreement is disclosed — uuid and both sources named.
    assert len(result.conflicts) == 1, result.conflicts
    line = result.conflicts[0]
    assert "uuid-diverged" in line
    assert "src658/a.eprj2" in line and "src658/b.eprj2" in line
    refused = _report(result, "b")
    assert refused.skipped_reason
    assert "uuid-diverged" in refused.skipped_reason
    assert "src658/a.eprj2" in refused.skipped_reason
    assert any("uuid-diverged" in text for text in result.report)


def test_one_uuid_two_contents_concludes_the_same_either_way(boards):
    """The refused/kept split must not depend on the argument order."""
    boards["a.eprj2"] = _project(
        "a",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-A", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-diverged",
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-B", value="22kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-diverged",
    )

    forward = harvest(["src658/a.eprj2", "src658/b.eprj2"])
    backward = harvest(["src658/b.eprj2", "src658/a.eprj2"])

    assert _json_bytes(forward) == _json_bytes(backward)
    assert list(forward.conflicts) == list(backward.conflicts)
    assert [s.board for s in forward.sources] == [s.board for s in backward.sources]


def test_the_digest_sees_harvest_facts_beyond_the_entries(boards):
    """A board that leaves a library device unplaced is not "the same content"."""
    devices = [_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ")]
    boards["a.eprj2"] = _project(
        "a", devices=devices, placements=[("R1", "dev-r1")], uuid="uuid-diverged"
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[*devices, _device("dev-spare", lcsc="C1001", mpn="MPN-SPARE", value="1kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-diverged",
    )

    result = harvest(["src658/a.eprj2", "src658/b.eprj2"])

    assert _report(result, "a").content_digest != _report(result, "b").content_digest
    assert _report(result, "b").skipped_reason
    assert len(result.conflicts) == 1


# ---------------------------------------------------------------------------
# The identity gate is the uuid — never a digest alone, never a title or path
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_different_uuids_with_identical_content_still_merge(boards, order):
    """Same content but two projects: two boards, not one. Only the uuid gates."""
    for name in ("a", "b"):
        boards[f"{name}.eprj2"] = _project(
            name,
            devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ")],
            placements=[("R1", "dev-r1")],
            uuid=f"uuid-{name}",
        )

    result = harvest([f"src658/{name}.eprj2" for name in order])

    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    assert sorted(entry.provenance.designators) == ["R1@a", "R1@b"]
    assert result.library.sources == ["src658/a.eprj2", "src658/b.eprj2"]
    assert all(not report.skipped_reason for report in result.sources)
    assert all(not report.duplicate_of for report in result.sources)
    assert result.conflicts == []


def test_a_board_without_a_uuid_keeps_the_old_merge(boards):
    """``.epro2``-style boards carry no uuid: nothing is inferred from the title."""
    boards["e1.eprj2"] = _project(
        "e1",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-FIRST", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        title="the same title",
    )
    boards["e2.eprj2"] = _project(
        "e2",
        devices=[_device("dev-r2", lcsc="C1000", mpn="MPN-SECOND", value="22kΩ")],
        placements=[("U1", "dev-r2")],
        title="the same title",
    )

    result = harvest(["src658/e1.eprj2", "src658/e2.eprj2"])

    assert [report.project_uuid for report in result.sources] == ["", ""]
    # Both boards are harvested and merged: the old cross-board path, unchanged.
    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    assert sorted(entry.provenance.designators) == ["R1@e1", "U1@e2"]
    assert entry.mpn == "MPN-FIRST"
    assert entry.value == "10kΩ"
    for field_name, kept, other in (
        ("mpn", "MPN-FIRST", "MPN-SECOND"),
        ("value", "10kΩ", "22kΩ"),
    ):
        lines = [line for line in result.conflicts if f" {field_name} " in line]
        assert len(lines) == 1, result.conflicts
        assert kept in lines[0] and other in lines[0]
    assert result.library.sources == ["src658/e1.eprj2", "src658/e2.eprj2"]
    assert all(report.duplicate_of == "" for report in result.sources)
    assert all(not report.skipped_reason for report in result.sources)


def test_a_path_listed_twice_without_a_uuid_stays_idempotent(boards):
    """The pre-existing repeat a path behaviour: one history, same bytes."""
    boards["e1.eprj2"] = _project(
        "e1",
        devices=[_device("dev-r1", lcsc="C1000", mpn="MPN-R1", value="10kΩ")],
        placements=[("R1", "dev-r1"), ("R2", "dev-r1")],
    )

    once = harvest(["src658/e1.eprj2"])
    twice = harvest(["src658/e1.eprj2", "src658/e1.eprj2"])

    assert _json_bytes(once) == _json_bytes(twice)
    entry = twice.library.parts[0]
    assert entry.provenance.designators == ["R1@e1", "R2@e1"]
    assert twice.library.sources == ["src658/e1.eprj2"]


# ---------------------------------------------------------------------------
# 643A-7 — the argument order must not decide the merge
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_a_real_conflict_resolves_the_same_either_way(boards, order):
    """Two projects disagreeing about one C-number: same bytes, same kept value."""
    boards["a.eprj2"] = _project(
        "a",
        devices=[_device("dev-r1", lcsc="C888", mpn="MPN-FIRST", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-a",
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[_device("dev-r2", lcsc="C888", mpn="MPN-SECOND", value="22kΩ")],
        placements=[("U1", "dev-r2")],
        uuid="uuid-b",
    )

    result = harvest([f"src658/{name}.eprj2" for name in order])

    entry = result.library.parts[0]
    # The representative is the *label-sorted* first source, not the typed one.
    assert entry.mpn == "MPN-FIRST"
    assert entry.value == "10kΩ"
    for field_name, kept, other in (
        ("mpn", "MPN-FIRST", "MPN-SECOND"),
        ("value", "10kΩ", "22kΩ"),
    ):
        lines = [line for line in result.conflicts if f" {field_name} " in line]
        assert len(lines) == 1, result.conflicts
        assert kept in lines[0] and other in lines[0]
    assert [s.board for s in result.sources] == ["a", "b"]

    reference = harvest(["src658/a.eprj2", "src658/b.eprj2"])
    assert _json_bytes(result) == _json_bytes(reference)
    assert list(result.conflicts) == list(reference.conflicts)


def test_agreeing_projects_are_order_independent_too(boards):
    """The control: no conflict, so nothing may move when the order flips."""
    boards["a.eprj2"] = _project(
        "a",
        devices=[_device("dev-r1", lcsc="C1001", mpn="MPN-ONLY", value="10kΩ")],
        placements=[("R1", "dev-r1")],
        uuid="uuid-a",
    )
    boards["b.eprj2"] = _project(
        "b",
        devices=[_device("dev-r1", lcsc="C1001", mpn="MPN-ONLY", value="10kΩ")],
        placements=[("U1", "dev-r1")],
        uuid="uuid-b",
    )

    forward = harvest(["src658/a.eprj2", "src658/b.eprj2"])
    backward = harvest(["src658/b.eprj2", "src658/a.eprj2"])

    assert _json_bytes(forward) == _json_bytes(backward)
    assert list(forward.conflicts) == list(backward.conflicts) == []
    entry = forward.library.parts[0]
    assert sorted(entry.provenance.designators) == ["R1@a", "U1@b"]
