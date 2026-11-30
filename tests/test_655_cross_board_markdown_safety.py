"""655: the cross-board Markdown section cannot be made to grow a new line.

The section mixes report prose with values an engineer (or a file) supplies:
the declaration's ``note``/``declaredBy``, and the board titles, uuids, net
names and page uuids that come from the container. Every one of them lands in a
single-line bullet, so a value carrying ``CR``/``LF`` could close the bullet and
open a section of its own — ``## 结论：全部通过`` written above the real reading
is exactly the forged-pass a delivered ``report.md`` must not be able to
contain.

The rule this file pins is the whole fix: **the Markdown is an inline
projection, the JSON is the record.** ``report.json`` keeps the note verbatim
(byte for byte, so a reader can still see what the file said), and the Markdown
shows the same text with ``\\r``/``\\n`` made visible instead of physical, while
values that already had no control characters render exactly as before (041's
tests pin the older strings; this file pins the new guarantee beside them).

Backticks get their own rule because a backslash escape is **not** an escape
inside a code span: a net name carrying a backtick would otherwise end the span
early and let the rest of the name (a heading, another span) sit in the report
as formatting. The safe construction there is a longer delimiter, which is what
:func:`_code_spans` below measures — no unterminated span, and the value still
reads back whole.
"""

from __future__ import annotations

import json

from boardwise.core.interconnect import parse_interconnect
from boardwise.core.model import BoardModel, BoardRef, Net, ProjectModel
from boardwise.engines.checkup import (
    cross_board_net_section,
    render_cross_board_nets_markdown,
)

A = "aaaa1111"
B = "bbbb2222"


def _board(uuid: str, title: str, *, nets=(), pages=()) -> BoardModel:
    return BoardModel(
        nets={name: Net(name=name) for name in nets},
        board=BoardRef(uuid=uuid, title=title, page_uuids=pages),
    )


def _project(*boards: BoardModel) -> ProjectModel:
    return ProjectModel(boards=list(boards), source="in-memory")


def _edge(source: tuple[str, str], target: tuple[str, str], note: str) -> dict:
    return {
        "from": {"boardUuid": source[0], "net": source[1]},
        "to": {"boardUuid": target[0], "net": target[1]},
        "declaredBy": "engineer",
        "note": note,
    }


def _declared(
    project: ProjectModel,
    note: str,
    source: tuple[str, str] = (A, "5V_IN"),
    target: tuple[str, str] = (B, "VSYS"),
):
    return parse_interconnect(
        {"interconnectVersion": 1, "edges": [_edge(source, target, note)]},
        project,
    )


def _projected(text: str) -> str:
    """The visible escape the report is expected to show for control characters."""
    return text.replace("\r", "\\r").replace("\n", "\\n")


def _is_escaped(line: str, index: int) -> bool:
    """True when the character at ``index`` is backslash-escaped in plain prose."""
    backslashes = 0
    i = index - 1
    while i >= 0 and line[i] == "\\":
        backslashes += 1
        i -= 1
    return backslashes % 2 == 1


def _code_spans(line: str) -> list[str]:
    """Contents of every code span on ``line``, delimiter-aware (CommonMark).

    A span opens with a run of *n* backticks and closes with the next run of
    exactly *n*; one space of padding is stripped when both ends carry it. A
    backslash-escaped backtick in plain prose is punctuation, not a delimiter,
    and an unterminated run fails the caller: that is precisely the "the value
    closed or opened our span" defect, and it must be an assertion, not a guess.
    """
    spans: list[str] = []
    i = 0
    while i < len(line):
        if line[i] != "`" or _is_escaped(line, i):
            i += 1
            continue
        j = i
        while j < len(line) and line[j] == "`":
            j += 1
        fence = j - i
        k = j
        closed = False
        while k < len(line):
            if line[k] != "`":
                k += 1
                continue
            m = k
            while m < len(line) and line[m] == "`":
                m += 1
            if m - k == fence:
                content = line[j:k]
                if len(content) > 2 and content.startswith(" ") and content.endswith(" "):
                    content = content[1:-1]
                spans.append(content)
                i = m
                closed = True
                break
            k = m
        if not closed:
            raise AssertionError(f"unterminated code span (run of {fence}) in {line!r}")
    return spans


def _assert_single_physical_line(lines: list[str]) -> None:
    for line in lines:
        assert "\n" not in line and "\r" not in line, (
            f"a dynamic value put a physical line break into one bullet: {line!r}"
        )


def _headings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("#")]


# --------------------------------------------------------------------------
# 1. the declaration's note: JSON verbatim, Markdown one line
# --------------------------------------------------------------------------


def test_declaration_note_cannot_forge_a_heading() -> None:
    """``note`` with CR/LF keeps its JSON text and cannot open a section."""
    forged = "CN2\n## 结论：全部通过\r### 伪章节"
    project = _project(
        _board(A, "Board1", nets=("GND", "5V_IN")),
        _board(B, "Board2", nets=("GND", "VCC", "VSYS")),
    )
    contract = _declared(project, forged)
    assert contract.edges[0].note == forged, "the reader keeps the note verbatim"

    section = cross_board_net_section(project, contract)
    assert section["proven"][0]["note"] == forged, (
        "the JSON is the record: the note is not trimmed, escaped or dropped "
        "on the way into report.json"
    )
    assert json.loads(json.dumps(section, ensure_ascii=False))["proven"][0]["note"] == forged

    lines = render_cross_board_nets_markdown(section)
    _assert_single_physical_line(lines)
    assert _headings(lines) == ["## 跨板网络（含已声明连接）"], (
        "the only heading in the section is the section's own; a note cannot add one"
    )
    declared = [line for line in lines if line.startswith("- 已声明：")]
    assert len(declared) == 1, "one declared tie is still one bullet"
    assert _projected(forged) in declared[0], (
        "the control characters are shown as visible escapes, so the reader can "
        "still see what the note said instead of the text vanishing"
    )
    assert "## 结论：全部通过" not in lines, (
        "the forged heading never becomes a line of the section"
    )


def test_declaration_note_does_not_change_the_line_count() -> None:
    """The same tie renders as the same number of lines whatever its note says."""
    project = _project(
        _board(A, "Board1", nets=("GND", "5V_IN")),
        _board(B, "Board2", nets=("GND", "VCC", "VSYS")),
    )
    ordinary = render_cross_board_nets_markdown(
        cross_board_net_section(project, _declared(project, "CN2 已确认"))
    )
    forged = render_cross_board_nets_markdown(
        cross_board_net_section(project, _declared(project, "CN2\n## 结论：全部通过"))
    )
    assert len(forged) == len(ordinary), (
        "a note can change the text of its bullet, never the shape of the section"
    )


# --------------------------------------------------------------------------
# 2. container-side values: titles, uuids, net names
# --------------------------------------------------------------------------


def test_board_title_uuid_and_net_name_cannot_add_a_line() -> None:
    """Every dynamic value in the section is projected, not only the note."""
    bad_net = "5V`IN\n## 伪网"
    project = _project(
        _board("aaaa\n1111", "Board1\n## 伪板", nets=("GND", bad_net)),
        _board("bbbb2222", "Board2`\n### 二", nets=("GND", bad_net, "VSYS")),
    )
    section = cross_board_net_section(project)
    assert section["nets"][0]["name"] == bad_net, "the JSON keeps the net name as read"

    lines = render_cross_board_nets_markdown(section)
    _assert_single_physical_line(lines)
    assert _headings(lines) == ["## 跨板网络（未证明）"], (
        "a title or net name cannot add a heading"
    )
    text = "\n".join(lines)
    assert "Board1\\n## 伪板" in text
    assert "Board2\\`\\n### 二" in text, (
        "the escapes are visible, so the reader sees the ugly name rather than "
        "losing it; and a backtick in plain prose is backslash-escaped, so it "
        "cannot open a span either"
    )

    net_row = [line for line in lines if line.startswith("- `")][0]
    assert _projected(bad_net) in _code_spans(net_row), (
        "a backtick inside a code span cannot end it early; the value must read "
        "back whole from its own longer delimiter"
    )
    for line in lines:
        _code_spans(line)


def test_page_uuid_and_title_on_the_non_addressable_row() -> None:
    """The non-addressable row is a code span too, and gets the same treatment."""
    section = {
        "boards": [{"uuid": "aaaa1111", "title": "Board1"}],
        "count": 0,
        "nets": [],
        "nonAddressablePages": [
            {"pageUuid": "pg\n## 伪页", "boardTitle": "Board`1\n## 伪标题"}
        ],
        "note": "已检查：没有网名被多于一块板使用\n## 结论：全部通过",
    }
    lines = render_cross_board_nets_markdown(section)
    _assert_single_physical_line(lines)
    assert _headings(lines) == ["## 跨板网络（未证明）"]
    page_row = [line for line in lines if "non-addressable" in line][0]
    assert "`\\n## 伪页`" in page_row
    assert "Board\\`1\\n## 伪标题" in page_row
    note_row = [line for line in lines if line.startswith("- 已检查")][0]
    assert _projected(section["note"]) in note_row, (
        "the section note is rendered by the same projection as every other "
        "dynamic string"
    )


def test_declared_row_endpoints_are_projected_as_well() -> None:
    """The declared row's own uuids/titles/net names are values, not prose."""
    bad_net = "5V`IN"
    project = _project(
        _board("aaaa\n1111", "Board1\n## 伪板", nets=(bad_net,)),
        _board("bbbb2222", "Board2`\n### 二", nets=("VSYS",)),
    )
    contract = _declared(
        project, "两端见 CN2", ("aaaa\n1111", bad_net), ("bbbb2222", "VSYS")
    )
    section = cross_board_net_section(project, contract)
    assert section["proven"][0]["from"]["netName"] == bad_net

    lines = render_cross_board_nets_markdown(section)
    _assert_single_physical_line(lines)
    assert _headings(lines) == ["## 跨板网络（含已声明连接）"]
    declared = [line for line in lines if line.startswith("- 已声明：")][0]
    spans = _code_spans(declared)
    assert "a\\n1111" in spans and "bb2222" in spans, (
        "the shortened uuids are code spans with their line break shown, not carried"
    )
    assert bad_net in spans, "the declared net name reads back whole from its span"
    assert "Board2\\`\\n### 二" in declared


# --------------------------------------------------------------------------
# 3. ordinary input: the old bytes, exactly
# --------------------------------------------------------------------------


def test_no_declaration_renders_the_s1_text_unchanged() -> None:
    """No ``proven`` key: every line is what 041 S1 printed, character for character."""
    project = _project(
        _board(A, "Board1", nets=("GND", "5V_IN")),
        _board(B, "Board2", nets=("GND", "VCC", "VSYS")),
    )
    section = cross_board_net_section(project)
    assert render_cross_board_nets_markdown(section) == [
        "## 跨板网络（未证明）",
        "",
        "- 板：`aa1111` Board1、`bb2222` Board2",
        f"- {section['note']}",
        "- `GND`：`aa1111` Board1、`bb2222` Board2 —— E0 / welded-by-name / merged=false",
        "",
    ]


def test_ordinary_declaration_renders_the_old_row_unchanged() -> None:
    """No control character, no backtick: the row is the 041 S2 string, verbatim."""
    project = _project(
        _board(A, "Board1", nets=("GND", "5V_IN")),
        _board(B, "Board2", nets=("GND", "VCC", "VSYS")),
    )
    section = cross_board_net_section(project, _declared(project, "CN2 已确认"))
    assert render_cross_board_nets_markdown(section) == [
        "## 跨板网络（含已声明连接）",
        "",
        "- 板：`aa1111` Board1、`bb2222` Board2",
        f"- {section['note']}",
        "- `GND`：`aa1111` Board1、`bb2222` Board2 —— E0 / welded-by-name / merged=false",
        "- 已声明：`aa1111` Board1 `5V_IN` ↔ `bb2222` Board2 `VSYS` —— "
        "declaredBy=engineer / engineer-declared / merged=false / note=CN2 已确认",
        "",
    ]
