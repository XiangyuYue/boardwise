# The curated part library and selection
`blocklib/parts.json` is the deterministic shelf: one entry per verified real part, with identity, footprint,
parameters and page-cited datasheet facts. This manual documents the shelf, its commands, the trust gate the
rules read, and the picker. Measurements, superseded plans and batch history are in [the 2026-12
archive](archive/parts-notes-history-2026-12.md) — history, not rules.

## What is on the shelf
`blocklib/parts.json` — one entry per **verified real part**:

| Field | Meaning |
|---|---|
| `key` | `<shelf>.<slug>` — `res.5k1_0402`, `ic.stm32g431rbt6`. Unique; ambiguous slugs get the C-number appended |
| `value` | the schematic value (`470Ω`, `100nF`), verbatim |
| `mpn`, `lcsc`, `manufacturer` | the identity: manufacturer part number, LCSC C-number, maker |
| `deviceUuid` + `libraryUuid` | the pair `lib.device.get` / `sch.place_component` need. **The library's** device uuid, not the project-local one (a project-local uuid answers `found:false`) |
| `footprint_name` | the **library** footprint name (`R0402`) — never the human label (`0603`) |
| `footprint_name_verified` | `true` only after the bridge confirmed it, `false` if it could not be read, `null` if nobody has asked |
| `params` | electrical/mechanical parameters **verbatim, units kept** (`"Resistance": "5.1kΩ ±1%"`). No normalisation |
| `datasheetUrl`, `datasheetPdfUrl` | declared by the source; the PDF URL is empty when the source has none, rather than guessed |
| `basic` | JLC basic-part flag: `true`/`false` **with evidence**, `null` without |
| `category` | electrical class from the vocabulary — absent means "not classified", which a rule reports as UNKNOWN rather than guessing from the designator |
| `category_trust` | **who signed that class (527D)**: `verified` / `machine_verified`, written **only when it is not `verified`** (an absent key means a human). Set by `parts classify` |
| `category_provenance` | the evidence behind a machine-verified class (527D2): `{"source": <http(s) or file:>, "page": <int>, "quote": <str>}` — the three flags `parts classify --from/--page/--quote` ran through 521's gate. Written **only when there is evidence** |
| `facts` | datasheet claims (`supply_pins` / `required_caps` / `nc_pins` / `must_connect` / `pull_required` / `ldo` / `led`), each with its own page-cited provenance. An `ldo` record may carry optional `fixed_output` (`{"volts": 3.3, "provenance": "…, p.3 …"}`): the domain inference quotes that page instead of decoding the part number |
| `facts_trust` | **the trust tier (522)**: `candidate` / `machine_verified` / `verified`. Written **only when it is not `verified`**, and an absent key means `verified`. See 「The gate」 below. 039's boolean `facts_verified` is still read, and remains the entry's read-only attribute |
| `provenance` | `kind` (`board-extract` / `catalog-select` / `manual-curation` / `hunt-read` / `hunt-extract`), `source`, and `designators` — the accumulating track record |
| `notes` | anything a reader must know: a corrected footprint spelling, an unrecognised part class, a disambiguated key |

`basic` and `footprint_name_verified` are deliberately **tri-state** (`true` / `false` / `null`): "no
evidence" and "no" are different answers.

### Two shelves, one reading (191B)
A frozen exe has two shelves: the bundled `resources/blocklib/parts.json` (read-only) and the user's
`~/.boardwise/parts.json` (`BOARDWISE_HOME` wins over `~`), which `parts add` / `parts fetch` write. The read
is the pair — the user's first, the bundled underneath — and the write target stays the user's file. The merge
key is the **part** (shelf key, MPN or C-number): the user's entry wins for the same part, everything else on
the exe's shelf stays visible. An explicit `--library` names one shelf and is never merged. `parts list`
labels each row `user`, `builtin` or `user-overrides-builtin` (`-` from a checkout); `--json` carries
`entries[].source`, `shelfPaths`, `originCounts`.

```bash
boardwise parts list
boardwise parts list --query CH340N
boardwise parts list --category ic --json
```

## The fact intake: `missing` → `add` → curation → the gate (039)
The rules cannot decide anything about a part the shelf knows no facts for. Three offline commands close the
loop; none touches the bridge.

```bash
boardwise parts missing --file board.epro2
boardwise parts missing --file board.eprj3 --json report.json
boardwise parts show CH340N
boardwise parts show ic.ch340n --json entry.json
boardwise parts add TPL2981-30DBVR --lcsc C9900000001
```

* **`missing`** lists every `U`-prefixed part with the fact keys the shelf has not recorded (vocabulary order)
  and the identity the rules will look up: MPN, then C-number, then **device name** — `resolve_facts`'
  exact-match order, so list and verdicts cannot disagree; a name hit is labelled `matchedBy: name`. **Exit 0
  always** (a non-empty list is "the shelf owes work"); exit 2 is an unreadable input. A part is owed until it
  records *every* key; a gated candidate's claim counts as recorded work and the row says `unverified`.
* **`show`** dumps one entry: identity, every fact, provenance, and the gate. Lookup is exact key → exact MPN
  → case-insensitive either; a miss is exit 2 with up to five substring neighbours.
* **`fetch`** writes a **candidate**: from `--file <local PDF>`, or the entry's own LCSC links
  (`datasheetPdfUrl` first, then the product page) into `.tmp_datasheets/`. Text is dumped page by page
  (`<MPN>.txt`, `<<<page N>>>`), a narrow extractor proposes `supply_pins` / `required_caps` / `nc_pins`
  quoting their own line, and the entry is written `facts_trust: candidate` (no quote gate). Facts that
  already drive rules need `--force`; no proposal touches the shelf.
* **`add`** appends a candidate: identity only, `category` empty, no facts, `facts_trust: candidate`,
  `provenance.kind: manual-curation`. A duplicate MPN or C-number is refused (exit 2). The write is a
  **JSON-document** edit (backup to a `.tmp` sibling, re-parse with the real validator, roll back on refusal);
  `--json` is written **before** the shelf is touched.

### The manual facts path: `parts add --facts … --verified` (186)
```bash
# one record at a time …
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --fact 'nc_pins={"pins":["2"],"provenance":"file:acme.pdf p.4"}'
# … or the whole object, with the uuid pair resolved in the same command (187c)
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --facts facts.json --verified --resolve
# the pair may still be given by hand instead (a machine with no bridge)
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 --category ic.ldo \
  --facts facts.json --verified --device-uuid <32 hex> --library-uuid <32 hex>
```

* `--facts <file.json>` takes the facts object; `parts fetch`'s `<stem>.candidate.json`
  (`{"label","url","facts"}`) is accepted **as it stands**. `--fact KEY=JSON` is one record at a time (every
  fact kind is a record, not a scalar). Facts go through `entry_from_json`, so a fact with no page-cited
  provenance is refused wherever it came from.
* **`--verified` is the declaration**, never implied: without it the facts drive nothing; with it the entry
  starts driving rules. It needs facts and the uuid pair (`--resolve` here, `parts select --resolve`, or the
  entry already on the shelf).
* Facts for an identity **already on the shelf** update that entry; identity is
  not touched (a differing C-number is refused) and facts that already drive rules need `--force`. The
  duplicate check reads the **merged** shelf (192C): a hit on the *bundled* shelf is never shadowed without
  `--force`.

The report's 未审器件 section points at the same flow: **给 PDF ≠ 清闸**.

### Bulk addressing: `parts hunt` (520)
`hunt` is the same pipeline over a whole board, split so the deterministic half stays here and the half that
needs a search engine becomes a **work order**.

```bash
boardwise parts hunt --file board.epro2 --out .tmp_hunt
boardwise parts hunt --file board.epro2 --out .tmp_hunt --offline
boardwise parts hunt --file board.epro2 --out .tmp_hunt --apply answers.json
boardwise parts hunt --file board.epro2 --out .tmp_hunt \
    --offline --cache ~/.boardwise/datasheets --apply-facts facts.json
boardwise parts hunt --file board.epro2 --from-report .tmp_checkup/report.json \
    --out .tmp_hunt --apply-attempts tries.json
boardwise parts hunt --file board.epro2 --out .tmp_hunt --shelf ~/.boardwise/parts.json
```

**The live board and the report's own worklist (555)** end in the same `hunt.execute`:

```bash
boardwise parts hunt --live --out .tmp_hunt
boardwise parts hunt --live --project myBoard --out .tmp_hunt
boardwise parts hunt --live --from-report .tmp_checkup/report.json --out .tmp_hunt
```

* `--live` reads through `_load_model_online`; only **`project-file`** and **`per-page`** tiers are accepted
  (`netlist` has no MPN or C-number). It exits **3** and names the two grants that do answer (`工程管理 > 下载工程`,
  `工程设计图 > 文件导出`). A live report's `board` gains `source`; offline gains no field.
* `--from-report` takes the
  worklist a checkup report wrote (`needs_datasheet[]`; rows spell the designator under `part`, the seeding
  `unreviewed_parts[]` under `designator` — both are read, `designator` first). An empty worklist is a
  zero-part report with zero outbound calls; anything else is exit **2** (missing key, non-list section,
  unnamed row, bad JSON, designator not on this board). `--limit` applies **after** the filter.
* **The worklist and source are recorded (701).** A `--from-report` run writes `board.fromReport = {"path", "needsDatasheet", "sourceMatched": true}`. Before any catalog/download call the CLI checks the real checkup
  `source`: offline needs the same resolved file path; live needs the same tier and `projectUuid` (legacy data
  without a uuid uses its project label). A mismatch is exit 2 with no hunt artifacts. An old report without
  `source` gets no `sourceMatched`, and the DSH final gate refuses it rather than upgrading absence to proof.
  `parts[]` must cover every `(designator, mpn/lcsc)` placement in `boards[]`; a different directory, older
  session, truncated `--limit` window, first identity only of a shared designator, or re-run report with a new
  worklist does not match.
* **A designator is a placement, not a part (555 follow-up).** Rows are keyed by `(board, designator, identity)` — `hunt.identity_of`'s C-number + MPN pair. The same identity on two boards is one part;
  different identities under one name are two parts, each asking its own C-number and labelled with its own
  `manufacturer MPN`. `parts[]` may carry the same `designator` twice; `counts` counts **parts**, not names.
  An `--apply` / `--apply-facts` record keyed by **designator only** is refused (`unknown-designator`) when
  two parts answer to that name.
* **Candidate sidecars follow the identity.** `<designator>.candidate.json` keeps its name for one writable
  identity; two or more append the identity (`U1.C1111111.candidate.json`), and a surviving collision gets
  `-2`, `-3`.

### What a part actually owes: the obligation (558)
Every `unreviewed_parts[]` row carries four additive keys:

| key | values | meaning |
|---|---|---|
| `obligation` | `ic-facts` / `connector-pinout` / `identity-unresolved` / `no-ic-facts` | what this part is waiting for |
| `obligationBasis` | `classify_part`'s basis (`shelf`/`metadata`/`prefix`/`""`) or `mechanical-declaration` | which read decided it |
| `kind` | `classify_part`'s `kind` | never a new `PartKind` |
| `pinoutSource` | `none` (connectors only) | the shelf holds no consumable pin table; **pins on the board are not the manufacturer's pin table** |

Decisions, in this order:

1. **Mechanical** — the part's own words declare it (`螺丝` / `螺母` / `铜柱` / `螺柱` / `安装孔` / `固定孔`, or English
   `screw`/`standoff`/`spacer`/`mounting hole` **on a word boundary**) → `no-ic-facts`. A part naming itself a
   terminal (`screw terminal`, `螺丝端子`, `接线柱`) is a **connector**, whatever fastens it. Fields read:
   `device_name`, `Value`, footprint. A **declared** connector identity (`metadata`/`shelf` basis) outranks a
   mechanical word — `Mounting Hole Header 2x3` is `connector-pinout` — while a `prefix`-only reading still
   yields (`H1 安装孔`, `M3螺丝` stay `no-ic-facts`; 560).
2. **Connector** — `classify_part(component, library=…, pin_floor=False)` says `connector` →
   `connector-pinout`, `pinoutSource: "none"`, `missingFacts: []`; the official queries ask
   **pinout/引脚定义/脚位图** instead of a datasheet.
3. **Unidentifiable** — not mechanical, **no MPN and no shape-valid C-number** (`engines.hunt.is_c_number`,
   shape only) → `identity-unresolved`, `missingFacts: []`. Both halves are required.
4. **Everything else** → `ic-facts`: the seven keys, the same queries, unchanged.

A mechanical row reports all three document channels `ok: null` + `applicable: false`, is not matched against
`.tmp_datasheets/`, hands over no query, and its `question` points at `parts accept-unknown --reason …`.
`needs_datasheet[]` no longer carries a `no-ic-facts` facts seed, while a reviewer's explicit `marked` entry
stays; the fold propagates all four keys. The row is **not** cleared: `unreviewed_parts[]` keeps it and
`completion.verdict` stays `incomplete`. `unreviewedByClass` gains `无 IC facts 义务（待人工结案）` (printed first), and
mechanical rows leave `真缺资料`; `verdict`/`factsTrust` are untouched.

**Outcomes** (closed set — every one is a different next step):

| outcome | meaning |
|---|---|
| `extracted` | PDF downloaded, and the narrow extractor proposed facts |
| `cached` | an earlier run already downloaded and extracted this identity |
| `pdf-unavailable` | the service answered and the part has no PDF |
| `service-unknown` | the service answered `result: null` — the catalog does not hold this C-number |
| `no-pdf-url` | the answer carries no usable `pdfUrl` (no field, or no `result` object) |
| `download-failed` | what came back was not a PDF (landing page / 404), never handed to the extractor |
| `no-facts` | the PDF **was** read and the narrow extractor found nothing it recognises |
| `parse-failed` | the text reader itself failed on this document (broken file, or no `pypdf`) |
| `deferred-online` | the tool can obtain this one itself — this run was `--offline`; not a work-order row |
| `needs-search` | an MPN and no PDF, and no address the tool can get: a row in `hunt-plan.json` |
| `no-identity` | neither a valid C-number nor an MPN: only an engineer can supply one |
| `unknown-designator` | an `--apply` / `--apply-attempts` record named a designator this board does not have |
| `search-unresolved` | 701A: an Agent declared it searched and found no downloadable PDF — effort evidence, not material |
| `read-unresolved` | 701A: an Agent declared it read the cached document and still had nothing usable — same trust, facts untouched |

**Privacy: only a C-number or an MPN leaves the machine.** The one request the detail channel can make is
`productCode=<C-number>`; the one query text the tool can *generate* is the template above, and
`assert_query_is_safe` refuses anything that is not that template with the MPN substituted. Every outbound
call lands a line in `hunt-audit.jsonl` (`{ts, channel, request, http, bytes, sha256}`) whose `request` is the
C-number or the MPN **verbatim** — never a URL, never a redacted form. `--offline` makes both outbound seams
unreachable; a warm cache still answers. `--cache <dir>` (default `~/.boardwise/datasheets`) is keyed by the
part's identity — the C-number first — each key a directory holding the PDF, the `<key>.txt` dump, the
per-page JSON and a meta file recording the URL. `--no-cache` moves the store inside `--out`. `--out` holds
`hunt-report.json`, `hunt-plan.json`, `hunt-report.md`, `hunt-audit.jsonl`, and `candidates/` sidecars in the
same `{label, url, facts}` shape `parts fetch` writes.

**给 PDF ≠ 清闸；自动提取的条目写 `candidate`。** Every entry written from a **regex extraction** carries `facts_trust: candidate`, and an entry whose facts already drive rules is never overwritten. (Stage three's `--apply-facts`
is the exception, and only because it has a quote gate.)

### Stage three: the reading is handed over, `--apply-facts` (521)
`--apply-facts <file>` is the third stage, alongside `--apply`'s URL replay. The answer file is closed:

```jsonc
[
  {
    "designator": "U2",              // or lcsc / mpn — designator > lcsc > mpn
    "facts": {                        // the `PartEntry.facts` schema
      "supply_pins": [{
        "pins": ["3", "8"], "name": "VCCI", "mode": "operating", "v_operating": [3, 18],
        "provenance": "file:C601651.pdf, p.4"   // an `http(s)` URL or a `file:` path
      }]
    },
    "quotes": [                      // evidence, one per cited page
      {"page": 4, "text": "VCCI 3 P Primary-side supply voltage."},
      {"page": 5, "text": "VCCI VCCI Input supply voltage 3 18 V"}
    ]
  }
]
```

An unknown key anywhere in that file is a **file** error (exit 2), not a per-record refusal.

**Four gates, and what each one is for.** In the order they are checked:

1. **Schema** — `core/parts.py`'s own `facts_from_json`, not a second copy.
2. **Page numbers** — `page` must be within `1..len(pages)`; clamping would invent a citation.
3. **Quotes verbatim** — every `quotes[].text` must appear on the page it cites, compared after stripping the
   ends and folding whitespace runs into one space. **Folding is the only relaxation**; case, digits, units
   and order are exact.
4. **Pins printed in the quoted evidence** — each pin a fact names must occur as a standalone token **in the
   block this claim quotes**, not merely somewhere in the document. **Occurrence only, never semantics**: the
   tool does not check that pin 16 is really VDDA. The gate is only asked when the evidence above held.

Outcomes:

| outcome | meaning |
|---|---|
| `facts-accepted` | every quote was found verbatim on its page; the facts land as a **candidate** |
| `facts-rejected` | a gate said no; **nothing** lands — no shelf entry, no sidecar |

A refusal names its gate in the report's `refusals` field and in the markdown: `quote-not-found`,
`page-out-of-range`, `pin-not-in-document`, `schema`, `no-document` (stage one never got this part's PDF),
`duplicate-claim` (one part, two claims in the same file).

**`--offline` is the point of this stage.** Everything the gate needs is a UTF-8 page dump already on disk, so
`--offline --apply-facts` makes **zero** outbound calls.

**Accepted is not verified — 522 made it `machine_verified`.** The gate checks the *evidence*, not the
*conclusion*. An accepted claim lands `facts_trust: machine_verified` with provenance kind `hunt-read`:

* its facts go into `facts` (the **calculation** rules read them);
* connectivity / safety / isolation rules still answer UNKNOWN for it;
* every finding it drives carries 「参数来源：机器核验（…），**未人工确认**」;
* `facts_verified` reads `False`, so the part stays on the 未审 list under the `机器核验待人工确认` bucket and
  `completion.verdict` does not become `complete` because of it. Moving the tier to `verified` is the review.

A refused claim writes no `candidates/<designator>.candidate.json`.

### Stage four: the attempt is declared, `--apply-attempts` (701A)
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

* A malformed record is a **file** error (exit 2, no report written): an unknown key, missing/blank `reason`,
  an empty list or blank entry in `evidence`, a `stage` that is not `search` / `read`, or no locator at all.
* Matching is `--apply`'s identity match: a designator that answers to two parts is refused by name; an
  unmatched record adds one `unknown-designator` row.
* **A declaration may only replace a sentence the tool itself wrote**, and never one that already carries an
  answer:
  - `stage: search` → only `needs-search`, `service-unknown`, `pdf-unavailable`, `no-pdf-url`, `download-failed`
    → outcome becomes **`search-unresolved`**;
  - `stage: read` → only `no-facts`, `parse-failed`, `facts-rejected` → outcome becomes **`read-unresolved`**,
    and only when the document is already in the cache; a read with nothing to read is refused as `no-document`;
  - `extracted` / `cached` / `facts-accepted` are `answer-conflict`; anything else is `attempt-not-applicable`;
    the same part declared twice in one file is `duplicate-attempt`. Every refusal keeps the old row and appends
    its reason.
* What lands is `parts[].attempt = {stage, reason, evidence, trust: "agent-declared"}` on those
  rows only. The row is a **copy**: it keeps `url` and the cached `pdf`; it does not carry the old row's
  `facts` / `quotes` / `refusals`.
* `agent-declared` is the third tier after `candidate` and
  `machine_verified`: **effort evidence, not material.** It writes no facts, no shelf entry, no `candidates/`
  sidecar and no audit line, and clears neither `needs_datasheet` nor `completion.verdict`.
  `search-unresolved` rows drop out of `hunt-plan.json` and are named in the report's `notes`.

**Not a pass and not a promise.** The review-side hard flow allows an **incomplete** delivery over
`search-unresolved` / `read-unresolved` / `no-identity`; it does not make the part reviewed. See
[`review-sop.md`](review-sop.md) §3.1②.

### The uuid pair, in the same command: `parts add --resolve` (187c)
```bash
boardwise parts add ACME-PWR-1000 --lcsc C9900000001 \
  --facts facts.json --verified --resolve
```

* The search is `lib.device.search`, keyed on the **C-number first** (an exact key: `supplierId` is the
  property this host indexes) and on the **MPN** when that finds nothing. Exactly one item must carry the term
  — zero hits and several hits are both refusals, and the refusal lists what the search returned. An item that
  carries only half the pair is refused too.
* **Offline is a refusal, never a guess** (exit 2, and the manual flags are named in the message). An invented
  uuid passes the schema and fails on the board.
* An explicitly given `--device-uuid` / `--library-uuid`
  **wins per field** — so `--resolve` fills only the half that is missing, and with both given the bridge is
  not asked at all.

### The gate — three trust tiers, one field (522)
039's boolean is now a **three-valued** field, `facts_trust`:

| tier | granted by | what it drives |
|---|---|---|
| `candidate` | `parts fetch`'s regex extractor, `parts add` without `--verified` | **nothing** (039's behaviour, unchanged) |
| `machine_verified` | `parts hunt --apply-facts` through 521's four gates; `parts classify --from … --quote …` for a class | current / derating / spacing / dropout / range **calculations**; **not** connectivity conclusions, safety or isolation |
| `verified` | a human (`parts add --verified`, or the flip in a diff) | everything |

**The judgement that splits the last two rows is 结论 vs 数字.** 「接错了没有」 (is this NC pin unconnected, is this
supply pin on a known domain, is this open-drain output pulled up) needs a person's signature. 「余量够不够」 is
arithmetic on evidence-established numbers, so the machine tier is enough.

`FactsRule.REQUIRES_HUMAN_VERIFIED` defaults to **True** (conservative), and only these ten `FactsRule`
subclasses set it False, each saying in its own docstring which number it computes:

| rule | the number |
|---|---|
| `pwr-domain-vs-range` | measured rail voltage vs the datasheet's `v_operating` / `v_abs_max` window |
| `path-ldo-dropout` | `(Vin − Vout)` vs `ldo.dropout_max_mv` |
| `path-ldo-dissipation` | `(Vin − Vout) × I` vs `ldo.max_dissipation_mw` |
| `decap-required-caps` | capacitance on the pin vs the required capacitance |
| `param-led-current` | series resistance vs the oracle's window (the rail only selects the window) |
| `param-divider-output` | tap voltage (± spread) vs the load pin's declared input range |
| `param-rc-cutoff` | `fc = 1/(2πRC)`, reported and not graded |
| `sel-tvs-standoff-rail` | `Vrwm` vs the rail it protects |
| `sel-ldo-fixed-output` | declared output vs the rail it feeds |
| `arch-rail-voltage-clash` | contract voltage vs the drawing's own reading |

`pcb-decap-distance` is a `PcbRule`, not a `FactsRule`: it does not set the attribute, but its supply-net
reader explicitly calls `allow_machine=True` because its edge-to-edge distance in mil is a number against a
declared tier threshold. It is the one PCB-side opt-in.

**Every finding a `machine_verified` entry drives carries the label**, generated by one function
(`core.parts.machine_trust_note`) rather than written per rule:

> 参数来源：机器核验（`<url 或 file:>`），**未人工确认**

That sentence goes into both `evidence` and `message`, and the same caveat rides in the *source string* of a
rail the domain inference took from such an entry. The function also fires for a machine-granted class
(`category_trust: machine_verified`): then the sentence is `分类来源：机器核验 （…），**未人工确认**`; when both the facts and
the class are machine-verified it says `参数与分类来源：机器核验（…），**未人工确认**`.

**Compatibility, in both directions** (`entry_from_json` / `entry_to_json`):

* a file with `facts_verified: true` → `verified`; `false` → `candidate`; neither key → `verified` (the
  entries written before either field existed are curated, and must not be demoted);
* a file with
  `facts_trust: "<tier>"` → that tier; an **invalid** value (or a present `null`) is an error, never a silent
  fallback;
* both keys at once: accepted when they **agree** (`true`+`verified`, `false`+`candidate`),
  refused when they disagree;
* writing: only `facts_trust` is written, and **`verified` is not written**, so
  `blocklib/parts.json` round-trips byte-identically. `machine_verified` is always spelled out.

**Reading `facts_verified` still works**: it is a read-only property that answers `facts_trust == "verified"`.
The machine tier's answer is no — that is exactly why its findings need a label.

**Move a tier by editing the file** — that *is* the review. `facts_trust: machine_verified` → `verified` is a
human saying "I read the evidence, it holds"; `candidate` → anything is the same act one step earlier. `parts show` prints the tier, the three rows of the table above, and what the gate currently lets through.

Consequences worth knowing:

* **`candidate` did not loosen.** The gate is enforced where the object is built (`PartEntry.__post_init__`),
  not only in the loader: a candidate reads `facts is None` to every consumer, its claim is kept in
  `candidate_facts` so `parts show` can print what there is to review, and `_category_state` answers UNKNOWN
  for it whatever `category` says. There is no partial trust.
* **`machine_verified` keeps its facts in `facts`** — the calculation rules have to read them — and it is the
  *rule* that decides per tier (`_category_state(entry, allow_machine=...)`), which is why the gate lives in
  `_category_state` and `infer_net_domains`, the two places every facts rule passes through.
* **`machine_verified` never turns `completion.verdict` to `complete`.** The report counts it
  (`completion.factsTrust.machineVerified`), files those parts under the `机器核验待人工确认` bucket of
  `unreviewedByClass`, and `engines/checkup.shelf_can_drive_rules` answers False for the tier. The three count
  keys are `verified` / `machineVerified` / `candidate` (always all present, zeros included). A
  machine-granted class fails the same gate.

### Giving an entry its class: `parts classify` (527D / TASKMAP 523)
`_category_state` answers UNKNOWN for an entry whose `category` is empty, whatever else is on it. `parts classify` is the first-class route to setting that class:

```bash
# with evidence: the quote goes through 521's gate, the class is machine-verified
boardwise parts classify LM5164DDAR ic.buck \
  --from file:.tmp_datasheets/LM5164DDAR.txt --page 2 \
  --quote "LM5164 is a 100 V step-down buck converter."
# without evidence: the class is the engineer's own signature
boardwise parts classify LM5164DDAR ic.buck
# signing by hand over a machine-granted class takes the machine key back off
boardwise parts classify LM5164DDAR ic.buck    # → category_trust key removed
```

* **The word must be in the shelf's own table** (`core.parts.CATEGORY_VOCABULARY`); anything else is exit 2
  with the legal families listed. **`<entry>`** resolves the way `parts show` does — shelf key → MPN
  (case-insensitive) → C-number — and the entry must already be on the shelf.
* **Evidence is all three flags or none.** `--from` takes `http(s)` or `file:` and must be an **address**;
  `--page` is 1-based; `--quote` runs through 521's gate: ≥10 characters, ≥3 words, whole-word on both ends,
  and **verbatim on the page it cites** after whitespace folding. `file:` reads a `.txt` page dump, a `.pdf`
  through pypdf, or a one-page text file; `http(s)` reads the dump already cached for this entry and must be
  **the url that cache recorded**. This command never dials out.
* **Machine tier vs human tier.** A class is a **conclusion** ("this is an LDO"), so 527D reuses 522's 结论 vs
  数字 line. `facts_trust` and `category_trust` are **independent**: an entry may have hand-signed parameters
  and a machine-granted class, or the reverse.

| written | file | a calculation rule (`allow_machine=True`) | a conclusion rule (`allow_machine=False`) |
|---|---|---|---|
| with evidence | `category_trust: machine_verified` | classified — IC / non-IC as the word says | **UNKNOWN**, and the reason says 「分类是机器核验的…本规则要人签字」 |
| without evidence | no key (`verified`, the default) | classified | classified |

The class's tier is asked at `_category_state`, `core.partkind.shelf_declaration`, and
`core.partkind.declared_category` + `category_verdict`; a machine-granted class is invisible to every
conclusion rule, and a finding it drives carries 「分类来源：机器核验…未人工确认」. A reader that cannot disclose "gated" owes
the part a row (`rules.facts.category_gate_finding`) instead of silence.
* **The evidence lands on the shelf (527D2).** A machine-tier write keeps the three flags verbatim in
  `category_provenance` — `{"source", "page", "quote"}`. A second run's evidence **replaces** the first's, all
  three fields together; a hand-signed class writes no such key, and re-signing by hand takes a previous
  machine run's evidence back off. The loader validates the shape.
* **Reading it back.** `parts show` prints `category provenance:` only for `category_trust: machine_verified`
  (a machine class with no citation prints `未记录出处（该条目在 527D2 之前写入）`; a hand-signed class carrying one prints
  that the citation decides nothing). Who signed is `category_trust` alone. `parts show --json` reports
  `categoryProvenance` and adds `categoryProvenanceExpected` (`true` iff `machine_verified`).
* **Compatibility:** `category_trust` is absent in every entry written before this field existed, and absent
  reads `verified`. An invalid value is a loader error.

`parts show` prints the tier beside the category (`category trust: …`), and `parts show --json` carries it as
`categoryTrust`.

### The other way out of the gate: `parts accept-unknown` (191A)
```bash
boardwise parts accept-unknown <MPN|位号> --reason "<为什么接受>" \
    [--board <板名>] [--file <工程.epro2|工程目录>] [--intent <合同>] [--who <谁>]
boardwise parts accept-unknown <MPN|位号> --revoke [--board <板名>] --intent <合同>
```

* **`--reason` is mandatory** for an acceptance (a `--revoke` needs none): an empty one is exit 2 and **no
  byte is written**.
* **`--file` is the project, and it is read-only**: it resolves the same default contract `checkup` reads (by
  the project's `projectUuid`) and checks the token is on that board — a token that is not is a *note*, not a
  refusal. `--intent` names the contract path explicitly and wins over `--file`.
* **`--board` scopes the acceptance**: the key is `(part, board)`. Repeating an acceptance for the same key is
  an **update**, never a second row. **`--revoke`** takes one back: a revoke that matches nothing is exit 2
  and says **"nothing was changed"** — 目标缺失就停下来问 (R3). The key is `(part, board)`, so a revoke for one board
  leaves another board's acceptance in place.
* The next `checkup`: the accepted part **leaves**
  `unreviewed_parts` and **appears** in the report's `accepted_unknown[]`; a contract entry that matched no
  placement still comes back as a row, marked `stale`.
* **It is not a pass, and the verdict says so.** Accepting a part caps `completion.verdict` at
  `complete-with-open-items`, never `complete`; `mayQuotePassed` stays false, and the quotable conclusion
  always carries 「另有 N 颗工程师接受未审」. **An AI never accepts on the engineer's behalf.** See `docs/review-sop.md`
  §3.1.

## Where the identity comes from
`parsers/board_source.py` reads both formats and picks by suffix:

| | `.eprj2` (local project) | `.epro2` (export) |
|---|---|---|
| containers | SQLite: `documents` / `components` / `devices` / `attributes` | ZIP: one `.epru` record stream |
| document payload | `"base64" + base64(gzip(array records))` | `{envelope}||{body}|` lines |
| library devices | `devices` rows + the `attributes` table | `DEVICE` documents' `META.attributes` |
| the library's ids | `devices.source` = `"<libraryDocUuid>|<libraryUuid>"` | `META.source`, the same form |
| footprint name | `components.title` (**case-folded**) | `FOOTPRINT` `META.title` (**as the library spells it**) |
| placements | the schematic document's array records | the `SCH_PAGE` document, via `_split_page` |

**A local project is not one shape.** An edit-log-only project has 0 rows in
`documents`/`components`/`devices`/`attributes` — state is in the encrypted edit log — so it has no LCSC, no
MPN, no footprint and **cannot seed a library**; a locally-saved project populates the tables and `attributes`
carries the library metadata (`Supplier Part`, `Manufacturer Part`, `Datasheet`, parameters). The fix for an
edit-log-only file is "re-save it locally, or export `.epro2`".
## Harvesting
```bash
python tools/harvest_parts.py \
    --out blocklib/parts.json          # offline; no network, no editor
python tools/harvest_parts.py --check                 # re-harvest and diff
python tools/harvest_parts.py --verify                # also ask the library
```

The boards come from `blocklib/harvest.sources.json` — a JSON array of repository-relative paths — unless
`--sources` names them. That file is the single source the tests read too. Private source boards (e.g. a local
`blocklib/sources/` directory, never committed) are picked up the same way.

Rules the tool keeps:

* **Walk the components.** Only devices the schematic *places* are harvested; an unused library device has no
  designator and so no provenance.
* **An abstract device is not a part.** `Res_0603` / `CAP_0402` carry a `Value` and a `Supplier Footprint` but
  no C-number; they are **reported** and never curated.
* **Merge by C-number, keep the history.** The same part on two boards is one entry, and
  `provenance.designators` accumulates `U10@smart_pillbox` and `U8@thesis_FOC_board`. Merging is what makes
  re-running the tool idempotent.
* **A conflict is recorded, not resolved.** Two boards disagreeing about a field keeps the first
  (deterministic) value and gains a note naming both.
* **`--verify` is the only thing that may mark a name verified**, and it starts from the **device**:
  `lib.device.get(device uuid, library uuid)` → `item.association.footprintUuid` → `lib.footprint.get(that, library uuid)` → the name. One chain per distinct device. The library's spelling is adopted; a difference is
  recorded. A case-only spelling difference is not a conflict: the case-preserving spelling is kept, an entry
  whose only source is a local project keeps the folded spelling and gains a note.

## The corrections sidecar
```bash
python tools/harvest_parts.py --rehome                     # needs the bridge
python tools/backfill_datasheets.py                        # needs the network
python tools/harvest_parts.py --verify                  # writes the library
```

Two facts about a part are **not in any board**, and both are kept in `blocklib/parts.corrections.json` rather
than edited into the library, so `blocklib/parts.json` stays a deterministic function of *sources +
corrections*:

| Section | What it holds | Why it cannot come from a board |
|---|---|---|
| `identity` | the device/library uuid pair of entries whose stored library uuid is a library **name** (`"FOC"`) | `lib.device.get` rejects that pair (`found:false`). Re-anchored by C-number through `lib.device.search`, accepting only an **exact, unique** match |
| `datasheets` | the datasheet **PDF** link per C-number | a board declares a datasheet *web page*; the file link exists only on the product page |

`--rehome` writes the sidecar and nothing else; the next `--verify` run applies the sidecar *before* asking
the bridge. `--backfill-datasheets` reads `GET wmsc.lcsc.com/ftps/wm/product/detail?productCode=<C>` →
`result.pdfUrl`; a non-link answer is reported rather than papered over.

## Selecting
```bash
boardwise parts select "100nF 0805"          # offline, blocklib/parts.json
boardwise parts select "5mΩ 2512" --json
boardwise parts select "330mΩ 0805" --online # explicit opt-in: JLC SMT catalog
boardwise parts select "CH340N" --resolve    # then resolve the C-number via the bridge
boardwise parts select "CH340N" --resolve --write   # ...and add it to the library
```

### The value gate (#202)
An explicit `Ω`/`ohm` query is a **quantity**, not a substring:

* the SI prefix is **case-sensitive** — `mΩ` is milli, `MΩ` is mega, nine decades apart. `330mΩ` equals
  `0.33Ω` and is nothing like `33Ω`;
* the value must come from a **named field** (a catalog `Resistance` attribute, or the curated `value`).
  `0805W8F330LT5E`, `C52548` and prose numbers can never supply one;
* a field is read whole. `5.1kΩ ±1%` is accepted; `1/2Ω`, `0.33Ω~1Ω` and `1,000Ω` all **fail closed**;
* **no exact candidate ⇒ exit code 1**, and no fuzzy recommendation. A query without a unit (`10k`) is a fuzzy
  search, and an empty fuzzy result is not an error — writing `10kΩ` is how you ask for the *verified* one.

### The footprint vocabulary table
`0402` is a size; `R0402` is a library name. The only mapping allowed is the explicit table in
`core/parts.py::FOOTPRINT_ALIASES` (`0402 → {R0402, C0402, L0402, LED0402}`, narrowed by a category word: `cap 0402 → C0402`). A size-shaped word that is not in the table is **reported as unmapped** and applies no
constraint.

### Online: explicit, and never from the connector
`--online` compares against the JLC SMT catalog (`selectSmtComponentList`, queried twice — `base` and general
— and merged by C-number). Ranking is: spec match → buildable (`stock ≥ qty`) → basic → preferred → cheapest.

The call is made **Python-side** (the EasyEDA webview cannot make cross-origin fetches), behind a one-method
seam (`catalog.Fetcher`). An online pick's identity is resolved **deterministically**: `lib.device.search` is
called with the C-number itself, and an item is accepted only if one of its fields equals it exactly. Zero
matches, more than one, or a match without a device uuid is a refusal. A pick whose C-number is already
curated **from a board** is not overwritten.

## Honest boundaries
* Real-export harvest, live `--verify`, stub-tested `--resolve` / `--rehome` (never run live), and two
  unresolved ten-digit C-numbers: the measured boundaries are in [the
  archive](archive/parts-notes-history-2026-12.md).

## Files
`src/boardwise/core/parts.py` (entry schema, value gate, vocabulary, corrections), `parsers/board_source.py`
(both readers), `engines/{harvest,catalog,select,hunt}.py`, `tools/harvest_parts.py`,
`tools/backfill_datasheets.py`, `blocklib/{parts.json,parts.corrections.json,harvest.sources.json}`. The
behaviour is pinned by `tests/test_parts_library.py`, `test_harvest*.py`, `test_select.py`, `test_catalog.py`,
`test_rehome.py`, `test_datasheet_backfill.py`, `test_board_source.py`, and `test_522_facts_trust.py`.
