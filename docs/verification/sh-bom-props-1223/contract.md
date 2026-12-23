# sh-bom-props-1223: `Add into BOM` 模型事实公开合同

## 范围与改动摘要

本批只改 shared parser 的模型层事实暴露，不改任何规则 verdict，也不改模型类定义：

- `src/boardwise/parsers/schematic.py:555-559` 新增 `LIBRARY_BOM_KEY = "add_into_bom"`，与 `LIBRARY_CONVERT_KEY` 同形；注释声明消费者是后续 review 规则、本批不改变规则输出、缺属性不写默认键。
- `src/boardwise/parsers/schematic.py:688-690` `_collect_device_meta` 从 DEVICE `META.attributes` 原样读取 `Add into BOM`（`is not None` 才写入 `str(value)`），与 `Convert to PCB` 同位置同写法；docstring 的模型可见比较字段同步说明。
- `src/boardwise/parsers/schematic.py:3346-3357` `_fill_board_model` 按 `Convert to PCB` 完全同构的顺序写入 `Component.props["Add into BOM"]`：实例 ATTR 有键即原样优先；实例缺键才回退 `meta[LIBRARY_BOM_KEY]`；两处都无则不写键。值不做 bool 归一化、不 strip、不造默认键。
- `tests/test_sh1223_add_into_bom.py` 新增 9 条测试；`tests/test_702_convert_to_pcb.py` 仅把原有的 `Add into BOM` “不得复制”预期更新为“原样复制”，并新增 `Designator`/`Supplier Footprint` 仍不进入 props 的断言。

## 公开合同

对每个进入模型的 `Component`：

1. 实例页面自己的 ATTR 含 `Add into BOM`：`props["Add into BOM"] = inst.attrs["Add into BOM"]`，原样字符串（甚至空串/`"null"` 也按实例原值保存）。
2. 实例缺该 ATTR、但关联 DEVICE 的 `META.attributes` 含 `Add into BOM` 且值非 None：`props["Add into BOM"] = str(library_value)`。
3. 两边都未声明：`"Add into BOM"` 键不存在，`props` 与改动前逐字节一致。
4. 该键与 `Convert to PCB` 互不覆盖、互不借用值；`props` 也不复制整个 ATTR/META 属性袋。

调用方：`build_project_model` / `build_schematic_model` 产出的 `ProjectModel`/`DesignModel` 的所有模型读取方；`Component.props` 可直接 JSON 序列化。后续消费者预期为 review 规则，但本批未接入任何规则。

回退方式：仅删去 `_fill_board_model` 中新增的 `if "Add into BOM" in inst.attrs: ... elif LIBRARY_BOM_KEY in meta: ...` 分支（以及可选的 `LIBRARY_BOM_KEY` 与 `_collect_device_meta` 中对应读取），即可恢复改动前的模型层行为；不需要改测试夹具或规则。

## 行为基线与实测

改动前，公开只读夹具 `ch340_golden.epro2` 的 17 颗组件 `props` 均不含 `Add into BOM`，`props_sha256` 前 16 位为 `1bac31c6dc2680bc`；`llc_board.epro2` 的 47 颗均不含该键，前 16 位为 `d3164270dd4f8096`。改动后两份夹具全部得到该键：

- `ch340_golden.epro2`：17 颗全部 `"yes"`（其中 3 颗实例声明、其余走库兜底）。
- `llc_board.epro2`：47 颗中 20 颗 `"yes"`、27 颗 `""`（实例空值优先，未被库里的 `"yes"` 覆盖）。

## 两个实际消费者的等价性证据

### 消费者 A：现有 `Convert to PCB` 消费方（`declares_not_for_pcb` / `FootprintConsistency`）

合成成对夹具（同一页面、同一身份与 `Convert to PCB`，唯一差异是有/无 `Add into BOM`）上，新增测试 `test_existing_convert_to_pcb_consumer_is_equivalent` 实测：

- `declares_not_for_pcb`：R1=`False`、R2=`False`、R3=`False`、R4=`True`、R5=`False`、R6=`True`、R7=`True`；含键与不含键夹具逐位相同。
- `FootprintConsistency().check(...)`：含键/不含键两边逐条 `(severity, message, evidence, target.component_ref)` 完全相等。
- 702 的真实回归测试 `test_702_convert_to_pcb.py` 全部通过，`Convert to PCB` 的原值读取、豁免判定未变。

### 消费者 B：`Component.props` 序列化 / 模型读取方

通过 `build_project_model` 与 `build_schematic_model` 两条公开读取链，对同一合成 `.epro2` 的含键/不含键版本读取 `R4.props`（`Add into BOM` 实例值 `"true"`，`Convert to PCB` 实例值 `"False"`）：

含键：
```json
{"Add into BOM": "true", "Convert to PCB": "False", "Supplier Footprint": "0603", "device_name": "R-0603", "device_uuid": "dev-plain", "identity_provenance": ["lcsc_part=missing", "mpn=missing", "manufacturer=missing", "datasheet=missing", "footprint=device", "name_template=device"]}
```

不含键（基线）：
```json
{"Convert to PCB": "False", "Supplier Footprint": "0603", "device_name": "R-0603", "device_uuid": "dev-plain", "identity_provenance": ["lcsc_part=missing", "mpn=missing", "manufacturer=missing", "datasheet=missing", "footprint=device", "name_template=device"]}
```

模型读取与 `json.dumps(..., sort_keys=True, ensure_ascii=False)` 的精确断言：含键版仅多出 `"Add into BOM": "true"`，其余键值全集与序列化字符串完全相同。两边都无声明时（合成 R3），含键夹具与基线夹具的 `props` 字典和序列化字符串逐字相等，键集固定为 `Convert to PCB`、`Supplier Footprint`、`device_name`、`device_uuid`、`identity_provenance`，R3 不含 `Add into BOM`。

## 兼容矩阵

| 维度 | 覆盖状态 | 本批证据 / 未覆盖说明 |
|---|---|---|
| 容器 `.epro2` 离线 | 已覆盖 | 合成 `.epro2` 记录流 + 2 个公开只读 `.epro2` 夹具（`ch340_golden.epro2`、`llc_board.epro2`），9 passed；702 真实夹具回归通过 |
| 容器 `.eprj2` 离线 | 未覆盖 | 只读探针 `tests/fixtures/CH340G.eprj2` 抛 `EncryptedProjectError`（非 ZIP 加密备份），无明文可测样本；本批不声称支持加密 eprj2 |
| 容器 `.eprj3` 离线 | 部分覆盖 | 只读探针 `tests/fixtures/eprj3_synth/eprj3_synth.eprj3` 正常解析出 1 板 2 组件且无 BOM 属性时保持缺键；但该夹具无 `Add into BOM` 正向样本，未覆盖 eprj3 有该属性的路径 |
| 版本 V3 / V4 | 部分覆盖、未按版本分桶 | 公开 `.epro2` 的 `project2.json` 记录 `editorVersion` 3.2.149.88089769 / 3.2.121；本批只用这些公开夹具与合成 record 流实测，未取得/运行 V3 与 V4 全版本矩阵，不声称全版本覆盖 |
| 离线 parser | 已覆盖 | 本批全部为离线 `build_project_model` / `build_schematic_model`；测试均经 `tools/swarm_task.py run-tests` 受控入口 |
| 在线（bridge/真机） | 未覆盖 | `allow_bridge=false`，本批未连实机、未跑 bridge、未写任何工程；在线导出/读取路径未验证 |
| 单板 | 已覆盖 | 两份公开夹具与全部合成夹具均单板 |
| 多板 | 未覆盖 | 本批未构造多板夹具；跨板串值、同名位号隔离等未验证 |
| 普通器件 | 已覆盖 | 合成 R1–R7、公开夹具中的 U1/R1 等；含实例优先、库兜底、双方缺失三种形态 |
| CBB / 子工程组合 | 未覆盖 | 未构造 CBB 板或层级块夹具；不对 CBB 模型中的 BOM 属性做任何宣称 |

## Negative control（不得借本批宣称）

- **重复 PCB 不双审**：本批没有修改、运行或验证重复 PCB/双审逻辑；未覆盖，不宣称行为改变或已验证。
- **分歧库不串板**：本批没有修改、运行或验证库分歧/跨板隔离逻辑；未覆盖，不宣称行为改变或已验证。
- 同页重复位号的 `conn-duplicate-designators` 只做了“加/不加新键 finding 完全相等”的等价性对照：合成夹具基线有 ERROR 明细，`test_duplicate_designator_findings_do_not_change_with_the_new_key` 断言含键/不含键的 `(rule_id, severity, message, target)` 列表逐项相等，证明本批不改变该规则输出；不涉及跨板或双审。
- 702 既有规则/真实夹具锚定全部保留并通过（`test_702_convert_to_pcb.py`）；其他规则未由本批回归，规则层预期不变因为生产代码未改 `rules/**` 或模型类。

## 测试记录

- 新测试（含 `test_702_convert_to_pcb.py`）：`... run-tests --mode focused tests/test_sh1223_add_into_bom.py` → `9 passed in 0.55s`（最终恢复后复跑；详见 `mutation.md`）。
- 指定完整聚焦集：见 `closeout.json` 与交卷记录；最近一次全指定集为 `128 passed in 31.22s`。
