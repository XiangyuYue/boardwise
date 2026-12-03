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

import type { Context } from '@deepseek-ai/cordis'
import type { PreToolDecision, ToolExecution } from '@deepseek-ai/dsh-tools'
import type { Session, SessionEvent } from '@deepseek-ai/dsh-session'
import type { SessionProjectionRegistry } from '@deepseek-ai/dsh-session-projection'
import { dirname, join, resolve } from 'node:path'
import { isDeepStrictEqual } from 'node:util'
import { z } from 'zod'
import type { DeliveryFileSystem, DeliveryTarget } from './review-delivery.ts'
import { REVIEW_FINALIZE_TOOL, directoryKeyOf, hasPromiseFace } from './review-finalize.ts'
import { text } from './transport.ts'

/** The one tool whose completed runs are booked. Nothing else is folded. */
export const PARTS_HUNT_TOOL = 'boardwise_parts_hunt'
/** The checkup report: the only authority on what a review still depends on. */
export const CHECKUP_REPORT_FILE = 'report.json'
/** The hunt's own report: re-read every time, never trusted from the tool text. */
export const HUNT_REPORT_FILE = 'hunt-report.json'
/** The one line `executeCli` writes for a completed run. Exit 0 only. */
export const HUNT_EXIT_ZERO_MARKER = 'boardwise_parts_hunt: exit 0'
/** The cordis waterfall the gate is mounted on. */
export const DATASHEET_FLOW_EVENT = 'tools/pre-execute'
/** The host-only projection this module registers. */
export const DATASHEET_FLOW_PROJECTION_KEY = 'boardwiseDatasheetFlow'
/** Bumped only when the serialized state or its fold changes. */
export const DATASHEET_FLOW_STATE_VERSION = 1
/** How many booked hunts one Session keeps (the newest is the one checked). */
export const DATASHEET_FLOW_HISTORY = 8
/** How many `tool/call`s may wait for their result before the oldest is dropped. */
export const DATASHEET_FLOW_PENDING_LIMIT = 32
/** Read window: `readByteRange` bounds the transfer, not the file. */
export const DATASHEET_FLOW_CHUNK_BYTES = 1_048_576
/** A report larger than this is refused rather than buffered. */
export const DATASHEET_FLOW_MAX_BYTES = 32 * 1024 * 1024
/** The only trust tier an attempt may claim; anything else is not a declaration. */
export const DATASHEET_ATTEMPT_TRUST = 'agent-declared'

/** Outcomes that close a part: nothing is owed and nothing was declared. */
export const DATASHEET_RESOLVED_OUTCOMES = ['no-identity', 'extracted', 'cached', 'facts-accepted'] as const
/** Outcomes whose next step is a `url` answer or a `search` attempt. */
export const DATASHEET_SEARCH_OUTCOMES = [
  'needs-search',
  'service-unknown',
  'pdf-unavailable',
  'no-pdf-url',
  'download-failed',
] as const
/** Outcomes whose next step is a `claims` row or a `read` attempt. */
export const DATASHEET_READ_OUTCOMES = ['no-facts', 'parse-failed', 'facts-rejected'] as const
/** A declared search that found nothing — usable only with a real declaration. */
export const DATASHEET_SEARCH_UNRESOLVED = 'search-unresolved'
/** A declared read that produced nothing — usable only with a real declaration. */
export const DATASHEET_READ_UNRESOLVED = 'read-unresolved'
/** `--offline` naming an address it would fetch: a re-run without the flag. */
export const DATASHEET_DEFERRED_ONLINE = 'deferred-online'
/** The designator is not on this board: no declaration can fix that. */
export const DATASHEET_UNKNOWN_DESIGNATOR = 'unknown-designator'

/** One hunt the Session actually completed and bound to a report directory. */
export interface DatasheetHuntRecord {
  readonly callId: string
  /** Unix epoch milliseconds of the booking `tool/result` event. */
  readonly time: number
  readonly step: number
  /** The absolute `out` (the hunt directory holding the four artifacts). */
  readonly out: string
  /** `directoryKeyOf(resolve(out))` — the hunt directory's key. */
  readonly outKey: string
  /** The absolute parent directory of `fromReport`, or null when none was given. */
  readonly reportDir: string | null
  /** Its directory key: the only thing that can bind a hunt to a review. */
  readonly reportKey: string | null
}

/** A `boardwise_parts_hunt` call that has not produced its result yet. */
export interface DatasheetFlowPendingCall {
  readonly out: string | null
  readonly reportDir: string | null
  readonly step: number
  readonly time: number
}

/** The complete host-only state: the hunts this Session booked, newest last. */
export interface BoardwiseDatasheetFlowState {
  readonly version: typeof DATASHEET_FLOW_STATE_VERSION
  readonly hunts: DatasheetHuntRecord[]
  readonly pending: Record<string, DatasheetFlowPendingCall>
}

declare module '@deepseek-ai/dsh-session-projection/types' {
  interface SessionProjectionStateMap {
    /** 701B: host-only fold of the Session's completed datasheet hunts. */
    boardwiseDatasheetFlow: BoardwiseDatasheetFlowState
  }
}

/**
 * Optional fields default rather than fail: a state written by an earlier build
 * of this same fold (or by a log that predates an optional column) keeps
 * folding instead of bricking the Session — and the `version` literal still
 * refuses a state it cannot read, which the gate turns into a refusal.
 */
const huntRecordSchema = z.object({
  callId: z.string().min(1),
  time: z.number().int().nonnegative(),
  step: z.number().int().nonnegative(),
  out: z.string().min(1),
  outKey: z.string().min(1),
  reportDir: z.string().min(1).nullable().default(null),
  reportKey: z.string().min(1).nullable().default(null),
})

const pendingSchema = z.object({
  out: z.string().min(1).nullable().default(null),
  reportDir: z.string().min(1).nullable().default(null),
  step: z.number().int().nonnegative(),
  time: z.number().int().nonnegative(),
})

const flowStateSchema = z.object({
  version: z.literal(DATASHEET_FLOW_STATE_VERSION),
  hunts: z.array(huntRecordSchema).default([]),
  pending: z.record(z.string(), pendingSchema).default({}),
})

/** The `tools/pre-execute` listener shape (the registry waterfall contract). */
export type DatasheetFlowListener = (
  exec: ToolExecution,
  next: () => Promise<PreToolDecision>,
) => Promise<PreToolDecision>

/** The gate's read face over the flow projection. */
export interface DatasheetFlowReader {
  stateOf(session: Session): BoardwiseDatasheetFlowState | undefined
}

/** 0.2.1's synchronous reader, 0.2.2's pending registration, or a partial mount. */
export type DatasheetFlowProjectionRegistration =
  | DatasheetFlowReader
  | Promise<DatasheetFlowReader | undefined>
  | undefined

/** The slice of `ctx.workingDirectory` this gate uses. */
export interface DatasheetWorkingDirectory {
  get(session: Session): string
}

/** Everything the listener needs; production `inject` guarantees all of them. */
export interface DatasheetFlowServices {
  readonly flow: DatasheetFlowReader
  readonly fs: DeliveryFileSystem
  readonly workingDirectory?: DatasheetWorkingDirectory
}

/**
 * Register the host-only flow projection.
 *
 * The two harness versions differ exactly as in 537D3a/541R3: 0.2.1's `register`
 * answers a then-only awaitable **disposer**, 0.2.2's answers a full promise of
 * a ready handle, and only the full promise face is awaited.
 */
export function registerDatasheetFlowProjection(ctx: Context): DatasheetFlowProjectionRegistration {
  const projections = (ctx as { sessionProjections?: SessionProjectionRegistry }).sessionProjections
  if (projections === undefined) return undefined

  const registered: unknown = projections.register({
    key: DATASHEET_FLOW_PROJECTION_KEY,
    stateVersion: DATASHEET_FLOW_STATE_VERSION,
    stateSchema: flowStateSchema,
    init: () => initialState(),
    apply: (state, event) => {
      const parsed = flowStateSchema.safeParse(state)
      // Fail closed: a state we cannot read is a state we cannot extend, and a
      // broken fold must not take the Session (or the log) down with it.
      if (!parsed.success) return state as BoardwiseDatasheetFlowState
      return fold(parsed.data, event)
    },
  })

  if (hasPromiseFace(registered)) {
    return Promise.resolve(registered).then(handle => handleReader(handle))
  }
  return registryReader(projections)
}

/** The empty state: no hunt has been booked in this Session. */
function initialState(): BoardwiseDatasheetFlowState {
  return { version: DATASHEET_FLOW_STATE_VERSION, hunts: [], pending: {} }
}

/** The 0.2.2 read face over a ready handle. */
function handleReader(handle: unknown): DatasheetFlowReader | undefined {
  if (handle === null || typeof handle !== 'object') return undefined
  const stateOf = (handle as { stateOf?: unknown }).stateOf
  if (typeof stateOf !== 'function') return undefined
  const read = (stateOf as (session: Session) => unknown).bind(handle)
  return { stateOf: session => read(session) as BoardwiseDatasheetFlowState | undefined }
}

/** The 0.2.1 read face: the registry's own `stateOf(session, key)`. */
function registryReader(projections: SessionProjectionRegistry): DatasheetFlowReader {
  return {
    stateOf: session =>
      projections.stateOf(session, DATASHEET_FLOW_PROJECTION_KEY) as
        | BoardwiseDatasheetFlowState
        | undefined,
  }
}

/* --------------------------------------------------------------------- fold */

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

/** `text()` of a parsed argument object's `out`, or null when absent/blank. */
function callOut(args: unknown): string | null {
  if (!isRecord(args)) return null
  const out = text(args['out'])
  return out === '' ? null : out
}

/** The `reportDir` a hunt call addresses: the parent of its `fromReport`. */
function callReportDir(args: unknown): string | null {
  if (!isRecord(args)) return null
  const fromReport = text(args['fromReport'])
  return fromReport === '' ? null : dirname(resolve(fromReport))
}

/** The `stage` of a parsed finalize argument object, or null when absent. */
function callStage(args: unknown): string | null {
  if (!isRecord(args)) return null
  const stage = args['stage']
  return typeof stage === 'string' && stage !== '' ? stage : null
}

/** Every text block of a tool result message, joined the way the model sees it. */
function resultText(value: unknown): string {
  if (!isRecord(value)) return ''
  const content = value['content']
  if (!Array.isArray(content)) return ''
  const parts: string[] = []
  for (const block of content) {
    if (!isRecord(block)) continue
    if (block['type'] !== 'text') continue
    const body = block['text']
    if (typeof body === 'string') parts.push(body)
  }
  return parts.join('\n')
}

/**
 * The `out` a `hunt-report.json … [present]` line names, or null when the line
 * is absent or says MISSING. A MISSING artifact line is the whole point of the
 * check: the CLI can exit 0 and still leave nothing behind.
 */
function presentHuntReportPath(body: string): string | null {
  const marker = `${HUNT_REPORT_FILE}: `
  for (const line of body.split(/\r?\n/)) {
    const at = line.indexOf(marker)
    if (at === -1) continue
    const rest = line.slice(at + marker.length).trim()
    if (!rest.endsWith('[present]')) continue
    const path = rest.slice(0, rest.length - '[present]'.length).trim()
    if (path !== '') return path
  }
  return null
}

/** One `tool/call`: remember a hunt call and its two directories. */
function foldCall(
  state: BoardwiseDatasheetFlowState,
  callId: string,
  step: number,
  time: number,
  name: string,
  rawArguments: string,
): BoardwiseDatasheetFlowState {
  if (name !== PARTS_HUNT_TOOL) return state

  let args: unknown
  try {
    args = JSON.parse(rawArguments)
  } catch {
    // Arguments that are not JSON cannot name an `out`; the result still books
    // nothing, which leaves the hunt history untouched.
    args = null
  }
  const out = callOut(args)
  const reportDir = callReportDir(args)
  const pending: Record<string, DatasheetFlowPendingCall> = {
    ...state.pending,
    [callId]: {
      out: out === null ? null : resolve(out),
      reportDir,
      step,
      time,
    },
  }
  const callIds = Object.keys(pending)
  for (const stale of callIds.slice(0, Math.max(0, callIds.length - DATASHEET_FLOW_PENDING_LIMIT))) {
    delete pending[stale]
  }
  return { ...state, pending }
}

/** One `tool/result`: book it only if it is a completed, present hunt run. */
function foldResult(
  state: BoardwiseDatasheetFlowState,
  callId: string,
  step: number,
  time: number,
  failed: boolean,
  message: unknown,
): BoardwiseDatasheetFlowState {
  const booked = state.pending[callId]
  if (booked === undefined) return state
  const pending: Record<string, DatasheetFlowPendingCall> = { ...state.pending }
  delete pending[callId]

  // A refusal (`isError: true`) settles the pending call and books nothing: the
  // gate never even reached the CLI, so no hunt happened.
  if (failed) return { ...state, pending }
  if (booked.out === null) return { ...state, pending }

  const body = resultText(message)
  if (!body.includes(HUNT_EXIT_ZERO_MARKER)) return { ...state, pending }
  const artifactPath = presentHuntReportPath(body)
  if (artifactPath === null) return { ...state, pending }
  // The artifact line must name this call's own `out`: a run that reports
  // another directory's report is not this hunt's evidence.
  const artifactKey = directoryKeyOf(dirname(resolve(artifactPath)))
  if (artifactKey !== directoryKeyOf(booked.out)) return { ...state, pending }

  const record: DatasheetHuntRecord = {
    callId,
    time,
    step,
    out: booked.out,
    outKey: directoryKeyOf(booked.out),
    reportDir: booked.reportDir,
    reportKey: booked.reportDir === null ? null : directoryKeyOf(booked.reportDir),
  }
  return { ...state, pending, hunts: [...state.hunts, record].slice(-DATASHEET_FLOW_HISTORY) }
}

/** The pure transition: only `tool/call` and `tool/result` matter here. */
function fold(state: BoardwiseDatasheetFlowState, event: SessionEvent): BoardwiseDatasheetFlowState {
  if (event.type === 'tool/call') {
    const data = event.data
    return foldCall(state, String(data.callId), data.step, event.time, data.name, data.arguments)
  }
  if (event.type === 'tool/result') {
    const data = event.data
    // `isError` is optional on the message: an older Session log without it is
    // a success, exactly as before this rule existed.
    return foldResult(
      state,
      String(data.message.toolCallId),
      data.step,
      event.time,
      data.message.isError === true,
      data.message,
    )
  }
  return state
}

/* ----------------------------------------------------------------- reading */

/** What one `ctx.fs` read produced: the parsed object, or why there is none. */
type ReadJson =
  | { readonly kind: 'ok'; readonly value: Record<string, unknown> }
  | { readonly kind: 'missing' }
  | { readonly kind: 'unreadable'; readonly problem: string }

/** Read one JSON object through `ctx.fs` in bounded windows (never `node:fs`). */
async function readJsonObject(
  fs: DeliveryFileSystem,
  path: string,
  cwd: string,
  signal: AbortSignal | undefined,
): Promise<ReadJson> {
  let target: DeliveryTarget
  try {
    target = await fs.resolve(path, { cwd, signal })
  } catch (error) {
    return { kind: 'unreadable', problem: `could not be resolved (${messageOf(error)})` }
  }

  let info: { type: string; size?: number } | undefined
  try {
    info = await fs.stat(target, signal)
  } catch (error) {
    return { kind: 'unreadable', problem: `could not be inspected (${messageOf(error)})` }
  }
  if (info === undefined) return { kind: 'missing' }
  if (info.type !== 'file') return { kind: 'unreadable', problem: `is not a regular file (${info.type})` }

  const size = info.size ?? 0
  if (size > DATASHEET_FLOW_MAX_BYTES) {
    return {
      kind: 'unreadable',
      problem: `is ${size} bytes, larger than the ${DATASHEET_FLOW_MAX_BYTES}-byte window this gate will read`,
    }
  }

  const chunks: Uint8Array[] = []
  let offset = 0
  try {
    while (offset < size) {
      const length = Math.min(DATASHEET_FLOW_CHUNK_BYTES, size - offset)
      const chunk = await fs.readByteRange(target, { offset, length }, signal)
      if (chunk.byteLength === 0) {
        return { kind: 'unreadable', problem: `ended at ${offset} of ${size} bytes` }
      }
      chunks.push(chunk)
      offset += chunk.byteLength
    }
  } catch (error) {
    return { kind: 'unreadable', problem: `could not be read (${messageOf(error)})` }
  }

  const joined = new Uint8Array(offset)
  let at = 0
  for (const chunk of chunks) {
    joined.set(chunk, at)
    at += chunk.byteLength
  }

  let parsed: unknown
  try {
    parsed = JSON.parse(new TextDecoder('utf-8').decode(joined))
  } catch (error) {
    return { kind: 'unreadable', problem: `is not valid JSON (${messageOf(error)})` }
  }
  if (!isRecord(parsed)) return { kind: 'unreadable', problem: 'does not hold a JSON object' }
  return { kind: 'ok', value: parsed }
}

/** The `needs_datasheet` rows of a checkup report, or null when there is none. */
function needsDatasheetRows(report: Record<string, unknown>): readonly unknown[] | null {
  const rows = report['needs_datasheet']
  if (!Array.isArray(rows)) return null
  if (rows.length === 0) return null
  return rows
}

/** A row's designator, spelled the way the report spells it. */
function designatorOf(row: unknown): string {
  if (!isRecord(row)) return '?'
  for (const field of ['part', 'designator', 'refdes']) {
    const value = row[field]
    if (typeof value === 'string' && value.trim() !== '') return value.trim()
  }
  return '?'
}

/** Everything the gate refuses a delivery over, grouped by the next step. */
interface HuntBlockers {
  /** Parts a `url` answer or a `search` attempt would move. */
  readonly search: string[]
  /** Parts a `claims` row or a `read` attempt would move. */
  readonly read: string[]
  /** Declared-unresolved parts whose declaration is not usable as written. */
  readonly attempts: string[]
  /** `deferred-online` rows written by an online hunt: re-run without offline. */
  readonly online: string[]
  /** Rows no declaration can move (unknown designator, unknown outcome). */
  readonly unusable: string[]
}

function emptyBlockers(): HuntBlockers {
  return { search: [], read: [], attempts: [], online: [], unusable: [] }
}

function anyBlocker(blockers: HuntBlockers): boolean {
  return (
    blockers.search.length > 0 ||
    blockers.read.length > 0 ||
    blockers.attempts.length > 0 ||
    blockers.online.length > 0 ||
    blockers.unusable.length > 0
  )
}

/** Is this a usable declaration for the outcome it is attached to? */
function attemptProblem(outcome: string, attempt: unknown): string | null {
  if (!isRecord(attempt)) return 'no `attempt` object was written'
  const expected = outcome === DATASHEET_SEARCH_UNRESOLVED ? 'search' : 'read'
  if (attempt['stage'] !== expected) {
    return `its stage is ${JSON.stringify(attempt['stage'])}, not ${JSON.stringify(expected)}`
  }
  if (attempt['trust'] !== DATASHEET_ATTEMPT_TRUST) {
    return `its trust is ${JSON.stringify(attempt['trust'])}, not ${JSON.stringify(DATASHEET_ATTEMPT_TRUST)}`
  }
  const reason = attempt['reason']
  if (typeof reason !== 'string' || reason.trim() === '') return 'it carries no reason'
  const evidence = attempt['evidence']
  if (!Array.isArray(evidence)) return 'it carries no evidence list'
  const usable = evidence.filter(item => typeof item === 'string' && item.trim() !== '')
  if (usable.length === 0) return 'it carries no non-empty evidence'
  return null
}

/**
 * Classify one `parts[]` row of the CLI's own hunt report. Returns the group the
 * row falls into (`null` = closed) and, for a declaration, why it is unusable.
 */
function classifyPart(
  part: unknown,
  offline: boolean,
): { group: keyof HuntBlockers | null; problem?: string } {
  if (!isRecord(part)) return { group: 'unusable' }
  const outcome = part['outcome']
  if (typeof outcome !== 'string') return { group: 'unusable' }

  if ((DATASHEET_RESOLVED_OUTCOMES as readonly string[]).includes(outcome)) return { group: null }
  if ((DATASHEET_SEARCH_OUTCOMES as readonly string[]).includes(outcome)) {
    // 701B-fix: an **explicit offline** hunt is the zero-outbound exit. The
    // report says so itself (`board.offline`), so "this part was never searched
    // because the network was forbidden" is the honest answer, not a missing
    // step: gating it would make the honest path deadlock — an offline run can
    // never turn `needs-search` into `search-unresolved` without lying.
    return offline ? { group: null } : { group: 'search' }
  }
  if ((DATASHEET_READ_OUTCOMES as readonly string[]).includes(outcome)) {
    // Offline excuses the network and nothing else: a document already in the
    // cache is a local file, so "not read yet" stays a blocker either way.
    return { group: 'read' }
  }
  if (outcome === DATASHEET_SEARCH_UNRESOLVED || outcome === DATASHEET_READ_UNRESOLVED) {
    const problem = attemptProblem(outcome, part['attempt'])
    return problem === null ? { group: null } : { group: 'attempts', problem }
  }
  if (outcome === DATASHEET_DEFERRED_ONLINE) {
    // Only an explicitly offline hunt can defer an address it already knows:
    // there the row *is* the honest zero-outbound answer. In an online run the
    // same word means the fetch never happened.
    return offline ? { group: null } : { group: 'online' }
  }
  if (outcome === DATASHEET_UNKNOWN_DESIGNATOR) return { group: 'unusable' }
  return { group: 'unusable' }
}

/** Walk the hunt report and group every row that still owes something. */
function collectBlockers(report: Record<string, unknown>, offline: boolean): HuntBlockers {
  const blockers = emptyBlockers()
  const parts = report['parts']
  if (!Array.isArray(parts)) {
    blockers.unusable.push('(the hunt report has no `parts` array)')
    return blockers
  }
  for (const part of parts) {
    const { group, problem } = classifyPart(part, offline)
    if (group === null) continue
    const designator = designatorOf(part)
    const spelled = problem === undefined ? designator : `${designator} (${problem})`
    blockers[group].push(spelled)
  }
  return blockers
}

/* ---------------------------------------------------------------------- gate */

function deny(reason: string): PreToolDecision {
  return { kind: 'deny', reason }
}

/**
 * Mount the gate on the root context. A partial mount without `ctx.fs` gets no
 * gate at all: this flow can only be judged by reading two files, so a mount
 * that cannot read them would refuse every delivery instead of a negligent one.
 */
export function mountDatasheetFlowGate(
  ctx: Context,
  services: DatasheetFlowServices,
): (() => boolean) | undefined {
  if (typeof (ctx as { on?: unknown }).on !== 'function') return undefined
  return ctx.on(DATASHEET_FLOW_EVENT, createDatasheetFlowGate(services))
}

/**
 * Build the listener itself, so a test (or the main agent's independent
 * verification) can drive it without a Context.
 */
export function createDatasheetFlowGate(services: DatasheetFlowServices): DatasheetFlowListener {
  return async (exec, next) => {
    // Only an *unstaged* finalize is inspected: a checkpoint is scheduling
    // metadata and stays a checkpoint, and every other tool — the hunt above
    // all — passes through untouched, so the way to satisfy the gate is open.
    if (exec.name !== REVIEW_FINALIZE_TOOL) return next()
    if (callStage(exec.arguments) !== null) return next()

    const out = callOut(exec.arguments)
    // No `out`: the tool refuses that call itself before a child is spawned,
    // and an unnameable directory cannot owe a hunt.
    if (out === null) return next()

    try {
      return await decide(services, exec, out, next)
    } catch (error) {
      // Fail closed, including helper exceptions. `exec.token` is deliberately
      // never interpolated here (or anywhere else in this module).
      return deny(
        `${REVIEW_FINALIZE_TOOL}: the datasheet hard flow could not be verified (${messageOf(error)}); ` +
          'refusing a final delivery whose datasheet worklist cannot be proven.',
      )
    }
  }
}

async function decide(
  services: DatasheetFlowServices,
  exec: ToolExecution,
  out: string,
  next: () => Promise<PreToolDecision>,
): Promise<PreToolDecision> {
  const session = exec.agent?.session
  const signal = exec.signal
  if (session === undefined) {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: this call has no current Session, so the datasheet hunts it completed ` +
        'cannot be proven from Session events. Refusing a final delivery.',
    )
  }

  const parsed = flowStateSchema.safeParse(services.flow.stateOf(session))
  if (!parsed.success) {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: the Session's datasheet-flow projection is unavailable or unreadable ` +
        `(${parsed.error.issues[0]?.message ?? 'no state'}), so no completed hunt can be proven. ` +
        'Refusing a final delivery.',
    )
  }
  const state = parsed.data

  const cwd = services.workingDirectory?.get(session) ?? process.cwd()
  const outTarget = await services.fs.resolve(out, { cwd, signal })
  const outPath = services.fs.processPath(outTarget)
  const outKey = directoryKeyOf(resolve(outPath))
  const reportPath = join(outPath, CHECKUP_REPORT_FILE)

  const report = await readJsonObject(services.fs, reportPath, cwd, signal)
  if (report.kind === 'missing') {
    // 701B-fix (F3): no `report.json` under **this** `out` means the worklist is
    // unknown, and an unknown worklist is not "nothing owed". A relative `out`
    // resolved against the Session's working directory while the CLI ran
    // elsewhere lands here, and waving that through is exactly how a review with
    // a full `needs_datasheet` reached a final delivery.
    return deny(
      `${REVIEW_FINALIZE_TOOL}: no ${CHECKUP_REPORT_FILE} inside ${JSON.stringify(outPath)}, so whether ` +
        'this review still owes datasheets cannot be proven (a relative `out` resolved against the ' +
        'wrong directory looks exactly like this). Refusing a final delivery: name the absolute `out` ' +
        'the checkup wrote, or run the checkup there first.',
    )
  }
  if (report.kind === 'unreadable') {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: ${JSON.stringify(reportPath)} ${report.problem}, so whether this review ` +
        'still owes datasheets cannot be proven. Refusing a final delivery.',
    )
  }

  const rows = needsDatasheetRows(report.value)
  // Nothing owed — the historical finalize, untouched.
  if (rows === null) return next()

  const hunt = latestHuntFor(state, outKey)
  if (hunt === null) {
    const booked = state.hunts.length
    return deny(
      `${REVIEW_FINALIZE_TOOL}: ${JSON.stringify(reportPath)} lists ${rows.length} part(s) in ` +
        '`needs_datasheet`, and this Session has booked no completed datasheet hunt for that report ' +
        `(${booked} hunt(s) in this Session, none bound to it). A datasheet hunt is mandatory here: ` +
        `run ${PARTS_HUNT_TOOL} with fromReport=${JSON.stringify(reportPath)} and an explicit out, then ` +
        'deliver. Only a completed run counts — calling the tool, an exit 2, a hunt whose ' +
        `${HUNT_REPORT_FILE} is MISSING, a hunt bound to another report or directory, and a hunt from ` +
        'another Session all leave this gate closed. A staged checkpoint (stage=initial|partial) is not ' +
        'affected.',
    )
  }

  const huntReportPath = join(hunt.out, HUNT_REPORT_FILE)
  const huntReport = await readJsonObject(services.fs, huntReportPath, cwd, signal)
  if (huntReport.kind === 'missing') {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: the datasheet hunt bound to this report (${JSON.stringify(hunt.out)}) has ` +
        `no ${HUNT_REPORT_FILE} on disk any more (MISSING), so its outcome cannot be read. Re-run ` +
        `${PARTS_HUNT_TOOL} with fromReport=${JSON.stringify(reportPath)} and out=${JSON.stringify(hunt.out)}.`,
    )
  }
  if (huntReport.kind === 'unreadable') {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: ${JSON.stringify(huntReportPath)} ${huntReport.problem}, so the datasheet ` +
        'worklist cannot be classified. Re-run the hunt and deliver again.',
    )
  }

  const board = huntReport.value['board']
  const offline = isRecord(board) && board['offline'] === true

  // 701B-fix (B): the hunt must have addressed **this exact worklist**. A hunt
  // is bound to a report *directory*, and a checkup re-run in the same directory
  // keeps that key — so the directory is not enough: the CLI now records the
  // `needs_datasheet` rows it was given (`board.fromReport.needsDatasheet`), and
  // the gate compares them field by field with the report being delivered. A
  // missing field (a report written before that column existed), a different
  // shape or a changed list is a re-run, never a pass.
  const reconciliation = reconcileWorklist(huntReport.value, rows)
  if (reconciliation !== null) {
    return deny(
      `${REVIEW_FINALIZE_TOOL}: the datasheet hunt at ${JSON.stringify(hunt.out)} was not built for this ` +
        `worklist: ${reconciliation} The report ${JSON.stringify(reportPath)} may have been re-run in the ` +
        'same directory after (or before) the hunt, and a hunt for another list unlocks nothing. Re-run ' +
        `${PARTS_HUNT_TOOL} with fromReport=${JSON.stringify(reportPath)}, the rows in ${JSON.stringify(
          hunt.out,
        )} untouched, and then deliver again.`,
    )
  }

  const blockers = collectBlockers(huntReport.value, offline)
  if (!anyBlocker(blockers)) return next()

  return deny(blockerReason(reportPath, hunt, huntReportPath, rows.length, blockers))
}

/**
 * Compare the worklist the hunt recorded with the one being delivered, and also
 * prove the hunt actually carries a row for every needed designator.
 *
 * Returns `null` when the two agree **and** `parts[]` covers the list, or one
 * sentence naming what does not. `isDeepStrictEqual` (not a path or size check)
 * is the comparison: two lists of the same length holding different rows are
 * different worklists, and order is part of the list the CLI was handed.
 */
function reconcileWorklist(report: Record<string, unknown>, rows: readonly unknown[]): string | null {
  const board = report['board']
  const fromReport = isRecord(board) ? board['fromReport'] : undefined
  if (!isRecord(fromReport)) {
    return '`board.fromReport` is missing, so which worklist it addressed cannot be proven.'
  }
  // The deep-equal below only compares *lists*: two different design files can
  // produce the same `needs_datasheet` rows (same parts, other board identity or
  // other revision). The CLI records that it read the same source, and nothing
  // here reads `fromReport.path` — a string a model can type is not a proof.
  if (fromReport['sourceMatched'] !== true) {
    return (
      '`board.fromReport.sourceMatched` is not true, so nothing proves the hunt read the same design ' +
      'source as this report (a missing field means the run predates that proof).'
    )
  }
  const recorded = fromReport['needsDatasheet']
  if (!Array.isArray(recorded)) {
    return '`board.fromReport.needsDatasheet` is missing or is not a list, so which worklist it ' +
      'addressed cannot be proven.'
  }
  if (!isDeepStrictEqual(recorded, rows)) {
    return (
      `its \`needs_datasheet\` is ${recorded.length} row(s) but this report lists ${rows.length} ` +
      '(or the rows themselves changed).'
    )
  }

  // Deep equality proves the list; `parts[]` proves the run was complete. An
  // `--limit` window (or an empty `parts` array) satisfies the first and not the
  // second: the missing designators were never addressed at all.
  const parts = report['parts']
  if (!Array.isArray(parts)) return 'it has no `parts` array, so no part was addressed.'
  if (parts.length === 0) {
    return 'it has an empty `parts` array, so none of those parts was addressed (an empty run or a ' +
      'wrong source).'
  }

  const requirements = worklistRequirements(rows)
  const addressed = parts.map(partIdentityOf)
  const missing: string[] = []
  for (const requirement of requirements) {
    const covered = addressed.some(part => covers(part, requirement))
    if (!covered) missing.push(requirement.label)
  }
  if (missing.length > 0) {
    return (
      `it has no row for ${missing.join(', ')} (an \`--limit\` window addresses only part of the list, ` +
      'and one designator on several boards is several parts: those identities were never hunted).'
    )
  }
  return null
}

/** One part the report demands: its designator and the identity that board holds. */
interface WorklistRequirement {
  readonly designator: string
  /** Upper-cased MPN, or '' when this placement has none. */
  readonly mpn: string
  /** Upper-cased 立创 C-number, or '' when this placement has none. */
  readonly lcsc: string
  /**
   * `true` when the report names the identity of this placement (a `boards[]`
   * entry, identity included even when empty): then the row must match it
   * field for field. `false` when only the designator is known, and any row of
   * that designator answers it.
   */
  readonly strict: boolean
  /** How the refusal spells it: `U1` or `U1(mpn=ACME1, lcsc=C123)`. */
  readonly label: string
}

/** A localised identity read: the first non-empty of each spelling, upper-cased. */
function identityFields(source: unknown): { mpn: string; lcsc: string } {
  const record = isRecord(source) ? source : {}
  const pick = (fields: readonly string[]): string => {
    for (const field of fields) {
      const value = record[field]
      if (typeof value === 'string' && value.trim() !== '') return value.trim().toUpperCase()
    }
    return ''
  }
  return { mpn: pick(['mpn', 'MPN']), lcsc: pick(['lcsc', 'lcscPart', 'lcsc_part', 'LCSC']) }
}

function requirementOf(designator: string, source: unknown, strict: boolean): WorklistRequirement {
  const identity = identityFields(source)
  const parts = [
    identity.mpn === '' ? null : `mpn=${identity.mpn}`,
    identity.lcsc === '' ? null : `lcsc=${identity.lcsc}`,
  ].filter((value): value is string => value !== null)
  return {
    designator,
    mpn: identity.mpn,
    lcsc: identity.lcsc,
    strict,
    label: parts.length === 0 ? designator : `${designator}(${parts.join(', ')})`,
  }
}

/**
 * Turn the report's `needs_datasheet` rows into the parts that must carry a hunt
 * row: one per placement identity.
 *
 * A folded row can stand for several boards, and those boards are several parts:
 * `C2` on board A with MPN `X` and on board B with MPN `Y` is two datasheets, so
 * hunting one of them is not hunting the part. A placement with **no** identity
 * is a requirement of its own too (`boards` entry `{board, mpn: '', …}`): "that
 * board's C2 is a no-MPN capacitor" is a different question from "board A's C2
 * with MPN X". Identical identities are folded — one row answers both boards.
 * A row with no `boards` list falls back to its own top-level identity, and a row
 * with no identity field at all demands only its designator.
 */
function worklistRequirements(rows: readonly unknown[]): WorklistRequirement[] {
  const requirements: WorklistRequirement[] = []
  const seen = new Set<string>()
  const add = (requirement: WorklistRequirement): void => {
    if (requirement.designator === '?') return
    const key = `${requirement.designator}\u0000${requirement.mpn}\u0000${requirement.lcsc}`
    if (seen.has(key)) return
    seen.add(key)
    requirements.push(requirement)
  }
  for (const row of rows) {
    const designator = designatorOf(row)
    const boards = isRecord(row) ? row['boards'] : undefined
    if (Array.isArray(boards) && boards.length > 0) {
      for (const entry of boards) add(requirementOf(designator, entry, true))
      continue
    }
    add(requirementOf(designator, row, false))
  }
  return requirements
}

/** One hunt row as the coverage question sees it: designator plus identity. */
function partIdentityOf(part: unknown): WorklistRequirement {
  if (!isRecord(part)) return requirementOf('?', null, true)
  // The CLI writes the resolved identity under `identity`; the top-level fields
  // are the fallback a hand-built or older report may carry.
  const identity = identityFields(part['identity'])
  const fallback = identityFields(part)
  return requirementOf(
    designatorOf(part),
    {
      mpn: identity.mpn !== '' ? identity.mpn : fallback.mpn,
      lcsc: identity.lcsc !== '' ? identity.lcsc : fallback.lcsc,
    },
    true,
  )
}

/**
 * Does this hunt row answer that requirement?
 *
 * Same designator first, and then identity field by field. A requirement the
 * report spells out (`boards[]` entry) must be matched exactly, **including an
 * empty identity**: "board B's C2 has no MPN" is its own part, so the row that
 * answered board A's `C2` with MPN X cannot answer it. A requirement that names
 * no identity at all (no `boards`, no identity fields) demands only the
 * designator — the "nothing but the refdes is known" case.
 */
function covers(addressed: WorklistRequirement, requirement: WorklistRequirement): boolean {
  if (addressed.designator !== requirement.designator) return false
  if (requirement.strict) {
    // The report's `boards[]` rows are `{board, mpn, name, value}` (checkup
    // `board_rows`): the MPN is always recorded, the C-number is not. So the
    // MPN is compared exactly — an empty one means "that board's placement has
    // no MPN", never "whatever the hunt found" — while an absent C-number is a
    // wildcard, because demanding `lcsc === ''` would refuse every part whose
    // hunt row resolved one. A C-number the report *does* record is compared.
    if (addressed.mpn !== requirement.mpn) return false
    if (requirement.lcsc !== '' && addressed.lcsc !== requirement.lcsc) return false
    return true
  }
  if (requirement.mpn !== '' && addressed.mpn !== requirement.mpn) return false
  if (requirement.lcsc !== '' && addressed.lcsc !== requirement.lcsc) return false
  return true
}

/** The newest booked hunt bound to this review directory, or null. */
function latestHuntFor(
  state: BoardwiseDatasheetFlowState,
  outKey: string,
): DatasheetHuntRecord | null {
  for (let index = state.hunts.length - 1; index >= 0; index -= 1) {
    const hunt = state.hunts[index]
    if (hunt === undefined) continue
    if (hunt.reportKey !== outKey) continue
    return hunt
  }
  return null
}

/** The refusal text: one bullet per group, each naming the next call to make. */
function blockerReason(
  reportPath: string,
  hunt: DatasheetHuntRecord,
  huntReportPath: string,
  owed: number,
  blockers: HuntBlockers,
): string {
  const lines = [
    `${REVIEW_FINALIZE_TOOL}: refused — ${JSON.stringify(reportPath)} lists ${owed} part(s) in ` +
      '`needs_datasheet`, and the latest hunt for it still leaves parts open.',
    `latest hunt report: ${JSON.stringify(huntReportPath)}`,
  ]
  if (blockers.search.length > 0) {
    lines.push(
      `  - needs a search (answers): ${blockers.search.join(', ')} — hand a URL back as ` +
        '`answers` [{designator|lcsc|mpn, url}], or declare a `search` attempt with reason and evidence ' +
        'in `attempts` once you have really searched; an explicitly **offline** hunt (offline=true) ' +
        'records these as its zero-outbound exit instead.',
    )
  }
  if (blockers.read.length > 0) {
    lines.push(
      `  - needs a document read (claims): ${blockers.read.join(', ')} — read the cached PDF and hand ` +
        '`claims` [{designator|lcsc|mpn, facts, quotes}] back (every quote must appear verbatim on the ' +
        'page it cites), or declare a `read` attempt with reason and evidence in `attempts`.',
    )
  }
  if (blockers.attempts.length > 0) {
    lines.push(
      `  - declared unresolved but the declaration is not usable (attempts): ${blockers.attempts.join(', ')} ` +
        '— each needs stage=search|read matching its outcome, trust=agent-declared, a non-empty reason ' +
        'and at least one non-empty evidence string.',
    )
  }
  if (blockers.online.length > 0) {
    lines.push(
      `  - deferred by an explicit offline run (re-run online): ${blockers.online.join(', ')} — ` +
        `${PARTS_HUNT_TOOL} with offline=true only classifies; run it again without offline so the ` +
        'addresses it already knows are actually fetched.',
    )
  }
  if (blockers.unusable.length > 0) {
    lines.push(
      `  - cannot be closed by any declaration (fix the hunt input): ${blockers.unusable.join(', ')} — ` +
        'an unknown designator or an outcome outside the CLI vocabulary is a wrong `fromReport`/hunt, ' +
        'not a missing datasheet.',
    )
  }
  lines.push(
    `Re-run ${PARTS_HUNT_TOOL} with fromReport=${JSON.stringify(reportPath)}, the arrays named above and ` +
      'the same out, then deliver again. Passing this gate authorizes an **incomplete** delivery — ' +
      'declared attempts (`search-unresolved` / `read-unresolved`) are agent-declared effort, never a ' +
      'found datasheet, and never a board-level pass. A staged checkpoint (stage=initial|partial) is not ' +
      'affected.',
  )
  return lines.join('\n')
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
