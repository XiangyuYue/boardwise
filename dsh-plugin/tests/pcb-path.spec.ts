import { spawn } from 'node:child_process'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../src/index.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

/** One tool call, as the registry would make it. */
interface Tool {
  name: string
  description: string
  parameters: Record<string, { type: string; required?: true }>
  timeoutMs?: number
  execute: (args: Record<string, unknown>, exec: { signal: AbortSignal }) => Promise<string>
}

const exec = { signal: new AbortController().signal }
const saved = { BOARDWISE_EXE: process.env['BOARDWISE_EXE'] }

function tempDir(prefix = 'boardwise-pcb-path-'): string {
  // Repository policy forbids direct deletion; these tiny probe directories are
  // left for the user/OS to recycle rather than removed by the test process.
  return mkdtempSync(join(tmpdir(), prefix))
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

async function call(args: Record<string, unknown>): Promise<string> {
  const tool = registered().get('boardwise_pcb_path')
  if (tool === undefined) throw new Error('boardwise_pcb_path is not registered')
  return await tool.execute(args, exec)
}

/** The value of `--flag` in a spawned command. */
function flagValue(argv: readonly string[], flag: string): string | undefined {
  const index = argv.indexOf(flag)
  return index === -1 ? undefined : argv[index + 1]
}

/** How many times the CLI was spawned, for the "refused before spawn" pins. */
function spawnCount(): number {
  return (vi.mocked(spawn) as unknown as { mock: { calls: unknown[] } }).mock.calls.length
}

beforeEach(() => {
  const exe = join(tempDir('boardwise-bin-'), 'boardwise.exe')
  writeFileSync(exe, '')
  process.env['BOARDWISE_EXE'] = exe
  ;(vi.mocked(spawn) as unknown as { mock: { calls: unknown[] } }).mock.calls.length = 0
})

afterEach(() => {
  if (saved.BOARDWISE_EXE === undefined) delete process.env['BOARDWISE_EXE']
  else process.env['BOARDWISE_EXE'] = saved.BOARDWISE_EXE
})

describe('boardwise_pcb_path: the registered surface', () => {
  it('declares only the two ends and the three optional selectors, with a four-minute budget', () => {
    const tool = registered().get('boardwise_pcb_path') as Tool
    // 562: no file/board/live/json/out — the focused PCB is the board identity.
    expect(Object.keys(tool.parameters)).toEqual(['from', 'to', 'project', 'instance', 'port'])
    expect(tool.parameters['from']?.required).toBe(true)
    expect(tool.parameters['to']?.required).toBe(true)
    for (const field of ['project', 'instance', 'port']) {
      expect(tool.parameters[field]?.required).toBeUndefined()
    }
    expect(tool.parameters['from']?.type).toBe('string')
    expect(tool.parameters['to']?.type).toBe('string')
    expect(tool.parameters['port']?.type).toBe('number')
    // 699B: one run can serially spend two BridgeClient.open (10 s each) plus
    // sys.probe 30 s plus pcb.path_probe 150 s — about 200 s before the process,
    // the bridge and any autostart — so 180 s was not enough room.
    expect(tool.timeoutMs).toBe(240_000)
    expect(tool.timeoutMs).toBeGreaterThan(200_000)
  })

  it('promises multi-hop hops, no getEntireTrack proof, NOT_PROVEN ≠ 开路, Arc/Pad↔Via bounds', () => {
    const tool = registered().get('boardwise_pcb_path') as Tool
    expect(tool.description).toMatch(/multi-hop/)
    expect(tool.description).toMatch(/hop-by-hop/)
    expect(tool.description).toMatch(/never uses getEntireTrack as proof/)
    expect(tool.description).toMatch(/not 「开路」/)
    // The two named unsupported boundaries, so a negative is never quoted as 开路.
    expect(tool.description).toMatch(/Arc copper/)
    expect(tool.description).toMatch(/pad↔via contact/)
  })

  it('promises old-build refusal, no page switch / no board pick / no design write, and coexistence', () => {
    const tool = registered().get('boardwise_pcb_path') as Tool
    expect(tool.description).toMatch(/older daemon or connector/)
    expect(tool.description).toMatch(/pcb\.path_probe/)
    expect(tool.description).toMatch(/never switches pages/)
    expect(tool.description).toMatch(/never picks a board on its own/)
    expect(tool.description).toMatch(/never writes a design/)
    // Coexistence, not replacement: 561's direct-only tool is a separate door.
    expect(tool.description).toMatch(/boardwise_pcb_connection/)
    expect(tool.description).toMatch(/does not replace it/)
  })
})

describe('boardwise_pcb_path: argv', () => {
  it('passes the fixed head and nothing else for a bare call', async () => {
    const mock = installSpawn(child => child.finish(0))

    await call({ from: 'U9.2', to: 'CN3.1' })

    expect(spawnedCommand(mock).slice(1)).toEqual([
      'pcb', 'path', '--from', 'U9.2', '--to', 'CN3.1',
    ])
    // No second way to name a board and no structured transport: this plugin
    // never asks for `--json` (the CLI's answer is stdout).
    for (const flag of ['--file', '--board', '--live', '--json', '--out', '--project', '--instance', '--port']) {
      expect(spawnedCommand(mock)).not.toContain(flag)
    }
  })

  it('appends project, instance and port in order when they are given', async () => {
    const mock = installSpawn(child => child.finish(0))

    await call({ from: 'U9.2', to: 'CN3.1', project: 'test', instance: 'win-1', port: 61190 })

    const argv = spawnedCommand(mock).slice(1)
    expect(argv).toEqual([
      'pcb', 'path', '--from', 'U9.2', '--to', 'CN3.1',
      '--project', 'test', '--instance', 'win-1', '--port', '61190',
    ])
    expect(flagValue(argv, '--project')).toBe('test')
    expect(flagValue(argv, '--port')).toBe('61190')
  })

  it('appends only the selectors actually given, never the missing ones', async () => {
    const mock = installSpawn(child => child.finish(0))

    await call({ from: 'U9.2', to: 'CN3.1', instance: 'win-1' })

    expect(spawnedCommand(mock).slice(1)).toEqual([
      'pcb', 'path', '--from', 'U9.2', '--to', 'CN3.1', '--instance', 'win-1',
    ])
    // An empty string is not a given selector.
    await call({ from: 'U9.2', to: 'CN3.1', project: '  ', instance: '' , port: undefined })
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'pcb', 'path', '--from', 'U9.2', '--to', 'CN3.1',
    ])
  })

  it('trims the ends without inventing a REF.PAD syntax check', async () => {
    const mock = installSpawn(child => child.finish(0))

    // `not-a-ref` is forwarded as given: the syntax is the CLI's judgement.
    await call({ from: '  U9.2  ', to: ' not-a-ref ' })

    expect(spawnedCommand(mock).slice(1)).toEqual([
      'pcb', 'path', '--from', 'U9.2', '--to', 'not-a-ref',
    ])
  })
})

describe('boardwise_pcb_path: refusals before the spawn', () => {
  it('refuses a blank or missing from or to', async () => {
    installSpawn(child => child.finish(0))

    await expect(call({ from: '', to: 'CN3.1' })).rejects.toThrow(/from is required/)
    await expect(call({ from: '   ', to: 'CN3.1' })).rejects.toThrow(/from is required/)
    await expect(call({ from: 'U9.2', to: '' })).rejects.toThrow(/to is required/)
    await expect(call({ from: 'U9.2', to: '  ' })).rejects.toThrow(/to is required/)
    // A missing end is the same refusal as an empty one: argparse's exit 2 must
    // never be mistaken for a NOT_PROVEN answer.
    await expect(call({ to: 'CN3.1' })).rejects.toThrow(/from is required/)
    await expect(call({ from: 'U9.2' })).rejects.toThrow(/to is required/)
    expect(spawnCount()).toBe(0)
  })

  it('refuses a port that is not a finite positive integer', async () => {
    installSpawn(child => child.finish(0))

    for (const port of [0, -1, 61190.5, Number.NaN, Number.POSITIVE_INFINITY, '61190', true]) {
      await expect(call({ from: 'U9.2', to: 'CN3.1', port })).rejects.toThrow(/port must be a finite positive integer/)
    }
    expect(spawnCount()).toBe(0)
  })

  it('refuses a from/to/project/instance that starts with "-", never spawning', async () => {
    installSpawn(child => child.finish(0))

    // 699B: argparse reads a leading `-` as an option and exits 2 — the code this
    // tool reports as NOT_PROVEN — so an input mistake is refused unspawned
    // rather than forwarded as if it were a measurement.
    for (const value of ['-', '-1', '--from', ' -1 ']) {
      await expect(call({ from: value, to: 'CN3.1' })).rejects.toThrow(/from must not begin with "-"/)
      await expect(call({ from: 'U9.2', to: value })).rejects.toThrow(/to must not begin with "-"/)
      await expect(call({ from: 'U9.2', to: 'CN3.1', project: value }))
        .rejects.toThrow(/project must not begin with "-"/)
      await expect(call({ from: 'U9.2', to: 'CN3.1', instance: value }))
        .rejects.toThrow(/instance must not begin with "-"/)
    }
    expect(spawnCount()).toBe(0)
  })
})

describe('boardwise_pcb_path: every exit code is an answer', () => {
  it('hands back exit 0 CONNECTED with its hop-by-hop JSON as text', async () => {
    const mock = installSpawn(child => {
      child.out(
        '{"schema":"boardwise.pcbLivePath/1","verdict":"CONNECTED",' +
          '"hops":[{"from":"U9.2","to":"V1.1","method":"getAdjacentPrimitives"}]}\n',
      )
      child.finish(0)
    })

    const message = await call({ from: 'U9.2', to: 'CN3.1' })

    expect(spawnedCommand(mock).slice(1)).toEqual(['pcb', 'path', '--from', 'U9.2', '--to', 'CN3.1'])
    expect(message).toContain('boardwise_pcb_path: exit 0')
    expect(message).toContain('"verdict":"CONNECTED"')
    expect(message).toContain('"method":"getAdjacentPrimitives"')
  })

  it('hands back exit 2 NOT_PROVEN as a result, never as a thrown error', async () => {
    installSpawn(child => {
      child.out('{"schema":"boardwise.pcbLivePath/1","verdict":"NOT_PROVEN","path":[]}\n')
      child.finish(2)
    })

    const message = await call({ from: 'U9.2', to: 'CN3.1' })

    // A thrown error would be the plugin inventing a state of its own.
    expect(message).toContain('boardwise_pcb_path: exit 2')
    expect(message).toContain('"verdict":"NOT_PROVEN"')
  })

  it('hands back exit 3 INDETERMINATE, and a stderr refusal with empty stdout, as results', async () => {
    installSpawn(child => {
      child.out('{"schema":"boardwise.pcbLivePath/1","verdict":"INDETERMINATE","unknown":["arc"]}\n')
      child.finish(3)
    })
    const indeterminate = await call({ from: 'U9.2', to: 'CN3.1' })
    expect(indeterminate).toContain('boardwise_pcb_path: exit 3')
    expect(indeterminate).toContain('"verdict":"INDETERMINATE"')

    // An older daemon/connector without `pcb.path_probe`: one line on stderr,
    // empty stdout, exit 3. A refusal to answer — still not a TS exception.
    installSpawn(child => {
      child.err("boardwise: unknown action 'pcb.path_probe'\n")
      child.finish(3)
    })
    const refused = await call({ from: 'U9.2', to: 'CN3.1' })
    expect(refused).toContain('boardwise_pcb_path: exit 3')
    expect(refused).toContain('--- stdout ---\n(empty)')
    expect(refused).toContain("--- stderr ---\nboardwise: unknown action 'pcb.path_probe'")
    // No state word may be manufactured by the plugin on a refusal.
    expect(refused).not.toContain('NOT_PROVEN')
    expect(refused).not.toContain('CONNECTED')
    expect(refused).not.toContain('INDETERMINATE')
  })

  it('propagates a CLI that cannot be started instead of answering', async () => {
    installSpawn((child, command) => child.failToStart(new Error(`spawn ${command} ENOENT`)))

    await expect(call({ from: 'U9.2', to: 'CN3.1' })).rejects.toThrow(/ENOENT/)
  })
})
