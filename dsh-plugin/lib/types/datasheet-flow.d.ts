/**
 * 701B: the **datasheet hard flow** — a review that still depends on `N`
 * datasheets may not be delivered as final until every one of them is either
 * resolved or carries a named, declared attempt.
 *
 * 555 gave a checkup a batch `parts hunt`; 701A taught that hunt to accept a
 * per-part declaration (`--apply-attempts`, outcomes `search-unresolved` /
 * `read-unresolved`, `parts[].attempt.trust = "agent-declared"`). Neither made
 * the hunt *mandatory*: a model could run a checkup, see forty
 * `needs_datasheet` rows, and hand the report over. This module closes that
 * hole with one `tools/pre-execute` refusal on exactly one call shape — a
 * `boardwise_review_finalize` **without** a `stage`:
 *
 * 1. **Only what the report says decides anything.** `<out>/report.json` is read
 *    through `ctx.fs` (never `node:fs`): `needs_datasheet` missing, not an
 *    array, or empty means the old finalize behaviour, byte for byte. The
 *    report is the review's own statement of what it still depends on; a
 *    hand-written hunt report cannot add a dependency and a delete it.
 * 2. **A hunt only counts when the Session booked it.** The projection below
 *    folds `tool/call` + `tool/result` for `boardwise_parts_hunt` and books a
 *    hunt only when *all* of these hold: the result message is not an error, its
 *    text carries `boardwise_parts_hunt: exit 0`, the text reports
 *    `hunt-report.json: … [present]` **for this hunt's own `out`**, and the call
 *    named a `fromReport` — the hunt is then bound to that report's **parent
 *    directory** key. Calling the tool, an exit 2, a MISSING artifact, another
 *    report, another `out` and another Session are all "no hunt".
 * 3. **The newest hunt is re-read from disk.** A booked hunt is only a pointer:
 *    the gate re-reads `<hunt out>/hunt-report.json` and classifies every
 *    `parts[]` row against the outcome vocabulary 520/555/701A froze. Nothing
 *    here re-judges a part; it reads the CLI's own answer.
 * 4. **A declaration is not a success.** `search-unresolved` / `read-unresolved`
 *    let the delivery through only with the matching `stage`, the frozen
 *    `trust: "agent-declared"`, a non-empty `reason` and at least one non-empty
 *    `evidence` string. Passing this gate authorizes an **incomplete delivery**
 *    — never a board-level pass, and never a claim that a datasheet was found.
 * 5. **Everything unprovable fails closed**: no Session, a projection state that
 *    cannot be read, a report that cannot be read or parsed, a hunt report that
 *    vanished. A partial mount (no `ctx.fs`) gets no gate at all rather than one
 *    that cannot decide — the same rule 537D3b/541R3 apply.
 *
 * Staged finalizes (`stage: initial|partial`) and every other tool — including
 * `boardwise_parts_hunt` itself, so the way to satisfy the gate is never blocked
 * by it — take `next()` untouched.
 *
 * @module
 */
import type { Context } from '@deepseek-ai/cordis';
import type { PreToolDecision, ToolExecution } from '@deepseek-ai/dsh-tools';
import type { Session } from '@deepseek-ai/dsh-session';
import type { DeliveryFileSystem } from './review-delivery.ts';
/** The one tool whose completed runs are booked. Nothing else is folded. */
export declare const PARTS_HUNT_TOOL = "boardwise_parts_hunt";
/** The checkup report: the only authority on what a review still depends on. */
export declare const CHECKUP_REPORT_FILE = "report.json";
/** The hunt's own report: re-read every time, never trusted from the tool text. */
export declare const HUNT_REPORT_FILE = "hunt-report.json";
/** The one line `executeCli` writes for a completed run. Exit 0 only. */
export declare const HUNT_EXIT_ZERO_MARKER = "boardwise_parts_hunt: exit 0";
/** The cordis waterfall the gate is mounted on. */
export declare const DATASHEET_FLOW_EVENT = "tools/pre-execute";
/** The host-only projection this module registers. */
export declare const DATASHEET_FLOW_PROJECTION_KEY = "boardwiseDatasheetFlow";
/** Bumped only when the serialized state or its fold changes. */
export declare const DATASHEET_FLOW_STATE_VERSION = 1;
/** How many booked hunts one Session keeps (the newest is the one checked). */
export declare const DATASHEET_FLOW_HISTORY = 8;
/** How many `tool/call`s may wait for their result before the oldest is dropped. */
export declare const DATASHEET_FLOW_PENDING_LIMIT = 32;
/** Read window: `readByteRange` bounds the transfer, not the file. */
export declare const DATASHEET_FLOW_CHUNK_BYTES = 1048576;
/** A report larger than this is refused rather than buffered. */
export declare const DATASHEET_FLOW_MAX_BYTES: number;
/** The only trust tier an attempt may claim; anything else is not a declaration. */
export declare const DATASHEET_ATTEMPT_TRUST = "agent-declared";
/** Outcomes that close a part: nothing is owed and nothing was declared. */
export declare const DATASHEET_RESOLVED_OUTCOMES: readonly ['no-identity', 'extracted', 'cached', 'facts-accepted'];
/** Outcomes whose next step is a `url` answer or a `search` attempt. */
export declare const DATASHEET_SEARCH_OUTCOMES: readonly ['needs-search', 'service-unknown', 'pdf-unavailable', 'no-pdf-url', 'download-failed'];
/** Outcomes whose next step is a `claims` row or a `read` attempt. */
export declare const DATASHEET_READ_OUTCOMES: readonly ['no-facts', 'parse-failed', 'facts-rejected'];
/** A declared search that found nothing — usable only with a real declaration. */
export declare const DATASHEET_SEARCH_UNRESOLVED = "search-unresolved";
/** A declared read that produced nothing — usable only with a real declaration. */
export declare const DATASHEET_READ_UNRESOLVED = "read-unresolved";
/** `--offline` naming an address it would fetch: a re-run without the flag. */
export declare const DATASHEET_DEFERRED_ONLINE = "deferred-online";
/** The designator is not on this board: no declaration can fix that. */
export declare const DATASHEET_UNKNOWN_DESIGNATOR = "unknown-designator";
/** One hunt the Session actually completed and bound to a report directory. */
export interface DatasheetHuntRecord {
    readonly callId: string;
    /** Unix epoch milliseconds of the booking `tool/result` event. */
    readonly time: number;
    readonly step: number;
    /** The absolute `out` (the hunt directory holding the four artifacts). */
    readonly out: string;
    /** `directoryKeyOf(resolve(out))` — the hunt directory's key. */
    readonly outKey: string;
    /** The absolute parent directory of `fromReport`, or null when none was given. */
    readonly reportDir: string | null;
    /** Its directory key: the only thing that can bind a hunt to a review. */
    readonly reportKey: string | null;
}
/** A `boardwise_parts_hunt` call that has not produced its result yet. */
export interface DatasheetFlowPendingCall {
    readonly out: string | null;
    readonly reportDir: string | null;
    readonly step: number;
    readonly time: number;
}
/** The complete host-only state: the hunts this Session booked, newest last. */
export interface BoardwiseDatasheetFlowState {
    readonly version: typeof DATASHEET_FLOW_STATE_VERSION;
    readonly hunts: DatasheetHuntRecord[];
    readonly pending: Record<string, DatasheetFlowPendingCall>;
}
declare module '@deepseek-ai/dsh-session-projection/types' {
    interface SessionProjectionStateMap {
        /** 701B: host-only fold of the Session's completed datasheet hunts. */
        boardwiseDatasheetFlow: BoardwiseDatasheetFlowState;
    }
}
/** The `tools/pre-execute` listener shape (the registry waterfall contract). */
export type DatasheetFlowListener = (exec: ToolExecution, next: () => Promise<PreToolDecision>) => Promise<PreToolDecision>;
/** The gate's read face over the flow projection. */
export interface DatasheetFlowReader {
    stateOf(session: Session): BoardwiseDatasheetFlowState | undefined;
}
/** 0.2.1's synchronous reader, 0.2.2's pending registration, or a partial mount. */
export type DatasheetFlowProjectionRegistration = DatasheetFlowReader | Promise<DatasheetFlowReader | undefined> | undefined;
/** The slice of `ctx.workingDirectory` this gate uses. */
export interface DatasheetWorkingDirectory {
    get(session: Session): string;
}
/** Everything the listener needs; production `inject` guarantees all of them. */
export interface DatasheetFlowServices {
    readonly flow: DatasheetFlowReader;
    readonly fs: DeliveryFileSystem;
    readonly workingDirectory?: DatasheetWorkingDirectory;
}
/**
 * Register the host-only flow projection.
 *
 * The two harness versions differ exactly as in 537D3a/541R3: 0.2.1's `register`
 * answers a then-only awaitable **disposer**, 0.2.2's answers a full promise of
 * a ready handle, and only the full promise face is awaited.
 */
export declare function registerDatasheetFlowProjection(ctx: Context): DatasheetFlowProjectionRegistration;
/**
 * Mount the gate on the root context. A partial mount without `ctx.fs` gets no
 * gate at all: this flow can only be judged by reading two files, so a mount
 * that cannot read them would refuse every delivery instead of a negligent one.
 */
export declare function mountDatasheetFlowGate(ctx: Context, services: DatasheetFlowServices): (() => boolean) | undefined;
/**
 * Build the listener itself, so a test (or the main agent's independent
 * verification) can drive it without a Context.
 */
export declare function createDatasheetFlowGate(services: DatasheetFlowServices): DatasheetFlowListener;
