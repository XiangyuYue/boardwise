# 717D 勘误：717B 继承的 `nc_count` 实为未提及脚

717B 的局部审计沿用 717A `pin-audit.json`，其中 `nc_count=52` 实为未提及脚；原 CircuitSpec 显式 NC 为 0。R2/C5 的电气分组与可视间隙结论不受此术语勘误影响，但不能据此宣称 52 脚是故意 NC。

旧文件与 manifest 不改。统一参见 `evidence/717d_draw/nc-contract.json`。
