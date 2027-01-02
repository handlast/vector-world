import test from 'node:test';import assert from 'node:assert/strict';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {previewWindowSash} from './window_sash.mjs';
import {previewWindowSlider} from './window_slider.mjs';
import {previewFloorShaft} from './floor_shaft.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const D='corner/deck',S='corner/stairs',F='corner/front',R='corner/rear',L='corner/left',Q='corner/right',ids=[F,R,L,Q],shaft={x0:-1.38,x1:1.79,z0:-1.1,z1:-.1},slider={moving:'right',inside:1,fraction:0},sash={hinge:'left',outward:-1,angleDeg:0};
const opts=(b,id)=>({expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(id).version}),bake=b=>bakeCreativeParts(b.list().map(r=>r.part)),state=b=>JSON.stringify([b.list(),b.revision,b.historyHead,b.historyDepth]),buf=g=>[...Object.values(g.geometry.attributes).map(a=>a.array),g.geometry.index.array],reject=(b,f)=>{const s=state(b);assert.throws(f);assert.equal(state(b),s)};
function make(mode='fitted'){
 const b=new Board('corner');b.create({id:D,role:'wood',widthM:3.92,depthM:3,height:.12,baseY:2.53,origin:[0,0],yawRad:Math.PI/2,construction:'floorPlanks',floorShaft:shaft});
 const wall=(id,origin,width,yaw,openings=[])=>b.create({id,role:'wood',widthM:width,depthM:.24,height:2.35,baseY:.18,origin,yawRad:yaw,construction:'logWall',...(mode?{logJoint:mode}:{}),...(openings.length?{openings}:{})});
 wall(F,[0,2.12],3,0,[{id:'entry',kind:'door',u0:1.3,u1:2.3,v0:0,v1:2.05,frameStyle:'none'},{id:'win',kind:'window',u0:.13,u1:1.18,v0:.10,v1:1.30,frameStyle:'glazed',frameRole:'wood',slider}]);
 wall(R,[0,-2.12],3,0,[{id:'rearwin',kind:'window',u0:.85,u1:2.15,v0:.15,v1:1.30,frameStyle:'glazed',frameRole:'wood',sash}]);
 wall(L,[-1.66,0],4.16,Math.PI/2);wall(Q,[1.66,0],4.16,Math.PI/2);
 b.create({id:S,role:'wood',construction:'stair',widthM:3.32,depthM:1.72,height:2.47,baseY:.18,origin:[-.15,-.28],yawRad:Math.PI/2,stair:{upperId:D,story:true,turn:'u',hand:1}});return b
}
const set=(b,id,m)=>b.previewControlledEdit(id,{...opts(b,id),op:'log-joint',transform:p=>{const meta={...p.meta};if(m===undefined)delete meta.logJoint;else meta.logJoint=m;return {...p,meta}}}).commit(),all=()=>{const b=make();for(const id of ids)set(b,id,'staggered');return b},slide=(b,f)=>previewWindowSlider(b,F,'win',{...slider,fraction:f},opts(b,F)).commit(),swing=(b,a)=>previewWindowSash(b,R,'rearwin',{...sash,angleDeg:a},opts(b,R)).commit();
test('POS T seam real folded stair and both windows coexist',()=>{const b=all(),g=bake(b);try{assert.equal(b.list().length,6);assert.equal(g.children.filter(c=>c.sourceId===S).length,17);assert.equal(g.children.filter(c=>c.windowSlider).length,16);assert.equal(g.children.filter(c=>c.windowSash||c.windowSashFixed).length,11)}finally{g.geometry.dispose()}});
test('POS T seam leaves every other genuine source unchanged',()=>{const b=make(),d=b.get(D),s=b.get(S),f=b.get(F).part.meta.openings,r=b.get(R).part.meta.openings;for(const i of ids)set(b,i,'staggered');assert.deepEqual(b.get(D),d);assert.deepEqual(b.get(S),s);assert.deepEqual(b.get(F).part.meta.openings,f);assert.deepEqual(b.get(R).part.meta.openings,r)});
test('POS T seam both window motions coexist',()=>{const b=all(),s=b.get(S);slide(b,1);swing(b,35);assert.equal(b.get(F).part.meta.openings[1].slider.fraction,1);assert.equal(b.get(R).part.meta.openings[0].sash.angleDeg,35);assert.deepEqual(b.get(S),s)});
test('POS T seam both windows undo exactly',()=>{const b=all(),a=bake(b);slide(b,1);swing(b,35);b.undo();b.undo();const c=bake(b);try{assert.deepEqual(buf(a),buf(c))}finally{a.geometry.dispose();c.geometry.dispose()}});
test('POS T seam original fit undo exact buffers',()=>{const b=make(),a=bake(b);set(b,F,'staggered');b.undo();const c=bake(b);try{assert.deepEqual(buf(a),buf(c))}finally{a.geometry.dispose();c.geometry.dispose()}});
test('POS T seam both windows floor stair save all real buffers',()=>{const b=all();slide(b,1);swing(b,35);const c=new Board('corner');assert.ok(importBoardState(c,exportBoardState(b).json,{expectedRevision:0}).ok);assert.deepEqual(c.list().map(r=>r.part),b.list().map(r=>r.part));const a=bake(b),d=bake(c);try{assert.deepEqual(buf(a),buf(d))}finally{a.geometry.dispose();d.geometry.dispose()}});
test('POS T seam complete actual runtime staircase physics',()=>{const b=all(),g=bake(b);try{const world=compileWalkWorld(g);let p={x:.3,z:2.6,footY:.18,bodyYaw:0,grounded:true};const go=(dx,dz,n,h)=>{for(let i=0;i<n;i++)p=resolveWalk(world,p,{dx,dz,yaw:0,seconds:.05});assert.ok(Math.abs(p.footY-h)<.001&&p.grounded&&!p.blocked,JSON.stringify(p))};go(0,-.04,104,1.415);go(-.04,0,22,1.415);go(0,.04,82,2.65);go(0,-.04,82,1.415);go(.04,0,22,1.415);go(0,.04,104,.18)}finally{g.geometry.dispose()}});
test('POS T seam old modes still opt-in/no migration',()=>{for(const m of [undefined,'natural','fitted']){const b=make();set(b,L,m);const before=b.get(L).part.meta.logJoint;assert.equal(before,m);const g=bake(b);g.geometry.dispose()}});
test('NEG T seam cannot close live dependent opening',()=>{const b=all();reject(b,()=>previewFloorShaft(b,D,null,opts(b,D)).commit())});
test('NEG T seam cannot remove live deck',()=>{const b=all();reject(b,()=>b.remove(D,opts(b,D)))});
test('NEG T seam non-log floor style',()=>{const b=all();reject(b,()=>set(b,D,'staggered'))});
test('NEG T seam non-log stair style',()=>{const b=all();reject(b,()=>set(b,S,'staggered'))});
test('NEG T seam unknown style atomic',()=>{const b=all();reject(b,()=>set(b,F,'invalid'))});
test('NEG T seam invalid slider fraction atomic',()=>{const b=all();reject(b,()=>slide(b,1.1))});
test('NEG T seam invalid sash angle atomic',()=>{const b=all();reject(b,()=>swing(b,90))});
test('NEG T seam mutually exclusive window state',()=>{const b=all();reject(b,()=>previewWindowSash(b,F,'win',sash,opts(b,F)).commit())});
test('NEG T seam wrong opening no write',()=>{const b=all();reject(b,()=>previewWindowSlider(b,F,'entry',slider,opts(b,F)).commit())});
test('NEG T seam stale preview slider after other wall edit',()=>{const b=make(),p=previewWindowSlider(b,F,'win',slider,opts(b,F));set(b,R,'staggered');reject(b,()=>p.commit())});
test('NEG T seam stale preview wall after window change',()=>{const b=make(),p=b.previewControlledEdit(L,{...opts(b,L),op:'log-joint',transform:q=>({...q,meta:{...q.meta,logJoint:'staggered'}})});slide(b,1);reject(b,()=>p.commit())});
test('NEG T seam forged combined import no partial write',()=>{const b=all(),c=make(),e=JSON.parse(exportBoardState(b).json);e.records.find(r=>r.id===R).part.meta.openings[0].sash.angleDeg=99;const old=state(c);assert.equal(importBoardState(c,JSON.stringify(e),{expectedRevision:c.revision}).ok,false);assert.equal(state(c),old)});
