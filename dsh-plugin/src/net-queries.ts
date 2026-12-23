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
 * --to B.PIN`), `--source-id` for an instance a repeated designator hides, its
 * per-end form `--from-source-id` / `--to-source-id` (697) for two pins of one
 * designator on two host instances, `--board UUID` for which board of a
 * multi-board project is read (698 — matched verbatim against the BOARD id, never
 * a title, a page uuid or a position), the relation ladder (`same-net` / `series` /
 * `parallel` / `none` / `unknown`) and the exit codes (0 answered, 2 refused,
 * 3 the model states no part at all).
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
 *   `--from`/`--to` — the same rules `_selected_query` / `_asked` apply after
 *   the parse, checked here so a malformed call is a tool error and never an
 *   `ok: false` document the model could read as a fact about the board. The
 *   per-end form (`fromSourceId` / `toSourceId`, 697) is checked the same way:
 *   beside a from/to pair only, never blank, never together with `sourceId`.
 *   `board` (698) is one more unnamed-but-checked value: a blank one names no
 *   board and is refused here, and one carrying surrounding whitespace is
 *   refused too — the uuid is an identity and is forwarded **verbatim**, never
 *   trimmed, so this door cannot mint a uuid the CLI would have refused. Which
 *   board a value addresses stays the CLI's verbatim match.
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

/** The eight parameters both tools declare, as the CLI spells the questions. */
interface QuestionArgs {
  readonly summary?: boolean | undefined
  readonly net?: string | undefined
  readonly part?: string | undefined
  readonly from?: string | undefined
  readonly to?: string | undefined
  readonly sourceId?: string | undefined
  readonly fromSourceId?: string | undefined
  readonly toSourceId?: string | undefined
  readonly board?: string | undefined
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
 * first, then the instance ids (`--source-id`, `--from-source-id`,
 * `--to-source-id`), then the board (`--board`, 698) — so a given call always
 * spawns the same command.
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
  // 697: a per-end instance id. Shape only — that a pair is a pair, that a named
  // end is not blank, and that the two identity forms never travel together; what
  // an id means (and which net its pin sits on) stays the CLI's reading.
  const fromSourceId = text(args.fromSourceId)
  const toSourceId = text(args.toSourceId)
  const perEnd: [string, unknown, string][] = [
    ['--from-source-id', args.fromSourceId, fromSourceId],
    ['--to-source-id', args.toSourceId, toSourceId],
  ]
  for (const [flag, raw, value] of perEnd) {
    if (given(raw) && value === '') {
      throw new Error(
        `${tool}: ${flag} names one instance of a repeated designator; a blank value names ` +
          'nothing and is not forwarded.',
      )
    }
  }
  if (fromSourceId !== '' || toSourceId !== '') {
    if (!(fromPin !== '' && toPin !== '')) {
      throw new Error(
        `${tool}: fromSourceId and toSourceId name one end of a from/to pair each — give both ` +
          'ends as REF.PIN, or neither; they are not forwarded beside summary, net or part.',
      )
    }
    if (sourceId !== '') {
      throw new Error(
        `${tool}: sourceId constrains both ends while fromSourceId/toSourceId name one end each — ` +
          'give one identity source, not two.',
      )
    }
  }
  // 698: which board of a multi-board project. The BOARD uuid is an *identity*,
  // not prose: the CLI matches it verbatim, so it is forwarded exactly as given
  // and **never trimmed** — trimming here would turn `" d4e2…"` into a legal
  // uuid the CLI would have refused, i.e. mint an identity the caller did not
  // give. Absent means "not given"; a non-string, a blank value or one carrying
  // surrounding whitespace is malformed and refused before the spawn. What a
  // given uuid addresses (a title, a page or an ordinal is not one) stays the
  // CLI's reading.
  const rawBoard = args.board
  if (given(rawBoard)) {
    if (typeof rawBoard !== 'string' || rawBoard.trim() === '') {
      throw new Error(
        `${tool}: board names one board of a multi-board project by its BOARD uuid; a blank value ` +
          'names nothing and is not forwarded.',
      )
    }
    if (rawBoard !== rawBoard.trim()) {
      throw new Error(
        `${tool}: board is a BOARD uuid and is matched verbatim — give it exactly, without ` +
          'surrounding whitespace; it is not trimmed.',
      )
    }
  }

  if (summary) argv.push('--summary')
  if (net) argv.push('--net', text(args.net))
  if (part) argv.push('--part', text(args.part))
  if (fromPin !== '' && toPin !== '') argv.push('--from', fromPin, '--to', toPin)
  if (sourceId !== '') argv.push('--source-id', sourceId)
  if (fromSourceId !== '') argv.push('--from-source-id', fromSourceId)
  if (toSourceId !== '') argv.push('--to-source-id', toSourceId)
  if (given(rawBoard)) argv.push('--board', rawBoard as string)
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
      'part or a from/to pair; an unnamed ambiguous designator is refused by the CLI, never picked. ' +
      'It constrains both ends of from/to — use fromSourceId/toSourceId for one end each, never both.',
  },
  fromSourceId: {
    type: 'string' as const,
    description:
      'The instance the from pin belongs to (the host components key). Constrains that end only, so ' +
      'two pins of one repeated designator on two instances can be compared. Needs from and to, and ' +
      'cannot be combined with sourceId.',
  },
  toSourceId: {
    type: 'string' as const,
    description:
      'The instance the to pin belongs to (the host components key). Constrains that end only. Needs ' +
      'from and to, and cannot be combined with sourceId.',
  },
  board: {
    type: 'string' as const,
    description:
      'Which board of a multi-board project to read, by its BOARD uuid (the container\'s board id — ' +
      'not a title, a page uuid or a position). A single-board project needs no board; without it a ' +
      'multi-board project is refused by name. Only the named board answers, so same-named nets on ' +
      'two boards stay two nets. The uuid is forwarded verbatim and never trimmed: surrounding ' +
      'whitespace is refused rather than stripped.',
  },
}

/** The contract both tools promise, in one string each half of which is pinned. */
const QUESTION_PROMISE =
  'Exactly one of the four questions per call. The answer is one machine JSON document on stdout ' +
  '(schema boardwise.netQuery/1) whose kind names the question; ok:false plus refusal is a name the ' +
  'model does not hold. Exit 0 = answered, 2 = the parameters or the queried name were refused, ' +
  '3 = the model states no part at all (never quoted as a clean board). ' +
  'A multi-board project needs board (its BOARD uuid, matched verbatim): only the named board ' +
  'answers, and its answer adds one board block. ' +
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
      'Call `boardwise_draw_workflow` first for any drawing task. Then ask the draw line\'s read-only netlist ' +
      'questions — the same four, the same document — before ' +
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
