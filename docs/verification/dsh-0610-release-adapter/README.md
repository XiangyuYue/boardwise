# boardwise v0.6.10 DSH 0.4.0-rc.2 兼容适配与隔离验证记录

任务 `release-0610-dsh`（builder），分支 `release/0.6.10`，基线 `4f1dba48d000dd8a6c25a9df8f2a713a023b3c4b`。本记录只覆盖 worker 实施与 L0/L1 隔离验证；L2 `release`、正式构建、tag、push 与 GitHub Release 由主代理另行执行并验收。以下读数全部来自本任务 worktree 与 `E:\boardwise\.tmp_dsh0610\` 隔离目录，未写岳桌面 profile。

## 1. 改动清单与因果

- 从本地提交 `43989d08`（`dsh-plugin: adapt engines/peer range and devDeps to DeepSeek Harness 0.4.0-rc.2`）只取五个文件的 diff：`dsh-plugin/package.json`、`package.json`、`dsh-plugin/README.md`、`dsh-plugin/package-lock.json`、`tests/test_dsh_plugin_sync.py`。Python `subprocess` 生成 diff 70660 bytes，原样 stdin 传给 `git apply --whitespace=nowarn -`，rc=0、无冲突。未带来源提交中的历史报告 `docs/verification/dsh-04rc2-adapter/README.md`，也未 cherry-pick 整提交。
- 版本统一升至 `0.6.10`：`pyproject.toml`（`[project].version`）、`src/boardwise/__init__.py`（`__version__`）、`rust/Cargo.toml`（`[workspace.package].version`，沿用“Bump here, nowhere else”注释）、`rust/Cargo.lock` 仅 `boardwise-cli` 与 `boardwise-core` 两处 version、根 `package.json`、`dsh-plugin/package.json`、`dsh-plugin/package-lock.json` 顶层与 `packages[""].version`。`git diff -- rust/Cargo.lock` 仅这两行变化；lock 的其余变化全部来自 `43989d08` 的依赖树解析，未重排依赖。
- `dsh-plugin/README.md`：安装片段的 `boardwise-dsh-0.6.9.tgz` 全部改为 `boardwise-dsh-0.6.10.tgz`，当前发布包版本改为 `0.6.10`，在 `0.4.0-rc.2` 适配段后追加 `0.6.10 正式版` 说明，兼容矩阵新增 0.6.10 的 `0.4.0-rc.2`、`0.3.0-rc.3` 两行；历史行、`DSH_PEER_RANGE`、`VERIFIED_DSH` 版本字面量、`历史通过（0.6.7 不支持）`、`注册 23 个工具` 等既有钉保留。旧适配段中指向旧报告的相对路径改为本记录。
- 根 `README.md`：中英文版本状态均写明最新已发布正式版仍是 `v0.6.9`，本分支准备基于它的 `0.6.10` DSH 适配正式版并链接 `docs/releases/v0.6.10.md`，未把 `v0.6.10` 写成已发布或 Latest；两处安装片段 tgz 同步 `0.6.10`。
- 新增公开 release notes 草稿 `docs/releases/v0.6.10.md`（标题、兼容范围、附件、L4/L3/profile/未签名等边界）。`docs/releases/v0.6.10-verification.md` 留给主代理在 L2 与正式构建后写最终记录，本批未伪造该文件。
- 业务源码零改动：`src/boardwise` 相对基线只有 `__init__.py` 的版本字面量；`src/boardwise` 其余文件与 `connector` 源码相对基线零改动，`connector` 保持 `0.6.5`。TypeScript `src` 零改动；`npm run build` 后 `git diff --quiet -- dsh-plugin/lib` exit 0，`git add -- dsh-plugin/lib` 无内容可暂存，故不提交 `lib`。未碰 AGENTS/SKILL/tasks/PROGRESS/handoff/roadmap、connector manifest 或其它测试。

文件 SHA-256、tarball 哈希、锁解析版本与全部结构化读数见同目录 `verification_summary.json`、`npm_and_pytest_readouts.json`、`probe_boot_040rc2.json`、`probe_boot_030rc3.json`。

## 2. 依赖与锁实际解析

Node 运行时为 DSH NEXT runtime 自带 `v24.22.3`；它的旁边未找到 npm，按任务书回退到 `D:\tools\node-v24.24.0-win-x64\node_modules\npm\bin\npm-cli.js` 并用 Node 24.22.3 执行（npm 11.21.3）。PATH 前置 Node 24.22.3 的 `bin`，npm 一律显式 `--cache E:\boardwise\.tmp_dsh0610\npm_cache`。`npm ci --ignore-scripts --no-audit --no-fund` exit 0：`added 69 packages in 10s`，无 ERESOLVE，没有使用 `--force`/`--legacy-peer-deps`。

| 包 | 实际版本 |
|---|---|
| `@deepseek-ai/cordis` | `4.3.0` |
| `@deepseek-ai/dsh-tools` / `dsh-session` / `dsh-session-data` / `dsh-session-projection` / `dsh-session-store` | 全部 `0.4.0-rc.2` |
| lock 中全部 `@deepseek-ai/dsh-*`（16 个条目） | 全部 `0.4.0-rc.2`，无旧版残留 |
| `zod` / `typescript` / `vitest` / `@types/node` | `4.6.6` / `7.1.2` / `4.1.12` / `26.6.12` |

## 3. 包级、聚焦与版本一致性实测

| 检查 | rc | 读数 |
|---|---|---|
| `npm run typecheck`（cwd `dsh-plugin`） | 0 | `tsc -p tsconfig.json --noEmit` 无错误 |
| `npm test`（Vitest） | 0 | `Test Files  19 passed (19)`；`Tests  397 passed | 1 skipped (398)`；首轮 `Duration  2.58s`，复跑（日志保留）`Duration  2.10s` |
| `npm run build`（`tsc -p tsconfig.json`） | 0 | 无错误；`dsh-plugin/lib` 内容零 diff，未提交 |
| `node dsh-plugin/scripts/smoke.mjs` | 0 | `smoke: all steps passed`（doctor/arch/checkup 与错误路径；只读，无 bridge 写） |
| `node dsh-plugin/scripts/offline-draw-smoke.mjs` | 0 | 三条 `PASS`：`boardwise_draw_compile: 3 candidate(s), 6 artifact(s)`、page `8 page(s), 16 artifact(s)`、lint `exitCode=0` |
| `swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\release-0.6.10 --mode focused tests/test_dsh_plugin_sync.py tests/test_release_candidate_docs.py tests/test_doc_claims.py` | 0 | 最终文档后复跑 `131 passed, 2 skipped in 10.43s`；`L1 focused passed  11.19s`，结果 id `focused-ccc8da77fd`（首轮 `15.42s`/`17.0s` 亦通过） |
| `tools.release_preflight.version_issues(Path(worktree))` | 0 | 原文输出 `[]` |

环境说明（如实保留首轮环境失败）：两个 smoke 在 `dsh-plugin` cwd 下首次运行时，`boardwise_checkup --file` 因该 cwd 没有工作区 `.agents/skills/boardwise/SKILL.md` 返回 exit 2；随后从 worktree 根以同一已构建插件和 `BOARDWISE_EXE=E:\boardwise\.venv\Scripts\python.exe` 重跑通过。离线 draw smoke 首轮使用默认用户 Temp 时 Python 写 `cand1.svg` 遇 `PermissionError`；把子进程 `TEMP`/`TMP` 指向本任务新目录 `E:\boardwise\.tmp_dsh0610\bw0610_tmp_1` 后原样重跑通过，产物保留在该目录。两处均非产品源码缺陷，未为此改代码或测试。日志在 `E:\boardwise\.tmp_dsh0610\bw0610_logs`（首轮与通过轮分别保留 `smoke.log`/`smoke_root.log`、`offline_draw_smoke.log`/`offline_draw_smoke_root.log`）。

## 4. semver 矩阵实测

用隔离 `0.4.0-rc.2` CLI 安装树自带的 `semver` 7.8.6，实际范围为 `>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0 || >=0.4.0-alpha.1 <0.4.1-0`，`satisfies(v, range, {includePrerelease:true})`：

| 版本 | 结果 | 版本 | 结果 |
|---|---|---|---|
| `0.2.2-rc.1` | false（下界外） | `0.2.3-alpha.4` | true |
| `0.3.0-rc.1` | true | `0.3.0-rc.3` | true（岳桌面内嵌内核同版） |
| `0.4.0-alpha.1` | true | `0.4.0-rc.1` | true |
| `0.4.0-rc.2` | true | `0.4.0` | true |
| `0.4.1-alpha.1` | false（上界 `<0.4.1-0` 生效） |  |  |

## 5. 官方 CLI 隔离安装、dump-config 与真实 Cordis boot

`.tgz` 为 `E:\boardwise\.tmp_dsh0610\pack\boardwise-dsh-0.6.10.tgz`，由 worktree `dsh-plugin` 内 `npm pack --pack-destination ...` 产出：包内 `package.json` version=`0.6.10`，189488 bytes，SHA-256 `04481ffa91fe42aa76f620ee0f11bc5d1e43e67ac409de943e0a4d00e4b16ade`（npm shasum `83e9b63a5d3296c50ca98a191ddbd33979daa816`，51 files）。未放进 worktree。

隔离方式：所有 CLI 子进程由 Python `subprocess` 串行执行，`DSH_HOME`、`HOME`、`USERPROFILE` 均指各自全新的 `E:\boardwise\.tmp_dsh0610\bw0610_run\home*`，`DSH_AGENTS_HOME` 指向该 home 的 `.agents`，并设 `DSH_TELEMETRY_DISABLED=1`、`BOARDWISE_NO_AUTO_DAEMON=1`、`npm_config_cache` 到任务 cache、`PNPM_HOME`/pnpm store 到该隔离区。CLI 启动 Node 为 `D:\tools\node-v24.24.0-win-x64\node.exe`（v24.24.0，满足两个 DSH 的 `engines.node`）。两目标均由 `plugin --profile <name> add <本任务 .tgz 绝对路径>` 直接安装，**均为真实 .tgz 副本实测通过，未使用 link 回退，也未对安装树写入任何文件**。

| 项目 | 0.4.0-rc.2（目标 1） | 0.3.0-rc.3（目标 2） |
|---|---|---|
| 官方 CLI | 既有只读安装 `E:\boardwise\.tmp_sk1host\dsh04_cli\node_modules\@deepseek-ai\dsh\lib\bin.js`，`--version` 输出 `0.4.0-rc.2` | 用隔离 cache 新装 `@deepseek-ai/dsh@0.3.0-rc.3` 到 `E:\boardwise\.tmp_dsh0610\dsh03_cli`（npm exit 0，added 663 packages），`--version` 输出 `0.3.0-rc.3`，`engines.node=^24.22.3 || >=26.13.1` |
| 全新隔离 home / profile | `...\bw0610_run\home04_tgz` / `dsh0610a` | `...\bw0610_run\home03_tgz` / `dsh0610c`（未复用 0.4 profile） |
| `plugin add` | rc=0（13.36s）；输出 `+ boardwise-dsh 0.6.10`；无 `incompatible`、无 `nothing was installed` | rc=0（7.33s）；输出 `+ boardwise-dsh 0.6.10`；无 `incompatible`、无 `nothing was installed` |
| profile 依赖 | `file:E:/boardwise/.tmp_dsh0610/pack/boardwise-dsh-0.6.10.tgz`；bundles `@deepseek-ai/dsh-base` + `boardwise-dsh` | 同左 |
| 豁免文件 | `compatibility.json` 安装后、dump 后均不存在；从未调用 `allow-version` | 同左 |
| `--dump-config` | rc=0，stdout 12695 bytes，含 `# == boardwise-dsh` 与 `tool-boardwise`；stderr 为空，无 `skipping profile bundle` | rc=0，stdout 12309 bytes，含同样两项；stderr 为空，无 skip |
| 真实 Cordis `boot` | rc=0，2.86s，无超时 | rc=0，1.94s，无超时 |
| boardwise 工具数 / 全部工具数 | **24** / 52 | **24** / 53 |
| 四个服务 | `hasToolsService=true`、`hasSessionProjections=true`、`hasWorkingDirectory=true`、`hasFs=true` | 同左，全部 true |

pnpm 对裸 profile 输出 peer 提醒（`✗ 6 peer dependencies have issues`；profile 模板不自动装 peers），但这不是安装失败；实际 `.tgz` 安装在官方 Cordis 中完成加载并注册工具，故无需 link 探针。探针包 `bw0610-probe` 仅位于各自隔离 profile 的 `node_modules`，`inject=['tools']`、`apply(ctx)` 轮询 `ctx.tools.getAll()` 到 `boardwise_*` 出现后写证据并 `process.exit`；通过 CLI `--patch` 注入。探针输出原样保存为 `probe_boot_040rc2.json` / `probe_boot_030rc3.json`。两目标实际注册的 24 个名字逐字一致：

```text
boardwise_arch boardwise_bridge boardwise_checkup boardwise_doctor
boardwise_draw_compile boardwise_draw_explain boardwise_draw_lint boardwise_draw_plan boardwise_draw_v4_facts boardwise_draw_workflow
boardwise_lceda_drc boardwise_lceda_netlist boardwise_lceda_preflight boardwise_lceda_render boardwise_lceda_status
boardwise_parts_hunt boardwise_pcb_connection boardwise_pcb_path
boardwise_review_evidence boardwise_review_finalize boardwise_review_net boardwise_review_official_evidence boardwise_review_read boardwise_triage_batch
```

启动返回后查询本任务隔离路径/参数相关 `node.exe` 的命令行，结果为空，无残留探针子进程。历史文档钉 `注册 23 个工具` 是旧版记录，当前代码本次两版官方 CLI 实测均为 24，如实记录。

## 6. 负控与变异先红

**旧范围负控**：最小 dummy `boardwise-dsh@0.6.9`（engines.dsh 与四个 DSH peer 仍是旧两分支范围 `>=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0`）在全新 `home_negctl`、`0.4.0-rc.2` CLI 执行 `plugin --profile negctl add <目录>`：rc=1，无豁免文件。stderr 关键原文：

```text
dsh: installation rejected: Plugin boardwise-dsh@0.6.9 is incompatible with dsh 0.4.0-rc.2: requirements {"engines.dsh":">=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0"}.
Exact-version exemption: not active.
dsh: nothing was installed.
```

**变异 1**：先 `shutil.copy2` 备份 `dsh-plugin/package.json` 到 `bw0610_backups/pre_mut_package.json`；仅把 `engines.dsh` 改回旧两分支（peer 保持新范围），SHA-256 由 `36046d5898154e697e986943a3fe2af4a9c82e70d7c479cb3f0197d4c7df333a` 变为 `25ec2ae4e18277323192eff83835b38022000b54f68f2a87d3558a094f6072e1`。`swarm_task.py run-tests --mode focused tests/test_dsh_plugin_sync.py::test_peer_range_is_the_one_we_tested` rc=1：`AssertionError: assert '>=0.2.3-alph...ha.1 <0.4.0-0' == '>=0.2.3-alph...ha.1 <0.4.1-0'`、`1 failed in 0.19s`、`L1 focused failed`。用备份 copy2 还原后 SHA-256 与改前完全一致（`restored_matches_before=true`）。

**变异 2**：备份 `pyproject.toml` 到 `bw0610_backups/pre_mut_pyproject.toml`；仅把 `[project].version` 从 `0.6.10` 改为 `0.6.9`，SHA-256 由 `9cc9f4352fe42ce79b08ca518882c930674b787bf536c279b935a894d39ef358` 变为 `8820f2ffc9fe2cb72b6b34e66279f968733c1e43f3baacd65f3cf253d7dd0fa8`。`version_issues(Path(worktree))` 当时非空原文：`['src/boardwise/__init__.py 应与 0.6.9 同版', 'rust/Cargo.toml 应与 0.6.9 同版', 'package.json 应与 0.6.9 同版', 'dsh-plugin/package.json 应与 0.6.9 同版']`。`run-tests --mode focused tests/test_release_candidate_docs.py` rc=1：`AssertionError: assert '0.6.9' == '0.6.10'`（`test_python_rust_and_dsh_manifest_versions_stay_in_sync`）、`1 failed, 2 passed in 0.16s`、`L1 focused failed`。因 pyproject 被临时改成 0.6.9，这次红轮被本地忽略目录记为 `.tmp_release_checks\v0.6.9\focused-27f0da5124`，不改写、不删除，正式 L2 用恢复后的 0.6.10 树。备份还原后 SHA-256 与改前完全一致（`restored_matches_before=true`）。

两变异与隔离探针全程单进程顺序执行，没有用 `git checkout --`/`git restore` 恢复，也未删除任何文件。原始读数在 `bw0610_run\mutations.json`、`isolation_raw.json`。

## 7. 桌面 profile 只读核对与未做边界

- 岳桌面 `D:\dsh-home\profiles\desktop\package.json` SHA-256 开工前与收尾均为 `cdc4338a9193249dd63d824dbb27e2b4525496b6ea2dbbb4cd11934f18cdf178`，完全一致；已安装 `boardwise-dsh/package.json` 的 version 前后均为 `0.6.9`。本批未向 `D:\dsh-home`、`C:\Users\xiangyu\.dsh` 或 `~/.dsh` 写入，也未部署桌面宿主；仅使用全新 `.tmp_dsh0610` 隔离 home 与只读桌面哈希。
- 未运行 L2 `release`、L3 `full` 或全仓 pytest，未构建正式 exe/.eext，未执行 `git push`、`git tag`、`gh release`、未合入 main。正式三附件、tag、Release、VERIFICATION.md 与最终哈希由主代理继续。
- 未执行任何 `allow-version`、bridge 写、立创 GUI/CUA 或 `lceda-pro.exe` 启动；smoke 的 doctor 只读 ping 了现有 daemon，无 bridge 动作。
- 隔离实测覆盖官方 CLI 0.4.0-rc.2（目标 latest/next）与 0.3.0-rc.3（保留桌面内嵌版本兼容），不是 DSH NEXT 桌面应用实测；声明区间内其它版本未逐版实测，`0.4.1-alpha.1` 明确不在范围。L4 边界、未签名 exe、默认 `external` 后端与未发布 selfdraw 排除项均在公开 release notes 披露。
- 上游 DSH 0.4.0-rc.2 与 0.3.0-rc.3 的 tgz 安装只验证本插件包及真实 boot 的工具注册，不构成对 DSH 其它功能、第三方插件或桌面 Electron 差异的保证；正式构建后由主代理重跑 L2 并以最终 `VERIFICATION.md` 为准。
