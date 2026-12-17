"""717K-K6B replay: project real ``module_plan`` delivery wires through svgpreview.

The script is read-only for production inputs and never contacts an editor,
bridge or daemon.  For T0 and T1 it compiles the frozen K1 inputs, calls the
production ``drawapply.module_plan`` with ``keep_names``, the C21190/C1590 LCSC
mapping and the real page box, then hands the returned ``change.draw_wires`` to
the production ``svgpreview.render_svg`` / ``write_preview`` as the optional
``delivery_wires``.  It writes ``k6-review.json`` and the T0/T1 diagnostic
renders plus ``renders/k6/manifest.json``.  T3's ``module_plan`` refusal is
captured verbatim and never bypassed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

EVIDENCE_DIR = Path(__file__).resolve().parent
K1_REPLAY_PATH = EVIDENCE_DIR / "k1_replay.py"
K5_REVIEW_PATH = EVIDENCE_DIR / "k5-review.json"
SVGPREVIEW_PATH = SRC / "boardwise" / "engines" / "svgpreview.py"
DRAWCOMPILER_PATH = SRC / "boardwise" / "engines" / "drawcompiler.py"
DRAWAPPLY_PATH = SRC / "boardwise" / "engines" / "drawapply.py"
TEST_PATH = ROOT / "tests" / "test_717k_rc_mechanism_experiment.py"
REVIEW_PATH = EVIDENCE_DIR / "k6-review.json"
RENDERS_DIR = EVIDENCE_DIR / "renders" / "k6"

SCHEMA = "boardwise.717k-k6-review/1"
RENDER_SCHEMA = "boardwise.717k-k6-renders/1"
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
ARMS = ("t0", "t1")
T3_ARM = "t3"
PAGE_BOX = (0.0, 0.0, 1170.0, 825.0)
RENDER_SCALE = 4.0
LCSC_BY_PART = {
    "R1": "C21190",
    "R2": "C21190",
    "C1": "C1590",
    "C2": "C1590",
    "J1": "synthetic-interface",
}
LIMITATIONS = [
    "synthetic/offline diagnostic preview only; no native symbol art",
    "host text anchors are not calibrated and rasterizer uses offline Arial",
    "no native editor apply/save/read-back was performed",
    "delivery projection shows the supplied module_plan draw_wires; it does not "
    "repair T3's native-off-carrier refusal or other K5 visual rejections",
    "independent visual review is not a signature by the implementer",
]


def _load_k1():
    name = "boardwise_717k_k1_replay_for_k6"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, K1_REPLAY_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


k1 = _load_k1()

from boardwise.core.changeplan import PlanDrawWire  # noqa: E402
from boardwise.core.layoutplan import LayoutLabel, LayoutPlan  # noqa: E402
from boardwise.engines import drawapply as da  # noqa: E402
from boardwise.engines import svgpreview as sp  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _point_list(points: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[float(point[0]), float(point[1])] for point in points]


def _wire_record(wire: Any) -> dict[str, Any]:
    return {
        "net": str(wire.net),
        "points": _point_list(wire.points),
        "fromPin": str(getattr(wire, "from_pin", "")),
        "purpose": str(getattr(wire, "purpose", "")),
    }


def module_plan_for(arm: str, book: Mapping[str, Any] | None = None):
    book = book if book is not None else k1.load_profiles()
    loaded, result = k1.compile_arm(arm, book)
    if not result.candidates:
        raise RuntimeError(f"{arm}: no compiled candidate for module_plan")
    plan = result.candidates[0]
    change = da.module_plan(
        plan,
        loaded["circuit"],
        loaded["presentation"],
        book,
        keep_names=True,
        lcsc_by_part=dict(LCSC_BY_PART),
        page_box=PAGE_BOX,
    )
    return loaded, result, plan, change


def compile_delivery(book: Mapping[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    book = book if book is not None else k1.load_profiles()
    out: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        loaded, result, plan, change = module_plan_for(arm, book)
        out[arm] = {
            "loaded": loaded,
            "result": result,
            "plan": plan,
            "change": change,
            "wires": list(change.change.draw_wires),
        }
    return out


def svg_facts(svg_text: str, net: str = "HOST_OUT") -> dict[str, Any]:
    root = ET.fromstring(svg_text)
    ns = "{http://www.w3.org/2000/svg}"
    delivery_polylines: list[dict[str, Any]] = []
    net_texts: list[dict[str, Any]] = []
    label_rects: list[dict[str, Any]] = []
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        tag = element.tag.removeprefix(ns)
        if tag == "polyline" and element.get("data-delivery-wire"):
            delivery_polylines.append({
                "net": element.get("data-delivery-wire"),
                "points": element.get("points"),
            })
        if tag == "text" and (element.text or "") == net:
            net_texts.append({
                key: element.get(key)
                for key in ("x", "y", "fill", "text-anchor", "font-size")
            })
        if tag == "rect" and element.get("stroke") == "#1d4ed8":
            label_rects.append({
                key: element.get(key)
                for key in ("x", "y", "width", "height")
            })
    return {
        "deliveryPolylines": delivery_polylines,
        "hostOutTexts": net_texts,
        "labelRects": label_rects,
        "canvas": {
            key: root.get(key) for key in ("width", "height", "viewBox")
        },
    }


def t3_rejection(book: Mapping[str, Any] | None = None) -> dict[str, Any]:
    book = book if book is not None else k1.load_profiles()
    loaded, result = k1.compile_arm(T3_ARM, book)
    if not result.candidates:
        raise RuntimeError("t3: no compiled candidate; cannot reproduce module_plan refusal")
    plan = result.candidates[0]
    try:
        da.module_plan(
            plan,
            loaded["circuit"],
            loaded["presentation"],
            book,
            keep_names=True,
            lcsc_by_part=dict(LCSC_BY_PART),
            page_box=PAGE_BOX,
        )
    except da.DrawPlanError as exc:
        return {
            "arm": T3_ARM,
            "status": "rejected",
            "errorType": type(exc).__name__,
            "message": str(exc),
            "planGeometrySha256": plan.geometry_sha256(),
        }
    change = da.module_plan(
        plan,
        loaded["circuit"],
        loaded["presentation"],
        book,
        keep_names=True,
        lcsc_by_part=dict(LCSC_BY_PART),
        page_box=PAGE_BOX,
    )
    return {
        "arm": T3_ARM,
        "status": "accepted",
        "errorType": None,
        "message": "",
        "planGeometrySha256": plan.geometry_sha256(),
        "changeKind": change.change.kind,
        "drawWireCount": len(change.change.draw_wires),
        "attributeMoveCount": len(change.change.attribute_moves),
    }


def _arm_review(arm: str, entry: Mapping[str, Any], book: Mapping[str, Any]) -> dict[str, Any]:
    plan = entry["plan"]
    wires = entry["wires"]
    label = next((item for item in plan.labels if item.net == "HOST_OUT"), None)
    if label is None:
        raise RuntimeError(f"{arm}: HOST_OUT label missing from LayoutPlan")
    host_wires = [wire for wire in wires if wire.net == "HOST_OUT"]
    if len(host_wires) != 1:
        raise RuntimeError(f"{arm}: expected one delivered HOST_OUT wire, got {len(host_wires)}")
    host_wire = host_wires[0]
    plan_before = json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True)
    extras = sp._delivery_carriers(plan, wires)
    rows = sp._label_carrier_row(plan, label, wires)
    default_svg = sp.render_svg(plan, book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE)
    delivery_svg = sp.render_svg(
        plan, book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE,
        delivery_wires=wires,
    )
    dedupe_svg = sp.render_svg(
        plan, book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE,
        delivery_wires=[*wires, *wires, host_wire],
    )
    plan_after = json.dumps(plan.to_jsonable(), ensure_ascii=False, sort_keys=True)
    k5_svg_path = EVIDENCE_DIR / "renders" / arm / f"{arm}-preferred.svg"
    k5_match = k5_svg_path.is_file() and k5_svg_path.read_text(encoding="utf-8") == default_svg
    return {
        "planGeometrySha256": plan.geometry_sha256(),
        "suppliedDeliveryWireCount": len(wires),
        "projectedDeliveryWireCount": len(extras),
        "duplicateDeliveryWireCount": len(wires) - len(extras),
        "projectedDeliveryWires": [
            {"net": net, "points": _point_list(points)} for net, points in extras
        ],
        "hostOutWire": _wire_record(host_wire),
        "hostOutLabel": {
            "net": label.net,
            "text": label.text,
            "x": float(label.x),
            "y": float(label.y),
            "rowModel": getattr(label, "row_model", "anchored"),
            "staticBox": [float(value) for value in label.bbox],
        },
        "hostOutRows": [
            {
                "box": [float(value) for value in row.box],
                "axis": row.axis,
                "run": _point_list(row.run),
                "horizontal": row.horizontal,
            }
            for row in rows
        ],
        "deliverySvg": {
            "sha256": _text_sha256(delivery_svg),
            "bytes": len(delivery_svg.encode("utf-8")),
            "facts": svg_facts(delivery_svg),
        },
        "defaultSvg": {
            "sha256": _text_sha256(default_svg),
            "bytes": len(default_svg.encode("utf-8")),
            "matchesK5SavedSvg": k5_match,
            "k5SavedSvg": (
                f"renders/{arm}/{arm}-preferred.svg" if k5_svg_path.is_file() else None
            ),
        },
        "dedupeRenderEqualsDelivery": dedupe_svg == delivery_svg,
        "layoutPlanUnchanged": plan_before == plan_after,
    }


def contract_checks(book: Mapping[str, Any], arms: Mapping[str, Any]) -> dict[str, Any]:
    wire = PlanDrawWire(net="HOST_OUT", points=[(355.0, 715.0), (365.0, 715.0)])

    def label(model: str) -> LayoutLabel:
        return LayoutLabel(
            net="HOST_OUT", text="HOST_OUT", bbox=(481.5, 710.5, 544.5, 719.5),
            x=355.0, y=715.0, row_model=model,
        )

    centered_plan = LayoutPlan(labels=[label("centered")])
    anchored_plan = LayoutPlan(labels=[label("anchored")])
    centered_rows = sp._label_carrier_row(centered_plan, centered_plan.labels[0], [wire])
    anchored_rows = sp._label_carrier_row(anchored_plan, anchored_plan.labels[0], [wire])
    stub = da._StubRun(
        points=((355.0, 715.0), (365.0, 715.0)), side=(0.0, 0.0), shape="", family="",
    )
    expected_box = da._stub_name_row(stub, "HOST_OUT", "centered")
    centered_ok = (
        len(centered_rows) == 1
        and len(anchored_rows) == 1
        and tuple(centered_rows[0].box) == tuple(expected_box)
        and tuple(centered_rows[0].box) != tuple(anchored_rows[0].box)
    )

    invalid: list[dict[str, str]] = []
    bad_inputs = [
        ("empty-net", PlanDrawWire(net="", points=[(355.0, 715.0), (365.0, 715.0)])),
        ("one-point", PlanDrawWire(net="HOST_OUT", points=[(355.0, 715.0)])),
        ("non-finite", PlanDrawWire(net="HOST_OUT", points=[(355.0, 715.0), (float("nan"), 715.0)])),
    ]
    for case, bad in bad_inputs:
        try:
            sp.render_svg(
                anchored_plan, book, page_box=PAGE_BOX, title="", scale=1.0,
                delivery_wires=[bad],
            )
        except ValueError as exc:
            invalid.append({"case": case, "error": str(exc)})
        else:
            raise RuntimeError(f"invalid delivery wire accepted: {case}")

    far = PlanDrawWire(net="HOST_OUT", points=[(2000.0, 2000.0), (2010.0, 2000.0)])
    base_plan = LayoutPlan()
    bare_box = sp._content_box(base_plan, book)
    empty_delivery_box = sp._content_box(base_plan, book, delivery_wires=[wire])
    unsupplied_box = sp._content_box(base_plan, book, delivery_wires=[far])
    frame_ok = (
        tuple(bare_box) == (-40.0, -40.0, 40.0, 40.0)
        and tuple(empty_delivery_box) == (315.0, 675.0, 405.0, 755.0)
        and unsupplied_box[2] == 2050.0
        and unsupplied_box[3] == 2040.0
    )
    no_page_svg = sp.render_svg(
        base_plan, book, page_box=None, title="", scale=1.0, delivery_wires=[wire],
    )
    return {
        "centeredReusesStubNameRow": centered_ok,
        "centeredBox": [float(v) for v in centered_rows[0].box],
        "anchoredBox": [float(v) for v in anchored_rows[0].box],
        "expectedStubNameRowBox": [float(v) for v in expected_box],
        "invalidInputsRejected": invalid,
        "noPageBoxFrameIncludesDeliveryWire": frame_ok,
        "bareFrameBox": [float(v) for v in bare_box],
        "frameBoxWithDeliveryWire": [float(v) for v in empty_delivery_box],
        "farDeliveryWireFrameBox": [float(v) for v in unsupplied_box],
        "noPageBoxRenderFacts": svg_facts(no_page_svg),
    }


def build_review(
    book: Mapping[str, Any] | None = None,
    compiled: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    book = book if book is not None else k1.load_profiles()
    compiled = compiled if compiled is not None else compile_delivery(book)
    arms = {arm: _arm_review(arm, compiled[arm], book) for arm in ARMS}
    t3 = t3_rejection(book)
    return {
        "schema": SCHEMA,
        "baseline": {
            "head": BASELINE_HEAD,
            "svgpreviewSha256": file_sha256(SVGPREVIEW_PATH),
            "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
            "drawapplySha256": file_sha256(DRAWAPPLY_PATH),
            "testFileSha256": file_sha256(TEST_PATH),
            "k1ReplaySha256": file_sha256(K1_REPLAY_PATH),
            "k5ReviewSha256": (
                file_sha256(K5_REVIEW_PATH) if K5_REVIEW_PATH.is_file() else None
            ),
        },
        "method": (
            "K1 frozen inputs -> drawcompiler.compile (via k1.compile_arm) -> "
            "drawapply.module_plan(keep_names=True, lcsc_by_part=C21190/C1590/J1, "
            "page_box=(0,0,1170,825)) -> change.draw_wires -> "
            "svgpreview.render_svg(..., delivery_wires=draw_wires)"
        ),
        "arms": arms,
        "t3": t3,
        "contractChecks": contract_checks(book, arms),
        "limitations": LIMITATIONS,
    }


def build_delivery_svg(entry: Mapping[str, Any], book: Mapping[str, Any]) -> str:
    return sp.render_svg(
        entry["plan"], book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE,
        delivery_wires=entry["wires"],
    )


def render_delivery(
    compiled: Mapping[str, Mapping[str, Any]],
    book: Mapping[str, Any],
    review: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write per-arm diagnostic SVG/PNG/wires JSON and the renders manifest."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer

    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication([])
    loaded_fonts: list[str] = []
    for name in ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"):
        font_path = Path("C:/Windows/Fonts") / name
        assert font_path.is_file(), f"missing Arial font file {font_path}"
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        assert font_id >= 0, f"Qt could not load {font_path}"
        loaded_fonts.append(str(font_path))
    app.setFont(QFont("Arial"))
    width = int(round((PAGE_BOX[2] - PAGE_BOX[0]) * RENDER_SCALE))
    height = int(round((PAGE_BOX[3] - PAGE_BOX[1]) * RENDER_SCALE))
    arms: dict[str, Any] = {}
    for arm in ARMS:
        entry = compiled[arm]
        plan = entry["plan"]
        wires = entry["wires"]
        arm_dir = RENDERS_DIR / arm
        arm_dir.mkdir(parents=True, exist_ok=True)
        wires_path = arm_dir / f"{arm}-delivery-wires.json"
        wires_payload = {
            "arm": arm,
            "planGeometrySha256": plan.geometry_sha256(),
            "suppliedDeliveryWires": [_wire_record(wire) for wire in wires],
            "projectedDeliveryWires": [
                {"net": net, "points": _point_list(points)}
                for net, points in sp._delivery_carriers(plan, wires)
            ],
        }
        wires_path.write_text(
            json.dumps(wires_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        svg_path = arm_dir / f"{arm}-delivery.svg"
        png_path = arm_dir / f"{arm}-delivery.png"
        sp.write_preview(
            svg_path, plan, book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE,
            delivery_wires=wires,
        )
        fresh_svg = build_delivery_svg(entry, book)
        assert svg_path.read_text(encoding="utf-8") == fresh_svg
        facts = svg_facts(fresh_svg)
        renderer = QSvgRenderer(str(svg_path))
        assert renderer.isValid(), f"QSvgRenderer rejected {svg_path}"
        image = QImage(QSize(width, height), QImage.Format.Format_ARGB32)
        assert not image.isNull()
        image.fill(0xFFFFFFFF)
        painter = QPainter(image)
        try:
            renderer.render(painter)
        finally:
            painter.end()
        assert image.save(str(png_path)), f"Qt failed to save {png_path}"
        assert png_path.is_file() and png_path.stat().st_size > 0
        host_wire = next(wire for wire in wires if wire.net == "HOST_OUT")
        host_label = next(item for item in plan.labels if item.net == "HOST_OUT")
        host_rows = sp._label_carrier_row(plan, host_label, wires)
        arms[arm] = {
            "planGeometrySha256": plan.geometry_sha256(),
            "suppliedDeliveryWireCount": len(wires),
            "projectedDeliveryWireCount": len(sp._delivery_carriers(plan, wires)),
            "hostOutWire": _wire_record(host_wire),
            "hostOutRow": (
                {
                    "box": [float(v) for v in host_rows[0].box],
                    "axis": host_rows[0].axis,
                    "run": _point_list(host_rows[0].run),
                }
                if host_rows else None
            ),
            "svgFacts": facts,
            "files": {
                "svg": {
                    "path": f"{arm}/{svg_path.name}",
                    "sha256": file_sha256(svg_path),
                    "bytes": svg_path.stat().st_size,
                },
                "png": {
                    "path": f"{arm}/{png_path.name}",
                    "sha256": file_sha256(png_path),
                    "bytes": png_path.stat().st_size,
                    "width": width,
                    "height": height,
                },
                "wires": {
                    "path": f"{arm}/{wires_path.name}",
                    "sha256": file_sha256(wires_path),
                    "bytes": wires_path.stat().st_size,
                },
            },
        }
    manifest: dict[str, Any] = {
        "schema": RENDER_SCHEMA,
        "diagnosticOnly": True,
        "status": "diagnostic-preview-unverified",
        "warning": (
            "synthetic/offline diagnostic preview of real module_plan delivery "
            "wires; native symbol art, calibrated text anchors and native editor "
            "write-back/read-back are not verified; T3 refusal remains"
        ),
        "renderSettings": {
            "svgWriter": "boardwise.engines.svgpreview.write_preview",
            "svgRenderer": "boardwise.engines.svgpreview.render_svg",
            "deliveryOption": "delivery_wires=module_plan.change.draw_wires",
            "rasterizer": "PyQt6 QSvgRenderer on QImage ARGB32 via QPainter",
            "qtPlatform": "offscreen",
            "fontFamily": "Arial",
            "loadedFontFiles": loaded_fonts,
            "pageBox": list(PAGE_BOX),
            "scale": RENDER_SCALE,
            "pixelSize": [width, height],
            "background": "#FFFFFFFF",
        },
        "arms": arms,
        "limitations": LIMITATIONS,
    }
    if review is not None:
        manifest["t3Rejection"] = review["t3"]
    (RENDERS_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    book = k1.load_profiles()
    compiled = compile_delivery(book)
    review = build_review(book, compiled)
    REVIEW_PATH.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    manifest = render_delivery(compiled, book, review=review)
    print(f"review: {REVIEW_PATH}")
    print(f"renders: {RENDERS_DIR / 'manifest.json'}")
    for arm in ARMS:
        row = review["arms"][arm]
        facts = row["deliverySvg"]["facts"]
        print(
            f"{arm}: plan={row['planGeometrySha256'][:12]} "
            f"supplied={row['suppliedDeliveryWireCount']} "
            f"projected={row['projectedDeliveryWireCount']} "
            f"hostOutWire={row['hostOutWire']['points']} "
            f"rowBox={row['hostOutRows'][0]['box']} "
            f"polyline={facts['deliveryPolylines'][0]['points']} "
            f"defaultMatchesK5={row['defaultSvg']['matchesK5SavedSvg']} "
            f"dedupe={row['dedupeRenderEqualsDelivery']} "
            f"planUnchanged={row['layoutPlanUnchanged']}"
        )
    print(
        f"t3: status={review['t3']['status']} type={review['t3']['errorType']} "
        f"message={review['t3']['message']}"
    )
    checks = review["contractChecks"]
    print(
        "checks: centeredReusesStubNameRow="
        f"{checks['centeredReusesStubNameRow']} "
        f"noPageBoxFrameIncludesDeliveryWire={checks['noPageBoxFrameIncludesDeliveryWire']} "
        f"invalidRejected={len(checks['invalidInputsRejected'])} "
        f"manifestArms={sorted(manifest['arms'])}"
    )


if __name__ == "__main__":
    main()
