#!/usr/bin/env python3
"""Read-only MCU pin-map audit for the 068I / 717A conflict.

Single process, stdlib only, no writes outside --out (if given).
It reads the historical live-measured profiles and the archived 068D inputs in
the main repository, decodes the STM32G431RBT6 symbol inside the local
smart_pillbox project container through a read-only SQLite URI, and compares
those records with the checked-in synthetic fixture used by the 717 tests.

Run from the task worktree with the main repository's venv:
  E:/boardwise/.venv/Scripts/python.exe -X utf8 -B \
      docs/verification/d3-mcu-pinmap/probes/audit_sources.py \
      --repo E:/boardwise --verify-audit docs/verification/d3-mcu-pinmap/pinmap-audit.json
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

DEFAULT_REPO = "E:/boardwise"
ARCHIVE_DIR = "evidence/sch-parity-1220/modules/exact_run/inputs/mcu"
LIVE_PROFILES = "evidence/547/g4/live/profiles/profiles.json"
DECODE_EVIDENCE = "evidence/547/g4/facts/symbol-pins.json"
CONTAINER = "blocklib/sources/smart_pillbox.eprj2"
PARTS_METADATA = "blocklib/parts.json"
FIXTURE_DIR = "tests/fixtures/mcu_synthetic"
MPN = "STM32G431RBT6"
LCSC = "C431633"
PIN_ROTATION_DIRECTIONS = {0: "left", 90: "down", 180: "right", 270: "up"}
KEY_PINS = [1, 7, 12, 15, 16, 27, 29, 31, 32, 47, 48, 61, 63, 64]


class AuditError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def norm_pins(profile: dict) -> dict:
    out = {}
    for pin in profile["pins"]:
        number = str(pin["number"])
        if number in out:
            raise AuditError(f"duplicate pin number {number}")
        row = {
            "name": pin["name"],
            "direction": pin["direction"],
            "tip": pin["tip"],
            "length": pin.get("length"),
        }
        if "directionSource" in pin:
            row["directionSource"] = pin["directionSource"]
        out[number] = row
    return out


def side_counts(pins: dict) -> dict:
    counts = {}
    for row in pins.values():
        direction = row["direction"]
        counts[direction] = counts.get(direction, 0) + 1
    return dict(sorted(counts.items()))


def decode_container_symbol(path: Path):
    uri = "file:" + path.as_posix() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        devices = con.execute(
            "select uuid,title from devices where lower(title)=lower(?)", (MPN,)
        ).fetchall()
        if len(devices) != 1:
            raise AuditError(f"expected one {MPN} device in container, got {devices}")
        device_uuid, title = devices[0]
        attrs = dict(
            con.execute(
                "select key,value from attributes where device_uuid=?", (device_uuid,)
            ).fetchall()
        )
        symbol_uuid = attrs.get("Symbol", "")
        if not symbol_uuid:
            raise AuditError("device has no Symbol attribute")
        row = con.execute(
            "select dataStr from components where uuid=?", (symbol_uuid,)
        ).fetchone()
        if row is None:
            raise AuditError(f"symbol component {symbol_uuid} not found")
        raw = row[0]
        if isinstance(raw, str):
            raw = raw.encode("ascii")
        doc = gzip.decompress(base64.b64decode(raw[6:])).decode("utf-8")
    finally:
        con.close()
    records = [json.loads(line) for line in doc.splitlines() if line.strip()]
    bbox, pins, names, numbers = None, {}, {}, {}
    for record in records:
        kind = record[0]
        if kind == "PART":
            bbox = record[2].get("BBOX")
        elif kind == "PIN":
            pins[record[1]] = dict(
                x=record[4], y=record[5], length=record[6], rot=record[7]
            )
        elif kind == "ATTR":
            owner, key, value = record[2], record[3], record[4]
            if owner in pins:
                if key == "NAME":
                    names[owner] = value
                elif key == "NUMBER":
                    numbers[owner] = value
    out = {}
    for pid, p in pins.items():
        number = str(numbers.get(pid, ""))
        if not number or number in out:
            raise AuditError(f"missing or duplicate pin number for {pid}: {number!r}")
        rot = p["rot"]
        if rot not in PIN_ROTATION_DIRECTIONS:
            raise AuditError(f"pin {number} raw rotation {rot!r} is not mappable")
        out[number] = {
            "name": names.get(pid, ""),
            "x": p["x"],
            "y": p["y"],
            "length": p["length"],
            "rot": rot,
            "id": pid,
            "derivedDirectionFromRawRotation": PIN_ROTATION_DIRECTIONS[rot],
        }
    return {
        "deviceUuid": device_uuid,
        "symbolUuid": symbol_uuid,
        "title": title,
        "bbox": bbox,
        "attrs": attrs,
        "symbolDocSha256": hashlib.sha256(doc.encode("utf-8")).hexdigest(),
        "pins": out,
    }


def build_audit(repo: Path, fixture_root: Path) -> dict:
    repo = repo.resolve()
    fixture_root = fixture_root.resolve()
    archive = repo / ARCHIVE_DIR
    live_path = repo / LIVE_PROFILES
    decode_path = repo / DECODE_EVIDENCE
    container_path = repo / CONTAINER
    parts_path = repo / PARTS_METADATA
    fixture = fixture_root / FIXTURE_DIR
    for p in (archive / "profiles.json", archive / "circuit.json",
              archive / "presentation.json", live_path, decode_path,
              container_path, parts_path, fixture / "profiles.json",
              fixture / "circuit.json"):
        if not p.is_file():
            raise AuditError(f"missing required evidence file: {p}")

    # ---- 1. official-library-derived symbol inside the local project container
    cont = decode_container_symbol(container_path)
    cont_attrs = cont["attrs"]
    cont_pins_raw = cont["pins"]
    cont_pins = {
        num: {
            "name": row["name"],
            "direction": row["derivedDirectionFromRawRotation"],
            "x": row["x"], "y": row["y"], "length": row["length"],
            "rot": row["rot"], "primitiveId": row["id"],
            "directionSource": "derived in this probe from raw PIN rotation via symbolprofile.PIN_ROTATION_DIRECTIONS",
        }
        for num, row in cont_pins_raw.items()
    }

    # ---- 2. historical live measured profile (547G4D)
    live_doc = read_json(live_path)
    live_candidates = [p for p in live_doc["profiles"] if p.get("symbolRef", "").startswith("MCU-")]
    if len(live_candidates) != 1:
        raise AuditError(f"expected one MCU-* live profile, got {[p.get('symbolRef') for p in live_candidates]}")
    live = live_candidates[0]
    live_pins = norm_pins(live)

    # ---- 3. archived 068D normalized input (the former 068I/717A source shape)
    archive_profiles = read_json(archive / "profiles.json")["profiles"]
    archive_mcu = [p for p in archive_profiles if p.get("symbolRef") == MPN]
    if len(archive_mcu) != 1:
        raise AuditError("archived input must contain one STM32G431RBT6 profile")
    arch = archive_mcu[0]
    arch_pins = norm_pins(arch)
    archive_circuit = read_json(archive / "circuit.json")
    archive_presentation = read_json(archive / "presentation.json")

    # ---- 4. checked-in synthetic fixture (SYN-U-64P), sanitized reduction
    fixture_profiles = read_json(fixture / "profiles.json")["profiles"]
    fixture_mcu_list = [p for p in fixture_profiles if len(p.get("pins", [])) == 64]
    if len(fixture_mcu_list) != 1:
        raise AuditError("fixture must contain exactly one 64-pin profile")
    fixture_mcu = fixture_mcu_list[0]
    fixture_pins = norm_pins(fixture_mcu)
    fixture_circuit = read_json(fixture / "circuit.json")

    # ---- 5. metadata cross-check files
    parts_doc = read_json(parts_path)
    part_entry = next(
        (p for p in parts_doc["parts"] if p.get("key") == "ic.stm32g431rbt6"), None
    )
    if part_entry is None:
        raise AuditError("blocklib/parts.json lacks ic.stm32g431rbt6")
    decoded_evidence = read_json(decode_path)
    dec_key = next(k for k in decoded_evidence if k.lower() == MPN.lower())
    dec = decoded_evidence[dec_key]

    # ---- assertions tying the independent sources together
    if len(cont_pins) != 64 or len(live_pins) != 64 or len(arch_pins) != 64 or len(fixture_pins) != 64:
        raise AuditError("authoritative profiles must each carry 64 pins")
    if cont_attrs.get("Supplier Part") != LCSC or part_entry.get("lcsc") != LCSC:
        raise AuditError("LCSC code disagreement across container and parts.json")
    if cont_attrs.get("Manufacturer Part") != MPN or part_entry.get("mpn") != MPN:
        raise AuditError("MPN disagreement")
    live_source = live.get("source", "")
    live_re = re.search(
        r"device " + MPN + r" \(uuid ([0-9a-f]{32}), library ([0-9a-f]{32}), LCSC (C\d+), MPN (\S+)\)",
        live_source,
    )
    if not live_re:
        raise AuditError("live profile source string lacks expected identity fields")
    live_device_uuid, live_library_uuid, live_lcsc, live_mpn = live_re.groups()
    if live_lcsc != LCSC or live_mpn != MPN:
        raise AuditError("live profile identity disagrees with official metadata")
    if dec.get("device") != cont["deviceUuid"] or dec.get("uuid") != cont["symbolUuid"]:
        raise AuditError("decoded evidence device/symbol UUID disagrees with container decode")
    dec_by_num = {str(p["number"]): p for p in dec["pins"]}
    if set(dec_by_num) != set(cont_pins_raw):
        raise AuditError("decoded evidence pin numbers disagree with container decode")
    for num, row in cont_pins_raw.items():
        other = dec_by_num[num]
        for key in ("name", "x", "y", "length", "rot"):
            if other.get(key) != row.get(key):
                raise AuditError(f"decoded evidence pin {num} field {key} disagrees")
    for source_name, pins in (("live", live_pins), ("archive", arch_pins), ("fixture", fixture_pins)):
        for num in map(str, range(1, 65)):
            if num not in pins:
                raise AuditError(f"{source_name} lacks pin {num}")

    keys64 = [str(i) for i in range(1, 65)]
    for num in keys64:
        names_sides = {
            (live_pins[num]["name"], live_pins[num]["direction"]),
            (arch_pins[num]["name"], arch_pins[num]["direction"]),
            (fixture_pins[num]["name"], fixture_pins[num]["direction"]),
            (cont_pins[num]["name"], cont_pins[num]["direction"]),
        }
        if len(names_sides) != 1:
            raise AuditError(f"pin {num} name/side disagreement: {names_sides}")
    authoritative_agree = True

    # ---- circuit net -> resolved pin facts
    nets = {n["id"]: {"class": n.get("class", ""), "members": list(n["members"])} for n in archive_circuit["nets"]}
    part_symbols = {p["id"]: p["symbolRef"] for p in archive_circuit["parts"]}
    if part_symbols.get("U1") != MPN:
        raise AuditError("archive circuit U1 is not bound to STM32G431RBT6")
    u1_net = {}
    for net_id, net in nets.items():
        for member in net["members"]:
            owner, _, token = member.partition(".")
            if owner == "U1":
                if token in u1_net:
                    raise AuditError(f"U1.{token} declared on two nets")
                u1_net[token] = net_id
    boot_members = [m for m in nets["BOOT0_N"]["members"] if m.startswith("U1.")]
    if boot_members != ["U1.12"]:
        raise AuditError(f"unexpected BOOT0_N U1 members: {boot_members}")
    pin12 = arch_pins["12"]
    boot_named = {
        "authoritative": [n for n, p in arch_pins.items() if "BOOT0" in p["name"].upper()],
        "archive_068d": [n for n, p in arch_pins.items() if "BOOT0" in p["name"].upper()],
        "live_547": [n for n, p in live_pins.items() if "BOOT0" in p["name"].upper()],
        "official_container": [n for n, p in cont_pins.items() if "BOOT0" in p["name"].upper()],
        "fixture": [n for n, p in fixture_pins.items() if "BOOT0" in p["name"].upper()],
    }
    for key, value in boot_named.items():
        if value != ["61"]:
            raise AuditError(f"BOOT0-named pins for {key}: {value}")
    if pin12["name"] != "PA0":
        raise AuditError("archive pin 12 is not PA0")
    names61 = {src: pins["61"]["name"] for src, pins in
               (("archive_068d", arch_pins), ("live_547", live_pins),
                ("official_container", cont_pins), ("fixture", fixture_pins))}
    if set(names61.values()) != {"PB8-BOOT0"}:
        raise AuditError(f"pin 61 names disagree: {names61}")
    if arch_pins["63"]["name"] != "VSS" or arch_pins["64"]["name"] != "VDD":
        raise AuditError("pins 63/64 names are not VSS/VDD")
    if "63" in u1_net or "64" in u1_net:
        raise AuditError("archive circuit unexpectedly declares U1.63/64")

    # count reconciliation with 717A pin-audit.json
    profile_by_ref = {p["symbolRef"]: p for p in archive_profiles}
    total_pins = 0
    passive_wired = 0
    u1_wired_declared = set(u1_net)
    for part_id, ref in part_symbols.items():
        prof = profile_by_ref.get(ref)
        if prof is None:
            raise AuditError(f"no profile for part {part_id} ref {ref}")
        n = len(prof["pins"])
        total_pins += n
        if part_id != "U1":
            if n != 2:
                raise AuditError(f"passive {part_id} expected 2 pins, got {n}")
            wired_here = [m for net in nets.values() for m in net["members"] if m.startswith(part_id + ".")]
            passive_wired += len(set(wired_here))
    declared_unique = set().union(*(set(n["members"]) for n in nets.values()))
    implicit_members = ["U1.63", "U1.64"]
    wired_with_implicit = set(declared_unique) | set(implicit_members)
    unused_total = total_pins - len(wired_with_implicit)
    unused_u1 = 64 - len(u1_wired_declared) - len(implicit_members)
    if (total_pins, len(declared_unique), len(wired_with_implicit), unused_total, unused_u1, passive_wired) != (80, 26, 28, 52, 52, 16):
        raise AuditError("717A count reconciliation failed")

    fixture_boot = [n for n in fixture_circuit["nets"] if n["id"] == "BOOT0_N"]
    if len(fixture_boot) != 1 or fixture_boot[0]["members"] != ["U1.12", "R2.1"]:
        raise AuditError("fixture BOOT0_N members differ from U1.12 + R2.1")

    # ---- assemble sources / pinsBySource
    sources = [
        {
            "id": "official_symbol_container_smart_pillbox",
            "kind": "eprj2-sqlite-symbol-decode",
            "path": container_path.as_posix(),
            "sha256": sha256(container_path),
            "bytes": container_path.stat().st_size,
            "deviceUuid": cont["deviceUuid"],
            "libraryUuid": None,
            "symbolUuid": cont["symbolUuid"],
            "symbolRef": cont["title"],
            "partNumber": MPN,
            "manufacturer": cont_attrs.get("Manufacturer"),
            "lcsc": LCSC,
            "package": cont_attrs.get("Supplier Footprint"),
            "footprintName": part_entry.get("footprint_name"),
            "pinCount": len(cont_pins),
            "hasPinTable": True,
            "evidenceGrade": "historical local library record decoded read-only in this batch (offline, not live host)",
            "identityBasis": "SQLite devices/attributes/components inside blocklib/sources/smart_pillbox.eprj2; SQLite opened mode=ro",
            "symbolDocSha256": cont["symbolDocSha256"],
        },
        {
            "id": "live_547_profile",
            "kind": "boardwise-symbol-profile-measured",
            "path": live_path.as_posix(),
            "sha256": sha256(live_path),
            "bytes": live_path.stat().st_size,
            "deviceUuid": live_device_uuid,
            "libraryUuid": live_library_uuid,
            "symbolUuid": None,
            "symbolRef": live["symbolRef"],
            "partNumber": live_mpn,
            "lcsc": live_lcsc,
            "package": "LQFP-64 (cross-referenced by LCSC C431633 metadata; not stated in live source string)",
            "pinCount": len(live_pins),
            "hasPinTable": True,
            "evidenceGrade": "historical live host readback record (547G4D, sch.component_pins + sch.geometry bboxIds); not a new measurement in this batch",
            "source": live_source,
            "notes": live.get("notes", []),
        },
        {
            "id": "archive_068d_profile",
            "kind": "boardwise-symbol-profile-measured-archived",
            "path": (archive / "profiles.json").as_posix(),
            "sha256": sha256(archive / "profiles.json"),
            "bytes": (archive / "profiles.json").stat().st_size,
            "deviceUuid": None,
            "libraryUuid": None,
            "symbolUuid": None,
            "symbolRef": arch["symbolRef"],
            "title": arch.get("title"),
            "partNumber": MPN,
            "lcsc": LCSC,
            "package": "LQFP-64",
            "pinCount": len(arch_pins),
            "hasPinTable": True,
            "evidenceGrade": "historical live measured record embedded in archived 068D input (source field: measured on live host 2026-12-05, LCSC C431633); original .tmp_068d1 scratch path is gone",
            "source": arch.get("source", ""),
            "notes": arch.get("notes", []),
        },
        {
            "id": "archive_068d_circuit",
            "kind": "boardwise-circuit-spec",
            "path": (archive / "circuit.json").as_posix(),
            "sha256": sha256(archive / "circuit.json"),
            "bytes": (archive / "circuit.json").stat().st_size,
            "deviceUuid": None,
            "libraryUuid": None,
            "symbolUuid": None,
            "symbolRef": MPN,
            "partNumber": MPN,
            "lcsc": None,
            "package": None,
            "pinCount": None,
            "hasPinTable": False,
            "evidenceGrade": "archived source netlist (the input that declares U1.12 on BOOT0_N)",
            "presentationSha256": sha256(archive / "presentation.json"),
            "presentationBytes": (archive / "presentation.json").stat().st_size,
        },
        {
            "id": "mcu_synthetic_fixture_profile",
            "kind": "boardwise-symbol-profile-synthetic-sanitized",
            "path": (fixture / "profiles.json").as_posix(),
            "sha256": sha256(fixture / "profiles.json"),
            "bytes": (fixture / "profiles.json").stat().st_size,
            "deviceUuid": None,
            "libraryUuid": None,
            "symbolUuid": None,
            "symbolRef": fixture_mcu["symbolRef"],
            "title": fixture_mcu.get("title"),
            "partNumber": None,
            "lcsc": None,
            "package": None,
            "pinCount": len(fixture_pins),
            "hasPinTable": True,
            "evidenceGrade": "checked-in synthetic fixture; sanitized geometry/names only, not an official identity source",
            "source": fixture_mcu.get("source", ""),
            "circuitSha256": sha256(fixture / "circuit.json"),
        },
        {
            "id": "derived_decode_evidence_547_facts",
            "kind": "previously-derived-symbol-decode-json",
            "path": decode_path.as_posix(),
            "sha256": sha256(decode_path),
            "bytes": decode_path.stat().st_size,
            "deviceUuid": dec.get("device"),
            "libraryUuid": None,
            "symbolUuid": dec.get("uuid"),
            "symbolRef": dec_key,
            "partNumber": MPN,
            "lcsc": None,
            "package": None,
            "pinCount": len(dec["pins"]),
            "hasPinTable": True,
            "evidenceGrade": "derived historical evidence; this probe re-decoded the container and confirmed every pin field agrees",
            "agreesWithFreshContainerDecode": True,
        },
        {
            "id": "blocklib_parts_metadata",
            "kind": "part-library-metadata-json",
            "path": parts_path.as_posix(),
            "sha256": sha256(parts_path),
            "bytes": parts_path.stat().st_size,
            "deviceUuid": part_entry.get("deviceUuid"),
            "libraryUuid": part_entry.get("libraryUuid"),
            "symbolUuid": None,
            "symbolRef": part_entry.get("mpn"),
            "partNumber": part_entry.get("mpn"),
            "manufacturer": part_entry.get("manufacturer"),
            "lcsc": part_entry.get("lcsc"),
            "package": "LQFP-64",
            "footprintName": part_entry.get("footprint_name"),
            "pinCount": None,
            "hasPinTable": False,
            "evidenceGrade": "metadata cross-reference only (LCSC part, UUIDs, footprint, datasheet); no pin table in this record",
            "datasheetUrl": part_entry.get("datasheetUrl"),
            "footprintNameVerified": part_entry.get("footprint_name_verified"),
        },
    ]
    pins_by_source = {
        "official_symbol_container_smart_pillbox": cont_pins,
        "live_547_profile": live_pins,
        "archive_068d_profile": arch_pins,
        "mcu_synthetic_fixture_profile": fixture_pins,
    }

    code_path = [
        {"file": "src/boardwise/core/circuitspec.py", "lines": "209-212", "symbol": "SpecNet", "summary": "CircuitSpec members are opaque '<partId>.<pin>' strings; membership is a netlist fact."},
        {"file": "src/boardwise/core/circuitspec.py", "lines": "640-655", "symbol": "_nets_from", "summary": "Declared net members are parsed by _pin_list into strings and stored, without consulting any SymbolProfile."},
        {"file": "src/boardwise/core/circuitspec.py", "lines": "1093-1104", "symbol": "_pin_ref", "summary": "Pin reference validation checks only non-empty partId.pin and that the part exists; it never checks pin number/name against a profile."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "136-148", "symbol": "PIN_ROTATION_DIRECTIONS", "summary": "Raw PIN row rotation is tip-toward-body; outward direction is its opposite: 0->left, 90->down, 180->right, 270->up. Explicitly not COMPONENT rotation."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "118-126", "symbol": "DIRECTION_SOURCE_BODY / DIRECTION_SOURCE_PIN", "summary": "Pin direction provenance distinguishes body-box geometry from the PIN record's own rotation."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "1186-1217", "symbol": "_pin_direction", "summary": "If the PIN row states a mappable raw rotation, map via PIN_ROTATION_DIRECTIONS and mark directionSource=pin-record; otherwise derive from tip vs body box and mark body-box."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "1416-1445", "symbol": "_direction", "summary": "Geometry fallback compares tip x/y against body box overshoot; strictly left/right/below/above, farthest overshoot wins; no component pose is read."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "271-301", "symbol": "SymbolPin", "summary": "SymbolPin stores number (primary key), tip, name (display/alias), outward direction + direction_source, length, role fields."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "410-415", "symbol": "SymbolProfile.pin", "summary": "pin(number) looks up strictly by item.number == number."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "1473-1508", "symbol": "_pins_from", "summary": "Profile JSON pins require unique string 'number'; 'name' is optional text; direction is validated as left/right/up/down or empty."},
        {"file": "src/boardwise/core/symbolprofile.py", "lines": "798-803", "symbol": "role_of_pin", "summary": "Electrical role prefers explicit electricalRole, else falls back to pin NAME lookup; name does not override number identity."},
        {"file": "src/boardwise/engines/drawcompiler.py", "lines": "4807-4821", "symbol": "_pin_of_token", "summary": "Spec token resolves by NUMBER first (profile.pin(token)), then exact pin.name; no alias segmentation here. '12' therefore resolves to pin number 12 regardless of function label."},
        {"file": "src/boardwise/engines/drawcompiler.py", "lines": "4824-4829", "symbol": "_posed_tip", "summary": "Placed tip = transform of pin.tip by chosen SymbolPose(rotation, mirror); number/name lookup precedes pose geometry."},
        {"file": "src/boardwise/engines/drawcompiler.py", "lines": "3665-3673", "symbol": "_part_nets", "summary": "Maps raw spec pin token strings to net ids per part; no semantic check of pin function."},
        {"file": "src/boardwise/engines/drawcompiler.py", "lines": "12435-12458", "symbol": "_pin_local / _pin_point", "summary": "Pin tip geometry is resolved from the same token -> _pin_of_token -> _posed_tip; page point adds part origin."},
        {"file": "src/boardwise/engines/drawcompiler.py", "lines": "12788-12824", "symbol": "_pin_escape / _pin_direction", "summary": "Pin-local direction left/right/up/down is mapped to vector; pose rotates/mirrors it to page direction; fallback is normalized posed tip. This is 'side' used for branch routing."},
        {"file": "src/boardwise/engines/grammar/base.py", "lines": "1166-1178", "symbol": "profile_pin_for", "summary": "Grammar binding also matches number first, then name, and records which matched."},
        {"file": "src/boardwise/engines/drawapply.py", "lines": "974-994", "symbol": "pin_tokens", "summary": "547F: a profile pin's legal tokens include number, full name, and '-'-split name segments (e.g. PB8-BOOT0 -> PB8, BOOT0) for module_plan/island canonicalization."},
        {"file": "src/boardwise/engines/drawapply.py", "lines": "997-1030", "symbol": "pin_number_for", "summary": "547F resolves token to physical pin NUMBER: number first, then exact name, then unique alias segment; ambiguous alias refused; the answer is always the number because plan/readback are keyed by number."},
        {"file": "src/boardwise/engines/drawapply.py", "lines": "1033-1051", "symbol": "_canonical_member", "summary": "Spec member spelling is canonicalized to the resolved physical pin number for island expectations."},
        {"file": "src/boardwise/engines/v4circuitspec.py", "lines": "24-37", "symbol": "_pin_mismatch", "summary": "Native readback verification keys pins by number and compares name and tip; identity is physical number with name attached."},
        {"file": "tests/test_068i_signal_shunt.py", "lines": "10-19", "symbol": "_profile", "summary": "068I builds in-memory synthetic profiles via SymbolProfile.from_dict; it does not load any official library file."},
        {"file": "tests/test_068i_signal_shunt.py", "lines": "22-28", "symbol": "_case", "summary": "Current 068I HOST has 64 synthetic pins: pin 12 is named MODE, pin 61 defaults to IO61, pins 63/64 are VSS/VDD; net STRAP is U7.12 + R8.1 (lines 45-51)."},
        {"file": "tests/test_068i_signal_shunt.py", "lines": "62-72", "symbol": "_draw", "summary": "Expected wired set adds U7.63 to GND and U7.64 to VCC_3V3 implicitly; 28 wired / 52 unused over a 64-pin synthetic U7 plus 16 passive pins."},
        {"file": "tests/mcu_synthetic.py", "lines": "28-57", "symbol": "circuit / book", "summary": "717C/F/G/I load checked-in sanitized fixture profiles.json (SYN-U-64P) and substitute shared PWR-OUT as VCC alias; no official library asset is read."},
        {"file": "tests/fixtures/mcu_synthetic/README.md", "lines": "9-18", "symbol": "Contents", "summary": "Fixture is a deterministic sanitized reduction: symbolRef/title/value synthetic, vendor codes and real device name removed; pin numbers/names/geometry kept."},
    ]

    count = {
        "profilePinCount": len(arch_pins),
        "passivePinCount": 16,
        "totalPinPoints": total_pins,
        "declaredUniqueMembers": len(declared_unique),
        "declaredU1Pins": sorted(u1_wired_declared, key=int),
        "declaredU1PinCount": len(u1_wired_declared),
        "implicitSupplyAddedBy717A": {"U1.63": "GND", "U1.64": "VCC_3V3"},
        "wiredIncludingImplicit": len(wired_with_implicit),
        "unmentionedTotal": unused_total,
        "unmentionedU1": unused_u1,
        "note": "717A profile_pin_count=80 is all pin points (64-pin U1 + 16 passive pins), not an 80-pin MCU; 28 wired = 12 U1 + 16 passive; all 52 unused are U1 pins.",
        "matches717APinAudit": True,
    }

    comparisons = {
        "authoritativePinMap": {
            "pinCount": 64,
            "allFourPinTablesAgreeOnNumberNameDirection": authoritative_agree,
            "sides": side_counts(arch_pins),
            "specialPins": {
                str(n): {k: arch_pins[str(n)][k] for k in ("name", "direction", "tip", "length", "directionSource") if k in arch_pins[str(n)]}
                for n in KEY_PINS
            },
        },
        "boot0NetConflict": {
            "net": "BOOT0_N",
            "declaredU1Members": boot_members,
            "resolvedProfilePinNumber": "12",
            "resolvedProfilePinName": pin12["name"],
            "namedBoot0PinsInProfile": boot_named["authoritative"],
            "namedBoot0PinName": arch_pins["61"]["name"],
            "namedBoot0PinDeclaredInAnyNet": "61" in u1_net,
            "mismatch": pin12["name"] != "PB8-BOOT0",
            "classification": "source-circuit net-label / pin-function conflict: BOOT0_N is wired to physical pin 12 named PA0; the only BOOT0-named profile pin is 61 PB8-BOOT0, absent from every net",
            "notPackageOrKeyCollision": "Both official-derived sources and the measured profiles agree U1 is a 64-pin symbol; pin 12 is PA0 on all of them. The code correctly resolved token '12' by number.",
        },
        "implicitSupplyGap": {
            "profilePins63_64": {"63": arch_pins["63"]["name"], "64": arch_pins["64"]["name"]},
            "declaredInCircuitNets": False,
            "717APinAuditSource": "evidence/717a_draw/pin-audit.json + prepare.py lines 56-57/91-99 added them as implicit supply in expectations; CircuitSpec did not declare them",
            "counts": count,
        },
        "currentTest068i": {
            "partId": "U7",
            "symbolRef": "HOST",
            "title": "CONTROLLER-64",
            "pinCount": 64,
            "pin12Name": "MODE",
            "pin61Name": "IO61",
            "pin63Name": "VSS",
            "pin64Name": "VDD",
            "realLibraryLoaded": False,
            "basis": "tests/test_068i_signal_shunt.py:10-28,45-51,62-72 (ephemeral in-memory profile; not an official asset)",
        },
        "fixture717": {
            "profilePath": (fixture / "profiles.json").as_posix(),
            "circuitPath": (fixture / "circuit.json").as_posix(),
            "symbolRef": fixture_mcu["symbolRef"],
            "pin12Name": fixture_pins["12"]["name"],
            "pin61Name": fixture_pins["61"]["name"],
            "boot0Members": fixture_boot[0]["members"],
            "matchesAuthoritativeNamesAndSides": authoritative_agree,
            "isAuthoritativeIdentity": False,
        },
        "localCh32V203Search": {
            "performed": True,
            "roots": ["E:/boardwise/blocklib", "E:/boardwise/tests/fixtures", "E:/LC Project", "C:/Users/xiangyu/.easyeda", "C:/Users/xiangyu/.easyeda-agent", "C:/Users/xiangyu/AppData/Roaming/jlc-assistant"],
            "method": "Get-ChildItem -Recurse -Depth 4 -Filter '*CH32V203*' per root; plus read-only SQLite device-title LIKE '%CH32%' across four blocklib eprj2 containers; blocklib/parts.json and symbols/*.json text search",
            "filenameHits": 0,
            "containerDeviceTitleHits": 0,
            "partsJsonHits": 0,
            "conclusion": "No local official CH32V203C8T6/CH32V203 Symbol JSON or pin table was found in the bounded roots. README prose mentions CH32V203C8T6 for a board but is not a pin-map source; its package/pin count is not asserted here from memory.",
        },
    }

    audit = {
        "schema": "boardwise-mcu-pinmap-audit/v1",
        "task": "d3-mcu-pinmap-1223",
        "baseSha": "774df9879b284ec9a98aeaaf2d5e97fe765c59b3",
        "readOnly": True,
        "onlineProbe": {
            "daemonPort": 61190,
            "tcpListenFound": False,
            "schComponentPinsNewMeasurement": "not performed: no listener on 61190 at check time; daemon was not started",
            "historicalRecordsOnly": True,
        },
        "actualMcu": {
            "partNumber": MPN,
            "lcsc": LCSC,
            "package": "LQFP-64",
            "footprintName": part_entry.get("footprint_name"),
            "pinCount": 64,
            "notCh32V203C8T6": "All authoritative records identify STM32G431RBT6 / LCSC C431633 / 64-pin LQFP-64. No record in 068I/717A or archived 068D inputs names CH32V203C8T6.",
        },
        "sources": sources,
        "pinsBySource": pins_by_source,
        "codePathEvidence": code_path,
        "comparisons": comparisons,
        "verdict": "resolvable",
        "verdictReason": "Authoritative pin number<->name<->side mapping for the actual MCU (STM32G431RBT6 / C431633 / LQFP-64) is resolved: historical live host readback, the archived live-measured normalized profile, and a fresh read-only decode of the local official-library symbol agree on all 64 pins. The 068I/717A conflict is therefore resolved as a source-circuit member error: BOOT0_N declares U1.12, which is PA0, while the only BOOT0-named pin is U1.61 PB8-BOOT0. It is not a CH32V203C8T6 package mismatch, not an 80-pin MCU count, and not a pin-key lookup bug.",
        "unresolvedBoundaries": {
            "circuitIntentResolved": False,
            "detail": "Whether the intended design should move BOOT0_N to U1.61 or rename/remove the net is the circuit owner's decision. This read-only audit did not edit any circuit, profile, code or test and does not authorize silently rewiring.",
            "ch32V203C8T6LocalOfficialTableFound": False,
            "vanishedScratchPath": "The original .tmp_068d1/inputs/mcu/boardwise path named by evidence/717a_draw/prepare.py no longer exists; archived 068D input evidence/sch-parity-1220/modules/exact_run/inputs/mcu is the surviving source-shaped copy and its counts match 717A pin-audit. Byte identity with the vanished scratch path cannot be checked.",
            "newLiveMeasurement": False,
        },
    }
    return audit


def verify_audit(audit: dict, repo: Path, fixture_root: Path) -> dict:
    """Independent assertions over an audit JSON; raises AuditError if tampered."""
    fresh = build_audit(repo, fixture_root)
    if audit.get("verdict") != "resolvable":
        raise AuditError("verdict is not resolvable")
    # identity and hash checks on every pin-bearing source in the supplied audit
    fresh_sources = {s["id"]: s for s in fresh["sources"]}
    for src in audit.get("sources", []):
        sid = src.get("id")
        if sid not in fresh_sources:
            raise AuditError(f"unknown source id {sid}")
        for key in ("sha256", "bytes", "pinCount", "deviceUuid", "symbolUuid", "lcsc", "partNumber", "package"):
            if src.get(key) != fresh_sources[sid].get(key):
                raise AuditError(f"source {sid} field {key} differs from current evidence")
    pins_map = audit.get("pinsBySource", {})
    expected_ids = ["official_symbol_container_smart_pillbox", "live_547_profile", "archive_068d_profile", "mcu_synthetic_fixture_profile"]
    for sid in expected_ids:
        pins = pins_map.get(sid, {})
        if len(pins) != 64:
            raise AuditError(f"{sid}: expected 64 pins, got {len(pins)}")
        expected = {"12": ("PA0", "left"), "61": ("PB8-BOOT0", "right"), "63": ("VSS", "right"), "64": ("VDD", "right"), "7": ("PG10-NRST", "left")}
        for num, (name, side) in expected.items():
            row = pins.get(num, {})
            if row.get("name") != name or row.get("direction") != side:
                raise AuditError(f"{sid}: pin {num} is {row.get('name')}/{row.get('direction')}, expected {name}/{side}")
        sc = side_counts(pins)
        if sc != {"left": 32, "right": 32}:
            raise AuditError(f"{sid}: unexpected side counts {sc}")
    boot = audit.get("comparisons", {}).get("boot0NetConflict", {})
    if boot.get("resolvedProfilePinName") != "PA0" or boot.get("namedBoot0PinsInProfile") != ["61"] or boot.get("mismatch") is not True:
        raise AuditError("BOOT0 mismatch classification is missing or altered")
    counts = audit.get("comparisons", {}).get("implicitSupplyGap", {}).get("counts", {})
    if (counts.get("totalPinPoints"), counts.get("wiredIncludingImplicit"), counts.get("unmentionedTotal"), counts.get("unmentionedU1")) != (80, 28, 52, 52):
        raise AuditError("717A count reconciliation fields altered")
    if audit.get("comparisons", {}).get("actualMcu") is not None:
        raise AuditError("unexpected actualMcu nesting")
    if audit.get("actualMcu", {}).get("partNumber") != "STM32G431RBT6" or audit.get("actualMcu", {}).get("lcsc") != "C431633":
        raise AuditError("actual MCU identity altered")
    if audit.get("actualMcu", {}).get("pinCount") != 64:
        raise AuditError("actual MCU pin count altered")
    if audit.get("onlineProbe", {}).get("tcpListenFound") is not False:
        raise AuditError("onlineProbe claim altered: this batch found no listener")
    if "ch32V203" in json.dumps(audit.get("actualMcu", {})).lower():
        raise AuditError("actual MCU mislabelled as CH32V203")
    return {
        "ok": True,
        "verdict": audit["verdict"],
        "checkedSources": len(audit["sources"]),
        "checkedPinTables": len(expected_ids),
        "pinsPerTable": 64,
        "actualMcu": audit["actualMcu"]["partNumber"],
        "actualLcsc": audit["actualMcu"]["lcsc"],
        "pin12": "PA0/left",
        "pin61": "PB8-BOOT0/right",
        "counts": "80 total pin points = 64 U1 + 16 passive; 28 wired incl. implicit 63/64; 52 unmentioned",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="main repository root holding evidence/ and blocklib/")
    parser.add_argument("--fixture-root", default=None, help="tree holding tests/fixtures/mcu_synthetic (default: script's worktree root)")
    parser.add_argument("--out", default=None, help="write audit JSON to this path")
    parser.add_argument("--verify-audit", default=None, help="verify an existing audit JSON against recomputed evidence")
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    fixture_root = Path(args.fixture_root) if args.fixture_root else Path(__file__).resolve().parents[4]
    try:
        audit = build_audit(repo, fixture_root)
        if args.out:
            out = Path(args.out)
            out.write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if args.verify_audit:
            supplied = read_json(Path(args.verify_audit))
            summary = verify_audit(supplied, repo, fixture_root)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        elif not args.out:
            print(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(json.dumps({"ok": True, "out": str(Path(args.out)), "sources": len(audit["sources"]), "verdict": audit["verdict"]}, ensure_ascii=False))
        return 0
    except AuditError as exc:
        print(f"AUDIT ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
