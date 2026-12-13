# B02A 任务书：BOARD UUID 解析器抽取（shared，机械重构）

> 日期：2026-12-13　批次：B02A（大工程 checkup，M0/M1）　状态：**主代理独立复验通过；B02B 可开工**
> 上游：`tasks/large_project_b01_scope_contract.md`（B01 合同，只引用不改）；总计划
> `tasks/large_project_checkup_plan.md`（只引用不改）。本批**不接 checkup**，只把 698 已有的
> 具名寻址段抽成公共实现，供 B02B 消费。

## 1 前因后果

B01 已冻结离线 `checkup --file ... --board <BOARD-UUID>` 的寻址、覆盖、默认兼容与拒绝语义（§C1/C2）。
B02B 需要按 BOARD uuid 从 `ProjectModel.boards` 取所选 `BoardModel`。仓库里这段规则当前只存在于
`core/netlist.py` 的 `project_netlist_view`（698）里，且与 `NetlistView` 的构造、board block、无 selector
默认分支缠在一起，checkup 无法直接把它当模型选择器用。

若 B02B 另写一套匹配，两处会各自演化：空白守卫、逐字比较、歧义拒绝、无 uuid 拒绝迟早漂移，出现
「review-net 拒绝、checkup 接受」这类同值异判。B02A 因此只做一件事：把该段**原样**搬成公开
`resolve_board_uuid(boards, value)`，让 `project_netlist_view` 调用它，行为逐字不变。本批没有新规则、
没有新错误种类、没有 checkup 参数。

## 2 当前树状态（2026-12-13 记录）

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`；工作树**混合未提交**，含他人多线改动。
- 本批两个生产/测试文件在 `git status` 中**干净**，开工前 SHA-256：
  - `src/boardwise/core/netlist.py` = `6C8D93B98322313F6EE61FFD798B0E5BB4AC831AA1C4B6EBCF4CFDF88369B780`
  - `tests/test_698_board_net_query.py` = `A76D62B6E706EB391687513DAF1F4A41349CDC38E4F92D7D4283D98E6DD8B28B`
- 两份原样备份（主代理）：`.tmp_large_project/b02a/backup/`，SHA 与上表逐字节一致（本批复核过）。
- 未提交且**不归本批**：`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、
  `src/boardwise/engines/checkup.py`、`src/boardwise/engines/pcbreview.py` 等他人 hunk。
- 因果 hunk：`netlist.py` 原 713–747 的具名寻址段（`wanted` 赋值 → 空白守卫 → `matched` → 无 uuid /
  未知 / 歧义 → `return matched[0]`）与 `project_netlist_view` 尾部两行。

## 3 文件域与禁触

**只允许修改**：

- `src/boardwise/core/netlist.py`
- `tests/test_698_board_net_query.py`

**只允许新建**：

- `tasks/large_project_b02a_board_resolver.md`（本文）
- `evidence/large-project-b02a/REPORT.md`

**禁止修改**：`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、`src/boardwise/commands/drawexplain.py`、
`src/boardwise/engines/**`、`contracts/**`、`tests/fixtures/**`、其他任何测试、`tasks/TASKMAP.md`、
`tasks/SCHEDULE.md`、`tasks/large_project_b01_scope_contract.md`、dsh-plugin、connector；禁止
`outputs/011e*`、`014_*`、`015b_*`、`016_*`、依赖目录、真实工程容器。
零 git 写（add/commit/checkout/restore/push）、零 `rm`/`unlink`、零 worktree、零 daemon/编辑器连接。

## 4 交付物与验收

1. 公开 `resolve_board_uuid(boards, value)`（已入 `__all__`），唯一实现；`project_netlist_view` 调用它。
2. 空白 / 未知 / 歧义 / non-addressable 四种 value 级拒绝复用 `BoardSelectionError` 既有 kind，
   message 与抽取前**逐字相同**。`multi-board-project`（多板、无 value）留在 caller，因为它取决于
   「命名是否可选」，不是 value 能否解析。
3. `project_netlist_view` 保留：bare `DesignModel` 无 value 直接出 view、单板默认 facade、
   多板无 selector 拒绝、board block 四键与顺序不变。
4. 测试新增 helper 直测（正常/空白/未知/歧义/non-addressable），旧断言一条不删；
   review-net 与 draw explain 两消费者既有用例照跑。
5. 至少两处因果变异先红后 cp 恢复并核 SHA（见 §5 与 REPORT）。
6. 默认行为 negative control：`project_netlist_view` 的返回、board block、五种 kind/message 与旧测试
   完全不变；无 checkup 新参数，无其他功能。

## 5 纪律红线

零 git 写；不删任何文件（含临时目录，一律回收站，本批无需删除）；不改他人文件；不跑全量；pytest 只用
`.venv/Scripts/python.exe -m pytest <点名> -q -n 6 --dist loadfile --basetemp=.tmp_pt_b02a_*`（禁
`-n auto` / `--dist load`）；不 skip/xfail、不调参凑过、不改宽既有断言；不新增第二套 selector；不改
Finding/verdict/绘制；公开文档不写外部真实工程名。

变异纪律：先 `cp` 改动后文件到 `.tmp_large_project/b02a/mut/`，改源码 → 跑点名用例见红 → `cp` 备份回
源码 → 核 SHA 等于改动后基线 → 复跑点名用例见绿。禁用 `git restore` / `git checkout --`。

## 6 预算与交卷

≤40 步或 30 分钟，先到先停。交卷必须带：实际 diff 文件、helper 合同、命令 → 原始汇总行、两处变异及
恢复 SHA、未覆盖项。无法完成则停止交接，不接 B02B。

---

# 公共合同（B02B 直接消费）

## A1 签名与返回

```python
def resolve_board_uuid(boards: Any, value: str) -> Any: ...
```

- `boards`：`ProjectModel.boards` 形态的板模型序列（每项可带 `board: BoardRef`，也可为无 ref 的
  bare 模型；后者不贡献 uuid）。
- `value`：`--board` 的原始字符串，**逐字**比较，不做 strip 后匹配、大小写折叠、前缀或标题回退。
- 返回：`boards` 中 `board.uuid == value` 的**唯一**那一个板模型对象（identity 保留，不复制、不包装）。
  不返回 `NetlistView`、不返回 board block、不产生任何副作用（不排序、不去重、不改 `boards`）。
- 仅在无法给出唯一板时抛 `BoardSelectionError`；它是 `ValueError` 子类，旧 `except ValueError` 继续成立。

## A2 四种 value 级拒绝（kind 与 message 原文）

| 情形 | kind | message 要点（原文，逐字） |
|---|---|---|
| `value` 为空白 / 纯空白 | `empty-board-flag` | `--board names one board by its BOARD uuid; a blank value names nothing and is not read as the first board` |
| 无匹配且工程有 uuid | `unknown-board` | `this project states no board with uuid {value!r} — it states {uuid (title), ...}; the uuid is matched verbatim, never by title or page` |
| 无匹配且工程**一个 uuid 都没有** | `non-addressable-board` | `this project states no BOARD uuid ({n} board(s), titled {titles or "none"}) — ...` |
| 多个板携带同一 uuid | `ambiguous-board-uuid` | `{n} boards carry uuid {value!r} ({titles}) — the uuid does not name one board, and this command will not take the first of them` |

`empty-board-flag` 先于一切匹配；`non-addressable-board` 先于 `unknown-board`（无 uuid 的工程里任何值都
不可寻址）；歧义在匹配成功后判，**不取 `matched[0]`**。

## A3 不属于 helper 的语义

- `multi-board-project`（多板、无 value）：由 caller 决定是否可选，留在 `project_netlist_view`。
- `duplicate-board-flag`（B01 §C1，同一 uuid 在一条命令里出现两次）：argv 级校验，与「value → 板」
  无关，B02B 自行在解析层做，不复用本 helper，也不得因此给 helper 加第二种匹配。
- 在线 tier 的 `board-unsupported-online`、`scope` 组装、`omitted/missing`：均为 B02B 的事。

## A4 两消费者

1. `project_netlist_view(model, board_uuid)`（本批已改）：bare `DesignModel` 无 value → 直接
   `NetlistView.from_model(model), None`；`boards is None` 且有 value → 退化为 `[model]`（无 ref 则 `[]`）；
   `boards` 非空且无 value → 单板出 view、多板 `multi-board-project`；有 value → 调 helper 后
   `return NetlistView.from_model(board), _board_address(...)`。board block 仍是
   `{"uuid", "title", "pageUuids"}`。
2. 离线 `checkup --board`（B02B，未实现）：每个 `--board` 值各自调用一次 helper，得到所选 `BoardModel`；
   多值按 argv 首次出现顺序；重复值在解析层先拒。checkup 必须**消费**本 helper，不得另写匹配。

## A5 回退

- 生产：`cp .tmp_large_project/b02a/backup/netlist.py src/boardwise/core/netlist.py`，核 SHA
  `6C8D93B98322313F6EE61FFD798B0E5BB4AC831AA1C4B6EBCF4CFDF88369B780`；
  测试同理回 `A76D62B6E706EB391687513DAF1F4A41349CDC38E4F92D7D4283D98E6DD8B28B`。
- 禁用 `git restore` / `git checkout --`（工作树混合未提交，git 回退会带走他人 hunk 或本批以外的内容）。

## A6 兼容矩阵

| 输入 | 抽取前 | 抽取后 | 证据 |
|---|---|---|---|
| bare `DesignModel`，无 value | `(view, None)` | 同 | `test_a_single_board_answers_without_a_board_block` |
| 单板 `ProjectModel`，无 value | `(view, None)` | 同 | 同上 |
| 多板，无 value | `multi-board-project` | 同（caller 分支未动） | `test_several_boards_without_a_uuid_are_still_refused_by_name` |
| uuid 命中 | `(view, {uuid,title,pageUuids})` | 同（helper 返回同一对象） | `test_one_board_is_named_by_its_uuid_and_reports_what_it_is` |
| 空白值 | `empty-board-flag` | 同（helper 内） | 旧 parametrize + 新增 helper 直测 |
| 未知值（标题/页/序号/大小写/前导空格） | `unknown-board` | 同 | 旧 parametrize + 新增 helper 直测 |
| 工程无 uuid（空工程 / 全部隐式） | `non-addressable-board` | 同 | 旧用例 + 新增 helper 直测 |
| 两个板同 uuid | `ambiguous-board-uuid` | 同 | 旧用例 + 新增 helper 直测 |

## A7 negative control

- 旧测试**一条未删、一条未改宽**；新增只加 helper 直测与 import。
- 698 全文件 + owner/layer：67 passed（抽取前后同一命令同一 basetemp 对比见 REPORT）。
- 共享邻域（652 两消费者、563 视图/部件、571 引脚身份）：100 passed。
- `git diff` 为纯搬移：原 35 行寻址块整块删除、同文本整块新增，message 字符未变。
