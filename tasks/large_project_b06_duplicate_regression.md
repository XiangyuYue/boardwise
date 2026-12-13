# B06 同页重号匿名回归调查（任务书）

> 状态：**主代理独立变异复验通过；当前代码已覆盖同页重号，生产零改动**

## ① 前因后果

外部 0.6.5 报告：一块大工程里同页放置两颗 `R2`（值不同），审查未报重号。当前
`src/boardwise/rules/connectivity.py` 的 `DuplicateDesignators` 与
`src/boardwise/parsers/schematic.py` 的重复位号分类（约 3006–3025 行）静态看已分别覆盖
「同页两次」与「同板跨页各一次」；552 的多单元豁免（`_one_device_several_units`）与 553
的跨板豁免也可能改变结论。总计划要求**先匿名同形复现**：不新增第二规则、不预设修复，
只用测试固定当前实现到底怎么读。B05 已完成，本批是 B06 的正确性闸。

## ② 当前树状态

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交。
- B01–B05 的未提交成果全部未动；`src/` 下既有的 `M` 项是开工前就存在的他人改动
  （开工快照逐项比对过），本批没有产生任何 `src` hunk。
- 规则与 parser 是他人既有实现，本批只读。
- 参照测试 `tests/test_552_multi_unit_designators.py`、
  `tests/test_553_cross_board_designators.py`、`tests/test_040_page_scope.py` 在场并已复跑。
- 派单点名的 `tests/test_554_designator_integration.py` **在工作树中不存在**；554 只有
  `tasks/554_designator_integration.md`（TASKMAP 记的是派生基线与差分合同集成，不是该
  路径的测试文件）。本批不伪造该文件，按现有三个参照测试执行并在证据中披露。
- 外部真实工程一律未读。

## ③ 文件域与禁触

本批只新建以下三个路径：

- `tests/test_large_project_duplicate_designators.py`
- `tasks/large_project_b06_duplicate_regression.md`
- `evidence/large-project-b06/REPORT.md`

禁触（逐项）：任何 `src/` 文件；其他 `tests/`（含 552/553/040/105 及既有断言）；
`tests/fixtures/`；`contracts/`；`dsh-plugin/`、`connector/`、`rust/`；B01–B05 的文档与
证据；真实工程、daemon、`git` 写、`rm`/`unlink`、全量 pytest。改生产会污染 B01–B05 的
混合工作树归属；读真实工程违反机密闸；删/移文件需要岳逐次点头。

## ④ 交付物与验收

新建的测试用测试内合成 EPRU（与 552 同一套 `_record`/`DOCHEAD` 写法，不跨测试模块
import），逐条钉住六矩阵：

| # | 形态 | 断言 |
|---|---|---|
| 1 | 同页两颗不同 `R2`，各有自己的 `Unique ID` | `duplicate_designators` 含 `R2`；`conn-duplicate-designators` ERROR；`cross_page_designators` 不含 `R2`；值相同/不同不改变结论 |
| 2 | 同板两页各一颗 `R2` | 走 `cross_page_designators` 路径报 ERROR，不冒充同页 |
| 3 | 合法多单元：相同非空 `Unique ID`/`Device`、不同 `partId` | 不报重号；两单元引脚并入同一 component；无 unproven |
| 4 | 两板各一颗 `R2` | 跨板事实保留；每板 `findings == []` |
| 5 | 缺身份的两份同页 `R2` | 不能当多单元豁免，仍 ERROR（5 种缺口） |
| 6 | `AddIntoPcb=false` / `AddIntoBom=false` | 原理图重号仍 ERROR；并从解析流确认标记确实落在两个放置上 |

验收命令（派单命令中 554 路径不存在，故按现有文件执行）：

```bash
.venv/Scripts/python.exe -m pytest tests/test_large_project_duplicate_designators.py -q --basetemp=.tmp_pt_b06_duplicate_iso
.venv/Scripts/python.exe -m pytest tests/test_large_project_duplicate_designators.py tests/test_552_multi_unit_designators.py tests/test_553_cross_board_designators.py tests/test_040_page_scope.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_b06_duplicate
```

**变异为何不适用**：本批没有生产 hunk（唯一新增是测试文件），没有可被变异成 `if False:`
的因果行；六条用例的红线是「当前实现的读数」，不是某次修复的证明。主代理后续可做独立规则
变异（例如把 `_rows` 的 `duplicate_designators` 循环短路，或把 parser 3020 分支置空），
复验本文件先红后绿；那属于主代理验收，不在本批交付内，本批不声称「已变异」。

## ⑤ 纪律与红线

不改生产、不读真实工程、不新增规则、不删宽/改旧断言、不 skip/xfail、不把多单元/跨板
豁免误用、不为证明旧现象伪造不同预期；不跑全量；不碰 git、daemon；不删除任何文件。

## ⑥ 预算与交卷

上限 25 步 / 20 分钟，先到先停。交卷带命令 → 原始汇总行 → 实际矩阵读数；未覆盖项与
554 文件缺失如实披露；结论只限当前代码（HEAD `d97ba0d` 工作树）。
