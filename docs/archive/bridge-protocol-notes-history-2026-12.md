# bridge 协议手册历史归档（2026-12 整理前旧版长文）

## 归档元数据

- **来源文件与具体小节/原行段**：`docs/bridge.md`（2026-12-22 整理前 2,346 行，基线 `9e93f8910cf2618dae4ccdc9668711616c955643`，SHA-256 `626D3FA89C7F316A1FA33D28F8E735748E05185D2A9258F84055E42530C1B777`）的以下原文段：卷首状态沿革（原第 1–16 行）、原 §3.2 历史叙述（146–207）、原 §3.3 握手字段沿革（229–335）、原 §3.4 配对原节（338–522）、原 §3.5 路由实测背景（566–606）、原 §4 目录说明与实测注记（607–672、744–883）、原 §7.1 看门狗实测流水（1028–1135）、原 §8 连接器自更新历史（1233–1459）、原 §9 旧安全态势（1495–1551）、原 §10 逐项历史读数与沿革（1552–1949）、原 §12 历史验证台账（1962–2088）、原 §13 旧版人工验收清单（2089–2339）。原文中的标题层级为纳入归档已降一级，Markdown 相对链接已按归档目录深度换算；原第 572B 无编号日期补丁段的现行回读规则已并入 `docs/bridge.md` §4，不在本归档重复。
- **目标路径**：`docs/archive/bridge-protocol-notes-history-2026-12.md`（git 跟踪的归档文件）。
- **日期**：2026-12-22。
- **归档原因与敏感信息审查结论**：`docs/bridge.md` 从 2,346 行压缩为现行协议手册，移出长期累积的事故复盘、验证流水、旧版配对/Origin 说明和已过时的人工验收步骤。所移内容**全部来自仓库此前已跟踪的公开文档原文**，未引入外部材料、密钥、真实 token、私钥、个人隐私或真实工程容器文件；文中的指纹、`<uuid>`、`C:\Users\<you>`、示例 code 等均为原有脱敏/占位样例。审查结论：无新增敏感信息，随仓库卫生与保密闸检查。**归档 ≠ 回收**。
- **阅读纪律**：以下全部是**历史快照非当前协议**。其中出现的“working tree”“首次自动配对”“Origin 写入门”“旧版自更新流程”等说法只代表写作当时，已被 549 / 023 / 528A 等后续批次取代或修正；现行协议以
  [`docs/bridge.md`](../bridge.md) 为准。

---

## 一、卷首状态沿革（原第 1–16 行）

> 原文件标题行（原第 1 行）在现行手册中保留为 `# boardwise bridge — protocol & operations`；此处为原卷首 2026-09 状态沿革段落。

### 原第 3–15 行原文

Status: v0, 2026-09-12, revised 2026-09-13. Scope: task 004 (read-mostly bridge), 004b
(message-driven handshake + log-panel diagnostics), the on-machine fix that followed
(`eda.sys_WebSocket` resolved from the extension's own scope, not `globalThis`), 004c
(connector 0.2.0 — automatic TOFU pairing, no typed secret, Origin evidence gathering), and
0.2.1/0.2.2 (the token's source is now detected, disclosed and fallen back on — **and a wrong
first diagnosis of why it was missing, withdrawn; see §10.14**), 0.2.3 (one atomic storage key;
a self-arm for an editor that never calls `activate()`), and 0.2.4 (**the 0.2.3 machine run
disproved the half-write theory and exposed the real About… bug — one box, two store views;
probes now observable; the menu click is the guaranteed arm** — §10.19, §10.20, §10.21), and
0.2.5 (004d revision: **the connect starts at module evaluation — the one window measured to
survive — timer probes deleted, the menu click demoted to a safety net**; §10.20).
Implementation: `src/boardwise/bridge/` (Python daemon + client), `connector/` (TypeScript
extension), `boardwise bridge` CLI.

## 二、原 §3.2 历史叙述（原第 146–207 行）

> 包括 004b 交付、`globalThis.eda` 实测、回调不可靠的历史论证；现行正文只保留当前机制。

### 原第 146–207 行原文

The connector answers it with `hello`. Two *different* failures hid behind the one symptom ("the
editor never opens a TCP connection"). They are worth keeping apart, because their fixes are
unrelated — and because for a while the wrong one was believed to be the cause. **(a) is why the
socket never existed; (b) is a deadlock that (a) prevented us from ever reaching.**

**(a) The measured cause: `globalThis.eda` is `undefined` in the extension host.** The transport
built its socket handle as `this.options.socket ?? globalThis.eda?.sys_WebSocket`. Nothing passed
`options.socket`, so everything rested on that fallback — and the editor binds `eda` as a *context
global*, not a property of `globalThis`. Measured on the machine 2026-09-13 (probes in
`tools/probe1-surface.js`, `tools/probe2-register.js`): bare `eda` resolves, `globalThis.eda` is
`undefined`, and `globalThis.eda === eda` is **false**. So `socket` was `undefined`, `connect()`
took the `eda.sys_WebSocket is unavailable` branch, and `register` was *never called* — hence not
one TCP connection, ever. The same probes proved `register` does open a real socket when it is
reached from a scope where bare `eda` resolves. Fixed in 0.1.2 by passing the facade explicitly
and deleting the fallback: `eda.sys_WebSocket` is now the only source.

*(Generalisation, because this class of bug is cheap to reintroduce: a `??` fallback to a global
that happens to be unreachable is invisible. It does not throw, it does not warn — it just makes
the feature a no-op.)*

**(b) The connect callback is also unreliable — a real trap, but not the deadlock.** `hello` used
to be sent only from the editor's connect callback (the 4th argument of
`eda.sys_WebSocket.register`). It is not dependable, so the handshake must not hang off it. The
reference connector (`easyeda-agent`, which works in the same editor) passes an empty function
for that callback and tells liveness from **inbound frames**. Extracted from
`easyeda-agent-connector.eext` (`dist/index.js`), its registration is literally:

```js
eda.sys_WebSocket.register(
  wsId,
  `ws://127.0.0.1:${port}/eda`,
  async (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "handshake") { handshakeVerified = true; sendRegister(); ... }
    ...
  },
  () => { }        // <- the connect callback: deliberately empty
);
```

The handshake is driven entirely from the message handler; the callback is a no-op. Ours works
the same way, expressed in our envelope. This is what the banner is for: it makes the socket
speaking *first* a fact we can key on, rather than a callback we hope for.

**What task 004b actually delivered.** It did **not** fix the zero-TCP failure — 004b shipped
0.1.1 with (b) fixed and (a) still present, and the next hardware attempt still produced no
connection. What it delivered is the *visibility* that made (a) findable: diagnostics moved to
`eda.sys_Log` (§6), where the reason for each reconnect is readable inside the editor instead of
going to a `console.log` nobody can open. The hourly gap between "004b done" and "root cause
found" is the cost of a silent failure, and this section exists so that cost is not paid twice.

Consequences worth stating plainly:

- **Any inbound frame triggers `hello`**, not just the banner. Traffic is proof the socket is up
  end to end; a callback is an opinion. The trigger is idempotent, so the callback firing *and*
  the banner arriving still produce exactly one `hello` (a second one is a `PROTOCOL_VIOLATION`).
- **The heartbeat starts after `hello` goes out**, never on the callback.
- The callback is kept, demoted to advisory: a free early trigger when it works.

The banner carries no secret and no `id`. It arrives before authentication, so it may only state
what is already public about the daemon, and there is nothing for it to correlate with.

## 三、原 §3.3 握手字段沿革（原第 229–335 行）

> 包括 `version` / `connectorVersion` / `instanceId` 的引入背景、旧拒绝机制与历史实测。

### 原第 229–335 行原文

`version` is the **daemon's own** build (`boardwise.__version__`), the same value
`ping` carries under the same name, and it was added in **187c** for the one
caller that never takes a second round trip. A daemon is a long-running process
whose action catalogue is a **load-time constant** (§4, §10.29): a CLI upgraded
underneath a running daemon talks to the previous table, so a new action answers
`UNKNOWN_ACTION` and a fixed one keeps its old meaning. `boardwise doctor` has
diagnosed this since 069c, but only when it is run; carrying the version on the
handshake every command already makes lets `bridge/client.py` say so once, on
stderr, on any of them. Like `connectorVersion`, it is **optional on the
receiving side**: a daemon that predates the field answers without it, and that
absence is itself the finding (reported as "版本未知" rather than as a
comparison against a number nobody read). Nothing is refused on it.

`connectorVersion` is the connector's **own** build (`__BOARDWISE_VERSION__`,
baked in by `build.mjs`), not the editor's — the `client` field already names
the editor. Added in 004f so that every connection leaves "which build was
running?" in the audit log: twice a sideload that did not take looked
successful while the editor kept executing the previous bundle, and the only
symptom was a stack pointing at a line that had already been fixed. It is
**optional**: a connector that does not send it is accepted and recorded as
`connector=<version unknown>`.

`instanceId` names the **extension instance** (018 §A), not the build: it is
generated once when the bundle is evaluated (`connector/src/index.ts`) and is
stable across reconnects, so the daemon can tell "the same editor came back"
from "a second editor window appeared". Since **023** it is also the daemon's
**hub key**: every authenticated connector is registered rather than refused
(§3.5), and this id is how a call is routed to one of them. Two windows sharing
one id — the 3.2.175 double activation — are both kept, the second under a
suffixed key (`inst-…~2`), because a dropped connection is a window the user has
and the AI cannot see. The ack's `windowsOnline` says how many windows the
daemon holds after this one joined, and `windowKey` says what this connection is
called (`null` for a CLI connection). Also **optional**: without an
`instanceId` the daemon falls back to its connection-level uuid, which still
distinguishes live connections but not reconnects of the same one.

`minConnectorVersion` is the **ack's** half of that negotiation (018 §B3): the
oldest connector build the daemon will vouch for. The connector compares it
with its own `VERSION` on every accepted handshake and, when it is older, says
so in the editor's log panel **and** as a toast — never silently, because the
failure it prevents is a version skew that looks like a mysteriously broken
action. Three cases are deliberately *not* warnings:

- the field is **absent** — the daemon has not stated a minimum, so nothing is
  claimed in either direction (and a reading from an earlier daemon is
  discarded, so it cannot outlive the connection that produced it);
- the two values cannot be compared (a build whose `VERSION` is `unknown`),
  which is logged as an unanswerable comparison rather than reported as a
  verdict;
- the connector is **newer**, which is logged as satisfied.

**Status of the field.** The daemon side landed with 018 §A: the ack carries
`minConnectorVersion`, and its value is the daemon's own `MIN_CONNECTOR_VERSION`
constant, equal to the shipped connector version today — so nothing is refused
*now*, and the field exists for the day a protocol change makes an old bundle
dangerous. It is **announced, not enforced**: the daemon still answers an older
connector, which is why the connector's job here is to *say so* rather than to
stop working. (The refusal path for a version would have to run before the
token check, and a version comparison is not a reason to hang up on a connector
that still works.)

**Series and patch compatibility (546, 2026-11-06).** Daemon and connector need only the same
`major.minor` series; patch numbers are independent. A connector with no changes does not bump just
because the daemon ships a patch, while a series bump (0.6.x → 0.7.0) bumps both sides. `doctor`
and the review report call different patch versions in one series `compatible`, not `match` and
never `mismatch` merely for that difference. Compatibility is not an action-set promise: a new
action added inside the series still requires capability detection, and an older patch answers
`UNKNOWN_ACTION` for an action it does not have. In particular, 0.6.0's connector works with the
0.6.1 daemon for the established actions, while `sch.list_attributes` / `sch.move_attribute`
(and therefore `attributeMoves`) require the connector that provides them.

The daemon checks, **in this order**, and closes the socket on the first failure. The order is
load-bearing, not incidental — see §3.4 for why the version check precedes the secret:

| Check | Failure code |
|---|---|
| A frame arrived within `HELLO_TIMEOUT` (**5 s**) | `UNAUTHENTICATED` ("no hello within 5s") |
| `action == "hello"` | `PROTOCOL_VIOLATION` |
| `params` is an object | `BAD_REQUEST` |
| `role` is `connector` or `cli` | `BAD_REQUEST` |
| `token` is a non-empty string | `UNAUTHENTICATED` |
| `protocol` major version matches the daemon's | `VERSION_MISMATCH` |
| the secret matches, per role (`secrets.compare_digest`) | `UNAUTHENTICATED` |

Five seconds rather than ten, because the daemon speaks first: silence is now unambiguous — the
client was addressed and did not answer, so the fault is on its side. The reference daemon
allows 1.5 s; we are more generous only because a freshly started editor can be busy loading a
board.

Failures are answered with an error frame **before** the close, so the client can log a reason
instead of seeing a bare disconnect.

Two more rules:

- `hello` sent later in the session is a `PROTOCOL_VIOLATION` — it is a handshake, not a verb.
- **Every** connector that authenticates is **registered** in the daemon's window hub (023, §3.5).
  Until 2026-09-22 a second one was refused with `CONNECTOR_ALREADY_ACTIVE` — the fix for two windows
  taking turns in a single slot, where each write landed in whichever project the winning window had
  focused. Refusing was the wrong fix for the machine this runs on: a hardware engineer opens three
  or four windows as a matter of course. Contention is now answered by **routing** instead of by
  exclusion — the caller names the project it means, and a request that names none while several
  windows are online is refused (`WINDOW_UNSPECIFIED`) rather than sent to a plausible one. See §3.5
  for the routing rules and §5 for the codes.

The refusal code and the `connector_rejected` audit record it produced are **retired**: nothing
sends either any more, and both are kept only because connector builds in the field read the code.

## 四、原 §3.4 配对原节（原第 338–522 行）

> 包括 549 的 working-tree 状态块、首次配对旧叙事、红队反转与历史论证；现行正文已改写为当前协议。

### 原第 338–522 行原文

> **Status (549, working tree).** Implemented on both sides, covered by tests on both sides, **not
> yet run on a real editor**: EDA 4.1.71 is not installable here, so the route is proven only by
> loopback WebSocket simulation with a simulated `Origin: https://pro.lceda.cn`
> (`.tmp_workspace_cleanup/pairing-origin-simulation/`, and 549's own tests). A friend's real
> 4.1.71 candidate reported `connected`, which is why the route is considered viable — that is a
> friend's build, not this one, and it is not an acceptance run. A new daemon and connector must be
> deployed **together** for a first pairing (§3.4, "Upgrades"); `connected` also does not mean
> `doctor`/`checkup` passed — an empty model is still `incomplete`.

The CLI proves who it is with a secret it read off disk. A connector cannot: an editor extension
has no way to learn the OS home directory, so in v0 the user had to copy 64 hex characters out of
`~/.boardwise/token` and paste them into a dialog. Since 0.2.0 the connector **invents its own
secret** (32 random bytes, hex) and the daemon stores it in `~/.boardwise/connector-token` — but
since 549 only **after the user authorises that one pairing**. Arriving first no longer gets the
record, whatever `Origin` the arrival reports:

```json
← {"id": "hello", "action": "hello",
   "params": {"token": "…64 hex, generated by the extension…", "role": "connector",
              "protocol": "1.0", "client": "boardwise-connector/0.6.2",
              "pairCode": "7K3M-9QXZ"}}
→ {"id": "hello", "ok": true,
   "data": {"role": "connector", "protocol": "1.0", "serverTime": …,
            "paired": true, "fingerprint": "53cd3b41", "pairCodeUsed": true}}
```

`pairCode` is optional on the wire and **required in fact** for any handshake that is going to write
the record; `pairCodeUsed` in the answer says whether *this* handshake is the one that wrote it.

**The pair code.** Eight symbols of Crockford base32 (the digits and upper-case letters without `I`,
`L`, `O`, `U` — the ones a person reads back wrong), displayed `XXXX-XXXX` in the connector's panel
and `About…`, and minted by **Web Crypto only**: a host with no usable CSPRNG mints nothing and says
so, instead of falling back to `Math.random` the way the token may (§9), because this value is what
authorises writing the pairing record. The daemon normalises case, spaces, hyphens and underscores
away and then requires **exactly eight symbols of that alphabet**; anything else is `BAD_REQUEST`
and leaves any existing grant untouched, so a typo costs a retype rather than replacing a good
authorisation with one nothing can match. The code is **public** — it is on screen, and reading it
out is the whole flow. The **token never is**, anywhere: not in `About…`, not in the log panel, not
on the daemon console, not in the audit log. The code has its own config key (`pairCode`), so an
ordinary reconnect reuses the same one and only an explicit re-pair mints a new one.

**The grant.** `boardwise bridge pair <CODE>` (CLI token → daemon action `pair.authorize`, **CLI
role only**) mints **one** grant in the daemon's memory: the normalised code, a **monotonic
five-minute** deadline, the fingerprint of the pairing record *as it is at that moment*, and a
wrong-code counter. Nothing is written to disk, so a daemon restart drops it and no file can stand
as a standing authorisation. It is **single-slot** — a later authorisation replaces it, and both are
audited — and it is a daemon-owned action, never a connector one, with `risk: write` (it changes
*authority*) and `design_write: false` (no project byte, page or focus). The receipt names the code
**masked** (first two and last two symbols), the deadline, the pairing fingerprint it was issued
against and whether it replaced an earlier one.

**What the daemon does with a `hello`** (first match wins):

| State | What the daemon does |
|---|---|
| a pairing record exists and the presented token matches | **accepts** — whatever the `Origin`, whatever the grant state, whether or not another window is attached. `pairCodeUsed: false`, and the connector keeps its current code |
| otherwise: no grant active in this daemon process | `UNAUTHENTICATED`, `detail: {pairCodeRequired: true, reason: "no-grant"}` — no record written |
| grant **expired** (five minutes, monotonic clock) | `UNAUTHENTICATED`, `reason: "grant-expired"`; the dead grant is dropped |
| the connector sent **no** `pairCode` | `UNAUTHENTICATED`, `reason: "code-missing"` — a connector older than this feature is told to update, never silently trusted |
| the code does not match the authorised one | `UNAUTHENTICATED`, `reason: "code-mismatch"` — counted **for the audit only**; the grant stays usable |
| the pairing record changed since the authorisation (`bridge revoke`, or another pairing in between) | `UNAUTHENTICATED`, `reason: "record-changed"`; the grant is dropped |
| a connector is **already attached** | `UNAUTHENTICATED`, `reason: "connector-attached"` — a live window is never displaced, and the grant is **not** spent |
| the code matches and nobody is attached | **pairs**: writes the record, audits `pairing` / `re-pairing` with `authorizedBy: "pair.authorize"` and the masked code, prints the announcement, answers `pairCodeUsed: true`, and **then** spends the grant |

Every refusal is `UNAUTHENTICATED` with exactly those two `detail` keys — `pairCodeRequired` (this is
a pairing problem, not a bad token) and `reason` (which one) — and **nothing else**. A refused socket
has authenticated nothing, so the record's fingerprints before and after an authorisation, and how
far along someone else's guessing is, are not its business; both live in the audit, which is
server-side. `_close` enforces the same allowlist on the way out, so no future caller can widen it by
accident. The `message` always names the command that fixes it (`boardwise bridge pair <CODE>`), and
a pairing audit line records who authorised it — "who let this connector in?" is answerable from one
record instead of two lines minutes apart.

**A wrong code does not destroy the grant, and that is a reversal.** The first draft voided the grant
after ten failures; the red team took it out (549, 2026-11-10) because a failure counter cannot be
pinned to a peer (a port is free, and a page can open one), so *any* local socket could spend ten
wrong codes and cancel the user's own authorisation — a denial of service dressed as defence.
Refusing to pair is already everything a wrong code achieves. What bounds guessing is the grant's own
shape: eight symbols over a 32-symbol alphabet, one code, one five-minute window, one pairing. The
count is still recorded — on the grant, in the audit line of a refusal — but never on the wire.

**`Origin` no longer authorises anything.** Until 549 it was the only thing between a page in the
user's browser and the pairing record, which is why the gate had to exempt the editor's own measured
`https://client` (#57) — and that exemption is exactly what refused a real editor: EasyEDA Pro
4.1.71 reports `https://pro.lceda.cn`, so a first pairing on that build could never be written. An
`Origin` is a header the client chooses whether to send, so the gate could only ever have named the
*browser* case while breaking editor builds nobody had measured. The grant replaces it: it can only
be minted over the CLI token, which no page holds, and it is what a pairing write requires
regardless of who opened the socket — with `Origin`, without one, from `https://client`, from
`pro.lceda.cn`. `Origin` is still **recorded** (the `connect` audit line) and still read by `doctor`,
but it is diagnostic evidence, and `check_origin` allows every socket through as 004d decided. A
caller that already presents the stored token is accepted whatever its Origin says — a page cannot
learn the secret, and that is the boundary (§9).

**Sideloading a connector build still resets the editor's extension storage**, so the new build
generates a fresh token and is refused by the pairing it wrote itself on the previous run. Since 549
that is no longer self-healing, and deliberately so: an unattached newcomer used to be accepted (and
announced as a replacement) on the theory that it displaced nobody — which also let any local
process take over the pairing between `bridge start` and the editor attaching. Now the newcomer
needs its own authorisation: read the code the fresh build shows, run `boardwise bridge pair <CODE>`,
and it pairs and answers `pairCodeUsed: true`. While a connector **is** attached the refusal stands
as before (`connector-attached`): letting an unknown token take over from a live peer is exactly what
pairing exists to prevent.

**Consumption order, and atomic writes.** The grant is spent **after** the record is on disk: a write
that fails leaves the authorisation valid for the rest of its window, so the user retries instead of
walking back to the CLI for a code that was never wrong. The record itself is written through a
temporary file **in the same directory** (`tempfile.mkstemp` + `os.replace`, 0600 applied before the
rename), because `Path.write_text` truncates first and a failure halfway through would leave a short
record — the paired connector's credential silently gone, which is precisely the decision 549 exists
to keep in the user's hands. Nothing in the check-then-write path awaits and the daemon runs one event
loop, so no second connector can slip between the grant check and the write; no cross-process lock is
involved, and none is needed.

**Code rotation.** `pairCodeUsed: true` means one code has been spent, so the connector mints its
**next** public code at that moment and stores it under the same `pairCode` key — leaving the spent
code on screen would leave a working authorisation lying around. An ordinary reconnect (`false`, the
early return where a working pairing simply presents its token) rotates nothing, because nothing was
spent: the code shown and the code the user may still authorise stay the same.

Residual case, stated rather than hidden: **two connector instances alive at
once** (a sideload followed by *Reconnect* without a full editor restart leaves
the old bundle's socket up). Both are windows in the hub now (023, §3.5), so
both appear in `bridge status` — and if the new build wants to re-pair, it needs
either a real restart or the `Re-pair on next connect` menu item, because the
daemon will not pull the pairing out from under a live socket, and a re-pair
also mints a new code that needs its own `bridge pair`. If the two claim
one instance id, routing reports the ambiguity instead of picking one.

The console line is the whole safety mechanism, so it is fixed text:

```
boardwise bridge: paired new connector (fingerprint 53cd3b41); if this was not you, run: boardwise bridge revoke
```

`boardwise bridge revoke` deletes the file and audits `revoke`. It is a reset, not a blocklist — the
command cannot tell "the connector I distrust" from "the connector I just reinstalled" — but since
549 it is no longer enough to get the editor back: the deleted record also **voids** any grant issued
against it (the grant carries the fingerprint it was minted for, so the next `hello` answers
`record-changed`), and the connector that follows needs its own `bridge pair`. Both lines of the
command say so, because a user who reads "the next connector will be trusted" and waits for the
editor to reconnect would otherwise sit in front of a handshake that keeps being refused.

Four properties that are easy to get wrong, and are not:

- **The connector token is a different file, and a different secret, from the CLI token.** Pairing
  a connector cannot weaken or leak the CLI credential, and a connector token never authenticates
  a `role: "cli"` caller (asserted in the suite). The same holds for the grant: `pair.authorize` is
  refused for a connector-role caller (`role-not-allowed`) with `BAD_REQUEST`, and it is not a
  connector action at all.
- **An empty token never pairs.** Pairing is not a way in for a client with no random source of
  its own: the check happens before either branch, so `""` and `null` are refused and nothing is
  written. Since 549 a hostile local process needs more than an invented secret — it needs the code
  the user read off their own editor screen, inside five minutes, while their own window is detached.
- **The version check precedes pairing.** Committing a pairing record for a connector we cannot
  talk to would lock out the working one that connects next, and the resulting
  `UNAUTHENTICATED` would name the wrong problem. A mismatched connector is refused and forgotten.
- **The token's provenance is recorded, never assumed.** 0.2.0 generated the secret and swallowed
  every failure, so when a real editor ended up with no token at all there was nothing to read
  (§10.14). 0.2.1/0.2.2 report the source (`webcrypto` / `math` / `none`) in the log panel, in
  `About…`, and beside the token in storage — so a weak token cannot hide behind a reload, and a
  missing one cannot hide behind silence. §9 says what the weaker source does and does not cost.
  The pair code has **no** weak path: no CSPRNG means no code, and the panel says that a first
  pairing cannot be completed from that window (an existing token still reconnects).

**Upgrades.** The grant is a 549 feature on both sides, so a new daemon and a new connector are
deployed **together**: an older connector sends no `pairCode`, gets `reason: "code-missing"` and
cannot complete a *first* pairing (its existing pairing reconnects normally, because that path never
looks at a grant). A new connector against an older daemon is not a supported combination for a
first pairing either — the older daemon has no `pair.authorize` (`UNKNOWN_ACTION`) and no grant to
match. Nothing in 0.6.x mixes the two: the connector's `hello` field is optional on the wire, and
`MIN_CONNECTOR_VERSION` is unchanged, but "compatible for established actions" (§3.4 caveat, 546) is
not a claim that the new authorisation works across the boundary.

**Threat model.** The daemon is loopback-only, so what pairing resists is another *local process*
or a *web page* getting there first — not a process that can already read the user's home
directory, which has won regardless of anything this file says. Under that model an explicit,
five-minute, single-use authorisation that only the CLI token can mint is the right strength: it
removes the typed secret without pretending to a guarantee the daemon cannot provide, and it costs
one command the user can see the effect of. The exposure is one authorised window, visible on the
console and in the audit log, and undoable with `bridge revoke`.

One rule changed with the hub (023): "a connector is attached" — the condition that refuses a
stranger's re-pairing — means *any* live connector, not a single privileged one, and since 549 it is
checked **after** the grant and does not spend it.

## 五、原 §3.5 路由实测背景（原第 566–606 行）

> 包括实例提示的实测来源、串行写与退役说明的长版本。

### 原第 566–606 行原文

**Why the second spelling exists.** An instance id is the *window's own* name for itself and it
arrives in the `hello` params, so it is known from the first frame — while every project name is a
read the connector has to perform, and the editor can be up before its API is. Measured 2026-09-22
(023 follow-up): the editor restarts, three windows greet the daemon, and every context read comes
back null — each window is a row `(no project) (inst-…)` and **no** `--project` value matches
anything, including the window in front of the user. `--instance` is what still reaches a window
then; `bridge status` prints the key to use, and the two refusal messages above say so too. Keys
are matched, not guessed: when two live sockets claim one instance id the second is registered
under `inst-…~2`, and each of the two spellings reaches its own connection.

The answering window's live context comes back on the response frame — and on an error frame — as the
same top-level `context`, so a caller can see *which* window answered without a second call. The hint
itself never reaches `params`: it instructs the daemon about which window, it is not something the
connector is asked to do.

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

**What is retired.** 018's `CONNECTOR_ALREADY_ACTIVE` refusal, its `connector_rejected` audit record
and its Chinese console warning. The code stays in §5 — connector builds read it — but nothing sends
it. The console line was only ever necessary because the other windows were invisible everywhere
else.

**What is deferred.** Re-routing a retired window, deduplicating a double-activated window (it is
reported as `PROJECT_AMBIGUOUS` instead), and connector-pushed context changes — a response already
refreshes the context, which is enough until something wants live updates with no call in between.

## 六、原 §4 目录说明与实测注记（原第 607–672、744–883 行）

> 目录语义与动作表之间的长说明、动作表之后的历史实测注记（export.fab / review.mark / ping / lib.recommend / 006 行 / sys.probe）。动作表本体（673–742）与现行操作注意事项仍保留在 `docs/bridge.md` §4。

### 原第 607–672 行原文

### 4. Action catalogue

The catalogue is closed: an action not listed here is rejected with `UNKNOWN_ACTION` rather than
forwarded into the editor as an open-ended string. `owner` decides who executes it. `risk` decides
what may run unattended: `read` cannot change project content, `write` changes existing content,
and **`create`** brings a whole document into the project or takes one away — the daemon refuses
a `create` action unless `params.confirm is True` (`CONFIRMATION_REQUIRED`), consuming the flag so
it never reaches the connector. **`dangerous`** outranks every document write and is refused at the
*same* choke point, with the same token. Two actions are in that tier: `sys.self_update` (replaces
running code and reloads the editor page) and `sys.set_document_source` (replaces a whole
document's text in one call, so it is beyond every `write`-tier action and is meant for scratch
pages only — R1-3).
`doc.delete_page` (012) is the one action that **removes** a document, so it sits in the `create`
tier as the other half of the same lifecycle: **the default answer is no**. A drawing that came
out wrong is cleaned up by deleting the primitives it put there (`sch.delete_primitives` — what
`draw discard` does), never by deleting the page; a **spare page** is a reason to *ask the user*,
never a decision an agent makes for itself (2026-11-19, xianyuyijinban). What the daemon enforces
is the confirmation (`params.confirm is True`, else `CONFIRMATION_REQUIRED` with nothing
forwarded); the page-uuid check (a uuid the project does not list is `NOT_FOUND`) and the host's
own refusal to delete a schematic's last page still stand beside it. Since 566-D-3 the host's
`true` is **not** the answer: the page table is read before and after the call, and `confirmed`
says the table is exactly what it was minus that one page (`readBack: {pagePresent: false,
remaining}`) — a `true` that deleted nothing, deleted another page, or came with an unreadable
table is a `CONNECTOR_ERROR` with `confirmed: false` and the named difference.

**537A3 — a design write also names a project.** Every entry carries `design_write`: whether the
call changes the **project's own bytes**. It defaults to `True`, so a new non-read action is gated
unless it is deliberately classified otherwise, and only three kinds are: navigation (`doc.open`,
`doc.focus` — they decide which page the next call lands on but write nothing), `sys.self_update`
(replaces the connector, not the design), and `pair.authorize` (549 — it changes *authority*, not a
project: its `risk` stays `write` precisely because a `--read-only` caller must not be able to mint
the grant, but no project byte, page or focus moves). The daemon allows design writes only
into `test` / `test2` by default; any other project — or a window whose project it cannot read at
all — is refused with `WRITE_PROJECT_FORBIDDEN`, **after routing and before the frame is
forwarded**. Reads, navigation, self-update and `pair.authorize` are untouched, and their `risk`
values are unchanged
(so `bridge call --read-only` still refuses `doc.focus`/`doc.open`, and `pair.authorize` too).
`BOARDWISE_WRITE_PROJECTS`
(§8) names other projects; `*` is the legacy full-allow switch. Pinned by
`tests/test_537a_daemon_write_policy.py`.

**577 — the project the gate judges is read now, not remembered.** 537A3 read
`window.projectName`, which is the `hello` snapshot plus whatever the *last* connector response
said; a user who switched a window from `test` to a real project and made no bridge call in between
left the gate believing `test`, and the first design write went through (566-D-1). So a design write
now does one extra, read-only step: **inside the target window's write lock, immediately before the
write**, the daemon sends `sys.identity`, requires the editor's two identity layers to agree
(`consistent: true`, with `focusedProject` allowed alone when there is no active document — an empty
project must still be able to create its first page), and only then runs the project check on that
answer. Taking the lock first is the other half: a call parked behind another write used to be
judged by a snapshot taken even earlier. The successful answer becomes the window's new
`projectName`/`projectUuid`, so routing, the audit line and the relayed context all move with it.
An old connector (`UNKNOWN_ACTION`), an answer that names the project **neither** by name nor by
uuid, or an undecidable `consistent` is refused — an unreadable identity is not a licence — while
`TIMEOUT` / `DISCONNECTED` keep their own codes. One half is enough: the gate matches a name or a
uuid, exactly as 537A3 always did. Because the probe **is** a frame, the refusal says
`No design write was forwarded…`, never "nothing was forwarded". Reads, navigation,
`sys.self_update` and `*` send no probe and keep their old frame sequence. Pinned by
`tests/test_577_fresh_write_gate.py`.

Two tests keep this table honest: `connector/tests/contract-drift.test.mjs` asserts that
`ACTIONS`, the connector's handler registry and **this table** all list the same names
(both difference directions reported), and `tests/test_action_catalogue.py` checks the catalogue
against itself (unique names, the naming domain, valid `owner`/`risk`, every `create` action
declaring `confirm`).

### 原第 744–883 行原文

**`export.fab` does not write to `outDir`, by measurement rather than by choice.** The type package
declares `SYS_FileSystem.saveFile(fileData, fileName?)` — no destination argument; it goes through the
browser download / Electron save dialog, so it cannot honour a path. The action therefore returns the
three files as base64 (the same reliable path `export.render` uses) plus a `manifest{}`, and
`boardwise bridge export-fab --out DIR` is the caller that creates the directory and writes the four
files. `outDir` is still a required parameter: it is recorded in `manifest.json`, so a bundle on disk
says where it was meant to go. **Measured on 3.2.186 (2026-09-21)**: the Gerber export really is a zip
(16 entries, `testzip()` clean, magic sniffed rather than the extension trusted), all 15 BOM column
names come back verbatim in the header, and the **BOM's `filterOptions` are *exclusion* rules** — the
type package's `includeValue` is the value that leaves a row **out**, so its own example
(`'Add into BOM': 'yes'`) exports a header-only BOM for a 122-part board. The preset sends
`'Add into BOM': 'no'` (the host's own default rule) and the parts are there; the `bom` override exists
so this argument can be re-measured or replaced without a rebuild. The three names are not chosen the
same way either: gerber and P&P come back under the name they were handed, the BOM's is the host's own
`fileName + '.' + fileType` — which is why the preset carries the suffix for the first two and not for
the third.

**`review.mark` draws what the marker API can draw, and returns the rest.** The task asks for
marks carrying "rule id + severity + one sentence"; `generateIndicatorMarkers(markers, color,
lineWidth, zoom)` takes an array of *shapes* only — point, circle, line, arc, rectangle — and has
no place to put a string. So each mark becomes a rectangle around its component's coordinates and
the three text fields come back in `marked`, where `marked[k-1]` is marker `k` **in the order
drawn**. `boardwise review-mark` prints exactly that table, which is what makes the numbers on the
canvas mean something; per-severity colours are *not* implemented, because the colour belongs to
the call rather than to a marker, so they would cost one call per severity — a decision the oracle
has not made. Ref resolution reads the page through the same dump `sch.geometry` uses
(`getState_Designator` / `getState_X` / `getState_Y`), which keeps it one page read per pass
instead of one `locate` per ref. **The fallback is part of the contract, not an error path**: with
`markers: false`, with no `generateIndicatorMarkers` on the host, or with a canvas that answers
`false` (unsupported canvas / unknown tab), the response becomes `mode: 'list'` with the reason and
the coordinates — the jump list the task asks for. Structural things stay thrown: a `pageUuid` that
is not the focused page (`PAGE_MISMATCH`), a focused document that is not a schematic page, a page
whose components cannot be read at all, `focus` outside `marks`, and a `clear` on a host without
`removeIndicatorMarkers`. **`clear` deliberately has no page guard**: it removes the overlays on
whatever canvas is in front, which is what "clear the markers" means (measured 2026-09-21: it cleared a
canvas belonging to a project other than the one the caller had in mind). With **no** active document
the answer is `cleared: true` and the note "no active canvas — nothing to remove": the host answers
`false` for that call, but there was no canvas to act on, and calling it a refusal sends the caller
hunting an open document that does not exist. **The drawing path has run on a machine** — the host
accepts the rectangles (`accepted` 9/9 on the 毕设板 page) — while the *visibility* of the markers on
screen is only partly confirmed (one A/B sample showed box-shaped geometry, another showed none, with
the view moving under a human hand throughout); see `outputs/013_p2_findings.txt` §八.

**`ping` carries the daemon's own version.** `boardwise doctor` compares it with the version of the
install the CLI is running from, because "a daemon that is one checkout behind" is a failure mode
this project has already paid for twice: the action catalogue is a load-time constant, so a daemon
left running across a checkout answers every new action with `UNKNOWN_ACTION` while looking
perfectly healthy. The field is additive — a client that does not read it is unaffected — and a
daemon old enough not to send it is reported as *unknown* rather than silently equal (that is a
`FAIL` line in doctor, with "restart the daemon" as the fix).

**`lib.recommend`'s ref path is focus-guarded.** A designator is resolved in the *focused* page's
component list (`sch_PrimitiveComponent.getAll()`), and there is no cross-page lookup to use instead —
so a `pageUuid` that is not the focused page is refused with `PAGE_MISMATCH` rather than answered from
the wrong board. The rungs a hit made unnecessary are reported as `called: false` with the reason, so
"this rung found nothing" and "this rung never ran" never look alike. `searchByProperties` is
documented **ADD since EDA v4**: on a host without it the exact rung reports itself unavailable and
the keyword rung still answers — a degradation that is visible, not silent. Measured 2026-09-21 (013),
the declaration being *present* is not enough **by itself**, and it is also not the whole story: on
3.2.186 the method is callable and it **does** match — but only on the keys that host indexes, which
is why the exact rung sends `{supplierId}` rather than the declared `{partNumber, partCode}`. See
§12's row for the measured matrix.
To find out *why* on a live host without guessing, `probes` turns this action into a read-only
channel: the caller supplies up to ten raw argument lists, each goes to `searchByProperties` exactly
as written (an argument left out is not sent at all — the argument *count* is one of the things under
measurement), and the answer carries
`probes: [{args, called, hitCount, pageSize, firstKeys, error?}]` with `probesOnly: true`. Nothing
else changes: with no `probes`, the answer is the same answer it always was, field for field.

The 006 rows (everything from `sch.netlist` down) exist for the draw flow; their operator
documentation, machine-probe checklist and known host traps live in [`docs/draw.md`](../draw.md).
Two of them carry measured warnings worth repeating here:

- **`sch.netlist` has no fallback inside the connector on purpose.** The deprecated
  `sch_Netlist.getNetlist()` has been measured *hanging* on EasyEDA 3.2.186, and a hung export
  would hold this action's slot until timeout. The export either answers or fails structured;
  the fallback to `sch.geometry` happens in the *draw flow*, where the timeout costs a report
  row instead of a wedged socket.
- **`export.render` is the acceptance image, `export.screenshot` is not.** The reference measured
  `getCurrentRenderedAreaImage` returning byte-identical images across different board states, and we
  reproduced that; the document render cannot come back as a cached frame. Since connector 0.4.2 the
  render runs through `sch_ManufactureData.getExportDocumentFile` (ported from the reference's
  `schematicExportImage`, live-verified on this host), so `format: png|svg|pdf` and
  `scope: page|selection|project` are all real — `scope: 'selection'` requires `ids` and drives
  `sch_SelectControl.doSelectPrimitives` first. **The `object` argument must be the literal strings
  `'Current Page' | 'Current Page Selected Items' | 'Project'`** — the values the type package declares
  make the host promise never settle (a stuck 1% toast), so the action races a 30 s deadline and its
  timeout error says to reload the document to clear the toast. A multi-page project may return a zip —
  the action says so (`format: 'zip'`) instead of handing the caller an archive named `.png`.
- **`sch.place_netlabel` is timeout-bounded and self-reporting** (006b): it races an 8 s deadline
  (`timeoutMs` overrides, clamped 200..30000 ms) and, on a miss, reads the attribute list back to
  report whether the label landed anyway — the reference lesson is that a timed-out write may have
  succeeded, and a blind retry stacks duplicates.
- **`sch.place_netlabel` is a known hang, and on 3.2.186 it cannot work at all** (measured
  2026-09-14): `createNetLabel` is documented *added in EDA v4*, so on the v3.2 line it never
  settles and nothing lands (`landedAnyway: false`). It stays for hosts that have v4. The 006b
  draw flow's `label` strategy is therefore dormant; the default `text` strategy names signal
  nets with `sch.place_text` (visible but decorative) and rails with `sch.place_power`;
  `sch.place_netport` remains only as the solver's last resort and is banned from the replay.
  Evidence: `tasks/006b-netlabel-finding.md`.
- **`sch.place_text` is the visible-name fallback, and it is decorative by construction.**
  `sch_PrimitiveText.create` draws a text primitive with no connectivity — the editor's netlister
  does not read it — so the action returns `decorative: true` and every report line that mentions
  it says so. The wire still carries the net (the `wire` strategy's mechanism), which the editor
  *does* honour; the text exists so a human can read the name.
- **`sch.place_component` can time out and still land** (measured 2026-09-14): the first library
  resolution on this host can exceed 30 s, after which the component *is* on the page. The action
  therefore races a deadline and then **reads the page back** (`componentsNear`, ±30 units) to
  report `landedAnyway` / `landedCount` / `near`, and its error text says "do NOT retry" when
  something landed. A blind retry is how the probe page got stacked resistors. The daemon's own
  deadline for this action is 60 s — deliberately longer, so the connector's readback answer
  arrives instead of the daemon's timeout.
- **`sys.probe` exists because a declared method and a live method are different things.**
  `sch_ManufactureData.getPngFile` is marked *added in v3.2.183*, the host reports 3.2.186, and
  the method answers `NOT_IMPLEMENTED` anyway. A `typeof` check can only say "one method is
  missing"; the probe enumerates the namespace's real members — walking from the object **itself**
  up the prototype chain (a class instance keeps its members on the prototype, `Object.keys`
  returns `[]`; a plain-object namespace keeps them as own properties, so starting at
  `getPrototypeOf` loses them). Each level is guarded on its own, because the host hands out
  exotic objects whose `getPrototypeOf` throws; those failures are reported in `errors` rather
  than swallowed.
- **`sys.probe` has two modes because enumeration is a measurement that can fail on the object it
  measures** (2026-09-14, on-machine). The first probe run died on *every* namespace with
  `Cannot read properties of undefined (reading 'prototype')` — the host's exotic objects throw
  from `getPrototypeOf`/`getOwnPropertyNames`, and `constructor` is unreachable. So the *stable*
  mode is `checks`: `{"checks": {"<ns>": ["methodA", …]}}` reads each name with a plain
  `typeof ns[name]`, and property access walks the prototype chain **as part of the language** —
  no enumeration call exists to throw. The candidate names come from the offline type package via
  `tools/api_names.py` (generated into `connector/src/api-names.ts`), which makes the check
  *complete* for the declared surface, not a sample. `checks: true` uses that generated table.
  The status vocabulary is deliberately the language's own — `function` / `object` / `undefined`
  — plus `threw: …` and `namespace-absent`, so "undeclared" and "the read itself failed" never
  collapse. Every member that reads back as a function also carries its **declared arity**
  (`fn.length`), which is how a "present, callable, matches nothing" method gets a shape to test
  (`lib_Device.searchByProperties` on 3.2.186 is the case that asked for it): a hint, not a
  verdict — a proxy or wrapper loses the real arity, so it is measured never judged on.
  A method the package marks `ADD since EDA v…` that reads back `undefined` gets a
  `notes` entry carrying the contradiction. Enumeration survives as the *predictive* mode: it can
  find a name nobody thought to check, which the type package cannot do.

## 七、原 §7.1 后台看门狗实测流水（原第 1028–1135 行）

> 包括 026b/026c/026d 的逐次测量表与冻结态边界的长叙述；现行正文保留设计常量、0.4.19 结果摘要与诚实边界。

### 原第 1028–1135 行原文

#### 7.1 The background watchdog (026b)

Both of the mechanisms above are **page timers**, and a background editor window's page timers are
the problem. Measured on 3.2.186 (026 probe batch, `outputs/026_probe.md`): with the window pushed
out of the foreground, a 1 s page clock ticked **10 times in 242 s** (Chromium's intensive
throttling, ~1 tick a minute); the worst recorded case is the 7-hour incident (batch 2 of 025), where
a window in the frozen state never reconnected at all until the user brought it to the front. The
same probe batch measured the other half, and it is the premise of the fix: **a `blob:` Worker's own
timers are not throttled with the page** — in the same 153 s in which the page managed 20 ticks, the
Worker produced 153, maximum gap 1015 ms. A host-level timer (`eda.sys_Timer`) was measured too, and
is **not** an alternative: its callbacks are throttled exactly like the page's (P5).

So the connector ships one alarm in a Worker, and the page keeps it informed:

- the transport reports **activity** on every sign of life — heartbeat sent, any inbound frame, a
  connect attempt, a successful handshake;
- the Worker checks every **15 s**, and once the page has been silent for longer than **30 s** it
  posts `{type:'wake'}` — **one per check**, not one per silence, because a frozen page swallows
  messages and must find one waiting the moment it runs again;
- the page's reaction is `Transport.wake()`: `connected` with **nothing** outstanding → **probe the
  socket with a ping** (since 0.4.19 — the daemon's answer is the liveness evidence, and it arrives
  as an inbound frame, so nothing here waits for a page timer); `connected` with **any** unanswered
  heartbeat → the socket is judged dead and rebuilt now (since 0.4.18); `connecting`/`handshaking` →
  replace the attempt now; `idle`/`reconnecting` → connect now with the backoff ladder reset,
  because the silence was the page's and says nothing about the daemon.

| window state | page timers | without the watchdog | with the watchdog |
|---|---|---|---|
| foreground | normal | normal | unchanged (the alarm only ever adds a Worker) |
| background (throttled) | ~1 tick a minute | heartbeat drops to the same rate; a reconnect after a daemon restart waits for a throttled timer | the alarm probes the socket every 30–45 s and rebuilds it on the first unanswered answer: measured kill→hello **27–46 s** (§7.1's table) |
| frozen (the 7-hour state) | stop entirely | **never reconnects** until the window is brought to the front | the wake is already queued when the page unfreezes, and the reconnect happens then, without the backoff |
| page discarded | dead | nothing recovers | nothing recovers — the Worker's thread goes with the page |

**Honest boundary.** The throttled row is measured on the machine. The frozen row rests on the same
Worker-timer measurement plus the queued-message property, and **no controlled reproduction of the
frozen state exists** (the probe batch's item #2: the minimize APIs do not take effect on 3.2.186) —
so this table claims "the wake is waiting when the page runs again", not "a Worker survives a frozen
page". This document must never say the watchdog makes a window immune: it bounds the damage the
page's own throttling can do.

**The machine measurements, against the target (026b batch 2b and 026c, 3.2.186, 2026-09-23).** With
the window out of the foreground and its page ticking at ~1/minute (read off the daemon's audit as a
60 s `ping` spacing), killing and restarting the daemon brought the connector back **151 s** and
**135 s** on the first two runs — the brief was ≤90 s. The watchdog was running
(`sys.connector_status` → `state: running, wakes: 6, activityPosts: 186`) and it is what performed
those reconnections: the transport's own record is `watchdog wake (worker alarm after
59207 ms of page silence): 3 heartbeats unanswered`, the alarm's reconnect branch, not the heartbeat
timer's. What gated it was the miss limit in front of it: a half-open socket was only *declared* dead
after three unanswered heartbeats, and three throttled ticks are three minutes of silence — the
alarm's earlier wakes took the "…unanswered heartbeat(s) — pinging now" branch, and a ping into a
dead socket cannot prove anything.

**Both of those were fixed in 0.4.18 (026c), and this is what changed and what it bought.** One
unanswered heartbeat plus a wake now means dead (§10.22), and the wake's reconnect no longer goes
through `setTimeout(…, 0)` — a throttled page defers zero-delay timers along with everything else,
so "immediate" had a timer in it that could cost a whole tick. Five more machine runs (same method)
after those changes:

| run | connector | daemon took to listen | kill → hello | listening → hello | what the wake reported |
|---|---|---|---|---|---|
| A | 0.4.18, before the timer fix | 4.9 s | **62.8 s** | **57.9 s** | 51 104 ms of silence, 1 unanswered heartbeat |
| B | same | 54.3 s (slow start, unrelated) | 114.9 s | **60.6 s** | 51 103 ms, 1 unanswered heartbeat |
| C | same | 4.7 s | 101.3 s | 96.7 s | 51 108 ms, 1 unanswered heartbeat |
| D | 0.4.18, timer fixed | 4.6 s | 93.4 s | **88.8 s** | 48 488 ms, 1 unanswered heartbeat |
| E | same | 4.6 s | **74.6 s** | **70.0 s** | 48 476 ms, 1 unanswered heartbeat |

Read it in two parts, because one number would be a lie. **The connector's own share is the wake's
silence plus about a second — 48.5–51.1 s measured, against the 45–60 s the design predicts** — and
that is what the fix bought: the same measurement was 135–152 s before. The *total* from the kill
additionally contains the page's own throttled tick: a backgrounded page runs its timers about once
a minute, so where in that cycle the daemon died decides how long the page has left to notice, and
the total therefore lands anywhere in [connector's share, ~one tick + connector's share]. Five runs
spread exactly there (62.8 s … 114.9 s), which is why this section claims a *share*, not a total. Two
same-instant controls say the same thing: in run D the user's own window (never backgrounded by the
test, and not throttled) came back in **24 s**, while the throttled test window took 93 s.

**0.4.19 (026d) removed that residual term, and the same experiment now has no spread to explain
away.** The wake stopped being a page word for the page's own liveness and became a probe — and the
silence threshold went from 45 s to 30 s so the probe runs every 30–45 s in the steady state instead
of every 45–60 s. Where the old design waited for the page's throttled heartbeat timer to send the
ping that would discover the dead socket, this one never waits for a timer at all. Three runs, same
method, immediately after:

| run | connector | daemon took to listen | **kill → hello** | listening → hello | what the wake reported |
|---|---|---|---|---|---|
| F | 0.4.19 | 4.7 s | **39.6 s** | 34.9 s | 34 788 ms of silence, 1 unanswered heartbeat |
| G | 0.4.19 | 4.6 s | **27.1 s** | 22.5 s | 49 788 ms, 1 unanswered heartbeat |
| H | 0.4.19 | 4.7 s | **45.8 s** | 41.1 s | 34 773 ms, 1 unanswered heartbeat |

**3/3 under the 90 s brief, and the worst sample is roughly half of it** — where the same three-run
budget under 0.4.18 produced 93.4 s, 27.1 s and 45.8 s-shaped evidence only after the phase happened
to fall favourably. What remains is the design's own floor, not a scheduling accident: at worst the
page's last sign of life is 30–45 s before the first wake (the Worker compares strictly on a 15 s
grid), the probe's ping is unanswered, and the *next* check judges the socket dead — so the total is
bounded by that threshold plus one check, and the daemon's own startup. The two constants are now
the 15 s check and the 30 s silence threshold.

**One alarm per editor runtime.** The editor re-evaluates the bundle on every menu click, so the
Worker is owned by the shared runtime the transport already lives in (024): a later evaluation
adopts the published controller and never builds a second Worker, `stop()` terminates it with the
socket, and the singleton is asserted in `connector/tests/watchdog.test.mjs`. If the host refuses a
Worker (a CSP that blocks `blob:`, no constructor at all) the connector runs exactly as before —
with no alarm — and says so in the log panel and in `About…`; the failure is never silent.

The daemon is the passive side: it does not track per-connector liveness, and removing a window from
the hub depends on the handler loop exiting. So a *half-open* socket can leave `status` reporting
`connector: connected` while real actions time out — see §10.

## 八、原 §8 连接器自更新历史（原第 1233–1459 行）

> 包括 `sys.self_update` 的历史实测、旧版本号混淆案例与多窗口测量流水；现行正文保留现行操作契约。

### 原第 1233–1459 行原文

#### Self-updating the connector (`sys.self_update`, 0.4.3)

Swapping connector versions used to mean uninstall → import → restart the editor: the editor
evaluates an extension bundle exactly once at load, and dedups installs by uuid, so a version
bump alone silently fails the import. `boardwise bridge update-connector` skips all three. It
base64s the freshly built `connector/dist/index.js`, sends it as `sys.self_update`, and the
running connector — which executes inside the editor page and therefore shares its storage —
rewrites its own installation and reloads the page. The editor re-reads extensions from
IndexedDB on load, so the new code runs. The mechanism is ported from the reference
implementation's hot-reload script (live-verified there), minus its separate WS server and
console injection: the existing daemon channel carries the bundle.

The write targets two records (EasyEDA-internal layout):

- `extensionsObjectStorage`, key `<uuid>|dist/index.js` — `source` is replaced with a
  `File` built from the new bytes;
- `extensionsIndex`, key `<uuid>` — **only** `config.version` and `fileSize` are bumped.
  `isAllowExternalInteractions` (the permission grant) and `isEnable` are never touched:
  an update that reset the grant would wake up unable to call any `eda.*` API. `config.version`
  is a **label in the record**, and it is the only thing `--version` sets — what a connector
  *announces* is a different string, baked into its bundle at build time (see 528A-a below).

The response frame is sent **before** the reload is scheduled (a 500 ms timer), so the CLI
always learns the outcome before the page and socket go away. The connector knows its own
uuid because `build.mjs` bakes it in (`__BOARDWISE_UUID__`, same mechanism as the version).

**"The daemon accepted the write" is not "the new build is running" — so the CLI reads the
version back (020 §WI-2, sharpened in 025 batch 2's follow-up).** `newVersion` in the reply is an
*echo of the CLI's own input*; the old build goes on answering every action perfectly, which made a
failed update indistinguishable from a successful one. `boardwise bridge update-connector`
therefore waits out the reply's own `reloadInMs` (until that timer fires the old socket is still
in the daemon's table), then reads the daemon's **window table** — one read a second for at most
30 s — and decides on it *per window*:

- a window announcing the stored version → `verified: running connector is now X.Y.Z`, exit 0;
- a connection that was **not online before the write** announcing a *different* build → exit 1
  naming both: the page reloaded, and it came back on something other than what was just stored;
- nothing conclusive inside the budget → exit 3, because "unknown" is not "failed".

That middle rule is the one to remember, and it exists because of a measured false alarm: a reload
**replaces** the connection (the connector mints a new instance id per page load) while the old
socket lingers until the editor tears the page down — **five seconds**, measured on 2026-09-23.
Reading that lingering socket as "the write did not take effect" reported a successful update as
FAILED, which is precisely the "not back yet ≠ failed" distinction 020 set out to keep; the
"already here" snapshot is what makes the difference decidable. The comparison is against the
version the CLI just stored, i.e. the same `connector/package.json` value `boardwise doctor`
compares against — that file is what `build.mjs` bakes into the bundle as
`__BOARDWISE_VERSION__`, so it is the string a connector *announces*; `connector/extension.json`
supplies the uuid, and its `version` is kept equal to `package.json`'s (a test pins the two
together, 528A-b — nothing else in the repo checked it, and a drift would refuse the only honest
label). `--no-verify` restores the old
"print ok and return 0" behaviour for callers that would rather poll themselves. `--instance INST`
aims the write at one named window; the read-back is the same either way, since the updated window
can no longer be addressed by its old name and a routed probe in a multi-window session could be
answered by any window.

**Which of the two routes to use (528A).** The write and the reload are one action —
`sys.self_update` rewrites the record and then schedules `location.reload()`, and the reload is what
runs the new bytes — so the choice is only about *when* the page may go away:

- **default (write + reload)**: use it when nothing is unsaved. It is the only route that reaches
  `verified` (the window table says the page came back announcing the stored build), so it is what
  scripts and CI want.
- **`--no-reload`** — *use it when the editor holds something you would lose*: the frame carries
  `reload: false`, the connector writes the record and schedules nothing, and the stored build stays
  dormant until EasyEDA next re-evaluates the extension. Clicking the boardwise menu once does that
  (measured 2026-10-17, R4 experiment ④: the write landed, no reload happened, one menu click put the
  new bundle live and swapped the window's instance id) — **no editor reload, no unsaved state lost**.
  **That click is per window**: the same experiment measured the other half — a window nobody clicked
  on kept the same instance id, the same old version and the same `evaluations` count after the
  shared record was written — so `--all --no-reload` needs one menu click (or one reload) **per
  online window**, and the command says so in that mode.
  **550B's EDA 4.1.100 counterexample**: a menu click can increment `evaluations` while
  `bootstrapAt` and the target behavior both stay on the old bundle, even with
  `activateObserved=yes`; a full editor restart was required to load the stored bytes. Verify the
  behavior you need, not just the version string or `evaluations` — if the old behavior persists,
  save the designs and restart the editor instead of repeatedly clicking the menu.
  The price is the certainty: exit 0 means *written*, and the command says exactly that
  (`written, NOT activated`) instead of waiting for a page that is not coming back. Because nothing
  is reloaded, the [y/N] prompt is skipped — there is no unsaved state to protect — and `--yes`
  is accepted but not required. `--all`/`--instance` compose with it unchanged, one write per window.

A running connector only honours `reload: false` from the build that carries 528A: the *first*
`--no-reload` issued against an older running build still reloads (the old code schedules the reload
unconditionally, and it is the old code that executes the write). Update once by the default route —
or accept that first reload — and every later `--no-reload` is reload-free. **That condition is
about the running *code*, not about version strings** — the next paragraph is the version-string
half, and confusing the two sends people to uninstall an extension that works.

**The command detects that case instead of claiming the opposite (528A-b).** The old build's reply
says `reloadInMs: 500` (a 528A build answers `0`), and that field is the only witness on a path with
no window table to read — so `--no-reload` reads it. When it is non-zero the run prints a different
paragraph: the running build is older than 528A, it **did** reload the page, unsaved edits may
already be lost, and the fix is to land a new build first
(`boardwise bridge update-connector --yes`, one reload, save first) — after which `--no-reload`
really is reload-free. The exit code stays 0 (the record was written); what changes is that
"no reload was dispatched" is never printed for a run that reloaded. In `--all` the check is
per window, and the windows whose build reloaded are named. The [y/N] prompt is still skipped —
which build is on the other end is unknowable until the frame has been sent, so a prompt on every
call would be theatre — and this doc plus `--help` carry the risk instead.

**The record's `version` is a label; the bundle carries its own (528A-a, field report 2026-10-19).**
Two different strings are involved and only one of them is written by this command:

- `--version X` (default: `connector/package.json`'s version) sets `config.version` — a **label
  in the IndexedDB record**;
- what a connector announces — in `hello`, in `sys.probe`, in the window table the read-back reads —
  is the string `build.mjs` inlined into the bundle at build time (`__BOARDWISE_VERSION__`, taken
  from `connector/package.json`; `connector/extension.json` only supplies the uuid), which
  comes from the manifest *of the build*, not from the record.

The read-back compares the announced string with the stored one, so **when the two disagree the
verdict can never be anything but FAILED** — and the reason is not "the editor refused to
re-evaluate". That is what the 2026-10-19 run hit: `--version 0.5.18-nrl` was stored for a bundle
whose embedded string is `0.5.18`, the connector came back announcing `0.5.18`, and the command
reported FAILED and pointed at uninstall → re-import → restart for an update that had worked. Two
consequences:

- **`--version` that differs from `connector/package.json` is now refused outright** (exit 2,
  nothing written, whatever the addressing mode): writing a label no bundle could announce
  would only manufacture that false FAILED. (The comparison used to read `extension.json` — the
  wrong file, and 528A-b's fix: a drift between the two manifests would have refused the only
  honest label and written an unverifiable record on the *default* path too. A test now pins the
  two manifests equal, so bumping the version means editing both.) To tell two builds apart, bump
  `connector/package.json` **and** `connector/extension.json`, rebuild, and point `--bundle` at the
  new build — the version has to
  travel *inside* the bundle to be observable at all. An explicit `--version` equal to the manifest's
  version keeps working (it is the default), and so does omitting it or passing a blank string
  (`--version "$VAR"` with an empty VAR is the default path, not a `BAD_REQUEST`).
- **A `--bundle` built with another version string is still possible** (a hand-built probe bundle),
  and the CLI cannot read its embedded version — for that case the FAILED/warning text opens with the
  triage: same version string on both sides first, and the uninstall route only when it holds.

**Stored is not running: the editor may keep running the bundle it already evaluated (165, field
measurement 2026-10-12).** EasyEDA evaluates an extension bundle **exactly once, at load**, so a
window can come back still announcing the *old* version while the record holds the new bytes — the
report that produced this paragraph read `ok: 0.4.25 -> 0.4.29` on the write and `0.4.25` on every
read-back, i.e. the reload re-read the record without re-running the code. Neither failing verdict
is allowed to dead-end there any more: exit 1 (a connection that came back after the write
announces a different build) and exit 3 (nothing conclusive inside the budget) both print the
manual route — **uninstall the extension in EasyEDA → re-import the `.eext` → restart the editor**,
then `boardwise bridge status` (or the About… version line) to confirm. The exit-3 wording is
deliberately conditional (*"if the running version is still the old one, this is why"*), because
"unknown" is not yet "failed". **This step cannot be automated from here**: the catalogue (§4) has
no uninstall / re-import / restart action, and the editor's own UI is the only extension-management
surface — so the honest deliverable is the instruction, not a second hot update that would fail the
same way.

**Warning: the IndexedDB database/store names are EasyEDA-internal structure (`User_<teamUuid>_v6`
today), not an official API — an editor upgrade may change them.** The action therefore
validates at runtime instead of assuming: it enumerates `indexedDB.databases()` and refuses
zero *or several* matches, checks both object stores exist, and checks both records exist
before writing anything. Every failure is an explicit error naming what was found — the
fallback is a manual uninstall + import of the `.eext`, and no failure path silently degrades.

The bundle travels as one WebSocket frame: the daemon's inbound cap is `MAX_FRAME_BYTES`
(32 MiB), and the ~164 kB bundle (0.4.6) is ~218 kB as base64, so it fits with two orders of
magnitude to spare; the CLI refuses early with a "raise the limit" message if that ever stops
being true.

**The reload takes the editor's focus with it, and the connector deliberately does not try to put
it back (decided 2026-09-21).** A reload is a page reload: the connector is re-evaluated from
scratch and the editor restores its own windows, so the focused project after the reload is not
necessarily the one that was focused before. Measured that day on a two-window editor (connector
0.4.5): the focus had moved from `/test` to `/test2` with nobody touching the editor. Restoring
the pre-reload document was considered and **not** implemented:

- `activateDocument` — the only "put this document in front" API — takes a **tab id** and switches
  the *tab layer only*; the schematic context does not follow it across projects (measured on this
  host). A restore would therefore be a half-truth: `doc.list`'s `active` could name the original
  page while the focused *project* — the thing every write action actually addresses — stayed
  wherever the reload left it. A drift the caller can see beats a restore that only looks complete.
- It would have to run *after* the editor has finished restoring its tabs, and there is no "editor
  ready" signal: the register callback does not fire reliably (§3.2 b), and the one context
  measured to survive a load is the module's own synchronous evaluation (§10 item 22). A restore
  would be a timed guess at boot — the shape of silent failure this document keeps recording.
- Tab ids are re-derived per load (`"<docUuid>@<hash>"`), and the document that was in front need
  not be open in the restored session at all, so the intent would have to be persisted across the
  reload and re-resolved against a tree that does not exist yet.

What an operator should do instead, after `boardwise bridge update-connector`: the command itself
now waits for the socket to come back and verifies the running version (020 §WI-2, exit 0 means
`verified: running connector is now X.Y.Z` — before that, this step was the manual `boardwise
bridge status` / `boardwise doctor` green the reader had to remember). What it does **not** do is
restore the focus, so the remaining manual step is to read
`boardwise bridge call --action doc.list` — it names the focused project and the active document —
and put the intended document back in front yourself: `doc.focus` for a tab that is already open,
`doc.open` for one that is not. Re-read `doc.list` before any write; skipping that check means
acting on a pre-reload reading in a changed editor.

**More than one editor window means more than one connector — and since 023 the daemon holds all of
them.** Measured 2026-09-21 (013 batch②, connector 0.4.9/0.4.10): the audit log recorded `hello`
frames reporting `0.4.9` and `0.4.10` on **different sockets inside the same minute**, while
`doc.list`'s focused project changed with the socket (`test` → `test2` → `毕设FOC驱动板`) and
nothing was done to the editor between reads. Each window keeps its own extension store (hence its
own build version) and its own focused project, and back then every window that (re)connected
replaced the daemon's connector connection — so *both* "which build answers" and "which project is
in front" belonged to whichever window registered last, and they flipped on the windows' own
schedule. Two consequences stand, and both are now answerable rather than mysterious:

**Both fixes in sequence.** 2026-09-22 (018 §A) stopped the flipping by refusing a second *live*
connector — whichever window arrived first and stayed connected answered, and `bridge status` named
it. 2026-09-23 (023 §3.5) replaced that with the hub: every window is registered and the caller says
which one it means (`--project`), so "which window is it this time?" is a parameter rather than a
property of connection order.

- **An R1-clean reading does not prove the build under test answered.** A window left on an older
  bundle answers `doc.list` perfectly. Check the *behaviour* you changed, not only the project name:
  in this batch an R1-clean `export-fab` came back with the **old** 17-column BOM from a window that
  still ran the previous 0.4.10, and the 15-column header is what identified the new one. Since 023
  each window's build is in `bridge status`, and every response frame's `context` names the window
  that answered — read it instead of inferring from the focused project.
- **`sys.self_update` (and `bridge update-connector`) updates whichever window the daemon routes to**
  — with several windows open, the one you name (`--project` by project, `--instance` by instance id),
  or the only one if there is just one. Hot updating one window and testing another is the way to get
  a clean answer; `sys.probe`'s `connector` version read in the same breath as the action says which
  build answered, and when two builds share a version string only a bump can tell them apart. Before
  023 the update landed on whichever window owned the socket, which is the same hazard with the window
  chosen for you. Since 030 the command will not even guess: with several windows online and no
  `--instance`/`--all` it refuses before writing (`--all` updates every window, each verified on its
  own line). Note what the read-back can and cannot say: the updated window reconnects under a **new**
  instance id, so the verification is "the window the write went to is gone from the table and a
  connection that was not online before announces the stored version" (exit 0), "a connection that
  came back announces another build" (exit 1), or neither inside the budget (exit 3) — never a claim
  about which connection is which, and never another window's answer standing in for this one's
  (§10.27).

## 九、原 §9 旧安全态势（原第 1495–1551 行）

> 包括 549 之前对 `Origin` 写入门与 `check_origin` 的描述；现行正文已按当前 `daemon.py` 与 549 口径修正。

### 原第 1495–1551 行原文

### 9. Security posture

Stated plainly because it is the whole threat model:

- **Loopback only.** The daemon binds `127.0.0.1`. There is no code path that listens on a
  public interface and no option to make one.
- **Two secrets, one per role.** `~/.boardwise/token` is the CLI's, 32 random bytes as 64 hex
  characters, created on first `bridge start`, `chmod 0600` on POSIX. `~/.boardwise/connector-token`
  is the connector's, written by the daemon only when an authorised pairing says so (§3.4) — through
  a same-directory temporary file and `os.replace`, so a failed write leaves the old record intact
  instead of truncating it. They are
  separate files on purpose: pairing a connector can neither weaken nor leak the CLI credential,
  and neither token authenticates the other role. On Windows the `chmod` is a no-op and the files
  keep default ACLs — so on Windows the protection is the user profile's ACL, not that call.
- **The connector is not sandboxed.** Anything `eda.*` exposes, an authenticated caller can
  reach. The token is the only gate, which is why it is never logged, echoed in a status
  message, or included in an error `detail` — only its 8-hex fingerprint is.
- **The token is not a capability boundary against local processes.** Any process running as the
  same user can read these files. The threat model is "another program, or a web page, trying to
  get there first" — not "a program that already reads my home directory", which has won
  regardless. Pairing is sized to that: one explicit five-minute authorisation the user mints from
  the CLI, announced on the console, one command to undo.
- **The pair code is public, and the only thing minted from Web Crypto alone.** It is displayed in
  the editor (`XXXX-XXXX`), it is what the user reads out and types into `boardwise bridge pair`, and
  it authorises exactly one pairing write inside five minutes. A host with no CSPRNG mints **none**
  rather than a `Math.random` one: the connector then says a first pairing cannot be completed from
  that window, and closes no other path (an existing token still reconnects).
- **The connector's token may come from a weaker source than Web Crypto.** 0.2.1 falls back to
  `Math.random` when Web Crypto is unusable, and *says so* — in the log panel, in `About…`, and in
  the provenance carried inside the stored value itself (`webcrypto:<hex>` / `math:<hex>`, one key
  since 0.2.3 — see §10.19). (The fallback was written after a real editor
  failed to produce a token at all. The first explanation for that — "no `crypto` here" — turned
  out to be wrong, §10.14; the fallback and its disclosure stand regardless, because a realm
  without Web Crypto is a real possibility this code should not be defeated by.) That is a genuine
  weakening (the bytes are not a CSPRNG's), but it does not move the boundary drawn directly
  above: the token's job is to make a later connection distinguishable from the paired one, an
  attacker who can read the file has won on either source, and one who cannot read it cannot
  observe this process's PRNG outputs. The `Origin` rule below is the control that actually
  addresses the web-page case. Anyone who wants stronger provenance can read `About…` and refuse a
  `Math.random` pairing — which is why the source is displayed rather than assumed.
- **What is *not* yet enforced: `Origin` on the socket itself.** The daemon records the `Origin` and
  `User-Agent` of every handshake (task 004c is evidence-gathering) and `check_origin()` still allows
  everything. The editor's own value is no longer unmeasured — EasyEDA Pro 3.2.186's extension host
  sends `Origin: https://client` (§12 item 4; measured again in 540) — but a general socket-level
  rule still wants the other half of the pair, a **deliberate connection from a browser console**, so
  004d owns that decision. What **is** enforced since 0.4.27 is the narrower control the compound gap
  in issue #57 made unavoidable: a handshake carrying `Origin: http(s)://…` may not **write a
  pairing record** (§3.4), so a browser page can no longer pair itself first during the window in
  which no connector is attached. The one exception is the editor's measured origin itself,
  `https://client` — without it the editor could not pair at all (540) — and it is matched exactly:
  other `http(s)` origins, including `http://client`, any explicit port, a trailing slash or
  `https://client.evil.example`, are still refused. It is not a general origin check and must not be
  described as one: a socket with an `http(s)` Origin that presents the stored token is still
  accepted (a page cannot learn it), and a non-browser client simply omits the header.
  `Origin: null` also passes, deliberately, because it is both what a sandboxed frame sends and what
  a client with no origin to name sends — 004d decides that one with measurements.

## 十、原 §10 逐项历史读数与沿革（原第 1552–1949 行）

> 原 1–29 项的全部长测量叙述；现行正文保留同编号的当前限制/结论摘要。

### 原第 1552–1949 行原文

### 10. Known limitations (v0)

Recorded rather than hidden, so a future session does not have to rediscover them:

1. **Half-open connectors look alive.** `status` reads the hub's socket states (`has_connector()`);
   if the editor dies without a clean TCP close, a window stays "online" until a forwarded action
   times out. Workaround: `boardwise bridge screenshot` — a real round trip — is the honest liveness
   check.
   **The background form of it is bounded since 0.4.17 (026b, §7.1), and only bounded.** A throttled
   window can hold a socket the daemon has already lost while its own page still believes it is
   connected; the Worker watchdog is what eventually drives it back — measured on 3.2.186, a daemon
   restart with the window out of the foreground gave a **151 s** reconnection (`hello` 17:41:17 for
   a daemon listening from 17:38:46), driven by the alarm, not by the page's heartbeats. The
   workaround above stays the honest check for a *foreground* window, and a window that is neither
   connected nor being woken is still indistinguishable from a dead one by `status` alone.
2. **Windows are registered, not deduplicated.** Every authenticated connector gets a hub row, so
   three or four windows is the normal case and the caller decides which one answers — `--project`
   by project, `--instance` by instance id (§3.5). What is
   still missing on purpose: a *retired* window is not re-routed to (the caller is told
   `PROJECT_NOT_CONNECTED` / `INSTANCE_STALE` and the window list), a window that connects
   twice under one instance id is
   reported as `PROJECT_AMBIGUOUS` rather than merged (the 3.2.175 double activation), and the
   connector does not push a context change on its own — a response refreshes it. Still one
   workstation's model, too: a second machine cannot share the bridge. **The daemon's own
   multi-project addressing was deliberately deferred** (004f): the per-project pairing table and
   `connectors.json` that task first specified were **withdrawn**, because the premise they were
   built on was measured to be false — see item 24. `--project` (023) is a *routing* hint against
   what each window reports, not a per-project pairing table.
3. **`canvas.highlight` cannot mark pads, tracks or vias by uuid.** `locate()` tries component
   namespaces first; other primitive kinds fall back to their namespace `get(uuid)` and start
   coordinates, so a track is marked at its start point, not along its length.
4. **Write actions exist, and since 012 they are no longer only what the draw flow needs**
   (superseded in 0.3.x — this entry used to read "none, by design"). `sch.place_*`,
   `sch.set_component_attribute` and `sch.doc.save` mutate the page; 012 added
   `sch.delete_primitives` / `pcb.delete_primitives`, `sch.modify_primitive` /
   `pcb.modify_primitive`, `doc.focus` and `doc.delete_page`. Delete makes the harness able to
   clean up after itself, but nothing drives it for you — these are reached through
   `boardwise bridge call`, so a run that leaves a page is still the operator's to clear. Cleaning
   up a *drawing* means the primitives it drew (`sch.delete_primitives`, which is what
   `draw discard` drives), not the page: since 2026-11-19 `doc.delete_page` sits in the `create`
   tier, so a command line needs `--yes` (or `params.confirm: true`) and the instruction behind it
   is the operator's to give (§4). Still no DRC run.
5. ~~**`document.current` reports all three documents, not the focused tab.**~~ **Corrected
   2026-09-16 (004f item 4).** There *is* a focused-document getter —
   `dmt_SelectControl.getCurrentDocumentInfo` — and `document.current` now reads it, the same call
   `doc.list` uses, so the two cannot disagree. Before this, `type` was derived from the
   split-screen tab tree, whose objects carry **no `documentType` on this build**; the derivation
   therefore answered `unknown` for a schematic page in front while `doc.list` named the same page
   correctly. Consequences to rely on: `active` is the focused document and `typeSource` says
   which read produced `type`; when `heuristic` is `true` the answer came from a fallback and
   **must not be used as a criterion**. `tabs[]` is still returned, for display only.
6. **`sch.readback` / `pcb.readback` summarise primitives rather than returning them raw.**
   Editor objects are method-based (`getState_*()`), so the connector walks those getters, keeps
   scalars and reports counts for collections. A field the connector does not know about is
   still surfaced through the per-item `fields` bag, but nested structures are reduced to
   `{count}` or `{object: true}`.
7. **The editor's globals are not `globalThis`.** `eda` is bound as a context global in the
   extension host: bare `eda` resolves, `globalThis.eda` is `undefined` (§3.2 a). Anything the
   extension needs from the editor must be **passed in explicitly** by `index.ts`, never looked up
   off `globalThis`. The transport no longer has any global fallback, on purpose.
8. **The editor's connect callback cannot be trusted.** `eda.sys_WebSocket.register`'s 4th
   argument does not reliably fire — see §3.2 b. The transport treats it as advisory and drives
   `hello` from inbound frames. Consequence: **anything that needs to run "on connect" must be
   triggered by a frame, not a callback.** A future feature that assumes a working connect
   callback will silently never run.
9. ~~**An out-of-flow netlist export comes back empty.**~~ **Withdrawn 2026-09-16 — it was a
   probe bug, not a host behaviour.** The reading came from a shell-side probe that looked at the
   payload **without parsing the `text` field**, so a perfectly good export was reported as
   "0 components". `sch.netlist` returns the netlist as a JSON string under `data.text`; a
   consumer that reads `data` and stops sees an empty netlist no matter how healthy the editor
   is. The export is **not** anchored to a focused page, and there is no save-ordering problem —
   both explanations were built on the bad reading and are withdrawn with it.
   **Consequence for readers of this document:** the claims this entry used to carry about "which
   page is focused" were never measured. Go through `data.text`.
10. **A netlist export taken immediately after a write can be *stale*, and that IS real.**
   Measured repeatedly on 2026-09-15/16: the editor recomputes connectivity asynchronously after
   `sch.place_wire`, so an export issued right after the last create describes the page as it was
   **before** that wire. Reproduced on the golden board: the run reported `U1.16` unconnected
   while the same page, re-exported a moment later, had it in `VCC` — and a full membership
   comparison against the golden matched net for net. **A read that is merely early is
   indistinguishable from a broken board**, which is what made this expensive to find.
   `engines/draw.py::_settled_netlist` therefore saves and exports **until two consecutive reads
   agree** (up to four attempts), records how many attempts it took, and marks the verdict
   untrusted if it gave up — so "I do not know" and "I know" stay distinguishable in the report.
11. **`export.screenshot` gets 60 s because a render is slow — and that is a guess, not a
   measurement.** No render on a large board has been timed yet. If screenshots start timing out
   on real designs, this is the number to revisit first.
12. ~~**The socket wiring has no automated guard.**~~ **Closed in 0.2.0.** `index.ts` now takes
    its editor through an injectable facade (`src/facade.ts` — the only module allowed to touch
    the host global), `tests/wiring.test.mjs` drives the whole production path (activate → resolve
    config → generate a token → register a socket → answer the banner), and two source guards
    forbid both known shapes of the old bug. See §12.
13. ~~**Pairing pairs whoever arrives first.**~~ **Closed in 549.** Between `bridge start` and the
    editor attaching, any local process or web page that reached the port could claim the pairing
    (and, since 004f, re-take an unattached one). The `Origin` gate (§3.4) narrowed the *web page*
    half and then refused a real editor reporting `https://pro.lceda.cn` (EDA 4.1.71). Since 549 no
    arrival pairs itself: a pairing write requires a grant the user mints with `boardwise bridge
    pair <CODE>` from the CLI token, for one code, five minutes, one pairing — and the grant is
    voided by `revoke` or by any intervening pairing. Still visible: the announcement on the
    console, the `pair-authorize` and `pairing` audit records, `bridge status` showing the
    fingerprint, and `bridge revoke` to start over. **What 549 does not claim**: a real-machine run
    on EDA 4.1.71 proves the route (a friend's candidate daemon/connector reached `connected`), but
    our own implementation has not been deployed to a real editor — see the status note at the top
    of §3.4.
14. **`revoke` cannot exclude one token.** It forgets the pairing, so *any* connector with an
    authorisation pairs next — including the one you just revoked. Distinguishing "the connector I
    distrust" from "the connector I reinstalled" is not possible from a token alone; the honest
    behaviour is to make the decision visible again rather than to pretend to a blocklist. Since
    549 it is at least an explicit decision: revoking also voids the active grant, so nothing is
    trusted automatically afterwards.
15. **The connector shows a fingerprint it did not compute.** `About…` reports the fingerprint
    the *daemon* sent in the `hello` answer, because a verified one would need SHA-256 in the
    extension and the editor's crypto surface is not guaranteed (see 14 — the first claim that it
    was *absent* did not survive measurement). It is enough for the user to compare the editor's
    line with `bridge status`, but it is not a proof of possession — do not present it as one.
16. **Why the token was missing: answered — activation never fired, and the store was half-written.**
    0.2.0 produced `token: NONE — this editor cannot generate one` with `state: idle`, and that was
    attributed to `crypto` being unreachable from an extension realm. **0.2.1 disproved that** — its
    own `About…` probes the realm and returned `crypto=ok`, i.e. `getRandomValues` is there and
    callable. The lesson is about the *inference*, not the API: "no token" was read as "generation
    failed", which it does not imply. The two causes are only distinguishable by asking whether
    `activate()` ever ran, and nothing recorded that before 0.2.2. Asking it on the machine produced
    `activation: NEVER RAN` — so it is the first cause, and 0.2.3 acts on it (§10.20). The same
    reading of `About…` turned up a second, independent defect: `storage: readable
    (token.source=webcrypto)` printed beside `token: NONE`, i.e. half a stored pair (§10.19). What
    0.2.1+ hold, and what these measurements were made with, is the defensive reading, the reported
    source, the `Math.random` fallback, the source guards, the probe, and the `activation:` /
    `storage:` lines.
17. **A `typeof` probe cannot tell a working function from one that throws.** The 0.2.1 diagnosis
    leaned partly on `describeRandomHost` reporting `crypto=ok`, which it derived from
    `typeof getRandomValues === 'function'`. A sandbox can expose a function that throws when
    called. As of 0.2.2 the description comes from *calling* it, so `crypto=ok` means "it worked".
18. **Nothing recorded whether the editor called `activate()`.** Menus work from a loaded module
    even when activation never ran, so the extension can look healthy while doing nothing at all.
    As of 0.2.2 `About…` reports `activation: NEVER RAN` / `<time> ok` / `<time> FAILED — <error>`,
    and a rejected `activate()` is logged *and* toasted instead of vanishing — an unhandled
    rejection in an extension host is otherwise completely invisible.
19. **A `false` return from `setExtensionUserConfig` used to be ignored.** The API returns a
    promise for a boolean and can resolve `false`; 0.2.x discarded it, so a refused write was
    indistinguishable from a good one until the next reload — when the token was simply gone and
    the connector silently re-paired. As of 0.2.2 it is reported through `tokenNote`.
20. **The token is generated by the connector, not issued by the daemon.** Consequence: a
    connector that cannot generate one cannot pair at all, even though the daemon could easily
    mint a secret. Daemon-issued pairing would need a handshake step beyond the current banner →
    `hello` shape, so it was left for a task that can change the protocol deliberately.
21. ~~**Two adjacent storage writes are not a transaction, and one of them can vanish.**~~
    **Downgraded in 0.2.4: the half-write was never proven, and the simpler explanation is that
    the observer was broken.** The original evidence was `About…` reading `storage: readable
    (token.source=webcrypto)` beside `token: NONE`. 0.2.3's own `About…` then reproduced the same
    contradiction in the *new* single-key format — `storage: readable (token=webcrypto, 64
    characters)` beside `token: NONE` — which cannot be a half-write, because there is only one
    key. The real cause is §10.21: `about()` resolved the config through `facade?.storage` while
    nothing had created the facade yet, so `token:` was computed with no store at all while
    `storage:` — evaluated later in the same function — read it fine. Two store views in one box.
    Lesson: **when two observations contradict, suspect the observer (two code paths) before the
    observed (the store).** What survives of 0.2.3: one key, `token`, holding
    `"<source>:<64 hex>"` — still the better shape (one write means nothing to half-write, and
    `rePair` clears exactly it), a bare 0.2.0–0.2.2 hex value is still read (as `legacy format`),
    and the upgrade forced no re-pair. But the editor storage's transactionality remains
    unmeasured — do not cite it as a known editor defect.
22. **The editor may never call `activate()`, and menus give no hint.** `activationEvents
    .onStartupFinished` fires at *editor* start; reloading the extension on its own does not
    re-trigger it. Menus keep working regardless — the editor evaluates the bundle to read the
    `registerFn` exports — so the extension looks installed and does nothing at all. That is the
    measured root cause of `token: NONE` (§10.14). 0.2.3 does not depend on the callback: at module
    load it arms two deferred checks (1 s and 4 s), and if `activate()` has still not run while an
    editor global is present, it connects anyway. Deliberately **loud** — it logs `activate() was
    not called; connecting anyway (self-arm)` and `About…` reports `NEVER RAN — self-connected at
    <time>`, so quiet coverage never hides a host behaving badly. The `NEVER RAN` still stands:
    that line answers "did the editor call us", which is a fact about the editor, not about us.
    `activate()` remains the primary path and wins the race — a shared one-shot guard means only
    one of the two ever opens a socket.
    **On the machine (0.2.3, 2026-09-13): the arm left no trace.** `About…` 13 s after load showed
    a bare `NEVER RAN` — no `self-connected`, no `FAILED` — while the store held a token some
    earlier module instance had written. So in that instance neither probe left a record, and
    0.2.3's probes were silent on the miss path — the exact blind spot 0.2.2 exists to prevent,
    rebuilt one version later. 0.2.4 closes it: every probe outcome is recorded
    (`self-arm <trigger>: editor global not reachable`, in the log panel and in `About…`), and the
    **menus are the guaranteed arm path** — `About…` arms after building its box, so one click is
    enough to connect even if the host discards idle timers. The arm stands down honestly when
    auto-connect is off (and releases its claim so a later arm can try again), and a manual
    `reconnect` claims the attempt so the self-arm can never pile a second socket on top.
    **Revised again in 0.2.5 (004d, measured under the new daemon): the arm is dead, long live the
    bootstrap.** The restart experiment settled it: full editor restart, zero clicks, 15 s — zero
    TCP; one About click — still zero TCP, confirming that menu-click contexts die before their
    async work runs, while one 0.2.x instance's module-load-initiated chain had sustained a
    48-minute reconnect loop (274 audited connects) on its own. Conclusion: **the only window the
    host reliably keeps alive is the module's synchronous evaluation**, so since 0.2.5 the connect
    starts exactly there (`bootstrapAtModuleLoad()` → `connectOnce()`, fire-and-forget), timer
    probes are deleted (they could only produce misleading logs), and the menu click is demoted to
    a redundant safety net (it re-evaluates the bundle, whose bootstrap has already claimed the
    attempt). Cross-evaluation idempotency: the claim gate within a copy, and the deterministic
    first socket id (`boardwise-1`) across copies — the editor sees a re-registration of the
    connection it already has, not a second one. `activate()` is downgraded to a supported trigger
    through the same gate; whether the host ever calls it is now a cleanliness question, not a
    correctness one.
    **Field result, 2026-09-23 (issue #4): on 3.2.149 the skipped activation is an upstream
    report, not a fact.** The 024 book read upstream #219/#221 (`hw()` sets
    `isExtensionsInitialized` before calling `Ig()`, which returns early until the user info
    exists) as a confirmed defect of 3.2.149 and built the module-scope bootstrap as the way
    around it. Measured instead on EasyEDA Pro **3.2.149.88089769** with connector **0.4.15
    registered in the extension library** (not sideloaded): a cold start **does** dispatch
    `activate()` — `activation: 10:25:01 ok`, `lifecycle: moduleBootstrapObserved=yes
    activateObserved=yes evaluations=3`, `state: connected`, paired — and closing and reopening
    the window behaves the same. So the item above keeps the meaning it always had: what it names
    is the **reload-without-restart** case, and that is the case the bootstrap exists for; on
    this host the bootstrap is **idempotent defence**, not a workaround for a defect reproduced
    here. One combination is still unmeasured and must not be cited as fact either way: a
    **sideloaded** build on 3.2.149 — the state the 024 observation was made in. A second symptom
    from the same run is not activation at all: with two windows open the daemon registered one,
    and the second appeared only after its page was reloaded — window freeze / lazy evaluation,
    the same cause as the 7-hour background-window freeze measured on 3.2.186
    (`tasks/025-review-flow-v2.md`), which is why multi-window work keeps 3.2.186 as its baseline.
    **026b (0.4.17, measured on 3.2.186, 2026-09-23): the background case now has a bound, and the
    number is honest.** The connector ships a Worker watchdog (§7.1), and this is what it actually
    did on the machine. A background window's page timers run at **~1 tick a minute** — read off the
    daemon's own audit as a 60 s `ping` spacing (17:42:18 → 17:43:18 → 17:44:18), the throttled
    regime §7.1 describes. Killing the daemon and restarting it while that window stayed out of the
    foreground, the connector returned **151 s later** (hello 17:41:17 for a daemon listening from
    17:38:46); the **≤90 s target was not met**. The watchdog was running and it is what performed
    that reconnection — the transport's own record says so in as many words:
    `lastError: watchdog wake (worker alarm after 59207 ms of page silence): 3 heartbeats
    unanswered` (the wake's reconnect branch, not the heartbeat timer's), with `watchdog: {state:
    running, wakes: 6, activityPosts: 186}` in `sys.connector_status`. What gated it is the miss
    limit: a half-open socket is only *declared* dead after three heartbeats go unanswered, and
    under a 60 s throttle that is three minutes of silence — the alarm's earlier wakes hit the
    "…unanswered heartbeat(s) — pinging now" branch, and a ping into a dead socket proves nothing.
    So: the watchdog bounds the loss to one throttled cycle *once the transport already agrees the
    socket is dead*, and no better. **Closed in 0.4.18 (026c):** a wake with *any* unanswered
    heartbeat now means dead outright, and the wake's reconnect no longer passes through
    `setTimeout(…)` — which a throttled page defers along with every other timer, so "immediate" used
    to contain up to a whole tick of delay. Five machine runs after the change gave 62.8 / 114.9 /
    101.3 / 93.4 / 74.6 s from the kill and 57.9 / 60.6 / 96.7 / 88.8 / 70.0 s from the moment the
    daemon could be reached, against 135–152 s before §7.1's numbers: the connector's own share of a
    recovery is now the wake's silence plus about a second (**48.5–51.1 s measured**), and the rest
    of the spread is the page's own ~1/minute tick — where in that cycle the daemon died is not
    something a connector can control, so the *total* is phase-dependent while the *share* is not.
    **Closed in 0.4.19 (026d):** that residual phase term came from the ping leaving on the page's
    throttled heartbeat timer, so the wake itself became the probe (ping now; the pong is the
    liveness evidence) and the silence threshold went 45 s → 30 s. Three runs with no other change:
    **kill → hello 39.6 / 27.1 / 45.8 s**, i.e. 3/3 inside the 90 s brief and roughly half of it in
    the worst case, with no spread that needs explaining. §7.1 carries the table.
    **Three more measurements from the same batch, because one number would have been a guess.**
    The same experiment was run three times (window out of the foreground, daemon killed and
    restarted): **151.5 s**, **135.5 s**, and a three-window run in which **all three** windows came
    back — the two backgrounded ones at **145.4 s / 145.5 s** and the third (untouched by the test,
    the user's own window) at 139.7 s. So the band is
    **135–152 s**, and every sample missed the 90 s target the same way (the miss limit, not the
    alarm, is the gate). The three-window run also measured a *second* long-standing symptom in its
    3.2.186 form: a freshly opened second window's connector **connected 3 s after launch but could
    not name its project** (`projectName` omitted, reachable only by `--instance`) until its page
    was evaluated again — after the daemon restart that same window came back as `project='test2'`.
    So on this host the second-window symptom is "online but anonymous", not "offline", which is a
    narrower failure than the 3.2.149 report and is why multi-window work should still name its
    target explicitly rather than trust a project hint.
23. **One box, two store views (0.2.3, fixed in 0.2.4).** `about()` resolved the config through
    `facade?.storage` — optional chaining, no facade created — while `storageLine()` used
    `host()`, which builds the facade on first use. Before anything else has run, the first read
    saw no store and the second saw it, so one box could say `token: NONE` beside `storage:
    readable (token=webcrypto, 64 characters)`. That contradiction is what §10.19's "half-write"
    was read from, and it was the wrong reading both times. 0.2.4 creates the facade before
    resolving anything, and a regression test installs a token and asserts the box reports it
    before any activation. Corollary worth keeping: **a diagnostic that reads the same thing twice
    through different paths is two diagnostics, and they can disagree.**
24. **`eda.sys_Storage` is shared by the editor, not scoped per project — and that was measured,
    not assumed.** Task 004f was originally specified as "one connector per project, so store a
    per-project pairing table and address actions by `--project`". DeepSeek's on-machine
    measurements overturned the premise: after a restart the connector connected with its
    **existing** token (`sys_Storage` had not been reset), and `revoke` did not disturb a live
    socket. The earlier "per-project isolation" reading came from a focused-page mix-up. So the
    per-project table, `connectors.json` and `AMBIGUOUS_TARGET` were **withdrawn before being
    built**. The single-connector model stood until **023** replaced it with the window hub (§3.5)
    — note what is *not* back: `--project` there is a routing hint matched against what each window
    reports about itself, not a per-project pairing record and not a second token store.
    What *does* reset the store is **sideloading a connector build** — and that, not project
    switching, is the only real cause of the `UNAUTHENTICATED` waves seen on 2026-09-14. §3.4
    turns that into a self-heal instead of a manual `bridge revoke`.
25. **The connector's startup path had a blind spot; it is now bounded and loud (004f item 3).**
    "Restart the editor and it does not connect, and nothing recovers it but another restart" has
    reproduced three times since 0.2.5. Two defects in `index.ts` can produce exactly that, and
    both were invisible: (a) `void bootstrapAtModuleLoad()` had **no `catch`**, so a rejection in
    the first connect attempt left the one-shot claim taken forever — `activate()`, the self-arm
    and `Reconnect` are all no-ops afterwards, with nothing in the log panel and nothing in
    `About…`; (b) when `eda` was not bound at module evaluation the bootstrap stood down for the
    life of that module instance. Since 0.4.1 the bootstrap catches, logs, **releases the claim**
    and retries on a bounded schedule (≈29 s total), recording every attempt. The retry is
    legitimate where 0.2.3's 1 s/4 s probes were not: those never ran because the bundle was not
    loaded at all, whereas a chain started at module evaluation is the one context measured to
    survive (004d: a 48-minute reconnect loop, 274 audited connects).
    **Acceptance passed 2026-09-16: 5/5 consecutive cold editor starts connected with zero
    clicks** (10–19 s each, one `hello ok` per start, and — the check that matters — **no
    `pairing`/`re-pairing` event in any of the five rounds**, so nothing was re-paired to get
    there). Reading "did it self-connect?" from `status: connected` alone is not enough: a single
    manual click looks the same. What distinguishes them is the audit shape — one socket
    dropping, exactly one `connect` arriving, and no pairing record.
26. **An ambient HTTP proxy breaks a loopback connect, and it looks like a dead daemon.**
    `websockets` 17 defaults `connect(..., proxy=True)`, which means "honour `HTTPS_PROXY` /
    `HTTP_PROXY` / `ALL_PROXY`" — and the daemon is on `127.0.0.1`, where a proxy can only be
    wrong. Measured 2026-09-16 with a proxy in the environment: `bridge status` dialled
    `ws://127.0.0.1:61190/eda`, the proxy answered `InvalidProxyStatus: proxy rejected
    connection: HTTP 502`, and the CLI reported "daemon not reachable" while the daemon was
    fine. `BridgeClient.open` now passes `proxy=None`; `tests/test_bridge_cli.py` pins it, and
    the rule generalises: a loopback destination never goes through a proxy.
27. **One editor profile, one extension record — and three consequences the multi-window
    operator has to know (030).** Measured on the machine 2026-09-24 (xianyuyijinban, updating with two windows
    open) and pinned by tests:
    - **Several windows share one IndexedDB record.** The connector bundle and its
      `config.version` live in `User_<teamUuid>_v6` (`connector/src/self-update.ts`), one record per
      editor profile, **not per window**. So `sys.self_update` in the second window reports
      `0.4.19 -> 0.4.19`: the record was already updated by the first. That is not an error and not
      a no-op either — the write is what schedules that page's `location.reload()`, so `--all`
      cannot skip it (§8) and says instead "N windows share this record, it changed once".
    - **A reload replaces the window's identity.** `INSTANCE_ID` is minted per module evaluation
      (`connector/src/index.ts`, `newInstanceId()`), so both the claimed instance id and the
      daemon's hub key change; the old id is dead the moment the page goes away. Anything written
      before the update ("update window `inst-…`") has to be re-read afterwards, and the
      verification can only bind "the window I wrote to" to "the new connection" through the
      table: its old identity **gone**, a connection that was not online before announcing the
      stored version. Reading "some window announces the stored version" was the pre-030 rule, and
      it let a *different* window of the same profile satisfy this one's `verified`.
    - **After a reload the window is anonymous until it answers something.** It greets the daemon
      before the editor API is ready, so the table has no `projectName` for it and `bridge status`
      prints it without a project. Measured 2026-09-24 on this machine, and the shape is worth
      knowing exactly: the reloaded window hello'd at **10:55:09**, `bridge call --project test`
      failed `PROJECT_NOT_CONNECTED` at **10:55:27** (the daemon had nothing to match the name
      against), **one** routed call by `--instance` at 10:55:38 refreshed its context — and
      `--project test` worked again from that moment on, with no further wait. So the escape hatch
      during the anonymous phase is the **instance id**, and project routing returns with the
      window's first answer; treat xianyuyijinban's "~4 minutes" as the worst case he saw, not as a timer to
      wait out. This is **not** a display bug and not a sign the window was lost (§10.27).

28. **A hung export means the target page was never activated — and 031/032/033 are the three
    halves of that one symptom (issue #5).** The measurements, in the order they were made:
    - **The export hangs when the page has never been activated (033, the cause).** Controlled
      comparison on xianyuyijinban's **3.2.149 + connector 0.4.21**, same window, same page, four minutes
      apart: 15:48:19 `export.render png page` with nothing opened first → TIMEOUT (30 s);
      15:50:00 `svg` the same way → **TIMEOUT too**; then `doc.open` the page (`activated: true`)
      → 15:54:02 `png` succeeded in **~2 s** (662229 bytes, magic checked). So the variable is
      *activation*, and it applies to png and svg alike. Two earlier readings are therefore
      **withdrawn**: "PNG hangs while SVG answers in the same second" rested on a single sample
      (2026-09-23 18:05:53's success came minutes after a checkup had opened that page — it was
      still warm), and "the host dislikes an argument" is the 2026-09-18 `.d.ts` trap, a real trap
      but not this symptom.
      One mechanism explains every historical observation: `boardwise checkup` never failed (its
      canvas stage opens every page before rendering it — that caller got it right by
      construction), and every bare `bridge call export.render` hung (nothing had focused the
      page). H1 ("it must be the active document") and H2 ("it must have been activated at least
      once") are not separated, and do not need to be: **since 0.4.22 the action activates the
      target page itself** — `scope=page` resolves `params.pageUuid` ?? the active document, calls
      `dmt_EditorControl.openDocument(uuid)`, and only then exports, reporting
      `activatedPageUuid`. An unresolvable active document, a throwing `openDocument`, or one that
      returns no tab id is an honest error and **no export is attempted** (with `doc.open`'s own
      diagnosis in `detail`). `scope=selection` / `scope=project` are untouched.
      **checkup is deliberately unchanged**: it opens each page itself, so it was never exposed to
      this. The 031 PNG→SVG fallback stays — it keeps a *timeout* from failing the whole canvas
      stage — but its premise is retracted: svg hangs the same way on an inactive page.
    - **The progress toast the export leaves behind (032).** Measured 2026-09-24: the render
      **succeeds** — `canvas-sch.png`, 664172 bytes on disk, no fallback, no error — and the editor
      still sits at 99% until a human closes the bar (another window: 326 KB, same shape). So the
      stuck toast is neither a timeout symptom nor a failure symptom: the ManufactureData pipeline
      opens a progress bar and never retires it, on both outcomes. **Since 0.4.21** `exportRender`
      wraps its export call in `try`/**`finally`** and schedules — 400 ms later, so the platform's
      own teardown is not raced — a best-effort `sys_LoadingAndProgressBar.destroyProgressBar()` +
      `destroyLoading()` (`@public`, idempotent, safe with no bar on screen; `typeof`-guarded and
      try/caught per call, so an older host or a refusing destroy cannot change the export's
      outcome). xianyuyijinban verified the disappearance on two independent samples — the 15:48 and 15:50
      timeouts above.
    - **A healthy connection cannot rule out a host fault.** Everything the bridge can read about
      itself (sockets, heartbeats, routing counters) describes the *channel*: a promise the host
      never settles produces the same "connected" picture as an idle editor. The only honest signal
      is the call's own timeout, which is why the action has one (and why 031's short leash exists).
    **Superseded guess:** the review-mark indicator markers were one early hypothesis for the
    trigger. The measured cause is page activation, and no batch since has needed the marker story.
    **Three steps, not one (034).** `openDocument(uuid)` opens a **tab**; `activateDocument(tabId)` is what brings the document to the front, and its argument is the **tab id**, not the uuid; `getCurrentDocumentInfo()` is the readback that confirms it (`matchesRequest`). 0.4.22 performed only the first — its 149 acceptance failed (a bare `export.render` still timed out twice with 0.4.22 running, and succeeded in 2 s right after a `doc.open`). Since **0.4.23** the export calls the `doc.open` handler itself (one implementation, so the two cannot drift) and refuses to export unless activation returned true **and** the readback matches; the answer carries `activatedPageUuid` + `activated: true`. H1/H2 is settled: **activate before every export**, not once per page load.

29. **The daemon does not change version when the CLI does, and it never will by itself
    (187c).** `boardwise bridge start` runs a **long-lived process** that imports
    `bridge.protocol.ACTIONS` once, at load: the action catalogue, the error codes and the
    routing rules are all constants of that process. Install a new boardwise (or check out a
    new revision) while a daemon is running and the CLI keeps talking to the **old** table —
    a new action answers `UNKNOWN_ACTION`, an action whose behaviour was fixed goes on
    behaving the old way, and an error code keeps a meaning the new build retired. Measured
    2026-10-16 during the 0.5.13 release test: `boardwise doctor` named the mismatch, and
    nothing else did, so the everyday commands (`bridge call`, `parts add --resolve`, the draw
    chain) had no way to say why a documented action was unknown.
    - **What is done instead of restarting anything.** The daemon's own version travels on the
      `hello` ack (`version`, §3.3), the handshake every bridge command already performs, and
      `bridge/client.py` compares it with the CLI's `boardwise.__version__`: a mismatch — **or a
      daemon that reports no version at all**, which is the same finding, since the field is what
      this build added — prints one WARN on **stderr**, once per process, pointing at
      `boardwise bridge start`.
    - **Why the fix is not automatic.** Restarting the daemon closes every online connector's
      socket, and in EasyEDA it is the *window* that decides when to come back (the 151 s
      measured for a backgrounded window, §10.1). That is a real-machine action with a visible
      cost, so it stays the operator's — the command names it and stops. `boardwise doctor`'s
      own version check (069c) is unchanged: this is the same fact, said on the path the other
      commands take.

## 十一、原 §12 历史验证台账（原第 1962–2088 行）

> 逐行验证表、旧测试数量与“五项未自动化声明”的历史详述；现行正文保留分组索引与五项声明的当前口径。

### 原第 1962–2088 行原文

### 12. How the claims here were verified

| Claim | How |
|---|---|
| Envelope, routing, error codes, role guard, audit | `tests/test_bridge.py`, real WebSocket on `127.0.0.1:0` |
| CLI exit codes (`0`/`1`/`2`), token creation, audit trail | `tests/test_bridge_cli.py` — a real `bridge start` subprocess on a free port, no EasyEDA needed |
| Daemon ignores request path and query string | Probe: `/`, `/eda`, `/a/b?foo=1` all completed a `ping` handshake |
| Both sides classify a frame the same way | `frame_kind` / `frameKind` asserted against the same three shapes on each side (`tests/test_bridge.py`, `connector/tests/protocol.test.mjs`) |
| The daemon speaks first | `test_daemon_speaks_first_with_a_banner` — a raw socket receives `{"event":"banner",…}` before sending anything |
| The banner is an event and carries no secret | `test_banner_frame_is_an_event_and_carries_no_secret` — no `id`, no token, `frame_kind == "event"` |
| A banner *alone* triggers `hello` | `connector/tests/transport.test.mjs` — a banner is injected with **no** `socket.connect()` call, and `hello` must be sent |
| A banner is answered with `hello`, never with an error | `connector/tests/transport.test.mjs` — the reply is the `hello` request, not `BAD_REQUEST` |
| `hello` is sent exactly once per attempt | `connector/tests/transport.test.mjs` — both triggers (callback *and* banner) fire; one `hello` total |
| The heartbeat starts after `hello`, not on the callback | `connector/tests/transport.test.mjs` |
| Silence is hung up on and audited | `test_a_silent_connection_is_hung_up_and_audited` — `HELLO_TIMEOUT` monkeypatched to 0.5 s |
| Every socket end is audited, even a pre-hello drop | `test_raw_connection_and_disconnection_are_audited` — a bare socket that never says `hello` still yields a `connect` (with `peer`) and a `disconnect` record |
| `boardwise bridge --help` lists the real catalogue | `test_bridge_help_renders_the_action_catalogue` — renders `ACTIONS`, so help cannot drift from routing |
| The focused document is read from one call, by both actions (004f) | `connector/tests/actions.test.mjs` — with a schematic page in front and a tab tree carrying no `documentType`, `document.current` must name that page's uuid and `doc.list` must agree; a fallback is asserted to be marked `heuristic: true` |
| `hello` carries the connector's build, and an old one is not refused | `connector/tests/transport.test.mjs` (field present / absent in the frame) and `tests/test_bridge.py` — the audit record's `client` ends with `connector=0.4.1`, or with `(version unknown)` when the field is missing |
| An unattached pairing may be re-taken, an attached one may not (004f) | `tests/test_bridge.py` — `test_a_new_token_re_pairs_when_nothing_is_attached` (audited as `re-pairing`, with the fingerprint it replaced) and `test_a_live_connector_is_not_displaced_by_a_new_token` |
| A bootstrap that throws is loud, and does not hold the claim (004f) | `connector/tests/wiring.test.mjs` — an injected throwing `sys_Storage` must log `bootstrap FAILED: …` and a later `activate()` must still be able to connect; a stand-down retries once the host appears |
| `requestFrame` byte shape | Asserted on both sides (`tests/test_bridge.py`, `connector/tests/transport.test.mjs`) |
| `ActionError` survives a bundle boundary | `connector/tests/transport.test.mjs` — a foreign, structurally-valid error keeps its code instead of becoming `INTERNAL` |
| Reconnect after missed heartbeats | `connector/tests/transport.test.mjs`, polling for the condition rather than sleeping |
| `.eext` is a well-formed ZIP of the current build | `connector/tests/package.test.mjs` — parses the central directory and inflates every entry; CRC and size checked against the file on disk |
| `eda.sys_WebSocket` signature (no `onClose`) | `@jlceda/pro-api-types@0.4.25` type definitions — `register(...)` returns `void` |
| The connect callback is unreliable, and the reference works around it | Read from the extracted `easyeda-agent-connector.eext`: `register(id, \`ws://127.0.0.1:${port}/eda\`, onMessage, () => {})` — a deliberately **empty** 4th argument, with the handshake triggered by the inbound `{type:"handshake"}` frame inside `onMessage` |
| `eda.sys_Log.add` is the editor's log panel, and the reference uses it for diagnostics | Same source: its `diag()` helper is `eda.sys_Log.add(\`[easyeda-agent] ${msg}\`)`, called on every register/retry decision |
| The `.eext` layout | Unzipped the reference: root `extension.json` + `dist/index.js`, manifest using `entry: "./dist/index"`, `engines.eda: "~3.2.0"`, `activationEvents.onStartupFinished`, `headerMenus` — the same spellings ours uses |
| `globalThis.eda` is `undefined` in the extension host while bare `eda` resolves | **On the machine, 2026-09-13**, via the editor's own script console: `tools/probe1-surface.js` returns `edaType: 'object'` but `globalType: 'undefined'`, `same: false`; `tools/probe2-register.js` then called `eda.sys_WebSocket.register` from that scope and a real TCP connection reached the daemon (audit: `connect` from `127.0.0.1:54048` at 02:20:53, closed 3.4 s later by the probe) |
| A failed socket lookup was silent | Read from the 0.1.1 `.eext`: its `Transport` getter was `this.options.socket ?? globalThis.eda?.sys_WebSocket` while `buildTransport` passed no `socket` — so `socket` was always `undefined` and `connect()` returned into `scheduleReconnect('eda.sys_WebSocket is unavailable')` without ever calling `register`. 0.1.2 passes the socket explicitly; 0.2.0 removed the fallback entirely and made the wiring testable (§10.10, now closed) |
| Rectangle markers take `left/right/top/bottom`, not the line/arc fields | `@jlceda/pro-api-types` `IDMT_IndicatorMarkerShape`, confirmed on the machine: 0.1.2 sent `startX/startY/endX/endY`, the editor returned `true` and rendered **nothing**; 0.1.3 with the correct fields drew the box. Guard: `connector/tests/actions.test.mjs` asserts the exact key set |
| `canvas.highlight` end-to-end | **Human-confirmed 2026-09-13**: `boardwise bridge highlight <U1 primitiveId> --zoom` through our own daemon + 0.1.3 connector zoomed the canvas to U1 and drew the red rectangle; `--clear` removed it. Note: markers live on the interactive overlay, so exported screenshots are expected to be byte-identical with and without markers |
| `hello` from the editor reaches the daemon | **On the machine, 2026-09-13** (0.1.2/0.1.3): audit log shows `hello role=connector ok=true client="boardwise-connector/3.2.149.88089769"` followed by `ping` heartbeats |
| The first connector pairs, later ones must match | `test_first_connector_is_paired_and_remembered`, `test_a_paired_connector_pairs_only_once`, `test_hello_rejects_bad_token` — plus the CLI-level `test_a_connector_pairs_itself_and_then_only_that_token_is_accepted`, which pairs over a real socket against a real `bridge start` subprocess and then gets refused |
| An empty or missing token never pairs | `test_an_empty_token_never_pairs` (parametrised `""`/`null`) — refused, nothing written, no `pairing` record |
| A version-mismatched connector is never paired | `test_version_mismatch_never_pairs` — the version check runs before the record is written |
| The two roles keep two secrets | `test_pairing_a_connector_does_not_touch_the_cli_token` — the connector's token is refused as `cli`, the CLI's token is refused as `connector`, and `cli` still works |
| `revoke` forgets the pairing and the next connector re-pairs | `test_revoke_forgets_the_pairing_and_the_next_connector_re_pairs`, `test_revoke_without_a_pairing_is_a_no_op`, and `test_revoke_is_a_local_command_and_needs_no_daemon` (the CLI runs with nothing listening) |
| A token never reaches the audit log, the console or About… | `test_the_token_itself_never_reaches_the_audit_log` greps every audit line for the token *and* for its first 8 characters; `connector/tests/wiring.test.mjs` asserts the About box and log panel hold the fingerprint and not the token; the CLI test asserts `status` prints the fingerprint only |
| `connect` records `Origin` / `User-Agent`, absent → `null` | `test_connect_audit_records_origin_and_user_agent`, `test_a_missing_origin_is_recorded_as_null` |
| `check_origin` currently allows everything | `test_check_origin_allows_everything_for_now` — written as an assertion so 004d cannot inherit "always allow" without deleting it on purpose |
| The pairing-write gate admits the editor's measured Origin, and nothing near it | `test_the_editor_origin_pairs_on_first_use` (a first pairing with `Origin: https://client` writes the token and audits `pairing`), `test_the_editor_origin_re_pairs_over_a_pairing_nobody_is_using` (replaces the record and audits `re-pairing` with the fingerprint it superseded), `test_lookalike_origins_are_still_web_pages` (13 spellings: wrong scheme, an explicit port, a path and a bare trailing slash, userinfo, query, fragment, `client.evil.example`, a trailing dot), and `test_a_lookalike_origin_cannot_pair_over_the_wire` (`https://client.evil.example` on a real handshake leaves no pairing file). The earlier refusals stand: `test_a_web_page_cannot_pair_itself_before_the_editor_attaches`, `test_a_web_page_cannot_re_pair_over_a_pairing_nobody_is_using` |
| The extension wires the editor's socket into the transport | `connector/tests/wiring.test.mjs` — with an injected facade: `activate()` registers the socket, a banner produces a `hello` carrying a generated 64-hex token, and the token is persisted |
| Every authenticated window is registered, none refused (023) | `test_every_window_that_authenticates_is_registered` (two windows, one shared token, both `ok`, both in `ping`), `test_two_live_sockets_claiming_one_instance_id_both_stay_visible` (the second under `inst-…~2`), and `test_the_refusal_machinery_is_gone_and_its_code_is_retired` (`refuse_if_held`, `RejectionNotice`, `active_instance`, `recent_rejections`, `on_rejection` all gone; no `connector_rejected` record is written) |
| A project hint reaches exactly the window that has it, and only it | `test_a_project_hint_routes_to_the_window_that_has_it` — by name *and* by uuid; each fake window records what it received, and the other receives nothing. `test_call_project_hint_reaches_that_window_from_the_cli` drives the same thing through a real `bridge call --project` subprocess against a real daemon |
| An instance hint reaches exactly the window that claimed it (023 follow-up) | `test_an_instance_hint_reaches_that_window_without_any_project` — two windows that can name **no** project (the restarted-editor state), where the project hint is refused and the instance hint still lands on one socket and not the other; `test_an_instance_hint_wins_over_a_project_hint`; `test_an_instance_hint_that_matches_no_window_lists_the_online_ones` (the message, verbatim); `test_an_instance_hint_names_one_of_two_connections_sharing_an_id` (the `~2` key is addressable); and `test_call_instance_hint_reaches_that_window_from_the_cli`, which drives the flag through a real CLI subprocess |
| Routing refuses rather than guesses | `test_a_hint_that_matches_no_window_lists_the_online_ones` (`PROJECT_NOT_CONNECTED`, exact message including `projectName (instanceId)` per window), `test_a_hint_that_matches_two_windows_is_ambiguous` (`PROJECT_AMBIGUOUS`, nothing forwarded), `test_several_windows_and_no_hint_are_refused_not_guessed` (`WINDOW_UNSPECIFIED`), `test_a_single_window_needs_no_hint` (the pre-023 path, unchanged) |
| A window's context is live, not frozen at the handshake | `test_a_response_context_moves_where_that_window_routes` — a window that answers while showing another project is found under the new name/uuid and **no longer** under the old one; `test_a_context_that_could_not_be_read_never_erases_what_is_known` (nulls, empty strings, unknown keys and non-objects change nothing) |
| Disconnect removes the window, and only that one | `test_ping_drops_a_window_as_soon_as_its_socket_closes` — the remaining window is still routable, the closed one's project becomes `PROJECT_NOT_CONNECTED`, and its `disconnect` record carries the project and page it was last known to have. `test_a_dead_socket_is_displaced_without_a_fuss` covers the reload (`tookOverFrom`, no duplicate) |
| Writes serialise per window; other windows run in parallel | `test_writes_to_one_window_serialise_while_other_windows_run_in_parallel` (wall-clock spans from a fake connector), `test_a_read_does_not_take_the_write_lock` |
| A response is accepted only from the window that was asked | `test_a_response_from_another_window_does_not_answer_the_call` |
| `bridge status` shows every window | `test_status_lines_render_the_window_table`, `test_status_lines_map_every_online_window_to_its_project`, `test_status_lines_say_nothing_about_projects_nobody_named`, and the CLI-level `test_status_lists_every_connected_window` / `test_status_maps_every_window_to_its_project` against a real daemon process |
| The whole production path runs in CI | Same file, via `__setFacadeForTests` — this is the gap that let `globalThis.eda` ship twice (§10.10) |
| Only one module touches the host `eda` global | `connector/tests/source-guard.test.mjs` — reads `src/*.ts`, ignores comments and string literals, and allows `eda.` only in `facade.ts`; a companion test fails if the facade stops referencing `eda` |
| `Set token…` is gone and the menus all resolve | `connector/tests/wiring.test.mjs` — parses `extension.json`, asserts every `registerFn` is exported and that `setToken` is not among them |
| Only one module touches the ambient `crypto` global | `connector/tests/source-guard.test.mjs` — the *same rule for the second host global*: `crypto.` is allowed only in `random.ts` and `globalThis.crypto` is forbidden everywhere, plus a companion test that fails if `random.ts` stops reading the global or stops reporting a source |
| A host without Web Crypto still connects, and says what it used | `connector/tests/random.test.mjs` (unit: absent / no `getRandomValues` / throwing / nothing usable at all) and `connector/tests/wiring.test.mjs` (end-to-end with an injected crypto-less host: the token is still 64 hex, `math:<hex>` is persisted, the log warns, `About…` names `Math.random` and still never prints the token) |
| `About…` explains *why* it has no token | `connector/tests/wiring.test.mjs` — a host with neither source reports `crypto=unavailable`, in the log panel and in the box |
| A `typeof` probe is not evidence a function works | `connector/tests/random.test.mjs` — the description is produced by *calling* `getRandomValues` (asserted with a call counter) and a function that throws is reported as `crypto=getRandomValues threw TypeError`, not `crypto=ok` |
| `About…` says whether `activate()` ever ran, and a failed one is never silent | `connector/tests/wiring.test.mjs` — `NEVER RAN` before activation, `<time> ok` after, and an injected throwing `sys_Storage` yields `activate FAILED: …` in the log panel, a toast, and `FAILED` plus the cause in the box |
| A refused token write is reported, not swallowed | `connector/tests/config.test.mjs` — `setExtensionUserConfig` resolving `false` still yields a usable token *and* a `tokenNote` saying it was refused |
| The token is stored under exactly one key, never a pair | `connector/tests/wiring.test.mjs` — the fake store records every key written and the assertion is `['token']`, so reintroducing a second key (the 0.2.1/0.2.2 partial-write bug, §10.19) fails the suite; `connector/tests/config.test.mjs` asserts the stored value is self-describing (`webcrypto:<hex>` / `math:<hex>`) |
| A 0.2.2 bare-hex token still pairs after the upgrade | `connector/tests/config.test.mjs` — `ensureConnectorToken` reads a plain 64-hex value and reuses it rather than regenerating, so upgrading does not force `bridge revoke` |
| `About…`'s `storage:` line summarises without disclosing | `connector/tests/config.test.mjs` — `describeStoredToken` over `unset` / `webcrypto:<hex>` / `math:<hex>` / legacy, asserting the summary never contains the value |
| The extension connects even when the editor never calls `activate()` | `connector/tests/wiring.test.mjs` — with an injected facade and **no** `activate()` call, the module bootstrap registers the socket and answers the banner; since 0.2.5 this is the primary path, started at module evaluation (the one window the host measurably keeps alive, §10.20) |
| Re-evaluating the bundle cannot open a second socket | `connector/tests/wiring.test.mjs` — the bootstrap run twice leaves exactly one registration (the claim gate); across copies the deterministic first socket id (`boardwise-1`) turns a re-registration into a no-op on the editor side |
| The self-arm and `activate()` cannot both open a socket | `connector/tests/wiring.test.mjs` — `activate()` then the self-arm leaves exactly one registration (the shared one-shot guard); the self-arm is a no-op with no editor present, which is the Node path |
| `About…`'s `token:` and `storage:` lines describe the same store | `connector/tests/wiring.test.mjs` — a token is installed and `about()` runs before anything else: the box reports `token: storage, 64 characters` and never `NONE` (the 0.2.3 regression, §10.21) |
| A menu click arms the connection | `connector/tests/wiring.test.mjs` — `about()` alone leaves exactly one registration; the in-flight arm is awaited through the test seam, not slept on |
| A missed self-arm probe is recorded, not swallowed | `connector/tests/wiring.test.mjs` — a probe told the editor is absent logs `self-arm …: editor global not reachable` and the box carries it (`self-arm: …`), so "probes ran and missed" is distinguishable from "nothing ran" |
| The arm stands down instead of claiming a connection it did not make | `connector/tests/wiring.test.mjs` — with auto-connect off the arm records `arm stood down`, never says `self-connected`, releases its claim, and a second arm after re-enabling connects |
| A manual connect claims the attempt | `connector/tests/wiring.test.mjs` — `reconnect()` followed by the self-arm leaves exactly one registration |
| ~~`crypto` is not reachable from an extension realm~~ | **Withdrawn.** This was 0.2.1's diagnosis of `token: NONE`, and 0.2.1's own `About…` disproved it by reporting `crypto=ok`. Recorded here rather than deleted: the error is instructive (§10.14). `tools/probe3-crypto.js` still measures a given editor, and as of 0.2.2 it reports *usability*, not mere presence |
| `export.fab` sends the preset's arguments, position for position | `connector/tests/actions012b.test.mjs` — the fake host records every call and the assertions are positional: `('fab_gerber.zip', false, 'mm', {4,5}, {drillTable: true, …}, undefined, undefined)`, P&P `('fab_pick_and_place.csv','csv','mm')`, and a BOM whose 15 `columns` are told to the host as **two disjoint lists** — the counting columns as `statistics` (2) and the attributes as `property` (13) — with the test asserting their union is exactly those 15 and that neither repeats the other. The BOM's `filterOptions` is one **exclusion** rule (`'Add into BOM': 'no'`), and the name it carries has no suffix because the host appends it |
| The BOM's columns go to the host as two disjoint lists, not as one list twice | **Measured on 3.2.186, 2026-09-21** (`outputs/013_p3_evidence/`, `outputs/013_fab_bishe3/`): the host builds its table from `statistics + property` and does not deduplicate, so a column named in both arrives twice — the preset's `No.`/`Quantity` in both places gave a **17-column header for a 15-column preset** (`序号`…`Number`, `数量`…`Quantity`). The two arguments are not interchangeable either: only `statistics` entries pass through `hne`, which rewrites `No.` into the `Number` column its BOM engine numbers, so dropping `statistics` makes the column check refuse the call and return **no file at all** (`api.js` `getBomFile`: `p.includes(m.property) … else return`). The counting columns therefore stay in `statistics` alone and `property` is derived as the columns minus those two; the header comes back with exactly 15 |
| The BOM's filter rule is an exclusion rule, and the names arrive with the right suffixes | **Measured on 3.2.186, 2026-09-21** (`outputs/013_p3_evidence/`): the host's own `api.js` maps `filterOptions` onto `filterRules` (`mne`/`gne`) and its BOM builder drops a row when the rule matches (`pro-sch` `attrsGroup2` → `verify`), so `includeValue: 'yes'` dropped all 122 parts (`outputs/013_fab_bishe/fab_bom.csv` = 152 B of header only) while `'no'` keeps them; the preset now sends `'no'`. `api.js` also names the files: gerber/P&P are `new File([data], <the name we sent>)` while the BOM is `fileName + '.' + fileType`, which is why only the first two carry suffixes and `fab_bom.csv` does not become `fab_bom.csv.csv` |
| The fab bundle lands as files, and a partial bundle is not a success | `tests/test_fab_export.py` — the writer decodes, writes and re-`stat`s every file, refuses a name that is not one path segment, reports a byte-count disagreement, and the CLI exits 1 for a partial bundle / 2 with no daemon |
| **`export.fab` and `lib.recommend` have run against EasyEDA (013, 2026-09-21)** | Their contracts are pinned (39 mock tests + 14 pytest cases). **`lib_Device.searchByProperties` on 3.2.186 is settled (013 F4, on-machine matrix `outputs/013_f4_probes_real.json`)**: the method is callable and it filters — but only on the keys that host actually indexes. `{supplierId:"C8678"}` returns exactly that one device (a bogus C-number returns none), `{partNumber:"SS34"}` / `{partCode:"C8678"}` / `{value:"SS34"}` are applied as filters and match nothing (they answer `[]`, not the unfiltered page), `{name:…}` / `{footprintName:…}` are ignored outright (they answer the library's default page of ten, same as `{}` and as an unknown key). Call shape is *not* the cause: the argument count (1 vs 6, with and without `libraryUuid`) changes nothing, and `lib_Device.search` reports the same arity (4) as `searchByProperties` while hitting every time. So the earlier "declaration present, runtime empty" reading was wrong — unlike `getPngFile` (declared v3.2.183, absent at runtime) and `createNetLabel` (**ADD since EDA v4**, never settles), this method works; **the key choice was wrong**. `lib.recommend`'s `exact` rung therefore sends `{supplierId: <LCSC code>}` (falls back to not-called when the part has no LCSC code), the `properties` rung is kept as declared and reports in `notes` that it cannot match on this host, and the keyword rung carries the rest. **`export.fab` is settled too** (013 batch②): the gerber is a real zip, the 15 BOM columns come back verbatim, the empty BOM was the filter rule (see the row above), and the file names now match `getting-started` — see `outputs/013_fab_bishe2/` and `outputs/012v2_s6_s7_offline.txt` |
| `review.mark` draws one rectangle per resolved ref, and returns the text the API cannot draw | `connector/tests/actions012c.test.mjs` — the fake host records the single marker call and the assertions are positional/exact: `left/right/top/bottom` around `getState_X/Y`, colour, line width 2, zoom flag; `marked[k-1]` is marker `k` and carries `ruleId`/`severity`/`text` |
| A review pass survives a host that cannot draw it | Same file — `markers: false`, a missing `generateIndicatorMarkers` and a `false` answer all yield `mode: 'list'` with the coordinates and a reason, while `PAGE_MISMATCH`, a non-schematic focused document, an unreadable page, `focus` out of range and `clear` without `removeIndicatorMarkers` stay thrown errors |
| `clear` with nothing open is already done, not refused | Same file — with the host answering its placeholder uuid for "nothing is focused", `clear: true` returns `cleared: true` and the note "no active canvas — nothing to remove" (with the raw reading appended) and never calls `removeIndicatorMarkers`; a canvas that is open and answers `false` still reports `cleared: false` |
| A findings report can be turned into marks without a rule change | `tests/test_review_mark_cli.py` — `render_json` gains per-finding `refs` (derived from evidence, allow-listed so `AMS1117`/`SS34`/`CH340G` are not mistaken for designators), the CLI reads a path / `-` / a JSON literal, and one mark per ref is sent in finding order |
| `boardwise doctor` diagnoses a disconnected installation instead of crashing on it | `tests/test_doctor.py` — `run_doctor` is pure, so no daemon, no connector, an old editor, a stale bundle and an unreadable project are all exercised as data; the CLI-level case (nothing listening) asserts exit 1 and one fix per failing line |
| The daemon reports its own version, so a stale daemon is diagnosable | `tests/test_bridge.py::test_daemon_owned_ping_reports_connector_state` asserts `ping.version == boardwise.__version__`; doctor compares it with the running install and fails with "restart the daemon" on a mismatch |
| **`review.mark` and `boardwise doctor` have run against EasyEDA (013 batch②, 2026-09-21)** | Their contracts are pinned (30 connector mock tests + 48 pytest cases). Machine facts so far: `generateIndicatorMarkers` **accepts** the rectangles (accepted 9/9 on the 毕设板 page) but whether they are *visible* is only partly confirmed — one A/B screenshot pair shows box-shaped geometry, another shows none, and the view moved under a human hand throughout (`outputs/013_p2_findings.txt` §八); `removeIndicatorMarkers` answered `true` once and `false` once in the same session, the `false` with no canvas focused (hence the口径 in the action table); `sys.probe` answers all five spot-checked methods, and `boardwise doctor` is 7/7 on the machine (`outputs/013_sys_probe_doctor.json`). See `outputs/012v2_s8_s9_offline.txt` |

Total: 1136 Python tests (~85 s) + 279 connector tests (~2 s). Everything except the `eda.*`
calls themselves is automated; §13 is what remains for a human with the editor open.

Five claims are **not** automated (four only reproducible by hand, one still open):

1. That the editor delivers the banner, so `hello` reaches the daemon — now **confirmed on the
   machine** (§12, 2026-09-13), but not reproducible in CI.
2. That `eda.sys_WebSocket` is reachable from the extension's scope — the *wiring* is tested now,
   and both known spellings of the old bug are forbidden by source guard, but "the editor really
   exposes it as we assume" can only be confirmed by connecting (and has been, §12).
3. **Whether the connector's token was ever *attempted* on the machine — settled.** 0.2.0/0.2.1
   showed `token: NONE` with `state: idle`; the first explanation ("no `crypto`") was disproved by
   0.2.1's own probe; the 0.2.2 `activation:` line then answered the remaining question with
   `NEVER RAN`. Kept in this list rather than deleted because the answer only arrived by asking
   the editor directly — the two candidate causes were indistinguishable from outside (§10.14).
4. **Whether the self-arm fires on the machine — settled by 0.2.5, accepted 2026-09-13 16:21.**
   The interim findings (0.2.3's traceless probes; 0.2.4's menu-click chain producing zero TCP)
   led to the module-bootstrap design, and the acceptance run closed it: full editor restart,
   zero clicks — audit shows `connect` (with `origin: "https://client"` and the editor's
   User-Agent, JLCEDAPro/3.2.186, Electron/41) → `pairing` (fingerprint `43b8e7a1`) → `hello
   ok=true`, then a steady 5-second heartbeat; `bridge status` says connected; `bridge screenshot`
   completed a real round trip. That audit line is also **004d's editor `Origin` sample** — the
   remaining sample (a deliberate browser-console connection) is what the whitelist still waits
   for. One nuance the run added: a menu click re-evaluates the bundle, and that fresh instance's
   `About…` shows `state: idle` because it cannot see the long-lived instance's connection —
   `bridge status` and the audit are the truth; and the re-evaluated bootstraps *did* reach TCP
   twice (same token, same id, harmless), so "menu contexts always die" is a tendency, not a law.
   (**Both symptoms closed in 0.4.13, without touching the fact underneath:** the box is now
   answered through the shared controller, so a menu click reports the owning runtime instead of
   its own empty copy, and it no longer arms a connection of its own — the observation that the
   editor re-evaluates the bundle per menu click is exactly what the shared runtime exists for.
   See §13 for the box's current shape.)
5. ~~What `Origin` / `User-Agent` the editor's socket actually sends~~ — **settled for the editor,
   half of the pair still missing.** The editor's socket sends `Origin: https://client` with a
   `JLCEDAPro/3.2.186` User-Agent: 0.2.5's acceptance run recorded it (§12 item 4) and 540 measured
   the same value again on the same build. That measurement is why the pairing-write gate can admit
   that one origin (§3.4). The deliberate **browser-console** sample is still the missing half, and
   it is what a general socket-level rule would need, so `check_origin` still returns `true` and
   004d owns it. The editor side is no longer "unmeasured" and must not be described that way.

## 十二、原 §13 旧版人工验收清单（原第 2089–2339 行）

> 包含 549 前“D. 让连接器自己配对”等已过时说明和旧 About… 诊断长表；现行 §13 已重写为当前 pair code 流程。

### 原第 2089–2339 行原文

### 13. Manual verification checklist

Requirements: EasyEDA Pro (engine `~3.2.0`), Node 22+, Python 3.10+ with `websockets`.

**A. Build the connector**

```bash
cd connector
npm install
npm run build      # dist/index.js (IIFE, global edaEsbuildExportName) + dist/esm/*.mjs
npm run package    # -> connector/boardwise-connector-0.4.10.eext (~40 kB)
npm test           # 279 tests, ~2 s
npm run typecheck  # tsc --noEmit
```

`dist/index.js` is the artifact the editor loads; the `edaEsbuildExportName` global is what the
official scaffolding expects. `dist/esm/` is built only so the tests can import the real modules
without an editor, and is deliberately **not** in the `.eext`.

**B. Sideload the extension**

1. EasyEDA Pro → extension manager → install from a local `.eext`, or point it at the
   `connector/` folder (manifest: `extension.json`, uuid `a08393abee5cbeb92f33e6cf2bf4b6a0`,
   entry `./dist/index`).
   The layout is not a guess: the working reference (`easyeda-agent-connector.eext`, which
   installs in the same editor) is a ZIP whose root holds `extension.json`, with the bundle at
   `dist/index.js`, and whose manifest uses the same field spellings we do — `entry: "./dist/index"`,
   `engines.eda: "~3.2.0"`, `activationEvents.onStartupFinished`, `headerMenus`. Our archive
   carries exactly the two entries that matter (`extension.json`, `dist/index.js`) and is verified
   to be a well-formed ZIP matching the current build (`connector/tests/package.test.mjs`). If a
   future editor build rejects it, install from the folder instead — the archive carries nothing
   the folder does not.
2. **Grant the extension "external interaction" permission.** Every `eda.*` call throws until
   this is granted; without it the connector registers nothing and the daemon sees no connector
   at all. This is the single most common setup failure.

**C. Start the daemon**

```bash
boardwise bridge start
# boardwise bridge: listening on 127.0.0.1:61190
#   token file: C:\Users\<you>\.boardwise\token           <- the CLI's secret
#   audit log:  C:\Users\<you>\.boardwise\audit
#   pairing:    C:\Users\<you>\.boardwise\connector-token <- written on first connector connect
#   waiting for the EasyEDA extension to connect (Ctrl-C to stop)
```

**D. Let the connector pair itself** (once)

There is nothing to paste. On its first connection the connector presents a token it generated
for itself, and the daemon — which has no paired connector yet — accepts it and remembers it
(§3.4). The daemon prints a line naming the fingerprint:

```
boardwise bridge: paired new connector (fingerprint 3f9a1c7e); if this was not you, run: boardwise bridge revoke
```

`About…` should then read `state: connected` and show the same fingerprint. It also says **where
the token came from** — `storage`, or `Math.random — NOT a CSPRNG` if Web Crypto was unusable
(§9). The token value itself never appears in the log panel, the audit log or `status` — only the
8-hex fingerprint does.

**Read the box top to bottom**; each line localises a failure one step further along:

```text
boardwise connector 0.4.13
activation: 21:04:36 ok            <- did the editor call us, and how did that go
lifecycle: moduleBootstrapObserved=yes activateObserved=yes evaluations=3
bootstrap: the bundle was evaluated 3× in this editor runtime; activate() was dispatched at 21:04:36
loaded: 21:04:29                   <- when the evaluation that owns this box was loaded
state: connected
storage: readable (token=webcrypto, 64 characters)
url: ws://127.0.0.1:61190/eda
token: storage, 64 characters (never displayed)
pairing: paired with the daemon (fingerprint 3f9a1c7e)
connector version: ok (the daemon accepts >= 0.4.10)
auto-connect: on
```

The two 024 lines answer the question the rest of the box cannot: `lifecycle:` reports
the module-scope bootstrap and the activation callback as counters (plus how many times the
editor has evaluated this bundle), and `bootstrap:` says the same thing in one sentence — the
pair separates "the host never loaded us" from "it loaded us and never called `activate()`".
Since 0.4.13 the box is answered through the controller that **owns** the connection, so these
are the owning evaluation's numbers and `loaded:` stays put across menu clicks, even though the
editor re-evaluates the bundle on every click (§12:4). Every time in the box is your local
clock; before 0.4.13 all of them were UTC, which reads eight hours early in Beijing.
**`connector version:` appears only when the daemon stated a minimum** (018 §B3) — with no
minimum there is no verdict to print.

**Read `activation:` first** — it is the line that resolves the oldest confusion:

| `activation:` | Meaning |
|---|---|
| `NEVER RAN — self-connected at <time>` | The editor never called `activate()`, and the self-arm (§10.20) connected anyway. The extension works; the editor's activation event did not fire. Expected after reloading the extension without restarting the editor |
| `NEVER RAN — …` | The editor never called `activate()` and nothing armed either. The `self-arm:` line at the bottom of the box says what the deferred probes found. Menus still work, which is what makes this look like a healthy extension. **Open `About…` once — that connects — and do a full editor restart for the clean state** |
| `NEVER RAN — self-arm FAILED at <time>: <error>` | Both paths failed. The cause is in this line *and* in the log panel |
| `<time> FAILED — <error>` | Activation ran and threw. The cause is in this line *and* in the log panel. This is the case that used to be completely invisible |
| `<time> ok` / `<time> running` | Activation happened; whatever is wrong is further down (log panel, `storage:`, `token:`) |

`loaded:` is when the evaluation that **owns this box** was loaded — the controller holding the
connection, since 0.4.13 the box is answered through it even when a menu click re-evaluated the
bundle, so this line stays put across clicks in one editor session. A *newer* value means the
runtime was rebuilt (a new editor session, a re-import, or a record this build could not reuse),
which is worth ruling out before anything else is blamed. Every time in the box — here and in
`activation:`/`bootstrap:`/`self-arm:` — is the reader's **local** clock; before 0.4.13 it was UTC,
which read eight hours early in Beijing (a correct `loaded: 11:50:21` beside a daemon log at
19:50:21 was the round trip that fixed it).

Then `storage:` and `token:`. `storage: readable (token=unset)` means nothing is stored;
`(token=webcrypto, 64 characters)` means a token is there, with the provenance it was created with
— a *summary*, never the value. `token: NONE — this editor cannot generate one (crypto=…)` means
nothing produced random bytes *and* nothing was stored; the parenthetical is the live diagnosis of
the realm. `storage: read FAILED — …` means `eda.sys_Storage` rejected the read, which makes every
token question moot — that is the failure the type declarations warn about for non-extension
contexts. **The two lines must always agree** — 0.2.3 could show `token: NONE` beside a stored
token, because the two lines read the store through different paths (§10.21); if you ever see
that shape again on ≥ 0.2.4, it is a new bug and worth a report.

**Opening `About…` arms the connection.** If activation never ran and the deferred probes found
nothing, the menu click itself connects — menus are the one entry point measured to work without
activation. The box you are looking at is the honest pre-arm snapshot; open it a second time to
see the live state. The `self-arm:` line at the bottom records what the deferred probes tried
(`+1s: editor global not reachable`, …), so "probes ran and missed" is distinguishable from
"nothing ran" — the distinction 0.2.3 could not make (§10.20).

If it reads `token: NONE … (crypto=unavailable)`, run `tools/probe3-crypto.js` in the editor's
script console and report what it returns.
To forget the pairing (e.g. before hand-off, or to lock an intruder out), run
`boardwise bridge revoke`. Nothing is trusted afresh afterwards (549): the record is gone, the
active authorisation grant is voided with it, and the next connector must be let in with
`boardwise bridge pair <CODE>` and the code its panel shows. The editor-side equivalent is
**boardwise → Re-pair on next connect**, which drops the connector's own stored token **and** its
pair code and mints both anew — so a re-pair always costs one `bridge pair`, and an ordinary
*Reconnect* is the move that needs nothing. The two commands are complementary, not alternatives:
`revoke` (daemon side) and re-pair (connector side) together are a clean slate.

**Check the editor log panel here.** The extension writes `[boardwise] …` lines to the editor's
own log panel (`eda.sys_Log`) as well as to the devtools console. They name the URL it dials,
where the token came from, and the reason for every reconnect — so a failure is diagnosable
from inside the editor, without opening devtools.

Read the lines in order; each one localises the failure further along the chain than the last:

| Line | What it proves |
|---|---|
| `connect: url=… token=storage autoConnect=…` | the module evaluated and resolved its config — since 0.2.5 this is the bootstrap's line, not `activate()`'s (it names the token *source*, never the token value) |
| `activate FAILED: <error>` | activation ran and threw — the reason the state never leaves `idle`. Nothing logged this before 0.2.2, which is why a failure here used to be invisible |
| `generated a token with Math.random — crypto=unavailable` | the first run on this host: there was no usable Web Crypto, so the fallback produced the token (§9). A remark, not an error |
| `register boardwise-1 -> ws://127.0.0.1:61190/eda` | the socket facade **was** reachable and `register` ran |
| `sent hello (triggered by daemon banner)` | a frame came back from the daemon — the socket is up end to end |
| `paired with the daemon, fingerprint 3f9a1c7e` | the daemon accepted the token and reports the fingerprint both sides now agree on |
| state becomes `connected` | the transport is live and ready for actions |

If the panel is empty, the extension never reached `activate()` — check the permission in B.2.
If it stops after `activate`, the facade was not reachable: see the `is unavailable` row in F.

Because the daemon speaks first, `sent hello (triggered by …)` should name `daemon banner`. If it
instead says `onConnected`, the editor's connect callback fired this time — also fine, but the
banner path is the one to trust.

**E. Verify end to end**

```bash
boardwise bridge status
# boardwise bridge: daemon up on 127.0.0.1:61190
#   connector: connected            <- exit 0; "not connected" exits 1
#   windows: 1 connected            <- 023: one block per online editor window
#   window: inst-… (connector 0.4.10)  [project /test (uuid-…)]
#     peer: 127.0.0.1:54048  connected: 2026-09-23 17:10:02  last seen: …  routed: 4
#     page: sch page-…
#   projects seen: /test (inst-…)
#   paired connector: 3f9a1c7e      <- the fingerprint the connector's About box should match

boardwise bridge revoke           # forget the pairing; the next connector pairs afresh

boardwise bridge screenshot shot.png --fit     # -> wrote shot.png
boardwise bridge highlight <uuid> --color "#FF0000"   # marker appears on the canvas
boardwise bridge highlight --clear                    # markers removed
```

Open the PNG and confirm it shows the board you have open — that is the proof the whole chain
(dial-out socket, handshake, routing, `eda.*`) works.

**E2. Verify with three or four windows open (023)**

Open EasyEDA on three different projects (each window connects independently — check
`bridge status` lists three `window:` blocks with three different projects), then:

```bash
boardwise bridge call --action doc.list --project test2        # exit 0, and the answer is test2's
boardwise bridge call --action doc.list --project <uuid>       # the same window, by uuid
boardwise bridge call --action doc.list --instance <windowKey> # the same thing by instance id
boardwise bridge call --action doc.list                        # exit 1, WINDOW_UNSPECIFIED,
                                                               # listing all three windows
boardwise bridge call --action doc.list --project no-such-one  # exit 1, PROJECT_NOT_CONNECTED,
                                                               # listing all three windows
boardwise bridge call --action doc.list --instance no-such-id  # exit 1, INSTANCE_STALE,
                                                               # listing all three windows
                                                               # (key + project + page)
boardwise bridge call --action sys.identity --project 反激辅助电源  # read-only, must name that project
```

Then switch the focused project inside one window and repeat `--project` for the **new** project: it
must route there without the window reconnecting (the context rides every response). For a write,
use `test` / `test2` only, and confirm the other windows' projects are untouched afterwards.

**E3. The restarted-editor case the instance hint exists for (023 follow-up)**

Restart EasyEDA with several projects open, then *immediately* run `bridge status`: the windows are
connected, but each may read as `[no project]` while the editor API is still coming up — the `hello`
arrives long before any project read can. In that state:

```bash
boardwise bridge call --action doc.list --project test2        # exit 1, PROJECT_NOT_CONNECTED —
                                                              # nothing to match against yet
boardwise bridge call --action doc.list --instance <windowKey> # exit 0: the instance id was in the
                                                              # hello, so it always routes
boardwise bridge update-connector --instance <windowKey> --yes # hot-update THAT window and read its
                                                              # version back from the hub
```

Then wait for the editor to finish loading and repeat `--project` for the same window: it routes
now, because the first response refreshed the context.

**F. When it does not work**

| Symptom | Look at |
|---|---|
| `status` says daemon not reachable, exit 2 | Since 157 a bridge command starts a daemon it cannot reach and waits for it, so exit 2 means **that failed too** — the command prints the tail of `~/.boardwise/log/daemon-<date>.log` above this message. `boardwise bridge start` in the foreground shows the same failure live. Then: wrong `--port` / `BOARDWISE_PORT`? `BOARDWISE_NO_AUTO_DAEMON=1` set? |
| `status` says connector not connected, exit 1 | Extension enabled? **External interaction granted?** → `About…` |
| Editor log panel shows no `[boardwise]` lines at all | Nothing ran — the extension is not enabled, or the permission in B.2 is missing. Note that with the self-arm (§10.20) the panel is written to even when `activate()` never fires, so "no lines at all" now means the bundle was never evaluated |
| `About…` says `NEVER RAN — self-connected at …` | Working as designed: the editor did not call `activate()`, and the self-arm covered it (§10.20). Nothing to fix, but it means the editor's activation event is not firing — a full restart is the clean state |
| `About…` says `NEVER RAN — self-arm FAILED at …` | Both lanes failed and the error is on the line; the log panel carries the same message |
| `About…` says `storage: readable (token=legacy format, …)` | A token written by 0.2.0–0.2.2, before provenance was recorded. Expected after the upgrade; it becomes `webcrypto`/`math` after the next re-pair (**Re-pair on next connect**) |
| `About…` says `storage: readable (token=unset)` and the token question never resolves | Nothing is stored, and the log panel says why (`refused to store`, or `storing the token threw`). The 0.2.3 shape — `token: NONE` beside a *stored* token — was a bug in the box, not the store (§10.21); on ≥ 0.2.4 the two lines cannot disagree |
| `About…` shows a `self-arm:` line with probe notes | The deferred probes ran and what each found is on the line (`+1s: editor global not reachable`, …). This is the answer 0.2.3 could not give: if the probes never left a note and nothing connected, the bundle was never evaluated; if they missed, the editor global was not bound when they fired — and opening `About…` connects anyway |
| `About…` says `token: NONE — this editor cannot generate one (…)` and the state never leaves `idle` | **Read `activation:` first.** If it says `NEVER RAN`, the editor never called `activate()`: do a full editor restart (menus keep working without activation, which is what makes this look healthy). If it says `FAILED — …`, the cause is right there. Only if it says `ok` does the parenthetical matter: nothing produced random bytes, so nothing was dialled — run `tools/probe3-crypto.js` and report what it returns |
| `About…` says `activation: <time> FAILED` | Activation threw and the log panel carries the same error. Before 0.2.2 this was silently swallowed |
| `About…` says `storage: read FAILED — …` | `eda.sys_Storage` rejected a read. The type declarations warn these methods throw outside a real extension context; every token question is downstream of this |
| `About…` says `Math.random — NOT a CSPRNG` | Working as designed: Web Crypto was unavailable and the fallback covered it (§9). Nothing to fix here — but the source is shown so you can decide |
| `About…` shows `handshaking` | The daemon refused the hello — the presented token does not match the paired one. `boardwise bridge revoke`, then reconnect |
| The connector loops `UNAUTHENTICATED` and nothing changed | A **stale daemon** is on the port: a long-running `bridge start` keeps the code it imported, so editing `src/` does not change what it enforces. A 0.2.0 daemon writes `origin` on every `connect` audit line — if today's `connect` lines have none, that daemon predates pairing and is still demanding the CLI token. Stop it, run `boardwise bridge start` again |
| `About…` fingerprint differs from `boardwise bridge status` | Something else paired first (or a stale pairing): `revoke` and reconnect, and check the audit log's `pairing` line |
| `About…` shows `connecting`, log names the URL | Daemon not listening on that port, or the URL was edited to a wrong path |
| Log repeats `eda.sys_WebSocket is unavailable` and never shows `register …` | The extension host never handed us the socket facade — this is §3.2 (a). Check that the code resolves the API from the extension's own scope (bare `eda`), **not** `globalThis.eda` |
| Log shows `register boardwise-N -> …` but no `sent hello` | `register` ran but nothing came back: the editor did not open the socket (permission, or the URL path) |
| Action returns `NO_CONNECTOR` | EasyEDA closed, or the extension stopped (menu → Reconnect) |
| Action returns `TIMEOUT` | Modal dialog / long render, or a half-open socket (§10) — try `screenshot` |
| Everything connects but reads look empty | Is the right document focused? `document.current` shows what the editor reports — `active: null` plus a note naming the host's uuid `"0"` means no document is focused (multi-window), so click the tab you meant and retry |

---

现行协议手册：[docs/bridge.md](../bridge.md)。
