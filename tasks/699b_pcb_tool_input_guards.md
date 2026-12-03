# 699B — DSH PCB 工具输入拒绝与多跳时间预算

- 状态：任务书，待 699A 或 563C 空出执行槽后实施。
- 来源：同一轮只读挖洞。两条影响 562E，一条同类 direct 工具问题一并核掉。
- 文件域：`dsh-plugin/src/pcb-path.ts`、`pcb-connection.ts`，对应两个 spec、
  `dsh-plugin/README.md`、`docs/review-sop.md`、本任务书；临时 `.tmp_699b/`。

## 1. 输入以 `-` 开头不是一次测量

`boardwise_pcb_path` 的 from/to/project/instance 以 `-` 开头时，argparse 可把它当选项并 exit 2；
DSH 又把 exit 2 绑定为 NOT_PROVEN，可能把参数错误误读成测量结果。真实 REF.PAD 与这些路由 id
不需要前导 `-`。裁决：两个 PCB 工具（path + connection）都对这四类字符串执行同一拒绝：
trim 后若以 `-` 开头（包括 `-`、`-1`），spawn 前抛出明确输入错误，禁止转发。
合法输入原样不变；port 既有有限正整数闸不变；不扩展 REF.PAD 语法判断。

至少覆盖 path 的 from/to/project/instance 与 connection 的同类四值，断言零 spawn；
空白的既有拒绝不变。

## 2. 多跳预算改为 240 s

CLI 可能串行经历两次 BridgeClient.open（各 10 s）+ sys.probe 30 s + pcb.path_probe 150 s，
已约 200 s，另有进程/autostart。180 s 不足以兑现“给桥接留余量”。
`boardwise_pcb_path.timeoutMs` 与 executeCli 统一改 **240_000**；direct connection 的 120 s 不变。
README/SOP/测试同步，562E 原文与验收作为历史记录，不在本批回写伪造。

## 3. 测试与变异

- 两个 spec：合法 argv 不变；四种前导 `-` 值各自两工具零 spawn；path 预算=240000 且>200000。
- 聚焦两个 spec + register + projection async + stage gate，npm typecheck；Python DSH sync。
- 两项变异：去掉 path 的前导 `-` 闸必须红；把 240000 降回 180000 必须红。
  cp 备份、cp 恢复并核 SHA-256。主代理最后跑 DSH 全量/build。

零 git/worktree、零 rm/unlink/rmSync、零全量 pytest、零真机、零版本/部署/发布。
子代理最多 25 步/20 分钟，交卷给命令→汇总、变异和未覆盖项。

## 实施记录（699B 子代理，待主代理复验）

- 输入闸：`pcb-path.ts`/`pcb-connection.ts` 各加本地 `refuseOptionLike(tool, name, value)`；
  `requireEndpoint` 在空白闸之后调用它，`project`/`instance` 在 `text()` trim 之后先过闸再判空。
  trim 后首字符为 `-`（含 `-`、`-1`、` -1 `、`--from`）→ spawn 前 `Error: <tool>: <name> must not
  begin with "-" …`，不转发；`U9.2`/`win-1`/`not-a-ref` 原样通过，REF.PAD 语法仍归 CLI。
- 预算：`PCB_PATH_TIMEOUT_MS = 240_000`（`executeCli` 与 `timeoutMs` 同一常量），direct 仍 120 000。
- 文档：`dsh-plugin/README.md`（表 180 000→240 000、pcb_path 段 `timeoutMs=240 000` + 最坏链算式 +
  前导 `-` 拒绝、pcb_connection 段同类拒绝、统一约定首条补指）、`docs/review-sop.md` 的
  `boardwise_pcb_path` 段（180 s→240 s + 两工具同一拒绝）。562E 原文未回写。
- 测试：两个 spec 各加「四类字段 × 前导 `-` 零 spawn」，path 预算钉 240 000 且 >200 000。
- 结果：两 spec 26 passed；+register/projection-async/review-stage-gate 共 74 passed；`npm run
  typecheck` 干净；`pytest tests/test_dsh_plugin_sync.py` 5 passed。未跑 build/全量/真机（按合同）。
- 变异（`cp` 备份 `.tmp_699b/pcb-path.ts.bak`，SHA-256 `126c2940…b980`，cp 还原后一致）：
  ① `requireEndpoint` 去掉 `refuseOptionLike` → `refuses a from/to/project/instance that starts with
  "-", never spawning` 红（1 failed / 13 passed）；② `240_000`→`180_000` → `declares only the two
  ends … four-minute budget` 红（1 failed / 13 passed）。


## 主代理复核（2026-12-01）

- DSH typecheck/test/build 通过，**245 passed / 1 skipped**；恢复后两个 PCB spec **26 passed**、
  typecheck 通过；Python 同步与文档 **65 passed**。生成物含 path/connection 的实际新闸与 240 s。
- 父级变异：去掉 direct connection 的前导 `-` 闸 → **1 failed / 11 passed**；path 240000→180000 →
  **1 failed / 13 passed**。均 cp 恢复，connection SHA-256
  `699e711cc497cf47675059614e3defd910b7239c7b5fe6d4fd74ab9d39ff6d99`，path SHA-256
  `126c2940cbac60ad1fcf954464f657ed45e78e94187fe4363f6889dbb2adb980`。
- 状态：源码与构建产物完成、未提交未推送、未 pack/deploy、未做新真机。
