import { spawn } from 'node:child_process'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../src/index.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

/** One tool call, as the registry would make it. */
interface Tool {
  name: string
  description: string
  parameters: Record<string, { type: string; required?: true; enum?: readonly string[] }>
  output: { schema: { type: string } }
  timeoutMs?: number
  execute: (args: Record<string, unknown>, exec: { signal: AbortSignal }) => Promise<string>
}

const exec = { signal: new AbortController().signal }
const made: string[] = []
const saved = { BOARDWISE_EXE: process.env['BOARDWISE_EXE'] }

/** A real BOARD uuid of the MOTOR fixture (698): an identity, never prose. */
const VALID_BOARD = 'd4e25055678bdfd7'

/** Both doors of 652, and the command path each one spawns. */
const DOORS = [
  { tool: 'boardwise_review_net', head: ['review-net'] },
  { tool: 'boardwise_draw_explain', head: ['draw', 'explain'] },
] as const

function tempDir(prefix = 'boardwise-net-queries-'): string {
  const dir = mkdtempSync(join(tmpdir(), prefix))
  made.push(dir)
  return dir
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

function toolNamed(name: string): Tool {
  const tool = registered().get(name)
  if (tool === undefined) throw new Error(`${name} is not registered`)
  return tool
}

/** The project both commands read: a file is all they need (no live editor). */
let project = ''

async function call(tool: string, args: Record<string, unknown>): Promise<string> {
  return await toolNamed(tool).execute({ file: project, ...args }, exec)
}

/** How many times the CLI was spawned, for the "refused before spawn" pins. */
function spawnCount(): number {
  return (vi.mocked(spawn) as unknown as { mock: { calls: unknown[] } }).mock.calls.length
}

beforeEach(() => {
  const bin = join(tempDir('boardwise-bin-'), 'boardwise.exe')
  writeFileSync(bin, '')
  process.env['BOARDWISE_EXE'] = bin
  project = join(tempDir('boardwise-project-'), 'board.epro2')
  writeFileSync(project, '')
  ;(vi.mocked(spawn) as unknown as { mock: { calls: unknown[] } }).mock.calls.length = 0
})

afterEach(() => {
  for (const dir of made.splice(0)) rmSync(dir, { recursive: true, force: true })
  if (saved.BOARDWISE_EXE === undefined) delete process.env['BOARDWISE_EXE']
  else process.env['BOARDWISE_EXE'] = saved.BOARDWISE_EXE
})

describe('the two netlist query doors: the registered surface', () => {
  it('declares the same nine parameters on both, with the file required and no project/instance', () => {
    for (const { tool } of DOORS) {
      const declared = toolNamed(tool)
      expect(Object.keys(declared.parameters)).toEqual([
        'file', 'summary', 'net', 'part', 'from', 'to', 'sourceId', 'fromSourceId', 'toSourceId',
        'board',
      ])
      // The CLI takes its project as a positional; a missing one is refused here
      // so argparse's "required argument" exit 2 never reads as a refusal of a
      // question that was actually asked.
      expect(declared.parameters['file']?.required).toBe(true)
      for (const field of [
        'summary', 'net', 'part', 'from', 'to', 'sourceId', 'fromSourceId', 'toSourceId', 'board',
      ]) {
        expect(declared.parameters[field]?.required).toBeUndefined()
      }
      expect(declared.parameters['summary']?.type).toBe('boolean')
      for (const field of [
        'net', 'part', 'from', 'to', 'sourceId', 'fromSourceId', 'toSourceId', 'board',
      ]) {
        expect(declared.parameters[field]?.type).toBe('string')
      }
      // Neither command reaches the live editor, so there is nothing to route
      // and no window to pick: the file is the identity.
      expect(declared.parameters['project']).toBeUndefined()
      expect(declared.parameters['instance']).toBeUndefined()
      expect(declared.timeoutMs).toBe(120_000)
      expect(declared.output.schema.type).toBe('string')
    }
  })

  it('promises one document, the three exit codes and no judgement of its own', () => {
    for (const { tool } of DOORS) {
      const description = toolNamed(tool).description
      expect(description).toMatch(/boardwise\.netQuery\/1/)
      expect(description).toMatch(/same-net/)
      expect(description).toMatch(/unknown/)
      expect(description).toMatch(/Exit 0 = answered, 2 = the parameters or the queried name were refused/)
      expect(description).toMatch(/3 = the model states no part at all/)
      expect(description).toMatch(/stays in the CLI/)
      // Read-only on both doors: nothing is drawn, planned or written.
      expect(description).toMatch(/nothing is drawn or written|Draws nothing, plans nothing and writes nothing/)
    }
    expect(toolNamed('boardwise_review_net').description).toMatch(/review line/)
    expect(toolNamed('boardwise_draw_explain').description).toMatch(/before any geometry exists/)
  })
})

describe('the two netlist query doors: argv', () => {
  it('spawns review-net with the file and one --summary', async () => {
    const mock = installSpawn(child => child.finish(0))

    await call('boardwise_review_net', { summary: true })

    expect(spawnedCommand(mock).slice(1)).toEqual(['review-net', project, '--summary'])
    // The answers are stdout JSON: there is no --json file to read instead.
    // (`--board` is a real flag since 698 and is pinned by its own cases below.)
    for (const flag of ['--json', '--out', '--project', '--instance']) {
      expect(spawnedCommand(mock)).not.toContain(flag)
    }
  })

  it('spawns draw explain with the file and one --summary', async () => {
    const mock = installSpawn(child => child.finish(0))

    await call('boardwise_draw_explain', { summary: true })

    expect(spawnedCommand(mock).slice(1)).toEqual(['draw', 'explain', project, '--summary'])
  })

  it('maps net, part, from/to and sourceId onto the flags the CLI defines', async () => {
    const cases: { args: Record<string, unknown>; tail: string[] }[] = [
      { args: { net: 'VCC' }, tail: ['--net', 'VCC'] },
      { args: { part: 'R1' }, tail: ['--part', 'R1'] },
      { args: { from: 'R1.2', to: 'C7.1' }, tail: ['--from', 'R1.2', '--to', 'C7.1'] },
      { args: { part: 'R1', sourceId: 'gge123' }, tail: ['--part', 'R1', '--source-id', 'gge123'] },
      {
        args: { from: 'R1.2', to: 'C7.1', sourceId: 'gge123' },
        tail: ['--from', 'R1.2', '--to', 'C7.1', '--source-id', 'gge123'],
      },
      // 697: one instance id per end, and only the ends that were named.
      {
        args: { from: 'U15.1', to: 'U15.8', fromSourceId: 'p1', toSourceId: 'p2' },
        tail: ['--from', 'U15.1', '--to', 'U15.8', '--from-source-id', 'p1', '--to-source-id', 'p2'],
      },
      {
        args: { from: 'U15.1', to: 'U15.8', fromSourceId: 'p1' },
        tail: ['--from', 'U15.1', '--to', 'U15.8', '--from-source-id', 'p1'],
      },
      {
        args: { from: 'U15.1', to: 'U15.8', toSourceId: 'p2' },
        tail: ['--from', 'U15.1', '--to', 'U15.8', '--to-source-id', 'p2'],
      },
      // Trimmed like every other value, and never invented.
      {
        args: { from: 'U15.1', to: 'U15.8', fromSourceId: '  p1  ', toSourceId: 'p2' },
        tail: ['--from', 'U15.1', '--to', 'U15.8', '--from-source-id', 'p1', '--to-source-id', 'p2'],
      },
      // 698: which board of a multi-board project — forwarded trimmed, last.
      { args: { summary: true, board: 'd4e25055678bdfd7' }, tail: ['--summary', '--board', 'd4e25055678bdfd7'] },
      // The uuid is an identity: forwarded byte for byte, never trimmed.
      { args: { net: 'GND', board: VALID_BOARD }, tail: ['--net', 'GND', '--board', VALID_BOARD] },
      {
        args: { part: 'U1', sourceId: 'gge123', board: 'b1' },
        tail: ['--part', 'U1', '--source-id', 'gge123', '--board', 'b1'],
      },
      {
        args: { from: 'U15.1', to: 'U15.8', fromSourceId: 'p1', board: 'b1' },
        tail: ['--from', 'U15.1', '--to', 'U15.8', '--from-source-id', 'p1', '--board', 'b1'],
      },
    ]
    for (const { tool, head } of DOORS) {
      for (const { args, tail } of cases) {
        const mock = installSpawn(child => child.finish(0))
        await call(tool, args)
        expect(spawnedCommand(mock).slice(1)).toEqual([...head, project, ...tail])
      }
    }
  })

  it('trims what it forwards without inventing a REF.PIN or net-name syntax check', async () => {
    const mock = installSpawn(child => child.finish(0))

    // `nope.9` and `not-a-net` are forwarded as given: whether they resolve is
    // the CLI's judgement, and its refusal is the answer.
    await call('boardwise_review_net', { from: '  R1.2  ', to: ' nope.9 ' })
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'review-net', project, '--from', 'R1.2', '--to', 'nope.9',
    ])

    installSpawn(child => child.finish(2))
    await call('boardwise_draw_explain', { net: ' not-a-net ' })
    expect(spawnedCommand(mock).slice(1)).toEqual(['draw', 'explain', project, '--net', 'not-a-net'])
  })
})

describe('the two netlist query doors: refusals before the spawn', () => {
  const refusals: { why: string; args: Record<string, unknown>; message: RegExp }[] = [
    { why: 'no question', args: {}, message: /name exactly one question/ },
    { why: 'summary false', args: { summary: false }, message: /name exactly one question/ },
    {
      why: 'two questions',
      args: { summary: true, net: 'VCC' },
      message: /name exactly one question/,
    },
    {
      why: 'net and part together',
      args: { net: 'VCC', part: 'R1' },
      message: /name exactly one question/,
    },
    { why: 'from without to', args: { from: 'R1.2' }, message: /from and to are one question/ },
    { why: 'to without from', args: { to: 'R1.2' }, message: /from and to are one question/ },
    {
      why: 'a blank second end',
      args: { from: 'R1.2', to: '   ' },
      message: /from and to are one question/,
    },
    {
      why: 'a blank first end',
      args: { from: '', to: 'C7.1' },
      message: /from and to are one question/,
    },
    {
      why: 'sourceId beside summary',
      args: { summary: true, sourceId: 'gge123' },
      message: /sourceId names one instance/,
    },
    {
      why: 'sourceId beside net',
      args: { net: 'VCC', sourceId: 'gge123' },
      message: /sourceId names one instance/,
    },
    // 697: one identity source, one pair, no blank end.
    {
      why: 'sourceId beside a per-end id',
      args: { from: 'U15.1', to: 'U15.8', sourceId: 'p1', fromSourceId: 'p1' },
      message: /give one identity source, not two/,
    },
    {
      why: 'a per-end id beside summary',
      args: { summary: true, fromSourceId: 'p1' },
      message: /one end of a from\/to pair each/,
    },
    {
      why: 'a per-end id beside part',
      args: { part: 'U15', toSourceId: 'p2' },
      message: /one end of a from\/to pair each/,
    },
    {
      why: 'a per-end id without a pair',
      args: { from: 'U15.1', fromSourceId: 'p1' },
      message: /from and to are one question/,
    },
    {
      why: 'a blank per-end id',
      args: { from: 'U15.1', to: 'U15.8', fromSourceId: '   ' },
      message: /a blank value names nothing/,
    },
    // 698: a blank board names no board. An empty one is not "board 0" and is
    // never forwarded; the uuid's meaning stays the CLI's verbatim match.
    { why: 'a blank board', args: { summary: true, board: '   ' }, message: /board names one board/ },
    { why: 'an empty board', args: { net: 'GND', board: '' }, message: /board names one board/ },
    // 698: the BOARD uuid is an identity, so the door does not trim it. A padded
    // value would otherwise be "repaired" into a uuid the CLI refuses — a
    // different identity than the caller gave.
    {
      why: 'a leading space on the board uuid',
      args: { summary: true, board: ' ' + VALID_BOARD },
      message: /matched verbatim.*not trimmed/s,
    },
    {
      why: 'a trailing space on the board uuid',
      args: { net: 'GND', board: VALID_BOARD + ' ' },
      message: /matched verbatim.*not trimmed/s,
    },
    {
      why: 'a tab around the board uuid',
      args: { part: 'U1', board: '	' + VALID_BOARD + '	' },
      message: /matched verbatim.*not trimmed/s,
    },
    {
      why: 'a board that is not a string',
      args: { summary: true, board: 42 },
      message: /board names one board/,
    },
  ]

  it('refuses a malformed question instead of forwarding it', async () => {
    installSpawn(child => child.finish(0))

    for (const { tool } of DOORS) {
      for (const { args, message } of refusals) {
        await expect(call(tool, args)).rejects.toThrow(message)
      }
    }
    // An input mistake must never become an exit-2 document the model could
    // read as "the CLI refused this name".
    expect(spawnCount()).toBe(0)
  })

  it('refuses a missing or non-existent project before the spawn', async () => {
    installSpawn(child => child.finish(0))

    for (const { tool } of DOORS) {
      await expect(call(tool, { file: '', summary: true })).rejects.toThrow(/file is required/)
      await expect(call(tool, { file: '   ', summary: true })).rejects.toThrow(/file is required/)
      await expect(
        call(tool, { file: join(tmpdir(), 'boardwise-no-such-project.epro2'), summary: true }),
      ).rejects.toThrow(/file not found/)
    }
    expect(spawnCount()).toBe(0)
  })
})

describe('the two netlist query doors: every exit code is an answer', () => {
  it('hands back exit 0 and the JSON document as text', async () => {
    installSpawn(child => {
      child.out('{"schema":"boardwise.netQuery/1","kind":"circuitSummary","ok":true}\n')
      child.finish(0)
    })

    const message = await call('boardwise_review_net', { summary: true })

    expect(message).toContain('boardwise_review_net: exit 0')
    expect(message).toContain('"kind":"circuitSummary"')
  })

  it('hands back exit 2 (a refused name) as a result, never as a thrown error', async () => {
    installSpawn(child => {
      child.out('{"schema":"boardwise.netQuery/1","kind":"netDescription","ok":false,')
      child.out('"refusal":{"kind":"unknown-net","message":"no net VCC"}}\n')
      child.err('boardwise draw explain: this model states no net VCC\n')
      child.finish(2)
    })

    const message = await call('boardwise_draw_explain', { net: 'VCC' })

    // A thrown error would turn the CLI's named refusal into a plugin verdict.
    expect(message).toContain('boardwise_draw_explain: exit 2')
    expect(message).toContain('"ok":false')
    expect(message).toContain('"kind":"unknown-net"')
    expect(message).toContain('--- stderr ---\nboardwise draw explain: this model states no net VCC')
  })

  it('hands back exit 3 (no part at all) with its own refusal document', async () => {
    installSpawn(child => {
      child.out('{"schema":"boardwise.netQuery/1","kind":"circuitSummary","ok":false,')
      child.out('"refusal":{"kind":"empty-model","message":"board.epro2"}}\n')
      child.finish(3)
    })

    const message = await call('boardwise_review_net', { summary: true })

    expect(message).toContain('boardwise_review_net: exit 3')
    expect(message).toContain('"kind":"empty-model"')
    // The negative is not softened into "a clean board" by the plugin.
    expect(message).not.toContain('clean board, 0 findings')
  })

  it('propagates a CLI that cannot be started instead of answering', async () => {
    installSpawn((child, command) => child.failToStart(new Error(`spawn ${command} ENOENT`)))

    await expect(call('boardwise_draw_explain', { summary: true })).rejects.toThrow(/ENOENT/)
  })
})
