import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
const from=f=>import(resolve(f+'.mjs'));
const {buildManualPartFromSpec:build,ManualPartTransactionPort:Board}=await from('research/vw_636/manualPartTransaction');
const {deriveCreativeParts:derive,bakeCreativeParts:bake}=await from('tools/creative_corner/creative_material_consumer');
const {derivePanelFamily:raw}=await from('tools/creative_corner/material_panel_family');
const {MATERIAL_CONSTRUCTION_PRESETS:catalog}=await from('tools/creative_corner/framed_panel_family');
const {stableSubpartSeed:seed,resolvePartLocalFrame:frame,decodeSurfaceMode:decode,encodeSurfaceMode:encode}=await from('web/tw-buildings/city/material_local');
const spec=(role='tile',opts={})=>({id:'corner/'+role,origin:[0,0],baseY:.18,widthM:2.43,height:1.65,depthM:.14,yawRad:0,role,color:0xb08b68,construction:role==='tile'?'runningBond':'slats',...opts});
const near=(x,y,e=1e-6)=>assert.ok(Math.abs(x-y)<e,x+' vs '+y);
const check=(p,fn,opts)=>{const b=bake([p],opts);try{fn(b,b.geometry.attributes)}finally{b.geometry.dispose()}};
const vec=(a,i)=>[a.getX(i),a.getY(i),a.getZ(i)];
const dot=(a,b)=>a.reduce((r,n,i)=>r+n*b[i],0);
for(const grainAxis of ['x','y'])for(const uvAnchorMode of ['world','local']){
 const part=build(spec('wood',{grainAxis,uvAnchorMode,yawRad:.59,tiltRad:-.42,construction:'solid',origin:[1.25,-1.1]}));
 const F=frame(part),dir=grainAxis==='x'?F.Lx:F.Ly;
 test('JP fiber normal + UV derivative '+grainAxis+' '+uvAnchorMode,()=>check(part,(b,a)=>{
  for(let i=0;i<24;i++){
   const d=decode(a.aSem.getW(i));assert.equal(d.worldAnchor,uvAnchorMode==='world');
   assert.equal(d.isEndGrain,Math.abs(dot(dir,vec(a.normal,i)))>.9999);
   if(uvAnchorMode==='world'&&!d.isEndGrain)near(a.aUv.getX(i),dot(dir,vec(a.position,i)));
  }
  const j=grainAxis==='x'?5:7;
  near(a.aUv.getX(j)-a.aUv.getX(4),grainAxis==='x'?part.meta.widthM:part.meta.height);
  near(a.aUv.getY(j)-a.aUv.getY(4),0)
 }));
 test('JN arbitrary room data never rewritten '+grainAxis+' '+uvAnchorMode,()=>check({...part,room:19},(b,a)=>{
  for(let i=0;i<24;i++)assert.equal(a.aSem.getW(i),19)
 }));
}
for(const role of ['metal','concrete','glass','tile'])test('JN end flag forbidden for '+role,()=>{
 assert.equal(decode(encode({role,isEndGrain:true})).isEndGrain,false);
 check(build(spec(role,{construction:'solid',uvAnchorMode:'world',grainAxis:'y'})),(b,a)=>{
  for(let i=0;i<24;i++)assert.equal(decode(a.aSem.getW(i)).isEndGrain,false)
 })
});
for(const role of ['wood','tile'])test('JP real move and ordinary undo restore geometry '+role,()=>{
 const board=new Board('corner');const rec=board.create(spec(role),{expectedRevision:0});
 check(rec.part,(a,x)=>{
  const moved=board.move(rec.id,{dxM:.23,dzM:-.31},{expectedRevision:board.revision,expectedVersion:rec.version});
  check(moved.part,(b,y)=>{for(const k of ['aSem','aUv'])assert.deepEqual(y[k].array,x[k].array);assert.notDeepEqual(y.position.array,x.position.array)});
  board.undo({expectedRevision:board.revision,expectedHead:board.historyHead});
  check(board.get(rec.id).part,(b,y)=>{for(const k of Object.keys(x))assert.deepEqual(y[k].array,x[k].array)});
 })
});
