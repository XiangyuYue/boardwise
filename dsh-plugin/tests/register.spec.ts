import { describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => ({ defineTool: (options: unknown) => options }))

import { apply, inject, name } from '../src/index.ts'

/** One parameter as this plugin declares it, flattened to the fields we pin. */
interface CapturedParameter {
  type: string
  required?: true
  description?: string
  enum?: readonly string[]
  items?: {
    type: string
    additionalProperties?: boolean
    properties?: Record<string, CapturedParameter>
  }
}

/** The shape `defineTool` would have validated, as this plugin declares it. */
interface CapturedTool {
  name: string
  description: string
  parameters: Record<string, CapturedParameter>
  output: {
    schema: { type: string; [key: string]: unknown }
    render: (args: unknown, value: unknown) => unknown
  }
  timeoutMs?: number
}

/** Run `apply` against a fake registry and collect what was registered. */
function registered(): Map<string, CapturedTool> {
  const tools = new Map<string, CapturedTool>()
  const ctx = {
    tools: {
      register: (definition: unknown) => {
        const tool = definition as CapturedTool
        tools.set(tool.name, tool)
        return () => {}
      },
    },
  }
  apply(ctx as never)
  return tools
}

/** The tools that answer with one formatted text block. */
const TEXT_TOOLS = [
  'boardwise_checkup',
  'boardwise_arch',
  'boardwise_doctor',
  'boardwise_bridge',
  'boardwise_parts_hunt',
  'boardwise_pcb_connection',
  'boardwise_pcb_path',
  'boardwise_review_net',
  'boardwise_draw_explain',
] as const

/** The tools that answer with a canonical JSON object (537D1b2 / 537D3a). */
const STRUCTURED_TOOLS = [
  'boardwise_review_read',
  'boardwise_triage_batch',
  'boardwise_review_finalize',
  'boardwise_draw_workflow',
  'boardwise_draw_compile',
  'boardwise_draw_lint',
  'boardwise_draw_v4_facts',
  'boardwise_draw_plan',
  'boardwise_lceda_status',
  'boardwise_lceda_preflight',
  'boardwise_lceda_drc',
  'boardwise_lceda_netlist',
  'boardwise_lceda_render',
  'boardwise_review_official_evidence',
] as const

describe('boardwise-dsh: plugin registration contract', () => {
  it('exports the cordis plugin contract', () => {
    expect(name).toBe('boardwise-dsh')
    expect(inject).toContain('tools')
    // 537D3a: a finalize receipt has nowhere to be recorded without it.
    expect(inject).toContain('sessionProjections')
    // 537D3b: the present gate resolves and re-hashes through these services.
    expect(inject).toContain('fs')
    expect(inject).toContain('workingDirectory')
    expect(typeof apply).toBe('function')
  })

  it('keeps the eight old tools in order, then parts hunt and the two PCB probes, then the offline draw tools and the two netlist query doors, the official CLI tools, and appends boardwise_draw_workflow last', () => {
    expect([...registered().keys()]).toEqual([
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
  })

  it('declares the checkup surface', () => {
    const tool = registered().get('boardwise_checkup') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual([
      'file', 'project', 'instance', 'board', 'out', 'timings', 'resume',
    ])
    expect(tool.timeoutMs).toBe(600_000)
    expect(tool.description).toMatch(/offline/)
  })

  it('requires file on arch and action/params on bridge', () => {
    const tools = registered()
    expect(tools.get('boardwise_arch')?.parameters['file']?.required).toBe(true)
    expect(tools.get('boardwise_arch')?.timeoutMs).toBe(120_000)
    expect(tools.get('boardwise_bridge')?.parameters['action']?.required).toBe(true)
    expect(tools.get('boardwise_bridge')?.parameters['params']?.required).toBe(true)
    expect(tools.get('boardwise_bridge')?.timeoutMs).toBe(120_000)
  })

  it('gives doctor only the two routing hints, with no required parameter', () => {
    const tool = registered().get('boardwise_doctor') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual(['project', 'instance'])
    expect(tool.timeoutMs).toBe(60_000)
  })

  it('renders one text block per call for the text tools only', () => {
    for (const name of TEXT_TOOLS) {
      const tool = registered().get(name) as CapturedTool
      expect(tool.output.schema.type).toBe('string')
      expect(tool.output.render({}, 'body')).toEqual([{ type: 'text', text: 'body' }])
    }
  })

  it('declares an object output for the structured tools', () => {
    for (const name of STRUCTURED_TOOLS) {
      const tool = registered().get(name) as CapturedTool
      expect(tool.output.schema.type).toBe('object')
      const value = { schema: 'x', payload: { answer: 42 } }
      expect(tool.output.render({}, value)).toEqual([
        { type: 'text', text: JSON.stringify(value) },
      ])
    }
  })

  it('declares review_read over the eight transport sections', () => {
    const tool = registered().get('boardwise_review_read') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual([
      'out', 'section', 'minSeverity', 'excludeRule', 'compact', 'limit', 'offset',
    ])
    expect(tool.parameters['out']?.required).toBe(true)
    expect(tool.parameters['section']?.required).toBe(true)
    expect(tool.parameters['section']?.enum).toEqual([
      'verdict',
      'findings',
      'crossView',
      'coverage',
      'officialCli',
      'artifacts',
      'netlist',
      'warningDispositionSummary',
    ])
    // The read is cheap next to a live capture, but it still gets a budget.
    expect(tool.timeoutMs).toBe(120_000)
  })

  it('declares review_evidence with repeatable page/pcb and a ten-minute budget', () => {
    const tool = registered().get('boardwise_review_evidence') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual(['out', 'project', 'instance', 'page', 'pcb'])
    expect(tool.parameters['out']?.required).toBe(true)
    expect(tool.parameters['project']?.required).toBeUndefined()
    expect(tool.parameters['instance']?.required).toBeUndefined()
    expect(tool.parameters['page']?.type).toBe('array')
    expect(tool.parameters['pcb']?.type).toBe('array')
    // Evidence is still a formatted text result: exit 0/1/2/3 are collection
    // answers, so it is not one of the structured tools.
    expect(tool.output.schema.type).toBe('string')
    expect(tool.timeoutMs).toBe(600_000)
  })

  it('declares triage entries as key/verdict/reason plus optional disposition/byEngineer, with no TS verdict enum', () => {
    const tool = registered().get('boardwise_triage_batch') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual(['out', 'entries'])
    expect(tool.parameters['out']?.required).toBe(true)
    expect(tool.parameters['entries']?.required).toBe(true)
    expect(tool.parameters['entries']?.type).toBe('array')

    const item = tool.parameters['entries']?.items as NonNullable<CapturedParameter['items']>
    expect(item.type).toBe('object')
    expect(item.additionalProperties).toBe(false)
    expect(Object.keys(item.properties ?? {})).toEqual([
      'key', 'verdict', 'reason', 'disposition', 'byEngineer',
    ])
    for (const field of ['key', 'verdict', 'reason'] as const) {
      expect(item.properties?.[field]?.type).toBe('string')
      expect(item.properties?.[field]?.required).toBe(true)
    }
    expect(item.properties?.['disposition']?.type).toBe('string')
    expect(item.properties?.['disposition']?.enum).toEqual(['explained', 'accepted'])
    expect(item.properties?.['disposition']?.required).toBeUndefined()
    expect(item.properties?.['byEngineer']?.type).toBe('boolean')
    expect(item.properties?.['byEngineer']?.required).toBeUndefined()
    expect(item.properties?.['byEngineer']?.enum).toBeUndefined()
    // needs-manual / admissibility / pending stay Python's judgement: the
    // plugin must not pin a TS enum here.
    expect(item.properties?.['verdict']?.enum).toBeUndefined()
    expect(tool.timeoutMs).toBe(120_000)
  })

  it('says the bridge tool is for read-only actions', () => {
    expect(registered().get('boardwise_bridge')?.description).toMatch(/read-only/)
  })

  it('declares review_finalize with out plus the optional stage, and a delivery-not-board promise', () => {
    const tool = registered().get('boardwise_review_finalize') as CapturedTool
    // 541R3 `stage` + 1223 `dryRun` (opt-in preflight, no receipt) — neither is a verdict.
    expect(Object.keys(tool.parameters)).toEqual(['out', 'stage', 'dryRun'])
    expect(tool.parameters['out']?.required).toBe(true)
    expect(tool.parameters['out']?.type).toBe('string')
    // Optional: a call without it is the old call, argv included.
    expect(tool.parameters['stage']?.required).toBeUndefined()
    expect(tool.parameters['stage']?.type).toBe('string')
    expect(tool.parameters['stage']?.enum).toEqual(['initial', 'partial'])
    expect(tool.parameters['dryRun']?.required).toBeUndefined()
    expect(tool.parameters['dryRun']?.type).toBe('boolean')
    expect(tool.timeoutMs).toBe(120_000)
    expect(tool.output.schema.type).toBe('object')
    // The receipt is a delivery statement; the board answer stays in the report.
    expect(tool.description).toMatch(/report\.conclusion/)
    expect(tool.description).toMatch(/not a board verdict/)
    expect(tool.description).toMatch(/plugin:boardwise-dsh\/review-finalized/)
  })

  it('declares parts hunt between finalize and draw, with the three-way design source and out', () => {
    const tool = registered().get('boardwise_parts_hunt') as CapturedTool
    expect(Object.keys(tool.parameters)).toEqual([
      'file', 'project', 'instance', 'out',
      'fromReport', 'offline', 'cacheOnly', 'limit', 'cache', 'noCache', 'shelf', 'answers', 'claims', 'attempts',
    ])
    // The CLI refuses a missing `out`; it is required here so the refusal is
    // before the spawn rather than after a half-written hunt.
    expect(tool.parameters['out']?.required).toBe(true)
    for (const field of ['file', 'project', 'instance', 'fromReport', 'offline', 'limit', 'cache', 'noCache', 'shelf']) {
      expect(tool.parameters[field]?.required).toBeUndefined()
    }
    // Arrays, never JSON strings: the plugin writes them to its own transport
    // file, and Python owns every verdict about them.
    expect(tool.parameters['answers']?.type).toBe('array')
    expect(tool.parameters['claims']?.type).toBe('array')
    // 701B: the fifth array is the declaration list. It is an array like the
    // other two, and still not a JSON string the plugin would have to parse.
    expect(tool.parameters['attempts']?.type).toBe('array')
    expect(tool.parameters['attempts']?.required).toBeUndefined()
    // Batches run long, but thirty minutes is the ceiling the contract allows.
    expect(tool.timeoutMs).toBe(1_800_000)
    // No default shelf write and no automatic verified: both promises are in
    // the description the model reads, not just in the argv.
    expect(tool.description).toMatch(/never writes a shelf by default|no shelf by default/)
    expect(tool.description).toMatch(/facts_verified: false/)
    // The hard flow is a promise the model reads, not a hidden gate.
    expect(tool.description).toMatch(/needs_datasheet/)
    expect(tool.description).toMatch(/boardwise_review_finalize/)
    expect(tool.description).toMatch(/Stage checkpoints are unaffected/)
    // … and the checkup says the same thing from its own side of the flow.
    expect((registered().get('boardwise_checkup') as CapturedTool).description)
      .toMatch(/stage=initial\|partial/)
  })

  it('declares the required workflow entry and offline draw tools, with no apply surface', () => {
    const tools = registered()
    const workflow = tools.get('boardwise_draw_workflow') as CapturedTool
    expect(Object.keys(workflow.parameters)).toEqual([])
    expect(workflow.timeoutMs).toBe(10_000)
    expect(workflow.description).toMatch(/Mandatory entry point/)

    const compile = tools.get('boardwise_draw_compile') as CapturedTool
    expect(Object.keys(compile.parameters)).toEqual([
      'circuit', 'presentation', 'profiles', 'pageBox', 'intent', 'out',
    ])
    for (const field of ['circuit', 'presentation', 'profiles']) {
      expect(compile.parameters[field]?.required).toBe(true)
    }
    expect(compile.timeoutMs).toBe(600_000)
    expect(compile.description).toMatch(/offline/)

    const lint = tools.get('boardwise_draw_lint') as CapturedTool
    expect(Object.keys(lint.parameters)).toEqual(['snapshot', 'render', 'bodies', 'netlist'])
    expect(lint.parameters['snapshot']?.required).toBe(true)
    expect(lint.parameters['render']?.required).toBe(true)
    expect(lint.parameters['page']).toBeUndefined()
    expect(lint.parameters['project']).toBeUndefined()
    expect(lint.parameters['instance']).toBeUndefined()
    expect(lint.timeoutMs).toBe(120_000)
    expect(lint.description).toMatch(/offline/)
    expect(tools.has('boardwise_draw_apply')).toBe(false)
  })

  it('declares the five official CLI tools with an explicit installation and no ambient session', () => {
    const tools = registered()
    const status = tools.get('boardwise_lceda_status') as CapturedTool
    expect(Object.keys(status.parameters)).toEqual(['cli'])
    expect(status.parameters['cli']?.required).toBe(true)
    expect(status.timeoutMs).toBe(120_000)

    const preflight = tools.get('boardwise_lceda_preflight') as CapturedTool
    expect(Object.keys(preflight.parameters)).toEqual(['cli', 'session', 'project', 'page', 'pageType'])
    for (const field of ['cli', 'session', 'project', 'page', 'pageType']) {
      expect(preflight.parameters[field]?.required).toBe(true)
    }
    expect(preflight.parameters['pageType']?.enum).toEqual(['schematic', 'pcb'])
    expect(preflight.timeoutMs).toBe(180_000)

    const drc = tools.get('boardwise_lceda_drc') as CapturedTool
    expect(drc.parameters['mode']?.required).toBeUndefined()
    expect(drc.parameters['mode']?.enum).toEqual(['cached', 'get-fresh'])
    expect(drc.parameters['includeGroups']?.type).toBe('boolean')
    expect(drc.timeoutMs).toBe(300_000)
    // The DRC facts are the host's; no tool here may claim a board verdict.
    expect(drc.description).toMatch(/not a board (verdict|pass)/)

    const netlist = tools.get('boardwise_lceda_netlist') as CapturedTool
    expect(Object.keys(netlist.parameters)).toEqual(['cli', 'session', 'project', 'page'])
    for (const field of ['cli', 'session', 'project', 'page']) {
      expect(netlist.parameters[field]?.required).toBe(true)
    }
    // The page type and the format are fixed by the adapter, never caller knobs.
    expect(netlist.parameters['pageType']).toBeUndefined()
    expect(netlist.parameters['format']).toBeUndefined()
    expect(netlist.timeoutMs).toBe(300_000)
    expect(netlist.description).toMatch(/Protel2/)
    expect(netlist.description).toMatch(/not a board (verdict|pass)/)

    const render = tools.get('boardwise_lceda_render') as CapturedTool
    expect(Object.keys(render.parameters)).toEqual(['cli', 'session', 'project', 'page', 'out'])
    for (const field of ['cli', 'session', 'project', 'page', 'out']) {
      expect(render.parameters[field]?.required).toBe(true)
    }
    // The page type, format and resolution are fixed by the adapter; `out` is
    // the only local path, and the adapter alone judges it.
    expect(render.parameters['pageType']).toBeUndefined()
    expect(render.parameters['format']).toBeUndefined()
    expect(render.parameters['resolution']).toBeUndefined()
    expect(render.timeoutMs).toBe(300_000)
    expect(render.description).toMatch(/read-only/)
    expect(render.description).toMatch(/not a board (verdict|pass)/)

    const official = tools.get('boardwise_review_official_evidence') as CapturedTool
    expect(Object.keys(official.parameters)).toEqual([
      'out', 'cli', 'session', 'page', 'kind', 'project', 'mode', 'includeGroups', 'channel',
    ])
    for (const field of ['out', 'cli', 'session', 'page', 'kind']) {
      expect(official.parameters[field]?.required).toBe(true)
    }
    expect(official.parameters['project']?.required).toBeUndefined()
    expect(official.parameters['kind']?.enum).toEqual(['pcb', 'schematic'])
    expect(official.parameters['mode']?.enum).toEqual(['cached', 'get-fresh'])
    expect(official.parameters['includeGroups']?.type).toBe('boolean')
    expect(official.parameters['channel']?.required).toBeUndefined()
    expect(official.parameters['channel']?.enum).toEqual(['drc', 'netlist', 'render'])
    expect(official.timeoutMs).toBe(300_000)
    expect(official.description).toMatch(/officialCli/)
    expect(official.description).toMatch(/not a board pass/)
  })
})
