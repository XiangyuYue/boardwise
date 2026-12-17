# 717K R/C mechanism replay fixture

Self-contained, desensitized fixture for
`tests/test_717k_rc_mechanism_experiment.py`.

## Contents

- `inputs/`: nine synthetic JSON inputs: a five-part / four-net R/C interface
  circuit (`R1`, `R2`, `C1`, `C2`, `J1`; `VIN`, `OUT`, `GND`, `HOST_OUT`),
  five presentation variants, and offline synthetic symbol profiles. No real
  EDA project container or company board data is included.
- `k1_replay.py` ... `k6_replay.py`: the replay/check helpers used by the
  K1–K6B experiment assertions. These are the generator code moved from the
  read-only historical evidence; `ROOT` is rebased to the export root.
- `k1-review.json` ... `k6-review.json`: derived review snapshots regenerated
  by `generate.py` from the synthetic inputs.
- `renders/`: derived diagnostic SVG/layout/wire previews and manifests.
  PNGs are 4680×3300 offscreen Qt renders, not native EDA acceptance.

Not included: historical logs, reports, blind-visual notes, real project
files, or the unmerged K6C replay. K6B only needs `k1_replay.py`,
`k5-review.json`, and the K5 preferred SVGs, all present here.

## Regenerate

From the repository root on Windows with PyQt6 and Arial installed (only
needed to regenerate PNGs, not for the normal regression run):

```powershell
python -B -X utf8 tests/fixtures/rc_replay/generate.py
```

Regeneration rewrites `k*-review.json` and `renders/`; it does not read the
original tree or any real project.

## Mutation observations (rc2, restored by SHA-256)

- Break `k5_replay.py` `allCasesIdentified` to `False`:
  `2 failed, 41 passed` — only
  `test_k5_negative_controls_directly_exercise_the_same_helpers` and
  `test_k5_saved_review_matches_fresh_replay_and_baseline` went red; the other
  41 stayed green.
- Break `k1_replay.py` `audit_netlist` so `ok` is always `True`:
  `6 failed, 37 passed` — the netlist negative-control test and the K2–K6
  saved-review hash/equality pins went red; the remaining 37 stayed green.
