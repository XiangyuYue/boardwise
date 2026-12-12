# LCEDA schematic netlistFile API migration (2026-12-09)

## ① 前因后果

The existing read-only `boardwise lceda netlist schematic` path and DSH tool return a Protel2 text evidence envelope. The official API declaration in `connector/node_modules/@jlceda/pro-api-types/index.d.ts` marks `SCH_Netlist.getNetlist` deprecated since EDA v4.1 and names `SCH_ManufactureData.getNetlistFile` as its replacement. The replacement uses the same message bus but returns `File | undefined`. This batch moves the adapter to that supported API while preserving the CLI/DSH evidence contract.

## ② 当前树状态

- Branch `main`, HEAD `5bfeddb208107067697626003fb84c6720d773dd`.
- The working tree is mixed and contains unrelated drawing, review, DSH and documentation changes. Preserve them.
- Before implementation, backups and SHA-256 were recorded:

```text
src/boardwise/lceda_cli.py  90E0C2868B19CDE36D2CF91A7D8ADD46EAAA376197FDB8BB315A99CE87C19BD3
tests/test_lceda_cli_adapter.py  69CF136E0F54F68F66DBAEED28FE4E59F1FE7AF69722BFEF7A9B9EBFB382FE00
tests/test_lceda_cli_surface.py  E25BE661D0C1C81BAF11625B88DE4D8A16D3881357D73525090FBD1F2BBB9318
```

`tests/test_lceda_cli_surface.py` and `PROGRESS.md` already had user/worktree changes before this batch. New work is additive. The causal hunks are the fixed schematic netlist source, File payload decoding, and assertions that pin the replacement API and its error cases.

## ③ 文件域与禁触清单

Modify only `src/boardwise/lceda_cli.py`, the focused tests `tests/test_lceda_cli_adapter.py` and `tests/test_lceda_cli_surface.py`, this task file, and the new top entry in `PROGRESS.md` by the primary agent. Do not edit `src/boardwise/cli.py`, command registration, DSH/plugin, connector, bridge, review/checkup, draw/shared logic, fixtures, other tasks, or the pre-existing hunks in `PROGRESS.md` and `tests/test_lceda_cli_surface.py`.

## ④ 交付物与验收

- Invoke only `eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2')` after the existing schematic identity read.
- Read the returned File in memory with `arrayBuffer()`. Return a fixed JSON-safe base64 envelope with its byte count. Do not call `saveFile` or write an editor export.
- Decode with strict Base64, declared-byte-count, and UTF-8 checks. Empty text remains `NETLIST_EMPTY`; missing or unreadable File data is incomplete evidence. The normalized output remains `{format: 'Protel2', text}` with the same `boardwise.lceda-cli-netlist/1` envelope.
- Preserve decoding of previously captured string payloads so existing evidence remains readable. This compatibility path does not invoke the deprecated API.
- Negative controls: generated source contains no `SCH_Netlist.getNetlist`, save/write API or caller interpolation; invalid Base64, wrong byte count, invalid UTF-8, absent File and empty text must not produce complete coverage.
- Verify with the focused adapter/surface/owner tests and two independent source/payload mutations. If the authorized test V4 session is present, run `status`, verify the explicit project/page identity without switching focus, then make one read-only Protel2 call and inspect only counts/hash, not circuit text.

## ⑤ 纪律与红线

No git add/commit/push/checkout/restore; no deletion; no GUI launch, `open`, focus switch, save, or design write. Do not use the Low-integrity workspace executable for live validation. Do not expose or copy the raw project netlist into public evidence or fixtures. Pytest uses an independent workspace basetemp. Do not change the CLI/DSH schema or add a fallback to the deprecated method.

## ⑥ 预算与交卷

Maximum 40 implementation steps or 30 minutes. Report exact commands and result summaries, mutation failures and restore hashes, live identity and API result if performed, remaining limits, and whether DSH needed synchronization. Do not claim a live migration until the new API has been observed on the supported host.

## 2026-12-09 验收与交接

- 已安装的 Boardwise 通过 `lceda status --cli D:\lceda-pro` 读到三个会话。逐字匹配 `test V4`，官方版本 4.1.123。既有 bridge 的只读 status 给出页 `e980ada0cfac9755`，官方预检再次核对工程 UUID、页和原理图类型。
- 使用正常标签的系统 Python 加载工作树源码，经 `boardwise lceda netlist schematic` 实测退出 0。回执记录 `SCH_ManufactureData.getNetlistFile`、`Protel2`、`coverage.complete=true`。读取 47,399 字节，独立 UTF-8 编码长度相同，正文 SHA-256 为 `E937307F4E3A0F8F133B186844E9E84830E63E94FB6C3A9BD51E9983D5D37EE9`。原始回执保存在本地 `.tmp_lceda_netlist_file/netlist-current.json`。本次验收覆盖传输与解码，未逐脚对账。
- 变异复验分别把生产调用切回弃用接口、绕过声明长度比较，对应用例分别为 `1 failed` 与 `1 failed, 3 passed`。两次 cp 恢复后，适配器 SHA-256 均为 `37C7A80718E23EC44578E10A182084217CFB4709A91FEB3AF1713A3038C0B103`。恢复后的 adapter/surface 网表集为 `18 passed, 158 deselected`。
- DSH 的网表工具原样转发同一份 JSON。现有 Vitest 网表筛选为 `11 passed`。本次真机使用工作树 CLI；已安装 DSH 后端更新及其新接口实载属于发布集成。
- 在这一份文本里数到 46 对独占一行的方括号标记、0 对独占一行的圆括号标记。这是文本结构读数；后续若要裁定连通性，仍需独立网表或逐脚证据。
- 联合集含三个 owner 失败（未登记的 `engines/officialcli.py`）与一个 render 失败。后者的既有正例只给了 27 字节签名和文本，回执为 `INVALID_RESULT / png-structure`。本批未放宽 PNG 校验或改变 owner 清单。多图 ZIP、超过 8 MiB 的结果及真实 bridge 审查报告回退仍待单独验收。

### 后续 CLI 帮助勘误

实机验收发现旧接口名称仍出现在 `lceda netlist --help`。一个子代理单独修正了 `commands/assembly.py` 的两处帮助文案，CLI 快照只有 `lceda/netlist` 节点的 `description` 与 `help` 两个值变化。主代理用开工副本替换内存中的 parser 注册函数，旧帮助检查先红，恢复现行函数后通过。

- `.venv/Scripts/python.exe -m tools.cli_contract` → `CLI contract matches production`。
- `.venv/Scripts/python.exe -m pytest tests/test_540c_contracts.py tests/test_lceda_cli_adapter.py tests/test_lceda_cli_surface.py -k "netlist or contract" -q -p no:cacheprovider --basetemp=.tmp_pt_lceda_file_public_final` → `61 passed, 158 deselected`。
- 在 `dsh-plugin` 运行 `node_modules/.bin/vitest.cmd run tests/lceda-tools.spec.ts -t boardwise_lceda_netlist` → `11 passed | 61 skipped`。LCEDA 文档断言另为 `4 passed, 1 failed`，失败在 DSH 工具注册数 24 与历史断言 23，新增的是绘制线 `boardwise_draw_workflow`。
