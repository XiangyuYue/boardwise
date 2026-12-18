# G3b｜有明确原生 PIN 朝向的多脚轨，共用直出首段

从 `p3_rail_contact.md` G3b0 的实测几何出发。`evidence/p3/g3b0-stem/` 另造手绘矩形符号 7脚合成岛（不是现场题），三份候选审计均绿，却各7/10腿偏轴，U9.3 左向脚 (175,730) 往下，四脚电容横穿。`g3a-before.json` 还说明两最小题同向线重合 10/5。目标不是所有 signal 自动画线，也不是另起布线器。只处理有真实方向的普通原生多脚局部供电/地线的首次出线；按 S-22 的方向与共享结点规则复核，不能把脚尖从原图移走、折返穿脚、同向重复或以无解代过。没有统一长度判分线，栅格步长用于现有路由几何，不是制定新 lint 门槛。

先单独回归 `tests/test_p3_rail_stems.py`，独立矩形混合小岛，源坐标与首段、真实脚脚/脚旗连通、旗完整、显式结点、禁止正长重叠/折返，旧约定未声明方向者不代猜，不抄现场输入或依赖 evidence。隔离变异：撤向外首段、断真实脚、重复首段、漏结点，报应红和对照。实施限已有 drawcompiler 普通多脚同网连接，原框架、原真实占位和原闸；服务、强制通道、旧无脚旗、分簇、已给定线和无可信 PIN 记录者不重解释。不可硬编码题、器件名/坐标/网络、关闸、改题或滤光候选。主用预像看 diff 与独立合成复验；禁止同输入循环调参。

聚焦：`test_p3_rail_stems`、`test_p3_flag_contact`、`test_p3_flag_finish`、`test_p3_flag_replay`、`test_201a_flags`、`test_520b2_flag_seat_ladder`、`test_p5_flag_alternates`、`test_714b_isolated_opto`、`test_548d_flag_orientation`、`test_543i_flag_grid` 和 G3a 原点名。L2 用 p3_l2.txt 并追加两组新测及 G3a 指定旧节点。合成图必须先过再按有效修改重做真题离线；保留原始失败与全部既有门槛。
