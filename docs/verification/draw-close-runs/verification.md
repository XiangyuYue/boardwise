# Test V4 电机、蜂鸣器的离线布线验收

使用现场 CircuitSpec、PresentationSpec、实测符号书和同一个 1170 × 825 页框。现场资产前缀为 p17_motor、p18_buz，原生截图标题栏分别标 P16、P17。下表均取正常编译的首候选。

| 岛内几何（EDA 坐标单位） | 电机 | 蜂鸣器 |
|---|---:|---:|
| 目标网 | MOTOR_OUT1 | BUZ_K |
| 目标线长 / 两端曼哈顿距离 | 260 / 180 → 100 / 90 | 520 / 210 → 220 / 210 |
| 与对照网的最近间距、该间距处最长平行投影 | GND：5、80 → 10、5 | LED_A：5、140 → 5、10 |
| 全部异网线段对在间距 ≤5 处的平行投影长度之和 | 225 → 25 | 140 → 30 |
| 岛内交叉数 | 6 → 4 | 1 → 0 |
| 全部导线长度 | 1350 → 1230 | 1625 → 1335 |
| 折点总数 | 19 → 18 | 10 → 13 |
| 全页单段最大额外绕行 | 100 → 100 | 310 → 50 |
| 源网逐脚接线及分区 | 15/15 | 13/13 |

独立从 CLI 重编，两个首候选与已目检预览对应的计划逐字节相同。独立从计划的导体、旗标和引脚几何重建所有声明脚的连通分区，两例均无额外或悬空声明脚。输入和几何摘要见同目录 measurements.json。

```powershell
foreach ($case in 'p17_motor','p18_buz') {
    .venv/Scripts/boardwise draw compile --circuit ".tmp_smartlock/$case.circuit.json" --presentation ".tmp_smartlock/$case.presentation.json" --profiles ".tmp_smartlock/${case}_profiles.json" --page-box 0,0,1170,825 --out ".tmp_draw1205_primary/$case" --json ".tmp_draw1205_primary/$case.json"
}
```

机器合法性已过。逐岛目检时，电机插头与同侧两输出脚的关系更直接，但控制脚标签邻近电容文字，左侧通道仍挤。蜂鸣器负载线大幅缩短，栅极网络仍走外侧，LED 与蜂鸣器周边文字仍近。两页均有大面积空白，最小文字间距为零。原生宿主文字、Test V4 活页网表和最终视觉待验。P44 四项均为 unverified。

回归覆盖了 A* 邻轨定价、两种直角拐法、信号次序、电源与显式主干次序、双信号端子的姿态及异侧宿主负控。独立变异关闭邻轨定价或普通网排序，各自 1 失败 / 3 通过。中途版本禁用面向宿主，2 失败 / 4 通过。最终版抹去宿主同侧限定，1 失败 / 6 通过；固定取首姿态使原姿态丢失，2 失败 / 5 通过。每次复制还原后核对 SHA-256。最终聚焦运行 58 项通过，命令如下。

```powershell
<local>/Python314/python.exe -c "import site,sys; site.addsitedir(r'<local>/boardwise\.venv\Lib\site-packages'); import pytest; sys.exit(pytest.main(sys.argv[1:]))" -q -p no:cacheprovider --basetemp=.tmp_pt_draw1205_primary_accepted tests/test_draw_close_parallel_runs.py tests/test_mixed_island_free_parts.py tests/test_mixed_island_grammar.py tests/test_labels_see_existing_flags.py tests/test_service_group_near.py tests/test_owner_rules.py tests/test_layer_rules.py tests/test_doc_claims.py::test_close_parallel_routing_claim_distinguishes_preference_and_page_acceptance
```
