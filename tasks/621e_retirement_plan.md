# 621E4 — Python 旧实现逐切片退役方案（待岳批准，暂不执行）

- 状态：**方案，未执行任何删除**。
- 上游：`tasks/621_review_rust_migration.md` §3.2（退役须默认 Rust 发布验收后逐切片批准）、
  §4「621E 就绪评估」阻断④。
- 本文件只排顺序、列消费者矩阵与验收模板。**任何切片的实际删除都另立任务书并逐次经岳批准。**

## 1. 退役的总前提（不可逾越）

1. 对应切片在**源码/exe/pip 三种分发**里默认 Rust 且经过发布验收（621E1 已解决分发携带，
   默认切换本身仍是独立议题）。
2. 该切片的差分/golden 证据不再以 Python 为实现侧参照（见 §3 的 differential 改道）。
3. 逐切片验收 + 岳逐次批准；不一次批量删除，不因「Rust 全绿」删除。

## 2. auto 回退的连带退役（621E2 引入的耦合）

`auto` 的回退路径就是 Python 旧实现。**删除某切片的 Python 实现，必须同批删除该切片的
auto 回退分支**——该切片的 auto 从此等同 require 语义（Rust 失败具名抛，不再回退）。
`rust_or_python` 助手与 `off` 模式的去留随最后一个切片裁定：全部退役后 off/auto 两个模式
随之退役（模式词表收缩属公开行为变更，须单列发布说明）。过渡期内每个切片退役时：
- 该切片的 `off` 路径入口同步删除或具名拒绝（逐切片裁定，不默认）；
- 该切片的 auto 回退测试改钉「auto==require 同具名拒」。

## 3. differential 的改道（退役的前置工程）

现行 17-case differential 是 **Python vs Rust** 对拍。Python 实现删除后，对拍失去一侧：
- `contracts/differential/cases.json` 的 golden 值成为唯一参照，`tools/differential.py`
  需要「golden vs Rust」模式（或 Python 侧仅保留数值重放的最小只读实现，但那本身就是
  未退役的残留，不许留后门）。
- 首个切片退役前必须完成 golden 直读模式并证明同一 17-case 集合结果不变。

## 4. 切片顺序与消费者矩阵

### 切片 R1（首个候选）：IPC 纯函数 Python 实现

`rules/pcb/ipc.py` 的 `required_width_mil` / `required_spacing_mil` Python 函数体。

- 消费者（2026-11-26 grep 复核，最终版）：
  - 生产：`rules/pcb/ipc.py`（off 路径 9 处）、`rules/reviewmath.py`（off/适配 5 处）。
  - 工具：`tools/differential.py`（8 处，Python 参照侧）、`tools/differential_compare.py`
    （4 处，容差/比较逻辑）。`tools/build_differential_fixtures.py` 无直接引用（已核）。
  - 测试：`test_126c`、`test_516_ampacity_component`、`test_516_same_potential_spacing`、
    `test_621a`、`test_621b`、`test_621c`、`test_621d7`、`test_84_ampacity_branch`。
- 前置：golden 直读模式（§3）；默认 Rust 发布验收；off/auto 模式面裁定（§2）。
- 风险：最小。纯函数有 golden 锚，几何/模型不涉及。
- 验收模板：§5 全项。

### 切片 R2：VoltageSpacing / TrackAmpacity 的 Python 判定与编排

`_judged_in_python`、TrackAmpacity 的 Python 逐层判定、`_gap` 的 `net_clearance` 直调路径。

- 消费者：off/auto 回退、126c/516/127b/164c 等大量行为测试的 off 语义。
- 前置：R1 完成；geometry 切片（R3）完成或同步；测试重锚方案（off 语义测试改为
  golden 直读或 require 单测）。
- 风险：中。off 语义测试面大，重锚工作量集中在测试而非实现。

### 切片 R3：几何 Python 内核（仅 consumer 全覆盖的部分）

`measure.py` 的 `net_clearance`/`_best_pair`/`_net_shapes`/`_shape_rings` 等。

- **消费者矩阵是硬约束**：`net_clearance` 不只服务 VoltageSpacing——125b 等 PCB 间距
  规则、元件间距、`pad_edge_distance` 邻域都直接调用。只有当其**全部**生产消费者都已
  Rust 化（或改道）后，函数本体才可退役；否则保留，不设部分删除的文字游戏。
- 前置：其余 PCB 几何规则完成 Rust 垂切（超出当前 621 已支持范围，需新批次）。
- 风险：高。3700 行模块的公共消费面最大。

### 切片 R4：模型走读 Python 实现

`epru.py`/`epro2_model.py` 的 declarations/connectivity/design/board Python 走读分支
（含 D5 stream 实验 API 的处置）、`Epro2Source` 的 deferred 机械。

- 前置：R1–R3；V3/V4、单/多板、CBB 的兼容矩阵在 require 默认下经过发布验收；
  `DeferredDeclarationsError` 等过渡语义的退役说明。
- 风险：中高。容器格式边界最多，真实工程证据需求最大。

## 5. 逐切片验收模板（每次退役照此执行）

1. 消费者矩阵：该实现的全部生产/测试调用点逐一列出处置（Rust 化/golden 化/删除）。
2. 证据：默认 Rust 的三种分发发布验收记录；该切片 golden/差分在新参照下不变。
3. auto/off 模式面处置（§2）与发布说明草稿。
4. 测试重锚清单（不许用 skip/xfail/删断言凑绿）。
5. 全量四线一次（pytest/connector/DSH/Rust）+ 既有红项归属。
6. 回滚路径：git 历史即回滚，不另留运行时可切换的旧实现后门。
7. 岳的批准记录（逐次）。

## 6. 当前可预置的工作（不需等默认切换）

- **golden 直读已完成（621E6 + 699A，2026-12-01）**：`tools.differential_compare --golden`
  已能以 case book 独立复核 Rust 17 case，旧 Python↔Rust 链不变；输出 create-new-only 与写失败
  exit 2 的诚实性也已验收。未改生产行为，未执行 R1–R4 删除。
- R1 的消费者矩阵可以先行核对成文（本文件 §4 已列初稿，需逐点 grep 复核为最终版）。

**本批（621E4）只交付本方案；R1–R4 均未启动。**
