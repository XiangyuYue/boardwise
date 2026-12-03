# 电路语义投影（`boardwise.circuitSemantics/1`）

> 563B。状态：563A/B 聚焦验收完成（246 passed）；最终闭环修复、测试与本文档仍在工作树，未提交。
> 任务书：[`tasks/563_netlist_semantics.md`](../tasks/563_netlist_semantics.md)。
> 上游读取与实例身份：563A 的 [`src/boardwise/core/netlist.py`](../src/boardwise/core/netlist.py)。

这份文档只描述**已实现**的投影，不描述计划中的电路理解。它是一份
**拓扑事实的投影**：网表说了什么就记什么，能派生的只有
`two_pin` / `parallel` / `series` 三条，其余全部落进 `unknowns`。

> **652 两线出口**：`boardwise review-net`（审查线）与 `boardwise draw explain`（绘制线）
> 已落地——四组互斥参数（--summary/--net/--part/--from+to）直接调用本页的
> `NetlistView`/`compile_semantics`，输出 `boardwise.netQuery/1`，退出码 0/2/3；
> DSH 薄工具 `boardwise_review_net` / `boardwise_draw_explain` 同步注册。
> 验收见 [`tasks/652_netlist_query_layer.md`](../tasks/652_netlist_query_layer.md) §5。
>
> **697 双端实例身份**：`--source-id` 仍是「一个 id 约束 from 与 to 两端」；新增
> `--from-source-id` / `--to-source-id` 各约束一端，因此同一 host 内重复位号的两个实例
> 可以互问（`U15@p1.1` 对 `U15@p2.8`）。两者是同一个身份来源，不得同用；新 flag 只服务
> `--from/--to`，空白值 exit 2 且不读模型。JSON 形状与 relation 阶梯不变，from/to 的
> `source_id` 是各自实际解析到的实例。任务书：
> [`tasks/697_net_query_endpoint_identity.md`](../tasks/697_net_query_endpoint_identity.md)。
>
> **698 多板显式选板**：一个网表就是一块板，所以多板工程**必须点名**——
> `review-net`/`draw explain` 新增 `--board UUID`，只按容器 BOARD 的 `uuid` 逐字匹配
> （title、页 uuid、序号、位置都不是地址，空白值也不当"第 0 块"），命中多块按名拒绝
> （`ambiguous-board-uuid`，不取第一块）；未给 flag 时单板输出与 698 前逐字节相同、多板沿用
> 既有 `multi-board-project` 拒绝。选中成功才在顶层加 `board:{uuid,title,pageUuids}`，
> `schema`/四组 query/relation/成员字段一律不变；选中的板若 0 器件 0 网仍退 3 并在消息里点名
> uuid。选板在 CLI 层做一次（`core.netlist.project_netlist_view` 是唯一实现），
> `answer_query`/`answer` 仍只收一个 view。**不做**：CBB 块内部展开、`--interconnect`、
> 跨板同名相连、声明边投影。任务书：
> [`tasks/698_board_net_query.md`](../tasks/698_board_net_query.md)。

## 1. 入口

```python
from boardwise.core.circuitsemantics import (
    SCHEMA, SCHEMA_HEADER, SemanticProgram,
    compile_semantics, verify_semantics, roundtrip_members,
)
```

| 名字 | 语义 |
|---|---|
| `compile_semantics(view: NetlistView) -> SemanticProgram` | 纯函数，无 I/O、无 bridge、无文件。同一 view 编译两次结果逐字节一致 |
| `SemanticProgram.as_dict()` | 整个程序的**深拷贝**；改它不影响已编译的程序 |
| `SemanticProgram.to_c()` | 确定性类 C 文本投影，首行 `// boardwise.circuitSemantics/1` |
| `verify_semantics(view, program)` | 重新编译并**整体**对拍；被改过的程序返回 `False`，不抛模糊异常 |
| `roundtrip_members(view, program)` | 只对拍原始逐脚/逐网事实（`parts`/`pins`/`nets`/`unconnected`） |

`program` 可以是 `SemanticProgram`，也可以是普通 dict（例如 `program.as_dict()`
被改过之后）。类型不对、结构不认、字段被删，一律 `False`。

## 2. 结构

```text
schema       "boardwise.circuitSemantics/1"
parts[]      {designator, source_id, pin_count}       —— 每个实例一条，同名实例不合并
pins[]       {designator, number, source_id, pin_key, name, net}
nets[]       {name, members:[{designator, number, source_id, pin_key}]}
unconnected[]{designator, number, source_id, pin_key} —— 空网引脚（NC），不是错误
relations    {two_pin[], parallel[], series[]}
unknowns[]   {kind: ambiguous_designator|unproven_net|cycle, ...}
```

`parts`/`pins`/`nets`/`unconnected` 是**回验底座**：不是给人看的摘要。

- 同名实例（重复位号、跨页同名）各占一条 `parts`，脚上带自己的
  `source_id`/`pin_key`；同一实例里同号不同 `pin_key` 的两脚仍是两脚。
- `net.members` 保留来源顺序与重复实例，也保留 `model.nets` 里**模型已无法解析**
  的成员（`source_id=""`、`pin_key=""`）——那是模型的事实，不编造、不删除。
  这类成员不进 `pins`（没有可寻址的脚），但 `nets` 照样列。
- `unconnected` 只列空网脚。**有名字的单脚网不是 NC**，它是意图，进 `nets`。
- 引脚 `name` 只写文档**拼出来的**名字；文档没拼就写 `""`，不借脚号充名。

## 3. 派生：只有三条

### `two_pin(part, pins=[...])`

唯一位号（不在 `ambiguous_designators()`）且**恰好两脚**的器件。每条记录两端脚的
`number`/`pin_key`/`name`/`net`。**不表示方向、不推断电阻/电容/二极管类型**；
一端空网也照样是两脚器件（空网留在记录里，由下面的派生拒绝它）。

### `parallel(parts, between)`

至少两个合格的 `two_pin`，其两个**非空、不同、且非 unproven** 的网组成同一个
无序对。一组一条。`between` 里的两个网只做规范化排序，**不是方向**。

### `series(parts, nets)`

合格 `two_pin` 通过「**只含两个不同器件引脚**、属于两个不同合格器件、且非 unproven」
的内部网串成**极大简单链**。链的端网不能是这种二度网；链里不重复器件、不重复网。

`nets` = `[起点端网, *内部网, 终点端网]`，所以 **`len(nets) == len(parts) + 1`**：
只看 `series` 就能读出整条链从哪里起、到哪里终。端网**可以是空字符串**（那一端悬空），
空端网原样保留，不为了过滤空网而丢掉端点。`nets` 顺序是拓扑顺序，不是电压/信号流；
正逆两向按器件身份取规范向（小的在前），规范化时 `parts` 与完整 `nets` **同步反转**。

三条拒绝规则，逐条都有反例测试：

1. **MID 上多一脚即不是链节**：三脚网不是二度网，R1–MID–R2 不成立。
2. **两器件两端同网（或两端都悬空）不是链**：那是并联/悬空对，`parallel` 或
   `unconnected` 已经说过；两元链若两端落在同一个网，成链就是重复叙述。
3. **链端落在 unproven 网上的链不发**：端点靠「同名焊接」而来就不是证过的端点。
4. **两端网相同即闭环，不是链**：`parts >= 3` 且两个端网是同一个非空网时，候选链
   两端落在同一网上——三者成环，第三个引脚只是让该网不再是二度网，不能把环变成串联；
   且链「不可重复网」，重复端网本身就不合法。此时不发 `series`，改记 `unknown` 的
   `cycle`：`parts` 沿候选链，`nets` = 内部网 + 闭合的那个端网，`len(nets)==len(parts)`
   且每个网不重复。两器件两端同网仍只由 `parallel` 说一次，不多记 cycle。

## 4. `unknowns`

| kind | 含义 | 作用 |
|---|---|---|
| `ambiguous_designator` | 该名字对不上唯一实例（重复位号 / 同名校页） | 该名字不进 `two_pin`/`parallel`/`series`，原始脚网全保留 |
| `unproven_net` | `model.unproven_nets` 声明的网（附带 pages） | 该网不做任何派生 |
| `cycle` | ≥3 个 `two_pin` 组成的纯环，或两端同网的候选闭环（`parts` 环绕顺序、`nets` 每器件一条，`len(nets)==len(parts)`） | 不硬选起点发 `series` |

两个器件两端同网的那种「2 元环」就是并联，由 `parallel` 说一次，不重复记成环。

## 5. `to_c()` 文本

```text
// boardwise.circuitSemantics/1
part("R1", "r1", pins=2);
pin("R1", "1", "r1", "1", "1", "A");
net("A", ["R1.1@r1#1", "R3.1@r3#1"]);
unconnected("R5.1@r5#1");
two_pin("R1@r1", ["1#1:A", "2#2:MID"]);
parallel(["R3@r3", "R4@r4"], ["A", "B"]);
series(["R1@r1", "R2@r2"], ["A", "MID", "B"]);
unknown("ambiguous_designator", "U15");
unknown("unproven_net", "VCC", ["page-a"]);
unknown("cycle", ["R1@r1", "R3@r3", "R2@r2"], ["N3", "N2", "N1"]);
```

`two_pin` 的脚 token 是 `脚号#pin_key:net`（`pin_key` 为空则省掉 `#`），所以同一
`source` 里同脚号不同 key 的两脚在文本里仍是两条（`1#1:A` 与 `1#2:B`）；`source` 在
part token 里。其余脚 token 是 `位号.脚号@source_id#pin_key`（空字段省略）。所有字符串字面量用
`json.dumps(..., ensure_ascii=True)` 转义：含引号、反斜杠、换行的网名不能伪造一行
新语句，非 ASCII 字符转成 `\uXXXX`，所以同一程序的字节在任何编码下都一样。

**本批不提供 C 解析器**：文本是给人/外部工具读的投影，不是第二套输入格式。

## 6. 明确不做

- 不从网名或形状推断 `decap` / `filter` / `driver` / `opamp` / `power_path` /
  地电源功能 / 信号方向 / 跨板同名相连。后续语义必须另立证据合同。
- 不做 CBB 内部展开、不做多板合流、不做 041 的 S3/S4。
- 不加 CLI / bridge 动作 / Connector / DSH 工具 / Rust 主流程；不改
  finding/severity/verdict、布局、网表成员或报告。
- 不改 563A 的读取与查询语义（`core/netlist.py` 本批零改动）。

## 7. 自检

```bash
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest \
  tests/test_563_circuit_semantics.py tests/test_563_netlist_view.py \
  tests/test_owner_rules.py tests/test_layer_rules.py \
  -q -n 4 --dist loadfile --basetemp=.tmp_pt_563b
```

覆盖：同名实例不合并、同号不同 `pin_key` 不丢、MID 三脚不产串联、只有一端相同不并联、
unproven 不派生、重复位号原样保留但不派生、单脚命名网 ≠ NC、纯环记 unknown、
删 unknown/relation/NC 即验证失败、`to_c` 字节一致且带关键关系。
每条 `series` 都断言 `len(nets) == len(parts) + 1` 且端网完整（含 `""` 端网），
链与并联并存时两条关系各自出现一次，`two_pin` 文本里同号不同 `pin_key` 两脚都在。

## 8. 器件 kind 投影（`boardwise.partKindProjection/1`，563C）

563B 只做拓扑，一种器件与另一种在文档里没有区别。563C 补的是**器件判型的证据**
——不是电路功能：`kind` 是这颗器件**被声明成什么**（`resistor`/`capacitor`/`ic`/
`unknown`…），`basis` 是哪个信号说的（`shelf`/`metadata`/`prefix`/`pin-floor`/空），
`reason` 是 `core.partkind.classify_part` 给出的那一句原话。

```python
from boardwise.core.circuitsemantics import (
    PART_KIND_SCHEMA, compile_part_kinds, part_kind_for,
    part_kinds_to_c, verify_part_kinds,
)
```

| 名字 | 语义 |
|---|---|
| `compile_part_kinds(view, *, library=None) -> dict` | 纯函数：`{"schema": "boardwise.partKindProjection/1", "parts": [...]}`，按源顺序**每实例一条** |
| `part_kind_for(view, designator, source_id)` | 两个出口按**已解析实例**取同一记录；不重新解析歧义位号，取不到返回 `None` |
| `part_kinds_to_c(projection) -> str` | 首行 `// boardwise.partKindProjection/1`，每条 `part_kind("REF@source", "kind", "basis");` |
| `verify_part_kinds(view, projection, *, library=None) -> bool` | 重算并**整体**对拍（同一套 `_strict_equal`）；改 kind/basis/reason/pin_count/身份、删或乱序一条都 `False` |

记录形状：

```text
parts[]      {designator, source_id, pin_count, kind, basis, reason}  —— 每个实例一条
```

```text
// boardwise.partKindProjection/1
part_kind("U3@u3", "ic", "metadata");
part_kind("U4@u4", "resistor", "metadata");
part_kind("Z9@z9", "unknown", "");
```

**判型只有一个来源**：词表、读取顺序（货架 → 立创元数据 → 器件自身文字 → 位号前缀）、
三脚 IC 下限全部是 `core.partkind` 的，本投影只把答案、`basis` 和 `reason` 并排放好；
`unknown` 与空 `basis` 照实保留，不编理由。

**两条源的适配**：

- raw `Netlist`：只按 `core.candidate.candidate_from_netlist` 的既有口径取
  `Value` / `Supplier Footprint`（缺则 `Footprint`）/ `Manufacturer Part` /
  `DeviceName`，经 `partkind.declarations_of` 读成 `PartDeclarations`；不复制词表。
- `DesignModel`：直接读其 `Component`（`declarations_of`）。

**不读货架**：`library` 只能由调用方显式传入；两个 CLI 本批都不传，因此没有默认货架、
没有文件/网络 I/O。显式传入时，这一条会作为 `classify_part` 的 `component` 参数真正进入货架
解析（含 039 层级闸），不是空承诺；raw 源用同一份字段适配出的 shim 承担这个身份。
`kind` 是「声明说它是什么」，不是 `decap`/`filter`/`driver`/`opamp`/`power_path`，
不从网名或形状推断，也不给信号方向、地电源功能、跨板同名相连。

**逐实例读自己的源对象**：`compile_part_kinds` 按 inventory 位置取每个实例**自己的**
`NetlistPart`/`Component`（位置与 `(designator, source_id)` 对得上才用），不按名字反查；
因此两个实例即使 **designator 与 source_id 都相同**、声明不同，也各读各的，不抄第一份。
`part_kind_for(view, designator, source_id)` 对同一对出现多次的实例返回 `None`（那不是
「一个实例」），不挑第一份。

**两线出口**：`review-net --part REF` 与 `draw explain --part REF` 的 `partDescription`
增加 `partKind` 对象（就是 `part_kind_for` 那一条）；`summary`/`net`/`connection`、
`boardwise.netQuery/1` 与退出码全部不变，两个出口同一 view/实例的记录必须逐字段相同。

**`circuitSemantics/1` 不变**：`parts`/`pins`/`nets`/`relations`/`unknowns`、digest、
`to_c()`、`verify_semantics` 一个字段都没动，新投影是独立的 `/1`，不往旧 `relations`
里塞 `part_kind`。

自检：

```bash
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest \
  tests/test_563c_part_kind_semantics.py tests/test_563_circuit_semantics.py \
  tests/test_563_netlist_view.py tests/test_652_review_net.py \
  tests/test_652_draw_explain.py tests/test_owner_rules.py tests/test_layer_rules.py \
  tests/test_540_cli_review.py tests/test_540_cli_draw.py tests/test_doc_claims.py \
  -q -n 4 --dist loadfile --basetemp=.tmp_pt_563c_full
```

覆盖：raw 与模型两条源各覆盖 R/C/IC、同名两实例、`unknown`；`U` 位号 + `330kΩ 厚膜电阻`
必须是 `resistor`（基 `metadata`）而不是 IC；不传 `library` 时不碰货架（把
`core.parts.resolve_component_facts` / `load_libraries` 打成必炸仍在跑）；C 文本转义
（引号、反斜杠、非 ASCII → `\uXXXX`）与同名实例各一行；改任一字段/删一条/乱序 →
`verify_part_kinds` 为 `False`；两出口 `partKind` 逐字段相同且另三种答案不带该字段。
