# B09 — pcb-decap-distance 全工程重复扫描的最小优化

> 状态：**主代理独立复验通过（2026-12-13）；B10 断点续跑可开工**

B08 的 14 板分解把 `pcb-decap-distance` 放到 76.4%（394.7 ms/板）。本批先用
cProfile 证明热点，再做一处 scope 改动；判定、阈值、规则集、文案一律不动。

## ① 前因后果

- B08（`evidence/large-project-b08/`）在 14 板档实测：`pcb` 阶段 7304.8 ms，逐单元
  规则和 6704.0 ms，其中 `pcb-decap-distance` **5525.1 ms（占单元 76.4%）**。
- 主代理读代码提出两个候选因果：`DecapDistance.check` 每次调用都
  `_supply_nets(ctx.model)` 与 `_ic_pairs(ctx.model)` 遍历**全部** BoardModel，再用
  `board.component(designator)` 丢掉其他板，可能 O(boards²)。
- 本批要求：先 cProfile 证明，再最小改；未证明不改。证明结果（§3）：`_supply_nets`
  **不是**热点（14 次 0.050 s），`_ic_pairs` 是（5.142 s，占 `check` 的 99.0%）。
  因此按证明结果只改扫描范围，不动 shelf 读取设计。

## ② 当前树状态

- HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交；本批只碰
  ③ 列出的文件，B01–B08 与其他线的未提交改动未动。
- 改动前 `src/boardwise/rules/pcb/distance.py` 备份在
  `.tmp_large_project/b09/backup/distance.py`，
  SHA-256 `1C6614F9F35E1EA593F840F11D7F9D5244AE2C585F9FC770D61FB788DFF0DBD6`。
- 改动后该文件 SHA-256
  `20BFD27309F115B4C8DF23DB33EF110924D1B55C673A4449CB1AA3A6EA34553D`
  （副本 `.tmp_large_project/b09/distance_b09.py`，两处因果变异均由它 cp 恢复并核对）。

## ③ 文件域与禁触

允许并实际修改：

| 文件 | 动作 |
|---|---|
| `src/boardwise/rules/pcb/distance.py` | 新增 `_rule_scope`；`DecapDistance.check` 的两处扫描改用 scope |
| `tests/test_large_project_decap_scaling.py` | 新建（9 个用例） |
| `tests/test_126a_pcb_review_plumbing.py` | **仅**重钉 rulebody 递归指纹 29972a3b→7942b63e 并补 B09 因果注记 |
| `tasks/large_project_b09_decap_scaling.md` | 本任务书 |
| `evidence/large-project-b09/{REPORT.md,profile.txt,profile.json,after.json}` | 证据 |

禁触（未碰）：其他 `src/`、`tests/`、`tests/fixtures/`、`contracts/`、`dsh-plugin/`、
`connector/`、B01–B08 文档与证据、真实工程、daemon、git。测量临时件只落
`.tmp_large_project/b09/`，pytest basetemp `.tmp_pt_b09_decap`。

## ④ 交付物与验收

1. **cProfile 证明**：`profile.txt` 保存前/后两次 `checkup --file`（14 板归档）的
   pstats 全文。结论：`check` 5.193 s → 0.390 s；`_ic_pairs` 5.142 s → 0.350 s；
   `device_facts` 调用 **1960 → 140** 次（14 板 × 140 元件正是 14× 冗余）；
   `_supply_nets` 0.050 s → 0.038 s（本来就便宜）。
2. **最小改**：`_rule_scope(ctx)` 用规则层既有的
   `focground.schematic_board_of(ctx)`（与 `pcbreview.schematic_board_for` 同三条读法：
   按 `ctx.board_uuid` 找板、单板模型即自身、其余返回 None）取本板；
   `check` 用它同时收窄 `_supply_nets` 与 `_ic_pairs`。返回 None（无链接/链接指不到板）
   时**原样退回 `ctx.model`**，不按位置猜板。单板 `DesignModel`/`BoardModel` 与
   单板 `ProjectModel` 与旧读法等价。
3. **判定不变**（`after.json.findingsDiff`）：
   - B08 14 板归档前后 `pcb-decap-distance` 行数 0 → 0（该归档只有 R/C，无 IC），
     其余 35 条规则仍全部运行（`pcbRuleCounts` 前后都是 35）。
   - 合成双板（各板独立位号）中，`board_uuid` 链接读法与旧全模型读法 findings
     **逐字段一致**（rule_id/severity/message/evidence/level/target/board）。
   - 唯一收窄：跨板**同名位号**（A、B 都有 U1，只有 B 有 C1）时，旧读法会把 B 的 C1
     按 A 的焊盘测出一个 WARN 记在 A 上；新读法只读 A 自己，剩下真实的 INFO。
     这是任务书要求的「其他板不串」，单独用例与 `after.json` 都写明。另有一条 supply 语义负例（同名网在 A 为 CONFLICT、B 为 KNOWN 3.3 V，monkeypatch `infer_net_domains`）：A 不被 B 的 KNOWN 提升，B 按自身推断出 WARN；旧读法在同一输入多 1 行，把 scope 改回 `ctx.model` 时该用例先红。
4. **测试**：`tests/test_large_project_decap_scaling.py` 8 passed；点名回归
   （126b / 126a / large_project_pcb_profile / board_scope / pcb_review_cache +
   191d / 529 / 131b 邻域）见 REPORT §4。126a 的 rulebody 指纹是**规则体字节**的钉，
   规则体改了必然移动，按该测试自带说明重钉（不是放宽断言）。
5. **两处因果变异**（cp 备份 + SHA 恢复，未用 git）：
   - 变1 `scope = ctx.model`（恢复全工程扫描）→ 3 红（逐板 identity、ProjectModel
     不得入 scope、跨板位号）。
   - 变2 无链接时 `ctx.model.boards[0]`（猜第一板）→ 3 红（两种无链接回退 + 跨板位号）。
   两次都由 `distance_b09.py` cp 恢复，SHA 回到 `20BFD273…453D`。
6. **性能复测**（本机同输入单次读数，非跨机承诺）：

| tier | pcb 阶段 before→after | decap before→after | 规则和 before→after | worker wall before→after |
|---|---:|---:|---:|---:|
| three (3×24) | 1675.4 → 832.1 ms | 1282.1 → 433.7 ms | 1511.0 → 665.1 ms | 2435.1 → 1991.0 ms |
| fourteen (14×5) | 7304.8 → 2319.3 ms | 5525.1 → 455.3 ms | 6704.0 → 1705.4 ms | 8172.9 → 3555.7 ms |

   未删规则、未减检查、未放宽阈值。

## ⑤ 纪律与红线

未做 git 写、未 `git restore`、未 `rm`/`unlink`（备份与恢复一律 `cp` + SHA-256 核对）；
未碰真实工程与 daemon；未改判定/阈值/规则集/verdict；未缓存跨输入数据（scope 每
`check` 现算，无模块级缓存）；未用 title 猜身份（只用 `board_uuid`）；
未改既有测试断言，唯一测试改动是规则体指纹重钉并在同处写明因果；未跑全量。

## ⑥ 预算与交卷

子代理步数上限 40/30 分钟；实测约 40 步内完成。交卷含 cProfile 热点、改动、
findings 差分、性能读数、测试读数与未覆盖项，见 `evidence/large-project-b09/REPORT.md`。
