# 700AL 主代理验收 — 多器件共享 T 受守卫拖动

## 结论

本批已在**离线 + fake bridge**范围打通 v1 多器件 `wirePaths` 和既有 T 唯一迁移：
work-order → `edit plan --move` → ChangePlan + after-proof → fake `edit apply`。
没有 ChangePlan schema、新执行器、真机或 native 验收；不得外推到任意 T、多人旋转或自动干线。

实现代理在预算耗尽时未做 after.svg，并留下三条旧合同红项。主代理没有直接验收其扩展场景，
而是完成最小两器件场景、旧测试新合同、文字/NC 保留、预览和独立变异。

## 原始拒因与关键 diff

改前实测：

- `wirePaths is only read with a v2 toRotation … a translation order has no rotated pin to start from`
- `受影响线上已有 junction，第一版不猜 T 的迁移`

亲看 `.tmp_700al/moveblock.diff` 与 `agentadjusted.diff`：

- 两个入口不再要求 toRotation；v1 起点仍由 `moved(pin_point)` 推导，全部形状/锚/依赖检查保留。
- before junction 不按 delta 迁移。受影响 before T 必须同非空 net、同参与 wire IDs 唯一匹配
  after 的 branch-start/严格内部顶点 T；跨未受影响线、无候选、歧义、参与集变化均拒绝。
- after.junctions 原序保留未受影响 T，以新 T 替换受影响旧 T，再追加不存在的派生 T。

三条旧红改为新合同：v1 正例、无 after T 仍拒绝、v1 斜线仍拒绝；没有删宽或 skip。

## 精确最小场景

- 移动：R1、R2，v1 delta=(200,0)，modify 恰两次。
- 内部线：R1.2↔R2.1（MID）随组平移。
- 两个受影响跨岛标签：SX_LABEL、SX2_LABEL，均 keep、零写。
- 电源旗：VINFLAG，合法两点直 stub，delete + place_power。
- 共享 T：t1/b1，before `(SIG_X,190,480)`，after 由显式 trunk/branch 在 `(250,500)` 唯一重证；
  after.junctions 只有这一项，无旧 T/重复。
- 固定 R3 携带 NC R3.2，R9 为固定跨岛锚；SIG_X 含 R1.1/R3.1/R9.1/R9.2，非两 pin 空壳网。
- 九行 reference/value/NC 文字全部保留：R1/R2 随组，R3/R9 固定。
- fake apply：四根 wireOps 重画，place_power 先于 place_wire，回读 identity 空差异，save 恰一次。
- after-live R3.2 误接 SIG_X 时 apply 非零，save=0；无 after T 或跨未受影响线仍在写前拒绝。

证据：`plan.json`、`plan.after.json`、`after.svg`、`after.png`。

## 预览主审

主代理用现有 svgpreview 生成 after.svg，再以本机 Edge headless 栅格化为 after.png 并亲眼检查：
R1/R2 位号和值可见，R3/R9 固定，NC 文字在；两个边界 SIG_X 名称、内部线、VIN 旗和新 T 可见，
未见旧 T 或文字丢失。它是合成诊断预览，**不是宿主 native render，也不宣称最终视觉通过**。

## 独立变异

备份 `.tmp_700al/backups/*.main-mutation`：

| 变异 | 指定红 | 恢复 |
|---|---|---|
| after.junctions 保留旧 T 并追加新 T | 复合 proof 红：实际为 `(190,480)` 与 `(250,500)` 两枚 | moveblock SHA=`B248164CD2A194D6F371EC4FE4193BDCC41E8977F6882EC231F24B9CED9AF70B` |
| wirePaths 恢复 v2-only | v1 translation 测试红 | agentadjusted SHA=`BE55381294C6C81BB7A448C9A10B92ED3862B41C5D6BDF6AD8EC4EB59F3F3F74` |

恢复后对照 **2 passed in 0.70s**。实现代理另做 blanket-refusal 与旧 T 残留变异。

## 测试

完整 moveblock 邻域：

```powershell
.venv/Scripts/python.exe -m pytest tests/test_700al_group_shared_t.py tests/test_037_moveblock.py tests/test_700af_shared_wire_junctions.py tests/test_700s2_move_after.py tests/test_700t_after_proof.py tests/test_700t_attachment_apply.py tests/test_700z_agent_wire_paths.py tests/test_700s_attachment_move_plan.py tests/test_700r_attachment_move_contract.py tests/test_700t_netflag_replacement.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_700al_main_predoc
```

汇总：**290 passed in 8.45s**。

最终扩展集再加入 v2 repose、move-to、V4 wire-attr、work-order、doc-claims、DSH 漂移和
owner/layer 后为 **615 passed in 46.15s**。中间一次为 `613 passed / 2 failed`，两条均是
700AF/700AL 文档字面钉；按真实 fake-vs-live 边界修正后全绿，没有生产回归红项。

精确最小场景在补文字前后均 `6 passed`；第一次夹具修正暴露多余 `SY_LABEL` 映射，
按守卫“多映射不猜”删除多余映射后通过，未放宽生产检查。

## 最终哈希

- moveblock.py：`B248164CD2A194D6F371EC4FE4193BDCC41E8977F6882EC231F24B9CED9AF70B`
- agentadjusted.py：`BE55381294C6C81BB7A448C9A10B92ED3862B41C5D6BDF6AD8EC4EB59F3F3F74`
- test_700al_group_shared_t.py：`0639E57963341ABC0F76052A1392304594DA60C8AC1E2A490CEB1A9CE5A63AD8`
- after.svg：`D2A9DD3273231A6613DEA068FA36449A6E9FBDB32CDC0CDEA1D173A07A5B9BB2`
- after.png：`591B96F201DA0C8D8FE13878A3600EC6DFA6A96EFF7E74E55984C467ABE12E4D`

## 边界

只证明上述显式复合形状的离线/fake 能力。真机、daemon、live apply、native、P5、任意 junction、
自动共享干线、多人旋转和最终视觉均未覆盖。零 git 写、零删除、零真机、零后台任务。
