# 交接记忆 —— 换 harness / 开新会话先读这份

> **2026-11-30 重写。** 旧版 863 行里有三块已经过时：`§0 历史状态通告（2026-11-16）`、
> `§3.0 0.6.x 与发布流水（2026-11-10 及更早）`、`§3.1 审查线 issue 状态（2026-10）`。
> 它们连同逐日读数一并删除，只值一句「去哪查」：
> `PROGRESS.md`（流水账，**只 grep 不从头读**）、`tasks/TASKMAP.md`（按编号查）、
> `evidence/<批号>/`（长期依据）、`outputs/hole6xx/TRIAGE.md`（洞表原文）。
> 删除前的整份备份在 `.tmp_handoff/handoff.before.md`（本地、未跟踪）。

## 项目大致内容

- 一句话：boardwise 是立创 EDA Pro（EasyEDA Pro）的 AI harness —— 离线设计审查、把发现画回画布、
  从一条 finding 生成并执行局部修改、经本机 bridge 读写活着的编辑器。
- 稳定件三份：[`docs/roadmap.md`](roadmap.md)（当前在哪、版本骨架、五个方向、绘制主线验收锚）、
  [`docs/product-boundary.md`](product-boundary.md)（硬边界、撞车区、独有区）、
  [`tasks/TASKMAP.md`](../tasks/TASKMAP.md)（任务全图，按编号查，不按时间查）。
- 五条能力：① 离线审查（自有规则 + 主机 ERC/DRC + 数据手册闸）② 审查发现画回画布
  ③ 从一条 finding 生成并执行局部修改 ④ 经本机 bridge 读写**活着的**编辑器
  ⑤ 原理图自动绘制（`draw compile → plan → apply → lint`）。
- 仓库 `E:\boardwise`，分支 `main`；GitHub 旧址 `xianyuyijinban/boardwise` **已重定向**到
  `XiangyuYue/boardwise`（`origin` 仍写旧名，要不要改 URL 待岳定）。Python 一律用仓库自己的
  `.venv/Scripts/python.exe`；桥 daemon 默认 `127.0.0.1:61190`。

## 当前状态（2026-11-30 核对）

- **HEAD `be8dc75`，与 `origin/main` 同步**（`342d512..be8dc75`，今天 7 笔已推）。远端仍回
  `This repository moved` 重定向，推送照常成功。
- **今天做完的两件事**（岳 2026-11-30 的两条指令）：
  1. **`636B-02` 删掉**：`core/archipelago.py` 的 `derive_archipelago_ports` 零生产读者，四输入
     等价探针与 `islandlayout.island_subgraphs` 投影逐岛逐网全等；测试改钉投影，`test_690` 的表
     加了「表 ≡ `__all__` − 错误类」自检（`9a41a58`）。
  2. **639 / 640 / 643 的共享半段 18 条**：`core/{connection,netpath,measure,livepath,interconnect,model}.py`
     全部修完（`cb40726`/`8295167`/`46782db`/`31a1a07`/`a34fb34`）。病根一句话：**把「读不出」
     折成「0 / 没有」，于是 `INDETERMINATE` 被洗成干净的 `NOT_PROVEN`**；或把「声明自相矛盾」
     当「声明说了算」（静默删铜）。
  3. 顺手修了一条 691 留下的回归（`be8dc75`）：全目录闸抓到 `test_145d` 14 红，夹具恒声明两件而
     layout 只放一件；只改夹具，`drawapply.py` 与 HEAD 逐字节一致。
  4. **本线域收尾三笔**（2026-11-30 下午）：`633A-06` 禁地判据下沉到物件级（`882e893`）、
     `636A-03` 残留半条把三个 packing kind 接进具名表（`21e87b8`）、`632A-05` 补 S-01 的四种写法
     对照（`761aaa0`）。**放置线的洞到此收口**，剩下三条要扩模型（见下）。
- **逐批读数与行为变化声明**：`evidence/FIXLINE/WAVE-639.md`；总账 `evidence/FIXLINE/README.md`
  （§1 已签收、§3 仍开、§6.2 全目录闸）；交付报告 `evidence/FIXLINE/DELIVERY.md` §F–I。
- **全目录闸（2026-11-30）**：`23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`（24:37）。
  **27 红逐条回勾后与 2026-11-30 这批无关**（把本轮 7 个源文件临时换回 HEAD 版再跑，读数一致）：
  其中 14 条是 691 的回归已由 691b 修掉（单跑绿），其余 13 条归别条线或环境
  （`pcbreview.py`/`cli.py`/`dsh-plugin/` 的未提交改动、posix 执行位在 Windows、`test_perf02a`、
  `test_534`）。**691b 之后没有再跑第二遍全量**——这是未验收项。
- **工作树是混合的**：`src/boardwise/cli.py`、`engines/pcbreview.py`、`parsers/epru.py`、
  `contracts/*.json`、`docs/{circuit-semantics,handoff}.md`、`dsh-plugin/*`、`tests/test_540*`、
  `test_owner_rules.py`、`tools/cli_contract.py` 等**不是本线的**，未提交也未推送。
  不要 `git restore`、不要整树提交、不要把它们当既存红去陪跑。

## 三条线现在在哪

| 线 | 当前落点 | 入口 |
|---|---|---|
| **审查线** | 实板反馈修复循环；GitHub issue 由提出人自己关，我们只 comment「待验证」 | [`tasks/review-line.md`](../tasks/review-line.md) |
| **绘制线** | 挖洞 + 修洞两条腿；洞表在 `outputs/hole6xx/TRIAGE.md`，修复账在 `evidence/FIXLINE/` | [`tasks/draw-line.md`](../tasks/draw-line.md) |
| **插件线** | `dsh-plugin/` 与外部版本同号（0.6.x）；TS 侧不实现任何审查逻辑 | `dsh-plugin/README.md` |
| **迁移线** | Kimi Code → dsh；方案在仓库外 `C:\Users\xiangyu\.kbw-dsh-migration\migration-to-dsh.md` | 本文件 §还没定的 |

版本骨架见 [`docs/roadmap.md`](roadmap.md)：0.6.1 已于 2026-11-10 发布（tag `9ffeb3b`），
daemon/connector 只要求 major.minor 系列同步、补丁号独立。

## 下一件该做的事（按线，2026-11-30 现状）

**绘制/修复线**
1. **本线域的洞已收口（2026-11-30 核实）**。`636A-03`（`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、
   `633A-06`（`882e893`）、`632A-05`（`761aaa0`），以及 `634A-01/02/05/07`、`635A-01`、`633A-04`、
   `642A-02`、`632A-02`、`645-B-04` —— 逐条到 HEAD 上验过，**全部已修**（每条的文件:行或提交在
   `evidence/FIXLINE/`）。**别再拿旧清单开工。**
2. **只剩两条要扩模型，需岳点头**：
   - `628A-02`：母线仍按 net-id 序被辅助绕组抢；真判要「同绕组配对」判据，而 `CircuitSpec`
     不记绕组分界 ⇒ 要扩 shared 合同（走集成锁），不是一批能扫掉的。
   - `626A-03`：`ROLES` 词表未扩（「无角色可绑」的披露已加，`f13c0ac`/`4ca243d`）；真修会改图。
3. **`H639B-2` 的 `straight` 半条**：今天的 `TrackSegment` 没有这个字段（ARC 记录不进图），
   要做先扩 parser/geometry。
4. **10 条 `review` 域的洞（`643A-1…9`、`640A-N2`）不归本线**——岳 2026-11-30 明示「审查线有人做」。
4. 改 `drawcompiler.py` / `pagecompiler.py` 之后**必须重录引擎证据**（命令见 §怎么干活）。

**共享平台**：改动一律走 [`tasks/shared-platform.md`](../tasks/shared-platform.md) 的集成锁——
单独成批、写清调用方与回退、至少验证两个消费者的等价性。

## 先读哪几份（入口路由）

| 什么时候 | 读哪份 |
|---|---|
| 动手之前（任何一次） | [`AGENTS.md`](../AGENTS.md)——红线 + 项目地图；**dsh 原生自动读它** |
| 审查 SOP（何时加载 / 闭环 / R1–R3 / 坑表 / 命令面） | `.kimi-code/skills/boardwise/SKILL.md` 与 `.agents/skills/boardwise/SKILL.md`，**逐字节相同的两份**，`test_doc_claims` 盯着 |
| 绘制线专项裁决（分岛/合岛、成对支路、机器闸与视觉闸分工） | 同目录的 `boardwise-draw/SKILL.md`（也是两份同步） |
| 现在在哪 / 版本骨架 / 方向 | [`docs/roadmap.md`](roadmap.md)（**稳定层**） |
| 做什么、不做什么 | [`docs/product-boundary.md`](product-boundary.md) |
| **V3 / V4 边界（唯一口径）** | [`docs/v3-v4-boundary.md`](v3-v4-boundary.md) |
| 任务全图（编号 / 状态 / 证据） | [`tasks/TASKMAP.md`](../tasks/TASKMAP.md) |
| 下一版排期 | [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md) |
| 查历史细节 | `PROGRESS.md`——**不要从头读**，只在需要时 grep |

深水区各自的权威件：审查操作细节 [`docs/review-sop.md`](review-sop.md)｜画法
[`docs/draw.md`](draw.md)｜桥协议全表 [`docs/bridge.md`](bridge.md)｜真机坑全表
[`docs/pits.md`](pits.md)｜测试与保密闸地图 [`docs/testing-doctrine.md`](testing-doctrine.md)｜
画法风格规格 [`docs/schematic-style-spec.md`](schematic-style-spec.md)。

## 铁律索引（为什么、怎么做都在权威件里，这里只指路）

| 铁律 | 权威件 |
|---|---|
| 不动 git（commit/add/checkout/restore/push 逐次经岳点头）；**删除一律进回收站**（禁 `rm`/`rm -f`/`unlink`，临时目录/变异备份也没有例外） | `AGENTS.md` §红线；SKILL.md §7（Windows 原生通道写法） |
| 真机写操作前：**R1 身份判定**（`doc.list` 焦点工程名与任务书**逐字一致**）/ **R2 事故申报**（证据不足只许报「异常待裁」）/ **R3 找不到 ≠ 已清** | SKILL.md §4；`tasks/012-basic-experience.md` |
| 只碰任务书**逐字点名**的测试工程；真实工程是禁地（`CH340G.eprj2` 等一律不许写） | SKILL.md §4 |
| 工程容器文件（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）**永不入库**，派生副本同罪 | SKILL.md §4 R4；`tools/check_repo_hygiene.py` |
| 公开产物里公司板只用 `PCB1/PCB2/PCB3` 匿名代号 | SKILL.md §4 R4b |
| **绘图交付三关**：`ok=True` 自审闸 → 连通回验 → 视觉自审，缺一关不许端 | `docs/schematic-style-spec.md`；`boardwise-draw/SKILL.md` |
| 文档里 load-bearing 的声明必须**机器可验**（文案不许跑赢数据） | SKILL.md §7；`tests/test_doc_claims.py` |
| 发布闸三闸（挖洞 swarm / 上机 / 实测）缺一不发；何时发由岳定 | `docs/testing-doctrine.md` §发布闸；`docs/roadmap.md` §1 |
| 新增 bridge 动作三处同步（`protocol.py` 目录 + connector handler + `docs/bridge.md` §4） | SKILL.md §7 |

## 怎么干活

**四线（全绿才交卷）**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q -n 6 --dist loadfile --basetemp=.tmp_pt_home
cd connector && npm test && npm run typecheck
cd dsh-plugin && npm run typecheck && npm test && npm run build
cd rust && cargo fmt --check && cargo clippy -- -D warnings && cargo test
```

- `--basetemp` 一个字都不能省（Windows 上否则汇总行被吞、假 exit 1）；单 run 上限 6——
  `-n auto` 打满主机被岳叫停过，`--dist load` 会把同文件的测试对拆到不同 worker；
  多前场并行时各用各的 `.tmp_pt_<批名>`。
- **日常小批不跑全量**：按任务书跑受影响测试 + 变异；全量与真机只在集成点/发布验收跑，
  且先算影响面。**闸的范围按调用图算，不按「本批改了哪些文件」算**——2026-11-30 的教训：
  固定 149 文件子集漏掉了 `test_145d`，691 的行为改动因此一直没被发现。
- **引擎证据三连**（改 `drawcompiler.py`/`placement.py`/`pagecompiler.py` 之后）：
  `evidence/548P126/replay/replay.py` → `.tmp_631b/refresh_provenance.py` →
  `test_620a_replay_engine_current` + `test_618_p126_provenance`（应 7 passed）。
- **在 dsh 里跑测试**：pwsh 工具给子进程套受限令牌 ⇒ basetemp 只能落工作区；
  `BOARDWISE_HOME=<工作区内路径>` 可救进程闸的槽文件；`tests/test_193_secrecy_hooks.py`
  在本机会转 skip（环境红，不是代码回归）。
- **子代理纪律**：一批一个缺口 / 一个文件域，串行小批，半小时内交卷；整机全量并发槽只有 2；
  探针单进程；长命令带 timeout；交卷前收干净自己起的 daemon 与后台任务。
  派单必须写全六节（前因后果 / 树状态 / 文件域与禁触 / 交付与变异 / 纪律红线 / 预算与格式）。
- **证据与目录惯例**：长期依据 `evidence/<批号>/`，可重跑产物 `outputs/review/<批号>/`，
  一次性探针 `.tmp_<批号>/`，pytest 用独立 `.tmp_pt_<批号>`；`evidence/`、`outputs/`、
  `.tmp_*` 默认 gitignore，**未跟踪/ignored 不等于可回收**。
- **变异验证 ≥2**：`cp` 备份 + `sha256` 还原，**禁用 `git checkout --`/`git restore`**（它拉回
  HEAD，会把别人未提交的改动整个冲掉）；append 落盘后立刻 `grep -c` 独立计数防双执行。

## 还没定的（换会话 / 换 harness 时别自作主张）

- **E: 盘三项待岳拍板**：`E:\boardwise-sources-backup-20261015`（21MB，与 `blocklib/sources/`
  逐字节冗余）、两个 mirror（10-15 历史清洗前旧历史的**唯一**副本，共 85MB）、11 个注册旧实验
  worktree（约 1.2GB，均有未提交或独有证据）。**当前无安全回收项**，逐批归档裁定，
  不按旧写法直接 `git worktree remove`。
- **迁移方案 §5 的 Q1–Q14 全部待岳裁**：主代理载体（Web / Desktop / headless）、`DSH_HOME`
  要不要做一次性 pnpm 重链、子代理模型接不接第三方网关、cron 怎么接、阶段 2 做哪几个 layer。
  方案里的【推断】不是裁决。
- **地网旗标降级的电源类问题待岳裁**：`_label_fallback` 现在只对 gnd 类改旗标；power 类
  （如 `HVDC`/`SEC_12V`）仍按 520E 落网络标签——岳的 520E 与 530A 两条裁定在这里冲突。
- **`origin` 的 URL 是不是改成 `XiangyuYue/boardwise`**：旧地址仍重定向，改了更干净，但这是
  仓库级改动，等岳发话。
- **版本**：`v0.6.1` 已发；`v0.6.x` 起做 V4 适配。发版节奏与阻塞项见
  `docs/roadmap.md` 与 `tasks/SCHEDULE.md`，别在这里抄第二份。
