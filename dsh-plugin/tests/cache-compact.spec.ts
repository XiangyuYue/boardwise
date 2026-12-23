/**
 * sh-cli-dsh-1223: local `compact` presentation for `boardwise_review_read`.
 *
 * The compaction happens in this plugin over the already-parsed JSON: the CLI
 * argv is untouched, and an omitted/false `compact` with no limit/offset returns
 * the historical envelope byte-for-byte.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../src/index.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

interface Tool {
  name: string
  description: string
  parameters: Record<string, unknown>
  execute: (args: Record<string, unknown>, exec: { signal: AbortSignal }) => Promise<unknown>
}

const exec = { signal: new AbortController().signal }
const made: string[] = []
const saved = { BOARDWISE_EXE: process.env['BOARDWISE_EXE'] }

function tempDir(prefix = 'boardwise-cache-compact-'): string {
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

async function call(args: Record<string, unknown>): Promise<Record<string, unknown>> {
  const tool = registered().get('boardwise_review_read')
  if (tool === undefined) throw new Error('boardwise_review_read is not registered')
  return (await tool.execute(args, exec)) as Record<string, unknown>
}

function flagValue(argv: readonly string[], flag: string): string | undefined {
  const index = argv.indexOf(flag)
  return index === -1 ? undefined : argv[index + 1]
}

function writeJson(path: string, value: unknown): void {
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`, 'utf8')
}

beforeEach(() => {
  const exe = join(tempDir('boardwise-bin-'), 'boardwise.exe')
  writeFileSync(exe, '')
  process.env['BOARDWISE_EXE'] = exe
})

afterEach(() => {
  for (const dir of made.splice(0)) rmSync(dir, { recursive: true, force: true })
  if (saved.BOARDWISE_EXE === undefined) delete process.env['BOARDWISE_EXE']
  else process.env['BOARDWISE_EXE'] = saved.BOARDWISE_EXE
})

const report = { path: 'C:/tmp/review/report.json', schema: 'boardwise.checkup-report/1' }

describe('boardwise_review_read compact (coverage)', () => {
  it('returns counts, non-positive status anomalies and a paged slice, much smaller than full', async () => {
    const out = tempDir('boardwise-out-')
    const big = 'b'.repeat(8000)
    const payload = {
      status: 'ok',
      verdict: 'incomplete',
      environment: { files: Array.from({ length: 80 }, (_, i) => `f${i}`), big },
      evidence: {
        channels: {
          liveSchematic: { status: 'ok', ok: true },
          pcb: { status: 'missing', reason: 'no PCB captured' },
          schematic: { status: 'stale', ok: false, reason: 'stale capture' },
        },
        coverage: { complete: false, reason: 'missing pcb' },
        notes: big,
      },
      completionCoverage: { complete: false, reason: 'missing pcb', big },
      missingSections: [],
    }
    const envelope = { schema: 'boardwise.review-read/1', section: 'coverage', report, payload }
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, envelope)
      child.finish(0)
    })

    const value = await call({ out, section: 'coverage', compact: true, limit: 2, offset: 0 })

    // No new CLI flag: argv is the historical one.
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'review-read', '--out', out, '--section', 'coverage', '--json', flagValue(spawnedCommand(mock), '--json'),
    ])
    const compacted = value['payload'] as Record<string, unknown>
    expect(compacted['status']).toBe('ok')
    expect(compacted['verdict']).toBe('incomplete')
    expect(compacted['counts']).toMatchObject({ environment: { keys: 2 }, evidence: { keys: 3 } })
    const anomalies = compacted['anomalies'] as Record<string, unknown>
    expect(anomalies['total']).toBeGreaterThanOrEqual(3)
    expect(anomalies['items']).toHaveLength(2)
    expect(anomalies['hasMore']).toBe(true)
    expect(anomalies['nextOffset']).toBe(2)
    expect(anomalies['limit']).toBe(2)
    expect(anomalies['offset']).toBe(0)
    const paths = (anomalies['items'] as { path: string }[]).map(item => item.path)
    expect(paths.some(path => path.includes('evidence'))).toBe(true)
    expect(JSON.stringify(value).length).toBeLessThan(JSON.stringify(envelope).length / 4)
    expect(value['compact']).toMatchObject({ applied: true, limit: 2, offset: 0 })
  })

  it('pages through the next offset and reports hasMore false at the end', async () => {
    const out = tempDir('boardwise-out-')
    const payload = {
      status: 'ok',
      verdict: 'incomplete',
      evidence: {
        channels: {
          a: { status: 'missing' },
          b: { status: 'missing' },
          c: { status: 'missing' },
        },
      },
    }
    const envelope = { schema: 'boardwise.review-read/1', section: 'coverage', report, payload }
    installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, envelope)
      child.finish(0)
    })

    const first = await call({ out, section: 'coverage', compact: true, limit: 2, offset: 0 })
    const second = await call({ out, section: 'coverage', compact: true, limit: 2, offset: 2 })
    const a1 = (first['payload'] as Record<string, unknown>)['anomalies'] as Record<string, unknown>
    const a2 = (second['payload'] as Record<string, unknown>)['anomalies'] as Record<string, unknown>
    expect(a1['total']).toBe(3)
    expect(a1['hasMore']).toBe(true)
    expect(a1['nextOffset']).toBe(2)
    expect(a2['items']).toHaveLength(1)
    expect(a2['hasMore']).toBe(false)
    expect(a2['nextOffset']).toBeNull()
  })
})

describe('boardwise_review_read compact (findings)', () => {
  function findingsEnvelope(): Record<string, unknown> {
    const findings = Array.from({ length: 25 }, (_, i) => ({
      rule_id: `rule-${i}`,
      severity: i % 2 === 0 ? 'WARN' : 'ERROR',
      board: 'board-a',
      message: `M${i}: ` + 'x'.repeat(2000),
      targets: [{ designator: `U${i}`, pin: '1' }],
      designators: [`U${i}`],
      noise: 'n'.repeat(4000),
    }))
    return {
      schema: 'boardwise.review-read/1',
      section: 'findings',
      report,
      payload: {
        status: 'ok',
        findings,
        warning_triage: Array.from({ length: 25 }, (_, i) => ({ key: `k${i}`, big: 't'.repeat(1200) })),
        warningsPendingTriage: 7,
        warningsNeedsManual: 2,
        filter: { minSeverity: null, before: 25, after: 25 },
      },
    }
  }

  it('returns counts, compact finding rows with message/refs and paging, much smaller than full', async () => {
    const out = tempDir('boardwise-out-')
    const envelope = findingsEnvelope()
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, envelope)
      child.finish(0)
    })

    const value = await call({ out, section: 'findings', compact: true, limit: 5, offset: 20 })

    expect(spawnedCommand(mock).slice(1)).toEqual([
      'review-read', '--out', out, '--section', 'findings', '--json', flagValue(spawnedCommand(mock), '--json'),
    ])
    const payload = value['payload'] as Record<string, unknown>
    expect(payload['warningCounts']).toEqual({
      total: 25,
      warningsPendingTriage: 7,
      warningsNeedsManual: 2,
    })
    expect(payload['warning_triage']).toBeUndefined()
    const page = payload['findings'] as Record<string, unknown>
    expect(page['total']).toBe(25)
    expect(page['offset']).toBe(20)
    expect(page['limit']).toBe(5)
    expect(page['hasMore']).toBe(false)
    expect(page['nextOffset']).toBeNull()
    const items = page['items'] as Record<string, unknown>[]
    expect(items).toHaveLength(5)
    expect(items[0]).toMatchObject({
      rule_id: 'rule-20',
      severity: 'WARN',
      board: 'board-a',
      designators: ['U20'],
    })
    expect(String(items[0]['message']).length).toBeLessThanOrEqual(320)
    expect(String(items[0]['message']).startsWith('M20:')).toBe(true)
    expect(items[0]['targets']).toEqual([{ designator: 'U20', pin: '1' }])
    expect(items[0]['noise']).toBeUndefined()
    expect(JSON.stringify(value).length).toBeLessThan(JSON.stringify(envelope).length / 3)
  })

  it('default (compact omitted/false) returns the exact historical envelope and argv', async () => {
    const out = tempDir('boardwise-out-')
    const envelope = findingsEnvelope()
    const mock = installSpawn((child, _command, args) => {
      writeJson(flagValue(args, '--json') as string, envelope)
      child.finish(0)
    })

    const plain = await call({ out, section: 'findings' })
    expect(plain).toEqual(envelope)
    expect(JSON.stringify(plain)).toBe(JSON.stringify(envelope))
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'review-read', '--out', out, '--section', 'findings', '--json', flagValue(spawnedCommand(mock), '--json'),
    ])

    const explicitFalse = await call({ out, section: 'findings', compact: false })
    expect(JSON.stringify(explicitFalse)).toBe(JSON.stringify(envelope))
  })

  it('refuses limit/offset without compact and an out-of-range limit before spawning', async () => {
    const out = tempDir('boardwise-out-')
    const mock = installSpawn(child => child.finish(0))

    await expect(call({ out, section: 'findings', limit: 5 })).rejects.toThrow(/compact/)
    await expect(call({ out, section: 'findings', compact: true, limit: 201 })).rejects.toThrow(/between 1 and 200/)
    await expect(call({ out, section: 'findings', compact: true, offset: -1 })).rejects.toThrow(/non-negative/)
    expect(mock).not.toHaveBeenCalled()
  })
})
