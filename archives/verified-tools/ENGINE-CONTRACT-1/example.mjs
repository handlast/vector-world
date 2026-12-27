import assert from 'node:assert/strict';
import { resolve } from 'node:path';
const load = name => import(resolve('web/tw-buildings', name + '.mjs'));
const { planDistrict } = await load('city/district');
const { generateBuilding } = await load('city/grammar');
const { bakeSector } = await load('city/bake');
const { buildMemberAttributeSpans } = await load('research/vw-563/member_spans');
const { createColorSubrangeSession } = await load('research/vw-564/color_subrange');

const building = generateBuilding(planDistrict(11, 1).lots[0], 11);
const s = bakeSector(building.parts, { owner: building.id, keyColors: building.paletteColors });
const id = 'nw_01/gf/front/frameT0';
const original = s.geometry.attributes.aCol.array.slice();
const session = createColorSubrangeSession(s, building);
try {
  const span = buildMemberAttributeSpans(s).getSpan(id);
  const first = session.applyColor(id, 0x123456);
  assert(first.changed && first.offset === span.aColOffsetFloats);
  assert.equal(session.applyColor(id, 0x123456).uploadBytes, 0);
  assert(session.restoreMember(id).changed);
  assert.deepEqual(s.geometry.attributes.aCol.array, original);
  console.log(JSON.stringify({ id, indexStart: span.indexStart, vertices: span.vertexCount,
    plannedBytes: first.uploadBytes, colorMode: first.colorMode, repeatBytes: 0, restored: true }));
} finally {
  session.dispose();
  s.geometry.dispose();
}
