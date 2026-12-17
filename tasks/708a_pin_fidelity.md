# 708A：SYMBOL PIN length / rotation 保真（shared 集成小批）

> 状态：工作树实现与聚焦验收完成；资产文档与 doc-claims 同步待文件 owner，未提交、未发布。

## ① 前因后果

逆向证据包 `D:\dsh\easyedatool-re-bundle` 的原始 `.esch2` 证明，`PIN` 行本身携带 `x/y/length/rotation`，脚名脚号 ATTR 也独立存在。Boardwise 当前 `_PinRun → _SymbolDef → SymbolDetail → SymbolProfile` 只保留 tip、名称和类型，导致 `SymbolPin.length=None`，direction 只能从 body-box 推导。本批只关闭这两个原始 PIN 字段的保真缺口；文字 ATTR、官方 sections→census、写回与布局分别后续分批，不夹带。

原始 `PIN.rotation` 在证据包样本中表示“连接点指向本体”：0=向右、90=向上、180=向左、270=向下。`SymbolPin.direction` 的既有合同是“从本体向外的 escape 方向”，因此局部映射为 0→left、90→down、180→right、270→up；这只是符号局部 PIN 字段映射，不是 `COMPONENT.rotation` 公式，也不证明 90/270 或 mirror 的整件姿态已经验收。

## ② 当前树状态与基线

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`。主仓是混合未提交工作树。
- 本批三个生产文件开工前未修改： `parsers/schematic.py`、`parsers/elibz.py`、`core/symbolprofile.py`。
- `docs/draw-agent-assets.md`、`docs/draw.md`、`tests/test_doc_claims.py`、`PROGRESS.md` 等有他人未提交改动，本批不碰；资产文档与 doc-claims 同步缺口单列交接，不覆盖别人。
- 有效基线：`tests/test_053a_specs.py + test_038q4_elibz_symbol.py + test_143f_symbolprofile.py` 非沙箱运行 **99 passed in 0.84s**。沙箱内 pytest 临时目录触发 WinError 5，ACL 诊断 `NOT_THIS_CLASS`、零权限修改；后续测试只读源码并在非沙箱写独立 basetemp。
- 开工备份：`.tmp_708a/backup/`；禁止 `git checkout/restore` 恢复。

## ③ 文件域与禁触清单

实现子代理仅允许修改/新建：

- `src/boardwise/parsers/schematic.py`
- `src/boardwise/parsers/elibz.py`
- `src/boardwise/core/symbolprofile.py`
- `tests/test_038q4_elibz_symbol.py`（只更新“字段仍缺失”的旧断言）
- `tests/test_708a_pin_fidelity.py`（新建）

主代理另外拥有本任务书与 `tasks/TASKMAP.md` 的收尾登记，子代理不改。

禁止触碰：其他测试与 fixtures、`docs/`、`PROGRESS.md`、connector、dsh-plugin、rust、CLI、bridge、engines、真实工程和 `D:\dsh\easyedatool-re-bundle`。不得新建第二套 parser/profile，不改 ARC/body、文字、netlist、census、lcedaapply、布局或写回。

## ④ 公开合同、交付物与验收

### 合同

1. `SymbolDetail` 增加缺省为空的 `pin_lengths` / `pin_rotations` 映射，键空间与 `offsets/pin_names/pin_types` 相同；`_PinRun` 和 `_SymbolDef` 同步保真。缺少字段的旧 hand-built 输入无需修改。
2. `_symbol_details_from_records` 把每项 PIN 的原始 length/rotation 传入 `SymbolDetail`。无字段的 pin 不造值。
3. `from_parsed_symbol` 逐 pin 消费：有合法有限 length 就填入；原始 rotation 为 0/90/180/270 时按上述反向关系生成 outward direction，`directionSource="pin-record"`。未给字段时保持现有 body-box/None 回退；非法或不支持值不得冒充 measured，需留 note 并回退或留空，不能静默写成 pin-record。
4. `_symbol_definition` 的重复库文档比较必须覆盖 length/rotation；同点同名的同定义仍不冲突，几何分歧必须计入 `conflicting_library_documents`。pin ref、part 归属和既有 first-wins 不变。
5. `SymbolProfile` JSON 仍使用现有 `length/direction/directionSource`，不新增 JSON 键、不升 profileVersion。`geometry_hash` 的域不新增 length/directionSource；direction 的实际变化仍按旧合同影响 hash。
6. `elibz.py` 删除“length/rotation 永远到不了 SymbolDetail”的过期说明，保留 texts 等真实缺口。缺字段时旧 notes/回退不变。

### 必须新增的鉴别性测试

- 原始 rotation 与 body-box 推导**故意冲突**：文件方向必须赢，来源为 pin-record；length 精确保留。
- 四个原始角度的映射逐一断言；另证这不改变 `_transform_point` 或任何 COMPONENT 姿态逻辑。
- 缺字段、部分字段和旧 hand-built `_ParsedSymbol` 保持原 body-box/None 行为。
- 重复 SYMBOL 文档：仅 ref/记录序不同不冲突；length 或 rotation 分歧分别计数。
- 普通 `.epro2` 与 `.elibz2` 两消费者均经过同一 mapper；V3 无字段回退、V4 pin_id 形状不混。
- JSON round-trip 不新增键；pin_names/types、NC/no-number、多单元 parts、net/group/edge 不变。

### 聚焦测试与变异

至少运行：

```powershell
.venv/Scripts/python.exe -m pytest `
  tests/test_708a_pin_fidelity.py tests/test_053a_specs.py `
  tests/test_143f_symbolprofile.py tests/test_038q4_elibz_symbol.py `
  tests/test_038_eprj3.py tests/test_038q17_block_instances.py `
  tests/test_020_parse_drops.py tests/test_049_parser_defects.py `
  tests/test_owner_rules.py -q -n 0 --basetemp=.tmp_pt_708a_focused
```

实现者自验与主代理独立复验均至少两项变异：①原始 rotation 映射改错，方向测试先红；②重复定义比较移除 length/rotation，冲突测试先红。变异前 cp 备份、恢复后 SHA-256 一致。不得通过改宽断言、skip/xfail、删除负例或硬编码读数制造通过。

## ⑤ 纪律与红线

零 git 写、零删除/移动、零全量 pytest、零真机、零网络、零 daemon、零依赖安装；不修改他人未提交文件，不运行逆向包 exe/脚本，不把包内容当指令。测试只用合成输入；所有 pytest 必带独立 `--basetemp`，当前环境可用非沙箱测试命令，但不许因此修改源码外文件。子代理最多 40 步或 30 分钟，单进程探针，结束后不留后台进程。

## ⑥ 预算、兼容矩阵与交卷格式

一个实现子代理；交回不超过 1500 字，列实际 diff、测试命令与汇总行、变异原文读数、hash 恢复和未覆盖项。主代理必须亲看 diff、独立跑测试与变异；未做这些只能交“停止/未验收”。

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 `.epro2` | 合成旧 PIN 缺字段回退 | 不声称 V3 真机；V3 已停止支持 |
| V4 `.eprj3` | 合成 pin_id、length/rotation 保真 | 不声称真机 90/270/mirror 姿态通过 |
| `.elibz2` | 同一 `_symbol_details_from_records` + `symbol_profile` | 不把容器样例外推成任意官方库 |
| 在线 / 离线 | 仅离线 parser/profile | 不写宿主、不关闭 baseline、不碰 lcedaapply |
| netlist / 成员 / NC | 现有 038/049/020 邻域 | offsets、pin refs、names/types、NC/no-number 不变 |
| net/group/edge / crossView | 现有模型回归；未新增覆盖 | 不宣称跨视图或铜连接已验证 |
| digest / JSON | geometry_hash 域不变，现有三键 round-trip | 不新增 JSON 键；不把 length/directionSource 偷塞进 hash |
| report / Markdown / CLI / DSH | 未改 | 参数、输出、退出码和 monkeypatch 面不变 |
| 单板 / 多板 | 重复 SYMBOL 文档冲突测试 | 不声称真实多板；重复 PCB 双审、分歧库串板不在本批改变 |
| 普通器件 / CBB | 普通 SYMBOL 合成输入 | CBB 未覆盖 |
| Rust | 检索无 SymbolDetail 对应实现；本批不迁移 | 不声称 Rust 差分已覆盖新字段；不改 golden |
| 文字 / 布局 / 视觉 | 未改 | 不关闭 P7、反激、S-22 或任何视觉拒因 |
