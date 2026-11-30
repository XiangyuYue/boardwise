# 657 — 同板重复位号的 harvest 收录链（643A-4）

来源：`outputs/hole643/a/REPRO.md` 的 643A-4。问题是**放置事实被两层字典压掉**：
local reader 在 `board_source.py` 按 designator `setdefault`，harvest 的
`PlacedDevices.devices` 再按 designator `setdefault`；第二个同位号放置消失，器件还可能被误算
`unused`。这是 shared 放置合同 + 唯一消费者 harvest 的集成批，不是规则/绘制算法批。

## 1. 公开合同

- `LocalPlacement` 的一次放置是一条事实，同名不自动等于同一件，也不自动等于可丢弃的副本。
  `LocalProject.placements` 必须按 `(designator, device_uuid)` 保留同板全部放置；普通无重复工程的
  顺序与内容保持不变。
- `schematic.collect_part_devices()` 的既有 `dict[str,str]` 公开合同不变，其他调用者看到的
  last-wins 行为不变。新增列表型读取只给 `board_source` 的 harvest 链使用，不强迫既有消费者迁移。
- harvest 增加列表型放置视图；既有 `PlacedDevices.devices` 可保留作兼容投影，但生产统计、unused
  与 entry 生成必须消费完整列表。两个实际消费者 `harvest_board` 与 `devices_to_verify` 都要覆盖。
- 同位号同 device 的重复放置不重复造 entry；同位号不同 device 不丢第二件：同 C 走既有合并与冲突
  披露，不同 C 各自成 entry。`unused_devices` 以全部实际放置的 device uuid 计算。
- 本批不裁定原理图重号规则的 severity，不改 review/draw verdict，不为重复位号发明新的板级 ERROR。

## 2. 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 未覆盖 |
|---|---|---|
| `.eprj2` | 合成只读 sqlite 或等价 reader 钉：同位号两个 device 都保留 | 无重复工程的 placement 序列不变 |
| `.epro2` | 用既有 `_split_page` 实例构造同名两放置，列表型 collector 全保留 | `collect_part_devices` 旧 dict 结果逐字不变；不改 fixtures |
| harvest | 同位号同 device 不重复；不同 device 不丢、unused 不误报 | 654 空白身份、同板冲突与 656 参数过滤继续通过 |
| 单/多板 | 仅同一 board source 内重复位号 | 跨板同位号仍不是本批问题；重复 PCB 双审、分歧库串板不在射程 |
| 普通器件/CBB | 仅普通 LocalDevice | CBB 未覆盖，不宣称其内部多单元语义改变 |
| V3/V4、在线/离线 | 仅离线容器读取 | 不起 daemon，不声称宿主版本或在线行为改变 |

回退：撤掉列表型读取并恢复旧的两个消费点即回到旧行为；不改 CLI、JSON schema、fixtures、货架。
任何变异用 `cp` 备份 + SHA-256 恢复，禁止 git restore/checkout。

## 3. 验收

- 新测试先在旧实现红：local duplicate 被 `setdefault` 压掉；harvest 第二位号/第二 device 消失且
  unused 错；epro2 列表型入口不存在或同名被压。
- 正例：无重复 fixture/合成板的 `collect_part_devices`、LocalProject.placements 与 harvest 结果不变。
- 反例：同位号同 device 不多 entry；同位号不同 device 同 C 有冲突、不同 C 各留 entry，两个 device
  均不算 unused；`devices_to_verify` 能看到第二个 device 的库身份。
- 聚焦：`test_657_*`、`test_board_source.py`、`test_harvest.py`、`test_harvest_verify.py`、654/656、
  `test_540_shared_*`、`test_owner_rules.py`。不默认全量。
- 至少两项生产变异：local reader 再按 designator 去重；harvest 再只消费首件字典。主代理另独立
  变异至少一项，均先红、cp+SHA 恢复后复绿。

## 4. 边界

不改 `rules/**`、review 报告、CLI、DSH、绘制算法、真实工程、既有 fixtures、`blocklib/parts.json`。
不跑全量、不上真机、零 git 写、零删除。实现拆小批；若必须改变既有 `collect_part_devices` 返回
形状或修改原理图重号规则才能继续，停止交回，不越合同。

## 4. 实测（子代理，657 批，HEAD 78a7c3c）

落地位置与形状：

- `schematic.collect_part_device_placements(path) -> list[(designator, device, page)]`：复用
  `_split_page`，过滤规则与旧 dict 逐条相同（`?` 位号、缺半边者都跳过），**全保留**。页是事实的一部分：
  040 §WI-1 的「一页=一块板」要靠它才分得清「同板重号」与「跨板同名」。
- `collect_part_devices` 保持 `dict[str,str]`，改为消费上面这份列表，赋值序不变 → last-wins 结果逐字不变
  （`test_038q17_block_instances.py` / `test_101_b2_parser_hardening.py` 58 passed 佐证）。
- `board_source._placements_from_facts`：两 reader 共用的一条规则——**放置身份 = (designator, device)**，
  同一页上这一对重复只算一条；位号重复在**另一页**即另一块板（§2 射程外），沿用旧「最后命名的页胜出」。
  `thesis_FOC_board.eprj2` 的 U4/U13 各记两次同 device（→ 137 不变），
  `ProPrj_高速电机控制器` 是两块板的同名 C1（→ epro2 entries 仍 60，未越界）。
- `harvest`：`PlacedDevices.placements` 为完整列表、生产统计/entry/unused 全部消费它；
  `devices` 保留为首件投影（008b 兼容，`test_harvest.py` 仍读它）；`harvest_board` 按
  (designator, device) 去重后逐件成 entry，`unused` 以全部放置 uuid 计；`devices_to_verify` 走列表。

旧逻辑红（最终测试文件 + 三份源文件复位 `.tmp_657/*.orig`，仅加名字 shim 使模块可导入）：
`10 failed, 5 passed`，代表红点 `assert ['C100'] == ['C100', 'C200']`（第二件 device 的 entry 消失）、
`assert ('libdoc-dev-b','lib-dev-b') in {...}`（验证计划看不到第二件）。无 shim 时是 ImportError。

变异（cp 备份 + sha256 恢复，禁 git restore）：

| 变异 | 结果 | 恢复 SHA |
|---|---|---|
| local reader 复位号去重 | 3 failed（local 两件、harvest 两半、whole-harvest） | `54b3999b…caf393ecf` |
| harvest 只吃首件投影 | 5 failed（entry/unused/conflict/whole-harvest） | `0582ccd8…f7b92fc` |
| `devices_to_verify` 只吃投影 | 2 failed（两个验证计划用例） | `0582ccd8…f7b92fc` |

聚焦（任务书第 ③ 节命令逐字，含两个 deselect 待末批货架项）：`157 passed in 43.86s`。
