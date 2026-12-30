# boardwise-dsh

DeepSeek Harness（dsh）的 boardwise 插件：在 dsh 里直接调 boardwise 的审查工具面 ——
`checkup`（一次审查出报告）、`arch`（架构骨架）、`doctor`（本机安装体检）、
`bridge`（连接器动作逃生舱），以及离线 `draw compile` / `draw lint` 回放，不用切窗口。

**薄适配层，零逻辑复制**：插件只 spawn 本机 boardwise CLI，把 stdout / exit code /
产物路径包装成 tool 返回值。解析器、规则引擎、报告——全在 Python 侧；
TS 里不重算任何审查结论（任务书 045 §1）。

## 版本策略

**从 0.6.0 起，插件版本与 boardwise 外部版本同号**：根 shim
`package.json` 与 `dsh-plugin/package.json` 一起改成 `0.6.0`，不再单独维护 `0.1.x` 线。
`0.1.3` 是 `0.1.x` 的最后一版；现有安装可继续使用，升级时按本版 tarball 重装。

**DSH 内核兼容（2026-11-03 改）**：`@deepseek-ai/dsh-session` 与
`@deepseek-ai/dsh-session-projection` 的 peer 范围从精确 `0.2.1-rc.1` 放宽到
`>=0.2.1-rc.1 <0.3.0-0`。原因不是「想放宽」，而是 **0.2.1-rc.3 起 DSH 在启动时校验
插件的精确版本要求**，pin 在 rc.1 的插件会被整包跳过：

```text
dsh: skipping profile bundle "boardwise-dsh": Error: Plugin boardwise-dsh@0.6.0 is
incompatible with dsh 0.2.1-rc.3: requirements {"@deepseek-ai/dsh-session":"0.2.1-rc.1", ...}
```

表现就是「profile 里装了、`why` 也查得到，但模型没有任何 `boardwise_*` 工具」。
放宽后 `dsh --profile <p> --dump-config` 会列出 `# == boardwise-dsh` / `tool-boardwise`。
API 面已对照 rc.3 核过：`defineTool`、`ctx.tools.register(ToolDefinition)`、
`appendPluginRecord` / `pluginRecordOf`、`SessionProjectionRegistry` 都在。

**0.2.2-rc.1（DSH NEXT 2.0.22）适配**：上游 projection 注册改为异步并返回 ready handle。
插件在完整 Promise 面出现时先等待并持有 handle；541R3 起，finalize receipt 与 stage 两个
projection 都 ready 后才一次发布 draw、delivery gate 与 stage gate。旧版只有 `then` 的可调用
disposer 仍走原同步路径，不会被误 await 成注销。这是包级兼容验证，不等于桌面安装/profile
已实测；peer 范围无需因该版本再改。

**0.3.0-rc.1 适配（2026-12-13 改）**：上游 `v0.2.3-alpha.3/session-store-package` 把
`Session` 值类、`appendPluginRecord`、`pluginRecordOf` 移到
`@deepseek-ai/dsh-session-store`，`@deepseek-ai/dsh-session` 只保留 `Session` 接口类型。
只放宽 peer 会在 ESM 链接期因缺失导出失败，所以本版把生产与测试的**值导入**迁到 store，
`Session` 类型仍从 `dsh-session` 读；四个 DSH peer 统一为
`>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0`，`engines.dsh` 同串，
`zod` 改 `^4.4.0`（实测 4.6.6 满足），`cordis` 保持 `^4.0.1`（实测 4.2.0 满足）。
**0.2.2 及更早不再声明兼容**：旧包没有 store 值类，继续用旧版 boardwise 即可；要用本包请升级到
迁移后的 0.2.3-alpha.4+ 或 0.3 线。0.3 下同版依赖 typecheck/build 通过，真实
`import('./lib/index.js')` 返回 `name=boardwise-dsh` 与四个 inject；真实 cordis / tools /
session-projection / native-registry 挂载注册 **23 个工具**，离线 `boardwise_arch` 对公开夹具
返回 exit 0 与 2 轨电源树；0.6.7 候选的完整 Vitest 为 **378 passed / 1 skipped**。
**桌面 profile 未部署**，本读数只证明包级与隔离测试面，不构成「桌面已生效」。

**0.4.0-rc.2 适配**：上游 `@deepseek-ai/dsh-*` 各子包对 `@deepseek-ai/cordis` 的 peer
从 `~4.2.0` 升为 `~4.3.0`，DSH 内部子包互相 peer 精确锁 `0.4.0-rc.2`；插件运行时 API
（`defineTool`、`ToolExecution`、`tools.register` / `tools.guard` / `tools/pre-execute`、
`Session` / `appendPluginRecord` / `pluginRecordOf`、projection `register` / `stateOf`、
`workingDirectory.get`、`fs` 切片与 `dsh.bundle.patch` insert 格式）核对无破坏性变化，
`src/` 零改动。本版将四个 DSH peer 与 `engines.dsh`（含根 shim）扩为
`>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0 || >=0.4.0-alpha.1 <0.4.1-0`，
保留 0.2.3-alpha.4+ 与 0.3.x 支持不变；五个 `@deepseek-ai/dsh*` devDependencies 同步升到
`0.4.0-rc.2`，tracked `package-lock.json` 更新并解析到 `cordis 4.3.0`；`cordis` peer 保持
`^4.0.1`（同时覆盖 4.2.0 与 4.3.0），插件自身 `version` 不变（仍为 `0.6.9`）。隔离临时
HOME/profile 下用官方 `@deepseek-ai/dsh@0.4.0-rc.2` CLI 做安装与加载验证（不授予
`allow-version` 豁免），岳当前桌面宿主（0.3.0-rc.3）未部署。详见兼容矩阵与仓库
`docs/verification/dsh-0610-release-adapter/README.md`。

**0.6.10 正式版**：随 `v0.6.10` 正式发布上述 `0.4.0-rc.2` 兼容适配，插件版本为 `0.6.10`，发布附件为 `boardwise-dsh-0.6.10.tgz`；`engines.dsh` 与四个 DSH peer 保持
`>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0 || >=0.4.0-alpha.1 <0.4.1-0`，保留 `0.2.3-alpha.4+` 与 `0.3.x` 支持并覆盖 `0.4.0-rc.2`。已安装旧版的桌面 profile 不会自动升级，请按新版本 `.tgz` 重装并重启 DSH；真实 Cordis 挂载与隔离验证读数见仓库 `docs/verification/dsh-0610-release-adapter/README.md`。

**541R3 检查点与预算闸**：受管 Session 中，`boardwise_checkup` 必须显式给 `out`。一批完成
首次深挖后，下一项 checkup/review_evidence 先要求同目录、同 callId 的
`boardwise_review_finalize(stage=initial|partial)` Session receipt；其它未交付批次也不能靠换 out
绕过。每段预算为 30 分钟或 60 个 model steps，到线拒绝下一项深挖，新的阶段收据开启下一段；
review_read/finalize/doctor 始终可收尾，已派发命令不被取消。541R4 起，真实 DSH 以 error `tool/result`
回答 pre-execute 拒绝时只清 pending，不把拒绝计成深挖或检查点。隔离 DSH 0.2.2-rc.3 已验证文件收据
不解锁、initial/partial 解锁、跨目录欠账与 tool-gap（169 passed / 1 skipped）；桌面 profile 未部署。

## 工具面

| 工具 | 包装的命令 | 关键参数 | timeoutMs |
|---|---|---|---|
| `boardwise_checkup` | `checkup [--file F \| --project P \| --instance I] --out D` | 三选一指定设计；受管 Session 的 `out` 必填 | 600 000 |
| `boardwise_arch` | `arch <file> [--out]` | `file` 必填 | 120 000 |
| `boardwise_doctor` | `doctor [--project/--instance]` | 可选寻址 | 60 000 |
| `boardwise_bridge` | `bridge call --read-only --action A --params J [--project/--instance]` | `action`/`params` 必填 | 120 000 |
| `boardwise_review_read` | `review-read --out D --section S --json TMP` | `out` / `section` 必填，完整 JSON 返回；可选本地 `compact`（`limit`/`offset` 仅配 compact） | 120 000 |
| `boardwise_review_evidence` | `review-evidence --out D [--project P] [--page U ...] [--pcb U ...]` | `out` 必填，`page`/`pcb` 可重复 | 600 000 |
| `boardwise_triage_batch` | `triage-batch --out D --input BATCH --json RESULT` | `out` / `entries` 必填，整批原子应用 | 120 000 |
| `boardwise_review_finalize` | `review finalize --out D [--strict-partial] [--dry-run]` | `out` 必填；可选 `stage=initial/partial`、`dryRun`（只校验不写盘不签收据） | 120 000 |
| `boardwise_parts_hunt` | `parts hunt --file F \| --live [--project P \| --instance I] --out D [--from-report R] [--offline] [--cache-only] [--limit N] [--cache C \| --no-cache] [--shelf S] [--apply A] [--apply-facts F] [--apply-attempts A]` | `file`/`project`/`instance` 三选一，`out` 必填；`answers`/`claims`/`attempts` 数组写插件自己的 transport 临时文件 | 1 800 000 |
| `boardwise_pcb_connection` | `pcb connection --from REF.PAD --to REF.PAD [--project P] [--instance I] [--port N]` | `from`/`to` 必填；无 file/board/live/json，焦点 PCB 即板身份，不切文档 | 120 000 |
| `boardwise_pcb_path` | `pcb path --from REF.PAD --to REF.PAD [--project P] [--instance I] [--port N]` | `from`/`to` 必填；多跳逐跳证据，无 file/board/live/json（也不给 `--json`），焦点 PCB 即板身份，不切页不选板 | 240 000 |
| `boardwise_draw_compile` | `draw compile --circuit C --presentation P --profiles S --out D --json J` | 三个输入必填，`pageBox`/`intent`/`out` 可选；整份 JSON 返回：单模块 `candidates`，页级 `pages`（见下） | 600 000 |
| `boardwise_draw_lint` | `draw lint --snapshot S --render R [--bodies B] [--netlist N] --json J` | `snapshot`/`render` 必填，`netlist` 可选；未给时电气谓词明确未运行；仅离线回放，完整 JSON 返回 | 120 000 |
| `boardwise_draw_plan` | `draw plan --layout L --circuit C --presentation P --profiles S --out D/plan.json --json J` | 四个现有文件必填，仅离线预检保存的PageLayoutPlan；`out`目录可选，默认独立持久临时目录；完整CLI JSON返回 | 120 000 |
| `boardwise_review_net` | `review-net --summary \| --net NET \| --part REF \| --from A.PIN --to B.PIN [--source-id ID \| --from-source-id ID --to-source-id ID] [--board UUID] <file>` | `file` 必填，四组查询互斥；`--source-id` 约束两端、两个新 flag 各约束一端且不得与旧 flag 同用；698 起多板工程必须 `board`（容器 BOARD uuid，逐字匹配，title/页/序号不认，重复 uuid 按名拒绝、不取第一块），**原样转发不裁剪**（空白或前后留白在 spawn 前按 malformed 拒绝，绝不把留白裁成另一个合法 uuid）；输出 `boardwise.netQuery/1`，退出码 0/2/3 | 120 000 |
| `boardwise_draw_explain` | `draw explain --summary \| --net NET \| --part REF \| --from A.PIN --to B.PIN [--source-id ID \| --from-source-id ID --to-source-id ID] [--board UUID] <file>` | 同 `review-net` 的参数契约（含 697 的双端身份与 698 的选板）；同一 NetlistView/compile_semantics 回答，接口各自独立 | 120 000 |

统一约定：

- **参数原样透传**，插件不解释。唯一的前置校验：`file` 路径必须存在（不存在 → 执行前拒绝，
  不 spawn）；`bridge` 的 `params` 必须是合法 JSON 对象字面量；`checkup` 必须恰好指定
  一个目标（`file` 或 `project`/`instance`），不替模型猜窗口。两个 PCB 工具另有 699B 的
  前导 `-` 拒绝（见下）。
- **`boardwise_parts_hunt`（555 / 701）是 checkup 的批量手册入口**，只做 argv 与文件传输，
  判断全留 Python：**四阶段** = ① 现状分类（C 号问 C 号、MPN 只出工单）→ ② `answers` 回灌手找
  URL（写 transport 临时文件后传 `--apply`）→ ③ `claims` 回灌 AI/人读到的事实与引文
  （传 `--apply-facts`，逐字引文闸与三档 trust 都在 CLI）→ ④ `attempts` 声明「真搜过/真读过
  仍没结果」（传 `--apply-attempts`，写 `search-unresolved` / `read-unresolved` 与
  `attempt.trust=agent-declared`——努力证据，不写 facts、不写货架、不清 `needs_datasheet`、
  不动 verdict）。`fromReport` 只处理报告 `needs_datasheet` 选中的位号；`offline` 零外呼。
  **提交基于已缓存页面文本的 `claims` / `attempts` 时传 `cacheOnly: true`（或 `offline: true`）即可零外呼核对缓存文本并落盘**：`cacheOnly`（`--cache-only`）只消费本地缓存与回灌文件，跳过 pypdf 预检且任何情况下都不调 `pdf_text`，无缓存文本的行按既有 offline deferred/no-document 语义；四件产物照常写、audit 0 行。它还会用缓存事实刷新四件产物而不下载。
  只回文本摘要 + 四个产物路径（`hunt-report.json` / `hunt-plan.json` / `hunt-report.md` /
  `hunt-audit.jsonl`），**几十份 PDF 正文不进模型上下文**。`shelf` 只有显式给路径才传——
  **从不默认写架**，更不隐式改全局 `parts.json`；正则提取是 candidate，过引文闸是
  `machine_verified`（仅计算，仍待人工确认），**插件不代签 verified**（喂 PDF ≠ 清闸）。
  `cache` 与 `noCache` 同时给 → 执行前拒绝，不 spawn。
  **`boardwise_review_finalize(dryRun: true)`**：向 argv 加 `--dry-run`，复用正式 finalize 的读取/重算/校验/证据检查，stdout 返回 `{dryRun, ok, issues, stage}` JSON；不写任何文件、不签 `finalize.json`、不记录 `review-finalized` Session 收据、不推进 stage gate/HARD FLOW（即使 exit 0 且 `ok: true`）。写最终报告前先跑它。
  **`boardwise_review_read(compact: true[, limit, offset])`** 是插件本地对已解析 JSON 的摘要/分页，不向 CLI 传新 flag：`coverage` 给各子项计数、`ok/status` 非正项异常与分页样本（`total/hasMore/nextOffset`）；`findings` 给总数、warning 计数与紧凑 finding 行（保留 `rule_id/severity/board/message` 与 target refs）。省略 `compact` 且未传 `limit`/`offset` 时返回值与原先逐字节一致；`limit` 默认 20、上限 200，`offset` 默认 0。
  **最终硬闸（701B）**：`report.json` 的 `needs_datasheet` 非空时，`tools/pre-execute` 会拒绝
  **没有 `stage`** 的 `boardwise_review_finalize`——必须同 Session 内跑过
  `fromReport=<review out>/report.json`、exit 0、且产物在场的 hunt，并由插件重读最新
  `hunt-report.json`：`board.fromReport` 记录绝对路径、完整清单与 `sourceMatched=true`，逐字段
  对拍后 `parts[]` 还要覆盖每块板的 `(位号, MPN/C号)`（空身份也算独立需求；同位号不同料、
  `--limit` 截断、空 `parts`、旧清单、缺来源证明、别目录/别 Session 全拒），缺 `report.json` 也拒，
  且没有还能推进的 outcome（未搜索 / 已下载未读 / 无效声明 / 非离线的 `deferred-online`），拒因
  逐类点名下一步该给 `answers` / `claims` / `attempts`。`search-unresolved` /
  `read-unresolved` / `no-identity` 允许最终 **incomplete** 交付（不是板级通过、不是找到手册）；
  `stage: initial|partial` 检查点不受影响；显式 `offline` 只豁免网络搜索那一组，不豁免已有缓存
  文档的 read。判据全在插件自己的模块（`datasheet-flow.ts`）里，不重新判任何一颗器件。
- **`boardwise_pcb_connection`（561，559/559B 的 DSH 适配）是在线 direct-only 连通证据**，
  只回答"焦点 PCB 上这两个 REF.PAD 在 direct 范围内是否共享铜"。复用 `TEXT_OUTPUT +
  executeCli`（CLI 的答案是 stdout JSON，没有 `--json` 文件，插件不伪造结构化传输）：
  exit 0 `CONNECTED`、**exit 2 `NOT_PROVEN`、exit 3 `INDETERMINATE` 或 refusal 都是 CLI 结果**，
  原样返回、不转成 TS 异常；只有启动失败（ENOENT）与超时/取消才抛。判据全在 Python：
  插件只把 `from`/`to` 的空白当输入错误（REF.PAD 语法与连通判断交给 CLI），`port` 必须是
  有限正整数（否则执行前拒绝，不 spawn）；699B 起 `from`/`to`/`project`/`instance` trim 后以 `-`
  开头（含 `-`、`-1`）同样执行前拒绝、不 spawn（argparse 会把它当选项并 exit 2，而 2 是本工具的
  NOT_PROVEN 码，不许把参数错误读成测量）。`CONNECTED` 只认两端 direct 报同一有类型
  Line/Arc（`direct-shared-track`）或一端 direct 明确是对方焊盘（`direct-other-pad`）；
  **`NOT_PROVEN` 只表示 direct 范围内没有共享图元，不是开路**（多跳/铺铜/过孔邻接在
  `unknown`/`scope` 里）。不读 `getEntireTrack`，不在 TS 重写 verdict，没有 `--file` /
  `--board` / `--live` / `--json`，不自动切页；旧 daemon 或 connector bundle 没有
  `pcb.connection_probe` 时是 exit 3 + stderr 一行 + 空 stdout 的 refusal。
  部署与发版另批；工具出现在这里不等于用户环境已安装或激活。
- **`boardwise_pcb_path`（562E，562A–D 的 DSH 薄适配）是在线多跳铜路径证据**，回答"焦点 PCB 上
  这两个 REF.PAD 之间有没有一条逐跳有据的铜路径"。与 `boardwise_pcb_connection` 并存、不互相
  替代：后者只回答 direct 范围，前者走 562 的多跳图。同样复用 `TEXT_OUTPUT + executeCli`，
  argv 固定 `['pcb','path','--from',F,'--to',T]` 只追加实给可选项，`timeoutMs=240 000`
  （699B 改：CLI 一次串行可花两次 `BridgeClient.open` 各 10 s + `sys.probe` 30 s +
  `pcb.path_probe` 150 s ≈ 200 s，再算进程与 autostart，180 s 不够留量；不低于 daemon path 的
  150 s 预算，direct 工具仍是 120 s）；exit 0 `CONNECTED`、**exit 2 `NOT_PROVEN`、exit 3
  `INDETERMINATE` 或 refusal 都是 CLI 结果**，原样返回、不转成 TS 异常。判据全在 Python：
  TS 只 trim `from`/`to` 并在空白时执行前拒绝，`port` 必须是有限正整数；699B 起四类字符串
  （`from`/`to`/`project`/`instance`）trim 后以 `-` 开头（含 `-`、`-1`）一律 spawn 前拒绝，
  合法 argv 一字不变。`CONNECTED` 的每一跳
  都要有宿主往返证据（焊盘 `getConnectedPrimitives(false)`，或两端 `getAdjacentPrimitives()`
  互认；单向邻接不算、网名不算）；**绝不用 `getEntireTrack` 当 proof**（ID 集合不是连通分量）；
  **`NOT_PROVEN` 只表示"这张已证图上没找到路径"，不是开路**——Arc、pad↔via 接触、铺铜与一切
  未裁定类型都在 `unknown`/`ignored`/`scope` 里。不暴露 `--file`/`--board`/`--live`/`--json`，
  不切页、不自动选板、不写设计；旧 daemon 或 connector 没有 `pcb.path_probe` 时是 exit 3 +
  stderr 一行 + 空 stdout 的 refusal，refusal 不打印任何三态。部署与发版另批。
- **只读优先**：所有工具都不修改设计。`boardwise_bridge` 强制 `--read-only`；CLI 目录闸拒绝
  非 read/未知动作时，结果前附 `tool-gap`，原文与 exit 保留。分诊与 finalize 只更新审查报告和
  交付收据，真实工程的设计写仍走 CLI 的身份与权限闸。
- **返回值** = `exit code` + `cli`（怎么找到的）+ `command` + 产物路径（`report.json` /
  `report.md` / `architecture.md`，逐个标 `present` / `MISSING`）+ stdout（必要时 stderr）。
  非零 exit 是**结果**不是失败（doctor / checkup 就用 exit 报告状态）；
  `checkup` 的 `3` = **说不清**（在线状态读不出来，或 `completion.verdict` 是 `incomplete`——
  审查没看全：空模型 / 器件缺手册未审 / 骨架没生成 / 覆盖有缺口），**不是通过**（073）。
- **离线 draw 的结构化结果**：`boardwise_draw_compile` 在 CLI exit 0（有候选）和 5（编译拒绝）
  都读取并返回整份 `--json` 文件——**前提是 CLI 真写出了这个文件**；`draw compile` 在
  "输入读不出" 时同样 exit 5 但不写文件，那种情况是错误（报错里显示实际 exit code）。
  `boardwise_draw_lint` 在 exit 0 / 1 同样返回整份文件。
  `boardwise_draw_plan` 直接复用保存的页候选，exit 0 / 5有完整JSON才返回，拒绝缺失/坏JSON与其他退出码；
  不再编译，不暴露page/project/instance/apply参数。预检通过不等于已画完、逐脚回读或视觉通过。
  返回的`pageDocument`与`plan.json`同目录；需要当前源码CLI支持`draw plan --layout`，
  本仓库构建成功不代表已安装到运行中的DSH。原compile/lint接口保留；当前发布包版本为0.6.10。
  `draw compile` 有两种负载：单模块 presentation 返回 `candidates` + `failureRounds`，
  页级 presentation（CLI 标 `document: "page"`，即多模块 / 有 `flow` / 模块自带 `grammarRef` /
  page lock）返回 `pages` + `moduleFailureRounds`；两者都带 `failures` / `categories` /
  `rejected` / `notes` / `previews`。页级 presentation 需要 `pageBox`（CLI 自己会拒绝没有画布盒的页）。
  exit 2、文件缺失或 JSON 损坏都是错误，不从 stdout 拼凑答案。lint 工具没有 live page 参数，
  两个工具都不提供 apply，也不在 TS 重算候选、finding、severity 或 verdict——`document` 只用来
  选校验哪一种传输形状，不用来判断图是否合法。
- **stdout 截断**：超过 32KB 时留头 16KB + 尾 16KB，中间标出丢了多少字节；stdout/stderr 里
  任何 token 形状的值一律打码（`token=***`）——daemon token 永不进日志或返回值。
- 运行时**零依赖**（只用 node 内置模块）；`@deepseek-ai/cordis` 与 `@deepseek-ai/dsh-tools`
  是 peerDependencies，由 dsh profile 提供。

## CLI 解析顺序

1. 环境变量 `BOARDWISE_EXE` —— 指向 `boardwise.exe`，或指向一个**装了 boardwise 的 Python 解释器**
   （名字像 `python`/`py` 时自动补 `-m boardwise.cli`）。指向不存在的文件 = **报错**，不会悄悄换别的
   （R3：找不到就停下来说，不自行替代）。
2. PATH 上的 `boardwise.exe`（Windows 只自动执行 **exe**；`.cmd` / `.bat` 不直接 spawn，
   因为 Node 无法在不经 shell 的情况下执行批处理，经 `cmd.exe` 又会把模型给的参数暴露在
   shell 解析下。只有批处理启动器时请改用 `BOARDWISE_EXE` 指向 exe 或 Python）。
3. PATH 上的 `python` / `py` + `-m boardwise.cli`（开发机 fallback；该解释器没装 boardwise 时，
   结果里会附一行 hint 让你改用 `BOARDWISE_EXE`）。

三条都没有 → 报错文案直接给出三出路（装 exe / 设 env / 用仓库 venv）。

注意：**插件不会自动探测仓库里的 `.venv`**。报错文案第三条「用仓库 venv」是一条**人照着做**的
出路——把 `BOARDWISE_EXE` 指向 `<repo>/.venv/Scripts/python.exe`，不是插件的自动行为。
开发机上最常见的首次失败正是第 3 档：PATH 上的 Python 能跑、但没装 boardwise，
于是拿到 `ModuleNotFoundError: No module named 'boardwise'` 和一行 hint，而不是工具结论。

## 安装

### 先决条件：dsh 进程要能找到 boardwise CLI

插件只是 spawn 本机 CLI 的薄适配层，不把审查逻辑搬进 Node。所以装完插件还要保证
**dsh 进程**能按上一节的顺序解析到 CLI；否则第一次调用会返回一条指路错误（不是插件装坏了）。
本机实测能走通的路有两条（另附源码树冒烟时的默认指向）：

**A. 把仓库装进用户级 site-packages（开发机最省事）**

```sh
pip install --user -e <boardwise 仓库>
```

这会生成 `%APPDATA%\Python\Python3xx\Scripts\boardwise.exe`；该目录通常已在 PATH 上，
插件的结果里会写 `cli: path` 并给出这个 exe 的绝对路径。dsh 桌面应用的子进程读同一份
用户级 site-packages，所以**装完即可用，不必重启 dsh、不必设环境变量**。

本机实测（2026-10-24）：`boardwise_doctor` 返回
`cli: path` → `C:\Users\<用户>\AppData\Roaming\Python\Python314\Scripts\boardwise.exe`。
若 `...\Scripts` 不在 PATH 上，改用 B 并把路径写死。

**B. 装发布版 exe，并让 `BOARDWISE_EXE` 指向它**

```sh
setx BOARDWISE_EXE "<boardwise.exe 的绝对路径>"
# 也可以指向装了 boardwise 的 Python 解释器（名字像 python/py 时自动补 -m boardwise.cli）：
setx BOARDWISE_EXE "<boardwise 仓库>\.venv\Scripts\python.exe"
```

`setx` 只影响**之后**启动的进程：重开 dsh 才生效。指向不存在的文件时插件**直接报错**，
不会悄悄换用别的 boardwise（R3：找不到就停下来说）。

**C. 源码树直接跑冒烟**：`npm run smoke` 会自动把 `BOARDWISE_EXE` 指到
`<repo>/.venv/Scripts/python.exe`，不需要额外设变量（这条只是冒烟脚本的默认值，不是第三条安装路）。

### 构建与打包

```sh
cd <boardwise 仓库>/dsh-plugin
npm install
npm run typecheck && npm test && npm run build
npm pack                       # 产出 boardwise-dsh-<version>.tgz
```

构建后可用 `npm run smoke:draw` 对真实本机 CLI 做**纯离线**验收：公开 divider 夹具编译 +
合成空页 lint 回放；不连接编辑器、不调用 apply，产物保留并打印目录。

### 装进 profile

```sh
dsh plugin --profile desktop add file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.10.tgz
dsh plugin --profile web add file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.10.tgz
# desktop / web / headless 是**不同** profile，各装一次
dsh plugin --profile headless add file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.10.tgz
```

也可以从 GitHub 装（要求仓库根的 shim 已提交，见下节）：

```sh
dsh plugin --profile desktop add github:xianyuyijinban/boardwise
```

或从 npm registry 装（**发布后**才可用，见下节 publish 指引）：

```sh
dsh plugin --profile web add boardwise-dsh
dsh plugin --profile headless add boardwise-dsh
```

包内 `dsh.bundle.patch` 会把本插件插进 profile 的 layer stack（row id `tool-boardwise`）。
验证：

```sh
dsh plugin --profile desktop why boardwise-dsh   # 应报 1 个版本，挂在 dsh-profile-desktop 下
dsh --profile desktop --dump-config | grep tool-boardwise
```

让模型跑一次 `boardwise_doctor`：daemon 在线应看到 `PASS` 行与逐项结论；
多窗口在线时那 4 项会写「未验证」（daemon 设计上不猜窗口），
用 `project=` / `instance=` 指定一个窗口即转 PASS。

### Electron 管理的 profile（本机 desktop）：用脚本，不要走 dsh plugin

本机实测（2026-11-01）：`dsh plugin --profile desktop ...` 会直接拒绝——

```text
error: profile "desktop" is managed exclusively by the Electron application
```

DSH NEXT 把 desktop profile 的所有权锁给了应用本身，CLI 不转发。**这不是 CLI 坏了**：
同一份 `@deepseek-ai/dsh` 对 `--profile boardwise-clean` 正常（`why boardwise-dsh`
能报出版本），只是 desktop 那条路被应用接管。

对这类 profile 用仓库脚本，它做 CLI 本来会做的那四件事（备份 → 改依赖 → 补 bundles →
`pnpm install` → 核对落盘版本）：

```sh
node tools/dsh_plugin_install.mjs \
  --profile D:/dsh-home/profiles/desktop \
  --tarball dsh-plugin/boardwise-dsh-0.6.1.tgz

node tools/dsh_plugin_install.mjs --profile <dir> --tarball <tgz> --dry-run   # 只看计划
```

备份落在 profile 旁（`profiles/` 不可写时退到 DSH home 根或 profile 内）的
`_backup_boardwise-dsh_<stamp>`，含 `package.json`、`pnpm-lock.yaml` 和已装包。
装完**重启 DSH** 才生效；回滚 = 拷回备份里的两个清单再跑一次 `pnpm install`。

### headless profile 的 store 分裂（已裁：新建 profile）

**现象**：headless profile 上的 `dsh plugin --profile headless add <tgz>` 会报
`ERR_PNPM_UNEXPECTED_STORE`——pnpm 认为这个 `node_modules` 是**另一个 store** 物化的，
于是拒绝在它上面继续装。

**本机证据**（2026-10-24 读文件所得，不是猜）：

```text
D:\dsh-home\profiles\headless\node_modules\.modules.yaml
  storeDir:        C:\Users\<用户>\AppData\Local\pnpm\store\v11
  virtualStoreDir: C:\Users\<用户>\.dsh\profiles\headless\node_modules\.pnpm
D:\dsh-home\profiles\desktop\node_modules\.modules.yaml
  storeDir:        D:\.pnpm-store\v11
  virtualStoreDir: D:\dsh-home\profiles\desktop\node_modules\.pnpm
```

headless 的 `node_modules` 是早先 `~/.dsh` 时代物化的，profile 后来搬到了
`D:\dsh-home\profiles\headless`，但 `.modules.yaml` 里记的还是旧的 store 与旧路径；
desktop 则用 `D:\.pnpm-store\v11`。两套 store 对不上，pnpm 就报这个错。

**最小复现**（2026-10-24 实测触发；在已存在的 headless profile 上再装一次即可，不需要先卸载，
pnpm 在解析阶段就拒）：

```sh
dsh plugin --profile headless add file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.1.tgz
# → ERR_PNPM_UNEXPECTED_STORE（modules dir 的 store 与当前 store 不一致）
```

**处置（2026-10-24 已裁）**：不要为了消掉这个报错去清空或重链 `DSH_HOME` 的 pnpm store——那会牵动
desktop / web 两个在用的 profile。也不迁移旧 headless 的 `node_modules`；从 headless 模板新建一个干净
profile，在它上面安装：

```sh
dsh --profile boardwise-clean --from-default-profile headless --dump-config
dsh plugin --profile boardwise-clean add file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.1.tgz
```

本机实测：安装 431ms 成功，`--dump-config` 出现 `# == boardwise-dsh` / `tool-boardwise`；旧
`headless` 的 store 与 `node_modules` 一个字节未动。现有 headless 里已经装好的 0.1.3 仍可照用，
需要干净安装就用新 profile。

### web profile：旧 profile 不硬修，新建 `boardwise-web-clean`

现有 `web` profile 的 `node_modules/.modules.yaml` 还记着
`C:\Users\xiangyu\.dsh\profiles\web\node_modules\.pnpm`（profile 搬过家），在原 profile
上安装会报 `ERR_PNPM_UNEXPECTED_VIRTUAL_STORE`。不重建旧 `web` 的依赖，按 headless 同法
从 web 模板新建一个干净 profile：

```sh
# 当前 Desktop CLI；版本目录以本机 host-commands 为准
DSH="$HOME/AppData/Roaming/DSH Desktop/host-commands/desktop/generations/<hash>/bin/dsh.cmd"
"$DSH" --profile boardwise-web-clean --from-default-profile web --dump-config
"$DSH" plugin --profile boardwise-web-clean add \
  file:E:/boardwise/dsh-plugin/boardwise-dsh-0.6.1.tgz
"$DSH" --profile boardwise-web-clean --dump-config | grep -n 'tool-boardwise'
```

本机实测：安装 377ms，`--dump-config` 出现 `# == boardwise-dsh` / `tool-boardwise`。
启动 web 时用 `--profile boardwise-web-clean`；旧 `web` profile 保持原样。

### DSH STORE 那条命令现在能用了（根 shim）

DSH STORE 的安装命令指向的是**仓库根**：

```sh
dsh plugin add github:xianyuyijinban/boardwise
```

**根目录过去没有 `package.json`**，pnpm 只能伪造一份占位清单，把整仓当普通依赖装进去：
不报错、也**不挂任何 bundle**——于是 0 工具注册，插件看着像「装了但用不了」。
这是那条命令的历史死因，**不是配置问题**。

仓库根现在补了一份**纯 shim** `package.json`（`"name": "boardwise-dsh"`、版本与插件同步、
`main` / `types` 指进 `dsh-plugin/lib/`、`dsh.bundle.patch` 指向
`dsh-plugin/cordis.patch.yml`），装上它就能真正挂上 bundle、注册 23 个工具。
shim **不是** npm 工程：没有 `scripts`、没有 `dependencies`，根目录不跑构建。
根 shim 与子包的 `engines.dsh` 一致，不支持的旧内核会在安装期被具名拒绝，而不是等
`dsh-session-store` 导入时才失败。

**shim 必须提交进 HEAD 才会生效**：pnpm 的 git 依赖物化的是**提交树**，
工作区里未跟踪的改动一律不进安装结果（实测：根目录新建的未跟踪标记文件在装出来的
`node_modules/<pkg>/` 里**不出现**）。所以 shim 落盘但没 commit 时，商城那条命令
**仍然是老样子**（placeholder + `declares no dsh.bundle`）。

- **首选仍是 tarball**（离线、可重现、不依赖 registry），其次 npm（发布后），
  **商城根命令只作为最后兜底**——它把整仓当依赖拉下来，体积与版本都跟着 git 走。

验证（本机到 github.com:443 不通，离线替身用 `git+file:///E:/boardwise`）：

```sh
# ① 工作区里的 shim 形状对不对（不依赖 commit，装的是工作区本身）：
dsh plugin --profile <临时 profile> add file:E:/boardwise
dsh plugin --profile <临时 profile> list            # 依赖里应见 boardwise-dsh（不是 boardwise）
dsh --profile <临时 profile> --dump-config | grep tool-boardwise
# ② shim 提交之后，商城那条路（git）才等价：
dsh plugin --profile <临时 profile> add git+file:///E:/boardwise
```

②在 shim 未提交时会打 `dsh: warning: … declares no dsh.bundle`——那是 HEAD 里还没有
shim 的**正确**警告，不是命令写错了。

### 发布到 npm registry

发布要仓库 owner 的 npm 账号，**本仓库不代发**：

```sh
npm login                       # 用 owner 账号
cd dsh-plugin
npm publish --access public     # 源码：只要 dsh-plugin/，不是仓库根
```

发布前自查：

```sh
cd dsh-plugin && npm run check  # typecheck + test + build
npm pack                        # 产出 boardwise-dsh-<version>.tgz
tar -tzf boardwise-dsh-<version>.tgz   # 应含 lib/index.js、lib/types/、cordis.patch.yml
npm publish --dry-run           # 只看文件面，不上传
```

`package.json` 的 `files` 白名单决定发布内容（`lib` / `src` / `cordis.patch.yml` / `README.md`）；
`lib/` 已入库（DSH STORE 的固定提交自动化只读 git 树，不跑 `prepare`/`build`）。

### 已验证的 dsh 版本

下表前五项是历史兼容证据，**不是 0.6.7 的支持声明**；0.6.7 从
`0.2.3-alpha.4` 起支持，0.2.2 及更早版本不再兼容。

| dsh | 结果 | 证据 |
|---|---|---|
| `0.1.7-rc.2` | 历史通过（0.6.7 不支持） | 2026-09-29 实测：`plugin add` exit 0、bundle patch 生效、4 工具注册 4/4、`boardwise_arch` 真调 exit 0 |
| `0.2.0-rc.1` | 历史通过（0.6.7 不支持） | 同一轮实测，输出与 0.1.7-rc.2 **逐字节相同** |
| `0.2.1-rc.2` | 历史通过（0.6.7 不支持） | 2026-10-24 桌面 profile 实测：`plugin why` 报 1 个版本、`--dump-config` 有 `tool-boardwise`、`boardwise_doctor` 真调 exit 1（daemon 在线、结果非失败）、`boardwise_checkup` 真调 exit 3 且 report.json / report.md / architecture.md / design-intent.md 四件产物均 `[present]` |
| `0.2.2-rc.1` | 历史通过（0.6.7 不支持） | 2026-11-06 同版依赖 typecheck/build + **137 passed / 1 skipped**；隔离 `bw022` 的 `plugin why` 报 1 个版本、`--dump-config` 含 `tool-boardwise`；DSH NEXT 2.0.22 桌面应用尚未实测 |
| `0.2.2-rc.3` | 历史通过（0.6.7 不支持） | 2026-11-16 `boardwise-clean` 同哈希插件、真实 projection/listener：文件收据不解锁、initial/partial 解锁、跨目录欠账与 tool-gap；**169 passed / 1 skipped**；桌面 profile 未部署 |
| `0.3.0-rc.1` | ✔ 包级与隔离测试通过 | 2026-12-14 同版依赖（cordis 4.2.0 / dsh-tools、session、projection、store 均 `0.3.0-rc.1` / zod 4.6.6）typecheck/build 通过；真实 ESM import、23 工具注册与离线 `boardwise_arch` exit 0；0.6.7 候选完整 Vitest **378 passed / 1 skipped**；桌面 profile 未部署 |
| `0.4.0-rc.2` | ✔ 包级与隔离 profile 安装/启动实测通过 | 同版 devDeps（`0.4.0-rc.2` / cordis `4.3.0` / zod `4.6.6`）typecheck/build/smoke 通过、Vitest **397 passed / 1 skipped**（Node `24.22.3`）；全新隔离 `DSH_HOME` 下官方 `@deepseek-ai/dsh@0.4.0-rc.2` CLI `plugin add` exit 0（无 `allow-version` 豁免、无 `compatibility.json`），`--dump-config` 含 `# == boardwise-dsh` / `tool-boardwise`；真实 Cordis profile 启动 `apply()` 实际挂载注册 **24 个 `boardwise_*` 工具** 后干净退出（exit 0）；旧范围负向对照被 preflight 以 `nothing was installed` 拒绝（exit 1）；岳当前桌面宿主未部署（见仓库 `docs/verification/dsh-0610-release-adapter/README.md`） |
| `0.4.0-rc.2`（0.6.10 正式版） | ✔ 隔离 `.tgz` 安装、`--dump-config` 与真实 Cordis boot 通过 | 2026-12-30 实测：Node 24.22.3 下 `npm ci`/typecheck/build 与两项 smoke 通过，Vitest **397 passed / 1 skipped**；Node 24.24.0 官方 CLI 在全新隔离 `DSH_HOME` 无豁免安装本附件（exit 0、无 `compatibility.json`）；`--dump-config` exit 0、含 `# == boardwise-dsh` / `tool-boardwise` 且无 skip；真实 Cordis boot 退出 0，挂载 **24 个 `boardwise_*` 工具**，四服务均为 true。 |
| `0.3.0-rc.3`（0.6.10 正式版） | ✔ 隔离 `.tgz` 安装、`--dump-config` 与真实 Cordis boot 通过 | 2026-12-30 实测：官方 `@deepseek-ai/dsh@0.3.0-rc.3` CLI、Node 24.24.0，另起全新隔离 `DSH_HOME`；无豁免安装本附件 exit 0、无 `compatibility.json`；`--dump-config` exit 0 含 `# == boardwise-dsh` / `tool-boardwise` 且无 skip；真实 Cordis boot 退出 0，挂载 **24 个 `boardwise_*` 工具**，四服务均为 true。 |

原始日志与结论：`outputs/066_dsh_matrix/VERDICT.md`（零 FAIL 格；`0.2.1-rc.2`
一行是 2026-10-24 在桌面 profile 上的补读，不是矩阵里那一轮的产物）。

- **peer 范围（0.4.0-rc.2 适配后）**：`dsh-tools`、`dsh-session`、`dsh-session-projection`、
  `dsh-session-store` 四个 peer 与 `engines.dsh` 同为
  `>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0 || >=0.4.0-alpha.1 <0.4.1-0`。三条分支
  分别覆盖迁移后的 0.2.3 线、0.3 线与 0.4.0 线（含 `0.4.0-rc.2` 及未来 `0.4.0` 正式版，不含
  `0.4.1-alpha.1`）；`0.2.2` 及更早、以及没有 `dsh-session-store` 值类的迁移前版本不在声明内。
  **为什么写预发布 tuple**：node-semver 只放行「范围里存在同 major.minor.patch、且自身带
  预发布标签的比较符」的预发布版本，单段 `<0.3.0-0` / `<0.4.0-0` 会静默排除同版本预发布
  （如 `0.3.0-rc.1` 或 `0.4.0-rc.2` 优先级高于 `0.4.0-0`）；把每个 tuple 显式写进 `||` 分支，
  npm 消费者才装得上。0.3 适配时的旧两分支范围作为历史记录保留在上方适配说明中，不再作为现行上界。
- **本次实测**：devDeps 五包与 lock 固定到 `0.4.0-rc.2` + cordis `4.3.0` 实测通过；`0.4.0` 正式版
  及 `0.2.3` 声明区间内其它小版本未逐版实测，0.2.2 及更早不再声明（旧 boardwise 包的历史证据
  不冒充新包兼容）。更老的 rc 没有逐版实测，不为它们编造分支。
  pnpm 物化与 DSH 启动兼容性判定是两层：当前加载器以 `engines.dsh` 判定（未声明它时才看 DSH
  peer），npm 消费者仍看 peer；**包装上了不等于内核会加载**，不得用 pnpm 安装成功替代加载验证。
- **依赖面**：`cordis` peerDep 保持 `^4.0.1`（实测覆盖 4.2.0 与 4.3.0），`zod` 从 `4.4.x` 改为 `^4.4.0`
  （实测 4.6.6）；四个 DSH peer、`@deepseek-ai/dsh-session-data` 与 `zod` 在 devDependencies
  固定同版，保证 npm 锁文件和类型检查可复现；它们不是新增生产依赖。

## 开发

```sh
npm run typecheck     # tsc --noEmit（src 为唯一被检查的源码）
npm test              # vitest run tests —— 170 例（169 过 1 跳过；mock spawn，不起真进程）
npm run build         # → lib/
npm run smoke         # 独立冒烟：import lib/index.js，真起 CLI（见下）
```

`npm run smoke` 是任务书 §2 的独立冒烟脚本，**真机只读**：

1. `boardwise_doctor`：真连 daemon（127.0.0.1:61190），断言真报告（有 PASS 行、提到 daemon）；
2. `boardwise_arch file=tests/fixtures/ch340_golden.epro2`：离线骨架 + TODO 槽位 + 轨计数；
3. `boardwise_checkup --file` 同一夹具，`--out` 进临时目录：断言 `report.json` /
   `architecture.md` **真存在且有内容**，且结果里标 `[present]`，另解析 report.json 校验结构；
4. 三条错误路径：文件不存在（spawn 前拒绝）、`BOARDWISE_EXE` 指向不存在的文件、
   PATH 上什么都没有——各自断言明确报错文案。

它不碰在线编辑器写动作，也不调 `bridge` 任何动作。

在受限文件沙箱里跑时，第 3 步可能报 exit 1 而不是 0/3：node 在 `%TEMP%` 建的目录，
沙箱外的子进程 Python 写不进去（`PermissionError: …\report.json`）。这是环境 ACL 限制，
不是插件缺陷——真实桌面 dsh 里同一调用返回 exit 3，四件产物均写出。

## 非目标

不做 dsh 客户端（浏览器半边）插件、不做主题/UI、不发 npm registry、
不在 TS 侧实现任何审查逻辑、不提供写操作工具（edit apply 走 CLI）。
dsh SKILL 加载机制与本仓库 SKILL.md 的衔接是后续任务，本插件只负责工具面。

## 权限与边界（DSH STORE 固定源码审查对应）

- **进程**：spawn 本机 `boardwise` CLI（子进程）；`file` 参数不存在时执行前拒绝，不 spawn。
- **文件**：只写用户显式给的 `--out` 目录；读取工程文件/报告。不碰其它路径。
  受管 Session 没给 `--out` 时由 R3 在执行前拒绝；只有未挂 R3 的部分挂载才由
  `boardwise_checkup` 自己建系统临时目录（`os.tmpdir()` 下 `boardwise-dsh-*`，每次一份）。
  临时目录不在当前目录，也不会在结束时清理（报告要留给模型读）。
- **网络**：**插件自己**只经本机 loopback 访问 boardwise daemon（127.0.0.1:61190，经 CLI），不另开连接；
  但**子进程会外呼**——非 `offline` 的 `parts hunt` 经 CLI 访问立创器件目录与已找到的下载地址
  （`hunt-audit.jsonl` 逐行记录，`request` 只许 C 号或 MPN 逐字，绝不带设计名/网名），`parts fetch` 同理。
  因此「插件不直连外网」不等于「所有工具零访问外部服务」：**只有 `parts hunt --offline` 是零外呼**，
  它仍会读本机缓存（离线豁免网络，不豁免磁盘）。
- **失败边界**：CLI 非零 exit 原样作为结果返回（不伪装成功）；stdout 超 32KB 截断并标注；token 形状的值一律打码。
- **依赖**：运行时零依赖（node 内置模块）；`@deepseek-ai/dsh-tools`、`dsh-session`、
  `dsh-session-projection`、`dsh-session-store`、`@deepseek-ai/cordis` 为 peerDependencies，
  由 dsh profile 提供；`zod` 是 peer（`^4.4.0`）。devDependencies 固定四个 DSH peer、
  `@deepseek-ai/dsh-session-data` 与 `zod@4.6.6` 的同版测试组合，不改变运行时 peer 合同。
