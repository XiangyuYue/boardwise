"""701A: `parts hunt --apply-attempts` — one row per part that was really tried.

The property under test is not "a sentence appeared in the report". It is the
difference between *"nobody has looked"* and *"somebody looked and the part is
not published"*, which is the only thing that lets a review ask for a datasheet
work order honestly. So every test here is stated as a counterfactual where it
can be: not "the attempt was accepted" but "no facts, no shelf entry, no audit
line"; not "the row was refused" but "the row is byte-for-byte the row it was".

No test touches a network. There is no network to touch: a declaration makes no
call, and the one test that runs the download seam patches it with a recorder.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.model import Component, DesignModel
from boardwise.engines import hunt

#: A page dump the narrow extractor gets nothing out of — the `no-facts` state a
#: `read` attempt is allowed on.
EMPTY_MARKED = """<<<page 1>>>
This page carries nothing the narrow extractor recognises.
"""

REASON = "厂商站点没有公开 PDF，代理只回了一份选型表"
EVIDENCE = ['"ACME1" datasheet pdf', "acme.example.com/products/acme1（无 PDF 链接）"]


def component(*, lcsc: str = "", mpn: str = "") -> Component:
    return Component(uid="u", designator="U1", lcsc_part=lcsc, mpn=mpn)


def one_part(**kwargs) -> DesignModel:
    return DesignModel(components={"U1": component(**kwargs)})


def two_boards_same_designator() -> DesignModel:
    """控制板/驱动板, both with a `U1` — two different parts (555's shape)."""
    from boardwise.core.model import BoardModel, BoardRef, ProjectModel

    return ProjectModel(
        boards=[
            BoardModel(
                board=BoardRef(uuid="b-control", title="控制板"),
                components={
                    "U1": Component(
                        uid="c1", designator="U1", lcsc_part="C1111111", mpn="CTRL-MCU"
                    )
                },
            ),
            BoardModel(
                board=BoardRef(uuid="b-driver", title="驱动板"),
                components={
                    "U1": Component(
                        uid="d1", designator="U1", lcsc_part="C2222222", mpn="DRV-GATE"
                    )
                },
            ),
        ]
    )


def write_json(path, body) -> str:
    path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    return str(path)


def run(
    tmp_path,
    monkeypatch,
    model,
    *extra,
    download=None,
    pdf_text=None,
    file_arg="default",
    live=None,
):
    """One `parts hunt` run over a model this test built. No network, ever.

    ``live`` is ``(tier, project)`` for a `--live` run: the ladder itself
    (`_load_model_online`) is a seam like the two fetch seams, so a live test
    states which window it read instead of reading one.
    """
    monkeypatch.setattr(cli, "_load_model", lambda *a, **k: (model, None))
    if live is not None:
        tier, project = live
        monkeypatch.setattr(
            cli,
            "_load_model_online",
            lambda args, notes=None, attempts=None: (
                model,
                None,
                tier,
                {"project": project, "file": None},
                None,
            ),
        )
        source_args = ["--live"]
    else:
        source_args = [
            "--file",
            str(tmp_path / "b.epro2") if file_arg == "default" else str(file_arg),
        ]
    monkeypatch.setattr(
        cli,
        "_fetch_url",
        download
        or (lambda url: (_ for _ in ()).throw(
            AssertionError(f"a declaration must not dial out: {url}")
        )),
    )
    # The detail API is a seam too: a C-number row would otherwise reach the real
    # endpoint. `result: null` is the measured "the catalog does not know this
    # number" answer, which is `service-unknown` — a state a `search` attempt is
    # allowed on, so the two-board tests judge identity and not applicability.
    monkeypatch.setattr(
        cli,
        "urllib_product_fetcher",
        lambda product_code: {"code": 200, "result": None},
        raising=False,
    )
    if pdf_text is not None:
        monkeypatch.setattr(cli, "_pdf_text", pdf_text)
    return cli.main(
        ["parts", "hunt", *source_args, "--out", str(tmp_path / "out"), *extra]
    )


def report(tmp_path) -> dict:
    return json.loads(
        (tmp_path / "out" / "hunt-report.json").read_text(encoding="utf-8")
    )


def plan(tmp_path) -> dict:
    return json.loads((tmp_path / "out" / "hunt-plan.json").read_text(encoding="utf-8"))


def row_for(body: dict, designator: str, *, identity: dict | None = None) -> dict:
    moves = [
        part
        for part in body["parts"]
        if part["designator"] == designator
        and (identity is None or part["identity"] == identity)
    ]
    assert len(moves) == 1, f"expected one row for {designator}, got {len(moves)}"
    return moves[0]


# --------------------------------------------------------------------------
# §1 the two legal stages
# --------------------------------------------------------------------------


def test_a_search_attempt_lands_as_search_unresolved_and_nothing_else(tmp_path, monkeypatch):
    """`search` on a `needs-search` row: the outcome moves, the effort is kept.

    Everything else the row could have carried is asserted empty on purpose — a
    declaration that landed facts would be a claim that never saw 521's gate, and
    one that wrote an audit line would claim a call that never happened.
    """
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "mpn": "ACME1",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--apply-attempts", attempts)
    assert code == 0
    body = report(tmp_path)
    row = row_for(body, "U1")
    assert row["outcome"] == hunt.SEARCH_UNRESOLVED
    assert row["attempt"] == {
        "stage": "search",
        "reason": REASON,
        "evidence": EVIDENCE,
        "trust": hunt.ATTEMPT_TRUST,
    }
    assert row["attempt"]["trust"] == "agent-declared"
    assert row["facts"] == {}
    assert "quotes" not in row and "refusals" not in row
    assert body["counts"][hunt.SEARCH_UNRESOLVED] == 1
    assert body["counts"][hunt.NEEDS_SEARCH] == 0
    assert body["outbound"] == 0
    assert (tmp_path / "out" / "hunt-audit.jsonl").read_text(encoding="utf-8") == ""
    # The work order must not ask for a search that already happened.
    assert plan(tmp_path)["parts"] == []
    assert any("search-unresolved" in note for note in plan(tmp_path).get("notes", []) + body["notes"])


def test_a_read_attempt_on_a_cached_document_lands_as_read_unresolved(tmp_path, monkeypatch):
    """`read` on a `no-facts` row whose page dump is already on disk."""
    cache = hunt.Cache(tmp_path / "cache")
    identity = {"lcsc": "", "mpn": "ACME2"}
    pdf_path = cache.path_for(identity)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(b"%PDF-1.4 primed by an earlier run")
    cache.write_pages(identity, EMPTY_MARKED)

    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "read",
                "reason": "全文读过，没有可用的供电/引脚表",
                "evidence": [f"{pdf_path.name} 第 1 页", "ACME2.txt 全文 1 页"],
            }
        ],
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME2"),
        "--apply-attempts",
        attempts,
        "--cache",
        str(cache.root),
    )
    assert code == 0
    body = report(tmp_path)
    row = row_for(body, "U1")
    assert row["outcome"] == hunt.READ_UNRESOLVED
    assert row["attempt"]["stage"] == "read"
    assert row["attempt"]["trust"] == "agent-declared"
    assert row["pdf"]["file"] == str(pdf_path), "where the reading happened is preserved"
    assert row["facts"] == {}
    assert body["outbound"] == 0


# --------------------------------------------------------------------------
# §2 identity: a designator is not a part (555's rule, reused as-is)
# --------------------------------------------------------------------------


def test_a_designator_only_locator_never_picks_the_first_of_two_parts(tmp_path, monkeypatch):
    """Two boards place `U1`; a designator-only declaration is refused by name."""
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(
        tmp_path, monkeypatch, two_boards_same_designator(), "--apply-attempts", attempts
    )
    assert code == 0
    body = report(tmp_path)
    # Neither of the two real parts was overwritten: not the first, not any.
    for identity in ({"lcsc": "C1111111", "mpn": "CTRL-MCU"}, {"lcsc": "C2222222", "mpn": "DRV-GATE"}):
        row = row_for(body, "U1", identity=identity)
        assert row["outcome"] == hunt.SERVICE_UNKNOWN
        assert "attempt" not in row
    # The declaration itself is not silently dropped: it lands as a question.
    questions = [part for part in body["parts"] if part["outcome"] == hunt.UNKNOWN_DESIGNATOR]
    assert len(questions) == 1
    assert "不拿第一颗顶替" in " ".join(questions[0]["notes"])
    assert body["counts"][hunt.SEARCH_UNRESOLVED] == 0


def test_a_second_board_identity_is_matched_exactly_not_by_name(tmp_path, monkeypatch):
    """`lcsc` says which `U1` — the other board's part keeps its own outcome."""
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "lcsc": "C2222222",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(
        tmp_path, monkeypatch, two_boards_same_designator(), "--apply-attempts", attempts
    )
    assert code == 0
    body = report(tmp_path)
    driver = row_for(body, "U1", identity={"lcsc": "C2222222", "mpn": "DRV-GATE"})
    control = row_for(body, "U1", identity={"lcsc": "C1111111", "mpn": "CTRL-MCU"})
    assert driver["outcome"] == hunt.SEARCH_UNRESOLVED
    assert control["outcome"] == hunt.SERVICE_UNKNOWN
    assert "attempt" not in control


# --------------------------------------------------------------------------
# §3 the file is closed, and a bad file writes no report at all
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "record, wanted",
    [
        (
            {"designator": "U1", "stage": "search", "reason": REASON,
             "evidences": EVIDENCE},
            "不认识的键",
        ),
        (
            {"designator": "U1", "stage": "search", "reason": "   ",
             "evidence": EVIDENCE},
            "reason",
        ),
        (
            {"designator": "U1", "stage": "search", "reason": REASON, "evidence": []},
            "evidence",
        ),
        (
            {"designator": "U1", "stage": "search", "reason": REASON,
             "evidence": ["", "x"]},
            "evidence[0]",
        ),
        (
            {"designator": "U1", "stage": "look", "reason": REASON,
             "evidence": EVIDENCE},
            "stage",
        ),
        (
            {"designator": "U1", "stage": "search", "reason": REASON,
             "evidence": "one query"},
            "evidence",
        ),
        (
            {"stage": "search", "reason": REASON, "evidence": EVIDENCE},
            "designator/lcsc/mpn",
        ),
    ],
)
def test_a_malformed_attempt_file_is_exit_2_and_writes_no_report(
    tmp_path, monkeypatch, capsys, record, wanted
):
    attempts = write_json(tmp_path / "attempts.json", [record])
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--apply-attempts", attempts)
    assert code == 2
    assert wanted in capsys.readouterr().err
    assert not (tmp_path / "out" / "hunt-report.json").exists()
    assert not (tmp_path / "out" / "hunt-plan.json").exists()


# --------------------------------------------------------------------------
# §4 a declaration may not overwrite an outcome it does not describe
# --------------------------------------------------------------------------


def test_a_search_attempt_does_not_overwrite_deferred_online(tmp_path, monkeypatch):
    """`deferred-online` means "the tool could fetch it"; a search story is wrong."""
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(lcsc="C2977777", mpn="ACME1"),
        "--offline",
        "--apply-attempts",
        attempts,
    )
    assert code == 0
    body = report(tmp_path)
    row = row_for(body, "U1")
    assert row["outcome"] == hunt.DEFERRED_ONLINE
    assert "attempt" not in row
    assert any(f"{hunt.NOT_APPLICABLE}:" in note for note in row["notes"])


def test_a_read_attempt_does_not_overwrite_needs_search(tmp_path, monkeypatch):
    """There is no document to have read; the row must not claim one."""
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "read",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--apply-attempts", attempts)
    assert code == 0
    row = row_for(report(tmp_path), "U1")
    assert row["outcome"] == hunt.NEEDS_SEARCH
    assert "attempt" not in row
    assert any(f"{hunt.NOT_APPLICABLE}:" in note for note in row["notes"])


#: The page set the narrow extractor **can** turn into facts (520's fixture shape):
#: a `--apply` URL that lands here makes the row `extracted`, the state an attempt
#: may not touch.
FACTFUL_MARKED = """<<<page 1>>>
Table 5-1 Pin Functions
VCC 3 Supply 3.3V supply voltage
<<<page 4>>>
8.3 Recommended Operating Conditions
Supply voltage, VCC 3 3.6 V
"""


def test_an_attempt_does_not_override_an_answer_landed_in_the_same_run(
    tmp_path, monkeypatch
):
    """Answers are applied first (`--apply`), so the attempt is the late one."""
    answers = write_json(
        tmp_path / "answers.json",
        [{"designator": "U1", "url": "https://example.invalid/acme1.pdf"}],
    )
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )

    def download(url: str):
        return hunt.Download(
            ok=True, payload=b"%PDF-1.4 acme1", content_type="application/pdf", status=200
        )

    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--apply",
        answers,
        "--apply-attempts",
        attempts,
        "--no-cache",
        download=download,
        pdf_text=lambda path: (FACTFUL_MARKED, "stub"),
    )
    assert code == 0
    body = report(tmp_path)
    row = row_for(body, "U1")
    assert row["outcome"] == hunt.EXTRACTED, "the document that landed still owns the row"
    assert row["facts"]["supply_pins"], "the facts the same run extracted are still there"
    assert "attempt" not in row
    assert any(f"{hunt.ANSWER_CONFLICT}:" in note for note in row["notes"])


def test_a_second_attempt_on_one_part_is_refused_not_merged(tmp_path, monkeypatch):
    """Two declarations for one part: the first is the record, the second is told."""
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "search",
                "reason": "第一次：只查了厂商站",
                "evidence": ["vendor.example"],
            },
            {
                "designator": "U1",
                "stage": "search",
                "reason": "第二次：也查了代理站",
                "evidence": ["distributor.example"],
            },
        ],
    )
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--apply-attempts", attempts)
    assert code == 0
    row = row_for(report(tmp_path), "U1")
    assert row["attempt"]["reason"] == "第一次：只查了厂商站"
    assert row["attempt"]["evidence"] == ["vendor.example"]
    assert any(f"{hunt.DUPLICATE_ATTEMPT}:" in note for note in row["notes"])


def test_a_read_attempt_without_a_cached_document_is_refused(tmp_path, monkeypatch):
    """`read` is a claim about a document; a failed extraction left none to read.

    The row is a real `parse-failed`: the PDF was downloaded (so the part is out
    of `needs-search`) but the text extraction raised, so no page dump or `.txt`
    exists. "I read it and got nothing" is then a sentence about nothing.
    """
    answers = write_json(
        tmp_path / "answers.json",
        [{"designator": "U1", "url": "https://example.invalid/acme9.pdf"}],
    )
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "read",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )

    def download(url: str):
        return hunt.Download(
            ok=True, payload=b"%PDF-1.4 broken", content_type="application/pdf", status=200
        )

    def unreadable(path):
        raise ValueError("no text layer")

    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME9"),
        "--apply",
        answers,
        "--apply-attempts",
        attempts,
        "--cache",
        str(tmp_path / "empty-cache"),
        download=download,
        pdf_text=unreadable,
    )
    assert code == 0
    row = row_for(report(tmp_path), "U1")
    assert row["outcome"] == hunt.PARSE_FAILED
    assert "attempt" not in row
    assert any(f"{hunt.NO_DOCUMENT}:" in note for note in row["notes"])


# --------------------------------------------------------------------------
# §5 a declaration is effort evidence, not a landing
# --------------------------------------------------------------------------


def test_an_attempt_writes_no_facts_no_sidecar_and_no_shelf(tmp_path, monkeypatch):
    """`--shelf` is in the command line and the declaration still lands nowhere."""
    shelf = tmp_path / "parts.json"
    attempts = write_json(
        tmp_path / "attempts.json",
        [
            {
                "designator": "U1",
                "stage": "search",
                "reason": REASON,
                "evidence": EVIDENCE,
            }
        ],
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--apply-attempts",
        attempts,
        "--shelf",
        str(shelf),
        "--no-cache",
    )
    assert code == 0
    row = row_for(report(tmp_path), "U1")
    assert row["outcome"] == hunt.SEARCH_UNRESOLVED
    assert row["facts"] == {}
    # No candidate sidecar: the artefact a curator hands to `parts add --facts`.
    candidates = tmp_path / "out" / "candidates"
    assert not candidates.exists() or not list(candidates.glob("*.candidate.json"))
    # And the shelf carries no trace of the declaration.
    if shelf.is_file():
        text = shelf.read_text(encoding="utf-8")
        assert "attempt" not in text
        assert "agent-declared" not in text


def test_an_old_row_shape_is_unchanged_when_no_attempt_is_applied(tmp_path, monkeypatch):
    """The 520/555 row keeps exactly its keys: `attempt` appears only when earned."""
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--no-cache")
    assert code == 0
    body = report(tmp_path)
    row = row_for(body, "U1")
    assert set(row) == {
        "designator",
        "channel",
        "identity",
        "outcome",
        "url",
        "notes",
        "pdf",
        "facts",
    }
    assert row["outcome"] == hunt.NEEDS_SEARCH
    assert body["counts"][hunt.SEARCH_UNRESOLVED] == 0
    assert body["counts"][hunt.READ_UNRESOLVED] == 0

# --------------------------------------------------------------------------
# §6 the report the hunt was bound to (`board.fromReport`, 701 hard gate)
# --------------------------------------------------------------------------
#
# A downstream gate has to refuse "the hunt ran, but against last week's report"
# and "the hunt ran with --limit 1". Neither is visible from a part count, so the
# hunt records **which** report and **what** it asked for, verbatim, and only
# when `--from-report` was actually given.


def needs_row(**fields):
    return dict(fields)


def checkup_report(tmp_path, needs):
    report_dir = tmp_path / "checkup"
    report_dir.mkdir(parents=True, exist_ok=True)
    return write_json(report_dir / "report.json", {"needs_datasheet": needs})


def board_of(body: dict) -> dict:
    return body["board"]


def test_a_from_report_hunt_records_the_report_it_was_bound_to(tmp_path, monkeypatch):
    """Absolute path + the rows as written, including the `part` spelling."""
    needs = [
        needs_row(designator="U1", part="U1", reason="no datasheet"),
        needs_row(part="U2", reason="mpn only"),
        # A duplicate row stays in the record: dedupe is a decision about who
        # gets addressed, not about what the report said.
        needs_row(designator="U1", part="U1", reason="duplicate row"),
    ]
    source = checkup_report(tmp_path, needs)
    code = run(
        tmp_path,
        monkeypatch,
        DesignModel(
            components={
                "U1": component(mpn="ACME1"),
                "U2": component(mpn="ACME2"),
            }
        ),
        "--from-report",
        source,
        "--no-cache",
    )
    assert code == 0
    body = report(tmp_path)
    binding = board_of(body)["fromReport"]
    assert binding["path"] == str(tmp_path.resolve() / "checkup" / "report.json")
    assert Path(binding["path"]).is_absolute()
    # Field by field against the file on disk: this is the comparison a later
    # finalize performs, so a normalised or filtered copy would pass here and
    # fail there.
    assert binding["needsDatasheet"] == json.loads(
        Path(source).read_text(encoding="utf-8")
    )["needs_datasheet"]
    assert [row.get("part") or row.get("designator") for row in binding["needsDatasheet"]] == [
        "U1",
        "U2",
        "U1",
    ]
    assert len(body["parts"]) == 2, "two parts addressed, not three"


def test_an_empty_worklist_still_records_what_it_was_bound_to(tmp_path, monkeypatch):
    """Zero parts is not "no binding": the empty list is the record."""
    source = checkup_report(tmp_path, [])
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
    )
    assert code == 0
    body = report(tmp_path)
    assert body["parts"] == []
    assert board_of(body)["fromReport"]["needsDatasheet"] == []
    assert board_of(body)["fromReport"]["path"].endswith("report.json")


def test_a_limit_truncated_hunt_records_the_whole_worklist(tmp_path, monkeypatch):
    """`--limit` is what makes "one part addressed" look like coverage."""
    needs = [needs_row(designator="U1"), needs_row(designator="U2")]
    source = checkup_report(tmp_path, needs)
    code = run(
        tmp_path,
        monkeypatch,
        DesignModel(
            components={
                "U1": component(mpn="ACME1"),
                "U2": component(mpn="ACME2"),
            }
        ),
        "--from-report",
        source,
        "--limit",
        "1",
        "--no-cache",
    )
    assert code == 0
    body = report(tmp_path)
    assert len(body["parts"]) == 1
    binding = board_of(body)["fromReport"]
    assert binding["needsDatasheet"] == needs, "the worklist, not the truncated run"
    assert len(binding["needsDatasheet"]) == 2


def test_a_hunt_without_from_report_records_no_binding(tmp_path, monkeypatch):
    """A whole-board hunt has no worklist; an empty object would fake one."""
    code = run(tmp_path, monkeypatch, one_part(mpn="ACME1"), "--no-cache")
    assert code == 0
    assert "fromReport" not in board_of(report(tmp_path))


def test_the_old_worklist_helper_keeps_its_shape(tmp_path):
    """555's published helper still answers `(designators, problem)`."""
    needs = [needs_row(designator="U1"), needs_row(part="U2"), needs_row(part="U1")]
    source = checkup_report(tmp_path, needs)
    wanted, problem = cli._hunt_report_designators(source)
    assert problem == ""
    assert wanted == ["U1", "U2"], "report order, duplicates collapsed"

# --------------------------------------------------------------------------
# §7 the report must be about *this* board (`fromReport.sourceMatched`, F2)
# --------------------------------------------------------------------------
#
# A checkup report names the board it judged. Two exports of one project can hold
# the same designators, so a hunt over the other export produced a report that
# read like work done on this one. These tests pin the three answers: same source
# → `sourceMatched: true`; different source → exit 2, no report, no outbound
# call; no source at all (a minimal old report) → runnable, but **no** claim.


def report_with_source(tmp_path, needs, source):
    report_dir = tmp_path / "checkup"
    report_dir.mkdir(parents=True, exist_ok=True)
    return write_json(
        report_dir / "report.json", {"needs_datasheet": needs, "source": source}
    )


def test_an_offline_hunt_matches_the_report_file_by_resolved_path(tmp_path, monkeypatch):
    """A relative `--file` and the absolute path the report recorded are one file."""
    board = tmp_path / "board.epro2"
    source = report_with_source(
        tmp_path,
        [needs_row(designator="U1")],
        {"tier": "file", "file": str(board)},
    )
    monkeypatch.chdir(tmp_path)
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
        file_arg="board.epro2",
    )
    assert code == 0
    binding = board_of(report(tmp_path))["fromReport"]
    assert binding["sourceMatched"] is True
    assert binding["needsDatasheet"] == [{"designator": "U1"}]


def test_an_offline_hunt_refuses_a_report_about_another_file(tmp_path, monkeypatch):
    """Same designators, another export: refused before any directory or call."""
    board = tmp_path / "board.epro2"
    source = report_with_source(
        tmp_path,
        [needs_row(designator="U1")],
        {"tier": "file", "file": str(tmp_path / "another" / "board.epro2")},
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
        file_arg=board,
    )
    assert code == 2
    assert not (tmp_path / "out" / "hunt-report.json").exists()
    assert not (tmp_path / "out" / "hunt-plan.json").exists()
    assert not (tmp_path / "out" / "hunt-audit.jsonl").exists(), "no outbound call at all"


def test_a_live_hunt_matches_the_report_project_uuid(tmp_path, monkeypatch):
    """Same uuid, same tier: the binding is provable, so it is claimed."""
    project = {"projectUuid": "u-1", "friendlyName": "控制板", "name": "ctrl"}
    source = report_with_source(
        tmp_path,
        [needs_row(designator="U1")],
        {"tier": "project-file", "project": project},
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
        live=("project-file", project),
    )
    assert code == 0
    binding = board_of(report(tmp_path))["fromReport"]
    assert binding["sourceMatched"] is True


def test_a_live_hunt_refuses_a_report_from_another_project(tmp_path, monkeypatch):
    """A different `projectUuid` is a different board, whatever the designators say."""
    source = report_with_source(
        tmp_path,
        [needs_row(designator="U1")],
        {"tier": "project-file", "project": {"projectUuid": "u-other", "friendlyName": "驱动板"}},
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
        live=("project-file", {"projectUuid": "u-1", "friendlyName": "控制板"}),
    )
    assert code == 2
    assert not (tmp_path / "out" / "hunt-report.json").exists()
    assert not (tmp_path / "out" / "hunt-audit.jsonl").exists()


def test_a_live_hunt_refuses_a_report_from_another_tier(tmp_path, monkeypatch):
    """`per-page` and `project-file` are two reads of the board, not one identity."""
    project = {"projectUuid": "u-1", "friendlyName": "控制板"}
    source = report_with_source(
        tmp_path,
        [needs_row(designator="U1")],
        {"tier": "per-page", "project": project},
    )
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
        live=("project-file", project),
    )
    assert code == 2
    assert not (tmp_path / "out" / "hunt-report.json").exists()


def test_a_report_without_a_source_still_runs_but_claims_no_match(
    tmp_path, monkeypatch
):
    """A minimal old report stays runnable; the absence of proof stays visible."""
    source = checkup_report(tmp_path, [needs_row(designator="U1")])
    code = run(
        tmp_path,
        monkeypatch,
        one_part(mpn="ACME1"),
        "--from-report",
        source,
        "--no-cache",
    )
    assert code == 0
    binding = board_of(report(tmp_path))["fromReport"]
    assert binding["needsDatasheet"] == [{"designator": "U1"}]
    assert "sourceMatched" not in binding
