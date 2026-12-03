# 700D：边界桩腿忽略附着件自身 extent，名字盒不退让

> 状态：完成（单岛窄目标，主代理独立验收通过）。假注记消除且 62 几何不变；M1/M2 均先红并恢复，真实 no-clear 负例在交付视觉判废。不是变体 A，不改 no-clear 的 compile/视觉分工。

## ① 前因后果

700B 修复 length=null 脚尖漏登记后，T1 仍带假 `no clear way out`：`_stub_cost` 的 key[4] 把从附着件自身 extent 内起跑当成障碍。700C 证明 key[4]+key[5] 同放的变体 A 会把 SEC_SW 从 62 缩到 30并挤到 S1 脚名，主代理视觉拒收；只过滤 key[4] 的变体 D 则消除假注记、保留 62 和其余岛几何，负例真实注记仍在。证据：`evidence/700c/VARIANT-D.md`、`evidence/700c/MAIN-REVIEW.md`、`.tmp_700c/diff_plans_D.log`。本批只把 D 落入生产并用测试钉死，不能把“no-clear compile ok”改成另一套接受合同。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 是 700B 改动，SHA-256 `534123b373f9125224e4a7572cbb42205aec51ffd37a87c376490854c7392128`；主代理固定备份 `.tmp_700b/main-review/islandlayout.fixed.py`。
- `tests/test_700b_island_sibling_pin.py` 是本线新增未跟踪文件，当前 5 passed；不得改宽已有断言，只能追加 700D 因果测试。
- 700B 主代理聚焦 **163 passed**，P5 六岛 gate 全 ok；T1 `geometrySha256=298d1b68768fcbb6f65a00bcc701e7c9fed50709ec6c0412ba647d5c169e0cfc`。
- 700C 只读探针在 `.tmp_700c`，生产尚未包含 D。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- `tests/test_700b_island_sibling_pin.py`（只追加，不改既有五条测试）；
- `.tmp_700d/**`、`evidence/700d/**`。

主代理只新增本任务书并独立验收。禁止改其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A/B/C 证据、P5 输入。禁止 git、删除、daemon、真机、全量测试；不得改 kind/ROLES/阈值/页框/搜索顺序，不新建 router/placer，不转 agent-adjusted。

## ④ 交付物与验收

1. 实施前 cp+SHA 备份当前生产与测试到 `.tmp_700d`；新增测试先在未改生产上运行并保存先红。
2. 实现变体 D：在 `_name_one_net` 以 `attach.part_id` 派生 `leg_others`，两处 `_stub_leg_hits`（直立与折角）使用它；**名字盒 key[5] 继续用完整 `others`**。body 仍由 key[3]、兄弟脚仍由 key[1] 防护。
3. 追加测试必须钉住：
   - 正例不再有 `no clear way out`，SEC_SW 仍 `(0,-60)→(62,-60)`、label bbox 不变；
   - 700B 负例的真实注记仍在且桩不变，证明 key[5] 未放宽；
   - `derive_netlist`、水平名字载体、无非法 T 结等 700B 安全性质不退化。
4. 实际 P5 复跑：六岛 gate 全 ok；T1 无假注记，`geometrySha256` 仍为 `298d1b…0cfc`，段/标签不变，plan 文件只允许 notes 少那一行；其余五岛 plan hash 与 700B 完全一致。primary SW 不得翻向，opto LED 不得缩短。
5. 聚焦测试沿用 700B 的 9 文件（含新追加测试与 `test_542_horizontal_label_carriers.py`），独立 `--basetemp=.tmp_pt_700d`；不跑全量。
6. 两项主因果变异：
   - M1 去掉 `leg_others`（回到 C）→ 正例假注记回来，新增测试先红；
   - M2 把 key[5] 也改为 `leg_others`（退化成 A）→ SEC_SW 变 30，几何断言/负例保守断言先红。
   每次 cp 固定备份恢复并 SHA-256 一致，保存日志。
7. 保存修后 T1 plan/SVG/gate、六岛 hash 和 notes diff。主代理亲看后才签收；不宣称整页/装配/真机通过。

## ⑤ 纪律与红线

机器闸与视觉闸不互替；电气非法仍 compile 拒绝，真实文字不可读保留注记并由交付视觉拒绝。不得改宽既有断言、skip/xfail、改测试凑过或删除 no-clear 负例。单进程探针带 timeout；不真机、不 git、不删除、不派下级、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，交回≤2000字：最小 diff、先红→修后绿命令/计数、P5 六岛 hash/geometry/notes 差异、两项变异与恢复 hash、聚焦计数、渲染路径、未覆盖项。缺先红、变异或渲染只能交停止/未验收。
