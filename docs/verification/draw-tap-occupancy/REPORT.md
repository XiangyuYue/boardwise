# 反激取样附件的占脚检查

Test V4 合并功率与取样岛时，U4 在指定上侧的首个可用姿态把 C13.2 包进本体 5.5 单位，把 D3.2 包进本体 0.5 单位。此时再绕线，两脚出线都要先穿 U4。修改 `_seat_attachments`，候选姿态经过原有的分压避短接平移后，用其最终本体与同岛已坐定器件的声明接线脚做严格内部相交检查。选取同侧第一个留出脚尖的既有合法姿态；均不可用时，报出路径、附件脚及被遮住的外部脚。轮廓边接触、未声明的库脚、待摆附件的临时坐标不参与这项拒绝。后续文字避让可能再移器件，整页仍须独立复核最终几何。

| Test V4 19 件原框 | 五岛基线 | 功率与取样合岛 |
|---|---|---|
| 正常编译 | exit 0，产物仍为 `4fae3e13001593b1e772eefc4013baaea42377f3022959d4d31d629573e5f8aa` | exit 5，整个图上沿达到 849.5，原框上沿 825 |
| 独立检查 | 44/44，五岛通过 | 44/44，原九条实线与输出到取样的实线均存在；末态全页其它器件本体内部占脚为 0 |
| 几何 | 仍需从 C11 到 R7 跳读 | U4 使用 90° 镜像，功率岛硬错从 8 降至 4，SEC_SW 仍穿 C11、LED_K 仍穿 R7，各有一处压字；全页另有 4 个对象越界，6/56 交叉，输出网上有 10 单位共线回叠 |

该图未通过机检及视觉验收。C11.1 到 R7.1 的实线读数仅属于诊断图，不可作为落图完成回执。U5.4 至 C10.1 仍分属两岛。下一步先对 SEC_SW 与 LED_K 的路由作独立单因素检查，核对能够避让的走廊和文字，再评估整页摆位。[五岛正式回执](before.json) · [合岛正式回执](combined.json) · [合岛逐岛与整页检查](combined.audit.json) · [输出十段及共线复核](checked-pins.json)

期初生产 SHA-256 `9b9064a82de471b32c0b8481b6ef73866764d51beada1395c159de3d78191b98`，修改后 `855067c1554967da41ece75156c9893ff10688abe367ae3c07cf34de4919319b`。改前两项真实功率岛回归 `2 failed, 1 passed`。改后完整的四个点名文件 `49 passed in 2.98s`。隔离变异 A 关闭占脚筛选 3 红/3 绿，B 去掉具名拒绝 2 红/4 绿，C 按侧移前本体检查 1 红/5 绿，D 把下一只附件仍会移动的暂态脚也计入 1 红/5 绿。C 的边界负控仍绿，D 的唯一红项为双附件。未改网表或阈值，未跑全量或操作真机。

```powershell
python -m pytest -q -p no:cacheprovider --basetemp=.tmp_pt_tap_occupancy_final tests/test_draw_attachment_covered_pin.py tests/test_draw_attachment_foreign_pin.py tests/test_700h_chain_attachments.py tests/test_700q_main_path_anchor.py
python evidence/draw-tap-occupancy/check.py
python evidence/draw-tap-occupancy/mutations.py C
```

使用项目源码及 .venv 的依赖；变异 A/B/C/D 各自只在独立进程加载引擎源码副本。[聚焦测试](final-tests.log) · [最终侧移变异](final-mutant-C.log) · [双附件变异](final-mutant-D.log)
