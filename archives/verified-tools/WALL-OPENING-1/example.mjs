import { planDistrict } from './web/tw-buildings/city/district.mjs';
import { generateBuilding } from './web/tw-buildings/city/grammar.mjs';
import { bakeLayeredWall } from './web/tw-buildings/city/profile-opening/layeredWallOpening.mjs';

const seed = 11, count = 10, lotId = 'nw_01';
const lot = planDistrict(seed, count).lots.find(l => l.id === lotId);
const hostId = lotId + '/gf/back/wall0';
const member = generateBuilding(lot, seed).parts.find(p => p.id === hostId);
const edit = {
  source: { kind: 'city', seed, count, lotId, member },
  hostId, thickness: 0.02,
  openings: [{ id: 'w', u0: 1.5, u1: 2.5, v0: 1, v1: 2 }],
  inner: { role: 'wood', color: 0xbb895c },
  outer: { role: 'concrete', color: 0xb6b6b2 },
  core: { role: 'wood' },
};
for (const thickness of [0.02, 0.6]) {
  const wall = bakeLayeredWall({ ...edit, thickness });
  console.log(wall.hostId, thickness, wall.parts.length, wall.baked.tris(),
    wall.openingArea, wall.solidVolume, wall.sharedInterfaces.length);
  wall.baked.geometry.dispose();
}
