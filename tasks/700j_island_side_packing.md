# 700J：archipelago island.side 进入页级槽位

> 状态：side合同与整图电气闭环通过（主代理独立变异/复核）；包块合格、32脚一致、FB_SENSE=70。文字/native视觉证据仍未通过，P5不记最终完成；派生合同归700K。

## ① 前因后果

700I 的 attachment 阅读链已使 FB_SENSE=70并通过窄视觉，但整页包块仍 `(20.484,190.5)-(773.187,835)`，高出10。现有 `islands[].side` 合同已允许 left/right/top/bottom，却没有传到 IslandBlock/packer，feedback 被固定在 bridge 顶行，列高过高。给 feedback 声明 `side:"bottom"` 会与 bridge 默认底行槽冲突，按现有防重叠规则应移到新的底行列，可能降低顶行并让反馈靠近输出主链。本批只让 side 真实生效并验证这一结果，不能把冲突静默叠图。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 为700B/D/F/H/I，SHA-256 `928fde94e9debfd94fc79f1c4ea7dfe146482ca7107fd22cb5466e6b42bd76f8`；固定备份 `.tmp_700i/main-review/islandlayout.good.py`。
- 700I 主代理聚焦 **163 passed / 2 failed**（两红仅620A既有登记），恢复后26 passed；FB_SENSE=70。
- 700H 规格在 `evidence/700h/p5.single-group.functional.attachments.json`，只读。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- 新建 `tests/test_700j_island_side.py`；
- `docs/draw.md`（仅 archipelago side 的页级消费）；
- `.tmp_700j/**`、`evidence/700j/**`。

禁止改 presentationspec/islands/drawcompiler/islandcompile/readability/pagecompiler/placement、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–I证据/P5输入。禁止 git、删除、daemon、真机、全量；不得改 role/kind/页框/包块算法/阈值，不新增packer。

## ④ 交付物与验收

1. 先 cp+SHA 备份 islandlayout；新测试在未改生产上先红。把 `LayoutIsland.side` 经 `IslandSubgraph` 传到 `IslandBlock`，刚体平移时保留。未写 side 的 block、槽位和几何必须逐字节不变。
2. `_page_slots` 在默认 role 槽上消费 side：left/right 只调整列，top/bottom 只调整行；若目标槽已被占，继续走现有“移到新的底行列”防重叠规则，不得两块同槽。保留既有 unknown-role/冲突行为。四种 side 都有直接单元测试，冲突有负控。
3. 新建 `evidence/700j/p5.single-group.functional.side.json`：在700H attachment规格上仅给 feedback 加 `side:"bottom"`。语义说明必须写：feedback 与输出/光耦反馈链相邻，底行主功率流更易读；不是为编译方便拆/并岛。
4. 重跑正式 page_box 整图：记录 feedback 实际 column/row、包块与 candidates/failures。期望不再超界，但如果阅读关系明显变差，候选仍判废。保存 plan/SVG与独立32脚/14网/0NC审计，不能用700E/I旧审计代替。
5. 聚焦：新测试 + 700I同集（700H/F/E/B、548b、620a/618、548d两岛）+520m/520j/530a/530c/536/538/542，独立 `--basetemp=.tmp_pt_700j`；620a登记旧红按实际披露，不擅自改钉。
6. 至少两项变异：side未传到block→目标槽/整页先红；冲突时忽略taken→两块同槽/负控先红。cp+SHA恢复。保存修后整图渲染，主代理逐岛视觉后才决定本批是否通过。

## ⑤ 纪律与红线

side 只表达空间/阅读关系，不改功能归属；复用现有packer和三关，机器与视觉不互替。不得改宽断言、skip/xfail、放页框、隐藏文字或改网表。单进程带timeout；不真机、不git、不删除、不派下级、不用workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多40步或30分钟，交回≤2000字：最小diff、先红/两变异、四side与冲突读数、feedback实际槽位/包块、整图32脚审计、聚焦计数、渲染路径、未覆盖项。没有整图候选或渲染只能交部分/停止，不能写P5完成。
