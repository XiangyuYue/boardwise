# 717I — 旗标空间不足时的局部座位重排

## 结论

**通用局部座位重排已落地，717G 自动与 717F 显式红项均转绿；R2/C5 通道、pin-wall、BOOT0 长网与 S-22 独立视觉均 pass。** 生产自动把 C5 左移 2 格，而不是扩远旗标、删除 guard 或手写最终 LayoutPlan。公共地长回路、源网 BOOT0 语义、原生写回与整页交付仍分开保留。

本批同时确定后续方向：参考电路只作反例与测量尺，不作布局模板；下一批转向未见拓扑和声明扰动，避免把“这几块板更像了”误当泛化。

## 通用能力与生产改动

- 既有全部搜索轮与 topology 均无候选、且独立 readability 拒因为 `flag-body-on-wire` 时，从 violation 的旗锚点沿同网 lead 找到另一端所属已放置 branch 件。
- 复用 `_branch_offset_direction`，只沿该分支自身行轴逐格外移，最多 `LOCAL_SEAT_RETRY_STEPS=8`；每步都由同一 `_build_one_variant` 完整重建、同一 gate 验收，首个通过者进入唯一 `_record_built_candidate`。
- 仅 `slot.kind="branch"` 且 owner 在 placed 中的件可移动，非 branch、非 pin 端、非旗 violation 与错误旗索引均无 target。
- 主审补入墙钟预算：每次 build 前 `_time_budget_gate`，planned=targets×8；无 target 不调用。新增独立测试证明三次调用为 done 0/1/2、planned 8。

最终生产 SHA-256：`047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`。

## 双入口独立重编

自动与显式均从原输入重编，而非消费代理布局：

| 项 | 结果 |
|---|---|
| C5 origin | `(125,565)→(115,565)`，仅左移 10=2 格；R2/C4/U1 及其它 origin 不变 |
| C5.1 VCC 路径 | `(115,585)→(115,590)→(95,590)→(95,595)` |
| 旗距 | y 差 10、曼哈顿 30，`C5_anchor_distance=10≤60` |
| R2 本体间距 | 最小 4.5277 ≥ 2 |
| 外来 pin wall | `C5_pin_wall_crossings=[]` |
| BOOT0_N | 2 标签、2 条 5 单位同轴短载体；R2.1 竖直、U1.12 水平向左 |
| NRST_N | 一条连续直线，不标签化 |
| 其它 | 28 wired、52 unmentioned、显式 NC=0、saved/hard/grammar 空 |

自动 geometry `6ba2bf782e89e24a5a18db4b17d0b721fa7350ec1d7a8de894fba04facbc5f1f`，原 presentation digest 保留；自动 fallback 为 BOOT0_N route-bends，显式 fallback 为空。modules/islands 和去耦顺序未改。

## 独立视觉

新代理 `mcu-seat-retry-blind` 对比 717G 与 717I，原文在 `blind_reply.txt`：

- 旧图 VCC 横段穿 R2.2 引脚线；新图 VCC 在其左侧转弯下接 C5.1，R2.2 独立下公共回线，旧横穿消失。
- R2.1 接 BOOT0_N、R2.2 接公共回线，下拉成立；C5 上端 VCC、下端公共回线。
- R2/C5 通道、pin-wall 可读性、BOOT0 长网与 S-22 均 **PASS**；未见穿体、跨网交叉或文字压盖。
- 公共地长回路与 U1.12=PA0/PB8-BOOT0(61) 的源网语义仍需另核，未被用于掩盖或否定本批局部修复。

主代理实际读取整页与 `r2-c5-detail.png`，确认 C5 新座位、VCC 横向段、R2.2 引脚线和公共地结点分开可读。

## 测试与变异

- 主代理单文件 `focused-8946eb45ee`：**11 passed in 56.64s**，含墙钟闸调用测试。
- 主代理合并 `focused-6de2bdc014`：**36 passed in 193.61s**，717G/F 原两红转绿，717H 三项仍绿。
- M1 禁用 retry：`focused-6de68e6fc0` **4 failed, 7 passed**，通用重试、墙钟与双入口均红。
- M2 删除 pin 归属：`focused-cf66aeb5b2` **3 failed, 8 passed**，通用目标与双入口均红。
- 两次均从 `.tmp_717i_draw/drawcompiler.main-fixed` Copy-Item 恢复，SHA 一致；恢复后 `focused-9cadffbbb6` **11 passed in 60.11s**。

以上为 focused，不是全量。未做真机、bridge、daemon、提交或发布。

## 下一步：从参考修复转向未见输入

下一批不再继续磨这张 MCU 图，改用未见拓扑、声明扰动、旋转/镜像、密脚和支路增减验证同一自动管线。每个能力必须跨输入复用，不能再以 reference-replay 或某张参考图的视觉相似度冒充泛化。原生回读、公共地策略、NC 显式设计意图与源网 BOOT0 语义另留。声明钉首次因 717H 历史基线误指当前 SHA 得 `1 failed, 110 passed`，改为校验其基线备份后 `focused-87a0801495` 为 **111 passed in 4.54s**。
