# 068Q2b　指定焊盘、过孔有效层与实际填充

2026-12-14 已完成本批工作树验收。[对照报告](../outputs/review/068q2b/final-1/report.html) · [完整离线包](../outputs/review/068q2b/068Q2b-evidence.zip) · [Q3 开发集对比](../outputs/review/068q2b/q3-after/report.html)

| 对照 | 补充查询结果 | 依据 |
| --- | --- | --- |
| `reach`、`skip_other` | 计入填充才同岛，依赖过孔 | 两枚过孔均能到达有实际填充的 15 层 |
| `same` | 计入填充才同岛，无须过孔 | V1 排除 15 层，改用顶层填充，移除全部过孔仍同岛 |
| `track` | 无须填充，依赖过孔 | 15 层走线桥接两枚过孔 |
| `skip`、`track_skip` | 未证实 | V1 排除 15 层后，填充和走线都无法证明同岛 |
| `outer`、`unknown` | 未证实，原判定仍为 `INDETERMINATE` | 分别声明排除外层和不存在的层。两次均剔除 V1，保留异常声明 |
| `no_phys`、`region`、`short` | 未证实 | 分别缺物理层、只有区域声明、实际填充未触及 V1 |

## 1　问题与基线

[Q2a](review_quality_068q2a.md) 只在已选几何上比较铜岛。[预检](../outputs/review/068q2b/preflight/summary.json)中，V1 声明排除底层 2 或未知层 99 时，原 `pcb net-path` 均返回 `INDETERMINATE`，探索性铜岛对照却均返回 `fill_dependent`。间距计算保留有疑问的铜，连通证明若直接沿用它，就会误证。11 组原命令有 8 组 `NOT_PROVEN`、2 组 `INDETERMINATE`、1 组 `CONNECTED`。

## 2　工作树与边界

从 `main` 的 `5c572a4c` 混合工作树开始。修改前逐文件保存副本与 SHA-256，记录在 `.tmp_068q2b/before/` 和 `evidence/068q2b/`。复用原解析器、物理叠层、过孔有效层和铜岛测量。保留 Q2a 导入入口与原对照语义。Q3 只重跑开发集，留出集继续封存。

## 3　文件范围和接口

审查线在 `core/pcbreturn.py` 提供只读判定，`pcb_netpath.py` 和 `commands/assembly.py` 只接线，更新精确 CLI 快照、模块归属和相应守卫。新增 `tools/review_quality_068_span*.py`、`tests/test_068q2b*.py` 和本批报告。共享几何、解析器、主路径算法、旧样本、DSH 和发布件保持原状。

```powershell
.venv/Scripts/python.exe -m boardwise.cli pcb net-path outputs/review/068q2b/final-1/inputs/pcb_span_reach.epro2 --from J1.1 --to J2.1 --return-evidence
```

显式开启时，在原查询 JSON 中附加 `returnEvidence`，独立版本为 `boardwise.pcbReturnEvidence/1`。原判定、路径、缺证、退出码均保留。`independent` 指移除实际填充仍同岛，`fill_dependent` 指只在加入实际填充后同岛，`not_proven` 指未证实。`viaDependent` 表示从已证明同岛的视图移除全部过孔后是否失去同岛证据，未证实时为 `null`。只说明本次可用几何中的依赖关系，不推断实际电流、阻抗或断路。对多层焊盘，不经过过孔也可能跨层。

示例实测退出码为 `2`，原判定为 `NOT_PROVEN`，补充证据为 `fill_dependent` 且 `viaDependent=true`。自动化调用应分别读取两种结论。输入端点或选板有歧义时保持原拒绝。`physicalLayers` 和 `vias[].layers` 按物理层序排列，`excluded` 保留排除声明，`fillLayers` 列可测实际填充层，`gaps` 记录剔除原因。仅采信明确标记 `THROUGH` 的通孔。无法确认的孔型、未核实的物理叠层和直接焊盘接触过孔均保守处理，可能少证。`withoutVias` 保存复测的铜岛成员。此项测量会额外计算铜岛，未在大板上评估开销。常规 `checkup` 未自动启用。

## 4　兼容矩阵和负对照

| 维度 | 正例 | 反例与要求 |
| --- | --- | --- |
| 原生合成 `.epro2`，GND 两个顶层端点 | V1 与 V2 都可达 15，实际填充桥接 | 只把 V1 的排除层改为 15 即失去证明，改为 16 仍可达 |
| 同层与跨层 | 填充移到顶层后移除过孔仍连通 | 内层走线取代填充之后仍需过孔，排除 15 失去证明 |
| 实际铜与层表 | 物理序列 1、15、16、2 | 无实填、填充未触及、缺物理层、排除底层或 99 均不得补路 |
| CLI | 默认响应保持逐字节一致，显式查询多一个独立字段 | 找不到端点、选板歧义保持原拒绝；支持范围由原容器入口决定 |
| 范围 | 合成目录工程与选板回归，Q3 五批开发集对照 | 未验实板、真机、其他格式的物理映射或留出集，不作兼容承诺 |

## 5　验收纪律

分批执行样板实测、证据判定、适配与报告、独立验收。11 组结论只取自离线合成板。适配自测另只读访问过仓库 `tests/fixtures/llc_board.epro2`，超出原定合成输入范围，未计入对照。只跑定向测试。未使用用户现场工程、真机、外网或全量测试，未做 Git 写入和发布。

## 6　预算与交付

每批主代理至多 60 步，子代理至多 40 步或 30 分钟，先到即交。基线为 `focused` 两组，分别 94 和 60 项通过。实测日志、变异和回归记录见 `evidence/068q2b/`。

```powershell
$env:BOARDWISE_RUST_REVIEW='off'
$targets=Get-Content evidence/068q2b/release-targets.txt
.venv/Scripts/python.exe tools/release_check.py release @targets
.venv/Scripts/python.exe -m tools.cli_contract
.venv/Scripts/python.exe -m tools.review_quality_068_span --out outputs/review/068q2b/replay --compare outputs/review/068q2b/final-1/summary.json
$env:PYTHONPATH=(Get-Location).Path
.venv/Scripts/python.exe evidence/068q2b/verify.py
.venv/Scripts/python.exe evidence/068q3/verify.py outputs/review/068q2b/q3-before outputs/review/068q2b/q3-after
```

每次复跑需为 `--out` 指定新目录。测试以 `release-1eb0bcb866` 为准，`267 passed in 35.97s`，CLI 合同与运行时一致。11 个默认响应逐字节不变，可选响应去除新增字段后与原值相等。五处独立变异依次放行无效过孔、误用层表、漏做移除过孔复测、写死表中层号、跳过原值对比，分别触发 11、1、3、1、1 项失败，逐一还原并核对 SHA-256。

两次最终报告和汇总逐字节一致。浏览器验证 1305 与 375 像素内容宽度，桌面表格无横向溢出，窄屏可在表格内滚动。11 项详情可展开，56 个链接均能找到对应的 34 个文件，横向打印预览包含全部十列。离线包解压后打开 `report.html`，35 个文件逐一比对及 CRC 校验通过。

Q3 开发集前后各 380 条、28 个分组，计分和对象记录无变化，各 410 个链接可达。原有 `led_mismatch` 漏检仍在。开发集未包含本批新增的 11 组，新增行为由上述专项回归验证。未读取留出集。三位子代理分别处理样板、命令适配和报告，自报约 33、20、29 步，合计约 82 步。样板和报告分别超出派单时约定的 32 步和 20 分钟，均在仓库单代理总上限内。主代理负责两轮基线、核心判定与集成、独立变异和最终验收。

Q2 后续可从 [Q1d](review_quality_068q1d.md) 的主回路和控制支路对照继续，接入最窄铜颈与工况铜损。最近铜边和保护覆盖仍待分批接入。
