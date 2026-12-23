/**
 * boardwise tools for DeepSeek Harness: line-owned registration only (540B7).
 * Every judgement stays in the Python CLI; TypeScript owns argv and file transport.
 */
import { isPendingRegistration } from './review-finalize.js';
import { createDatasheetFlowGate, registerDatasheetFlowProjection, } from './datasheet-flow.js';
import { createDrawWorkflowSessions, mountDrawWorkflowGuard, registerDrawTools, registerDrawWorkflowTool, } from './draw-tools.js';
import { registerLcedaTools } from './lceda-tools.js';
import { registerNetQueries } from './net-queries.js';
import { registerPartsHunt } from './parts-hunt.js';
import { registerPcbConnection } from './pcb-connection.js';
import { registerPcbPath } from './pcb-path.js';
import { registerReviewDelivery } from './review-delivery.js';
import { REVIEW_STAGE_EVENT, createReviewStageGate, hasPromiseFace, registerReviewStageProjection, } from './review-stage-gate.js';
import { registerReviewCheckup, registerReviewWorkflow } from './review-tools.js';
import { registerSharedTools } from './shared-tools.js';
/** Cordis plugin name; the row id in `cordis.patch.yml` is `tool-boardwise`. */
export const name = 'boardwise-dsh';
/**
 * Tools plus the host-only finalize/stage projections and the delivery and
 * stage gates' services.
 */
export const inject = ['tools', 'sessionProjections', 'fs', 'workingDirectory'];
/**
 * Preserve the old eight-tool order, then append offline draw compile/lint.
 *
 * `register` is synchronous in 0.2.1 and awaitable in 0.2.2. Only an awaitable
 * registration makes this function return a promise: the tool order is the same
 * either way, but on 0.2.2 the tools and gates that read a projection — the draw
 * tools, 537D3b's `present` gate and 541R3's stage gate — are published only
 * after **both** projection handles are ready.
 */
export function apply(ctx) {
    registerReviewCheckup(ctx);
    registerSharedTools(ctx);
    const finalizeRegistration = registerReviewWorkflow(ctx);
    const stageRegistration = registerReviewStageProjection(ctx);
    const datasheetRegistration = registerDatasheetFlowProjection(ctx);
    if (!isPendingRegistration(finalizeRegistration) &&
        !hasPromiseFace(stageRegistration) &&
        !hasPromiseFace(datasheetRegistration)) {
        publish(ctx, finalizeRegistration, stageRegistration, datasheetRegistration);
        return;
    }
    // Awaited, not fired and forgotten: the caller (the Cordis loader) must see a
    // rejected registration as a failed activation, and everything that reads a
    // projection must come after the handles are ready. Only a full promise face
    // is awaited — 0.2.1's then-only disposer stays on the synchronous branch
    // (awaiting it would dispose the registration, see `hasPromiseFace`).
    return (async () => {
        const finalizeReader = isPendingRegistration(finalizeRegistration)
            ? await finalizeRegistration
            : finalizeRegistration;
        const stageReader = hasPromiseFace(stageRegistration)
            ? await stageRegistration
            : stageRegistration;
        const datasheetReader = hasPromiseFace(datasheetRegistration)
            ? await datasheetRegistration
            : datasheetRegistration;
        publish(ctx, finalizeReader, stageReader, datasheetReader);
    })();
}
/** Everything that reads a finalize, stage or datasheet-flow projection, published at once. */
function publish(ctx, finalizeReader, stageReader, datasheetReader) {
    // 555: the batch datasheet hunt reads a design the way checkup does and
    // draws nothing, so it lands after the old eight tools and before draw.
    registerPartsHunt(ctx);
    // 561: the direct-only PCB copper probe reads the live editor and writes
    // nothing, so it lands right after the batch hunt and before draw.
    registerPcbConnection(ctx);
    // 562E: the multi-hop copper path is the same read-only kind of question over
    // the same focus, so it lands beside the direct probe and before draw.
    registerPcbPath(ctx);
    registerDrawTools(ctx);
    // 652: the two read-only netlist query front doors. They read a file and need
    // no projection, so they land after draw and before the delivery gate — one
    // contract, two doors (review-net / draw explain), and nothing else.
    registerNetQueries(ctx);
    // 7xx: the six read-only official LCEDA CLI tools. They read an explicit
    // installation and one explicit session/page and never write the design
    // (render writes only the local PNG the caller named; review-official-evidence
    // merges a native reading into an existing review report), so they need no
    // projection and land after the netlist query doors, before the delivery gate.
    registerLcedaTools(ctx);
    // The required workflow entry is appended last: every older tool keeps its
    // registration index. Its Session permits live in this closure instance.
    const drawWorkflowSessions = createDrawWorkflowSessions();
    registerDrawWorkflowTool(ctx, drawWorkflowSessions);
    registerReviewDelivery(ctx, finalizeReader);
    if (typeof ctx.on !== 'function')
        return;
    // The stage gate proves a checkpoint with **both** projections: a stage
    // checkpoint without the Session receipt it belongs to proves nothing, and the
    // receipt without a staged finalize proves nothing either. A partial mount
    // therefore gets no stage gate rather than a gate that cannot decide.
    const stageGate = finalizeReader !== undefined && stageReader !== undefined
        ? createReviewStageGate({ receipts: finalizeReader, stage: stageReader })
        : undefined;
    // 701B: the datasheet hard flow needs its own fold plus `ctx.fs` (it reads two
    // reports through it). A mount without either gets no gate — the same
    // partial-mount rule.
    const fs = ctx.fs;
    const workingDirectory = ctx.workingDirectory;
    const datasheetGate = datasheetReader !== undefined && fs !== undefined
        ? createDatasheetFlowGate({
            flow: datasheetReader,
            fs,
            ...(workingDirectory === undefined ? {} : { workingDirectory }),
        })
        : undefined;
    // One `tools/pre-execute` listener carries both refusals, in order: the stage
    // checkpoint first (it is the older contract and must keep working when the
    // datasheet flow cannot be mounted), then the datasheet hard flow. Composing
    // here rather than registering a second listener keeps the waterfall at one
    // slot per concern — the pre-execute bus is a shared resource other lines
    // count on, and a `deny` from either gate is a deny.
    const gate = stageGate === undefined
        ? datasheetGate
        : datasheetGate === undefined
            ? stageGate
            : composeGates(stageGate, datasheetGate);
    // A mount with neither gate (a light fake context, or a host without the
    // projections) registers no listener at all, exactly as before 701B.
    if (gate !== undefined) {
        ctx.on(REVIEW_STAGE_EVENT, gate);
        // The draw entry refusal rides the same mount point as the existing gates
        // and adds no `tools/pre-execute` listener: it is a monotonic
        // `tools.guard` on the tools service, evaluated after the pre-execute
        // waterfall. A partial mount without the service registers nothing.
        mountDrawWorkflowGuard(ctx, drawWorkflowSessions);
    }
}
/** Two pre-execute gates in one slot: the first may refuse, the second decides the rest. */
function composeGates(first, second) {
    return (exec, next) => first(exec, () => second(exec, next));
}
