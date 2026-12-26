# 双绘评测协议（draw-gen-s1 G05）

- 适用阶段：`draw-gen-s1` 阶段一评测底座及后续所有 A/B 独立双绘批次（开发集、回归集、盲测集）。
- 配套脚本：`docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py`（纯 Python 标准库单文件、单进程、零第三方依赖；只做台账校验与比率统计，不是编译器/布局器/路由器）。
- 配套模板与结构合同：
  - `docs/verification/draw-gen-s1/G05/templates/manifest.template.json`（可直接通过 `validate` 的合法示例 manifest）
  - `docs/verification/draw-gen-s1/G05/templates/batch.template.json`（含 `items` 数组、可直接通过 `validate-batch` 的合法示例批次；含 1 题完整已审 + 1 题超时未审示例）
  - `docs/verification/draw-gen-s1/G05/schemas/manifest.schema.json` 与 `schemas/batch.schema.json`（JSON Schema draft 2020-12 字段结构镜像；跨字段条件规则以 Python 校验器为可执行权威）

## 0. 规则依据与不可逾越边界

本协议逐条落实下列现行文件的明文裁决（路径与行号依据）：

| 依据文件与行号 | 本协议落实的规则 |
| --- | --- |
| `AGENTS.md` §0.2（13–36 行附近，「一张图一个责任子代理」与 agent-adjusted 主链裁决）、`AGENTS.md` 红线 4（删除一律进回收站、禁止直删命令） | A、B 每张完整原理图各只有唯一责任绘图子代理；03/C/D 只审不画；脚本运行时零文件删除，`report` 默认拒覆盖、`--force` 覆盖前先备份 |
| `docs/draw-development-process.md`（GOV1 版）§2.1:32–36 | 「能画 → 画对 → 画好」内部推进顺序与「交付三关红线」分开：离线候选/未闭环产物只能记未验收，不能冒充过三关 |
| 同上 §3.4:103–110 | 两类正式题面：`open_nl` 自然语言开放题（不附现成网表，允许等价选型并登记依据）与 `schematic_repro` 原理图/指定复现题；逐脚核对基准分别是 01 冻结期望表与源网表 |
| 同上 §3.5:112–130 | A/B 公平双绘（同题面哈希、等预算、同模型尽量相同并披露差异）、独立上下文与目录不互喂、一张图一个责任子代理、03/C/D 全新上下文只审不画、**先封存首稿及失败/拒答/超时件再评审**、C 电气与 D 视觉独审后再对原工程与互比、同网表复测单独编号/预算/分母 |
| 同上 §3.6:132–151 | 按源项目分 dev/regression/blind，同源改名/参数衍生不得跨集，看过的转回归永不再报盲测，四题（LDO/MCU/光耦/反激历史族）只作回归；分母恒为全部派题数；7 项统一指标与 Agent 五类①–⑤ / 工具两类⑥–⑦ 归因及前置证据；P4 `10/30/5` 仅为未达参考非授权 |
| 同上 §4.4:215–240 与 §4.1:155–159 | 交付三关（机器/格式闸、重载后 Protel2 逐脚对拍+负控、原生渲染独立盲读+主代理亲看）互不替代；真实写入→宿主保存→关闭并从磁盘重新加载→Protel2 逐脚通过+原生 PNG 亲看，缺一环只能写「未验收」；03 输入不含实现者推理过程 |
| `docs/verification/draw-gen-s1/G03/STAGE2_PLAN.md` §2.3、§3.1–3.2、§4 | A/B 禁读清单与目录隔离、独立 `.eprj3` 测试工程避免跨页同名网并联与重编号互踩、字段命名兼容（`pinExactMatch/pinDeclaredTotal`、`primaryBucket`、七桶归因）与「负控未全 FAIL / lint skipped 非空 / expectedNetlistChecked=false 不得报三关过」 |

硬边界重申：

1. 本协议与脚本**不授权改 `src/`、编译器、布局器或布线器**；判⑥/⑦工具缺口只登记最小复现与回执，后续按总纲 §2.3 三步单独报批。
2. 既有 LDO、MCU、光耦、反激四题族只入 `regression`（台账写 `split="regression"` 并在报告说明属四题族），不充当陌生泛化证据。
3. 正式盲测题与每批实际题数须岳点名批准；本协议示例模板中的 `problem_id`、`source_project_id`、哈希与路径均为**合法示例占位值**，开跑前必须替换为当批真实冻结值。

## 1. `problem_id` 与 `source_project_id` / `derived_from_source_id` 建档规则（防同源拆模块跨集）

### 1.1 三个标识各管什么

- `problem_id`（非空字符串，**批次内唯一**）：一次正式派题的唯一编号，建议 `<集合前缀>-<序号>-<短代号>`，例如 `DEV-202701-03`、`BLIND-202702-01`。同一题在同一批次里重复登记会被 `validate_batch` 硬拒（防拿修订件重复充数）；同题不同轮次若要分别存档，必须另开批次目录或明确不同批次文件，绝不靠改 `problem_id` 把同一道题伪装成两道陌生题。
- `source_project_id`（非空字符串）：**同一开源原项目的唯一根标识**，一旦确定终身不变。推荐格式 `<来源平台>-<仓库owner>-<仓库名>-<commit短sha>`（例：`github-owner-boardname-9f2c1ab`），不要用本地文件夹名、分支别名或压缩包显示名（同名文件夹可能来自不同项目，改名文件夹也不会变成新源）。自造开发题（如 G03 自造开发题族）由出题者在出题时指定唯一根标识（如 `SELF-DEV-USB-C-PD-01` 的根 `SELF-DEV-USB-C-PD`），并登记它不属于任何外部开源项目。
- `derived_from_source_id`（可省略或 `null`，填写时非空字符串）：当本题是位号匿名化、网名替换、参数/封装微调、并联支路等**衍生题**时，填写其根源原项目的 `source_project_id`（根标识）。非衍生原题填 `null` 或省略。脚本取根源标识为 `derived_from_source_id or source_project_id`，同时对 `source_project_id` 与 `derived_from_source_id` 构成**血缘集合**做跨集查重：只要其中任一标识出现在两个不同 `split` 中即硬报错。

### 1.2 防止「同源拆模块跨集」与「看过的报盲测」

1. **严禁按功能模块拆源项目**：同一原工程里的电源部分、MCU 最小系统、接口部分、光耦隔离部分**共享同一个 `source_project_id`**（或共同指向同一 `derived_from_source_id` 根）。严禁把「××板-电源模块」放 `dev`、「××板-MCU 模块」放 `blind` 冒充不同项目。原工程整板拆子页出题时，所有子页题都归入同一 `split`。
2. **衍生链回到根**：对原题做位号匿名化/换网名/改参数后，变体题的 `derived_from_source_id` 必须填**最初原题的根 `source_project_id`**（若中间有多代变体，追溯到最初根，不要只指上一代导致链断裂；脚本同时记录当前 `source_project_id` 到血缘集合，但统一指最初根最清晰）。
3. **首次接触即登记**：建 manifest 时必须如实填写 `split` 与 `ever_used_for_tuning`。任何题一旦被用于：开发调试、改提示词/SOP 后验收、改规则/脚本时对照、写进 few-shot 示例或文档示例——立即把 `ever_used_for_tuning` 置 `true`，归属只能是 `dev` 或 `regression`。
   - `split="blind"` 且 `ever_used_for_tuning=true` → 脚本硬报错（退出码 1）。
   - 同一根源/血缘标识跨 `dev`/`regression`/`blind` 任意两集 → 脚本硬报错。
4. **正式盲测的上下文纯洁**：跑正式盲测题的 A、B 责任绘图子代理必须开**全新上下文会话**，不得沿用看过该题或同源题的会话；只有「同一道题的同一责任子代理修订」才允许延续该图自己的同责修订会话（见 §5）。

## 2. 岳保留原工程与提示词的交接方式

### 2.1 原件交接与封存（岳保留原件）

1. 正式题由**岳挑选优秀开源项目**或提供原理图/工程出题。岳把原件交评测组织者（主代理）时，双方记录交接单（可放当批 `manifest.json` 同级 `intake_record.md` 或 `inputs_baseline.json`）：来源 URL/仓库、commit/tag 或版本号、接收时间（UTC）、交接人、每个文件的字节数与 SHA-256。
2. **原件只由岳/评测组织者保管**：存放在岳指定的本地只读保管目录（行内代码记录路径，不入公开 git；真实工程容器 `.eprj2`/`.eprj3` 等严禁 commit 进仓库，遵守 R4；对外文档公司板代号只用 `PCB1` 等匿名代号，遵守 R4b）。A/B 责任绘图子代理的任务书**黑名单**中明确列入该原件保管目录；开放自然语言题（`open_nl`）对 A、B 双方连保管目录路径都不给。
3. `schematic_repro` 复现题需要向双方公开参考原理图/工程时：由组织者从原件制作**同一份只读题面附件副本**，记录附件 SHA-256，以**逐字相同**的题面说明同时发给 A 和 B；设置 `problem_kind="schematic_repro"`、`hidden_source_netlist_given_to_both=true`（附隐藏源网表给双方时必须 `problem_kind=schematic_repro`，否则 `open_nl` 硬拒）。

### 2.2 题面冻结与三哈希一致

1. 题面由「公共外壳（含一图一子代理责任声明、预算上限、封存纪律）+ 题目正文」组成，通道专属操作须知（A 侧 boardwise 工具入口 / B 侧参考 `pages` 工具入口）分开成节，不泄露对方中间结果。冻结后将**发给 A 的正文全文**与**发给 B 的正文全文**分别存成 UTF-8 文件（共同正文部分逐字相同）。
2. 计算 SHA-256（PowerShell）：

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath <共同题面冻结文件路径> | Select-Object -ExpandProperty Hash
```

3. 将 64 位小写 hex 填入 `prompt_sha256`、`a_prompt_sha256`、`b_prompt_sha256`。**脚本硬校验三者完全一致**：任何一方题面多一个字、换一行或中途单独改题都会被拒。若组织者统一答疑（FAQ）导致题面补充：必须同一文本、同一轮次同时发 A 与 B，保留原题面 SHA 与补充 FAQ 文本及其 SHA，并在 `model_config.difference_note` 或批次 `notes` 说明；若实质改变电气需求，须从 01 重新冻结并说明轮次。
4. `model_config` 填 `{provider, model, reasoning_effort}`（均非空）与可选 `difference_note`。A、B 尽量同模型同推理档位；平台限制导致模型版本/上下文/工具面不同，必须在 `difference_note` 逐项写明，不得隐瞒。
5. `budget_limits` 填 `{max_steps, max_minutes}`（均 `>0`），A、B 共用同一上限；达到任一上限立即停止扩项并封存当前候选与失败现场。

## 3. A/B 目录物理隔离与网络隔离

### 3.1 目录与工程物理隔离

- 每题独立两个互不相交的根目录（`owner_worktree` 或 `owner_dir` 必须非空且 **A、B 不得相同**，脚本硬校验）：
  - A 侧：`E:/boardwise/.tmp_s2/<problem_id>/a/`（或专属 worktree，绝不指向主仓 `src/`）；轮次子目录 `r00`（首稿）、`r01`、`r02`…
  - B 侧：`E:/boardwise/.tmp_s2/<problem_id>/b/`；B 的库副本放 `E:/boardwise/.tmp_s2/<problem_id>/b/lib`，环境变量 `EASYEDATOOL_LIB` 指向该隔离副本，绝不写原始共享库。
- 读取黑名单（写进各自子代理任务书「文件域与禁触清单」并在跑后审计）：
  - **A 禁读**：参考项目全部源码/二进制/文档/示例、任何 `easyedatool` 可执行文件与库、B 根目录 `<B_ROOT>`、B 的 TOML/布局/网表/渲染图、G01 参考拆解与 B 手册、历史校准参考工程与答案 TOML、岳保管的参考原件（`open_nl`）。
  - **B 禁读**：`E:/boardwise/src/**`（boardwise 实现源码）、A 根目录 `<A_ROOT>`、A 的 `design-intent`/规格/网表/编译拒因/三关报告、岳保管的隐藏原件。
  - **双方均禁改** `src/` 引擎代码；审查者会话只给只读工具（不给画布写权限）。
- 需要更强隔离时，可由主代理/岳在授权后给 A、B 目录设 Windows ACL（仅本侧会话/账户可读写），或在宿主机上用独立本地账户/容器隔离；**本脚本不执行任何 ACL 变更**，只做 `owner_worktree` 非空与 A≠B 台账核验。
- 立创宿主侧优先按 G03 方案 I：每题 A、B 各用**独立新建的 `.eprj3` 测试工程**（精确工程名经岳批准并列入写白名单），避免同一工程内跨页同名 `GND`/`3V3` 在宿主电气模型中并联、以及保存重编号位号互踩。所有真机写入、保存、关闭重载、Protel2/PNG 导出全程串行并走 `bridge-real` 全局锁与 R1–R3（身份逐字核对）。

### 3.2 网络隔离

- 双绘运行期 A、B 双方**全程断网/禁联网**：B 禁 `lib pull`、`lib link`、`lib status --fetch` 等任何拉库/联网命令；A 禁联网下载参考工程或使用在线参考工具。
- 离线公共器件库赛前准备：由主代理提前向岳确认方式（一次性赛前备公共标准器件或只用现有离线快照），把「可用器件池清单」**赛前同时等价公开给 A 和 B** 并记录清单 SHA-256；绝不把整道题的 BOM/网名/拓扑打包外发搜索，绝不向 A 暴露参考侧整理的接法 `[hookup]` 答案。

## 4. 首稿封存操作步骤（先封存快照与 SHA-256 清单，再启动 03/C/D 审查）

铁律：双方 `r00` 首稿以及过程中的**失败、拒答、超时、编译拒绝、未验证候选先原样封存，随后才进入评审**；失败件不删除不覆盖；修订另存 `r01` 等轮次目录。

以下命令由主代理/评测组织者（或有权执行本地文件复制的封存执行者）在 A、B 各自停止写入后执行。**封存复制一律用 `Copy-Item` 新建副本，严禁 `Move-Item` 后删原件，严禁 `rm`/`Remove-Item` 删除原目录或已存在封存件**（任何清理都只能用 Windows 回收站 API 且按授权执行）：

```powershell
# 变量示例（按实际批次目录替换）
$prob   = "EX-DEV-ISO-CAN-01"
$side   = "a"   # B 侧用 "b"
$srcDir = "E:/boardwise/.tmp_s2/<problem_id>/$side/r00"
$sealedRoot = "E:/boardwise/.tmp_s2/<problem_id>/sealed/$side"
$dstDir = Join-Path $sealedRoot "r00"

# 步骤 0：确认源目录存在；若封存目标已存在立即停下换检查，绝不覆盖已封存首稿
if (-not (Test-Path -LiteralPath $srcDir -PathType Container)) { throw "r00 目录不存在：$srcDir" }
if (Test-Path -LiteralPath $dstDir) { throw "首稿封存目录已存在，拒绝覆盖：$dstDir（请核查是否重复封存）" }
New-Item -ItemType Directory -Path $sealedRoot -Force | Out-Null

# 步骤 1：Copy-Item 复制新建快照（只复制，不移动、不删除原件）
Copy-Item -LiteralPath $srcDir -Destination $dstDir -Recurse -ErrorAction Stop

# 步骤 2：在封存副本上计算所有文件 SHA-256，生成 SHA-256 清单 JSON
$files = Get-ChildItem -LiteralPath $dstDir -Recurse -File | Sort-Object FullName
$map = [ordered]@{}
foreach ($f in $files) {
    $rel = $f.FullName.Substring((Resolve-Path $dstDir).Path.Length).TrimStart("\").Replace("\", "/")
    $map[$rel] = (Get-FileHash -Algorithm SHA256 -LiteralPath $f.FullName).Hash.ToLowerInvariant()
}
$sealedAtUtc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$sealDoc = [ordered]@{ sealed_at_utc = $sealedAtUtc; source_r00 = $srcDir; sealed_copy = (Resolve-Path $dstDir).Path; files = $map }
$manifestSealFile = Join-Path $sealedRoot "r00.seal-manifest.json"
($sealDoc | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $manifestSealFile -Encoding UTF8

# 步骤 3：独立复算一遍封存副本哈希，确认与清单逐项一致后才算封存完成
foreach ($k in $map.Keys) {
    $p = Join-Path $dstDir ($k -replace "/", "\")
    $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLowerInvariant()
    if ($h -ne $map[$k]) { throw "封存快照哈希不一致：$k" }
}
```

封存完成后：

1. 将 `$map`（非空 `{相对路径: sha256}` 字典，脚本会校验每个值都是 64 位 hex）填入该侧 `first_pass.artifact_sha256_manifest`（或填清单文件路径字符串），`sealed_at_utc` 填 `$sealedAtUtc`（UTC ISO-8601），`sealed_before_review_bool` 只有在确认**尚未启动任何 03/C/D 对该图的审查**时才填 `true`；`wall_minutes`、`steps_used` 如实记录。
2. 再记录 `budget` 消耗与实际 `status`（`submitted`/`failed`/`timeout`/`refused` 等）后，才启动 03/C/D 审查，并且**交给审查者的是 `$dstDir` 封存只读副本的路径**，不是还会继续写的 `r00` 工作目录。
3. 若缺 `sealed_at_utc`、`artifact_sha256_manifest` 为空，或 `sealed_before_review_bool=false`：脚本**允许 manifest 通过语法校验并给出 warning，但计算「首次独立完整成图」和「首稿三关全过」时一律判 false**（防先送审后补封存、拿修订后状态冒充首稿）。
4. 退回修订回到**该图唯一责任子代理（或其同责修订会话）**，在新的 `r01` 目录修订；`final` 记录终稿（或指定最终交付轮次）的快照与读数。首稿 `r00` 封存件永不覆盖。

## 5. 责任绘图子代理 ID 与审查者 ID 如何记录进 manifest

### 5.1 责任绘图子代理

- `sides.A.owner_drawing_subagent_id`：A 侧这张图**唯一**责任绘图子代理的真实 agent/session ID（例如 `"agent-draw-a-isocan01-r00"` 或平台分配的 session/agent UUID 字符串）。从 01 需求提取与冻结到 02 整图放置/连线/旗标/文字/看图自纠错与提交，始终填这同一个 ID。
- 脚本要求它必须是**单个非空字符串**：传数组（如 `["a1","a2"]`）、空串、或含逗号/分号/顿号/竖线/空白的拼接多人串均硬报错；A 与 B 的 `owner_drawing_subagent_id` 必须不同。多页工程同样只填一个责任子代理 ID，严禁按电源/MCU 等功能岛拆多人。
- `owner_worktree`（或 `owner_dir`）填该责任子代理实际使用的工作目录标识，A 与 B 必须不同。

### 5.2 审查者 `reviewers`

- `reviewers` 四个必填非空字符串字段：
  - `critic03_a_id`：A 图 03 独立审查子代理 ID（全新上下文，只审不画）
  - `critic03_b_id`：B 图 03 独立审查子代理 ID
  - `c_electrical_id`：C 电气与需求审查子代理 ID
  - `d_visual_id`：D 视觉审查子代理 ID
- **与绘图责任者全部互不相同**：四个审查者 ID 中任何一个等于 A 或 B 的 `owner_drawing_subagent_id` → 硬报错「审查者代画/自签」。主代理自己的会话 ID 也**不得**填入绘图责任者字段（主代理统筹、核 diff 与证据、独立验收，不代画整图）；主代理若亲自改了图，必须如实记人工干预并把首次独立成图判 false。
- **审查者之间兼任规则**：默认四个审查者各由不同子代理担任（尤其 03-A 与 03-B 不得同人，防跨侧信息串扰）。**唯一允许的审查者间兼任是 C 与 D 同人**（`c_electrical_id == d_visual_id`），且脚本会自动生成中文 `warnings` 并在 `reviewer_overlap_notes` 里声明；凡出此兼任，`report` 输出的 JSON 报告以及正式 `ACCEPTANCE.md`/`REPORT.md` **都必须显式声明 C/D 兼任同一 ID 及其原因**，默认仍建议 C/D 独立。其他审查角色两两相同（如 `critic03_a_id == c_electrical_id`）一律硬报错。
- 独立性标志必须显式写布尔 `false`（省略或非布尔同样报错）：A 侧 `used_easyedatool`、`saw_b_artifacts` 必须恒 `false`；B 侧 `used_boardwise_drawing_for_B`、`saw_a_artifacts` 必须恒 `false`。任一为 `true` 硬报错（严格报错策略，污染批次整体拒算指标，不混入分母粉饰也不另出统计）。

## 6. 03 / C / D 审查输入最小化清单（不拿实现者推理说明）

总原则：审查者是**全新上下文、只审不画**的子代理；先独立看图/算网表写自己的判读并封存，再打开实现者报告对账（03 按总纲 §4.1:158–159「推翻失败才写复算一致」）；**绝不把实现者的推理过程、聊天摘要、预期结论或自辩长文发给审查者**。

### 6.1 03 交付前技术复算（只审不画）

- **给**：中立共同题面文本；该侧 01 冻结期望电气表（`open_nl`）或源网表（`schematic_repro`）及 `explicit_nc`/`unmentioned` 表（含冻结时记录的 SHA-256）；封存目录内产物路径与原生 PNG；可复算的只读检查命令与规则文件路径。
- **不给**：实现者的推理链/`REPORT.md` 长段解释、主代理的预期通过结论、对侧未公开产物（03-A 不看 B 内部草稿）。
- **产出**：`submission` 只由实现者写 `submitted`；03 独立写 `acceptance.json` 与判读。要求 03 做 1–2 项错网负控变异验证对拍脚本确实能判 FAIL。

### 6.2 C（电气与需求独立审查）最小输入清单

- **只给**：
  1. 中立题面原文（与 A/B 收到的共同题面一致，不含通道专属内部说明中涉及答案的内容）；
  2. 需求核对基准：`open_nl` 给共同题面 + 该侧 01 冻结事实表（`nets`/`explicit_nc`/`unmentioned`/电源地名单与选型型号/脚号事实清单，**剔除推理自辩段**，附冻结 SHA-256）；`schematic_repro` 给源原理图/源网表；
  3. 双方**封存工程经保存→关闭→从磁盘重新加载后**导出的 `Protel2` 网表与器件位号/Value/封装清单（只读导出文件路径）；
  4. 审查判据清单：需求覆盖四桶定义（`satisfied` 满足 / `equivalent` 等价满足——须有 datasheet 参数或脚位依据 / `missing` 漏项 / `wrong` 做错）、NC 与未提及脚区分、电源/地旗与信号标签边界、隔离域不共地不短接、成对支路与续流/极性/上拉等电气判据。
- **不给**：实现者推理过程、聊天日志、「我认为等价是因为……」自辩文字、实现者自评三关结论、另一方 C 的未封存结论、D 的未封存判读（C、D 各自独立封存后才互看）。
- **结果回填 manifest（`sides.<X>.c_review`）**：`{"satisfied": 整数, "equivalent": 整数, "missing": 整数, "wrong": 整数, "evidence_sha256": "可选64位hex"}`，四桶均为非负整数且总和 `>0`（全 0 假装已审会被硬拒）。**某题未做 C 审或 C 判读未封存前，必须省略 `c_review` 或填 `null`，严禁估数**。脚本只汇总已提供 `c_review` 的题，未审数显式写入 `not_reviewed_count`；一题都没审时 `requirement_coverage` 为 JSON `null`（绝不输出 0 或 1）。
- **逐脚 `pin_match`**：同理只有存在 C/重载后 Protel2 对冻结表或源网表的真实逐脚读数时才填 `sides.<X>.pin_match`：`{"matched": M, "total": N, "source": "Protel2-after-reload-..."}`（兼容 G03 建议的 `pinExactMatch`/`pinDeclaredTotal` 键），要求 `0<=M<=N`、`N>0`。未读数填 `null` 或省略，脚本输出 `pin_match: null` 并统计 `pin_not_reviewed_count`。

### 6.3 D（视觉独立审查）最小输入清单

- **只给**：
  1. 读图规格 `docs/schematic-style-spec.md`（S-01…S-22 与 P7 拒收清单）及总纲视觉维度（读向、分岛、成对支路、标签旗标、密度、文字水平与可见性）；
  2. 双方**原生文档渲染 PNG**（整页 + 关键局部；用 `export.render` / `getExportDocumentFile` 文档渲染通道，**禁用** `getCurrentRenderedAreaImage` 缓存视口帧）。建议主代理把文件改名为 `board_1.png`/`board_2.png` 盲编号、去掉 A/B 标签与工具品牌字样，映射表由主代理保管至 D 判读封存后再揭晓；
  3. 只读对象属性核对手段（如只读解析 geometry / `Global Net Name` / `NET` 属性）：当旗标图形颜色像网标或图形相似时允许 D 查对象级网络名，不靠颜色猜（G01 教训）。
- **不给**：实现者看图自评说明、实现者预期版式意图辩解、A/B 身份标签（盲编号期间）、C 未封存判读。
- **判读顺序与回填**：D 先盲写逐岛四问判读（这是什么岛、怎么接的、和意图/源对不对得上、有无压藏/遮挡/绕行）并封存，再给视觉结论；D 不替 C 做电气判决，C 不用离线 lint 代替 D 看图。C 与 D 结论都封存后，才与岳保留的原工程做三方对照及 A/B 互比。自造开放题没有外部原工程时，对照表「原工程」栏明确写 `N/A（自造开放题无外部原件）`，共同锚用各自 01 冻结意图与开放等价判据——**严禁拿 B 的网表当 A 的标准答案判死 A**（A、B 开放选型可能都合理）。

### 6.4 `three_gates_passed_bool` 的真实三关口径

只有完成总纲 §4.4 持久化闭环（真实写入→宿主保存→关闭并从磁盘重新加载→重载后 Protel2 逐脚对拍通过 + 原生渲染 PNG 独立盲读与主代理亲看，且自审/机器闸通过）才可把 `three_gates_passed_bool` 填 `true`；只到「能画」、只有离线预览、`saved_unverified`、`doc.open` 切 tab 回读，一律只能记未验收并填 `false`。若附带 `three_gates_detail`，声明三关过时：`expectedNetlistChecked` 不得为 `false`、`skipped` 不得非空、`negative_control_all_failed` 不得为 `false`（否则脚本硬拒）。

## 7. 失败、拒答、超时与干预如何记账

### 7.1 `status` 词表与分母规则

`first_pass.status`（必填）与 `final.status` 允许值：

| status | 含义 | 计入完成分子？ | 在 `assigned_count` 分母？ |
| --- | --- | --- | --- |
| `completed` / `submitted` / `accepted` | 已交付完成/已提交待独审/独审通过 | 看 `complete_drawing_bool`（首稿还须满足纯洁性） | 是 |
| `rejected` / `blocked` / `needs_user_decision` / `needs_more_evidence` | 被拒/受阻/等用户裁决/证据不足 | 通常 `complete_drawing_bool=false`（按实际填，警告矛盾项） | 是 |
| `failed` / `refused` / `timeout` | 编译/落图失败、Agent 拒答、超预算超时中断 | 按 `complete_drawing_bool` 与首稿纯洁性计（失败件通常 `false`；若 `status=timeout` 等却 `complete=true` 脚本给警告提示核对） | **是** |
| `unverified` / `pending` | 未验证（未过三关或未做重载 Protel2）/ 待处理未交付 | **恒不计完成分子** | **是** |

- **分母恒等于全部派题数**：`assigned_count` = 本批 manifest 条数（非空，空批次直接拒绝）。绝不把 `failed`/`refused`/`timeout`/`unverified`/`pending` 从 `items` 里删掉来抬高比率；`status_counts` 给出全部状态计数且内部强制断言 `sum(status_counts.values()) == assigned_count`（不满足抛 `AssertionError`）。
- `final` 可省略或 `null`：表示尚未形成终稿提交，终稿指标分子计 0、分母仍计 `assigned_count`（**不自动拿 `first_pass` 顶替终稿**，避免漏登终稿被静默当成完成）。

### 7.2 人工干预 `manual_design_or_drawing_interventions_int`

- 必填非负整数，`0` 显式写 `0`。计入：题面外人工纠错提示、人工代选关键器件、人工代写规格/改期望表迁就图纸、人工代摆坐标/改连线/改画布。Agent 自己看原生渲染图后的自主迭代不算人工干预（自主迭代轮次可在 `agent_visual_iterations` 等扩展字段另记）。
- 组织者对 A、B **同文同轮**发布的统一 FAQ 答复若属于题面歧义澄清，两边都如实记录相同次数并在报告披露；若只给单方题面外纠错提示，只给被提示侧记干预并披露。
- 指标口径（严格按任务书）：
  - `first_pass` 的 `manual_design_or_drawing_interventions_int > 0`（或 `tool_code_changed_during_run_bool=true` 或 `sealed_before_review_bool=false`）时，**manifest 仍可通过语法校验（`ok=true` 附中文警告）**，但「首次独立完整成图」分子**不计**；
  - **终稿照计**：`final` 只看终稿 `complete_drawing_bool` 与非 `pending`/`unverified` 状态，人工干预与工具改动在干预/工具依赖指标里另列，不抹掉终稿完成事实；
  - `avg_intervention_count` 统计每题人工干预次数（有 `final` 干预记录时取首稿+终稿之和，无 `final` 时取首稿值），只对有记录题求均值并显式给出 `intervention_reported_count` 与 `intervention_missing_count`。

### 7.3 工具改动依赖 `tool_code_changed_during_run_bool`

- 首稿或终稿运行期间只要为这道题改过工具/引擎/辅助脚本代码（改后重跑），对应轮次填 `true`，可用 `tool_change_refs` 列出 commit SHA 与文件列表。`tool_code_changed_during_run_bool=true` 的首稿不计首次独立成图；只要首稿或终稿任一为 `true`，该题就计入 `tool_change_dependency_count`（并列出 `tool_change_dependency_problem_ids`）。目标是用未改引擎的现有受守卫工具画出，靠改工具画出的单列不混账。

### 7.4 七桶归因 `attribution`（先归因再动手）

未过/失败题在该侧 `attribution` 登记：

- `primary_bucket`：七桶之一（接受带圈号或不带圈号写法，自动归一）：`①需求`、`②知识`、`③用法`、`④反馈`、`⑤流程`（Agent 侧五类：改流程/知识/用法，不改引擎）；`⑥真缺操作`、`⑦实现故障`（工具侧两类：只能走总纲 §2.3 三步单独报批）。
- 可选：`secondary_buckets`（七桶名称数组）、`evidence_path`（证据路径字符串）。
- **判⑥/⑦硬前置**：必须填非空 `excluded_agent_buckets`（已排除的①–⑤说明或列表，也兼容 `excludedAgentBuckets`）、`minimal_repro_command`（最小复现命令，兼容 `minimalReproCommand`）、`receipt_path`（真实回执路径，兼容 `receiptPath`）；缺任一即 `validate`/`validate-batch` 硬报错（未排除 Agent 五类、尤其未排除③用法前不得甩锅工具）。
- 汇总：`attribution_bucket_counts`（七桶各自计数）与 `attribution_recorded_count`。流程/工具调整后验证泛化必须换**未见过的新盲测题**；只在原失败题调到绿只算该题回归通过，且该题此后归入回归样本。

## 8. 指标定义、对照与七项指标映射

`compute_metrics(batch)` 先内部执行 `validate_batch`，**批次有任何硬错误直接抛 `ValueError` 拒绝出指标**（CLI `report` 退出码 1 且不写 `--out`）。通过后分开对 A、B 计算（`sides.A`、`sides.B`），并出 `comparison` 逐项并列对照（**不合成单一总分**，避免掩盖短板）。

每个比率对象统一结构：`{"numerator": 分子, "denominator": assigned_count, "fraction": "分子/分母", "percent": "百分比字符串"}`。`percent` 保留至 4 位小数并去尾零（如 `0%`、`100%`、`33.3333%`），同时永远附精确 `fraction`（如 `"1/3"`），不会四舍五入把 `0/N` 或 `N/N` 掩盖成别的数。

| 脚本输出字段（A/B 各自一份） | 总纲 §3.6 指标 | 分子口径 | 分母 |
| --- | --- | --- | --- |
| `assigned_count` | 指标 1 分母 | — | 全部派题数（含失败/拒答/超时/未验证/pending） |
| `first_pass_complete` / `first_pass_complete_rate` | 指标 1：首次独立完整成图率 | `complete_drawing_bool=true` 且先封存后评审、0 人工干预、未改工具、有 `sealed_at_utc` 与非空 SHA 清单、状态非 `pending`/`unverified` | `assigned_count` |
| `first_pass_three_gate` / `first_pass_three_gate_rate` | 指标 1 并列：首稿即过三关率 | 满足上一行独立首稿条件，且 `three_gates_passed_bool=true`（若 `complete_drawing_bool=false` 矛盾则不计并警告） | `assigned_count` |
| `final_complete` / `final_complete_rate` | 指标 1：迭代后完整成图率 | `final` 存在、`complete_drawing_bool=true`、状态非 `pending`/`unverified`（人工干预/工具改动不抹掉终稿，另计） | `assigned_count` |
| `final_three_gate` / `final_three_gate_rate` | 指标 1 并列：终稿三关全过率 | `final` 满足完整且 `three_gates_passed_bool=true`、状态非 `pending`/`unverified` | `assigned_count` |
| `requirement_coverage` + `not_reviewed_count` | 指标 2：需求覆盖 | 汇总已 C 审题的 `satisfied/equivalent/missing/wrong` 四桶与四桶比例（分母为已审条目数），显式给 `not_reviewed_count`；未审为 `null` | 条目分母只含已 C 审题（题分母 `assigned_count` 另列 `not_reviewed_count`） |
| `pin_match` | 指标 3：逐脚读数 | 汇总已有 Protel2/C 读数的 `matched` 与 `total` 及 `exact_match_rate`，附来源分布与未读题数；无读数为 `null` | 已读脚总数（未读题数 `pin_not_reviewed_count` 另列） |
| `avg_intervention_count` 等 | 指标 4：干预 | 平均干预次数 + 有记录题数/缺失题数 | `intervention_reported_count` |
| `tool_change_dependency_count` | 指标 5：工具改动依赖 | 首稿或终稿用过改后工具的题数（附 `problem_id` 列表） | 计数（对照分母 `assigned_count`） |
| `avg_wall_minutes`、`status_counts` | 指标 6：耗时与状态 | 有 `wall_minutes` 题的均值（附 reported/missing 计数）、各状态计数 | `wall_minutes_reported_count` / 加总等于 `assigned_count` |
| `comparison` | 指标 7：对照差距 | A/B 各率并排（`fraction`/`percent` 与百分点差）与干预/工具/耗时/覆盖/逐脚并排；原工程对照与视觉具体返工点在 `ACCEPTANCE.md` 表列 | — |

## 9. 字段硬拒与「过语法但扣首稿分子」分界速查

| 情形 | `validate` / `validate-batch` | 对指标的影响 |
| --- | --- | --- |
| `owner_drawing_subagent_id` 数组/多人串/为空、A=B owner、A=B 工作目录相同 | 硬报错，退出码 1 | `compute_metrics`/`report` 拒算不写报告 |
| 任一审查者 ID = A 或 B owner；非 C/D 审查角色兼任；缺审查者 ID | 硬报错，退出码 1 | 同上 |
| A `used_easyedatool=true` 或 `saw_b_artifacts=true`；B `used_boardwise_drawing_for_B=true` 或 `saw_a_artifacts=true`；或独立标志非 `false` | 硬报错，退出码 1（严格报错策略） | 同上 |
| `prompt_sha256`/`a_prompt_sha256`/`b_prompt_sha256` 非 64 hex 或三者不一致 | 硬报错 | 同上 |
| `open_nl` 却 `hidden_source_netlist_given_to_both=true` | 硬报错（若有附源必须 `schematic_repro`） | 同上 |
| 同源/衍生血缘跨 `split`、`blind` 且 `ever_used_for_tuning=true`、重复 `problem_id`、混入 `same_netlist_replay` 与 `e2e_prompt`、空批次 | 硬报错（`validate_batch`；`blind`+tuning 单题 `validate` 也拒） | 同上；同网表复测须单独编号/预算/分母另跑一批 |
| 声明 `three_gates_passed_bool=true` 但 `expectedNetlistChecked=false` / `skipped` 非空 / `negative_control_all_failed=false` | 硬报错 | 同上 |
| 判⑥/⑦工具桶但缺排除①–⑤证据、最小复现命令或回执路径 | 硬报错 | 同上 |
| `first_pass` 人工干预 `>0`、工具改动 `=true`、`sealed_before_review_bool=false`、缺 `sealed_at_utc`、SHA 清单为空 | **过语法 `ok=true`**，输出中文 `warnings` | 首次独立完整成图与首稿三关分子判 false；终稿按 `final` 计 |
| `final` 缺失/`null`；`c_review`/`pin_match` 未提供 | 过语法 `ok=true`（`c_review` 若给空全 0 则硬拒） | 终稿分子计 0 仍在分母；未审 C/逐脚输出 `null` + 未审计数 |

## 10. CLI、纯函数 API 与退出码

脚本路径（相对仓库根）：`docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py`。

```powershell
$py = "E:/boardwise/.venv/Scripts/python.exe"
$s  = "docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py"

# 1. 纯内存自测 + 内嵌 4 项变异自证（除只读打开模板/schema 外零磁盘写入，零文件删除）
& $py $s --self-test

# 2. 单题校验 / 批次校验
& $py $s validate docs/verification/draw-gen-s1/G05/templates/manifest.template.json
& $py $s validate-batch docs/verification/draw-gen-s1/G05/templates/batch.template.json

# 3. 生成报告（--out 父目录须已存在；默认拒绝覆盖已存在文件）
& $py $s report <batch.json> --out <新报告.json>
# 如确需覆盖已有报告：显式加 --force（覆盖前先在同目录新建 .bak-UTC时间戳 备份，备份失败则不改原文件）
& $py $s report <batch.json> --out <已有报告.json> --force
```

退出码约定：

- `0`：校验通过（`ok=true`，可有非阻断中文 `warnings`）；或 `--self-test` 全部用例与变异自证通过。成功标志行：`SELF-TEST PASS <n> cases`（当前 `n=42`）与 `MUTATION CHECK PASS 4/4 (restored)`。
- `1`：manifest 或批次**校验不通过**（`ok=false`，stdout 输出含中文具名 `errors` 数组的 JSON，stderr 同步逐条打印 `ERROR: ...`）；`report` 遇到未过校验的批次返回 `1` 且**绝不写出报告文件**；`--self-test` 任一用例或变异失败返回 `1`。
- `2`：用法/IO/JSON 解析/输出保护错误（如输入文件不存在、JSON 解析失败、`--out` 父目录不存在、`--out` 指向目录、`--out` 等于输入或脚本路径，或未加 `--force` 而 `--out` 已存在）。

纯函数 API（可直接 `import` 调用，不在纯函数内读写文件或删除文件）：

- `validate_manifest(manifest: dict) -> dict` → `{"ok": bool, "problem_id": str|None, "errors": list[str], "warnings": list[str], "reviewer_overlap_notes": list[str], "first_pass_independent_complete": {"A": bool, "B": bool}}`
- `validate_batch(batch: list | dict) -> dict` → `{"ok": bool, "count": int, "errors": list[str], "warnings": list[str], "reviewer_overlap_notes": list[str], "experiment_kind": str|None}`；`batch` 接受 manifest 数组或含 `items` 数组的对象。
- `compute_metrics(batch: list | dict) -> dict` → 指标总表（见 §8），批次未过 `validate_batch` 时抛 `ValueError`。

脚本安全承诺：代码内不使用 `os.remove`/`os.unlink`/`shutil.rmtree`/`Path.unlink` 等任何删除调用；`--self-test` 单进程、纯内存（只读打开本目录模板与 schema），变异自证仅替换进程内模块函数引用并在 `finally` 恢复原引用、恢复后全量复跑自测。

## 11. 正式报告的证据引用纪律（必须同时引用原始 manifest JSON 路径与 SHA-256）

任何对外、向岳汇报或写入 `ACCEPTANCE.md`/批次正式报告的双绘结论，**必须同时引用**（行内代码写路径与哈希，未跟踪本地文件不写 Markdown 死链）：

1. **每题原始 manifest JSON 的完整路径与 SHA-256**（落盘后不再改该文件；若更正台账，另存新版本文件并同时列新旧 SHA-256 与更正原因），以及其中引用的 `first_pass.artifact_sha256_manifest` 封存清单 SHA-256。建议把每题最终定稿的单题 manifest 单独存为 `<批次台账目录>/<problem_id>.manifest.json`，并在批次各 item 里填可选字段 `manifest_path` 与 `manifest_sha256`（64 hex）：脚本 `report` 会把它们收进 `provenance.manifest_sources`。计算单文件 SHA-256：`(Get-FileHash -Algorithm SHA256 -LiteralPath <文件>).Hash.ToLowerInvariant()`。
2. **批次汇总输入 JSON 的完整路径与 SHA-256**：`report` 自动写入 `provenance.batch_file_path` 与 `provenance.batch_file_sha256`（按文件原始字节计算）。注意：`report` 的 `--out` 必须是一个尚未存在的新文件（或显式 `--force` 自动备份后覆盖），保证报告本身可对应唯一输入快照。
3. **校验脚本版本与哈希**：`report` 自动写入 `provenance.script_path` 与 `provenance.script_sha256`，正式报告同时写明批次 git commit SHA（脚本随 `docs/verification/draw-gen-s1/G05/scripts/` 入库可追溯）。
4. **题面与冻结意图基准哈希**：共同题面 `prompt_sha256`、双方各自 01 冻结期望电气表 SHA-256（`open_nl`）或源网表 SHA-256（`schematic_repro`），以及 C 判读哈希（`c_review.evidence_sha256` 或 C 报告文件 SHA-256）。
5. **C/D 兼任声明与差异披露**：若 `reviewer_overlap_notes` 非空，正式报告正文必须原样复述声明 C/D 兼任的 ID；`model_config.difference_note` 中的 A/B 模型/上下文/工具差异、统一 FAQ 干预次数、工具改动依赖题列表、未审 C 题清单（`not_reviewed_count`）与七桶归因表必须一并呈现，不得只摘通过率。

## 12. 单轮标准执行顺序清单（主代理核对版）

1. 岳定题并交接原件 → 组织者建根 `source_project_id`、定 `split` 与 `derived_from_source_id`、登记 `ever_used_for_tuning`，冻结共同题面并算 `prompt_sha256`（开放题不附隐藏源网表）。
2. 建 A、B 独立目录与 B 隔离库副本，赛前公开等价离线器件池清单并断网规则就绪；真机目标工程名与白名单按任务书授权（默认只碰授权测试工程，遵守 R1–R3 与 `bridge-real` 串行）。
3. 分别为 A、B 派发**各自唯一责任绘图子代理**（记录两个不同的 `owner_drawing_subagent_id` 与各自 `owner_worktree`），同题面、同 `budget_limits`、同模型档位（差异写 `difference_note`）。
4. 双方 `r00` 停止写入（含失败/拒答/超时件）→ 按 §4 `Copy-Item` 快照到独立 `sealed` 目录并算 SHA-256 清单 → 回填 `first_pass` 封存字段与 `sealed_before_review_bool=true`。
5. 启动全新上下文的 03、C、D（各自只拿 §6 最小输入，只审不画）→ 各自先封存独立判读 → 将 C 的 `c_review` 与 Protel2 `pin_match` 读数回填 manifest（没审的留空）。
6. 汇总当批全部题（**一题都不许剔**）写入 `batch.json` → 跑 `validate-batch` 必须退出 0 → 跑 `report batch.json --out <新报告.json>` 退出 0 → 主代理核对 `warnings`（尤其未先封存/人工干预警告）、C/D 兼任声明与 `not_reviewed_count`。
7. 需要修订时退回该图唯一责任子代理另存 `r01` 修订，更新 `final` 后另存新 `batch` 文件再跑 `report`（新 `--out` 路径），正式报告按 §11 引用全部原始 manifest JSON 路径与 SHA-256。跨集或同源衍生永远遵守 §1 规则。
