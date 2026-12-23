# sh-dup-flags-1223 mutation and test evidence

Worktree: `E:\boardwise\.tmp_wt\sh-dup-flags-1223`, branch
`swarm/sh-dup-flags-1223`, base `a916c34509d4580db7aa04139d05268a0d0cc630`.
All commands ran from the worktree root with
`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused <one file>`.
No full/L2/L3 run, no `git checkout`/`restore`/`reset`, no direct delete.
Raw logs live under `.tmp_mut/` in this worktree (local, not tracked).

## Backups and hashes

Backups were copied before implementation to `.tmp_mut/model.py.bak` and
`.tmp_mut/schematic.py.bak`; implemented copies to `.tmp_mut/*.impl`.

- Original `src/boardwise/core/model.py`:
  `57449580862307A9D2EB828008000280C642CCF906A966A99D95C858AAA56CA9`
- Original `src/boardwise/parsers/schematic.py`:
  `CDB792AEFBEC3A25F37AEBDE8264DC420892662013A9C6627C60490D8B3CDF18`
  (restoration checks below use the implemented hashes)
- Implemented `model.py` (`.impl` == working tree):
  `85CB0C57B842C3AB8D35B72BBD9B6911D13322FEB320BCD6A857FBE3CF247F56`
- Implemented `schematic.py` (`.impl` == working tree):
  `90550CC0F8A12281ABFD1F588E878A6C447D12D957FF2767E7846DC0E8110346`

## Implementation-before red

Method: temporarily restored both original files from `.bak` (implementation
copies saved to `.impl`), ran
`run-tests --mode focused tests/test_sh1223_dup_flags.py`.

Reading:

```
FAILED tests/test_sh1223_dup_flags.py::test_same_page_duplicate_keeps_each_placement_own_flags
FAILED tests/test_sh1223_dup_flags.py::test_cross_page_duplicate_flags_carry_each_page
FAILED tests/test_sh1223_dup_flags.py::test_library_fallback_is_per_copy_and_instance_overrides
FAILED tests/test_sh1223_dup_flags.py::test_no_duplicates_means_empty_and_default_models_are_empty
FAILED tests/test_sh1223_dup_flags.py::test_verbatim_values_and_json_serialization
FAILED tests/test_sh1223_dup_flags.py::test_duplicate_rule_output_does_not_change_with_the_field
FAILED tests/test_sh1223_dup_flags.py::test_public_fixtures_flags_are_a_subset_of_repeated_designators
7 failed in 0.56s
L1 focused failed  1.99s
```

Failure cause: `AttributeError: 'BoardModel' object has no attribute
'duplicate_placement_flags'`. After restoring `.impl` (SHA-256 equal,
`85CB0C...` / `90550C...`) and fixing a test-side baseline assertion that
wrongly expected a duplicated-but-undeclared board to have empty flags:
`7 passed in 3.22s` / `L1 focused passed 3.96s`.

## M1 — flags always read the first copy's props

Mutation in `schematic.py`: inside the collection loop replace
`component.props` with `components.get(designator, component).props`, so the
second copy is recorded with the first copy's resolved flags.

Command: `run-tests --mode focused tests/test_sh1223_dup_flags.py`

```
FAILED tests/test_sh1223_dup_flags.py::test_same_page_duplicate_keeps_each_placement_own_flags
FAILED tests/test_sh1223_dup_flags.py::test_cross_page_duplicate_flags_carry_each_page
FAILED tests/test_sh1223_dup_flags.py::test_library_fallback_is_per_copy_and_instance_overrides
FAILED tests/test_sh1223_dup_flags.py::test_verbatim_values_and_json_serialization
4 failed, 3 passed in 3.13s
L1 focused failed  3.88s
```

Key diff evidence: `AssertionError: assert 'yes' == 'no'` for the second
placement's `add_into_bom`.

Restore: `Copy-Item .tmp_mut\schematic.py.impl src\boardwise\parsers\schematic.py -Force`;
`Get-FileHash` for both `.impl` and working tree returned
`90550CC0F8A12281ABFD1F588E878A6C447D12D957FF2767E7846DC0E8110346`.
Re-run: `7 passed in 2.80s` / `L1 focused passed 3.56s`.

## M2 — publish every designator (drop the repeated-only filter)

Mutation in `schematic.py`: replace the publication comprehension with
`{name: placement_flags[name] for name in sorted(placement_flags)}`, so a
single placement is written into `duplicate_placement_flags`.

Command: `run-tests --mode focused tests/test_sh1223_dup_flags.py`

```
FAILED tests/test_sh1223_dup_flags.py::test_same_page_duplicate_keeps_each_placement_own_flags
FAILED tests/test_sh1223_dup_flags.py::test_no_duplicates_means_empty_and_default_models_are_empty
FAILED tests/test_sh1223_dup_flags.py::test_public_fixtures_flags_are_a_subset_of_repeated_designators
3 failed, 4 passed in 0.43s
L1 focused failed  1.47s
```

Restore: `Get-FileHash` for `.tmp_mut/schematic.py.impl` and working tree
`schematic.py` both `90550CC0F8A12281ABFD1F588E878A6C447D12D957FF2767E7846DC0E8110346`;
`.tmp_mut/model.py.impl` and working tree `model.py` both
`85CB0C57B842C3AB8D35B72BBD9B6911D13322FEB320BCD6A857FBE3CF247F56`.
Re-run: `7 passed in 3.32s` / `L1 focused passed 4.19s`.

## Focused regression readings (worktree, one file per run)

| Test file | Reading |
| --- | --- |
| `tests/test_sh1223_dup_flags.py` | `7 passed in 3.22s`; after fixes `7 passed` (restored green runs above) |
| `tests/test_sh1223_add_into_bom.py` | `9 passed in 0.47s` |
| `tests/test_702_convert_to_pcb.py` | `19 passed in 1.27s` |
| `tests/test_040_page_scope.py` | `21 passed in 2.98s` |
| `tests/test_040b_boards.py` | `18 passed in 11.98s` |
| `tests/test_105_b4b_designator_membership.py` | `33 passed in 21.76s` |
| `tests/test_107_dup_net_unproven.py` | `16 passed in 15.53s` |
| `tests/test_553_cross_board_designators.py` | `7 passed in 1.09s` |
| `tests/test_038m_device_differential.py` | `21 passed in 0.20s` |
| `tests/test_621d2_canonical_model.py` | initially `6 failed, 42 passed, 3 skipped in 1.22s` (missing Rust binary); after lead supplied the main-repo binary `9 failed, 42 passed in 3.43s` (version mismatch, see below); not caused by this batch |
| `tests/test_owner_rules.py` | `16 passed in 10.25s` |
| `tests/test_layer_rules.py` | `9 passed in 21.94s` |

Environment blocker on `test_621d2_canonical_model.py`: initial failures were
`boardwise.core.reviewmath.ReviewMathBackendError` at
`src/boardwise/core/reviewmath.py:425` (`BOARDWISE_RUST_REVIEW=require runs the
Rust review-math backend, and no binary is there ...`); `Test-Path` confirmed
neither binary path exists in this worktree. After lead copied the main-repo
compiled binary into the gitignored `src/boardwise/_rust/` path, a single-file
rerun gave `9 failed, 42 passed in 3.43s` (no longer skipped) because the
handshake refuses the version mismatch at `src/boardwise/core/reviewmath.py:367`:
`the Rust binary at ...\src\boardwise\_rust\boardwise-cli.exe reports version
'0.6.6' while this boardwise is '0.6.9-rc.1'; a distribution that mixes two
builds is refused rather than run — rebuild the binary from the same revision,
or name the matching one with BOARDWISE_RUST_BIN`. No new-field/model assertion
failed. The test file was not modified and no backend was bypassed. Logs:
`.tmp_mut/reg_test_621d2_canonical_model.log` and
`.tmp_mut/reg_test_621d2_after_envfix.log`.
