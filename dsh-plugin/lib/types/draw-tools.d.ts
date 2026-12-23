/** Offline draw tools (540B7): Python judges, TypeScript transports JSON files. */
import type { Context } from '@deepseek-ai/cordis';
/** Append the offline draw tools after the historical eight. */
export declare function registerDrawTools(ctx: Context): void;
/**
 * Per-plugin-instance record of Sessions that successfully called the draw
 * workflow entry. Deliberately closure state (a WeakSet inside one factory),
 * never a module-level set: two plugin instances and two Sessions never share
 * a permit, and a Session object is collectable once the host drops it.
 */
export interface DrawWorkflowSessions {
    open(session: object): void;
    has(session: object | undefined): boolean;
}
export declare function createDrawWorkflowSessions(): DrawWorkflowSessions;
/** The slice of a tool execution the draw entry guard inspects. */
export interface DrawWorkflowGuardExecution {
    readonly name: string;
    readonly agent?: {
        readonly session?: object;
    };
}
/**
 * The draw entry gate is a monotonic `tools.guard`, not a
 * `tools/pre-execute` listener. The shared pre-execute waterfall already has
 * its single slot (the present gate plus the composed stage/datasheet gates)
 * and its callers count stays at two listeners; a guard is evaluated by the
 * host right after that policy stage, cannot be turned back into an allow by a
 * later listener, and only refuses the five managed draw tools. Every other
 * tool — including the workflow entry and the present/finalize/hunt tools —
 * returns `undefined` immediately, which leaves the pipeline untouched.
 *
 * A `string` return is the host's denial reason for the call. It names no
 * token and makes no claim that the entry's documents were read.
 */
export declare function createDrawWorkflowGuard(sessions: DrawWorkflowSessions): (execution: DrawWorkflowGuardExecution) => string | undefined;
/**
 * Register `boardwise_draw_workflow` at the very end of the tool order: every
 * historical tool keeps its index and the entry is appended. Its execute
 * records only the Session object identity in this plugin instance's
 * `DrawWorkflowSessions`; an absent Session records nothing and the guard
 * keeps refusing the managed tools.
 */
export declare function registerDrawWorkflowTool(ctx: Context, sessions: DrawWorkflowSessions): void;
/**
 * Mount the monotonic draw guard when the host tools service offers
 * `guard()`. A partial mount (a light fake context, or a host whose tools
 * service predates guards) registers nothing rather than inventing a second
 * pre-execute listener. The caller mounts it only when the existing
 * pre-execute gates are mounted, so the same missing-service partial mounts
 * (no fs / workingDirectory / projection registry) stay gate-free.
 *
 * `guard` is invoked as a method of the tools service, never detached into
 * a local (`const register = tools.guard; register(...)`). In DSH the host
 * method reads `this.guards` and `this.ctx`, and `ctx.tools` is a Cordis
 * traceable proxy whose shadow method supplies the calling plugin's context
 * as `this`: that receiver is what ties the guard's effect to this plugin's
 * lifetime. A bare call runs with `this === undefined` in strict mode and
 * throws `TypeError: Cannot read properties of undefined (reading 'guards')`
 * while the host loads the plugin. Keep the member call below. The returned
 * disposer removes the guard immediately; disposing the plugin context does
 * too, because the host registered the guard through that context's effect.
 */
export declare function mountDrawWorkflowGuard(ctx: Context, sessions: DrawWorkflowSessions): (() => void) | undefined;
