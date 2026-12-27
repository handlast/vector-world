// Run from the patched repository with --loader ./tools/vw138_three_loader.mjs
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3} from 'three';
const load = file => import(pathToFileURL(resolve(file)));
const {planDistrict} = await load('web/tw-buildings/city/district.mjs');
const {createHost} = await load('tools/host_port_shell/host.mjs');
const {bakeSector} = await load('web/tw-buildings/city/bake.mjs');
const seed = 11, lot = planDistrict(seed,1).lots[0];
const host = createHost(lot,seed,{mode:'fixed_floors_floor_h',groundH:8});
const r = host.current;
const part = r.building.parts.find(p => p.id.endsWith('/left/doorTransom'));
const view = host.preview(r,part,'left');
host.validate(view);
const {frame,anchors,outward,display} = view;
const local = frame.worldToLocal(outward.center);
const baked = bakeSector(display.parts,{owner:display.id,keyColors:display.paletteColors});
const material = new MeshBasicMaterial();
try {
  const n = new Vector3(...outward.normal);
  const origin = new Vector3(...outward.center).addScaledVector(n,0.001);
  const ray = new Raycaster(origin,n.negate(),0,0.002);
  const [hit] = ray.intersectObject(new Mesh(baked.geometry,material),false);
  const selected = baked.memberAt(hit);
  assert.equal(selected,part.id);
  assert.equal(r.building.parts[display.sourceIndices[display.selectedIndex]],part);
  console.log({seed,groundH:r.building.spec.groundH,selected,local,outward:outward.face,
    edges:anchors.edges.length,display:display.id,shellParts:display.shellParts.length});
} finally { material.dispose(); baked.geometry.dispose(); }
assert.deepEqual(host.rollback(view).parts,r.building.parts);
