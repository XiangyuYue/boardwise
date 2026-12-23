# boardwise bridge — protocol & operations

Current protocol and operating contract for the boardwise ↔ EasyEDA Pro bridge: the
Python daemon and client in `src/boardwise/bridge/`, the TypeScript extension in
`connector/`, and the `boardwise bridge` CLI. It covers framing, handshake, pairing,
routing, the closed action catalogue, error codes, configuration, security posture and
the manual acceptance checklist.

Historical engineering notes, incident narratives, old verification ledgers and the
pre-549 checklist are kept in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md). The archive is a
**historical snapshot, not the current protocol**; this page is the current contract.

## 1. What the bridge is for

Offline parsing (`boardwise review`) answers "is this design right?" from a file. The
bridge answers the two questions a file cannot:

- **What is open right now?** — which project / document / tab the user is looking at.
- **Can we point at it?** — a native screenshot of the live canvas, and markers drawn on
  the exact primitives a finding refers to.

Read-mostly through v0 (004–004d): the only thing that touched the design was
`canvas.highlight` — *indicator markers*, an overlay, not primitives. Task 006 (the draw
flow) then added a deliberate, gated set of schematic write actions (`sch.doc.new`,
`sch.place_*`) that only the explicit `boardwise draw` / `bridge call` entry points can
drive; see [`docs/draw.md`](draw.md) for the risk decisions behind them.

## 2. Topology

Three processes, one listening socket:

```
  EasyEDA Pro (one per open window)  ───────────────────────┐
  ┌──────────────────────────┐                              │ eda.* API (in-process)
  │ boardwise connector      │  TypeScript, dist/index.js   │
  │ (.eext, in the editor)   │  ← the only code with hands  │
  └────────────┬─────────────┘                              │
               │  outbound WebSocket (each window dials out) │
               │  ws://127.0.0.1:61190/eda                 │
  ┌────────────▼─────────────┐
  │ boardwise daemon         │  `boardwise bridge start`
  │ (Python, websockets)     │  auth · window hub · routing · audit
  └────────────┬─────────────┘
               │  same protocol, role="cli", short-lived
  ┌────────────▼─────────────┐
  │ boardwise CLI            │  status · call --project/--instance · screenshot
  └──────────────────────────┘
```

Every open EasyEDA window runs its own copy of the extension and dials the daemon itself,
so a user with three windows has three connector sockets. The daemon registers **all** of
them (023, §3.5) and routes each call to the window whose project the caller named.

Why the editor dials *out*: an extension cannot open a listening socket, and
`eda.sys_WebSocket` only offers outbound registration. The daemon is the server and the
editor is a client that reconnects on ordinary loss; a handshake the daemon **refuses** is
the one exception — it stops the connector and is cleared by acting on the refusal, not
by retrying (§6). The connector is the only component that touches `eda.*`; the daemon
never opens a file inside the editor, it only forwards frames and relays answers.

## 3. Transport and framing

- WebSocket over `127.0.0.1`. One JSON object per **text** message. No binary frames.
- The daemon accepts **any request path** and ignores query strings — measured, not
  assumed (§12). Both sides dial `/eda` anyway, the spelling observed in `easyeda-agent`.
- Frame size cap: **32 MiB** (`MAX_FRAME_BYTES`); the `websockets` default of 1 MiB is
  smaller than a base64 screenshot.
- The daemon sets `ping_interval=None`: liveness is an application-level concern (§7).


### 3.1 Envelope

Three kinds of frame share one envelope, told apart by which key is present:

| kind | key | direction | example |
|---|---|---|---|
| request | `action` | either → either | asks for something |
| response | `ok` | either → either | answers a request |
| event | `event` | daemon → client | unsolicited notification |

Precedence when classifying: **`ok` > `event` > `action`**, so a frame that somehow carries two
of them behaves predictably. Both sides classify it the same way (`frame_kind` in
`protocol.py`, `frameKind` in `connector/src/protocol.ts`) — if they disagreed, the banner
would be read as a request and answered with `BAD_REQUEST`.

Request — `params` is omitted when there is nothing to send, and `targetProject` / `targetInstance`
(023, §3.5) are omitted unless the caller is naming a window:

```json
{"id": "pcb.readback-9f2a1c04", "action": "pcb.readback", "params": {"includePrimitives": true}}
{"id": "doc.list-1a2b3c", "action": "doc.list", "targetProject": "test2"}
{"id": "doc.list-4d5e6f", "action": "doc.list", "targetInstance": "inst-101500123-aaaaaaaa"}
```

Success — `context` (023) is the answering window's live identity, a sibling of `data` rather than
part of it, and it is omitted when the window named nothing:

```json
{"id": "pcb.readback-9f2a1c04", "ok": true, "data": {"kind": "pcb", "componentCount": 17, "...": "..."},
 "context": {"projectName": "test2", "projectUuid": "uuid-…", "pageUuid": "page-…", "pageType": "pcb"}}
```

Failure — the same two optional fields may appear, so a refusal is attributable to the window it
came from (`WINDOW_UNSPECIFIED` and friends have no window, so they carry no `context`):

```json
{"id": "pcb.readback-9f2a1c04", "ok": false,
 "error": {"code": "NO_CONNECTOR", "message": "pcb.readback needs the editor: no connector is connected. ..."}}
```

Event — no `id`, because nothing correlates with it:

```json
{"event": "banner", "data": {"server": "boardwise", "protocol": "1.0", "expect": "hello"}}
```

Rules both sides implement:

1. `id` correlates. It is echoed unchanged; a late answer is matched by id, and an answer with
   an unknown id is dropped, not treated as an error.
2. `ok` decides success or failure; the key's presence is what makes a frame an answer.
   Both sides send requests and answers over the same socket.
3. An event is **never** answered. A client that replies to one is talking to itself.
4. `detail` is optional and free-form; `code` and `message` are always present on a failure.
5. Anything that is not a JSON object is rejected with `BAD_REQUEST` — including arrays, which
   parse as JSON objects in some languages and are never valid frames.
6. `requestFrame` omits empty `params` rather than sending `null`, so a request is exactly
   `{id, action}` when it has no arguments. This is the one byte-level detail both sides must
   agree on, and it has its own test on each side.


### 3.2 The banner, and why the daemon speaks first

**The daemon sends an event the instant a socket is accepted, before anything is asked
of it.** The connector answers it with `hello`:

```json
{"event": "banner", "data": {"server": "boardwise", "protocol": "1.0", "expect": "hello"}}
```

`eda.sys_WebSocket.register` returns `void`, provides no `onClose`/`onError`, and its
`onConnected` callback is unreliable; inbound frames are what prove the socket is up.
So `hello` is driven from the message handler, not from the callback:

- **Any inbound frame triggers `hello`** (idempotent; the callback and the banner
  together still send exactly one `hello`).
- **The heartbeat starts after `hello` goes out**, never on the callback.
- The callback is kept as an advisory early trigger only.

The banner carries no secret and no `id`: it arrives before authentication and only
states what is already public about the daemon. Historical debugging notes (004b,
`globalThis.eda`, the deadlock that was not) are in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

### 3.3 Handshake

Every connection — connector or CLI — opens with `hello` as its **first request** (the
first frame carrying an `action`; the banner is an event, not a request). The connector
sends `hello` with the fixed id `"hello"`, and the daemon answers with the same id.

```json
→ {"event": "banner", "data": {"server": "boardwise", "protocol": "1.0", "expect": "hello"}}
← {"id": "hello", "action": "hello",
   "params": {"token": "…64 hex…", "role": "connector",
              "protocol": "1.0", "client": "boardwise-connector/3.2.121",
              "connectorVersion": "0.4.1",
              "instanceId": "inst-112233445-9k2f0x1a",
              "pairCode": "7K3M-9QXZ"}}
→ {"id": "hello", "ok": true,
   "data": {"role": "connector", "protocol": "1.0", "serverTime": 1789000000.0,
            "version": "0.5.13", "paired": true, "fingerprint": "53cd3b41",
            "minConnectorVersion": "0.4.10", "windowsOnline": 2,
            "windowKey": "inst-112233445-9k2f0x1a", "pairCodeUsed": false}}
```

The daemon checks, **in this order**, and closes the socket on the first failure. The
order is load-bearing: a version check or token check must not write or trust a pairing.


| Check | Failure code |
|---|---|
| A frame arrived within `HELLO_TIMEOUT` (**5 s**) | `UNAUTHENTICATED` ("no hello within 5s") |
| `action == "hello"` | `PROTOCOL_VIOLATION` |
| `params` is an object | `BAD_REQUEST` |
| `role` is `connector` or `cli` | `BAD_REQUEST` |
| `token` is a non-empty string | `UNAUTHENTICATED` |
| `protocol` major version matches the daemon's | `VERSION_MISMATCH` |
| the secret matches, per role (`secrets.compare_digest`) | `UNAUTHENTICATED` |


- `version` is the **daemon's own** build (`boardwise.__version__`); `connectorVersion`
  is the connector's own build (`__BOARDWISE_VERSION__`, baked in by `build.mjs`). Both
  are optional on the receiving side: absence is reported as "version unknown" / older
  daemon and never refused on its own.
- `minConnectorVersion` is the ack's half of the negotiation (018 §B3). The connector
  warns in the log panel and as a toast when its own build is older; absent field,
  incomparable versions and a newer connector are deliberately not warnings. It is
  **announced, not enforced** by the daemon (a version check must not hang up on a
  connector that still works).
- `instanceId` names the **extension instance**, not the build: generated once when the
  bundle is evaluated, stable across reconnects, and since 023 the **hub key** for the
  window (§3.5). A missing one falls back to the connection-level uuid.
- **Series and patch compatibility (546).** Daemon and connector need only the same
  `major.minor` series; patch numbers are independent. `doctor` / review report call
  different patches in one series `compatible`, not `match`/`mismatch`. A new action
  added inside a series still needs capability detection (`UNKNOWN_ACTION` on an older
  patch).
- Failures are answered with an error frame **before** close, so the client can log a
  reason instead of seeing a bare disconnect. `hello` sent later in a session is
  `PROTOCOL_VIOLATION`.
- **Every** authenticated connector is registered in the window hub (023, §3.5); the
  old `CONNECTOR_ALREADY_ACTIVE` refusal and `connector_rejected` audit are retired and
  kept only because connector builds in the field read the code.

### 3.4 Pairing: an explicit authorisation, not first-use trust (549)

The CLI proves who it is with a secret it read off disk. A connector cannot: an editor
extension has no way to learn the OS home directory. Since 0.2.0 the connector invents
its own secret (32 random bytes, hex), and the daemon stores it in
`~/.boardwise/connector-token` — but since 549 only **after the user authorises that one
pairing**. Arriving first no longer gets the record, whatever `Origin` the arrival
reports.

`pairCode` is optional on the wire and **required in fact** for any handshake that writes
the record; `pairCodeUsed` in the answer says whether *this* handshake wrote it.

**The pair code.** Eight symbols of Crockford base32 (digits and upper-case letters
without `I`, `L`, `O`, `U`), displayed `XXXX-XXXX` in the connector panel and `About…`,
minted by **Web Crypto only**: no CSPRNG means no code, never a `Math.random` fallback.
The daemon normalises case, spaces, hyphens and underscores away and requires exactly
eight symbols of that alphabet; anything else is `BAD_REQUEST` and leaves any existing
grant untouched. The code is **public** (on screen; reading it back is the flow). The
**token never is** anywhere: not `About…`, log panel, daemon console or audit log. It has
its own config key (`pairCode`), so an ordinary reconnect reuses it and only an explicit
re-pair mints a new one.

**The grant.** `boardwise bridge pair <CODE>` (CLI token → daemon action
`pair.authorize`, **CLI role only**) mints **one** grant in daemon memory: normalised
code, a **monotonic five-minute** deadline, the pairing-record fingerprint at that
moment, and a wrong-code counter. Nothing is written to disk, so a restart drops it; it
is single-slot (a later authorisation replaces and audits both), `risk: write`
(changes authority), `design_write: false` (no project byte/page/focus). The receipt
masks the code (first two and last two symbols) and names the deadline, fingerprint and
whether it replaced an earlier grant.

**What the daemon does with a `hello`** (first match wins):

| State | What the daemon does |
|---|---|
| pairing record exists and presented token matches | **accepts** — whatever the `Origin` and grant state; `pairCodeUsed: false`; connector keeps its code |
| otherwise: no grant active in this daemon process | `UNAUTHENTICATED`, `detail: {pairCodeRequired: true, reason: "no-grant"}` — no record written |
| grant **expired** (five minutes, monotonic clock) | `UNAUTHENTICATED`, `reason: "grant-expired"`; dead grant dropped |
| connector sent **no** `pairCode` | `UNAUTHENTICATED`, `reason: "code-missing"` — connector is older than this feature |
| code does not match the authorised one | `UNAUTHENTICATED`, `reason: "code-mismatch"` — counted for audit only; grant stays usable |
| pairing record changed since authorisation (`revoke` or another pairing) | `UNAUTHENTICATED`, `reason: "record-changed"`; grant dropped |
| a connector is **already attached** | `UNAUTHENTICATED`, `reason: "connector-attached"` — a live window is never displaced; grant not spent |
| code matches and nobody is attached | **pairs**: writes record, audits `pairing`/`re-pairing` with `authorizedBy: "pair.authorize"`, answers `pairCodeUsed: true`, **then** spends grant |

Every pairing refusal is `UNAUTHENTICATED` with exactly those two `detail` keys —
`pairCodeRequired` and `reason` — and **nothing else** (a refused socket has
authenticated nothing). `_close` enforces the same allowlist. The `message` names
`boardwise bridge pair <CODE>`, and the audit line records `authorizedBy`.

**A wrong code does not destroy the grant.** The count is recorded for audit only; a
failure counter that voided the grant would let any local socket cancel the user's own
authorisation with ten wrong guesses. Refusing to pair is all a wrong code achieves.

**`Origin` no longer authorises anything.** Before 549 it was the only gate, which is why
it both admitted the editor's measured `https://client` and refused a real EDA 4.1.71
reporting `https://pro.lceda.cn`. `Origin` is still **recorded** (`connect` audit) and
read by `doctor`, but it is diagnostic evidence: `check_origin` currently returns true
for every handshake (004d owns any general rule). A caller presenting the stored token is
accepted whatever its `Origin`; a page cannot learn the secret.

**Sideloading a connector build resets the editor's extension storage**, so it generates
a fresh token and is not accepted for a new pairing without its own authorisation: read
the code the panel shows, run `boardwise bridge pair <CODE>`. While a connector **is**
attached the refusal stands (`connector-attached`): an unknown token may not displace a
live peer.

**Consumption order and atomic writes.** The grant is spent **after** the record is on
disk; a failed write leaves the grant valid for the rest of its window. The record is
written through a same-directory temporary file (`tempfile.mkstemp` + `os.replace`,
0600 applied before rename), so a failure cannot truncate and lose the paired
credential. Nothing in the check-then-write path awaits and the daemon runs one event
loop, so no second connector slips between check and write.

**Code rotation.** `pairCodeUsed: true` means the code was spent; the connector mints its
next public code at that moment under the same `pairCode` key. An ordinary reconnect
(`false`, early return with a working token) rotates nothing.

`boardwise bridge revoke` deletes the record, audits `revoke`, and **voids** any active
grant issued against it (the grant carries the fingerprint; next `hello` answers
`record-changed`). The next connector needs its own `bridge pair`. The console line is
the safety mechanism and is fixed text:

```
boardwise bridge: paired new connector (fingerprint 53cd3b41); if this was not you, run: boardwise bridge revoke
```

**Four properties that are easy to get wrong:** the connector token is a different file
and secret from the CLI token (neither authenticates the other role; `pair.authorize` is
refused for a connector-role caller with `BAD_REQUEST` / `reason: "role-not-allowed"`);
an empty token never pairs; the version check precedes pairing; token provenance
(`webcrypto` / `math` / `none`) is recorded and shown, never assumed. A pair code has no
weak path: no CSPRNG means no first pairing from that window (an existing token still
reconnects).

**Upgrades and threat model.** Deploy daemon and connector **together**: an older
connector sends no `pairCode` (`code-missing`) and cannot complete a first pairing; a new
connector against an older daemon gets `UNKNOWN_ACTION` for `pair.authorize`. The daemon
is loopback-only; pairing resists another local process or web page getting there first,
not a process that can already read the user's home directory. The grant is one explicit
five-minute authorisation, announced and undoable. The 549 route was proven by loopback
WebSocket simulation, not a real-editor acceptance run. Historical notes are in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

### 3.5 The window hub, and routing by project or instance (023)

The daemon keeps **every** authenticated connector. Each connection is a hub entry keyed
by the `instanceId` it claims (duplicates get `inst-…~2`); nothing is hidden: `ping`
returns one entry per window, `bridge status` prints one block each plus `projects seen:`,
and every `hello`/`disconnect`/forwarded call lands in the audit log with its `windowKey`.

**Context, kept fresh.** A window's identity is
`{projectName, projectUuid, pageUuid, pageType}`. It is announced in `hello` and refreshed
by every action response in a top-level `context` object:

```json
← {"id": "doc.list-a1b2", "action": "doc.list", "params": {}}
→ {"id": "doc.list-a1b2", "ok": true, "data": {…},
   "context": {"projectName": "test2", "projectUuid": "uuid-…",
               "pageUuid": "page-…", "pageType": "sch"}}
```

The connector omits keys it cannot read (null/empty/unknown never overwrite a known
value), so routing follows a project switch without reconnecting. `pageType` is the
connector's vocabulary (`sch` / `pcb`); the daemon records it and never translates it.

**Routing.** A caller names the window with `--project NAME_OR_UUID` (top-level
`targetProject`) or `--instance INSTANCE_ID` (top-level `targetInstance`); the daemon
resolves exactly one window or refuses:

| windows online | hint | result |
|---|---|---|
| ≥1 | `--instance`, matching a window's key or instance id | that window |
| ≥1 | `--instance`, matching none | `INSTANCE_STALE`; message names stale id and lists every online window |
| ≥1 | `--project`, matches exactly one window (by name or uuid) | that window |
| ≥1 | `--project`, matches none | `PROJECT_NOT_CONNECTED`; message ends with online-window list |
| ≥1 | `--project`, matches several | `PROJECT_AMBIGUOUS`; names candidates — never "pick the newest" |
| ≥1 | both hints | **instance** decides |
| 1 | absent | that window (pre-023 behaviour) |
| ≥2 | absent | `WINDOW_UNSPECIFIED`; message names candidates |
| 0 | any | `NO_CONNECTOR` |

`--instance` exists because every project name is a read the connector may not be able to
perform yet (editor restarted before its API is up): the instance id arrives in `hello`
and still routes. In the anonymous phase use `--instance <windowKey>`; the first answer
refreshes the context and `--project` works again. The hint never reaches `params`.


**A daemon-owned action never consults a hint** (188B 低6). `ping` and `hello` are answered by the
daemon itself, before any routing happens — so `ping` with a **stale `targetInstance`** (or a
`targetProject` no window has open) still comes back `{pong: true}`, because nothing about that hint
was ever looked at. **A pong is evidence that the daemon is up, and nothing else**: it is not
evidence that the instance named in the same frame is alive, and a script that treats it as such
gates on the wrong thing. Instance liveness is `windows[]` in the same `ping` answer — the list
`boardwise bridge status` prints — and that list is what `boardwise doctor` reads after `INSTANCE_STALE`
to hand the caller a window id that exists.


**Writes serialise per window.** Two writes into one editor queue (the editor is a single thread of
truth — two placements racing in one window is how a half-drawn page happens); writes into two
*different* windows run in parallel, which is the point of a hub; reads never take the lock at all.
Each forwarded call's audit record carries the `windowKey` it went to and that window's
`projectName`, because the window may be closed by the time anyone asks "which project did that write
land in?".


**What is retired.** 018's `CONNECTOR_ALREADY_ACTIVE` refusal, its `connector_rejected`
audit record and its Chinese console warning. The code stays in §5 because field builds
read it; nothing sends it. **Deferred:** re-routing a retired window, deduplicating a
double-activated window (reported as `PROJECT_AMBIGUOUS`), and connector-pushed context
changes. Historical routing measurements and retirement details are in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

## 4. Action catalogue

The catalogue is closed: an action not listed here is rejected with `UNKNOWN_ACTION`
rather than forwarded into the editor. `owner` decides who executes it. `risk` decides
what may run unattended: `read` cannot change project content, `write` changes existing
content, and **`create`** brings a whole document into the project or takes one away —
the daemon refuses a `create` action unless `params.confirm is True`
(`CONFIRMATION_REQUIRED`), consuming the flag so it never reaches the connector.
**`dangerous`** outranks every document write and is refused at the same choke point:
`sys.self_update` (replaces running code / reloads the page) and
`sys.set_document_source` (replaces a whole document's text; scratch pages only, R1-3).
`doc.delete_page` sits in the `create` tier: deleting a drawing's primitives
(`sch.delete_primitives`) is the cleanup path; deleting a page needs `confirm: true`, a
uuid the project lists, and the post-call read-back (`readBack: {pagePresent: false,
remaining}`); the host still refuses to delete the last schematic page.

**537A3 — a design write also names a project.** Every entry carries `design_write`:
whether it changes the project's own bytes. It defaults to `True`; only navigation
(`doc.open`, `doc.focus`), `sys.self_update` and `pair.authorize` are `False`. The daemon
allows design writes only into `test v4` (the V4 scratch project) by default; any other project — or a
window whose project cannot be read — is refused with `WRITE_PROJECT_FORBIDDEN`, after
routing and before forwarding. Reads, navigation, self-update and `pair.authorize` are
untouched (their `risk` values are unchanged). `BOARDWISE_WRITE_PROJECTS` (§8) names
other projects; `*` is the legacy full-allow switch.

**577 — the project the gate judges is read now, not remembered.** Before a design write,
inside the target window's write lock, the daemon sends `sys.identity`, requires the
editor's two identity layers to agree (`consistent: true`; `focusedProject` alone is
allowed when no active document exists so a first page can be created), and runs the
project check on that answer. The successful answer updates the window's
`projectName`/`projectUuid`. An old connector (`UNKNOWN_ACTION`), an unnamed project or
an undecidable `consistent` is refused (`No design write was forwarded…`); `TIMEOUT` /
`DISCONNECTED` keep their own codes. The probe is a read-only frame.

`connector/tests/contract-drift.test.mjs` and `tests/test_action_catalogue.py` keep the
catalogue, connector handler registry and this table honest.


| action | owner | risk | params | `data` on success | timeout |
|---|---|---|---|---|---|
| `hello` | daemon | read | daemon | `token`, `role`, `protocol`, `client`, `pairCode` | `{role, protocol, serverTime, paired, fingerprint, pairCodeUsed}` — `pairCode` (549) is **optional on the wire and required in fact** for any handshake that writes the pairing record: the public 8-symbol code the connector shows (§3.4). A connector that already presents the paired token needs no code. `pairCodeUsed` is `true` only for the handshake that actually **wrote** the record; it is `false` on the early return where a working pairing reconnects with its token, which is how the connector knows whether to rotate the public code it displays | 30 s (`ACTION_TIMEOUT`) |
| `pair.authorize` | daemon | **write** | daemon | `code` (**required** — normalised, then exactly 8 symbols of `PAIR_CODE_ALPHABET`) | `{authorized: true, pairCode, expiresIn, fingerprint, replaced}` — the **CLI-issued** permission a pairing write needs (549, §3.4). The daemon keeps one in-memory grant: the normalised code, a **monotonic five-minute** deadline, the pairing fingerprint it was issued against and a wrong-code counter. A second authorisation replaces the first (both audited); a successful pairing spends it; a daemon restart drops it; `bridge revoke`, or a pairing in between, voids it by changing the record. **A wrong code does not void it** — the count is audit material only, because anything that could void it is something an unauthenticated socket can trigger on demand (red-team reversal, 2026-11-10). A malformed code is `BAD_REQUEST` and leaves any existing grant untouched. The receipt carries the code **masked**, never in full, and never a token. `risk: write` because it changes *authority* (a `--read-only` caller must not be able to mint it), `design_write: false` because no project byte moves. CLI role only: a connector-role caller gets `BAD_REQUEST` with `detail: {pairCodeRequired: true, reason: "role-not-allowed", role}` — it is a role refusal, not an authentication one, and nothing is authorised. Not a connector action — the connector has no handler for it and never calls it | 30 s |
| `ping` | daemon | read | daemon | — | `{pong: true, version, connector: bool, pairedFingerprint: str\|null, windows: [obj]}` — `version` is the daemon's own build, so "the daemon answering me" and "the daemon my CLI was built from" can be told apart; `windows` (023, §3.5) is **one entry per online editor window** (oldest first), each with `windowKey`, `instanceId`, `instanceIdSource`, `connectorVersion`, `client`, `peer`, `connectedAt`, `lastSeen`, `routed` (calls it has answered), `projectName`, `projectUuid`, `pageUuid`, `pageType` — every optional field is `null`, never absent. `boardwise bridge status` renders it and adds nothing of its own; the pre-023 `activeInstance` / `recentRejections` keys are gone (no window is refused any more) | 30 s |
| `document.current` | connector | read | connector | — | `{project, pcb, schematicPage, active, type, typeSource, heuristic, tabs}` — `active` is the focused document, or **null** when none is focused (the host's placeholder uuid `"0"` is reported as `null` plus a `problems` line, as in `doc.list`); `typeSource`/`heuristic` say which read produced `type` (§10 item 5); when the host offers them, `active` also carries `projectUuid` / `libraryUuid` — the document's own `parentProjectUuid` / `parentLibraryUuid`, i.e. the channel that says which project the focused *document* belongs to, which is not always the project `doc.list` calls focused (`sys.identity`) | 30 s |
| `sys.identity` | connector | read | — | `{focusedProject, activeDocument, consistent, consistentBasis, pageUuid, readOnly, notes?}` — the editor's two identity layers side by side (018 §B): `focusedProject` is the project `doc.list` marks `focused` (`dmt_Project.getCurrentProjectInfo`), `activeDocument` is `getCurrentDocumentInfo`'s document plus the project it belongs to (`parentProjectUuid`, or the document's own per-kind info read when the host leaves that field empty). `consistent` compares the two project uuids and is **null** — never a hopeful `true` — when the comparison cannot be made, in which case `consistentBasis` says why (`no-active-document`, `unavailable`, or `focused-project-listing` when membership in the focused project's document list was the best available evidence). `pageUuid` is the active page's uuid. Read-only: nothing is opened, focused or written | 30 s |
| `sys.probe` | connector | read | connector | `checks`, `namespace`, `namespaces`, `functionsOnly`, `call`, `realm`, `instances`, `limit` | `realm: true` mode (R4 stage 1): `{version, connector, topLevel, realm: {kinds: {eval, Function, fetch, WebSocket, Worker, WebAssembly, crypto.subtle, …: typeof}, execution: {indirectEval, newFunction, dynamicImportDataUrl: {ok, value} | {ok: false, error}}, note}}` — every `kinds` entry is the member's `typeof` **except `crypto`** (no `.subtle`), which is `describeRandomHost(...)`'s description string (`"crypto=ok"`), **not** a `typeof` — whether this realm can turn a string into running code, measured with **constant** strings written in the connector (each evaluates to `6 * 7`); nothing from `params` is executed and any `realm` value other than `true` is refused. `checks` mode: `{version, topLevel, checks: {NAME: {present, kind, checked, missing, status, arity, notes?}}}` — `status` is the member's `typeof` and `arity` its declared `fn.length` for the members that read back as functions; enumerate mode: `{version, topLevel, namespaces: {NAME: {present, ownNames, functions, data, errors?}}}` — **read-only** introspection of the live API surface; `call` mode (025): `{version, topLevel, call: {action, params, result}}` — runs one **allowlisted read-only** registered action and returns *that action's own* answer, which exists because the daemon's catalogue is a load-time constant (an action registered after the daemon started is unreachable via `bridge call --action` until it is restarted). The allowlist is closed and read-only so this channel can never bypass the daemon's `create` gate. `instances` mode (550B): `{version, connector, topLevel, page: {uuid, type}, readOnly: true, instances: [{kind, primitiveId, method, status, arity?, call?, error?}]}` — resolves **one named PCB primitive per item** with `<manager>.get(primitiveId)` and reports whether the single method the type package declares on that instance is there (`pad` → `connected` → `getConnectedPrimitives(onlyCentreConnection)`, `line`/`arc` → `entireTrack` → `getEntireTrack(includeVias)` or `adjacent` → `getAdjacentPrimitives()`, `via` → `adjacent` only). `status` keeps the failures apart: `function` (the method exists and was called — `call` is then present), `absent` (the instance exists, the method does not), `not-found` (`get()` answered nothing for that id), `unavailable` (the manager namespace or its `get` is not on this build), `error` (the host threw from `get`/the method, or answered a non-array — a non-array is **never** reported as an empty list). `call` is present **iff the method was invoked**: `{ok: true, count, ids, truncated, unreadable?}` where `count` is the host's own array length, `ids` stops at `limit`, `truncated` says ids were held back and `unreadable` counts returned primitives whose `getState_PrimitiveId` would not read — only ids leave the editor, never the objects, their nets or their geometry. The **focused page must be exactly a PCB** (`activeDocument`'s direct getter): a wrong page, or a focus that cannot be proven to be a PCB, is `PAGE_MISMATCH` before any `get()`, and the probe never switches the page itself. It is a mode of its own, not a net-path: combined with `realm`/`call`/`checks`/`namespace`/`namespaces`/`functionsOnly` the call is `BAD_REQUEST`. **Pad rows and the ComponentPad fallback (550B, measured on EDA 4.1.100):** the instance `pcb_PrimitivePad.get(id)` answers has **no** `getConnectedPrimitives` — the type package declares it on `IPCB_PrimitiveComponentPad` — so a pad row carries `resolution` (`'direct'` when the base pad answered, and then **no component is enumerated at all**; `'component'` when the bounded fallback answered) and `componentFallback: {components, matches, readErrors, truncated}`: `pcb_PrimitiveComponent.getAll()` plus each component's `getAllPins()`, matched **only** by `getState_PrimitiveId`, capped at **512** components (a longer list is disclosed as `truncated: true`). One match calls the method **on that ComponentPad**; more than one is an `error`/ambiguous refusal, never the first match; a negative answer keeps `absent` **only** when the walk completed — any per-component read gap or a truncated scan upgrades it to `error`/`unavailable`, because "no ComponentPad has it either" is not a claim an incomplete scan supports. Components are enumerated and pins read; no net, no geometry, no write method. `line`/`arc`/`via` rows are byte-for-byte unchanged and carry neither key | 30 s |
| `sys.self_update` | connector | **dangerous** | connector | `bundleB64`, `version`, `confirm`, `reload` | `{ok, oldVersion, newVersion, bytes, database, reloadInMs}` — rewrites the connector's own bundle in IndexedDB and reloads the page (§8); **the permission grant is preserved**. `confirm: true` is required (`CONFIRMATION_REQUIRED` otherwise — the dangerous tier's token, added 2026-10-06 after it slipped the create gate wide open). `reload: false` (528A) writes the same records and schedules **no** reload — the stored build stays dormant until the editor re-evaluates the extension (opening the boardwise menu once), and the reply then carries `reloadInMs: 0` so the caller can tell the two apart; any other value, including an absent field, reloads as before | 30 s |
| `sys.get_document_file` | connector | read | connector | `fileType`, `fileName`, `password`, `timeoutMs` | `{fileType, source, scope: 'document', encoding: 'base64', name, mime, bytes, data, isZip, note?}` — the open **document** as an `.epro`/`.epro2` archive (025): the online half of the offline pipeline, so the bytes go through `load_epru_text → build_schematic_model` unchanged. `scope` is reported because it was measured (2026-09-23): the archive holds the *focused page* plus the library documents it references, **not** the project. The declaration gates this call on **工程设计图 > 文件导出** and says a missing grant throws *every time*; the connector cannot read grants, so a refusal carries the host's own message plus the documented gate in `detail.gate`/`detail.permissions`, and `isZip` is reported rather than assumed (an `.epro2` whose first two bytes are not `PK` will not parse) | 30 s |
| `sys.get_project_file` | connector | read | connector | `fileType`, `fileName`, `password`, `timeoutMs` | `{fileType, source, scope: 'project', encoding: 'base64', name, mime, bytes, data, isZip, note?}` — the whole **project** in one archive (every page, every library document, the PCB), i.e. the tier-`project-file` payload `boardwise checkup` tries first. **166**: these bytes feed *two* readings of one run — the schematic model (as always) and, since the tier now hands the archive to the offline PCB pipeline, the PCB review (`pcb_review`, the same runner `checkup --file` uses), so an online run on this tier reports the board's layout findings and not only its schematic ones. A live run that never got this archive says so explicitly (`completion.coverage.pcbReviewNotRun`) instead of reporting no layout findings and no reason. Gated on **工程管理 > 下载工程** — a *different* gate from `getDocumentFile`'s — so "the document export works" says nothing about this one; the same honest-refusal shape as above, with this call's own gate quoted | 30 s |
| `sys.get_document_source` | connector | read | connector | `maxChars`, `uuid`, `offset`, `withHash` | `{source, uuid, name, type, chars, maxChars, truncated, data, headLines, tail?, note?, notes?}` — one document's own source text, **unjudged**: the declaration is one line (`Promise<string \| undefined>`, `@beta`) and says nothing about the format, so whether it equals the `.epru` record stream is a probe question (`outputs/025_probe_p2_document_source.txt`). Truncates to `maxChars` and echoes both ends — a stream is recognised by its first and last records, and a head without a tail cannot be told from a different format. **`uuid` is honoured or the call is refused** (179): the host's `getDocumentSource()` takes **no arguments** (measured arity 0 on EDA 3.2.186), so it reads the *active* document and nothing else — before 0.5.11 the parameter was silently dropped and every caller asking for page A while page B was open received B's source under A's name (`outputs/178b/live/02_fullsrc_b4298962367251c8.json`). A `uuid` that is not the active document's is now `DOC_NOT_ACTIVE` naming both uuids and the `doc.open` that would make it readable; omitting `uuid` keeps the old behaviour (read whatever is active), and the read is never turned into a document switch, which would be a side effect this action is not entitled to. **Since 0.5.12 (R1-2) every answer names the document it read**: `uuid` / `name` / `type` in `doc.list`'s spelling (the name from the same listing `doc.list` builds), read before the host call; the focus is read again after it, and if the active document changed in between all three are `null` with a `notes` line — a source that may belong to either document is not given a name. A document the listing does not hold keeps its `uuid`/`type` with `name: null` and a note. **1223, optional paging + snapshot hash:** passing an explicit `offset` key (including `offset: 0`) or `withHash: true` selects a paged shape without changing the default shape: `data` is exactly `source.slice(offset, offset + maxChars)` (UTF-16 code units; `offset` must be an integer `0..chars` or `BAD_REQUEST`), `truncated` is `offset + maxChars < chars`, and the answer adds `offset`, `totalChars` and `nextOffset` (`offset + data.length` while more remains, else `null`). `tail` still previews the last 1024 characters only when truncated and is never spliced into `data`; the note names the window `[offset, offset + data.length)`. `withHash: true` (a non-boolean is `BAD_REQUEST`) adds `sourceSha256`: lowercase hex SHA-256 over the UTF-8 bytes of the **whole** source, not the slice, so every page of one snapshot carries the same value. Without an explicit `offset` key and without `withHash: true` the legacy keys and values are unchanged (no `offset`/`nextOffset`/`sourceSha256` keys added), and `uuid` keeps its `DOC_NOT_ACTIVE` guard on paged calls too | 30 s |
| `sys.set_document_source` | connector | **dangerous** | connector | `source` (**required**, non-empty), `uuid` (**required**, the active document's uuid), `confirm` | `{source, uuid, type, chars, hostAnswer: true, readBack, readBackChars, notes?}` — **R1-3, a reconnaissance instrument, not a maintenance action**: it rewrites the **active** document's source text through `sys_FileManager.setDocumentSource(source)` (declared `@beta`, `Promise<boolean>`, arity 1), i.e. the write half of the channel that 178b filed and 179 measured — the bridge could read a document's source but nothing could write one, so whether `doc.rename`'s measured `NOT_SUPPORTED` (`outputs/179/live/`) is repairable through the source was unmeasurable, because `sys.probe`'s `call` mode is a read-only allowlist and no probe could reach a write. **Intended use is a scratch page of the `test v4` project** (`sch.doc.new --yes` → rewrite → `sys.get_document_source` → `doc.delete_page`; the procedure is `outputs/R1/runbook.md` §R1-3) — the code cannot enforce that, which is why this is the tier's second member and the daemon refuses it without `params.confirm is True` (consuming the flag). `uuid` is **required and must be the active document** (179's `DOC_NOT_ACTIVE` shape; the host call cannot address a document, so an unguarded whole-document rewrite is the one shape this action never has — `doc.open` is how a caller makes its target active, and this action will not move the user's tab itself). The host's own answer travels instead of being trusted: anything but `true` is a **failure** naming what the host said (the declaration says `false` means the source was malformed), and a `true` is read back with `getDocumentSource()` — `readBack` is `identical` / `differs` / `unreadable`, a difference being **reported, not judged** (a host may re-serialise a document it accepts, and which of the two a difference means is the question the recon exists to answer). The active document is read again after the call: a focus move during the write is named in `notes`, because the text may have landed on the other document | 30 s |
| `sch.drc_check` | connector | read | connector | `strict`, `userInterface`, `includeVerboseError` | `{source, checked, mode: 'counts'\|'boolean'\|'unexpected', entryShape?: 'aggregate'\|'per-item', counts, entries?, total?, byType?, unparsed?, items?, passed, elapsedMs, args, page, uiRequested, notes?, raw?}` — `sch_Drc.check(strict, false, true)`. The answer's shape **changed between editor generations**, and both are read: the 025 §0 measurement (V3) found **aggregate counts only** (`[{type, count}]`); the 038 O3a measurement on V4.1.93 (2026-10-31, two pages of the test project) found **one object per finding** — `{type: 'warn', rule, primitives}`, no `count`, 519 of them — and the old reader, which only knew `count`, reported all 519 as `unparsed` beside `total: 0, passed: true`: a pass claimed over 519 warnings. An entry with a numeric `count` contributes that count and is **never split into several findings**; an entry with a legal severity (`fatalError`/`error`/`warn`) and no numeric `count` contributes **1**, its raw object kept in `items` as the per-item evidence (rule/primitives/net untouched); anything else — a string, an object with no legal `type`, a missing type — is counted in `unparsed`, never folded in as zero. `entryShape` says which shape the answer was (`per-item` as soon as one entry was read that way, else `aggregate`, and `aggregate` for an empty array); `passed` is **`null`** (unknown) as soon as anything was unparsed, because a partly understood answer may not claim either verdict. The raw host array is still returned **verbatim** under `counts`. The per-item *wording* the V3-era check hid stays unrecovered by panel reads: it went to the bottom panel, `SYS_PanelControl` has no read interface, and `sys.log_read` below (`sys_Log.sort`) was the candidate read path — the 111b live measurement (2026-10-04, test/P1) answered it: an API-driven check writes **nothing** to sys_Log under either `userInterface` value (only a menu-run DRC fills the panel). V4 returns the items in the array itself, so those need no panel read. A boolean answer is mode `boolean`, never an empty result. Throws on a non-schematic page; the refusal names the focused document | 30 s |
| `pcb.drc_check` | connector | read | connector | `strict`, `userInterface`, `includeVerboseError`, `maxChars` | `{source, checked, available, mode: 'groups'\|'boolean'\|'unexpected', groups, counts: {groups, returnedGroups, errors, errorsSource, items, byLabel, jsonChars}, truncated, elapsedMs, args, page, uiRequested, reason?, notes?, raw?}` — `pcb_Drc.check(strict, false, true)`, the DRC that *does* carry item detail. **Measured 2026-09-23** (`outputs/025_probe_p4_pcb_drc.txt`): the tree is `group.list[].list[]`, every node states its own `count`, and a leaf carries `ruleName`/`errorType`/`explanation.str`/`obj1`/`obj2`/`globalIndex`/`parentId`. Groups come back **verbatim** for the Finding-mapping layer; whole groups are dropped (never cut in half) to stay inside `maxChars`. A non-PCB page is never reported as a clean board — the declaration promises `undefined`, the host actually **throws** `指定的主题消息在对应的画布内没有相关订阅`, and both become `checked: false` + a `reason` naming the focused document. An *empty* PCB is not a zero-finding board either: the test project's empty PCB answered one "Netlist Error / Import Changes" (schematic has parts, PCB does not) | 30 s |
| `pcb.drc_ruleset` | connector | read | connector | `maxChars`, `all` | `{source: 'pcb_Drc', page, ruleset: {currentName, current, defaultName, realTimeDrcStatus, allConfigurations?}, reads: [{key, path, read}], missing, unreadable, jsonChars, elapsedMs, readOnly: true, notes?}` — the DRC rule set **in force on the focused PCB**, via `pcb_Drc.getCurrentRuleConfigurationName()` / `getCurrentRuleConfiguration()` / `getDefaultRuleConfigurationName()` / `getRealTimeDrcStatus()`; `all: true` adds `getAllRuleConfigurations()` (the whole catalogue, not this board's set). 025 got the leaves; this gets the rules they were checked against — same clearance on a different board is a different result, so leaves without a rule set are half an answer. Values come back **verbatim**, sanitised conservatively and only where JSON would break: **functions** dropped (the back-references that make an editor object graph cyclic), **`toJSON`-bearing objects rendered through the host's own serialiser** (a `Date` stays the instant it is, not `{}`), **cycles cut as `'(cycle)'`** at the point the walk would re-enter (dropping the key instead would make the reader guess whether the host said nothing or said something unrenderable); depth is bounded at 12 and **every cut is counted and named in `notes`**, so a clipped answer says so rather than looking complete. **Nothing is compared** — whether the rule set matches the board's process is a judgement the review layer makes. **No write is reachable**: `saveRuleConfiguration` / `overwriteCurrentRuleConfiguration` / `overwriteNetRules` / `createRuleConfiguration` / `deleteRuleConfiguration` / `renameRuleConfiguration` / `setAsDefault` / `startRealTimeDrc` / `stopRealTimeDrc` and the net-class / pad-pair / equal-length / differential-pair family are all off the list. **Focus discipline is `pcb.drc_check`'s** (025's boundary, `outputs/025_probe_p4_pcb_drc.txt` §1): a non-PCB focus is refused with `PAGE_MISMATCH` and the focused document named — **no auto `doc.open`**, opening the board is the caller's job. An absent member is reported in `missing`, an unreadable one in `unreadable`, and a board whose rule set could not be read at all is an outright `CONNECTOR_ERROR`, never an empty `current` that would read as "this board has no rules" | 30 s |
| `pcb.net_class.list` | connector | read | connector | `maxChars` | `{source: 'pcb_Drc', page, classes, netRules, count, reads: [{key, path, read}], missing, unreadable, jsonChars, elapsedMs, readOnly: true, notes?}` — the **real, host-persisted** EasyEDA PCB net classes plus the net-rule records, via `pcb_Drc.getAllNetClasses()` / `getNetRules()`. It answers a different question from `pcb.drc_ruleset` (which rule set the board is checked against) — **which nets are grouped and what their rules say** — which is why it is its own action rather than two more keys on that narrow read. Values are **verbatim**, sanitised exactly as the rule-set action sanitises (functions dropped, `toJSON`-bearing objects through the host's own serialiser, cycles cut as `'(cycle)'`, every cut named in `unreadable`); **no field is invented** for what the host has not been measured to send. **「could not read」 is never 「there are none」**: an absent member lands in `missing`, a throwing or unserialisable one in `unreadable`, and either way the key is `null` (**never `[]`**) and `count` is `null` rather than a fabricated `0`; `classes: []` beside a non-empty `netRules` is a real state and both are reported, because the two reads are independent. The router's **heuristic width ladder** (「signal / power / high-current」guessed from net names) is **not** this data and is never reported as a net class. **No write is reachable**: `createNetClass` / `deleteNetClass` / `modifyNetClassName` / `addNetToNetClass` / `removeNetFromNetClass` and the pad-pair / equal-length / differential-pair / rule-writer family are off the list. **Focus discipline is `pcb.drc_ruleset`'s**: a non-PCB focus is `PAGE_MISMATCH` with the focused document named and **no auto `doc.open`**; `active: null` is not evidence that a PCB is in front. Both members missing is an outright `CONNECTOR_ERROR`, not an empty board answer | 30 s |
| `pcb.connection_probe` | connector | read | connector | `from`, `to` | `{page: {uuid, type}, readOnly: true, from, to, errors, unknown, ignored, coverage: {scan, direct, unknown, ignored, errors, complete}}` — **559/559B**: the host half of `boardwise pcb connection`, two `REF.PAD` ends in and **host evidence** out: each end's resolution (`matches`/`candidates`/`readErrors`/`truncated`/`complete`), the resolved pad's own public fields (`primitiveId`, `padNumber`, `net`, `type`) from the same `snapshot` reader `pcb.readback` uses, and its `getConnectedPrimitives(false)` answer (`direct: {ok, status, count, ids, items, truncated, unreadable?, error?}`). **Direct-only — `getEntireTrack` was measured and withdrawn**: on one real net the offline 550 model separates into six disconnected copper components while `getEntireTrack(true)` answered 76 ids with `truncated: true`, four of them from *other* components (`evidence/559/entire-track-rejection.json`), so an id set is not a connected component and membership in one is not proof. The action therefore makes **no** `getEntireTrack` call, sends **no** `tracks[]`, and spends **no** id budget (`coverage.ids` is gone); multi-hop copper would need its own `getAdjacentPrimitives` graph contract and live validation. **No verdict and no path**: hop order, net length, impedance, clearance and DRC conclusions are all outside it; the verdict is projected in Python (`boardwise.core.connection`) from **typed, sourced direct** intersections only (`direct-shared-track`, `direct-other-pad`), and `sharedIds` is that intersection keyed by primitive identity — **evidence of a shared primitive, not a path**. **Via / fill / pour / polyline adjacency is not proof**: it is reported under `unknown` instead of being read as connectivity — and the Python projection adds its own named `unknown` row (`direct-non-proof-type`) for every directly connected non-proof type, so a negative answer does not depend on the host having sent one. A legacy payload that still carries a non-empty `tracks[]` is disclosed as `entire-track-unsupported` and blocks a negative; it is never read as evidence. Nothing absent is reported as an empty array — a missing `direct`, an unreadable `ids`, an id with no type, a failed/throwing method each keep their own name and the scan continues. The caps (512 components in **one** merged scan, 16 direct primitives per end) are disclosed in `coverage` with their `truncated` bits; **`coverage.complete` is the connector's own one-field summary, never a caller's premise** — a negative must be re-derived from the individual readings. **Focus discipline is 550B's `requirePcbFocus`**: the focused page must be exactly a PCB (`PAGE_MISMATCH` otherwise, focused document named, **nothing read**: 「a PCB exists」 is not 「a PCB is in front」); on the CLI this surfaces as a **refusal** — one line on stderr, empty stdout, exit 3 — never as an `INDETERMINATE` payload, and no `doc.open`/`doc.focus` is performed on the caller's behalf — the first board of a project is never assumed. **No write is reachable**: pad identity and the one direct connection method only. Params are closed: `from`/`to` are the only keys (anything else is `BAD_REQUEST`), each a single `REF.PAD` string split at the **last** dot so a pad number containing dots still parses | 30 s |
| `pcb.path_probe` | connector | read | connector | `from`, `to` | `{page: {uuid, type}, readOnly: true, from, to, nodes, edges, seeds, frontier, coverage, unknown, ignored, errors}` — **562**: the host half of `boardwise pcb path`, two `REF.PAD` ends in and **multi-hop graph evidence** out. `nodes[]` are typed vertices (`type`, `primitiveId`, `net`, `layer?`); `edges[]` are **directed** rows (`from`, `to`, `method`, `kind`, `callIndex`, `hostOrder`) — one row per direction the host actually answered, numbered by the call that produced it, so a caller can tell a reciprocal pair from a one-way claim; `seeds[]` are where the walk started, `frontier[]` the vertices it never expanded, and `coverage` discloses every cap (`scan`, `direct`, `adjacent`, `nodes`, `edges`, `perCallTruncated`, `budget`) with its own `truncated` bit. The two seams are each resolved pad's `getConnectedPrimitives(false)` and each Line/Via's `getAdjacentPrimitives()`; **`getEntireTrack` is never called** (559B: an id set is not a connected component — `evidence/559/entire-track-rejection.json`) and no `tracks[]` is spent. **No verdict and no path**: hop order, reciprocity, the three states and every refusal are projected in Python (`boardwise.core.livepath`), where only reciprocal adjacency is a hop and Arc / pad↔via contact / poured copper are named `unknown`/`ignored` rather than read as connectivity. **Focus discipline is 550B's `requirePcbFocus`**: the focused page must be exactly a PCB (`PAGE_MISMATCH` otherwise, focused document named, **nothing read**), no `doc.open`/`doc.focus` is performed on the caller's behalf, and on the CLI that surfaces as a **refusal** (stderr one line, empty stdout, exit 3) — never as an `INDETERMINATE` payload. **No write is reachable**: primitive identity, nets and the two adjacency methods only; params are closed to `from`/`to`, each a single `REF.PAD` split at the **last** dot | 150 s |
| `sys.connector_status` | connector | read | connector | — | `{present, readStatus, capabilities?, status, moduleBootstrapObserved, activateObserved, evaluations}` — the About box's own read-out, for a caller who cannot open the box. `status` is the same `ConnectorStatus` the box renders (so the two can never disagree): the transport `state`, the daemon's `paired`/`fingerprint`/`minConnectorVersion`, **`refusedCode`** (the error code the daemon refused this handshake with — the one reading that tells a pairing refusal from a protocol skew, §6), the 024 lifecycle counters — **`moduleBootstrapObserved`** (was our bundle evaluated in this editor runtime at all?), **`activateObserved`** (did the host dispatch `activate()`?), **`evaluations`** (how many times the bundle was evaluated) — and, since 026b, **`watchdog`**: `{state: 'running'\|'unavailable'\|'not started'\|'stopped', reason?, wakes, activityPosts, checkIntervalMs, activityTimeoutMs}`. That last field is the one that answers "why did this window sit there for hours": `running` means a Worker alarm is watching the page, `unavailable(<reason>)` means the host refused one and the window recovers **only** when the user brings it to the front (§7). `present: false` means no evaluation has published its runtime record — an extension that is not loaded, which is a different failure from one that is loaded and inert. **`capabilities` (087F2)** is a fact about the connector **build**, so every branch carries it: `{pcbRenderViewport: true, pcbNetClassList: true}` says this `export.render` accepts a **PCB** target and, since 551, that `pcb.net_class.list` exists in this build (`pcbNetClassList` absent = old connector = do not call it) and answers `channel: 'viewport'` + `evidenceGrade: 'viewport'` (#87②, 087F1). An **old connector omits the key** (or answers `false`) — read that as *no such capability*, never as a reason to probe it with a render call: the 087F1 branch is the PCB render itself, and on a connector without it the call either hangs until the caller's timeout or draws nothing. `liveevidence` gates its whole PCB-image channel on this bit (a missing key = zero `export.render` calls, `pcbImage: not-applicable` + the recorded host limit). Read-only: it never starts, stops or reconnects anything | 30 s |
| `sys.log_read` | connector | read | connector | `types`, `since`, `pattern`, `limit`, `maxChars` | `{source: 'sys_Log.sort', lines: [{timestamp, type, message}], count, total, truncated, types?, since?, pattern?, elapsedMs, notes?}` — the host's own log panel as text, via `sys_Log.sort(types?)` (111b). It was built as the candidate read path for the ERC's per-item wording that `sch.drc_check` only counts (025 §0 measured the schematic check answers aggregate counts with no detail, and 岳's panel showed 22 warn lines of full ERC text on 2026-10-04), and the **111b live measurement the same day answered that hope**: an API-driven `sch.drc_check` writes nothing to sys_Log under either `userInterface` value — the panel's ERC text comes from a human running DRC from the editor menu (inferred from the panel format; not yet re-confirmed by a manual run). So the action verifiably reads the panel — extension diagnostics, `openProject` events, menu-run ERC text when present — and cannot recover the wording of a harness-run check `types` is an `ESYS_LogType` value or array (`info`/`warn`/`error`/`fatalError`/`find`/`replace`/`openProject`), omitted = every type; `since` (ms epoch) keeps `timestamp >= since`; `pattern` is a case-insensitive substring; `limit` 1..5000 (default 200), `maxChars` 1..4000000 (default 200000) — whole lines only, a line that does not fit is **dropped, never sliced**, and `truncated` says so. `total` is the count before filtering, so `total` vs `count` is the size of what the answer left out. `message` is **verbatim**: never re-cased, trimmed, dedented or re-wrapped, because a log line is evidence and has to stay quotable. `sort` only — `export` is never called (it opens the editor's save dialog) and `clear` is never called (it would destroy the evidence); `find` is unused because `sort` plus this action's own substring filter covers it | 30 s |
| `sch.readback` | connector | read | connector | `includePrimitives`, `refs`, `offset`, `limit`, `withHash`, `uuid` | `{kind: 'sch', components, primitives, componentCount, unreadable?, reason?, problems?}` — `unreadable` is a **count** (unreadable rows + failed reads + `null` holes the host left), `reason` is the first of them, `problems` names an unusable focus reading. Each component row carries the optional `value` / `mpn` / `valueSource` / `mpnSource` lift (#87⑤, e.g. `{designator: 'C24', value: '100nF', valueSource: 'OtherProperty', mpn: 'CL05B104KO5NNNC', mpnSource: 'ManufacturerId'}`): `value` is `OtherProperty['Value']` only, `mpn` prefers `ManufacturerId` and falls back to `OtherProperty['Manufacturer Part'`/`'ManufacturerPart'`/`'partNumber']`, blanks are `null` (never `''`), numbers/booleans are stringified, and a failed getter keeps the row and is counted in `unreadable`. An **old connector** omits all four keys — that is not "no value", so the archive recipe stays the fallback (`docs/review-sop.md` §3.2). `pcb.readback` has **no** such keys. Refused with `PAGE_MISMATCH` when the focused document is a PCB (527B). **1223, optional filtering/paging/hash:** with none of `refs`/`offset`/`limit` passed and no `withHash: true` (and no explicit `uuid`) the legacy shape is unchanged, key for key. `refs` is an array of up to 1000 non-empty strings (deduplicated; invalid entries are `BAD_REQUEST`) and keeps only component rows whose `designator` equals one of them, in host order. `offset` (non-negative integer) and `limit` (integer 1..5000) slice the **filtered components only**; `primitives` are never sliced. Passing any of `refs`/`offset`/`limit`, or `withHash: true`, adds `totalComponents` (filtered count before the slice), `offset`, `nextOffset` (`offset` + returned component count while more remain, else `null`) and `snapshotHash`: lowercase hex SHA-256 of `JSON.stringify({kind, components: <all rows read>, ...(includePrimitives ? {primitives: <all primitive rows read>} : {})})` taken **before filtering and paging**, so different pages of one unchanged snapshot carry the same hash. `withHash` is a boolean (`BAD_REQUEST` otherwise). `uuid` (optional string) must equal the focused document's uuid or the call is refused with `DOC_NOT_ACTIVE` before any namespace is read. `nets` is not accepted on a schematic read: passing it is `BAD_REQUEST`, never silently ignored. `unreadable` keeps counting failures from the whole read, not just the returned page | 30 s |
| `pcb.readback` | connector | read | connector | `includePrimitives`, `refs`, `nets`, `offset`, `limit`, `withHash`, `uuid` | same shape with `kind: 'pcb'`; refused with `PAGE_MISMATCH` when the focused document is a schematic page (527B — the read used to die with `TypeError: … null (reading 'map')` there). **1223, optional filtering/paging/hash:** same legacy-default and enhanced-shape rules as `sch.readback` (`refs`, `offset`, `limit`, `withHash`, `uuid`; `componentCount` always equals the returned `components.length`; `unreadable` still counts the whole read). `nets` is accepted **only** on `pcb.readback` with a truthy `includePrimitives`; on a schematic call or without primitives it is `BAD_REQUEST`, never ignored. `nets` is an array of up to 1000 non-empty strings (deduplicated) and keeps only primitive rows whose `fields.Net` equals a listed net; rows with no string `Net` (including the leading `__meta` row) never match. The leading `__meta` row is still returned with its `returned` count being the host's pre-filter row count. `offset`/`limit` still slice components only; `primitives` are filtered by `nets` but never sliced, and `snapshotHash` covers the whole unfiltered/unpaged read including all primitives when `includePrimitives` is truthy | 30 s |
| `export.screenshot` | connector | read | connector | `fit` | `{format, encoding: 'base64', bytes, data}` — **diagnostic only**: cached frames | 60 s |
| `export.render` | connector | read | connector | `format`, `scope`, `ids`, `fileName`, `pageUuid`, `timeoutMs` | `{format: 'image/png'\|'image/svg+xml'\|'application/pdf'\|'zip', encoding, bytes, data, scope, channel, note}` — the document render (`scope`: page\|selection\|project, `channel: 'document'`, the only addition #87② made to this path). `pageUuid` (0.4.22): which page the render is about — resolved as `pageUuid` ?? the **active document**, then **activated** via `dmt_EditorControl.openDocument` before the export (a page that was never activated hangs this host, on png and svg alike — §10.28); the answer carries `activatedPageUuid`, and a page that cannot be activated is an honest error with **no export attempted**. `timeoutMs` (0.4.20) clamps into 1..60 s and defaults to the 30 s constant; a call that runs out answers `TIMEOUT` whose leading hypothesis is **the page never having been activated**, with `params.pageUuid` as the way to be unambiguous (§10.28 — the earlier "PNG rasterisation stuck" / "format=svg will work" reading is withdrawn). Since **0.4.21** the action also retires the export's own progress toast ~400 ms after it answers, on **both** outcomes — on 3.2.149 the toast is left behind even by a *successful* export. **#87② (PCB):** `sch_ManufactureData.getExportDocumentFile` has no PCB document member — on EDA 4.1.93 a PCB sent through it hangs until the caller gives up (measured 60 s), so a **confirmed PCB** target takes a different branch: the target's kind is read from `doc.list` when `pageUuid` is given, else from the active document (an unnamed kind, or a `pageUuid` the project does not list, keeps the old path — no guessing), the page is activated and **re-read** through `dmt_SelectControl.getCurrentDocumentInfo` (a page the read does not confirm as the active PCB is refused with **no capture taken**), then `zoomToAllPrimitives` + `dmt_EditorControl.getCurrentRenderedAreaImage` under the same `timeoutMs` deadline. The answer keeps the fields above with `format: 'image/png'`, `scope: 'page'`, `activatedPageUuid`, `activated: true` and adds `channel: 'viewport'` + `evidenceGrade: 'viewport'` and a `note` saying it is **not a document render** and freshness must be checked before it is used as visual evidence; it carries **no bboxes**. A PCB accepts `format=png` + `scope=page` only — `svg`/`pdf` and `selection`/`project` are refused by name (`NOT_IMPLEMENTED`, no data, no selection call, the schematic export never reached). Missing `zoomToAllPrimitives`/`getCurrentRenderedAreaImage`, no blob, 0 bytes, a non-PNG signature (the bytes are checked, never `blob.type`) and the deadline each answer their own named error. Scope of the claim: viewport level, per-board, EDA 4.1.93 — not a document render, not SVG/PDF, not selection/project, not V3, and not a licence to treat `export.screenshot` as evidence | 60 s |
| `canvas.highlight` | connector | read | connector | `uuids`, `color`, `clear` | `{highlighted, cleared, unresolved}` | 30 s |
| `sch.netlist` | connector | read | connector | `type` | `{type, source, size, text}` — the editor's own netlist | 60 s |
| `sch.geometry` | connector | read | connector | `bboxIds` | `{components, wires, pins, netlabels, texts, buses, circles, rectangles, arcs, polygons, bboxes, meta}` — raw `getState_*` dumps + **measured** sheet bbox. The six drawing sections are the empty-page proof's other half (566-A-2): a page holding only a note or a frame line is content, and every namespace reports `meta.available.<section>` plus its reason when the read failed. `netlabels` is the native `sch_PrimitiveNetLabel` dump when the host has that namespace; EDA Pro 4.1.100 (V4) has none — there a net label is a `sch_PrimitiveAttribute` row, either `Key == 'NET'`, or a `Key == 'Name'` row whose `ParentPrimitiveId` is a real wire and whose value equals that wire's own `Net` (696B2/696B3: `createNetLabel` writes the wire's `Name`, so each wire may carry several such rows and each keeps its own `primitiveId`/`X`/`Y`/`state`) — so the section is derived from those attribute rows, and only when the native namespace is genuinely absent. An absent/throwing/non-array attribute read, an unreadable `Key` (or, for a `Name`, an unreadable `Value`/`ParentPrimitiveId`, or a wire dump that could not be read), or a dump that disclosed a read error answers `available: false` with its reason, never `[]` (no `sch_PrimitiveAttribute` read happens on a host that has the native namespace) | 60 s |
| `sch.list_attributes` | connector | read | `pageUuid` (**required**), `parentPrimitiveId` | `{pageUuid, parentPrimitiveId, count, attributes: [{primitiveId, parentPrimitiveId, key, value, x, y, rotation, alignMode, fillColor, keyVisible, valueVisible}], readErrors}` — every `ISCH_PrimitiveAttribute` of the page (`sch_PrimitiveAttribute.getAll()`) or of one owner (`getAll(parentPrimitiveId)`), field by field (053P). `pageUuid` is checked against the focused page (`PAGE_MISMATCH`) — an empty or non-string one is `BAD_REQUEST`, because an unaddressed read would describe whichever page is in front. A field the host cannot hand over is named in `readErrors` with its attribute's `primitiveId`, never filled in as `null`; a missing namespace or `getAll` is `NOT_IMPLEMENTED` with the path, and a non-array answer is `CONNECTOR_ERROR` ("unknown, not empty") rather than an empty `attributes`. `sch_PrimitiveNetLabel` is never consulted — the two namespaces are different objects — and `createNetLabel`/`modify`/`delete` are never reached | 30 s |
| `sch.move_attribute` | connector | write | `pageUuid`, `primitiveId`, `parentPrimitiveId`, `expectedKey`, `expectedValue` (all **required**), `x`/`y`/`rotation`/`alignMode`/`valueVisible` (≥1) | `{pageUuid, primitiveId, parentPrimitiveId, key, value, before, requested, returned, after, applied, mismatched, readErrors?, modifyError?, readbackError?}` — move **one** existing attribute's text position (`sch_PrimitiveAttribute.modify`), after proving which attribute it is (053Q). **053U** adds `valueVisible` (strict boolean) as the one visibility member: a duplicated net name — a reversible Type-C pin that keeps its own NET — is hidden by setting its own ATTR's `ValueVisible=false`, **without** clearing the wire's `net`, deleting the ATTR or drawing across pins. It shares the identity guards and the closed allowlist (it may be the only requested field), `keyVisible`/`key`/`value`/font stay refused, and a `valueVisible` request is refused **before the write** when the host cannot read `getState_ValueVisible` back, so a hide is never taken that cannot be confirmed. `before`/`after` carry `valueVisible` only when the call asks for it — a 053Q call answers exactly as before. The page's own `getAll()` is re-read first and `primitiveId` must appear there with the stated `parentPrimitiveId`, `key` and `value`; **any mismatch is an error with zero writes** (`CONNECTOR_ERROR` carrying `mismatched`/`before`), and an id that is not on the page is `NOT_FOUND`. `expectedValue` may be an empty string but must be a string — it is compared literally, so `Name`'s `={Value}` is not expanded into a number. The write surface is closed: `x`/`y`/`rotation` must be finite numbers, `alignMode` a declared `ESCH_PrimitiveTextAlignMode` (1..9), `valueVisible` a strict boolean, and **every other parameter is refused by name** — `key`/`value`/`keyVisible`/font/colour fields are never forwarded and nothing from `params` is passed through. `modify` may return `undefined` and land anyway (measured for components 2026-09-13), so `applied` is decided only by a **fresh `sch_PrimitiveAttribute.get(primitiveId)`** read of exactly the requested fields; a field that does not read back equal is listed in `mismatched` and the call is an error, never a silent `applied: false`. `before`/`after` are the identity + pose fields read through `getState_*`; `get` (the read-back) is resolved *before* the write, so a host without it is `NOT_IMPLEMENTED` instead of a write nobody can confirm. No fallback to `sch.modify_primitive`, text overwriting or deletion | 30 s |
| `pcb.geometry` | connector | read | connector | `bboxIds` | `{bboxes: {primitiveId: {minX,minY,maxX,maxY}}, meta: {available: {bboxes}, requested, measured, reasons?, unreadable?}}` — the **measured** rendered box of PCB primitives via `eda.pcb_Primitive.getPrimitivesBBox`, one call per id (the host answers the **union** box of a list, so a per-id answer costs a call each — easyeda-agent's `pcbSilkAlign` measures every designator ATTR this way). Read-only: `pcb_Primitive`'s `create`/`modify`/`delete` members are never reached. An id the host has no box for, and a host whose measuring call throws, are both **named in `meta.unreadable`** with the reason: an empty `bboxes` otherwise reads as "measured, nothing there" when it may mean "this host cannot measure", and a caller that cannot tell the two apart reports a measurement it never took. Only finite `minX/minY/maxX/maxY` are recorded, so a half-filled box can never be mistaken for geometry. 174; the action 172's silk width reads | 60 s |
| `sch.doc.new` | connector | create | connector | `name` | `{schematicUuid, pageUuid}` | 60 s |
| `sch.place_component` | connector | write | connector | `lcsc` \| `deviceUuid`+`libraryUuid` \| `keyword`, `x`, `y`, `rotation`, `mirror`, `designator`, `pageUuid`, `timeoutMs` | `{uuid, device: {uuid, libraryUuid, name}, resolvedBy, elapsedMs}`; on a 30 s miss: `code: 'TIMEOUT'` with `{device, x, y, landedAnyway, landedCount, near}` | 60 s |
| `sch.place_cbb` | connector | write | connector | `uuid`, `libraryUuid`, `expectedName`, `symbolUuid`, `projectUuid`, `pageUuid`, `x`, `y`, `rotation`, `mirror`, `allowUnverifiedSourceSymbol` | `{uuid, libraryUuid, expectedName, symbolUuid, projectUuid, pageUuid, requested, symbolVerification, beforeCount, primitiveId, state, cbb, cbbSymbol, pins, preserved, problems, verified, partial, error?}` — one native reuse module (CBB / 复用模块) placed as a **block instance** via `sch_PrimitiveComponent.createCbbSymbol({libraryUuid, cbbUuid, uuid}, x, y, rotation, mirror)` (038Q15; declared `@beta`, so whether a host implements it is a live reading, not an assumption here). Four identities are verified **before** the single write: the module (`lib_Cbb.get` re-read, `name` must equal `expectedName`), the focus (`dmt_Project.getCurrentProjectInfo().uuid` **and** `dmt_SelectControl.getCurrentDocumentInfo()` — same uuid, same `parentProjectUuid`, `documentType === 1`; a mismatch is `PAGE_MISMATCH` with `detail.guard: 'project'\|'page'`), the source symbol (`lib_Symbol.get`: `uuid` must match; `libraryUuid`/`type 17`/`cbbUuid` are checked **when the record carries them**), and the page's own inventory (every component needs an id, finite x/y/rotation, a boolean mirror, and no repeated id — an incomplete or duplicated baseline is `CONNECTOR_ERROR` with **zero writes**). `lib_Symbol.get` answers nothing for the 038Q15 sample, so an unreadable symbol is refused unless the caller passes `allowUnverifiedSourceSymbol: true`; the answer then reports `symbolVerification.mode: 'unverified-source-symbol'` and never claims the symbol was verified. After the call the same guards are re-run and the result is **read, not assumed**: exactly one new id, every pre-existing component's geometry identical, `getState_ComponentType() === 'block_symbol'`, the requested pose, `getState_Cbb`/`getState_CbbSymbol` matching module/library/symbol, and `getAllPinsByPrimitiveId` **as an array** (an empty array is a real reading — the sample has no pins; a non-array is "ports unknown, not empty"); pin fields are read only through the accessors the type package declares and a missing one is omitted, never filled in. Anything that goes wrong **after** the write answers `{partial: true, verified: false, primitiveId, state, problems, error}` instead of throwing — the evidence (what landed, what changed) travels with the failure, and nothing is retried or rolled back | 30 s |
| `sch.place_project_cbb` | connector | write | connector | `schematicUuid`, `expectedName`, `symbolUuid`, `projectUuid`, `pageUuid`, `x`, `y`, `rotation` (fixed 0), `mirror` (fixed false) | `{schematicUuid, expectedName, symbolUuid, projectUuid, pageUuid, graph, resolution, requested, beforeCount, primitiveId, state, symbol, pins, preserved, problems, verified, partial, error?}` — a **project-local** CBB block (a module imported into the open project) placed with the ordinary project-symbol call `sch_PrimitiveComponent.create({libraryType: '2', libraryUuid: projectUuid, uuid: symbolUuid}, x, y, '', 0, false, true, true)` (038Q16B). The source identity is proved first: `dmt_Schematic.getSchematicInfo(schematicUuid)` must answer the same uuid, `parentProjectUuid === projectUuid`, `name === expectedName`, `itemType === 'CBB Schematic'` and `cbbSymbol.type === 17`, and those graph fields travel back as `graph`. `expectedName` is resolved through the 038Q16A **project scope** of `lib.cbb.search`, then **every** candidate is re-read with `lib_Symbol.get(uuid, 'project')` and matched on the *host symbol's* name (a search row's `name` is an index field, not an identity); exactly one local symbol must match, and `symbolUuid` must be that local uuid — zero matches, several, or a different uuid are refusals with **zero writes**, as is a full 100-item page whose catalogue may be truncated. The focus is guarded before **and** after (`dmt_Project.getCurrentProjectInfo` + `dmt_SelectControl.getCurrentDocumentInfo`, `documentType === 1`; `PAGE_MISMATCH` with `detail.guard: 'project'\|'page'`). The page inventory is complete first (unique ids, finite geometry) and again afterwards: exactly one new component, every pre-existing one's geometry identical, `block_symbol`, `getState_Symbol().uuid === symbolUuid`, the fixed pose, and `getAllPinsByPrimitiveId` **as an array** (empty is a real reading; a non-array is "ports unknown"). Anything after the write answers `{partial: true, verified: false, primitiveId, state, problems}` with the evidence kept — no retry, no rollback. `lib_Cbb.get` with the project scope, `createCbbSymbol` and every library write are never reached | 60 s |
| `sch.place_wire` | connector | write | connector | `points` (`[[x,y],…]`), `net`, `pageUuid` | `{uuid, net, points, landed, readback}`。顶层 `points` 回显请求，`readback.points` 保留宿主读数。支持正序、整列反向、共线分段变化和 V4 重复结点段对。若导线在请求端点向外直线延伸，必须覆盖完整路径，且请求网名与实际网名相同，才确认 `landed:true, readback.merged:true`。缺段、偏移、额外分支或明确异网返回 `CONNECTOR_ERROR` 和 `readbackMismatch:true`。几何读不到或延伸缺同网证据时为 `landed:null`。坐标容差为 0.01 绘图单位。回读优先取 V4 的 `Line`，并兼容 `PointArr`、`Points`、`PointArray`、`Polyline` | 60 s |
| `sch.place_netlabel` | connector | write | connector | `x`, `y`, `net`, `pageUuid`, `timeoutMs` | `{uuid, outcome, elapsedMs, landedAnyway: true·false·null}` — 8 s bounded；写**前**先读一次属性表做基线，`landedAnyway: true` 只在写后出现基线里没有的**新 primitiveId** 且它确实是网标（`Key=='NET'`，或父级是真 wire 且 `Name==wire.Net`）时给出——页面上原本就有同值同坐标的 `Name`（V4 每条 wire 的自动网名）不算本次落地；**null = 读不到/无法证明新旧**（既非落地也非没落地），不要盲目重试 | 60 s |
| `sch.place_text` | connector | write | connector | `content`, `x`, `y`, `rotation`, `color`, `fontSize`, `pageUuid` | `{uuid, content, decorative: true, landed, maxDelta, readError?}` — `sch_PrimitiveText`、**no connectivity**；写后回读坐标 | 30 s |
| `sch.place_power` | connector | write | connector | `kind`, `net`, `x`, `y`, `rotation`, `mirror` | `{uuid, landed, readback: {net, x, y, verified}, unverified?}` — 读不到 PrimitiveId 时 `landed:null` 且明写 UNVERIFIED | 60 s |
| `sch.place_netport` | connector | write | connector | `direction`, `net`, `x`, `y`, `rotation`, `mirror` | `{uuid, landed, readback: {net, x, y, verified}, unverified?}` — 读不到 PrimitiveId 时 `landed:null` 且明写 UNVERIFIED | 60 s |
| `sch.delete_primitives` | connector | write | connector | `pageUuid`, `primitiveIds` | `{deleted, notFound, failed}` — per-id honest result; the id index covers component/wire/text/pin (attribute primitives cannot be addressed by id) | 60 s |
| `pcb.delete_primitives` | connector | write | connector | `pageUuid` (the PCB uuid), `primitiveIds` | `{deleted, notFound, failed}` — component/line/via/pad/pour, guarded against the focused PCB | 60 s |
| `sch.modify_primitive` | connector | write | connector | `pageUuid`, `primitiveId`, `x`/`y`/`rotation`/`mirror` (≥1) | `{before, after}` — pose only; a wire has no pose in the type package and is refused | 60 s |
| `pcb.modify_primitive` | connector | write | connector | `pageUuid`, `primitiveId`, `x`/`y`/`rotation` (≥1) | `{before, after}` — pose only, guarded against the focused PCB | 60 s |
| `pcb.place_component` | connector | write | connector | `pageUuid` (**required**, the focused PCB's uuid), `lcsc` \| `deviceUuid`+`libraryUuid` \| `keyword`, `x`, `y` (mil), `rotation`, `layer` (`top`\|`bottom`, default `top`), `timeoutMs` | `{uuid, device, resolvedBy, requested: {x, y, rotation, layer}, placed: {x, y, rotation, layer, designator}, appeared, elapsedMs}` — a library device's footprint onto the focused board via `pcb_PrimitiveComponent.create` (R1-1; declared `@beta`, so whether a host implements it is a live reading in `outputs/R1/`). Same resolution ladder as `sch.place_component` (one shared resolver). `primitiveLock` is always false and no designator is set (the host assigns one). On a miss — timed out (`TIMEOUT`), threw or answered nothing (`CONNECTOR_ERROR`) — the board's component ids are diffed before/after the call, enumerated **per copper side** rather than with the layer-blind `getAllPrimitiveId()` (the type package does not say what the unfiltered call covers, so a bottom-side placement would otherwise read as "nothing landed" — PR #78 review LOW 1), and the error carries `{landedAnyway, appeared}` (`null` = the board could not be enumerated, i.e. unknown, never "nothing landed"); proximity is not used, because a part already near the point would read as a landing. A **timeout** with an empty diff also answers `landedAnyway: null` and "may have landed": 006b measured a placement committing *after* its deadline, so "this read saw none" is not "none landed" (016 §4 protection 4) | 60 s |
| `sch.component_pins` | connector | read | `primitiveId` | `{primitiveId, returned, pins, note?, readErrors?}` — the placed component's pins **with geometry** (x/y/number/name/rotation/length) | 30 s |
| `sch.set_pin_no_connected` | connector | write | `pageUuid`, `parentPrimitiveId`, `primitiveId`, `expectedPinNumber` (string), `noConnected` (strict bool) — all **required**; `expectedNoConnected` (strict bool, optional) | `{pageUuid, parentPrimitiveId, primitiveId, pinNumber, before, requested, after, coordinatesBefore, coordinatesAfter, applied, mismatched, returned?, modifyError?, note?}` — write **one** placed pin's native NoConnected cross via `sch_PrimitivePin.modify` (044). Only `noConnected` changes: the pin's **current x/y** are read from the same parent list and repeated in the `modify` property so the host does not re-derive the position — V4.1.100 measured `modify(id, {noConnected: true})` moving R pin2 from (520,500) to (520,-500) and rendering the NC cross off-page, with the coordinate restored when the flag was restored. x/y/net are **not caller parameters** and are refused by name; a pin whose coordinates cannot be read is refused **before** the write. The parent component's own `getAllPinsByPrimitiveId(parentPrimitiveId)` is re-read first: `primitiveId` must be one of its pins (never "the first pin"), that pin's `PinNumber` must equal `expectedPinNumber`, and — when provided — its current `NoConnected` must equal `expectedNoConnected`. Any mismatch is `CONNECTOR_ERROR` with **zero writes**; a missing parent/pin is `NOT_FOUND`, and an unreadable pin id or field is `CONNECTOR_ERROR` (absence cannot be claimed from a failed read). `applied` is a **fresh parent-pin read equal to the request**, never `modify`'s return value: both `NoConnected` **and** the coordinates must read back equal — an x/y that moved (the V4.1.100 failure mode, an NC cross on a re-derived pin) or a non-boolean/unequal flag is `CONNECTOR_ERROR` carrying `applied: false` and `mismatched`, so a silent no-op, `undefined` or off-page cross is never reported as success. `coordinatesBefore`/`coordinatesAfter` are the evidence, not parameters | 30 s |
| `lib.symbol.get` | connector | read | `uuid`, `libraryUuid` | `{uuid, libraryUuid, found, item, readErrors?}` — library symbol metadata; **no geometry** | 30 s |
| `lib.symbol_file.get` | connector | read | `uuid` (**one** symbol uuid, not an array), `libraryUuid` (omitted → forwarded as `undefined`, i.e. the host's system library; `''` refused), `fileType` (**required**, `elibz2` \| `elibz`) | `{uuid, libraryUuid, fileType, source: 'sys_FileManager.getSymbolFileBySymbolUuid', apiStatus: 'beta', encoding: 'base64', name, mime, bytes, data, isZip}` — one symbol's own container file, whole (038Q3). `lib.symbol.get` is measured to carry no pins and no body geometry, so the file is the remaining source — but **nothing is unpacked**: `isZip` reports the first two bytes only (not an elibz/elibz2 verdict), the filename is cleaned and never read as an identity, and the requested uuid is not echoed as proof of what is inside. Unknown params, an array uuid, an empty `libraryUuid` or any other `fileType` are refused before the host is called; a missing method is `NOT_IMPLEMENTED` naming the path; a throw or an `undefined`/`null`/zero-byte answer is `CONNECTOR_ERROR`, the throw carrying the host's own words plus the documented gate (**团队库 > 下载库**) in `detail.gate`/`detail.permissions`. Whether a host exports the file at all is unmeasured | 30 s |
| `lib.footprint_file.get` | connector | read | `uuid` (**one** footprint uuid, not an array), `libraryUuid` (omitted → forwarded as `undefined`, i.e. the host's system library; `''` refused), `fileType` (**required**, `elibz2` \| `elibz`) | `{uuid, libraryUuid, fileType, source: 'sys_FileManager.getFootprintFileByFootprintUuid', apiStatus: 'beta', encoding: 'base64', name, mime, bytes, data, isZip}` — one footprint's own container file, whole (038Q6). `lib.footprint.get` is measured to answer the package name and **no PAD geometry**, so the file is the next honest source. `getFootprintFileByFootprintUuid` was measured **present** (a `function`, arity 3) on EDA 4.1.93 (`outputs/review/038q6/footprint-file-api-probe-v2.json`) — **present is not working**, and whether a host exports the file is **unmeasured**. Nothing is unpacked and nothing is guessed: `isZip` is the first two bytes (never an elibz/elibz2 verdict), no manifest name / docType / member suffix / PAD number is derived from the name or the uuid, and the answer carries no pad list. No PAD 4, no pad numbering and **no electrical inference** (`U.2`/`U.4` in parallel is a datasheet question, not a file question) is claimed by this action. Unknown params, an array uuid, an empty `libraryUuid` or any other `fileType` are refused before the host is called; a missing method is `NOT_IMPLEMENTED` naming the path; a throw or an `undefined`/`null`/zero-byte answer is `CONNECTOR_ERROR`, the throw carrying the host's own words plus the documented gate (**团队库 > 下载库**) in `detail.gate`/`detail.permissions`. Shares one internal reader with `lib.symbol_file.get` (038Q6), so the two cannot answer differently about the same host behaviour | 30 s |
| `lib.device.get` | connector | read | `uuid`, `libraryUuid` | `{uuid, libraryUuid, found, item, readErrors?}` — includes `association.symbol`/`.footprint` | 30 s |
| `lib.device.search` | connector | read | `keyword`, `limit` (default 64) | `{keyword, returned, shown, items}` — each item carries `footprintName`/`footprintUuid`/`supplierId` | 30 s |
| `lib.footprint.get` | connector | read | `uuid`, `libraryUuid` | `{uuid, libraryUuid, found, name, item}` — footprint uuid → package name | 30 s |
| `lib.cbb.search` | connector | read | `query` (default `""`, the inventory entry point), `libraryUuid` (a library uuid, or the scope keyword `project`), `limit` (1..100, default 20), `page` (default 1) | `{query, libraryUuid, limit, page, count, items, source: 'lib_Cbb.search', apiStatus: 'beta'}` — one page of the host's native reuse modules (复用模块), each hit re-read through a second host answer and carrying `libraryUuid` + `libraryIdentitySource` (038Q1). **`libraryUuid: 'project'` is a scope keyword, not a uuid (038Q16)**: `lib_Cbb.get` is then not called at all — measured 2026-11-15, `lib_Cbb.get(ca89…, 'project')` is refused while `lib_Symbol.get(ca89…, 'project')` answers the block — so each hit is verified through `lib_Symbol.get(entry.uuid, 'project')` and must answer the same uuid, a `name` string, `type === 17` and `libraryType === '2'`; the item then reports `libraryUuid: 'project'` (the caller's scope, unchanged), the host symbol's own `libraryUuid` as **`sourceLibraryUuid`** (provenance only — it never replaces the scope; omitted when the host has none) and `libraryIdentitySource: 'lib_Symbol.get(project)'`. Every other library keeps `lib_Cbb.get` and its hard identity checks byte for byte. `count` is **this page**, never a library total; a non-array answer, a page larger than `limit`, a malformed item or a missing/contradictory verification answer is `CONNECTOR_ERROR` — an unreadable library is not an empty one. An omitted `libraryUuid` is passed as `undefined`, so the host's own system-library default applies | 30 s |
| `lib.cbb.get` | connector | read | `uuid` (**required**), `libraryUuid` | `{uuid, libraryUuid, found, cbb, source: 'lib_Cbb.get', apiStatus: 'beta'}` — one reuse module's identity plus its raw `boards` array; never opens the module project (038Q1). An unknown uuid answers `found: false, cbb: null`; a different `uuid` coming back, an empty `libraryUuid`, or a non-array `boards` is `CONNECTOR_ERROR` | 30 s |
| `lib.cbb.personal` | connector | read | — (no arguments; any parameter is refused) | `{libraryUuid, source: 'lib_LibrariesList.getPersonalLibraryUuid', apiStatus: 'public'}` — the uuid of **this workspace's** personal library (038Q14). `undefined`/`null` is `CONNECTOR_ERROR` with `detail.reason: 'personal-library-unresolved'`: **no personal-library uuid was resolved in this workspace/session**, and the type declaration only says a *private deployment* always answers `undefined` — that is not a diagnosis of this call (host state, workspace, sign-in and grants all remain possible), and an unresolved uuid is **not** evidence that a library is empty. A blank or non-string answer is refused the same way, a host that throws keeps its words, and an absent namespace/method is `NOT_IMPLEMENTED` naming `lib_LibrariesList.getPersonalLibraryUuid`. The system/project/favorite library reads are never called | 30 s |
| `lib.cbb.libraries` | connector | read | — (no arguments; any parameter is refused) | `{items: [{uuid, name}], count, source: 'lib_LibrariesList.getAllLibrariesList', apiStatus: 'public'}` — the workspace's **other** libraries as a list (038Q14 follow-up). The declaration states this list **excludes** the system, personal, project and favourite libraries (`getSystemLibraryUuid` / `getPersonalLibraryUuid` / … have their own reads), so it is **not** a substitute for `lib.cbb.personal`; the action writes nothing and registers no library. An **empty array is a real reading** (`count: 0`); a non-array answer (`CONNECTOR_ERROR`, "the library list is unknown, not empty"), an item that is not an object, an item without a non-blank `uuid` or a string `name`, a **duplicated** uuid, an absent namespace/method (`NOT_IMPLEMENTED`) and a throw are all errors. Items carry only `uuid` and `name` — host extras are not forwarded | 30 s |
| `lib.cbb.export` | connector | read | `uuid` (**required**), `libraryUuid` (**required** — the identity check is made against the library the caller names, so no system-library default applies) | `{uuid, libraryUuid, format: 'epro2', size, base64, source: 'sys_FileManager.getCbbFileByCbbUuid', apiStatus: 'beta'}` — one native reuse module's own `.epro2` container, whole (038Q14). **Identity first**: `lib_Cbb.get(uuid, libraryUuid)` is re-read and must come back with the same uuid, a non-empty library and a `boards` array, so bytes without a verified identity are never fetched (`found: false` is `CONNECTOR_ERROR` here, not the normal answer it is for `lib.cbb.get`). Then `sys_FileManager.getCbbFileByCbbUuid(uuid, libraryUuid, {fileName, fileType: 'epro2'})`, where **`fileName` is the module's own name** — `lib_Cbb.get`'s answer, passed verbatim, because the declaration documents that argument as 复用模块名 (`@jlceda/pro-api-types` index.d.ts:17087) — and a module without a usable (non-blank) name is refused **before** the file call. **Nothing is unpacked**: no record format is guessed, no `type 17` claim is made, and neither the library nor the project is written. `base64` is the file's bytes; a missing file (`undefined`/`null`), a non-safe-integer `size`, a zero-byte or **over-16-MiB** file, a missing `arrayBuffer()`, and bytes whose length disagrees with the declared `size` are all `CONNECTOR_ERROR`; a throw keeps the host's words verbatim (the connector cannot see the extension's grants, so the throw is a fact about this call, not a diagnosis) and names the documented gate (**团队模块 > 下载模块**) in `detail.gate` as the thing to re-check | 30 s |
| `sch.set_component_attribute` | connector | write | `primitiveId`, `attributes`, `key`, `value`, `pageUuid` | `{primitiveId, attributes, mergedKeys, applied, wrote, otherPropertyBefore, otherPropertyAfter, mismatched?, clobberedOtherKeys?}` — **one** `modify` per call, then a read-back; `applied` means the read-back matched | 30 s |
| `sch.doc.save` | connector | write | — | `{saved: true·"unknown", savedVerified, hostAnswer}` — 只有严格 `true` 才算保存；`false` 抛错；缺键/非布尔 → `"unknown"` | 30 s |
| `doc.list` | connector | read | — | `{documents: [{uuid, name, type, active}], projects: [{projectUuid, name, focused, opened, schematics, pcbs, documents}], active, schematicPages, pcbs, count, notes?}` — every page and PCB in the focused project plus a multi-project view (012 §五: non-focused projects report `documents: "brief"`, no document tree — focus them to enumerate); `active` is **null** when no document is focused, including when the host answers with its placeholder uuid `"0"` — the raw reading is kept in `notes` | 30 s |
| `doc.focus` | connector | write | connector | `pageUuid` or `tabId` | `{activated, tabId, title, documentType}` — puts an already-open tab on top; refuses NOT_FOUND when nothing is open for that uuid | 30 s |
| `doc.delete_page` | connector | create | `pageUuid`, `confirm` | `{deleted, pageUuid, name, confirmed, readBack: {pagePresent, remaining}}` — removes a schematic page; NOT_FOUND for a uuid the project does not list, and the host refuses a schematic's last page. **The host's `true` is not the answer** (566-D-3): the page table is read before and after the call, and `confirmed: true` means the table is exactly what it was minus that one page — a `true` that deleted nothing, deleted a different page, or came with an unreadable table is a `CONNECTOR_ERROR` carrying `confirmed: false` and the named difference (`targetPresent` / `missing` / `unexpected` / `readBack`). **Gated**: without `confirm: true` the daemon answers `CONFIRMATION_REQUIRED` and forwards nothing (§4) — a page comes back only from a human's instruction or explicit choice, not from an agent judging it "spare" | 30 s |
| `export.fab` | connector | read | connector | `pcbUuid`, `outDir`, `vendor`, `gerber`, `bom`, `bomTemplate`, `timeoutMs` | `{vendor, project, pcb, outDir, generatedAt, encoding: 'base64', files: [{role, name, mime, bytes, data}], manifest, failed, partial, note}` — Gerber + pick-and-place + BOM in one call with a manifest; preset `generic` (metric 4:5, drill table on, CSV P&P in mm, CSV BOM with every column — the 15 columns are sent as the two counting columns in `statistics` and the other 13 in `property`, disjoint lists whose union the host checks per column); a file the host refuses/empties/hangs on is reported per file in `failed`. `bom` is an override object limited to `filterOptions` — `[{property, includeValue}]` where a rule leaves a row **out** when the part matches `includeValue` (so the preset sends `'Add into BOM': 'no'`), and `null` means "send none, keep the host's own default rules". On disk the names are `fab_gerber.zip` / `fab_pick_and_place.csv` / `fab_bom.csv` | 240 s (`FAB_TIMEOUT`) |
| `lib.recommend` | connector | read | `query` \| `pageUuid`+`ref`, `topN`, `allLayers`, `timeoutMs`, `probes` | `{source, query, ref, component, target, layers: [{layer, api, called, args, hitCount, pagesFetched, reason?, error?}], returned, shown, candidates, 'stock/price', readOnly, placed}` — the ladder `searchByProperties({supplierId: <LCSC code>})` → `searchByProperties({value, footprintName})` → `search(keyword)`, 5 hits per page and 3 pages per rung; Basic parts first; **no stock/price**; never places. `timeoutMs` is the **per-page** deadline for one library search (default 20 s): a page that never settles is reported as that rung's `error` and the descent continues, instead of consuming the whole action. `probes` (≤10) replaces the ladder with raw `searchByProperties` calls: each entry `{properties, libraryUuid?, classification?, symbolType?, itemsOfPage?, page?}` is sent with **exactly** the arguments given (an argument the caller left out is not sent, so `arguments.length` is theirs) and reported as `{args, called, hitCount, pageSize, firstKeys, error?}`; the answer is then `{..., probes: […], probesOnly: true, layers: [], candidates: [], returned: 0, shown: 0}`. The `exact` rung's key is `supplierId` because that is the only properties key 3.2.186 indexes (§12) — `partNumber` / `partCode` are applied there and match nothing, so sending them would be a call that cannot return a hit | 90 s (`RECOMMEND_TIMEOUT`) |
| `review.mark` | connector | read | `pageUuid`, `marks` (`[{ref, ruleId, severity, text}]`), `clear`, `focus`, `color`, `zoom`, `markers` | `{mode: 'markers'\|'list', cleared, page: {components, designators, withoutPosition, active}, count, marked: [{position, marker, ref, designator, ruleId, severity, text, primitiveId, x, y}], unresolved: [{position, …, reason}], markers: {attempted, accepted, reason?}, focused?: {position, ref, zoomed, reason?}, readOnly, note, notes?}` — a review pass drawn on the focused schematic page: each finding's `ref` is resolved to its component's coordinates and marked with a rectangle. The marker API takes **shapes, not text**, so the rule id / severity / one-line summary come back in `marked` (`marked[k-1]` is marker k). `markers: false`, a missing `generateIndicatorMarkers` or a canvas that refuses it all degrade to `mode: 'list'` (the jump list, still carrying coordinates); a ref that is not on the page is reported per mark and the rest are still drawn; `focus: N` zooms to the Nth entry with `zoomToRegion`; `clear: true` removes the markers — it has **no page guard** (it clears whatever canvas is in front, which may belong to a different project; measured 2026-09-21), and with **no active document** it answers `cleared: true` with the note "no active canvas — nothing to remove" instead of reporting the host's refusal of a call that had nothing to act on | 30 s |
| `doc.open` | connector | write | `uuid` | `{uuid, tabId, opened, activated, document}` — switches the editor's active document, confirmed by asking the editor. On failure (`openDocument` answered no tab id) the error is a **diagnosis**, not a bare refusal (018 §B1): `CONNECTOR_ERROR` whose message names the focused project, the project the uuid belongs to (when a read can say so), whether the uuid is already open in a tab or listed among the open project's documents, and what to do (`switch the editor to project X first`, `use doc.focus`); `detail` carries the raw readings. A uuid no searchable project has says so, and says which projects could not be searched and why | 30 s |
| `board.doc.new` | connector | create | `schematicUuid`, `pcbUuid`, `boardName`, `confirm` | `{boardName, schematicUuid, pcbUuid, activeUuid, focused}` — creates the board entity through `dmt_Board.createBoard`, optionally renames it, reads back its associated schematic/PCB, then opens one and verifies the current document UUID. **Gated**: without `confirm: true` the daemon answers `CONFIRMATION_REQUIRED` | 60 s |
| `pcb.doc.new` | connector | create | `boardName`, `confirm` | `{pcbUuid, focused}` — **gated**: without `confirm: true` the daemon answers `CONFIRMATION_REQUIRED` | 60 s |
| `doc.rename` | connector | write | `uuid`, `name`, `type` | `{uuid, name, type, renamed, confirmed, notes?}` — dispatches to the per-kind `modify*Name` call and verifies against the editor's listing. `renamed` is the host's own claim and `confirmed` the editor's read, and the success shape is returned **only when the listing confirms** the new name (179). A rename that did not happen is an error: `CONNECTOR_ERROR` when the host claimed success and stored nothing, `NOT_SUPPORTED` when the host's call answered falsy and nothing changed — measured on EDA 3.2.186 for a schematic page, where `dmt_Schematic.modifySchematicPageName(uuid, name)` is present with the declared arity 2 and answers falsy without throwing, leaving the page named as it was (`outputs/179/live/`). Before 0.5.11 that came back as `{renamed: false}` with exit 0, so a caller reading the status saw a rename that never happened | 30 s |


### Notes on the action table

- **Table-row contracts are load-bearing.** The rows for `pair.authorize`, the
  `lib.*` reads and the placement actions carry exact field names, guards and error
  codes asserted by tests; edit a row together with the catalogue and connector.
- **`sys.connector_status` capabilities are build facts.** `capabilities` is present on
  every branch: `{pcbRenderViewport: true, pcbNetClassList: true}` says this build
  accepts a PCB `export.render` target and has `pcb.net_class.list`; an older connector
  omits the key or reports `false` — read that as "no such capability", never as a reason
  to probe with a render call.
- **`export.fab` does not write to `outDir`.** `SYS_FileSystem.saveFile` has no
  destination argument, so the action returns base64 files + `manifest.json` and
  `bridge export-fab --out DIR` writes them; `outDir` is recorded in the manifest. The
  Gerber export is a zip; the BOM's 15 columns go as two disjoint lists (`statistics`
  and `property`), its `filterOptions` are exclusion rules, and only the first two file
  names carry the suffixes the host appends. A partial bundle is exit 1.
- **`review.mark` draws what the marker API can draw and returns the rest.** One
  rectangle per resolved ref (`left/right/top/bottom`, colour, line width 2, zoom); the
  three text fields come back in `marked` in draw order. With `markers: false`, no
  marker API, or a canvas answering `false`, the response degrades to `mode: 'list'`
  with coordinates/reason; structural errors (page mismatch, unreadable page, bad
  `focus`, `clear` without the API) stay errors. `clear` deliberately has no page guard;
  with no active document it answers `cleared: true` and a note. Marker visibility is
  not a visual pass.
- **`lib.recommend` and `sys.probe` are honest measurements.** `lib.recommend` is
  focus-guarded; its `exact` rung sends `{supplierId}` (the keys that host actually
  indexes), the `properties` rung is declared and reports it cannot match on this host,
  and the keyword rung carries the rest; `probes` supplies up to ten raw argument lists
  for read-only measurement. `sys.probe` exists because a declared method and a live
  method differ (`getPngFile` answers `NOT_IMPLEMENTED`; `createNetLabel` never settles
  on 3.2.186): `checks` uses plain `typeof` reads from a generated name table,
  `realm` measures constant strings, `call` runs one allowlisted read-only action, and
  `instances` probes named primitive methods. Enumeration walks prototypes cautiously
  and reports `errors` rather than swallowing them.
- **The 006 draw-flow rows (`sch.netlist` onward) carry measured warnings.** See the
  original notes and [`docs/draw.md`](draw.md) for the drawing flow. Key ones:
  `sch.netlist` has no deprecated `getNetlist()` fallback (it hangs on 3.2.186; fallback
  belongs in the draw flow); `export.render` is the acceptance image and
  `export.screenshot` is cached-frame diagnostic only; `export.render` activates its
  target page (`doc.open` then `activateDocument`, read back with
  `getCurrentDocumentInfo`, since 0.4.23) and refuses with no export attempted if
  activation/read-back fails; `sch.place_netlabel` is bounded (8 s, `landedAnyway`
  tri-state) and on 3.2.186 cannot work at all (`createNetLabel` is v4); `sch.place_text`
  is decorative (no connectivity); `sch.place_component` can land after its 30 s
  timeout, so it reads the page back and its error says do NOT retry; blind retries stack
  parts. Details live in the [history archive](archive/bridge-protocol-notes-history-2026-12.md).


Notes that matter operationally:

- **`hello`'s 30 s is the client's wait for an *answer*.** The daemon's wait for the *first
  inbound frame* is a different number — `HELLO_TIMEOUT`, 5 s (§3.3). They are unrelated, and
  confusing them makes the handshake look far more forgiving than it is.
- **`ping` never reaches the editor.** It is answered by the daemon and reports whether a
  connector is attached. This is what `boardwise bridge status` calls. It is also **not a liveness
  probe for a window**: `ping` is daemon-owned, so neither hint is consulted (§3.5) and a stale
  `--instance` still gets a pong — verify an instance with `bridge status`'s `windows[]`, never with
  a ping that carried the id.
- **Only `role: "cli"` may originate editor actions.** A connector asking for `pcb.readback`
  gets `BAD_REQUEST` — the connector is the hands, not a caller, and this catches an accidental
  loop where the extension ends up talking to itself.
- **No connector attached** → `NO_CONNECTOR`, with a message naming the likely cause.
- **`export.screenshot` gets double the timeout** of everything else: the editor renders the
  canvas before replying, and a full-board render on a large design is slow. `fit: true` runs
  `zoomToAllPrimitives` first, which changes what the user sees — so it is opt-in
  (`--fit` on the CLI), never the default.
- **`canvas.highlight` resolves uuids to coordinates, then draws.** The official marker API
  (`dmt_EditorControl.generateIndicatorMarkers`) takes *shapes*, not ids, so each uuid is looked
  up through the primitive namespaces first. Uuids that cannot be resolved are reported in
  `unresolved` rather than silently skipped. Marker units are canvas units: mil on PCB, 0.01 inch
  on schematic — a marker drawn on the wrong document is a plausible failure, so `unresolved`
  being non-empty is the signal to check which tab is focused.
- **`clear: true` removes markers and ignores `uuids`.** It exists so a review pass can be
  reset without restarting the editor.


### Readback and three-state answers (572B)


- V4 的扁平导线读数有时由独立线段的端点对组成。对与请求点列不同的读数，若既可解释为连续折线、又可解释为中间有缺口的独立段，`sch.place_wire` 返回 `landed:null`，并在 `readback.readError` 说明歧义。整页的引脚连通另由网表核对。
- **`place_text` / `place_wire` / `place_power` 写后回读**（容差 0.01）：读得到且一致 → `landed: true` 并带实际坐标/`maxDelta`；`place_wire` 还接受同网宿主合并后覆盖请求拓扑、只在端点延伸的回读，并标记 `readback.merged: true`；异网、漏段、平移或无法解释的分支 → 抛 `CONNECTOR_ERROR`（`readbackMismatch: true`）；**读不到** → `landed: null` + `readError`——既不是成功也不是失败。
- **`sch.place_netlabel` 的 `landedAnyway` 是三态**：`true` 确认落地 / `false` 确认没落地 / `null` 读不到属性表。`null` 时**不要盲目重试**，重试会叠一枚 netlabel。
- **`sch.doc.save` 不再把任何真值当 saved**：只有应答里的 `saved` 严格为 `true` 才算保存；`false` 仍抛错；缺键或非布尔 → `saved: "unknown"` + `savedVerified: false`，并附工程状态回读（读不到则 `stateReadback: "unavailable"`）。
- **同步抛错不再归入 `TIMEOUT`**：`TIMEOUT` 只留给真正计时未答；`createNetLabel` 之类的同步失败现在报 `CONNECTOR_ERROR`，宿主原话保留在 `hostFailure`。


## 5. Error codes


| code | Meaning | Usually means |
|---|---|---|
| `UNAUTHENTICATED` | No `hello` in time, the token is empty/wrong, **or** a pairing write that nobody authorised | Since 549 a pairing refusal also carries `detail: {pairCodeRequired: true, reason}` and nothing else (§3.4) — `reason` is one of `no-grant`, `grant-expired`, `code-missing`, `code-mismatch`, `record-changed`, `connector-attached`. Read the 8-symbol code in the connector's panel and run `boardwise bridge pair <CODE>`; `code-missing` means the connector build is older than this feature and has to be updated. A token that is simply wrong still needs `boardwise bridge revoke` + a fresh `bridge pair`. A **wrong role** asking for `pair.authorize` is the one pairing-shaped refusal that is *not* here: it is `BAD_REQUEST` with `reason: "role-not-allowed"` (§4), because the socket authenticated fine and the action is simply not its to call |
| `PROTOCOL_VIOLATION` | `hello` not first, or `hello` sent twice | A hand-rolled client — or an extension bundle that reconnects without reloading the page |
| `VERSION_MISMATCH` | Protocol major differs | Daemon and connector from different checkouts |
| `BAD_REQUEST` | Malformed JSON, missing/invalid field, or wrong role for the action | A client bug — including a `targetProject` / `targetInstance` that is not a string (§3.5) |
| `UNKNOWN_ACTION` | Not in the catalogue | Typo, or an action that does not exist yet |
| `NOT_IMPLEMENTED` | Known to the connector, but this editor version lacks the API | Editor older than the connector expects |
| `NO_CONNECTOR` | The action needs the editor and none is attached | EasyEDA not running, extension disabled, or external interaction not granted |
| `CONNECTOR_ALREADY_ACTIVE` | **Retired (018 §A, removed by 023).** A second editor instance used to be refused while the first one's socket held the bridge | Nothing, today: the daemon sends this to nobody, because every authenticated window is registered (§3.5). It stays in the vocabulary because connector builds in the field read the code; the audit record `connector_rejected` is retired with it |
| `PROJECT_NOT_CONNECTED` | A `targetProject` hint that no connected window has open (023) | The project is not open, or its window has not announced it yet — a window that cannot read its project at all is listed as `(no project)` and reachable only by `--instance`. The message lists every online window as `projectName (instanceId)`: name one of them, or read it off `bridge status`. Since 192C the refusal also prints, per window, its **project name + uuid + windowKey — all three spellings**, and matching ignores a leading `/` (see the `bridge call` row). **Known issue (192C, tracked for v0.5.15): right after a `bridge update-connector` reload, a window does not announce its project until its first request — so `--project` reports `PROJECT_NOT_CONNECTED` even though the window is online. Send one `--instance <windowKey>` read-only request first; its response refreshes the context and `--project` routes again.** This is the same "the hello arrives before any project read" window as §E3, just after a reload instead of a restart |
| `PROJECT_AMBIGUOUS` | A `targetProject` hint that **more than one** connected window matches (023) | The same project open twice, or two sockets claiming one instance id (double activation). Nothing was forwarded; close the duplicate window or split the hint. Picking a window here is exactly the wrong-window write 018 measured |
| `WINDOW_UNSPECIFIED` | Several windows are connected and the request named none (023) | Add `--project NAME_OR_UUID` or `--instance INSTANCE_ID` (`bridge call …`). Not an error in the "broken" sense — it is the daemon refusing to guess which window was meant, and the message lists the candidates |
| `WINDOW_NOT_CONNECTED` | **Superseded by `INSTANCE_STALE` (185 §C), kept in the vocabulary.** A `targetInstance` hint that no connected window answers to (023 follow-up) | The daemon no longer sends this code: an instance hint that resolves to nothing live is reported as `INSTANCE_STALE`, which says the same thing and adds why it happens. A field build that still switches on this string has a branch that no longer fires |
| `INSTANCE_STALE` | A `targetInstance` hint that names no **live** window (185 §C) | The window is closed, or the id is stale: the connector mints a new instance id every time a window greets the daemon, so restarting the editor or reloading the page makes the old one name nothing. **This is not "the call worked and returned nothing"** — nothing was forwarded. The message lists every online window as `projectName (windowKey) 页 pageType pageUuid`; copy a `windowKey` out of it, or re-read `bridge status`. The daemon cannot tell an id it has never seen from one whose window has gone (a window is dropped from the hub when its socket ends, and no per-instance history survives), so both are reported under this one code |
| `CONFIRMATION_REQUIRED` | A `create` action (one that brings a whole document into the project **or takes one away**) arrived without `confirm: true` | Expected on the first call — re-send with `confirm: true`, or let the CLI ask (§4, 006c). Nothing was forwarded, so nothing was created and nothing was deleted |
| `WRITE_PROJECT_FORBIDDEN` | A **design write** was routed to a window whose project the daemon may not write into (537A3), or whose project it could not read from the editor at that moment (577) | The default policy allows `test v4` only (legacy V3 `test` / `test2` require `BOARDWISE_WRITE_PROJECTS`); a real project — and a window that named no project at all — is refused **after routing and before the design write is forwarded**. Since 577 the project is not the snapshot from the last response: every design write first asks the window `sys.identity` **inside its write lock**, requires `consistent: true` when an active document exists (`focusedProject` alone when there is none, so creating a first page works), and judges the answer. So the refusal names the project the editor reports *now*, and the call's only frame is that read-only probe — `No design write was forwarded`. An editor too old to answer (`UNKNOWN_ACTION`) and an answer that names the project neither by name nor by uuid (or leaves `consistent` undecidable) are refused the same way; `TIMEOUT`/`DISCONNECTED` keep their own codes. Name or uuid alone is enough — the allowlist matches either, as before. Allow another project with `BOARDWISE_WRITE_PROJECTS` (§8), or do the edit by hand in the editor. Reads, `doc.open`/`doc.focus`, `sys.self_update` and the `*` legacy switch are not affected and send no probe |
| `CONNECTOR_ERROR` | The connector raised, or refused (e.g. no image, canvas refused markers) | A document is not open/focused |
| `PAGE_MISMATCH` | The page (or PCB/board) the action was given is not the one the editor has focused; also a **read** aimed at a kind of document the editor does not have in front (527B B4: `pcb.readback` / `sch.readback` with the other kind focused) | A call aimed at a tab that is not in front — the guard exists so a write cannot land on the wrong page. Focus it first (`doc.focus`, or `doc.open` if it is not open) and re-check with `doc.list` . For a readback the refusal needs an **exact** focus reading (the `typeSource` `document.current` reports as `dmt_SelectControl.getCurrentDocumentInfo`); when the connector cannot name the focused document it reads as before, and says so in the answer's `problems` (an unnamed type means the guard did not run) while `null` holes the host left are **counted** in `unreadable` — a count, not a reason list |
| `NOT_FOUND` | The uuid / primitive id / designator the action named does not exist: not in the project, not on the page, or with no open tab | A stale reference — the document was renamed or deleted, the primitive is gone, or the tab is closed. Re-read `doc.list` / `sch.geometry` and address what the editor actually reports |
| `NOT_SUPPORTED` | The host's own call cannot do what was asked on this build, and answered instead of throwing (179) | `doc.rename` on EDA 3.2.186: `modifySchematicPageName` is present, takes the declared `(uuid, name)` and answers falsy without changing the name. Nothing was changed — a rename for this kind of document has no working editor call, so treat the name as unchanged rather than retrying |
| `DOC_NOT_ACTIVE` | The `uuid` the action was given is a document the editor does not have active, and the requested read can only address the active one (179) | `sys.get_document_source`: the host's `getDocumentSource()` takes no arguments. `doc.open {uuid}` the document named in the message, then read again — or omit `uuid` to read whatever is active. `sys.set_document_source` (R1-3): same refusal for the write, and there `uuid` is mandatory — the host's `setDocumentSource(source)` takes the text and nothing else (arity 1), so it rewrites whichever document is in front; `doc.open {uuid}` first |
| `TIMEOUT` | The connector did not answer within the action's timeout | Editor busy, modal dialog open, or a half-dead socket (§10) |
| `DISCONNECTED` | The answer never arrived, whoever was waiting for it — raised by the **client** when the daemon connection dies, and by the **daemon** when the window it was waiting on goes away while the call is in flight | Daemon stopped or the editor closed mid-call. A write whose answer never came **may still have landed**: read the document back before retrying |
| `INTERNAL` | Anything else; `message` carries the text | A bug — read the audit log |


Codes are stable identifiers, not English prose: clients branch on `code`, humans read
`message`. Retired or superseded codes stay in the vocabulary because field builds may
still read them; the table says which ones nothing sends any more.

## 6. Connector-side states

The transport reports six states. The split between `connecting` and `handshaking` keeps
the two failure families apart:


| state | meaning | if it stays here |
|---|---|---|
| `idle` | not started, or auto-connect is off | — |
| `connecting` | opening the socket | the daemon is not running / wrong port |
| `handshaking` | socket open, waiting for `hello` to be accepted | **pairing problem** — no authorisation is active, or this connector is not the paired one (§3.4) |
| `connected` | accepted; serving requests | — |
| `reconnecting` | closed, waiting for the backoff timer | daemon went away |
| `stopped` | stopped from the menu, or the daemon **refused** the handshake (the `detail` says which) | act on the refusal (below) |


A handshake the daemon refuses is **reported and stopped, never retried** (0.4.27, issue
#57 §12). Both refusal shapes reach the same code: `hello` answered `ok: false`, and the
id-less refusal `{"id": null, "ok": false, "error": {…}}` that `_close` sends. The
transport logs which one it saw, shows `stopped` with the code/message, and waits for the
user to act (`bridge revoke`, `bridge pair`, change builds or fix protocol).

Since 549 `About…` reads the refusal's own `detail.reason`: `no-grant` /
`grant-expired` send the user to the pair code and `bridge pair`, `code-missing` to a
connector update, `connector-attached` to the other window, and a plain wrong token to
`bridge revoke`. `sys.connector_status` carries the same reading as `refusedCode` and —
since 549 — `refusedPairCodeReason` when `pairCodeRequired` was present (that is also how
a pre-549 daemon is told apart). The public pair code is shown in `About…` (`pair code:
7K3M-9QXZ (stored)` / `(minted for this process)` / `NONE — <why>`), not in the status
object. A refusal for an undecodable frame while serving is logged, not a reason to stop a
live window.

`About…` prints state, URL, token source, daemon-reported pairing fingerprint, watchdog
state and last error. The token value is never shown — only its 8-hex fingerprint leaves
the daemon. The `watchdog:` line is one of `running (checks every 15000 ms, wakes after
30000 ms of page silence, wakes so far: N)`, `unavailable(<host refusal>)`, `not started
(auto-connect is off)` or `not started (no connection attempt yet)`; `unavailable` means
the window will not notice a dead socket while backgrounded until it returns to the
front.

## 7. Liveness and reconnect

`eda.sys_WebSocket.register(id, uri, onMessage, onConnected)` returns `void` and has no
`onClose`/`onError`; death is inferred, not observed, and the connect callback is
unreliable (§3.2). Two consequences:

1. **Heartbeat.** After a successful handshake the connector sends a `ping` request
   every 5 s. Three consecutive unanswered misses declare the socket dead and schedule a
   reconnect; any inbound frame clears the miss counter. Because the daemon answers
   `ping`, an answer proves the whole path (socket, daemon, routing) is alive.
2. **A fresh id per attempt.** The API ignores parameter changes for a live id, so each
   attempt registers a new id (`boardwise-1`, `boardwise-2`, …). Reusing an id would make
   the second attempt silently do nothing.

Backoff doubles from 1 s to a 30 s ceiling and resets on a successful connect. `stop()`
clears every timer, closes the socket and stops the watchdog Worker; a stopped transport
sends nothing. Only the newest overlapping attempt may hold the slot (`openTransport`);
a replaced attempt is stopped by name, and a `Stop` during an attempt in flight
invalidates it. A **refusal** (§6) is the one failure that does not reconnect; the menu's
reconnect is the way back after the user acts.

### 7.1 The background watchdog (026b)

Page timers are throttled in a background editor window (measured ~1 tick/minute; the
worst recorded case was a 7-hour foreground freeze with no reconnect), while a `blob:`
Worker's own timers are not throttled with the page. The connector ships one alarm in a
Worker, owned by the shared runtime (024) — one per editor runtime, never one per
evaluation:

- the transport reports **activity** on heartbeat sent, any inbound frame, connect
  attempt and successful handshake;
- the Worker checks every **15 s**; once the page has been silent for more than **30 s**
  it posts one `{type:'wake'}` per check (a frozen page must find it queued on unfreeze);
- `Transport.wake()`: `connected` with nothing outstanding → ping the socket;
  `connected` with any unanswered heartbeat → judge dead and rebuild now;
  `connecting`/`handshaking` → replace the attempt; `idle`/`reconnecting` → connect now
  with backoff reset.

**Measured outcome:** 0.4.18 fixed the wake reconnect timer and declared the socket dead
on the first unanswered heartbeat; 0.4.19 made the wake itself the probe and changed the
silence threshold 45 s → 30 s. Three 0.4.19 runs gave kill→hello **39.6 / 27.1 / 45.8 s**
(3/3 inside the 90 s brief); earlier 0.4.18 runs measured 62.8–114.9 s, and the connector's
own share is about 48.5–51.1 s. Full run-by-run tables and the honest frozen-state
boundary are in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

**Honest boundary.** The throttled row is measured; the frozen row rests on the same
Worker-timer measurement plus queued-message behavior — no controlled frozen-state
reproduction exists. Never describe the watchdog as making a window immune. If the host
refuses a Worker (CSP, missing constructor), the connector runs as before with no alarm
and says so in the log panel and `About…`. The daemon is passive about connector
liveness: a half-open socket can leave `status` reporting connected while actions time
out (§10.1).

## 8. Configuration reference


| What | Where | Default |
|---|---|---|
| Daemon host | `DEFAULT_HOST` | `127.0.0.1` (no public-interface code path exists) |
| Daemon port | `BOARDWISE_PORT`, `--port` | `61190` |
| Daemon state dir | `BOARDWISE_HOME` | `~/.boardwise` |
| Design-write projects | `BOARDWISE_WRITE_PROJECTS` (comma-separated project names / uuids; `*` = legacy full allow; an **explicitly empty** value denies every project). Do **not** persist it at User/Machine scope: leave user/machine env unset (default `test v4` policy); set it only in a child-process env for a task-authorized target — an already-running parent shell/daemon still carries whatever env it started with | `test v4` (legacy V3 `test` / `test2` are not allowed unless listed here) — anything else, and a window that named no project, is `WRITE_PROJECT_FORBIDDEN` (§4, 537A3; the project is re-read from the editor in the write lock first, 577) |
| CLI token file | `token_path()` | `~/.boardwise/token` |
| Paired connector token | `connector_token_path()` | `~/.boardwise/connector-token` (written only by an authorised pairing, §3.4) |
| Pairing authorisation | daemon memory only (`pair.authorize`, 549) | none; one grant, five-minute monotonic deadline, dropped on restart |
| Audit log | `audit_dir()` | `~/.boardwise/audit/YYYY-MM-DD.jsonl` |
| Connector URL | extension user config `url` | `ws://127.0.0.1:61190/eda` |
| Connector token | extension user config `token` | **generated** on first activation; nothing to type |
| Connector pair code | extension user config `pairCode` | **generated** from Web Crypto only (8 Crockford base32 symbols, shown `XXXX-XXXX`); no CSPRNG means no code, and a first pairing cannot be completed from that window. Its own key, so a reconnect reuses it and only an explicit re-pair replaces it |
| Connector auto-connect | extension user config `autoConnect` | on |


### The `bridge` subcommands

| Command | Exit | What it does |
|---|---|---|
| `bridge start` | 0 | Run the daemon in the foreground. Prints token path, audit dir, pairing path and one loud line per first-time pairing. Since 157 most commands auto-start a detached daemon (log under `~/.boardwise/log/`) and wait for the port. |
| `bridge status` | 0 / 1 / 2 | Daemon up + connector attached / daemon up, no connector / daemon unreachable. Prints the paired fingerprint and one block per online window (`windowKey`, build, project, page, peer, arrival, last seen, routed) plus `projects seen:` — read this table before `--project`. |
| `bridge revoke` | 0 | Delete the pairing record, audit `revoke`, and void any active grant (549). Needs no daemon. The next connector needs `bridge pair <CODE>`. |
| `bridge pair <CODE>` | 0 / 1 / 2 | Authorise one pairing (§3.4): sends the displayed `XXXX-XXXX` code over the CLI token to `pair.authorize`. Grant lives in daemon memory for five minutes; one successful pairing spends it. Exit 1 daemon refused (names reason), 2 blank code or daemon unreachable. The token never appears in output. |
| `bridge screenshot <out>` | 0 / 1 / 2 | Native canvas capture; `--fit` zooms to the board first. |
| `bridge export-fab --out DIR` | 0 / 1 / 2 | Calls `export.fab` and writes Gerber + pick-and-place + BOM + `manifest.json` into DIR (created if missing). `--pcb`, `--vendor`, `--gerber`, `--bom-template`, `--timeout-ms`. Exit 1 also for a partial bundle (arrived files stay on disk; missing one named on stderr). |
| `bridge highlight <uuid…>` | 0 / 1 / 2 | Draw markers; `--color`, `--zoom`, `--clear`. |
| `bridge call --action NAME [--params JSON] [--project NAME_OR_UUID] [--instance INSTANCE_ID] [--yes]` | 0 / 1 / 2 | Call one action and print its `data` as JSON. `--project` / `--instance` route to one window (§3.5); with several windows and no hint the daemon answers `WINDOW_UNSPECIFIED`; both hints → instance wins. `--yes` pre-confirms a `create` action. Exit 1 refused/failed (code + message on stderr, nothing on stdout); 2 bad `--params` (not a JSON object), no daemon or bad addressing. |
| `bridge update-connector [--instance INSTANCE_ID \| --all] [--no-reload]` | 0 / 1 / 2 / 3 | Hot-update the running connector from `connector/dist/index.js` (§8 below). Asks first unless `--yes`; exit 0 only after the window reloads and announces the stored version; 1 wrong/different build announced or write refused; 3 inconclusive inside the 30 s budget; 2 bad input/no daemon/unaddressed multi-window/`--version` mismatch. `--no-verify` skips read-back; `--no-reload` writes only (no activation), prints `written, NOT activated`, and needs no `--yes`. |

Connector token resolution order: `globalThis.BOARDWISE_TOKEN` → extension user config →
`?token=` on the configured URL → **generate one**. `ensureConnectorConfig()` writes a
generated token to extension storage before returning, and strips a token passed in the
URL so it is not re-sent on every reconnect. The same call ensures the pair code (549):
restore `pairCode` if stored, otherwise mint from Web Crypto and keep it for the process
(only an explicit re-pair or `pairCodeUsed: true` mints a new one).

#### The two envelopes, and what `bridge call` prints

Two shapes, and confusing them is the classic one-line bug (`d['result']` → `KeyError` on
a successful call):

```
{"id": "…", "ok": true,  "data": {…}}                        # the whole answer
{"id": "…", "ok": false, "error": {"code": "…", "message": "…"}}
```

There is no `result` key in this protocol. `_cmd_bridge_call` unwraps and prints
`json.dumps(data, ensure_ascii=False, indent=2)` as the only stdout; a failed call
writes `boardwise bridge call: <action> failed [CODE] message` (plus connector
`errorName`/`errorMessage`/`stack` when thrown inside the extension) to stderr and exits
1. A failed call never writes JSON to stdout. `--params` that is not a JSON object is
exit 2. Exit 0 is the only case with a payload, and the payload is the action's own
`data`.

### The commands that are not `bridge` subcommands

`boardwise doctor`, `review-mark`, `checkup`, `need-datasheet`, `triage` and `arch` are
top-level because they are not bridge operations:

| Command | Exit | What it does |
|---|---|---|
| `boardwise doctor` | 0 / 1 | Seven installation checks: `ping` (no HTTP surface), extension socket registered, five required methods are functions, daemon version matches install, connector build matches `connector/package.json`, editor version, focused project readable. Every line carries a fix; unreachable daemon is exit 1 here (deliberately not 2). |
| `boardwise review-mark <findings>` | 0 / 1 / 2 | Draw an offline `review --json` pass on the focused schematic page; `<findings>` is path, `-`, or JSON; `clear` removes markers. Prints finding↔marker table and unresolved refs; exit 1 is partial. |
| `boardwise checkup` | 0 / 1 / 2 / 3 | Full review: `project-file` → per-page → netlist ladder (`--file` offline fallback), host DRC, offline rules, modules, online screenshots / offline canvas SVGs, writes `report.json`, `report.md`, `architecture.md`, `design-intent.md`. |
| `boardwise need-datasheet` | 0 / 2 / 3 | Mark a device/pin that needs a datasheet; merge into an existing checkup report and recompute gates/exit code; offline only. |
| `boardwise triage` | 0 / 2 / 3 | Fill one `warning_triage[]` slot, update sidecar and recomputed gates/report; offline only. |
| `boardwise arch` | 0 / 2 | Offline architecture-skeleton generator; same loader as checkup `--file`, deterministic Markdown, no bridge. |

### Self-updating the connector (`sys.self_update`, 0.4.3)

`boardwise bridge update-connector` base64s `connector/dist/index.js` and sends
`sys.self_update`. The running connector rewrites its own installation and normally
reloads the page. It writes two IndexedDB records (`extensionsObjectStorage` bundle;
`extensionsIndex` only bumps `config.version` and `fileSize`, never permissions or
`isEnable`). The response is sent **before** the reload timer (500 ms), so the CLI learns
the outcome first; the connector knows its own uuid via `__BOARDWISE_UUID__`.

**Read-back decides success.** `newVersion` in the reply is an echo of the CLI input.
`update-connector` waits out `reloadInMs`, then reads the daemon's window table once a
second for at most 30 s: a window announcing the stored version → exit 0
`verified: running connector is now X.Y.Z`; a connection not online before the write
announcing a different build → exit 1 naming both; nothing conclusive → exit 3 (unknown
is not failed). `--no-verify` restores "ok then return 0" for callers that poll
themselves; `--instance` aims the write at one window (old id disappears on reload).

**Version is two layers.** `--version` sets `config.version`, a **label in the record**;
what a connector announces is `__BOARDWISE_VERSION__` inlined from
`connector/package.json` at build time. `--version` differing from `package.json` is
refused outright (exit 2, nothing written); a blank `--version` means default. A
`--bundle` built with another embedded version is still possible; the CLI cannot read
its embedded string and opens the failure triage with "same version string on both
sides first". `connector/extension.json` supplies the uuid and its version is tested
equal to `package.json`.

**`--no-reload` (528A) writes but does not activate.** The frame carries
`reload: false`; nothing reloads, the record is stored dormant, the command prints
`written, NOT activated` and skips `[y/N]`. It exits 0 on successful write / 1 refused /
2 bad input or addressing. An **older running build (<528A) ignores `reload: false`** and
reloads anyway; the CLI reads the reply's `reloadInMs` (non-zero means old build reloaded;
per-window for `--all`) and says so, exit 0 unchanged. A menu click re-evaluates the
bundle per window; after `--all --no-reload`, one click (or reload) per window is needed
for the stored build to run. On EDA 4.1.100 a menu click can bump `evaluations` while
`bootstrapAt` and the target behavior stay on the old bundle; verify the behavior you
need, not only the version string — if old behavior persists, save and restart the
editor.

**Stored is not running.** A window can come back announcing the old version while the
record holds new bytes (the bundle was not re-evaluated). Exit 1/3 both print the manual
route: uninstall the extension in EasyEDA → re-import the `.eext` → restart the editor,
then confirm with `bridge status`/`About…`. The catalogue has no uninstall/re-import/
restart action. The IndexedDB database/store names (`User_<teamUuid>_v6`) are
EasyEDA-internal, not a public API: the action enumerates `indexedDB.databases()`,
refuses zero or several matches, checks both stores and records before writing, and names
every failure. The bundle is ~218 kB base64 (0.4.6 measurement) against a 32 MiB frame
cap; the CLI refuses early with a "raise the limit" message if that stops being true.

**A reload does not restore focus.** It re-evaluates the connector and restores the
editor's own windows; focus can move to another project. Restoring it is deliberately not
implemented: `activateDocument` switches only the tab layer, there is no reliable
"editor ready" signal, and tab ids are per-load. After an update read
`bridge call --action doc.list`, then put the intended document back with `doc.focus`
(already open) or `doc.open`, and re-read before any write.

**Multi-window updates.** Several windows share one extension store, each keeps its own
build version, and a reload replaces the instance id. `--all` writes/reloads/verifies each
window (each line verified/unknown); `--instance`/`--project` addresses one window, and
'no addressing' with several windows online is refused before writing (exit 2). A
successful `verified` requires the old identity to leave the table and a new connection
to announce the stored version; never let another window's answer stand in for this one's
(`§10.27`). Historical measurements live in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

### Audit log

One JSON object per line, best-effort (a logging failure never breaks a call):


```json
{"ts": 1789000000.1, "action": "pcb.readback", "role": "cli", "ok": true, "ms": 41.2, "windowKey": "inst-…", "projectName": "test2"}
{"ts": 1789000000.5, "action": "connect", "role": "-", "ok": true, "peer": "127.0.0.1:54048", "origin": null, "user_agent": "…"}
{"ts": 1789000001.0, "action": "pair-authorize", "role": "cli", "ok": true, "pairCode": "7K****XZ", "fingerprint": null, "expiresAt": 1789000301.0}
{"ts": 1789000001.3, "action": "pairing", "role": "connector", "ok": true, "client": "boardwise-connector/0.6.2", "peer": "127.0.0.1:54048", "fingerprint": "53cd3b41", "authorizedBy": "pair.authorize", "pairCode": "7K****XZ", "authorizedAt": 1789000001.0}
{"ts": 1789000001.4, "action": "hello", "role": "connector", "ok": true, "connectorVersion": "0.4.10", "instanceId": "inst-…", "instanceIdSource": "hello", "windowKey": "inst-…", "tookOverFrom": null, "duplicateInstanceId": null, "projectName": "test2", "projectUuid": "uuid-…", "windowsOnline": 2}
{"ts": 1789000002.0, "action": "disconnect", "role": "connector", "ok": true, "actions": ["pcb.readback"], "windowKey": "inst-…", "projectName": "test2", "projectUuid": "uuid-…", "pageUuid": "page-…", "pageType": "sch", "routed": 7}
{"ts": 1789000003.0, "action": "revoke", "role": "cli", "ok": true, "fingerprint": "53cd3b41"}
```


`pair-authorize` (549) is the permission written when `bridge pair` mints a grant;
`pairing` / `re-pairing` is the result written by the handshake, carrying
`authorizedBy` and the same masked code. A refused pairing is audited with `ok: false`,
`pairCodeRequired: true` and — server-side only — `reason` / `pairedFingerprint` /
`pairCodeFailures` (the counter never invalidates anything, §3.4). Codes are **masked**
(first two and last two symbols) because the log outlives the five-minute window.

`connect`, `disconnect`, `hello`, `pairing`, `pair-authorize` and `revoke` are lifecycle
records (no `ms`); everything else is a request with a duration and, since 023, the
routed `windowKey`/`projectName`. A `hello` record carries the hub key and
`windowsOnline`; `disconnect` carries the window's last-known project/page. A token — or
any slice longer than the 8-hex fingerprint — must never appear here. `connector_rejected`
is retired with 018/023 and nothing writes it.

## 9. Security posture

Stated plainly because it is the whole threat model:

- **Loopback only.** The daemon binds `127.0.0.1`; no code path listens publicly.
- **Two secrets, one per role.** `~/.boardwise/token` is the CLI's (32 random bytes as
  64 hex, created on first `bridge start`, mode 0600 on POSIX);
  `~/.boardwise/connector-token` is the connector's, written only by an authorised pairing
  (same-directory temp file + `os.replace`; a failed write leaves the old record intact).
  Neither token authenticates the other role. On Windows `chmod` is a no-op and default
  profile ACLs are the protection.
- **The connector is not sandboxed.** Anything `eda.*` exposes is reachable by an
  authenticated caller. The token is the only gate; it is never logged, echoed in status
  or included in error `detail` — only its 8-hex fingerprint is.
- **The token is not a capability boundary against local processes.** Any process as the
  same user can read these files. Pairing resists another program or web page getting
  there first; not a process that already reads the user's home directory. The pairing
  grant is a five-minute authorisation the user mints from the CLI, announced on the
  console and undoable with `bridge revoke`.
- **The pair code is public and minted from Web Crypto alone.** It authorises exactly
  one pairing write inside five minutes. No CSPRNG means no code (first pairing cannot
  complete from that window; an existing token still reconnects).
- **The connector token may have a weaker provenance.** `Math.random` fallback is
  disclosed in the log panel, `About…` and the stored value (`webcrypto:<hex>` /
  `math:<hex>`, one key since 0.2.3). It does not move the local-process boundary: that
  attacker can read the token regardless; anyone who cannot read the file cannot observe
  this process's PRNG. The source is shown so the user can refuse a `Math.random` pairing.
- **`Origin` is diagnostic, not authorisation.** The daemon records `Origin` and
  `User-Agent` on `connect`; `check_origin` currently allows every handshake (004d owns
  any general rule). Since 549 a pairing write requires the CLI-issued grant, whatever
  the `Origin`; a caller presenting the stored token is accepted whatever its `Origin`
  (a page cannot learn the secret), and a non-browser client can omit the header.
  Historical pre-549 Origin-gate details are in the
  [history archive](archive/bridge-protocol-notes-history-2026-12.md).

## 10. Known limitations (v0)

Recorded so a future session does not have to rediscover them. Item numbers are stable
for cross-references; long measurement narratives for each item are in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

1. **Half-open connectors look alive.** `status` reads hub socket states; a dead TCP
   peer can stay "online" until an action times out. Workaround: `boardwise bridge
   screenshot` (a real round trip) for a foreground window. Background recovery is
   bounded by the Worker watchdog (0.4.18 fixed the miss limit; 0.4.19 made the wake a
   probe; measured 3/3 under 90 s, details archived), never guaranteed immune.
2. **Windows are registered, not deduplicated.** Every authenticated connector gets a
   hub row; callers address `--project` or `--instance`. A retired window is not
   re-routed; a duplicate instance id is reported as `PROJECT_AMBIGUOUS`; no pushed
   context updates; one workstation only. The per-project pairing table/`connectors.json`
   was withdrawn (see item 24): `--project` is routing, not per-project pairing.
3. **`canvas.highlight` cannot reliably mark pads, tracks or vias by uuid.** Other
   primitive kinds fall back to namespace `get(uuid)` and start coordinates; a track is
   marked at its start point, not along its length.
4. **Write actions exist and are not limited to the draw flow.** `sch.place_*`,
   `sch.set_component_attribute`, `sch.doc.save`, delete/modify primitives, `doc.focus`
   and `doc.delete_page` are reached through `bridge call` or gated draw commands.
   Cleanup a drawing by deleting its primitives (not the page); deleting a page is
   `create`-tier with confirm; no DRC write via bridge.
5. **`document.current` corrected:** it reads
   `dmt_SelectControl.getCurrentDocumentInfo` (same call `doc.list` uses); `typeSource`
   says which read produced `type`, and a `heuristic: true` result must not be used as a
   criterion. `tabs[]` is display-only. The old "all three documents" claim is archived.
6. **`sch.readback` / `pcb.readback` summarise primitives.** Editor objects are
   method-based; unknown fields surface through the shallow per-item `fields` bag, nested
   structures reduce to `{count}` / `{object: true}`.
7. **The editor's globals are not `globalThis`.** `eda` is a context global; pass the
   facade explicitly from `index.ts`, never look it up off `globalThis`. The transport
   has no global fallback.
8. **The connect callback cannot be trusted.** `register`'s 4th callback is advisory;
   trigger `hello` from inbound frames. Anything assuming a working connect callback will
   silently never run.
9. **Withdrawn claim: an out-of-flow netlist export comes back empty.** It was a probe
   bug (the payload is a JSON string under `data.text`; the probe stopped at `data`). The
   export is not anchored to a focused page and there is no save-ordering problem. Kept
   because `docs/implementation-log.md` points here.
10. **A netlist export immediately after a write can be stale.** The editor recomputes
    connectivity asynchronously; `sch.place_wire` then an export can describe the page
    before the wire. `engines/draw.py::_settled_netlist` saves/exports until two
    consecutive reads agree (max four attempts), records attempts and marks untrusted if
    it gives up.
11. **`export.screenshot` gets 60 s because a render is slow — a guess, not a timed
    measurement.** Revisit this number first if large-board screenshots time out.
12. **Closed in 0.2.0:** the socket wiring is covered by `tests/wiring.test.mjs` and
    source guards; `index.ts` injects the editor through `facade.ts` (the only module
    allowed to touch the host global), and two guards forbid both spellings of the old
    bug (`globalThis.eda` / silent fallback).
13. **Closed in 549:** a connector cannot pair itself on arrival. The `Origin` gate (and
    its real-editor `https://pro.lceda.cn` failure) was replaced by the CLI-issued grant;
    the 549 proof is loopback simulation, not a real-editor acceptance run.
14. **`revoke` cannot exclude one token.** It forgets the pairing and voids the active
    grant; any connector with a new authorisation can pair next, including a reinstalled
    one. Distinguishing distrust from reinstall is not possible from token alone.
15. **The connector shows a fingerprint it did not compute.** `About…` reports the
    fingerprint the daemon sent in `hello`; it is not proof of possession (compare it with
    `bridge status`).
16. **Token provenance diagnosis:** 0.2.0's "no token" was attributed to missing Web
    Crypto; 0.2.1 disproved that (`crypto=ok`), and 0.2.2's `activation:` line found
    `NEVER RAN`. The `storage:` / `token:` mismatch was a second defect fixed in 0.2.4
    (item 23). 0.2.2+ reports token source and activation state; long saga archived.
17. **A `typeof` probe cannot tell a working function from one that throws.**
    `describeRandomHost` calls it since 0.2.2; `crypto=ok` means it worked.
18. **Nothing recorded whether `activate()` ran before 0.2.2.** The extension can look
    healthy while doing nothing; `About…` now reports `NEVER RAN`, `<time> ok` or
    `FAILED`, and a rejected activation is logged and toasted.
19. **`setExtensionUserConfig` resolving `false` was ignored before 0.2.2.** It is now
    reported via `tokenNote`.
20. **The token is generated by the connector, not issued by the daemon.** A connector
    without a random source cannot pair; daemon-issued pairing would need another
    handshake step.
21. **Half-write theory withdrawn.** 0.2.3's single-key format disproved the old "two
    adjacent writes" story; the real cause was two store views (item 23). The surviving
    shape is one `token` key holding `"<source>:<64 hex>"`, with legacy bare hex still
    read as `legacy format`; the upgrade forced no re-pair. Do not cite the editor
    storage as a known non-transactional defect.
22. **The editor may never call `activate()`, and menus give no hint.** Since 0.2.5 the
    module-scope bootstrap is the primary path (`bootstrapAtModuleLoad()` → `connectOnce`),
    the self-arm/menu click is a safety net, and `activate()` is a supported trigger
    through the same gate. 0.4.13 routes `About…` through the shared controlling runtime.
    Acceptance/measurement history is archived.
23. **One box, two store views (fixed 0.2.4).** `about()` resolved config via a
    not-yet-created facade while `storageLine()` created it, so one box could say
    `token: NONE` beside `storage: readable`. `about()` now creates the facade first and
    a regression test installs a token before any activation. Two diagnostic paths can
    disagree — suspect the observer first.
24. **`eda.sys_Storage` is shared by the editor, not scoped per project.** The
    per-project pairing table/`connectors.json`/`AMBIGUOUS_TARGET` were withdrawn before
    being built; since 023 the window hub replaced the single-connector model. `--project`
    is a routing hint, not a pairing record. Sideloading a connector resets the store and
    is the real source of the 2026-09-14 `UNAUTHENTICATED` waves (§3.4).
25. **The startup blind spot is bounded since 0.4.1.** The bootstrap catches/logs,
    releases the one-shot claim and retries on a bounded (~29 s) schedule; 5/5 cold starts
    connected with zero clicks and no re-pairing. It is loud in the log panel.
26. **An ambient HTTP proxy breaks a loopback connect and looks like a dead daemon.**
    `websockets` 17 defaults `proxy=True`; `BridgeClient.open` passes `proxy=None`, and
    `tests/test_bridge_cli.py` pins it. Rule: a loopback destination never uses a proxy.
27. **One editor profile, one extension record — multi-window consequences.** Windows
    share the IndexedDB store (`User_<teamUuid>_v6`), so `sys.self_update` in a second
    window reports the record already updated; the write is what triggers that window's
    reload, so `--all` writes each and reports one change per shared record. A reload
    mints a new `instanceId` (old id dies); the reloaded window is anonymous until its
    first answer, so use `--instance` during the gap. Details/timings archived.
28. **A hung export means the target page was never activated (issue #5).** Since 0.4.23
    `export.render` activates via `doc.open` (`openDocument` + `activateDocument`) and
    requires `getCurrentDocumentInfo` read-back before exporting; refusal means no export
    attempted. 0.4.21 retires the export progress toast best-effort after answering.
    A healthy connection proves only the channel — a host that never settles times out.
    PCB uses the measured viewport branch (`capabilities.pcbRenderViewport`), never the
    schematic document-export path; PNG/viewport evidence is not a visual pass.
29. **The daemon does not change version when the CLI does.** `ACTIONS`, error codes and
    routing rules are load-time constants of the long-lived daemon process. The daemon's
    version travels on the `hello` ack; `client.py` compares it with `boardwise.__version__`
    and prints one WARN per process on mismatch or missing version, pointing at
    `boardwise bridge start`. Restarting closes every online connector socket, so it
    stays the operator's action; `doctor`'s own version check is unchanged.

## 11. Relationship to `easyeda-agent` frames

The envelope is deliberately close to frames reconnoitred from `easyeda-agent` (MIT) in
2026-08, so behaviour learned there transfers: `id` correlates, `ok` decides, `error.code`
is machine-readable. Two deliberate differences:


1. Results travel in `data`. `easyeda-agent` spreads them across `result` / `context` /
   `artifacts`; one field is easier to validate and to type on both sides.
2. The action catalogue is **declared**, not discovered at runtime. `ACTIONS` in `protocol.py`
   is the single source for the daemon's routing table, the CLI's `--help`, and the docs — so an
   action cannot exist in one place and be missing in another.


## 12. How the claims here were verified

The current contract is pinned by executable tests, not prose alone:

| Area | Tests / evidence |
|---|---|
| Envelope, routing, error codes, role guard, audit | `tests/test_bridge.py` (real WebSocket on `127.0.0.1:0`), `tests/test_bridge_cli.py` (real daemon subprocess on a free port) |
| Frame classification, banner/first-frame hello, heartbeat, reconnect, requestFrame shape | `tests/test_bridge.py`, `connector/tests/protocol.test.mjs`, `transport.test.mjs` |
| Pairing grant, refusal reasons, `role-not-allowed`, revoke/void | `tests/test_549_pairing_authorization.py`, `tests/test_bridge.py`, `tests/test_bridge_cli.py`, `tests/test_doc_claims.py` |
| Connector wiring, token provenance, About box, self-update/read-back | `connector/tests/wiring.test.mjs`, `random.test.mjs`, `config.test.mjs`, `package.test.mjs`, `source-guard.test.mjs` |
| Action catalogue ↔ §4 table ↔ connector handlers | `tests/test_action_catalogue.py`, `tests/test_594_cli_contract.py`, `connector/tests/contract-drift.test.mjs` |
| Documented action rows and warnings | `tests/test_038q14_cbb_native.py`, `test_038q15_cbb_placement.py`, `test_038q16_project_cbb.py`, `test_038q6_footprint_file_read.py`, `test_551_pcb_net_class_list.py`, `test_r1_bridge_completion.py`, `test_188b_low_items.py`, `test_doc_wave1_bridge_cleanup.py` |
| This page's links, pins, action coverage and archive | `tests/test_doc_claims.py`, `tests/test_doc_wave1_bridge_cleanup.py`, `tests/test_agent_governance.py` |

Everything except the `eda.*` calls themselves is automated; §13 lists what remains for
a human with the editor open. The historical row-by-row verification ledger and old
test counts are preserved in the
[history archive](archive/bridge-protocol-notes-history-2026-12.md).

**Five claims are not automated (or were settled only on the machine):**

1. That the editor delivers the banner, so `hello` reaches the daemon — confirmed on the
   machine 2026-09-13, not reproducible in CI.
2. That `eda.sys_WebSocket` is reachable from the extension's scope — wiring is tested
   and both old spellings are forbidden by source guard; the live socket handshake is
   confirmed on the machine (§13).
3. Whether token generation was ever attempted — settled by asking the editor directly:
   `activation: NEVER RAN`, not a missing `crypto`; kept because the two candidate
   causes were indistinguishable from outside (§10.16).
4. Whether the self-arm fires on the machine — settled by 0.2.5's acceptance
   (2026-09-13 16:21): full editor restart, zero clicks, audit `connect` with
   `origin: "https://client"` and `JLCEDAPro/3.2.186`, then `pairing`, `hello ok=true`,
   steady heartbeat, status connected, screenshot round trip. Since 0.4.13 the shared
   controller answers `About…`; the old menu-click display caveat is archived.
5. What `Origin` / `User-Agent` the editor's socket sends — settled for the editor:
   `Origin: https://client` with a `JLCEDAPro/3.2.186` User-Agent (0.2.5 run, re-measured
   in 540). The deliberate browser-console sample is still the missing half, which is
   why `check_origin` returns true and 004d owns any general rule.

## 13. Manual verification checklist

Requirements: EasyEDA Pro with an extension host compatible with the connector manifest,
Node 22+, Python 3.10+ with `websockets`. Read the running build from `bridge status`
or `About…`; versions in `connector/package.json` are the build contract.

**A. Build the connector**

```bash
cd connector
npm install
npm run build       # dist/index.js + dist/esm/*.mjs (tests only)
npm run package     # -> connector/boardwise-connector-<version>.eext
npm test
npm run typecheck
```

`dist/index.js` is what the editor loads; `dist/esm/` is only for offline tests and is
not in the `.eext`. The archive is a well-formed ZIP holding `extension.json` and
`dist/index.js` (checked by `package.test.mjs`).

**B. Sideload and grant permission**

1. EasyEDA Pro → extension manager → install from the local `.eext` (or point at the
   `connector/` folder; manifest `extension.json`). If a future build rejects the ZIP,
   install from the folder — the archive carries nothing the folder does not.
2. **Grant the extension "external interaction" permission.** Every `eda.*` call throws
   until granted; this is the most common setup failure.

**C. Start the daemon**

```bash
boardwise bridge start
# boardwise bridge: listening on 127.0.0.1:61190
#   token file: C:\Users\<you>\.boardwise\token
#   audit log:  C:\Users\<you>\.boardwise\audit
#   pairing:    C:\Users\<you>\.boardwise\connector-token
```

Most commands auto-start a detached daemon if none is reachable (`BOARDWISE_NO_AUTO_DAEMON=1`
disables that).

**D. Authorise the pairing (once, 549)**

There is no typed CLI token in the editor. Read the 8-symbol pair code (`XXXX-XXXX`) in
the connector panel / `About…` and run:

```bash
boardwise bridge pair <CODE>
```

The grant lives in daemon memory for five minutes and authorises one pairing; the
connector answers `pairCodeUsed: true`, rotates its displayed code, and the daemon prints
the masked code + fingerprint, e.g. `boardwise bridge: paired new connector (fingerprint
3f9a1c7e); if this was not you, run: boardwise bridge revoke`. A connector that already
has the stored token reconnects without a code. `bridge revoke` deletes the record and
voids any active grant; `Re-pair on next connect` in the editor drops the connector's
token and code and requires a fresh `bridge pair`.

**E. Verify end to end**

```bash
boardwise bridge status
# boardwise bridge: daemon up on 127.0.0.1:61190
#   connector: connected            <- exit 0; "not connected" exits 1
#   windows: 1 connected  [project /test (uuid-…)]
#   projects seen: /test (inst-…)
#   paired connector: 3f9a1c7e      <- compare with the connector's About box

boardwise bridge screenshot shot.png --fit
boardwise bridge highlight <uuid> --color "#FF0000"
boardwise bridge highlight --clear
```

Open the PNG and confirm it shows the board you have open. Multi-window checks:

```bash
boardwise bridge call --action doc.list --project test2        # exit 0, test2's answer
boardwise bridge call --action doc.list --project <uuid>       # same window by uuid
boardwise bridge call --action doc.list --instance <windowKey> # same window by hub key
boardwise bridge call --action doc.list                        # WINDOW_UNSPECIFIED (lists windows)
boardwise bridge call --action doc.list --project no-such-one  # PROJECT_NOT_CONNECTED
boardwise bridge call --action doc.list --instance no-such-id  # INSTANCE_STALE
```

If the editor was just restarted and windows are online but anonymous (`[no project]`),
project routing cannot match yet: use `--instance <windowKey>`; the first answer
refreshes the context and `--project` works again. Switch projects inside a window and
repeat `--project` for the new project without reconnecting; writes remain restricted to
`test v4` unless `BOARDWISE_WRITE_PROJECTS` allows more.

**F. When it does not work**

| Symptom | What to check |
|---|---|
| `status` exit 2 (daemon not reachable) | Auto-start failed too; read `~/.boardwise/log/daemon-<date>.log`, check `--port` / `BOARDWISE_PORT` / `BOARDWISE_NO_AUTO_DAEMON=1`. |
| `status` exit 1 (connector not connected) | Extension enabled? External interaction granted? Check the editor log panel for `[boardwise]` lines. |
| No `[boardwise]` log lines at all | The bundle was never evaluated/enabled; grant the permission in B.2. |
| `handshaking` / `stopped` with `UNAUTHENTICATED` | Read `detail.reason` / `About…`: `no-grant` / `grant-expired` → run `bridge pair <code>` from the current panel; `code-mismatch` → retype; `code-missing` → update the connector; `connector-attached` → close the other window; `record-changed` → revoke and pair again; wrong stored token → `bridge revoke` then pair. |
| `PROJECT_NOT_CONNECTED` on a freshly reloaded window | Window is anonymous until its first answer; call it by `--instance <windowKey>` once. |
| `INSTANCE_STALE` | The id was for a closed/reloaded window; copy a live `windowKey` from `bridge status` or the error's window list. |
| `WRITE_PROJECT_FORBIDDEN` | Design writes are limited to `test v4` (unless allowed); the refusal names the project read now; or do the edit by hand. |
| `NO_CONNECTOR` | Editor closed, extension stopped, or no window is online; enable the extension / use menu Reconnect. |
| `PAGE_MISMATCH` | Focus the target page/document first (`doc.focus` or `doc.open`) and re-read `doc.list`. |
| `DOC_NOT_ACTIVE` | `sys.get_document_source` / `sys.set_document_source` only address the active document; `doc.open` it first. |
| `TIMEOUT` / `DISCONNECTED` | Modal dialog, busy editor, half-open socket (§10.1), or host never settled; a write may still have landed — read back before retrying, never blind-retry a placement. |
| `About…` fingerprint differs from `bridge status` | Another connector paired first or a stale pairing: `revoke`, then pair again; check the audit `pairing` line. |
| Log repeats `eda.sys_WebSocket is unavailable` | The extension host did not expose the socket facade; check the facade wiring (§3.2, §10.7). |
| Repeated `UNAUTHENTICATED` with nothing changed | A stale long-running daemon may still enforce old code/records; restart it with `bridge start` after stopping the old process. |
| Empty reads | Check the focused document with `document.current`; `active: null` + host uuid `"0"` means no document is focused — click the tab and retry. |
