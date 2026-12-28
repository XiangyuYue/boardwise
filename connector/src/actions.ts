/**
 * Action handlers: the read-mostly surface of bridge v0.
 *
 * Everything here is a thin, defensive wrapper over the official `eda.*` API
 * (`@jlceda/pro-api-types@0.4.25`, Apache-2.0). Two habits worth keeping:
 *
 * 1. **Nothing is trusted to exist.** The API is versioned and adds methods
 *    over time, so every call is resolved at runtime and a missing one becomes
 *    a structured `NOT_IMPLEMENTED` with the name in `detail` — the manual
 *    checklist in `docs/bridge.md` turns that into a precise bug report
 *    instead of a blank failure.
 * 2. **Only scalars cross the wire.** Editor objects are method-based
 *    (`getState_X()`), not plain JSON, and may hold references. We walk the
 *    `getState_*` getters, keep the scalar results and summarise the rest, so
 *    the daemon never receives a structure it cannot serialise.
 */

import { PROBE_CHECKS, ADDED_SINCE } from './api-names';
// 038Q1: the native CBB (复用模块) reads. `library-cbb.ts` imports only the
// *types* of this module, so this is the one value edge and there is no cycle.
import { libCbbExport, libCbbGet, libCbbLibraries, libCbbPersonal, libCbbSearch } from './library-cbb';
// 038Q15: the one CBB *write* — placing a native module as a block instance.
// Same one-way value edge as `library-cbb.ts`, which it reuses for identity.
import { schPlaceCbb } from './cbb-placement';
// 038Q16B: the project-local CBB block, placed through the ordinary project
// symbol call. One-way value edge, same as the two above.
import { schPlaceProjectCbb } from './project-cbb-placement';
import { ActionError, isActionError, type ResponseContext } from './protocol';
import { ambientRandomHost, describeRandomHost } from './random';
import { sysSelfUpdate } from './self-update';
import { VERSION } from './version';

/** The slice of the `eda` global this connector actually uses. */
export type Eda = Record<string, any>;

export type ActionHandler = (
  params: Record<string, unknown>,
  eda: Eda,
) => Promise<unknown>;

/** Marker colour type from the official `generateIndicatorMarkers`. */
type MarkerColor = { r: number; g: number; b: number; alpha: number };

const DEFAULT_MARKER_COLOR: MarkerColor = { r: 255, g: 0, b: 0, alpha: 255 };

// --------------------------------------------------------------------------
// small helpers
// --------------------------------------------------------------------------

/** Await a value that may or may not be a promise (the API mixes both). */
async function settle<T>(value: T | Promise<T>): Promise<T> {
  return await value;
}

/**
 * Editor objects expose `getState_*()`; call one if it exists.
 *
 * **Both** halves are guarded, and that is the whole point. The host hands out
 * *exotic* objects — Proxies whose `get` trap throws — and `obj[prop]` is a
 * trap invocation, not a safe lookup. Measured 2026-09-14: leaving the read
 * outside the `try` made `sch.geometry`, `sch.readback` and the
 * `document.current` info boxes die with
 * `TypeError: Cannot read properties of undefined (reading 'prototype')`,
 * while every path that did *not* go through `getState` (the probe's `checks`,
 * the tab list, the top-level namespace scan) kept working. A reproduce-in-Node
 * experiment pinned it: the guarded prototype walk survives a throwing Proxy,
 * a bare member read does not.
 */
async function getState(obj: any, name: string, errors?: string[]): Promise<unknown> {
  let fn: any;
  try {
    // Inside the guard on purpose: `obj?.[…]` only protects against
    // null/undefined, not against a trap that throws.
    fn = obj?.[`getState_${name}`];
  } catch (error) {
    // A trap that throws is NOT the same as "this field does not exist";
    // recording it keeps the readback from looking like an empty part.
    errors?.push(`read getState_${name}: ${String((error as Error)?.message ?? error)}`);
    return undefined;
  }
  if (typeof fn !== 'function') return undefined;
  try {
    return await settle(fn.call(obj));
  } catch {
    return undefined;
  }
}

/**
 * Read a plain property, tolerating case and separator drift.
 *
 * Not everything in the API is a `getState_*` primitive: the document info
 * objects (`IDMT_SchematicItem`, `IDMT_SchematicPageItem`, …) carry plain
 * readonly properties (`uuid`, `parentSchematicUuid`). Reading those with
 * `getState_Uuid` returns `undefined`, which made `sch.doc.new` conclude
 * "no schematic is open" on a machine where one clearly was — measured
 * 2026-09-13. This helper is the honest way to read both shapes.
 */
function plainGet(obj: any, ...names: string[]): unknown {
  if (!obj || typeof obj !== 'object') return undefined;
  const lowered = new Map<string, unknown>();
  for (const key of Object.keys(obj)) lowered.set(key.replace(/[_\s-]/g, '').toLowerCase(), obj[key]);
  for (const name of names) {
    const value = lowered.get(name.replace(/[_\s-]/g, '').toLowerCase());
    if (value !== undefined) return value;
  }
  return undefined;
}

function isScalar(value: unknown): value is string | number | boolean {
  return (
    typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
  );
}

/**
 * Read one member without letting a hostile object kill the caller.
 *
 * Same lesson as :func:`getState`: on an exotic host object a property read is
 * a *trap invocation* and may throw, and `obj?.[key]` does not catch that.
 * Returns the value, or the failure message — a caller that cannot proceed
 * must say *which* member and *why*, never swallow it.
 */
function readMember(obj: any, key: string): { value?: any; error?: string } {
  try {
    return { value: obj?.[key] };
  } catch (error) {
    return { error: String((error as Error)?.message ?? error) };
  }
}

/**
 * Where the prototype walk stops, read **once** and **guarded**.
 *
 * These used to be written inline in the loop condition
 * (`current !== Object.prototype && current !== Function.prototype`) — which
 * put a *property read* outside every `try`, and on this host that read is the
 * thing that throws: the editor hands out an exotic `Function` whose
 * `.prototype` access raises `TypeError: Cannot read properties of undefined
 * (reading 'prototype')`. Every caller of the walk therefore died —
 * `sch.geometry`, `sch.readback`, the three `document.current` info boxes and
 * the probe's enumeration — while the guard *inside* the loop never got a
 * chance to run. Pinned from the machine on 2026-09-14 by the stack captured in
 * the error's `detail`: `walkPrototypeNames` at the `while` line, column inside
 * `Function.prototype`.
 *
 * A sentinel that cannot be read is simply dropped; the walk still terminates
 * on `null`, just a level later.
 */
const PROTOTYPE_STOPS: unknown[] = (() => {
  const stops: unknown[] = [];
  const global: any = typeof globalThis !== 'undefined' ? globalThis : {};
  for (const name of ['Object', 'Function']) {
    try {
      const proto = global?.[name]?.prototype;
      if (proto !== undefined && proto !== null) stops.push(proto);
    } catch {
      // hostile global: one sentinel fewer, never a crash
    }
  }
  return stops;
})();

/**
 * Collect the property names of an object and its prototype chain, safely.
 *
 * Editor objects are class instances, so their members live on the prototype
 * (`Object.keys` on an instance returns `[]` — measured 2026-09-14) — but some
 * namespaces are plain objects whose members are *own* properties, so the walk
 * has to start at the object itself and then climb. The host also hands out
 * *exotic* objects whose `getPrototypeOf`/`getOwnPropertyNames` throw: the
 * first `sys.probe` run died with "reading 'prototype'" on every namespace
 * because one such object aborted the whole walk. So each level is guarded on
 * its own; a bad level is recorded in ``errors`` and the walk continues where
 * it can.
 *
 * One implementation, three callers (``snapshot``, ``deepDump``, ``sys.probe``)
 * — the trap is subtle enough that it must not be written three times.
 */
function walkPrototypeNames(
  object: any,
  filter: (name: string) => boolean = () => true,
  errors?: string[],
): string[] {
  const names: string[] = [];
  const seen = new Set<string>();
  let current: any = object;
  let level = 0;
  while (current !== null && current !== undefined
    && !PROTOTYPE_STOPS.includes(current)) {
    if (level > 32) {
      errors?.push('prototype chain deeper than 32 levels; stopped');
      break;
    }
    try {
      for (const name of Object.getOwnPropertyNames(current)) {
        if (seen.has(name) || !filter(name)) continue;
        seen.add(name);
        names.push(name);
      }
    } catch (error) {
      errors?.push(
        `getOwnPropertyNames at level ${level}: ${String((error as Error)?.message ?? error)}`,
      );
    }
    try {
      current = Object.getPrototypeOf(current);
    } catch (error) {
      errors?.push(
        `getPrototypeOf at level ${level}: ${String((error as Error)?.message ?? error)}`,
      );
      break;
    }
    level += 1;
  }
  return names;
}

/**
 * Walk an editor primitive's `getState_*` getters and keep the scalars.
 *
 * Dynamic on purpose: field names differ across primitive kinds and versions,
 * and a hard-coded list would silently return `{}` when the API moves. Arrays
 * and objects are reported as a count plus, for arrays, the scalar snapshot of
 * the first element — enough for a review to reason about, small enough not to
 * flood the socket.
 */
async function snapshot(obj: any, maxKeys = 40, errors?: string[]): Promise<Record<string, unknown>> {
  const out: Record<string, unknown> = {};
  if (!obj || typeof obj !== 'object') return out;
  const names = new Set<string>();
  for (const name of walkPrototypeNames(obj, (n) => n.startsWith('getState_'), errors)) {
    names.add(name.slice('getState_'.length));
  }
  for (const name of [...names].slice(0, maxKeys)) {
    const value = await getState(obj, name, errors);
    if (value === undefined) continue;
    if (isScalar(value)) {
      out[name] = value;
    } else if (Array.isArray(value)) {
      out[name] = { count: value.length };
      if (value.length > 0) {
        const first = await snapshot(value[0], 12);
        if (Object.keys(first).length > 0) out[`${name}[0]`] = first;
      }
    } else if (value && typeof value === 'object') {
      out[name] = { object: true };
    }
  }
  return out;
}

/** Require a namespace object (e.g. `dmt_EditorControl`), or fail by name. */
function namespaceOf(eda: Eda, name: string): any {
  const ns = (eda as any)?.[name];
  if (!ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `${name} is not available in this editor version`,
      { path: name },
    );
  }
  return ns;
}

/** Require a method, or fail with a message that names it. */
function requireFn(eda: Eda, path: string): (...args: any[]) => any {
  const parts = path.split('.');
  let target: any = eda;
  for (const part of parts.slice(0, -1)) target = target?.[part];
  const fn = target?.[parts[parts.length - 1]];
  if (typeof fn !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `${path}() is not available in this editor version`,
      { path },
    );
  }
  return fn.bind(target);
}

/** 8 KiB chunks keep `String.fromCharCode` away from argument-count limits. */
function bytesToBase64(bytes: Uint8Array): string {
  let binary = '';
  const chunk = 0x2000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

/** Flatten the split-screen tree into a tab list. */
function flattenTabs(node: any, out: any[] = []): any[] {
  if (!node) return out;
  if (Array.isArray(node.tabs)) out.push(...node.tabs);
  if (Array.isArray(node.children)) {
    for (const child of node.children) flattenTabs(child, out);
  }
  return out;
}

/**
 * `EDMT_EditorDocumentType` values we can name, from the type package.
 *
 * Only the ones this code can act on are listed; anything else is reported as
 * the number the host gave, never guessed into a kind.
 */
const DOC_KIND_BY_TYPE: Record<number, string> = {
  1: 'page',       // SCHEMATIC_PAGE
  3: 'pcb',        // PCB
  5: 'project',    // PROJECT
  2: 'symbol',     // SYMBOL_COMPONENT
  0: 'blank',      // BLANK
  [-1]: 'home',    // HOME
  // 527B, from the hole sweep: these four are the *same* two kinds opened a
  // different way, and leaving them as `unknown` made a focused PCB preview look
  // like a document this build cannot name — which is what the readback guard
  // reads as "no evidence, so do not refuse" (the `8`-page and `12`-page probes
  // in `outputs/527b/evidence.md`). Naming them costs nothing and buys the guard
  // the two refusals it was written for.
  8: 'page',       // SIMULATION_SCHEMATIC_PAGE_NGSPICE
  9: 'page',       // SIMULATION_SCHEMATIC_PAGE_SIMULIDE
  12: 'pcb',       // PCB_2D_PREVIEW
  15: 'pcb',       // PCB_3D_PREVIEW
};

/** Turn whatever the host called a document type into a stable kind string. */
function documentKind(value: unknown): string {
  if (typeof value === 'number' && value in DOC_KIND_BY_TYPE) {
    return DOC_KIND_BY_TYPE[value];
  }
  if (typeof value === 'string' && value) return value;
  return 'unknown';
}

/**
 * The uuid of a document-info object, in whichever of the two shapes the host
 * handed it over.
 *
 * The type declarations describe these objects as plain readonly properties
 * (`uuid`, `name`), and `getCurrentDocumentInfo` does come back that way. The
 * per-kind getters, however, answered `document.current` through
 * `getState_*()` on the prototype (`data.pcb.Name` is read that way on the real
 * editor), and `plainGet` sees no own keys on such an object — so a fallback
 * that only knew one shape would report "no document" on a page that is
 * plainly open. Read both; a uuid we failed to find is named in `problems`.
 */
async function infoUuid(info: any): Promise<string | null> {
  const direct = plainGet(info, 'uuid');
  if (typeof direct === 'string' && direct) return direct;
  for (const name of ['getState_Uuid', 'getState_uuid', 'getState_UUID']) {
    const member = readMember(info, name);
    if (typeof member.value !== 'function') continue;
    try {
      const value = await settle((member.value as () => unknown).call(info));
      if (typeof value === 'string' && value) return value;
    } catch {
      /* this spelling is not the one; try the next */
    }
  }
  return null;
}

/**
 * The document type of an info object, in whichever of the two shapes the host
 * handed it over — the same lesson as {@link infoUuid}, and the reason this
 * exists rather than one line at the call site.
 *
 * **What the hole sweep (527B F1) caught.** `activeDocument` read the type with
 * `plainGet(info, 'documentType')`, i.e. own enumerable keys only, while the
 * *same* info object's uuid was read with the two-shape fallback right above.
 * On a host that answers through `getState_*` on the prototype, the type came
 * back `undefined` → `documentKind` → `'unknown'` → and the readback guard, whose
 * whole rule is "an unnamed type is not evidence", silently did nothing. The
 * uuid was precise and the type was missing, so `source` still said the answer
 * was direct — the refusal that B4 exists for was skipped, with no signal.
 *
 * Returns the raw value (`number` or `string`) and lets
 * {@link documentKind} decide, so "the host said nothing" and "the host said a
 * number this build cannot name" stay distinguishable: the first is `undefined`,
 * the second is that number.
 */
async function infoDocumentType(info: any): Promise<unknown> {
  const direct = plainGet(info, 'documentType');
  if (direct !== undefined && direct !== null) return direct;
  for (const name of ['getState_DocumentType', 'getState_documentType']) {
    const member = readMember(info, name);
    if (typeof member.value !== 'function') continue;
    try {
      const value = await settle((member.value as () => unknown).call(info));
      if (value !== undefined && value !== null) return value;
    } catch {
      /* this spelling is not the one; try the next */
    }
  }
  return undefined;
}

/**
 * One identifying field of a project, in whichever of the two shapes the host
 * handed the info object over: plain property first, `getState_*` second.
 *
 * Same lesson as {@link infoUuid}, for the project box: the type declarations
 * describe `dmt_Project.getCurrentProjectInfo` as `IDMT_ProjectInfo` with plain
 * readonly properties (`uuid`, `name`, `friendlyName`), and that is what the
 * real host answers (measured 2026-09-21) — while a mock or an older build may
 * answer through `getState_*` on the prototype. A reader that knew only one
 * shape reported "no project" on a project it was handed.
 */
async function identityField(info: any, plain: string, state: string): Promise<string | undefined> {
  const direct = plainGet(info, plain);
  if (typeof direct === 'string' && direct) return direct;
  const fallback = await getState(info, state);
  return typeof fallback === 'string' && fallback ? fallback : undefined;
}

/**
 * The identity of a project, spelled the way `doc.list`'s `projects[]` row
 * spells it (`projectUuid` / `name` / `friendlyName`).
 *
 * Why one shared read rather than a field read per caller: `doc.list` and
 * `document.current` ask the host for the *same* project and used to disagree
 * about it. Measured 2026-09-21 on editor 3.2.186 — `projects[]` named the
 * focused project (`/test`, `test`, `ea80fff6…`) while `document.current`
 * answered `project: {}`, because that box was built with `snapshot()`, which
 * walks `getState_*` prototype members only and this host's project info
 * carries plain properties. The disagreement was invisible for as long as it
 * lasted: `document.current`'s pcb and schematic-page boxes *are* read through
 * `getState_*` on that build, so only the project box came back empty, and an
 * empty box reads like "nothing is open". Both readers go through here now.
 */
async function projectIdentity(info: any): Promise<Record<string, string>> {
  const [uuid, name, friendlyName] = await Promise.all([
    identityField(info, 'uuid', 'Uuid'),
    identityField(info, 'name', 'Name'),
    identityField(info, 'friendlyName', 'FriendlyName'),
  ]);
  return {
    ...(uuid ? { projectUuid: uuid } : {}),
    ...(name ? { name } : {}),
    ...(friendlyName ? { friendlyName } : {}),
  };
}

/**
 * The focused project of *this window*, in the shape `hello` carries it
 * (021 §2.3).
 *
 * The one channel that can answer "which projects does the user have open?".
 * `eda` is window-scoped and there is no cross-window member on the host (021
 * §A4, measured 2026-09-22: `dmt_Project` has 12 members and none of them lists
 * the open projects), but every window runs its own connector — so each one
 * saying which project it holds makes the set visible on the daemon side, where
 * the refused instances are exactly the other windows (021 §实测记录 A1).
 *
 * **Never throws, and never guesses.** An empty object means "this window could
 * not name its project" — an absent capability or a failed read, not a project
 * called nothing. The daemon records that absence instead of a name, because
 * this is the field a caller would use to decide where a write goes.
 *
 * `projectName` prefers `friendlyName` (`/test`) over `name` (`test`): it is
 * the label the editor itself shows for the project, so the name printed by
 * `bridge status` is one the user can match against their own window.
 */
export async function currentProjectIdentity(
  eda: Eda,
): Promise<{ projectName?: string; projectUuid?: string }> {
  try {
    const getCurrent = requireFn(eda, 'dmt_Project.getCurrentProjectInfo');
    const info = await settle(getCurrent());
    const identity = await projectIdentity(info);
    const name = identity.friendlyName || identity.name;
    return {
      ...(identity.projectUuid ? { projectUuid: identity.projectUuid } : {}),
      ...(name ? { projectName: name } : {}),
    };
  } catch {
    return {};
  }
}

/**
 * The `pageType` vocabulary of a response frame's context (023 §协议字段约定 1).
 *
 * Two words, and they are `document.current`'s own: `sch` for a schematic or
 * one of its pages, `pcb` for a PCB. `null` is the third answer, and it is a
 * *reading* — a document is in front and it is neither (a symbol editor, the
 * home tab). A window that could read no document at all omits the key
 * instead, because "no document" and "a document of another kind" are
 * different facts and the daemon routes on the difference.
 */
function responsePageType(kind: string): 'sch' | 'pcb' | null {
  if (kind === 'pcb') return 'pcb';
  if (kind === 'page' || kind === 'schematic') return 'sch';
  return null;
}

/**
 * This window's live context, read for each response frame (023 §协议字段约定 1).
 *
 * Why it is per response rather than per connection: with three editor windows
 * open, the daemon has to answer "which project is this action about?" before
 * every call, and a context frozen at `hello` answers it about the document the
 * user had open when the connector connected. The response the daemon is
 * already waiting for is the freshest thing on the wire, so the answer rides on
 * it.
 *
 * Both reads are the *shared* ones — `currentProjectIdentity`, which is what
 * `hello` announces, and `activeDocument`, which is what `doc.list` and
 * `document.current` use — so this can never disagree with the actions a caller
 * would use to check it. The empty `problems` array is deliberate: those
 * findings belong to the actions that report them, and a context frame carries
 * four short fields, not a diagnosis.
 *
 * **Never throws, never invents, never waits.** Whatever could not be read is
 * left out of the object — an absent `pageUuid` means "this window did not
 * say", and the transport puts the whole read on a deadline so a host call that
 * never settles costs a decoration rather than the answer.
 */
export async function currentResponseContext(eda: Eda): Promise<ResponseContext> {
  const context: ResponseContext = {};
  try {
    Object.assign(context, await currentProjectIdentity(eda));
  } catch {
    // `currentProjectIdentity` answers `{}` instead of throwing; this is the
    // shell for a host that gets past its own guards.
  }
  try {
    const active = await activeDocument(eda, []);
    if (active) {
      context.pageUuid = active.uuid;
      context.pageType = responsePageType(active.type);
    }
  } catch {
    // A document read that failed leaves both keys out — never the previous
    // window's reading, which would name a page this window does not have.
  }
  return context;
}

/**
 * Uuids the host uses as a *placeholder* for "no document is focused".
 *
 * Measured on the machine 2026-09-21: with more than one editor window open and
 * none of them focused, `getCurrentDocumentInfo` still answers — with
 * `uuid: "0"`, a uuid no document in any project has. Reporting that as fact is
 * worse than reporting nothing, because `active` is what every caller uses to
 * decide *where* it is working, and a name that matches no document quietly
 * defeats that check while looking like an answer.
 */
const PLACEHOLDER_DOC_UUIDS = new Set(['0']);

/**
 * What the shared "which document is active" read answers.
 *
 * `projectUuid` / `libraryUuid` come from `IDMT_EditorDocumentItem`'s
 * `parentProjectUuid` / `parentLibraryUuid` — the type package's own answer to
 * "which project is this document in", and the only field that can tell two
 * layers of editor focus apart when they disagree (the case `sys.identity`
 * exists for; see `docs/bridge.md` §4). They are optional because only the
 * direct `getCurrentDocumentInfo` read carries them, and only some host builds
 * fill them in.
 */
type ActiveDocumentReading = {
  uuid: string;
  type: string;
  tabId?: string;
  projectUuid?: string;
  libraryUuid?: string;
  source: string;
};

/**
 * The `source` that means "the host answered *exactly* which document is in
 * front", as opposed to one of the per-kind fallbacks, which can only say
 * "a document of my kind is open" and are therefore a heuristic.
 *
 * Anything in this codebase that must tell a measurement from a guess compares
 * `active.source` with this one string — so it lives here, named once, rather
 * than being re-typed by each reader. `document.current` reports it as
 * `typeSource` and as `heuristic`, and `readback` refuses a wrong-page read
 * only when the answer came from it (527B B4).
 */
const DIRECT_DOCUMENT_SOURCE = 'dmt_SelectControl.getCurrentDocumentInfo';

/**
 * The **one** read of "which document is active", shared by `doc.list` and
 * `document.current`.
 *
 * Why it is shared rather than duplicated: the two used to disagree, and the
 * disagreement was expensive. Measured 2026-09-15 — with a schematic page in
 * front, `document.current` reported `type: "unknown"` and an empty project
 * while `doc.list`, using `getCurrentDocumentInfo`, named the right page every
 * time. The difference was not luck: `document.current` was deriving `type`
 * from the split-screen tab tree, and the host's tab objects carry no
 * `documentType` on this build, so the derivation could only ever answer
 * "unknown". Two readers of the same fact with different answers is worse than
 * one wrong reader, because the disagreement itself is invisible.
 *
 * `source` says which call answered, so a fallback is never mistaken for the
 * direct answer.
 *
 * It is also where the host's placeholder uuid is turned into "no active
 * document" (see {@link PLACEHOLDER_DOC_UUIDS}): the answer is dropped, and the
 * raw reading goes into `problems` — which `doc.list` surfaces as `notes` —
 * so the caller can tell "nothing is focused" from "the host said `0`".
 */
async function activeDocument(
  eda: Eda,
  problems: string[],
): Promise<ActiveDocumentReading | null> {
  // The precise getter, whose `source` is what tells a measurement from a
  // heuristic (see {@link DIRECT_DOCUMENT_SOURCE}).
  const DIRECT = DIRECT_DOCUMENT_SOURCE;
  // A placeholder is a *reading*, not a failure, so it is named where every
  // other "we asked and the answer was unusable" is named — the caller gets
  // `null` (no active document) plus the evidence, never a uuid it might act
  // on. Both readers share this, so the two can never disagree about it.
  const noActive = (uuid: string, source: string): null => {
    problems.push(
      `${source}: reported uuid "${uuid}" for the active document — the host's `
        + 'placeholder for "nothing is focused"; reported as no active document',
    );
    return null;
  };
  try {
    const info: any = await settle(requireFn(eda, DIRECT)());
    const uuid = await infoUuid(info);
    if (uuid) {
      if (PLACEHOLDER_DOC_UUIDS.has(uuid)) return noActive(uuid, DIRECT);
      const tabId = plainGet(info, 'tabId');
      const parentProjectUuid = plainGet(info, 'parentProjectUuid');
      const parentLibraryUuid = plainGet(info, 'parentLibraryUuid');
      return {
        uuid,
        // Same vocabulary as `doc.list`'s `documents[].type` — read in both the
        // shapes this host hands info objects over in (`infoDocumentType`, which
        // exists because reading only one of them made the readback guard skip).
        type: documentKind(await infoDocumentType(info)),
        ...(typeof tabId === 'string' && tabId ? { tabId } : {}),
        // Carried through unchanged when the host offers them, omitted when it
        // does not — "the host did not say" is a different fact from "no
        // project", and only the caller knows which of the two it can act on.
        ...(typeof parentProjectUuid === 'string' && parentProjectUuid
          ? { projectUuid: parentProjectUuid }
          : {}),
        ...(typeof parentLibraryUuid === 'string' && parentLibraryUuid
          ? { libraryUuid: parentLibraryUuid }
          : {}),
        source: DIRECT,
      };
    }
  } catch (error) {
    problems.push(`${DIRECT}: ${String((error as Error)?.message ?? error)}`);
  }
  // Per-kind getters cannot say "nothing is open" — they say which kind they
  // are about — so a null there is a legitimate empty answer, not a failure.
  const fallbacks: ReadonlyArray<readonly [string, string]> = [
    ['dmt_Schematic.getCurrentSchematicPageInfo', 'page'],
    ['dmt_Pcb.getCurrentPcbInfo', 'pcb'],
  ];
  for (const [path, type] of fallbacks) {
    try {
      const info: any = await settle(requireFn(eda, path)());
      const uuid = await infoUuid(info);
      if (uuid) {
        if (PLACEHOLDER_DOC_UUIDS.has(uuid)) return noActive(uuid, path);
        return { uuid, type, source: path };
      }
    } catch (error) {
      problems.push(`${path}: ${String((error as Error)?.message ?? error)}`);
    }
  }
  return null;
}

// --------------------------------------------------------------------------
// project identity readers shared by the new diagnostics (018 §B)
// --------------------------------------------------------------------------

/** One project, in the spelling `doc.list`'s `projects[]` rows use. */
type ProjectName = { projectUuid: string; name?: string; friendlyName?: string };

/** A project plus the read that named it — never merged into one anonymous fact. */
type ProjectOwner = ProjectName & { source: string };

/** `name (uuid)`, or the bare uuid when the project could not be named. */
function projectLabel(project: ProjectName | null): string {
  if (!project?.projectUuid) return 'unknown';
  const name = project.name || project.friendlyName;
  return name ? `"${name}" (${project.projectUuid})` : project.projectUuid;
}

/** Build a {@link ProjectName} from an identity record, keeping only real fields. */
function namedProject(projectUuid: string, identity: Record<string, string>): ProjectName {
  const name = typeof identity.name === 'string' && identity.name ? identity.name : undefined;
  const friendlyName = typeof identity.friendlyName === 'string' && identity.friendlyName
    ? identity.friendlyName
    : undefined;
  return {
    projectUuid,
    ...(name ? { name } : {}),
    ...(friendlyName ? { friendlyName } : {}),
  };
}

/**
 * The focused project — the one `doc.list` marks `focused: true`.
 *
 * Read through the same `projectIdentity` the `doc.list` and `document.current`
 * project boxes use, so the three cannot disagree about the same project. It is
 * a separate reader from `projectRows` on purpose: that one treats a missing
 * `dmt_Project` as an absent capability and stays out of `notes`, while a
 * *diagnostic* caller has to be told that it could not ask (018 §B: "both
 * absent and different are reported honestly").
 */
async function focusedProject(eda: Eda, notes: string[]): Promise<ProjectName | null> {
  let info: any;
  try {
    info = await settle(requireFn(eda, 'dmt_Project.getCurrentProjectInfo')());
  } catch (error) {
    notes.push(
      `focused project (dmt_Project.getCurrentProjectInfo): ${String((error as Error)?.message ?? error)}`,
    );
    return null;
  }
  if (!info) return null;
  const identity = await projectIdentity(info);
  const uuid = identity.projectUuid;
  if (typeof uuid !== 'string' || !uuid) return null;
  return namedProject(uuid, identity);
}

/**
 * Every project the editor has open, by uuid, with whatever name it will give.
 *
 * `getAllProjectsUuid` answers for the workspace, and `getProjectInfo(uuid)` is
 * the type package's **brief** per-project read — uuid / friendlyName / team,
 * explicitly documented as carrying no document tree. That is the honest limit
 * of this index and the reason it can name a project but never list what is in
 * one; a caller that needs the documents of a non-focused project has to focus
 * it first (`doc.list`'s `projects[]` says the same with `documents: "brief"`).
 */
async function openProjectIndex(eda: Eda, notes: string[]): Promise<Map<string, ProjectName>> {
  const index = new Map<string, ProjectName>();
  let uuids: unknown;
  try {
    uuids = await settle(requireFn(eda, 'dmt_Project.getAllProjectsUuid')());
  } catch (error) {
    notes.push(`open projects: ${String((error as Error)?.message ?? error)}`);
    return index;
  }
  if (!Array.isArray(uuids)) {
    notes.push(`open projects: getAllProjectsUuid returned ${typeof uuids}, not an array`);
    return index;
  }
  for (const raw of uuids) {
    const uuid = String(raw ?? '');
    if (!uuid) continue;
    let entry: ProjectName = { projectUuid: uuid };
    try {
      const info: any = await settle(requireFn(eda, 'dmt_Project.getProjectInfo')(uuid));
      if (info) entry = namedProject(uuid, await projectIdentity(info));
    } catch (error) {
      notes.push(
        `open projects: getProjectInfo(${uuid}): ${String((error as Error)?.message ?? error)}`,
      );
    }
    index.set(uuid, entry);
  }
  return index;
}

/** Fill in a project's names from the open-project index when it has none. */
function withNames(project: ProjectName | null, index: Map<string, ProjectName>): ProjectName | null {
  if (!project?.projectUuid) return null;
  const known = index.get(project.projectUuid);
  const name = project.name ?? known?.name;
  const friendlyName = project.friendlyName ?? known?.friendlyName;
  return {
    projectUuid: project.projectUuid,
    ...(name ? { name } : {}),
    ...(friendlyName ? { friendlyName } : {}),
  };
}

/**
 * Which project a document uuid belongs to, asked of the document itself.
 *
 * This is the channel `document.current` was missing: when the editor's two
 * layers of focus disagree, `doc.list` and `document.current` both describe the
 * **focused project**, while the active document may belong to another one —
 * and only the document's own info object says which. The type package carries
 * the answer for every kind we can address: `IDMT_SchematicItem.parentProjectUuid`
 * and `IDMT_PcbItem.parentProjectUuid` (`所属工程 UUID`). A schematic *page*
 * uuid is resolved through its schematic, because a page item carries
 * `parentSchematicUuid` and no project.
 *
 * The reads are per-kind and documented as operating "inside the currently open
 * project", so on a real host a **foreign** uuid may legitimately answer
 * nothing. That is a limit of the channel, and it is reported as `null` with
 * the failure named in `notes` rather than guessed at.
 */
async function documentOwnerProject(
  eda: Eda,
  uuid: string,
  notes: string[],
): Promise<ProjectOwner | null> {
  const check = (path: string, info: any): ProjectOwner | null => {
    const projectUuid = plainGet(info, 'parentProjectUuid');
    return typeof projectUuid === 'string' && projectUuid ? { projectUuid, source: path } : null;
  };

  const direct = ['dmt_Pcb.getPcbInfo', 'dmt_Schematic.getSchematicInfo'];
  for (const path of direct) {
    try {
      const info = await settle(requireFn(eda, path)(uuid));
      const found = info ? check(path, info) : null;
      if (found) return found;
    } catch (error) {
      notes.push(`${path}(${uuid}): ${String((error as Error)?.message ?? error)}`);
    }
  }

  // A schematic *page*: page → parent schematic → project.
  const pagePath = 'dmt_Schematic.getSchematicPageInfo';
  try {
    const page: any = await settle(requireFn(eda, pagePath)(uuid));
    const schematicUuid = plainGet(page, 'parentSchematicUuid');
    if (typeof schematicUuid === 'string' && schematicUuid) {
      const schematic: any = await settle(
        requireFn(eda, 'dmt_Schematic.getSchematicInfo')(schematicUuid),
      );
      // The project uuid comes from the *schematic*, and the source says so:
      // naming the page read here would credit the wrong call with the answer.
      const found = schematic
        ? check(`${pagePath} → dmt_Schematic.getSchematicInfo`, schematic)
        : null;
      if (found) return found;
    }
  } catch (error) {
    notes.push(`${pagePath}(${uuid}): ${String((error as Error)?.message ?? error)}`);
  }
  return null;
}

// --------------------------------------------------------------------------
// handlers
// --------------------------------------------------------------------------

/**
 * The `project` box of `document.current`: the `snapshot()` view of the info
 * object **plus** the identity `doc.list` reports for the same project.
 *
 * Both halves are kept. `snapshot` is the only reader that can carry whatever
 * else a host build puts on the box, and the identity keys are what a caller
 * compares against `doc.list`'s `projects[]` row — the two used to disagree
 * exactly here, because `snapshot` cannot see plain properties (see
 * {@link projectIdentity}).
 */
async function readProject(eda: Eda, problems: string[]): Promise<Record<string, unknown> | null> {
  try {
    const info = await requireFn(eda, 'dmt_Project.getCurrentProjectInfo')();
    if (!info) return null;
    return { ...(await snapshot(info, 40, problems)), ...(await projectIdentity(info)) };
  } catch (error) {
    problems.push(
      `project (dmt_Project.getCurrentProjectInfo): ${String((error as Error)?.message ?? error)}`,
    );
    return null;
  }
}

/**
 * `document.current` — what the editor has open.
 *
 * The API exposes *current project*, *current PCB* and *current schematic
 * page* separately but no "which tab is focused" getter, so we report all
 * three plus the tab list and let the caller decide. A project may legitimately
 * have both a schematic and a PCB open.
 */
export const documentCurrent: ActionHandler = async (_params, eda) => {
  // Each of the three info boxes is read through the same guarded path, and a
  // failure is *named*. "All three are null" used to be indistinguishable from
  // "no project is open" — measured 2026-09-14, when the actual cause turned
  // out to be a member read that threw inside `snapshot`.
  const problems: string[] = [];
  const readInfo = async (path: string, label: string) => {
    try {
      const info = await requireFn(eda, path)();
      return info ? await snapshot(info, 40, problems) : null;
    } catch (error) {
      problems.push(`${label} (${path}): ${String((error as Error)?.message ?? error)}`);
      return null;
    }
  };
  // The project box is the one that is *not* only a `snapshot`: this host
  // answers it with plain properties, so a snapshot-only box came back empty
  // on a project `doc.list` could name (measured 2026-09-21). See `readProject`.
  const project = await readProject(eda, problems);
  const pcb = await readInfo('dmt_Pcb.getCurrentPcbInfo', 'pcb');
  const schematicPage = await readInfo('dmt_Schematic.getCurrentSchematicPageInfo', 'schematicPage');

  // The active document, from the same call `doc.list` uses. This is the fix
  // for 2026-09-15: `type` used to come from the tab tree below, whose objects
  // carry no `documentType` on this build, so a schematic page in front was
  // reported as `unknown` while `doc.list` named it correctly.
  const active = await activeDocument(eda, problems);

  let tabs: unknown[] = [];
  try {
    const tree = await requireFn(eda, 'dmt_EditorControl.getSplitScreenTree')();
    tabs = flattenTabs(tree).map((tab) => {
      // The host's tab objects do not spell the document kind `documentType`
      // on this build (measured 2026-09-14: it came back `undefined`). Try the
      // plausible spellings, and carry the object's real key names so the next
      // run can settle it instead of guessing again. **Display only** — see
      // `typeSource`.
      const documentType = tab.documentType ?? tab.documentTypeId ?? tab.type
        ?? tab.documentKind ?? tab.kind;
      return {
        tabId: tab.tabId ?? tab.id,
        title: tab.title ?? tab.name,
        documentType: documentType ?? null,
        ...(documentType === undefined ? { keys: Object.keys(tab) } : {}),
      };
    });
  } catch {
    tabs = [];
  }

  // `type` is kept for callers that already read it, and now means "the kind
  // of the active document" instead of "whatever the tab tree looked like".
  // `page` is folded into `sch` because that is what this field has always
  // said for a schematic page; `active.kind` is the precise one and uses the
  // same vocabulary as `doc.list`.
  const kind = active?.type ?? '';
  const type = active === null
    ? null
    : kind === 'pcb' ? 'pcb' : (kind === 'page' || kind === 'schematic') ? 'sch' : 'unknown';

  return {
    project, pcb, schematicPage,
    active,
    type,
    // Which read produced `type`. Anything but `getCurrentDocumentInfo` is a
    // heuristic and must not be used as a criterion: the tab tree has no
    // document type on this host, so its answer is a guess dressed as data.
    typeSource: active?.source ?? 'none',
    heuristic: active !== null && active.source !== DIRECT_DOCUMENT_SOURCE,
    tabs,
    ...(problems.length ? { problems } : {}),
  };
};

/**
 * The `sch` / `pcb` kind a `document.current`-vocabulary document type maps to,
 * or `null` when it is not a kind a readback can address.
 *
 * `page` and `schematic` are both `sch` because this vocabulary has said so
 * since 004f — a schematic *page* is what a caller reads back, the schematic is
 * its container. Everything else (`symbol`, `project`, `blank`, `home`, and any
 * number this build cannot name, which `documentKind` reports as `unknown`)
 * answers `null`, and `null` is deliberately **not** treated as a mismatch: see
 * the guard in {@link readback}.
 */
function readbackKindOf(type: unknown): 'sch' | 'pcb' | null {
  if (type === 'pcb') return 'pcb';
  if (type === 'page' || type === 'schematic') return 'sch';
  return null;
}

/**
 * `OtherProperty` keys a manufacturer part number can live in, in priority order.
 *
 * `ManufacturerId` wins when the host answers it — that is the field the library
 * fills in. These are the fallbacks the same host uses for hand-entered parts:
 * on `test V4` P43 (2026-11, #87⑤) `snapshot()` folded the attribute map and
 * the readback row lifted neither identity channel into a named top-level key.
 */
const MPN_OTHER_PROPERTY_KEYS = ['Manufacturer Part', 'ManufacturerPart', 'partNumber'];

/**
 * An attribute as text, or `null` when it carries nothing.
 *
 * Blanks carry nothing (`''`, `'   '`), numbers and booleans are their own
 * spelling — a host that stores `Value: 100` means the string `'100'`. Nothing
 * is invented: a missing key answers `null`, never `''`, so a caller can tell
 * "the part has no value" from "this connector could not say".
 */
function attributeText(value: unknown): string | null {
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed ? trimmed : null;
  }
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : null;
  if (typeof value === 'boolean') return String(value);
  return null;
}

/**
 * One `getState_*` read for the identity lift, with the failure kept.
 *
 * `getState` (the `snapshot` walk) is deliberately quiet about a getter that
 * throws — it answers `undefined`, which is right for a summary that must not
 * die on one exotic primitive. Here the read decides a named field, so a throw
 * is recorded in the caller's `readErrors` and counted in `unreadable`, while
 * the row still comes back: one broken attribute must not hide the part.
 */
async function readStateForIdentity(
  item: any, name: string, readErrors: string[],
): Promise<unknown> {
  const member = readMember(item, `getState_${name}`);
  if (member.error !== undefined) {
    readErrors.push(`read getState_${name}: ${member.error}`);
    return undefined;
  }
  if (typeof member.value !== 'function') return undefined;
  try {
    return await settle((member.value as () => unknown).call(item));
  } catch (error) {
    readErrors.push(`read getState_${name}: ${String((error as Error)?.message ?? error)}`);
    return undefined;
  }
}

/**
 * A schematic part's `Value` and manufacturer part number, with their sources.
 *
 * `snapshot` folds `OtherProperty` into `{object: true}` and cuts the walk at 40
 * names, so neither `Value` nor `ManufacturerId` reliably reaches a caller: a
 * live read of P43 answered 15 keys with no value and no MPN anywhere at the
 * top level (#87⑤). The two reads below are therefore taken **by name**, not
 * out of the summary, and the sources are reported so a caller never has to
 * guess which channel answered:
 *
 * 1. `value` ← `OtherProperty['Value']` only (`valueSource: 'OtherProperty'`).
 * 2. `mpn` ← `ManufacturerId` first (`mpnSource: 'ManufacturerId'`), else the
 *    first non-blank of {@link MPN_OTHER_PROPERTY_KEYS}
 *    (`mpnSource: 'OtherProperty'`), else `null`.
 *
 * Every failure degrades to `null` plus a counted read error — never to `''`,
 * and never to a missing row.
 */
async function schPartIdentity(item: any, readErrors: string[]): Promise<{
  value: string | null;
  mpn: string | null;
  valueSource: 'OtherProperty' | null;
  mpnSource: 'ManufacturerId' | 'OtherProperty' | null;
}> {
  const attributes = await readStateForIdentity(item, 'OtherProperty', readErrors);
  const map = attributes !== null && typeof attributes === 'object'
    ? (attributes as Record<string, unknown>)
    : null;
  const readAttribute = (key: string): unknown => {
    if (map === null) return undefined;
    const member = readMember(map, key);
    if (member.error !== undefined) {
      readErrors.push(`read OtherProperty[${JSON.stringify(key)}]: ${member.error}`);
      return undefined;
    }
    return member.value;
  };

  const value = attributeText(readAttribute('Value'));
  const valueSource = value === null ? null : 'OtherProperty' as const;
  const manufacturerId = attributeText(
    await readStateForIdentity(item, 'ManufacturerId', readErrors),
  );
  if (manufacturerId !== null) {
    return { value, mpn: manufacturerId, valueSource, mpnSource: 'ManufacturerId' };
  }
  for (const key of MPN_OTHER_PROPERTY_KEYS) {
    const fallback = attributeText(readAttribute(key));
    if (fallback !== null) {
      return { value, mpn: fallback, valueSource, mpnSource: 'OtherProperty' };
    }
  }
  return { value, mpn: null, valueSource, mpnSource: null };
}

/** Shared readback: every primitive of the current document, summarised. */
async function readback(eda: Eda, kind: 'sch' | 'pcb', params: Record<string, unknown>) {
  const api = kind === 'pcb' ? 'pcb_PrimitiveComponent' : 'sch_PrimitiveComponent';
  const label = kind === 'pcb' ? 'PCB' : 'schematic';
  const components: Array<{ primitiveId: string; [key: string]: unknown }> = [];
  const action = kind === 'pcb' ? 'pcb.readback' : 'sch.readback';

  // 1223: optional filtering / paging / snapshot-hash parameters. Every one is
  // opt-in: a call that passes none of `refs` / `nets` / `offset` / `limit` /
  // `withHash: true` (nor an explicit `uuid`) takes the untouched legacy path
  // below and returns the same keys and values it always did. Invalid values
  // are refused with BAD_REQUEST instead of being silently ignored, and
  // `nets` is refused outright where it cannot be applied.
  const bag: Record<string, unknown> = params ?? {};
  const hasParam = (key: string): boolean => key in bag;
  const readNameSet = (name: 'refs' | 'nets', raw: unknown): string[] => {
    if (!Array.isArray(raw)) {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} params.${name} must be an array of non-empty strings`,
        { param: name },
      );
    }
    if (raw.length > 1000) {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} params.${name} accepts at most 1000 entries (got ${raw.length})`,
        { param: name },
      );
    }
    const out: string[] = [];
    const seen = new Set<string>();
    for (const entry of raw) {
      if (typeof entry !== 'string' || entry.trim() === '') {
        throw new ActionError(
          'BAD_REQUEST',
          `${action} params.${name} must contain non-empty strings only `
            + `(got ${JSON.stringify(entry)})`,
          { param: name },
        );
      }
      if (!seen.has(entry)) {
        seen.add(entry);
        out.push(entry);
      }
    }
    return out;
  };

  let refsFilter: string[] | null = null;
  if (hasParam('refs')) refsFilter = readNameSet('refs', bag.refs);

  let netsFilter: string[] | null = null;
  if (hasParam('nets')) {
    if (kind !== 'pcb') {
      throw new ActionError(
        'BAD_REQUEST',
        'sch.readback does not accept params.nets — the nets filter applies to PCB '
          + 'primitive rows only; filter schematic components by designator with refs, '
          + 'or read a PCB with pcb.readback + includePrimitives: true',
        { param: 'nets', kind },
      );
    }
    if (!params?.includePrimitives) {
      throw new ActionError(
        'BAD_REQUEST',
        'pcb.readback params.nets requires includePrimitives: true — no primitive '
          + 'rows are read otherwise, so the filter would be silently ignored',
        { param: 'nets' },
      );
    }
    netsFilter = readNameSet('nets', bag.nets);
  }

  let pageOffset = 0;
  if (hasParam('offset')) {
    const value = bag.offset;
    if (typeof value !== 'number' || !Number.isInteger(value) || value < 0) {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} params.offset must be a non-negative integer (got ${JSON.stringify(value)})`,
        { param: 'offset' },
      );
    }
    pageOffset = value;
  }

  let pageLimit: number | null = null;
  if (hasParam('limit')) {
    const value = bag.limit;
    if (
      typeof value !== 'number'
      || !Number.isInteger(value)
      || value < 1
      || value > 5000
    ) {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} params.limit must be an integer between 1 and 5000 `
          + `(got ${JSON.stringify(value)})`,
        { param: 'limit' },
      );
    }
    pageLimit = value;
  }

  if (bag.withHash !== undefined && typeof bag.withHash !== 'boolean') {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} params.withHash must be a boolean (got ${JSON.stringify(bag.withHash)})`,
      { param: 'withHash' },
    );
  }

  let requestedUuid: string | null = null;
  if (hasParam('uuid')) {
    if (typeof bag.uuid !== 'string' || bag.uuid.trim() === '') {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} params.uuid must be a non-empty string when given`,
        { param: 'uuid' },
      );
    }
    requestedUuid = bag.uuid.trim();
  }

  const enhanced = refsFilter !== null
    || netsFilter !== null
    || hasParam('offset')
    || hasParam('limit')
    || bag.withHash === true;

  // B4 (527B) — refuse a read aimed at a page the window does not have in
  // front. `getAll()` of the other kind's namespace answers `null` (or a list
  // with null holes) on a window whose focus is elsewhere; the read then either
  // comes back as nothing at all or as a phantom component row, and the user
  // reported it on the real machine as `pcb.readback` failing with
  // `TypeError: Cannot read properties of null (reading 'map')`. Nothing is
  // invented to cover it: the read is refused, and the caller is told which page
  // is actually open.
  //
  // (`pcb.geometry` reporting `bboxes: 0` in the same report is **not** this
  // defect and is not fixed by this: its ids come from its caller, not from
  // here, and it has no page guard of its own — see `outputs/527b/evidence.md`.
  // The first draft of this comment claimed otherwise; the hole sweep caught it.)
  //
  // The guard fires on an **exact** reading only — `activeDocument`'s direct
  // getter, the same string `document.current` reports as `typeSource` — and
  // only when that reading maps to one of the two kinds this action can read
  // *and* is not the one asked for. An unknown or unnamed type is not evidence,
  // so it does not refuse: a heuristic answer (the per-kind fallbacks) cannot
  // tell "a PCB is open" from "a PCB exists", and turning it into a refusal
  // would block reads that work today.
  //
  // "Direct but unnamed" is the one combination that used to be silent, and it
  // is named below instead (527B F1): if the type could not be read at all, the
  // caller is told that the guard did not run, rather than getting a read that
  // looks as checked as any other.
  //
  // The code is `PAGE_MISMATCH`, the one this connector already uses for "the
  // document you named is not the one in front" (`guardPage` / `guardPcb` /
  // `pcb.export_fab` / `pcb.drc_ruleset`, and the refusals `bridge/protocol.py`
  // documents for them). A second name for the same fact is the 「one concept,
  // two keys」 mistake the 516 feedback caught: two codes mean two switch arms to
  // keep in step, and a caller that matches only one of them silently reads a
  // refusal as a payload.
  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  if (requestedUuid !== null && active?.uuid !== requestedUuid) {
    // Fail-closed page guard: a named document that is not the focused one is
    // refused before any namespace is read, so no other page's rows can be
    // returned under the requested name.
    throw new ActionError(
      'DOC_NOT_ACTIVE',
      `${action} reads the focused document only, and asked for uuid ${requestedUuid} `
        + `while the active document is ${active?.uuid ?? '(none)'} — focus the document `
        + `you meant (doc.open / doc.focus) and read again, or omit uuid to read whatever is active`,
      { uuid: requestedUuid, activeUuid: active?.uuid ?? null, kind },
    );
  }
  const activeKind = active === null ? null : readbackKindOf(active.type);
  if (
    active !== null
    && active.source === DIRECT_DOCUMENT_SOURCE
    && active.type === 'unknown'
  ) {
    problems.push(
      'the active document was named by the host but its type could not be read, '
        + `so this ${label} read was not checked against the focused page — the `
        + 'refusal that a wrong-page read gets cannot fire on an unnamed type',
    );
  }
  if (
    active !== null
    && active.source === DIRECT_DOCUMENT_SOURCE
    && activeKind !== null
    && activeKind !== kind
  ) {
    const activeLabel = activeKind === 'pcb' ? 'PCB' : 'schematic page';
    throw new ActionError(
      'PAGE_MISMATCH',
      `${action} reads the ${label} page, but the active document is a `
        + `${activeLabel} (${active.uuid}) — bring the ${label} page to the front `
        + `(doc.focus, or doc.open if it is not open) and call ${action} again`,
      { kind, active: { uuid: active.uuid, type: active.type }, source: active.source },
    );
  }

  let items: any[] = [];
  let nullEntries = 0;
  try {
    // `?? []` because a host with no page of this kind to hand over answers
    // `null` rather than an array, and `.filter(Boolean)` because a null hole
    // used to become a **component row with every field null** (a phantom
    // part, `primitiveId: ''`, that a review would count as a placement).
    // The holes are then **counted** below instead of vanishing: a null entry
    // is a fact about the host, and dropping it silently is how a caller ends
    // up reporting a measurement it never took.
    const raw: unknown[] = ((await requireFn(eda, `${api}.getAll`)()) ?? []) as unknown[];
    items = raw.filter(Boolean) as any[];
    nullEntries = raw.length - items.length;
  } catch (error) {
    if (isActionError(error)) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `cannot read ${label} components: ${error.message}`,
        { kind },
      );
    }
    throw error;
  }

  const unreadable: string[] = [];
  const readErrors: string[] = [];
  if (nullEntries > 0) {
    unreadable.push(
      `${nullEntries} entr${nullEntries === 1 ? 'y' : 'ies'} of ${api}.getAll() came back null `
        + '(the host had no primitive to hand over there)',
    );
  }
  for (const item of items) {
    let fields: Record<string, unknown>;
    try {
      fields = await snapshot(item, 40, readErrors);
    } catch (error) {
      // One exotic primitive must not cost the whole readback: report it as a
      // row the caller can see, the same rule the geometry dump follows.
      unreadable.push(String((error as Error)?.message ?? error));
      continue;
    }
    const identity = kind === 'sch' ? await schPartIdentity(item, readErrors) : null;
    components.push({
      primitiveId: String(fields.PrimitiveId ?? ''),
      designator: fields.Designator ?? null,
      name: fields.Name ?? null,
      footprint: fields.Footprint ?? null,
      supplier: fields.Supplier ?? null,
      supplierId: fields.SupplierId ?? null,
      manufacturer: fields.Manufacturer ?? null,
      x: fields.X ?? null,
      y: fields.Y ?? null,
      rotation: fields.Rotation ?? null,
      ...(kind === 'sch' ? { net: fields.Net ?? null } : { layer: fields.Layer ?? null }),
      // #87⑤: schematic rows carry `value` / `mpn` / `valueSource` /
      // `mpnSource`. PCB rows do **not** — their shape is frozen for the layer
      // and footprint consumers, so the lift is keyed on the kind, not on
      // whether a component happens to have attributes.
      ...(identity ?? {}),
      fields,
    });
  }

  // Primitives beyond components are the part of the review that needs the
  // copper/wire layer. They are opt-in because they are the expensive call.
  let primitives: unknown[] = [];
  if (params.includePrimitives) {
    primitives = await readOtherPrimitives(eda, kind);
  }

  // 1223: everything below is derived from the **whole** read above. Both
  // arrays are the rows exactly as read, before any refs/nets filter or
  // paging slice; `snapshotHash` is taken over these full arrays, so two pages
  // of one unchanged read hash identically and any changed row changes it.
  const wholeComponents = components;
  const wholePrimitives = primitives;

  let keptComponents = wholeComponents;
  if (refsFilter !== null) {
    for (const row of wholeComponents) {
      if (!('designator' in row)) {
        throw new ActionError(
          'CONNECTOR_ERROR',
          `${action} produced a component row with no designator field, so refs cannot be matched`,
          { kind },
        );
      }
    }
    const wanted = new Set(refsFilter);
    keptComponents = wholeComponents.filter(
      (row) => typeof row.designator === 'string' && wanted.has(row.designator),
    );
  }

  let keptPrimitives = wholePrimitives;
  if (netsFilter !== null) {
    const wanted = new Set(netsFilter);
    const isMeta = (row: unknown): boolean =>
      row !== null && typeof row === 'object' && '__meta' in (row as Record<string, unknown>);
    const metaRows = wholePrimitives.filter(isMeta);
    const matchedRows = wholePrimitives.filter((row) => {
      if (row === null || typeof row !== 'object' || isMeta(row)) return false;
      const fields = (row as { fields?: unknown }).fields;
      if (fields === null || typeof fields !== 'object') return false;
      const net = (fields as Record<string, unknown>).Net;
      // A row whose Net is absent or not a string (and the leading __meta row)
      // never matches: missing evidence is not a wildcard.
      return typeof net === 'string' && wanted.has(net);
    });
    keptPrimitives = [...metaRows, ...matchedRows];
  }

  const totalComponents = keptComponents.length;
  const pageComponents = keptComponents.slice(
    pageOffset,
    pageLimit === null ? undefined : pageOffset + pageLimit,
  );
  const nextOffset = pageOffset + pageComponents.length < totalComponents
    ? pageOffset + pageComponents.length
    : null;

  let snapshotHash: string | undefined;
  if (enhanced) {
    const hashInput = {
      kind,
      components: wholeComponents,
      ...(params.includePrimitives ? { primitives: wholePrimitives } : {}),
    };
    snapshotHash = sha256HexUtf8(JSON.stringify(hashInput));
  }

  return {
    kind,
    components: enhanced ? pageComponents : wholeComponents,
    primitives: enhanced ? keptPrimitives : wholePrimitives,
    componentCount: (enhanced ? pageComponents : wholeComponents).length,
    ...(enhanced
      ? {
          totalComponents,
          offset: pageOffset,
          nextOffset,
          snapshotHash,
        }
      : {}),
    // 527B F3: the focus reading travels with the answer, the way
    // `document.current` sends its own. Without it, "the host could not say
    // which document is in front" and "I confirmed it is this board" came back
    // as the same shape, and the difference — whether the page guard ran at
    // all — was invisible to the caller.
    ...(problems.length ? { problems } : {}),
    ...(unreadable.length || readErrors.length
      ? {
          // A **count**, deliberately: `unreadable` in `pcb.geometry` /
          // `pcb.drc_ruleset` is a list of reasons and this is not that field
          // (the sweep called the two out, 527B F5). The first reason rides in
          // `reason`; per-row reasons are not preserved here by design.
          unreadable: unreadable.length + readErrors.length,
          reason: unreadable[0] ?? readErrors[0],
        }
      : {}),
  };
}

/**
 * Read the non-component primitives of the open document.
 *
 * Which namespaces exist differs between schematic and PCB, so each is tried
 * in turn and the ones that are missing are reported rather than thrown.
 */
async function readOtherPrimitives(eda: Eda, kind: 'sch' | 'pcb') {
  const namespaces =
    kind === 'pcb'
      ? ['pcb_PrimitivePad', 'pcb_PrimitiveLine', 'pcb_PrimitiveVia', 'pcb_PrimitiveArc',
         'pcb_PrimitiveFill', 'pcb_PrimitivePour', 'pcb_PrimitiveRegion', 'pcb_PrimitiveString']
      : ['sch_PrimitiveWire', 'sch_PrimitiveBus', 'sch_PrimitivePin', 'sch_PrimitiveNetLabel' as string,
         'sch_PrimitiveText', 'sch_PrimitiveCircle', 'sch_PrimitiveRectangle'];

  const out: unknown[] = [];
  const unavailable: string[] = [];
  let nullEntries = 0;
  for (const ns of namespaces) {
    const getAll = (eda as any)?.[ns]?.getAll;
    if (typeof getAll !== 'function') {
      unavailable.push(ns);
      continue;
    }
    let items: any[] = [];
    try {
      // `?? []` and the same null-hole accounting the component path does
      // (527B F4): a namespace that answers `[null, {…}]` used to turn the hole
      // into a row with every field empty — a phantom primitive a review would
      // count as a placed object, and `__meta.returned` counted it too.
      const raw: unknown[] = ((await getAll.call((eda as any)[ns])) ?? []) as unknown[];
      items = raw.filter(Boolean) as any[];
      nullEntries += raw.length - items.length;
    } catch {
      unavailable.push(ns);
      continue;
    }
    for (const item of items) {
      const fields = await snapshot(item);
      out.push({ namespace: ns, primitiveId: String(fields.PrimitiveId ?? ''), fields });
    }
  }
  return [{ __meta: {
    unavailable,
    returned: out.length,
    ...(nullEntries ? { nullEntries } : {}),
  } }, ...out];
}

/**
 * `lib.symbol.get` — one library symbol, dumped whole (read-only).
 *
 * A recon action, and the only honest way to answer "does the *library* path
 * expose pin geometry?". Every other route was measured dead on this host
 * (2026-09-14): `sch_PrimitivePin.getAll()` is empty on a schematic page, a
 * component's `Symbol` state is `{}`, and the netlist carries no coordinates.
 * But that only rules out the *canvas* path — nobody had ever looked at the
 * library path, and "we could not find it" is not evidence that it is absent.
 *
 * So: call `lib_Symbol.get` and return whatever comes back, deep-dumped and
 * guarded. If the answer has pins in it, F3 becomes possible; if it does not,
 * we can finally say so with a measurement instead of an inference.
 */
export const libSymbolGet: ActionHandler = async (params, eda) => {
  const uuid = typeof params?.uuid === 'string' ? params.uuid.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'lib.symbol.get needs a uuid');
  }
  const libraryUuid = typeof params?.libraryUuid === 'string' && params.libraryUuid
    ? params.libraryUuid
    : undefined;

  const nsRead = readMember(eda, 'lib_Symbol');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Symbol is not available in this editor version (${nsRead.error ?? 'absent'})`,
      { path: 'lib_Symbol' },
    );
  }
  const getRead = readMember(ns, 'get');
  const get = getRead.value;
  if (typeof get !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Symbol.get is not available (${getRead.error ?? 'not a function'})`,
      { path: 'lib_Symbol.get' },
    );
  }

  const errors: string[] = [];
  let item: any;
  try {
    item = await settle(get.call(ns, uuid, libraryUuid));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `lib_Symbol.get(${uuid}) threw: ${String((error as Error)?.message ?? error)}`,
      { uuid, libraryUuid: libraryUuid ?? null },
    );
  }
  const dumped = item === undefined || item === null
    ? null
    : await deepDump(item, 0, 6, 512, errors);
  return {
    uuid,
    libraryUuid: libraryUuid ?? null,
    found: item !== undefined && item !== null,
    item: dumped,
    ...(errors.length ? { readErrors: errors } : {}),
  };
};

/**
 * `lib.device.get` — one library device, dumped whole (read-only).
 *
 * The second half of the geometry recon: `lib_Symbol.get` needs a *library*
 * symbol uuid, and the only way to obtain one for a device is
 * `lib_Device.get(...).association.symbol` — the netlist's `Symbol` property
 * is a project-local document uuid, measured 2026-09-14 (`lib_Symbol.get` on
 * it answered `found: false` both with and without the library uuid).
 */
export const libDeviceGet: ActionHandler = async (params, eda) => {
  const uuid = typeof params?.uuid === 'string' ? params.uuid.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'lib.device.get needs a uuid');
  }
  const libraryUuid = typeof params?.libraryUuid === 'string' && params.libraryUuid
    ? params.libraryUuid
    : undefined;

  const nsRead = readMember(eda, 'lib_Device');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Device is not available in this editor version (${nsRead.error ?? 'absent'})`,
      { path: 'lib_Device' },
    );
  }
  const getRead = readMember(ns, 'get');
  const get = getRead.value;
  if (typeof get !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Device.get is not available (${getRead.error ?? 'not a function'})`,
      { path: 'lib_Device.get' },
    );
  }

  const errors: string[] = [];
  let item: any;
  try {
    item = await settle(get.call(ns, uuid, libraryUuid));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `lib_Device.get(${uuid}) threw: ${String((error as Error)?.message ?? error)}`,
      { uuid, libraryUuid: libraryUuid ?? null },
    );
  }
  const dumped = item === undefined || item === null
    ? null
    : await deepDump(item, 0, 6, 512, errors);
  return {
    uuid,
    libraryUuid: libraryUuid ?? null,
    found: item !== undefined && item !== null,
    item: dumped,
    ...(errors.length ? { readErrors: errors } : {}),
  };
};

/**
 * `sch.component_pins` — the placed pins of one component, with geometry.
 *
 * This is the **seventh path** to a pin that the six-path table had missed,
 * and the one that decides whether F3 is implementable: the type package
 * declares `SCH_PrimitiveComponent.getAllPinsByPrimitiveId(primitiveId)`
 * returning "器件引脚图元" (`ISCH_PrimitiveComponentPin`) — x/y/pinNumber/
 * pinName/rotation/pinLength for the pins of a *placed* component, `@beta`
 * with no "ADD since v4" marker. Read-only by design: the whole point is to
 * measure the host without touching the page.
 */
export const schComponentPins: ActionHandler = async (params, eda) => {
  const primitiveId = typeof params?.primitiveId === 'string'
    ? params.primitiveId.trim()
    : '';
  if (!primitiveId) {
    throw new ActionError('BAD_REQUEST', 'sch.component_pins needs a primitiveId');
  }
  const errors: string[] = [];

  const nsRead = readMember(eda, 'sch_PrimitiveComponent');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveComponent is not available (${nsRead.error ?? 'absent'})`,
      { path: 'sch_PrimitiveComponent' },
    );
  }
  const fnRead = readMember(ns, 'getAllPinsByPrimitiveId');
  const getAllPins = fnRead.value;
  if (typeof getAllPins !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveComponent.getAllPinsByPrimitiveId is not available `
        + `(${fnRead.error ?? 'not a function'})`,
      { path: 'sch_PrimitiveComponent.getAllPinsByPrimitiveId' },
    );
  }

  let pins: any;
  try {
    pins = await settle(getAllPins.call(ns, primitiveId));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `getAllPinsByPrimitiveId(${primitiveId}) threw: `
        + `${String((error as Error)?.message ?? error)}`,
      { primitiveId },
    );
  }
  const list = Array.isArray(pins) ? pins : [];
  const out: unknown[] = [];
  // The accessors the type package declares for 器件引脚图元. Read first, then
  // **called** — a plain member read only proves the method exists, it does
  // not hand over the coordinate (probes must be as strong as the conclusion).
  const ACCESSORS = [
    'getState_X', 'getState_Y', 'getState_PinNumber', 'getState_PinName',
    'getState_Rotation', 'getState_PinLength', 'getState_PrimitiveId',
    'getState_NoConnected', 'getState_PinType',
  ] as const;
  for (const pin of list) {
    const row: Record<string, unknown> = {};
    for (const accessor of ACCESSORS) {
      const member = readMember(pin, accessor);
      if (member.error !== undefined) {
        errors.push(`${accessor}: ${member.error}`);
        continue;
      }
      if (typeof member.value !== 'function') continue;
      try {
        row[accessor.replace(/^getState_/, '')] =
          await settle((member.value as () => unknown).call(pin));
      } catch (error) {
        errors.push(`call ${accessor}: ${String((error as Error)?.message ?? error)}`);
      }
    }
    out.push(row);
  }
  return {
    primitiveId,
    declared: 'SCH_PrimitiveComponent.getAllPinsByPrimitiveId',
    returned: list.length,
    pins: out,
    ...(pins === undefined ? { note: 'the host answered undefined' } : {}),
    ...(errors.length ? { readErrors: errors } : {}),
  };
};

/**
 * `sch.set_pin_no_connected` — one placed pin's NoConnected flag, nothing else.
 *
 * The F1/STM32G431 rebuild needs 22 real NC crosses on U1, and the bridge had
 * no write for the flag: `sch.component_pins` reads `NoConnected`,
 * `sch.modify_primitive` writes pose only, and `sch.set_component_attribute`
 * reaches component attributes, not a 器件引脚图元. This is the narrow action
 * the only property that changes is `noConnected` — one of the two writable
 * members the type package declares on a pin (the other is `pinNumber`) —
 * after the caller's identity claims have been checked against the **parent
 * component's own** pin list.
 *
 * Why the parent read is mandatory: a bare id handed to `modify` writes
 * whatever primitive that id names, and "the first pin" is not "the pin the
 * caller meant". The handler re-reads
 * `sch_PrimitiveComponent.getAllPinsByPrimitiveId(parentPrimitiveId)` and
 * requires `primitiveId` to be one of its pins, that pin's `PinNumber` to equal
 * `expectedPinNumber`, and — when given — its current `NoConnected` to equal
 * `expectedNoConnected`. Any mismatch is an error with **zero writes**; a
 * missing parent or pin is `NOT_FOUND`, and an unreadable pin id is
 * `CONNECTOR_ERROR` because absence cannot be claimed from a failed read.
 *
 * The pin's **current x/y** are read from that same list and repeated in the
 * `modify` property. That is a host workaround, not a caller-facing capability:
 * V4.1.100 measured `modify(id, { noConnected: true })` recomputing the pin
 * position — R pin2 moved (520,500) → (520,-500) and the NC cross rendered
 * off-page, and restoring the flag restored the coordinate — so the pre-write
 * values are passed back unchanged to keep the host from recalculating them.
 * The caller still cannot pass x/y/net: those parameters are refused by name,
 * and a pin whose coordinates cannot be read is refused *before* the write.
 *
 * `applied` is not the host's answer. `modify` may return `undefined` and land
 * anyway (measured for components, 2026-09-13), so success is decided by a
 * fresh parent-pin read: both the flag and the coordinates must read back
 * equal. A moved pin is never success — the cross would be off-page — so an
 * x/y mismatch is `CONNECTOR_ERROR` with `applied: false` and `mismatched`,
 * alongside the non-boolean/unequal `NoConnected` case.
 */
export const schSetPinNoConnected: ActionHandler = async (params, eda) => {
  const pageUuid = requiredString(params, 'pageUuid');
  const parentPrimitiveId = requiredString(params, 'parentPrimitiveId');
  const primitiveId = requiredString(params, 'primitiveId');
  const expectedPinNumber = requiredString(params, 'expectedPinNumber');
  const rawNoConnected = params?.noConnected;
  // Strict: `0` / `'false'` / `null` are not "no connection". The flag is the
  // whole request, so a coerced value would be a state nobody asked for.
  if (typeof rawNoConnected !== 'boolean') {
    throw new ActionError('BAD_REQUEST', 'params.noConnected must be a boolean', {
      param: 'noConnected',
      value: rawNoConnected === undefined ? null : rawNoConnected,
    });
  }
  const noConnected = rawNoConnected;
  let expectedNoConnected: boolean | undefined;
  if ('expectedNoConnected' in (params ?? {})) {
    const raw = params.expectedNoConnected;
    if (typeof raw !== 'boolean') {
      throw new ActionError(
        'BAD_REQUEST',
        'params.expectedNoConnected must be a boolean when provided',
        { param: 'expectedNoConnected', value: raw === undefined ? null : raw },
      );
    }
    expectedNoConnected = raw;
  }
  const allowed = new Set([
    'pageUuid', 'parentPrimitiveId', 'primitiveId', 'expectedPinNumber',
    'noConnected', 'expectedNoConnected',
  ]);
  const unexpected = Object.keys(params ?? {}).filter((key) => !allowed.has(key));
  if (unexpected.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `sch.set_pin_no_connected writes only noConnected — refusing ${unexpected.join(', ')}; `
        + 'the pin coordinates are preserved internally, not accepted from the caller',
      { unexpected },
    );
  }

  await guardPage(eda, pageUuid);

  const componentNsRead = readMember(eda, 'sch_PrimitiveComponent');
  const componentNs = componentNsRead.value;
  if (componentNsRead.error !== undefined || !componentNs || typeof componentNs !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveComponent is not available (${componentNsRead.error ?? 'absent'})`,
      { path: 'sch_PrimitiveComponent' },
    );
  }
  const getAllRead = readMember(componentNs, 'getAllPinsByPrimitiveId');
  const getAllPins = getAllRead.value;
  if (typeof getAllPins !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveComponent.getAllPinsByPrimitiveId is not available `
        + `(${getAllRead.error ?? 'not a function'})`,
      { path: 'sch_PrimitiveComponent.getAllPinsByPrimitiveId' },
    );
  }

  // Parent existence is proved when the host exposes `get`; the pin list below
  // is the membership proof either way, so a host without `get` is not asked
  // to satisfy a stricter contract than `sch.component_pins` did.
  const parentGetRead = readMember(componentNs, 'get');
  const parentGet = parentGetRead.value;
  if (typeof parentGet === 'function') {
    let parent: any;
    try {
      parent = await settle(parentGet.call(componentNs, parentPrimitiveId));
    } catch (error) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `sch_PrimitiveComponent.get(${parentPrimitiveId}) threw: `
          + `${String((error as Error)?.message ?? error)} — nothing was written`,
        { pageUuid, parentPrimitiveId },
      );
    }
    if (parent === undefined || parent === null) {
      throw new ActionError(
        'NOT_FOUND',
        `component ${parentPrimitiveId} is not on page ${pageUuid} — nothing was written`,
        { pageUuid, parentPrimitiveId },
      );
    }
  }

  const readParentPins = async (
    phase: 'before' | 'after',
  ): Promise<{ pins: any[] | null; error: string }> => {
    let listed: any;
    try {
      listed = await settle(getAllPins.call(componentNs, parentPrimitiveId));
    } catch (error) {
      return {
        pins: null,
        error: `getAllPinsByPrimitiveId(${parentPrimitiveId}) threw during ${phase}: `
          + `${String((error as Error)?.message ?? error)}`,
      };
    }
    if (!Array.isArray(listed)) {
      return {
        pins: null,
        error: `getAllPinsByPrimitiveId(${parentPrimitiveId}) answered `
          + `${listed === undefined ? 'undefined' : typeof listed} instead of an array during ${phase}`,
      };
    }
    return { pins: listed, error: '' };
  };

  /**
   * Locate exactly `primitiveId` in the parent's list and read its identity
   * fields plus the current coordinates the write must repeat unchanged.
   */
  const readPin = async (pins: any[]) => {
    const errors: string[] = [];
    const ids: string[] = [];
    let target: any;
    for (const pin of pins) {
      const idRead = readMember(pin, 'getState_PrimitiveId');
      if (typeof idRead.value !== 'function') {
        errors.push(`getState_PrimitiveId unavailable${idRead.error ? `: ${idRead.error}` : ''}`);
        continue;
      }
      let idValue: unknown;
      try {
        idValue = await settle((idRead.value as () => unknown).call(pin));
      } catch (error) {
        errors.push(`getState_PrimitiveId threw: ${String((error as Error)?.message ?? error)}`);
        continue;
      }
      const id = String(idValue ?? '');
      ids.push(id);
      if (id === primitiveId) {
        target = pin;
        break;
      }
    }
    if (!target) {
      return { found: false, pinNumber: null, noConnected: null, x: null, y: null, errors, ids };
    }

    let pinNumber: string | null = null;
    const numberRead = readMember(target, 'getState_PinNumber');
    if (typeof numberRead.value === 'function') {
      try {
        const value = await settle((numberRead.value as () => unknown).call(target));
        if (typeof value === 'string') pinNumber = value;
        else errors.push(`PinNumber is ${value === undefined ? 'undefined' : typeof value}, not a string`);
      } catch (error) {
        errors.push(`getState_PinNumber threw: ${String((error as Error)?.message ?? error)}`);
      }
    } else {
      errors.push(`getState_PinNumber unavailable${numberRead.error ? `: ${numberRead.error}` : ''}`);
    }

    let current: boolean | null = null;
    const ncRead = readMember(target, 'getState_NoConnected');
    if (typeof ncRead.value === 'function') {
      try {
        const value = await settle((ncRead.value as () => unknown).call(target));
        if (typeof value === 'boolean') current = value;
        else errors.push(`NoConnected is ${value === undefined ? 'undefined' : typeof value}, not a boolean`);
      } catch (error) {
        errors.push(`getState_NoConnected threw: ${String((error as Error)?.message ?? error)}`);
      }
    } else {
      errors.push(`getState_NoConnected unavailable${ncRead.error ? `: ${ncRead.error}` : ''}`);
    }

    // V4.1.100: `modify(id, {noConnected})` re-derives the pin position. The
    // pre-write x/y are read here, required to be finite, and passed back so
    // the host keeps them; this is not a caller-writable coordinate.
    const readCoord = async (state: string, label: string): Promise<number | null> => {
      const member = readMember(target, state);
      if (typeof member.value !== 'function') {
        errors.push(`${state} unavailable${member.error ? `: ${member.error}` : ''}`);
        return null;
      }
      try {
        const value = await settle((member.value as () => unknown).call(target));
        if (typeof value === 'number' && Number.isFinite(value)) return value;
        errors.push(`${label} is ${value === undefined ? 'undefined' : String(value)}, not a finite number`);
        return null;
      } catch (error) {
        errors.push(`${state} threw: ${String((error as Error)?.message ?? error)}`);
        return null;
      }
    };
    const x = await readCoord('getState_X', 'X');
    const y = await readCoord('getState_Y', 'Y');

    return { found: true, pinNumber, noConnected: current, x, y, errors, ids };
  };

  const beforePins = await readParentPins('before');
  if (!beforePins.pins) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${beforePins.error} — the parent's pin set is unknown; nothing was written`,
      { pageUuid, parentPrimitiveId },
    );
  }
  const beforePin = await readPin(beforePins.pins);
  if (!beforePin.found) {
    if (beforePin.errors.length) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `pin ${primitiveId} was not found in component ${parentPrimitiveId}, but `
          + `${beforePin.errors.length} pin id(s) could not be read — absence cannot be `
          + 'claimed; nothing was written',
        { pageUuid, parentPrimitiveId, primitiveId, pinIds: beforePin.ids, readErrors: beforePin.errors },
      );
    }
    throw new ActionError(
      'NOT_FOUND',
      `pin ${primitiveId} is not a pin of component ${parentPrimitiveId} on page ${pageUuid} `
        + `(the parent lists ${beforePin.ids.length} pin(s)) — nothing was written`,
      { pageUuid, parentPrimitiveId, primitiveId, pinIds: beforePin.ids },
    );
  }
  const before = {
    pinNumber: beforePin.pinNumber,
    noConnected: beforePin.noConnected,
    x: beforePin.x,
    y: beforePin.y,
  };
  if (
    before.pinNumber === null || before.noConnected === null
    || before.x === null || before.y === null
  ) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `pin ${primitiveId} of component ${parentPrimitiveId} cannot be identified, or its `
        + `NoConnected / coordinates read (${beforePin.errors.join('; ')}) — nothing was written`,
      { pageUuid, parentPrimitiveId, primitiveId, before, readErrors: beforePin.errors },
    );
  }
  const identityMismatches: Array<{ field: string; expected: unknown; actual: unknown }> = [];
  if (before.pinNumber !== expectedPinNumber) {
    identityMismatches.push({
      field: 'pinNumber', expected: expectedPinNumber, actual: before.pinNumber,
    });
  }
  if (expectedNoConnected !== undefined && before.noConnected !== expectedNoConnected) {
    identityMismatches.push({
      field: 'noConnected', expected: expectedNoConnected, actual: before.noConnected,
    });
  }
  if (identityMismatches.length) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `pin ${primitiveId} is not the one this call described `
        + `(${identityMismatches.map((m) => `${m.field}: expected ${JSON.stringify(m.expected)}, `
          + `found ${JSON.stringify(m.actual)}`).join('; ')}) — nothing was written`,
      {
        pageUuid, parentPrimitiveId, primitiveId, expectedPinNumber,
        expectedNoConnected: expectedNoConnected ?? null, before,
        mismatched: identityMismatches,
      },
    );
  }

  // `modify` is resolved *before* the write: a host without it must be refused
  // as a structural fact, not take a call and report a hopeful answer. An old
  // connector has no handler at all, so the daemon answers UNKNOWN_ACTION
  // instead of this action claiming success.
  const pinNsRead = readMember(eda, 'sch_PrimitivePin');
  const pinNs = pinNsRead.value;
  if (pinNsRead.error !== undefined || !pinNs || typeof pinNs !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitivePin is not available (${pinNsRead.error ?? 'absent'}) — nothing was written`,
      { path: 'sch_PrimitivePin' },
    );
  }
  const modifyRead = readMember(pinNs, 'modify');
  const modify = modifyRead.value;
  if (typeof modify !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitivePin.modify is not available (${modifyRead.error ?? 'not a function'}) — `
        + 'this connector cannot write NoConnected',
      { path: 'sch_PrimitivePin.modify' },
    );
  }

  let returned: any;
  let modifyError = '';
  try {
    // One id and one property object. Only `noConnected` changes; x/y are the
    // pre-write values repeated because the host re-derives the pose from a
    // modify that omits them (V4.1.100 measured the pin jumping to -y). No net,
    // no parent id, and nothing merged from `params`.
    returned = await settle(modify.call(pinNs, primitiveId, {
      noConnected,
      x: before.x,
      y: before.y,
    }));
  } catch (error) {
    // A throw is not proof of "did not happen" — the fresh read below decides.
    modifyError = `${(error as Error)?.name ?? 'Error'}: ${String((error as Error)?.message ?? error)}`;
  }

  const afterPins = await readParentPins('after');
  const mismatched: Array<{ field: string; expected: unknown; actual: unknown; error?: string }> = [];
  let after: boolean | null = null;
  let afterCoordinates: { x: number | null; y: number | null } | null = null;
  if (!afterPins.pins) {
    mismatched.push({
      field: 'noConnected', expected: noConnected, actual: null,
      error: `${afterPins.error} — the write cannot be confirmed`,
    });
  } else {
    const afterPin = await readPin(afterPins.pins);
    if (!afterPin.found) {
      mismatched.push({
        field: 'noConnected', expected: noConnected, actual: null,
        error: `pin ${primitiveId} is no longer in the parent's list`
          + (afterPin.errors.length ? `; ${afterPin.errors.join('; ')}` : ''),
      });
    } else {
      afterCoordinates = { x: afterPin.x, y: afterPin.y };
      if (afterPin.noConnected === null) {
        mismatched.push({
          field: 'noConnected', expected: noConnected, actual: null,
          error: `NoConnected is unreadable after the write (${afterPin.errors.join('; ')})`,
        });
      } else {
        after = afterPin.noConnected;
        if (after !== noConnected) {
          mismatched.push({ field: 'noConnected', expected: noConnected, actual: after });
        }
      }
      // The coordinate is half of the promise: V4.1.100 rendered an NC cross
      // off-page when the pin moved, so a write that applies the flag but moves
      // the pin is not success. Both values were read from the same after-list.
      for (const axis of ['x', 'y'] as const) {
        const want = before[axis];
        const got = afterPin[axis];
        if (got === null) {
          mismatched.push({
            field: axis, expected: want, actual: null,
            error: `${axis.toUpperCase()} is unreadable after the write (${afterPin.errors.join('; ')})`,
          });
        } else if (got !== want) {
          mismatched.push({ field: axis, expected: want, actual: got });
        }
      }
    }
  }
  const applied = after !== null && after === noConnected && mismatched.length === 0;

  let returnedKind: string | null = null;
  try {
    returnedKind = returned == null ? null : typeof returned;
  } catch {
    returnedKind = 'unreadable';
  }
  const result = {
    pageUuid,
    parentPrimitiveId,
    primitiveId,
    pinNumber: before.pinNumber,
    before: before.noConnected,
    requested: noConnected,
    after,
    coordinatesBefore: { x: before.x, y: before.y },
    coordinatesAfter: afterCoordinates,
    applied,
    mismatched,
    ...(returnedKind ? { returned: returnedKind } : {}),
    ...(modifyError ? { modifyError } : {}),
  };
  if (!applied) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `pin ${primitiveId} did not take the requested state with its coordinates unchanged `
        + `(NoConnected=${String(noConnected)}, x=${String(before.x)}, y=${String(before.y)}) `
        + `(${mismatched.map((m) => `${m.field}: expected ${JSON.stringify(m.expected)}, `
          + `read back ${JSON.stringify(m.actual)}`).join('; ')})`
        + (modifyError ? `; modify reported ${modifyError}` : ''),
      result,
    );
  }
  return {
    ...result,
    ...(returned == null
      ? { note: 'modify returned undefined, but a fresh parent-pin read shows the requested '
        + 'NoConnected and the same coordinates — the write landed anyway' }
      : {}),
    ...(modifyError
      ? { note: 'modify threw, but a fresh parent-pin read shows the requested NoConnected and '
        + 'the same coordinates — not a failure' }
      : {}),
  };
};

/**
 * `lib.footprint.get` — one library footprint, dumped whole (read-only).
 *
 * The instrument §G asks for twice over: it turns the netlist's footprint
 * *uuid* back into the package name the diff needs to compare like for like,
 * and it is how R24/R27's replacement is verified — "is the placed part really
 * 0402?" is answered by reading this name, not by trusting the keyword search.
 */
export const libFootprintGet: ActionHandler = async (params, eda) => {
  const uuid = typeof params?.uuid === 'string' ? params.uuid.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'lib.footprint.get needs a uuid');
  }
  const libraryUuid = typeof params?.libraryUuid === 'string' && params.libraryUuid
    ? params.libraryUuid
    : undefined;
  const errors: string[] = [];
  const nsRead = readMember(eda, 'lib_Footprint');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Footprint is not available (${nsRead.error ?? 'absent'})`,
      { path: 'lib_Footprint' },
    );
  }
  const getRead = readMember(ns, 'get');
  const get = getRead.value;
  if (typeof get !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Footprint.get is not available (${getRead.error ?? 'not a function'})`,
      { path: 'lib_Footprint.get' },
    );
  }
  let item: any;
  try {
    item = await settle(get.call(ns, uuid, libraryUuid));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `lib_Footprint.get(${uuid}) threw: ${String((error as Error)?.message ?? error)}`,
      { uuid },
    );
  }
  const dumped = item === undefined || item === null
    ? null
    : await deepDump(item, 0, 4, 512, errors);
  const name = dumped && typeof dumped === 'object'
    ? String((dumped as Record<string, unknown>).name ?? '')
    : '';
  return {
    uuid,
    libraryUuid: libraryUuid ?? null,
    found: item !== undefined && item !== null,
    name,
    item: dumped,
    ...(errors.length ? { readErrors: errors } : {}),
  };
};

/**
 * `sch.set_component_attribute` — write schematic attributes on a placed
 * component (`Value`, `Supplier Footprint`, …), in **one** call, then read
 * them back.
 *
 * Two measurements shape this action.
 *
 * 1. `modify`'s `otherProperty` is a **whole-map replacement, not a merge**:
 *    writing `Value` and then `Supplier Footprint` in two calls leaves only
 *    the second key alive (measured 2026-09-15 on C1 — the footprint landed,
 *    the value came back empty, and the next write wiped the footprint
 *    again). So the current map is read first, merged, and written once.
 * 2. `modify`'s return value is not evidence that anything took: the action
 *    re-reads `getState_OtherProperty()` afterwards and defines `applied` as
 *    "the read-back equals the target", key by key. Without that read-back
 *    the first defect would have stayed invisible.
 *
 * There is no schematic attribute namespace on this host (only `pcb_*`), so
 * `otherProperty` is the only channel.
 */
export const schSetComponentAttribute: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const primitiveId = typeof params?.primitiveId === 'string'
    ? params.primitiveId.trim()
    : '';
  if (!primitiveId) {
    throw new ActionError('BAD_REQUEST', 'sch.set_component_attribute needs a primitiveId');
  }
  // Accept either a map or a single key/value pair (the pair form stays for
  // one-off probes; the draw flow always sends the whole map).
  const target: Record<string, string> = {};
  const map = params?.attributes;
  if (map && typeof map === 'object' && !Array.isArray(map)) {
    for (const [key, value] of Object.entries(map as Record<string, unknown>)) {
      if (typeof value === 'string' && value) target[key] = value;
    }
  }
  const key = typeof params?.key === 'string' && params.key.trim()
    ? params.key.trim()
    : 'Value';
  if (typeof params?.value === 'string' && params.value) target[key] = params.value;
  if (Object.keys(target).length === 0) {
    throw new ActionError(
      'BAD_REQUEST',
      'sch.set_component_attribute needs attributes{}, or a non-empty key/value',
    );
  }

  const nsRead = readMember(eda, 'sch_PrimitiveComponent');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveComponent is not available (${nsRead.error ?? 'absent'})`,
      { path: 'sch_PrimitiveComponent' },
    );
  }
  const modify = readMember(ns, 'modify').value;
  if (typeof modify !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'sch_PrimitiveComponent.modify is not available',
      { path: 'sch_PrimitiveComponent.modify' },
    );
  }

  const readBack = async (label: string) => {
    const get = readMember(ns, 'get').value;
    if (typeof get !== 'function') return { map: null as Record<string, unknown> | null, why: `${label}: ${'sch_PrimitiveComponent.get'} is unavailable` };
    let component: any;
    try {
      component = await settle(get.call(ns, primitiveId));
    } catch (error) {
      return { map: null, why: `${label}: get threw ${String((error as Error)?.message ?? error)}` };
    }
    if (!component) return { map: null, why: `${label}: the host returned no component` };
    const member = readMember(component, 'getState_OtherProperty');
    if (typeof member.value !== 'function') {
      return { map: null, why: `${label}: getState_OtherProperty is unavailable` };
    }
    try {
      const current = await settle((member.value as () => unknown).call(component));
      return {
        map: current && typeof current === 'object'
          ? { ...(current as Record<string, unknown>) }
          : {},
        why: '',
      };
    } catch (error) {
      return { map: null, why: `${label}: read threw ${String((error as Error)?.message ?? error)}` };
    }
  };

  const before = await readBack('before');
  const merged: Record<string, unknown> = { ...(before.map ?? {}), ...target };
  let wrote = false;
  let writeError = '';
  try {
    const result: any = await settle(modify.call(ns, primitiveId, { otherProperty: merged }));
    wrote = result !== undefined && result !== null;
  } catch (error) {
    writeError = String((error as Error)?.message ?? error);
  }

  const after = await readBack('after');
  const mismatched = Object.entries(target)
    .filter(([k, v]) => after.map === null || String(after.map[k] ?? '') !== v)
    .map(([k, v]) => `${k}: wanted ${JSON.stringify(v)}, read ${JSON.stringify(after.map?.[k] ?? null)}`);
  const survived = before.map === null
    ? []
    : Object.keys(before.map).filter(
      (k) => !(k in target) && String(after.map?.[k] ?? '') !== String(before.map?.[k] ?? ''),
    );

  return {
    primitiveId,
    attributes: target,
    mergedKeys: Object.keys(merged).sort(),
    applied: wrote && mismatched.length === 0,
    wrote,
    otherPropertyBefore: before.map,
    otherPropertyAfter: after.map,
    ...(before.why ? { readBackBefore: before.why } : {}),
    ...(after.why ? { readBackAfter: after.why } : {}),
    ...(writeError ? { writeError } : {}),
    ...(mismatched.length ? { mismatched } : {}),
    ...(survived.length ? { clobberedOtherKeys: survived } : {}),
  };
};

/**
 * How many of the host's search hits `lib.device.search` shows when the caller
 * names no `limit`.
 *
 * The host answers its whole candidate set (measured: 10 rows for `C1590`) and
 * the exact hit is not always among the first rows — `C1590` /
 * `CL10B104KA8NNNC` came back **9th of 10** (test V4 Board2 P5). A default of 8
 * therefore cut the wanted row off before any caller that omits `limit` could
 * see it, and the answer looked like a short candidate set rather than a
 * truncation. 64 is the ceiling the flows that *do* name a limit already ask
 * for, so the default stops being the tightest of the two. An explicit `limit`
 * still decides on its own — including `0` and values below 64 — and the
 * answer reports the host's real candidate count (`returned`) beside the rows
 * this action actually showed (`shown`).
 */
const LIB_SEARCH_DEFAULT_LIMIT = 64;

/**
 * `lib.device.search` — keyword candidates, each dumped (read-only).
 *
 * §G requires R24/R27's replacement to be a *real* 0402 part and U3's to be
 * 2.2kΩ 0805, verified rather than assumed. A search item carries
 * `footprintName`, `footprintUuid` and `supplierId`, so "which of these hits
 * is 0402?" is answered by reading the item — the placement then goes through
 * the explicit uuid pair instead of a keyword whose first hit was wrong
 * (measured 2026-09-15: "5.1K 0402" led with TCH35P5K10JE, not a 0402).
 */
export const libDeviceSearch: ActionHandler = async (params, eda) => {
  const keyword = typeof params?.keyword === 'string' ? params.keyword.trim() : '';
  if (!keyword) {
    throw new ActionError('BAD_REQUEST', 'lib.device.search needs a keyword');
  }
  const limit = Number.isFinite(Number(params?.limit)) ? Number(params.limit) : LIB_SEARCH_DEFAULT_LIMIT;
  const errors: string[] = [];
  const nsRead = readMember(eda, 'lib_Device');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Device is not available (${nsRead.error ?? 'absent'})`,
      { path: 'lib_Device' },
    );
  }
  const searchRead = readMember(ns, 'search');
  const search = searchRead.value;
  if (typeof search !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Device.search is not available (${searchRead.error ?? 'not a function'})`,
      { path: 'lib_Device.search' },
    );
  }
  let found: any;
  try {
    found = await settle(search.call(ns, keyword));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `lib_Device.search(${keyword}) threw: ${String((error as Error)?.message ?? error)}`,
      { keyword },
    );
  }
  const list = Array.isArray(found) ? found : [];
  // `returned` is the host's own candidate count — read before the cut — and
  // `shown` is how many rows this answer actually carries. Reporting both is
  // what makes a truncation visible instead of looking like a thin library:
  // explicit `limit: 8` over 10 hits answers `returned: 10, shown: 8`.
  const returned = list.length;
  const items: unknown[] = [];
  for (const item of list.slice(0, Math.max(0, limit))) {
    items.push(await deepDump(item, 0, 4, 256, errors));
  }
  return {
    keyword,
    returned,
    shown: items.length,
    items,
    ...(errors.length ? { readErrors: errors } : {}),
  };
};

export const schReadback: ActionHandler = (params, eda) => readback(eda, 'sch', params);
export const pcbReadback: ActionHandler = (params, eda) => readback(eda, 'pcb', params);

/**
 * `export.screenshot` — native canvas capture, returned as base64 PNG.
 *
 * Uses `dmt_EditorControl.getCurrentRenderedAreaImage()`, the API that returns
 * the rendered canvas as a `Blob` — exactly what a review screenshot is. The
 * document-render path lives in `export.render` (`getExportDocumentFile`);
 * this one is the *viewport*, so a backgrounded tab can hand back a stale
 * frame — diagnostic only, never evidence.
 */
export const exportScreenshot: ActionHandler = async (params, eda) => {
  const control = namespaceOf(eda, 'dmt_EditorControl');
  const capture = control.getCurrentRenderedAreaImage;
  if (typeof capture !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'dmt_EditorControl.getCurrentRenderedAreaImage() is not available',
      { path: 'dmt_EditorControl.getCurrentRenderedAreaImage' },
    );
  }
  if (params.fit) {
    const zoomToAll = control.zoomToAllPrimitives;
    if (typeof zoomToAll === 'function') {
      await settle(zoomToAll.call(control));
    }
  }
  const blob: Blob | undefined = await settle(capture.call(control));
  if (!blob) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'the editor returned no image; is a document open and focused?',
    );
  }
  const buffer = new Uint8Array(await blob.arrayBuffer());
  return {
    format: blob.type || 'image/png',
    encoding: 'base64',
    bytes: buffer.byteLength,
    data: bytesToBase64(buffer),
  };
};

/**
 * `canvas.highlight` — mark primitives on the live canvas.
 *
 * The official marker API (`generateIndicatorMarkers`) takes *shapes*, not
 * uuids, so a uuid has to be resolved to coordinates first. Component uuids
 * are resolved here; anything else is reported back in `unresolved` rather
 * than silently ignored. Marker coordinates are canvas units: mil on PCB,
 * 0.01 inch on schematic (per the API remarks).
 *
 * Field names matter and are *not* uniform across shapes: a rectangle takes
 * `left/right/top/bottom`, while `startX/startY/endX/endY` belong to lines
 * and arcs (`IDMT_IndicatorMarkerShape`). Sending line fields for a
 * rectangle is accepted silently (the call still returns `true`) but
 * renders nothing — that exact bug shipped in 0.1.2 and was only caught on
 * a real editor. Keep the test assertions on the field names.
 */
export const canvasHighlight: ActionHandler = async (params, eda) => {
  const uuids = Array.isArray(params.uuids) ? (params.uuids as string[]) : [];
  if (uuids.length === 0) {
    throw new ActionError('BAD_REQUEST', 'canvas.highlight needs params.uuids');
  }
  const control = namespaceOf(eda, 'dmt_EditorControl');

  if (params.clear) {
    const remove = control.removeIndicatorMarkers;
    if (typeof remove !== 'function') {
      throw new ActionError(
        'NOT_IMPLEMENTED',
        'dmt_EditorControl.removeIndicatorMarkers() is not available',
        { path: 'dmt_EditorControl.removeIndicatorMarkers' },
      );
    }
    const ok = await settle(remove.call(control));
    return { cleared: Boolean(ok), highlighted: 0, unresolved: [] };
  }

  const generate = control.generateIndicatorMarkers;
  if (typeof generate !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'dmt_EditorControl.generateIndicatorMarkers() is not available',
      { path: 'dmt_EditorControl.generateIndicatorMarkers' },
    );
  }

  const color = parseColor(params.color) ?? DEFAULT_MARKER_COLOR;
  const markers: Array<Record<string, unknown>> = [];
  const unresolved: string[] = [];

  for (const uuid of uuids) {
    const point = await locate(eda, uuid);
    if (!point) {
      unresolved.push(uuid);
      continue;
    }
    const size = 60; // canvas units — visible on both mil and 0.01in canvases
    markers.push({
      type: 'rectangle',
      left: point.x - size,
      right: point.x + size,
      top: point.y + size,
      bottom: point.y - size,
    });
  }

  if (markers.length === 0) {
    return { highlighted: 0, cleared: false, unresolved };
  }
  const ok = await settle(
    generate.call(control, markers, color, 2, params.zoom === true),
  );
  if (!ok) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'the canvas refused the markers (unsupported canvas or unknown tab)',
      { attempted: markers.length },
    );
  }
  return { highlighted: markers.length, cleared: false, unresolved };
};

/** Resolve a primitive uuid to a canvas coordinate, or `undefined`. */
async function locate(
  eda: Eda,
  uuid: string,
): Promise<{ x: number; y: number } | undefined> {
  const candidates = [
    'pcb_PrimitiveComponent',
    'sch_PrimitiveComponent',
    'pcb_PrimitivePad',
    'pcb_PrimitiveVia',
    'pcb_PrimitiveLine',
    'pcb_PrimitiveFill',
    'pcb_PrimitivePour',
    'sch_PrimitiveWire',
    'sch_PrimitivePin',
  ];
  for (const ns of candidates) {
    const get = (eda as any)?.[ns]?.get;
    if (typeof get !== 'function') continue;
    let item: any;
    try {
      item = await settle(get.call((eda as any)[ns], uuid));
    } catch {
      continue;
    }
    if (!item || Array.isArray(item)) continue;
    const x = await getState(item, 'X');
    const y = await getState(item, 'Y');
    if (typeof x === 'number' && typeof y === 'number') return { x, y };
    // Lines and arcs do not have X/Y; fall back to their start point.
    const sx = await getState(item, 'StartX');
    const sy = await getState(item, 'StartY');
    if (typeof sx === 'number' && typeof sy === 'number') return { x: sx, y: sy };
  }
  return undefined;
}

/** Accept `#RRGGBB`, `#RRGGBBAA` or an `{r,g,b,alpha}` object. */
function parseColor(value: unknown): MarkerColor | undefined {
  if (!value) return undefined;
  if (typeof value === 'object') {
    const candidate = value as Partial<MarkerColor>;
    if (
      typeof candidate.r === 'number' &&
      typeof candidate.g === 'number' &&
      typeof candidate.b === 'number'
    ) {
      return {
        r: candidate.r,
        g: candidate.g,
        b: candidate.b,
        alpha: candidate.alpha ?? 255,
      };
    }
    return undefined;
  }
  if (typeof value !== 'string') return undefined;
  const hex = value.replace(/^#/, '');
  if (!/^[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$/.test(hex)) return undefined;
  return {
    r: parseInt(hex.slice(0, 2), 16),
    g: parseInt(hex.slice(2, 4), 16),
    b: parseInt(hex.slice(4, 6), 16),
    alpha: hex.length === 8 ? parseInt(hex.slice(6, 8), 16) : 255,
  };
}

/** A handler bound to one editor instance. */
export type BoundHandler = (params: Record<string, unknown>) => Promise<unknown>;

// --------------------------------------------------------------------------
// 006b: read-only introspection
// --------------------------------------------------------------------------

/**
 * The `checks` half of `sys.probe`: verify *named* members with a plain read.
 *
 * Enumeration is a measurement that can fail on the object it is measuring —
 * the 2026-09-14 probe died on the real editor because the host hands out
 * exotic objects that throw from `getPrototypeOf`/`getOwnPropertyNames`.
 * `typeof ns[name]` has no such failure mode: property access walks the
 * prototype chain as part of the language, so a member declared on a
 * grandparent prototype comes back as its real type and nothing has to be
 * enumerated to find it.
 *
 * The candidate names are not guessed here; they come from the offline type
 * package via `tools/api_names.py`, which makes this check *complete* for the
 * declared surface. The report deliberately uses the same three words as
 * `typeof` — `function` / `object` / `undefined` — plus `threw`, because
 * "undeclared" and "the read itself failed" must never collapse into one.
 * Every member that reads back as a function also gets an `arity` entry
 * (`fn.length`), so "declared with six arguments" and "declared with two" are
 * distinguishable without a second action — see the `arity` comment below.
 *
 * @param checks  `{namespace: [memberName, …]}` as received from the caller.
 * @param eda     The context-global host object.
 */
function probeChecks(checks: Record<string, unknown>, eda: any): Record<string, unknown> {
  const report: Record<string, unknown> = {};
  for (const [namespace, requested] of Object.entries(checks)) {
    if (!Array.isArray(requested)) {
      report[namespace] = { error: 'expected an array of member names' };
      continue;
    }
    const ns = (() => {
      try {
        return (eda as any)?.[namespace];
      } catch (error) {
        return { __readError: String((error as Error)?.message ?? error) };
      }
    })();
    if (ns && typeof ns === 'object' && '__readError' in (ns as object)) {
      report[namespace] = {
        present: false,
        error: (ns as { __readError: string }).__readError,
      };
      continue;
    }
    const present = !!ns && (typeof ns === 'object' || typeof ns === 'function');

    const status: Record<string, string> = {};
    const notes: Record<string, string> = {};
    // `fn.length` — the member's *declared* arity, reported beside the typeof it
    // belongs to. F4 (2026-09-21) needed exactly this: `searchByProperties`
    // reads back `function` on a host that answers nothing, and a 2-argument
    // implementation under a 6-argument declaration would explain it. A hint,
    // not a verdict — a proxy or a wrapper loses the real arity, so it is
    // reported and never judged on (same footing as "typeof only proves the
    // member is there").
    const arity: Record<string, number> = {};
    let missing = 0;
    for (const raw of requested) {
      const member = String(raw);
      if (!present) {
        status[member] = 'namespace-absent';
        missing += 1;
        continue;
      }
      const since = ADDED_SINCE[namespace]?.[member];
      try {
        // The whole point: a plain property read. No enumeration, no
        // `getPrototypeOf`, nothing an exotic host object can break.
        const value = ns[member];
        status[member] = typeof value;
        if (typeof value === 'function') {
          try {
            arity[member] = value.length;
          } catch {
            // A member whose arity read throws stays a `function` in `status`:
            // the read the caller asked for succeeded, and the arity simply did
            // not — which is readable as "a function with no arity entry".
          }
        }
        if (value === undefined) {
          missing += 1;
          // A declared `ADD since …` method answering `undefined` is the
          // interesting case: the claim is falsifiable, and the report should
          // carry it rather than leave the reader to cross-reference.
          if (since) notes[member] = `declared ADD since ${since} on this host`;
        }
      } catch (error) {
        status[member] = `threw: ${String((error as Error)?.message ?? error)}`;
        missing += 1;
      }
    }

    report[namespace] = {
      present,
      kind: typeof ns,
      checked: requested.length,
      missing,
      status,
      // Always present, and empty when no member read back as a function: an
      // absent member has no arity, and "no entry" is that fact.
      arity,
      ...(Object.keys(notes).length ? { notes } : {}),
    };
  }
  return report;
}

/**
 * `sys.probe` — enumerate what the editor's API actually exposes, right now.
 *
 * This exists because "the type package declares it" and "the running editor
 * has it" turned out to be different statements. `sch_ManufactureData.getPngFile`
 * is documented as *added in EDA v3.2.183* and the host reports **3.2.186**, yet
 * the method is absent at runtime (`export.render` throws `NOT_IMPLEMENTED`).
 * A `typeof` check alone only proves *one* method is missing and cannot say
 * whether the namespace exists at all, whether a rename happened, or whether
 * the whole build is a downgrade — so this action enumerates the *real* member
 * names and returns them as data for a human to read.
 *
 * Several modes, because enumeration itself proved fragile:
 *
 * - **`checks`** (preferred): `{"checks": {"<namespace>": ["methodA", …]}}`.
 *   Each name is read with a plain property access, `typeof ns[name]`, which
 *   walks the prototype chain *by construction* — no enumeration, so no
 *   `getOwnPropertyNames`/`getPrototypeOf` call to throw on an exotic host
 *   object. The candidate names come from the offline type package
 *   (`tools/api_names.py`), so this is the *complete* set, not a sample.
 *   The member's declared arity (`fn.length`) is reported alongside, which is
 *   how "present but answering nothing" gets a shape to test.
 *   This is what a host that crashes the enumerator can still answer.
 * - **enumerate** (fallback): `namespace` / `namespaces` / `functionsOnly`.
 *   Kept because it can find a name nobody predicted — a capability the type
 *   package cannot provide. A throwing level costs one report line, never the
 *   whole answer.
 * - **`call`** (025): `{"call": {"action": "…", "params": {…}}}` runs one
 *   registered *read-only* action and returns its own answer under `call`. This
 *   is not an enumeration: it exists because the daemon's catalogue is a
 *   load-time constant, so an action registered after the daemon started cannot
 *   be reached by `bridge call --action <name>` until that daemon restarts. The
 *   allowlist is closed and read-only (see {@link PROBE_CALL_ACTIONS}) so this
 *   channel cannot bypass the daemon's `create` gate.
 *
 * Every branch is read-only and records its own outcome, so an empty answer is
 * distinguishable from a failed one. `call` reaches only actions that are
 * themselves read-only; `instances` invokes only its three closed getters.
 *
 * Params:
 * - `checks` (object, optional): `{namespace: [methodName, …]}` — the exact
 *   list to verify. Presence of this key selects the `checks` mode.
 * - `namespace` (string, optional): one namespace to enumerate (default
 *   `sch_ManufactureData`). May be given as `namespaces` (string[]) to do
 *   several at once.
 * - `functionsOnly` (boolean, optional, default `false`): keep only function
 *   members. Off by default so a renamed data field is not hidden.
 * - `call` (object, optional): `{action, params?}` — dispatch one allowlisted
 *   read-only action. Checked before `checks`, so the key cannot be shadowed.
 * - `realm` (boolean, optional): `true` selects the R4 stage-1 realm probe
 *   (`realmProbe` below); it is a **switch** — any value other than `true` is
 *   refused with `BAD_REQUEST`, and no code is ever read out of `params`.
 *   Checked before `call`, so the two modes cannot be combined.
 * - `instances` (array, optional, 1..4 items): `{kind, primitiveId, method, …}`
 *   selects the 550B instance probe — resolve **one named PCB primitive** per
 *   item with `<manager>.get(primitiveId)` and call the one method the type
 *   package declares on that instance (`connected` → pad,
 *   `entireTrack` / `adjacent` → line and arc, `adjacent` → via). Checked
 *   first, and it is a mode of its own: any of `realm` / `call` / `checks` /
 *   `namespace` / `namespaces` / `functionsOnly` alongside it is refused with
 *   `BAD_REQUEST`. The answer's `status` says which fact happened per item
 *   (`function` / `absent` / `not-found` / `unavailable` / `error`), and only
 *   `getState_PrimitiveId` is read off the returned primitives — the objects
 *   themselves, their nets and their geometry never leave the editor.
 * - `limit` (integer, optional, 1..64, default 32): with `instances`, how many
 *   primitive ids **one** item's answer may report. `count` always keeps the
 *   host's own array length and `truncated` states whether ids were held back.
 */
/*
 * Section note (deliberately not a JSDoc): the constants and `realmProbe`
 * below implement `sys.probe`'s `realm` mode, while `sysProbe` itself is
 * declared after this section — so the doc block above is the one that
 * belongs to it.
 *
 * R4 stage 1 (experiments 1–2): what the extension realm can execute.
 *
 * The roadmap's 「真·热更」 (a fixed stub that fetches and runs the current
 * payload from the daemon) only makes sense if this realm can turn a string
 * into running code, and nothing in the repository has measured that. This
 * mode answers it, **read-only and with no input**: every string executed here
 * is a constant written below and evaluates to the sentinel `6 * 7`; nothing in
 * `params` is ever executed (`realm` is a boolean switch, any other value is
 * refused). It also reads the realm facts a signed-payload design would depend
 * on (`crypto.subtle` for signature checks, `WebSocket` for the transport the
 * daemon already speaks).
 *
 * Each row is `{ok, value}` or `{ok: false, error}`: a realm that forbids
 * `eval` (a CSP, a frozen intrinsic) answers with the error it threw, which is
 * the measurement — never a crash of the probe.
 */
const REALM_SENTINEL = 42;

const REALM_GLOBALS = [
  'eval', 'Function', 'fetch', 'WebSocket', 'Worker', 'WebAssembly', 'Blob', 'URL',
  'importScripts', 'TextEncoder', 'indexedDB', 'SharedArrayBuffer',
];

async function realmProbe(): Promise<Record<string, unknown>> {
  const g = globalThis as any;
  const kinds: Record<string, string> = {};
  for (const name of REALM_GLOBALS) {
    try {
      kinds[name] = typeof g[name];
    } catch (error) {
      kinds[name] = `threw: ${String((error as Error)?.message ?? error)}`;
    }
  }
  // Web Crypto is read through random.ts, the one sanctioned reader of the
  // ambient global (source-guard.test.mjs), never from here directly.
  const webcrypto: any = ambientRandomHost().crypto;
  kinds.crypto = describeRandomHost(webcrypto);
  try {
    kinds['crypto.subtle'] = typeof webcrypto?.subtle;
  } catch (error) {
    kinds['crypto.subtle'] = `threw: ${String((error as Error)?.message ?? error)}`;
  }

  const run = async (attempt: () => unknown): Promise<Record<string, unknown>> => {
    try {
      const value = await attempt();
      return { ok: value === REALM_SENTINEL, value: String(value) };
    } catch (error) {
      const err = error as Error;
      return { ok: false, error: `${err?.name ?? 'Error'}: ${String(err?.message ?? error)}` };
    }
  };
  const execution = {
    // indirect eval: global scope, no access to this module's bindings
    indirectEval: await run(() => (0, g.eval)('6 * 7')),
    newFunction: await run(() => new g.Function('return 6 * 7')()),
    // a module from a data: URL — the shape a fetched payload would most
    // naturally take; a realm without module loading answers here
    dynamicImportDataUrl: await run(async () => {
      const load = new g.Function("return import('data:text/javascript,export default 6 * 7')");
      return (await load()).default;
    }),
  };
  return {
    kinds,
    execution,
    note: 'constant code only: every executed string is written in the connector and evaluates to 6 * 7; '
      + 'nothing from params is executed',
  };
}

// --------------------------------------------------------------------------
// 550B: `sys.probe {instances: […]}` — one real primitive instance at a time
// --------------------------------------------------------------------------

/**
 * The PCB primitive kinds this mode may address, and the **one** manager
 * namespace that holds each.
 *
 * Closed on purpose, and per the 550B ruling: no action of its own, no live
 * net-path design, and **no arbitrary method name** — the three methods below
 * are the whole vocabulary, because each of them was declared in the type
 * package on `IPCB_*` *instances* only (the static `sys.probe` check says
 * `undefined` on the namespace, which is not evidence about instances). This
 * batch measures whether the running editor answers them; it does not build a
 * net-path on the answer.
 */
const PROBE_INSTANCE_MANAGERS = {
  pad: 'pcb_PrimitivePad',
  line: 'pcb_PrimitiveLine',
  arc: 'pcb_PrimitiveArc',
  via: 'pcb_PrimitiveVia',
} as const;

type ProbeInstanceKind = keyof typeof PROBE_INSTANCE_MANAGERS;

/** The public method names, and the host method each one calls. */
const PROBE_INSTANCE_HOST_METHOD = {
  connected: 'getConnectedPrimitives',
  entireTrack: 'getEntireTrack',
  adjacent: 'getAdjacentPrimitives',
} as const;

type ProbeInstanceMethod = keyof typeof PROBE_INSTANCE_HOST_METHOD;

/**
 * Which method each kind may be asked for.
 *
 * Read off the type package, not invented: `getConnectedPrimitives` is declared
 * on `IPCB_PrimitiveComponentPad` only, `getEntireTrack` on the line and the arc, and
 * `getAdjacentPrimitives` on the line, the arc and the via (a via is a point,
 * so it has neighbours but no track). A combination outside this table is
 * refused before any host call, so a typo cannot silently be measured as
 * "the method is missing on this build".
 */
const PROBE_INSTANCE_METHODS: Record<ProbeInstanceKind, readonly ProbeInstanceMethod[]> = {
  pad: ['connected'],
  line: ['entireTrack', 'adjacent'],
  arc: ['entireTrack', 'adjacent'],
  via: ['adjacent'],
};

/** The optional keys each method accepts, and nothing else. */
const PROBE_INSTANCE_OPTIONS: Record<ProbeInstanceMethod, readonly string[]> = {
  connected: ['onlyCentreConnection'],
  entireTrack: ['includeVias'],
  adjacent: [],
};

/** The key set of one `instances[]` entry — a closed list, unknown keys refused. */
const PROBE_INSTANCE_KEYS = [
  'kind', 'primitiveId', 'method', 'onlyCentreConnection', 'includeVias',
];

/**
 * The modes `instances` cannot be combined with.
 *
 * They all answer a *different* question (enumerate the API surface, or run
 * another action), and mixing them would leave the answer ambiguous: which of
 * the two did the caller get? The refusal names the combination instead of
 * guessing an order.
 */
const PROBE_INSTANCE_CONFLICTS = [
  'realm', 'call', 'checks', 'namespace', 'namespaces', 'functionsOnly',
];

const PROBE_INSTANCE_MAX = 4;
const PROBE_INSTANCE_LIMIT_DEFAULT = 32;
const PROBE_INSTANCE_LIMIT_MAX = 64;

/** One validated `instances[]` entry. */
type ProbeInstanceRequest = {
  kind: ProbeInstanceKind;
  primitiveId: string;
  method: ProbeInstanceMethod;
  onlyCentreConnection?: boolean;
  includeVias?: boolean;
};

/** `Name: message` for a thrown host error, in the shape the probe reports. */
function probeErrorText(error: unknown): string {
  const err = error as Error;
  return `${err?.name ?? 'Error'}: ${String(err?.message ?? error)}`;
}

/** What a host answered, for a message — never the value itself. */
function probeValueShape(value: unknown): string {
  if (Array.isArray(value)) return `an array of ${value.length}`;
  if (value === null) return 'null';
  return typeof value;
}

/**
 * Refuse unless the **focused page is a PCB, stated exactly**.
 *
 * Same rule as `pcb.readback`'s guard (527B B4) and the same `PAGE_MISMATCH`
 * code, tightened to the 550B contract: "not a PCB" **and** "cannot be proven to
 * be a PCB" both refuse. The reading that counts is `activeDocument`'s direct
 * getter — the heuristic per-kind fallbacks cannot tell "a PCB is in front" from
 * "a PCB exists", and `get(primitiveId)` on the wrong page would answer ids that
 * belong to a different document. Nothing is switched automatically: the caller
 * moves the tab (`doc.open`) and asks again, so the probe never rearranges the
 * user's window.
 */
async function requirePcbFocus(eda: Eda): Promise<{ uuid: string; type: string }> {
  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  if (active === null) {
    throw new ActionError(
      'PAGE_MISMATCH',
      'sys.probe instances mode reads primitives of the focused PCB, but the host reports no active '
        + 'document — bring the PCB page to the front (doc.open) and call again',
      { active: null, problems },
    );
  }
  const described = { uuid: active.uuid, type: active.type };
  if (active.source !== DIRECT_DOCUMENT_SOURCE) {
    throw new ActionError(
      'PAGE_MISMATCH',
      `sys.probe instances mode needs the focused page to be a PCB, and this window's focus was only `
        + `read heuristically (${active.source} → ${describeDocument(described)}) — that cannot tell `
        + '"a PCB is in front" from "a PCB exists", so the read is refused rather than aimed at a '
        + 'page it cannot vouch for',
      { active: { ...described, source: active.source }, problems },
    );
  }
  if (readbackKindOf(active.type) !== 'pcb') {
    throw new ActionError(
      'PAGE_MISMATCH',
      `sys.probe instances mode reads PCB primitives, but the focused document is `
        + `${describeDocument(described)} — bring the PCB page to the front (doc.open) and call again`,
      { active: { ...described, source: active.source }, problems },
    );
  }
  return described;
}

/** `params.limit`: how many ids of one answer may be reported (1..64, default 32). */
function probeInstanceLimit(params: Record<string, unknown>): number {
  const raw = params.limit;
  if (raw === undefined) return PROBE_INSTANCE_LIMIT_DEFAULT;
  if (typeof raw !== 'number' || !Number.isInteger(raw) || raw < 1 || raw > PROBE_INSTANCE_LIMIT_MAX) {
    throw new ActionError(
      'BAD_REQUEST',
      `sys.probe params.limit must be an integer 1..${PROBE_INSTANCE_LIMIT_MAX} `
        + `(got ${JSON.stringify(raw)}) — it caps how many primitive ids one instance answer reports`,
    );
  }
  return raw;
}

/** One `instances[]` entry, validated against the closed table above. */
function probeInstanceRequest(entry: unknown, index: number): ProbeInstanceRequest {
  const at = `sys.probe params.instances[${index}]`;
  if (!entry || typeof entry !== 'object' || Array.isArray(entry)) {
    throw new ActionError(
      'BAD_REQUEST',
      `${at} must be an object {kind, primitiveId, method} (plus the one optional key its `
        + 'method accepts)',
    );
  }
  const item = entry as Record<string, unknown>;
  const unknownKeys = Object.keys(item).filter((key) => !PROBE_INSTANCE_KEYS.includes(key));
  if (unknownKeys.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `${at} carries ${unknownKeys.join(', ')} — the allowed keys are `
        + `${PROBE_INSTANCE_KEYS.join(', ')}; this list is closed`,
      { unknown: unknownKeys },
    );
  }

  const kind = String(item.kind ?? '');
  if (!Object.prototype.hasOwnProperty.call(PROBE_INSTANCE_MANAGERS, kind)) {
    throw new ActionError(
      'BAD_REQUEST',
      `${at}.kind must be one of ${Object.keys(PROBE_INSTANCE_MANAGERS).join(' | ')} `
        + `(got ${JSON.stringify(item.kind)})`,
    );
  }
  const method = String(item.method ?? '');
  const methods = PROBE_INSTANCE_METHODS[kind as ProbeInstanceKind];
  if (!(methods as readonly string[]).includes(method)) {
    throw new ActionError(
      'BAD_REQUEST',
      `${at}.method for a ${kind} must be ${methods.join(' | ')} (got ${JSON.stringify(item.method)})`,
    );
  }
  const primitiveId = typeof item.primitiveId === 'string' ? item.primitiveId.trim() : '';
  if (!primitiveId) {
    throw new ActionError(
      'BAD_REQUEST',
      `${at}.primitiveId must be a non-empty string (the id this page already reports)`,
    );
  }

  const allowed = PROBE_INSTANCE_OPTIONS[method as ProbeInstanceMethod];
  for (const key of PROBE_INSTANCE_OPTIONS.connected.concat(PROBE_INSTANCE_OPTIONS.entireTrack)) {
    if (item[key] === undefined || allowed.includes(key)) continue;
    throw new ActionError(
      'BAD_REQUEST',
      `${at} calls ${method}, which accepts `
        + `${allowed.length ? allowed.join(', ') : 'no optional key'} — ${key} does not apply `
        + '(a key that would be ignored is refused, not dropped silently)',
    );
  }
  for (const key of allowed) {
    if (item[key] !== undefined && typeof item[key] !== 'boolean') {
      throw new ActionError('BAD_REQUEST', `${at}.${key} must be a boolean`);
    }
  }

  const request: ProbeInstanceRequest = {
    kind: kind as ProbeInstanceKind,
    primitiveId,
    method: method as ProbeInstanceMethod,
  };
  if (method === 'connected') {
    // The declared default: the pad's own centre counts as a connection.
    request.onlyCentreConnection = item.onlyCentreConnection !== false;
  }
  if (method === 'entireTrack') {
    // Off by default — the caller asks for the vias explicitly.
    request.includeVias = item.includeVias === true;
  }
  return request;
}

/** The whole `instances` array, validated; nothing is read from the host here. */
function probeInstanceRequests(params: Record<string, unknown>): ProbeInstanceRequest[] {
  const conflicts = PROBE_INSTANCE_CONFLICTS.filter((key) => params[key] !== undefined);
  if (conflicts.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `sys.probe params.instances is a mode of its own: it cannot be combined with `
        + `${conflicts.map((key) => `params.${key}`).join(', ')}`,
      { conflicts },
    );
  }
  if (params.instances === undefined) {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.probe params.limit only means something together with params.instances — '
        + 'it caps how many ids one instance answer reports',
    );
  }
  const raw = params.instances;
  if (!Array.isArray(raw)) {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.probe params.instances must be an array of 1..'
        + `${PROBE_INSTANCE_MAX} {kind, primitiveId, method, …} items`,
    );
  }
  if (raw.length < 1 || raw.length > PROBE_INSTANCE_MAX) {
    throw new ActionError(
      'BAD_REQUEST',
      `sys.probe params.instances takes 1..${PROBE_INSTANCE_MAX} items (got ${raw.length}) — `
        + 'this is a probe of named primitives, not a whole-board enumeration',
      { count: raw.length },
    );
  }
  return raw.map((entry, index) => probeInstanceRequest(entry, index));
}

/**
 * Run one `instances[]` entry and report what happened, **per item**.
 *
 * The statuses are the whole point of the batch, and each is a distinct fact
 * that must not be folded into another:
 *
 * - `unavailable` — the manager namespace, or its `get`, is not on this build,
 *   so the id could not even be resolved;
 * - `not-found` — `get(primitiveId)` answered nothing: this page has no such
 *   primitive (the id may be stale, or from another page);
 * - `absent` — the instance exists but the host method is not a function on it;
 * - `error` — the instance was reached and the host threw (from `get`, or from
 *   the method), or the method answered something that is not an array;
 * - `function` — the method exists, was called, and its answer is under `call`.
 *
 * `call` is present **iff the method was actually invoked** (`ok: true` with
 * `count` / `ids` / `truncated`, or `ok: false` with the error). A missing
 * method never gets `call`, and an empty answer (a real `[]`) never gets a
 * status of its own: "the host says this pad connects to nothing" and "the host
 * has no such method" are different measurements and are spelled differently.
 *
 * Only ids leave this function. The returned primitives are host objects, and
 * their other state (net, geometry, layer) is deliberately not read: the batch
 * asks whether the methods answer, and a smaller answer cannot leak a design.
 */
async function probeInstanceRow(
  request: ProbeInstanceRequest,
  eda: Eda,
  limit: number,
): Promise<Record<string, unknown>> {
  const row: Record<string, unknown> = {
    kind: request.kind,
    primitiveId: request.primitiveId,
    method: request.method,
  };
  const manager = PROBE_INSTANCE_MANAGERS[request.kind];

  const nsRead = readMember(eda, manager);
  const ns = nsRead.value;
  if (nsRead.error !== undefined) {
    return { ...row, status: 'unavailable', error: `read ${manager}: ${nsRead.error}` };
  }
  if (!ns || (typeof ns !== 'object' && typeof ns !== 'function')) {
    return {
      ...row,
      status: 'unavailable',
      error: `${manager} is not available in this editor version (typeof ${typeof ns})`,
    };
  }
  const getter = readMember(ns, 'get');
  if (typeof getter.value !== 'function') {
    return {
      ...row,
      status: 'unavailable',
      error: getter.error !== undefined
        ? `read ${manager}.get: ${getter.error}`
        : `${manager}.get is not a function on this build (typeof ${typeof getter.value})`,
    };
  }

  let instance: any;
  try {
    instance = await settle(getter.value.call(ns, request.primitiveId));
  } catch (error) {
    return {
      ...row,
      status: 'error',
      error: `${manager}.get(${JSON.stringify(request.primitiveId)}) threw ${probeErrorText(error)}`,
    };
  }
  if (instance === undefined || instance === null) {
    return {
      ...row,
      status: 'not-found',
      error: `${manager}.get(${JSON.stringify(request.primitiveId)}) answered ${String(instance)} `
        + '— no such primitive on this page',
    };
  }
  if (typeof instance !== 'object' && typeof instance !== 'function') {
    return {
      ...row,
      status: 'error',
      error: `${manager}.get(${JSON.stringify(request.primitiveId)}) answered a `
        + `${typeof instance}, not a primitive instance`,
    };
  }

  const hostMethod = PROBE_INSTANCE_HOST_METHOD[request.method];
  const member = readMember(instance, hostMethod);
  if (member.error !== undefined) {
    return { ...row, status: 'error', error: `read ${hostMethod}: ${member.error}` };
  }
  if (typeof member.value === 'function') {
    // Direct hit: nothing else is enumerated. This is the only path a
    // line/arc/via ever takes, and the answer for them carries no `resolution`
    // key — their output is exactly what 550B shipped.
    return {
      ...row,
      ...(await probeInstanceCall(request, instance, member.value, limit)),
      ...(request.kind === 'pad' ? { resolution: 'direct' } : {}),
    };
  }
  if (request.kind === 'pad' && request.method === 'connected') {
    // The 550B machine run measured exactly this on EDA 4.1.100: the instance
    // `pcb_PrimitivePad.get(id)` hands back has no `getConnectedPrimitives`,
    // because the type package declares it on `IPCB_PrimitiveComponentPad`
    // (the component's own pad), not on the base pad. The bounded fallback
    // below is that finding turned into a rule.
    return { ...row, ...(await probeComponentPadFallback(request, eda, limit, member.value)) };
  }
  return {
    ...row,
    status: 'absent',
    error: `${hostMethod} is not a function on this ${request.kind} instance `
      + `(typeof ${typeof member.value})`,
  };
}

/**
 * Call one instance method and report its answer — the tail 550B already had,
 * shared by the direct path and the ComponentPad fallback so the two can never
 * disagree about what "ok" looks like.
 */
async function probeInstanceCall(
  request: ProbeInstanceRequest,
  target: any,
  fn: (...args: any[]) => unknown,
  limit: number,
): Promise<Record<string, unknown>> {
  const hostMethod = PROBE_INSTANCE_HOST_METHOD[request.method];
  const arity = typeof fn.length === 'number' ? fn.length : undefined;

  const args = request.method === 'connected'
    ? [request.onlyCentreConnection !== false]
    : request.method === 'entireTrack'
      ? [request.includeVias === true]
      : [];
  let answer: unknown;
  try {
    answer = await settle(fn.call(target, ...args));
  } catch (error) {
    return {
      status: 'error',
      ...(arity === undefined ? {} : { arity }),
      call: { ok: false, error: `${hostMethod}() threw ${probeErrorText(error)}` },
    };
  }
  if (!Array.isArray(answer)) {
    return {
      status: 'error',
      ...(arity === undefined ? {} : { arity }),
      call: {
        ok: false,
        // `null` is the one shape a reader is tempted to take for "nothing
        // connected"; it is a different answer and is named as one.
        error: `${hostMethod}() answered ${probeValueShape(answer)}, not an array — an empty `
          + 'connection list is [] and this is not that',
      },
    };
  }

  const ids: string[] = [];
  let unreadable = 0;
  for (const entry of answer.slice(0, limit)) {
    // The id is the *only* field read off a returned primitive (the same
    // getter `pcb.readback` uses), and a primitive whose id will not read is
    // counted, never dropped: `count` says how many came back, `ids` how many
    // could be named, and the difference is stated.
    const id = await getState(entry, 'PrimitiveId');
    if (typeof id === 'string' && id) ids.push(id);
    else unreadable += 1;
  }
  return {
    status: 'function',
    ...(arity === undefined ? {} : { arity }),
    call: {
      ok: true,
      count: answer.length,
      ids,
      truncated: answer.length > limit,
      ...(unreadable ? { unreadable } : {}),
    },
  };
}

/**
 * How many components the bounded ComponentPad fallback may inspect.
 *
 * A cap rather than "the whole board": the fallback exists to answer one pad's
 * method, and an unbounded walk is the whole-board enumeration this probe was
 * built to avoid. A board with more components than this is **disclosed**
 * (`truncated: true`) and its negative answers are refused, never guessed.
 */
const PROBE_COMPONENT_CAP = 512;

/** What the bounded component walk measured, gaps included. */
type ComponentPadLookup = {
  pad: any | null;
  components: number;
  matches: number;
  readErrors: string[];
  truncated: boolean;
  unavailable?: string;
  error?: string;
};

/**
 * Find the **component pad** whose primitive id is the requested pad id.
 *
 * Measured on EDA 4.1.100 (550B): `pcb_PrimitivePad.get(id)` answers a base pad
 * instance that has no `getConnectedPrimitives`; the type package declares that
 * method on `IPCB_PrimitiveComponentPad`, which is only reachable through a
 * component's `getAllPins()`. So this walks `pcb_PrimitiveComponent.getAll()`
 * and each component's pins, matching **only** `getState_PrimitiveId` — no net,
 * no geometry, no position is read, and no write method is called anywhere.
 *
 * Every failure along the way is counted in `readErrors` and the walk continues:
 * a component whose `getAllPins` is missing, throws, or answers a non-array is
 * one line of evidence, not the end of the scan. `matches` is the honest count,
 * so the caller can refuse an ambiguous id instead of taking the first one.
 */
async function findComponentPad(eda: Eda, padId: string): Promise<ComponentPadLookup> {
  const lookup: ComponentPadLookup = {
    pad: null, components: 0, matches: 0, readErrors: [], truncated: false,
  };
  const MANAGER = 'pcb_PrimitiveComponent';

  const nsRead = readMember(eda, MANAGER);
  const ns = nsRead.value;
  if (nsRead.error !== undefined) {
    return { ...lookup, unavailable: `read ${MANAGER}: ${nsRead.error}` };
  }
  if (!ns || (typeof ns !== 'object' && typeof ns !== 'function')) {
    return {
      ...lookup,
      unavailable: `${MANAGER} is not available in this editor version (typeof ${typeof ns})`,
    };
  }
  const getAll = readMember(ns, 'getAll');
  if (typeof getAll.value !== 'function') {
    return {
      ...lookup,
      unavailable: getAll.error !== undefined
        ? `read ${MANAGER}.getAll: ${getAll.error}`
        : `${MANAGER}.getAll is not a function on this build (typeof ${typeof getAll.value})`,
    };
  }

  let components: unknown;
  try {
    components = await settle(getAll.value.call(ns));
  } catch (error) {
    return { ...lookup, error: `${MANAGER}.getAll() threw ${probeErrorText(error)}` };
  }
  if (!Array.isArray(components)) {
    return {
      ...lookup,
      error: `${MANAGER}.getAll() answered ${probeValueShape(components)}, not an array — `
        + 'an empty page is [] and this is not that',
    };
  }
  lookup.truncated = components.length > PROBE_COMPONENT_CAP;

  for (const component of components.slice(0, PROBE_COMPONENT_CAP)) {
    lookup.components += 1;
    const at = `component #${lookup.components}`;
    if (!component || (typeof component !== 'object' && typeof component !== 'function')) {
      lookup.readErrors.push(`${at} is ${probeValueShape(component)}, not a component instance`);
      continue;
    }
    const pins = readMember(component, 'getAllPins');
    if (typeof pins.value !== 'function') {
      lookup.readErrors.push(
        `${at}: getAllPins is not a function (typeof ${typeof pins.value})`
          + (pins.error === undefined ? '' : ` — ${pins.error}`),
      );
      continue;
    }
    let list: unknown;
    try {
      list = await settle(pins.value.call(component));
    } catch (error) {
      lookup.readErrors.push(`${at}: getAllPins() threw ${probeErrorText(error)}`);
      continue;
    }
    if (!Array.isArray(list)) {
      lookup.readErrors.push(
        `${at}: getAllPins() answered ${probeValueShape(list)}, not an array`,
      );
      continue;
    }
    let unnamed = 0;
    for (const pin of list) {
      const id = await getState(pin, 'PrimitiveId');
      if (typeof id !== 'string' || !id) {
        unnamed += 1;
        continue;
      }
      if (id !== padId) continue;
      lookup.matches += 1;
      if (lookup.pad === null) lookup.pad = pin;
    }
    if (unnamed) {
      // A pin whose id will not read could be the one asked for, so the scan
      // is incomplete — the same reason a truncated scan cannot answer "no".
      lookup.readErrors.push(`${at}: ${unnamed} pin(s) whose getState_PrimitiveId would not read`);
    }
  }
  return lookup;
}

/**
 * The bounded ComponentPad fallback for `pad.connected`, and its evidence.
 *
 * The rule the 550B machine run forces: the base pad instance lacking the
 * method is **not** the same fact as the component pad lacking it, so the
 * answer must say which one was measured (`resolution`) and what the walk saw
 * (`componentFallback`). Only a **complete** walk may keep a negative answer:
 *
 * - one match and a callable method → the ordinary call path, reported with
 *   `resolution: 'component'` (gaps and truncation still disclosed);
 * - one match and the method still missing, with no gaps → `absent`, now with
 *   the evidence that the component pad was checked;
 * - more than one match → `error`/ambiguous: the id is not unique and taking
 *   the first one would be a guess;
 * - no match, or a match, with any read gap or a truncated scan → `error`
 *   whose text says the scan did not complete, because "the ComponentPad has
 *   no such method either" cannot be claimed from an incomplete walk;
 * - the component namespace or its `getAll` unusable → `unavailable`.
 */
async function probeComponentPadFallback(
  request: ProbeInstanceRequest,
  eda: Eda,
  limit: number,
  directValue: unknown,
): Promise<Record<string, unknown>> {
  const hostMethod = PROBE_INSTANCE_HOST_METHOD[request.method];
  const id = JSON.stringify(request.primitiveId);
  const lookup = await findComponentPad(eda, request.primitiveId);
  const componentFallback = {
    components: lookup.components,
    matches: lookup.matches,
    readErrors: lookup.readErrors,
    truncated: lookup.truncated,
  };
  const base: Record<string, unknown> = { componentFallback, resolution: 'component' };
  const direct = `${hostMethod} is not a function on the base pad instance `
    + `(typeof ${typeof directValue})`;
  const gaps = (): string => {
    const parts: string[] = [];
    if (lookup.readErrors.length) {
      parts.push(`${lookup.readErrors.length} component read(s) failed: `
        + lookup.readErrors.slice(0, 3).join('; '));
    }
    if (lookup.truncated) {
      parts.push(`only the first ${PROBE_COMPONENT_CAP} components were inspected`);
    }
    return parts.length ? ` — the scan did not complete: ${parts.join('; ')}` : '';
  };

  if (lookup.unavailable !== undefined) {
    return {
      ...base,
      status: 'unavailable',
      error: `${direct}, and the component-pad fallback could not run: ${lookup.unavailable}`,
    };
  }
  if (lookup.error !== undefined) {
    return {
      ...base,
      status: 'error',
      error: `${direct}, and the component-pad fallback could not run: ${lookup.error}`,
    };
  }
  if (lookup.matches > 1) {
    return {
      ...base,
      status: 'error',
      error: `${lookup.matches} component pads answer getState_PrimitiveId ${id} — ambiguous, `
        + 'and taking the first match would be a guess',
    };
  }
  if (lookup.matches === 0) {
    if (lookup.readErrors.length || lookup.truncated) {
      return {
        ...base,
        status: 'error',
        error: `${direct}, and no component pad answered ${id} in the `
          + `${lookup.components}-component walk, but${gaps()} — so "no ComponentPad has it `
          + 'either" is not a claim this walk can support',
      };
    }
    return {
      ...base,
      status: 'absent',
      error: `${direct}, and the complete ${lookup.components}-component walk found no `
        + `ComponentPad answering ${id}`,
    };
  }

  const pad = lookup.pad;
  const member = readMember(pad, hostMethod);
  if (member.error !== undefined) {
    return { ...base, status: 'error', error: `read ${hostMethod} on the component pad: ${member.error}` };
  }
  if (typeof member.value !== 'function') {
    if (lookup.readErrors.length || lookup.truncated) {
      return {
        ...base,
        status: 'error',
        error: `${direct}, and the unique ComponentPad for ${id} does not expose ${hostMethod} `
          + `(typeof ${typeof member.value}) either, but${gaps()}`,
      };
    }
    return {
      ...base,
      status: 'absent',
      error: `${direct}, and neither does the unique ComponentPad for ${id} `
        + `(typeof ${typeof member.value}) — both instances were measured`,
    };
  }
  return { ...base, ...(await probeInstanceCall(request, pad, member.value, limit)) };
}

/** The `instances` mode's answer body, minus the version/connector/topLevel header. */
async function probeInstances(
  params: Record<string, unknown>,
  eda: Eda,
): Promise<Record<string, unknown>> {
  const requests = probeInstanceRequests(params);
  const limit = probeInstanceLimit(params);
  // The page guard runs before any `get()`: a get on a page that is not in
  // front would answer ids belonging to another document.
  const page = await requirePcbFocus(eda);
  const rows: Array<Record<string, unknown>> = [];
  for (const request of requests) {
    rows.push(await probeInstanceRow(request, eda, limit));
  }
  return { page, readOnly: true, instances: rows };
}

export const sysProbe: ActionHandler = async (params, eda) => {
  const version = (() => {
    try {
      return String((eda as any)?.sys_Environment?.getEditorCurrentVersion?.(true) ?? '');
    } catch {
      return '';
    }
  })();

  // Enumerating the top level is itself the measurement: `eda` is a *context
  // global*, not a `globalThis` property, and this list is the only direct
  // evidence of how many namespaces the host actually binds.
  const topLevel: string[] = (() => {
    try {
      const names = Object.getOwnPropertyNames(eda ?? {});
      for (const key of ['eda', 'globalThis', 'window', 'self']) {
        if (!names.includes(key)) names.push(key);
      }
      return [...new Set(names)].sort();
    } catch {
      return [];
    }
  })();

  // `instances` mode (550B): does this build answer the three methods the type
  // package declares on **PCB primitive instances**? Checked first, so a call
  // that carries `instances` together with `realm`/`call`/`checks`/… is refused
  // as the conflict it is instead of being answered by whichever branch happens
  // to come first.
  if (params?.instances !== undefined || params?.limit !== undefined) {
    return { version, connector: VERSION, topLevel, ...(await probeInstances(params, eda)) };
  }

  // `realm` mode (R4 stage 1): can this realm execute a string? Read-only,
  // constant code only — see `realmProbe`.
  if (params?.realm !== undefined) {
    if (params.realm !== true) {
      throw new ActionError('BAD_REQUEST', 'sys.probe params.realm is a switch: pass true (no code is accepted)');
    }
    return { version, connector: VERSION, topLevel, realm: await realmProbe() };
  }

  // `call` mode (025): dispatch one registered **read-only** action by name.
  // Exists because the daemon's catalogue is a load-time constant, so a freshly
  // registered action is unreachable until the daemon is restarted — see
  // `PROBE_CALL_ACTIONS` for the rule and the reasoning. The handler is invoked
  // exactly as `buildHandlers` would invoke it, so the answer is the registered
  // action's own answer, not a re-implementation of it.
  if (params?.call !== undefined) {
    const request = params.call;
    if (!request || typeof request !== 'object' || Array.isArray(request)) {
      throw new ActionError(
        'BAD_REQUEST',
        'sys.probe params.call must be an object {action, params?}',
      );
    }
    const name = String((request as Record<string, unknown>).action ?? '');
    const handler = PROBE_CALL_ACTIONS[name];
    if (!handler) {
      throw new ActionError(
        'BAD_REQUEST',
        `sys.probe call mode only dispatches ${Object.keys(PROBE_CALL_ACTIONS).join(' | ')} `
          + `(asked for ${JSON.stringify(name)}) — the list is closed to read-only actions so `
          + "this channel can never bypass the daemon's create gate",
        { action: name, allowed: Object.keys(PROBE_CALL_ACTIONS) },
      );
    }
    const inner = (request as Record<string, unknown>).params;
    if (inner !== undefined && (!inner || typeof inner !== 'object' || Array.isArray(inner))) {
      throw new ActionError('BAD_REQUEST', 'sys.probe params.call.params must be an object');
    }
    const forwarded = (inner ?? {}) as Record<string, unknown>;
    const result = await handler(forwarded, eda);
    return {
      version,
      connector: VERSION,
      topLevel,
      call: { action: name, params: forwarded, result },
    };
  }

  if (params?.checks) {
    // `checks: true` (or an empty object) means "use the offline table" —
    // the names the type package declares for the namespaces the roadmap
    // depends on. An explicit object overrides it name by name.
    const requested: Record<string, unknown> =
      params.checks === true || (typeof params.checks === 'object'
        && Object.keys(params.checks).length === 0)
        ? { ...PROBE_CHECKS }
        : { ...(params.checks as Record<string, unknown>) };
    return { version, connector: VERSION, topLevel, checks: probeChecks(requested, eda) };
  }

  const namespaces: string[] = Array.isArray(params?.namespaces)
    ? (params.namespaces as unknown[]).map((v) => String(v)).filter(Boolean)
    : [String(params?.namespace ?? 'sch_ManufactureData')];
  const functionsOnly = params?.functionsOnly === true;

  const detail: Record<string, unknown> = {};
  for (const name of namespaces) {
    // Even reading the namespace is a trap invocation on this host — the same
    // reason `probeChecks` wraps it. An unguarded read here killed the *whole*
    // enumeration run on 2026-09-14 while `checks` kept working.
    const nsRead = readMember(eda, name);
    const ns = nsRead.value;
    if (nsRead.error !== undefined) {
      detail[name] = { present: false, error: `read ${name}: ${nsRead.error}` };
      continue;
    }
    const present = !!ns && typeof ns === 'object';
    const members: Record<string, string[]> = { functions: [], data: [] };
    const own: string[] = [];
    const walkErrors: string[] = [];
    if (present) {
      // Namespaces are class instances, so the members live on the prototype
      // (and possibly a prototype chain) — `Object.keys(ns)` alone returned
      // `[]` on 2026-09-14. `walkPrototypeNames` guards every level, because a
      // host *exotic* object can throw from `getPrototypeOf`: the whole first
      // probe run died with "reading 'prototype'" on every namespace, and one
      // bad level must cost one line of the report, never the whole answer.
      own.push(...walkPrototypeNames(ns, (key) => key !== 'constructor', walkErrors));
      for (const key of own) {
        let value: unknown;
        try {
          value = ns[key];
        } catch (error) {
          walkErrors.push(`read ${key}: ${String((error as Error)?.message ?? error)}`);
          continue;
        }
        if (typeof value === 'function') members.functions.push(key);
        else if (!functionsOnly) members.data.push(key);
      }
    }
    members.functions.sort();
    members.data.sort();
    detail[name] = {
      present,
      kind: typeof ns,
      ownNames: own.length,
      functions: members.functions,
      ...(functionsOnly ? {} : { data: members.data }),
      ...(walkErrors.length ? { errors: walkErrors } : {}),
    };
  }

  return { version, connector: VERSION, topLevel, namespaces: detail };
};

// --------------------------------------------------------------------------
// 559: `pcb.connection_probe` — host evidence for one pad-to-pad connection
// --------------------------------------------------------------------------

/**
 * What this action is, and what it deliberately is **not**.
 *
 * 550B measured the three instance methods on EDA 4.1.100
 * (`getConnectedPrimitives`, `getEntireTrack`, `getAdjacentPrimitives`), but
 * `sys.probe`'s `instances` mode answers primitive **ids** for primitives the
 * caller already names — that is not a connection between two *named pads*, and
 * it is not a net path either. This action takes the two ends the way a
 * schematic caller thinks of them (`R1.3`), resolves each to its
 * `IPCB_PrimitiveComponentPad` in **one** bounded component walk, and then
 * collects what the host says those pads are **directly** connected to.
 *
 * **Direct-only, because `getEntireTrack` was measured and rejected** (559B).
 * On one net the offline 550 model separates into six disconnected copper
 * components, `getEntireTrack(true)` answered 76 ids with `truncated: true` and
 * four of those ids belonged to other components (`evidence/559/entire-track-rejection.json`).
 * An id set is therefore not a connected component, and membership in one is
 * not proof of physical connectivity — so this action no longer calls
 * `getEntireTrack` at all. What is left is directly measurable: both ends
 * answering the same typed `Line`/`Arc`, or one end answering the other end's
 * own pad id. Multi-hop copper would need an `getAdjacentPrimitives` graph
 * contract and its own live validation; it is not claimed here.
 *
 * It collects **evidence only**: no `verdict`, no `path`, no `sharedIds`. The
 * intersection that decides CONNECTED / NOT_PROVEN / INDETERMINATE is a pure
 * function on the offline side, so the rule has one home and can be tested
 * without an editor. Everything that could make a negative answer wrong — a
 * truncated scan, an unreadable component/pin, an unnameable primitive, an
 * unknown primitive type, any cap — is disclosed in `errors` / `unknown` /
 * `ignored` / `coverage`, never swallowed and never guessed at.
 *
 * Read-only in the strong sense: the only host calls are `getAll`,
 * `getAllPins`, `getState_*` and `getConnectedPrimitives(false)`. Nothing
 * opens, focuses, writes or rearranges anything, and the 550B page guard
 * refuses a focus that is not provably a PCB before the first read.
 */

/** The closed parameter set: both ends are `REF.PAD` and nothing else. */
const CONNECTION_KEYS = ['from', 'to'] as const;

/** How many directly connected primitives one end may report (host order). */
const CONNECTION_DIRECT_CAP = 16;

/**
 * Every value `EPCB_PrimitiveType` declares on `IPCB_Primitive`, as the host
 * spells them (`@jlceda/pro-api-types`). A returned primitive is classified by
 * reading `getState_PrimitiveType`; a type outside this table is `unknown` and
 * is **not followed**, because "which catalogue entry is this" would be a guess.
 */
const CONNECTION_PRIMITIVE_TYPES = new Set([
  'Arc', 'Component', 'Pad', 'ComponentPad', 'Polyline', 'Pour', 'Fill',
  'Region', 'Line', 'Via', 'Dimension', 'Image', 'Object', 'Poured', 'String',
  'Attribute',
]);

/**
 * The two types whose *direct* answer can be shared copper. `getEntireTrack` is
 * not called on them (559B), so this set only classifies: a `Line`/`Arc` is
 * neither a pad nor an unknown type.
 */
const CONNECTION_TRACK_TYPES = new Set(['Line', 'Arc']);

/** The types that can be the *other pad* and therefore direct evidence on their own. */
const CONNECTION_PAD_TYPES = new Set(['Pad', 'ComponentPad']);

/** One end of the query, as the caller spelled it. */
type ConnectionEnd = {
  key: 'from' | 'to';
  designator: string;
  pad: string;
  text: string;
};

/** What one end's pad resolution measured, gaps included. */
type ConnectionPadRow = {
  end: ConnectionEnd;
  status: 'resolved' | 'absent' | 'ambiguous' | 'incomplete' | 'unavailable' | 'error';
  error?: string;
  pad: any | null;
  primitiveId: string | null;
  padNumber: string | null;
  net: string | null;
  type: string | null;
  matches: number;
  resolution: {
    components: number;
    matches: number;
    candidates: string[];
    readErrors: string[];
    truncated: boolean;
    complete: boolean;
  };
};

/** Everything the collection stages share: gaps are appended, never replaced. */
type ConnectionCollector = {
  errors: string[];
  unknown: Array<Record<string, unknown>>;
  ignored: Array<Record<string, unknown>>;
};

/** One end's direct-call answer: ids and their types, or the failure that stood in for them. */
type ConnectionDirect = {
  ok: boolean;
  count?: number;
  ids?: string[];
  items?: Array<{ primitiveId: string | null; type: string | null }>;
  truncated?: boolean;
  unreadable?: number;
  error?: string;
};

/**
 * `params.from` / `params.to`: one `"REF.PAD"` string.
 *
 * The split is at the **last** dot so a *designator that itself contains dots*
 * still parses (the pad is always the trailing segment — a pad number that
 * contains a dot cannot be expressed); a designator without a dot, or
 * an empty side, is malformed and refused rather than scanned for.
 */
function connectionEnd(params: Record<string, unknown>, key: 'from' | 'to'): ConnectionEnd {
  const raw = params[key];
  if (typeof raw !== 'string') {
    throw new ActionError(
      'BAD_REQUEST',
      `pcb.connection_probe params.${key} must be a "REF.PAD" string (got ${probeValueShape(raw)})`,
    );
  }
  const text = raw.trim();
  const at = text.lastIndexOf('.');
  const designator = at > 0 ? text.slice(0, at) : '';
  const pad = at > 0 ? text.slice(at + 1) : '';
  if (!designator || !pad) {
    throw new ActionError(
      'BAD_REQUEST',
      `pcb.connection_probe params.${key} must be "REF.PAD" — a component designator, one dot, `
        + `a pad number (got ${JSON.stringify(raw)})`,
    );
  }
  return { key, designator, pad, text };
}

/** Both ends, with unknown keys refused before the host is touched. */
function connectionParams(params: Record<string, unknown> | undefined): {
  from: ConnectionEnd;
  to: ConnectionEnd;
} {
  const box = params ?? {};
  const allowed = new Set<string>(CONNECTION_KEYS);
  const extra = Object.keys(box).filter((key) => !allowed.has(key));
  if (extra.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `pcb.connection_probe takes only ${CONNECTION_KEYS.join(' | ')} — the allowed keys are `
        + `${CONNECTION_KEYS.join(', ')}, and ${extra.join(', ')} is not one of them`,
    );
  }
  return { from: connectionEnd(box, 'from'), to: connectionEnd(box, 'to') };
}

/**
 * Resolve both ends in **one** bounded component scan.
 *
 * Matching is stricter than 550B's fallback on purpose: a component's
 * `getState_Designator` **and** its pad's `getState_PadNumber` must both match
 * the end the caller named, so `R1.3` cannot be answered by `R1`'s pad 3 of a
 * different component or by `R10`'s pad 3. The pad's own public fields
 * (`PrimitiveId`, `Net`, `PrimitiveType`, …) come from `snapshot`, the same
 * reader `pcb.readback` uses — nothing is invented, nothing is written.
 *
 * Every failure keeps its own name and the scan continues: a component whose
 * designator will not read could be the target, so its pads are not silently
 * passed over; a component whose `getAllPins` is missing, throws or answers a
 * non-array is one `readErrors` line. `matches` is the honest count, so a
 * duplicated designator+pad pair is reported as ambiguous instead of the first
 * match being taken.
 */
async function scanConnectionPads(eda: Eda, ends: ConnectionEnd[]): Promise<{
  rows: ConnectionPadRow[];
  components: number;
  truncated: boolean;
  readErrors: string[];
  ignored: Array<Record<string, unknown>>;
  unavailable?: string;
  error?: string;
}> {
  const MANAGER = 'pcb_PrimitiveComponent';
  const readErrors: string[] = [];
  const ignored: Array<Record<string, unknown>> = [];
  const rows: ConnectionPadRow[] = ends.map((end) => ({
    end,
    status: 'absent',
    pad: null,
    primitiveId: null,
    padNumber: null,
    net: null,
    type: null,
    matches: 0,
    resolution: { components: 0, matches: 0, candidates: [], readErrors: [], truncated: false, complete: false },
  }));
  const result = { rows, components: 0, truncated: false, readErrors, ignored };
  const refuse = (verdict: 'unavailable' | 'error', text: string) => {
    for (const row of rows) {
      row.status = verdict;
      row.error = text;
    }
    return result;
  };

  const nsRead = readMember(eda, MANAGER);
  const ns = nsRead.value;
  if (nsRead.error !== undefined) {
    return refuse('unavailable', `read ${MANAGER}: ${nsRead.error}`);
  }
  if (!ns || (typeof ns !== 'object' && typeof ns !== 'function')) {
    return refuse('unavailable', `${MANAGER} is not available in this editor version (typeof ${typeof ns})`);
  }
  const getAll = readMember(ns, 'getAll');
  if (typeof getAll.value !== 'function') {
    return refuse(
      'unavailable',
      getAll.error !== undefined
        ? `read ${MANAGER}.getAll: ${getAll.error}`
        : `${MANAGER}.getAll is not a function on this build (typeof ${typeof getAll.value})`,
    );
  }

  let components: unknown;
  try {
    components = await settle(getAll.value.call(ns));
  } catch (error) {
    return refuse('error', `${MANAGER}.getAll() threw ${probeErrorText(error)}`);
  }
  if (!Array.isArray(components)) {
    return refuse(
      'error',
      `${MANAGER}.getAll() answered ${probeValueShape(components)}, not an array — an empty page `
        + 'is [] and this is not that',
    );
  }
  result.truncated = components.length > PROBE_COMPONENT_CAP;

  let otherDesignators = 0;
  for (const component of components.slice(0, PROBE_COMPONENT_CAP)) {
    result.components += 1;
    const at = `component #${result.components}`;
    if (!component || (typeof component !== 'object' && typeof component !== 'function')) {
      readErrors.push(`${at} is ${probeValueShape(component)}, not a component instance`);
      continue;
    }
    const designator = await getState(component, 'Designator');
    if (typeof designator !== 'string' || !designator) {
      // It could be one of the two ends, so the scan is incomplete — the same
      // reason a truncated scan cannot answer "no".
      readErrors.push(`${at}: Designator read ${probeValueShape(designator)}`);
      continue;
    }
    const targeted = rows.filter((row) => row.end.designator === designator);
    if (!targeted.length) {
      otherDesignators += 1;
      continue;
    }
    const pins = readMember(component, 'getAllPins');
    if (typeof pins.value !== 'function') {
      readErrors.push(
        `${at} (${designator}): getAllPins is not a function (typeof ${typeof pins.value})`
          + (pins.error === undefined ? '' : ` — ${pins.error}`),
      );
      continue;
    }
    let list: unknown;
    try {
      list = await settle(pins.value.call(component));
    } catch (error) {
      readErrors.push(`${at} (${designator}): getAllPins() threw ${probeErrorText(error)}`);
      continue;
    }
    if (!Array.isArray(list)) {
      readErrors.push(`${at} (${designator}): getAllPins() answered ${probeValueShape(list)}, not an array`);
      continue;
    }

    let otherPads = 0;
    for (const pin of list) {
      const pinErrors: string[] = [];
      const fields = await snapshot(pin, 40, pinErrors);
      for (const line of pinErrors) readErrors.push(`${at} (${designator}) pin: ${line}`);
      const padNumber = fields.PadNumber;
      const padText = typeof padNumber === 'string'
        ? padNumber
        : typeof padNumber === 'number' ? String(padNumber) : null;
      if (padText === null) {
        readErrors.push(
          `${at} (${designator}): a pin's PadNumber read ${probeValueShape(padNumber)} — it could be `
            + 'one of the asked-for pads, so this walk cannot answer "no"',
        );
        continue;
      }
      const matched = targeted.filter((row) => row.end.pad === padText);
      if (!matched.length) {
        otherPads += 1;
        continue;
      }
      const primitiveId = typeof fields.PrimitiveId === 'string' && fields.PrimitiveId
        ? fields.PrimitiveId
        : null;
      const net = typeof fields.Net === 'string' ? fields.Net : null;
      const type = typeof fields.PrimitiveType === 'string' ? fields.PrimitiveType : null;
      if (primitiveId === null) {
        readErrors.push(
          `${at} (${designator}) pad ${padText}: PrimitiveId read ${probeValueShape(fields.PrimitiveId)} `
            + '— the pad cannot be named in the evidence',
        );
      }
      for (const row of matched) {
        row.matches += 1;
        if (primitiveId !== null) row.resolution.candidates.push(primitiveId);
        if (row.pad === null) {
          row.pad = pin;
          row.primitiveId = primitiveId;
          row.padNumber = padText;
          row.net = net;
          row.type = type;
        }
      }
    }
    if (otherPads) {
      ignored.push({ scope: 'scan', reason: 'other-pad-number', component: designator, pads: otherPads });
    }
  }
  if (otherDesignators) {
    ignored.push({ scope: 'scan', reason: 'other-designator', components: otherDesignators });
  }

  const complete = !result.truncated && readErrors.length === 0;
  for (const row of rows) {
    row.resolution.components = result.components;
    row.resolution.readErrors = [...readErrors];
    row.resolution.truncated = result.truncated;
    row.resolution.complete = complete;
    row.resolution.candidates = [...new Set(row.resolution.candidates)].sort();
    row.resolution.matches = row.matches;
    if (row.matches > 1) {
      row.status = 'ambiguous';
      row.pad = null;
      row.error = `${row.matches} component pads answer ${row.end.text} (component ${row.end.designator}, `
        + `pad ${row.end.pad}) — taking the first match would be a guess`;
    } else if (row.matches === 1) {
      row.status = 'resolved';
    } else if (!complete) {
      row.status = 'incomplete';
      row.error = `no component pad answered ${row.end.text} in the ${result.components}-component walk, `
        + `but the walk did not complete (${result.truncated ? `only the first ${PROBE_COMPONENT_CAP} `
        + 'components were inspected' : `${readErrors.length} read(s) failed`}) — so "it is not on this `
        + 'page" is not a claim this walk can support';
    } else {
      row.status = 'absent';
      row.error = `the complete ${result.components}-component walk found no component pad for ${row.end.text}`;
    }
  }
  return result;
}

/**
 * One resolved ComponentPad's direct answer, classified.
 *
 * `getConnectedPrimitives(false)` is the measured call on
 * `IPCB_PrimitiveComponentPad` (the base `IPCB_PrimitivePad` has no such
 * method — that was 550B's finding). Each returned primitive is **typed** by
 * reading `getState_PrimitiveType`:
 *
 * - `Line`/`Arc` → a typed item, and direct evidence when both ends name it;
 * - `Pad`/`ComponentPad` → kept in `items` as direct evidence (the other end of
 *   a pad-to-pad connection may answer exactly this way);
 * - `Via`/`Fill`/`Pour`/`Polyline` and every other known type → listed in
 *   `unknown` and never followed, because "copper that touches" is not the same
 *   claim as "same direct primitive";
 * - a type that will not read as one of the declared strings → also `unknown`.
 *
 * No `getEntireTrack` call is made here any more: 559B measured it returning ids
 * from other, offline-disconnected copper components, so it proves nothing
 * about connectivity and its id budget is gone with it.
 */
async function connectionDirect(
  row: ConnectionPadRow,
  collector: ConnectionCollector,
): Promise<ConnectionDirect | null> {
  if (row.pad === null) return null;
  const end = row.end;
  const member = readMember(row.pad, 'getConnectedPrimitives');
  if (member.error !== undefined) {
    const message = `read getConnectedPrimitives on the ComponentPad for ${end.text}: ${member.error}`;
    collector.errors.push(`${end.key}: ${message}`);
    return { ok: false, error: message };
  }
  if (typeof member.value !== 'function') {
    const message = `getConnectedPrimitives is not a function on the ComponentPad resolved for `
      + `${end.text} (typeof ${typeof member.value})`;
    collector.errors.push(`${end.key}: ${message}`);
    return { ok: false, error: message };
  }
  let answer: unknown;
  try {
    answer = await settle(member.value.call(row.pad, false));
  } catch (error) {
    const message = `getConnectedPrimitives(false) threw ${probeErrorText(error)}`;
    collector.errors.push(`${end.key}: ${message}`);
    return { ok: false, error: message };
  }
  if (!Array.isArray(answer)) {
    const message = `getConnectedPrimitives(false) answered ${probeValueShape(answer)}, not an array — an `
      + 'empty connection list is [] and this is not that';
    collector.errors.push(`${end.key}: ${message}`);
    return { ok: false, error: message };
  }

  const items: Array<{ primitiveId: string | null; type: string | null }> = [];
  const seen = new Set<string>();
  let unreadable = 0;
  for (const entry of answer.slice(0, CONNECTION_DIRECT_CAP)) {
    const id = await getState(entry, 'PrimitiveId');
    const typeRead = await getState(entry, 'PrimitiveType');
    const primitiveId = typeof id === 'string' && id ? id : null;
    const type = typeof typeRead === 'string' && CONNECTION_PRIMITIVE_TYPES.has(typeRead) ? typeRead : null;
    if (primitiveId === null) {
      unreadable += 1;
      collector.unknown.push({
        end: end.key,
        reason: 'primitive-id-unreadable',
        primitiveId: null,
        type,
      });
      continue;
    }
    if (type === null) {
      collector.unknown.push({
        end: end.key,
        reason: 'primitive-type-unknown',
        primitiveId,
        type: typeof typeRead === 'string' ? typeRead : null,
      });
      continue;
    }
    if (seen.has(primitiveId)) {
      collector.ignored.push({ end: end.key, reason: 'duplicate-primitive', primitiveId });
      continue;
    }
    seen.add(primitiveId);
    items.push({ primitiveId, type });
    if (!CONNECTION_TRACK_TYPES.has(type) && !CONNECTION_PAD_TYPES.has(type)) {
      collector.unknown.push({
        end: end.key,
        reason: 'not-a-track',
        primitiveId,
        type,
      });
    }
  }
  const ids = [...new Set(items.map((item) => item.primitiveId))].filter((id): id is string => !!id).sort();
  return {
    ok: true,
    count: answer.length,
    ids,
    truncated: answer.length > CONNECTION_DIRECT_CAP,
    items,
    ...(unreadable ? { unreadable } : {}),
  };
}

/**
 * `pcb.connection_probe` — the host half of `boardwise pcb connection`.
 *
 * Two `REF.PAD` strings in, host evidence out:
 * `{page, readOnly, from, to, errors, unknown, ignored, coverage}`. Each end
 * carries its resolution evidence (designator, pad id, pad number, net, the
 * honest match count and whether the scan completed) and its **direct**
 * `getConnectedPrimitives(false)` answer. There is no `tracks[]`: 559B removed
 * the `getEntireTrack` call after measuring it return ids from other
 * offline-disconnected copper components, so the action collects no track
 * membership at all. There is no verdict here by design — see the section
 * comment above.
 *
 * The page guard is 550B's `requirePcbFocus`, called **before** the first read:
 * the focused page must be exactly a PCB, "a PCB exists" and "a PCB is in
 * front" are different facts, and a wrong-page read would answer primitives of
 * another document. Nothing is opened or focused on the caller's behalf.
 */
export const pcbConnectionProbe: ActionHandler = async (params, eda) => {
  const { from, to } = connectionParams(params);
  const page = await requirePcbFocus(eda);
  const scan = await scanConnectionPads(eda, [from, to]);
  const collector: ConnectionCollector = {
    errors: [],
    unknown: [],
    ignored: [...scan.ignored],
  };

  const ends: Array<Record<string, unknown>> = [];
  const directTruncated: Record<string, boolean> = {};
  const directReported: Record<string, number> = {};
  for (const row of scan.rows) {
    const direct = await connectionDirect(row, collector);
    directTruncated[row.end.key] = direct?.truncated === true;
    directReported[row.end.key] = direct?.ok === true ? (direct.items?.length ?? 0) : 0;
    ends.push({
      ref: { designator: row.end.designator, pad: row.end.pad },
      status: row.status,
      ...(row.error === undefined ? {} : { error: row.error }),
      resolution: row.resolution,
      pad: row.pad === null
        ? null
        : {
          primitiveId: row.primitiveId,
          padNumber: row.padNumber,
          net: row.net,
          type: row.type,
        },
      direct,
    });
  }

  const errors = [...scan.readErrors.map((line) => `scan: ${line}`), ...collector.errors];
  const scanComplete = scan.truncated === false && scan.readErrors.length === 0
    && scan.unavailable === undefined && scan.error === undefined;
  const resolved = scan.rows.every((row) => row.status === 'resolved');
  const directOk = ends.every((end) => {
    const direct = end.direct as ConnectionDirect | null;
    return direct !== null && direct.ok === true;
  });
  const coverage = {
    scan: {
      manager: 'pcb_PrimitiveComponent',
      cap: PROBE_COMPONENT_CAP,
      components: scan.components,
      truncated: scan.truncated,
      readErrors: scan.readErrors.length,
      complete: scanComplete,
    },
    direct: {
      perEnd: CONNECTION_DIRECT_CAP,
      reported: { from: directReported.from, to: directReported.to },
      truncated: { from: directTruncated.from, to: directTruncated.to },
    },
    unknown: collector.unknown.length,
    ignored: collector.ignored.length,
    errors: errors.length,
    // The one summary a caller may read as "nothing was withheld": complete
    // identity resolution, no read gap, no unknown item, no cap hit.
    complete: scanComplete && resolved && directOk
      && collector.unknown.length === 0 && errors.length === 0
      && !directTruncated.from && !directTruncated.to,
  };
  return {
    page,
    readOnly: true,
    from: ends[0],
    to: ends[1],
    errors,
    unknown: collector.unknown,
    ignored: collector.ignored,
    coverage,
  };
};

// --------------------------------------------------------------------------
// 562A: `pcb.path_probe` — multi-hop adjacency evidence, no verdict
// --------------------------------------------------------------------------

/**
 * The 562 contract asks a different question from 559: not "do these two pads
 * name the same direct primitive", but "what does the host say each piece of
 * copper is adjacent to", so a caller can walk several hops. 559 stays
 * direct-only and untouched; this action is the graph collector beside it.
 *
 * What it collects, and what it deliberately does not decide:
 *
 * - **Vertices** are typed: `{primitiveId, type, net}` keyed by
 *   `(type, primitiveId)`, because an id alone does not say which catalogue
 *   entry it belongs to. `net` filters (`other-net` is ignored, a missing net is
 *   unknown and is never expanded) and is never proof of connectivity.
 * - **Edges** each point at one concrete host call: `{from, to, method,
 *   callIndex, hostOrder}`. `callIndex` is the global order of the
 *   `getConnectedPrimitives(false)` / `getAdjacentPrimitives()` invocation and
 *   `hostOrder` the position inside that answer, so every hop is traceable.
 * - **Each direction is recorded separately.** When A's answer names B, that is
 *   one edge A→B from A's call; when B's answer names A, that is a second edge
 *   B→A from B's call. The conservative 562 §5.2 rule ("only reciprocal
 *   adjacency counts as proof") is a pure function on the Python side, so the
 *   Connector neither drops a one-way edge nor promotes it: dropping it would
 *   hide evidence, promoting it would be a verdict.
 * - **`getEntireTrack` is never called** (559B: its id set spans other,
 *   offline-disconnected copper components). `getAdjacentPrimitives()` is the
 *   only expansion seam, and only `Line`/`Via` are expanded — `Arc` is
 *   `unknown:arc-unverified` until a real sample unlocks it (562 §4.8), and a
 *   `Pad`→`Via` answer is `unknown:pad-via-contact` and never a seed (§4.7).
 * - **Budgets are fixed and disclosed**: 64 candidates per answer, 512 vertices,
 *   512 adjacent calls, 2048 candidate edges, 120 s checked between host reads.
 *   A cap hit is `unknown:budget-exhausted` with the budget that ran out, and
 *   whatever was not expanded is `frontier[]` — never a silent truncation.
 *
 * There is no `verdict`, `path`, `hopCount`, `viaCount` or `sharedIds` here: the
 * BFS, the reciprocity rule and the three-state answer are Python's work (562B).
 * Read-only in the strong sense — the only host calls are `getAll`,
 * `getAllPins`, `getState_*`, `get(id)` on the line/via managers,
 * `getConnectedPrimitives(false)` and `getAdjacentPrimitives()`.
 */

/** How many candidates one direct/adjacent answer contributes (host order). */
const PATH_PER_CALL_CAP = 64;

/** How many vertices the collected graph may hold. */
const PATH_VERTEX_CAP = 512;

/** How many `getAdjacentPrimitives()` calls the collection may make. */
const PATH_ADJACENT_CAP = 512;

/** How many candidate edges may be recorded. */
const PATH_EDGE_CAP = 2048;

/** The time budget, checked between host reads (the host call itself is not cancellable). */
const PATH_TIME_BUDGET_MS = 120000;

/** The types that can be expanded through their manager. */
const PATH_EXPANDABLE_TYPES = new Set(['Line', 'Via']);

/** The managers that answer `get(id)` for those types. */
const PATH_MANAGER_BY_TYPE: Record<string, string> = {
  Line: 'pcb_PrimitiveLine',
  Via: 'pcb_PrimitiveVia',
};

/**
 * Poured copper. Excluded on purpose, exactly like the offline 550 model: it is
 * not a bridge this action claims to prove (`ignored:pour-excluded`).
 */
const PATH_POUR_TYPES = new Set(['Fill', 'Pour', 'Poured', 'PLANE']);

/** A vertex reference: the identity is `(type, primitiveId)`, never the id alone. */
type PathRef = { primitiveId: string; type: string };

/** One collected vertex, with the net it was read with. */
type PathGraphNode = PathRef & {
  net: string;
  layer: string | number | null;
  expandable: boolean;
  seed: boolean;
  expanded: boolean;
  attempted: boolean;
};

/** One collected edge — one host call, one answer position. */
type PathEdge = {
  from: PathRef;
  to: PathRef;
  method: 'getConnectedPrimitives' | 'getAdjacentPrimitives';
  kind: 'pad-direct' | 'pad-direct-other-pad' | 'adjacent' | 'adjacent-to-endpoint-pad';
  callIndex: number;
  hostOrder: number;
};

/** What one candidate read measured. */
type PathReading = {
  ok: boolean;
  ref: PathRef | null;
  net: string | null;
  layer: string | number | null;
  primitiveId: string | null;
  type: string | null;
  code?: string;
  detail?: string;
};

/** Everything the collection stages share. */
type PathGraph = {
  nodes: Map<string, PathGraphNode>;
  edges: PathEdge[];
  unknown: Array<Record<string, unknown>>;
  ignored: Array<Record<string, unknown>>;
  errors: string[];
  directCalls: number;
  adjacentCalls: number;
  nextCall: number;
  perCallTruncated: number;
  layerUnreadable: number;
  nodesTruncated: boolean;
  edgesTruncated: boolean;
  stop: null | { budget: 'vertices' | 'adjacent-calls' | 'edges' | 'time'; detail: string };
  startedAt: number;
};

function pathKeyOf(ref: PathRef): string {
  return `${ref.type}\u0001${ref.primitiveId}`;
}

function pathRefOf(ref: PathRef): PathRef {
  return { primitiveId: ref.primitiveId, type: ref.type };
}

/** The one order the contract allows: `(type, primitiveId)`, never host order. */
function pathCompare(a: PathRef, b: PathRef): number {
  if (a.type !== b.type) return a.type < b.type ? -1 : 1;
  if (a.primitiveId !== b.primitiveId) return a.primitiveId < b.primitiveId ? -1 : 1;
  return 0;
}

/** Record the first budget that ran out, and say which one it was. */
function pathStop(
  graph: PathGraph,
  budget: NonNullable<PathGraph['stop']>['budget'],
  at: string,
  detail: string,
): void {
  if (graph.stop !== null) return;
  graph.stop = { budget, detail };
  graph.unknown.push({ code: 'budget-exhausted', budget, at, detail });
}

/** Between host reads: has the wall clock run out? */
function pathBudgetOk(graph: PathGraph, at: string): boolean {
  if (graph.stop !== null) return false;
  const elapsed = Date.now() - graph.startedAt;
  if (elapsed > PATH_TIME_BUDGET_MS) {
    pathStop(
      graph,
      'time',
      at,
      `${elapsed} ms elapsed exceeds the ${PATH_TIME_BUDGET_MS} ms budget checked between host reads`,
    );
    return false;
  }
  return true;
}

/** Add one vertex, refusing to exceed the vertex budget silently. */
function pathAddNode(
  graph: PathGraph,
  entry: { ref: PathRef; net: string; layer: string | number | null; expandable: boolean },
): { node: PathGraphNode | null; added: boolean } {
  const key = pathKeyOf(entry.ref);
  const existing = graph.nodes.get(key);
  if (existing) return { node: existing, added: false };
  if (graph.nodes.size >= PATH_VERTEX_CAP) {
    graph.nodesTruncated = true;
    pathStop(
      graph,
      'vertices',
      key,
      `${graph.nodes.size} vertices is the cap; ${entry.ref.type} ${entry.ref.primitiveId} was not added`,
    );
    return { node: null, added: false };
  }
  const node: PathGraphNode = {
    ...pathRefOf(entry.ref),
    net: entry.net,
    layer: entry.layer,
    expandable: entry.expandable,
    seed: false,
    expanded: false,
    attempted: false,
  };
  graph.nodes.set(key, node);
  if (entry.layer === null) graph.layerUnreadable += 1;
  return { node, added: true };
}

/** Add one edge, refusing to exceed the edge budget silently. */
function pathAddEdge(
  graph: PathGraph,
  from: PathRef,
  to: PathRef,
  method: PathEdge['method'],
  kind: PathEdge['kind'],
  callIndex: number,
  hostOrder: number,
): void {
  if (graph.edges.length >= PATH_EDGE_CAP) {
    graph.edgesTruncated = true;
    pathStop(
      graph,
      'edges',
      pathKeyOf(from),
      `${PATH_EDGE_CAP} candidate edges is the cap; ${from.type} ${from.primitiveId} → `
        + `${to.type} ${to.primitiveId} was not recorded`,
    );
    return;
  }
  graph.edges.push({ from: pathRefOf(from), to: pathRefOf(to), method, kind, callIndex, hostOrder });
}

/**
 * Read one candidate's identity: id, type, net and layer, all as the host
 * spells them. A value that will not read is `unknown` — the caller never
 * guesses the type from the id, and never expands a candidate whose net is
 * missing (562 §4.2).
 */
async function pathReadPrimitive(entry: unknown): Promise<PathReading> {
  const failed = (code: string, detail: string, extra: Partial<PathReading> = {}): PathReading => ({
    ok: false,
    ref: null,
    net: null,
    layer: null,
    primitiveId: null,
    type: null,
    code,
    detail,
    ...extra,
  });
  if (!entry || (typeof entry !== 'object' && typeof entry !== 'function')) {
    return failed(
      'entry-not-an-instance',
      `a candidate is ${probeValueShape(entry)}, not a primitive instance — its id and type cannot be read`,
    );
  }
  const idRead = await getState(entry, 'PrimitiveId');
  const typeRead = await getState(entry, 'PrimitiveType');
  const primitiveId = typeof idRead === 'string' && idRead ? idRead : null;
  const type = typeof typeRead === 'string' && CONNECTION_PRIMITIVE_TYPES.has(typeRead) ? typeRead : null;
  if (primitiveId === null) {
    return failed(
      'primitive-id-unreadable',
      `PrimitiveId read ${probeValueShape(idRead)} — the candidate cannot be named in the evidence`,
      { type },
    );
  }
  if (type === null) {
    return failed(
      'primitive-type-unknown',
      `PrimitiveType read ${probeValueShape(typeRead)} — an id without a type is not a vertex`,
      { primitiveId },
    );
  }
  const netRead = await getState(entry, 'Net');
  const net = typeof netRead === 'string' && netRead ? netRead : null;
  const layerRead = await getState(entry, 'Layer');
  const layer = typeof layerRead === 'string' || typeof layerRead === 'number' ? layerRead : null;
  return { ok: true, ref: { primitiveId, type }, net, layer, primitiveId, type };
}

/**
 * Read one answer's candidates in host order, never past the per-call cap.
 *
 * Reading and classifying are separate passes so the candidates can be
 * **processed** in `(type, primitiveId)` order (562 §4.6) while `hostOrder`
 * still remembers where the host put each one.
 */
async function pathReadAnswer(
  graph: PathGraph,
  answer: unknown[],
  sourceRef: PathRef | null,
  method: PathEdge['method'],
  callIndex: number,
  at: string,
): Promise<Array<{ hostOrder: number; reading: PathReading }>> {
  const reported = answer.length;
  if (reported > PATH_PER_CALL_CAP) {
    graph.perCallTruncated += 1;
    graph.unknown.push({
      code: 'per-call-truncated',
      from: sourceRef === null ? null : pathRefOf(sourceRef),
      method,
      callIndex,
      reported,
      kept: PATH_PER_CALL_CAP,
      detail: `${method} answered ${reported} candidates; only the first ${PATH_PER_CALL_CAP} are evidence`,
    });
  }
  const readings: Array<{ hostOrder: number; reading: PathReading }> = [];
  const keep = Math.min(reported, PATH_PER_CALL_CAP);
  for (let hostOrder = 0; hostOrder < keep; hostOrder += 1) {
    if (!pathBudgetOk(graph, at)) break;
    readings.push({ hostOrder, reading: await pathReadPrimitive(answer[hostOrder]) });
  }
  return readings;
}

/**
 * Classify one answer's candidates and record the vertices and edges they
 * justify. `sourceNode` is null when the source end itself is not a vertex
 * (missing net / unreadable type): then only the read failures are disclosed,
 * and the raw items stay visible in the end's `direct` readout rather than being
 * turned into edges a caller could mistake for a graph.
 */
async function pathClassifyAnswer(
  graph: PathGraph,
  sourceNode: PathGraphNode | null,
  sourceRef: PathRef | null,
  readings: Array<{ hostOrder: number; reading: PathReading }>,
  method: PathEdge['method'],
  callIndex: number,
  endpoints: Map<string, PathRef>,
): Promise<void> {
  const from = sourceNode === null ? (sourceRef === null ? null : pathRefOf(sourceRef)) : pathRefOf(sourceNode);

  for (const item of readings) {
    if (item.reading.ok) continue;
    graph.unknown.push({
      code: item.reading.code ?? 'unreadable-candidate',
      from,
      method,
      callIndex,
      hostOrder: item.hostOrder,
      primitiveId: item.reading.primitiveId,
      type: item.reading.type,
      detail: item.reading.detail ?? null,
    });
  }
  if (sourceNode === null) return;

  const resolved = readings
    .filter((item) => item.reading.ok && item.reading.ref !== null)
    .sort((a, b) => pathCompare(a.reading.ref as PathRef, b.reading.ref as PathRef));
  const seen = new Set<string>();
  for (const item of resolved) {
    if (graph.stop !== null) return;
    const ref = item.reading.ref as PathRef;
    const reading = item.reading;
    const key = pathKeyOf(ref);
    const at = { from, to: pathRefOf(ref), method, callIndex, hostOrder: item.hostOrder };

    if (seen.has(key)) {
      graph.ignored.push({ code: 'duplicate-primitive', ...at });
      continue;
    }
    seen.add(key);

    if (reading.net === null) {
      // 562 §4.2: a candidate without a net is not a vertex and is not expanded.
      graph.unknown.push({ code: 'net-missing', ...at, detail: 'Net read as a non-string; the candidate is not expanded' });
      continue;
    }
    if (reading.net !== sourceNode.net) {
      graph.ignored.push({ code: 'other-net', ...at, net: reading.net });
      continue;
    }
    if (PATH_POUR_TYPES.has(ref.type)) {
      graph.ignored.push({ code: 'pour-excluded', ...at });
      continue;
    }
    if (ref.type === 'Arc') {
      // 562 §4.8: no real-board sample has pinned "adjacent call ↔ exported
      // identity" for an arc, so it can be neither proof nor a followed vertex.
      graph.unknown.push({ code: 'arc-unverified', ...at });
      continue;
    }
    if (ref.type === 'Via' && !PATH_EXPANDABLE_TYPES.has(sourceNode.type)) {
      // 562 §4.7: pad↔via contact is not a claim this batch may make, and the
      // via is not a seed either — it can only be reached through adjacency.
      graph.unknown.push({ code: 'pad-via-contact', ...at, to: pathRefOf(ref) });
      continue;
    }
    if (PATH_EXPANDABLE_TYPES.has(ref.type)) {
      const added = pathAddNode(graph, { ref, net: reading.net, layer: reading.layer, expandable: true });
      if (method === 'getConnectedPrimitives' && added.added) added.node!.seed = true;
      pathAddEdge(
        graph,
        sourceNode,
        ref,
        method,
        method === 'getConnectedPrimitives' ? 'pad-direct' : 'adjacent',
        callIndex,
        item.hostOrder,
      );
      continue;
    }
    if (CONNECTION_PAD_TYPES.has(ref.type)) {
      const endpoint = endpoints.get(ref.primitiveId);
      if (endpoint === undefined) {
        // 562 §4.4: an intermediate pad is not expanded in the first batch.
        graph.unknown.push({ code: 'intermediate-pad-unsupported', ...at });
        continue;
      }
      if (endpoint.type !== ref.type) {
        graph.unknown.push({
          code: 'instance-mismatch',
          ...at,
          detail: `the endpoint pad ${ref.primitiveId} resolved as ${endpoint.type} but this answer `
            + `reports ${ref.type}`,
        });
        continue;
      }
      if (key === pathKeyOf(sourceNode)) {
        graph.ignored.push({ code: 'self-reference', ...at });
        continue;
      }
      pathAddEdge(
        graph,
        sourceNode,
        ref,
        method,
        method === 'getConnectedPrimitives' ? 'pad-direct-other-pad' : 'adjacent-to-endpoint-pad',
        callIndex,
        item.hostOrder,
      );
      continue;
    }
    // 562 §4.6: anything else that could bridge (Polyline, Region, an unknown
    // declared type) is unknown — never `ignored`, which would hide a gap.
    graph.unknown.push({ code: 'unsupported-adjacent-type', ...at });
  }
}

/**
 * Expand one `Line`/`Via` through its manager, re-reading the identity first.
 *
 * The manager `get(id)` is not trusted on its own: 562 §4.1 requires the
 * instance to answer the same id, type and net before a single neighbour is
 * read, so a manager that hands back a different primitive cannot smuggle an
 * edge into the graph.
 */
async function pathExpand(
  graph: PathGraph,
  node: PathGraphNode,
  eda: Eda,
  endpoints: Map<string, PathRef>,
): Promise<void> {
  if (graph.stop !== null || node.expanded || node.attempted) return;
  node.attempted = true;
  const at = `${node.type} ${node.primitiveId}`;
  const disclose = (code: string, detail: string) => {
    graph.unknown.push({ code, node: pathRefOf(node), detail });
  };
  if (!pathBudgetOk(graph, at)) return;
  if (graph.adjacentCalls >= PATH_ADJACENT_CAP) {
    pathStop(graph, 'adjacent-calls', at, `${PATH_ADJACENT_CAP} getAdjacentPrimitives() calls is the cap`);
    return;
  }

  const manager = PATH_MANAGER_BY_TYPE[node.type];
  const nsRead = readMember(eda, manager);
  if (nsRead.error !== undefined) {
    const message = `read ${manager}: ${nsRead.error}`;
    graph.errors.push(`${at}: ${message}`);
    disclose('manager-unreadable', message);
    return;
  }
  const ns = nsRead.value;
  if (!ns || (typeof ns !== 'object' && typeof ns !== 'function')) {
    const message = `${manager} is not available in this editor version (typeof ${typeof ns})`;
    graph.errors.push(`${at}: ${message}`);
    disclose('manager-unavailable', message);
    return;
  }
  const getter = readMember(ns, 'get');
  if (getter.error !== undefined) {
    const message = `read ${manager}.get: ${getter.error}`;
    graph.errors.push(`${at}: ${message}`);
    disclose('manager-unreadable', message);
    return;
  }
  if (typeof getter.value !== 'function') {
    const message = `${manager}.get is not a function on this build (typeof ${typeof getter.value})`;
    graph.errors.push(`${at}: ${message}`);
    disclose('manager-get-missing', message);
    return;
  }
  let instance: unknown;
  try {
    instance = await settle(getter.value.call(ns, node.primitiveId));
  } catch (error) {
    const message = `${manager}.get(${JSON.stringify(node.primitiveId)}) threw ${probeErrorText(error)}`;
    graph.errors.push(`${at}: ${message}`);
    disclose('manager-get-failed', message);
    return;
  }
  if (!instance || (typeof instance !== 'object' && typeof instance !== 'function')) {
    const message = `${manager}.get(${JSON.stringify(node.primitiveId)}) answered ${probeValueShape(instance)}`;
    graph.errors.push(`${at}: ${message}`);
    disclose('instance-absent', message);
    return;
  }

  if (!pathBudgetOk(graph, at)) return;
  const idRead = await getState(instance, 'PrimitiveId');
  const typeRead = await getState(instance, 'PrimitiveType');
  const netRead = await getState(instance, 'Net');
  if (idRead !== node.primitiveId || typeRead !== node.type || netRead !== node.net) {
    disclose(
      'instance-mismatch',
      `${manager}.get(${JSON.stringify(node.primitiveId)}) answered PrimitiveId `
        + `${JSON.stringify(idRead)}, PrimitiveType ${JSON.stringify(typeRead)}, Net `
        + `${JSON.stringify(netRead)} — expected ${JSON.stringify(node.primitiveId)}, `
        + `${JSON.stringify(node.type)}, ${JSON.stringify(node.net)}; the instance is not expanded`,
    );
    return;
  }

  const adjacent = readMember(instance, 'getAdjacentPrimitives');
  if (adjacent.error !== undefined) {
    const message = `read getAdjacentPrimitives on ${at}: ${adjacent.error}`;
    graph.errors.push(`${message}`);
    disclose('adjacent-unreadable', message);
    return;
  }
  if (typeof adjacent.value !== 'function') {
    const message = `getAdjacentPrimitives is not a function on ${at} (typeof ${typeof adjacent.value})`;
    graph.errors.push(message);
    disclose('adjacent-missing', message);
    return;
  }

  const callIndex = graph.nextCall;
  graph.nextCall += 1;
  graph.adjacentCalls += 1;
  let answer: unknown;
  try {
    answer = await settle(adjacent.value.call(instance));
  } catch (error) {
    const message = `getAdjacentPrimitives() on ${at} threw ${probeErrorText(error)}`;
    graph.errors.push(message);
    disclose('adjacent-error', message);
    return;
  }
  if (!Array.isArray(answer)) {
    const message = `getAdjacentPrimitives() on ${at} answered ${probeValueShape(answer)}, not an array — `
      + 'an isolated primitive is [] and this is not that';
    graph.errors.push(message);
    disclose('adjacent-not-array', message);
    return;
  }

  const readings = await pathReadAnswer(graph, answer, pathRefOf(node), 'getAdjacentPrimitives', callIndex, at);
  await pathClassifyAnswer(graph, node, pathRefOf(node), readings, 'getAdjacentPrimitives', callIndex, endpoints);
  node.expanded = true;
}

/** Walk every discovered expandable vertex in `(type, primitiveId)` order. */
async function pathTraverse(graph: PathGraph, eda: Eda, endpoints: Map<string, PathRef>): Promise<void> {
  for (;;) {
    if (graph.stop !== null) return;
    const next = [...graph.nodes.values()]
      .filter((node) => node.expandable && !node.expanded && !node.attempted)
      .sort((a, b) => pathCompare(a, b))[0];
    if (next === undefined) return;
    await pathExpand(graph, next, eda, endpoints);
  }
}

/**
 * One end's `getConnectedPrimitives(false)` answer: the 559 readout (ids, typed
 * items, count, truncation, `unreadable`) plus the graph classification of the
 * same single call — one host call per end, never two.
 */
async function pathDirectAnswer(
  graph: PathGraph,
  row: ConnectionPadRow,
  sourceNode: PathGraphNode | null,
  endpoints: Map<string, PathRef>,
): Promise<{ readout: Record<string, unknown> | null; truncated: boolean; reported: number }> {
  if (row.pad === null) return { readout: null, truncated: false, reported: 0 };
  const end = row.end;
  const fail = (message: string) => {
    graph.errors.push(`${end.key}: ${message}`);
    return { readout: { ok: false, error: message } as Record<string, unknown>, truncated: false, reported: 0 };
  };
  const member = readMember(row.pad, 'getConnectedPrimitives');
  if (member.error !== undefined) {
    return fail(`read getConnectedPrimitives on the ComponentPad for ${end.text}: ${member.error}`);
  }
  if (typeof member.value !== 'function') {
    return fail(
      `getConnectedPrimitives is not a function on the ComponentPad resolved for ${end.text} `
        + `(typeof ${typeof member.value})`,
    );
  }
  const callIndex = graph.nextCall;
  graph.nextCall += 1;
  graph.directCalls += 1;
  let answer: unknown;
  try {
    answer = await settle(member.value.call(row.pad, false));
  } catch (error) {
    return fail(`getConnectedPrimitives(false) threw ${probeErrorText(error)}`);
  }
  if (!Array.isArray(answer)) {
    return fail(
      `getConnectedPrimitives(false) answered ${probeValueShape(answer)}, not an array — an empty `
        + 'connection list is [] and this is not that',
    );
  }

  const sourceRef: PathRef | null = row.primitiveId === null
    ? null
    : { primitiveId: row.primitiveId, type: row.type ?? '' };
  const readings = await pathReadAnswer(
    graph,
    answer,
    sourceRef === null || sourceRef.type === '' ? null : sourceRef,
    'getConnectedPrimitives',
    callIndex,
    `from pad ${end.text}`,
  );

  const items: Array<{ primitiveId: string; type: string }> = [];
  const seen = new Set<string>();
  let unreadable = 0;
  for (const item of readings) {
    const reading = item.reading;
    if (!reading.ok || reading.ref === null) {
      unreadable += 1;
      continue;
    }
    if (seen.has(reading.ref.primitiveId)) continue;
    seen.add(reading.ref.primitiveId);
    items.push({ primitiveId: reading.ref.primitiveId, type: reading.ref.type });
  }
  const readout: Record<string, unknown> = {
    ok: true,
    count: answer.length,
    ids: [...new Set(items.map((item) => item.primitiveId))].sort(),
    truncated: answer.length > PATH_PER_CALL_CAP,
    items,
    ...(unreadable ? { unreadable } : {}),
  };
  await pathClassifyAnswer(
    graph,
    sourceNode,
    sourceRef,
    readings,
    'getConnectedPrimitives',
    callIndex,
    endpoints,
  );
  return { readout, truncated: answer.length > PATH_PER_CALL_CAP, reported: items.length };
}

/**
 * `pcb.path_probe` — the host half of the 562 live path: adjacency evidence for
 * a multi-hop copper walk between two `REF.PAD` ends, and nothing else.
 *
 * Same request shape, same page guard and the same single component scan as 559
 * (`connectionParams` + `requirePcbFocus` + one `scanConnectionPads`), so an end
 * is resolved by designator **and** pad number and a truncated or partly
 * unreadable walk can never be reported as "not present". The answer adds
 * `nodes` / `edges` / `seeds` / `frontier` / `coverage` and still carries no
 * verdict: the Finder is Python's, and a one-way adjacency stays one-way here.
 */
export const pcbPathProbe: ActionHandler = async (params, eda) => {
  const { from, to } = connectionParams(params);
  const page = await requirePcbFocus(eda);
  const scan = await scanConnectionPads(eda, [from, to]);
  const graph: PathGraph = {
    nodes: new Map(),
    edges: [],
    unknown: [],
    ignored: [...scan.ignored],
    errors: [...scan.readErrors.map((line) => `scan: ${line}`)],
    directCalls: 0,
    adjacentCalls: 0,
    nextCall: 0,
    perCallTruncated: 0,
    layerUnreadable: 0,
    nodesTruncated: false,
    edgesTruncated: false,
    stop: null,
    startedAt: Date.now(),
  };

  // The endpoints are vertices of the walk, so a candidate naming one of them is
  // an edge endpoint rather than an unsupported intermediate pad.
  const endpoints = new Map<string, PathRef>();
  const sourceByEnd = new Map<string, PathGraphNode>();
  const endNets: Record<string, string | null> = {};
  for (const row of scan.rows) {
    endNets[row.end.key] = row.net;
    if (row.status === 'resolved' && row.pad !== null) {
      if (row.net === null) {
        graph.unknown.push({
          code: 'net-missing',
          end: row.end.key,
          primitiveId: row.primitiveId,
          type: row.type,
          detail: 'the resolved pad read no net, so it cannot anchor a walk (§4: every vertex carries the net)',
        });
        continue;
      }
      if (row.primitiveId === null || row.type === null || !CONNECTION_PAD_TYPES.has(row.type)) {
        graph.unknown.push({
          code: 'endpoint-type-unknown',
          end: row.end.key,
          primitiveId: row.primitiveId,
          type: row.type,
          detail: 'the resolved pad read no usable PrimitiveType, so its vertex identity is incomplete',
        });
        continue;
      }
      const ref: PathRef = { primitiveId: row.primitiveId, type: row.type };
      const layerRead = await getState(row.pad, 'Layer');
      const layer = typeof layerRead === 'string' || typeof layerRead === 'number' ? layerRead : null;
      const added = pathAddNode(graph, { ref, net: row.net, layer, expandable: false });
      endpoints.set(ref.primitiveId, ref);
      if (added.node !== null) sourceByEnd.set(row.end.key, added.node);
    } else if (row.status === 'unavailable' || row.status === 'error') {
      if (row.error) graph.errors.push(`${row.end.key}: ${row.error}`);
    }
  }

  const ends: Array<Record<string, unknown>> = [];
  const directTruncated: Record<string, boolean> = { from: false, to: false };
  const directReported: Record<string, number> = { from: 0, to: 0 };
  for (const row of scan.rows) {
    const direct = await pathDirectAnswer(graph, row, sourceByEnd.get(row.end.key) ?? null, endpoints);
    directTruncated[row.end.key] = direct.truncated;
    directReported[row.end.key] = direct.reported;
    ends.push({
      ref: { designator: row.end.designator, pad: row.end.pad },
      status: row.status,
      ...(row.error === undefined ? {} : { error: row.error }),
      resolution: row.resolution,
      pad: row.pad === null
        ? null
        : {
          primitiveId: row.primitiveId,
          padNumber: row.padNumber,
          net: row.net,
          type: row.type,
        },
      direct: direct.readout,
    });
  }

  await pathTraverse(graph, eda, endpoints);

  const byOrder = (a: PathGraphNode, b: PathGraphNode) => pathCompare(a, b);
  const nodes = [...graph.nodes.values()].sort(byOrder).map((node) => ({
    primitiveId: node.primitiveId,
    type: node.type,
    net: node.net,
    layer: node.layer,
  }));
  const seeds = [...graph.nodes.values()]
    .filter((node) => node.seed)
    .sort(byOrder)
    .map((node) => pathRefOf(node));
  const frontier = [...graph.nodes.values()]
    .filter((node) => node.expandable && !node.expanded)
    .sort(byOrder)
    .map((node) => pathRefOf(node));

  const scanComplete = !scan.truncated && scan.readErrors.length === 0;
  const resolvedEnds = scan.rows.every((row) => row.status === 'resolved');
  const directOk = ends.every((end) => {
    const direct = end.direct as Record<string, unknown> | null;
    return direct !== null && direct.ok === true;
  });
  const fromNet = endNets.from ?? null;
  const toNet = endNets.to ?? null;
  const coverage = {
    scan: {
      manager: 'pcb_PrimitiveComponent',
      cap: PROBE_COMPONENT_CAP,
      components: scan.components,
      truncated: scan.truncated,
      readErrors: scan.readErrors.length,
      complete: scanComplete,
    },
    direct: {
      perCall: PATH_PER_CALL_CAP,
      calls: graph.directCalls,
      reported: { from: directReported.from, to: directReported.to },
      truncated: { from: directTruncated.from, to: directTruncated.to },
    },
    adjacent: {
      perCall: PATH_PER_CALL_CAP,
      calls: graph.adjacentCalls,
      cap: PATH_ADJACENT_CAP,
    },
    nodes: { count: graph.nodes.size, cap: PATH_VERTEX_CAP, truncated: graph.nodesTruncated },
    edges: { count: graph.edges.length, cap: PATH_EDGE_CAP, truncated: graph.edgesTruncated },
    perCallTruncated: graph.perCallTruncated,
    budget: {
      capMs: PATH_TIME_BUDGET_MS,
      elapsedMs: Date.now() - graph.startedAt,
      exhausted: graph.stop === null ? null : graph.stop.budget,
    },
    nets: { from: fromNet, to: toNet, same: fromNet !== null && fromNet === toNet },
    layerUnreadable: graph.layerUnreadable,
    seeds: seeds.length,
    frontier: frontier.length,
    unknown: graph.unknown.length,
    ignored: graph.ignored.length,
    errors: graph.errors.length,
    // The one summary a caller may read as "nothing was withheld": a complete
    // scan, both ends resolved and readable, every candidate classified without
    // an unknown, no cap hit, no budget exhaustion and nothing left unexpanded.
    complete: scanComplete && resolvedEnds && directOk
      && graph.unknown.length === 0 && graph.errors.length === 0
      && graph.perCallTruncated === 0 && !graph.nodesTruncated && !graph.edgesTruncated
      && graph.stop === null && frontier.length === 0,
  };

  return {
    page,
    readOnly: true,
    from: ends[0],
    to: ends[1],
    nodes,
    edges: graph.edges,
    seeds,
    frontier,
    coverage,
    unknown: graph.unknown,
    ignored: graph.ignored,
    errors: graph.errors,
  };
};

// --------------------------------------------------------------------------
// 006: schematic candidate-model reads
// --------------------------------------------------------------------------

/** Valid values of `ESYS_NetlistType`, from `@jlceda/pro-api-types`. */
const NETLIST_TYPES = new Set([
  'Allegro',
  'PADS',
  'Protel2',
  'JLCEDA',
  'EasyEDA',
  'DISA',
  'DSNET',
]);

/**
 * `sch.netlist` — the editor's own netlist export.
 *
 * Primary source is `sch_ManufactureData.getNetlistFile(fileName, type)`,
 * which returns a `File` whose `.text()` is the netlist. The deprecated
 * `sch_Netlist.getNetlist(type)` — which returns the string directly — is the
 * fallback, because `@deprecated` in this API has so far meant "older", not
 * "removed", and the file variant has been seen to resolve `undefined` on
 * pages with nothing placed. Whichever path answers is named in `source` so
 * the daemon-side report can say where its ground truth came from.
 */
export const schNetlist: ActionHandler = async (params, eda) => {
  const type = typeof params.type === 'string' && NETLIST_TYPES.has(params.type)
    ? params.type
    : 'EasyEDA';

  let source = 'getNetlistFile';
  let text: string | undefined;
  try {
    const file: any = await settle(
      requireFn(eda, 'sch_ManufactureData.getNetlistFile')(`boardwise-netlist-${type}`, type),
    );
    if (file && typeof file.text === 'function') {
      text = await settle(file.text());
    }
  } catch (error) {
    // Remember why the primary path failed; the fallback below may still work
    // and the report wants both facts.
    source = `getNetlistFile threw: ${error instanceof Error ? error.message : String(error)}`;
  }

  if (typeof text !== 'string') {
    try {
      text = await settle(requireFn(eda, 'sch_Netlist.getNetlist')(type));
      source = 'getNetlist (fallback)';
    } catch (error) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `both netlist exports failed; primary: ${source}; fallback: ${
          error instanceof Error ? error.message : String(error)
        }`,
        { type },
      );
    }
    if (typeof text !== 'string') {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `both netlist exports returned nothing (primary: ${source})`,
        { type },
      );
    }
  }

  return {
    type,
    source,
    size: text.length,
    text,
  };
};

/**
 * Deep, JSON-safe dump of an editor object's `getState_*` getters.
 *
 * Unlike `snapshot` above — which deliberately truncates arrays to counts for
 * the review readback — geometry *is* the payload here: a wire's polyline is
 * an array and the readback fallback cannot derive connectivity without it.
 * Depth and element limits keep a pathological primitive from flooding the
 * socket, but a real wire (≤ a few hundred numbers) passes whole.
 */
async function deepDump(
  obj: any, depth = 0, maxDepth = 4, maxArray = 512, errors?: string[],
): Promise<unknown> {
  if (obj === null || obj === undefined) return null;
  const t = typeof obj;
  if (t === 'string' || t === 'number' || t === 'boolean') return obj;
  if (t !== 'object' && t !== 'function') return null;
  if (depth >= maxDepth) return { __truncated: true };
  if (Array.isArray(obj)) {
    if (obj.length > maxArray) return { __truncated: true, length: obj.length };
    const out: unknown[] = [];
    for (const item of obj) out.push(await deepDump(item, depth + 1, maxDepth, maxArray, errors));
    return out;
  }
  // `instanceof` invokes `Get(C, "prototype")` and a `[[GetPrototypeOf]]` walk,
  // so on a host where `Blob`/`File` are not bound (or the value is exotic) it
  // throws `…(reading 'prototype')` — the same sentence as the walk bug, from
  // a different place. Guarded, because a blob check must never cost the dump.
  if (blobLike(obj)) return { __blob: (obj as Blob).size ?? null };
  const out: Record<string, unknown> = {};
  const names = new Set<string>();
  for (const name of walkPrototypeNames(obj, (n) => n.startsWith('getState_'), errors)) {
    names.add(name.slice('getState_'.length));
  }
  for (const name of names) {
    const value = await getState(obj, name, errors);
    if (value === undefined) continue;
    out[name] = await deepDump(value, depth + 1, maxDepth, maxArray, errors);
  }
  // The library item objects (`ILIB_DeviceItem`, `ILIB_SymbolItem`) carry
  // their data as **plain properties**, not `getState_*()` accessors — so the
  // walk above finds nothing and the dump reads as `{}` on an object that is
  // full. Measured 2026-09-15: `lib_Device.get` answered `found: true,
  // item: {}` for a device the editor had just placed, which read as "the
  // library path has nothing" when the truth was "our dump cannot see it".
  // Fall back to the object's own keys, every read guarded — same rule as
  // `getState`.
  if (Object.keys(out).length === 0) {
    const own = walkPrototypeNames(obj, (key) => key !== 'constructor', errors)
      .slice(0, 64);
    for (const key of own) {
      const read = readMember(obj, key);
      if (read.error !== undefined) {
        errors?.push(`read ${key}: ${read.error}`);
        continue;
      }
      if (typeof read.value === 'function') {
        // On this host the library/primitive objects keep their data behind
        // `getState_*()` accessors, and when the walk *does* surface them the
        // fallback used to skip them as "just functions" — which is how a pin
        // object full of geometry still read as `{}`. Only `getState_`-named
        // members are invoked: they are pure getters, unlike `create`/`modify`
        // on the same classes, and the fallback only runs while the dump is
        // still empty.
        if (!/^getState_/.test(key)) continue;
        let called: any;
        try {
          called = await settle(read.value.call(obj));
        } catch (error) {
          errors?.push(`call ${key}: ${String((error as Error)?.message ?? error)}`);
          continue;
        }
        if (called === undefined) continue;
        out[key] = await deepDump(called, depth + 1, maxDepth, maxArray, errors);
        continue;
      }
      out[key] = await deepDump(read.value, depth + 1, maxDepth, maxArray, errors);
    }
  }
  return out;
}

/** Is this a Blob/File, without letting a missing global or an exotic `instanceof` throw. */
function blobLike(value: any): boolean {
  try {
    if (typeof Blob !== 'undefined' && value instanceof Blob) return true;
    if (typeof File !== 'undefined' && value instanceof File) return true;
    return false;
  } catch {
    return false;
  }
}

/**
 * One geometry namespace, from a namespace already read off the host.
 *
 * Split out of :func:`geometryOf` so `netlabels` can decide *before* reading
 * whether the host has the native namespace at all (V4 answers with `Key=='NET'`
 * attributes instead — see :func:`netlabelsOf`) without reading it twice, and
 * without a second copy of this dumping loop.
 */
async function geometryFromNamespace(
  namespace: string,
  nsRead: { value?: any; error?: string },
) {
  // Every step here can fail on an exotic host object, and each failure must
  // be *named* — a silent `{available:false}` is what made this look like
  // "the page is empty" instead of "the read broke".
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    return { available: false as const, items: [], reason: `read ${namespace}: ${nsRead.error ?? 'absent'}` };
  }
  const getAllRead = readMember(ns, 'getAll');
  const getAll = getAllRead.value;
  if (typeof getAll !== 'function') {
    return { available: false as const, items: [], reason: `read ${namespace}.getAll: ${getAllRead.error ?? 'not a function'}` };
  }
  let items: any[] = [];
  try {
    items = (await settle(getAll.call(ns))) ?? [];
  } catch (error) {
    return { available: false as const, items: [], reason: `call ${namespace}.getAll(): ${String((error as Error)?.message ?? error)}` };
  }
  const out: unknown[] = [];
  const failures: string[] = [];
  const readErrors: string[] = [];
  for (const item of items) {
    try {
      const uuid = await getState(item, 'PrimitiveId', readErrors);
      out.push({
        primitiveId: uuid == null ? null : String(uuid),
        state: await deepDump(item, 0, 4, 512, readErrors),
      });
    } catch (error) {
      // one unreadable primitive must not cost the whole dump
      failures.push(String((error as Error)?.message ?? error));
    }
  }
  const problems = [
    ...failures.map((f) => `primitive skipped: ${f}`),
    ...readErrors,
  ];
  return {
    available: true as const,
    items: out,
    ...(problems.length
      ? { reason: `${problems.length} read(s) failed; first: ${problems[0]}` }
      : {}),
  };
}

/** One geometry namespace: every primitive, deep-dumped, with its uuid. */
async function geometryOf(eda: Eda, namespace: string) {
  return geometryFromNamespace(namespace, readMember(eda, namespace));
}

/**
 * A wire's own net, by primitive id, from a geometry dump the caller already has.
 *
 * 696B3 needs it because V4 records a net label as a `Name` attribute **under
 * the wire**, so "is this `Name` a net label" is answered only by the wire it
 * hangs on. The dump is not re-read here: each caller passes the `wires`
 * section it already holds (`schGeometry` its own read, `sch.place_netlabel`
 * the one `geometryOf` takes for it), so there is exactly one wire reading in
 * the connector and no second interpretation of the host's wire shape.
 */
type WireNetsRead = {
  available: boolean;
  nets: Map<string, string>;
  reason?: string;
};

function wireNetsFrom(wires: {
  available: boolean; items: unknown[]; reason?: string;
}): WireNetsRead {
  const nets = new Map<string, string>();
  for (const raw of wires.items) {
    const item = raw as { primitiveId?: unknown; state?: Record<string, unknown> };
    const id = item?.primitiveId == null ? '' : String(item.primitiveId);
    if (!id) continue;
    const net = (item?.state ?? {}).Net;
    nets.set(id, net == null ? '' : String(net));
  }
  // A `reason` means `geometryFromNamespace` already disclosed that some wire
  // primitive (or one of its fields) could not be read. The map above is then a
  // **partial** wire list, so the fact a `Name` classification needs — "the
  // parent is a wire and its net is X" — is not established: the missing wire
  // could be exactly that parent. Answering from the surviving rows would be
  // "we could not read it" wearing the costume of "it is not a wire". The
  // NET-only derivation never consults this, so it is unaffected.
  const available = wires.available && !wires.reason;
  return {
    available,
    nets,
    ...(wires.reason ? { reason: wires.reason } : {}),
  };
}

async function wireNetsOf(eda: Eda): Promise<WireNetsRead> {
  return wireNetsFrom(await geometryOf(eda, 'sch_PrimitiveWire'));
}

/**
 * `netlabels` for an editor whose host has **no** `sch_PrimitiveNetLabel`.
 *
 * Measured on EDA Pro 4.1.100 (`test V4`, U-14, `evidence/u14/REPORT.md` §6.4):
 * that host has no net-label namespace at all — a net label is an
 * `ISCH_PrimitiveAttribute` whose `Key` is `'NET'`. Reading only the native
 * namespace therefore answered "absent" on every page, `meta.available.netlabels`
 * stayed `false` forever, and the Python empty-page proof
 * (`_draw_geometry_readable`) — correctly — never admitted a page for reuse.
 *
 * The derivation is deliberately narrow:
 *
 * - It is taken **only** when the native namespace is genuinely absent (no read
 *   error *and* no object). A namespace that exists but whose `getAll` is missing
 *   or throws keeps its own named failure: answering a second, different reading
 *   there would paper over a real read error instead of reporting it.
 * - It invents nothing: `primitiveId` and `state` are the host's own
 *   `getState_*` facts, in exactly the shape the native path reports
 *   (`PrimitiveId` + a deep dump), so a downstream consumer cannot tell the two
 *   apart by shape. Attributes that are not a net label in either shape — a
 *   `Key` that is neither `NET` nor `Name`, a `Name` off a wire or disagreeing
 *   with its wire's `Net`, an empty `Name` — are excluded, not rewritten.
 * The second candidate shape is 696B3's: measured on `test V4` (696B2,
 * `evidence/696b2/09-after-netlabel-attributes.json`), `createNetLabel` adds a
 * **`Key=='Name'`** attribute under the parent wire — there is no `Key=='NET'`
 * row at all — so a NET-only derivation reported a page full of net labels as
 * empty. A `Name` is admitted only when its parent is an actual wire **and**
 * its value equals that wire's own `Net`; every part carries a `Name`
 * attribute of its own, so anything looser would report parts as net labels.
 * Both `Name` rows of one wire are kept (the automatic name and the one the
 * call added are different primitives with their own coordinates).
 *
 * - `[]` with `available: true` is answered **only** when the attribute table was
 *   read whole and every item's `Key` could be judged. An absent/throwing
 *   attribute namespace, a `getAll` that answers a non-array, an unreadable
 *   `Key` (or, for a `Name`, an unreadable `Value`/`ParentPrimitiveId`, or a
 *   wire dump that could not be read), or a dump that disclosed a read error
 *   answers `available: false` with the reason. "We could not read it" must
 *   never look like "there is nothing": the empty-page proof fails closed on
 *   exactly that difference (566-A-1/2).
 */
async function netlabelsFromAttributes(
  eda: Eda,
  wires: { available: boolean; items: unknown[]; reason?: string },
) {
  const nsRead = readMember(eda, 'sch_PrimitiveAttribute');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    return {
      available: false as const,
      items: [],
      reason: 'read sch_PrimitiveAttribute (no sch_PrimitiveNetLabel on this host): '
        + `${nsRead.error ?? 'absent'}`,
    };
  }
  const getAllRead = readMember(ns, 'getAll');
  const getAll = getAllRead.value;
  if (typeof getAll !== 'function') {
    return {
      available: false as const,
      items: [],
      reason: 'read sch_PrimitiveAttribute.getAll (no sch_PrimitiveNetLabel on this host): '
        + `${getAllRead.error ?? 'not a function'}`,
    };
  }
  let raw: unknown;
  try {
    raw = await settle(getAll.call(ns));
  } catch (error) {
    return {
      available: false as const,
      items: [],
      reason: 'call sch_PrimitiveAttribute.getAll() (no sch_PrimitiveNetLabel on this host): '
        + `${String((error as Error)?.message ?? error)}`,
    };
  }
  if (!Array.isArray(raw)) {
    return {
      available: false as const,
      items: [],
      reason: 'sch_PrimitiveAttribute.getAll answered '
        + `${raw === undefined ? 'undefined' : typeof raw} instead of an array — `
        + 'the attribute list is unknown, not empty',
    };
  }
  const out: unknown[] = [];
  const readErrors: string[] = [];
  const wireNets = wireNetsFrom(wires);
  let index = 0;
  for (const item of raw) {
    const label = `attribute[${index}]`;
    index += 1;
    // `getState` collapses "the accessor is absent" and "the call threw" into
    // one `undefined` — and a row whose Key reads as nothing would then be
    // silently dropped as "not a net label". Whether this attribute *is* a net
    // label has to be a fact, so its Key is read strictly (same reader
    // `sch.list_attributes` uses for exactly this reason).
    const keyRead = await readAttributeField(item, 'Key');
    if (keyRead.error !== undefined) {
      return {
        available: false as const,
        items: [],
        reason: `${label}: ${keyRead.error} — this attribute cannot be classified, `
          + 'so the net-label list is unknown, not empty',
      };
    }
    if (keyRead.value === 'NET') {
      const uuid = await getState(item, 'PrimitiveId', readErrors);
      out.push({
        primitiveId: uuid == null ? null : String(uuid),
        state: await deepDump(item, 0, 4, 512, readErrors),
      });
      continue;
    }
    if (keyRead.value !== 'Name') continue;
    // 696B3: a wire's own `Name` *is* the V4 net label. Each field that decides
    // this is read strictly, because a row this code cannot classify is not the
    // same thing as a row that is not a net label.
    const valueRead = await readAttributeField(item, 'Value');
    if (valueRead.error !== undefined) {
      return {
        available: false as const,
        items: [],
        reason: `${label}: ${valueRead.error} — a Name attribute's value cannot be read, `
          + 'so the net-label list is unknown, not empty',
      };
    }
    const name = valueRead.value == null ? '' : String(valueRead.value);
    // An unnamed wire attribute states no net (B.3): nothing to project.
    if (!name) continue;
    const parentRead = await readAttributeField(item, 'ParentPrimitiveId');
    if (parentRead.error !== undefined) {
      return {
        available: false as const,
        items: [],
        reason: `${label}: ${parentRead.error} — a Name attribute's parent cannot be read, `
          + 'so the net-label list is unknown, not empty',
      };
    }
    const parent = parentRead.value == null ? '' : String(parentRead.value);
    // No parent, or a parent that is not a wire (a part's own Name), is not a
    // net label. Not knowing which wires exist is a different case: that one is
    // unprovable, below.
    if (!parent) continue;
    if (!wireNets.available) {
      return {
        available: false as const,
        items: [],
        reason: 'the wire dump could not be read '
          + `(${wireNets.reason ?? 'absent'}), so a Name attribute cannot be shown to sit `
          + 'on a wire — the net-label list is unknown, not empty',
      };
    }
    const wireNet = wireNets.nets.get(parent);
    if (wireNet === undefined || wireNet === '' || wireNet !== name) continue;
    const uuid = await getState(item, 'PrimitiveId', readErrors);
    out.push({
      primitiveId: uuid == null ? null : String(uuid),
      state: await deepDump(item, 0, 4, 512, readErrors),
    });
  }
  if (readErrors.length) {
    // One disclosed read error is enough to leave the *whole* section unproven:
    // returning the rows that happened to survive would hand the empty-page
    // proof a page it cannot see all of.
    return {
      available: false as const,
      items: [],
      reason: `${readErrors.length} read(s) failed; first: ${readErrors[0]}`,
    };
  }
  return { available: true as const, items: out };
}

/**
 * The `netlabels` section: the native namespace when this host has one, and the
 * V4 attribute derivation (`Key=='NET'`, or a wire's own `Name`) only when it
 * genuinely does not. `wires` is the section `schGeometry` already read — the
 * wire facts the `Name` classification needs, not a second reading of them.
 */
async function netlabelsOf(
  eda: Eda,
  wires: { available: boolean; items: unknown[]; reason?: string },
) {
  const nsRead = readMember(eda, 'sch_PrimitiveNetLabel');
  const nativeAbsent = nsRead.error === undefined
    && (nsRead.value === undefined || nsRead.value === null);
  if (!nativeAbsent) return geometryFromNamespace('sch_PrimitiveNetLabel', nsRead);
  return netlabelsFromAttributes(eda, wires);
}

/**
 * `sch.geometry` — full geometry of the open schematic page.
 *
 * Components, wires, pins and net labels are the **electrical** dump; the
 * **drawing** primitives (text, bus, circle, rectangle, arc, polygon) are dumped
 * beside them, because the draw flow's empty-page proof may only call a page
 * "provably empty" when *every* namespace answered — a hand-written note or a
 * frame line is content too (566-A-2). The six drawing namespaces are the ones
 * the host really exposes; there is no `sch_PrimitiveLine`, and none is invented
 * here. A namespace whose read fails is reported `available: false` with its
 * reason — it is never filled in as an empty list the caller cannot tell from a
 * real reading.
 *
 * Also dumped are the **measured** bounding boxes of the sheet primitives
 * (`getPrimitivesBBox` — the only way to learn where the drawing frame actually
 * is: the sheet's `getState_*` fields carry an anchor, not an extent, so `Width`/`Height` would otherwise
 * have to be trusted from the file). Callers may pass `bboxIds` to measure
 * more primitives, one `getPrimitivesBBox` call each — the API returns a
 * single union box for a list, so a per-id answer costs a call per id.
 *
 * Which `getState_*` fields exist (a pin's designator linkage, a wire's
 * polyline field name) is exactly what the machine run is meant to measure —
 * the Python side consumes this tolerantly and the probe report records what
 * came back.
 */
export const schGeometry: ActionHandler = async (params, eda) => {
  const components = await geometryOf(eda, 'sch_PrimitiveComponent');
  const wires = await geometryOf(eda, 'sch_PrimitiveWire');
  const pins = await geometryOf(eda, 'sch_PrimitivePin');
  // V4 (4.1.100) has no net-label namespace; the section is then derived from
  // the attribute rows — `Key=='NET'`, or a `Name` on its own wire (`netlabelsOf`).
  const netlabels = await netlabelsOf(eda, wires);
  // 566-A-2: the drawing primitives, in the key order the Python side names
  // (`drawapply.DRAWING_SECTIONS`). Each is a real host namespace; a failed read
  // is `available: false` with its reason, never a silent empty list.
  const texts = await geometryOf(eda, 'sch_PrimitiveText');
  const buses = await geometryOf(eda, 'sch_PrimitiveBus');
  const circles = await geometryOf(eda, 'sch_PrimitiveCircle');
  const rectangles = await geometryOf(eda, 'sch_PrimitiveRectangle');
  const arcs = await geometryOf(eda, 'sch_PrimitiveArc');
  const polygons = await geometryOf(eda, 'sch_PrimitivePolygon');

  const sheetIds: string[] = [];
  for (const item of components.items as Array<Record<string, unknown>>) {
    const state = (item.state ?? {}) as Record<string, unknown>;
    if (String(state.ComponentType ?? '') === 'sheet' && item.primitiveId) {
      sheetIds.push(String(item.primitiveId));
    }
  }
  const requested = Array.isArray(params?.bboxIds)
    ? (params.bboxIds as unknown[]).map((v) => String(v)).filter(Boolean)
    : [];
  const wanted = [...new Set([...sheetIds, ...requested])];
  const primitiveApi = (eda as any)?.sch_Primitive;
  const bboxFn = primitiveApi?.getPrimitivesBBox;
  const bboxes: Record<string, unknown> = {};
  let bboxAvailable = false;
  if (typeof bboxFn === 'function' && wanted.length) {
    bboxAvailable = true;
    for (const id of wanted) {
      try {
        const box: any = await settle(bboxFn.call(primitiveApi, [id]));
        if (box) {
          bboxes[id] = {
            minX: box.minX,
            minY: box.minY,
            maxX: box.maxX,
            maxY: box.maxY,
          };
        }
      } catch {
        // one unmeasurable primitive must not lose the rest of the dump
      }
    }
  }

  const reasons: Record<string, string> = {};
  for (const [label, part] of [
    ['components', components], ['wires', wires],
    ['pins', pins], ['netlabels', netlabels],
    ['texts', texts], ['buses', buses], ['circles', circles],
    ['rectangles', rectangles], ['arcs', arcs], ['polygons', polygons],
  ] as const) {
    if ((part as { reason?: string }).reason) {
      reasons[label] = (part as { reason?: string }).reason as string;
    }
  }

  return {
    components: components.items,
    wires: wires.items,
    pins: pins.items,
    netlabels: netlabels.items,
    texts: texts.items,
    buses: buses.items,
    circles: circles.items,
    rectangles: rectangles.items,
    arcs: arcs.items,
    polygons: polygons.items,
    bboxes,
    meta: {
      available: {
        components: components.available,
        wires: wires.available,
        pins: pins.available,
        netlabels: netlabels.available,
        texts: texts.available,
        buses: buses.available,
        circles: circles.available,
        rectangles: rectangles.available,
        arcs: arcs.available,
        polygons: polygons.available,
        bboxes: bboxAvailable,
      },
      sheets: sheetIds,
      // Why a namespace came back empty, when it did. Without this,
      // "the page is blank" and "the read broke" look identical.
      ...(Object.keys(reasons).length ? { reasons } : {}),
    },
  };
};

/**
 * `pcb.geometry` — the **measured** bounding boxes of PCB primitives (174).
 *
 * The PCB twin of `sch.geometry`'s `bboxIds` half, and the action 172 needed:
 * the silk designator's real rendered width is not in the `.epru` file (only a
 * font-size and a character count are), so 「位号压焊盘了吗」 can only be
 * answered on the machine, by measuring. `eda.pcb_Primitive.getPrimitivesBBox`
 * is the one API that reports where a primitive actually *is* — easyeda-agent's
 * `pcbSilkAlign` measures every designator ATTR with exactly this call
 * (`eda.pcb_Primitive.getPrimitivesBBox([attrId])`), and the host answers with
 * the **union** box of the ids it was given. So a per-id answer costs one call
 * per id, which is what the loop below is: the same shape `sch.geometry` uses.
 *
 * Read-only by construction: `pcb_Primitive` carries the measuring call and
 * nothing here reaches a `create` / `modify` / `delete` member. A caller cannot
 * make the editor's canvas change by asking this question.
 *
 * What the answer says, and why each part is there:
 *
 * * `bboxes` — `{primitiveId: {minX, minY, maxX, maxY}}`, the caller's own key
 *   shape, the same one `sch.geometry` uses. Only **finite numbers** are
 *   recorded: a host that answers `undefined` for an id it does not know (the
 *   measured behaviour of the schematic twin) must not produce a box whose
 *   fields are missing, because a caller reading `minX` off it would compute a
 *   *wrong overlap* rather than see nothing.
 * * `meta.unreadable` — every id that produced no box, **named with why**. An
 *   empty `bboxes` has two very different causes ("the host has no box for
 *   these ids" vs "the measuring call is not on this host"), and a caller that
 *   cannot tell them apart ends up reporting a measurement it never took. That
 *   is the failure 172 exists to prevent, so the distinction is in the payload.
 * * `meta.available.bboxes` — whether the API was callable at all.
 */
export const pcbGeometry: ActionHandler = async (params, eda) => {
  const requested = Array.isArray(params?.bboxIds)
    ? (params.bboxIds as unknown[]).map((v) => String(v)).filter(Boolean)
    : [];
  const ids = [...new Set(requested)];

  const namespace = readMember(eda, 'pcb_Primitive').value;
  const bboxFn = namespace && typeof namespace === 'object'
    ? readMember(namespace, 'getPrimitivesBBox').value
    : undefined;

  const bboxes: Record<string, { minX: number; minY: number; maxX: number; maxY: number }> = {};
  const unreadable: string[] = [];
  const bboxAvailable = typeof bboxFn === 'function';
  if (bboxAvailable) {
    for (const id of ids) {
      let box: any;
      try {
        box = await settle(bboxFn.call(namespace, [id]));
      } catch (error) {
        unreadable.push(`${id}: the measuring call threw: ${String((error as Error)?.message ?? error)}`);
        continue;
      }
      if (!box) {
        unreadable.push(`${id}: the host returned no box for this id`);
        continue;
      }
      const { minX, minY, maxX, maxY } = box;
      const corners = [minX, minY, maxX, maxY];
      if (!corners.every((v) => typeof v === 'number' && Number.isFinite(v))) {
        unreadable.push(
          `${id}: the host's box has no finite minX/minY/maxX/maxY (`
          + corners.map((v) => `${typeof v}`).join('/') + ')',
        );
        continue;
      }
      bboxes[id] = { minX, minY, maxX, maxY };
    }
  }

  return {
    bboxes,
    meta: {
      available: { bboxes: bboxAvailable },
      requested: ids.length,
      measured: Object.keys(bboxes).length,
      // Why the table is empty, when it is. Without this, "this host cannot
      // measure" and "nothing came back" are the same reading.
      ...(bboxAvailable
        ? {}
        : { reasons: { bboxes: 'read eda.pcb_Primitive.getPrimitivesBBox: absent or not a function' } }),
      ...(unreadable.length ? { unreadable } : {}),
    },
  };
};

// --------------------------------------------------------------------------
// 006: schematic write actions
// --------------------------------------------------------------------------

/** Two decimals is well past the precision any schematic coordinate needs. */
function toCoord(value: unknown, label: string): number {
  const n = Number(value);
  if (!Number.isFinite(n)) {
    throw new ActionError('BAD_REQUEST', `params.${label} must be a finite number`);
  }
  return Math.round(n * 100) / 100;
}

/**
 * Refuse to mutate unless the *focused* page is the expected one.
 *
 * The `eda.*` placement APIs anchor to whatever tab is in the foreground,
 * so a stale focus would silently draw onto the user's open design. The
 * draw flow therefore stamps every write with the `pageUuid` it created
 * (`sch.doc.new` focuses it) and each write verifies before touching
 * anything. Callers that omit `pageUuid` — interactive probes — get no
 * guard, which the docs call out as user responsibility.
 */
async function guardPage(eda: Eda, expected: unknown): Promise<void> {
  if (typeof expected !== 'string' || !expected) return;
  const current: any = await settle(
    requireFn(eda, 'dmt_Schematic.getCurrentSchematicPageInfo')(),
  );
  const uuid = plainGet(current, 'uuid');
  if (uuid !== expected) {
    throw new ActionError(
      'PAGE_MISMATCH',
      `the focused page is ${uuid == null ? '(none)' : String(uuid)}, not ${expected} — refusing to place`,
      { expected, actual: uuid == null ? null : String(uuid) },
    );
  }
}

/**
 * `sch.doc.new` — a blank schematic page in the current project.
 *
 * `dmt_Schematic.createSchematicPage(uuid)` needs the *schematic* (sheet
 * collection) uuid, which comes from the currently open schematic — a plain
 * `uuid` property, not a `getState_*` getter (measured 2026-09-13; reading
 * the getter made a real open project look empty). With no schematic open
 * at all, `createSchematic(name)` first creates the sheet, then the page
 * inside it.
 *
 * After creating the page the flow **opens it** (`openDocument`) — the
 * `eda.*` current context and the placement APIs anchor to the *focused*
 * tab, so a page that is created but not focused would leave the next
 * `sch.place_*` drawing on whatever the user had on screen.
 */
export const schDocNew: ActionHandler = async (params, eda) => {
  const name = typeof params.name === 'string' && params.name ? params.name : 'boardwise';
  let schematicUuid: string | undefined;
  try {
    const info: any = await settle(requireFn(eda, 'dmt_Schematic.getCurrentSchematicInfo')());
    schematicUuid = (plainGet(info, 'uuid') as string) || undefined;
    if (!schematicUuid) {
      const pages: any[] = (await settle(
        requireFn(eda, 'dmt_Schematic.getAllSchematicsInfo')(),
      )) ?? [];
      schematicUuid = plainGet(pages[0], 'uuid') as string | undefined;
    }
  } catch {
    schematicUuid = undefined;
  }

  if (!schematicUuid) {
    schematicUuid = await settle(
      requireFn(eda, 'dmt_Schematic.createSchematic')(name),
    ) as string | undefined;
    if (!schematicUuid) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        'createSchematic returned no uuid (is any project open?)',
      );
    }
  }

  const pageUuid = await settle(
    requireFn(eda, 'dmt_Schematic.createSchematicPage')(schematicUuid),
  ) as string | undefined;
  if (!pageUuid) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `createSchematicPage returned no uuid (schematic ${schematicUuid})`,
      { schematicUuid },
    );
  }

  let focused = false;
  try {
    await settle(requireFn(eda, 'dmt_EditorControl.openDocument')(pageUuid));
    const current: any = await settle(
      requireFn(eda, 'dmt_Schematic.getCurrentSchematicPageInfo')(),
    );
    focused = plainGet(current, 'uuid') === pageUuid;
  } catch {
    focused = false;
  }
  if (!focused) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `created page ${pageUuid} but could not focus it — refusing to draw on the wrong page`,
      { pageUuid, schematicUuid },
    );
  }
  return { schematicUuid, pageUuid, focused };
};

// --------------------------------------------------------------------------
// 006c — document management: probe / open / create / rename
// --------------------------------------------------------------------------

/** One row of `doc.list`'s document table. */
interface DocRow {
  uuid: string;
  name: string;
  type: 'page' | 'schematic' | 'pcb';
  active: boolean;
  parentUuid?: string;
  parentName?: string;
}

/**
 * Read one of the `dmt_*` enumeration calls into plain rows.
 *
 * A failed read is *named* in `problems` rather than being indistinguishable
 * from an empty project — the distinction that cost a round on 2026-09-14,
 * when `document.current` returning three nulls said nothing about which one
 * had broken.
 */
async function readDocItems(
  eda: Eda,
  path: string,
  problems: string[],
): Promise<any[]> {
  try {
    const value = await settle(requireFn(eda, path)());
    return Array.isArray(value) ? value : [];
  } catch (error) {
    problems.push(`${path}: ${String((error as Error)?.message ?? error)}`);
    return [];
  }
}

function docRow(
  item: any,
  type: DocRow['type'],
  activeUuid: string | null,
  parent?: { uuid: string; name: string },
): DocRow | null {
  const uuid = plainGet(item, 'uuid');
  if (typeof uuid !== 'string' || !uuid) return null;
  const name = plainGet(item, 'name');
  const row: DocRow = {
    uuid,
    name: typeof name === 'string' ? name : '',
    type,
    active: activeUuid === uuid,
  };
  const parentUuid = parent?.uuid ?? (plainGet(item, 'parentSchematicUuid') as string | undefined);
  const parentName = parent?.name ?? (plainGet(item, 'parentBoardName') as string | undefined);
  if (typeof parentUuid === 'string' && parentUuid) row.parentUuid = parentUuid;
  if (typeof parentName === 'string' && parentName) row.parentName = parentName;
  return row;
}

/**
 * Every document the editor's open project lists, in `doc.list`'s row shape.
 *
 * One builder for two readers — `doc.list` itself and `doc.open`'s failure
 * diagnosis (018 §B1), which has to ask "is this uuid in the project at all?"
 * of exactly the set `doc.list` shows. Two copies of this would be two answers
 * to that question.
 *
 * `activeUuid` only marks rows; a caller with no interest in the marker passes
 * `null`, and a caller that needs to know whether the listing is *complete*
 * watches `problems` (the enumerations record their own failures there).
 */
async function collectDocumentRows(
  eda: Eda,
  problems: string[],
  activeUuid: string | null,
): Promise<DocRow[]> {
  const rows: DocRow[] = [];
  const schematics = await readDocItems(eda, 'dmt_Schematic.getAllSchematicsInfo', problems);
  const schematicNames = new Map<string, string>();
  for (const schematic of schematics) {
    const uuid = plainGet(schematic, 'uuid');
    const name = plainGet(schematic, 'name');
    if (typeof uuid === 'string' && typeof name === 'string') schematicNames.set(uuid, name);
    const row = docRow(schematic, 'schematic', activeUuid);
    if (row) rows.push(row);
  }

  const pages = await readDocItems(eda, 'dmt_Schematic.getAllSchematicPagesInfo', problems);
  for (const page of pages) {
    const parentUuid = plainGet(page, 'parentSchematicUuid');
    const parent = typeof parentUuid === 'string' && schematicNames.has(parentUuid)
      ? { uuid: parentUuid, name: schematicNames.get(parentUuid) as string }
      : undefined;
    const row = docRow(page, 'page', activeUuid, parent);
    if (row) rows.push(row);
  }

  const pcbs = await readDocItems(eda, 'dmt_Pcb.getAllPcbsInfo', problems);
  for (const pcb of pcbs) {
    const row = docRow(pcb, 'pcb', activeUuid);
    if (row) rows.push(row);
  }
  return rows;
}

/**
 * `doc.list` — every document in the open project, and which one is active.
 *
 * Motivation (xianyuyijinban, 006c): the harness has been acting on "whatever page is
 * focused", and a golden/test page mix-up has already bitten us twice. This
 * makes the project's document set something a caller can *see* — and it is
 * how a uuid for `doc.open` / `doc.rename` is obtained at all.
 *
 * Each document kind has its own enumeration, so the table is assembled from
 * all of them rather than from the currently-open one, which is precisely the
 * assumption being removed.
 */
export const docList: ActionHandler = async (_params, eda) => {
  const problems: string[] = [];

  // Which document is active — the same read `document.current` uses, so the
  // two can never disagree about the same fact (see `activeDocument`).
  const active = await activeDocument(eda, problems);
  const activeUuid = active?.uuid ?? null;

  const rows = await collectDocumentRows(eda, problems, activeUuid);

  // 012 §五: the multi-project view rides along on the same report — the
  // existing fields are untouched (187 tests guard them), `projects` is new.
  const projects = await projectRows(eda, problems, rows);

  return {
    documents: rows,
    projects,
    active,
    schematicPages: rows.filter((row) => row.type === 'page').length,
    pcbs: rows.filter((row) => row.type === 'pcb').length,
    count: rows.length,
    ...(problems.length ? { notes: problems } : {}),
  };
};

/**
 * The multi-project half of `doc.list` (012 §五): every project the editor
 * has open, with the focused one marked.
 *
 * The type package's per-project read is `getProjectInfo(uuid)` — a *brief*
 * item (uuid / friendlyName / team), explicitly documented as lacking the
 * document tree; only `getCurrentProjectInfo()` carries the full tree, and
 * there is exactly one current project. So the honest shape is: the focused
 * project lists its schematics/pcbs, every other entry reports `documents:
 * "brief"` with an empty pair, and the caller focuses another project with
 * `doc.focus` / `doc.open` before enumerating its pages. `opened` is
 * `"unknown"` for the non-focused entries on purpose: `getAllProjectsUuid()`
 * answers for the whole workspace, not for "what is open in tabs", and the
 * tab tree carries project names only inside tab titles — claiming an open
 * set from that would be guessing.
 */
async function projectRows(eda: Eda, problems: string[], docRows: DocRow[]): Promise<Array<Record<string, unknown>>> {
  const rows: Array<Record<string, unknown>> = [];
  let current: any;
  try {
    const getCurrent = requireFn(eda, 'dmt_Project.getCurrentProjectInfo');
    current = await settle(getCurrent());
  } catch {
    // A host without dmt_Project gets the legacy doc.list fields with an
    // empty project view — an *absent capability*, not a broken read, so it
    // stays out of `notes` (those name reads that actually failed).
    return rows;
  }
  // The identity of the focused project comes from the read `document.current`
  // uses for its `project` box, so the two cannot spell the same project
  // differently (`projectIdentity`).
  const currentIdentity = await projectIdentity(current);

  const push = (
    uuid: unknown,
    friendly: unknown,
    name: unknown,
    focused: boolean,
    schematics: unknown[] = [],
    pcbs: unknown[] = [],
  ): void => {
    if (typeof uuid !== 'string' || !uuid) return;
    rows.push({
      projectUuid: uuid,
      name: typeof name === 'string' && name ? name : friendly,
      friendlyName: typeof friendly === 'string' ? friendly : '',
      focused,
      opened: focused ? 'yes' : 'unknown',
      schematics,
      pcbs,
      documents: focused ? 'full' : 'brief',
    });
  };

  // The focused project first, from the full-info read. Its document list
  // reuses the rows already enumerated above (getAllSchematicsInfo & co. —
  // measured APIs), not the type package's `data[]` whose itemType values
  // the host fills differently (measured 2026-09-21: my Schematic/PCB guess
  // matched nothing, 0 schematics on a project with four).
  const focusSchematics = docRows
    .filter((row) => row.type === 'schematic' || row.type === 'page')
    .map((row) => ({ uuid: row.uuid, name: row.name, type: row.type }));
  const focusPcbs = docRows
    .filter((row) => row.type === 'pcb')
    .map((row) => ({ uuid: row.uuid, name: row.name, type: row.type }));
  push(currentIdentity.projectUuid, currentIdentity.friendlyName, currentIdentity.name,
    true, focusSchematics, focusPcbs);

  const getAllUuids = requireFn(eda, 'dmt_Project.getAllProjectsUuid');
  let uuids: unknown;
  try {
    uuids = await settle(getAllUuids());
  } catch (error) {
    problems.push(
      `projects: getAllProjectsUuid failed — ${String((error as Error)?.message ?? error)}`,
    );
    return rows;
  }
  if (!Array.isArray(uuids)) {
    problems.push(`projects: getAllProjectsUuid returned ${typeof uuids}, not an array`);
    return rows;
  }
  const getProjectInfo = requireFn(eda, 'dmt_Project.getProjectInfo');
  for (const raw of uuids) {
    const uuid = String(raw ?? '');
    if (!uuid || uuid === currentIdentity.projectUuid) continue;
    try {
      const info: any = await settle(getProjectInfo(uuid));
      const identity = await projectIdentity(info);
      push(uuid, identity.friendlyName, identity.name, false);
    } catch (error) {
      problems.push(
        `projects: getProjectInfo(${uuid}) failed — ${String((error as Error)?.message ?? error)}`,
      );
    }
  }
  return rows;
}

/**
 * `doc.focus` — put an already-open document on top (012 §五).
 *
 * `activateDocument` takes a **tab id**, and the tab tree is the only place
 * to resolve one from a page uuid: ids in the tree are `"<docUuid>@<hash>"`,
 * so the caller may pass either the full tabId or the document uuid and the
 * match is a prefix test against what the host actually reports. Focusing a
 * document that has no tab is a caller bug — `doc.open` is the one that
 * opens tabs — and is refused rather than silently opened.
 */
export const docFocus: ActionHandler = async (params, eda) => {
  const tabId = typeof params.tabId === 'string' ? params.tabId.trim() : '';
  const uuid = typeof params.pageUuid === 'string' ? params.pageUuid.trim() : '';
  if (!tabId && !uuid) {
    throw new ActionError('BAD_REQUEST', 'doc.focus needs params.tabId or params.pageUuid');
  }
  const tree: any = await settle(requireFn(eda, 'dmt_EditorControl.getSplitScreenTree')());
  const tabs: Array<{ title: string; tabId: string; documentType: unknown }> = [];
  const walk = (item: any): void => {
    if (!item || typeof item !== 'object') return;
    const own = plainGet(item, 'tabs');
    if (Array.isArray(own)) {
      for (const tab of own) {
        tabs.push({
          title: String(plainGet(tab, 'title') ?? ''),
          tabId: String(plainGet(tab, 'tabId') ?? ''),
          documentType: plainGet(tab, 'documentType'),
        });
      }
    }
    const children = plainGet(item, 'children');
    if (Array.isArray(children)) for (const child of children) walk(child);
  };
  walk(tree);
  if (!tabs.length) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'doc.focus: getSplitScreenTree returned no tabs — is any document open?',
    );
  }

  const wanted = tabId || uuid;
  const match = tabs.find((t) => t.tabId === wanted) ??
    tabs.find((t) => t.tabId.startsWith(`${wanted}@`)) ??
    (tabId ? undefined : tabs.find((t) => t.title === wanted));
  if (!match) {
    throw new ActionError(
      'NOT_FOUND',
      `doc.focus: no open tab matches ${wanted} — open it first with doc.open`,
      { wanted, openTabs: tabs.map((t) => t.tabId) },
    );
  }
  const activated = await settle(
    requireFn(eda, 'dmt_EditorControl.activateDocument')(match.tabId),
  );
  return {
    activated: activated === true,
    tabId: match.tabId,
    title: match.title,
    documentType: match.documentType ?? null,
  };
};

/**
 * Carry a project's names through from the open-project index, keeping the read
 * that named it.
 */
function namedOwner(owner: ProjectOwner | null, index: Map<string, ProjectName>): ProjectOwner | null {
  if (!owner?.projectUuid) return null;
  const named = withNames(owner, index) ?? { projectUuid: owner.projectUuid };
  return { ...named, source: owner.source };
}

/**
 * The project the **active document** belongs to (018 §B2 ②).
 *
 * Preferred channel: `getCurrentDocumentInfo().parentProjectUuid`, because it
 * belongs to the very read that names the active document, so the two cannot
 * disagree — and disagreeing is the failure this whole action is about. When
 * the host does not fill that field in, the document's own per-kind read is
 * asked instead ({@link documentOwnerProject}).
 *
 * `null` means neither answered. That is reported as "cannot be determined",
 * never as "no project": a caller deciding whether it is safe to write needs to
 * tell those apart.
 */
async function activeDocumentProject(
  eda: Eda,
  active: ActiveDocumentReading | null,
  index: Map<string, ProjectName>,
  notes: string[],
): Promise<ProjectOwner | null> {
  if (!active) return null;
  if (active.projectUuid) {
    const named = withNames({ projectUuid: active.projectUuid }, index);
    if (named) {
      return {
        ...named,
        source: 'dmt_SelectControl.getCurrentDocumentInfo (parentProjectUuid)',
      };
    }
  }
  const owner = namedOwner(await documentOwnerProject(eda, active.uuid, notes), index);
  if (!owner) {
    notes.push(
      `active document ${active.uuid}: neither getCurrentDocumentInfo.parentProjectUuid `
        + 'nor a per-kind info read named its project',
    );
  }
  return owner;
}

/** Everything that could be established about a uuid the editor would not open. */
type UuidLocation = {
  focused: ProjectName | null;
  active: ActiveDocumentReading | null;
  /** Which project the active document belongs to, when a read can say. */
  activeProject: ProjectName | null;
  owner: ProjectOwner | null;
  /** Is it among the documents `doc.list` lists? `null` when the listing broke. */
  inFocusedListing: boolean | null;
  listingCount: number;
  listingComplete: boolean;
  /** Open tabs whose tab id carries this uuid (`<docUuid>@<hash>`). */
  openTabs: Array<{ tabId: string; title: string }>;
  otherProjects: ProjectName[];
  notes: string[];
};

/**
 * Work out where a uuid `openDocument` refused to open actually lives (018 §B1).
 *
 * The two-layer focus problem (measured 2026-09-21): `doc.list` reported the
 * focused project as one thing while the document in the editor's canvas
 * belonged to another, and `doc.open` — which addresses the pages of the
 * project the editor has open — refused a uuid that plainly existed. The bare
 * "returned no tab id" told the caller nothing it could act on.
 *
 * Every read here is best-effort and guarded: this runs *inside* an error path,
 * so it must never be the thing that replaces a diagnosis with a second
 * failure. Anything it could not establish stays `null` and is named in
 * `notes`.
 */
async function locateUuid(eda: Eda, uuid: string): Promise<UuidLocation> {
  const notes: string[] = [];
  const index = await openProjectIndex(eda, notes);
  const focused = withNames(await focusedProject(eda, notes), index);
  const active = await activeDocument(eda, notes);
  const activeProject = await activeDocumentProject(eda, active, index, notes);
  const owner = namedOwner(await documentOwnerProject(eda, uuid, notes), index);

  // The same listing `doc.list` shows. A read that failed while building it is
  // recorded by `collectDocumentRows` itself, which is what separates "this
  // project has no such document" from "we could not list them".
  const listingProblems: string[] = [];
  const rows = await collectDocumentRows(eda, listingProblems, null);
  notes.push(...listingProblems);
  const hit = rows.find((row) => row.uuid === uuid) ?? null;

  let openTabs: Array<{ tabId: string; title: string }> = [];
  try {
    const tree: any = await settle(requireFn(eda, 'dmt_EditorControl.getSplitScreenTree')());
    openTabs = flattenTabs(tree)
      .map((tab) => ({
        tabId: String(plainGet(tab, 'tabId') ?? ''),
        title: String(plainGet(tab, 'title') ?? ''),
      }))
      // A tab id is `"<documentUuid>@<hash>"` (measured 006c), so a prefix test
      // is what matches a document uuid against the tabs it is open in.
      .filter((tab) => tab.tabId === uuid || tab.tabId.startsWith(`${uuid}@`));
  } catch (error) {
    notes.push(
      `tabs (dmt_EditorControl.getSplitScreenTree): ${String((error as Error)?.message ?? error)}`,
    );
  }

  return {
    focused,
    active,
    activeProject,
    owner,
    inFocusedListing: listingProblems.length ? null : hit !== null,
    listingCount: rows.length,
    listingComplete: listingProblems.length === 0,
    openTabs,
    otherProjects: [...index.values()]
      .filter((project) => project.projectUuid !== focused?.projectUuid),
    notes,
  };
}

/**
 * The sentence the caller needs, built from what {@link locateUuid} established.
 *
 * Every branch states what is *known* and what to do next; none of them
 * pretends to have searched a project whose document tree the API cannot read
 * (`getProjectInfo` is a brief read — see {@link openProjectIndex}), which is
 * why the "nothing found" branch says which projects it was able to search and
 * which it was not.
 */
function describeUuidLocation(uuid: string, location: UuidLocation): string {
  const focusedLabel = projectLabel(location.focused);
  const activeClause = describeActiveDocument(location);
  const owner = location.owner;

  if (owner?.projectUuid) {
    const ownerLabel = projectLabel(owner);
    if (location.focused?.projectUuid === owner.projectUuid) {
      return `it belongs to the focused project ${ownerLabel} (${owner.source}), yet the editor `
        + 'opened no tab — re-read doc.list, and use doc.focus if the document is already open';
    }
    return `this uuid belongs to project ${ownerLabel} (${owner.source}), which is not the project `
      + `the editor has open (focused project: ${focusedLabel}; ${activeClause}); switch the editor `
      + 'to that project first, then retry';
  }

  if (location.openTabs.length > 0) {
    const titles = location.openTabs.map((tab) => `"${tab.title}"`).join(', ');
    return `it is the uuid of an already-open tab (${titles}), so the document exists but the `
      + 'editor did not open a tab for it — try doc.focus with this uuid';
  }

  if (location.inFocusedListing === true) {
    return `it is one of the documents the open project ${focusedLabel} lists, but the editor opened `
      + 'no tab — re-read doc.list before acting on this uuid';
  }

  if (location.listingComplete) {
    const searched = `the focused project ${focusedLabel} lists ${location.listingCount} `
      + 'document(s) and none of them is this uuid';
    const others = location.otherProjects.length
      ? `; the other open projects (${location.otherProjects.map(projectLabel).join(', ')}) cannot be `
        + 'searched, because their document trees are not readable on this API (getProjectInfo is a '
        + 'brief read) — focus one to enumerate it'
      : '';
    return `no document of the project the editor has open is ${uuid} (${searched})${others} `
      + `— ${activeClause}; take the uuid from doc.list`;
  }

  return 'the open project\'s document list could not be read, so it is not possible to say whether '
    + `${uuid} exists — re-read doc.list, and check the connector log for the failed enumeration`;
}

/**
 * One clause naming the active document and the project it belongs to.
 *
 * Both halves come from the `document.current` channel — the active document
 * from `getCurrentDocumentInfo`, its project from that read's
 * `parentProjectUuid` (or the document's own per-kind read). Kept apart from
 * the focused project on purpose: a message that named only the focused project
 * would state the very thing that is in doubt.
 */
function describeActiveDocument(location: UuidLocation): string {
  const active = location.active;
  if (!active) return 'no document is focused in the editor';
  const where = location.activeProject ? ` (project ${projectLabel(location.activeProject)})` : '';
  return `the active document is ${active.uuid}${where}`;
}

/**
 * `doc.open` — focus a document by uuid, so later actions land where intended.
 *
 * `dmt_EditorControl.openDocument(uuid)` is the real entry (`@public`) and
 * accepts a schematic, a schematic **page** or a PCB uuid, returning the tab
 * id it opened. `activateDocument` takes that *tab id*, not a document uuid —
 * so it is the second half of the same move, not an alternative. Both are
 * @public on this build, which is why nothing here is emulated.
 *
 * The failure path is not a bare "no tab id" (018 §B1). `openDocument` is
 * scoped to the project the editor has open, so the question "why is my uuid
 * not here?" almost always has an answer that can be read off the editor: the
 * uuid belongs to a *different* project, or it is already open in a tab, or the
 * listing does not have it at all. The error carries that diagnosis, and the
 * raw readings in `detail`, so a caller can act instead of guessing.
 */
export const docOpen: ActionHandler = async (params, eda) => {
  const uuid = typeof params.uuid === 'string' ? params.uuid.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'doc.open needs params.uuid (see doc.list)');
  }
  const tabId = await settle(
    requireFn(eda, 'dmt_EditorControl.openDocument')(uuid),
  ) as string | undefined;
  if (!tabId) {
    // The diagnosis must never turn a clear error into an unclear one: if it
    // throws for any reason, the original message stands.
    let location: UuidLocation | null = null;
    try {
      location = await locateUuid(eda, uuid);
    } catch {
      // The diagnosis failed. That is not the caller's problem to solve, and
      // the original failure — the one that is certainly true — is reported.
      location = null;
    }
    const why = location ? describeUuidLocation(uuid, location) : 'the reason could not be read';
    throw new ActionError(
      'CONNECTOR_ERROR',
      `openDocument(${uuid}) returned no tab id — ${why}`,
      location
        ? {
            uuid,
            focusedProject: location.focused,
            activeDocument: location.active,
            uuidBelongsTo: location.owner,
            inFocusedProjectListing: location.inFocusedListing,
            listingCount: location.listingCount,
            openTabs: location.openTabs,
            otherProjects: location.otherProjects,
            ...(location.notes.length ? { notes: location.notes } : {}),
          }
        : { uuid, diagnosisError: true },
    );
  }

  // Focus is best-effort and *reported*, never assumed: openDocument opens a
  // tab, and whether that also takes input focus is the host's business.
  let activated = false;
  let activateProblem = '';
  try {
    activated = Boolean(
      await settle(requireFn(eda, 'dmt_EditorControl.activateDocument')(tabId)),
    );
  } catch (error) {
    activateProblem = String((error as Error)?.message ?? error);
  }

  // Confirm by asking the editor which document it now has, not by trusting
  // the call's own return.
  let document: unknown = null;
  try {
    const current: any = await settle(
      requireFn(eda, 'dmt_SelectControl.getCurrentDocumentInfo')(),
    );
    const activeUuid = plainGet(current, 'uuid');
    document = {
      uuid: activeUuid == null ? null : String(activeUuid),
      tabId: plainGet(current, 'tabId') ?? null,
      type: plainGet(current, 'documentType') ?? null,
      matchesRequest: activeUuid === uuid,
    };
  } catch (error) {
    document = { error: String((error as Error)?.message ?? error) };
  }

  return {
    uuid,
    tabId,
    opened: true,
    activated,
    document,
    ...(activateProblem ? { activateProblem } : {}),
  };
};

/**
 * `sys.identity` — the editor's two identity layers, and whether they agree
 * (018 §B2).
 *
 * Why a separate read-only action rather than a note on `document.current`: the
 * question being answered is not "what is open" but "**is what is open the
 * thing I think I am writing to?**". Two layers exist, and they are not the
 * same thing:
 *
 * - **`doc.list`'s `focused` project** — `dmt_Project.getCurrentProjectInfo`,
 *   which the type package documents as the project of the schematic / PCB /
 *   panel that holds the last *input* focus;
 * - **the active document** — `dmt_SelectControl.getCurrentDocumentInfo`, plus
 *   its `parentProjectUuid`, which says which project that document is in.
 *
 * Measured 2026-09-21 they disagreed: `doc.list` named one project as focused
 * while the document in front belonged to another, and `doc.open` — scoped to
 * the project the editor has open — then refused a uuid that existed. A caller
 * about to write therefore has to be able to ask this before acting, and get a
 * third value — `consistent` — that is `null` rather than `true` when the
 * comparison cannot be made at all. "The check passed" and "the check could not
 * run" must never look alike here.
 *
 * Read-only in the strict sense: nothing is opened, focused or written; the
 * parameters are ignored.
 */
export const sysIdentity: ActionHandler = async (_params, eda) => {
  const notes: string[] = [];
  const index = await openProjectIndex(eda, notes);
  const focused = withNames(await focusedProject(eda, notes), index);
  const active = await activeDocument(eda, notes);
  const activeProject = await activeDocumentProject(eda, active, index, notes);

  // The comparison itself, and *how* it was made. Three bases, because they are
  // worth different amounts of confidence: two project uuids that were both
  // read (strong), the focused project's own document listing (weaker — it can
  // only confirm membership), or nothing at all.
  let consistent: boolean | null = null;
  let consistentBasis = 'unavailable';
  if (active === null) {
    consistentBasis = 'no-active-document';
  } else if (activeProject?.projectUuid && focused?.projectUuid) {
    consistent = activeProject.projectUuid === focused.projectUuid;
    consistentBasis = 'project-uuid';
  } else if (focused?.projectUuid) {
    // The document did not name its project. The one listing that can be read
    // is the focused project's, and it is only worth an answer when all three
    // of its enumerations succeeded — a partial listing would report "not in
    // this project" for a document that simply was not listed.
    const listingProblems: string[] = [];
    const rows = await collectDocumentRows(eda, listingProblems, active.uuid);
    notes.push(...listingProblems);
    if (listingProblems.length === 0) {
      consistent = rows.some((row) => row.uuid === active.uuid);
      consistentBasis = 'focused-project-listing';
    } else {
      notes.push(
        'the active document did not name its project and the focused project\'s listing was '
          + 'incomplete, so the two layers cannot be compared',
      );
    }
  }

  return {
    focusedProject: focused,
    activeDocument: active
      ? { ...active, project: activeProject }
      : null,
    consistent,
    consistentBasis,
    pageUuid: active?.uuid ?? null,
    readOnly: true,
    ...(notes.length ? { notes } : {}),
  };
};

/**
 * `pcb.doc.new` — a PCB in the current project (mirrors `sch.doc.new`).
 *
 * `dmt_Pcb.createPcb(boardName?)` is `@public` and returns the new PCB uuid;
 * with no name it creates a free-standing PCB. Like `sch.doc.new` it **opens**
 * what it created and verifies the focus, because every later placement action
 * addresses the focused document.
 *
 * The daemon refuses this without `confirm: true` (006c: creating a document
 * is the one thing that must be asked for first). The connector never sees the
 * flag — it is consumed daemon-side — so there is exactly one gate rather than
 * one per caller.
 */
export const pcbDocNew: ActionHandler = async (params, eda) => {
  const boardName = typeof params.boardName === 'string' && params.boardName
    ? params.boardName
    : undefined;
  const pcbUuid = await settle(
    requireFn(eda, 'dmt_Pcb.createPcb')(boardName),
  ) as string | undefined;
  if (!pcbUuid) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'createPcb returned no uuid (is any project open?)',
      { boardName: boardName ?? null },
    );
  }

  let focused = false;
  let problem = '';
  try {
    await settle(requireFn(eda, 'dmt_EditorControl.openDocument')(pcbUuid));
    const current: any = await settle(requireFn(eda, 'dmt_Pcb.getCurrentPcbInfo')());
    focused = plainGet(current, 'uuid') === pcbUuid;
  } catch (error) {
    problem = String((error as Error)?.message ?? error);
  }
  if (!focused) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `created PCB ${pcbUuid} but could not focus it — refusing to edit the wrong document`,
      { pcbUuid, ...(problem ? { problem } : {}) },
    );
  }
  return { pcbUuid, focused };
};

/**
 * `board.doc.new` — a board entity with its associated schematic/PCB.
 *
 * `dmt_Pcb.createPcb(boardName)` only creates a PCB under an *existing* board;
 * it cannot create the board itself. The board API is the separate
 * `dmt_Board.createBoard(schematicUuid?, pcbUuid?)`, which returns the board
 * name and the associated documents. This action reads that association back,
 * optionally renames it, then opens the associated schematic (or PCB) and
 * proves the current document before any caller may write to it.
 */
export const boardDocNew: ActionHandler = async (params, eda) => {
  const schematicUuid = typeof params.schematicUuid === 'string' && params.schematicUuid
    ? params.schematicUuid : undefined;
  const pcbUuid = typeof params.pcbUuid === 'string' && params.pcbUuid
    ? params.pcbUuid : undefined;
  const createdName = await settle(
    requireFn(eda, 'dmt_Board.createBoard')(schematicUuid, pcbUuid),
  ) as string | undefined;
  if (!createdName) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'createBoard returned no board name (is any project open?)',
      { schematicUuid: schematicUuid ?? null, pcbUuid: pcbUuid ?? null },
    );
  }

  let boardName = createdName;
  if (typeof params.boardName === 'string' && params.boardName
      && params.boardName !== createdName) {
    const renamed = await settle(
      requireFn(eda, 'dmt_Board.modifyBoardName')(createdName, params.boardName),
    );
    if (!renamed) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `created board ${createdName} but could not rename it to ${params.boardName}`,
      );
    }
    boardName = params.boardName;
  }
  const info: any = await settle(
    requireFn(eda, 'dmt_Board.getBoardInfo')(boardName),
  );
  if (!info || plainGet(info, 'name') !== boardName) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `created board ${createdName} but getBoardInfo does not confirm ${boardName}`,
      { createdName, boardName },
    );
  }
  const schematic: any = plainGet(info, 'schematic') ?? {};
  const pcb: any = plainGet(info, 'pcb') ?? {};
  const associatedSchematic = (plainGet(schematic, 'uuid') as string | undefined) ?? null;
  const associatedPcb = (plainGet(pcb, 'uuid') as string | undefined) ?? null;
  const activeUuid = associatedSchematic ?? associatedPcb;
  if (!activeUuid) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `created board ${boardName} but it has no schematic or PCB to focus`,
      { boardName },
    );
  }

  let focused = false;
  let problem = '';
  try {
    await settle(requireFn(eda, 'dmt_EditorControl.openDocument')(activeUuid));
    const current: any = await settle(
      requireFn(eda, 'dmt_SelectControl.getCurrentDocumentInfo')(),
    );
    focused = plainGet(current, 'uuid') === activeUuid;
  } catch (error) {
    problem = String((error as Error)?.message ?? error);
  }
  if (!focused) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `created board ${boardName} but could not focus its document — refusing to edit the wrong document`,
      { boardName, activeUuid, ...(problem ? { problem } : {}) },
    );
  }
  return {
    boardName,
    schematicUuid: associatedSchematic,
    pcbUuid: associatedPcb,
    activeUuid,
    focused,
  };
};

/** A host return value as the short string an error message can quote. */
function describeHostAnswer(value: unknown): string {
  if (value === undefined) return 'undefined';
  if (value === null) return 'null';
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return JSON.stringify(value);
  }
  return typeof value;
}

/**
 * `doc.rename` — rename a schematic page, a schematic, or a PCB by uuid.
 *
 * The editor has three separate calls (`modifySchematicPageName`,
 * `modifySchematicName`, `modifyPcbName`) and no generic one, so the action
 * dispatches on the document's kind. The kind comes from `params.type` when
 * given and is otherwise **resolved by enumeration** — never guessed from the
 * uuid's shape.
 *
 * `modifyBoardName` is deliberately not used: it takes the board's *name*
 * rather than a uuid, so it cannot be addressed the way this contract says.
 * A rename is a write to existing content, not a new document.
 *
 * **A rename that did not happen is an error, never a quiet `renamed: false`**
 * (179, the second half of 178b's立案). `renamed` is the host's own claim and
 * `confirmed` the editor's listing read, and the answer is only returned when
 * the two agree that the document now carries the new name. The measured case
 * (`outputs/179/live/`) is the one that used to slip through: on EDA 3.2.186
 * `dmt_Schematic.modifySchematicPageName(uuid, name)` is present with the
 * declared arity 2, and answers **falsy without throwing** for a page that the
 * project's own listing keeps showing under its old name — six names, four
 * document/focus states, all falsy, `renamed: false, confirmed: false`, exit 0.
 * A caller reading only the exit status saw a rename that never happened. So
 * "the host said no and nothing changed" is `NOT_SUPPORTED`, "the host claimed
 * success and nothing changed" stays `CONNECTOR_ERROR`, and a document that has
 * left the listing is reported rather than confirmed.
 */
export const docRename: ActionHandler = async (params, eda) => {
  const uuid = typeof params.uuid === 'string' ? params.uuid.trim() : '';
  const name = typeof params.name === 'string' ? params.name.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'doc.rename needs params.uuid (see doc.list)');
  }
  if (!name) {
    throw new ActionError('BAD_REQUEST', 'doc.rename needs a non-empty params.name');
  }

  const CALLS: Record<string, string> = {
    page: 'dmt_Schematic.modifySchematicPageName',
    schematic: 'dmt_Schematic.modifySchematicName',
    pcb: 'dmt_Pcb.modifyPcbName',
  };
  const LISTING: Record<string, string> = {
    page: 'dmt_Schematic.getAllSchematicPagesInfo',
    schematic: 'dmt_Schematic.getAllSchematicsInfo',
    pcb: 'dmt_Pcb.getAllPcbsInfo',
  };

  let type = typeof params.type === 'string' ? params.type.trim().toLowerCase() : '';
  if (type && !(type in CALLS)) {
    throw new ActionError(
      'BAD_REQUEST',
      `doc.rename type must be one of ${Object.keys(CALLS).join('/')}, got ${type}`,
      { type },
    );
  }

  if (!type) {
    // Resolve the kind by enumeration. Pages, schematics and PCBs are distinct
    // kinds living in the same uuid space, so this is a lookup, not a guess.
    const problems: string[] = [];
    const pages = await readDocItems(eda, LISTING.page, problems);
    const pcbs = await readDocItems(eda, LISTING.pcb, problems);
    const schematics = await readDocItems(eda, LISTING.schematic, problems);
    const has = (items: any[]) => items.some((item) => plainGet(item, 'uuid') === uuid);
    if (has(pages)) type = 'page';
    else if (has(pcbs)) type = 'pcb';
    else if (has(schematics)) type = 'schematic';
    if (!type) {
      throw new ActionError(
        'BAD_REQUEST',
        `no document with uuid ${uuid} in this project — doc.list shows what exists`,
        { uuid, ...(problems.length ? { notes: problems } : {}) },
      );
    }
  }

  const callPath = CALLS[type];
  const answer: unknown = await settle(requireFn(eda, callPath)(uuid, name));
  const renamed = Boolean(answer);

  // Verify against the editor's own table rather than the call's return value:
  // "modify returned true" and "the document now carries that name" are two
  // different statements, and only the second is what a caller asked for.
  const problems: string[] = [];
  const source = await readDocItems(eda, LISTING[type], problems);
  const entry = source.find((item) => plainGet(item, 'uuid') === uuid);
  const actualName = entry ? plainGet(entry, 'name') : undefined;
  const confirmed = actualName === name;

  if (confirmed) {
    return {
      uuid,
      name,
      type,
      renamed,
      confirmed,
      ...(problems.length ? { notes: problems } : {}),
    };
  }

  // Everything below is a rename that did **not** happen. Each case is named by
  // what was observed rather than folded into one "failed": the host's own
  // answer and the editor's listing are carried as evidence, and the caller
  // gets an error instead of a success shape that reads as "no, thanks".
  const evidence = {
    uuid,
    name,
    type,
    call: callPath,
    hostAnswer: describeHostAnswer(answer),
    actualName: actualName ?? null,
    ...(problems.length ? { notes: problems } : {}),
  };

  if (!entry) {
    // Two different facts, and the message must not pick one: the uuid is gone,
    // or the listing could not be read at all. `problems` is where the second
    // one lives (readDocItems records a failed enumeration there), so it is
    // quoted rather than overwritten with a claim about the document.
    const why = problems.length
      ? `the project's own ${type} listing could not be read (${problems.join('; ')})`
      : `the project's own ${type} listing no longer holds that uuid`;
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${callPath} was called for ${type} ${uuid}, and ${why}, so the rename cannot be `
        + `confirmed: nothing here says the ${type} exists, under the old name or the new one`,
      evidence,
    );
  }

  if (renamed) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `modify claimed success but the ${type} is still named ${String(actualName)}`,
      evidence,
    );
  }

  throw new ActionError(
    'NOT_SUPPORTED',
    `${callPath} answered ${describeHostAnswer(answer)} for ${type} ${uuid} — no error, no `
      + `rename: the project's own listing still names it ${String(actualName)}. The host has `
      + `the call (declared arity 2, called with the declaration's own (uuid, name) order) and `
      + `does not apply it on this build, so reporting \`renamed: false\` as a successful answer `
      + 'would be a silent no-op. Nothing was changed; there is no other editor call that '
      + 'renames this kind of document',
    evidence,
  );
};

/**
 * `sch.doc.save` — save the project.
 *
 * Needed because `sch_ManufactureData.getNetlistFile()` returns `undefined`
 * on a project that has never been saved (measured 2026-09-13: a freshly
 * created test project failed 3/3 exports while the saved golden project
 * worked). The draw flow saves before exporting. Explicit action, not a
 * side effect of a read — saving the user's project uninvited would be
 * exactly the kind of surprise this bridge avoids.
 */
/** A host answer, printed short enough for an error message. */
function answerText(value: unknown): string {
  if (value === null) return 'null';
  if (value === undefined) return 'undefined';
  if (Array.isArray(value)) return `array(${value.length})`;
  if (typeof value === 'object') {
    try {
      return `object ${JSON.stringify(value).slice(0, 120)}`;
    } catch {
      return 'object';
    }
  }
  if (typeof value === 'string') return `string ${JSON.stringify(value.slice(0, 120))}`;
  return `${typeof value} ${String(value)}`;
}

/** A truthy/falsy flag read from a project-info box, or `null` when it is not one. */
function flagOf(value: unknown): boolean | null {
  if (typeof value === 'boolean') return value;
  if (value === 0 || value === '0' || value === 'false') return false;
  if (value === 1 || value === '1' || value === 'true') return true;
  return null;
}

/** What the project itself says about being saved; `'unavailable'` when it says nothing. */
type ProjectSaveState = 'unavailable' | {
  available: true;
  saved: boolean | null;
  dirty: boolean | null;
};

/**
 * The project's own saved/dirty bit, the only second opinion the host offers.
 *
 * `dmt_Project.getCurrentProjectInfo` is the documented box and its fields are
 * plain properties, not `getState_*` (see `plainGet`). Every failure is
 * `'unavailable'`, never an assumed `false`: a host that does not carry the
 * field has not told us the project is dirty. This is exactly the 572B-3
 * lesson in miniature — a read that did not happen is not a negative.
 */
async function projectSaveState(eda: Eda): Promise<ProjectSaveState> {
  const nsRead = readMember(eda, 'dmt_Project');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') return 'unavailable';
  const getRead = readMember(ns, 'getCurrentProjectInfo');
  if (typeof getRead.value !== 'function') return 'unavailable';
  let info: any;
  try {
    info = await settle(getRead.value.call(ns));
  } catch {
    return 'unavailable';
  }
  if (!info || typeof info !== 'object') return 'unavailable';
  let saved: boolean | null = null;
  let dirty: boolean | null = null;
  try {
    saved = flagOf(plainGet(info, 'saved', 'isSaved'));
    dirty = flagOf(plainGet(info, 'dirty', 'isDirty', 'modified', 'hasUnsavedChanges'));
  } catch {
    return 'unavailable';
  }
  if (saved === null && dirty === null) return 'unavailable';
  return { available: true, saved, dirty };
}

export const schDocSave: ActionHandler = async (_params, eda) => {
  // 572B-3: this was the only write whose success was a bare truthiness test —
  // `{}` and `'ok'` both read as "saved". A save is a claim about the *project*,
  // so only a strict `true` counts as the host saying so, a strict `false` is a
  // refusal, and anything else is `'unknown'` (never silently promoted to saved).
  let answer: unknown;
  let threw = '';
  try {
    answer = await settle(requireFn(eda, 'sch_Document.save')());
  } catch (error) {
    threw = String((error as Error)?.message ?? error);
  }
  const stateReadback = await projectSaveState(eda);

  if (threw) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `sch_Document.save() threw (${threw}) — the project is not known to be saved`,
      { saved: 'unknown', hostAnswer: null, stateReadback },
    );
  }
  if (answer === false) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'sch_Document.save() returned false — the project may need a manual save',
      { saved: false, hostAnswer: false, stateReadback },
    );
  }
  if (answer === true) {
    return {
      saved: true,
      // `saved` is still the host's own word, as it always was. `savedVerified`
      // is the stronger claim and it needs the project box to agree.
      savedVerified: stateReadback !== 'unavailable'
        && (stateReadback.dirty === false || stateReadback.saved === true),
      hostAnswer: true,
      stateReadback,
    };
  }
  if (answer) {
    return {
      saved: 'unknown',
      savedVerified: false,
      hostAnswer: answerText(answer),
      stateReadback,
      basis: 'sch_Document.save() did not answer a boolean, so it never said "saved" in a '
        + 'wording this bridge can read; whether the project persisted is UNKNOWN',
    };
  }
  throw new ActionError(
    'CONNECTOR_ERROR',
    `sch_Document.save() answered ${answerText(answer)} — a falsy non-boolean is not a save`,
    { saved: 'unknown', hostAnswer: answerText(answer), stateReadback },
  );
};

/**
 * How long `sch_PrimitiveComponent.create` gets before it is declared hung.
 *
 * Generous on purpose: the *first* placement against a library that has not
 * been touched this session resolves and indexes the library, and on the
 * measured host that took longer than the old 8 s net-label bound (the probe
 * page shows a first-call timeout that still landed). 30 s is long enough for
 * a cold library and short enough that a genuinely hung call cannot occupy
 * the action slot — the daemon's own budget for this action is 60 s.
 */
const PLACE_COMPONENT_TIMEOUT_MS = 30_000;

/**
 * Components of the current page near ``(x, y)``, with their designators.
 *
 * The readback half of the "timed out but landed" defence: when `create` does
 * not settle, the *only* honest answer is "did something appear where I asked".
 * A tolerance rather than an exact match, because the editor is free to snap a
 * placement to its own lattice before storing it.
 */
async function componentsNear(
  eda: Eda, x: number, y: number, tolerance = 30,
): Promise<Array<{ primitiveId: string; designator: string }>> {
  const getAll = (eda as any)?.sch_PrimitiveComponent?.getAll;
  if (typeof getAll !== 'function') return [];
  let items: any[] = [];
  try {
    items = (await settle(getAll.call((eda as any).sch_PrimitiveComponent))) ?? [];
  } catch {
    return [];
  }
  const out: Array<{ primitiveId: string; designator: string }> = [];
  for (const item of items) {
    const cx = await getState(item, 'X');
    const cy = await getState(item, 'Y');
    if (typeof cx !== 'number' || typeof cy !== 'number') continue;
    if (Math.abs(cx - x) > tolerance || Math.abs(cy - y) > tolerance) continue;
    const id = await getState(item, 'PrimitiveId');
    const designator = await getState(item, 'Designator');
    out.push({
      primitiveId: id == null ? '' : String(id),
      designator: designator == null ? '' : String(designator),
    });
  }
  return out;
}

/** A library device resolved for a placement, and which rung of the ladder found it. */
type ResolvedDevice = {
  device: { uuid: string; libraryUuid: string; name: string };
  resolvedBy: string;
};

/**
 * Resolve the library device a placement names: explicit uuid pair, LCSC part
 * number, keyword search — in that order.
 *
 * Moved out of `sch.place_component` verbatim (R1-1) so `pcb.place_component`
 * walks the **same** ladder: two placement actions that could resolve one
 * request to two different parts would put a different footprint on the board
 * than the symbol on the page. The search match is *reported* (`resolvedBy`,
 * device name) rather than trusted, and every miss names the rung that missed.
 */
async function resolvePlacementDevice(
  params: Record<string, unknown>,
  eda: Eda,
  action: string,
): Promise<ResolvedDevice> {
  const deviceLib = namespaceOf(eda, 'lib_Device');
  let device: { uuid: string; libraryUuid: string; name: string } | undefined;
  let resolvedBy = '';

  if (typeof params.deviceUuid === 'string' && params.deviceUuid) {
    const libraryUuid = typeof params.libraryUuid === 'string' ? params.libraryUuid : undefined;
    const item: any = await settle(
      requireFn(eda, 'lib_Device.get')(params.deviceUuid, libraryUuid),
    );
    if (item) {
      const uuid = await getState(item, 'Uuid');
      const library = await getState(item, 'LibraryUuid');
      const nm = await getState(item, 'Name');
      device = {
        uuid: String(uuid ?? params.deviceUuid),
        libraryUuid: String(library ?? libraryUuid ?? ''),
        name: String(nm ?? ''),
      };
      resolvedBy = 'uuid';
    }
    if (!device) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `device ${params.deviceUuid} not found in the library`,
        { deviceUuid: params.deviceUuid },
      );
    }
  }

  if (!device && typeof params.lcsc === 'string' && params.lcsc) {
    const matches: any[] = (await settle(
      deviceLib.getByLcscIds.call(deviceLib, [params.lcsc]),
    )) ?? [];
    const item = matches[0];
    if (item) {
      device = {
        uuid: String(item.uuid ?? ''),
        libraryUuid: String(item.libraryUuid ?? ''),
        name: String(item.name ?? ''),
      };
      resolvedBy = 'lcsc';
    } else {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `LCSC ${params.lcsc} matched no library device`,
        { lcsc: params.lcsc },
      );
    }
  }

  if (!device && typeof params.keyword === 'string' && params.keyword) {
    const matches: any[] = (await settle(
      deviceLib.search.call(deviceLib, params.keyword),
    )) ?? [];
    const item = matches[0];
    if (item) {
      device = {
        uuid: String(item.uuid ?? ''),
        libraryUuid: String(item.libraryUuid ?? ''),
        name: String(item.name ?? ''),
      };
      resolvedBy = 'keyword';
    } else {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `keyword ${JSON.stringify(params.keyword)} matched no library device`,
        { keyword: params.keyword },
      );
    }
  }

  if (!device) {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} needs one of lcsc / deviceUuid+libraryUuid / keyword`,
    );
  }
  if (!device.uuid || !device.libraryUuid) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `resolved device is missing uuids: ${JSON.stringify(device)}`,
      { device },
    );
  }
  return { device, resolvedBy };
}

/**
 * `sch.place_component` — place a library device and name its designator.
 *
 * Resolution order: explicit uuid pair, LCSC part number, keyword search.
 * The search match is *reported* (`resolvedBy`, device name) rather than
 * trusted — a wrong-library hit is exactly the "replaced for library reasons"
 * the acceptance report must list. After `create`, the designator is set on
 * the returned primitive and `done()` commits it; a refused designator is an
 * error, not a warning, because a renamed placement breaks the netlist diff.
 *
 * Since 006b revision 3 the call is **timeout-bounded and self-reporting**,
 * because the measured host timed out on the *first* placement of a session
 * and placed the part anyway — which silently stacked two parts on one spot.
 * On a miss the handler reads the page back and says whether anything landed
 * near the requested point, and the error tells the caller **not to retry**
 * blindly. `timeoutMs` overrides the 30 s default (clamped 200..60000).
 */
export const schPlaceComponent: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const rotation = Number.isFinite(Number(params.rotation)) ? Number(params.rotation) : 0;
  const mirror = params.mirror === true;
  const designator = typeof params.designator === 'string' ? params.designator.trim() : '';
  const timeoutMs = Number.isFinite(Number(params.timeoutMs))
    ? Math.min(Math.max(Number(params.timeoutMs), 200), 60_000)
    : PLACE_COMPONENT_TIMEOUT_MS;

  const { device, resolvedBy } = await resolvePlacementDevice(params, eda, 'sch.place_component');

  let created: any;
  let failure = '';
  const started = Date.now();
  try {
    created = await withTimeout(
      settle(
        requireFn(eda, 'sch_PrimitiveComponent.create')(
          { libraryType: 'Device', libraryUuid: device.libraryUuid, uuid: device.uuid },
          x,
          y,
          undefined,
          rotation,
          mirror,
          true,
          true,
        ),
      ),
      timeoutMs,
      'sch_PrimitiveComponent.create',
    );
  } catch (error) {
    failure = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  }
  const elapsedMs = Date.now() - started;

  if (!created) {
    // The measured trap: the first placement of a session resolved the library
    // for longer than the deadline *and still landed*, so a blind retry stacked
    // two parts on one spot. Read the page back and answer the only question
    // that matters — did anything appear where we asked?
    const near = await componentsNear(eda, x, y);
    const landedAnyway = near.length > 0;
    throw new ActionError(
      'TIMEOUT',
      `sch_PrimitiveComponent.create did not settle within ${timeoutMs} ms `
        + `(elapsed ${elapsedMs} ms; ${failure || 'no value returned'}); readback: `
        + (landedAnyway
          ? `${near.length} component(s) ARE present near (${x},${y}) `
            + `[${near.map((c) => c.designator || c.primitiveId).join(', ')}] — `
            + 'at least one placement landed, do NOT retry'
          : `nothing appeared near (${x},${y}) — the placement is unusable`),
      {
        device,
        x,
        y,
        elapsedMs,
        timeoutMs,
        landedAnyway,
        landedCount: near.length,
        near,
      },
    );
  }

  if (designator) {
    // The documented way to name a part is `modify(primitiveId, { designator })`.
    // The alternative — `setState_Designator` on the created object followed by
    // `done()` — was measured silently doing nothing (2026-09-13: every part on
    // a freshly drawn page kept an auto-assigned designator, verified through
    // the editor's own netlist). `modify` returns the updated primitive, and a
    // falsy result is an error: an unnamed part breaks the per-pin diff.
    const primitiveId = await getState(created, 'PrimitiveId');
    const modified: any = await settle(
      requireFn(eda, 'sch_PrimitiveComponent.modify')(
        primitiveId == null ? created : String(primitiveId),
        { designator },
      ),
    );
    if (!modified) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `modify(designator='${designator}') was refused — the part would keep an auto-assigned designator`,
        { designator, primitiveId: primitiveId == null ? null : String(primitiveId) },
      );
    }
  }

  const uuid = await getState(created, 'PrimitiveId');
  return {
    uuid: uuid == null ? null : String(uuid),
    device,
    resolvedBy,
    elapsedMs,
  };
};

/** The two copper sides a component can sit on, as the wire spells them and as the host numbers them. */
const PCB_COMPONENT_LAYERS: Record<string, number> = { top: 1, bottom: 2 };

/**
 * Every component id on the focused board, or `null` when the board cannot be
 * enumerated. A `null` is reported as "unknown" by the caller — never as "no
 * new component appeared", which would be a reading nobody took.
 *
 * `getAllPrimitiveId(layer?, primitiveLock?)` takes the copper side as its
 * first argument, but the type package (§ `IPCB_PrimitiveComponentAPI`,
 * EDA 3.2.186) spells the signature and says **nothing** about what the
 * *unfiltered* call covers. A read that assumed "no argument means both sides"
 * would miss a part placed on `bottom` and report it as "nothing landed" — the
 * one answer this readback must never invent (PR #78 review, LOW 1). So the
 * board is enumerated once per declared component layer (top 1 / bottom 2) and
 * the id sets are unioned; the unfiltered call is unioned in as well, because
 * its coverage is unverified in *either* direction and a union can only add
 * ids, never drop one — so this is never weaker than the layer-blind read it
 * replaces, whatever a given host does with the argument.
 *
 * A side that throws or answers a non-array contributes nothing; only when no
 * call answers at all is the whole reading `null` (unknown).
 */
async function pcbComponentIds(eda: Eda): Promise<Set<string> | null> {
  let getAll: (...args: unknown[]) => unknown;
  try {
    getAll = requireFn(eda, 'pcb_PrimitiveComponent.getAllPrimitiveId');
  } catch {
    return null;
  }
  let answered = false;
  const ids = new Set<string>();
  for (const layer of [undefined, ...Object.values(PCB_COMPONENT_LAYERS)]) {
    try {
      const got = await settle(getAll(layer));
      if (!Array.isArray(got)) continue;
      answered = true;
      for (const id of got) ids.add(String(id));
    } catch {
      // This reading missed. Another side may still answer, and only a host
      // that refuses every one of them turns the diff into "unknown".
    }
  }
  return answered ? ids : null;
}

/** A `getState_*` reading as a plain scalar, or `null` when the host gave none. */
async function scalarState(obj: any, name: string): Promise<string | number | boolean | null> {
  const value = await getState(obj, name);
  return isScalar(value) ? value : null;
}

/**
 * `pcb.place_component` — put a library device's footprint on the focused PCB (R1-1).
 *
 * The gap it closes: the bridge could read a board (`pcb.readback`,
 * `pcb.geometry`) and move or delete what was on it, but never put anything
 * there — so a live check that needs an object on the board (172's measured
 * silk width) had nothing to measure on the empty test board, and a PCB-side
 * draw flow had nowhere to start.
 *
 * Host call: `pcb_PrimitiveComponent.create(component, layer, x, y, rotation,
 * primitiveLock)`, declared `@beta` in the type package. Declared is not
 * implemented (`sch_ManufactureData.getPngFile` taught that): whether the
 * calibrated host carries it is a live reading kept in `outputs/R1/`, not an
 * assumption made here, and a host without it answers `NOT_IMPLEMENTED` by name.
 *
 * Where it deliberately differs from `sch.place_component`:
 *
 * - **`pageUuid` is required**, and must be the focused PCB (`guardPcb`, the
 *   guard `pcb.delete_primitives` / `pcb.modify_primitive` already use). The
 *   host places onto whatever board is in front; an unguarded PCB write is the
 *   one shape this action never has.
 * - The device goes to the host as the bare `{libraryUuid, uuid}` pair — the
 *   declaration's first union member — so the host picks the device's own
 *   footprint. The schematic call's `libraryType: 'Device'` spelling is not
 *   carried over: it was measured for `sch_PrimitiveComponent`, not here.
 * - A miss is told apart — the host timed out (`TIMEOUT`), threw, or answered
 *   nothing (`CONNECTOR_ERROR`) — and every miss reads back whether a component
 *   **appeared on the board** by diffing the board's component ids from before
 *   the call with after it, per copper side rather than with the layer-blind
 *   call (see `pcbComponentIds`). Proximity, the schematic action's test, would
 *   count a part that was already sitting near the point as a landing. The
 *   readback runs immediately after the call ends, so a **timeout** is reported
 *   as "may have landed" with `landedAnyway: null` — 006b measured a placement
 *   that committed after its deadline, so "the diff saw nothing" is not "nothing
 *   landed".
 * - `primitiveLock` is always `false`: a placement should not leave behind a
 *   part the user has to unlock before moving it.
 * - No `designator`: the host assigns one. This action places; it does not
 *   rename.
 *
 * Coordinates are canvas units (mil on a PCB). The answer echoes what was
 * asked (`requested`) next to what the returned primitive reports (`placed`,
 * fields `null` when the host does not say) and the board-level diff
 * (`appeared`, `null` when the board could not be enumerated), so a caller can
 * check the placement without trusting it.
 */
export const pcbPlaceComponent: ActionHandler = async (params, eda) => {
  const pageUuid = typeof params.pageUuid === 'string' ? params.pageUuid.trim() : '';
  if (!pageUuid) {
    throw new ActionError(
      'BAD_REQUEST',
      'pcb.place_component needs params.pageUuid — the uuid of the PCB it may write to '
        + '(doc.list lists it). The host places onto whatever board is focused, so this '
        + 'write is never unguarded',
    );
  }
  await guardPcb(eda, pageUuid);
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const rotation = params.rotation === undefined ? 0 : Number(params.rotation);
  if (!Number.isFinite(rotation)) {
    throw new ActionError('BAD_REQUEST', 'params.rotation must be a finite number of degrees');
  }
  const layerName = params.layer === undefined
    ? 'top'
    : String(params.layer).trim().toLowerCase();
  const layer = PCB_COMPONENT_LAYERS[layerName];
  if (layer === undefined) {
    throw new ActionError(
      'BAD_REQUEST',
      `params.layer must be 'top' or 'bottom' (got ${JSON.stringify(params.layer)})`,
    );
  }
  const timeoutMs = Number.isFinite(Number(params.timeoutMs))
    ? Math.min(Math.max(Number(params.timeoutMs), 200), 60_000)
    : PLACE_COMPONENT_TIMEOUT_MS;

  const { device, resolvedBy } = await resolvePlacementDevice(params, eda, 'pcb.place_component');
  const create = requireFn(eda, 'pcb_PrimitiveComponent.create');
  const requested = { x, y, rotation, layer: layerName };

  const before = await pcbComponentIds(eda);
  let created: any;
  let failure: { code: 'TIMEOUT' | 'CONNECTOR_ERROR'; what: string } | null = null;
  const started = Date.now();
  try {
    created = await raceHostCall(
      settle(create({ libraryUuid: device.libraryUuid, uuid: device.uuid }, layer, x, y, rotation, false)),
      'pcb_PrimitiveComponent.create',
      timeoutMs,
    );
    if (!created) failure = { code: 'CONNECTOR_ERROR', what: `answered ${String(created)}` };
  } catch (error) {
    failure = isActionError(error) && error.code === 'TIMEOUT'
      ? { code: 'TIMEOUT', what: `did not settle within ${timeoutMs} ms` }
      : { code: 'CONNECTOR_ERROR', what: `threw: ${String((error as Error)?.message ?? error)}` };
  }
  const elapsedMs = Date.now() - started;
  const after = before === null ? null : await pcbComponentIds(eda);
  const appeared = before !== null && after !== null
    ? [...after].filter((id) => !before.has(id))
    : null;

  if (failure) {
    // The diff is a reading taken *now*, and how strong a statement that is
    // depends on how the call ended. A timeout is the weak case, and it is the
    // one the host taught us about: 006b measured a placement that outran its
    // deadline and committed *afterwards*. So a timeout answers "may have
    // landed", never "nothing landed" (016 §4 protection 4: a timeout is
    // unknown — read the page back, never retry) — and its `landedAnyway` is
    // `null`, because "this read saw none" is a different claim from "none
    // landed". A host that *threw* or answered nothing gave a definite answer,
    // so there `false` still reads as "nothing landed".
    const readback = appeared === null
      ? "the board's component ids could not be read before and after the call, so whether "
        + 'anything landed is UNKNOWN — look at the board before retrying'
      : appeared.length
        ? `${appeared.length} new component(s) DID appear on the board [${appeared.join(', ')}] — `
          + 'at least one placement landed, do NOT retry'
        : failure.code === 'TIMEOUT'
          ? 'no new component was on the board in this readback — but the call outran its '
            + 'deadline, so the placement *may* have landed after it. This says the part was '
            + 'not there when the read ran, not that it never landed; read the board again '
            + 'before deciding, and do NOT retry blind'
          : 'no new component appeared on the board — nothing landed';
    throw new ActionError(
      failure.code,
      `pcb_PrimitiveComponent.create ${failure.what} (elapsed ${elapsedMs} ms); readback: ${readback}`,
      {
        device,
        requested,
        elapsedMs,
        timeoutMs,
        landedAnyway: appeared === null || (failure.code === 'TIMEOUT' && appeared.length === 0)
          ? null
          : appeared.length > 0,
        appeared,
      },
    );
  }

  const uuid = await getState(created, 'PrimitiveId');
  return {
    uuid: uuid == null ? null : String(uuid),
    device,
    resolvedBy,
    requested,
    placed: {
      x: await scalarState(created, 'X'),
      y: await scalarState(created, 'Y'),
      rotation: await scalarState(created, 'Rotation'),
      layer: await scalarState(created, 'Layer'),
      designator: await scalarState(created, 'Designator'),
    },
    appeared,
    elapsedMs,
  };
};

/**
 * `export.render` — the document rendered to an image, as base64.
 *
 * This is the **acceptance image** (task 006b revision 4): a *document*
 * render, not a viewport capture, so it cannot come back as a cached frame.
 * The reference implementation measured `getCurrentRenderedAreaImage`
 * returning byte-identical images across different board states, and we
 * observed the same on our own host — `export.screenshot` stays available as
 * a diagnostic but is never evidence.
 *
 * The API is `sch_ManufactureData.getExportDocumentFile(fileName, fileType,
 * typeParams, object)` — ported 2026-09-18 from the reference project's
 * working export handler (`easyeda-agent_RE`, its issue #166), which verified
 * it live on this host. It replaced `getPngFile`, which the type package
 * declares (added v3.2.183) but the 3.2.186 runtime does not expose.
 *
 * ⚠️ The `object` literals below are the ones the editor ACTUALLY accepts,
 * read out of the shipped `sch-main.js` by the reference authors — the
 * `.d.ts` values (`'All Schematic' | 'Current Schematic' | 'Current
 * Schematic Page'`) are WRONG. Passing a declared-but-wrong literal does not
 * throw: an internal TypeError is never caught by the platform, so the
 * awaited promise neither resolves nor rejects and the editor shows a stuck
 * 1% progress toast forever (live-verified by the reference: two hung
 * sessions, 90 s+, only a bare `Uncaught (in promise)` in the console).
 * DO NOT "fix" these strings to match the .d.ts. The timeout guard exists
 * for exactly this failure shape.
 */
const EXPORT_RENDER_SCOPES: Record<string, string> = {
  page: 'Current Page',
  selection: 'Current Page Selected Items',
  project: 'Project',
};

const EXPORT_RENDER_FORMATS: Record<string, { fileType: string; ext: string; mime: string }> = {
  png: { fileType: 'PNG', ext: 'png', mime: 'image/png' },
  svg: { fileType: 'SVG', ext: 'svg', mime: 'image/svg+xml' },
  pdf: { fileType: 'PDF', ext: 'pdf', mime: 'application/pdf' },
};

/**
 * Upper bound for one export. A correct call answers in well under a second;
 * anything near this means the platform swallowed the request (see the trap
 * above), and the action slot must not be held hostage by a promise that
 * will never settle.
 */
const EXPORT_RENDER_TIMEOUT_MS = 30_000;

/** Bounds for `params.timeoutMs`, in the same shape `sch.place_netlabel` uses. */
const EXPORT_RENDER_TIMEOUT_MIN_MS = 1_000;
const EXPORT_RENDER_TIMEOUT_MAX_MS = 60_000;

/**
 * How long after the export settles before the progress toast is torn down (032).
 *
 * Late on purpose: the platform runs its own teardown right after the promise
 * resolves, and a bar destroyed underneath that is how a toast reappears. 400 ms
 * is the delay upstream `easyeda-agent` uses for the same symptom.
 */
const EXPORT_TEARDOWN_DELAY_MS = 400;

/** The two teardown calls, in the order upstream makes them. */
const EXPORT_TEARDOWN_METHODS = ['destroyProgressBar', 'destroyLoading'] as const;

/**
 * Retire the export's progress toast, best-effort and late (032, issue #5).
 *
 * Measured by xianyuyijinban on 3.2.149 (2026-09-24): the export **succeeds** — 664172 bytes
 * on disk, no fallback triggered — and the editor still sits at "99%" until a
 * human closes the bar. So this is neither a timeout symptom nor a failure
 * symptom: the ManufactureData export pipeline delivers its file without
 * retiring the progress bar it opened, on both outcomes. That is why the
 * teardown lives in the caller's `finally`, not in an error path.
 *
 * `sys_LoadingAndProgressBar.destroyProgressBar()` / `destroyLoading()` are
 * `@public`, idempotent and safe with no bar on screen (upstream's live note:
 * `showProgressBar(99)` → `destroyProgressBar()` clears it). Every step here is
 * optional anyway — an older host without the namespace, or a destroy that
 * throws, must leave the export's own outcome exactly as it was, because this is
 * cosmetics with a real cost when missing, never a reason to fail a good export.
 */
function scheduleExportTeardown(eda: Eda): void {
  setTimeout(() => {
    const bar = readMember(eda, 'sys_LoadingAndProgressBar').value;
    if (!bar || typeof bar !== 'object') return;
    for (const name of EXPORT_TEARDOWN_METHODS) {
      const fn = readMember(bar, name).value;
      if (typeof fn !== 'function') continue;
      try {
        fn.call(bar);
      } catch {
        // Best-effort: a host that refuses the teardown keeps its own toast, and
        // shouting about it here would turn a cosmetic miss into a failed action.
      }
    }
  }, EXPORT_TEARDOWN_DELAY_MS);
}

/**
 * The deadline one `export.render` call runs under: `params.timeoutMs` clamped
 * into `[1 s, 60 s]`, or {@link EXPORT_RENDER_TIMEOUT_MS} when the caller did
 * not ask. Clamped rather than trusted, for the reason the net-label probe
 * clamps its own: a caller must not be able to switch the bound off (a promise
 * that never settles would hold the action slot forever).
 *
 * Exported because it is the *decision* a test cares about — pinning "absent →
 * 30 s" by waiting 30 s would be a slow test of a fast rule.
 */
/**
 * Activate the page an export is about (033, issue #5 毛病 A).
 *
 * Measured by xianyuyijinban on 3.2.149 + 0.4.21, a controlled comparison in one window on
 * one page four minutes apart: the same `export.render` call that had hung for
 * 30 s **succeeded in ~2 s** once the page had been `doc.open`ed
 * (`activated: true`), and a page that had never been opened hung on
 * `format=png` **and** on `format=svg`. So the variable is *activation*, not the
 * file type — the "PNG hangs while SVG answers" reading of the first
 * measurements rested on a single sample (that page had been opened by a checkup
 * minutes earlier).
 *
 * Every historical observation fits that: `boardwise checkup` never failed,
 * because its canvas stage opens each page before rendering it, and every bare
 * `bridge call export.render` hung, because nothing had focused the page. H1
 * ("it must be the active document") and H2 ("it must have been activated at
 * least once") are not separated — activating right before the export satisfies
 * both, which is why this does not try to.
 *
 * "The active document" is resolved through the same reader `doc.list` uses
 * (including the host's placeholder-uuid handling), so the phrase cannot mean two
 * different things in one connector.
 */
async function activateExportPage(eda: Eda, params: Record<string, unknown>): Promise<string> {
  const asked = typeof params?.pageUuid === 'string' ? params.pageUuid.trim() : '';
  let uuid = asked;
  if (!uuid) {
    const problems: string[] = [];
    const active = await activeDocument(eda, problems);
    uuid = active?.uuid ?? '';
    if (!uuid) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        'export.render scope=page could not resolve a page to export: no params.pageUuid was '
          + 'given and the editor reports no active document'
          + (problems.length ? ` (${problems.join('; ')})` : '')
          + ' — pass params.pageUuid (doc.list names them) or open a page first',
        { pageUuid: null, problems },
      );
    }
  }

  // **The whole of `doc.open`**, not just its first step (034). 033 called
  // `openDocument` and stopped there, and xianyuyijinban's 149 acceptance failed on exactly
  // that: on a freshly loaded window a bare `export.render` still timed out twice
  // with 0.4.22 installed, while the same call right after `doc.open` succeeded in
  // 2 s. `openDocument` **opens a tab**; whether that takes input focus is the
  // host's business — `activateDocument(tabId)` is what brings the document to the
  // front, and its argument is the **tab id**, not the uuid.
  //
  // This calls the `doc.open` handler itself rather than repeating its three steps
  // (open → activate → read back), so the two can never drift into "the export
  // activates a page slightly differently from `doc.open`". The handler's own
  // no-tab-id diagnosis propagates unchanged.
  const opened = (await docOpen({ uuid }, eda)) as {
    tabId?: string;
    activated?: boolean;
    activateProblem?: string;
    document?: { matchesRequest?: boolean } | { error?: string };
  };

  // Strict, and deliberately not best-effort: on 3.2.149 a page that is not the
  // active document hangs the export until the caller gives up, so a half-
  // activated page is not something to export from — "try anyway" costs the whole
  // timeout and returns nothing. `doc.open` itself reports `activated: false` and
  // carries on (focus is its caller's business); here it is a refusal.
  const activated = opened?.activated === true;
  const matches = (opened?.document as { matchesRequest?: boolean } | undefined)?.matchesRequest === true;
  if (!activated || !matches) {
    const readback = opened?.document as
      | { matchesRequest?: boolean; error?: string }
      | undefined;
    throw new ActionError(
      'CONNECTOR_ERROR',
      `export.render could not make page ${uuid} the active document: `
        + `activateDocument said ${activated ? 'true' : 'false'}, the editor reports `
        + (readback?.error
          ? `an unreadable active document (${readback.error})`
          : `matchesRequest=${String(readback?.matchesRequest)}`)
        + (opened?.activateProblem ? ` — ${opened.activateProblem}` : '')
        + '. The export was NOT attempted: on 3.2.149 an export of a page that is not the active '
        + 'document hangs until the caller gives up (issue #5).',
      {
        uuid,
        tabId: opened?.tabId ?? null,
        activated,
        activeDocument: readback ?? null,
        ...(opened?.activateProblem ? { activateProblem: opened.activateProblem } : {}),
      },
    );
  }
  return uuid;
}

export function exportRenderTimeoutMs(params: Record<string, unknown> | undefined): number {
  const asked = Number(params?.timeoutMs);
  if (!Number.isFinite(asked)) return EXPORT_RENDER_TIMEOUT_MS;
  return Math.min(Math.max(asked, EXPORT_RENDER_TIMEOUT_MIN_MS), EXPORT_RENDER_TIMEOUT_MAX_MS);
}

/**
 * The 8 bytes every PNG starts with (`\x89PNG\r\n\x1a\n`).
 *
 * **Why this exists at all (#87②).** The PCB channel is a *viewport* capture,
 * and the host's `Blob.type` is a claim, not a reading: on the 4.1.93 editor the
 * probe (087f) got real PNGs, but a mis-typed blob, an empty one, or a JSON
 * error page dressed as an image would all arrive looking successful. The
 * signature is the only part of the answer this code can check without decoding
 * the picture, so it is checked — and the bytes it saw are named when it fails.
 */
const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a] as const;

function pngSignatureMatches(bytes: Uint8Array): boolean {
  if (bytes.length < PNG_SIGNATURE.length) return false;
  return PNG_SIGNATURE.every((expected, index) => bytes[index] === expected);
}

/**
 * Which document an `export.render` is about, and of which kind.
 *
 * **Why the action has to ask before it exports anything (#87②).** Since
 * `exportRender` was written it has had exactly one backend:
 * `sch_ManufactureData.getExportDocumentFile` — a *schematic* document export.
 * Called with a PCB as the active document it does not fail: on EDA 4.1.93 it
 * hangs until the caller gives up (measured 2026-11-16, `engines/liveevidence`
 * recorded the 60 s timeout and stopped using the channel for PCBs). So the
 * kind of the target decides which backend answers, and the answer has to come
 * from a *reading*, never from a guess:
 *
 * - `pageUuid` given → its row in `doc.list` (`collectDocumentRows`, the same
 *   builder `doc.list` itself uses, so the two cannot disagree about a uuid's
 *   type). A uuid the project does not list stays `'unknown'` — the active
 *   document says nothing about a page that is not it, and asking it would cost
 *   the schematic path an extra host read for an answer it cannot use.
 * - no `pageUuid` → the active document, through `activeDocument` — the same
 *   reader `doc.list` and `document.current` use.
 *
 * A kind that is neither PCB nor schematic (a symbol editor, the home tab, a
 * host that answered no type at all) stays `'unknown'`, and an unknown target
 * keeps the old path: this action has no evidence to route it anywhere else,
 * and the schematic path is the one that at least fails loudly.
 *
 * `resolvedFromActive` is what keeps the schematic path's host-call order
 * unchanged: when the target came from the active document, the uuid is handed
 * to `activateExportPage` as if the caller had passed it, so the export still
 * performs exactly one "which document is active" read.
 */
interface ExportTarget {
  kind: 'pcb' | 'sch' | 'unknown';
  /** The uuid the kind was read for; `''` when nothing could be resolved. */
  uuid: string;
  /** True when {@link ExportTarget.uuid} came from the active document. */
  resolvedFromActive: boolean;
}

async function exportTarget(eda: Eda, params: Record<string, unknown>): Promise<ExportTarget> {
  const asked = typeof params?.pageUuid === 'string' ? params.pageUuid.trim() : '';
  if (asked) {
    const rows = await collectDocumentRows(eda, [], null);
    const row = rows.find((candidate) => candidate.uuid === asked);
    if (!row) return { kind: 'unknown', uuid: '', resolvedFromActive: false };
    return { kind: row.type === 'pcb' ? 'pcb' : 'sch', uuid: asked, resolvedFromActive: false };
  }

  const active = await activeDocument(eda, []);
  if (!active) return { kind: 'unknown', uuid: '', resolvedFromActive: false };
  const kind = active.type === 'pcb'
    ? 'pcb'
    : (active.type === 'page' || active.type === 'schematic') ? 'sch' : 'unknown';
  return { kind, uuid: active.uuid, resolvedFromActive: true };
}

/**
 * `export.render` on a **confirmed PCB**: the editor's viewport, as a PNG.
 *
 * What this is, stated as narrowly as the evidence allows (087f, 2026-11-16 on
 * EDA 4.1.93): `dmt_EditorControl.getCurrentRenderedAreaImage` returned two
 * different, signature-correct PNGs for `test V4`'s PCB1 and PCB2, each matching
 * the board it was asked for after inspection — so the *viewport* channel is a
 * PCB image source, and the document-render channel
 * (`sch_ManufactureData.getExportDocumentFile`) is not, because it hangs.
 *
 * What this is **not**: a document render. A viewport capture is the canvas as
 * it stands at the moment of the call — the same API is why `export.screenshot`
 * is a diagnostic and never evidence (006b). So the answer carries
 * `channel: 'viewport'` and `evidenceGrade: 'viewport'`, and its `note` says
 * that freshness has to be checked before the picture is used as visual
 * evidence. It is also not an SVG/PDF source, not a selection render and not a
 * project archive: those four requests are refused *by name* here rather than
 * being handed to the schematic API that hangs on a PCB.
 *
 * The order below is the order the schematic path already uses (033/034) and it
 * is deliberate: activate and **confirm** the target first, then capture. A
 * capture of "whatever is in front" is exactly the wrong-board bug R1 exists
 * for, and on this host it costs nothing to rule out — the page has to be
 * activated anyway.
 */
async function exportPcbViewport(
  eda: Eda,
  params: Record<string, unknown>,
  target: { format: string; scope: string; pageUuid: string },
): Promise<unknown> {
  if (target.format !== 'png') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `export.render on a PCB target supports only format=png (got format=${target.format}): `
        + 'sch_ManufactureData.getExportDocumentFile has no PCB document member — on this host a '
        + 'PCB sent through it hangs until the caller gives up (#87②) — and the one measured PCB '
        + 'image channel, dmt_EditorControl.getCurrentRenderedAreaImage, answers a raster viewport '
        + 'PNG only. No export was attempted.',
      {
        path: 'sch_ManufactureData.getExportDocumentFile',
        target: 'pcb',
        format: target.format,
        supportedFormats: ['png'],
      },
    );
  }
  if (target.scope !== 'page') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `export.render on a PCB target supports only scope=page (got scope=${target.scope}): the `
        + 'viewport channel captures the active canvas and has no selection or whole-project form, '
        + 'and the document-render API is schematic-only (#87②). No export was attempted.',
      {
        path: 'sch_ManufactureData.getExportDocumentFile',
        target: 'pcb',
        scope: target.scope,
        supportedScopes: ['page'],
      },
    );
  }

  // 033/034, reused rather than reimplemented: doc.open's three steps, and a
  // refusal — not a best-effort attempt — when the page did not become the
  // active document. `activateExportPage` already demands `matchesRequest`; the
  // read below is what adds the *kind*, which is the whole question here.
  const activatedPageUuid = await activateExportPage(eda, { ...params, pageUuid: target.pageUuid });

  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  const confirmed = active !== null
    && active.source === DIRECT_DOCUMENT_SOURCE
    && active.uuid === activatedPageUuid
    && active.type === 'pcb';
  if (!confirmed) {
    // Deliberately a refusal: a capture taken now would be a picture of another
    // document's canvas, reported as this page's. On a real review that is worse
    // than no image at all.
    throw new ActionError(
      'CONNECTOR_ERROR',
      `export.render could not confirm PCB ${activatedPageUuid} as the active document: `
        + (active
          ? `the direct read says uuid=${active.uuid}, type=${active.type}, source=${active.source}`
          : 'the editor reports no active document after activating it')
        + '. No capture was taken — a viewport image of an unconfirmed document would be evidence '
        + 'about the wrong page'
        + (problems.length ? ` (${problems.join('; ')})` : ''),
      {
        target: 'pcb',
        pageUuid: activatedPageUuid,
        activeDocument: active ?? null,
        problems,
      },
    );
  }

  const control = namespaceOf(eda, 'dmt_EditorControl');
  const zoomToAll = control.zoomToAllPrimitives;
  if (typeof zoomToAll !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'dmt_EditorControl.zoomToAllPrimitives() is not available in this editor version, so a PCB '
        + 'viewport cannot be framed to the whole board (#87②)',
      { path: 'dmt_EditorControl.zoomToAllPrimitives', target: 'pcb' },
    );
  }
  const capture = control.getCurrentRenderedAreaImage;
  if (typeof capture !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'dmt_EditorControl.getCurrentRenderedAreaImage() is not available in this editor version — '
        + 'there is no other measured PCB image channel on this host (#87②)',
      { path: 'dmt_EditorControl.getCurrentRenderedAreaImage', target: 'pcb' },
    );
  }

  const timeoutMs = exportRenderTimeoutMs(params);
  // One deadline for zoom + capture, for the reason the schematic path has one:
  // a host that swallows the request answers neither success nor failure, and
  // the action slot must not be held hostage by a promise that never settles.
  // Note the argument: the type package declares `getCurrentRenderedAreaImage(
  // tabId?)` and the just-confirmed reading gives us one; an argument this host
  // dislikes is *dropped* rather than rejected (the 2026-09-18 trap), so passing
  // it is not the risk it looks like — and naming the tab is sharper than
  // "whatever is in front" if two tabs move during the call.
  const tabId = active.tabId;
  const blob = await new Promise<Blob>((resolve, reject) => {
    const timer = setTimeout(
      () =>
        reject(
          new ActionError(
            'TIMEOUT',
            `the PCB viewport capture did not settle within ${timeoutMs / 1000} s `
              + `(page ${activatedPageUuid}, format=png, scope=page). Nothing was returned: treat `
              + 'the picture as absent, not as an empty board. The measured PCB channel is '
              + 'dmt_EditorControl.getCurrentRenderedAreaImage after zoomToAllPrimitives; if this '
              + 'repeats, reload the document — do NOT fall back to '
              + 'sch_ManufactureData.getExportDocumentFile, which hangs on a PCB (#87②).',
            {
              path: 'dmt_EditorControl.getCurrentRenderedAreaImage',
              target: 'pcb',
              pageUuid: activatedPageUuid,
              format: 'png',
              scope: 'page',
              timeoutMs,
            },
          ),
        ),
      timeoutMs,
    );
    settle(zoomToAll.call(control))
      .then(() => settle(typeof tabId === 'string' && tabId ? capture.call(control, tabId) : capture.call(control)))
      .then(
        (value) => {
          clearTimeout(timer);
          resolve(value as Blob);
        },
        (error) => {
          clearTimeout(timer);
          reject(error);
        },
      );
  });

  if (!blob || typeof (blob as Blob).arrayBuffer !== 'function') {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the editor returned no image for PCB ${activatedPageUuid}; is a PCB open and focused?`,
      { target: 'pcb', pageUuid: activatedPageUuid },
    );
  }
  let buffer: Uint8Array;
  try {
    buffer = new Uint8Array(await blob.arrayBuffer());
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the PCB viewport image could not be read: ${String((error as Error)?.message ?? error)}`,
      { target: 'pcb', pageUuid: activatedPageUuid },
    );
  }
  if (buffer.byteLength === 0) {
    // Never "an empty board": zero bytes is the host saying nothing, and a board
    // with no primitives still renders a grid and a frame (087f's PCB2, 93840 B).
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the PCB viewport capture for ${activatedPageUuid} came back empty (0 bytes) — that is a `
        + 'missing capture, not an empty board',
      { target: 'pcb', pageUuid: activatedPageUuid, bytes: 0 },
    );
  }
  if (!pngSignatureMatches(buffer)) {
    const head = Array.from(buffer.subarray(0, PNG_SIGNATURE.length))
      .map((byte) => byte.toString(16).padStart(2, '0'))
      .join(' ');
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the PCB viewport capture for ${activatedPageUuid} is not a PNG: the first bytes are `
        + `[${head}] (blob.type said ${JSON.stringify(blob.type)}, which is a claim and not a `
        + `reading). ${buffer.byteLength} bytes were returned and are not passed on as an image`,
      {
        target: 'pcb',
        pageUuid: activatedPageUuid,
        bytes: buffer.byteLength,
        blobType: blob.type ?? null,
        signature: head,
        expectedSignature: Array.from(PNG_SIGNATURE)
          .map((byte) => byte.toString(16).padStart(2, '0'))
          .join(' '),
      },
    );
  }

  return {
    // The field names of the document path, so a caller's existing reader keeps
    // working; the two new fields are what tells it *which* channel answered.
    format: 'image/png',
    encoding: 'base64',
    bytes: buffer.byteLength,
    data: bytesToBase64(buffer),
    scope: 'page',
    channel: 'viewport',
    evidenceGrade: 'viewport',
    activatedPageUuid,
    activated: true,
    note:
      'PCB viewport capture (channel=viewport, evidenceGrade=viewport) — NOT a document render: '
      + 'it is the editor canvas as it stands right now, so confirm freshness (the page named in '
      + 'activatedPageUuid was activated immediately before this capture) before treating it as '
      + 'visual evidence. The document-render channel is schematic-only on this host and hangs on '
      + 'a PCB (#87②).',
  };
}

/**
 * `export.render`'s parameter vocabulary, in one place and in the order each
 * path needs it.
 *
 * Both backends ask the same two questions (`format`, `scope`), and both must
 * answer an unknown word with `BAD_REQUEST` — but *when* they ask differs, and
 * that is deliberate: the schematic path probes the host capability first (see
 * the frozen order at its call site), the PCB path has no host capability to
 * probe and asks immediately. One helper, called from two places, so the two
 * can never disagree about what `svg` means.
 */
function exportRenderRequest(params: Record<string, unknown> | undefined): {
  format: string;
  spec: { fileType: string; ext: string; mime: string };
  scope: string;
  objectLiteral: string;
} {
  const format = String(params?.format ?? 'png').toLowerCase();
  const spec = EXPORT_RENDER_FORMATS[format];
  if (!spec) {
    throw new ActionError(
      'BAD_REQUEST',
      `export.render needs params.format in ${Object.keys(EXPORT_RENDER_FORMATS).join(' | ')} (got ${JSON.stringify(params?.format)})`,
    );
  }
  const scope = String(params?.scope ?? 'page').toLowerCase();
  const objectLiteral = EXPORT_RENDER_SCOPES[scope];
  if (!objectLiteral) {
    throw new ActionError(
      'BAD_REQUEST',
      `export.render needs params.scope in ${Object.keys(EXPORT_RENDER_SCOPES).join(' | ')} (got ${JSON.stringify(params?.scope)})`,
    );
  }
  return { format, spec, scope, objectLiteral };
}

export const exportRender: ActionHandler = async (params, eda) => {
  // Which document this render is about decides the backend (#87②). A *confirmed*
  // PCB takes the viewport branch and never touches the schematic export; an
  // unknown target keeps the old path, because guessing a kind is how a render
  // lands on the wrong page.
  const target = await exportTarget(eda, params);
  if (target.kind === 'pcb') {
    // A PCB needs no `sch_ManufactureData` at all: its vocabulary check runs
    // here, after the branch is decided and before any host call.
    const pcbRequest = exportRenderRequest(params);
    return exportPcbViewport(eda, params, {
      format: pcbRequest.format,
      scope: pcbRequest.scope,
      pageUuid: target.uuid,
    });
  }

  // The schematic path keeps its **frozen order** (#87② review 2026-11-16): the
  // host capability probe comes first, then the caller's parameters, exactly as
  // before this batch. Hoisting the vocabulary checks above the probe looks
  // tidier and is still the wrong change — with both a bad `format` and a host
  // without `getExportDocumentFile`, the caller would start seeing
  // `BAD_REQUEST` where it has always seen `NOT_IMPLEMENTED`.
  const mfg = namespaceOf(eda, 'sch_ManufactureData');
  const getExportDocumentFile = mfg.getExportDocumentFile;
  if (typeof getExportDocumentFile !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'sch_ManufactureData.getExportDocumentFile() is not available on this editor build',
      { path: 'sch_ManufactureData.getExportDocumentFile' },
    );
  }

  const { format, spec, scope, objectLiteral } = exportRenderRequest(params);

  let ids: string[] = [];
  if (params?.ids !== undefined) {
    if (!Array.isArray(params.ids) || !params.ids.every((id) => typeof id === 'string')) {
      throw new ActionError('BAD_REQUEST', 'export.render params.ids must be a string[] of primitive ids');
    }
    ids = params.ids as string[];
  }
  if (scope === 'selection') {
    // A selection export with no ids would render whatever happens to be
    // selected — an empty image when nothing is, which reads as a successful
    // render of nothing. Demand the ids instead.
    if (ids.length === 0) {
      throw new ActionError(
        'BAD_REQUEST',
        'export.render with scope=selection needs params.ids (a non-empty string[] of primitive ids)',
      );
    }
    await settle(requireFn(eda, 'sch_SelectControl.doSelectPrimitives')(ids));
  }
  // 033: **activate the page before exporting it.** A page that has never been
  // the active document makes this host hang the export (png and svg alike),
  // measured on 3.2.149; `pageUuid` says which page when the active document is
  // not the one meant. `selection` and `project` are untouched: a selection
  // carries its own ids and a project export is a whole-project archive.
  //
  // #87②: when the target came from the active document, the resolved uuid is
  // handed over as if the caller had named it — the same value from the same
  // reader, so the export still performs exactly one "which document is active"
  // read and the host-call order of this path is unchanged.
  const activatedPageUuid = scope === 'page'
    ? await activateExportPage(eda, target.resolvedFromActive ? { ...params, pageUuid: target.uuid } : params)
    : '';

  const fileName = typeof params?.fileName === 'string' && params.fileName
    ? params.fileName
    : `render.${spec.ext}`;
  const typeParams = { theme: 'Default', lineWidth: 'Default' };
  const timeoutMs = exportRenderTimeoutMs(params);

  let file: any;
  try {
    file = await new Promise((resolve, reject) => {
      const timer = setTimeout(
        () =>
          reject(
            new ActionError(
              // The hypothesis order is the 033 correction: activation, not the
              // file type and not a dropped argument. The old text led with the
              // .d.ts trap (a real trap, but the wrong lead) and then claimed
              // "format=png timed out while format=svg answered" — a single
              // sample, refuted by a controlled comparison on 3.2.149.
              'TIMEOUT',
              `getExportDocumentFile did not settle within ${timeoutMs / 1000} s `
                + `(format=${format}, scope=${scope}). Leading hypothesis: **the page has never `
                + 'been activated** — measured on 3.2.149 (issue #5), where this same call hung '
                + 'until the target page was opened and then answered in ~2 s, on png and svg '
                + 'alike. Since 0.4.22 this action activates the page itself, so the remaining '
                + 'cases are: the active document was not the page you meant (pass '
                + 'params.pageUuid), or the editor is wedged for another reason — reload the '
                + 'document. Historical footnote, unrelated to this symptom: an argument the '
                + 'host dislikes is dropped without rejecting (the 2026-09-18 .d.ts trap). '
                + 'The export opens a progress toast the host does not retire by itself — this '
                + `action tears it down about ${EXPORT_TEARDOWN_DELAY_MS} ms after it answers, on `
                + 'every outcome.',
              { path: 'sch_ManufactureData.getExportDocumentFile', format, scope, timeoutMs },
            ),
          ),
        timeoutMs,
      );
      settle(getExportDocumentFile.call(mfg, fileName, spec.fileType, typeParams, objectLiteral)).then(
        (value) => {
          clearTimeout(timer);
          resolve(value);
        },
        (error) => {
          clearTimeout(timer);
          reject(error);
        },
      );
      });
  } finally {
    // **Both** outcomes go through here (032): on 3.2.149 a *successful* export
    // leaves the same stuck 99% toast as a timed-out one, because the toast
    // belongs to the export pipeline and nobody retires it. A rejected promise
    // reaches the finally too, which is the path that used to leave the 1% toast
    // hanging forever.
    scheduleExportTeardown(eda);
  }
  if (!file) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'the editor returned no render; is a document open, focused and saved?',
    );
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  // A multi-document answer (scope=project) can come back as an archive; the
  // caller is told rather than silently handed a zip named `.png`.
  const isZip = bytes.length > 1 && bytes[0] === 0x50 && bytes[1] === 0x4b;
  return {
    format: isZip ? 'zip' : (file.type || spec.mime),
    encoding: 'base64',
    bytes: bytes.byteLength,
    data: bytesToBase64(bytes),
    scope,
    // #87②: the discriminator a consumer needs, and the only addition to this
    // path — every other field is exactly what it was. A PCB answer says
    // `channel: 'viewport'` (plus its own `evidenceGrade`); this one is the
    // document render, which is the grade the acceptance image has always had.
    channel: 'document',
    // Which page was made active for this export (033): the caller named it, or
    // it was the active document. Reported so a reader can tell what was
    // exported without guessing from the file name.
    ...(activatedPageUuid
      // `activated: true` is the same receipt shape `doc.open` returns, and here
      // it is not a report but a consequence: a page that could not be activated
      // was refused before the export, never exported from (034).
      ? { activatedPageUuid, activated: true }
      : {}),
    note: isZip
      ? 'the editor returned an archive (multi-document export), not a single image'
      : '',
  };
};

/**
 * `sch.place_wire`'s retry budget — and why it is these two numbers.
 *
 * The editor rejects `sch_PrimitiveWire.create` **synchronously** while a
 * post-netlist lock window is open (measured 2026-09-18, host 3.2.186, pro-api
 * 0.3.18, connector 0.4.4): inside the window `create` throws `create failed!`
 * in 1-3 ms, while the *same* call with the *same* arguments succeeds before
 * the probe and again about five seconds after it. The audit timeline of the
 * run that found it (`~/.boardwise/audit/2026-09-18.jsonl`) reads
 * `place_component x3 OK -> doc.save 46ms -> netlist 4933ms -> place_wire x10
 * BAD (1-2ms each) -> place_power x3 OK`. The draw flow validates the page
 * *before* it wires, so every wire of a 10-run block met the window head-on;
 * the flags survived the same window by accident, each one spending 1.4-3.0 s
 * resolving a library glyph.
 *
 * A retry is the right answer for *this* failure because it is a rejection,
 * not a write that half-landed: the same arguments land a clean wire moments
 * later. Contrast `sch.place_netlabel` below, where the call can hang **and**
 * land, so a blind retry there would stack duplicate markers.
 *
 * The budget sits above the window the probe measured (closed before +5 s) and
 * well under the daemon's 30 s `ACTION_TIMEOUT`, so the connector's own answer
 * — not a daemon-side hang-up — is what reaches the caller.
 *
 * Only `sch.place_wire` is retried. Its siblings in the same family
 * (`place_netlabel` / `place_text` / `place_netport` / `place_power`) have
 * **not** been probed against the window, and a retry is only added to a write
 * that was *measured* to fail inside it — so they keep their current behaviour
 * until that audit is run. `place_power` is the one that survived the measured
 * run, but it did so by taking 1.4-3.0 s per flag, which is luck rather than
 * evidence.
 */
const WIRE_CREATE_RETRY_DELAY_MS = 500;
const WIRE_CREATE_RETRY_BUDGET_MS = 10_000;

/** The text a thrown value carries, whether it is an `Error` or a bare value. */
function errorText(error: unknown): string {
  if (error && typeof error === 'object' && 'message' in error) {
    return String((error as { message: unknown }).message);
  }
  return String(error);
}

/**
 * Is this the editor's synchronous `create failed!` rejection?
 *
 * Structural, on the message: the host throws a bare `Error` and its text is
 * the only thing it carries, so there is no `code` to test. The match is on the
 * *whole* message (trimmed, case-insensitive) — exactly the shape the probe
 * pinned — so a different failure that merely mentions the phrase is not
 * retried by accident; anything unrecognised reaches the caller unchanged.
 */
function isCreateRejection(error: unknown): boolean {
  return errorText(error).trim().toLowerCase() === 'create failed!';
}

/**
 * Call `attempt` until it survives {@link isCreateRejection}, or the budget runs out.
 *
 * Only that rejection is retried. A `BAD_REQUEST` about the parameters, or a
 * `NOT_IMPLEMENTED` for an API this editor version does not expose, is thrown
 * on the spot because no amount of waiting fixes it — which is also why the
 * caller resolves `requireFn` *outside* the loop: the point is to retry the
 * window, not the wiring.
 *
 * No attempt starts at or after the budget (`BUDGET - DELAY` is the last start
 * time), so one wire action occupies the daemon's action slot for ~10 s at
 * worst, and the total wall time stays under it plus a single host call. On
 * exhaustion the error carries the attempt count and the elapsed time, because
 * the bare `create failed!` it replaces says neither.
 */
async function withCreateRetry<T>(label: string, attempt: () => T | Promise<T>): Promise<T> {
  const startedAt = Date.now();
  let attempts = 0;
  for (;;) {
    attempts += 1;
    try {
      return await settle(attempt());
    } catch (error) {
      if (!isCreateRejection(error)) throw error;
      const elapsedMs = Date.now() - startedAt;
      if (elapsedMs + WIRE_CREATE_RETRY_DELAY_MS >= WIRE_CREATE_RETRY_BUDGET_MS) {
        throw new ActionError(
          'CONNECTOR_ERROR',
          `${label}: the editor rejected create ${attempts} time(s) over ${elapsedMs} ms `
            + `(retry every ${WIRE_CREATE_RETRY_DELAY_MS} ms, budget `
            + `${WIRE_CREATE_RETRY_BUDGET_MS} ms); last rejection: ${errorText(error)}`,
          {
            attempts,
            elapsedMs,
            retryDelayMs: WIRE_CREATE_RETRY_DELAY_MS,
            budgetMs: WIRE_CREATE_RETRY_BUDGET_MS,
          },
        );
      }
      await new Promise((resolve) => setTimeout(resolve, WIRE_CREATE_RETRY_DELAY_MS));
    }
  }
}

// --------------------------------------------------------------------------
// 572B: post-write readback — "the host returned an object" is not evidence
// --------------------------------------------------------------------------

/**
 * Coordinate tolerance for a post-write readback, in canvas units.
 *
 * A host may snap a placement to its own lattice, so exact equality would cry
 * wolf over a rounding step; anything past this is a genuine disagreement about
 * *where* the primitive is.
 */
const READBACK_TOLERANCE = 0.01;

/**
 * A write's own claim, checked by a fresh read: `true`, `false`, or `null`.
 *
 * `null` is not a polite `false`. It means the read that would have decided it
 * could not be taken at all (no `get`, a throwing namespace, an unreadable
 * field) — and the repo's rule is that "could not read" is never "there are
 * none" (`docs/bridge.md`, `pcb.net_class.list`). A caller that retries on
 * `false` must not be handed `false` for a missing capability: a netlabel
 * retry stacks a duplicate.
 */
type ReadbackVerdict = {
  landed: boolean | null;
  basis: string;
  readError?: string;
};

/** Fresh read of one primitive by id: `{primitive, why}`, `why` non-empty on failure. */
async function readPrimitive(
  eda: Eda, namespace: string, primitiveId: string,
): Promise<{ primitive: any | null; why: string }> {
  const nsRead = readMember(eda, namespace);
  if (nsRead.error !== undefined) {
    return { primitive: null, why: `${namespace} could not be read (${nsRead.error})` };
  }
  const ns = nsRead.value;
  if (!ns || typeof ns !== 'object') return { primitive: null, why: `${namespace} is not available` };
  const getRead = readMember(ns, 'get');
  if (typeof getRead.value !== 'function') {
    return {
      primitive: null,
      why: `${namespace}.get is not available (${getRead.error ?? 'not a function'})`,
    };
  }
  try {
    const primitive = await settle(getRead.value.call(ns, primitiveId));
    if (!primitive) {
      return { primitive: null, why: `${namespace}.get(${primitiveId}) returned nothing` };
    }
    return { primitive, why: '' };
  } catch (error) {
    return {
      primitive: null,
      why: `${namespace}.get(${primitiveId}) threw ${String((error as Error)?.message ?? error)}`,
    };
  }
}

/** One numeric `getState_*` field, or `null` when the host does not carry it. */
async function numberState(obj: any, name: string): Promise<number | null> {
  const value = await getState(obj, name);
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

/** Flatten `[x,y,…]` or `[[x,y],…]` into a flat list; `null` when it is neither. */
function flattenPoints(value: unknown): number[] | null {
  if (!Array.isArray(value)) return null;
  const entries = Array.from(value);
  const nested = entries.every((p) => Array.isArray(p) && p.length === 2);
  const scalars = nested ? entries.flatMap((p) => [p[0], p[1]]) : entries;
  if (scalars.length < 4 || scalars.length % 2 !== 0) return null;
  if (!scalars.every((v) => typeof v === 'number' || (typeof v === 'string' && v.trim()))) {
    return null;
  }
  const flat = scalars.map(Number);
  return flat.every(Number.isFinite) ? flat : null;
}

/**
 * The polyline a wire primitive reports, trying the field names hosts have used.
 *
 * `Line` comes first because it is the **measured** name on the editor this
 * harness talks to: on EDA 4.1.100 a wire primitive exposes exactly
 * `getState_PrimitiveType` / `getState_PrimitiveId` / `getState_Line` /
 * `getState_Net`, and `Line` is the flat `[x1, y1, …]` list — `sch.geometry`'s
 * deep dump and `sch.readback`'s 118 wire rows agree (evidence/u14/REPORT.md
 * §2.2). Without it a re-read wire answered "no readable polyline", so
 * `landed` could never be `true`: 572B-1's confirmation was unreachable on the
 * real host. The other four stay as fallbacks for hosts that name it so.
 */
async function wirePointsOf(obj: any): Promise<number[] | null> {
  for (const name of ['Line', 'PointArr', 'Points', 'PointArray', 'Polyline']) {
    const flat = flattenPoints(await getState(obj, name));
    if (flat) return flat;
  }
  return null;
}

type WirePoint = [number, number];

function wirePoints(flat: number[]): WirePoint[] {
  const points: WirePoint[] = [];
  for (let i = 0; i < flat.length; i += 2) points.push([flat[i], flat[i + 1]]);
  return points;
}

/** V4 can return independently ordered endpoint pairs with repeated junctions.
 * Once recognised, only the reported edges count: a walk through the flat array
 * would invent a conductor between the end of one pair and the next start. */
function wireReadPath(points: WirePoint[]): WirePoint[] | null {
  if (points.length < 4 || points.length % 2 || new Set(points.map(String)).size === points.length) {
    return points;
  }
  const neighbours = new Map<string, WirePoint[]>();
  for (let i = 0; i < points.length; i += 2) {
    for (const [from, to] of [[points[i], points[i + 1]], [points[i + 1], points[i]]]) {
      const key = String(from);
      const connected = neighbours.get(key) ?? [];
      if (key === String(to) || connected.length === 2) return null;
      connected.push(to);
      neighbours.set(key, connected);
    }
  }
  const ends = [...neighbours.values()].filter((adjacent) => adjacent.length === 1);
  if (ends.length !== 2) return null;
  const start = points.find((p) => neighbours.get(String(p))!.length === 1)!;
  const path = [start];
  let previous: WirePoint | undefined;
  let current = start;
  while (true) {
    const next = neighbours.get(String(current))!.find((p) => String(p) !== String(previous));
    if (!next) break;
    path.push(next);
    previous = current;
    current = next;
  }
  return path.length === points.length / 2 + 1 ? path : null;
}

/** Keep bends and direction reversals; coalesce only redundant straight points. */
function wireCorners(path: WirePoint[]): WirePoint[] {
  const corners: WirePoint[] = [];
  for (const point of path) {
    const previous = corners[corners.length - 1];
    if (previous && point[0] === previous[0] && point[1] === previous[1]) continue;
    if (corners.length >= 2) {
      const before = corners[corners.length - 2];
      const dx = previous[0] - before[0], dy = previous[1] - before[1];
      const nx = point[0] - previous[0], ny = point[1] - previous[1];
      if (dx * ny === dy * nx && dx * nx + dy * ny > 0) corners.pop();
    }
    corners.push(point);
  }
  return corners;
}

function nearWirePoint(a: WirePoint, b: WirePoint): boolean {
  return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])) <= READBACK_TOLERANCE;
}

/** The measured endpoint must reach the requested tip along the outgoing ray.
 * Both distances are in drawing units, independent of the wire's length. */
function coversWireEnd(tip: WirePoint, inside: WirePoint, measured: WirePoint): boolean {
  if (nearWirePoint(tip, measured)) return true;
  const dx = tip[0] - inside[0], dy = tip[1] - inside[1];
  const mx = measured[0] - tip[0], my = measured[1] - tip[1];
  return dx * mx + dy * my >= 0
    && Math.abs(dx * my - dy * mx) <= READBACK_TOLERANCE * Math.hypot(dx, dy);
}

function wireRouteMatch(wanted: WirePoint[], path: WirePoint[]): 'equivalent' | 'extended' | null {
  const actual = wireCorners(path);
  const corners = wireCorners(wanted);
  const last = corners.length - 1;
  if (last < 1 || actual.length !== corners.length) return null;
  for (const oriented of [actual, [...actual].reverse()]) {
    if (!corners.slice(1, last).every((p, i) => nearWirePoint(p, oriented[i + 1]))) continue;
    if (nearWirePoint(corners[0], oriented[0]) && nearWirePoint(corners[last], oriented[last])) {
      return 'equivalent';
    }
    if (coversWireEnd(corners[0], corners[1], oriented[0])
        && coversWireEnd(corners[last], corners[last - 1], oriented[last])) return 'extended';
  }
  return null;
}

/**
 * Drawn segments of a reported wire point column under the LW3 rule
 * (`docs/draw.md:505`): an even point count is independent endpoint pairs
 * `(p0,p1),(p2,p3)...` and never links across pairs; an odd point count is one
 * continuous polyline. The host merges touching wires into multi-segment
 * polylines or pair lists with T-junctions; zero-length runs are dropped.
 */
function wireDrawnSegments(reported: WirePoint[]): Array<[WirePoint, WirePoint]> {
  const segments: Array<[WirePoint, WirePoint]> = [];
  const step = reported.length % 2 === 0 ? 2 : 1;
  for (let i = 0; i + 1 < reported.length; i += step) {
    const a = reported[i], b = reported[i + 1];
    if (a[0] === b[0] && a[1] === b[1]) continue;
    segments.push([a, b]);
  }
  return segments;
}

/**
 * Segment coverage check: every leg of the requested polyline (coalesced to its
 * corners so bends and reversals stay legs of their own, never just the chord
 * between first and last) must lie in the union of the read-back drawn segments.
 * Several collinear pieces may stitch one request leg, but gaps larger than
 * `READBACK_TOLERANCE` (in drawing units, never scaled by leg length) are not
 * bridged and cross-pair links are never invented.
 */
function wireSegmentCovered(wanted: WirePoint[], reported: WirePoint[]): boolean {
  const legs = wireCorners(wanted);
  const drawn = wireDrawnSegments(reported);
  if (legs.length < 2) return false;
  for (let i = 0; i + 1 < legs.length; i += 1) {
    const a = legs[i], b = legs[i + 1];
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const len2 = dx * dx + dy * dy;
    if (len2 === 0) continue;
    const len = Math.sqrt(len2);
    const slack = READBACK_TOLERANCE / len;
    const intervals: Array<[number, number]> = [];
    for (const [p, q] of drawn) {
      if (Math.abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) > READBACK_TOLERANCE * len
          || Math.abs(dx * (q[1] - a[1]) - dy * (q[0] - a[0])) > READBACK_TOLERANCE * len) {
        continue;
      }
      const tp = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2;
      const tq = ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / len2;
      const lo = Math.max(0, Math.min(tp, tq));
      const hi = Math.min(1, Math.max(tp, tq));
      if (hi >= lo) intervals.push([lo, hi]);
    }
    intervals.sort((x, y) => x[0] - y[0]);
    let covered = 0;
    for (const [lo, hi] of intervals) {
      if (lo > covered + slack) break;
      if (hi > covered) covered = hi;
      if (covered >= 1 - slack) break;
    }
    if (covered < 1 - slack) return false;
  }
  return true;
}

/**
 * Largest coordinate disagreement between two flat `[x1, y1, …]` lists; `null`
 * on a length mismatch.
 *
 * A wire is an **undirected** segment. Measured on EDA 4.1.100 / `test V4`
 * (2026-12-01, evidence/696b/07-wire-reversed-geometry.json): requesting
 * `[[100,100],[200,100]]` created a wire whose `Line` came back
 * `[200,100,100,100]` on the requested net — the same segment, written from the
 * other end. Comparing left-to-right only answered maxDelta 100, so a write
 * that had landed was reported as a mismatch, which invites a retry that stacks
 * a second wire on the same net.
 *
 * So exactly two readings are compared and the **smaller** disagreement is the
 * answer: the request's own point order, and the whole point column reversed.
 * The reversal is pair by pair — reversing the flat array scalar-wise would
 * compare the request's x against the read's y and must never happen here. No
 * third reading exists: the points are not sorted, not partially reordered, not
 * translated, padded or trimmed, and a length difference is still `null`.
 */
function maxCoordinateDelta(wanted: number[], read: number[]): number | null {
  if (wanted.length !== read.length) return null;
  const n = wanted.length;
  if (n === 0) return 0;
  let forward = 0;
  for (let i = 0; i < n; i += 1) {
    forward = Math.max(forward, Math.abs(wanted[i] - read[i]));
  }
  // A single point, or a list that is not a whole number of pairs, has no
  // mirrored reading distinct from the one above.
  if (n < 4 || n % 2 !== 0) return forward;
  let reversed = 0;
  for (let i = 0; i + 1 < n; i += 2) {
    const j = n - 2 - i;
    reversed = Math.max(
      reversed,
      Math.abs(wanted[i] - read[j]),
      Math.abs(wanted[i + 1] - read[j + 1]),
    );
  }
  return Math.min(forward, reversed);
}

/**
 * `sch.place_wire` — one wire polyline, optionally carrying a net name.
 *
 * `points` is `[[x, y], …]` (2+). **The editor's `create` rejects the pair
 * form at runtime** ("create failed!", measured 2026-09-13 on 3.2.186) even
 * though the type declaration advertises `Array<number> | Array<Array<number>>`
 * — so the handler flattens to `[x1, y1, x2, y2, …]` before the call, which
 * is the form that works. The wire's `net` parameter is passed through; the
 * draw flow additionally names nets with net ports, so a host that ignores
 * the wire net still ends up with correctly named nets.
 *
 * That same text is also what the post-netlist lock window produces, and by the
 * time the call is made the parameters are already flat, so a rejection here is
 * the window (see {@link WIRE_CREATE_RETRY_DELAY_MS}); the call is therefore
 * retried on that shape alone.
 *
 * The write is confirmed from a fresh read (572B-1), and a wire is an
 * **undirected** segment: a host that hands the same polyline back end-for-end
 * has still placed the requested wire, so the geometry comparison takes the
 * smaller disagreement between the request order and the reversed point column
 * ({@link maxCoordinateDelta}). Hosts merge touching wires into multi-segment
 * polylines or pair lists (T-junctions and interior corners included), so beyond
 * exact/equivalent/collinear-extension matches, segment coverage confirms the
 * requested copper path from the union of drawn segments without bridging pair
 * gaps. A named net still refuses a different read-back net (netMismatch); an
 * unnamed physical-contact wire lands on coverage alone and leaves global
 * connectivity to the netlist. `landed: null` is reserved for unreadable
 * geometry. The raw read-back is reported as read.
 */
export const schPlaceWire: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const raw = Array.isArray(params.points) ? params.points : [];
  if (raw.length < 2) {
    throw new ActionError('BAD_REQUEST', 'sch.place_wire needs params.points with 2+ [x, y] pairs');
  }
  const points: Array<[number, number]> = raw.map((p: unknown, i: number) => {
    if (Array.isArray(p) && p.length >= 2) {
      return [toCoord(p[0], `points[${i}].x`), toCoord(p[1], `points[${i}].y`)] as [number, number];
    }
    // Tolerate an already-flat list: [x1, y1, x2, y2, …]
    if (typeof p === 'number' && i % 2 === 0 && i + 1 < raw.length) {
      const y = raw[i + 1];
      if (typeof y === 'number') return [p, y] as [number, number];
    }
    throw new ActionError('BAD_REQUEST', `params.points[${i}] is not an [x, y] pair`);
  });
  const flat: number[] = [];
  for (const [x, y] of points) flat.push(x, y);
  const net = typeof params.net === 'string' && params.net ? params.net : undefined;
  // `requireFn` outside the retry: a missing API cannot start existing, and
  // retrying it would only delay the structured NOT_IMPLEMENTED.
  const create = requireFn(eda, 'sch_PrimitiveWire.create');
  const created: any = await withCreateRetry('sch.place_wire', () => create(flat, net));
  const uuid = await getState(created, 'PrimitiveId');
  if (uuid == null) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `wire placement returned no uuid (points=${JSON.stringify(points)}, net=${net ?? ''})`,
    );
  }
  // 572B-1: an object coming back from the host says nothing about whether a wire
  // exists, let alone where. Read the primitive back by id and compare geometry.
  const read = await readPrimitive(eda, 'sch_PrimitiveWire', String(uuid));
  let readback: ReadbackVerdict & {
    points?: number[] | null; maxDelta?: number | null; netKnown?: boolean;
  };
  if (!read.primitive) {
    readback = {
      landed: null,
      basis: 'the wire was created but cannot be re-read by id, so whether it landed — and '
        + 'where — is UNKNOWN',
      readError: read.why,
    };
  } else {
    const readPoints = await wirePointsOf(read.primitive);
    if (!readPoints) {
      readback = {
        landed: null,
        points: null,
        maxDelta: null,
        basis: 'the wire was re-read but carries no readable polyline, so its geometry is UNKNOWN',
        readError: 'no readable Line/PointArr/Points/PointArray/Polyline on the primitive',
      };
    } else {
      const delta = maxCoordinateDelta(flat, readPoints);
      const readNet = net ? await getState(read.primitive, 'Net') : undefined;
      const netKnown = typeof readNet === 'string' && readNet.length > 0;
      const netMismatch = netKnown && readNet !== net;
      const reported = wirePoints(readPoints);
      const path = wireReadPath(reported);
      const exact = delta !== null && delta <= READBACK_TOLERANCE;
      // An even, duplicate-free report's consecutive walk crosses pair
      // boundaries: those cross-pair links are not drawn copper, so only real
      // drawn segments (wireSegmentCovered) may prove coverage for it.
      const pairListWalk = path === reported && reported.length >= 4 && reported.length % 2 === 0;
      const route = !exact && path && !pairListWalk ? wireRouteMatch(points, path) : null;
      const covered = !exact && wireSegmentCovered(points, reported);
      let landed: boolean;
      if (netMismatch) landed = false;
      else if (exact || route === 'equivalent') landed = true;
      else if (route !== null || covered) {
        // Unnamed physical-contact wires land on geometry alone; named merges
        // or extensions into extra copper need the host net name to confirm
        // they did not join a different net (unreadable net refuses, never null).
        landed = !net || netKnown;
      } else landed = false;
      let basis: string;
      if (netMismatch) {
        basis = `the requested net '${net}' differs from the returned net '${readNet}'`;
      } else if (exact) {
        basis = `read back by id; coordinate disagreement is ${delta} in the best of both directions`;
      } else if (landed && route === 'equivalent') {
        basis = 'the reported point set matches after coalescing straight runs; every edge follows the requested path';
      } else if (landed) {
        basis = net
          ? 'read-back segment coverage confirms the requested route on a same-net merged or extended wire; connectivity is verified by the netlist'
          : 'read-back segment coverage confirms the requested route on a merged or extended wire; connectivity is verified by the netlist';
      } else if (!covered && route === null) {
        basis = `the read-back polyline has ${reported.length} point(s) but ${points.length} were requested; `
          + (reported.length % 2 === 0
            ? 'its segment pairs do not cover the complete requested path without bridging pair gaps'
            : 'its polyline segments do not cover the complete requested path');
      } else {
        basis = `the requested net '${String(net)}' has no confirmed matching host net name on the merged or extended read-back`;
      }
      readback = {
        landed,
        points: readPoints,
        maxDelta: delta,
        netKnown,
        ...(netKnown ? { net: readNet } : {}),
        ...(netMismatch ? { netMismatch: true } : {}),
        ...(landed && !exact ? { merged: true } : {}),
        basis,
      };
    }
  }
  if (readback.landed === false) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the wire ${String(uuid)} was reported created but its read-back does not match the `
        + `request (${readback.basis}); requested ${JSON.stringify(points)}, `
        + `read ${JSON.stringify(readback.points ?? null)} — applied is decided by the fresh read`,
      {
        uuid: String(uuid),
        net: net ?? null,
        points,
        landed: false,
        readbackMismatch: true,
        readback,
      },
    );
  }
  return {
    uuid: String(uuid),
    net: net ?? null,
    points,
    // `null` here is the honest answer on a host that cannot be re-read, and it is
    // not `true`: the caller must not treat a missing capability as a placement.
    landed: readback.landed,
    readback,
  };
};

/** How long `createNetLabel` gets before the action declares it hung. */
const NETLABEL_TIMEOUT_MS = 8000;

/** Reject after ``ms`` so a hung host call cannot occupy the action slot. */
function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${label} did not settle in ${ms} ms`)), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

/** How far from the requested point a label may sit and still be that label. */
const NETLABEL_NEAR = 30;

/** Within the existing `<30` window of `target`, and a number at all. */
function nearNetLabel(value: unknown, target: number): boolean {
  return Number.isFinite(Number(value)) && Math.abs(Number(value) - target) < NETLABEL_NEAR;
}

/** One attribute row, and whether it *is* a net label for the request. */
type NetLabelRow = { primitiveId: string | null; candidate: boolean };

/**
 * Every attribute row of the page, each flagged when it is a net label for
 * ``net`` near ``(x, y)``.
 *
 * Two shapes count, and only these two (696B3):
 *
 * - `Key=='NET' && Value==net` — the measured V3 row (U-14 / 566-A-1).
 * - `Key=='Name' && Value==net` **on a real wire whose own `Net` is that same
 *   value**. Measured 696B2 (`evidence/696b2/09-after-netlabel-attributes.json`):
 *   `createNetLabel(200,100,'U14B2_NET')` added no `Key=='NET'` row at all — it
 *   added `Name=U14B2_NET` under parent wire `1013d1ad1213a103`, whose `Net` is
 *   `U14B2_NET`. The wire fact comes from the geometry dump (`wireNetsOf`), so a
 *   parent id is never guessed: a part's own `Name` attribute (every part has
 *   one) is not a net label.
 *
 * `ok:false` means the table could not be read far enough to *classify* a row,
 * and is the only reason a caller may answer `null`; a clean read that finds no
 * candidate is a real `false`. `rows` carries **every** row, not only the
 * candidates, because only a primitive id that was absent from the pre-write
 * table can prove the write itself landed.
 */
async function netLabelAttributeRows(
  eda: Eda, net: string, x: number, y: number,
  wires: () => Promise<WireNetsRead> = () => wireNetsOf(eda),
): Promise<
  { ok: true; rows: NetLabelRow[] } | { ok: false; basis: string; readError: string }
> {
  const apiRead = readMember(eda, 'sch_PrimitiveAttribute');
  if (apiRead.error !== undefined) {
    return {
      ok: false,
      basis: 'sch_PrimitiveAttribute could not be read',
      readError: apiRead.error,
    };
  }
  const api = apiRead.value;
  if (!api || typeof api !== 'object') {
    return {
      ok: false,
      basis: 'sch_PrimitiveAttribute is not available',
      readError: 'namespace absent',
    };
  }
  const getAllRead = readMember(api, 'getAll');
  const getAll = getAllRead.value;
  if (typeof getAll !== 'function') {
    return {
      ok: false,
      basis: 'sch_PrimitiveAttribute.getAll is not available, so whether the label landed is '
        + 'UNKNOWN',
      readError: getAllRead.error ?? 'getAll is not a function',
    };
  }
  let items: any[] = [];
  let raw: unknown;
  try {
    raw = await settle(getAll.call(api));
  } catch (error) {
    return {
      ok: false,
      basis: 'sch_PrimitiveAttribute.getAll threw, so whether the label landed is UNKNOWN',
      readError: String((error as Error)?.message ?? error),
    };
  }
  if (!Array.isArray(raw)) {
    // A non-array is **not** an empty table (same rule as `netlabelsFromAttributes`):
    // counting it as 0 rows would answer `landedAnyway: false` — a confident
    // "nothing appeared" built out of a read that never happened.
    return {
      ok: false,
      basis: 'sch_PrimitiveAttribute.getAll answered '
        + `${raw === undefined ? 'undefined' : typeof raw} instead of an array — the attribute `
        + 'list is unknown, not empty, so whether the label landed is UNKNOWN',
      readError: 'sch_PrimitiveAttribute.getAll answered a non-array',
    };
  }
  items = raw;
  const rows: NetLabelRow[] = [];
  let wireNets: WireNetsRead | null = null;
  const wiresOnce = async () => (wireNets ??= await wires());
  for (let index = 0; index < items.length; index += 1) {
    const item = items[index];
    const label = `attribute[${index}]`;
    // Identity is read leniently (a row without one simply cannot prove
    // anything new); the fields that decide *whether this is a net label* are
    // read strictly, because a row this code cannot classify is not the same
    // thing as a row that is not a net label.
    const uuid = await getState(item, 'PrimitiveId');
    const primitiveId = uuid == null ? null : String(uuid);
    const keyRead = await readAttributeField(item, 'Key');
    if (keyRead.error !== undefined) {
      return {
        ok: false,
        basis: `${label}: ${keyRead.error} — this attribute cannot be classified, so whether `
          + 'the label landed is UNKNOWN',
        readError: keyRead.error,
      };
    }
    const key = String(keyRead.value ?? '');
    if (key !== 'NET' && key !== 'Name') {
      rows.push({ primitiveId, candidate: false });
      continue;
    }
    const valueRead = await readAttributeField(item, 'Value');
    if (valueRead.error !== undefined) {
      return {
        ok: false,
        basis: `${label}: ${valueRead.error} — this attribute cannot be classified, so whether `
          + 'the label landed is UNKNOWN',
        readError: valueRead.error,
      };
    }
    const value = valueRead.value == null ? '' : String(valueRead.value);
    let candidate = false;
    if (value === net && nearNetLabel(await getState(item, 'X'), x)
      && nearNetLabel(await getState(item, 'Y'), y)) {
      if (key === 'NET') {
        candidate = true;
      } else {
        // `Name`: the parent must be an actual wire, and that wire's own net
        // must be this value — the row is the label *of* the wire.
        const parentRead = await readAttributeField(item, 'ParentPrimitiveId');
        if (parentRead.error !== undefined) {
          return {
            ok: false,
            basis: `${label}: ${parentRead.error} — a Name attribute's parent cannot be read, `
              + 'so whether the label landed is UNKNOWN',
            readError: parentRead.error,
          };
        }
        const parent = parentRead.value == null ? '' : String(parentRead.value);
        if (parent) {
          const index_ = await wiresOnce();
          if (!index_.available) {
            return {
              ok: false,
              basis: 'the wire dump could not be read '
                + `(${index_.reason ?? 'absent'}), so a Name attribute cannot be shown to sit `
                + 'on a wire, and whether the label landed is UNKNOWN',
              readError: index_.reason ?? 'the wire dump could not be read',
            };
          }
          const wireNet = index_.nets.get(parent);
          candidate = wireNet !== undefined && wireNet !== '' && wireNet === value;
        }
      }
    }
    rows.push({ primitiveId, candidate });
  }
  return { ok: true, rows };
}

/**
 * Did a net label for ``net`` actually land near ``(x, y)``?
 *
 * Three answers, never two (572B-4): `true` = read and found, `false` = read and
 * did not find, `null` = **could not read**. The last one used to be flattened
 * into `false`, which the caller reads as "nothing appeared" — a confident
 * negative built out of a missing capability. That is the one mistake this
 * action must not make, because a retry of `createNetLabel` stacks a second
 * label on top of a first one that may well have landed.
 *
 * 696B3 adds the other half of that mistake. ``before`` is the attribute table
 * read *before* the write, and a candidate only counts when its `primitiveId`
 * was absent from it: the wire already carries an automatic `Name` with exactly
 * the value being written (696B2), so "a matching Name exists" proved nothing
 * about *this* call — it answered `true` for a no-op. Without a usable
 * ``before`` no candidate can be shown to be new, so a candidate then answers
 * `null`, never `true` and never `false`.
 */
async function netAttributeLanded(
  eda: Eda, net: string, x: number, y: number,
  before: Awaited<ReturnType<typeof netLabelAttributeRows>> | null,
  wires: () => Promise<WireNetsRead> = () => wireNetsOf(eda),
): Promise<ReadbackVerdict & { matches: number; preexisting: number }> {
  const after = await netLabelAttributeRows(eda, net, x, y, wires);
  if (!after.ok) {
    return { landed: null, matches: 0, preexisting: 0, basis: after.basis, readError: after.readError };
  }
  const baselineProven = before !== null && before.ok;
  const beforeIds = new Set<string>();
  if (baselineProven) {
    for (const row of before.rows) if (row.primitiveId) beforeIds.add(row.primitiveId);
  }
  let matches = 0;
  let preexisting = 0;
  let unproven = 0;
  for (const row of after.rows) {
    if (!row.candidate) continue;
    if (!baselineProven) {
      unproven += 1;
      continue;
    }
    if (row.primitiveId && !beforeIds.has(row.primitiveId)) matches += 1;
    else if (row.primitiveId) preexisting += 1;
    // A candidate with no readable primitive id cannot be shown to be new.
    else unproven += 1;
  }
  const count = after.rows.length;
  const what = `net-label attribute(s) (Key=='NET', or a wire's own Name)`;
  if (matches > 0) {
    return {
      landed: true,
      matches,
      preexisting,
      basis: `read ${count} attribute(s); ${matches} NEW ${what} for ${net} near (${x},${y})`,
    };
  }
  if (unproven > 0) {
    return {
      landed: null,
      matches: 0,
      preexisting,
      basis: `read ${count} attribute(s); ${unproven} ${what} for ${net} near (${x},${y}) `
        + 'cannot be shown to be new '
        + (baselineProven
          ? '(no readable primitiveId to compare with the pre-write table)'
          : '(the pre-write read did not succeed)')
        + ', so whether the label landed is UNKNOWN',
      readError: baselineProven
        ? 'a candidate attribute has no readable PrimitiveId'
        : (before && !before.ok ? before.readError : 'the pre-write read did not succeed'),
    };
  }
  return {
    landed: false,
    matches: 0,
    preexisting,
    basis: preexisting > 0
      ? `read ${count} attribute(s); no NEW ${what} for ${net} near (${x},${y}) — `
        + `${preexisting} matching attribute(s) were already there before the call, so they `
        + 'do not prove this call landed'
      : `read ${count} attribute(s); no ${what} for ${net} near (${x},${y})`,
  };
}

/**
 * `sch.place_netlabel` — one net label, **timeout-bounded and self-reporting**.
 *
 * The reference implementation measured the native `createNetLabel` hanging
 * on EasyEDA 3.2.186 (issue #191) while the manual UI works. Task 006b turns
 * that rumour into evidence instead of trusting it: the call races an
 * :data:`NETLABEL_TIMEOUT_MS` deadline, and when it does not settle the
 * handler **reads back** what actually landed before answering — the reference
 * lesson is that a `connector did not respond` failure may well have created
 * the marker anyway, so a blind retry would stack duplicates.
 *
 * The result or the error always carries `elapsedMs` and, on a miss,
 * `landedAnyway`, so the probe report can state which of the two happened.
 */
export const schPlaceNetlabel: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const net = typeof params.net === 'string' ? params.net.trim() : '';
  if (!net) throw new ActionError('BAD_REQUEST', 'sch.place_netlabel needs params.net');

  const started = Date.now();
  // `timeoutMs` lets a probe (or a test) shorten the deadline; it is clamped
  // so a caller cannot turn the bound off.
  const timeoutMs = Number.isFinite(Number(params.timeoutMs))
    ? Math.min(Math.max(Number(params.timeoutMs), 200), 30_000)
    : NETLABEL_TIMEOUT_MS;
  // 696B3: the table as it stands *before* the write. A matching attribute may
  // already be there (696B2: the wire's automatic `Name` carries the very value
  // being written), so only a primitive id absent from this snapshot can prove
  // that this call created anything.
  const before = await netLabelAttributeRows(eda, net, x, y);
  let created: any;
  let failure = '';
  let timedOut = false;
  try {
    created = await raceHostCall(
      settle(requireFn(eda, 'sch_PrimitiveAttribute.createNetLabel')(x, y, net)),
      'sch_PrimitiveAttribute.createNetLabel',
      timeoutMs,
    );
  } catch (error) {
    // 572B-5: `TIMEOUT` means one thing only — the connector did not answer within
    // the deadline (`docs/bridge.md:934`, editors busy/half-dead sockets, i.e. a
    // *retryable* hint). A synchronous throw — a permission refusal, a bad
    // argument, a host-side rejection — is a definite answer and must stay
    // `CONNECTOR_ERROR`, or the caller retries a call that can never succeed.
    timedOut = isActionError(error) && error.code === 'TIMEOUT';
    failure = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  }
  const elapsedMs = Date.now() - started;

  if (created) {
    const uuid = await getState(created, 'PrimitiveId');
    // 696B5: a returned object is not proof that the page contains it. The
    // measured V4 host returned a fresh PrimitiveId while the attribute table
    // stayed empty, so even the created branch must prove a NEW label exists.
    const readback = await netAttributeLanded(eda, net, x, y, before);
    if (readback.landed === true) {
      return {
        uuid: uuid == null ? null : String(uuid),
        outcome: 'ok',
        elapsedMs,
        landedAnyway: true,
      };
    }
    throw new ActionError(
      'CONNECTOR_ERROR',
      `createNetLabel returned ${uuid == null ? 'an object' : String(uuid)}, but `
        + `the page readback did not confirm a NEW net label for ${net} near `
        + `(${x},${y}) (landed=${String(readback.landed)}) — do NOT retry blind`,
      {
        net,
        x,
        y,
        elapsedMs,
        landedAnyway: readback.landed,
        matches: readback.matches,
        readbackBasis: readback.basis,
        ...(readback.readError ? { readError: readback.readError } : {}),
      },
    );
  }

  const readback = await netAttributeLanded(eda, net, x, y, before);
  // 572B-4: the three readback values say three different things, and the message
  // has to say the same thing the detail does. `null` is "the read could not be
  // taken" — never "nothing appeared".
  const readbackText = readback.landed === true
    ? `a net-label attribute for ${net} (Key=='NET', or a wire's own Name) IS present near `
      + `(${x},${y}) and is NEW — it landed, do NOT retry`
    : readback.landed === false
      ? `nothing NEW for ${net} appeared near (${x},${y})`
        + (readback.preexisting > 0
          ? ` — ${readback.preexisting} matching attribute(s) there predate this call and do `
            + 'not prove it landed'
          : '')
        + ' — the call is unusable'
      : `readback unavailable (${readback.readError ?? readback.basis}) — whether `
        + `${net} landed is UNKNOWN; look at the page before retrying, do NOT retry blind`;
  const summary = timedOut
    ? `createNetLabel did not settle within ${timeoutMs} ms `
      + `(elapsed ${elapsedMs} ms; ${failure || 'no value returned'})`
    : failure
      ? `createNetLabel threw instead of answering (${failure}; elapsed ${elapsedMs} ms)`
      : `createNetLabel answered nothing (elapsed ${elapsedMs} ms)`;
  throw new ActionError(
    timedOut ? 'TIMEOUT' : 'CONNECTOR_ERROR',
    `${summary}; readback: ${readbackText}`,
    {
      net,
      x,
      y,
      elapsedMs,
      timeoutMs,
      landedAnyway: readback.landed,
      matches: readback.matches,
      readbackBasis: readback.basis,
      ...(readback.readError ? { readError: readback.readError } : {}),
      ...(timedOut ? {} : { hostFailure: failure || 'the host answered nothing' }),
    },
  );
};

// --------------------------------------------------------------------------
// 053P: attribute enumeration (read-only)
// --------------------------------------------------------------------------

/**
 * The `ISCH_PrimitiveAttribute` fields `sch.list_attributes` reads back, as
 * `[getState_* name, wire name]` pairs.
 *
 * `PrimitiveId` comes first on purpose: when a later field fails, the error
 * line has to name the attribute it belongs to, and an array index does not
 * survive a reordering of the host's answer.
 */
const ATTRIBUTE_FIELDS: ReadonlyArray<readonly [string, string]> = [
  ['PrimitiveId', 'primitiveId'],
  ['ParentPrimitiveId', 'parentPrimitiveId'],
  ['Key', 'key'],
  ['Value', 'value'],
  ['X', 'x'],
  ['Y', 'y'],
  ['Rotation', 'rotation'],
  ['AlignMode', 'alignMode'],
  ['FillColor', 'fillColor'],
  ['KeyVisible', 'keyVisible'],
  ['ValueVisible', 'valueVisible'],
];

/**
 * One `getState_*` field, with the three outcomes kept apart.
 *
 * :func:`getState` collapses "the accessor is absent" and "the call threw" into
 * one `undefined`, which is right for a dump that only wants values and wrong
 * here: `sch.list_attributes` must not let a field it could not read look like
 * a field the host said was null. So an absent accessor and a throwing one both
 * come back as `error`, and the caller records which attribute lost the field.
 */
async function readAttributeField(
  obj: any,
  name: string,
): Promise<{ value?: unknown; error?: string }> {
  let fn: any;
  try {
    fn = obj?.[`getState_${name}`];
  } catch (error) {
    return { error: `read getState_${name}: ${String((error as Error)?.message ?? error)}` };
  }
  if (typeof fn !== 'function') return { error: `getState_${name} is not present on this host` };
  try {
    return { value: await settle(fn.call(obj)) };
  } catch (error) {
    return { error: `call getState_${name}: ${String((error as Error)?.message ?? error)}` };
  }
}

/**
 * `sch.list_attributes` — every `ISCH_PrimitiveAttribute` of a page, read-only.
 *
 * 053P needs it because `createNetLabel` returned `undefined` while two V3
 * texts appeared in the render: whether those texts are NET attributes living
 * on a primitive (addressable by `parentPrimitiveId`) or decoration the canvas
 * drew on its own is not answerable from a picture. This action enumerates the
 * attribute namespace itself — `sch_PrimitiveAttribute.getAll()` for the whole
 * page, `getAll(parentPrimitiveId)` for one owner.
 *
 * Boundary, stated because the namespace also carries writes:
 *
 * - **Read-only.** `createNetLabel`, `modify` and `delete` are never reached,
 *   and no arbitrary code path exists here.
 * - **`pageUuid` is required** and checked with :func:`guardPage`. `guardPage`
 *   itself treats a missing uuid as "interactive probe, no guard", which is the
 *   opposite of what a caller reading a page needs: an unaddressed read would
 *   silently describe whichever page is in front. The emptiness check is
 *   therefore done here, *before* the guard.
 * - `sch_PrimitiveNetLabel` is **not** consulted. The attribute namespace and
 *   the net-label namespace are different objects on this host, and a missing
 *   net-label API says nothing about whether attributes exist.
 * - A host without `sch_PrimitiveAttribute.getAll` answers `NOT_IMPLEMENTED`
 *   naming the path, and a non-array answer is an error rather than an empty
 *   list: "no attributes" is a reading, and a host that answered nothing has
 *   not taken it.
 */
export const schListAttributes: ActionHandler = async (params, eda) => {
  const pageUuid = typeof params?.pageUuid === 'string' ? params.pageUuid.trim() : '';
  if (!pageUuid) {
    throw new ActionError(
      'BAD_REQUEST',
      'sch.list_attributes needs params.pageUuid — the page whose attributes are read',
    );
  }
  const rawParent = params?.parentPrimitiveId;
  let parentPrimitiveId: string | undefined;
  if (rawParent !== undefined && rawParent !== null) {
    if (typeof rawParent !== 'string' || !rawParent.trim()) {
      throw new ActionError(
        'BAD_REQUEST',
        'params.parentPrimitiveId must be a non-empty string when given',
        { parentPrimitiveIdType: typeof rawParent },
      );
    }
    parentPrimitiveId = rawParent.trim();
  }

  await guardPage(eda, pageUuid);

  const nsRead = readMember(eda, 'sch_PrimitiveAttribute');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveAttribute is not available (${nsRead.error ?? 'absent'})`,
      { path: 'sch_PrimitiveAttribute' },
    );
  }
  const fnRead = readMember(ns, 'getAll');
  const getAll = fnRead.value;
  if (typeof getAll !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveAttribute.getAll is not available (${fnRead.error ?? 'not a function'})`,
      { path: 'sch_PrimitiveAttribute.getAll' },
    );
  }

  let raw: unknown;
  try {
    // A parent goes in as the single argument the declaration names; with none
    // the call is the bare `getAll()`, not `getAll(undefined)`.
    raw = await settle(
      parentPrimitiveId === undefined ? getAll.call(ns) : getAll.call(ns, parentPrimitiveId),
    );
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `sch_PrimitiveAttribute.getAll(${parentPrimitiveId ?? ''}) threw: `
        + `${String((error as Error)?.message ?? error)}`,
      { pageUuid, parentPrimitiveId: parentPrimitiveId ?? null },
    );
  }
  if (!Array.isArray(raw)) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `sch_PrimitiveAttribute.getAll answered `
        + `${raw === undefined ? 'undefined' : typeof raw} instead of an array — `
        + 'the attribute list is unknown, not empty',
      { pageUuid, parentPrimitiveId: parentPrimitiveId ?? null },
    );
  }

  const attributes: Record<string, unknown>[] = [];
  const readErrors: string[] = [];
  let index = 0;
  for (const item of raw) {
    const label = `attribute[${index}]`;
    index += 1;
    const row: Record<string, unknown> = {};
    for (const [state, wire] of ATTRIBUTE_FIELDS) {
      const field = await readAttributeField(item, state);
      if (field.error !== undefined) {
        const owner = typeof row.primitiveId === 'string' && row.primitiveId
          ? row.primitiveId
          : label;
        readErrors.push(`${owner}: ${field.error}`);
        continue;
      }
      row[wire] = field.value ?? null;
    }
    attributes.push(row);
  }

  return {
    pageUuid,
    parentPrimitiveId: parentPrimitiveId ?? null,
    count: attributes.length,
    attributes,
    readErrors,
  };
};

// --------------------------------------------------------------------------
// 053Q: constrained attribute move (one vertical slice)
// --------------------------------------------------------------------------

/** The pose properties `sch.move_attribute` may write (053Q). */
const ATTRIBUTE_MOVE_FIELDS = ['x', 'y', 'rotation', 'alignMode'] as const;

/**
 * The one visibility property 053U adds: `ValueVisible` only, strict boolean.
 *
 * It is a *separate* list because it is the one field whose **false** is a
 * legitimate request, and because the write must be refused unless the host can
 * read it back (`getState_ValueVisible` on the fresh `get()`), which the pose
 * fields do not need. `KeyVisible` and every other visibility key stay out.
 */
const ATTRIBUTE_MOVE_FLAGS = ['valueVisible'] as const;

/** `ESCH_PrimitiveTextAlignMode` (1..9), read from the type package. */
const ATTRIBUTE_ALIGN_MODES = new Set([1, 2, 3, 4, 5, 6, 7, 8, 9]);

/** A required string parameter, refused rather than coerced. */
function requiredString(
  params: Record<string, unknown>,
  name: string,
  { allowEmpty = false }: { allowEmpty?: boolean } = {},
): string {
  const raw = params?.[name];
  if (typeof raw !== 'string') {
    throw new ActionError('BAD_REQUEST', `params.${name} must be a string`, { param: name });
  }
  const value = allowEmpty ? raw : raw.trim();
  if (!allowEmpty && !value) {
    throw new ActionError('BAD_REQUEST', `params.${name} must be a non-empty string`, { param: name });
  }
  return value;
}

/** The `getState_*` name a requested move field is read back through. */
const MOVE_FIELD_STATE: Record<string, string> = {
  x: 'X', y: 'Y', rotation: 'Rotation', alignMode: 'AlignMode',
  valueVisible: 'ValueVisible',
};

/**
 * `sch.move_attribute` — move one existing attribute, after proving which one it is.
 *
 * The gap 053P left: the attribute namespace could be *read* but not moved, so a
 * net name that is an attribute (R900's `Designator` / `Name`, the wire's two
 * `V3` texts) could be seen and not placed. This is the narrowest write that
 * closes it — it moves **text position only**, on an attribute the caller has
 * already identified.
 *
 * Why the identity check is not optional: `primitiveId` alone is not enough on
 * this host. A stale id from an earlier read, an id copied from another page, or
 * a caller that picked `Value` (a data key with no text position) instead of
 * `Name` all produce a `modify` that either does nothing or moves the wrong
 * label. So the handler re-reads the **page's own** `getAll()` and refuses —
 * zero writes — unless the id, its `parentPrimitiveId` and its current
 * `key` / `value` all match what the caller said it expected.
 *
 * The write surface is a closed allowlist: `x` / `y` / `rotation` (finite
 * numbers), `alignMode` (a declared `ESCH_PrimitiveTextAlignMode` value) and —
 * since 053U — `valueVisible` (strict boolean), which is how a *duplicate* net
 * name (a Type-C reversible pin's own NET is kept, its second text is not
 * shown) is hidden. `ValueVisible` is the only visibility this action writes;
 * `key` / `value` / `keyVisible` / font fields stay refused, nothing from
 * `params` is forwarded, and no fallback to `sch.modify_primitive`, text
 * overwriting or deletion exists. A `valueVisible` request is refused **before
 * the write** when the host cannot read `getState_ValueVisible` back, because a
 * hide nobody can confirm is not a write this action will make.
 *
 * `applied` is **not** the host's answer. `modify` may return `undefined` and
 * land anyway (measured 2026-09-13 for components), so the result is decided by
 * a fresh `get(primitiveId)` read of exactly the requested fields; a field that
 * does not read back equal lands in `mismatched` and the call is an error, never
 * a silent `applied: false`.
 */
export const schMoveAttribute: ActionHandler = async (params, eda) => {
  const pageUuid = requiredString(params, 'pageUuid');
  const primitiveId = requiredString(params, 'primitiveId');
  const parentPrimitiveId = requiredString(params, 'parentPrimitiveId');
  const expectedKey = requiredString(params, 'expectedKey');
  // An empty value is legitimate (the frame's `Color` / `Group ID` attributes
  // are empty strings); only the type is strict.
  const expectedValue = requiredString(params, 'expectedValue', { allowEmpty: true });

  const allowed = new Set<string>([
    'pageUuid', 'primitiveId', 'parentPrimitiveId', 'expectedKey', 'expectedValue',
    ...ATTRIBUTE_MOVE_FIELDS, ...ATTRIBUTE_MOVE_FLAGS,
  ]);
  const unexpected = Object.keys(params ?? {}).filter((key) => !allowed.has(key));
  if (unexpected.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `sch.move_attribute writes only ${[...ATTRIBUTE_MOVE_FIELDS, ...ATTRIBUTE_MOVE_FLAGS].join(' / ')} `
        + `— refusing ${unexpected.join(', ')}; key/value/keyVisible/font fields are not forwarded`,
      { unexpected },
    );
  }

  const requested: Record<string, number | boolean> = {};
  for (const field of ATTRIBUTE_MOVE_FIELDS) {
    if (!(field in (params ?? {}))) continue;
    const raw = (params as Record<string, unknown>)[field];
    if (field === 'alignMode') {
      if (typeof raw !== 'number' || !ATTRIBUTE_ALIGN_MODES.has(raw)) {
        throw new ActionError(
          'BAD_REQUEST',
          'params.alignMode must be an ESCH_PrimitiveTextAlignMode value (1..9)',
          { alignMode: raw === undefined ? null : raw },
        );
      }
      requested.alignMode = raw;
      continue;
    }
    if (typeof raw !== 'number' || !Number.isFinite(raw)) {
      throw new ActionError('BAD_REQUEST', `params.${field} must be a finite number`, {
        param: field,
      });
    }
    requested[field] = raw;
  }
  for (const flag of ATTRIBUTE_MOVE_FLAGS) {
    if (!(flag in (params ?? {}))) continue;
    const raw = (params as Record<string, unknown>)[flag];
    // Strict: `0` / `'false'` / `null` are not "hide". The one boolean is the
    // whole request, so a coerced string would be a visibility the caller did
    // not ask for.
    if (typeof raw !== 'boolean') {
      throw new ActionError('BAD_REQUEST', `params.${flag} must be a boolean`, {
        param: flag,
        value: raw === undefined ? null : raw,
      });
    }
    requested[flag] = raw;
  }
  if (Object.keys(requested).length === 0) {
    throw new ActionError(
      'BAD_REQUEST',
      'sch.move_attribute needs at least one of '
        + `${[...ATTRIBUTE_MOVE_FIELDS, ...ATTRIBUTE_MOVE_FLAGS].join(' / ')}`,
    );
  }

  await guardPage(eda, pageUuid);

  const nsRead = readMember(eda, 'sch_PrimitiveAttribute');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `sch_PrimitiveAttribute is not available (${nsRead.error ?? 'absent'})`,
      { path: 'sch_PrimitiveAttribute' },
    );
  }
  const getAllRead = readMember(ns, 'getAll');
  const modifyRead = readMember(ns, 'modify');
  const getRead = readMember(ns, 'get');
  for (const [name, member, path] of [
    ['getAll', getAllRead, 'sch_PrimitiveAttribute.getAll'],
    ['modify', modifyRead, 'sch_PrimitiveAttribute.modify'],
    ['get', getRead, 'sch_PrimitiveAttribute.get'],
  ] as const) {
    if (typeof member.value !== 'function') {
      // `modify` and `get` are resolved *before* the write on purpose: a host
      // missing the read-back cannot be asked to confirm a write it just took.
      throw new ActionError(
        'NOT_IMPLEMENTED',
        `${path} is not available (${member.error ?? `not a function: ${name}`})`,
        { path },
      );
    }
  }
  const getAll = getAllRead.value as (...args: any[]) => unknown;
  const modify = modifyRead.value as (id: string, property: unknown) => unknown;
  const get = getRead.value as (id: string) => unknown;

  let listed: unknown;
  try {
    // The **page's own** list, not `getAll(parentPrimitiveId)`: the id has to be
    // located in the page before its parent is trusted as an identity.
    listed = await settle(getAll.call(ns));
  } catch (error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `sch_PrimitiveAttribute.getAll() threw: ${String((error as Error)?.message ?? error)}`,
      { pageUuid, primitiveId },
    );
  }
  if (!Array.isArray(listed)) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `sch_PrimitiveAttribute.getAll answered `
        + `${listed === undefined ? 'undefined' : typeof listed} instead of an array — `
        + 'the attribute list is unknown, nothing was written',
      { pageUuid, primitiveId },
    );
  }

  let target: any;
  const idReadErrors: string[] = [];
  for (const item of listed) {
    const id = await readAttributeField(item, 'PrimitiveId');
    if (id.error !== undefined) {
      idReadErrors.push(id.error);
      continue;
    }
    if (String(id.value ?? '') === primitiveId) {
      target = item;
      break;
    }
  }
  if (!target) {
    if (idReadErrors.length) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `attribute ${primitiveId} was not found, but ${idReadErrors.length} attribute id(s) `
          + 'could not be read — absence cannot be claimed; nothing was written',
        { pageUuid, primitiveId, readErrors: idReadErrors },
      );
    }
    throw new ActionError(
      'NOT_FOUND',
      `attribute ${primitiveId} is not on page ${pageUuid} — nothing was written`,
      { pageUuid, primitiveId },
    );
  }

  const before: Record<string, unknown> = { primitiveId };
  const readErrors: string[] = [];
  // One entry per identity field, plus the four move fields for the answer —
  // and `valueVisible` only when this call asks for it, so a 053Q call keeps
  // exactly the answer it always got.
  const identityFields: Array<[string, string]> = [
    ['parentPrimitiveId', 'ParentPrimitiveId'],
    ['key', 'Key'],
    ['value', 'Value'],
  ];
  const poseFields: Array<[string, string]> = [
    ['x', 'X'], ['y', 'Y'], ['rotation', 'Rotation'], ['alignMode', 'AlignMode'],
  ];
  const flagFields: Array<[string, string]> = ATTRIBUTE_MOVE_FLAGS
    .filter((flag) => flag in requested)
    .map((flag) => [flag, MOVE_FIELD_STATE[flag]]);
  for (const [wire, state] of [...identityFields, ...poseFields, ...flagFields]) {
    const field = await readAttributeField(target, state);
    if (field.error !== undefined) {
      readErrors.push(`${wire}: ${field.error}`);
      continue;
    }
    before[wire] = field.value ?? null;
  }

  const identityMismatches: Array<{ field: string; expected: string; actual: unknown }> = [];
  if (!('parentPrimitiveId' in before)) {
    identityMismatches.push({ field: 'parentPrimitiveId', expected: parentPrimitiveId, actual: null });
  } else if (before.parentPrimitiveId !== parentPrimitiveId) {
    identityMismatches.push({
      field: 'parentPrimitiveId', expected: parentPrimitiveId, actual: before.parentPrimitiveId,
    });
  }
  if (!('key' in before)) {
    identityMismatches.push({ field: 'key', expected: expectedKey, actual: null });
  } else if (before.key !== expectedKey) {
    identityMismatches.push({ field: 'key', expected: expectedKey, actual: before.key });
  }
  if (!('value' in before)) {
    identityMismatches.push({ field: 'value', expected: expectedValue, actual: null });
  } else if (before.value !== expectedValue) {
    identityMismatches.push({ field: 'value', expected: expectedValue, actual: before.value });
  }
  if (identityMismatches.length) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `attribute ${primitiveId} is not the one this call described `
        + `(${identityMismatches.map((m) => `${m.field}: expected ${JSON.stringify(m.expected)}, `
          + `found ${JSON.stringify(m.actual)}`).join('; ')}) — nothing was written`,
      { pageUuid, primitiveId, expected: { parentPrimitiveId, key: expectedKey, value: expectedValue }, before, mismatched: identityMismatches, readErrors },
    );
  }

  // 053U: a visibility write is only made when the host can read it back. The
  // port is probed on the pre-write object, so a host that cannot answer
  // `getState_ValueVisible` is refused here — **zero writes** — instead of
  // taking a hide nobody can confirm afterwards.
  if ('valueVisible' in requested && !('valueVisible' in before)) {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `attribute ${primitiveId} cannot be hidden: the host has no readable `
        + `getState_ValueVisible (${readErrors.filter((line) => line.startsWith('valueVisible:')).join('; ') || 'field absent'}) `
        + '— nothing was written',
      { pageUuid, primitiveId, readErrors },
    );
  }

  let returned: any;
  let modifyError = '';
  try {
    returned = await settle(modify.call(ns, primitiveId, requested));
  } catch (error) {
    // A throw is not a "did not happen" either: the read-back below decides.
    modifyError = `${(error as Error)?.name ?? 'Error'}: ${String((error as Error)?.message ?? error)}`;
  }

  let fresh: any;
  let readbackError = '';
  try {
    fresh = await settle(get.call(ns, primitiveId));
  } catch (error) {
    readbackError = `${(error as Error)?.name ?? 'Error'}: ${String((error as Error)?.message ?? error)}`;
    fresh = undefined;
  }

  const after: Record<string, unknown> = {};
  const mismatched: Array<{ field: string; expected: unknown; actual: unknown; error?: string }> = [];
  for (const field of Object.keys(requested)) {
    const expected = requested[field];
    if (!fresh) {
      mismatched.push({
        field,
        expected,
        actual: null,
        error: readbackError || 'get() answered nothing — the move cannot be confirmed',
      });
      continue;
    }
    const read = await readAttributeField(fresh, MOVE_FIELD_STATE[field]);
    if (read.error !== undefined) {
      mismatched.push({ field, expected, actual: null, error: read.error });
      continue;
    }
    after[field] = read.value ?? null;
    if (!Object.is(read.value, expected)) {
      mismatched.push({ field, expected, actual: read.value ?? null });
    }
  }

  const applied = Boolean(fresh) && mismatched.length === 0;
  // Only the *kind* of the host's answer crosses the wire: the returned object
  // is an editor primitive (method-based, possibly exotic), not JSON.
  let returnedKind: string | null = null;
  try {
    returnedKind = returned == null ? null : typeof returned;
  } catch {
    returnedKind = 'unreadable';
  }
  const result = {
    pageUuid,
    primitiveId,
    parentPrimitiveId,
    key: expectedKey,
    value: expectedValue,
    before,
    requested,
    returned: returnedKind,
    after,
    applied,
    mismatched,
    ...(readErrors.length ? { readErrors } : {}),
    ...(modifyError ? { modifyError } : {}),
    ...(readbackError ? { readbackError } : {}),
  };
  if (!applied) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `attribute ${primitiveId} did not take the requested move `
        + `(${mismatched.map((m) => `${m.field}: expected ${JSON.stringify(m.expected)}, `
          + `read back ${JSON.stringify(m.actual)}`).join('; ')})`
        + (modifyError ? `; modify reported ${modifyError}` : ''),
      result,
    );
  }
  return {
    ...result,
    ...(returned == null
      ? {
        note: 'modify returned undefined, but a fresh get() read back every requested field '
          + '— the move landed anyway',
      }
      : {}),
    ...(modifyError
      ? { note: 'modify threw, but a fresh get() confirms the requested fields — not a failure' }
      : {}),
  };
};

/** `createNetFlag` accepts exactly these kinds. */
const NET_FLAG_KINDS = new Set(['Power', 'Ground', 'AnalogGround', 'ProtectGround']);

/**
 * `sch.place_text` — a free text primitive, **decoration only**.
 *
 * The naming-strategy decision (006b revision 3, sanctioned by xianyuyijinban): the
 * only API that creates a *real* net label is `createNetLabel`, and on the
 * measured host (3.2.186) it can never settle — the type package marks it
 * *ADD since EDA v4*. The fallback that keeps a schematic **readable** is a
 * plain text primitive next to the wire: it draws the net name where a human
 * expects to read it, and it is *not* an electrical object.
 *
 * The caller must present it as what it is. It is deliberately a separate
 * action rather than a stealth mode inside `place_netlabel`, so the report can
 * say "signal names are text, not native labels" without anyone having to
 * infer it, and so nothing can quietly mistake it for a connectivity carrier.
 *
 * `alignMode` defaults to LEFT_MIDDLE (2) — the text starts at the anchor,
 * which is how a net name reads beside a wire; the anchor itself is the wire
 * point the caller computed.
 */
export const schPlaceText: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const content = typeof params.content === 'string' ? params.content : '';
  if (!content) throw new ActionError('BAD_REQUEST', 'sch.place_text needs params.content');
  const rotation = Number.isFinite(Number(params.rotation)) ? Number(params.rotation) : 0;
  const color = typeof params.color === 'string' && params.color ? params.color : null;
  const fontSize = Number.isFinite(Number(params.fontSize)) ? Number(params.fontSize) : null;

  const created: any = await settle(
    requireFn(eda, 'sch_PrimitiveText.create')(
      x,
      y,
      content,
      rotation,
      color,
      null,
      fontSize,
      false,
      false,
      false,
    ),
  );
  if (!created) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the editor refused the text ${JSON.stringify(content)} at (${x}, ${y})`,
      { content, x, y },
    );
  }
  const uuid = await getState(created, 'PrimitiveId');
  // 572B-1: read the text back by id and compare coordinates against the request.
  // A host that cannot be re-read answers `landed: null` (UNKNOWN), because
  // "no read" is not "not there".
  const requested = { x, y, rotation, content };
  const read = uuid == null
    ? { primitive: null, why: 'the host returned no PrimitiveId, so the text cannot be re-read' }
    : await readPrimitive(eda, 'sch_PrimitiveText', String(uuid));
  let readback: ReadbackVerdict & { placed?: { x: number | null; y: number | null } };
  if (!read.primitive) {
    readback = {
      landed: null,
      basis: 'the text was created but cannot be re-read by id, so whether it landed is UNKNOWN',
      readError: read.why,
    };
  } else {
    const px = await numberState(read.primitive, 'X');
    const py = await numberState(read.primitive, 'Y');
    const delta = px !== null && py !== null
      ? Math.max(Math.abs(px - x), Math.abs(py - y))
      : null;
    if (delta === null) {
      readback = {
        landed: null,
        placed: { x: px, y: py },
        basis: 'the text was re-read but carries no readable coordinates, so where it landed '
          + 'is UNKNOWN',
        readError: 'no numeric X/Y on the primitive',
      };
    } else {
      readback = {
        landed: delta <= READBACK_TOLERANCE,
        placed: { x: px, y: py },
        basis: delta <= READBACK_TOLERANCE
          ? `read back by id; the anchor is within ${delta} of the request`
          : `read back by id; the anchor is ${delta} away from the request`,
      };
    }
  }
  if (readback.landed === false) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the text ${JSON.stringify(content)} was reported created at (${x}, ${y}) but its `
        + `read-back puts it at (${readback.placed?.x}, ${readback.placed?.y}) — `
        + `${readback.basis}`,
      { uuid: uuid == null ? null : String(uuid), content, requested, landed: false, readbackMismatch: true, readback },
    );
  }
  return {
    uuid: uuid == null ? null : String(uuid),
    content,
    // Stated on every response: this object carries no connectivity. A report
    // that renders signal names this way must say so.
    decorative: true,
    landed: readback.landed,
    readback,
  };
};

/**
 * `sch.place_power` — a power / ground net flag.
 *
 * `createNetFlag` places a real library component under the hood, so the
 * result participates in the netlist exactly like the golden board's own
 * power symbols — which is why this is a first-class action rather than a
 * net label alias.
 */
export const schPlacePower: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const kind = typeof params.kind === 'string' ? params.kind : '';
  if (!NET_FLAG_KINDS.has(kind)) {
    throw new ActionError(
      'BAD_REQUEST',
      `sch.place_power needs params.kind in ${[...NET_FLAG_KINDS].join(' | ')}`,
    );
  }
  const net = typeof params.net === 'string' ? params.net.trim() : '';
  if (!net) throw new ActionError('BAD_REQUEST', 'sch.place_power needs params.net');
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const rotation = Number.isFinite(Number(params.rotation)) ? Number(params.rotation) : 0;
  const mirror = params.mirror === true;
  const created: any = await settle(
    requireFn(eda, 'sch_PrimitiveComponent.createNetFlag')(
      kind,
      net,
      x,
      y,
      rotation,
      mirror,
    ),
  );
  if (!created) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the editor refused the ${kind} flag for net ${net} at (${x}, ${y})`,
      { kind, net },
    );
  }
  const uuid = await getState(created, 'PrimitiveId');
  const requested = { kind, net, x, y };
  // 572B-2: without a `PrimitiveId` the flag cannot be re-read at all, so nothing
  // here is a placement. The answer stays a success (old callers still get their
  // `uuid: null`) but it is explicitly UNVERIFIED — never "landed".
  if (uuid == null) {
    return {
      uuid: null,
      landed: null,
      unverified: true,
      requested,
      readback: { net, x, y, verified: false },
      basis: 'createNetFlag returned no PrimitiveId, so the flag could not be re-read; '
        + 'whether it landed is UNVERIFIED — do not count it as placed, and do not retry blind',
    };
  }
  const read = await readPrimitive(eda, 'sch_PrimitiveComponent', String(uuid));
  if (!read.primitive) {
    return {
      uuid: String(uuid),
      landed: null,
      unverified: true,
      requested,
      readback: { net, x, y, verified: false },
      basis: 'the flag was created but cannot be re-read by id, so whether it, and its net, '
        + 'landed is UNKNOWN — do not count it as placed, and do not retry blind',
      readError: read.why,
    };
  }
  const placedNetRaw = await getState(read.primitive, 'Net');
  const placedNet = typeof placedNetRaw === 'string' && placedNetRaw ? placedNetRaw : null;
  const px = await numberState(read.primitive, 'X');
  const py = await numberState(read.primitive, 'Y');
  const delta = px !== null && py !== null
    ? Math.max(Math.abs(px - x), Math.abs(py - y))
    : null;
  const netMismatch = placedNet !== null && placedNet !== net;
  const coordMismatch = delta !== null && delta > READBACK_TOLERANCE;
  if (netMismatch || coordMismatch) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the ${kind} flag ${String(uuid)} was reported created but its read-back disagrees: `
        + `${netMismatch ? `net ${JSON.stringify(placedNet)} ≠ ${JSON.stringify(net)}` : ''}`
        + `${netMismatch && coordMismatch ? '; ' : ''}`
        + `${coordMismatch ? `placed (${px},${py}) vs requested (${x},${y})` : ''}`,
      {
        uuid: String(uuid),
        requested,
        landed: false,
        readbackMismatch: true,
        readback: { net: placedNet, x: px, y: py, verified: false, maxDelta: delta },
      },
    );
  }
  const verified = delta !== null && delta <= READBACK_TOLERANCE && !netMismatch;
  return {
    uuid: String(uuid),
    // `true` only when a fresh read put the flag where it was asked; `null` when
    // the read worked but neither net nor coordinates could be compared.
    landed: verified ? true : null,
    ...(verified ? {} : { unverified: true }),
    requested,
    readback: { net: placedNet, x: px, y: py, verified },
    basis: verified
      ? `read back by id; ${placedNet === null ? 'net unreadable' : `net ${placedNet}`}, `
        + `coordinates within ${delta} of the request`
      : 'the flag was re-read but neither its net nor its coordinates could be compared with '
        + 'the request, so that it landed as asked is UNVERIFIED',
  };
};

/** `createNetPort` accepts exactly these directions. */
const NET_PORT_DIRECTIONS = new Set(['IN', 'OUT', 'BI']);

/**
 * `sch.place_netport` — a net port carrying a net name.
 *
 * The naming workhorse of the draw flow: where `createNetLabel` hangs on
 * the measured host (see `schPlaceNetlabel`), a net port placed at a pin or
 * on a wire names the net through a real, supported component.
 */
export const schPlaceNetport: ActionHandler = async (params, eda) => {
  await guardPage(eda, params.pageUuid);
  const direction = typeof params.direction === 'string' ? params.direction : '';
  if (!NET_PORT_DIRECTIONS.has(direction)) {
    throw new ActionError(
      'BAD_REQUEST',
      `sch.place_netport needs params.direction in ${[...NET_PORT_DIRECTIONS].join(' | ')}`,
    );
  }
  const net = typeof params.net === 'string' ? params.net.trim() : '';
  if (!net) throw new ActionError('BAD_REQUEST', 'sch.place_netport needs params.net');
  const x = toCoord(params.x, 'x');
  const y = toCoord(params.y, 'y');
  const rotation = Number.isFinite(Number(params.rotation)) ? Number(params.rotation) : 0;
  const mirror = params.mirror === true;
  const created: any = await settle(
    requireFn(eda, 'sch_PrimitiveComponent.createNetPort')(
      direction,
      net,
      x,
      y,
      rotation,
      mirror,
    ),
  );
  if (!created) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the editor refused the ${direction} port for net ${net} at (${x}, ${y})`,
      { direction, net },
    );
  }
  const uuid = await getState(created, 'PrimitiveId');
  return { uuid: uuid == null ? null : String(uuid) };
};

/**
 * Pose-editing classes, per the offline type package (2026-09-20 read).
 *
 * Each entry maps a class to the pose keys its `modify` property object
 * actually accepts — `SCH_PrimitiveWire.modify` takes a `line`, not a pose,
 * and `PCB_PrimitivePour.modify` has no position at all, so a request naming
 * a primitive of those classes is a structural refusal, not a best effort.
 * `mirror` exists only where the type package declares it (schematic
 * components); passing it elsewhere would be silently dropped or rejected,
 * so it is filtered out per class here. Attribute primitives are absent from
 * both tables (see `SCH_DELETE_CLASSES`): a class the delete flow cannot
 * address must not be movable either, or the two verbs disagree about what
 * exists.
 */
const POSE_CLASSES: Record<string, string[]> = {
  sch_PrimitiveComponent: ['x', 'y', 'rotation', 'mirror'],
  sch_PrimitiveText: ['x', 'y', 'rotation'],
  sch_PrimitivePin: ['x', 'y', 'rotation'],
  pcb_PrimitiveComponent: ['x', 'y', 'rotation'],
  pcb_PrimitiveVia: ['x', 'y'],
  pcb_PrimitivePad: ['x', 'y', 'rotation'],
};

/**
 * Classes the delete actions dispatch to. `sch_PrimitiveAttribute` is
 * **excluded on purpose**: its type-package `delete()` takes no primitive id
 * (`delete(): boolean` — it deletes whatever the editor has selected), so it
 * cannot be addressed the way this contract requires; a probe of it is a
 * measurement of a different operation. Everything else here declares
 * `delete(primitiveIds: string | string[])`.
 */
const SCH_DELETE_CLASSES = [
  'sch_PrimitiveComponent',
  'sch_PrimitiveWire',
  'sch_PrimitiveText',
  'sch_PrimitivePin',
];
const PCB_DELETE_CLASSES = [
  'pcb_PrimitiveComponent',
  'pcb_PrimitiveLine',
  'pcb_PrimitiveVia',
  'pcb_PrimitivePad',
  'pcb_PrimitivePour',
];

/**
 * One `getAllPrimitiveId()` per class, joined into an id -> class index.
 *
 * The enumeration is the *authority* on what a page holds: an id absent from
 * the index is `notFound` in the caller's report, and a class whose namespace
 * or `getAllPrimitiveId` is missing fails the whole action structurally —
 * a half-built index would dress "the API is gone" up as "the id was wrong".
 */
async function buildIdIndex(
  eda: Eda,
  classes: string[],
  action: string,
): Promise<Map<string, string>> {
  const index = new Map<string, string>();
  for (const ns of classes) {
    const getAllIds = requireFn(eda, `${ns}.getAllPrimitiveId`);
    let ids: unknown;
    try {
      ids = await settle(getAllIds());
    } catch (error) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `${action}: enumerating ${ns}.getAllPrimitiveId failed — ${String(
          (error as Error)?.message ?? error,
        )}`,
        { namespace: ns },
      );
    }
    if (!Array.isArray(ids)) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `${action}: ${ns}.getAllPrimitiveId returned ${typeof ids}, not an array`,
        { namespace: ns },
      );
    }
    for (const id of ids) {
      const key = String(id);
      // First class to claim an id wins: a collision would mean the host
      // handed the same id out twice, which is its bug to confess — and
      // deleting either way hits the same primitive.
      if (!index.has(key)) index.set(key, ns);
    }
  }
  return index;
}

/** PCB-side page guard: same contract as `guardPage`, different document. */
async function guardPcb(eda: Eda, expected: unknown): Promise<void> {
  if (typeof expected !== 'string' || !expected) return;
  const current: any = await settle(
    requireFn(eda, 'dmt_Pcb.getCurrentPcbInfo')(),
  );
  const uuid = plainGet(current, 'uuid');
  if (uuid !== expected) {
    throw new ActionError(
      'PAGE_MISMATCH',
      `the focused PCB is ${uuid == null ? '(none)' : String(uuid)}, not ${expected} — refusing to edit`,
      { expected, actual: uuid == null ? null : String(uuid) },
    );
  }
}

/**
 * Read a primitive's pose off the object `get()` hands back, for the
 * before/after report. Every field is independent: a host that hides one
 * getter yields `null` for that field, not a failed modification.
 */
function readPose(obj: any): { x: unknown; y: unknown; rotation: unknown; mirror: unknown } {
  const read = (name: string): unknown => {
    const viaState = obj ? `getState_${name}` : '';
    if (viaState && typeof obj[viaState] === 'function') {
      try {
        return obj[viaState]();
      } catch {
        return null;
      }
    }
    const plain = plainGet(obj, name);
    return plain === undefined ? null : plain;
  };
  return { x: read('X'), y: read('Y'), rotation: read('Rotation'), mirror: read('Mirror') };
}

/**
 * `sch.delete_primitives` / `pcb.delete_primitives` — delete by id, honestly.
 *
 * `params.pageUuid` is the focused-document guard (a mismatch is a
 * PAGE_MISMATCH refusal); `params.primitiveIds` is a list of primitive ids.
 * The handler builds the page's id index across the dispatch classes, then
 * deletes **one id per host call** — the type package's array form returns a
 * single `boolean` for the whole batch, which cannot report a partial
 * failure, and this contract prefers honest per-id results over batch speed.
 *
 * Returns `{deleted, notFound, failed}`: `deleted` are the ids the host
 * confirmed, `notFound` are ids the page's index never held (including ids
 * of classes the type package cannot address — e.g. schematic attributes,
 * see `SCH_DELETE_CLASSES`), and `failed` carries per-id host refusals. A
 * partial result is a *successful* action; only a broken enumeration or a
 * missing page guard target throws.
 */
function makeDeletePrimitives(classes: string[], label: string): ActionHandler {
  return async (params, eda) => {
    const guard = classes[0].startsWith('sch_') ? guardPage : guardPcb;
    await guard(eda, params.pageUuid);
    const raw = params.primitiveIds;
    if (raw !== undefined && !Array.isArray(raw)) {
      throw new ActionError(
        'BAD_REQUEST',
        `${label} needs params.primitiveIds as an array of primitive ids`,
      );
    }
    const ids = (raw ?? []).map((v) => String(v ?? '')).filter(Boolean);
    if (!ids.length) return { deleted: [], notFound: [], failed: [] };
    const index = await buildIdIndex(eda, classes, label);
    const deleted: string[] = [];
    const notFound: string[] = [];
    const failed: Array<{ id: string; reason: string }> = [];
    for (const id of ids) {
      const ns = index.get(id);
      if (!ns) {
        notFound.push(id);
        continue;
      }
      const del = requireFn(eda, `${ns}.delete`);
      try {
        const ok = await settle(del(id));
        if (ok === true) deleted.push(id);
        else failed.push({ id, reason: `delete returned ${String(ok)}` });
      } catch (error) {
        failed.push({
          id,
          reason: String((error as Error)?.message ?? error),
        });
      }
    }
    return { deleted, notFound, failed };
  };
}

export const schDeletePrimitives = makeDeletePrimitives(
  SCH_DELETE_CLASSES,
  'sch.delete_primitives',
);
export const pcbDeletePrimitives = makeDeletePrimitives(
  PCB_DELETE_CLASSES,
  'pcb.delete_primitives',
);

const POSE_KEYS = ['x', 'y', 'rotation', 'mirror'] as const;

/**
 * Collect the pose fields the caller actually supplied, restricted to what
 * the target class accepts. Returns `null` when nothing applicable was
 * requested — "move it nowhere" is a caller bug, not an edit.
 */
function poseProperty(
  ns: string,
  params: Record<string, unknown>,
): Record<string, unknown> | null {
  const allowed = POSE_CLASSES[ns];
  const out: Record<string, unknown> = {};
  for (const key of POSE_KEYS) {
    if (params[key] === undefined) continue;
    if (!allowed.includes(key)) {
      throw new ActionError(
        'BAD_REQUEST',
        `${ns} has no ${key} in its modify property — its pose is ${allowed.join(', ')}`,
        { namespace: ns, key },
      );
    }
    if (key === 'mirror') out.mirror = params.mirror === true;
    else if (key === 'rotation') {
      const rotation = Number(params.rotation);
      if (!Number.isFinite(rotation)) {
        throw new ActionError('BAD_REQUEST', `rotation must be a number, got ${String(params.rotation)}`);
      }
      out.rotation = rotation;
    } else {
      const coord = Number(params[key]);
      if (!Number.isFinite(coord)) {
        throw new ActionError('BAD_REQUEST', `${key} must be a number, got ${String(params[key])}`);
      }
      out[key] = coord;
    }
  }
  return Object.keys(out).length ? out : null;
}

/**
 * `sch.modify_primitive` / `pcb.modify_primitive` — move / rotate / mirror by
 * id, nothing else.
 *
 * Only pose is exposed on purpose: value/designator edits have
 * `sch.set_component_attribute`, and folding them here would duplicate that
 * gate. The class comes from the page's id index (never guessed), the
 * property keys are filtered through `POSE_CLASSES` — a wire, for instance,
 * has no pose in the type package (`modify` takes a `line`) and naming one
 * is a structural refusal. The action reads the pose before and after the
 * host call and returns both, so the caller can verify what moved without a
 * second read.
 */
function makeModifyPrimitive(label: string, schematic: boolean): ActionHandler {
  return async (params, eda) => {
    if (schematic) await guardPage(eda, params.pageUuid);
    else await guardPcb(eda, params.pageUuid);
    const id = typeof params.primitiveId === 'string' ? params.primitiveId : '';
    if (!id) {
      throw new ActionError('BAD_REQUEST', `${label} needs params.primitiveId`);
    }
    // The index walks the *deletable* classes too, on purpose: a wire exists
    // on the page even though it has no pose, and the honest answer to "move
    // this wire" is "that class cannot be moved", not "no such primitive".
    const deletable = schematic ? SCH_DELETE_CLASSES : PCB_DELETE_CLASSES;
    const classes = [...new Set([...deletable, ...Object.keys(POSE_CLASSES).filter((ns) =>
      schematic ? ns.startsWith('sch_') : ns.startsWith('pcb_'),
    )])];
    const index = await buildIdIndex(eda, classes, label);
    const ns = index.get(id);
    if (!ns) {
      throw new ActionError(
        'NOT_FOUND',
        `${label}: no primitive ${id} on the guarded page`,
        { primitiveId: id },
      );
    }
    if (!POSE_CLASSES[ns]) {
      throw new ActionError(
        'BAD_REQUEST',
        `${label}: ${ns} has no pose semantics in the type package — modify is not a move`,
        { namespace: ns, primitiveId: id },
      );
    }
    const property = poseProperty(ns, params);
    if (!property) {
      throw new ActionError(
        'BAD_REQUEST',
        `${label} needs at least one of x / y / rotation / mirror`,
      );
    }
    const mod = requireFn(eda, `${ns}.modify`);
    const beforeObj: any = await settle(requireFn(eda, `${ns}.get`)(id));
    if (!beforeObj) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `${label}: ${ns}.get(${id}) returned nothing before the modify`,
        { namespace: ns, primitiveId: id },
      );
    }
    const before = readPose(beforeObj);
    const afterObj: any = await settle(mod(id, property));
    if (!afterObj) {
      throw new ActionError(
        'CONNECTOR_ERROR',
        `${label}: the editor refused the modify (${ns} ${JSON.stringify(property)})`,
        { namespace: ns, property },
      );
    }
    const after = readPose(afterObj);
    return { before, after };
  };
}

export const schModifyPrimitive = makeModifyPrimitive('sch.modify_primitive', true);
export const pcbModifyPrimitive = makeModifyPrimitive('pcb.modify_primitive', false);

/**
 * The project's page table, read strictly enough to be *evidence*.
 *
 * `readDocItems` folds both "the enumeration threw" and "it answered something
 * that is not a list" into `[]`, which is right for a listing and wrong for a
 * read-back: `[]` after a delete would read as "every page is gone", so a host
 * that answered nothing would be confirmed as having deleted everything. Here
 * a failure is `error` and an empty **project** is a list of length zero — the
 * same distinction `doc.rename` draws with `problems`, made explicit because
 * the delete's success shape is a set comparison.
 */
async function readPageTable(
  eda: Eda,
): Promise<{ pages: Array<Record<string, unknown>>; error: string | null }> {
  let value: unknown;
  try {
    value = await settle(requireFn(eda, 'dmt_Schematic.getAllSchematicPagesInfo')());
  } catch (error) {
    return {
      pages: [],
      error: `getAllSchematicPagesInfo() threw: ${String((error as Error)?.message ?? error)}`,
    };
  }
  if (!Array.isArray(value)) {
    return {
      pages: [],
      error: `getAllSchematicPagesInfo() returned ${describeHostAnswer(value)}, not a list`,
    };
  }
  const pages: Array<Record<string, unknown>> = [];
  const seen = new Set<string>();
  for (const item of value) {
    const uuid = plainGet(item, 'uuid');
    if (typeof uuid !== 'string' || !uuid) {
      return { pages: [], error: 'a page row in the listing carries no uuid' };
    }
    if (seen.has(uuid)) {
      return { pages: [], error: `the listing names page ${uuid} more than once` };
    }
    seen.add(uuid);
    pages.push({ uuid, name: plainGet(item, 'name') });
  }
  return { pages, error: null };
}

/**
 * `doc.delete_page` — remove a schematic page by uuid (012 S4).
 *
 * The cleanup half of the scratch-page flow: `sch.doc.new` creates one, work
 * happens on it, and the page itself has to go when the work is done. The
 * uuid must be one the project actually lists — an unknown uuid is NOT_FOUND,
 * never a silent no-op — and the host's own `deleteSchematicPage` decides the
 * rest (it refuses the last page of a schematic, measured behaviour).
 *
 * `deleteSchematicPage() === true` is a **claim**, not the answer (566-D-3):
 * a host that answers `true` and deletes nothing, or deletes a different page,
 * would otherwise be reported as a successful deletion of the page asked for.
 * So the deletion is read back from the editor's own table, and success means
 * the table now holds exactly what it held before, minus the one page — which
 * names "nothing happened" and "something extra happened" as different
 * failures instead of hiding both behind one boolean. An unreadable or
 * malformed read-back is a failure too: unconfirmed is not confirmed.
 */
export const docDeletePage: ActionHandler = async (params, eda) => {
  const uuid = typeof params.pageUuid === 'string' ? params.pageUuid.trim() : '';
  if (!uuid) {
    throw new ActionError('BAD_REQUEST', 'doc.delete_page needs params.pageUuid');
  }
  const before = await readPageTable(eda);
  if (before.error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `doc.delete_page: the project's page table could not be read (${before.error}), `
        + `so ${uuid} cannot be identified and nothing was deleted`,
      { pageUuid: uuid, confirmed: false, readBack: null, readBackError: before.error },
    );
  }
  const page = before.pages.find((item) => item.uuid === uuid);
  if (!page) {
    throw new ActionError(
      'NOT_FOUND',
      `doc.delete_page: ${uuid} is not a page of the current project`,
      { pageUuid: uuid, knownPages: before.pages.map((item) => item.uuid) },
    );
  }
  const name = typeof page.name === 'string' ? page.name : '';
  const answer = await settle(
    requireFn(eda, 'dmt_Schematic.deleteSchematicPage')(uuid),
  );
  const after = await readPageTable(eda);

  const remaining = after.pages.map((item) => item.uuid);
  const expected = before.pages.map((item) => item.uuid).filter((known) => known !== uuid);
  const targetPresent = remaining.includes(uuid);
  const missing = expected.filter((known) => !remaining.includes(known));
  const unexpected = remaining.filter((known) => !expected.includes(known));
  const confirmed = !after.error && !targetPresent && !missing.length && !unexpected.length;
  const evidence = {
    pageUuid: uuid,
    name,
    call: 'dmt_Schematic.deleteSchematicPage',
    hostAnswer: describeHostAnswer(answer),
    confirmed,
    targetPresent,
    missing,
    unexpected,
    readBack: after.error ? null : { pagePresent: targetPresent, remaining },
    ...(after.error ? { readBackError: after.error } : {}),
  };

  if (confirmed) {
    return {
      deleted: true,
      pageUuid: uuid,
      name,
      confirmed: true,
      readBack: { pagePresent: false, remaining },
    };
  }

  if (answer !== true) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the editor refused to delete page ${name || uuid}`,
      evidence,
    );
  }
  if (after.error) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `deleteSchematicPage(${uuid}) answered true, and the project's page table could not be `
        + `read back (${after.error}), so the deletion cannot be confirmed`,
      evidence,
    );
  }
  if (targetPresent) {
    const also = missing.length
      ? `, and the table also lost ${JSON.stringify(missing)}`
      : '';
    throw new ActionError(
      'CONNECTOR_ERROR',
      `deleteSchematicPage(${uuid}) answered true but page ${name || uuid} is still in the `
        + `project's page table — the page that was asked for is still there${also}`,
      evidence,
    );
  }
  throw new ActionError(
    'CONNECTOR_ERROR',
    `deleteSchematicPage(${uuid}) answered true, but the page table is not the one before the `
      + `call minus that page: missing ${JSON.stringify(missing)}, `
      + `unexpected ${JSON.stringify(unexpected)}`,
    evidence,
  );
};

// --------------------------------------------------------------------------
// 012 §六: `export.fab` — the fab bundle (Gerber + pick-and-place + BOM)
// --------------------------------------------------------------------------

/**
 * One vendor's gerber arguments, named after the declaration.
 *
 * `getGerberFile(fileName, colorSilkscreen, unit, digitalFormat, other, layers,
 * objects)` is positional, so this object is spread into the call at exactly
 * one place instead of being unpacked by position in several. `unit` stays a
 * plain string because `ESYS_Unit` is a string enum (`MILLIMETER = 'mm'`), so
 * the wire value and the enum value are the same bytes.
 */
type FabGerberArgs = {
  fileName: string;
  colorSilkscreen: boolean;
  unit: string;
  digitalFormat: { integerNumber: number; decimalNumber: number };
  other: {
    metallicDrillingInformation: boolean;
    nonMetallicDrillingInformation: boolean;
    drillTable: boolean;
    flyingProbeTestingFile: boolean;
  };
  layers?: Array<{ layerId: string; isMirror: boolean }>;
  objects?: string[];
};

/** One row of the BOM's column spec (`IPCB_BomPropertiesTableColumns`). */
type FabBomColumn = {
  property: string;
  title: string;
  sort: null | 'asc' | 'desc';
  group: null | 'Yes' | 'No';
  orderWeight: number;
};

type FabVendorPreset = {
  summary: string;
  gerber: FabGerberArgs;
  pickAndPlace: { fileName: string; fileType: 'csv' | 'xlsx'; unit: string };
  bom: {
    fileName: string;
    fileType: 'csv' | 'xlsx';
    filterOptions: Array<{ property: string; includeValue: boolean | string }>;
    statistics: string[];
    columns: FabBomColumn[];
  };
};

/**
 * The BOM's column set — every column a fab house or a buyer reads.
 *
 * **One list**, and both of `getBomFile`'s column arguments are derived from it:
 * the two counting columns become `statistics` and every other column becomes
 * `property`, so the host is told about exactly the columns that are asked for
 * and about none of them twice. Heavier `orderWeight` sorts left, which is the
 * documented meaning. See {@link FAB_BOM_STATISTICS} for why the split is not
 * cosmetic.
 *
 * The names are the component properties *this host* reports (measured in the
 * netlist export, 2026-09-15: `Supplier Part` carries the LCSC code,
 * `Manufacturer Part` the MPN, `JLCPCB Part Class` Basic/Extended), plus the
 * two the type package's own example uses for the counting columns (`No.`,
 * `Quantity`). Whether the host accepts every one of them is a **machine**
 * question — see the manifest note this action attaches; the point of keeping
 * them in one list is that the answer changes one place.
 */
const FAB_BOM_COLUMNS: FabBomColumn[] = [
  { property: 'No.', title: '序号', sort: 'asc', group: null, orderWeight: 100 },
  { property: 'Designator', title: '位号', sort: 'asc', group: 'No', orderWeight: 90 },
  { property: 'Quantity', title: '数量', sort: 'desc', group: 'Yes', orderWeight: 80 },
  { property: 'Value', title: '值', sort: 'asc', group: 'Yes', orderWeight: 70 },
  { property: 'Name', title: '器件名称', sort: 'asc', group: 'Yes', orderWeight: 60 },
  { property: 'Device', title: '器件', sort: null, group: 'Yes', orderWeight: 55 },
  { property: 'Footprint', title: '封装', sort: null, group: 'Yes', orderWeight: 50 },
  { property: 'Manufacturer Part', title: '制造商料号', sort: null, group: 'Yes', orderWeight: 40 },
  { property: 'Manufacturer', title: '制造商', sort: null, group: 'Yes', orderWeight: 35 },
  { property: 'Supplier Part', title: '立创编号', sort: null, group: 'Yes', orderWeight: 30 },
  { property: 'Supplier', title: '供应商', sort: null, group: 'Yes', orderWeight: 25 },
  { property: 'Supplier Footprint', title: '供应商封装', sort: null, group: 'Yes', orderWeight: 20 },
  { property: 'JLCPCB Part Class', title: 'JLC 类别', sort: null, group: 'Yes', orderWeight: 15 },
  { property: 'Datasheet', title: '数据手册', sort: null, group: 'Yes', orderWeight: 10 },
  { property: 'Description', title: '描述', sort: null, group: 'Yes', orderWeight: 5 },
];

/**
 * The columns the BOM API takes as **statistics** rather than as attributes.
 *
 * The declaration has two arguments for one column set, and the host's
 * implementation is why the two are not interchangeable: `statistics` entries go
 * through `hne`, which rewrites `'No.'` into the `'Number'` column the BOM
 * engine numbers, while a `property` entry keeps the literal `'No.'`. The host
 * then builds the table from `statistics + property` and does **not**
 * deduplicate (`api.js` `getBomFile`) — so sending the counting columns in both
 * arguments produced a **17-column header for a 15-column preset** (measured
 * 2026-09-21): `序号`/`Number` and `数量`/`Quantity` each arrived twice.
 *
 * Dropping `statistics` instead would be worse than untidy: the column pass
 * refuses the whole call when a column's property is in neither list
 * (`p.includes(m.property) … else return`), and `'No.'` only becomes `'Number'`
 * — the value that pass looks for — on this path. No `statistics`, no BOM file
 * at all.
 */
const FAB_BOM_STATISTICS = ['No.', 'Quantity'];

/**
 * The `property` argument: the columns that are attributes, in column order.
 *
 * Derived from {@link FAB_BOM_COLUMNS} rather than written out, and kept
 * **disjoint** from {@link FAB_BOM_STATISTICS}: the union of the two is exactly
 * the columns the preset asks for, which is the check the host runs for every
 * column it is handed, and neither list repeats an entry of the other.
 */
const FAB_BOM_PROPERTY = FAB_BOM_COLUMNS
  .map((column) => column.property)
  .filter((property) => !FAB_BOM_STATISTICS.includes(property));

/**
 * Vendor presets, keyed by the `vendor` parameter.
 *
 * `generic` is the only one with a preset (012v2 §六): metric 4:5 gerber with
 * the drill table on, a CSV pick-and-place in millimetres, and a CSV BOM with
 * every column. **`colorSilkscreen: false`** because the coloured silkscreen
 * file is a JLC-specific extra ("嘉立创专用文件" in the declaration) that other
 * fab houses do not want in the zip.
 *
 * `layers`/`objects` are deliberately **absent** from the gerber preset: their
 * declared default is the editor's own one-click export set (the layers the
 * board really uses, plus the drill layers), which is what a fab house expects.
 * Pinning an explicit layer list here without a machine run would be a guess
 * dressed as a decision; `params.gerber.layers` overrides it when a vendor
 * wants an exact list.
 */
const FAB_VENDORS: Record<string, FabVendorPreset> = {
  generic: {
    summary: 'generic fab house: metric 4:5 gerber (drill table on), CSV P&P in mm, CSV BOM with every column',
    gerber: {
      // The name carries its own suffix because the host echoes this string
      // back as the file's name (`api.js`: `new File([data], t || c.fileName)`)
      // — a bare `fab_gerber` reached disk with no extension at all (measured
      // 2026-09-21).
      fileName: 'fab_gerber.zip',
      colorSilkscreen: false,
      unit: 'mm',
      digitalFormat: { integerNumber: 4, decimalNumber: 5 },
      other: {
        metallicDrillingInformation: true,
        nonMetallicDrillingInformation: true,
        drillTable: true,
        flyingProbeTestingFile: false,
      },
    },
    // Same echo as the gerber name — `new File([blobData], r)` — so the suffix
    // has to be here too.
    pickAndPlace: { fileName: 'fab_pick_and_place.csv', fileType: 'csv', unit: 'mm' },
    bom: {
      // No suffix here, unlike the other two: this is the one name the host
      // makes itself (`new File([data], fileName + '.' + fileType)`), so
      // `fab_bom` lands as `fab_bom.csv`. Putting `.csv` here would produce
      // `fab_bom.csv.csv` (measured 2026-09-21).
      fileName: 'fab_bom',
      fileType: 'csv',
      // `includeValue` is the value the host filters **against** — the rule
      // leaves a row *out* when the part's property matches it. That is the
      // opposite of what the parameter's name suggests, and the type package's
      // own example (`includeValue: 'yes'`) therefore drops every part that is
      // in the BOM: with it, the 122-component board came back as a
      // header-only CSV (measured on 2026-09-21). `'no'` is the editor's own
      // default for this rule and keeps them.
      //
      // Evidence, all from the host's own code shipped in D:/lceda-pro: the
      // wrapper maps our entries onto `filterRules`
      // (`api.js` `mne`/`gne`, which also coerces any value but `'yes'` to
      // `'no'`), and the BOM builder drops a row whenever the rule matches
      // (`pro-sch` `attrsGroup2` → `verify`, `if (... n.test(e[t])) return
      // false`). `api.js` starts from `[{attr:'Add into BOM', rule:'no',
      // checked:true}, {attr:'Convert to PCB', rule:'no', checked:false}]`.
      //
      // One rule, not two: "Convert to PCB" is left unchecked by the host's own
      // default, because on a PCB-side BOM every part is on the board by
      // construction — the row it would drop is not the row a fab house reads.
      filterOptions: [{ property: 'Add into BOM', includeValue: 'no' }],
      // The counting columns go here and nowhere else, and every other column
      // goes in the `property` argument derived from `FAB_BOM_COLUMNS` — sending
      // one column in both is what doubled the header (see
      // {@link FAB_BOM_STATISTICS}).
      statistics: FAB_BOM_STATISTICS,
      columns: FAB_BOM_COLUMNS,
    },
  },
};

/**
 * Vendors the catalogue reserves a slot for but has no preset for yet.
 *
 * Kept apart from the preset table so a caller asking for one gets "the slot
 * exists, the preset does not" instead of "unknown vendor" — the two are
 * different facts and the second one would be a lie (012v2 §六: 捷配留配置位).
 */
const FAB_PENDING_VENDORS: Record<string, string> = {
  jiepei: 'the 捷配 preset is a reserved slot: it needs a sample BOM/template from xianyuyijinban before its columns can be written (012v2 open question)',
};

/** `ESYS_Unit`'s declared members, for validating a `unit` override. */
const FAB_UNITS = ['mm', 'cm', 'dm', 'm', 'inch', 'in', 'mil'];

/** Keys `params.gerber` may override — anything else is a typo, not a setting. */
const FAB_GERBER_OVERRIDE_KEYS = [
  'fileName', 'colorSilkscreen', 'unit', 'digitalFormat', 'other', 'layers', 'objects',
];

/**
 * Keys `params.bom` may override, under the same allowlist discipline.
 *
 * One key wide, and for a measured reason: `filterOptions` is the argument whose
 * meaning the declaration gets wrong (see the preset's comment), so a caller
 * with a different BOM rule — or one measuring this host — needs a way to say
 * so without a rebuild. `null` is the third value and means "send nothing at
 * all", which is not the same as `[]`: the host then keeps its own default
 * rules rather than being handed an empty list that happens to look the same.
 * The list grows when a caller has a reason; it does not grow to be symmetric
 * with `params.gerber`.
 */
const FAB_BOM_OVERRIDE_KEYS = ['filterOptions'];

/**
 * Per-file deadline for the three export calls.
 *
 * Same lesson as `export.render`: the host **drops an argument it dislikes
 * without rejecting**, so the awaited promise never settles and the action slot
 * is held forever. Each of the three calls therefore races its own deadline and
 * reports a per-file `TIMEOUT`; the other two files still come back. 60 s is
 * the editor's own "export manufacture data" order of magnitude for a small
 * board, and the daemon's `FAB_TIMEOUT` (240 s) sits above 3 × this.
 */
const FAB_CALL_TIMEOUT_MS = 60_000;

/** The payload for one fab file, as the wire carries it. */
type FabFilePayload = {
  role: string;
  name: string;
  mime: string;
  bytes: number;
  data: string;
  sourceName: string;
};

/**
 * Race one host call against a deadline, failing with a typed TIMEOUT.
 *
 * Used by every host call in this section, because they share the failure the
 * `export.render` probe found: an argument the host dislikes is *dropped*, not
 * rejected, so the promise never settles and the action slot is held until the
 * daemon gives up — an answer nobody can act on, instead of a named failure.
 * `hint` carries what the caller should do about it.
 */
function raceHostCall<T>(call: Promise<T>, label: string, ms: number, hint = ''): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(
      () =>
        reject(
          new ActionError(
            'TIMEOUT',
            `${label} did not settle within ${ms} ms — the host swallowed the request `
              + `instead of rejecting it${hint ? `; ${hint}` : ''}`,
            { call: label, timeoutMs: ms },
          ),
        ),
      ms,
    );
    call.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

/**
 * `base` with `ext`, unless it already ends in it.
 *
 * The three files are not named the same way (measured 2026-09-21): gerber and
 * pick-and-place echo back the name they were handed, while the BOM's is the
 * host's own `fileName + '.' + fileType`. The preset names therefore carry their
 * suffixes, and this guard is what keeps a host that ever appends on its own
 * from producing `fab_bom.csv.csv`.
 */
function withSuffix(base: string, ext: string): string {
  return base.toLowerCase().endsWith(ext.toLowerCase()) ? base : `${base}${ext}`;
}

/**
 * A host `File` as base64 + metadata, or a thrown reason.
 *
 * A zero-byte file is a *failure*, not a small file: the editor answers with an
 * empty File when there is nothing to export, and handing that to a fab house
 * as a successful export is exactly the shape of error this project keeps
 * paying for. The bytes are also sniffed for the zip magic so a gerber export
 * that came back as an archive is named `.zip` instead of `.png`-style lies.
 */
async function readFabFile(
  file: any, role: string, base: string, ext: string, fallbackMime: string,
): Promise<FabFilePayload> {
  const arrayBuffer = readMember(file, 'arrayBuffer').value;
  if (typeof arrayBuffer !== 'function') {
    throw new Error('the returned file has no arrayBuffer() — its bytes cannot be read');
  }
  const bytes = new Uint8Array(await arrayBuffer.call(file));
  if (bytes.byteLength === 0) throw new Error('the editor returned an empty file');
  const zip = bytes.length > 1 && bytes[0] === 0x50 && bytes[1] === 0x4b;
  const given = readMember(file, 'name').value;
  // Path separators are stripped: this name becomes a path on the writing side,
  // and a host-provided name must never be able to climb out of `outDir`.
  const sourceName = typeof given === 'string' ? given.replace(/[\\/]+/g, '_').trim() : '';
  const type = readMember(file, 'type').value;
  return {
    role,
    name: sourceName || withSuffix(base, zip ? '.zip' : ext),
    mime: typeof type === 'string' && type ? type : fallbackMime,
    bytes: bytes.byteLength,
    data: bytesToBase64(bytes),
    sourceName,
  };
}

/**
 * `export.fab` — Gerber + pick-and-place + BOM in one call, plus the manifest.
 *
 * Why one action and not three: the three files are only useful together (a fab
 * house rejects a submission with a mismatched or missing piece), and one call
 * means one guard, one project/pcb stamp and one manifest for the set.
 *
 * **The connector does not write to `outDir`, and that is a measured limit, not
 * a shortcut.** The declaration offers `sys_FileSystem.saveFile(fileData,
 * fileName?)` — no directory argument; it goes through the browser download /
 * Electron save dialog, so it cannot honour a path. The reliable path is the
 * one `export.render` already uses: hand the bytes back as base64 and let the
 * caller (the daemon-side CLI) write them. `outDir` is therefore carried in the
 * parameters and recorded in the manifest, and the CLI is what creates it.
 *
 * Honest partial results: a file the host refuses, returns empty, or hangs on
 * is reported in `failed` while the others still come back (`partial: true`).
 * Only a *structural* absence throws — the namespace or one of the three
 * declared methods missing — and so does "all three failed", because an empty
 * bundle is not a bundle.
 *
 * **What the host actually does with the preset, measured 2026-09-21 on
 * 3.2.186** — this is why `params.bom` exists at all: the BOM's `filterOptions`
 * are *exclusion* rules (`includeValue` is the value that leaves a row out, so
 * the type package's own `'yes'` example exports an empty BOM — see the preset),
 * and the three names are not chosen the same way (gerber and P&P echo the name
 * they are handed, the BOM's is the host's own `fileName + '.' + fileType`).
 */
export const exportFab: ActionHandler = async (params, eda) => {
  const vendor = String(params?.vendor ?? 'generic').trim().toLowerCase();
  const preset = FAB_VENDORS[vendor];
  if (!preset) {
    const pending = FAB_PENDING_VENDORS[vendor];
    throw new ActionError(
      'BAD_REQUEST',
      pending
        ? `export.fab has no preset for vendor ${JSON.stringify(vendor)} yet — ${pending}`
        : `export.fab needs params.vendor to be one of ${Object.keys(FAB_VENDORS).join(' | ')} `
          + `(known-but-unimplemented: ${Object.keys(FAB_PENDING_VENDORS).join(', ') || 'none'}; `
          + `got ${JSON.stringify(params?.vendor)})`,
      { vendor, known: Object.keys(FAB_VENDORS), pending: Object.keys(FAB_PENDING_VENDORS) },
    );
  }
  const outDir = typeof params?.outDir === 'string' ? params.outDir.trim() : '';
  if (!outDir) {
    throw new ActionError(
      'BAD_REQUEST',
      'export.fab needs params.outDir — the directory the caller writes the bundle into. '
        + 'The connector only *records* it: no declared API takes a destination directory '
        + '(SYS_FileSystem.saveFile(fileData, fileName?) has none), so the daemon-side CLI does the write.',
    );
  }
  const timeoutMs = Number.isFinite(Number(params?.timeoutMs))
    ? Math.min(Math.max(Number(params?.timeoutMs), 200), 600_000)
    : FAB_CALL_TIMEOUT_MS;

  // --- params.gerber: an allowlist, so a typo fails instead of being ignored.
  const overrides: Record<string, unknown> = {};
  if (params?.gerber !== undefined) {
    if (!params.gerber || typeof params.gerber !== 'object' || Array.isArray(params.gerber)) {
      throw new ActionError('BAD_REQUEST', 'export.fab params.gerber must be an object of gerber overrides');
    }
    for (const [key, value] of Object.entries(params.gerber as Record<string, unknown>)) {
      if (!FAB_GERBER_OVERRIDE_KEYS.includes(key)) {
        throw new ActionError(
          'BAD_REQUEST',
          `export.fab params.gerber has an unknown key ${JSON.stringify(key)} — `
            + `allowed: ${FAB_GERBER_OVERRIDE_KEYS.join(', ')}`,
          { key, allowed: FAB_GERBER_OVERRIDE_KEYS },
        );
      }
      overrides[key] = value;
    }
    if (overrides.unit !== undefined
      && !(typeof overrides.unit === 'string' && FAB_UNITS.includes(overrides.unit))) {
      throw new ActionError(
        'BAD_REQUEST',
        `export.fab params.gerber.unit must be one of ${FAB_UNITS.join(' | ')} `
          + `(got ${JSON.stringify(overrides.unit)})`,
      );
    }
    const format = overrides.digitalFormat;
    if (format !== undefined && !(
      format && typeof format === 'object' && !Array.isArray(format)
      && Number.isFinite(Number((format as Record<string, unknown>).integerNumber))
      && Number.isFinite(Number((format as Record<string, unknown>).decimalNumber))
    )) {
      throw new ActionError(
        'BAD_REQUEST',
        'export.fab params.gerber.digitalFormat must be {integerNumber, decimalNumber} '
          + `(got ${JSON.stringify(format)})`,
      );
    }
    if (overrides.colorSilkscreen !== undefined && typeof overrides.colorSilkscreen !== 'boolean') {
      throw new ActionError('BAD_REQUEST', 'export.fab params.gerber.colorSilkscreen must be a boolean');
    }
    for (const key of ['other', 'layers', 'objects']) {
      if (overrides[key] === undefined || overrides[key] === null) continue;
      const shape = key === 'other' ? 'an object' : 'an array';
      if (typeof overrides[key] !== 'object' || Array.isArray(overrides[key]) !== (key !== 'other')) {
        throw new ActionError(
          'BAD_REQUEST', `export.fab params.gerber.${key} must be ${shape}`,
        );
      }
    }
  }
  // --- params.bom: same allowlist. `filterOptions: null` means "send nothing",
  // which leaves the host on its own default rules.
  let bomFilters: FabVendorPreset['bom']['filterOptions'] | undefined = preset.bom.filterOptions;
  const bomOverrides: Record<string, unknown> = {};
  if (params?.bom !== undefined) {
    if (!params.bom || typeof params.bom !== 'object' || Array.isArray(params.bom)) {
      throw new ActionError('BAD_REQUEST', 'export.fab params.bom must be an object of BOM overrides');
    }
    for (const [key, value] of Object.entries(params.bom as Record<string, unknown>)) {
      if (!FAB_BOM_OVERRIDE_KEYS.includes(key)) {
        throw new ActionError(
          'BAD_REQUEST',
          `export.fab params.bom has an unknown key ${JSON.stringify(key)} — `
            + `allowed: ${FAB_BOM_OVERRIDE_KEYS.join(', ')}`,
          { key, allowed: FAB_BOM_OVERRIDE_KEYS },
        );
      }
      bomOverrides[key] = value;
    }
    if ('filterOptions' in bomOverrides) {
      const filters = bomOverrides.filterOptions;
      if (filters === null) {
        bomFilters = undefined;
      } else if (Array.isArray(filters) && filters.every((entry) => (
        entry && typeof entry === 'object' && !Array.isArray(entry)
        && typeof (entry as Record<string, unknown>).property === 'string'
        && ((entry as Record<string, unknown>).property as string).trim() !== ''
        && ['string', 'boolean'].includes(typeof (entry as Record<string, unknown>).includeValue)
      ))) {
        bomFilters = filters as FabVendorPreset['bom']['filterOptions'];
      } else {
        throw new ActionError(
          'BAD_REQUEST',
          'export.fab params.bom.filterOptions must be null (send none — the host keeps its own '
            + 'default rules), or an array of {property: string, includeValue: string | boolean} '
            + `(got ${JSON.stringify(filters)})`,
        );
      }
    }
  }
  const gerberArgs: FabGerberArgs = { ...preset.gerber, ...(overrides as Partial<FabGerberArgs>) };
  const bomTemplate = typeof params?.bomTemplate === 'string' && params.bomTemplate.trim()
    ? params.bomTemplate.trim()
    : undefined;

  // --- the host surface, checked before anything is called.
  const mfg = namespaceOf(eda, 'pcb_ManufactureData');
  const calls = ['getGerberFile', 'getPickAndPlaceFile', 'getBomFile'] as const;
  for (const name of calls) {
    if (typeof readMember(mfg, name).value !== 'function') {
      throw new ActionError(
        'NOT_IMPLEMENTED',
        `pcb_ManufactureData.${name} is not available on this editor build`,
        { path: `pcb_ManufactureData.${name}` },
      );
    }
  }

  // --- which board: the guard is the same one the writes use, because
  // "which PCB is in front" decides which board is exported.
  const pcbInfo: any = await settle(requireFn(eda, 'dmt_Pcb.getCurrentPcbInfo')());
  const focusedUuid = (await infoUuid(pcbInfo)) ?? '';
  const requested = typeof params?.pcbUuid === 'string' ? params.pcbUuid.trim() : '';
  if (requested && focusedUuid !== requested) {
    throw new ActionError(
      'PAGE_MISMATCH',
      `the focused PCB is ${focusedUuid || '(none)'}, not ${requested} — refusing to export. `
        + 'The manufacture APIs export the board that is in front; open it first (doc.open).',
      { expected: requested, actual: focusedUuid || null },
    );
  }
  if (!focusedUuid) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'no PCB is open in the focused project — export.fab exports the focused board '
        + '(open it with doc.open, or pass pcbUuid once it is in front)',
      { requested: requested || null },
    );
  }
  const pcbName = pcbInfo ? String(plainGet(pcbInfo, 'name') ?? plainGet(pcbInfo, 'friendlyName') ?? '') : '';

  // --- the manifest's project stamp. A missing project read is recorded, not
  // fatal: the files themselves are what the caller came for.
  let project: { uuid: string; name: string } = { uuid: '', name: '' };
  const notes: string[] = [];
  try {
    const info: any = await settle(requireFn(eda, 'dmt_Project.getCurrentProjectInfo')());
    project = {
      uuid: (await infoUuid(info)) ?? '',
      name: String(plainGet(info, 'friendlyName') ?? plainGet(info, 'name') ?? ''),
    };
  } catch (error) {
    notes.push(`project info unreadable: ${String((error as Error)?.message ?? error)}`);
  }

  const files: FabFilePayload[] = [];
  const failed: Array<{ role: string; reason: string }> = [];
  const record = async (
    role: string, base: string, ext: string, mime: string, call: () => Promise<any>,
  ): Promise<void> => {
    let file: any;
    try {
      file = await raceHostCall(
        settle(call()),
        `${role} export`,
        timeoutMs,
        'the editor may show a stuck export progress toast — reload the document to clear it',
      );
    } catch (error) {
      failed.push({
        role,
        reason: isActionError(error)
          ? `${error.code}: ${error.message}`
          : String((error as Error)?.message ?? error),
      });
      return;
    }
    if (!file) {
      failed.push({
        role,
        reason: 'the editor returned no file — is the exported board the one that is open, and does it have content?',
      });
      return;
    }
    try {
      files.push(await readFabFile(file, role, base, ext, mime));
    } catch (error) {
      failed.push({ role, reason: String((error as Error)?.message ?? error) });
    }
  };

  await record('gerber', preset.gerber.fileName, '.zip', 'application/zip', () =>
    mfg.getGerberFile.call(
      mfg,
      gerberArgs.fileName,
      gerberArgs.colorSilkscreen,
      gerberArgs.unit,
      gerberArgs.digitalFormat,
      gerberArgs.other,
      gerberArgs.layers,
      gerberArgs.objects,
    ));
  await record('pick_and_place', preset.pickAndPlace.fileName, `.${preset.pickAndPlace.fileType}`,
    'text/csv', () =>
      mfg.getPickAndPlaceFile.call(
        mfg,
        preset.pickAndPlace.fileName,
        preset.pickAndPlace.fileType,
        preset.pickAndPlace.unit,
      ));
  await record('bom', preset.bom.fileName, `.${preset.bom.fileType}`, 'text/csv', () =>
    mfg.getBomFile.call(
      mfg,
      preset.bom.fileName,
      preset.bom.fileType,
      bomTemplate,
      bomFilters,
      preset.bom.statistics,
      FAB_BOM_PROPERTY,
      preset.bom.columns,
    ));

  if (files.length === 0) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `none of the three fab files came back (${failed.map((f) => `${f.role}: ${f.reason}`).join('; ')})`,
      { failed, pcbUuid: focusedUuid, timeoutMs },
    );
  }

  const builtAt = new Date().toISOString();
  const manifest = {
    schema: 'boardwise.fab/1',
    generatedAt: builtAt,
    vendor,
    vendorSummary: preset.summary,
    project,
    pcb: { uuid: focusedUuid, name: pcbName },
    outDir,
    preset: {
      gerber: gerberArgs,
      pickAndPlace: preset.pickAndPlace,
      bom: {
        ...preset.bom,
        // The filters that were actually sent (`null` = none: the host kept its
        // own default rules), not the preset's, so a bundle found on disk later
        // says what produced it.
        filterOptions: bomFilters ?? null,
        template: bomTemplate ?? null,
        // The `property` argument as sent — `statistics` (spread from the preset
        // above) and this list are disjoint, and their union is `columns`.
        property: FAB_BOM_PROPERTY,
      },
      overrides: [
        ...Object.keys(overrides),
        // A `bom` key is prefixed: both groups have a `filterOptions`-shaped
        // future, and two bare names would be indistinguishable in a manifest.
        ...Object.keys(bomOverrides).map((key) => `bom.${key}`),
      ].sort(),
    },
    files: files.map((file) => ({
      role: file.role, name: file.name, mime: file.mime, bytes: file.bytes,
    })),
    failed,
    notes: [
      ...notes,
      'measured 2026-09-21 on 3.2.186: exactly the 15 BOM column names come back in the header, '
      + 'the two counting columns travelling as `statistics` and the other 13 as `property` '
      + '(sending them in both produced a 17-column header — see the preset), the BOM filter rule '
      + 'is an *exclusion* one — `includeValue` is the value that leaves a row out, not the one it '
      + 'keeps — and this host names the BOM file itself (`fileName + "." + fileType`) while '
      + 'gerber/P&P echo the name they are handed',
      'the connector cannot write to outDir: no declared API takes a directory (SYS_FileSystem.saveFile has no such argument), so the caller writes these base64 payloads',
    ],
  };

  return {
    vendor,
    project,
    pcb: { uuid: focusedUuid, name: pcbName },
    outDir,
    generatedAt: builtAt,
    encoding: 'base64',
    files,
    manifest,
    failed,
    partial: failed.length > 0,
    note: 'write files[].data (base64) into outDir under files[].name, and manifest.json from manifest{} — '
      + 'the connector cannot write a path itself; `boardwise bridge export-fab` does both.',
  };
};

// --------------------------------------------------------------------------
// 012 §七: `lib.recommend` — read-only part recommendations
// --------------------------------------------------------------------------

/** How many candidates reach the answer unless the caller asks for more. */
const RECOMMEND_TOP_N = 5;

/** "每层 Top5" — one page of a layer holds this many, as the task words it. */
const RECOMMEND_PAGE_SIZE = 5;

/** "分页上限 3 页" — a layer stops here even when the host keeps returning full pages. */
const RECOMMEND_MAX_PAGES = 3;

/**
 * Per-page deadline for one library search.
 *
 * A search reaches the editor's own library backend, so it is the one call in
 * this action that can *hang* rather than fail — and a hung call would hold the
 * action slot until the daemon gave up, answering the caller with a bare
 * `TIMEOUT` and no idea which rung stalled. 20 s per page, with up to nine
 * pages, fits inside the daemon's `RECOMMEND_TIMEOUT` (90 s) only because a
 * hung page is reported and the descent continues instead of retrying.
 */
const RECOMMEND_CALL_TIMEOUT_MS = 20_000;

/**
 * How many `probes` one call may carry.
 *
 * A probe is a raw host call the connector does not understand, so the list is
 * capped: without a bound, `probes` would be an open channel into the editor's
 * library, one call per entry, and the action's own deadline (and the daemon's
 * 90 s) would decide how far it got rather than the caller.
 */
const RECOMMEND_MAX_PROBES = 10;

/** `searchByProperties`' arguments after the first, in declaration order. */
const PROBE_ARGUMENTS = ['libraryUuid', 'classification', 'symbolType', 'itemsOfPage', 'page'] as const;

/**
 * The read-only claim `lib.recommend` makes, in one place.
 *
 * The ladder's answer and the probes answer both carry it, and a claim written
 * twice is a claim that drifts once.
 */
const RECOMMEND_READONLY_NOTE = 'read-only: nothing was placed or modified. Put a candidate on '
  + 'the page with sch.place_component (deviceUuid + libraryUuid), or write the chosen LCSC code '
  + '/ MPN onto the part already on the page with sch.set_component_attribute.';

/** What the recommendation is *for*: the parameters the old part carried. */
type RecommendTarget = {
  value: string;
  partNumber: string;
  partCode: string;
  footprintName: string;
  supplierFootprint: string;
  name: string;
};

const EMPTY_TARGET: RecommendTarget = {
  value: '', partNumber: '', partCode: '', footprintName: '', supplierFootprint: '', name: '',
};

/** Normalise a property key so `JLCPCB Part Class` and `jlcpcb_part_class` agree. */
function normalizedKey(key: string): string {
  return key.replace(/[\s_-]/g, '').toLowerCase();
}

/** `Object.keys` of a possibly-exotic host object; a throwing trap means none. */
function ownKeys(obj: any): string[] {
  try {
    return Object.keys(obj ?? {});
  } catch {
    return [];
  }
}

/**
 * One string field out of a plain property map, tolerating key spelling.
 *
 * The library items and the component `otherProperty` maps are plain objects
 * whose key *spelling* is not guaranteed (`JLCPCB Part Class` was measured, and
 * a variant that writes `JLCPCBP artClass` — or `Supplier_Part` — must still be
 * found). Keys are compared with spaces/underscores/case removed, and every
 * read is guarded because on this host a property read may be a trap.
 */
function stringField(obj: any, ...names: string[]): string {
  if (!obj || typeof obj !== 'object') return '';
  const wanted = names.map(normalizedKey);
  for (const key of ownKeys(obj)) {
    if (!wanted.includes(normalizedKey(key))) continue;
    const read = readMember(obj, key);
    if (read.error !== undefined) continue;
    const value = read.value;
    if (value === undefined || value === null) continue;
    const text = String(value).trim();
    if (text) return text;
  }
  return '';
}

/**
 * One field of a library item: plain property first, `getState_*` second.
 *
 * Measured 2026-09-15: the library item objects carry their data as **plain
 * properties** (`item.uuid`, `item.footprintName`) while the editor's own
 * primitives use `getState_*()` accessors — the same split that made
 * `lib.device.get` answer `{}` for a device the editor had just placed. Both
 * shapes are therefore read, and neither is assumed.
 */
async function libraryField(item: any, ...names: string[]): Promise<string> {
  const direct = stringField(item, ...names);
  if (direct) return direct;
  for (const name of names) {
    const value = await getState(item, name);
    if (value === undefined || value === null) continue;
    const text = String(value).trim();
    if (text) return text;
  }
  return '';
}

/**
 * JLCPCB's part class as a sort key: **Basic first**.
 *
 * The class decides whether SMT assembly charges an extended-part fee, which is
 * the whole reason 012v2 §七 asks for it in the output. `Preferred Extended` is
 * checked before `Extended` because the longer string contains the shorter one.
 */
function partClassRank(partClass: string): number {
  const text = partClass.toLowerCase();
  if (!text) return 3;
  if (text.includes('basic')) return 0;
  if (text.includes('preferred')) return 1;
  if (text.includes('extended')) return 2;
  return 3;
}

/** Does a candidate's package match what the old part used? */
function footprintMatches(
  footprintName: string, supplierFootprint: string, target: RecommendTarget,
): boolean {
  const wanted = [target.footprintName, target.supplierFootprint]
    .map((s) => s.toLowerCase()).filter(Boolean);
  if (!wanted.length) return false;
  return [footprintName, supplierFootprint]
    .map((s) => s.toLowerCase()).filter(Boolean)
    .some((have) => wanted.includes(have));
}

/** One search hit, reduced to the fields a chooser needs. */
async function recommendCandidate(
  item: any, layer: string, layerIndex: number, target: RecommendTarget,
): Promise<Record<string, unknown>> {
  const props = readMember(item, 'otherProperty').value;
  const footprint = readMember(item, 'footprint').value;
  const symbol = readMember(item, 'symbol').value;
  const footprintName = await libraryField(item, 'footprintName')
    || await libraryField(footprint, 'name');
  const supplierFootprint = stringField(props, 'Supplier Footprint');
  const partClass = stringField(props, 'JLCPCB Part Class', 'Part Class', 'LCSC Part Class');
  return {
    name: await libraryField(item, 'name'),
    // The LCSC code has lived under `Supplier Part` in every map measured so
    // far; `supplierId` is the search item's own spelling of the same fact.
    lcsc: stringField(props, 'Supplier Part', 'LCSC Part', 'partCode')
      || await libraryField(item, 'supplierId'),
    mpn: stringField(props, 'Manufacturer Part', 'ManufacturerPart', 'partNumber'),
    manufacturer: stringField(props, 'Manufacturer'),
    footprintName,
    supplierFootprint,
    partClass: partClass || 'unknown',
    partClassRank: partClassRank(partClass),
    datasheet: stringField(props, 'Datasheet', 'Datasheet URL'),
    description: await libraryField(item, 'description'),
    deviceUuid: await libraryField(item, 'uuid'),
    libraryUuid: await libraryField(item, 'libraryUuid'),
    symbolUuid: await libraryField(symbol, 'uuid') || await libraryField(item, 'symbolUuid'),
    footprintUuid: await libraryField(footprint, 'uuid') || await libraryField(item, 'footprintUuid'),
    layer,
    layerIndex,
    footprintMatches: footprintMatches(footprintName, supplierFootprint, target),
  };
}

/** Ranking: Basic first, then the package that fits, then the earlier layer. */
function compareCandidates(a: Record<string, unknown>, b: Record<string, unknown>): number {
  const byClass = Number(a.partClassRank) - Number(b.partClassRank);
  if (byClass !== 0) return byClass;
  const byFootprint = Number(b.footprintMatches) - Number(a.footprintMatches);
  if (byFootprint !== 0) return byFootprint;
  const byLayer = Number(a.layerIndex) - Number(b.layerIndex);
  if (byLayer !== 0) return byLayer;
  return String(a.name).localeCompare(String(b.name));
}

/** One layer of the ladder, and what it was handed. */
type RecommendLayer = {
  layer: string;
  api: 'searchByProperties' | 'search';
  args: Record<string, unknown>;
  /** Absent when the layer cannot run; `why` says which reason applies. */
  call: ((page: number) => Promise<any>) | null;
  why: string;
};

/**
 * Run one layer: page 1..`RECOMMEND_MAX_PAGES`, stopping on a short page.
 *
 * A short page means the host has nothing more for this query, so asking again
 * is a wasted round trip; `topN` is the other stop — once the pool can fill the
 * answer, more pages only add candidates nobody will see.
 */
async function runRecommendLayer(
  layer: RecommendLayer, topN: number, timeoutMs: number,
): Promise<{ items: any[]; pagesFetched: number; error: string }> {
  const items: any[] = [];
  let pagesFetched = 0;
  for (let page = 1; page <= RECOMMEND_MAX_PAGES; page += 1) {
    let found: any;
    try {
      found = await raceHostCall(
        settle(layer.call!(page)),
        `${layer.api} page ${page}`,
        timeoutMs,
        'the library search is not answering',
      );
    } catch (error) {
      return {
        items,
        pagesFetched,
        error: isActionError(error)
          ? `${error.code}: ${error.message}`
          : `${layer.api} page ${page} threw: ${String((error as Error)?.message ?? error)}`,
      };
    }
    pagesFetched += 1;
    const list = Array.isArray(found) ? found : [];
    items.push(...list);
    if (!Array.isArray(found)) {
      return {
        items,
        pagesFetched,
        error: `${layer.api} returned ${typeof found}, not an array`,
      };
    }
    if (list.length < RECOMMEND_PAGE_SIZE) break;
    if (items.length >= topN) break;
  }
  return { items, pagesFetched, error: '' };
}

/**
 * The placed component a `ref` names, with the parameters it carries.
 *
 * Read-only, and **focus-guarded**: `sch_PrimitiveComponent.getAll()` is the
 * focused page's list, so resolving "U1" against a page the caller did not mean
 * would answer with a different board's part. There is no cross-page lookup to
 * use instead, which is why the guard is the honest option rather than a
 * convenience.
 */
async function componentByRef(
  eda: Eda, ref: string,
): Promise<{ component: Record<string, string> | null; designators: string[] }> {
  const ns = namespaceOf(eda, 'sch_PrimitiveComponent');
  const getAll = readMember(ns, 'getAll').value;
  if (typeof getAll !== 'function') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'sch_PrimitiveComponent.getAll is not available — a designator cannot be resolved to a part',
      { path: 'sch_PrimitiveComponent.getAll' },
    );
  }
  const items: any[] = (await settle(getAll.call(ns))) ?? [];
  const wanted = ref.trim().toLowerCase();
  const designators: string[] = [];
  let component: Record<string, string> | null = null;
  for (const item of items) {
    const propsState = await getState(item, 'OtherProperty');
    const props = propsState && typeof propsState === 'object'
      ? propsState
      : readMember(item, 'otherProperty').value;
    const fromState = await getState(item, 'Designator');
    const designator = (fromState == null ? '' : String(fromState).trim())
      || stringField(props, 'Designator')
      || stringField(item, 'Designator', 'designator');
    if (designator) designators.push(designator);
    if (!designator || designator.toLowerCase() !== wanted || component) continue;
    const primitiveId = await getState(item, 'PrimitiveId');
    component = {
      primitiveId: primitiveId == null ? '' : String(primitiveId),
      designator,
      name: stringField(props, 'Name'),
      value: stringField(props, 'Value'),
      partNumber: stringField(props, 'Manufacturer Part', 'ManufacturerPart'),
      partCode: stringField(props, 'Supplier Part', 'LCSC Part'),
      footprintName: stringField(props, 'FootprintName'),
      supplierFootprint: stringField(props, 'Supplier Footprint'),
    };
  }
  return { component, designators };
}

/** One entry of `probes`, resolved into the exact call the caller asked for. */
type RecommendProbe = {
  /** The argument list for `Function.prototype.apply` — position for position. */
  args: unknown[];
  /** The page size the caller *asked for*; `null` when they did not ask. */
  pageSize: number | null;
};

/**
 * Read the optional `probes` parameter — or `null` when there are none.
 *
 * F4 (2026-09-21) needs to ask the *host* why `searchByProperties` answers
 * nothing while `search` hits on the same string, and the two remaining
 * explanations — "the host ignores these keys" and "the call shape matters" —
 * are only distinguishable by varying one argument at a time. So the caller
 * hands over the argument list itself and the connector sends it **verbatim**:
 * an argument the caller did not give is not sent at all, which is what keeps
 * `arguments.length` the caller's own (a `{properties, libraryUuid}` probe must
 * reach the host as *two* arguments, not as six with four `undefined`s — the
 * difference is the thing being measured).
 *
 * The shape is closed and small on purpose: every key that reaches a probe is a
 * declared `searchByProperties` parameter, so a probe can never invent an
 * argument the type package does not document. Absent (or explicitly `null`)
 * means "no probes", in which case the action's own path is untouched.
 */
function recommendProbes(raw: unknown): RecommendProbe[] | null {
  if (raw === undefined || raw === null) return null;
  if (!Array.isArray(raw)) {
    throw new ActionError(
      'BAD_REQUEST',
      'lib.recommend probes must be an array of {properties, libraryUuid?, classification?, '
        + 'symbolType?, itemsOfPage?, page?}',
    );
  }
  if (raw.length > RECOMMEND_MAX_PROBES) {
    throw new ActionError(
      'BAD_REQUEST',
      `lib.recommend takes at most ${RECOMMEND_MAX_PROBES} probes, got ${raw.length}`,
    );
  }
  return raw.map((entry, index) => {
    const probe = entry && typeof entry === 'object' && !Array.isArray(entry)
      ? (entry as Record<string, unknown>)
      : null;
    if (!probe) {
      throw new ActionError('BAD_REQUEST', `lib.recommend probes[${index}] must be an object`);
    }
    const properties = probe.properties;
    if (!properties || typeof properties !== 'object' || Array.isArray(properties)) {
      throw new ActionError(
        'BAD_REQUEST',
        `lib.recommend probes[${index}].properties must be an object — it is the one argument `
          + 'searchByProperties requires',
      );
    }
    const args: unknown[] = [properties];
    for (const name of PROBE_ARGUMENTS) {
      if (!Object.prototype.hasOwnProperty.call(probe, name)) continue;
      // A gap before a given argument is filled with `undefined`: the *position*
      // is what the host reads, so dropping it would renumber the call.
      while (args.length <= PROBE_ARGUMENTS.indexOf(name)) args.push(undefined);
      args.push(probe[name]);
    }
    const asked = probe.itemsOfPage;
    return {
      args,
      pageSize: typeof asked === 'number' && Number.isFinite(asked) ? asked : null,
    };
  });
}

/**
 * Run one probe — exactly one `searchByProperties` call, reported as it went.
 *
 * One call, not the ladder's page walk: the point is the host's answer to a
 * *specific* argument list, and a second page would muddy which call produced
 * which count. `hitCount` is therefore the size of the page that came back, and
 * `firstKeys` the first item's own key names, so a caller can see what a hit
 * actually contains without a second round trip.
 *
 * Nothing here is fatal. A probe that throws, hangs or finds nothing becomes
 * that entry's `error`/counts — the caller asked for a matrix, and one bad row
 * must not cost them the rest. Only `lib_Device` missing is structural, and
 * that check lives in the action.
 */
async function runRecommendProbe(
  probe: RecommendProbe,
  index: number,
  ns: any,
  searchByProperties: unknown,
  timeoutMs: number,
): Promise<Record<string, unknown>> {
  const label = `searchByProperties probe ${index + 1}`;
  if (typeof searchByProperties !== 'function') {
    return {
      args: probe.args,
      called: false,
      hitCount: 0,
      pageSize: probe.pageSize,
      firstKeys: [],
      error: 'lib_Device.searchByProperties is not available on this editor build '
        + '(the type package marks it "ADD since EDA v4")',
    };
  }
  let found: any;
  try {
    // `apply` with the caller's own list — the same deadline a ladder page gets,
    // for the same reason: this call reaches the library backend and can hang
    // rather than fail.
    found = await raceHostCall(
      settle((searchByProperties as (...rest: unknown[]) => unknown).apply(ns, probe.args)),
      label,
      timeoutMs,
      'the library search is not answering',
    );
  } catch (error) {
    return {
      args: probe.args,
      called: true,
      hitCount: 0,
      pageSize: probe.pageSize,
      firstKeys: [],
      error: isActionError(error)
        ? `${error.code}: ${error.message}`
        : `${label} threw: ${String((error as Error)?.message ?? error)}`,
    };
  }
  if (!Array.isArray(found)) {
    return {
      args: probe.args,
      called: true,
      hitCount: 0,
      pageSize: probe.pageSize,
      firstKeys: [],
      error: `${label} returned ${typeof found}, not an array`,
    };
  }
  return {
    args: probe.args,
    called: true,
    hitCount: found.length,
    pageSize: probe.pageSize,
    firstKeys: found.length ? ownKeys(found[0]) : [],
  };
}

/**
 * `lib.recommend` — read-only candidates for a part, and never a placement.
 *
 * Two entry points, exactly one of which must be given: `query` (a bare string
 * — an MPN, a value, or an LCSC code) or `{pageUuid, ref}` (a placed part, whose
 * own parameters are read off the page first).
 *
 * The ladder is the task's, and each rung reports its own hit count:
 *
 * 1. `exact` — `searchByProperties({supplierId})`: the LCSC code, addressed by
 *    the one properties key this host actually indexes (measured 2026-09-21 on
 *    3.2.186: `supplierId` = "C8678" → exactly that device, a bogus C-number →
 *    none; `partNumber` / `partCode` / `value` are applied and match nothing;
 *    `name` / `footprintName` are ignored — they answer with the library's
 *    default page of ten. See `docs/bridge.md` §12);
 * 2. `properties` — `searchByProperties({value, footprintName})`: the same part
 *    described the way a schematic holds it — which on that same host is a rung
 *    that **cannot hit**, and says so in `notes` rather than leaving a zero for
 *    the caller to misread;
 * 3. `keyword` — `search(text)`: the broadest, and the only rung that exists on
 *    an editor older than the `searchByProperties` declaration (which is marked
 *    **ADD since EDA v4**).
 *
 * The ladder **descends**: a rung that hits ends the search, and the rungs below
 * it are reported as not called rather than silently missing. `allLayers: true`
 * runs every rung and merges the pool, for a caller who wants the widest choice
 * rather than the most precise one.
 *
 * `searchByProperties` missing is a *degradation*, not an error — the keyword
 * rung still answers and the response says which rungs were unavailable. Only
 * `lib_Device` itself missing, or every rung failing, is structural.
 *
 * `probes` (optional, F4 2026-09-21) replaces the ladder with a raw channel onto
 * `searchByProperties`: each entry is **one** call, sent with exactly the
 * arguments the caller listed (see `recommendProbes`), and the answer carries
 * `probes: [{args, called, hitCount, pageSize, firstKeys, error?}]` with
 * `probesOnly: true`, an empty ladder and empty `candidates`. It was added to
 * ask the *host* why the exact rung answered nothing on 3.2.186, and it
 * answered: the call shape was never the problem, the **keys** were — which is
 * why rung 1 sends `supplierId` today. With no `probes` in the params nothing
 * about this action changes, which is the point: the ladder's answer is pinned
 * byte for byte in `tests/actions012b.test.mjs`.
 *
 * **Read-only, stated as an output field**: nothing here places, edits or drops
 * a part. Placement stays a decision the oracle makes, then executed through
 * `sch.place_component` / `sch.set_component_attribute`.
 */
export const libRecommend: ActionHandler = async (params, eda) => {
  const query = typeof params?.query === 'string' ? params.query.trim() : '';
  const ref = typeof params?.ref === 'string' ? params.ref.trim() : '';
  // A probes-only call is not a search of its own, so the query/ref contract
  // below does not apply to it: there is no ladder whose input has to be
  // unambiguous. Everything else — the structural `lib_Device` check, the
  // per-call deadline, the read-only answer fields — still does.
  const probes = recommendProbes(params?.probes);
  if (!probes) {
    if (query && ref) {
      throw new ActionError('BAD_REQUEST', 'lib.recommend takes either query or {pageUuid, ref} — not both');
    }
    if (!query && !ref) {
      throw new ActionError('BAD_REQUEST', 'lib.recommend needs query, or {pageUuid, ref}');
    }
  }
  const topN = Number.isFinite(Number(params?.topN))
    ? Math.min(Math.max(Math.trunc(Number(params.topN)), 1), 20)
    : RECOMMEND_TOP_N;
  const allLayers = params?.allLayers === true;
  const callTimeoutMs = Number.isFinite(Number(params?.timeoutMs))
    ? Math.min(Math.max(Number(params.timeoutMs), 200), 120_000)
    : RECOMMEND_CALL_TIMEOUT_MS;

  const target: RecommendTarget = { ...EMPTY_TARGET };
  let pageUuid = '';
  let component: Record<string, string> | null = null;
  if (probes) {
    // Nothing to resolve: a probe reads no page, so neither the focus-guarded
    // designator lookup nor the query derivation runs, and `target` /
    // `component` stay empty in the answer instead of looking like a part the
    // caller asked about.
  } else if (ref) {
    pageUuid = typeof params?.pageUuid === 'string' ? params.pageUuid.trim() : '';
    if (!pageUuid) {
      throw new ActionError(
        'BAD_REQUEST',
        'lib.recommend with ref needs pageUuid: the ref is resolved on the focused page, '
          + 'and the page uuid is what proves it is the page the caller meant',
      );
    }
    await guardPage(eda, pageUuid);
    const found = await componentByRef(eda, ref);
    if (!found.component) {
      throw new ActionError(
        'NOT_FOUND',
        `no component with designator ${JSON.stringify(ref)} on the focused page `
          + `(${found.designators.length} component(s): ${found.designators.slice(0, 20).join(', ') || 'none'})`,
        { ref, designators: found.designators.slice(0, 50) },
      );
    }
    component = found.component;
    target.value = component.value;
    target.partNumber = component.partNumber;
    target.partCode = component.partCode;
    target.footprintName = component.footprintName;
    target.supplierFootprint = component.supplierFootprint;
    target.name = component.name;
  } else {
    // A bare query is used verbatim on every rung: the same string is the MPN
    // and the value for a real part number like "SS34", and a caller who knows
    // which field their string is can use the ref path instead. An LCSC code
    // (`C` + digits) is *not* a value, so it only takes the partCode rung.
    const looksLikeLcsc = /^c\d{2,}$/i.test(query);
    target.value = looksLikeLcsc ? '' : query;
    target.partNumber = looksLikeLcsc ? '' : query;
    target.partCode = looksLikeLcsc ? query.toUpperCase() : '';
  }

  const nsRead = readMember(eda, 'lib_Device');
  const ns = nsRead.value;
  if (nsRead.error !== undefined || !ns || typeof ns !== 'object') {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `lib_Device is not available in this editor version (${nsRead.error ?? 'absent'})`,
      { path: 'lib_Device' },
    );
  }
  const searchByProperties = readMember(ns, 'searchByProperties').value;
  const search = readMember(ns, 'search').value;
  const hasProperties = typeof searchByProperties === 'function';
  const hasSearch = typeof search === 'function';
  if (!hasProperties && !hasSearch) {
    throw new ActionError(
      'NOT_IMPLEMENTED',
      'neither lib_Device.searchByProperties nor lib_Device.search is available — nothing can be searched',
      { path: 'lib_Device.search' },
    );
  }

  if (probes) {
    // Probes only: the descent is not walked, so `layers` is empty and
    // `candidates` is empty *by construction* rather than because nothing
    // matched — which is what `probesOnly` is for. A probe that fails is that
    // entry's `error`, never a reason to lose the other rows: the caller asked
    // for a matrix and a matrix is the answer.
    const answered: Array<Record<string, unknown>> = [];
    // Sequentially, never in parallel: one editor, one library backend, and a
    // matrix is read against the order the calls went out in.
    for (let index = 0; index < probes.length; index += 1) {
      answered.push(
        await runRecommendProbe(probes[index], index, ns, searchByProperties, callTimeoutMs),
      );
    }
    return {
      source: 'probes',
      query: query || null,
      pageUuid: null,
      ref: ref || null,
      component,
      target,
      topN,
      layers: [],
      probes: answered,
      probesOnly: true,
      returned: 0,
      shown: 0,
      candidates: [],
      'stock/price': '以商城实时为准',
      readOnly: true,
      placed: false,
      note: RECOMMEND_READONLY_NOTE,
      notes: ['probes only: the search ladder was not run — layers[] and candidates[] are empty '
        + 'by construction, and probes[] holds the raw searchByProperties calls'],
    };
  }

  const callProperties = (properties: Record<string, unknown>) =>
    (page: number) =>
      searchByProperties.call(ns, properties, undefined, undefined, undefined, RECOMMEND_PAGE_SIZE, page);
  const callSearch = (keyword: string) =>
    (page: number) =>
      search.call(ns, keyword, undefined, undefined, undefined, RECOMMEND_PAGE_SIZE, page);

  // The exact rung describes the part by its **LCSC code**, and the key it sends
  // is `supplierId` rather than the declared `partCode`. Measured 2026-09-21 on
  // 3.2.186 with the `probes` channel (`outputs/013_f4_probes_real.json`):
  // `{supplierId:"C8678"}` returns exactly that one device and a bogus C-number
  // returns none — the key is genuinely filtered on — while `{partCode:"C8678"}`
  // and `{partNumber:"SS34"}` are applied and match nothing, and `name` /
  // `footprintName` are ignored outright (they answer with the library's default
  // page of 10). So the same fact, addressed by the key this host indexes.
  const exact: Record<string, unknown> = {};
  if (target.partCode) exact.supplierId = target.partCode;
  const described: Record<string, unknown> = {};
  if (target.value) described.value = target.value;
  if (target.footprintName) described.footprintName = target.footprintName;
  const keyword = query || target.value || target.partNumber || target.name;

  const layers: RecommendLayer[] = [
    {
      layer: 'exact',
      api: 'searchByProperties',
      args: exact,
      call: hasProperties && Object.keys(exact).length ? callProperties(exact) : null,
      why: !hasProperties
        ? 'lib_Device.searchByProperties is not available on this editor build (the type package marks it "ADD since EDA v4")'
        : 'no partCode (LCSC code) is known for this part — and supplierId, the key this '
          + 'host indexes, has nothing to carry (measured 2026-09-21)',
    },
    {
      // Kept as the declared reading of "the same part as a schematic holds it",
      // and reported honestly: on 3.2.186 this rung cannot hit — `value` is
      // applied but has no index and `footprintName` is ignored (both measured
      // 2026-09-21), which is why a run that reaches it says so in `notes`
      // instead of leaving a zero to be read as "this part is not in the
      // library".
      layer: 'properties',
      api: 'searchByProperties',
      args: described,
      call: hasProperties && Object.keys(described).length ? callProperties(described) : null,
      why: !hasProperties
        ? 'lib_Device.searchByProperties is not available on this editor build'
        : 'neither a value nor a footprint name is known for this part',
    },
    {
      layer: 'keyword',
      api: 'search',
      args: { keyword },
      call: hasSearch && keyword ? callSearch(keyword) : null,
      why: hasSearch
        ? 'there is no text to search for'
        : 'lib_Device.search is not available on this editor build',
    },
  ];

  const report: Array<Record<string, unknown>> = [];
  const collected: Array<Record<string, unknown>> = [];
  const errors: string[] = [];
  // Rungs that could not run at all, told apart from rungs an earlier hit made
  // unnecessary: the first is something the caller has to know about the host,
  // the second is the ladder working as designed.
  const unavailable: string[] = [];
  // Rungs that ran, answered zero, and *cannot* answer otherwise on this host:
  // told apart from "this part is not in the library" because a caller reading
  // three zeros would draw exactly the wrong conclusion (2026-09-21).
  const deadRungs: string[] = [];
  let succeeded = 0;
  for (let index = 0; index < layers.length; index += 1) {
    const layer = layers[index];
    if (!layer.call) {
      unavailable.push(`${layer.layer}: ${layer.why}`);
      report.push({
        layer: layer.layer, api: layer.api, called: false, args: layer.args,
        hitCount: 0, reason: layer.why,
      });
      continue;
    }
    if (collected.length && !allLayers) {
      report.push({
        layer: layer.layer, api: layer.api, called: false, args: layer.args,
        hitCount: 0,
        reason: 'an earlier rung matched — pass allLayers: true to run every rung',
      });
      continue;
    }
    const outcome = await runRecommendLayer(layer, topN, callTimeoutMs);
    if (outcome.error) errors.push(outcome.error);
    else succeeded += 1;
    report.push({
      layer: layer.layer,
      api: layer.api,
      called: true,
      args: layer.args,
      hitCount: outcome.items.length,
      pagesFetched: outcome.pagesFetched,
      ...(outcome.error ? { error: outcome.error } : {}),
    });
    for (const item of outcome.items) {
      collected.push(await recommendCandidate(item, layer.layer, index, target));
    }
    if (layer.layer === 'properties' && !outcome.error && !outcome.items.length) {
      deadRungs.push(
        'properties: searchByProperties(value / footprintName) cannot match on this host — '
          + 'measured 2026-09-21 on 3.2.186: value is applied but has no index and '
          + 'footprintName is ignored outright, so those two keys never select anything '
          + '(the LCSC code does: see the exact rung)',
      );
    }
  }

  if (succeeded === 0) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `every search rung failed: ${errors.join('; ') || 'no rung could run'}`,
      { errors, layers: report },
    );
  }

  // One device can come back from more than one rung; the first rung to offer
  // it keeps it, so `layer` stays the strongest evidence of why it is here.
  const unique = new Map<string, Record<string, unknown>>();
  for (const candidate of collected) {
    const key = `${String(candidate.deviceUuid)}|${String(candidate.libraryUuid)}`;
    if (unique.has(key)) continue;
    unique.set(key, candidate);
  }
  const ranked = [...unique.values()].sort(compareCandidates);
  const shown = ranked.slice(0, topN);
  const notes: string[] = [];
  if (!shown.length) {
    notes.push(
      'no library match — try the LCSC code directly (lib.device.get / getByLcscIds), '
        + 'or a plainer query',
    );
  }
  notes.push(
    ...errors.map((error) => `a search rung failed: ${error}`),
    ...unavailable,
    ...deadRungs,
  );

  return {
    source: ref ? 'ref' : 'query',
    query: query || null,
    pageUuid: pageUuid || null,
    ref: ref || null,
    component,
    target,
    topN,
    layers: report,
    returned: ranked.length,
    shown: shown.length,
    candidates: shown,
    // The type package's search item carries no stock or price field, so the
    // recommendation cannot answer either — said with a fixed label rather
    // than left for the caller to notice the absence.
    'stock/price': '以商城实时为准',
    readOnly: true,
    placed: false,
    note: RECOMMEND_READONLY_NOTE,
    ...(notes.length ? { notes } : {}),
  };
};

// --------------------------------------------------------------------------
// 012 §八: review.mark — draw a review pass back onto the page
// --------------------------------------------------------------------------

/** Half-width of a review marker, in canvas units — same size as `canvas.highlight`. */
const REVIEW_MARK_SIZE = 60;

/** Margin added to the focus box, so the part is not flush against the viewport edge. */
const REVIEW_MARK_PAD = 20;

/** One finding as the caller normalised it — what a mark needs, and nothing else. */
type ReviewMark = {
  /** 1-based position in `marks`, which is the order the caller sent (see `focus`). */
  position: number;
  ref: string;
  ruleId: string;
  severity: string;
  /** The one-line summary, as the rule wrote it. */
  text: string;
};

/** Trim anything that arrives as a string-ish field; never invent a value. */
function markTextField(value: unknown): string {
  if (typeof value === 'string') return value.trim();
  if (value == null) return '';
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  return '';
}

function reviewMarks(raw: unknown[]): ReviewMark[] {
  return raw.map((entry, index) => {
    const item = (entry && typeof entry === 'object' ? entry : {}) as Record<string, unknown>;
    return {
      position: index + 1,
      ref: markTextField(item.ref),
      ruleId: markTextField(item.ruleId),
      severity: markTextField(item.severity).toUpperCase(),
      text: markTextField(item.text),
    };
  });
}

type ComponentPosition = { primitiveId: string; designator: string; x: number; y: number };

/**
 * Where each component sits on the focused page, keyed by upper-cased designator.
 *
 * The position comes from `sch.geometry`'s own dump (`getState_X/Y`), not from a
 * fresh `locate()` lookup per ref: the caller is marking a whole review pass, and
 * the marker API takes *shapes*, so every position is needed anyway. A component
 * without a designator or without numeric coordinates is counted in
 * `withoutPosition` rather than dropped in silence.
 *
 * A page that cannot be read at all is **structural**: with no components there
 * is no position for any ref, so the action fails by name instead of returning a
 * jump list that is empty for a reason nobody can see.
 */
async function componentPositions(eda: Eda): Promise<{
  positions: Map<string, ComponentPosition>;
  components: number;
  withoutPosition: number;
}> {
  const page = await geometryOf(eda, 'sch_PrimitiveComponent');
  if (!page.available) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the schematic page's components could not be read (${page.reason ?? 'unknown reason'}) — `
        + 'no ref can be resolved to a position',
      { reason: page.reason ?? null },
    );
  }
  const positions = new Map<string, ComponentPosition>();
  let withoutPosition = 0;
  for (const entry of page.items as Array<{ primitiveId?: unknown; state?: unknown }>) {
    const state = (entry.state && typeof entry.state === 'object' ? entry.state : {}) as Record<string, unknown>;
    const other = state.OtherProperty && typeof state.OtherProperty === 'object'
      ? (state.OtherProperty as Record<string, unknown>)
      : {};
    const designator = markTextField(state.Designator) || markTextField(other.Designator);
    const x = Number(state.X);
    const y = Number(state.Y);
    if (!designator || !Number.isFinite(x) || !Number.isFinite(y)) {
      withoutPosition += 1;
      continue;
    }
    // A sheet symbol has no designator, so a duplicate key here would be two
    // primitives sharing one — first one wins and the count above still adds up.
    const key = designator.toUpperCase();
    if (!positions.has(key)) {
      positions.set(key, {
        primitiveId: entry.primitiveId == null ? '' : String(entry.primitiveId),
        designator,
        x,
        y,
      });
    } else {
      withoutPosition += 1;
    }
  }
  return { positions, components: (page.items as unknown[]).length, withoutPosition };
}

/**
 * `review.mark` — take a `boardwise review` pass and put it on the canvas.
 *
 * The task's shape: findings in (each carrying a ref), markers out. The
 * official API (`dmt_EditorControl.generateIndicatorMarkers`) takes *shapes*,
 * not ids and not text, so a ref is resolved to a coordinate first and the
 * marker is a rectangle around it. **The text the task asks for — rule id,
 * severity, one line — cannot be drawn by this API.** It travels in the result
 * instead: `marked[k]` is marker `k` (1-based, in the order drawn), so the
 * caller's table *is* the legend, and the numbers on screen mean something.
 *
 * Three honest degradations, none of which lose the finding list:
 *
 * 1. `markers: false` — the caller asked for the jump list (ref + coordinates)
 *    only; nothing is drawn.
 * 2. `generateIndicatorMarkers` absent, or the canvas refuses it (returns
 *    `false` for an unsupported canvas / unknown tab) — the answer becomes
 *    `mode: 'list'` with the reason. A missing marker API must not cost the
 *    caller the coordinates it can still use.
 * 3. A ref that is not on the page, or has no position, is reported per mark in
 *    `unresolved` — the rest are still drawn.
 *
 * Refusals, by contrast, are structural and thrown: a `pageUuid` that is not the
 * focused page (`PAGE_MISMATCH`), a focused document that is not a schematic
 * page, a page whose components cannot be read, `focus` outside `marks`, and no
 * `marks` at all. `clear: true` calls `removeIndicatorMarkers` and needs the API
 * to exist — there is no jump-list fallback for "remove the overlays".
 *
 * `clear: true` is also the one path with **no page guard**, and that is
 * deliberate: it removes the overlays on whatever canvas is in front, which is
 * what "clear the markers" means (measured 2026-09-21: it cleared a page in a
 * different project than the one the caller had in mind). With **no** active
 * document there is no canvas to clear, and the answer is `cleared: true` with
 * the note "no active canvas — nothing to remove": the host refuses such a call
 * (`removeIndicatorMarkers` answers `false`), but calling that a refusal would
 * be wrong twice — nothing was there to remove, and the removal is idempotent.
 *
 * Read-only in the strict sense the catalogue uses: markers are an overlay, no
 * primitive is created, moved or modified.
 */
export const reviewMark: ActionHandler = async (params, eda) => {
  const control = namespaceOf(eda, 'dmt_EditorControl');

  if (params?.clear === true) {
    const remove = control.removeIndicatorMarkers;
    if (typeof remove !== 'function') {
      throw new ActionError(
        'NOT_IMPLEMENTED',
        'dmt_EditorControl.removeIndicatorMarkers() is not available — the markers cannot be cleared',
        { path: 'dmt_EditorControl.removeIndicatorMarkers' },
      );
    }
    // Which canvas, if any, is in front — the same read `doc.list` uses, so the
    // two can never disagree about "nothing is focused". `cleared: true` here is
    // idempotent semantics, not optimism: with no canvas, the markers the caller
    // asked to be gone are gone, and reporting the host's `false` as "the canvas
    // refused the removal" would send the caller hunting a canvas that is not
    // open.
    const clearProblems: string[] = [];
    const clearActive = await activeDocument(eda, clearProblems);
    if (clearActive === null) {
      return {
        mode: 'markers' as const,
        cleared: true,
        count: 0,
        marked: [],
        unresolved: [],
        readOnly: true,
        note: 'no active canvas — nothing to remove'
          + (clearProblems.length ? ` (${clearProblems[0]})` : ''),
      };
    }
    const ok = await settle(remove.call(control));
    return {
      mode: 'markers' as const,
      cleared: Boolean(ok),
      count: 0,
      marked: [],
      unresolved: [],
      readOnly: true,
      note: ok
        ? 'every indicator marker on the focused canvas was removed'
        : 'the canvas refused the removal — an unsupported canvas or an unknown tab',
    };
  }

  const raw = Array.isArray(params?.marks) ? (params.marks as unknown[]) : [];
  if (raw.length === 0) {
    throw new ActionError(
      'BAD_REQUEST',
      'review.mark needs params.marks (one entry per finding), or {clear: true} to remove the markers',
    );
  }
  const marks = reviewMarks(raw);

  const focus = params?.focus == null ? null : Number(params.focus);
  if (focus !== null && (!Number.isInteger(focus) || focus < 1 || focus > marks.length)) {
    throw new ActionError(
      'BAD_REQUEST',
      `params.focus is a 1-based position in marks (1..${marks.length}), got ${JSON.stringify(params?.focus)}`,
      { focus: params?.focus ?? null, count: marks.length },
    );
  }

  // The guard first: a uuid that does not match the focused page refuses before
  // any position is read, so a wrong tab cannot produce markers.
  await guardPage(eda, params?.pageUuid);

  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  if (active && active.type !== 'page' && active.type !== 'schematic') {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `the focused document is a ${active.type}, not a schematic page — markers would land on the `
        + 'wrong canvas. Focus the schematic page the findings are about.',
      { active },
    );
  }

  const page = await componentPositions(eda);
  const marked: Array<Record<string, unknown>> = [];
  const unresolved: Array<Record<string, unknown>> = [];
  for (const mark of marks) {
    const label = {
      position: mark.position,
      ref: mark.ref,
      ruleId: mark.ruleId,
      severity: mark.severity,
      text: mark.text,
    };
    if (!mark.ref) {
      unresolved.push({ ...label, reason: 'the finding names no ref — there is nothing to point at' });
      continue;
    }
    const hit = page.positions.get(mark.ref.toUpperCase());
    if (!hit) {
      unresolved.push({
        ...label,
        reason: `no component with this designator on the focused page (${page.positions.size} `
          + `designator(s) in ${page.components} component(s))`,
      });
      continue;
    }
    marked.push({
      ...label,
      marker: marked.length + 1,
      primitiveId: hit.primitiveId,
      designator: hit.designator,
      x: hit.x,
      y: hit.y,
    });
  }

  const boxes = marked.map((entry) => {
    const x = entry.x as number;
    const y = entry.y as number;
    return {
      type: 'rectangle',
      left: x - REVIEW_MARK_SIZE,
      right: x + REVIEW_MARK_SIZE,
      top: y + REVIEW_MARK_SIZE,
      bottom: y - REVIEW_MARK_SIZE,
    };
  });

  // One call for the whole pass: the colour and the line width belong to the
  // call, not to a marker, so severities cannot be coloured differently without
  // splitting the pass into one call per severity — a decision the oracle has
  // not made, so it is not taken here.
  const wantMarkers = params?.markers !== false;
  const generate = control.generateIndicatorMarkers;
  let mode: 'markers' | 'list' = 'markers';
  let attempted = 0;
  let accepted = 0;
  let markerReason = '';
  if (!wantMarkers) {
    mode = 'list';
    markerReason = 'markers: false — the jump list was asked for, so nothing was drawn';
  } else if (boxes.length === 0) {
    markerReason = 'no ref resolved to a position on this page, so there was nothing to draw';
  } else if (typeof generate !== 'function') {
    mode = 'list';
    markerReason = 'dmt_EditorControl.generateIndicatorMarkers() is not available on this editor — '
      + 'degraded to the jump list (ref + coordinates); nothing was drawn';
  } else {
    attempted = boxes.length;
    const color = parseColor(params?.color) ?? DEFAULT_MARKER_COLOR;
    // `focus` wins the zoom: zooming to all markers and then to one of them
    // would make which rectangle is in view depend on call ordering.
    const zoom = params?.zoom === true && focus === null;
    const ok = await settle(generate.call(control, boxes, color, 2, zoom));
    if (ok) {
      accepted = boxes.length;
    } else {
      mode = 'list';
      markerReason = 'the canvas refused the markers (unsupported canvas or unknown tab) — '
        + 'degraded to the jump list';
    }
  }

  let focused: Record<string, unknown> | null = null;
  if (focus !== null) {
    const target = marks[focus - 1];
    const base = {
      position: target.position,
      ref: target.ref,
      ruleId: target.ruleId,
      severity: target.severity,
    };
    const landed = marked.find((entry) => entry.position === target.position);
    const zoomToRegion = control.zoomToRegion;
    if (!landed) {
      focused = { ...base, zoomed: false, reason: 'this finding has no position on this page, so there is nothing to zoom to' };
    } else if (typeof zoomToRegion !== 'function') {
      focused = { ...base, zoomed: false, reason: 'dmt_EditorControl.zoomToRegion() is not available on this editor' };
    } else {
      const x = landed.x as number;
      const y = landed.y as number;
      const pad = REVIEW_MARK_SIZE + REVIEW_MARK_PAD;
      try {
        const ok = await settle(zoomToRegion.call(control, x - pad, x + pad, y + pad, y - pad));
        focused = {
          ...base, x, y, zoomed: Boolean(ok),
          ...(ok ? {} : { reason: 'the canvas refused the zoom (unsupported canvas or unknown tab)' }),
        };
      } catch (error) {
        focused = { ...base, x, y, zoomed: false, reason: `zoomToRegion threw: ${String((error as Error)?.message ?? error)}` };
      }
    }
  }

  const notes: string[] = [];
  if (page.withoutPosition) {
    notes.push(`${page.withoutPosition} primitive(s) on the page carry no designator or no numeric position and cannot be pointed at`);
  }
  if (active === null) {
    notes.push('the editor reported no active document — the markers land on whichever canvas was focused last'
      + (problems.length ? ` (${problems[0]})` : ''));
  }
  if (!params?.pageUuid) {
    notes.push('no pageUuid was given, so the page was not verified against a uuid; pass one to make a wrong tab a refusal');
  }
  if (unresolved.length) {
    notes.push(`${unresolved.length} finding(s) could not be pointed at on this page and were not drawn`);
  }
  if (problems.length) {
    notes.push(...problems.map((problem) => `a read failed: ${problem}`));
  }

  return {
    mode,
    cleared: false,
    page: {
      components: page.components,
      designators: page.positions.size,
      withoutPosition: page.withoutPosition,
      active: active ? { uuid: active.uuid, type: active.type, source: active.source } : null,
    },
    count: marks.length,
    marked,
    unresolved,
    markers: { attempted, accepted, ...(markerReason ? { reason: markerReason } : {}) },
    ...(focused ? { focused } : {}),
    readOnly: true,
    note: 'markers are geometric: generateIndicatorMarkers takes shapes, not text. marked[k-1] is '
      + 'marker k (1-based, in the order drawn) — `position` is the caller\'s own finding order, and '
      + '`marker` is the drawn order. The API has no per-marker text, so the rule id, the severity '
      + 'and the one-line summary travel in this table.',
    ...(notes.length ? { notes } : {}),
  };
};

// --------------------------------------------------------------------------
// 025: the document file / document source reads, and the two DRC checks
// --------------------------------------------------------------------------

/**
 * The permission gates the type package documents on `sys_FileManager`.
 *
 * Reported in every refusal's `detail` instead of being asserted as the cause.
 * The connector observes a `throw`; it cannot see the extension's grants, so
 * "you lack a permission" is a claim it has no way to check. What it *can* hand
 * back is the host's own words plus the gate the declaration names for *that*
 * call — which is the difference between an actionable refusal and a blank one.
 */
const DOCUMENT_EXPORT_GATE = '工程设计图 > 文件导出 — getDocumentFile / getSchematicFile';
const PROJECT_DOWNLOAD_GATE =
  '工程管理 > 下载工程 — getProjectFile / getProjectFileByProjectUuid';
const FILE_READ_GATES: readonly string[] = [DOCUMENT_EXPORT_GATE, PROJECT_DOWNLOAD_GATE];

/** One `sys_FileManager` read: where it is, what it is gated on, what empty means. */
type FileManagerRead = {
  /** The `eda.*` path, spelled so an error names the exact method. */
  path: string;
  /**
   * The gate *this* call is documented under, or `null` when the declaration
   * names none. `null` is a real value and is reported as such: quoting a gate
   * the type package does not attach to this call would be an invented fact
   * (`getDocumentSource` is documented `@beta` with no permission note at all).
   */
  gate: string | null;
  /** What the declaration says an `undefined` return means. */
  emptyMeans: string;
  /**
   * What the read covers, as a fact for the caller rather than a label for the
   * action. Measured 2026-09-23: `getDocumentFile` hands back the **focused
   * document** (plus the library documents it references), NOT the project, so a
   * caller that assumed project scope would silently review one page
   * (`outputs/025_probe_p1_document_file.txt`).
   */
  scope: 'document' | 'project';
};

const DOCUMENT_FILE_READ: FileManagerRead = {
  path: 'sys_FileManager.getDocumentFile',
  gate: DOCUMENT_EXPORT_GATE,
  emptyMeans: 'no document is open or the read failed',
  scope: 'document',
};

const PROJECT_FILE_READ: FileManagerRead = {
  path: 'sys_FileManager.getProjectFile',
  gate: PROJECT_DOWNLOAD_GATE,
  emptyMeans: 'no project is open or the read failed',
  scope: 'project',
};

const DOCUMENT_SOURCE_READ: FileManagerRead = {
  path: 'sys_FileManager.getDocumentSource',
  gate: null,
  emptyMeans: 'no document is open or the read failed',
  scope: 'document',
};

/**
 * The one `sys_FileManager` call the bridge **writes** with (R1-3), described
 * in the read table's shape so its refusals are reported the same way.
 *
 * `setDocumentSource(source)` is `@beta` with a `Promise<boolean>` and no
 * permission note in the declaration — the same "no gate documented" answer
 * `getDocumentSource` gets, which is why `gate: null` here is a reading rather
 * than a missing value. `emptyMeans` is unused on this path (nothing routes a
 * write through `readArchive`) and is worded for a boolean answer so it cannot
 * mislead a later reader who greps it.
 */
const DOCUMENT_SOURCE_WRITE: FileManagerRead = {
  path: 'sys_FileManager.setDocumentSource',
  gate: null,
  emptyMeans: 'the source was not applied (this call answers a boolean, never undefined)',
  scope: 'document',
};

/**
 * One budget for both `sys_FileManager` reads **and the one source write**, and
 * the daemon's is what binds.
 *
 * The daemon gives these actions the default `ACTION_TIMEOUT` of 30 s
 * (`protocol.timeout_for` does not name `sys.set_document_source` either — it
 * is a newly registered action). A connector deadline *longer* than the
 * daemon's can never be observed — the caller gets the daemon's TIMEOUT and
 * this action's honest verdict never arrives — so the two are deliberately
 * equal rather than merely compatible.
 */
const DOCUMENT_READ_TIMEOUT_MS = 30_000;

/**
 * A host error as `name: message`, with the name said only once.
 *
 * The host's own `Error.message` sometimes already begins with its name
 * (`"Error: 指定的主题消息在对应的画布内没有相关订阅"` — measured 2026-09-23), so a
 * caller that always prefixes reports `threw Error: Error: …`. The prefix is
 * therefore added only when the message does not already carry it, and the parts
 * travel separately in `detail` either way.
 */
function hostErrorText(error: unknown): { name: string; message: string; text: string } {
  const host = error as { name?: unknown; message?: unknown } | null;
  const name = typeof host?.name === 'string' && host.name ? host.name : typeof error;
  const message = String(host?.message ?? error);
  return {
    name,
    message,
    text: message.startsWith(`${name}:`) ? message : `${name}: ${message}`,
  };
}

/**
 * The refusal of one `sys_FileManager` read, as an error that names what happened.
 *
 * Both archive reads are documented to `throw` when the extension lacks a grant
 * ("没有权限调用将始终 throw Error"), and this side has no way to read the
 * extension's grants. So the host's message is carried through verbatim, the
 * gate the declaration names *for this call* is quoted first, and
 * `detail.thrown` separates a refusal from a *missing method* — a distinction
 * that stayed invisible for as long as nothing wrote it down.
 */
function fileReadFailure(spec: FileManagerRead, error: unknown): ActionError {
  if (isActionError(error)) return error;
  const host = hostErrorText(error);
  const gate = spec.gate
    ? `the type package documents this call's gate as "${spec.gate}"`
    : 'the type package documents no permission gate for this call';
  return new ActionError(
    'CONNECTOR_ERROR',
    `${spec.path} threw ${host.text}. The connector cannot read this `
      + "extension's grants, so whether a permission is missing is not knowable from "
      + `here; ${gate} (the gates it does document: ${FILE_READ_GATES.join('; ')})`,
    {
      path: spec.path,
      thrown: true,
      errorName: host.name,
      errorMessage: host.message,
      gate: spec.gate,
      permissions: FILE_READ_GATES,
    },
  );
}

/** A host `File` as base64 plus the metadata a caller needs to write it out. */
async function hostFilePayload(
  file: any,
  path: string,
): Promise<{ name: string; mime: string; bytes: number; data: string; isZip: boolean }> {
  const member = readMember(file, 'arrayBuffer');
  if (typeof member.value !== 'function') {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${path} returned an object with no arrayBuffer() — its bytes cannot be read`,
      { path, observed: member.error ?? typeof file },
    );
  }
  const buffer = new Uint8Array(await settle(member.value.call(file)));
  if (buffer.byteLength === 0) {
    // The rule `export.fab` learned, applied before it can bite: an empty file is
    // a *failure*, not a small one. Zero bytes fed to the offline pipeline would
    // read as "a project with nothing in it" and the report would be wrong in the
    // reassuring direction.
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${path} returned a zero-byte file — an empty export is not a small one`,
      { path, bytes: 0 },
    );
  }
  const given = readMember(file, 'name').value;
  const type = readMember(file, 'type').value;
  return {
    // A host-provided name becomes a path on the writing side, so separators are
    // stripped before it can climb out of the caller's output directory.
    name: typeof given === 'string' && given ? given.replace(/[\\/]+/g, '_').trim() : '',
    mime: typeof type === 'string' && type ? type : 'application/octet-stream',
    bytes: buffer.byteLength,
    data: bytesToBase64(buffer),
    isZip: buffer.length > 1 && buffer[0] === 0x50 && buffer[1] === 0x4b,
  };
}

/**
 * The archive read both `sys.get_document_file` and `sys.get_project_file` run.
 *
 * One implementation because the only differences are the `eda.*` path, the gate
 * the declaration names, and what the archive covers — and a second copy of this
 * error handling is exactly how the two would drift into answering differently
 * about the same host behaviour. The declaration's three arguments are passed
 * positionally and in order (`fileName, password, fileType`), with an omitted
 * optional forwarded as `undefined` rather than `''`: the host drops an argument
 * it dislikes without rejecting, so the *shape* of the call is part of the
 * measurement.
 */
async function readArchive(
  action: string,
  spec: FileManagerRead,
  params: Record<string, unknown>,
  eda: Eda,
): Promise<unknown> {
  const requested = params?.fileType === undefined ? 'epro2' : String(params.fileType);
  if (requested !== 'epro2' && requested !== 'epro') {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} needs params.fileType to be epro2 or epro `
        + `(got ${JSON.stringify(params?.fileType)})`,
    );
  }
  const fileName = typeof params?.fileName === 'string' ? params.fileName.trim() : '';
  const password = typeof params?.password === 'string' ? params.password : '';
  const timeoutMs = Number.isFinite(Number(params?.timeoutMs))
    ? Math.min(Math.max(Number(params?.timeoutMs), 200), 600_000)
    : DOCUMENT_READ_TIMEOUT_MS;
  const call = requireFn(eda, spec.path);

  let file: any;
  try {
    file = await raceHostCall(
      settle(call(fileName || undefined, password || undefined, requested)),
      spec.path,
      timeoutMs,
      'the host drops an argument it dislikes rather than rejecting it, and this '
        + 'call is gated on a grant the connector cannot see',
    );
  } catch (error) {
    throw fileReadFailure(spec, error);
  }
  if (!file) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${spec.path} returned ${file === null ? 'null' : 'undefined'} — the declaration says `
        + `that means ${spec.emptyMeans}; nothing was exported`,
      { path: spec.path, fileType: requested, empty: true },
    );
  }

  const payload = await hostFilePayload(file, spec.path);
  return {
    fileType: requested,
    source: spec.path,
    scope: spec.scope,
    encoding: 'base64',
    ...payload,
    ...(payload.isZip
      ? {}
      : {
          note: 'the first bytes are not the ZIP magic "PK" — an .epro2 is a ZIP '
            + 'archive, so these bytes will not parse through the offline pipeline',
        }),
  };
}

/**
 * `sys.get_document_file` — the **focused document** as an `.epro`/`.epro2` archive.
 *
 * The online half of the offline pipeline: the bytes are the same kind of archive
 * `boardwise review` already reads, so a live page goes through
 * `load_epru_text → build_schematic_model` with **no rule changes** — provided
 * the host hands the file over. The declaration gates the call on
 * 工程设计图 > 文件导出 and says a missing grant throws every time, so "it worked"
 * is a fact about this editor's grants rather than about the API's shape; the
 * probe record is `outputs/025_probe_p1_document_file.txt`, and
 * `detail.permissions` travels with every refusal so a caller knows what to ask
 * the user to enable.
 *
 * `scope: 'document'` is reported because it was measured, not assumed: the
 * archive holds the focused page plus the library documents it references, so a
 * caller after the whole project needs `sys.get_project_file` instead
 * (batch 2's A-tier ladder is built on exactly this distinction).
 */
export const sysGetDocumentFile: ActionHandler = (params, eda) =>
  readArchive('sys.get_document_file', DOCUMENT_FILE_READ, params, eda);

/**
 * `sys.get_project_file` — the **whole open project** as an `.epro`/`.epro2` archive.
 *
 * This is the one call that yields a complete design in a single payload, which
 * is why batch 2's data path tries it first (tier `project-file`): one archive
 * means one parse, and the offline pipeline then sees the same file a human
 * would have exported by hand — every page, every library document, the PCB.
 *
 * The declaration gates it on **工程管理 > 下载工程**, a *different* gate from
 * `getDocumentFile`'s, so "the document export works" does not imply this one
 * does. That is worth stating plainly: the permission question has to be asked
 * per call, which is what `outputs/025b_project_file.txt` records and what the
 * A-tier ladder exists to survive when the answer is no.
 */
export const sysGetProjectFile: ActionHandler = (params, eda) =>
  readArchive('sys.get_project_file', PROJECT_FILE_READ, params, eda);

// --------------------------------------------------------------------------
// 038Q3 / 038Q6: one library file, by explicit uuid, read-only
// --------------------------------------------------------------------------

/**
 * The whole configuration of a library-file read (038Q6).
 *
 * `lib.symbol_file.get` (038Q3) and `lib.footprint_file.get` (038Q6) are the
 * same read with a different method: same closed key set, same two container
 * types, same deadline, same argument order, same failure ladder. Everything
 * that differs between them is in this record — a second copy of that ladder is
 * exactly how the two would drift into answering differently about the same
 * host behaviour, so the difference is data and the behaviour is written once.
 */
type LibraryFileRead = {
  /** The `eda.*` path, spelled so every refusal names the exact method. */
  path: string;
  /**
   * The gate the declaration attaches to *this* call, quoted on its own.
   *
   * Kept out of the 025 archive reads' `FILE_READ_GATES` on purpose: that array
   * is those actions' refusal detail and a contract old consumers read, and
   * neither library batch gets to grow it. A refusal here names this call's gate
   * and carries it in `detail.permissions` as a one-element list.
   */
  gate: string;
  /** What the file is a file *of*, used in prose only (`symbol`, `footprint`). */
  noun: string;
};

/** The two container types the declaration allows — and nothing else. */
const LIBRARY_FILE_TYPES: readonly string[] = ['elibz2', 'elibz'];
/** Parameters both actions accept; anything else is refused by name. */
const LIBRARY_FILE_KEYS: readonly string[] = ['uuid', 'libraryUuid', 'fileType'];
/**
 * The connector's deadline for the one call.
 *
 * Equal to the daemon's default `ACTION_TIMEOUT` (30 s) for the reason the
 * archive reads document: a connector deadline longer than the daemon's can
 * never be observed, because the caller has already been told TIMEOUT. Not a
 * parameter — neither batch widens the contract.
 */
const LIBRARY_FILE_TIMEOUT_MS = 30_000;

/** 038Q3's read: one symbol's own container file. */
const SYMBOL_FILE_READ: LibraryFileRead = {
  path: 'sys_FileManager.getSymbolFileBySymbolUuid',
  gate: '团队库 > 下载库 — getSymbolFileBySymbolUuid',
  noun: 'symbol',
};

/**
 * 038Q6's read: one footprint's own container file.
 *
 * The method exists on the running editor — EDA 4.1.93's official connector
 * answered `eda.sys_FileManager.getFootprintFileByFootprintUuid` as a `function`
 * with arity 3 (`outputs/review/038q6/footprint-file-api-probe-v2.json`) — but
 * present is not *working*: whether the host exports this file, what the
 * container holds and where its PAD records are, are all unmeasured. That is why
 * this read hands the bytes back and claims nothing about them.
 */
const FOOTPRINT_FILE_READ: LibraryFileRead = {
  path: 'sys_FileManager.getFootprintFileByFootprintUuid',
  gate: '团队库 > 下载库 — getFootprintFileByFootprintUuid',
  noun: 'footprint',
};

/** A value as a short JSON-safe phrase, for refusal messages only. */
function describeParam(value: unknown): string {
  if (value === undefined) return 'undefined';
  if (value === null) return 'null';
  if (Array.isArray(value)) return `an array of ${value.length}`;
  if (typeof value === 'object') return 'an object';
  if (typeof value === 'string') return `a string of ${value.length} chars`;
  return `a ${typeof value}`;
}

/**
 * The refusal of a library-file read.
 *
 * Same belief as `fileReadFailure` — the connector observes a `throw` and
 * cannot read the extension's grants, so "you lack a permission" is a claim it
 * has no way to check — with this call's own gate and its own one-element
 * permission list. A `NOT_IMPLEMENTED` from `requireFn` is *not* a refusal and
 * travels first, so a missing method is never dressed as a permission problem.
 *
 * Takes the spec rather than the action name because the action name is already
 * in the caller's own `BAD_REQUEST` texts: the throw is the host's answer, and
 * Q3's message for it names the path, not the action.
 */
function libraryFileFailure(spec: LibraryFileRead, error: unknown): ActionError {
  if (isActionError(error)) return error;
  const host = hostErrorText(error);
  return new ActionError(
    'CONNECTOR_ERROR',
    `${spec.path} threw ${host.text}. The connector cannot read this `
      + "extension's grants, so whether a permission is missing is not knowable from "
      + `here; the type package documents this call's gate as "${spec.gate}" `
      + '(team library > download library)',
    {
      path: spec.path,
      thrown: true,
      errorName: host.name,
      errorMessage: host.message,
      gate: spec.gate,
      permissions: [spec.gate],
    },
  );
}

/**
 * `lib.symbol_file.get` — one library symbol's **file**, by explicit uuid (038Q3).
 *
 * `lib.symbol.get` answers metadata: measured 2026-11-11 on EDA 4.1.93, one
 * real symbol came back with name, uuid, classification and otherProperty and
 * **no pins and no body geometry** (`outputs/review/038q3/ams1117.symbol.get.json`).
 * The geometry exists, but inside the symbol's own container, and the host call
 * that hands that container over is `getSymbolFileBySymbolUuid` — present as a
 * `function` with arity 3 in the same run's `sys.probe`. Present is not
 * *working*: permissions, the returned `File` and the container format are all
 * still unmeasured, which is why this action reports what the host produced and
 * claims nothing about the bytes beyond their first two bytes.
 *
 * The contract is narrow on purpose, because every wider shape would be a guess:
 *
 * 1. **One uuid, one file.** `uuid` is a single non-empty string. An array is
 *    refused rather than fanned out: a batch answer would make "which of these
 *    files is this?" a question about position, and `lib.symbol.get`'s tolerance
 *    of arrays is not a precedent for a call whose answer is bytes.
 * 2. **`fileType` is required.** The declaration makes it optional, which means
 *    "the host picks" — and what the host picks has not been measured. A caller
 *    states the container it wants rather than silently accepting an unstated
 *    default; the returned bytes still need their own format inspection.
 * 3. **An omitted `libraryUuid` is forwarded as `undefined`**, because the
 *    system library is the host's own default. An empty string is *refused*
 *    instead of being read as "no library": it is neither a library nor an
 *    absence, and defaulting it would answer a question nobody asked.
 * 4. **A file name is not an identity.** `File.name` is forwarded (cleaned, as
 *    every file payload is), but no uuid is ever derived from it *and* the
 *    requested uuid is not echoed back as proof of what the container holds —
 *    that comparison needs an unpacker, which this batch deliberately lacks.
 *
 * `isZip` describes the header only: a `PK` prefix is an observation about two
 * bytes, not a verdict on the elibz/elibz2 layout inside. Reading a file is not
 * permission to open it in the editor or to place anything on a canvas — neither
 * `importProject*`, nor `setDocumentSource`, nor any create/modify/delete is
 * reached from here.
 *
 * The body is `readLibraryFile` below since 038Q6, shared with the footprint
 * read: this line fixes the action name, the path, the gate and the noun, and
 * nothing else about it moved.
 */
export const libSymbolFileGet: ActionHandler = (params, eda) =>
  readLibraryFile('lib.symbol_file.get', SYMBOL_FILE_READ, params, eda);

/**
 * `lib.footprint_file.get` — one library footprint's **file**, by explicit uuid (038Q6).
 *
 * Why it exists: `lib.footprint.get` answers metadata — the package name and the
 * `item` the host holds — and nothing about PAD geometry, so a pad number, a
 * layer and a shape have no source today. The file the host can hand over is the
 * one honest next place to look, and this action only *fetches* it.
 *
 * What it deliberately does not say:
 *
 * - **Not that a file comes back.** The method is present with arity 3 on EDA
 *   4.1.93 (`outputs/review/038q6/footprint-file-api-probe-v2.json`); presence is
 *   not a working call under this editor's grants, and this action reports
 *   whatever the host produced without claiming success.
 * - **Not what is inside.** Nothing is unpacked: `isZip` is the first two bytes,
 *   the host's file name is cleaned and never read as an identity, and the
 *   request uuid is not echoed back as proof of what the container holds. A
 *   manifest name, a docType, a member suffix or a PAD number are all guesses
 *   this batch refuses to make.
 * - **Not that PAD 4 exists.** `U.VOUT*`, the pad numbering and their electrical
 *   relationship are the *next* batch's questions, answered from a real file.
 *
 * The read reaches no writing member of `sys_FileManager`: no import, no
 * `setDocumentSource`, no delete, and no canvas behaviour at all.
 */
export const libFootprintFileGet: ActionHandler = (params, eda) =>
  readLibraryFile('lib.footprint_file.get', FOOTPRINT_FILE_READ, params, eda);

/**
 * The one library-file read both actions run (038Q6).
 *
 * Everything that is behaviour rather than configuration lives here exactly
 * once: the closed key set, the single-non-empty-uuid rule, the omitted-library
 * rule, the required `fileType`, the positional three-argument call with the
 * optional forwarded as `undefined`, the `NOT_IMPLEMENTED`-before-permission
 * ordering, and "complete bytes or a failure". The caller supplies only
 * `action` (for `BAD_REQUEST` texts) and a `LibraryFileRead` spec.
 *
 * `file` is `unknown` rather than `any` on purpose: `hostFilePayload` is the one
 * place that inspects the host object, and it does so through `readMember`, so
 * nothing here needs a widened type to compile.
 */
async function readLibraryFile(
  action: string,
  spec: LibraryFileRead,
  params: Record<string, unknown>,
  eda: Eda,
): Promise<unknown> {
  if (params !== undefined && params !== null
      && (typeof params !== 'object' || Array.isArray(params))) {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} params must be an object, got ${describeParam(params)}`,
    );
  }
  const input = (params ?? {}) as Record<string, unknown>;
  const unknown = Object.keys(input).filter((key) => !LIBRARY_FILE_KEYS.includes(key));
  if (unknown.length) {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} does not take ${unknown.join(', ')}; it accepts `
        + `${LIBRARY_FILE_KEYS.join(', ')}`,
      { unknown, allowed: [...LIBRARY_FILE_KEYS] },
    );
  }

  const rawUuid = input.uuid;
  if (typeof rawUuid !== 'string' || rawUuid.trim() === '') {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} needs uuid to be a single non-empty string, got `
        + `${describeParam(rawUuid)} — one ${spec.noun} per call, never a batch`,
      { param: 'uuid' },
    );
  }
  const uuid = rawUuid.trim();

  let libraryUuid: string | undefined;
  if (input.libraryUuid !== undefined) {
    if (typeof input.libraryUuid !== 'string') {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} libraryUuid must be a string when given, got `
          + `${describeParam(input.libraryUuid)}`,
        { param: 'libraryUuid' },
      );
    }
    if (input.libraryUuid.trim() === '') {
      throw new ActionError(
        'BAD_REQUEST',
        `${action} libraryUuid must be a non-empty uuid when given — an empty `
          + 'string is neither omitted nor a library, and it does not silently '
          + 'become the system library',
        { param: 'libraryUuid' },
      );
    }
    // Forwarded as given: the caller's uuid is a key, not something to rewrite.
    libraryUuid = input.libraryUuid;
  }

  if (typeof input.fileType !== 'string' || !LIBRARY_FILE_TYPES.includes(input.fileType)) {
    throw new ActionError(
      'BAD_REQUEST',
      `${action} needs fileType to be one of ${LIBRARY_FILE_TYPES.join(', ')}, `
        + `got ${describeParam(input.fileType)}${
          input.fileType === undefined
            ? ' — the declaration makes it optional, which leaves the container '
              + 'format to the host, and that is not measured yet'
            : ''
        }`,
      { param: 'fileType', allowed: [...LIBRARY_FILE_TYPES] },
    );
  }
  const fileType = input.fileType;

  // Outside the try on purpose: a missing method is `NOT_IMPLEMENTED` naming the
  // path, never a permission story. The wrapper is not decoration — `requireFn`
  // walks `eda.sys_FileManager.<method>` with bare member reads, and the host
  // hands out objects whose reads can throw (the hazard measured on 2026-09-14,
  // see `getState`). An unreadable path is "this editor cannot be asked", which
  // is what NOT_IMPLEMENTED says; letting the raw throw out would answer
  // INTERNAL and hide the method name.
  let call: (...args: any[]) => any;
  try {
    call = requireFn(eda, spec.path);
  } catch (error) {
    if (isActionError(error)) throw error;
    throw new ActionError(
      'NOT_IMPLEMENTED',
      `${spec.path} is not readable in this editor version `
        + `(${String((error as Error)?.message ?? error)})`,
      { path: spec.path, readError: true },
    );
  }

  let file: unknown;
  try {
    // Declaration order, positionally: (uuid, libraryUuid?, fileType). An
    // omitted library travels as `undefined` rather than as `''` — the host
    // drops an argument it dislikes without rejecting, so the *shape* of the
    // call is part of the measurement.
    file = await raceHostCall(
      settle(call(uuid, libraryUuid, fileType)),
      spec.path,
      LIBRARY_FILE_TIMEOUT_MS,
      'the three arguments are positional (uuid, libraryUuid, fileType) and an '
        + 'omitted library must be forwarded as undefined',
    );
  } catch (error) {
    throw libraryFileFailure(spec, error);
  }

  if (file === undefined || file === null) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${spec.path} returned ${file === null ? 'null' : 'undefined'} — `
        + 'the declaration says that means no file was produced for this uuid '
        + '(not found, not downloadable, or a grant the connector cannot see); '
        + `an absent file is not an empty ${spec.noun} and nothing was read`,
      { path: spec.path, uuid, libraryUuid: libraryUuid ?? null, fileType, empty: true },
    );
  }

  // Complete bytes or a failure: `hostFilePayload` refuses a missing
  // `arrayBuffer` and a zero-byte answer rather than reporting a truncated file.
  const payload = await hostFilePayload(file, spec.path);
  return {
    uuid,
    libraryUuid: libraryUuid ?? null,
    fileType,
    source: spec.path,
    apiStatus: 'beta',
    encoding: 'base64',
    ...payload,
  };
}

/** Default and ceiling for `sys.get_document_source`'s `maxChars`. */
const SOURCE_DEFAULT_MAX_CHARS = 65_536;
const SOURCE_MAX_MAX_CHARS = 4_000_000;
/** How much of a truncated source is echoed from the end, to recognise its shape. */
const SOURCE_TAIL_CHARS = 1_024;

// --------------------------------------------------------------------------
// 1223: self-contained UTF-8 + SHA-256 (no host crypto / TextEncoder needed)
// --------------------------------------------------------------------------

/**
 * Encode a JS string to UTF-8 bytes.
 *
 * Written out rather than delegating to `TextEncoder`: the extension realm's
 * globals are not guaranteed (`sys.probe` measures `TextEncoder` as one of the
 * unknowns), and a lone surrogate becomes U+FFFD exactly as the Encoding
 * standard specifies. Surrogate pairs are combined into one scalar.
 */
function utf8BytesOf(text: string): Uint8Array {
  const bytes = new Uint8Array(text.length * 3);
  let at = 0;
  const push = (byte: number): void => { bytes[at++] = byte; };
  for (let i = 0; i < text.length; i++) {
    let code = text.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (next >= 0xdc00 && next <= 0xdfff) {
        code = 0x10000 + ((code - 0xd800) << 10) + (next - 0xdc00);
        i += 1;
      } else {
        code = 0xfffd;
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      code = 0xfffd;
    }
    if (code < 0x80) {
      push(code);
    } else if (code < 0x800) {
      push(0xc0 | (code >> 6));
      push(0x80 | (code & 0x3f));
    } else if (code < 0x10000) {
      push(0xe0 | (code >> 12));
      push(0x80 | ((code >> 6) & 0x3f));
      push(0x80 | (code & 0x3f));
    } else {
      push(0xf0 | (code >> 18));
      push(0x80 | ((code >> 12) & 0x3f));
      push(0x80 | ((code >> 6) & 0x3f));
      push(0x80 | (code & 0x3f));
    }
  }
  return bytes.slice(0, at);
}

/** SHA-256 round constants (FIPS 180-4 §4.2.2). */
const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

/** Rotate a 32-bit word right. */
function rotr32(value: number, bits: number): number {
  return ((value >>> bits) | (value << (32 - bits))) >>> 0;
}

/**
 * SHA-256 over the UTF-8 bytes of `text`, as 64 lowercase hex characters.
 *
 * Pure arithmetic + typed arrays — no ambient crypto, no `Math.random`, no
 * host API — so it behaves identically in Node tests and inside the editor
 * extension realm. Reference-checked byte-for-byte against `node:crypto`'s
 * `createHash('sha256')` over ASCII, `"abc"`, CJK/emoji and >1 MB inputs.
 */
function sha256HexUtf8(text: string): string {
  const msg = utf8BytesOf(text);
  const bitLen = msg.length * 8;
  const lenHi = Math.floor(bitLen / 0x100000000) >>> 0;
  const lenLo = bitLen >>> 0;
  const total = ((msg.length + 9 + 63) >> 6) << 6;
  const padded = new Uint8Array(total);
  padded.set(msg);
  padded[msg.length] = 0x80;
  padded[total - 8] = (lenHi >>> 24) & 0xff;
  padded[total - 7] = (lenHi >>> 16) & 0xff;
  padded[total - 6] = (lenHi >>> 8) & 0xff;
  padded[total - 5] = lenHi & 0xff;
  padded[total - 4] = (lenLo >>> 24) & 0xff;
  padded[total - 3] = (lenLo >>> 16) & 0xff;
  padded[total - 2] = (lenLo >>> 8) & 0xff;
  padded[total - 1] = lenLo & 0xff;

  const h = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ]);
  const w = new Uint32Array(64);
  for (let off = 0; off < total; off += 64) {
    for (let t = 0; t < 16; t++) {
      const at = off + t * 4;
      w[t] = ((padded[at] << 24) | (padded[at + 1] << 16)
        | (padded[at + 2] << 8) | padded[at + 3]) >>> 0;
    }
    for (let t = 16; t < 64; t++) {
      const s0 = (rotr32(w[t - 15], 7) ^ rotr32(w[t - 15], 18) ^ (w[t - 15] >>> 3)) >>> 0;
      const s1 = (rotr32(w[t - 2], 17) ^ rotr32(w[t - 2], 19) ^ (w[t - 2] >>> 10)) >>> 0;
      w[t] = (w[t - 16] + s0 + w[t - 7] + s1) >>> 0;
    }
    let a = h[0]; let b = h[1]; let c = h[2]; let d = h[3];
    let e = h[4]; let f = h[5]; let g = h[6]; let hh = h[7];
    for (let t = 0; t < 64; t++) {
      const S1 = (rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25)) >>> 0;
      const ch = ((e & f) ^ (~e & g)) >>> 0;
      const temp1 = (hh + S1 + ch + SHA256_K[t] + w[t]) >>> 0;
      const S0 = (rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22)) >>> 0;
      const maj = ((a & b) ^ (a & c) ^ (b & c)) >>> 0;
      const temp2 = (S0 + maj) >>> 0;
      hh = g; g = f; f = e; e = (d + temp1) >>> 0;
      d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
    }
    h[0] = (h[0] + a) >>> 0; h[1] = (h[1] + b) >>> 0;
    h[2] = (h[2] + c) >>> 0; h[3] = (h[3] + d) >>> 0;
    h[4] = (h[4] + e) >>> 0; h[5] = (h[5] + f) >>> 0;
    h[6] = (h[6] + g) >>> 0; h[7] = (h[7] + hh) >>> 0;
  }
  let hex = '';
  for (let i = 0; i < 8; i++) hex += h[i].toString(16).padStart(8, '0');
  return hex;
}

/**
 * `sys.get_document_source` — one document's source text, **by uuid or the active one**.
 *
 * The declaration is one line (`Promise<string | undefined>`, `@beta`) and says
 * nothing about the format, so this action's job is to hand the string back
 * **unjudged** and let a probe decide what it is. Whether it equals the `.epru`
 * record stream inside an `.epro2` is exactly the question `outputs/025_probe_p2_document_source.txt`
 * answers; the action itself only reports length and, when it truncates, both
 * ends of the text.
 *
 * Both ends, not just the head: a record stream's head is a `DOCHEAD` line and
 * its tail is the last record of the last document, and a reader who sees one
 * without the other cannot tell a truncated dump from a different format.
 *
 * **`uuid` is honoured or the call is refused — never silently dropped** (179,
 * 178b's立案). Until 0.5.11 this action took a `uuid` it never read: the host's
 * `getDocumentSource()` takes **no arguments** (measured arity `0` on EDA
 * 3.2.186, `outputs/179/live/02_probe_checks.json`), so every call returned the
 * **active** document's source. A caller who asked for page A while page B was
 * open got B's stream under A's name and no hint that anything had gone wrong —
 * `outputs/178b/live/02_fullsrc_b4298962367251c8.json` is exactly that: asked
 * for `b4298962367251c8`, answered with `790ff841f8a73c11`'s `DOCHEAD`.
 *
 * The host has no by-uuid read channel, and opening the document to reach it
 * would be a side effect this read is not entitled to (it would move the user's
 * tab). So the honest shape is: `uuid` equal to the active document reads it;
 * `uuid` naming any other document is refused with `DOC_NOT_ACTIVE` and the
 * `doc.open` that would make it readable. Omitting `uuid` keeps the old
 * behaviour — read whatever is active — and `maxChars` is untouched.
 */
export const sysGetDocumentSource: ActionHandler = async (params, eda) => {
  const PATH = 'sys_FileManager.getDocumentSource';
  const bag: Record<string, unknown> = params ?? {};
  let maxChars = SOURCE_DEFAULT_MAX_CHARS;
  if (params?.maxChars !== undefined) {
    const wanted = Number(params.maxChars);
    if (!Number.isFinite(wanted) || wanted < 256 || wanted > SOURCE_MAX_MAX_CHARS) {
      throw new ActionError(
        'BAD_REQUEST',
        `sys.get_document_source params.maxChars must be a number between 256 and `
          + `${SOURCE_MAX_MAX_CHARS} (got ${JSON.stringify(params.maxChars)})`,
      );
    }
    maxChars = Math.floor(wanted);
  }

  // 1223: opt-in paging and whole-source hash. The legacy shape is untouched
  // unless the caller passes an explicit `offset` key (including offset: 0)
  // or `withHash: true`; see the return branch below.
  const explicitOffset = 'offset' in bag;
  let offset = 0;
  if (explicitOffset) {
    const wantedOffset = bag.offset;
    if (
      typeof wantedOffset !== 'number'
      || !Number.isInteger(wantedOffset)
      || wantedOffset < 0
    ) {
      throw new ActionError(
        'BAD_REQUEST',
        'sys.get_document_source params.offset must be a non-negative integer '
          + `(got ${JSON.stringify(wantedOffset)})`,
      );
    }
    offset = wantedOffset;
  }
  if (bag.withHash !== undefined && typeof bag.withHash !== 'boolean') {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.get_document_source params.withHash must be a boolean '
        + `(got ${JSON.stringify(bag.withHash)})`,
    );
  }
  const paged = explicitOffset || bag.withHash === true;

  // The guard 178b's立案 asked for: a `uuid` that is not the active document's
  // cannot be answered by this host call, so it is refused rather than answered
  // with somebody else's source. `activeDocument` is the one shared reader of
  // "which document is active", so this guard and `doc.list` can never disagree
  // about the fact they are both reporting.
  const requested = typeof params?.uuid === 'string' ? params.uuid.trim() : '';
  // R1-2: "which document is this?" is read on every call now, not only when the
  // caller named one — the answer carries it (`uuid` / `name` / `type`).
  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  const activeUuid = active?.uuid ?? null;
  if (requested) {
    if (activeUuid !== requested) {
      throw new ActionError(
        'DOC_NOT_ACTIVE',
        `${PATH} takes no arguments — it reads the **active** document's source and nothing else `
          + `(measured arity 0 on EDA 3.2.186). Asked for uuid ${requested} while the active document `
          + `is ${activeUuid ?? '(none)'}, so answering would have returned the wrong document's source. `
          + 'Open the document you meant (`doc.open {uuid}`) and read again, or omit `uuid` to read '
          + 'whatever is active',
        {
          uuid: requested,
          activeUuid,
          hostCall: PATH,
          hostArity: 0,
          ...(problems.length ? { notes: problems } : {}),
        },
      );
    }
  }

  const call = requireFn(eda, PATH);

  let source: unknown;
  try {
    source = await raceHostCall(
      settle(call()),
      PATH,
      DOCUMENT_READ_TIMEOUT_MS,
      'this read takes no arguments, so a hang means the host never answered',
    );
  } catch (error) {
    throw fileReadFailure(DOCUMENT_SOURCE_READ, error);
  }
  if (typeof source !== 'string') {
    // `undefined` is documented ("当前未打开文档或数据获取失败") and null is not,
    // but both mean the same thing to a caller: there is no text. Reported as a
    // failure with the observed kind rather than as an empty string, because an
    // empty string is a *value* an equivalence check would happily compare.
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} returned ${source === undefined ? 'undefined' : source === null ? 'null' : typeof source} `
        + '— the declaration says undefined means no document is open or the read failed',
      { path: PATH, kind: source === undefined ? 'undefined' : typeof source },
    );
  }
  const identity = await sourceIdentity(eda, active, problems);
  const chars = source.length;
  if (paged) {
    if (offset > chars) {
      throw new ActionError(
        'BAD_REQUEST',
        `sys.get_document_source params.offset ${offset} is beyond the source `
          + `length ${chars} (offset must be <= chars)`,
        { offset, chars },
      );
    }
    // M1 marker: the slice starts at the caller's offset. Mutating this to a
    // constant 0 must turn the multi-page reconstruction test red.
    const pageStart = offset;
    const truncated = (pageStart + maxChars) < chars;
    const data = source.slice(pageStart, pageStart + maxChars);
    const nextOffset = truncated ? pageStart + data.length : null;
    const windowNote = truncated
      ? `paged: \`data\` is the window [${pageStart}, ${pageStart + data.length}) of `
        + `${chars} characters; \`tail\` echoes the last ${SOURCE_TAIL_CHARS} for `
        + 'orientation only and is never part of `data`'
      : `paged: \`data\` is the window [${pageStart}, ${pageStart + data.length}) of `
        + `${chars} characters (the end of the source)`;
    return {
      source: PATH,
      ...identity,
      chars,
      maxChars,
      offset: pageStart,
      truncated,
      data,
      headLines: (data.match(/\n/g) ?? []).length,
      totalChars: chars,
      nextOffset,
      ...(bag.withHash === true ? { sourceSha256: sha256HexUtf8(source) } : {}),
      ...(truncated ? { tail: source.slice(-SOURCE_TAIL_CHARS) } : {}),
      note: windowNote,
      ...(problems.length ? { notes: problems } : {}),
    };
  }
  const truncated = chars > maxChars;
  const data = truncated ? source.slice(0, maxChars) : source;
  return {
    source: PATH,
    ...identity,
    chars,
    maxChars,
    truncated,
    data,
    headLines: (data.match(/\n/g) ?? []).length,
    ...(truncated
      ? {
          tail: source.slice(-SOURCE_TAIL_CHARS),
          note: `truncated to the first ${maxChars} characters; \`tail\` echoes the last `
            + `${SOURCE_TAIL_CHARS}, so both ends of the stream are inspectable`,
        }
      : {}),
    ...(chars === 0 ? { note: 'the host returned an empty string' } : {}),
    ...(problems.length ? { notes: problems } : {}),
  };
};

/**
 * `sys.set_document_source` — rewrite the **active** document's source (R1-3).
 *
 * A **reconnaissance instrument**, not a maintenance action, and the docstring
 * says so because the discipline it needs cannot be enforced in code. 178b
 * filed the hole and 179 named it: the bridge can *read* a document's source
 * (`sys.get_document_source`) but nothing could *write* one, so whether
 * `doc.rename`'s measured `NOT_SUPPORTED` on 3.2.186 (the host has
 * `modifySchematicPageName`, answers falsy, and the project's own listing never
 * changes — `outputs/179/live/`) can be repaired through the source channel was
 * unmeasurable: `sys.probe`'s `call` mode is a closed read-only allowlist by
 * design, so no probe could reach the write. The R1-3 ruling (2026-10-12) chose
 * option 1 of the two the acceptance report offered — add the write behind the
 * confirmation gate rather than keep "setDocumentSource 未验" in pits #47.
 *
 * **Scratch pages only.** The intended use is a page created for the purpose
 * (`sch.doc.new --yes`), rewritten, read back with `sys.get_document_source`,
 * and deleted (`doc.delete_page`) — `outputs/R1/runbook.md` §R1-3 is that
 * procedure. Nothing here checks *which* page it is; the write replaces a whole
 * document's text in one call, which is why it is `risk="dangerous"` and the
 * daemon refuses it without `params.confirm is True` (016's single choke point,
 * the `create` gate's sibling), consuming the flag so the connector never sees
 * it. This action is the newest member of that tier and is the *second* one
 * after `sys.self_update`, so the tier's reviewed set has to carry it.
 *
 * `params.uuid` is **required and must be the active document** — 179's
 * `DOC_NOT_ACTIVE` shape, the same guard `sys.get_document_source` reads with,
 * and the reason it is mandatory here rather than optional: the host's
 * `setDocumentSource(source)` takes the text and nothing else (declared arity
 * 1), so it rewrites whatever document happens to be in front. An unguarded
 * write of a whole document is the one shape this action never has. A `uuid`
 * naming anything else is refused **before** the host call; `doc.open {uuid}`
 * is how a caller makes its target active, and this action will not do it,
 * because moving the user's tab is a side effect a write is not entitled to
 * take silently.
 *
 * The host's own answer travels rather than being trusted. The declaration says
 * `false` means the source was malformed, so anything but `true` is reported as
 * a **failure** naming what the host said — never as a quiet `ok: false`. A
 * `true` is read back (`getDocumentSource()` again) and the answer carries
 * `readBack`: `identical`, `differs`, or `unreadable`. "The host said it
 * worked" and "the document now holds this text" are two different statements
 * (179's lesson), so the second one is measured; a difference is **reported,
 * not judged**, because a host that accepts a document may re-serialise it, and
 * which of the two a difference means is exactly the question the recon exists
 * to answer. The active document is read again after the call too: if the focus
 * moved while the host worked, the text may have landed on the other document
 * and that is said rather than passed over.
 */
export const sysSetDocumentSource: ActionHandler = async (params, eda) => {
  const PATH = 'sys_FileManager.setDocumentSource';
  const source = typeof params.source === 'string' ? params.source : '';
  if (!source) {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.set_document_source needs params.source as a non-empty string — the whole '
        + "document's text, in the form `sys.get_document_source` returns it. An empty "
        + 'string would be a blanket erase, which is not what this instrument is for',
    );
  }
  const requested = typeof params.uuid === 'string' ? params.uuid.trim() : '';
  if (!requested) {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.set_document_source needs params.uuid — the uuid of the document it may rewrite '
        + '(doc.list lists them). The host rewrites whatever document is active, so this '
        + 'write is never unguarded',
    );
  }

  // The guard 179 established for the read half, applied to the write half: the
  // host call cannot address a document, so a uuid that is not the active one
  // is answered with a refusal instead of a rewrite of somebody else's page.
  const problems: string[] = [];
  const active = await activeDocument(eda, problems);
  const activeUuid = active?.uuid ?? null;
  if (activeUuid !== requested) {
    throw new ActionError(
      'DOC_NOT_ACTIVE',
      `${PATH} takes the new text and nothing else (declared arity 1) — it rewrites the `
        + `**active** document's source and nothing else. Asked for uuid ${requested} while the `
        + `active document is ${activeUuid ?? '(none)'}, so calling it would have rewritten a `
        + 'different document. Open the one you meant (`doc.open {uuid}`) and write again',
      {
        uuid: requested,
        activeUuid,
        hostCall: PATH,
        hostArity: 1,
        ...(problems.length ? { notes: problems } : {}),
      },
    );
  }

  const call = requireFn(eda, PATH);
  let answer: unknown;
  try {
    answer = await raceHostCall(
      settle(call(source)),
      PATH,
      DOCUMENT_READ_TIMEOUT_MS,
      'the host may have applied the source before the deadline — re-read the document with '
        + 'sys.get_document_source before writing again',
    );
  } catch (error) {
    if (isActionError(error)) throw error;
    throw fileReadFailure(DOCUMENT_SOURCE_WRITE, error);
  }
  if (answer !== true) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} answered ${describeHostAnswer(answer)} for ${requested} — the declaration `
        + 'returns `false` when the source is malformed, so the document was not rewritten '
        + 'by this call. Nothing here says it was: re-read the document with '
        + '`sys.get_document_source` before changing the text further',
      { uuid: requested, hostAnswer: describeHostAnswer(answer), chars: source.length },
    );
  }

  // "The host said yes" is not the answer a caller asked for; the document
  // holding the text is. A failure to read the text back is a reading
  // (`unreadable`), never a failed write — the write already happened.
  let readBack: 'identical' | 'differs' | 'unreadable' = 'unreadable';
  let readBackChars: number | null = null;
  try {
    const read = requireFn(eda, 'sys_FileManager.getDocumentSource');
    const again = await raceHostCall(
      settle(read()),
      'sys_FileManager.getDocumentSource',
      DOCUMENT_READ_TIMEOUT_MS,
    );
    if (typeof again === 'string') {
      readBackChars = again.length;
      readBack = again === source ? 'identical' : 'differs';
    }
  } catch {
    // Left as `unreadable`: this host would not give the text back, so whether
    // the document holds it is not knowable from here.
  }

  const moved = (await activeDocument(eda, []))?.uuid !== requested;
  return {
    source: PATH,
    uuid: requested,
    type: active?.type ?? null,
    chars: source.length,
    hostAnswer: true,
    readBack,
    readBackChars,
    ...(moved || problems.length
      ? {
          notes: [
            ...(moved
              ? [`the active document changed while the write ran (${requested} before, `
                + 'something else after) — the host rewrites whichever document is in front, '
                + 'so the text may have landed on the other one']
              : []),
            ...problems,
          ],
        }
      : {}),
  };
};

/**
 * The identity `sys.get_document_source` answers with (R1-2): the active
 * document's `uuid` / `name` / `type`, in `doc.list`'s spelling.
 *
 * The host read takes no arguments and reads whatever is active, so before
 * 0.5.12 a caller that omitted `uuid` got a source with no name on it and no
 * way to check it was the document it meant. The identity is read **before**
 * the host call (`active`) and the focus is read again **after** it: if the
 * active document changed in between, the text may belong to either, so all
 * three fields are `null` and `notes` says why — an identity that might be the
 * wrong one is worse than none. The name comes from the same listing
 * `doc.list` builds (`collectDocumentRows`), so the two cannot spell one
 * document two ways; a document that listing does not hold has `name: null`
 * and a note, never a guessed name.
 */
async function sourceIdentity(
  eda: Eda,
  active: ActiveDocumentReading | null,
  problems: string[],
): Promise<{ uuid: string | null; name: string | null; type: string | null }> {
  const unknown = { uuid: null, name: null, type: null };
  if (!active) {
    problems.push('identity: no active document could be read, so the source is not named');
    return unknown;
  }
  const afterRead = await activeDocument(eda, []);
  if (afterRead?.uuid !== active.uuid) {
    problems.push(
      `identity: the active document changed during the read (${active.uuid} before, `
        + `${afterRead?.uuid ?? '(none)'} after) — the source may belong to either, so it is not named`,
    );
    return unknown;
  }
  const rows = await collectDocumentRows(eda, problems, active.uuid);
  const row = rows.find((candidate) => candidate.uuid === active.uuid);
  if (!row) {
    problems.push(
      `identity: ${active.uuid} is not in the open project's document listing, so its name is unknown`,
    );
  }
  return { uuid: active.uuid, name: row ? row.name : null, type: active.type };
}

/** The three arguments both DRC checks take, with this project's defaults. */
function drcArgs(params: Record<string, unknown>): {
  strict: boolean;
  userInterface: boolean;
  includeVerboseError: boolean;
} {
  return {
    // The declaration says the schematic check is "统一为严格检查模式" anyway, and
    // the PCB one likewise; the default matches what the editor itself does.
    strict: params?.strict !== false,
    // Never a default: the editor pops its bottom DRC panel when this is true,
    // and an unattended check that rearranges the user's screen is a side effect
    // nobody asked for. A caller that wants to *watch* it passes true.
    userInterface: params?.userInterface === true,
    includeVerboseError: params?.includeVerboseError !== false,
  };
}

/** Which document a check ran against, plus why that read could not be made. */
async function drcTarget(eda: Eda, problems: string[]): Promise<Record<string, unknown>> {
  const active = await activeDocument(eda, problems);
  return active ? { uuid: active.uuid, type: active.type } : { uuid: null, type: 'unknown' };
}

/** `uuid (type)` for an error message, or the fact that nothing is focused. */
function describeDocument(page: Record<string, unknown>): string {
  const uuid = page?.uuid;
  return typeof uuid === 'string' && uuid
    ? `${uuid} (${String(page.type ?? 'unknown')})`
    : 'no document (the host reported none as focused)';
}

/** The severities the editor's ERC uses; a V4 per-item entry states one as `type`. */
const DRC_SEVERITIES = ['fatalError', 'error', 'warn'] as const;

/** The fields a per-item ERC finding carries and an aggregate count never does. */
const DRC_PER_ITEM_FIELDS = ['rule', 'primitives', 'net'] as const;

/** The severity a schematic DRC entry states, or `null` when it states none. */
function drcEntrySeverity(entry: unknown): string | null {
  const type = plainGet(entry, 'type');
  return typeof type === 'string' && (DRC_SEVERITIES as readonly string[]).includes(type)
    ? type
    : null;
}

/**
 * Whether an ERC entry is a **per-item finding** rather than an aggregate count.
 *
 * Decided by the fields the entry really carries, not by `count` alone: V3
 * answers `{type, count}` per kind (025 §0) while V4.1.93 answers one object per
 * finding with `rule` / `primitives` / net fields (038 O3a). A host that states
 * **both** — a per-item object whose `count` is redundant — was read as an
 * aggregate before this, which dropped its `items` detail *and* claimed the host
 * had only summarised. A legal severity is still required, so an entry whose
 * `type` this build cannot read stays `unparsed` rather than becoming a guess.
 */
function drcEntryIsPerItem(entry: unknown): boolean {
  if (!drcEntrySeverity(entry)) return false;
  for (const key of DRC_PER_ITEM_FIELDS) {
    const value = plainGet(entry, key);
    if (typeof value === 'string' && value) return true;
    if (Array.isArray(value) && value.length > 0) return true;
  }
  return false;
}

/**
 * `sch.drc_check` — the schematic DRC counts, read without touching the editor UI.
 *
 * What the type package promises and what the host does are different here, and
 * both are reported: the declaration overloads `includeVerboseError: true` to
 * resolve an array and `false` to resolve a boolean, and the array's shape
 * **changed between editor generations**. The 025 §0 measurement (V3) found
 * **aggregate counts only** (`[{type: 'fatalError'|'error'|'warn', count}]`);
 * the V4.1.93 measurement behind 038 O3a found **one object per finding**
 * (`{type: 'warn', rule, primitives}` with no `count`), 519 of them for two
 * pages of the test project. Both are read the same way, and the array is still
 * returned **verbatim** under `counts`:
 *
 * - a **per-item** entry — a legal severity (`fatalError`/`error`/`warn`) **plus**
 *   the fields only a finding carries (`rule` / `primitives` / `net`) — is one
 *   finding: it contributes its own `count` when the host stated a sane one, else
 *   **1**, and its `rule` / `primitives` / net fields are kept untouched in
 *   `items`. The identifying fields, not the presence of `count`, decide this: a
 *   V4 object that also states a count is still a finding, and reading it as an
 *   aggregate dropped its evidence and claimed the host had only summarised;
 * - an entry with a numeric `count` and none of those fields is a V3 aggregate
 *   and contributes that count (it is never split into several findings);
 * - anything else (a string, an object with no legal `type`, a missing type) is
 *   counted in `unparsed` rather than folded in as zero.
 *
 * `entryShape` says which of the two shapes this answer was (`aggregate` /
 * `per-item`), so a reader can tell "the host enumerated its findings" from
 * "the host only summarised them". `passed` is `null` — unknown — as soon as
 * any entry was unparsed: a partially understood answer cannot claim a verdict.
 *
 * A boolean answer despite `includeVerboseError: true` is reported as mode
 * `boolean`, not as an empty result: this build said only "passed".
 */
export const schDrcCheck: ActionHandler = async (params, eda) => {
  const PATH = 'sch_Drc.check';
  const args = drcArgs(params);
  const problems: string[] = [];
  const page = await drcTarget(eda, problems);
  const call = requireFn(eda, PATH);

  const started = Date.now();
  let result: unknown;
  try {
    result = await raceHostCall(
      settle(call(args.strict, args.userInterface, args.includeVerboseError)),
      PATH,
      DOCUMENT_READ_TIMEOUT_MS,
      'the host drops an argument it dislikes rather than rejecting it',
    );
  } catch (error) {
    if (isActionError(error)) throw error;
    const host = hostErrorText(error);
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} threw ${host.text}. This call is only meaningful on a `
        + `schematic page — the focused document here is ${describeDocument(page)} — and `
        + 'the type package marks the whole namespace @beta',
      {
        path: PATH,
        args,
        focused: page,
        thrown: true,
        errorName: host.name,
        errorMessage: host.message,
        elapsedMs: Date.now() - started,
      },
    );
  }
  const elapsedMs = Date.now() - started;
  const base = {
    source: PATH,
    checked: true,
    elapsedMs,
    args,
    page,
    uiRequested: args.userInterface,
    ...(problems.length ? { notes: problems } : {}),
  };

  if (Array.isArray(result)) {
    const byType: Record<string, number> = {};
    let total = 0;
    let unparsed = 0;
    let perItem = 0;
    const items: unknown[] = [];
    for (const entry of result) {
      const type = plainGet(entry, 'type');
      const label = typeof type === 'string' && type ? type : '(entry without a type field)';
      const stated = plainGet(entry, 'count');
      // `null`/absent is "did not say", not 0 — and it is what a V4 per-item
      // entry looks like; a numeric string is still read as the count it is.
      const count = stated === undefined || stated === null ? null : Number(stated);
      if (drcEntryIsPerItem(entry)) {
        // V4.1.93 (measured 2026-10-31): one object per finding. A redundant
        // numeric `count` on such an object is still a stated number of
        // findings, so it is used when it is sane — under-reporting is the one
        // direction that must not happen.
        const weight = count !== null && Number.isFinite(count) && count >= 1 ? count : 1;
        perItem += 1;
        byType[label] = (byType[label] ?? 0) + weight;
        total += weight;
        items.push(entry);
      } else if (count !== null && Number.isFinite(count)) {
        byType[label] = (byType[label] ?? 0) + count;
        total += count;
      } else {
        unparsed += 1;
        byType[label] = byType[label] ?? 0;
      }
    }
    return {
      ...base,
      mode: 'counts',
      entryShape: perItem ? 'per-item' : 'aggregate',
      counts: result,
      entries: result.length,
      total,
      byType,
      // A partially understood answer cannot carry a verdict either way.
      passed: unparsed ? null : total === 0,
      ...(unparsed ? { unparsed } : {}),
      ...(items.length ? { items } : {}),
    };
  }
  if (typeof result === 'boolean') {
    return {
      ...base,
      mode: 'boolean',
      counts: null,
      passed: result,
      note: 'the host answered a boolean even though includeVerboseError was true: this '
        + 'build does not hand back per-kind counts, so "passed" is everything it said',
    };
  }
  const rendered = safeJson(result);
  return {
    ...base,
    mode: 'unexpected',
    counts: null,
    passed: null,
    ...(rendered.error ? { unrenderable: rendered.error } : { raw: result }),
    note: 'the answer is neither the declared count array nor a boolean; reported whole '
      + 'rather than reshaped',
  };
};

/** Default and ceiling for `pcb.drc_check`'s inline tree. */
const DRC_TREE_DEFAULT_MAX_CHARS = 200_000;
const DRC_TREE_MAX_MAX_CHARS = 4_000_000;

/** `JSON.stringify` that cannot throw on a cyclic or hostile host object. */
function safeJson(value: unknown): { text: string; error?: string } {
  try {
    return { text: JSON.stringify(value) ?? '' };
  } catch (error) {
    return { text: '', error: String((error as Error)?.message ?? error) };
  }
}

/**
 * The keys a DRC node uses to hold its children.
 *
 * A closed list rather than "any array-valued field", and the difference is not
 * theoretical: measured on the machine 2026-09-23, a real leaf carries
 * `objs: ['err0']` and its containers carry `title: [name, '(1)']`, so a walk
 * that followed *every* array would treat each error as a branch and report
 * **0 items beside a group whose own `count` says 1** — a summary that lies in
 * the reassuring direction, which is the one direction that must not happen
 * (`outputs/025_probe_p4_pcb_drc.txt`).
 */
const DRC_CHILD_KEYS = ['list', 'children', 'errors', 'items', 'groups'] as const;

/** The array-valued children of a DRC node, from {@link DRC_CHILD_KEYS} only. */
function drcChildArrays(node: Record<string, unknown>): unknown[] {
  const out: unknown[] = [];
  for (const key of DRC_CHILD_KEYS) {
    const value = node[key];
    if (Array.isArray(value)) out.push(value);
  }
  return out;
}

/**
 * A DRC node's own `count`, when it states one.
 *
 * The editor puts the number of errors *under* a node on the node itself, which
 * makes it better evidence than anything a walk can derive — it is the host's
 * own answer to "how many?". Read defensively: a node without it returns
 * `null`, never 0, so "did not say" cannot pass for "none".
 */
function drcNodeCount(node: unknown): number | null {
  if (!node || typeof node !== 'object' || Array.isArray(node)) return null;
  const count = Number(plainGet(node, 'count'));
  return Number.isFinite(count) ? count : null;
}

/** The label a DRC leaf carries, from whichever of its own fields exists. */
function drcLeafLabel(item: unknown): string {
  for (const key of ['ruleName', 'errorType', 'type', 'name', 'kind']) {
    const value = plainGet(item, key);
    if (typeof value === 'string' && value) return value;
  }
  return '(leaf without a name field)';
}

/**
 * Count a DRC answer's leaf items, grouped by the label each leaf carries.
 *
 * A count and not an interpretation: which field a leaf uses for its rule name
 * differs per group, so the walk looks for the spellings the type package and
 * the host use, and reports every node that has none of them under one honest
 * label instead of dropping it. `seen` guards against a host object that points
 * back at itself — the walk must never be the thing that hangs.
 */
function countDrcLeaves(
  node: unknown,
  byLabel: Record<string, number>,
  seen: Set<unknown>,
): number {
  if (Array.isArray(node)) {
    let total = 0;
    for (const child of node) total += countDrcLeaves(child, byLabel, seen);
    return total;
  }
  if (!node || typeof node !== 'object') return 0;
  if (seen.has(node)) return 0;
  seen.add(node);
  const children = drcChildArrays(node as Record<string, unknown>);
  if (children.length === 0) {
    const label = drcLeafLabel(node);
    byLabel[label] = (byLabel[label] ?? 0) + 1;
    return 1;
  }
  let total = 0;
  for (const child of children) total += countDrcLeaves(child, byLabel, seen);
  return total;
}

/**
 * Keep whole groups while the rendered text stays inside the budget.
 *
 * Whole groups rather than a byte cut: half a group's JSON is not a DRC finding,
 * and a caller that receives one cannot tell it from a finding about a truncated
 * object. The first group is always kept — if it alone exceeds the budget the
 * note says so, which is more useful than an empty tree.
 */
function budgetDrcGroups(
  groups: unknown[],
  maxChars: number,
): { kept: unknown[]; dropped: number; jsonChars: number; oversizedFirst: boolean } {
  const kept: unknown[] = [];
  let used = 2; // the brackets of the array
  let dropped = 0;
  let oversizedFirst = false;
  for (const group of groups) {
    const size = safeJson(group).text.length + 1;
    if (kept.length === 0) {
      oversizedFirst = size > maxChars;
      kept.push(group);
      used += size;
      continue;
    }
    if (used + size > maxChars) {
      dropped = groups.length - kept.length;
      break;
    }
    kept.push(group);
    used += size;
  }
  return { kept, dropped, jsonChars: used, oversizedFirst };
}

/**
 * `pcb.drc_check` — the PCB DRC result, per item, as the host structured it.
 *
 * This is the one DRC that does carry item-level detail (025 §0): the answer is
 * an array of groups, each with a sub-group level and leaves carrying
 * `ruleName` / `errorType` / `explanation` / `obj1` / `obj2` / `globalIndex` /
 * `parentId`. **Measured on the machine 2026-09-23** (see
 * `outputs/025_probe_p4_pcb_drc.txt`) the tree is `group.list[].list[]`, each
 * node states its own `count`, and a leaf is told from a container by which of
 * the keys the tree really uses (`list`/`children`/…) is an array — a leaf's own
 * `objs: ['err0']` is *not* a child list, and treating it as one is how a tally
 * ends up reporting 0 items beside a group whose `count` says 1.
 *
 * The groups therefore come back **verbatim** — a mapping layer can read the
 * shape the editor really produces instead of the one this file guessed — and
 * the counts beside them only describe what was returned.
 *
 * Two answers are kept distinguishable from "a clean board":
 *
 * - `undefined`: the declared answer for "the editor is not on a PCB". Measured
 *   2026-09-23, the host instead **throws** `指定的主题消息在对应的画布内没有相关订阅`
 *   (the check publishes to the PCB canvas topic and there is no subscriber on a
 *   schematic page), so the throw is caught and reported with the focused
 *   document named. Both shapes are handled because a declaration is not a
 *   behaviour.
 * - a tree with no leaves: the *empty test PCB* answered one group, "Netlist
 *   Error / Import Changes" — the schematic has parts and the PCB does not. So
 *   "0 items" here is a real verdict about a board, not an absence of checking.
 */
export const pcbDrcCheck: ActionHandler = async (params, eda) => {
  const PATH = 'pcb_Drc.check';
  const args = drcArgs(params);
  let maxChars = DRC_TREE_DEFAULT_MAX_CHARS;
  if (params?.maxChars !== undefined) {
    const wanted = Number(params.maxChars);
    if (!Number.isFinite(wanted) || wanted < 1_000 || wanted > DRC_TREE_MAX_MAX_CHARS) {
      throw new ActionError(
        'BAD_REQUEST',
        `pcb.drc_check params.maxChars must be a number between 1000 and `
          + `${DRC_TREE_MAX_MAX_CHARS} (got ${JSON.stringify(params.maxChars)})`,
      );
    }
    maxChars = Math.floor(wanted);
  }
  const problems: string[] = [];
  const page = await drcTarget(eda, problems);
  const call = requireFn(eda, PATH);

  const started = Date.now();
  let result: unknown;
  try {
    result = await raceHostCall(
      settle(call(args.strict, args.userInterface, args.includeVerboseError)),
      PATH,
      DOCUMENT_READ_TIMEOUT_MS,
      'the host drops an argument it dislikes rather than rejecting it',
    );
  } catch (error) {
    if (isActionError(error)) throw error;
    const host = hostErrorText(error);
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} threw ${host.text}. The declaration says the call reports `
        + `nothing at all when no PCB is focused; the focused document here is `
        + `${describeDocument(page)}`,
      {
        path: PATH,
        args,
        focused: page,
        thrown: true,
        errorName: host.name,
        errorMessage: host.message,
        elapsedMs: Date.now() - started,
      },
    );
  }
  const elapsedMs = Date.now() - started;
  const base = {
    source: PATH,
    elapsedMs,
    args,
    page,
    uiRequested: args.userInterface,
    ...(problems.length ? { notes: problems } : {}),
  };

  if (result === undefined || result === null) {
    return {
      ...base,
      checked: false,
      available: false,
      groups: null,
      counts: null,
      reason:
        `the host returned ${result === null ? 'null' : 'undefined'}, its declared answer for `
        + `"there is no PCB document to check" — the focused document here is `
        + `${describeDocument(page)}. No check ran: this is not a board with zero errors`,
    };
  }
  if (typeof result === 'boolean') {
    return {
      ...base,
      checked: true,
      available: true,
      mode: 'boolean',
      groups: null,
      counts: null,
      passed: result,
      note: 'the host answered a boolean even though includeVerboseError was true: this '
        + 'build does not hand back per-item errors, so "passed" is everything it said',
    };
  }
  if (!Array.isArray(result)) {
    const rendered = safeJson(result);
    return {
      ...base,
      checked: true,
      available: true,
      mode: 'unexpected',
      groups: null,
      counts: null,
      ...(rendered.error ? { unrenderable: rendered.error } : { raw: result }),
      note: 'the answer is not the declared group array; reported whole rather than reshaped',
    };
  }

  const byLabel: Record<string, number> = {};
  const items = countDrcLeaves(result, byLabel, new Set<unknown>());
  // The host states the number of errors under each group on the group itself,
  // which beats anything a walk can derive. Preferred when *every* top-level
  // group states one; otherwise the walked count is used and `errorsSource`
  // says so, because a total silently assembled from two sources is not a fact.
  let stated = 0;
  let fromHost = 0;
  for (const group of result) {
    const count = drcNodeCount(group);
    if (count !== null) {
      stated += 1;
      fromHost += count;
    }
  }
  const hostCountsAll = result.length > 0 && stated === result.length;
  const budget = budgetDrcGroups(result, maxChars);
  const notes: string[] = [...(problems.length ? problems : [])];
  if (budget.dropped) {
    notes.push(
      `${budget.dropped} group(s) were dropped to keep the answer inside maxChars `
        + `(${maxChars}); the counts describe the whole answer, the returned groups do not`,
    );
  }
  if (budget.oversizedFirst) {
    notes.push(
      'the first group alone exceeds maxChars, so it is returned whole and this answer is '
        + 'larger than the budget asks for',
    );
  }
  return {
    ...base,
    checked: true,
    available: true,
    mode: 'groups',
    groups: budget.kept,
    counts: {
      groups: result.length,
      returnedGroups: budget.kept.length,
      errors: hostCountsAll ? fromHost : items,
      errorsSource: hostCountsAll ? 'group-count' : 'walked-leaves',
      items,
      byLabel,
      jsonChars: budget.jsonChars,
    },
    truncated: budget.dropped > 0,
    ...(notes.length ? { notes } : {}),
  };
};

// --------------------------------------------------------------------------
// 111b: `sys.log_read` — the sys_Log panel, read as text
// --------------------------------------------------------------------------

/** `ESYS_LogType` as the type package declares it, verbatim. */
const SYS_LOG_TYPES = ['info', 'warn', 'error', 'fatalError', 'find', 'replace', 'openProject'] as const;

const SYS_LOG_DEFAULT_LIMIT = 200;
/** A ceiling, not a promise: past this the answer stops being a log read. */
const SYS_LOG_MAX_LIMIT = 5_000;
const SYS_LOG_DEFAULT_MAX_CHARS = 200_000;
const SYS_LOG_MAX_MAX_CHARS = 4_000_000;

/**
 * `sys.log_read` — the host's own log panel, as text.
 *
 * This action exists for one hole: **`sch.drc_check` returns counts, not
 * findings.** 025 §0 measured it — `sch_Drc.check(…, includeVerboseError: true)`
 * answers `[{type, count}]` and the per-item ERC text goes to the bottom panel,
 * which no `eda.*` member reads. 岳's panel showed 22 warn lines of full text on
 * 2026-10-04, and `SYS_Log` is the published surface for that panel
 * (`@jlceda/pro-api-types@0.4.25`, `SYS_Log.sort(types?): Promise<ISYS_LogLine[]>`).
 * So this was built as the **candidate** read path for the ERC text — and the
 * first live call answered it (111b, 2026-10-04, test/P1 with 22 warns): an
 * API-driven `sch.drc_check` writes NOTHING to sys_Log, under neither
 * `userInterface:false` nor `:true`. The panel's ERC text comes from a human
 * running DRC from the editor menu; a harness-run check's per-item wording is
 * still unreachable. What this action verifiably does is read the panel back —
 * extension diagnostics, `openProject` events, and menu-run ERC text when it is
 * there.
 *
 * Read-only, and narrow about it. `sort` only. **`export` is never called** — it
 * opens the editor's save dialog, which is a side effect on a machine nobody is
 * watching — and **`clear` is never called**, because it destroys the very
 * evidence this action is here to recover. `find` is not used either: `sort` plus
 * a case-insensitive substring filter on the client covers what `find` does,
 * and `find`'s `message` argument doubles as a UI-anchored object lookup
 * (`{text, attr: {id, path, sheet, pcbid}}`) whose failure mode we cannot predict
 * from here.
 *
 * `message` crosses the wire **verbatim** — never trimmed, re-cased, dedented or
 * re-wrapped. A log line is evidence, and the text an engineer sees on the panel
 * is the text that has to be quotable back at them.
 */
export const sysLogRead: ActionHandler = async (params, eda) => {
  const PATH = 'sys_Log.sort';
  const { types: wanted, asArray } = sysLogTypes(params?.types);
  const since = optionalNumber(params?.since, 'since');
  const pattern = optionalPattern(params?.pattern);
  const limit = optionalInt(params?.limit, 'limit', SYS_LOG_DEFAULT_LIMIT, SYS_LOG_MAX_LIMIT);
  const maxChars = optionalInt(
    params?.maxChars,
    'maxChars',
    SYS_LOG_DEFAULT_MAX_CHARS,
    SYS_LOG_MAX_MAX_CHARS,
  );

  const call = requireFn(eda, PATH);

  const started = Date.now();
  let result: unknown;
  try {
    result = await raceHostCall(
      settle(wanted.length === 0 ? call() : call(asArray ? wanted : wanted[0])),
      PATH,
      DOCUMENT_READ_TIMEOUT_MS,
      'sys_Log is absent on older editor builds, and the host drops an argument it '
        + 'dislikes rather than rejecting it',
    );
  } catch (error) {
    if (isActionError(error)) throw error;
    const host = hostErrorText(error);
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} threw ${host.text}. The log panel is the only published surface for `
        + "the ERC's per-item text, so a refusal here is a refusal of that text, not "
        + 'of the counts sch.drc_check still has',
      {
        path: PATH,
        types: wanted.length ? wanted : undefined,
        thrown: true,
        errorName: host.name,
        errorMessage: host.message,
        elapsedMs: Date.now() - started,
      },
    );
  }
  const elapsedMs = Date.now() - started;

  const raw = Array.isArray(result) ? result : [];
  if (!Array.isArray(result)) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      `${PATH} answered ${result === undefined ? 'undefined' : result === null ? 'null' : typeof result} `
        + 'instead of the declared array of log lines. Nothing is reported: an empty log '
        + 'and a log this build cannot read are different facts, and only the first is one',
      { path: PATH, kind: result === undefined ? 'undefined' : result === null ? 'null' : typeof result },
    );
  }

  // `total` is the count the host handed back, before our own filters — the
  // difference between total and count is what a caller needs to know it lost.
  const total = raw.length;
  // A line the host gave no usable `timestamp` for cannot be shown to satisfy
  // `since`, and saying so beats dropping it in silence: the caller asked a
  // question about *time* and a line that vanished would read as "nothing that
  // old is in the log".
  let unstamped = 0;
  const sinceCut = since === null
    ? raw
    : raw.filter((line) => {
      const stamp = logTimestamp(line);
      if (stamp === null) unstamped += 1;
      return stamp !== null && stamp >= since;
    });
  const afterTypes = wanted.length
    ? sinceCut.filter((line) => wanted.includes(String(plainGet(line, 'type')) as never))
    : sinceCut;
  // Case-insensitive, and deliberately a plain substring: the panel's own filter
  // is a text match, and a regex here would reject log lines as "no match" when
  // it is the pattern that is wrong.
  const afterPattern = pattern
    ? afterTypes.filter((line) => String(plainGet(line, 'message') ?? '').toLowerCase().includes(pattern))
    : afterTypes;

  const limited = afterPattern.slice(0, limit);
  const budget = sysLogBudget(limited, maxChars);
  const kept = budget.lines;
  const notes: string[] = [];
  if (unstamped > 0) {
    notes.push(
      `${unstamped} line(s) carry no numeric timestamp and were left out by since=${since}; `
        + 'the declaration promises one on every line, so this is the host departing from it',
    );
  }
  if (limited.length < afterPattern.length) {
    notes.push(
      `${afterPattern.length - limited.length} matching line(s) were left out by limit=${limit}; `
        + 'they are not errors, they are lines this answer does not carry',
    );
  }
  if (budget.dropped > 0) {
    notes.push(
      `${budget.dropped} line(s) were dropped to keep the answer inside maxChars=${maxChars}; `
        + 'a log line is never cut in half, so the dropped ones are absent whole',
    );
  }
  if (budget.oversizedFirst) {
    notes.push(
      'the first line alone exceeds maxChars, so it is returned whole and this answer is '
        + 'larger than the budget asks for',
    );
  }
  if (result.length === 0) {
    notes.push('the host returned no log lines at all — an empty log, reported as an empty log');
  }

  const byLimit = afterPattern.length - limited.length;
  const truncated = byLimit > 0 || budget.dropped > 0;
  return {
    source: PATH,
    lines: kept,
    count: kept.length,
    total,
    truncated,
    ...(wanted.length ? { types: wanted } : {}),
    ...(since === null ? {} : { since }),
    ...(pattern ? { pattern } : {}),
    elapsedMs,
    ...(notes.length ? { notes } : {}),
  };
};

/**
 * The `types` argument, validated against `ESYS_LogType`.
 *
 * Two facts about the caller's shape travel with the answer:
 *
 * - `undefined` means *all types*, and that is signalled by passing **no
 *   argument at all**: the declaration's default is "every type", and an
 *   explicit empty array is not a documented spelling of the same thing on
 *   every build. A typo is refused rather than forwarded, because the host
 *   drops an argument it dislikes rather than rejecting it — a silent
 *   all-types read would look like a filter that did nothing.
 * - A **string stays a string** and an **array stays an array**, even when the
 *   array holds one entry. Both are in the declaration, and quietly promoting
 *   `['error']` to `'error'` is a guess about the host's overload resolution
 *   that this action has no business making.
 */
function sysLogTypes(value: unknown): { types: string[]; asArray: boolean } {
  if (value === undefined || value === null) return { types: [], asArray: false };
  const asArray = Array.isArray(value);
  const list = asArray ? value : [value];
  if (list.length === 0) {
    throw new ActionError(
      'BAD_REQUEST',
      'sys.log_read params.types was an empty array; omit it to read every type',
    );
  }
  const types: string[] = [];
  for (const entry of list) {
    const label = String(entry);
    if (!(SYS_LOG_TYPES as readonly string[]).includes(label)) {
      throw new ActionError(
        'BAD_REQUEST',
        `sys.log_read params.types must be from ${SYS_LOG_TYPES.join(' | ')} `
          + `(got ${JSON.stringify(entry)})`,
      );
    }
    if (!types.includes(label)) types.push(label);
  }
  return { types, asArray };
}

/** A finite number, or `null` for "the caller did not ask". */
function optionalNumber(value: unknown, label: string): number | null {
  if (value === undefined || value === null) return null;
  const n = Number(value);
  if (!Number.isFinite(n)) {
    throw new ActionError('BAD_REQUEST', `sys.log_read params.${label} must be a finite number of ms since the epoch`);
  }
  return n;
}

/** The substring filter, lowercased once so the per-line work is a plain `includes`. */
function optionalPattern(value: unknown): string | null {
  if (value === undefined || value === null) return '';
  if (typeof value !== 'string') {
    throw new ActionError('BAD_REQUEST', 'sys.log_read params.pattern must be a string');
  }
  return value ? value.toLowerCase() : '';
}

/** A whole number inside `[1, max]`, defaulting when the caller was silent. */
function optionalInt(value: unknown, label: string, fallback: number, max: number): number {
  if (value === undefined || value === null) return fallback;
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1 || n > max) {
    throw new ActionError(
      'BAD_REQUEST',
      `sys.log_read params.${label} must be a whole number between 1 and ${max} `
        + `(got ${JSON.stringify(value)})`,
    );
  }
  return n;
}

/** A line's own millisecond timestamp, or `null` when it carries no usable one. */
function logTimestamp(line: unknown): number | null {
  const value = Number(plainGet(line, 'timestamp'));
  return Number.isFinite(value) ? value : null;
}

/**
 * Whole lines inside a character budget.
 *
 * The same rule `pcb.drc_check` uses for whole DRC groups: a line that does not
 * fit is **dropped**, never sliced, because a half-sentence in a log read is
 * indistinguishable from a different log line.
 */
function sysLogBudget(
  lines: unknown[],
  maxChars: number,
): { lines: unknown[]; dropped: number; jsonChars: number; oversizedFirst: boolean } {
  const kept: unknown[] = [];
  let chars = 0;
  let dropped = 0;
  let oversizedFirst = false;
  for (const line of lines) {
    const rendered = safeJson(line);
    const size = rendered.text.length;
    if (size > maxChars && kept.length === 0) {
      oversizedFirst = true;
      kept.push(line);
      chars += size;
      continue;
    }
    if (chars + size > maxChars) {
      dropped += 1;
      continue;
    }
    kept.push(line);
    chars += size;
  }
  return { lines: kept, dropped, jsonChars: chars, oversizedFirst };
}

// --------------------------------------------------------------------------
// 123: `pcb.drc_ruleset` — which DRC rule set this board is checked against
// --------------------------------------------------------------------------

/**
 * The read-side members of `pcb_Drc`, in the order the answer carries them.
 *
 * **Read-side means read-side**: every write in this namespace is off the list
 * on purpose — `saveRuleConfiguration`, `overwriteCurrentRuleConfiguration`,
 * `overwriteNetRules` / `overwriteNetByNetRules` / `overwriteRegionRules`,
 * `createRuleConfiguration`, `deleteRuleConfiguration`,
 * `renameRuleConfiguration`, `setAsDefault`, and the whole net-class /
 * pad-pair / equal-length / differential-pair family (`createNetClass`,
 * `addNetToNetClass`, `createPadPairGroup`, …) are all writes, and
 * `startRealTimeDrc` / `stopRealTimeDrc` change editor state rather than
 * describing it. A rule set is exactly the thing whose *content* decides whether
 * a DRC means anything, so this action is the one place that must not be able to
 * change it.
 *
 * `getAllRuleConfigurations` is read but kept out of the four this action calls
 * by default: it is the whole catalogue rather than the board's current set, and
 * a caller that wants it asks for it (`all: true`) — the default answer stays
 * about *this board*.
 */
const DRC_RULESET_READS = [
  { key: 'currentName', path: 'pcb_Drc.getCurrentRuleConfigurationName' },
  { key: 'current', path: 'pcb_Drc.getCurrentRuleConfiguration' },
  { key: 'defaultName', path: 'pcb_Drc.getDefaultRuleConfigurationName' },
  { key: 'realTimeDrcStatus', path: 'pcb_Drc.getRealTimeDrcStatus' },
] as const;

/** The fifth read, only when asked for. */
const DRC_RULESET_ALL_PATH = 'pcb_Drc.getAllRuleConfigurations';

/** Default and ceiling for the sanitised ruleset body — a rule set is a few dozen keys. */
const DRC_RULESET_DEFAULT_MAX_CHARS = 400_000;
const DRC_RULESET_MAX_MAX_CHARS = 4_000_000;

/** How deep the sanitiser walks before it stops and says so. */
const DRC_RULESET_MAX_DEPTH = 12;

/**
 * `pcb.drc_ruleset` — the DRC rule set in force on the focused board.
 *
 * A PCB DRC result is a statement about a rule set: "clearance 0.2 mm" and
 * "clearance 0.1 mm" produce the same number of findings on a different board, so
 * a review that reports leaves without the rules has reported half an answer.
 * 025 got the leaves (`pcb.drc_check`); this gets the other half — the rules
 * they were checked against — read from `pcb_Drc`'s read-side members.
 *
 * The reading is **verbatim, sanitised conservatively**: the values come back
 * as the host holds them, with only three things removed, each for a stated
 * reason — functions (the editor objects' methods carry the back-references that
 * make the graph cyclic, and no rule value is a function), `Date`s and other
 * `toJSON`-bearing objects (rendered through the host's own serialiser, so a
 * timestamp survives as the instant it is instead of as `{}`), and cycles (cut
 * with a `'(cycle)'` marker at the point the walk would re-enter). Depth and
 * breadth are bounded and every cut is counted in `sanitized`, so an answer that
 * was clipped says so rather than looking like a complete rule set.
 *
 * **Focus discipline, the same one `pcb.drc_check` uses**: this action does not
 * open a document. If the focused document is not a PCB the answer is refused
 * with `PAGE_MISMATCH` and the focused document named — because "there is no rule
 * set to report" and "there is a rule set but it belongs to another tab" are
 * different facts, and a caller that cannot tell them apart will read the second
 * as the first. Opening the board is the caller's business (`doc.open`), exactly
 * as 025's boundary recorded.
 *
 * A read that answered `undefined` is recorded as **`null`, with its key
 * present**. Measured live 2026-10-06 (test/PCB1, connector 0.4.29): the host
 * resolves `getDefaultRuleConfigurationName()` to nothing, so on a board whose
 * rule set is not the factory default there simply is no separate default name —
 * and dropping the key would have made that identical to "this editor build has
 * no such member". `reads[].read` is the flag that says whether a read was
 * attempted; the value being `null` says it answered nothing.
 *
 * Nothing here is compared against anything. A rule set read is a measurement;
 * whether it matches the process the board will be made in is a judgement, and it
 * belongs to the review layer, not to the read.
 */
export const pcbDrcRuleset: ActionHandler = async (params, eda) => {
  const problems: string[] = [];
  const page = await drcTarget(eda, problems);
  const focusedType = String(page.type ?? 'unknown');
  if (focusedType !== 'pcb') {
    throw new ActionError(
      'PAGE_MISMATCH',
      `the focused document is ${describeDocument(page)}, not a PCB — a rule set belongs to a `
        + 'board. Open it first (doc.open); this action does not move the editor on its own, '
        + 'because a rule set read from the wrong tab would look like the board has none',
      { focused: page, expected: 'pcb' },
    );
  }

  let maxChars = DRC_RULESET_DEFAULT_MAX_CHARS;
  if (params?.maxChars !== undefined) {
    const wanted = Number(params.maxChars);
    if (!Number.isFinite(wanted) || wanted < 1_000 || wanted > DRC_RULESET_MAX_MAX_CHARS) {
      throw new ActionError(
        'BAD_REQUEST',
        `pcb.drc_ruleset params.maxChars must be a number between 1000 and `
          + `${DRC_RULESET_MAX_MAX_CHARS} (got ${JSON.stringify(params.maxChars)})`,
      );
    }
    maxChars = Math.floor(wanted);
  }
  const wantAll = params?.all === true;

  const reads = [
    ...DRC_RULESET_READS.map((entry) => ({ ...entry, optional: false })),
    ...(wantAll ? [{ key: 'allConfigurations' as const, path: DRC_RULESET_ALL_PATH, optional: true }] : []),
  ];

  const started = Date.now();
  const ruleset: Record<string, unknown> = {};
  const unreadable: string[] = [];
  const missing: string[] = [];
  const failures: Record<string, { code?: string; message: string }> = {};

  for (const read of reads) {
    let call: (...args: any[]) => any;
    try {
      call = requireFn(eda, read.path);
    } catch (error) {
      // An absent member is not a broken action: it is this editor build having
      // one fewer reader. Recorded per member, never as a refusal of the whole
      // ruleset, and never as an empty value — an absent `current` must not
      // read as "the board has no rules".
      if (isActionError(error)) {
        missing.push(read.path);
        failures[read.key] = { code: error.code, message: error.message };
        continue;
      }
      throw error;
    }
    try {
      const value = await raceHostCall(
        settle(call()),
        read.path,
        DOCUMENT_READ_TIMEOUT_MS,
        'the host drops an argument it dislikes rather than rejecting it',
      );
      const cut = sanitiseHostValue(value);
      if (cut.error) {
        unreadable.push(`${read.key}: ${cut.error}`);
        failures[read.key] = { message: cut.error };
        continue;
      }
      // The key is written **even when the sanitised value is `undefined`**. It
      // is written even when the host itself answered `undefined`. Measured live
      // 2026-10-06 (test/PCB1, connector 0.4.29): `getDefaultRuleConfigurationName()`
      // resolves to nothing, so the host has no separate default on this board.
      // Omitting the key would make that reading indistinguishable from "this
      // build has no such member" — and those two need different decisions from
      // the caller. The `read` flag in `reads[]` is what separates a read that
      // answered nothing from a read that was never attempted.
      ruleset[read.key] = cut.value === undefined ? null : cut.value;
      if (cut.cut > 0) {
        unreadable.push(
          `${read.key}: ${cut.cut} value(s) were sanitised out (functions, or a cycle cut at depth `
            + `${DRC_RULESET_MAX_DEPTH})`,
        );
      }
    } catch (error) {
      if (isActionError(error)) throw error;
      const host = hostErrorText(error);
      unreadable.push(`${read.key}: ${host.text}`);
      failures[read.key] = { message: host.text };
    }
  }

  if (Object.keys(ruleset).length === 0) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'none of the four rule-set reads answered on a focused PCB — the focused document is '
        + `${describeDocument(page)}. Nothing is reported: a board whose rule set could not be read `
        + 'is not a board with no rules',
      { focused: page, attempts: failures },
    );
  }

  const notes: string[] = [...problems];
  if (missing.length) {
    notes.push(
      `this editor build has no ${missing.join(' / ')} — reported as absent members, not as values`,
    );
  }
  if (unreadable.length) {
    notes.push(...unreadable);
  }

  const budget = budgetDrcGroups([ruleset], maxChars);
  const truncated = budget.dropped > 0 || budget.jsonChars > maxChars;
  if (truncated) {
    notes.push(
      `the sanitised rule set does not fit maxChars=${maxChars}; this answer is the whole reading `
        + 'with functions and cycles removed, not a clipped one — raise maxChars to keep any doubt',
    );
  }

  return {
    source: 'pcb_Drc',
    page,
    ruleset: budget.kept[0] as Record<string, unknown>,
    reads: reads.map((read) => ({ key: read.key, path: read.path, read: read.key in ruleset })),
    missing,
    unreadable,
    jsonChars: budget.jsonChars,
    elapsedMs: Date.now() - started,
    readOnly: true,
    ...(notes.length ? { notes } : {}),
  };
};

// --------------------------------------------------------------------------
// 551: `pcb.net_class.list` — the persisted net classes and their net rules
// --------------------------------------------------------------------------

/**
 * The two read-side members this action calls, in the order the answer carries
 * them.
 *
 * **Why this is its own action rather than two more keys on `pcb.drc_ruleset`.**
 * That action is deliberately narrow — it answers 「which rule set is this board
 * checked against」 and its protocol entry lists the exact members it may call.
 * Net classes are a different question (「which nets are grouped, and what do
 * their rules say」), and upstream keeps the two apart for the same reason
 * (``pcb.drc.rules`` vs ``pcb.net_class.list``). Widening the narrow read would
 * cost the 123 boundary its meaning; a second read-only action costs one frame.
 *
 * **What is deliberately not here.** `getNetByNetRules`, `getRegionRules`, the
 * differential-pair and equal-length-group families and the layer table are all
 * readable and all out of this slice: each has its own shape, and folding them
 * in would make one answer that means four things. Every write in this
 * namespace — `createNetClass` / `deleteNetClass` / `modifyNetClassName` /
 * `addNetToNetClass` / `removeNetFromNetClass` and the whole
 * pad-pair/equal-length/differential-pair set — is off the list on purpose:
 * this action's job is to report the grouping the board already has.
 *
 * **And what it is not.** The width ladder a router guesses from net names
 * (「signal / power / high-current」) is *not* this data and must never be
 * labelled as it: `getAllNetClasses` returns the classes the editor persists,
 * with `{name, nets, color}` and — as measured — no widths at all. A caller
 * that wants a guessed width wants a different tool.
 */
const NET_CLASS_LIST_READS = [
  { key: 'classes', path: 'pcb_Drc.getAllNetClasses' },
  { key: 'netRules', path: 'pcb_Drc.getNetRules' },
] as const;

/**
 * `pcb.net_class.list` — the real EasyEDA PCB net classes plus the net rules.
 *
 * Same discipline as `pcb.drc_ruleset`, and for the same reason: a net class
 * read from the wrong tab would look like a board with no classes. A non-PCB
 * focus is refused with `PAGE_MISMATCH` and the focused document named; this
 * action never calls `doc.open`, and `active: null` is not evidence that a PCB
 * is in front.
 *
 * **「读不到」and 「没有」are two different answers**, and this action keeps them
 * apart at every step:
 *
 * - a member this editor build does not have is named in `missing[]` and its
 *   key is `null` — never `[]`, which would read as 「the board has no net
 *   classes」;
 * - a member that exists and throws, or whose value cannot be serialised, is
 *   named in `unreadable[]` and its key is `null`, for the same reason;
 * - `count` is the length of `classes` **only when `classes` was really read**,
 *   and `null` otherwise, so a caller cannot compute 「0 classes」 out of a
 *   failed read;
 * - `netRules` carries its own `null`/value fact: `classes: []` beside a
 *   non-empty `netRules` is a real state and both are reported as read.
 *
 * The values are **verbatim and sanitised conservatively** by the same
 * `sanitiseHostValue` the rule-set action uses (functions dropped, `Date`s
 * rendered through the host's own serialiser, cycles cut as `(cycle)`, depth
 * bounded) — this action does not invent a schema for fields the host has not
 * been measured to return, because a made-up key would read as a reading.
 *
 * Nothing is compared: whether these classes match the board's process is a
 * judgement for the review layer, not for the read.
 */
export const pcbNetClassList: ActionHandler = async (params, eda) => {
  const problems: string[] = [];
  const page = await drcTarget(eda, problems);
  const focusedType = String(page.type ?? 'unknown');
  if (focusedType !== 'pcb') {
    throw new ActionError(
      'PAGE_MISMATCH',
      `the focused document is ${describeDocument(page)}, not a PCB — net classes belong to a `
        + 'board. Open it first (doc.open); this action does not move the editor on its own, '
        + 'because net classes read from the wrong tab would look like a board with none',
      { focused: page, expected: 'pcb' },
    );
  }

  let maxChars = DRC_RULESET_DEFAULT_MAX_CHARS;
  if (params?.maxChars !== undefined) {
    const wanted = Number(params.maxChars);
    if (!Number.isFinite(wanted) || wanted < 1_000 || wanted > DRC_RULESET_MAX_MAX_CHARS) {
      throw new ActionError(
        'BAD_REQUEST',
        `pcb.net_class.list params.maxChars must be a number between 1000 and `
          + `${DRC_RULESET_MAX_MAX_CHARS} (got ${JSON.stringify(params.maxChars)})`,
      );
    }
    maxChars = Math.floor(wanted);
  }

  const started = Date.now();
  const reading: Record<string, unknown> = {};
  const missing: string[] = [];
  const unreadable: string[] = [];
  const failures: Record<string, { code?: string; message: string }> = {};
  const accepted = new Set<string>();
  let answered = 0;

  for (const read of NET_CLASS_LIST_READS) {
    let call: (...args: any[]) => any;
    try {
      call = requireFn(eda, read.path);
    } catch (error) {
      if (isActionError(error)) {
        missing.push(read.path);
        failures[read.key] = { code: error.code, message: error.message };
        // Explicit `null`, not an absent key: every consumer of `classes` must
        // see 「not read」 as a value it can branch on rather than as undefined.
        reading[read.key] = null;
        continue;
      }
      throw error;
    }
    try {
      const value = await raceHostCall(
        settle(call()),
        read.path,
        DOCUMENT_READ_TIMEOUT_MS,
        'the host drops an argument it dislikes rather than rejecting it',
      );
      const cut = sanitiseHostValue(value);
      if (cut.error) {
        unreadable.push(`${read.path}: ${cut.error}`);
        failures[read.key] = { message: cut.error };
        reading[read.key] = null;
        continue;
      }
      // A host that answers `undefined` answered nothing: `null`, with the key
      // present, and `reads[].read` still true — the same split 123 measured
      // for `getDefaultRuleConfigurationName()`.
      reading[read.key] = cut.value === undefined ? null : cut.value;
      answered += 1;
      accepted.add(read.key);
      if (cut.cut > 0) {
        unreadable.push(
          `${read.path}: ${cut.cut} value(s) were sanitised out (functions, or a cycle cut at depth `
            + `${DRC_RULESET_MAX_DEPTH})`,
        );
      }
    } catch (error) {
      if (isActionError(error)) throw error;
      const host = hostErrorText(error);
      unreadable.push(`${read.path}: ${host.text}`);
      failures[read.key] = { message: host.text };
      reading[read.key] = null;
    }
  }

  if (answered === 0) {
    throw new ActionError(
      'CONNECTOR_ERROR',
      'neither of the two net-class reads answered on a focused PCB — the focused document is '
        + `${describeDocument(page)}. Nothing is reported: a board whose net classes could not be `
        + 'read is not a board with no net classes',
      { focused: page, attempts: failures },
    );
  }

  const notes: string[] = [...problems];
  if (missing.length) {
    notes.push(
      `this editor build has no ${missing.join(' / ')} — reported as absent members, not as values`,
    );
  }
  if (unreadable.length) {
    notes.push(...unreadable);
  }

  // `count` follows `classes` and nothing else: an array that was really read,
  // empty or not, has a length; anything else has no count at all.
  const classesValue = reading.classes;
  const count = Array.isArray(classesValue) ? classesValue.length : null;

  const budget = budgetDrcGroups(
    [{ classes: classesValue ?? null, netRules: reading.netRules ?? null }],
    maxChars,
  );
  if (budget.dropped > 0 || budget.jsonChars > maxChars) {
    notes.push(
      `the sanitised net-class reading does not fit maxChars=${maxChars}; this answer is the whole `
        + 'reading with functions and cycles removed, not a clipped one — raise maxChars to keep '
        + 'any doubt',
    );
  }

  return {
    source: 'pcb_Drc',
    page,
    classes: classesValue ?? null,
    netRules: reading.netRules ?? null,
    count,
    reads: NET_CLASS_LIST_READS.map((read) => ({
      key: read.key,
      path: read.path,
      // 「accepted」, not 「key present」: every key is written (as `null` when it
      // failed), so presence is not evidence — this flag is the one place that
      // separates 「read and answered nothing」 from 「never read」.
      read: accepted.has(read.key),
    })),
    missing,
    unreadable,
    jsonChars: budget.jsonChars,
    elapsedMs: Date.now() - started,
    readOnly: true,
    ...(notes.length ? { notes } : {}),
  };
};

/**
 * A host value with functions, cycles and unserialisable objects removed.
 *
 * The three cuts are the three ways an editor object graph breaks a JSON
 * transfer, and each one is a cut rather than a fix because a fixed value would
 * be a value we made up:
 *
 * - a **function** is dropped — the rule values are data, and a method hanging
 *   off them is a back-reference that would otherwise pull the whole editor
 *   object graph in;
 * - an object with a `toJSON` (a `Date` above all) is rendered **through it**,
 *   so a timestamp stays the instant the host holds rather than becoming `{}`;
 * - a **cycle** is cut at the point the walk would re-enter, as the string
 *   `'(cycle)'` — the alternative (dropping the key) would make the reader
 *   guess whether the host had said nothing or said something unrenderable.
 *
 * `cut` counts what was removed so the answer can admit it. A getter that throws
 * is counted too: the host refusing to hand back one of its own fields is a fact
 * about the reading, not a reason to fail the whole read.
 */
function sanitiseHostValue(value: unknown, depth = 0, seen: Set<unknown> = new Set()): {
  value: unknown;
  cut: number;
  error?: string;
} {
  let cut = 0;
  // Deliberately **not** `safeJson(value)` as a gate: the whole point of this
  // walk is to *repair* what JSON cannot carry, and a cycle is the case that
  // fails first. Testing the input for renderability would reject exactly the
  // value this function exists to read. Only the walk's own output is checked.
  const walk = (input: unknown, level: number): unknown => {
    if (input === null) return null;
    const kind = typeof input;
    if (kind === 'function') {
      cut += 1;
      return undefined;
    }
    if (kind !== 'object') return input;
    if (input instanceof Date) return input.toJSON();
    if (seen.has(input)) {
      cut += 1;
      return '(cycle)';
    }
    if (level > DRC_RULESET_MAX_DEPTH) {
      cut += 1;
      return '(depth limit)';
    }
    seen.add(input);
    try {
      if (Array.isArray(input)) {
        return input.map((item) => {
          const mapped = walk(item, level + 1);
          return mapped === undefined ? null : mapped;
        });
      }
      const out: Record<string, unknown> = {};
      for (const name of Object.keys(input as Record<string, unknown>)) {
        let held: unknown;
        try {
          held = (input as Record<string, unknown>)[name];
        } catch (error) {
          cut += 1;
          out[name] = `(getter threw: ${String((error as Error)?.message ?? error)})`;
          continue;
        }
        const mapped = walk(held, level + 1);
        if (mapped === undefined) {
          cut += 1;
          continue;
        }
        out[name] = mapped;
      }
      return out;
    } finally {
      seen.delete(input);
    }
  };
  const value_out = walk(value, depth);
  const error = safeJson(value_out).error;
  if (error) return { value: undefined, cut, error };
  return { value: value_out, cut };
}

// --------------------------------------------------------------------------
// 026b: `sys.connector_status` — the promoted diagnostics action
// --------------------------------------------------------------------------

/**
 * The lifecycle counters `About…` shows, for a caller outside the editor.
 *
 * This is the `status` mode of the retired `sys.worker_probe`, promoted to a
 * real read-only action (026b §2.4) because it answers the one question no
 * other surface can: **is the extension inert?** On 立创 EDA 3.2.149 the host
 * may evaluate the bundle and never dispatch `activate()` (upstream
 * #219/#221), and the failure looks from outside exactly like a connector that
 * is not running at all — no socket, no log, nothing. `moduleBootstrapObserved`
 * / `activateObserved` / `evaluations` are the three readings that separate
 * "the host never evaluated our bundle" from "the host evaluated it and never
 * called us"; `doctor` cannot tell them apart from the daemon side.
 *
 * `getStatus()` on the published record is read, rather than a new channel
 * opened: it is the same `ConnectorStatus` the About box renders, so a
 * diagnostic call and the box cannot disagree — the rule that kept biting when
 * two readers of one fact were allowed to exist (024 §About).
 *
 * The record lives on the editor object under `__boardwiseTransportRuntime`
 * (`index.ts`, `sharedRuntimeHost`), and every member read is guarded: on this
 * host a member read is a trap invocation that can throw, and a diagnostic
 * action that dies on its own subject is worse than useless.
 *
 * `capabilities` (087F2) is a fact about **this bundle**, not about the editor
 * session, so it is answered by every branch, including the ones where no
 * runtime record was published. It exists so a caller outside the editor can
 * decide *before calling* whether a PCB viewport render is available at all
 * (#87②/#87F1): an old connector omits the key, and a live collector that reads
 * a missing key must not spend a render timeout discovering the same thing.
 * Add a flag here only when the action it announces is really implemented —
 * a capability bit is a promise, and a caller cannot tell a lie from a slow host.
 *
 * Read-only. It never starts, stops or reconnects anything.
 */
export const sysConnectorStatus: ActionHandler = async (_params, eda) => connectorStatusReport(eda);

/**
 * The capabilities this connector build really has, keyed by action family.
 *
 * `pcbRenderViewport`: `export.render` accepts a **PCB** target and answers
 * `channel: 'viewport'` + `evidenceGrade: 'viewport'` (#87②, 087F1). Absent on
 * every connector built before that branch existed.
 */
const CONNECTOR_CAPABILITIES = Object.freeze({
  pcbRenderViewport: true,
  // 551: `pcb.net_class.list` exists in this build. A caller that sees no
  // `pcbNetClassList` key is talking to an older connector and must not treat
  // the action as available — the capability is a promise about this bundle,
  // and it is declared here rather than inferred from a daemon catalogue that
  // may predate the action (the catalogue is a load-time constant).
  pcbNetClassList: true,
});

function connectorStatusReport(eda: Eda): Record<string, unknown> {
  const member = readMember(eda, '__boardwiseTransportRuntime');
  if (member.error !== undefined) {
    return {
      present: false,
      capabilities: { ...CONNECTOR_CAPABILITIES },
      error: `read __boardwiseTransportRuntime: ${member.error}`,
    };
  }
  const box = member.value;
  if (!box || typeof box !== 'object') {
    return {
      present: false,
      capabilities: { ...CONNECTOR_CAPABILITIES },
      observed: typeof box,
      note: 'the shared runtime record is not on the editor object — no evaluation published one',
    };
  }
  const getStatus = readMember(box, 'getStatus');
  if (typeof getStatus.value !== 'function') {
    return {
      present: true,
      readStatus: false,
      capabilities: { ...CONNECTOR_CAPABILITIES },
      error: `getStatus is ${typeof getStatus.value}`,
    };
  }
  try {
    const status = getStatus.value.call(box);
    return {
      present: true,
      readStatus: true,
      capabilities: { ...CONNECTOR_CAPABILITIES },
      status,
      // Spelled out, because these three are the whole question of issue #4: the
      // module was evaluated at all, `activate()` was dispatched, and how many
      // evaluations of the bundle this runtime has seen.
      moduleBootstrapObserved: status?.moduleBootstrapObserved ?? null,
      activateObserved: status?.activateObserved ?? null,
      evaluations: status?.evaluations ?? null,
    };
  } catch (error) {
    return {
      present: true,
      readStatus: false,
      capabilities: { ...CONNECTOR_CAPABILITIES },
      error: String((error as Error)?.message ?? error),
    };
  }
}

/**
 * The actions `sys.probe`'s `call` mode may dispatch to, and why the list is short.
 *
 * The daemon's action catalogue is a **load-time constant**: an action registered
 * here *after* the daemon started is unreachable through `bridge call --action
 * <name>` — the daemon answers `UNKNOWN_ACTION` before the frame is forwarded
 * (SKILL.md §6 pitfall 8, third recurrence). Restarting the daemon is the normal
 * fix, and it is the operator's call to make. This channel exists so a read-only
 * probe can still measure a freshly registered action against a daemon that has
 * not been restarted yet, which is what 025 batch 1 needed.
 *
 * It is a closed list of **read-only** actions on purpose. The `create` gate
 * (`CONFIRMATION_REQUIRED`) lives in the daemon, so anything routed through here
 * would bypass it — and a bypass that can bring a document into existence is
 * exactly the hole the gate was built to close. Reads have no gate to bypass.
 *
 * The 026-era instrumentation is gone and `sys.connector_status` is a real
 * catalogue entry of its own (026b §2.4), reached the documented way — nothing
 * registered in the last two batches rides on this bypass, because a probe that
 * needed one would be measuring a path nobody will keep.
 */
const PROBE_CALL_ACTIONS: Record<string, ActionHandler> = {
  'sys.get_document_file': sysGetDocumentFile,
  'sys.get_project_file': sysGetProjectFile,
  'sys.get_document_source': sysGetDocumentSource,
  'sch.drc_check': schDrcCheck,
  'pcb.drc_check': pcbDrcCheck,
  'pcb.drc_ruleset': pcbDrcRuleset,
  'sys.log_read': sysLogRead,
};

export function buildHandlers(eda: Eda): Record<string, BoundHandler> {
  const bind =
    (handler: ActionHandler): BoundHandler =>
    (params) =>
      handler(params, eda);

  return {
    'document.current': bind(documentCurrent),
    'sys.probe': bind(sysProbe),
    'sys.self_update': bind(sysSelfUpdate),
    'sys.identity': bind(sysIdentity),
    // 025: the online half of the review pipeline — a whole document as an
    // archive the offline parsers already read, the document's own source text,
    // and the two DRC checks. All four are reads.
    'sys.get_document_file': bind(sysGetDocumentFile),
    'sys.get_document_source': bind(sysGetDocumentSource),
    // R1-3: the write half of the document-source channel — the recon
    // instrument that measures whether `doc.rename`'s NOT_SUPPORTED is
    // repairable. Dangerous tier: the daemon refuses it without `confirm: true`
    // (it is deliberately NOT in PROBE_CALL_ACTIONS above, whose allowlist is
    // read-only precisely so no write can be routed around that gate).
    'sys.set_document_source': bind(sysSetDocumentSource),
    // 025 batch 2: the whole-project archive. Same gate family as the document
    // read, but a *different* gate (工程管理 > 下载工程) and a different scope —
    // this is the tier-A1 payload checkup tries first.
    'sys.get_project_file': bind(sysGetProjectFile),
    'sch.drc_check': bind(schDrcCheck),
    'pcb.drc_check': bind(pcbDrcCheck),
    // 123: the rule set the DRC was measured against. Read-only to the core —
    // every write in `pcb_Drc` (save/overwrite/create/delete/rename rules,
    // setAsDefault, start/stopRealTimeDrc, the net-class family) is off the
    // list — and it refuses a non-PCB focus instead of opening the board, the
    // boundary `pcb.drc_check` keeps.
    'pcb.drc_ruleset': bind(pcbDrcRuleset),
    // 551: the persisted net classes and their net rules — a second *read-only*
    // seam beside the rule set, not extra keys on it (the rule-set read is
    // deliberately narrow). Every write in the namespace (create/delete/modify,
    // add/remove membership, save/overwrite rules, start/stopRealTimeDrc) is off
    // the list, and the page guard is `pcb.drc_ruleset`'s.
    'pcb.net_class.list': bind(pcbNetClassList),
    'sch.readback': bind(schReadback),
    'lib.symbol.get': bind(libSymbolGet),
    // 038Q3: the symbol's own *file*, by explicit uuid — the read that can
    // answer "does the library path expose pin geometry?" now that the
    // metadata action is measured to carry none. Read-only; the bytes are
    // handed back base64 and nothing here opens or unpacks them.
    'lib.symbol_file.get': bind(libSymbolFileGet),
    // 038Q6: the footprint's own *file*, by explicit uuid — the read that can
    // answer "what does this package's PAD record actually hold?" now that
    // `lib.footprint.get` is measured to stop at the name. Same shared reader as
    // the symbol file above; nothing opens, unpacks or places anything.
    'lib.footprint_file.get': bind(libFootprintFileGet),
    'lib.device.get': bind(libDeviceGet),
    'sch.component_pins': bind(schComponentPins),
    // 044: write ONE placed pin's native NoConnected cross. A design write with
    // a closed request: the parent must list the pin, its PinNumber and (when
    // given) its current NoConnected must match, and the answer is decided by a
    // fresh read — never by `modify`'s return value. Coordinates are not caller
    // parameters: the pin's current x/y are re-sent internally so the host does
    // not re-derive its position (V4.1.100); net and other properties are not
    // forwarded.
    'sch.set_pin_no_connected': bind(schSetPinNoConnected),
    'lib.footprint.get': bind(libFootprintGet),
    'lib.device.search': bind(libDeviceSearch),
    // 038Q1: the host's own reuse modules — one keyword page and one module's
    // identity. Both are reads; `search` re-reads every hit through
    // `lib_Cbb.get` before reporting it, and neither is on the probe's call
    // allowlist above (that list is for actions a not-yet-restarted daemon
    // cannot reach, and these two ride the catalogue like every other action).
    'lib.cbb.search': bind(libCbbSearch),
    'lib.cbb.get': bind(libCbbGet),
    // 038Q14: which library is this workspace's personal one, and one module's
    // own `.epro2` container. Both reads; the export re-reads the module through
    // `lib.cbb.get` before it fetches a byte and hands the container back opaque
    // (base64, no unpacking), so this batch cannot become a library write.
    'lib.cbb.personal': bind(libCbbPersonal),
    'lib.cbb.export': bind(libCbbExport),
    // 038Q14 follow-up: the workspace's *other* libraries as a list, so a real
    // CBB sample can be found without guessing a uuid. Read-only; the
    // declaration excludes system/personal/project/favourite from this list, so
    // it is not a substitute for `lib.cbb.personal` and registers nothing.
    'lib.cbb.libraries': bind(libCbbLibraries),
    'sch.set_component_attribute': bind(schSetComponentAttribute),
    'pcb.readback': bind(pcbReadback),
    // 559: host evidence for one pad-to-pad connection — two `REF.PAD` ends
    // resolved by one bounded component scan, then `getConnectedPrimitives(false)`
    // on each resolved ComponentPad and nothing else (559B removed the
    // `getEntireTrack` call: its id set was measured to span other, disconnected
    // copper components). Read-only, no verdict: the intersection rule lives
    // offline. The catalogue entry
    // (`protocol.py` ACTIONS) is the follow-up batch, which is why this handler
    // is not on `PROBE_CALL_ACTIONS` — that list exists to reach a read through
    // a daemon that has not been restarted, and this action is not one yet.
    'pcb.connection_probe': bind(pcbConnectionProbe),
    // 562A: the multi-hop sibling of the line above. Same closed request, same
    // page guard, same single component scan, and the same refusal to answer
    // with a verdict — it collects typed vertices and per-call adjacency edges
    // (`nodes` / `edges` / `seeds` / `frontier` / `coverage`) so the Python side
    // can run BFS and apply 562 §5.2's reciprocity rule. `getEntireTrack` is not
    // called at all (559B), no design is written, and a cap or a read failure is
    // disclosed as `unknown`/`frontier` instead of a silently partial graph.
    'pcb.path_probe': bind(pcbPathProbe),
    'export.screenshot': bind(exportScreenshot),
    'export.render': bind(exportRender),
    'canvas.highlight': bind(canvasHighlight),
    'sch.netlist': bind(schNetlist),
    'sch.geometry': bind(schGeometry),
    // 053P: the attribute namespace read as data — every ISCH_PrimitiveAttribute
    // of a page (or of one owner), field by field. Read-only, `pageUuid`
    // required; the namespace's createNetLabel/modify/delete are never reached.
    'sch.list_attributes': bind(schListAttributes),
    // 053Q: move ONE attribute's text position, after re-reading the page and
    // proving id + parent + current key/value. Write; `pageUuid` is required and
    // the only writable properties are x / y / rotation / alignMode.
    'sch.move_attribute': bind(schMoveAttribute),
    // 174: the PCB twin of `sch.geometry`'s measured half — the rendered box of
    // a PCB primitive, which is what 172's silk width reads instead of guessing
    // it from the font size. Read-only: `getPrimitivesBBox` measures, it does
    // not draw.
    'pcb.geometry': bind(pcbGeometry),
    'doc.list': bind(docList),
    'doc.open': bind(docOpen),
    'board.doc.new': bind(boardDocNew),
    'pcb.doc.new': bind(pcbDocNew),
    'doc.rename': bind(docRename),
    'sch.doc.new': bind(schDocNew),
    'sch.doc.save': bind(schDocSave),
    'sch.place_component': bind(schPlaceComponent),
    // 038Q15: a native reuse module (CBB) as a block instance, with the module,
    // project, page and source-symbol identities verified before the write and
    // the whole result read back after it.
    'sch.place_cbb': bind(schPlaceCbb),
    // 038Q16B: a project-*local* CBB block (imported into this project), placed
    // with the ordinary project-symbol call. `lib_Symbol.get(project)` is its
    // reader; `lib_Cbb.get(project)` is never reached.
    'sch.place_project_cbb': bind(schPlaceProjectCbb),
    // R1-1: the PCB twin — a footprint onto the focused board, guarded and
    // diff-read-back on a miss. Write; `pageUuid` is required.
    'pcb.place_component': bind(pcbPlaceComponent),
    'sch.place_wire': bind(schPlaceWire),
    'sch.place_netlabel': bind(schPlaceNetlabel),
    'sch.place_text': bind(schPlaceText),
    'sch.place_power': bind(schPlacePower),
    'sch.place_netport': bind(schPlaceNetport),
    'sch.delete_primitives': bind(schDeletePrimitives),
    'pcb.delete_primitives': bind(pcbDeletePrimitives),
    'sch.modify_primitive': bind(schModifyPrimitive),
    'pcb.modify_primitive': bind(pcbModifyPrimitive),
    'doc.focus': bind(docFocus),
    'doc.delete_page': bind(docDeletePage),
    'export.fab': bind(exportFab),
    'lib.recommend': bind(libRecommend),
    'review.mark': bind(reviewMark),
    // 026b §2.4: the About box's own counters, promoted from the probe where
    // they answered issue #4 (an extension the host never activated looks
    // identical from outside to one that never loaded). The probe it came from
    // is gone as of 0.4.18 (026c): its one remaining question — can a native
    // WebSocket reach the daemon from the page and from a Worker? — was
    // measured on the machine, and the answer lives in `outputs/026_probe.md`
    // and `outputs/026b_2b_p6_nativews.txt`.
    'sys.connector_status': bind(sysConnectorStatus),
    // 111b: the log panel read as text, so the ERC's per-item wording can be
    // recovered from somewhere other than the counts `sch.drc_check` hands
    // back (025 §0 measured the counts; the text was the hole). Read-only, and
    // it never calls `export` (save dialog) or `clear` (destroys the evidence).
    'sys.log_read': bind(sysLogRead),
  };
}
