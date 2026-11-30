"""Task 654 — the two high holes in the harvest's identity handling (643A-1/2).

643A-1: ``LocalDevice.is_real_part`` tests the **raw** ``Supplier Part`` string,
so a device whose attribute is pure whitespace passes as a real part. Everything
downstream strips it (``_entry_for``) and then merges by ``by_lcsc[""]`` — every
blank-identity resistor and capacitor lands in one bucket, and all but the first
MPN disappear without a word. A device with no Supplier Part is a placeholder;
whitespace is not an identity, so it must be disclosed the same way.

643A-2: inside one board the merge is called as ``_merge(existing, entry, [])``,
so the disagreements it finds are written into a fresh list that is immediately
dropped. Cross-board merges pass ``result.conflicts`` and survive; the same
board's two descriptions of one C-number vanish. ``SourceReport.conflicts`` now
carries them, and ``harvest`` collects them into ``HarvestResult.conflicts``.

The tests are end-to-end on purpose: a synthetic board (a ``LocalProject``
returned by a monkeypatched ``load_board_source``, so no fixture file is touched)
goes through the public ``harvest`` / ``harvest_board``, and the shelf is written
and read back with ``save_parts`` / ``load_parts``. Both holes are invisible in
the in-memory entry list alone — 643A-1 loses the second device silently, so only
the disclosure fields can see it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import boardwise.engines.harvest as harvest_module
from boardwise.core.parts import library_to_json, load_parts, save_parts
from boardwise.engines.harvest import harvest
from boardwise.parsers.board_source import (
    LocalDevice,
    LocalLibraryDocument,
    LocalPlacement,
    LocalProject,
    LocalProjectError,
)

#: The footprint documents of the synthetic board: uuid -> the library's own
#: footprint title (the vocabulary rule: `R0402`, not the human label).
FOOTPRINTS = {
    "fp-r0402": "R0402",
    "fp-c0402": "C0402",
}


def _device(
    uuid: str,
    *,
    lcsc: str | None,
    mpn: str,
    value: str,
    footprint_uuid: str,
    designator: str,
    title: str,
    library_key: str | None = None,
) -> LocalDevice:
    """One library device. ``lcsc=None`` means the attribute is **absent**.

    ``library_key`` is the *library* identity the device points at: two
    placements of one part from the library share it (only their project-local
    ``uuid`` differs), which is the normal duplicate. Two devices claiming one
    C-number but answering to different library keys are a disagreement in
    themselves.
    """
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
    stem: str,
    devices: list[LocalDevice],
    placements: list[tuple[str, str]],
) -> LocalProject:
    """A board model: library documents, devices, and designator -> device."""
    documents = {
        uuid: LocalLibraryDocument(uuid=uuid, title=title, doc_type=2)
        for uuid, title in FOOTPRINTS.items()
    }
    return LocalProject(
        path=f"/synthetic/{stem}.eprj2",
        name=stem,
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
    """``{stem: LocalProject}`` — a board is reachable by its file stem."""
    projects: dict[str, LocalProject] = {}

    def load(path):
        stem = Path(path).stem
        if stem not in projects:
            raise LocalProjectError(f"no synthetic board named {stem!r}")
        return projects[stem]

    monkeypatch.setattr(harvest_module, "load_board_source", load)
    return projects


def test_blank_supplier_part_is_disclosed_not_shelved(boards, tmp_path):
    """643A-1: whitespace is not an identity — same treatment as a missing one."""
    boards["blank_ids"] = _project(
        "blank_ids",
        devices=[
            _device(
                "dev-r",
                lcsc=" ",
                mpn="",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
            ),
            _device(
                "dev-c",
                lcsc="   ",
                mpn="",
                value="100nF",
                footprint_uuid="fp-c0402",
                designator="C",
                title="Cap_0402",
            ),
            # Unplaced and blank-identified: it is not a real part, so it is not
            # an "unused real device" either.
            _device(
                "dev-r-spare",
                lcsc="\t",
                mpn="",
                value="1kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
            ),
        ],
        placements=[("R1", "dev-r"), ("C1", "dev-c")],
    )

    result = harvest(["blank_ids.eprj2"])
    report = result.sources[0]

    assert report.ok
    assert sorted(report.placeholder_devices) == ["Cap_0402", "Res_0603"]
    assert report.entries == 0
    assert report.real_parts == 0
    assert report.unused_devices == 0
    assert result.conflicts == []
    assert library_to_json(result.library)["parts"] == []

    shelf = tmp_path / "parts.json"
    save_parts(result.library, shelf)
    assert load_parts(shelf).parts == []


def test_missing_supplier_part_stays_a_placeholder(boards):
    """The existing placeholder semantics are the control for 643A-1."""
    boards["missing_ids"] = _project(
        "missing_ids",
        devices=[
            _device(
                "dev-r",
                lcsc=None,
                mpn="",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
            )
        ],
        placements=[("R1", "dev-r")],
    )

    result = harvest(["missing_ids.eprj2"])
    report = result.sources[0]

    assert report.placeholder_devices == ["Res_0603"]
    assert report.entries == 0
    assert report.unused_devices == 0
    assert result.library.parts == []


def test_same_board_same_c_number_two_mpns_records_the_conflict(boards, tmp_path):
    """643A-2: one board's own disagreement reaches both reports, first value kept."""
    boards["twin"] = _project(
        "twin",
        devices=[
            _device(
                "dev-first",
                lcsc="C5000",
                mpn="MPN-FIRST",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
                library_key="shared",
            ),
            _device(
                "dev-second",
                lcsc="C5000",
                mpn="MPN-SECOND",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
                library_key="shared",
            ),
        ],
        placements=[("R1", "dev-first"), ("R2", "dev-second")],
    )

    result = harvest(["twin.eprj2"])
    report = result.sources[0]

    assert report.entries == 1
    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    assert entry.lcsc == "C5000"
    # The first value is kept, deterministically, and both designators survive.
    assert entry.mpn == "MPN-FIRST"
    assert sorted(entry.provenance.designators) == ["R1@twin", "R2@twin"]

    assert len(report.conflicts) == 1, report.conflicts
    line = report.conflicts[0]
    assert "mpn" in line
    assert "MPN-FIRST" in line and "MPN-SECOND" in line
    assert result.conflicts == report.conflicts
    assert any("C5000" in text for text in result.report)

    shelf = tmp_path / "parts.json"
    save_parts(result.library, shelf)
    reloaded = load_parts(shelf)
    assert len(reloaded.parts) == 1
    assert reloaded.parts[0].mpn == "MPN-FIRST"


def test_same_board_same_c_number_one_mpn_merges_without_conflict(boards):
    """The control for 643A-2: an agreeing duplicate is not a disagreement."""
    boards["agreeing"] = _project(
        "agreeing",
        devices=[
            _device(
                "dev-a",
                lcsc="C5001",
                mpn="MPN-ONLY",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
                library_key="shared",
            ),
            _device(
                "dev-b",
                lcsc="C5001",
                mpn="MPN-ONLY",
                value="10kΩ",
                footprint_uuid="fp-r0402",
                designator="R",
                title="Res_0603",
                library_key="shared",
            ),
        ],
        placements=[("R1", "dev-a"), ("R2", "dev-b")],
    )

    result = harvest(["agreeing.eprj2"])
    report = result.sources[0]

    assert report.entries == 1
    assert len(result.library.parts) == 1
    entry = result.library.parts[0]
    assert entry.mpn == "MPN-ONLY"
    assert sorted(entry.provenance.designators) == ["R1@agreeing", "R2@agreeing"]
    assert report.conflicts == []
    assert result.conflicts == []
