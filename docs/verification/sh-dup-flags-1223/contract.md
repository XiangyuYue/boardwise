# sh-dup-flags-1223 contract

## Scope

Additive shared-model fact only. A new `DesignModel` field exposes per-placement
assembly flags for designators that a board places at least twice, so a later
review batch can distinguish 「all copies excluded from assembly」,
「one placed / one not」 and 「several placed / undeclared」 without guessing
which copy `model.components` kept. This batch changes **no** rule verdict,
severity, finding or CLI merge behavior.

## Public field

Appended after the last existing `DesignModel` field (`pin_wires`, before
`unproven_pages`) in `src/boardwise/core/model.py`:

```python
duplicate_placement_flags: dict[str, list[dict[str, Any]]] = field(
    default_factory=dict
)
```

Positional argument order for all pre-existing `DesignModel` fields is
unchanged. `BoardModel(DesignModel)` inherits the field naturally; every new
instance gets a fresh `{}`.

Per-item shape (five fixed keys, JSON-native values):

| key | type | source |
| --- | --- | --- |
| `page` | `str` | `str(inst.page)` of this placement |
| `has_add_into_bom` | `bool` | `"Add into BOM" in component.props` |
| `add_into_bom` | verbatim | `component.props.get("Add into BOM")` |
| `has_convert_to_pcb` | `bool` | `"Convert to PCB" in component.props` |
| `convert_to_pcb` | verbatim | `component.props.get("Convert to PCB")` |

Example:

```json
{
  "R1": [
    {"page": "p1", "has_add_into_bom": true, "add_into_bom": "yes",
     "has_convert_to_pcb": true, "convert_to_pcb": "yes"},
    {"page": "p1", "has_add_into_bom": true, "add_into_bom": "no",
     "has_convert_to_pcb": true, "convert_to_pcb": "False"}
  ]
}
```

## Collection and publication

`src/boardwise/parsers/schematic.py` collects one item per placement from the
freshly built per-placement `Component` (its own `component.props`), **before**
`components.setdefault(designator, component)` keeps only the first copy and
before `model.components.setdefault`. Values are therefore copied from the
current placement's resolved props: instance ATTR wins, DEVICE library meta is
the fallback, and 「absent」 stays absent (no key/value default invented).
No bool normalisation is added.

Publication happens only after the existing per-board repeat classifier has
computed `model.duplicate_designators` and `model.cross_page_designators`:

- keys are sorted designators in `duplicate_designators ∪ cross_page_designators`
  that have at least two collected placements;
- list order is placement traversal order (pages/records in stream order);
- same-page repeats and cross-page repeats of one board are both included;
- single placements are never written;
- `merged_units` (552 multi-unit parts) are skipped by the classifier before
  either repeat list, so they never enter `duplicate_placement_flags`;
- a board with no repeats keeps `{}`.

## Value-type note

The `.epro2` record loader already stringifies ATTR values
(`schematic.py`: `"" if value is None else str(value)`), exactly as before
this batch. The new field performs no further conversion: whatever object
`component.props` carries is copied verbatim, and `json.dumps(..., sort_keys=True)`
can serialise the whole dict. Textual values such as `"true"`, `"False"`,
`"yes"`, `"no"` and `""` stay strings; `None` is returned only when the key is
absent (`get` default), paired with `has_* = False`.

## Verified consumers and non-consumers

1. **Verified consumer: direct model reader.** `DesignModel` / `BoardModel`
   instances built from synthetic and public `.epro2` fixtures expose the
   dict; the new test reads each placement's own flag including the discarded
   second copy.
2. **Verified consumer: existing `DuplicateDesignators` rule and
   `run_review`.** With flags present, cleared to `{}`, or populated with
   absent-fact entries, `conn-duplicate-designators` findings are identical
   (same rule id, severity `ERROR`, message, target). This batch deliberately
   sends no new input to rules.
3. **Next-batch consumer (not implemented here).** `DuplicateDesignators`
   or its successor should read `model.duplicate_placement_flags.get(ref, [])`
   per copy: all copies explicitly excluded from BOM/assembly →
   downgrade/disclosure; exactly one placed + one excluded → pending-confirm
   WARN; several placed or undeclared → manufacturing ERROR. Per-page merged
   models have `{}` and must fall back to today's behavior.

## Compatibility matrix

| Dimension | Covered this batch | Not covered / declared |
| --- | --- | --- |
| Export schema | `.epro2` V4-style synthetic records and public `.epro2` fixtures | `.eprj2` / `.eprj3` not covered by new tests; parser path change is schema-neutral |
| Version | Current checkout behavior used by V4 tests | no separate V3 runtime assertion |
| Mode | offline parsing/unit tests only | online bridge / editor / real-machine not touched or claimed |
| Boards | single-board and multi-board public fixtures; per-board scoping | multi-board project-level field not added |
| Parts | ordinary R/C parts, library-fallback devices, plain undeclared parts | CBB blocks keep existing exclusion (not components, no flags); 552 multi-unit excluded from keys by classifier |
| Product-only mode | collection sits inside the same placement loop after existing exclusions | placements skipped by `product_only` never reach the loop body and are not flagged |

## Negative controls

- `merged_units` names do not appear: they are skipped before
  `duplicate_designators` / `cross_page_designators` are built.
- Per-page merge in `src/boardwise/cli.py` (`_merge_schematic_models`) was
  not touched; merged models default the field to `{}` and existing rules
  fall back to prior behavior. This path is declared as a fallback, not
  behaviorally extended here.
- Rule findings/severities are unchanged; no PCB-side review path
  (`PcbReviewContext`, duplicate-PCB double review, divergent-library
  cross-board handling) is altered or newly claimed by this batch.
- No new document cross-file literal pin or hot-file update is included.

## Verification note

All listed focused regression files are green in this worktree, including
`tests/test_621d2_canonical_model.py` → `51 passed in 1.38s` after the
gitignored matching Rust binary (`0.6.9-rc.1`) was placed; the earlier
worktree-missing-binary reading is retained only as environment-repair history
in `mutation.md`. The new test file independently reads `7 passed in 3.25s`.

## Rollback

Revert this batch's commit(s). The field is additive with a `{}` default and
nothing reads it in production rules yet; reverting restores the prior model
shape without data migration.
