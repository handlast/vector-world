// Run from a patched checkout. Only mutate copies inside a new temp directory.
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const dir=fs.mkdtempSync(join(tmpdir(),'pcs-fault-'));
const load = p=>import(pathToFileURL(join(dir,p)));
for (const path of ['research/preview','tools','web/tw-buildings','web/vendor/three/build','engine/data/interiors']) {
  fs.cpSync(resolve(path),join(dir,path),{recursive:true});
}
const {createPreview,plannedRecipe,saveRecipe,readRoom,ALLOWED_REPO_ROOMS}=await load('research/preview/preview.mjs');
const {loadRoomJsonFromRepo}=await load('research/preview/vw572_room_adapter/node_loader.mjs');
const {activeBuffers}=await load('research/preview/buffers.mjs');
const {bakeSector}=await load('web/tw-buildings/city/bake.mjs');
const {validateCaptureTriple,validateCaptureReceipt}=await load('research/preview/vw575_capture_handoff/capture_handoff.mjs');
let count=0;
function fault(name,fn) {fn();console.log('REJECT',++count,name);}
const [rel,other]=ALLOWED_REPO_ROOMS;
const room=join(dir,rel), bytes=fs.readFileSync(room);
assert.equal(readRoom(rel).ok,true);
fault('wrong root',()=>assert.equal(loadRoomJsonFromRepo(dir+'-copy',rel).code,'FOREIGN_ROOT'));
fault('room bytes changed under the exact path',()=>{
  fs.writeFileSync(room,JSON.stringify({...JSON.parse(bytes),is_surveyed_interior:true}));
  assert.equal(readRoom(rel).code,'ROOM_BYTES_MISMATCH');
});
fault('swapped room identity',()=>{
  fs.copyFileSync(join(dir,other),room);
  assert.equal(readRoom(rel).code,'ROOM_BYTES_MISMATCH');
});
fault('symlink to identical bytes',()=>{
  fs.renameSync(room,room+'.copy');
  fs.writeFileSync(room+'.copy',bytes);
  fs.symlinkSync(room+'.copy',room);
  assert.equal(readRoom(rel).code,'PATH_ESCAPE');
});
const session=createPreview(),saved=plannedRecipe(11,2);
const file=join(dir,'data.json');
fs.writeFileSync(file,saved.json);
const {bridge:b}=session.load(fs.readFileSync(file,'utf8'));
const [id]=b.buildingIds;
const host=b.getHost(id), record=host.current;
const key=b.getMemberKey(id,b.listMembers(id)[0]);
const second=createPreview(),different=second.load(plannedRecipe(11,2,1).json).bridge;
fault('other building and foreign current record',()=>{
  assert.equal(different.lookupMemberByKey(key).ok,false);
  const part=record.building.parts.find(p=>p.id.endsWith('/left/doorTransom'));
  const view=host.preview(record,part);
  assert.throws(()=>different.consumeDisplay(view));
  host.rollback(view);
});
fault('substitute serialized key and record',()=>{
  assert.equal(b.lookupMemberByKey(JSON.parse(JSON.stringify(key))).ok,false);
  assert.equal(saveRecipe({...saved.recipe,record}).ok,false);
});
const {building}=record;
for (const [name,mutate] of [
  ['shift tier-local range',x=>x.ranges.find(r=>r.tier==='detail').start+=3],
  ['wrong memberAt',x=>x.memberAt=()=>null],
  ['replace active vertex',x=>x.geometry.index.array[0]=x.geometry.index.array.at(-1)],
  ['invalid semantic',x=>x.geometry.attributes.aSem.array[0]=999],
  ['truncated draw',x=>x.geometry.drawRange.count-=3],
]) fault(name,()=>{
  const baked=bakeSector(building.parts,{owner:id,keyColors:building.paletteColors});
  try { activeBuffers(baked); mutate(baked); assert.throws(()=>activeBuffers(baked)); }
  finally { baked.geometry.dispose(); }
});
const req=session.requestCapture('A1');
const a1={...req,pngPath:join(dir,'a1'),rendererString:'ANGLE GPU'};
const bshot={...a1,pngPath:join(dir,'b'),stage:'B'};
const a2={...a1,pngPath:join(dir,'a2'),stage:'A2'};
for (const [stage,input] of [['B',{b:{...bshot,seed:17}}],['A2',{a2:{...a2,cameraPos:[0,0,0]}}]]) {
  fault(stage+' metadata',()=>{
    const r=validateCaptureTriple({a1,b:bshot,a2,...input});
    assert.equal(r.stage,stage);
    assert.equal(r.code,'CONTEXT_MISMATCH');
  });
}
for (const [i,r] of [a1,bshot,a2].entries()) fault('invalid PNG '+(25+i)+' B',()=>{
  const header=Buffer.alloc(25+i);
  Buffer.from('89504e470d0a1a0a','hex').copy(header);
  header.writeUInt32BE(1280,16); header.writeUInt32BE(720,20);
  fs.writeFileSync(r.pngPath,header);
  assert.equal(validateCaptureReceipt(r).status,'REJECTED');
});
fault('changed dependency while imported',()=>{
  fs.appendFileSync(join(dir,'web/tw-buildings/finish/rng.mjs'),'\n');
  assert.equal(session.load(saved.json).code,'SOURCE_UNAVAILABLE');
});
assert.equal(b.lookupMemberByKey(key).ok,true);
const original=b.readBuffers(id);
console.log('pre-failure generation intact',createHash('sha256').update(original.arrays.color).digest('hex'));
session.dispose();second.dispose();
console.log('faults detected',count);
