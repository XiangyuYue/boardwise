# 700AL — 多器件与共享 T 的受守卫拖动

状态：完成（离线 + fake apply + 诊断预览主审）；只扩现有 moveblock / work-order 链，不碰真机。

## 1. 前因与完成条件

037 已有多器件平移、内部线和边界线；700R–700T 已有附件、after-proof 与执行；
700AF 已有显式 `wirePaths` 共享干线。但公共工作单只允许 v2 旋转使用 wirePaths，
`layout_after_move` 又对受影响线上的任何既有 junction 一律拒绝，导致多器件共享 T
不能走通同一条链。

本批目标：v1 多器件平移可声明 wirePaths；before T 仅在 after wireOps 能以同网、
同参与导线关系唯一重证时迁移；随后完成 after-proof → fake edit apply，逐脚身份含 NC
一致，失败不保存。不得新增 ChangePlan schema、第二套执行器或新命令。

## 2. 基线与文件域

- HEAD `4fc3eeb2cb28a5b5474e197d5645c2ffa2106da6`，main 混合未提交树。
- 基线：**193 passed in 6.80s**。
- 批前 SHA-256：moveblock `6217BA657B417623FBE07CAD476706AA668CE88943A6A9FA67599AB8A57DAB73`；
  agentadjusted `8DB39FD33D2E6EF8F05333135357119360508B14FD876F9C8227C60F1B492CB1`。
- 备份 `.tmp_700al/backups/`；只许 Copy-Item + SHA-256 恢复。
- 生产文件域：`engines/moveblock.py`、`engines/agentadjusted.py`；新测试
  `tests/test_700al_group_shared_t.py`；证据 `evidence/700al/`。

## 3. 合同

### v1 wirePaths

无 toRotation 的多器件同一 delta 平移也可使用既有 wirePaths；仍要求附件决定 + afterInput、
正交有限无重复点、只用于 boundary wire、不得与 wireRoutes 重述。无 wirePaths 的旧路径不变。

### before T 迁移

- 收集受影响 before segments 的 junction 与参与 IDs；跨未受影响线的 T 拒绝。
- after T 仍只由受影响 wireOps 的同网 branch-start/interior-vertex 关系派生。
- 每个 before T 必须唯一匹配同非空 net、同参与 wire IDs 的 after T；缺失、歧义、异网、
  参与集变化、mid-run 都拒绝，不按 delta 猜坐标。
- 未受影响 T 原序保留；匹配的新 T 替换旧 T；700AF 新 T 去重追加，无旧 T 残留或重复。

## 4. 最小复合场景与验收

两个移动器件 R1/R2、一根内部线、两个跨岛 keep 标签、一个 move-with-group 电源旗、
一个 before 已有 junction 的共享 T、一个 CircuitSpec NC 脚。

必须跑真实公共链：work-order → `edit plan --move --work-order` → ChangePlan + after-proof
→ fake `edit apply`，并断言：

1. 两器件和内部线同 delta，trunk/branch 使用声明路径；
2. keep 标签零写，旗标 delete+place_power，保存恰一次；
3. after 逐脚 identity 空差异，共享 T 三脚同网，NC 仍 NC，无未声明 T/共线重叠；
4. after.junctions 只有预期新 T，无旧 T/重复；
5. after live 任一支路掉线或 NC 误接时 apply 非零且不保存；
6. 篡改 proof、异网/歧义/参与集变化均在写前拒绝；
7. 旧 v1 无 wirePaths 与 v2 共享干线测试不变。

通过审查的 after LayoutPlan 另生成 `evidence/700al/after.svg` 和 JSON；机器 after-proof
不冒充视觉通过，主代理另审。

## 5. 测试与变异

新测试 + `test_037_moveblock.py`、`test_700af_shared_wire_junctions.py`、
`test_700s2_move_after.py`、`test_700t_after_proof.py`、`test_700t_attachment_apply.py`、
`test_700z_agent_wire_paths.py`、`test_700s_attachment_move_plan.py`、
`test_700r_attachment_move_contract.py`、`test_700t_netflag_replacement.py`，
`-q -n 6 --dist loadfile` + 独立 basetemp；不跑全量。

至少两项变异先红并恢复：恢复 before junction 一律拒绝、旧 T 与新 T 同时残留、
v1 wirePaths 仍要求 rotation、NC 误接仍保存等。

## 6. 边界

只证明指定复合形状的离线/fake 能力，不推广到任意 junction、旋转多器件、镜像、
自动共享干线规划或真机。零 git 写、零直删、零真机、零 DSH 扩展、零改 fixtures。
需要新 schema/executor 时停止交接。

## 7. 交付读数

- 精确最小场景为 R1/R2 两台移动器件、两个受影响 keep 标签；R3 固定携带 NC，R9 为固定锚。
- 完整 moveblock 邻域：**290 passed in 8.45s**；最终扩展合同集 **615 passed in 46.15s**；
  精确复合用例 6 条全绿。
- fake apply：modify×2、place_wire×4、place_power×1、save×1；NC 误接时 save=0。
- 九行 reference/value/NC 文字均保留，after.junctions 仅 `(SIG_X,250,500)`。
- 主代理两项独立变异均先红，恢复后 SHA-256 一致，对照 `2 passed`。
- after.svg / after.png 已生成并由主代理亲眼检查；只算诊断预览，不算 native/最终视觉通过。
- 主审与证据：`evidence/700al/MAIN-REVIEW.md`。
