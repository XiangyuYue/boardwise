# 官方 LCEDA CLI 只读验收摘要

以下是宿主 4.1.123 的历史实测，供克隆仓库核对文档与命令合同。原始工程、进程日志、网表、图片和 ZIP 仅在本机保存；离线测试不是实机重跑。调用顺序及参数见[审查 SOP](../docs/review-sop.md)。

## 2026-12-07：分开记录不同页和不同时间的结果

正常完整性目录启动后，`boardwise_lceda_status` 返回 `runtimeVerified=true`，`boardwise_lceda_preflight` 返回 `coverage.complete=true`。Low 完整性目录的日志写入失败不能当作宿主无发现。

| 范围 | 原生读数 |
|---|---|
| 直接 CLI 原理图页 | 26 条 warn，`state=failed` |
| 真实 DSH 另一原理图页 | `boardwise_lceda_drc` 返回 0 项，仅限该页 |
| PCB cached | `PCB_Drc.getDrcResult` 返回 1 条 Import Changes / Netlist Error |
| 同一 PCB fresh + groups | `PCB_Drc.checkDetailed` 返回 0 项，保留各自的 `checkedAt` |
| `boardwise_lceda_netlist` | Protel2 38,563 B / 2,792 行，43 器件段、40 网络段 |
| `boardwise_lceda_render` | 单 PNG 281,796 B / 1191×846，目检非空 |
| `boardwise_review_official_evidence` | 原理图 DRC 合并至 `report.officialCli`；CLI 4,457 B、DSH 4,458 B，`verifiedAgainstReport=true` |

当日共 23 个 DSH 工具；该总数不是现行合同。`boardwise_review_read` 以 `section=officialCli` 回读。
此次合并只包含 DRC，网表和图像是独立采集。`VERDICT_FIELDS_CHANGED=[]`，报告仍为 `incomplete`、76 项 ERROR、`mayClaimPassed:false`。读取完整而退出 0 不表示通过整板审查。

## 2026-12-09 至 12-12：网表迁移与多页选图

- 12 月 9 日，[网表迁移](lceda_cli_netlist_file.md)用 `SCH_ManufactureData.getNetlistFile` 取得 47,399 B Protel2。12 月 12 日另一次验证为 35,577 B / 2,475 行，原理图 DRC 20 条 warn。不同运行不拼成一次快照。
- 12 月 12 日，旧适配器拒收多页 ZIP，随后经[选图验证](lceda_cli_render_zip.md)确认 `schematic-page-name-and-index/v1` 凭焦点 UUID、完整目录对应的页名与页序选出 P16（7/7）：ZIP 878,361 B，PNG 148,377 B / 1191×846。用户对照独立渲染与器件回读，确认不是相邻页。该结果不代表按 ZIP 成员位置猜页可行。

## 2026-12-12：render 并入报告的真实 CLI 与 DSH 闭环

- P1 离线实现覆盖显式 `channel=render`、PNG 独占写/回读、报告 artifact 引用和 Base64 不发布；
  Python 聚焦 **442 passed**、DSH **94 passed**，四项主代理变异均先红后 cp+SHA 恢复。详见
  [P1 离线证据](../evidence/lceda-cli-review-render/P1-OFFLINE.md)。
- P2 真实 CLI 与真实 DSH 均已在同一 `test V4` project/page 完成 `channel=render`：两次 PNG
  均为 148,377 B、SHA-256 `974bc5fa…f855`，与独立同页渲染一致。CLI capture 哈希前缀
  `9b9ca0f59a18c7fb`，DSH capture 哈希前缀 `d89fcd33771e1074`；时间戳不同，不拼成一次快照。
- 真实 DSH 实际调用了 `boardwise_lceda_status`（runtimeVerified=true）和
  `boardwise_review_official_evidence`（exitCode=0、complete=true、verifiedAgainstReport=true）。
  两次合并均 `nonOfficialChanged=[]`，旧 DRC 保留、render 不进 DRC byMode，报告仍
  `incomplete` / 76 ERROR。详见[真实 CLI](../evidence/lceda-cli-review-render/P2-CLI.md)与
  [真实 DSH](../evidence/lceda-cli-review-render/P2-DSH.md)。
- 本机隔离包为 `0.6.6-beta.p1render.1`，未发布。只有 LCEDA 工具走当前工作树；原 0.6.6
  `review_read` 投影不算 P1 artifactFile 的 DSH 同源验收。未做最终 finalize；其他页/布局、
  多板、CBB、逐脚与发布验收仍未覆盖。P3a/P3b 见下节。

## 2026-12-12 至 12-13：P3 传输边界与真实 bridge 回退

- P3a 生产零改动，新增 Python 9 例、DSH 5 例。主代理复跑 Python **231 passed**、DSH
  **58 passed / 1 skipped**，typecheck 通过；两项独立变异分别 3 failed/6 passed 与
  1 failed/4 passed，cp+SHA 恢复。真实 OS 子进程穿过 8,515,639 B / 8,542,278 B，
  Python 全文哈希与 DSH 总量/截断披露/文件完整回读均成立。**真实宿主 >8 MiB 未实测**。
  证据：[CODER](../evidence/lceda-cli-large-response/CODER.md)、[主代理验收](../evidence/lceda-cli-large-response/MAIN-ACCEPTANCE.md)。
- P3b 真实 DSH 先复现检查点拒绝，再以 `stage=initial` 获得 Session receipt `seq=1461`，
  随后显式 `boardwise_review_evidence` exit 0：9 页原理图 + 3 PCB，capture.ok=true、
  verifiedAgainstReport=true、焦点恢复 P16。合并前后顶层只有 `evidence` 改变，findings、
  model、DRC、officialCli 和 verdict 不变；仍 incomplete / 99 ERROR，datasheets unavailable。
  证据：[REAL-DSH](../evidence/lceda-cli-bridge-fallback/REAL-DSH.md)。
- 两次 stage finalize 失败（266→2 个摘要问题）保留在证据中；最终通过依靠诚实填写
  review-summary 和 needs-manual，不改 findings/verdict。bridge 合入后未把 initial receipt
  冒充最终交付，也未签最终 receipt。

## 2026-12-13：P4 的 701–706 串行集成与四线

- 701–706 近零孔主体已在 HEAD，未重写；701 Python **350**、702–705 **613**、706 近零孔
  **324 passed / 1 skipped**。706 视图补丁按 11 hunk 落地，先红 5/12 → 17/17、邻域 165/1；
  主代理两项变异 4/13 与 2/15，恢复后 17/17，706 留档 80 findings 与 incomplete/3 不变。
- 全量 Python **211 failed / 15986 passed / 21 skipped / 1 xfailed**；connector **983**；
  DSH **360 passed / 8 failed / 1 skipped**（typecheck/build 通过）；Rust **392/4 ignored**。
  Python 207 个红来自旧 Rust 0.6.5 二进制与包 0.6.6，另 4 个为绘制引擎/工具面/POSIX；
  DSH 8 红归绘制 workflow 注册/gate。本批没有新红，但未全绿、未发布；详见
  [INTEGRATION](../evidence/lceda-cli-p3p4/INTEGRATION.md)。
- [调用面与兼容矩阵](../evidence/lceda-cli-p3p4/integration-matrix.md)、[706 视图主代理验收](../evidence/lceda-cli-p3p4/706-view-main.md)。
