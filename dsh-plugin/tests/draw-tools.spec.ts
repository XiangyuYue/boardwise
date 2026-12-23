import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { existsSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { Context } from '@deepseek-ai/cordis'
import { checkSessionLog, SessionId } from '@deepseek-ai/dsh-session'
import type { SessionHeader } from '@deepseek-ai/dsh-session'
import { ArraySessionData, SessionDataService } from '@deepseek-ai/dsh-session-data'
import type { SessionData, SessionDataCreateOptions } from '@deepseek-ai/dsh-session-data'
import { SessionProjectionRegistry } from '@deepseek-ai/dsh-session-projection'
import { apply } from '../src/index.ts'
import { createDrawWorkflowSessions, mountDrawWorkflowGuard } from '../src/draw-tools.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

interface Tool {
  name: string
  description?: string
  execute: (args: Record<string, unknown>, exec: {
    signal: AbortSignal
    agent?: { session?: object }
  }) => Promise<unknown>
}

/** The host's monotonic tools.guard shape: a denial reason or undefined. */
type DrawGate = (
  execution: { name: string; agent?: { session?: object } },
) => string | { reason: string } | undefined

const exec = { signal: new AbortController().signal }
const saved = { BOARDWISE_EXE: process.env['BOARDWISE_EXE'], PATH: process.env['PATH'] }

function tempDir(prefix = 'boardwise-draw-tools-'): string {
  return mkdtempSync(join(tmpdir(), prefix))
}

function fixture(name: string, content = '{}\n'): string {
  const file = join(tempDir('boardwise-draw-fixture-'), name)
  writeFileSync(file, content, 'utf8')
  return file
}

function registered(): Map<string, Tool> {
  const tools = new Map<string, Tool>()
  apply({ tools: { register: (definition: unknown) => {
    const tool = definition as Tool
    tools.set(tool.name, tool)
    return () => {}
  } } } as never)
  return tools
}

/** In-memory session-data face the real projection registry needs in tests. */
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

/**
 * A tools service shaped like the real DSH host: `guard` and `register` live
 * on the class prototype and read `this.guards` / `this.registered`. Cordis
 * exposes `ctx.tools` as a traceable proxy whose shadow method runs the host
 * method with the calling plugin's context as `this`; a detached bare call
 * (`const register = tools.guard; register(...)`) gets `this === undefined` in
 * strict mode and throws. An object-literal arrow fake hid exactly that
 * production failure. The guard disposer removes only its own guard.
 */
class PrototypeGuardTools {
  readonly registered = new Map<string, Tool>()
  readonly guards: DrawGate[] = []
  guardCalls = 0

  register(definition: unknown): () => void {
    const tool = definition as Tool
    this.registered.set(tool.name, tool)
    return () => {}
  }

  guard(candidate: DrawGate): () => void {
    const receiver: unknown = this
    if (!(receiver instanceof PrototypeGuardTools) || !Array.isArray(this.guards)) {
      throw new TypeError('tools.guard was called without its tools receiver (lost this.guards)')
    }
    this.guardCalls += 1
    this.guards.push(candidate)
    let disposed = false
    return () => {
      if (disposed) return
      disposed = true
      const index = this.guards.indexOf(candidate)
      if (index !== -1) this.guards.splice(index, 1)
    }
  }
}

interface DrawHarness {
  tools: Map<string, Tool>
  gate: DrawGate
  listeners: Map<string, unknown[]>
  service: PrototypeGuardTools
}

/**
 * Register the real plugin on a context with the services the existing gates
 * require, and capture what the host tools service receives. The draw gate is
 * mounted through tools.guard (after the pre-execute waterfall), never as a
 * third tools/pre-execute listener.
 */
async function registeredWithDrawGate(): Promise<DrawHarness> {
  const cordis = new Context()
  new MemorySessionDataService(cordis)
  const projections = new SessionProjectionRegistry(cordis)
  const service = new PrototypeGuardTools()
  const listeners = new Map<string, unknown[]>()
  const pluginCtx = {
    tools: service,
    sessionProjections: projections,
    fs: {},
    workingDirectory: { get: () => '/boardwise-draw-workflow-test' },
    on: (event: string, listener: unknown) => {
      const existing = listeners.get(event)
      if (existing === undefined) listeners.set(event, [listener])
      else existing.push(listener)
      return () => true
    },
  }
  await apply(pluginCtx as never)
  const gate = service.guards[0]
  if (gate === undefined) throw new Error('draw workflow guard was not mounted')
  return { tools: service.registered, gate, listeners, service }
}

async function callObject(name: string, args: Record<string, unknown>): Promise<Record<string, unknown>> {
  const tool = registered().get(name)
  if (tool === undefined) throw new Error(`no such tool: ${name}`)
  const value = await tool.execute(args, exec)
  expect(typeof value).toBe('object')
  expect(value).not.toBeNull()
  return value as Record<string, unknown>
}

describe('boardwise_draw_workflow: required drawing entry', () => {
  it('returns the repository reading set, exact tool route and completion states', async () => {
    const tools = registered()
    const workflow = tools.get('boardwise_draw_workflow')
    expect(workflow).toBeDefined()
    const result = await workflow!.execute({}, exec) as Record<string, unknown>

    expect(result['schema']).toBe('boardwise.draw-workflow/1')
    expect(result['requiredReading']).toEqual(expect.arrayContaining([
      'AGENTS.md',
      '.agents/skills/boardwise-draw/SKILL.md',
      'tasks/draw-line.md',
      'docs/draw-agent-quickstart.md',
      'docs/draw-agent-assets.md',
      'docs/draw.md',
      'docs/schematic-style-spec.md',
    ]))
    expect(result['writeSurface']).toMatchObject({ available: false })
    expect(result['outcomes']).toEqual(expect.objectContaining({
      complete: expect.any(String),
      blocked: expect.any(String),
      pendingVerification: expect.any(String),
    }))

    for (const name of [
      'boardwise_draw_compile',
      'boardwise_draw_lint',
      'boardwise_draw_v4_facts',
      'boardwise_draw_plan',
      'boardwise_draw_explain',
    ]) {
      expect(tools.get(name)?.description).toContain('boardwise_draw_workflow')
    }
  })

  it('appends boardwise_draw_workflow last, keeps every older tool index, and keeps the pre-execute slot at two listeners', async () => {
    const { tools, listeners } = await registeredWithDrawGate()
    expect([...tools.keys()]).toEqual([
      'boardwise_checkup',
      'boardwise_arch',
      'boardwise_doctor',
      'boardwise_bridge',
      'boardwise_review_read',
      'boardwise_review_evidence',
      'boardwise_triage_batch',
      'boardwise_review_finalize',
      'boardwise_parts_hunt',
      'boardwise_pcb_connection',
      'boardwise_pcb_path',
      'boardwise_draw_compile',
      'boardwise_draw_lint',
      'boardwise_draw_v4_facts',
      'boardwise_draw_plan',
      'boardwise_review_net',
      'boardwise_draw_explain',
      'boardwise_lceda_status',
      'boardwise_lceda_preflight',
      'boardwise_lceda_drc',
      'boardwise_lceda_netlist',
      'boardwise_lceda_render',
      'boardwise_review_official_evidence',
      'boardwise_draw_workflow',
    ])
    // present delivery + the composed stage/datasheet gate: the draw entry
    // refusal adds no listener to the shared pre-execute waterfall.
    expect(listeners.get('tools/pre-execute')).toHaveLength(2)
  })

  it('guards exactly the five managed draw tools per Session and per plugin instance, and leaves other tools alone', async () => {
    const { tools, gate } = await registeredWithDrawGate()
    const managed = [
      'boardwise_draw_compile',
      'boardwise_draw_plan',
      'boardwise_draw_lint',
      'boardwise_draw_v4_facts',
      'boardwise_draw_explain',
    ] as const
    const session = {}
    const anotherSession = {}

    for (const name of managed) {
      const denied = gate({ name, agent: { session } })
      expect(denied, name).toEqual(expect.any(String))
      expect(String(denied), name).toMatch(/boardwise_draw_workflow/)
    }
    // No Session at all is not a permit either.
    for (const name of managed) {
      expect(gate({ name }), name).toEqual(expect.any(String))
    }
    // Every non-managed tool passes immediately, before any workflow call:
    // this is the path datasheet-flow's "never touches another tool" counts on.
    for (const name of [
      'present',
      'boardwise_parts_hunt',
      'boardwise_checkup',
      'boardwise_review_finalize',
      'boardwise_bridge',
      'boardwise_lceda_preflight',
      'boardwise_draw_workflow',
    ]) {
      expect(gate({ name, agent: { session } }), name).toBeUndefined()
    }

    // The entry opens the permit for this Session only.
    await tools.get('boardwise_draw_workflow')!.execute({}, { ...exec, agent: { session } })
    for (const name of managed) {
      expect(gate({ name, agent: { session } }), name).toBeUndefined()
    }
    for (const name of managed) {
      expect(gate({ name, agent: { session: anotherSession } }), name).toEqual(expect.any(String))
    }
    expect(gate({ name: 'boardwise_lceda_preflight', agent: { session: anotherSession } }))
      .toBeUndefined()

    // A second plugin instance owns a separate permit store: the first
    // instance's opened Session is not accepted by the second one.
    const second = await registeredWithDrawGate()
    for (const name of managed) {
      expect(second.gate({ name, agent: { session } }), name).toEqual(expect.any(String))
    }
    await second.tools.get('boardwise_draw_workflow')!.execute({}, { ...exec, agent: { session: anotherSession } })
    expect(second.gate({ name: 'boardwise_draw_compile', agent: { session: anotherSession } })).toBeUndefined()
    expect(second.gate({ name: 'boardwise_draw_compile', agent: { session } })).toEqual(expect.any(String))
  })
})

describe('draw workflow guard: host-shaped prototype tools service', () => {
  it('mounts via a method call, keeps the plugin receiver alive, degrades without guard, and its disposer removes the guard', () => {
    const service = new PrototypeGuardTools()
    const sessions = createDrawWorkflowSessions()
    const disposer = mountDrawWorkflowGuard({ tools: service } as never, sessions)
    expect(typeof disposer).toBe('function')
    expect(service.guardCalls).toBe(1)
    expect(service.guards).toHaveLength(1)

    const gate = service.guards[0]!
    const session = {}
    const otherSession = {}
    expect(gate({ name: 'boardwise_draw_compile', agent: { session } })).toEqual(expect.any(String))
    expect(gate({ name: 'present', agent: { session } })).toBeUndefined()
    sessions.open(session)
    expect(gate({ name: 'boardwise_draw_compile', agent: { session } })).toBeUndefined()
    expect(gate({ name: 'boardwise_draw_compile', agent: { session: otherSession } })).toEqual(expect.any(String))

    // The host disposer handed back through mountDrawWorkflowGuard really
    // removes this guard from the service's container, and is idempotent.
    disposer!()
    expect(service.guards).toHaveLength(0)
    disposer!()
    expect(service.guards).toHaveLength(0)

    // A host whose tools service predates guard() still gets no mount and no throw.
    expect(mountDrawWorkflowGuard({ tools: {} } as never, createDrawWorkflowSessions())).toBeUndefined()
    expect(mountDrawWorkflowGuard({} as never, createDrawWorkflowSessions())).toBeUndefined()
  })

  it('the prototype fake rejects a detached bare call, so the old destructured mounting cannot pass unnoticed', () => {
    const service = new PrototypeGuardTools()
    const register = service.guard
    expect(() => register(() => undefined)).toThrow(TypeError)
    expect(service.guards).toHaveLength(0)
    expect(service.guardCalls).toBe(0)
  })

  it('apply mounts exactly one prototype guard with real this and keeps the pre-execute listeners at two', async () => {
    const { tools, listeners, service } = await registeredWithDrawGate()
    expect(service.guardCalls).toBe(1)
    expect(service.guards).toHaveLength(1)
    expect(listeners.get('tools/pre-execute')).toHaveLength(2)

    const gate = service.guards[0]!
    const session = {}
    const otherSession = {}
    expect(gate({ name: 'boardwise_draw_compile', agent: { session } })).toEqual(expect.any(String))
    expect(gate({ name: 'present', agent: { session } })).toBeUndefined()
    expect(gate({ name: 'boardwise_lceda_preflight', agent: { session } })).toBeUndefined()

    await tools.get('boardwise_draw_workflow')!.execute({}, { ...exec, agent: { session } })
    expect(gate({ name: 'boardwise_draw_compile', agent: { session } })).toBeUndefined()
    expect(gate({ name: 'boardwise_draw_compile', agent: { session: otherSession } })).toEqual(expect.any(String))
  })
})

function flagValue(argv: readonly string[], flag: string): string | undefined {
  const index = argv.indexOf(flag)
  return index === -1 ? undefined : argv[index + 1]
}

function writeJson(path: string, value: unknown): void {
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`, 'utf8')
}

function restoreEnv(key: string, value: string | undefined): void {
  if (value === undefined) delete process.env[key]
  else process.env[key] = value
}

beforeEach(() => {
  const exe = join(tempDir('boardwise-bin-'), 'boardwise.exe')
  writeFileSync(exe, '')
  process.env['BOARDWISE_EXE'] = exe
})

afterEach(() => {
  restoreEnv('BOARDWISE_EXE', saved.BOARDWISE_EXE)
  restoreEnv('PATH', saved.PATH)
})

function compileInputs(): { circuit: string; presentation: string; profiles: string } {
  return {
    circuit: fixture('circuit.json'),
    presentation: fixture('presentation.json'),
    profiles: fixture('profiles.json'),
  }
}

function compilePayload(ok: boolean): Record<string, unknown> {
  return {
    command: 'compile',
    ok,
    candidates: ok ? [{ index: 0, key: 'candidate-0', metrics: { errors: 0 } }] : [],
    failures: ok ? [] : [{ category: 'circuit-invalid', detail: 'bad pin', action: 'fix it' }],
    failureRounds: [],
    rejected: [],
    notes: ['x'.repeat(40 * 1024)],
    previews: ok ? ['cand1.svg', 'cand1.layout.json'] : [],
  }
}

/** The page-compiler shape `draw compile --json` writes: `pages`, no `candidates`. */
function pageCompilePayload(ok: boolean): Record<string, unknown> {
  return {
    command: 'compile',
    document: 'page',
    ok,
    pages: ok
      ? [{
        index: 0,
        key: 'page-0',
        modules: [{ id: 'pwr' }, { id: 'sense' }],
        verdict: { ok: true },
      }]
      : [],
    failures: ok
      ? []
      : [{ category: 'module-refused', subject: 'pwr', detail: 'no legal drawing', action: 'widen the sheet' }],
    categories: ok ? {} : { 'module-refused': 1 },
    rejected: [],
    moduleFailureRounds: {},
    moduleLabelFallbacks: {},
    modules: { pwr: { ok }, sense: { ok } },
    notes: ['boardwise-pagecompiler/1: lattice 5 units'],
    previews: ok ? ['cand1.svg', 'cand1.page.json'] : [],
  }
}

describe('boardwise_draw_compile: offline structured transport', () => {
  it('passes every argument and returns the complete JSON file, never stdout', async () => {
    const inputs = compileInputs()
    const intent = fixture('intent.json')
    const out = join(tempDir(), 'nested', 'compiled')
    const payload = compilePayload(true)
    let jsonPath = ''
    const mock = installSpawn((child, _command, args) => {
      jsonPath = flagValue(args, '--json') as string
      writeJson(jsonPath, payload)
      child.out('{not json ' + 'y'.repeat(40 * 1024))
      child.finish(0)
    })

    const value = await callObject('boardwise_draw_compile', {
      ...inputs,
      intent,
      out,
      pageBox: '0,0,1000,800',
    })

    expect(value).toEqual(payload)
    expect(existsSync(out)).toBe(true)
    expect(jsonPath.startsWith(tmpdir())).toBe(true)
    expect(jsonPath.startsWith(out)).toBe(false)
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'draw', 'compile',
      '--circuit', inputs.circuit,
      '--presentation', inputs.presentation,
      '--profiles', inputs.profiles,
      '--out', out,
      '--json', jsonPath,
      '--page-box', '0,0,1000,800',
      '--intent', intent,
    ])
  })

  it('returns the compiler refusal JSON on its documented exit 5', async () => {
    const payload = compilePayload(false)
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(5)
    })

    const value = await callObject('boardwise_draw_compile', compileInputs())

    expect(value).toEqual(payload)
    expect(value['ok']).toBe(false)
    expect(flagValue(spawnedCommand(mock), '--out')).toBeDefined()
  })

  it('does not mistake an unexpected exit for a readable compiler result', async () => {
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, compilePayload(false))
      child.finish(2)
    })
    await expect(callObject('boardwise_draw_compile', compileInputs())).rejects.toThrow(/exit 2/)
  })

  it('refuses a missing spec before spawning anything', async () => {
    const inputs = compileInputs()
    const mock = installSpawn(child => child.finish(0))
    await expect(callObject('boardwise_draw_compile', {
      ...inputs,
      circuit: join(tempDir(), 'missing.json'),
    })).rejects.toThrow(/circuit not found/)
    expect(mock).not.toHaveBeenCalled()
  })

  it('returns a page compile whole, routed by document:"page" instead of candidates', async () => {
    const inputs = compileInputs()
    const payload = pageCompilePayload(true)
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(0)
    })

    const value = await callObject('boardwise_draw_compile', {
      ...inputs,
      pageBox: '0,0,1169,826',
    })

    // The complete object comes back, `pages` and all; nothing is recomputed.
    expect(value).toEqual(payload)
    expect(value['pages']).toHaveLength(1)
    expect(value['candidates']).toBeUndefined()
    expect(flagValue(spawnedCommand(mock), '--page-box')).toBe('0,0,1169,826')
  })

  it('returns the page refusal JSON on exit 5 as well', async () => {
    const payload = pageCompilePayload(false)
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(5)
    })

    const value = await callObject('boardwise_draw_compile', compileInputs())

    expect(value).toEqual(payload)
    expect(value['ok']).toBe(false)
    expect(value['pages']).toEqual([])
    expect(value['failures']).toHaveLength(1)
  })

  it('refuses a page envelope with no pages array, even on exit 0', async () => {
    const payload = pageCompilePayload(true)
    delete payload['pages']
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(0)
    })
    await expect(callObject('boardwise_draw_compile', compileInputs()))
      .rejects.toThrow(/no .*pages.* array/)
  })

  it('still refuses a single-module envelope with no candidates array', async () => {
    const payload = compilePayload(true)
    delete payload['candidates']
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(0)
    })
    await expect(callObject('boardwise_draw_compile', compileInputs()))
      .rejects.toThrow(/no .*candidates.* array/)
  })

  it('names the accepted exit, not exit 0, when a documented refusal writes no JSON', async () => {
    // `draw compile` exits 5 without a file when an input cannot be read, and
    // that exit is accepted by this tool; the missing-file report must say 5.
    installSpawn(child => child.finish(5))
    let message = ''
    try {
      await callObject('boardwise_draw_compile', compileInputs())
    } catch (error) {
      message = (error as Error).message
    }
    expect(message).toMatch(/exit 5 but the CLI did not write the JSON file/)
    expect(message).not.toMatch(/exit 0/)
  })
})

function lintPayload(exitCode: number): Record<string, unknown> {
  return {
    page: 'captured.json',
    source: 'replay',
    findings: exitCode === 0 ? [] : [{ predicate: 'L1', severity: 'ERROR', message: 'overlap' }],
    counts: { ERROR: exitCode, WARN: 0, INFO: 0 },
    exitCode,
    textReadable: true,
    notes: [],
    thresholds: { L1_TEXT_WIRE_PENETRATION: 0.1 },
  }
}

describe('boardwise_draw_lint: offline replay only', () => {
  it('returns the full lint JSON on exit 1 and exposes no live-page argv', async () => {
    const snapshot = fixture('snapshot.json')
    const render = fixture('render.svg', '<svg/>\n')
    const bodies = fixture('bodies.json')
    const netlist = fixture('netlist.json')
    const payload = lintPayload(1)
    let jsonPath = ''
    const mock = installSpawn((child, _command, args) => {
      jsonPath = flagValue(args, '--json') as string
      writeJson(jsonPath, payload)
      child.out('not the answer')
      child.finish(1)
    })

    const value = await callObject('boardwise_draw_lint', { snapshot, render, bodies, netlist })

    expect(value).toEqual(payload)
    const argv = spawnedCommand(mock)
    expect(argv.slice(1)).toEqual([
      'draw', 'lint', '--snapshot', snapshot, '--render', render,
      '--bodies', bodies, '--netlist', netlist, '--json', jsonPath,
    ])
    for (const liveFlag of ['--page', '--project', '--instance', '--port']) {
      expect(argv).not.toContain(liveFlag)
    }
  })

  it('returns a clean replay result on exit 0', async () => {
    const payload = lintPayload(0)
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, payload)
      child.finish(0)
    })
    const value = await callObject('boardwise_draw_lint', {
      snapshot: fixture('snapshot.json'), render: fixture('render.svg', '<svg/>\n'),
    })
    expect(value).toEqual(payload)
  })

  it('keeps exit 2 as an error even when a JSON file exists', async () => {
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, lintPayload(0))
      child.finish(2)
    })
    await expect(callObject('boardwise_draw_lint', {
      snapshot: fixture('snapshot.json'), render: fixture('render.svg', '<svg/>\n'),
    })).rejects.toThrow(/exit 2/)
  })

  it('refuses a live-source envelope instead of presenting it as offline replay', async () => {
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, { ...lintPayload(0), source: 'live' })
      child.finish(0)
    })
    await expect(callObject('boardwise_draw_lint', {
      snapshot: fixture('snapshot.json'), render: fixture('render.svg', '<svg/>\n'),
    })).rejects.toThrow(/source/)
  })
})

/** The `boardwise.v4-facts/1` envelope `draw v4-facts -o` writes. */
function factsPayload(): Record<string, unknown> {
  return {
    schema: 'boardwise.v4-facts/1',
    source: { file: 'demo.eprj3', format: 'eprj3' },
    sourceBoard: { uuid: 'board-1', title: 'Board1' },
    meta: { pageCount: 1 },
    pages: [{ uuid: 'page-1', name: 'P1' }],
    instances: [{ designator: 'U1', instanceId: 'c-inst-u1', page: 'P1', rotation: 0 }],
    symbols: [],
    nets: [
      { name: 'V33', class: 'power', members: ['U1.24'], pages: ['P1'] },
      { name: 'GND', class: 'gnd', members: ['U1.23'], pages: ['P1'] },
    ],
    bus: { memberSemanticsProven: false, recordCounts: { BUS: 0, BUSENTRY: 0 } },
    notes: ['cross-page connectivity is never proven by a shared name'],
  }
}

describe('boardwise_draw_v4_facts: .eprj3 evidence reader', () => {
  it('passes the file through -o and returns the whole envelope, never stdout', async () => {
    const project = fixture('demo.eprj3', '')
    const payload = factsPayload()
    let outPath = ''
    const mock = installSpawn((child, _command, args) => {
      outPath = flagValue(args, '-o') as string
      writeJson(outPath, payload)
      child.out(JSON.stringify(payload) + 'x'.repeat(40 * 1024))
      child.finish(0)
    })

    const value = await callObject('boardwise_draw_v4_facts', { file: project })

    expect(value).toEqual(payload)
    // The transport file is the plugin's own temp dir, never the caller's dir.
    expect(outPath.startsWith(tmpdir())).toBe(true)
    const argv = spawnedCommand(mock)
    expect(argv.slice(1)).toEqual(['draw', 'v4-facts', '--file', project, '-o', outPath])
    // It reads a project; it must not reach a live editor.
    for (const liveFlag of ['--page', '--project', '--instance', '--port']) {
      expect(argv).not.toContain(liveFlag)
    }
  })

  it('passes --board, --profiles and --circuit verbatim when given', async () => {
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '-o') as string, factsPayload())
      child.finish(0)
    })
    const project = fixture('demo.eprj3', '')
    const profiles = fixture('profiles.json')
    const circuit = fixture('circuit.json')

    await callObject('boardwise_draw_v4_facts', {
      file: project, board: 'Board1', profiles, circuit, writeCircuit: true,
    })

    const argv = spawnedCommand(mock)
    expect(flagValue(argv, '--board')).toBe('Board1')
    expect(flagValue(argv, '--profiles')).toBe(profiles)
    expect(flagValue(argv, '--circuit')).toBe(circuit)
    expect(argv).toContain('--out-circuit')
  })

  it('writes the optional documents into out and names them in dshArtifacts', async () => {
    const out = join(tempDir(), 'facts')
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '-o') as string, factsPayload())
      child.finish(0)
    })

    const value = await callObject('boardwise_draw_v4_facts', {
      file: fixture('demo.eprj3', ''),
      out,
      writeCircuit: true,
      writePresentation: true,
      writeEvidence: true,
    })

    expect(value['schema']).toBe('boardwise.v4-facts/1')
    expect(value['dshArtifacts']).toEqual({
      circuit: join(out, 'circuit.json'),
      presentation: join(out, 'presentation.json'),
      evidence: join(out, 'evidence.json'),
    })
    expect(existsSync(out)).toBe(true)
  })

  it('adds no extra key at all when nothing is written', async () => {
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '-o') as string, factsPayload())
      child.finish(0)
    })
    const value = await callObject('boardwise_draw_v4_facts', { file: fixture('demo.eprj3', '') })
    expect(value['dshArtifacts']).toBeUndefined()
  })

  it('keeps exit 2 as an error: an unreadable project returns no facts', async () => {
    const mock = installSpawn(child => {
      child.err('draw v4-facts: not an EasyEDA .epro2 archive')
      child.finish(2)
    })
    await expect(callObject('boardwise_draw_v4_facts', { file: fixture('demo.eprj3', '') }))
      .rejects.toThrow(/exit 2/)
    expect(mock).toHaveBeenCalled()
  })

  it('refuses an envelope that is not boardwise.v4-facts/1', async () => {
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '-o') as string, { ...factsPayload(), schema: 'boardwise.v4-facts/2' })
      child.finish(0)
    })
    await expect(callObject('boardwise_draw_v4_facts', { file: fixture('demo.eprj3', '') }))
      .rejects.toThrow(/schema/)
  })

  it('refuses a missing project before spawning anything', async () => {
    const mock = installSpawn(child => child.finish(0))
    await expect(callObject('boardwise_draw_v4_facts', {
      file: join(tempDir(), 'missing.eprj3'),
    })).rejects.toThrow(/file not found/)
    expect(mock).not.toHaveBeenCalled()
  })
})
