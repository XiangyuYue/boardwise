# 562E — DSH 接入多跳 PCB 铜路径（薄适配）

- 状态：任务书，待实施。
- 前因：562A–D 已完成 `pcb.path_probe` / `pcb path`、确定性 BFS、真机对拍与发布；当时明确暂缓 DSH。岳现已接入并测试 0.6.5 DSH 插件，本批只补源码工具面，不部署、不覆盖其测试环境。
- 归属：审查线 DSH 薄适配。不得在 TS 重判路径、连通、缺口或 verdict；不改 Python/connector/protocol/Rust/绘制线。

## 1. 公开合同

新增 `boardwise_pcb_path`，注册在 `boardwise_pcb_connection` 之后、draw 工具之前：

```text
pcb path --from REF.PAD --to REF.PAD [--project P] [--instance I] [--port N]
```

- `from`/`to` 必填，TS 只 trim 并拒绝空白；REF.PAD 语法和答案归 Python。
- `project`/`instance` 可选原样转发；`port` 只接受有限正整数。
- argv 固定 `['pcb','path','--from',F,'--to',T]`，只追加实给可选项。
- 不暴露 `file`/`board`/`live`/`json`/`out`：焦点 PCB 就是板身份，stdout 的
  `boardwise.pcbLivePath/1` 经既有 `TEXT_OUTPUT + executeCli` 返回。长输出截断由 transport 如实披露。
- `timeoutMs=180_000`，不得低于 daemon path 150s 预算，给进程与桥接留出余量。
- exit 0 `CONNECTED`、exit 2 `NOT_PROVEN`、exit 3 `INDETERMINATE`/refusal 都是 CLI 结果，
  不转 TS 异常；spawn/timeout/cancel 仍按既有 transport 抛错。

描述必须写清：多跳逐跳证据、绝不使用 `getEntireTrack` 作 proof；NOT_PROVEN≠开路；
Arc、Pad↔Via 未支持的边界；旧 daemon/connector 缺 `pcb.path_probe` 是 exit 3 refusal；
不切页、不自动选板、不写设计。与 561 direct-only 工具并存，不互相替代。

## 2. 文件域

允许新建：
- `dsh-plugin/src/pcb-path.ts`
- `dsh-plugin/tests/pcb-path.spec.ts`

允许最小修改：
- `dsh-plugin/src/index.ts`：import + 上述位置注册。
- `dsh-plugin/tests/register.spec.ts`、`projection-async.spec.ts`、`review-stage-gate.spec.ts`：仅顺序、总数、文本工具集。
- `dsh-plugin/README.md`、`docs/review-sop.md`：仅本工具段与总数。
- `tests/test_dsh_plugin_sync.py`：`EXPECTED_PATHS` 加 `('pcb','path')` 及对应计数注释。
- 本任务书；临时/备份 `.tmp_562e/`，证据 `evidence/562e/`。

禁触：版本文件/package lock、其他 DSH 源/测试、lib 生成物（主代理 build 时另审）、
Python/connector/Rust、fixtures、真实工程、其他线文档、V3/golden 本批文件。

## 3. 测试与 negative control

开发期只跑：

```bash
cd dsh-plugin
npx vitest run tests/pcb-path.spec.ts tests/register.spec.ts \
  tests/projection-async.spec.ts tests/review-stage-gate.spec.ts
npm run typecheck
cd ..
.venv/Scripts/python.exe -m pytest tests/test_dsh_plugin_sync.py -q --basetemp=.tmp_pt_562e
```

至少钉住：17 工具及注册顺序；参数键/必填/180000 预算；裸参与全参精确 argv；
未给可选项不出现；exit 0/2/3 stdout/stderr 原样；空白端点和非法 port 在 spawn 前拒绝；
`--json`/`--board`/`--live` 等不存在；sync 守卫看到 `pcb path`。

两项因果变异：撤注册必须红；把 argv 的 `path` 改成 `connection`（或等价错命令）必须红。
cp 备份、cp 恢复并核 SHA-256。主代理随后独立复验并跑 DSH typecheck/test/build。

## 4. 兼容矩阵与边界

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| DSH 0.6.5 源码链 | argv、text transport、注册与构建测试 | 不覆盖用户正在测试的安装，不称已部署 |
| V4 在线 | 复用已验收 CLI；本批不新增真机 | 不重写 verdict，不声称新增宿主覆盖 |
| direct / multi-hop | 两个独立工具，path 走 562 多跳 | 不把 direct 范围当多跳，不把 NOT_PROVEN 当开路 |
| Arc / Pad↔Via | 保持既有不支持/INDETERMINATE | 不在 TS 猜测或补几何 |
| 单/多板、CBB | 焦点单板；不自动选板，CBB 内部未覆盖 | 不新增多板/CBB 承诺 |

零 git/worktree、零 rm/unlink、零全量 pytest、零真机/bridge、零 bump/pack/deploy/release。
子代理最多 35 步/25 分钟，交卷 ≤1800 字，给实际命令→汇总行、变异红→cp/SHA 恢复和未做项。

## 6. 交卷记录（562E 子代理，源码薄适配）

- 新增 `dsh-plugin/src/pcb-path.ts`（`boardwise_pcb_path`）与 `tests/pcb-path.spec.ts`（13 例）；
  `src/index.ts` 仅 import + 在 `registerPcbConnection` 后、`registerDrawTools` 前注册；三份既有
  测试只同步顺序/文本集合；README 与 `docs/review-sop.md` 只加本工具段；
  `tests/test_dsh_plugin_sync.py` 的 `EXPECTED_PATHS` 加 `('pcb','path')` 并改计数注释。
- argv 固定 `['pcb','path','--from',F,'--to',T]` + 实给 `--project/--instance/--port`；
  `TEXT_OUTPUT + executeCli`，`timeoutMs=180000`；exit 0/2/3 原样返回，refusal 不打印三态；
  无 `--file/--board/--live/--json/--out`；`port` 非有限正整数在 spawn 前拒绝。
- 聚焦：4 文件 **61 passed**；`npm run typecheck` exit 0；`pytest tests/test_dsh_plugin_sync.py`
  **5 passed**（守卫实解析到 `('pcb','path')`，17 条命令路径，`argv_problems()==[]`）。
- 两项变异先红：撤注册 **20 failed / 41 passed**；argv `path→connection` **5 failed / 56 passed**；
  均 `cp` 恢复、SHA-256 与 `cmp` 字节一致后复绿（61 passed）。
- 未 build（`lib/*` 无本批生成物）、未部署、未发版、未提交、未真机、未跑全量；DSH 全量与 build
  留主代理。证据 `evidence/562e/dsh-adaptation.md`。


## 7. 主代理独立验收（2026-12-01）

- 关键 diff 亲审后修正测试两处：伪 `boardwise.pcbLivePath/1` 的字段由 `state` 改为生产实际
  `verdict`；新测试移除 `rmSync` 与临时目录直删，临时小目录留给用户/OS 回收，符合仓库删除红线。
- DSH `npm run typecheck && npm test && npm run build`：typecheck/build 通过，**243 passed / 1 skipped**；
  Python `tests/test_dsh_plugin_sync.py + test_doc_claims.py` **65 passed**。构建只新增/修改本批
  `lib/index.js`、`lib/pcb-path.js`、`lib/types/pcb-path.d.ts`。
- 父级变异：180 s 预算改 120 s → **1 failed / 12 passed**；argv `path→connection` →
  **5 failed / 8 passed**。均 cp 恢复，SHA-256 `0bc9443e1a197d46ff4a0f32bbdb0435ff23a0053c44388371221cba5f87716e`，
  恢复后 **13 passed**、typecheck 通过。
- 状态：源码与生成物验收完成、未提交未推送；未 pack、未部署、未覆盖用户正在测试的 0.6.5 安装，
  未做新真机或全量 Python。Arc/Pad↔Via 与多板/CBB 边界不变。
