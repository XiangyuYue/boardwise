# 700AF 主代理验收：共享结点合同已证，P5 视觉拒绝并停止

日期：2026-12-04。

## 结论必须分两层

1. **700AF 生产合同（离线）通过本批聚焦验收**：显式 `wirePaths` 支持同网共享直出干线的两种窄锚，after 投影写出 `LayoutJunction`，既有异网、未声明 T、双端改锚、循环/歧义和正长度共线继续拒绝。
2. **P5 不交付、视觉拒绝**：机器 after-proof 与 32+2NC 全通，但独立上下文在诊断渲染中确认 LED_K 文字叠印、文字证据不一致、位号/值未校准，以及 w28 的小折返。主代理亲看局部放大后同意拒绝。没有 apply、EDA、native、发布或“绘图完成”声明。

`evidence/700af/p5/result.json` 是机器生成的 `visual: unverified`，未手工篡改；独立拒绝结论另存 `evidence/700af/independent-visual/VERDICT.md`。

## 1. 生产实现与边界

只改 `src/boardwise/engines/moveblock.py`，新增 `tests/test_700af_shared_wire_junctions.py`；`agentadjusted.py` 仅同步 docstring。没有 ChangePlan / after-input schema、CLI、router 或第二套模型变化。

两种例外仅适用于 v2 + attachment path + 显式点列，每根最多一个：

- 分支起点落在唯一、非空同网 sibling declared path 的严格内部顶点；依赖有根、无环、无歧义，after 从受影响 `pointsAfter` 派生 `LayoutJunction`；
- 终点落在唯一、未受影响、非空同网既有导线端点；touched sibling 旧端点、异网、歧义均拒绝。

共享段只画一次。`_sibling_route_problems` 仍先拒共线重叠，仅放行已验证的精确 branch-start/trunk-interior-vertex。`LayoutJunction` 不从 before 的无关 T 或异网关系派生。

生产 SHA-256：`57BB765542BF99C16B27E9A68F325C162A7E0A9EA52E584E8AC91F90A00C2AB6`。

## 2. 聚焦测试与主代理变异

最终合并命令：

```
.venv/Scripts/python.exe -m pytest tests/test_700af_shared_wire_junctions.py tests/test_700ab_attachment_move_to.py tests/test_700z_agent_wire_paths.py tests/test_700v3a_sibling_routes.py tests/test_700v2_repose_after.py tests/test_700s2_move_after.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_700af_main_restored
```

恢复后读数：`148 passed in 4.34s`。文档声明钉：`65 passed in 4.88s`（`.tmp_pt_700af_docs`）。

主代理在真实工作树做三项变异，均以 `.tmp_700af/main-review/moveblock.final.py` 用 `cp` 恢复并核对同一 SHA：

| 变异 | 预期红 | 恢复 |
|---|---|---|
| 关闭 sanctioned T 放行 | `3 failed, 19 passed` | 哈希一致 |
| 关闭未受影响同网端点候选 | `2 failed, 20 passed` | 哈希一致 |
| 关闭 after junction 派生 | `1 failed, 21 passed` | 哈希一致，随后 148 passed |

兼容性复核另发现子代理首轮把 move-to 目标误当原 far endpoint：`5 failed, 57 passed`。已退回并用同一个 `_boundary_target_point` 统一预校验和主循环，新增两条回归后上述 148 全绿。这个回归没有被隐藏或归为“非本批”。

## 3. P5 机器回执

复算脚本：`.tmp_700af/p5/run.py`，SHA-256 `576DCC2AF84EBD27AA0F8594865BFC185A1008C5895E693D63DDFCE5FD3685BD`。只读 700Q/700N 合成输入，不连接 EDA。

最终路径：

- w24：`(1015,310)→(1005,310)→(1005,335)→(965,335)`，2 弯；
- w25：`(1005,335)→(1065,335)`，从 J1 分支，0 弯；
- w28：`(1015,300)→(985,300)→(985,305)→(990,305)`，2 弯；
- w23：`(1125,305)→(1150,305)→(1150,335)→(1135,335)`，2 弯，接既有 w27 的 J2 端点；
- l10 永远 `keep`，anchor 仍为 `(990,305)`。

机器读数：`review.ok=True`、整份 proof 重算一致、32 required + 2 NC、missing/extra/unwired/wiredNc/pinsNotInSpec 全空、partitionEqual=true、hardViolations/softFloor/collinear/90° crossings 全空。J1=`FB_SENSE@(1005,335)` 恰好新增一个；首段 w24 左 10、w28 左 30、w23 右 25、w27 右 30；七个负控全部具名拒绝。

证据哈希：

- plan：`024623B0D314C7AA8E413E85FD06EC62B3D15DC396DFC0AD84C8DF3D5BB5CEE3`
- after-proof：`66810E93DC3AD4978198EFF40F3676D145D3E7400C9AFACC0BAB063BC11543E7`
- result：`EC9A8CCCEE42327F4BF2C35501A166FE2E1B15597FB03B67F6A241210EC03365`

这些只证明机器条件，不证明视觉。

## 4. 独立视觉拒绝（主代理已亲看复核）

独立代理只拿图、产物和复算入口，做了 pin 几何、J1 度数、J2 端点、共线/交叉、plan hash 与两套缩放渲染的反证。完整报告：`evidence/700af/independent-visual/VERDICT.md`。

主代理随后亲自打开 `crop_ledk_4x.png` 与 `crop_right_4x.png`，确认以下拒因真实可见：

1. `LED_K` 的 K 与 U4.2 脚号叠印，文字不是清读状态；
2. 文字被 w28/w24 的两根线夹住，墨迹余量约 1 unit；
3. 渲染文字位置 `(1000..1022.6,300..310)` 与模型 label box `(959.4..982,300..310)` 相差约 40.6 units，文字证据不一致；
4. profiles 没有已校准的位号/值文字锚，整图不能可靠读出 R7/R8/U4 的归属；
5. w28 末端 `(985,305)→(990,305)` 是 5 units 反向折返，虽通过机器闸，视觉上仍应拒绝；
6. R9.1 `(920,335)` 的三导体无 junction 是 before 已有读法，不是本批新引入，但不能被本批隐去。

诊断 PNG 已保存，不作为交付图展示：

- `evidence/700af/p5/after-page.png`，SHA `554D77543149CE36754869AB7DF3319D9E5F0DDE9BDFB2AB163674AF24F04F87`；
- `evidence/700af/p5/after-feedback-zoom.png`，SHA `EAE6C9557DCB81FF125571F30DF610DA685F8FDF2157F711C7FCF433D7E93DE1`。

## 5. 停止原因与下一步最小动作

当前约束是标签不动、器件不再挪、每根至多两弯、文字不删不藏。独立拒因已经超出“再改一根线”能可靠解决的范围：文字/profile 未校准，native 根本未验收。继续试坐标只会重复 700X3 以来的“机器绿、视觉坏”。

因此本批在这里停止。下一步最小动作是另批先校准 U4/R7/R8 的 native 文字锚并修正 label bbox 与渲染的一致性，再重画无折返的 w28 并重新独立视觉；R9 的 before 既有结点读法单列，不夹进本批悄悄改图。

本批使用两个子代理：一个实现生产与测试，一个独立视觉/复算；主代理完成兼容性抓回归、关键 diff、三项真实树变异、P5 实跑和亲看拒绝证据。未跑全量 pytest/connector/dsh-plugin/Rust（这些域无改动，本批不是发布验收）；未连接 daemon/EDA，未 apply/save，未 git 写、删除、移动或发布。
