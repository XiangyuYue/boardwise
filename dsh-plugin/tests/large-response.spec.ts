/**
 * P3a: DSH's two, deliberately different, output contracts on a >8 MiB answer.
 *
 * Both tests spawn a **real Node child** (no mocked `spawn`): the same process
 * API the DSH tools use in production.
 *
 * - Text stdout is head+tail truncated: `stdoutBytes` reports the original
 *   total, `stdoutTruncated` is true, and the kept text is exactly 16 KiB head
 *   + 16 KiB tail with the dropped count disclosed. stderr is counted and
 *   flagged per stream, never folded into stdout's flag.
 * - A structured answer never comes from stdout: after an accepted exit the
 *   whole `--json` file is parsed, even though stdout carried more than 8 MiB
 *   of non-JSON. A missing, half-written or non-object file is refused, and a
 *   valid JSON object sitting on stdout is not a fallback.
 *
 * Sizes and digests are computed from bytes, so losing the total, the flag or
 * the file read makes these tests fail instead of silently passing.
 */

import { createHash } from 'node:crypto'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import {
  STDOUT_HEAD_BYTES,
  STDOUT_LIMIT_BYTES,
  STDOUT_TAIL_BYTES,
  runBoardwise,
  type BoardwiseCli,
} from '../src/cli.ts'
import { STRUCTURED_OUTPUT, runStructuredCli } from '../src/transport.ts'

const LARGE_BYTES = 8 * 1024 * 1024
const HEAD = 'HEAD-line-0123456789abcdef\n'
const ROW = 'row-0123456789abcdef-0123456789abcdef\n'
const TAIL = '\nTAIL-line-0123456789abcdef'
const REPEATS = Math.floor(LARGE_BYTES / Buffer.byteLength(ROW)) + 4096
const BIG_TEXT = HEAD + ROW.repeat(REPEATS) + TAIL
const SMALL_STDOUT_JSON = '{"from":"stdout-fallback","ok":true}'

/** The child every test in this file runs. It is a real program, not a stub. */
const CHILD = `
const fs = require('node:fs')
const crypto = require('node:crypto')
const [mode, jsonPath, head, row, repeatsRaw, tail] = process.argv.slice(2)
const text = head + row.repeat(Number(repeatsRaw)) + tail
const writeAll = (fd, value) => {
  const buf = Buffer.from(value, 'utf8')
  let off = 0
  while (off < buf.length) off += fs.writeSync(fd, buf, off, buf.length - off)
}
if (mode === 'no-file') {
  writeAll(1, ${JSON.stringify(SMALL_STDOUT_JSON)})
  writeAll(2, 'stderr-tail\\n')
  process.exit(0)
}
// Flood stdout first: a structured answer can only come from the file.
writeAll(1, text)
writeAll(2, 'stderr-tail\\n')
if (mode === 'file') {
  const doc = JSON.stringify({
    schema: 'boardwise.large-response/1',
    payload: {
      bytes: Buffer.byteLength(text, 'utf8'),
      sha256: crypto.createHash('sha256').update(text, 'utf8').digest('hex'),
      blob: text,
    },
  })
  fs.writeFileSync(jsonPath, doc)
} else if (mode === 'truncated-file') {
  const doc = '{"schema":"boardwise.large-response/1","payload":{"blob":"' + text + '"}}'
  fs.writeFileSync(jsonPath, doc.slice(0, Math.floor(doc.length / 2)))
} else if (mode === 'array-file') {
  fs.writeFileSync(jsonPath, '[1,2,3]')
}
process.exit(0)
`

let script = ''
let cli: BoardwiseCli
let previousExe: string | undefined

function tempDir(): string {
  // Repository policy forbids direct deletion. These scratch directories stay
  // in the OS temp folder for the user/OS to recycle, as in review-stage-gate.
  return mkdtempSync(join(tmpdir(), 'boardwise-large-response-'))
}

beforeEach(() => {
  const dir = tempDir()
  script = join(dir, 'cli.cjs')
  writeFileSync(script, CHILD)
  cli = { command: process.execPath, prefix: [], via: 'env' }
  // runStructuredCli resolves the CLI from the environment exactly as the
  // tools do in production; a real executable named here is spawned for real.
  previousExe = process.env.BOARDWISE_EXE
  process.env.BOARDWISE_EXE = process.execPath
})

afterEach(() => {
  if (previousExe === undefined) delete process.env.BOARDWISE_EXE
  else process.env.BOARDWISE_EXE = previousExe
})

/** Arguments the child needs; `jsonPath` is '' for text-only runs. */
function argvFor(mode: string, jsonPath = ''): string[] {
  return [script, mode, jsonPath, HEAD, ROW, String(REPEATS), TAIL]
}

describe('text stdout: total, truncation flag and head+tail disclosure', () => {
  it('keeps exactly 16 KiB head + 16 KiB tail of a >8 MiB answer', async () => {
    const payload = BIG_TEXT
    expect(Buffer.byteLength(payload, 'utf8')).toBeGreaterThan(LARGE_BYTES)

    const result = await runBoardwise(
      { argv: argvFor('stdout'), timeoutMs: 120_000 },
      cli,
    )

    const dropped = Buffer.byteLength(payload, 'utf8') - STDOUT_LIMIT_BYTES
    const separator = `\n...[${dropped} bytes dropped]...\n`
    expect(result.code).toBe(0)
    expect(result.timedOut).toBe(false)
    // The total is the original byte count, not the kept fragment.
    expect(result.stdoutBytes).toBe(Buffer.byteLength(payload, 'utf8'))
    expect(result.stdoutBytes).toBeGreaterThan(LARGE_BYTES)
    expect(result.stdoutTruncated).toBe(true)
    expect(result.truncated).toBe(true)
    expect(result.stdout).toBe(
      payload.slice(0, STDOUT_HEAD_BYTES) + separator + payload.slice(-STDOUT_TAIL_BYTES),
    )
    // Nothing beyond the 32 KiB cap reaches the model.
    expect(Buffer.byteLength(result.stdout, 'utf8') - Buffer.byteLength(separator, 'utf8'))
      .toBe(STDOUT_LIMIT_BYTES)
    // stderr is a separate stream with its own budget and flag.
    expect(result.stderr).toBe('stderr-tail\n')
    expect(result.stderrBytes).toBe(Buffer.byteLength('stderr-tail\n'))
    expect(result.stderrTruncated).toBe(false)
  })
})

describe('structured answer: the whole --json file, never truncated stdout', () => {
  it('parses a >8 MiB object from the file while stdout overflows', async () => {
    const jsonPath = join(tempDir(), 'answer.json')
    const result = await runStructuredCli(
      'largeResponse',
      argvFor('file', jsonPath),
      120_000,
      {},
      jsonPath,
    )

    // The model-facing transport text is the whole document rendered from the
    // parsed file value — never a 32 KiB stdout fragment.
    const rendered = STRUCTURED_OUTPUT.render({}, result)[0]
    expect(rendered.type).toBe('text')
    const text = rendered.text
    expect(Buffer.byteLength(text, 'utf8')).toBeGreaterThan(LARGE_BYTES)
    const value = JSON.parse(text) as {
      schema: string
      payload: { bytes: number; sha256: string; blob: string }
    }
    // Full length and digest of the original body, not of a kept fragment.
    expect(value.schema).toBe('boardwise.large-response/1')
    expect(value.payload.blob).toBe(BIG_TEXT)
    expect(value.payload.bytes).toBe(Buffer.byteLength(BIG_TEXT, 'utf8'))
    expect(value.payload.sha256).toBe(
      createHash('sha256').update(BIG_TEXT, 'utf8').digest('hex'),
    )
  }, 120_000)

  it('refuses a missing file even when stdout carries a valid JSON object', async () => {
    const jsonPath = join(tempDir(), 'absent.json')
    await expect(
      runStructuredCli('largeResponse', argvFor('no-file', jsonPath), 120_000, {}, jsonPath),
    ).rejects.toThrow(/did not write the JSON file/)
    await expect(
      runStructuredCli('largeResponse', argvFor('no-file', jsonPath), 120_000, {}, jsonPath),
    ).rejects.toThrow(/truncated stdout is not a fallback/)
  }, 120_000)

  it('refuses a half-written JSON file instead of returning it', async () => {
    const jsonPath = join(tempDir(), 'half.json')
    await expect(
      runStructuredCli('largeResponse', argvFor('truncated-file', jsonPath), 120_000, {}, jsonPath),
    ).rejects.toThrow(/not valid JSON/)
    await expect(
      runStructuredCli('largeResponse', argvFor('truncated-file', jsonPath), 120_000, {}, jsonPath),
    ).rejects.toThrow(/refusing to return a half-written result/)
  }, 120_000)

  it('refuses a non-object JSON root', async () => {
    const jsonPath = join(tempDir(), 'array.json')
    await expect(
      runStructuredCli('largeResponse', argvFor('array-file', jsonPath), 120_000, {}, jsonPath),
    ).rejects.toThrow(/must contain a JSON object/)
  }, 120_000)
})
