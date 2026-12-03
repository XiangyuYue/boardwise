# 706：近零占位孔导致跨层误报

## 前因与基线

真实只读样本 PCB-A（仅本地 `.tmp_lzgj_readonly/`，严禁入库、公开或 harvest）证明：
多只贴片封装的 PAD 写 `holeType=ROUND`、`width=height=0.03937` mil（1 µm）。
`_pad_hole()` 目前接受任意正数，`pad_effective_layers()` 因而把这些贴片当成贯穿全铜层的孔。
在线回读证明 8 对 `pcb-pad-overlap` 全是顶层×底层；51 条 `pcb-component-spacing`
中另有 11 条同类跨层告警。宿主严格 DRC 没有这些焊盘重叠错误。

- 生产文件 `src/boardwise/parsers/epru.py` 当前未修改，SHA-256
  `42a91743e4de1ba299675be09528251a49bc699da2aa8f135902a62ea35288c3`。
- 真实归档 SHA-256 `cbe53eaf7e07fd38de2a23773016855cdbdc1db040355fd96fa2f26ebcf111c7`。
- 旧报告 SHA-256 `7c5e649f323abde3b7cae66380451c90a75c067484f2c778758318a5de06d815`。
- 既有聚焦基线：97 passed in 18.18s（162b、R2-2、R2-2b、127b、038Y2）。
- 主仓 HEAD `4509eb8`，工作树混有 700 系绘制线及 702–705 审查线在途改动；均不得碰。

## 公开合同

只修 `_pad_hole()` 的输入归一化，不改规则、严重度、报告 schema、CLI 或几何判据：

1. `hole` 非对象、宽度非正数：仍无孔，旧行为不变。
2. `holeType=ROUND` 且 `width == height == 0.03937` mil（允许 `1e-6` mil 浮点误差）：
   是近零占位记录，不是真实钻孔，返回 `(None, None, None, "")`；`plated` 原值保留。
3. 其它正孔径（包括 `0.03938` mil、微孔、真实 ROUND、SLOT）不得被新分支吞掉。
4. 归一化后 `PadTemplate.has_hole` / `PadGeometry.has_hole` 为 false；贴片铜层跟随后续
   `pad_effective_layers()` 的 placement face，不再变成全铜层。真实孔与 `MULTI_LAYER_ID`
   仍跨铜层；NPTH 的 `plated is False` 分支不变。
5. 不改 `PadGeometry`、`measure.py`、任何 rule 或 Rust。`rust/` 未检索到 PAD hole 对应实现。

回退方式：仅恢复 `_pad_hole()` 本批 hunk 即回到旧行为；禁止 `git restore/checkout`，
实现前先 `cp` 备份，变异后必须 `cp` 恢复并核对 SHA-256。

## 两个实际消费者与 negative control

- `pad_copper_overlap`：顶×底两个带近零占位孔的贴片即使平面投影相交也不重叠；
  两个真实正孔径焊盘在同样条件下仍重叠。不能用永远为假的断言凑绿。
- `component_distance` / `pcb-component-spacing`：跨层贴片对不可测量；真实贯穿孔对仍可测量。
- `_pad_hole()` 参数化：空孔、零孔、占位孔及容差边界、`0.03938`、真实 ROUND、SLOT。
- `build_pads()` 集成：placement layer 1/2 分别得到有效层 [1]/[2]；真实孔仍得完整 copper set。
- 其它 finding 不得因修改规则文本、阈值或项目黑名单而消失。

## 真实样本差分

同一归档、同一 CLI，分别使用旧报告与新输出：

- `pcb-pad-overlap`：8 ERROR → 0。
- `pcb-component-spacing`：已核实的 11 条跨层对 → 0；其余 40 条同层对不得被项目名过滤。
- 对全部 finding 按 `(rule_id,severity,target,message)` 做差分；其它变化必须逐项解释，
  不得用总数相等掩盖替换，也不得宣称剩余 78 条 WARN 全是真实设计问题。
- 样本只读，不重新打开或编辑在线工程；新输出放 `.tmp_lzgj_readonly/checkup-706-after/`。

## 兼容矩阵

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| V3 / V4 宿主 | 无新真机；V4 在线回读仅作旧基线 | V3 已停止支持；不声称新宿主验收 |
| `.epro2` | V4 当前文档导出 + 匿名合成记录 | 不声称所有库写法已覆盖 |
| `.eprj2` / `.eprj3` | 未覆盖 | 不以 `.epro2` 绿替代容器兼容结论 |
| 在线 / 离线 | 仅离线重跑；在线层读数作旧证据 | 不重新连接、切换或保存真实工程 |
| 单 / 多板 | 单板合成与 PCB-A 单文档 | 重复 PCB 双审、分歧库串板未覆盖且选择逻辑不得改 |
| 普通器件 / CBB | 普通贴片与真实孔 | CBB 未覆盖 |
| Rust | 无 PAD hole 实现可改 | 不声称完成 Rust 迁移或 Rust 差分 |

## 文件域与禁触

只允许：
- `src/boardwise/parsers/epru.py` 的 `_pad_hole()` 及紧邻常量/注释；
- 新建 `tests/test_706_near_zero_hole_placeholder.py`；
- 本任务书与 `.tmp_706/`、`.tmp_pt_706*/` 临时产物。

禁碰：`core/geometry.py`、`core/measure.py`、`rules/**`、Rust、CLI、connector、DSH、
`contracts/**`、既有 fixtures、700 系绘制线文件、702–705 文件、其它既有测试、
`tasks/TASKMAP.md`、`tasks/review-line.md`（主代理收尾时另处理）。

## 验收与预算

- 新增测试先在旧实现上得到**预期失败**，再实现转正；至少两处独立变异先红后恢复。
- 聚焦：`test_706` + 基线 97 项；再按影响面补 126a/b/c、151、182、200a、owner/layer。
- 每轮 pytest 使用 `-n 6 --dist loadfile` 与独立 `--basetemp=.tmp_pt_706_*`，不跑全量。
- 真实样本差分与仓库 hygiene 必跑；不得把所有旧 finding 数直接写成新基线而不看差分。
- 一个 coder，最多 40 步或 30 分钟；交卷 ≤1500 字，含真实命令、计数、两处变异及哈希、
  真实样本增删行、未覆盖项。零 git 写、零 rm/unlink、零部署、零发布。

## 交卷与主代理复验（2026-12-03，工作树未提交）

- 实现仅改 `_pad_hole()` 及紧邻常量/helper，新增 23 项匿名测试。最终生产 SHA-256
  `a73f4f0328f0c40c196f0319cf62c10b956065eb9bcd76b74aa49d461a8c8025`。
- 子代理在旧实现上先得 `9 failed / 14 passed`；修复后新测试+基线 120 passed、影响面
  204 passed/1 skipped、相邻几何 75 passed、hygiene 4 passed。主代理联合最终影响面
  **380 passed / 1 skipped in 34.02s**，未跑全量。
- 主代理独立变异：关闭占位分支 **9 failed / 14 passed**；占位判据恒真 **6 failed /
  17 passed**。两次均 `cp` 恢复并核对上述 SHA 一致。
- 主代理独立重跑真实归档，与子代理修复后 `findings[]` 逐条相同：0 ERROR / 59 WARN /
  21 INFO，`rules_errored=[]`。 verdict 仍 **incomplete / exit 3**，不是 GREEN，也不是
  最终投板结论；`drc`、`pending`、`unreviewed_parts`、`modules` 与子代理报告一致。
- 旧新 finding 多重集：107→80，删除 27、新增 0、消息改写 0：
  - `pcb-pad-overlap` 8 ERROR → 0；
  - `pcb-component-spacing` 51→40，其中 9 对跨层不可测，USB 两对因真实 SLOT 仍可测，
    但最近距离 139.7245/122.0636 mil ≥20 mil，不再 WARN；
  - `pcb-silk-on-foreign-pad` 15→7（6 WARN+1 INFO），另有 8 条跨层丝印误报消失。
- 其余 59 WARN + 21 INFO 未逐条定性，不宣称全真；`.eprj2/.eprj3`、CBB、多板/分歧库、
  新真机、Rust 未覆盖。真实归档只留本地临时区，未入库、未公开、未部署。
- 证据：`.tmp_706/diff-706.txt`、`probe-706.txt`、`probe2-706.txt`、
  `.tmp_lzgj_readonly/checkup-706-after/`、`.tmp_lzgj_readonly/checkup-706-main-after/`。
