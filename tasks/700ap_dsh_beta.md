# 700AP —— 本地 DSH beta 记录（0.6.5-beta.700an.2，未发布）

> 本文件只记账：**本机安装、独立后端、实测读数、能力边界**。它不是发布说明，也不把
> `draw compile ok=true` 写成视觉通过。完整安装记录与逐次日志在
> [`outputs/beta/700an-20261205/INSTALL.md`](../outputs/beta/700an-20261205/INSTALL.md)。

## 1. 装的是什么

- 包：`boardwise-dsh-0.6.5-beta.700an.2.tgz`（149742 B），SHA-256
  `2A6BF8A8EC456AD6AAD10912BADB5EFA45B8F603B6B1B8645B9047323B40D5C4`。
- profile：`desktop`；`plugin_manager install_bundle` 返回 `application=applied`，
  bundle 列表复核 `enabled=true / installed=true / version=0.6.5-beta.700an.2`。
- 源树基线：HEAD `d2626046347fd7dd2874c131c0236ef1793886f6` + 当前未提交工作树。
  **未 commit、未 push**，也没有改仓库的 `dsh-plugin/package.json`、根 shim 或 `pyproject.toml`
  （所以仓库里的包版本仍是 `0.6.5`，beta 版本只能按 tgz 名字与安装记录读）。

## 2. 后端不是旧 exe

- 独立后端 `outputs/beta/700an-20261205/backend/Scripts/python.exe`：报 `boardwise 0.6.5`、
  connector bundle `0.6.4`，由 `source/` 快照装进独立 venv。
- 插件在真实安装路径下**固定调用它**，不读取 PATH 上冻结的 `boardwise 0.6.3`，也不改 DSH
  进程环境变量。这是**部署适配**：工具面仍原样返回 CLI 写出的完整 `--json` 文件，
  TypeScript 不做候选/发现/严重级/结论判断。
- 安装版的 JSON 传输与默认 plan/out 落在工作区 `E:/boardwise/.tmp_boardwise_dsh`
  （Python 沙箱写不了系统 `%TEMP%`）；源码测试仍用系统临时目录。

## 3. 实测读数

| 项 | 读数 |
|---|---|
| `npm run typecheck` / `npm run build` | 通过 |
| `npm test` | 15 files，**279 passed / 1 skipped** |
| 真实 DSH `boardwise_draw_compile` | 完整 JSON，`ok=true`，2 个 RC 候选，命令行指向独立后端 |
| 真实 DSH `boardwise_draw_plan` | `ok=true / outcome=planned / exitCode=0`，默认输出落在工作区临时目录 |
| 真实 DSH 对旧坏 RC 输入 | `ok=false / pages=[]`，具名拒绝 `presentationSpec.flow[filter->divider]` |
| 离线 draw smoke（beta 后端） | 一轮外层计时约 2.056 s（含 Node/npm/多步工具，不等于单次编译） |

**RC 后端 `draw compile` 计时**（输入：`evidence/700an/rc-single.circuit.json` +
`rc-single.presentation.json` + `evidence/700am-image/rc.profiles.json`；4 器件、单岛、
页框 `0,0,1170,825`）：

| Run | 秒 | ok | pages | 首选几何 SHA-256 |
|---:|---:|---|---:|---|
| 1 | 0.418 | true | 2 | `ab9147fb…beb836` |
| 2 | 0.442 | true | 2 | 同上 |
| 3 | 0.425 | true | 2 | 同上 |

均值 **0.428 s**、最小 0.418 s、最大 0.442 s；逐次读数在
[`performance.json`](../outputs/beta/700an-20261205/performance.json)，日志 `perf-run-1..3.log`。

## 4. 边界（写死，别外推）

1. **不是发布**：没有版本 bump、没有 tag/Release、没有正式发布说明；这是本机 desktop
   profile 的安装，**不是可迁移包**，别的机器不能照这份记录当成品用。
2. **性能只限这一个输入**：4 器件单岛 RC 的 `draw compile` **后端墙钟**，不含聊天、模型推理
   和 DSH 工具调度；不能外推为整板、多岛或真实 `draw apply` 的性能。
3. **compile ok 不是视觉通过**：同一 RC 候选的 700AO 缺口（内部网误发 port 标签、FILT 断头
   标签、C1 引脚不直出）仍未关闭；本次**未 apply、未落画布、未写真机、未宣称合格交付**。
4. **插件内闸的读数只证明该闸生效**：旧坏 RC 被拒说明 700AN 的编译前拒绝在插件路径上运行，
   不等于跨岛零铜的视觉/真机验收。
