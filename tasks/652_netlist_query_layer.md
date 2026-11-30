# 652 — 网表函数层（两线共用，任务书）

- 状态：**合同已冻结，实现中**。
- 归属：**shared-platform 集成锁批**（两线共用的新共享层 + 新只读 CLI）。
- 前因：AI 直接读网表费力；绘制线已有薄底座 `core/netlist.py`（实例级查询）与
  `core/circuitsemantics.py`（全电路语义），本批在其上做**解释级**函数层，审查线与绘制线
  共用。岳 2026-11-29 立项。
- 冻结：既有 Finding/报告/退出码、`NetlistView`/`SemanticProgram` 公开行为、
  旧 CLI 参数与 DSH 旧工具名——一律不变；新增面全部只读、版本化。

## 1. 新共享层 `core/netquery.py`（owner=shared）

四组查询，输入 `NetlistView`（`from_model` / `from_netlist` 均可），输出**版本化 JSON 友好
dict**（`schema: "boardwise.netQuery/1"` + `kind`）：

| 函数 | 回答 | kind |
|---|---|---|
| `describe_net(view, net)` | 一个网的分类（ground/power/signal/unknown）、成员脚（位号/脚号/source_id/pin_key/raw_name）、语义上下文（series/parallel 组）、unproven 状态 | `netDescription` |
| `explain_connection(view, from_pin, to_pin, *, source_id=None)` | 两脚关系：`same-net` / `series` / `parallel` / `none` / `unknown`（unproven 或歧义），附语义细节；歧义按 `AmbiguousPinError` 既有语义 | `connectionExplanation` |
| `describe_part(view, designator, *, source_id=None)` | 一个器件的清单（脚数）、每脚所接网与 raw_name、空脚、同位号实例披露（不合并不挑选） | `partDescription` |
| `summary(view)` | 全电路概览：器件/脚/网计数、地网与电源网清单、series/parallel 组计数、空脚与 unknowns、重复位号 | `circuitSummary` |

纪律：
- 不猜连接：unproven pages 照实输出；重复位号只披露不挑选；`AmbiguousPinError`/
  `UnknownPinError` 沿用 NetlistView 既有语义。
- 纯函数、确定性、无副作用；不读文件、不读环境变量。
- 复用 `is_ground_net` 与 SemanticProgram 的关系组，不复制第二份语义推导。

## 2. 只读 CLI `boardwise netquery`

```
boardwise netquery <file> --summary
boardwise netquery <file> --net NET
boardwise netquery <file> --part REF [--source-id ID]
boardwise netquery <file> --from A.PIN --to B.PIN [--source-id ID]
```

- 读 `.epro2/.eprj3`（经 `cli._load_model(view="schematic")` → `NetlistView.from_model`），
  输出对应 kind 的 JSON；互斥参数组（--summary/--net/--part/--from+to）必须恰好一组。
- 退出码：0 正常；2 参数/文件/查询拒答（具名）；3 模型为空或拿不到。stdout 只有 JSON
  与既有正常输出，无日志噪音。
- DSH 同步：新增薄工具 `boardwise_netquery`（argv + executeCli，不在 TS 重判关系），
  bump + pack；`test_dsh_plugin_sync` 保持绿。

## 3. 两个真实只读消费点（集成锁双消费者验证）

- **审查线**：`arch`（或 `review-read`）用 `describe_net` 替换一处网描述读取；
- **绘制线**：`drawlint`（或 candidate）用 `explain_connection` 替换一处关系读取。
- 每处必须给出**行为等价证据**：ROBOT 上替换前后输出一致（或报告 digest 不变）+
  邻域测试绿。若最小消费点替换会改变行为，**停下来改选更小的点**，不许硬换。

## 4. 测试与验收

- `tests/test_652_netquery.py`：四组查询正例（合成网表 + ROBOT）、unproven 照实、
  重复位号披露、歧义拒答、确定性（两次调用逐字节一致）、类型错误拒答。
- CLI 测试：四组参数、互斥校验、退出码、JSON schema。
- 主代理：ROBOT 实测四组查询输出正确（地网/电源网/串并联/unknown）、两个消费点等价、
  两项变异（分类错/关系错）先红后 cp+SHA-256 恢复；文档同步（本文件 §5、
  docs/circuit-semantics.md 或新页、TASKMAP、PROGRESS、review-line、module-owners）。
- 无既有行为变化、无 git 写（提交另批）。

## 5. 验收记录（2026-11-29）

- **方案更正（岳裁定）**：不新建语义模块——`NetlistView` 与 `compile_semantics` 就是函数层，
  本批只做**两线各自的只读出口**（函数共用、接口不共用）：`boardwise review-net`（审查线）
  与 `boardwise draw explain`（绘制线），各自 DSH 薄工具（`boardwise_review_net` /
  `boardwise_draw_explain`）。两命令模块互不 import（owner 守卫禁 draw↔review 互引），
  同一 view 同一问题的 JSON 由 `test_652_draw_explain` 逐字节钉成同一契约。
- **实现**：`commands/reviewnet.py`、`commands/drawexplain.py` + cli.py 注册；四组互斥参数
  （--summary/--net/--part/--from+to），输出 `boardwise.netQuery/1` + kind，退出码 0/2/3；
  多板工程按名字拒绝（不静默取第 0 块）；关系阶梯 unproven→same-net→series→parallel→none，
  歧义/未知针 JSON `relation:"unknown"` + refusal。
- **ROBOT 实测（主代理）**：`review-net --summary`（64 nets/49 parts/223 pins/27 unconnected，
  parallel 3、twoPin 34）、`--net GND`（48 members）、`--from C11.1 --to R7.2`
  （parallel between [GND,VBUS]）输出正确。
- **测试**：两个新测试文件 22+17 例；聚焦 **164 passed**（652×2 + owner + 540_cli_draw +
  540c + doc_claims）；`tools.cli_contract` 一致；DSH typecheck/test/build 绿
  （**230 passed | 1 skipped**），`test_dsh_plugin_sync` 绿。
- **变异**：`reviewnet.py` same-net 分支改 `if False:` → 红 2，cp+SHA-256 还原复绿 54 passed。
- **未覆盖（具名）**：多板选择（按名字拒绝）、两端各自 source-id（共用一个）、真机/桥、
  DSH 部署。无既有行为变化，提交另批。

## 6. 兼容矩阵与未覆盖

| 维度 | 本批口径 |
|---|---|
| V3 / V4 | 沿 `NetlistView`/`DesignModel` 既有覆盖，不新增格式面；`.epro2/.eprj3` 实测 ROBOT |
| 在线 / 离线 | 离线只读；在线模型不新增 |
| 单 / 多板 | 单模型视图；多板按既有逐板编排，不新增 |
| 普通器件 / CBB | CBB 块内部未展开继续 unknown，不猜连接 |

未覆盖（具名）：跨板关系查询、铜级路径（属 550/559/562）、DSH 真机部署。
