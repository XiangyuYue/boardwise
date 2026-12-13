/**
 * 7xx: the official LCEDA CLI tools as argv and a `--json` file only.
 *
 * The whole point of these tools is that they add **no judgement**: the
 * adapter's own envelope (runtimeVerified, coverage.complete, the native DRC
 * payload, the netlist text, the render artifact, the exit contract 0/3 read,
 * 2 refused) is forwarded unchanged, and a run whose file is missing, broken or
 * written by an unexpected exit is an error rather than a stdout-derived
 * answer. Every case below pins one of those mechanical promises; none of them
 * pins a board verdict.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { existsSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { apply } from '../src/index.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

interface Tool {
  name: string
  description: string
  parameters: Record<string, { type: string; required?: true; enum?: readonly string[] }>
  output: { schema: { type: string } }
  timeoutMs: number
  execute: (args: Record<string, unknown>, exec: { signal: AbortSignal }) => Promise<unknown>
}

const exec = { signal: new AbortController().signal }
const savedExe = process.env['BOARDWISE_EXE']

function tempDir(): string {
  return mkdtempSync(join(tmpdir(), 'boardwise-lceda-'))
}

/** One input file that exists, so only the tool's own checks are exercised. */
function cliPath(): string {
  const path = join(tempDir(), 'lceda-pro.exe')
  writeFileSync(path, '')
  return path
}

/** The registered tools, in registration order. */
function registered(): Map<string, Tool> {
  const tools = new Map<string, Tool>()
  apply({
    tools: {
      register: (definition: unknown) => {
        const tool = definition as Tool
        tools.set(tool.name, tool)
        return () => {}
      },
    },
  } as never)
  return tools
}

function tool(name: string): Tool {
  const found = registered().get(name)
  if (found === undefined) throw new Error(`${name} is not registered`)
  return found
}

function flag(argv: readonly string[], name: string): string {
  const index = argv.indexOf(name)
  if (index < 0 || argv[index + 1] === undefined) throw new Error(`missing ${name}`)
  return argv[index + 1] as string
}

function writeJson(path: string, value: unknown): void {
  writeFileSync(path, JSON.stringify(value), 'utf8')
}

/** The status envelope as the adapter writes it (fields TS must not touch). */
function statusPayload(runtimeVerified = true): Record<string, unknown> {
  return {
    schema: 'boardwise.lceda-cli-status/1',
    source: 'lceda-cli',
    installation: { schema: 'boardwise.lceda-cli-discovery/1', ok: true, cliPath: 'D:/lceda-pro/lceda-pro.exe' },
    runtimeVerified,
    probes: {
      doctor: { schema: 'boardwise.lceda-cli-probe/1', ok: true },
      'session-list': { schema: 'boardwise.lceda-cli-probe/1', ok: true },
    },
    error: runtimeVerified ? null : { code: 'CLI_NOT_READY', message: 'official CLI runtime is not verified' },
  }
}

function preflightPayload(complete = true): Record<string, unknown> {
  return {
    schema: 'boardwise.lceda-cli-preflight/1',
    source: 'lceda-cli',
    hostVersion: '4.1.123',
    cliVersion: '4.1.123.e61f456f',
    projectUuid: 'project-uuid',
    pageUuid: 'page-uuid',
    pageType: 'schematic',
    unreadable: null,
    error: complete ? null : { code: 'PREFLIGHT_INCOMPLETE', message: 'identity preflight did not complete' },
    coverage: { complete },
    invocation: { attempted: true },
    transport: { returncode: 0 },
    installation: { ok: true },
  }
}

function drcPayload(complete = true): Record<string, unknown> {
  const violations = Array.from({ length: 26 }, (_unused, index) => ({
    id: `warn-${index}`,
    severity: 'warn',
    message: `native warning ${index}`,
  }))
  return {
    schema: 'boardwise.lceda-cli-drc/1',
    source: 'lceda-cli',
    installation: { ok: true },
    preflight: { schema: 'boardwise.lceda-cli-preflight/1', coverage: { complete: true } },
    evidence: {
      schema: 'boardwise.lceda-cli-evidence/1',
      state: 'failed',
      totalCount: 26,
      violationsReturned: 26,
      violations,
      coverage: { complete },
    },
    error: complete ? null : { code: 'DRC_INCOMPLETE', message: 'native DRC evidence is incomplete' },
  }
}

/**
 * The netlist envelope as the adapter writes it: the host's Protel2 text sits in
 * `evidence.payload.text`, and the text is the evidence — never a net count,
 * a DRC state or a clean board.
 */
function netlistPayload(complete = true): Record<string, unknown> {
  const text = '*PADS-PCB*\n*PART*R1\n*NET*GND\nR1.2\n'
  return {
    schema: 'boardwise.lceda-cli-netlist/1',
    source: 'lceda-cli',
    installation: { ok: true },
    preflight: { schema: 'boardwise.lceda-cli-preflight/1', coverage: { complete: true } },
    evidence: {
      schema: 'boardwise.lceda-cli-evidence/1',
      operation: 'schematic-netlist',
      hostVersion: '4.1.123',
      cliVersion: '4.1.123.e61f456f',
      payload: { format: 'Protel2', text },
      payloadSha256: 'sha256:not-this-module\'s-business',
      coverage: { available: true, complete, textBytes: Buffer.byteLength(text) },
      unreadable: [],
      error: complete ? null : { code: 'NETLIST_INCOMPLETE', message: 'netlist evidence is incomplete' },
    },
    error: complete ? null : { code: 'NETLIST_INCOMPLETE', message: 'netlist evidence is incomplete' },
  }
}

/**
 * The render envelope as the adapter writes it: the PNG bytes live in the local
 * artifact named by `--out`, its transport carries a redaction note instead of
 * the inline base64, and `artifact` is the adapter's own record — not this
 * module's. `artifact.path` is deliberately not derived from the test's `out`,
 * so a result that rewrites or normalises it is red.
 */
function renderPayload(complete = true): Record<string, unknown> {
  const bytes = 281_796
  const sha256 = '82c1639b93f2a7dd7f7be93a4c4e397f2d1fa164784a1cafb205244860c1e750'
  return {
    schema: 'boardwise.lceda-cli-render/1',
    source: 'lceda-cli',
    installation: { ok: true },
    preflight: { schema: 'boardwise.lceda-cli-preflight/1', coverage: { complete: true } },
    evidence: {
      schema: 'boardwise.lceda-cli-evidence/1',
      operation: 'schematic-render-png',
      capability: 'SCH_ManufactureData.getPngFile',
      payload: { name: 'SCH_Schematic1_1-P1_2026-12-07.png', mediaType: 'image/png', bytes, sha256 },
      coverage: { available: true, bytes, sha256, complete },
      unreadable: [],
      error: complete
        ? null
        : { code: 'RENDER_INCOMPLETE', message: 'native schematic render evidence is incomplete' },
      transport: {
        stdout: '<redacted: inline native PNG base64 moved to the local artifact>',
        stdoutRedacted: 'inline native PNG base64 removed from transport',
      },
    },
    artifact: complete
      ? { path: 'C:/recorded/schematic.png', mediaType: 'image/png', bytes, sha256, written: true }
      : null,
    error: complete
      ? null
      : { code: 'RENDER_INCOMPLETE', message: 'native schematic render evidence is incomplete' },
  }
}

/** Run one tool against a child that writes `value` to `--json` and exits `code`. */
async function run(
  name: string,
  args: Record<string, unknown>,
  value: unknown,
  code = 0,
): Promise<unknown> {
  installSpawn((child, _command, argv) => {
    writeJson(flag(argv, '--json'), value)
    child.finish(code)
  })
  return await tool(name).execute(args, exec)
}

const identity = {
  cli: '',
  session: 'session-1',
  project: 'project-uuid',
  page: 'page-uuid',
}

/** The full identity with the named `cli`, which every command needs explicitly. */
function withCli(): Record<string, string> {
  return { ...identity, cli: cliPath() }
}

beforeEach(() => {
  process.env['BOARDWISE_EXE'] = cliPath()
})

afterEach(() => {
  if (savedExe === undefined) delete process.env['BOARDWISE_EXE']
  else process.env['BOARDWISE_EXE'] = savedExe
})

describe('boardwise_lceda_status: one explicit installation, no session', () => {
  it('registers only cli, required, and a read-only description', () => {
    const found = tool('boardwise_lceda_status')
    expect(Object.keys(found.parameters)).toEqual(['cli'])
    expect(found.parameters['cli']?.required).toBe(true)
    expect(found.parameters['cli']?.type).toBe('string')
    expect(found.parameters['session']).toBeUndefined()
    expect(found.description).toMatch(/read-only/)
    expect(found.description).toMatch(/never (selects|chooses)/)
    expect(found.description).toMatch(/runtimeVerified/)
    // A status probe cannot take longer than the adapter's two 10s probes, but
    // the outer budget must still be the larger one.
    expect(found.timeoutMs).toBeGreaterThan(20_000)
  })

  it('spawns exactly lceda status --cli … --json <file> and returns the whole envelope', async () => {
    const cli = cliPath()
    const value = statusPayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('{"stdout":"is not the answer"}')
      child.finish(0)
    })
    expect(await tool('boardwise_lceda_status').execute({ cli }, exec)).toEqual(value)

    const argv = spawnedCommand(spawn)
    expect(argv.slice(1)).toEqual(['lceda', 'status', '--cli', cli, '--json', jsonPath])
    expect(argv).not.toContain('--session')
    expect(argv).not.toContain('--page')
  })

  it('keeps exit 3 (not runtime verified) as an answer, not a failure', async () => {
    const value = statusPayload(false)
    const result = await run('boardwise_lceda_status', { cli: cliPath() }, value, 3)
    expect(result).toEqual(value)
    expect((result as Record<string, unknown>)['runtimeVerified']).toBe(false)
    expect(Object.keys(result as object)).toEqual(Object.keys(value))
  })

  it('refuses a blank cli before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_status').execute({ cli: '  ' }, exec)).rejects.toThrow(/cli is required/)
    expect(spawn).not.toHaveBeenCalled()
  })
})

describe('boardwise_lceda_preflight: all five identity values are explicit', () => {
  it('requires cli/session/project/page/pageType and never guesses a session', () => {
    const found = tool('boardwise_lceda_preflight')
    expect(Object.keys(found.parameters)).toEqual(['cli', 'session', 'project', 'page', 'pageType'])
    for (const name of ['cli', 'session', 'project', 'page', 'pageType']) {
      expect(found.parameters[name]?.required).toBe(true)
    }
    expect(found.parameters['pageType']?.enum).toEqual(['schematic', 'pcb'])
    expect(found.description).toMatch(/never (chooses|selects)/)
    expect(found.description).toMatch(/coverage\.complete/)
    expect(found.timeoutMs).toBeGreaterThan(60_000)
  })

  it('spawns the exact identity argv and forwards the payload unchanged', async () => {
    const cli = cliPath()
    const value = preflightPayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.finish(0)
    })
    expect(await tool('boardwise_lceda_preflight').execute(
      { ...identity, cli, pageType: 'schematic' },
      exec,
    )).toEqual(value)
    expect(spawnedCommand(spawn).slice(1)).toEqual([
      'lceda', 'preflight',
      '--cli', cli,
      '--session', 'session-1',
      '--project', 'project-uuid',
      '--page', 'page-uuid',
      '--page-type', 'schematic',
      '--json', jsonPath,
    ])
  })

  it('treats exit 3 with coverage.complete=false as an answer, adding no verdict', async () => {
    const value = preflightPayload(false)
    const result = await run('boardwise_lceda_preflight',
      { ...identity, cli: cliPath(), pageType: 'pcb' }, value, 3)
    expect(result).toEqual(value)
    expect((result as { coverage: { complete: boolean } }).coverage.complete).toBe(false)
  })

  it.each(['cli', 'session', 'project', 'page'] as const)('refuses a missing %s without spawning', async name => {
    const spawn = installSpawn(child => child.finish(0))
    const args: Record<string, unknown> = { ...withCli(), pageType: 'schematic' }
    delete args[name]
    await expect(tool('boardwise_lceda_preflight').execute(args, exec)).rejects.toThrow(/required/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('refuses an unknown pageType before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_preflight').execute(
      { ...withCli(), pageType: 'board' }, exec,
    )).rejects.toThrow(/pageType/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('forwards a padded project verbatim rather than trimming it into an identity', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_preflight').execute(
      { ...withCli(), project: ' project-uuid ', pageType: 'schematic' }, exec,
    )).rejects.toThrow(/whitespace/)
    expect(spawn).not.toHaveBeenCalled()
  })
})

describe('boardwise_lceda_drc: fixed native reads after the same identity', () => {
  it('declares the identity plus pageType, mode and includeGroups', () => {
    const found = tool('boardwise_lceda_drc')
    expect(Object.keys(found.parameters)).toEqual([
      'cli', 'session', 'project', 'page', 'pageType', 'mode', 'includeGroups',
    ])
    for (const name of ['cli', 'session', 'project', 'page', 'pageType']) {
      expect(found.parameters[name]?.required).toBe(true)
    }
    expect(found.parameters['pageType']?.enum).toEqual(['schematic', 'pcb'])
    expect(found.parameters['mode']?.required).toBeUndefined()
    expect(found.parameters['mode']?.enum).toEqual(['cached', 'get-fresh'])
    expect(found.parameters['includeGroups']?.type).toBe('boolean')
    expect(found.description).toMatch(/not a board (verdict|pass)/)
    expect(found.description).toMatch(/read-only/)
    // Two sequential native reads (preflight, then DRC) at 60s each.
    expect(found.timeoutMs).toBeGreaterThan(120_000)
  })

  it('spawns drc schematic with no mode and no groups', async () => {
    const cli = cliPath()
    const value = drcPayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.finish(0)
    })
    expect(await tool('boardwise_lceda_drc').execute(
      { ...identity, cli, pageType: 'schematic' }, exec,
    )).toEqual(value)
    const argv = spawnedCommand(spawn)
    expect(argv.slice(1)).toEqual([
      'lceda', 'drc', 'schematic',
      '--cli', cli,
      '--session', 'session-1',
      '--project', 'project-uuid',
      '--page', 'page-uuid',
      '--json', jsonPath,
    ])
    expect(argv).not.toContain('--mode')
    expect(argv).not.toContain('--include-groups')
  })

  it('defaults pcb mode to the cached read and does not add groups', async () => {
    const cli = cliPath()
    const spawn = installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), drcPayload())
      child.finish(0)
    })
    await tool('boardwise_lceda_drc').execute({ ...identity, cli, pageType: 'pcb' }, exec)
    const argv = spawnedCommand(spawn)
    expect(argv.slice(3, 6)).toEqual(['pcb', '--mode', 'cached'])
    expect(argv).not.toContain('--include-groups')
  })

  it('passes get-fresh with include-groups when both are asked', async () => {
    const cli = cliPath()
    const spawn = installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), drcPayload())
      child.finish(0)
    })
    await tool('boardwise_lceda_drc').execute(
      { ...identity, cli, pageType: 'pcb', mode: 'get-fresh', includeGroups: true }, exec,
    )
    const argv = spawnedCommand(spawn)
    expect(argv.slice(3, 6)).toEqual(['pcb', '--mode', 'get-fresh'])
    expect(argv).toContain('--include-groups')
  })

  it('refuses includeGroups for a cached pcb read before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_drc').execute(
      { ...identity, cli: cliPath(), pageType: 'pcb', mode: 'cached', includeGroups: true }, exec,
    )).rejects.toThrow(/get-fresh/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('refuses includeGroups and mode for a schematic read before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_drc').execute(
      { ...identity, cli: cliPath(), pageType: 'schematic', includeGroups: true }, exec,
    )).rejects.toThrow(/get-fresh|pcb/)
    expect(spawn).not.toHaveBeenCalled()
    await expect(tool('boardwise_lceda_drc').execute(
      { ...identity, cli: cliPath(), pageType: 'schematic', mode: 'cached' }, exec,
    )).rejects.toThrow(/mode/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('rejects an unknown mode before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_drc').execute(
      { ...identity, cli: cliPath(), pageType: 'pcb', mode: 'fresh' }, exec,
    )).rejects.toThrow(/mode/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it.each([0, 3])('returns the complete native payload untouched on exit %s', async code => {
    const value = drcPayload(code === 0)
    const result = await run('boardwise_lceda_drc',
      { ...identity, cli: cliPath(), pageType: 'schematic' }, value, code)
    expect(result).toEqual(value)
    expect(Object.keys(result as object)).toEqual(Object.keys(value))
    // Exit 0 means "the native evidence was read completely", never a clean board.
    expect((result as { evidence: { state: string } }).evidence.state).toBe('failed')
  })
})

describe('boardwise_lceda_netlist: one fixed Protel2 read, no pageType', () => {
  it('declares only the four identity values, all required, and a budget above two inner reads', () => {
    const found = tool('boardwise_lceda_netlist')
    expect(Object.keys(found.parameters)).toEqual(['cli', 'session', 'project', 'page'])
    for (const name of ['cli', 'session', 'project', 'page']) {
      expect(found.parameters[name]?.required).toBe(true)
    }
    expect(found.parameters['pageType']).toBeUndefined()
    expect(found.parameters['format']).toBeUndefined()
    expect(found.description).toMatch(/Protel2/)
    expect(found.description).toMatch(/read-only/)
    expect(found.description).toMatch(/never (chooses|selects)/)
    expect(found.description).toMatch(/not a board (verdict|pass)/)
    // Identity preflight (60s) and the netlist read (60s) run sequentially.
    expect(found.timeoutMs).toBe(300_000)
  })

  it('spawns lceda netlist schematic with the identity only, no format or page type', async () => {
    const cli = cliPath()
    const value = netlistPayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('*PADS-PCB*: stdout is not the answer')
      child.finish(0)
    })
    expect(await tool('boardwise_lceda_netlist').execute({ ...identity, cli }, exec)).toEqual(value)

    const argv = spawnedCommand(spawn)
    expect(argv.slice(1)).toEqual([
      'lceda', 'netlist', 'schematic',
      '--cli', cli,
      '--session', 'session-1',
      '--project', 'project-uuid',
      '--page', 'page-uuid',
      '--json', jsonPath,
    ])
    // The adapter fixes the format and the page type; neither is a caller knob.
    expect(argv).not.toContain('--format')
    expect(argv).not.toContain('--page-type')
  })

  it('keeps exit 3 with incomplete evidence as an answer, adding no verdict', async () => {
    const value = netlistPayload(false)
    const result = await run('boardwise_lceda_netlist', { ...identity, cli: cliPath() }, value, 3)
    expect(result).toEqual(value)
    expect((result as { evidence: { coverage: { complete: boolean } } }).evidence.coverage.complete)
      .toBe(false)
    expect(Object.keys(result as object)).toEqual(Object.keys(value))
  })

  it.each(['cli', 'session', 'project', 'page'] as const)(
    'refuses a missing, blank or option-like %s before spawning',
    async name => {
      const spawn = installSpawn(child => child.finish(0))
      for (const [bad, expected] of [
        [undefined, /required/],
        ['   ', /required/],
        [`-${name}`, /must not begin with "-"/],
      ] as const) {
        const args: Record<string, unknown> = { ...withCli() }
        if (bad === undefined) delete args[name]
        else args[name] = bad
        await expect(tool('boardwise_lceda_netlist').execute(args, exec)).rejects.toThrow(expected)
      }
      expect(spawn).not.toHaveBeenCalled()
    },
  )

  it('forwards a padded page verbatim rather than trimming it into an identity', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_netlist').execute(
      { ...withCli(), page: ' page-uuid ' }, exec,
    )).rejects.toThrow(/whitespace/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('rejects exit 2 even when a complete netlist file exists', async () => {
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), netlistPayload())
      child.err('boardwise lceda: identity preflight did not complete')
      child.finish(2)
    })
    await expect(tool('boardwise_lceda_netlist').execute({ ...identity, cli: cliPath() }, exec))
      .rejects.toThrow(/exit 2/)
  })

  it('rejects a missing, malformed or non-object JSON file instead of reading stdout', async () => {
    const valid = netlistPayload()
    for (const mode of ['missing', 'malformed', 'array'] as const) {
      installSpawn((child, _command, argv) => {
        const path = flag(argv, '--json')
        if (mode === 'malformed') writeFileSync(path, '{broken', 'utf8')
        if (mode === 'array') writeJson(path, [valid])
        child.out(JSON.stringify(valid))
        child.finish(0)
      })
      await expect(tool('boardwise_lceda_netlist').execute({ ...withCli() }, exec))
        .rejects.toThrow(/JSON|write the JSON file|non-object|object/)
    }
  })

  it("rejects a file carrying another tool's schema", async () => {
    await expect(run('boardwise_lceda_netlist', { ...identity, cli: cliPath() }, drcPayload()))
      .rejects.toThrow(/schema/)
  })
})

describe('boardwise_lceda_render: one fixed native PNG, written only to a caller-named new file', () => {
  it('declares the four identity values plus out, all required, and no format/resolution/pageType knob', () => {
    const found = tool('boardwise_lceda_render')
    expect(Object.keys(found.parameters)).toEqual(['cli', 'session', 'project', 'page', 'out'])
    for (const name of ['cli', 'session', 'project', 'page', 'out']) {
      expect(found.parameters[name]?.required).toBe(true)
    }
    // The command family, the format and the resolution are fixed by the
    // adapter; only the local target path is the caller's to name.
    expect(found.parameters['pageType']).toBeUndefined()
    expect(found.parameters['format']).toBeUndefined()
    expect(found.parameters['resolution']).toBeUndefined()
    expect(found.description).toMatch(/read-only/)
    expect(found.description).toMatch(/never creates a directory/)
    expect(found.description).toMatch(/not a board (verdict|pass)/)
    // Identity preflight (60s) and the native render read (60s) run sequentially.
    expect(found.timeoutMs).toBe(300_000)
  })

  it('spawns lceda render schematic with --out before --json and forwards the envelope untouched', async () => {
    const cli = cliPath()
    // A space is part of the path, not padding: it must survive verbatim.
    const out = join(tempDir(), 'schematic page.png')
    const value = renderPayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('{"artifact":"stdout is not the answer"}')
      child.finish(0)
    })
    expect(await tool('boardwise_lceda_render').execute({ ...identity, cli, out }, exec)).toEqual(value)

    const argv = spawnedCommand(spawn)
    expect(argv.slice(1)).toEqual([
      'lceda', 'render', 'schematic',
      '--cli', cli,
      '--session', 'session-1',
      '--project', 'project-uuid',
      '--page', 'page-uuid',
      '--out', out,
      '--json', jsonPath,
    ])
    // The adapter records the artifact it wrote; this module must not replace
    // that record with the path it merely forwarded.
    expect((value['artifact'] as { path: string }).path).not.toBe(out)
    expect(argv).not.toContain('--page-type')
    expect(argv).not.toContain('--format')
    expect(argv).not.toContain('--resolution')
  })

  it('does not create the out file or its parent — that decision is the adapter\'s', async () => {
    const out = join(tempDir(), 'missing-parent', 'render.png')
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), renderPayload())
      child.finish(0)
    })
    await tool('boardwise_lceda_render').execute({ ...identity, cli: cliPath(), out }, exec)
    expect(existsSync(out)).toBe(false)
    expect(existsSync(dirname(out))).toBe(false)
  })

  it('keeps exit 3 with no artifact as an answer, adding no verdict', async () => {
    const value = renderPayload(false)
    const result = await run(
      'boardwise_lceda_render',
      { ...identity, cli: cliPath(), out: join(tempDir(), 'incomplete.png') },
      value,
      3,
    )
    expect(result).toEqual(value)
    expect((result as { artifact: unknown }).artifact).toBeNull()
    expect((result as { error: { code: string } }).error.code).toBe('RENDER_INCOMPLETE')
    expect(Object.keys(result as object)).toEqual(Object.keys(value))
  })

  it.each(['cli', 'session', 'project', 'page', 'out'] as const)(
    'refuses a missing, blank or option-like %s before spawning',
    async name => {
      const spawn = installSpawn(child => child.finish(0))
      for (const [bad, expected] of [
        [undefined, /required/],
        ['   ', /required/],
        [`-${name}`, /must not begin with "-"/],
      ] as const) {
        const args: Record<string, unknown> = { ...withCli(), out: join(tempDir(), 'render.png') }
        if (bad === undefined) delete args[name]
        else args[name] = bad
        await expect(tool('boardwise_lceda_render').execute(args, exec)).rejects.toThrow(expected)
      }
      expect(spawn).not.toHaveBeenCalled()
    },
  )

  it('forwards a padded out verbatim rather than trimming it into a different path', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_lceda_render').execute(
      { ...withCli(), out: ' C:/out/render.png ' }, exec,
    )).rejects.toThrow(/whitespace/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('rejects exit 2 even when a complete render file exists', async () => {
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), renderPayload())
      child.err('boardwise lceda: render output already exists: C:/out/render.png')
      child.finish(2)
    })
    await expect(tool('boardwise_lceda_render').execute(
      { ...identity, cli: cliPath(), out: join(tempDir(), 'render.png') }, exec,
    )).rejects.toThrow(/exit 2/)
  })

  it('rejects a missing, malformed or non-object JSON file instead of reading stdout', async () => {
    const valid = renderPayload()
    for (const mode of ['missing', 'malformed', 'array'] as const) {
      installSpawn((child, _command, argv) => {
        const path = flag(argv, '--json')
        if (mode === 'malformed') writeFileSync(path, '{broken', 'utf8')
        if (mode === 'array') writeJson(path, [valid])
        child.out(JSON.stringify(valid))
        child.finish(0)
      })
      await expect(tool('boardwise_lceda_render').execute(
        { ...withCli(), out: join(tempDir(), 'render.png') }, exec,
      )).rejects.toThrow(/JSON|write the JSON file|non-object|object/)
    }
  })

  it("rejects a file carrying another tool's schema", async () => {
    await expect(run(
      'boardwise_lceda_render',
      { ...identity, cli: cliPath(), out: join(tempDir(), 'render.png') },
      netlistPayload(),
    )).rejects.toThrow(/schema/)
  })
})

/**
 * The `review-official-evidence` envelope as the CLI writes it: the native reading
 * is the CLI's, and `complete`/`verifiedAgainstReport` are its fields — this
 * module must forward them, never recompute them.
 */
function officialEvidencePayload(complete = true, verified = true): Record<string, unknown> {
  return {
    schema: 'boardwise.review-official-evidence/1',
    source: 'lceda-cli',
    out: 'C:/review/out',
    reportFile: 'report.json',
    kind: 'pcb',
    mode: 'get-fresh',
    includeGroups: true,
    pageUuid: 'page-uuid',
    preflight: { schema: 'boardwise.lceda-cli-preflight/1', coverage: { complete: true } },
    evidence: {
      schema: 'boardwise.lceda-cli-evidence/1',
      coverage: { state: 'failed', complete },
    },
    captureFile: {
      file: 'C:/review/out/lceda-cli-evidence-pcb-get-fresh-page-uuid-abc.json',
      bytes: 123,
      sha256: 'abc',
    },
    captureReused: false,
    identity: {
      officialProjectUuid: 'project-uuid',
      officialPageUuid: 'page-uuid',
      reportProjectUuid: 'project-uuid',
      verifiedAgainstReport: verified,
    },
    complete,
    verifiedAgainstReport: verified,
    notAttempted: ['netlist', 'render'],
    exitCode: complete && verified ? 0 : 1,
    error: complete && verified
      ? null
      : { code: 'OFFICIAL_CLI_INCOMPLETE', message: 'native reading is incomplete or unverified' },
  }
}

describe('boardwise_review_official_evidence: one native reading merged into an existing report', () => {
  it('declares out plus the explicit identity and kind, with project/mode/groups optional', () => {
    const found = tool('boardwise_review_official_evidence')
    expect(Object.keys(found.parameters)).toEqual([
      'out', 'cli', 'session', 'page', 'kind', 'project', 'mode', 'includeGroups', 'channel',
    ])
    for (const name of ['out', 'cli', 'session', 'page', 'kind']) {
      expect(found.parameters[name]?.required).toBe(true)
    }
    expect(found.parameters['project']?.required).toBeUndefined()
    expect(found.parameters['kind']?.enum).toEqual(['pcb', 'schematic'])
    expect(found.parameters['mode']?.enum).toEqual(['cached', 'get-fresh'])
    expect(found.parameters['includeGroups']?.type).toBe('boolean')
    expect(found.parameters['channel']?.enum).toEqual(['drc', 'netlist', 'render'])
    // The 0/1/3 answer contract is the CLI's and is stated in the description.
    expect(found.description).toMatch(/exit 1/i)
    expect(found.description).toMatch(/officialCli/)
    expect(found.description).toMatch(/not a board pass/)
    expect(found.timeoutMs).toBe(300_000)
  })

  it('spawns the exact argv with project, mode and groups when all are asked', async () => {
    const cli = cliPath()
    const out = join(tempDir(), 'review-out')
    const value = officialEvidencePayload()
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('{"stdout":"is not the answer"}')
      child.finish(0)
    })
    expect(await tool('boardwise_review_official_evidence').execute({
      out,
      cli,
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
      project: 'project-uuid',
      mode: 'get-fresh',
      includeGroups: true,
    }, exec)).toEqual(value)

    expect(spawnedCommand(spawn).slice(1)).toEqual([
      'review-official-evidence',
      '--out', out,
      '--cli', cli,
      '--session', 'session-1',
      '--page', 'page-uuid',
      '--kind', 'pcb',
      '--project', 'project-uuid',
      '--mode', 'get-fresh',
      '--include-groups',
      '--json', jsonPath,
    ])
  })

  it('omits --project entirely when project is not given, and omits mode/groups when not asked', async () => {
    const cli = cliPath()
    const out = join(tempDir(), 'review-out')
    const spawn = installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), officialEvidencePayload())
      child.finish(0)
    })
    await tool('boardwise_review_official_evidence').execute(
      { out, cli, session: 'session-1', page: 'page-uuid', kind: 'pcb' }, exec,
    )
    const argv = spawnedCommand(spawn)
    expect(argv).not.toContain('--project')
    expect(argv).not.toContain('--mode')
    expect(argv).not.toContain('--include-groups')
    expect(argv).not.toContain('--channel')
  })

  it('forwards a requested schematic netlist and returns only the CLI receipt', async () => {
    const cli = cliPath()
    const out = join(tempDir(), 'review-out')
    const value = { ...officialEvidencePayload(), kind: 'schematic', mode: 'protel2', channel: 'netlist',
      evidence: { payload: { format: 'Protel2', textBytes: 17 } } }
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('never forward an unrelated stdout transcript')
      child.finish(0)
    })
    expect(await tool('boardwise_review_official_evidence').execute({
      out, cli, session: 'session-1', page: 'page-uuid', kind: 'schematic', channel: 'netlist',
    }, exec)).toEqual(value)
    expect(spawnedCommand(spawn).slice(1)).toEqual([
      'review-official-evidence', '--out', out, '--cli', cli, '--session', 'session-1',
      '--page', 'page-uuid', '--kind', 'schematic', '--channel', 'netlist', '--json', jsonPath,
    ])
  })

  it('forwards a requested schematic render and returns only the CLI receipt', async () => {
    const cli = cliPath()
    const out = join(tempDir(), 'review-out')
    const value = {
      ...officialEvidencePayload(),
      kind: 'schematic',
      mode: 'render',
      channel: 'render',
      artifactFile: {
        file: 'lceda-cli-artifact-schematic-render-page-uuid-abc.png', bytes: 69, sha256: 'abc',
      },
      artifactReused: true,
    }
    let jsonPath = ''
    const spawn = installSpawn((child, _command, argv) => {
      jsonPath = flag(argv, '--json')
      writeJson(jsonPath, value)
      child.out('never forward an unrelated stdout transcript')
      child.finish(0)
    })
    expect(await tool('boardwise_review_official_evidence').execute({
      out, cli, session: 'session-1', page: 'page-uuid', kind: 'schematic', channel: 'render',
    }, exec)).toEqual(value)
    expect(spawnedCommand(spawn).slice(1)).toEqual([
      'review-official-evidence', '--out', out, '--cli', cli, '--session', 'session-1',
      '--page', 'page-uuid', '--kind', 'schematic', '--channel', 'render', '--json', jsonPath,
    ])
  })
  it('returns exit 1 untouched: capture and report landed, the reading is incomplete', async () => {
    const value = officialEvidencePayload(false, false)
    const result = await run('boardwise_review_official_evidence', {
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'schematic',
    }, value, 1)
    expect(result).toEqual(value)
    expect(Object.keys(result as object)).toEqual(Object.keys(value))
    expect((result as Record<string, unknown>)['exitCode']).toBe(1)
    expect((result as Record<string, unknown>)['complete']).toBe(false)
  })

  it('returns exit 0 untouched and adds no verdict', async () => {
    const value = officialEvidencePayload(true, true)
    const result = await run('boardwise_review_official_evidence', {
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
    }, value, 0)
    expect(result).toEqual(value)
    expect((result as Record<string, unknown>)['verifiedAgainstReport']).toBe(true)
  })

  it('returns the exit-3 preflight refusal envelope as an answer', async () => {
    const value = {
      ...officialEvidencePayload(false, false),
      exitCode: 3,
      error: { code: 'PREFLIGHT_INCOMPLETE', message: 'identity preflight did not complete' },
    }
    const result = await run('boardwise_review_official_evidence', {
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
    }, value, 3)
    expect(result).toEqual(value)
  })

  it.each([
    ['schematic with mode', { kind: 'schematic', mode: 'cached' }, /mode/],
    ['schematic with groups', { kind: 'schematic', includeGroups: true }, /groups/],
    ['cached with groups', { kind: 'pcb', mode: 'cached', includeGroups: true }, /get-fresh/],
    ['defaulted cached with groups', { kind: 'pcb', includeGroups: true }, /get-fresh/],
    ['PCB netlist', { kind: 'pcb', channel: 'netlist' }, /channel=netlist/],
    ['netlist with mode', { kind: 'schematic', channel: 'netlist', mode: 'cached' }, /mode/],
    ['render with mode', { kind: 'schematic', channel: 'render', mode: 'cached' }, /mode/],
    ['PCB render', { kind: 'pcb', channel: 'render' }, /channel=render/],
    ['unknown channel', { kind: 'schematic', channel: 'bom' }, /channel/],
  ] as const)('refuses %s before spawning', async (_label, extra, expected) => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_review_official_evidence').execute({
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      ...extra,
    }, exec)).rejects.toThrow(expected)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('refuses an unknown kind or mode before spawning', async () => {
    const spawn = installSpawn(child => child.finish(0))
    const base = {
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
    }
    await expect(tool('boardwise_review_official_evidence').execute({ ...base, kind: 'board' }, exec))
      .rejects.toThrow(/kind/)
    await expect(tool('boardwise_review_official_evidence').execute({ ...base, kind: 'pcb', mode: 'fresh' }, exec))
      .rejects.toThrow(/mode/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it.each(['out', 'cli', 'session', 'page', 'kind'] as const)(
    'refuses a missing, blank or option-like %s before spawning',
    async name => {
      const spawn = installSpawn(child => child.finish(0))
      for (const [bad, expected] of [
        [undefined, /required/],
        ['   ', /required/],
        [`-${name}`, /must not begin with "-"/],
      ] as const) {
        const args: Record<string, unknown> = {
          out: join(tempDir(), 'review-out'),
          cli: cliPath(),
          session: 'session-1',
          page: 'page-uuid',
          kind: 'pcb',
        }
        if (bad === undefined) delete args[name]
        else args[name] = bad
        await expect(tool('boardwise_review_official_evidence').execute(args, exec)).rejects.toThrow(expected)
      }
      expect(spawn).not.toHaveBeenCalled()
    },
  )

  it('forwards a given project verbatim rather than trimming it into an identity', async () => {
    const spawn = installSpawn(child => child.finish(0))
    await expect(tool('boardwise_review_official_evidence').execute({
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
      project: ' project-uuid ',
    }, exec)).rejects.toThrow(/whitespace/)
    expect(spawn).not.toHaveBeenCalled()
  })

  it('rejects exit 2 even when a complete evidence file exists', async () => {
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), officialEvidencePayload())
      child.err('boardwise review-official-evidence: --project 与报告不一致')
      child.finish(2)
    })
    await expect(tool('boardwise_review_official_evidence').execute({
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
    }, exec)).rejects.toThrow(/exit 2/)
  })

  it('rejects a missing, malformed or non-object JSON file instead of reading stdout', async () => {
    const valid = officialEvidencePayload()
    for (const mode of ['missing', 'malformed', 'array'] as const) {
      installSpawn((child, _command, argv) => {
        const path = flag(argv, '--json')
        if (mode === 'malformed') writeFileSync(path, '{broken', 'utf8')
        if (mode === 'array') writeJson(path, [valid])
        child.out(JSON.stringify(valid))
        child.finish(0)
      })
      await expect(tool('boardwise_review_official_evidence').execute({
        out: join(tempDir(), 'review-out'),
        cli: cliPath(),
        session: 'session-1',
        page: 'page-uuid',
        kind: 'pcb',
      }, exec)).rejects.toThrow(/JSON|write the JSON file|non-object|object/)
    }
  })

  it("rejects a file carrying another tool's schema", async () => {
    await expect(run('boardwise_review_official_evidence', {
      out: join(tempDir(), 'review-out'),
      cli: cliPath(),
      session: 'session-1',
      page: 'page-uuid',
      kind: 'pcb',
    }, drcPayload())).rejects.toThrow(/schema/)
  })
})

describe('the --json transport: no stdout fallback, no stale or partial answer', () => {
  it('rejects exit 2 even when a complete JSON file exists', async () => {
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), drcPayload())
      child.err('boardwise lceda: --include-groups requires --mode get-fresh')
      child.finish(2)
    })
    await expect(tool('boardwise_lceda_drc').execute(
      { ...identity, cli: cliPath(), pageType: 'pcb' }, exec,
    )).rejects.toThrow(/exit 2/)
  })

  it('rejects an unexpected exit 1', async () => {
    installSpawn((child, _command, argv) => {
      writeJson(flag(argv, '--json'), statusPayload())
      child.finish(1)
    })
    await expect(tool('boardwise_lceda_status').execute({ cli: cliPath() }, exec))
      .rejects.toThrow(/exit 1/)
  })

  it.each(['missing', 'malformed', 'array'])('rejects a %s JSON file instead of reading stdout', async mode => {
    const valid = statusPayload()
    installSpawn((child, _command, argv) => {
      const path = flag(argv, '--json')
      if (mode === 'malformed') writeFileSync(path, '{broken', 'utf8')
      if (mode === 'array') writeJson(path, [valid])
      child.out(JSON.stringify(valid))
      child.finish(0)
    })
    await expect(tool('boardwise_lceda_status').execute({ cli: cliPath() }, exec))
      .rejects.toThrow(/JSON|write the JSON file|non-object|object/)
  })

  it('rejects a file carrying another tool\'s schema', async () => {
    await expect(run('boardwise_lceda_status', { cli: cliPath() }, preflightPayload()))
      .rejects.toThrow(/schema/)
  })
})
