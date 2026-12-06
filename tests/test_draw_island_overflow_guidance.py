from boardwise.engines import drawcompiler, islandlayout
from test_530g_title_block_keepout import _flyback


def _failure(box):
    circuit, presentation, profiles = _flyback()
    result = drawcompiler.compile(
        circuit, presentation, profiles, drawcompiler.CompileBudget(page_box=box),
    )
    assert not result.ok and not result.candidates
    assert len(result.rejected) == 1
    return result.failures[0]


def test_vertical_overflow_names_the_furthest_island_and_amount():
    failure = _failure((0, 0, 1170, 500))
    assert "top by 70.5 units (island 'feedback')" in failure.detail
    assert "island 'primary'" not in failure.detail
    assert "right by" not in failure.detail
    assert "packing floor at y=190" in failure.detail


def test_translated_sheet_reports_each_crossed_edge():
    failure = _failure((200, 100, 800, 600))
    assert "left by 179.465 units (island 'primary')" in failure.detail
    assert "right by 223.187 units (island 'secondary')" in failure.detail
    assert "top by 70.5 units (island 'feedback')" in failure.detail
    assert "bottom by" not in failure.detail
    assert "island 'bridge'" not in failure.detail


def test_action_directs_the_agent_to_fix_the_same_sheet():
    failure = _failure((0, 0, 1170, 500))
    assert "same sheet" in failure.action and "local layout" in failure.action
    assert "widen budget.page_box" not in failure.action
    assert "declare fewer islands" not in failure.action
    assert "the sheet or the island split is what has to change" not in failure.detail


def test_tied_extents_identify_both_islands(monkeypatch):
    pack = islandlayout.island_page

    def share_top_edge(*args, **kwargs):
        page = pack(*args, **kwargs)
        # Move the control block up one unit, level with feedback at 570.5.
        page.blocks = [b.translated(0, 1) if b.island_id == "control" else b for b in page.blocks]
        return page

    monkeypatch.setattr(islandlayout, "island_page", share_top_edge)
    failure = _failure((0, 0, 1170, 500))
    assert "top by 70.5 units (islands 'feedback', 'control')" in failure.detail
