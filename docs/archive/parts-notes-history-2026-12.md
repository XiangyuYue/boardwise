# parts 手册历史记录（2026-12 归档）

## 归档元数据

- 来源文件：`docs/parts.md`（基线提交 `9e93f8910cf2618dae4ccdc9668711616c955643`，1293 行）
- 来源小节与原行段（2026-12-22 从正文移出）：
  - 「The fact intake…」/「The manual facts path…」：原 68–173 行
  - 「Bulk addressing: `parts hunt` (520)」及 555/558/521 的设计叙述：原 175–455 行
  - 「Stage three: the reading is handed over, `--apply-facts` (521)」：原 457–572 行
  - 「Stage four: the attempt is declared, `--apply-attempts` (701A)」：原 575–637 行
  - 「The uuid pair, in the same command: `parts add --resolve` (187c)」：原 640–675 行
  - 「Wave 1 (039), and the two rule behaviours it measured」：原 982–1012 行
  - 「Where the identity comes from」/「Harvesting」/「The corrections sidecar」的测量与历史叙述：原 1014–1179 行
  - 「Honest boundaries」：原 1238–1270 行
- 目标路径：`docs/archive/parts-notes-history-2026-12.md`
- 归档日期：2026-12-22
- 敏感信息审查结论：已审查；仅含仓库相对路径、公开器件型号/LCSC C 码、测试名与批次测量，不含密钥、个人目录或真实工程私有数据。
- 提示：**历史记录非当前规则**。当前口径以 [`docs/parts.md`](../parts.md) 为准。

---

## 历史原文：fact intake 与 manual facts path（原 68–173 行）

## The fact intake: `missing` → `add` → curation → the gate (039)

The rules cannot decide anything about a part the shelf knows no facts for, and
until 039 nothing said *which* facts were owed. Three offline commands close that
loop; none of them touches the bridge.

```bash
boardwise parts missing --file board.epro2          # what the shelf owes this board
boardwise parts missing --file board.eprj3 --json report.json
boardwise parts show CH340N                         # one entry, in full
boardwise parts show ic.ch340n --json entry.json
boardwise parts list                               # every entry + which shelf it came from (191B)
boardwise parts add TPL2981-30DBVR --lcsc C9900000001
```

* **`missing`** lists every `U`-prefixed part of a project with the fact keys the
  shelf has not recorded for it, in vocabulary order, and the identity the rules
  will look up (MPN first, then the C-number, then the **device name** —
  `resolve_facts`' exact-match order, so the list and the verdicts can never
  disagree; a name hit is labelled `matchedBy: name`, because it is weaker
  evidence than an MPN or a C-number and must not read the same). **Exit 0
  always**: a non-empty
  list is "the shelf owes work", not a failure. Exit 2 is reserved for an input
  that cannot be read. A part is owed until it records *every* key, which is the
  strict reading — an entry with three of seven keys still lists four. A gated
  candidate's *claim* counts toward the recorded side (the claim is real work
  already done); what the gate withholds is trust, and the row says so with
  `unverified`.
* **`show`** dumps one entry: identity, every fact in full, each provenance line,
  and the gate. Lookup is exact key → exact MPN → case-insensitive either; a miss
  is exit 2 **with** up to five substring neighbours, because "no such part" with
  no "did you mean" is a dead end.
* **`fetch`** (039 批②) gets a datasheet and turns it into a **candidate** entry:
  the engineer's channel is `--file <local PDF>`; otherwise the entry's own LCSC
  links are downloaded (`datasheetPdfUrl` first, then the product page) into
  `.tmp_datasheets/` (gitignored). Either way the PDF's text is dumped page by
  page beside it (`<MPN>.txt`, `<<<page N>>>` markers so a fact can cite its
  page), a narrow extractor proposes `supply_pins` / `required_caps` / `nc_pins`
  records that quote their own line — and the entry is written with
  `facts_trust: candidate` (the extractor has no quote gate, so its output drives
  nothing — see 「The gate」). Two deliberate limits: an entry whose facts already
  drive rules is never overwritten without `--force` (an unverified guess does
  not replace something a human vouched for), and when the extractor proposes
  nothing the library is not touched at all (there is no claim, so the gate stays
  open). The third channel — the vendor's own site — is the AI's, via WebSearch;
  the failure output hands over the queries to start from.
* **`add`** appends a candidate: identity only, `category` empty, no facts,
  `facts_trust: candidate`, `provenance.kind: manual-curation`. A duplicate MPN or
  C-number is refused (exit 2) pointing at `parts show`. The write is a
  **JSON-document** edit — a library-wide re-serialisation would reorder keys
  inside existing entries — so it backs the file up to a `.tmp` sibling, re-parses
  the result with the real validator, and rolls back if the validator refuses.
  `--json` is written **before** the shelf is touched (188B): a json path that
  cannot be opened (a directory, a missing parent, a read-only volume) exits 2 with
  the shelf byte-identical, instead of leaving a moved shelf behind a failed run.

### The manual facts path: `parts add --facts … --verified` (186)

039 built the gate; 186 built the **route through it**. An AI that reads a
datasheet had no first-class way to put what it found into the shelf, so the only
way to close a part's gate was to edit the JSON by hand — and the field reading of
"feed it a PDF" (which only writes a candidate, §above) was that the gate could
not be closed at all.

```bash
# one record at a time …
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --fact 'nc_pins={"pins":["2"],"provenance":"file:acme.pdf p.4"}'
# … or the whole object, which is what an AI writes after reading the PDF —
# with the uuid pair resolved by the bridge in the same command (187c)
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --facts facts.json --verified --resolve
# the pair may still be given by hand instead (a machine with no bridge)
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --facts facts.json --verified \
  --device-uuid <32 hex> --library-uuid <32 hex>
```

* `--facts <file.json>` takes the facts object; `parts fetch`'s
  `<stem>.candidate.json` (`{"label","url","facts"}`) is accepted **as it stands**,
  so what an extractor proposed can be handed straight back in. `--fact KEY=JSON`
  is the same thing one record at a time; the value is JSON because every fact
  kind is a record, not a scalar.
* The facts go through `entry_from_json` — the same validator every entry in the
  file passes — so a fact with no page-cited provenance is refused wherever it
  came from, and a refused entry leaves no bytes behind.
* **`--verified` is the declaration**, and it is never implied: without it the
  facts are a candidate's claim and drive nothing. With it, the entry starts
  driving rules. It needs facts (verifying nothing is not a statement) and, per
  039's schema rule, the uuid pair — the entry must be placeable, so `add` prints
  where those ids come from (`--resolve` on this command, `parts select
  --resolve`, or the entry already on the shelf).
* Facts given for an identity **already on the shelf** update that entry: the
  candidate `parts fetch` left behind is the case this exists for. Identity is not
  touched by that path (a differing C-number is refused), and an entry whose facts
  already drive rules is not overwritten without `--force` — the same guard
  `fetch` applies.
* The duplicate check reads the **merged** shelf, not only the file the write
  lands in (192C). A part the exe's own shelf already carries is a duplicate too,
  and gets the same refusal: without `--force`, a hit on the *bundled* shelf is
  never shadowed, because a candidate keyed on the same MPN / C-number wins the
  merge (191B) and takes the curated entry's verified facts with it. `--force`
  writes your entry into the user's shelf, and the output names the bundled entry
  it overrides.

The same flow is what the report's 未审器件 section points at: **给 PDF ≠ 清闸**.

---

## 历史原文：Bulk addressing: parts hunt（520/555/558/521 的设计与测量）（原 175–455 行）

### Bulk addressing: `parts hunt` (520)

`fetch` answers one part at a time, which does not scale to a board with forty.
`hunt` is the same pipeline over a whole board, split so that the deterministic
half stays here and the half that needs a search engine becomes a **work order**
rather than a guess.

```bash
# stage one: classify every part, fetch what the catalog can give, write the work order
boardwise parts hunt --file board.epro2 --out .tmp_hunt

# CI / a board whose identity may not leave the machine: zero calls, work order only
# (C-number parts come back `deferred-online` — the tool could fetch them itself)
boardwise parts hunt --file board.epro2 --out .tmp_hunt --offline

# stage two: hand the found URLs back in — same download / extract / land path
boardwise parts hunt --file board.epro2 --out .tmp_hunt --apply answers.json

# stage three: hand the facts **you read out of the .txt** back in. Every quote
# must appear verbatim on the page it cites, or the claim is refused outright.
boardwise parts hunt --file board.epro2 --out .tmp_hunt \
    --offline --cache ~/.boardwise/datasheets --apply-facts facts.json

# stage four: declare a part you really searched (or really read) and still could
# not solve. Effort evidence only — no facts, no shelf, no verdict change.
boardwise parts hunt --file board.epro2 --from-report .tmp_checkup/report.json \
    --out .tmp_hunt --apply-attempts tries.json

# land the extracted candidates on a shelf (never the default: a batch run must
# not quietly edit a curated file)
boardwise parts hunt --file board.epro2 --out .tmp_hunt --shelf ~/.boardwise/parts.json
```

**Two entries added in 555: the live board, and the report's own worklist.**
Neither is a second pipeline — both end in the same `hunt.execute`.

```bash
# address the project open in the editor (same tier ladder as checkup / review --live)
boardwise parts hunt --live --out .tmp_hunt
boardwise parts hunt --live --project myBoard --out .tmp_hunt

# address only the parts a checkup report says it could not judge
boardwise parts hunt --live --from-report .tmp_checkup/report.json --out .tmp_hunt
```

`--live` reads through `_load_model_online`, the ladder `checkup` and
`review --live` already use, so the model this batch addresses is the model those
commands just reviewed. Only the **`project-file`** and **`per-page`** tiers are
accepted: the `netlist` tier carries connectivity and nothing else — no MPN, no
C-number — so hunting it would write one `no-identity` row per part, a false
statement about parts the editor itself identifies. It exits **3** and names the
two grants that do answer the question (`工程管理 > 下载工程`,
`工程设计图 > 文件导出`) instead. A live report's `board` gains `source`
(`{kind, tier, tierLabel, project, attempts}`); an offline report gains no field
and no byte shape.

`--from-report` takes the worklist a checkup report **already wrote down**
(`needs_datasheet[]`; the row spells its designator under `part`, the seeding
`unreviewed_parts[]` spells it under `designator` — both are read, `designator`
first). An empty worklist is a zero-part report with zero outbound calls, which is
the right answer to "nothing is missing". Everything else is exit **2** rather
than a fallback to the whole board: a report without the key, a section that is
not a list, a row naming nothing, a `--from-report` file that is not JSON, or a
designator this board does not have (report and project disagree — the cost of
guessing is forty outbound calls nobody asked for). `--limit` applies **after**
the filter, so `--limit 1` answers about the first *missing* part, not the first
part on the board.

**The worklist and source are recorded, not only consumed (701).** A `--from-report`
run writes `board.fromReport = {"path": <absolute report.json>, "needsDatasheet":
<the exact rows>, "sourceMatched": true}` into `hunt-report.json`. Before any
catalog/download call, the CLI checks the real checkup `source`: offline requires the
same resolved file path; live requires the same tier and `projectUuid` (legacy/fake
data without a uuid uses its project label). A mismatch is exit 2 with no hunt
artifacts. A minimal old report without `source` stays CLI-compatible but gets no
`sourceMatched`; the DSH final gate refuses it rather than upgrading absence to proof.

The recorded list is compared field by field with the report being delivered, and
`parts[]` must cover every `(designator, mpn/lcsc)` placement in `boards[]` — an
empty identity is a distinct requirement too. A different directory, an older
session, a truncated `--limit` window, only the first identity of a shared
designator, or a re-run report with a new worklist does not match. A hunt report
without these keys is a pre-701 run and proves nothing about the current worklist.

**A designator is a placement, not a part** (555 follow-up; measured on a real
two-board project: a report folded 23 unreviewed placements into 15 designators,
and `U1` is an MCU on 控制板 and a *different* part on 驱动板). Rows are therefore
keyed by `(board, designator, identity)` — the identity being
`hunt.identity_of`'s C-number + MPN pair:

* the **same** identity on two boards is one part: one row, one lookup, one
  datasheet (dedupe is kept where it is true);
* **different** identities under one name are two parts: two rows, each asking
  its own C-number and each labelled with its own `manufacturer MPN` in the
  facts' provenance. Collapsing them wrote a report about 15 parts where 16 were
  placed — the 16th was never addressed;
* `parts[]` in the report may therefore carry the same `designator` twice;
  `counts` counts **parts**, not names, and `notes` says which boards disagree;
* an `--apply` / `--apply-facts` record keyed by **designator only** is refused
  (`unknown-designator`) when two parts answer to that name — a wrong landing is
  worse than a question. Address the part instead (`lcsc` / `mpn`), which lands
  on exactly one identity.

**Candidate sidecars follow the identity.** `<designator>.candidate.json` is the
file a curator hands to `parts add --facts`, and it used to be named by designator
alone — so once two parts share a name, the second identity's file silently
replaced the first's. A designator carrying **one** writable identity keeps that
filename (a single-part board is unchanged); two or more now append the identity
(`U1.C1111111.candidate.json`, `U1.C2222222.candidate.json`), and a name
collision that survives the suffix gets `-2`, `-3` rather than an overwrite. Both
files are written, each with its own facts and its own `manufacturer MPN` label.

### What a part actually owes: the obligation (558)

555's real pilot measured what one template costs. A mounting screw reached the
hunt as `(没有 MPN) datasheet pdf` **and** the local-PDF matcher weakly matched it
to an unrelated MCU's document (`M3螺丝`'s identity token is `m3`, a substring of
`stm32…`), so the row reported 「engineer 有手册」 about a screw; U-designated
connectors were asked for the seven IC facts. Both are the report inventing work.

Every `unreviewed_parts[]` row now carries four additive keys:

| key | values | meaning |
|---|---|---|
| `obligation` | `ic-facts` / `connector-pinout` / `identity-unresolved` / `no-ic-facts` | what this part is waiting for |
| `obligationBasis` | `classify_part`'s basis (`shelf`/`metadata`/`prefix`/``""``) or `mechanical-declaration` | which read decided it |
| `kind` | `classify_part`'s `kind` | never a new `PartKind` |
| `pinoutSource` | `none` (connectors only) | the shelf holds no consumable pin table; **pins on the board are not the manufacturer's pin table** |

Decisions, in this order:

1. **Mechanical** — the part's own words declare it (`螺丝/螺母/铜柱/螺柱/安装孔/
   固定孔`, or English `screw`/`standoff`/`spacer`/`mounting hole` **on a word
   boundary**) → `no-ic-facts`. A part that names itself a terminal (`screw
   terminal`, `螺丝端子`, `接线柱`) is a **connector**, whatever fastens it, and
   nothing else declares a part mechanical: not the `SCREW` prefix, not a `U`
   designator, not an `unknown` kind. Fields read: `device_name`, `Value`,
   footprint. A **declared** connector identity (`classify_part` basis `metadata`
   or `shelf`) outranks a mechanical word beside it — `Mounting Hole Header 2x3`
   is `connector-pinout` — while a `prefix`-only reading is the same hint and
   still yields (`H1 安装孔`, `M3螺丝` stay `no-ic-facts`; 560).
2. **Connector** — `classify_part(component, library=…, pin_floor=False)` says
   `connector` → `connector-pinout`, `pinoutSource: "none"`, `missingFacts: []`,
   and the official queries ask **pinout/引脚定义/脚位图** instead of a datasheet.
3. **Unidentifiable** — not mechanical, **no MPN and no shape-valid C-number**
   (`engines.hunt.is_c_number`, shape only) → `identity-unresolved`, `missingFacts:
   []`. Both halves are required: 555's `EST026` holds `C52878`, so "no MPN" alone
   would file a catalog-associated part as unidentifiable. Whether the catalog
   *knows* the number is the service's answer and is not claimed here.
4. **Everything else** → `ic-facts`: the seven keys, the same queries, unchanged.

A mechanical row also reports all three document channels as `ok: null` +
`applicable: false` (there is no hunt to start), is not matched against
`.tmp_datasheets/` at all, hands over **no** query, and its `question` points at
`parts accept-unknown --reason …` — the honest close is a person writing down
"unknown, accepted". `needs_datasheet[]` no longer carries a `no-ic-facts` facts
seed (that list is what `parts hunt --from-report` consumes) while a reviewer's
explicit `marked` entry for the same part stays; the fold propagates all four keys.

The row is **not** cleared by any of this: `unreviewed_parts[]` keeps it and
`completion.verdict` stays `incomplete`. What changes is the bucket —
`unreviewedByClass` gains `无 IC facts 义务（待人工结案）` (printed first, because
its next step is neither a document nor a reading), and mechanical rows leave
`真缺资料`. `verdict`/`factsTrust` are untouched by this batch: the three
`machine_verified` entries in the 558 pilot remained under
`机器核验待人工确认` until 岳's later manual signoff; the obligation
classification itself never promotes a facts record.

The flag combinations are refusals, not silent choices: `--file` and `--live` are
exclusive, at least one is required, `--project` / `--instance` only go with
`--live`, and `--live --offline` is exit 2 — "read the editor" and "not one
outbound call" are two different claims and a run may not make both.

**The three channels.** Every component is classified by its *own identity field*
(`c-number` / `mpn-only` / `no-identity`). The C-number is matched by shape
(`^C\d{4,}$`), never trusted: measured on `tests/fixtures/llc_board.epro2`, 4 of
its 27 non-empty `lcsc_part` values hold an **MPN**. Those fall through to the
search channel — asking the product endpoint about a part number would spend a
request to learn that the catalog has never heard of it, and the report would
blame the part.

**The work order.** `hunt-plan.json` holds only `{designator, mpn, query}` per
part that still needs a PDF, with `query` always the template
`"<mpn>" datasheet pdf`. A part with no MPN is **not** on the list even though it
also needs a datasheet: there is nothing to search for, and an empty query is a
work item that looks like coverage and is not. Those are counted separately and
named as the engineer's own job.

**Outcomes** (closed set — every one is a different next step):

| outcome | meaning |
|---|---|
| `extracted` | PDF downloaded, and the narrow extractor proposed facts |
| `cached` | an earlier run already downloaded and extracted this identity |
| `pdf-unavailable` | the service answered and the part has no PDF |
| `service-unknown` | the service answered `result: null` — the catalog does not hold this C-number |
| `no-pdf-url` | the answer carries no usable `pdfUrl` (no field, or no `result` object) |
| `download-failed` | what came back was not a PDF (landing page / 404), never handed to the extractor |
| `no-facts` | the PDF **was** read (page count and `.txt` are real) and the narrow extractor found nothing it recognises |
| `parse-failed` | the text reader itself failed on this document (a broken file, or a machine without `pypdf`) |
| `deferred-online` | the tool can obtain this one itself — this run was `--offline`; not a work-order row |
| `needs-search` | an MPN and no PDF, and no address the tool can get: a row in `hunt-plan.json` |
| `no-identity` | neither a valid C-number nor an MPN: only an engineer can supply one |
| `unknown-designator` | an `--apply` / `--apply-attempts` record named a designator this board does not have |
| `search-unresolved` | 701A: an Agent **declared** it searched and found no downloadable PDF — `attempt.trust: agent-declared`, effort evidence, not material |
| `read-unresolved` | 701A: an Agent **declared** it read the cached document and still had nothing usable — same trust, facts untouched |

(`facts-accepted` / `facts-rejected` are stage three's pair and live in that
section's table, because they answer a different question: not "is the document
there" but "does this claim survive the quote gate".)

`no-facts` and `parse-failed` are split because they answer two different
questions and send a reader two different places. Measured on
`tests/fixtures/级联多电平-驱动模块_2026-09-27.epro2` (46 parts, 24 unique
C-numbers, 41 s cold): **45 `no-facts`, 0 `extracted`** — including
`UCC21520DWR`'s 52-page TI datasheet, whose text reads perfectly and whose supply
rails are spelled `VDDA`/`VDDB`/`VCCI`, none of which the extractor's vocabulary
carries. Calling those rows "unparseable" would have sent the reader hunting for
a better PDF that does not exist. The narrow vocabulary is a **known limit of the
extractor**, not a property of the datasheet, and closing it is a separate task.
Note that a missing `pypdf` is *not* reported per part at all: `parts hunt`
probes the reader **once, before the batch**, and exits 2 with an install line
rather than downloading forty PDFs to produce forty rows that blame the files.

`deferred-online` exists because `--offline` used to file every C-number part
under `needs-search`, which put 45 parts the tool can fetch itself onto a work
order read as "go run a search". A work order is advice; advice a re-run answers
for free is wrong advice, and it is worst in the one mode chosen by an operator
who is being careful.

`pdf-unavailable`, `service-unknown` and `no-pdf-url` are deliberately three
values: "the vendor publishes no datasheet", "the number is wrong" and "the
service did not answer" are one line apart in a report and three different phone
calls in a review. Collapsing them is how a tool sends an engineer to search for
a part it never asked about.

**Why a download is checked before it is read.** Both vendors answer a 404 or a
throttled request with a landing page and a 200 status. A text dump of that page
extracts to nothing, and "extracted nothing" cannot be told apart from "this
datasheet is outside the narrow extractor's reach" — so the bytes are checked for
the PDF magic (and `text/*` refused outright) *before* the extractor sees them.
`--apply`'s answers take the same path, for the same reason: a second
implementation of "fetch and extract" would be a second set of failure modes
nobody tests.

**Privacy: only a C-number or an MPN leaves the machine.** The one request the
detail channel can make is `productCode=<C-number>`; the one query text the tool
can *generate* is the template above, and `assert_query_is_safe` refuses anything
that is not that template with the MPN substituted (a designator, a board title, a
net name, a value — each contributes a character outside the allowed set, and a
reordering is refused too, because one template is what produced every query).
Every outbound call lands a line in `hunt-audit.jsonl`
(`{ts, channel, request, http, bytes, sha256}`) whose `request` must be the
C-number or the MPN **verbatim** — never a URL, never a redacted form, because
this file is the only artefact that can prove what was sent. `--offline` makes
both outbound seams unreachable, and a warm cache still answers (a cache is a
local file; the flag forbids the network, not the disk).

**Cache.** `--cache <dir>` (default `~/.boardwise/datasheets`) is keyed by the
part's identity — the C-number first, since one C-number is one part by
definition, while two MPNs differing in case or in a vendor's suffix are not
certainly the same part. Each key is a directory: the PDF, the `<key>.txt` page
dump a curator reads, the per-page JSON, and a small meta file recording the URL
so a cached row can still name where it came from. `--no-cache` moves the store
inside `--out`: this run's downloads travel with its report and the next run
starts from nothing.

**Artefacts in `--out`.** `hunt-report.json` (every part, its channel, identity,
outcome, notes, facts and PDF), `hunt-plan.json` (the work order),
`hunt-report.md` (one page: counts by outcome, then what is left for a human) and
`hunt-audit.jsonl`. Extracted facts also land as `<designator>.candidate.json`
sidecars under `candidates/`, in the same `{label, url, facts}` shape `parts
fetch` writes — so they can be handed straight back to
`parts add --facts`.

**给 PDF ≠ 清闸；自动提取的条目写 `candidate`。** Every entry this command writes
from a **regex extraction** carries `facts_trust: candidate`, and an entry whose
facts already drive rules is never overwritten. A hunt run shortens the shelf's
work; it never closes a part's gate — that still needs a human reading the pages
and moving the tier. (Stage three's `--apply-facts` is the exception, and only
because it has a quote gate: see below.)

---

## 历史原文：Stage three: --apply-facts（521）（原 457–572 行）

### Stage three: the reading is handed over, `--apply-facts` (521)

**Why the extractor is not the answer.** Measured on
`tests/fixtures/级联多电平-驱动模块_2026-09-27.epro2` (46 parts, 24 unique
C-numbers, 15 PDFs obtained): **0 `extracted`, 45 `no-facts`** — `UCC21520DWR`'s
52-page TI datasheet included, and that text reads perfectly. Widening the
extractor's supply-name vocabulary from 11 names to 39 moved it from **0/15 to
0/15**, not one part. The root cause is layout, not vocabulary: a real
recommended-operating-conditions table is in **columns** (`VCCI VCCI Input supply
voltage 3 18 V` — the two numbers separated by nothing but space) while `_RANGE`
only understands an explicit `to`/`-`, and a pin name may sit on a line of its own
(`VDDA,`). **This channel's output is a PDF plus a page-marked `.txt`; the facts
are produced by an AI reading the `.txt`, and the tool's job is to check the
quotes.**

So `--apply-facts <file>` is the third stage, alongside `--apply`'s URL replay.
The answer file is closed:

```jsonc
[
  {
    "designator": "U2",              // or lcsc / mpn — designator > lcsc > mpn
    "facts": {                        // the `PartEntry.facts` schema
      "supply_pins": [
        {
          "pins": ["3", "8"],
          "name": "VCCI",
          "mode": "operating",
          "v_operating": [3, 18],
          // A `provenance` must point back at its source: an `http(s)` URL, or a
          // `file:` path for a datasheet handed over by hand. Writing
          // `C601651.txt, p.4` is refused by the schema gate — measured here, it
          // was the first thing this batch's own example answer got wrong.
          "provenance": "file:C601651.pdf, p.4"
        }
      ]
    },
    "quotes": [                      // evidence, one per cited page
      {"page": 4, "text": "VCCI 3 P Primary-side supply voltage."},
      {"page": 5, "text": "VCCI VCCI Input supply voltage 3 18 V"}
    ]
  }
]
```

Measured end to end on the real board (`--offline`, zero outbound): those quotes
came back `facts-accepted 1` and landed one candidate sidecar; changing the last
quote to `3 19 V` came back `facts-rejected 1` with `refusal: quote-not-found`,
`facts: {}`, and **no `candidates/` directory at all** — not an empty file, not a
written-then-deleted one.

An unknown key anywhere in that file is a **file** error (exit 2), not a
per-record refusal: a misspelt `quote` that was ignored would turn a
well-evidenced claim into a refused one for a reason its author cannot see.

**Four gates, and what each one is for.** In the order they are checked:

1. **Schema** — `core/parts.py`'s own `_facts_from_json`, not a second copy, so
   nothing is accepted here that the shelf would then refuse to load. Checked
   first because a claim the loader cannot represent has no pins to look for.
2. **Page numbers** — `page` must be within `1..len(pages)`. A citation past the
   end of the document points at evidence that is not there; clamping it would
   be inventing a citation.
3. **Quotes verbatim** — every `quotes[].text` must appear on the page it cites,
   compared after stripping the ends and folding runs of whitespace into one
   space. **Folding is the only relaxation**: a text layer wraps an 80-character
   cell across two lines, and a quote crossing the wrap is still that sentence;
   but case, digits, units and order are compared exactly, because those are the
   characters a hallucinated table gets wrong while looking right. This is the
   one mechanism that stops "an AI writes a plausible-looking pin table", so it
   has a test that proves **one changed character is refused**, and that test is
   mutation-verified (turn the comparison off and it goes red).
4. **Pins printed somewhere** — each pin a fact names must occur in the document
   as a standalone token. **Occurrence only, never semantics**: the tool does not
   check that pin 16 is really VDDA, because that is a reading of the circuit and
   a tool pretending to it is the confident-garbage generator this stage exists
   to avoid. What it does catch is the cheap failure — pins invented for a pin
   count the package does not have.

Outcomes, and what lands:

| outcome | meaning |
|---|---|
| `facts-accepted` | every quote was found verbatim on its page; the facts land as a **candidate** |
| `facts-rejected` | a gate said no; **nothing** lands — no shelf entry, no sidecar |

A refusal names its gate in the report's `refusals` field and in the markdown:
`quote-not-found`, `page-out-of-range`, `pin-not-in-document`, `schema`,
`no-document` (stage one never got this part's PDF, so there is nothing to check
the claim against — not a judgement on the quote), `duplicate-claim` (one part,
two claims in the same file; the second would silently win).

**`--offline` is the point of this stage, not a limitation.** Everything the gate
needs is a UTF-8 page dump already on disk, so `--offline --apply-facts` works and
makes **zero** outbound calls — which is what makes this route usable on a board
whose identity may not leave the machine. There is a test for exactly that, and
its seams raise if called.

**Accepted is not verified — 522 made it `machine_verified`.** The gate checks
the *evidence*, not the *conclusion*: "this sentence is on page 5" is a claim a
machine can settle, "VDDA supplies driver A" is not. So an accepted claim lands as
`facts_trust: machine_verified` with provenance kind `hunt-read` (distinct from
`hunt-extract`, so a reader can tell whose reading it was):

* its facts go into `facts` (the **calculation** rules read them: current,
  derating, spacing, dropout, ranges);
* the connectivity / safety / isolation rules still answer UNKNOWN for it,
  because those draw a conclusion and no quote check supplies a signature;
* every finding it drives carries 「参数来源：机器核验（…），**未人工确认**」;
* `facts_verified` reads `False` (no human has signed), so the part stays on the
  未审 list under the `机器核验待人工确认` bucket and `completion.verdict` does not
  become `complete` because of it. Moving the tier to `verified` is the review.

A refused claim writes no `candidates/<designator>.candidate.json` — the sidecar is
the artefact someone hands to `parts add --facts`, and a file that exists for a
refused claim would walk past the gate it just failed.

---

## 历史原文：Stage four: --apply-attempts（701A）（原 575–637 行）

### Stage four: the attempt is declared, `--apply-attempts` (701A)

Stages one to three ask the tool or the reader to *produce* something. A part
that is genuinely not published needs a fourth answer — **"somebody tried, here
is what they tried, and it is still open"**. Without it a review cannot tell
"nobody has looked yet" from "the vendor publishes nothing", and the only way to
close a board is to pretend.

`--apply-attempts <file>` takes a closed list:

```jsonc
[
  {
    "designator": "U1",        // at least one of designator / lcsc / mpn
    "lcsc": "C12345",          // optional, and the precise locator when the name is shared
    "mpn": "UCC21520DWR",      // optional
    "stage": "search",         // search = 找过没找到；read = 读过没读出来
    "reason": "为什么仍未解决",
    "evidence": ["实际查询词 / 查过的来源，或读过的缓存文档与页码"]  // 至少一条非空
  }
]
```

* A malformed record is a **file** error (exit 2, no report written): an unknown
  key, a missing/blank `reason`, an empty list or a blank entry in `evidence`, a
  `stage` that is not `search` / `read`, or no locator at all. Closed on
  purpose — a misspelt `evidences` would turn an attempt that really happened
  into one that did not.
* Matching is `--apply`'s identity match, unchanged: a designator that answers to
  two parts on different boards is refused by name (address the part with
  `lcsc`/`mpn`), never resolved to the first row. An unmatched record adds one
  `unknown-designator` row carrying the reason; the other rows are untouched.
* **A declaration may only replace a sentence the tool itself wrote**, and never
  one that already carries an answer:
  - `stage: search` → only `needs-search`, `service-unknown`, `pdf-unavailable`,
    `no-pdf-url`, `download-failed` → outcome becomes **`search-unresolved`**;
  - `stage: read` → only `no-facts`, `parse-failed`, `facts-rejected` → outcome
    becomes **`read-unresolved`**, and only when the document is already in the
    cache; a read with nothing to read is refused as `no-document`;
  - `extracted` / `cached` / `facts-accepted` are `answer-conflict`; anything
    else is `attempt-not-applicable`; the same part declared twice in one file is
    `duplicate-attempt`. **Every refusal keeps the old row and appends its
    reason** — nothing is silently overwritten, and nothing silently succeeds.
* What lands is `parts[].attempt = {stage, reason, evidence, trust:
  "agent-declared"}` on those rows only. The row is a **copy**: the declaration
  does not carry the old row's `facts` / `quotes` / `refusals`, but keeps `url`
  and the cached `pdf`, because that is where the attempt was made and what a
  reviewer re-checks. No other row gains the key.
* `agent-declared` is the third tier after `candidate` and `machine_verified`:
  **effort evidence, not material.** It writes no facts, no shelf entry, no
  `candidates/` sidecar and no audit line (nothing left the machine), and it
  clears neither `needs_datasheet` nor `completion.verdict`. `search-unresolved`
  rows also drop out of `hunt-plan.json` — re-running the same search will not
  conjure a document — and are named in the report's `notes` instead, so "the
  plan is silent" cannot be read as "nobody looked".
* Both outcomes join `OUTCOMES` and `counts`, so the four artefacts keep their
  names and a reader diffs the vocabulary in one place.

**Not a pass and not a promise.** The review-side hard flow built on this allows
an **incomplete** delivery over `search-unresolved` / `read-unresolved` /
`no-identity`; it does not make the part reviewed, does not demand facts, and
cannot be satisfied by anything but a real hunt run. See
[`review-sop.md`](../review-sop.md) §3.1②.

---

## 历史原文：The uuid pair: parts add --resolve（187c）（原 640–675 行）

### The uuid pair, in the same command: `parts add --resolve` (187c)

The 186 flow still had one step in it that needed the bridge by hand: the uuid
pair 039's schema demands of an entry a rule acts on. `--resolve` asks the
library for it **while writing the entry**, so the whole intake is one command:

```bash
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 \
  --facts facts.json --verified --resolve
```

* The search is `lib.device.search`, keyed on the **C-number first** (an exact
  key: 013 F4 measured `supplierId` as the only property this host indexes) and
  on the **MPN** when that finds nothing. Exactly one item must carry the term —
  zero hits and several hits are both refusals, and the refusal **lists what the
  search returned** (fields as the items spell them) rather than saying "no such
  part". An item that carries only half the pair is refused too: the schema wants
  both, and a half-pair written now is a refusal moved later with the reason lost.
* **Offline is a refusal, never a guess** (exit 2, and the manual flags are named
  in the message). An invented uuid passes the schema and fails on the board,
  which is the one outcome nobody can debug from the shelf.
* An explicitly given `--device-uuid` / `--library-uuid` **wins per field** — so
  `--resolve` fills only the half that is missing, and with both given the bridge
  is not asked at all (nothing to fill, so no reason to need a network). On an
  entry that already carries the pair, the resolved ids write over it exactly as
  the two flags would: the pair is the placement ids, not the identity, and
  "identity is not touched by a facts write" is about key/MPN/C-number.
* The same lookup is what `parts select <query> --resolve` does for an online
  pick; the difference is the destination: `select --write` appends a
  `catalog-select` entry, `add --resolve` writes the entry the AI is curating.
  `select --write` **without** `--library` resolves the destination the same way
  `add` does — the repository's `blocklib/parts.json` from a checkout, the user's
  own `~/.boardwise/parts.json` when frozen (188B, 187B 遗留4: the write used to
  be handed a literal `None` there, i.e. a `TypeError` in the middle of the
  flow), so the entry always lands in the shelf the review reads back.

---

## 历史原文：Wave 1（039）与两条规则行为的测量（原 982–1012 行）

### Wave 1 (039), and the two rule behaviours it measured

Five ICs the boards actually place were curated: **CH340N** (`ic.usb-uart`),
**SN65HVD230DR** (`ic.transceiver`), **TLV9062IDR** (`ic.opamp`),
**REF2033AIDDCR** (`ic.reference`), **MPU-6050** (`ic.sensor`). The last four
classes were added to `CATEGORY_VOCABULARY` for them: the rules' subject test is
"category starts with `ic`", so a curated IC with no word for its class would have
read as *unclassified* — the opposite of what the entry is.

Every fact cites its own page, and each entry records only what its source states.
Notably **not** recorded: CH340N pin 4 (unlisted in the manual's SOP-8 column, and
"unused pins may float" is not a declaration), MPU-6050's CLKIN/FSYNC ("connect to
GND **if unused**" — a rule cannot see whether it is used), and SN65HVD230's RS
mode select (a choice, not an obligation).

REF2033AIDDCR came through curation **gated** for one round: its facts were
complete and cited, but the VIN bypass requirement made `decap-required-caps`
report "no grounded capacitor found" on 毕设FOC驱动板, where C34 sits between VIN
and AGND with an undeclared value. Both behaviours behind that report were
pre-existing rule defects, and both are now fixed in `rules/decap.py`
(039 批①b), which is why the entry is verified and driving:

* a capacitor with **no readable value** is now a candidate whose value cannot be
  established (`unreadable` → UNKNOWN, naming the capacitor), instead of not
  being a candidate at all and reading as "there is no capacitor here";
* a capacitor whose **both terminals are on the same net** no longer counts as a
  grounded candidate — a candidate must *bridge* the net to a different ground
  net — and such a capacitor gets its own WARN saying it bridges nothing;
* and when the protected pin's **own net is a ground net** (the thesis board's
  U5 pin5 on AGND) the rule decides nothing: UNKNOWN, naming the fact. It used to
  answer OK there, because a ground net is full of "grounded" capacitors.

---

## 历史原文：Where the identity comes from / Harvesting / The corrections sidecar（原 1014–1179 行）

## Where the identity comes from

Two formats can carry a board's part identity, and they carry it in different
places. `parsers/board_source.py` reads both and picks by suffix; the harvest
never has to know which it was handed.

| | `.eprj2` (local project) | `.epro2` (export) |
|---|---|---|
| containers | SQLite: `documents` / `components` / `devices` / `attributes` | ZIP: one `.epru` record stream |
| document payload | `"base64" + base64(gzip(array records))` | `{envelope}||{body}|` lines |
| library devices | `devices` rows + the `attributes` table | `DEVICE` documents' `META.attributes` |
| the library's ids | `devices.source` = `"<libraryDocUuid>|<libraryUuid>"` | `META.source`, the same form |
| footprint name | `components.title` (**case-folded**) | `FOOTPRINT` `META.title` (**as the library spells it**) |
| placements | the schematic document's array records | the `SCH_PAGE` document, via `_split_page` |

**A local project is not one shape**, and that is the measurement that made this
task possible:

| table | edit-log-only project | locally-saved project |
|---|---|---|
| `documents`, `components`, `devices` | 0 rows — state is in the encrypted edit log | populated |
| `attributes` | 0 rows | **the library metadata**: `Supplier Part` (the C-number), `Manufacturer Part`, `Datasheet`, the electrical parameters |

So 004's reconnaissance ("a local project does not carry library metadata") was
true of *that* file and is not a property of the format. Where the attributes
live is the finding that matters, and it decides what a board can contribute:

* **locally-saved** → full identity → harvestable;
* **edit-log-only** → no LCSC, no MPN, no footprint → **cannot seed a library**.
  The fix is "re-save it locally, or export `.epro2`", not "decrypt harder" —
  the encrypted stream is not where the attributes would have been.

That advice was followed on 2026-09-16: the two boards that could not be read as
local projects came back as `.epro2` exports, and the same boards then yielded
**47 and 15 entries**. The measurement is in
`tests/test_board_source.py::test_the_same_board_is_unharvestable_as_an_edit_log_and_fine_as_an_export`.

Two traps the readers document rather than work around:

* a **body-less record** ends an attribute run, as does any element that is not
  `ELE_PLACEHOLDER` or `LINE` — the `.epro2` reader does not re-derive this, it
  calls the proven `_split_page`. A hand-rolled version found "85 placements"
  that were a *different* 85;
* the local-project reader parses only fields whose position is confirmed on the
  real files (`["ATTR", id, parentId, key, value, …]`). Guessing an array index
  is how a wrong answer arrives looking like a right one.

## Harvesting

```bash
python tools/harvest_parts.py \
    --out blocklib/parts.json          # offline; no network, no editor
python tools/harvest_parts.py --check                 # re-harvest and diff
python tools/harvest_parts.py --verify                # also ask the library
```

The boards come from `blocklib/harvest.sources.json` — a JSON array of
repository-relative paths — unless `--sources` names them. That file is the
single source the tests read too, so the shipped command, the shelf and the
suite cannot name three different sets of boards. Naming `--sources` yourself
still works; private source boards (e.g. a local `blocklib/sources/` directory,
**never committed** — real project containers stay off the repo) are picked up
the same way.

Rules the tool keeps:

* **Walk the components.** Only devices the schematic *places* are harvested; an
  unused library device has no designator and so no provenance.
* **An abstract device is not a part.** `Res_0603` / `CAP_0402` carry a `Value`
  and a `Supplier Footprint` but no C-number — they are the shape that caused
  006b's "library swap". They are **reported** (so the gap is visible) and never
  curated.
* **Merge by C-number, keep the history.** The same part on two boards is one
  entry, and `provenance.designators` accumulates `U10@smart_pillbox` and
  `U8@thesis_FOC_board` — that track record is the confidence signal. Merging is
  what makes re-running the tool idempotent.
* **A conflict is recorded, not resolved.** Two boards disagreeing about a field
  keeps the first (deterministic) value and gains a note naming both.
* **`--verify` is the only thing that may mark a name verified**, and it starts
  from the **device**: `lib.device.get(device uuid, library uuid)` →
  `item.association.footprintUuid` → `lib.footprint.get(that, library uuid)` →
  the name. One chain per distinct device, not per placement. Asking
  `lib.footprint.get` with the footprint uuid the *project* holds fails on the
  live library — the same fact 006b measured for project-local symbol uuids — and
  that was the first version's bug, so the failing shortcut is written down here
  rather than merely removed. The library's spelling is adopted because that is
  the vocabulary a consumer must use; a difference is recorded.

Measured 2026-09-30 by `python tools/harvest_parts.py --check` with no
`--sources`, over the six boards in `blocklib/harvest.sources.json`, in the
formats they arrived in: `smart_pillbox` → 13 entries, `thesis_FOC_board` → 41,
`ProPrj_高速电机控制器_2026-09-16` (`.epro2`) → 60,
`ProPrj_ROBOT ctrl FOC_2026-09-16` (`.epro2`) → 19,
`ProPrj_智能药箱_2026-09-17` (`.epro2`) → 13,
`ProPrj_毕设FOC驱动板_2026-09-17` (`.epro2`) → 35; shared parts merge, so the
shelf holds **109 entries**. The two edit-log-only `.eprj2` files are still
passed to the tool and are still skipped with that reason — the same boards,
harvested and refused, side by side in one report. `CH340N` (C2977777) is on
**all six**, which is the strongest provenance in the file.

**The glob this section used to print cannot rebuild the shelf.** It matched
four `.eprj2` files, two of which are the edit-log-only ones, so it harvested
`smart_pillbox` + `thesis_FOC_board` alone: measured 2026-09-30, **52** entries
against the shelf's 109 — 57 short — and it did not even get that far, because
`C369933` (AMS1117-3.3) is on no glob source and the sidecar's `curated` record
for it is a field overlay rather than a whole entry, so the run died at
`harvest_parts: curated[C369933]: 'key' is required and must not be empty`
(exit 2, nothing written). Both facts are the reason the source list is a
committed file now.

**A case-only spelling difference is not a conflict.** The same footprint arrives
as `R0603` from an export and `r0603` from a local project (the editor case-folds
document titles). The case-preserving spelling is kept, because the library's own
spelling is the mixed-case one — 006b read `R0402` straight out of
`lib.footprint.get`. An entry whose *only* source is a local project keeps the
folded spelling and gains a note: nothing is upper-cased without a second
spelling to compare against, which is the same rule that refuses to guess a
footprint name in the first place.

Provenance records the source **relative to the repository**, so the committed
file does not embed anyone's home directory. A `provenance.source` that names
several boards is a **sorted set of labels**, not a log: the order the operator
lists `--sources` in must not change the artifact, and a provenance list has no
meaningful order to preserve.

## The corrections sidecar

```bash
python tools/harvest_parts.py --rehome                     # needs the bridge
python tools/backfill_datasheets.py                        # needs the network
python tools/harvest_parts.py --verify                  # writes the library
```

Two facts about a part are **not in any board**, and both are kept in
`blocklib/parts.corrections.json` rather than edited into the library — the same
rule as the golden fixture's overrides: `blocklib/parts.json` stays a
deterministic function of *sources + corrections*, so an offline `--check` still
means something.

| Section | What it holds | Why it cannot come from a board |
|---|---|---|
| `identity` | the device/library uuid pair of the two entries whose stored library uuid is a library **name** (`"FOC"`, a personal library) | `lib.device.get` rejects that pair (`found:false`, measured), so nothing can be resolved from it. Re-anchored by C-number through `lib.device.search`, which accepts an item only on an **exact, unique** match |
| `datasheets` | the datasheet **PDF** link per C-number | a board declares a datasheet *web page*; the file link exists only on the product page |

Measured 2026-09-17 against the live endpoints:

* `--rehome` candidates: exactly two entries, `ic.drv8350srtvr` (C2861195) and
  `ic.hb04n090s` (C49423996). The candidate rule is local and checkable (the
  library uuid is not 32 hex characters), so "which entries need re-anchoring" is
  reproducible without the bridge. `--rehome` writes the sidecar **and nothing
  else**; the library is refreshed by the next `--verify` run, which applies the
  sidecar *before* asking the bridge — asking about the board's original pair
  would answer `found:false` for exactly the entries the correction exists for.
* `--backfill-datasheets` (the tool is `backfill_datasheets.py`):
  `GET wmsc.lcsc.com/ftps/wm/product/detail?productCode=<C>` → `result.pdfUrl`.
  **82 of 85 filled.** Three answers are not links, and all three are reported
  rather than papered over: `C160183` exists with no `pdfUrl`; `C22369707` and
  `C9900097986` answer `{"code":200,"result":null}` — the catalog does not know
  those C-numbers. The last one is worth a second look upstream: it is a
  **ten-digit** C-number on `conn.mx1_25_lt_3` (an MX1.25 connector harvested
  from the ROBOT/高速 boards), which is not a shape the catalog issues.

`Verified ⟹ resolvable` is enforced by the schema, not by convention: an entry
claiming `footprint_name_verified: true` with a library uuid that cannot be a key
is rejected at load (`core/parts.py::entry_from_json`), because the only route to
that answer runs through a pair the library accepts.

---

## 历史原文：Honest boundaries（原 1238–1270 行）

## Honest boundaries

* **The `.epro2` path is exercised on real exports** (four of them, including
  the two supplied on 2026-09-16); the `.eprj2` path on two. Nothing about the
  harvest is a guess.
* **The live catalog and the product endpoint have both been called for real, by
  a person holding the network** (2026-09-17: the product endpoint on 85
  C-numbers). The JLC SMT *search* endpoint — the one `parts select --online`
  uses — is still recorded-shape only: its request/response keys come from the
  reference implementation's 2026-09 notes, and the client is written so a
  different shape produces empty fields plus a note rather than a silent empty
  list.
* **`--verify` has run against a live editor** (2026-09-16, on the machine:
  83 of 85 names upgraded, 48 folded spellings corrected). `--resolve` is
  implemented and stub-tested, and its item shape is pinned by the connector's
  documentation (`supplierId`, `footprintName`, `footprintUuid`) — which the
  same live run confirmed.
* **`parts add --resolve` (187c) is offline-tested only.** Its C-number rung is
  the same `lib.device.search` call `select --resolve` makes, and its MPN rung
  reads `name` — the field 180 measured the host naming a *device* by (it found
  `Ground-<net>` that way). Which fields a hit carries is **not** verified on
  this host, so nothing is assumed: the field that matched is reported
  (`matched_by` + `matched_key`), a refusal quotes every item's fields verbatim,
  and half a uuid pair is refused rather than completed.
* **`--rehome` has never run against a live editor.** It is implemented,
  stub-tested (including the three refusals: ambiguous hit, non-uuid answer,
  transport failure), and its two candidates are measured from the artifact. The
  live run is Kimi's step, and it is a two-command sequence:
  `--rehome` then `--verify`.
* **`C22369707` and `C9900097986` remain unresolved** at the source: the catalog
  does not know them, so their entries keep the boards' identity and no PDF link.
  Nothing is invented for them.

---
