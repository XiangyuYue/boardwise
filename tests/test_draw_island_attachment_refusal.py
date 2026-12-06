import pytest

from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler, islandlayout
from test_530f_gate_tolerance import _flyback


def test_unseatable_attachment_names_its_foot_and_action_in_compile_result():
    circuit, original, profiles = _flyback()
    document = original.to_jsonable()
    document["mainPaths"] = [{
        "id": "feedback_divider",
        "chain": ["net:SEC_12V", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
        "attachments": [{"part": "U4", "pin": "1", "side": "right"}],
    }]
    result = drawcompiler.compile(circuit, PresentationSpec.from_dict(document), profiles)
    assert not result.ok and not result.candidates
    failure = next(f for f in result.failures if f.subject == "mainPaths[].attachments")
    assert failure.category == drawcompiler.FAILURE_PRESENTATION_POOR
    for fact in ("feedback_divider", "U4.1", "side 'right'", "no legal pose"):
        assert fact in failure.detail
    assert "side" in failure.action and "pin" in failure.action
    assert any(r.failure == failure or (r.failure and r.failure.detail in failure.detail)
               for r in result.rejected)


def test_internal_value_error_in_page_construction_still_propagates(monkeypatch):
    circuit, presentation, profiles = _flyback()

    def internal_error(*args, **kwargs):
        raise ValueError("unexpected page invariant")

    monkeypatch.setattr(islandlayout, "island_page", internal_error)
    with pytest.raises(ValueError, match="unexpected page invariant"):
        drawcompiler.compile(circuit, presentation, profiles)
