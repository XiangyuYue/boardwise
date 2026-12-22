"""WebSocket daemon: the bridge's server side.

The daemon is the only listening socket in the system. It accepts two kinds of
client (see :mod:`boardwise.bridge.protocol`) and does four jobs:

1. **Authenticate** — every connection must open with ``hello``; anything else
   is closed immediately. The two roles use *different* secrets:
   ``cli`` presents ``~/.boardwise/token`` (written by ``bridge start``, copied
   by the user), while ``connector`` pairs once, on an explicit authorisation
   the CLI hands the daemon (below).
2. **Register** — every authenticated connector joins a **hub**: one entry per
   editor window, keyed by the instance id it claims, carrying its socket and
   what that window has told us about itself (project, page, build).
3. **Route** — daemon-owned actions (``hello``, ``ping``) are answered here;
   every other action is resolved to **one** window and forwarded there — by the
   caller's ``targetInstance`` hint (the window's own instance id, which is the
   only name that survives an editor which cannot yet read a project), else by
   its ``targetProject`` hint, else directly when only one window is connected.
   With several windows and no hint the daemon refuses with
   ``WINDOW_UNSPECIFIED`` and lists them, because picking one would be exactly
   the silent wrong-window write that 018 measured and 023 exists to end.
4. **Audit** — every request is appended to ``~/.boardwise/audit/<date>.jsonl``
   with role, action, duration, outcome and **which window answered it**.

**The hub (023).** Until 2026-09-22 this daemon held exactly one connector and
refused the second with ``CONNECTOR_ALREADY_ACTIVE``, because two windows taking
turns in a single slot is how writes landed in whichever project the winning
window had focused (018 §A). A hardware engineer opens three or four windows as
a matter of course, so the single slot was the wrong fix: contention is now
answered by *routing* instead of by exclusion. ``easyeda-agent``'s daemon is the
model — a ``windowID`` per connection, a live ``context`` refreshed on every
response, ``windowForProject`` to turn a project hint into a window, and a
per-window lock so two writes to the same window serialise while different
windows run in parallel.

The refusal code survives in :class:`boardwise.bridge.protocol.ErrorCodes` as a
retired name (it is read by connector builds in the field); nothing here raises
it any more. The safety property 018 wanted is kept differently and more
honestly: the second window is no longer *hidden*, it is a first-class row in
``bridge status``, a line in the audit log, and a routing target.

Security posture, stated plainly because it is the whole threat model:

- Binds ``127.0.0.1`` only. There is no code path that listens on a public
  interface.
- The CLI token is a 32-byte random secret in ``~/.boardwise/token``, mode 0600
  on POSIX. A connection without it is closed before it can ask for anything.
- The connector is *not* sandboxed: whatever ``eda.*`` exposes, an
  authenticated caller can reach. The token is the only gate, which is why the
  file is never logged or echoed.

**Connector pairing (explicit authorisation, 549).** An editor extension cannot
read ``~/.boardwise/token``, and making the user paste a 64-hex secret into a
dialog was the worst part of the v0 experience. So the connector generates its
*own* random token and the daemon stores it in ``~/.boardwise/connector-token``
— but only once a pairing has been **authorised**, and only that exact token is
honoured afterwards:

- a connector presenting the stored token is let straight through: whatever its
  ``Origin``, whether or not a grant is active, and whether or not a window is
  already attached (that is the "valid old pairing" case);
- anything else may only **write** the pairing record while an authorisation
  grant is active. The grant is created by the user, from the CLI: the
  connector shows a public 8-character pair code and
  ``boardwise bridge pair <CODE>`` hands that code to the daemon
  (``pair.authorize``, CLI role only). The grant lives in this process's memory
  alone — nothing is persisted, so a daemon restart drops it — and it is
  single-slot (a later authorisation replaces it), expires five minutes after it
  was minted, records the pairing fingerprint it was issued against, and counts
  wrong codes for the audit — a count, never a lockout: a wrong code does not
  destroy the grant, because anything that could void it is something an
  unauthenticated socket can trigger on demand, which would turn the guard into
  the attack;
- the connector presents that code in ``hello`` as ``pairCode``. A wrong code,
  an expired or consumed grant, a pairing record that changed since the
  authorisation (``bridge revoke``, or a pairing made in between), a connector
  that sent no code at all, and a stranger arriving while another window is
  attached are all refused with ``UNAUTHENTICATED``, carrying
  ``detail.pairCodeRequired: true`` and a machine-readable ``reason`` — and
  nothing else: the refusal detail is an allowlist (:meth:`BridgeDaemon._close`),
  so no fingerprint, attempt count or other internal state reaches a socket that
  never authenticated;
- the grant is consumed **after** the record is on disk, so a write that fails
  leaves it usable for the rest of its window;
- the ``hello`` ack answers ``pairCodeUsed``: true only for the handshake that
  actually wrote the record, false on the early return where a working pairing
  simply reconnected with its token. The connector mints its next public code on
  ``true`` — a code authorises exactly one write, so leaving the spent one on
  screen would leave a working authorisation lying around — and nothing rotates
  on ``false``, because nothing was spent.

``Origin`` no longer authorises anything (549). It used to be the only thing
standing between a page in the user's browser and the pairing record, which is
why the gate had to exempt the editor's own ``https://client`` — and that
exemption is exactly what refused a real editor reporting
``https://pro.lceda.cn`` (EDA 4.1.71). The grant replaces it: it can only be
minted over the CLI token, which no page holds, and it is what the write
requires regardless of who opened the socket.

That is the correct strength for this threat model, and the threat model is the
reason: the daemon is loopback-only, so what pairing has to resist is *another
local process or a web page* getting there first — not a process that can
already read the user's home directory, which has won regardless. The window is
therefore one explicit ``bridge pair`` the user runs, it is announced loudly on
the console, and it is one command to undo.

Run it with :func:`serve_forever`, or drive it in-process with
:func:`start_server` (used by the tests).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable

import websockets
from websockets.asyncio.server import ServerConnection, serve

from .. import __version__ as BOARDWISE_VERSION
from ..home import BoardwiseHomeError, boardwise_home as _shared_home
from .protocol import (
    HELLO_TIMEOUT,
    PROTOCOL_VERSION,
    ROLE_CLI,
    ROLE_CONNECTOR,
    Action,
    BridgeError,
    Connection,
    ErrorCodes,
    action_spec,
    banner_frame,
    context_of,
    decode_frame,
    error_frame,
    merge_context,
    request_frame,
    response_frame,
    timeout_for,
)

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "BOARDWISE_HOME",
    "boardwise_home",
    "AUDIT_PAIRING",
    "AUDIT_REVOKE",
    "AUDIT_REPAIRING",
    "AUDIT_PAIR_AUTHORIZE",
    "PAIR_GRANT_TTL",
    "PAIR_CODE_ALPHABET",
    "normalise_pair_code",
    "mask_pair_code",
    "PairGrant",
    "AUDIT_DRAW_PERSISTENCE",
    "AUDIT_PERSISTENCE_VERIFIED",
    "MIN_CONNECTOR_VERSION",
    "UNKNOWN_CONNECTOR_VERSION",
    "WINDOW_KEY_SEPARATOR",
    "client_with_version",
    "token_path",
    "connector_token_path",
    "audit_dir",
    "load_token",
    "ensure_token",
    "load_connector_token",
    "store_connector_token",
    "revoke_connector_token",
    "connector_fingerprint",
    "check_origin",
    "client_headers",
    "append_audit",
    "PairingNotice",
    "WindowConnection",
    "PendingCall",
    "window_listing",
    "status_lines",
    "BridgeDaemon",
    "start_server",
    "serve_forever",
    "resolve_port",
]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 61190

#: Audit record names for the pairing lifecycle. They are not wire actions and
#: therefore not in the action catalogue — they only ever appear in the log.
AUDIT_PAIRING = "pairing"
AUDIT_REVOKE = "revoke"
#: A connector that re-paired because its storage was reset (a sideload),
#: distinguished from a first-ever pairing because the two want different
#: reactions: the first is "check this is yours", the second is "yes, you just
#: reinstalled".
AUDIT_REPAIRING = "re-pairing"
#: The user authorised one pairing attempt (549). Separate from ``pairing`` /
#: ``re-pairing`` because it is the *permission*, not the result: the two are
#: written by different actors (CLI vs connector) and usually minutes apart, so
#: folding them would make "who let that connector in?" unanswerable.
AUDIT_PAIR_AUTHORIZE = "pair-authorize"

#: How long an explicit pairing authorisation stays usable, in seconds (549).
#: Five minutes is long enough to walk from the CLI to the editor and short
#: enough that a grant forgotten about is not a standing hole; the clock is
#: :func:`time.monotonic`, so a wall-clock jump neither extends nor shortens it.
PAIR_GRANT_TTL = 300.0

#: The characters the connector's pair code is built from: Crockford base32 —
#: the ten digits and the upper-case letters except ``I``, ``L``, ``O`` and
#: ``U``, which are the ones a human reads back wrong. ``pair.authorize``
#: validates against this list (549): the code is the *only* thing the user
#: types, so a typo that is not even a symbol of the alphabet is a refusal at
#: the CLI, where the user can still fix it — not a five-minute grant that
#: nothing can match. (Before the validation existed, ``>64`` was the whole
#: check, so ``bridge pair abcdefgh-xyz`` minted a grant no connector could
#: ever present.)
PAIR_CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

#: How long a pair code is, after normalisation. Fixed by the Connector's
#: generator (eight symbols, displayed ``XXXX-XXXX``); the daemon checks it
#: rather than trusting the wire, so a static grant can never be matched by a
#: prefix or by a longer string that happens to start with it.
PAIR_CODE_LENGTH = 8

#: What a human may type between the groups of a displayed ``XXXX-XXXX`` code.
#: Stripped by :func:`normalise_pair_code` before any comparison, so the daemon
#: and the person reading the editor screen cannot disagree about the same code.
#:
#: The *whitespace* half of this is deliberately not enumerated here (549 review):
#: the Connector folds its own input with the JS class ``[-_\s]``, and ``\s`` there
#: is Unicode whitespace — a code pasted out of a web page arrives with U+00A0
#: between the groups, and a 9-character "code" is refused while the connector
#: would have shown 8. So the predicate is :meth:`str.isspace`, which is Python's
#: Unicode whitespace, and this set keeps only the two characters that are not
#: whitespace at all.
_PAIR_CODE_SEPARATORS = frozenset("-_")

#: How far a `draw` run's write actually got, recorded by the CLI process
#: (M0-P0d). The daemon's own per-action records say `ok` and nothing about
#: persistence — an action can be `ok: true` while the page was never saved,
#: and `saved: true` never reached the log at all because the daemon does not
#: record action payloads (audit F, 2026-09-18). These two names are what make
#: the three states distinguishable in the log rather than only on stdout.
#: `draw.persistence` is written by every draw run; `persistence.verified` only
#: by a run that compared a page across a real close-and-reopen.
AUDIT_DRAW_PERSISTENCE = "draw.persistence"
AUDIT_PERSISTENCE_VERIFIED = "persistence.verified"

#: The audit record that said a connector was **turned away** because another
#: editor instance already held the bridge (018 §A). **Retired in 023**: nothing
#: is turned away any more, so this name has no writer. Kept — deliberately
#: outside ``__all__``, since it is no longer part of the live API — because a
#: reader grepping yesterday's logs for ``connector_rejected`` should be able to
#: find out here why the record stopped, instead of concluding the daemon broke.
AUDIT_CONNECTOR_REJECTED = "connector_rejected"

#: Oldest connector build this daemon works with, announced in the ``hello``
#: ack as ``minConnectorVersion`` so the extension can tell the user to update
#: instead of failing later, mysteriously (018 §A/§B). Equal to the shipped
#: connector version today, so nothing is refused *now*: the field exists so
#: that the day a protocol change makes an old bundle dangerous, the mismatch
#: arrives as a toast rather than as a stack trace.
MIN_CONNECTOR_VERSION = "0.4.10"

#: Separator between a window's instance id and the disambiguating counter the
#: hub appends when two **live** sockets claim the same id (023). ``inst-x~2``.
#: Chosen because it is not a character EasyEDA puts in an instance id, so a
#: suffixed key can never collide with a claimed one, and it reads as "the same
#: window, again" rather than as a different window.
WINDOW_KEY_SEPARATOR = "~"

#: Rendered in the audit log for a connector that does not announce its build.
#: Spelled out rather than left empty on purpose: an absent field is easy to
#: read as "the daemon forgot to record it", and the whole point of the field
#: is that a version question is answerable afterwards.
UNKNOWN_CONNECTOR_VERSION = "(version unknown)"

#: Home for token, audit log and future state, resolved **on every read**.
#:
#: 569-F-3: this used to be a module constant captured at import, while
#: ``core.config`` / ``resources`` read ``BOARDWISE_HOME`` on every call. One
#: process, two homes: settings under the new directory and the token, audit
#: log and daemon logs under the old one, with nothing saying so. The value now
#: comes from :func:`boardwise.home.boardwise_home` — the same reader the
#: settings file uses, at the package root since 598 so the bridge need not
#: import ``core`` — so every consumer agrees and a spelling that cannot mean
#: one thing (relative, trailing dot or space) is refused once, by name, in one
#: place. The name below survives for callers outside this tree; see
#: ``__getattr__``.
def boardwise_home() -> Path:
    """This call's boardwise home: ``BOARDWISE_HOME`` or ``~/.boardwise``."""
    return _shared_home()


def __getattr__(name: str) -> Any:
    """``BOARDWISE_HOME`` stays importable, but is resolved when read.

    The spelling ``from boardwise.bridge.daemon import BOARDWISE_HOME`` exists
    in the field (the manual, and the 569-F-3 repro), so removing the name would
    be a silent import error for them. A module-level constant would instead
    hand them the import-time home — precisely the bug this batch fixes. The PEP
    562 hook gives them a value that is right at the moment it is read; nothing
    in this module reads the name itself, so a shadowing assignment (a test
    pinning it with ``monkeypatch``) affects no production path.
    """
    if name == "BOARDWISE_HOME":
        return boardwise_home()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    """Keep ``BOARDWISE_HOME`` visible to ``dir()`` despite the dynamic lookup."""
    return sorted(set(globals()) | {"BOARDWISE_HOME"})

#: A screenshot is megabytes of base64; the 1 MiB default would reject it.
MAX_FRAME_BYTES = 32 * 1024 * 1024

AUDIT_FILE_TEMPLATE = "{date}.jsonl"


# --------------------------------------------------------------------------
# token & paths
# --------------------------------------------------------------------------


def token_path(home: Path | None = None) -> Path:
    return (home or boardwise_home()) / "token"


def connector_token_path(home: Path | None = None) -> Path:
    """The paired connector's token — deliberately a *different* file.

    Kept separate from :func:`token_path` so that pairing a connector can never
    change, weaken or leak the CLI's credential, and so that ``revoke`` has
    something precise to delete. The CLI flow is untouched by design.
    """
    return (home or boardwise_home()) / "connector-token"


def audit_dir(home: Path | None = None) -> Path:
    return (home or boardwise_home()) / "audit"


def resolve_port() -> int:
    """Port the daemon listens on: ``BOARDWISE_PORT`` or 61190."""
    raw = os.environ.get("BOARDWISE_PORT", "")
    try:
        return int(raw) if raw else DEFAULT_PORT
    except ValueError:
        return DEFAULT_PORT


def load_token(home: Path | None = None) -> str | None:
    """Return the stored token, or ``None`` when it was never created."""
    path = token_path(home)
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def _write_secret(path: Path, value: str) -> None:
    """Write a credential so that the old one either survives or is replaced.

    ``Path.write_text`` truncates first: a failure halfway through (a full disk,
    a quota, a scanner holding the file) leaves a *short* record behind, and for
    ``connector-token`` that means the paired connector's credential is gone —
    precisely the state 549 exists to make the user's decision rather than an
    accident. So the bytes go to a temporary file **in the same directory** (a
    different filesystem would make the rename a copy), are flushed, and only
    then replace the record with :func:`os.replace`, which is atomic on both
    POSIX and Windows. A write that fails leaves the old file byte-for-byte as
    it was, and the temp file is removed.

    0600 is applied to the *temporary* file, before it becomes the record, so
    the finished record is never briefly world-readable — and Windows, which
    maps the mode onto its read-only bit, keeps its own ACLs either way.
    """
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary = tempfile.mkstemp(
        dir=directory, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            try:
                os.chmod(temporary, 0o600)
            except OSError:  # POSIX-only; Windows silently keeps default ACLs
                pass
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def ensure_token(home: Path | None = None) -> str:
    """Return the token, creating it on first use.

    Created 0600 because it is the only thing standing between a local
    process and full editor control.
    """
    existing = load_token(home)
    if existing:
        return existing
    token = secrets.token_hex(32)
    _write_secret(token_path(home), token)
    return token


def load_connector_token(home: Path | None = None) -> str | None:
    """The paired connector's token, or ``None`` if no connector is paired.

    Read from disk on every use rather than cached: ``bridge revoke`` deletes
    the file from a *different* process while the daemon is running, and a
    cached copy would silently keep honouring a credential the user just
    revoked.
    """
    path = connector_token_path(home)
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def store_connector_token(token: str, home: Path | None = None) -> None:
    """Persist the first connector's token as the pairing record."""
    _write_secret(connector_token_path(home), token)


def revoke_connector_token(home: Path | None = None) -> str | None:
    """Delete the pairing record. Returns the fingerprint it had, if any.

    A reset rather than a lockout — there is no way to lock the user out of their
    own editor, which is why it is a plain command and not a confirmation
    dialog. Since 549 it is no longer enough on its own to get the editor back:
    a deleted record also **voids** any authorisation grant that was issued
    against the old one (the grant carries the fingerprint it was minted for),
    so the connector that follows needs its own ``bridge pair``.
    """
    path = connector_token_path(home)
    previous = load_connector_token(home)
    try:
        path.unlink()
    except OSError:
        return None
    return connector_fingerprint(previous) if previous else None


def client_with_version(client: str, connector_version: str | None) -> str:
    """The audit-log `client` string, carrying the connector's own build.

    `client` has always said who the editor is (`boardwise-connector/3.2.186`).
    Since 0.4.1 it also says which *connector* build that was, because the two
    drift apart: a sideload that does not take leaves the editor's version
    unchanged and the bundle a revision behind, and the audit log is the only
    place where that difference is visible after the fact.

    A connector that predates the field is **not** refused — it is recorded as
    ``(version unknown)``, which is honest about what we know instead of
    quietly looking like a modern build that forgot its name.
    """
    version = (connector_version or "").strip()
    return f"{client} connector={version or UNKNOWN_CONNECTOR_VERSION}"


def connector_fingerprint(token: str | None) -> str | None:
    """Short, stable, non-reversible id for a token: first 8 hex of SHA-256.

    This is the *only* representation of a token that may appear in a log, a
    status line or a console message. Eight hex characters are plenty to tell
    two tokens apart by eye and useless for recovering the 32-byte secret.
    """
    if not token:
        return None
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:8]


def normalise_pair_code(code: Any) -> str:
    """The one spelling of a pair code the daemon compares (549).

    The connector shows ``XXXX-XXXX``; a user typing it may add or drop the
    hyphen, the space, or use lower case. All of those are the same code, so
    they are folded here — once, in the one function every comparison goes
    through — rather than at each call site. Anything that is not a string
    normalises to the empty string, which never matches a grant: an absent code
    is a refusal, not a wildcard.

    Whitespace is *any* Unicode whitespace, not a hand-written list, because the
    Connector folds its own side with the JS class ``[-_\\s]`` (549 review): a code
    copied out of a web page or a chat window carries U+00A0 (or U+3000) between
    the groups, and a daemon that only knew ``" \\t\\n\\r"`` would count that as
    eight symbols plus one and refuse a code the editor had just displayed.
    ``str.isspace`` is Python's Unicode whitespace; the two non-whitespace
    separators stay in :data:`_PAIR_CODE_SEPARATORS`.
    """
    if not isinstance(code, str):
        return ""
    return "".join(
        char
        for char in code.upper()
        if char not in _PAIR_CODE_SEPARATORS and not char.isspace()
    )


def mask_pair_code(code: str) -> str:
    """The most of a pair code that may appear in an audit line (549).

    The code is public — it is shown in the editor's own UI — so this is not a
    secret being protected. It is masked anyway because the audit log outlives
    the five-minute window by years, and a full code in the log would let a
    reader who later finds an old grant line pair against a daemon that is still
    holding that grant. First two and last two characters are enough to match a
    log line against what the user read out.
    """
    if len(code) <= 4:
        return "*" * len(code)
    return f"{code[:2]}{'*' * (len(code) - 4)}{code[-2:]}"


@dataclass
class PairGrant:
    """One explicit permission to write the pairing record (549).

    Held in this daemon's memory and nowhere else: a restart must drop it (the
    user's next move is to run ``bridge pair`` again), and no file may survive
    as a standing authorisation.

    ``fingerprint`` is the pairing record **as it was when the user authorised**
    — ``None`` when nothing was paired yet. It is what makes the grant
    single-use against a *specific* state: revoke the pairing, or pair something
    in between, and the grant no longer describes the record it was issued for.
    ``failures`` counts wrong codes presented against this grant and is a
    **diagnostic only**: it goes into the audit line, and nothing is invalidated
    when it grows. A limit was tried and taken out again (549 red-team,
    2026-11-10): the counter cannot tell one peer from another — a port is free
    to change — so ten wrong codes could be spent by any unauthenticated socket,
    which turned the "guard" into a remote way to cancel the user's own
    authorisation. What actually bounds guessing is the grant's own shape: 8
    symbols over a 32-symbol alphabet, one code, one five-minute window, one
    pairing.
    """

    #: Normalised (see :func:`normalise_pair_code`) code the user authorised.
    code: str
    #: :func:`time.monotonic` deadline. Monotonic on purpose: a wall-clock jump
    #: (or a laptop suspending across a timezone change) must not stretch the
    #: window, and the audit's own ``ts`` is wall-clock for humans.
    expires_at: float
    #: ``connector_fingerprint`` of the record this grant was issued against.
    fingerprint: str | None
    #: Wall-clock time the grant was minted, for the audit line.
    authorized_at: float = 0.0
    #: Wrong codes seen against this grant. Audit material, not a budget.
    failures: int = 0

    def remaining(self, now: float) -> float:
        """Seconds left in the window, negative once it has closed."""
        return self.expires_at - now


def _pair_code_refusal(reason: str, message: str) -> BridgeError:
    """The one refusal shape for a pairing write nobody authorised (549).

    ``UNAUTHENTICATED`` is reused rather than a new code added: the connector
    builds in the field already switch on it, and the fact is the same one — this
    handshake did not prove it may proceed. What is new is the detail: every
    refusal carries ``pairCodeRequired`` and a machine-readable ``reason``, so
    the connector can show the right instruction (read the code, upgrade the
    build, close the other window) instead of a generic "not authenticated", and
    ``message`` always names the command that fixes it, because the old refusal's
    advice ("run bridge revoke") neither authorises anything nor explains why.

    **Those two keys are the whole detail, and there is no ``**extra`` to add
    more.** A refusal goes to a socket that has authenticated nothing, so
    everything in it is a gift to whoever asked: the fingerprints of the record
    before and after an authorisation describe the pairing state, and the
    attempt count says how far along someone else is. The reasons already
    distinguish the cases; the numbers belong in the audit, which is
    server-side. :meth:`BridgeDaemon._close` enforces the same allowlist on the
    way out, so a future caller cannot widen this by accident either.
    """
    return BridgeError(
        ErrorCodes.UNAUTHENTICATED,
        f"{message}. No pairing record was written.",
        {"pairCodeRequired": True, "reason": reason},
    )


#: What a **refused handshake** may say in ``detail``, per error code — an
#: allowlist, because the socket receiving it has authenticated nothing.
#:
#: ``UNAUTHENTICATED`` is the 549 pairing refusal and carries exactly the two
#: keys the connector switches on: ``pairCodeRequired`` (this is a pairing
#: problem, not a bad token) and ``reason`` (which one — read the code, upgrade
#: the connector, close the other window). ``PROTOCOL_VIOLATION`` keeps the
#: ``action`` it has always carried, which is the *client's own* frame field and
#: says nothing about the daemon's state. Everything else carries none: no
#: fingerprints, no attempt counts, no record state, no grant state.
_HANDSHAKE_DETAIL_ALLOWLIST: dict[str, frozenset[str]] = {
    ErrorCodes.UNAUTHENTICATED: frozenset({"pairCodeRequired", "reason"}),
    ErrorCodes.PROTOCOL_VIOLATION: frozenset({"action"}),
}

#: The value types a key on that allowlist may hold. Deliberately primitive: an
#: allowed *name* is not a licence to carry a structure, so a nested object
#: smuggled in under ``reason`` is dropped rather than forwarded.
_DETAIL_VALUE_TYPES = (bool, str, int, type(None))


def _wire_detail(code: str, detail: Any) -> dict[str, Any] | None:
    """Filter a refused handshake's ``detail`` down to what may reach the wire.

    Returns ``None`` when nothing survives — and the frame then carries no
    ``detail`` key at all, which is what every refusal but a pairing one has
    always done.
    """
    if not isinstance(detail, dict):
        return None
    allowed = _HANDSHAKE_DETAIL_ALLOWLIST.get(code, frozenset())
    kept = {
        key: value for key, value in detail.items()
        if key in allowed and isinstance(value, _DETAIL_VALUE_TYPES)
    }
    return kept or None


def append_audit(home: Path | None, **fields: Any) -> None:
    """Append one JSON line to today's audit log. Never raises.

    A module-level function rather than a daemon method so that the CLI can
    record events that happen *without* a daemon — ``bridge revoke`` is the
    case that matters: it has to work precisely when nothing is listening.

    ``BoardwiseHomeError`` is caught beside ``OSError`` because 587 made the home
    a call-time resolution: an unusable ``BOARDWISE_HOME`` is refused by the same
    shared reader the settings use (598 moved it to :mod:`boardwise.home`, so the
    bridge raises that refusal instead of importing ``core.config`` for
    ``ConfigError``), and that refusal must not become a failed call.
    """
    try:
        directory = audit_dir(home)
        directory.mkdir(parents=True, exist_ok=True)
        record = {"ts": time.time(), **fields}
        path = directory / AUDIT_FILE_TEMPLATE.format(date=time.strftime("%Y-%m-%d"))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except (OSError, BoardwiseHomeError):
        pass


def status_summary(data: dict[str, Any]) -> str:
    """The **one line** ``boardwise bridge status`` leads with (issue #69 条 2).

    The window table below answers "which windows are online and what have they
    been doing", which is the right question for someone debugging the bridge and
    the wrong one for the hardware engineer who only wants to know whether boardwise
    can see their project right now. This is that answer, and it is deliberately
    the *first* line, because the reader who needs it will not read past the table
    to find it:

    * connected — ``已连接 N 个窗口：<工程名列表>``, one line, the projects by the
      names a human calls them (a window that named no project is counted and not
      invented, and says so in the tail);
    * not connected — the **connector** half alone, because this function is only
      ever called on a daemon that answered: the ping came back, so the daemon is
      running and telling the reader to start it is advice that cannot work
      (163b — it used to head this line with 「先启动 daemon」, which survives a
      `bridge start`, a restart and an edit, and after 157's auto-start it was
      also factually wrong on any machine where a command had just pulled the
      daemon up). What is left to do is import the `.eext` in 立创 EDA and
      restart the editor once if it was already imported — the second half of
      issue #69's own diagnosis.

    The daemon-is-not-there case is the CLI's to word (it is the one that knows
    the auto-start failed, and it prints the log tail): see
    :func:`~boardwise.cli._cmd_bridge_status`. Spelled here rather than in the CLI
    for the reason :func:`status_lines` gives: the wording cannot drift from the
    keys it reads. Empty ``windows`` **and** a false ``connector`` are both "not
    connected" — the second is the first's cause.
    """
    windows = _status_windows(data)
    if windows:
        names: list[str] = []
        unnamed = 0
        for window in windows:
            name = _project_name(window)
            if not name:
                unnamed += 1
                continue
            if name not in names:
                names.append(name)
        listed = "、".join(names) if names else "（窗口都没有报工程名）"
        tail = f"（另有 {unnamed} 个窗口未报工程名）" if unnamed else ""
        return f"已连接 {len(windows)} 个窗口：{listed}{tail}"
    return (
        "未连接——daemon 在跑（157 起任何需要桥的命令都会自己把它拉起来），"
        "差的是 connector：在立创 EDA 里导入 boardwise 扩展并启用它，装过就重启一次编辑器"
    )


def status_lines(data: dict[str, Any]) -> list[str]:
    """The window table ``boardwise bridge status`` prints.

    Takes the ``ping`` answer the CLI has already fetched and returns the lines
    for it — empty when there is nothing to say, so a fresh daemon with no
    connector prints exactly what it printed before. The wording lives here
    rather than in the CLI so it cannot drift from the wire keys it renders
    (018 §A); ``data`` is documented in :meth:`BridgeDaemon._local_action`.

    **Multi-window (023).** One block per connected window: its hub key, its
    connector build, its project and page, when it arrived, when it was last
    heard from, and how many calls it has answered. This is the answer to "which
    projects do I have open, and which one is boardwise talking to?" — a question
    that used to have no answer at all, and then (018) only had one for the
    single privileged window. Reading the audit log is now the fallback, not the
    first step.

    The old ``active instance:`` line is gone: with a hub there is no "the"
    instance. ``projects seen:`` stays and is upgraded from *roles* ("active",
    "refused") to the online windows themselves, because every window in it is
    now reachable and named.

    A window that named no project — an old build, or a read that failed — gets
    no suffix and is counted, never guessed at.
    """
    lines: list[str] = []
    windows = _status_windows(data)
    if windows:
        lines.append(f"  windows: {len(windows)} connected")
    for window in windows:
        version = window.get("connectorVersion") or UNKNOWN_CONNECTOR_VERSION
        key = str(window.get("windowKey") or window.get("instanceId") or "?")
        note = (
            ""
            if window.get("instanceIdSource") == "hello"
            else "  [no instanceId sent — named by connection]"
        )
        lines.append(
            f"  window: {key} (connector {version}){note}{_project_suffix(window)}"
        )
        detail = (
            f"    peer: {window.get('peer') or '-'}"
            f"  connected: {_clock(window.get('connectedAt'))}"
            f"  last seen: {_clock(window.get('lastSeen'))}"
        )
        routed = window.get("routed")
        if isinstance(routed, int) and routed:
            detail += f"  routed: {routed}"
        lines.append(detail)
        page = _page_line(window)
        if page:
            lines.append(page)
    seen = _projects_seen(windows)
    if seen:
        lines.append(seen)
    return lines


def _status_windows(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The ``windows`` list out of a ``ping`` answer, defensively.

    Anything that is not a usable dict is dropped rather than rendered as a
    broken line: this reads a frame from another process, and a status command
    that raises on a malformed field is worse than one that shows the windows it
    could read.
    """
    raw = data.get("windows")
    if not isinstance(raw, list):
        return []
    return [
        window
        for window in raw
        if isinstance(window, dict) and (window.get("windowKey") or window.get("instanceId"))
    ]


def _project_label(record: dict[str, Any]) -> str:
    """``name (uuid)`` from one status record, or ``""`` when neither is known.

    Both halves are optional on the wire, so all four combinations are real and
    each is rendered as itself: a window may have a name and no uuid, or the
    other way round. Nothing is padded and nothing is truncated — a uuid that
    cannot be copied is not much use to someone deciding which window to close.
    """
    name = str(record.get("projectName") or "")
    uuid = str(record.get("projectUuid") or "")
    if name and uuid:
        return f"{name} ({uuid})"
    return name or uuid


def _project_suffix(record: dict[str, Any]) -> str:
    """The ``  [project …]`` tail on a status line, empty when nothing is known."""
    label = _project_label(record)
    return f"  [project {label}]" if label else ""


def _page_line(record: dict[str, Any]) -> str:
    """The ``    page: sch <uuid>`` line, or ``""`` when no page is known.

    The page (023) is what a caller is really aiming at most of the time, and it
    is the one field that moves while a window stays connected — so it is printed
    on its own line rather than folded into the window's own, where a reader
    would have to compare two whole lines to see that it changed.
    """
    page_type = str(record.get("pageType") or "")
    page_uuid = str(record.get("pageUuid") or "")
    if not (page_type or page_uuid):
        return ""
    return f"    page: {page_type or '?'} {page_uuid or '(no uuid)'}"


def _project_name(record: dict[str, Any]) -> str:
    """The project's *name* for the summary line, falling back to its uuid.

    Deliberately not :func:`_project_label`: the summary groups windows by
    project, and it stays readable only if the uuid — which is already printed
    on the window's own line — is left out of it.
    """
    name = str(record.get("projectName") or "")
    return name or str(record.get("projectUuid") or "")


def _projects_seen(windows: list[dict[str, Any]]) -> str:
    """One line naming every project the online windows have open, or ``""``.

    The upgrade of 021 §2.3's line (023): it used to group *the active window
    plus every refused one*, because a refused socket was the only evidence the
    other projects existed. Every window is a hub row now, so the line groups the
    windows that are actually connected and names each by its key — which is what
    a caller needs to write back into ``--project``.

    Silent when *no* window named a project: an old connector's output must not
    grow a line saying that nothing is known. Windows that named no project are
    counted only once something else is named, for the same reason (the old
    output-shape tests pin this).
    """
    groups: dict[str, list[str]] = {}
    unnamed = 0
    for window in windows:
        label = _project_name(window)
        key = str(window.get("windowKey") or window.get("instanceId") or "?")
        if not label:
            unnamed += 1
            continue
        keys = groups.setdefault(label, [])
        if key not in keys:
            keys.append(key)

    if not groups:
        return ""
    parts = [f"{label} ({', '.join(keys)})" for label, keys in groups.items()]
    if unnamed:
        parts.append(f"{unnamed} window(s) naming no project")
    return "  projects seen: " + ", ".join(parts)


# --------------------------------------------------------------------------
# request headers (evidence gathering)
# --------------------------------------------------------------------------


def client_headers(websocket: Any) -> dict[str, str | None]:
    """``Origin`` / ``User-Agent`` of the WebSocket handshake, missing → ``None``.

    Recorded because a browser can open a WebSocket to loopback, so the audit
    log has to be able to say which handshake it was. The editor's own value is
    not a guess any more: EasyEDA Pro 3.2.186's extension host sends
    ``Origin: https://client`` (0.2.5's acceptance run, docs/bridge.md §12 item
    4; measured again in 540). See :func:`check_origin`.
    """
    request = getattr(websocket, "request", None)
    headers = getattr(request, "headers", None)

    def read(name: str) -> str | None:
        if headers is None:
            return None
        try:
            value = headers.get(name)
        except (AttributeError, TypeError):
            return None
        # Careful: `str(value) or None` would return the *string* "None" for an
        # absent header, which is exactly the distinction 004d needs to make.
        if value is None:
            return None
        return str(value) or None

    return {"origin": read("Origin"), "user_agent": read("User-Agent")}


def check_origin(headers: Any) -> bool:
    """Whether to accept a handshake carrying these headers.

    **Always true, on purpose, and only until task 004d.** What the editor's
    socket sends is no longer unmeasured: EasyEDA Pro 3.2.186's extension host
    sends ``Origin: https://client`` (0.2.5's acceptance run, docs/bridge.md
    §12 item 4; measured again in 540). What a *general* rule still waits for is
    the other sample — a deliberate connection from a browser console — so the
    replacement body (refuse ``http(s)://`` origins, allow a missing origin and
    the extension host's own) is written from a measured pair rather than from
    inference. So 004c records and 004d decides.

    One function, one decision: 004d changes this body and nothing else. It is
    **not** the pairing gate, and it never was the right place for one: since
    549 a connector may write the pairing record only with an explicit
    CLI-issued grant (see :meth:`BridgeDaemon._authenticate_connector`), which
    makes the handshake's ``Origin`` irrelevant to that decision. An ``Origin``
    can be omitted by anyone who wants to, so it could only ever have named the
    *browser* case — and a browser holds neither the CLI token nor a grant.
    """
    return True


# --------------------------------------------------------------------------
# daemon
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PairingNotice:
    """What the daemon learned when it paired a connector.

    ``repaired`` distinguishes the two ways a pairing record gets written: a
    first-ever pairing ("check this is yours") and a re-pair after the
    connector's storage was reset — which is what sideloading a new build does
    (004f item 2). The wording has to differ, because telling someone to
    revoke a pairing they just legitimately re-made is bad advice.
    """

    fingerprint: str
    client: str
    peer: str
    repaired: bool = False
    #: The fingerprint this pairing replaced, when it replaced one.
    replaced: str | None = None

    def console_lines(self) -> list[str]:
        """The exact text ``bridge start`` prints, in order.

        Fixed here rather than in the CLI so that the message the user is
        *told to act on* ("run: boardwise bridge revoke") and the message the
        tests assert cannot drift apart. Since 549 every pairing is one the user
        authorised with ``bridge pair``, so the notice says so: the line is the
        second half of that story, and a console that only said "paired" would
        leave "but I did not ask for that" unanswered.
        """
        if self.repaired:
            return [
                f"boardwise bridge: re-paired connector (fingerprint {self.fingerprint}"
                + (f", replacing {self.replaced}" if self.replaced else "")
                + ") — authorised with 'boardwise bridge pair'",
                f"  client: {self.client or 'unknown'}  peer: {self.peer}",
                "  if this was not you, run: boardwise bridge revoke",
            ]
        return [
            f"boardwise bridge: paired new connector (fingerprint {self.fingerprint}) "
            "— authorised with 'boardwise bridge pair'",
            f"  client: {self.client or 'unknown'}  peer: {self.peer}",
            "  if this was not you, run: boardwise bridge revoke",
        ]


@dataclass
class PendingCall:
    """One forwarded action, waiting for a specific window's answer (023).

    The window is part of the record rather than a second table, because
    everything the daemon does with a pending call is window-scoped: a socket
    closing fails **its own** calls and nobody else's, and a response frame is
    accepted only from the window the request went to. Correlating on the request
    id alone — which is all a single-connector daemon needs — would let the
    second window answer the first window's call, and with several windows open
    that is a routing bug that arrives looking like a correct answer.
    """

    action: str
    window: "WindowConnection"
    future: asyncio.Future[dict[str, Any]]


@dataclass
class WindowConnection:
    """One connected editor window: its socket plus what the daemon knows of it.

    The hub's unit (023). Three questions have to be answerable about each one
    without reading a log — which window it is, which connector build it runs,
    and what it has open — so the answers are kept here rather than derived from
    the socket at every use.

    ``key`` is the daemon's handle for the connection and the identity used in
    every routing decision, error message and audit line. It *is* the instance id
    the window claimed, unless a second **live** socket claimed the same one — in
    which case the newcomer's key is suffixed (``inst-x~2``). Two windows, one
    id, two rows: dropping either would be the invisible failure this hub exists
    to end, and the ambiguity is reported by routing rather than resolved by
    guesswork (023 §今晚不做: no dedup yet).
    """

    websocket: Any
    key: str
    instance_id: str
    client: str = ""
    connector_version: str = ""
    peer: str = "-"
    connected_at: float = field(default_factory=time.time)
    #: ``hello`` when the window named itself, ``connection`` when the id was
    #: invented for this socket because the build predates the field. Recorded
    #: rather than hidden: the two mean different things about what the daemon
    #: can tell apart, and a fabricated id that looks real would be worse than no
    #: id at all.
    instance_id_source: str = "hello"
    #: The project and page this window last reported — from its ``hello`` (021
    #: §2.3) and then refreshed by every response frame's ``context`` (023), so
    #: a user switching projects or documents is followed instead of being frozen
    #: at the handshake. The daemon cannot read any of it itself: ``eda`` is
    #: scoped to one editor window, so all of this is a claim by the connector,
    #: recorded as such. Empty means "not named", never "no project".
    project_name: str = ""
    project_uuid: str = ""
    page_uuid: str = ""
    page_type: str = ""
    #: When this window was last heard from (its ``hello``, or any response frame
    #: it sent). A window connected-but-silent for an hour and one that answered
    #: a second ago look identical in a socket list, and "is the window I am
    #: about to write into still moving?" is the question this answers.
    last_seen: float = field(default_factory=time.time)
    #: How many forwarded calls this window has answered. Per window, because the
    #: interesting fact in a multi-window session is *which* one the AI has been
    #: talking to — something 018's single slot could not express at all.
    routed: int = 0
    #: Serialises this window's **write** actions (023 §per-window 写互斥). Writes
    #: to one editor serialise because that editor is a single thread of truth:
    #: two placements racing in one window is how a half-drawn page happens.
    #: Writes to *different* windows run in parallel, which is the point of a hub.
    write_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def is_open(self) -> bool:
        """Whether this window's socket is still usable — see :func:`_socket_is_open`."""
        return _socket_is_open(self.websocket)

    def touch(self) -> None:
        self.last_seen = time.time()

    def describe(self) -> str:
        """One line naming this window, for a console or an error message."""
        version = self.connector_version or UNKNOWN_CONNECTOR_VERSION
        return f"window {self.key} (connector {version}, peer {self.peer})"

    def as_status(self) -> dict[str, Any]:
        """The shape carried by ``ping`` and printed by :func:`status_lines`."""
        return {
            # Both ids, always: the key is what a caller routes with, the instance
            # id is what the window calls itself, and when they differ the
            # difference is the news (two connections claiming one id).
            "windowKey": self.key,
            "instanceId": self.instance_id,
            "instanceIdSource": self.instance_id_source,
            "client": self.client,
            "connectorVersion": self.connector_version or None,
            "peer": self.peer,
            "connectedAt": self.connected_at,
            "lastSeen": self.last_seen,
            "routed": self.routed,
            # Added 2026-09-22 (021 §2.3), and always present so a caller can use
            # `is None` rather than `in`. `None` is the field's own way of
            # saying "this window named no project". The page joined them in 023
            # and is `None` until the connector answers something.
            "projectName": self.project_name or None,
            "projectUuid": self.project_uuid or None,
            "pageUuid": self.page_uuid or None,
            "pageType": self.page_type or None,
        }


def project_listing(windows: Iterable[WindowConnection]) -> str:
    """``projectName uuid projectUuid (windowKey)`` per window — the project refusal's row.

    A second renderer rather than a change to :func:`window_listing` (192C §5):
    the caller whose hint matched **nothing** is the one who has to retype it, and
    the two spellings of one project are exactly what it needs — the connector
    reports the project's *friendly name* (``/test``, from ``friendlyName`` in
    ``connector/src/actions.ts``) while ``doc.list`` reports ``test``, so a reader
    told only one of them cannot see why their hint missed. The uuid is printed
    beside it because that is the other spelling that always routes.

    ``(none)`` for an empty list, same as :func:`window_listing`.
    """
    rendered = []
    for window in windows:
        name = window.project_name or "(no project)"
        uuid_ = window.project_uuid or "(no uuid)"
        rendered.append(f"{name} uuid={uuid_} ({window.key})")
    return ", ".join(rendered) if rendered else "(none)"


def _normalise_project_hint(value: Any) -> str:
    """A project name or uuid as it is compared (192C §5).

    The two sides of this comparison are typed by different windows and read off
    different screens, so the differences a reader cannot see have to be ignored
    or a correct hint is refused: a leading ``/`` (the connector's friendly name),
    surrounding whitespace (a shell, a copy-paste), and letter case (uuid hex and
    how people type a project name). Nothing else is folded — ``test`` and
    ``test v4`` stay different projects.
    """
    return str(value or "").strip().lstrip("/").casefold()


def _project_hint_matches(hint: str, window: WindowConnection) -> bool:
    """Whether ``hint`` names this window's project — by name or by uuid."""
    folded = _normalise_project_hint(hint)
    for value in (window.project_name, window.project_uuid):
        if value and (
            value == hint or _normalise_project_hint(value) == folded
        ):
            return True
    return False


#: The one action the daemon asks for on its own before a design write (577).
#: Spelled once: the frame it sends and the catalogue entry it addresses have to
#: be the same string, and the entry is a plain read — nothing is opened,
#: focused or written.
IDENTITY_ACTION = "sys.identity"


def _identity_project_name_uuid(project: Any) -> tuple[str, str]:
    """``(name, uuid)`` of one ``sys.identity`` project object.

    ``("", "")`` when the object is absent or the fields are not strings — the
    same "only a non-empty string is a fact" rule :func:`merge_context` uses.
    """
    if not isinstance(project, dict):
        return ("", "")
    name = project.get("name") or project.get("friendlyName") or ""
    uuid = project.get("projectUuid") or ""
    return (
        name.strip() if isinstance(name, str) else "",
        uuid.strip() if isinstance(uuid, str) else "",
    )


def _verified_identity(payload: Any) -> tuple[tuple[str, str], str]:
    """The project a ``sys.identity`` answer *proves* (577), or why it proves none.

    Returns ``((name, uuid), "")`` on success and ``(("", ""), reason)`` when the
    answer cannot be trusted, so a refusal can say which check failed without a
    second parser. The rules, and why each one is fail-closed:

    - **An active document makes ``consistent`` mandatory.** It is ``true`` only
      when both project uuids were read and are equal; ``false`` is the measured
      2026-09-21 disagreement (the write lands where the operator is not
      looking), and ``null``/absent is "the editor could not decide" — the one
      answer that must never be read as permission. When it holds, the
      document's project is preferred, because that is what ``doc.*`` addresses;
      the focused project is the fallback for the connector's
      ``focused-project-listing`` basis, where membership is proven but the
      document itself named no project. An ``active.project`` that
      states only ``projectUuid`` borrows the focused project's name
      when their uuids agree (V4 reports ``parentProjectUuid`` only).
    - **No active document** is the legitimate empty-project case ("create the
      first page"), where the connector reports ``consistent: null`` by design.
      The focused project decides.
    - **Either half identifies the project; only "neither" is unknown.** A name
      and a uuid are both *names* for the allowlist — 537A3 has always matched
      either one — so requiring both would refuse a project the operator had
      already allowed (an editor that only filled ``parentProjectUuid``, or one
      whose project index could not be read for a name). What is refused is the
      answer that names nothing at all: a window that said neither is refused
      rather than assumed safe, because "which project" being unknown is the same
      danger as "the wrong project".
    """
    if not isinstance(payload, dict):
        return (("", ""), "the answer is not an identity object")
    focused = payload.get("focusedProject")
    active = payload.get("activeDocument")
    if isinstance(active, dict):
        if payload.get("consistent") is not True:
            return (
                ("", ""),
                "the editor's two identity layers are not proven to agree "
                f"(consistent={payload.get('consistent')!r}, basis "
                f"{payload.get('consistentBasis')!r})",
            )
        name, uuid = _identity_project_name_uuid(active.get("project"))
        if not uuid and isinstance(active.get("projectUuid"), str):
            uuid = active["projectUuid"].strip()
        fname, fuuid = _identity_project_name_uuid(focused)
        if not uuid and fuuid:
            uuid = fuuid
        # V4 connector: activeDocument.project often carries only
        # parentProjectUuid (no name/friendlyName) while focusedProject
        # names the project. Only borrow the focused name when both
        # uuids agree (or one side states none), so a name from a
        # different project is never pasted onto this document's uuid.
        if not name and fname and (not uuid or not fuuid or uuid == fuuid):
            name = fname
        if name or uuid:
            return ((name, uuid), "")
        return (
            ("", ""),
            "the active document named no project and the focused project named "
            "none either",
        )
    name, uuid = _identity_project_name_uuid(focused)
    if name or uuid:
        return ((name, uuid), "")
    return (("", ""), "the editor named no focused project")


#: The projects this daemon may **design-write** into when nobody says
#: otherwise (537A3). The V4 scratch project ``test v4`` is the default target
#: (岳 2026-12-22 夜裁：V4 只碰 test v4；``test``/``test2`` 是 V3 老工程，须显式
#: ``BOARDWISE_WRITE_PROJECTS`` 放行）；"silence" means it and nothing else:
#: a real board is refused by default, not by a prompt.
DEFAULT_WRITE_PROJECTS: frozenset[str] = frozenset({"test v4"})


def _normalise_write_projects(value: Any) -> frozenset[str]:
    """One allowlist out of an iterable, a comma-separated string, or an empty one.

    The same folding as a routing hint (:func:`_normalise_project_hint`), so the
    name an operator types and the name the connector reports compare equal:
    ``/test v4``, ``TEST V4`` and ``test v4`` are one project. ``*`` passes through as
    itself — it is a literal switch, not a project name.

    A string is split on commas because that is the environment variable's
    syntax; an iterable is taken as entries. An entry that folds to nothing is
    dropped, which keeps a stray comma from becoming an allowlisted ``""``.
    """
    if isinstance(value, str):
        entries: list[Any] = value.split(",")
    else:
        entries = list(value)
    return frozenset(
        folded
        for folded in (_normalise_project_hint(entry) for entry in entries)
        if folded
    )


def _resolve_write_projects(injected: Any) -> frozenset[str]:
    """The policy in force: injection first, then ``BOARDWISE_WRITE_PROJECTS``.

    ``None`` means "not injected" and *only* ``None`` does: an empty string or
    an empty collection is a policy — "write nowhere" — and must not be read as
    an absent value, because that would turn an operator's explicit nothing into
    the default ``test v4``. Injection outranks the environment so a
    test can pin a policy without touching the process environment.
    """
    if injected is not None:
        return _normalise_write_projects(injected)
    raw = os.environ.get("BOARDWISE_WRITE_PROJECTS")
    if raw is None:
        return DEFAULT_WRITE_PROJECTS
    return _normalise_write_projects(raw)


def window_listing(windows: Iterable[WindowConnection]) -> str:
    """``projectName (instanceId)`` for each window, comma-separated (023).

    The single rendering of "which windows are online", used by every routing
    error. A caller told its project hint matched nothing needs the list more
    than it needs the sentence around it, so the format is the one the task book
    fixes — and the key, not the instance id, is what is printed, because the key
    is what is unambiguous when two connections claim one id.

    Empty list → ``"(none)"``, so a message built from it can never end in a
    dangling colon.
    """
    rendered = [
        f"{window.project_name or window.project_uuid or '(no project)'} ({window.key})"
        for window in windows
    ]
    return ", ".join(rendered) if rendered else "(none)"


def instance_listing(windows: Iterable[WindowConnection]) -> str:
    """``projectName (windowKey) 页 pageType pageUuid`` per window (185 §C).

    The richer listing the stale-instance refusal carries, and a second renderer
    rather than a change to :func:`window_listing` on purpose: the 023 messages'
    exact wording is asserted in tests and quoted in `docs/bridge.md`, and a
    caller read by a project hint needs the list, not a wider row. This one is for
    the caller that has *no* working hint at all — its next move is to re-read
    `bridge status` — so the row is the one `bridge status` prints: the hub key it
    must copy, the project, and the page (the field that moves while a window
    stays connected, which is why it is shown even when the project is unknown).

    ``(none)`` for an empty list, same as :func:`window_listing`.
    """
    rendered = [
        "{} ({}) 页 {}".format(
            window.project_name or window.project_uuid or "(no project)",
            window.key,
            f"{window.page_type or '?'} {window.page_uuid}" if window.page_uuid else "(未读到)",
        )
        for window in windows
    ]
    return ", ".join(rendered) if rendered else "(none)"


@dataclass
class BridgeDaemon:
    """Routes frames between CLI callers and the connected editor windows."""

    token: str
    home: Path = field(default_factory=boardwise_home)
    #: Every connected editor window, keyed by its hub key (the ``hello``
    #: ``instanceId``, suffixed when two live sockets claim one). **All of them**:
    #: 023 replaced the single-active slot with a registry, so a second window is
    #: registered instead of refused, and this dict is what a caller routes into.
    #: Insertion order is connection order, which is also the order ``status``
    #: prints — the window that has been there longest first.
    windows: dict[str, WindowConnection] = field(default_factory=dict)
    #: request id -> the call, its target window and its future. The window is
    #: part of the value so a response can be checked against the window it was
    #: sent to (023): with several windows open, "some socket answered with this
    #: id" is not the same fact as "the window I asked answered".
    pending: dict[str, PendingCall] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    #: Called once per first-time pairing, so the operator is told out loud.
    #: A callback rather than a print: this module is a library, and the tests
    #: collect notices instead of capturing stdout.
    on_pairing: Callable[[PairingNotice], None] | None = None
    #: Which projects this daemon may **design-write** into (537A3). Injected
    #: explicitly by a test that wants to pin a policy, otherwise read once at
    #: construction from ``BOARDWISE_WRITE_PROJECTS`` (``None`` = the variable is
    #: absent, which is not the same as an empty one). Kept as the folded set
    #: (:func:`_normalise_write_projects`) so the message and the comparison
    #: cannot disagree, and so ``*`` — the legacy full-allow switch — is one
    #: membership test rather than a special case in every caller.
    write_projects: frozenset[str] | None = None
    #: The one active pairing authorisation (549), or ``None``. Memory only, by
    #: design: a restart must drop it, so there is no file to leave behind and
    #: nothing for a later process to inherit. A second ``pair.authorize``
    #: replaces it (single slot) and each replacement is audited.
    pair_grant: PairGrant | None = None

    def __post_init__(self) -> None:
        # Resolved here, not at each use: the policy is a property of this daemon
        # process, and re-reading the environment per call would let a caller's
        # `os.environ` change mid-run decide where a write may land.
        self.write_projects = _resolve_write_projects(self.write_projects)

    # -- handshake ------------------------------------------------------

    async def _handshake(
        self, websocket: ServerConnection, peer: str = "-"
    ) -> tuple[Connection, bool]:
        """Validate the opening ``hello`` and return what the daemon learned.

        The pair is the connection plus ``pair_code_used``: whether **this**
        handshake wrote the pairing record through a grant (549). It is returned
        rather than kept on the daemon because "the last pairing was
        authorised" is exactly the kind of process-global that goes wrong the
        first time two sockets arrive together — the caller has to be told
        about its own handshake, and the value rides out to the connector in the
        ``hello`` ack for the same reason.

        Order matters, and is not the historical order: **role, then the empty
        token check, then protocol version, then the secret.** Version comes
        before pairing on purpose — committing a pairing record for a connector
        we cannot talk to would lock out the working one that comes next, with
        an ``UNAUTHENTICATED`` that says nothing about the real problem.
        """
        raw = await asyncio.wait_for(websocket.recv(), timeout=HELLO_TIMEOUT)
        frame = decode_frame(raw)
        if frame.get("action") != "hello":
            raise BridgeError(
                ErrorCodes.PROTOCOL_VIOLATION,
                "first frame must be 'hello'",
                {"action": frame.get("action")},
            )
        params = frame.get("params") or {}
        if not isinstance(params, dict):
            raise BridgeError(ErrorCodes.BAD_REQUEST, "hello.params must be an object")

        role = params.get("role")
        if role not in (ROLE_CONNECTOR, ROLE_CLI):
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                f"hello.params.role must be one of connector|cli, got {role!r}",
            )

        provided = params.get("token")
        # Pairing is not a way in for a client with no random source of its
        # own: an absent or empty token is refused before either branch, and
        # therefore never becomes a pairing record.
        if not isinstance(provided, str) or not provided:
            raise BridgeError(ErrorCodes.UNAUTHENTICATED, "bad or missing token")

        reported = str(params.get("protocol") or "")
        if reported and _major(reported) != _major(PROTOCOL_VERSION):
            raise BridgeError(
                ErrorCodes.VERSION_MISMATCH,
                f"connector speaks {reported}, daemon speaks {PROTOCOL_VERSION}",
            )

        client = str(params.get("client") or "")
        # Optional, and deliberately so: a connector built before 0.4.1 does
        # not send it and must still be able to connect. Its absence is
        # recorded as "(version unknown)" rather than treated as a fault.
        version = params.get("connectorVersion")
        version = version.strip() if isinstance(version, str) else ""
        pair_code_used = False
        if role == ROLE_CLI:
            if not _tokens_equal(provided, self.token):
                raise BridgeError(ErrorCodes.UNAUTHENTICATED, "bad or missing token")
        else:
            # ``pairCode`` (549) is optional on the wire and required in fact
            # for anyone who is not already the paired connector: a build that
            # predates it sends nothing, and the refusal then has to say
            # "upgrade the connector", not pretend the field was never needed.
            pair_code_used = self._authenticate_connector(
                provided,
                client,
                peer,
                client_headers(websocket)["origin"],
                params.get("pairCode"),
            )

        connection = Connection(
            role=role,
            client=client,
            protocol=reported or PROTOCOL_VERSION,
            connector_version=version,
            authenticated=True,
        )
        # Daemon-side bookkeeping, not wire-visible (see `Connection`'s own
        # docstring): which extension *instance* this socket claims to be. Set
        # here because this is the only place the `hello` params exist; read by
        # `_serve`, which decides whether the instance may have the bridge, and
        # by the `disconnect` record so the log names it. A CLI connection has
        # no instance and gets none — inventing one would only make `status`
        # noisier.
        if role == ROLE_CONNECTOR:
            connection.instance_id, connection.instance_id_source = _instance_identity(params)
            # Which project this *window* has open (021 §2.3). Optional, like
            # `instanceId`, and optional for a stronger reason: the daemon has
            # no way of reading it itself (`eda` is window-scoped), so an
            # absent value is recorded as absent rather than filled with the
            # focused project — which would be the project of a different window.
            connection.project_name, connection.project_uuid = _project_identity(params)
        return connection, pair_code_used

    def _authenticate_connector(
        self,
        provided: str,
        client: str,
        peer: str,
        origin: Any = None,
        pair_code: Any = None,
    ) -> bool:
        """Let the paired connector in; everything else needs an explicit grant.

        Returns whether **this** call wrote the pairing record — the fact the
        connector needs in order to rotate its public code. ``False`` on the
        early return below, where a working pairing simply reconnected with the
        token it already had: that code was not spent by this handshake, so
        retiring it would invalidate the user's authorisation for no reason.

        Reads the pairing record from disk every time (see
        :func:`load_connector_token`) so a ``revoke`` from another process
        takes effect on the very next connection.

        **Two cases, and they are not symmetric (549).**

        *The connector that already holds the pairing secret* is let straight
        through: whatever its ``Origin``, whether or not a grant is active, and
        whether or not another window is attached. A working pairing has to
        survive an upgrade, and that token is the one credential in the system a
        page cannot learn.

        *Anything else may write the pairing record only while a grant is
        active* — the grant the user minted with ``boardwise bridge pair``
        (:meth:`_authorize_pairing`). This replaces trust-on-first-use, which
        was exploitable in both of its branches: with no record, any local
        newcomer (a page in the user's browser included) could take the pairing,
        which is why #57 added an ``Origin`` gate; with a record but no window
        attached, any newcomer could silently **replace** it — 004f's sideload
        self-heal, and the hole this task closes. An ``Origin`` cannot carry
        that weight: it is a header the client chooses whether to send, and the
        single measured value (``https://client``) is not what every editor
        build reports — EDA 4.1.71 sends ``https://pro.lceda.cn``, which the
        gate refused, so a real editor could not pair at all.

        The grant is therefore the only way in, and it is checked in full:
        present in this process's memory, unexpired, equal to the code the
        connector sent, and recorded against the pairing fingerprint that is
        still current (:meth:`_require_pair_grant`). Every refusal is
        ``UNAUTHENTICATED`` with ``detail.pairCodeRequired`` and a
        machine-readable ``detail.reason`` — and with nothing else, because the
        caller has authenticated nothing yet. A wrong code is counted for the
        audit and refuses this handshake; it does not void the grant, which would
        hand any local socket a way to cancel the user's authorisation on demand.

        A live window is still never displaced. That check comes *after* the
        grant check and does not spend the grant: an authorised re-pair arriving
        while the old editor window is still attached is refused, and the user's
        next move — close that window and retry inside the five minutes — works.
        """
        paired = load_connector_token(self.home)
        # A caller that already presents the pairing secret is the paired
        # connector as far as this daemon can tell, whatever its Origin says.
        if paired is not None and _tokens_equal(provided, paired):
            return False
        record = connector_fingerprint(paired)
        self._require_pair_grant(pair_code, record)
        # Liveness read from the sockets themselves (:meth:`live_windows`), not
        # from whether the handler has cleared its bookkeeping yet: a reload
        # closes the old socket and the next instance arrives while that
        # `finally` is still pending, and that path has to work (018 §A).
        if self.has_connector():
            raise _pair_code_refusal(
                "connector-attached",
                "this connector is not the paired one and a connector is already "
                "connected; close that editor window and retry while the "
                "'boardwise bridge pair' authorisation is still valid",
            )
        self._pair(
            provided,
            client,
            peer,
            repaired=paired is not None,
            previous=record,
        )
        # Only now is the code spent: `_pair` raises if the write failed, and the
        # grant is kept in that case, so a true here always means "a record is on
        # disk and this handshake is what put it there".
        return True

    def _require_pair_grant(self, pair_code: Any, record: str | None) -> PairGrant:
        """Return the grant that permits this pairing write, or refuse (549).

        A check with exactly the side effects the design asks for: an **expired**
        grant and one whose recorded fingerprint no longer describes the pairing
        record are dropped outright, because neither can become valid again. A
        **wrong code** is counted (:attr:`PairGrant.failures`) and nothing else:
        it does not spend, weaken or void the grant.

        That last point is a reversal, and the reason is the red team's: with a
        failure count that voids the grant, *any* local socket could present ten
        wrong codes and cancel the user's authorisation — and the count cannot be
        pinned to a peer to stop it, because a port is free and a page can open
        one. Refusing to pair is already what a wrong code achieves; a guard that
        also destroys the user's decision is a denial-of-service dressed as
        defence. The user's five minutes stay the user's five minutes.

        Nothing is consumed here either. :meth:`_pair` spends the grant only after
        the record is on disk, so a write that fails can be retried inside the
        same window.
        """
        grant = self.pair_grant
        if grant is None:
            raise _pair_code_refusal(
                "no-grant",
                "no pairing authorisation is active. Read the 8-character pair "
                "code in the connector's own panel, then run "
                "'boardwise bridge pair <CODE>' on the daemon host",
            )
        if time.monotonic() >= grant.expires_at:
            self.pair_grant = None
            raise _pair_code_refusal(
                "grant-expired",
                "the pairing authorisation expired — it is valid for "
                f"{PAIR_GRANT_TTL:.0f} seconds; run 'boardwise bridge pair <CODE>' "
                "again",
            )
        code = normalise_pair_code(pair_code)
        if not code:
            raise _pair_code_refusal(
                "code-missing",
                "this connector sent no pairCode, so it cannot be authorised; "
                "update the connector to a build that shows a pair code, then run "
                "'boardwise bridge pair <CODE>'",
            )
        if not secrets.compare_digest(code, grant.code):
            # Counted for the audit only — see the docstring. The count stays on
            # the grant and never reaches the wire (the refusal detail is two
            # fixed keys), because "how far along is someone else's guessing" is
            # not something an unauthenticated socket gets to ask.
            grant.failures += 1
            raise _pair_code_refusal(
                "code-mismatch",
                "the pair code does not match the authorised one; check the code "
                "shown in the connector against the one this authorisation was "
                "minted for",
            )
        if grant.fingerprint != record:
            self.pair_grant = None
            raise _pair_code_refusal(
                "record-changed",
                # No fingerprints in the sentence either: `reason` is enough for
                # the connector to instruct the user, and the record's identity
                # is something this socket has not earned. The audit line for this
                # refusal carries `pairedFingerprint`, and `bridge status` shows
                # the current one to whoever holds the home directory.
                "the pairing record changed after this authorisation was issued "
                "(it was revoked, or another connector was paired in between), so "
                "the authorisation no longer applies; run 'boardwise bridge pair "
                "<CODE>' again",
            )
        return grant

    def _authorize_pairing(self, params: dict[str, Any]) -> dict[str, Any]:
        """Mint the single permission a pairing write needs (549).

        Called only from :meth:`_local_action` for ``pair.authorize``, and that
        action is CLI-only. One slot: a later authorisation replaces the earlier
        one (and both are audited, so the console narrative survives), because
        two live grants would mean two connectors could each write the record
        and the loser would be told nothing.

        ``fingerprint`` is pinned to the pairing record **as it is right now**.
        That is what makes the grant single-use against one specific state:
        ``bridge revoke``, or a pairing made in between, changes the record and
        the grant stops applying (:meth:`_require_pair_grant`).

        Never returns the code in full and never returns a token: the response
        is a receipt (masked code, deadline, fingerprint), and the audit line
        holds the same masked form.

        The code is validated **here**, strictly, before anything is replaced:
        after normalisation it must be exactly :data:`PAIR_CODE_LENGTH` symbols
        and every one of them must be in :data:`PAIR_CODE_ALPHABET`. The old
        check was ``len(code) > 64``, which let ``bridge pair abcdefgh-xyz`` —
        or a pasted sentence, or a code typed with an ``O`` where the connector
        shows a ``0`` — mint a five-minute grant that no connector could ever
        match, *replacing* the good grant the user had just made. A typo has to
        cost a retype, not the authorisation, so every malformed code is
        ``BAD_REQUEST`` and the existing grant (if any) is left exactly as it
        was.
        """
        raw = params.get("code")
        code = normalise_pair_code(raw)
        if not code:
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                "pair.authorize needs params.code — the pair code shown in the "
                "connector. Nothing was authorised",
                {"field": "code"},
            )
        if len(code) != PAIR_CODE_LENGTH:
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                f"params.code is {len(code)} characters after normalisation; a "
                f"pair code is exactly {PAIR_CODE_LENGTH} (shown XXXX-XXXX). "
                "Nothing was authorised",
                {"field": "code", "length": len(code)},
            )
        stray = sorted({char for char in code if char not in PAIR_CODE_ALPHABET})
        if stray:
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                "params.code contains characters a pair code never uses "
                f"({', '.join(stray)!s}); the alphabet is 0-9 and A-Z without "
                "I, L, O and U. Nothing was authorised",
                {"field": "code", "characters": stray},
            )
        record = connector_fingerprint(load_connector_token(self.home))
        previous = self.pair_grant
        grant = PairGrant(
            code=code,
            expires_at=time.monotonic() + PAIR_GRANT_TTL,
            fingerprint=record,
            authorized_at=time.time(),
        )
        self.pair_grant = grant
        self.audit(
            action=AUDIT_PAIR_AUTHORIZE,
            role=ROLE_CLI,
            ok=True,
            pairCode=mask_pair_code(code),
            fingerprint=record,
            expiresAt=grant.authorized_at + PAIR_GRANT_TTL,
            **({"replacedPairCode": mask_pair_code(previous.code)} if previous else {}),
        )
        return {
            "authorized": True,
            # The receipt, not the secret: the code was typed by the user and is
            # shown in the editor, so a masked copy is enough to match this
            # answer against the console line above.
            "pairCode": mask_pair_code(code),
            "expiresIn": int(PAIR_GRANT_TTL),
            "fingerprint": record,
            "replaced": previous is not None,
        }

    def _pair(
        self,
        provided: str,
        client: str,
        peer: str,
        *,
        repaired: bool,
        previous: str | None = None,
    ) -> None:
        """Write the pairing record, then spend the grant that allowed it (549).

        That order is the design: a write that fails leaves the authorisation
        usable, so the user retries inside the same five minutes instead of
        walking back to the CLI for a code that was never wrong.

        Nothing in this method or in :meth:`_authenticate_connector` awaits, and
        that is what makes check-then-write one step: the daemon runs a single
        event loop, so no second connector can slip its own check into the gap
        between the grant check and this write. No cross-process lock is
        involved, and none is needed.
        """
        authorisation = self.pair_grant
        try:
            store_connector_token(provided, self.home)
        except OSError as exc:
            self.audit(
                action=AUDIT_REPAIRING if repaired else AUDIT_PAIRING,
                role=ROLE_CONNECTOR, ok=False, client=client, peer=peer,
                error="pairing record not written",
                pairCodeRequired=True,
            )
            raise BridgeError(
                ErrorCodes.INTERNAL,
                "the pairing record could not be written "
                f"({type(exc).__name__}); the authorisation is untouched, so "
                "retry after fixing "
                f"{connector_token_path(self.home)}",
            ) from exc
        # Spent here — after the record is on disk — and only if it is still the
        # grant this write was checked against.
        if self.pair_grant is authorisation:
            self.pair_grant = None
        fingerprint = connector_fingerprint(provided) or ""
        self.audit(
            action=AUDIT_REPAIRING if repaired else AUDIT_PAIRING,
            role=ROLE_CONNECTOR, ok=True, client=client, peer=peer,
            fingerprint=fingerprint,
            # 549: a pairing now has an author, so "who let this connector in?"
            # is answerable from the pairing line itself rather than by lining
            # up two records minutes apart.
            authorizedBy="pair.authorize",
            **({"pairCode": mask_pair_code(authorisation.code),
                "authorizedAt": authorisation.authorized_at}
               if authorisation is not None else {}),
            **({"replacedFingerprint": previous} if repaired and previous else {}),
        )
        if self.on_pairing is not None:
            try:
                self.on_pairing(PairingNotice(
                    fingerprint=fingerprint,
                    client=client,
                    peer=peer,
                    repaired=repaired,
                    replaced=previous,
                ))
            except Exception:  # a noisy console must not fail the handshake
                pass

    # -- the hub (023) ---------------------------------------------------

    def live_windows(self) -> list[WindowConnection]:
        """Every registered window whose socket is still open, oldest first.

        Liveness is read from the socket, not from bookkeeping: a socket that is
        no longer ``OPEN`` is *not* an online window even if its handler has not
        yet run its ``finally``. That gap is exactly where a reload happens — the
        old socket dies, the new one arrives — and calling a dying socket
        "connected" would route the next request into a socket that is gone.

        This is the single answer to "which windows are online", and every
        routing message is built out of it.
        """
        return [window for window in self.windows.values() if window.is_open()]

    def has_connector(self) -> bool:
        """Whether any connector socket is open right now.

        The same liveness rule as :meth:`live_windows`, and deliberately the one
        ``ping``, the pairing check and the routing all use: a status that says
        "connected" while routing refuses, or the reverse, is worse than either
        answer on its own.
        """
        return any(window.is_open() for window in self.windows.values())

    def window_for_instance(self, instance_id: str) -> WindowConnection | None:
        """The live window that answers to this name, or ``None``.

        Two spellings both resolve, because a caller writing ``--instance`` has
        one of them in hand and no way to tell which: the **hub key** a
        connection registered under, and the **instance id** the window claimed
        for itself. They differ only when two live sockets claimed one id — where
        the second got a suffixed key (``inst-x~2``) — and that is exactly the
        case this ordering settles: the **key** is matched first, so ``inst-x``
        reaches the unsuffixed connection and ``inst-x~2`` the other one, both
        without a guess. Falling back to the instance id afterwards keeps the
        ordinary case (one connection per id, key == id) a plain lookup.

        Matching the *live* windows only: a hub entry whose socket is gone is not
        a window anybody can address, and returning it would route the next
        request into a socket that no longer exists.
        """
        wanted = str(instance_id or "").strip()
        if not wanted:
            return None
        live = self.live_windows()
        for window in live:
            if window.key == wanted:
                return window
        for window in live:
            if window.instance_id == wanted:
                return window
        return None

    def window_of(self, connection: Connection, websocket: Any = None) -> WindowConnection | None:
        """The hub entry a connection registered as, if it registered one.

        ``websocket`` is optional and, when given, must be the entry's own socket:
        a reload can hand the same key to a *new* socket while the old one's
        ``finally`` is still running, and "the key matches" is then true of two
        different windows.
        """
        window = self.windows.get(connection.window_key) if connection.window_key else None
        if window is None:
            return None
        if websocket is not None and window.websocket is not websocket:
            return None
        return window

    def register(
        self,
        websocket: ServerConnection,
        connection: Connection,
        peer: str = "-",
    ) -> WindowConnection:
        """Welcome one authenticated connector into the hub (023).

        This replaced 018's refusal. There is no slot to take any more, so two,
        three or four windows all register and each stays reachable — which is
        what xianyuyijinban asked for: three or four windows is an ordinary Tuesday, not a
        contention to resolve.

        The ``hello`` audit record is written here, before the ack goes out, as
        it always was, and now carries the hub key plus how many windows are
        online: "which windows were open at 17:10?" has to be answerable after
        one of them has closed.
        """
        key, took_over, duplicate = self._claim_key(connection.instance_id)
        now = time.time()
        window = WindowConnection(
            websocket=websocket,
            key=key,
            instance_id=connection.instance_id or key,
            client=connection.client,
            connector_version=connection.connector_version,
            peer=peer,
            connected_at=now,
            instance_id_source=connection.instance_id_source or "hello",
            project_name=connection.project_name,
            project_uuid=connection.project_uuid,
            page_uuid=connection.page_uuid,
            page_type=connection.page_type,
            last_seen=now,
        )
        self.windows[key] = window
        # The connection and the hub entry both need to know the key: the handler
        # addresses the hub by it, and a CLI connection (which registers nothing)
        # leaves it empty.
        connection.window_key = key
        self.audit(
            action="hello", role=connection.role, ok=True, peer=peer,
            client=client_with_version(connection.client, connection.connector_version),
            connectorVersion=connection.connector_version or None,
            instanceId=window.instance_id,
            instanceIdSource=window.instance_id_source,
            windowKey=key,
            tookOverFrom=took_over,
            duplicateInstanceId=duplicate,
            projectName=window.project_name or None,
            projectUuid=window.project_uuid or None,
            # How many windows are online *after* this one joined, so "was this
            # the first or the fourth?" needs no reconstruction from the log.
            windowsOnline=len(self.live_windows()),
        )
        return window

    def _claim_key(self, instance_id: str) -> tuple[str, str | None, str | None]:
        """Pick this connection's hub key: ``(key, took_over, duplicate)``.

        Three cases, and the third is why this exists as a method at all:

        - **key free** — the ordinary case: nobody, or nobody still registered,
          holds this instance id;
        - **key held by a socket that is gone** — the reload path, which has to
          stay smooth: the dead entry is displaced, the key is reused, and the
          takeover is *reported* so the log names what it replaced;
        - **key held by a live socket** — the same window connected twice (the
          3.2.175 double activation). Both are kept and the newcomer gets a
          suffixed key (``inst-x~2``). 023 §今晚不做 says no dedup tonight, and
          the honest answer to two connections claiming one id is two rows plus a
          routing ambiguity when they also claim one project — never a silently
          dropped connection.
        """
        claimed = (instance_id or "").strip() or f"conn-{secrets.token_hex(8)}"
        existing = self.windows.get(claimed)
        if existing is None:
            return claimed, None, None
        if existing.is_open():
            index = 2
            while f"{claimed}{WINDOW_KEY_SEPARATOR}{index}" in self.windows:
                index += 1
            return f"{claimed}{WINDOW_KEY_SEPARATOR}{index}", None, claimed
        del self.windows[claimed]
        return claimed, claimed, None

    def unregister(self, window: WindowConnection) -> None:
        """Remove one window from the hub. Idempotent, and identity-checked.

        Identity rather than key: a reload can reuse a key while the dead
        socket's handler is still on its way here, and removing by key would then
        delete the *new* window — the reload path failing in the one place 018
        already taught us to be careful about.
        """
        if self.windows.get(window.key) is window:
            del self.windows[window.key]

    def _drop_socket(self, connection: Connection, websocket: Any) -> WindowConnection | None:
        """Forget the window on this socket, if it registered one. Returns it.

        Called from the handler's single ``finally``, so every way a socket can
        end leaves the hub without it: clean close, refused handshake, gone peer.
        A CLI connection, or one that never finished its handshake, registered
        nothing and this is a no-op for it.
        """
        window = self.window_of(connection, websocket)
        if window is None:
            # Identity sweep, for the case where the key was reassigned to a new
            # socket before this ran: the old socket must still leave no trace.
            window = next(
                (w for w in self.windows.values() if w.websocket is websocket), None
            )
        if window is not None:
            self.unregister(window)
        return window

    def apply_response_context(self, window: WindowConnection, frame: dict[str, Any]) -> tuple[str, ...]:
        """Merge a response frame's ``context`` into the window's bookkeeping.

        Thin wrapper over :func:`boardwise.bridge.protocol.merge_context`, in one
        place because two things happen together here: the window is marked as
        *just heard from* (any response proves it alive, with or without a
        context), and whatever it reported about its project and page becomes the
        truth the router works from. Frozen routing information is the bug this
        refresh exists to prevent — xianyuyijinban switching documents mid-session must move
        the routing, not be ignored until the next reconnect.
        """
        window.touch()
        return merge_context(window, frame.get("context"))

    # -- routing (023) ---------------------------------------------------

    def route(
        self,
        target_project: Any = "",
        action: str = "",
        target_instance: Any = "",
    ) -> WindowConnection:
        """Decide which window answers this request, or refuse and say why.

        The rule, in the order the caller's information runs out:

        - **an instance hint, matching a window** → that window. Checked *first*
          and by exact key / instance id (:meth:`window_for_instance`), because
          an instance id names one connection while a project name can be
          claimed by several — and because it is the only hint that still works
          when no window can read a project at all (editor just restarted:
          measured 2026-09-22, three windows, every ``context`` null);
        - **an instance hint, no match** → ``INSTANCE_STALE`` (185 §C), listing the
          windows that are online with their key, project and page — the row
          `bridge status` prints, because the caller's next move is to re-read one
          of them. Same shape as the project refusal below: the caller names one of
          *those*. The code and the sentence say the id may be **stale** rather
          than wrong (a window is re-minted on an editor restart or a page
          reload), so a caller that kept an old id learns what happened instead of
          concluding the window answered nothing;
        - **a project hint, exactly one match** → that window. Matched by project
          *name* or *uuid* against each window's live context, so a user who
          switched project a minute ago is found under their new project;
        - **a project hint, no match** → ``PROJECT_NOT_CONNECTED``, listing the
          windows that are online. The caller names one; nothing is guessed;
        - **a project hint, several matches** → ``PROJECT_AMBIGUOUS``, listing
          the candidates. Deliberately not resolved by "pick the newest": a write
          sent to the wrong window is the failure 018 measured, and a plausible
          guess is exactly what makes it invisible;
        - **no hint, one window** → that window. The single-window case is
          unchanged, which is what keeps every existing caller working;
        - **no hint, several windows** → ``WINDOW_UNSPECIFIED``, listing them.
          "Which window did I mean?" is a question only the caller can answer,
          and an error it can read is cheaper than a write that landed somewhere
          plausible.

        No window at all is ``NO_CONNECTOR`` — the same code and sentence as
        before the hub, because when nothing is connected "is EasyEDA running?"
        is a better thing to say than "that project is not open".
        """
        live = self.live_windows()
        if not live:
            prefix = f"{action} " if action else ""
            raise BridgeError(
                ErrorCodes.NO_CONNECTOR,
                f"{prefix}needs the editor: no connector is connected. "
                "Is EasyEDA running with the boardwise extension enabled?",
            )
        instance = self._target_instance(target_instance)
        if instance:
            window = self.window_for_instance(instance)
            if window is not None:
                return window
            raise BridgeError(
                ErrorCodes.INSTANCE_STALE,
                f"no connected window is instance {instance!r} — "
                "实例可能已失效：窗口的 instance id 在编辑器重启或页面重连后会重新生成，"
                "旧 id 指向不了任何窗口（这不是「调用成功但没数据」）。"
                f"请用 `boardwise bridge status` 重取在线窗口 id；在线窗口："
                f"{instance_listing(live)}",
                {"targetInstance": instance, "candidates": [w.as_status() for w in live]},
            )
        hint = self._target_project(target_project)
        if hint:
            matched = [
                window for window in live if _project_hint_matches(hint, window)
            ]
            if len(matched) == 1:
                return matched[0]
            if not matched:
                raise BridgeError(
                    ErrorCodes.PROJECT_NOT_CONNECTED,
                    f"no connected window has project {hint!r} open (the comparison "
                    "ignores a leading `/` and letter case, so `/test` and `test` are "
                    f"one project); online windows: {project_listing(live)} — a window "
                    "can also be named by its instance id "
                    "(boardwise bridge call --instance INSTANCE_ID)",
                    {"targetProject": hint, "candidates": [w.as_status() for w in live]},
                )
            raise BridgeError(
                ErrorCodes.PROJECT_AMBIGUOUS,
                f"project {hint!r} matches {len(matched)} connected windows "
                f"({window_listing(matched)}); nothing was forwarded — close the "
                "duplicate window or name one of them",
                {"targetProject": hint, "candidates": [w.as_status() for w in matched]},
            )
        if len(live) == 1:
            return live[0]
        raise BridgeError(
            ErrorCodes.WINDOW_UNSPECIFIED,
            f"{len(live)} editor windows are connected and the request named no "
            "project; re-send with a project hint (boardwise bridge call --project "
            "NAME_OR_UUID) or an instance id (boardwise bridge call --instance "
            f"INSTANCE_ID) — online windows: {window_listing(live)}",
            {"candidates": [w.as_status() for w in live]},
        )

    @staticmethod
    def _target_instance(value: Any) -> str:
        """Validate the caller's ``targetInstance`` hint into a plain string.

        The same rule as :meth:`_target_project`, and for the same reason: a
        non-string is a ``BAD_REQUEST`` rather than "treated as absent", because
        silently dropping a hint sends the call to a window the caller did not
        choose. Stripped, so a shell's stray whitespace cannot turn a correct
        instance id into a refusal.
        """
        if value is None:
            return ""
        if not isinstance(value, str):
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                "targetInstance must be an instance id string, got "
                f"{type(value).__name__}",
            )
        return value.strip()

    @staticmethod
    def _target_project(value: Any) -> str:
        """Validate the caller's ``targetProject`` hint into a plain string.

        A non-string is a ``BAD_REQUEST`` rather than "treated as absent": a
        caller that sent ``{"name": "test2"}`` meant to route somewhere, and
        silently dropping the hint would send the call to a window it did not
        choose — the failure this whole feature is about, arrived at through
        politeness.
        """
        if value is None:
            return ""
        if not isinstance(value, str):
            raise BridgeError(
                ErrorCodes.BAD_REQUEST,
                "targetProject must be a project name or uuid string, got "
                f"{type(value).__name__}",
            )
        return value.strip()

    # -- dispatch -------------------------------------------------------

    def _design_write_needs_identity(self, spec: Action) -> bool:
        """Whether this request must read the editor's identity before writing.

        True for every design write unless ``*`` is in force (577 / W-D1).
        ``*`` is the legacy full-allow switch (537A3), and freezing it is the
        point: an old caller must keep the exact frame sequence it had, and a
        round trip it never asked for is a new behaviour under an old name.

        Reads cannot change anything; navigation and ``sys.self_update`` move the
        focus or replace the connector, never a project byte. The probe itself
        is a read forwarded through :meth:`_forward`, which never takes the
        window's lock — so the fresh read can run inside it without recursion.
        """
        if spec.risk == "read" or not spec.design_write:
            return False
        return "*" not in (self.write_projects or frozenset())

    async def _read_identity_for_write(
        self, spec: Action, window: WindowConnection
    ) -> None:
        """Ask the routed window who it is, once, and refuse if it cannot say.

        **Called inside ``window.write_lock`` and nowhere else.** That placement
        is the whole fix for 566-D-1: ``window.project_name`` is a snapshot that
        the *previous* response refreshed, so reading it before the lock judges a
        call parked on the lock by a project the operator has already left. Read
        after the lock is taken, the answer is as fresh as the frame that follows
        it, which is the only ordering in which the gate describes the write it
        is gating.

        The success path **overwrites** the window's project from the answer, so
        the routing table, the audit line and the relayed context all move to the
        truth the editor just reported. Both halves are written as they came: the
        gate matches a name or a uuid, so a project the editor named only one way
        is still judged on that one half and on nothing stale beside it. An
        answer that names neither half is refused, never pasted over the snapshot
        as if it were a fact.

        Failure modes are deliberately not one thing:

        - an editor that does not have the action (``UNKNOWN_ACTION``) has **no
          identity capability**, which for a design write is the same danger as
          an unknown project — refused as ``WRITE_PROJECT_FORBIDDEN``;
        - ``TIMEOUT`` / ``DISCONNECTED`` / a connector-side error is a fact about
          *this call*, and rewriting it as a project refusal would tell the
          caller something safely false. Those codes pass through untouched.
        """
        try:
            payload = await self._forward(IDENTITY_ACTION, {}, ROLE_CLI, window)
        except BridgeError as exc:
            if exc.code != ErrorCodes.UNKNOWN_ACTION:
                raise
            raise self._identity_refusal(
                spec,
                window,
                "this connector does not answer sys.identity (an older build), so "
                "the project this write would land in cannot be read",
                failure="connector-without-identity",
            ) from None
        project, reason = _verified_identity(payload)
        if not (project[0] or project[1]):
            raise self._identity_refusal(
                spec, window, reason, failure="identity-unreadable"
            )
        window.project_name, window.project_uuid = project

    def _identity_refusal(
        self, spec: Action, window: WindowConnection, reason: str, *, failure: str
    ) -> BridgeError:
        """The refusal for "the editor could not prove which project this is".

        Same four facts as :meth:`_check_design_write`'s refusal — the action, the
        allowed set, the project as far as it is known, and that no design write
        left — plus the reason the identity read failed, because "cannot tell"
        has five different causes and the caller needs the one that happened.
        """
        allowed = self.write_projects or frozenset()
        rendered_allowed = ", ".join(sorted(allowed)) or "(none)"
        return BridgeError(
            ErrorCodes.WRITE_PROJECT_FORBIDDEN,
            f"{spec.name} is a design write, and the routed window's project "
            f"could not be read from the editor ({reason}); an unknown project "
            "is not a licence to write. "
            f"No design write was forwarded to the editor — the only frame this "
            f"call sent was the read-only {IDENTITY_ACTION} probe. Design writes "
            f"are allowed only for: {rendered_allowed}. To allow a project, list "
            "its name or uuid in BOARDWISE_WRITE_PROJECTS (comma-separated; '*' "
            "restores legacy full access).",
            {
                "action": spec.name,
                "project": None,
                "projectName": window.project_name or None,
                "projectUuid": window.project_uuid or None,
                "allowed": sorted(allowed),
                "risk": spec.risk,
                "identity": failure,
                "identityReason": reason,
            },
        )

    def _check_design_write(self, spec: Action, window: WindowConnection) -> None:
        """Refuse a design write into a project this daemon was not told to write.

        The gate exists because the alternatives all depend on somebody
        remembering: a prompt, a CLI flag, a plugin that forwards what it is
        given. 537A2 closed the *escape hatch* (``bridge call --read-only`` and
        the DSH plugin), while a plain ``bridge call`` or ``edit apply`` still
        reached any project the routed window had open. This is the one place
        every forwarded frame passes through, so the decision lives here.

        What is checked is ``risk`` **and** ``design_write``: reads cannot change
        anything, and the three non-design writes (``doc.open`` / ``doc.focus`` /
        ``sys.self_update``) are navigation or the connector replacing itself —
        they keep their old ``risk`` and their old gates. Everything else that
        is not a read is a design write and must name a project the operator
        allowed.

        Identity is the window's own claim (``projectName`` / ``projectUuid``),
        and since 577 that claim is **re-read from the editor inside the write
        lock** for every gated call (:meth:`_read_identity_for_write`), not taken
        from the last response's snapshot — 566-D-1 was exactly that snapshot
        being stale after a project switch. A window that named neither is still
        refused rather than assumed safe: "which project" being unknown is the
        same danger as "the wrong project", and refusing costs only a
        ``hello``-less connector's write.

        The refusal happens **after routing** (so the message can name the
        project actually selected) and **before the out-parameter is marked and
        before the design write is forwarded** (so a caller cannot report a write
        that never left the daemon). It names the action, the project, the
        allowed set and the fact that no design write was forwarded — the four
        things needed to fix it without reading this code. That last half is the
        precise claim: the read-only identity probe has already been sent on this
        path, so "nothing was forwarded" would be wrong in the one direction that
        makes a reader stop looking for the frame that did go out.
        """
        if spec.risk == "read" or not spec.design_write:
            return
        allowed = self.write_projects or frozenset()
        if "*" in allowed:
            return
        name = window.project_name or ""
        uuid = window.project_uuid or ""
        if any(
            _normalise_project_hint(value) in allowed for value in (name, uuid) if value
        ):
            return
        project = name or uuid
        if not project:
            project = (
                "(unknown project: the window named neither a project name nor "
                "a uuid)"
            )
        rendered_allowed = ", ".join(sorted(allowed)) or "(none)"
        raise BridgeError(
            ErrorCodes.WRITE_PROJECT_FORBIDDEN,
            f"{spec.name} is a design write, and the identity the editor reported "
            f"inside this window's write lock is {project!r}; design writes are "
            f"allowed only for: {rendered_allowed}. "
            f"No design write was forwarded to the editor — the only frame this "
            f"call sent was the read-only {IDENTITY_ACTION} probe. To allow a "
            "project, list its name or uuid in BOARDWISE_WRITE_PROJECTS "
            "(comma-separated; '*' restores legacy full access).",
            {
                "action": spec.name,
                "project": project,
                "projectName": name or None,
                "projectUuid": uuid or None,
                "allowed": sorted(allowed),
                "risk": spec.risk,
            },
        )

    async def handle_request(
        self,
        action: str,
        params: dict[str, Any],
        role: str,
        target_project: Any = "",
        routed: dict[str, Any] | None = None,
        target_instance: Any = "",
    ) -> Any:
        """Answer one request. Shared by the socket handler and the tests.

        ``target_project`` / ``target_instance`` are the caller's window hints —
        the frame's top-level ``targetProject`` / ``targetInstance`` (023) — and
        ``routed`` is an out-parameter that receives ``{"windowKey": …}`` once a
        window has been chosen: the handler writes the audit line and the relayed
        frame, so it is the caller that needs to know *which* window this request
        went to, and a return value cannot carry it (an error has one too).
        """
        spec = action_spec(action)
        if spec is None:
            raise BridgeError(ErrorCodes.UNKNOWN_ACTION, f"unknown action {action!r}")
        if spec.owner == "daemon":
            return self._local_action(action, role=role, params=params)
        params = self._gate_confirmation(spec, params)
        window = self.route(target_project, action, target_instance)
        # 537A3: the project gate sits between routing and the write lock. After
        # routing, because the refusal has to name the project that *would* have
        # been written; before `routed` is marked and before `_forward`, because
        # a refused call was not sent anywhere and must not read as if it was.
        #
        # 577 / W-D1: for a **design write** the gate moved inside the lock, and
        # with it a fresh read of the editor's identity — the snapshot in
        # `window.project_name` is refreshed only by responses, so a project
        # switch left the gate judging the previous project (566-D-1), and a call
        # parked on the lock would judge it even later. Reads, navigation,
        # `sys.self_update` and the `*` legacy switch keep this order exactly.
        fresh_identity = self._design_write_needs_identity(spec)
        if not fresh_identity:
            self._check_design_write(spec, window)
            if routed is not None:
                routed["windowKey"] = window.key
            if spec.risk == "read":
                return await self._forward(action, params, role, window)
        # Writes serialise **per window** and only per window (023 §per-window
        # 写互斥). One editor is a single thread of truth — two placements racing
        # inside one window is how a half-drawn page happens — while two windows
        # are two editors, and making them wait for each other would turn the
        # hub back into a queue. Reads never take the lock: `doc.list` cannot
        # corrupt anything.
        async with window.write_lock:
            # Liveness is re-read **after** the lock, not only at `route()`
            # (#57 §13). Waiting for the lock is the one thing here that has no
            # bound and no liveness check: a window can die while a call is
            # parked on it, and `send` on that closed socket raises
            # `ConnectionClosed` — neither a `BridgeError` nor a `TimeoutError`
            # — which `_on_frame`'s generic `except Exception` would report as
            # `INTERNAL`. That code tells the caller the write failed *safely*,
            # and a caller that believes it reports a half-drawn page as
            # untouched: precisely the failure `DISCONNECTED` exists to prevent
            # (§43). The queue position changes nothing about that fact — the
            # request is already routed and going to a window that is gone — so
            # the answer is the same one the in-flight case gets.
            if not window.is_open():
                raise BridgeError(
                    ErrorCodes.DISCONNECTED,
                    "connector disconnected while the call waited for the "
                    "window's write lock",
                )
            try:
                if fresh_identity:
                    # Inside the lock, immediately before the write: the answer
                    # describes the editor this frame is about to land in, not
                    # the one any earlier response described.
                    await self._read_identity_for_write(spec, window)
                    self._check_design_write(spec, window)
                    if routed is not None:
                        routed["windowKey"] = window.key
                return await self._forward(action, params, role, window)
            except (websockets.ConnectionClosed, OSError) as exc:
                # The re-check above is one instant old, and the socket can
                # still die inside `send`. Same fact, so the same code — and
                # **only** on this path: a *read* whose socket dies has a
                # different answer (`_forward`'s own `TIMEOUT`), and turning it
                # into `DISCONNECTED` here would be a decision about the read
                # path that nobody has made (#57 §13 says not to flip it
                # elsewhere).
                raise BridgeError(
                    ErrorCodes.DISCONNECTED,
                    "connector disconnected while the call was being sent",
                ) from exc

    def context_for_frame(self, routed: dict[str, Any] | None) -> dict[str, Any]:
        """The answering window's context, for the frame relayed back to the caller.

        Read *after* the call, deliberately: the connector refreshes its context
        in every response, so this is the window's state at the moment it ran the
        action — which is the fact a caller verifying "did that land in test2?"
        actually needs. Empty when no window was routed to (a routing refusal) or
        when the window named nothing.
        """
        key = str((routed or {}).get("windowKey") or "")
        window = self.windows.get(key) if key else None
        return context_of(window) if window is not None else {}

    def _routed_audit_fields(self, routed: dict[str, Any] | None) -> dict[str, Any]:
        """The audit fields naming the window a request was routed to.

        Every forwarded call records `windowKey` and, when the window named one,
        its project. "Which project did that write land in?" has to be answerable
        from the request's own line: the window may well be closed by the time
        anyone asks, and the alternative — reconstructing it from the `hello` and
        `disconnect` records around it — is the kind of inference that gets
        written down wrong.
        """
        key = str((routed or {}).get("windowKey") or "")
        if not key:
            return {}
        window = self.windows.get(key)
        fields: dict[str, Any] = {"windowKey": key}
        if window is not None and window.project_name:
            fields["projectName"] = window.project_name
        return fields

    def _gate_confirmation(self, spec: Action, params: dict[str, Any]) -> dict[str, Any]:
        """Enforce the document-lifecycle gate, and consume ``confirm`` either way.

        ``create`` actions bring a whole document into the project or take one
        away, and xianyuyijinban's hard rule is that either must be asked for
        first — so this is the **single** choke point, on the daemon, rather
        than a check each caller is trusted to repeat. The connector stays
        unaware of the concept: the parameter is stripped here so it never
        appears in a forwarded frame, which also means a connector-side action
        cannot be talked into creating or deleting something the daemon
        declined.

        The decision is keyed on ``risk``, **not** on whether the entry lists
        ``confirm`` among its params. Keying it on the params list would make
        the gate fail *open*: an entry that forgot to declare the parameter
        would silently never be refused. Missing documentation must not disable
        a gate — the self-consistency test asserts the declaration separately,
        so a caller can still discover the parameter from ``--help``.

        ``confirm is True`` (identity, not truthiness): ``"yes"``, ``1`` and
        ``"true"`` are all refused, because a gate that accepts anything
        truthy is a gate nobody can reason about.
        """
        forwarded = {key: value for key, value in params.items() if key != "confirm"}
        if spec.risk not in ("create", "dangerous"):
            return forwarded
        if params.get("confirm") is True:
            return forwarded
        if spec.risk == "create":
            reason = {
                "doc.delete_page": "deletes a schematic page and everything on it",
            }.get(spec.name, "creates a new document")
        else:
            # Per-action, because the tier's one sentence cannot describe them
            # all: `sys.set_document_source` neither replaces code nor reloads
            # anything, and the refusal must say what *this* action does
            # (found when the second dangerous action landed, 179-follow-up).
            reason = {
                "sys.self_update": "replaces running code or reloads the editor",
                "sys.set_document_source": (
                    "overwrites the active document's source text"
                ),
            }.get(spec.name, "has dangerous effects")
            reason = f"{reason} (dangerous tier)"
        raise BridgeError(
            ErrorCodes.CONFIRMATION_REQUIRED,
            f"{spec.name} {reason}; re-send with confirm: true "
            f"(got {params.get('confirm')!r}). Nothing was forwarded to the editor.",
            {"action": spec.name, "risk": spec.risk, "confirm": params.get("confirm")},
        )

    def _local_action(
        self,
        action: str,
        role: str = "",
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Answer a daemon-owned action (``ping``, ``pair.authorize``).

        **No hint is consulted.** Owner ``daemon`` is checked before routing
        (`handle_request`), so a daemon-owned action never resolves
        `targetProject`/`targetInstance` — and that is a fact callers have to
        know (188B 低6): ``ping`` carrying a **stale instance id** still answers
        `pong`, because nothing about the id was ever looked at. A pong is
        therefore evidence that *the daemon* is up, never that the named window
        is: window liveness is ``windows[]`` below, which is what
        `boardwise bridge status` prints.

        ``role`` and ``params`` exist because ``pair.authorize`` needs both, and
        they are **not** how the role is decided: `handle_request` passes the
        role the handshake authenticated, and that is the only caller with a role
        worth trusting. The default here is therefore the empty string — *no
        role* — and not ``ROLE_CLI``: a default of "the role that may authorise a
        pairing" is a hole waiting for the next daemon-owned action, because a
        helper that simply forgot to thread the role through would authorise one.
        ``ping`` is immune (it consults no role at all), and every other action
        below is guarded explicitly against a role it was not told, so a
        role-less call can only ever be refused. Callers that deliberately pass
        ``role="cli"`` — the tests' helper, and the socket path through
        `handle_request` — are unaffected.
        """
        if action == "ping":
            return {
                "pong": True,
                # The daemon's own version, so a caller can tell "the daemon
                # answering me" from "the daemon I or my CLI was built from".
                # `boardwise doctor` is that caller: the action catalogue is a
                # load-time constant, so a daemon left running across a
                # checkout answers the new actions with UNKNOWN_ACTION, and
                # this field is what turns that into a diagnosis.
                "version": BOARDWISE_VERSION,
                "connector": self.has_connector(),
                # Fingerprint only — `bridge status` prints this, and the log
                # panel and terminal are both places a secret must never reach.
                "pairedFingerprint": connector_fingerprint(
                    load_connector_token(self.home)
                ),
                # Every online window, oldest first (023) — what `bridge status`
                # renders, and what a caller reads to decide which window to
                # address. This was one `activeInstance` plus a `recentRejections`
                # list before the hub existed; the rejections are gone because
                # nobody is turned away any more, and the list of *reachable*
                # windows is strictly better information than a list of the ones
                # that were not.
                "windows": [window.as_status() for window in self.live_windows()],
            }
        if action == "pair.authorize":
            # 549: the grant is the user's decision, so only the CLI token may
            # mint it. A connector authorising its own pairing would be
            # trust-on-first-use with an extra step — and a *page* holding the
            # CLI token is a different (already lost) game.
            if role != ROLE_CLI:
                self.audit(action=AUDIT_PAIR_AUTHORIZE, role=role or "-", ok=False,
                           error="role may not authorise a pairing")
                raise BridgeError(
                    ErrorCodes.BAD_REQUEST,
                    f"role {role!r} may not authorise a connector pairing; "
                    "'pair.authorize' belongs to the CLI ('boardwise bridge pair "
                    "<CODE>'). Nothing was authorised",
                    {"pairCodeRequired": True, "reason": "role-not-allowed",
                     "role": role},
                )
            return self._authorize_pairing(params or {})
        # 192C §7: any daemon-owned action this build does not know used to get
        # the hello handshake's sentence ("hello may only be sent once"), which is
        # a fact about a *protocol phase* — and about `hello`. The honest answer
        # is that this daemon's action table has no such owner action, which is
        # what a newer CLI talking to a daemon left running across an upgrade
        # gets: the table is a load-time constant, so the fix is to end the old
        # process and let the next command start a fresh daemon.
        raise BridgeError(
            ErrorCodes.UNKNOWN_ACTION,
            f"unknown daemon action {action!r} — this daemon's action table is a "
            "load-time constant, so a daemon started before this build does not "
            "have it: end the old daemon process (taskkill) and run any bridge "
            "command — the next one starts a fresh daemon",
        )

    async def _forward(
        self,
        action: str,
        params: dict[str, Any],
        role: str,
        window: WindowConnection,
    ) -> Any:
        """Send one action to **one window** and wait for that window's answer.

        The window is handed in by :meth:`handle_request` rather than looked up
        here, so the routing decision and the send cannot disagree — and so a
        request can never be written into a socket whose per-window lock nobody
        took.
        """
        if role != ROLE_CLI:
            raise BridgeError(
                ErrorCodes.BAD_REQUEST, f"role {role!r} may not call editor actions"
            )
        request_id = f"{action}-{secrets.token_hex(4)}"
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self.pending[request_id] = PendingCall(action=action, window=window, future=future)
        window.routed += 1
        window.touch()
        try:
            await window.websocket.send(request_frame(action, params, id=request_id))
            frame = await asyncio.wait_for(future, timeout=timeout_for(action))
        except asyncio.TimeoutError:
            raise BridgeError(
                ErrorCodes.TIMEOUT,
                f"{action} timed out after {timeout_for(action):.0f}s",
            ) from None
        finally:
            self.pending.pop(request_id, None)
        if frame.get("ok"):
            return frame.get("data")
        error = frame.get("error") or {}
        raise BridgeError(
            str(error.get("code") or ErrorCodes.CONNECTOR_ERROR),
            str(error.get("message") or "connector failed"),
            error.get("detail"),
        )

    def resolve_connector_response(
        self,
        frame: dict[str, Any],
        window: WindowConnection | None = None,
    ) -> bool:
        """Hand a connector frame to whoever is waiting for it.

        ``window`` is the hub entry the frame arrived on. When it is given, the
        answer is accepted **only** if it came from the window the request went
        to (023): with several windows open, the request id is a correlation hint
        rather than a proof, and a second window answering the first window's
        call would arrive looking exactly like a correct answer. Returns whether
        the frame resolved anything.
        """
        call = self.pending.get(str(frame.get("id")))
        if call is None or call.future.done():
            return False
        if window is not None and call.window is not window:
            return False
        call.future.set_result(frame)
        return True

    # -- audit ----------------------------------------------------------

    def audit(self, **fields: Any) -> None:
        """Append one JSON line. Never raises: logging must not break a call."""
        append_audit(self.home, **fields)

    # -- socket ---------------------------------------------------------

    async def handler(self, websocket: ServerConnection) -> None:
        """Audit `connect` / `disconnect` around one socket's whole life.

        The `disconnect` record is written from a single `finally`, so *every*
        way a socket can end — banner refused, no hello, bad token, clean
        close — produces a matching pair. Getting this wrong cost real
        debugging time in task 004b: "did the editor ever connect, and if so
        what happened to it?" has to be answerable from the log alone, and a
        missing record is indistinguishable from a connection that never was.
        """
        connection = Connection()
        peer = _peer_of(websocket)
        headers = client_headers(websocket)
        # Checked before the banner, so a peer we refuse is refused at the
        # handshake rather than after being told what this daemon is.
        if not check_origin(headers):
            self.audit(action="connect", role="-", ok=False, peer=peer,
                       error="origin refused", **headers)
            try:
                await websocket.close()
            except (websockets.ConnectionClosed, OSError):
                pass
            return
        # Audited before anything else: when a real editor fails to connect,
        # "did a TCP connection even arrive?" is the first question, and the
        # audit log is the only place that answers it. The Origin/User-Agent
        # are recorded here as evidence for task 004d's rule (task 004c).
        self.audit(action="connect", role="-", ok=True, peer=peer, **headers)
        try:
            await self._serve(websocket, connection, peer)
        except (websockets.ConnectionClosed, OSError):
            pass
        finally:
            # The window leaves the hub here and nowhere else, so *every* way a
            # socket can end — clean close, bad token, gone peer, editor reload —
            # takes it out of the routing table. A connection that is still in
            # the table after its socket died is a request that will be sent into
            # nothing.
            window = self._drop_socket(connection, websocket)
            # Only this socket's calls fail. With one connector, "the connector
            # disconnected" could fail them all; with a hub, failing another
            # window's in-flight call because a *different* window closed would
            # invent a failure that never happened.
            #
            # `DISCONNECTED`, not `CONNECTOR_ERROR` (#43): the request is already
            # on the wire, so nobody will ever learn whether the editor acted on
            # it. `CONNECTOR_ERROR` means the connector *answered* and refused —
            # an outcome, and a safe one to report as "not done". This is the
            # same fact the client reports when the daemon connection itself dies,
            # and a write whose answer never arrived may still have landed, so
            # callers read the document back instead of concluding "nothing was
            # written".
            for call in list(self.pending.values()):
                if call.window.websocket is websocket and not call.future.done():
                    call.future.set_exception(
                        BridgeError(
                            ErrorCodes.DISCONNECTED,
                            "connector disconnected while the call was in flight",
                        )
                    )
            self.audit(action="disconnect", role=connection.role or "-", ok=True,
                       peer=peer, actions=connection.seen_actions,
                       **({"instanceId": connection.instance_id}
                          if connection.instance_id else {}),
                       **({"windowKey": window.key} if window is not None else {}),
                       # The window's project and page *as last known*, recorded
                       # at the moment it leaves: the audit is where the identity
                       # of a window that has since closed survives — which is
                       # what makes "that write went to the window on 反激辅助电源"
                       # checkable after the fact.
                       **({"projectName": window.project_name or None,
                           "projectUuid": window.project_uuid or None,
                           "pageUuid": window.page_uuid or None,
                           "pageType": window.page_type or None,
                           "routed": window.routed}
                          if window is not None else {}))

    async def _serve(self, websocket: ServerConnection, connection: Connection, peer: str) -> None:
        """Banner, handshake, then serve frames until the socket closes."""
        # Speak first. The editor's socket API gives no connect callback we can
        # rely on (task 004b: our hello used to be sent from that callback and
        # never went out), so the connector cannot know the socket is up until
        # something arrives on it. This frame is that something.
        try:
            await websocket.send(banner_frame())
        except (websockets.ConnectionClosed, OSError):
            self.audit(action="connect", role="-", ok=False, peer=peer,
                       error="banner refused")
            return

        try:
            authenticated, pair_code_used = await self._handshake(websocket, peer)
        except asyncio.TimeoutError:
            # Silence now means something specific: the client got our banner
            # and did not answer, so the fault is on its side of the wire.
            reason = f"no hello within {HELLO_TIMEOUT:.0f}s"
            self.audit(action="hello", role="-", ok=False, peer=peer,
                       error=ErrorCodes.UNAUTHENTICATED, reason=reason)
            await self._close(websocket, ErrorCodes.UNAUTHENTICATED, reason)
            return
        except BridgeError as exc:
            # The refusal's machine-readable half goes into the *audit* as well
            # as to the socket: `reason` is what an operator greps for, and (for
            # a pairing refusal) it is the only place the failure count is
            # written down now that the count is no longer a budget — see
            # :meth:`_require_pair_grant`. Server-side only; the wire copy is
            # filtered by :meth:`_close`.
            self.audit(action="hello", role="-", ok=False, peer=peer, error=exc.code,
                       **self._refusal_audit_fields(exc))
            await self._close(websocket, exc.code, exc.message, exc.detail)
            return
        except (websockets.ConnectionClosed, OSError):
            self.audit(action="hello", role="-", ok=False, peer=peer,
                       error="closed before hello")
            return

        # Copied into the object the caller's `finally` audits, so the close
        # record names the role instead of a bare "-".
        connection.role = authenticated.role
        connection.client = authenticated.client
        connection.protocol = authenticated.protocol
        connection.connector_version = authenticated.connector_version
        connection.authenticated = True
        connection.instance_id = authenticated.instance_id
        connection.instance_id_source = authenticated.instance_id_source
        # Same reason as the instance id above: the handshake parsed these off
        # the `hello` params, and this is the object the rest of the daemon
        # (the hub, `status`, the audit) reads them from (021 §2.3). 023 added
        # the page, which cannot be known at handshake time — no action has run
        # yet — so it starts empty and is filled by the first response context.
        connection.project_name = authenticated.project_name
        connection.project_uuid = authenticated.project_uuid

        # Every authenticated connector is registered (023), before the ack goes
        # out, exactly where the single-active guard used to run. There is no
        # check-then-install pair left to keep atomic: registering cannot
        # conflict with registering, so a second window arriving in the same
        # instant as the first just... registers. What 018 defended (a write
        # landing in a project nobody chose) is now defended by *routing*: the
        # caller names the window, and an unnamed request among several is
        # refused rather than resolved.
        if connection.role == ROLE_CONNECTOR:
            self.register(websocket, connection, peer)

        await websocket.send(response_frame("hello", {
            "role": connection.role,
            "protocol": PROTOCOL_VERSION,
            "serverTime": time.time(),
            # The daemon's own version (187c), the same field `ping` carries and
            # for the same reason: a caller must be able to tell the daemon that
            # is *answering* from the one it was built from. `ping` alone made
            # that a second round trip, and a caller that never takes it (every
            # command that is not `status`) went on talking to a daemon whose
            # action catalogue is a load-time constant. Present here, read by
            # `bridge.client` on the handshake every command already performs.
            "version": BOARDWISE_VERSION,
            # What the daemon has on file for this connector, so the editor can
            # show the same fingerprint in `About…` that `bridge status` shows.
            # A fingerprint and not the token: this frame is logged, and the
            # token is the only secret in the system that must never be.
            "paired": load_connector_token(self.home) is not None,
            "fingerprint": connector_fingerprint(
                load_connector_token(self.home)
            ),
            # The oldest connector build this daemon works with, so a build that
            # is too old can say so in the editor instead of failing later at
            # some unrelated action (018 §A/§B). Announced, not enforced: the
            # refusal path for a *version* would have to run before the token is
            # checked, and a version comparison is not a reason to hang up on a
            # connector that still works.
            "minConnectorVersion": MIN_CONNECTOR_VERSION,
            # Whether **this** handshake wrote the pairing record through a
            # grant (549), which is the only moment the connector's public code
            # is spent. The connector answers by minting the next code; a
            # reconnect with the token it already held says `false`, so a
            # working pairing is not asked to retire a code nobody used. An
            # older daemon does not send the field at all, and "absent" must keep
            # meaning "nothing was claimed" — a connector that read absence as
            # `true` would rotate on every reconnect, and one that read it as
            # `false` (which it is) simply keeps the code it has.
            "pairCodeUsed": pair_code_used,
            # How many windows this daemon is holding after this one joined
            # (023), so the extension can *tell the user* that other windows are
            # connected instead of discovering it when a call comes back
            # WINDOW_UNSPECIFIED. Reported, not acted on: deciding which window a
            # caller meant is the daemon's business, not the connector's.
            "windowsOnline": len(self.live_windows()),
            # The hub key this connection registered under, so the editor can name
            # itself the way the daemon (and `bridge status`) does — including the
            # ``~2`` suffix when a second socket claimed the same instance id.
            "windowKey": connection.window_key or None,
        }))

        try:
            async for raw in websocket:
                await self._on_frame(websocket, connection, raw)
        except websockets.ConnectionClosed:
            pass

    async def _on_frame(self, websocket: ServerConnection, connection: Connection, raw: Any) -> None:
        started = time.perf_counter()
        try:
            frame = decode_frame(raw)
        except BridgeError as exc:
            await websocket.send(error_frame(None, exc))
            return

        # A connector frame carrying ok= is an answer to something we sent. It
        # also carries that window's live context (023), which is merged here —
        # the one moment the daemon learns anything new about a window it did not
        # ask about.
        if connection.role == ROLE_CONNECTOR and "ok" in frame:
            window = self.window_of(connection, websocket)
            if window is not None:
                self.apply_response_context(window, frame)
            self.resolve_connector_response(frame, window)
            return

        action = str(frame.get("action") or "")
        frame_id = frame.get("id")
        params = frame.get("params") or {}
        if not isinstance(params, dict):
            params = {}
        connection.seen_actions.append(action)
        routed: dict[str, Any] = {}
        try:
            data = await self.handle_request(
                action,
                params,
                connection.role,
                frame.get("targetProject", ""),
                routed,
                frame.get("targetInstance", ""),
            )
        except BridgeError as exc:
            self.audit(action=action, role=connection.role, ok=False, error=exc.code,
                       ms=round((time.perf_counter() - started) * 1000, 1),
                       **self._routed_audit_fields(routed))
            await websocket.send(error_frame(
                frame_id, exc, context=self.context_for_frame(routed)))
            return
        except Exception as exc:  # never let a handler kill the socket loop
            self.audit(action=action, role=connection.role, ok=False,
                       error=ErrorCodes.INTERNAL, ms=round((time.perf_counter() - started) * 1000, 1),
                       **self._routed_audit_fields(routed))
            await websocket.send(error_frame(frame_id, BridgeError(
                ErrorCodes.INTERNAL, f"{type(exc).__name__}: {exc}"),
                context=self.context_for_frame(routed)))
            return
        self.audit(action=action, role=connection.role, ok=True,
                   ms=round((time.perf_counter() - started) * 1000, 1),
                   **self._routed_audit_fields(routed))
        await websocket.send(response_frame(
            frame_id, data, context=self.context_for_frame(routed)))

    def _refusal_audit_fields(self, exc: BridgeError) -> dict[str, Any]:
        """The server-side half of a refused handshake, for the audit line.

        A pairing refusal says why in its ``detail.reason``, and that reason plus
        the record's fingerprint and the current failure count are what an
        operator needs to answer "why is my editor not pairing?" from the log
        alone. None of it is on the wire — :meth:`_close` filters the detail to
        two keys — because the socket that gets it has authenticated nothing.
        """
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        if not detail.get("pairCodeRequired"):
            return {}
        fields: dict[str, Any] = {
            "pairCodeRequired": True,
            "reason": detail.get("reason"),
            "pairedFingerprint": connector_fingerprint(
                load_connector_token(self.home)
            ),
        }
        grant = self.pair_grant
        if grant is not None:
            # Diagnostic only (549 red-team): the count never invalidates the
            # grant, so it is recorded rather than acted on.
            fields["pairCodeFailures"] = grant.failures
        return fields

    async def _close(self, websocket: ServerConnection, code: str, message: str,
                     detail: Any = None) -> None:
        # `detail` reaches the wire through an **allowlist**, and this is the one
        # place that decides what a refused handshake may say. The connector acts
        # on it, not on the sentence — a pairing refused for a missing
        # authorisation says so in `detail.pairCodeRequired` / `detail.reason`
        # (549), and a frame that dropped them would leave the editor showing a
        # bare "not authenticated" for a problem whose fix is one command away.
        #
        # But this frame goes to a socket that has authenticated *nothing*, so
        # everything in it is handed to whoever asked. The fingerprints of the
        # record before and after an authorisation describe the pairing state;
        # an attempt count says how far along someone else's guessing is. Those
        # were in the detail once, which is why the filter is here and not at the
        # call sites: one gate cannot be forgotten by the next refusal, and a
        # refusal that grows a new field still ships only what is listed.
        detail = _wire_detail(code, detail)
        try:
            await websocket.send(error_frame(None, BridgeError(code, message, detail)))
        except (websockets.ConnectionClosed, OSError):
            return
        try:
            await websocket.close()
        except (websockets.ConnectionClosed, OSError):
            pass


def _tokens_equal(provided: Any, expected: str) -> bool:
    return isinstance(provided, str) and secrets.compare_digest(provided, expected)


def _peer_of(websocket: Any) -> str:
    """Best-effort ``host:port`` of the far end, for the audit log.

    Deliberately not a security control — it is only there so that "the
    editor never connected" can be distinguished from "it connected and said
    nothing", which is the difference that mattered during task 004b.
    """
    address = getattr(websocket, "remote_address", None)
    if isinstance(address, tuple) and len(address) >= 2:
        return f"{address[0]}:{address[1]}"
    return "-"


def _major(version: str) -> str:
    return version.split(".")[0]


def _socket_is_open(websocket: Any) -> bool:
    """Whether a socket is still usable, per ``websockets``' own state.

    Used instead of "is the attribute set" everywhere the daemon asks whether a
    connector is *attached* (018 §A, and every hub question in 023). The two are
    not the same: the socket dies the moment the peer goes away, while its hub
    entry is only removed when the handler reaches its ``finally`` — and the new
    window arrives inside that gap, which is precisely the reload the routing has
    to keep working through.

    Unknown state counts as open. A socket object with no ``state`` is either an
    older ``websockets`` or a test double, and inventing "closed" for it would
    turn a missing attribute into a vanished window.
    """
    state = getattr(websocket, "state", None)
    if state is None:
        return True
    return str(getattr(state, "name", state)).upper() == "OPEN"


def _instance_identity(params: dict[str, Any]) -> tuple[str, str]:
    """The connector instance id for one connection, and where it came from.

    A connector built before 018 §A sends no ``instanceId``. It must still
    connect — refusing an older editor would break every existing install — so
    the daemon invents an id for **this connection**. The second element of the
    pair says so, because the two are not equally strong evidence: a claimed id
    can tell two windows apart for as long as they live, an invented one can only
    name a socket. In the hub (023) this id is also the connection's key, which is
    why an invented one is spelled ``conn-…``: a key that looked like a claimed
    instance id would hide which windows the daemon can actually tell apart.
    """
    claimed = params.get("instanceId")
    if isinstance(claimed, str) and claimed.strip():
        return claimed.strip(), "hello"
    return f"conn-{secrets.token_hex(8)}", "connection"


def _project_identity(params: dict[str, Any]) -> tuple[str, str]:
    """The project the connecting window reported in ``hello`` (021 §2.3).

    Two optional strings, and their absence means absence. There is nothing to
    fall back to: the daemon's own view of "the current project" is the project
    of whichever window a request was routed to, so filling a blank in with it
    would attribute one window's project to another — the exact confusion this
    field exists to remove, and with several windows in the hub a *guess* about
    the project is a routing decision made out of nothing. Anything that is not a
    non-empty string is treated as not sent, which is also how an old connector
    (neither field) and a newer one that could not read its project arrive here.
    """
    def read(key: str) -> str:
        value = params.get(key)
        return value.strip() if isinstance(value, str) else ""

    return read("projectName"), read("projectUuid")


def _clock(value: Any) -> str:
    """A timestamp as local wall-clock, or ``?`` when it is missing or absurd."""
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(value)))
    except (TypeError, ValueError, OSError, OverflowError):
        return "?"


# --------------------------------------------------------------------------
# entry points
# --------------------------------------------------------------------------


async def start_server(
    daemon: BridgeDaemon,
    host: str = DEFAULT_HOST,
    port: int = 0,
) -> Any:
    """Start listening and return the ``websockets`` server object.

    ``port=0`` asks the OS for a free port — what the tests use, so they never
    collide with a real daemon on 61190.
    """
    return await serve(
        daemon.handler,
        host,
        port,
        max_size=MAX_FRAME_BYTES,
        ping_interval=None,  # the connector has its own heartbeat
    )


async def serve_forever(
    daemon: BridgeDaemon,
    host: str = DEFAULT_HOST,
    port: int | None = None,
    on_ready: Callable[[int], Awaitable[None]] | None = None,
) -> None:
    """Run until cancelled. Used by ``boardwise bridge start``."""
    server = await start_server(daemon, host, port if port is not None else resolve_port())
    actual = _bound_port(server)
    if on_ready is not None:
        await on_ready(actual)
    try:
        await server.wait_closed()
    except asyncio.CancelledError:
        server.close()
        await server.wait_closed()
        raise


def _bound_port(server: Any) -> int:
    sockets = getattr(server, "sockets", None) or []
    for sock in sockets:
        return int(sock.getsockname()[1])
    return 0
