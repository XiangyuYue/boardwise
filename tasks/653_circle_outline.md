# 653 — 圆/圆弧板框读取修复（任务书）

- 状态：**根因已钉死，实现中**。
- 归属：审查线；`parsers/epru.py` 的轮廓读取与 `rules/pcb/distance.py` 的披露文案。
- 报告：岳 2026-11-29《boardwise-圆板框误报》——ROBOT ctrl FOC 的圆板框（R=23 mm）
  被解析成 1 个点，「出板框」检查被静默跳过且误报「板框未闭环」。

## 1. 根因（已实测）

- 夹具 `tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2` 的板框是**单条 CIRCLE 记录**
  （`path: ["CIRCLE",0,0.3928,905.5118]`，R=23 mm）。`parse_epro2` 现产出
  `outline.points == [center]`（1 点）、`closed=False`。
- 单记录分支（epru.py:1360-1374）只用记录自身点表（CIRCLE = 圆心一点），
  **不用**早已存在的 `_ring_points(path)` 展开环（120 点正多边形，epru.py:1544-1553）。
- 多记录 ARC 缝合（bug98-A open-polylines chain）用记录自身点表（ARC 起止两点），
  整圆 = 两段半圆 ARC 时缝出的是一条直径（退化），同样被判「不是板框」。

## 2. 修复合同

1. **CIRCLE/ARC 展开优先**：`BOARD_OUTLINE` 记录的 `points` 少于 3 个时，若
   `_ring_points(path)` 给出 ≥3 点的展开环，则用展开环替代原始点表（单记录与多记录
   缝合都走这条）；原始点表 ≥3 的既有记录（polyline/R 形）行为一字节不变。
2. **读取失败措辞**：轮廓解析出 0/1 个点时，`outlineNote` 报「轮廓**读取失败**」
   （工具问题），不得报「板框未闭环」（板子问题）。既有多段开放折线/退化轮廓的
   「未闭环」措辞只在真实开放/退化时保留。
3. **面积可算**：展开环后 ROBOT 圆板（R=23 mm）的 `board area` 必须可计算
   （多边形面积 ≈ πR²，容差按现有多边形面积公式，不得 UNMEASURABLE）。
4. **出板框检查恢复**：展开环 `closed=True` 且 `MIN_OUTLINE_CORNERS` 通过，
   出板框规则在圆板上真实运行（不是被跳过）。

## 3. 测试

- `tests/test_653_circle_outline.py`：ROBOT 夹具实测——outline ≥100 点、closed=True、
  bbox 直径 ≈ 46 mm（±0.1 mm）、面积 ≈ π·23² mm²（±1%）、`outlineNote` 不再误报；
  合成两段半圆 ARC 整圆（每段 2 个自身点）→ 展开环 closed=True；
  合成单段开放折线 → 仍报「未闭环」（负例不退化）；
  合成 0/1 点轮廓 → 报「读取失败」而非「未闭环」。
- 既有 bug98-A/B、126a/126b、off-board、board area 邻域测试全绿（不许为修复改旧断言，
  行为变化必须具名解释）。

## 4. 验收（主代理）

- ROBOT 夹具 `checkup` 相关段实测：`outlineNote` 与 `board area` 正确、出板框检查运行。
- 两项变异（CIRCLE 不展开、措辞回退）先红后 cp+SHA-256 恢复。
- 文档：本文件 §5、TASKMAP、PROGRESS、review-line。无 git 写（提交另批）。

## 5. 验收记录（2026-11-29）

- **修复**：`BOARD_OUTLINE` 记录自身点表 <3 点时，用 `_ring_points(path)` 的展开环替代
  （单记录与多记录缝合都走这条）；≥3 点的既有记录行为一字节不变。0/1 点轮廓在
  `engines/pcbreview.py` 报「轮廓读取失败」而非「板框未闭环」（任务书原写 distance.py，
  实测措辞产出于 pcbreview.py:1423-1427，distance.py 无此句且其指纹钉 rules/ 文件，
  已按实际落点修正）。
- **ROBOT 实测（主代理）**：outline **120 点、closed=True**，bbox **46.0×46.0 mm**，
  多边形面积 **1661.141 mm²**（π·23² = 1661.903，ratio 0.99954），`outlineNote` 不再误报，
  出板框检查真实运行（全在板内、无 finding）。
- **测试**：新文件 9 例；邻域 **419 passed / 1 skipped**（bug98A/B、126a/b、187a、188a、
  125、164c、133b/c、017、189c、101）；旧断言零改动，两个旧「未闭环」负例保持。
- **主代理两项变异**（先红后 cp+SHA-256 恢复并复绿）：① 展开环禁用 → 红 5
  （ROBOT 4 + 两段半圆）；② 读取失败披露抑制 → 红 2（one-point/no-point）。
- **附带裁定**：`board area` 的 bbox 口径（46²=2116 mm²）与多边形面积（1661.14）是两个
  不同指标，各自正常可算，不改 foc.py。
- **未覆盖（具名）**：多段 ARC 非整圆的混合板框（圆角矩形已有 bug98-A 覆盖）、
  真机在线轮廓、2 点开放折线沿用「未闭环」措辞（合同外）。
  另两项环境备注（陈旧 .checkup.lock 的 pid 接管、DSH 调用侧超时）属独立议题，未在本批。
- 无 git 写（提交另批）。
