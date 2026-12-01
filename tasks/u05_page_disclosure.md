# U-05-fix：装配前 module 失败的页级披露

> 状态：已完成。只改结果 notes，几何、拒因和 variant 计数未变；T1/T2 几何议题另记。

## ① 前因后果

U-05-recon/`a216ec1` 找回原输入 `outputs/hole571/b/probes/seed0.json` 与 CH343 三件套，
主代理复算确定：grid=2.5 时 lattice 残差全零，`usb_c` 的 534 label 拒因为真，原“错层”假设证伪。
真正缺口是 `pagecompiler.compile_page` 在 `_compile_modules` 失败时直接 return，导致
`ok=False/pages=0/ranked=0/rejected=0`，却没有一句“module 在装配前拒绝、页面变体未尝试”，
读者会把 rejected=0 误读成无拒绝/无失败。证据：`evidence/u05/recon.md`。

## ② 当前树状态

- HEAD `a216ec1`；工作树其他线未提交改动禁触，真机继续暂停。
- `pagecompiler.py` 开工 SHA-256 `C56515489154A5FA61A4908ADE496BE8C859DC568925CA58D3DEFDC83BF22897`，
  备份 `.tmp_u05_fix/before/pagecompiler.py`。
- 原输入 grid=5 八页几何 hash 固定在 `.tmp_u05_recon/reading.json`，主代理重跑逐字节一致。

## ③ 文件域与禁触清单

实现者只许：
1. `src/boardwise/engines/pagecompiler.py`（早期 failures return 前的一条 note 与必要注释）；
2. 新建 `tests/test_u05_page_disclosure.py`。

主代理拥有本任务书、`.tmp_u05_fix/`、`evidence/u05_fix/` 及引擎重录产物。禁止改
drawcompiler/CLI/其他测试/fixtures/docs/connector/TASKMAP/PROGRESS/handoff/draw-line、真机、git、
全量 pytest、删除或发布。不得改 `_compile_modules`、失败列表、variant 搜索、rejected/ranked、
grid、label 阶梯或任何几何。

## ④ 交付物与验收

### 合同

- 在 `_compile_modules` 返回非空 failures 后、return 前，向既有 `result.notes` 追加一条真话：
  这些 module compilation refusal 在页面装配前终止编译，**没有尝试任何页面变体**；
  `rejected=0` 表示 untried，不表示没有失败。拒绝数可使用实际 `len(failures)`，不得虚构模块数。
- `result.failures`、ok/pages/ranked/rejected、已有 notes 顺序（除末尾新增）和几何完全不变。
- 模块成功时不得出现该 note。文本须经现有 CLI/JSON notes 消费，不新增平行输出字段。

### 先红测试

用原 CH343 三件套、页框和 title keep-out：
1. grid=2.5：断言 ok=False/pages=0/ranked=0/rejected=0、原 USB1.B6 拒因仍在，并新增明确 note；
   生产改动前因无此 note 而红。
2. grid=5：ok=True，无此早期拒绝 note，八页几何 SHA-256 与原 reading.json 完全一致；
   既有 ranked/rejected 读数不变。
3. 不得用 monkeypatch 伪造 note 或失败；必须走真实 compile_page 和原输入。

### 测试、变异与引擎证据

- 聚焦：新测试、`tests/test_056_pagecompiler.py`、`tests/test_057_draw_page_cli.py`、
  `tests/test_548c3_page_port_members.py`、`tests/test_631b_disclosure.py`，独立 basetemp。
- 主代理至少两项变异：①删除/禁用新 note → 原输入用例红；②把 untried 改成错误计数/错误含义 →
  同一断言红。cp 备份→红→cp+SHA 恢复→绿。
- pagecompiler 变更后必须重录：`evidence/548P126/replay/replay.py` →
  `.tmp_631b/refresh_provenance.py` → `test_620a_replay_engine_current` +
  `test_618_p126_provenance`（应 7 passed）。两案例 ok/geometryEqual/layersIdentical/pinTipsIdentical
  必须全 true；若 notes 影响 replay，先停止查明，不篡改基线凑过。
- 本批无新几何候选，编译三关中的逐脚/视觉不适用；grid=5 的八个 hash 是负控，不称视觉通过。

## ⑤ 纪律与红线

零几何改动，不改拒因、不调 grid/GAP/预算、不删改宽旧断言、不 skip/xfail、不碰其他线文件。
单进程、带 timeout，不跑全量、不真机、不直删。主代理亲审 diff、独立测试/变异后只提交本批文件
及必要引擎 provenance 更新；不 push。

## ⑥ 预算与交卷格式

一个实现子代理，最多 40 步或 30 分钟。交回≤2000字：note 原文、前红、命令→真实汇总、
grid=5 八 hash 对照、变异与 SHA、未覆盖项。详细日志 `.tmp_u05_fix/`；无真实读数只能交停止。
