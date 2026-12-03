# 700S2A：move-after 显式 180° 共线重叠检查（离线）

## ① 前因后果

700S1 已能规划两种附件形状，但完整 after 还不能交给 readability：现有
`_collinear_overlap` 只用于特定 pin/box 几何，未对一般导线之间的 180° 共线重叠形成硬闸。
用户已明确：90° 无结点交叉可接受，180° 共线重叠不允许。本批只补一个**显式、可复用、
不改变旧 check 输出**的检查器，供 700S2B 的 move-after 调用；不是移动算法，也不开 apply。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700R/700S1 文件保持不动。
- `readability.py` 相对 HEAD 无 diff，SHA `23C82FFAD1BC64828AB66C87E95ACF327F95DD64429DE4540908BD918BCD7B3D`。
- `tests/test_053b_readability.py` 相对 HEAD 无 diff，SHA
  `16A1A4FB86A18280D508642487B8E9873A45369F1FEAE9AE8D84730AB3DDC1B3`。
- 两文件已备份 `.tmp_700s2/baseline/`；基线 **56 passed in 2.59s**。
- 其它未提交改动均非本批。

## ③ 文件域与禁触清单

只许修改 `src/boardwise/engines/readability.py`、`tests/test_053b_readability.py` 中既有
HARD_KINDS 词表钉，并新建 `tests/test_700s2_collinear.py`、`evidence/700s2/` 记录。
禁止改 moveblock/changeplan/cli/LayoutPlan/compiler/pagecompiler/drawlint/docs/fixtures/P5/
module-owners/dsh/connector/Rust。不得把新规则接入旧 `check()`，不得改变旧候选输出或阈值。

## 公开合同与回退

新增并导出：

```python
KIND_COLLINEAR_WIRE_OVERLAP = "collinear-wire-overlap"
collinear_wire_overlaps(layout_plan: LayoutPlan) -> list[HardViolation]
```

- 把 `KIND_COLLINEAR_WIRE_OVERLAP` 加入 HARD_KINDS（放在 undeclared-junction 后、
  wire-through-body 前），同步既有词表钉。**它只是可供显式 after 调用的新硬错误类型；
  本批不在 `check()` 中调用该函数。**
- 遍历每条 LayoutSegment 的每个实际子边，复用现有 `_collinear_overlap` 和 TOL，不另造
  几何尺。任意正长度共线重叠都报：不同 segment、同网/异网、完全重复、反向重叠，以及
  同一 segment 的非相邻或回折子边自重叠。
- 共享单个端点（重叠长度 0）、平行不重叠、共线但不重叠、90° 无结点交叉、普通 T 的
  点接触均不是本规则的 finding；T 仍由原 undeclared-junction 规则处理。
- finding 必须指出 segment/subedge 索引、两网名和实际重叠长度；确定性排序，不新增评分。
- 回退：不调用新函数即保持旧行为；不修改旧 `check()` 调用序列。

## ④ 交付物与验收

正反例至少覆盖：异网水平重叠、同网垂直重叠、反向/完全重复、同一折线自回叠、共享端点、
平行不重叠、共线 disjoint、90° 交叉、T 点接触。正向断言 kind/objects/message/重叠长度；
反向断言 `collinear_wire_overlaps(...) == []`。

negative control：用含一般共线重叠的 LayoutPlan 调旧 `check()`，结果仍不得新增该 kind；
直接调用新函数则必须报。这样证明本批没有静默改变旧编译/检查输出，而不是没写测试。

指定变异至少两项：
1. 正长度重叠判断被跳过，多个正例必须红；
2. 同一 segment 的自回叠被豁免，自回叠专测必须红。

变异只用 cp+SHA 恢复。聚焦命令：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700s2_collinear.py tests\test_053b_readability.py `
  tests\test_700s_attachment_move_plan.py -q -n 6 --dist loadfile `
  --basetemp=.tmp_pt_700s2
```

## ⑤ 纪律与红线

零 git/restore/rm/移动删除/真机/daemon/apply/P5/全量/旧断言放宽/skip/xfail/调参。
不得把共享端点或 90° 交叉改成错误，不得把新函数接入旧 check 凑“通用覆盖”，不得声称
700S2 after、执行、视觉或真机已完成。无额外子代理和后台进程。

## ⑥ 预算与交卷格式

一个 coder，最多 25 步或 20 分钟。交回≤1500字，含实际文件、命令→汇总行原文、两项变异
红项和恢复 SHA、旧 check negative control、未覆盖项。主代理将独立复算并做变异。
