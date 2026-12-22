# 068Q2a · 两个目标焊盘之间的铺铜证据

1. **起因**　[Q1g](review_quality_068q1g.md) 中仅铺铜和无铜桥两例均为 `NOT_PROVEN`。[原始对照](../evidence/068q2a/geometry-before.log) 显示仅给 `pour_connectivity` 留下 `POUR` 声明也可能合岛。需区分区域设定与实际填充，并核实指定两端是否同时落在同一铜岛。
2. **基线**　主仓 `5c572a4` 混合工作树。封存的 Q1b 三板与 Q1g 清单先验 SHA。安规恢复见 [Q1h](review_quality_068q1h.md) 和 [Q1i](review_quality_068q1i.md)，与本批评估工具分开。
3. **文件域**　新建 `tools/review_quality_068_return*.py`、`tests/test_068q2a_*.py`，补充三处审查任务入口。本地验证只写 `.tmp_068q2a/`、独立测试临时目录、`outputs/review/068q2a/` 和 `evidence/068q2a/`。两子任务分别限于合成输入与查询，互不改对方文件。
4. **验收**　复用现有解析、铜岛测量、`pcb net-path`。原三板加仅声明、填充缩短、分片、异层、旁侧独立岛五组。检查同名、挖空、缺端点、不同网、不同层。对照有无实际填充时两个目标的岛成员。原命令及退出码必须保留。两次复跑核对原件与报告。点名 `tests/test_068q2a_*.py` 和 `tests/test_550_pcb_net_path.py`，两项以上独立变异要使断言失败，复制恢复并核 SHA-256。检查渲染、链接与逐项判据。
5. **边界**　开发集只读几何证据。禁止改动旧样本、共享层、生产规则和路径合同。不判断开路、电流分布、回路阻抗或整板合规性。不跑全量、真实工程、真机或网络，不做 Git 写、移动、删除或发布。
6. **预算**　主代理每批 60 步以内，子代理各 24 步或 14 分钟，交接列出命令、实测、边界与后续动作。

## 两端证据

[八板几何和原命令](../outputs/review/068q2a/run-1/report.html) · [逐岛成员及坐标](../outputs/review/068q2a/run-1/summary.json) · [验收与复现](../evidence/068q2a/ACCEPTANCE.md)

GND 上两个顶层焊盘 J1.1、J2.1 相距 300 mil。`trace` 有直线，撤去填充仍同岛。`pour`、`extra_island` 只有加入实际填充才同岛。无铜桥、仅声明、填充缩短、同一结果分成两片、填充移到底层五组均未证实。原路径命令仍为 1 组 `CONNECTED`、7 组 `NOT_PROVEN`。

`split` 与 `extra_island` 都有两个岛。前者的两个焊盘各属一岛，后者两个焊盘同在第一个岛。以端点成员定位可区分两者。两片填充允许共用记录 ID，重名焊盘、未识别铜层、退化轮廓不能补出连接。

`tools.review_quality_068_return_query.query_return(board, net, start, end)` 接受已解析单板。当前比较范围为焊盘、走线、过孔以及能读取铜层和环的 `POURED`，排除 `POUR`、`FILL` 和 `POLY`。实际应用还需验证过孔跨度、物理层和解析缺口。下一组对照可只改变一枚接地过孔能否到达目标层，分别记录跨层与同层证据。生产审查尚未接入，旧覆盖矩阵保留原值。
