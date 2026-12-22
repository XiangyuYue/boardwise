# 713F　异网脚尖局部避让：复现完成，实施未开始

## 当前状态

**生产前复现完成，修复尚未实施。** 实现代理首次 UNKNOWN 退出时没有留下生产或测试改动。恢复后只完成只读复现，本批不把平台中断写成技术失败，也不写成修复完成。生产 drawcompiler SHA 始终为 `ba50795340b8edeb61dfc66b8b60c34d3ee57e433b5ae961f64f61f6e26dd0a3`。

## 有效前后对照

`repro.py` 使用 `_case` 和 native-attr+side，add 仅追加同型号 C_GEN，两脚分别加入 VCC_3V3 与 GND。代理实测 base `ok=true candidates=1 rejected=5 elapsed=2.44s`，add `ok=false candidates=0 rejected=7 elapsed=16.94s`。

主线随后独立执行：

```powershell
& .venv/Scripts/python.exe -B -X utf8 -u evidence/713f_draw/repro.py *> evidence/713f_draw/independent-repro.log
```

断言全部通过。脚本经 `_prepare`、首个 `_variants` 和 `_place` 直接取得摆位，不通过旗位错误反推：C_GEN origin `[120,570]`、rotation 270，`C_GEN.1=(120,585)`，`R8.2=(120,585)`。这两个脚分属 VCC_3V3 与 GND。完整输出在 `repro.log` 与 `independent-repro.log`。

## 与前批证据的边界

- 713C 的 U7 本体负控属于原状已经失败的 declared+side，不证明新增回归。
- 713D 的有效 native-attr 对照中，152 个单盒只有 flag-wall index4 改判。
- 713E 证明该墙属于既有 C4.2，不是 C_GEN.2。于是联合旗位批按前置条件停止。
- 本批直接钉住更上游的异网脚尖重合。旗墙不再被当作修复根因。

## 下一轮最小动作

继续同一 713F，不换批号。冻结首个摆位的关系、其它 origins/poses 和预算，只在现有 `_place` / `_branch_offset_direction` 语义下寻找 C_GEN 的局部合法座位，再调用原有 `_build_one_variant`。原 28 脚与 RESET 几何保持，新增两脚正确接入，不能出现异网脚尖重合、叠旗或穿线。

先证明能得到合法候选，再写新测试与两项独立变异。若必须移动其它支路、扩页框或降低间距才能成立，继续停止。没有合法候选时不做生产变更。

本轮文档声明测试 `focused-4a34e59bb6` 为 94 passed in 5.60s。未跑新生产聚焦、全量、真机或视觉验收。
