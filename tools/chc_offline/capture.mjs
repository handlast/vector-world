// Read the same macro + detail geometry buffers used by the city block baker.
import {createHash} from 'node:crypto';
import * as T from 'three';
import {planDistrict} from '../../web/tw-buildings/city/district.mjs';
import {generateBuilding} from '../../web/tw-buildings/city/grammar.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';

const seed = 11;
const lot = planDistrict(seed, 1).lots[0];
const building = generateBuilding(lot, seed);
const {geometry, ranges, lists, memberAt} = bakeSector(building.parts, {
  keyColors: building.paletteColors, owner: lot.id
});
const pos = geometry.attributes.position;
const indices = geometry.index.array;
const digest = array => createHash('sha256').update(array).digest('hex');
const bounds = new T.Box3().setFromBufferAttribute(pos);
const rows = ranges.map(({id, tier, start, end}) => {
  const base = tier === 'macro' ? 0 : lists.macro.length;
  const box = new T.Box3();
  for (let j = base + start; j < base + end; j++) {
    box.expandByPoint(new T.Vector3().fromBufferAttribute(pos, indices[j]));
  }
  if (box.isEmpty() || (end - start) % 3) throw Error('bad member ' + id);
  return {id, tier, start: base + start, end: base + end,
          lo: box.min.toArray(), hi: box.max.toArray()};
}).sort((a, b) => a.start - b.start);

let cursor = 0;
for (const r of rows) {
  if (cursor !== r.start || memberAt({faceIndex: cursor / 3}) !== r.id)
    throw Error('range mismatch ' + r.id);
  cursor = r.end;
}
if (cursor !== indices.length || cursor !== geometry.drawRange.count ||
    geometry.drawRange.start !== 0 || new Set(rows.map(r => r.id)).size !== rows.length ||
    rows.length !== building.parts.length) throw Error('incomplete batch');

// Independent sparse two-sided CPU triangle witnesses. No cache or box decisions.
const size = bounds.getSize(new T.Vector3());
const center = bounds.getCenter(new T.Vector3());
const eye = [center.x, center.y, bounds.max.z + 10];
const half = [size.x * 0.38, size.y * 0.42];
const near = 1, far = size.z + 20;
const mesh = new T.Mesh(geometry, new T.MeshBasicMaterial({side: T.DoubleSide}));
const samples = [], width = 32, height = 24;
for (let y = 0; y < height; y++) {
  for (let x = 0; x < width; x++) {
    const origin = new T.Vector3(eye[0] + ((2*x+1)/width-1)*half[0],
                                 eye[1] + ((2*y+1)/height-1)*half[1], eye[2]);
    const ray = new T.Raycaster(origin, new T.Vector3(0, 0, -1), near, far);
    const hit = ray.intersectObject(mesh, false)[0];
    samples.push(hit ? [memberAt(hit), hit.faceIndex, hit.distance] : null);
  }
}
console.log(JSON.stringify({seed, owner: lot.id, positionsSHA256: digest(pos.array),
  indicesSHA256: digest(indices), triangles: cursor / 3, rows,
  view: {eye, half, near, far}, width, height, samples}));
