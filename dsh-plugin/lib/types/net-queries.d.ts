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
import type { Context } from '@deepseek-ai/cordis';
/**
 * Register both query tools after the draw tools.
 *
 * Two registrations, one implementation: the review line and the draw line ask
 * the same four questions of the same shared view (652), so the argv builder,
 * the parameter surface and the promise are shared and only the command path
 * differs. The answers themselves are never touched here.
 */
export declare function registerNetQueries(ctx: Context): void;
