# P4：701–706 串行集成与统一验收

## ① 前因后果

用户于 2026-12-12 明确 P4：701 手册硬流程、702–705 外部反馈修复、706 近零占位孔、706 视图
措辞补丁逐项核对、按文件域串行集成；集成前列完整调用面和兼容矩阵，最后统一一轮全量
Python、connector、DSH、Rust 四线。不是把多批源码混成一次修改。

只读盘点（`evidence/lceda-cli-p3p4/integration-inventory.md`）证明：701–706 近零孔的生产与
测试主体已经在当前 HEAD，唯一未落地的是 706 视图措辞候选。不得因历史 TASKMAP 写“工作树”
就重做 701–706，也不得拿候选整文件覆盖已经前进的 cli.py/checkup.py。

## ② 当前树状态与基线

- HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交；基线位于
  `.tmp_lceda_review_render/p3p4/`。P1/P2/P3 和绘制线 hunk 均须保留。
- 701 历史聚焦 Python 310、DSH 279/1；702–705 联合 645/1；706 近零孔 380/1；
  706 视图隔离候选 17 条新用例、邻域 165/1 deselected。以上只是历史参照，本批必须重跑。
- 706 视图补丁 old-side 11/11 与当前主树匹配，但未实际落地；候选测试
  `tests/test_review_view_scope.py` 尚不在主树，`independentPcbChecks` 在 src 零命中。
- 每一步开工记录涉及文件 SHA-256；实现前 cp 备份到 `.tmp_lceda_review_render/p4/backup/`。
  禁止 git restore/checkout/apply，禁止整文件覆盖混合 cli.py。

## ③ 文件域与禁触清单

1. 701/702–705/706 近零孔：原则上生产与既有测试**零改动**，只运行原任务书聚焦链并写
   `.tmp_lceda_review_render/p4/`、`evidence/lceda-cli-p3p4/`。若出现本批新红，先停并归因；
   其他线红项不得顺手修。
2. 706 视图唯一允许的生产落地域：当前 `src/boardwise/cli.py` 的报告/覆盖措辞 hunk、
   `src/boardwise/engines/checkup.py` 的对应渲染 hunk，以及从隔离候选新增
   `tests/test_review_view_scope.py`。只允许按补丁 hunk 编辑，保留现有 P1/P2/P3 与他人代码。
3. 集成收尾可更新本任务书、`tasks/review-line.md`、`tasks/TASKMAP.md`、`docs/handoff.md`、
   `PROGRESS.md` 与相关验收摘要；文档钉若需改，必须先证明声明变化且不得削弱旧断言。

禁触：draw、其它规则/parser/model、bridge/connector 生产、Rust 迁移、fixtures、依赖/lockfile、
profile、发布件、旧 worktree。全量运行可以产生测试临时件，但不能清理他人未跟踪文件。

## ④ 串行合同、完整调用面与兼容矩阵

### 串行顺序与消费者

1. **701**：hunt CLI/报告工单与 DSH 最终 finalize 硬闸两个消费者。`attempts` 只记真实尝试，
   不写 facts、不清 needs、不动 verdict；offline 只豁免网络搜索。跑 701/520/521/522/555/558、
   owner/layer/doc/hygiene 及 DSH datasheet-flow/parts-hunt/finalize/delivery/register 聚焦。
2. **702–705**：parser 的 `Convert to PCB` 声明→footprint 候选/summary；anti-pad void 分类→
   breaks/clearances；install-skill→工作区 `.agents`/doctor；diffpair 来源→severity/报告计数。
   跑各新测试及 PCB/highspeed/footprint/install-skill/126a/200 系/CLI 合同/文档/卫生邻域。
   declared 仍 WARN，未知声明不豁免，第三 pour/普通 void 不豁免，默认 all 不写工作区。
3. **706 近零孔**：`pad_copper_overlap` 与 `component_distance` 两个消费者。只吞 ROUND
   0.03937±1e-6 mil；真实 ROUND/SLOT/微孔与 NPTH 行为不变。跑 706 与原影响面，复核真实
   归档既有差分证据，不重新连接或编辑样本工程。
4. **706 视图**：checkup 首报与已有 JSON triage/need-datasheet 重判两个消费者。先把候选新测试
   放到主树并运行，记录当前生产上的预期红；再按 hunk 集成 cli/checkup，运行同一 17 条及
   072/038R2/185/073/039C/126D/owner/layer 邻域。两项独立变异分别禁用混合视图分支、放过
   无有效 PCB 输入，必须先红后 cp+SHA 恢复。回放 706 本地副本，保持 80 findings、PCB/DRC 节、
   分诊、incomplete/3 不变，只改三处绝对化覆盖措辞。
5. **统一集成点**：以上串行完成后才运行唯一一轮全量 Python，再 connector、DSH、Rust。
   本批新红修完后只允许完整复跑一次；第三轮必须先向岳说明。其他线红项按 owner 披露，不陪跑。

### 兼容矩阵

| 维度 | 本批必须证明/保持 | 未覆盖或禁止外推 |
|---|---|---|
| V3 / V4 | V3 停止支持；现有 V4 历史证据不被改写 | 本批无新 V4 真机；不写新宿主兼容 |
| `.epro2/.eprj2/.eprj3` | 各原任务书实际覆盖逐条保留 | 706 近零孔的 eprj2/eprj3 仍未覆盖 |
| 在线 / 离线 | P4 以离线/已有报告/真实归档副本为主 | 不用 P3b bridge 代替各批真实输入差分 |
| 单 / 多板 | 选择/隔离守卫不变 | 多板、CBB 未覆盖项继续披露；重复 PCB 不双审，分歧库不串板 |
| 普通器件 / CBB | 普通贴片、真实孔、footprint 声明按原合同 | 不把 CBB 未覆盖写成兼容完成 |
| CLI / DSH | 701 hunt+finalize、704 install-skill、其余报告消费者分别验证 | 不用 CLI 绿代替 DSH 闸或反之 |
| 官方 / bridge | 主通道/显式兼容回退边界不变 | 不静默切换，不替换离线模型或 verdict |
| findings / verdict / 退出码 | 除各任务书已证明的 finding 分类与覆盖措辞外全部冻结 | 706 视图不得改 80 findings/incomplete/3；不为绿改判 |
| Rust | 最终工具链检查；无新迁移/算法混合 | 不声称 706/Rust 几何迁移或差分已覆盖 |
| 发布 | 只做集成与测试证据 | 未提交、未推送、未部署、未发布、未签发布 receipt |

### 全量命令纪律

全量 Python 使用唯一一轮：`-n 6 --dist loadfile --basetemp=.tmp_pt_p3p4_full`，并附
`--durations=50 --durations-min=1.0 --junitxml=.tmp_perf_pytest/junit-p3p4.xml`（先建父目录）。
不得 `-n auto`、不得改 dist、不得为了计时补跑。随后依次：
`connector: npm test && npm run typecheck`；`dsh-plugin: npm run typecheck && npm test && npm run build`；
`rust: cargo fmt --check && cargo clippy -- -D warnings && cargo test`。所有长命令带超时并收净进程。

## ⑤ 纪律与红线

零 Git 写/推送、零删除、零发布、零真机写入、零插件变更。全量只在本任务书明确授权的集成点
运行一次；其它阶段只跑点名聚焦。不得改旧断言/skip/xfail/调阈值凑绿，不得掩盖其他线红项。
每个实现批保持单一缺口；shared/parser 与 706 视图不混入规则或算法修改。原始工程与私有样本
只留本地，不 harvest、不入 fixtures。发现新生产缺陷先停并交拒因，不在全量中边跑边修。

## ⑥ 预算与交卷格式

每个串行项最多 40 步或 30 分钟，主代理负责关键 diff、独立变异与全量验收；最多两个互不重叠
文件域并行，但 shared/全量/真机永远串行。交卷逐项附实际命令→汇总行、当前 SHA、变异先红/
恢复、两个消费者与兼容矩阵；全量附 Python/connector/DSH/Rust 原始汇总和其他线红项归属。
证据在 `evidence/lceda-cli-p3p4/`，临时在 `.tmp_lceda_review_render/p4/`。未跑、未验、未覆盖
必须逐项写明；没有四线实际汇总不得写“集成验收完成”。

### 2026-12-13 实际集成结果

P3a/P3b、701–706 的文件域工作已完成。统一四线实际读数：Python
**211 failed / 15986 passed / 21 skipped / 1 xfailed**，connector **983 passed**，
DSH **360 passed / 8 failed / 1 skipped**（typecheck/build 通过），Rust
**392 passed / 4 ignored**。207 个 Python 红来自旧 Rust 0.6.5 二进制与包 0.6.6，另 4 个
为绘制引擎/工具面/POSIX；DSH 8 红归绘制 workflow 注册/gate。**本批无新红，但未全绿、
发布未通过**，不替其他线修红或陪跑。完整分类与命令见 `evidence/lceda-cli-p3p4/INTEGRATION.md`。
