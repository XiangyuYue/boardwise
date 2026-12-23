# Round-1 pipeline_status.json 残留键说明（主代理核查事实）

第 1 轮 `round1/pipeline_status.json` 中出现的 `error: coroutine raised StopIteration`（旧版脚本第 524 行位号匹配）为**早先一次中断尝试写入的残留键**。

续跑成功时覆盖了 `ok=true`、`step=done_bridge_and_local_assembly`，但未删旧 `error` / `tracebackTail` / `failedAt` 键。

核查事实：
- 第 1 轮提交版（commit `bc08556e7dc3f60ea13142e535e43354e3b166de`）第 524 行已是 `grammarFindingCount`；
- 最终 PNG SHA 与 `render_info.json` 一致（`round1_p07_native.png` SHA-256 = `a176a313f6c3745ba935df30a196a896df3e9b59039e1da313333866c4787b84`）；
- Protel2 逐脚对账与 lint 均实测通过（主代理已亲跑 4 次对账，读数 `0,1,1,0`）。

本文件随 `round1/pipeline_status.json` 原样归档一并保留，防止把残留键误读为第 1 轮最终失败。
