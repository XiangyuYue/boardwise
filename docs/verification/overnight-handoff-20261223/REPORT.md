# 夜间交付晨报：光耦审查盲区查因、双工具同题对比、V4 隔离原理图与 `0.6.9-rc.1` 本地候选

> 交接对象：岳。全部工作在本机完成；**未执行任何 `git push`、未创建任何远端 Release、未跑 L3 全仓测试**。
> 真机只写 V4 测试工程 `test v4`（projectUuid `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`）。保密红线 R4b 全程遵守：本文不写真实场景词、不写 `.epro2/.eprj3` 容器入库、本地未跟踪路径一律行内代码表示。

## 0. 一屏速览（先看哪里）

| 你关心的问题 | 一句话结论 | 详细证据（仓库内跟踪文件） |
| --- | --- | --- |
| 为什么原理图审查对光耦共地「能够通过」？ | **四层叠加**：① 23 条内置规则里没有光耦隔离/禁共地规则；② `PC817`/`C7437` 不在 109 条货架里，facts 规则只回 `UNKNOWN` 进 `unproven`，不产生 `Finding`；③ 普通 `review` 只看 `ERROR` 计数、传死 `complete`、不算 `completion`，0 条 `ERROR` 就 exit 0；④ `draw apply` 只比 `Finding` 签名增量，`verification` 只验「画得和源一致」，源写共地就忠实画共地。 | [根因报告](../optocoupler-review-gap-1222/REPORT.md)（commit `9d93a52`） |
| 用参考项目画一遍 vs 用我们画一遍，对比如何？ | 同一 6 件 14 脚隔离拓扑：`easyedatool 0.3.1` 20–23 ms 离线出图、地旗分开、零交叉，但 **0 根器件间铜线、8 个线载标签**，器件排布不懂信号流（`R1` 甩到 `J2` 右边或排成 `U1—J1—R1` 倒序），`VCC_5V` 触发自身 ERC 单脚线警告（exit 1）；boardwise 用原生 PC817 符号画出**左进右出、三信号网全铜直连、两侧地字形+文字双区分**的完整电路，真机三关全过。 | [同题对比报告](../parity-isolated-opto-1223/COMPARISON.md)（含 3 张图） |
| 最终完整有逻辑的原理图在哪？ | 在 `test v4` 的新独立板 **`Board5` → `Schematic6` → 页 `P1`**（`pageUuid = 4b4a637a79066b0d`），已保存并停在活动焦点页，岳打开 `test v4` 就能直接看到。 | 本文 §3；`tests/test_isolated_opto_1223.py` |
| `0.6.9-rc.1` 预览版准备好了吗？ | 版本钉已同步，3 个发布附件已在本地构建并核对哈希，官方 L2 结果见 §4 与发布验证记录；本地 commit 已完成。**只差你点头的 `git push` 和 `gh release create`（命令在 §5，我没有执行）**。 | [发布说明](../../releases/v0.6.9-rc.1.md) / [验证记录](../../releases/v0.6.9-rc.1-verification.md) |

![boardwise 最终落图（Board5 / Schematic6 / P1）](../parity-isolated-opto-1223/native_final.png)

![参考 easyedatool 单岛同题生成图](../parity-isolated-opto-1223/ref/easyedatool_iso6_1blk.png)

## 1. 问题一：为什么原理图审查光耦能够通过（查因结论）

样本：从测试工程历史导出快照解析出的 `boards[3]` 上，`U18` 与 `U16`（`PC817X2NIP0F` / LCSC `C7437`）实测 **pin 2（LED 阴极）与 pin 3（光敏管发射极）同为 `GND`**，两侧参考地直接连通，电气隔离失效。

1. **规则集缺口**：`BUILTIN_RULES` 23 条覆盖复位、上下拉、NC、去耦、RC/LDO 参数、电压域、选型等，无一条检查光耦两侧地域关系；`光耦`/`optocoupler`/`PC817` 在规则代码中的命中仅在 PCB 侧文件。
2. **facts 四态协议把无货架件挡在 `Finding` 之外**：货架 `blocklib/parts.json` 共 109 条，`PC817`/`C7437` 检索 0 命中。L2-facts 规则对无资料件返回 `UNKNOWN`，由 `rules/unproven.py` 记为未证实项，不进 `Finding` 列表。
3. **退出码与 `completion.verdict` 口径**：
   - 普通 `review`：实测 `0 ERROR, 2 WARN, 7 INFO`，`U18` 名下 0 条，**退出码 0**；JSON 顶层只有 `summary`/`findings`/`power_paths`，**无 `completion` 字段**。代码在 `src/boardwise/cli.py:1677`：非空模型传 `"complete"` 给 `_exit_code_with_verdict`，基准码只看 `1 if counts["ERROR"] else 0`。
   - `checkup`：同一归档 exit 1、`completion.verdict="incomplete"`，但 `verdictWhy` 是 **112 条 `pcb-footprint-consistency` ERROR、23 颗缺手册未审（含 U14/U16/U18，理由「货架没有这颗料」）、2 条 warning 待分诊、空板覆盖、解析丢弃、PCB DRC 未运行**，**0 条指光耦共地**。干净基线下缺手册使 verdict 为 `incomplete`（exit 3）；补齐 facts 则 `complete`（exit 0）；`parts accept-unknown` 后上限 `complete-with-open-items`，**仍 exit 0**（`cli.py:1095-1114` 明确 `complete-with-open-items` 不抬退出码）。
4. **落图闸与文法缺口**：`draw apply` 新增 findings 闸（`cli.py:32547`、`:32625`）只比较 `run_review` 的 `Finding` 签名差集（`ERROR` 拦、`WARN` 无 `--force` 拦、`INFO` 不拦，`unproven` 不在集合内），且不读 `completion.verdict`；`verification` 只核对画布 == plan == 源 `CircuitSpec`。画图文法里只有反激专用 `flyback`（`engines/grammar/flyback.py:55-56`）拒绝「两地域并一网」，`mixed-island` 是 `ic-periphery` 策略子类，无此约束。
5. **受控实验（内存修改、跑完还原、未写盘）**：
   - 基线（`U18` pin2=pin3=`GND`）：该板 6 条 findings，`U18` 名下 0 条。
   - 变异 A（把 `U18` pin 3 改为独立 `SEC_GND`）：总 findings 仍 **6** 条，`diff=False`——引擎对共地与否**零区分**。
   - 阳性对照（把 `R18` 值改为 `999k`）：`R18` 上 `param-value-mpn-match` 从 **0 变 1**——引擎确实在正常跑，不是空跑。
   - 源头：`evidence/sch-parity-1220/modules/exact_run/inputs/opto/circuit.json` 是标着 `D1 synthetic` 的合成夹具，本身把 `U1.2` 与 `U1.3` 写进同一 `GND`。参考 `easyedatool` 对该共地输入的 ERC 也只报单脚线警告，**同样不查光耦共地**。

> 本次查因批遵守「挖洞与修复分批」，**未改 `src/boardwise/` 生产规则或编译器**。是否另开规则缺口批补「光耦两侧地域禁共网 / 光耦专用隔离谓词」及 `review` 退出码口径，请你裁定（见 §5）。

## 2. 问题二：参考项目 `easyedatool 0.3.1` vs boardwise 同题对比

两边吃**完全相同**的 6 件 14 脚隔离拓扑（输入端子 `J1` pin2 进 → `1k` 限流 → PC817 pin1 阳极、pin2 回 `PGND`；`VCC_5V` → `4.7k` 上拉 → 集电极 `OUT_SIG` → 输出端子 `J2.1`、滤波 `1nF` 与发射极 `J2.2` 回 `GND`），网名与引脚号逐一相同。

| 维度 | `easyedatool` 单岛 / 双块 | boardwise（V4 真机最终页） |
| --- | --- | --- |
| 速度与执行层 | 纯离线 Rust，单岛 `gen` 23 ms / 双块 `20 ms`，`render` PNG 38 ms；两次生成哈希相同 | 离线编译器 + bridge 驱活宿主落图保存回读（秒到分钟级，执行层不同不硬比 ms） |
| 器件间铜线 | **0 根直连铜线**，全靠短桩上的 **8 个线载标签**（`OUT_SIG` 一张图出现 4 次） | `IN_SIG`、`LED_A` 两段直线 + `OUT_SIG` 一条连续水平铜干线（2 个结点圆点分别接上拉与滤波），**0 个信号网络标签** |
| 布局信号流 | 单岛 `R1` 在 x=950（输出端子 `J2` x=830 之右）、`R2` 掉到第二行；双块第一行排成 `U1(190)—J1(470)—R1(590)` 倒序 | `J1(x90) → R15(x175) → U16(x285)` 左进右出一字排开；`R16` 上拉在上方接 `VCC_5V` 旗，`C8` 滤波在下方回 `GND`，`J2` 在最右端 |
| 光耦与地旗 | 合成方框写 `CAT/AN/EM/COL` 字母；`PGND` 与 `GND` 普通三横地分开（这点做对了） | EasyEDA 原生 `PC817X2NIP0F` 符号（二极管/发光箭头/三极管/隔离虚线齐全）；`PGND` 用圆地 `Ground-PGND` 全在左侧，`GND` 用三横地 `Ground-GND` 全在右侧，**字形 + 可见网名双区分** |
| 自带 ERC / lint | `0 致命 / 0 错误 / 1 警告`（`VCC_5V` 单引脚导线 `SHOWDANDLING`），**exit 1** | 官方 `draw lint`（含 L12 网表谓词）**`0E / 0W / 0I`，`skipped=[]`，exit 0**；跨铜域导线接触 0、全 14 脚 S-22 首段直出 |

客观总结：参考工具强在**极速、确定性、离线自包含、不拉跨隔离线、文字避让简单**；短板是**只画标签拼图不画串联铜线、布局不懂信号流、`VCC_5V` 表达触发自身 ERC 警告、简化方框损失图形语义**。boardwise 这次赢在**物理连接直观、功能流向清晰、原生符号与双地旗语义完整**，但这是「明确上游声明 + 最小受控微调」的结果，不是零声明裸自动泛化（见 §3 记账）。

## 3. 问题三：V4 最终隔离原理图与三关验收

### 位置与电路逻辑

- 工程：`test v4`；板：`Board5`（本次新建独立板）；原理图：`Schematic6`；页：`P1`（`pageUuid = 4b4a637a79066b0d`）。已 `save`，当前为宿主活动焦点页。
- 位号映射（源 `specId` → 落图位号）：`J1→J1`、`R1→R15`（`1k`）、`U1→U16`（`PC817`）、`R2→R16`（`4.7k`）、`C1→C8`（`1nF`）、`J2→J2`。
- 回路闭环：
  - 输入侧：`J1.2` → `IN_SIG` → `R15` → `LED_A` → `U16.1`（阳极）→ LED → `U16.2`（阴极）→ `PGND`（与 `J1.1` 一起回输入地）；`PGND` 挂 2 面圆地旗 + 可见 `PGND` 字。
  - 输出侧：`VCC_5V` 电源旗 → `R16` 上拉 → `OUT_SIG` 铜干线（连 `U16.4` 集电极、`C8.1` 滤波上端、`J2.1`）→ 光敏三极管 → `U16.3`（发射极）回 `GND`；`C8.2` 与 `J2.2` 同回 `GND`；`GND` 挂 3 面三横地旗 + 可见 `GND` 字。

### 三关读数

1. **自审闸**：官方 `draw compile` / `draw plan` / `draw apply`（无 `--force`）全部 `ok=True`；候选 0 `geometrySha256` 与离线基稿一致；回读值 `6/6` 相等；`verification.ok=True`（`live=[]`、`canvas=[]`）；`save.ok=True`。官方离线 `draw lint`（snapshot + 原生 SVG + part bodies + 网表）**exit 0、`0E/0W/0I`、`skipped=[]`**，L12 实跑 6 件/14 脚/6 网。
2. **逐脚连通与强隔离回验**：保存后重新导出 `.epro2`（留本地 `.tmp_pwrcal_1222/live_iso6/final_live_export.epro2`，不入库）经生产 `_parse_archive` 解析，**14/14 引脚 `partitionOK=True`** 且强地隔离；实时 Protel2 位号唯一（`J1,J2,R15,R16,C8,U16` 各 1 次），`PGND={J1.1,U16.2}`、`GND={C8.2,U16.3,J2.2}` 严格分离；原生 SVG `<polyline c_partid="wire">` 并查集独立复算：PGND 2 个本地铜域、GND 3 个本地铜域，**跨地共铜 0、跨组件导线接触 0、14 脚 S-22 全过、可见文字框重叠 0**；P44 指标 `path 505 / direct 505 / max excess 0`。
3. **视觉自审**：主代理逐岛自审 `self_audit.json` + 独立上下文子代理 `INDEPENDENT_VISUAL_REVIEW.md` 首行 **`VERDICT: PASS`**（独立复算 14/14 S-22、铜域与 3 项反向变异）。独立验收披露的 2 个非阻断保留项：① `VCC_5V` 自带字与自身旗框有 `11×0.5` 描边贴边（放大可读，判非阻断）；② `OUT_SIG` 岛内铜干线长 155 超出 S-19 `[统计]` 参考值 `~100`（岛内 4 脚节点拓扑所需，判可接受）。**独立签字后未再改动图纸。**

### 诚实记账与清理

- **不是零声明裸自动**：初稿是上游 `PresentationSpec` 显式声明（`userLocks` 座位、`flagShareGroups` 单脚地旗分组、`textPlacement="native-attr"`、`partTexts`、`labelPolicy.highFanout="wire"`）后的 `automatic` 编译，再叠加最小受守卫 `agent-adjusted` 修正（4 个水平地脚的 L 引线、地旗座位与重复线名 `valueVisible=False`）；**器件位置、信号铜线、结点圆点、器件文字均未手改**。微调前图 `native_base_auto.png` 与微调后 `native_final.png` 均已入库可对照。
- **变异验证**：回归测试 `tests/test_isolated_opto_1223.py` 钉住上述审计与 `VERDICT: PASS`；主代理做了 3 个文件级变异（`PGND` 混入 `U1.3`、SVG 加跨地铜桥、`lint` ERROR 计数改 1），实测先红并用 `cp` 备份 + SHA-256 核对还原后复绿（`mutation_results.json` 已跟踪）。
- **真机与工作区清理**：
  - 已删旧判废 `Board4` 页 `b1f689513a5a254b`（回读确认消失，留空壳 schematic `5ca9c2884117a8d1`）及更早 3 张错页；保留校准页 `P17` 并已恢复原 5 组件。
  - 已删 TALL 判废 worktree 与分支（原 tip `fa70e07b89ec607ab6024458d63e98d5c8eba239` 在此留档）。
  - 用户级持久环境变量 `BOARDWISE_WRITE_PROJECTS` 已清空并回读为空；`docs/bridge.md` §8 已原位补充「不设持久环境变量」说明，两份旧报告（`parity-sprint-1222/REPORT.md`、`pwr-vcc-profiles-1222/REPORT.md`）已原位更正共地图判废结论。
  - 后台 bridge daemon（端口 61190，连 `/test v4`）**有意保留运行**，方便你明早打开 GUI 直接看 `Board5`；仓库根一些历史测试残留未跟踪目录/文件（如 `gap68-*`、`q2c-*`、`tmp*`）未做任何直删、未入 git。

## 4. `0.6.9-rc.1` 本地预览候选（L2 结果待回填）

- **版本钉同步**：`pyproject.toml`、`src/boardwise/__init__.py`、`package.json`、`dsh-plugin/package.json`、`dsh-plugin/package-lock.json`、`dsh-plugin/README.md`、`rust/Cargo.toml`、`rust/Cargo.lock` 全部对齐 `0.6.9-rc.1`（Connector 保持 `0.6.4`，符合 minor 对齐规则）。`docs/roadmap.md` 与 `tasks/review-line.md` 指向最新正式版 `v0.6.8` 的钉**未动**。
- **本地构建产物（磁盘保留，不入 git）**：
  - `packaging/out/boardwise.exe`：19,335,068 B，SHA-256 `a02f7ad66b394b0679da8192979c78c7d8993e8f0a8bced3bca5ab782a137b81`（构建内置保密扫描 563 个 exe 压缩流全过；本地 `TEMP/TMP` 下 `--version` 退出 0 输出 `boardwise 0.6.9-rc.1`）。
  - `dsh-plugin/boardwise-dsh-0.6.9-rc.1.tgz`：169,311 B，SHA-256 `46ff068709f81b834929ed743b29fc40bc48d89d8f417a4b68077857291a1daf`（51 个包内文件）。
  - `connector/boardwise-connector-0.6.4.eext`：118,516 B，SHA-256 `c64a8f269bf224afeb5a600488a6074ec6f60ef72886e60e28ad461bc8d043e2`（含 `dist/index.js` 536,289 B，SHA-256 `9394b7a6…`）。
  - 内嵌 Rust `boardwise-cli.exe`（`0.6.9-rc.1`）：3,358,720 B，SHA-256 `236272336d8c85966f7d8c8a5a536399744c046deaf22fff23523c424236825a`。
- **L2 发布检查**：`官方 `tools/release_check.py release` **一次通过**：轮次 `release-0b1f1ea224`，`status="passed"`，总耗时 `129.68 s`，`pending=[]`；pytest（9 个文件含自动追加的 `test_repo_hygiene.py`，`-n 0`）`189 passed, 1 skipped`、0 失败、0 未证实（exit 0，`55.71 s`）；connector `test`（`5.08 s`）/`typecheck`（`1.01 s`）、dsh `typecheck`（`0.66 s`）/`test`（`2.39 s`，`378 passed | 1 skipped`）/`build`（`0.96 s`）、rust `cargo fmt --check`（`1.25 s`）/`clippy -- -D warnings`（`3.09 s`）/`cargo test --workspace`（`55.69 s`）、3 个附件保密扫描+SHA-256 核对（`3.83 s`）**全部 exit 0**；跑前 `preflight` 亦 exit 0；L2 后 3 个二进制附件 SHA-256 复算与计划完全一致。详见 `docs/releases/v0.6.9-rc.1-verification.md`。`
- **边界披露**：`L4 未通过`（既有基线 8/14，未重跑独立召回评测）；光耦共地审查盲区在本候选仍存在（已写进 `v0.6.9-rc.1.md` 验收边界，避免用户误把审查通过当隔离合格）；PyInstaller 解包与 MSVC 链接在本机受限用户 Temp 下需把子进程 `TEMP/TMP` 指到仓库内可写目录（已写入验证记录）。

## 5. 等你点头后才执行的远端命令（我没有执行）

以下命令**均未运行**。确认要发预览版时，按顺序执行：

```powershell
# 1. 推送本地 main（当前领先 origin/main 的提交数以 git rev-list --count origin/main..HEAD 实测为准）
git push origin main

# 2. 准备名为 VERIFICATION.md 的发布附件（发布说明内嵌链接指向该文件名）
New-Item -ItemType Directory -Force .tmp_release_v069rc1 | Out-Null
Copy-Item docs/releases/v0.6.9-rc.1-verification.md .tmp_release_v069rc1/VERIFICATION.md

# 3. 创建预发布 Release 并上传 3 个二进制附件 + VERIFICATION.md
gh release create v0.6.9-rc.1 --prerelease --title "Boardwise v0.6.9-rc.1" --notes-file docs/releases/v0.6.9-rc.1.md packaging/out/boardwise.exe dsh-plugin/boardwise-dsh-0.6.9-rc.1.tgz connector/boardwise-connector-0.6.4.eext .tmp_release_v069rc1/VERIFICATION.md
```

> 若你希望标签与本地 commit 严格对应，建议先打标签或确认 `gh release create` 默认从远端 `main` 最新提交（即步骤 1 推上去的提交）创建 tag `v0.6.9-rc.1`；`gh release create` 在未传 `--target` 时默认取远端默认分支 HEAD。

## 6. 需要你裁定的后续项

1. **是否批准上面的 `git push origin main` 与 `gh release create v0.6.9-rc.1 --prerelease ...`**（以及是否把 `0.6.9-rc.1` 作为 GitHub 预发布而非正式 Latest；`--prerelease` 会自动标为 Pre-release，不影响 `v0.6.8` 正式版地位）。
2. **是否另开「光耦隔离审查规则」修复批**（按挖洞/修复分批纪律，本次只查因未改规则）：最小方案建议两条——① 新增光耦识别（按已确认 MPN/封装或显式声明）与「两侧参考地域禁同网」的原理图规则，命中即产 `ERROR` 级 `Finding`，使普通 `review` exit 1、`draw apply` 自动拦截、`checkup` 在 `verdictWhy` 点名共地；② 无货架 facts 的光耦型号不能仅凭 `accept-unknown` 豁免隔离共网检查（结构拓扑检查本就不该依赖货架电容/供电 facts）。是否同时调整普通 `review` JSON 输出 `completion` 段，请一并裁定。
