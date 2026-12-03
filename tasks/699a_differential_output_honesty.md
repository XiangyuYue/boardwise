# 699A — differential 输出失败与旧文件诚实性

- 状态：任务书，待实施。
- 来源：只读挖洞 621E6/562E 的两条可复现问题。不是新增功能，不改生产规则/报告语义。
- 文件域：`tools/differential_compare.py`、`tests/test_621e6_golden_direct.py`、必要时
  `tests/test_540c_differential.py`、`docs/rust-platform.md`、本任务书；临时 `.tmp_699a/`。

## 1. 缺陷与裁决

1. golden 无效输入 exit 2 不写新文档，但若 `--output` 已存在，上一轮 `ok=true` 会留下并可能被
   下游误读。仓库禁止 rm/unlink，**不得通过删除旧文件修复**。
   裁决：golden 的 `--output` 采用 **create-new-only**。启动时若路径已存在，直接 exit 2、
   stderr 明确 `choose a new path`、stdout 空，不读/比较输入；最终写入用独占 `x` 模式防竞态。
   不覆盖、不删除、不改名旧文件。旧文件只能由用户另行归档/回收。
2. 两种模式最终 `--output` 写失败（例如父目录不存在）当前 traceback/exit 1，既像 mismatch 又无
   可读诊断。裁决：写阶段 OSError 统一 exit 2、stderr 一行、stdout 空、无 traceback；
   不自动建父目录（沿用旧边界）。比较计算本身与 `ok=true/false` 不变。

旧两位置参数模式的**非法报告**仍有历史异常行为，本批不扩改其加载/比较合同；
只覆盖两种模式共同的最终输出写失败。旧 compare_reports 字段与正常输出不变。

## 2. 实现约束

- 可新增 `write_new_text_lf()`（`open("x", encoding="utf-8", newline="\n")`），不要改变
  既有 `write_text_lf()` 的其他调用方。
- golden 在任何输入加载/比较之前检查输出是否已存在；最终独占写入防止检查后竞态。
- 输出写与 print 顺序仍是先写后打印；写失败 stdout 必须为空。
- 不引入删除、自动清理或临时 rename；不得让“成功计算”压过“无法交付”。

## 3. 测试与 negative control

- 先写好 output，再用同一 output 调用 golden（即使输入完全合法）→ exit 2、错误含
  `choose a new path`、stdout 空、旧字节不变。
- 已存在 output + 非法 expected：必须在输入比较前因旧路径拒绝，不能只留下旧 ok=true 却报另一原因。
- 两种模式 output 父目录不存在 → exit 2、stderr 一行、stdout 空、无 traceback。
- 正常 golden 0、诚实 mismatch 1、无效输入 2、LF、旧两报告输出全部不回归。
- 两项变异：移除 preflight 已存在检查必须红；让输出 OSError 逃逸必须红。
  cp 备份、cp 恢复并核 SHA-256。
- 聚焦：621E6 + 540C differential/cross-language/schema-semantics/workspace，独立 basetemp；
  真实 17 case 两种比较再次通过，hash 不变。不跑全量。

零 git/worktree、零 rm/unlink/rmSync、零真机、零发布。子代理最多 30 步/20 分钟，
交卷给复现前后读数、命令→汇总、变异与未覆盖项；主代理独立复验。


## 主代理独立验收（2026-12-01）

- 关键 diff 亲审：golden 在加载输入前拒绝已存在 output，最终 `open("x")` 独占写；两模式最终
  OSError 均 exit 2、stderr 一行、stdout 空。没有删除、改名或覆盖旧文件。
- 聚焦六文件 **295 passed**；恢复后 621E6 **49 passed**。真实 17 case 两链与规范化 hash 由子代理
  实测一致，父级本批命令行读数复核。
- 父级变异：独占 `x` 改 `w` → **1 failed / 48 passed**；`except OSError` 收窄为 PermissionError →
  **2 failed / 47 passed**。均 cp 恢复，SHA-256
  `0704bd1c42caaa37460e125df6b7ae66a7aab5ca8c3cd120b6efaef6e030c938`。
- 状态：工作树完成、未提交未推送；未跑全量或真机。旧两报告非法输入的历史异常合同未扩改。
