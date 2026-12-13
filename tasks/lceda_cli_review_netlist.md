# 701 后续：原理图官方网表作为审查证据

## ① 前因后果

`d97ba0d` 已推送。`review-official-evidence` 只采 DRC，`notAttempted` 固定 `["netlist","render"]`；
单独的 `lceda netlist schematic` 已能取得官方 Protel2，但结果不在检查报告的证据清单内。
本批只闭合「显式采集 → 引用 → 回读验哈希」；渲染、逐脚连通比较和 PCB 工程规则另批。

## ② 当前树状态

基线 `main` / `d97ba0d735192a29ae1577bf1420ca8605709a41`，暂存区空；工作树仍有别人的绘制
工具、注册测试和文档改动。旧路径必须保持原有参数、调用次数、回执及退出码不变。
开工前备份本批文件及 SHA-256，测试基线记入工作日志。

## ③ 文件域与禁触

独立 CLI/DSH 集成批，遵循 `shared-platform.md`。只改
`src/boardwise/{cli.py,commands/review.py,engines/officialcli.py,engines/checkup.py}`、
`contracts/cli/v1.json`、`dsh-plugin/{src/lceda-tools.ts,lib/lceda-tools.js,tests/lceda-tools.spec.ts}`、
`tests/test_lceda_cli_review_consumption.py`、本任务书和 `PROGRESS.md`。沿用
`engines/reviewread.py` 已有 `sources[].captureFile` 读回和校验，不修改它。
另由主代理只修改 `dsh-plugin/tests/register.spec.ts` 的官方工具参数断言，同事的绘制段落不动。
必要的使用说明同步仅限 `docs/review-sop.md`、`docs/architecture.md`、`tasks/review-line.md` 的本批段落。
禁止修改 `lceda_cli.py`、绘制线、模型、规则、bridge、已有夹具和私有证据。

## ④ 合同、兼容矩阵和负控

- 新入口 `review-official-evidence --kind schematic --channel netlist`，DSH 可选 `channel: "netlist"`；
  `channel` 省略或 `drc` 仍执行原路径。`--mode`、`--include-groups` 不适用网表，PCB 组合拒绝。
  网表要求报告持有非空项目 UUID，并与采前预检、返回项目/页身份和采后身份读回对应；无法绑定的
  输入在启动 runner 前拒绝，观察到身份漂移就不合并。身份检查不是宿主锁，不能证明两次检查之间
  从未切换过焦点。不得切换标签页、增加 DRC 调用或从 bridge 悄悄回退。
- 保持 `boardwise.review-official-evidence/1`；新路径使用 `kind=schematic, mode=protel2`，
  在既有 `sources[]` 中分行，与 fresh/cached DRC 独立；不进 DRC `byMode`。完整读取的网表正文
  仅存在报告目录下写一次的 capture；`report.json`、Markdown、命令/DSH 回执只带格式、大小、
  payload 哈希、捕获文件和覆盖信息，不传正文。不覆盖既有收据或报告文件。
- 此页身份仅指采集上下文，不声明网表数据是页级或与离线归档已逐脚对拍。
  同页 DRC 重采不能擦除网表；`notAttempted` 由报告是否有网表尝试记录决定；
  失败不得伪造成空网表或通过。新路径复用既有退出码范围，回执不代表板级通过。
- 在线 V4 只覆盖合成/假 runner 的原理图，验完全、缺 payload、身份不符与同页 DRC 共存。
  离线报告的既有 `netlist` 节、所有 Finding/count/verdict/分诊/摘要和原有 DRC 路径不变。
  不对 V3、其他容器、板/模块映射或 CBB 宣称新覆盖；不做数据聚合、去重或跨板合并。
- 聚焦验证：合成 CLI 并对拍 DSH argv → 读取回执；两条变异「跳过绑定身份」「将正文塞进回执」
  必须分别让本批用例红。再核对 `review-read --section artifacts` 的正常和篡改回执。
  回退只撤销本批新增入口和写入；既有 DRC 调用不改。本文不是实机授权。

## ⑤ 纪律

不碰真机、全量、Git 写/推送、发布、安装、他人文件和 fixtures；备份及变异只用 `cp` 加哈希回验，
不删中间文件。单 worker，独立 basetemp。DSH 构建件只同步本批文件，不能夹入绘制线编译产物。

## ⑥ 验收与交接

输出实际命令、基线和最终汇总、变异结果、恢复哈希和未覆盖项；一批最多 40 个子代理步骤/30 分钟。
本批成果未获独立提交授权。

### 2026-12-12 离线验收

- `.venv/Scripts/python.exe -m pytest` 聚焦 `test_lceda_cli_review_consumption.py`、
  `test_537d_review_read{,_artifacts,_netlist}.py`、`test_540_cli_review.py`、`test_540c_contracts.py`、
  `test_owner_rules.py`、`test_dsh_plugin_sync.py`，`--basetemp=.tmp_pt_reviewnet1212_final`：
  **221 passed**；开工时 DRC 消费 **13 passed**。显式/省略 DRC 同形、网表与 DRC 共存，
  篡改 capture 具名失败。比较整个报告对象，不重算 `conclusion`，独立整板报告与人工摘要不改。
- `node node_modules/vitest/vitest.mjs run tests/lceda-tools.spec.ts tests/register.spec.ts --maxWorkers=1`
  → **91 passed**；`tsc -p tsconfig.json --noEmit` 通过，临时编译的目标 JS 和声明与仓库副本
  SHA 一致。`python -m tools.cli_contract` 与生产 parser 一致。
- 主代理在隔离副本同时去掉网表返回身份绑定、把含正文的响应直接送入回执：对应两条红，
  采前/采后拒绝仍绿（**2 failed / 2 passed**）。cp 恢复 `cli.py` SHA-256
  `DCB391F1E78E0D9A2AFDF740D344583B5CA0F91B9A4524A3BBEC93E9C632C135`，**4 passed**。
- 1 名子代理落代码、回归与 DSH 产物，最终回报时连接中断；主代理核 diff、合同、编译件和变异，
  只在混合注册测试中追加官方 `channel` 断言。实际模型步数和 usage 无读数。
  `main` 仍 `d97ba0d`、暂存区空；本批未提交，不包含工作区中绘制线改动。未跑全量、未接 EDA、
  未安装 DSH。实机验证可另打包给用户；下一批为原生渲染报告引用。
