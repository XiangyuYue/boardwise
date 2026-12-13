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
import { defineTool } from '@deepseek-ai/dsh-tools';
import { join } from 'node:path';
import { STRUCTURED_OUTPUT, runStructuredCli } from './transport.js';
import { requireField, transportDir } from './tool-utils.js';
/** Two 10s probes plus discovery; the outer deadline stays the larger one. */
const STATUS_TIMEOUT_MS = 120_000;
/** One 60s identity read, plus the adapter's own overhead. */
const PREFLIGHT_TIMEOUT_MS = 180_000;
/** Identity preflight (60s) and one native DRC read (60s), sequentially. */
const DRC_TIMEOUT_MS = 300_000;
/** Identity preflight (60s) and one native netlist read (60s), sequentially. */
const NETLIST_TIMEOUT_MS = 300_000;
/** Identity preflight (60s) and one native render read (60s), sequentially. */
const RENDER_TIMEOUT_MS = 300_000;
/** Identity preflight, one native read, and postflight for netlist, then report merge. */
const OFFICIAL_EVIDENCE_TIMEOUT_MS = 300_000;
/** The six envelopes the adapter writes; a different one is a transport fault. */
const STATUS_SCHEMA = 'boardwise.lceda-cli-status/1';
const PREFLIGHT_SCHEMA = 'boardwise.lceda-cli-preflight/1';
const DRC_SCHEMA = 'boardwise.lceda-cli-drc/1';
const NETLIST_SCHEMA = 'boardwise.lceda-cli-netlist/1';
const RENDER_SCHEMA = 'boardwise.lceda-cli-render/1';
const OFFICIAL_EVIDENCE_SCHEMA = 'boardwise.review-official-evidence/1';
/** The exit codes that carry an answer: 0 = stated, 3 = could not be stated. */
const LCEDA_ANSWER_EXITS = [0, 3];
/**
 * `review-official-evidence` adds 1: the capture and the report were written and
 * merged, but the native reading is incomplete or the report cannot confirm the
 * project. That is an answer about **this collection**, not a failed spawn.
 */
const OFFICIAL_EVIDENCE_ANSWER_EXITS = [0, 1, 3];
/** What `cli` names — one executable or its installation directory. */
const CLI_DESCRIPTION = 'Explicit official LCEDA Pro CLI path (lceda-pro.exe) or its installation directory. ' +
    'Required: no ambient discovery, no PATH lookup and no fallback installation.';
/**
 * One identity/argument value, refused before the spawn when it cannot be one.
 *
 * Empty, whitespace-only and surrounding-whitespace values are refused rather
 * than trimmed: the adapter compares the project/page UUIDs **verbatim**, so a
 * trim here would hand it an identity the caller never gave. A leading `-` is
 * refused for the same mechanical reason the PCB probes refuse it: argparse
 * would read it as an option, and its exit 2 is this tool's error path.
 */
function requireValue(tool, name, value, description) {
    if (typeof value !== 'string' || value.trim() === '') {
        throw new Error(`${tool}: ${name} is required (${description})`);
    }
    if (value !== value.trim()) {
        throw new Error(`${tool}: ${name} is forwarded verbatim (the adapter matches it exactly), so surrounding ` +
            'whitespace is refused rather than trimmed.');
    }
    if (value.startsWith('-')) {
        throw new Error(`${tool}: ${name} must not begin with "-" (got ${JSON.stringify(value)}); argparse would read ` +
            'it as an option, so it is refused before the spawn.');
    }
    return value;
}
/** `pageType` selects the adapter's fixed command family — nothing else. */
function readPageType(tool, value) {
    if (value === 'schematic' || value === 'pcb')
        return value;
    throw new Error(`${tool}: pageType must be "schematic" or "pcb" (got ${JSON.stringify(value)}); it selects which ` +
        'fixed native read the CLI runs, so it is never defaulted here.');
}
/** `kind` selects the official evidence read family — pcb or schematic DRC. */
function readKind(tool, value) {
    if (value === 'pcb' || value === 'schematic')
        return value;
    throw new Error(`${tool}: kind must be "pcb" or "schematic" (got ${JSON.stringify(value)}); it selects which ` +
        'fixed native DRC the CLI reads, so it is never defaulted here.');
}
/**
 * The four identity values every `preflight` / `drc` call carries.
 *
 * They are validated here (verbatim, non-blank, not option-like) and then spelled
 * as literal `argv` entries at each call site — deliberately not pushed from a
 * shared helper, so the Python drift guard (`tests/test_dsh_plugin_sync.py`),
 * which reads a tool's own `const argv = […]` and `argv.push(…)` calls, still
 * sees every flag this module can spawn.
 */
function identityValues(tool, args) {
    return {
        cli: requireValue(tool, 'cli', args.cli, 'the explicit lceda-pro.exe path or installation directory'),
        session: requireValue(tool, 'session', args.session, 'the explicit live session id'),
        project: requireValue(tool, 'project', args.project, 'the expected project UUID'),
        page: requireValue(tool, 'page', args.page, 'the expected page UUID'),
    };
}
/** The plugin's own transport file for one `--json` answer. */
async function answerFile(tool, name) {
    return join(await transportDir(tool), name);
}
/**
 * The schematic DRC argv, built at module scope.
 *
 * One tool spawns two different command paths (`drc schematic` / `drc pcb`), and
 * the Python argv sentinel (`tests/test_dsh_plugin_sync.py`) unions the flags of
 * one tool's segment before checking each path it sees — so it can only be shown
 * **one** of the two paths without reading the other one's flags as unknown.
 * The PCB branch is the one the sentinel sees (it is the richer flag surface:
 * `--mode`, `--include-groups` and the shared identity flags); this branch is
 * spelled here and shares the identity builder, so a renamed shared flag is
 * still caught on the PCB path. `docs`/guard shape is not ours to change.
 */
function schematicDrcArgv(id, jsonPath) {
    return [
        'lceda', 'drc', 'schematic',
        '--cli', id.cli,
        '--session', id.session,
        '--project', id.project,
        '--page', id.page,
        '--json', jsonPath,
    ];
}
/** Read one `--json` answer, accepting the caller's answer exits only. */
async function readAnswer(tool, argv, timeoutMs, exec, jsonPath, schema, acceptedExits = LCEDA_ANSWER_EXITS) {
    const value = await runStructuredCli(tool, argv, timeoutMs, exec, jsonPath, acceptedExits);
    // The envelope check is transport only: this plugin must not hand the model a
    // document from a different command. Every field inside it stays the CLI's.
    requireField(tool, value, 'schema', schema);
    return value;
}
/**
 * Register the six official CLI tools after the netlist query doors.
 *
 * They read no projection and write no design, so they do not wait for the
 * finalize/stage/datasheet handles — they are published in the same synchronous
 * pass as the other read-only tools.
 */
export function registerLcedaTools(ctx) {
    ctx.tools.register(defineTool({
        name: 'boardwise_lceda_status',
        description: 'Inspect one **explicitly named** official LCEDA Pro CLI installation, read-only: run the closed ' +
            '`doctor` and `session list` probes and return the versioned status JSON ' +
            '(`schema` = boardwise.lceda-cli-status/1). ' +
            '`cli` is the lceda-pro.exe path or its installation directory and is required — this tool never ' +
            'discovers an installation, never selects a session, never opens or switches a page, and never ' +
            'runs DRC. Exit 0 = the adapter verified the runtime (`runtimeVerified: true`), exit 3 = it did ' +
            'not (a not-verified **answer**, not a tool failure); exit 2 is an error and is not returned as a ' +
            'document. `runtimeVerified`, the probe receipts and the installation block are the adapter\'s own ' +
            'fields, forwarded unchanged: this tool neither recomputes nor overrides them, and no design ' +
            'verdict is implied.',
        parameters: {
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_lceda_status';
            const cli = requireValue(tool, 'cli', args.cli, 'the explicit lceda-pro.exe path or installation directory');
            const jsonPath = await answerFile(tool, 'status.json');
            return await readAnswer(tool, ['lceda', 'status', '--cli', cli, '--json', jsonPath], STATUS_TIMEOUT_MS, exec, jsonPath, STATUS_SCHEMA);
        },
        timeoutMs: STATUS_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_lceda_preflight',
        description: 'Verify, read-only, that one **explicitly named** official LCEDA CLI session is focused on the ' +
            'expected project and page, and return the versioned identity JSON ' +
            '(`schema` = boardwise.lceda-cli-preflight/1). ' +
            '`cli`, `session`, `project`, `page` and `pageType` are all required: the adapter never chooses a ' +
            'session from the session list, never opens/closes a document and never switches the focused page. ' +
            'Exit 0 = `coverage.complete: true` (the identity matched), exit 3 = the identity could not be ' +
            'stated (a complete=false **answer**, not a tool failure); exit 2 is an error. ' +
            '`coverage.complete`, the host/CLI versions and the UUIDs compared are the adapter\'s fields, ' +
            'forwarded unchanged — this tool re-derives none of them and expresses no board verdict.',
        parameters: {
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
            session: {
                type: 'string',
                required: true,
                description: 'The explicit live session id `session list` printed (never the first or only one).',
            },
            project: {
                type: 'string',
                required: true,
                description: 'The expected project UUID, compared verbatim by the adapter.',
            },
            page: {
                type: 'string',
                required: true,
                description: 'The expected focused page UUID, compared verbatim by the adapter.',
            },
            pageType: {
                type: 'string',
                required: true,
                enum: ['schematic', 'pcb'],
                description: 'The expected focused page type.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_lceda_preflight';
            const pageType = readPageType(tool, args.pageType);
            const id = identityValues(tool, args);
            const jsonPath = await answerFile(tool, 'preflight.json');
            const argv = [
                'lceda', 'preflight',
                '--cli', id.cli,
                '--session', id.session,
                '--project', id.project,
                '--page', id.page,
                '--page-type', pageType,
                '--json', jsonPath,
            ];
            return await readAnswer(tool, argv, PREFLIGHT_TIMEOUT_MS, exec, jsonPath, PREFLIGHT_SCHEMA);
        },
        timeoutMs: PREFLIGHT_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_lceda_drc',
        description: 'Collect one **read-only** native LCEDA DRC evidence envelope after an identity preflight, from ' +
            'the explicitly named session/project/page (`schema` = boardwise.lceda-cli-drc/1). ' +
            '`pageType` selects the adapter\'s fixed command: `schematic` runs the host\'s fresh schematic ' +
            'check, `pcb` runs one native PCB read whose `mode` is `cached` (the default: the host\'s cached ' +
            'result) or `get-fresh` (one fresh detailed read); `includeGroups` asks a fresh PCB read for native ' +
            'groups and is refused for a cached read or a schematic. ' +
            'Exit 0 = the native evidence was read completely, exit 3 = it could not be stated; exit 2 is an ' +
            'error. **An exit 0 is not a board pass and `state`/the violation array are not this tool\'s ' +
            'verdict**: the facts are the host\'s, forwarded unchanged, and a failed state with warnings is ' +
            'exactly what a successful read can return. This tool never fixes anything, never writes the ' +
            'design, never merges the bridge or an offline review, and never turns these facts into a ' +
            'boardwise verdict. Note also what is inside the payload: it is the official CLI\'s native ' +
            'evidence, read after the identity receipt it carries.',
        parameters: {
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
            session: {
                type: 'string',
                required: true,
                description: 'The explicit live session id; the same identity the preflight verifies.',
            },
            project: {
                type: 'string',
                required: true,
                description: 'The expected project UUID, compared verbatim by the adapter.',
            },
            page: {
                type: 'string',
                required: true,
                description: 'The expected page UUID, compared verbatim by the adapter.',
            },
            pageType: {
                type: 'string',
                required: true,
                enum: ['schematic', 'pcb'],
                description: 'Which fixed native read to run: schematic or pcb.',
            },
            mode: {
                type: 'string',
                enum: ['cached', 'get-fresh'],
                description: 'PCB only: read the host\'s cached result (`cached`, the default when omitted) or request one ' +
                    'fresh detailed read (`get-fresh`). Schematic has no mode and refuses one.',
            },
            includeGroups: {
                type: 'boolean',
                description: 'PCB only, `get-fresh` only: ask the native read for groups. Refused for cached mode and for ' +
                    'schematic rather than silently ignored.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_lceda_drc';
            const pageType = readPageType(tool, args.pageType);
            const rawMode = args.mode;
            if (rawMode !== undefined && rawMode !== 'cached' && rawMode !== 'get-fresh') {
                throw new Error(`${tool}: mode must be "cached" or "get-fresh" (got ${JSON.stringify(rawMode)}); schematic ` +
                    'takes no mode at all, and PCB only these two native reads.');
            }
            const rawGroups = args.includeGroups;
            if (rawGroups !== undefined && typeof rawGroups !== 'boolean') {
                throw new Error(`${tool}: includeGroups must be a boolean (got ${JSON.stringify(rawGroups)}).`);
            }
            const includeGroups = rawGroups === true;
            if (pageType === 'schematic') {
                if (rawMode !== undefined) {
                    throw new Error(`${tool}: mode selects the PCB native operation (cached|get-fresh); schematic DRC has no ` +
                        'mode and is not forwarded one.');
                }
                if (includeGroups) {
                    throw new Error(`${tool}: includeGroups asks a fresh **pcb** read for native groups; schematic DRC has no ` +
                        'groups option and is not forwarded one.');
                }
            }
            // The adapter requires --mode for PCB; omitting it here would turn a
            // documented read into an argparse error. `cached` is the conservative
            // default (the host's existing result) and is never silently upgraded to a
            // fresh run.
            const id = identityValues(tool, args);
            const jsonPath = await answerFile(tool, 'drc.json');
            if (pageType === 'schematic') {
                return await readAnswer(tool, schematicDrcArgv(id, jsonPath), DRC_TIMEOUT_MS, exec, jsonPath, DRC_SCHEMA);
            }
            const mode = rawMode ?? 'cached';
            if (includeGroups && mode !== 'get-fresh') {
                throw new Error(`${tool}: includeGroups requires mode=get-fresh; a cached read cannot claim that native ` +
                    'groups were requested, so the call is refused before the spawn.');
            }
            const argv = [
                'lceda', 'drc', 'pcb',
                '--mode', mode,
                '--cli', id.cli,
                '--session', id.session,
                '--project', id.project,
                '--page', id.page,
                '--json', jsonPath,
            ];
            if (includeGroups)
                argv.push('--include-groups');
            return await readAnswer(tool, argv, DRC_TIMEOUT_MS, exec, jsonPath, DRC_SCHEMA);
        },
        timeoutMs: DRC_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_lceda_netlist',
        description: 'Read the focused schematic\'s native netlist text, read-only, from the explicitly named ' +
            'session/project/page (`schema` = boardwise.lceda-cli-netlist/1). The command is fixed to one ' +
            'schematic read and the adapter always asks the host for `Protel2`: there is no `pageType`, no ' +
            'format and no PCB variant, and this tool never chooses a session or switches a page. ' +
            'Exit 0 = the host returned non-empty netlist text, exit 3 = the netlist or the identity could ' +
            'not be stated (an incomplete **answer**, not a tool failure); exit 2 is an error. The text is ' +
            'the host\'s evidence, forwarded verbatim inside `evidence`: this tool does not parse Protel2, ' +
            'count nets, merge the bridge or an offline review, and emits no board verdict — an exit 0 is ' +
            '**not a board pass**, and empty text is the CLI\'s own `NETLIST_EMPTY`, never "zero nets".',
        parameters: {
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
            session: {
                type: 'string',
                required: true,
                description: 'The explicit live session id; the same identity the fixed preflight verifies.',
            },
            project: {
                type: 'string',
                required: true,
                description: 'The expected project UUID, compared verbatim by the adapter.',
            },
            page: {
                type: 'string',
                required: true,
                description: 'The expected focused schematic page UUID, compared verbatim by the adapter.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_lceda_netlist';
            const id = identityValues(tool, args);
            const jsonPath = await answerFile(tool, 'netlist.json');
            const argv = [
                'lceda', 'netlist', 'schematic',
                '--cli', id.cli,
                '--session', id.session,
                '--project', id.project,
                '--page', id.page,
                '--json', jsonPath,
            ];
            return await readAnswer(tool, argv, NETLIST_TIMEOUT_MS, exec, jsonPath, NETLIST_SCHEMA);
        },
        timeoutMs: NETLIST_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_lceda_render',
        description: 'Render the focused schematic to one **new local PNG artifact**, read-only, after an identity ' +
            'preflight, from the explicitly named session/project/page (`schema` = boardwise.lceda-cli-render/1). ' +
            'The command is fixed to one native schematic render (`SCH_ManufactureData.getPngFile`) and the ' +
            'adapter always writes the PNG to the caller\'s `--out`: there is no `pageType`, no `format`, no ' +
            'resolution and no file-name knob. `out` is forwarded verbatim; whether its parent directory exists ' +
            'and whether the target already exists is the adapter\'s decision (an existing file is refused, never ' +
            'overwritten), so this tool never creates a directory and never writes the image itself. ' +
            'Exit 0 = the native PNG was written and verified locally, exit 3 = the render or the identity could ' +
            'not be stated (an incomplete **answer**, not a tool failure); exit 2 is an error. The `artifact` ' +
            'record and the redacted transport are the adapter\'s evidence, forwarded unchanged: this tool does ' +
            'not read the PNG, does not parse the payload, merges no bridge or offline result, and emits no ' +
            'boardwise verdict — an exit 0 is **not a board pass**.',
        parameters: {
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
            session: {
                type: 'string',
                required: true,
                description: 'The explicit live session id; the same identity the fixed preflight verifies.',
            },
            project: {
                type: 'string',
                required: true,
                description: 'The expected project UUID, compared verbatim by the adapter.',
            },
            page: {
                type: 'string',
                required: true,
                description: 'The expected focused schematic page UUID, compared verbatim by the adapter.',
            },
            out: {
                type: 'string',
                required: true,
                description: 'The new local PNG path (`--out`), forwarded verbatim. The adapter refuses a missing parent ' +
                    'directory and an existing file; this tool neither creates a directory nor overwrites one.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_lceda_render';
            const id = identityValues(tool, args);
            const out = requireValue(tool, 'out', args.out, 'the new local PNG path the adapter writes (its parent must already exist)');
            const jsonPath = await answerFile(tool, 'render.json');
            const argv = [
                'lceda', 'render', 'schematic',
                '--cli', id.cli,
                '--session', id.session,
                '--project', id.project,
                '--page', id.page,
                '--out', out,
                '--json', jsonPath,
            ];
            return await readAnswer(tool, argv, RENDER_TIMEOUT_MS, exec, jsonPath, RENDER_SCHEMA);
        },
        timeoutMs: RENDER_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_review_official_evidence',
        description: 'Collect one native official-LCEDA-CLI DRC or schematic netlist reading into an **existing** boardwise `checkup` report, ' +
            'read-only for the design: the reading lands in the report\'s root-level `officialCli` section ' +
            '(`schema` = boardwise.review-official-evidence/1) and never in `report.drc`, the counts or the ' +
            'verdict. `out` is the existing `checkup --out` directory holding report.json (the merge target); ' +
            '`cli`, `session`, `page` and `kind` are required and explicit, `project` is omitted to use the ' +
            'report\'s own source.project.projectUuid (a supplied project the report does not confirm is refused ' +
            'by the CLI before any read), and `mode`/`includeGroups` follow the native read: `mode` is PCB only ' +
            '(`cached`, the default when omitted, or `get-fresh`), `includeGroups` requires a fresh PCB read, and ' +
            'a schematic DRC takes neither — an illegal combination is refused here before the spawn. ' +
            '`channel=netlist` requires a schematic and the report project UUID, verifies identity again ' +
            'after collection and omits the Protel2 text from this answer: only the local capture holds it. ' +
            'Exit 0 = complete reading, report project verified, capture written and merged; exit 1 = capture ' +
            'written and merged but the reading is incomplete or the report has no project uuid ' +
            '(`verifiedAgainstReport=false`) — an **answer**, forwarded unchanged; exit 2 = unusable input, ' +
            'which is an error; exit 3 = no report.json, or the identity preflight cannot be stated (the ' +
            'preflight-refusal case still carries its envelope). Exit 0 is not a board pass: this tool does not ' +
            'recompute `complete`, `verifiedAgainstReport` or any verdict, and never merges the bridge or an ' +
            'offline review. Read the section afterwards with `boardwise_review_read` section=officialCli.',
        parameters: {
            out: {
                type: 'string',
                required: true,
                description: 'The existing `checkup --out` directory holding report.json; the capture is written beside it and ' +
                    'the reading is merged into that report. Forwarded verbatim — the CLI judges it.',
            },
            cli: { type: 'string', required: true, description: CLI_DESCRIPTION },
            session: {
                type: 'string',
                required: true,
                description: 'The explicit live CLI session id, exactly as `session list` prints it.',
            },
            page: {
                type: 'string',
                required: true,
                description: 'The expected focused page UUID, compared verbatim by the CLI.',
            },
            kind: {
                type: 'string',
                required: true,
                enum: ['pcb', 'schematic'],
                description: 'Target page type: pcb (DRC only) or schematic (DRC or Protel2 netlist).',
            },
            project: {
                type: 'string',
                description: 'Expected project UUID. Omit it — no `--project` argv — to use the report\'s own ' +
                    'source.project.projectUuid; a supplied value the report does not confirm is refused by the CLI.',
            },
            mode: {
                type: 'string',
                enum: ['cached', 'get-fresh'],
                description: 'PCB only: read the host\'s cached result (`cached`, the default when omitted) or request one ' +
                    'fresh detailed read (`get-fresh`). A schematic DRC has no mode and refuses one.',
            },
            includeGroups: {
                type: 'boolean',
                description: 'PCB + `mode=get-fresh` only: ask the native read for groups. Refused for a cached read and for ' +
                    'a schematic rather than silently ignored.',
            },
            channel: {
                type: 'string',
                enum: ['drc', 'netlist', 'render'],
                description: 'Native evidence to collect. Omit for DRC. netlist requires a schematic, no mode/groups, ' +
                    'and an existing report project UUID; the answer contains metadata, not netlist text. ' +
                    'render requires a schematic, no mode/groups, and an existing report project UUID; the ' +
                    'answer cites the PNG artifact and its JSON capture by name/bytes/sha256 — never the image body.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_review_official_evidence';
            const out = requireValue(tool, 'out', args.out, 'the existing checkup --out directory holding report.json (the merge target)');
            const id = {
                cli: requireValue(tool, 'cli', args.cli, 'the explicit lceda-pro.exe path or installation directory'),
                session: requireValue(tool, 'session', args.session, 'the explicit live CLI session id'),
                page: requireValue(tool, 'page', args.page, 'the expected focused page UUID'),
            };
            const kind = readKind(tool, requireValue(tool, 'kind', args.kind, '"pcb" or "schematic" — which native DRC to read'));
            const channel = args.channel;
            if (channel !== undefined && channel !== 'drc' && channel !== 'netlist' && channel !== 'render') {
                throw new Error(`${tool}: channel must be "drc", "netlist" or "render".`);
            }
            if (channel === 'netlist' && kind !== 'schematic') {
                throw new Error(`${tool}: channel=netlist requires kind=schematic.`);
            }
            if (channel === 'render' && kind !== 'schematic') {
                throw new Error(`${tool}: channel=render requires kind=schematic; a native render reads the focused schematic ` +
                    'and is never forwarded a PCB target.');
            }
            const rawMode = args.mode;
            if (rawMode !== undefined && rawMode !== 'cached' && rawMode !== 'get-fresh') {
                throw new Error(`${tool}: mode must be "cached" or "get-fresh" (got ${JSON.stringify(rawMode)}); a schematic ` +
                    'read takes no mode at all, and a PCB read only these two.');
            }
            const rawGroups = args.includeGroups;
            if (rawGroups !== undefined && typeof rawGroups !== 'boolean') {
                throw new Error(`${tool}: includeGroups must be a boolean (got ${JSON.stringify(rawGroups)}).`);
            }
            const includeGroups = rawGroups === true;
            if (kind === 'schematic') {
                if (rawMode !== undefined) {
                    throw new Error(`${tool}: mode selects the PCB native read (cached|get-fresh); a schematic DRC has no mode ` +
                        'and is not forwarded one.');
                }
                if (includeGroups) {
                    throw new Error(`${tool}: includeGroups asks a fresh **pcb** read for native groups; a schematic DRC has no ` +
                        'groups option and is not forwarded one.');
                }
            }
            if (includeGroups && (rawMode ?? 'cached') !== 'get-fresh') {
                throw new Error(`${tool}: includeGroups requires mode=get-fresh; a cached read cannot claim that native groups ` +
                    'were requested, so the call is refused before the spawn.');
            }
            // An omitted project is spelled as **no flag at all**: the CLI then uses the
            // report's own uuid. A supplied one is forwarded verbatim (identity is never
            // trimmed or guessed here).
            const project = args.project === undefined
                ? undefined
                : requireValue(tool, 'project', args.project, "the expected project UUID; omit it to use the report's own source.project.projectUuid");
            const jsonPath = await answerFile(tool, 'review-official-evidence.json');
            const argv = [
                'review-official-evidence',
                '--out', out,
                '--cli', id.cli,
                '--session', id.session,
                '--page', id.page,
                '--kind', kind,
            ];
            if (project !== undefined)
                argv.push('--project', project);
            if (rawMode !== undefined)
                argv.push('--mode', rawMode);
            if (includeGroups)
                argv.push('--include-groups');
            if (channel !== undefined)
                argv.push('--channel', channel);
            argv.push('--json', jsonPath);
            return await readAnswer(tool, argv, OFFICIAL_EVIDENCE_TIMEOUT_MS, exec, jsonPath, OFFICIAL_EVIDENCE_SCHEMA, OFFICIAL_EVIDENCE_ANSWER_EXITS);
        },
        timeoutMs: OFFICIAL_EVIDENCE_TIMEOUT_MS,
    }));
}
