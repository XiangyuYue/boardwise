/**
 * The six official LCEDA CLI tools: `status`, `preflight`, `drc`, `netlist`,
 * `render` and the review-side `review-official-evidence`, as argv and a `--json`
 * file only.
 *
 * The adapter behind them (`boardwise lceda …`) is already closed and read-only:
 * it probes an **explicitly named** official installation, verifies one
 * explicitly named session against the expected project/page, and then reads one
 * fixed native DRC payload, the focused schematic's fixed Protel2 netlist text,
 * or one native schematic PNG written to a new local file. Every judgement in
 * that chain — whether the runtime is verified, whether the identity coverage is
 * complete, what the native DRC payload says, what the netlist text contains,
 * whether the render path is usable and whether the PNG was written and verified
 * — is the Python adapter's. This module adds no second reader:
 *
 * - `cli` is required on all three tools and is never discovered, defaulted or
 *   inferred from PATH; `session` / `project` / `page` are required wherever the
 *   adapter requires them, so no tool can fall back to "the focused window" or
 *   "the only session in the list";
 * - identity strings are forwarded **verbatim** (an outer trim would mint an
 *   identity the adapter refuses), and blank/option-like values are refused
 *   before the spawn;
 * - `pageType` selects the adapter's fixed command (`schematic` vs `pcb`) on
 *   `preflight`/`drc`; the PCB-only `mode` and `includeGroups` are checked for
 *   the one combination the adapter allows (`includeGroups` only with
 *   `mode=get-fresh`), so a malformed call is a tool error rather than an
 *   argparse exit this tool would have to read as an answer. `netlist` has no
 *   `pageType`: its command is fixed to `netlist schematic` and its format to
 *   Protel2 by the adapter. `render` has no `pageType`, `format` or resolution
 *   either — `render schematic` is one fixed native read — and its only local
 *   path (`out`) is forwarded verbatim: the adapter, never this module, decides
 *   whether that path is usable and writes and verifies the PNG;
 * - the answer is read from the `--json` file through {@link runStructuredCli},
 *   with the adapter's own exit contract: 0 and 3 are **answers** (3 = the
 *   evidence could not be stated/completed), 2 is an error. A missing file,
 *   broken JSON, a non-object root or an unexpected exit is loud — stdout is
 *   never a fallback, and no stale or partial document is returned.
 *
 * Nothing here re-computes `runtimeVerified` or `coverage.complete`, turns
 * `state=failed` / a violation array into a pass or a fail, merges the local
 * bridge, runs an offline review, or emits a boardwise verdict. An exit 0 means
 * "the native evidence was read completely", never "the board is clean"; the
 * model reads the payload and the CLI's own fields.
 *
 * Budgets: the adapter's inner reads are bounded (doctor/session-list 10s each;
 * preflight, native DRC and netlist 60s each), and every outer deadline below is
 * larger than the inner work it wraps — a tool timeout must never be what cuts a
 * run the adapter itself would have answered.
 */
import type { Context } from '@deepseek-ai/cordis';
/**
 * Register the six official CLI tools after the netlist query doors.
 *
 * They read no projection and write no design, so they do not wait for the
 * finalize/stage/datasheet handles — they are published in the same synchronous
 * pass as the other read-only tools.
 */
export declare function registerLcedaTools(ctx: Context): void;
