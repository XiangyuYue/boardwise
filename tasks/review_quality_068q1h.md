# 068Q1h · 恢复审查总结的安规段落与联合回归

1. **起因**　[Q1g](review_quality_068q1g.md) 验收时 `reviewfinalize` 导入报 `ImportError: cannot import name 'SAFETY_DEFAULT' from 'boardwise.engines.checkup'`，13 个文件的联合回归和部分文档检查受阻。
2. **基线**　主仓 `5c572a4ceea8d934b5222d49cf50db34fa67de07` 混合工作树。`checkup.py` 开始时与 HEAD 相同。两个原安规插入块见 `.tmp_safety068_b/batch.diff` 和 `.tmp_release067/main-preapply/src/boardwise/engines/checkup.py`，后者的跨板段落已过时。副本在 `.tmp_068q2a/before/`，输入校验见 [清单](../evidence/068q2a/before.sha256)。
3. **文件域**　只在 `src/boardwise/engines/checkup.py` 补回模板和 `render_review_summary` 追加语句。任务书与 Q2a 共用本次取证目录。既有 `reviewfinalize`、`reviewsafety`、安规测试和 0.6.7 跨板判断原样保留。
4. **验收**　重放 [13 文件](../evidence/068q1g/pre-tests.txt)、`tests/test_safety068_plan.py`、`tests/test_large_project_board_scope.py` 的单端越界用例、`tests/test_068q1g_matrix.py` 和 `evidence/068q1g/check_archives.py`。文档入口按 Q1g 原选择器复验。隔离删追加和改标题两项变异，原断言必须失败，每次复制恢复并核 SHA-256。
5. **边界**　不回退发布内容，不改共享层、旧证据、测试或其他人的改动。不做 Git 写操作、删除、移动、全量、联网、真机、真实板和发布。
6. **交接**　主代理最多 60 步，日志与复验记录放 `evidence/068q2a/`，后续几何对照单列任务书。

## 实测

九行补入后 `boardwise.cli` 可导入，Q1g 矩阵和归档复核 22 项通过。两项隔离变异均命中 `test_appending_to_a_default_cannot_leave_an_old_reading_current`，旧总结仍可收尾。联合回归另报 40 个准备错误，安规计划和单端越界共 16 失败、18 通过。三项安规参数已登记，执行时未分派。后续见 [Q1i](review_quality_068q1i.md) 和[复验日志](../evidence/068q2a/ACCEPTANCE.md)。
