/**
 * 1223: page/snapshot contract for `sys.get_document_source`, `sch.readback`
 * and `pcb.readback`.
 *
 * The legacy shapes are pinned key-for-key and value-for-value first: a call
 * that passes none of the new optional parameters must return exactly what it
 * returned before. The new capabilities are then exercised only through
 * explicit opt-in parameters:
 *
 * - `sys.get_document_source` pages with `offset` (UTF-16 code units) and
 *   `maxChars`, and hashes the **whole** source with `withHash: true` so every
 *   page of one snapshot carries the same `sourceSha256`.
 * - `sch.readback` / `pcb.readback` filter components by designator (`refs`),
 *   page the filtered components (`offset`/`limit`), filter PCB primitives by
 *   `fields.Net` (`nets`, only with `includePrimitives`), and return a
 *   `snapshotHash` over the **pre-filter, pre-page** read.
 *
 * All offline against a fake `eda`; nothing here touches an editor or daemon.
 */

import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';

import { buildHandlers } from '../dist/esm/actions.mjs';

const sha256 = (text) => createHash('sha256').update(Buffer.from(text, 'utf8')).digest('hex');

// --------------------------------------------------------------------------
// sys.get_document_source fake host
// --------------------------------------------------------------------------

function sourceEda(source, { activeUuid = 'page-1' } = {}) {
  const calls = { read: 0 };
  const eda = {
    dmt_SelectControl: {
      getCurrentDocumentInfo: async () => ({
        uuid: activeUuid, documentType: 1, tabId: 't1',
      }),
    },
    dmt_Schematic: {
      getAllSchematicsInfo: async () => [{ uuid: 'sch-1', name: 'Schematic1' }],
      getAllSchematicPagesInfo: async () => [
        { uuid: 'page-1', name: 'P1', parentSchematicUuid: 'sch-1' },
      ],
    },
    dmt_Pcb: { getAllPcbsInfo: async () => [] },
    sys_FileManager: {
      getDocumentSource: async () => {
        calls.read += 1;
        return source;
      },
    },
  };
  return { eda, calls };
}

const sourceCall = (eda, params = {}) => buildHandlers(eda)['sys.get_document_source'](params);

// --------------------------------------------------------------------------
// readback fake host
// --------------------------------------------------------------------------

/** An editor object whose `getState_*` getters sit on the prototype. */
function primitive(state) {
  const proto = {};
  for (const [key, value] of Object.entries(state)) {
    proto[`getState_${key}`] = () => value;
  }
  return Object.create(proto);
}

const schPart = (id, designator, extra = {}) => primitive({
  PrimitiveId: id, Designator: designator, Name: 'Resistor', Footprint: 'R0402',
  Supplier: 'LCSC', SupplierId: 'C100', Manufacturer: 'M', X: 10, Y: 20,
  Rotation: 0, Net: 'TX', ...extra,
});

const pcbPart = (id, designator, extra = {}) => primitive({
  PrimitiveId: id, Designator: designator, Name: `Part-${designator}`,
  Footprint: 'SOP-16', Supplier: 'LCSC', SupplierId: 'C200', Manufacturer: 'M',
  X: 100, Y: 200, Rotation: 90, Layer: 1, ...extra,
});

const pad = (id, net) => primitive({ PrimitiveId: id, PadNumber: '1', Net: net, Layer: 1 });
const track = (id, net) => primitive({ PrimitiveId: id, Net: net, Layer: 2, Line: [0, 0, 10, 10] });
const via = (id, net) => primitive({ PrimitiveId: id, ...(net === undefined ? {} : { Net: net }), Layer: 3 });

/**
 * A host with both component namespaces and a settable focus. `primitives`
 * maps a PCB namespace to its item list; `schPrimitives` likewise for the
 * schematic primitive read.
 */
function fakeHost({
  focus = 'sch',
  schComponents = [],
  pcbComponents = [],
  pcbPrimitives = {},
  schPrimitives = {},
} = {}) {
  const calls = { schGetAll: 0, pcbGetAll: 0 };
  const active = focus === 'pcb'
    ? { uuid: 'pcb-1', documentType: 3, tabId: 't2' }
    : { uuid: 'page-1', documentType: 1, tabId: 't1' };
  const eda = {
    dmt_SelectControl: { getCurrentDocumentInfo: async () => active },
    dmt_Schematic: { getCurrentSchematicPageInfo: async () => ({ uuid: 'page-1', name: 'P1' }) },
    dmt_Pcb: { getCurrentPcbInfo: async () => ({ uuid: 'pcb-1', name: 'PCB1' }) },
    sch_PrimitiveComponent: {
      async getAll() { calls.schGetAll += 1; return schComponents; },
    },
    pcb_PrimitiveComponent: {
      async getAll() { calls.pcbGetAll += 1; return pcbComponents; },
    },
  };
  const namespaces = {
    pcb_PrimitivePad: pcbPrimitives.pad,
    pcb_PrimitiveLine: pcbPrimitives.line,
    pcb_PrimitiveVia: pcbPrimitives.via,
    sch_PrimitiveWire: schPrimitives.wire,
  };
  for (const [ns, items] of Object.entries(namespaces)) {
    if (items === undefined) continue;
    eda[ns] = { getAll: async () => items };
  }
  return { eda, calls };
}

const call = (eda, action, params = {}) => buildHandlers(eda)[action](params);

// --------------------------------------------------------------------------
// sys.get_document_source — legacy shape is frozen
// --------------------------------------------------------------------------

test('sys.get_document_source default calls keep the exact legacy keys and values', async () => {
  const text = 'LINE-1\nLINE-2\nLINE-3';
  const { eda } = sourceEda(text);
  const expectedKeys = [
    'source', 'uuid', 'name', 'type', 'chars', 'maxChars', 'truncated', 'data', 'headLines',
  ];
  const plain = await sourceCall(eda, {});
  assert.deepEqual(Object.keys(plain), expectedKeys);
  assert.equal(plain.data, text);
  assert.equal(plain.chars, text.length);
  assert.equal(plain.maxChars, 65536);
  assert.equal(plain.truncated, false);
  assert.equal(plain.headLines, 2);
  assert.equal(plain.uuid, 'page-1');
  assert.equal(plain.name, 'P1');

  const wide = await sourceCall(eda, { maxChars: 300000 });
  assert.deepEqual(Object.keys(wide), expectedKeys);
  assert.equal(wide.maxChars, 300000);

  const named = await sourceCall(eda, { uuid: 'page-1' });
  assert.deepEqual(Object.keys(named), expectedKeys);
  assert.equal(named.uuid, 'page-1');

  const explicitFalse = await sourceCall(eda, { withHash: false });
  assert.deepEqual(Object.keys(explicitFalse), expectedKeys);
  assert.equal('sourceSha256' in explicitFalse, false);
});

test('sys.get_document_source truncated legacy response keeps data/tail/note verbatim', async () => {
  const text = Array.from({ length: 200 }, (_, i) => `record-${i}`).join('\n');
  const { eda } = sourceEda(text);
  const cut = await sourceCall(eda, { maxChars: 256 });
  assert.deepEqual(Object.keys(cut).sort(), [
    'chars', 'data', 'headLines', 'maxChars', 'name', 'note', 'source', 'tail',
    'truncated', 'type', 'uuid',
  ]);
  assert.equal(cut.data, text.slice(0, 256));
  assert.equal(cut.tail, text.slice(-1024));
  assert.equal(cut.truncated, true);
  assert.equal(
    cut.note,
    'truncated to the first 256 characters; `tail` echoes the last 1024, so both '
      + 'ends of the stream are inspectable',
  );
});

// --------------------------------------------------------------------------
// sys.get_document_source — paging beyond the 4,000,000-char cap
// --------------------------------------------------------------------------

test('sys.get_document_source offset pages reconstruct a >4.1M-char source including the unreachable middle', async () => {
  const marker = 'MIDDLE-1223-MARKER';
  const source = `${'H'.repeat(16)}${'a'.repeat(4_050_000)}${marker}${'b'.repeat(100_000)}TAIL`;
  assert.ok(source.length > 4_100_000);
  const { eda } = sourceEda(source);
  const pageSize = 1_000_000;

  // Legacy max call cannot reach the marker: head stops at 4,000,000 and tail
  // only echoes the last 1024 characters.
  const legacy = await sourceCall(eda, { maxChars: 4_000_000 });
  assert.equal(legacy.data.length, 4_000_000);
  assert.equal(legacy.data.includes(marker), false);
  assert.equal(legacy.tail.includes(marker), false);

  let offset = 0;
  let rebuilt = '';
  const pages = [];
  for (;;) {
    const last = offset + pageSize >= source.length;
    const page = await sourceCall(eda, {
      maxChars: pageSize,
      offset,
      ...(offset === 0 || last ? { withHash: true } : {}),
    });
    assert.equal(page.offset, offset);
    assert.equal(page.totalChars, source.length);
    assert.equal(page.chars, source.length);
    // `data` is exactly the offset window — never spliced with `tail`.
    assert.equal(page.data, source.slice(offset, offset + pageSize));
    assert.equal(page.truncated, offset + pageSize < source.length);
    if (page.truncated) {
      assert.equal(page.nextOffset, offset + pageSize);
      assert.equal(page.tail, source.slice(-1024));
      assert.match(page.note, new RegExp(`\\[${offset}, ${offset + pageSize}\\)`));
    } else {
      assert.equal(page.nextOffset, null);
      assert.equal('tail' in page, false);
    }
    pages.push(page);
    rebuilt += page.data;
    if (page.nextOffset === null) break;
    offset = page.nextOffset;
  }
  assert.ok(pages.length >= 5, `expected several pages, got ${pages.length}`);
  assert.equal(rebuilt, source);
  assert.equal(rebuilt.includes(marker), true);
  // First and last page carry the same whole-source SHA-256 (node:crypto oracle).
  assert.equal(pages[0].sourceSha256, sha256(source));
  assert.equal(pages.at(-1).sourceSha256, sha256(source));
  assert.equal(pages[1].sourceSha256, undefined, 'withHash was not requested on this page');
});

test('sys.get_document_source offset/withHash validation and uuid guard', async () => {
  const text = '0123456789'.repeat(100);
  const { eda, calls } = sourceEda(text);
  for (const bad of [-1, 1.5, '3', null, Number.NaN, Infinity, text.length + 1]) {
    await assert.rejects(() => sourceCall(eda, { offset: bad }), (error) => {
      assert.equal(error.code, 'BAD_REQUEST');
      return true;
    }, `offset ${String(bad)} must be BAD_REQUEST`);
  }
  for (const bad of ['true', 1, null, {}]) {
    await assert.rejects(() => sourceCall(eda, { withHash: bad }), (error) => {
      assert.equal(error.code, 'BAD_REQUEST');
      return true;
    }, `withHash ${String(bad)} must be BAD_REQUEST`);
  }
  // offset === chars is the legal empty end page.
  const end = await sourceCall(eda, { offset: text.length });
  assert.equal(end.data, '');
  assert.equal(end.truncated, false);
  assert.equal(end.nextOffset, null);
  assert.equal(end.totalChars, text.length);
  assert.equal(end.offset, text.length);
  assert.equal('sourceSha256' in end, false);

  // Explicit offset: 0 selects the paged shape (offset/totalChars/nextOffset),
  // but only withHash: true adds sourceSha256.
  const zero = await sourceCall(eda, { offset: 0, maxChars: 256 });
  assert.equal(zero.offset, 0);
  assert.equal(zero.data, text.slice(0, 256));
  assert.equal(zero.truncated, true);
  assert.equal(zero.nextOffset, 256);
  assert.equal(zero.totalChars, text.length);
  assert.equal('sourceSha256' in zero, false);
  assert.match(zero.note, /\[0, 256\)/);

  const hashed = await sourceCall(eda, { maxChars: 256, withHash: true });
  assert.equal(hashed.offset, 0);
  assert.equal(hashed.data, text.slice(0, 256));
  assert.equal(hashed.sourceSha256, sha256(text));

  // The uuid guard keeps working on paged calls and never reads another page.
  const before = calls.read;
  await assert.rejects(
    () => sourceCall(eda, { offset: 2, uuid: 'page-2' }),
    (error) => {
      assert.equal(error.code, 'DOC_NOT_ACTIVE');
      assert.equal(error.detail.uuid, 'page-2');
      assert.equal(error.detail.activeUuid, 'page-1');
      return true;
    },
  );
  assert.equal(calls.read, before, 'the wrong document was never read');
});

test('sys.get_document_source sourceSha256 matches node:crypto for empty/ASCII/known/CJK+emoji/>1MB', async () => {
  const ascii = 'The quick brown fox jumps over the lazy dog. 0123456789\n';
  let seed = 0x1234abcd;
  const chunks = [];
  for (let i = 0; i < 450_000; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const pick = seed % 4;
    if (pick === 0) chunks.push(String.fromCharCode(0x20 + ((seed >>> 8) % 95)));
    else if (pick === 1) chunks.push(String.fromCharCode(0x4e00 + ((seed >>> 8) % 0x100)));
    else if (pick === 2) chunks.push('😀');
    else chunks.push('abcXYZ');
  }
  const big = chunks.join('');
  assert.ok(big.length > 1_000_000, `expected >1MB, got ${big.length}`);
  const known = 'abc';
  const vectors = ['', ascii, 'abc', '中文与 emoji 😀𠮷 代理对', big];
  for (const text of vectors) {
    const { eda } = sourceEda(text);
    const data = await sourceCall(eda, { withHash: true, maxChars: 4_000_000 });
    assert.equal(data.sourceSha256, sha256(text), `hash mismatch on input of length ${text.length}`);
    assert.match(data.sourceSha256, /^[0-9a-f]{64}$/);
  }
  const { eda } = sourceEda(known);
  const vector = await sourceCall(eda, { withHash: true });
  assert.equal(vector.sourceSha256, 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
});

// --------------------------------------------------------------------------
// readback — legacy shape is frozen
// --------------------------------------------------------------------------

test('sch.readback / pcb.readback default calls keep the exact legacy shape and keys', async () => {
  const sch = fakeHost({
    focus: 'sch',
    schComponents: [schPart('s1', 'R1'), schPart('s2', 'R2')],
    pcbComponents: [pcbPart('c1', 'U1')],
  });
  const schData = await call(sch.eda, 'sch.readback', {});
  assert.deepEqual(Object.keys(schData).sort(), ['componentCount', 'components', 'kind', 'primitives']);
  assert.equal(schData.kind, 'sch');
  assert.equal(schData.componentCount, 2);
  assert.equal(schData.components.length, 2);
  assert.deepEqual(schData.primitives, []);
  assert.deepEqual(Object.keys(schData.components[0]), [
    'primitiveId', 'designator', 'name', 'footprint', 'supplier', 'supplierId',
    'manufacturer', 'x', 'y', 'rotation', 'net', 'value', 'mpn', 'valueSource',
    'mpnSource', 'fields',
  ]);
  const schFalse = await call(sch.eda, 'sch.readback', { withHash: false });
  assert.deepEqual(Object.keys(schFalse).sort(), ['componentCount', 'components', 'kind', 'primitives']);

  const pcb = fakeHost({
    focus: 'pcb',
    pcbComponents: [pcbPart('c1', 'U1'), pcbPart('c2', 'U2')],
    pcbPrimitives: { pad: [pad('p1', 'GND')], line: [track('l1', 'TX')], via: [via('v1', 'TX')] },
  });
  const pcbData = await call(pcb.eda, 'pcb.readback', {});
  assert.deepEqual(Object.keys(pcbData).sort(), ['componentCount', 'components', 'kind', 'primitives']);
  assert.equal(pcbData.kind, 'pcb');
  assert.equal(pcbData.componentCount, 2);
  assert.deepEqual(pcbData.primitives, []);
  assert.equal('value' in pcbData.components[0], false);

  const withPrims = await call(pcb.eda, 'pcb.readback', { includePrimitives: true });
  assert.deepEqual(Object.keys(withPrims).sort(), ['componentCount', 'components', 'kind', 'primitives']);
  assert.equal(withPrims.primitives[0].__meta.returned, 3);
  assert.equal(withPrims.primitives.length, 4);
});

// --------------------------------------------------------------------------
// readback — refs, paging, snapshotHash
// --------------------------------------------------------------------------

test('refs filters components by exact designator, in host order, with paging and stable snapshotHash', async () => {
  const parts = ['R1', 'R2', 'C1', 'R3', 'R4', 'C2', 'R5'];
  const makeEda = (extra = {}) => fakeHost({
    focus: 'sch',
    schComponents: parts.map((d, i) => schPart(`s${i + 1}`, d, extra[d] ?? {})),
  });
  const { eda } = makeEda();

  const filtered = await call(eda, 'sch.readback', { refs: ['R4', 'R1', 'R4', 'C2'] });
  assert.deepEqual(filtered.components.map((row) => row.designator), ['R1', 'R4', 'C2']);
  assert.equal(filtered.componentCount, 3);
  assert.equal(filtered.totalComponents, 3);
  assert.equal(filtered.offset, 0);
  assert.equal(filtered.nextOffset, null);
  assert.match(filtered.snapshotHash, /^[0-9a-f]{64}$/);

  // The hash covers the whole pre-filter read: the unfiltered call's full
  // components array is the oracle for the same snapshot.
  const full = await call(eda, 'sch.readback', {});
  const expectedHash = sha256(JSON.stringify({ kind: 'sch', components: full.components }));
  assert.equal(filtered.snapshotHash, expectedHash);

  const collected = [];
  let offset = 0;
  const hashes = new Set();
  for (;;) {
    const page = await call(eda, 'sch.readback', {
      refs: ['R1', 'R2', 'R3', 'R4', 'R5', 'C1', 'C2'],
      offset,
      limit: 3,
    });
    assert.equal(page.totalComponents, 7);
    assert.equal(page.offset, offset);
    assert.equal(page.componentCount, page.components.length);
    hashes.add(page.snapshotHash);
    collected.push(...page.components.map((row) => row.designator));
    if (page.nextOffset === null) break;
    assert.equal(page.nextOffset, offset + page.components.length);
    offset = page.nextOffset;
  }
  assert.deepEqual(collected, parts);
  assert.equal(hashes.size, 1, 'every page of one unchanged read must share snapshotHash');
  assert.equal([...hashes][0], expectedHash);

  // Past the end: legal empty page.
  const beyond = await call(eda, 'sch.readback', { offset: 99, limit: 2 });
  assert.deepEqual(beyond.components, []);
  assert.equal(beyond.componentCount, 0);
  assert.equal(beyond.totalComponents, 7);
  assert.equal(beyond.offset, 99);
  assert.equal(beyond.nextOffset, null);

  // A single changed field changes snapshotHash.
  const changed = makeEda({ R4: { X: 999 } });
  const after = await call(changed.eda, 'sch.readback', { limit: 2 });
  assert.notEqual(after.snapshotHash, expectedHash);
});

test('readback validates refs/nets/offset/limit/withHash/uuid and fails closed', async () => {
  const { eda, calls } = fakeHost({
    focus: 'sch',
    schComponents: [schPart('s1', 'R1')],
    pcbComponents: [pcbPart('c1', 'U1')],
    pcbPrimitives: { pad: [pad('p1', 'GND')], line: [track('l1', 'TX')], via: [via('v1', 'TX')] },
  });
  const badRequests = [
    ['sch.readback', { refs: 'R1' }],
    ['sch.readback', { refs: ['R1', ''] }],
    ['sch.readback', { refs: ['R1', 3] }],
    ['sch.readback', { refs: Array.from({ length: 1001 }, (_, i) => `R${i}`) }],
    ['sch.readback', { offset: -1 }],
    ['sch.readback', { offset: 1.2 }],
    ['sch.readback', { offset: '0' }],
    ['sch.readback', { limit: 0 }],
    ['sch.readback', { limit: 5001 }],
    ['sch.readback', { limit: 1.5 }],
    ['sch.readback', { limit: '2' }],
    ['sch.readback', { withHash: 'yes' }],
    ['sch.readback', { withHash: 1 }],
    ['sch.readback', { uuid: '' }],
    ['sch.readback', { uuid: 7 }],
    // nets is refused on a schematic read and without primitives on a PCB.
    ['sch.readback', { nets: ['TX'] }],
    ['sch.readback', { nets: ['TX'], includePrimitives: true }],
    ['pcb.readback', { nets: ['TX'] }],
    ['pcb.readback', { nets: ['TX'], includePrimitives: false }],
    ['pcb.readback', { nets: 'TX', includePrimitives: false }],
  ];
  for (const [action, params] of badRequests) {
    await assert.rejects(() => call(eda, action, params), (error) => {
      assert.equal(error.code, 'BAD_REQUEST', `${action} ${JSON.stringify(params)}`);
      return true;
    });
  }
  // None of the rejected requests read a namespace.
  assert.equal(calls.schGetAll, 0);
  assert.equal(calls.pcbGetAll, 0);

  // Non-active uuid is refused before any read.
  await assert.rejects(
    () => call(eda, 'sch.readback', { uuid: 'page-2', limit: 1 }),
    (error) => {
      assert.equal(error.code, 'DOC_NOT_ACTIVE');
      assert.equal(error.detail.uuid, 'page-2');
      assert.equal(error.detail.activeUuid, 'page-1');
      return true;
    },
  );
  assert.equal(calls.schGetAll, 0, 'a wrong uuid must never read the focused page');

  // Matching uuid is allowed; uuid alone keeps the legacy shape.
  const ok = await call(eda, 'sch.readback', { uuid: 'page-1' });
  assert.equal(calls.schGetAll, 1);
  assert.deepEqual(Object.keys(ok).sort(), ['componentCount', 'components', 'kind', 'primitives']);
});

test('pcb.readback nets filters primitives by fields.Net only with includePrimitives', async () => {
  const { eda, calls } = fakeHost({
    focus: 'pcb',
    pcbComponents: [pcbPart('c1', 'U1'), pcbPart('c2', 'U2'), pcbPart('c3', 'U3')],
    pcbPrimitives: {
      pad: [pad('p1', 'GND'), pad('p2', 'TX'), pad('p3', 'TX')],
      line: [track('l1', 'TX'), track('l2', 'GND')],
      via: [via('v1', 'TX'), via('v2')],
    },
  });
  const result = await call(eda, 'pcb.readback', {
    includePrimitives: true,
    nets: ['TX', 'TX'],
    offset: 1,
    limit: 1,
  });
  assert.equal(calls.pcbGetAll, 1);
  // Components are paged over the unfiltered list (nets never filters components).
  assert.deepEqual(result.components.map((row) => row.designator), ['U2']);
  assert.equal(result.componentCount, 1);
  assert.equal(result.totalComponents, 3);
  assert.equal(result.offset, 1);
  assert.equal(result.nextOffset, 2);
  assert.equal(result.primitives[0].__meta.returned, 7, '__meta keeps the pre-filter host count');
  const rows = result.primitives.slice(1);
  assert.deepEqual(rows.map((row) => row.primitiveId), ['p2', 'p3', 'l1', 'v1']);
  for (const row of rows) assert.equal(row.fields.Net, 'TX');
  assert.equal(rows.some((row) => row.primitiveId === 'v2'), false, 'a row without Net never matches');
  assert.equal(rows.some((row) => row.primitiveId === 'p1' || row.primitiveId === 'l2'), false);

  // snapshotHash is over the whole unfiltered/unpaged read including primitives:
  // the legacy includePrimitives call is the oracle.
  const full = await call(eda, 'pcb.readback', { includePrimitives: true });
  const expected = sha256(JSON.stringify({
    kind: 'pcb', components: full.components, primitives: full.primitives,
  }));
  assert.equal(result.snapshotHash, expected);

  const page2 = await call(eda, 'pcb.readback', {
    includePrimitives: true, nets: ['TX'], offset: 2, limit: 1,
  });
  assert.equal(page2.snapshotHash, expected, 'pages share snapshotHash even when filtered');

  // nets: [] is a valid explicit filter matching no primitive row; __meta stays.
  const none = await call(eda, 'pcb.readback', { includePrimitives: true, nets: [] });
  assert.equal(none.primitives.length, 1);
  assert.match(Object.keys(none.primitives[0])[0], /__meta/);
  assert.equal(none.primitives[0].__meta.returned, 7);

  // A changed primitive changes the hash (v2 now carries a Net the original lacked).
  const altered = fakeHost({
    focus: 'pcb',
    pcbComponents: [pcbPart('c1', 'U1'), pcbPart('c2', 'U2'), pcbPart('c3', 'U3')],
    pcbPrimitives: {
      pad: [pad('p1', 'GND'), pad('p2', 'TX'), pad('p3', 'TX')],
      line: [track('l1', 'TX'), track('l2', 'GND')],
      via: [via('v1', 'TX'), via('v2', 'TX')],
    },
  });
  const changed = await call(altered.eda, 'pcb.readback', { limit: 1 });
  assert.match(changed.snapshotHash, /^[0-9a-f]{64}$/);
  assert.notEqual(changed.snapshotHash, expected);
});

test('readback unreadable still counts whole-read failures on a paged call', async () => {
  const { eda } = fakeHost({
    focus: 'sch',
    schComponents: [schPart('s1', 'R1'), null, schPart('s2', 'R2'), schPart('s3', 'R3')],
  });
  const legacy = await call(eda, 'sch.readback', {});
  assert.equal(legacy.componentCount, 3);
  assert.equal(legacy.unreadable, 1);
  assert.match(legacy.reason, /null/);
  const paged = await call(eda, 'sch.readback', { offset: 1, limit: 1 });
  assert.deepEqual(paged.components.map((row) => row.designator), ['R2']);
  assert.equal(paged.componentCount, 1);
  assert.equal(paged.totalComponents, 3);
  assert.equal(paged.unreadable, legacy.unreadable);
  assert.equal(paged.reason, legacy.reason);
});
