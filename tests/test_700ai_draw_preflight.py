"""700AI: `boardwise draw preflight` is read-only and refuses before apply.

Every bridge here is a fake and every sheet is a real `sys.get_document_source`
record stream parsed by `parsers.schematic.sheet_attrs_from_text`; the project
export is stubbed at the two seams `draw plan` already uses.  The cases pin the
facts that used to be discovered after a 35-minute run: the **real** page box
(A3/A4), a page that states none, the project-level designator pool, a
`--keep-names` collision, the blank-page scan (0/1/many), no connector, a wrong
page identity, a layout of the wrong schema, and `nextCommand` only when `ok`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.layoutplan import LayoutPart, LayoutPlan, LayoutSource
from boardwise.core.pagelayoutplan import PageLayoutPlan, PageModule

PROJECT = {"name": "test", "uuid": "proj-1"}
PAGE = "page-1"
SCHEMATIC = "sch-1"


class FakeBridgeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _line(head: dict, body: dict) -> str:
    return json.dumps(head) + "||" + json.dumps(body) + "|"


def _source(uuid: str, attrs: dict[str, str]) -> str:
    lines = [
        _line({"type": "DOCHEAD", "id": "", "ticket": 1},
              {"docType": "SCH_PAGE", "uuid": uuid}),
    ]
    for index, (key, value) in enumerate(attrs.items()):
        lines.append(
            _line({"type": "ATTR", "id": f"a{index}", "ticket": 1},
                  {"key": key, "value": value, "parentId": ""})
        )
    return "\n".join(lines)


A3 = {"Width": "420", "Height": "297", "Title Block": "1",
      "Title Block Position": "3", "Border": "10"}
A4 = {"Width": "210", "Height": "297", "Title Block": "1",
      "Title Block Position": "3", "Border": "10"}


def _geometry(*designators: str, nonempty: bool = True) -> dict:
    from boardwise.engines import drawapply

    components = [
        {"primitiveId": f"c-{name}",
         "state": {"Designator": name, "X": 100.0, "Y": 100.0,
                   "ComponentType": "part", "Rotation": 0, "Mirror": False}}
        for name in designators
    ]
    if nonempty and not components:
        components = [{"primitiveId": "c-R9",
                       "state": {"Designator": "R9", "X": 100.0, "Y": 100.0,
                                 "ComponentType": "part", "Rotation": 0,
                                 "Mirror": False}}]
    return {
        "components": components,
        "wires": [],
        "pins": [],
        "netlabels": [],
        **{key: [] for key in drawapply.DRAWING_SECTIONS},
        "meta": {"available": {
            "components": True, "wires": True, "pins": True,
            "netlabels": True,
            **{key: True for key in drawapply.DRAWING_SECTIONS},
        }},
    }


class _Model:
    def __init__(self, names):
        self._names = list(names)

    def designators(self):
        return list(self._names)


def _install(monkeypatch, scenario: dict):
    """A fake bridge whose focus, geometry and sheet follow the scenario."""
    scenario.setdefault("pages", [
        {"uuid": PAGE, "name": "Page 1", "type": "page", "parentUuid": SCHEMATIC},
    ])
    scenario.setdefault("active", scenario["pages"][0]["uuid"])
    scenario.setdefault("sheets", {row["uuid"]: A3 for row in scenario["pages"]})
    scenario.setdefault("geometries", {
        row["uuid"]: _geometry(nonempty=row.get("nonempty", True))
        for row in scenario["pages"]
    })
    scenario.setdefault("windows", [{
        "projectName": PROJECT["name"], "projectUuid": PROJECT["uuid"],
        "windowKey": "win-1", "instanceId": "win-1",
        "connectorVersion": "0.6.0",
    }])
    scenario.setdefault("identity_consistent", True)
    scenario["calls"] = []

    class Client:
        @classmethod
        async def open(cls, uri, token, role, client=None):
            return cls()

        def __init__(self):
            self.active = scenario["active"]
            self.closed = False

        async def call(self, action, params=None, **route):
            params = params or {}
            scenario["calls"].append((action, dict(params)))
            if action == "ping":
                return {"version": "0.6.0", "connector": True,
                        "windows": scenario["windows"]}
            if action == "doc.list":
                return {
                    "active": {"uuid": self.active},
                    "projects": [{"focused": True, "name": PROJECT["name"],
                                  "projectUuid": PROJECT["uuid"]}],
                    "documents": scenario["pages"],
                }
            if action == "sys.identity":
                return {
                    "consistent": scenario["identity_consistent"],
                    "consistentBasis": "doc.list",
                    "focusedProject": {"name": PROJECT["name"],
                                       "projectUuid": PROJECT["uuid"]},
                    "activeDocument": {"uuid": self.active, "type": "page",
                                       "project": {"name": PROJECT["name"],
                                                   "projectUuid": PROJECT["uuid"]}},
                }
            if action == "doc.focus":
                self.active = str(params.get("pageUuid") or "")
                return {"focused": self.active}
            if action == "sch.geometry":
                return scenario["geometries"].get(self.active)
            if action == "sys.get_project_file":
                # The real `_live_project_export` decodes the returned bytes;
                # this fake only needs the call seam (the export itself is
                # stubbed below), so an empty envelope is enough.
                return {"fileType": "epro2"}
            if action == "sys.get_document_source":
                uuid = str(params.get("uuid") or self.active)
                text = _source(uuid, scenario["sheets"].get(uuid, {}))
                return {"uuid": uuid, "type": "page", "chars": len(text),
                        "maxChars": 4_000_000, "truncated": False, "data": text}
            raise FakeBridgeError("UNKNOWN_ACTION", f"fake does not answer {action}")

        async def close(self):
            self.closed = True

    monkeypatch.setattr(
        cli, "_open_cli", lambda args: (Client, FakeBridgeError, 61190, "token")
    )
    scenario["client_class"] = Client

    async def _export(call, notes):
        # The preflight must hand the exporter a three-argument call, exactly
        # like `_draw_live_context`; a two-argument helper died on the TEST V4
        # machine with "takes 2 positional arguments but 3 were given".  Going
        # through this check makes every test above exercise that seam.
        async def checked(action, params, purpose):
            assert isinstance(purpose, str) and purpose.strip(), (
                "preflight's call helper dropped the audit purpose"
            )
            return await call(action, params, purpose)

        await checked(
            "sys.get_project_file", {"fileType": "epro2"},
            "the live project export the designator pool needs",
        )
        return b"fake-export"

    monkeypatch.setattr(cli, "_live_project_export", _export)
    monkeypatch.setattr(
        cli, "_model_from_export",
        lambda blob, notes: _Model(["R1", "C10"]),
    )
    return scenario


def _run(tmp_path: Path, scenario: dict, *argv: str) -> tuple[int, dict]:
    out = tmp_path / "preflight.json"
    code = cli.main([
        "draw", "preflight", "--json", str(out), "--project", PROJECT["name"],
        *argv,
    ])
    if not out.exists():
        return code, {}
    return code, json.loads(out.read_text(encoding="utf-8"))


def test_a3_page_passes_with_the_real_box_and_one_next_command(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE)

    assert code == 0
    assert payload["ok"] is True
    assert payload["pageBox"] == [0.0, 0.0, 420.0, 297.0]
    assert payload["projectUuid"] == PROJECT["uuid"]
    assert payload["nextCommand"].startswith("boardwise draw compile")
    assert "--page-box 0,0,420,297" in payload["nextCommand"]
    assert "title-block" in " ".join(
        check["detail"] for check in payload["checks"] if check["id"] == "page-size"
    )
    assert payload["problems"] == []
    assert "R1" in payload["pool"] and "C10" in payload["pool"]


def test_a4_page_reports_210_not_the_a3_number(tmp_path, monkeypatch):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
        "sheets": {PAGE: A4},
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE)

    assert code == 0
    assert payload["pageBox"] == [0.0, 0.0, 210.0, 297.0]
    assert "--page-box 0,0,210,297" in payload["nextCommand"]


def test_a_page_that_states_no_size_is_refused_and_never_defaults_to_a4(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
        "sheets": {PAGE: {}},
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE)

    assert code == 4
    assert payload["ok"] is False
    assert payload["nextCommand"] is None
    assert payload["pageBox"] is None
    assert [item["code"] for item in payload["problems"]] == [
        "page-size-unreadable"
    ]
    assert "A4" in payload["problems"][0]["action"]


def test_keep_names_collision_names_the_part_and_gives_no_next_command(
    tmp_path, monkeypatch,
):
    layout = LayoutPlan(
        source=LayoutSource(circuit_sha256="a" * 64,
                            presentation_sha256="b" * 64),
        parts=[LayoutPart(
            part_id="R1", symbol_ref="R0402", reference="R1",
            symbol_hash="0" * 64,
        )],
    )
    path = tmp_path / "saved.layout.json"
    layout.dump(path)
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE, "--layout",
                         str(path), "--keep-names")

    assert code == 4
    assert payload["ok"] is False
    assert payload["nextCommand"] is None
    collision = [item for item in payload["problems"]
                 if item["code"] == "designator-collision"]
    assert collision, payload["problems"]
    assert "R1" in collision[0]["message"]
    assert payload["designators"] == []


def test_page_layout_plan_with_a_different_box_is_a_named_mismatch(
    tmp_path, monkeypatch,
):
    page = PageLayoutPlan(
        page_box=(0.0, 0.0, 210.0, 297.0),
        plan=LayoutPlan(
            source=LayoutSource(circuit_sha256="a" * 64,
                                presentation_sha256="b" * 64),
            parts=[LayoutPart(part_id="R1", symbol_ref="R0402",
                              reference="R1", symbol_hash="0" * 64)],
        ),
        modules=[PageModule(id="m1", parts=["R1"],
                            frame=(0.0, 0.0, 100.0, 100.0),
                            internal_geometry_sha256="c" * 64)],
    )
    path = tmp_path / "saved.page.json"
    page.dump(path)
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE, "--layout", str(path))

    assert code == 4
    assert [item["code"] for item in payload["problems"]] == [
        "page-size-mismatch"
    ]
    message = payload["problems"][0]["message"]
    assert "210" in message and "420" in message


def test_zero_blank_pages_allows_creation_but_refuses_without_a_sheet(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [
            {"uuid": "p1", "name": "Used 1", "type": "page",
             "parentUuid": SCHEMATIC},
            {"uuid": "p2", "name": "Used 2", "type": "page",
             "parentUuid": SCHEMATIC},
        ],
        "active": "p1",
    })
    code, payload = _run(tmp_path, scenario)

    assert code == 4
    assert payload["ok"] is False
    assert payload["nextCommand"] is None
    assert [item["code"] for item in payload["problems"]] == ["page-required"]
    blank = [check for check in payload["checks"]
             if check["id"] == "blank-pages"]
    assert blank and blank[0]["ok"] is True
    assert "0 provably empty" in blank[0]["detail"]


def test_one_blank_page_is_reused_and_bound_with_its_own_box(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [
            {"uuid": "p-used", "name": "Used", "type": "page",
             "parentUuid": SCHEMATIC, "nonempty": True},
            {"uuid": "p-empty", "name": "Blank", "type": "page",
             "parentUuid": SCHEMATIC, "nonempty": False},
        ],
        "active": "p-used",
        "sheets": {"p-used": A3, "p-empty": A4},
        "geometries": {
            "p-used": _geometry("R1"),
            "p-empty": _geometry(nonempty=False),
        },
    })
    code, payload = _run(tmp_path, scenario)

    assert code == 0
    assert payload["ok"] is True
    assert payload["pageUuid"] == "p-empty"
    assert payload["pageBox"] == [0.0, 0.0, 210.0, 297.0]
    assert "--page-box 0,0,210,297" in payload["nextCommand"]
    # The read-only scan puts the editor back where the operator left it.
    focus = [params for action, params in scenario["calls"]
             if action == "doc.focus"]
    assert focus and focus[-1]["pageUuid"] == "p-used"


def test_many_blank_pages_are_a_named_ambiguity(tmp_path, monkeypatch):
    scenario = _install(monkeypatch, {
        "pages": [
            {"uuid": "p-a", "name": "Blank A", "type": "page",
             "parentUuid": SCHEMATIC, "nonempty": False},
            {"uuid": "p-b", "name": "Blank B", "type": "page",
             "parentUuid": SCHEMATIC, "nonempty": False},
        ],
        "active": "p-a",
        "geometries": {
            "p-a": _geometry(nonempty=False),
            "p-b": _geometry(nonempty=False),
        },
    })
    code, payload = _run(tmp_path, scenario)

    assert code == 4
    assert [item["code"] for item in payload["problems"]] == ["page-ambiguous"]
    message = payload["problems"][0]["message"]
    assert "p-a" in message and "p-b" in message
    assert payload["nextCommand"] is None


def test_new_page_beside_one_blank_page_gives_the_reuse_command(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [
            {"uuid": "p-empty", "name": "Blank", "type": "page",
             "parentUuid": SCHEMATIC, "nonempty": False},
        ],
        "active": "p-empty",
        "geometries": {"p-empty": _geometry(nonempty=False)},
    })
    code, payload = _run(tmp_path, scenario, "--new-page")

    assert code == 4
    assert [item["code"] for item in payload["problems"]] == [
        "empty-page-available"
    ]
    action = payload["problems"][0]["action"]
    assert "boardwise draw preflight --page p-empty" in action
    assert payload["nextCommand"] is None


def test_no_connected_window_is_exit_two(tmp_path, monkeypatch):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
        "windows": [],
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE)

    assert code == 2
    assert [item["code"] for item in payload["problems"]] == [
        "connector-not-connected"
    ]
    assert payload["nextCommand"] is None


def test_a_page_that_is_not_in_the_project_is_refused(tmp_path, monkeypatch):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
    })
    code, payload = _run(tmp_path, scenario, "--page", "does-not-exist")

    assert code == 4
    assert [item["code"] for item in payload["problems"]] == ["page-not-found"]
    assert payload["nextCommand"] is None


def test_a_foreign_layout_schema_is_refused_before_the_bridge(
    tmp_path, monkeypatch,
):
    path = tmp_path / "change-plan.json"
    path.write_text(json.dumps({"kind": "boardwise-change-plan"}), encoding="utf-8")

    def _must_not_open(args):
        raise AssertionError("a wrong layout schema must be refused before the bridge")

    monkeypatch.setattr(cli, "_open_cli", _must_not_open)
    out = tmp_path / "preflight.json"
    code = cli.main(["draw", "preflight", "--layout", str(path),
                     "--json", str(out)])
    payload = json.loads(out.read_text(encoding="utf-8"))

    assert code == 2
    assert [item["code"] for item in payload["problems"]] == [
        "layout-unreadable"
    ]
    assert payload["nextCommand"] is None


def test_inconsistent_focus_is_refused_without_a_next_command(
    tmp_path, monkeypatch,
):
    scenario = _install(monkeypatch, {
        "pages": [{"uuid": PAGE, "name": "Page 1", "type": "page",
                   "parentUuid": SCHEMATIC}],
        "identity_consistent": False,
    })
    code, payload = _run(tmp_path, scenario, "--page", PAGE)

    assert code == 4
    assert [item["code"] for item in payload["problems"]] == [
        "focus-inconsistent"
    ]
    assert payload["nextCommand"] is None

def test_agent_install_prompt_teaches_the_default_chain(capsys):
    """`install-skill --agent` must hand the user's agent the working instructions."""
    assert cli.main(["install-skill", "--agent"]) == 0
    out = capsys.readouterr().out
    start = out.index("----- 从这里开始复制 -----")
    end = out.index("----- 复制到此结束 -----")
    block = out[start:end]
    for claim in (
        "references/draw.md",
        "boardwise draw preflight --page <PAGE-UUID>",
        "--json <PREFLIGHT.json>",
        "--project",
        "--instance",
        "--layout",
        "profile → boardwise draw preflight → draw compile → draw plan → "
        "draw apply → readback → render → lint",
        "ok=true",
        "nextCommand",
        "图幅",
        "page-size",
        "A4",
    ):
        assert claim in block, f"agent install prompt lost {claim!r}"
    # The instructions are inside the copyable block, not after it.
    assert out.index("draw preflight") < end

@pytest.mark.parametrize("hint", ["test v4", "/test v4", "TEST V4"])
def test_project_hint_slash_and_case_match_window_and_doc_list(
    tmp_path, monkeypatch, hint,
):
    """bridge status reports `test v4` while doc.list reports `/test v4`.

    Both spellings (and case variants) must route and pass identity, matching
    the daemon's own `_project_hint_matches` folding; with no
    `BOARDWISE_WRITE_PROJECTS` override, `/test v4` must also pass the default
    write-authorisation check (`DEFAULT_WRITE_PROJECTS`).
    """
    import sys

    monkeypatch.delenv("BOARDWISE_WRITE_PROJECTS", raising=False)
    monkeypatch.setattr(
        sys.modules[__name__], "PROJECT",
        {"name": "/test v4", "uuid": "proj-v4"},
    )
    scenario = _install(monkeypatch, {
        "windows": [{
            "projectName": "test v4", "projectUuid": "proj-v4",
            "windowKey": "win-1", "instanceId": "win-1",
            "connectorVersion": "0.6.0",
        }],
    })
    out = tmp_path / "preflight.json"
    code = cli.main([
        "draw", "preflight", "--json", str(out),
        "--project", hint, "--page", PAGE,
    ])

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0, payload["problems"]
    assert payload["ok"] is True
    assert payload["projectName"] == "/test v4"
    assert {c["id"]: c["ok"] for c in payload["checks"]}["project"] is True
    assert {c["id"]: c["ok"] for c in payload["checks"]}["write-authorization"] is True
    assert scenario["calls"]  # exercised the fake bridge, not a shortcut


def test_project_mismatch_still_refuses_a_different_focused_project(
    tmp_path, monkeypatch,
):
    """Folding `/` and case must not let a write target a different project."""
    import sys

    monkeypatch.delenv("BOARDWISE_WRITE_PROJECTS", raising=False)
    monkeypatch.setattr(
        sys.modules[__name__], "PROJECT",
        {"name": "/test v4", "uuid": "proj-v4"},
    )
    _install(monkeypatch, {
        "windows": [{
            "projectName": "other-proj", "projectUuid": "proj-other",
            "windowKey": "win-1", "instanceId": "win-1",
            "connectorVersion": "0.6.0",
        }],
    })
    out = tmp_path / "preflight.json"
    code = cli.main([
        "draw", "preflight", "--json", str(out),
        "--project", "OTHER-PROJ", "--page", PAGE,
    ])

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert code == 2
    assert payload["ok"] is False
    assert payload["nextCommand"] is None
    assert [item["code"] for item in payload["problems"]] == ["project-mismatch"]

