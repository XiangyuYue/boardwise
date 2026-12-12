# LCEDA CLI session 发现与执行前 R1 预检（只读集成批）

## ① 前因后果

用户要求绘制线从难记的立创宿主 API 转向官方 LCEDA CLI 工具适配。现有
`src/boardwise/lceda_cli.py` 已有三种封闭 DRC evidence 读取，当前未提交的
`lceda_cli_target_contract.md` 又补了 expected UUID 返回后校验和 invocation/transport 留痕；
但官方 CLI session 仍未验证，顶层 CLI/DSH 未接，绘制需要的 netlist/render 也尚不存在。

下一缺口不是再扩 DRC，而是先回答：官方 CLI 当前能否发现一个既有 session，并在任何业务
invocation 前证明它指向任务书逐字点名的工程/页。官方 `open` 对 `.eprj3` 有同步语义，本批
绝不自动 `open`、`stop`、`close`、`abort`、`mode switch` 或切页，也不暴露任意 JS。

## ② 当前树状态

- 当前 HEAD：`d2626046347fd7dd2874c131c0236ef1793886f6`；工作树混合未提交。
- `src/boardwise/lceda_cli.py` 与 `tests/test_lceda_cli_adapter.py` 含前批目标身份/留痕改动，
  必须原样保留；当前 `tests/test_lceda_cli_adapter.py` 聚焦读数为 `42 passed in 0.42s`。
- 静态官方安装：`D:\lceda-pro\lceda-pro.exe`，安装文件版本 `4.1.123`；官方帮助/文档是能力事实
  来源，不能拿静态签名冒充运行时可用。
- 只读真机目标仅允许 **`test v4`**，项目 UUID
  `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`。
  其它窗口和一切真实工程不读写；没有目标 session 时交 `UNAVAILABLE`，不得自动创建。

## ③ 文件域与禁触清单

本批是 shared/assembly 集成锁，计划文件域：

- `src/boardwise/lceda_cli.py`：复用现有 adapter，增加官方 launcher/session/doctor 发现与
  固定 identity-only 预检；不得重写前批 DRC 合同。
- `src/boardwise/commands/lceda.py`（若需要）、既有 assembly 注册与 `contracts/cli/v1.json`：
  只新增版本化只读 `boardwise lceda status/preflight`，旧命令/参数/退出码不动。
- 新增聚焦测试与 `tasks/lceda_cli_session_preflight.md`、`evidence/lceda-cli-session/`。
- `contracts/module-owners.json` 只在新增模块时登记对应 assembly owner，并同步其计数钉。

禁触：绘制算法、`engines/drc.py`、review/checkup/verdict、bridge action catalogue、connector、
DSH、`tests/fixtures`、真实工程容器、PROGRESS/TASKMAP 的他人 hunk、历史证据。DSH 工具面留到
后续独立薄适配批；netlist/render/write 也分别留后续批，不夹在本批。

## ④ 交付物与验收

### 公开合同

1. `boardwise lceda status`：调用官方 `doctor` / `session list`，输出版本化
   `boardwise.lceda-cli-status/1`，原样保存官方 envelope、session id、版本、进程与错误事实。
2. `boardwise lceda preflight --session ID --project UUID --page UUID --page-type schematic|pcb`：
   只执行固定 identity-only source，不执行 DRC/netlist/render。session 必须由用户/调用方明确选择；
   多 session 不得取第一个，不得把 boardwise bridge instance 当官方 session。
3. 身份不符在业务调用前拒绝：`TARGET_MISMATCH` / `PAGE_MISMATCH` / `IDENTITY_UNREADABLE`；
   没有 session、官方进程失败或版本不可读时是 `UNAVAILABLE`/unreadable，不是空证据或成功。
4. 所有结果保留 `source=lceda-cli`、invocation/transport、payload SHA-256 与
   `coverage.complete=false|true`；不生成 boardwise verdict，不与 bridge/offline 违规混合。
5. 回退：官方 CLI 不可用时现有 bridge/offline 路径不变，且必须显式报告官方 source 不可用，
   不静默改成另一来源的“通过”。

### 测试与 negative control

- fake：空 session 列表、多 session 未指定、未知 session、官方 `ok=false`、进程/JSON 失败、
  目标工程/页不符、document/page 不一致、身份缺失、固定 source 无任意参数插值。
- 正向：明确 session + `test v4` UUID + 当前页身份吻合才允许 preflight complete；旧三种 DRC
  adapter 的 42 条测试及 owner/layer 守卫保持。
- 至少两处独立变异：去掉多 session 拒绝必须红；去掉执行前目标身份比较必须红。
  每项 `cp` 备份 + SHA-256 恢复，主代理独立复验。
- 真机只读：先 `boardwise bridge status` 和官方 `doctor/session list`；目标缺失即停，不自动 open。
  成功才在明确 session 上运行 identity-only preflight，保存 stdout/stderr/session/page/hash。
- 聚焦 pytest 必须带独立 `--basetemp=.tmp_pt_lceda_session`；不跑全量、connector/DSH/Rust。

## ⑤ 纪律与红线

- 零 git 写、零删除、零任意 `invoke`、零自动 open/stop/close/abort/mode switch、零设计写入。
- 不把官方 `ok:true`、空 session、静态 API 签名或 bridge 的 DRC 证据写成官方 CLI 已验收。
- 不自动选择 session，不以相似电路判身份，不拿真实工程替代 TEST V4，不修改他人未提交 hunk。
- 失败连续两轮无新证据即停止交接；不为了连通而关闭守卫或放宽身份比较。

## ⑥ 预算与交卷格式

单实现代理最多 40 步/30 分钟，主代理负责 diff、变异与只读真机身份复核。交卷必须带：
实际文件/hash、命令→汇总行→exit、两处变异红/恢复读数、官方 session/版本/工程/page 证据、
兼容矩阵已覆盖与未覆盖、回退行为、下批最小动作。

### 兼容矩阵

| 维度 | 本批覆盖 | 不声称 |
|---|---|---|
| 官方 CLI 4.1.123 / V4 | doctor/session/identity-only preflight，目标 TEST V4 | 不声称其它 patch 或任意 API 已验 |
| 在线/离线 | 官方 online 只读发现；离线 bridge/parser 不变 | 不把离线与官方 session 混称 |
| 单/多窗口 | 多 session 必须显式选择 | 不声称多板/重复 PCB/分歧库已覆盖 |
| 容器 | 不 open、不解析、不迁移 | 不声称 `.epro2/.eprj2/.eprj3` 兼容 |
| DRC/netlist/render/write/DSH | 均未纳入本批 | 不声称已接入或性能/视觉已验 |

状态：**真实宿主已验（2026-12-07 更新）；此前「UNAVAILABLE」是 Low 标签环境所致，不是传输缺陷**。
正常标签宿主的未发布 exe + 官方 `4.1.123` 下：`status` exit 0 / `runtimeVerified=true`；
`test V4` 当前 schematic 页 `preflight` exit 0 / `coverage.complete=true`；`drc schematic`
exit 0、`state=failed`、**26 条原生 warn**（退出 0 ≠ 干净）。旧页负控（`TARGET_MISMATCH`，
exit 3）证明页身份比较不是摆设；无目标 session 时的降级口径仍是 `UNAVAILABLE`。
默认 runner 接线保持封闭（bytes 捕获 + 显式超时）。真实 DSH 三工具后续也已验：
当前 `d87d88fe7344edee` 页 preflight complete、原生 schematic DRC 为 0 项，只限该页；
上述 26 warn 属于另一页 `b6fbe5be75b71b39`。PCB `260f9f1388330f3c` 的
cached/fresh + groups 后续也已验：cached 1 条网表不一致、fresh 0 项，两个 `checkedAt`
不混写，见 `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`。~~未验：`SCH_Netlist`、native render、
review 消费~~ → **2026-12-07 已验**：netlist 38,563 B/2,792 行、render PNG 281,796 B/1191×846、
review 合并 `report.officialCli`，报告仍 `incomplete`/76 ERROR；见
`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、
`evidence/lceda-cli-review/REAL-DSH.md`。`E:\boardwise` 树内 exe 是 Low 完整性，必须改用正常标签位置
或用户 Medium 会话启动。另见 `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`、
`evidence/lceda-cli-dsh/REAL-CALL.md` 与 `tasks/lceda_cli_transport.md`。

## ⑦ 当前接线状态（2026-12-06，主审停止现场）

- 官方 `lceda-pro.exe` 会构造真实 `LCEDA_CLI_CTX` 并 spawn 随包 `cli-node.js`。主代理只读实测
  `doctor` → `connected=true / versionMatch=true`，`session list` → `ok:true`；原始证据见
  `evidence/lceda-cli-session/lead-doctor.json` 与 `lead-session-list.json`。
- 但 `subprocess.run(capture_output=True)` 的 doctor/session-list 均只返回换行并超时；文件重定向、
  shell/new-console 与 PowerShell 参数数组也没有得到完整 JSON。一次 PowerShell 参数探针 exit0
  仍只有换行，因此不能作为生产 runner。探针进程已停止，没有留下本批 daemon。
- `_LCEDA_CLI_RUNNER` 已恢复 `None`，`commands/assembly.py` 恢复显式无 runner 的诚实帮助；
  默认接线新增测试已撤下。保留 adapter/surface 既有 fake runner 与显式 None 降级测试。
- 当前 session list 只有非任务目标的用户样图，没有 `test v4` 或任务书项目 UUID。
  不自动 open、不选择替代工程、不运行真实 preflight/DRC。
- 主审恢复后聚焦读数为 120 条 adapter/surface 基线；默认接线期间的 121 条与 244 条合跑
  只代表 fake 路径，不是生产真实 session 验收。详细停止证据见
  `evidence/lceda-cli-session/LEAD-TRANSPORT-STOP.md`。
- **2026-12-07 复核**：12-06 停止现场的原因已定位为**宿主完整性级别**（`E:\boardwise` 带
  Low 强制标签；树内 exe 启动即 Low，官方写日志被拒），不是 runner 传输。同一未发布 exe
  复制到正常标签目录后 status / preflight / schematic DRC 全部通过（
  `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`），故 `_LCEDA_CLI_RUNNER` 已在传输批
  重新绑定封闭 `subprocess_runner`（`tasks/lceda_cli_transport.md`）。本节 12-06 的「撤回」
  记录保留为历史，不再代表当前接线。
