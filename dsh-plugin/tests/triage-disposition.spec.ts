import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))

import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../src/index.ts'
import { installSpawn, spawnedCommand } from './fake-child.ts'

/** R2 + DSH consumption loop: review-read's new section enum and triage-batch's
 *  disposition/byEngineer pass-through. Python stays the only judge; TS only
 *  declares the schema and writes the entries verbatim. */

interface Tool {
  name: string
  description: string
  parameters: Record<string, unknown>
  execute: (args: Record<string, unknown>, exec: { signal: AbortSignal }) => Promise<unknown>
}

const exec = { signal: new AbortController().signal }
const made: string[] = []
const saved = { BOARDWISE_EXE: process.env['BOARDWISE_EXE'], PATH: process.env['PATH'] }

function tempDir(prefix = 'boardwise-disposition-'): string {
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

function tool(name: string): Tool {
  const found = registered().get(name)
  if (found === undefined) throw new Error(`no such tool: ${name}`)
  return found
}

async function call(name: string, args: Record<string, unknown>): Promise<unknown> {
  return await tool(name).execute(args, exec)
}

async function callObject(name: string, args: Record<string, unknown>): Promise<Record<string, unknown>> {
  const value = await call(name, args)
  expect(typeof value).toBe('object')
  expect(value).not.toBeNull()
  return value as Record<string, unknown>
}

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
  for (const dir of made.splice(0)) rmSync(dir, { recursive: true, force: true })
  restoreEnv('BOARDWISE_EXE', saved.BOARDWISE_EXE)
  restoreEnv('PATH', saved.PATH)
})

describe('boardwise_review_read: warningDispositionSummary section (R2)', () => {
  const summary = {
    schema: 'boardwise.triageDispositionSummary/1',
    explained: 0,
    accepted: 1,
    dispositioned: 1,
    reopened: 0,
    invalid: 0,
    explainedRows: [],
    acceptedRows: [{ key: 'w1', kind: 'accepted', reason: '工程师接受该风险', actor: 'engineer' }],
    reopenedDispositions: [],
    invalidDispositions: [],
  }
  const envelope = {
    schema: 'boardwise.review-read/1',
    section: 'warningDispositionSummary',
    report: { path: 'C:/tmp/review/report.json', schema: 'boardwise.checkup/7' },
    payload: {
      status: 'ok',
      section: summary,
      source: 'report.warningDispositionSummary',
      note: '这是报告披露的 triage disposition 汇总',
    },
  }

  it('is in the section enum and passes --section warningDispositionSummary to the CLI', async () => {
    const out = tempDir('boardwise-out-')
    let jsonPath = ''
    const mock = installSpawn((child, _command, args) => {
      jsonPath = flagValue(args, '--json') as string
      writeJson(jsonPath, envelope)
      child.finish(0)
    })
    const parameter = tool('boardwise_review_read').parameters['section'] as { enum: readonly string[] }
    expect(parameter.enum).toContain('warningDispositionSummary')
    expect(tool('boardwise_review_read').description).toMatch(/warningDispositionSummary/)

    const value = await callObject('boardwise_review_read', { out, section: 'warningDispositionSummary' })
    expect(value).toEqual(envelope)
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'review-read', '--out', out, '--section', 'warningDispositionSummary', '--json', jsonPath,
    ])
  })

  it('refuses minSeverity/excludeRule on the new section before spawn, like other non-findings sections', async () => {
    const out = tempDir('boardwise-out-')
    const mock = installSpawn(child => child.finish(0))
    await expect(call('boardwise_review_read', {
      out, section: 'warningDispositionSummary', minSeverity: 'WARN',
    })).rejects.toThrow(/findings only/)
    await expect(call('boardwise_review_read', {
      out, section: 'warningDispositionSummary', excludeRule: ['lonely-pin'],
    })).rejects.toThrow(/findings only/)
    // The control: officialCli is refused the same way, and nothing spawned.
    await expect(call('boardwise_review_read', {
      out, section: 'officialCli', minSeverity: 'WARN',
    })).rejects.toThrow(/findings only/)
    expect(mock).not.toHaveBeenCalled()
  })
})

describe('boardwise_triage_batch: disposition/byEngineer pass-through (R2)', () => {
  const entries = [
    { key: 'w1', verdict: '有益', reason: '阻容在隔壁页，工程师接受风险', disposition: 'accepted', byEngineer: true },
    { key: 'w2', verdict: '无害', reason: '不接实际负载', disposition: 'explained', byEngineer: false },
  ]
  const result = {
    schema: 'boardwise.triage-batch-result/1',
    applied: [
      { key: 'w1', verdict: '有益', reason: entries[0]!.reason, matched: 1, added: 1, updated: 0 },
      { key: 'w2', verdict: '无害', reason: entries[1]!.reason, matched: 1, added: 1, updated: 0 },
    ],
    added: 2,
    updated: 0,
    duplicateReportKeys: [],
  }

  it('declares optional disposition (explained|accepted) and byEngineer (boolean) with additionalProperties still false', () => {
    const parameters = tool('boardwise_triage_batch').parameters as Record<string, { items?: {
      type?: string
      additionalProperties?: boolean
      properties?: Record<string, { type?: string; required?: boolean; enum?: readonly string[] }>
    } }>
    const items = parameters['entries']?.items
    expect(items?.type).toBe('object')
    expect(items?.additionalProperties).toBe(false)
    expect(Object.keys(items?.properties ?? {})).toEqual([
      'key', 'verdict', 'reason', 'disposition', 'byEngineer',
    ])
    for (const field of ['key', 'verdict', 'reason'] as const) {
      expect(items?.properties?.[field]?.type).toBe('string')
      expect(items?.properties?.[field]?.required).toBe(true)
    }
    expect(items?.properties?.['disposition']?.type).toBe('string')
    expect(items?.properties?.['disposition']?.enum).toEqual(['explained', 'accepted'])
    expect(items?.properties?.['disposition']?.required).toBeUndefined()
    expect(items?.properties?.['byEngineer']?.type).toBe('boolean')
    expect(items?.properties?.['byEngineer']?.required).toBeUndefined()
    expect(tool('boardwise_triage_batch').description).toMatch(/disposition/)
    expect(tool('boardwise_triage_batch').description).toMatch(/byEngineer/)
  })

  it('writes disposition and byEngineer verbatim into triage-batch.json and returns the Python result', async () => {
    const out = tempDir('boardwise-triage-')
    let inputPath = ''
    let resultPath = ''
    let inputText = ''
    const mock = installSpawn((child, _command, args) => {
      inputPath = flagValue(args, '--input') as string
      resultPath = flagValue(args, '--json') as string
      inputText = readFileSync(inputPath, 'utf8')
      writeJson(resultPath, result)
      child.finish(0)
    })

    const value = await callObject('boardwise_triage_batch', { out, entries })
    expect(value).toEqual(result)
    expect(spawnedCommand(mock).slice(1)).toEqual([
      'triage-batch', '--out', out, '--input', inputPath, '--json', resultPath,
    ])
    const batch = JSON.parse(inputText) as { schema: string; entries: Record<string, unknown>[] }
    expect(batch).toEqual({ schema: 'boardwise.triage-batch/1', entries })
    expect(Object.keys(batch.entries[0]!)).toEqual([
      'key', 'verdict', 'reason', 'disposition', 'byEngineer',
    ])
    expect(batch.entries[0]!['disposition']).toBe('accepted')
    expect(batch.entries[0]!['byEngineer']).toBe(true)
    expect(batch.entries[1]!['disposition']).toBe('explained')
    expect(batch.entries[1]!['byEngineer']).toBe(false)
  })
})
