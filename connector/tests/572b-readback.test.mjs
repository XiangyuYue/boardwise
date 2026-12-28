/**
 * 572B contract tests: five write actions whose "success" was the host's word.
 *
 * Batch 572 read the connector as a black box and found one family of the same
 * mistake in five shapes (see `outputs/hole572/TRIAGE.md` §1/§3 and
 * `outputs/hole572/b/REPRO.md`):
 *
 * - **572B-1** `sch.place_text` / `sch.place_wire` never read the primitive back,
 *   so success was only "the host returned an object".
 * - **572B-2** `sch.place_power` answered `{uuid: null}` as a success with no
 *   net/coordinate readback — a flag nobody had verified.
 * - **572B-3** `sch.doc.save` was the only bare boolean: any truthy answer
 *   counted as saved, and the project state was never read.
 * - **572B-4** `sch.place_netlabel` wrote "nothing appeared" — a *definite
 *   negative* — when the attribute API could not be read at all. That is the
 *   dangerous direction, because a netlabel retry stacks a second label on one
 *   that may well have landed (the action's own comment says so).
 * - **572B-5** a synchronous throw from `createNetLabel` was reported as
 *   `TIMEOUT`, a code `docs/bridge.md:934` reserves for "did not answer in
 *   time" — i.e. the retryable bucket. A permission refusal is not retryable.
 *
 * The through-line is the repo's own rule (`docs/bridge.md`, `pcb.net_class.list`):
 * **"could not read" is never "there are none"**. So every readback here is
 * three-valued — `true` / `false` / `null` — and the tests pin all three, because
 * the whole bug is that two of them used to be the same value.
 *
 * Mutation check that must fail (the point of the whole file, recorded for the
 * main agent): make `netAttributeLanded` return `landed: false` on a missing
 * `getAll` again, or drop `landed: null` from `schPlacePower`'s no-PrimitiveId
 * branch — the corresponding test must go red, not stay green.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { createFacade } from '../dist/esm/facade.mjs';
import * as connector from '../dist/esm/index.mjs';

/**
 * Editor primitives expose `getState_*` on their **prototype** (that is how
 * `deepDump` finds them), so the fakes are class instances, not object literals.
 */
class FakePrimitive {
  constructor(fields) {
    this.fields = fields;
  }
}
for (const name of [
  'PrimitiveId', 'ComponentType', 'X', 'Y', 'Net', 'Line', 'PointArr', 'Key', 'Value',
  // 696B3: whether a `Key=='Name'` attribute is a net label is decided by its
  // parent wire, so the fake has to carry that field like the real host does.
  'ParentPrimitiveId',
]) {
  Object.defineProperty(FakePrimitive.prototype, `getState_${name}`, {
    value: function () {
      return this.fields[name];
    },
  });
}

function primitive(idOrFields, extra = {}) {
  const fields = typeof idOrFields === 'string' ? { PrimitiveId: idOrFields } : idOrFields;
  return new FakePrimitive({ ...fields, ...extra });
}

/** Minimal host: only the namespaces these five actions touch. */
function host(overrides = {}) {
  const state = {};
  const hostObject = {
    sys_WebSocket: {
      register(_id, _uri, onMessage) {
        hostObject.__onMessage = onMessage;
      },
      send(_id, data) {
        hostObject.__sent = hostObject.__sent ?? [];
        hostObject.__sent.push(JSON.parse(data));
      },
      close() {},
    },
    sys_Log: { add() {} },
    sys_Message: { showToastMessage() {} },
    sys_Environment: { getEditorCurrentVersion: () => '3.2.186' },
    sys_Storage: {
      getExtensionUserConfig: () => undefined,
      setExtensionUserConfig: async () => true,
    },
    sys_Dialog: { showInformationMessage() {} },

    dmt_Schematic: {
      async getCurrentSchematicPageInfo() {
        return { uuid: 'page-1' };
      },
    },

    sch_Document: {
      async save() {
        return true;
      },
    },

    __state: state,
  };
  for (const [key, value] of Object.entries(overrides)) {
    if (value === null) delete hostObject[key];
    else hostObject[key] = typeof value === 'function' ? value(hostObject) : value;
  }
  return hostObject;
}

function withEda(t, hostObject) {
  connector.__setFacadeForTests(createFacade(hostObject));
  t.after(() => {
    connector.deactivate();
    connector.__setFacadeForTests(undefined);
  });
}

async function waitFor(predicate, timeoutMs = 2000) {
  const deadline = Date.now() + timeoutMs;
  while (!predicate()) {
    if (Date.now() > deadline) return false;
    await new Promise((resolve) => setTimeout(resolve, 2));
  }
  return true;
}

async function call(hostObject, action, params = {}) {
  const id = `req-${Math.random().toString(36).slice(2, 8)}`;
  void hostObject.__onMessage({ data: JSON.stringify({ id, action, params }) });
  assert.ok(
    await waitFor(() => (hostObject.__sent ?? []).some((f) => f.id === id)),
    `no response frame for ${action}`,
  );
  return (hostObject.__sent ?? []).find((f) => f.id === id);
}

// --------------------------------------------------------------------------
// 572B-4: sch.place_netlabel — a read that did not happen is not a negative
// --------------------------------------------------------------------------

test('572B-4: a missing attribute API makes landedAnyway null, not false', async (t) => {
  // The host has no `getAll`. Old behaviour: `landedAnyway: false` plus
  // "nothing appeared" — a confident negative built out of a missing capability,
  // which invites a retry that stacks a duplicate label.
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel: () => new Promise(() => {}), // hangs, like #191
      // getAll deliberately absent
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'TIMEOUT', 'the call really did not settle');
  assert.equal(
    frame.error.detail.landedAnyway,
    null,
    'an unreadable readback is UNKNOWN — never the definite `false`',
  );
  assert.equal(frame.error.detail.matches, 0);
  assert.match(frame.error.detail.readbackBasis, /UNKNOWN/);
  assert.ok(frame.error.detail.readError, 'the reason the read could not be taken is kept');
  assert.match(frame.error.message, /readback unavailable/);
  assert.match(frame.error.message, /UNKNOWN/);
  assert.doesNotMatch(
    frame.error.message,
    /nothing for TX appeared/,
    'the old lie: "nothing appeared" when nothing was read',
  );
});

test('572B-4: a throwing getAll is also unknown, not "nothing appeared"', async (t) => {
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel: () => new Promise(() => {}),
      getAll() {
        throw new Error('permission denied reading attributes');
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.detail.landedAnyway, null);
  assert.match(frame.error.detail.readError, /permission denied/);
  assert.doesNotMatch(frame.error.message, /nothing for TX appeared/);
});

test('572B-4: a read that really found nothing is still a hard false', async (t) => {
  // The other direction matters just as much: the fix must not turn every
  // readback into `null`, or "it did not land" becomes unstateable.
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel: () => new Promise(() => {}),
      async getAll() {
        return [];
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.error.code, 'TIMEOUT');
  assert.equal(frame.error.detail.landedAnyway, false);
  assert.match(frame.error.message, /the call is unusable/);
});

test('572B-4: a label found by readback is true and says do NOT retry', async (t) => {
  // 696B3: a readback may only count an attribute that was **not** in the table
  // before the write, so this fake's `createNetLabel` really adds the row. It
  // still never settles (#191), so the timeout path stays the one under test.
  const rows = [];
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel() {
        rows.push(primitive({ PrimitiveId: 'attr-1', Key: 'NET', Value: 'TX', X: 10, Y: 20 }));
        return new Promise(() => {});
      },
      async getAll() {
        return [...rows];
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.error.detail.landedAnyway, true);
  assert.equal(frame.error.detail.matches, 1);
  assert.match(frame.error.message, /do NOT retry/);
});

// --------------------------------------------------------------------------
// 696B3: the V4 host records a net label as `Key=='Name'` under the wire
// --------------------------------------------------------------------------

/**
 * A V4-style net-label host: `createNetLabel` answers nothing (measured 696B2)
 * and — when `onCreate` says so — really appends `Key=='Name'` attributes under
 * a wire. The attribute table is a live array, because "did *this* call land"
 * can only be answered against the table that existed before the write.
 */
function v4AttributeHost({ wires = [], rows = [], onCreate } = {}) {
  const table = [...rows];
  return host({
    sch_PrimitiveWire: {
      async getAll() {
        return wires;
      },
    },
    sch_PrimitiveAttribute: {
      async createNetLabel(x, y, net) {
        if (onCreate) table.push(...onCreate(x, y, net));
        return undefined;
      },
      async getAll() {
        return [...table];
      },
    },
  });
}

function nameAttribute(id, { parent, value, x, y }) {
  return primitive({
    PrimitiveId: id,
    ParentPrimitiveId: parent,
    Key: 'Name',
    Value: value,
    X: x,
    Y: y,
  });
}

function wirePrimitive(id, net) {
  return primitive({ PrimitiveId: id, Net: net });
}

test('696B3: a Name attribute newly added under the wire proves the label landed', async (t) => {
  // Measured on 696B2 (P7, `createNetLabel(200,100,'U14B2_NET')`): the call
  // answers nothing, no `Key=='NET'` appears, and a `Name=U14B2_NET` attribute
  // is added under the parent wire. A NET-only readback called that a miss — a
  // false negative that invites the duplicate retry this action exists to avoid.
  const h = v4AttributeHost({
    wires: [wirePrimitive('wire-1', 'U14B2_NET')],
    onCreate: (x, y, net) => [
      nameAttribute('attr-new', { parent: 'wire-1', value: net, x, y }),
    ],
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 200, y: 100, net: 'U14B2_NET', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(
    frame.error.detail.landedAnyway,
    true,
    `a Name attribute on its own wire IS the label: ${frame.error.detail.readbackBasis}`,
  );
  assert.equal(frame.error.detail.matches, 1);
  assert.match(frame.error.detail.readbackBasis, /NEW net-label/);
  assert.match(frame.error.message, /do NOT retry/);
});

test('696B3: an identical Name that was already there is NOT this call landing', async (t) => {
  // The 696B2 trap: the wire already carried `Name=U14B2_NET` (the automatic
  // name, at a different coordinate). A readback that only asks "is there a
  // Name with this value" answers yes for a call that did nothing.
  const h = v4AttributeHost({
    wires: [wirePrimitive('wire-1', 'TX')],
    rows: [nameAttribute('attr-old', { parent: 'wire-1', value: 'TX', x: 200, y: 100 })],
    // the call writes nothing at all
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 200, y: 100, net: 'TX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(
    frame.error.detail.landedAnyway,
    false,
    'an attribute that predates the write must never be reported as this landing',
  );
  assert.equal(frame.error.detail.matches, 0);
  assert.match(frame.error.detail.readbackBasis, /no NEW net-label/);
  assert.match(frame.error.detail.readbackBasis, /before the call/);
  assert.doesNotMatch(frame.error.message, /do NOT retry/);
});

test('696B3: a failed pre-write read leaves the candidate unknown, not landed', async (t) => {
  // New *or* old cannot be told apart without the baseline, so the only honest
  // answer is `null`. Answering `true` here is the false positive this batch
  // removes; answering `false` is the 572B-4 false negative.
  let reads = 0;
  const h = host({
    sch_PrimitiveWire: {
      async getAll() {
        return [wirePrimitive('wire-1', 'TX')];
      },
    },
    sch_PrimitiveAttribute: {
      async createNetLabel() {
        return undefined;
      },
      async getAll() {
        reads += 1;
        if (reads === 1) throw new Error('baseline read broke');
        return [nameAttribute('attr-x', { parent: 'wire-1', value: 'TX', x: 10, y: 20 })];
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(
    frame.error.detail.landedAnyway,
    null,
    'without the pre-write table, "new" cannot be claimed — and "not new" cannot either',
  );
  assert.equal(frame.error.detail.matches, 0);
  assert.match(frame.error.detail.readbackBasis, /UNKNOWN/);
  assert.match(frame.error.message, /UNKNOWN/);
});

test('696B3: a Name attribute whose parent is not a wire is not a net label', async (t) => {
  // Every part carries a `Name` attribute; none of them is a net label.
  const h = v4AttributeHost({
    wires: [wirePrimitive('wire-1', 'TX')],
    onCreate: (x, y, net) => [
      nameAttribute('attr-part', { parent: 'comp-1', value: net, x, y }),
    ],
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1',
  });
  assert.equal(frame.error.detail.landedAnyway, false, frame.error.detail.readbackBasis);
  assert.equal(frame.error.detail.matches, 0);
});

test('696B3: a Name that disagrees with its wire net is not a net label', async (t) => {
  const h = v4AttributeHost({
    wires: [wirePrimitive('wire-1', 'OTHER')],
    onCreate: (x, y, net) => [
      nameAttribute('attr-mismatch', { parent: 'wire-1', value: net, x, y }),
    ],
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 10, y: 20, net: 'TX', pageUuid: 'page-1',
  });
  assert.equal(frame.error.detail.landedAnyway, false, frame.error.detail.readbackBasis);
  assert.equal(frame.error.detail.matches, 0);
});

test('696B3: an attribute answer that is not an array is UNKNOWN, not "nothing appeared"', async (t) => {
  // Counting a non-array as 0 rows would answer `landedAnyway: false` — the
  // 572B-4 lie this action exists to avoid — even though no table was read.
  for (const answer of [{ items: [] }, undefined]) {
    const h = host({
      sch_PrimitiveAttribute: {
        createNetLabel: () => new Promise(() => {}),
        async getAll() {
          return answer;
        },
      },
    });
    withEda(t, h);
    await connector.activate();

    const frame = await call(h, 'sch.place_netlabel', {
      x: 10, y: 20, net: 'TX', pageUuid: 'page-1', timeoutMs: 250,
    });
    assert.equal(frame.ok, false);
    assert.equal(
      frame.error.detail.landedAnyway,
      null,
      'a non-array is an unread table, never an empty one',
    );
    assert.equal(frame.error.detail.matches, 0);
    assert.match(frame.error.detail.readbackBasis, /instead of an array/);
    assert.match(frame.error.detail.readbackBasis, /UNKNOWN/);
    assert.doesNotMatch(frame.error.message, /nothing NEW for TX appeared/);
    connector.deactivate();
  }
});

test('696B3: a Name candidate on a partially read wire dump is UNKNOWN', async (t) => {
  // `geometryFromNamespace` discloses a partial wire dump as `wires.reason`; the
  // surviving wires are then not the whole list, so "the parent is a wire with
  // this net" cannot be established — the missing wire could be exactly it.
  const h = v4AttributeHost({
    wires: [wirePrimitive('wire-1', 'TX')],
    onCreate: (x, y, net) => [
      nameAttribute('attr-new', { parent: 'wire-1', value: net, x, y }),
    ],
  });
  // One wire whose dump discloses a read error → the wire section carries a reason.
  const broken = wirePrimitive('wire-2', 'OTHER');
  Object.defineProperty(broken, 'getState_Line', {
    enumerable: true,
    configurable: true,
    get() {
      throw new Error('wire dump broke');
    },
  });
  h.sch_PrimitiveWire = { getAll: async () => [wirePrimitive('wire-1', 'TX'), broken] };
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 200, y: 100, net: 'TX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(
    frame.error.detail.landedAnyway,
    null,
    `a partial wire dump cannot prove a Name label landed: ${frame.error.detail.readbackBasis}`,
  );
  assert.equal(frame.error.detail.matches, 0);
  assert.match(frame.error.detail.readbackBasis, /UNKNOWN/);
  assert.match(frame.error.message, /UNKNOWN/);
});

// --------------------------------------------------------------------------
// 572B-5: a synchronous throw is CONNECTOR_ERROR; only a real timeout is TIMEOUT
// --------------------------------------------------------------------------

test('572B-5: a synchronous throw from createNetLabel is CONNECTOR_ERROR', async (t) => {
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel() {
        throw new Error('no permission to place labels');
      },
      async getAll() {
        return [];
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 5, y: 6, net: 'RX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.ok, false);
  assert.equal(
    frame.error.code,
    'CONNECTOR_ERROR',
    'a refusal is a definite answer, not "the connector did not answer in time"',
  );
  assert.match(frame.error.message, /threw instead of answering/);
  assert.match(frame.error.message, /no permission to place labels/, 'the host’s own words survive');
  assert.match(frame.error.detail.hostFailure, /no permission to place labels/);
});

test('572B-5: a host that hangs still answers TIMEOUT', async (t) => {
  const h = host({
    sch_PrimitiveAttribute: {
      createNetLabel: () => new Promise(() => {}),
      async getAll() {
        return [];
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_netlabel', {
    x: 5, y: 6, net: 'RX', pageUuid: 'page-1', timeoutMs: 250,
  });
  assert.equal(frame.error.code, 'TIMEOUT', 'the retryable case keeps its retryable code');
  assert.match(frame.error.message, /did not settle within 250 ms/);
  assert.equal(
    frame.error.detail.hostFailure,
    undefined,
    'a timeout carries no host failure — the host never spoke',
  );
});

// --------------------------------------------------------------------------
// 572B-1a: sch.place_text reads its own anchor back
// --------------------------------------------------------------------------

test('572B-1: place_text reports where the text really is', async (t) => {
  const h = host({
    sch_PrimitiveText: {
      async create() {
        return primitive('text-1');
      },
      async get(uuid) {
        assert.equal(uuid, 'text-1');
        return primitive({ PrimitiveId: 'text-1', X: 120, Y: 240 });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_text', {
    x: 120, y: 240, content: 'RX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.uuid, 'text-1');
  assert.equal(frame.data.content, 'RX');
  assert.equal(frame.data.decorative, true, 'the old field keeps its old meaning');
  assert.equal(frame.data.landed, true);
  assert.deepEqual(frame.data.readback.placed, { x: 120, y: 240 });
});

test('572B-1: place_text is not a success when the read-back disagrees', async (t) => {
  const h = host({
    sch_PrimitiveText: {
      async create() {
        return primitive('text-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'text-1', X: 220, Y: 240 }); // 100 off in x
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_text', {
    x: 120, y: 240, content: 'RX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'a host object is not a placement');
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.landed, false);
  assert.equal(frame.error.detail.readbackMismatch, true);
  assert.match(frame.error.message, /read-back puts it at \(220, 240\)/);
});

test('572B-1: place_text without a get answers landed null, never true', async (t) => {
  // The 006b fake host, and possibly a real older host, has no `get`. That is a
  // missing capability: the text may well be on the page, but nothing here read
  // it, so the honest value is `null`.
  const h = host({
    sch_PrimitiveText: {
      async create() {
        return primitive('text-1');
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_text', {
    x: 1, y: 2, content: 'RX', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, 'old callers still get their uuid/content');
  assert.equal(frame.data.landed, null);
  assert.match(frame.data.readback.readError, /get is not available/);
  assert.match(frame.data.readback.basis, /UNKNOWN/);
});

// --------------------------------------------------------------------------
// 572B-1b: sch.place_wire reads its polyline back
// --------------------------------------------------------------------------

test('572B-1: place_wire reads the polyline under the field the live host uses (Line)', async (t) => {
  // Measured on EDA 4.1.100 (2026-11-26, evidence/u14/REPORT.md 2.2): a wire
  // primitive exposes PrimitiveType/PrimitiveId/Line/Net and nothing called
  // PointArr/Points/PointArray/Polyline, so this is the shape the readback meets
  // in the editor. It used to answer `landed: null` here — a re-read wire whose
  // geometry was readable, reported as UNKNOWN.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-1', Line: [0, 0, 10, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0]], net: 'GND', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true, 'the live field name must reach the comparison');
  assert.deepEqual(frame.data.readback.points, [0, 0, 10, 0]);
  assert.equal(frame.data.readback.maxDelta, 0);
});

test('572B-1: place_wire reports the polyline it read back', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-1', PointArr: [0, 0, 10, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0]], net: 'GND', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.uuid, 'wire-1');
  assert.deepEqual(frame.data.points, [[0, 0], [10, 0]], 'the old echo keeps its shape');
  assert.equal(frame.data.landed, true);
  assert.deepEqual(frame.data.readback.points, [0, 0, 10, 0]);
  assert.equal(frame.data.readback.maxDelta, 0);
});

test('572B-1: place_wire fails when the read-back polyline is elsewhere', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-1', PointArr: [100, 0, 110, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.landed, false);
  assert.equal(frame.error.detail.readbackMismatch, true);
  assert.equal(frame.error.detail.readback.maxDelta, 100);
});

test('572B-1: place_wire without a get answers landed null', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-1');
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true);
  assert.equal(frame.data.landed, null);
  assert.match(frame.data.readback.readError, /get is not available/);
});

test('572B-1: place_wire with an unreadable polyline answers landed null', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-1');
      },
      async get() {
        return primitive('wire-1'); // no PointArr/Points at all
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true);
  assert.equal(frame.data.landed, null);
  assert.match(frame.data.readback.basis, /no readable polyline/);
});

// --------------------------------------------------------------------------
// 572B-2: sch.place_power — no PrimitiveId means unverified, not placed
// --------------------------------------------------------------------------
// 696B1: a wire is an undirected segment — the host may hand it back end-for-end
// --------------------------------------------------------------------------
//
// Measured on EDA 4.1.100 / `test V4` page P6 (2026-12-01, evidence/696b/
// 07-wire-reversed-geometry.json): asking for [[100,100],[200,100]] created
// wire 676d9caa87820d31 whose `Line` came back [200,100,100,100] carrying the
// requested net. That is the same undirected segment, yet the forward-only
// comparison answered maxDelta 100 / `landed:false` — a write that landed
// reported as a mismatch, which invites a retry that stacks a second wire on
// the same net. The accepted readings are exactly two: the request's own point
// order, and its whole `[x, y]`-point column reversed. Nothing else — the
// flattened array is never reversed scalar-wise (that swaps x with y), the
// points are never sorted, and a partial reordering stays a mismatch.

test('696B1: the live reversed wire geometry is the same segment (two points)', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('676d9caa87820d31');
      },
      async get() {
        return primitive({
          PrimitiveId: '676d9caa87820d31',
          Line: [200, 100, 100, 100],
          Net: 'U14B_NET',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[100, 100], [200, 100]], net: 'U14B_NET', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true, 'end-for-end is the same undirected segment');
  assert.equal(frame.data.readback.maxDelta, 0);
  assert.deepEqual(
    frame.data.readback.points,
    [200, 100, 100, 100],
    'the raw read-back is reported as read, never reordered to look tidy',
  );
  assert.deepEqual(
    frame.data.points,
    [[100, 100], [200, 100]],
    'the request echo keeps its own order',
  );
});

test('696B1: a three-point polyline read back end-for-end also lands', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-3');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-3', Line: [10, 10, 10, 0, 0, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0], [10, 10]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true, 'the whole point column reversed is the same polyline');
  assert.equal(frame.data.readback.maxDelta, 0);
});

test('696B1: a reordered three-point polyline is still a mismatch', async (t) => {
  // [10,0] and [0,0] swapped: still the same three points, a different path.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-3');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-3', Line: [10, 0, 0, 0, 10, 10] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0], [10, 10]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'an arbitrary permutation is not the requested path');
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.landed, false);
  assert.equal(frame.error.detail.readbackMismatch, true);
  assert.equal(frame.error.detail.readback.maxDelta, 10);
});

test('700T4: a duplicate/reordered report with the same undirected edges lands', async (t) => {
  // Real test V4 readback: the host reports the four requested vertices again
  // around a pin. The three undirected drawn edges are exactly the requested path.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-4');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-4',
          Line: [170, 305, 170, 300, 380, 305, 170, 305, 380, 300, 380, 305],
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[170, 300], [170, 305], [380, 305], [380, 300]],
    net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true);
  assert.match(frame.data.readback.basis, /reported point set matches/);
});

test('700T4: an extra undirected edge is still a readback mismatch', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-4');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-4',
          Line: [170, 305, 170, 300, 380, 305, 170, 305, 380, 300, 380, 305, 400, 305],
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[170, 300], [170, 305], [380, 305], [380, 300]],
    net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'an added segment is not the requested drawing');
  assert.equal(frame.error.detail.readbackMismatch, true);
});

test('700T5: a same-net merged polyline that covers the request lands', async (t) => {
  // Synthetic host merge: an existing same-net wire extends both ends of the new
  // L-shaped wire. The requested route is still completely covered, but the
  // primitive has more points than the three that were sent.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-merged');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-merged',
          Line: [250, 600, 290, 600, 360, 600, 360, 490, 360, 450],
          Net: 'MID',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[290, 600], [360, 600], [360, 490]], net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true, 'same-net host merge covers the requested route');
  assert.equal(frame.data.readback.merged, true);
  assert.match(frame.data.readback.basis, /same-net merged|topolog/i);
  assert.deepEqual(frame.data.readback.points, [250, 600, 290, 600, 360, 600, 360, 490, 360, 450]);
});

// drawsys-conn-1228: segment coverage proves the requested copper is drawn on
// this net; extra branches on the merged primitive are adjudicated by the
// downstream Protel2 netlist, not by single-primitive readback. Partial
// coverage (missing leg / endpoint) stays a mismatch in the table below.
test('700T5: a merged polyline covering the request with extra branch lands on segment coverage', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-branch');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-branch',
          Line: [290, 600, 360, 600, 360, 490, 400, 490, 400, 450],
          Net: 'MID',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[290, 600], [360, 600], [360, 490]], net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true);
  assert.equal(frame.data.readback.merged, true);
});

test('700T5: a partial same-net readback is still a mismatch', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-partial');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-partial',
          Line: [290, 600, 330, 600, 330, 490],
          Net: 'MID',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[290, 600], [360, 600], [360, 490]], net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'a readback that misses the requested endpoint is not landed');
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.readbackMismatch, true);
});

test('700T5: a different readback net is never accepted as a merge', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-other-net');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-other-net',
          Line: [250, 600, 290, 600, 360, 600, 360, 490, 360, 450],
          Net: 'OTHER',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[290, 600], [360, 600], [360, 490]], net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'a different net is not a topological match');
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.readbackMismatch, true);
});

test('700T5: a V4 pair-segment merge with repeated junctions lands', async (t) => {
  // V4 700T4 shape: the flat Line is a sequence of independent segment pairs,
  // with the shared junction repeated between pairs.  Treating it as one walk
  // would invent diagonal edges; the pair interpretation is the measured one.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-pairs');
      },
      async get() {
        return primitive({
          PrimitiveId: 'wire-pairs',
          Line: [170, 305, 170, 300, 380, 305, 170, 305, 380, 300, 380, 305],
          Net: 'MID',
        });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[170, 300], [170, 305], [380, 305], [380, 300]],
    net: 'MID', pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true);
  assert.equal(frame.data.readback.merged, true);
});

// Captured failures and controls. 'false' means the requested geometry is
// contradicted. 'null' means this read cannot prove the placement.
for (const [title, points, line, net, readNet, landed] of [
  ['P13 MOTOR_OUT1 missing 120 units at the first endpoint', [[500,600],[910,600],[910,605]],
    [690,600,620,600,910,600,690,600,910,605,910,600], 'MOTOR_OUT1', 'MOTOR_OUT1', false],
  ['captured four-pair readback misses the start and branches', [[460,620],[600,620],[600,645],[740,645]],
    [600,620,675,620,600,620,580,620,600,645,600,620,740,645,600,645], 'MID', 'MID', false],
  // drawsys-conn-1228: stitching pairs 2 and 1 covers [580,675] on the matching net.
  ['captured four-pair readback covers the straight request amid same-net branches', [[580,620],[675,620]],
    [600,620,675,620,600,620,580,620,600,645,600,620,740,645,600,645], 'MID', 'MID', true],
  ['P13 captured collinear end extension', [[870,660],[870,700],[890,700]],
    [910,700,890,700,890,700,870,700,870,700,870,660], 'BUZ_DRV', 'BUZ_DRV', true],
  ['P13 repeated requested pin collapsed by host', [[890,700],[890,700],[890,700],[910,700]],
    [910,700,890,700], 'BUZ_DRV', 'BUZ_DRV', true],
  ['two-point extension with unchanged point count', [[0,0],[100,0]],
    [-20,0,120,0], 'MID', 'MID', true],
  // drawsys-conn-1228: both requested legs are on the polyline's drawn segments.
  ['internal corner overshoot and return still covers every requested leg', [[0,0],[100,0],[100,10]],
    [0,0,100,0,120,0,100,0,100,10], 'MID', 'MID', true],
  ['same vertex set with a substituted diagonal', [[0,0],[100,0],[100,10]],
    [0,0,100,0,0,0,100,10], 'MID', 'MID', false],
  ['a 0.1-unit gap inside a 1000-unit pair report', [[0,0],[1000,0]],
    [0,0,250,0,250,0,500,0,500.1,0,1000,0], 'MID', 'MID', false],
  // drawsys-conn-1228: even count reads as pairs (0,0)-(20,0) and (80,0)-(100,0);
  // never bridge a pair gap and never answer landed:null for readable geometry.
  ['ambiguous four-point segment pairs keep their middle gap unbridged', [[0,0],[100,0]],
    [0,0,20,0,80,0,100,0], 'MID', 'MID', false],
  ['ambiguous geometry still contradicts a different explicit net', [[0,0],[100,0]],
    [0,0,20,0,80,0,100,0], 'MID', 'OTHER', false],
  ['exact four-point request confirms its original ordered path', [[0,0],[20,0],[80,0],[100,0]],
    [0,0,20,0,80,0,100,0], 'MID', 'MID', true],
  ['exact four-point request also reads end-for-end', [[0,0],[20,0],[80,0],[100,0]],
    [100,0,80,0,20,0,0,0], 'MID', 'MID', true],
  // drawsys-conn-1228: landed:null is reserved for unreadable geometry; a named
  // non-exact extension with unreadable host net refuses (landed:false) rather
  // than guessing same-net, while an unnamed request lands on coverage alone.
  ['extension of a named wire with unreadable net', [[0,0],[100,0]],
    [-20,0,0,0,100,0], 'MID', undefined, false],
  ['extension of a named wire with blank host net', [[0,0],[100,0]],
    [-20,0,0,0,100,0], 'MID', '', false],
  ['extension of an unnamed request', [[0,0],[100,0]],
    [-20,0,0,0,100,0], undefined, 'MID', true],
  ['odd number of host coordinates', [[0,0],[100,0]], [0,0,100,0,42], 'MID', 'MID', null],
  ['missing scalar must not become coordinate zero', [[0,0],[100,0]],
    [null,0,100,0], 'MID', 'MID', null],
  ['nested xy points from a legacy getter', [[0,0],[100,0]], [[0,0],[100,0]], 'MID', 'MID', true],
]) {
  test(`700T5 replay: ${title}`, async (t) => {
    const h = host({
      sch_PrimitiveWire: {
        async create() { return primitive('replayed-wire'); },
        async get() { return primitive('replayed-wire', { Line: line, Net: readNet }); },
      },
    });
    withEda(t, h);
    await connector.activate();
    const frame = await call(h, 'sch.place_wire', { points, net, pageUuid: 'page-1' });
    assert.equal(frame.ok, landed !== false, JSON.stringify(frame));
    const result = frame.ok ? frame.data : frame.error.detail;
    assert.equal(result.landed, landed);
    if (landed === false) assert.equal(result.readbackMismatch, true);
    if (landed === null) assert.ok(result.readback.readError);
    if (title.startsWith('ambiguous four-point')) assert.match(result.readback.basis, /segment pairs/);
  });
}

test('696B1: a reversed polyline somewhere else is still a mismatch', async (t) => {
  // Reversed, then shifted +5 on x: reversal must not hide a translation.
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-3');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-3', Line: [15, 10, 15, 0, 5, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0], [10, 10]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false, 'a reversal is not a licence to accept other coordinates');
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.landed, false);
  assert.equal(frame.error.detail.readbackMismatch, true);
  assert.equal(frame.error.detail.readback.maxDelta, 5, 'the closest reading still disagrees by 5');
});

test('696B1: a reversed polyline of another length is no comparison at all', async (t) => {
  const h = host({
    sch_PrimitiveWire: {
      async create() {
        return primitive('wire-2');
      },
      async get() {
        return primitive({ PrimitiveId: 'wire-2', Line: [10, 0, 0, 0] });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_wire', {
    points: [[0, 0], [10, 0], [10, 10]], pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.readback.maxDelta, null, 'different lengths cannot be compared');
  assert.match(frame.error.detail.readback.basis, /2 point\(s\) but 3 were requested/);
});

// --------------------------------------------------------------------------

test('572B-2: place_power without a PrimitiveId is explicitly unverified', async (t) => {
  const h = host({
    sch_PrimitiveComponent: {
      async createNetFlag() {
        return {}; // no PrimitiveId
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_power', {
    kind: 'Ground', net: 'GND', x: 5, y: 6, pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, 'the old shape `{uuid: null}` is still a success');
  assert.equal(frame.data.uuid, null);
  assert.equal(frame.data.landed, null, 'nothing verified it, so nothing claims it landed');
  assert.equal(frame.data.unverified, true);
  assert.deepEqual(frame.data.readback, { net: 'GND', x: 5, y: 6, verified: false });
  assert.match(frame.data.basis, /UNVERIFIED/);
});

test('572B-2: place_power without a get is unverified, not landed', async (t) => {
  const h = host({
    sch_PrimitiveComponent: {
      async createNetFlag() {
        return primitive('flag-1');
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_power', {
    kind: 'Ground', net: 'GND', x: 5, y: 6, pageUuid: 'page-1',
  });
  assert.equal(frame.data.uuid, 'flag-1');
  assert.equal(frame.data.landed, null);
  assert.equal(frame.data.unverified, true);
  assert.equal(frame.data.readback.verified, false);
  assert.match(frame.data.readback.why ?? frame.data.readError ?? '', /get is not available/);
});

test('572B-2: place_power verifies net and position from a fresh read', async (t) => {
  const h = host({
    sch_PrimitiveComponent: {
      async createNetFlag() {
        return primitive('flag-1');
      },
      async get(uuid) {
        assert.equal(uuid, 'flag-1');
        return primitive({ PrimitiveId: 'flag-1', Net: 'GND', X: 5, Y: 6 });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_power', {
    kind: 'Ground', net: 'GND', x: 5, y: 6, pageUuid: 'page-1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.landed, true);
  assert.equal(frame.data.readback.verified, true);
  assert.deepEqual(frame.data.readback.net, 'GND');
});

test('572B-2: place_power fails when the flag carries another net', async (t) => {
  const h = host({
    sch_PrimitiveComponent: {
      async createNetFlag() {
        return primitive('flag-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'flag-1', Net: 'VCC', X: 5, Y: 6 });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_power', {
    kind: 'Ground', net: 'GND', x: 5, y: 6, pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.landed, false);
  assert.equal(frame.error.detail.readbackMismatch, true);
  assert.match(frame.error.message, /"VCC" ≠ "GND"/);
});

test('572B-2: place_power fails when the flag landed somewhere else', async (t) => {
  const h = host({
    sch_PrimitiveComponent: {
      async createNetFlag() {
        return primitive('flag-1');
      },
      async get() {
        return primitive({ PrimitiveId: 'flag-1', Net: 'GND', X: 105, Y: 6 });
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.place_power', {
    kind: 'Ground', net: 'GND', x: 5, y: 6, pageUuid: 'page-1',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.readback.maxDelta, 100);
});

// --------------------------------------------------------------------------
// 572B-3: sch.doc.save — a strict boolean, or an honest "unknown"
// --------------------------------------------------------------------------

test('572B-3: a truthy non-boolean answer is unknown, not saved', async (t) => {
  const h = host({
    sch_Document: {
      async save() {
        return {}; // the probe's exact lie: `{}` used to read as `{saved: true}`
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.ok, true, 'the action still answers — the caller decides');
  assert.equal(frame.data.saved, 'unknown', 'only a strict `true` may say saved');
  assert.notEqual(frame.data.saved, true);
  assert.equal(frame.data.savedVerified, false);
  assert.match(frame.data.hostAnswer, /^object/);
  assert.equal(frame.data.stateReadback, 'unavailable', 'no dmt_Project, so no state either');
  assert.match(frame.data.basis, /did not answer a boolean/);
});

test('572B-3: a string answer is unknown too', async (t) => {
  const h = host({
    sch_Document: {
      async save() {
        return 'ok';
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.data.saved, 'unknown');
  assert.equal(frame.data.hostAnswer, 'string "ok"');
});

test('572B-3: a strict true still reads as saved', async (t) => {
  const h = host({});
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.data.saved, true);
  assert.equal(frame.data.hostAnswer, true);
  assert.equal(frame.data.stateReadback, 'unavailable');
  assert.equal(
    frame.data.savedVerified,
    false,
    'a host word with no project state to confirm it is not "verified"',
  );
});

test('572B-3: the project state box confirms a save when the host carries it', async (t) => {
  const h = host({
    dmt_Project: {
      async getCurrentProjectInfo() {
        return { name: 'test', saved: true, dirty: false };
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.data.saved, true);
  assert.equal(frame.data.savedVerified, true);
  assert.deepEqual(frame.data.stateReadback, { available: true, saved: true, dirty: false });
});

test('572B-3: a dirty project box leaves savedVerified false', async (t) => {
  const h = host({
    dmt_Project: {
      async getCurrentProjectInfo() {
        return { saved: false, dirty: true };
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.data.saved, true, 'the host still said true');
  assert.equal(frame.data.savedVerified, false, 'but the project says it is dirty');
});

test('572B-3: a strict false is still an error, with saved:false in the detail', async (t) => {
  const h = host({
    sch_Document: {
      async save() {
        return false;
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.saved, false);
});

test('572B-3: a save that throws is unknown and says so', async (t) => {
  const h = host({
    sch_Document: {
      save() {
        throw new Error('project is read-only');
      },
    },
  });
  withEda(t, h);
  await connector.activate();

  const frame = await call(h, 'sch.doc.save', {});
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'CONNECTOR_ERROR');
  assert.equal(frame.error.detail.saved, 'unknown');
  assert.match(frame.error.message, /project is read-only/);
});
