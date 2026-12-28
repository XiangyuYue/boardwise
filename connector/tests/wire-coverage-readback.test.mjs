/**
 * drawsys-conn-1228: segment-coverage readback for sch.place_wire.
 *
 * EasyEDA merges touching wires into one primitive whose flat `Line` follows
 * the LW3 rule (docs/draw.md:505): an even point count is endpoint pairs
 * `(p0,p1),(p2,p3)...` (never cross-pair links), an odd point count is a
 * continuous polyline. Every requested leg covered by the union of those
 * drawn segments means the requested copper path is on the canvas;
 * `netMismatch` still refuses, and global connectivity/branches belong to
 * the downstream Protel2 netlist check, not to single-primitive readback.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { createFacade } from '../dist/esm/facade.mjs';
import * as connector from '../dist/esm/index.mjs';

class FakePrimitive {
  constructor(fields) {
    this.fields = fields;
  }
}
for (const name of ['PrimitiveId', 'Line', 'PointArr', 'Net']) {
  Object.defineProperty(FakePrimitive.prototype, `getState_${name}`, {
    value: function () { return this.fields[name]; },
  });
}
const primitive = (fields) => new FakePrimitive(fields);

function host(wireNs) {
  const h = {
    sys_WebSocket: {
      register(_id, _uri, onMessage) { h.__onMessage = onMessage; },
      send(_id, data) { (h.__sent ??= []).push(JSON.parse(data)); },
      close() {},
    },
    sys_Log: { add() {} },
    sys_Message: { showToastMessage() {} },
    sys_Environment: { getEditorCurrentVersion: () => '4.1.100' },
    sys_Storage: { getExtensionUserConfig: () => undefined, setExtensionUserConfig: async () => true },
    sys_Dialog: { showInformationMessage() {} },
    dmt_Schematic: { async getCurrentSchematicPageInfo() { return { uuid: 'page-1' }; } },
    sch_Document: { async save() { return true; } },
    sch_PrimitiveWire: wireNs,
  };
  return h;
}

async function place(t, { points, net, line, omitGet = false }) {
  const fields = { PrimitiveId: 'wire-under-test' };
  if (line !== undefined) fields.Line = line;
  const wireNs = {
    async create() { return primitive(fields); },
  };
  if (!omitGet) {
    wireNs.get = async () => {
      if (line === undefined) return primitive({ PrimitiveId: 'wire-under-test' });
      return primitive({ ...fields, ...(line.__net !== undefined ? { Net: line.__net } : {}) });
    };
  }
  const h = host(wireNs);
  connector.__setFacadeForTests(createFacade(h));
  t.after(() => { connector.deactivate(); connector.__setFacadeForTests(undefined); });
  await connector.activate();
  const id = `req-${Math.random().toString(36).slice(2, 10)}`;
  const params = { points, pageUuid: 'page-1' };
  if (net !== undefined) params.net = net;
  h.__onMessage({ data: JSON.stringify({ id, action: 'sch.place_wire', params }) });
  const deadline = Date.now() + 2000;
  while (!(h.__sent ?? []).some((f) => f.id === id)) {
    assert.ok(Date.now() < deadline, 'no response frame for sch.place_wire');
    await new Promise((resolve) => setTimeout(resolve, 2));
  }
  return h.__sent.find((f) => f.id === id);
}

// attachNet helper avoids mutating arrays
function withNet(flat, net) { const copy = [...flat]; copy.__net = net; return copy; }

test('coverage 1a: real A-side corner merge in 4-point pairs (no request net) lands', async (t) => {
  const f = await place(t, {
    points: [[1060, 210], [1070, 210]],
    line: [1060, 225, 1060, 210, 1070, 210, 1060, 210],
  });
  assert.equal(f.ok, true, JSON.stringify(f));
  assert.equal(f.data.landed, true);
  assert.equal(f.data.readback.merged, true);
  assert.equal(f.data.uuid, 'wire-under-test');
});

test('coverage 1b: real A-side 5-pair network merge covering vertical leg lands', async (t) => {
  const f = await place(t, {
    points: [[1070, 210], [1070, 275]],
    line: [1060, 275, 1050, 275, 1070, 275, 1060, 275, 1070, 275, 1070, 210, 1070, 210, 1060, 210, 1060, 225, 1060, 210],
  });
  assert.equal(f.ok, true, JSON.stringify(f));
  assert.equal(f.data.landed, true);
  assert.equal(f.data.readback.merged, true);
});

test('coverage 1c: 6-point T-junction pairs covered by stitching two pairs lands (no net and matching net)', async (t) => {
  const line = [50, 100, 150, 100, 150, 100, 250, 100, 150, 100, 150, 50];
  for (const net of [undefined, 'SIG']) {
    const f = await place(t, { points: [[100, 100], [200, 100]], net, line: withNet(line, 'SIG') });
    assert.equal(f.ok, true, JSON.stringify(f));
    assert.equal(f.data.landed, true);
    assert.equal(f.data.readback.merged, true);
  }
});

test('coverage 1d: 4-point overlapping pairs without shared endpoints cover request in the middle', async (t) => {
  const f = await place(t, {
    points: [[100, 0], [200, 0]], net: 'N1',
    line: withNet([50, 0, 150, 0, 120, 0, 250, 0], 'N1'),
  });
  assert.equal(f.ok, true, JSON.stringify(f));
  assert.equal(f.data.landed, true);
  assert.equal(f.data.readback.merged, true);
});

test('coverage 2: every leg of a 4-point multi-bend request is covered by merged pairs', async (t) => {
  const f = await place(t, {
    points: [[0, 0], [100, 0], [100, 50], [200, 50]], net: 'ZNET',
    line: withNet([-20, 0, 100, 0, 100, 0, 100, 50, 100, 50, 200, 50, 50, 0, 50, -30], 'ZNET'),
  });
  assert.equal(f.ok, true, JSON.stringify(f));
  assert.equal(f.data.landed, true);
  assert.equal(f.data.readback.merged, true);
});

test('coverage 3: unnamed wire collinear extension without host Net read lands (was !netKnown reject)', async (t) => {
  for (const line of [[-20, 0, 0, 0, 100, 0], [1060, 275, 1050, 275, 1070, 275, 1060, 275]]) {
    const points = line[0] === -20 ? [[0, 0], [100, 0]] : [[1060, 275], [1070, 275]];
    const f = await place(t, { points, line });
    assert.equal(f.ok, true, JSON.stringify(f));
    assert.equal(f.data.landed, true, JSON.stringify(f));
    assert.equal(f.data.readback.merged, true);
  }
});

test('negative: 5-unit translation, half length, missing leg and diagonal-only never land', async (t) => {
  const cases = [
    { points: [[0, 0], [100, 0]], net: 'SIG', line: [0, 5, 100, 5] },
    { points: [[0, 0], [100, 0]], net: 'SIG', line: [0, 0, 50, 0] },
    { points: [[0, 0], [100, 0], [100, 100]], net: 'SIG', line: [0, 0, 100, 0, 0, 0, 100, 100] },
  ];
  for (const c of cases) {
    const f = await place(t, c);
    assert.equal(f.ok, false, JSON.stringify(f));
    assert.equal(f.error.code, 'CONNECTOR_ERROR');
    assert.equal(f.error.detail.landed, false);
    assert.equal(f.error.detail.readbackMismatch, true);
    assert.equal(f.error.detail.uuid, 'wire-under-test');
  }
});

test('negative: netMismatch is a hard refusal even when segment coverage holds', async (t) => {
  const f = await place(t, {
    points: [[100, 100], [200, 100]], net: 'SIG',
    line: withNet([50, 100, 150, 100, 150, 100, 250, 100, 150, 100, 150, 50], 'OTHER'),
  });
  assert.equal(f.ok, false, JSON.stringify(f));
  assert.equal(f.error.code, 'CONNECTOR_ERROR');
  assert.equal(f.error.detail.landed, false);
  assert.equal(f.error.detail.readbackMismatch, true);
  assert.equal(f.error.detail.uuid, 'wire-under-test');
});

test('negative: unreadable primitive or unreadable polyline stays landed null', async (t) => {
  for (const line of [undefined, [0, 0, 100], [null, 0, 100, 0]]) {
    const f = await place(t, { points: [[0, 0], [100, 0]], net: 'SIG', line });
    assert.equal(f.ok, true, JSON.stringify(f));
    assert.equal(f.data.landed, null);
    assert.ok(f.data.readback.readError);
  }
  const noGet = await place(t, { points: [[0, 0], [100, 0]], omitGet: true });
  assert.equal(noGet.ok, true);
  assert.equal(noGet.data.landed, null);
});
