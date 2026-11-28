# 641 复验批（629 / 630 两批还债）

> 本批**只验不改**。两条缝都不许动 `src`。

## ① 前因后果

### 这批从哪来
640-B 用一套方法复验了 632B，结论 **6/6 FIXED**，并且给出了反向读数与**防过拒对照组**。方法本身已证明有效：

> 把旧版文件用 `git show <commit>^:<path>` **只读导出**到 `.tmp_.../`，以独立模块名加载，
> 与 HEAD 版**同进程、同批输入**对照；原探针重跑（不是重建）。

现在还有四笔提交**没有被任何复验覆盖**，而 `docs/handoff.md:43` 已把它们写进台账：

| 提交 | 主题 | 实际动过的文件 |
|---|---|---|
| `7bc9831` | 629B 岛链 apply 守卫 | `cli.py`、`commands/draw.py`、`engines/grammar/ic_periphery.py`、**`engines/islandproposal.py`(+292)**、2 个测试 |
| `74a753f` | 629A p2 flyback 输出绑定 / 分压配对 | `engines/grammar/flyback.py`(+110)、1 个测试 |
| `1cdf052` | 630B part 1（引用是文件、名字是一个词） | `cli.py`、`core/blocks.py`、`engines/validate_spec.py`(+94)、1 个测试 |
| `1f5324f` | 630B part 2（target 是磁盘上的文件、无 root 失败关闭） | `engines/validate_spec.py`(+45)、2 个测试 |

**本批只覆盖 629 与 630。** `978df5c`（633B part 1）留给下一批——它只动
`core/presentationspec.py`(+28)，与这两批没有交集。

### 为什么现在做（不是为了好看）
待认领 **125 条**里有 23 条属于这两批。**不核账就是虚报工作量**：如果它们已经修了，台账在夸大
剩余风险；如果没修，台账在掩盖。两种错都不可接受。

## ② 当前树状态

- **HEAD**：`978df5c fix(presentationspec): three documents that were read as something else (633B part 1)`
- 工作树**混合未提交 81 项**，全是**别的线**的（7 个未跟踪 `core/*json.py`、`parsers/*`、
  `tests/test_038*`、`docs/*`、`tasks/*`、`M src/boardwise/core/measure.py`）。**一项都不许碰。**
- 台账：**346 条洞（221 已修 / 125 待认领）**。
- **权威洞表**（范围以它为准，不要自己另列）：
  - `outputs/hole629/TRIAGE.md` §1 —— 10 条：`629A-01…07`（flyback）+ `629B-01…03`（岛链）
  - `outputs/hole630/TRIAGE.md` §1 —— 13 条：`630A-01…07`（值 vs 判据）+ `630B-01…06`（benchmark 闸）
- **原探针**：`outputs/hole629/**`、`outputs/hole630/**` 的 REPRO 里有命令；`.tmp_hole629/`、`.tmp_hole630/`
  可能还在（**只读**）。探针不在就重建，并在报告注明「重建」。

## ③ 文件域与禁触清单

**641-A 只许新建**：`outputs/hole641/a/REPRO.md`、`outputs/hole641/a/verify.json`、`.tmp_hole641/a/**`
**641-B 只许新建**：`outputs/hole641/b/REPRO.md`、`outputs/hole641/b/verify.json`、`.tmp_hole641/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只验。量读数靠**导出旧版 + 同进程对照**，不改源码 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md`、`outputs/` 下非本缝目录 | 台账由主代理统一改 |
| **`outputs/hole629/**`、`outputs/hole630/**`** | 那是**比对基准**；改了基准就是改答案 |
| 那 7 个未跟踪的 `core/*json.py`、`M src/boardwise/core/measure.py` | 别人在途工作 |
| 任何 git 写、任何删除、真机/daemon/bridge | 铁律（`show`/`diff`/`log`/`status` 只读允许） |

## ④ 交付物与验收

### 逐条复验，**五个结论**任选其一

| 结论 | 什么时候用 |
|---|---|
| `FIXED` | 原读数不再出现，**给出新读数原文** |
| `STILL` | 原读数**逐字仍在**，给命令与输出 |
| `CHANGED` | 行为变了但**没有真的修好**（说明变成什么样、为什么仍算洞） |
| `OUT_OF_SCOPE` | **该提交根本没碰这个洞所在的文件**（用 `git show --stat` 与 `git log -S<符号>` 佐证）——**这条很重要**，别把「没修」写成 `STILL` |
| `UNREACHABLE` | 本机无法复现（说清缺什么，不许猜） |

### 硬要求
1. 每条洞给「洞 id → 结论 → 命令 → 实测输出原文」四行。
2. **至少两条反向读数**：任选两条 `FIXED`，说明**改之前**是什么、**改之后**是什么。
   旧版用 `git show <commit>^:<path>` 导出并加载（方法照抄 640-B）。
3. **防过拒对照组**（每条 `FIXED` 都要有一格）：证明修复**没有顺手改口径**——
   即相邻的合法输入仍按原样通过。例：629 的 flyback 修了绑定，那**正常的单路反激**读数应逐字不变。
4. **不许把 `OUT_OF_SCOPE` 混成 `FIXED`**：如果提交没碰那个文件，它就不可能修好它。

### `verify.json`
`{"schema":"boardwise.verify641a/1","head":"978df5c","commits":["7bc9831","74a753f"],"rows":[{"id","verdict","cmd","observed","note"}]}`
（641-B 用 `boardwise.verify641b/1`、`commits:["1cdf052","1f5324f"]`）

## ⑤ 纪律与红线

1. 零 git 写（`show`/`diff`/`log`/`status` 只读允许）。2. 零删除。
3. 不改 `src`/`tests`/`docs`/`tasks`。4. 不碰真机（不起 daemon、不 bridge、不 `draw apply`）。
5. 长跑带超时，不占机器（单次 ≤60 s）。6. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_641a`（或 641b）、
   禁 `-n auto`、禁全量。
7. 引用行号前自己核——**本系列已出过四次引用错**（`hole570/c` vs `c2`、`drawcompiler:4873`、
   639 的 `unused_inner_layers` 引到 `netpath.py`、640 的一条被主代理降为观察）。对**工作树里别人
   改过的文件**（如 `measure.py`）引用行号必须注明「工作树行号」。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：结论分布（FIXED/STILL/CHANGED/OUT_OF_SCOPE/UNREACHABLE 各几条）、
  **逐条一行表**（id + 结论 + 一句依据）、两条反向读数、没做成的项。
- 详细日志落 `.tmp_hole641/<缝>/`，报告给路径。
