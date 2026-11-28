# 644 待办：把标题栏的**属性读取**接到消费点（只记录，未实施）

> **这份文件是交办记录，不是派单书，也不是已完成项。** 由挖洞线在 2026-11-28 写下，
> 等修复线认领。**本文件描述的工作一行都没做。**

## 1. 一句话

`pageframe.title_block_keepouts()` 在 634A 之后**已经能收** `position=` / `border=` /
`has_title_block=` / `notes=`，但**四个消费点一个都不传**；而真正能算出「活页标题栏在哪」的
`title_block_from_sheet_attrs()` **在生产代码里零调用**。所以：

- **编译侧**：错角、`Title Block=0`、未声明位置这三类问题**行为一字未变**；
- **落图侧**：只比页框就宣称矩形「matches」（635A-01）。

接上这两处，是当前**单点收益最高**的一件事——642 里六条 `CHANGED` 至少四条同源。

## 2. 现状（HEAD `b981d8e`，行号已核）

### 2.1 函数已经具备的能力

```python
# src/boardwise/core/pageframe.py:285-292
def title_block_keepouts(
    page_box: Box | None,
    *,
    position: Any = None,
    border: float | None = None,
    has_title_block: bool | None = None,
    notes: list[str] | None = None,
) -> tuple[Box, ...]:
```

docstring（`:293-306`）自己写着：这三个可选输入是 634A-01/-05 加的；`None` 仍然保留块
（安全方向），但**每一步「本来是假设」都要写进 `notes`**，不能与真读数不可区分。

`title_block_from_sheet_attrs` 在 `pageframe.py:247`，吃的是页面声明的属性
（`Width`/`Height`/`Blade Width`/`Title Block`/`Title Block Position`）。

### 2.2 四个消费点（全部只传页框）

| 位置 | 调用 | 它手里有什么 |
|---|---|---|
| `src/boardwise/cli.py:12043` | `keepout = pageframe.title_block_keepouts(page_box)` | 只有 `--page-box`；同函数内有 `notes` 列表 |
| `src/boardwise/cli.py:16015` | `title_keepouts = pageframe.title_block_keepouts(page_box)` | 只有 `--page-box`；`result.notes` 在下面才被追加 |
| `src/boardwise/cli.py:16428` | `title_keepouts: tuple = pageframe.title_block_keepouts(page_box)` | 同上 |
| `src/boardwise/engines/drawcompiler.py:20101` | `for item in pageframe.title_block_keepouts(budget.page_box):` | 只有 `budget.page_box`，`CompileBudget` 没有属性字段 |

⇒ **零处传 `position` / `border` / `has_title_block` / `notes`**，所以
`pageframe.py:316-319` 那条「this call was handed a page box and no sheet attributes, so the
corner is assumed to be '3'」的 note **写好了但永远不会出现**（因为 `notes` 恒为 `None`）。

### 2.3 会算矩形的那把尺子，生产零调用

全 `src` grep `title_block_from_sheet_attrs`：只有 `pageframe.py:112`（注释）与 `:247`（定义）。
调用它的只有两个测试（`tests/test_530g_title_block_keepout.py`、`tests/test_533_island_guard.py`）。

⇒ 「测试证明了尺子能量出 `(460,10,1160,190)`，生产却从不拿它去量。」

## 3. 要做的事（两半，可分开认领）

### 3.1 编译侧：让假设可见（**最便宜、建议先做**）

四个消费点里，`cli.py:12043` / `16015` / `16428` 三个都**手里有 `notes` 列表**（或能拿到）。
最小动作：把 `notes=` 传进去。

- 收益：那条「corner 是假设」的 note 立刻开始出现；`634A-07`（未读位置静默回落）从「静默」变成「披露」。
- 不动的：矩形本身不变，所以 `634A-01` 的**结果**仍是错角（只是现在会说出来）。
- **注意**：`drawcompiler.py:20101` 没有 `notes` 可传（`budget` 无此字段），这处要么给
  `CompileBudget` 加可选字段，要么留在 3.2 里一起处理。

### 3.2 编译侧：把属性真的传下去

有属性的调用点（**这是关键，别在 `--page-box` 那条路上硬造属性**）：

- `cli.py:12043` / `16015` / `16428` 现在只有 `--page-box`。**它们没有属性可传**——
  所以这一半的正确做法不是「在这里传 position」，而是**让带属性的路径存在**：
  `draw plan` 已经有读活页属性的能力（`cli.py` 的 `_draw_live_page_box` 与
  `schematic.sheet_attrs_from_text`），页编译路径应当复用同一次读数。
- **不要**在 CLI 里现编一个 `position='3'` 传进去——那会把假设洗成读数，正好是 634A 要消灭的东西。

- 收益：`634A-01`（错角）与 `633A-04`（同一处的另一个批号）**真正**修好；
  `634A-05`（`Title Block=0` 两个 API 结论相反）也随之收敛。
- 验收：`position=1` 的页，编译侧保留的块必须等于 `title_block_from_sheet_attrs` 的答案
  （`(10.0, 635.0, 710.0, 815.0)`，1170×825）。

### 3.3 落图侧：比**矩形**，不只是页框（635A-01）

`cli.py:14272-14334` 的岛页支：手里有 `live_attrs`（来自 `sys.get_document_source`），
但只做了 `_draw_same_box(sheet, recorded_box)`（页框），然后无条件写「matches」。

最小动作：在 `14319` 那次页框比较之后，再算一次
`pageframe.title_block_from_sheet_attrs(live_attrs)` 与 `recorded_rect` 比；
不等则具名拒绝（例如 `landing_title_block_mismatch`），相等才写 `matches`。

- 验收：假过矩阵（`outputs/hole635/TRIAGE.md` §0.1）里那 6 组必须变红：
  角 1/2/4、内缩 0/40 —— 页框相同但矩形不同，现在全部假过。
- **不要**顺手把 note 的措辞改掉而不加比较——642 已经量过「note 改了、行为没变」是什么样。

## 4. 三件**不要**混淆的事

1. **`634A-10` 已撤回**（2026-11-28）。它原来说「700×180 常量多占左侧 270」，是我只取 5 条文字
   的抽样错；补全 15 条子属性后常量框**完整盖住**真实文字。**接线的收益里不包含「修好 634A-10」**，
   它已经不存在了。
2. **`634A-02` / `633A-05`（块比纸大）不是这次接线能修的。** 实测 `title_block_keepouts((0,0,600,400))`
   在 HEAD 上**仍返回 `(-110.0, 10.0, 590.0, 190.0)`**（越出纸外），`((0,0,200,150))` 仍是
   `(-510.0, 10.0, 190.0, 190.0)`。这两个洞要的是「钳到页内 / 拒绝 / 派生」三选一，与 position 无关。
3. **`642A-01`（`title_block_fits` 与 `MINIMUM_TITLE_BLOCK_PAGE=(720,200)` 矛盾）是另一个独立缺陷**：
   `fits((0,0,710,190))` 与 `fits((0,0,719,199))` 都返回 `True`。修它不该和接线混在一个改动里。

## 5. 认领后的验收口径

| 洞 | 接线后应变成 | 依据 |
|---|---|---|
| `634A-01`（高） | **FIXED** | 消费点按属性算块；`position=1` 时保留 `(10,635,710,815)` |
| `633A-04`（中） | **FIXED**（与 634A-01 同处代码） | 同上 |
| `635A-01`（高） | **FIXED** | 假过矩阵 6/7 全部变红 |
| `634A-05`（中） | **FIXED** | 两个 API 对 `Title Block=0` 同答 |
| `634A-07`（低） | **FIXED**（3.1 即可） | 未读位置的 note 出现 |
| `634A-02` / `633A-05` | **不动** | 见 §4.2 |
| `642A-01` | **不动** | 见 §4.3 |
| `635A-02` | **已 FIXED**（`b981d8e`） | 已在 642 复验；勿重复修 |

## 6. 证据与出处

- `outputs/hole634/TRIAGE.md` §1 缝 A（634A-01…09 原判）、§0.0（634A-10 撤回）
- `outputs/hole635/TRIAGE.md` §0.1（6/7 假过矩阵的读数原文）
- `outputs/hole642/TRIAGE.md` §0.3（六条 CHANGED 的判法：函数层 vs 生产层）
- `outputs/hole642/TRIAGE.md` §2（642A-01 的 `fits` 矛盾读数）
- 复验方法可照抄 640-B / 642：`git show <commit>^:<path>` 导出旧版、同进程同批输入对照

## 7. 本文件的状态

- 写于 2026-11-28，HEAD `b981d8e`。
- **未实施、未派单、未认领。** 行号在 `pageframe.py` 被再次改动后会漂，认领时先 `Select-String` 复核。
