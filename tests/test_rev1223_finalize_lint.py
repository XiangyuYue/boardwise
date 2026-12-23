"""REV-1223: narrow three review-finalize false positives without losing a gate.

The evaluator's message text is not a board verdict.  Three measured false
positives are narrowed here, and each test pair pins the safety direction:

* ``summary-pass-claim``: 「不作/不做 … 审查通过」 is a negated disclosure, while
  「未复核可以投板」 / 「未复核但可以投板」 remain positive claims.
* ``datasheet-claim-forbidden``: a connector **pin index** (``pin 5`` / ``引脚 3``
  / ``第 5 脚``) is not an electrical parameter value; every other number under
  a 「手册要求/规定/显示」 trigger is still forbidden while the channel is open.
* ``crossview-*``: suspected may be disclosed as ``suspected`` / 待核对 / 待核实 /
  未证实 / 未证明 / 未合并 on a cross-view line, and a confirmed word is judged
  only inside its own clause (plus cross-view context in that clause).

All report/summary fixtures are synthetic (工程A / Board1), and the integration
cases reuse the acceptance fixture of ``test_537d_finalize_validation`` so the
clean case is a really filled skeleton, not a hand-written imitation.
"""

from __future__ import annotations

import pytest

from boardwise.engines.reviewfinalize import (
    _check_cross_view,
    _check_datasheet_wording,
    _check_pass_claims,
    validate_review_summary,
)
from test_537d_finalize_validation import _filled, _report


def _codes(issues: list[dict]) -> list[str]:
    return [row["code"] for row in issues]


def _pass_issues(text: str) -> list[dict]:
    issues: list[dict] = []
    _check_pass_claims(text.splitlines(), issues)
    return issues


def _datasheet_issues(text: str) -> list[dict]:
    issues: list[dict] = []
    _check_datasheet_wording(
        {"completion": {"acceptedUnknown": 0}},
        text,
        {"datasheets": "unavailable"},
        issues,
    )
    return issues


_SUSPECTED_REPORT = {
    "pcb_review": {"boards": [{"crossView": {"status": "suspected"}}]}
}


def _crossview_issues(text: str) -> list[dict]:
    issues: list[dict] = []
    _check_cross_view(_SUSPECTED_REPORT, text, issues)
    return issues


# ---------------------------------------------------------------------------
# 1. summary-pass-claim: 「不作/不做 … 的表述/结论」 is still a disclosure
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "不作审查通过",
        "不作审查通过的表述",
        "不做审查通过的结论",
        "本次不作审查通过，也不作审查通过的表述。",
        "本交付不做审查通过的结论，只披露待核项。",
    ],
)
def test_negated_pass_disclosures_are_not_pass_claims(line):
    assert "summary-pass-claim" not in _codes(_pass_issues(line))


@pytest.mark.parametrize(
    "line",
    [
        "可以投板",
        "审查通过",
        "已通过与手册核对",
        "不作说明但可以投板",
        "未复核；可以投板",
        "未复核可以投板",
        "不能写不能审查通过但可以投板",
    ],
)
def test_positive_pass_claims_still_trigger_after_narrowing(line):
    assert "summary-pass-claim" in _codes(_pass_issues(line))


# ---------------------------------------------------------------------------
# 2. manual-number-claim: only an explicit pin-index token is exempt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "手册规定其 pin 5 为电源脚",
        "手册显示 PIN 12 接到 GND",
        "手册要求引脚 3 接地",
        "手册规定脚号 4 为反馈",
        "手册规定第 5 脚为 VIN",
        "手册要求 PINS 7 输出",
    ],
)
def test_pin_index_is_not_an_electrical_value_claim(line):
    assert "datasheet-claim-forbidden" not in _codes(_datasheet_issues(line))


@pytest.mark.parametrize(
    "line",
    [
        "手册规定 60V",
        "手册要求 3.3V",
        "手册显示上限 1.21V",
        "手册规定耐压 60",
        "手册规定其 pin 5 耐压 60V",
        "手册规定第 5 脚耐压 60V",
    ],
)
def test_electrical_value_claims_still_trigger(line):
    assert "datasheet-claim-forbidden" in _codes(_datasheet_issues(line))


def test_negated_manual_number_disclosure_still_survives():
    assert "datasheet-claim-forbidden" not in _codes(
        _datasheet_issues("不能写成手册规定 60V")
    )


def test_disagreement_with_manual_still_survives():
    assert "datasheet-claim-forbidden" not in _codes(
        _datasheet_issues("与手册不一致，待手册补齐后再下结论")
    )


# ---------------------------------------------------------------------------
# 3. cross-view suspected: disclosure vocabulary and clause-local confirmation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "跨视图差异未证实",
        "crossView status=suspected",
        "CrossView SUSPECTED",
        "跨视图待核对",
        "crossView 待核实",
        "错版未证明",
        "错版未合并",
        "跨视图差异，尚未证实",
    ],
)
def test_suspected_may_be_disclosed_without_the_literal_word(line):
    issues = _crossview_issues(line)
    assert "crossview-suspected-undisclosed" not in _codes(issues), issues


@pytest.mark.parametrize(
    "text",
    [
        "",
        "跨视图通过，一致",
        "跨视图已核对完成，无差异",
        "PCB 待核对",
        "crossView 一致，未提风险",
    ],
)
def test_no_suspected_disclosure_still_reports(text):
    assert "crossview-suspected-undisclosed" in _codes(_crossview_issues(text))


@pytest.mark.parametrize(
    "line",
    [
        "跨视图错版已确认",
        "PCB 与原理图差异已实锤",
        "crossView 不一致已证实",
        "未完成逐脚核对但 crossView 已确认",
        "PCB 错版已确认但未复核",
    ],
)
def test_crossview_confirmed_claims_still_trigger(line):
    assert "crossview-confirmed-claim" in _codes(_crossview_issues(line))


@pytest.mark.parametrize(
    "line",
    [
        "器件封装脚位已确认，跨视图差异仍属疑似待核",
        "器件封装脚位已确认，crossView 待核对",
        "器件封装脚位已确认，跨视图差异未证实",
        "电源芯片已确认，错版待核实",
    ],
)
def test_confirmed_word_in_another_clause_is_not_a_crossview_claim(line):
    issues = _crossview_issues(line)
    assert "crossview-confirmed-claim" not in _codes(issues), issues
    assert "crossview-suspected-undisclosed" not in _codes(issues), issues


# ---------------------------------------------------------------------------
# 4. integration through the public validator (the real filled skeleton)
# ---------------------------------------------------------------------------


def test_validate_accepts_negated_pass_and_pin_index():
    report = _report()
    summary = _filled(report) + "\n不作审查通过的表述；手册规定其 pin 5 为电源脚。\n"
    issues = validate_review_summary(report, summary)
    assert "summary-pass-claim" not in _codes(issues), issues
    assert "datasheet-claim-forbidden" not in _codes(issues), issues


def test_validate_still_rejects_manual_value_behind_a_pin_index():
    report = _report()
    summary = _filled(report) + "\n手册规定其 pin 5 耐压 60V。\n"
    issues = validate_review_summary(report, summary)
    assert "datasheet-claim-forbidden" in _codes(issues), issues


def test_validate_accepts_clause_local_confirmed_word():
    report = _report(suspected=True)
    summary = _filled(report) + "\n器件封装脚位已确认，跨视图差异仍属疑似待核。\n"
    issues = validate_review_summary(report, summary)
    assert "crossview-confirmed-claim" not in _codes(issues), issues
    assert "crossview-suspected-undisclosed" not in _codes(issues), issues


def test_validate_accepts_unconfirmed_disclosure_without_literal_suspected():
    report = _report(suspected=True)
    summary = _filled(report)
    summary = summary.replace("疑似", "").replace("status=suspected", "status=checked")
    summary += "\n跨视图差异未证实，待手册补齐后复核。\n"
    assert "疑似" not in summary and "suspected" not in summary
    issues = validate_review_summary(report, summary)
    assert "crossview-suspected-undisclosed" not in _codes(issues), issues
    assert "crossview-confirmed-claim" not in _codes(issues), issues
