# 659 — 货架证据必须指向真实放置与来源（harvest 线）

648–658 之后的收口批，只做 643A-6 / 643A-8 / 643A-9 三条，外加 658 引入的
跨批约束。文件域只有 `src/boardwise/engines/harvest.py` 与新建
`tests/test_659_harvest_evidence.py`。

## 一、前因后果

`outputs/hole643/a/REPRO.md` 第 6/8/9 条：

- **643A-8**（低）：`_entry_for` 调 `category_of(footprint_name, attributes["Designator"])`——
  用**库器件**自己的位号前缀，而不是刚传进来的**放置位号**。无封装族证据时（footprint 文档
  读不出），一个摆在 `C1` 的电容因库器件写 `?`/`U?` 落进 `part.*` / `ic.*`。
- **643A-9**（低）：位号 `?` 被收进 `provenance.designators`（`['?@b3_qmark', …]`），
  把「还没编位号」当成「这里有个位置」；这类器件还可能被算成 `unused`。
- **643A-6**（低）：三类冲突（比较字段 / params / JLCPCB Part Class）只写
  `kept …, other source says …`，不点板名。657 修好同板冲突之后，「两块板吵架」不再唯一，
  同板两个位号的冲突更需要能看出「这是同一块板自己跟自己不一致」。

跨批约束（658 引入，本批必须同时解决）：`content_digest` 当时把 `report.conflicts` 一起散列。
冲突一旦按 643A-6 加上板名，**换名副本**（同一工程另存一份）的 digest 就跟着变，于是被当成
「同 uuid 内容不同」的第二块板被拒。所以 digest 必须改成散列**每次 `_entry_for` 产生的原始、
未 `_merge` 条目**（路径与 `@板名` 剔除）及其他收割事实，不再依赖人类文案。

## 二、改动（`src/boardwise/engines/harvest.py`）

| 位置 | 改动 |
|---|---|
| `names_a_placement()`（新） | `strip()` 后为空或 `endswith("?")` → 不是位置 |
| `PlacedDevices.unannotated / unannotated_devices` | 跳过名单（人读标签 + 器件 uuid），用于披露与「是否放置过」 |
| `placed_devices()` | 可策展器件先过位号闸：未标注 → 进 `unannotated`，**不进** `placements`（因此既不建 entry、也不会发 `devices_to_verify` 查询） |
| `_entry_for()` | `category_of(footprint_name, designator)`；footprint 族优先规则未动 |
| `harvest_board()` | `used` 合并 `unannotated_devices`（不误算 unused）；`report.notes` 追加跳过披露；新增 `raw` 快照（`copy.deepcopy`，因为 `_merge` 会原地改存活条目）并把它交给 `content_digest` |
| `_board_names()` / `_conflict_origin()`（新） | 在合并 designators **之前**从两侧 `provenance.designators` 取板名（无 `@` 时回落到 source 标签 stem）；同板 → `(both on 'x' — the same board, two placements)`，跨板 → `(kept on 'a', other on 'b')` |
| `_merge()` | 三类冲突消息尾部追加 `origin`；第一值、冲突条数不变，旧子串 `kept 'X', other source says 'Y'` 逐字保留 |
| `content_digest()` | 散列原始条目（按序列化体排序，故不依赖放置顺序）；`disagreements` 键删除——冲突的数据形态就是那两条原始条目 |

## 三、验收与实测

新测试：`tests/test_659_harvest_evidence.py`（15 条，合成 `LocalProject` 直接喂 harvest，
不读夹具、不上真机、不起 bridge）。

**旧逻辑先红**：`pytest tests/test_659_harvest_evidence.py -q`（未改 harvest.py）→
`10 failed, 5 passed`。通过的 5 条是负控与「换名副本带冲突」——它们本就该在旧逻辑下绿，
在变异 D 下必须红。

**修后**（指定命令，`-n 6 --dist loadfile`，两个既有 deselect）：

```
114 passed in 21.05s
```

**变异（各先红，`cp` + sha256 恢复，字节一致）**，恢复后 SHA-256
`f266928e791df21490bda87f4e7b53e2c5c3e966a4248b36f2482856c6626c3d`（空白行整理后的终态；
整理前为 `0b481e7b…`，四变异都在整理前跑过，C 变异在终态复跑一次再恢复，`cmp` 一致）：

| 变异 | 结果 |
|---|---|
| A：category 回读 `attributes["Designator"]` | 2 failed（两条 category 用例） |
| B：`names_a_placement` 恒 True（`?` 重新入 entry） | 5 failed（跳过/披露/不发查询） |
| C：`origin = ""`（冲突去掉板名） | 3 failed（跨板、同板、digest 不受文案影响） |
| D：把 `disagreements: sorted(report.conflicts)` 放回 digest | 2 failed（**带冲突的换名副本** + 文案不入 digest），658 仍全绿 |

变异 D 就是跨批约束的反证：只做 C 不做 D，「带冲突的换名副本」立刻从 `duplicate_of`
退化成「同 uuid 内容不同被拒」。

## 四、未覆盖 / 留给他批

- `blocklib` 待末批重生成，本批未跑 `test_the_committed_library_is_exactly_a_fresh_harvest`
  （既有 deselect）与 `test_the_shipped_check_run_needs_no_arguments`（既有 deselect）。
- 未改 shared reader / review 规则 / CLI / JSON schema：`SourceReport` 无任何序列化消费者，
  但本批也**没有**给它加字段（跳过披露走 `notes`）。
- 未标注器件若同时**无 C-number**，仍按原语义进 `placeholders`（未纳入 `unannotated` 披露）：
  它本来就不产生任何证据，本批不扩。
- 未读真实工程、未上真机、未跑全量。
