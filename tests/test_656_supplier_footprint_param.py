"""Task 656 — ``Supplier Footprint`` is a human label, not an electrical parameter (643A-3).

`643A <outputs/hole643/a/REPRO.md>`_ measured the leak on two real boards: a
device whose library footprint document is titled ``buz-th_bd9.0-p4.00-d0.6-fd``
carries ``Supplier Footprint='插件,D=9mm'`` — and because that key was missing
from ``NON_PARAM_KEYS``, the human label went onto the shelf as an **electrical
parameter**. 50/50 entries on the two boards were hit.

The name itself is already handled elsewhere: ``footprint_name`` comes from
``library_footprint_name`` (rule 2 — the library's vocabulary, never the human
label). This task only removes the ``params`` pollution, so the tests pin both
halves: the label leaves ``params`` and ``footprint_name`` keeps reading the
library document's title.

The end-to-end tests use a synthetic board through the public ``harvest`` (a
``LocalProject`` returned by a monkeypatched ``load_board_source``, so no
fixture file is touched), which is the only way to see what ``_entry_for``
actually builds.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import boardwise.engines.harvest as harvest_module
from boardwise.engines.harvest import harvest, parameters_of
from boardwise.parsers.board_source import (
    LocalDevice,
    LocalLibraryDocument,
    LocalPlacement,
    LocalProject,
    LocalProjectError,
)

#: ``Supplier Footprint`` -> ``footprint_name``. The library's title is the
#: vocabulary; the human label is what must not reach ``params``.
FOOTPRINTS = {"fp-buzzer": "buz-th_bd9.0-p4.00-d0.6-fd"}

#: The electrical/mechanical parameters that *are* allowed on the shelf.
REAL_PARAMS = {
    "Resistance": "5.1kΩ ±1%",
    "Capacitance": "100nF",
    "Tolerance": "±1%",
    "Power": "0.1W",
    "Voltage": "50V",
    "Operating Temperature": "-40℃~+85℃",
    "Dielectric": "X7R",
    "Pin Count": "4",
}


def _device(
    uuid: str,
    *,
    lcsc: str,
    title: str,
    footprint_uuid: str = "fp-buzzer",
    extra: dict[str, str] | None = None,
) -> LocalDevice:
    attributes = {
        "Manufacturer Part": f"MPN-{uuid}",
        "Supplier Part": lcsc,
        "Value": "9mm",
        "Footprint": footprint_uuid,
        "Designator": "BZ",
    }
    attributes.update(extra or {})
    return LocalDevice(
        uuid=uuid,
        title=title,
        display_title=title,
        library_doc_uuid=f"libdoc-{uuid}",
        library_uuid=f"lib-{uuid}",
        attributes=attributes,
    )


def _project(stem: str, devices: list[LocalDevice], placements: list[tuple[str, str]]) -> LocalProject:
    return LocalProject(
        path=f"/synthetic/{stem}.eprj2",
        name=stem,
        kind="eprj2-local",
        library_docs={
            uuid: LocalLibraryDocument(uuid=uuid, title=title, doc_type=2)
            for uuid, title in FOOTPRINTS.items()
        },
        devices={device.uuid: device for device in devices},
        placements=[
            LocalPlacement(designator=designator, device_uuid=device_uuid)
            for designator, device_uuid in placements
        ],
    )


@pytest.fixture
def boards(monkeypatch):
    projects: dict[str, LocalProject] = {}

    def load(path):
        stem = Path(path).stem
        if stem not in projects:
            raise LocalProjectError(f"no synthetic board named {stem!r}")
        return projects[stem]

    monkeypatch.setattr(harvest_module, "load_board_source", load)
    return projects


# --------------------------------------------------------------------------
# parameters_of — the filter itself
# --------------------------------------------------------------------------


def test_supplier_footprint_is_not_a_parameter():
    """643A-3: the human footprint label is not an electrical parameter."""
    attributes = {**REAL_PARAMS, "Supplier Footprint": "插件,D=9mm"}

    params = parameters_of(attributes)

    assert "Supplier Footprint" not in params
    assert params == REAL_PARAMS


def test_real_parameters_survive_verbatim_with_units():
    """The filter is not allowed to eat real data: values are kept as written."""
    params = parameters_of(dict(REAL_PARAMS))

    assert params == REAL_PARAMS
    # The SI prefix's case is honoured, so no normalisation may have happened.
    assert params["Resistance"] == "5.1kΩ ±1%"
    assert params["Operating Temperature"] == "-40℃~+85℃"


def test_existing_identity_keys_stay_filtered():
    """The keys 008b already excludes are still excluded (no widening)."""
    attributes = {
        "Supplier Footprint": "0603",
        "Supplier Part": "C1",
        "Manufacturer Part": "MPN-X",
        "Manufacturer": "Yageo",
        "Supplier": "LCSC",
        "Datasheet": "https://example.invalid/ds.pdf",
        "Footprint": "fp-buzzer",
        "Symbol": "sym-1",
        "Designator": "BZ1",
        "Name": "蜂鸣器",
        "Value": "9mm",
        "LCSC Part Name": "9mm buzzer",
        "@hidden": "x",
        "Empty": "",
        "Null": "null",
        **REAL_PARAMS,
    }

    assert parameters_of(attributes) == REAL_PARAMS


# --------------------------------------------------------------------------
# _entry_for / harvest — what actually lands on the shelf
# --------------------------------------------------------------------------


def test_harvested_entry_params_exclude_the_human_label_but_keep_the_name(boards):
    """643A-3 end to end: label out of ``params``, name still the library's."""
    boards["buzzer"] = _project(
        "buzzer",
        devices=[
            _device(
                "dev-bz",
                lcsc="C9001",
                title="Buzzer_9mm",
                extra={**REAL_PARAMS, "Supplier Footprint": "插件,D=9mm"},
            )
        ],
        placements=[("BZ1", "dev-bz")],
    )

    result = harvest(["buzzer.eprj2"])
    report = result.sources[0]

    assert report.ok
    assert report.entries == 1
    entry = result.library.parts[0]

    assert "Supplier Footprint" not in entry.params
    assert entry.params == REAL_PARAMS
    # The name half of rule 2 is untouched: the library document's title.
    assert entry.footprint_name == "buz-th_bd9.0-p4.00-d0.6-fd"
    assert entry.lcsc == "C9001"


def test_entry_without_supplier_footprint_is_unchanged(boards):
    """Control: no ``Supplier Footprint`` -> the params are byte-for-byte the same."""
    boards["plain"] = _project(
        "plain",
        devices=[
            _device("dev-plain", lcsc="C9002", title="Buzzer_9mm", extra=dict(REAL_PARAMS))
        ],
        placements=[("BZ1", "dev-plain")],
    )

    entry = harvest(["plain.eprj2"]).library.parts[0]

    assert entry.params == REAL_PARAMS
    assert entry.footprint_name == "buz-th_bd9.0-p4.00-d0.6-fd"


def test_human_label_does_not_leak_through_a_real_board_shaped_device(boards):
    """The measured shape: title readable + label present -> one param fewer, same name.

    643A-3's reverse reading: params 7 keys -> 6, ``footprint_name`` unchanged.
    """
    attributes = {**REAL_PARAMS, "Supplier Footprint": "0603"}
    boards["mixed"] = _project(
        "mixed",
        devices=[_device("dev-mixed", lcsc="C9003", title="Buzzer_9mm", extra=attributes)],
        placements=[("BZ1", "dev-mixed")],
    )

    entry = harvest(["mixed.eprj2"]).library.parts[0]

    assert len(entry.params) == len(attributes) - 1
    assert entry.params == REAL_PARAMS
    assert entry.footprint_name == "buz-th_bd9.0-p4.00-d0.6-fd"
