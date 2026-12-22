"""Cleanup contract for the current architecture handbook and its history archive.

These assertions pin the handbook's structure and the section ownership of the
facts that other guards already rely on. They deliberately read the two
documents directly; the pre-existing contract tests remain untouched.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ARCH = REPO / "docs" / "architecture.md"
ARCHIVE = REPO / "docs" / "archive" / "architecture-notes-history-2026-12.md"

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _section(text: str, heading: str) -> str:
    """Return one Markdown section through the next heading of the same level."""
    match = re.search(rf"^{re.escape(heading)}[ \t]*$", text, re.MULTILINE)
    assert match is not None, f"missing section heading: {heading!r}"
    level = heading.split(" ", 1)[0]
    following = re.search(
        rf"^{re.escape(level)} ", text[match.end():], re.MULTILINE
    )
    end = match.end() + following.start() if following is not None else len(text)
    return text[match.start():end]


def _doc_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_architecture_is_a_bounded_current_manual():
    raw = _doc_text(ARCH)
    lines = raw.splitlines()
    assert 250 <= len(lines) <= 450, f"architecture handbook should stay concise, got {len(lines)}"
    assert raw.startswith("# boardwise Architecture\n")
    assert "Status: current architecture handbook" in raw
    for heading in (
        "## Design principles",
        "## System shape",
        "## Module rules (v0.3, 2026-09-16)",
        "### Module owners and the import guard",
        "## Three coordinate spaces (corrected 2026-09-18)",
        "## DSH plugin boundary",
        "## Rust boundary and migration discipline",
    ):
        _section(raw, heading)


def test_primary_channel_and_evidence_section_pins_verified_lceda_tokens():
    section = _squash(_section(
        _doc_text(ARCH), "## Official LCEDA CLI primary channel and evidence (2026-12-07)"
    ))
    required = (
        "primary channel", "compatibility fallback", "26 native warnings",
        "boardwise_lceda_netlist", "boardwise_lceda_render",
        "boardwise_review_official_evidence", "boardwise_review_read",
        "officialCli", "38,563", "281,796", "incomplete", "76",
        "260f9f1388330f3c", "REAL-CALL.md", "PCB-ACCEPTANCE.md",
        "evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md",
        "evidence/lceda-cli-render/PCB1-ACCEPTANCE.md",
        "evidence/lceda-cli-review/REAL-DSH.md",
        "Low mandatory", "real DSH",
    )
    missing = [token for token in required if token not in section]
    assert missing == [], f"Primary channel section lost pinned tokens: {missing}"


def test_primary_channel_section_rejects_retired_or_overstated_claims():
    raw = _squash(_doc_text(ARCH))
    forbidden = (
        "and a real DSH tool call",
        "netlist / native render / review 消费未验",
        "netlist、native render、review 消费未验",
        "netlist、render、review 消费未验",
        "netlist/render/ review 消费未验",
        "Unverified**: netlist, native render and review consumption",
    )
    present = [token for token in forbidden if token in raw]
    assert present == [], f"architecture restored retired claims: {present}"
    section = _squash(_section(
        _doc_text(ARCH), "## Official LCEDA CLI primary channel and evidence (2026-12-07)"
    ))
    assert "not a board pass" in section
    assert "mayClaimPassed:false" in section
    assert "exit 0" in section.lower()


def test_local_beta_history_is_scoped_and_marked_non_release():
    section = _squash(_section(_doc_text(ARCH), "## DSH plugin boundary"))
    for token in (
        "deployment adaptation, not a release",
        ".tmp_boardwise_dsh",
        "recomputes nothing",
        "neither a visual pass",
        "Historical local beta deployment (2026-12-05)",
        "not the current release version",
    ):
        assert token in section, f"DSH section lost beta/deployment pin {token!r}"
    assert "0.6.5-beta.700an.2" in section
    assert "recomputes nothing" in section and "neither a visual pass" in section


def test_module_and_owner_sections_pin_current_contract():
    raw = _doc_text(ARCH)
    owners = _squash(_section(raw, "### Module owners and the import guard"))
    for token in (
        "199 modules", "61 `shared`", "71 `review`", "55 `draw`", "12 `assembly`",
        "contracts/module-owners.json", "LEGACY_EDGES", "No cross-owner exceptions",
    ):
        assert token in owners, f"owner section lost {token!r}"
    rules = _squash(_section(raw, "## Module rules (v0.3, 2026-09-16)"))
    for token in (
        "tests/test_layer_rules.py", "`core`", "`parsers`", "`rules`", "`engines`",
        "`bridge`", "`render`", "private name", "function-local import",
    ):
        assert token in rules, f"module-rules section lost {token!r}"


def test_coordinate_space_section_pins_single_conversion_boundary():
    section = _squash(_section(
        _doc_text(ARCH), "## Three coordinate spaces (corrected 2026-09-18)"
    ))
    for token in (
        "tests/test_coordinate_guards.py", "parsers/schematic.py::_page_y",
        "_page_box", "stored_y = -canvas_y", "engines/generate.py::canvas_pin_offsets",
        "mil_to_mm", "mm_to_mil", "25.4", "39.37", "core/geometry.py",
        "transform_point", "part_positions_canvas", "_file", "mm is output",
    ):
        assert token in section, f"coordinate section lost {token!r}"


def test_draw_chain_pins_zero_copper_rule_and_value_clause_boundaries():
    raw = _doc_text(ARCH)
    flattened = _squash(raw)
    assert "no conductor may join two of them" in flattened
    assert "one exception is the flow edge" not in flattened
    assert flattened.index("### Where a drawn layout comes from (053)") < flattened.index(
        "**Values are read, and judged (676).**"
    ) < flattened.index("## Where design intent comes from")

    start = raw.index("**Values are read, and judged (676).**")
    end = raw.index("## Where design intent comes from", start)
    clause = _squash(raw[start:end])
    for token in (
        "V_calc` and `err", "reports the ratio", "continuousCurrent",
        "this build supplies none", "decisions[<subject>].value",
        "no declared tolerance, so not judged", "facts-missing",
        "quotes the field", "circuit-invalid", "never a silent pass",
        "tests/test_676_divider_values.py", "test_676_flyback_values.py",
        "test_676_power_entry_values.py", "test_676_periphery_roles.py",
    ):
        assert token in clause, f"value clause lost {token!r}"


def test_history_archive_keeps_its_metadata_and_original_historical_segments():
    raw = _doc_text(ARCHIVE)
    lines = raw.splitlines()
    assert lines[0].startswith("# Architecture notes 历史归档")
    assert "## 归档元数据" in raw
    for token in (
        "**来源**", "**目标路径**", "**归档日期**：2026-12-22",
        "敏感信息审查", "历史快照非当前架构", "docs/architecture.md",
    ):
        assert token in raw, f"archive metadata lost {token!r}"
    for phrase in (
        "Status: v0.3, 2026-09-16 — supersedes v0.2.",
        "Before 190 the same question",
        "boardwise-dsh 0.6.5-beta.700an.2",
        "## Phases",
        "## Decisions log",
        "2026-09-17  **Input understanding starts",
    ):
        assert _squash(phrase) in _squash(raw), f"archived original segment lost {phrase!r}"
    assert "52 NC" not in raw, "archive must not carry the forbidden 52 NC marker"
    assert len(lines) > 600


def test_archive_links_use_the_extra_archive_directory_level():
    raw = _doc_text(ARCHIVE)
    assert "(../../contracts/module-owners.json)" in raw
    assert "(../../tests/test_owner_rules.py)" in raw
    assert "(../review-assets.md)" in raw
    assert "(../architecture.md)" in raw
    assert "](../contracts/" not in raw
    assert "](../tests/" not in raw


def _tracked_files() -> set[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True
    )
    return {part.decode("utf-8") for part in result.stdout.split(b"\0") if part}


def _link_targets(text: str) -> list[str]:
    without_fences = re.sub(r"```.*?```", "", text, flags=re.S)
    without_inline = re.sub(r"`[^`\n]*`", "", without_fences)
    return [match.group(1).strip("<>") for match in LINK_RE.finditer(without_inline)]


def test_markdown_links_resolve_only_to_tracked_repository_files():
    tracked = _tracked_files()
    problems: list[str] = []
    for doc in (ARCH, ARCHIVE):
        relative_doc = doc.relative_to(REPO).as_posix()
        base = Path(relative_doc).parent
        for target in _link_targets(_doc_text(doc)):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_part = target.split("#", 1)[0].strip()
            if not path_part:
                continue
            resolved = (base / path_part).as_posix()
            parts: list[str] = []
            for part in resolved.split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if not parts:
                        parts = [".."]
                        break
                    parts.pop()
                else:
                    parts.append(part)
            normalized = "/".join(parts)
            if normalized.startswith(".."):
                problems.append(f"{relative_doc}: outside repo: {target}")
            elif normalized.split("/", 1)[0] in ("evidence", "outputs", ".tmp") or normalized.startswith(".tmp_"):
                problems.append(f"{relative_doc}: local artifact link: {target}")
            elif normalized not in tracked:
                problems.append(f"{relative_doc}: not tracked: {target}")
    assert problems == [], "broken or local-artifact Markdown links: " + "; ".join(problems)


def test_handbook_routes_history_and_named_executable_guards():
    raw = _doc_text(ARCH)
    assert "(archive/architecture-notes-history-2026-12.md)" in raw
    for guard in (
        "tests/test_layer_rules.py", "tests/test_owner_rules.py",
        "tests/test_coordinate_guards.py", "tests/test_action_catalogue.py",
        "tests/test_doc_claims.py", "tests/test_676_docs_value_clause.py",
    ):
        assert guard in raw, f"handbook no longer names executable guard {guard}"
    assert "contracts/module-owners.json" in raw
    assert "docs/rust-platform.md" not in raw  # linked as tracked relative Markdown instead
    assert "[Rust platform](rust-platform.md)" in raw
