# Synthetic MCU fixture (717C / 717F / 717G / 717I)

These checked-in files replace the former read of scratch inputs, which are
absent from a clean export. They are a deterministic, sanitized reduction of
that case, not a copy of any project.

## Contents

- `circuit.json`: nine generic parts, four nets (`VCC_3V3`, `GND`, `NRST_N`,
  `BOOT0_N`) and the power-pin inclusion used by the 717 netlist assertions.
- `presentation.json`: one module and one island, the same partition and
  main path the original tests compare and compile.
- `profiles.json`: sanitized geometry for the 64-pin MCU, the R/C symbols and
  the ground flag. `symbolRef`, `title` and the MCU `value` are synthetic.
  Project names, scratch paths, host/project identifiers, dates, vendor part
  codes, measurement notes, `source`/`notes` prose and the real device name
  are removed. Pin numbers, pin geometry and public pin names needed to
  preserve the compiler decision are retained.

`tests/mcu_synthetic.py` loads these files by path relative to itself and
adds the unchanged shared `PWR-OUT` alias as `PWR-VCC_3V3`.

## Single-pin mutation contract

Move one pin out of `BOOT0_N` in `circuit.json` (for example, replace
`U1.12` with `U1.13`). Then these five MCU integration tests must fail:

- `test_717c_mcu_flag_clearance.py::test_mcu_flag_lead_clears_neighbour_body_and_keeps_netlist`
- `test_717f_boot0_flag_joint_corridor.py::test_mcu_boot0_labels_and_vcc_flag_share_a_legal_corridor`
- `test_717g_auto_long_signal_labels.py::test_original_mcu_auto_labels_overbent_signal_and_keeps_short_wire`
- `test_717i_local_seat_retry.py::test_mcu_auto_path_derives_labels_and_accepts_the_seat_retry`
- `test_717i_local_seat_retry.py::test_mcu_explicit_boot0_labels_accept_the_same_seat_retry`

The 14 generic ruler/rule tests in the same four files do not read this
fixture and must stay green under that mutation. The fixture's other nets and
parts, production code, shared library, other fixtures and docs remain
unchanged. Restore `circuit.json` to its checked-in bytes after the check.
