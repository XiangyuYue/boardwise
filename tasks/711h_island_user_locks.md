# 711H — island_page 消费 module-scope `userLocks`

## ① 前因后果

711E 实测 `userLocks` 在 island_page 完全无效，C13 无法从 398 回到 400。
`layout_island` 在 `place_service_tree` 后、`_tips` 前才首次使用 origins/poses
计算 extents/body_boxes/LayoutPart/tips/part_rows，因此这里可以在不另造锁语义的
前提下应用 module-scope 锁。D3/C13 的任何 5 倍数平移都仍在网格外，moveblock
已无法修复，只能在生成时锁定。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `islandlayout.py`（含 711C 近零守卫）SHA：
  `9404B7FA9562B6FF19293E3CE5F1233F0B8BA1F19DA3D6F834E58F05484C3033`，
  已备份至 `.tmp_711h/backup/`。
- 711D 已证无合法 moveblock 组合覆盖 `(560,425)` 的全部参与者。

## ③ 文件域与禁触清单

允许：`src/boardwise/engines/islandlayout.py`、新建
`tests/test_711h_island_user_locks.py`、本任务书、`evidence/711h/`、`.tmp_711h/`；
主代理验收后登记 TASKMAP。

禁止：pagecompiler/drawcompiler/placement/moveblock/agentadjusted/LayoutPlan 文件、
fixtures、test_doc_claims、owner、其他线测试和文档、真机/daemon。不得新增
第二套锁模型、移动器或坐标后处理器。

## ④ 交付物与验收

- `layout_island` 接受可选 `user_locks`（默认空），`island_blocks/island_page` 把
  `presentation.user_locks` 传入。仅在 `place_service_tree` 后、`_tips` 前应用：
  `origins[part]=(x,y)`，`poses[part].rotation=lock.rotation`，保留 mirror。
- 仅支持 `scope=module`。`scope=page` 与锁件不属于该岛均具名拒绝，不静默忽略。
  锁可不存在于模块但不得属于另一岛；重复/非法姿态按现有校验。
- 锁后的 extents/body_boxes/LayoutPart/tips/part_rows/segments/junctions/文本必须
  全部基于锁点。hash 随 spec 正常变化，未声明时旧行为不变。
- 新测试用合成 spec 验证 C13 从 398→400、脚位/文本同步、锁件不存在/page scope/
  跨岛拒绝、未声明不变及近零守卫不回退。
- 聚焦 711C/530c/island/owner/layer 邻域与 618/631b 引擎证据，basetemp
  `.tmp_pt_711h`，不跑全量。至少两项变异先红：忽略锁；在 tips 后仍用未锁 origin。
  恢复 cp+SHA。主代理重跑 C13=400 的 T1+C13 after。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| module userLocks | 锁 origins/poses 后生成全部几何 | 不支持 page scope/跨岛锁 |
| 旧文档无锁 | 行为/JSON/hash 不变 | 不把旧候选改写成新锁候选 |
| 旋转/mirror | 锁 rotation 生效，mirror 保留原摆位 | 不推断镜像锁或自由姿态 |
| after T 迁移 | T1+C13 同组移动覆盖参与者再评 | 不承诺整页/原生视觉/写回 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得隐藏锁、修改 before 坐标
代替编译、复制锁模型、调宽断言、skip/xfail 或格式化他人 hunk。长命令带超时，
交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_711h/` 或 `evidence/711h/`。主代理负责
关键 diff、独立测试/变异和 C13 网格锁后的 after/视觉。

## 主审结果

module-scope 锁支持通过：12 新测试、227 邻域，变异 A 8 failed/4 passed、变异 B
2 failed/6 passed/4 errors，cp+SHA 恢复。C13 页点为 400，LED_K 无零段。
反激 after 仍有其它支路拒因，未做视觉，未提交/未发布。
