# 715D — LDO 电源旗与轨名的 A/B/C 对照

## 结论

**C 相对最可读，但三候选均视觉 fail，未验收，不端图。** 生产未改。补旗解决了 saved finding 与轨名问题，却没有消除左侧 IN/GND 走线歧义。

## 三组对照

| 候选 | 输入与旗 | 机器/保存证据 | 独立视觉 |
|---|---|---|---|
| A（715C） | 原 VCC_5V/VCC_3V3，无对应旗 | 9/9 脚、三组导体；保存 2 条缺旗 finding | fail，轨名和电压不可辨 |
| B | VCC_5V→VIN、VCC_3V3→OUT，复用 PWR-VIN/PWR-OUT | 1 候选、9/9 脚、三组导体；VIN/OUT/GND 各 1 旗，saved finding 0 | fail，I/O 改善但 OUT 不证明 3.3V |
| C | 保留 VCC_5V/VCC_3V3，使用夹具几何的具名别名 | 1 候选、9/9 脚、三组导体；两 VCC 旗加 GND 各 1，saved finding 0 | **相对最可读，仍 fail**，左侧 IN/GND 歧义未消除 |

B/C 的 `readability.check` hard/grammar 均为空，三组导体完整。夹具来源明确写为 `tests/fixtures/drawapply/library.json` 的既有几何及别名，**不是新真机实测**，图片仍是离线诊断预览。

## P44（C）

- P1：C1→U1.3 = 105，C2→U1.2 = 105；只是诊断距离。
- P2：VCC_5V、VCC_3V3、GND 各 1 旗。
- P3：9 段，最大 path−direct = 30。
- P4：原点跨度 370 × 20。

详细数据在 `vcc-layout-review.json`。P44 与 compile 不替代视觉。

## 独立盲读

`blind-ab-reply.txt` 判 A/B 均 fail。B 的 VIN/OUT 使 I/O 更直观，但 OUT 不是 +3.3V，且左侧接地完整性仍有歧义。

`blind-abc-reply.txt` 判 C 的输入 5V、输出 3.3V 与 U1 注一致，明显优于 B；但左侧 IN/GND 是否短接、GND 到右下 GND 旗的实际连通仍无法仅凭图排除，故仍 fail。读者将 pin3 说成 GND，而源 profile 是 pin3=IN，这也是图面误读证据。R1 是本地负载，不冒充外部输出。

主审实际读取 A/B/C：C 的三枚旗及网名清楚，未见穿体或确认的跨网交叉；主审同意不能仅凭这些优点放行左侧歧义。

## 调试与边界

- 初次只改电路网名，mainPaths 仍引用旧 VCC 名，被路径合同拒绝；随后同步声明，保留原拒因日志。
- 曾把输出网写成 VOUT，编译器实际查找 `PWR-VOUT`，与夹具 `PWR-OUT` 不符；先改 OUT 验证键关系，再恢复原 VCC_3V3 并用具名别名。没有删除 finding 或修改生产来掩盖。
- 当前剩余缺口是左侧回流与 IN/GND 视觉区分，不是继续补旗。下一批应只诊断该走线，不再调网名或旗标。

## 执行与文档

主代理负责输入对照、生产编译、P44 和主审，两个新独立代理分别完成 A/B 与 A/B/C 盲读。未跑全量、真机、bridge、daemon、提交或发布。文档同步 roadmap、TASKMAP、SCHEDULE、handoff、draw-line、draw-agent-assets、docs/draw.md、任务书与 `tests/test_doc_claims.py`。声明钉 `focused-d32464a3d5` 为 **98 passed in 5.14s**。
