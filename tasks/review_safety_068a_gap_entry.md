# 068A1 · 按一行用户参数表筛查同层铜间距

## 1. 前因

[规划 §5](review_safety_068.md) 第一行；[068A0](../evidence/safety068-a/BASELINE.md) 已复现 `unrecognized arguments: --safety-gap`，两后端同层都是 2.54 mm。只补查询与证据，不动判距算法、内建规则、报告或完成度，不把查询算作完整安规流程。

## 2. 基线与归属

主仓 main `dae4761b5efe1d0c0383d1b0a00a2eaacef28238`；开批时 37 个 tracked 文件有改动，含他线，不能恢复或覆盖。`.tmp_safety068_a/before/` 已 Copy-Item 并逐一校验，原 SHA-256：

* `pcbreview.py` A20B3EB89DA9FF564B3F8500250447206709070544EB169B65635C1E668D6821
* `review.py` 6A7CADC200278A6B61FE3706DEA7FF4616301108B570AE1DB325D8C54B7D5DCB
* `cli.py` A6C548C268416FAE58F4E6D5D633B9CE33D8C34085EF73D4C671926710FBE4CA
* `v1.json` B311F0527D50F54DB90FC6FE4659452E874615F7CD237457FDC56AD5450E74A5

## 3. 文件域与集成顺序

审查引擎仅 `src/boardwise/engines/pcbreview.py`；新用例仅 `tests/test_safety068_gap.py`，不改既有测试。独立串行 CLI 接线：`src/boardwise/commands/review.py` 增量选项，`src/boardwise/cli.py` 仅 `_cmd_review` 相邻处理，`contracts/cli/v1.json` 仅用 `python -m tools.cli_contract --write` 生成并核对只变 review。旧调用不新增 namespace 键、不改旧默认值、路由和输出；调用方为显式 CLI 与使用同一 CLI 的 Agent。回退边界为以上自有增量，混合树只按备份对照，不整树回滚。临时和证据限 `.tmp_safety068_a/`、`.tmp_pt_safety068_a_*`、`evidence/safety068-a/`。

## 4. 合同与验收

`review FILE.epro2 --safety-gap TABLE [--json -|NEW_PATH]` 单独查询，不执行普通 review。只收离线单 PCB；零块、多块（含重复）拒绝，不选第一块、不按名字合并。禁止混用 finalize、live、latest、view、interconnect、md、out、strict-partial。默认 JSON stdout；路径独占新建，不可占用报告/进度或覆盖输入。0 仅所有网对达到给定下限；1 有不足（即使同时有未知）；2 输入/输出拒绝；3 未知而无不足或后端不可用。缺读数与输入拒绝不同。

```json
{"schema":"boardwise.safetyGap/1","source":"企业表 v1 / 第 7 行（示例）","groupA":["A"],"groupB":["B"],"minimumMm":2}
```

闭合字段、无重复键，来源非空，两组原名、非空、无重复和交集，积不超现有批量上限，正有限数、非布尔。`run_safety_gap(source_path, table_path)` 返回 `schema=boardwise.safetyGapResult/1`、`scope=same-layer-copper-gap`、`source`、`board={title,boardUuid}`、`minimumMm`、`checks`、`summary={pass,fail,unknown}`、`limitations`。`checks` 按 A 外 B 内逐对，`netA/netB/status/distanceMil/distanceMm/sharedLayerIds/elementA/elementB/reasons`；未知保留原因，无可信读数为 null，不能把未知层当铜。只比较同层可测的最小间距，包含同一器件内焊盘。存在未量 ARC、铺铜盲区等时不由远处可测几何给出 pass，确知的不足不抹掉。无整机结论、非空气间隙、非爬电。默认复用 `reviewmath.rust_or_python` 与 Rust 批量 `measuremath.clearances`，备用 `measure.net_clearance`，不新增内核。

兼容矩阵：离线合成 V4 单 PCB / 无 PCB / 多 PCB；2、2.54、3 mm；异层、无铜、重叠、混合；冲突参数和坏表；普通 `review` 与 `review finalize` 仍走原分派。V3、其他容器、分歧库、CBB、在线、真实设计不作兼容承诺。前后 CLI 合同除一个 action 和对应 help 外不变。测试为 068A0 的 37 项、新测试、540c 两项 CLI 合同、073 合成空模型。另跑真实命令行 off/require/auto 对照。主代理变异：同层过滤关闭、`>=` 改 `>`，各自指定断言必须先红，恢复后复核 SHA 和绿读数。

补充负控：`537d_finalize_cli` 的 `test_finalize_without_out_is_two` 与 `test_finalize_refuses_empty_old_flag_value`；五种旧调用的 Namespace 逐项对照；后端缺失时 auto 与 off 对照、require 不得返回伪读数。聚焦清单见 `.tmp_safety068_a/focused.ps1`。

验收发现的同一入口边界：3 mil 在毫米下限 0.0762 处应满足，紧邻上方应不足（不加容差）；归档丢失损坏记录或存在未决冲突时，不能用剩余候选给出满足。保留可测读数和理由，独立的已知不足仍披露。不得改写共享几何或解析器。

## 5. 纪律

禁 git 写、删除和移动；不改他人文件、旧夹具、旧证据、shared parser/model/core、绘制、DSH、版本、部署，不接编辑器/网络、真实工程、不跑全量，不放宽限制或测试。独立 basetemp，`-n 6 --dist loadfile`；不启动后台服务或并发测试。

## 6. 停止线

主代理本批 ≤60 步，子代理各 ≤40 步或 30 分钟，连续失败无新证据则停。保留命令、实测、红绿与 SHA、未做项；不是发版验收。
