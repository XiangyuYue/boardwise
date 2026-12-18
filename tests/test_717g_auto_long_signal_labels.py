from pathlib import Path
from types import SimpleNamespace

from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines.drawapply import load_library

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def test_generic_route_structure_trigger_has_no_mcu_names_or_thresholds():
    # Names, parts and coordinates are deliberately unrelated to the MCU page.
    def net(name, cls, members):
        return SimpleNamespace(id=name, cls=cls, members=tuple(members))

    nets = {
        "SIG_BENT": net("SIG_BENT", "signal", ["A.1", "B.2"]),
        "SIG_STRAIGHT": net("SIG_STRAIGHT", "signal", ["C.1", "D.2"]),
        "SIG_TWO_BENDS": net("SIG_TWO_BENDS", "signal", ["E.1", "F.2"]),
        "SIG_OBLIGATED": net("SIG_OBLIGATED", "signal", ["G.1", "H.2"]),
        "SIG_EXPLICIT": net("SIG_EXPLICIT", "signal", ["I.1", "J.2"]),
        "SIG_LABELED": net("SIG_LABELED", "signal", ["K.1", "L.2"]),
        "SIG_THREE": net("SIG_THREE", "signal", ["M.1", "N.2", "O.3"]),
        "RAIL": net("RAIL", "power", ["P.1", "Q.2"]),
        "RETURN": net("RETURN", "gnd", ["R.1", "S.2"]),
    }
    circuit = SimpleNamespace(net=lambda name: nets.get(name))

    def seg(name, *points):
        return SimpleNamespace(net=name, points=tuple(points))

    bent = ((0.0, 0.0), (0.0, 40.0), (60.0, 40.0), (60.0, 10.0), (90.0, 10.0))
    plan = SimpleNamespace(
        segments=[
            seg("SIG_BENT", *bent),
            seg("SIG_STRAIGHT", (0.0, 0.0), (80.0, 0.0)),
            seg("SIG_TWO_BENDS", (0.0, 0.0), (0.0, 30.0), (50.0, 30.0),
                (50.0, 60.0)),
            seg("SIG_OBLIGATED", *bent),
            seg("SIG_EXPLICIT", *bent),
            seg("SIG_LABELED", *bent),
            seg("SIG_THREE", *bent),
            seg("RAIL", *bent),
            seg("RETURN", *bent),
        ],
        labels=[SimpleNamespace(net="SIG_LABELED")],
        power_symbols=[],
    )
    result = SimpleNamespace(
        candidates=[plan],
        grammar=SimpleNamespace(obligations=[
            SimpleNamespace(kind=dc.DIRECT_WIRE, nets=("SIG_OBLIGATED",)),
        ]),
    )
    presentation = SimpleNamespace(
        local_label_obligations=[SimpleNamespace(nets=["SIG_EXPLICIT"])],
        direct_wiring_obligations=[],
    )
    # S-09's own upper limit is the only boundary: 0/1/2 bends stay wires.
    assert dc.S09_MAX_ROUTE_BENDS == 2
    assert dc._route_bend_count(((0.0, 0.0),)) == 0
    assert dc._route_bend_count(((0.0, 0.0), (10.0, 0.0), (20.0, 0.0))) == 0
    assert dc._route_bend_count(
        ((0.0, 0.0), (0.0, 20.0), (20.0, 20.0))) == 1
    assert dc._route_bend_count(
        ((0.0, 0.0), (0.0, 20.0), (20.0, 20.0), (20.0, 40.0))) == 2
    assert dc._route_bend_count(bent) == 3
    targets = dc._auto_local_label_targets(result, circuit, presentation)
    assert [item["net"] for item in targets] == ["SIG_BENT"]
    assert targets[0]["bends"] == 3
    assert targets[0]["members"] == ("A.1", "B.2")


def test_generic_lateral_lead_rejects_foreign_pin_wall_horizontal_leg():
    # No MCU part names, net names or coordinates: one generic two-pin
    # placement, a generic flag profile and a rightward-only anchor preference.
    # Every rightward lateral candidate's middle horizontal leg (y=5) crosses
    # the foreign pin's drawn vertical lead at x=42.5; the own pin is exempt.
    flag_profile = load_library(FIXTURE)["PWR-OUT"]
    own = SymbolProfile(
        symbol_ref="TL", title="TL", body=(-10.0, -10.0, 10.0, 10.0),
        pins=[SymbolPin(number="1", tip=(40.0, 0.0), name="1",
                        direction="up", length=5.0)],
    )
    foreign = SymbolProfile(
        symbol_ref="TF", title="TF", body=(-5.0, -10.0, 5.0, 20.0),
        pins=[SymbolPin(number="2", tip=(42.5, 0.0), name="2",
                        direction="down", length=20.0)],
    )
    profiles = {"P1": own, "F1": foreign}
    ctx = SimpleNamespace(profile=lambda part_id: profiles[part_id])
    placed = SimpleNamespace(
        poses={"P1": SymbolPose(0, False), "F1": SymbolPose(0, False)},
        origins={"P1": (0.0, 0.0), "F1": (0.0, 0.0)},
    )
    walls = dc._foreign_pin_lead_walls(ctx, placed, "P1.1")
    assert len(walls) == 1, walls
    sample_lead = ((40.0, 0.0), (40.0, 5.0), (45.0, 5.0), (45.0, 30.0))
    assert dc._lead_hits_pin_wall(sample_lead, walls)
    router = dc._Router(
        grid=5.0, residue=(0.0, 0.0), boxes=[],
        bounds=(0.0, 0.0, 500.0, 500.0),
    )
    router.reserved = {}
    router.flag_walls = []
    router.edges = []
    selected = dc._lateral_flag_lead(
        ctx, placed, "SIG", flag_profile, "P1.1", (40.0, 0.0),
        (40.0, 30.0), 1.0, router, set(), [], (),
        lambda anchor, _hang: anchor[0] > 40.0,
    )
    assert selected is None, selected
