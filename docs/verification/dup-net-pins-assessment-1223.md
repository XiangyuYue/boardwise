# 重号第 2+ 副本不进 `net.pins`（`unproven_nets` 截断）只读评估（0.6.9-rc.2 收尾）

## 结论（先行）

**保留现有 parser 行为，不在 0.6.9-rc.2 中修改 `net.pins` 成员写入规则。**
第 2 个及以后同位号放置（非 552 多单元合并件）不写入 `net.pins`、相关网记入 `unproven_nets` 与
`unproven_reasons`，是解析器 049/105/107 的**有意防污染安全设计**，不是漏实现的缺陷。本批在规则层
已把这一事实写进 `DuplicateDesignators` 三档文案（INFO/WARN 消息中显式说明成员表只含首放置、后续副本
网络未证实），并通过 `unproven_nets` 通道让按网成员下结论的规则在这些网上判 UNKNOWN。

## 代码事实依据（`src/boardwise/parsers/schematic.py` L3860–3964 亲读）

1. **网成员键不含放置实例身份**：`net.pins` 的成员是二元组 `(component.designator, pin_number)`，
   而下游消费者用 `designator` 反查 `model.components`。如果允许第 2 个同位号副本也写成员，同一个
   `(designator, pin)` 会同时落进该副本实际接到的不同网络——代码注释记录过一个实测案例：同一电容
   位号的不同副本让同一个 `('xxx','1')` 同时成为四个不同网络的成员。没有任何物理板能出现一个器件脚
   同时属于四个网的状态，但下游消费者会把模型当真。
2. **只有 `kept` 的首放置写成员**（L3881–3894）：`placement not in kept` 时跳过 `net.pins.append`，
   但网络对象本身仍创建（避免 `Pin.net` 指向 `model.nets` 不存在的网），并把缺失来源记入 `dropped_on`。
3. **`unproven_nets` 精确表达「成员表被截断」**（L3942–3963）：对每个受截断影响的网写入
   `unproven_reasons[name] = (TRUNCATED_BY_DESIGNATOR 或 TRUNCATED_BY_CROSS_PAGE_DESIGNATOR, detail)`，
   并并入 `model.unproven_nets[name]`。按网形状/成员下双向结论的规则读取该通道时必须拒判（UNKNOWN），
   从而避免「缺失成员把某支路读成没接地/没上拉」的误报 WARN 或假 OK。
4. **552 多单元合并件不受影响**：`merged_units` 的所有单元都在 `kept` 中（L3874–3875、L3899），正常写入
   各自引脚成员，不进入重号截断分支。
5. **跨页合并模型口径**：`duplicate_placement_flags` 只在 board 级模型收集（排除 `merged_units`），
   per-page 合并模型默认 `{}`，符合前批合同。

## 为什么不能为了「把第 2 副本也接进网表」直接改 parser

- **方案甲（把同位号第 2 副本的成员也 append 进同一 `(designator, pin)` 网络）**：被上面的「一脚多网」
  直接否决——它把真实的物理矛盾洗成模型事实，比现在「如实承认网表截断、相关网判 UNKNOWN」危险得多。
- **方案乙（为同一 designator 的多个放置建多个实例对象，如 `R1`、`R1#2`）**：这会改变 `components` 键空间、
  位号语义、BOM/封装/规则 target 解析与几十个派生钉（`duplicate_designators` 的合同本来就是「同名共享一个
  `Component` 键并单独记录冲突」），属于模型身份层的架构变更。在预发布收尾批里塞入这种变更，既违背 shared
  parser 集成锁纪律，也无法在发布前完成全量派生影响面核对。

## 后续若要支持「明确不贴副本」的逐脚网络语义，正确路线（留给岳选方向）

- **可选方向 A（保守推荐，现状增强披露）**：保持 parser 截断不动；在报告中把 `unproven_nets` 里由
  `TRUNCATED_BY_*` 引起的网单独分桶展示（区别于其它 `unproven` 原因），并在「重号为 INFO（全部明确不贴）」
  的报告小节里列出受影响网名与对应副本 page 位置，让工程师一眼看到「电气主网以首放置为准、停放副本未并入」。
- **可选方向 B（大改，须专项设计）**：给模型引入「放置实例级节点 ID」作为 `net.pins` 内部键并同步改造
  所有 `designator` 反查消费者；仅当产品决定原生支持同一 designator 多符号并存进网表时才立项，需走
  shared 集成锁与全量派生钉评估。当前不建议在 0.6.9 周期启动。
