# 713E 停止交接：flag-wall index4 不是 C_GEN.2 的回流旗

## 归属事实（授权范围内的前置判定失败）

生产 `drawcompiler.py` 与主备份 SHA-256 均为 `ba507953…dd0a3`。按任务书要求先记录落旗点：在 `_place_flag` 调用点包一层只读记录，不修改生产。`native-attr+side` 加 `C_GEN` 的 add 输入仍为 `ok=False, candidates=0, rejected=7`; 唯一 `C_GEN.1` 旗位失败发生在 `(120,585)`。

`_place_flag` 调用 #3（从 0 计）稳定生成 `flag-wall index4 [134.5,567.5,155.5,587.0]`：

- net=`GND`，ref=`PWR-GND`，anchor=`(145,567.5)`，rotation=`180`
- lead=`((175,555),(145,555),(145,567.5))`
- 其他 GND 旗放置同样为 `PWR-GND`；该引线起点 `(175,555)` 是既有 `C4.2` 的脚点（C4 origin=`(175,570)`），故 index4 是 **C4.2 的既有回流旗**。

`C_GEN.2` 的脚点在 `(120,555)`；其自身 GND 旗是调用 #6：anchor=`(60,542.5)`，lead=`((120,555),(60,555),(60,542.5))`，生成墙盒 `[49.5,523,70.5,542.5]`，不是 index4。C_GEN.1 与既有 R8.2 的脚点还重合于 `(120,585)`（调用 #7 的 GND 旗引线也从这里出发），这进一步说明当前现象不是“同一新增两脚件电源/回流旗”的墙盒遮挡。

## 处置

任务书规定：“若它不是 C_GEN.2 或同一新增两脚件的回流旗，停止，不转其他修复。”因此立即停止：未改生产，未新增测试，未跑聚焦/全量/真机，未调整页框、预算、门槛或旗位阶梯。当前无候选，没有可以声称的修复或验收。

## 证据与复算

探针：`.tmp_713e_draw/agent/probe_owner.py`（副本 `evidence/713e_draw/probe_owner.py`），命令：

```powershell
.\.venv\Scripts\python.exe .tmp_713e_draw\agent\probe_owner.py
```

真实输出汇总：`ok False cands 0 rej 7 sec 16.23`、`snap placements 18 walls 24`、`INDEX4 [134.5, 567.5, 155.5, 587.0]`。完整只读 JSON 与日志：`evidence/713e_draw/owner_probe.json`、`owner_probe.log`。生产 SHA 与备份复核为 `ba507953…dd0a3`。未覆盖项：未推导替代修复、未证明通用解法、未跑测试；这些不属于本批“根因不符即停”的授权范围。
