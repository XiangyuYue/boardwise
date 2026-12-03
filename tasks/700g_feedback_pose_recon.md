# 700G：feedback 阅读链与 U4 合法姿态侦察

> 状态：在途；只读生产，不直接转实现。先证明 mainPaths 合同与可行姿态，再决定下一批。

## ① 前因后果

700E 单群五岛机器通过但视觉判废；700F 的 series 消费者虽让 R7/R8 同列竖放，却因 FB_SENSE 还接 U4.REF 被 V4 正确拒绝，且 U4 占在中点路径上，FB_SENSE 仍有174单位绕行。证据 `evidence/700f/MAIN-REVIEW.md` 与 `.tmp_700f/main-review/feedback.png`。本批先把输入改为 `mainPaths`（允许第三脚取样），再对 U4 的合法 SymbolProfile 位姿做有限探针，回答是否存在不绕行的解；不得放宽 V4、改网表、改分岛或调全局权重。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `islandlayout.py` 为 700B+700D+700F，SHA-256 `0e01b5cfd3e98f13c6f5c1a81b705326acada45a32339f5c2ad1a94ede121f2e`；`islandcompile.py` 为 `06c1599a33b918063cc3cc7b04aa46df379874cc1e1331963c9066d19172cd03`。
- 700F 主代理聚焦 **131 passed**、M1=2/10、M2=5/7、恢复12 passed。
- 700E P5 五岛 spec 与冻结 profiles 只读，hash 见 `evidence/700e/SHA256SUMS.txt`。

## ③ 文件域与禁触清单

只读 700E/F 规格与生产 islandlayout/islandcompile/drawcompiler/readability/SymbolProfile。侦察代理只能新增 `.tmp_700g/**`、`evidence/700g/**`。不得改任何 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks/700A–F 证据/P5 输入。禁止 git、删除、daemon、真机、全量测试、seriesBranches 合同改动、全局权重/页框/分岛改动。

## ④ 交付物与验收

1. 新建 `evidence/700g/p5.single-group.functional.main-paths.json`：以 700E 五岛 spec 为基，**不加 seriesBranches**，加入 `mainPaths: [{id:"feedback_divider",chain:["net:VOUT","part:R7","net:FB_SENSE","part:R8","net:SEC_GND"]}]`。记录语义理由：FB_SENSE 同时服务 U4.REF，不能写成 private-middle series。
2. 用当前生产跑正式 page_box 整图，证明 mainPaths 本身不触发 V4；保存候选/拒因与 geometry（若仍是旧 R8 横放，作为基线）。
3. 仅在探针进程内枚举 U4 profile 已声明的合法 rotation×mirror（不得伪造新姿态、不得改 P5 profile 文件），配合 R7/R8 的现有 series 座位逻辑评估局部 feedback：逐姿态记录 R7/R8/U4位置姿态、FB_SENSE画长、crossings、bends、hard/gate、名字碰撞和 refusal。若需 mainPaths→内部串联座位的临时适配，只能放 `.tmp_700g`，不是生产合同。
4. 对最优至少2个姿态保存 plan/SVG，说明是否真正消除绕行而不是把碰撞搬到别处。没有合法解就停止，不能推荐调参。
5. 给下一批唯一选择：A 编译器在 functional/mainPaths 显式 opt-in 下做有限姿态搜索；B 需要显式 anchor-pose/局部布局合同；C 无解/停止。写清默认路径零变化、先红断言和负控，不能同时实施。
6. 保存命令、结构化结果、日志、hash；不转 agent-adjusted，不宣称整页/视觉通过。

## ⑤ 纪律与红线

语义归属优先，不为算法改分岛；复用现有 service/route/gate，机器与视觉不互替。不得改宽断言、skip/xfail、隐藏文字或改网表。单进程带 timeout；不真机、不 git、不删除、不派下级、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

最多 40 步或 30 分钟，交回≤2000字：mainPaths整图基线、姿态表、最优姿态真实几何/gate、推荐唯一后续批及先红方式、产物路径/hash。没有真实几何证据不得转实现。
