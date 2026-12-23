# D2 P07 第 2 轮有界修正报告（停止交接：离线联合闸未过，未落画布，未验收）

> 状态：**停止交接 / 未验收（STOPPED / NOT ACCEPTED）**。严格遵守「离线闸不过绝不落画布」：第 2 轮未执行 `draw plan` / `draw apply`（`r2_plan.json` 不存在 = true），测试页 `2e2aa107ff1f4ba7` 保持 Step B `draw discard` 后的**空页状态**。本 builder 不代签视觉关。

## 1. Round-1 机器读数、S-20 判废与证据归档（Step A 已完成）
- Round-1（commit `bc08556e7dc3f60ea13142e535e43354e3b166de`）机器两关曾全过：compile/plan/apply 无 `--force` `ok=True`、`verificationOk=True`、Protel2 7/7 脚连通与导出模型复核全对、负控先红后绿、lint `0E/0W/1I skipped=[]`（详见 `round1/REPORT_R1.md`、`round1/apply_summary.json`、`round1/protel2_audit.json`、`round1/lint_report.json`）。
- 独立 critic（memberId `8b4b41fe-cde8-41d3-b52a-d7eeed41a3eb`）给出 `VERDICT: FAIL`，唯一判废项 **S-20 [硬]**：R1 值 `1k` 与位号同叠本体上方（非左上/左下）；R2 位号与值同列置于右侧（非左上/左下）；两电阻一横一竖不享密集支路变体。其余逐脚 S-22 首段沿轴、旗挂点、字 0° 零重叠、读向均被 critic 判 PASS。
- 根因：Round-1 `inputs/presentation.json` 多写 `partTexts: {"R1":"above","R2":"below"}` 覆盖了 S-20 默认字位（把位号与值两行推同侧）；离线 `readability.check` 未把该 spec 覆盖识别为硬拒（机器尺与 S-20 视觉硬项空隙，如实记录）。
- 归档位置（本 worktree 跟踪目录 `docs/verification/d2-p07-native/round1/`）：`REPORT_R1.md`、全部指定 JSON、`inputs/` 三个 JSON、`SHA256SUMS.json`（字节级 SHA-256 复核全部一致 = **true**）、`VISUAL_CRITIC_VERDICT.md`（critic 原文逐字归档，首行 `VERDICT: FAIL`，附 memberId 与坐标拒因补充）、`PIPELINE_STATUS_NOTE.md`（`coroutine raised StopIteration` 为早先中断残留键的核查说明）。
- Round-1 原生图本地归档（不进 git，行内代码路径）：`E:\boardwise\evidence\d2-p07-native\round1_p07_native.png` 与 `E:\boardwise\evidence\d2-p07-native\round1_p07_native.svg`（原 `p07_native_final.*` 未删除）。

## 2. Step B：生产 `draw discard` 撤回与 census 归零证据（已完成，`bridge-real` 锁内）
- 身份核验：焦点工程 `/test v4` / `test v4`，`projectUuid=1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`；只允许页常量 `ALLOWED_TEST_PAGE = "2e2aa107ff1f4ba7"`，断言不在 11 个 `FORBIDDEN_PAGE_UUIDS` 内；`doc.open` 后轮询 `sys.identity` 确认 `activeDocument.uuid` 匹配、`consistent=True` 并等 1.2s 复核。未调用 `sch.doc.new`。
- 执行命令（无 `--force`）：`boardwise draw discard E:\boardwise\.tmp_wt\d2-p07-r2\docs\verification\d2-p07-native\round1\plan.json --page 2e2aa107ff1f4ba7 --project "test v4" --save --json E:\boardwise\.tmp_wt\d2-p07-r2\docs\verification\d2-p07-native\r2_discard.json`
- 结果：`exit=0`（非 exit 4 guard refused），实时 `sch.geometry` census：撤回前 `{parts:3, wires:5, flags:3}` → 撤回后 **`{parts:0, wires:0, flags:0}`**（见 `r2_discard_and_census.json`、`r2_discard.json`）。
- 重新聚焦 + 1.2s 后跑 `boardwise draw preflight --project "test v4" --page 2e2aa107ff1f4ba7 --json .../r2_preflight.json`（不带 `--page-box`）：`ok=true`，`pageUuid=2e2aa107ff1f4ba7`，`pageBox=[0,0,1170,825]`，`keepouts=[[460,10,1160,190]]`。

## 3. Step C：去掉 `partTexts` 离线编译与 S-20/S-22 联合闸（未过 → 停止，未落画布）
- 最小 spec diff：从 `inputs/presentation.json` **删除 `partTexts` 键**（其余字段最终保持 Round-1 原样，见工作输入 `inputs/presentation.json`；`circuit.json` 与 `profiles.json` 与 Round-1 SHA-256 完全一致，未动网表/profile/阈值/页框/`src/`）。
- 去掉 `partTexts` 后的实测规律（全部基于生产 `draw compile` 离线候选与 `drawcompiler.textmetrics.symbol_rows` 核对）：
  1. `textPlacement: native-attr` 下 R0603 字框来自 profile 原生 `texts`：`rotation=0` 时 ref 局部 `(-10,5)`、value `(-10,-15)`（左上正上方 / 左下正下方，满足 S-20）；`rotation=90` 时 `(7,0)/(7,-10)`、`rotation=270` 时 `(10,0)/(10,-10)`（右列，S-20 不过——**R2 Round-1 右侧字列直接由 `userLocks` 的 `rotation=270` 原生姿态造成**）。`symbol_rows` 另给出 `rot=180` 或 `mirror=True` 时参考框为 `(-10,5)/(-10,-15)`。
  2. 满足 S-20 字框的姿态下，R0603 的 GND 脚（pin 2）朝**水平**（如 `rot=0` 时朝右 `outward=(1,0)`）。`drawcompiler` 旗位放置 `_place_flag` 先走直落竖向梯级 `_flag_anchor`（GND `natural=-1`），直落无遮挡即直接返回 `lead=[tip, (tip_x, tip_y-25)]`（水平段长度 0），而 `_axis_lateral_needed` 条件要求 `escape == direction`（引脚本身竖直朝旗）故不触发水平脚 lateral 分支，最终 `test_p3_rail_stems` S-22 报 `turned at the toe to (0.0, -25.0)`。
  3. 已实测的离线调整（详见 `r2_offline_attempts_summary.json`、`r2_s20_offline_check.json` 与主仓本地 `r2_cand_*` 预览目录）：
     - 仅去 `partTexts`（`R2` 保持 `rot=270`）：`R2` S-20 不过、`min_text_gap=0.0`。
     - 去 `partTexts` + 放开 R1/R2 rotation（`R2` 座位仍锁在 `(250,460)` 转水平 rot0）：**S-20 两件全过**（`s20OK=True`），但 S-22 3 处脚尖急折（MID 两脚尖同在 x=230 直折、GND 直落）。
     - `sidePreferences.gnd` 改为 `right`/`left`/`top`（`R2` rot0 在 `(270,500)`/`(290,500)`）：S-20 仍全过、`mtg=7.438`、readability `0` 硬违例，但 `R2.2` 仍报同一条 `turned at the toe to (0.0, -25.0)`（该键不控制 `_place_flag` 的直落路径）。
     - `flagShareGroups` 合并 GND 单组 `[["U1.2","R2.2"]]`：`draw compile` `ok=False`（拒绝）。
     - 多组 `userLocks` 位置/姿态调整（16+ 组）与 legacy `textPlacement` 移除对照：均未同时通过 S-20 + S-22 + `min_text_gap>0` 全部门（连续多轮无新突破，触发 brief 停止线）。
- **离线 S-20 单独已达成的字位坐标证据**（来自离线候选 `draw compile` 的 `layout.json` 实测，**未落画布**；坐标系为原理图 Y 向上，`bbox=[left,bottom,right,top]`）：

| 器件 | 本体 bbox | 位号 ref bbox | 值 value bbox | ref底-本体顶 | value顶-本体底 | ref/value dx_left |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | `[199.5,495.5,220.5,504.5]` | `[200,505,209.136,515]` | `[200,485,207.549,495]` | 0.5 | -0.5 | 0.5/0.5 |
| R2 | `[259.5,495.5,280.5,504.5]` | `[260,505,269.136,515]` | `[260,485,267.549,495]` | 0.5 | -0.5 | 0.5/0.5 |

- 上述离线候选虽然 S-20 达标，但同时存在 S-22 脚尖急折（不满足 brief 联合离线硬闸），故**按 brief 规定停止，绝不把离线不过候选落到画布**。

## 4. 第 2 轮画布状态与机器两关读数（如实披露：未执行 Round-2 落图）
- 第 2 轮 `draw plan` / `draw apply`：**未执行**（离线联合闸未过，执行 `r2_solve_offline.py` 失败即退出，不进入锁内落图脚本）。
- 画布当前状态 = Step B 完成时的状态：测试页 `2e2aa107ff1f4ba7` 经生产 `draw discard` 撤回 Round-1 图元并 `--save` 后，实时 `sch.geometry` census `{parts:0, wires:0, flags:0}`；此后无任何 bridge 写操作（离线 `draw compile` 不连 daemon），未写入任何 11 个既有页 UUID、未新建页、未 kill/restart daemon。
- 因此本轮**没有**新的 Round-2 Protel2 保存后逐脚读数、负控、lint、P44 或 `p07_r2_native_final.png/.svg`（这些文件不存在，不用 Round-1 旧数冒充）。Round-1 对应读数已在 `round1/` 归档备查。

## 5. `tasks/draw-line.md` 台账处理与给 Integrator 的原位替换文本（Worker 不改热文件）
- 当前树 `tasks/draw-line.md` 相关原行（供 Integrator 精确匹配，Worker 未改动该文件）：

```text
L16: - **当前编译链真实读数**：P07 声明型内联与上游 opt-in `enrich_auto_first_draft` 已在 `main`（离线原尺 `P01–P08` + `hiddenA` 显式声明 15/15 过尺；`P07_chain` 裸输入引擎仍 abstain）；归档光耦离线 `ok=True`（电源旗 profile 已补、`native-attr` 文字可消 grammar），但**整页原生落图三关未做**；MCU 脚映射经 D3 只读侦察裁定：068I/717A 实际资产为 STM32G431RBT6(C431633)，`BOOT0_N` 接 `U1.12(PA0)` 属源网表脚功能冲突而非解析器 bug（证据 `docs/verification/d3-mcu-pinmap/REPORT.md`）；原设计应改接 61 还是改网名仍待确认。
L17: - **候选与 WIP 状态（本地 `main`，未 push）**：D1 受控模块 `src/boardwise/engines/eprj3gen.py`、D3 只读侦察证据、D4 `boardwise_draw_workflow` 工作流与 `tools.guard` 前置闸已合入本地 `main`（L2 `release-4621ee418f` 通过，未 push）；D4 原 WIP 分支 `wip/dsh-draw-workflow-unfinished` 保留未删（其有效改动已移植修复合入），`wip/drawapply-carrier-legs-untested` 仍未合入未动。D1 本批交付受控模块（未接 CLI、未跑官方 `format validate` 与原生三关）；D2 光耦/P07 原生整页三关仍未做（须授权 `test v4` 空页与在线配对）；700AO/P7 未验收锚与「新自动整页须逐案批准」边界不变；不承诺跨题型模板换皮泛化。
L95: 1. **自动首稿追平（068D，第一优先）**：候选 A `P07_chain` 的串联内联 U 形绕行（`bends=3`）与候选 B 归档光耦自动首稿的 SIG 标签框偏离锚点 / VCC 缺电源旗 / 值框贴压本体 REFUSE，按排期二选一先派；按 068D 先验普通电路的默认画法与局部修改，再验 19 件反激图，MUST 保留显式小核心、直接接地附件、附件回流直出与正对脚排字避让的现有边界，不把它们外推成任意电路自动通过。
L108: 1. **自动首稿追平（068D，先派）**：按排期在候选 A（`P07_chain` 串联内联 U 形绕行 `bends=3`）与候选 B（归档光耦 SIG 标签框偏离锚点 / VCC 缺电源旗 / 值框贴压本体 REFUSE）中二选一先派；按 [068D](draw_lightweight_068.md) 的顺序，普通电路默认画法 → 局部修改 → 反激 19 件，每个候选都要有来源摘要、逐脚与独立视觉分开的记录。
```

- 给 Integrator 的 P07 行原位替换建议（P07 状态必须如实从「已落/待视觉」回退或标注为「R1 S-20 判废已撤、R2 离线联合闸未过未落，停止待裁决」，光耦 `b143ade` 状态与读数本批未动、请保持原记录或仅注明与 P07 行不混淆）：

```text
P07（D2 第二模块，物理电路 `partTexts` 根因修正批）：第 1 轮落 `test v4` 自建页 `2e2aa107ff1f4ba7`（`bc08556`，证据 `docs/verification/d2-p07-native/round1/`）机器两关过但独立 critic 以 S-20 [硬]（`partTexts` 覆盖默认字位）判 `VERDICT: FAIL`；第 2 轮已在 `bridge-real` 锁内用生产 `draw discard`（无 `--force`，exit 0）将该页撤回并保存至 census `0/0/0`，随后离线去 `partTexts` 编译发现 R0603 在 S-20 原生字锚姿态（水平脚）下 GND 旗被 `_place_flag` 直落 25 导致 S-22 脚尖急折，多轮最小 `userLocks`/`sidePreferences` 调整未同时过 S-20+S-22，按纪律停止未落画布（页当前为空页 `2e2aa107ff1f4ba7`，证据 `docs/verification/d2-p07-native/REPORT.md` 与 `r2_*`），P07 记为**未验收/阻塞待裁决**（非已落通过）。光耦 `b143ade` 行不受本批影响、保持其原有状态与证据路径不变。
```

## 6. 下一步最小动作建议（交给主代理 / Lead 裁决）
1. 离线联合闸缺口在引擎路由层：`R0603` S-20 左上/左下原生字锚姿态下 GND 脚水平，而 `_place_flag` 对水平 GND 脚优先返回 0 水平段的直落 25 竖线（`test_p3_rail_stems` S-22 判脚尖急折）。这需要主代理决定走 shared-platform / 引擎小批修正 `_place_flag`（使水平脚默认优先 `_flag_pin_lead` 或 pin escape 直出梯级，并配变异先红测试）或在 `boardwise-draw` SOP 明确裁决——**Worker 不得自行改 `src/`、放宽 S-22 或手调画布**。
2. 引擎修复合入后，可直接复用本批空页 `2e2aa107ff1f4ba7`（先确认 census 仍 `0/0/0`）、已校准 `profiles.json` 与 `scripts/r2_solve_offline.py` 离线闸，通过后重走锁内 plan/apply、Protel2 正负控、lint/P44、原生渲染与全新盲测 critic。

Gate 3 视觉待全新盲测独立 critic 与主代理亲看裁决，本 builder 不代签
