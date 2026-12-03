# 697 — review-net / draw explain 双端实例寻址

- 状态：任务书，待实施。
- 来源：652 §5 明确未覆盖「两端各自 source-id（共用一个）」。本批只关闭这个身份缺口，不发明新电路语义、不做多板合流或 CBB 展开。
- 归属：shared/两线只读接口小批；函数仍共用 `NetlistView` / `compile_semantics`，两个 CLI 接口独立。

## 1. 公开合同

两个既有命令都新增：

```text
--from-source-id ID
--to-source-id ID
```

- 仅 `--from A.PIN --to B.PIN` 可用；分别只过滤 from/to 那一端。
- 旧 `--source-id ID` 行为不变：`--part` 仍寻址该器件；连接查询仍同时约束两端。
- `--source-id` 不得与任一新 flag 同用，即使字符串相同也拒绝，避免两个身份来源。
- 新 flag 单独给一个合法；空白值、用于 `--summary/--net/--part`、或与旧 flag 同用都 exit 2，不读模型。
- Python `answer_query` / `answer` 用 `from_source_id=None` / `to_source_id=None` 做可选参数；
  `None` 表示未给并回落旧 `source_id`，显式值只覆盖对应端。旧调用方与旧 JSON 字段不变。
- 输出仍是 `boardwise.netQuery/1`，from/to 的 `source_id` 是实际解析到的实例；不新增 relation 类型。
- DSH 两个薄工具同步 `fromSourceId` / `toSourceId`，只构造 argv，不复制上述关系判断；参数校验只做与 CLI 一致的调用形状检查。

正例锚：host `U15` 在 p1 的 1 脚与 p2 的 8 脚同属 `SHARED`。旧 `--source-id p1` 不能回答 p2.8；
新 `--from-source-id p1 --to-source-id p2` 必须回答 `same-net`，from/to 分别为 p1/p2。
两个命令对同一输入的 JSON 必须一致。

## 2. 文件域

- `src/boardwise/commands/reviewnet.py`、`drawexplain.py`：仅身份参数传递、校验、parser 与必要文档注释。
- `tests/test_652_review_net.py`、`test_652_draw_explain.py`：双端正反例与旧行为。
- `dsh-plugin/src/net-queries.ts`、`dsh-plugin/tests/net-queries.spec.ts`：新参数与精确 argv。
- `dsh-plugin/README.md`、`docs/circuit-semantics.md`、`docs/review-sop.md`：仅新参数段。
- `tests/test_dsh_plugin_sync.py`：如既有断言需要，仅新 flag 合同。
- `contracts/cli/v1.json`：只能由 `PYTHONPATH=. .venv/Scripts/python.exe tools/cli_contract.py --write` 重生成。
- 本任务书；备份/日志 `.tmp_697/`。

禁触：562E 新文件与注册测试、其他 DSH 文件、生产 parser/rules/draw 算法、fixtures、
其他线文档、package/version、真实工程。主代理 build 的 562E lib 生成物不得回退或格式化。

## 3. 测试与 negative control

至少覆盖：

1. 双 source-id 正例；单端新 flag；旧 `--source-id` 两端语义与 `--part` 不变。
2. 新旧同用、空白、新 flag 用在错误 query、缺 from/to 均 exit 2 且不读模型。
3. 两个 CLI 正例 JSON 一致，DSH 精确 argv 不多传未给 flag。
4. 开发期聚焦：
   `tests/test_652_review_net.py tests/test_652_draw_explain.py tests/test_563_netlist_view.py tests/test_563_circuit_semantics.py tests/test_owner_rules.py tests/test_layer_rules.py tests/test_540_cli_review.py tests/test_540_cli_draw.py tests/test_dsh_plugin_sync.py tests/test_565f_cli_contract.py`，独立 `--basetemp=.tmp_pt_697`。
   DSH `npx vitest run tests/net-queries.spec.ts tests/register.spec.ts` + `npm run typecheck`。
5. 两项因果变异：from/to 错用同一个 id 必须红；允许新旧 identity flag 混用必须红。
   cp 备份、cp 恢复并核 SHA-256。主代理独立复验后跑 DSH 全量/build。

零 git/worktree、零 rm/unlink、零全量 pytest、零真机、零 bump/pack/deploy/release。
子代理最多 35 步/25 分钟，交卷给实际命令→汇总行、正反例、变异与未覆盖项。

## 4. 兼容矩阵

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 旧接口 | 旧 argv、`--source-id`、JSON relation/exit 语义不变 | 不改变既有调用结果 |
| 多单元/重复位号 | 同一 host JSON 内两端按 source-id 精确寻址 | 不把同位号合并，不猜多单元/复制件 |
| pin_key | 沿用既有解析；本批不新增独立 pin-key flag | 不声称同 source 同脚号不同 key 已全面开放 |
| 多板/CBB | 不做；单一 NetlistView | 不做跨板同名相连或 CBB 内部展开 |
| DSH | 源码薄参数同步 | 不覆盖用户安装，不称已部署 |


## 5. 主代理独立验收（2026-12-01）

- 关键 diff 亲审：from/to 分别使用各自 id，`None` 才回落旧 `source_id`；旧参数行为保留。
- Python 十文件 **166 passed**，恢复后 652 两文件 **65 passed**；DSH typecheck/test/build 通过，
  **243 passed / 1 skipped**；net-queries 恢复后 **12 passed**、typecheck 通过。
- 父级变异：去掉 from 端旧 id 回退 → **3 failed / 62 passed**，证明旧接口与双门等价被钉住；
  DSH 允许新旧身份参数混用 → **1 failed / 11 passed**。均 cp 恢复，reviewnet SHA-256
  `ecfdcdd9f91a30a3479f9f305ab9636a7a67ed38c3c97820f5726b1befa1099c`，net-queries SHA-256
  `a8caa839f88d624cdd1a5e9c731c0b8469bcaa252436550d88ca0f83d38c05d8`。
- 状态：源码、CLI 合同与 DSH 生成物验收完成，未提交未推送、未 pack/deploy、未做新真机。
  pin-key 独立参数、多板与 CBB 内部不在本批。
