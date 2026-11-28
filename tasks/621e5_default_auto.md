# 621E5 — 默认切换 auto（任务书）

- 状态：**合同已冻结，实现中**。
- 归属：审查线；`core/reviewmath.py` 模式默认值变更按 shared 集成锁单独复审。
- 上游：`tasks/621_review_rust_migration.md` §4「621E 就绪评估」更新——四条阻断消除后
  剩余的唯一议题，岳已点头（2026-11-26）。
- 前置证据：621E1（三分发携带+握手）、621E2（auto 回退差分验收）、621E3（集成全量）。

## 1. 变更内容（唯一生产行为变化）

`BOARDWISE_RUST_REVIEW` **未设置或为空时，默认从 `off` 改为 `auto`**：
Rust 支持的切片默认先试 Rust，具名失败回退 Python（语义已由 621E2 验收）。
`off`/`require`/`auto` 三个显式值语义一字节不动；`off` 保留为调试/回滚选项。
不删任何 Python 实现（退役走 621E4 顺序）；不做发布；不改任何 Finding/报告/退出码。

## 2. 设计裁定（主代理）

- **不用 conftest 全局遮罩**：测试不在 conftest 里强制 off——默认 auto 是真实生产行为，
  测试套应该在默认路径下跑。凡 pin 后端特定行为（Python 调用次数、进程数、
  monkeypatch Python 函数）的测试，必须**显式声明后端**（`MODE_ENV=off` 或 require/auto），
  这是测试自身的缺陷修正，不是为切换让路。
- **无二进制机器的可移植性**：默认 auto 在无 Rust 二进制的环境自动回退 Python，
  测试套在无 cargo 的机器上仍绿（回退语义已验收）。require 测试继续要求二进制。
- **握手成本**：每个 Python 进程对同一二进制至多一次握手（记忆化），全量套件的
  进程增量按批记录，不预设墙时目标。

## 3. 测试重锚规则

- 模式面：`test_621b` 的默认模式钉改为「unset/空串 → auto；off/require/auto 显式值不变；
  其他值仍具名拒」。新增默认行为钉：unset + 真二进制时 Rust 切片真实接合（进程计数），
  findings 与显式 off 逐字节一致。
- 后端敏感测试（全量跑出来的新红）逐个归类：
  - pin Python 语义（如 `ipc.required_spacing_mil` 计数、`measure._net_shapes` patch）→
    显式 `off`；
  - pin 进程数/批次数而未声明后端 → 按测试本意显式声明；
  - 行为对拍（findings 等值）本应后端无关，若红了说明 auto 回退/成功路径与 off 有分歧——
    **这是真 bug，停下来查，不许改测试凑绿**。
- 既有 621 系列显式 off/require/auto 的测试不动。

## 4. 验收

1. ROBOT：`review --view pcb` 默认运行（unset）== 显式 off == 显式 require 逐字节一致；
   无二进制（`BOARDWISE_RUST_BIN` 指向不存在路径）默认运行 == off 且零污染。
2. 集成全量一次四线（pytest `-n 6 --dist loadfile` + durations/JUnit、connector、DSH、
   Rust）；本批新红逐个归类修复后聚焦复验，需要复跑全量按全量闸最多一次并说明原因。
3. 主代理两项变异（默认被改回 off 而测试未察觉、auto 回退被静默吞并）先红后
   cp+SHA-256 恢复。
4. 文档：本文件 §5、母计划默认切换裁定、TASKMAP、review-line、PROGRESS、
   docs/rust-platform（默认段）、`core/reviewmath.py` docstring。

## 5. 验收记录（2026-11-26）

- **切换落地**：`backend_mode` unset/空串/纯空白 → `auto`；`off`/`require`/`auto` 显式值
  一字节不动；`off` 保留显式调试/回滚。`core/reviewmath.py` 与 `rules/reviewmath.py`
  docstring 同步新口径。未动 conftest（无遮罩）。
- **测试重锚**：621D2–D6 共 **28 处** off 本意 `delenv(MODE_ENV)` 全部改显式 `setenv("off")`
  （逐条分类，无例外）；621d6 另 3 处答复校验用例按本意显式声明 off；`test_621b` 默认钉、
  621e1/e2 的 unset 依赖点按新默认重锚；新增 `tests/test_621e5_default_auto.py` 6 例
  （默认面/显式值/非法值/默认真实接合 Rust/无二进制默认==off 零污染/显式 off 零进程）。
  重锚过程均保留中间态红读数（8 failed→299 passed、15 failed→306 passed），无断言削弱。
- **ROBOT 对拍**（主代理，`review --view pcb`）：**default == off == require 逐字节一致**；
  无二进制（`BOARDWISE_RUST_BIN` 不存在路径）默认 == off，stderr 零字节。
- **集成全量一次**（42:52，附 JUnit `.tmp_perf_pytest/junit-621e5.xml`）：
  Python **13844 passed / 19 failed / 27 skipped / 2 xfailed**。**默认切换未引入任何
  后端敏感新红**——19 条中 18 条为其他线既有/新增红（540c×4、620a×2、548/543×10、
  133c×1、548p44×1 新增），唯 126a 因 E5 改 `rules/reviewmath.py` docstring 指纹再动，
  已按惯例追加审计记录重钉（direct `47f7603c`、recursive `ed01a9f4`），聚焦复验
  **15 passed**。未复跑全量（本批新红已定位修复，其他线不陪跑）。
- **其余三线**：connector **926 passed / 0 failed**（typecheck 绿）；DSH **218 passed /
  1 skipped**（typecheck/build 绿）；Rust **392 passed / 0 failed**（fmt/clippy 绿）。
- **主代理变异两项**（先红后 cp+SHA-256 恢复并复绿 47 passed）：① unset→off（切换被
  回退）→ 红 3（模式面+行为面+621b 默认钉）；② unset→require（默认无回退）→ 红 2
  （默认面+无二进制默认用例）。恢复 SHA `b750654b…e61f46` 一致。
- **未覆盖（具名）**：默认切换的 exe/pip 发布件验收属发布批（未发布）；非 Windows
  实测；daemon 常驻进程默认路径画像。621E4 的 Python 退役未启动（等默认切换发布验收
  后逐批批准）。无 git 写、无发布、无 Python 删除。

## 6. 边界与未覆盖

- 默认切换**不是**发布：exe/pip 的默认切换发布件验收由发布批另行执行，621E4 的
  Python 退役在那之后才逐切片批准。
- 其他线既有红项（621E3 记录的 17 条）按 owner 披露，不陪跑。
- 非 Windows 平台不实测；daemon 常驻进程的默认路径画像另列。
