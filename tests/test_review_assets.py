"""Keep the review asset index tied to its implementation and owner contract."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_review_asset_index_links_and_implementation_anchors_exist() -> None:
    document = ROOT / "docs" / "review-assets.md"
    text = document.read_text(encoding="utf-8")
    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
    assert len(links) >= 20
    for target in links:
        if target.startswith(("https://", "http://", "#")):
            continue
        path = target.split("#", 1)[0]
        assert (document.parent / path).resolve().is_file(), target

    anchors = (
        ("src/boardwise/engines/powerroles.py", "def discover_power("),
        ("src/boardwise/engines/powerfacts.py", "def collect("),
        ("src/boardwise/engines/powerreview.py", "def _board("),
        ("src/boardwise/engines/powerreview.py", "def power_review("),
        ("src/boardwise/engines/powerbudget.py", "def analyze_region("),
        ("src/boardwise/engines/powerconversion.py", "def analyze("),
        ("src/boardwise/engines/powerevents.py", "def analyze("),
        ("src/boardwise/engines/powersources.py", "def build_group("),
        ("src/boardwise/engines/powermodules.py", "def inspect("),
        ("src/boardwise/engines/powerpcb.py", "def inspect_paths("),
        ("src/boardwise/core/pcbpower.py", "def analyze_power_loop("),
        ("src/boardwise/core/pcbreturn.py", "def query_return("),
        ("src/boardwise/engines/review.py", "def render_json("),
        ("src/boardwise/engines/checkup.py", "def _render_report_markdown("),
        ("src/boardwise/engines/grammar/power_entry.py", "class PowerEntryGrammar"),
        ("src/boardwise/engines/reviewfront.py", "def front_page("),
    )
    for relative, marker in anchors:
        assert marker in (ROOT / relative).read_text(encoding="utf-8"), relative

    manifest = json.loads(
        (ROOT / "contracts" / "module-owners.json").read_text(encoding="utf-8")
    )["modules"]
    expected = {
        "core/pcbpower.py": "review",
        "core/pcbreturn.py": "review",
        "core/power_domains.py": "shared",
        "engines/powerroles.py": "review",
        "engines/powerreview.py": "review",
        "engines/reviewfront.py": "review",
        "engines/grammar/power_entry.py": "draw",
    }
    assert {path: manifest[path] for path in expected} == expected
    assert "**M4–M9 的 L4 未通过**" in text
