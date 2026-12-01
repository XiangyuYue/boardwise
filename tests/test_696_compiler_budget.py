"""696: the standalone compiler consumes the document's flagLeadLimit."""

from __future__ import annotations

from dataclasses import replace as dataclasses_replace

import test_053b_drawcompiler as b053

from boardwise.engines import drawcompiler as dc


def _compile_with_flag_lead(monkeypatch, *, stated: float | None, explicit: float | None = None):
    scene = b053.scenes()[8]
    presentation = scene.presentation
    if stated is not None:
        presentation = dataclasses_replace(presentation, flag_lead_limit=stated)
    budget = scene.budget
    if explicit is not None:
        budget = dataclasses_replace(budget, flag_lead_limit=explicit)
    calls: list[dict] = []
    real_replace = dc.replace

    def spy(value, **changes):
        calls.append(changes)
        return real_replace(value, **changes)

    monkeypatch.setattr(dc, "replace", spy)
    result = dc.compile(scene.circuit, presentation, b053.library(), budget)
    assert result.ok, [failure.detail for failure in result.failures]
    return calls


def test_the_document_flag_lead_limit_reaches_standalone_compile(monkeypatch):
    calls = _compile_with_flag_lead(monkeypatch, stated=120.0)

    assert {"flag_lead_limit": 120.0} in calls


def test_a_tighter_document_flag_lead_limit_is_not_left_at_the_default(monkeypatch):
    calls = _compile_with_flag_lead(monkeypatch, stated=30.0)

    assert {"flag_lead_limit": 30.0} in calls


def test_an_explicit_non_default_budget_wins(monkeypatch):
    calls = _compile_with_flag_lead(monkeypatch, stated=120.0, explicit=90.0)

    assert not [changes for changes in calls if "flag_lead_limit" in changes]


def test_an_unstated_document_adds_no_flag_lead_replacement(monkeypatch):
    calls = _compile_with_flag_lead(monkeypatch, stated=None)

    assert not [changes for changes in calls if "flag_lead_limit" in changes]
