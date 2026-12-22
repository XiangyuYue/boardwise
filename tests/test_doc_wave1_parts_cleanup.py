"""doc-wave1-parts: `docs/parts.md` stays a slim current-rules manual.

The cleanup moved measurements and superseded plans to
`docs/archive/parts-notes-history-2026-12.md`.  These tests pin the load-bearing
rules that must stay in the live manual (section level, not loose keywords), the
rule list against the source AST, the archive metadata/history, and the links.
"""

from __future__ import annotations

import ast
import posixpath
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PARTS = REPO / "docs" / "parts.md"
ARCHIVE = REPO / "docs" / "archive" / "parts-notes-history-2026-12.md"
RULES_DIR = REPO / "src" / "boardwise" / "rules"
MAX_LINES = 600
GATE_HEADING = "### The gate — three trust tiers, one field (522)"

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LOCAL_PREFIXES = ("evidence", "outputs", ".tmp")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _section(text: str, heading_prefix: str) -> str:
    """The body of one heading-delimited section (up to the next ###/##)."""
    lines = text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.startswith(heading_prefix)), None
    )
    assert start is not None, f"missing section: {heading_prefix!r}"
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("### ") or lines[j].startswith("## "):
            end = j
            break
    return "\n".join(lines[start:end])


def _gate() -> str:
    return _squash(_section(_read(PARTS), "### The gate"))


def _tracked_files() -> set[str]:
    raw = subprocess.run(
        ["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True
    ).stdout
    return {part.decode("utf-8") for part in raw.split(b"\0") if part}


def _machine_calculation_rule_ids() -> dict[str, str]:
    """Every rule class whose source sets REQUIRES_HUMAN_VERIFIED = False."""
    found: dict[str, str] = {}
    for path in sorted(RULES_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_constants = {
            target.id: statement.value.value
            for statement in tree.body
            if isinstance(statement, ast.Assign)
            and isinstance(statement.value, ast.Constant)
            for target in statement.targets
            if isinstance(target, ast.Name)
        }
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            flag = None
            rule_id = None
            for statement in node.body:
                if not isinstance(statement, ast.Assign):
                    continue
                names = [
                    t.id for t in statement.targets if isinstance(t, ast.Name)
                ]
                if "REQUIRES_HUMAN_VERIFIED" in names:
                    flag = ast.literal_eval(statement.value)
                if "id" in names:
                    if isinstance(statement.value, ast.Constant):
                        rule_id = statement.value.value
                    elif isinstance(statement.value, ast.Name):
                        rule_id = module_constants.get(statement.value.id)
                    else:
                        rule_id = ast.unparse(statement.value)
            if flag is False:
                assert rule_id, f"{path.name}:{node.name} has no id"
                found[str(rule_id)] = path.relative_to(REPO).as_posix()
    return found


def _links_after_stripping_code(path: Path) -> list[str]:
    text = _read(path)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    return [m.group(1).strip("<>") for m in LINK_RE.finditer(text)]


# ---------------------------------------------------------------------------
# shape and pointers
# ---------------------------------------------------------------------------


def test_parts_doc_line_budget_and_archive_pointer():
    text = _read(PARTS)
    lines = text.splitlines()
    assert len(lines) <= MAX_LINES, f"docs/parts.md is {len(lines)} lines (cap {MAX_LINES})"
    assert len(lines) >= 200, "the manual was truncated into a stub"
    assert "archive/parts-notes-history-2026-12.md" in text
    assert "## 归档元数据" not in text, "archive metadata belongs to the archive"


def test_parts_doc_keeps_the_current_rule_sections_and_commands():
    text = _read(PARTS)
    for heading in (
        "## What is on the shelf",
        "## The fact intake",
        "### Bulk addressing: `parts hunt` (520)",
        "### What a part actually owes: the obligation (558)",
        "### Stage three: the reading is handed over, `--apply-facts` (521)",
        "### Stage four: the attempt is declared, `--apply-attempts` (701A)",
        GATE_HEADING,
        "### Giving an entry its class: `parts classify` (527D / TASKMAP 523)",
        "### The other way out of the gate: `parts accept-unknown` (191A)",
        "## Selecting",
    ):
        assert heading in text, f"lost section heading: {heading}"
    for command in (
        "boardwise parts missing --file board.epro2",
        "boardwise parts hunt --live",
        "boardwise parts classify LM5164DDAR ic.buck",
        "boardwise parts accept-unknown",
        'boardwise parts select "100nF 0805"',
    ):
        assert command in text, f"lost command: {command}"


def test_parts_doc_has_no_stale_worktree_status_claim():
    text = _read(PARTS)
    for phrase in ("混合未提交", "工作树是混合未提交", "未 commit"):
        assert phrase not in text, f"stale worktree status leaked into current rules: {phrase}"


# ---------------------------------------------------------------------------
# The gate: source-backed rule list and tier vocabulary
# ---------------------------------------------------------------------------


def test_the_gate_lists_every_machine_calculation_rule_from_source():
    gate = _gate()
    rule_ids = _machine_calculation_rule_ids()
    assert len(rule_ids) == 10, f"unexpected REQUIRES_HUMAN_VERIFIED=False count: {sorted(rule_ids)}"
    missing = sorted(rid for rid in rule_ids if f"`{rid}`" not in gate)
    assert missing == [], f"The gate lost machine-tier rule ids: {missing}"


def test_facts_rule_defaults_to_human_and_the_doc_says_so():
    facts_py = (RULES_DIR / "facts.py").read_text(encoding="utf-8")
    tree = ast.parse(facts_py)
    default = None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "FactsRule":
            for statement in node.body:
                if isinstance(statement, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "REQUIRES_HUMAN_VERIFIED"
                    for t in statement.targets
                ):
                    default = ast.literal_eval(statement.value)
    assert default is True
    gate = _gate()
    assert "`FactsRule.REQUIRES_HUMAN_VERIFIED` defaults to **True**" in gate
    assert "only these ten `FactsRule` subclasses set it False" in gate


def test_pcb_decap_distance_is_a_pcb_rule_opt_in_not_a_facts_rule_flag():
    gate = _gate()
    assert "`pcb-decap-distance` is a `PcbRule`, not a `FactsRule`" in gate
    assert "allow_machine=True" in gate
    tree = ast.parse((RULES_DIR / "pcb" / "distance.py").read_text(encoding="utf-8"))
    decap = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "DecapDistance"
    )
    assert "PcbRule" in [ast.unparse(base) for base in decap.bases]
    flags = [
        statement for statement in decap.body
        if isinstance(statement, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "REQUIRES_HUMAN_VERIFIED"
            for t in statement.targets
        )
    ]
    assert flags == [], "pcb-decap-distance must not be counted as a FactsRule flag holder"


def test_the_gate_keeps_three_tiers_and_what_each_drives():
    gate = _gate()
    for tier in ("`candidate`", "`machine_verified`", "`verified`"):
        assert tier in gate, f"tier missing from The gate: {tier}"
    for phrase in (
        "current / derating / spacing / dropout / range **calculations**",
        "**not** connectivity conclusions, safety or isolation",
        "a human (`parts add --verified`, or the flip in a diff)",
        "**nothing** (039's behaviour, unchanged)",
    ):
        assert phrase in gate, f"lost tier meaning: {phrase}"


def test_the_gate_names_the_machine_label_and_the_legacy_alias():
    gate = _gate()
    for phrase in (
        "machine_trust_note",
        "参数来源：机器核验",
        "未人工确认",
        "read-only property",
        'facts_trust == "verified"',
        "facts_verified: true` → `verified`; `false` → `candidate`",
        "an **invalid** value (or a present `null`) is an error",
    ):
        assert phrase in gate, f"lost machine-label/legacy fact: {phrase}"


def test_the_gate_states_the_report_and_verdict_boundaries():
    gate = _gate()
    for phrase in (
        "completion.factsTrust.machineVerified",
        "unreviewedByClass",
        "机器核验待人工确认",
        "shelf_can_drive_rules",
        "machine_verified` never turns `completion.verdict` to `complete`",
        "`verified` / `machineVerified` / `candidate`",
    ):
        assert phrase in gate, f"lost report boundary: {phrase}"


# ---------------------------------------------------------------------------
# archive and links
# ---------------------------------------------------------------------------


def test_archive_has_metadata_and_representative_history():
    text = _read(ARCHIVE)
    assert "## 归档元数据" in text
    for phrase in (
        "来源文件：`docs/parts.md`",
        "目标路径：`docs/archive/parts-notes-history-2026-12.md`",
        "归档日期：2026-12-22",
        "敏感信息审查结论",
        "历史记录非当前规则",
        "原 68–173 行",
    ):
        assert phrase in text, f"archive metadata lost: {phrase}"
    # representative original prose that is no longer in the current manual
    for phrase in (
        "The rules cannot decide anything about a part the shelf knows no facts for, and",
        "Measured 2026-09-30 by `python tools/harvest_parts.py --check`",
        "Wave 1 (039), and the two rule behaviours it measured",
    ):
        assert phrase in text, f"archive lost original history: {phrase}"
        assert phrase not in _read(PARTS), f"historical prose is back in current rules: {phrase}"


def test_doc_and_archive_relative_links_resolve_to_tracked_files():
    tracked = _tracked_files()
    for path in (PARTS, ARCHIVE):
        rel = path.relative_to(REPO).as_posix()
        base = posixpath.dirname(rel)
        for target in _links_after_stripping_code(path):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            part = target.split("#", 1)[0].strip()
            if not part or "\\" in part:
                continue
            assert not re.match(r"^[A-Za-z]:", part), f"absolute path link in {rel}: {target}"
            resolved = posixpath.normpath(posixpath.join(base, part))
            assert not resolved.startswith(".."), f"link escapes repo in {rel}: {target}"
            assert resolved in tracked or any(
                item.startswith(resolved.rstrip("/") + "/") for item in tracked
            ), f"dead relative link in {rel}: {target} -> {resolved}"


def test_no_markdown_links_to_local_artifacts():
    for path in (PARTS, ARCHIVE):
        for target in _links_after_stripping_code(path):
            first = target.split("/", 1)[0]
            assert first not in LOCAL_PREFIXES and not first.startswith(".tmp_"), (
                f"{path.relative_to(REPO).as_posix()} links a gitignored local artifact: {target}"
            )
