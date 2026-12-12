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
