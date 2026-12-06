# 700AI — `boardwise draw preflight`: the read-only landing contract

## Why

The landing flow took 35+ minutes because the same six facts were each found
*after* a compile or a write: which page, how big its sheet really is, whether
the **project-level** designator pool was read, whether this process may write
the project, which blank page a "new" drawing should reuse, and whether a saved
layout is the schema the next command consumes. This batch freezes the correct
order as a read-only command and as this contract. It does not write EDA, does
not change the compiler/layout algorithms, and does not add a second builder.

## The one default chain

```
profile → boardwise draw preflight → draw compile → draw plan → draw apply
        → readback → render → draw lint
```

`profile` means the symbol profile was measured on the real machine first
(editor has no library-geometry readback). `preflight` must pass (`ok=true`)
before `compile` whenever the drawing is bound to a live page. Each later step
refuses; none guesses.

What to do when a step fails:

| step | failure | action |
|---|---|---|
| profile | unmeasured symbol | measure `--profiles` on the machine; do not land |
| preflight | exit 2 | fix the unreadable environment/input (daemon, connector, window, page source, export, layout); nothing was compiled |
| preflight | exit 4 | fix the named precondition (focus, write policy, page identity/blank page, sheet size, designator); `nextCommand` is absent |
| compile | exit 5 / `ok=false` | read the four categories; fix the circuit/presentation, not the sheet |
| plan | exit 5 / 3 | fix the stale digest/guard or the live page binding |
| apply | exit 2/3/4/5 | nothing is saved on a refusal; fix the named guard; do not retry blindly |
| readback/render | disagreement / no image | the run is not accepted; do not present the drawing |
| lint | ERROR | fix and redraw; WARN/INFO are disclosed, never hidden |

## Command

```
boardwise draw preflight [--page UUID] [--project NAME_OR_UUID]
                         [--instance KEY] [--port N] [--layout PATH]
                         [--new-page] [--keep-names] [--json PATH]
```

Read-only: no `compile`, `plan`, `apply`, `discard`, no `sch.*` write, no save.
It may move focus to read a page; it restores the original page before exiting.
Multiple editor windows are addressed only through `--project`/`--instance`.

Exit 0 = every check read and passed; 2 = the live environment or an input could
not be read; 4 = the checks ran and refused. `nextCommand` exists only at 0.

## Checks, in order

1. daemon/connector reachable; the addressed window is unambiguous; `ping`
   versions readable; `sys.identity` says the editor's focus layers agree.
2. The **current CLI process's** `BOARDWISE_WRITE_PROJECTS` (or the daemon
   default `test,test2` when unset) contains the project name **or** uuid.
   Missing → exact value to set and "the daemon must be restarted with it".
   This is not proof of the daemon's own environment; `draw apply` re-checks.
3. Page identity: `--page` must exist and be a page; `--page` and `--new-page`
   are mutually exclusive. Without a page, scan the focused schematic's pages by
   geometry: 0 provably empty = creation allowed but the sheet is unknown (no
   A4 default); 1 = reuse and bind it; more = named ambiguity. A non-empty page
   is never counted as blank; an unreadable page is never counted at all.
4. Sheet: `sys.get_document_source` → `sheet_attrs_from_text` → `Width`/`Height`
   → `pageBox=(0,0,W,H)` and `title_block_from_sheet_attrs` keep-outs. A page
   that states no usable size is `page-size-unreadable` (exit 4). A page
   document's declared `pageBox` that differs is `page-size-mismatch`, naming
   the live and declared boxes.
5. Pool: page geometry ∪ live project export through
   `addcomponent.designator_pool`. An unreadable export refuses; a page-only
   pool is not a pool (036b).
6. Optional `--layout`: only `boardwise-layout-plan` or
   `boardwise-page-layout-plan`; page box compared when declared; designator
   preview from the pool, with `--keep-names` collisions refused by name.

## Output

`ok`, `checks[]`, `problems[]` (`code` + `message` + `action` + `kind`),
`pageUuid`, `projectUuid`/`projectName`, `pageBox`, `keepouts`, `sheetAttrs`,
`pool`/`poolSource`, `designators[]` (layout only), `layout`, `identity`,
`versions`, `writeAuthorization`, `nextCommand` (0 only), `notes`.

`nextCommand` is the `draw compile` template carrying the measured
`--page-box`; the three spec paths are placeholders because preflight
intentionally does not read them.

## Acceptance

- A3 and A4 pages report their own box; an unstated size refuses and never
  defaults to A4; a page-document box mismatch names both.
- Blank-page scan 0/1/many; `--new-page` beside one blank gives the reuse
  command; a foreign layout schema is refused before the bridge.
- Project-level pool visible; `--keep-names` collision names the part.
- No connector = exit 2; wrong `--page` = exit 4; focus inconsistency = exit 4.
- `nextCommand` is null in every refusal (temporary mutation makes the positive
  cases red).
- `docs/draw.md`, both boardwise skill copies and both boardwise-draw skill
  copies carry the same chain; `tests/test_doc_claims.py` pins it.
