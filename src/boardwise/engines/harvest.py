"""Harvesting a curated part library out of boards (task 008b, work item 2).

008c will need a deterministic shelf of *real* parts. This module fills it from
boards the designer already built: every placed component contributes the
identity its library device carries — MPN, LCSC C-number, the library's own
device and footprint uuids, the footprint's **library** name, and the electrical
parameters verbatim.

Four rules the task sets, and what each one means in code:

1. **Walk the components.** Only devices the schematic actually *places* are
   harvested; a device sitting unused in the project's library has no
   designator, so it has no provenance and nothing to contribute.
2. **The vocabulary must be the library's.** ``footprint_name`` is the
   footprint document's own title (``R0402``), never the human label in
   ``Supplier Footprint`` (``0603``) — 006b measured what happens when the two
   are treated as one thing. When the name cannot be read, the field is empty
   and marked unverified: a guess here is worse than a blank.
3. **Merge by identity, keep the history.** The same C-number across boards
   becomes one entry, and ``provenance.designators`` accumulates
   ``"U1@smart_pillbox"``, ``"U5@thesis_FOC_board"`` — that track record is the
   confidence signal, so it is extended rather than overwritten. Duplicates are
   not re-added, which is also what makes re-running the tool idempotent. The
   identity is a **non-blank** C-number (:func:`supplier_part`): whitespace is
   not one, and treating it as one made it the broadest bucket on the shelf
   (643A-1).
4. **A conflict is recorded, not resolved.** When two descriptions of the same
   C-number disagree — on two boards, or twice on one board — the entry keeps
   the first value and the disagreement is reported, never averaged into a
   plausible-looking number. #202's discipline. "First" means first in **stable
   source order** (:func:`source_label`), not first on the operator's command
   line: which side of a disagreement survives may not depend on the order
   `--sources` was typed (643A-7). And a source whose non-empty
   ``projectUuid`` was already harvested is a *copy* of that project — same
   content is skipped as a duplicate, different content is refused and named —
   because two file names for one board are not two boards (643A-5).
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Callable
from pathlib import Path

from ..core.parts import (
    FALSE,
    TRUE,
    UNKNOWN,
    LibraryCorrections,
    PartEntry,
    PartLibrary,
    PartProvenance,
    category_of,
    entry_from_json,
    entry_to_json,
    make_key,
)
from ..parsers.board_source import (
    LocalDevice,
    LocalProject,
    LocalProjectError,
    library_footprint_name,
    load_board_source,
)

#: Attribute keys that are **identity or bookkeeping**, not electrical
#: parameters. They have their own fields on the entry; keeping them out of
#: `params` is what makes "the electrical parameters verbatim" mean something.
NON_PARAM_KEYS: frozenset[str] = frozenset(
    {
        "Supplier Part",
        "Manufacturer Part",
        "Manufacturer",
        "Supplier",
        "Datasheet",
        "LCSC Part Name",
        "JLCPCB Part Class",
        "Footprint",
        # The *human* label for the package (`插件,D=9mm`, `0603`), not a
        # parameter: 643A-3 measured it on the shelf for 50/50 real entries.
        # `footprint_name` already carries the library's own spelling.
        "Supplier Footprint",
        "Symbol",
        "3D Model",
        "3D Model Title",
        "3D Model Transform",
        "Add into BOM",
        "Convert to PCB",
        "Designator",
        "Name",
        "Global Net Name",
        "Value",
    }
)

#: ``JLCPCB Part Class`` -> the basic-part flag. The three spellings are the
#: measured ones: xianyuyijinban's library writes 基础库/扩展库, and the imported catalog
#: parts (CH340N, DRV8350) write JLC's own English "Extended Part". Matching only
#: the Chinese pair would leave those two reported as "no evidence", which is a
#: false claim — the evidence is right there, in a third spelling.
BASIC_CLASS_EVIDENCE: dict[str, bool] = {
    "基础库": TRUE,
    "扩展库": FALSE,
    "basic": TRUE,
    "extended part": FALSE,
    "extended": FALSE,
}


#: ``(device uuid, library uuid) -> the library's footprint name, or ``None``
#: when it could not be asked``. The bridge is the only implementation; tests
#: pass a dictionary lookup, which is also how the live step stays opt-in.
#:
#: It is asked about the **device**, not about the project's footprint document.
#: Measured 2026-09-16 on the machine: a project-local footprint uuid fails in
#: `lib.footprint.get`, exactly as 006b found for project-local *symbol* uuids.
#: The working chain is `lib.device.get(device) → association.footprintUuid →
#: lib.footprint.get(footprintUuid)` — which is why the key here is the device
#: pair and the footprint uuid is looked up inside the live library.
Verifier = Callable[[str, str], "str | None"]


class HarvestError(ValueError):
    """The harvest cannot be performed as asked."""


@dataclass
class SourceReport:
    """What one board contributed (or why it could not)."""

    path: str
    board: str
    placements: int = 0
    real_parts: int = 0
    entries: int = 0
    #: Placed devices with no C-number: the abstract placeholders.
    placeholder_devices: list[str] = field(default_factory=list)
    #: Library devices this board never placed.
    unused_devices: int = 0
    #: Disagreements found while merging **this board's own** duplicates. The
    #: cross-board merge records its conflicts on ``HarvestResult``; a board that
    #: describes one C-number two ways is the same fact, so it arrives by the
    #: same route rather than being dropped (643A-2).
    conflicts: list[str] = field(default_factory=list)
    #: Dangling references: a placement naming a device the file does not hold.
    missing_devices: list[str] = field(default_factory=list)
    #: Which format this board was read as (`eprj2-local` / `epro2-export`).
    #: Reported because the *same* board can be harvestable in one and not the
    #: other — that is the whole point of the two readers.
    kind: str = ""
    notes: list[str] = field(default_factory=list)
    skipped_reason: str = ""
    #: The file's own ``projects.uuid`` (``.eprj2`` only). Empty when the reader
    #: found no such row — ``.epro2`` exports carry none. It is **read, never
    #: inferred**: a title or a path is not an identity, so a board without this
    #: row is never collapsed with another one (643A-5).
    project_uuid: str = ""
    #: A digest of what this board **contributes** — see
    #: :func:`content_digest`. Two copies of one project share it; the file name
    #: and the directory are not part of it, so renaming a copy cannot make the
    #: harvest believe it is a second board.
    content_digest: str = ""
    #: The source label this board turned out to be a **copy** of (same non-empty
    #: ``project_uuid`` and same ``content_digest``). Set only on the copy, which
    #: is then skipped: merging it again would grow a phantom designator history
    #: (``R1@old`` / ``R1@new``) for parts that were placed once.
    duplicate_of: str = ""

    @property
    def ok(self) -> bool:
        return not self.skipped_reason


@dataclass
class HarvestResult:
    """The library plus everything a reader needs to judge it."""

    library: PartLibrary = field(default_factory=PartLibrary)
    sources: list[SourceReport] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    report: list[str] = field(default_factory=list)

    @property
    def entries(self) -> int:
        return len(self.library.parts)


def source_label(path: str | Path) -> str:
    """The path recorded in an entry's provenance — stable, and repo-relative.

    A committed library must not embed somebody's absolute directory: the file
    is meant to be reproducible from the repository, and a provenance string
    that changes with the caller's cwd would make the harvest look
    non-deterministic when it is not. So the label is the path relative to the
    nearest directory holding a ``pyproject.toml`` when the source lives under
    one, and the plain path otherwise.
    """
    source = Path(path)
    for parent in [source.resolve(), *source.resolve().parents]:
        if (parent / "pyproject.toml").is_file():
            try:
                return source.resolve().relative_to(parent).as_posix()
            except ValueError:  # pragma: no cover - cannot happen for a descendant
                break
    return source.as_posix()


def supplier_part(attributes: dict[str, str]) -> str:
    """The LCSC C-number, **stripped**: whitespace and absence are one fact.

    ``LocalDevice.is_real_part`` asks whether the attribute is *set*, which a
    ``" "`` answers yes to; everything that consumes the number strips it, so an
    unstripped test would let a blank identity into the harvest as the broadest
    equivalence class there is — every abstract resistor and capacitor of a board
    merging into ``by_lcsc[""]`` and all but the first description vanishing
    silently (643A-1). The identity is therefore read here, once, and the blank
    case is handled exactly like a missing one.
    """
    return (attributes.get("Supplier Part") or "").strip()


def is_curatable(device: LocalDevice) -> bool:
    """Does this placed device carry an identity the shelf can be keyed by?"""
    return bool(supplier_part(device.attributes))


@dataclass
class PlacedDevices:
    """The devices a board contributes entries for, and what was left out.

    One definition of "which devices this board is harvested for", used by both
    the harvester and the bridge verification — two copies of that rule is how
    the verifier and the harvest drift apart.
    """

    #: Every curatable placement, ``(designator, device)``, in board order — the
    #: full list, which is what production consumes. One designator can appear
    #: more than once: a board may place two different devices under it, and
    #: both are facts (643A-4). Keyed by designator instead, the second device
    #: disappeared and could then be reported as a library part nobody placed.
    placements: list[tuple[str, LocalDevice]] = field(default_factory=list)
    #: designator -> device (the first placement of a designator wins). The
    #: **compatible projection** of ``placements``, kept because 008b's readers
    #: were written against it; it cannot represent a second device, so the
    #: entry builder and the unused count read ``placements``, never this.
    devices: dict[str, LocalDevice] = field(default_factory=dict)
    #: Placed devices with no C-number: abstract placeholders, not curatable.
    placeholders: list[str] = field(default_factory=list)
    #: Placements whose designator names nothing: ``?``, blank, or whitespace
    #: (643A-9). They are **not** in ``placements`` — an unannotated placement is
    #: no evidence of where a part sits, so it is neither curated nor asked about
    #: — but they are still placed, so the device may not be reported as a library
    #: part nobody used. One readable label per skipped placement.
    unannotated: list[str] = field(default_factory=list)
    #: The device uuids behind ``unannotated``, for the "was it placed?" answer.
    unannotated_devices: list[str] = field(default_factory=list)
    #: Placements naming a device the file does not hold.
    missing: list[str] = field(default_factory=list)


def names_a_placement(designator: str) -> bool:
    """Does this designator name a position, or is it "not annotated yet"?

    The editor writes ``?`` for a part whose reference has not been assigned,
    and an empty/whitespace designator is the same fact spelled differently
    (643A-9). Neither is a place on the board: recording ``?@board`` as
    provenance would claim the shelf can be pointed back at something that has
    no reference, and ``C?`` is that same unfinished annotation with a prefix.
    """
    label = (designator or "").strip()
    return bool(label) and not label.endswith("?")


def placed_devices(project: LocalProject) -> PlacedDevices:
    """Walk a board's placements and keep the devices that can be curated.

    Both views are filled in one walk, so they cannot disagree: ``placements``
    keeps every curatable placement (a repeated designator included), and
    ``devices`` is the first-wins projection onto one device per designator.
    """
    out = PlacedDevices()
    for placement in project.placements:
        device = project.devices.get(placement.device_uuid)
        if device is None:
            out.missing.append(f"{placement.designator} -> {placement.device_uuid[:10]}")
            continue
        if not is_curatable(device):
            name = device.display_title or device.title
            if name not in out.placeholders:
                out.placeholders.append(name)
            continue
        if not names_a_placement(placement.designator):
            # A placed device with no usable reference: no entry, no query, and
            # no claim that the library part went unused (643A-9).
            label = f"{placement.designator.strip()!r} ({device.display_title or device.title})"
            if label not in out.unannotated:
                out.unannotated.append(label)
            if device.uuid not in out.unannotated_devices:
                out.unannotated_devices.append(device.uuid)
            continue
        out.placements.append((placement.designator, device))
        out.devices.setdefault(placement.designator, device)
    return out


def devices_to_verify(
    sources: list[str | Path],
    *,
    corrections: "LibraryCorrections | None" = None,
) -> dict[tuple[str, str], str]:
    """The distinct device uuid pairs a harvest of ``sources`` will ask about.

    ``(library device uuid, library uuid) -> a label for the report``. Keyed by
    the device pair because that is what the bridge chain starts from; boards
    that cannot be read simply contribute nothing.

    The identity corrections are applied here too, and that is not an
    optimisation: the harvest will ask about the corrected pair, so a verifier
    that asked about the board's original one would answer `found:false` for
    exactly the entries the correction was written for.
    """
    wanted: dict[tuple[str, str], str] = {}
    for path in sources:
        try:
            project = load_board_source(path)
        except LocalProjectError:
            continue
        for _designator, device in placed_devices(project).placements:
            lcsc = supplier_part(device.attributes)
            override = corrections.identity_for(lcsc) if corrections else None
            if override is not None:
                pair = (override.deviceUuid, override.libraryUuid)
            else:
                pair = (device.library_doc_uuid, device.library_uuid)
            if not all(pair):
                continue
            wanted.setdefault(
                pair, device.display_title or device.title or pair[0]
            )
    return dict(sorted(wanted.items()))


#: The paths inside a `lib.device.get` dump that may carry the library footprint
#: uuid, in the order they are tried. The first one is the measured working
#: chain; the others are shape variants, and whichever answers is **reported**
#: rather than assumed — an unverified field name is exactly how a silent
#: "no such part" arrives.
FOOTPRINT_UUID_PATHS: tuple[tuple[str, ...], ...] = (
    ("association", "footprintUuid"),
    ("association", "footprint", "uuid"),
    ("association", "footprint"),
    ("footprintUuid",),
    ("footprint", "uuid"),
)


def footprint_uuid_of_device(item: object) -> tuple[str, str]:
    """``(footprint uuid, path)`` from a ``lib.device.get`` dump, or ``("", "")``.

    ``path`` is dotted, so a report can say which field the answer came from.
    """
    for path in FOOTPRINT_UUID_PATHS:
        node: object = item
        for key in path:
            if not isinstance(node, dict):
                node = None
                break
            node = node.get(key)
        if isinstance(node, str) and node.strip():
            return (node.strip(), ".".join(path))
    return ("", "")


def basic_flag(attributes: dict[str, str]) -> tuple[bool | None, str]:
    """``(flag, note)`` for the JLC basic-part marker, from evidence only."""
    raw = (attributes.get("JLCPCB Part Class") or "").strip()
    if not raw:
        return (UNKNOWN, "")
    flag = BASIC_CLASS_EVIDENCE.get(raw.lower())
    if flag is None:
        return (UNKNOWN, f"unrecognised JLCPCB Part Class {raw!r}; basic left unknown")
    return (flag, "")


def parameters_of(attributes: dict[str, str]) -> dict[str, str]:
    """The electrical/mechanical parameters, **verbatim**, units kept.

    No normalisation and no unit conversion: `"5.1kΩ ±1%"` is stored as written.
    A consumer that needs a number applies the value gate to the original text,
    which is the only place the SI prefix's case can still be honoured.
    """
    return {
        key: value
        for key, value in sorted(attributes.items())
        if key not in NON_PARAM_KEYS and not key.startswith("@") and value not in ("", "null")
    }


def _entry_for(
    project: LocalProject,
    device: LocalDevice,
    designator: str,
    board: str,
    verifier: "Verifier | None" = None,
    corrections: "LibraryCorrections | None" = None,
) -> PartEntry:
    """One placed device -> one candidate entry (before merging).

    ``verifier`` is the optional bridge check of the footprint name. It is asked
    about the **device's** library uuid pair and answers the name the live
    library uses; the footprint uuid itself is resolved inside the library, not
    taken from the project (a project-local footprint uuid is rejected there —
    measured). Keeping the check a callable rather than a field on the entry is
    deliberate: the library's field list is fixed by the task, and a
    project-local uuid does not belong in the curated shelf.

    ``corrections`` carries the two facts a board cannot supply (008b tail):
    the **identity** of entries whose stored library uuid cannot be a library
    key, and each entry's **datasheet PDF link** (a board carries a web page,
    not a file). The identity is applied *before* the verifier runs, so the
    bridge is asked about the identity the entry will actually carry — asking
    about the old one would answer `found:false` and leave an entry unverified
    for the very reason the correction exists to remove.
    """
    attributes = device.attributes
    footprint_name, footprint_verified = library_footprint_name(project, device)
    lcsc = supplier_part(attributes)
    override = corrections.identity_for(lcsc) if corrections else None
    if override is not None:
        device_uuid, library_uuid = override.deviceUuid, override.libraryUuid
    else:
        device_uuid, library_uuid = device.library_doc_uuid, device.library_uuid
    has_device_pair = bool(device_uuid and library_uuid)
    corrected_from = ""
    if verifier is not None and has_device_pair:
        checked = verifier(device_uuid, library_uuid)
        if checked is None:
            footprint_verified = UNKNOWN
        else:
            # The *library's* spelling is the vocabulary (`R0402`), and the
            # project's document title is a copy of it that can differ in case
            # (`r0402`) or be stale. So the library's answer is adopted, and a
            # difference is recorded rather than left as a silent mismatch.
            footprint_verified = TRUE
            if checked != footprint_name:
                corrected_from = footprint_name
                footprint_name = checked
    basic, basic_note = basic_flag(attributes)
    value = (attributes.get("Value") or "").strip()
    mpn = (attributes.get("Manufacturer Part") or "").strip()

    # The **placement's** designator, not `attributes["Designator"]`: the latter
    # is the library device's own prefix and can be `?` or stale, while the
    # placement is the one fact the board is unambiguous about. A capacitor
    # placed at `C1` whose device says `?` used to fall into `part.*` (643A-8).
    category = category_of(footprint_name, designator)
    key = make_key(
        category=category,
        value=value,
        mpn=mpn,
        footprint_name=footprint_name,
        title=device.display_title or device.title,
        lcsc=lcsc,
    )

    datasheet = corrections.datasheet_for(lcsc) if corrections else None

    notes: list[str] = []
    if override is not None and override.note:
        notes.append(override.note)
    if basic_note:
        notes.append(basic_note)
    if not footprint_name:
        notes.append(
            "the project's footprint document could not be read, so the library "
            "footprint name is empty (no name is guessed from the C-number)"
        )
    if corrected_from:
        notes.append(
            f"the library spells this footprint {footprint_name!r}; the project's "
            f"document said {corrected_from!r}. The library's spelling is kept "
            "(006b's vocabulary rule)."
        )
    if footprint_verified is UNKNOWN and verifier is not None and has_device_pair:
        notes.append(
            "the bridge could not be asked about this footprint name; it stays "
            "unverified rather than being assumed correct"
        )

    return PartEntry(
        key=key,
        value=value,
        mpn=mpn,
        lcsc=lcsc,
        manufacturer=(attributes.get("Manufacturer") or "").strip(),
        deviceUuid=device_uuid,
        libraryUuid=library_uuid,
        footprint_name=footprint_name,
        footprint_name_verified=footprint_verified,
        params=parameters_of(attributes),
        datasheetUrl=(attributes.get("Datasheet") or "").strip(),
        datasheetPdfUrl=datasheet.pdfUrl if datasheet is not None else "",
        basic=basic,
        provenance=PartProvenance(
            kind="board-extract",
            source=source_label(project.path),
            designators=[f"{designator}@{board}"],
            note=device.display_title or device.title,
        ),
        notes=notes,
    )


#: Fields a merge compares when the same C-number arrives from two boards. A
#: disagreement is *recorded*; the first value wins so the result is
#: deterministic, and the note says what the other board said.
_COMPARED_FIELDS = ("mpn", "manufacturer", "value", "footprint_name", "deviceUuid", "libraryUuid")


#: The fields whose value comes from the **live library** rather than from a
#: board: `lib.footprint.get` settles the spelling, and the run that asked is the
#: only thing that can say whether it did. An offline harvest cannot reproduce
#: them — which is a property of the *question*, not a weakness of the harvest —
#: so a comparison that claims anything without a bridge must set them aside, and
#: `--check --verify` is the comparison that does not have to.
#:
#: The rule lives here, in one place, because two copies of "which fields are
#: bridge-decided" is how a checker and its author stop agreeing.
BRIDGE_DECIDED_FIELDS = ("footprint_name", "footprint_name_verified")

#: Notes that only a bridge run can write. They are the *prose* half of the same
#: fact as `BRIDGE_DECIDED_FIELDS`: comparing them against a harvest that had no
#: bridge would report a difference in wording rather than in data.
BRIDGE_DECIDED_NOTE_MARKERS = ("spelling is kept", "could not be asked")

#: Library-level notes that exist because a bridge **ran**, not because of what
#: the boards say. `--verify` upgrades entries (`footprint_name` /
#: `footprint_name_verified` + the "spelling is kept" note), which is exactly
#: what retires the two spelling tallies: a name that was only ever spelled one
#: way stops being one once the live library answers for it. So a comparison
#: that had no bridge must set them aside as well — and the rule lives here so
#: the tool and the tests cannot write two versions of it.
#:
#: Matched by *marker* rather than by prefix: the note opens with a count, which
#: changes as soon as a board is added.
BRIDGE_DECIDED_LIBRARY_NOTE_MARKERS = (
    "footprint name(s) were spelled differently",
    "footprint name(s) are stored as their only source",
)


def strip_bridge_decided_notes(notes: list[str]) -> list[str]:
    """Library notes without the tallies only a bridge run resolves."""
    return [
        note
        for note in notes
        if not any(marker in note for marker in BRIDGE_DECIDED_LIBRARY_NOTE_MARKERS)
    ]


def spelling_notes(parts: list[PartEntry]) -> list[str]:
    """The library notes the footprint-spelling pass owes the reader.

    One definition, because the tool that writes the shelf and the tests that
    check it must count the same things the same way. Both tallies are
    *only* about what the boards spelled: `--verify` retires them by answering
    the question from the live library (see `BRIDGE_DECIDED_LIBRARY_NOTE_MARKERS`).
    """
    notes: list[str] = []
    spellings = sum(1 for p in parts if any("case-preserving" in n for n in p.notes))
    if spellings:
        notes.append(
            f"{spellings} footprint name(s) were spelled differently by different "
            "sources (a local project case-folds document titles; an export keeps "
            "the library's case). The case-preserving spelling is kept; "
            "`--verify` settles it against the live library."
        )
    folded_only = sum(
        1
        for p in parts
        if p.footprint_name and p.footprint_name == p.footprint_name.lower()
    )
    if folded_only:
        notes.append(
            f"{folded_only} footprint name(s) are stored as their only source "
            "spelled them, which for a local project is case-folded by the "
            "editor. Nothing is upper-cased here — a name with no second "
            "spelling has no evidence behind a rewrite. `--verify` replaces "
            "them with the library's own spelling."
        )
    return notes


def strip_bridge_decided(part: dict) -> dict:
    """A serialised entry without the fields (and notes) only a bridge settles."""
    clone = dict(part)
    for field_name in BRIDGE_DECIDED_FIELDS:
        clone.pop(field_name, None)
    clone["notes"] = [
        note
        for note in clone.get("notes", [])
        if not any(marker in note for marker in BRIDGE_DECIDED_NOTE_MARKERS)
    ]
    return clone


def prefer_footprint_spelling(first: str, second: str) -> tuple[str, bool]:
    """``(name, folded)`` for two spellings of the **same** footprint name.

    Measured 2026-09-16: the same footprint arrives as ``R0603`` from an
    ``.epro2`` export and ``r0603`` from an ``.eprj2`` local project — the
    editor's project database stores document titles case-folded, while the
    export is the library document as serialised. The library's own spelling is
    the case-preserving one (006b read ``R0402`` straight out of
    ``lib.footprint.get``), so when one candidate is the lowercase image of the
    other, that one is the folded copy.

    Returns ``(kept, was_folded)``. A difference that is *not* case-only is not
    this function's business — the caller records it as the disagreement it is.
    """
    if first == second or first.lower() != second.lower():
        return (first, False)
    first_folded = first == first.lower()
    second_folded = second == second.lower()
    if first_folded and not second_folded:
        return (second, True)
    return (first, False)


def _board_names(entry: PartEntry) -> list[str]:
    """The boards an entry's history names, sorted and unique.

    Read from the **designators** (``"R1@pillbox"``), which is the record the
    harvest writes per placement, and only fall back to the provenance label if
    an entry has no ``@board`` suffix at all (a curated entry, a hand-built one).
    """
    names: list[str] = []
    for designator in entry.provenance.designators:
        board = designator.partition("@")[2].strip()
        if board and board not in names:
            names.append(board)
    if not names:
        for label in _source_labels(entry.provenance.source):
            stem = Path(label).stem
            if stem and stem not in names:
                names.append(stem)
    return sorted(names)


def _conflict_origin(into: PartEntry, other: PartEntry) -> str:
    """Which board said what — the half of a conflict 643A-6 left out.

    ``into`` and ``other`` are the two *sides* of one merge, so this is called
    before ``_merge`` folds their histories together. When both sides name the
    same board the line says so: since a board's own duplicates are merged too
    (643A-2), "two boards disagree" is not the only case any more.
    """
    kept = _board_names(into)
    theirs = _board_names(other)
    kept_text = ", ".join(repr(name) for name in kept) or "an unnamed source"
    other_text = ", ".join(repr(name) for name in theirs) or "an unnamed source"
    if kept and kept == theirs:
        return f" (both on {kept_text} — the same board, two placements)"
    return f" (kept on {kept_text}, other on {other_text})"


def _merge(into: PartEntry, other: PartEntry, conflicts: list[str]) -> None:
    """Fold a second occurrence into an entry, keeping the history and honesty."""
    # Captured **before** the designator histories are folded: once they are one
    # list, the two sides can no longer be told apart, and a conflict that does
    # not say which board kept and which was refused is half a fact (643A-6).
    origin = _conflict_origin(into, other)
    for designator in other.provenance.designators:
        if designator not in into.provenance.designators:
            into.provenance.designators.append(designator)
    if other.provenance.note and other.provenance.note != into.provenance.note:
        into.provenance.note = f"{into.provenance.note}; {other.provenance.note}"
    # The source list is a **set of labels rendered sorted**, not a log. It used
    # to be appended in encounter order, which made the artifact depend on the
    # order the operator listed `--sources` on the command line — so "the same
    # sources produce the same file" was true only for one particular argument
    # order. A provenance list has no meaningful order to preserve.
    labels = {*_source_labels(into.provenance.source), *_source_labels(other.provenance.source)}
    into.provenance.source = "; ".join(sorted(labels))
    for field_name in _COMPARED_FIELDS:
        mine = getattr(into, field_name)
        theirs = getattr(other, field_name)
        if not mine and theirs:
            setattr(into, field_name, theirs)
            continue
        if not mine or not theirs or mine == theirs:
            continue
        if field_name == "footprint_name":
            kept, was_folded = prefer_footprint_spelling(mine, theirs)
            if kept != mine:
                setattr(into, field_name, kept)
                into.notes.append(
                    f"the sources spell this footprint {kept!r} and "
                    f"{mine if kept == theirs else theirs!r}; the case-preserving "
                    "spelling is kept (a local project case-folds document titles)"
                )
            elif kept.lower() == theirs.lower():
                # Same name, different case, and the first spelling already wins:
                # not a disagreement, so no conflict entry.
                pass
            continue
        conflicts.append(
            f"{into.lcsc}: {field_name} disagrees between sources — "
            f"kept {mine!r}, other source says {theirs!r}{origin}"
        )
    for key, value in other.params.items():
        if key not in into.params:
            into.params[key] = value
        elif into.params[key] != value:
            conflicts.append(
                f"{into.lcsc}: parameter {key!r} disagrees — "
                f"kept {into.params[key]!r}, other source says {value!r}{origin}"
            )
    if into.basic is UNKNOWN and other.basic is not UNKNOWN:
        into.basic = other.basic
    elif (
        into.basic is not UNKNOWN
        and other.basic is not UNKNOWN
        and into.basic != other.basic
    ):
        conflicts.append(
            f"{into.lcsc}: JLCPCB Part Class disagrees between sources — "
            f"kept basic={into.basic}, other source says basic={other.basic}{origin}"
        )
    if not into.datasheetUrl and other.datasheetUrl:
        into.datasheetUrl = other.datasheetUrl
    if not into.datasheetPdfUrl and other.datasheetPdfUrl:
        into.datasheetPdfUrl = other.datasheetPdfUrl
    for note in other.notes:
        if note not in into.notes:
            into.notes.append(note)


def _source_labels(source: str) -> list[str]:
    """The labels inside a `provenance.source` string (`"; "`-joined)."""
    return [part.strip() for part in source.split(";") if part.strip()]


def _unboarded(designator: str) -> str:
    """``"R1@smart_pillbox"`` -> ``"R1"`` — the designator, without its board.

    The board half is the source file's stem, which is exactly the thing a copy
    of the project does not preserve. Anything comparing *content* has to drop
    it, or every renamed copy looks like a different board.
    """
    return designator.partition("@")[0]


def content_digest(report: SourceReport, entries: list[PartEntry]) -> str:
    """A digest of **what a board contributes**, blind to where it came from.

    Two files holding the same project must hash the same, whatever they are
    called and whichever directory they sit in, so nothing path-shaped enters
    the payload: the provenance's ``source`` label is dropped and the
    ``@board`` suffix is stripped from every designator. Everything else that
    the harvest actually *takes* from the board stays: the entries (with their
    params and notes), how many placements there were, and the devices that were
    abstract, dangling or never placed. A board that merely stops placing a
    library device is a different contribution and hashes differently.

    ``entries`` are the **raw, one-per-placement** entries — what
    :func:`_entry_for` produced, before any merge. That is deliberate: the
    disagreement between two descriptions of one C-number is a fact *about the
    data*, and its representation as data is those two raw entries. Hashing the
    merged entry plus ``report.conflicts`` would have put **prose** in the
    payload, and the prose names boards (643A-6) — so a renamed copy would hash
    differently from its original and be refused as a second, divergent project
    for the sole reason that the copy has a different name.
    """
    bodies = [_digest_entry(entry) for entry in entries]
    # Sorted by the serialised body, not by C-number: two raw entries can share
    # one C-number (that is exactly the disagreement above), and the digest must
    # not depend on the order the board happened to place them in.
    bodies.sort(
        key=lambda body: json.dumps(
            body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
    )
    payload = {
        "entries": bodies,
        "placements": report.placements,
        "abstract": sorted(report.placeholder_devices),
        "dangling": sorted(report.missing_devices),
        "unused": report.unused_devices,
    }
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _digest_entry(entry: PartEntry) -> dict:
    """One entry, with the two source-shaped facts removed (see the digest)."""
    body = entry_to_json(entry)
    provenance = dict(body.get("provenance") or {})
    provenance.pop("source", None)
    provenance["designators"] = sorted(_unboarded(d) for d in provenance.get("designators", []))
    body["provenance"] = provenance
    return body


def _resolve_keys(entries: list[PartEntry]) -> None:
    """Give every entry a key, suffixing the ones whose base key is ambiguous.

    A base key claimed by more than one C-number is suffixed for **all** of its
    claimants, so nobody owns an ambiguous name and the result does not depend
    on iteration order. Measured on the real data: two different 100nF 0805
    capacitors (`C49678`, `C28233`) share the base key `cap.100n_0805`.
    """
    claimants: dict[str, set[str]] = {}
    for entry in entries:
        claimants.setdefault(entry.key, set()).add(entry.lcsc or entry.deviceUuid)
    for entry in entries:
        if len(claimants.get(entry.key, ())) > 1:
            suffix = (entry.lcsc or entry.deviceUuid).lower()
            entry.key = f"{entry.key}.{suffix}"
            entry.notes.append(
                "key disambiguated with the C-number: more than one part shares "
                "the value/footprint slug"
            )


def harvest_board(
    path: str | Path,
    *,
    verifier: Verifier | None = None,
    corrections: "LibraryCorrections | None" = None,
) -> tuple[list[PartEntry], SourceReport]:
    """Harvest one board. A file that cannot be read is **reported**, not faked."""
    source = Path(path)
    report = SourceReport(path=str(source), board=source.stem)
    try:
        project = load_board_source(source)
    except LocalProjectError as exc:
        report.skipped_reason = str(exc)
        return ([], report)
    report.kind = project.kind
    # Read from the file, never guessed from its name: `project_uuid` is empty
    # for a reader that found no such row (643A-5).
    report.project_uuid = project.project_uuid

    report.placements = len(project.placements)
    # One definition of "which devices this board is harvested for" — the bridge
    # verification asks about exactly the same set (see `devices_to_verify`).
    placed = placed_devices(project)
    report.missing_devices.extend(placed.missing)
    report.placeholder_devices.extend(placed.placeholders)

    entries: list[PartEntry] = []
    #: One **raw** entry per placement, exactly as `_entry_for` produced it, kept
    #: for the digest: merging mutates the surviving entry, so these are copies.
    #: See `content_digest` for why the digest may not hash the merged result.
    raw: list[PartEntry] = []
    by_lcsc: dict[str, PartEntry] = {}
    seen: set[tuple[str, str]] = set()
    # The **full list**, not the one-device-per-designator projection: a
    # designator placed twice with two devices owes the shelf both of them
    # (643A-4). Sorted by designator only — a stable sort, because the device
    # half of the pair has no order worth imposing (and is not comparable).
    for designator, device in sorted(placed.placements, key=lambda pair: pair[0]):
        if (designator, device.uuid) in seen:
            # One designator naming the *same* device twice is one placement
            # fact, repeated — a second entry would invent a duplicate part.
            continue
        seen.add((designator, device.uuid))
        entry = _entry_for(
            project, device, designator, report.board, verifier, corrections
        )
        raw.append(copy.deepcopy(entry))
        existing = by_lcsc.get(entry.lcsc)
        if existing is None:
            by_lcsc[entry.lcsc] = entry
            entries.append(entry)
        else:
            # One part placed twice is one entry with two designators; the same
            # C-number on two designators is the normal case (decoupling caps),
            # not a duplicate to be dropped. A disagreement found here belongs to
            # this board's report — dropping the list is how 643A-2 lost it.
            _merge(existing, entry, report.conflicts)

    used = {device.uuid for _designator, device in placed.placements}
    # A placement with no usable reference was still **placed**: counting it as
    # unused would say the library part is on no board when it is (643A-9).
    used.update(placed.unannotated_devices)
    report.unused_devices = sum(
        1 for uuid, device in project.devices.items() if uuid not in used and is_curatable(device)
    )
    if placed.unannotated:
        report.notes.append(
            f"{len(placed.unannotated)} placement(s) were skipped because the "
            "designator names no position ("
            + ", ".join(placed.unannotated)
            + "): an unannotated placement is not evidence of where a part sits, "
            "so it is neither curated nor asked about — the device is still "
            "counted as placed, not as unused"
        )
    report.real_parts = len(by_lcsc)
    report.entries = len(entries)
    report.notes.extend(project.notes)
    # Computed last, because it is a digest of the whole contribution — from the
    # raw per-placement entries, never from the conflict prose (see the function).
    report.content_digest = content_digest(report, raw)
    return (entries, report)


def _apply_curated(
    ordered: list[PartEntry],
    by_lcsc: dict[str, PartEntry],
    corrections: "LibraryCorrections",
) -> None:
    """Apply the sidecar's ``curated`` section (task 011b).

    For a C-number the boards supplied, the payload's fields win — the boards
    cannot know a datasheet's numbers. For a C-number on **no** source, the
    payload must be a complete entry and joins the shelf. Either way the merge
    runs through :func:`entry_from_json`, so a curated field that cannot form
    a valid entry fails the harvest here rather than poisoning the shelf.
    """
    for lcsc, record in sorted(corrections.curated.items()):
        existing = by_lcsc.get(lcsc)
        if existing is not None:
            body = {**entry_to_json(existing), **record.fields}
        else:
            body = {"lcsc": lcsc, **record.fields}
        entry = entry_from_json(body, f"curated[{lcsc}]")
        if record.note:
            entry.notes.append(record.note)
        datasheet = corrections.datasheet_for(lcsc)
        if datasheet is not None:
            entry.datasheetPdfUrl = datasheet.pdfUrl
        if existing is None:
            by_lcsc[lcsc] = entry
            ordered.append(entry)
        else:
            ordered[ordered.index(existing)] = entry


def _project_identity_conflict(
    report: SourceReport, label: str, representatives: dict[str, SourceReport]
) -> tuple[str, str]:
    """Is this board a **copy** of a project already harvested, or a conflict?

    Returns ``(skip_reason, conflict)``; both empty means "go ahead and merge".
    The first source for a non-empty ``projectUuid`` is registered as that
    project's representative and merged normally. A later source with the same
    uuid is either

    * a **copy** — the harvested content hashes the same, so it is recorded as
      ``duplicate_of`` and skipped: merging it again would add a second
      designator history for parts that were placed once, and a duplicate
      ``library.sources`` label for a project the shelf already has; or
    * a **contradiction** — same uuid, different content. Neither merged nor
      overwritten: the source is skipped and the disagreement is named, because
      "two different boards stamped with one uuid" is a fact about the projects
      that no harvest may settle by itself.

    A board with **no** uuid (an ``.epro2`` export) never reaches either branch:
    it keeps the old merge path. A title or a path is not an identity, so none is
    ever promoted into one here (643A-5).
    """
    uuid = report.project_uuid
    if not uuid:
        return ("", "")
    first = representatives.get(uuid)
    if first is None:
        representatives[uuid] = report
        return ("", "")
    representative = source_label(first.path)
    if report.content_digest == first.content_digest:
        report.duplicate_of = representative
        return (
            f"a copy of the project already harvested from {representative}: "
            f"projectUuid {uuid!r} and the harvested content both match, so it is "
            "not merged again (that would invent a second designator history for "
            "parts that were placed once)",
            "",
        )
    return (
        f"same projectUuid {uuid!r} as {representative} but different harvested "
        f"content: {label} is refused instead of being merged into it, and "
        "neither board is silently dropped",
        f"projectUuid {uuid!r} is claimed by two boards whose harvested content "
        f"differs — kept {representative}, refused {label} (nothing was merged; "
        "re-export the copy, or give the second project its own uuid)",
    )


def harvest(
    sources: list[str | Path],
    *,
    notes: list[str] | None = None,
    verifier: Verifier | None = None,
    corrections: "LibraryCorrections | None" = None,
) -> HarvestResult:
    """Harvest every source and merge them into one library.

    Merging is by **LCSC C-number**: that is the one key that means "the same
    physical part", which is why the identity is looked up by it rather than by
    MPN or by the project-local device uuid.

    ``corrections`` are the facts the boards cannot supply (see
    ``core/parts.py::LibraryCorrections``). They enter here rather than being
    edited into the file, so the library stays a deterministic function of
    *sources + corrections* and an offline `--check` keeps its meaning.
    """
    result = HarvestResult()
    by_lcsc: dict[str, PartEntry] = {}
    ordered: list[PartEntry] = []
    #: projectUuid -> the report that represents that project: the **first in
    #: stable source order**, never the first one typed on the command line.
    representatives: dict[str, SourceReport] = {}
    # The walk order is the merge order, and the merge keeps the first value it
    # sees — so the order has to be a property of the sources, not of the
    # operator's command line (643A-7). `source_label` is the same string the
    # provenance records; the raw path breaks the tie.
    for path in sorted(sources, key=lambda item: (source_label(item), str(Path(item)))):
        entries, report = harvest_board(
            path, verifier=verifier, corrections=corrections
        )
        result.sources.append(report)
        if not report.ok:
            continue
        label = source_label(path)
        skip_reason, conflict = _project_identity_conflict(
            report, label, representatives
        )
        if skip_reason:
            report.skipped_reason = skip_reason
            if conflict:
                result.conflicts.append(conflict)
            continue
        # A board's own conflicts come first-hand: it already settled them
        # against its own duplicates (643A-2), and they are the same kind of
        # fact as the cross-board ones below.
        result.conflicts.extend(report.conflicts)
        # A source is listed once: the shelf's source list is the set of boards
        # it came from, and naming one path twice does not make it two boards.
        if label not in result.library.sources:
            result.library.sources.append(label)
        for entry in entries:
            existing = by_lcsc.get(entry.lcsc)
            if existing is None:
                by_lcsc[entry.lcsc] = entry
                ordered.append(entry)
            else:
                _merge(existing, entry, result.conflicts)

    if corrections is not None and corrections.curated:
        _apply_curated(ordered, by_lcsc, corrections)

    _resolve_keys(ordered)
    result.library.parts = sorted(ordered, key=lambda p: p.key)
    result.library.notes = list(notes or []) + spelling_notes(result.library.parts)
    missing_pdf = sum(1 for p in result.library.parts if not p.datasheetPdfUrl)
    if missing_pdf and any(p.datasheetUrl for p in result.library.parts):
        result.library.notes.append(
            "the source boards declare a web datasheet page; the directly "
            "readable `datasheetPdfUrl` comes from the product endpoint, which "
            "needs the network, so it is recorded in the corrections sidecar by "
            f"`tools/backfill_datasheets.py`. {missing_pdf} entr(ies) carry no "
            "PDF link — a part the service does not answer for stays empty "
            "rather than being guessed."
        )
    result.report = describe(result)
    return result


def describe(result: HarvestResult) -> list[str]:
    """Human-readable summary — the numbers the acceptance asks to be reported."""
    lines: list[str] = []
    for source in result.sources:
        if not source.ok:
            lines.append(f"skip {source.board}: {source.skipped_reason}")
            continue
        lines.append(
            f"{source.board} [{source.kind}]: {source.placements} placements -> "
            f"{source.entries} entries ({source.real_parts} distinct C-number(s)); "
            f"{len(source.placeholder_devices)} abstract device(s) skipped, "
            f"{source.unused_devices} library device(s) unused"
        )
        if source.placeholder_devices:
            lines.append(
                "    abstract (no LCSC, cannot be curated): "
                + ", ".join(sorted(source.placeholder_devices))
            )
        if source.missing_devices:
            lines.append(
                "    dangling device reference(s): " + ", ".join(source.missing_devices)
            )
        for note in source.notes:
            lines.append(f"    note: {note}")
    lines.append(
        f"library: {result.entries} entries from "
        f"{sum(1 for s in result.sources if s.ok)} board(s)"
    )
    if result.conflicts:
        lines.append(f"conflicts recorded ({len(result.conflicts)}):")
        lines.extend(f"    {line}" for line in result.conflicts)
    return lines


def reconcile_counts(result: HarvestResult) -> dict[str, int]:
    """Distinct entries per source board — the "reconcile with the board" check.

    An entry counts once per board it was seen on, so a part shared by two
    boards appears in both totals and the sum exceeds the library size by
    exactly the number of shared parts. That is the property the acceptance
    asks to be checkable: every entry names a designator on the board it claims,
    and re-harvesting changes nothing.
    """
    counts: dict[str, int] = {}
    for entry in result.library.parts:
        for board in {d.partition("@")[2] for d in entry.provenance.designators}:
            if board:
                counts[board] = counts.get(board, 0) + 1
    return dict(sorted(counts.items()))


__all__ = [
    "BASIC_CLASS_EVIDENCE",
    "BRIDGE_DECIDED_FIELDS",
    "BRIDGE_DECIDED_LIBRARY_NOTE_MARKERS",
    "BRIDGE_DECIDED_NOTE_MARKERS",
    "FOOTPRINT_UUID_PATHS",
    "HarvestError",
    "HarvestResult",
    "NON_PARAM_KEYS",
    "PlacedDevices",
    "SourceReport",
    "Verifier",
    "basic_flag",
    "content_digest",
    "describe",
    "devices_to_verify",
    "footprint_uuid_of_device",
    "harvest",
    "harvest_board",
    "is_curatable",
    "parameters_of",
    "placed_devices",
    "prefer_footprint_spelling",
    "reconcile_counts",
    "source_label",
    "spelling_notes",
    "strip_bridge_decided",
    "strip_bridge_decided_notes",
    "supplier_part",
]
