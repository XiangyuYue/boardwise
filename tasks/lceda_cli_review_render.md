# LCEDA 官方原生渲染作为审查证据

## ① 前因后果

`review-official-evidence` 默认只采原生 DRC；`tasks/lceda_cli_review_netlist.md` 已在当前
混合工作树补上显式 netlist 证据，并完成聚焦离线验收，但尚未做实机合并或发布集成。
图片仍要绕到独立的 `lceda render schematic` 命令，报告没有可回读、可校验的原生图片引用。

现有 `lceda_cli.collect_schematic_render_evidence` 已封闭调用一次无参 `getPngFile()`，支持单
PNG 和经完整页表绑定的多页 ZIP。旧适配器曾以 `UNSUPPORTED_ARCHIVE` 拒收所有 ZIP；
2026-12-12 的 `schematic-page-name-and-index/v1` 只在用户确认的 `test V4` P16（7/7）实机
通过，不能外推到其他页或其他归档布局。任务书见 `tasks/lceda_cli_render_zip.md`。

本批只闭合「显式渲染采集 → PNG 与取证回执落档 → 报告引用 → artifact 哈希回读」。
不改规则、模型、findings、分诊、板级 verdict，不做逐脚连通比较，不把 PNG 写成视觉通过。
真实 EDA、大于 8 MiB 响应、bridge 回退和发布均须另批授权。

## ② 当前树状态

- 岳于 2026-12-12 裁定：审查线后续在主仓 `main` 开发；旧 `.tmp_review_line` 只标记废弃，
  不自动回收。本任务书编写时 HEAD 为 `d97ba0d735192a29ae1577bf1420ca8605709a41`。
- 工作树是混合未提交。前序官方网表批已经修改 `cli.py`、`commands/review.py`、
  `engines/{officialcli,checkup}.py`、`contracts/cli/v1.json`、DSH lceda 工具及测试；
  这些是本批的直接基线，不得用 HEAD 版本覆盖。
- 绘制线的 draw 工具、注册测试、文档与测试改动也在同一工作树，均不是本批资产。
  `dsh-plugin/tests/register.spec.ts` 是混合文件，只允许主代理追加官方工具参数断言。
- 开工时必须重新记录 HEAD、`git status --short`、本批文件 SHA-256 和聚焦基线；若 HEAD
  或前序 hunk 已变化，先更新本节的实际读数再动手。备份放 `.tmp_lceda_review_render/`，
  禁止依靠 `git checkout/restore` 回退。

现有因果点：

1. `engines/officialcli.py` 的 `byMode` 与 `attempted_channels` 目前把非 netlist 粗归为 DRC；
   新增 render 时必须同时拆开，不得让渲染进入 DRC 计数或 `byMode`。
2. 渲染适配器用临时 `artifactBase64` 把已验证 PNG 交给 CLI。它只能在内存中传递，严禁进入
   `report.json`、Markdown、命令/DSH 回执或日志。
3. 当前 `sources[].captureFile` 指向 JSON capture。渲染需要额外的 PNG artifact 引用，两个
   文件都要接受既有 artifact 存在性、大小和 SHA-256 回读，不得只验证 JSON 而漏掉图片。

## ③ 文件域与禁触清单

本批是独立 CLI/DSH 集成批，遵循 `tasks/shared-platform.md`。只允许按需修改：

- `src/boardwise/cli.py`、`src/boardwise/commands/review.py`；
- `src/boardwise/engines/officialcli.py`、`src/boardwise/engines/checkup.py`；
- `src/boardwise/engines/reviewread.py` 中 artifacts 对 PNG 引用的最小通用支持；
- `contracts/cli/v1.json`（只由生产 parser 重生成）；
- `dsh-plugin/src/lceda-tools.ts`、`dsh-plugin/lib/lceda-tools.js` 及该工具实际生成的声明；
- `dsh-plugin/tests/lceda-tools.spec.ts`；
- `tests/test_lceda_cli_review_consumption.py`、`tests/test_537d_review_read_artifacts.py`
  及本批确实需要的新匿名测试；
- 本任务书、`docs/review-sop.md` 的本节、`tasks/lceda_cli_acceptance.md`、
  `tasks/review-line.md` 本批段落。`PROGRESS.md`/`TASKMAP.md` 仅主代理收尾追加本批记录。

禁触：

- `src/boardwise/lceda_cli.py`、render ZIP 映射代码与其夹具；本批只消费现有采集器；
- `engines/draw*`、`core/layoutplan.py`、所有绘制算法、`dsh-plugin/*draw*`、
  `docs/draw*`、`tasks/draw-line.md` 和绘制测试；
- bridge/connector、parser/model、rules、Rust、离线容器处理、既有 fixtures 和私有证据；
- 依赖目录、lockfile、安装配置、版本号与发布件；不因构建顺手改写它们；
- 旧 `.tmp_review_line` 及任何其他 worktree。

不得用「重新生成」覆盖混合文件中的他人 hunk。生成物必须逐文件对照来源，只保留本批变化。

## ④ 合同、兼容矩阵、负控与验收

### 公开合同与顺序

1. 新入口为 `review-official-evidence --kind schematic --channel render`；DSH 同一工具增加
   可选 `channel: "render"`。省略或 `drc` 保持原路径，`netlist` 保持前序工作树行为。
2. render 只支持 schematic；PCB 组合以及不适用的 `--mode`/`--include-groups` 必须在启动
   runner 前具名拒绝。报告必须持有非空项目 UUID，目标工程/页逐字匹配，不做会话猜测。
3. 顺序固定：读取并校验报告 → 采前 preflight → 现有 render collector 一次 → 校验返回
   身份与覆盖 → 采后身份回读 → 写 PNG/JSON capture → 重读原报告确认未变 → 合并报告。
   身份不符时不合并、不落 PNG artifact；不得切页、增加 DRC/netlist 调用或退回 bridge。
4. 复用现有 `lceda render` 的严格 Base64、PNG 字节数/哈希、独占写和写后回读路径。
   在 postflight 前图片只存在内存。PNG 文件名携带图片自身 SHA-256；相同字节只回读复用，
   同名异字节拒绝，绝不覆盖。未通过验证时没有 PNG artifact 和 `complete=true`。
5. JSON capture 沿用现有 write-once 机制，保存去除 `artifactBase64` 的完整取证信封。
   `sources[]` 的 `captureFile` 继续指向 JSON，新增 `artifactFile` 指向 PNG；两者都含
   `file/bytes/sha256`。`review-read --section artifacts` 对两类文件都验证存在性、大小和哈希。
6. 报告 source row 只暴露允许字段：render 的 `mediaType/bytes/sha256`、coverage、capture 与
   artifact 引用、脱敏 archive 概要及错误码。报告、Markdown和回执不含图片正文、base64、
   原始 ZIP、页表、宿主原文或 transport 正文。命令/DSH 回执只引用摘要，不传图片。
7. `mode=render` 的 source 与 DRC/netlist 分行；同目标重采的旧行进入 `superseded`，不同
   `checkedAt` 不互相擦除。`byMode` 只含 DRC，`notAttempted` 仅在没有 render 尝试记录时
   保留 `render`，`attempted_channels` 不把 render 报成 DRC。
8. 沿用现有退出码：退出 0 只表示完整图片、报告项目已核验、capture/artifact 落档并合并；
   它不表示视觉通过、整板 clean 或可投板。图片存在也不替代人工视觉自审。

### 两个实际消费者与不变项

- CLI 与 DSH 消费同一份 JSON；TS 只构造参数并透传结果，不重判身份、coverage 或 verdict。
- 默认/显式 DRC 与前序 netlist 的调用次数、报告行、capture、回执和退出码保持等价。
- 离线 `netlist` 节、findings/counts/severity、分诊、`review-summary.md`、独立整板报告和
  `conclusion` 不因 render 合并改变；比较整个报告对象，不只比较摘要。

### 兼容矩阵

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V4 在线 | 假 runner 的单 PNG、合法 ZIP、身份漂移与错误路径 | 本批无实机授权；P16 历史成功不替代本批实机 |
| V3 宿主 | 不覆盖、已停止支持 | 不安排适配或验收 |
| 离线报告 | 已有报告合并、重读、篡改与并发变化负例 | 不重新解析离线模型，不重算 verdict |
| `.epro2/.eprj2/.eprj3` | parser 未改，未覆盖 | 不声称容器兼容扩大 |
| 单/多板 | 只绑定报告项目和一个显式原理图页 | 不做跨板聚合；多板结论不扩大 |
| 重复 PCB / 分歧库 | 选择逻辑不改，未覆盖 | 重复 PCB 不得双审、分歧库不得串板的既有守卫不变 |
| 普通器件 / CBB | 只采页图，不解释器件 | 不声称 CBB 或逐脚语义覆盖 |
| 单 PNG / 多页 ZIP | 复用既有校验；乱序、歧义、破损、错页负例 | 不按 ZIP 位置猜页，不支持其他归档布局 |
| 官方 CLI / bridge | 仅官方显式路径 | 无静默 bridge 回退，不替换离线判断层 |

### 聚焦测试与变异

- 开工重跑并记录实际基线。前序 netlist 的 221 passed、DSH 91 passed 和 ZIP 批的读数只是
  历史参考，不得直接抄作本批结果。
- pytest 覆盖本批消费测试、render adapter/surface/ZIP 既有测试、
  `test_537d_review_read{,_artifacts,_netlist}.py`、`test_540_cli_review.py`、
  `test_540c_contracts.py`、`test_owner_rules.py`、`test_dsh_plugin_sync.py`，使用独立
  `--basetemp=.tmp_pt_lceda_review_render_*` 和单 worker。
- DSH 跑 `lceda-tools.spec.ts` 与主代理维护的 `register.spec.ts` 官方段及 typecheck；构建在
  隔离副本或临时 outDir 完成，只与仓库副本对拍并同步本批 lceda 生成件，不在混合主树整包
  build 后覆盖绘制线生成物。完整 build 留集成验收。
- 至少三项因果变异均须先红、再 `cp` 恢复并核对 SHA-256：
  ① 跳过采后身份绑定；② 让 `artifactBase64` 进入报告或回执；③ 把 render 归入 DRC
  `byMode`/`attempted_channels`。另验 PNG 篡改与同名异字节拒绝，不能用恒真断言凑红。
- 回退只撤销本批新增 channel、artifact 引用和分类变化，不能回滚前序 netlist 或他人改动。

## ⑤ 纪律与红线

只在主仓 `main` 的本批文件域工作；审查与绘制按 hunk 隔离。零 Git 写/推送、零删除、零
worktree 操作、零全量 pytest、零真机、零联网、零部署/发布，非任务书点名文件一律不碰。
不清理依赖事故或临时文件，不修改 fixtures，不用放宽校验、扩大页框或调测试凑绿。

真机若后续另批授权，只读任务书逐字点名的 `test V4` 和显式页，不自动 open/focus/save；
图片和原始工程留本地脱敏证据，不进入公开 fixtures。PNG 证据始终不等于视觉通过。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟；主代理负责关键 diff、独立变异和最终验收。长命令带超时，
pytest 使用独立 basetemp，不跑全量，不额外线 agent。证据放
`evidence/lceda-cli-review-render/`，一次性产物放 `.tmp_lceda_review_render/`。

交回不超过 2000 字，必须附：实际命令与汇总行、开工/最终 HEAD 和状态、本批文件清单、
两项以上变异原文与恢复 SHA-256、CLI/DSH 对拍、artifact 篡改负例、未覆盖项及下一步最小
动作。没有实机就明确写「未实机」；没有全量就明确写「未跑全量」；不得写已提交、已部署、
视觉通过或板级通过。本批成果不自动获得 Git 提交或发布授权。

### 2026-12-12 P1 离线验收

- 开工基线为 Python **434 passed**、DSH **91 passed**；最终实现与注册断言后，同一聚焦域为
  Python **442 passed in 21.56s**、DSH **94 passed**，typecheck 通过，
  `python -m tools.cli_contract` 报 `CLI contract matches production`。
- 隔离 outDir 生成并同步 lceda JS/声明；`src/lceda-tools.ts` SHA-256 为
  `D8227B5B6BE180D38CBF415EF59C1B4015D8F85C9D0B9BD8021D3E4D45AF7569`，生成 JS 为
  `5488072AEE7B2ACF18CD114ADDABA622062D9B3A537819E8F266F7A94D91C68B`，声明为
  `011B6C342612A3932268ED0453DA5A9E58571FB304BAC5EB3F2301F252B648A2`。
- 新增 8 条 render 用例覆盖成功链、三类身份漂移、非法输入零调用、图片复用/同名异字节、
  未验证 PNG 和摘要与内存图片不一致。PNG 篡改由 artifacts 回读具名失败；capture、报告、
  Markdown 和回执均无图片正文或 Base64。
- 主代理四项独立变异均先红并 `cp` 恢复、核对 SHA-256：跳过采后身份绑定、保留
  `artifactBase64`、把 render 归入 DRC，以及 `_render_artifact_matches` 恒 True。
  最后一项最初暴露 **7 passed** 的空转缺口，补
  `test_native_render_summary_disagreeing_with_its_bytes_is_never_merged` 后实测
  **1 failed, 31 deselected**；恢复 `cli.py` SHA-256
  `0D620616F3C0D155D34672847E2CE3BC13C620BA0442D9754872ADE137D4CA9B`。
- 子代理 1 名，另有一次同域测试续审；主代理亲审关键 diff、注册断言和全部四项变异。
  本批未跑全量、未实机、未提交、未部署，不声称视觉或板级通过。P2 实机另记。
