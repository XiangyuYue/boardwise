"""D1-CLI: boardwise draw eprj3 offline subcommands (synthetic .esch2 only)."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

import boardwise.cli as cli
from boardwise.commands import draw as draw_commands
from boardwise.engines import eprj3gen as gen
from boardwise.parsers.epru_stream import iter_epru_records
from test_eprj3gen import (
    CLEAN_EXPECTED,
    _attr,
    _clean_body,
    _flag,
    _net_label,
    _page,
    _resistor,
    _wire,
)


EPRJ3_SUBCOMMANDS = ["audit-page", "sync-flags", "grid-audit", "snap-grid"]


@pytest.fixture(autouse=True)
def _isolated_offline_env(monkeypatch, tmp_path):
    """Isolate BOARDWISE_HOME and forbid any network/daemon contact in every test."""
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")

    def _no_connect(*args, **kwargs):
        raise AssertionError("draw eprj3 is offline and must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", _no_connect)
    monkeypatch.setattr(socket, "create_connection", _no_connect)


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_json(tmp_path: Path, name: str, payload) -> Path:
    return _write(tmp_path, name, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _read_json(path: Path) -> dict:
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    return json.loads(raw.decode("utf-8"))


def _attr_bodies(text: str, key: str | None = None) -> list[dict]:
    out = []
    for rec in iter_epru_records(text):
        if rec.type != "ATTR" or not isinstance(rec.body, dict):
            continue
        if key is None or rec.body.get("key") == key:
            out.append(rec.body)
    return out


# ---------------------------------------------------------------------------
# Registration, --help and exit-code surface
# ---------------------------------------------------------------------------


def test_draw_and_eprj3_parser_and_registry_order():
    top_sub = next(a for a in cli.build_parser()._actions if hasattr(a, "choices") and isinstance(a.choices, dict) and "draw" in a.choices)
    draw_parser = top_sub.choices["draw"]
    draw_sub = next(a for a in draw_parser._actions if isinstance(a, cli.argparse._SubParsersAction))
    assert list(draw_sub.choices)[-2:] == ["preflight", "eprj3"]
    eprj3_sub = next(a for a in draw_sub.choices["eprj3"]._actions if isinstance(a, cli.argparse._SubParsersAction))
    assert list(eprj3_sub.choices) == EPRJ3_SUBCOMMANDS
    assert list(cli.DRAW_COMMANDS)[-1] == "eprj3"
    assert set(cli.DRAW_COMMANDS) == set(draw_sub.choices)
    assert draw_commands._SUBCOMMAND_OWN_PARENT_OPTIONS["eprj3"] == ()


def test_draw_help_mentions_eprj3(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["draw", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "eprj3" in out and "preflight" in out


def test_eprj3_group_help_lists_four_subcommands_and_exit_contract(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["draw", "eprj3", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for name in EPRJ3_SUBCOMMANDS:
        assert name in out
    assert "Exit 0" in out and "draw lint" in out


@pytest.mark.parametrize("sub", EPRJ3_SUBCOMMANDS)
def test_each_subcommand_help_documents_exit_codes_and_json_placement(sub, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["draw", "eprj3", sub, "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--json" in out and "Exit 0" in out and "2 bad input" in out
    assert "--in-place" not in out


def test_bare_eprj3_group_is_usage_error_exit_2(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["draw", "eprj3"])
    assert exc.value.code == 2
    assert "eprj3_command" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# audit-page
# ---------------------------------------------------------------------------


def test_audit_page_clean_with_expected_netlist_and_nc_writes_full_gate1_json(tmp_path, capsys):
    page = _write(tmp_path, "clean.esch2", _page(_clean_body()))
    before = page.read_bytes()
    nets = _write_json(tmp_path, "nets.json", CLEAN_EXPECTED)
    nc = _write_json(tmp_path, "nc.json", [])
    out = tmp_path / "audit.json"
    code = cli.main(["draw", "eprj3", "audit-page", str(page),
                     "--expected-nets", str(nets), "--expected-nc", str(nc),
                     "--json", str(out)])
    assert code == 0
    report = _read_json(out)
    assert report["schema"] == "boardwise.eprj3Gate1Audit/1" and report["ok"] is True
    assert report["issues"] == []
    assert report["summary"]["expectedNetlistChecked"] is True
    assert report["summary"]["expectedNcChecked"] is True
    assert report["summary"]["nets"] == {k: sorted(v) for k, v in CLEAN_EXPECTED.items()}
    assert page.read_bytes() == before
    stdout = capsys.readouterr().out
    assert "ok=True" in stdout and "expectedNetlistChecked=True" in stdout


def test_audit_page_without_expected_netlist_marks_expectedNetlistChecked_false(tmp_path, capsys):
    page = _write(tmp_path, "clean.esch2", _page(_clean_body()))
    out = tmp_path / "audit.json"
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--json", str(out)]) == 0
    report = _read_json(out)
    assert report["ok"] is True
    assert report["summary"]["expectedNetlistChecked"] is False
    assert report["summary"]["unmentionedCount"] == 0
    assert "expectedNetlistChecked=False" in capsys.readouterr().out


def test_audit_page_explicit_sheet_attrs_fixes_unreadable_declared_size(tmp_path):
    bare = _write(tmp_path, "bare.esch2", _page(_clean_body(), with_size=False))
    # Without --sheet-attrs, never assume A4: page-size-unreadable -> exit 1.
    r0 = tmp_path / "r0.json"
    assert cli.main(["draw", "eprj3", "audit-page", str(bare), "--json", str(r0)]) == 1
    j0 = _read_json(r0)
    assert j0["ok"] is False and "page-size-unreadable" in {i["code"] for i in j0["issues"]}
    # Explicit --sheet-attrs is honoured identically to audit_esch2_page(sheet_attrs=...).
    attrs = _write_json(tmp_path, "sheet.json", {
        "Width": "1200", "Height": "700", "Title Block": "1",
        "Title Block Position": "3", "Blade Width": "10",
    })
    r1 = tmp_path / "r1.json"
    assert cli.main(["draw", "eprj3", "audit-page", str(bare), "--sheet-attrs", str(attrs),
                     "--json", str(r1)]) == 0
    j1 = _read_json(r1)
    assert j1["ok"] is True and j1["summary"]["sheet"]["status"] == "explicit"


def test_audit_page_expected_nc_connected_pin_fails_exit_1(tmp_path):
    page = _write(tmp_path, "nc.esch2", _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300), (250, 300, 300, 400)]),
        _net_label("l1", "g1", "VCC", 220, 340),
    ]))
    nc = _write_json(tmp_path, "nc.json", ["R2.1"])
    out = tmp_path / "nc-audit.json"
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--expected-nc", str(nc),
                     "--json", str(out)]) == 1
    report = _read_json(out)
    assert report["summary"]["expectedNcChecked"] is True
    assert "nc-pin-connected" in {i["code"] for i in report["issues"]}


def test_audit_page_missing_pin_netlist_mismatch_exit_1_and_issue_code_in_json(tmp_path, capsys):
    page = _write(tmp_path, "missing.esch2", _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 300, 400),
        *_wire("g1", [(100, 300, 250, 300)]),
        _net_label("l1", "g1", "VCC", 220, 340),
    ]))
    nets = _write_json(tmp_path, "expected.json", {"VCC": ["R1.1", "R2.1"]})
    out = tmp_path / "audit.json"
    code = cli.main(["draw", "eprj3", "audit-page", str(page), "--expected-nets", str(nets),
                     "--json", str(out)])
    assert code == 1
    report = _read_json(out)
    assert report["ok"] is False and report["schema"] == "boardwise.eprj3Gate1Audit/1"
    mismatch = [i for i in report["issues"] if i["code"] == "net-member-mismatch"]
    assert len(mismatch) == 1 and mismatch[0]["missing"] == ["R2.1"] and mismatch[0]["extra"] == []
    stdout = capsys.readouterr().out
    assert "net-member-mismatch" in stdout and "ok=False" in stdout


def test_audit_page_title_block_intrusion_exit_1(tmp_path):
    page = _write(tmp_path, "tb.esch2", _page([
        *_resistor("c9", "R9", 600, 100),
        *_wire("gtb", [(520, 250, 520, 150)]),
        _net_label("ltb", "gtb", "IN", 600, 150),
        *_flag("fgtb", "gnd", 700, 120, name={"x": 700, "y": 95, "align": "CENTER_MIDDLE"}),
    ]))
    out = tmp_path / "tb-audit.json"
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--json", str(out)]) == 1
    codes = {i["code"] for i in _read_json(out)["issues"]}
    assert "title-block-intrusion" in codes and "text-in-title-block" in codes


def test_audit_page_json_option_after_subcommand_accepted_and_parent_positions_rejected(tmp_path, capsys):
    page = _write(tmp_path, "clean.esch2", _page(_clean_body()))
    out1 = tmp_path / "after-sub.json"
    # 1) --json after subcommand: normal json_path, never _parent_draw_options_given refusal.
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--json", str(out1)]) == 0
    assert out1.is_file() and _read_json(out1)["ok"] is True
    # 2) --json before subcommand on parent draw: parent draw has no --json -> argparse SystemExit(2).
    out2 = tmp_path / "before-sub.json"
    with pytest.raises(SystemExit) as exc:
        cli.main(["draw", "--json", str(out2), "eprj3", "audit-page", str(page)])
    assert exc.value.code == 2
    assert not out2.exists()
    # 3) Parent legacy option before subcommand is not swallowed: dispatch_draw returns 2.
    rc = cli.main(["draw", "--render", "x.svg", "eprj3", "audit-page", str(page)])
    assert rc == 2
    assert "never reach the subcommand" in capsys.readouterr().err


def test_audit_page_bad_inputs_exit_2_named_without_traceback(tmp_path, capsys):
    missing = tmp_path / "nope.esch2"
    assert cli.main(["draw", "eprj3", "audit-page", str(missing)]) == 2
    err = capsys.readouterr().err
    assert "boardwise draw eprj3 audit-page:" in err and "does not exist" in err and "Traceback" not in err

    page = _write(tmp_path, "clean.esch2", _page(_clean_body()))
    bad_json = _write(tmp_path, "bad.json", "{not json")
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--expected-nets", str(bad_json)]) == 2
    err = capsys.readouterr().err
    assert "--expected-nets" in err and "Traceback" not in err

    list_for_nets = _write_json(tmp_path, "list.json", ["VCC"])
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--expected-nets", str(list_for_nets)]) == 2
    assert "--expected-nets" in capsys.readouterr().err

    dict_for_nc = _write_json(tmp_path, "dict.json", {"R1.1": True})
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--expected-nc", str(dict_for_nc)]) == 2
    assert "--expected-nc" in capsys.readouterr().err

    list_for_sheet = _write_json(tmp_path, "slist.json", [1200])
    assert cli.main(["draw", "eprj3", "audit-page", str(page), "--sheet-attrs", str(list_for_sheet)]) == 2
    assert "--sheet-attrs" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# sync-flags
# ---------------------------------------------------------------------------


def _null_name_flag_page() -> str:
    return _page([
        *_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None}),
        *_flag("fp1", "power", 300, 400, name={"x": None, "y": None}),
    ])


def test_sync_flags_null_name_written_to_new_out_and_input_bytes_unchanged(tmp_path, capsys):
    text = _null_name_flag_page()
    page = _write(tmp_path, "in.esch2", text)
    before = page.read_bytes()
    out = tmp_path / "synced.esch2"
    rep = tmp_path / "sync.json"
    code = cli.main(["draw", "eprj3", "sync-flags", str(page), "--out", str(out), "--json", str(rep)])
    assert code == 0
    assert page.read_bytes() == before
    out_text = out.read_text(encoding="utf-8")
    names = {b["value"]: b for b in _attr_bodies(out_text, "Name")}
    assert names["GND"]["x"] == 200 and names["GND"]["y"] == 375 and names["GND"]["y"] > 0
    assert names["5V"]["x"] == 300 and names["5V"]["y"] == 415 and names["5V"]["y"] > 0
    assert names["GND"]["align"] == "CENTER_MIDDLE" and names["5V"]["align"] == "CENTER_BOTTOM"
    # Untouched lines are preserved verbatim; record count unchanged.
    assert len(out_text.split("\n")) == len(text.split("\n"))
    audit = gen.audit_esch2_page(out_text)
    assert not ({i["code"] for i in audit["issues"]} & {"flag-name-attr-null", "flag-name-attr-stale"})
    report = _read_json(rep)
    assert report["schema"] == "boardwise.eprj3FlagSync/1" and report["ok"] is True
    assert report["summary"] == {"checked": 2, "updated": 2, "unchanged": 0, "skipped": 0}
    assert "text" not in report and report["out"] == str(out)
    assert len(report["changes"]) == 2
    assert "updated=2" in capsys.readouterr().out


def test_sync_flags_lists_skip_reasons_in_json_and_stdout(tmp_path, capsys):
    text = _page([*_flag("fg1", "gnd", 200, 400, rotation=90, name={"x": 1, "y": 2})])
    page = _write(tmp_path, "rot.esch2", text)
    out = tmp_path / "rot-out.esch2"
    rep = tmp_path / "rot.json"
    assert cli.main(["draw", "eprj3", "sync-flags", str(page), "--out", str(out), "--json", str(rep)]) == 0
    report = _read_json(rep)
    assert report["summary"]["skipped"] == 1 and report["summary"]["updated"] == 0
    assert report["skipped"][0]["reason"] == "flag-rotation-unsupported"
    assert "flag-rotation-unsupported" in capsys.readouterr().out
    assert out.is_file() and page.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("mode", ["exact", "dot_alias", "relative_alias"])
def test_sync_flags_and_snap_grid_refuse_out_equal_input_and_keep_bytes(tmp_path, monkeypatch, capsys, mode):
    page = _write(tmp_path, "in.esch2", _null_name_flag_page())
    before = page.read_bytes()
    if mode == "exact":
        out_arg = str(page)
        page_arg = str(page)
    elif mode == "dot_alias":
        page_arg = str(page)
        out_arg = str(tmp_path / "." / "in.esch2")
    else:
        monkeypatch.chdir(tmp_path)
        page_arg = str(page.resolve())
        out_arg = "in.esch2"
    for sub in ("sync-flags", "snap-grid"):
        capsys.readouterr()
        code = cli.main(["draw", "eprj3", sub, page_arg, "--out", out_arg])
        assert code == 2
        err = capsys.readouterr().err
        assert f"boardwise draw eprj3 {sub}:" in err and "--out" in err and "Traceback" not in err
        assert page.read_bytes() == before


def test_sync_flags_refuses_json_colliding_with_out_or_input(tmp_path):
    page = _write(tmp_path, "in.esch2", _null_name_flag_page())
    before = page.read_bytes()
    same = tmp_path / "shared.json"
    assert cli.main(["draw", "eprj3", "sync-flags", str(page), "--out", str(same), "--json", str(same)]) == 2
    assert not same.exists()
    out = tmp_path / "ok-out.esch2"
    assert cli.main(["draw", "eprj3", "sync-flags", str(page), "--out", str(out), "--json", str(page)]) == 2
    assert page.read_bytes() == before and not out.exists()


def test_sync_flags_and_snap_grid_module_refusal_writes_no_out_and_exit_1(tmp_path):
    # Non-page text triggers module page-missing (ok=False); multi-page triggers multiple-pages.
    nonpage = _write(tmp_path, "notpage.esch2", "just text\n")
    multi = _write(tmp_path, "multi.esch2", _page(_clean_body()) + "\n" + _page(_clean_body(), page_uuid="page-2"))
    for sub in ("sync-flags", "snap-grid"):
        for idx, src in enumerate((nonpage, multi)):
            out = tmp_path / f"refused-{sub}-{idx}.esch2"
            rep = tmp_path / f"refused-{sub}-{idx}.json"
            assert cli.main(["draw", "eprj3", sub, str(src), "--out", str(out), "--json", str(rep)]) == 1
            assert not out.exists()
            report = _read_json(rep)
            assert report["ok"] is False and report["out"] is None
            expected_code = "page-missing" if idx == 0 else "multiple-pages"
            assert expected_code in {i["code"] for i in report["issues"]}


def test_sync_flags_and_snap_grid_missing_required_out_is_usage_error(tmp_path, capsys):
    page = _write(tmp_path, "in.esch2", _null_name_flag_page())
    for sub in ("sync-flags", "snap-grid"):
        with pytest.raises(SystemExit) as exc:
            cli.main(["draw", "eprj3", sub, str(page)])
        assert exc.value.code == 2
        assert "--out" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# grid-audit and snap-grid
# ---------------------------------------------------------------------------


def _offgrid_label_only_page() -> str:
    # Pins and wire endpoints sit on the 5-grid and touch exactly; only label x/y and
    # a standalone flag anchor are off-grid, so net membership before/after snap is identical.
    return _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 200, 400),
        *_wire("g1", [(100, 300, 200, 300), (200, 300, 200, 400)]),
        _net_label("l1", "g1", "VCC", 153, 337),
        *_flag("fg1", "gnd", 902, 402, name={"x": 902, "y": 377, "align": "CENTER_MIDDLE"}),
    ])


def test_grid_audit_read_only_clean_exit_0_and_offgrid_exit_1(tmp_path):
    clean_text = _page(_clean_body())
    clean = _write(tmp_path, "grid-clean.esch2", clean_text)
    clean_before = clean.read_bytes()
    rep_clean = tmp_path / "g-clean.json"
    assert cli.main(["draw", "eprj3", "grid-audit", str(clean), "--json", str(rep_clean)]) == 0
    jc = _read_json(rep_clean)
    assert jc["schema"] == "boardwise.eprj3Grid5Audit/1" and jc["ok"] is True and jc["summary"]["offGrid"] == 0
    assert clean.read_bytes() == clean_before

    off_text = _page([
        *_resistor("c1", "R1", 102, 300),
        *_wire("g1", [(102, 300, 203, 300)]),
        _net_label("l1", "g1", "VCC", 153, 337, align="CENTER_BOTTOM"),
    ])
    off = _write(tmp_path, "grid-off.esch2", off_text)
    off_before = off.read_bytes()
    rep_off = tmp_path / "g-off.json"
    assert cli.main(["draw", "eprj3", "grid-audit", str(off), "--json", str(rep_off)]) == 1
    jo = _read_json(rep_off)
    assert jo["ok"] is False and "off-grid-5" in {i["code"] for i in jo["issues"]}
    assert off.read_bytes() == off_before  # read-only audit never edits input
    # grid-audit never creates an output .esch2 beside the input.
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix == ".esch2") == [
        "grid-clean.esch2", "grid-off.esch2",
    ]


def test_snap_grid_normalizes_coords_preserves_parentId_and_nets_and_passes_grid_audit(tmp_path):
    text = _offgrid_label_only_page()
    page = _write(tmp_path, "snap-in.esch2", text)
    before = page.read_bytes()
    out = tmp_path / "snap-out.esch2"
    rep = tmp_path / "snap.json"
    assert cli.main(["draw", "eprj3", "snap-grid", str(page), "--out", str(out), "--json", str(rep)]) == 0
    assert page.read_bytes() == before

    report = _read_json(rep)
    assert report["schema"] == "boardwise.eprj3Grid5Audit/1" and report["ok"] is True
    assert report["summary"]["changedFields"] > 0 and report["changes"]
    assert "text" not in report and report["out"] == str(out)

    out_text = out.read_text(encoding="utf-8")
    # Round-trip via iter_epru_records: parentId, key and value identical on every ATTR.
    in_attrs = [b for b in _attr_bodies(text)]
    out_attrs = [b for b in _attr_bodies(out_text)]
    assert [(b["key"], b["parentId"], b.get("value")) for b in in_attrs] == [
        (b["key"], b["parentId"], b.get("value")) for b in out_attrs
    ]
    label = [b for b in _attr_bodies(out_text, "NET") if b["value"] == "VCC"]
    assert len(label) == 1 and label[0]["parentId"] == "g1"
    assert label[0]["x"] % 5 == 0 and label[0]["y"] % 5 == 0 and label[0]["x"] == 155 and label[0]["y"] == 335

    # New file passes grid-audit CLI with exit 0 and has identical electrical net membership.
    g_report = tmp_path / "after-grid.json"
    assert cli.main(["draw", "eprj3", "grid-audit", str(out), "--json", str(g_report)]) == 0
    assert _read_json(g_report)["ok"] is True
    nets_before = gen.audit_esch2_page(text)["summary"]["nets"]
    nets_after = gen.audit_esch2_page(out_text)["summary"]["nets"]
    assert nets_before == nets_after
    assert nets_after["VCC"] == ["R1.1", "R2.1"] and len(nets_after) == 3


def test_snap_grid_output_differs_only_in_grid_covered_fields(tmp_path):
    text = _offgrid_label_only_page()
    page = _write(tmp_path, "s2-in.esch2", text)
    out = tmp_path / "s2-out.esch2"
    assert cli.main(["draw", "eprj3", "snap-grid", str(page), "--out", str(out)]) == 0
    in_recs = list(iter_epru_records(page.read_text(encoding="utf-8")))
    out_recs = list(iter_epru_records(out.read_text(encoding="utf-8")))
    assert len(in_recs) == len(out_recs)
    assert [r.id for r in in_recs] == [r.id for r in out_recs]
    changed_types = set()
    for a, b in zip(in_recs, out_recs):
        if a.body != b.body:
            changed_types.add(a.type)
            for k, v in (a.body or {}).items():
                if (b.body or {}).get(k) != v:
                    assert k in {"x", "y", "startX", "startY", "endX", "endY"}
    assert "ATTR" in changed_types and "LINE" not in changed_types


def test_full_offline_postprocess_chain_sync_then_snap_then_audit(tmp_path):
    text = _page([
        *_resistor("c1", "R1", 100, 300), *_resistor("c2", "R2", 200, 400),
        *_wire("g1", [(100, 300, 200, 300), (200, 300, 200, 400)]),
        _net_label("l1", "g1", "VCC", 153, 337),
        *_flag("fg1", "gnd", 900, 400, name={"x": None, "y": None}),
    ])
    src = _write(tmp_path, "step0.esch2", text)
    s1 = tmp_path / "step1-synced.esch2"
    s2 = tmp_path / "step2-snapped.esch2"
    audit_json = tmp_path / "step3-audit.json"
    assert cli.main(["draw", "eprj3", "sync-flags", str(src), "--out", str(s1)]) == 0
    assert cli.main(["draw", "eprj3", "snap-grid", str(s1), "--out", str(s2)]) == 0
    nets = _write_json(tmp_path, "chain-nets.json", {"VCC": ["R1.1", "R2.1"]})
    assert cli.main(["draw", "eprj3", "audit-page", str(s2), "--expected-nets", str(nets),
                     "--json", str(audit_json)]) == 0
    report = _read_json(audit_json)
    assert report["ok"] is True and report["summary"]["expectedNetlistChecked"] is True
    assert report["summary"]["nets"]["VCC"] == ["R1.1", "R2.1"]
    assert src.read_text(encoding="utf-8") == text  # original never mutated across chain


def test_utf8_non_ascii_text_preserved_and_json_utf8_readable(tmp_path):
    text = _page([
        *_resistor("c1", "R1", 100, 300),
        _attr("sheet-name", "", "Sheet Name", "电源输入原理图"),
        *_flag("fg1", "gnd", 200, 400, name={"x": None, "y": None}),
    ])
    src = _write(tmp_path, "utf8-in.esch2", text)
    out = tmp_path / "utf8-out.esch2"
    rep = tmp_path / "utf8.json"
    assert cli.main(["draw", "eprj3", "sync-flags", str(src), "--out", str(out), "--json", str(rep)]) == 0
    out_text = out.read_text(encoding="utf-8")
    assert "电源输入原理图" in out_text
    names = _attr_bodies(out_text, "Name")
    assert names and names[0]["value"] == "GND" and names[0]["x"] == 200
    # Every untouched line byte-for-byte equal to input line.
    in_lines, out_lines = text.split("\n"), out_text.split("\n")
    unchanged = sum(1 for a, b in zip(in_lines, out_lines) if a == b)
    assert unchanged == len(in_lines) - 1
