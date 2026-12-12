"""A schematic archive needs a complete page map, not a guessed ZIP position."""

import base64
import copy
import hashlib
import io
import json
import stat
import struct
import zipfile
import zlib
from types import SimpleNamespace

import pytest

from boardwise import cli, lceda_cli as adapter
from test_lceda_cli_surface import _envelope, _identity_value, _install_tree


NAMES = ("P1", "P10", "P11", "P12", "A_B+13", "P15", "P16")
ORDER = (6, 4, 3, 2, 7, 1, 5)


def _png(index):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (
        adapter.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes((0, index, 2, 3)))) + chunk(b"IEND", b"")
    )


def _members(names=NAMES):
    return [(f"Private_SecretRoot_{i}-{names[i-1]}_2026-12-12.png", _png(i)) for i in ORDER]


def _zip(members, compression=zipfile.ZIP_STORED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        for path, data in members:
            archive.writestr(path, data)
    return stream.getvalue()


def _value(data=None, *, names=NAMES, focus=6):
    if data is None:
        data = _zip(_members(names))
    page = f"page-{focus}"
    value = _identity_value(page=page, page_type="schematic")
    meta = {
        "project": "project-1", "parent": "parent-id", "schematic": "SecretRoot",
        "focus": page, "document": page,
        "pages": [{"uuid": f"page-{i}", "name": name} for i, name in enumerate(names, 1)],
    }
    value["payload"] = {
        "name": "Private.zip", "bytes": len(data), "base64": base64.b64encode(data).decode(),
        "before": meta, "after": copy.deepcopy(meta),
    }
    return value


def _render(value, *, project="project-1", page="page-6"):
    reply = SimpleNamespace(stdout=_envelope(value).encode(), stderr=b"", returncode=0)
    return adapter.collect_schematic_render_evidence(
        "fake", "session", cli_version="4.1.123", expected_project_uuid=project,
        expected_page_uuid=page, runner=lambda *_: reply,
    )


def _assert_refused(result):
    assert result["error"]["code"] == "UNSUPPORTED_ARCHIVE"
    assert result["error"]["detail"]["reason"]
    assert result["unsupported"] == ["zip"]
    assert not result["coverage"]["complete"] and not result["coverage"]["available"]
    assert result["payload"] is result["payloadSha256"] is None
    assert "artifactBase64" not in result and "archive" not in result
    assert "moved to the local artifact" not in result["transport"]["stdoutRedacted"]
    assert "Private" not in json.dumps(result) and "SecretRoot" not in json.dumps(result)


@pytest.mark.parametrize("focus", [6, 1, 2, 7])
def test_render_zip_uses_focused_uuid_not_directory_order(focus):
    data = _zip(_members())
    value = _value(data, focus=focus)
    value["payload"]["name"] = "not-an-archive.png"  # ZIP signature wins
    value["payload"]["sha256"] = hashlib.sha256(data).hexdigest()
    result = _render(value, page=f"page-{focus}")
    assert result["error"] is None and result["coverage"]["complete"]
    assert base64.b64decode(result.pop("artifactBase64")) == _png(focus)
    assert result["payload"] == {
        "name": "schematic.png", "mediaType": "image/png", "bytes": len(_png(focus)),
        "sha256": hashlib.sha256(_png(focus)).hexdigest(),
    }
    assert result["payloadSha256"] == adapter.payload_sha256(result["payload"])
    assert result["archive"] == {
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "pageCount": 7, "focusIndex": focus, "method": "schematic-page-name-and-index/v1",
    }
    text = json.dumps(result)
    assert "stdoutBase64" not in text and value["payload"]["base64"] not in text
    assert not any(x in text for x in ("Private", "SecretRoot", "parent-id", "A_B+13", "P15"))


@pytest.mark.parametrize("old,new", [
    ("_1-P1_", "_2-P1_"), ("_1-P1_", "_1-P10_"), ("_1-P1_", "_01-P1_"),
    ("SecretRoot", "AnotherRoot"), ("Private", "another"), ("2026-12-12", "2026-12-11"),
    ("Private", "../Private"), ("Private", "folder\\Private"), ("Private", "C:Private"),
    (".png", ".jpg"),
])
def test_render_zip_rejects_nonfocus_mapping_conflict(old, new):
    members = _members()
    name, image = members[5]
    assert old in name
    members[5] = name.replace(old, new), image
    _assert_refused(_render(_value(_zip(members))))


@pytest.mark.parametrize("key", ["focus", "document", "parent", "project", "schematic", "pages"])
def test_render_zip_rejects_snapshot_drift(key):
    value = _value()
    after = value["payload"]["after"]
    after[key] = list(reversed(after[key])) if key == "pages" else "changed"
    _assert_refused(_render(value))


@pytest.mark.parametrize("key", ["focus", "document", "project", "parent", "missing", "uuid"])
def test_render_zip_requires_bound_snapshot(key):
    value = _value()
    for side in ("before", "after"):
        snapshot = value["payload"][side]
        if key == "missing":
            del value["payload"][side]
        elif key == "uuid":
            snapshot["pages"][0]["uuid"] = "page-6"
        else:
            snapshot[key] = "" if key == "parent" else "another"
    _assert_refused(_render(value))


def test_render_zip_requires_exact_target_and_unique_names():
    _assert_refused(_render(_value(), project=None))
    _assert_refused(_render(_value(), page=None))
    _assert_refused(_render(_value(names=("P10", *NAMES[1:]))))
    value = _value()
    value["payload"]["sha256"] = "0" * 64
    _assert_refused(_render(value))


@pytest.mark.parametrize("missing", ["host", "cli"])
def test_render_zip_does_not_offer_artifact_on_incomplete_version(missing):
    value = _value()
    if missing == "host":
        value["hostVersion"] = None
    reply = SimpleNamespace(stdout=_envelope(value).encode(), stderr=b"", returncode=0)
    result = adapter.collect_schematic_render_evidence(
        "fake", "session", cli_version=None if missing == "cli" else "4.1.123",
        expected_project_uuid="project-1", expected_page_uuid="page-6", runner=lambda *_: reply,
    )
    _assert_refused(result)
    assert result["error"]["detail"]["reason"] == "missing-version"


@pytest.mark.parametrize("field,invalid", [
    ("documentUuid", None), ("documentType", True), ("documentType", 3),
])
def test_render_zip_requires_complete_outer_document(field, invalid):
    value = _value()
    value["identity"][field] = invalid
    _assert_refused(_render(value))


def test_render_zip_bounded_aggregate_inflation(monkeypatch):
    monkeypatch.setattr(adapter, "_RENDER_ZIP_MAX_DECODED", len(NAMES) * 4 - 1)
    result = _render(_value())
    _assert_refused(result)
    assert result["error"]["detail"]["reason"] == "archive-image-budget"


def test_render_zip_rejects_extra_missing_duplicate_and_nonregular():
    members = _members()
    _assert_refused(_render(_value(_zip(members[:-1]))))
    _assert_refused(_render(_value(_zip(members + [("extra.png", _png(8))]))))
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate = _zip([*members[:-1], members[0]])
    _assert_refused(_render(_value(duplicate)))
    link = zipfile.ZipInfo(members[0][0])
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    members[0] = link, members[0][1]
    _assert_refused(_render(_value(_zip(members))))


def test_render_zip_rejects_corrupt_members_archive_and_limits(monkeypatch):
    members = _members()
    data = _zip(members)
    _assert_refused(_render(_value(data[:-12])))
    _assert_refused(_render(_value(data + b"trailing")))
    _assert_refused(_render(_value(data.replace(_png(1), b"x" * len(_png(1))))))
    _assert_refused(_render(_value(_zip(members, zipfile.ZIP_DEFLATED))))
    for i in (0, 1):
        bad = members.copy()
        bad[i] = bad[i][0], adapter.PNG_SIGNATURE
        _assert_refused(_render(_value(_zip(bad))))
    monkeypatch.setattr(adapter, "_RENDER_ZIP_MAX_BYTES", len(data) - 1)
    _assert_refused(_render(_value(data)))


@pytest.mark.parametrize("valid", [True, False])
def test_render_zip_cli_only_writes_proven_png(tmp_path, monkeypatch, valid):
    exe = _install_tree(tmp_path / "official")
    out, receipt = tmp_path / "page.png", tmp_path / "render.json"
    calls = []
    value = _value()
    if not valid:
        value["payload"]["after"]["focus"] = "page-7"

    def runner(argv, timeout):
        calls.append(argv)
        reply = value if "getPngFile" in argv[5] else _identity_value(page="page-6", page_type="schematic")
        return SimpleNamespace(stdout=_envelope(reply), stderr="", returncode=0)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    args = [
        "lceda", "render", "schematic", "--cli", str(exe), "--session", "s",
        "--project", "project-1", "--page", "page-6", "--out", str(out), "--json", str(receipt),
    ]
    code = cli.main(args)
    text = receipt.read_text(encoding="utf-8")
    report = json.loads(text)
    assert len(calls) == 2 and "getCurrentSchematicInfo" in calls[1][5]
    assert not any(x in text for x in ("SecretRoot", "Private", "artifactBase64", value["payload"]["base64"]))
    if valid:
        assert code == 0 and out.read_bytes() == _png(6)
        assert report["artifact"]["sha256"] == hashlib.sha256(_png(6)).hexdigest()
        assert report["evidence"]["archive"]["focusIndex"] == 6
        assert cli.main(args) == 2 and len(calls) == 2 and out.read_bytes() == _png(6)
    else:
        assert code == 3 and not out.exists() and report["artifact"] is None
        _assert_refused(report["evidence"])
