# P07 串联内联（候选 A）：声明式 `seriesBranches` 沿宿主引脚轴内联

任务 `p07-inline-1222`，worktree `E:\boardwise\.tmp_wt\p07-inline-1222`，基线 `7a7970fec5a8bf116164887214104c87708dea3f`。
只实现**方案 A**（已声明窄合同的串联内联方向）；未声明 `seriesBranches` 时 `_inline_series_direction` 返回 `None`，不推断关系；
未做路由器强制 S-22、未改阈值/页框/预算/`pagecompiler.py`/`core/`/旧测试。

## 1. 移植点清单

`src/boardwise/engines/drawcompiler.py`（+约 107 行，来自 R12 的同机制增量，非整文件覆盖）：
- import 增加 `DEFAULT_SIDE_PREFERENCES, LabelPolicy`（HEAD 原未导入，`_inline_series_direction` 需要）。
- 新增 `_inline_series_direction(circuit, spec, book, *, intent=None)`：严格有界合同（1 arm / 1 module / 3 parts / 3 nets / `mixed-island`、无私有接口/NC/绕组、除 `modules`/`series_branches`/`side_preferences`/`label_policy.high_fanout` 外无额外键、`validate_series_branches` 通过、`from`/`middle` 为 signal、`to` 为 gnd 且 1 member、宿主单脚且 `poses[0]==SymbolPose()` 且脚 direction ∈ left/right、reading side 偏好不冲突、两臂为 2 脚件且 `_arm_pose` 可解），否则 `None`。
- `_with_series_arms(binding, spec, *, local=None)`：`local is not None` 时 `kind, flip = (RIGHT_OF, True) if local[0] > 0 else (LEFT_OF, True)`；`local is None` 保留原 `_series_arm_order(progress)` 路径逐行不变。
- **`_with_series_arms(` 调用点共 2 处，已全部同步**（grep 核实；R12 同为 2 处）：`_compile_once` 与 `check_grammar`，各自先算同一个 `inline = _inline_series_direction(circuit, presentation, book, intent=intent)` 再 `local=inline`。编译器与独立 checker 量的是同一约束。
- `_series_templates`：`direction = inline if inline is not None else ctx.progress`；`lateral = (-inline[1], inline[0]) if inline is not None else ctx.lateral()`；两臂 `_arm_pose(..., direction)`、`progress=direction`、`lateral=lateral`、`inline=inline is not None`；仅错误描述里的 progress 文本同步改为 direction。

`src/boardwise/engines/placement.py`：
- `SeriesSeatTemplate` 新增带默认值的字段 `inline: bool = False`（纯 dataclass，无外部构造/序列化破坏；所有既有构造点未改动且默认 False）。
- `_bind_one_series_plan` 调 `_choose_series_lane(request, template, seed, build, 0.0 if template.inline else lane)`。

## 2. 可跟踪输入与哈希

`docs/verification/p07-inline-1222/input_declared.json`（自包含，2 空格缩进，UTF-8）：`circuit`、`profiles`、`presentation`、`first_presentation`、`page_box:[0,0,1170,825]`、`compile_budget:{min_candidates:1, max_candidates:1, spacing_ladder:[1.0], time_budget_s:5}`。
来源：`E:\boardwise\evidence\sch-chain-rows-1221\inputs\declared-P07_chain.json` 的 presentation + `E:\boardwise\evidence\sch-parity-1220\first\P07_chain\input.json` 的 circuit/profiles/first presentation；两者 circuit/profiles 逐字节相同（脚本核对 True）。
- `presentation.sha256()` = `e8b20f205afe2954b35a01d889f7d41eb8ed244a013295bce433f8fb136e342a`（与源 declared presentation canonical sha 一致）
- `first_presentation.sha256()` = `107eccffdbbc4cbc8c5c50cae306806c8d613f1398ca5ee520d51cf452118562`（与 head_first 基线一致）
- `circuit.sha256()` = `e17db0d7995926b0fc6f4a88583d6295f3d637f5e4dbc6842a070c32c589f8d6`
纯合成（仅 IC1/RES/PWR-GND/PWR-VCC 的离线测量假数据）；无公司板信息、无 R4 容器字段。测试只从该跟踪文件读输入，不依赖 `evidence/` 或 `.tmp`。

## 3. 三关读数（分开记账）

| 口径 | 未声明 `first`（基线） | 声明型 `declared`（修复后） |
|---|---|---|
| compile `ok` / candidates | True / 1 | True / 1 |
| readability hard / grammar findings | 0 / 0 | 0 / 0 |
| soft bends / wire_length / crossings | 3 / 190 / 0 | 1 / 135 / 0 |
| min_text_gap | 5.0 | 5.0 |
| geometrySha256 | `57c335e6ecdf73739af2c172bb94a352fa25ec81fa1e93a77d9b77985238c22c` | `706493cb5c71ea0e32297dcbcc227038d5f82dd94fd9575500c7aebdc358ca18` |
| 逐脚 | — | 5/5 wired；partitionEqual=True；NC=0；unmentioned=0 |
| S-22 | OUT 两端（U1.1、R1.1）首段垂直于引脚轴 → 0/2 | 5/5 全满足 |

- `declared` 布局：U1(95,760,rot=0)、R1(205,760,rot=0)、R2(285,760,rot=0)；脚尖 U1.1(145,760)、R1.1(185,760)、R1.2(225,760)、R2.1(265,760)、R2.2(305,760)，同一 y=760，x 严格递增按链序。
- 导线：OUT `(145,760)→(185,760)`（长 40，0 弯）；MID `(225,760)→(265,760)`（长 40，0 弯）；GND `(305,760)→(335,760)→(335,735)`（长 55，1 弯，PWR-GND 旗于 `(335,735)`）。
- 2 处 `_with_series_arms` 调用点全部同步；编译器/checker 同一 `inline=(1.0, 0.0)`。左向变体（IC1 脚 tip `[-50,0]`、direction `left`）`inline=(-1.0, 0.0)`，链沿 -x：U1(295,760)→R1(185,760)→R2(105,760)，hard/grammar=0、bends=1、wire_length=135、5/5 S-22 满足，证明不是写死向右。
- 基线 old `declared`（派单已核对，本轮未在旧树复算）：geometry 以 `829fcede45be` 开头，R1/R2 竖放 `rot=270`，hard=0、S-22 不过。未声明 `first` 的 `57c335e6…` 由本轮新引擎复算逐字节相等（旧钩形保持）。
- 越界 abstain 变体（`module.branchOrder`、冲突 `sidePreferences.output=left`、`labelPolicy.stub=straight`）：`_inline_series_direction(...) is None`，compile 仍 ok=True 且几何 ≠ 内联几何（分别为 `85283304a66aadcd…`、`ec4c6720b2230a55…`、`0210ae9ded367fde…` 前缀）。

## 4. 测试命令（全部经 `swarm_task.py run-tests`；workdir=worktree；均带 `--repo`）

| 命令（省略公共前缀 `tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\p07-inline-1222`） | 汇总行原文 | exit |
|---|---|---|
| `--mode quick --timeout-seconds 300 tests\test_p07_series_inline.py` | `7 passed in 0.29s`（L0 quick passed 0.81s） | 0 |
| `--mode focused --timeout-seconds 600 tests\test_620a_replay_engine_current.py tests\test_618_p126_provenance.py` | `7 passed in 49.91s`（L1 focused passed 50.46s；0 skipped） | 0 |
| `--mode focused --timeout-seconds 600` 批 1：`test_548b_series_branches/failures/geometry/validation.py`、`test_548d_series_candidate_build/consumers/placement/reservation.py` | `141 passed in 93.68s (0:01:33)` | 0 |
| `--mode focused --timeout-seconds 600` 批 2：`test_053b_drawcompiler.py`、`test_firstdraft_shelf.py`、`test_attachment_corridor/returns/stems.py`、`test_700f_island_series.py`、`test_700h_chain_attachments.py`、`test_explicit_host.py` | `173 passed, 2 skipped in 51.76s` | 0 |

批 2 的 2 个 skipped 为既有 skip（本批未新增/未取消任何 skip；未修改旧测试）。**没有旧几何钉冲突**、没有测试红项需 Integrator 裁定。新测试 7 项含 3 个参数化越界变体。基线 `7a7970f` 上 `test_doc_claims.py` / `test_717k_rc_mechanism_experiment.py` 的 14 个既红不在本批、未跑未改。
全部日志：`.tmp_p07_inline_1222\new_test.log`、`evidence_tests.log`、`batch1.log`、`batch2.log`。

## 5. 548P126 证据刷新

`docs/verification/p07-inline-1222/refresh_provenance.py`：`python refresh_provenance.py <repo_root> [--check]`（repo_root 必填，不猜 main）。读取 `<root>/evidence/548P126/replay/result.json` 与 `PROVENANCE.md`，现场哈希 `src/boardwise/engines/{drawcompiler,placement,pagecompiler}.py`；result `engineSha256` 不等 → exit 2；任一 case 非 ok 或 geometryEqual 非 True → exit 3；通过后仅改 fenced json 块内 `engineSha256` 三个哈希，保留其余字段/格式/换行；`--check` 只核对，已同步 exit 0、不同步 exit 1。
- worktree 内实测（`PYTHONPATH=$PWD\src`, `BOARDWISE_NO_AUTO_DAEMON=1`）：`E:\boardwise\.venv\Scripts\python.exe -B -X utf8 evidence\548P126\replay\replay.py` → exit 0；`p43 ok=True geometryEqual=True geometry=a9201cfb85d8878391713a143a1199c9a9bb0e6e1a33404f0a038edcfea3d48e`；`wifi ok=True geometryEqual=True geometry=a6232436e8e7f78d6168f353944a8cb0c76b5068684e5865b018149e92be5fda`。
- 刷新后 engineSha256：drawcompiler `b04aa877230f03d2e990082de8d18de33971e2862631e8bf4e7d601ccf71682e`，placement `6bcc84586114688afde49697680f94b1d7d2b01254e6889da17455e2b118c396`，pagecompiler `ea2863c94ae2d3c8342d12779eb822527fd8a23693ec493987a7529cb6405daa`（刷新前 result 记录旧 `ad93b61b…` / `ae5e04da…` / `2b11c756…`）。
- `refresh_provenance.py .` → exit 0；再 `--check` → exit 0；PROVENANCE.md sha256 前后均 `3FFF9E4EF1803D8FDDAC32652A8A353E48B5A67F0D04F536E22B7DF7CFECB886`（幂等）。`evidence/548P126` 属 worktree 本地 ignored，不进 commit；合并后 Integrator 需在主仓本地 ignored evidence 重跑同一工序。

## 6. hiddenA / R8 非干扰（read-only probe）

探针 `.tmp_p07_inline_1222\hiddenA_probe.py`：用本 worktree 引擎按 `evidence/sch-parity-1220/hiddenA/config.json` 的 budget，对 7 题显式 `labelPolicy.highFanout="wire"` 编译，对照 `evidence/sch-binding-integrate-1222/probe_after_r8port.json` 的 `hiddenW:<case>` 与 `evidence/sch-parity-1220/R8/wire/<case>/plan.json`。

| case | geometrySha256（本 worktree） | 与存档/R8 |
|---|---|---|
| reverse | `48597fb2af6462a97ea46fd5aa1627f556cca3342690b67139809856864e375f` | 一致 / 一致 |
| value | `acc3ca9c5ee4d19c1056d43010e244f16cc419c9002b19966a511e830c3d0bbc` | 一致 / 一致 |
| swapped | `2393a46533ee0d0752f422e6d4d2eb3010e3aa51c51eb75f21013ae2e9abd971` | 一致 / 一致 |
| left | `4f74c8bc7054783268f8fdea86becf74415b69c2b71008fec6d35251fd7143a1` | 一致 / 一致 |
| plusone | `6f02f726153baa288abe2d69c94e8a58a8994c92cb521279398d2da642b2cd39` | 一致 / 一致 |
| plustwo | `31e49ba8a896de537bf0bcb597d0524fd52d8c51f23bc3ad27457058ad1ae76e` | 一致 / 一致 |
| combined | `2a096786e2333c92d6e8c42eadb57bcf8c4e538f39dca5abd7fc12f847f0ac46` | 一致 / 一致 |

7/7 一致（均不满足窄 `seriesBranches` 合同，全部 abstain）。结果 `.tmp_p07_inline_1222\hiddenA_probe.json` / `.log`。

## 7. 变异验证（备份 `Copy-Item` + 还原 SHA-256 一致；未用 git checkout/restore）

`drawcompiler.py` 正式实现 SHA-256 `b04aa877230f03d2e990082de8d18de33971e2862631e8bf4e7d601ccf71682e`；备份 `.tmp_p07_inline_1222\drawcompiler.backup.py`。
- **M1**：`_inline_series_direction` 函数体首行插 `return None`（关掉机制、回到 abstain/旧摆位）。`run-tests --mode quick tests\test_p07_series_inline.py` → **`2 failed, 5 passed in 2.23s`**，exit 1；RED：`tests/test_p07_series_inline.py::test_declared_isolated_arm_runs_inline_along_the_host_pin_axis`、`::test_left_facing_host_inlines_the_chain_to_the_left`；`first` abstain 历史哈希测试仍绿（证明正例/反例可区分）。还原后 SHA-256 = `B04AA877…F71682E` 与变异前一致。
- **M2**：`_with_series_arms` 的 `local` 分支把 `flip` 由 True 取反为 False（`(RIGHT_OF, False) if local[0] > 0.0 else (LEFT_OF, False)`，链序颠倒）。同命令 → **`2 failed, 5 passed in 4.29s`**，exit 1；同样 2 个 nodeid RED。还原后 SHA-256 与变异前一致。
日志 `.tmp_p07_inline_1222\M1.log`、`M2.log`；`git diff` 仅正式实现。

## 8. 离线视觉自审与 P44 诊断（diagnostic only）

自产 SVG：`docs/verification/p07-inline-1222/after_declared.svg`（与 `recon_compile.py` 同法 `svgpreview.render_svg(candidate, profiles, scale=4)`）。
Qt offscreen 渲染（`C:\Python314\python.exe`、`QT_QPA_PLATFORM=offscreen`、加载 `C:/Windows/Fonts/arial*.ttf`）：
- 全图：`E:\boardwise\.tmp_wt\p07-inline-1222\.tmp_p07_inline_1222\after_declared.png`（1919×874）
- 局部放大 U1/R1/R2 与 GND 旗：`E:\boardwise\.tmp_wt\p07-inline-1222\.tmp_p07_inline_1222\after_declared_zoom.png`（1800×600）
已用 `read_image` 亲看两张 PNG。

**视觉四问（离线简化灰框预览层）**：① 功能/归属：单一 mixed-island 块，U1 单脚 OUT 驱动 R1→R2 串联臂到 GND 旗，一个功能岛清晰可认。② 同类/成对：仅一条串联臂，无成对支路；R1/R2 同向同轴、同节距竖标签方向一致（reference 上/值下）。③ 多余拐点/绕线/跨网穿越：OUT/MID 均 0 弯直线，仅 GND 旗引线 1 个直角弯；crossings=0、无标签、无绕合/压字（min_text_gap=5）。④ 读写方向：U1→R1→R2→GND 自左向右，文字水平，脚号 1/2 与网表 OUT→MID→GND 顺序一致。
**S-22（5/5）**：U1.1 向右首段 40；R1.1 向左 40；R1.2 向右 40；R2.1 向左 40；R2.2 向右 30 接 GND 旗引线，全部沿各自引脚朝外轴有正长度直出（由 profile + placement rotation 算出 outward，测试断言）。**这仅是离线简化灰框预览自审通过 ≠ 原生 symbol art / 原生字锚 / 真机原生渲染通过**；未校准 native symbol art/文字锚、未做 live apply/bridge/真机落图，需主代理与独立验收上下文另行签字。

**P44 四条（diagnostic only，非验收阈值）**：
- P1：U1 本体 origin 到自身宿主脚 U1.1 tip = 50；R1 origin→U1.1 = 60、R2 origin→U1.1 = 140；R1 origin→自身两脚各 20；主链脚尖间距 U1.1–R1.1 = 40、R1.2–R2.1 = 40、R2.1–R2.2 = 40，左到右一条线。
- P2：恰 1 个 GND 旗（PWR-GND，`(335,735)`，仅挂 R2.2 的 GND 域），`labels=0`，无全页母线、无跨域共簇。
- P3：OUT 实画 40 / 直接 Manhattan 40；MID 40 / 40；GND 55 / 55；无绕行，crossings 0，无隐藏连接目的地。
- P4：含本体/导线/文字/旗的全部几何 bbox = x 85..345（跨度 260）× y 716..771.5（跨度 55.5）；器件 origin 跨度 190 × 0（单行共线）。
读数脚本 `.tmp_p07_inline_1222\p44_diag.py`；不把 P44 数值当通用阈值或视觉通过替代。

## 9. 未做 / 边界

未做 L2 `release`、L3 `full`、全量 pytest；未做真机/bridge/daemon；未做原生落图与原生 symbol art/文字锚校准；未做方案 B（未声明自动推断）或方案 C（路由器强制 S-22）；未改任何旧测试/阈值/页框/shared `core/`/`pagecompiler.py`。14 个 `test_doc_claims.py` / `test_717k_rc_mechanism_experiment.py` 基线红不归本批。
