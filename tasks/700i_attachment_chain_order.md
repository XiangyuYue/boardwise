# 700I：attachment 中点按阅读链接线，不按角度绕行

> 状态：完成（仅 attachment 网链序，主代理独立验收通过）。实际 FB_SENSE=70，普通链与另四岛不变；整页包块和文字证据另批，P5 未完成。

## ① 前因后果

700H 的 mainPaths attachment 已让 U4 侧移、REF 落在70单位分压 trunk 中点，但实际 FB_SENSE 被 `_chain_order` 按角度排成 R8→R7→REF，R8→R7 绕成90的U，再加 R7→REF 的35，总画长125；整页另因块包高10而 layout-unsat。主代理已从真实 plan 复核，证据 `evidence/700h/report.json` 与 `.tmp_700h/main-review-run.log`。本批只在 attachment 显式路径上覆盖链序为 R7→REF→R8（反向等价），让 R7/REF/R8 各段直连；不改普通 `_chain_order`、不改页框/包块。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `presentationspec.py` 为700H，SHA-256 `7421263be627f7d7917144860fb4f5b26328b3cd3d48bd72c7933bb2c6797cb2`。
- `islandlayout.py` 为700B/D/F/H，SHA-256 `6978543228464eeef36289adf27a2ccdf85ae24e571e2b01a4eb21fbdb664fb5`；固定备份 `.tmp_700h/main-review/islandlayout.good700h.py`。
- 700H 新测试主代理复现 **20 passed / 1 failed**，唯一红是 FB_SENSE 125≠70。
- 整页仍 layout-unsat，不能写 P5 完成。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/engines/islandlayout.py`；
- `tests/test_700h_chain_attachments.py`（只追加链序/实际画长断言，不改既有断言）；
- `docs/draw.md`（仅 attachment 链序说明）；
- `.tmp_700i/**`、`evidence/700i/**`。

禁止改 presentationspec/drawcompiler/islandcompile/readability/pagecompiler/placement、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–H证据/P5输入。禁止 git、删除、daemon、真机、全量；不得改普通 `_chain_order`、页框/包块/ROLES/kind/阈值/全局权重，不新建router。

## ④ 交付物与验收

1. 先 cp+SHA 备份 islandlayout/测试；新测试先在未改生产上红。复用 mainPaths 的 parts 顺序和 attachment part/pin，为中间网建立**该网专用**的引脚链：R7 的中点脚 → attachment REF → R8 的中点脚。其它网和其它文档继续用原角度链。
2. 让 `_wire_net` 在且仅在该 attachment 网使用这条覆盖链；每段仍走现有 `_route` 与 `_junction_dots`。不得通过允许穿外来脚、删障碍或写死R7/R8/U4实现。链中额外未建模成员须具名拒绝，不得静默丢脚。
3. 断言：实际 FB_SENSE 画长=70；链为 R7.2→U4.REF→R8.1（或完全反向），没有x=-50的U；无非法T/额外短接、hard=[]；普通 `_chain_order` 与无 attachment 几何逐字节不变。
4. 重跑实际 P5 五岛：保存 FB_SENSE segments、gate、plan/SVG；整页包块若仍超界，只记录精确bbox与拒因，**不改页框**，留后续姿态/包块批。
5. 聚焦：700H/700F/700E/700B +548b四文件+620a/618+548d两岛，独立 `--basetemp=.tmp_pt_700i`；620a引擎登记旧红按实际披露，不擅自改钉。
6. 至少两项变异：删除 attachment 链覆盖→125/U形回红；错误覆盖为R8→R7→REF或普通网也覆盖→先红/负控红。cp+SHA恢复。保存修后渲染，主代理亲看后才关闭路由缺口。

## ⑤ 纪律与红线

复用现有阅读链、router、junction和gate；普通网络行为不变，机器与视觉不互替。不得改宽断言、skip/xfail、隐藏文字、放页框或改网表。单进程带timeout；不真机、不git、不删除、不派下级、不用workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多40步或30分钟，交回≤2000字：最小diff、先红/两变异、实际segments与70单位证据、普通链/无附件零变化、聚焦计数、整页剩余拒因、渲染路径。只有路由缺口关闭才可写700I完成，不能写P5完成。
