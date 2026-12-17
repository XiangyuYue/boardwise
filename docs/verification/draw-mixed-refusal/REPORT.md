# Test V4 反激的编译拒绝回执

Test V4 的四岛规格原来只在整页拒绝里给出 4/53 交叉。相同输入的逐岛检查同时发现了 8 项几何硬错。修复后，普通 `draw compile` 仍退出 5，只记一次拒绝。首条回执给出第一个硬错所涉及的对象、总数和首条软指标实测值。完整硬错及软指标都保存在引擎现有的 `RejectedCandidate.violations` 字段；CLI 现有的 JSON 会序列化 `reason` 与最终失败详情。[合岛 CLI 回执](final-combined.json)

```text
island page: 8 hard violation(s), first [wire-through-body] segments[3] + parts[C11]. Also 1 soft floor breach(es), first S-11: 4 crossing(s) in 53 wire segment(s) (7.55%) — the style spec allows 2% (2 here)
```

使用同一份现场电路、符号书及原框，把 `evidence/draw-sample-route/{before,combined}.presentation.json` 分别送入正常 `boardwise draw compile`。五岛版退出 0，产物 SHA-256 `4fae3e13001593b1e772eefc4013baaea42377f3022959d4d31d629573e5f8aa`，与本轮改动前逐字节相同。[五岛 CLI 回执](final-before.json)

使用基础 Python 3.14 加载本项目 .venv 的依赖，pytest 运行 `tests/test_draw_island_mixed_refusal.py`、`tests/test_534_soft_floor.py`、`tests/test_538_island_compile.py` 与 `tests/test_530f_gate_tolerance.py`，结果为 `52 passed in 15.25s`。新测试在修改前报 1 failed。两次变异加载到独立 Python 进程，分别恢复软尺优先、移除软指标读数；两次均只打红混合拒绝测试，单硬错和单软尺对照保持绿。[改前红项](before-test.log) · [聚焦检查](final-tests.log) · [变异 A](mutant-A.log) · [变异 B](mutant-B-final.log)

主文件工作树原摘要 `5b7cb2049d3118e5947495712c1681d7265aec9f47d21bc3f41730c0e4c61f3d`，修改后 `87e88e57e43aba1c84e84537d4078b3d5e8a09f5cd332bb9efa630d83ece26e9`。此批仅改变已有布局的拒绝诊断。Test V4 合岛本身仍未通过。
