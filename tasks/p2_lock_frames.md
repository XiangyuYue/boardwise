# P2e｜module / page 锁坐标口径的离线证明

基线 HEAD: `19ca008d2c4cbc431036bd28c033bdbb2ec9dd84`。工作树是有其他线改动的混合树，本批未改任何既有文件。新增仅：`tests/test_p2_lock_frames.py`、`src/boardwise/engines/lockframes.py`、`tasks/p2_lock_frames.md`、`.tmp_p2e_lock/`、`evidence/p2e-lock/`。既有源码与测试备份在 `.tmp_p2e_lock/bak_*`，哈希在 `.tmp_p2e_lock/source-sha256.txt`；关键文件：`pagecompiler.py` `484e5e1d...`、`drawcompiler.py` `047cdfcd...`、`islandlayout.py` `f8e496be...`、`islandcompile.py` `bf0dbbce...`、`readability.py` `305e1931...`、`presentationspec.py` `7421263b...`。

## 坐标公式与证明边界

编译后 `PageModule.origin` 是页面作用到模块局部图的平移：`page_point = frame_origin + module_point`；反之为 `module_point = page_point - frame_origin`。page 锁的 `(x,y)` 已是页面绝对坐标，因此 page 锁 `P`；module 锁的 `(x,y)` 是模块局部坐标，因此若目标页面点为 `P`，锁值必须为 `P - origin`。`lockframes` 仅做这两式及匹配检查，不布局、不生成第二编译器。`rotation`：module 锁携姿态，page 锁不携姿态，页编译器的 page 锁姿态取所绘模块姿态。

## 合成正控与负控

用既有 `test_056_pagecompiler` 的 `regulator_circuit/spec/module/library` 与生产 `pagecompiler.compile_page`，单模块 `pwr` 的基线实测 `ok=True, pages=2`、`origin=(150.0,740.0)`、`C1=(30.0,700.0,rotation=270,mirror=False)`，故 `C1` 局部点为 `(-120.0,-40.0)`，offset 非零：

- module scope：`UserLock("C1",-120.0,-40.0,270.0)` → `ok=True`，去掉输入 source 摘要后的坐标与模块 placement 和基线相同；姿态字段完全相同。
- page scope：`UserLock("C1",30.0,700.0,scope="page")` → `ok=True`，同样坐标/placement/姿态相同。
- 错误坐标解释：`check_lock_matches_part` 对 module 锁传页面 `(30,700)`、对 page 锁传局部 `(-120,-40)` 均抛 `LockFrameError`（该模块锁在生产编译器里作为局部锁可被接受，但图画不同，故不能仅以 `ok` 当同位证明；page 锁写局部坐标则被生产编译器以 `userLocks[C1@page]` 拒绝）。
- 锁互斥：module 两锁 `U1@(0,0)` 与 `C1@(0,0)` → `ok=False`，`presentation-poor`，失败同时点名两锁；page 两锁 `U1@(150,740)` 与 `C1@(40,700)` → `ok=False`，失败同时点名 `userLocks[U1@page]`、`userLocks[C1@page]` 并含 `disagree`。
- 岛路径：用既有 711H flyback 输入对 `islandlayout.island_blocks` 传 `UserLock("C13",580,400,scope="page")`，抛 `IslandUserLockError`，消息含 `@page`、`page-scoped`、`scope 'module'`，没有偷换 scope。

## 已跑命令与读数

只跑了授权 quick，单进程，`-B -X utf8`：

```text
.venv/Scripts/python.exe -B -X utf8 tools/release_check.py quick tests/test_p2_lock_frames.py
......                                                                   [100%]
6 passed in 1.35s
L0 quick passed  1.97s  E:\boardwise\.tmp_release_checks\v0.6.7\quick-87546f9a40\result.json
```

未跑 711H focused、未做变异、未跑全量/真机；quick 通过只覆盖新 6 项，不写成 L1/L2。

## 变异锚点（交主代理复验）

1. **忘加平移**：`src/boardwise/engines/pagecompiler.py:5938` 的 `_page_presentation_view` 中 `x=lock.x + dx, y=lock.y + dy` 改为 `x=lock.x, y=lock.y`。预期 module scope 正控在独立门检查处失效而红；本代理未执行变异。
2. **跳过冲突检查**：`src/boardwise/engines/pagecompiler.py:5034` 的 `_lock_origins` 中 `if abs(origin[0] - first_origin[0]) > 1e-6 or abs(origin[1] - first_origin[1]) > 1e-6:` 改为 `if False:`。预期 page 互斥测试因不再出现“两页锁 disagree”而红；本代理未执行变异。

## 边界与下一步

未在冻结 M27 上重跑；只读取了其 `M27/` 输入与历史结果以确认其为单模块 `mixed-island` 案例，不能把本次合成结果写成 M27 实物已验，更没有视觉验收。步骤上限已到，M27 实物复核脚本亦未落盘。下一步最小动作：主代理先按上两锚点做隔离变异并复跑 `tests/test_p2_lock_frames.py` 与点名 `tests/test_711h_island_user_locks.py`；若要接 M27，读取 `.tmp_boardwise_fieldlab/redraw/cases/M27/{circuit_spec,book,presentation_B}.json`，用 `pagecompiler.compile_page` 建基线后按本 helper 的公式生成同位双 scope，保留历史 `A/B.result.json` 对照，再由独立视觉/真机复核。
