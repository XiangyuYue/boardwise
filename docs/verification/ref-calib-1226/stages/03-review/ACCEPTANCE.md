# Stage 03 与校准交付的主代理复验记录（ACCEPTANCE.md）

> **定位**：`docs/draw-development-process.md` §4.1 规定 02 执行方声明 `submitted`、03 独立验收者写 `acceptance.json`、主代理独立复验后写 `ACCEPTANCE.md`。
> **本文件验收范围**：仅针对 **Phase 0 丙校准实测的证据交付与报告真实性**是否完成闭环审查；**不为任何原理图签发 C1/C2/C3 三关产品验收通过**（双方宿主 Gate 2 重载 Protel2 与 Gate 3 原生渲染均未做，T11 全部保留「未证」）。

## 1. 两名独立 critic 交付与主代理复验结果

- **critic-a（03 视觉独立盲读，`stages/03-review/critic-a/`）**：`overallVerdict = needs_revision`（指报告视觉表述需小批修订，非否定校准工作本身；`hostNativeGate3Verified = false`）。交付 `visual-first-notes.md`、`blind-phase-receipt.json`、`post-unblind-review.md`、`acceptance.json`。主代理用 Node crypto 独立重算 `visual-first-notes.md` 的 SHA-256，与 `blind-phase-receipt.json.notesSha256` **完全一致**（未改动，`blindOrderProven=true`）——盲读在先、解封在后的顺序属实。
- **critic-b（03 机器读数与声明证伪，`stages/03-review/critic-b/`）**：`overallVerdict = confirmed_with_corrections`（CL01–CL12 中 confirmed 10、partially_confirmed 2（CL11 时间与落盘口径、CL12 目录容器状态），refuted 0；`hostGate2OrGate3VerifiedByThisBatch = false`）。交付 `verification-notes.md`、`acceptance.json`、`results_ref.json`、`results_bw_c2.json` 与复算脚本/环境快照。负控非恒绿获双重确认（NC2 17/17 + critic-b 独立断线注入 17/17）。
- **主代理对两条 critic 非 confirmed 项的独立核实**：
  - CL11：`c2_reference_edit_probes.json` 落盘第一次 `totalServeLifetimeS=4.276`、`readyElapsedS=2.233`、`ready=false`、`exitCode=1`；0.127s 来自第二次终端打印读数未另落 JSON。报告已按两笔证据分开改写，不把 0.127s 当两次落盘值。
  - CL12：critic-b 在自己 writeScope 内按任务书复跑 `gen` 生成的 `gen_repro/`（33 个 `.eprj3/.epcb2/.esch2` 容器）已由主代理用 PowerShell `Microsoft.VisualBasic.FileIO` `DeleteDirectory(..., SendToRecycleBin)` **送 Windows 回收站**（未直删；critic 的 `.py` 脚本原本就在 `critic-b/` 顶层未受影响）。复查整个 `docs/verification/ref-calib-1226/` **工程容器数为 0**。后续 git 暂存仍逐文件点名 `.json/.md/.py/.png`，绝不 `git add -A` 或整目录 `git add`。

## 2. 03 抓出的报告错误与主代理已落修正清单

1. 补齐 §2.1 漏掉的 5 行主表数据（`rows21Count=5` 机器核验通过）。
2. `topology search` 比例从误写的 `4/5` 改为实测 `3/5`（`ldo`、`mcu`、`opto_common` `notes` 含 `topology search was run`；`opto_iso` 6 变体构造、`flyback` 2 变体构造未走 topology search——flyback 虽构造成功仍 `grammar=15, min_text_gap=0`）。
3. `flyback build.py` 短接位置改写为实测共线重叠线段证据（`LINE` `(580,-150)-(540,-150)` 与 `(600,-150)-(560,-150)` 在 `x∈[560,580]` 重叠 20 单位，`C11.1` 只是 `check` 点名脚）。
4. 更正我先前「标签直贴脚所以位置无碍」的错误判断：补入 `LayoutPlan.labels` 电气锚点 `(x,y)` 与绘制文字框 `bbox` 分离实测（`VCC_5V` 差 124.0 单位、`SIG` 差 53.2 单位漂到 `AN` 线旁）导致的「机器判通、人眼读错网」实证。
5. 补入 critic-a 其它已核实视觉事实：离线 `svgpreview` 不画 pin 引线致灰块离本体 24–26px 观感（`verdict Pass` 不代表视觉连通）；参考软件渲染电源旗也呈蓝字故 S-16 判旗须看 `.esch2` 对象类型（`HVDC` 实为 3 旗 0 网标）；flyback stock 原副边 Q1 与 D3/C11 摆位穿插（P7.2 不符）视觉判废；`singleLabelNetNames` 补 `SEC_12V`；CL09 两次 `gen` 分开写；S-22 分母（有桩口径 vs 全声明脚口径）注明；`official_and_bw_gate1_on_reference.json` 空串 `lcPidSetUnchanged` 与 `insertPartAtFront` 占位 `null` 均已加显式注记指向有效证据。

## 3. 仍未验收项（硬红线，禁止因 03 复核通过而升格）

- 参考与 boardwise 的立创宿主「写入→保存→关闭并从磁盘重新加载→宿主 Protel2 逐脚→宿主原生 PNG + `draw lint`」：**未做、未验收**。
- 参考 `serve` `/api/edit/sch` 与 `SchOp` 局部修图：**受阻未证 `[U]`**；参考外部手改保留与加件零差分：**未达**。
- boardwise 活页 `agent-adjusted --evidence` C2 与 C3 `Finding→apply→重载→原规则消除` 真机闭环：**未做、未证**。
- 因此本文件结论仅写：**丙（Phase 0 无污染校准对照实测）作为交岳决策的证据包已完成独立审查与修正，可提交岳裁定 C1 初稿主路线（R-B / R-C）**；产品绘制三关验收结论为 **未验收（未证）**。
