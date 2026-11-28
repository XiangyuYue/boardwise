# 621D1 — shared 净间距与铺铜连通的首个几何垂切

- 母计划：`tasks/621_review_rust_migration.md`；前置 621A/B/C 已验收。
- 状态：**D0/D1 实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 归属：shared 集成锁。两个真实消费者是 `pcb-voltage-spacing` 与 `core.measure.pour_connectivity`。
- 默认仍 `off`；只许 `off` / `require`，不开放 auto，不改 exe/pip 打包。
- 非目标：不一次翻译整个 `core/measure.py`，不改几何判据/Finding/verdict，不碰 draw/daemon。

## 1. 已冻结基线与规模

公开 ROBOT + 既有 intent：

- `pour_connectivity(GND)`：**1 island / 295 members**；连通结果+三组净距六变体+
  shapeCounts/voltagePairs 的 canonical SHA-256
  `509fdc4fc5af3abea61b7f36fe543a2803500fd401ca56334f2eb2333bede1a4`，载荷 `.tmp_621d/baseline.json`。
- shape 数：GND 295、VCC 97、+12V 37；3 个净对。四组 `sameLayerOnly × ignoreWithinComponent`
  变体共 **172476 个内部候选对**（不是输出查询数）。
- 同层距离：GND/VCC `5.984311154065651`、GND/+12V `11.589982279204524`、
  VCC/+12V `14.09516828215528`；plan-view 前两对均为 0（跨层投影，不表示短路）。
- 621C 的 VoltageSpacing 完整 Finding 基线继续为 `3825637434044742e6e28a812e18f76b63ab1af8742b744f1d9d9695a339069d`。
- `test_88f` 既有真板锚：1 island/295 members、面积/层集合、同层净距与 segment-call 上限；
  off 不得改变这些调用和性能口径。

## 2. 先把通用进程底座下沉到 shared（D0）

新增 `core/reviewmath.py`（shared，stdlib only）：

- 拥有 `ReviewMathBackendError`、`backend_mode`、`binary_candidates`、`resolve_binary`、
  默认 `_run_process` 和 `run_document`；不包含任何 IPC/几何业务判断。
- `run_document(document, *, command='review-math', environ=None, process=None, resolver=None,
  item_ids=None, max_items=4096, max_input_bytes=4MiB, timeout=30.0)`：
  序列化 allow_nan=False、重复 id/数量/字节上限、argv+stdin/stdout、非零/stderr/坏 JSON。
  返回解析后的 JSON；schema 和业务行校验留给调用方。
- `process` / `resolver` 是可注入的既有函数签名，供现有测试 monkeypatch；生产默认使用 core 自身。
- `rules/reviewmath.py` 保留 Width/SpacingQuery、payload 与响应业务校验，core 的函数以 alias/
  薄包装复用。现有 `reviewmath._run_process` / `resolve_binary` monkeypatch 面必须继续有效。
- `contracts/module-owners.json` 新 shared 模块，owner 活跃计数 166→167；layer 闸不得出现
  shared→review。TrackAmpacity/VoltageSpacing 的 621B/C 全部测试必须原样通过。

## 3. 几何文档（`boardwise.review-geometry/1`）

```json
{
  "schema": "boardwise.review-geometry/1",
  "name": "pcb-voltage-spacing",
  "shapes": [
    {"radius": 0.0, "layers": [1], "component": "", "isPour": true,
     "rings": [[[0.0, 0.0], [100.0, 0.0], [100.0, 100.0], [0.0, 100.0]]]}
  ],
  "clearances": [
    {"queryId": "c0", "a": [0], "b": [1], "sameLayerOnly": true, "ignoreWithinComponent": false}
  ],
  "connectivities": [
    {"queryId": "u0", "shapes": [0, 1]}
  ]
}
```

- shape 索引就是数组下标。`rings` 已由 Python `_shape_rings` 归一化：`[outline, void…]`；
  非 pour 也统一为该形状的点环。`component` 用于 ignoreWithinComponent，layers 可含内部 -1。
- **Rust 从 rings/radius 重建** bbox、ring boxes、witness、排序 edges、min_xs、maxDx，
  不相信调用方预计算值。Python 保留原 `_Shape` 的身份/label/pin/component，不把业务身份塞进内核。
- clearance 输出逐 queryId：`{queryId, a, b, distance}`；无可测最近对时三者全 null。
  distance 是 `_best_pair` 的 capsule 距离；`a/b` 是最近 shape 索引，不输出 inf。
- connectivity 输出逐 queryId：`{queryId, touching:[[i,j],…]}`，只含 connectivity=True 且
  共享层的接触对，顺序与原双重循环一致。Python 继续 union-find、area 和 island 组装。
- 根/行字段封闭；queryId 唯一；索引越界、非有限数、错类型、重复 id 都拒绝。
  空 rings 与空 shape 数组必须保持原错误/空结果，不发明 inf 或 0。

## 4. Rust 内核与进程上限

新增内部 `boardwise-cli geometry`（stdin/stdout，不读仓库 schema）：

- `_edge_distance` 的 box-bounded sweep、`_capsule_distance`、solid containment（outline−voids）、
  `_best_pair`、`_touching` 逐行对齐 `core/measure.py`。off 的 Python 仍是行为权威。
- 最近对遍历顺序与 `<` / `>=` / epsilon 完全保留，确保同距时身份不翻转。
- 上限：4096 个输出查询、64 MiB 输入、60 s 适配器超时；另以
  `MAX_INTERNAL_PAIRS=16_000_000` 限制所有 clearance 的 `len(a)*len(b)` 与 connectivity
  `n(n-1)/2` 之和，Python/Rust 均在计算前拒绝。ROBOT 172476 远低于此上限。
- 成功输出 `boardwise.review-geometry/1`；错误 stdout 空、stderr `boardwise.cli-result/1`、exit 2。
- 不新增第三方依赖，不改 `review-math`、621A differential 或既有 Rust 行为。

## 5. Python `core/measuremath.py`（shared）

- 负责 `_Shape`→rings payload、响应身份/索引/有限 float/null 校验，以及 ClearanceResult 重建。
- `clearances(board, queries)`：`queries=(netA,netB,sameLayerOnly,ignoreWithinComponent)`；
  每个 net 的 shape records 只建一次，多个变体共享，返回同 key 的 ClearanceResult|None。
- `touching_pairs(shapes_with_ids)`：复用 pour_connectivity 已建 records，返回原顺序接触对集合。
- 所有后端错误只走 shared `ReviewMathBackendError`，不静默 Python fallback。

## 6. 两个真实消费者接入

### A. VoltageSpacing（一次 check 一批）

- `off` 保持 `_gap` 原 net_clearance 调用与 monkeypatch 面。
- `require` 在 `check` 中为所有 priced net pairs 预生成 **四个变体**：
  `sameLayerOnly∈{false,true} × ignoreWithinComponent∈{false,true}`，一次调用 measuremath.clearances。
- `_gap` 仅查 map：先 sameLayerOnly=true；为 None 再读 false，并保留原 shares_a_layer 过滤。
  pitch 的 ignore=true 结果已经同批存在，不得再开进程。`_one_pair`、Finding、judged 查询不变。
- 这是 12 个输出查询（3 净对×4），内部 172476 候选对；不是 172476 个输出或进程。

### B. pour_connectivity（一次函数调用一批）

- `off` 保留原 bbox coarse reject + `_touching` + union-find。
- `require` 复用已建 shapes_with_ids，一次取回 touching pairs，再由原 union-find/area/island
  代码组装。不得每个 shape pair 起进程，不改 island_id/element_ids/area/layer_ids。

## 7. 文件域与分批

1. D0：`core/reviewmath.py`、`rules/reviewmath.py`、owners/test_owner；只下沉底座。
2. Rust：`core` 新 geometry 模块、CLI main/tests；不改 Python。
3. Python：`core/measuremath.py`、`core/measure.py`、`rules/pcb/ipc.py`、owners/test_owner、
   新 `tests/test_621d_geometry_rust.py`。不得改其他生产模块/fixtures/golden。

每侧先 `cp` 备份到 `.tmp_621d/backups/<side>/`，日志/探针放 `.tmp_621d/`。
文档与总台账由主代理收口。禁止 git 恢复混合工作树。

## 8. 验收矩阵

- off：621A/B/C、88A–F、038V、125b/127b/#85/126C 原测试与 monkeypatch/segment-call 不翻转。
- Rust 小形状：segment/disc/stadium/convex/pour holes/void containment/cross-layer/empty edges/
  同距身份/ignore component/同层过滤；与 Python 原函数对拍。
- ROBOT：`clearances` 六变体与 `.tmp_621d/baseline.json` 一致；pour_connectivity 1/295、
  面积/层集合一致；VoltageSpacing 完整 Finding SHA `38256374…` 不变。
- 进程：VoltageSpacing 每 check 一批、pour_connectivity 每次调用一批；off 零 Rust。
- 负例：坏 schema/索引/类型/非有限/重复 id/空边/超时/非零/坏响应/超输出查询/超内部对数，
  不得回退 Python；错误仍走 rules_errored。
- 测试：新 621D + 621A/B/C + 88A–F/038V/125b/127b/#85/126C/540c/owner/layer/doc；
  Cargo fmt/clippy/test，跨语言实跑非 skip。日常不跑全量。
- 主代理至少两项变异：off 意外走 Rust、漏 pitch 外部变体、连通/净空 containment 混淆、
  同距身份或查询上限破坏；先红后 cp+SHA 恢复。
- 性能：ROBOT 的 VoltageSpacing 与 pour_connectivity 各交替三轮，记录 median、输出查询数、
  内部候选对数；保留 88F off 的性能闸，不预先宣称加速。

## 9. 完成定义与未覆盖

完成只表示「两类真实消费者在源码 require 模式共享 Rust 几何内核，结果与 Python 一致」。
不表示整个 measure.py 迁移、默认 Rust、auto、exe/pip 打包、全量通过、V3 真机、
多板/CBB/在线额外覆盖。后续 parser/model 与 621E 不在本批启动。

## 10. 验收记录（2026-11-25）

- **D0 底座**：新增 shared `core/reviewmath.py`，统一 mode/binary/timeout/JSON/process 与注入点；
  `rules/reviewmath.py` 保留查询和业务校验，621B/C 的 monkeypatch 面不变。新增 shared
  `core/measuremath.py` 后 owner=168，layer 方向无 shared→review。
- **Rust 几何**：`geometry` stdin/stdout 不读仓库 schema；rings 重建派生数据，实现 sweep、
  capsule、solid containment、best_pair、touching 和 16M 内部候选上限。CPython `vector_norm`
  等价 `python_hypot` 保留当前浮点读数；主代理审查发现的 sweep `.min` 已修为 max 并加方向回归。
- **Python 主代理终验**：联合 621A/B/C/D、88A–F、125b/127b/#85、126C/516、540c、owner/layer/
  doc/hygiene、126a/017 → **913 passed / 4 failed in 31.22s**。4 红全是 `test_540c_contracts`
  的既有其他线 `cli.py` help/argparse 合同漂移，本批未改 CLI，不称全绿、不陪跑。
  新 621D **52 passed**（含 int/另一端数组夹带负例），88F **19 passed**，指纹 **134 passed**。
- **Rust 主代理终验**：默认并行 `cargo test --workspace` **241 passed / 4 ignored / 0 failed**；
  fmt/Clippy 零告警，`geometry` CLI 8 例通过。621A 旧差分仍 17/17，SHA `66438406…833`。
- **两个真实消费者**：ROBOT 六变体及 `.tmp_621d/baseline.json` canonical SHA
  `509fdc4fc5af3abea61b7f36fe543a2803500fd401ca56334f2eb2333bede1a4` 完全一致；
  `pour_connectivity` off==require，1 island/295 members、area/layers 不变；VoltageSpacing
  完整 Finding SHA `38256374…` 不变。每次 check 一个 geometry 进程、12 个输出查询，
  内部 172476 候选对；pitch 外查同批，pour 每次调用一个进程，off 零 Rust。
- **性能（交替三轮、去首对）**：pour off median **3.72966s**、require **1.42892s**；
  VoltageSpacing off **1.39595s**、require **1.07519s**。仅该公开样本读数，不外推加速比，
  默认仍 off。证据 `.tmp_621d/compare-results.json`。
- **主代理独立变异**：off 也走几何 Rust 得 1 failed；axis-gap max→min 得 1 failed；
  distance 放宽为 int/float 得 1 failed。均先红后 cp+SHA 恢复，恢复后才有上述全绿门禁。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包；auto 未开放，其他 measure 消费者、
  多板/CBB/在线未因此获得额外覆盖。下一批 621D2 进入 canonical DesignModel/PCB 几何合同，
  不在本批夹带。
