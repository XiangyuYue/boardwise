"""Mock-only unit tests for the EasyEdaTool reuse thin wrapper (draw pages-gen).

Zero real subprocess execution, zero network access, zero bridge calls.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.engines import extpages

EXE = "fake-easyedatool"

GEN_STDOUT = (
    "LdoSmoke：器件 4，符号 11，封装 12，网络 3，原理图连线 8，位号藏起 0（用时 83 ms）\n"
    "原理图 1 页：出图框 0，压标题栏 0，重叠 0\n"
    "自动 ERC（6 ms，--no-drc 关掉；细看 easyedatool erc）：致命错误 0、错误 0、警告 1、提示 0（引脚悬空 1 条 1 个）\n"
)

MIN_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_nc_pin_wired_to_external_only_net_is_violation(tmp_path: Path):
    # Lead review: NC pin must not appear on any non-empty Net, even when all other members of that Net belong to parts outside this design.
    expected = {
        'parts': [{'id': 'U1'}, {'id': 'U2'}],
        'nets': [{'id': 'VIN', 'members': ['U1.1']}, {'id': 'GND', 'members': ['U1.2', 'U2.1']}],
        'nc': [{'pin': 'U2.4'}],
    }
    csv_text = (
        'Net,Designator,Pin,Pin Name\n'
        'VIN,U1,1,VIN\n'
        'GND,U1,2,GND\n'
        'GND,U2,1,GND\n'
        'EXT_OFFPAGE_NET,U2,4,NC\n'
    )
    cp = tmp_path / 'nl.csv'
    cp.write_text(csv_text, encoding='utf-8')
    res = extpages.compare_netlist_csv(cp, expected)
    assert res['ncViolationCount'] == 1
    assert res['ok'] is False


def _base_doc() -> dict:
    return {
        "project": {"name": "LdoSmoke", "time": "2026-12-29 00:00:00"},
        "board": {"outline": [[0, 0], [40, 0], [40, 30], [0, 30]]},
        "schematic": {"layout": "pages", "power": ["3V3"], "ground": ["GND"]},
        "blocks": [{"name": "pwr", "title": "Power", "regions": [[0, 0, 20, 20]]}],
        "parts": [
            {"ref": "U1", "lcsc": "C100001", "value": "AMS1117", "group": "pwr",
             "nets": {"2": "GND", "3": "VIN"}, "nc": ["4"]},
            {"ref": "C1", "part": "CL10B104KB8NNNC", "value": "100nF", "group": "pwr",
             "nets": {"1": "VIN", "2": "GND"}},
        ],
    }


def _write_toml(path: Path, doc: dict) -> Path:
    assert doc["project"]["name"] == "LdoSmoke"
    text = (
        '[project]\nname = "LdoSmoke"\ntime = "2026-12-29 00:00:00"\n\n'
        '[board]\noutline = [[0, 0], [40, 0], [40, 30], [0, 30]]\n\n'
        '[schematic]\nlayout = "pages"\npower = ["3V3"]\nground = ["GND"]\n\n'
        '[[blocks]]\nname = "pwr"\ntitle = "Power"\nregions = [[0, 0, 20, 20]]\n\n'
        '[[parts]]\nref = "U1"\nlcsc = "C100001"\nvalue = "AMS1117"\ngroup = "pwr"\nnets = { "2" = "GND", "3" = "VIN" }\nnc = ["4"]\n\n'
        '[[parts]]\nref = "C1"\npart = "CL10B104KB8NNNC"\nvalue = "100nF"\ngroup = "pwr"\nnets = { "1" = "VIN", "2" = "GND" }\n'
    )
    path.write_text(text, encoding="utf-8")
    return path


def make_fake_runner(*, csv_text: str = "", gen_stdout: str = GEN_STDOUT, gen_rc: int = 0):
    calls: list[dict] = []

    def fake_runner(argv, **kwargs):
        argv = list(argv)
        calls.append({"argv": argv, "env": kwargs.get("env"), "cwd": kwargs.get("cwd"), "kwargs": dict(kwargs)})
        cmd = argv[1]
        if cmd == "lib":
            return subprocess.CompletedProcess(argv, 0, stdout="lib ok\n", stderr="")
        if cmd == "gen":
            proj_out = Path(argv[argv.index("--out") + 1])
            page = proj_out / "sch" / "Schematic1" / "P1.esch2"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_bytes(b"fake-esch2")
            return subprocess.CompletedProcess(argv, gen_rc, stdout=gen_stdout, stderr="")
        if cmd == "netlist":
            out_csv = Path(argv[argv.index("-o") + 1])
            out_csv.parent.mkdir(parents=True, exist_ok=True)
            out_csv.write_text(csv_text, encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, stdout="netlist ok\n", stderr="")
        if cmd == "render":
            png = Path(argv[argv.index("-o") + 1])
            png.parent.mkdir(parents=True, exist_ok=True)
            png.write_bytes(MIN_PNG)
            return subprocess.CompletedProcess(argv, 0, stdout="第 1 页  2380x1690 px\n", stderr="")
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    fake_runner.calls = calls
    return fake_runner


def _rows_to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["Net", "Designator", "Pin", "Pin Name"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. validate_design safety & contract
# ---------------------------------------------------------------------------

def test_load_design_toml_json_and_valid_design(tmp_path):
    doc = _base_doc()
    toml_path = _write_toml(tmp_path / "design.toml", doc)
    loaded = extpages.load_design(toml_path)
    assert loaded["project"]["name"] == "LdoSmoke"
    assert loaded["schematic"]["layout"] == "pages"
    assert extpages.validate_design(loaded, tmp_path / "out") == []
    json_path = tmp_path / "design.json"
    json_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    assert extpages.load_design(json_path) == doc


@pytest.mark.parametrize("mutate", [
    lambda d: d["parts"][0].update(lcsc="C100 001"),
    lambda d: d["parts"][0].update(lcsc="C100001;bad"),
    lambda d: (d["parts"][0].pop("lcsc")),
    lambda d: d["parts"][0].update(sym="S1", fp="F1"),  # both lcsc and sym/fp -> conflict
    lambda d: d["parts"][1].update(sym="S1"),  # sym without fp
    lambda d: d["parts"][0].update(group="missing_block"),
    lambda d: d["parts"][1].update(ref="U1"),
    lambda d: d["parts"][0].update(nets={"1": "GND"}, nc=["1"]),
    lambda d: d["project"].update(name="../escape"),
])
def test_validate_design_rejects_bad_contracts(tmp_path, mutate):
    doc = _base_doc()
    mutate(doc)
    problems = extpages.validate_design(doc, tmp_path / "out")
    assert problems, "expected non-empty problems"
    design_path = tmp_path / "d.json"
    design_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    fake = make_fake_runner()
    report = extpages.run_pages_gen(
        design_path=design_path, out_dir=tmp_path / "out_run", exe=EXE, runner=fake
    )
    assert report["status"] == "refused"
    assert report["hostNativeChecked"] is False
    assert fake.calls == []


def test_validate_design_rejects_unsafe_paths_and_run_refuses_without_subprocess(tmp_path):
    doc = _base_doc()
    non_empty = tmp_path / "non_empty"
    non_empty.mkdir()
    (non_empty / "keep.txt").write_text("user data", encoding="utf-8")
    assert "out_dir_not_empty" in extpages.validate_design(doc, non_empty)

    proj_parent = tmp_path / "existing_project"
    proj_parent.mkdir()
    (proj_parent / "real.eprj3").write_bytes(b"eprj3")
    nested_out = proj_parent / "sub" / "out"
    assert "unsafe_out_dir" in extpages.validate_design(doc, nested_out)

    lc_out = "E:/LC Project/new_pages_gen_out"
    assert "unsafe_out_dir" in extpages.validate_design(doc, lc_out)

    design_path = tmp_path / "d.json"
    design_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    for out in (non_empty, nested_out, lc_out):
        fake = make_fake_runner()
        report = extpages.run_pages_gen(
            design_path=design_path, out_dir=out, exe=EXE, runner=fake
        )
        assert report["status"] == "refused"
        assert report["problems"]
        assert fake.calls == []
    assert (non_empty / "keep.txt").read_text(encoding="utf-8") == "user data"


def test_check_rails_and_values_hints():
    doc = _base_doc()
    doc["parts"][0]["nets"].update({"5": "VCC_5V", "6": "PGND", "7": "+12V"})
    doc["parts"][1]["value"] = "X" * 25
    r = extpages.check_rails_and_values(doc)
    assert r["powerDeclared"] == ["3V3"]
    assert r["groundDeclared"] == ["GND"]
    assert r["powerNameHints"] == ["+12V", "VCC_5V", "VIN"]
    assert r["groundMissingHints"] == ["PGND"]
    assert r["longValueWarnings"] == [{"ref": "C1", "value": "X" * 25}]


# ---------------------------------------------------------------------------
# 2. offline lcsc refusal / online pull / find_missing_lcsc
# ---------------------------------------------------------------------------

def test_offline_missing_lcsc_refuses_without_pull_or_gen(tmp_path, monkeypatch):
    design_path = _write_toml(tmp_path / "design.toml", _base_doc())
    monkeypatch.setattr(extpages, "find_missing_lcsc", lambda lib, d: ["C999999"])
    fake = make_fake_runner()
    sleeps: list[float] = []
    out = tmp_path / "out_offline"
    report = extpages.run_pages_gen(
        design_path=design_path, out_dir=out, exe=EXE, allow_online_lcsc=False,
        runner=fake, sleep_fn=sleeps.append,
    )
    assert report["status"] == "lcsc_missing"
    assert report["hostNativeChecked"] is False
    assert report["lcsc"]["error"] == "offline_missing_lcsc"
    assert all("pull" not in c["argv"] for c in fake.calls)
    assert all(c["argv"][1] != "gen" for c in fake.calls)
    assert sleeps == []

    res = extpages.ensure_lcsc_available(
        EXE, out / "lib", _base_doc(), allow_online_lcsc=False, runner=fake
    )
    assert res == {
        "ok": False, "missing": ["C999999"], "pulled": [], "error": "offline_missing_lcsc",
    }
    assert fake.calls == []


def test_online_pull_two_parts_sleep_env_and_gen_flags(tmp_path, monkeypatch):
    design_path = _write_toml(tmp_path / "design.toml", _base_doc())
    answers = iter([["C100001", "C100002"], []])
    monkeypatch.setattr(extpages, "find_missing_lcsc", lambda lib, d: next(answers))
    fake = make_fake_runner()
    sleeps: list[float] = []
    out = tmp_path / "out_online"
    lib = out / "lib"
    report = extpages.run_pages_gen(
        design_path=design_path, out_dir=out, exe=EXE, allow_online_lcsc=True,
        runner=fake, sleep_fn=sleeps.append,
    )
    assert report["status"] == "generated_unverified_intent"
    pulls = [c for c in fake.calls if c["argv"][1:3] == ["lib", "pull"]]
    assert [c["argv"] for c in pulls] == [
        [EXE, "lib", "pull", "--lib", str(lib), "--no-3d", "C100001"],
        [EXE, "lib", "pull", "--lib", str(lib), "--no-3d", "C100002"],
    ]
    assert sleeps == [1.5]
    gens = [c for c in fake.calls if c["argv"][1] == "gen"]
    assert len(gens) == 1
    gargv = gens[0]["argv"]
    assert "--no-pour" in gargv
    assert gargv[gargv.index("--layout") + 1] == "pages"
    assert gens[0]["env"]["EASYEDATOOL_LIB"] == str(lib)
    assert pulls[0]["env"]["PYTHONDONTWRITEBYTECODE"] == "1"

    cfg_bytes = (out / "easyedatool.toml").read_bytes()
    assert not cfg_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in cfg_bytes
    assert b"path = \"" in cfg_bytes


def test_online_pull_rejects_malformed_c_number_without_subprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(extpages, "find_missing_lcsc", lambda lib, d: ["C12;whoami"])
    fake = make_fake_runner()
    res = extpages.ensure_lcsc_available(
        EXE, tmp_path / "lib", _base_doc(), allow_online_lcsc=True, runner=fake
    )
    assert res["ok"] is False
    assert fake.calls == []


def test_find_missing_lcsc_sqlite_readonly_and_error_fallback(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    doc = _base_doc()
    assert extpages.find_missing_lcsc(lib, doc) == ["C100001"]
    db = lib / "index.sqlite"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE mpn (lcsc TEXT, mpn TEXT)")
    conn.execute("INSERT INTO mpn VALUES (?, ?)", ("C100001", "AMS1117"))
    conn.commit()
    conn.close()
    assert extpages.find_missing_lcsc(lib, doc) == []
    doc["parts"].append({"ref": "R9", "lcsc": "C999", "group": "pwr"})
    assert extpages.find_missing_lcsc(lib, doc) == ["C999"]
    db.write_bytes(b"not a sqlite database")
    assert extpages.find_missing_lcsc(lib, doc) == ["C100001", "C999"]


# ---------------------------------------------------------------------------
# 3. compare_netlist_csv truth table & in-memory tampering
# ---------------------------------------------------------------------------

_EXPECTED_SPEC = {
    "schema": "boardwise-circuit-spec",
    "parts": [
        {"id": "J1"}, {"id": "C1"}, {"id": "C2"},
        {"id": "U1"}, {"id": "U2"}, {"id": "R1"},
    ],
    "nets": [
        {"name": "VIN", "members": ["J1.1", "C1.1", "U1.5"]},
        {"name": "GND", "members": ["C1.2", "U1.2", "U2.3"]},
        {"name": "3V3", "members": ["U1.4", "C2.1", "U2.1"]},
        {"name": "PWM_A", "members": ["U1.8", "R1.1"]},
        {"name": "NC_SIG", "members": ["U2.2"]},
    ],
    "nc": [{"pin": "U2.4"}],
}

_REF_MAP = {"J1": "J1", "C1": "C10", "C2": "C11", "U1": "U8", "U2": "U9", "R1": "R20"}


def _golden_rows() -> list[dict]:
    rev_members = {m: n["name"] for n in _EXPECTED_SPEC["nets"] for m in n["members"]}
    rows: list[dict] = []
    for src_pin, net in rev_members.items():
        pid, pin = src_pin.split(".", 1)
        des = _REF_MAP.get(pid, pid)
        rows.append({"Net": net, "Designator": des, "Pin": pin, "Pin Name": f"p{pin}"})
    # A foreign designator outside ref_map must not count as an extra pin on VIN.
    rows.append({"Net": "VIN", "Designator": "C999_OTHER", "Pin": "1", "Pin Name": "1"})
    return rows


def _csv_from(rows: list[dict], path: Path) -> Path:
    path.write_text(_rows_to_csv(rows), encoding="utf-8")
    return path


def test_compare_netlist_exact_with_ref_map_and_default(tmp_path):
    csv_path = _csv_from(_golden_rows(), tmp_path / "ok.csv")
    res = extpages.compare_netlist_csv(csv_path, _EXPECTED_SPEC, _REF_MAP)
    assert res["ok"] is True
    assert res["netExactCount"] == res["expectedNetCount"] == 5
    assert res["distinctNetsOk"] is True
    assert res["ncViolationCount"] == 0
    assert res["mismatches"] == {}
    assert res["duplicatePins"] == []

    # Default identity ref_map.
    rows = []
    for n in _EXPECTED_SPEC["nets"]:
        for m in n["members"]:
            pid, pin = m.split(".", 1)
            rows.append({"Net": n["name"], "Designator": pid, "Pin": pin, "Pin Name": pin})
    ident_csv = _csv_from(rows, tmp_path / "ident.csv")
    assert extpages.compare_netlist_csv(ident_csv, _EXPECTED_SPEC)["ok"] is True


def test_compare_netlist_four_tamperings_all_detected(tmp_path):
    # (a) Move one pin to another net.
    rows = [dict(r) for r in _golden_rows()]
    for r in rows:
        if r["Designator"] == _REF_MAP["J1"] and r["Pin"] == "1":
            r["Net"] = "GND"
    res_a = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "a.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_a["ok"] is False
    assert res_a["netExactCount"] < 5

    # (b1) Swap one pin each between two nets (partition mismatch).
    rows = [dict(r) for r in _golden_rows()]
    for r in rows:
        if r["Designator"] == _REF_MAP["U1"] and r["Pin"] == "5":
            r["Net"] = "3V3"
        elif r["Designator"] == _REF_MAP["U1"] and r["Pin"] == "4":
            r["Net"] = "VIN"
    res_swap = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "swap.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_swap["ok"] is False
    assert res_swap["netExactCount"] < 5

    # (b2) Merge net 3V3 into VIN -> cross-net short detected by distinctNetsOk.
    rows = [dict(r) for r in _golden_rows()]
    for r in rows:
        if r["Net"] == "3V3":
            r["Net"] = "VIN"
    res_b = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "short.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_b["distinctNetsOk"] is False
    assert res_b["ok"] is False

    # (c) NC pin attached into a business net.
    rows = [dict(r) for r in _golden_rows()]
    rows.append({"Net": "PWM_A", "Designator": _REF_MAP["U2"], "Pin": "4", "Pin Name": "NC"})
    res_c = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "c.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_c["ncViolationCount"] == 1
    assert res_c["ok"] is False

    # (d) Delete one pin row from CSV -> missingInCsv.
    rows = [
        r for r in _golden_rows()
        if not (r["Designator"] == _REF_MAP["C1"] and r["Pin"] == "1")
    ]
    res_d = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "d.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_d["ok"] is False
    assert "C1.1" in res_d["mismatches"]["VIN"]["missing"]

    # Bonus: duplicate pin rows rejected.
    rows = _golden_rows()
    rows.append(dict(rows[0]))
    res_dup = extpages.compare_netlist_csv(_csv_from(rows, tmp_path / "dup.csv"), _EXPECTED_SPEC, _REF_MAP)
    assert res_dup["duplicatePins"]
    assert res_dup["ok"] is False


# ---------------------------------------------------------------------------
# 4. gen receipt parsing
# ---------------------------------------------------------------------------

def test_parse_gen_summary_real_stdout():
    s = extpages.parse_gen_summary(GEN_STDOUT)
    assert s["partCount"] == 4
    assert s["sheetCount"] == 1
    assert s["outOfFrame"] == 0
    assert s["titleBarHits"] == 0
    assert s["overlaps"] == 0
    assert s["ercFatal"] == 0
    assert s["ercError"] == 0
    assert s["ercWarn"] == 1
    assert s["ercInfo"] == 0
    empty = extpages.parse_gen_summary("unrecognized output")
    assert set(empty) == set(s)
    assert all(v is None for v in empty.values())


# ---------------------------------------------------------------------------
# 5. Full run_pages_gen & CLI entry with fake runner
# ---------------------------------------------------------------------------

def _cli_expect_and_csv(tmp_path: Path) -> tuple[Path, str]:
    spec = {
        "parts": [{"id": "U1"}, {"id": "C1"}],
        "nets": [
            {"name": "VIN", "members": ["C1.1", "U1.3"]},
            {"name": "GND", "members": ["C1.2", "U1.2"]},
        ],
        "nc": [{"pin": "U1.4"}],
    }
    expect_path = tmp_path / "expect.json"
    expect_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    rows = [
        {"Net": "VIN", "Designator": "C1", "Pin": "1", "Pin Name": "1"},
        {"Net": "VIN", "Designator": "U1", "Pin": "3", "Pin Name": "IN"},
        {"Net": "GND", "Designator": "C1", "Pin": "2", "Pin Name": "2"},
        {"Net": "GND", "Designator": "U1", "Pin": "2", "Pin Name": "GND"},
    ]
    return expect_path, _rows_to_csv(rows)


def test_run_pages_gen_full_report_and_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(extpages, "find_missing_lcsc", lambda lib, d: [])
    design_path = _write_toml(tmp_path / "design.toml", _base_doc())
    expect_path, good_csv = _cli_expect_and_csv(tmp_path)
    seed = tmp_path / "seed_lib"
    seed.mkdir()
    (seed / "marker.txt").write_text("seed", encoding="utf-8")
    out = tmp_path / "full_out"
    fake = make_fake_runner(csv_text=good_csv)
    report = extpages.run_pages_gen(
        design_path=design_path, out_dir=out, exe=EXE, seed_lib=seed,
        expect_path=expect_path, runner=fake, sleep_fn=lambda s: None,
    )
    assert report["status"] == "netlist_verified"
    assert report["hostNativeChecked"] is False
    assert report["designName"] == "LdoSmoke"
    assert report["renders"] and all(r["exists"] and r["sha256"] for r in report["renders"])
    assert (out / "lib" / "marker.txt").is_file()
    saved = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert saved["status"] == "netlist_verified"
    assert saved["electrical"]["ok"] is True
    elec = json.loads((out / "checks" / "electrical_check.json").read_text(encoding="utf-8"))
    assert elec["netExactCount"] == 2

    # Without expect_path status stays explicitly unverified intent.
    fake2 = make_fake_runner(csv_text=good_csv)
    rep2 = extpages.run_pages_gen(
        design_path=design_path, out_dir=tmp_path / "no_expect_out", exe=EXE, runner=fake2,
    )
    assert rep2["status"] == "generated_unverified_intent"
    assert rep2["hostNativeChecked"] is False


def test_cli_pages_gen_exit_codes_and_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(extpages, "find_missing_lcsc", lambda lib, d: [])
    design_path = _write_toml(tmp_path / "design.toml", _base_doc())
    expect_path, good_csv = _cli_expect_and_csv(tmp_path)
    orig_run = extpages.run_pages_gen

    fake_ok = make_fake_runner(csv_text=good_csv)
    monkeypatch.setattr(
        extpages, "run_pages_gen",
        lambda **kw: orig_run(**kw, runner=fake_ok, sleep_fn=lambda s: None),
    )
    rc = cli.main([
        "draw", "pages-gen", str(design_path), "--out", str(tmp_path / "cli_ok"),
        "--exe", EXE, "--expect", str(expect_path), "--json",
    ])
    assert rc == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["status"] == "netlist_verified"
    assert out_json["hostNativeChecked"] is False

    # Mismatch -> exit 1.
    bad_csv = good_csv.replace("GND,U1,2", "VIN,U1,2")
    fake_bad = make_fake_runner(csv_text=bad_csv)
    monkeypatch.setattr(
        extpages, "run_pages_gen",
        lambda **kw: orig_run(**kw, runner=fake_bad, sleep_fn=lambda s: None),
    )
    rc = cli.main([
        "draw", "pages-gen", str(design_path), "--out", str(tmp_path / "cli_bad"),
        "--exe", EXE, "--expect", str(expect_path), "--json",
    ])
    assert rc == 1
    assert json.loads(capsys.readouterr().out)["status"] == "netlist_mismatch"

    # Contract refusal -> exit 2 and zero external calls.
    before = len(fake_bad.calls)
    rc = cli.main([
        "draw", "pages-gen", str(design_path), "--out", str(tmp_path),
        "--exe", EXE, "--json",
    ])
    assert rc == 2
    assert json.loads(capsys.readouterr().out)["status"] == "refused"
    assert len(fake_bad.calls) == before

    # Human-readable summary without --json -> exit 0.
    monkeypatch.setattr(
        extpages, "run_pages_gen",
        lambda **kw: orig_run(**kw, runner=make_fake_runner(csv_text=good_csv), sleep_fn=lambda s: None),
    )
    rc = cli.main([
        "draw", "pages-gen", str(design_path), "--out", str(tmp_path / "cli_human"),
        "--exe", EXE, "--expect", str(expect_path),
    ])
    human = capsys.readouterr().out
    assert rc == 0
    assert "netlist_verified" in human and "report.json" in human

    # Missing --exe without env var -> parser error (SystemExit 2).
    monkeypatch.delenv("BOARDWISE_EASYEDA_TOOL_EXE", raising=False)
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["draw", "pages-gen", str(design_path), "--out", str(tmp_path / "cli_noexe")])
    assert exc_info.value.code == 2
