# 700V3 / 700V3A 主代理验收：fake live 旋转与兄弟线安全

## 结论

**fake live 消费者通过；真机、P5、镜像、多器件与发布验收未做。**

单未镜像普通器件的 `toRotation` 工作单可经现有 live plan 生成 moveVersion 2 ChangePlan 与
after-proof，fake apply 经 `editor_pose()` 写回并验证位置、角度、导线和网表。无附件 v2 也必须有
有效 proof。v1 工作单、计划、写参和旧 701A/install-skill hunk 不变。

## 并发与接管

700V3 先出现 9 failed/15 passed；随后另一写者修复新脚尖障碍并调整夹具。700V3A 派单期间，
`moveblock.py` 与 v3 夹具又被外部进程持续修改，run 内 SHA 变化，原读数无效。主代理没有回滚或
覆盖他人改动。用户确认另一会话停止后，主代理以当前文件重新备份并验证外部进程为 0、
复跑前后 SHA 稳定，才继续验收。

夹具最终保留无 MIDLABEL 的合法旋转页；带标签形状没有被冒充成通过。700V2 的 keep 附件正例、
空 decisions 的拒绝以及 after hard 闸仍独立生效。270° 单例在最终夹具/生产版本上已通过。

## 最终生产 SHA-256

- `agentadjusted.py` = `94D854972868773A04A72E7FCBE71945F25FA121E06DB1DE8669C9F0CBFF8BB2`
- `cli.py` = `D1D7A0C2883F487DDF61026E98D1B431050C019467781D9F3D126D392E485246`
- `moveblock.py` = `DA9D5AE163464996393A87F9AB20937373BB12219DD019B619E592B16CF03B59`
- `changeplan.py` = `1BCA969371344E0B1572EF559BCF5CBA1B6734D775CA969901C117AB35515362`
- `test_700v3_repose_live.py` = `EB975036531F6A45DA704E3F4AEAA48EBC66EF2D3E526D1CCD10529B9A0A9DDD`
- `test_700v3a_sibling_routes.py` = `A5971FA273C9C634D1E013377341BEFBCCA61A88C4D770445CB59633C1E8E43E`

## 实际读数

- 700V3 first-red：`21 failed / 2 passed`；实现后兄弟线阶段：`9 failed / 15 passed`。
- 接管冻结：`tests/test_700v3a_sibling_routes.py + test_700v3_repose_live.py`
  **29 passed in 4.90s**，外部 writer=0、全部文件 STABLE。
- 恢复后扩展聚焦：700V3A/V3/V/V2、037、700R/S1/S2/T、053B、agentadjusted、591：
  **489 passed in 13.12s**。未跑全量。

## 主代理独立变异

| 变异 | 结果 | 恢复 |
|---|---|---|
| `occupied` 新脚尖障碍改空表 | **9 failed / 20 passed** | SHA 回 `DA9D5AE1…03B59` |
| v2 最终 `_sibling_route_problems` 守卫改 `if False` | **1 failed / 28 passed** | 同上 |

另有 700V3A 测试直接 spy 第二次 route 的 obstacle field，证明先前 planned path 的顶点与 run
确实传给 router；最终 T/共线负例不依赖 after-proof。共享 pin/附件 endpoint 与 90° 无结点交叉
保持合法。

## 最终文档与兼容复跑

公开合同已同步到 `docs/draw-agent-assets.md`、`docs/draw.md`、`tasks/shared-platform.md` 与
`tests/test_doc_claims.py`。最终同一完整聚焦集（旋转全链、旧附件/平移、701A hunt、540 CLI、
owner/layer、doc-claims）为 **615 passed in 23.87s**，日志 `.tmp_700v3a/final-focused-r5.log`。
中间三轮各有同一 doc-test 的语言/文案断言失败，生产未变；最终改为按文档职责与联合词表断言，
doc-claims 单独全绿后，完整集一次跑绿。没有把这些迭代写成生产缺陷或全量四线。

## 边界

只证明 fake live 合同与离线 after-proof：单件、未镜像、0/90/180/270 file 角、可带平移、附件 keep。
镜像、多器件、CBB/netflag repose、直接脚附件、受影响线 junction、真实 V3/V4、保存、容器、多板、
P5/native/视觉和全量四线均未覆盖。文字与网络标签未被删除；不能用 fake 结果宣称 P5 或发布完成。
