# 03 独立机器读数与声明证伪复核（critic-b）

> 角色：`03-data-falsification-critic`；复核对象：`docs/verification/ref-calib-1226/REPORT.md`（`submitted`）与 `stages/03-review/claims_for_falsification.json`（CL01–CL12）。
> 本复核只读原件与原始回执，独立复算脚本与输出全部写在 `docs/verification/ref-calib-1226/stages/03-review/critic-b/`；零 `src/`/既有 metrics/REPORT 改动，零删除，零 git 写，零 bridge/宿主/GUI/网络调用。
> **总 verdict：`confirmed_with_corrections`**。12 条声明计数：**confirmed 10、partially_confirmed 2（CL11、CL12）、refuted 0**。此外在 `REPORT.md` 正文独立发现 **1 处硬推翻（`topology search` 4/5 实为 3/5）** 和 **1 处主表 5 行数据全漏（§2.1）**，以及若干措辞/回执/字段不一致，详见下文与 `acceptance.json.reportInconsistencies`。
> **`hostGate2OrGate3VerifiedByThisBatch = false`**：本 critic 未碰立创宿主/bridge，本批双方 Gate 2（保存→关闭磁盘重载→Protel2 逐脚）与 Gate 3（宿主原生 PNG）均未做、未证。

## 0. 重要操作警告（给主代理 / Integrator，先看这条）

任务书明确授权 critic-b 在“自己 critic-b 目录下的子文件夹”复跑参考 `gen`（每次 `timeout<30s`、串行单进程）。我们因此把 **14 次新鲜 `gen`** 全部输出到 `stages/03-review/critic-b/gen_repro/`（每次 `subprocess.run(..., timeout=20)`，路径硬断言在 critic-b 内，14/14 `rc=0`）。这导致：
- 当前 `docs/verification/ref-calib-1226/` 目录树下出现 **33 个** `.eprj3/.epcb2/.esch2` 文件，**33/33 全部位于 `stages/03-review/critic-b/gen_repro/` 内**，原始批产物目录（`critic-b` 之外）容器数为 **0**。
- `git check-ignore -v` 对这些容器和 `REPORT.md` 均返回空（**未被 gitignore**），且 `git status --porcelain` 显示整个 `docs/verification/ref-calib-1226/` 是未跟踪目录（`??`）。
- 因红线“禁删除任何文件”与任务书“零删除”，我们**未删除**这些复算产物。**Integrator 后续提交本批时严禁 `git add -A` 或直接 `git add docs/verification/ref-calib-1226/`，必须点名具体文件（或显式排除 `stages/03-review/critic-b/gen_repro/` 及 `.esch2/.epcb2/.eprj3`），否则会把 33 个工程容器提交进 git，违反 R4。**

## 1. 复算方法、独立性与命令

- Python 解释器统一用 `E:\boardwise\.venv\Scripts\python.exe -B -X utf8 <脚本路径>`，单进程串行执行；脚本均在 `docs/verification/ref-calib-1226/stages/03-review/critic-b/`：
  - `indep_core.py`：自写的 `.esch2` 记录解析（按 `DOCHEAD` 切分嵌入文档、`SCH_PAGE` 与嵌入 `SYMBOL` 按 `uuid` 关联、`ATTR` 按 `parentId` 归组）、自写 DSU、自写几何关系（端点共点、端点落线段 T 接、共线重叠合并；纯内部 X 交叉不合并）。**不 import `ref_measure`**。
  - 脚尖与朝向验证：独立公式把 `PIN` 的 `(x,y)` 随元件 `rotation` 旋转、`isMirror` 处理后经 `(x, -y)` 转 canvas，实测 LDO U1 等脚尖到 `LINE` 距离 `0.00`，而沿内端偏移 `length` 后的 base 点距 `LINE` 为 `10.00`，证明 `PIN(x,y)` 就是外端脚尖（未凭假设偏移 `length`）。
  - 两套图严格分开：**纯铜图 `dsu_p`** 只并 `LINE` 线段与脚尖/直接贴在脚尖的旗接触点，不借网标或同网不同位置的旗合并；**电气图 `dsu_e`** 在纯铜基础上把可见 `NET` 标签（`valueVisible=True` 且 `x,y` 非空）与同 `Global Net Name` 旗标汇入**同一个** `('netname', net)` 节点。实测全部可见 `NET` 标签锚点到所属线组线段距离最大值 `0.0`、`parentId` 未匹配数 `0`；旗标按锚点/符号脚位两种接法对精确网数结果 0 差异。
  - 诚实披露复核脚本自身修正过程：初版 `indep_core.py` 曾因补丁误删旗网互联行、且把旗网节点与网标节点写成 `flagn`/`labeln` 两个不同命名空间，导致 `pages_erc` 电气图“少并”（如 LDO 1/3）。我们未把自家脚本 bug 当成实现者错误，而是对照 `ref_measure.py` 全部 `dsu.union` 调用点与原始几何定位并修正；修正后 17/17 臂 7 项核心字段（`partitionExactGlobal`、`exactElectricalNetCount`、`expectedNetCount`、`shortedNetPairsCount`、`unmentionedPinCount`、`unmentionedPinsTiedToMentionedNet`、`exactCopperOnlyNetCount`）与 `metrics/` **0 差异**，同时纯铜图仍保持独立（不含旗/标签桥接）。
  - LayoutPlan 检查：仅脚位变换用生产只读 `SymbolProfile` + `posed_pin_offsets`，连接关系由自写子线段图（把 `segments[].points` 拆成相邻点线段对，按几何接触合并，**绝不使用 `seg.net` 字段合并**）完成；S-22 按脚尖入射段方向/长度规则独立重算。
  - `run_ref_checks.py`（CL01/02/03/04/05/07 + NC）、`run_bw_c2_checks.py`（CL06/08/09/10/11 + 新鲜 `gen` 对照）、`extra_cl04.py`（CL04 铜簇逐脚路径）、`followup_checks.py`（LDO 出图框坐标换算/容器扫描/topology notes 等）。完整结果落 `results_ref.json`、`results_bw_c2.json`，环境快照落 `env_checks_raw.json`。
- 只读 git / 进程核验命令（PowerShell，单次 `<20s`，无任何 git 写）：`git rev-parse HEAD`、`git rev-parse --abbrev-ref HEAD`、`git status --porcelain`、`git diff --name-only HEAD`、`git diff --cached --name-only`、`git check-ignore -v <path>`、`Get-Process lceda-pro`、`Get-Process easyedatool -ErrorAction SilentlyContinue`。

## 2. CL01–CL12 逐条复核记录

### CL01 — **confirmed**

自写 .esch2 解析器（不 import ref_measure）按 DOCHEAD 切文档、嵌入 SYMBOL 的 PIN(x,y)+旋转/镜像算脚尖（实测脚尖到 LINE 距离 0.00，内端 base 差 10 单位），LINE 共享端点/端点落线段 T 接/共线重叠建纯铜 DSU，旗标与可见 NET 标签（valueVisible=True，锚点距线全为 0）只进电气 DSU 的同一 netname 节点。5 题 pages_erc 实测精确电气网=3/3、4/4、5/5、6/6、16/16，partitionExactGlobal 全 true，短接 0，未提及脚 0/54/0/0/2 且混入源网 0、未提及互联 0；17/17 臂 7 项核心字段与 metrics/__measure.json 对拍 0 差异。未把参考 check 当外部源网表尺：原始 check.json 的 diffCount=0 只是同工程 sch↔PCB 焊盘自比一致；外部源电路逐脚核对来自我们对 circuit.json 的独立比较（另 mcu erc CHECKFLOATPIN 54 对象=54 未提及脚，flyback CHECKFLOATPIN 2 对象=2 未提及脚）。

### CL02 — **confirmed**

直接读原始字节计算 SHA-256：5 题 runs/<case>/pages_erc 与 pages_nodrc 下均仅 1 个 .esch2（P1.esch2），5/5 逐字节相同，SHA-256 与 determinism_erc_on_off_bytes.json 完全一致（如 ldo=3b98c043…e87ae6、mcu=3a27b1d4…b2e830、flyback=40b70a8a…3346e9）。我们在 critic-b/gen_repro 内新鲜重跑 gen --no-pour 的 ldo/mcu/flyback 基线 P1.esch2 SHA-256 也与上述哈希逐一相等。

### CL03 — **confirmed**

official_format_validate.json results 恰 17 条，对应 reference_run_receipts.json matrix 17 页；17/17 metric ok=true、summary.error=0、warning=1、info=1、byCode={COMPANION_MISSING:1, REF_UNVERIFIABLE:1}。回到原始 .tmp_ref_calib/logs/ps_lc_<tag>.out.json 逐份解析（含 value 包装兼容）：17/17 存在、rawOk/rawSummary 与 metric 全一致、ps_lc_<tag>.err.txt 全 0 字节。两点保留说明已写入 notes：① 17 条记录的 rc 全为 null（PowerShell Start-Process 未取到 ExitCode），故 ok=true/0E1W 内容成立但进程退出码 rc=0 无回执；② 报告已如实声明 1W 导致 SOP 严格 0E/0W 未过，CL03 本身未声称 0W。

### CL04 — **confirmed**

独立几何图在 flyback buildpy_erc 得 exactE=14/16、shortedNetPairsCount=1（SEC_12V/SW）；原始 logs/flyback__buildpy_erc__check.json 实测 conflicts 长度 1、内容 [[['SEC_12V','SW'],'C11.1']]，differences 长度 3（D1.2、Q1.2、T1.3 均 sch='SEC_12V', pcb='SW'）。pages_erc 实测短接 0、16/16 全精确。物理铜短接具体坐标已追到：LINE raw(600,-150)-(560,-150)（lid 23b997b345d902d0）与 LINE raw(580,-150)-(540,-150)（lid 888e349c6a728565）共线重叠，D3.1（SEC_12V 脚，脚尖 canvas(600,150)）与 T1.3（SW 脚，脚尖 canvas(580,150)）两脚尖同时落在同一根 LINE 上。注意 C11.1 不在该物理铜簇内（它在自己的单段短桩 (220,-300)-(220,-270) 上、挂 SEC_12V 可见网标），它是 check 冲突条目点名脚——CL04 声明成立，报告第 55 行“在 C11.1 铜线短接”措辞需修正。

### CL05 — **confirmed**

stock pages_erc 电源/地网可见网标实测：LDO GND、VCC_3V3、VCC_5V 三网全有可见 NET 标签；VCC_5V 全页 0 旗；U1.1 所在纯铜簇仅 U1.1 一脚、可见标签 GND、旗标 0 个（证实“GND 在 U1.1 打网标不挂旗”）。S-22 独立复算 stock：LDO 10/10、MCU 26/26、opto_common 12/12、opto_iso 14/14、flyback 40/44（4 个违项脚 C11.1/C11.2/Q1.2/Q1.3 首段 dot=0 垂直折）；dq 臂 flyback S-22=44/44，可见 NET 非零旋转恰 2 个：SRC rot=90 (630,670)、SW rot=90 (630,730)。另核纯物理铜整网连通网 1/3、2/4、4/5、2/6、4/16 全中，且 exactCopperWiredNetCount 与 exactCopperOnlyNetCount 在 5 题全相等（无未接线单脚网凑数）。

### CL06 — **confirmed**

用生产只读 posed_pin_offsets 取 LayoutPlan 脚尖坐标，自写子线段几何 DSU（绝不按 seg.net 合并）复算：U1.63 脚尖 (605,725) 接子线段 [610,725→605,725]，经线上 GND 旗/标签进 GND 电气组（11 个源 GND 脚+U1.63 共 12 脚）；U1.64 脚尖 (605,735) 接 [715,735→605,735]，纯铜路径直连 10 个源 VCC_3V3 脚（纯铜组含 U1.64 共 11 脚）。两组在多出的 2 个未提及脚上使 exact 由 26 降为 5、scope_match 仍 26/26、wired=26/26、未提及接线 2/54，与 bwa pin_audit 全等；bw_compile 与 bw_overlay_arm/bare_orig 两份 cand1.layout.json 均如此。flyback 裸/叠加 grammar_count=15、min_text_gap=0、geometrySha256 相同（c99907a4…）均属实。辅助链 S-22 独立复算恰为 3/10、10/26、2/6、14/14、27/44（分母为有导线段脚，opto_common 6 个直贴标签脚不计入分母，按全部声明脚算是 2/12，报告 76 行已披露但 T11 表未重述）。

### CL07 — **confirmed**

原始 mcu audit JSON summary.nets 实测含 NET1:['C1.1']、NET2:['C2.1']、NET3:['C3.1']、NET4:['C4.1']，并有唯一 1 条 net-member-mismatch：'net VCC_3V3: missing [C1.1, C2.1, C3.1, C4.1], extra []'。回原始 .esch2：lineGroup aa9044d4ec4f49bd 共 7 段 LINE，L1 raw(165,-575)-(165,-395)、L2 raw(165,-555)-(135,-555) 同 lineGroup；L2 起点 (165,-555) 不等于 L1 任一端点（-575/-395）而严格落在 L1 内部，C1.1 脚尖在 (135,-555)（canvas (135,555)）。该组共享端点对仅 2 对、内部 T 接对 4 对（y=-555/-515/-475/-435 均落 L1 内部），证实端点式并查漏并 4 个 T 接；我们的 .esch2 图与参考 check（diff=0）均把 C1.1..C4.1 归入 VCC_3V3。LDO audit outside-sheet 恰 16 条，where 分布 {body:8, LINE:8}；将 body box 与 message 中 endpoint 坐标 y 取反后 16/16 全落在 sheet(0,0,1170,825) 内（误报坐实，参考 gen 自报出图框 0）。

### CL08 — **confirmed**

在 critic-b/gen_repro 内用 subprocess.run(timeout=20) 串行重跑参考 gen（14 次调用全 rc=0），并与原盘文件双向核对：① --schematic-only 改值新鲜重跑 PCB 字节相同、且原盘 sc_only_v4 PCB SHA-256 也等于新鲜基线 PCB SHA-256；邻件动 0、邻件文字锚变 0、原线多重集保留 13/13 与 54/54、电气 3/3 与 16/16 全精确（R1 自身文字对左移 9.2：95.6→86.4）。不带 schematic-only 的改值原盘核对：0 邻件动、原线 13/13 与 54/54、PCB 字节变、电气全对。② 逆序 parts 新鲜+原盘均为 ldo 2/4、mcu 9/9（线仅 1/31 保留）、flyback 19/19（0/54 保留）旧件动且电气全精确。③ 前插 C99 新鲜+原盘均为 ldo 1/4（C1 动）、flyback 3/19（C11/D3/C13 动），原线保留 12/13、47/54；我们实际执行了实现者 JSON 里留为 null 的扩展源网表比较（加入 C99.1/C99.2 到指定网），实测 partExact=true、3/3 与 16/16、0 短接、C99 两脚各自精确落在目标网（证实“电气全对”）。

### CL09 — **confirmed**

原盘 sch_replay_sim_v4/design.layout.toml 与 .bak1 段落均为 ['[parts]','[copper]']，无 [sch] 段（layoutTomlHasSchSection=false）。我们在 critic-b/gen_repro/replay_plain_gen 新鲜 gen 后仅改 .esch2 内 R1 Designator x+20/y+5（不跑任何 layout 命令、无 layout.toml），再跑普通 gen，stdout 原文出现“注意：上次生成以后，原理图 sch/Schematic1/P1.esch2 在外面（嘉立创里？）改过，这次照设计文件重写了；要留那些改动，从 git 里找回来对着改设计文件”，R1 位号锚由 [115.6,-693.5] 重置回 [95.6,-698.5]——三个核心事实全部独立复现，且证明触发告警/重置并不需要 --forget-sch。附注：实现者脚本里 115.6→95.6 那次 gen 之前确实跑过 --forget-sch 并移走了 layout.toml，随后的 WithLayoutToml 那次 gen 位号是 95.6→86.4（叠加 R1 改值 1k→4.7k），报告 96 行把两段压缩成一句（见 reportInconsistencies）。

### CL10 — **confirmed**

直接解析两批 JSON：c2_boardwise_offline_move_probes.json 5 条中 4 条 moveProposeRc=0 到达 edit plan 且 editPlanRc=5；c2_supplementary_probes.json boardwiseMoveScan 12 条 mpRc=0 到达 edit plan 且 epRc=5。合计到达 edit plan 16 次、exit 5 恰 16 次（无其它退出码），对应 16 个互不相同的 (case,target,dx,dy) 网格移动，且 afterPlanFile 全为 null。非 5 网格 dx=13 那条 moveProposeRc=5（stderr 'the delta (13, 0) is not a multiple of the 5-unit grid'），对象中无 editPlanRc 键、磁盘无 ldo_R1_13_0.wo.json，确只到 move-propose。范围附注：16 个移动只覆盖 ldo/opto_iso/flyback 3 题（mcu、opto_common 未在这两批出现）且均为离线 --layout；c2_bw 目录遗留一个 flyback_C11_-20_0.changeplan.json 文件（大小 4253B），对应该条 editPlanRc=5、afterPlanFile=null，不代表多一次通过。

### CL11 — **partially_confirmed**

已证实部分：原始 logs/c2_serve_stderr.txt 与 logs/serve_diag2.err.txt 均为 36 字节原文 'Error: 拒绝访问。 (os error 5)\n'，serve_diag2.out.txt 为 0 字节；c2_reference_edit_probes.json 记录 exitCode=1、serveStderrTail 同为该原文、leftoverEasyedatoolServeCount='0'、httpLog=[]（caption/SchOp HTTP 未实测，报告标 [U] 一致）；我们现场只读 Get-Process easyedatool 返回 0 个进程。未证实/被推翻部分：声明与报告第 15、97 行称“两次均约 0.127s（0.127s 内 exit=1）”，但唯一留存耗时的 59577 端口记录在 c2_reference_edit_probes.json 里 totalServeLifetimeS=4.276s、readyElapsedS=2.233s、ready=false（进程在 2.233s 时仍未退出，绝非 0.127s 内退出）；第二次诊断 serve_diag.py 把 port 与 serveLifetimeS 只 print 到 stdout（'SERVE DIAG:'），未写入任何 metrics JSON 或 logs 文件，全盘搜索 logs/、metrics/、.tmp_ref_calib 顶层脚本/JSON/TXT 均找不到 60102 端口记录，0.127 仅出现在 REPORT.md、decisions/ledger.md 和 write_stages_clean.py 文案中。故“os error 5 退出、无残留、caption 未实测”成立，“两次约 0.127s”不成立/无原始回执。

### CL12 — **partially_confirmed**

零 src/ 改动已证实：HEAD=7dac70844319e6e887f4dd4467639ead6a243acd（main），git diff --name-only HEAD 与 git diff --cached --name-only 均为空（所有已跟踪文件零修改，tests 夹具也未动），git status --porcelain 仅 3 个未跟踪项（isolated-opto-landing-1222/、ref-calib-1226/、dsh-plugin/pnpm-lock.yaml）。5 个 lceda-pro PID 已证实：现场只读 Get-Process lceda-pro 排序结果恰为 [7204,12820,36304,37816,48884]，official_format_validate.json finalPids 与 lcOriginalPidsUnchanged=true 亦吻合（注意 official_and_bw_gate1_on_reference.json 的 lcPidsBefore/lcPidsAfter 是空字符串 ''，其 lcPidSetUnchanged=true 属空值恒真，不作主证据）。容器项：除 critic-b 自己的 gen_repro 外，全 docs/verification/ref-calib-1226 容器数为 0（原始批产物确实 0 容器）；但当前目录树下共有 33 个 .eprj3/.epcb2/.esch2，全部位于本 critic 按任务书授权重跑 gen 写入的 stages/03-review/critic-b/gen_repro/ 内，且 git check-ignore 为空（未被 gitignore）、整个 ref-calib-1226/ 处于未跟踪状态。因禁删除红线未清理，当前状态“目录内无容器”已不成立，且 Integrator 若整目录 git add 会把 33 个容器带入 git（R4 风险）。

## 3. 非 confirmed 项与报告正文证伪/修正清单汇总

- **声明中 `partially_confirmed`（2 条）**：
  - `CL11`：错误类型（`Error: 拒绝访问。 (os error 5)`）、`exit 1`、stdout 空、当前无残留进程（现场 `Get-Process easyedatool` 为 0）、HTTP `caption` 未实测均成立；但“两次均约 0.127s”不成立——唯一有落盘耗时的 59577 端口记录 `totalServeLifetimeS=4.276s`（2.233s 时尚未退出），第二次 `60102`/`0.127s` 仅有报告/ledger 文案而无数值回执落盘。
  - `CL12`：零 `src/` 改动（实际全仓已跟踪文件 0 改动）与 5 个 `lceda-pro` PID 精确在位均成立；原始批产物容器数确为 0，但当前 `docs/verification/ref-calib-1226` 内已有 33 个容器（全部来自本 critic 获授权重跑 `gen` 的 `gen_repro/` 子目录，未被 gitignore），故按当前目录状态判 `partially_confirmed` 并附 R4 提交拦截警告。
- **报告正文额外硬推翻（不属于 12 条文字本身，但属报告核心论据）**：`REPORT.md` 第 10、74、123 行关于 **4/5 裸输入走 `topology search`** 的声明被原始 `compile_result.json` 推翻——实测只有 **3/5**（`ldo`、`mcu`、`opto_common`）走 topology search，`flyback` 裸输入由 2 个构造变体直接产出合法候选（`1 legal candidate(s) from 2 variant(s) built`）。
- **报告正文缺漏**：§2.1 主表（第 32–35 行）只有表头与分隔行，5 行数据全部漏写（数据仍在 `.tmp_ref_calib/report_tables.json` 的 `tRef`，且数值经复核正确）。

### `REPORT.md` 具体不一致 / 措辞修正建议（逐条）

1. 【硬推翻：topology search 比例】REPORT.md 第 10 行“4/5 裸输入走 topology search”、第 74 行“LDO/MCU/opto_common/flyback 构造变体全败后走 topology search”、第 123 行“4/5 裸输入走 topology search”与原始 .tmp_ref_calib/bw_compile/*/compile_result.json 不符：仅 ldo(5.723s)、mcu(13.723s)、opto_common(3.189s) 3 题 notes 含 'so the topology search was run'（耗时区间 3.189–13.723s 即报告写的 3.2–13.7s）；flyback 裸输入 notes 明确为 '1 legal candidate(s) from 2 variant(s) built'（构造变体直接成功，无 topology search，wall=4.752s），opto_iso 为 'from 6 variant(s)' 成功（0.209s）。建议把 4/5 与 LDO/MCU/opto_common/flyback 改为 3/5 与 LDO/MCU/opto_common。另 compile_result.json 顶层 route/mode 字段均为 'automatic'，topology search 是 automatic 内部 notes 记录的兜底阶段。
2. 【主表漏行】REPORT.md §2.1（第 32–35 行）主表只有表头与分隔行，5 行数据全部缺失（第 34 行空行后直接是第 35 行“补充读数”）。缺失行实际保存在本地 .tmp_ref_calib/report_tables.json 的 tRef 字段（5 行数字经我们复算均正确），说明拼装脚本漏把 tRef 写进正文。必须补回这 5 行，否则 §0 摘要引用的主表在文档里是空表。
3. 【serve 0.127s 与端口 60102 回执缺失】REPORT.md 第 15 行“参考 serve 在本环境 0.127s 内即报 os error 5 退出（两个非保留端口复现）”与第 97 行“两次在不同非保留端口（59577、60102）0.127s 内 exit=1”夸大/无回执：59577 记录 totalServeLifetimeS=4.276s（2.233s 时仍未就绪未退出）；60102 与第二次 0.127s 无落盘 JSON/日志支撑（serve_diag.py 的 diag 只 print 未存盘，仅留 serve_diag2.err.txt/os error 5 与空 stdout）。建议改为“两次均以 os error 5 失败退出、无残留、未绕过；其中 59577 次记录总寿命 4.276s，第二次诊断留存 stderr 但耗时与端口 JSON 未落盘”。
4. 【CL04 物理短接位置措辞】REPORT.md 第 55 行“flyback 在 C11.1 把 SEC_12V 与 SW 铜线短接”把 check conflicts 条目里的代表脚名 C11.1 当成了铜线短接点。实际物理铜簇把 D3.1（SEC_12V，脚尖 (600,150) canvas）与 T1.3（SW，脚尖 (580,150) canvas）接在同一根 LINE (600,-150)-(560,-150)（原始坐标）上并与 (580,-150)-(540,-150) 重叠；C11.1 自己在带 SEC_12V 网标的短桩 (220,-300)-(220,-270) 上。建议改为“物理铜线将 D3.1(SEC_12V) 与 T1.3(SW) 短接，check 冲突条目以 C11.1 标注（conflicts=1、差异 3 脚）”。
5. 【R4 容器提交风险（03 复算副作用）】当前 docs/verification/ref-calib-1226/stages/03-review/critic-b/gen_repro/ 内有 critic-b 按任务书授权新鲜重跑 gen 生成的 33 个工程容器（.eprj3/.epcb2/.esch2），git check-ignore 显示未被忽略且整个 ref-calib-1226/ 尚未跟踪。因禁删除纪律保留未删。Integrator 提交本批文档/metrics 时严禁 git add -A 或整目录 add ref-calib-1226/，必须点名具体 .md/.json/.png 文件或用 pathspec 排除 stages/*/gen_repro/ 与所有容器扩展名。
6. 【CL09 / 报告 96 行序列混写】REPORT.md 第 96 行“外部二进制改 .esch2 后，layout --save 只写 [parts]/[copper]…重 gen 明确警告…并把 R1 位号从 [115.6,-693.5] 重置回 [95.6,-698.5]”把两个分支压缩成单一因果链：原脚本中 115.6→95.6 重置与告警发生在 --forget-sch 且移走 layout.toml 后的 genAfterManualEditNoLayout；恢复 layout.toml 后的下一次 gen 位号是 95.6→86.4（同时改了 R1 value 1k→4.7k 且无外部修改告警）。我们独立证明普通 gen（不带 layout.toml、无 --forget-sch）也会告警并重置 115.6→95.6，故结论方向对，但建议把“layout --save 后不保留文字锚”与“无 layout 重 gen 告警覆盖”分开表述。
7. 【S-22 分母口径在 T11 表省略】参考 S-22 分母为全部源声明脚（未接线算失败），boardwise 辅助链 S-22 分母仅“有导线段脚”（排除直贴标签脚）。opto_common 在参考为 12/12、在 boardwise 为 2/6（若按全部 12 个声明脚算是 2/12，另有 6 脚只靠标签直贴脚尖连通）。报告 76 行与 61 行表头已披露“有桩通过”，但 T11 第 127 行直接并列 stock“全满”与 opto_common“2/6”未带分母说明，建议该行括号补“opto_common 分母为 6 个有桩脚，全声明脚口径为 2/12”。
8. 【metrics JSON 两处字段质量问题】① metrics/c2_supplementary_probes.json 的 insertPartAtFront[*].postInsertPartitionExactAgainstExtendedSource 实际值为 null，而 REPORT.md 第 91 行写“True（含 C99）”（实际写入的是 postInsertPartitionExactWithC99Added）；我们独立重算扩展源网表证实结果确为 true，但 JSON 字段与正文表述对应关系应修正。② metrics/official_and_bw_gate1_on_reference.json 的 lcPidsBefore=''、lcPidsAfter=''、lcPidSetUnchanged=true 是用空字符串比较得出的恒真值；应以 official_format_validate.json（finalPids=[7204,12820,36304,37816,48884]，lcOriginalPidsUnchanged=true）与现场 Get-Process 为准。③ official_format_validate.json 17 条 rc 全为 null，引用时不要附带声称 validate 进程 rc=0。
9. 【check 与 erc 口径措辞提醒】参考 check 的“逐脚差异 0”比较的是同一生成工程内原理图网表与 PCB 焊盘（sch_pins vs pcb_pads）的一致性，不是外部源 circuit.json 逐脚核对；外部源一致性由独立几何尺与 circuit.json 比较支撑（报告 26 行说“交叉一致”可保留，但读者不应把 check 当外部源尺）。另 erc 的 54 是 CHECKFLOATPIN 对象数（分布在 2 个 warning item 上）；flyback/opto 的 erc 除 CHECKFLOATPIN 外还有 SHOWDANDLING 对象（如 flyback 2、opto_common 2），报告 108 行“mcu 默认 erc 只报 54 个未提及脚悬空”对 mcu 成立（byRule 仅 CHECKFLOATPIN 54 对象），不要外推到其它题。
10. 【Gate 2/3 与 C3 边界核对通过】报告对双方宿主三关未做（Gate 2 保存/关重载/Protel2 逐脚、Gate 3 原生 PNG）与 caption/SchOp [U] 未实测的披露与原始回执一致（srv.httpLog=[]、apiInfoProbeError 超时、bwa delivery.ok=false/status=unverified）；C3 的“finding 消除”靠整页切 pages 重生成而非定点修线、且未做真机重载，报告已如实声明，无虚报为已闭环。纯铜率 1/3、2/4、4/5、2/6、4/16 经独立复算准确（且不含未接线单脚网凑数），16/16 移动数字本身准确。

## 4. 负控非恒绿核验（NC1 与物理非恒绿分开说）

逐条核查 17 个 __measure.json 的 negativeControls：17/17 三项 caught=true（报告 26 行 17/17 NCok=True 属实）。NC1（NC1_reassign_one_expected_pin_to_other_net）把 1 个期望脚在内存源 circuit 中从网 na 改到网 nb（几何不动），17/17 discrepancyScore 严格增加（如 LDO 0→62）且 mutatedPartitionExact 变 false；NC3 交换两个跨网期望脚同理（LDO 0→66）。必须区分：NC1/NC3 扰动的是“期望源网表”而非物理几何，它们证明的是比较器/评分非恒绿（不是恒通过尺），不能单独证明物理布线错接会被抓出。物理几何侧的非恒绿由 NC2 与我们的独立故障注入双重证实：① 实现者 NC2 在内存中删除最长 lineGroup，17/17 物理接线提及脚数下降（如 LDO 10→7、MCU 26→20），caught 全 true；② 我们自己的独立解析器（不 import ref_measure）做两类内存物理变异，在 17/17 臂全部抓到恶化——删最大线组使物理接线脚数或精确网数下降 17/17（0 失败），以及在最长 25 根 LINE 中搜索单根 LINE 删除使 exactElectricalNetCount 下降也命中 17/17（indepCutCount=17），证明复算尺对真实断线非恒绿。boardwise 侧 bwa.pinAuditNegativeControl 也核实为 cleanExact=10→mutatedExact=4、caught=true（与报告 75 行一致）。

## 5. 参考 `check` 自比 vs 外部源网表核对（严格区分）

- 原始 `<tag>__check.json` 字段为 `sch_pins`、`pcb_pads`、`differences`、`conflicts` 等，`checkSummary` 原文如“原理图 10 个引脚接了网络，PCB 10 个焊盘有网络：逐脚差异 0”。它核对的是**参考工具同一次生成的原理图与 PCB 是否互相同步**，属于工程内部自洽核对：当 `gen` 把同一套错误/合并网同时写进原理图和 PCB（或如 build.py 把合并名 `SEC_12V` 写进 sch 而 PCB 仍留旧网名）时，`check` 的 0 差异或 3 差异只反映 sch↔PCB 差值。
- **外部源电路逐脚核对**由我们的独立几何解析直接对照源 `circuit.json`（以及源 TOML `[schematic]` power/ground 与 `erc` `CHECKFLOATPIN` 悬空对象数旁证）完成：5 题 `pages_erc` 对 `circuit.json` 的精确电气网 `3/3, 4/4, 5/5, 6/6, 16/16`、未提及脚混入 0 是我们独立计算得出，不是引用参考 `check` 自比。
