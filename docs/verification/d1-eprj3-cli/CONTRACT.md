# D1-CLI 集成锁公开合同：`boardwise draw eprj3`（离线 `.esch2` 页后处理与 Gate 1 自审）

## 1. 范围与调用方

- 本批把已合入本地 `main` 的受控离线模块 `src/boardwise/engines/eprj3gen.py`（owner `draw`）经 CLI 集成锁接成正式子命令组 `boardwise draw eprj3`。
- 只覆盖**单个离线 `.esch2` 页记录流文件的文件 IO**（UTF-8 读入、UTF-8 写出新文件），不打开 `.eprj3` 工程容器、不连 bridge/daemon、不读写编辑器画布。
- 调用方：本地开发者、Agent（CLI/子进程调用）与绘制线离线流水线。本批不改 `dsh-plugin/`、不新增 DSH 工具（DSH 插件只同步既有已声明工具面，不为纯离线 Python CLI 另造第二套执行器）。
- 层与 import 边界：parser 注册在 `src/boardwise/commands/draw.py`（`draw` owner，不新增包内 import，满足 `test_540_cli_draw.py` 的 import 白名单钉）；argparse handler 与文件/退出码适配在 `src/boardwise/cli.py`（`assembly` owner，handler 内 `from .engines import eprj3gen` 调模块公开函数）。逻辑（连通、几何、网格、旗表、文字度量）全部留在 `eprj3gen`，handler 不实现第二套算法，也不手写 `.esch2` 序列化（用 `eprj3gen.render_esch2_text` 读 `_emit` 产出的文本）。

## 2. 公开命令树（固定顺序，追加在 `draw` 既有子命令之后）

`draw` 顶层子命令顺序在 `preflight` 之后末尾追加 `eprj3`（不改任何既有子命令位置）；`cli.DRAW_COMMANDS` 在 `'preflight'` 之后追加 `'eprj3': _cmd_draw_eprj3`。
`boardwise draw eprj3` 下恰好 4 个子命令（`eprj3_command` 必填，缺子命令为 argparse usage error）：

1. `audit-page`
2. `sync-flags`
3. `grid-audit`
4. `snap-grid`

### 2.1 `boardwise draw eprj3 audit-page <page.esch2>`

- 位置参数 `page`：单页 `.esch2` 记录流文件路径。
- 可选 `--expected-nets <json文件>`：JSON 对象 `{网名: ["<Designator>.<pinNumber>", ...]}`，对应 `audit_esch2_page(expected_nets=...)`；不传则传 `None`，`summary.expectedNetlistChecked` 如实为 `false`（只代表未发现内部错误，不代表已对上源网表）。
- 可选 `--expected-nc <json文件>`：JSON 数组 `[脚引用...]`，对应 `expected_nc`；不传则传 `None`（`expectedNcChecked=false`）。
- 可选 `--sheet-attrs <json文件>`：JSON 对象（如 `{"Width":"1200","Height":"700",...}`），对应显式 `sheet_attrs`；不传则从页记录自身声明属性解析，绝不默认 A4。
- 可选 `--json <out.json>`：原子写出完整、未经裁剪改键的 `boardwise.eprj3Gate1Audit/1` 模块返回字典（`schema`/`ok`/`issues`/`summary`）。
- 标准输出：一行汇总（`ok`/`errors`/`warnings`/`info`/`expectedNetlistChecked`/`expectedNcChecked`）+ 逐条 issue（`[severity] code objectId: message`）。
- 退出码：`result["ok"] is True` → `0`；`result["ok"] is False`（存在 error 级 issue）→ `1`。

### 2.2 `boardwise draw eprj3 sync-flags <page.esch2>`

- 必填 `--out <new.esch2>`；**不提供 `--in-place` 或任何原地覆盖开关**。
- 调 `sync_flag_name_attr(page_text)`：把已知 GND/Power 旗（rotation=0、未镜像）的 `Name` ATTR 写成 5 网格绝对坐标；旋转/镜像/未知类/缺 `Name` 行按模块 `skipped` 具名跳过（跳过不是 error，`result["ok"]` 仍为 `true`）。
- 安全写纪律：`--out` 解析后等于输入 `page`（`Path.resolve()` + `os.path.normcase` 比较）→ 具名拒绝、exit `2`，输入文件字节不变、不创建输出文件。`result["ok"] is False`（如无 `SCH_PAGE` `page-missing`、多页 `multiple-pages`）→ **不写 `--out`**，exit `1`。
- 写盘使用同目录临时文件 + `flush` + `os.fsync` + `os.replace` 原子替换，`open(..., newline="")` 保持 `_emit` 文本原样（`render_esch2_text(result)` 取得文本，未触碰行逐字节保留）。
- 可选 `--json <out.json>`：写模块 `boardwise.eprj3FlagSync/1` 结果去掉内嵌整页 `"text"` 字段后的报告，外加 `"out"`（成功时为写出的路径字符串，拒绝未写时为 `null`）；含 `summary`（`checked`/`updated`/`unchanged`/`skipped`）、`changes`、`skipped`（含 `reason`）、`issues`、`notes`。
- 退出码：写出成功且 `ok=True` → `0`；`ok=False` 拒绝写 → `1`；同路径/坏输入/写失败 → `2`。

### 2.3 `boardwise draw eprj3 grid-audit <page.esch2>`

- 位置参数 `page`；只读调 `audit_grid5(page_text)`，绝不修改或新建任何 `.esch2` 文件。
- 可选 `--json <out.json>`：写完整 `boardwise.eprj3Grid5Audit/1` 模块返回字典（`schema`/`ok`/`issues`/`summary`）。
- 退出码与 `audit-page` 一致：`ok=True`（无 error 级 issue，无 `off-grid-5`）→ `0`；存在 `off-grid-5` 或 `page-missing`/`multiple-pages` 使 `ok=False` → `1`；坏输入/IO 失败 → `2`。

### 2.4 `boardwise draw eprj3 snap-grid <page.esch2>`

- 必填 `--out <new.esch2>`；同样拒绝 `--out == page`（exit `2`）。
- 调 `snap_to_grid5(page_text)`：只把 `audit_grid5` 覆盖的数值坐标字段归整到最近 5 网格，`ATTR.parentId`、网名归属与所有其它字段保持不变。
- `--out` 原子写出（仅在 `ok=True` 时写）；可选 `--json` 写模块 `boardwise.eprj3Grid5Audit/1` 结果去掉 `"text"` 后的报告并附 `"out"`（含 `changes` 改动明细 `objectId`/`field`/`before`/`after` 与 `summary.changedFields`/`changedRecords`）。
- 退出码：`ok=True` 且写出成功 → `0`；`ok=False` → `1`（不写 `--out`）；坏输入/路径拒绝/IO 失败 → `2`。

## 3. 退出码尺与 `--json` 位置合同

- 退出码沿用 `boardwise draw lint` 的既有尺（`commands/draw.py` `draw lint` help 与 `cli.py::_cmd_draw_lint`：`Exit 0 no ERROR / 1 ERROR findings / 2 bad input`）：**0 干净/成功、1 审计不过或模块拒绝、2 输入/参数/路径/输出 IO 拒绝**。
- 所有 handler 级 `2` 均为 stderr 打印具名原因（前缀 `boardwise draw eprj3 <sub>:`）并返回整数 `2`，**不抛 traceback**（`_cmd_draw_eprj3` 统一捕获 `_Eprj3CliInputError` 与文件 IO 的 `OSError`/`UnicodeError`）。argparse 自身的 usage error（含缺 `--out`、裸 `draw eprj3`、`--help`）按 Python argparse 惯例抛 `SystemExit`（码 `2` 或 `0`）。
- `--json` 惯例：沿用 `draw lint`/`draw compile`/`draw preflight` 的子命令选项写法 `--json` → `dest="json_path", metavar="PATH"`。父 parser `draw` **没有** `--json` 选项（父选项只有 `--from/--spec/--golden/--yes/--screenshot/--overrides/--render/--solver/--naming/--port-meta/--library`）：
  - `boardwise draw eprj3 audit-page page.esch2 --json out.json`（放在子命令后）→ 正常解析到 `args.json_path`，`_parent_draw_seen` 为空，不触发 `dispatch_draw` 的 `_parent_draw_options_given` 拒绝。
  - `boardwise draw --json out.json eprj3 audit-page page.esch2`（放在 `eprj3` 前）→ 父 parser 不认识 `--json`，argparse 直接以 usage error 退出码 `2` 拒绝（不是静默吞掉，也不是 `_parent_draw_options_given` 误伤）。
- `_SUBCOMMAND_OWN_PARENT_OPTIONS` 补显式 `"eprj3": ()`（`dispatch_draw` 本就 `.get(command, ())`），`eprj3` 不消费任何父 `draw` 选项。
- 附加防呆：`--json` 路径若与 `--out` 或输入 `page` 相同 → 具名拒绝 exit `2`（防止 JSON 报告覆盖 `.esch2`）。所有 JSON 均 `ensure_ascii=False, indent=2` + 末尾换行、UTF-8 原子写出。

## 4. 集成锁边界（兼容矩阵与 negative control）

按 `tasks/shared-platform.md` §2.7 逐项列维度；未列维度一律视为**未覆盖**，不得写成兼容完成：

| 维度 | 覆盖 | 行为基线 / negative control（不该变的必须不变） |
|---|---|
| V3 `.epro2` / `.eprj2` vs V4 `.eprj3`/`.esch2` | **只覆盖**单页 `.esch2` 记录流文本（V4 生成路线页文件） | V3 `.epro2`/`.eprj2` 审查模型不在本命令范围；非 `SCH_PAGE` 文本报 `page-missing`（exit 1），多 `SCH_PAGE` 流报 `multiple-pages`（exit 1 且不写 `--out`） |
| 在线（bridge/编辑器） vs 离线 | **只覆盖离线**文件 IO | 任何子命令都不 import bridge client、不启动/连接 daemon（含 61190）、不碰真机；既有 `draw` 在线链（`preflight`/`compile`/`plan`/`apply`/`lint`）零改动 |
| 单板 vs 多板 / 单页 vs 多页流 | **只覆盖**单 `SCH_PAGE` 页记录流 | 多页流直接 `multiple-pages` 拒绝（exit 1），绝不跨页合并连通或猜页；多板工程解析、`sch.*` 多窗口路由不在本命令面 |
| 普通器件 vs CBB | 连通/几何按页内 `SYMBOL`/`PIN`/`ATTR` 离线并查集口径（`eprj3gen` 既有语义） | CBB 特殊展开不在本命令新增语义；未给 `--expected-nets` 时 `expectedNetlistChecked=false` 不得改写成已核网表 |
| 单/多脚标签网与电气归属 | `audit-page` 只读；`sync-flags` 只改旗 `Name` ATTR 的 `x/y/align`；`snap-grid` 只改网格字段坐标 | 任何命令都**不改 `parentId`、不改网名 `value`/`Global Net Name`、不合并/拆网**；输入文件在 `audit-*` 后逐字节不变；`--out == input` 拒绝后输入字节不变 |
| 新旧 CLI 兼容 | 纯增量：`draw` 既有子命令顺序与参数不动，`TOP_COMMANDS` 不动，`cli.py` 既有 handler 不动 | `contracts/cli/v1.json` 官方生成器重生成后 diff 只允许出现在 `draw` 子树新增 `eprj3` 分支与 `draw` 自身 `usage`/`help` 文本行，其它顶层命令零变化 |

集成锁通用多板反向钉（`tasks/shared-platform.md` §2.7 要求记录的两个例子）：本批不实现任何多板合并/加载逻辑（不碰 `.epro2` 模型加载、不碰 CBB 库合流），因此**重复 PCB 不双审、分歧库不串板**两个规则由既有 `cli review`/`checkup` 链原样持有，本命令既不调用也不改变它们；多板输入本命令只按单 `SCH_PAGE` 文本处理（多 `SCH_PAGE` 即拒）。

## 5. 行为基线与回退方式

- 行为基线：`base_sha` 见任务账本（本批开工 HEAD `9271abdcf0c3d0c8ac5b5485bfaae696e05bdca2`），`eprj3gen` 原 19 个测试函数（137 参数化用例）在改动前实测 `137 passed`；CLI 合同快照 `contracts/cli/v1.json` 基线 SHA-256 `102313a31db466949f0ab8e3ca4a0c696dc2d3c86e3054e228e75483f5666a6d`。
- 回退方式：本批改动全部收敛在任务分支 `task/d1-eprj3-cli` 的独立 commit 中，未改任何既有函数签名或行为。回退只需 `git revert` 本批集成 commit（或 Integrator 不合入该分支），`draw` 即恢复到不含 `eprj3` 的原命令树与 `v1.json` 快照；模块层 `render_esch2_text` 为纯新增只读包装，回退 CLI 也可独立保留或一并 revert。

## 6. 未接 CLI 的模块函数与 D2/三关分工

- `ensure_flag_library_blocks`（库前缀块补齐）与 `plan_label_placement`（标签候选阶梯规划）本批**不接 CLI**：前者需要调用方提供真实库文档前缀与块清单（manifest 口径），后者输入是结构化 `requests` 且只返回 placement 计划而不写页；二者留给后续有真实工作单消费方的独立批次，不在本 CLI 集成锁内扩大承诺。
- 本命令组的 `audit-page` 只是 **Gate 1 的离线自审/几何与连通自检半部**：它不替代官方 `lceda-pro format validate`（`error=0, warning=0`），不替代 Gate 2 宿主 Protel2 逐脚回读，也不替代 Gate 3 原生 PNG 渲染与独立视觉自审。三关缺任一关不得交付。
