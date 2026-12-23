# bridge-page-snap-1223 — public contract

Batch `bridge-page-snap-1223`, branch `swarm/bridge-page-snap-1223`, base `25cb75157f9872024aec7e7e8ef05d5b6b437354`.

Scope: transport contract additions only (shared bridge batch), offline implementation and
unit tests; `allow_bridge=false`, no live daemon / editor was contacted.

## 1. Action contract

| action | params (legacy first, then new optional) | new behaviour when opted in | default path |
| --- | --- | --- | --- |
| `sys.get_document_source` | `maxChars`, `uuid`, `offset`, `withHash` | Explicit `offset` key (including `0`) or `withHash: true` selects the paged shape: `data = source.slice(offset, offset + maxChars)` (UTF-16 code units), `truncated = offset + maxChars < chars`, plus `offset`, `totalChars`, `nextOffset` (`offset + data.length` while more remains, else `null`). `withHash: true` adds `sourceSha256` over the **whole** source UTF-8 bytes. `tail` (last 1024 chars) is only a preview when truncated and is never spliced into `data`. `offset` must be an integer `0..chars` or `BAD_REQUEST`. `withHash` must be boolean. `uuid` guard unchanged (`DOC_NOT_ACTIVE`). | No explicit `offset` key and no `withHash: true` (including `withHash: false` alone): exact legacy keys/values incl. `data` head, `tail`, and the original `truncated to the first …` note; no `offset` / `nextOffset` / `totalChars` / `sourceSha256`. |
| `sch.readback` | `includePrimitives`, `refs`, `offset`, `limit`, `withHash`, `uuid` | `refs`: up to 1000 non-empty strings, deduplicated, exact match on component row `designator`, host order. `offset` (integer ≥0) / `limit` (integer 1..5000) slice the filtered `components` only; `primitives` are never sliced. Any of `refs` / `offset` / `limit` key or `withHash: true` adds `totalComponents` (filtered count before slice), `offset`, `nextOffset`, `snapshotHash`. `snapshotHash` = lowercase hex SHA-256 of `JSON.stringify({kind, components: <all rows read>, ...(includePrimitives ? {primitives: <all primitive rows read>} : {})})` taken **before filtering and paging**. `uuid` must be a string equal to the focused document's uuid or `DOC_NOT_ACTIVE` before any namespace read. `nets` is refused here with `BAD_REQUEST`. | No `refs`/`offset`/`limit` key, `withHash !== true`, no `uuid`: exact legacy shape (`{kind, components, primitives, componentCount, unreadable?, reason?, problems?}`), zero new keys. |
| `pcb.readback` | `includePrimitives`, `refs`, `nets`, `offset`, `limit`, `withHash`, `uuid` | Same as `sch.readback`, plus `nets`: allowed only when `includePrimitives` is truthy (otherwise `BAD_REQUEST`). Up to 1000 non-empty strings, deduplicated; keeps primitive rows whose `fields.Net` is a listed string. Rows without a string `Net` never match; the leading `__meta` row is retained unchanged (`returned` remains the host pre-filter count). `offset`/`limit` still slice components only; `primitives` are filtered by `nets` but never sliced. `snapshotHash` includes all primitives when `includePrimitives` is truthy. | Same frozen legacy shape as `sch.readback`; no new keys. |

`ACTIONS` in `src/boardwise/bridge/protocol.py` carries the new param tuples in the order above,
`risk="read"`, plus `params_schema` / `returns` / `summary` text; `docs/bridge.md` §4 keeps the
same row set with those three cells updated in place.

## 2. Consumers

- Python side: `bridge call` / client forwards the JSON `params` object untouched to the daemon
  (`daemon.py` is not modified and does not filter `Action.params`); the test
  `tests/test_bridge_page_snap_1223.py` drives a fake connector over a real WebSocket on an
  OS-assigned port (never 61190) and asserts the new params reach the connector verbatim and the
  paged/hashed answers come back with `offset` / `totalChars` / `nextOffset` / `sourceSha256` /
  `snapshotHash` intact.
- Connector side: `sysGetDocumentSource`, `schReadback`, `pcbReadback` in
  `connector/src/actions.ts` (`readback` shared helper). SHA-256 is a self-contained pure-JS
  implementation (UTF-8 encoder + FIPS 180-4 compression) with no ambient `crypto` /
  `globalThis.crypto` / `TextEncoder` dependency; it is cross-checked against
  `node:crypto`'s `createHash('sha256')` for empty, ASCII, `"abc"` (known vector), CJK/emoji
  surrogate pairs, and a >1 MB pseudo-random string.

## 3. Default-path freeze proof

- `connector/tests/read-page-snapshot.test.mjs` pins the default key lists and values:
  `sys.get_document_source` with `{}`, `{maxChars: 300000}`, `{uuid}`, `{withHash: false}` and the
  truncated legacy `data`/`tail`/`note` verbatim; `sch.readback` / `pcb.readback` with `{}`,
  `{withHash: false}` and `{includePrimitives: true}` keep exactly the legacy top-level keys and
  component row keys, with no `totalComponents` / `offset` / `nextOffset` / `snapshotHash`.
- Code path: `paged = explicitOffset || withHash === true`; `enhanced = refs/nets/offset/limit
  key present || withHash === true`. When false, the original return construction runs unchanged.

## 4. Negative controls

- Non-focused `uuid` on a paged `readback` call: refused with `DOC_NOT_ACTIVE` before any
  namespace read (`schGetAll`/`pcbGetAll` call counters stay 0); `sys.get_document_source` paged
  calls keep `DOC_NOT_ACTIVE` and never invoke the host reader for a wrong uuid.
- `nets` on `sch.readback` (with or without `includePrimitives`) and on `pcb.readback` without
  `includePrimitives`: `BAD_REQUEST`, never silently ignored; rejected calls read no namespace.
- Invalid `refs`/`nets`/`offset`/`limit`/`withHash`/`uuid`: `BAD_REQUEST`; `offset` in
  `sys.get_document_source` beyond `chars` or non-integer/negative: `BAD_REQUEST`.
- Default calls emit zero new keys (`withHash: false` included).

## 5. Compatibility matrix

| caller / peer | new connector | old connector |
| --- | --- | --- |
| old caller, default params | legacy shape unchanged | legacy shape unchanged |
| new caller requesting paging/hash | new fields returned | old connector ignores unknown params and returns legacy shape without the new fields; callers must detect absence of `offset` / `snapshotHash` / `sourceSha256` rather than assume paging happened |
| `bridge call` on old/new connector | params forwarded verbatim (daemon does not filter `Action.params`) | same forwarding; response lacks new fields |

- Host versions: offline only. V3/V4 editor hosts and `sys_FileManager.getDocumentSource` /
  `pcb_Primitive*` namespaces were not exercised live (no live bridge authorization this batch).
- `unreadable` / `reason` / `problems` keep their original whole-read accounting on enhanced
  calls; they are not reset for a filtered page.
- Single-board / multi-board: orthogonal; no board geometry or document model is involved.
- Rollback: revert the whitelist commit(s) touching `protocol.py`, `actions.ts`, `docs/bridge.md`
  and the two new tests; no data migration or persistent state is written by these read actions.
  No destructive git commands were run in the task worktree.

## 6. Tests and observed results

| command (worktree root unless noted) | summary line |
| --- | --- |
| `npm run typecheck` (workdir `connector/`) | `tsc --noEmit` exit 0 |
| `node build.mjs` (workdir `connector/`) | `boardwise connector: built dist/index.js and dist/esm/*.mjs` exit 0 |
| `node --test tests/read-page-snapshot.test.mjs tests/actions179.test.mjs tests/source-identity.test.mjs tests/readback-page-guard.test.mjs tests/readback-component-value.test.mjs tests/572b-readback.test.mjs tests/doc-actions.test.mjs tests/contract-drift.test.mjs tests/source-guard.test.mjs tests/actions.test.mjs` (workdir `connector/`) | `ℹ tests 169` / `ℹ pass 169` / `ℹ fail 0` |
| `npm test` (workdir `connector/`) | `ℹ tests 993` / `ℹ pass 993` / `ℹ fail 0` / `ℹ duration_ms 4317.67` |
| `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_bridge_page_snap_1223.py` | `2 passed in 0.29s` / `L1 focused passed 1.08s` |
| `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_bridge.py` | `113 passed in 3.94s` / `L1 focused passed 4.74s` |
| `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_bridge_cli.py` | `59 passed in 34.54s` / `L1 focused passed 35.4s` |

>4.1M-char reconstruction: source length 4,150,038; pages at offsets 0, 1,000,000, 2,000,000,
> 3,000,000, 4,000,000 (pageSize 1,000,000); `✔ sys.get_document_source offset pages
> reconstruct a >4.1M-char source including the unreachable middle (84.9012ms)`; concatenated
> `data === source` and contains the marker placed at char ~4,050,017 that the legacy
> `maxChars: 4,000,000` response can never reach.
