/**
 * `boardwise_pcb_path`: the multi-hop PCB copper path, as argv and a text
 * result only.
 *
 * 562A–562D put the whole question in the Python CLI: which hops the running
 * editor itself proved, whether that walk adds up to a path, and which of the
 * three states it amounts to. This module owns two mechanical things and
 * nothing else: the two endpoints (which must be given, and which may not begin
 * with `-`) and the three optional selectors of *which* editor window answers. It never re-derives a path,
 * never rewrites a state, never asks for `getEntireTrack`, and never adds a
 * `--file`, `--board`, `--live` or `--json`: the focused PCB **is** the board
 * identity, the JSON answer is stdout, and nothing here writes a design.
 */
import { defineTool } from '@deepseek-ai/dsh-tools';
import { TEXT_OUTPUT, executeCli, text } from './transport.js';
/**
 * 562: two host reads plus a hop-by-hop walk, so the budget is wider than the
 * direct probe's 120 s — never below the daemon's own 150 s path budget, with
 * room left for the process and the bridge.
 *
 * 699B: 180 s was not that room. One CLI run can serially spend two
 * `BridgeClient.open` (10 s each) + `sys.probe` 30 s + `pcb.path_probe` 150 s —
 * about 200 s before the process, the bridge and any autostart are counted — so
 * the budget is 240 s. The direct probe stays at 120 s.
 */
const PCB_PATH_TIMEOUT_MS = 240_000;
/**
 * 699B: a value beginning with `-` is an option, not a name.
 *
 * All four of these strings end up in the CLI argv, where argparse reads a
 * leading `-` as an option of its own and exits 2 — the very code this tool
 * reports as NOT_PROVEN. An input mistake must never arrive dressed as a
 * measurement, so the four end/route strings are refused here, before anything
 * is spawned, instead of being forwarded. Only the first character after
 * trimming is judged: a pad's `U9.2` and a window key's `win-1` pass untouched,
 * and whether a value is a well-formed REF.PAD is still the CLI's judgement.
 */
function refuseOptionLike(tool, name, value) {
    if (value.startsWith('-')) {
        throw new Error(`${tool}: ${name} must not begin with "-" (got ${JSON.stringify(value)}); ` +
            'argparse would read it as an option and its exit 2 is this tool\'s NOT_PROVEN code, ' +
            'so it is refused before the spawn instead of being forwarded.');
    }
    return value;
}
/**
 * One end of the question, refused before anything is spawned when it is blank
 * or option-like.
 *
 * Only emptiness and the leading `-` are this plugin's business: whether `U9.2`
 * is a well-formed REF.PAD, whether it resolves to exactly one pad, which net it
 * sits on and whether a walk joins the two ends are all Python's judgement.
 * Trimming is the transport's (`text`), so a padded name is the same question.
 */
function requireEndpoint(tool, name, value, example) {
    const endpoint = text(value);
    if (endpoint === '') {
        throw new Error(`${tool}: ${name} is required (one end as REF.PAD, for example ${example}); ` +
            'the pad reference and the state are the CLI\'s, so a blank end is not forwarded.');
    }
    return refuseOptionLike(tool, name, endpoint);
}
/**
 * The daemon port, when given: a finite positive integer, else refused unspawned.
 *
 * `--port` takes an int in argparse, so a fraction, `0`, a negative number or a
 * non-number can only ever be an argparse error (exit 2, which this tool reads
 * as NOT_PROVEN's code). Refusing it here keeps that ambiguity out of the
 * answer: a malformed port is an input mistake, not a path result.
 */
function optionalPort(tool, value) {
    if (value === undefined || value === null)
        return undefined;
    if (typeof value !== 'number' || !Number.isFinite(value) || !Number.isInteger(value) || value <= 0) {
        throw new Error(`${tool}: port must be a finite positive integer (the daemon port, default 61190), ` +
            `got ${JSON.stringify(value)}.`);
    }
    return value;
}
/** Register the multi-hop path probe after the direct probe, before the draw tools. */
export function registerPcbPath(ctx) {
    ctx.tools.register(defineTool({
        name: 'boardwise_pcb_path',
        description: 'Ask the live editor one closed, read-only, **multi-hop** question: is there an ordered copper ' +
            'path between these two pads, and if so, which hops does the host itself prove? `from` and `to` ' +
            'are REF.PAD strings (e.g. U9.2, CN3.1) on the **focused** PCB — the focused page is the board ' +
            'identity, so there is no file, no board name, no live flag and no document switch; this tool ' +
            'never opens, focuses or writes a design. Coexists with `boardwise_pcb_connection` and does not ' +
            'replace it: that one answers the direct-only question, this one walks the graph. ' +
            'The answer is one machine JSON on stdout (`schema` = boardwise.pcbLivePath/1) carrying ' +
            '**hop-by-hop evidence** (nodes/edges, each hop naming the host call it came from) and one of ' +
            'three states, all of which are **results**, not tool failures: exit 0 = CONNECTED (every hop is ' +
            'backed by a reciprocal host answer — a pad\'s getConnectedPrimitives(false) naming a Line, or two ' +
            'vertices whose getAdjacentPrimitives() name each other; a one-way answer is not a hop and a net ' +
            'name is not evidence), exit 2 = NOT_PROVEN, exit 3 = INDETERMINATE or a refusal (the refusal ' +
            'case prints one line on stderr with an **empty stdout**). ' +
            'This contract never uses getEntireTrack as proof: an id set is not a connected component (on a ' +
            'real net it returns ids belonging to copper the offline model separates), so no id set is a ' +
            'path here. NOT_PROVEN therefore means 「在这张已证图上没有找到路径」 with the reachable legal ' +
            'graph exhausted, no truncation, no error, no unexpanded frontier and both ends complete — ' +
            '**not 「开路」**: Arc copper, pad↔via contact, poured copper and every unproven primitive type ' +
            'are outside this contract and are named in `unknown`/`ignored`/`scope`, so read the JSON before ' +
            'quoting a negative. An INDETERMINATE carries the evidence gap that could overturn a negative. ' +
            'The only two actions reached are `sys.probe` (the version pair) and the `risk: read` ' +
            '`pcb.path_probe`; an older daemon or connector bundle without that action refuses with exit 3 ' +
            'and an empty stdout — that is a refusal to answer, never a state, and no state word is printed ' +
            'on a refusal. This command never switches pages, never picks a board on its own (the focus must ' +
            'already be a read-only PCB page, else the run is refused) and never writes a design. ' +
            'project= / instance= route the question to one editor window when several are connected ' +
            '(the daemon never guesses); port= is the daemon port. ' +
            'Judgement — REF.PAD syntax, pad resolution, nets, the walk and the state — stays in the CLI; ' +
            'this tool only builds the command and hands back its exit code, stdout and stderr, with any ' +
            'transport truncation disclosed as it arrived.',
        parameters: {
            from: {
                type: 'string',
                required: true,
                description: 'One end as DESIGNATOR.PAD, for example U9.2 (the CLI judges the syntax).',
            },
            to: {
                type: 'string',
                required: true,
                description: 'The other end as DESIGNATOR.PAD, for example CN3.1.',
            },
            project: {
                type: 'string',
                description: 'Which editor project to ask, by name or uuid. A mismatch is refused by the daemon, ' +
                    'never re-routed to another window.',
            },
            instance: {
                type: 'string',
                description: 'The same choice spelled as the window key `bridge status` prints.',
            },
            port: {
                type: 'number',
                description: 'Daemon port (default 61190). A finite positive integer.',
            },
        },
        output: TEXT_OUTPUT,
        execute: async (args, exec) => {
            const tool = 'boardwise_pcb_path';
            const from = requireEndpoint(tool, 'from', args.from, 'U9.2');
            const to = requireEndpoint(tool, 'to', args.to, 'CN3.1');
            // The fixed head first, so the two ends of the question are never behind
            // an optional flag; only what was actually given is appended.
            const argv = ['pcb', 'path', '--from', from, '--to', to];
            // A given selector is trimmed and rejected unspawned when it is a name
            // argparse would read as an option; an empty one is simply not given.
            const project = refuseOptionLike(tool, 'project', text(args.project));
            if (project !== '')
                argv.push('--project', project);
            const instance = refuseOptionLike(tool, 'instance', text(args.instance));
            if (instance !== '')
                argv.push('--instance', instance);
            const port = optionalPort(tool, args.port);
            if (port !== undefined)
                argv.push('--port', String(port));
            // Text transport on purpose: the CLI's answer is stdout JSON and this
            // plugin never asks for `--json` — exit 0/2/3, stdout, stderr and any
            // truncation are handed back as they arrived. Nothing here re-reads,
            // re-walks or re-words them.
            return await executeCli(tool, argv, PCB_PATH_TIMEOUT_MS, exec);
        },
        timeoutMs: PCB_PATH_TIMEOUT_MS,
    }));
}
