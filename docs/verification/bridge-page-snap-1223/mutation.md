# bridge-page-snap-1223 — mutation verification

Target: `connector/src/actions.ts` (tests import the built `dist/esm/actions.mjs`; `node build.mjs`
is rerun after each mutation and after each restore).

Backup: `Copy-Item -LiteralPath connector/src/actions.ts .tmp_mut/actions.ts.bak -Force` before
mutating; restored with `Copy-Item -LiteralPath .tmp_mut/actions.ts.bak -Destination
connector/src/actions.ts -Force`. No `git checkout`/`restore`/`reset`/`stash`/`clean` was used.
SHA-256 before mutation, after restore and final file:

`BAAEF2ADBBA847D58BC5FCD29FAEDC0D0B4F0D09D262873463BD9AED6FCA84F5`

## M1 — paging slice start forced to 0

- Mutation: `const pageStart = offset;` → `const pageStart = 0;` in `sysGetDocumentSource`.
- Command: `node build.mjs` then `node --test tests/read-page-snapshot.test.mjs` (workdir
  `connector/`).
- Red (exit 1): `✖ sys.get_document_source offset pages reconstruct a >4.1M-char source including
  the unreachable middle`; `✖ sys.get_document_source offset/withHash validation and uuid guard`;
  `ℹ tests 10` / `ℹ pass 8` / `ℹ fail 2`.
- Restore: `M1 HASH_RESTORED=BAAEF2ADBBA847D58BC5FCD29FAEDC0D0B4F0D09D262873463BD9AED6FCA84F5`;
  `HASH_EQUAL=True`.
- Green after restore (exit 0): `ℹ tests 10` / `ℹ pass 10` / `ℹ fail 0`.

## M2 — snapshotHash input changed from full pre-filter read to paged/filtered data

- Mutation: hash input `components: wholeComponents` + `primitives: wholePrimitives` →
  `components: pageComponents` + `primitives: keptPrimitives` in `readback`.
- Command: `node build.mjs` then `node --test tests/read-page-snapshot.test.mjs` (workdir
  `connector/`).
- Red (exit 1): `✖ refs filters components by exact designator, in host order, with paging and
  stable snapshotHash`; `✖ pcb.readback nets filters primitives by fields.Net only with
  includePrimitives`; `ℹ tests 10` / `ℹ pass 8` / `ℹ fail 2`.
- Restore: `M2 HASH_RESTORED=BAAEF2ADBBA847D58BC5FCD29FAEDC0D0B4F0D09D262873463BD9AED6FCA84F5`;
  `HASH_EQUAL=True`.
- Green after restore (exit 0): `ℹ tests 10` / `ℹ pass 10` / `ℹ fail 0`.

Final `Get-FileHash -Algorithm SHA256 connector/src/actions.ts`:
`BAAEF2ADBBA847D58BC5FCD29FAEDC0D0B4F0D09D262873463BD9AED6FCA84F5` (identical to the backup).
