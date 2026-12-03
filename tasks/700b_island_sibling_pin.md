# 700B：子岛边界桩避开同件兄弟脚

> 状态：完成（由 700C/700D 补齐出口边界）。同件兄弟脚穿越已修复并有独立变异/视觉证据；假 no-clear 已由 700D 消除，真实 no-clear 负例保留注记且在交付视觉判废，不改变 compile/视觉分工。不是单群合同批，不关闭 feedback 视觉或整页目标。

## ① 前因后果

700A 在 P5 的 `isolation_transformer` 独立岛实测：`SEC_SW` 从 T1.S1 `(0,-60)` 直出到 `(0,-90)`，穿过同一只 T1 的 S2 `(0,-80)`，独立 `readability.check` 给 3 条 hard：`netlist-partition-mismatch`、`undeclared-junction`、`name-row-vertical`。主代理以公开生产入口独立重建并逐图复核，证据 `evidence/700a/MAIN-REVIEW.md` 与 `.tmp_700a/review/isolation_transformer.geometry.json`。本批只修“候选/回退桩未把同件其他网络的引脚当禁入”这一通用缺口；不新增功能 kind、不改分岛、不处理 feedback 视觉。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其他线的 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 改动禁触。
- 本线已新增 `tasks/700a_archipelago_p5_recon.md`、`evidence/700a/**`、`.tmp_700a/**`，均已完成并只作证据。
- `src/boardwise/engines/islandlayout.py` 当前无未提交改动，基线 SHA-256 `b52aa8047c6e200a0deed20a2680d220461b0ef56da119a0111faf8483c268f8`。
- P5 三输入 hash 与 `evidence/700a/BASELINE.md` 一致，只读。
- 700A 基线：`tests/test_536_archipelago_schema.py + test_538_island_compile.py` **68 passed**。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- 新建 `tests/test_700b_island_sibling_pin.py`；
- `.tmp_700b/**`、`evidence/700b/**`。

主代理只新增本任务书并做独立验收。禁止修改其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A 证据、P5 原输入和他人未提交文件。不得新建 builder/router/flag/text 子系统，不改 ROLES/kind/全局代价/页框/阈值，不手摆坐标。删除、git、真机、daemon、全量测试禁止。

## ④ 交付物与验收

1. 实施前 `cp` 备份 islandlayout 到 `.tmp_700b/` 并记录 SHA-256；新增测试先在未改生产上运行，保存**先红原文**。测试用内存合成器件/网络/profile，不依赖 `.tmp` 或真实工程容器。
2. 因果测试至少钉住：
   - 同件相邻异网脚（S1/S2 同轴、间距小于桩长）不会被边界桩穿过；
   - `derive_netlist` 中两脚分区不同、各自只有声明网名；`readability.check` 无 `netlist-partition-mismatch` / `undeclared-junction`；
   - 信号边界名有水平载体，不报 `name-row-vertical`；合法替代出口来自现有搜索，不写绝对坐标。
   - 一个无合法出口的负例仍须拒绝，不能在 least-damaging fallback 重新短接。
3. 实现优先把**其他网络的引脚**（包括同件兄弟脚）纳入现有候选与回退的同一禁入判断；排除当前网络/当前附着脚，不误伤合法同网连接。不得只针对 T1/S1/S2、网名或位号特判。
4. 用 700A 的 C 草案复跑实际 P5：目标 transformer 由 3 hard 转为 gate ok；其余 5 个已过岛的 plan 应逐字节保持 700A hash：primary `f00a8e24086fead09fb1d6146f07b85a9b26245cc3d17473dd62c2e6198381c1`、aux `c4a1e869b8156cbbb484457c6cd87921919e23c30a7f132de144e509b14a20e4`、output `46e366b9b88f1f6888795f63c1d9702e010701d2d7f9197e4bbcd9f4808daa79`、feedback `cd000210eb2e0e6134e02f9bb685bebb8830abf3f671278e71e9d0d1c10417bc`、opto `29ad44474a73a3f3f4506e6bde018cda939efc84c1f90cd4f5d8b28b6d49a87f`。若变化必须停下解释，不得直接更新基准。
5. 聚焦测试：新测试 + `test_536_archipelago_schema.py`、`test_538_island_compile.py`、`test_538_island_scope.py`、`test_520m_island_page.py`、`test_520j_islands.py`、`test_530a_island_flags.py`、`test_530c_island_routing.py`、`test_542_horizontal_label_carriers.py`，独立 `--basetemp=.tmp_pt_700b`；不跑全量。
6. 至少两项因果变异（例如：从禁入集合删掉同件脚 / 强制回退接受穿越）必须先红；每次 cp 备份恢复且 SHA-256 一致。保存变异前后测试原文。
7. 保存修后 T1 plan/SVG、gate/逐脚读数。子代理无视觉签字权；主代理亲看后才决定本批是否通过。feedback 和整页仍不宣称通过。

## ⑤ 纪律与红线

语义归属优先，复用现有 islandlayout 搜索与 readability 尺；机器闸和视觉闸不互替。不得删改宽既有断言、skip/xfail、放宽页框或以自写宽松检查替代生产尺。开发期只跑上述聚焦测试；不真机、不 git、不删除、不派下级 agent、不用 workflow。相同拒因两轮无新证据即停止交接。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤2000字：根因与最小 diff、先红→修后绿真实命令/计数、P5 六岛 hash/gate、两项变异 hash、聚焦测试计数、渲染路径、未覆盖项。没有先红、变异或渲染不得写“完成”。
