# 岳批准的四点方案执行结果报告（2026-12-27 上午）

> 对应岳批准「4点我批准了，你去做吧」的四项：① 清理测试页；② 旧测试冲突清理；③ `draw apply` 批量/提速与超时语义；④ 主链收敛与局部修改 `move`。所有代码均已合入**本地 `main`（未 push）**，立创未重启、参考页 `Schematic2/3/4/6` 零改动（P10 SHA 精确 `6528e89bcbfc8edd7b535478968a551f7d3fe0c4c85650f59ad29073faae0f56`）、主进程 PID 71540 存活。

## 总结一览表

| 事项 | 结果状态 | 核心实测结论 |
| --- | --- | --- |
| ① 清理测试页 | **已完成并真机重载确认** | `Schematic11` 下精确删除批准的 8 页（`P7–P13` 与半成品 `P15`），工程总页 43→35、磁盘 `.esch2` 16→8；保存后关工程磁盘重载，`P14` 与 `P16` 两张成果页均正常从磁盘打开。**后续测速草稿页 `P17`（`ba43c9168fb607c6`）经岳批准后也已精确删除，磁盘重载确认** |
| ② 旧测试冲突清理 | **已完成（并修好了全部 7 个真 B 类回归）** | 26 个候选文件分类处理：38 个 A 类过时断言最小对齐（0 整函数删除），7 个 B 类真回归全部靠改引擎代码修复且原测试一行未改。主仓独立复跑 `test_054+test_037` **92 passed**、`test_doc_claims` **122 passed**。另诚实披露相邻未审计文件仍有 **13 个基线同源旧红** |
| ③ `draw apply` 提速与超时 | **已完成且真机闭环验证** | 同一 DEV-01 提案 `proposal_r1`（同隐藏 8 个 value 行）落图从 **591.8s 降到 63.2s（9.35 倍，降低 89.3%）**，`outcome='applied'`，postconditions 全过，8 个隐藏值经安全属性通道确认 `readBack='confirmed'`，**`sys.set_document_source` 从 1 降为 0** |
| ④ 主链收敛与局部修改 | **4a 完成；4b 真机未打通，已安全回退（诚实止损）** | 4a：`docs/draw.md` 明确 `agent-adjusted` 唯一默认主链；多模块 `draw compile` 旗座 5 单位首腿兜底使 DEV-02 **4 模块全编译通过**（原卡模块 3）。4b：裸 `--move` 放旗附着线真机 `apply` 被 `netlist_changed` 拦下断线，已回退裸放行恢复明确拒绝，保留 `.runs` 切边修复与显式 `keep`/`move-with-group` 通道 |

---

## ① 测试页清理明细（主代理亲自执行与磁盘重载验证）
- **只删精确 8 个 UUID**（代码里把当前工程全部 43 个页 UUID 快照，非目标页全入保护集，删后断言页表精确等于原集合减这 8 个 UUID）：
  - `P7` `ae7ceecca1a03fa4`、`P8` `6e59b06dc6567350`、`P9` `c932966cc6d93627`、`P10` `b676274c930e028a`、`P11` `5ff0c0bb59655008`、`P12` `8ca0035c70114303`、`P13` `922ce90683e3908e`、`P15`（半成品）`efa448d577f873ed`。
- 全程走正规 `doc.delete_page`（`confirm: true` + 外层 `lock-run bridge-real`），8 次返回全部 `deleted=true, confirmed=true, readBack.pagePresent=false`，随后 `sch.doc.save` `saved=true`。
- 验证：工程页数 `43 → 35`（`exactMatch=true`），磁盘 `E:\LC Project\test V4\sch\Schematic11\` 下 `.esch2` 文件 `16 → 8`；关工程磁盘重载四项布尔全 true；`P16`（`3d88501cd7d4bbb0`）单独 `doc.open` 也从磁盘正常打开（`consistent=true`）。
- 现在 `Schematic11` 下的页面为：`P1–P6`（原本就有的旧测试页，未动）、**`P14`（DEV-02 最佳，`7f2b02953860f950`）**、**`P16`（DEV-01 最佳，`3d88501cd7d4bbb0`）**，以及本次提速验证新建的草稿页 **`P17`（`ba43c9168fb607c6`）**。
- **草稿页 `P17` 已按岳批准清理（已完成闭环）**：`P17` 用于提速测试（63.2s 成功落图）后做过一次失败的 move 测试被污染；岳批准删除后，主代理已用同一 `doc.delete_page`（`confirm: true` + `bridge-real` 锁 + 全页 UUID 精确集合校验）删除 `ba43c9168fb607c6` 并 `sch.doc.save`，再做关工程磁盘重载确认：磁盘 `Schematic11` 目录现恰为 **`p1.esch2`～`p6.esch2`、`p14.esch2`、`p16.esch2` 共 8 个文件**，`P14` 与 `P16` 均从磁盘正常打开，`P10` 参考页 SHA 不变、PID 71540 存活。立创当前活动页停在干净的 `P14`。

## ② 旧测试冲突清理（岳批准第 2 点）

### 1. `LW7-TEST-FIX`（commit `c1bd0959`，合入 `main` `3fcb0a57`）——A/B 严格分流
- **范围**：26 个相关候选测试文件（不跑全量、不跑 L2/L3，全部经 `swarm_task.py run-tests --mode quick <显式文件>` 离线执行）。
- **run1 实测**：`62 failed, 414 passed, 5 skipped in 194.91s`。拆分为：
  - **17 个环境性失败（非代码/测试问题）**：`test_700q_main_path_anchor.py`（13）与 `test_700q_direction_profiles.py`（4）在独立 worktree 里缺本地 gitignored 夹具 `evidence/700n`、`evidence/700q`；从主仓只读复制对应 5 个 JSON 到 worktree gitignored 同名位置后，**测试零改动全绿**（未进 git）。
  - **38 个 A 类过时断言**：全部最小改写（**0 个测试函数被整删、保留原函数名**），覆盖 `soft_floor` 不再拒图、`GATE_HARD_KINDS`/5 硬 kind 且无软帽连坐、`_al_build_field` 只放旗 glyph 实体盒、LW5 去 MPN 宽度膨胀、座位文字冲突不再 `unsat_placement`、5 硬 kind 与物理交叉断言保留等。
  - **7 个 B 类真回归**：测试函数**逐字节未改**交回。
- **隐藏值安全 fake 升级（没把安全测试一删了事）**：`test_054_draw_cli.py` 与共用它的 `test_664_unflagged_value_rows.py` 的 `_FakeEditor` 增加了对 `sch.list_attributes` / `sch.move_attribute` 的忠实模拟（三态 `valueVisible` 解析、字段缺失 `readErrors`、`value_write_lands=False` 模拟写未生效、页不符抛 `PAGE_MISMATCH`），保留「已 false 0 写」「缺行/缺字段 fail-closed」「回读未 false 不确认」等安全本意，并统一断言 **`sys.set_document_source` 调用次数为 0**。
- **变异先红验证（证明新断言不是恒绿空转）**：用 `sitecustomize` 内存钩子（`src` 零落盘）做 2 次变异，2 个对应测试均如期变红（`1 failed`），干净代码下复跑通过：
  1. `if row.get('valueVisible') is False:` → `if False:` → `test_a_row_that_already_reads_false_is_still_confirmed` 变红；
  2. `if unflagged:` → `if False and unflagged:` → `test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible` 变红。

### 2. `LW7-B-FIX`（commit `4311e60c`，合入 `main` `cd37016c`）——7 个 B 类全部由改引擎代码修好，原 B 测试 0 改动
- **B6/B7（非脚 `R2.9` 漏连洞，最重要）**：
  - 根因：入口只查 profile 非空不查具体成员 pin；`netlist-partition-mismatch` 的 domain 取了图上存在的 `net.pin_points`，`R2.9` 在符号 profile 不存在被省略后就不参与分区比对。
  - 修法（纯电气事实，不加任何文字规则）：`_compile_once` 新增 `_member_pin_failures`——非 NC 成员在符号 profile pin 表不存在即 `facts-missing` 硬拒（点名 `R2.9`，走 `cli.py` 既有 `rc=5` + `recovery` 路径）；另加 `_member_partition_gate_violations` 检查已放置非 NC 成员未从 `derive_netlist` 消失，按 `KIND_NETLIST_PARTITION` 并入现有 5 硬 kind（`GATE_HARD_KINDS` 集合不变）。
  - 结果：`test_054_draw_cli.py`（0 改动）**47 passed**，原 2 个 B 用例自然转绿。
- **flyback 5 个 B 用例**：在 `_try_island_variants` 恢复**严格非递归最多 1 轮** `flyback_feedback_block` 重搜（双保险 `allow_feedback=False`），且只在 flyback 拒绝项含 `wire-through-body` 或 `netlist-partition-mismatch` 硬冲突时触发；**不恢复 `feedback` 覆盖硬拒、不恢复 `soft_floor` 拒图**，候选仍须过 5 硬 kind。`tests/test_068p_flyback_retry.py`（0 字节改动）**19 passed, 0 failed**。
- **主代理在主仓 `main` 独立复跑**：`pytest tests/test_054_draw_cli.py tests/test_037_moveblock.py -q -n 0` → **`92 passed in 4.94s`**；`tests/test_doc_claims.py` → **`122 passed, 1 skipped`**。

### 3. 诚实披露剩余测试风险（没有跑全量，不吹「全仓测试全绿」）
- 按岳「不跑全量、走轻量化」要求，我们只做点名文件聚焦测试。`LW7-B-FIX` 子代理顺手只读抽查了相邻的 `test_551a`、`test_053b`、`test_520e` 三个文件，发现有 **13 个失败**（对照未打补丁 HEAD 同样 `13 failed, 116 passed`，证明不是本补丁新引入，而是**今晚更早 LW1–LW6 删闸后留下的其它文件里的旧拒图断言**）。
- 这 13 个测试不在本次 26 个候选清理文件列表里，**我们未改它们也未隐瞒**：明早岳若决定再清理一批旧拒图断言，可沿同样 A/B 分流方法把这 3 个文件加上一起过一遍；若跑全量/L2/L3，其它未抽查文件中也可能还有同类钉旧拒图的断言。

## ③ `draw apply` 提速与超时语义（岳批准第 3 点，已真机闭环）

### 代码改动（`LW7-APPLY-SPEED`，commit `acacfd12` 合入 `main` `96c52854`，全在 `cli.py` `_draw_apply_flow`：`+301/−269`）
- **脚坐标回读去重**：按 `(primitiveId, (X,Y,Rotation,Mirror))` 单次运行缓存，末尾验证复用已核实读数（位置/id 变了自动重读），`sch.component_pins` **28 → 14**；原 `placement_problems`/`postcondition_problems` 判定函数一字未改。
- **Value 写入去重**：已等于计划值的跳过 `set_component_attribute`（标 `skippedWrite/alreadyMatches`），末尾 `valueReadback` 统一核对兜底。
- **彻底删掉 `sys.set_document_source` 隐藏值整页源码覆盖**：改用宿主 053U 安全属性通道 `sch.list_attributes` + `sch.move_attribute`（自带页守卫与 `getState_ValueVisible` 回读），预检缺行/未标旗先零写 fail-closed，宿主不支持属性 API 时也 fail-closed（绝不回落源码覆盖）。
- **超时 `unknown` 立即停笔**：桥接动作返回 `unknown`（如 `TIMEOUT` 不知是否已落）时，拉线/落旗**立即停笔**报 `wire_write_unknown`/`flag_write_unknown` 且不保存（离线模拟 `wire_timeout` 时旧版会盲写完全部 45 线 26 旗，新版只发 1 次即停）。
- **可观测计时**：`steps` 每条新增 `ms`，顶层新增九段 `stageTimingsMs`。
- **离线安全探针 53/53 过**：漏画 0（`place` 次数 14/45/26 不变）、脚位不符仍在写线前 fail-stop（0 线 0 旗 0 保存）、末尾 postcondition 不符仍 `ok=False` 不保存。

### 真机同提案对比（DEV-01 `proposal_r1.json`，同样 14 器件 / 45 线 / 26 旗 / 8 个 `valueVisible=false`）

| 指标 | LW7 前（页 `P16` 那次落图） | **LW7 后（提速真机实测）** |
| --- | ---: | ---: |
| `draw apply` 总耗时 `durationMs` | **591349 ms（591.8s）** | **63232 ms（63.2s）** |
| 提速倍数 | — | **9.35 倍（耗时降低 89.3%）** |
| `draw apply` 结果 | `rc=0, outcome='applied'` | **`rc=0, outcome='applied'`（`guardsProblems=[]`）** |
| postconditions（活页网表+画布） | 通过 | **通过（`verification.ok=true`）** |
| `sys.set_document_source` 调用 | **1**（163KB 整页覆盖） | **0** |
| `sys.get_document_source` | 3 | 1（仅 S-01 只读） |
| `sch.component_pins` | 28 | **14** |
| `sch.set_component_attribute` | 14 | 9（5 件已一致跳过；8 个隐藏行走 `move_attribute`） |
| 隐藏值通道与回读 | 整页源码覆盖 | **`sch.move_attribute` 安全通道，`readBack='confirmed'`**（8 个全确认隐藏） |

**真机 `stageTimingsMs`（总计约 63.2s）**：`preconditionsMs` 1956、`partsMs` 10843、`attributesMs` 5478、`pinReadbackMs` **850**、`wiresMs` 17714、`flagsMs` 19441、`verifyMs` 5876、`saveMs` 368、`renderMs` 663。

下面这张 PNG 就是那次 **63.2s** 落图的原生渲染原图（已核对文件 SHA-256 与 `apply_result.json` 的 `render.sha256` 完全一致，未受后续 move 测试污染）：

![LW7 提速后 63.2s 落图原生渲染](images/dev01_lw7_speed_63s.png)

## ④ 主链收敛与局部修改（岳批准第 4 点）

### 4a 主链收敛与多模块 `draw compile` 减重 —— 已完成
- **主链唯一化写入文档**：`docs/draw.md` 已原位明确**轻量 `agent-adjusted` 为整图初稿唯一默认主链，`draw compile` 仅为可选草稿器**（并同步了局部切边与多模块旗座口径）。
- **代码修复（`LW7-PAGECOMP`，commit `d81db408` 合入 `main` `9f917475`）**：
  - 根因精确定位：DEV-02 `modules[can_phy]` `GND2` 第 3 簇（`U2.2` 在密脚列 `-40,5`，上下 10 单位相邻脚顶点封死直引线）失败在 `_rail_flag` 内部引线梯子——预留首腿只试 `10/25/50` 单位，**漏掉了 1 格（`grid=5`）首腿**；而 5 格探针证明极短干净解 `(-40,5)→(-45,5)→(-45,30)` 恰在该档上。
  - 修法：新增 `_flag_grid_fallback`，**只在原梯子与 `body_fallback` 全部落空后才启用**（旧梯子能选中的座位 100% 不变），首腿按 5 栅格步进、兜底半径 `max(flag_lead_limit,120)`，**每个候选仍复用原 `_span_free`/`_flag_room`/物理碰撞尺子**，不放宽物理碰撞！
  - `pagecompiler.py` 页级闸也收敛到 5 硬 kind 与真实物理 keep 项（出框 `module-frame-overflow`、真框体面积重叠、标题栏 `page-keepout-conflict`、器件漏归属），纯 `module_gap` 间距和非硬文字软项进 notes。
  - **实测**：DEV-02 **4 个模块全部编译成功**（原卡在第 3 个模块 `GND2`）；在 `1170×825` 页框下仍返回 0 候选，但原因是 4 个模块刚性外框 + 40 间距 + 标题栏禁地在该页框内**物理装箱无解（`pack_frames` 穷举 `unsat`，非闸误拒）**——这条物理越界/重叠底线必须保留；把页框给到 `1500×950` 时 `rc=0, ok=True` 产出 **4 个候选**（约 7.5s）。5 硬 kind 5/5 硬拒、错配 `facts-missing` 负控仍 `rc=5` 硬拒。
  - 残余说明：`draw compile` 产出的多模块候选若再走老 `module_plan` 做 `draw plan`，仍会撞 `module_plan` 自己的可见标签落线检查（`CANH_PHY/CANL_PHY`）——这正是我们默认主链绕开 `module_plan` 走 `agent-adjusted` 的原因。

### 4b 局部 `edit plan --move` 旗附着线 —— 真机未打通，已安全回退（诚实止损，绝不冒充修好）
- **做了什么与真机实测经过**：`LW7-MOVE-NETFLAG` 最初尝试让裸 `--move` 把线上旗锚点当必经点重画正交线树，并顺带修好了 `moveblock` 里 `_point_on_runs`/`_internal_tee_points` 用 `.runs` 切边的 `.runs` 假对角 bug。
- **真机检验（主代理在验证页上亲测）**：
  - 对 6 个「旗直接压在移动引脚尖端」的电阻（`R74`/`R73`/`R76`/`R77`/`D26`）裸 `--move` 返回清晰具名提示：`sits directly on a group pin that is moving — 直压移动脚的旗请用 move-with-group 附件决策，不猜留点`（引擎不替用户猜旗去留，合理保留）。
  - 对 IC `U39` 试裸 `--move --dx 10 --dy 0`：`edit plan` 与 `edit preview` 通过了，但 **`edit apply` 返回 `rc=2, outcome='failed', reason='netlist_changed'`**——移动后 `U39.1` 丢失了与外部 `J11.A5`/`R73.1` 的连线，被 `edit apply` 自带的**网表恒等守卫当场拦下**（引擎守卫没让错图自动落盘保存）！
  - 离线查 `plan` 原始 JSON 找到根因：`plan.change.wireOps` 的 `pointsBefore` 出现 **16～24 个来回折返的乱点串**（`[270,535]→[215,535]→[270,535]…` 在页面上来回跨跳）——底层把宿主多段扁平 `Line` 的 `points` 摊成一条连续折线喂进了重画器，重画出的线只接了局部一小段而没接回外部端点。**离线 UF 测试没模拟这种多段 `Line` 点串所以假绿，真机一验就露馅。**
- **按硬纪律止损回退（`LW7-B-FIX` 已合入）**：
  - 把 `moveblock.py` 中裸 `--move` 放行非组 `netflag` 的逻辑精准回退（`+24/−275`，删除 `_route_via_flags` 等），恢复在 `edit plan` 阶段就明确具名 `MoveRefused` 拒绝——**不再给出会在 `apply` 画断线的计划**。
  - **保留**：`moveblock` 的 `.runs` 切边修复（假对角中点判 False 已验证）、far 端点显式 `keep` 与显式 `move-with-group` 原有机制；`tests/test_037_moveblock.py` 恢复原断言后与原文逐字节一致（主仓实测全绿）。
  - 文档 `docs/draw-agent-workflow.md` 与 `docs/draw.md` 已写回真实口径。
- **给岳的实用结论**：现阶段**局部想挪一挪位置，最靠谱的是改紧凑提案坐标走轻量 `draw plan --agent-proposal` + `draw apply` 重新落一张新页**——尤其 `draw apply` 提速后只要 **63 秒**，整页重画又干净又快，完全绕开了局部 `move` 的重画线断点。若后续一定要打通局部 `move`，第一步必须先修 `moveblock` 把宿主扁平 `Line` 当连续折线拼成乱点串 `pointsBefore` 的问题（改按 `.runs` 真实子边重建），否则任何旗规则放行都会在真机断线。

## 当前仓库与现场状态
- 本地 `main`（未 push）包含今晚全部 LW1–LW7 与上述修补；`tests/` 中只有明确对齐的过时拒图断言与恢复的原版断言改动（共 11 个测试文件 A 类对齐 + `test_037` 恢复原文）。
- 立创 `test v4` 打开在 `Schematic11` 下；展示页为 `P14`（`7f2b02953860f950`）与 `P16`（`3d88501cd7d4bbb0`）；测速草稿页 `P17` 已按岳批准删除并经磁盘重载确认（现存 `P1–P6`、`P14`、`P16` 共 8 页）。