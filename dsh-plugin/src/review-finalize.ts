/**
 * 537D3a: the real `boardwise review finalize` tool and the Session receipt it
 * produces.
 *
 * The Python command validates a **delivery** (the recomputed report, the filled
 * summary and every cited artifact agree) and signs a deterministic
 * `finalize.json` receipt bound to the content hashes. This module adds the two
 * things a file cannot promise:
 *
 * 1. the receipt is read back **whole from the file** — never from dsh's
 *    truncated stdout — and its transport envelope is checked before anything is
 *    believed;
 * 2. the receipt is recorded in the **current Session** as an ignorable
 *    `plugin:boardwise-dsh/review-finalized` record whose payload is the complete
 *    post-change projection state. A later delivery gate (537D3b) reads that
 *    projection instead of a file the model could write by hand.
 *
 * What this module deliberately does not do: recompute the verdict, the pending
 * triage count or the cross-view candidates, and never turn `ok: true` into a
 * board-level pass. `report.conclusion` stays the only board-level authority.
 *
 * @module
 */

import type { Context } from '@deepseek-ai/cordis'
import { defineTool } from '@deepseek-ai/dsh-tools'
import { appendPluginRecord, pluginRecordOf } from '@deepseek-ai/dsh-session-store'
import type { Session } from '@deepseek-ai/dsh-session'
import type { SessionProjectionRegistry } from '@deepseek-ai/dsh-session-projection'
import { spawn } from 'node:child_process'
import { isAbsolute, join, resolve } from 'node:path'
import { z } from 'zod'
import { resolveCli } from './cli.ts'
import {
  STRUCTURED_OUTPUT,
  describeValue,
  requireOut,
  runStructuredCli,
  text,
  type Cancellable,
} from './transport.ts'

/** The tool name (the eighth boardwise tool). */
export const REVIEW_FINALIZE_TOOL = 'boardwise_review_finalize'
/** The CLI's delivery receipt inside `--out`. */
export const FINALIZE_RECEIPT_FILE = 'finalize.json'
/** The frozen transport envelope of that receipt. */
export const REVIEW_FINALIZE_SCHEMA = 'boardwise.review-finalize/1'
/** What the receipt signs: the content of this delivery, not the board. */
export const REVIEW_FINALIZE_SCOPE = 'delivery-content'
/** Where the board-level answer lives — in report.json, never in this receipt. */
export const REVIEW_FINALIZE_AUTHORITY = 'report.conclusion'
/** `boardwise review finalize` gets the same budget as the other review tools. */
export const REVIEW_FINALIZE_TIMEOUT_MS = 120_000
/**
 * The plugin record type this tool appends. `plugin:` namespaces it away from
 * the released `SessionEventMap`, and `appendPluginRecord` marks it
 * `ignorable`, so a reader that does not know the type skips it instead of
 * refusing the session.
 */
export const REVIEW_FINALIZED_RECORD = 'plugin:boardwise-dsh/review-finalized'
/** The host-only projection this plugin registers for that record. */
export const REVIEW_FINALIZED_KEY = 'boardwiseReviewFinalized'
/** Bumped only when the serialized projection state or its fold changes. */
export const REVIEW_FINALIZED_STATE_VERSION = 1
/**
 * 541R3: the optional stage a delivery is signed under. It is scheduling
 * metadata for the stage gate (`initial` = the first checkpoint of a batch,
 * `partial` = a checkpoint of an unfinished batch), never a board verdict and
 * never a claim of completeness: `report.conclusion` stays the only answer to
 * "is this board fine".
 */
export const REVIEW_FINALIZE_STAGES = ['initial', 'partial'] as const
export type ReviewFinalizeStage = (typeof REVIEW_FINALIZE_STAGES)[number]

/** `--strict-partial`: the CLI's own opt-in gate for a staged delivery. */
export const REVIEW_FINALIZE_STAGE_FLAG = '--strict-partial'

/** One content-bound file row of the CLI receipt — always relative to `--out`. */
export interface FinalizeReceiptFile {
  readonly path: string
  readonly bytes: number
  readonly sha256: string
}

/** The complete `finalize.json` payload the CLI signs after a successful run. */
export interface ReviewFinalizeReceipt {
  readonly schema: string
  readonly ok: true
  readonly scope: string
  readonly boardConclusionAuthority: string
  readonly files: readonly FinalizeReceiptFile[]
  /** The CLI may add fields; they are carried through untouched. */
  readonly [key: string]: unknown
}

/** One finalized review directory, as the Session remembers it. */
export interface ReviewFinalizedEntry {
  /** The absolute review directory (`--out`), kept for the delivery gate. */
  readonly reviewDir: string
  /** The complete receipt, exactly as the CLI wrote it. */
  readonly receipt: ReviewFinalizeReceipt
  /** The tool call that produced it, for audit. */
  readonly callId: string | null
}

/**
 * The **complete** projection state: every finalized directory this Session has
 * seen. Records carry this whole value, never a delta (whole-value event rule),
 * so a receiver never has to reconstruct state from a partial log.
 */
export interface BoardwiseReviewFinalizedState {
  readonly receipts: Readonly<Record<string, ReviewFinalizedEntry>>
}

declare module '@deepseek-ai/dsh-session/types' {
  interface PluginRecordMap {
    /** 537D3a: one complete post-change review-finalized projection state. */
    'plugin:boardwise-dsh/review-finalized': BoardwiseReviewFinalizedState
  }
}

declare module '@deepseek-ai/dsh-session-projection/types' {
  interface SessionProjectionStateMap {
    /** 537D3a: host-only; read by the delivery gate, never sent to a client. */
    boardwiseReviewFinalized: BoardwiseReviewFinalizedState
  }
}

/** A sha256 as Python writes it: exactly 64 lowercase hex digits. */
const SHA256_LOWER = /^[0-9a-f]{64}$/

/**
 * One CLI call whose **complete** stdout is returned — never the 32 KiB
 * head/tail view of `runBoardwise()`.
 *
 * `review finalize --dry-run` is the one structured answer the CLI writes to
 * stdout instead of a `--json`/receipt file (by contract it writes NO file).
 * A validation failure with hundreds of issues is easily 60–100 KiB, so
 * `runBoardwise()`'s `BoundedCapture` would make `JSON.parse` impossible. This
 * helper is the same file-channel discipline as the formal finalize's
 * `runStructuredCli`: run the resolved CLI, wait for it, carry the whole
 * payload, and only then parse. Nothing is truncated and nothing is recorded.
 */
interface FullStdoutRun {
  readonly code: number | null
  readonly stdout: string
  readonly stderr: string
  readonly timedOut: boolean
  readonly aborted: boolean
}

async function runFullStdoutCli(
  tool: string,
  argv: readonly string[],
  timeoutMs: number,
  exec: Cancellable,
): Promise<FullStdoutRun> {
  const cli = resolveCli()
  const fullArgv = [...cli.prefix, ...argv]
  const out: Buffer[] = []
  const err: Buffer[] = []
  let errTotal = 0
  const stderrCap = 16 * 1024
  let timedOut = false
  let aborted = false
  if (exec.signal?.aborted === true) {
    return { code: null, stdout: '', stderr: '', timedOut: false, aborted: true }
  }
  return await new Promise<FullStdoutRun>((resolvePromise, reject) => {
    let child
    try {
      child = spawn(cli.command, fullArgv, { windowsHide: true })
    } catch (error) {
      reject(new Error(`${tool}: cannot run the boardwise CLI: ${(error as Error).message}`))
      return
    }
    let settled = false
    let timer: NodeJS.Timeout | undefined
    const kill = (): void => {
      try {
        child.kill('SIGKILL')
      } catch {
        // Already gone: the close event tells the story.
      }
    }
    const onAbort = (): void => {
      aborted = true
      kill()
    }
    const settle = (code: number | null): void => {
      if (settled) return
      settled = true
      if (timer !== undefined) clearTimeout(timer)
      exec.signal?.removeEventListener('abort', onAbort)
      resolvePromise({
        code,
        stdout: Buffer.concat(out).toString('utf8'),
        stderr: Buffer.concat(err).toString('utf8'),
        timedOut,
        aborted,
      })
    }
    timer = setTimeout(() => {
      timedOut = true
      kill()
    }, timeoutMs)
    timer.unref?.()
    exec.signal?.addEventListener('abort', onAbort, { once: true })
    child.stdout?.on('data', (chunk: Buffer | string) => {
      // Unbounded on purpose: this is the dry-run validation JSON.
      out.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk))
    })
    child.stderr?.on('data', (chunk: Buffer | string) => {
      if (errTotal >= stderrCap) return
      const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk)
      const part = buffer.subarray(0, stderrCap - errTotal)
      err.push(part)
      errTotal += part.length
    })
    child.on('error', (error: Error) => {
      if (settled) return
      settled = true
      if (timer !== undefined) clearTimeout(timer)
      exec.signal?.removeEventListener('abort', onAbort)
      reject(new Error(`${tool}: cannot run the boardwise CLI: ${error.message}`))
    })
    child.on('close', (code: number | null) => settle(code))
  })
}

/**
 * The receipt's own transport contract, shared by the file check and the
 * projection's record check — one definition, so a receipt this tool recorded
 * can never be rejected by its own projection (or vice versa).
 *
 * 537D3b exports the same judgement for the `present` delivery gate: a receipt
 * is usable only when its envelope, scope, authority and every file row are the
 * frozen shapes the CLI signs. There is exactly one recipe.
 */
export function finalizeReceiptProblem(value: unknown): string | null {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    return `the receipt root must be a JSON object, got ${describeValue(value)}`
  }
  const receipt = value as Record<string, unknown>
  const envelope: readonly (readonly [string, unknown])[] = [
    ['schema', REVIEW_FINALIZE_SCHEMA],
    ['ok', true],
    ['scope', REVIEW_FINALIZE_SCOPE],
    ['boardConclusionAuthority', REVIEW_FINALIZE_AUTHORITY],
  ]
  for (const [field, expected] of envelope) {
    if (receipt[field] !== expected) {
      return `\`${field}\` is ${describeValue(receipt[field])}, not ${describeValue(expected)}`
    }
  }

  const files = receipt['files']
  if (!Array.isArray(files)) {
    return `\`files\` must be an array, got ${describeValue(files)}`
  }
  for (const [index, row] of files.entries()) {
    if (row === null || typeof row !== 'object' || Array.isArray(row)) {
      return `files[${index}] must be an object, got ${describeValue(row)}`
    }
    const file = row as Record<string, unknown>
    if (typeof file['path'] !== 'string' || !isRelativeReceiptPath(file['path'])) {
      return (
        `files[${index}].path is ${describeValue(file['path'])}, not a relative POSIX path ` +
        'inside the review directory'
      )
    }
    if (!Number.isSafeInteger(file['bytes']) || (file['bytes'] as number) < 0) {
      return `files[${index}].bytes is ${describeValue(file['bytes'])}, not a non-negative integer`
    }
    if (typeof file['sha256'] !== 'string' || !SHA256_LOWER.test(file['sha256'])) {
      return `files[${index}].sha256 is ${describeValue(file['sha256'])}, not 64 lowercase hex digits`
    }
  }
  return null
}

/**
 * A receipt path is relative to `--out` and POSIX-shaped: no absolute path, no
 * drive letter, no `..` escape, no backslash (the CLI writes `as_posix()`).
 */
function isRelativeReceiptPath(path: string): boolean {
  if (path === '' || isAbsolute(path)) return false
  if (path.includes('\\') || /^[A-Za-z]:/.test(path)) return false
  return path.split('/').every(segment => segment !== '' && segment !== '.' && segment !== '..')
}

/**
 * The directory key: the absolute, normalized `--out`, case-folded on Windows.
 *
 * Python's receipt containment check folds with `os.path.normcase`; the same
 * recipe keeps `E:\Review` and `e:\review` one key on this host, so finalizing
 * the same directory again replaces its receipt instead of accumulating twins.
 * The entry keeps the caller's absolute spelling for the delivery gate.
 */
export function directoryKeyOf(reviewDir: string): string {
  return process.platform === 'win32' ? reviewDir.toLowerCase() : reviewDir
}

const receiptSchema = z.custom<ReviewFinalizeReceipt>(
  value => finalizeReceiptProblem(value) === null,
  { message: 'not a complete `boardwise.review-finalize/1` delivery receipt' },
)

const projectionStateSchema = z.object({
  receipts: z.record(
    z.string(),
    z.object({
      reviewDir: z.string().min(1),
      receipt: receiptSchema,
      callId: z.string().nullable(),
    }),
  ),
})

/** The record payload and the projection state are the same whole value. */
type ProjectionState = z.infer<typeof projectionStateSchema>

/**
 * The optional `stage` argument: absent (the old behaviour, byte for byte) or
 * one of {@link REVIEW_FINALIZE_STAGES}. Anything else is refused before a
 * child process is spawned, so a typo can never be silently ignored.
 */
function stageOf(value: unknown): ReviewFinalizeStage | undefined {
  if (value === undefined || value === null || value === '') return undefined
  if (value === 'initial' || value === 'partial') return value
  throw new Error(
    `${REVIEW_FINALIZE_TOOL}: stage is ${describeValue(value)}, not one of ` +
    `${REVIEW_FINALIZE_STAGES.map(stage => JSON.stringify(stage)).join(' / ')}.`,
  )
}

/** The structured answer of one successful finalize. */
export interface ReviewFinalizeResult {
  /** `--out` exactly as the caller spelled it. */
  readonly out: string
  /** The absolute review directory the receipt belongs to. */
  readonly reviewDir: string
  /** The projection key this directory's receipt is stored under. */
  readonly directoryKey: string
  /** The complete `finalize.json` payload. */
  readonly receipt: ReviewFinalizeReceipt
  /** Where the receipt was recorded in this Session. */
  readonly sessionRecord: {
    readonly type: typeof REVIEW_FINALIZED_RECORD
    readonly seq: number
  }
  /** 541R3: the stage this delivery was signed under, when one was given. */
  readonly stage?: ReviewFinalizeStage
}

/**
 * The slice of an awaited 0.2.2 registration this plugin uses: a retained handle
 * whose `stateOf` reads one Session synchronously. Declared structurally because
 * this plugin compiles against both harness versions — 0.2.1's `register`
 * returns a disposer, 0.2.2's returns an awaitable handle.
 */
export interface ReviewProjectionHandle {
  stateOf(session: Session): unknown
}

/**
 * The one read face the tool and the delivery gate use, whether it was built
 * from an awaited handle (0.2.2) or from the registry's own read (0.2.1).
 * `undefined` means "this Session has no state for the key", which every caller
 * treats as fail-closed, never as "empty, so anything qualifies".
 */
export interface ReviewProjectionReader {
  stateOf(session: Session): BoardwiseReviewFinalizedState | undefined
}

/**
 * What registering the projection hands back: a ready reader (0.2.1, or no
 * projection service at all), or the pending registration to await (0.2.2),
 * whose reader exists only once the handle is ready.
 */
export type ReviewProjectionRegistration =
  | ReviewProjectionReader
  | Promise<ReviewProjectionReader | undefined>
  | undefined

/**
 * Is this registration result 0.2.2's awaitable registration, or 0.2.1's
 * awaitable *disposer*?
 *
 * Both are callable and both answer `then`, so "it has a then" decides nothing.
 * Awaiting 0.2.1's `ctx.effect` result **runs the disposer** — it would
 * unregister the projection we just registered, and every later read would find
 * nothing. Only a complete promise face (`then` + `catch` + `finally`) is the
 * await-ready registration; a then-only callable is the old disposer and stays
 * on the synchronous branch, untouched and never awaited.
 */
export function isPendingRegistration(
  registration: ReviewProjectionRegistration,
): registration is Promise<ReviewProjectionReader | undefined> {
  return hasPromiseFace(registration)
}

/**
 * `then`, `catch` and `finally` all present — a promise, not an awaitable
 * disposer. 541R3's stage projection reuses this one judgement, so both
 * registrations branch on exactly the same shape.
 */
export function hasPromiseFace(value: unknown): value is PromiseLike<unknown> {
  if (value === null || (typeof value !== 'object' && typeof value !== 'function')) return false
  const candidate = value as { then?: unknown; catch?: unknown; finally?: unknown }
  return (
    typeof candidate.then === 'function' &&
    typeof candidate.catch === 'function' &&
    typeof candidate.finally === 'function'
  )
}

/**
 * Register the Session projection and the eighth tool.
 *
 * The projection registration is optional so a lightweight fake `Context` (the
 * older registration tests) still mounts the tool; **executing** the tool
 * without a projection service is a loud failure, never a quiet "the file was
 * fine, so this counts". In production `inject` names `sessionProjections`, so
 * the plugin is not loaded without it.
 *
 * The two harness versions differ here. 0.2.1's `register` returns cordis's
 * awaitable disposer (a callable with only `then`) and the registry's own
 * `stateOf(session, key)` is the current read, so the tool is registered right
 * away and the reader wraps that read. 0.2.2's `register` returns a full promise
 * of a handle: that branch awaits it, holds the handle, registers the tool only
 * after it is ready and reads **through the handle**. Only a promise face takes
 * it, so the synchronous behaviour — including never awaiting the disposer — is
 * unchanged.
 */
export function registerReviewFinalize(ctx: Context): ReviewProjectionRegistration {
  const projections = (ctx as { sessionProjections?: SessionProjectionRegistry }).sessionProjections
  if (projections === undefined) {
    registerFinalizeTool(ctx, undefined)
    return undefined
  }

  const registered: unknown = projections.register({
    key: REVIEW_FINALIZED_KEY,
    stateVersion: REVIEW_FINALIZED_STATE_VERSION,
    stateSchema: projectionStateSchema,
    init: (): ProjectionState => ({ receipts: {} }),
    apply: (state, event) => {
      const record = pluginRecordOf(event)
      if (record === undefined || record.type !== REVIEW_FINALIZED_RECORD) {
        // Not ours: the same reference keeps every other unit's work untouched.
        return state
      }
      const parsed = projectionStateSchema.safeParse(record.data)
      // Fail closed: a record we cannot read grants no delivery qualification
      // and must not take the projection (or the session) down with it.
      if (!parsed.success) return state
      return parsed.data
    },
  })

  // 0.2.2's register answers a full promise of a ready handle; 0.2.1's answers
  // cordis's awaitable disposer, which must not be awaited (that disposes).
  if (hasPromiseFace(registered)) {
    return registerOnReady(ctx, registered)
  }

  const reader = registryReader(projections)
  registerFinalizeTool(ctx, reader)
  return reader
}

/**
 * 0.2.2: await the registration, hold its handle, then publish the tool.
 *
 * Nothing the version returns is disposed here: the Cordis fiber owns the
 * registration, and the reader's closure keeping the ready handle is exactly the
 * retention the handle contract asks for. A rejected registration is propagated
 * (never swallowed), so activation fails instead of publishing a gate that has
 * nothing to read.
 */
async function registerOnReady(
  ctx: Context,
  registered: PromiseLike<unknown>,
): Promise<ReviewProjectionReader | undefined> {
  const handle = await registered
  const reader = handleReader(handle)
  // The tool comes only after the handle is ready, so no call can read a
  // projection that is still registering.
  registerFinalizeTool(ctx, reader)
  return reader
}

/** The read face over a ready handle — never the deprecated registry read. */
function handleReader(handle: unknown): ReviewProjectionReader | undefined {
  if (handle === null || typeof handle !== 'object') return undefined
  const stateOf = (handle as ReviewProjectionHandle).stateOf
  if (typeof stateOf !== 'function') return undefined
  const read = stateOf.bind(handle) as (session: Session) => unknown
  return {
    stateOf: session => read(session) as BoardwiseReviewFinalizedState | undefined,
  }
}

/** The 0.2.1 read face: the registry's own `stateOf(session, key)`. */
function registryReader(projections: SessionProjectionRegistry): ReviewProjectionReader {
  return {
    stateOf: session =>
      projections.stateOf(session, REVIEW_FINALIZED_KEY) as BoardwiseReviewFinalizedState | undefined,
  }
}

/** Publish the finalize tool over one read face (`undefined` = no projection). */
function registerFinalizeTool(ctx: Context, reader: ReviewProjectionReader | undefined): void {
  ctx.tools.register(defineTool({
    name: REVIEW_FINALIZE_TOOL,
    description:
      'Finalize one delivered boardwise review: runs `boardwise review finalize --out DIR`, which recomputes the ' +
      'report and the summary, proves every cited artifact still matches, and only then signs the deterministic ' +
      '`finalize.json` receipt (`boardwise.review-finalize/1`, scope=delivery-content). ' +
      'Exit 0 means **this delivery** is consistent — it is not a board verdict: the board-level answer stays ' +
      '`report.conclusion` inside report.json, and this tool never recomputes the verdict, the pending triage ' +
      'count or the cross-view candidates. ' +
      'On success the receipt is read back **whole from the file** (never from stdout, which dsh truncates) and ' +
      'its envelope and every file row (relative path, bytes, sha256) are checked; the complete receipt is then ' +
      'recorded in the **current Session** as an ignorable `plugin:boardwise-dsh/review-finalized` record, so a ' +
      'later delivery gate reads the Session instead of a hand-written file. The result carries `reviewDir`, the ' +
      'checked `receipt` and the record `seq`. ' +
      'A non-zero exit, a timeout or cancellation, a missing/invalid `finalize.json`, or a call with no current ' +
      'Session records nothing and is an error. Exit codes: 0 = delivery consistent; 1 = content disagreement; ' +
      '2 = unusable input; 3 = no report.json to finalize. ' +
      '`stage` is optional and only scheduling metadata: `initial` (first checkpoint of a batch) or `partial` ' +
      '(a checkpoint of an unfinished batch) appends `--strict-partial` to the CLI argv, which is what the stage ' +
      'gate accepts as a checkpoint for the next deep dive. It is never a board verdict and never claims complete.' +
      ' Run `dryRun: true` FIRST, before writing the final report: it adds `--dry-run` to the CLI, runs the same ' +
      'validation and returns `{dryRun, ok, issues, stage}` without writing any file, signing finalize.json, ' +
      'recording a Session receipt or advancing any stage gate — exit 0 with `ok: true` only means the dry ' +
      'validation found no issues. A dry run NEVER counts as finalize/HARD FLOW completion.',
    parameters: {
      out: {
        type: 'string',
        required: true,
        description:
          'The `checkup --out` review directory to finalize. The CLI writes `finalize.json` there; ' +
          'this tool reads it in full and records it in the current Session.',
      },
      stage: {
        type: 'string',
        enum: REVIEW_FINALIZE_STAGES,
        description:
          'Optional stage: `initial` (first checkpoint of this review batch) or `partial` (a checkpoint of an ' +
          'unfinished batch). Adds `--strict-partial` to the CLI. Scheduling metadata only — not a board verdict.',
      },
      dryRun: {
        type: 'boolean',
        description:
          'Preflight only (default false). true adds `--dry-run`: the CLI validates and returns ' +
          '`{dryRun: true, ok, issues, stage}` without writing or signing anything. No `finalize.json` is read, ' +
          'no `review-finalized` Session receipt is recorded and no stage gate is advanced — even when exit 0 ' +
          'and `ok: true`. Run this before the real finalize.',
      },
    },
    output: STRUCTURED_OUTPUT,
    execute: async (args, exec) => {
      const tool = REVIEW_FINALIZE_TOOL
      const out = requireOut(tool, text(args.out))
      const stage = stageOf(args.stage)
      const dryRun = args.dryRun === true
      if (dryRun) {
        // Preflight only: return before any projection/session requirement,
        // before reading finalize.json and before appendPluginRecord, so a dry
        // run can never create a Session receipt or advance a stage gate.
        const dryArgv = ['review', 'finalize', '--out', out, '--dry-run']
        if (stage !== undefined) dryArgv.push(REVIEW_FINALIZE_STAGE_FLAG)
        const result = await runFullStdoutCli(
          tool,
          dryArgv,
          REVIEW_FINALIZE_TIMEOUT_MS,
          exec,
        )
        if (result.timedOut || result.aborted) {
          throw new Error(
            `${tool}: the dry-run CLI ` +
              `${result.timedOut ? `did not finish within ${REVIEW_FINALIZE_TIMEOUT_MS}ms` : 'was cancelled'} ` +
              'and was killed; no dry-run result exists.',
          )
        }
        if (result.code !== 0 && result.code !== 1) {
          throw new Error(
            `${tool}: dry-run exited ${result.code === null ? 'without a code' : String(result.code)}; ` +
              'no validation JSON may be read from a failed run. ' +
              `stderr: ${(result.stderr ?? '').trim().slice(0, 1000)}`,
          )
        }
        let parsed: unknown
        try {
          parsed = JSON.parse(result.stdout)
        } catch (error) {
          throw new Error(
            `${tool}: dry-run exit ${String(result.code)} but stdout is not the validation JSON ` +
              `(${(error as Error).message}); nothing was recorded.`,
          )
        }
        if (
          parsed === null ||
          typeof parsed !== 'object' ||
          Array.isArray(parsed) ||
          (parsed as Record<string, unknown>)['dryRun'] !== true
        ) {
          throw new Error(
            `${tool}: dry-run stdout is not {dryRun: true, ok, issues, stage}; nothing was recorded.`,
          )
        }
        return parsed as Record<string, never>
      }
      if (reader === undefined) {
        throw new Error(
          `${tool}: no session-projection service is available (or its registration never became ready), so the ` +
          'receipt could not be recorded in this Session. The plugin declares `sessionProjections` in its inject ' +
          'list; a mount without it cannot promise a Session receipt, and a file-only answer is not accepted as ' +
          'success.',
        )
      }
      const session: Session | undefined = exec.agent?.session
      if (session === undefined) {
        throw new Error(
          `${tool}: this call has no current Session (\`exec.agent.session\` is absent), and a finalize receipt ` +
          'only counts when it is recorded in the Session that delivered it. Nothing was recorded.',
        )
      }

      const reviewDir = resolve(out)
      const directoryKey = directoryKeyOf(reviewDir)
      // argv is the one place this command is spelled; the CLI owns every
      // judgement behind it. `--out` is passed as the caller gave it, and a
      // staged call appends the CLI's own strict-partial opt-in after it.
      const argv = ['review', 'finalize', '--out', out]
      if (stage !== undefined) argv.push(REVIEW_FINALIZE_STAGE_FLAG)
      const receiptPath = join(reviewDir, FINALIZE_RECEIPT_FILE)
      const parsed = await runStructuredCli(
        tool,
        argv,
        REVIEW_FINALIZE_TIMEOUT_MS,
        exec,
        receiptPath,
      )
      const problem = finalizeReceiptProblem(parsed)
      if (problem !== null) {
        throw new Error(
          `${tool}: exit 0 but ${receiptPath} is not a usable delivery receipt: ${problem}. ` +
          'Nothing was recorded in the Session.',
        )
      }
      const receipt = parsed as unknown as ReviewFinalizeReceipt

      const rawCallId: unknown = exec.callId
      const entry: ReviewFinalizedEntry = {
        reviewDir,
        receipt,
        callId: typeof rawCallId === 'string' && rawCallId !== '' ? rawCallId : null,
      }
      // stateOf → spread → append: deliberately synchronous. An `await` here
      // could interleave with another finalize and drop its directory. On the
      // 0.2.2 branch this is the ready handle's read, never the deprecated
      // registry one.
      const current = reader.stateOf(session)
      if (current === undefined) {
        throw new Error(
          `${tool}: the session-projection registry does not serve \`${REVIEW_FINALIZED_KEY}\`, so the receipt ` +
          'has nowhere to be recorded. Nothing was recorded.',
        )
      }
      const receipts: Record<string, ReviewFinalizedEntry> = {
        ...current.receipts,
        [directoryKey]: entry,
      }
      const seq = appendPluginRecord(session, REVIEW_FINALIZED_RECORD, { receipts })

      const result: ReviewFinalizeResult = {
        out,
        reviewDir,
        directoryKey,
        receipt,
        sessionRecord: { type: REVIEW_FINALIZED_RECORD, seq },
        ...(stage === undefined ? {} : { stage }),
      }
      // The shared object output schema infers as `Record<string, never>` (it
      // declares `additionalProperties` without properties), so the typed result
      // is handed back through the transport type it is rendered as.
      return result as unknown as Record<string, never>
    },
    timeoutMs: REVIEW_FINALIZE_TIMEOUT_MS,
  }))
}
