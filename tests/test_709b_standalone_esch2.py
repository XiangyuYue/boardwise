"""709B: a standalone ``.esch2`` page is a container, not a ZIP member.

The public seam (:func:`boardwise.parsers.epru_stream.load_epru_text`) used to
answer only for an ``.epro2`` ZIP and an eprj3 *folder*. A single saved page —
the very file an eprj3 folder keeps under ``sch/<schematic>/P1.esch2`` — was
refused with "not an EasyEDA .epro2 archive (not a ZIP file)", while the same
content read fine from inside a folder (709A measured the refusal on
``demo01_P1.esch2``; the record stream itself parsed to 12/12 器件, 18/18 引脚).

These tests pin the increment from the outside: the **public entry point**, the
two **real consumers** (``collect_symbol_details`` and ``build_schematic_model``),
and the refusals that must not move. Every page here is synthesised in
``tmp_path`` — no reference-bundle sample, no fixture, no ``D:`` path.

The one shape the whole batch exists for: ``PIN.id != e<zIndex>``. In the eprj3
family the pin's attributes *and* its ``NO_CONNECT`` parent name the PIN row's
own ``id``; V3 keys both by the synthesised ``e<zIndex>``. A reader that "loads
the file" but picks the wrong key reads every pin number/name of this page onto
its neighbour, so the assertions below are on numbers, names, coordinates and
one no-connect pin — not on "some records came back".
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from boardwise.parsers.epru_stream import (
    EncryptedProjectError,
    load_epru_text,
    split_documents,
)
from boardwise.parsers.schematic import build_schematic_model, collect_symbol_details
from boardwise.core.geometry import ParseStats

#: ``number -> PIN row's own id``. Deliberately NOT ``e<zIndex>``: the pin rows
#: below carry ``zIndex`` 5 and 6, so the V3 spelling of these two pins would be
#: ``e5``/``e6`` and every attribute would miss.
PIN_IDS = {"1": "e7", "2": "e9"}

#: ``number -> (x, y)`` in the file's stored frame (``y`` grows down; the
#: parser's canvas is ``-y``, see ``schematic.page_y``).
PIN_POINTS = {"1": (0.0, 0.0), "2": (20.0, 10.0)}
PIN_NAMES = {"1": "A", "2": "K"}
PIN_ZINDEX = {"1": 5, "2": 6}

#: The placed part's container id: the common ``parentId`` of its own attributes,
#: which is what a ``NO_CONNECT`` parent is spelled in front of.
CONTAINER = "inst-u1"


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _symbol_records(*, y_sign: float = 1.0, marker: dict | None = None) -> list[str]:
    """One SYMBOL document whose PIN ids are not ``e<zIndex>``."""
    marker = marker or {}
    out = [
        _record({"type": "DOCHEAD", **marker},
                {"docType": "SYMBOL", "uuid": "sym-1"}),
        _record({"type": "META", "id": "META", **marker},
                {"title": "R", "docType": "SYMBOL"}),
    ]
    for number in ("1", "2"):
        x, y = PIN_POINTS[number]
        pin_id = PIN_IDS[number]
        out.append(_record(
            {"type": "PIN", "id": pin_id, **marker},
            {"x": x, "y": y_sign * y, "zIndex": PIN_ZINDEX[number]},
        ))
        out.append(_record(
            {"type": "ATTR", "id": f"num-{number}", **marker},
            {"parentId": pin_id, "key": "Pin Number", "value": number},
        ))
        out.append(_record(
            {"type": "ATTR", "id": f"name-{number}", **marker},
            {"parentId": pin_id, "key": "Pin Name", "value": PIN_NAMES[number]},
        ))
        out.append(_record(
            {"type": "ATTR", "id": f"type-{number}", **marker},
            {"parentId": pin_id, "key": "Pin Type", "value": "1"},
        ))
    return out


def _page_lines(*, y_up: bool = False, with_sch_page: bool = True,
                no_connect: bool = True) -> list[str]:
    """One saved schematic page: SCH_PAGE head, its SYMBOL, one placement, one NC.

    ``y_up`` writes the same board in the cartesian frame the spec's
    ``yAxisDirection:"up"`` marker declares — every schematic y negated and the
    marker on each line — so a reader that skips the flip moves every pin.
    """
    marker = {"yAxisDirection": "up"} if y_up else {}
    sign = -1.0 if y_up else 1.0
    out: list[str] = []
    if with_sch_page:
        out.append(_record(
            {"type": "DOCHEAD", **marker},
            {"docType": "SCH_PAGE", "uuid": "page-1"},
        ))
    out += _symbol_records(y_sign=sign, marker=marker)
    out.append(_record(
        {"type": "COMPONENT", "id": "c-u1", **marker},
        {"partId": CONTAINER, "x": 300.0, "y": sign * 500.0, "rotation": 0,
         "isMirror": False, "zIndex": 10},
    ))
    out.append(_record(
        {"type": "ATTR", "id": "d-u1", **marker},
        {"parentId": CONTAINER, "key": "Designator", "value": "U1"},
    ))
    out.append(_record(
        {"type": "ATTR", "id": "s-u1", **marker},
        {"parentId": CONTAINER, "key": "Symbol", "value": "sym-1"},
    ))
    if no_connect:
        # The eprj3 spelling: the pin's own id after the container id. Under the
        # V3 key it addresses no pin, and the pin reads as an ordinary net.
        out.append(_record(
            {"type": "ATTR", "id": "nc-1", **marker},
            {"parentId": f"{CONTAINER}-{PIN_IDS['2']}", "key": "NO_CONNECT",
             "value": "true"},
        ))
    return out


def _write_page(path: Path, **kwargs) -> Path:
    path.write_text("\n".join(_page_lines(**kwargs)) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# 1. the container: a saved page is a stream the public seam reads
# --------------------------------------------------------------------------


def test_a_standalone_page_loads_through_the_public_seam(tmp_path):
    page = _write_page(tmp_path / "P1.esch2")

    text, meta = load_epru_text(page)

    assert '"docType":"SCH_PAGE"' in text
    assert '"docType":"SYMBOL"' in text
    # The pin-attribute key is chosen by this, and nothing else here is claimed:
    # a lone page carries no index, no project name, no board chain, no editor
    # version, and the metadata says so by omitting them.
    assert meta["format"] == "eprj3"
    assert meta["standalone"] is True
    assert meta["sourcePath"] == str(page)
    for invented in ("name", "title", "profile", "editorVersion", "uuid"):
        assert invented not in meta
    # SCH_PAGE is not a document type the archive reader keeps — the standalone
    # page is the same stream, not a different reading of it (the page's nested
    # SYMBOL library document is kept, exactly as it is from a folder).
    assert [document.doc_type for document in split_documents(text, ParseStats())] == [
        "SYMBOL"]


def test_the_suffix_is_matched_without_regard_to_case(tmp_path):
    lower = _write_page(tmp_path / "P1.esch2")
    upper = _write_page(tmp_path / "P2.ESCH2")

    assert load_epru_text(upper)[0] == load_epru_text(lower)[0]
    assert load_epru_text(upper)[1]["format"] == "eprj3"


# --------------------------------------------------------------------------
# 2. "not a page" keeps the refusal it always had — the suffix is not evidence
# --------------------------------------------------------------------------


def _refusal(path: Path) -> str:
    with pytest.raises(EncryptedProjectError) as caught:
        load_epru_text(path)
    return str(caught.value)


def test_only_a_stream_that_declares_a_page_is_read(tmp_path):
    empty = tmp_path / "empty.esch2"
    empty.write_text("", encoding="utf-8")

    arbitrary = tmp_path / "data.esch2"
    arbitrary.write_text(json.dumps({"hello": [1, 2, 3]}), encoding="utf-8")

    # A perfectly good record stream that is *not* a page (a bare SYMBOL
    # document) — the SCH_PAGE check is what refuses it, not the framing.
    symbol_only = tmp_path / "sym.esch2"
    symbol_only.write_text("\n".join(_page_lines(with_sch_page=False)) + "\n",
                           encoding="utf-8")

    # ... and the same page stream under another suffix is not a page container.
    other_suffix = _write_page(tmp_path / "page.eph")

    for path in (empty, arbitrary, symbol_only, other_suffix):
        message = _refusal(path)
        assert message == (
            f"{path}: not an EasyEDA .epro2 archive (not a ZIP file). "
            "This project backup cannot be read. EasyEDA Pro's \"save as (local)\" "
            "dialog has an optional encryption checkbox — if the export was "
            "encrypted, re-export it with that option disabled and try again."
        )


def test_a_file_holding_two_pages_is_refused_not_merged(tmp_path):
    """No index means no answer to "which page owns this designator".

    A lone ``.esch2`` is one saved page and states no ``profile.sheets``; two
    page heads in one file would have to be welded together on nothing but
    stream order, so the file is refused with the message it always had. The
    *folder* keeps its multi-page reading — that container does carry the index.
    """
    second_page = _page_lines()
    second_page[0] = _record(
        {"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-2"})
    two_pages = tmp_path / "two.esch2"
    two_pages.write_text(
        "\n".join(_page_lines() + second_page) + "\n", encoding="utf-8")

    message = _refusal(two_pages)
    assert message == (
        f"{two_pages}: not an EasyEDA .epro2 archive (not a ZIP file). "
        "This project backup cannot be read. EasyEDA Pro's \"save as (local)\" "
        "dialog has an optional encryption checkbox — if the export was "
        "encrypted, re-export it with that option disabled and try again."
    )

    root = tmp_path / "proj"
    (root / "sch" / "Schematic1").mkdir(parents=True)
    (root / "proj.eprj3").write_text(json.dumps({
        "name": "proj",
        "profile": {"schematics": {}, "sheets": {}, "pcbs": {}},
    }), encoding="utf-8")
    (root / "sch" / "Schematic1" / "P1.esch2").write_text(
        "\n".join(_page_lines()) + "\n", encoding="utf-8")
    (root / "sch" / "Schematic1" / "P2.esch2").write_text(
        "\n".join(second_page) + "\n", encoding="utf-8")

    folder_text, folder_meta = load_epru_text(root)
    assert folder_meta["format"] == "eprj3"
    assert folder_text.count('"docType":"SCH_PAGE"') == 2


# --------------------------------------------------------------------------
# 3. the consumers: pin numbers, names and coordinates come from the PIN id
# --------------------------------------------------------------------------


def test_the_pin_rows_own_id_is_what_ties_number_name_and_coordinate(tmp_path):
    page = _write_page(tmp_path / "P1.esch2")

    details = collect_symbol_details(page)

    assert sorted(details) == ["sym-1"]
    symbol = details["sym-1"]
    assert symbol.title == "R"
    # Numbers are the ATTR values filed to each pin by ``parentId``; under the
    # V3 key these attributes would address no pin and both rows would be
    # dropped for having no number.
    assert symbol.pin_names == PIN_NAMES
    # Coordinates are the PIN rows' own ``(x, -y)``: the file frame negates y
    # exactly once, in the parser.
    assert symbol.offsets == {
        number: (PIN_POINTS[number][0], -PIN_POINTS[number][1]) for number in PIN_IDS
    }


def test_the_pin_id_also_reaches_the_no_connect_parent(tmp_path):
    page = _write_page(tmp_path / "P1.esch2")

    model = build_schematic_model(page)

    assert sorted(model.components) == ["U1"]
    pins = model.components["U1"].pins
    assert [(pin.number, pin.name) for pin in pins] == [
        ("1", PIN_NAMES["1"]), ("2", PIN_NAMES["2"])]
    # ``NO_CONNECT`` names ``<container>-<pin id>``; a reader on the V3 key looks
    # for ``e<zIndex>``, finds nothing, and puts this deliberately-open pin on a
    # net. That difference is the whole reason meta["format"] is set.
    by_number = {pin.number: pin for pin in pins}
    assert by_number["2"].net is None
    assert by_number["1"].net is not None


def test_a_page_saved_on_its_own_reads_like_the_same_page_in_a_folder(tmp_path):
    """The folder reader and this one must agree, frame included (``y_up``)."""
    root = tmp_path / "proj"
    (root / "sch" / "Schematic1").mkdir(parents=True)
    (root / "proj.eprj3").write_text(json.dumps({
        "name": "proj",
        "profile": {"schematics": {}, "sheets": {}, "pcbs": {}},
    }), encoding="utf-8")
    folder_page = _write_page(root / "sch" / "Schematic1" / "P1.esch2")

    standalone_down = _write_page(tmp_path / "down.esch2")
    standalone_up = _write_page(tmp_path / "up.esch2", y_up=True)
    folder_up = root / "sch" / "Schematic1" / "P2.esch2"
    folder_up.write_text("\n".join(_page_lines(y_up=True)) + "\n", encoding="utf-8")

    def fingerprint(path: Path) -> tuple:
        details = collect_symbol_details(path)
        model = build_schematic_model(path)
        return (
            {uuid: (detail.title, detail.offsets, detail.pin_names)
             for uuid, detail in details.items()},
            [(name, [(pin.number, pin.name, pin.net) for pin in comp.pins])
             for name, comp in sorted(model.components.items())],
        )

    assert fingerprint(standalone_down) == fingerprint(folder_page)
    assert fingerprint(standalone_up) == fingerprint(standalone_down)
    assert load_epru_text(standalone_up)[0] == load_epru_text(standalone_down)[0]


# --------------------------------------------------------------------------
# 4. a ZIP is a ZIP, whatever it is called
# --------------------------------------------------------------------------


def test_a_zip_named_esch2_is_still_read_as_an_archive(tmp_path):
    page_text = "\n".join(_page_lines()) + "\n"
    archive_path = tmp_path / "archive.esch2"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("page.epru", page_text)

    text, meta = load_epru_text(archive_path)

    assert text == page_text
    assert "standalone" not in meta  # the archive path, never the text fallback


def test_an_archive_without_a_stream_is_not_retried_as_text(tmp_path):
    archive_path = tmp_path / "archive.esch2"
    page_text = "\n".join(_page_lines()) + "\n"
    with zipfile.ZipFile(archive_path, "w") as archive:
        # The page stream is *inside* the archive under another name: an
        # archive with no ``.epru`` member is a refusal, not a page to decode.
        archive.writestr("page.esch2", page_text)

    message = _refusal(archive_path)
    assert message.startswith(
        f"{archive_path}: no .epru document stream inside the archive.")
    assert "not a ZIP file" not in message


# --------------------------------------------------------------------------
# 5. the two containers that already worked do not move
# --------------------------------------------------------------------------


def test_v3_epro2_and_the_eprj3_folder_keep_their_own_reading():
    epro2_text, epro2_meta = load_epru_text(Path("tests/fixtures/llc_board.epro2"))
    assert "format" not in epro2_meta  # so ``_pin_key_for`` stays on zIndex
    assert "standalone" not in epro2_meta
    assert "PCB" in epro2_text

    folder_text, folder_meta = load_epru_text(Path("tests/fixtures/eprj3_synth"))
    assert folder_meta["format"] == "eprj3"
    assert "standalone" not in folder_meta
    assert '"docType":"SCH_PAGE"' in folder_text
