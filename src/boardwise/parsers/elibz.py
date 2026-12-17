"""One library symbol out of a single-symbol container.

Two containers live here, and neither is a project:

* ``.elibz2`` (038Q4) — a ZIP holding one ``.elibu`` record stream and one
  ``symbol2.json`` manifest, read by :func:`load_elibz2_symbol`;
* the reference library's ``kind="symbol"`` JSON (710A) — one outer object
  whose ``symbolDoc`` is the record stream itself, read by
  :func:`load_symbol_json`.

SS34/BSS138 measured 2026-12-14: the JSON carries exactly one unit, one PART
and one SYMBOL ``DOCHEAD``, and its outer ``symbolUuid``, ``units[0].id``,
``units[0].pins``(order) and ``name`` agree with that stream. That is the
single-unit shape. 710B measured the one multi-unit file in the public corpus
(``STM32MP157DAB1``): still exactly one SYMBOL ``DOCHEAD``, but four PARTs,
four ``units`` in the same order, and every ``PIN``/``ATTR``/``RECT``/``POLY``/
``CIRCLE`` row naming the PART it belongs to by ``partId``. Both shapes are
read here; a profile is always **one unit's** records, and the combined
detail/graphics are kept as the file's own fidelity, never as a drawable
instance. Anything else is refused, not repaired.

The rest of this docstring is about the ``.elibz2`` container.

``lib.symbol_file.get`` hands back the Byte-complete file of one library
symbol; on EasyEDA Pro 4.1.93 a public LCSC **symbol** arrives as an
``.elibz2`` ZIP holding exactly two members — one ``.elibu`` record stream and
one ``symbol2.json`` manifest (measured 2026-11-11 on the AMS1117-3.3 symbol,
``outputs/review/038q3/container-identity.json``).

This module reads that container for **one** symbol and refuses everything it
was not measured to handle. Two facts about the measured stream drive the whole
design:

* the stream carries **two identical ``SYMBOL`` ``DOCHEAD``s** for the same
  uuid: the first segment holds ``META``, the second the ``CANVAS``/``PART``/
  ``RECT``/``PIN``/``ATTR`` body. Feeding that stream to the project reader is
  what produced a correct body box with **0 pins** — the symbol merge in
  :func:`boardwise.parsers.schematic._collect_symbols` is first-wins per uuid,
  so the ``META``-only first copy won and the second copy's pins were dropped
  as a conflicting library document. The fix belongs **here**, not in the
  project path: the same uuid appearing twice in a project archive is a real
  disagreement and must keep its first-wins reading.
* the ``Pin Name``/``Pin Number``/``Pin Type`` attributes name their pin
  through ``parentId == <PIN row's own id>``, so this container is read with
  ``pin_key="pin_id"``. That is a statement about *this* stream, not a
  re-classification of ``.epro2`` (V3 keys by the synthesised ``e<zIndex>``).

What is **not** claimed here: ``.elibz`` (folder form) is unread, one symbol
per archive only, and the profile carries the same gaps the shared collector
always had (no text records — see
:func:`boardwise.core.symbolprofile.from_parsed_symbol`'s notes). A ``PIN``
row's own ``length`` / ``rotation`` **do** reach
:class:`boardwise.parsers.schematic.SymbolDetail` and the profile, exactly as
on every other container; nothing here upgrades a value the row did not state.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from ..core.symbolprofile import SymbolProfile, from_parsed_symbol
from .epru_stream import EpruRecord, ParseStats, iter_epru_records
from .schematic import (
    SymbolDetail,
    SymbolGraphic,
    _iter_schematic_records,
    _symbol_details_from_records,
    _symbol_graphics_from_records,
)

#: The one stream member, by lower-cased suffix: the host names it after the
#: editor that wrote it (``ProLib_pc_2026-11-11.elibu``), so the name is not a
#: constant — only the suffix is.
_STREAM_SUFFIX = ".elibu"

#: The manifest member, by exact name.
_MANIFEST_NAME = "symbol2.json"

#: ``symbol2.json``'s ``docType`` for a symbol (measured: 2).
_SYMBOL_DOC_TYPE = 2

#: Attribute keys that name a pin. Same three the shared collector files by
#: ``parentId``; this reader needs them to prove every ``PIN`` row has exactly
#: one number before it hands the records over.
_PIN_ATTR_KEYS = ("Pin Number", "Pin Name", "Pin Type")

#: Declared sizes are checked **before** anything is decompressed, which is the
#: only place a ZIP bomb can be stopped: ``testzip()`` and ``read()`` both expand
#: the member. A single LCSC symbol stream measured 8.9 kB, so these caps are
#: three orders of magnitude above the measured shape.
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_MEMBER_BYTES = 4 * 1024 * 1024
MAX_TOTAL_MEMBER_BYTES = 8 * 1024 * 1024
MAX_COMPRESSION_RATIO = 512


class Elibz2Error(ValueError):
    """The container, the manifest or the stream is not the shape this reads.

    One refusal type for the whole read, because every caller answer is the same
    — "this file is not the one symbol you asked for, here is why" — and the
    message always names the concrete reason rather than "invalid file".
    """


@dataclass(frozen=True)
class Elibz2Symbol:
    """One symbol read out of an ``.elibz2`` container, with its provenance."""

    #: The parsed symbol, in the shape the shared collector produces.
    detail: SymbolDetail
    #: SHA-256 of the container file itself — the identity a caller can quote
    #: without shipping a host path.
    archive_sha256: str
    #: SHA-256 of the decoded ``.elibu`` stream inside it.
    stream_sha256: str
    #: The stream member's name, kept because the host derives it from the
    #: writing editor and it is the only per-file fact the manifest omits.
    stream_member: str
    symbol_uuid: str
    library_uuid: str
    #: ``display_title`` from ``symbol2.json``, already proven equal to the
    #: stream's own ``META.title``.
    title: str
    #: ``editVersion`` of the ``SYMBOL`` ``DOCHEAD`` (measured: ``4.1.93``).
    editor_version: str
    #: How many ``SYMBOL`` ``DOCHEAD``s the stream carried. Measured shape: 2.
    symbol_head_count: int

    @property
    def source(self) -> str:
        """The ``SymbolProfile.source`` string: container identity, no host path."""
        return f"elibz2:{self.symbol_uuid}:sha256:{self.archive_sha256}"

    def symbol_profile(self) -> SymbolProfile:
        """The auditable :class:`SymbolProfile` for this symbol.

        Goes through the one shared mapper, so the pin directions (derived from
        the PIN row's rotation when it states one, from the body box otherwise),
        the pin lengths and the electrical roles (from the pin-name table) are
        exactly what every other profile in the tree carries. Two notes are
        appended for what is specific to this container — and none of them
        upgrades a *derived* value into something the file stated.
        """
        profile = from_parsed_symbol(self.detail, source=self.source)
        profile.notes = [
            *profile.notes,
            f"container: .elibz2 archive sha256:{self.archive_sha256}, stream "
            f"sha256:{self.stream_sha256}, {self.symbol_head_count} SYMBOL "
            "DOCHEAD(s) merged as continuation segments because their head "
            "bodies are identical; a differing repeat is refused, never merged",
            "pin numbers: read from the Pin Number attribute filed by the PIN "
            "row's own id (pin_id) — this container's own key, not a claim that "
            "the stream is an eprj3 project",
        ]
        return profile


def _member_path_problem(name: str) -> str:
    """Why ``name`` is not an acceptable member name, or ``""``.

    A flat member list is what the measured archive has, and it is also the
    only shape whose extraction target is unambiguous: an absolute path, a
    drive letter or a ``..`` component decides where the member *would* land,
    and this reader never wants to know that.
    """
    if not name:
        return "empty member name"
    if name.startswith(("/", "\\")):
        return f"absolute member path {name!r}"
    if "\\" in name:
        return f"backslash in member path {name!r}"
    if len(name) > 1 and name[1] == ":":
        return f"drive-letter member path {name!r}"
    if any(part == ".." for part in name.split("/")):
        return f"parent traversal in member path {name!r}"
    if "/" in name:
        return f"member path {name!r} is not flat"
    return ""


def _read_members(archive: zipfile.ZipFile) -> dict[str, tuple[str, bytes]]:
    """Validate the container and return ``{lower-cased name: (name, bytes)}``.

    The lower-cased key is the *lookup* (the host's own casing is not a
    contract), while the stored real name is what a caller gets to quote.
    """
    infos = archive.infolist()
    names = [info.filename for info in infos]
    if len(set(names)) != len(names):
        raise Elibz2Error(
            "the archive repeats a member name, so which copy is the file is "
            f"undecidable: {sorted(names)}"
        )
    for info in infos:
        problem = _member_path_problem(info.filename)
        if problem:
            raise Elibz2Error(problem)
    if any(info.flag_bits & 0x1 for info in infos):
        raise Elibz2Error(
            "the archive has encrypted members; an .elibz2 symbol file is never "
            "encrypted, and this reader has no key"
        )
    streams = [i for i in infos if i.filename.lower().endswith(_STREAM_SUFFIX)]
    manifests = [i for i in infos if i.filename.lower() == _MANIFEST_NAME]
    if len(streams) != 1:
        raise Elibz2Error(
            f"expected exactly one *{_STREAM_SUFFIX} member, found {len(streams)}; "
            f"members are {sorted(names)}"
        )
    if len(manifests) != 1:
        raise Elibz2Error(
            f"expected exactly one {_MANIFEST_NAME}, found {len(manifests)}; "
            f"members are {sorted(names)}"
        )
    extras = sorted(
        name for name in names if name not in (streams[0].filename, manifests[0].filename)
    )
    if extras:
        raise Elibz2Error(
            f"the archive carries members this single-symbol contract does not "
            f"read: {extras}"
        )
    # Declared sizes first, decompression second: `testzip()` and `read()` are
    # both the amplification a bomb wants.
    total = 0
    for info in (streams[0], manifests[0]):
        if info.file_size > MAX_MEMBER_BYTES:
            raise Elibz2Error(
                f"member {info.filename!r} declares {info.file_size} bytes, over "
                f"the {MAX_MEMBER_BYTES}-byte cap for one symbol file"
            )
        total += info.file_size
        if info.compress_size and info.file_size > 1024 * 1024:
            ratio = info.file_size / info.compress_size
            if ratio > MAX_COMPRESSION_RATIO:
                raise Elibz2Error(
                    f"member {info.filename!r} declares a {ratio:.0f}:1 expansion, "
                    "which is a decompression bomb, not a symbol stream"
                )
    if total > MAX_TOTAL_MEMBER_BYTES:
        raise Elibz2Error(
            f"the archive declares {total} bytes across its members, over the "
            f"{MAX_TOTAL_MEMBER_BYTES}-byte cap"
        )
    damaged = archive.testzip()
    if damaged is not None:
        raise Elibz2Error(f"member {damaged!r} fails its CRC check")

    out: dict[str, tuple[str, bytes]] = {}
    for info in (streams[0], manifests[0]):
        try:
            out[info.filename.lower()] = (info.filename, archive.read(info))
        except (RuntimeError, zipfile.BadZipFile) as exc:
            raise Elibz2Error(f"member {info.filename!r} cannot be read ({exc})") from exc
    return out


def _decode(raw: bytes, what: str) -> str:
    """Strict UTF-8 (BOM tolerated) for both members.

    ``errors="replace"`` would let a damaged byte become U+FFFD inside a title
    or a pin name and then be reported as a symbol that says that, so the read
    fails instead.
    """
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Elibz2Error(f"{what} is not valid UTF-8 ({exc})") from exc


def _manifest_identity(
    raw: bytes, symbol_uuid: str, library_uuid: str
) -> str:
    """Validate ``symbol2.json`` against the request. Returns the display title."""
    text = _decode(raw, _MANIFEST_NAME)
    try:
        manifest = json.loads(text)
    except ValueError as exc:
        raise Elibz2Error(f"{_MANIFEST_NAME} is not JSON ({exc})") from exc
    if not isinstance(manifest, dict):
        raise Elibz2Error(f"{_MANIFEST_NAME} is not a JSON object")
    for key in ("devices", "footprints", "panelLibs"):
        value = manifest.get(key)
        if value not in (None, {}):
            raise Elibz2Error(
                f"{_MANIFEST_NAME} carries {key} content; a single-symbol file "
                "does not, and this reader will not pick one of them"
            )
    symbols = manifest.get("symbols")
    if not isinstance(symbols, dict) or not symbols:
        raise Elibz2Error(f"{_MANIFEST_NAME} lists no symbols")
    if symbol_uuid not in symbols:
        raise Elibz2Error(
            f"{_MANIFEST_NAME} does not list symbol {symbol_uuid!r}; it lists "
            f"{sorted(symbols)}"
        )
    extra = sorted(set(symbols) - {symbol_uuid})
    if extra:
        raise Elibz2Error(
            f"{_MANIFEST_NAME} lists more than the requested symbol: {extra}"
        )
    entry = symbols[symbol_uuid]
    if not isinstance(entry, dict):
        raise Elibz2Error(f"{_MANIFEST_NAME} entry for {symbol_uuid!r} is not an object")
    declared = str(entry.get("uuid") or "")
    if declared != symbol_uuid:
        raise Elibz2Error(
            f"symbol identity mismatch: requested {symbol_uuid!r}, manifest entry "
            f"says {declared!r}"
        )
    path = str(entry.get("path") or "")
    if path != library_uuid:
        raise Elibz2Error(
            f"library identity mismatch: requested {library_uuid!r}, manifest "
            f"entry's path says {path!r}"
        )
    if entry.get("docType") != _SYMBOL_DOC_TYPE:
        raise Elibz2Error(
            f"manifest entry docType is {entry.get('docType')!r}, not a symbol "
            f"({_SYMBOL_DOC_TYPE})"
        )
    title = str(entry.get("display_title") or "")
    if not title:
        raise Elibz2Error("manifest entry declares no display_title")
    return title


@dataclass(frozen=True)
class _Segment:
    """One ``DOCHEAD``-delimited run of records, head included."""

    head: EpruRecord
    records: tuple[EpruRecord, ...]


def _segments(records: list[EpruRecord]) -> list[_Segment]:
    """Cut the raw stream at every ``DOCHEAD`` and validate the document set."""
    segments: list[_Segment] = []
    current: list[EpruRecord] = []
    head: EpruRecord | None = None
    for record in records:
        if record.type == "DOCHEAD":
            if head is not None:
                segments.append(_Segment(head=head, records=tuple(current)))
            elif current:
                raise Elibz2Error(
                    f"{len(current)} record(s) arrive before the first DOCHEAD, so "
                    "no document owns them"
                )
            head, current = record, []
            continue
        if head is None:
            current.append(record)
            continue
        current.append(record)
    if head is None:
        raise Elibz2Error("the stream has no DOCHEAD at all")
    segments.append(_Segment(head=head, records=tuple(current)))
    return segments


def load_elibz2_symbol(
    path: str | Path,
    *,
    symbol_uuid: str,
    library_uuid: str,
) -> Elibz2Symbol:
    """Read **one** symbol from an ``.elibz2`` archive.

    The identity is the caller's: both uuids are required, and the manifest and
    every ``SYMBOL`` ``DOCHEAD`` in the stream have to answer to them. Nothing
    about a symbol's pins is inferred from the manifest, the file name or a
    display title — the stream is the only source of numbers, names and
    geometry, and any disagreement between the two members is refused.

    Raises :class:`Elibz2Error` for every refusal (container, manifest,
    identity, stream shape, pin ambiguity).
    """
    symbol_uuid = str(symbol_uuid or "").strip()
    library_uuid = str(library_uuid or "").strip()
    if not symbol_uuid or not library_uuid:
        raise Elibz2Error(
            "both the symbol uuid and its library uuid are required; neither is "
            "inferred from the file name or the manifest"
        )
    source_path = Path(path)
    try:
        data = source_path.read_bytes()
    except OSError as exc:
        raise Elibz2Error(f"{source_path}: cannot be read ({exc})") from exc
    if not data:
        raise Elibz2Error(f"{source_path}: the file is empty")
    if len(data) > MAX_ARCHIVE_BYTES:
        raise Elibz2Error(
            f"{source_path}: {len(data)} bytes, over the {MAX_ARCHIVE_BYTES}-byte "
            "cap for one symbol file"
        )
    archive_sha256 = hashlib.sha256(data).hexdigest()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = _read_members(archive)
    except zipfile.BadZipFile as exc:
        raise Elibz2Error(
            f"{source_path}: not a readable ZIP, so not an .elibz2 symbol "
            f"container ({exc})"
        ) from exc

    _, manifest_raw = members[_MANIFEST_NAME]
    stream_member, stream_bytes = next(
        value for name, value in members.items() if name.endswith(_STREAM_SUFFIX)
    )
    title = _manifest_identity(manifest_raw, symbol_uuid, library_uuid)
    stream_text = _decode(stream_bytes, "the .elibu stream")

    stats = ParseStats(source=str(source_path))
    raw_records = list(iter_epru_records(stream_text, stats))
    if stats.malformed_records:
        raise Elibz2Error(
            f"the stream has {stats.malformed_records} unparseable record(s); a "
            "symbol read that skipped them would report a part the file does not "
            "describe"
        )
    segments = _segments(raw_records)

    heads: list[dict] = []
    for segment in segments:
        body = segment.head.body
        if not isinstance(body, dict):
            raise Elibz2Error("a DOCHEAD in the stream has no readable body")
        heads.append(body)
    canonical = heads[0]
    for index, body in enumerate(heads):
        if body.get("docType") != "SYMBOL":
            raise Elibz2Error(
                f"DOCHEAD #{index} is docType {body.get('docType')!r}, not a "
                "SYMBOL document"
            )
        if str(body.get("uuid") or "") != symbol_uuid:
            raise Elibz2Error(
                f"DOCHEAD #{index} describes symbol {body.get('uuid')!r}, not the "
                f"requested {symbol_uuid!r}"
            )
        if body != canonical:
            raise Elibz2Error(
                f"DOCHEAD #{index} repeats the symbol uuid with a different body "
                f"({sorted(set(body) ^ set(canonical)) or 'field values differ'}); "
                "only an identical repeat is this container's continuation segment"
            )
    editor_version = str(canonical.get("editVersion") or "")

    # The repeated heads are this container's continuation segments, and merging
    # them is only safe under two rules, both refusing rather than guessing: an
    # element id may not appear in an earlier segment with a *different* body
    # (that is a later write, and it is neither overwritten nor used), and an
    # identical body under one id is dropped as the same record written twice.
    # Dropping the repeat heads is what lets the shared collector see one
    # document instead of two copies of one uuid — the shape whose first-wins
    # merge returned the META-only copy and 0 pins.
    by_id: dict[str, dict] = {
        str(record.id): record.body or {}
        for record in segments[0].records
        if record.id
    }
    dropped_lines = {segment.head.line_no for segment in segments[1:]}
    for segment in segments[1:]:
        for record in segment.records:
            label = str(record.id or "")
            if record.body is None:
                raise Elibz2Error(
                    "a continuation segment carries a record with an empty body, "
                    "which the collector would skip silently"
                )
            if not label:
                if record.type == "PIN" or (
                    record.type == "ATTR"
                    and record.body.get("key") in _PIN_ATTR_KEYS
                ):
                    raise Elibz2Error(
                        f"a {record.type} record in a continuation segment has no "
                        "element id, so its owner is ambiguous"
                    )
                continue
            previous = by_id.get(label)
            if previous is None:
                by_id[label] = record.body
                continue
            if previous != record.body:
                raise Elibz2Error(
                    f"element {label!r} appears twice with different bodies; the "
                    "later copy is not overwritten and not used"
                )
            dropped_lines.add(record.line_no)

    _check_pins(segments)

    lines = stream_text.split("\n")
    merged_text = "\n".join(
        line for index, line in enumerate(lines) if index not in dropped_lines
    )
    merged_stats = ParseStats(source=str(source_path), editor_version=editor_version)
    detail_records = _iter_schematic_records(merged_text, merged_stats)
    details = _symbol_details_from_records(detail_records, merged_stats, pin_key="pin_id")
    detail = details.get(symbol_uuid)
    if detail is None:
        raise Elibz2Error(
            f"the merged stream yielded no SYMBOL detail for {symbol_uuid!r}; "
            f"it yielded {sorted(details)}"
        )
    if detail.title != title:
        raise Elibz2Error(
            f"title mismatch: manifest display_title {title!r}, stream META.title "
            f"{detail.title!r}"
        )
    if len(detail.offsets) != _pin_number_count(segments):
        raise Elibz2Error(
            f"the stream has {_pin_number_count(segments)} numbered PIN record(s) "
            f"but the merged symbol reads {len(detail.offsets)} pin(s)"
        )

    return Elibz2Symbol(
        detail=detail,
        archive_sha256=archive_sha256,
        stream_sha256=hashlib.sha256(stream_bytes).hexdigest(),
        stream_member=stream_member,
        symbol_uuid=symbol_uuid,
        library_uuid=library_uuid,
        title=title,
        editor_version=editor_version,
        symbol_head_count=len(segments),
    )


def _check_pins(segments: list[_Segment]) -> None:
    """Prove every pin attribute names a real pin, once, or refuse.

    The collector filenames attributes in two passes: by ``parentId``, and — for
    a ``parentId`` it does not recognise — against the **open run**, the last
    ``PIN`` seen. That fallback is the trap here: an attribute whose parent
    dangles would be handed to the neighbouring pin, and the symbol would then
    read a name or a type the file never gave it. So all three keys in
    :data:`_PIN_ATTR_KEYS` must name an existing ``PIN`` record, and a
    ``(pin, key)`` pair may appear at most once.

    On top of that, a symbol is a set of numbered pins: two ``PIN`` rows under
    one element id, two rows claiming one number, a row with no
    ``Pin Number`` at all, or an empty number are all refused. ``Pin Name`` and
    ``Pin Type`` stay optional per pin — a symbol may name none of them.
    """
    _pin_numbers(
        [record for segment in segments for record in segment.records],
        Elibz2Error,
    )


def _pin_numbers(
    records: Iterable[EpruRecord],
    error: Callable[[str], Exception],
) -> list[str]:
    """Every pin's ``Pin Number``, in the order its ``PIN`` row appears; or refuse.

    The one implementation of "which number belongs to which ``PIN``" for both
    single-symbol containers (038Q4 and 710A): each pin attribute has to name an
    existing ``PIN`` record by its ``parentId``, and a ``(pin, key)`` pair may
    appear at most once. The order is the PIN rows' own order — that is what the
    JSON's ``units.pins`` is checked against, so it must not be sorted here.

    ``error`` is the caller's refusal type (:class:`Elibz2Error` or
    :class:`SymbolJsonError`), so each container keeps answering with its own
    exception while the rules stay in one place.
    """
    rows = list(records)
    pins: dict[str, dict] = {}
    for record in rows:
        if record.type != "PIN":
            continue
        if record.body is None:
            raise error("a PIN record has an empty body")
        label = str(record.id or "")
        if not label:
            raise error("a PIN record has no element id to file it by")
        if label in pins:
            raise error(f"PIN record id {label!r} appears twice")
        pins[label] = record.body
    if not pins:
        raise error("the stream has no PIN record, so it is not a pin symbol")

    seen: set[tuple[str, str]] = set()
    numbers: dict[str, str] = {}
    for record in rows:
        if record.type != "ATTR" or record.body is None:
            continue
        key = str(record.body.get("key") or "")
        if key not in _PIN_ATTR_KEYS:
            continue
        parent = str(record.body.get("parentId") or "")
        if parent not in pins:
            raise error(
                f"a {key} attribute names {parent!r}, which is no PIN record "
                "of this symbol; the collector would file it against another pin"
            )
        if (parent, key) in seen:
            raise error(f"pin {parent!r} carries two {key} attributes")
        seen.add((parent, key))
        if key != "Pin Number":
            continue
        number = str(record.body.get("value") or "").strip()
        if not number:
            raise error(f"pin {parent!r} has an empty number")
        if number in numbers.values():
            raise error(f"pin number {number!r} is used by two PIN records")
        numbers[parent] = number
    missing = sorted(set(pins) - set(numbers))
    if missing:
        raise error(f"PIN record(s) {missing} carry no Pin Number attribute")
    return [numbers[label] for label in pins]


def _pin_number_count(segments: list[_Segment]) -> int:
    """How many ``PIN`` rows the raw stream holds (the count the read must match)."""
    return sum(
        1 for segment in segments for record in segment.records if record.type == "PIN"
    )


#: The outer envelope's own ``kind`` (measured on SS34 and BSS138: ``"symbol"``).
_SYMBOL_JSON_KIND = "symbol"


class SymbolJsonError(ValueError):
    """The ``kind="symbol"`` JSON is not the one symbol this reads.

    One refusal type for the whole read, for the same reason as
    :class:`Elibz2Error`: the caller's answer is always "this is not the one
    symbol you asked for, here is why", and the message names the concrete fact
    (a count, a key, a uuid) rather than "invalid file".
    """


@dataclass(frozen=True)
class SymbolJson:
    """One symbol read out of a ``kind="symbol"`` JSON, with its provenance."""

    #: The parsed symbol, in the shape the shared collector produces.
    detail: SymbolDetail
    #: Every ``RECT``/``POLY`` of the one ``SYMBOL`` document, source order (709E).
    graphics: tuple[SymbolGraphic, ...]
    symbol_uuid: str
    #: The outer ``name``, already proven equal to the stream's ``META.title``.
    title: str
    #: ``editVersion`` of the ``SYMBOL`` ``DOCHEAD`` (measured: ``2.3.0``).
    editor_version: str
    #: SHA-256 of the JSON file itself.
    file_sha256: str
    #: SHA-256 of the record stream the ``symbolDoc`` lines spell: the lines
    #: joined with ``\n`` (no trailing newline). Every non-``symbolDoc`` byte of
    #: the file — the other envelope keys and their formatting — is outside it.
    stream_sha256: str
    #: ``(unit id, profile)`` for **every** declared unit, in the outer
    #: ``units`` order (710B). Each profile comes from that unit's own records
    #: (``partId``), so ``detail``/``graphics`` above stay the whole file's
    #: fidelity and are never a drawable instance for a multi-unit symbol.
    unit_profiles: tuple[tuple[str, SymbolProfile], ...] = ()

    @property
    def source(self) -> str:
        """The ``SymbolProfile.source`` string: file identity, no host path."""
        return f"symbol-json:{self.symbol_uuid}:sha256:{self.file_sha256}"

    def symbol_profile(self, unit: str | None = None) -> SymbolProfile:
        """The auditable :class:`SymbolProfile` of **one** unit.

        Goes through the one shared mapper, so the pin directions and lengths,
        the electrical roles and the body box are exactly what every other
        profile in the tree carries. The notes state what is specific to this
        container — and nothing here upgrades a *derived* value into a fact the
        file stated.

        A one-unit symbol may omit ``unit`` and its profile is 710A's, unchanged;
        passing that unit's id returns the very same profile. A multi-unit
        symbol **requires** the unit id: its combined ``detail`` is a different
        (union) geometry, so defaulting to one unit would hand a caller geometry
        the unit does not have.
        """
        if unit is None:
            if len(self.unit_profiles) != 1:
                raise SymbolJsonError(
                    f"this symbol declares {len(self.unit_profiles)} units "
                    f"{[unit_id for unit_id, _profile in self.unit_profiles]}; pass "
                    "the unit whose profile you want — the combined detail is the "
                    "file's fidelity, not one drawable instance, and no unit is "
                    "picked for you"
                )
            return self.unit_profiles[0][1]
        for unit_id, profile in self.unit_profiles:
            if unit_id == unit:
                return profile
        raise SymbolJsonError(
            f"unknown unit id {unit!r}; this symbol declares "
            f"{[unit_id for unit_id, _profile in self.unit_profiles]}"
        )


def _json_stream(envelope: dict) -> tuple[list[str], str]:
    """The ``symbolDoc`` lines, and the record stream they spell.

    One line is one record, so a line carrying a line break would silently
    become two records the outer JSON never listed; it is refused instead.
    """
    lines = envelope.get("symbolDoc")
    if not isinstance(lines, list) or not lines:
        raise SymbolJsonError(
            "symbolDoc is missing or empty; there is no record stream to read"
        )
    out: list[str] = []
    for index, line in enumerate(lines):
        if not isinstance(line, str):
            raise SymbolJsonError(f"symbolDoc[{index}] is not a string")
        if not line:
            raise SymbolJsonError(f"symbolDoc[{index}] is empty")
        if "\n" in line or "\r" in line:
            raise SymbolJsonError(
                f"symbolDoc[{index}] carries a line break, so it is more than "
                "the one record the list element stands for"
            )
        out.append(line)
    return out, "\n".join(out)


def _unit_identities(envelope: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Every unit's envelope id and its declared pin order, in outer order.

    The outer ``units`` list is the file's claim about which units exist and in
    which order; it is checked against the stream rather than believed. A unit's
    id is its identity on **both** sides (this list and the ``PART`` record it
    is filed under), so an empty or repeated id is a refusal — never repaired by
    picking one of the units.
    """
    units = envelope.get("units")
    if not isinstance(units, list):
        raise SymbolJsonError(f"units is {type(units).__name__}, not a list")
    if not units:
        raise SymbolJsonError(
            "units is empty; a symbol JSON declares at least one unit, and this "
            "reader does not invent one"
        )
    unit_ids: list[str] = []
    declared: dict[str, list[str]] = {}
    for index, unit in enumerate(units):
        if not isinstance(unit, dict):
            raise SymbolJsonError(f"units[{index}] is not an object")
        unit_id = str(unit.get("id") or "").strip()
        if not unit_id:
            raise SymbolJsonError(f"units[{index}].id is empty")
        if unit_id in declared:
            raise SymbolJsonError(
                f"unit id {unit_id!r} is declared twice in units; one PART cannot "
                "be two units"
            )
        if "pins" not in unit:
            raise SymbolJsonError(
                f"units[{index}] ({unit_id!r}) declares no pins list, so its pin "
                "order cannot be checked against the stream"
            )
        pins = unit.get("pins")
        if not isinstance(pins, list):
            raise SymbolJsonError(
                f"units[{index}].pins is {type(pins).__name__}, not a list"
            )
        declared[unit_id] = [str(value) for value in pins]
        unit_ids.append(unit_id)
    return unit_ids, declared


def _unit_record_subset(records: list, unit_id: str) -> list:
    """The records of **one** unit: the document head, its ``META``, its rows.

    Membership is the row's own ``partId`` naming this unit's ``PART`` — the
    same field the stream files a ``PIN``, its pin attributes and every
    primitive under. ``DOCHEAD``/``META`` carry no ``partId`` (they describe the
    one symbol, not a unit) and are kept so the shared collector still sees the
    document boundary and the title; nothing else is allowed in, which is what
    keeps one unit's geometry out of another's profile.
    """
    return [
        record
        for record in records
        if record.type in ("DOCHEAD", "META")
        or str((record.body or {}).get("partId") or "").strip() == unit_id
    ]


def _symbol_json_profile(
    detail: SymbolDetail,
    *,
    source: str,
    file_sha256: str,
    stream_sha256: str,
    unit_id: str | None = None,
) -> SymbolProfile:
    """One profile out of one detail, with this container's two notes.

    ``unit_id`` is set only for a unit of a symbol that declares **more than
    one**: that profile must say it is one unit's records alone, so no caller
    can mistake it for the whole file's geometry. A one-unit symbol passes
    ``None`` and its notes are exactly 710A's — the old JSON is unchanged.
    """
    profile = from_parsed_symbol(detail, source=source)
    notes = [
        *profile.notes,
        f'container: kind="symbol" JSON, file sha256:{file_sha256}, '
        f"record stream sha256:{stream_sha256}; one SYMBOL DOCHEAD read "
        "as the file wrote it — no SCH_PAGE appended and no project built",
        "pin numbers: read from the Pin Number attribute filed by the PIN "
        "row's own id (pin_id) — this container's own key; the outer "
        "units.pins order was checked against the PIN record order, never "
        "used as the source of a number",
    ]
    if unit_id is not None:
        notes.append(
            f"unit: this profile is unit {unit_id!r} alone — its records are the "
            "ones whose partId names that PART, filtered before the shared "
            "mapper; the combined SymbolDetail/geometry is provenance, not a "
            "drawable instance, and no other unit's pin or primitive is mixed in"
        )
    profile.notes = notes
    return profile


def load_symbol_json(path: str | Path) -> SymbolJson:
    """Read **one** symbol from a ``kind="symbol"`` reference JSON.

    The container is the outer JSON the reference library serves for one symbol
    (``kind``, ``symbolUuid``, ``name``, ``units`` and the ``symbolDoc`` record
    lines). It is **not** a project: the stream is handed to the same framing
    layer (:func:`iter_epru_records`) and the same schematic view
    (:func:`_iter_schematic_records`) every other reader uses, no ``SCH_PAGE``
    is appended, and no empty project is built to satisfy a container seam.

    The identity is the file's own, and every claim it makes is checked against
    the stream rather than believed: one unit, one ``PART``, one ``SYMBOL``
    ``DOCHEAD``, ``symbolUuid == DOCHEAD.uuid``, ``units[0].id == PART id``,
    ``name == META.title``, and ``units[0].pins`` equal to the ``PIN`` records'
    numbers **in PIN order**. Pins, names, geometry and the title come from the
    stream; nothing is inferred from the file name.

    Raises :class:`SymbolJsonError` for every refusal, with the concrete reason.
    """
    source_path = Path(path)
    try:
        data = source_path.read_bytes()
    except OSError as exc:
        raise SymbolJsonError(f"{source_path}: cannot be read ({exc})") from exc
    if not data:
        raise SymbolJsonError(f"{source_path}: the file is empty")
    if len(data) > MAX_ARCHIVE_BYTES:
        raise SymbolJsonError(
            f"{source_path}: {len(data)} bytes, over the {MAX_ARCHIVE_BYTES}-byte "
            "cap for one symbol file"
        )
    file_sha256 = hashlib.sha256(data).hexdigest()
    try:
        envelope = json.loads(data.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise SymbolJsonError(f"{source_path}: not valid UTF-8 ({exc})") from exc
    except ValueError as exc:
        raise SymbolJsonError(f"{source_path}: not JSON ({exc})") from exc
    if not isinstance(envelope, dict):
        raise SymbolJsonError(f"{source_path}: the JSON is not an object")

    kind = envelope.get("kind")
    if kind != _SYMBOL_JSON_KIND:
        raise SymbolJsonError(
            f'kind is {kind!r}, not "{_SYMBOL_JSON_KIND}"; this reader handles '
            "the one-symbol reference JSON only"
        )
    symbol_uuid = str(envelope.get("symbolUuid") or "").strip()
    if not symbol_uuid:
        raise SymbolJsonError(
            "symbolUuid is empty; the uuid is not inferred from the name or the "
            "file name"
        )
    title = str(envelope.get("name") or "").strip()
    if not title:
        raise SymbolJsonError(
            "name is empty, so there is no outer title to check META.title against"
        )

    unit_ids, unit_pins = _unit_identities(envelope)
    _, stream_text = _json_stream(envelope)
    stream_sha256 = hashlib.sha256(stream_text.encode("utf-8")).hexdigest()

    stats = ParseStats(source=str(source_path))
    raw_records = list(iter_epru_records(stream_text, stats))
    if stats.malformed_records:
        raise SymbolJsonError(
            f"the stream has {stats.malformed_records} unparseable record(s); a "
            "symbol read that skipped them would report a part the file does not "
            "describe"
        )
    if stats.empty_body_records:
        raise SymbolJsonError(
            f"the stream has {stats.empty_body_records} record(s) with an empty "
            "body, which the collector would skip silently"
        )

    heads = [record for record in raw_records if record.type == "DOCHEAD"]
    if not heads:
        raise SymbolJsonError("the stream has no DOCHEAD at all")
    if len(heads) != 1:
        raise SymbolJsonError(
            f'the stream carries {len(heads)} DOCHEAD(s); a kind="{_SYMBOL_JSON_KIND}" '
            "JSON is one SYMBOL document, so an extra head is neither merged nor "
            "picked"
        )
    head_body = heads[0].body
    if not isinstance(head_body, dict):
        raise SymbolJsonError("the stream's DOCHEAD has no readable body")
    doc_type = str(head_body.get("docType") or "")
    if doc_type != "SYMBOL":
        raise SymbolJsonError(
            f'the one DOCHEAD is docType {doc_type!r}, not "SYMBOL"'
        )
    head_uuid = str(head_body.get("uuid") or "")
    if head_uuid != symbol_uuid:
        raise SymbolJsonError(
            f"symbolUuid {symbol_uuid!r} does not match the stream's one DOCHEAD "
            f"uuid {head_uuid!r}"
        )
    editor_version = str(head_body.get("editVersion") or "")

    parts = [record for record in raw_records if record.type == "PART"]
    if len(parts) != len(unit_ids):
        raise SymbolJsonError(
            f"the stream carries {len(parts)} PART record(s) but the file declares "
            f"{len(unit_ids)} unit(s) {unit_ids}; every unit is exactly one PART, so "
            "a missing or extra PART is refused rather than matched up"
        )
    for record in parts:
        if not isinstance(record.body, dict):
            raise SymbolJsonError(
                f"the PART record {record.id!r} has no readable body"
            )
    part_ids = [str(record.id or "") for record in parts]
    if part_ids != unit_ids:
        if len(unit_ids) == 1:
            raise SymbolJsonError(
                f"unit id {unit_ids[0]!r} does not match the PART envelope id "
                f"{part_ids[0]!r}"
            )
        raise SymbolJsonError(
            f"unit ids {unit_ids} do not match the PART envelope ids {part_ids} in "
            "stream order; a unit is its own PART, and neither list is reordered "
            "or matched by position"
        )

    metas = [record for record in raw_records if record.type == "META"]
    if len(metas) != 1:
        raise SymbolJsonError(
            f"expected exactly one META record, found {len(metas)}; the title this "
            "read checks against the outer name is not picked from several"
        )
    meta_title = str((metas[0].body or {}).get("title") or "")
    if meta_title != title:
        raise SymbolJsonError(
            f"name {title!r} does not match the stream's META.title {meta_title!r}"
        )

    order = _pin_numbers(raw_records, SymbolJsonError)

    #: PIN record id -> the PART its own row says it belongs to (710B). Every
    #: PIN states one, and it must name a declared unit: a PIN filed under no
    #: PART would be a pin no profile owns.
    pin_parts: dict[str, str] = {}
    for record in raw_records:
        if record.type != "PIN":
            continue
        part = str((record.body or {}).get("partId") or "").strip()
        label = str(record.id or "")
        if not part:
            raise SymbolJsonError(
                f"PIN record {label!r} declares no partId, so it belongs to no "
                f"unit of {unit_ids}"
            )
        if part not in unit_pins:
            raise SymbolJsonError(
                f"PIN record {label!r} declares partId {part!r}, which no PART of "
                f"this symbol declares ({unit_ids})"
            )
        pin_parts[label] = part

    # A pin's own attributes are filed by its PART, the same PART the PIN names:
    # an attribute that named another unit would put this pin's number in that
    # unit's profile while the pin stays here.
    for record in raw_records:
        if record.type != "ATTR" or record.body is None:
            continue
        key = str(record.body.get("key") or "")
        if key not in _PIN_ATTR_KEYS:
            continue
        parent = str(record.body.get("parentId") or "")
        owner = pin_parts.get(parent)
        if owner is None:
            # ``_pin_numbers`` above already refused an attribute that names no
            # PIN; this branch only keeps the loop total.
            continue
        stated = str(record.body.get("partId") or "").strip()
        if stated != owner:
            raise SymbolJsonError(
                f"the {key} attribute {record.id!r} declares partId {stated!r} but "
                f"its PIN {parent!r} belongs to part {owner!r}; a pin's texts and "
                "numbers never cross units"
            )

    # Every primitive names its own PART too: a RECT/POLY/CIRCLE with no unit
    # would be geometry the combined body sees and no profile can own.
    for record in raw_records:
        if record.type not in ("RECT", "POLY", "CIRCLE"):
            continue
        part = str((record.body or {}).get("partId") or "").strip()
        if part not in unit_pins:
            raise SymbolJsonError(
                f"the {record.type} record {record.id!r} declares partId {part!r}, "
                f"which no PART of this symbol declares ({unit_ids}); an orphan "
                "primitive has no unit to be drawn in"
            )

    # Per unit, the declared order is that unit's own PIN order — the global
    # ``order`` is only the combined fidelity and must never be compared with a
    # unit's list (an interleaved stream is legal).
    for unit_id in unit_ids:
        declared = unit_pins[unit_id]
        unit_raw = _unit_record_subset(raw_records, unit_id)
        if not any(record.type == "PIN" for record in unit_raw):
            if declared:
                raise SymbolJsonError(
                    f"unit {unit_id!r} declares {len(declared)} pin(s) {declared} "
                    "but the stream files no PIN under that part"
                )
            continue
        unit_order = _pin_numbers(unit_raw, SymbolJsonError)
        if unit_order != declared:
            raise SymbolJsonError(
                f"unit {unit_id!r}: units.pins {declared} does not equal the PIN "
                f"record order {unit_order} of that part; the outer list is an "
                "ordering claim, not a source of numbers"
            )

    detail_stats = ParseStats(
        source=str(source_path), editor_version=editor_version
    )
    records = _iter_schematic_records(stream_text, detail_stats)
    details = _symbol_details_from_records(records, detail_stats, pin_key="pin_id")
    detail = details.get(symbol_uuid)
    if detail is None:
        raise SymbolJsonError(
            f"the stream yielded no SYMBOL detail for {symbol_uuid!r}; it yielded "
            f"{sorted(details)}"
        )
    if detail.title != title:
        raise SymbolJsonError(
            f"title mismatch: outer name {title!r}, stream META.title "
            f"{detail.title!r}"
        )
    if sorted(detail.offsets) != sorted(order):
        raise SymbolJsonError(
            f"the symbol reads {len(detail.offsets)} pin(s) "
            f"{sorted(detail.offsets)} but the PIN records carry numbers "
            f"{sorted(order)}"
        )

    # One profile per unit, from that unit's own records only (710B). The
    # combined ``detail``/``graphics`` above are the file's fidelity; a unit
    # profile is built by filtering **records**, never by carving the combined
    # body, so no two units can share a bbox.
    source = f"symbol-json:{symbol_uuid}:sha256:{file_sha256}"
    multi_unit = len(unit_ids) > 1
    unit_profiles: list[tuple[str, SymbolProfile]] = []
    for unit_id in unit_ids:
        unit_stats = ParseStats(
            source=str(source_path), editor_version=editor_version
        )
        unit_records = _unit_record_subset(records, unit_id)
        unit_details = _symbol_details_from_records(
            unit_records, unit_stats, pin_key="pin_id"
        )
        unit_detail = unit_details.get(symbol_uuid)
        if unit_detail is None:
            raise SymbolJsonError(
                f"unit {unit_id!r} contributes no PIN and no RECT/POLY/CIRCLE, so "
                "the shared mapper has no detail to profile for it"
            )
        if unit_detail.title != title:
            raise SymbolJsonError(
                f"unit {unit_id!r} title mismatch: outer name {title!r}, stream "
                f"META.title {unit_detail.title!r}"
            )
        if sorted(unit_detail.offsets) != sorted(unit_pins[unit_id]):
            raise SymbolJsonError(
                f"unit {unit_id!r} reads {len(unit_detail.offsets)} pin(s) "
                f"{sorted(unit_detail.offsets)} but its units.pins lists "
                f"{sorted(unit_pins[unit_id])}; a profile built from another "
                "unit's records would be geometry the file does not state"
            )
        unit_profiles.append(
            (
                unit_id,
                _symbol_json_profile(
                    unit_detail,
                    source=source,
                    file_sha256=file_sha256,
                    stream_sha256=stream_sha256,
                    unit_id=unit_id if multi_unit else None,
                ),
            )
        )
    documents = [
        (
            str((record.body or {}).get("docType") or ""),
            str((record.body or {}).get("uuid") or ""),
        )
        for record in heads
    ]
    return SymbolJson(
        detail=detail,
        graphics=_symbol_graphics_from_records(records, documents),
        symbol_uuid=symbol_uuid,
        title=title,
        editor_version=editor_version,
        file_sha256=file_sha256,
        stream_sha256=stream_sha256,
        unit_profiles=tuple(unit_profiles),
    )
