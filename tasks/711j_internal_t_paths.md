# 711J — 既有 T 的内部线声明路径迁移

## ① 前因后果

711H 已让 C13=400，但 after 仍拒绝 `(560,425)` 的迁移。seg8 同时含 T1.6 与
C13.2，是内部线，现有 `wirePaths` 直接拒绝；它必须包含平移后的新 T
`(560,430)` 才能与 seg9 一起重证同网同参与关系。现有 move-after 支持 T 迁移，
但内部声明路径没有合法入口。只允许为既有 T 的内部线补这个窄入口。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `moveblock.py` SHA：`B248164CD2A194D6F371EC4FE4193BDCC41E8977F6882EC231F24B9CED9AF70B`，
  已备份至 `.tmp_711j/backup/`。
- `rejected.layout.json` 的 SEC_GND junction 在 `(560,425)`，seg8 两端均在
  T1+C13 移动组内。

## ③ 文件域与禁触清单

允许：`src/boardwise/engines/moveblock.py`、新建
`tests/test_711j_internal_t_paths.py`、本任务书、`evidence/711j/`、`.tmp_711j/`；
主代理验收后登记 TASKMAP。

禁止：agentadjusted/islandlayout/drawcompiler/pagecompiler/LayoutPlan 文件、
fixtures、test_doc_claims、owner、其他线测试和文档、真机/daemon。不得把内部
wirePaths 全面放开，不得复制迁移器或改变 after 判定。

## ④ 交付物与验收

- 仅对恰好两个组内脚的内部线，若 before 已有 junction，允许用 `wirePaths`
  指定迁移路径。路径必须从 moved(pin_a) 到 moved(pin_b)，正交、有限、无重复点，
  且包含旧 junction 经同一 delta 平移后的位置。缺 T、错端点、错 T、对角仍拒。
- after 的 junction 必须能由现有迁移逻辑以同 net、同参与 wire IDs 唯一重证；
  不是仅改点列让前向检查通过。普通内部线没有 T 时仍拒绝声明。
- 新测试：内部 T 可迁移；缺 T/错端点/错 T/非正交/无 T 的普通内部线仍拒；
  既有边界 wirePaths 行为不变。聚焦 moveblock/700AF/700AL/after 邻域与
  owner/layer，basetemp `.tmp_pt_711j`，不跑全量。
- 至少两项变异先红：内部线仍一律拒绝；忘记检查平移后的 T。恢复 cp+SHA。
  主代理重跑 T1+C13 after。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 内部既有 T | 两端组内脚 + after T 坐标重证 | 不支持无 T 的内部声明 |
| 边界 wirePaths | 700AF/700AL 旧行为不变 | 不改变锚点例外 |
| after T 迁移 | 同 net/参与 IDs 唯一重证 | 不接受只改点列的伪迁移 |
| 多板/CBB/真机 | 未覆盖 | 不连接或写入 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得全面放开内部声明、
复制迁移器、调宽断言、skip/xfail、格式化他人 hunk。长命令带超时，交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_711j/` 或 `evidence/711j/`。主代理负责
关键 diff、独立测试/变异和 T1+C13 after/视觉。

## 主审结果

内部 T 声明迁移通过：12 新测试、149 邻域、owner/layer 47；变异 A 6 failed/6 passed、
变异 B 1 failed/11 passed，cp+SHA 恢复。内部 T 可重证 `(560,430)`，但反激 after
仍有其它支路拒因，未做视觉，未提交/未发布。
