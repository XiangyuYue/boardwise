# 排期（2026-11-17 更新；主代理维护，岳裁）

> **2026-10-17 岳裁：v0.6.0 押后到 10 月底**。这段时间不发新版，打磨存量功能，
> 主攻**原理图绘制质量**（目标：先把一个模块画好；布线和布局算法重写），
> 岳会跑测试用例给反馈。0.6.0 的 122 E 阶段 + 高速 A 档冻结到月底前一周再动。

> **当前议题（2026-11-25，568/569 第三批挖洞修复集成）**：`outputs/hole568/TRIAGE.md` 的 32 条 reproduced 已由 580–595 在工作树修复并逐批复验（580 另收 572-F 五项 SVG；597/597B 把 9 处 HOME 测试隔离迁到 `setenv`；598 新建 shared 包根 `home.py`；599 收 route/provenance 测试兼容；600 修 3 条 540 owner 计数）。最终全量 `12 failed / 12743 passed / 26 skipped / 2 xfailed in 3100.49s`，其中 3 条计数已单独修复（聚焦 50 passed），**剩 9 条已登记基线（564/579 线），未跑第三轮全量，12746 不是实测数**。Connector **900 passed** + typecheck；DSH **218 passed / 1 skipped** + typecheck/build；Rust **177 passed / 4 ignored**；合同与仓库卫生通过。**未提交、未推送、未部署、未发布**，真机/V3/V4/容器/多板/CBB 未覆盖，suspect 未修。本议题不改变发版节奏，汇总见 `evidence/596/INTEGRATION.md`。

发版规矩不变：挖洞 swarm + 上机 + 实测三闸全过才发；**正式版一周最多一发、何时发由岳定**，其余一律按**内测（prerelease）**发；同一天只发一版；daemon 与 connector 只要求 major.minor 系列同步、补丁号独立，系列升级时两边必须同升；**dsh 插件从 0.6.0 起与 boardwise 外部版本同号**（`0.1.x` 到 `0.1.3` 止；插件改动用固定 commit 复检到达，不为此挪 tag）。

> **549 首次配对显式授权（已随 0.6.1 正式版发布，tag `9ffeb3b`）：本地实现、离线验收及 4.1.93 真机/回滚验收完成；4.1.71 仍只有模拟证据**——
> `boardwise bridge pair <CODE>` 用 CLI token 调 daemon-owned `pair.authorize`（政策测试第四个
> `design_write=False` 例外，`risk=write` 不变），daemon 内存单槽 5 分钟 grant，取消 Origin+TOFU
> 授权；错码不作废 grant（红队裁定），失败只进服务端审计；Connector 编号 Web Crypto only，
> `pairCodeUsed===true` 才轮换。读数：主代理 Python 聚焦 **455 passed / 3 skipped**、Connector
> **608 passed** + typecheck、DSH **137 passed / 1 skipped** + build、Rust **111 passed / 4 ignored**、
> CLI 合同一致；**全量一轮 10611 passed / 25 skipped / 1 xfailed / 23 failed / 5 errors，不是全绿**
> （两条 537A 政策红已补登记、聚焦 126 passed 关闭；4 处 549 测试审计写根目录已改 `tmp_path`；
> 其余为既有货架数据、绘制线在途与 MSYS 环境错误，未跑第二轮）。**真机（EDA 4.1.93 `test V4`）**：
> 独立 home 首次 `bridge pair` 成功、`authorizedBy=pair.authorize`，`checkup` 得 77 components /
> 225 nets（exit 1 是工程自身 85 项 ERROR、`incomplete`），daemon 重启后旧 token 自动重连，
> 回滚后 Connector 0.6.0 / daemon 0.6.1 两窗口 connected、指纹不变；证据
> `outputs/review/549_real/ACCEPTANCE.md`。4.1.71 只有模拟 Origin 证据；
> 部署时 daemon 与 Connector 必须同步。版本号与 Release 另批。

| 版本 | 内容 | 状态 | 依赖 |
|---|---|---|---|
| **v0.5.14**（内测）✅ 10-17 已发 | main 已落：187c / 188A / 188B / 189A1 / 189A2 / 189B / 189C / 189Cf / 190；+ **190S** 底层丝印真机定标（含 editor_pose 上机对拍） | 190S 开工（10-17） | test 窗口在线 |
| **v0.5.15**（**正式版**，岳 10-17 裁）✅ 10-17 已发 | **515B** 保密闸/dsh/文档 12 洞（pre-push 解析失败拒推、hygiene 读不到文件 exit 1、zlib 假头吞流、`-n +8` 绕过、钩子可执行位、dsh 截断标注…）· **516** 岳审查反馈：A1 同电位豁免按绝对电压判、A2 载流按连通分量展开、A3 needs-datasheet 侧车自动并入 + B1/B2 + C1-C5 · R4 实验④结论记档（菜单点击免重载激活成立）· **201C 布线协商踢出本版** | 三闸全过：挖洞✓（23 洞→12 修复）· 实测✓（6242 passed / 0 failed）· 上机✓（双窗热更 verified、在线离线 47/47 对拍、draw lint 0 error） | — |

> **201C 处置（岳 10-17 裁 A）**：201C 布线协商**不进 v0.5.15**。150 落地页回归已实锤——
> 软预留走廊把义务网通道占住，逼 `FB_SENSE` 改走竖段，host 印的**网名行**沿竖段竖排压在 `R8` 器体上
> 0.5 单位，readability 硬拒；而 `FB_SENSE` 恰是 `core/textmetrics.py:126` 已记录的模型例外
> （`WIRE_NAME_MODEL_EXCEPTION`，15/16 吻合、它是唯一例外），readability 从未接这个例外。
> HEAD 对照：HEAD `ok=True`（1 合法候选，5 rejected 全「same geometry」）→ 201C `ok=False`（5 变体全死）。
> 改动整体 backup 在 `.tmp_201c_hold/`（router.py `3375da5b` / drawcompiler.py `221c8c9a` / 201c.patch /
> test_201c_routing.py / test_116 预算版），复活时**按 A 修**：布线后自检网名行，压器体/文本则把名字行盒
> 加进 `blocked` **单网重布一次**（201D 文本行代价的雏形），不接线例外豁免。
| **v0.5.16**（**内测**，岳 10-18 裁） | **审查线资料获取（R6）三连**：**520** `parts hunt` 批量寻址（C 号 → 立创 detail API → `pdfUrl` → 下载 → 带页码 `.txt`；46 颗板 24 个唯一 C 号冷启 41 s、热缓存 1.2 s / 0 外呼；`--offline` 零外呼出工单；只发 C 号，`hunt-audit.jsonl` 逐条留证）· **521** `--apply-facts` 收 AI 读 txt 的产出（六道闸，最硬一条**引文逐字**；改一个字 → `no candidates/` 目录）· **522** `facts_verified` 布尔 → `facts_trust` 三档（`candidate` / `machine_verified` / `verified`；**判据=结论 vs 数字**，十一条算数字的规则吃机器核验、结论类仍要人工；每条 finding 统一带「未人工确认」；verdict 不涂绿）· 附带：`docs/drawing-algorithm-brief.md`（绘图困境/证伪路子/接口，给外部算法推演用） | 三闸：挖洞（522 自审出 2 处回归并修）· 实测见下 · 上机待做 | 真机 daemon 需重启以载入 0.5.16 |
| **v0.5.17**（**内测**，岳 10-18 裁：修完再做真机核验） | **v0.5.16 挖洞补做**（5 缝只读 swarm，46b9c1f..ea6b1ce）→ 12 条高严重级缺陷全修：**521 的引文闸**（纯子串 → 10 字符/3 token 下限 + 两端词边界；`pin_appears` → `pin_appears_in_evidence`，pin 必须印在这条 claim 引的那几行里，一并钉死「引文与事实不绑定」）· **522 的两条绕过**（`OpenDrainPullup`/`UsbCcPulldown` 直接读 `entry.facts`，现在走 `FactsRule.admissible`；四处裸读 `entry.category` 改走 `shelf_declaration`）· **保密审计**（新增 `dest` 记目标 host、审计每次运行清空、`--apply` 只收 http(s)）· **假话与崩溃**（`--offline` 报告不再说「都拿到了」、`facts_trust: null` 报错、`--shelf` 继承 uuid/params、无身份件不再 `IdentityLeak` 崩、`quotes: 5` 不再 TypeError、`.txt` 无页码改判 `no-document`）。新回归 6 条 | 三闸：挖洞✓（12 修）· 实测见下 · 上机待做 | v0.5.16 的 release notes 已标「请用 0.5.17」 |
| **v0.5.18**（**内测**，2026-10-19 立） | **527 收口批**（0.6.0 之前必须落地的尾巴，任务书 `tasks/527_pre060_loose_ends.md`）：**527A** `IntentSource` 转发 `rails`/`signals`/`buses`（按文档构造的合成上下文里合同曾被静默读成空）· **527B** connector `readback` 页型守卫（B4：焦点不在 PCB 页时 `TypeError`）+ 信封文档（B3）· **527C** 189A2 跨视图 7/8/6/2 条分类与裁定 · **527D** `parts classify` + `category_trust`（523：机器核验的件终于有分类授予路径）· **527E** 文档收口（189A1 结案不改、088b DRAFT 归档） | **✅ 2026-10-19 已发**（内测，tag `v0.5.18`）：挖洞两条缝 16 洞 / 14 修 2 记 · 全量 6472 passed / 25 skipped / 0 failed · connector 532 + tsc · dsh 50/1 + build · 上机 3 窗 connector 0.5.18 verified（B4 正/反例 + 对照组）；产物 exe `8e547a0b…` / eext `48abe3b5…` / dsh `e84862c1…` | — |
| **v0.5.19**（内测，未排） | **R4-C（岳 10-19 裁）**：`bridge update-connector --no-reload`（写记录、不 reload，点一次扩展菜单生效，**528A 已落工作树**，含 528A-a 版本闸：显式 `--version` 与 `extension.json` 不一致直接 exit 2，避免一次必然假 FAILED 把人赶去卸载重装）；**stub 方案冻结到 0.6.x 之后**（实验④已证明「写 + 点一次菜单」可用，stub 只剩「零点击」的增量，却要换来无认证 WS 上执行远端载荷的风险）。真机已验：`--no-reload` exit 0、instance id 前后不变、无 `--yes` 也不问确认（`outputs/528a/evidence.md`） | **✅ 2026-10-20 已发（内测，tag `v0.5.19`）**：+ **527D2** `category_provenance` 落货架 · **527D3** 17 个分类读点分档感知（`category_verdict` 三态）· **201F** A\* 可采纳下界（A\* 14.2 s→2.05 s，83 预览逐字节相同）· **四条缝的只读红队 21 洞 / 20 修**（含 3 条比改动前更糟的真回归）。读数：pytest 6621 passed / 25 skipped · connector 536 + tsc · dsh 50/1 + build。产物 exe `4a2fda98…` / eext `4f672ec7…` / dsh `e84862c1…` | — |
| **v0.5.20**（**内测**，2026-10-23） | **审查线实板反馈修复**：#83 铺铜包含性判据恒真（间距静默丢行）· #84 载流不建模铺铜/分支（承担铜时细线档降 UNKNOWN(INFO) 逐段点名）· #85 同封装焊盘对误报间距 · #86 旧库 Value 为空按货架 MPN/C 号补容值；**#88 以 5 条 `xfail(strict=True)` 记档**（铺铜弧当弦视图）· **绘图线并回 main**（merge `534d21f`：520a2–533 多岛落图）+ **535 合并暴露三层回归修复**（`2c71844`：pin-text 单模块容忍、地网降级旗标+记账、埋脚逃逸）+ **535 跟进**（`f4f3709`：143 F1 拒绝保持在 gnd 降级之前）· dsh 迁移（`docs/handoff.md`、SKILL 双副本、根 package.json shim `23b2a53`）；dsh-plugin 0.1.3 | 挖洞✓（dsh 子代理只读红队：0 实锤 / 4 存疑记档）· 实测：dsh 侧 6934 passed / **5 环境红**（3 条钩=沙箱拦 msys BaseNamedObjects、1 条 hunt=假接缝+真网络、1 条=并行竞态单跑即绿，机制均定位记档）——**0 红读数待在非沙箱终端补取**（`--basetemp=$env:TEMP\tmp_pt_rel520`）· connector 536 passed + tsc · dsh 50/1 + build；产物 exe `b0e0dce9…` / eext `E523BD6F…` / dsh `16DA3308…` | — |
| **v0.5.21**（**正式版**，2026-10-23） | **dsh 迁移暴露的测试基建三修**（发布 v0.5.20 时被沙箱环境照出的暗伤）：① `parts hunt` 的 fetch_detail 假接缝修复（`cli.py` 函数内局部 import 甩开猴子补丁 → `globals().get` 优先 + 惰性兜底；`test_520_parts_hunt` 离线密封，521/522 两处同名死补丁一并激活）· ② 钩测试 3 条加 sh 共享对象探测 skip（本机 python 子进程受限时自动 skip，非受限环境照真跑）· ③ guard probe 收集竞态根治（`--confcutdir=tests/`，churn 对拍 5/40→0/40）· 附带：epru docstring 抹除机器路径、handoff「在 dsh 里跑测试」基线节 | 挖洞✓（dsh 红队 0 实锤）· 实测✓（**dsh 与终端双边 6936 passed / 0 failed / 25 skipped / 5 xfailed 逐字一致**，互证等价；钩链另有真实 commit/push 触发旁证）· 上机：无新增 bridge/connector 行为面，闸不适用；产物 exe `93a4be1d…` / eext `55FABAA6…` / dsh `16DA3308…`（0.1.3 未变） | — |
| **v0.6.0**（正式版，2026-10-31） | 200A/B/C 报告与高速审查 + 542 反激人工锚 + CH343 示例 + 527D2/D3 + 540 平台准备 + V4 单 PCB 首批 + #89 同网测量与证据披露 | 全量 **8821 passed / 25 skipped / 0 failed**；connector 542、DSH 127/1、Rust 47+显式4；真机 doctor 9/9、evidence exit 0、P4 lint 0/0/0；三件发布件验收通过 | — |
| **v0.6.1**（**正式版**，2026-11-10 发布；工作树定稿 2026-11-06） | V4 多 PCB 与记录一致性 + 041 跨板声明 + 焊盘/货架/去耦/跨视图修复 + 541 R1/R2/R4 opt-in 闸；CH343 成对布局与持久化 + CH340 第二拓扑；DSH 安装与输出加固；**549 首次配对显式授权** | **已正式发布**：main `47713c2`/`8ad625e`/`9ffeb3b`，tag 与 Release `targetCommitish` 均为 `9ffeb3b`（`prerelease=false`、latest）；发布快照 Python 10628 passed / 39 skipped / 1 xfailed（另两条已登记 115/116 的 098 基线差异、0 errors，不称全量全绿）、Connector 608 + typecheck、DSH 137/1 + build、Rust 111/4 ignored；三件附件回读逐字节比对一致；真机边界以本版 Release 记录为准，不把 partial 写成板级通过 | 真实非空多板＋库、4.1.94+ 探针、541 R3/I/R4 桌面部署（隔离实载已验）与 CH340 重开验证仍开放 |
| **v0.6.2**（**正式版**，2026-11-17 发布） | 离线铜路径、真实网络类、V4/PCB 证据、声明式服务支路与布局修复 | Python 11677 passed / 24 skipped / 2 xfailed；Connector 821；DSH 169/1；Rust 177/4 ignored；三件附件已发布 | ARC 几何、非空网络类、V3、真实非空多板与任意自动整页仍开放 |
| **v0.6.3**（**正式版**，2026-11-22 发布） | 在线 direct/多跳铜路径、多单元与跨板位号、手册链、保存候选预检、零候选恢复与页面/局部调整守卫 | 发布前挖洞修复 page lock 二次偏移与 path daemon 提前超时；三件套统一 0.6.3，Connector 893、DSH 218/1、Rust 177/4 ignored；全量、真机、发布件与哈希以本版 Release 为准 | Arc/Pad↔Via、V3、真实非空多板、多跳 DSH 与任意自动整页不承诺 |
| **v0.6.x** | **041 跨板网络**（DRAFT → 细化，040b 已落地）+ **V4 适配**（岳 2026-10-19 裁：**11 月起做**，见 `tasks/038-eprj3-tierA.md` §V4） | 0.6.0 后 | — |
| **0.6.0 后（独立方向）** | **AI 电路语义编译层**：网表 → 类型化、类 C 的可读语言，AI 读编译结果而非原始网表；调研任务 `tasks/038_v4_review_line_research.md` 只登记 V3/V4 共用语义边界，不实施编译器 | 先定义语义合同与可验证还原，再逐规则/逐视图小批接入；不与 V4 适配同批 | — |
| 远景 | **R5 SPICE**：岳 10-17 裁——等**原理图绘制过关** + **041 跨板网络**搞定后再开 | 冻结 | 两个前置 |

## 0.6.8 绘制线开发重点（2026-12-14 启动）

[068D 轻量绘制与局部修改](draw_lightweight_068.md) 与审查线分别排期。先在四类电路上固定无坐标手调的首编读数。用 712I 单独检验简化声明、局部几何保持和型号文字重排，再处理输出取样。最后在相同缩放下做原生回读和独立盲读。保留电气与交付检查，按图面改善和所需干预决定后续投入。

**2026-12-16 泛化推进（岳明确授权）**：713A 建立四题匿名化和并联扰动对照，生产未改。713B 窄补丁无候选，生产恢复。713C/D/E 排除文字单根因、确认旗墙归属并证实异网脚尖重合。713F 左移一格虽分离脚尖，R8.2 地旗仍无位，136 个单盒负控 0 命中，局部方案停止。713G 四组联合座位均为空，生产构建 0 次，MCU 当前候选族停止。714A/B 已完成隔离光耦离线覆盖，1 候选、两地两旗独立、37 项回归通过，两项地网变异均先红后恢复绿。下一步按 LDO 新型号和反激分区继续留出验证，不把局部空集写成全局无解，也不把隔离分组写成安规或视觉通过。见 [714A/B 证据](../evidence/714a_draw/REPORT.md)。见 [713A](../evidence/713a_draw/REPORT.md)、[713D](../evidence/713d_draw/REPORT.md)、[713E](../evidence/713e_draw/REPORT.md)、[713F 候选停止](../evidence/713f_draw/CANDIDATE-REPORT.md) 与 [713G 任务书](713g_parallel_joint_seat.md)。

**715A 已关闭 LDO 的 IN/OUT 角色缺口（离线指定范围）**：归一化只在 `grammar/ldo.py` 的局部 profile 副本生效，公共 IN/OUT 角色不改。真实 LDO3 使用解析器原始 UUID 键，旧代码 0 候选、新代码 1 候选，9/9 脚与三组导体通过，hard/grammar 为空；邻域 **161 passed / 2 skipped**，IN、OUT 两项变异各 3 failed，恢复后 6 passed 且 SHA 一致。下一步优先验证别名与既有同名脚同网/异网边界及更多真实 LDO 符号；未做视觉、真机、全量或发布。见 [715A 报告](../evidence/715a_draw/REPORT.md)。

**715B 补齐同网重复脚回归，生产未改**：IN/VIN 同 SUPPLY、OUT/VOUT 同 REG 各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据含别名和 one role, one node。全部 8 条通过，邻域 **163 passed / 2 skipped**；IN、OUT 两项变异各 **5 failed / 3 passed**，恢复后 8 passed 且 SHA 一致。后续扩展更多真实 LDO 符号与原生视觉，不把同网/异网边界外推为任意 LDO 或真机通过。见 [715B 报告](../evidence/715b_draw/REPORT.md)。

**715C 视觉闸未通过**：真实 LDO3 的离线匿名图经独立盲读判 fail，两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，GND/IN 脚号误读。保存的两条 finding 与 checker 空列表已分开，715A 已加勘误。下一批先解决有依据的电源旗 profile 与轨名表达，再重编和盲读；不得用未实测合成旗冒充真实库，不端当前图、不写真机。见 [715C 报告](../evidence/715c_draw/REPORT.md)。

**715D 补旗对照完成但视觉仍失败**：B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的 VCC_5V/VCC_3V3/GND 各 1 旗且轨名电压最清楚。A/B/C 独立盲读仍全部 fail，剩余左侧 IN/GND 走线歧义。下一批只诊断左侧回流，不再调网名或旗标；夹具别名不冒充新实测，生产未改、不端图。见 [715D 报告](../evidence/715d_draw/REPORT.md)。

**715E 左侧细节通过，整页待验**：同一份 C 布局的 4× 左区图经独立盲读，U1.1 可追到底部 GND，U1.3 与 C1.1、VCC_5V 同网且支旗未接 GND，IN/GND 无短接。此前小图疑点为分辨率误读，生产与布局未改。下一批只用同布局复核高清整页及 R1/出画去向，不端当前整页结论为通过。见 [715E 报告](../evidence/715e_draw/REPORT.md)。

**715F 离线整页三关通过**：同一 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪，主审另核 S-22。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，生产与布局未改。后续转向更多真实拓扑与原生回读，不把夹具别名或离线整页通过写成真机交付。见 [715F 报告](../evidence/715f_draw/REPORT.md)。

**716A 隔离光耦视觉未过**：补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持，PC817 方框圆点缺内部图元，AN excess 140。盲读误称 R2.2=AN、副边无正电源，已按网表校正，不把误读当拒因。下一批先接有依据的 PC817 原生符号，另批评估输入串阻自然摆位，安规与真机未做。见 [716A 报告](../evidence/716a_draw/REPORT.md)。

**716B PC817 原生图元使 B 离线三关通过**：A 方框 fail，B 的内部 LED、光敏管、光箭头及支路交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。生产与布局未改，原生历史捕获不冒充当前实测，安规与真机未做。后续转向其它真实拓扑与原生回读。见 [716B 报告](../evidence/716b_draw/REPORT.md)。

**717A MCU 密图视觉未过**：补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉被误读为电源支路，BOOT0_N excess 350，另有 GND excess 310。下一批做 R2/去耦地局部高清和 NC 标记复核，生产未改、真机未做。见 [717A 报告](../evidence/717a_draw/REPORT.md)。

**717B R2/C5 局部视觉仍未过**：电气分组正确，但 C5 VCC 竖线距 R2 本体仅 0.5，R2.2/C5.1 相隔 5，4× 下贴线并被误读为串联支路。零宽盒无穿越、hard 为空，无电气短接。下一批只修可视间隙，长网与 NC 另留。见 [717B 报告](../evidence/717b_draw/REPORT.md)。

**717C R2/C5 可视贴线已修，局部独立视觉 pass**：普通旗标阶梯以 2 单位间距偏好选择保 S-22 的偏置，C5.1 先直出 5 再横移 20，最小 gap 4.528；生产候选、28 wired、52 未提及脚、saved/hard 保持。关联 focused 90 项通过，两类变异先红恢复。整页 NC/长网/原生未做。见 [717C 报告](../evidence/717c_draw/REPORT.md)。

**717D NC 合同纠偏**：原 MCU 显式 NC=0，52 是未提及脚，不能未经授权打叉。LayoutPlan/write_preview 无 NC 入口，drawapply 无 NO_CONNECT 写入。717A–C 新增勘误，旧证据与 manifest 不改，当前文档改用 unmentioned。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 [717D 报告](../evidence/717d_draw/REPORT.md)。

**717E BOOT0_N 标签声明未出候选**：default、reserved-auto、reserved-straight 均在 C5.1 VCC 旗处拒绝 7 变体，没有视觉验收。生产未改，不能把声明试验写成自动长网修复。下一批做标签/旗标联合通道选位，不再重试 stub 模式。见 [717E 报告](../evidence/717e_draw/REPORT.md)。

**717F 显式 BOOT0_N 标签路径三项视觉 pass**：联合旗标错位、标签属性框预约和同轴优先得到 1 候选；R2.1 竖直 5、U1.12 水平向左 5，旧 U 线消失，C5 gap 4.5。三类变异先红恢复，focused 21+39 项通过。自动长网策略、公共地和原生未做。见 [717F 报告](../evidence/717f_draw/REPORT.md)。

**717G 自动过弯标签当前停止/未验收**：实际 >2 弯的两成员 signal 自动派生标签，来源与短网对照曾过 191+39 focused；主代理高倍发现 C5 横段穿 R2.2 pin wall。guard 后显式 0 候选、自动回 U 线，当前 2 failed, 6 passed。下一步新增通用合法首段方向/横向行，不得删除 guard。见 [717G 报告](../evidence/717g_draw/REPORT.md)。

**717H 拒绝 70 外轴并保持停止态**：70 单位远座位违反 `FLAG_LEAD_LIMIT=60`，已撤回，生产恢复 `9148DD9B…AC4BFD`。≤60 单行、fits 与五腿搜索均无解；主代理上限/pin-wall 3 passed，合并聚焦 2 failed, 23 passed。下一步做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排。见 [717H 报告](../evidence/717h_draw/REPORT.md)。

**717I 局部座位重排通过，717G/F 红项转绿**：拒因驱动 branch 件沿行轴外移，完整 build/gate 与墙钟预算复用。C5 左移 10，自动/显式均 1 候选，近端旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。后续转向未见拓扑与声明扰动，不以参考模板冒充泛化。见 [717I 报告](../evidence/717i_draw/REPORT.md)。

**717J 机制对照完成**：逆向支持关系推导、首次适配、成功登记和局部回退，未证明全局联合求解或文字进入碰撞。Boardwise 补真实文字包络、独立 readability、逐脚和审计回退。717K 预注册非 MCU R/C 四输入，验预约因果、字形宽度、三成员标签与 P44，拒绝图片相似度指标。见 [机制对照](../evidence/717j_draw/MECHANISM-MAP.md) 与 [试验预注册](../evidence/717j_draw/NEXT-EXPERIMENT.md)。

**717K-K6B HOST_OUT 单项通过，下一批 T3 native-off-carrier**：`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**，两类生产变异先红、恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批只处理 T3 在 `module_plan` 中 OUT 名字离载体的拒绝；K5 的 GND、支路、S-22、小蓝标和原生/全量未做。见 [K6B 主审](../evidence/717k_draw/K6B-MAIN-REVIEW.md)。

## 0.6.8 审查线开发重点（2026-12-14 规划）

[068Q 审查质量与可复现性](review_quality_068.md) 从覆盖矩阵和评测基线开始。以下顺序用于分批派单，现有[产品安规专题](review_safety_068.md)按原计划推进。

| 顺序 | 工作 | 下一步所需证据 |
|---|---|---|
| 1 | Q1 列出应审对象与检查项，Q3 在改动前固定标注样本并测基线 | 可核对的分母、已知缺陷与例外、现有公开入口的原始结果 |
| 2 | Q2 将高价值检查接入常规流程，Q4 按已确认的项目范围复用设计意图和免审决定 | 正反例、同输入复跑差异、跨会话与跨项目对照 |
| 3 | Q5 从同一份结果生成报告首页，Q3 用留出样本复验 | 一分钟读报记录、误报与漏报、覆盖缺口、耗时和资源消耗对比 |

## 当前主攻（2026-11-24：566–579 修复集成在途）

- **566–578 的 14 条 reproduced 已逐批修复并独立复验**：569 标题栏、570 空页、571 页面锁、572/573/574 量化/合线/census、575 文本、576 empty-legacy、577 实时写闸、578 删页回读；579 另关闭 575 引入的内置 sum 舍入回归。每批任务书与 `evidence/<批号>/PARENT-ACCEPTANCE.md` 已落，Connector **900 passed + typecheck**；DSH **218 passed / 1 skipped** + typecheck/build；Rust fmt/clippy/test 通过（**177 passed / 4 ignored**）；最终全量 Python **12343 passed / 26 skipped / 2 xfailed / 9 failed**，9 条与 564 既有失败逐名一致，没有本批新增红项；不写成全仓全绿、已提交或已发布。

## 历史主攻（2026-11-17：548P138 机制通过/整图未通过；P142/P143/P144 未提交、P145 规划）

- **548P138 当前点（2026-11-17）**：3V3 联合座位经一次 cheapest 单脚 seed 反馈通过真实首次
  plans（chain=5、expansions=6、聚焦 77 passed），完整候选首拒前移为 C3.2/BUZZ；**整图未通过**。
  `drawcompiler=24f13da5…`、`placement=f550f6ea…`，HEAD `3d4a0d5e`，混合工作树保留。
  证据 `evidence/548P138/README.md`。
- **548P142/P143 机制通过、未提交（2026-11-17）**：detour+foreign使C3.2/BUZZ与3V3联合成立，
  多成员网不可裁决使完整543i恢复9 passed；P142回归3 passed，P143/P141合计18 passed。
  drawcompiler `87f82009…cd5473`，placement `0674eb38…96bb82`，证据 `evidence/548P143/README.md`。
- **548P144 固定glyph场景通过、未提交（2026-11-17）**：固定terminal glyph纳入port-columns的
  scene.solids/bodies，C1.2消失；新测试3 passed、两项变异，drawcompiler `976a4c2c…b2ea`。
- **548P145 下一缺口（规划，未实施）**：只查U1.18 local-label exception与LED2_K/LCD_SCK回放冲突，
  任务书 `tasks/548p145_u18_label_replay.md`。禁止删除名称、移动固定terminal、扩reach/GAP/预算/页框或恢复P124实验；
  只有真实 `ok=True` 才做逐脚/渲染/视觉。
- **548P140 已由用户落地**：`cb44c2e` 一次性提交历史绘制批次，`4271fea` 完成0.6.2发布准备；
  原六批不重复执行。提交前集成13红转入后续小批，任务书 `tasks/548p140_draw_history_commits.md` §7。
- **548P141 DSR修复（已随 `c80eb2c` 落地）**：placement任一端点无origin即不可平移修复，基线3红/修复3过、
  两项变异、聚焦69 passed，SHA `752ef006…3f11`；543i后续CTS脚侧拒绝及其他红项分批，
  任务书 `tasks/548p141_net_endpoint_repair.md`。

- **548J 当前停止点（2026-11-13）**：A `serviceGroups` 合同、页面切片与两项变异已验收；B1目标测试
  22 passed、交接组合233 passed/1 skipped，但当前合成图有CFG_A/PWR大回环，主代理视觉拒收，独立builder
  不再续写。最近脚端子行等实验未形成正例，真实WiFi未消费，B1真机/独立变异/全量四线未做。
  当前 `drawcompiler=11b2b3b9…`（B1前058a3032…），工作树混合未提交；P44人工页/P42/P43/Board2不动，
  P45空白，daemon已停。**下一批不是自动接续，先由岳裁保留人工页/批准清理/重设计**；权威交接
  `evidence/548J/HANDOFF.md`，任务书 `tasks/548j_pullup_joint_seats.md`。
- **已收口、不进后续清理或重设计批**：P43 automatic 单岛真机（`saved_unverified`，DRC开放项另记）、
  T1强制topology三岛、F1A LED分压链族、H3–H6/P1宿主绑定与端口列。较早基线
  `drawcompiler=058a3032…`、`drawapply=f713895f…`、`placement=326d96e9…`、`voltage_divider=2f67af65…`。
- **另行排期（不夹带）**：①`pagepacking` unsat 分支回填 `nodes` 的报数口径修复（单文件、单批、
  带负例，不动判据/gap/max_nodes）；②整页成立后才谈548E真机（单独真机合同，P43不代替）；
  ③547G仍是**独立暂停**的agent-adjusted收口，不因P43/P44关闭。
- **回归边界**：548D较早全量 **10973 passed / 26 skipped / 1 xfailed / 1 failed / 1 warning**
  （唯一红为既有panel路由次数）；Connector 740、DSH 137/1、Rust 177/4 是当时的读数，**不是当前B1全量**。
  当前只复跑交接组合233 passed/1 skipped，命令见 `evidence/548J/HANDOFF.md` §7。

- **547S 098 scene08基线修复（2026-11-11）**：岳指出绘制线全量仅115/116两条failed；逐commit证明
  547S统一支路网尺的合法拒因变化，场景不产图、localSeats无影响。保留pre_547s旧版后依法重钉114基线
  与116 hash，生产未改。主代理相关四文件 **93 passed**，变异先红并cp/hash恢复。证据
  `evidence/548D/scene08-baseline-repair.md`。最终全量 **10775 passed / 26 skipped / 1 xfailed /
  0 failed / 0 errors**，两条目标测试均消失，绘制线全绿（另有1条既有编码警告）。

- **548D3C1 MCU本地供电/BOOT0/GND（2026-11-11，离线三关通过）**：岳明确先修MCU、右侧标签后置。
  serviceLayout.localSeats=true显式启用服务支路，C1/R1联合落座，BOOT0直连，3V3/GND本地旗取代外框；主代理亲看定稿
  MCU/三岛SVG通过本地结构，C1六文件 **126 passed**，两项变异先红恢复。第一轮全量158 failed/22 errors
  暴露误用旧serviceLayout，C2以默认关闭的localSeats子键恢复；旧失败族81 passed、本批六文件129 passed。
  旧panelGroups逐候选兼容、CH34 pinned不变。下一步才处理右侧标签、真实整页与强制topology，不进入548E。
  证据 `evidence/548D/service-seat/mcu-local/final-c1.md` 与 `compat-local-seats.md`。最终全量
  **岳复验绘制线全量2 failed**；本 agent混合工作区全量 **10702 passed / 25 skipped / 1 xfailed /
  16 failed / 1 warning**，含其他线未提交改动与既有环境项，不能全归绘制线，不称全绿；最终源码变异6红后cp恢复15 passed，hash一致。

- **548D3B7 KEY/LED独立岛（2026-11-11，离线三关通过）**：岳明确两功能可独立成岛。共同power coreless
  bank、return侧向驱动的纵向支路与全组旗桩联合选档已接生产；三岛automatic compile、页闸、逐脚通过，
  LED/KEY独立岛渲染由主代理签收，缺省行为与CH34 pinned不变。**当前只与岳共同规划MCU整页边界名/布局和
  强制topology，不重开LED/KEY，不进入548E**。最终证据 `evidence/548D/service-seat/semantic-islands-final.md`。

- **548A 语义窄门：完整 N≥3 面板支路出口通过（2026-11-08，限已测电路族；A-R 补齐灯/蜂鸣器）**：上一轮坐标窄门已回退；本批按证书 §7 补
  G9「同宿主同回流支路组」——同一宿主、同一 other 网、两脚件、组 ≥3 才改行向体位，只读
  网表拓扑与符号脚数，不调坐标阈值/权重。547A 命中 8/9，`--runxfail` 2 passed、出现
  `[XPASS(strict)]` 后摘标（断言未动）2 passed；4 个负控（`201b`×2、`119`、`120`、`534`）
  gate 开/关均 **74 passed / 2 skipped**。邻域 3 条红为工作树既有（gate 关同红），
  `test_547_named_pin_plan` 4 个 error 仍是沙箱 `os.scandir`。**548A 完整 N≥3 面板支路出口通过（限已测电路族，A-R 已补灯/蜂鸣器），仍未跑真机/
  未落画布、不记自动整页**；548B 串联语义不属本批。

- **548C 扰动与组合部分通过（2026-11-08）**：固定 547A 电气夹具，只换表面；A 同功能换符号
  4/4、C 长网名 2/2、D 允许姿态 2/2 过；B 长位号/长值行 0/3 被结构化拒绝（**过拟合**）；
  E 2–3 岛组合 0/2，卡在 mcu 的 GND 7 脚被画成 4 节点。CH343/CH340 既有 pinned 几何前后
  逐字节 identical。未跑真机/未落画布；证据 `evidence/548C/`。
- **548C2 多岛共享电源网统一未通过（2026-11-08，批次前提被证伪）**：E2/E3 的 `layout-unsat/modules[mcu]`
  与岛数无关——547A 自己的 mcu 在 `gndClustering.radius=100` 下**同样** 4 节点失败，它的绿来自出厂测试
  不传预算。真缺口三层：模块层拆分地零命名陈述、页面端口用裸成员名查按脚号建的 `_pin_points`、页面
  label 兜底压住 `texts[7] 'LED'` 且 `segments[20]` 竖命名。「不拆」已被反证（GND 母线横穿 `parts[U1]`）。
  生产代码零改动；4 负控 74 passed / 2 skipped、547A 2 passed、CH34 pinned 逐字节不变。
  **2026-11-08 岳已裁定：禁网络标签、允许库内旗标**；落地由 C7/C7A/C7B（三次未通过）另批。证据 `evidence/548C2/`。

- **0.6.0 四个功能门槛均已完成**：① `200A/200B/200C` 随 `d2130b7` 入库；
  ② 542 P0 反激整页三关、岳人眼和关闭重开验收通过；③ `527D3` 已落；
  ④ `527D2` 已落。早期诊断和失败读数保留在任务书中，不再当作当前进度。
- **本版追加内容**：540 平台准备、CH343 示例、V4 首批单 PCB 工作流，以及 #89 稳压器/FB
  同网测量与证据披露修复。V4 归档的**多 PCB 逐板**已在工作树完成（038P，未提交，
  `test V4` 两个空板对账），多文件合流守卫（038P1，未提交）也已落：同名库**相同副本允许**、
  **分歧拒绝**、**重复 PCB 拒绝**、无 uuid 板按文件名命名；**真实多板 + 库工程、真实 PCB 位图
  和部分样本语义**仍是公开边界（守卫目前只有合成证据）。
- **本版验收已完成**：全量测试、真机、三件发布件与保密闸分别记录；服务端哈希在 Release
  上传后回读。不用旧批次的绿读数替代本版，不把 `incomplete/partial` 写成板级通过。
- **0.6.x**：绘制算法与 Rust strangler 并行；`041` 跨板网络、V4 后续样本与真实多板 + 库工程按任务书
  分批；`R4 stub` 仍冻结，未经岳裁不复活。算法与迁移不同批，shared/全量/真机串行。
- **非阻塞**：R6 的 `L2b`/`L2c`；`529` 去耦分类空白带；`527C2` 跨视图 note 按几何分两句。
- **存量打磨**：岳跑测试用例 → 反馈 → 修复，循环。
- **543J 并联去耦双端共旗返修（2026-11-05 工作树）**：岳发现 P36 的 +5V 共旗而
  GND 不共旗；根因是所有 branch 的 other_net 被写死 `SHARE_ALONE`，未进入距离判断。
  现仅同一 owner/shared_net/other_net 的并联支路开放回流端共簇，CC 等异信号端仍独立。
  新页 **P37=`6087631c7d711217`**：C5/C6 的 GND 合法绕行距离 90≤100，共一面旗；
  19 旗、lint 0E/0W/0I、网表分区与几何逐脚均 55/55+3 NC、逐岛视觉通过。旧 P36 已删，
  Board2 仅 P1；DRC 仅规格 NC 与库属性 WARN。聚焦 **43 passed**，两处变异均先红后
  字节还原。首轮全量另抓到一个 native 哈希合同钉；对照证明非 native 两页不变，
  合同测试 **21 passed**、主代理原失败用例复跑通过。最终全量 **9390 passed /
  25 skipped / 2 既有环境红**；connector 576、dsh 129+1、Rust 111+4、draw smoke
  与 doc-claims 39 均过。证据 `evidence/543j/`。不做 git 写，持久化未重开验证，
  第二拓扑未做。
- **543K/L 成对姿态、文字与 D± 等长（2026-11-05 工作树）**：岳指出 P37 的 USB
  电阻竖放、B6/B7=60/55。现信号型成对二端支路横向且 shared pin 朝宿主，成对文字
  联合选同侧；两网 localLabelObligation 按几何配对、共同长度同时验两脚。新页
  **P38=`0ec4dc022ef38563`**：R7/R8 横向且文字都在左，CC 各130直连，D± 为
  **40/40、60/60、40/40**；C9/C10 共地、R7/R8 独立地旗，USB 去耦竖直和 CH343
  横向未回退。19 旗、lint 0E/0W/0I、两种逐脚均55/55+3 NC、逐岛视觉通过；旧 P37
  已删，Board2 仅 P1；DRC 仅规格 NC 与库属性 WARN。子代理聚焦 29+30、主代理
  8+10、两处主代理变异均先红后字节还原。543M 首轮全量暴露 auto/V45 兼容回归，
  已补 `stub=straight` 门；auto 与 V45 恢复，P38 重编译逐字节不变。子代理聚焦71、
  主代理35、auto 门独立变异先红后还原。最终全量 **9496 passed / 25 skipped /
  2 既有环境红**；connector 576、dsh 129+1、Rust 111+4、draw smoke 与 doc-claims 39
  均过，证据 `evidence/543kl/`。不做 git 写，持久化未重开验证，第二拓扑未做。
- **543G/N/H 第二拓扑与旧账核销（已随 `44901da` 提交）**：P38 已由543N完成
  关闭重开，**saved_verified**。第二拓扑CH340落 **P39=`62e4828acc56a307`**，
  12器件/36计划导线/17旗，lint 0E/0W/0I，独立逐脚 **45/45+15/15NC=60/60**，
  宿主逐岛视觉通过；P38与Board2 P1保留。通用能力补齐信号支路非去耦判定、
  完整flow阅读列、branchOrder消费与振荡bay，未读参考坐标。证据 `evidence/543g/`、
  `evidence/543n/`。P39持久化未重开验证。最终全量 **9962 passed / 25 skipped /
  14 failed**：12条其他agent货架漂移+2条既有Windows环境红，本批6条回归已全修。
  connector 576、dsh 129+1、Rust、draw smoke、CLI合同与仓库卫生均过。
- **201G/515A/201C/201D核销**：201G当前规格1候选、13条软披露和SEC_12V旗位已钉；
  515A六项旧洞有防回归，旗位预留与页框归属两项已修并变异验证；201C/201D经当前
  实验裁决**不复活**（目标缺陷不可复现、旧patch不可应用、201D前提未满足）。
  证据 `evidence/543h/`、`.tmp_543h_201cd/`。交叉与same-statement指标是独立后续项。
- **547 复杂 MCU 实测未通过（2026-11-07）**：SmartMedicineBox 固件约束逻辑重绘形成
  30件/31网/5NC/8岛完整规格，全页0候选；N>=3重复shunt的共享网/座位/回流联合缺口与
  二件串联支路缺口未关闭。三轮窄修复均无交付并还原生产代码，547C2与真机547B未开。
  复现测试1 passed/1 strict xfailed；任务 `tasks/547_smart_medicine_box.md`，证据 `evidence/547/`。
- **547S 已通过、547D 暂停待续（2026-11-07）**：signal→非GND→GND 统一座位/关系尺/修复/lane，
  主代理87 passed/1 strict xfailed，独立变异通过；整页仍0候选。auto 规格对照消除左列死墙，
  但暴露 LED2/LCD_SDA 标签走廊冲突，未改生产；547E 串联与自动线真机串跑未开。
- **547G 辅助整页 G1–G3 完成、G4 部分完成，当前暂停（2026-11-07）**：自动与 agent-adjusted
  分账，辅助线复用现有 LayoutPlan/ChangePlan、lint、逐脚与渲染入口。30件/31网/5NC/8岛辅助页已过
  离线双层页面闸、独立逐脚/NC 与逐岛视觉；真机 profiles 18 份/122 条记录；test V4 / P41 apply
  30件/95线/57旗、write.calls=242 未 force，位号由实时池分配；主代理 lint 0E/0W/13I（12 条旗标
  方向 INFO 保留，`sch.modify_primitive` 不支持 netflag），宿主网表 30/30+31/31+5/5+0短路。
  DRC 0 error/200 warn `passed=false`，**不得称通过**；持久化仅 `saved_unverified`。剩余：岳手动
  关闭重开 test V4 后只读比对、完整四线/卫生检查与最终复验；本批未跑四线。辅助成果不关闭 547D/E，
  不是自动整页、不可直接投板。547F 命名脚修复已验收（仅聚焦 197 passed/1 strict xfailed + 变异）
  但未提交。详见 `tasks/547_smart_medicine_box.md` §547G，证据 `evidence/547/g4/`。
- **548 自动绘制能力阶梯（2026-11-08；不绑定 0.6.1）**：**A 完整 N≥3 面板支路出口通过（限已测电路族；A-R 补齐灯/蜂鸣器）**（语义窄门 G1–G9，547A
  `--runxfail` 2 passed，4 负控 gate 开/关 74 passed / 2 skipped）；**B 已由岳全部按推荐并由
  B1–B3 落地（数据合同 / 跨文档校验 / 串联几何，见下方三条）**；**C 部分通过**（A/C/D 8/11 单岛变体过、B 0/3 长文本过拟合、
  E 0/2 组合未打通）；**C2 批次前提被证伪**（mcu 的 4 节点与岛数无关，生产代码零改动）；**C3 的
  ②③④ 已落**（成员名过 `_profile_pin_ruler` 解析成脚号、页 label 改画自有水平承载杆、④ strict
  xfail 钉覆盖洞；只改 `pagecompiler.py`；① 已裁禁标签旗入库、C7 三次未通过，一行未碰）；**C4 的 B1 落、B2/B3 未落**（只改
  `drawcompiler.py`，闸点名的 `texts × labels` 相撞才补墙重建 ≤4 轮、无碰撞 0 轮 ⇒ 零移动）；
  **R 只补测试与文档、无生产改动**：聚焦 85 passed / 2 skipped / 1 xfailed，两次独立变异（C3
  `preferred` 改错 → 1 failed/4 passed/1 xfailed、C4 `TEXT_LABEL_REPAIR_ROUNDS=0` → 3 failed/1 passed）
  恢复后哈希 `975e6b1c…`/`9c4e5264…`。索引与停止条件见 `tasks/548_drawing_capability_ladder.md`
  §5–§18（§17 为 548A-R/548B3-R 验收缺口复审，两项已关闭、第二轮全量 16 failed / 10130 passed、0 errors、added=[]、removed=[]；§18 为 548D1/D2/D2R——D2 两版均未通过、生产净零改动），证据 `evidence/548A/`、`548B/`、`548B1/`–`548B3/`、`548C/`、`548C2/`、`548C3/`、`548C4/`、`548R/`、`548C5/`–`548C7B/`。
- **548D3（2026-11-09，局部推进，未闭环）**：base MCU 的原 7 条 xfail 已真实通过后摘除；WiFi
  单岛通过机器、逐脚与主代理放大目检；连续旗引线、页/岛 `PWR-+3V3` 回退和局部文字修复保留，
  CH34 `allMatch=true`。强制 topology 仍 0 候选；整页需要 **1694.75×1009**，放不进 1170×825，
  MCU/整页视觉未签。未接消费者的 corridor binder 不算已交付能力。未调预算/排名或放大图幅，
  548E/547G 继续暂停，未做 git 写。当前交接与复验状态见 `evidence/548D/HANDOFF.md`。
  第二轮全量 **10261 passed / 25 skipped / 1 xfailed / 16 failed**，新增7条兼容回归已消除，
  余16条与既有名单一致，不称全绿；connector 576+typecheck、DSH 137/1+typecheck/build、
  Rust 111/4+fmt/clippy通过，三项独立变异均先红并cp/hash恢复。
- **548D3X（2026-11-10，通用页级 compact 小批通过；548D 未闭环）**：普通岛框最小净距仍 40，
  当前 MCU/WiFi 真实框仅靠 packing 放不进 1170×825。默认关闭的 compact 声明、有限二维 packer、
  端口定点回放、attach/mainPath 与旧网格回退已接生产；主代理聚焦 **215 passed / 1 skipped**。
  固定页compact与attach-bottom各6变体、0候选。panelGroups的数据、电气/切片与placement已推进：
  base/topology均真实2×2，默认near=300，host逃逸/spread预留/重绑与hard面积梯度均落地；
  主代理两项有效变异恢复，最终组合 **224 passed**。最小fixture随后 `dc.compile` **ok=True /
  hard=0**，但主代理亲看最新渲染：2×2成立、GND外框仍在，**9交叉31弯，视觉拒收**。
  per-pin无座、聚簇与seat回放不一致、簇内短接出现5簇3座，seat-first需要新合同，目标在本轮
  **blocked**。后续A新建seat-first合同，B接受 `agent-adjusted`，不得冒称automatic。
  真实整页与本轮全量四线未做，548E/547G继续暂停，未做git写。证据 `evidence/548D/page-layout/`。
- **548D3S7/B3（2026-11-10，生产候选已出、视觉未过）**：ServiceSeat与path-first生产已接，
  `dc.compile` ok=True / hard0，3V3六枚、GND五枚，LED2真实fallback；两项变异先红恢复、CH34 MATCH。
  主代理亲看 `service-seat/path-first-final.svg`：LED1长1220、全页4交叉，视觉拒收。下一批只处理LED
  信号走廊与标签/布局共同约束；真实MCU/整页未验收。提交前全量pytest
  **10628 passed / 25 skipped / 1 xfailed / 16 failed**（均既有），connector 608、DSH 137/1、
  Rust 111/4通过，不称全绿；548E/547G继续暂停，提交前未做git写。证据
  `evidence/548D/service-seat/` 与 `evidence/548D/HANDOFF.md`。
  547G 的暂停收口另算，辅助页不抵扣自动能力。**完整四线已执行**：pytest **10022 passed /
  25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**；16条均非548R新红（12条既有
  货架/分类漂移、2条既有115/116、2条Windows环境），connector 576+typecheck、DSH 137/1+
  typecheck/build、Rust 111/4+fmt/clippy均通过；仓库卫生exit 0，不称全绿。
- **548C5 B2 文字宽度节距（2026-11-08，未通过，生产已还原）**：统一加距与逐件外推均使
  MCU 单列分支超过二维 `near_limit=300`，不是所有布局无解。主代理聚焦 **87 passed /
  2 skipped / 2 xfailed**；connector/DSH/Rust 通过；完整 pytest **10024 passed / 25 skipped /
  2 xfailed / 16 failed / 1 warning、0 errors**，失败节点与 548R 相同、无本批新增。
  注入二维座位的探针经主代理复核为两个候选、hard=0、26 网连通、0 短路，非自动生成能力。
  下一步实现同岛二维座位的闭式生成规则，不默认折行、拆岛或放宽 near。证据 `evidence/548C5/`。
- **548C6 同岛二维支路座位（2026-11-08，离线三关已过；548C6R已收口）**：B2 由生产救援轮自动
  生成 1 候选 `814ed66f…`、hard=0、26网各一节点、0短路、全文完整；C5 strict xfail 已摘为
  3 passed，C6 为12 passed。主代理聚焦 **120 passed / 2 skipped / 1 xfailed**（四负控74/2）、
  CH34 pinned不变，两项变异均先红并cp字节恢复，最终生产渲染逐区目检通过。548B 合同已由 B1–B3
  落地（见下方三条）；B3/548C2① 已由岳 2026-11-08 裁定禁网络标签、允许库内旗标（C7/C7A/C7B
  三次未通过、另批）。多岛与 548D 自动整页、548E 真机前提仍未具备；547G 继续暂停。证据 `evidence/548C6/`。
- **548C6R 绕针后 leg+tail 最终复核（2026-11-08，已通过）**：tail 远端跨网针重合经主代理
  复现后，生产用同一 `_foreign_pins_on_run` 尺在 dodge 后复核两段，残留即整组回退。C6 **13 passed**，
  主代理聚焦 **121 passed / 2 skipped / 1 xfailed**；B2几何/渲染、leg对照、CH34 pinned不变，
  最终复核变异先红并cp恢复。最终全量 **10038 passed / 25 skipped / 1 xfailed / 16 failed /
  1 warning、0 errors**，与548R及第一轮均无新增红；connector/DSH/Rust通过，不称全绿。
  后续仍只剩 B3/548C2① 的落地（岳已裁禁网络标签、旗标入库，C7/C7A/C7B 三次未通过、另批）
  与未具备前提的多岛/548D/E。证据 `evidence/548C6R/`。
- **548C7/C7A/C7B（2026-11-08，未通过，生产零改动）**：岳裁定禁网络标签、旗标可入库；
  三次路径均未出候选，主代理负证据7 passed。后续聚簇与预留/布线契约另批，C3 xfail未摘。
- **548B1 seriesBranches 数据合同（2026-11-08，通过；完整四线已跑）**：岳全部按推荐；
  新测试41 passed、主代理聚焦369/2、旧摘要与CH34 pinned不变、两项变异恢复。完整 pytest
  **10086 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**，16条均既有
  （12条货架/分类漂移、2条115/116、2条Windows环境）；connector 576+typecheck、DSH 137/1+
  typecheck/build、Rust 111/4+fmt/clippy，不称全绿。证据 `evidence/548B1/`。
- **548B2 跨文档校验与页面切片（2026-11-08，通过；本批不做几何；完整四线已跑）**：V1–V8与
  两个消费者前红24/2转26 passed，主代理聚焦423/2，V6与切片变异恢复；CH34 pinned不变。
  完整 pytest **10112 passed / 25 skipped / 1 xfailed / 16 failed / 1 warning、0 errors**
  （同16条既有），connector/DSH/Rust通过。几何属548B3，不称548B完成。证据 `evidence/548B2/`。
- **548B3 串联几何与独立语法检查（2026-11-08，正例 + 不可落座负例通过，禁止静默回退已落地；完整四线已跑）**：每条声明注入
  两件 `RelativeConstraint`，`compile` 与 `check_grammar` 共用 `_with_series_arms`；座位按文档既有
  axis/progress 与真实引脚，几何 宿主→parts[0]→middleNet→parts[1]→终端，pitch 取原布局
  中心距，非GND终端旗挂臂尾真实脚；未声明/[]不变、不自动识别。生产只改 `drawcompiler.py`
  （最终 `d9ba64ab…`），前红10/4→14 passed，主代理聚焦232 passed/2 skipped；高边`9917b0b3cda9…`、
  低边`5eea1a442ce7…`各3候选、六点单调、middle一段10单位，CH34 pinned MATCH。**三项变异均完成：
  第三项先暴露⑤b覆盖洞、测试加强后才复红**；恢复点当时为`2cc92fc0…`，其后520b2兼容修复
  （`getattr` 默认空元组）得到最终hash。第一轮全量 **18 failed / 10124 passed / 25 skipped /
  1 xfailed**，既有16条外2条新红为520b2两条（SimpleNamespace 无 `series_branches` →
  AttributeError），修后 520b2+B3 **21 passed**，测试未改。主代理亲看渲染两件竖直直链、R在
  LED前、中点短、终端旗在臂尾。不跑真机、不落画布、不称 lint 宿主 DRC 或自动整页；
  第二轮最终 **16 failed / 10126 passed / 25 skipped / 1 xfailed、0 errors**（`full-pytest-final.log`，
  与548B2基线比较 added=[]、removed=[]，16条均既有，不称全绿）。证据 `evidence/548B3/`。
- **审查线测试反馈（2026-11-04）**：544P 堵住 DSH `commandLine` 凭据泄露；
  544 修 checkup/arch 写盘异常，545 加同目录 OS 互斥与串行 rerun 提示。主代理邻域
  **226 passed**；connector **576 passed** + typecheck；DSH **129 passed / 1 skipped** +
  typecheck/build；Rust **111 passed / 4 ignored** + fmt/clippy；文档/同步哨兵 **57 passed**。
  全量两轮均 **9301 passed**：首轮 25 skipped / 1 个 MSYS `0xC0000022`，次轮 23 skipped /
  3 个过滤 `sh` 后的钩链环境失败。**没有业务回归红，但也不记为全量全绿**；按纪律不跑第三轮。
  在线 C 组 9 条与真实 500+ 器件样本仍未覆盖。任务书 `tasks/544_checkup_output_errors.md`、
  `tasks/545_checkup_output_lock.md`。

## 038Q 原生 CBB（独立方向，2026-11-03 起）

- **11-11：Q1–Q4 支撑批已完成各自范围**：库只读 `lib.cbb.search/get`、上游候选归一化、
  符号文件只读通路、单符号 elibz2 profile；AMS1117 单符号身份/几何已核对。任务书分别为
  `tasks/038q1_cbb_readonly_inventory.md` 至 `tasks/038q4_elibz2_symbol_profile.md`。
  四模块仍 candidate/unverified/notForDrawCompile，其余器件身份未齐。
- **11-12：Q5 已完成 AMS1117 三个电容的真实身份与 elibz2 profile**（C1525/C440198/C45783）。
  三份容器独立解析、确定性复跑和 Q4 邻域 37 passed；两颗 0805 的 footprint UUID 相同但 symbol
  UUID 不同，未共用 profile。C45783 与旧 C0805 实测逐脚 number/tip 相同，body/length 差异保留。
  AMS 的 U.VOUT*、焊盘和其他模块身份仍未关闭，任务书 `tasks/038q5_ams_passive_profiles.md`。
- **11-12：Q6 已接通封装文件只读通路并取得真实 PAD 证据**。离线 Connector 691、Python 192；
  AMS1117 封装 PAD 1/2/3/4 全部读出，PAD 4=e11、顶层 RECT、无孔。现有 datasheet 的
  `TAB IS OUTPUT` 经坐标与主代理看图均属于 TO-252，不是 SOT-223；因此内部同网**未证实**，
  `U.VOUT*` 保持未展开，不用经验补证据。任务书 `tasks/038q6_footprint_file_read.md`。
- **11-12：Q7 已完成 SY8089 双身份与双 SymbolProfile**。C479074/C78988 的 device/symbol/
  footprint 均不同，输入范围、频率、温度、静态电流和 datasheet 也不同；可互换性未证实。
  两份真实 5 脚映射均为 1=EN、2=GND、3=LX、4=IN、5=FB，但 body/tip/geometry hash 不同，
  不共用 profile。身份 204/204、Q4 reader 37 passed，任务书 `tasks/038q7_sy8089_identity_profiles.md`。
- **11-12：Q8 受管 symbol book 已落地**。`blocklib/symbols/{profiles.json,index.json}` 收编六份
  真实 profile 与身份来源；`tools/check_symbol_book.py` 在 clean checkout 重算 loader、来源、
  身份绑定及全部哈希，不依赖 outputs。Q8 38 passed、主代理组合 105 passed，畸形 ref/重复/
  路径/哈希/合并负例均覆盖。仍是 candidate book，不接 compile；任务书 `tasks/038q8_symbol_book.md`。
- **11-12：Q9 剩余身份集中采集完成**。改为按窗口/交付层分批：39 次元数据只读约56秒，
  一次候选部署读取13份符号/profile约9.4秒、一次回滚；不再逐颗部署。book 现有19份 profile、
  覆盖四个候选全部19个唯一 device UUID；主代理97 passed、Q8自身39 passed，validator exit0。
  CH340 的 DTR#/RTS#、Type-C EP与复合编号只作事实保留，通配脚未裁。任务书
  `tasks/038q9_remaining_identity_sweep.md`。
- **11-12：Q10 真实 symbolRef 已落地，Q11 首个离线试点视觉拒收**。SY8089 block 按 opt-in
  绑定七个真实符号，identityStatus=bound；Rust core 41、主代理 Python 105。Q11 编译3候选、
  6/6逐脚一致，但 ic-periphery 未绑定 C_HF/C_OUT/L/R_FBT，且电源/地缺旗标；主代理亲看
  `cand1.svg` 判一眼不像 Buck，**机器过、视觉拒**，不 apply、不晋升。绘制线缺口见
  `tasks/038q11a_buck_grammar_gap.md`，CBB 不改 grammar。
- **11-12：Q12 CH340C 显式电气脚位合同完成**。五组通配由 curation 显式映射成12个物理脚，
  Type-C 复合脚号保持原子，CH340 七 part 绑定真实 symbolRef；U.7 是唯一 NC，其余未声明脚
  与 SBU 进 unstatedPins，connected/NC/unstated 全脚互斥覆盖。Rust core 56、主代理 Python 125、
  子代理邻域189全绿；生成幂等、两处变异通过。CH340 仍 candidate/notForDrawCompile/draft；
  EP 与 GND 的厂家依据未关闭，不做绘制或原生块声明。任务书
  `tasks/038q12_ch340c_electrical_contract.md`。
- **11-12：Q13 CH340 离线试点机器过、视觉拒**。两岛4候选 hard=0、11/11网及NC一致、四负例
  均被抓，主代理 Python 24；但首候选长自动网名重复压字、无电源/地旗、D_ESD未绑定，主代理
  亲看后拒收。**Q11/Q13 及 Q11A/Q13A 的 CBB 绘制相关工作已由岳裁定搁置**：保留现有证据，
  不再推进内部网语义命名、多脚ESD/短载体或旗标，不 plan/apply、不晋升。
  任务书 `tasks/038q13_ch340c_offline_pilot.md`，缺口 `tasks/038q13a_ch340_presentation_gaps.md`。
- **11-12：提交前挖洞四项修复与四线验收完成**。补齐 portPins 未知 key、跨组重复物理脚、
  book/module LF fresh-clone 合同、catalog symbolRef 对拍；Rust core 58、Q8 46。最终完整 Python
  **10873 passed / 26 skipped / 1 xfailed / 1 warning**（534 的 GBK 子进程线程读警告，
  failures/errors=0），Connector **691** + typecheck，DSH **137/1** + build，Rust **177/4 ignored**
  + fmt/clippy。证据 `.tmp_038q14_final/`、`.tmp_038q14_accept/`；绘制项仍搁置。
- **原生 `block_symbol` 仍是样本驱动**：没有真实 CBB 样件就不开阶段 A，库搜索成功不等于
  原生块解析、放置或端口规则完成；**未承诺版本、未承诺发布日期**。
- shared / connector / 规则 / 真机各自单独成批，先读后写；`core/blocks.py` 的
  `BlockSymbol` 是绘图模板域，不是宿主原生块。type 17 仍只是线索，按实测证实或证伪。

## 待岳拍板（不排期就不动）

### 2026-10-19 已裁（四条，落地见 `tasks/528_060_gate.md`）

- **R4 → C**：先做 `update-connector --no-reload`（528A），stub 冻结到 0.6.x 之后。
- **191D → 数值不动**：`200 / 300 / 800 / 200` mil 保持；改立 `529` 分类空白带（2.2µF/4.7µF 落 unknown）。
- **绘图线磨清楚了才能发 0.6.0**：判据取 roadmap §4 的锚 + §8 三条区域级裁定（不新造判据）。
- **527D3 + 527D2 在 0.6.0 前完成**：从 0.6.x 规划升为 0.6.0 阻塞项。

### 2026-11-08 已裁并落账

- **548B 全部按推荐**：`seriesBranches` 数据合同已由548B1落地，41条新测试通过；548B2 跨文档
  校验（不做几何）与 548B3 正例 + 不可落座负例通过，「禁止静默回退」已落地；
  548D 仍不得用 LED 直连或 agent 坐标冒充完整串联，自动整页需另行复验。
- **548C2① / B3 禁止网络标签、允许库内旗标**：C7/C7A/C7B三次路径均未出候选，
  生产零改动；剩余是聚簇与预留/布线契约，另派小批，不得恢复标签或放宽网表闸。

### 仍待裁

- 121 反激规划落图（10-06 暂停；绘图线 201E/进针/文字行之后才轮得到）
- R4 `stub` 是否复活（冻结到 0.6.x 之后再看；前置是**去工作电脑 `About…` 读一次宿主版本**——
  若那是 3.2.149，懒求值会让 stub 同样不生效，真该做的是升级宿主）
### 已结案（2026-10-19，527E）

- **两份过时 DRAFT 标注归档**：051 早有「已被 052 取代」横幅；088b-deltas 三条偏差已由岳 10-02 逐条裁定并随 followups 落账，本轮加归档横幅，只留作裁决原文。
- **189A1 不改**：`read_stackup.used_copper_layer_ids` 维持「文档声明口径」。改读 `effective_layer_ids` 会把通孔盘的内层带进 used 集，与 `test_125_pcb_measure.py::test_foc_main_board_used_layers` 的实读 `[1,2,16]`（岳 2026-10-07 亲裁值）冲突；裁决注释已在 `core/measure.py:321`。

## 540 平台准备与后续双主线（2026-10-31 复核）

| 工作 | 当前状态 | 证据 / 锁 |
|---|---|---|
| 540A/B 工作区与解耦 | 已落；142 模块/0 legacy、24 CLI 命令、DSH 10 工具；三入口与集成锁已建立 | `evidence/540/b-behavior-equivalence.md`；shared/CLI/bridge 改动走集成锁 |
| 540C Rust 平台 | 已落；最小 workspace、合同、fmt/clippy、显式语料与 5 case 双侧差分均已运行 | `evidence/540/c-acceptance.md`；不批量翻译、不全局安装 |
| 540 最终候选验收 | Python **8132 passed / 94 skipped / 5 xfailed / 0 failed**；其他门禁读数见证据 | **`evidence/540/candidate-regression.md`**；这是 540 历史候选读数，不替代 0.6.0 最终全量 |
| 540 真机追加验收 | 历史结论为 `conclusion=incomplete / delivery=partial`（0 器件 0 网络），不是板级通过 | `evidence/540/real-machine-instance-20261025-233933/25-final-report.md`；0.6.0 真机另验 |

- 审查线派单：`tasks/review-line.md`；绘制线派单：`tasks/draw-line.md`；shared 集成锁：
  `tasks/shared-platform.md`。两线可独立派小批，shared/全量/真机串行，算法与迁移不同批。
- 0.6.x：绘制算法与 Rust strangler 并行；新工具/引擎默认 Rust，旧工具垂直迁移。
- 0.7.0：Rust 接管全部受支持主流程，不是逐行翻译全部 Python；connector/DSH 薄适配可留 TS。

## 200 审查线收口（2026-10-31 复核）

| 项 | 当前状态 | 证据 |
|---|---|---|
| 200A 报告整合 | **已落 `d2130b7`** | `outputs/200a/report-integration-evidence.md` |
| 200B 高速 A1 | **已落 `d2130b7`** | `outputs/200b/evidence.md` |
| 200C 高速 A2/A3 | **已落 `d2130b7`** | `outputs/200c1/evidence.md`、`outputs/200c2/evidence.md` |

200 批历史集成读数 **8540 passed / 25 skipped / 2 failed** 与失败原文仍见
`outputs/200/acceptance.md`，不改写历史。当前 0.6.0 的最终全量、真机与发布件验收单独记录；
功能门槛已收口不等于发布件已经签发。

## 2026-11-14 绘制线四批（工作树未提交，未真机）

| 批次 | 内容 | 状态 | 证据 |
|---|---|---|---|
| 548K/548K-R | 名字桩带先于旗位预留（`labelPolicy.stubLaneReserve`，默认关闭） | 已落工作树；校准件开关前 `f4f1c58c…` + plan 拒绝，开关后 `plan ok=True` | `evidence/548K/README.md` |
| 548L | 两脚 wire 网直线走廊先预留（同一开关） | 已落；`wired route not found` 归零 | `evidence/548L/README.md` |
| 548M/548M2 | `railClustering` 轨旗聚簇（power+gnd）；3V3 旗舰 6→3、GND 变成 2 枚本地旗 | 已落；默认页 `8802d317cfae…` 仅指纹（不作验收；见 `docs/draw.md` §Baseline） | `evidence/548M/README.md` |
| 548N/548N2 | 组座位避开已预留开放端口房间 | N 未达成（净零）；N2 已并入主仓；三组真实页仍 `ok=False` | `evidence/548N/README.md`、`evidence/548N2/README.md` |

- 全量 pytest 最后一轮 **2 failed / 11070 passed / 22 skipped / 1 xfailed（26:55）**，两条红均既有
  （`test_548d_panel_base` 的 panel 路由次数、`test_193_secrecy_hooks` 的 Windows 环境）；connector 740、
  dsh-plugin 137/1、Rust 全过。**不称全绿。**
- 视觉：旗域已按岳 P44 判据同形，**仍未过视觉闸**（`ESP_RST` 绕行，根因是上拉离宿主脚 180/240/130 单位）。
  逐项差距见 `evidence/548M/p44-comparison.md`。
- 已裁（2026-11-14）：**选 (b)** —— 接受两组声明（R4/R5 右、R6 左、去耦另组），不解冻
  `test_548j_joint_seats.py` 的"跨侧组 = 具名拒绝"；独立 worktree `E:\boardwise-wt-548n`
  **保留为只读证据档案**（不是当前实现）。
