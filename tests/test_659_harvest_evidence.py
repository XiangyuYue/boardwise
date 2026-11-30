"""Task 659 — the shelf's evidence must point at a **real placement and source**.

Three holes from the 643 A dig (``outputs/hole643/a/REPRO.md``) share one
sentence: an entry's evidence is only worth something if it names the placement
it came from and the board that supplied it.

* **643A-8** — ``_entry_for`` asked ``category_of`` for
  ``device.attributes["Designator"]`` — the *library device's* reference prefix —
  instead of the placement designator it had just been handed. A capacitor
  placed at ``C1`` whose library device says ``?`` therefore fell into
  ``part.*``: the board knew where it sits, and the shelf threw that away.
* **643A-9** — a designator of ``?`` (or nothing at all) was written into
  ``provenance.designators`` as if it were evidence. It is not: an unannotated
  placement has no position to point at. It must be skipped, disclosed, and
  still counted as *placed* — the device really is on the board, it just has no
  usable reference.
* **643A-6** — a merge conflict said which value was kept and which was refused
  but never **which board** said what. Once a board's own duplicates can
  disagree (643A-2), "two boards disagree" is no longer the only case, and a
  reader cannot tell a cross-board disagreement from one board contradicting
  itself.

The fourth pinned fact is the cross-batch constraint the 658 digest created:
``content_digest`` hashed ``report.conflicts``, which is **prose**. Naming the
boards in that prose (643A-6) would make a renamed copy of one project hash
differently, so the copy would be reported as a second, divergent board. The
digest therefore hashes the **raw per-placement entries** (path and ``@board``
suffix dropped) instead of the conflict text.

All tests are end-to-end through ``harvest`` / ``harvest_board`` on synthetic
boards handed in as a ``LocalProject`` (no fixture file is read, no real project
is opened, no bridge is started).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import boardwise.engines.harvest as harvest_module
from boardwise.engines.harvest import devices_to_verify, harvest, harvest_board
from boardwise.parsers.board_source import (
    LocalDevice,
    LocalLibraryDocument,
    LocalPlacement,
    LocalProject,
    LocalProjectError,
)

#: The footprint documents of the synthetic boards: uuid -> library spelling.
FOOTPRINTS = {
    "fp-r0603": "R0603",
    "fp-r0805": "R0805",
    "fp-c0402": "C0402",
}


def _device(
    uuid: str,
    *,
    lcsc: str,
    mpn: str,
    value: str,
    title: str = "Res_0603",
    footprint_uuid: str = "fp-r0603",
    designator: str = "R",
    extra: dict[str, str] | None = None,
) -> LocalDevice:
    """One library device. ``designator`` is the *device's* own prefix."""
    attributes = {
        "Manufacturer Part": mpn,
        "Value": value,
        "Footprint": footprint_uuid,
        "Designator": designator,
        "Supplier Part": lcsc,
    }
    attributes.update(extra or {})
    return LocalDevice(
        uuid=uuid,
        title=title,
        display_title=title,
        library_doc_uuid=f"libdoc-{uuid}",
        library_uuid=f"lib-{uuid}",
        attributes=attributes,
    )


def _project(
    name: str,
    devices: list[LocalDevice],
    placements: list[tuple[str, str]],
    *,
    uuid: str = "",
) -> LocalProject:
    """A board model; ``path`` is filled in by the loader (see ``boards``)."""
    documents = {
        doc_uuid: LocalLibraryDocument(uuid=doc_uuid, title=doc_title, doc_type=2)
        for doc_uuid, doc_title in FOOTPRINTS.items()
    }
    return LocalProject(
        path=f"/synthetic/{name}.eprj2",
        name=name,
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

    The board's ``path`` is rewritten to the resolved argument so the recorded
    provenance label and the label the harvest sorts on are the same string.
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


def _report(result, board: str):
    for report in result.sources:
        if report.board == board:
            return report
    raise AssertionError(f"no report for {board!r}: {[s.board for s in result.sources]}")


def _json_bytes(result) -> bytes:
    from boardwise.core.parts import library_to_json

    return json.dumps(
        library_to_json(result.library), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")


# ---------------------------------------------------------------------------
# 643A-8 — the category comes from where the part is placed
# ---------------------------------------------------------------------------


def test_the_category_comes_from_the_placement_not_the_device_attribute(boards):
    """The library device says ``?``; the board says ``C1``. The board wins."""
    boards["unannotated_device.eprj2"] = _project(
        "unannotated_device",
        devices=[
            # No usable prefix on the library device, and no footprint document
            # either (`fp-unknown` resolves to ""), so the designator is the only
            # signal left — and it has to be the placement's.
            _device(
                "dev-cap",
                lcsc="C100",
                mpn="MPN-CAP",
                value="100nF",
                title="Cap_0402",
                footprint_uuid="fp-unknown",
                designator="?",
            )
        ],
        placements=[("C1", "dev-cap")],
    )

    entries, _report_ = harvest_board("/synthetic/unannotated_device.eprj2")

    assert len(entries) == 1
    assert entries[0].key.startswith("cap."), entries[0].key
    assert not entries[0].key.startswith("part."), entries[0].key


def test_a_device_prefix_never_overrides_the_placements_own(boards):
    """``U?`` on the device must not make a capacitor on ``C2`` an IC."""
    boards["mismatched.eprj2"] = _project(
        "mismatched",
        devices=[
            _device(
                "dev-cap2",
                lcsc="C200",
                mpn="MPN-CAP2",
                value="10uF",
                title="Cap_0603",
                footprint_uuid="fp-unknown",
                designator="U?",
            )
        ],
        placements=[("C2", "dev-cap2")],
    )

    entries, _report_ = harvest_board("/synthetic/mismatched.eprj2")

    assert entries[0].key.startswith("cap."), entries[0].key


def test_the_footprint_family_still_wins_over_the_designator(boards):
    """Negative control: a ``C0402`` document on ``U1`` is still a capacitor."""
    boards["family.eprj2"] = _project(
        "family",
        devices=[
            _device(
                "dev-fp",
                lcsc="C300",
                mpn="MPN-FP",
                value="1uF",
                title="Cap_0402",
                footprint_uuid="fp-c0402",
                designator="U",
            )
        ],
        placements=[("U1", "dev-fp")],
    )

    entries, _report_ = harvest_board("/synthetic/family.eprj2")

    assert entries[0].key.startswith("cap."), entries[0].key


def test_an_ordinary_board_keeps_its_categories(boards):
    """Negative control: ``R1``/``DRV1`` on matching devices are unchanged."""
    boards["plain659.eprj2"] = _project(
        "plain659",
        devices=[
            _device("dev-r", lcsc="C400", mpn="MPN-R", value="1k", designator="R"),
            _device(
                "dev-drv",
                lcsc="C401",
                mpn="MPN-DRV",
                value="DRV8871",
                title="DRV8871",
                footprint_uuid="fp-unknown",
                designator="DRV",
            ),
        ],
        placements=[("R1", "dev-r"), ("DRV1", "dev-drv")],
    )

    entries, report = harvest_board("/synthetic/plain659.eprj2")

    keys = {entry.lcsc: entry.key for entry in entries}
    assert keys["C400"].startswith("res."), keys
    assert keys["C401"].startswith("ic."), keys
    assert report.conflicts == []


# ---------------------------------------------------------------------------
# 643A-9 — an unannotated placement is not evidence
# ---------------------------------------------------------------------------


def test_an_unannotated_placement_is_skipped_and_disclosed(boards):
    """``?`` is not a position: no entry, no provenance, and the skip is said."""
    boards["qmark.eprj2"] = _project(
        "qmark",
        devices=[
            _device("dev-c1", lcsc="C100", mpn="MPN-C1", value="100nF", title="Cap_0402"),
            _device("dev-q", lcsc="C200", mpn="MPN-Q", value="220nF", title="Cap_0805"),
        ],
        placements=[("?", "dev-q"), ("C1", "dev-c1")],
    )

    entries, report = harvest_board("/synthetic/qmark.eprj2")

    assert sorted(entry.lcsc for entry in entries) == ["C100"]
    assert [entry.provenance.designators for entry in entries] == [["C1@qmark"]]
    # The placement happened, so the device is not a library part nobody used.
    assert report.unused_devices == 0
    # ...and the skip is disclosed rather than silent.
    assert any("?" in note and "designator" in note for note in report.notes), report.notes


@pytest.mark.parametrize("blank", ["", "   ", "C?"])
def test_a_blank_or_question_designator_is_never_recorded(boards, blank):
    """Whitespace, an empty string, and ``C?`` are all "no usable reference"."""
    boards["blank.eprj2"] = _project(
        "blank",
        devices=[_device("dev-x", lcsc="C900", mpn="MPN-X", value="1k")],
        placements=[(blank, "dev-x")],
    )

    entries, report = harvest_board("/synthetic/blank.eprj2")

    assert entries == []
    assert report.unused_devices == 0
    assert any("designator" in note for note in report.notes), report.notes


def test_an_unannotated_placement_is_not_asked_about(boards):
    """The bridge must not be sent a query for a placement with no reference."""
    boards["ask.eprj2"] = _project(
        "ask",
        devices=[
            _device("dev-c1", lcsc="C100", mpn="MPN-C1", value="100nF", title="Cap_0402"),
            _device("dev-q", lcsc="C200", mpn="MPN-Q", value="220nF", title="Cap_0805"),
        ],
        placements=[("?", "dev-q"), ("C1", "dev-c1")],
    )

    wanted = devices_to_verify(["/synthetic/ask.eprj2"])

    assert list(wanted) == [("libdoc-dev-c1", "lib-dev-c1")]


def test_the_ordinary_board_asks_about_every_placement(boards):
    """Negative control: a normally annotated board still asks about all of it."""
    boards["ask-plain.eprj2"] = _project(
        "ask_plain",
        devices=[
            _device("dev-a", lcsc="C100", mpn="MPN-A", value="1k"),
            _device("dev-b", lcsc="C200", mpn="MPN-B", value="2k"),
        ],
        placements=[("R1", "dev-a"), ("R2", "dev-b")],
    )

    wanted = devices_to_verify(["/synthetic/ask-plain.eprj2"])

    assert len(wanted) == 2
    assert _report(harvest(["/synthetic/ask-plain.eprj2"]), "ask-plain").unused_devices == 0


# ---------------------------------------------------------------------------
# 643A-6 — a conflict names the board on each side
# ---------------------------------------------------------------------------


def _conflicting_devices() -> list[LocalDevice]:
    """One C-number described two ways, disagreeing in all three shapes."""
    return [
        _device(
            "dev-a",
            lcsc="C100",
            mpn="MPN-A",
            value="1k",
            title="Res_0603",
            designator="R",
            extra={"Tolerance": "±1%", "JLCPCB Part Class": "基础库"},
        ),
        _device(
            "dev-b",
            lcsc="C100",
            mpn="MPN-B",
            value="2k",
            title="Res_0603",
            designator="R",
            extra={"Tolerance": "±5%", "JLCPCB Part Class": "扩展库"},
        ),
    ]


def test_a_cross_board_conflict_names_both_boards(boards):
    """``kept`` and ``other`` say *which board* each value came from."""
    boards["left.eprj2"] = _project(
        "left", _conflicting_devices(), [("C1", "dev-a")], uuid=""
    )
    boards["right.eprj2"] = _project(
        "right", _conflicting_devices(), [("C1", "dev-b")], uuid=""
    )

    result = harvest(["src659/left.eprj2", "src659/right.eprj2"])

    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    # First value kept, as before.
    assert entry.mpn == "MPN-A"
    assert entry.value == "1k"
    # Six disagreements: mpn, value, the two library uuids, the param, the class.
    assert len(result.conflicts) == 6, result.conflicts
    field_line = next(line for line in result.conflicts if " mpn " in line)
    param_line = next(line for line in result.conflicts if "parameter" in line)
    class_line = next(line for line in result.conflicts if "Part Class" in line)
    for line in (field_line, param_line, class_line):
        assert "'left'" in line and "'right'" in line, line
        # The old wording survives verbatim, so older readers keep working.
        assert "kept " in line and "other source says" in line, line
    assert "kept 'MPN-A', other source says 'MPN-B'" in field_line
    assert "kept '±1%', other source says '±5%'" in param_line


def test_a_same_board_conflict_says_it_is_the_same_board(boards):
    """Two placements on one board: the line must not read like two boards."""
    boards["solo.eprj2"] = _project(
        "solo",
        _conflicting_devices(),
        [("C1", "dev-a"), ("C2", "dev-b")],
    )

    entries, report = harvest_board("/synthetic/solo.eprj2")

    assert len(entries) == 1
    assert len(report.conflicts) == 6, report.conflicts
    field_line = next(line for line in report.conflicts if " mpn " in line)
    assert "'solo'" in field_line
    assert "same board" in field_line, field_line
    assert "kept 'MPN-A', other source says 'MPN-B'" in field_line


# ---------------------------------------------------------------------------
# The cross-batch constraint: the digest is not the conflict prose
# ---------------------------------------------------------------------------


def _copy_with_own_conflict(name: str, *, second_mpn: str = "MPN-B") -> LocalProject:
    """One project that disagrees with **itself**, ready to be copied."""
    devices = [
        _device(
            "dev-a",
            lcsc="C100",
            mpn="MPN-A",
            value="1k",
            title="Res_0603",
            extra={"Tolerance": "±1%", "JLCPCB Part Class": "基础库"},
        ),
        _device(
            "dev-b",
            lcsc="C100",
            mpn=second_mpn,
            value="2k",
            title="Res_0603",
            extra={"Tolerance": "±5%", "JLCPCB Part Class": "扩展库"},
        ),
    ]
    return _project(
        name, devices, [("C1", "dev-a"), ("C2", "dev-b")], uuid="uuid-own-conflict"
    )


def test_a_renamed_copy_with_its_own_conflict_is_still_one_project(boards):
    """The copy's conflict prose names its own board; the digest must not care."""
    for name in ("a", "b"):
        boards[f"{name}.eprj2"] = _copy_with_own_conflict(name)

    result = harvest(["src659/a.eprj2", "src659/b.eprj2"])

    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    # One placement history, named after the representative — no `C1@a`/`C1@b`
    # phantom pair for parts that were placed once.
    assert sorted(entry.provenance.designators) == ["C1@a", "C2@a"]
    assert result.library.sources == ["src659/a.eprj2"]
    assert result.conflicts, "the representative's own conflict is still reported"
    copy = _report(result, "b")
    assert copy.duplicate_of == "src659/a.eprj2"
    assert copy.skipped_reason
    assert _report(result, "a").content_digest == copy.content_digest


def test_a_copy_whose_content_really_differs_is_still_refused(boards):
    """The digest must stay a content test: a different second MPN is different."""
    boards["a.eprj2"] = _copy_with_own_conflict("a")
    boards["b.eprj2"] = _copy_with_own_conflict("b", second_mpn="MPN-OTHER")

    result = harvest(["src659/a.eprj2", "src659/b.eprj2"])

    assert len(result.library.parts) == 1
    assert _report(result, "a").content_digest != _report(result, "b").content_digest
    refused = _report(result, "b")
    assert refused.duplicate_of == ""
    assert "uuid-own-conflict" in refused.skipped_reason
    assert any("uuid-own-conflict" in line for line in result.conflicts)


def test_the_conflict_prose_never_enters_the_digest(boards):
    """Same board, conflict text present or not: the digest sees the entries."""
    with_conflict = _project(
        "with", _conflicting_devices(), [("C1", "dev-a"), ("C2", "dev-b")]
    )
    boards["with.eprj2"] = with_conflict
    entries, report = harvest_board("/synthetic/with.eprj2")
    assert report.conflicts
    assert _json_bytes(harvest(["/synthetic/with.eprj2"]))

    # The digest of the same content must not move when the prose is re-worded:
    # a renamed copy is the end-to-end form of that requirement (above), and this
    # pins the payload itself.
    digest_before = report.content_digest
    original = harvest_module._board_names
    try:
        harvest_module._board_names = lambda entry: ["renamed-by-the-test"]
        entries_again, report_again = harvest_board("/synthetic/with.eprj2")
    finally:
        harvest_module._board_names = original
    assert report_again.conflicts
    assert all("renamed-by-the-test" in line for line in report_again.conflicts)
    assert report_again.content_digest == digest_before
