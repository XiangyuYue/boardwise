# 717D 勘误：717A 的 `nc_count` 实为未提及脚

717A 的 `pin-audit.json::nc_count=52` 和 REPORT 中“52 NC”用语不准确。原 `circuit.json` 没有 `nc[]`，生产 `CircuitSpec.nc=0`；52 是 profile 中未进入任何导体组的**未提及脚**，不是显式 NC。

旧 JSON、REPORT、图片、脚本和 SHA256SUMS 不改，保留历史现场。以 `evidence/717d_draw/nc-contract.json` 的 `explicit_nc_count=0`、`unmentioned_count=52` 为准。没有设计者的显式 NC 声明，不得给这些脚打 NC 叉号。
