# 700K：700F/700H 派生合同与引擎证据对齐

> 状态：完成（主代理独立复跑350 passed）。538 spy 已透传可选输入，620A 已真实重录；未改绘制行为。P5文字/native视觉、真机profile与另一拓扑仍开放。

## ① 前因后果

700F 给 `islandcompile.layout_island` 增加可选 `series`，700H 又增加 `main_paths`；`test_538_island_compile.py` 的 `layout_spy` 仍按旧签名调用，主代理全聚焦复现4红。700H 修改 `drawcompiler.py` 后，`test_620a_replay_engine_current.py` 的两条引擎登记也按预期变红。700J 全聚焦实测 **344 passed / 6 failed**，失败集合完全一致。该批只修这些派生面，不能把失败改成 skip/xfail，也不把真实P5问题藏起来。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandcompile.py` 当前 `2AB61E9BAE46D956D6529C0842654C6FC56A15FFC9AA78A109F6FD4B8FFF3453`；`drawcompiler.py` 当前 `6BF0200AC3F0A12A7403F1FB5642FFFC0A1A6BE2C94E253D6F8091D2FBB00120`。
- `islandlayout.py` 为700J `059076a8845ce40dd128527cbd95546c2f1efd8c5ebad4742ca95be84436c34c`，本批不改。
- 700I/J 已有独立变异证据；P5 整图1候选、32脚一致、包块合格，文字/位号/原生视觉仍未通过。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `tests/test_538_island_compile.py`（只让 spy 透传新增可选参数）；
- `evidence/548P126/replay/**` 与 `.tmp_631b/**` 中既有重录脚本明确生成的引擎证据；
- `.tmp_700k/**`、`evidence/700k/**`。

主代理只新增本任务书并审查最终diff。禁止改任何生产src、其他tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–J证据/P5输入；禁止改历史禁地 `outputs/011e* / 014_* / 015b_* / 016_*`。禁止 git、删除、daemon、真机、全量测试；不得改断言宽度和测试语义，不skip/xfail。

## ④ 交付物与验收

1. 先 cp+SHA 备份538测试与将被重录文件，列出重录脚本实际写集。`layout_spy` 只增加可选 `series=()`、`main_paths=()` 并原样透传，不能只吞参掩盖调用；保存4红→全绿原文。
2. 按既有工序运行 `evidence/548P126/replay/replay.py` 与 `.tmp_631b/refresh_provenance.py`，再跑 `test_620a_replay_engine_current` 与 `test_618_p126_provenance`。记录当前 `drawcompiler/placement/pagecompiler/islandlayout` 摘要与写集diff；不得手工编hash替代重录。
3. 变异：删除spy新增可选参数→538原4红复现，cp恢复；把登记hash改错→620a两红复现，按重录工序恢复，不用git restore。
4. 重跑700J同23文件，目标 **350 passed / 0 failed**；如另有红项，逐条披露不得写成全绿。另跑 `test_doc_claims.py` 与owner/layer必要测试，独立 `--basetemp=.tmp_pt_700k`。
5. 交最终diff、实际命令/计数、hash和未覆盖项。P5视觉、真机profile、另一拓扑不在本批。

## ⑤ 纪律与红线

派生合同必须跟生产同义，不能删断言或重写业务输入来凑绿；重录证据必须可复算。不得改生产、放页框、改网表或隐藏失败。单进程带timeout；不真机、不git、不删除、不派下级、不用workflow。

## ⑥ 预算与交卷格式

一个 coder，最多40步或30分钟，交回≤2000字：spy diff、重录写集与hash、538/620a/618原文、350项命令与汇总、两变异恢复、未覆盖项。没有真实重录不得写完成。
