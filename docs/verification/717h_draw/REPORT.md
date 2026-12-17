# 717H — 旗标引线横向路径：拒绝远端外轴，保持停止态

## 结论

**停止/未交付，本批无生产改动。** 首轮实现把 C5.1 的 VCC 旗放到 `(150,655)`，距引脚 70，虽然自动与显式路径都出候选且过 pin wall，但越过了 `FLAG_LEAD_LIMIT=60` 的既有上限。主审拒绝后已逐字节恢复停止基线，未保留 70 外轴或旧左移穿 pin-wall 路径。

当前生产 SHA-256：`9148DD9B603429C2EF0D545AB9E04A0999AB418192354124D7F1C92579AC4BFD`。

## 为什么 70 外轴不能验收

`drawcompiler.py` 对 `FLAG_LEAD_LIMIT` 的既有注释定义为旗标引线最长 reach，并明确删除 `4 * FLAG_LEAD=120` 的远座位档。首轮代码把它改释成“仅直出上限”，测试还断言 `FLAG_LEAD_LIMIT < anchor_distance`，等于把原禁项写成通过，违反不得放宽阈值的纪律。

该版本只留在 `.tmp_717h_draw/drawcompiler.py.pre_mutation` 作被拒证据，不在生产树。新测试已改成：60 以内标准 S-22 三腿可选、只在 >60 接受时必须返回 None、外来 pin wall 仍必须拒绝。

## ≤60 的实测无解证据

- 单横向行搜索：`anchor_y≤645` 全拒；最近可行锚点 `y=655`，距 C5.1 为 70，超限。row>590 又先撞 R2 本体或间距不足。
- y=645 的 fits：只有 x=170..185 通过，但竖直末段必穿 C4 VCC 旗墙 `(159.1,615)-(190.9,643)`；横进锚点则沿旗形顶边，触发 `flag-body-on-wire`。
- 五腿多折线穷举 `point→row590→side→row2→anchor` 在 `anchor_y≤645` 全查，`NFOUND 0`。
- 因而不是换步长或微调一个阈值的问题，而是 BOOT0_N 标签预留、C4 旗框和 GND 走线的联合占位。

详细坐标与探针见 `implementation.md` 及 `.tmp_717h_draw/search_summary.log`、`fits_scan.py`、`dogleg_probe2.log`、`search_multileg.py`。

## 当前真实测试

- 主代理 `focused-cb90d1a644`：**3 passed in 0.54s**，覆盖 60 上限正例、超上限反例和 pin-wall 反例。
- 实现代理合并聚焦 `focused-0db81bdc88`：**2 failed, 23 passed in 109.46s**。两红仍是 717G 自动标签与 717F 显式标签；717H 三项和邻域 14 项通过，717G/717F/717C 其余六项通过。
- 生产 SHA 与停止基线一致，相同的 717G/717F 红项不重复陪跑；没有把首轮 70 版的通过日志当当前结果。

## 下一步最小动作

下一批只能做 **BOOT0_N 标签预留与 C4/C5 旗框/GND 走线的联合选位**，或在不改功能归属的前提下重排局部座位，腾出 ≤60 的合法空间。不得扩大 `FLAG_LEAD_LIMIT`、删除 pin-wall/body/span/fits guard 或恢复旧穿线路径。任何新候选仍需独立重编、逐脚、高倍视觉和变异验收。

未做独立视觉、全量、真机、bridge、daemon、提交或发布。实现代理一名，主代理完成上限裁决、生产哈希核对、停止测试和文档归档。声明钉 `focused-eb64abbc3f` 为 **110 passed in 6.92s**。
