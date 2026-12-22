# 713F　新增支路的异网脚尖局部避让

## ① 前因后果

713D 证明 native-attr+side 原输入有 1 个候选，新增 C_GEN 后为 0。713E 进一步确认 flag-wall index4 属于既有 C4.2，而 C_GEN.1(VCC_3V3) 与 R8.2(GND) 同 at `(120,585)`。主线已从保存的 poses/origins 独立复算该重合。后续旗位失败是重合后的表现，本批只处理异网脚尖的局部摆位避让。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。生产 drawcompiler SHA `ba50795340b8edeb61dfc66b8b60c34d3ee57e433b5ae961f64f61f6e26dd0a3`。主备份 `.tmp_713f_draw/before/drawcompiler.py`。713B/C/D/E 均未形成生产修复。

## ③ 文件域与禁触清单

仅允许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_713f_foreign_pin_tip_repair.py`，写 `evidence/713f_draw/` 和 `.tmp_713f_draw/agent/`。禁止改 islandlayout、placement、grammar、core、CLI、既有测试/fixtures、docs/tasks、真实输入、竞品、真机或 git。禁止第二套布局器、扩页框/预算、降低间距、删除支路、skip/xfail。

## ④ 交付物与验收

- 新测试以 native-attr+side 原输入合法、加入 C_GEN 后失败为生产前红，并直接断言 C_GEN.1 与 R8.2 重合，防止只钉旗位症状。
- 只复用现有摆位关系、姿态和局部修复入口，让新增支路离开异网脚尖，不改变其电源/地归属，不移动无关器件或 RESET 几何。
- 原 28 个已接脚保持，C_GEN 两脚正确接入，hard/grammar 为空；不存在异网脚尖重合、旗盒重叠或穿线。
- 无此碰撞的现有候选保持原几何。至少一个负控证明不会通过隐藏/删除脚、叠旗或放宽碰撞凑过。
- 两项独立因果变异先红，cp+SHA 恢复后转绿。聚焦新测试、068I/M/E/N，主线复跑真实四题影响。

## ⑤ 纪律与红线

实现前再次备份生产，禁止 git restore。单进程带超时，只跑 release_check focused。不能用拓扑搜索的其他既有失败掩盖目标，不得为凑过改其它支路。无合法候选立即停止，不连续扫描参数或扩域。

## ⑥ 预算与交卷格式

最多 40 步或 30 分钟。报告含重合坐标、生产前红、实际 diff、命令汇总、两变异与恢复 SHA、未覆盖项。没有合法候选即停止，不声称完成。

## 当前交接（2026-12-16）

实现代理首次平台异常，未留下改动。恢复后只完成生产前复现，主线独立复算一致。base=1 候选、add=0，C_GEN.1 与 R8.2 直接计算同为 `(120,585)`。生产未改，下一轮继续同一任务，不换批号。证据见 `evidence/713f_draw/REPORT.md`。

## 局部候选停止记录

沿既有方向左移一格后，C_GEN.1 与 R8.2 分离，但 R8.2 地旗无位。136 个单盒负控 0 命中，没有单盒修复依据。当前局部避让方案停止未验收，生产未改。后续联合座位侦察转 713G，见 `evidence/713f_draw/CANDIDATE-REPORT.md`。
