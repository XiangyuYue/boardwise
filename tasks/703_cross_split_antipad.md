# 703：过孔/焊盘隔离区不是跨参考层分割

## ① 前因后果

外部真实审查把 USB_D+ 穿过 D− 过孔 anti-pad 的 0.5 mm 区间报为 P1「跨参考层缺口」，CANL 穿过 XT30 焊盘隔离区也同样误报。`core/highspeed.py` 的 outline-minus-voids 测量本身正确，但把所有无铜区间都归成跨分割，缺少成因分类。岳要求修复，不得靠“小缝都忽略”掩盖真正分割。

## ② 当前树与基线

- HEAD `4509eb8` + 702 工作树改动；700 系绘制线禁碰。
- 本批仅 `src/boardwise/core/highspeed.py`、`src/boardwise/rules/pcb/highspeed.py`（如需证据文案）、新 `tests/test_703_cross_split_antipad.py`、本任务书与 `.tmp_703/`。
- 既有 200B 测试 `test_a_void_in_the_pour_is_read_as_a_gap` 没有关联过孔/焊盘，必须仍为 BREAK_GAP；真实长分割、boundary、PLANE/no-reference/no-coverage 语义不变。

## ③ 公开合同

新增隔离区 break 类别（建议 `BREAK_CLEARANCE`）与 `TrackCoverage.clearances` 审计列表，默认空，不破坏既有构造。

对每个位于两条 covered runs 之间的 uncovered 区间，只有同时满足以下条件才归为 clearance，而不是 BREAK_GAP：

1. 区间 start/mid/end 三点都落在同一个 ground pour 的同一个 void 内（边上算内）；
2. 该 void 内至少有一个过孔或焊盘中心；
3. 该过孔/焊盘 net 与 pour net 不同（同网不是 anti-pad）。

否则保持 BREAK_GAP。不得引入长度阈值；长缝、跨多个 void、无器件中心的 keepout 都不能借此豁免。clearances 只作审计，不触发 `pcb-hs-cross-split` WARN；若同一 track 同时有真 gap，可在 finding evidence 注明另有 N 处 clearance 被排除，但不许把它算进断点数。

## ④ 测试与 negative control

- USB 形态：track 穿过含异网 via 的圆形/矩形 void，coverage.clearances=1、breaks=[]、rule 无 finding。
- XT30 形态：异网 through-hole pad 同样排除。
- 原有无器件 void 仍 BREAK_GAP；长分割跨 void 仍报；同网 via 不豁免；跨两个 void 不豁免；void 内无器件中心不豁免；boundary 不变。
- 真 gap + anti-pad 同时存在时只报真 gap，审计保留 clearance；老 200B 全部回归。
- 主代理至少两处变异：去掉 clearance 分类、把任意 void 都豁免，均先红后 cp+SHA 恢复。

## ⑤ 纪律与兼容

不改 high-speed net 集合、severity、diff-pair、ground-via 等其他规则；不改 fixtures、真实设计、绘制线、git；零删除/联网/部署。合成几何覆盖，真实外部归档未提供，不声称真机验收或层映射/GND 孤岛已修。

## ⑥ 预算与交卷

一个 coder，≤40 步/30 分钟，≤1500 字，命令→汇总、变异恢复 SHA、未覆盖项；主代理独立 diff/变异复核。未验收不得写完成。

## ⑦ 实际状态（子代理交卷，2026-12-08）

### 落点

- `src/boardwise/core/highspeed.py`：新增 `BREAK_CLEARANCE = "clearance"`、`TrackCoverage.clearances`（默认空）、`_anti_pad_voids()`、`_is_clearance()`；gap 循环按 §③ 三条件分流，clearance 进 `clearances` 不进 `breaks`，`breaks` 排序不变。
- `src/boardwise/rules/pcb/highspeed.py`：**字节未动**。§③ 的「evidence 注明另有 N 处 clearance」是可选句，而该文件字节被 `tests/test_126a_pcb_review_plumbing.py::test_the_rulebody_digest_covers_the_pcb_subpackage` 的 `recursive == "637a7631"` 钉住；本批文件域不含该测试，故不加该句，规则对 clearance 天然静默（`not coverage.breaks` 即跳过）。
- `tests/test_703_cross_split_antipad.py`（新，12 例）。

### 判据实现（逐条对应 §③）

1. 区间 start/mid/end **三点都**在同一个 pour 的同一个 void 内（`point_in_polygon`，边上算内）：`_is_clearance` 取三参点逐个判，任一点出界即 `BREAK_GAP`。
2. 该 void 内至少有 via/pad 中心（先 vias 后 pads，确定性）。
3. 该对象 net 非空且 ≠ pour net（同网、无网名均不豁免）。

无任何长度/宽度阈值：长缝、跨多 void（三点不同 void）、无器件 keepout、同网 via 全部 `BREAK_GAP`。

### 测试读数（原文汇总行）

- `pytest tests/test_703_cross_split_antipad.py -q` → `12 passed in 0.33s`
- `pytest test_703 test_200b test_200c1 test_200c2 test_182 test_200a test_owner_rules test_layer_rules test_doc_claims test_069d_doc_claims -q -n 6 --dist loadfile --basetemp=.tmp_pt_703` → `254 passed in 22.18s`
- `pytest tests/test_126a_pcb_review_plumbing.py -q` → `1 failed, 14 passed`，红项 `test_the_rulebody_digest_covers_the_pcb_subpackage`（`recursive 7f8b7da9 != 637a7631`）。**非本批因果**：`git status` 显示 `src/boardwise/rules/pcb/footprint.py` 在混合工作树里已改；把该文件还原成 HEAD 字节后实测 `637a7631`，与钉值一致。属该改动 owner 需更新的 126a 注释/钉值。

### 变异（先红后 `cp`+SHA-256 恢复）

- 备份：`.tmp_703/backup/highspeed.core.impl.py`，SHA-256 `62ea917dc85561fdab21e4218126f7ce1bd4ed72b3e58d87e1c9c4be1359d59a`（末次恢复后 `cmp` 字节一致）。
- 变异 A（去掉 clearance 分类，`if False` 取代 `_is_clearance`）：`4 failed, 8 passed` —— USB via / XT30 pad / 两处 anti-pad / 真 gap+anti 混合四例全红。
- 变异 B（任意 void 都豁免，`_anti_pad_voids` 直接收全部 void）：`7 failed, 44 passed` —— 无器件 void、同网 via、无网名 via、中心在 void 外、XT30 对照、两处 anti-pad 六例 + 老 200B `test_a_void_in_the_pour_is_read_as_a_gap` 全红。

### 未覆盖 / 遗留

- 真实外部归档（USB_D+ 穿 D− via anti-pad、CANL 穿 XT30 pad）未提供，本批只有合成几何：不声称真机验收，也不声称层映射或 GND 孤岛问题已修。
- 未加 finding evidence 的「另有 N 处 clearance」句（见上，受 126a 钉值所限）。
- 语义风险（合同内、但值得真板复核）：一个很大的 keepout void 若恰好把某个异网 pad 中心包含在内，会被判成 clearance。§③ 三条件即合同原文，本批照实现，未额外加尺寸或形状约束。

### 交卷时最终字节与变异复核（同上批内追加）

- 交卷 `src/boardwise/core/highspeed.py` SHA-256 `44defd91de37b1b474ffd540007191a6d8be8022daac02e40ba9e7991e67670e`（两处交卷前清理：`_is_clearance` 后的多余空行；`_anti_pad_voids` 改为**出现真 gap 时才计算**，covered 全程的走线零成本）。
- 变异 A/B 都对最终字节重跑过（上一节两次读数的版本在此之前，语义相同）：A `4 failed, 8 passed`、B `6 failed, 45 passed`（含 200B 老例），两次均 `cp` 备份 `.tmp_703/backup/highspeed.core.final.py` + `cmp` 字节一致 + 上述 SHA 恢复。
- 最终聚焦回归：10 个文件 `-n 6 --dist loadfile --basetemp=.tmp_pt_703` → `254 passed in 22.36s`。

## ⑧ 复核收紧（子代理交卷，对抗复核后）

前一轮实现有一个真实洞：`_anti_pad_voids` 只问「void 内有异网 via/pad 中心」，没问该对象是否碰到参考层，也没问该 void 属于哪一块 pour。实测反例：`reference=Inner2(16)` 的真实 200 mil 槽孔可被 `effective_layer_ids=[1]` 的顶层 SMD 异网 pad 豁免；void 也可来自与两侧 run 无关的第三块 pour。

### 改法（`src/boardwise/core/highspeed.py`）

1. **参考层过滤**：`_anti_pad_voids(board, pours, reference_layer_id)`，对象铜层复用 `core.measure._element_layers`——via 走 `via=True`（桶身减 `unused_inner_layers`），pad 走同函数的 pad 支（`effective_layer_ids` 已解析则读它，未解析走 127b 前兜底）。只有 `reference_layer_id in layers` 的对象才可当 anti-pad 中心；无 net 仍不算。每对象的层读数**只算一次**，逐 pour 只比 net。
2. **两侧 pour 过滤**：gap 分类只把 `ordinal ∈ previous.pours ∪ following.pours` 的 void 交给 `_is_clearance`，第三块 pour 的 void 不再能豁免该区间。
3. `_anti_pad_voids` 返回 `(ordinal, void ring)` 二元组；其余口径（三点同 void、边上算内、无长度阈值、`clearances` 只审计）不变。

### 新增负例（`tests/test_703_cross_split_antipad.py`，共 15 例）

- `test_a_top_only_smd_pad_does_not_exempt_a_void_on_the_reference_layer`：`effective_layer_ids=[1]`、无孔、异网 → ref 16 的槽孔仍 `BREAK_GAP`、`clearances=[]`、规则 1 行。
- `test_a_bottom_only_pad_does_not_exempt_a_void_on_an_inner_layer`：`[2]` 同理。
- `test_a_void_belonging_to_a_third_pour_does_not_exempt_the_stretch`：p3 的 void 整条覆盖 400–600、内含**全层**异网 via，两侧铜属 p1/p2 → 仍 `BREAK_GAP`。
- 原 USB（全层通过孔 via）/ XT30（`[1,15,16,2]`）正例不变。

### 读数与变异

- `pytest tests/test_703_cross_split_antipad.py -q` → `15 passed in 0.35s`。
- `pytest test_703 test_200b test_200c1 test_200c2 test_182 test_owner_rules test_layer_rules test_doc_claims test_069d_doc_claims -q -n 6 --dist loadfile --basetemp=.tmp_pt_703` → `245 passed in 23.12s`。
- 变异 C（删参考层过滤：`reference_layer_id in layers` → 恒真）→ `2 failed, 13 passed`（TOP-only / BOTTOM-only 两例红）。
- 变异 D（删 pour 集合过滤：`voids = [void for ordinal, void in anti_pads]`）→ `1 failed, 14 passed`（第三 pour 例红）。
- 两次均 `cp` 备份 `.tmp_703/backup_layer/highspeed.core.final.py` + `cmp` 字节一致 + SHA-256 `7346cdd41386e8949504516d858882d48b96cc6a57352010c39aaa4b351f4a11` 恢复。

### 仍未覆盖

真实外部归档/真机样本未提供，只有合成几何；不声称真机验收。126a 的 rulebody 钉值红项仍是混合工作树里 `rules/pcb/footprint.py` 所致（`rules/pcb/highspeed.py` 本批字节未动），归其 owner。
