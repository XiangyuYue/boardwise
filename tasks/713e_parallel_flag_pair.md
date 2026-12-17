# 713E　并联两脚件的电源旗与回流旗联合选位

## ① 前因后果

713D 的 native-attr+side 对照中，原输入有 1 个合法候选，加入 C_GEN 后为 0。主线独立复算 152 个单盒负控，只有移除 flag-wall index4 `[134.5,567.5,155.5,587.0]` 才能让 C_GEN.1 得到引线。该盒可能属于新增支路自身回流旗，尚需稳定归属。713B/C 的其他失败不得混入本批。任务前证据为 `evidence/713d_draw/REPORT.md`。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。生产 drawcompiler 当前 SHA 为 `ba50795340b8edeb61dfc66b8b60c34d3ee57e433b5ae961f64f61f6e26dd0a3`，大量既有 hunk 保留。主代理备份在 `.tmp_713e_draw/before/`。上一轮关联复测为 147 passed，文档测试 94 passed。

## ③ 文件域与禁触清单

实现代理只允许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_713e_parallel_flag_pair.py`，写 `evidence/713e_draw/` 和 `.tmp_713e_draw/agent/`。禁止修改 islandlayout、grammar、core、CLI、fixtures、既有测试、docs/tasks、真实输入和竞品包。禁止 git 写、删除/移动、全量、真机、第二套布局器、扩页框/预算、降门槛、skip/xfail。

## ④ 交付物与验收

- 先在 `_place_flag` 或等价现有落旗点记录 index4 的 net/member。若它不是 C_GEN.2 或同一新增两脚件的回流旗，停止，不转其他修复。
- 用 native-attr+side 的原输入合法、加入 C_GEN 后失败作为生产前红。新测试不得依赖仓库外文件。
- 只复用现有旗位阶梯做同一两脚件电源/回流旗的联合选位。新增后 VCC_3V3、GND 各包含 C_GEN 对应脚，原有 28 个已接脚与 RESET 几何保持，新增两脚接通，hard/grammar 为空，旗盒不重叠。
- 无新增支路的既有候选保持原几何。至少一个负控证明不会通过叠旗、穿线或删除旗标凑过。
- 两项独立因果变异先红，cp+SHA 恢复后转绿。聚焦至少新测试、068I、068M、068E、068N；主线独立复验真实四题影响。

## ⑤ 纪律与红线

开工先备份当前生产文件，禁止 git restore。单进程、带超时，只跑 release_check focused。没有合法候选立即停止，不连续试参数。机器 ok 不等于视觉或真机通过，代理自报不等于主线验收。

## ⑥ 预算与交卷格式

最多 40 步或 30 分钟。交回不超过 1800 字，列实际旗墙归属、生产前红、diff 机制、命令与汇总行、两项变异和恢复 SHA、未覆盖项。根因不在授权范围或无合法候选时停止交接。
