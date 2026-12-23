/** Review-owned boardwise tools: no review judgement is reimplemented in TS. */
import { defineTool } from '@deepseek-ai/dsh-tools';
import { mkdtemp, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { OUT_DIR_PREFIX } from './cli.js';
import { registerReviewFinalize } from './review-finalize.js';
import { STRUCTURED_OUTPUT, TEXT_OUTPUT, describeValue, executeCli, requireOut, runStructuredCli, text, } from './transport.js';
import { ensureDirectory, requireExistingFile, requireField, requireObjectField, requirePresentField, stringList, transportDir, } from './tool-utils.js';
const CHECKUP_TIMEOUT_MS = 600_000;
const REVIEW_READ_TIMEOUT_MS = 120_000;
const REVIEW_EVIDENCE_TIMEOUT_MS = 600_000;
const TRIAGE_BATCH_TIMEOUT_MS = 120_000;
const REVIEW_READ_SCHEMA = 'boardwise.review-read/1';
/** The CLI's own `--min-severity` choices; the ranking itself is Python's. */
const MIN_SEVERITIES = ['INFO', 'WARN', 'ERROR'];
const REVIEW_READ_SECTIONS = [
    'verdict',
    'findings',
    'crossView',
    'coverage',
    'officialCli',
    'artifacts',
    'netlist',
    'warningDispositionSummary',
];
const TRIAGE_BATCH_SCHEMA = 'boardwise.triage-batch/1';
const TRIAGE_BATCH_RESULT_SCHEMA = 'boardwise.triage-batch-result/1';
const REVIEW_READ_COMPACT_DEFAULT_LIMIT = 20;
const REVIEW_READ_COMPACT_MAX_LIMIT = 200;
function isObject(value) {
    return value !== null && typeof value === 'object' && !Array.isArray(value);
}
function truncate(value, max) {
    return value.length <= max ? value : `${value.slice(0, max - 1)}…`;
}
function isNonPositive(entry) {
    if (entry['ok'] === false || entry['complete'] === false)
        return true;
    const status = entry['status'];
    if (typeof status !== 'string')
        return false;
    return !['ok', 'complete', 'passed', 'pass', 'present', 'available', 'verified', 'success', 'ready'].includes(status.toLowerCase());
}
function anomalyOf(path, entry) {
    const out = { path };
    for (const key of ['status', 'ok', 'complete']) {
        if (entry[key] !== undefined)
            out[key] = entry[key];
    }
    for (const key of ['reason', 'message', 'detail', 'error']) {
        if (typeof entry[key] === 'string') {
            out.reason = truncate(entry[key], 240);
            break;
        }
    }
    return out;
}
function collectAnomalies(value, path, out, depth = 0) {
    if (out.length >= 2000 || depth > 8)
        return;
    if (Array.isArray(value)) {
        value.forEach((entry, index) => {
            const p = `${path}[${index}]`;
            if (isObject(entry)) {
                if (isNonPositive(entry))
                    out.push(anomalyOf(p, entry));
                else
                    collectAnomalies(entry, p, out, depth + 1);
            }
        });
        return;
    }
    if (!isObject(value))
        return;
    for (const [key, entry] of Object.entries(value)) {
        const p = path === '' ? key : `${path}.${key}`;
        if (isObject(entry)) {
            if (isNonPositive(entry))
                out.push(anomalyOf(p, entry));
            else
                collectAnomalies(entry, p, out, depth + 1);
        }
        else if (Array.isArray(entry)) {
            collectAnomalies(entry, p, out, depth + 1);
        }
    }
}
function compactCoverage(payload, limit, offset) {
    if (!isObject(payload))
        return payload;
    const counts = {};
    for (const [key, value] of Object.entries(payload)) {
        if (Array.isArray(value))
            counts[key] = { count: value.length };
        else if (isObject(value))
            counts[key] = { keys: Object.keys(value).length };
        else
            counts[key] = value;
    }
    const anomalies = [];
    collectAnomalies(payload, '', anomalies);
    const slice = anomalies.slice(offset, offset + limit);
    const nextOffset = offset + slice.length < anomalies.length ? offset + slice.length : null;
    return {
        status: payload['status'] ?? null,
        verdict: payload['verdict'] ?? null,
        missingSections: payload['missingSections'] ?? [],
        counts,
        anomalies: {
            total: anomalies.length,
            offset,
            limit,
            hasMore: nextOffset !== null,
            nextOffset,
            items: slice,
        },
    };
}
function compactFinding(row) {
    if (!isObject(row))
        return row;
    const out = {};
    for (const key of ['rule_id', 'severity', 'board']) {
        if (row[key] !== undefined)
            out[key] = row[key];
    }
    const message = row['message'];
    if (typeof message === 'string')
        out['message'] = truncate(message, 320);
    else if (message !== undefined)
        out['message'] = message;
    const targetKey = /(target|ref|designator|component|net|pin|page|location|subject|where|node|symbol|uid|sheet)/i;
    for (const [key, value] of Object.entries(row)) {
        if (key in out || key === 'message' || !targetKey.test(key) || value === undefined)
            continue;
        if (typeof value === 'string')
            out[key] = truncate(value, 200);
        else if (typeof value === 'number' || typeof value === 'boolean' || value === null)
            out[key] = value;
        else if (Array.isArray(value) && value.length <= 64) {
            const small = value.every(entry => entry === null || ['string', 'number', 'boolean'].includes(typeof entry));
            if (small)
                out[key] = value;
            else {
                const encoded = JSON.stringify(value);
                if (encoded !== undefined && encoded.length <= 600)
                    out[key] = value;
            }
        }
        else {
            const encoded = JSON.stringify(value);
            if (encoded !== undefined && encoded.length <= 600)
                out[key] = value;
        }
    }
    return out;
}
function compactFindings(payload, limit, offset) {
    if (!isObject(payload))
        return payload;
    const findings = Array.isArray(payload['findings']) ? payload['findings'] : [];
    const slice = findings.slice(offset, offset + limit);
    const nextOffset = offset + slice.length < findings.length ? offset + slice.length : null;
    const filter = payload['filter'];
    return {
        status: payload['status'] ?? null,
        filter: isObject(filter) ? filter : null,
        warningCounts: {
            total: findings.length,
            warningsPendingTriage: payload['warningsPendingTriage'] ?? null,
            warningsNeedsManual: payload['warningsNeedsManual'] ?? null,
        },
        findings: {
            total: findings.length,
            offset,
            limit,
            hasMore: nextOffset !== null,
            nextOffset,
            items: slice.map(compactFinding),
        },
    };
}
/**
 * A repeatable string option exactly as given. Nothing is trimmed and an empty
 * entry is kept, so `--board ""` reaches Python (which refuses it by name)
 * instead of silently becoming "no --board"; order and duplicates are kept.
 */
function verbatimList(tool, name, value) {
    if (value === undefined)
        return [];
    if (!Array.isArray(value)) {
        throw new Error(`${tool}: ${name} must be an array of strings; got ${describeValue(value)}.`);
    }
    return value.map((entry) => {
        if (typeof entry !== 'string') {
            throw new Error(`${tool}: every ${name} entry must be a string; got ${describeValue(entry)}.`);
        }
        return entry;
    });
}
/** Keep checkup first, ahead of the shared tools, for old registration order. */
export function registerReviewCheckup(ctx) {
    ctx.tools.register(defineTool({
        name: 'boardwise_checkup',
        description: 'Review one EasyEDA Pro design with boardwise and read the report that comes back. ' +
            'Designs are named exactly once: file= runs fully offline on an exported .epro2/.enet backup ' +
            '(no editor, no daemon), while project= or instance= reads the project open in the editor ' +
            'through the local bridge daemon — the live path only reads, it never edits. ' +
            'boardwise writes report.json, report.md, architecture.md and design-intent.md into an explicit `out` ' +
            '(the managed R3 stage gate refuses an omitted out; a fresh temp directory is only a partial-mount fallback) ' +
            'and this tool returns those paths, the CLI stdout and its exit code: 0 = a model was read and ' +
            'nothing is an ERROR, 1 = an ERROR was found, 2 = the input cannot be used, 3 = nothing may be stated ' +
            '(the online state cannot be read — usually several editor windows are connected, so name one with ' +
            'project=/instance= — or the report\'s completion.verdict is `incomplete`, i.e. the review did not see the ' +
            'whole board: an empty model, parts with no datasheet, no architecture skeleton, missing coverage). ' +
            'Exit 3 is never a pass; read completion.verdict for which of the two it is. ' +
            'HARD FLOW (701B): when the report\'s `needs_datasheet` is not empty, this review still depends on ' +
            'datasheets — before the final delivery (`boardwise_review_finalize` without a stage) you must run ' +
            '`boardwise_parts_hunt` with fromReport=<out>/report.json, and its latest hunt-report.json must ' +
            'either close every part or carry a declared attempt (search-unresolved / read-unresolved) for it. ' +
            'Staged checkpoints (stage=initial|partial) are never blocked. ' +
            '`board` (repeatable), `timings` and `resume` are passed through unchanged: `board` and `resume` support ' +
            'only the offline `file` path and the live project-file tier — the live per-page and netlist tiers are ' +
            'refused by name — while `timings` only adds stage lines to stderr and an additive `timing` section. ' +
            'A timeout longer than 10 minutes means the plugin gave up on it.',
        parameters: {
            file: {
                type: 'string',
                description: 'Path to an exported .epro2 / .enet backup to review offline. Exclusive with project/instance.',
            },
            project: {
                type: 'string',
                description: 'Editor window to read live, by project name or uuid. Needed when several windows are connected ' +
                    'and the focus is ambiguous.',
            },
            instance: {
                type: 'string',
                description: 'The same choice spelled as the window key `bridge status` prints — for a window that cannot name ' +
                    'a project yet. Exclusive with file.',
            },
            board: {
                type: 'array',
                items: { type: 'string' },
                description: 'Review just these boards, by container-declared BOARD uuid, matched verbatim (a title, page uuid or ' +
                    'position is not an address). Repeatable: the order is kept as given and each value becomes one ' +
                    '`--board`, forwarded exactly as given — no trimming and no dropped empty entry; an empty or unknown ' +
                    'value is refused by Python. Supported offline (`file`) and on the live project-file tier; the live ' +
                    'per-page and netlist tiers are refused by name. An explicit scope always leaves the project incomplete ' +
                    '(only those boards were read), so read completion.verdict — Python owns the scope and the refusal.',
            },
            out: {
                type: 'string',
                description: `Directory for report.json / report.md / architecture.md / design-intent.md (created if missing). ` +
                    `Required by the managed R3 stage gate so the review can be checkpointed. Only a partial mount without ` +
                    `that gate falls back to a fresh temp directory with the prefix "${OUT_DIR_PREFIX}".`,
            },
            timings: {
                type: 'boolean',
                description: 'Opt-in per-stage timing, off by default. `true` adds `--timings`, so the CLI writes one JSON line ' +
                    'per stage to stderr and an additive `timing` section to report.json (a stage that did not run is ' +
                    '`skipped`, a failed one `error`). `false` or omitted adds nothing and leaves report.json, the ' +
                    'console and the exit code exactly as before.',
            },
            resume: {
                type: 'string',
                description: 'Continue an interrupted review from the partial left by an aborted run in the same `out`: the ' +
                    '32-hex runId printed at the interrupt, passed exactly as given (a non-empty value adds `--resume`; ' +
                    'omitted or exactly empty adds nothing, and neither is trimmed). Only the offline `file` path and the ' +
                    'live project-file tier support it; the live per-page and netlist tiers, and a live call with no ' +
                    'matching partial, are refused by name without contacting the daemon. Python owns every check — this ' +
                    'tool only passes the value on.',
            },
        },
        output: TEXT_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_checkup';
            const file = text(args.file);
            const project = text(args.project);
            const instance = text(args.instance);
            const named = [file, project, instance].filter(value => value !== '').length;
            if (named !== 1) {
                throw new Error(`${tool}: name exactly one design — file (an exported .epro2/.enet, offline) or project/instance ` +
                    `(the project open in the editor). Got ${named} of the three; boardwise never guesses which window to read.`);
            }
            if (file !== '')
                requireExistingFile(tool, file);
            const outDir = text(args.out) !== '' ? text(args.out) : await mkdtemp(join(tmpdir(), OUT_DIR_PREFIX));
            await ensureDirectory(tool, outDir);
            // `board` and `resume` are forwarded verbatim: no trimming, no dropped
            // value, no reordering. Python owns every BOARD-uuid and runId check, and
            // trimming here could turn an invalid value into a different valid one.
            const boards = verbatimList(tool, 'board', args.board);
            const resume = args.resume;
            if (resume !== undefined && typeof resume !== 'string') {
                throw new Error(`${tool}: resume must be a string; got ${describeValue(resume)}.`);
            }
            const argv = ['checkup'];
            if (file !== '')
                argv.push('--file', file);
            else if (project !== '')
                argv.push('--project', project);
            else
                argv.push('--instance', instance);
            for (const board of boards)
                argv.push('--board', board);
            argv.push('--out', outDir);
            if (args.timings === true)
                argv.push('--timings');
            if (typeof resume === 'string' && resume !== '')
                argv.push('--resume', resume);
            return await executeCli(tool, argv, CHECKUP_TIMEOUT_MS, exec, [
                { label: 'report.json', path: join(outDir, 'report.json') },
                { label: 'report.md', path: join(outDir, 'report.md') },
                { label: 'architecture.md', path: join(outDir, 'architecture.md') },
                // Generated and overwritten every run — the answer sheet, by contrast, is
                // `design-intent.md`: created once, then read-only (053 §2.2).
                { label: 'design-intent.md', path: join(outDir, 'design-intent.md') },
            ]);
        },
        timeoutMs: CHECKUP_TIMEOUT_MS,
    }));
}
/** Register review-read/evidence/triage/finalize in their historical order. */
export function registerReviewWorkflow(ctx) {
    ctx.tools.register(defineTool({
        name: 'boardwise_review_read',
        description: 'Read one section of an existing boardwise `checkup` report as structured JSON — the one supported ' +
            'answer to "what does the report say", instead of hand-written JSON parsing. `section` is one of ' +
            'verdict (report.conclusion, the only board-level answer), findings (findings + the triage ledger), ' +
            'crossView, coverage, officialCli (the report\'s official LCEDA CLI native DRC section, as merged by ' +
            'boardwise_review_official_evidence), artifacts (every cited file with exists/bytes/sha256 status) or ' +
            'netlist (the live capture\'s own netlist, only when its identity and liveSchematic are proven), or ' +
            'warningDispositionSummary (R2 triage-disposition disclosure summary; an old report without it is an explicit ' +
            'missing payload, never zero dispositions). ' +
            'The CLI writes the whole envelope `{schema: "boardwise.review-read/1", section, report: {path, schema}, ' +
            'payload}` to a private temp file via `--json`, and this tool returns that parsed object and renders it as ' +
            'complete pretty JSON. There is no `ok` field: a successful read is not a passed board, and the verdict ' +
            'stays `payload.conclusion`. Exit 0 = projected; 2 = unusable input/output path; 3 = no report.json. ' +
            'A non-zero exit, a missing/unreadable file or a wrong schema/section is an error — never a partial or ' +
            'stdout-derived answer (dsh truncates stdout at 32 KiB). ' +
            '`minSeverity` (INFO < WARN < ERROR) and `excludeRule` (repeatable rule id) are presentation filters for ' +
            '`section=findings` only: they hide rows in the returned payload without touching the report, the verdict ' +
            'or the triage ledger, and Python decides every match. Any other section, an illegal severity or an empty ' +
            'rule id is refused here before the CLI is spawned.' +
            ' `compact: true` is an optional LOCAL presentation mode for the already-parsed JSON (no new CLI flag): ' +
            'coverage returns per-subsection counts, non-positive ok/status anomalies and a limit/offset slice with ' +
            'total/hasMore/nextOffset; findings returns compact rows (rule_id, severity, board, truncated message and ' +
            'target refs) plus counts and the same pagination. Omitted/false with no limit/offset returns the exact ' +
            'same object as before. limit (default 20, max 200) and offset (default 0) require compact: true.',
        parameters: {
            out: {
                type: 'string',
                required: true,
                description: 'The `checkup --out` directory holding report.json. Read-only; nothing is written there.',
            },
            section: {
                type: 'string',
                required: true,
                enum: REVIEW_READ_SECTIONS,
                description: 'Which question to answer: verdict / findings / crossView / coverage / officialCli / artifacts / netlist / warningDispositionSummary.',
            },
            minSeverity: {
                type: 'string',
                enum: MIN_SEVERITIES,
                description: 'Optional `section=findings` presentation filter: hide rows ranked below this severity ' +
                    '(INFO < WARN < ERROR). A row with an unknown or missing severity is kept by Python and counted in ' +
                    '`payload.filter.unknownSeverityKept`, never hidden silently. Matched verbatim, with no trimming: an ' +
                    'explicit empty, blank or space-padded value is refused before spawn — omit minSeverity to leave the ' +
                    'findings unfiltered. Legal values only; used with any other section it is refused before spawn.',
            },
            excludeRule: {
                type: 'array',
                items: { type: 'string' },
                description: 'Optional `section=findings` presentation filter: hide rows whose `rule_id` equals one of these ids ' +
                    'verbatim (repeatable; order kept, each value becomes one `--exclude-rule`). An empty id is refused ' +
                    'before spawn. The report, the verdict and both triage counts are not touched.',
            },
            compact: {
                type: 'boolean',
                description: 'Optional local compaction (default false) applied to the parsed JSON result in this plugin; it never ' +
                    'adds a CLI flag. false/omitted without limit/offset leaves the returned object byte-for-byte the ' +
                    'historical envelope. true compacts section=coverage (counts + non-positive status anomalies + ' +
                    'paged samples) and section=findings (compact finding rows + counts + paging).',
            },
            limit: {
                type: 'number',
                description: 'Compact mode page size (default 20, integer 1..200). Only valid together with compact: true; ' +
                    'refused before spawn otherwise. Does not change the CLI argv.',
            },
            offset: {
                type: 'number',
                description: 'Compact mode zero-based slice offset (default 0, non-negative integer). Only valid together with ' +
                    'compact: true; refused before spawn otherwise. Does not change the CLI argv.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_review_read';
            const out = requireOut(tool, text(args.out));
            const section = text(args.section);
            const compact = args.compact === true;
            if (!compact && (args.limit !== undefined || args.offset !== undefined)) {
                throw new Error(`${tool}: limit / offset are compact-mode page arguments; pass compact: true (or omit both). ` +
                    'The CLI argv and the historical full result are unchanged when compact is omitted.');
            }
            let compactLimit = REVIEW_READ_COMPACT_DEFAULT_LIMIT;
            let compactOffset = 0;
            if (compact) {
                if (args.limit !== undefined) {
                    const value = args.limit;
                    if (typeof value !== 'number' ||
                        !Number.isInteger(value) ||
                        value < 1 ||
                        value > REVIEW_READ_COMPACT_MAX_LIMIT) {
                        throw new Error(`${tool}: compact limit must be an integer between 1 and ${REVIEW_READ_COMPACT_MAX_LIMIT}; ` +
                            `got ${describeValue(value)}.`);
                    }
                    compactLimit = value;
                }
                if (args.offset !== undefined) {
                    const value = args.offset;
                    if (typeof value !== 'number' || !Number.isInteger(value) || value < 0) {
                        throw new Error(`${tool}: compact offset must be a non-negative integer; got ${describeValue(value)}.`);
                    }
                    compactOffset = value;
                }
            }
            // An omitted minSeverity leaves the historical argv untouched. A value that
            // was actually given is matched verbatim: an explicit empty string, a blank
            // one, or one padded with spaces is refused before spawn instead of being
            // trimmed into something the caller did not ask for.
            const minSeverity = args.minSeverity;
            if (minSeverity !== undefined && !MIN_SEVERITIES.includes(minSeverity)) {
                throw new Error(`${tool}: minSeverity must be one of ${MIN_SEVERITIES.join(' / ')}; got ` +
                    `${JSON.stringify(minSeverity)}. Values are matched verbatim — an explicit empty, blank or ` +
                    'space-padded value is refused before spawn, never trimmed; omit minSeverity to leave findings ' +
                    'unfiltered. The severity ranking stays in Python — this tool only refuses a value the CLI itself ' +
                    'would reject.');
            }
            // Keep every given entry (including an empty one) so the empty-id refusal
            // below is ours, not a silently dropped value.
            const excludeRules = Array.isArray(args.excludeRule) ? args.excludeRule.map(rule => text(rule)) : [];
            if ((minSeverity !== undefined || excludeRules.length > 0) && section !== 'findings') {
                throw new Error(`${tool}: minSeverity / excludeRule are presentation filters for section=findings only; got section ` +
                    `${JSON.stringify(section)}. The report, the verdict and the triage ledger are never filtered.`);
            }
            if (excludeRules.some(rule => rule === '')) {
                throw new Error(`${tool}: an empty excludeRule id was given. Python refuses an empty --exclude-rule, so this call is ` +
                    'refused before the CLI is spawned; name the rule id to hide, or omit excludeRule.');
            }
            const target = join(await transportDir(tool), 'review-read.json');
            const argv = ['review-read', '--out', out, '--section', section];
            if (minSeverity !== undefined)
                argv.push('--min-severity', minSeverity);
            for (const rule of excludeRules)
                argv.push('--exclude-rule', rule);
            argv.push('--json', target);
            const envelope = await runStructuredCli(tool, argv, REVIEW_READ_TIMEOUT_MS, exec, target);
            requireField(tool, envelope, 'schema', REVIEW_READ_SCHEMA);
            requireField(tool, envelope, 'section', section);
            requireObjectField(tool, envelope, 'report');
            requirePresentField(tool, envelope, 'payload');
            if (compact) {
                const payload = envelope['payload'];
                if (section === 'coverage') {
                    return {
                        ...envelope,
                        payload: compactCoverage(payload, compactLimit, compactOffset),
                        compact: { applied: true, limit: compactLimit, offset: compactOffset },
                    };
                }
                if (section === 'findings') {
                    return {
                        ...envelope,
                        payload: compactFindings(payload, compactLimit, compactOffset),
                        compact: { applied: true, limit: compactLimit, offset: compactOffset },
                    };
                }
            }
            return envelope;
        },
        timeoutMs: REVIEW_READ_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_review_evidence',
        description: 'Collect the live schematic/PCB evidence for an existing boardwise `checkup` report through the local ' +
            'bridge, merge it into that report\'s evidence ledger, and return the CLI\'s formatted result. Read-only: ' +
            'it opens documents, proves focus, reads back/netlists/geometries/renders, and restores the original focus; ' +
            'it never writes the design. `--out` is the existing `checkup --out` directory (report.json is required), ' +
            'project=/instance= choose the editor window, and page=/pcb= may be repeated to collect an explicit subset ' +
            '(an explicit subset is disclosed as missing coverage, never ok). Files written: report.json, report.md, ' +
            'board-report.md and live-evidence.json. Exit codes describe this collection, not the board: 0 = collector ok, ' +
            'identity verified, focus restored; 1 = some direct evidence failed/missing, an explicit subset, identity ' +
            'unverified or focus not restored; 2 = unusable input/merge; 3 = nothing may be stated (no report.json, no ' +
            'daemon, doc.list failed). The board conclusion still comes from report.json via boardwise_review_read.',
        parameters: {
            out: {
                type: 'string',
                required: true,
                description: 'The existing `checkup --out` directory holding report.json (the capture is merged into it).',
            },
            project: {
                type: 'string',
                description: 'Which editor window to read, by project name or uuid.',
            },
            instance: {
                type: 'string',
                description: 'The same choice spelled as the window key `bridge status` prints.',
            },
            page: {
                type: 'array',
                items: { type: 'string' },
                description: 'Collect only this schematic page (repeat for several). Default: every document doc.list reports.',
            },
            pcb: {
                type: 'array',
                items: { type: 'string' },
                description: 'Collect only this PCB document (repeat for several). Default: all.',
            },
        },
        output: TEXT_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_review_evidence';
            const out = requireOut(tool, text(args.out));
            const argv = ['review-evidence', '--out', out];
            if (text(args.project) !== '')
                argv.push('--project', text(args.project));
            if (text(args.instance) !== '')
                argv.push('--instance', text(args.instance));
            for (const page of stringList(args.page))
                argv.push('--page', page);
            for (const pcb of stringList(args.pcb))
                argv.push('--pcb', pcb);
            return await executeCli(tool, argv, REVIEW_EVIDENCE_TIMEOUT_MS, exec, [
                { label: 'report.json', path: join(out, 'report.json') },
                { label: 'report.md', path: join(out, 'report.md') },
                { label: 'board-report.md', path: join(out, 'board-report.md') },
                { label: 'live-evidence.json', path: join(out, 'live-evidence.json') },
            ]);
        },
        timeoutMs: REVIEW_EVIDENCE_TIMEOUT_MS,
    }));
    ctx.tools.register(defineTool({
        name: 'boardwise_triage_batch',
        description: 'Apply a whole batch of warning verdicts to an existing `checkup` report in one atomic step. Each entry is ' +
            '{key, verdict, reason} plus optional `disposition` (exactly "explained" or "accepted") and optional ' +
            '`byEngineer` (boolean; "accepted" requires true); the plugin writes the versioned batch ' +
            '`{schema: "boardwise.triage-batch/1", entries}` to its own temp file and passes it to ' +
            '`boardwise triage-batch --input ... --json ...`. Python validates the **whole** batch before the first ' +
            'writer: an unknown key, an empty reason, a word outside the vocabulary, a three-word verdict on a slot with ' +
            'no per-item text, a disposition with needs-manual, a disposition outside explained/accepted, a non-boolean ' +
            'byEngineer, byEngineer without disposition, accepted without byEngineer=true, or the same key twice refuses ' +
            'everything with exit 2 and leaves every file byte-identical. ' +
            'The plugin makes none of those judgements itself — needs-manual, admissibility and pending counts are ' +
            'Python\'s, and verdict is deliberately not an enum here. On exit 0 the parsed ' +
            '`boardwise.triage-batch-result/1` object is returned and rendered as complete pretty JSON; exit 0 means the ' +
            'batch was applied, not that the board passed (the report\'s own gate is quoted, never re-decided). ' +
            'Exit 2 = unusable input or output path; 3 = no report.json to triage. An invalid batch or preflight ' +
            'failure writes nothing; a later JSON-output I/O failure can leave the report/sidecar already written and ' +
            'follows the CLI\'s own disclosure.',
        parameters: {
            out: {
                type: 'string',
                required: true,
                description: 'The `checkup --out` directory holding report.json (the verdicts are written into that report).',
            },
            entries: {
                type: 'array',
                required: true,
                items: {
                    type: 'object',
                    additionalProperties: false,
                    properties: {
                        key: { type: 'string', required: true, description: 'The warning slot key from the report.' },
                        verdict: {
                            type: 'string',
                            required: true,
                            description: 'The judgement word, exactly as the Python side spells it (including needs-manual). ' +
                                'Not an enum here: admissibility is decided by the CLI.',
                        },
                        reason: {
                            type: 'string',
                            required: true,
                            description: 'Why that verdict. Written verbatim to the batch; Python trims and validates it.',
                        },
                        disposition: {
                            type: 'string',
                            enum: ['explained', 'accepted'],
                            description: 'Optional R2 triage disposition, exactly "explained" or "accepted". Per-row combination rules ' +
                                '(needs-manual cannot carry one, accepted requires byEngineer=true) are judged by Python only.',
                        },
                        byEngineer: {
                            type: 'boolean',
                            description: 'Optional JSON boolean for a dispositioned row (requires disposition; true when disposition is ' +
                                '"accepted"). Written verbatim; Python validates type and combinations.',
                        },
                    },
                },
                description: 'The batch rows. Empty is not refused here — the CLI decides and exits 2.',
            },
        },
        output: STRUCTURED_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_triage_batch';
            const out = requireOut(tool, text(args.out));
            const dir = await transportDir(tool);
            const inputPath = join(dir, 'triage-batch.json');
            const resultPath = join(dir, 'triage-batch-result.json');
            // UTF-8 and the entries as given: Python owns trimming, validation and
            // the atomic whole-batch refusal. Nothing is pre-judged here.
            const batch = { schema: TRIAGE_BATCH_SCHEMA, entries: args.entries };
            try {
                await writeFile(inputPath, `${JSON.stringify(batch, null, 2)}\n`, 'utf8');
            }
            catch (error) {
                throw new Error(`${tool}: cannot write the batch input ${inputPath}: ${error.message}`);
            }
            const argv = ['triage-batch', '--out', out, '--input', inputPath, '--json', resultPath];
            const result = await runStructuredCli(tool, argv, TRIAGE_BATCH_TIMEOUT_MS, exec, resultPath);
            requireField(tool, result, 'schema', TRIAGE_BATCH_RESULT_SCHEMA);
            const applied = result['applied'];
            if (!Array.isArray(applied)) {
                throw new Error(`${tool}: the --json result has no \`applied\` array (read ${describeValue(applied)}); ` +
                    'refusing to report a batch that cannot name what it applied.');
            }
            return result;
        },
        timeoutMs: TRIAGE_BATCH_TIMEOUT_MS,
    }));
    // The eighth tool overall: shared tools ran between checkup and this workflow.
    // A 0.2.2 awaitable registration is forwarded as-is, so the caller can wait for
    // the handle before publishing anything that reads it.
    return registerReviewFinalize(ctx);
}
