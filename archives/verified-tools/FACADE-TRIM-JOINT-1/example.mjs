// Run from the patched repository root. The example itself can stay outside.
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
const local = path => import(pathToFileURL(resolve(path)));
const { planDistrict } = await local('web/tw-buildings/city/district.mjs');
const { generateBuilding } = await local('web/tw-buildings/city/grammar.mjs');
const { bakeSector } = await local('web/tw-buildings/city/bake.mjs');
const { applyFacadeTrim } = await local('research/vw_art_batch_d/facadeTrimJoint.mjs');

for (const seed of [11,17]) {
  const lots = planDistrict(seed,30,'terrace').lots;
  for (const lot of lots.filter(l => ['office','shopfront'].includes(l.archetype)).slice(0,3)) {
    const src = generateBuilding(lot,seed);
    const apply = (host,changes) => applyFacadeTrim(host, {
      version:1, seed, count:30, lotId:lot.id, ...changes,
    });
    const arc = {face:'front', innerRadiusM:1.2, outerRadiusM:1.45, centerY:3.2};
    const trim = {faces:['back'], depthM:.08, includeMullion:true};
    const a = apply(src,{trim,arc});
    const b = apply(a,{back:{recipe:'solid_all'}});
    const restored = apply(b,{back:{recipe:'checker'}});
    assert.deepEqual(restored,a);
    assert.deepEqual(apply(restored,{trim:{mode:'remove'},arc:{mode:'remove'}}),src);
    const rows = [src,a,b,restored].map(host => {
      const sector = bakeSector(host.parts,{keyColors:host.paletteColors,owner:host.id});
      try {
        const panes = new Set(host.parts.filter(p => /\/back\/win\d+$/.test(p.id) && p.role==='glass').map(p=>p.id));
        const actual = host.parts.filter(p => /\/trim_std\/(sill|head|vmul)$/.test(p.id));
        assert.ok(actual.every(p => panes.has(p.id.split('/trim_std/')[0])));
        assert.equal(actual.length,host===src ? 0 : 3*panes.size);
        return [panes.size,actual.length,sector.geometry.index.count/3];
      } finally { sector.geometry.dispose(); }
    });
    console.log(seed,lot.id,src.spec.variant,'[back windows, trim, triangles]',JSON.stringify(rows));
  }
}
