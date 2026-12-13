# P2：原生渲染审查证据的 test V4 只读实机验收

## ① 前因后果

P1 已把显式 `--channel render`、JSON capture、PNG artifact、报告引用和 artifacts 回读接通，
聚焦验收为 Python 442 passed、DSH 94 passed，四项主代理变异均先红后恢复；但尚未连接 EDA。
岳于 2026-12-12 明确要求继续完成 P1/P2，因此授权本批在逐字点名的 `test V4` 当前原理图页
做只读实机闭环。不得把 P1 假 runner、历史 P16 或其他页的读数替代本批。

当前桌面 profile 的 `boardwise-dsh 0.6.6` 虽 active，但该发布基线没有官方 LCEDA 工具，本
Session 的工具表也没有这些入口。真实 DSH 调用若需要重打包、安装、移除或重载 profile，
必须另获明确授权；不得拿 CLI 实机或 Vitest 冒充真实 DSH 已验。

## ② 当前树状态与精确身份

- 主仓 `main` HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交；P1 的审查改动
  与绘制线改动并存，本批不改任何生产源码。
- 官方 CLI=`D:\lceda-pro\lceda-pro.exe`，package=`4.1.123.e61f456f`，宿主=`4.1.123`。
  `status.json` 的 `runtimeVerified=true`，唯一在线 session 为
  `e93dfea4-0819-4362-9086-f74a82a3345b`，标题逐字是
  `test V4 | 嘉立创EDA(专业版) - V4.1.123`。
- 当前焦点经只读 identity discovery 和精确 preflight 双重确认：
  project=`1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`，
  page=`77e062b7f4aa9113`，pageType=`schematic`。精确 preflight 退出 0。
- 报告来源是既有独立副本 `.tmp_lceda_review/dsh-merge/`，项目 UUID 与上述项目一致，含
  另一页 `a022b5e42f06f80d` 的既有 get-fresh DRC。源 report SHA-256 为
  `AA4E1976D40FC388A0D2B54CF3C837D95C8E63CB2C60B1ED051C71502555CFE5`。
- 本批唯一报告工作目录是 `.tmp_lceda_review_render/p2-live/review/`，复制后 report SHA
  与来源逐字节相同。原报告、历史证据及其他报告目录均禁写。

## ③ 文件域与禁触清单

只允许写：

- `.tmp_lceda_review_render/p2-live/` 下的 preflight、回执、独立渲染和报告工作副本；
- `evidence/lceda-cli-review-render/` 的脱敏验收记录与摘要；
- 本任务书，以及主代理收尾时的 `tasks/lceda_cli_acceptance.md`、
  `tasks/lceda_cli_review_render.md`、`tasks/review-line.md`、`docs/handoff.md`、
  `PROGRESS.md`/`TASKMAP.md` 本批段落。

禁触：所有生产源码和测试、绘制线文件、fixtures、原始 `.tmp_lceda_review/dsh-merge/`、
其他报告与证据目录、依赖/lockfile、插件 profile、其他 worktree。发现生产缺陷立即停止，
另开修复批，不在实机批顺手改代码。

## ④ 操作合同与验收

1. 使用正常完整性的 `C:\Python314\python.exe` 加 `PYTHONPATH=E:\boardwise\src`，不使用仓库内
   Low-label exe。只运行官方 CLI 的只读命令，不启动 daemon、不自动 open/focus/save、不跑 JS。
2. 渲染合并命令固定为：
   `review-official-evidence --kind schematic --channel render --cli D:\lceda-pro
   --session e93dfea4-0819-4362-9086-f74a82a3345b
   --project 1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b
   --page 77e062b7f4aa9113 --out .tmp_lceda_review_render/p2-live/review
   --json .tmp_lceda_review_render/p2-live/render-receipt.json`。
   命令自身必须完成采前/采后身份绑定；任何漂移都停止，不自行换页或换报告。
3. 期望 exit 0 只表示完整采集与合并。回执必须 `channel=render`、`complete=true`、
   `verifiedAgainstReport=true`，同时有 JSON `captureFile` 和 PNG `artifactFile`，不得包含
   图片正文、Base64、原 ZIP、页表或宿主正文。
4. 合并前后比较整个 report：除 `officialCli` 外所有顶层字段逐值相等；既有
   `a022b5e42f06f80d` 的 get-fresh DRC 保留，新页 render 分行；render 不进入 DRC `byMode`，
   `notAttempted` 只按真实尝试变化。`conclusion`、findings、分诊和人工摘要不变。
5. `review-read --section officialCli` 与 `--section artifacts` 必须可读；JSON capture 和 PNG
   artifact 均 `exists/bytesMatch/sha256Matches=true`。另用独立 `lceda render schematic` 对同一
   精确目标取图，记录大小/哈希；若字节不同，必须用结构、页身份和视觉证据解释，不得强行相等。
6. 主代理亲看 PNG：必须非空、像当前原理图页而非相邻页，并记录可见布局和明显异常。
   这只是该图片的视觉核对，不是整板视觉通过，更不是投板结论。图片空白、错页或无法解释时，
   本批判失败并保留证据，不改判报告 clean。
7. 原始源报告哈希保持 `AA4E1976…CFE5`。不 finalize、不签 receipt、不清理 222 项人工摘要问题，
   不改报告原有 incomplete 结论。

兼容边界：只覆盖当前 V4 宿主、当前项目、当前页和一次显式渲染；不覆盖 V3、其他页、其他归档
布局、大于 8 MiB 响应、真实 bridge 回退、多板、CBB 或逐脚连通比较。真实 DSH 仍需工具实载。

## ⑤ 纪律与红线

零设计写、零切页、零保存、零 Git 写、零删除、零全量 pytest、零联网、零部署/安装/发布。
不修改任何真实工程，不打开其他工程，不用 bridge 代替官方通道。不得为了出 GREEN 放宽规则、
篡改报告、覆盖旧 artifact 或隐藏 warning。报告和图片只留本地脱敏证据，不进入公开 fixtures。

若当前焦点不再是 §② 的精确页、session 消失、命令要求额外权限或真实 DSH 需要改变 profile，
立即停止并交回实际拒因；不得自行解释、替代或重试到另一种身份。

## ⑥ 预算与交卷格式

主代理执行，实机阶段最多 20 步或 20 分钟，不派额外 agent。交回必须附：实际命令与退出码、
项目/页身份、capture/artifact 文件与完整 SHA-256、officialCli/artifacts 回读、非 officialCli
字段差分、原报告哈希复核、PNG 目检结论、真实 DSH 是否实际调用以及全部未覆盖项。

长期脱敏记录放 `evidence/lceda-cli-review-render/`。没有真实 DSH 工具调用就明确写「真实 DSH
未验」；没有板级视觉/逐脚/发布验收就不得写通过。停止交接同样是交付，不以反复渲染代替结论。

### 2026-12-12 隔离插件更新授权补充

岳在真实 CLI 闭环完成后明确授权「另起一个隔离插件包批，只纳入官方 LCEDA/P1 所需改动并
更新桌面 profile」。因此 §③/⑤ 中插件 profile 的禁令仅由这一明确范围豁免：

- 只允许在 `.tmp_lceda_review_render/dsh-live/` 制作验收包，基线是现行
  `boardwise-dsh-0.6.6.tgz` 的独立解包副本，不直接安装混合工作树，不覆盖或降级绘制线文件。
- 主仓生产源码不增加机器专用后端路径。隔离包可让 LCEDA 工具单独使用已实机验证的
  `C:\Python314\python.exe -m boardwise.cli` 和 `PYTHONPATH=E:\boardwise\src`；其他工具仍走
  宿主原 `BOARDWISE_EXE`，不得全局改环境或把其他工具切到工作树。
- 桌面 profile 的 remove/install 仅由主代理在隔离包审查后执行一次；失败先恢复原 0.6.6 包。
  不发布版本、不推 registry、不改主仓 package.json/lockfile，不清依赖。
- 工具实载若要求新 Session，派一个全新的只读验收子代理；没有实际工具调用仍写真实 DSH
  未验，不以 `application=applied` 或工具数推断成功。

### 2026-12-12 真实 DSH 验收结果

已在当前 DSH 中实际调用 `boardwise_lceda_status` 与
`boardwise_review_official_evidence(channel="render")`，不是 CLI 或 stub 替代。status 为
`runtimeVerified=true`；render 回执 exitCode=0、complete=true、verifiedAgainstReport=true，
采前/采后身份一致。capture 为 `…-d89fcd33771e1074.json`（2,994 B，SHA-256 前缀
`d89fcd33771e1074`），PNG 为 `…-974bc5fa0c37a840.png`（148,377 B，SHA-256 前缀
`974bc5fa0c37a840`）。合并前后 `nonOfficialChanged=[]`，旧 DRC 保留、render 不进入 DRC
byMode，verdict 仍 incomplete。完整哈希与回验见
`evidence/lceda-cli-review-render/P2-DSH.md`。

隔离包只有 LCEDA 工具走当前工作树；`boardwise_review_read` 仍走原 0.6.6 后端，故本轮不把旧
artifacts 投影写成 P1 新 artifactFile 的 DSH 同源验收。真实 DSH render 主闭环已完成；全工具
同源投影、其他页/布局、大于 8 MiB、bridge 回退、多板、CBB、逐脚与发布仍未覆盖。

会话事故一并留痕：热更换插件后历史工具声明与请求级 `boardwise_arch` 重名，Kimi Code 曾以
400 拒绝请求。以后插件变更只在会话边界进行，改完用全新顶层会话，不在旧会话反复热切换、
压缩重放、回滚或派子代理绕过。
