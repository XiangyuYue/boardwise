/**
 * 701B: the datasheet hard flow, driven through the listener `apply` actually
 * mounts and through a real `dsh-session` Session + a real
 * `SessionProjectionRegistry`.
 *
 * Nothing here hand-writes a projection state: every booked hunt is produced by
 * appending the real `tool/call` / `tool/result` pair the harness would append,
 * with the tool text `executeCli` really prints. The two reports are real files
 * read through the same `ctx.fs` contract production uses, so "the newest hunt
 * report is re-read from disk" is proven by editing the file, not by mocking a
 * read.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { isAbsolute, join, sep } from 'node:path'
import { mkdtempSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { Context } from '@deepseek-ai/cordis'
import { checkSessionLog, SessionId } from '@deepseek-ai/dsh-session'
import type { SessionHeader } from '@deepseek-ai/dsh-session'
import { ArraySessionData, SessionDataService } from '@deepseek-ai/dsh-session-data'
import type { SessionData, SessionDataCreateOptions } from '@deepseek-ai/dsh-session-data'
import { Session } from '@deepseek-ai/dsh-session-store'
import { createToolResultMessage } from '@deepseek-ai/dsh-llm'
import { SessionProjectionRegistry } from '@deepseek-ai/dsh-session-projection'
import { apply } from '../src/index.ts'
import {
  DATASHEET_FLOW_PROJECTION_KEY,
  DATASHEET_FLOW_STATE_VERSION,
  HUNT_EXIT_ZERO_MARKER,
  PARTS_HUNT_TOOL,
  createDatasheetFlowGate,
  type BoardwiseDatasheetFlowState,
  type DatasheetFlowReader,
} from '../src/datasheet-flow.ts'
import { REVIEW_FINALIZE_TOOL, directoryKeyOf } from '../src/review-finalize.ts'
import { REVIEW_DELIVERY_EVENT, type DeliveryFileSystem, type DeliveryTarget } from '../src/review-delivery.ts'

type Decision = { kind: 'allow' } | { kind: 'deny'; reason: string }
type Listener = (exec: Exec, next: () => Promise<Decision>) => Promise<Decision>

interface Exec {
  name: string
  arguments: unknown
  agent?: { session: InstanceType<typeof Session> }
  signal: AbortSignal
  callId: string
  token: symbol
}

const savedExe = process.env['BOARDWISE_EXE']

/**
 * A fresh temporary directory. These are deliberately **not** cleaned up: this
 * repository forbids direct deletion (every discarded file goes to the recycle
 * bin), so a test's scratch directories stay in the OS temp folder.
 */
function tempDir(prefix = 'boardwise-df-'): string {
  return mkdtempSync(join(tmpdir(), prefix))
}

/** A `ctx.fs` over the real filesystem: bounded reads, no `node:fs` in src. */
function readingFileSystem(): DeliveryFileSystem {
  const target = (path: string): DeliveryTarget => {
    const absolute = isAbsolute(path) ? path : join(process.cwd(), path)
    return { targetKey: absolute, displayPath: absolute }
  }
  return {
    resolve: path => Promise.resolve(target(path)),
    processPath: value => value.targetKey,
    stat: value =>
      Promise.resolve().then(() => {
        const info = statSync(value.targetKey, { throwIfNoEntry: false })
        if (info === undefined) return undefined
        return info.isFile() ? { type: 'file' as const, size: info.size } : { type: 'directory' as const }
      }),
    contains: (parent, child) =>
      child.targetKey === parent.targetKey || child.targetKey.startsWith(`${parent.targetKey}${sep}`),
    readByteRange: (value, range) =>
      Promise.resolve(
        new Uint8Array(readFileSync(value.targetKey).subarray(range.offset, range.offset + range.length)),
      ),
  }
}

/** Compose one cordis waterfall in registration order, as the registry does. */
function chainOf(listeners: Map<string, Listener[]>, event: string): Listener | undefined {
  const chain = listeners.get(event)
  if (chain === undefined || chain.length === 0) return undefined
  const step = (index: number): Listener => async (exec, next) => {
    const listener = chain[index]
    if (listener === undefined) return next()
    return listener(exec, () => step(index + 1)(exec, next))
  }
  return step(0)
}

interface Harness {
  projections: InstanceType<typeof SessionProjectionRegistry>
  listeners: Map<string, Listener[]>
  names: string[]
  session: (id: string) => InstanceType<typeof Session>
  chain: Listener
  flowState: (session: InstanceType<typeof Session>) => BoardwiseDatasheetFlowState | undefined
  fs: DeliveryFileSystem
}

/** The data service of the harness currently in use; Sessions bind their state cells to it. */
let dataService: MemorySessionDataService | undefined

/** 0.3: the store's `Session` has a private constructor; build it over array data. */
function newSession(id: string): InstanceType<typeof Session> {
  const log = checkSessionLog(SessionId(id), undefined, [], undefined, 'snapshot')
  return Session.fromData(new ArraySessionData(log, dataService as never), { mode: 'create' })
}

/**
 * 0.3: the projection registry keeps its state cells on a `sessionData`
 * service, so these tests mount the in-memory array provider under that name.
 */
class MemorySessionDataService extends SessionDataService {
  constructor(ctx: Context) {
    super(ctx, 'sessionData')
  }

  protected async createData(
    header: SessionHeader,
    options: SessionDataCreateOptions,
  ): Promise<SessionData> {
    const log = checkSessionLog(
      header.id,
      header,
      options.seed,
      options.inheritedEventCount,
      'snapshot',
    )
    return new ArraySessionData(log, this)
  }

  async open(): Promise<never> {
    throw new Error('MemorySessionDataService.open is not used by these tests')
  }
}

/** Register the real plugin on a real registry and capture every listener. */
async function harness(): Promise<Harness> {
  const cordis = new Context()
  dataService = new MemorySessionDataService(cordis)
  const projections = new SessionProjectionRegistry(cordis)
  const listeners = new Map<string, Listener[]>()
  const names: string[] = []
  const fs = readingFileSystem()
  const pluginCtx = {
    tools: {
      register: (definition: unknown) => {
        const tool = definition as { name: string }
        names.push(tool.name)
        return () => {}
      },
    },
    sessionProjections: projections,
    fs,
    workingDirectory: { get: () => process.cwd() },
    on: (event: string, listener: Listener) => {
      const existing = listeners.get(event)
      if (existing === undefined) listeners.set(event, [listener])
      else existing.push(listener)
      return () => true
    },
  }
  await apply(pluginCtx as never)

  const chain = chainOf(listeners, REVIEW_DELIVERY_EVENT)
  if (chain === undefined) throw new Error(`apply did not register ${REVIEW_DELIVERY_EVENT}`)
  return {
    projections,
    listeners,
    names,
    session: id => newSession(id),
    chain,
    flowState: session => projections.stateOf(session, DATASHEET_FLOW_PROJECTION_KEY),
    fs,
  }
}

/* ---------------------------------------------------------------- session log */

function call(
  session: InstanceType<typeof Session>,
  options: { callId: string; name: string; args?: unknown; step: number },
): void {
  session.append('tool/call', {
    turn: 1,
    step: options.step,
    callId: options.callId as never,
    name: options.name,
    arguments: JSON.stringify(options.args ?? {}),
  })
}

function result(
  session: InstanceType<typeof Session>,
  options: { callId: string; step: number; isError?: boolean; text?: string },
): void {
  session.append(
    'tool/result',
    {
      turn: 1,
      step: options.step,
      message: createToolResultMessage({
        callId: options.callId as never,
        content: [{ type: 'text', text: options.text ?? 'done' }],
        isError: options.isError ?? false,
      }),
    },
    { surfaceOp: 'append' },
  )
}

/** The text `executeCli` prints for one hunt run, artifact line included. */
function huntText(options: { out: string; artifactOut?: string; exit?: number; present?: boolean }): string {
  const exit = options.exit ?? 0
  const present = options.present ?? true
  const artifact = join(options.artifactOut ?? options.out, 'hunt-report.json')
  return [
    `${PARTS_HUNT_TOOL}: exit ${exit} (cli: boardwise)`,
    `command: boardwise parts hunt --file board.epro2 --out ${options.out}`,
    'artifacts:',
    `  hunt-report.json: ${artifact} [${present ? 'present' : 'MISSING'}]`,
    '  hunt-plan.json: ' + join(options.out, 'hunt-plan.json') + ' [present]',
    '--- stdout ---',
    'parts: 3 hunted',
  ].join('\n')
}

/** One completed hunt call/result pair, exactly as the host would append it. */
function bookHunt(
  session: InstanceType<typeof Session>,
  options: {
    out: string
    fromReport?: string
    callId?: string
    step?: number
    exit?: number
    present?: boolean
    artifactOut?: string
    isError?: boolean
  },
): void {
  const callId = options.callId ?? 'call-hunt-1'
  const step = options.step ?? 1
  call(session, {
    callId,
    name: PARTS_HUNT_TOOL,
    args: {
      file: 'board.epro2',
      out: options.out,
      ...(options.fromReport === undefined ? {} : { fromReport: options.fromReport }),
    },
    step,
  })
  result(session, {
    callId,
    step,
    isError: options.isError ?? false,
    text: huntText({
      out: options.out,
      ...(options.artifactOut === undefined ? {} : { artifactOut: options.artifactOut }),
      exit: options.exit ?? 0,
      present: options.present ?? true,
    }),
  })
}

/* ------------------------------------------------------------------ fixtures */

/** A checkup report directory holding exactly `needs_datasheet`. */
function reviewDir(needs: unknown): { dir: string; report: string; needs: unknown } {
  const dir = tempDir('boardwise-df-review-')
  const report = join(dir, 'report.json')
  writeFileSync(report, JSON.stringify({ needs_datasheet: needs }, null, 2), 'utf8')
  return { dir, report, needs }
}

/** One hunt directory holding a hunt-report.json with these parts. */
function huntDir(parts: readonly unknown[], offline = false, needs: unknown = []): string {
  const dir = tempDir('boardwise-df-hunt-')
  writeFileSync(
    join(dir, 'hunt-report.json'),
    JSON.stringify(
      {
        board: {
          offline,
          parts: parts.length,
          // 701B-fix: the CLI records the worklist it was handed and that it read
          // the same design source, so the gate can prove the hunt addressed
          // *this* report's rows from *this* board.
          fromReport: { path: 'ignored-by-the-gate', sourceMatched: true, needsDatasheet: needs },
        },
        parts,
      },
      null,
      2,
    ),
    'utf8',
  )
  return dir
}

function part(designator: string, outcome: string, attempt?: unknown): Record<string, unknown> {
  return { designator, outcome, ...(attempt === undefined ? {} : { attempt }) }
}

/** A usable declaration, the only shape that unlocks an unresolved row. */
function declared(stage: 'search' | 'read'): Record<string, unknown> {
  return {
    stage,
    reason: 'searched and found nothing published',
    evidence: ['"ACME1 datasheet" on the search engine: 0 hits'],
    trust: 'agent-declared',
  }
}

/* ------------------------------------------------------------------- driving */

function execFor(
  session: InstanceType<typeof Session> | undefined,
  name: string,
  args: unknown,
  signal = new AbortController().signal,
): Exec {
  return {
    name,
    arguments: args,
    ...(session === undefined ? {} : { agent: { session } }),
    signal,
    callId: 'call-under-test',
    // A recognisable secret: no denial reason may echo it.
    token: Symbol('datasheet-flow-secret-token'),
  }
}

async function decide(
  listener: Listener,
  session: InstanceType<typeof Session> | undefined,
  name: string,
  args: unknown,
  controller = new AbortController(),
): Promise<{ decision: Decision; nextCalls: number; aborted: boolean }> {
  const next = vi.fn(async (): Promise<Decision> => ({ kind: 'allow' }))
  const decision = await listener(execFor(session, name, args, controller.signal), next)
  return { decision, nextCalls: next.mock.calls.length, aborted: controller.signal.aborted }
}

function expectAllowed(outcome: { decision: Decision; nextCalls: number }): void {
  expect(outcome.decision).toEqual({ kind: 'allow' })
  expect(outcome.nextCalls).toBe(1)
}

function expectDenied(
  outcome: { decision: Decision; nextCalls: number; aborted: boolean },
  pattern: RegExp,
): string {
  expect(outcome.aborted).toBe(false)
  expect(outcome.decision.kind).toBe('deny')
  expect(outcome.nextCalls).toBe(0)
  if (outcome.decision.kind !== 'deny') throw new Error('unreachable')
  expect(outcome.decision.reason).toMatch(pattern)
  expect(outcome.decision.reason).not.toContain('datasheet-flow-secret-token')
  return outcome.decision.reason
}

/** The delivery call the gate inspects: a finalize with no stage. */
function deliver(
  listener: Listener,
  session: InstanceType<typeof Session> | undefined,
  out: string,
): Promise<{ decision: Decision; nextCalls: number; aborted: boolean }> {
  return decide(listener, session, REVIEW_FINALIZE_TOOL, { out })
}

beforeEach(() => {
  process.env['BOARDWISE_EXE'] = join(tempDir('boardwise-df-bin-'), 'boardwise.exe')
  writeFileSync(process.env['BOARDWISE_EXE'], '')
})

afterEach(() => {
  if (savedExe === undefined) delete process.env['BOARDWISE_EXE']
  else process.env['BOARDWISE_EXE'] = savedExe
})

/* -------------------------------------------------------------------- tests */

describe('701B registration', () => {
  it('keeps the tool order and the one pre-execute slot, and freezes version 1', async () => {
    const h = await harness()
    expect(h.names.slice(0, 9)).toEqual([
      'boardwise_checkup',
      'boardwise_arch',
      'boardwise_doctor',
      'boardwise_bridge',
      'boardwise_review_read',
      'boardwise_review_evidence',
      'boardwise_triage_batch',
      'boardwise_review_finalize',
      'boardwise_parts_hunt',
    ])
    // The composed slot: `present` plus the stage/datasheet gates, no extra
    // listener on a bus another line counts on.
    expect(h.listeners.get(REVIEW_DELIVERY_EVENT)?.length).toBe(2)
    expect(DATASHEET_FLOW_PROJECTION_KEY).toBe('boardwiseDatasheetFlow')
    expect(DATASHEET_FLOW_STATE_VERSION).toBe(1)
    expect(HUNT_EXIT_ZERO_MARKER).toBe('boardwise_parts_hunt: exit 0')
  })
})

describe('701B no needs_datasheet: the old finalize behaviour', () => {
  it('lets a final delivery through when the report owes nothing', async () => {
    const h = await harness()
    const session = h.session('session-df-none')
    for (const needs of [undefined, [], 'not-a-list', null]) {
      const { dir } = reviewDir(needs)
      expectAllowed(await deliver(h.chain, session, dir))
    }
  })

  it('refuses a final delivery when there is no report.json under this out', async () => {
    const h = await harness()
    const session = h.session('session-df-noreport')
    // 701B-fix (F3): an unknown worklist is not an empty one. A relative `out`
    // resolved against the wrong directory looks exactly like this.
    const reason = expectDenied(
      await deliver(h.chain, session, tempDir('boardwise-df-empty-')),
      /no report\.json inside/,
    )
    expect(reason).toContain('absolute `out`')
    // … and the staged checkpoints are still untouched.
    expectAllowed(await decide(h.chain, session, REVIEW_FINALIZE_TOOL, { out: tempDir('boardwise-df-empty-'), stage: 'partial' }))
  })

  it('never touches a staged checkpoint, even with a full worklist', async () => {
    const h = await harness()
    const session = h.session('session-df-staged')
    const { dir } = reviewDir([{ part: 'U1' }, { part: 'U2' }])
    for (const stage of ['initial', 'partial']) {
      expectAllowed(await decide(h.chain, session, REVIEW_FINALIZE_TOOL, { out: dir, stage }))
    }
    // The unstaged call in the same Session is still refused.
    expectDenied(await deliver(h.chain, session, dir), /needs_datasheet/)
  })

  it('never touches another tool, including the hunt that could satisfy it', async () => {
    const h = await harness()
    const session = h.session('session-df-others')
    const { dir } = reviewDir([{ part: 'U1' }])
    for (const [name, args] of [
      ['present', { files: [] }],
      [PARTS_HUNT_TOOL, { file: 'board.epro2', out: tempDir('boardwise-df-hunt-') }],
      ['boardwise_checkup', { file: 'board.epro2', out: dir }],
      ['boardwise_draw_compile', { circuit: 'x' }],
    ] as const) {
      expectAllowed(await decide(h.chain, session, name, args))
    }
  })
})

describe('701B a completed, bound hunt is the only key', () => {
  it('refuses a final delivery when no hunt was booked, and names the next call', async () => {
    const h = await harness()
    const session = h.session('session-df-nohunt')
    const { dir } = reviewDir([{ part: 'U1' }, { part: 'U2' }])
    const reason = expectDenied(await deliver(h.chain, session, dir), /lists 2 part\(s\)/)
    expect(reason).toContain(PARTS_HUNT_TOOL)
    expect(reason).toContain('fromReport=')
    expect(reason).toContain('stage=initial|partial')
  })

  it('does not book an exit 2, a MISSING artifact, an errored result or another out', async () => {
    const h = await harness()
    const session = h.session('session-df-badhunt')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const out = huntDir([part('U1', 'facts-accepted')], false, needs)
    const elsewhere = huntDir([part('U1', 'facts-accepted')], false, needs)

    bookHunt(session, { out, fromReport: report, callId: 'call-exit2', step: 1, exit: 2 })
    bookHunt(session, { out, fromReport: report, callId: 'call-missing', step: 3, present: false })
    bookHunt(session, { out, fromReport: report, callId: 'call-error', step: 5, isError: true })
    bookHunt(session, { out, fromReport: report, callId: 'call-otherout', step: 7, artifactOut: elsewhere })
    // A run whose artifact line names another directory is not this hunt's run.
    expect(h.flowState(session)?.hunts).toEqual([])
    expectDenied(await deliver(h.chain, session, dir), /no completed datasheet hunt/)
  })

  it('refuses a hunt bound to another report, and a hunt from another Session', async () => {
    const h = await harness()
    const mine = h.session('session-df-mine')
    const other = h.session('session-df-other')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const otherReview = reviewDir([{ part: 'U1' }])
    const out = huntDir([part('U1', 'facts-accepted')], false, needs)

    // Booked in *this* Session, but bound to a different report directory …
    bookHunt(mine, { out, fromReport: otherReview.report })
    expectDenied(await deliver(h.chain, mine, dir), /no completed datasheet hunt/)
    // … and the same hunt shape booked in another Session does not unlock mine.
    bookHunt(other, { out, fromReport: report })
    expectDenied(await deliver(h.chain, mine, dir), /no completed datasheet hunt/)
    expectAllowed(await deliver(h.chain, other, dir))
  })

  it('re-reads the newest hunt report: a vanished or edited file decides again', async () => {
    const h = await harness()
    const session = h.session('session-df-reread')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const out = huntDir([part('U1', 'facts-accepted')], false, needs)
    bookHunt(session, { out, fromReport: report })
    expectAllowed(await deliver(h.chain, session, dir))

    // The same booked hunt, but the artifact now carries a blocker.
    writeFileSync(
      join(out, 'hunt-report.json'),
      JSON.stringify({
        board: { offline: false, fromReport: { path: 'ignored', sourceMatched: true, needsDatasheet: needs } },
        parts: [part('U1', 'needs-search')],
      }),
      'utf8',
    )
    expectDenied(await deliver(h.chain, session, dir), /needs a search/)

    // A booked hunt whose artifact is not on disk any more: MISSING, never
    // "assume the run that reported it present was fine".
    const vanished = tempDir('boardwise-df-gone-')
    bookHunt(session, { out: vanished, fromReport: report, callId: 'call-hunt-2', step: 9 })
    expectDenied(await deliver(h.chain, session, dir), /has no hunt-report\.json on disk any more/)
    expect(h.flowState(session)?.hunts.length).toBe(2)
  })
})

describe('701B outcome vocabulary', () => {
  async function deliverWith(parts: readonly unknown[], offline = false): Promise<{ h: Harness; session: InstanceType<typeof Session>; dir: string }> {
    const h = await harness()
    const session = h.session(`session-df-${Math.random().toString(36).slice(2)}`)
    const rows = parts.map(item => ({ part: (item as { designator: string }).designator }))
    const { dir, report, needs } = reviewDir(rows)
    const out = huntDir(parts, offline, needs)
    bookHunt(session, { out, fromReport: report })
    return { h, session, dir }
  }

  it('lets every resolved outcome through', async () => {
    const { h, session, dir } = await deliverWith([
      part('U1', 'no-identity'),
      part('U2', 'extracted'),
      part('U3', 'cached'),
      part('R1', 'facts-accepted'),
    ])
    expectAllowed(await deliver(h.chain, session, dir))
  })

  it('refuses a search-group row and points at answers / a search attempt', async () => {
    for (const outcome of ['needs-search', 'service-unknown', 'pdf-unavailable', 'no-pdf-url', 'download-failed']) {
      const { h, session, dir } = await deliverWith([part('U9', outcome)])
      const reason = expectDenied(await deliver(h.chain, session, dir), /needs a search \(answers\)/)
      expect(reason).toContain('U9')
      expect(reason).toContain('answers')
      expect(reason).toContain('search` attempt')
    }
  })

  it('refuses a read-group row and points at claims / a read attempt', async () => {
    for (const outcome of ['no-facts', 'parse-failed', 'facts-rejected']) {
      const { h, session, dir } = await deliverWith([part('U8', outcome)])
      const reason = expectDenied(await deliver(h.chain, session, dir), /needs a document read \(claims\)/)
      expect(reason).toContain('U8')
      expect(reason).toContain('claims')
      expect(reason).toContain('read` attempt')
    }
  })

  it('lets a declared unresolved part through, and never calls it a found datasheet', async () => {
    const { h, session, dir } = await deliverWith([
      part('U1', 'search-unresolved', declared('search')),
      part('U2', 'read-unresolved', declared('read')),
    ])
    expectAllowed(await deliver(h.chain, session, dir))
  })

  it('refuses a declaration that is not usable as written', async () => {
    const cases: [unknown, RegExp][] = [
      [undefined, /is not usable/],
      [declared('read'), /stage is "read", not "search"/],
      [{ ...declared('search'), trust: 'machine_verified' }, /trust is "machine_verified"/],
      [{ ...declared('search'), reason: '   ' }, /no reason/],
      [{ ...declared('search'), evidence: [] }, /no non-empty evidence/],
      [{ ...declared('search'), evidence: ['', '  '] }, /no non-empty evidence/],
    ]
    for (const [attempt, pattern] of cases) {
      const { h, session, dir } = await deliverWith([part('U7', 'search-unresolved', attempt)])
      const reason = expectDenied(await deliver(h.chain, session, dir), pattern)
      expect(reason).toContain('U7')
      expect(reason).toContain('trust=agent-declared')
      expect(reason).toContain('attempts')
    }
  })

  it('lets deferred-online through only in an explicit offline hunt', async () => {
    const offline = await deliverWith([part('U5', 'deferred-online')], true)
    expectAllowed(await deliver(offline.h.chain, offline.session, offline.dir))

    const online = await deliverWith([part('U5', 'deferred-online')], false)
    const reason = expectDenied(await deliver(online.h.chain, online.session, online.dir), /deferred by an explicit offline run/)
    expect(reason).toContain('U5')
    expect(reason).toContain('without offline')
  })

  it('does not let offline excuse a document that is already on disk', async () => {
    const { h, session, dir } = await deliverWith([part('U6', 'no-facts')], true)
    expectDenied(await deliver(h.chain, session, dir), /needs a document read \(claims\)/)
  })

  it('refuses an unknown designator and an outcome outside the vocabulary', async () => {
    const unknown = await deliverWith([part('ZZ1', 'unknown-designator')])
    const reason = expectDenied(
      await deliver(unknown.h.chain, unknown.session, unknown.dir),
      /cannot be closed by any declaration/,
    )
    expect(reason).toContain('ZZ1')

    const typo = await deliverWith([part('U1', 'needs-serach')])
    expectDenied(await deliver(typo.h.chain, typo.session, typo.dir), /cannot be closed by any declaration/)
  })

  it('refuses a hunt report with no parts array', async () => {
    const h = await harness()
    const session = h.session('session-df-noparts')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const out = tempDir('boardwise-df-noparts-')
    writeFileSync(
      join(out, 'hunt-report.json'),
      JSON.stringify({ board: { offline: false, fromReport: { path: 'ignored', sourceMatched: true, needsDatasheet: needs } } }),
      'utf8',
    )
    bookHunt(session, { out, fromReport: report })
    expectDenied(await deliver(h.chain, session, dir), /no `parts` array/)
  })

  it('refuses an empty parts array: nothing was addressed', async () => {
    const h = await harness()
    const session = h.session('session-df-emptyparts')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }, { part: 'U2' }])
    const out = huntDir([], false, needs)
    bookHunt(session, { out, fromReport: report })
    expectDenied(await deliver(h.chain, session, dir), /empty `parts` array/)
  })

  it('refuses a --limit window that leaves a needed designator without a row', async () => {
    const h = await harness()
    const session = h.session('session-df-limit')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }, { part: 'U2' }])
    // `--limit 1`: the recorded worklist is complete, the run covered one part.
    const out = huntDir([part('U1', 'facts-accepted')], false, needs)
    bookHunt(session, { out, fromReport: report })
    const reason = expectDenied(await deliver(h.chain, session, dir), /`--limit` window/)
    expect(reason).toContain('U2')
    expect(reason).not.toContain('U1)')
  })

  it('refuses a hunt for a worklist that changed in the same directory', async () => {
    const h = await harness()
    const session = h.session('session-df-recheckup')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }, { part: 'U2' }])
    const stale = huntDir([part('U1', 'facts-accepted'), part('U2', 'facts-accepted')], false, [needs[0]])
    bookHunt(session, { out: stale, fromReport: report })
    const reason = expectDenied(await deliver(h.chain, session, dir), /was not built for this worklist/)
    expect(reason).toContain('1 row(s) but this report lists 2')

    // A re-run checkup adding a part to the same directory is the same story in
    // the other direction: the hunt answered the old list, not this one.
    const forward = huntDir([part('U1', 'facts-accepted')], false, [{ part: 'U1' }])
    bookHunt(session, { out: forward, fromReport: report, callId: 'call-forward', step: 11 })
    expectDenied(await deliver(h.chain, session, dir), /was not built for this worklist/)
  })

  it('refuses a hunt report from before the worklist column existed', async () => {
    const h = await harness()
    const session = h.session('session-df-oldhunt')
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const out = tempDir('boardwise-df-old-')
    writeFileSync(
      join(out, 'hunt-report.json'),
      JSON.stringify({ board: { offline: false, parts: 1 }, parts: [part('U1', 'facts-accepted')] }),
      'utf8',
    )
    bookHunt(session, { out, fromReport: report })
    expectDenied(await deliver(h.chain, session, dir), /board\.fromReport` is missing/)
    expect(needs).toEqual([{ part: 'U1' }])
  })

  it('lets an explicitly offline hunt answer the search group as a zero-outbound exit', async () => {    const { h, session, dir } = await deliverWith([
      part('P0', 'needs-search'),
      part('P1', 'service-unknown'),
      part('P2', 'pdf-unavailable'),
      part('P3', 'no-pdf-url'),
      part('P4', 'download-failed'),
    ], true)
    expectAllowed(await deliver(h.chain, session, dir))
  })

  it('still refuses a read the cache already holds when the hunt was offline', async () => {
    const { h, session, dir } = await deliverWith([part('P0', 'no-facts'), part('P1', 'needs-search')], true)
    expectDenied(await deliver(h.chain, session, dir), /needs a document read \(claims\)/)
  })

  /* ------------------------------------------------ identity coverage (F1) */

  /** One hunt row carrying the identity the CLI resolved for that part. */
  function withIdentity(designator: string, identity: Record<string, string>, outcome = 'facts-accepted'): Record<string, unknown> {
    return { designator, identity, outcome }
  }

  /** A hunt directory whose recorded worklist is exactly `needs`, booked to `report`. */
  function booked(
    session: InstanceType<typeof Session>,
    needs: readonly unknown[],
    parts: readonly unknown[],
    report: string,
  ): string {
    const out = huntDir(parts, false, needs)
    bookHunt(session, { out, fromReport: report })
    return out
  }

  async function reviewOf(needs: unknown): Promise<{
    h: Harness
    session: InstanceType<typeof Session>
    dir: string
    report: string
  }> {
    const h = await harness()
    const session = h.session(`session-df-${Math.random().toString(36).slice(2)}`)
    const { dir, report } = reviewDir(needs)
    return { h, session, dir, report }
  }

  it('refuses a --limit run that hunted only the first identity of one designator (F1)', async () => {
    const needs = [{ part: 'U1', boards: [{ board: 'B1', mpn: 'X' }, { board: 'B2', mpn: 'Y' }] }]
    const { h, session, dir, report } = await reviewOf(needs)
    booked(session, needs, [withIdentity('U1', { mpn: 'X' })], report)
    const reason = expectDenied(await deliver(h.chain, session, dir), /no row for U1\(mpn=Y\)/)
    expect(reason).not.toContain('U1(mpn=X)')

    // Both identities hunted: the same list is answered twice, and it passes.
    const both = await reviewOf(needs)
    booked(both.session, needs, [withIdentity('U1', { mpn: 'X' }), withIdentity('U1', { mpn: 'Y' })], both.report)
    expectAllowed(await deliver(both.h.chain, both.session, both.dir))
  })

  it('treats "that board has no identity" as its own required part', async () => {
    const needs = [{ part: 'C2', boards: [{ board: 'B1', mpn: 'X' }, { board: 'B2' }] }]
    const { h, session, dir, report } = await reviewOf(needs)
    booked(session, needs, [withIdentity('C2', { mpn: 'X' })], report)
    const reason = expectDenied(await deliver(h.chain, session, dir), /no row for C2\b/)
    expect(reason).not.toContain('C2(mpn=X)')

    const both = await reviewOf(needs)
    booked(both.session, needs, [withIdentity('C2', { mpn: 'X' }), withIdentity('C2', {})], both.report)
    expectAllowed(await deliver(both.h.chain, both.session, both.dir))
  })

  it('does not demand a C-number the report never recorded', async () => {
    // A real `boards[]` row is {board, mpn, name, value}: no C-number at all,
    // while the hunt's own row usually resolves one. Demanding `lcsc === ''`
    // here would refuse every multi-board part that carries a C-number.
    const needs = [{ part: 'U5', boards: [{ board: 'B1', mpn: 'X' }] }]
    const withC = await reviewOf(needs)
    booked(withC.session, needs, [withIdentity('U5', { mpn: 'X', lcsc: 'C12345' })], withC.report)
    expectAllowed(await deliver(withC.h.chain, withC.session, withC.dir))

    // … and the same for a placement the report says has no MPN.
    const noMpn = [{ part: 'C7', boards: [{ board: 'B2', mpn: '' }] }]
    const blank = await reviewOf(noMpn)
    booked(blank.session, noMpn, [withIdentity('C7', { mpn: '', lcsc: 'C12345' })], blank.report)
    expectAllowed(await deliver(blank.h.chain, blank.session, blank.dir))

    // A C-number the report *does* record is still compared exactly.
    const explicit = [{ part: 'U6', boards: [{ board: 'B1', mpn: 'X', lcsc: 'C111' }] }]
    const wrong = await reviewOf(explicit)
    booked(wrong.session, explicit, [withIdentity('U6', { mpn: 'X', lcsc: 'C222' })], wrong.report)
    expectDenied(await deliver(wrong.h.chain, wrong.session, wrong.dir), /no row for U6\(mpn=X, lcsc=C111\)/)
  })

  it('lets one row answer the same identity on several boards', async () => {    const needs = [{ part: 'R1', boards: [{ board: 'B1', mpn: 'ACME1' }, { board: 'B2', mpn: 'acme1' }] }]
    const { h, session, dir, report } = await reviewOf(needs)
    booked(session, needs, [withIdentity('R1', { mpn: 'acme1' })], report)
    expectAllowed(await deliver(h.chain, session, dir))
  })

  it('falls back to the row\'s own identity when it has no boards list', async () => {
    const needs = [{ part: 'U3', mpn: 'ACME2' }]
    const { h, session, dir, report } = await reviewOf(needs)
    booked(session, needs, [withIdentity('U3', { mpn: 'ACME2' })], report)
    expectAllowed(await deliver(h.chain, session, dir))

    const other = await reviewOf(needs)
    booked(other.session, needs, [withIdentity('U3', { mpn: 'ACME9' })], other.report)
    expectDenied(await deliver(other.h.chain, other.session, other.dir), /no row for U3\(mpn=ACME2\)/)
  })

  it('requires the hunt to prove it read the same design source', async () => {
    const needs = [{ part: 'U4' }]
    for (const flag of [false, undefined]) {
      const { h, session, dir, report } = await reviewOf(needs)
      const out = huntDir([part('U4', 'facts-accepted')], false, needs)
      writeFileSync(
        join(out, 'hunt-report.json'),
        JSON.stringify({
          board: {
            offline: false,
            fromReport: { path: 'ignored', ...(flag === undefined ? {} : { sourceMatched: flag }), needsDatasheet: needs },
          },
          parts: [part('U4', 'facts-accepted')],
        }),
        'utf8',
      )
      bookHunt(session, { out, fromReport: report })
      expectDenied(await deliver(h.chain, session, dir), /sourceMatched` is not true/)
    }
  })
})

describe('701B unprovable state fails closed', () => {
  it('refuses a final delivery with no Session', async () => {
    const h = await harness()
    const { dir } = reviewDir([{ part: 'U1' }])
    expectDenied(await deliver(h.chain, undefined, dir), /no current Session/)
  })

  it('refuses a projection state it cannot read, and reads a version-1 one that predates the optional columns', async () => {
    const { dir, report, needs } = reviewDir([{ part: 'U1' }])
    const out = huntDir([part('U1', 'facts-accepted')], false, needs)
    const session = newSession('session-df-state')
    const workingDirectory = { get: () => process.cwd() }

    const broken: DatasheetFlowReader = { stateOf: () => ({ version: 0, hunts: [] }) as never }
    const brokenGate = createDatasheetFlowGate({ flow: broken, fs: readingFileSystem(), workingDirectory })
    expectDenied(await deliver(brokenGate, session, dir), /unavailable or unreadable/)

    const throwing: DatasheetFlowReader = {
      stateOf: () => {
        throw new Error('the projection exploded')
      },
    }
    const throwingGate = createDatasheetFlowGate({ flow: throwing, fs: readingFileSystem(), workingDirectory })
    expectDenied(await deliver(throwingGate, session, dir), /could not be verified/)

    // A version-1 state written before `pending` existed still reads: only the
    // two required columns of a booked hunt are needed to match it.
    const legacy: DatasheetFlowReader = {
      stateOf: () => ({
        version: 1,
        hunts: [{
          callId: 'call-legacy',
          time: 1,
          step: 1,
          out,
          outKey: directoryKeyOf(out),
          reportDir: dir,
          reportKey: directoryKeyOf(dir),
        }],
      }) as never,
    }
    const legacyGate = createDatasheetFlowGate({ flow: legacy, fs: readingFileSystem(), workingDirectory })
    expectAllowed(await deliver(legacyGate, session, dir))
    expect(report).toContain('report.json')
  })

  it('refuses an unreadable checkup report instead of guessing the worklist', async () => {
    const h = await harness()
    const session = h.session('session-df-badreport')
    const dir = tempDir('boardwise-df-bad-')
    writeFileSync(join(dir, 'report.json'), '{ not json', 'utf8')
    expectDenied(await deliver(h.chain, session, dir), /is not valid JSON/)
  })
})
