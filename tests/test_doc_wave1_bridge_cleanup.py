"""doc-wave1-bridge：`docs/bridge.md` 协议手册清理后的结构、钉点、归档与链接守卫。

这批只整理文档，不改任何既有测试或源码；本文件把手册当前必须保留的协议事实、
动作表全集、549 角色闸钉词、归档原文和链接卫生钉在正文的语义位置。
"""

from __future__ import annotations

import posixpath
import re
import subprocess
from pathlib import Path

from boardwise.bridge.protocol import ACTIONS

ROOT = Path(__file__).resolve().parents[1]
BRIDGE_DOC = ROOT / "docs" / "bridge.md"
ARCHIVE = ROOT / "docs" / "archive" / "bridge-protocol-notes-history-2026-12.md"
ARCHIVE_REL = "archive/bridge-protocol-notes-history-2026-12.md"

TOP_TITLES = [
    "1. What the bridge is for",
    "2. Topology",
    "3. Transport and framing",
    "4. Action catalogue",
    "5. Error codes",
    "6. Connector-side states",
    "7. Liveness and reconnect",
    "8. Configuration reference",
    "9. Security posture",
    "10. Known limitations (v0)",
    "11. Relationship to `easyeda-agent` frames",
    "12. How the claims here were verified",
    "13. Manual verification checklist",
]

SUB_TITLES = [
    "### 3.1 Envelope",
    "### 3.2 The banner, and why the daemon speaks first",
    "### 3.3 Handshake",
    "### 3.4 Pairing: an explicit authorisation, not first-use trust (549)",
    "### 3.5 The window hub, and routing by project or instance (023)",
    "### 7.1 The background watchdog (026b)",
]

# 整理前从 protocol.ACTIONS 与 §4 表对照得到的完整动作名集合（68 个）。
BASELINE_ACTION_NAMES = (
    "hello", "pair.authorize", "ping", "document.current", "sys.identity",
    "sys.probe", "sys.self_update", "sys.get_document_file", "sys.get_project_file",
    "sys.get_document_source", "sys.set_document_source", "sch.drc_check",
    "pcb.drc_check", "pcb.drc_ruleset", "pcb.net_class.list", "pcb.connection_probe",
    "pcb.path_probe", "sys.connector_status", "sys.log_read", "sch.readback",
    "pcb.readback", "export.screenshot", "export.render", "canvas.highlight",
    "sch.netlist", "sch.geometry", "sch.list_attributes", "sch.move_attribute",
    "pcb.geometry", "sch.doc.new", "sch.place_component", "sch.place_cbb",
    "sch.place_project_cbb", "sch.place_wire", "sch.place_netlabel", "sch.place_text",
    "sch.place_power", "sch.place_netport", "sch.delete_primitives",
    "pcb.delete_primitives", "sch.modify_primitive", "pcb.modify_primitive",
    "pcb.place_component", "sch.component_pins", "sch.set_pin_no_connected",
    "lib.symbol.get", "lib.symbol_file.get", "lib.footprint_file.get",
    "lib.device.get", "lib.device.search", "lib.footprint.get", "lib.cbb.search",
    "lib.cbb.get", "lib.cbb.personal", "lib.cbb.libraries", "lib.cbb.export",
    "sch.set_component_attribute", "sch.doc.save", "doc.list", "doc.focus",
    "doc.delete_page", "export.fab", "lib.recommend", "review.mark", "doc.open",
    "board.doc.new", "pcb.doc.new", "doc.rename",
)


def _text(path: Path = BRIDGE_DOC) -> str:
    return path.read_text(encoding="utf-8")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _section(start: str, end: str, text: str | None = None) -> str:
    body = _text() if text is None else text
    i = body.index(start)
    j = body.index(end, i + len(start))
    return body[i:j]


def _section_4() -> str:
    return _section("## 4. Action catalogue", "## 5. Error codes")


def _section_5() -> str:
    return _section("## 5. Error codes", "## 6. Connector-side states")


def _section_8() -> str:
    return _section("## 8. Configuration reference", "## 9. Security posture")


def _section_13() -> str:
    return _text().split("## 13. Manual verification checklist", 1)[1]


def _row(action: str, section: str | None = None) -> str:
    body = _section_4() if section is None else section
    rows = [line for line in body.splitlines() if line.startswith(f"| `{action}` |")]
    assert len(rows) == 1, f"expected exactly one §4 row for {action}, got {len(rows)}"
    return rows[0]


def _action_table() -> list[tuple[str, str, str]]:
    lines = _section_4().splitlines()
    start = next(
        i for i, line in enumerate(lines) if line.startswith("| action | owner | risk |")
    )
    rows: list[tuple[str, str, str]] = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        match = re.match(
            r"^\| `([a-z][a-z0-9_.]*)` \| ([^|]+) \| ([^|]+) \|", line
        )
        assert match, f"malformed §4 table row: {line[:140]}"
        rows.append(
            (
                match.group(1),
                match.group(2).strip(),
                match.group(3).strip().strip("*").strip(),
            )
        )
    return rows


def _tracked() -> set[str]:
    raw = subprocess.run(
        ["git", "ls-files", "--cached", "-z"],
        cwd=str(ROOT),
        capture_output=True,
        check=True,
    ).stdout
    return {x.decode("utf-8") for x in raw.split(b"\0") if x}


LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _relative_links(path: Path) -> list[tuple[str, str]]:
    """(target, repo-relative resolved path) for links outside code/inline code."""
    raw = path.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", raw, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    rel_dir = path.relative_to(ROOT).parent.as_posix()
    found: list[tuple[str, str]] = []
    for match in LINK_RE.finditer(text):
        target = match.group(1).strip("<>")
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        part = target.split("#", 1)[0].strip()
        if not part or "\\" in part or re.match(r"^[A-Za-z]:", part):
            continue
        if part.startswith("/"):
            resolved = posixpath.normpath(part.lstrip("/"))
        else:
            resolved = posixpath.normpath(posixpath.join(rel_dir, part))
        found.append((target, resolved))
    return found


# ---------------------------------------------------------------------------
# 1. Structure and anchors
# ---------------------------------------------------------------------------


def test_top_level_and_subsection_structure_is_preserved():
    text = _text()
    top = re.findall(r"^## (\d+)\. (.+)$", text, flags=re.M)
    assert [f"{number}. {title}" for number, title in top] == TOP_TITLES
    assert [int(number) for number, _ in top] == list(range(1, 14))
    positions = [text.index(f"## {title}") for title in TOP_TITLES]
    assert positions == sorted(positions)

    sub_positions = [text.index(title) for title in SUB_TITLES]
    assert sub_positions == sorted(sub_positions)
    for title in SUB_TITLES:
        assert text.count(title) == 1, f"section heading must appear once: {title}"

    assert text.index("## 4. Action catalogue") < text.index("## 5. Error codes")
    assert "### Readback and three-state answers (572B)" in _section_4()
    assert not re.search(r"^## 572B", text, flags=re.M), (
        "the dated 572B patch section was folded into current §4, not left as a "
        "top-level dated section"
    )


def test_section_10_keeps_its_stable_item_numbers():
    sec10 = _section("## 10. Known limitations (v0)", "## 11. Relationship to")
    items = re.findall(r"^(\d+)\. \*\*", sec10, flags=re.M)
    assert [int(n) for n in items] == list(range(1, 30)), (
        "docs elsewhere cite §10 item 9 / §10.14 / §10.19-22 / §10.27-29; the "
        "numbered list must keep all 29 slots"
    )
    assert "Withdrawn claim: an out-of-flow netlist export" in sec10
    assert "The daemon does not change version when the CLI does" in sec10


# ---------------------------------------------------------------------------
# 2. Action catalogue coverage
# ---------------------------------------------------------------------------


def test_action_table_matches_protocol_and_never_drops_a_baseline_action():
    rows = _action_table()
    by_name = {action.name: action for action in ACTIONS}
    names = [name for name, _, _ in rows]
    assert len(names) == len(set(names)), "duplicate action rows in §4"
    assert set(names) == set(by_name), (
        f"§4 differs from protocol.ACTIONS: doc-only={sorted(set(names) - set(by_name))}, "
        f"code-only={sorted(set(by_name) - set(names))}"
    )
    missing = set(BASELINE_ACTION_NAMES) - set(names)
    assert not missing, f"baseline actions lost from §4: {sorted(missing)}"
    assert set(BASELINE_ACTION_NAMES) <= set(by_name)
    for name, owner, risk in rows:
        action = by_name[name]
        assert owner == action.owner, f"{name} owner drifted: {owner} != {action.owner}"
        assert risk == action.risk, f"{name} risk drifted: {risk} != {action.risk}"
    assert len(rows) == 68


def test_every_current_action_name_is_in_section_4_text():
    sec4 = _section_4()
    missing = [action.name for action in ACTIONS if f"`{action.name}`" not in sec4]
    assert not missing, f"actions absent from §4 text: {missing}"


# ---------------------------------------------------------------------------
# 3. Load-bearing pin words in their semantic sections
# ---------------------------------------------------------------------------


def test_pair_authorize_and_unauthorized_error_code_rows_keep_549_semantics():
    text = _text()
    offending = [
        line
        for line in text.splitlines()
        if "role-not-allowed" in line and "gets `UNAUTHENTICATED`" in line
    ]
    assert offending == [], (
        "role-not-allowed is BAD_REQUEST, never attributed to UNAUTHENTICATED: "
        + " || ".join(offending)
    )

    pair_row = _row("pair.authorize")
    assert "role-not-allowed" in pair_row
    assert "gets `BAD_REQUEST`" in pair_row
    assert "gets `UNAUTHENTICATED`" not in pair_row

    global_unauth_rows = [
        line for line in text.splitlines() if line.startswith("| `UNAUTHENTICATED`")
    ]
    assert len(global_unauth_rows) == 1, (
        "only the §5 error-codes row may start with `| `UNAUTHENTICATED``"
    )
    unauth_rows = [
        line for line in _section_5().splitlines()
        if line.startswith("| `UNAUTHENTICATED`")
    ]
    assert len(unauth_rows) == 1, "§5 must keep exactly one UNAUTHENTICATED row"
    row = unauth_rows[0]
    enumerated = re.search(r"`reason` is one of ([^.]*?)\.", row)
    assert enumerated, "§5 UNAUTHENTICATED row lost its reason list"
    reasons = set(re.findall(r"`([a-z0-9-]+)`", enumerated.group(1)))
    assert reasons == {
        "no-grant",
        "grant-expired",
        "code-missing",
        "code-mismatch",
        "record-changed",
        "connector-attached",
    }, f"UNAUTHENTICATED reasons drifted: {sorted(reasons)}"
    assert "role-not-allowed" not in reasons
    assert "role-not-allowed" in row, (
        "the §5 row should still point the reader at BAD_REQUEST for role-not-allowed"
    )


def test_lib_cbb_and_footprint_rows_keep_exact_pins_in_section_4():
    libraries = _row("lib.cbb.libraries")
    assert "excludes" in libraries
    assert "not** a substitute" in libraries

    personal = _row("lib.cbb.personal")
    assert "personal-library-unresolved" in personal
    assert "not" in personal and "diagnosis" in personal
    assert "no personal library" not in personal

    export = _row("lib.cbb.export")
    assert "复用模块名" in export and "17087" in export
    assert "cbb-source.epro2" not in export

    search = _row("lib.cbb.search")
    for token in (
        "scope keyword, not a uuid",
        "lib_Symbol.get(entry.uuid, 'project')",
        "sourceLibraryUuid",
        "provenance",
        "type === 17",
        "libraryType === '2'",
    ):
        assert token in search, f"lib.cbb.search row lost {token!r}"

    footprint = _row("lib.footprint_file.get")
    for token in ("getFootprintFileByFootprintUuid", "unmeasured", "PAD 4"):
        assert token in footprint, f"lib.footprint_file.get row lost {token!r}"
    assert "no electrical inference" in footprint.lower()


def test_placement_and_document_source_rows_keep_exact_pins_in_section_4():
    place_cbb = _row("sch.place_cbb")
    for token in (
        "createCbbSymbol",
        "block_symbol",
        "allowUnverifiedSourceSymbol",
        "PAGE_MISMATCH",
        "zero writes",
        "partial: true, verified: false",
        "an empty array is a real reading",
        "uuid", "libraryUuid", "expectedName", "symbolUuid", "projectUuid",
        "pageUuid", "x", "y", "rotation", "mirror",
    ):
        assert token in place_cbb, f"sch.place_cbb row lost {token!r}"

    place_project = _row("sch.place_project_cbb")
    for token in (
        "CBB Schematic",
        "lib_Symbol.get(uuid, 'project')",
        "exactly one local symbol",
        "createCbbSymbol",
        "block_symbol",
        "getState_Symbol().uuid === symbolUuid",
        "partial: true, verified: false",
        "empty is a real reading",
        "schematicUuid", "expectedName", "symbolUuid", "projectUuid", "pageUuid",
        "x", "y", "rotation", "mirror",
    ):
        assert token in place_project, f"sch.place_project_cbb row lost {token!r}"

    pcb_place = _row("pcb.place_component")
    for token in ("| write |", "**required**", "pageUuid", "landedAnyway", "appeared"):
        assert token in pcb_place, f"pcb.place_component row lost {token!r}"

    source = _row("sys.get_document_source")
    for token in ("{source, uuid, name, type,", "R1-2"):
        assert token in source, f"sys.get_document_source row lost {token!r}"


def test_ping_and_net_class_pins_live_in_their_semantic_sections():
    text = _text()
    sec4 = _section_4()
    sec35 = _section("### 3.5 ", "## 4. Action catalogue")
    sec4_n = _squash(sec4)
    sec35_n = _squash(sec35)

    assert "A daemon-owned action never consults a hint" in sec35_n
    assert "not a liveness probe for a window" in sec4_n
    assert "still gets a pong" in sec4_n
    assert "bridge status" in sec4 and "windows[]" in sec4
    assert _squash(text).count("not a liveness probe for a window") == 1
    assert _squash(text).count("A daemon-owned action never consults a hint") == 1

    row = _row("pcb.net_class.list")
    for token in (
        "| connector | read |",
        "getAllNetClasses",
        "getNetRules",
        "never",
        "`[]`",
        "PAGE_MISMATCH",
        "heuristic",
        "not",
    ):
        assert token in row, f"pcb.net_class.list row lost {token!r}"
    assert "pcbNetClassList" in text
    assert "pcbRenderViewport: true, pcbNetClassList: true" in sec4


def test_cli_and_configuration_contract_pins_survive_in_section_8():
    text = _text()
    sec8 = _section_8()
    assert "--params" in sec8
    assert "--project" in sec8 and "--instance" in sec8 and "--yes" in sec8
    assert "WINDOW_UNSPECIFIED" in sec8
    assert "BOARDWISE_WRITE_PROJECTS" in sec8
    assert "--no-reload" in sec8 and "reloadInMs" in sec8
    assert "BOARDWISE_NO_AUTO_DAEMON" in _section_13()

    # §8 must keep its configuration table and the current envelopes explanation.
    assert "| Daemon port | `BOARDWISE_PORT`, `--port` | `61190` |" in sec8
    assert "There is no `result` key in this protocol." in _squash(text)
    doc_open = _row("doc.open")
    doc_focus = _row("doc.focus")
    assert "| write |" in doc_open and "| write |" in doc_focus


def test_current_manual_checklist_uses_549_pair_code_not_self_pairing():
    text = _text()
    sec13 = _section_13()
    assert "boardwise bridge pair <CODE>" in sec13
    assert "pairCodeUsed: true" in sec13
    assert "D. Let the connector pair itself" not in _squash(text), (
        "pre-549 'connector pairs itself' instructions must not survive in §13"
    )
    assert "External interaction" in sec13 or "external interaction" in sec13


# ---------------------------------------------------------------------------
# 4. Archive integrity and links
# ---------------------------------------------------------------------------


def test_archive_exists_and_declares_metadata_and_snapshot_warning():
    assert ARCHIVE.is_file(), "archive file is missing"
    arc = _text(ARCHIVE)
    assert "## 归档元数据" in arc
    for phrase in (
        "来源文件与具体小节/原行段",
        "目标路径",
        "2026-12-22",
        "敏感信息审查结论",
        "历史快照非当前协议",
        "docs/bridge.md",
        "docs/archive/bridge-protocol-notes-history-2026-12.md",
        "无新增敏感信息",
    ):
        assert phrase in arc, f"archive metadata lost {phrase!r}"
    assert f"[history archive]({ARCHIVE_REL})" in _text()
    assert len(arc.splitlines()) > 500


def test_archive_preserves_moved_historical_passages_verbatim():
    arc_n = _squash(_text(ARCHIVE))
    doc_n = _squash(_text())
    moved = [
        "What task 004b actually delivered",
        "The machine measurements, against the target",
        "A failed socket lookup was silent",
        "D. Let the connector pair itself",
        "the connector shows a fingerprint it did not compute",
    ]
    for phrase in moved:
        assert phrase.lower() in arc_n.lower(), f"archive lost moved original passage: {phrase!r}"
    assert "What task 004b actually delivered" not in doc_n
    assert "D. Let the connector pair itself" not in doc_n
    assert "A failed socket lookup was silent" not in doc_n
    assert "原第 146–207 行" in arc_n
    assert "原第 2089–2339 行" in arc_n


def test_relative_markdown_links_resolve_to_git_tracked_files():
    tracked = _tracked()
    checked: list[tuple[str, str, str]] = []
    for path in (BRIDGE_DOC, ARCHIVE):
        for target, resolved in _relative_links(path):
            assert not resolved.startswith(".."), (
                f"{path.name}: link escapes repository: {target}"
            )
            assert (ROOT / resolved).is_file(), (
                f"{path.name}: link target does not exist: {target} -> {resolved}"
            )
            assert resolved in tracked, (
                f"{path.name}: link target is not git-tracked: {target} -> {resolved}"
            )
            checked.append((path.name, target, resolved))
    assert any(
        name == "bridge.md" and resolved == f"docs/{ARCHIVE_REL}"
        for name, _, resolved in checked
    ), "bridge.md lost the link to the archive"
    assert any(
        name == ARCHIVE.name and resolved == "docs/bridge.md"
        for name, _, resolved in checked
    ), "archive lost its link back to bridge.md"
    assert any(
        name == "bridge.md" and resolved == "docs/draw.md"
        for name, _, resolved in checked
    )


def test_no_local_artifact_markdown_links_in_bridge_doc_or_archive():
    forbidden = ("evidence", "outputs", ".tmp")
    for path in (BRIDGE_DOC, ARCHIVE):
        for target, resolved in _relative_links(path):
            top = resolved.split("/", 1)[0]
            assert top not in forbidden and not top.startswith(".tmp_"), (
                f"{path.name}: Markdown link points at a local artifact: {target}"
            )


def test_no_keyword_stuffing_and_prose_line_length_bounds():
    text = _text()
    fence = False
    prose: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            fence = not fence
            continue
        if fence or not stripped or stripped.startswith("|"):
            continue
        prose.append((number, line))
    longest = max((len(line), number) for number, line in prose)
    assert longest[0] <= 600, f"prose line {longest[1]} is {longest[0]} chars (run-together stuffing?)"

    # These exact pin tokens belong inside table rows, never pasted into prose.
    row_only = (
        "personal-library-unresolved",
        "getFootprintFileByFootprintUuid",
        "scope keyword, not a uuid",
        "exactly one local symbol",
        "partial: true, verified: false",
    )
    for token in row_only:
        hits = [(i + 1, line) for i, line in enumerate(text.splitlines()) if token in line]
        assert hits, f"missing table pin {token!r}"
        for number, line in hits:
            assert line.startswith("| `"), (
                f"pin {token!r} stuffed outside a table row at line {number}"
            )
            assert len(line) <= 6000, f"table row {number} is unreasonably long"

    # No prose line may pack several distinct protocol pin keywords together.
    pin_keywords = (
        "personal-library-unresolved",
        "getFootprintFileByFootprintUuid",
        "scope keyword, not a uuid",
        "exactly one local symbol",
        "allowUnverifiedSourceSymbol",
        "landedAnyway",
        "pairCodeRequired",
        "role-not-allowed",
        "WINDOW_UNSPECIFIED",
        "INSTANCE_STALE",
        "WRITE_PROJECT_FORBIDDEN",
        "getAllNetClasses",
        "pcbRenderViewport",
        "reloadInMs",
    )
    for number, line in prose:
        present = [token for token in pin_keywords if token in line]
        assert len(present) < 4, (
            f"line {number} looks like a keyword pile ({present}): {line[:160]}"
        )


def test_bridge_doc_stays_within_cleanup_line_budget():
    lines = _text().splitlines()
    assert 600 <= len(lines) <= 1200, (
        f"docs/bridge.md is {len(lines)} lines; this cleanup's target band is 600-1200"
    )
