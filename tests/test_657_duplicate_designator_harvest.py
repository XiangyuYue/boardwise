"""Task 657 — a second placement under one designator is a fact, not a duplicate (643A-4).

`outputs/hole643/a/REPRO.md` measured the same hole on two real boards: a board
that draws two different parts under one designator lost the second one **twice
over**.  ``board_source.load_local_project`` collapsed the page's placements with
``seen.setdefault(placement.designator, …)``, and ``harvest.placed_devices``
collapsed them again with ``out.devices.setdefault(designator, device)``.  The
surviving device was then the only one the entry builder saw, so the second
device could even be counted as ``unused`` — a library part the board *placed*
reported as never placed.

The contract this file pins (``tasks/657_duplicate_designator_harvest.md`` §1):

* ``LocalProject.placements`` keeps **every** placement of a board, so a repeat
  of a designator with a different device survives;
* ``schematic.collect_part_devices`` stays the ``dict`` it always was, last-wins
  and all — a list-shaped reader is added beside it, not in place of it;
* the harvest consumes the full list in both of its consumers
  (``harvest_board`` and ``devices_to_verify``), keeps ``PlacedDevices.devices``
  only as the compatible first-wins projection;
* one designator + one device twice is not two entries; one designator + two
  devices is not one entry.  ``unused_devices`` is computed from every placement.

Both real readers are exercised on synthetic containers built here (a read-only
sqlite ``.eprj2`` and a one-stream ``.epro2``), so no fixture is touched and no
real project is read.
"""

from __future__ import annotations

import base64
import gzip
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

import boardwise.engines.harvest as harvest_module
from boardwise.engines.harvest import (
    devices_to_verify,
    harvest,
    harvest_board,
    placed_devices,
)
from boardwise.parsers.board_source import (
    LocalDevice,
    LocalLibraryDocument,
    LocalPlacement,
    LocalProject,
    load_exported_project,
    load_local_project,
)
from boardwise.parsers.schematic import collect_part_devices

#: The list-shaped reader this batch adds beside the dict one. Not
#: ``collect_part_placements`` — that name is the draw line's position ->
#: designator map and keeps its own meaning.
from boardwise.parsers.schematic import collect_part_device_placements


# --------------------------------------------------------------------------
# builders — a duplicate designator, in both containers
# --------------------------------------------------------------------------


def _local_page(placed: list[tuple[str, str, str]]) -> str:
    """One schematic page's record text for ``(component id, designator, device)``."""
    lines: list[str] = []
    for component_id, designator, device in placed:
        lines.append(json.dumps(["COMPONENT", component_id]))
        lines.append(json.dumps(["ATTR", f"{component_id}-d", component_id, "Designator", designator]))
        lines.append(json.dumps(["ATTR", f"{component_id}-v", component_id, "Device", device]))
    return "\n".join(lines) + "\n"


def _eprj2(
    directory: Path,
    placed: list[tuple[str, str, str]],
    devices: dict[str, dict[str, str]],
    *,
    name: str = "dup",
) -> Path:
    """A local project database holding exactly these placements and devices."""
    path = directory / f"{name}.eprj2"
    payload = "base64" + base64.b64encode(
        gzip.compress(_local_page(placed).encode("utf-8"))
    ).decode("ascii")
    connection = sqlite3.connect(path)
    try:
        connection.execute("create table projects (uuid text, name text)")
        connection.execute(f"insert into projects values ('proj-1', '{name}')")
        connection.execute(
            "create table documents (uuid text, title text, display_title text, "
            "docType integer, dataStr text)"
        )
        connection.execute(
            "insert into documents values ('page-1', 'P1', 'P1', 1, ?)", (payload,)
        )
        connection.execute(
            "create table devices (uuid text, title text, display_title text, source text)"
        )
        connection.execute("create table attributes (device_uuid text, key text, value text)")
        for uuid, spec in devices.items():
            connection.execute(
                "insert into devices values (?, ?, ?, ?)",
                (uuid, spec["title"], spec["title"], f"libdoc-{uuid}|lib-{uuid}"),
            )
            for key, value in spec["attributes"].items():
                connection.execute(
                    "insert into attributes values (?, ?, ?)", (uuid, key, value)
                )
        connection.commit()
    finally:
        connection.close()
    return path


def _record(record_type: str, record_id: str | None, body: dict | None) -> str:
    """One ``.epru`` line — ``envelope || body |``."""
    envelope: dict[str, object] = {"type": record_type}
    if record_id:
        envelope["id"] = record_id
    if body is None:
        return json.dumps(envelope) + "|||"
    return json.dumps(envelope) + "||" + json.dumps(body) + "|"


def _exported_page(
    placed: list[tuple[str, str, str]], *, page: str = "page-1"
) -> list[str]:
    lines = [_record("DOCHEAD", None, {"docType": "SCH_PAGE", "uuid": page})]
    for index, (_component_id, designator, device) in enumerate(placed):
        lines.append(
            _record(
                "COMPONENT",
                f"c{index}",
                {
                    "partId": f"inst-{index}",
                    "x": 0.0,
                    "y": 0.0,
                    "rotation": 0,
                    "isMirror": False,
                    "zIndex": 10,
                },
            )
        )
        lines.append(
            _record(
                "ATTR",
                f"c{index}-d",
                {"parentId": f"cont{index}", "key": "Designator", "value": designator},
            )
        )
        lines.append(
            _record(
                "ATTR",
                f"c{index}-v",
                {"parentId": f"cont{index}", "key": "Device", "value": device},
            )
        )
    return lines


def _exported_devices(devices: dict[str, dict[str, str]]) -> list[str]:
    lines: list[str] = []
    for uuid, spec in devices.items():
        lines.append(_record("DOCHEAD", None, {"docType": "DEVICE", "uuid": uuid}))
        lines.append(
            _record(
                "META",
                None,
                {
                    "title": spec["title"],
                    "source": f"libdoc-{uuid}|lib-{uuid}",
                    "attributes": spec["attributes"],
                },
            )
        )
    return lines


def _epro2(
    directory: Path,
    placed: list[tuple[str, str, str]],
    devices: dict[str, dict[str, str]],
    *,
    name: str = "dup",
) -> Path:
    """An exported project holding one page with exactly these placements."""
    path = directory / f"{name}.epro2"
    stream = "\n".join([*_exported_page(placed), *_exported_devices(devices)]) + "\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("board.epru", stream.encode("utf-8"))
    return path


#: Two devices, different C-numbers, different values — the 643A-4 payload.
SPLIT_DEVICES = {
    "dev-a": {
        "title": "R0603",
        "attributes": {
            "Designator": "R",
            "Supplier Part": "C100",
            "Manufacturer Part": "MPN-A",
            "Value": "1k",
            "Footprint": "fp-0603",
        },
    },
    "dev-b": {
        "title": "R0805",
        "attributes": {
            "Designator": "R",
            "Supplier Part": "C200",
            "Manufacturer Part": "MPN-B",
            "Value": "2k",
            "Footprint": "fp-0805",
        },
    },
}


def _synthetic_project(
    stem: str,
    devices: list[LocalDevice],
    placements: list[tuple[str, str]],
) -> LocalProject:
    """A ``LocalProject`` handed to the harvest directly (no file, no fixture)."""
    return LocalProject(
        path=f"/synthetic/{stem}.eprj2",
        name=stem,
        kind="eprj2-local",
        library_docs={
            "fp-0603": LocalLibraryDocument(uuid="fp-0603", title="R0603", doc_type=2),
            "fp-0805": LocalLibraryDocument(uuid="fp-0805", title="R0805", doc_type=2),
        },
        devices={device.uuid: device for device in devices},
        placements=[
            LocalPlacement(designator=designator, device_uuid=device_uuid)
            for designator, device_uuid in placements
        ],
    )


def _local_device(uuid: str, *, lcsc: str, title: str, value: str, mpn: str) -> LocalDevice:
    return LocalDevice(
        uuid=uuid,
        title=title,
        display_title=title,
        library_doc_uuid=f"libdoc-{uuid}",
        library_uuid=f"lib-{uuid}",
        attributes={
            "Designator": "R",
            "Supplier Part": lcsc,
            "Manufacturer Part": mpn,
            "Value": value,
            "Footprint": "fp-0603" if title == "R0603" else "fp-0805",
        },
    )


@pytest.fixture
def boards(monkeypatch):
    """Point the harvest's reader at synthetic projects, keyed by file stem."""
    projects: dict[str, LocalProject] = {}

    def load(path):
        stem = Path(path).stem
        if stem not in projects:
            raise AssertionError(f"no synthetic board named {stem!r}")
        return projects[stem]

    monkeypatch.setattr(harvest_module, "load_board_source", load)
    return projects


# --------------------------------------------------------------------------
# reader 1 — the local project (`.eprj2`)
# --------------------------------------------------------------------------


def test_the_local_reader_keeps_both_placements_of_one_designator(tmp_path):
    """643A-4: ``setdefault`` on the designator lost the second device, silently."""
    path = _eprj2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    project = load_local_project(path)

    assert [(p.designator, p.device_uuid) for p in project.placements] == [
        ("C1", "dev-a"),
        ("C1", "dev-b"),
    ]
    # The device table is keyed by device, so it never had the collision.
    assert set(project.devices) == {"dev-a", "dev-b"}


def test_the_local_reader_leaves_an_ordinary_board_alone(tmp_path):
    """Negative control: no repeat, so the placement sequence is the one it was."""
    path = _eprj2(
        tmp_path,
        [("c1", "R1", "dev-a"), ("c2", "R2", "dev-b")],
        SPLIT_DEVICES,
        name="plain",
    )

    project = load_local_project(path)

    assert [(p.designator, p.device_uuid) for p in project.placements] == [
        ("R1", "dev-a"),
        ("R2", "dev-b"),
    ]


# --------------------------------------------------------------------------
# reader 2 — the exported project (`.epro2`), and the dict contract beside it
# --------------------------------------------------------------------------


def test_the_exported_reader_keeps_both_placements(tmp_path):
    path = _epro2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    project = load_exported_project(path)

    assert [(p.designator, p.device_uuid) for p in project.placements] == [
        ("C1", "dev-a"),
        ("C1", "dev-b"),
    ]


def test_the_list_reader_sees_what_the_dict_reader_collapses(tmp_path):
    """The dict contract is kept **unchanged** — last wins, one entry per designator."""
    path = _epro2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    assert collect_part_device_placements(path) == [
        ("C1", "dev-a", "page-1"),
        ("C1", "dev-b", "page-1"),
    ]
    # 008b/038q17's public shape, untouched: a designator names one device.
    assert collect_part_devices(path) == {"C1": "dev-b"}


def test_the_list_reader_answers_the_same_pairs_as_the_dict_reader_on_a_plain_page(
    tmp_path,
):
    """Negative control: without a repeat the two readers agree, key for key."""
    path = _epro2(
        tmp_path, [("c1", "R1", "dev-a"), ("c2", "R2", "dev-b")], SPLIT_DEVICES, name="plain"
    )

    facts = collect_part_device_placements(path)

    assert facts == [("R1", "dev-a", "page-1"), ("R2", "dev-b", "page-1")]
    assert {(designator, device) for designator, device, _page in facts} == set(
        collect_part_devices(path).items()
    )


def test_a_designator_repeated_on_another_page_is_not_this_batch(tmp_path):
    """Two pages are two boards: the same ``C1`` there is each board's own part.

    The harvest's placement namespace is flat, so it keeps one winner per
    designator across boards — exactly what it did before this batch (task 657
    §2 puts cross-board homonyms out of reach). Pinned here so the boundary is
    visible rather than accidental, and so the pages' ownership rule (the last
    page that names a designator) cannot drift unnoticed.
    """
    path = tmp_path / "two-boards.epro2"
    stream = "\n".join(
        [
            *_exported_page([("c1", "C1", "dev-a")], page="page-a"),
            *_exported_page([("c1", "C1", "dev-b")], page="page-b"),
            *_exported_devices(SPLIT_DEVICES),
        ]
    ) + "\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("board.epru", stream.encode("utf-8"))

    project = load_exported_project(path)

    assert [(p.designator, p.device_uuid) for p in project.placements] == [("C1", "dev-b")]


# --------------------------------------------------------------------------
# harvest consumer 1 — entries, and `unused`
# --------------------------------------------------------------------------


def test_the_second_device_under_one_designator_still_becomes_an_entry(tmp_path):
    """The whole 643A-4 hole, end to end through the real readers."""
    path = _eprj2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    entries, report = harvest_board(path)

    assert sorted(entry.lcsc for entry in entries) == ["C100", "C200"]
    assert report.placements == 2
    # Both devices were placed, so neither is a library device nobody used.
    assert report.unused_devices == 0


def test_the_exported_board_harvests_both_halves_too(tmp_path):
    path = _epro2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    entries, report = harvest_board(path)

    assert sorted(entry.lcsc for entry in entries) == ["C100", "C200"]
    assert report.unused_devices == 0


def test_one_designator_one_device_twice_is_one_entry(boards):
    """A repeat of the *same* placement fact must not invent a second entry."""
    device = _local_device("dev-a", lcsc="C100", title="R0603", value="1k", mpn="MPN-A")
    boards["twice"] = _synthetic_project(
        "twice", [device], [("C1", "dev-a"), ("C1", "dev-a")]
    )

    entries, report = harvest_board("/synthetic/twice.eprj2")

    assert len(entries) == 1
    assert entries[0].provenance.designators == ["C1@twice"]
    assert report.placements == 2
    assert report.unused_devices == 0


def test_one_designator_two_devices_on_one_c_is_one_entry_with_the_conflict(boards):
    """Same C-number is the same physical part: merge, and disclose the disagreement."""
    first = _local_device("dev-a", lcsc="C100", title="R0603", value="1k", mpn="MPN-A")
    second = _local_device("dev-b", lcsc="C100", title="R0805", value="2k", mpn="MPN-B")
    boards["same-c"] = _synthetic_project(
        "same-c", [first, second], [("C1", "dev-a"), ("C1", "dev-b")]
    )

    entries, report = harvest_board("/synthetic/same-c.eprj2")

    assert len(entries) == 1
    assert entries[0].lcsc == "C100"
    assert report.conflicts, "a disagreement under one designator is disclosed, not dropped"


def test_two_devices_on_one_designator_are_not_counted_as_unused(boards):
    """The reachable half of the old symptom: a placed device reported 'unused'."""
    first = _local_device("dev-a", lcsc="C100", title="R0603", value="1k", mpn="MPN-A")
    second = _local_device("dev-b", lcsc="C200", title="R0805", value="2k", mpn="MPN-B")
    idle = _local_device("dev-c", lcsc="C300", title="R0603", value="3k", mpn="MPN-C")
    boards["unused"] = _synthetic_project(
        "unused", [first, second, idle], [("C1", "dev-a"), ("C1", "dev-b")]
    )

    entries, report = harvest_board("/synthetic/unused.eprj2")

    assert len(entries) == 2
    # `dev-c` is the one library device the board really never placed.
    assert report.unused_devices == 1


def test_the_ordinary_board_harvests_exactly_as_before(boards):
    """Negative control: one device per designator — nothing new, nothing lost."""
    first = _local_device("dev-a", lcsc="C100", title="R0603", value="1k", mpn="MPN-A")
    second = _local_device("dev-b", lcsc="C200", title="R0805", value="2k", mpn="MPN-B")
    project = _synthetic_project(
        "plain", [first, second], [("R1", "dev-a"), ("R2", "dev-b")]
    )
    boards["plain"] = project

    placed = placed_devices(project)
    entries, report = harvest_board("/synthetic/plain.eprj2")

    # The compatible projection still answers one device per designator.
    assert placed.devices == {"R1": first, "R2": second}
    assert [entry.lcsc for entry in entries] == ["C100", "C200"]
    assert report.conflicts == []
    assert report.unused_devices == 0


# --------------------------------------------------------------------------
# harvest consumer 2 — the bridge verification plan
# --------------------------------------------------------------------------


def test_devices_to_verify_sees_the_second_device_under_one_designator(boards):
    """Two consumers, one rule: the verifier must ask about both library halves."""
    first = _local_device("dev-a", lcsc="C100", title="R0603", value="1k", mpn="MPN-A")
    second = _local_device("dev-b", lcsc="C200", title="R0805", value="2k", mpn="MPN-B")
    boards["verify"] = _synthetic_project(
        "verify", [first, second], [("C1", "dev-a"), ("C1", "dev-b")]
    )

    wanted = devices_to_verify(["/synthetic/verify.eprj2"])

    assert ("libdoc-dev-a", "lib-dev-a") in wanted
    assert ("libdoc-dev-b", "lib-dev-b") in wanted
    assert len(wanted) == 2


def test_devices_to_verify_asks_about_both_halves_of_a_real_export(tmp_path):
    path = _epro2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    wanted = devices_to_verify([path])

    assert ("libdoc-dev-a", "lib-dev-a") in wanted
    assert ("libdoc-dev-b", "lib-dev-b") in wanted


def test_the_whole_harvest_carries_the_second_device_through(tmp_path):
    """`harvest` (many sources) is the entry point the shelf is built from."""
    path = _eprj2(tmp_path, [("c1", "C1", "dev-a"), ("c2", "C1", "dev-b")], SPLIT_DEVICES)

    result = harvest([path])

    assert sorted(part.lcsc for part in result.library.parts) == ["C100", "C200"]
    assert result.sources[0].unused_devices == 0
