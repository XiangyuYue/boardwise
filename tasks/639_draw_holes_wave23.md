# 639 绘制线挖洞第二十三批（在线连接裁决 / 离线铜路径）

> 本批只**挖洞**，不修代码。任何 `src/` 改动都超出授权。

## ① 前因后果

### 这批从哪来
638 交卷后按引用矩阵继续走共享网表面。三个模块在 173 个模块里**各只被引用 1 次**，等于没审：

| 模块 | 规模 | 真身（读过契约段，不是按名字猜） |
|---|---|---|
| `core/connection.py` | 802 行 | **在线**铜连接裁决（559 B1/B2）：对宿主 `pcb.connection_probe` 的回包做纯函数判定 |
| `core/netpath.py` | 1095 行 | **离线**铜路径证据（550）：在「受支持的铜图元」上做 BFS |

`core/interconnect.py`（501 行，跨板声明读取）**本批不做**——它跟这两条不是同一件事，硬塞进来会切错缝。

### 为什么这两条值得单独占一批
它们是用户直接看到的那句话的来源：`boardwise pcb-connection`（在线）与审查里的「这两脚**没有**证明相连」。
两个模块的 docstring 都把三态写得很硬，而且都强调了同一件事——**`NOT_PROVEN` 不等于「开路」**：

- `connection.py`：「``NOT_PROVEN`` — no proof **and no gap**: both ends resolved to exactly one pad
  each, every related host call answered completely and nothing was unknown … a directly connected
  primitive of any other type is a **named gap** (``direct-non-proof-type``) and a negative never
  survives one」；「an id that merely appears in two untyped id arrays is not evidence and is refused」；
  legacy `tracks[]` 非空 → `entire-track-unsupported`，**blocks a negative**，永不当作证据。
- `netpath.py`：「A net *name* only selects which primitives may be considered; it is never evidence」；
  「Pads whose shape only has an approximating model … are **never** placed in the graph」；
  「A positive answer is never overturned by a gap」。

**这些句子在代码里是否真的守住，从没量过。**

## ② 当前树状态

- **HEAD**：`7bc9831 fix(islands): refuse an unjudged apply and make a re-apply a no-op (629B)`
- 工作树**混合未提交 81 项**，全是**别的线**的（7 个未跟踪 `core/*json.py`、`parsers/*`、
  `tests/test_038*`、`docs/*`、`tasks/*`）。**一项都不许碰。**
- 台账：**332 条洞（215 已修 / 117 待认领）**；638 交 8 条。
- 本批被审（**只读**）：`src/boardwise/core/connection.py`（缝 A）、`src/boardwise/core/netpath.py`（缝 B）。
  缝 B 可能还要读 `core/measure.py` 的 `_touching` / `_pad_copper`（只读）。

## ③ 文件域与禁触清单

**639-A 只许新建**：`outputs/hole639/a/REPRO.md`、`outputs/hole639/a/holes.json`、`.tmp_hole639/a/**`
**639-B 只许新建**：`outputs/hole639/b/REPRO.md`、`outputs/hole639/b/holes.json`、`.tmp_hole639/b/**`

| 禁触 | 为什么 |
|---|---|
| `src/**` 任何修改 | 只挖洞。两个模块都是**纯函数**，天然可离线喂数据 |
| `tests/**` | 加用例是修复线的事 |
| `docs/**`、`tasks/**`、`PROGRESS.md` | 台账由主代理统一改 |
| `tests/fixtures/**`、`outputs/011e*`/`014_*`/`015b_*`/`016_*` | 既有夹具/证据 |
| 那 7 个未跟踪的 `core/*json.py` | 别人在途工作 |
| 任何 git 写、任何删除、**真机/daemon/bridge** | 铁律。缝 A 虽然是在线裁决，但它吃的是**回包**——用**合成回包**测，不许 `bridge call` |
| `.tmp_hole631/`…`.tmp_hole638/` | 前批存档，只读 |

## ④ 交付物与验收

### 639-A（`connection.py`，在线裁决的纯函数面）
**必须逐条判真假**（docstring 原话），每条给「命令 → 实测 → 结论」：

1. **`NOT_PROVEN` 要求「无证明且无缺口」**：构造一个缺口但无证明的回包 → 必须是 `INDETERMINATE`，
   不是 `NOT_PROVEN`。至少要证明四种缺口各自都会翻转：某端未解析、某端解析出**多于一个** pad、
   某次相关宿主调用没答全、回包里带 `unknown` 行。
2. **非证明类型的直接相连 → 具名缺口 `direct-non-proof-type`**，且**负结论不得存活**（即
   `NOT_PROVEN` 变成 `INDETERMINATE`，缺口被点名）。
3. **未分型的 id 不算证据**：「同一个 id 出现在两端未分型的 id 数组里」必须**不给 `CONNECTED`**；
   而「两端都点名同一个**带类型**的 `Line`/`Arc`」必须给。这两格必须**相反**。
4. **legacy `tracks[]` 非空**：必须披露 `entire-track-unsupported` 且 **block a negative**（→
   `INDETERMINATE`），且**绝不被当成证据**（不得因为它给 `CONNECTED`）。
5. **同一脚对同一脚**（`U1.1` vs `U1.1`）、**跨板同号脚**、**`REF.PAD` 语法坏**各一格。

bad-input 矩阵 ≥10 格：空回包、缺字段、`null` 端点、pad 解析为 2 个、两端 nets 不同但共享图元、
`unknown` 行与 `direct-non-proof-type` 同时出现、`tracks[]` 非空且无证明、`tracks[]` 非空但有证明。

### 639-B（`netpath.py`，离线铜路径）
**必须逐条判真假**：

1. **网名不是证据**：两个 pad 同名网但**图上不连通** → 必须 `NOT_PROVEN`（不是 `CONNECTED`）。
2. **近似模型不得进图**：非圆 `ELLIPSE` pad 作为端点时，**不得manufacture 正结论**
   （要么 `INDETERMINATE`，要么明确不在图里）。
3. **正结论不被缺口推翻**：走通的路径 + 存在缺口 → 仍 `CONNECTED`，缺口**并列披露**。
4. **`NOT_PROVEN` 只在「没有未知」时给**：注入一个会改变结论的缺口 → `INDETERMINATE`。
5. **层不算同层就不算一跳**：两个共面但不共享铜层的图元 → 不得成边。

bad-input 矩阵 ≥10 格：坏引用、未知 pad、两个不同网、读不出铜表、零长度 `LINE`、重复图元、
经孔的跨层路径、`RECT`/圆 `ELLIPSE`/`OVAL` 三种受支持 pad、未知字符串形状（退化成 box）。

**要分清「真没有 vs 抽取失败」**：若某条检查根本没被调用，写清调用链断在哪一行。

### 断言要钉住什么
每条洞给「命令 → 实测输出原文 → 修好后应有的输出」三行；`strength` 标 `two-path` / `single-path`；
**「可能有问题」不算**。**至少一条洞要有反向读数**（同一份输入、按契约修好后的预期结论，
证明「现在的答案确实错」而不是「我没构造对」）。

### `holes.json`
`639-A` 用 `boardwise.hole639a/1`、`639-B` 用 `boardwise.hole639b/1`；
字段 `{"id","severity","title","file","lines","claim","cmd","observed","expected","strength","refutes"}`。
命中已有洞写进顶层 `duplicates`（`{"of":"<编号>","evidence":"一句话"}`），**不计洞数**；
已有洞表在 `outputs/hole{565..638}/TRIAGE.md`。**先 grep 一遍**，别重报 565–572 批里已报的。

## ⑤ 纪律与红线

1. 零 git 写。2. 零删除。3. 不改 `src`/`tests`/`docs`/`tasks`。4. **不碰真机**：不起 daemon、
   不 `bridge call`（缝 A 用合成回包）、不 `draw apply`。
5. 不跑全量 pytest；确需用 `--basetemp=.tmp_pt_639a`（或 639b）、禁 `-n auto`、禁全量。
6. 长跑带超时，不占机器。7. 引用行号前自己核。8. 前批 `.tmp_hole63*/**` 只读。

## ⑥ 预算与交卷格式

- **≤25 步、≤25 分钟**，先到先停。
- 正文 **≤2000 字**：洞数按严重度、每条一句话 + `文件:行`、**639-A / 639-B 各自必须逐条写出
  那几句契约「真 / 假 / 本批测不出」**、一条最硬的实测原文（带反向读数）、没做成的项、产物路径。
- 详细日志落 `.tmp_hole639/<缝>/`，报告给路径。
