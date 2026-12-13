# P3b：检查点闸后的真实 bridge 兼容回退

## ① 前因后果

P2 的真实官方 CLI/DSH render 已完成，但既有交接仍记录 `boardwise_review_evidence` 被检查点闸
阻塞，真实 bridge 回退未验。用户于 2026-12-12 明确 P3b：先复现当前检查点闸阻塞，再验证
检查点后的兼容回退；不得从官方通道静默切换到 bridge，也不能用 bridge 替代离线模型或 verdict。
本批独立于 P3a，不修改传输、规则、701–706 或绘制代码。

541R3/R4 的机器闸只管理 `boardwise_checkup` 与 `boardwise_review_evidence`：已有完成深挖而
没有当前 initial/partial Session receipt 时，下一项深挖必须在执行前拒绝；手写 finalize.json、
无 stage finalize、别目录或旧 receipt 均不算。放行只证明检查点交付，不是板级通过。

## ② 当前树与真机身份

- HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交；P1/P2 和他人 hunk 不改。
- 官方 CLI 仍是主通道，bridge 只由本批显式调用，不由失败自动触发。
- 真机唯一允许目标是官方标题逐字 `test V4`、bridge 焦点工程名逐字 `test v4` 的同一项目，
  projectUuid=`1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`。
  执行前必须 `boardwise bridge status` 与只读 `doc.list`，核对 focused 工程名、projectUuid、
  活动页和 connector；缺目标、多个同义窗口或身份不符立即停止。不得打开其他工程，不保存、
  不写设计。
- 新报告目录只取 `.tmp_lceda_review_render/p3b/review/`。既有报告 `source.file=null`，没有可
  复用的同一离线路径；首轮 checkup 因而显式使用上述 live `project="test v4"`，与 P2 的项目
  UUID 相同。不得虚构导出路径或改投其他工程，原报告目录禁写。

## ③ 文件域与禁触清单

只允许写：`.tmp_lceda_review_render/p3b/`、`evidence/lceda-cli-bridge-fallback/`、本任务书，
以及主代理收尾时的验收/交接文档。禁止修改生产源码、测试、fixtures、插件 profile、依赖、
lockfile、701–706、draw、其他报告和原始工程。若发现生产缺陷，停止并交拒因，不在真机批顺手修。

## ④ 操作合同、两个消费者与验收

1. **受控复现阻塞**：在全新 out 用上述 live `project="test v4"` 完成一次真实 DSH
   `boardwise_checkup`，使该批有一次完成深挖。随后在同一 Session 调
   `boardwise_review_evidence`；必须在任何后续 doc.open 之前被检查点闸拒绝，reason 点名同 out
   需要 stage=initial|partial。被拒调用不能算完成深挖，不能产生新的 bridge capture 或设计变化。
2. **真实检查点**：对同一 out 调真实 DSH `boardwise_review_finalize(stage="initial")`。
   必须 exit 0、完整回读 finalize.json、在本 Session 记录 receipt；stage 只是调度元数据。
   strict-partial 若拒绝，先保留原始 issue。唯一可继续路径是按 SOP 补全真实人工摘要：
   未做电气定性的行明确写 needs-manual 和工程师复核，不虚构根因/建议，不改 JSON、findings、
   分诊或 verdict；无法诚实完成则停止。不得为过闸删披露或把未审项写成已审。
3. **显式 bridge 回退**：检查点成立后，再调 `boardwise_review_evidence(project="test V4",
   out=同一目录)`。这是用户授权的独立兼容通道，不声称 official CLI 失败，也不自动 fallback。
   首次实际采集默认收集 doc.list 的全部页/板；若为避免意外而先用显式子集探路，该次 exit 1 /
   missing 只能算子集证据，不能冒充完整采集。
4. **身份与焦点**：collector 必须 identity verified、capture 可读，focusRestore 报告恢复原
   active.uuid 且回读一致；`executor=bridge-client`。零保存、零设计写；任何焦点无法恢复即失败，
   不继续其它页。结束后另用 doc.list/document.current 独立复核。
5. **两个实际消费者**：DSH stage gate 的放行/拒绝与 Python liveevidence 的逐步采集分别验收；
   CLI/DSH  JSON 只由生产代码判断，模型不自行改写 verdict。bridge 的 liveSchematic/livePcb/
   schematicImage/pcbImage 状态逐项披露；officialCli、离线模型、findings、分诊、结论不得被
   bridge 覆盖。对合并前后 JSON 做白名单差分，不能把整份报告重写当兼容。
6. **退出码口径**：collector exit 0 只表示采集、身份、焦点恢复和合并完成，不是板子 clean；
   exit 1 可表示直接证据缺失或显式子集，exit 3 是什么都不能陈述。最终仍读 report.conclusion。

### 兼容矩阵

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| DSH 检查点 | 真 Session 的 deny → initial receipt → 放行 | 手写 receipt/CLI 文件不算 Session 解锁 |
| 官方 CLI / bridge | 官方主通道不变；显式独立 bridge 采集 | 无静默切换、无 bridge 替代官方/离线判断 |
| V4 在线 | 仅 test V4 当前已核对窗口与 doc.list 文档 | V3 停止支持；其他工程/窗口不覆盖 |
| 容器 / 单多板 | checkup 只消费已证明的同一导出；bridge 按 doc.list | 不扩大 `.epro2/.eprj2/.eprj3`、多板/CBB 兼容 |
| 焦点 / 设计写 | 只读动作、必要 doc.open、finally 恢复原页并回读 | 不保存、不修改、不创建/删除页或器件 |
| 图像 / 网表 / PCB | 以实际通道回执为准，失败/不适用分开 | 不把 archive、viewport、空文本写成 live/完整/通过 |
| verdict / 重复 PCB / 分歧库 | 不改现有守卫与结论 | 不双审、不串板、不重算或洗白 verdict |

## ⑤ 纪律与红线

零 Git 写、零删除、零发布、零全量、零联网、零插件变更、零生产修复。真机与 shared/全量串行；
不自动 open/stop/close/abort/mode switch，不跑任意 JS。只有 liveevidence 生产链自身必要的
doc.open 与只读动作可按本批执行，且必须恢复焦点。原始工程、网表和图片只留本地脱敏证据，
不入公开 fixtures。遇 R1/R3 不符、缺输入、闸未拒、receipt 不成立或焦点漂移立即停止。

## ⑥ 预算与交卷格式

主代理执行，真机阶段最多 20 步或 30 分钟，不派额外 agent。交回实际工具调用顺序与退出码、
拒绝原文、Session receipt/callId/seq、project/page/焦点恢复、capture 与 artifact 哈希、报告
白名单差分、最终 verdict 和全部未覆盖项。证据放 `evidence/lceda-cli-bridge-fallback/`。
没有真实 DSH 拒绝/解锁/bridge 任一环节，就只能写该环节未验；不得用 Vitest 或 CLI 代替。

### 2026-12-13 真实 DSH 结果

真实链已完成：checkup exit 1 形成一次深挖 → review_evidence 被 stage gate 拒绝 →
review-summary 诚实补全后 initial finalize 成功（Session `seq=1461`）→ 同目录显式
review_evidence exit 0。capture 221,307 B、SHA 前缀 `29e50db2646c9dbd`，9 页+3 PCB、
13 artifacts 全匹配，identity verified、焦点恢复 P16。合并前后顶层只有 evidence 改变，
findings/model/DRC/officialCli/verdict 不变；仍 incomplete/99 ERROR，datasheets unavailable。
两次摘要拒绝（266→2 issue）与 needs-manual 填写过程均保留在
`evidence/lceda-cli-bridge-fallback/REAL-DSH.md`。initial 不冒充最终交付，未签最终 receipt。
