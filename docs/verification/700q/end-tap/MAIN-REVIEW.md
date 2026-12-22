# 端部 T：主代理复核与回滚记录

## 结论

**端部 T 实验判废并回滚。不是可用能力，不得 apply。当前生产已恢复到实验前可用 candidate。**

## 主代理独立复算

- 合成端部 T 测试：**6 passed**，只证明合成夹具中的座位/顺序逻辑。
- P5 正式 `draw compile`：**exit 5，0 candidate**，与实现方报告一致：
  - `netlist-partition-mismatch`：U4.2(LED_K) 与 R8.2(SEC_GND) 等并成节点；
  - `wire-through-body segments[25] + parts[R8]`；
  - `name-row-vertical segments[28] LED_K`。
- 实测几何：second+30 使 U4.REF 落在 R8 体内，U4.2 与 R8.2 同点；first 端外同理会撞 R7。30 不能清过 R8 的 40 引脚跨距。

因此“second+30 可让 LED_K 离开 FB 干线并缩短接地”的预测被正式页推翻。不能拿合成绿或接地理所当然缩短来抵消短接。

## 用户批准的回滚

用户选择「恢复基线并移出测试（推荐）」。实验文件先复制保留，再执行：

1. `islandlayout.py` 由 `.tmp_700q_endtap/islandlayout.py.bak` 恢复，SHA-256 回到：
   `B6FA7FCE45A3835E2C2D1B816AF5768EAAF0DEC4D015BEF867FCE49F1BBD97A6`。
2. `tests/test_700q_attachment_end_taps.py` 移到 `evidence/700q/end-tap/test_700q_attachment_end_taps.py`，测试目录中已不存在；这是经批准的移动，不是直接删除。
3. 实验生产副本另存 `evidence/700q/end-tap/islandlayout.end-tap.py`，SHA 为 `E573C9A2…`，仅供分析，不进入生产。

## 恢复后验收

正式源码 CLI 重跑同一 P5 主链变体和方向校正 profile：

- `draw compile` **exit 0，1 candidate**；
- geometry 恢复 `337c3311c8ab…`；
- crossings=1（仅反馈）、bends=5、wire_length=1234；
- 相关五文件回归：**54 passed in 4.36s**。

日志：`.tmp_700q_endtap/restored-compile.log`、`restored-tests.log`。

## 未解决的反馈缺口

端部 T 没有解决原问题：U4 的 REF/CATHODE 同侧造成 FB_SENSE × LED_K 交叉，U4.3 接地仍长，R9–R7 仍过挤。四个 side 与 16 组初始姿态组合已在 `ATTACHMENT-RECON.md` 中排除，端部 30 也已排除。

下一步不能继续机械扩大 30/40/50，也不能改网表或拆反馈岛。需要重新决定反馈 attachment 的合法表达（是否允许新的语义合同/不同符号或受控 agent-adjusted），并先写清电气与视觉约束；没有新合同前停止布局补丁。

无 git 写、无真机、无 apply；失败证据全部保留。
