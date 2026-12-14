"""P7 native-apply lessons must stay visible in the authoritative documents.

These are documentation claims, not evidence-file dependencies: a fresh clone must be
able to find the rules even though the local `evidence/doorlock-a2-engineered/`
directory is not tracked.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOP_COPIES = (
    ".agents/skills/boardwise/SKILL.md",
    ".kimi-code/skills/boardwise/SKILL.md",
)
DRAW_SOP_COPIES = (
    ".agents/skills/boardwise-draw/SKILL.md",
    ".kimi-code/skills/boardwise-draw/SKILL.md",
)


def _read(relative: str) -> str:
    return (REPO / relative).read_text(encoding="utf-8")


def test_pits_54_to_60_are_present_once_and_keep_the_falsifiable_facts():
    pits = _read("docs/pits.md")
    for number in range(54, 61):
        assert pits.count(f"| {number} |") == 1, f"pit {number} is missing or duplicated"
    for token in (
        "UniqueId",
        "createNetLabel",
        "polyline",
        "负控",
        "the plan places no parts",
        "303 个 warning 组",
        "布局视觉",
        "0 candidates",
        "49→47",
        "reference-replay",
    ):
        assert token in pits, f"the P7 pit table lost {token!r}"


def test_the_general_skill_indexes_the_new_pits_without_breaking_its_line_budget():
    for relative in SOP_COPIES:
        skill = _read(relative)
        assert "| 54 |" in skill, f"{relative} does not route to pits 54-60"
        assert "54–60" in skill
        assert len(skill.splitlines()) <= 336, f"{relative} exceeds the SKILL line budget"


def test_the_draw_skill_has_all_eight_native_reconciliation_rules():
    for relative in DRAW_SOP_COPIES:
        skill = _read(relative)
        for token in (
            "5C. 原生落图后的八条硬纪律",
            "plan.target.pageUuid",
            "UniqueId",
            "createNetLabel",
            "polyline",
            "负控",
            "断点续画",
            "native symbol art",
            "**fail**",
            "0 candidates",
            "49→47",
            "reference-replay",
        ):
            assert token in skill, f"{relative} lost native-apply rule {token!r}"


def test_draw_md_keeps_identity_netlist_resume_and_visual_steps_separate():
    draw = _read("docs/draw.md")
    for token in (
        "Native-apply reconciliation and visual acceptance",
        "plan.target.pageUuid",
        "createNetLabel",
        "UniqueId",
        "wrong-net negative control",
        "zero-part continuation",
        "independent-visual.md",
        "layout visual fail",
        "303 warning groups",
        "Historical boundary",
        "0 candidates",
        "49→47",
        "reference-replay",
    ):
        assert token in draw, f"docs/draw.md lost {token!r}"


def test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing():
    for relative in ("docs/handoff.md", "tasks/draw-line.md"):
        text = _read(relative)
        assert "f22507d3d27273da" in text
        assert "布局视觉 **fail**" in text
        assert "native symbol art 未验收" in text
        assert "docs/pits.md` 54–60" in text
        assert "evidence/doorlock-a2-engineered/native-v2/" in text


def test_october_negative_results_bound_any_future_general_layout_pitch():
    for relative in (
        "docs/pits.md",
        "docs/product-boundary.md",
        "docs/handoff.md",
        "docs/roadmap.md",
        "docs/draw.md",
        "tasks/draw-line.md",
    ):
        text = _read(relative)
        for token in ("2026-12-09", "0 candidates", "49→47", "reference-replay"):
            assert token in text, f"{relative} lost the October negative-result anchor {token!r}"
        assert "泛化" in text or "general layout solver" in text
