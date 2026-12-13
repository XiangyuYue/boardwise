# P3a：LCEDA 官方通道大于 8 MiB 响应的传输与失败行为

## ① 前因后果

P1/P2 已完成 render 报告证据的离线、真实 CLI 与真实 DSH 闭环，但真实 `test V4` 当前 PNG
仅 148,377 B、归档 878,361 B，不能证明大于 8 MiB 的答复可以完整穿过生产传输链。用户于
2026-12-12 明确把此项定义为 P3a：验证官方通道的传输、截断披露、完整性与失败行为；未实测
前不声称支持。本批只处理该缺口，不夹带 P3b bridge 回退或 P4 的 701–706 集成。

现有 Python `subprocess_runner` 用 bytes + `communicate()` 全量捕获，`_record_transport` 保留
原文、SHA-256 与 bytes 的 Base64；DSH `runBoardwise` 则有不同的公开合同：文本 stdout 只留
16 KiB head + 16 KiB tail，同时报告总字节和截断标记，结构化结果必须从完整 JSON 文件读取。
两者不得混写成“所有通道都完整返回 stdout”或“官方 runner 会截断”。

## ② 当前树状态

- 主仓 `main` HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交；P1/P2、绘制线
  与他人改动共存。基线已存 `.tmp_lceda_review_render/p3p4/{head,status-short,diff-names}.txt`。
- `src/boardwise/lceda_cli.py` 的 `subprocess_runner` / `_record_transport` 是直接因果点；
  `dsh-plugin/src/cli.ts` 的 `BoundedCapture` 与 `src/transport.ts` 的文件回读是另一消费者。
- 开工必须重新记录本批文件 SHA-256，并用 `Copy-Item`/`cp` 备份到
  `.tmp_lceda_review_render/p3a/backup/`；禁止依靠 Git 恢复混合树。
- 默认假设是“补测试证明现有行为”，不是预定改生产。只有新测试在当前实现上得到可解释红，
  才允许最小生产修复；若全绿，不改生产源码。

## ③ 文件域与禁触清单

只允许按需新建/修改：

- `tests/test_lceda_cli_transport.py`，或新建 `tests/test_lceda_cli_large_response.py`；
- `dsh-plugin/tests/cli.spec.ts`，以及确需验证结构化文件回读时新建
  `dsh-plugin/tests/large-response.spec.ts`；
- 仅当上述新测试先证明生产缺陷时：`src/boardwise/lceda_cli.py`、
  `dsh-plugin/src/cli.ts`、`dsh-plugin/src/transport.ts` 及实际生成的对应 JS/声明；
- 本任务书、`.tmp_lceda_review_render/p3a/`、`evidence/lceda-cli-large-response/`。

禁触：bridge/connector/daemon、rules/parser/model、report/verdict、701–706 文件、draw 全部文件、
fixtures、依赖/lockfile、profile/安装配置、发布件、其他 worktree。不得修改既有 P1/P2 hunk，
不得为生成大响应修改真实工程、宿主页面或官方 CLI，也不得调用任意 JS/未公开操作。

## ④ 合同、两个消费者、兼容矩阵与验收

### 必须钉住的合同

1. **真实 OS 子进程，不是只返回 SimpleNamespace 的假 runner**：用当前 Python 解释器经生产
   `subprocess_runner` 写出大于 `8 * 1024 * 1024` B 的确定字节，断言 returncode、完整长度、
   全文 SHA-256 和首尾内容；不得截断后才计算期望值。输出中应含非 ASCII UTF-8，验证解码仍
   基于同一字节流。
2. **官方 envelope 消费**：让封闭 doctor/probe 或 identity 消费者读取大于 8 MiB 的合法 JSON
   envelope，断言业务结果与完整 transport SHA/Base64 一致。另一个公开消费者要验证截断 JSON、
   非法 UTF-8、非零退出或 timeout 中至少两类失败：必须具名失败，不得变成空数据、runtimeVerified
   或 complete=true；捕获字节/哈希仍可诊断。
3. **超时部分响应**：生产 runner 在已经写出大响应后超时，必须保留实际收到的 bytes 并只清理
   自己启动的子进程树；adapter/probe 的 REQUEST_TIMEOUT 可用注入 TimeoutExpired 覆盖，但不能
   代替前一条真实 OS 测试。
4. **DSH 文本截断披露**：经真实 Node child spawn 写出同一量级大响应，断言 `stdoutBytes` 为
   原始总量、`stdoutTruncated=true`、head/tail 保留正确、总保留不超过 32 KiB；stderr 标志不串。
5. **DSH 结构化完整回读**：stdout 即使超限且不是 JSON，accepted exit 后仍只从指定 `--json`
   文件完整解析大于 8 MiB 的对象；缺失/截断/非法 JSON 文件必须拒绝，不能回退到截断 stdout。
   不必把无关 stdout 的截断标记塞进结构化业务答案，但测试必须分别证明这两个事实。
6. 若生产实现已满足，只新增回归，不改公开字段、退出码、argv、业务结果或生成件。若必须修复，
   默认路径、现有小响应和既有 26 warn/报告结论均不得改变。

### 兼容矩阵

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 真实 OS 传输 | 当前 Python/Node 生产 spawn，>8 MiB 受控确定字节 | 不用内存 fake 冒充 pipe 实测 |
| 官方 adapter/probe | 封闭 argv 下的大 envelope、失败与超时证据 | 不开放任意 operation/JS |
| 真实 EDA 宿主 | 本批不制造 >8 MiB 原生答复；既有小响应身份不变 | **不声称真实宿主 >8 MiB 已实测或支持** |
| V3 / V4 | 仅当前 Windows 生产传输；V3 停止支持 | 不新增 V3/V4 宿主兼容承诺 |
| 容器 / 单多板 / CBB | 不涉及、不修改 | 不以传输测试代替解析、多板、CBB、重复 PCB/分歧库守卫 |
| CLI / DSH | Python 完整捕获；DSH 文本截断披露 + 文件完整回读 | 不把截断 stdout 当结构化答案 |
| bridge / verdict | 不涉及、不修改 | 不静默回退、不重算板级结论 |

### 测试、负控与变异

- 先跑当前聚焦基线并记录汇总；新增大响应测试后在当前生产实现上运行。若全绿，明确“测试
  证明既有行为”，不得写“修复”。若先红，保存原始拒因并只修对应因果行。
- Python 聚焦使用独立 `--basetemp=.tmp_pt_lceda_large_response_*`、单 worker，覆盖 transport /
  adapter / surface 必要邻域与 owner/layer；DSH 用 `--maxWorkers=1` 跑新增及相关 cli/transport
  测试。TS 生产有改动才跑 typecheck 并在隔离 outDir 生成/对拍，不整包覆盖混合树。
- 主代理至少两项独立变异必须先红再 cp+SHA-256 恢复：①让 Python runner 只保留截断片段或让
  transport 哈希不再绑定原始全文；②让 DSH 总字节/截断标志失真，或让 structured 回读接受
  截断 stdout。若第二项需要改测试工具本身，必须仍证明生产断言有效，禁止恒真/恒假空转。
- 大响应测试必须控制内存和时长，不多进程 fan-out；原始大正文只留临时测试，不写公开证据或
  模型上下文。证据只记录尺寸、哈希、首尾摘要、命令和计数。

## ⑤ 纪律与红线

零 Git 写/推送、零删除、零发布、零全量 pytest、零联网、零真实设计写、零插件安装/移除/热切换。
不启动 daemon，不碰其他工程，不把 P3b/P4 提前并入。不得调低断言、删反例、修改既有期望凑绿，
不得把受控子进程或 fake runner 写成真实 EDA >8 MiB 验收。长命令带超时，临时进程交卷前收净。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟；主代理负责关键 diff、独立变异和最终验收。交卷不超过 2000
字，附实际命令与汇总行、开工/最终文件 SHA-256、是否改生产及原因、真实 OS 大响应读数、
adapter/DSH 失败负例、兼容矩阵未覆盖项。没有真实宿主大响应必须逐字写“真实宿主 >8 MiB 未实测”；
没有全量写“未跑全量”。证据放 `evidence/lceda-cli-large-response/`，一次性大输出只放
`.tmp_lceda_review_render/p3a/`，不进入公开 fixtures。

### 2026-12-13 主代理验收结果

生产零改动，新增 Python 9 例、DSH 5 例。主代理复跑 Python **231 passed**、DSH
**58 passed / 1 skipped**，typecheck 通过；恢复后单跑分别 9/5。两项独立变异为
3 failed/6 passed 与 1 failed/4 passed，cp+SHA 恢复。真实 OS 大响应为 8,515,639 B 和
8,542,278 B；Python 完整捕获，DSH 总量/截断披露/结构化文件完整回读均成立。
初版 DSH 测试的 rmSync 已被主代理移除，临时目录不再由测试直删。
**真实宿主 >8 MiB 未实测**，未跑全量；证据 `evidence/lceda-cli-large-response/MAIN-ACCEPTANCE.md`。
