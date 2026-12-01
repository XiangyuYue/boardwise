/**
 * Contract tests for the 006 schematic actions (netlist / geometry / writes).
 *
 * Every new action is driven through the *production* dispatch path — a fake
 * host whose `sch_*` / `lib_*` namespaces record their calls — so the tests
 * pin the wire contract (request params in, `data` payload out) and the
 * failure shapes (`error.code` + `message`) at the same boundary the daemon
 * sees. That boundary is the one that broke 0.1.2, so it stays covered.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { createFacade } from '../dist/esm/facade.mjs';
import * as connector from '../dist/esm/index.mjs';

const BANNER = {
  event: 'banner',
  data: { server: 'boardwise', protocol: '1.0', expect: 'hello' },
};

/** An editor primitive stand-in: the getState_* surface the code consumes. */
function primitive(id, extra = {}) {
  return {
    getState_PrimitiveId: () => id,
    ...extra,
  };
}

/**
 * A host carrying fake library + schematic namespaces. Each namespace records
 * its calls so the assertions can check what the handler actually passed —
 * not merely that it returned something.
 */
function edaHost(stored = {}) {
  const calls = {
    wire: [], netFlag: [], netPort: [], netLabel: [], attributes: [], component: [],
    componentModify: [], lcsc: [], search: [], save: [],
  };
  let nextId = 1;

  const host = {
    sys_WebSocket: {
      register(id, uri, onMessage) {
        host.__onMessage = onMessage;
      },
      send(_id, data) {
        host.__sent = host.__sent ?? [];
        host.__sent.push(JSON.parse(data));
      },
      close() {},
    },
    sys_Log: { add() {} },
    sys_Message: { showToastMessage() {} },
    sys_Environment: { getEditorCurrentVersion: () => '3.2.186' },
    sys_Storage: {
      getExtensionUserConfig: (key) => stored[key],
      setExtensionUserConfig: async (key, value) => {
        stored[key] = value;
        return true;
      },
    },
    sys_Dialog: { showInformationMessage() {} },

    lib_Device: {
      async getByLcscIds(ids) {
        calls.lcsc.push([...ids]);
        return ids.map((id) => ({ uuid: `dev-${id}`, libraryUuid: 'lib-1', name: `Device ${id}` }));
      },
      async search(key) {
        calls.search.push(key);
        if (key === 'nothing matches this') return [];
        return [{ uuid: 'dev-kw', libraryUuid: 'lib-1', name: `Device for ${key}` }];
      },
      async get(uuid, libraryUuid) {
        if (uuid === 'dev-uuid') return { uuid, libraryUuid, name: 'Named device' };
        return undefined;
      },
    },

    sch_PrimitiveComponent: {
      getAll: async () => [],
      modifyCalls: [],
      async create(component, x, y, subPart, rotation, mirror, intoBom, intoPcb) {
        calls.component.push({ component, x, y, subPart, rotation, mirror, intoBom, intoPcb });
        return primitive(`comp-${nextId++}`);
      },
      async modify(primitiveId, property) {
        calls.componentModify.push({ primitiveId, property });
        return primitive(String(primitiveId));
      },
      async createNetFlag(kind, net, x, y, rotation, mirror) {
        calls.netFlag.push({ kind, net, x, y, rotation, mirror });
        return primitive(`flag-${nextId++}`);
      },
      async createNetPort(direction, net, x, y, rotation, mirror) {
        calls.netPort.push({ direction, net, x, y, rotation, mirror });
        return primitive(`port-${nextId++}`);
      },
    },

    sch_PrimitivePin: { getAll: async () => [] },
    sch_PrimitiveNetLabel: { getAll: async () => [] },
    // 570: the drawing primitives are real host namespaces — there is no
    // `sch_PrimitiveLine`, so none is invented. `sch.geometry` carries them
    // beside the electrical four: a page is only provably empty when every
    // namespace answered (566-A-2).
    sch_PrimitiveText: { getAll: async () => [] },
    sch_PrimitiveBus: { getAll: async () => [] },
    sch_PrimitiveCircle: { getAll: async () => [] },
    sch_PrimitiveRectangle: { getAll: async () => [] },
    sch_PrimitiveArc: { getAll: async () => [] },
    sch_PrimitivePolygon: { getAll: async () => [] },

    sch_PrimitiveWire: {
      getAll: async () => [],
      async create(points, net) {
        calls.wire.push({ points, net });
        return primitive(`wire-${nextId++}`);
      },
    },

    sch_PrimitiveAttribute: {
      async createNetLabel(x, y, net) {
        calls.netLabel.push({ x, y, net });
        const id = `label-${nextId++}`;
        calls.attributes.push(primitive(id, {
          getState_Key: () => 'NET', getState_Value: () => net,
          getState_X: () => x, getState_Y: () => y,
        }));
        return primitive(id);
      },
      async getAll() {
        return [...calls.attributes];
      },
    },

    sch_ManufactureData: {
      async getNetlistFile(name, type) {
        return { text: async () => `netlist for ${type} via ${name}` };
      },
    },

    dmt_Schematic: {
      async getCurrentSchematicInfo() {
        // Plain-property shape, as measured on the real editor 2026-09-13 —
        // NOT a getState_* object.
        return { uuid: 'sch-1', name: 'Schematic1', parentProjectUuid: 'proj-1' };
      },
      async getCurrentSchematicPageInfo() {
        return { uuid: 'page-of-sch-1', parentSchematicUuid: 'sch-1' };
      },
      async createSchematicPage(schematicUuid) {
        return `page-of-${schematicUuid}`;
      },
    },

    dmt_EditorControl: {
      async openDocument(documentUuid) {
        host.__opened = host.__opened ?? [];
        host.__opened.push(documentUuid);
        return documentUuid;
      },
    },

    __calls: calls,
  };
  return host;
}

/** One connected session against a host, with the banner already answered. */
function withEda(t, host) {
  connector.__setFacadeForTests(createFacade(host));
  t.after(() => {
    connector.deactivate();
    connector.__setFacadeForTests(undefined);
  });
}

/**
 * Wait for a predicate by polling. Never a fixed sleep: Node clamps short
 * timers (≈15 ms on Windows), so a "give it 5 ms" assertion is a flake.
 */
async function waitFor(predicate, timeoutMs = 2000) {
  const deadline = Date.now() + timeoutMs;
  while (!predicate()) {
    if (Date.now() > deadline) return false;
    await new Promise((resolve) => setTimeout(resolve, 2));
  }
  return true;
}

async function call(host, action, params = {}) {
  const id = `req-${Math.random().toString(36).slice(2, 8)}`;
  // The connector's register callback wraps onMessage in `void`, so the
  // dispatch is not awaitable from here — poll for the answer frame instead.
  void host.__onMessage({ data: JSON.stringify({ id, action, params }) });
  assert.ok(
    await waitFor(() => (host.__sent ?? []).some((f) => f.id === id)),
    `no response frame for ${action}`,
  );
  return (host.__sent ?? []).find((f) => f.id === id);
}

test('sch.netlist returns the editor netlist and names its source', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.netlist', {});
  assert.equal(frame.ok, true);
  assert.equal(frame.data.type, 'EasyEDA');
  assert.equal(frame.data.source, 'getNetlistFile');
  assert.match(frame.data.text, /netlist for EasyEDA/);
});

test('sch.netlist validates the requested type but accepts any known one', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.netlist', { type: 'Protel2' });
  assert.equal(frame.ok, true);
  assert.equal(frame.data.type, 'Protel2');
});

test('sch.doc.new creates a page inside the current schematic and focuses it', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.doc.new', { name: 'draw' });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.schematicUuid, 'sch-1');
  assert.equal(frame.data.pageUuid, 'page-of-sch-1');
  assert.equal(frame.data.focused, true);
  assert.deepEqual(host.__opened, ['page-of-sch-1'], 'the new page must be opened');
});

test('write actions refuse to place when the focused page is not the target', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.place_component', {
    lcsc: 'C14663', x: 0, y: 0, designator: 'C1',
    pageUuid: 'some-other-page',
  });
  assert.equal(frame.ok, false);
  assert.equal(frame.error.code, 'PAGE_MISMATCH');
  assert.match(frame.error.message, /refusing to place/);
});

test('sch.place_component resolves by LCSC, places, and names the designator', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.place_component', {
    lcsc: 'C14663',
    x: 100,
    y: -50,
    rotation: 90,
    designator: 'C1',
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.resolvedBy, 'lcsc');
  assert.equal(frame.data.device.uuid, 'dev-C14663');
  assert.ok(frame.data.uuid.startsWith('comp-'));

  const placed = host.__calls.component[0];
  assert.equal(placed.component.uuid, 'dev-C14663');
  assert.equal(placed.component.libraryUuid, 'lib-1');
  assert.equal(placed.x, 100);
  assert.equal(placed.y, -50);
  assert.equal(placed.rotation, 90);
  assert.equal(placed.intoBom, true, 'a real part belongs in the BOM');
  assert.equal(placed.intoPcb, true, 'a real part goes to PCB');
  // The designator goes through `modify(primitiveId, …)` — the measured path
  // that actually works (`setState_Designator`+`done()` silently did nothing).
  assert.deepEqual(host.__calls.componentModify[0], {
    primitiveId: frame.data.uuid,
    property: { designator: 'C1' },
  });
});

test('sch.place_component falls back to keyword search and reports it', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.place_component', { keyword: 'CH340G', x: 0, y: 0 });
  assert.equal(frame.ok, true);
  assert.equal(frame.data.resolvedBy, 'keyword');
  assert.deepEqual(host.__calls.search, ['CH340G']);
});

test('sch.place_component fails structurally when nothing matches', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.place_component', { keyword: 'nothing matches this', x: 0, y: 0 });
  assert.equal(frame.ok, false);
  assert.match(frame.error.message, /matched no library device/);

  const noArgs = await call(host, 'sch.place_component', { x: 0, y: 0 });
  assert.equal(noArgs.ok, false);
  assert.match(noArgs.error.message, /needs one of/);
});

test('sch.place_wire passes points through and reports the uuid', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const points = [[0, 0], [100, 0], [100, 200]];
  const frame = await call(host, 'sch.place_wire', { points, net: 'GND' });
  assert.equal(frame.ok, true);
  assert.ok(frame.data.uuid.startsWith('wire-'));
  // The editor rejects pair arrays at runtime ("create failed!", measured
  // 2026-09-13) — the handler must flatten before the call.
  assert.deepEqual(host.__calls.wire[0].points, [0, 0, 100, 0, 100, 200]);
  assert.equal(host.__calls.wire[0].net, 'GND');

  const bad = await call(host, 'sch.place_wire', { points: [[0, 0]] });
  assert.equal(bad.ok, false);
  assert.equal(bad.error.code, 'BAD_REQUEST');
});

test('sch.place_netlabel and sch.place_power pass their geometry through', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const label = await call(host, 'sch.place_netlabel', { x: 10, y: 20, net: 'V3' });
  assert.equal(label.ok, true);
  assert.deepEqual(host.__calls.netLabel[0], { x: 10, y: 20, net: 'V3' });

  const flag = await call(host, 'sch.place_power', { kind: 'Ground', net: 'GND', x: 5, y: 6 });
  assert.equal(flag.ok, true, JSON.stringify(flag));
  assert.deepEqual(host.__calls.netFlag[0], {
    kind: 'Ground', net: 'GND', x: 5, y: 6, rotation: 0, mirror: false,
  });

  const badKind = await call(host, 'sch.place_power', { kind: 'Sparkle', net: 'GND', x: 0, y: 0 });
  assert.equal(badKind.ok, false);
  assert.equal(badKind.error.code, 'BAD_REQUEST');
});

test('sch.place_netport passes direction and net through', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.place_netport', {
    direction: 'BI', net: 'RX', x: 30, y: 40,
  });
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.deepEqual(host.__calls.netPort[0], {
    direction: 'BI', net: 'RX', x: 30, y: 40, rotation: 0, mirror: false,
  });

  const bad = await call(host, 'sch.place_netport', { direction: 'SIDEWAYS', net: 'RX', x: 0, y: 0 });
  assert.equal(bad.ok, false);
  assert.equal(bad.error.code, 'BAD_REQUEST');
});

test('sch.geometry dumps every namespace with uuids preserved', async (t) => {
  const host = edaHost();
  withEda(t, host);
  await connector.activate();
  // Seed one wire through the real handler so the dump has content.
  await call(host, 'sch.place_wire', { points: [[0, 0], [10, 0]] });

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(
    frame.data.meta.available.components, true, JSON.stringify(frame.data.meta),
  );
  assert.equal(frame.data.meta.available.wires, true);
  assert.equal(frame.data.meta.available.pins, true);
});

const DRAWING_KEYS = ['texts', 'buses', 'circles', 'rectangles', 'arcs', 'polygons'];

test('sch.geometry carries the six drawing namespaces, additively', async (t) => {
  // 566-A-2: `sch.geometry` dumped four namespaces, so a page whose only content
  // was a text or a frame line read as an empty page and was reused. The six
  // drawing namespaces are dumped beside the electrical four, each with its own
  // availability; a failed read is named, never filled in as an empty list.
  const host = edaHost();
  host.sch_PrimitiveText = {
    getAll: async () => [primitive('text-1', {
      getState_Text: () => 'REV A',
      getState_X: () => 10,
      getState_Y: () => 20,
    })],
  };
  host.sch_PrimitiveRectangle = {
    getAll: async () => [primitive('rect-1', { getState_X: () => 0 })],
  };
  host.sch_PrimitiveArc = {
    getAll: async () => { throw new Error('the read broke'); },
  };
  withEda(t, host);
  await connector.activate();
  await call(host, 'sch.place_wire', { points: [[0, 0], [10, 0]] });

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  for (const key of DRAWING_KEYS) {
    assert.ok(Array.isArray(frame.data[key]), `${key} must be an array`);
    assert.ok(
      Object.prototype.hasOwnProperty.call(frame.data.meta.available, key),
      `${key} must report whether it was read: ${JSON.stringify(frame.data.meta)}`,
    );
  }
  assert.equal(frame.data.meta.available.texts, true);
  assert.equal(frame.data.texts.length, 1);
  assert.equal(frame.data.texts[0].primitiveId, 'text-1');
  assert.equal(frame.data.texts[0].state.Text, 'REV A');
  assert.equal(frame.data.meta.available.rectangles, true);
  assert.equal(frame.data.rectangles[0].primitiveId, 'rect-1');
  // One namespace failing costs that namespace only.
  assert.equal(frame.data.meta.available.arcs, false);
  assert.deepEqual(frame.data.arcs, []);
  assert.match(frame.data.meta.reasons.arcs, /the read broke/);
  assert.equal(frame.data.meta.available.buses, true);

  // The electrical four and the measured-sheet half are unchanged.
  assert.equal(frame.data.meta.available.components, true);
  assert.equal(frame.data.meta.available.wires, true);
  assert.equal(frame.data.meta.available.pins, true);
  assert.equal(frame.data.meta.available.netlabels, true);
  assert.ok(Array.isArray(frame.data.wires));
  assert.deepEqual(frame.data.meta.sheets, []);
  assert.deepEqual(frame.data.bboxes, {});
});

test('sch.geometry reports absent drawing namespaces as unavailable', async (t) => {
  // An older editor without these namespaces must read as "not read", never as
  // "nothing there": the Python empty-page proof fails closed on exactly that
  // distinction (`_draw_geometry_readable`).
  const host = edaHost();
  for (const key of ['Text', 'Bus', 'Circle', 'Rectangle', 'Arc', 'Polygon']) {
    delete host[`sch_Primitive${key}`];
  }
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  for (const key of DRAWING_KEYS) {
    assert.equal(frame.data.meta.available[key], false, key);
    assert.deepEqual(frame.data[key], [], key);
    assert.ok(frame.data.meta.reasons?.[key], `${key} must name why it is unread`);
  }
  assert.equal(frame.data.meta.available.components, true);
  assert.equal(frame.data.meta.available.netlabels, true);
});

// ---------------------------------------------------------------------------
// 696 / U-14②A — the V4 host (4.1.100) has no `sch_PrimitiveNetLabel`; a net
// label is an `ISCH_PrimitiveAttribute` whose `Key == 'NET'`. `netlabels` may
// be derived from the attribute namespace, but **only** when the native
// namespace is genuinely absent, and a read that could not be completed must
// stay `available: false` with a reason — never an empty list, because the
// Python empty-page proof accepts `[]` + `available: true` as "provably empty".
// ---------------------------------------------------------------------------

/** An `ISCH_PrimitiveAttribute` stand-in: one `getState_*` per given field. */
function attributeItem(id, fields) {
  const item = { getState_PrimitiveId: () => id };
  for (const [name, value] of Object.entries(fields)) {
    item[`getState_${name}`] = () => value;
  }
  return item;
}

/**
 * A V4 host: the net-label namespace is gone, and the attribute namespace
 * records every `getAll` so a test can prove the fallback was (not) taken.
 * `attributes` is an array, a factory (to throw or answer a non-array), or a
 * plain wrong answer.
 */
function v4Host(attributes) {
  const host = edaHost();
  delete host.sch_PrimitiveNetLabel;
  const reads = [];
  host.sch_PrimitiveAttribute = {
    async getAll() {
      reads.push('getAll');
      if (typeof attributes === 'function') return attributes();
      return attributes;
    },
    async createNetLabel() {
      return primitive('label-1');
    },
  };
  return { host, reads };
}

test('sch.geometry keeps the native net-label path and never reads attributes', async (t) => {
  const host = edaHost();
  const attrReads = [];
  host.sch_PrimitiveNetLabel = {
    getAll: async () => [primitive('label-1', { getState_Net: () => 'V3' })],
  };
  host.sch_PrimitiveAttribute = {
    async getAll() {
      attrReads.push('getAll');
      return [attributeItem('attr-net', { Key: 'NET', Net: 'V3' })];
    },
    async createNetLabel() {
      return primitive('label-1');
    },
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true, JSON.stringify(frame.data.meta));
  assert.equal(frame.data.netlabels.length, 1);
  assert.equal(frame.data.netlabels[0].primitiveId, 'label-1');
  assert.equal(frame.data.netlabels[0].state.Net, 'V3');
  // Contract 1: a native host pays no attribute read at all.
  assert.deepEqual(attrReads, [], 'the native path must not touch sch_PrimitiveAttribute');
});

test('sch.geometry derives net labels from Key==NET when the native namespace is absent', async (t) => {
  const { host, reads } = v4Host([
    attributeItem('attr-net', { Key: 'NET', Net: 'V3', X: 120, Y: -40 }),
  ]);
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true, JSON.stringify(frame.data.meta));
  assert.equal(frame.data.netlabels.length, 1);
  // The row keeps the host's own `getState_*` facts under `state`.
  assert.equal(frame.data.netlabels[0].primitiveId, 'attr-net');
  assert.equal(frame.data.netlabels[0].state.Key, 'NET');
  assert.equal(frame.data.netlabels[0].state.Net, 'V3');
  assert.equal(frame.data.netlabels[0].state.X, 120);
  assert.equal(frame.data.meta.reasons?.netlabels, undefined);
  assert.deepEqual(reads, ['getAll']);
  // The other nine sections are untouched by the derivation.
  assert.equal(frame.data.meta.available.components, true);
  assert.equal(frame.data.meta.available.wires, true);
  assert.equal(frame.data.meta.available.pins, true);
  assert.equal(frame.data.meta.available.texts, true);
});

test('sch.geometry reports a page with no NET attribute as a real empty net-label reading', async (t) => {
  const { host } = v4Host([
    attributeItem('attr-d', { Key: 'Designator', Value: 'R1' }),
  ]);
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true, JSON.stringify(frame.data.meta));
  assert.deepEqual(frame.data.netlabels, []);
  assert.equal(frame.data.meta.reasons?.netlabels, undefined);
});

test('sch.geometry excludes non-NET attributes without rewriting their state', async (t) => {
  const { host } = v4Host([
    attributeItem('attr-d', { Key: 'Designator', Value: 'R1', X: 1, Y: 2 }),
    attributeItem('attr-net', { Key: 'NET', Net: 'GND', X: 3, Y: 4 }),
    attributeItem('attr-v', { Key: 'Value', Value: '10k' }),
  ]);
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true);
  assert.deepEqual(frame.data.netlabels.map((row) => row.primitiveId), ['attr-net']);
  assert.equal(frame.data.netlabels[0].state.Key, 'NET');
  assert.equal(frame.data.netlabels[0].state.Net, 'GND');
});

// ---------------------------------------------------------------------------
// 696B3 — V4 writes a net label as `Key=='Name'` **under the wire** (measured
// 696B2: `evidence/696b2/09-after-netlabel-attributes.json`), so the derived
// `netlabels` section must project those rows too. The classification is
// deliberately narrow: a `Name` counts only when its parent is a real wire and
// its value equals that wire's own `Net`. Every part carries a `Name`
// attribute, so a looser rule would report parts as net labels.
// ---------------------------------------------------------------------------

test('696B3: sch.geometry projects both wire Name attributes as net labels', async (t) => {
  // The same wire carried the automatic `Name` (150,100) and the one
  // `createNetLabel` added (200,100): same Key and Value, different
  // primitiveId and coordinate. Both are net labels; neither may be dropped,
  // and each keeps its own identity and state.
  const { host } = v4Host([
    attributeItem('a05b2665340e38fb', {
      ParentPrimitiveId: '1013d1ad1213a103', Key: 'Name', Value: 'U14B2_NET', X: 150, Y: 100,
    }),
    attributeItem('a32771face41a23e', {
      ParentPrimitiveId: '1013d1ad1213a103', Key: 'Name', Value: 'U14B2_NET', X: 200, Y: 100,
    }),
    attributeItem('attr-net', { Key: 'NET', Net: 'GND', X: 3, Y: 4 }),
  ]);
  host.sch_PrimitiveWire = {
    getAll: async () => [primitive('1013d1ad1213a103', { getState_Net: () => 'U14B2_NET' })],
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true, JSON.stringify(frame.data.meta));
  assert.deepEqual(
    frame.data.netlabels.map((row) => row.primitiveId),
    ['a05b2665340e38fb', 'a32771face41a23e', 'attr-net'],
  );
  const [auto, added] = frame.data.netlabels;
  // The host's own facts are carried, not rewritten: a Name row still reads as
  // Key=='Name' with its Value, and its coordinates are its own.
  assert.equal(auto.state.Key, 'Name');
  assert.equal(auto.state.Value, 'U14B2_NET');
  assert.equal(auto.state.X, 150);
  assert.equal(auto.state.ParentPrimitiveId, '1013d1ad1213a103');
  assert.equal(added.state.Key, 'Name');
  assert.equal(added.state.Value, 'U14B2_NET');
  assert.equal(added.state.X, 200);
  // The NET derivation is unchanged beside it.
  assert.equal(frame.data.netlabels[2].state.Key, 'NET');
  assert.equal(frame.data.meta.reasons?.netlabels, undefined);
});

test('696B3: a Name that is not a wire-label is excluded, not rewritten', async (t) => {
  // Three shapes that are not this page's net labels: a part's own Name, a Name
  // whose value disagrees with its wire's net, and an empty Name.
  const { host } = v4Host([
    attributeItem('attr-part', {
      ParentPrimitiveId: 'comp-1', Key: 'Name', Value: 'U14B2_NET', X: 150, Y: 100,
    }),
    attributeItem('attr-mismatch', {
      ParentPrimitiveId: 'wire-1', Key: 'Name', Value: 'SOMETHING_ELSE', X: 200, Y: 100,
    }),
    attributeItem('attr-empty', {
      ParentPrimitiveId: 'wire-1', Key: 'Name', Value: '', X: 200, Y: 100,
    }),
    attributeItem('attr-real', {
      ParentPrimitiveId: 'wire-1', Key: 'Name', Value: 'V3', X: 300, Y: 100,
    }),
  ]);
  host.sch_PrimitiveWire = {
    getAll: async () => [primitive('wire-1', { getState_Net: () => 'V3' })],
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, true, JSON.stringify(frame.data.meta));
  assert.deepEqual(frame.data.netlabels.map((row) => row.primitiveId), ['attr-real']);
  assert.equal(frame.data.netlabels[0].state.Key, 'Name');
  assert.equal(frame.data.netlabels[0].state.Value, 'V3');
});

test('696B3: an unreadable Name value leaves the section unproven, not empty', async (t) => {
  // A row whose Value cannot be read cannot be classified; answering `[]` with
  // `available: true` would tell the empty-page proof the page has no net
  // labels, which is exactly what it must never be told on a guess.
  const { host } = v4Host([
    // `getState_Value` absent: this attribute cannot be judged.
    attributeItem('attr-broken', { ParentPrimitiveId: 'wire-1', Key: 'Name', X: 10, Y: 20 }),
  ]);
  host.sch_PrimitiveWire = {
    getAll: async () => [primitive('wire-1', { getState_Net: () => 'V3' })],
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /Value/);
});

test('696B3: a partially read wire dump leaves Name classification unproven', async (t) => {
  // `wires.reason` means some wire primitive could not be read, so the surviving
  // wires are not the whole list — and the missing one could be the `Name`'s
  // parent. Projecting the rows that happen to survive would turn "could not
  // read that wire" into "that parent is not a wire".
  const { host } = v4Host([
    attributeItem('attr-name', {
      ParentPrimitiveId: 'wire-1', Key: 'Name', Value: 'V3', X: 10, Y: 20,
    }),
  ]);
  const broken = primitive('wire-2', { getState_Net: () => 'OTHER' });
  Object.defineProperty(broken, 'getState_Line', {
    enumerable: true,
    configurable: true,
    get() {
      throw new Error('wire dump broke');
    },
  });
  host.sch_PrimitiveWire = {
    getAll: async () => [primitive('wire-1', { getState_Net: () => 'V3' }), broken],
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /wire dump/);
  assert.match(frame.data.meta.reasons.netlabels, /unknown, not empty/);
});

test('a throwing native net-label read is named and never papered over by attributes', async (t) => {
  const host = edaHost();
  host.sch_PrimitiveNetLabel = {
    getAll: async () => {
      throw new Error('native net label read broke');
    },
  };
  let attrReads = 0;
  host.sch_PrimitiveAttribute = {
    async getAll() {
      attrReads += 1;
      return [attributeItem('attr-net', { Key: 'NET', Net: 'V3' })];
    },
    async createNetLabel() {
      return primitive('label-x');
    },
  };
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /native net label read broke/);
  assert.equal(attrReads, 0, 'a broken native read must not be replaced by the attribute fallback');
});

test('a throwing attribute read leaves net labels unavailable with the reason', async (t) => {
  const { host } = v4Host(() => {
    throw new Error('attribute read broke');
  });
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /sch_PrimitiveAttribute\.getAll/);
  assert.match(frame.data.meta.reasons.netlabels, /attribute read broke/);
});

test('an attribute answer that is not an array is unknown, not empty', async (t) => {
  const { host } = v4Host({ items: [] });
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /instead of an array/);
});

test('one attribute whose Key cannot be read makes the whole section unavailable', async (t) => {
  // A missing accessor and a throwing one both mean "this attribute's Key is
  // unknown", so a NET row cannot be excluded by inspection — the section has
  // no honest answer and must not read as an empty page.
  const missing = attributeItem('attr-1', { Net: 'V3' });
  const throwing = {
    getState_PrimitiveId: () => 'attr-2',
    getState_Key: () => {
      throw new Error('Key getter broke');
    },
  };
  for (const broken of [missing, throwing]) {
    const { host } = v4Host([attributeItem('attr-net', { Key: 'NET', Net: 'V3' }), broken]);
    withEda(t, host);
    await connector.activate();

    const frame = await call(host, 'sch.geometry', {});
    assert.equal(frame.ok, true, JSON.stringify(frame));
    assert.equal(frame.data.meta.available.netlabels, false);
    assert.deepEqual(frame.data.netlabels, []);
    assert.match(frame.data.meta.reasons.netlabels, /Key/);
    connector.deactivate();
  }
});

test('a partially readable attribute dump is unavailable, never a partial net-label list', async (t) => {
  // `deepDump` records a disclosure error for a getter that throws. One good
  // NET row beside a broken one must not be returned as if it were the whole
  // page — the empty-page proof would accept that answer.
  const broken = { getState_PrimitiveId: () => 'attr-broken', getState_Key: () => 'NET' };
  Object.defineProperty(broken, 'getState_Net', {
    enumerable: true,
    configurable: true,
    get() {
      throw new Error('dump broke');
    },
  });
  const { host } = v4Host([
    attributeItem('attr-net', { Key: 'NET', Net: 'V3' }),
    broken,
  ]);
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /dump broke/);
});

test('a host with no attribute namespace at all leaves net labels unavailable', async (t) => {
  const host = edaHost();
  delete host.sch_PrimitiveNetLabel;
  delete host.sch_PrimitiveAttribute;
  withEda(t, host);
  await connector.activate();

  const frame = await call(host, 'sch.geometry', {});
  assert.equal(frame.ok, true, JSON.stringify(frame));
  assert.equal(frame.data.meta.available.netlabels, false);
  assert.deepEqual(frame.data.netlabels, []);
  assert.match(frame.data.meta.reasons.netlabels, /sch_PrimitiveAttribute/);
});
