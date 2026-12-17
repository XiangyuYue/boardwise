# 068Q1i · 单独复原安规命令分派

1. **起因**　[Q1h](review_quality_068q1h.md) 已恢复导入。`--safety-plan` 预览仍返回 `boardwise review: give a file, or --latest [<目录>]`。安规计划与跨板合计 16 失败、18 通过，联合回归 248 通过、40 项初始化错误。仅恢复已有安规合同对应的分派。
2. **合同与调用方**　遵循[集成锁](shared-platform.md#2-集成锁)。`5c572a4` 上 `contracts/cli/v1.json` 与工作树解析器一致，`--safety-gap` 调用单板同层筛查，`--safety-plan` 调用计划，`--safety-source` 提取依据或与选择联用。候选与待核退出 3，输入拒绝 2，已测短缺 1，满足已选限制或明确关闭 0。维持原帮助、命名空间、输出保护和 `_pdf_text` 可替换入口。核对间距评估与安规条款预览两个调用方，普通审查和 finalize 的无选项行为也须一致。
3. **文件域与回退**　仅拼回 `src/boardwise/cli.py` 的 `_cmd_review_safety` 和 `_cmd_review` 三段安规分派，取自发布前副本。基线在 `.tmp_068q2a/before/src/boardwise/cli.py`，见 [SHA-256](../evidence/068q2a/cli-before.sha256)。若需回退，只反向移除四个插入块并与副本逐字节核对。保留 067 的身份和续跑逻辑。709C 的 `.esch2` 属另一文件域，单独交接。
4. **兼容矩阵与反例**

| 场景 | 正反对照 |
|---|---|
| 离线合成 `.epro2` 单板 | 普通审查不变，带计划只测选中项，裸计划可预览，未知不判通过 |
| 无文件的原件与选择 | 原件、候选、确认、工况、表格，拒不相容选项、重复参数、覆盖旧文件及与 finalize 混用 |
| 多板 | 重复 PCB 和多板间距输入须拒绝，合成 eprj3 同库副本可读，分歧库不得串板，越界板未求值 |
| 未覆盖 | 在线、真实板、`.eprj2`、CBB、全版本兼容性和发布件 |

5. **验证**　`tools.cli_contract` 只读核对。L1 点名五个 `test_safety068_*.py`、`test_038p1_eprj3_multi_guards.py`、Q1h 单端越界与原 13 文件、Q1g 文档选择器。变异分别取消安规转交和误判待核退出码，原断言须失败，复制还原核 SHA。无 Git 写、全量、移动、删除、真机或发布。
6. **交接**　限定 CLI 分派一个缺口，主代理最多 60 步。保留初次失败和针对性复跑日志于 `evidence/068q2a/`。

## 实测

[80 行分派恢复](../evidence/068q2a/cli.diff) 后，CLI 合同核对一致。两个分派变异均让预览失败，普通板审查仍通过。安规和多板对照 [201 项通过](../evidence/068q2a/safety-after.log)，原联合回归 [288 项通过](../evidence/068q2a/near-after.log)，文档入口 [9 项通过](../evidence/068q2a/docs.log)。相关改动和未覆盖项见[验收记录](../evidence/068q2a/ACCEPTANCE.md)。
