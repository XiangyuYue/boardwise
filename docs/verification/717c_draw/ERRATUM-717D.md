# 717D 勘误：717C 的 `nc_count` 实为未提及脚

717C 的 `clearance.json::nc_count=52` 和 REPORT 中“52 NC”实为未提及脚，原 CircuitSpec 显式 NC 为 0。R2/C5 局部修复、28 已接脚、S-22 和独立视觉本项 pass 不受影响；整页 NC 表达仍未解决。

旧文件与 manifest 不改。以 `evidence/717d_draw/nc-contract.json` 为准；没有显式声明不得打叉。
