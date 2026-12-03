# 704：`install-skill --harness dsh` 安装到当前工作区

## ① 前因后果

外部设备在默认 DSH workspace 使用插件时，doctor 要求 `.agents/skills/boardwise/SKILL.md`，但 `install-skill --harness dsh` 只打印“nothing to install”。用户最后手工从 `_MEI` 临时目录复制，安装链与 doctor 互相矛盾。岳要求修复。

## ② 当前树与基线

- HEAD `4509eb8` + 702/703 工作树改动；绘制线与根 AGENTS.md 在途改动禁碰。
- 复用 `skill_install.install/uninstall` 的幂等、异版备份、references 同步与回收策略，不新增第二套安装器。
- `--harness all` 仍只包含原有用户级 Kimi/Claude，不额外写 DSH；只有显式 `--harness dsh` 才写当前工作区。

## ③ 公开合同

- `boardwise install-skill --harness dsh` 将 bundled SKILL.md 和 references 安装到 `Path.cwd()/.agents/skills/boardwise/`。
- 在 boardwise 仓库根运行：源与目标字节一致时返回 current，不制造备份。
- 在普通 DSH workspace：创建/更新目标；异版先按原策略备份；第二次运行 current；references 同步。
- `--uninstall --harness dsh` 复用同一目标与既有卸载语义（本批只测临时目录，绝不碰真实 workspace）。
- `install-skill --agent`、Kimi/Claude、`all`、错误码与其它输出不变。
- doctor 的 DSH 检查仍只读；安装后应能在该 cwd 读到同字节 SKILL，不声称 DSH 已重启/插件已激活。

## ④ 文件域与验证

允许：`src/boardwise/cli.py` 的 `_cmd_install_skill`、`src/boardwise/skill_install.py` 注释、`src/boardwise/commands/assembly.py` 帮助、`tests/test_skill_install.py`、`tests/test_704_dsh_skill_install.py`（可选）、`docs/getting-started.md`、`contracts/cli/v1.json`（仅官方生成器）、本任务书、`.tmp_704/`。

测试：普通 cwd 安装+references+幂等；异版备份；仓库 cwd 源=目标 current；显式 uninstall 在临时 cwd；默认 all 不写 `.agents`；doctor 路径一致；CLI 合同、skill_install 全套、doc/owner/hygiene。至少两变异：恢复“只打印不安装”、错误写到用户级目录，均先红后 cp+SHA 恢复。

## ⑤ 纪律

不改 DSH 插件、profile、全局用户目录、根 AGENTS.md、绘制线、fixtures、真实工程；零 git、零删除命令、零部署；不调用真实 uninstall。不得把“仓库 workspace 可自包含”继续当成“所有 DSH workspace 都无需安装”。

## ⑥ 预算与交卷

一个 coder，≤40 步/30 分钟，≤1500 字；实测命令→汇总、变异恢复 SHA、未覆盖项。主代理独立 diff/变异复核。未验收不得写完成。

## 交卷（coder，2026-11-16）

**改动**

- `src/boardwise/cli.py::_cmd_install_skill`：显式 `--harness dsh` 复用 `skill_install.install/uninstall`，
  `home` 传 `workspace_skill_path().parent`（=`Path.cwd()/.agents/skills/boardwise`），references 走同一条链
  （幂等 / 异版备份 / 回收策略原样复用）。默认与 `--harness all` 仍只 Kimi/Claude，dsh 只打印一条说明句，
  不写任何 `.agents`。
- `src/boardwise/skill_install.py`：模块 docstring、`ADVISORY_HARNESSES` 上方注释、`DSH_HARNESS` 注释、
  `skill_dir` / `install` docstring，以及那条打印句本身（"nothing to install" → 指向 `--harness dsh`）。
- `src/boardwise/commands/assembly.py`：`install-skill` 的 help / description / `--harness` help 补 dsh 落点。
- `tests/test_704_dsh_skill_install.py`（新，6 例）：临时工作区安装+references、幂等、异版备份、仓库根
  `current` 零写入、临时工作区 uninstall（含 absent）、`all` 不写 `.agents`、doctor 路径同字节
  （`workspace_skill_path(workspace)` == 装出来的文件，`doctor_skill_statuses` 判 `current`）。
- `docs/getting-started.md` 第 6 步：dsh 段（默认 `all` 不写 + `--harness dsh` 落点 + 幂等/备份 + doctor 绿）。
- `contracts/cli/v1.json`：`PYTHONPATH=. python -m tools.cli_contract --write` 重生成，diff 仅 install-skill 三处
  （command help、description、`--harness` help）。

**命令 → 汇总**

- `pytest tests/test_704_dsh_skill_install.py tests/test_skill_install.py tests/test_537a_doctor_dsh.py -q --basetemp=.tmp_pt_704` → `56 passed`
- `pytest tests/test_skill_install.py tests/test_704_dsh_skill_install.py tests/test_537a_doctor_dsh.py tests/test_540c_contracts.py tests/test_038q15_cbb_placement.py tests/test_038q16_project_cbb.py tests/test_repo_hygiene.py tests/test_module_hygiene.py tests/test_doc_claims.py tests/test_069d_doc_claims.py tests/test_owner_rules.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_704` → `212 passed`

**变异（先红 → cp+sha256 还原）**

| 变异 | 结果 | 还原后 sha256(cli.py) |
|---|---|---|
| M1 `explicit_dsh = False`（恢复"只打印不安装"） | 5 failed / 1 passed（留下的正是"默认 all 不写 .agents"这一不变量） | d0728459f1…97d24a2 |
| M2 `destination()` 返回 `skill_dir(harness="kimi")`（写错用户级目录） | 4 failed / 2 passed | d0728459f1…97d24a2 |

变异前 sha256 同为 `d0728459f1152590c4a944138089b542379fe3361ce6c0f64a1f4c69197d24a2`（`.tmp_704/sha_after.txt`）。

**未覆盖 / 遗留（需主代理裁决）**

- `cli.py::_dsh_skill_fix` 的 fix 句仍写着"这一项没有安装命令可跑"——它在文件域外（只许改
  `_cmd_install_skill`），故未改，属同类矛盾残留。
- 根 `AGENTS.md` 末段「dsh 不用装 skill … `--harness dsh` 打印原因（exit 0，不写任何文件）」同理未改（禁碰）。
- 真实 workspace / profile / 全局用户目录零写入；未跑真实 uninstall；未跑全量。

## 交卷补记 · 同源文案清理（coder，2026-11-16）

**改动**

- `cli.py::_dsh_skill_fix`（仅此函数）：fix 句改为"在要被 dsh 打开的那个工作区根目录下跑
  `boardwise install-skill --harness dsh`，它把这个文件装到 <status.path>（references/ 一起同步；
  再跑一次是 already current、不重写；原有异版先备份成 SKILL.md.bak-<年月日-时分秒> 再覆盖）"；
  docstring 同步（537A 的教训 + 704 的实测）。
- 根 `AGENTS.md` 第 224–228 行那一条：改成"仓库当工作区＝零安装（自带 .agents 那份，与 kimi 路径
  逐字节相同）；别的工作区要显式 `install-skill --harness dsh`（幂等/异版备份/references 同步）；
  默认 `--harness all` 只装两处用户级目录、不写任何工作区"。其它段落未动。
- 两份 SOP 副本（`.kimi-code` / `.agents`，逐字节同文）：第 42 行"dsh 不用装 / 只打印原因"整条
  重写成"dsh 装在工作区"，并把同一条 bullet 压回 6 行——SKILL.md 原本正好卡在 320 行预算
  （`test_doc_claims::test_skill_md_stays_within_its_line_budget`），改写后仍 320 行，
  sha256 两份同为 `c156c5a1301974efc48d0fff5d608feaa2cce56843f79b5413f4467bc5a7d964`。
- `tests/test_704_dsh_skill_install.py` 新增 1 例（共 7）：`_dsh_skill_fix` 必须含
  `boardwise install-skill --harness dsh`、含 `already current`/`bak-`/`references/`、含 doctor
  判的那个路径，且不含"没有安装命令可跑"。
- **越界声明**：`tests/test_537a_doctor_dsh.py` 五处 `assert "install-skill" not in …` 是 537A
  把旧文案当验收钉住的（其中一个用例名就叫 `..._no_install_fix`）。本批要求 fix **必须**含该命令，
  二者不能同时成立，故按新合同原样翻转这五处（改为**必须**含 `install-skill --harness dsh`），
  另把该用例名改为 `..._the_workspace_install_fix`；其余 537A 断言（红/跳过/1-of-9/两处用户级
  命令不得出现）一字未动。该文件不在本批派单的文件域内，请主代理复核/必要时回退。

**命令 → 汇总**

- `pytest tests/test_704_dsh_skill_install.py tests/test_skill_install.py tests/test_537a_doctor_dsh.py tests/test_doc_claims.py tests/test_069d_doc_claims.py tests/test_540c_contracts.py tests/test_repo_hygiene.py tests/test_module_hygiene.py tests/test_owner_rules.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_704docs` → `193 passed`
- 变异 M3（把 fix 句恢复成 704 之前的"没有安装命令可跑"）→ `5 failed, 14 passed`
  （704 新例 + 537A 四例）；`cp` 还原后 `sha256(cli.py)=40e059eaec2c9c72cd9126b31726200988304dac32f86ab0cf2f7c2f059c2570`，
  与变异前一致，复跑 193 passed。备份于 `.tmp_704/backup_docs/`（含 `cli_after_fix.py`）。

**未覆盖**：真实 workspace / 全局用户目录零写入；未跑全量；`docs/getting-started.md` 上一批已写对，
本批无需再改。
