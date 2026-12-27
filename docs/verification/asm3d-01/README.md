# asm3d-01 批次证据索引（审查线 assembly3d 3D 装配干涉检查）

- 任务 worktree：E:/boardwise/.tmp_wt/asm3d-01（分支 task/asm3d-01，基线 a98200a096ef69c9137aedc34d3f302f4ebc1cad）
- 交付代码：src/boardwise/assembly3d/（纯 Python 标准库，独立 python -m boardwise.assembly3d 入口）
- 使用手册：docs/assembly3d.md
- 测试：tests/test_assembly3d_core.py（9 项，含 2 项视觉配色/15% 视图留白测试）+ tests/test_assembly3d_cli.py（2 项 CLI 子进程测试），受控合计 11 passed

## 证据文件

- `test-run.log`：最终干净源码经 `swarm_task.py run-tests --mode focused` 实测输出（9 passed，含 result.json 中 targets 双文件清单说明）。
- `mutation-check.md`：2 处因果变异先红后恢复记录（cp 文件复制备份/恢复 + 原始/备份/恢复后 SHA-256 完全一致核对，未用 git checkout/restore）。
- `closeout.json`：closeout 审计报告（最终 closeout 亦在提交后无改动重跑确认 ok=true、无未提交/未跟踪尾差）。
- `make_demo.py`：纯标准库生成 LZGJ 风格圆形双板演示（MCU 控制板 + 功率板，含中文名 ZIP + 中文名 MTL 包、parts JSON），并调用 CLI 产出全套产物。
- `demo/`：演示输入 OBJ/MTL/ZIP/parts JSON、`demo-run.log`、`demo-summary.json` 及 `demo/out/` 全套输出。
- 3D 视觉配色约定（v2 视觉小修）：A 侧碰撞器件本体浅蓝、B 侧碰撞器件本体浅橙，鲜红仅画真实重叠 Z 区间 × 命中网格棱柱（深红细描边）；总览引线指重叠区，特写蓝/橙引线分别落在真实可见蓝/橙本体像素上；右上俯视图按 A/B 全三角面 XY 顶点包围盒外扩 15% 留白；右下剖面去除自动刻度数字，只画基准虚线+独立行标签与右侧净距 S / 重叠 Δh 箭头。

## 演示几何与实测预期对照（S = 5.0 mm）

- 下板 A（MCU控制板）：半径 41mm 圆板，基板局部 z∈[-1.566, 0]，顶面 z=0。
- 上板 B（功率板）：半径 41mm 圆板，基板局部 z∈[-1.662, 0]，TOP 面朝上；朝下的下挂器件在 z<-1.662 区间向 MCU 板伸出。
- **CN7 ↔ Q10（主干涉 1）**：CN7 为 18×7mm、高 4.26mm 长条，绕 Z **斜摆 158°** 于 (13.6, 34.8)；Q10 下挂封装跨压在斜条边缘，实测最大插入深度 **1.10 mm**、净高缺口 **1.10 mm**、建议 S≥**6.10 mm**、重合面积 ~19.51 mm²（斜交非矩形重叠区，总览右上图为斜长条真实网格投影）。
- **U10 ↔ U16（主干涉 2）**：U16 压入 U10，实测插入 **0.80 mm**、建议 S≥**5.80 mm**、重合 8×8 mm。
- **MCU控制板基板 ↔ P12（扎入基板演示）**：P12 长针穿透 S 扎入下板基板内部 z<0，实测插入 **0.65 mm**、建议 S≥**5.65 mm**。
- **L8 ↔ L1（0 干涉对照）**：L8 底端与 L1 顶面留 0.25 mm 空气净隙，默认 clearance=0 下不误报（出现在 HTML 拖小 S 滑块的对照中）。
- **CN2 ↔ CN2（自配对豁免）**：演示命令显式传 `--self-mate CN2`，其啮合重叠（实测 ~3.0 mm）不进入 `collisions`，如实披露在 `excludedPairs`（MD 第 4 节同步列出）。默认不传该参数时工具不排除任何对象。
- 演示一次运行耗时：总耗时约 2.4s（解析 ~0.004s，检测 ~0.06s，渲染与导出 ~2.0s）。

## 已知边界

- 区间法依赖 OBJ 三角形外法线绕序基本正确；对未闭合尾段采取「宁缺勿假」丢弃策略，因此缺顶盖不会翻转出假实心带，但极端内翻壳体可能少报薄区间。
- `suggestedMinShiftMm` 为 XY 包围盒快速单向估算，精确 Z 向加高缺口以 `requiredGapMm` 为准。
- HTML 为纯内嵌 WebGL1（TypedArray base64 解码），零外部脚本/网络引用；本批通过结构断言与数据回读验证，未在受控测试里驱动 GUI 浏览器（纯离线纪律）。用户双击即可在本地浏览器交互旋转与调 S。
