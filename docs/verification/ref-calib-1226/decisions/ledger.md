# ref-calib-1226 决策与事实台账

| 类型 | 条目 | 内容与证据指针 |
| --- | --- | --- |
| USER | 目标与授权 | 岳 2026-12-26：C1/C2/C3 全做；通用编译器扩充作废；绘制优先审查协同；批准丙隔离离线运行、单 C 号拉库、隔离新 .eprj3 官方 validate；禁碰 /test v4 与真实工程 |
| FACT | 参考二进制与确定性 | easyedatool v0.3.1 SHA 639941244fe28529b194dbd7e31a8bf5833a0bf509c946cf9c29263c06480991；固定 time 下 5 题 pages_erc 与 pages_nodrc 的 .esch2 逐字节相同（metrics/determinism_erc_on_off_bytes.json） |
| FACT | LCSC 限流与离线替代 | 前 17 C 号成功缓存；第 6 次 HTTP 403 后零联网重试。mcu C5 用缓存 C15849（C0603 封装替代已披露）；opto_iso J1/J2 自建 TERM2P_396_SELF（ic=true）+ 3.96mm 双焊盘（水平脚形状影响已披露） |
| FACT | 参考核心合同 | design-format.md:338 按库 designator 是否 U 定核心；[[parts]] 无 ic。变压器 T? 漏核心，库标 U? 的 4N60 与 220uF 电容误核心；dq 隔离副本改 3 个 designator 字段有效但仅作控制臂 |
| FACT | 官方 format validate | 17/17 页 ok=true, error=0, warning=1（COMPANION_MISSING 缺 CANVAS）+ info=1（REF_UNVERIFIABLE）；严格 0W 未达；LF 无 BOM、5 网格全过。须用 PowerShell Start-Process 文件重定向（Python Popen 本机超时，已停用）；岳 5 GUI PID 不变 |
| FACT | 参考 pages 与偏差 | pages 5/5 电气精确、0 短接、未提及混入 0、100% 正交、0 交叉/穿体/标题栏；但 S-16 核心根线打电源地网标、dq 有 90 度竖网标、flyback 块框距 20 且有重叠；纯铜整网连通网少（多靠标签断线） |
| FACT | 参考 C2 | --schematic-only 改值零邻件扰动、PCB 逐字节保留；插电容部分旧件动；逆序 parts 大重排；外部改 .esch2 重 gen 告警覆盖、layout --save 不产 [sch] |
| UNKNOWN | serve HTTP 接口 | 两次不同非保留端口均 0.127s 内 exit=1、Error: 拒绝访问。 (os error 5)，按权限纪律停试未绕过；caption/SchOp 写后回读仍 [U] |
| FACT | boardwise 辅助链 C1/C2 | draw compile 5 题 CLI ok=True 但 delivery.ok=False、4/5 走 topology search；MCU 多接 U1.63/64；flyback grammar=15, min_text_gap=0；S-22 低。离线 edit plan --move --layout 16/16 全拒（守卫有效但窄）；离线计划 edit apply 拒执行 |
| FACT | boardwise audit-page 口径缺口 | 漏并同组内部 T 接（MCU C1–C4 误判 NET1..4）；body/LINE 负 y 与正 sheet_box 混比误报 outside-sheet；只认 Value 漏 Name、把 valueVisible=False GND Name 当可见字、旗 unknown-flag-class（eprj3gen.py:1079,1934-1962；零 src 改动，报岳） |
| ASSUMPTION | 文字框估计口径 | 宽 textmetrics.advance、高 0.9fs、缺 fontSize 默认 10.0，仅作辅助指标并与亲看 PNG 及参考自报重叠交叉印证；boardwise 预览 5x7 点阵字不作字宽判据 |
| REJECTED | 排除路线 | jointcompile/wp-*/通用搜索扩编译器、硬凑拆岛调参、draft.py 手摆全图坐标当生产链、068D1c 把 R/C/D 标核心、参考 build.py 作产品初稿链 |
