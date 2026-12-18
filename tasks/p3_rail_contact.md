# P3-G3a / G3b0｜多脚轨的接触与首段

T1b 后四题单次求解存档 v1。M14、M30 原闸 6/3 个正例，M14 手术移除地旗引线后（旗未删，H1.3 至 C17.1/C12.2 的原地干线保留）硬、文法仍空。`check_grammar` 的 `_power_flag_findings` 只看同名；`readability` 的 conductor_pins 读金属，不像 group_of 经同名合并。仅加强已有地/电源有成员在场的原文法义务：真锚点接同网成员或在接到该成员的真实导体上，不能用悬空符号、孤岛导线或同名远端旗替代。一个有效旗能覆盖同网多脚，不改 571A 的计数、不要求每脚插旗，不改合法脚上直落、标签例、缺件与未放置既有边界。无需新增硬拒种类。新测 tests/test_p3_flag_contact.py，先红后绿；点名 053B 的 test_a_rail_the_plan_draws_without_a_flag_is_reported、572A 的 test_h2_a_ground_drawn_as_labels_gets_a_flag_obligation_finding、714B、P3 ownership。撤锚点检查、改用同名导通或只查有线、撤合法脚尖，主隔离复验。只复查 v1 原存档，不重编。

G3b0 只读定位多脚同网首段：M14 六张、M30 三张均有偏轴；M14 VCCSREER、M30 GND 还存在短段重合。S-22 要共享直出、在结点分支；不得用硬编码例题、改姿态、换规格、删旗、扩大页框、放松原闸或只滤掉所有候选交差。先查现有生产入口和约束，另批再做最小修复。M08 多源 VBUS 未选，M23 +3.3V 候选全拒，不能混作最小题通过或以超时解释。

G3a 亲审补充：具名成员按现有 canonical pin 核对，接触检查不能使旧地网样式冲突消失；点名 `tests/test_571a_uniform_gnd.py`。同一文法读回只求一次导体表，不在每个网络重建。
