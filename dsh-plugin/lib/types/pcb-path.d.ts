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
import type { Context } from '@deepseek-ai/cordis';
/** Register the multi-hop path probe after the direct probe, before the draw tools. */
export declare function registerPcbPath(ctx: Context): void;
