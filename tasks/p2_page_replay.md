# P2d：从独立页面验证原布局，再试局部编辑

只读 .esch2，不读写宿主。主证据脚本在 `evidence/p2/`。上一阶段的已编译题目与原始页不是同一输入，成功率不合并。

1. `raw_inventory.py` 只看存活的 SCH_PAGE 记录，拒绝从 SYMBOL 或 DEVICE 借页面图元。H15_p1 / H10_p2 分别声明 1170×825 / 1655×1170；画布 Y 仅翻一次。未经试错先选定 H15_p1 的 C4 向右平移 10：位于该排最右，两根竖向短线分别承载 VBUS 和 PGND 旗标，保留这组上下供电关系，增加与 C3 的间距。不得挪 C3 或任何别件；若未通过则据实保留拒绝。H10_p2 的无头 LINE 只做缺口证据，不能把它们接成网或作为完整可编辑页面。
2. 合成页应能还原镜像、未镜像、远端同网、隐藏 NET、显式 T 与正交穿越，错误摘要、伪造重封、缺锚点、坏单元及来源替换均拒绝。以显式元数据保留无字的有效组和号段记录，不删除记录以凑零缺口。原文件摘要与两个规格摘要分开，单元来源、原记录 ID、原字号和文字盒有据可查。
3. `roundtrip.py` 在新目录保存布局、符号和侧车，核原始线段端点多重集、参与线组、每个普通实例、旗标、标签、所有可见文字、脚尖和由容器及 PIN 的原始身份确认的 NC；逐脚检查分区、名称与 wired。重读文件，内存模拟坏改，拒绝坏改再读回原布局，比较渲染摘要，不覆盖任何文件。`strict=True` 不能把不支持项当完整。
4. 两页完成上步才允许真实页编辑试验。沿用 `agentadjusted.plan_layout_move`、`moveblock.review_move_after` 及原全页规则，旧页本身的问题也不豁免。案例通过须证明原输入不变、固定对象不变、计划绑定、逐脚身份、编辑后回退；若未通过，拒因及任何先于复核写下的中间文件都标无效。所有图限于诊断，不是画布交付。
5. 合成 `source-1` 复现通用诊断把 `native-hidden` 画成可见字。保留原始失败图；来源预览须在只读可见层投影中隐藏其文字，留原电气标签、走线和原布局摘要，另验证两条可见 SIG。对照片、导入、编辑和回退均不得修改完整布局来取得视觉通过。点名 `test_p2_page_import.py` 独立验此项。

## 原始身份和离线目标不得混用

父以 `_tail_before()` 同样的合法边界平移加入 `reference-replay`、`target.pageUuid=page-1`，在 `.tmp_p2_accept/review-cd/offline-uuid/` 复现 `move-after proof: the after layout is for page 'page-1' but the plan names page ''`。不修改或绕开这道校验。归档页 UUID 只进来源清单及实例，不能声称是当前宿主页；原件 SHA 同时绑定 target.snapshotSha256 和侧车。`LayoutSource` 两槽分别要能由草稿 CircuitSpec（复用 model 转换、按 record id 和精确单元指向现有 profile，不能推断空脚为 NC）与无额外布局意图的 PresentationSpec 实际重算。原图保持 `reference-replay`，不自称是编译器的自动输出。
