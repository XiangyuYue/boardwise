# islandedit — offline isolate/attach (minimal batch)

Date: 2026-12-02.  Engine: `src/boardwise/engines/islandedit.py` (new, untracked).
Tests: `tests/test_islandedit.py` (new, untracked).  No tracked file was modified.

## Baseline / final SHA-256

Read-only inputs (unchanged before and after, verified twice):

| file | SHA-256 |
|---|---|
| evidence/700q/main-path-anchor/p5-main-paths.presentation.json | 69E84EDBA96C53CEEBBE48C0B6E58D9383D583AE070FA9963DAC43D32F73DBF3 |
| evidence/700n/synthetic.circuit.json | 290F00078622172271966F502EBE2E25BCDC5C9ADB0C12023F1D3CADDEE8DA09 |
| evidence/700q/direction-fix/synthetic.profiles.json | 7C72E165B2158A485097D2FA04A4D6139ADD1A8912A65C863834DC387076CAEB |

New files (final, after both mutations were restored):

| file | SHA-256 |
|---|---|
| src/boardwise/engines/islandedit.py | 05209EC71DCE3B475FE93B3591B750E395F4AA0337A5D2D12753C2480AD934CB |
| tests/test_islandedit.py | BC132E22EAF34DE21D5692DEF955AE176C6FA28B25419ABF38104C6DDD7E1B3C |

`git status --porcelain` for this batch: the two `??` entries above only.

## API

```python
isolate_part(presentation, part_id, island_id, *, owner, role, name="", circuit=None) -> PresentationSpec
attach_part(presentation, part_id, target_island_id, *, circuit=None) -> PresentationSpec
```

Deviation disclosed: the named contract says the result "must pass
`validate_archipelago`", but `validate_archipelago(circuit, presentation)` needs
the circuit and both stated signatures are presentation-only.  Both functions
therefore take an **optional keyword-only `circuit=`**: when supplied the full
existing `validate_archipelago` runs; when omitted only its first half
(`validate_archipelago_structure`) runs and the netlist relation is not claimed.
The tests always supply the circuit.  No new model, no coordinates, no
`LayoutPlan`, no compile, no canvas.

## Commands and readings

1. Red before implementation:

   `.venv/Scripts/python.exe -m pytest tests/test_islandedit.py -q --basetemp=.tmp_pt_islandedit_red`
   → `ModuleNotFoundError: No module named 'boardwise.engines.islandedit'` → collection ERROR, no skip.
   Log: `evidence/islandedit/red-before-impl.log`.

2. After implementation:

   `.venv/Scripts/python.exe -m pytest tests/test_islandedit.py -q --basetemp=.tmp_pt_islandedit_3`
   → `18 passed in 0.41s`.

3. M1 — attachment cleanup skipped (`_clear_attachments` returns immediately):

   `.venv/Scripts/python.exe -m pytest tests/test_islandedit.py -q --basetemp=.tmp_pt_islandedit_m1`
   → `2 failed, 16 passed` (`test_isolate_u4_on_the_real_p5_spec`,
   `test_attach_u4_back_restores_the_declared_island`).
   Log: `evidence/islandedit/M1-attachment-skip.log`.
   Restored with `cp .tmp_islandedit/islandedit.py.orig`, SHA matched
   05209EC7… (backup and restored file identical).

4. M2 — duplicate-part refusal disabled (`if len(holders) > 1:` → `if False:`):

   `.venv/Scripts/python.exe -m pytest tests/test_islandedit.py -q --basetemp=.tmp_pt_islandedit_m2`
   → `1 failed, 17 passed` (`test_a_duplicate_part_is_refused_by_name`; the edit
   walked on and the later structure pass spoke instead of the engine's named refusal).
   Log: `evidence/islandedit/M2-duplicate-not-refused.log`.
   Restored; SHA matched 05209EC7… again.

5. Focused suite (task-named files):

   `.venv/Scripts/python.exe -m pytest tests/test_islandedit.py tests/test_536_archipelago_schema.py tests/test_700e_functional_islands.py tests/test_p5_agent_decision.py tests/test_agentadjusted.py tests/test_591_work_order.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_islandedit`
   → `149 passed in 5.05s`.
   Log: `evidence/islandedit/focused-green.log`.

## Coverage in tests/test_islandedit.py (18)

* real P5 fixture: isolate U4 → `shunt_reference` (owner U5, role feedback); source
  `feedback` is exactly R7/R8/R9; new island exactly U4; `validate_archipelago`
  passes; module parts unchanged; U4 attachment removed; input object and file
  byte-identical (SHA).
* attach U4 back: validate passes, ids restored, no duplicates, no empty island,
  attachment not re-invented.
* refusals: unknown part (isolate+attach), duplicate part, core source
  (isolate+attach), island-owner dependency, repeated island id, cross-group
  attach, cross-group owner, seriesBranches named refusal, missing target, attach
  to its own island, owner with no shared net (isolate+attach), closed role
  vocabulary, legacy spec with no islands.
* empty source island is deleted when the lone part is attached out.

## Not done / limits

* No P5 visual claim, no CLI, no apply, no compile, no layout: the engine is a
  document edit only, exactly as scoped.
* The `circuit=` keyword is an API widening relative to the literal contract
  (see "Deviation disclosed").
* Stray probe file `<local>/boardwise\.tmp_islandedit_probe.py` was created at the
  repo root during reconnaissance; the batch rules forbid moving or deleting it,
  so it is left in place for the lead to relocate/recycle.
