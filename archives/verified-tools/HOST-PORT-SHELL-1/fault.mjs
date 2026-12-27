// Test-only module hook, confined to this Node process. Corrupt the first
// display copy and then the first rollback copy. Never change source files.
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const url = path => pathToFileURL(resolve(path)).href;
let loaded=0;
registerHooks({
  resolve(s,c,next) {
    return s === 'three' ? {url:url('web/vendor/three/build/three.module.min.js'),shortCircuit:true}:next(s,c);
  },
  load(u,c,next) {
    const result=next(u,c);
    if(u!==url('web/tw-buildings/city/profile-opening/coreShellAdapter.mjs')) return result;
    const source='let displayFault=true, undoFault=true;\n'+String(result.source)
      .replace('  return {\n    verified: false,',`
  if (displayFault) { displayFault=false; previewParts[0].origin[0]+=500; }
  return {
    verified: false,`)
      .replace('rollback: () => originalParts.map', 'rollback: () => undoFault ? (undoFault=false,originalParts.slice(1)) : originalParts.map');
    assert.ok(source.includes('displayFault=false') && source.includes('undoFault=false'));
    loaded++;
    return {...result,source};
  }
});
const {createHost}=await import(url('tools/host_port_shell/host.mjs'));
const {planDistrict}=await import(url('web/tw-buildings/city/district.mjs'));
const h=createHost(planDistrict(11,1).lots[0],11,{mode:'fixed_floors_floor_h',groundH:8});
const r=h.current;
const before=structuredClone(r.building);
const member=r.building.parts.find(p=>p.id.endsWith('/front/lintel'));
assert.equal(loaded,1);
assert.throws(()=>h.preview(r,member),/display binding mismatch/);
assert.deepEqual(r.building,before);
const view=h.preview(r,member);
assert.throws(()=>h.rollback(view),/rollback mismatch/);
assert.equal(h.validate(view),true);
assert.deepEqual(h.rollback(view).parts,before.parts);
assert.equal(h.current,r);
assert.deepEqual(r.building,before);
console.log('Rejected shifted display copy and missing rollback member. Retry succeeded. Original 605 building unchanged.');
