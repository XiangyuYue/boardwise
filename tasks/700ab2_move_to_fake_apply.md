# 700AB2：move-to 合法 stub 标签的 fake apply

> 状态：在途。只完成合法 move-to after/fake apply，不做新功能、P5 或真机。

## ① 前因后果

700AB/AB1 已落合同与 after 投影，但 fake apply 未做。主代理另修了两项真实回归：
`moveVersion=1.0` 非整数拒绝、动作词表显式包含 move-to，两个复现测试已通过。
原夹具把 MIDLABEL 放在 R2.1 引脚上，move-to 会合法移走标签却破坏网表，不能拿来验 apply。

本批只构造合法「无引脚 stub 末端标签」并完成 plan→proof→fake apply，以及变异 A。
不得为了通过而删 R2.1、改网表或隐藏标签。

## ② 当前树状态

- `changeplan.py=C20A8A101F5127383D2B590ED1A5F7B372F17527306B4317A0F08A968371139A`
- `moveblock.py` 已含浮点版本修复（当前以工作树 SHA 为准）；
- `agentadjusted.py=38E49005…229A31E1`、`cli.py=9267ED83…1099B1`。
- 700AB 34 项、AB1 37 项、邻域 108 项通过；after label+bbox 已验，fake apply 仍缺。
- 备份 `.tmp_700ab2/baseline/`。允许只读 import 700T/V3 fake helper，旧文件禁改。

## ③ 文件域与禁触清单

只允许修改 `tests/test_700ab_attachment_move_to.py` 增加合法 fake apply/负控；
若确有生产缺陷，仅改 `core/changeplan.py`、`engines/moveblock.py`、`engines/agentadjusted.py`、
`cli.py` 的 move-to 必要段；写 `.tmp_700ab2/**`、`evidence/700ab2/**`、`.tmp_pt_700ab2*`。
禁止其它文件、P5/真机/daemon/bridge/git/删除/自动清理/全量/额外代理/workflow。

## ④ 交付物与验收

1. 合法 before：保留 R2.1=(100,250)，将 m1 画为 `(100,350)→(100,250)→(150,250)`，
   MIDLABEL 在无引脚的 `(150,250)`；beforeLayout/geometry/pinTips/索引一致。move-to 目标
   `(200,250)`，不改变网名、id、rotation 或 R2.1 连接。
2. v2 旋转 0→90、零位移，显式路径：
   - VIN `(50,400)→(50,450)→(150,450)`；
   - MID `(150,400)→(150,250)→(100,250)→(200,250)`。
   R1.2 转到 (150,400)，R2.1 仍在路径中，MIDLABEL 到新目标，单线分别 1/2 弯。
3. 真实 `edit plan` 生成 move-to plan 与 after-proof；`build_after_proof`/`verify_after_proof`
   全量通过。fake apply 用修改后页面（R1 宿主角 270°、新导线、MIDLABEL=(200,250)）
   验证 modify_primitive、回读和一次保存；缺 proof/标签消失/重复/错网名不保存。
4. 变异 A：apply 对 move-to 早退不写，必须真红并 cp+SHA 恢复；变异 B（after bbox 不动）
   已由 AB1 完成，不重复伪造。
5. 聚焦：新文件 + 700R/S1/S2/T + 700Z + 700V3A/V3/V2/V + 037 + 053B + agentadjusted + 591 +
   540 CLI + owner/layer + doc-claims，显式列表、独立 basetemp、`-n 6 --dist loadfile`，不全量。
6. 证据 `evidence/700ab2/`：合法 before/after、proof、fake 写参/回读、聚焦与变异日志、最终 SHA。
   本批只完成 fake 合同，不称 P5 或发布完成。

## ⑤ 纪律与红线

不得删 R2.1/改网表/隐藏标签/改旧断言/用 not-ok proof 当通过；不得 skip/xfail。
若夹具本身不是合法电气形状，先修夹具而不是放宽 after。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：新增断言、命令→汇总行、proof/fake、变异 A 恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
