# 700AB1：move-to 的 after 与 fake apply 验收补口

> 状态：在途。只补 move-to 的 after/fake apply 与变异，不做新功能、P5 或真机。

## ① 前因后果

700AB 已落 moveVersion 2 netlabel `move-to` 合同与规划，主代理邻域复跑 **108 passed**。
但原批明确缺 `layout_after_move` label+bbox 断言和 fake apply，变异 A 无判据，聚焦命令也曾选测失败。
因此不能把 reader/工作单通过当执行完成。本批只补这两个消费者与生产变异。

允许在新测试文件里 import 现有 fake helper（**只读复用不等于修改**）；不得修改那些 helper 所在旧文件。
若测试暴露 move-to 生产缺陷，只修本合同必要段。

## ② 当前树状态

- `changeplan.py=C20A8A101F5127383D2B590ED1A5F7B372F17527306B4317A0F08A968371139A`
- `moveblock.py=7EAD3682CA75FBE2A960A0ADE94A65C0C201DF5DB304962A18617C87F25A71E2`
- `agentadjusted.py=38E49005C1604CC2ABD566B0646412670C4D5A9AFED807A6C9EF32E2229A31E1`
- `cli.py=9267ED8379010586E35059B4CA498D15E8AA572901226C9545AE4CF4681099B1`
- 新测试已有 34 项，主代理邻域 108 passed；备份 `.tmp_700ab1/baseline/`。
- 700Z/V3 fake 代码只读 import，不得改旧测试或真实输入。

## ③ 文件域与禁触清单

只允许修改 `tests/test_700ab_attachment_move_to.py` 增加 after/fake apply/负控；
若确有生产缺陷，仅可改 `core/changeplan.py`、`engines/moveblock.py`、`engines/agentadjusted.py`、
`cli.py` 的 move-to 必要段；写 `.tmp_700ab1/**`、`evidence/700ab1/**`、`.tmp_pt_700ab1*`。
禁止其它文件、P5/真机/daemon/bridge/git/删除/自动清理/全量/额外代理/workflow。

## ④ 交付物与验收

1. after 正例：v2 move-to label 的 anchor 与 bbox 按 `to_at-from_at` 平移，rotation/net/id 不变；
   `build_after_proof` 与 `verify_after_proof` 全量通过。bbox 不移动、目标错、漏 op 必须拒绝。
2. fake apply 正例：真实 CLI apply 对 netlabel 发出 modify_primitive 的 to_at，回读同 id/net/to/
   rotation，保存一次；显式 wirePaths 终点也必须等于新目标。
3. 负例：错误目标/错误网名/标签消失/重复/额外附件/缺 proof 均不保存或不写（按阶段）。
4. 两项生产变异必须真红：①apply 对 move-to 早退不写；②after 不移动 label bbox，恢复 cp+SHA。
   不得再用“测试不覆盖所以不红”交卷。
5. 聚焦：新文件 + 700Z + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B + agentadjusted + 591 +
   540 CLI + owner/layer + doc-claims，显式文件列表、独立 basetemp、`-n 6 --dist loadfile`，
   不跑全量。保存真实汇总行和最终 SHA。

## ⑤ 纪律与红线

不得删改宽测试、隐藏标签、改网名/页框/阈值、用 apply 成功代替 after 或视觉；不得 skip/xfail。
没有 after/fake apply 或变异仍不红时只能停止/未验收。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：新增断言、命令→汇总行、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
