# 工作区目录与证据约定

> 540A（2026-10-25）建立。本文约束**仓库内开发、探针、审查产物和实验的落点**；
> 真实工程身份与写入纪律仍以 `.agents/skills/boardwise/SKILL.md` 为准。
> 本文不授权移动、删除或任何 git 写操作。

## 1. 固定落点

| 内容 | 固定位置 | 保存与入库口径 |
|---|---|---|
| 产品源码、测试、任务书、权威文档 | `src/`、`connector/`、`dsh-plugin/`、`tests/`、`blocklib/`、`docs/`、`tasks/`、`tools/`、`scripts/`、`packaging/` 及既有根配置 | 正常跟踪；不得用整理名义覆盖他人未提交修改 |
| 长期验收依据 | `evidence/<批号>/`（建议 `report.md` + `probes/` + `raw/` + SHA-256） | **默认本地保留、gitignore**；未跟踪不等于垃圾。确需入库的证据须单独做敏感信息审查并取得 git 授权；已有跟踪文件不动 |
| 可重跑审查/工具产物 | `outputs/review/<批号>/`；既有 `outputs/<任务或工具>/` 可继续使用 | 默认本地、可重跑；已有跟踪文件不动。测试引用本地产物时必须能在缺失时如实 skip，不能假定每台机器都有 |
| 可保留实验的设计/源码/说明 | `experiments/<名称>/` | 只放可公开的实验说明、配置与源码，须有 README 说明问题、输入、复跑命令和结论；真实工程与生成物不放这里 |
| 实验生成物 | `outputs/experiments/<名称>/` | 本地、可重跑；不混进实验源码 |
| 一次性探针与中间态 | `.tmp_<批号>/`，建议 `probes/`、`raw/`、`mutations/`、`review/` 子目录 | gitignore；不得在仓库根散放 probe/debug 文件。是否保留由任务书决定，不能按名字整批回收 |
| pytest 临时树 | 每批唯一 `.tmp_pt_<批号>` | gitignore、可再生产；并行前场不得共用，全量一次只跑一轮 |
| pytest/Python 缓存 | `.pytest_cache/`、`__pycache__/` | gitignore、可再生产；只在没有相关进程运行时才能申请回收 |
| connector/DSH 依赖与构建物 | 各工具既有 `node_modules/`、`dist/`、`lib/`、输出目录 | 严格按各目录既有跟踪规则；`dsh-plugin/lib/` 是跟踪产物，不能当普通 build 垃圾 |

**根目录不再新增散装探针、临时 JSON/TXT、一次性脚本或 hunt 目录。** 新文件先问“它属于上表哪一格”，
答不出就不要创建。已有历史文件不因本文自动搬家。

## 2. 保留 / 归档 / 可回收

- **保留**：当前源码与任务文档、未提交工作、被任务/测试/文档引用的证据、真实会话核实区、
  唯一历史副本、活动 worktree、明确标记的证据档案、黄金板与既有 fixtures。
- **归档**：仍有历史价值但不再参与日常工作的材料。归档必须写清来源、目标路径和敏感信息审查；
  未经岳确认不移动。真实会话/网表等敏感材料不得因“归档”被放进公开文档或 fixtures。
- **可回收**：已证明可由测试/构建再生成，或已证明只是单次残留的内容。回收前重新枚举、
  确认没有进程使用、取得岳对该批路径的明确同意，并一律走 Windows 回收站。

`untracked`、`ignored`、`.tmp_` 前缀、文件时间为旧，**任何一项单独都不是回收依据**。
`归档` 也不等于 `可回收`。

编辑器的 `files.exclude`（`.vscode/settings.json` 里的 `**/.tmp_*`）只是**视觉隐藏**：
它不移动、不删除任何文件，也不改变上面任何一条保留/归档/回收判据；被隐藏的目录仍然
占用磁盘、仍然受本文件约束。

## 3. worktree 是独立边界

清理任何 `.tmp_*` 前先看 `git worktree list --porcelain`。**注册 worktree 绝不能按普通临时目录处理。**
主仓与 `E:\boardwise-wt520` 证据档案不动；旧实验 worktree 必须逐个核对未提交 diff、未跟踪/忽略文件、
独有证据与任务记录。`git worktree add` 在派单任务书点名标准路径与分支时已视为预授权（见 §5.1）。
**已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的
swarm/任务 worktree，由 Integrator 在合入核验与 `mark-merged` 后及时回收**：先核对独有 ignored 备份
（有需要先拷出并 SHA-256 核对），再将目录整体送 Windows 回收站并 `git worktree prune`（或 `git worktree remove`，
绝不 `--force` 强删、不用 `rm`）。删分支、未合入或含未提交/未跟踪独有内容的 worktree、外部或旧实验 worktree
仍逐次经岳批准，绝不自动回收他人 worktree；不能用回收站绕过 worktree 的身份与历史核查。

## 4. 代理执行规则

1. 一次性探针写 `.tmp_<批号>/probes/`，原始输出写 `.tmp_<批号>/raw/` 或任务指定的证据区；
   不在根目录创建“临时一下”的文件。
2. `checkup` 等审查产物用 `outputs/review/<批号>/`；需要长期引用的结论、原始读数索引与哈希，
   由任务书明确收进 `evidence/<批号>/`，不把整份真实工程复制进去。
3. pytest 永远显式给独立 basetemp。测试辅助函数需要额外临时目录时，必须显式使用当次
   `tmp_path`/basetemp 或调用方指定目录；不得回退到进程全局 tempdir 后在仓根乱落。
4. `evidence/` 与 `outputs/` 的**既有跟踪文件保持跟踪**；新增忽略规则不会也不应取消跟踪它们。
   任何 `git add -f` 仍是 git 写，逐次询问。
5. 每批结束只报告产物路径与分类；是否归档/回收另走确认，不在交卷时顺手清理。
6. 不碰 `outputs/011e*`、`014_*`、`015b_*`、`016_*`、真实工程容器与 `tests/fixtures/` 既有夹具。

机器钉：`tests/test_workspace_conventions.py` 检查上述 ignore 边界、源码/实验说明不被误忽略，
以及 520 hunt 测试不再使用进程全局临时目录回退。

## 5. Swarm worktree、任务清单与一次性 main 令牌（2026-12-22，岳批准）

### 5.1 worktree 目录与生命周期

- **任务 worktree 默认路径**：`<主仓根>/.tmp_wt/<task_id>`。原因：① `.tmp_*` 已被 `.gitignore` 忽略，主仓 `git status` 永远干净；② 名字以 `.` 开头且 `pyproject.toml` `testpaths = ["tests"]`，pytest 绝不会进 worktree 子目录重复收集测试；③ DSH `pwsh` 子进程带受限令牌，实测写不了 `E:\` 根新目录（如 `E:\boardwise_wt`）和用户目录 `C:\Users\<user>\.boardwise`（WinError 5），放主仓目录内则任何 worktree 里的子进程都有写权限。非沙箱普通终端若用仓库外路径（如 `E:\boardwise_wt\<task_id>`）也可，`swarm_task.py claim` 均支持；**仓库内非忽略目录（如 `worktrees/x`）会被 `claim` 拒绝**。
- **预授权边界**：派单任务书或派单 prompt 写明标准路径 `worktree` 与 `branch` 即视为岳对该次 `git worktree add` 的批准（主代理也可直接调 `swarm_task.py claim` 一步建账本+worktree+清单）。**已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的 swarm/任务 worktree，由 Integrator 在合入核验与 `mark-merged` 后及时回收**：先核对独有 ignored 备份（有需要先拷出并 SHA-256 核对），再将目录整体送 Windows 回收站并 `git worktree prune`（或 `git worktree remove`，绝不 `--force` 强删、不用 `rm`）。删分支、未合入或含未提交/未跟踪独有内容的 worktree、外部或旧实验 worktree 仍逐次经岳批准，绝不自动回收他人 worktree；移动或回收站删除其它文件仍逐次经岳批准。脚本不会自动删 worktree 或分支（`mark-merged` 只改账本状态）。
- **并行冲突预防**：`claim` 在跨进程账本锁内做文件域静态前缀保守重叠检查——两个 `active` 任务只要 `allowed` 前缀有包含/交叉关系（如 `src/a/*.py` 与 `src/a/b.py`）即拒绝后者认领，把合并冲突拦在开工前。任务默认租约 3600 秒，`heartbeat` / `run-tests` / `closeout` 自动刷新；超时无心跳任务转 `stale` 释放文件域（不删它的 worktree）。

### 5.2 `.boardwise-task.json` 与热文件单写者

- 位于任务 worktree 根，已加入 `.gitignore`，`pre-commit` 额外禁止任何 `-f` 强加；由 `swarm_task.py claim` 生成（含 `task_id`、`branch`、`base_sha`、`allowed`、`deny`、`allow_levels`、`allow_bridge`、`integrator`、`test_python`）。
- **热文件 `deny`（非 integrator 任务强制）**：`TASKMAP.md`、`PROGRESS.md`、`handoff.md`、`roadmap.md`、`SCHEDULE.md`、`AGENTS.md`、两份 `.agents/.kimi-code skills`、`.githooks/`、`tools/check_git_governance.py`、`tools/swarm_task.py`、`tests/conftest.py`、`tests/_process_guards.py`、`.gitignore`、`.gitattributes`。Worker 对它们的修改需求写进交卷交接说明，由 **Integrator** 在合并时串行统一更新——从根上消除 N 个 worktree 同改 `TASKMAP.md` 的合并冲突。
- 任务清单的 `branch` 必须等于当前分支（防止 worktree 切到别的分支绕白名单）；`check_git_governance.py --closeout` 会审计 `base_sha..HEAD` 全部提交改过的文件，跨多次 commit 夹带白名单外文件也会被抓出。

### 5.3 主仓一次性提交令牌（岳对 main 控制的机器化）

- 在**主 worktree（主仓目录，不论分支）**、`main` 分支或游离 HEAD 执行 `git commit` 时，`pre-commit` 必须验到有效令牌才放行：
  1. 岳在对话中明确点头本次提交后，主代理先 `git add <本次批准的具体文件>`（禁 `-A`）；
  2. 主代理运行 `python tools/check_git_governance.py --approve-main-commit --note "<岳批准说明>"` 签发令牌（写 `<git-common-dir>/boardwise-main-commit-ok.json`，默认 15 分钟有效）；
  3. 立即运行 `git commit ...`。`pre-commit` 校验令牌未消费、`head` 与当前 HEAD 一致、`staged_paths` 与当前暂存清单**完全相等**（多一个夹带或少一个都不行）且未过期后，**立即原子覆盖写为 `consumed: true` 核销**（零 `unlink`/删除命令），同时写本地审计日志 `<git-common-dir>/boardwise-governance-audit.jsonl`。
- 若暂存不匹配、令牌过期、被重复用或后续 `commit-msg` 钩子拒绝导致提交中止：需修正原因后重新走岳点头/签发流程（失败的 `pre-commit` 校验不烧令牌，但已烧过令牌的提交被后续钩子拒绝时需重新签发）。主仓/任务分支均禁止 `--allow-empty` 空提交绕闸。
- 非 gitignored 的 worktree 内文件在交卷前必须全部 commit；`closeout` 要求 `git status --porcelain` 为空，因此 scratch 必须放在 `.tmp_*` 等 gitignored 目录里（不能用删文件方式假装干净）。

### 5.4 蜂群一批的完整闭环

1. 主代理规划批次 DAG 与不重叠文件白名单 -> `python tools/swarm_task.py claim ...` 建 worktree/分支/清单并入账本（派单 prompt 写明 worktree 路径、分支、`base_sha`、白名单、`allow_levels` 与 closeout 要求）。
2. Worker 在 worktree 内按白名单小批 `git add <具体文件>` + `git commit`（分支内自主，不打扰岳），用 `python tools/swarm_task.py run-tests --mode focused ...` 跑聚焦测试与变异；长任务周期 `heartbeat`。
3. 完工运行 `python tools/swarm_task.py closeout`（或 `check_git_governance.py --closeout`）：`ok=true` 时账本状态为 `ready_for_integration`，交卷附 JSON 收据与 commit SHA 区间；`ok=false` 只能交停止/未验收交接。
4. Integrator 收齐一批 ready 任务，持 `integration` 互斥锁逐个（或按已验证顺序）在干净集成环境合并最新 `main` 并跑受影响 L1/L2 回归与主代理变异复验；把 `TASKMAP`/`PROGRESS` 等台账更新作为独立小步一并提交；冲突或测试红退回对应任务分支修复，不由 Integrator 盲目硬揉。
5. Integrator 在本地核验拟合入分支的 diff、测试与变异读数、台账改动（按岳 2026-12-22 晚授权，**本地合入 `main` 不再逐次等岳点头**；本地 `main` commit/merge 用一次性令牌或 `--ff-only`），执行 `mark-merged` 释放各任务文件域占用，随后及时回收已合入且核验干净的任务 worktree；**`push` 到远端仍逐次报岳批准**。
6. Integrator 在合入核验与 `mark-merged` 后，对已合入 `main` 且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的 swarm/任务 worktree，先核对独有 ignored 备份（有需要先拷出并 SHA-256 核对），再及时将目录整体送 Windows 回收站并 `git worktree prune`（或 `git worktree remove`，绝不 `--force` 强删、不用 `rm`）；删分支、未合入或含未提交/未跟踪独有内容的 worktree、外部或旧实验 worktree 仍逐次报岳批准，绝不自动回收他人 worktree。
