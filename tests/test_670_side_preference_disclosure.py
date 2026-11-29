"""670 (645-B-04): a default-name `sidePreferences` entry that states the default.

646 re-read 645-B-04 as still open on `ca907f5`: the consumer only named keys that
are *neither* one of the four defaults *nor* a net class of the circuit, so

    "sidePreferences": {"input": "left"}

was stored, read as the default, and never mentioned. The author wrote a line and
the drawing changed nothing — the intent vanished without a word.

Why the disclosure needs provenance
-----------------------------------
`PresentationSpec.side_preferences` is filled with :data:`DEFAULT_SIDE_PREFERENCES`
at construction (`_side_preferences` starts from the four defaults and updates),
so by the time the page compiler sees the map it cannot tell `input: left`
**written by the author** from the default the parser filled in. The batch records
what the document actually wrote (`PresentationSpec.stated_side_preferences`, an
instance attribute read by `from_dict`, not a dataclass field — the tail slot is
pinned by 548J/653) and discloses only that. A filled-in default is not a
statement, so a spec that states nothing stays silent: required by 660's one
reading of the three empty shapes (`null`, `{}`, an absent key).

What is dead, exactly
---------------------
A default name is dead when its **value** is the default the table already lays
that role out on: `input = "left"`, `output = "right"`. It is *not* dead when the
value asks for a different side (`input = "right"`: the grammars read it and
mirror), and `power`/`gnd` are also net classes: on a page that carries those
nets, `placement` really reads `power = "top"` / `gnd = "bottom"` by net class, so
calling those "not adopted" would be false. Those two are therefore exempt, and
the counter-cases below hold them to it.

The geometry is untouched by this batch: the same page, float for float, with the
dead preference stated and with it absent (plus the two module frames as literal
numbers captured from the pre-670 tree).
"""

from __future__ import annotations

import test_056_pagecompiler as base

import boardwise.engines.pagecompiler as pc
from boardwise.core.presentationspec import DEFAULT_SIDE_PREFERENCES

BUDGET = pc.PageCompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0))


class _Omitted:
    """The absent key, told apart from `None` (which is `null`)."""


OMITTED = _Omitted()


def compile_with(side_preferences=OMITTED):
    """Scene 1's page with this document-level `sidePreferences` map."""
    if side_preferences is OMITTED:
        spec = base.regulator_plus_divider_spec()
    else:
        spec = base.regulator_plus_divider_spec(sidePreferences=side_preferences)
    scene = base.scenes()[1]
    return spec, pc.compile_page(scene.circuit, spec, base.library(), BUDGET)


def side_notes(result):
    """The notes that are about the preference map (not the frame/lattice ones)."""
    return [note for note in result.notes if "sidePreferences" in note]


def float_map(value, path=""):
    """Every float in a JSON-able document, by path — the per-float surface."""
    out = {}
    if isinstance(value, dict):
        for key in sorted(value, key=str):
            out.update(float_map(value[key], f"{path}.{key}"))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            out.update(float_map(item, f"{path}[{index}]"))
    elif isinstance(value, float):
        out[path] = value
    return out


# ------------------------------------------------------------------ the hole


def test_a_dead_default_is_named_by_role_and_value():
    """`input: left` and `output: right` are disclosed: role, value, and why.

    645-B-04's exact repro: before this batch these two produced `notes=0`, and
    the 191-float page was identical to the baseline — a silent no-op. The note
    has to name the role and the stated side (so the reader can find the line),
    say the line asks for the side `DEFAULT_SIDE_PREFERENCES` already uses, say
    nothing adopts it, and say what to write instead.
    """
    for role in ("input", "output"):
        side = DEFAULT_SIDE_PREFERENCES[role]
        spec, result = compile_with({role: side})
        assert spec.stated_side_preferences == {role: side}, spec.stated_side_preferences
        notes = side_notes(result)
        assert len(notes) == 1, (role, notes)
        note = notes[0]
        assert f"sidePreferences.{role}={side!r}" in note, note
        assert "DEFAULT_SIDE_PREFERENCES" in note, note
        assert "nothing adopts it" in note, note
        assert "the drawing does not change" in note, note
        assert "net class this circuit carries" in note, note


def test_a_default_name_with_a_different_side_is_a_real_statement():
    """`input: right` asks for a side the table does not already use: not dead.

    The grammars read the map by role word, so this is a declaration the drawing
    is built from — reporting it as "nothing adopts it" would be false.
    """
    spec, result = compile_with({"input": "right"})
    assert spec.stated_side_preferences == {"input": "right"}
    assert side_notes(result) == [], side_notes(result)


# ------------------------------------------------------- the counter-cases


def test_a_role_this_circuit_reads_by_net_class_is_not_reported():
    """`power` / `gnd` are net classes this scene carries: `placement` reads them.

    The value happens to equal the default, but the entry *is* asked for by the
    net-class reader, so calling it dead would be two errors in one sentence.
    """
    classes = {net.cls for net in base.scenes()[1].circuit.nets}
    assert {"power", "gnd"} <= classes, classes
    for role in ("power", "gnd"):
        spec, result = compile_with({role: DEFAULT_SIDE_PREFERENCES[role]})
        assert spec.stated_side_preferences == {role: DEFAULT_SIDE_PREFERENCES[role]}
        assert side_notes(result) == [], (role, side_notes(result))


def test_a_non_default_role_keeps_the_ca907f5_note_and_gets_no_second_one():
    """The counter-case that must not be broken: `load` is already disclosed.

    `load` is a port direction, not one of the four defaults, and no net carries
    that class — the pre-670 note names it as stored and never asked for. It must
    not also be accused of repeating a default it is not in.
    """
    spec, result = compile_with({"load": "left"})
    notes = side_notes(result)
    assert len(notes) == 1, notes
    note = notes[0]
    assert "'load'" in note, note
    assert "no net in this circuit has that class" in note, note
    assert "stored and never asked for" in note, note
    assert "DEFAULT_SIDE_PREFERENCES" not in note, note


def test_a_net_class_the_page_carries_is_never_reported():
    """`signal` is a class this scene has, and `power: left` is a live statement."""
    classes = {net.cls for net in base.scenes()[1].circuit.nets}
    assert "signal" in classes, classes
    spec, result = compile_with({"signal": "top", "power": "left"})
    assert spec.stated_side_preferences == {"signal": "top", "power": "left"}
    assert side_notes(result) == [], side_notes(result)


# ------------------------------------------------------- three empty shapes


def test_660_empty_shapes_still_state_nothing_and_stay_silent():
    """`{}`, `null` and the absent key: one reading, no disclosure, no geometry."""
    _, baseline = compile_with()
    assert side_notes(baseline) == [], side_notes(baseline)
    for label, empty in (("{}", {}), ("null", None)):
        spec, result = compile_with(empty)
        assert spec.side_preferences == dict(DEFAULT_SIDE_PREFERENCES), label
        assert spec.stated_side_preferences == {}, (label, spec.stated_side_preferences)
        assert side_notes(result) == [], (label, side_notes(result))
    # the omitted key is the third shape, and it is not distinguishable from the
    # two above: same effective map, same empty provenance
    spec, _ = compile_with()
    assert spec.side_preferences == dict(DEFAULT_SIDE_PREFERENCES)
    assert spec.stated_side_preferences == {}


# ------------------------------------------------------------- zero geometry


def test_stating_a_dead_default_moves_no_float():
    """The batch's zero-geometry claim, float for float.

    Two pages of scene 1: one whose document states the dead defaults, one whose
    document states nothing. Every float in both page documents is compared one
    by one, and the two module frames/offsets are additionally pinned to the
    literal numbers the pre-670 tree produced (`.tmp_670/before.txt`), so the pin
    is not just "the two compiles agree with each other".
    """
    _, baseline = compile_with()
    _, dead = compile_with({"input": "left", "output": "right"})
    assert baseline.ok and dead.ok, (baseline.ok, dead.ok)
    before = float_map(baseline.pages[0].to_jsonable())
    after = float_map(dead.pages[0].to_jsonable())
    assert len(before) > 100, f"only {len(before)} floats — not a real page"
    assert sorted(after) == sorted(before)
    for path in sorted(before):
        assert after[path] == before[path], path

    page = dead.pages[0]
    pwr = page.module("pwr")
    sense = page.module("sense")
    assert pwr.origin == (150.0, 740.0), pwr.origin
    assert pwr.frame == (2.0, 597.0, 336.0, 823.5), pwr.frame
    assert sense.origin == (410.0, 705.0), sense.origin
    assert sense.frame == (380.0, 447.0, 492.0, 823.0), sense.frame
