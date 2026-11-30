/**
 * The two read-only netlist query front doors of 652, as argv and a text result
 * only: `boardwise review-net` (the review line) and `boardwise draw explain`
 * (the draw line).
 *
 * 652's ruling is *functions shared, interfaces not shared*: one document, two
 * front doors. That is exactly what this module wraps — two commands, one
 * parameter set, one envelope (`schema` = `boardwise.netQuery/1`, `kind` naming
 * the question that was asked). Everything about the answers is the CLI's: the
 * four questions (`--summary` / `--net NET` / `--part REF` / `--from A.PIN
 * --to B.PIN`), `--source-id` for an instance a repeated designator hides, the
 * relation ladder (`same-net` / `series` / `parallel` / `none` / `unknown`) and
 * the exit codes (0 answered, 2 refused, 3 the model states no part at all).
 * Nothing here re-reads a netlist, re-derives a relation or re-words a refusal.
 *
 * Two mechanical things are this module's own, both of them argv-shape only:
 *
 * - `file` is the CLI's positional project (an `.epro2` backup or an `.eprj3`
 *   folder project) and is refused before the spawn when it is blank or absent,
 *   so `argparse`'s "required argument" exit 2 is never mistaken for the CLI's
 *   own refusal of a *named* question;
 * - exactly one of the four questions must be named, `--from` and `--to` are
 *   one question, and `--source-id` is only meaningful beside `--part` or
 *   `--from`/`--to` — the same three rules `_selected_query` / `_asked` apply
 *   after the parse, checked here so a malformed call is a tool error and never
 *   an `ok: false` document the model could read as a fact about the board.
 *
 * No `--json` file transport: neither command has one, and their answers are
 * stdout JSON. Long answers therefore ride the shared text transport, whose
 * truncation is reported rather than hidden.
 */

import type { Context } from '@deepseek-ai/cordis'
import { defineTool } from '@deepseek-ai/dsh-tools'
import { TEXT_OUTPUT, executeCli, text } from './transport.ts'
import { requireExistingInput } from './tool-utils.ts'

/** A netlist query parses one project and compiles one program: no live hop. */
const NET_QUERY_TIMEOUT_MS = 120_000

/** What `file` may be — the two shapes both commands read, read-only. */
const PROJECT_DESCRIPTION =
  'An .epro2 backup or an .eprj3 folder project to read (read-only; nothing is written)'

/** The six parameters both tools declare, as the CLI spells the questions. */
interface QuestionArgs {
  readonly summary?: boolean | undefined
  readonly net?: string | undefined
  readonly part?: string | undefined
  readonly from?: string | undefined
  readonly to?: string | undefined
  readonly sourceId?: string | undefined
}

/** Was this optional flag given at all (an empty value still names a question)? */
function given(value: unknown): boolean {
  return value !== undefined && value !== null
}

/**
 * Append the one question that was named, after checking it is exactly one.
 *
 * Takes the argv by reference, so every flag the two tools can spell is visible
 * in one place: the drift guard (`tests/test_dsh_plugin_sync.py`) reads the
 * flags out of these `argv.push` calls and checks them against the CLI parser
 * for `review-net` and `draw explain` alike. The order is fixed — question
 * first, `--source-id` last — so a given call always spawns the same command.
 */
function appendQuestion(argv: string[], tool: string, args: QuestionArgs): void {
  const summary = args.summary === true
  const net = given(args.net)
  const part = given(args.part)
  const from = given(args.from)
  const to = given(args.to)

  const asked = [summary, net, part, from || to].filter(Boolean).length
  if (asked !== 1) {
    throw new Error(
      `${tool}: name exactly one question — summary, net (one net by name), part (one designator), ` +
        `or from with to (two pins as REF.PIN) — got ${asked}. Only the count is checked here; ` +
        'every name, net and relation stays the CLI\'s judgement.',
    )
  }
  const fromPin = text(args.from)
  const toPin = text(args.to)
  if ((from || to) && (fromPin === '' || toPin === '')) {
    throw new Error(
      `${tool}: from and to are one question — give both ends as REF.PIN (for example R1.2), ` +
        'or neither; a half-given pair is not forwarded.',
    )
  }
  const sourceId = text(args.sourceId)
  if (sourceId !== '' && !(part || (fromPin !== '' && toPin !== ''))) {
    throw new Error(
      `${tool}: sourceId names one instance of a repeated designator, which only a part or a ` +
        'from/to pair can be asked about; it is not forwarded beside summary or net.',
    )
  }

  if (summary) argv.push('--summary')
  if (net) argv.push('--net', text(args.net))
  if (part) argv.push('--part', text(args.part))
  if (fromPin !== '' && toPin !== '') argv.push('--from', fromPin, '--to', toPin)
  if (sourceId !== '') argv.push('--source-id', sourceId)
}

/** The question surface, declared once because both tools take exactly it. */
const QUESTION_PARAMETERS = {
  file: {
    type: 'string' as const,
    required: true as const,
    description:
      'The project to ask: an .epro2 backup or an .eprj3 folder project. Read-only, and the ' +
      'only way to name a design here — these commands read a file, they do not reach the live editor.',
  },
  summary: {
    type: 'boolean' as const,
    description:
      'Ask for the whole inventory: every part, pin, net and unconnected pin the model states, with ' +
      'duplicate/ambiguous designators, unproven nets and refused relations disclosed.',
  },
  net: {
    type: 'string' as const,
    description: 'Ask about one net by name: its members, whether it is unproven, its compiled relations.',
  },
  part: {
    type: 'string' as const,
    description: 'Ask about one part by designator: its pins, its nets and the compiled relations it is in.',
  },
  from: {
    type: 'string' as const,
    description: 'One end of a pin-to-pin question, as REF.PIN (for example R1.2). Needs to.',
  },
  to: {
    type: 'string' as const,
    description: 'The other end of the from question, as REF.PIN.',
  },
  sourceId: {
    type: 'string' as const,
    description:
      'Which instance a repeated designator means (the host components key). Only meaningful beside ' +
      'part or a from/to pair; an unnamed ambiguous designator is refused by the CLI, never picked.',
  },
}

/** The contract both tools promise, in one string each half of which is pinned. */
const QUESTION_PROMISE =
  'Exactly one of the four questions per call. The answer is one machine JSON document on stdout ' +
  '(schema boardwise.netQuery/1) whose kind names the question; ok:false plus refusal is a name the ' +
  'model does not hold. Exit 0 = answered, 2 = the parameters or the queried name were refused, ' +
  '3 = the model states no part at all (never quoted as a clean board). ' +
  'Judgement — whether a name resolves, which net a pin sits on, and whether two pins are same-net / ' +
  'series / parallel / none / unknown — stays in the CLI: this tool only builds the command and hands ' +
  'back its exit code, stdout and stderr. '

/**
 * Register both query tools after the draw tools.
 *
 * Two registrations, one implementation: the review line and the draw line ask
 * the same four questions of the same shared view (652), so the argv builder,
 * the parameter surface and the promise are shared and only the command path
 * differs. The answers themselves are never touched here.
 */
export function registerNetQueries(ctx: Context): void {
  ctx.tools.register(defineTool({
    name: 'boardwise_review_net',
    description:
      'Ask one read-only question of a project\'s schematic netlist, review line, and answer it as ' +
      'machine JSON: summary, net, part, from/to. ' +
      'summary is the whole inventory (parts, pins, nets, unconnected pins, duplicate and ambiguous ' +
      'designators, unproven nets, relation counts); net is one net by name with its members and the ' +
      'compiled relations that name it; part is one designator with its pins, nets and relations; ' +
      'from with to is two pins as REF.PIN and answers how they stand to each other — same-net, ' +
      'series, parallel, none, or unknown when a net is unproven or a name does not resolve (never a ' +
      'connection welded by name). ' +
      QUESTION_PROMISE +
      'Runs offline against the given file: no rule is run, nothing is drawn or written, and the live ' +
      'editor is not contacted.',
    parameters: QUESTION_PARAMETERS,
    output: TEXT_OUTPUT,
    execute: async (args, exec) => {
      const tool = 'boardwise_review_net'
      const file = requireExistingInput(tool, 'file', text(args.file), PROJECT_DESCRIPTION)
      const argv = ['review-net', file]
      appendQuestion(argv, tool, args)
      return await executeCli(tool, argv, NET_QUERY_TIMEOUT_MS, exec)
    },
    timeoutMs: NET_QUERY_TIMEOUT_MS,
  }))

  ctx.tools.register(defineTool({
    name: 'boardwise_draw_explain',
    description:
      'Ask the draw line\'s read-only netlist questions — the same four, the same document — before ' +
      'any geometry exists: what does the netlist a plan would be drawn from actually say? ' +
      'summary is the inventory a plan is judged on; net and part are the two lookups a rejection ' +
      'round argues about; from with to says whether two pins as REF.PIN are one net (same-net), one ' +
      'chain (series), one parallel pair (parallel), unrelated (none) or not provable (unknown). ' +
      QUESTION_PROMISE +
      'Draws nothing, plans nothing and writes nothing: the same facts the reviewer reads, asked ' +
      'through the drawing line\'s own command, against the given file only.',
    parameters: QUESTION_PARAMETERS,
    output: TEXT_OUTPUT,
    execute: async (args, exec) => {
      const tool = 'boardwise_draw_explain'
      const file = requireExistingInput(tool, 'file', text(args.file), PROJECT_DESCRIPTION)
      const argv = ['draw', 'explain', file]
      appendQuestion(argv, tool, args)
      return await executeCli(tool, argv, NET_QUERY_TIMEOUT_MS, exec)
    },
    timeoutMs: NET_QUERY_TIMEOUT_MS,
  }))
}
